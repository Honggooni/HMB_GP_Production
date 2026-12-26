"""Original/direct versus explicit grade-and-upload; no provider or live uploads."""
import copy,hashlib,sys,threading,unittest
from pathlib import Path
from unittest import mock
sys.path[:0]=[str(Path(__file__).parents[2]),str(Path(__file__).parent)]
import HMB_Color_LUT_Manual_Upload_Regression as fixture
import HMBColorLUTLibrary as target

class DirectUploadRegression(fixture.ManualLUTRegression):
    def assert_activity_finished(self, *steps, saved=False):
        # Read the actual widget publications, including when the old upload
        # readiness context no longer matches a just-saved export.
        views = [call.args[1] for call in self.node.publish_update_to_parameter.call_args_list
                 if call.args[0] == target.UI]
        seen = []
        for view in views:
            stage = view.get("lut_activity")
            if stage in steps and (not seen or seen[-1] != stage):
                if saved:
                    self.assertEqual(view["status"]["phase"], "complete")
                    self.assertTrue(Path(view["result"]["path"]).is_file())
                seen.append(stage)
        self.assertEqual(seen, list(steps))
        self.assertFalse(views[-1].get("lut_activity"))
        self.assertNotIn("lut_activity", self.node._hmb_color_lut_state)

    def test_upload_cancel_before_worker_starts_clears_activity(self):
        self.ready()
        with mock.patch.object(self.node, "_upload_request") as send:
            self.node._command({"id": "queued-upload", "action": "upload_web",
                                "state": copy.deepcopy(self.node._hmb_color_lut_state)})
            self.node._command({"id": "cancel-upload", "action": "cancel"})
            self.fixture.drain()
            send.assert_not_called()
        self.assert_activity_finished("uploading")
        self.assertNotEqual(self.node._web_upload["phase"], "uploading")

    def test_cancel_after_pending_before_request_restores_only_the_prior_receipt(self):
        context = self.ready()
        receipt = context["receipt_id"]
        original_write = target._write_upload_receipt
        for phase in ("", "absent", "unknown", "pending"):
            with self.subTest(phase=phase):
                prior = {"phase": phase, "upload_id": context["upload_id"], "reason": "prior receipt"} if phase else {}
                if prior:
                    original_write(receipt, prior)
                self.node._web_upload = {"enabled": True, "phase": "unknown" if phase == "pending" else phase or "ready",
                                         "reason": "prior receipt"}
                operation = "stop-before-request-" + phase
                pending = []

                def stop_after_write(key, record):
                    original_write(key, record)
                    if key == receipt and record["phase"] == "pending" and not pending:
                        pending.append(record["upload_id"])
                        self.node._command({"action": "cancel", "id": "stop-" + phase, "cancel_id": operation})

                with mock.patch.object(target, "_write_upload_receipt", side_effect=stop_after_write), \
                     mock.patch.object(self.node, "_upload_request") as send:
                    self.upload(operation)
                self.assertEqual(pending, [context["upload_id"]])
                send.assert_not_called()
                self.assertEqual(target._read_upload_receipt(receipt), prior)
                self.assertEqual(target._upload_receipt_path(receipt).exists(), bool(prior))
                self.assertNotIn(context["upload_id"], target._UPLOAD_ACTIVE)
                self.assertNotIn("upload_operation", self.node.get_parameter_value(target.UI))
                self.node._web_upload_probe_key = ""
                self.node._schedule_upload_probe()
                self.fixture.drain()
                expected = "unknown" if phase == "pending" else phase or "ready"
                self.assertEqual(self.node._upload_projection()["phase"], expected)
                self.assertEqual(self.node._web_upload_context["upload_id"], context["upload_id"])

    def test_cancel_after_pending_cannot_remove_a_late_complete_receipt(self):
        context = self.ready()
        receipt = context["receipt_id"]
        original_write = target._write_upload_receipt
        complete = {"phase": "complete", "upload_id": context["upload_id"], "response": self.ack(context)}

        def accept_while_stopping(key, record):
            original_write(key, record)
            if key == receipt and record["phase"] == "pending":
                self.node._command({"action": "cancel", "id": "stop-late", "cancel_id": "late"})
                original_write(key, complete)

        with mock.patch.object(target, "_write_upload_receipt", side_effect=accept_while_stopping), \
             mock.patch.object(self.node, "_upload_request") as send:
            self.upload("late")
            send.assert_not_called()
        self.assertEqual(target._read_upload_receipt(receipt), complete)
        self.node._web_upload_probe_key = ""
        self.node._schedule_upload_probe()
        self.fixture.drain()
        self.assertEqual(self.node._upload_projection()["phase"], "complete")
        self.assertEqual(self.node._web_upload_context["upload_id"], context["upload_id"])

    def test_cancel_preserves_another_pending_writer_and_checks_same_id(self):
        context = self.ready()
        receipt = context["receipt_id"]
        original_write = target._write_upload_receipt

        def replace_reservation(key, record):
            original_write(key, record)
            if key == receipt and record["phase"] == "pending":
                original_write(key, {**record, "pending_owner": "other"})
                self.node._command({"action": "cancel", "id": "stop-first", "cancel_id": "first"})

        with mock.patch.object(target, "_write_upload_receipt", side_effect=replace_reservation), \
             mock.patch.object(self.node, "_upload_request") as send:
            self.upload("first")
            send.assert_not_called()
        self.assertEqual(target._read_upload_receipt(receipt)["pending_owner"], "other")
        self.assertEqual(self.node._upload_projection()["phase"], "unknown")
        with mock.patch.object(self.node, "_upload_request", return_value=self.ack(context)) as check:
            self.upload("check")
            check.assert_called_once()
            self.assertTrue(check.call_args.kwargs["retrieve"])
            self.assertEqual(check.call_args.args[0]["upload_id"], context["upload_id"])
        self.assertEqual(target._read_upload_receipt(receipt)["phase"], "complete")

    def finish_upload_before_local_notifications(self):
        handoff = self.node._continue_export_upload

        def finish_upload_first(*args):
            handoff(*args)
            # Run the controlled upload worker before the local export resumes.
            self.node._web_upload_worker.run()

        return mock.patch.object(self.node, "_continue_export_upload", side_effect=finish_upload_first)

    def test_cancelled_export_finishing_before_local_notifications_recovers_exact_grade(self):
        state = self.node._hmb_color_lut_state
        state["result"] = {}
        state["settings"].update(enabled=True, exposure=.5)
        calls = []

        def transfer(context, *, retrieve, cancel):
            calls.append((context["upload_id"], context["receipt_id"], context["path"], context["artifact"], retrieve))
            if not retrieve:
                self.node._command({"action": "cancel", "id": "stop-in-flight", "cancel_id": "edited"})
                raise InterruptedError("reply lost")
            return self.ack(context)

        with mock.patch.object(target, "export_video", side_effect=self.fixture.successful_export) as grade, \
             self.finish_upload_before_local_notifications(), \
             mock.patch.object(self.node, "_upload_request", side_effect=transfer):
            self.chain("edited")
            self.assertEqual(len(calls), 1)
            identity, receipt, path, artifact, _ = calls[0]
            self.assertEqual((path, artifact), (state["result"]["path"], "export"))
            self.assertNotEqual(path, state["source"]["path"])
            self.assertEqual(target._read_upload_receipt(receipt)["phase"], "unknown")
            self.assertEqual(self.node._export_recovery_receipt(state), receipt)
            history = state["shot_states"][target._selection_key(state)]
            self.assertEqual(history["result"]["web_upload_query"], state["result"]["web_upload_query"])
            self.node._web_upload_context = {}
            self.node._web_upload_probe_key = ""
            self.node._schedule_upload_probe()
            self.fixture.drain()
            self.assertEqual(self.node._upload_projection()["phase"], "unknown")
            self.assertEqual(self.node._web_upload_context["artifact"], "export")
            self.assertEqual(self.node._web_upload_context["upload_id"], identity)
            self.upload("check-edited")
            grade.assert_called_once()
        self.assertEqual(calls, [(identity, receipt, path, "export", check) for check in (False, True)])
        self.assertEqual(target._read_upload_receipt(receipt)["phase"], "complete")
        self.assertNotIn("web_upload_query", state["result"])

    def test_stale_cancel_cannot_touch_new_export_or_restore_old_editor(self):
        state = self.node._hmb_color_lut_state
        state["result"] = {}
        state["settings"].update(enabled=True, exposure=1)
        stale = dict(copy.deepcopy(state), settings={"enabled": False})
        with mock.patch.object(target, "export_video", side_effect=self.fixture.successful_export), \
             mock.patch.object(self.node, "_upload_request") as transfer:
            self.node._command({"id":"encoder", "action":"export_upload", "state":copy.deepcopy(state)})
            self.assertEqual(self.node.get_parameter_value(target.UI)["upload_operation"], "encoder")
            self.node._apply_ui({**stale, "__hmb_color_lut_command__":{
                "id":"stale", "action":"cancel", "cancel_id":"older"}})
            self.assertFalse(self.node._cancel.is_set())
            self.assertTrue(state["settings"]["enabled"])
            self.node._apply_ui({**stale, "__hmb_color_lut_command__":{
                "id":"stop", "action":"cancel", "cancel_id":"encoder"}})
            self.assertTrue(self.node._cancel.is_set())
            self.assertTrue(self.node.get_parameter_value(target.UI)["upload_cancelling"])
            self.fixture.drain()
            self.assertNotIn("upload_operation", self.node.get_parameter_value(target.UI))
            transfer.assert_not_called()

    def test_cancel_after_acceptance_stops_review_and_keeps_completed_export(self):
        self.cap.update(client_review_media="client-v1", workstation_review_media="pc-v1")
        state = self.node._hmb_color_lut_state
        state["result"] = {}
        original = Path(state["source"]["path"]).read_bytes()
        started, stopped = threading.Event(), threading.Event()

        def encode(path, directory, cancel, **kwargs):
            started.set()
            if cancel.wait(5):
                stopped.set()
            raise InterruptedError()

        def after_acceptance(context, task_id, encoded, cancel, workstation):
            self.node._command({"action":"cancel", "id":"stop-review", "cancel_id":"working"})
            return finish(context, task_id, encoded, cancel, workstation)

        finish = self.node._finish_review_media
        with mock.patch.object(target, "export_video", side_effect=self.fixture.successful_export), \
             self.finish_upload_before_local_notifications(), \
             mock.patch.object(self.node, "_publish_result_url", side_effect=RuntimeError("output unavailable")), \
             mock.patch("_hmb_color_lut.make_review_media", side_effect=encode), \
             mock.patch.object(self.node, "_upload_request", side_effect=lambda ctx, **_:self.ack(ctx)) as post, \
             mock.patch.object(self.node, "_finish_review_media", side_effect=after_acceptance) as finishing, \
             mock.patch("_hmb_client_review_media.workstation_media_heartbeat") as heartbeat, \
             mock.patch.object(self.node, "_upload_review_media") as attach:
            self.chain("working")
            self.assertTrue(started.is_set() and stopped.is_set())
            attachment_ctx = finishing.call_args.args[0]
            self.assertTrue(post.call_args.kwargs["cancel"].is_set())
            self.assertEqual(post.call_count, 1)
            attach.assert_not_called()
            heartbeat.assert_not_called()
        receipt = target._read_upload_receipt(attachment_ctx["receipt_id"])
        self.assertEqual((receipt["phase"], receipt["review_media_state"]), ("complete", "pc_pending"))
        self.assertEqual(self.node._export_recovery_receipt(state), attachment_ctx["receipt_id"])
        self.assertEqual(state["result"]["postprocess_warnings"][-1]["stage"], "output_notification")
        self.assertEqual(self.node._upload_projection()["reason"], "원본 접수 완료 · 남은 작업 중단")
        self.assertEqual(Path(state["result"]["path"]).read_bytes(), self.fixture.graded_bytes)
        self.assertEqual(Path(state["source"]["path"]).read_bytes(), original)
        self.assertNotIn("upload_operation", self.node.get_parameter_value(target.UI))

    def test_cancel_preserves_unconfirmed_id_when_recovery_has_not_started(self):
        self.ready()
        with mock.patch.object(self.node, "_upload_request", side_effect=TimeoutError()) as transfer:
            self.upload("lost-reply")
            old = self.node._web_upload_context["upload_id"]
            self.node._command({"action":"upload_web", "id":"check"})
            self.node._command({"action":"cancel", "id":"stop-check", "cancel_id":"check"})
            self.fixture.drain()
            self.assertEqual(transfer.call_count, 1)
            self.assertEqual(self.node._web_upload_context["upload_id"], old)
            self.assertEqual(self.node._upload_projection()["phase"], "unknown")

    def _interrupt_loopback(self, block_upload):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from _hmb_broker_transport import _broker_build_opener
        arrived, release = threading.Event(), threading.Event()
        keys = []

        class Delayed(BaseHTTPRequestHandler):
            def do_POST(handler):
                keys.append(handler.headers["Idempotency-Key"])
                if block_upload:
                    handler.rfile.read(256)
                else:
                    handler.rfile.read(int(handler.headers["Content-Length"]))
                    # Response headers sent, body pending. HTTPConnection may
                    # already have released its reference to this socket.
                    handler.send_response(200)
                    handler.send_header("Content-Length","100")
                    handler.end_headers()
                    handler.wfile.write(b"{")
                    handler.wfile.flush()
                arrived.set()
                release.wait(6)

            def log_message(self, *args):
                pass

        self.bridge._opener = _broker_build_opener()
        self.bridge._load_access_token = lambda: "offline"
        self.cap["max_bytes"] = 32 * 1024 * 1024
        source = Path(self.node._hmb_color_lut_state["source"]["path"])
        if block_upload:
            # A legal QuickTime free box, larger than the receive queue.
            with source.open("ab") as stream:
                length = 16 * 1024 * 1024
                stream.write(length.to_bytes(4,"big") + b"free")
                stream.write(bytes(length-8))
            state = self.node._hmb_color_lut_state
            target._cut_update(state, target._cut_entry(state["source"]), primary=True)
        context = self.ready()
        before = source.stat().st_size
        with HTTPServer(("127.0.0.1", 0), Delayed) as server:
            endpoint = f"http://127.0.0.1:{server.server_port}"
            server.timeout = 6
            responder = threading.Thread(target=server.handle_request, daemon=True)
            self.node._command({"action":"upload_web", "id":"transfer"})
            # Keep the node scheduler queued. Network handshakes need real threads.
            with mock.patch("_hmb_broker_config.join_broker_url", side_effect=lambda origin, path:endpoint+path), \
                 mock.patch.object(target, "threading", threading):
                worker = threading.Thread(target=self.fixture.drain, daemon=True)
                responder.start()
                worker.start()
                try:
                    self.assertTrue(arrived.wait(5), self.node._web_upload)
                    self.node._command({"action":"cancel", "id":"stop", "cancel_id":"transfer"})
                    worker.join(2)
                    self.assertFalse(worker.is_alive(), "Cancel must interrupt socket I/O before the server releases it")
                finally:
                    release.set()
                    responder.join(7)
                    worker.join(7)
        self.assertEqual(source.stat().st_size, before)
        self.assertEqual(keys, [context["upload_id"]])
        self.assertEqual(self.node._upload_projection()["phase"], "unknown")
        self.assertEqual(target._read_upload_receipt(context["receipt_id"])["phase"], "unknown")
        with mock.patch.object(self.node, "_upload_request", return_value=self.ack(context)) as recover:
            self.upload("recover")
            recover.assert_called_once()
            self.assertTrue(recover.call_args.kwargs["retrieve"])
            self.assertEqual(recover.call_args.args[0]["upload_id"], keys[0])
        self.assertEqual(self.node._upload_projection()["phase"], "complete")

    def test_cancel_during_connect_never_sends_a_late_request(self):
        from _hmb_broker_transport import _broker_build_opener
        from urllib.request import Request
        import http.client

        for scheme, connection in (("http", http.client.HTTPConnection), ("https", http.client.HTTPSConnection)):
            with self.subTest(scheme=scheme):
                entered, release, closed = threading.Event(), threading.Event(), threading.Event()
                sock = mock.Mock()
                sock.close.side_effect = closed.set
                cancel = target._UploadCancel("pending-connect")
                self.bridge._opener = _broker_build_opener()
                cancel.bind(self.bridge)
                failures = []

                def stall(conn):
                    entered.set()
                    release.wait(5)
                    conn.sock = sock

                def request():
                    try:
                        self.bridge._opener.open(Request(scheme + "://127.0.0.1/upload", data=b"offline"), timeout=5)
                    except Exception as exc:
                        failures.append(exc)

                with mock.patch.object(connection, "connect", new=stall), mock.patch.object(target, "threading", threading):
                    worker = threading.Thread(target=request, daemon=True)
                    worker.start()
                    try:
                        self.assertTrue(entered.wait(2))
                        cancel.set()
                        worker.join(1)
                        self.assertFalse(worker.is_alive())
                        self.assertEqual(len(failures), 1)
                        self.assertIsInstance(getattr(failures[0], "reason", failures[0]), InterruptedError)
                    finally:
                        release.set()
                        worker.join(2)
                    self.assertTrue(closed.wait(2))
                    sock.send.assert_not_called()
                    sock.sendall.assert_not_called()

    def test_cancel_interrupts_blocked_post_and_recovers_same_id(self):
        self._interrupt_loopback(True)

    def test_cancel_interrupts_blocked_read_and_recovers_same_id(self):
        self._interrupt_loopback(False)

    def test_receipt_recovery_obeys_server_handoff(self):
        self.cap.update(client_review_media="client-v1", workstation_review_media="pc-v1")
        context = self.ready()
        response = self.ack(context)
        task = response["derived_task_id"]
        target._write_upload_receipt(context["receipt_id"], {"phase":"complete", "client_review_media":"client-v1",
                                     "response":response, "review_media_state":"pc_pending"})
        status = {"state":"fallback", "task_id":task, "source_sha256":context["sha256"], "source_bytes":context["size"]}
        with mock.patch("_hmb_client_review_media.get_workstation_media_state", return_value=status), \
             mock.patch("_hmb_client_review_media.workstation_media_heartbeat") as beat, \
             mock.patch("_hmb_color_lut.make_review_media") as encode, \
             mock.patch.object(self.node, "_upload_request") as original, \
             mock.patch.object(self.node, "_upload_review_media") as attach:
            self.upload("query-fallback")
            self.assertEqual(target._read_upload_receipt(context["receipt_id"])["review_media_state"], "fallback")
            status["state"] = "ready"
            self.upload("query-published")
            self.assertEqual(target._read_upload_receipt(context["receipt_id"])["review_media_state"], "ready")
            for call in (beat, encode, original, attach):
                call.assert_not_called()

    def test_handoff_during_encoding_keeps_original_receipt(self):
        from concurrent.futures import Future
        self.cap.update(client_review_media="client-v1", workstation_review_media="pc-v1")
        context = self.ready()
        task = self.ack(context)["derived_task_id"]
        cancel = threading.Event()
        encoded = Future()
        lease = mock.Mock(state="waiting")
        def complete_after_handoff():
            lease.state = "fallback"
            cancel.set()
            raise InterruptedError("encoder cancelled")
        with mock.patch("_hmb_client_review_media.workstation_media_heartbeat") as beat, \
             mock.patch.object(encoded, "result",side_effect=complete_after_handoff), \
             mock.patch.object(self.node, "_upload_review_media") as attach:
            beat.return_value.__enter__.return_value = lease
            self.assertEqual(self.node._finish_review_media(context,task,encoded,cancel,True),"fallback")
            self.assertIs(beat.call_args.kwargs["cancel_event"],cancel)
            attach.assert_not_called()

    def test_workstation_retry_only_attaches_to_accepted_original(self):
        self.cap.update(client_review_media="client-v1", workstation_review_media="pc-v1")
        context = self.ready()
        task = self.ack(context)["derived_task_id"]
        status = {"state": "waiting", "task_id": task, "source_sha256": context["sha256"], "source_bytes": context["size"]}
        with mock.patch("_hmb_color_lut.make_review_media", return_value=(self.root / "p.jpg", self.root / "p.mp4")) as encode, \
             mock.patch.object(self.node, "_upload_request", side_effect=lambda ctx, **kwargs: self.ack(ctx)) as original, \
             mock.patch.object(self.node, "_upload_review_media", side_effect=[TimeoutError(), {}]) as attach, \
             mock.patch("_hmb_client_review_media.workstation_media_heartbeat") as heartbeat, \
             mock.patch("_hmb_client_review_media.get_workstation_media_state", return_value=status) as query:
            self.upload("first-pc-attachment")
            receipt = target._read_upload_receipt(context["receipt_id"])
            self.assertEqual((receipt["phase"], receipt["review_media_state"]), ("complete", "pc_pending"))
            self.assertEqual(self.node._upload_projection()["phase"], "media_retry")
            self.upload("retry-pc-attachment")
            self.assertEqual(original.call_count, 1)
            self.assertEqual((attach.call_count, encode.call_count, heartbeat.call_count, query.call_count), (2,2,2,1))
            for call in heartbeat.call_args_list:
                self.assertEqual(call.kwargs["task_id"], task)
                self.assertEqual(call.kwargs["idempotency_key"], context["upload_id"])
                self.assertEqual(call.kwargs["source_sha256"], context["sha256"])
            self.assertEqual(target._read_upload_receipt(context["receipt_id"])["review_media_state"], "ready")

    def test_workstation_ready_skips_local_encode_and_both_posts_after_lost_reply(self):
        self.cap.update(client_review_media="client-v1", workstation_review_media="pc-v1")
        context = self.ready()
        response = self.ack(context)
        target._write_upload_receipt(context["receipt_id"], {"phase": "complete", "client_review_media": "client-v1",
                                     "response": response, "review_media_state": "encoding"})
        state = {"task_id":response["derived_task_id"], "source_sha256":context["sha256"], "source_bytes":context["size"],
                 "state":"ready"}
        with mock.patch("_hmb_client_review_media.get_workstation_media_state", return_value=state), \
             mock.patch("_hmb_client_review_media.workstation_media_heartbeat") as heartbeat, \
             mock.patch.object(self.node, "_upload_request") as original, \
             mock.patch("_hmb_color_lut.make_review_media") as encode, \
             mock.patch.object(self.node, "_upload_review_media") as attach:
            self.upload("already-published")
            for api in (heartbeat, original, encode, attach):
                api.assert_not_called()
        self.assertEqual(target._read_upload_receipt(context["receipt_id"])["review_media_state"], "ready")

    def test_client_media_overlaps_original_and_attaches_after_source_receipt(self):
        self.cap['client_review_media'] = 'client-v1'
        context = self.ready()
        started, accepted = threading.Event(), threading.Event()
        directories = []

        def encode(source, directory, cancel, *, expected_sha256):
            directories.append(directory)
            self.assertEqual((source, expected_sha256), (Path(context['path']), context['sha256']))
            started.set()
            self.assertTrue(accepted.wait(3))
            return directory / 'poster.jpg', directory / 'preview.mp4'

        def upload_original(bound, *, retrieve, cancel):
            self.assertFalse(retrieve)
            self.assertTrue(started.wait(3))
            accepted.set()
            return self.ack(bound)

        def attach(bound, child, poster, preview, *, cancel):
            original = target._read_upload_receipt(context['receipt_id'])
            self.assertEqual(original['phase'], 'complete')
            self.assertEqual(child, original['response']['derived_task_id'])
            self.assertEqual(bound['upload_id'], original['upload_id'])
            self.assertEqual(bound['sha256'], original['response']['sha256'])

        with mock.patch('_hmb_color_lut.make_review_media', side_effect=encode), \
             mock.patch.object(self.node, '_upload_request', side_effect=upload_original) as send, \
             mock.patch.object(self.node, '_upload_review_media', side_effect=attach) as media:
            self.upload()
            send.assert_called_once()
            media.assert_called_once()
        self.assertEqual(target._read_upload_receipt(context['receipt_id'])['review_media_state'], 'ready')
        self.assertFalse(directories[0].exists())

    def test_failed_media_preserves_completed_original_without_another_post(self):
        self.cap['client_review_media'] = 'client-v1'
        context = self.ready()
        with mock.patch('_hmb_color_lut.make_review_media', side_effect=ValueError('fixture encode failure')), \
             mock.patch.object(self.node, '_upload_request', side_effect=lambda c, **_: self.ack(c)) as send, \
             mock.patch.object(self.node, '_upload_review_media') as attach:
            self.upload()
            self.assert_activity_finished("uploading", "review")
            self.ready()
            self.upload('repeat-completed')
            send.assert_called_once()
            attach.assert_not_called()
        receipt = target._read_upload_receipt(context['receipt_id'])
        self.assertEqual((receipt['phase'], receipt['review_media_state']), ('complete', 'server'))
        self.assertEqual(receipt['response']['sha256'], context['sha256'])

    def test_client_media_status_check_recovers_original_without_encoding_or_posting(self):
        self.cap['client_review_media'] = 'client-v1'
        context = self.ready()
        target._write_upload_receipt(context['receipt_id'], {'phase':'unknown','client_review_media':'client-v1'})
        self.node._web_upload.update(phase="unknown")
        with mock.patch('_hmb_color_lut.make_review_media') as encode, \
             mock.patch.object(self.node, '_upload_request', side_effect=lambda c, **_: self.ack(c)) as send, \
             mock.patch.object(self.node, '_upload_review_media') as attach:
            self.upload()
            self.assert_activity_finished("checking")
            send.assert_called_once()
            self.assertTrue(send.call_args.kwargs['retrieve'])
            encode.assert_not_called()
            attach.assert_not_called()
        self.assertEqual(target._read_upload_receipt(context['receipt_id'])['phase'], 'complete')

    def test_original_alpha_mov_upload_after_native_import_uses_original_hash(self):
        import subprocess
        import _hmb_color_lut as media
        path = self.root / "한글 원본.MOV"
        subprocess.run([media._find_ffmpeg(), "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=blue:s=96x64:d=0.2", "-c:v", "qtrle", "-pix_fmt", "argb", str(path)], check=True)
        expected = hashlib.sha256(path.read_bytes()).hexdigest()
        with mock.patch.object(target, "probe_source", side_effect=media.probe_source):
            self.node._queue_source({"path": str(path)})
            self.fixture.drain()
        source = self.node._hmb_color_lut_state["source"]
        self.assertTrue(path.samefile(source["path"]))
        self.assertIn("ALPHA_UNSUPPORTED", source["grade_unavailable"])
        self.assertIn("preview.mp4", source["url"])
        with mock.patch.object(self.node, "_upload_request", side_effect=lambda ctx, **kw: self.ack(ctx)) as sent:
            self.ready()
            self.upload()
        ctx = sent.call_args.args[0]
        self.assertTrue(path.samefile(ctx["path"]))
        self.assertEqual((ctx["file_name"], ctx["sha256"]), (path.name, expected))

    def test_authored_edit_arriving_with_original_upload_recovers_readiness_without_sending(self):
        self.ready()
        state = copy.deepcopy(self.node._hmb_color_lut_state)
        state['settings'].update(enabled=True, exposure=.5)
        with mock.patch.object(self.node, '_upload_request') as sent:
            self.node._command({'id':'fresh-edit-first-click','action':'upload_web','state':state})
            self.fixture.drain()
            sent.assert_not_called()
        self.assertTrue(self.node._upload_projection()['enabled'])

    def test_sound_edit_stays_local_until_upload_picker_opens(self):
        self.ready()
        self.node._hmb_color_lut_state["audio_mix"]["enabled"] = True
        self.ready()
        with mock.patch.object(self.bridge, "_request_json", wraps=self.bridge._request_json) as reads, \
             mock.patch.object(self.node, "_upload_request") as send:
            self.node._receive_sound({"sequence": 1})
            self.node._receive_sound({"sequence": 2})
            self.fixture.drain()
            reads.assert_not_called()
            self.assertFalse(self.node._upload_projection()["enabled"])
            self.node._command({"id": "first-click", "action": "refresh_upload_projects",
                                "state": copy.deepcopy(self.node._hmb_color_lut_state)})
            self.fixture.drain()
            self.assertTrue(reads.called)
            self.assertTrue(all(c.args[0] == "GET" for c in reads.call_args_list))
            self.assertTrue(self.node._upload_projection()["enabled"])
            send.assert_not_called()

    def test_original_upload_without_export_uses_original_bytes_and_neutral_settings(self):
        state=self.node._hmb_color_lut_state
        state['result']={};state['settings'].update(enabled=True,exposure=.5)
        self.node._web_upload_context={};self.node._web_upload_probe_key=''
        with mock.patch.object(target,'export_video',side_effect=AssertionError('No encoding')):
            self.node._schedule_upload_probe();self.fixture.drain()
            self.assertTrue(self.node._upload_projection()['enabled'])
            context=self.ready()
            with mock.patch.object(self.node,'_upload_request',side_effect=lambda c,**kw:self.ack(c)) as sent:
                self.upload()
        captured=sent.call_args.args[0]
        self.assertEqual(captured['path'],state['source']['path'])
        self.assertEqual(captured['settings'],target.default_settings())
        self.assertEqual(captured['sha256'],hashlib.sha256(Path(state['source']['path']).read_bytes()).hexdigest())
        self.assertNotIn('usage_event',captured)
        self.assertEqual(state['result'],{})

    def test_server_advertised_mybox_selects_and_survives_reopen(self):
        rows=[*fixture.PROJECTS,{'id':'my-box','name':'My Box'}]
        with mock.patch.object(fixture,'PROJECTS',rows):
            self.node._manual_projects=copy.deepcopy(rows)
            self.choose('my-box');context=self.ready()
            self.assertEqual(context['project_id'],'my-box')
            saved=copy.deepcopy(self.node._hmb_color_lut_state)
            restored=target.HMBColorLUTLibrary(name='Restored My Box')
            restored._apply_ui(saved,initial_setup=True)
            self.assertEqual(restored._hmb_color_lut_state['manual_project'],rows[-1])
            with mock.patch.object(self.node,'_upload_request',side_effect=lambda c,**kw:{**self.ack(c),'derived_task_id':'job-mybox-'+'d'*32}):
                self.upload('private-upload')
            self.assertEqual(self.node._web_upload['phase'],'complete')

    def chain(self,identity):
        self.node._command({'id':identity,'action':'export_upload','state':copy.deepcopy(self.node._hmb_color_lut_state)})
        self.fixture.drain()

    def test_final_export_posts_and_attaches_the_same_graded_file_once(self):
        self.cap['client_review_media'] = 'client-v1'
        state = self.node._hmb_color_lut_state
        state['result'] = {}
        state['settings'].update(enabled=True, exposure=.5)
        settings = target.normalize_settings(state['settings'])
        source = Path(state['source']['path'])
        source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        encoding, posted = threading.Event(), threading.Event()

        def encode(path, directory, cancel, *, expected_sha256):
            self.assertNotEqual(path, source)
            self.assertEqual(expected_sha256, hashlib.sha256(path.read_bytes()).hexdigest())
            encoding.set()
            self.assertTrue(posted.wait(3))
            return directory / 'poster.jpg', directory / 'preview.mp4'

        def post(context, *, retrieve, cancel):
            self.assertFalse(retrieve)
            self.assertTrue(encoding.wait(3))
            posted.set()
            return self.ack(context)

        with mock.patch.object(target, 'export_video', side_effect=self.fixture.successful_export) as grade, \
             mock.patch('_hmb_color_lut.make_review_media', side_effect=encode) as review, \
             mock.patch.object(self.node, '_upload_request', side_effect=post) as send, \
             mock.patch.object(self.node, '_upload_review_media') as attach:
            self.chain('grade-and-publish')
            self.assert_activity_finished("uploading", "review", saved=True)
            self.chain('repeat-graded-publish')
            grade.assert_called_once()
            review.assert_called_once()
            send.assert_called_once()
            attach.assert_called_once()
        bound = send.call_args.args[0]
        output = Path(state['result']['path'])
        digest = hashlib.sha256(output.read_bytes()).hexdigest()
        self.assertNotEqual(digest, source_hash)
        self.assertTrue(Path(bound['path']).samefile(output))
        self.assertTrue(review.call_args.args[0].samefile(output))
        self.assertEqual(bound['artifact'], 'export')
        self.assertEqual(bound['client_review_media'], 'client-v1')
        self.assertEqual(bound['sha256'], review.call_args.kwargs['expected_sha256'])
        self.assertEqual(bound['settings'], settings)
        metadata = bound['frozen_metadata']
        self.assertEqual((metadata['export_sha256'], metadata['export_bytes'], metadata['settings_sha256']),
                         (digest, output.stat().st_size, target._digest(settings)))
        receipt = target._read_upload_receipt(bound['receipt_id'])
        self.assertEqual(receipt['phase'], 'complete')
        self.assertEqual(receipt['review_media_state'], 'ready')
        self.assertEqual(attach.call_args.args[:2], (bound, receipt['response']['derived_task_id']))
        self.assertEqual(receipt['upload_id'], bound['upload_id'])
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), source_hash)

    def test_explicit_output_then_upload_runs_once_and_keeps_original(self):
        state=self.node._hmb_color_lut_state
        original=Path(state['source']['path']).read_bytes();state['result']={}
        state['settings'].update(enabled=True,exposure=.5)
        with mock.patch.object(target,'export_video',side_effect=self.fixture.successful_export) as encoded, \
             mock.patch.object(self.node,'_upload_request',side_effect=lambda c,**kw:self.ack(c)) as sent, \
             mock.patch('_hmb_color_lut.make_review_media') as review, \
             mock.patch.object(self.node,'_upload_review_media') as attach, \
             mock.patch.object(self.node,'_capture_usage_operation') as usage:
            self.node._command({"id": "prepare-grade", "action": "refresh_upload_projects",
                                "state": copy.deepcopy(state)})
            self.fixture.drain()
            self.assertTrue(self.node._upload_projection()["enabled"])
            encoded.assert_not_called()
            sent.assert_not_called()
            self.chain('grade-and-upload')
            self.chain('repeat-frozen-export')
            usage.assert_not_called()
            review.assert_not_called()
            attach.assert_not_called()
        self.assertEqual(encoded.call_count,1)
        self.assertEqual(sent.call_count,1)
        self.assertEqual(sent.call_args.args[0]['artifact'],'export')
        self.assertNotEqual(sent.call_args.args[0]['path'],state['source']['path'])
        self.assertEqual(Path(sent.call_args.args[0]['path']).suffix,'.mov')
        self.assertEqual(self.node._upload_metadata(sent.call_args.args[0])['output_format'],'mov')
        self.assertEqual(sent.call_args.args[0]['settings'],state['settings'])
        self.assertEqual(Path(state['source']['path']).read_bytes(),original)
        self.assertTrue(Path(state['result']['path']).is_file())
        self.assertEqual(state['status']['phase'],'complete')

    def test_mybox_output_then_upload_uses_mov_and_same_export_on_retry(self):
        rows=[*fixture.PROJECTS,{'id':'my-box','name':'My Box'}]
        with mock.patch.object(fixture,'PROJECTS',rows):
            self.node._manual_projects=copy.deepcopy(rows);self.choose('my-box')
            state=self.node._hmb_color_lut_state;state['result']={}
            state['output'].update(manual_output_enabled=True,path=str(self.root/'legacy.mp4'))
            with mock.patch.object(target,'export_video',side_effect=self.fixture.successful_export) as encoded, \
                 mock.patch.object(self.node,'_upload_request',side_effect=lambda c,**kw:self.ack(c)) as sent:
                self.chain('mybox-mov');self.chain('same-mybox-mov')
            self.assertEqual(encoded.call_count,1);self.assertEqual(sent.call_count,1)
            context=sent.call_args.args[0]
            self.assertEqual(context['project_id'],'my-box')
            self.assertEqual(Path(context['path']).name,'legacy.mov')
            self.assertEqual(context['file_name'],'11-12.mov')
            self.assertEqual(self.node._upload_metadata(context)['output_format'],'mov')

    def test_output_unknown_retries_same_export_with_get_only(self):
        self.cap['client_review_media'] = 'client-v1'
        self.node._hmb_color_lut_state['result']={};calls=[]
        def transport(c,*,retrieve,cancel):
            calls.append((c['upload_id'],retrieve,c['path']))
            if not retrieve:raise TimeoutError('response lost')
            return self.ack(c)
        with mock.patch.object(target,'export_video',side_effect=self.fixture.successful_export) as encoded, \
             mock.patch.object(self.node,'_upload_request',side_effect=transport), \
             mock.patch('_hmb_color_lut.make_review_media', return_value=(None, None)) as review, \
             mock.patch.object(self.node,'_upload_review_media') as attach:
            self.chain('first-export')
            self.assert_activity_finished("uploading", saved=True)
            self.chain('retrieve-export')
            review.assert_called_once()
            attach.assert_not_called()
        self.assertEqual(encoded.call_count,1)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0][0],calls[1][0]);self.assertEqual(calls[0][2],calls[1][2])
        self.assertEqual([c[1] for c in calls],[False,True])
        self.assertEqual(self.node._hmb_color_lut_state['status']['phase'],'complete')

    def test_replaced_export_proof_before_publication_does_not_submit_another_output(self):
        self.cap['client_review_media'] = 'client-v1'
        state = self.node._hmb_color_lut_state
        previous = copy.deepcopy(state['result'])
        state['result'] = {}
        resume = self.node._continue_export_upload
        finished = []

        def replace_with_prior_result(captured, cancel, proof_id):
            finished.append(state['result']['path'])
            self.assertEqual(proof_id, state['result']['web_export_proof'])
            self.assertNotEqual(proof_id, previous['web_export_proof'])
            state['result'] = previous
            self.node._job_id = previous['job_id']
            return resume(captured, cancel, proof_id)

        with mock.patch.object(self.node, '_continue_export_upload', side_effect=replace_with_prior_result) as handoff, \
             mock.patch.object(target, 'export_video', side_effect=self.fixture.successful_export), \
             mock.patch.object(self.node, '_upload_request') as send, \
             mock.patch('_hmb_color_lut.make_review_media') as review, \
             mock.patch.object(self.node, '_upload_review_media') as attach:
            self.chain('grade-then-superseded')
            handoff.assert_called_once()
            send.assert_not_called()
            review.assert_not_called()
            attach.assert_not_called()
        self.assertTrue(Path(finished[0]).is_file())
        self.assertEqual(state['result']['web_export_proof'], previous['web_export_proof'])

    def test_source_project_settings_cancel_or_delete_during_export_never_auto_uploads(self):
        self.cap['client_review_media'] = 'client-v1'
        for change in ('project','settings','source','cancel','delete'):
            with self.subTest(change=change):
                self.node._hmb_node_deleted=False;self.choose('superwings12')
                self.node._hmb_color_lut_state['result']={}
                def encode(*args,**kw):
                    result=self.fixture.successful_export(*args,**kw)
                    if change=='project':self.choose('katuri8')
                    if change=='settings':self.node._hmb_color_lut_state['settings']['exposure']+=.25
                    if change=='source':self.node._source_token+=1
                    if change=='cancel':self.node._cancel.set()
                    if change=='delete':self.node._hmb_node_deleted=True
                    return result
                with mock.patch.object(target,'export_video',side_effect=encode) as encoded, \
                     mock.patch.object(self.node,'_upload_request') as sent, \
                     mock.patch('_hmb_color_lut.make_review_media') as review, \
                     mock.patch.object(self.node,'_upload_review_media') as attach:
                    self.chain('changed-'+change);sent.assert_not_called();self.assertEqual(encoded.call_count,1)
                    review.assert_not_called()
                    attach.assert_not_called()

    def test_changed_output_codec_or_path_never_reuses_previous_export(self):
        state=self.node._hmb_color_lut_state
        with mock.patch.object(target,'export_video',side_effect=self.fixture.successful_export) as encoded, \
             mock.patch.object(self.node,'_upload_request',side_effect=lambda c,**kw:self.ack(c)):
            state['result']={};self.chain('first')
            state['output']['codec']='prores';self.chain('new-codec')
            state['output'].update(manual_output_enabled=True,path=str(self.root/'new-destination.mov'))
            self.chain('new-destination')
        self.assertEqual(encoded.call_count,3)
        self.assertEqual(state['result']['path'],str(self.root/'new-destination.mov'))

    def test_export_without_destination_stays_local(self):
        self.choose('');self.node._hmb_color_lut_state['result']={}
        with mock.patch.object(target,'export_video',side_effect=self.fixture.successful_export),mock.patch.object(self.node,'_upload_request') as sent:
            self.node._command({'id':'local-only','action':'export','state':copy.deepcopy(self.node._hmb_color_lut_state)})
            self.fixture.drain();sent.assert_not_called()
        self.assertTrue(Path(self.node._hmb_color_lut_state['result']['path']).is_file())

    def test_save_only_with_a_ready_upload_project_never_queues_review_media(self):
        self.cap['client_review_media'] = 'client-v1'
        self.ready()
        self.node._hmb_color_lut_state['result'] = {}
        with mock.patch.object(target, 'export_video', side_effect=self.fixture.successful_export) as grade, \
             mock.patch.object(self.node, '_upload_request') as send, \
             mock.patch('_hmb_color_lut.make_review_media') as review, \
             mock.patch.object(self.node, '_upload_review_media') as attach:
            self.fixture.export('save-only')
            grade.assert_called_once()
            send.assert_not_called()
            review.assert_not_called()
            attach.assert_not_called()
        self.assertTrue(Path(self.node._hmb_color_lut_state['result']['path']).is_file())

if __name__=='__main__':unittest.main(verbosity=2)
