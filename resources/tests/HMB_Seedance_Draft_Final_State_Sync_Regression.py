"""Exact Draft/account-scoped advisory GET; never creates a provider task."""
from __future__ import annotations

import asyncio
from concurrent.futures import Future, ThreadPoolExecutor
from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path
import sys
import threading
import time
from types import MethodType, SimpleNamespace
import unittest
from unittest import mock
import urllib.error

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
spec = importlib.util.spec_from_file_location("draft_state_fixture", Path(__file__).with_name("HMB_Seedance_Draft_Shot_Regression.py"))
fixture = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = fixture
spec.loader.exec_module(fixture)
t = fixture.t
JOB = fixture.JOB
CHILD = "job-" + "c" * 32


def projection(source, state="available", **changes):
    value = {"schema": "hmb-review-draft-final-v1", "state_schema": "hmb-draft-final-state-v1",
        "source_task_id": source["draft_job_id"], "state": state, "is_draft": True,
        "eligible": state == "available", "consumed": False if state == "available" else None,
        "checked_at": int(time.time()), "expires_at": int(time.time()) + 604800,
        "owner_user_id": 7, "project_id": source["project_id"], "project_name": source["project_name"],
        "child_task_id": None, "child_status": None,
        "idempotency_key": t._seedance_draft_final_request_id(source["draft_job_id"])}
    value.update(changes)
    return value


class Response(io.BytesIO):
    status = 200
    def __init__(self, value, url):
        super().__init__(json.dumps(value).encode())
        self.url = url
    def geturl(self):
        return self.url


class Opener:
    def __init__(self):
        self.calls = []
        self.reply = None
    def open(self, request, timeout=None):
        self.calls.append((request.method, request.selector, timeout))
        if request.method == "GET" and request.selector == "/api/v1/maintenance-intake/capabilities":
            import urllib.error
            raise urllib.error.HTTPError(request.full_url, 404, "Synthetic native-only Broker", {}, io.BytesIO(b'{}'))
        if request.method != "GET":
            raise AssertionError("State synchronization must never write or create")
        reply = self.reply(request) if callable(self.reply) else self.reply
        if isinstance(reply, Exception):
            raise reply
        return Response(deepcopy(reply), request.full_url)


class Node(fixture.Node):
    _store_draft_source = t.HMBSeedanceGeneration._store_draft_source

    def __init__(self, *, shot=True):
        super().__init__(shot=shot)
        self.opener = Opener()
        self.credential = "offline-account-A"
        self.bridge = t._HMBAIBrokerBridge(opener=self.opener, server_url=fixture.ORIGIN)
        self.bridge._load_access_token = lambda: self.credential
        self._schedule_draft_final_status_sync = mock.Mock()
        self._sync_seedance_shot_widget = mock.Mock()
        self.source = fixture.completed_source(self)
        self._store_draft_source(self.source)
        self.opener.reply = projection(self.source)

    def query(self):
        return asyncio.run(self._query_draft_final_server_state(self._draft_source_record()))


class DraftFinalStateSyncTests(unittest.TestCase):
    def setUp(self):
        # The scenario explicitly selects its synthetic Draft's original
        # Broker; production defaults are unrelated to this saved Task.
        selected = mock.patch.object(t._broker_config, "load_broker_base_url", return_value=fixture.ORIGIN)
        selected.start()
        self.addCleanup(selected.stop)
        self.guard = mock.patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("Unmocked HTTP"))
        self.guard.start()
    def tearDown(self):
        self.guard.stop()
        while fixture.base.TEMPORARIES:
            fixture.base.TEMPORARIES.pop().cleanup()

    def test_saved_1080p_final_keeps_its_receipt_when_broker_refuses_4k_status(self):
        node = Node()
        node._store_draft_source({**node.source, "final_jobs": {"1080p": CHILD}})
        node.opener.reply = lambda request: urllib.error.HTTPError(
            request.full_url, 403, "Forbidden", {}, io.BytesIO(b"{}"))
        with self.assertRaises(t._BrokerError):
            node.query()

        state = node._draft_ui_state()
        self.assertTrue(state["source_completed"])
        self.assertFalse(state["final_available"])
        self.assertEqual(state["final_task_id"], CHILD)
        self.assertEqual(state["finals_by_resolution"], {"1080p": "completed", "4k": "unknown"})
        self.assertIn("HTTP 403", state["reason"])
        self.assertEqual(node._draft_source_record()["final_jobs"], {"1080p": CHILD})
        node._hmb_draft_final_status_cache["received_at"] -= 60
        self.assertEqual(node._draft_ui_state(), state)
        node._schedule_draft_final_status_sync.assert_not_called()
        self.assertEqual([call[0] for call in node.opener.calls], ["GET"])

    def test_new_completed_draft_arms_both_verified_resolutions(self):
        node = Node()
        rows = {target: projection(node.source, resolution=target,
                    idempotency_key=t._seedance_draft_final_request_id(JOB, target))
                for target in t.DRAFT_FINAL_RESOLUTIONS}
        node.opener.reply = {**projection(node.source), "finals_by_resolution": rows}
        node.query()
        state = node._draft_ui_state()
        self.assertTrue(state["source_completed"] and state["final_available"])
        self.assertEqual(state["finals_by_resolution"], {"1080p": "available", "4k": "available"})
        self.assertEqual(state["final_task_id"], "")
        self.assertEqual([call[0] for call in node.opener.calls], ["GET"])

    def test_explicit_only_preserves_existing_final_and_arms_only_verified_other_target(self):
        node = Node(shot=False)
        node._hmb_seedance_execution_mode = mock.Mock(return_value="only")
        receipt = {**node.source, "final_jobs": {"1080p": CHILD}}
        node._store_draft_source(receipt)
        state = node._draft_ui_state()
        self.assertTrue(state["visible"])
        self.assertEqual(state["job_id"], JOB)
        self.assertFalse(state["final_available"])
        self.assertEqual(node._draft_source_record()["final_jobs"], {"1080p": CHILD})
        self.assertEqual(node._bound_draft_final_source()["final_jobs"], {"1080p": CHILD})
        result = node._schedule_bound_draft_final(None, "offline-action", JOB, "4k")
        self.assertFalse(result.success)
        self.assertFalse(node.opener.calls)
        completed = projection(node.source, "completed", consumed=True, child_task_id=CHILD, child_status="succeeded")
        available = projection(node.source, expires_at=completed["expires_at"])
        node.opener.reply = {**completed, "finals_by_resolution": {
            "1080p": {**completed, "idempotency_key": t._seedance_draft_final_request_id(JOB, "1080p")},
            "4k": {**available, "idempotency_key": t._seedance_draft_final_request_id(JOB, "4k")},
        }}
        node.query()
        state = node._draft_ui_state()
        self.assertTrue(state["final_available"])
        self.assertEqual(state["finals_by_resolution"], {"1080p": "completed", "4k": "available"})
        self.assertEqual(node._draft_source_record()["final_jobs"], {"1080p": CHILD})
        self.assertEqual([call[0] for call in node.opener.calls], ["GET"])

    def test_legacy_private_only_play_can_retrieve_existing_final_without_creating(self):
        private = SimpleNamespace(checkpoint=mock.Mock(return_value={}), run=mock.AsyncMock())
        node = SimpleNamespace(
            _runtime_node_is_live=lambda **_kwargs: True,
            _managed_seedance_pending=lambda: False,
            _uses_managed_seedance=lambda: False,
            _uses_local_kling=lambda: False,
            _local_kling_checkpoint=lambda: {},
            _clear_execution_status=mock.Mock(),
            _hmb_my_box_controller=lambda: private,
            _draft_final_requested=lambda: True,
            _hmb_seedance_execution_mode=lambda: "only",
            _set_status_results=mock.Mock(),
            get_parameter_value=lambda _name: "",
        )
        node._selected_model_is_seedance = MethodType(t.HMBSeedanceGeneration._selected_model_is_seedance, node)
        with mock.patch.object(t._my_box_node, "is_selected", return_value=True):
            asyncio.run(t.HMBSeedanceGeneration._aprocess_impl(node))
            private.run.assert_not_awaited()
            self.assertEqual(node._set_status_results.call_args.kwargs["result_details"], t.ONLY_DRAFT_FINAL_DISABLED)
            private.checkpoint.return_value = {"job_id": CHILD}
            asyncio.run(t.HMBSeedanceGeneration._aprocess_impl(node))
        private.run.assert_awaited_once_with(refresh=True)

    def test_get_exact_source_subset_and_no_prompt_or_submit_payload_retention(self):
        node = Node()
        node.opener.reply.update(prompt="PRIVATE", submit_payload={"prompt": "PRIVATE"}, token="SECRET")
        result = node.query()
        self.assertEqual(node.opener.calls, [("GET", f"/api/v1/reviews/tasks/{JOB}/draft-final?resolution=both",
                                            t._DRAFT_FINAL_STATUS_TIMEOUT)])
        self.assertTrue(result["eligible"])
        self.assertFalse({"prompt", "token", "submit_payload"} & result.keys())
        self.assertNotIn("PRIVATE", repr(node._hmb_draft_final_status_cache))

    def test_final_read_timeout_retries_one_exact_draft_before_any_create(self):
        async def scenario():
            node = Node()
            source = node._draft_source_record()
            reply = projection(source)
            node.opener.reply = lambda _request: TimeoutError() if len(node.opener.calls) == 1 else reply
            node.bridge.generate_seedance = mock.Mock(side_effect=AssertionError("Create during status check"))
            status = await node._query_draft_final_for_command(source)
            self.assertTrue(status["eligible"])
            first, second = node.opener.calls
            self.assertEqual(first, second)
            self.assertEqual(first[0], "GET")
            self.assertGreater(first[2], 10.0)
            node.bridge.generate_seedance.assert_not_called()

        asyncio.run(scenario())

    def test_final_edit_lock_waits_for_the_confirmed_broker_id(self):
        node = Node()
        source = node._draft_source_record()
        origin = source["generation_origin"]
        node._hmb_draft_finalize_pending = True
        node._hmb_draft_pending_source = {**source, "final_resolution": "1080p"}
        node._hmb_draft_final_context = {"source": source}
        checkpoint = {"task_id": "provisional-final", "task_identity": "client_request", "stage": "pre_submit",
                      "status": "submitting", "draft_action": t.DRAFT_ACTION_FINAL, "generation_origin": origin,
                      "draft_final_resolution": "1080p", "draft_source": source}
        with mock.patch.object(t._shot_routing, "set_shot_edit_lock") as lock:
            node._sync_render_edit_lock({})
            self.assertFalse(lock.call_args.args[1])
            node._sync_render_edit_lock(checkpoint)
            self.assertFalse(lock.call_args.args[1])
            node.set_parameter_value(t.SEEDANCE_RECOVERY_PARAMETER, checkpoint, emit_change=False)
            self.assertTrue(node._draft_ui_state()["final_preparing"])
            accepted = {**checkpoint, "task_identity": "broker_task", "task_id": CHILD,
                        "stage": "accepted", "status": "running"}
            node._sync_render_edit_lock(accepted)
            self.assertEqual(lock.call_args.args[1], origin)
            node.set_parameter_value(t.SEEDANCE_RECOVERY_PARAMETER, accepted, emit_change=False)
            self.assertFalse(node._draft_ui_state()["final_preparing"])
            node._sync_render_edit_lock({**accepted, "status": "succeeded", "stage": "local_succeeded"})
            self.assertFalse(lock.call_args.args[1])

    def test_paired_read_preserves_the_other_target_and_validates_both_replies(self):
        state_path = f"/api/v1/reviews/tasks/{JOB}/draft-final?resolution="
        for finished, remaining in (("1080p", "4k"), ("4k", "1080p")):
            node = Node()
            keys = {"1080p": f"hmb-draft-final-v1-{JOB}", "4k": f"hmb-draft-final-v1-{JOB}-4k"}
            rows = {quality: projection(node.source, resolution=quality, idempotency_key=key)
                    for quality, key in keys.items()}
            rows[finished].update(state="completed", eligible=False, consumed=True,
                                  child_task_id=CHILD, child_status="completed")
            def reply(request):
                self.assertEqual(request.selector, state_path + "both")
                return {"schema": "hmb-draft-final-scalar-pair-v1", "states": rows}
            node.opener.reply = reply
            with self.subTest(finished=finished):
                result = node.query()
                self.assertEqual([path for _, path, _ in node.opener.calls], [state_path + "both"])
                self.assertEqual({q: row["idempotency_key"] for q, row in result["finals_by_resolution"].items()}, keys)
                self.assertEqual(node._draft_ui_state()["finals_by_resolution"], {finished: "completed", remaining: "available"})
                self.assertTrue(node._draft_ui_state()["final_available"])
                self.assertEqual(node._draft_source_record()["final_jobs"], {finished: CHILD})
                for invalid in ({"owner_user_id": 99}, {"idempotency_key": keys["1080p"]},
                                {"source_task_id": CHILD}, {"resolution": "1080p"}):
                    with self.subTest(invalid=invalid), mock.patch.dict(rows["4k"], invalid):
                        with self.assertRaises(t._BrokerProtocolError):
                            node.query()
                        self.assertFalse(node._draft_ui_state()["final_available"])
                        self.assertEqual(node._draft_source_record()["final_jobs"], {finished: CHILD})

    def test_legacy_broker_falls_back_and_caches_only_unsupported_pair_query(self):
        node = Node()
        state_path = f"/api/v1/reviews/tasks/{JOB}/draft-final?resolution="

        def legacy(request):
            target = request.selector.split("=")[-1]
            if target == "both":
                return urllib.error.HTTPError(request.full_url, 400, "Unsupported query", {}, io.BytesIO(b"{}"))
            return projection(node.source, resolution=target,
                idempotency_key=t._seedance_draft_final_request_id(JOB, target, version=1))

        with mock.patch.object(t, "_DRAFT_FINAL_SCALAR_ENDPOINTS", {}):
            node.opener.reply = legacy
            self.assertTrue(node.bridge.get_draft_final_state(node.source)["eligible"])
            self.assertTrue(node.bridge.get_draft_final_state(node.source)["eligible"])
        self.assertEqual([path for _, path, _ in node.opener.calls],
                         [state_path + target for target in ("both", "1080p", "4k", "1080p", "4k")])

    @staticmethod
    def watch_pair(node, revision, busy=None, quality="1080p"):
        states = {target: projection(node.source, resolution=target,
                  idempotency_key=t._seedance_draft_final_request_id(JOB, target, version=1))
                  for target in t.DRAFT_FINAL_RESOLUTIONS}
        if busy:
            states[quality].update(state=busy, eligible=False, consumed=True,
                                   child_task_id=CHILD, child_status=busy)
        return {"schema": "hmb-draft-final-scalar-pair-v1", "revision": revision, "states": states}

    def test_web_claim_closes_both_buttons_then_only_unused_resolution_reopens(self):
        async def scenario(target):
            node = Node()
            history = []
            sequence = [self.watch_pair(node, c * 64, status, target) for c, status in
                        zip("abcd", (None, "reserved", "running", "completed"))]
            node.opener.reply = lambda request: sequence.pop(0)
            def capture(**kwargs):
                history.append(node._draft_ui_state())
                if not sequence:
                    node._hmb_draft_final_watch_until = 0
            node._sync_seedance_shot_widget.side_effect = capture
            node._hmb_draft_final_watch_until = time.monotonic() + 60
            await node._refresh_draft_final_server_state(node.source, node._draft_final_status_identity(node.source))
            self.assertEqual(len(history), 4)
            self.assertTrue(history[0]["final_available"])
            for state in history[1:3]:
                self.assertFalse(state["final_available"])
                self.assertFalse(state["final_can_prepare"])
                self.assertEqual(state["prepare_final_resolutions"], [])
                self.assertNotIn("revision", state)
            other = "4k" if target == "1080p" else "1080p"
            self.assertEqual(history[-1]["prepare_final_resolutions"], [other])
            self.assertEqual(node._draft_source_record()["final_jobs"], {target: CHILD})
            base = f"/api/v1/reviews/tasks/{JOB}/draft-final?resolution=both"
            self.assertEqual([path for _, path, _ in node.opener.calls], [base] +
                             [base + f"&since={c * 64}&wait=15" for c in "abc"])
            self.assertTrue(all(method == "GET" and timeout >= 20 for method, _, timeout in node.opener.calls))
        for target in t.DRAFT_FINAL_RESOLUTIONS:
            asyncio.run(scenario(target))

    def test_waits_coalesce_without_blocking_submit_preflight_or_sharing_cancellation(self):
        async def scenario():
            node = Node()
            identity = node._draft_final_status_identity(node.source)
            entered, release = threading.Event(), threading.Event()
            def reply(request):
                if "since=" in request.selector:
                    entered.set()
                    if not release.wait(4):
                        raise AssertionError("Unreleased status read")
                return self.watch_pair(node, "b" * 64)
            node.opener.reply = reply
            async def watch():
                return await node.bridge.wait_draft_final_change(node.source, identity, "a" * 64)
            first = asyncio.create_task(watch())
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 2))
                peer = asyncio.create_task(watch())
                await asyncio.sleep(0)
                first.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await first
                result = await asyncio.wait_for(node._query_draft_final_for_command(node.source), 2)
                self.assertEqual(result["revision"], "b" * 64)
            finally:
                release.set()
            self.assertEqual((await peer)["revision"], "b" * 64)
            self.assertEqual(len(node.opener.calls), 2)
        asyncio.run(scenario())

    def test_watch_disallows_stale_credentials_and_falls_back_on_legacy_server(self):
        for behavior in ("login", "legacy", "unrecognized", "pause"):
            node = Node()
            def reply(request):
                if "since=" not in request.selector:
                    return self.watch_pair(node, "bad&wait=1" if behavior == "unrecognized" else "a" * 64)
                if behavior == "login":
                    node.credential = "changed-account"
                    return self.watch_pair(node, "b" * 64, "running")
                code = 400 if behavior == "legacy" else 429
                return urllib.error.HTTPError(request.full_url, code, "Synthetic", {"Retry-After": "70"}, io.BytesIO(b"{}"))
            node.opener.reply = reply
            node._hmb_draft_final_watch_until = time.monotonic() + 60
            identity = node._draft_final_status_identity(node.source)
            asyncio.run(node._refresh_draft_final_server_state(node.source, identity))
            self.assertFalse(node._draft_source_record().get("final_jobs"))
            self.assertEqual(len(node.opener.calls), {"login": 2, "legacy": 3, "unrecognized": 1, "pause": 2}[behavior])
            if behavior == "pause":
                self.assertGreater(node._hmb_draft_final_read_pause[1], time.monotonic() + 60)
                self.assertFalse(node._draft_ui_state()["final_can_prepare"])
            if behavior == "login":
                self.assertFalse(node._draft_ui_state()["final_available"])

    def test_account_change_between_resolution_reads_stops_the_second_request(self):
        node = Node()
        first_path = f"/api/v1/reviews/tasks/{JOB}/draft-final?resolution=both"

        def change_account_after_first_read(request):
            self.assertEqual(request.selector, first_path)
            node.credential = "offline-account-B"
            return projection(node.source, resolution="1080p")

        node.opener.reply = change_account_after_first_read
        with self.assertRaises(t._BrokerAuthenticationError):
            node.bridge.get_draft_final_state(node.source)
        self.assertEqual([(method, path) for method, path, _ in node.opener.calls], [("GET", first_path)])

    def test_concurrent_same_draft_reads_share_one_http_request_and_next_read_is_fresh(self):
        node = Node()
        peer = Node()
        peer.bridge._opener = node.opener
        entered, joining, release = threading.Event(), threading.Event(), threading.Event()

        class ObservedFlight(Future):
            def result(self, timeout=None):
                if not self.done():
                    joining.set()
                return super().result(timeout)

        def hold_read(_request):
            entered.set()
            if not release.wait(3):
                raise AssertionError("Blocked synthetic read")
            return projection(node.source)

        node.opener.reply = hold_read
        with mock.patch.object(t, "Future", ObservedFlight), ThreadPoolExecutor(max_workers=2) as pool:
            leader = pool.submit(node.bridge.get_draft_final_state, node.source)
            try:
                self.assertTrue(entered.wait(2))
                follower = pool.submit(peer.bridge.get_draft_final_state, node.source)
                self.assertTrue(joining.wait(2))
            finally:
                release.set()
            first, second = leader.result(3), follower.result(3)
            self.assertEqual(first, second)
            self.assertIsNot(first, second)
        self.assertEqual(len(node.opener.calls), 1)
        self.assertEqual(peer.opener.calls, [])
        node.query()
        self.assertEqual(len(node.opener.calls), 2)

    def test_resolution_scoped_receipts_survive_reload_and_reject_conflicts(self):
        node = Node()
        completed = projection(node.source, "completed", consumed=True, child_task_id=CHILD, child_status="succeeded")
        available = projection(node.source, expires_at=completed["expires_at"])
        node.opener.reply = {**completed, "finals_by_resolution": {
            "1080p": {**completed, "idempotency_key": t._seedance_draft_final_request_id(JOB, "1080p")},
            "4k": {**available, "idempotency_key": t._seedance_draft_final_request_id(JOB, "4k")},
        }}
        node.query()
        self.assertEqual(node._draft_ui_state()["finals_by_resolution"], {"1080p": "completed", "4k": "available"})
        self.assertEqual(node._draft_source_record()["final_jobs"], {"1080p": CHILD})
        original = deepcopy(node.opener.reply)
        for override in ({"owner_user_id": 89}, {"child_task_id": JOB}, {"child_task_id": "job-" + "f" * 32},
                         {"idempotency_key": t._seedance_draft_final_request_id(JOB, "4k")},
                         {"source_task_id": CHILD}, {"finals_by_resolution": {}},
                         {"expires_at": completed["expires_at"] + 1}):
            node._hmb_draft_final_status_cache = {}
            node.opener.reply = deepcopy(original)
            node.opener.reply["finals_by_resolution"]["1080p"].update(override)
            with self.subTest(override=override), self.assertRaises(t._BrokerProtocolError):
                node.query()
            self.assertFalse(node._draft_ui_state()["final_available"])
            self.assertEqual(node._draft_source_record()["final_jobs"], {"1080p": CHILD})

    def test_legacy_child_with_unknown_resolution_requires_matching_scoped_child(self):
        node = Node()
        node._store_draft_source({**node.source, "final_job_id": CHILD})
        available = projection(node.source)
        scoped = {target: {**available, "idempotency_key": t._seedance_draft_final_request_id(JOB, target)}
                  for target in t.DRAFT_FINAL_RESOLUTIONS}
        node.opener.reply = {**available, "finals_by_resolution": scoped}
        with self.assertRaises(t._BrokerProtocolError):
            node.query()
        scoped["4k"].update(state="completed", consumed=True, eligible=False, child_task_id=CHILD, child_status="succeeded")
        node.query()
        self.assertEqual(node._draft_ui_state()["finals_by_resolution"], {"1080p": "available", "4k": "completed"})

    def test_actual_server_synthetic_projection_contract_all_thirteen_cases(self):
        data = json.loads(Path(__file__).with_name("_hmb_draft_final_state_contract_fixtures.json").read_text(encoding="utf-8"))
        self.assertEqual(data["source_fixture_sha256"], "76e051b1d8705730b812e82b7639276eb70450c47510640393ccfe235f5294b1")
        self.assertEqual(len(data["cases"]), 13)
        source = {**fixture.base.SOURCE, **data["fixture_identity"]}
        source["draft_job_id"] = source.pop("source_task_id")
        for row in data["cases"]:
            with self.subTest(case=row["name"]), mock.patch.object(t.time, "time", return_value=data["fixture_checked_at"]):
                projection = row["projection"]
                if projection["owner_user_id"] is None or projection["source_task_id"] is None:
                    with self.assertRaises(t._BrokerProtocolError):
                        t._seedance_draft_final_state_value(projection, source)
                else:
                    result = t._seedance_draft_final_state_value(projection, source)
                    self.assertEqual(result["state"], projection["state"])
                    self.assertEqual(result["eligible"], projection["state"] == "available")
                    self.assertEqual(result["child_task_id"], projection["child_task_id"])
                    if row["name"] == "completed_after_source_expiry":
                        self.assertEqual(result["state"], "completed")

    def test_local_completed_source_waits_for_get_and_available_arms_without_authored_writes(self):
        node = Node()
        before = deepcopy(node.parameter_values)
        initial = node._draft_ui_state()
        self.assertEqual(initial["final_state"], "checking")
        self.assertFalse(initial["final_available"])
        node.query()
        self.assertTrue(node._draft_ui_state()["final_available"])
        self.assertEqual(node.parameter_values, before)

    def test_unverified_legacy_draft_id_is_preserved_without_arming_final(self):
        node = Node(shot=False)
        node._store_draft_source(dict(fixture.base.SOURCE))
        state = node._draft_ui_state()
        self.assertFalse(state["final_available"])
        self.assertFalse(state["source_completed"])
        self.assertEqual(state["job_id"], JOB)

    def test_same_draft_web_running_disables_completed_hides_and_keeps_child(self):
        node = Node()
        node.query()
        for state, status, visible in (("reserved", "submitting", True), ("running", "downloading", True),
                                       ("completed", "completed", False)):
            node.opener.reply = projection(node.source, state, consumed=True, child_task_id=CHILD, child_status=status)
            node.query()
            ui = node._draft_ui_state()
            self.assertEqual((ui["final_state"], ui["final_visible"], ui["final_task_id"]), (state, visible, CHILD))
            self.assertFalse(ui["final_available"])
            self.assertTrue(ui["source_completed"])
            self.assertNotIn("final_resolution", ui)  # Another client chose the resolution.
        self.assertEqual(node._draft_source_record()["final_job_id"], CHILD)

    def test_inline_header_projection_is_bound_to_completed_source(self):
        node = Node()
        node._store_draft_source({**node.source, "final_request_id": t._seedance_draft_final_request_id(JOB), "final_resolution": "4k"})
        node.opener.reply = projection(node.source, "completed", consumed=True, child_task_id=CHILD, child_status="completed")
        node.query()
        result = node._draft_ui_state()
        self.assertEqual((result["job_id"], result["final_task_id"], result["final_resolution"]), (JOB, CHILD, "4k"))
        self.assertTrue(result["source_completed"])
        self.assertFalse(result["final_available"])
        node.source_connected = False
        self.assertFalse(node._draft_ui_state()["source_completed"])
        self.assertNotIn("final_resolution", node._draft_ui_state())

    def test_unknown_keeps_child_and_idempotency_identity_never_arms(self):
        node = Node()
        node.opener.reply = projection(node.source, "unknown", child_task_id=CHILD, child_status=None)
        result = node.query()
        self.assertEqual(result["idempotency_key"], t._seedance_draft_final_request_id(JOB))
        self.assertFalse(node._draft_ui_state()["final_available"])
        self.assertTrue(node._draft_ui_state()["final_visible"])

    def test_stale_available_and_expiry_cannot_clear_known_consumed_child(self):
        node = Node()
        node.opener.reply = projection(node.source, "completed", consumed=True, child_task_id=CHILD, child_status="completed")
        node.query()
        for late in (projection(node.source), projection(node.source, "expired")):
            node.opener.reply = late
            node.query()
            ui = node._draft_ui_state()
            self.assertFalse(ui["final_available"])
            self.assertFalse(ui["final_visible"])
            self.assertEqual(ui["final_task_id"], CHILD)

    def test_existing_final_recovery_keeps_server_child_after_reload_without_cache(self):
        node = Node()
        recovered = {**node.source, "final_request_id": t._seedance_draft_final_request_id(JOB)}
        node._generation_recovery_state = mock.Mock(return_value={"draft_source": recovered})
        node.opener.reply = projection(node.source, "completed", consumed=True,
                                      child_task_id=CHILD, child_status="completed")
        node.query()
        node._hmb_draft_final_status_cache = {}
        self.assertEqual(node._draft_source_record()["final_job_id"], CHILD)
        self.assertFalse(node._draft_ui_state()["final_available"])
        self.assertFalse(node._draft_ui_state()["final_visible"])

    def test_response_account_and_source_switches_are_discarded(self):
        for change in ("account", "source", "project", "origin"):
            with self.subTest(change=change):
                node = Node()
                def late(request):
                    result = projection(node.source)
                    if change == "account":
                        node.credential = "offline-account-B"
                    elif change == "source":
                        node._store_draft_source(fixture.completed_source(node, draft_job_id="job-" + "d" * 32))
                    elif change == "project":
                        node.current_project = {"project_id": "katuri8", "project_name": "까투리8"}
                    else:
                        node.bridge._server_url = "http://127.0.0.1:8089"
                    return result
                node.opener.reply = late
                if change == "account":
                    with self.assertRaises(t._BrokerAuthenticationError):
                        node.query()
                elif change in {"source", "origin"}:
                    with self.assertRaises(t._BrokerProtocolError):
                        node.query()
                elif change == "project":
                    node.query()
                    self.assertFalse(node._draft_ui_state()["final_available"])

    def test_new_native_draft_rearms_but_web_source_never_overwrites_owner(self):
        node = Node()
        node.opener.reply = projection(node.source, "consumed", consumed=True, child_task_id=CHILD, child_status="failed")
        node.query()
        old = deepcopy(node.parameter_values)
        view = t._HMBWebRerenderExecution.read_view(node)
        view._store_draft_source(fixture.completed_source(node, draft_job_id="job-" + "e" * 32))
        self.assertEqual(node.parameter_values, old)
        self.assertFalse(view._draft_ui_state()["final_available"])
        source = fixture.completed_source(node, draft_job_id="job-" + "d" * 32)
        node._store_draft_source(source)
        node.opener.reply = projection(source)
        self.assertFalse(node._draft_ui_state()["final_available"])
        node.query()
        self.assertTrue(node._draft_ui_state()["final_available"])

    def test_retry_after_blocks_same_draft_reads_and_survives_preflight_wrapper(self):
        for code in (429, 503):
            with self.subTest(code=code):
                node = Node()
                node.opener.reply = lambda request: urllib.error.HTTPError(
                    request.full_url, code, "synthetic", {"Retry-After": "15"}, io.BytesIO(b"{}"))
                with self.assertRaises(t._BrokerError) as caught:
                    node.query()
                wrapped = t._DraftFinalPreflightError("preflight")
                wrapped.__cause__ = caught.exception
                self.assertEqual(t._draft_final_retry_delay(wrapped), 15)
                calls = list(node.opener.calls)
                node.opener.reply = projection(node.source)
                with self.assertRaises(t._DraftFinalPreflightError):
                    node.query()
                self.assertEqual(node.opener.calls, calls)
                identity, _ = node._hmb_draft_final_read_pause
                node._hmb_draft_final_read_pause = (identity, time.monotonic() - 1)
                self.assertTrue(node.query()["eligible"])

    def test_401_and_http_errors_are_read_only_and_preserve_consumption(self):
        for code in (401, 403, 404, 429, 503):
            with self.subTest(code=code):
                node = Node()
                node._store_draft_source({**node.source, "final_request_id": t._seedance_draft_final_request_id(JOB)})
                node.bridge._clear_access_token = mock.Mock(side_effect=AssertionError("Credential deletion"))
                node.opener.reply = urllib.error.HTTPError(fixture.ORIGIN + "/x", code, "synthetic", {}, io.BytesIO(b"{}"))
                with self.assertRaises(t._BrokerError):
                    node.query()
                self.assertFalse(node._draft_ui_state()["final_available"])
                self.assertIn("final_request_id", node._draft_source_record())
                node.bridge._clear_access_token.assert_not_called()

    def test_malformed_or_wrong_identity_never_arms(self):
        node = Node()
        base = projection(node.source)
        for changes in ({"source_task_id": CHILD}, {"project_id": "katuri8"}, {"owner_user_id": None},
                        {"eligible": 1}, {"consumed": None}, {"checked_at": True},
                        {"checked_at": int(time.time()) - 301},
                        {"idempotency_key": "job-" + "f" * 32}, {"state_schema": "future"},
                        {"child_task_id": CHILD}, {"child_status": "completed"},
                        {"expires_at": None}, {"expires_at": int(time.time()) - 1},
                        {"state": "future"}, {"is_draft": False},
                        {"state": "running", "eligible": False, "consumed": True},
                        {"state": "completed", "eligible": False, "child_task_id": CHILD,
                         "child_status": "completed", "consumed": False}):
            with self.subTest(changes=changes):
                node.opener.reply = {**base, **changes}
                with self.assertRaises(t._BrokerProtocolError):
                    node.query()
                self.assertFalse(node._draft_ui_state()["final_available"])

    def test_owner_drift_locks_without_erasing_stable_owner_even_after_get_failure(self):
        node = Node()
        node.query()
        for owner in (8, 9):
            node.opener.reply = projection(node.source, owner_user_id=owner)
            with self.assertRaises(t._BrokerProtocolError):
                node.query()
            self.assertEqual(node._hmb_draft_final_status_cache["owner_user_id"], 7)
            self.assertEqual(node._draft_ui_state()["final_state"], "unknown")
            self.assertFalse(node._draft_ui_state()["final_available"])

    def test_get_failure_immediately_disables_previously_available_cache(self):
        node = Node()
        node.query()
        self.assertTrue(node._draft_ui_state()["final_available"])
        node.opener.reply = urllib.error.URLError("synthetic timeout")
        with self.assertRaises(t._BrokerError):
            node.query()
        self.assertEqual(node._draft_ui_state()["final_state"], "unknown")
        self.assertFalse(node._draft_ui_state()["final_available"])

    def test_expired_cache_requests_ui_watch_without_scheduling_any_http(self):
        node = Node()
        node.query()
        calls = len(node.opener.calls)
        node._hmb_draft_final_status_cache["received_at"] -= t._DRAFT_FINAL_STATUS_DISPLAY_SECONDS + 1
        ui = node._draft_ui_state()
        self.assertEqual(ui["final_state"], "checking")
        self.assertFalse(ui["final_available"])
        self.assertEqual(len(node.opener.calls), calls)
        node._schedule_draft_final_status_sync.assert_not_called()

    def test_one_command_reads_once_and_completed_receipt_disarms_widget(self):
        async def scenario():
            node = Node()
            identity = node._draft_final_status_identity(node.source)
            await node._refresh_draft_final_server_state(node.source, identity)
            self.assertEqual(len(node.opener.calls), 1)
            self.assertTrue(node._draft_ui_state()["status_watch"])
            node.opener.reply = projection(node.source, "completed",
                consumed=True, child_task_id=CHILD, child_status="completed")
            await node._refresh_draft_final_server_state(node.source, identity)
            self.assertEqual(len(node.opener.calls), 2)
            self.assertEqual(node._sync_seedance_shot_widget.call_count, 2)
            self.assertFalse(node._draft_ui_state()["final_visible"])
            self.assertFalse(node._draft_ui_state().get("status_watch", False))
        asyncio.run(scenario())

    def test_denied_read_does_not_fall_back_or_clear_credential_and_next_command_recovers(self):
        async def scenario(status):
            node = Node()
            node._store_draft_source({**node.source, "final_request_id": t._seedance_draft_final_request_id(JOB)})
            identity = node._draft_final_status_identity(node.source)
            node.bridge._clear_access_token = mock.Mock()
            node.opener.reply = lambda request: urllib.error.HTTPError(
                request.full_url, status, "Denied", {}, io.BytesIO(b"{}"))
            await node._refresh_draft_final_server_state(node.source, identity)
            self.assertEqual(node._hmb_draft_final_status_cache["value"]["state"], "unknown")
            self.assertFalse(node._draft_ui_state()["final_available"])
            self.assertEqual(len(node.opener.calls), 1)
            self.assertEqual(node._draft_source_record()["final_request_id"], t._seedance_draft_final_request_id(JOB))
            node.bridge._clear_access_token.assert_not_called()
            node.opener.reply = projection(node.source, "completed",
                consumed=True, child_task_id=CHILD, child_status="completed")
            await node._refresh_draft_final_server_state(node.source, identity)
            self.assertEqual([call[0] for call in node.opener.calls], ["GET", "GET"])
            self.assertEqual(node._draft_ui_state()["final_state"], "completed")
        for status in (401, 403, 404):
            with self.subTest(status=status):
                asyncio.run(scenario(status))

    def test_credential_change_retires_the_old_refresh_command(self):
        async def scenario():
            node = Node()
            old_identity = node._draft_final_status_identity(node.source)
            node.credential = "offline-account-B"
            await node._refresh_draft_final_server_state(node.source, old_identity)
            self.assertEqual(node.opener.calls, [])
            self.assertFalse(node._draft_ui_state()["final_available"])
            await node._refresh_draft_final_server_state(node.source, node._draft_final_status_identity(node.source))
            self.assertEqual([call[0] for call in node.opener.calls], ["GET"])
        asyncio.run(scenario())

    def test_result_refresh_republishes_verified_final_after_releasing_busy_state(self):
        async def scenario():
            node = Node()
            await node._query_draft_final_server_state(node.source)
            published = []
            node._sync_seedance_shot_widget.side_effect = lambda **_kw: published.append(node._draft_ui_state())

            async def recover():
                self.assertTrue(node._generation_refresh_running)
                node._sync_seedance_shot_widget(emit_change=True)

            node._refresh_async = recover
            with fixture.engine_loop_patch(asyncio.get_running_loop()):
                self.assertTrue(node._on_refresh_clicked(None, None).success)
                async with asyncio.timeout(2):
                    while len(published) < 2:
                        await asyncio.sleep(.002)
                self.assertEqual([state["final_available"] for state in published], [False, True])
            self.assertFalse(node._generation_refresh_running)

        asyncio.run(scenario())

    def test_display_cache_stays_stable_between_unchanged_visible_reads(self):
        node = Node()
        node.query()
        node._hmb_draft_final_status_cache["received_at"] -= 180
        self.assertTrue(node._draft_ui_state()["final_available"])
        self.assertEqual(len(node.opener.calls), 1)
        node._schedule_draft_final_status_sync.assert_not_called()

    def test_unrelated_preview_busy_hides_old_final_and_has_no_native_cancel(self):
        node = Node()
        node.opener.reply = projection(node.source, "running", consumed=True, child_task_id=CHILD, child_status="running")
        node.query()
        node._generation_run_active.set()
        node._hmb_active_draft_action = t.DRAFT_ACTION_PREVIEW
        ui = node._draft_ui_state()
        self.assertFalse(ui["final_visible"])
        self.assertFalse(ui["final_busy"])
        self.assertFalse(ui["cancel_available"])

    def test_only_project_switch_never_arms_final_or_rewrites_the_original_draft_project(self):
        node = Node(shot=False)
        self.assertFalse(node._draft_ui_state()["final_available"])
        node.current_project = {"project_id": "katuri8", "project_name": "까투리8"}
        self.assertFalse(node._draft_ui_state()["final_available"])
        with self.assertRaisesRegex(ValueError, "project does not match"):
            node._validated_draft_final_source()
        node._hmb_generation_project = mock.Mock(side_effect=t._ProjectSelectionRequired("no project source"))
        self.assertFalse(node._draft_ui_state()["final_available"])
        self.assertEqual(node._draft_source_record()["project_id"], node.source["project_id"])
        node._hmb_generation_project = mock.Mock(side_effect=ValueError("invalid registered project route"))
        self.assertFalse(node._draft_ui_state()["final_available"])

    def test_click_forces_fresh_get_and_web_consumed_draft_never_posts(self):
        async def scenario():
            node = Node()
            node.opener.reply = projection(node.source, "completed", consumed=True, child_task_id=CHILD, child_status="completed")
            node.bridge.generate_seedance = mock.Mock(side_effect=AssertionError("Duplicate Final create"))
            # Run the real process until the new authenticated advisory gate.
            node._ensure_broker_connected = mock.AsyncMock(return_value=node.bridge)
            manager = mock.Mock(spec=["check_for_existing_running_flow"])
            manager.check_for_existing_running_flow.return_value = False
            with fixture.run_boundaries(node), mock.patch.object(t.GriptapeNodes, "FlowManager", return_value=manager):
                await node._run_draft_final(node._draft_source_record(), "native-final-click")
            manager.check_for_existing_running_flow.assert_called()
            node.bridge.generate_seedance.assert_not_called()
            self.assertTrue(node.opener.calls, node._set_status_results.call_args_list)
            self.assertEqual(node.opener.calls[0][0], "GET")
            self.assertFalse(node._draft_ui_state()["final_visible"])
        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
