"""Kling terminal status and local-save recovery, without provider requests."""

import ast
import asyncio
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, PropertyMock, patch

import httpx

from _hmb_seedance_clean_ci_stubs import install_clean_ci_griptape_stubs


ROOT = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
install_clean_ci_griptape_stubs()
import HMBSeedanceGeneration as target
import _hmb_video_tools as delivery


JOB = "11111111-2222-4333-8444-555555555555"


def network_error():
    error = OSError("unexpected network error")
    error.winerror = 59
    return error


class RendererImportBoundaries(unittest.TestCase):
    def test_native_adapters_do_not_import_another_renderer(self):
        boundaries = {
            "_hmb_kling_generation": ("_hmb_seedance", "HMBSeedanceGeneration"),
            "_hmb_kling_native": ("_hmb_seedance", "HMBSeedanceGeneration"),
            "_hmb_seedance_managed": ("_hmb_kling", "HMBSeedanceGeneration"),
            "_hmb_native_video_transport": ("_hmb_seedance", "_hmb_kling", "HMBSeedanceGeneration"),
            "_hmb_video_delivery": ("_hmb_seedance", "_hmb_kling", "HMBSeedanceGeneration"),
        }
        for module, forbidden in boundaries.items():
            tree = ast.parse((ROOT / f"{module}.py").read_text(encoding="utf-8"))
            for statement in ast.walk(tree):
                if isinstance(statement, ast.Import):
                    imported = [name.name for name in statement.names]
                elif isinstance(statement, ast.ImportFrom) and statement.module:
                    imported = [statement.module]
                else:
                    continue
                for name in imported:
                    self.assertFalse(name.startswith(forbidden), f"{module} imports {name}")


class VerifiedVideoDelivery(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.raw = base / "local-master.mov"
        self.raw.write_bytes(b"verified complete source")
        self.fingerprint = hashlib.sha256(self.raw.read_bytes()).hexdigest()
        self.path = base / "output" / "shot.mov"
        self.path.parent.mkdir()
        self.path.write_bytes(b"previous output")
        self.node = target.HMBSeedanceGeneration
        self.destination = SimpleNamespace(_create_parents=False)
        self.enterContext(patch.object(self.node, "_output_destination_policy", return_value=target.ExistingFilePolicy.OVERWRITE))
        self.enterContext(patch.object(self.node, "_output_destination_candidate_records",
                                      side_effect=lambda *_: iter([(self.path, None)])))
        self.enterContext(patch.object(self.node, "_published_generation_file", side_effect=lambda _, path, index: path))
        # A mounted share cannot link a file from the local volume.
        self.enterContext(patch.object(delivery.os, "link", side_effect=OSError("different volume")))

    def publish(self):
        return asyncio.run(self.node._publish_verified_video(self.destination, self.raw, "mov", self.fingerprint))

    def test_copy_winerror_59_retries_once_then_validates_contents(self):
        original = shutil.copyfileobj
        calls = []
        def interrupted(source, output, **options):
            calls.append(output.name)
            if len(calls) == 1:
                output.write(b"partial")
                raise network_error()
            original(source, output, **options)
        with patch.object(delivery.shutil, "copyfileobj", side_effect=interrupted):
            self.assertEqual(self.publish(), self.path)
        self.assertEqual(len(set(calls)), 2)
        self.assertEqual(self.path.read_bytes(), self.raw.read_bytes())
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_permanent_denied_short_copy_and_repeated_transient_preserve_existing(self):
        def short(source, output, **options):
            output.write(source.read(1))
        for failure, expected, count in ((PermissionError("denied"), "permission_denied", 1),
                                          (short, "destination_error", 1),
                                          (network_error(), "share_unavailable", 2)):
            with self.subTest(kind=expected), patch.object(delivery.shutil, "copyfileobj", side_effect=failure) as copy:
                with self.assertRaises(target._VideoDestinationError) as captured:
                    self.publish()
                self.assertEqual(captured.exception.save_failure["kind"], expected)
                self.assertEqual(copy.call_count, count)
                self.assertEqual(self.path.read_bytes(), b"previous output")
                self.assertEqual(self.raw.read_bytes(), b"verified complete source")
                self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_atomic_replace_denied_and_cleanup_failure_preserve_original_exception(self):
        original = Path.unlink
        def cannot_clean(path, **kwargs):
            if ".partial" in path.name:
                raise network_error()
            return original(path, **kwargs)
        with (patch.object(os, "replace", side_effect=PermissionError("replacement denied")),
              patch.object(Path, "unlink", cannot_clean), self.assertLogs(delivery.__name__, level="WARNING")):
            with self.assertRaises(target._VideoDestinationError) as captured:
                self.publish()
        self.assertEqual(captured.exception.save_failure["kind"], "permission_denied")
        self.assertEqual(self.path.read_bytes(), b"previous output")
        self.assertEqual(self.raw.read_bytes(), b"verified complete source")

    def test_lost_commit_reply_reconciles_same_name_and_generation(self):
        replace = os.replace
        def committed(source, dest):
            replace(source, dest)
            raise network_error()
        with patch.object(os, "replace", side_effect=committed) as commit:
            self.assertEqual(self.publish(), self.path)
            commit.assert_called_once()
            with patch.object(self.node, "_video_matches_media", return_value=False):
                with self.assertRaises(target._VideoDestinationError) as captured:
                    self.publish()
            exc = captured.exception
            pending = {"generation_id": JOB, "path": exc.pending_path, "sha256": exc.pending_sha256}
            result = self.node._recover_pending_delivery(self.destination, "mov", JOB, pending)
            self.assertEqual(result, (self.path, self.fingerprint))
            self.assertIsNone(self.node._recover_pending_delivery(self.destination, "mov", "another-job", pending))
            self.assertEqual(commit.call_count, 2)


class KlingFailureTests(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.raw = Path(self.temp) / "result.mp4"
        self.raw.write_bytes(b"existing provider result")
        self.saved = Path(self.temp) / "result.mov"
        self.button = SimpleNamespace(hide=False, hide_property=False)
        self.values = {target.KLING_4_CHECKPOINT: {}, target.KLING_4_RESUME: ""}
        node = self.node = object.__new__(target.HMBSeedanceGeneration)
        node._uses_local_kling = lambda: True
        node.get_parameter_by_name = lambda name: self.button if name == "generation_refresh" else self.values.get(name, {})
        node.get_parameter_value = self.values.get
        node.set_parameter_value = self.values.__setitem__
        node.parameter_output_values = {}
        node._runtime_node_is_live = lambda **_: True
        node._hmb_generation_preview_state = {}
        node._local_original_generation_preview = lambda: None
        node._set_generation_status = Mock(side_effect=self.preview)
        node._set_status_results = Mock()
        node._restore_local_kling_success_preview = lambda _: False
        node._resolve_exact_shot_generation_inputs = lambda _: {"model_id": target.KLING_4_MODEL_ID, "project_id": "superwings12"}
        node._get_parameters = dict
        node._kling_output_sound_tracks = lambda _: []
        node._require_local_kling_shot = lambda _: ("", {})
        node._validate_local_kling_inputs = lambda _: self.native
        node._selected_broker_server_url = lambda: ""
        node._build_kling_output_destination = lambda: self.saved
        node._kling_retry_output_destination = lambda _: self.saved
        node._pin_kling_output = lambda *_: None
        node._kling_raw_media = lambda _: self.raw
        node._preflight_kling_mov_export = lambda _: None
        node._resume_local_kling_reports = lambda: None
        node._set_safe_defaults = lambda: None
        node._begin_generation_preview = lambda: None
        node._publish_generation_preview = Mock()
        node._save_native_to_recovery = lambda *_: None
        node._publish_delivery_mov = AsyncMock(side_effect=OSError("disk full"))
        node._saved_video_path = Path
        node._enqueue_local_kling_report = lambda *_: None
        node._watch_local_kling_publication = lambda *_: None
        node._record_completed_video_source = lambda *_: None
        node._publish_local_kling_success_preview = Mock()
        node._hmb_generation_media_revision = 0
        node._native_local_video_preview_artifact = lambda artifact: artifact
        self.enterContext(patch.object(type(node), "is_cancellation_requested",
                                      new_callable=PropertyMock, create=True, return_value=False))
        node._await_render_source_read = self.run_blocking
        node._run_blocking_generation_stage = self.run_blocking
        self.enterContext(patch.object(target, "_only_review_shot", return_value=None))
        self.native = SimpleNamespace(parameter_output_values={}, _execution_succeeded=False,
            get_parameter_value=lambda name: "hdr" if name == "dynamic_range" else "proxy client error",
            _handle_terminal_status=Mock(side_effect=RuntimeError("proxy client error")),
            _refresh_render_status=Mock(), _handle_submission_error=Mock())
        self.stock = self.enterContext(patch("_hmb_kling_native.stock_node", return_value=self.native))

    async def run_blocking(self, function, *args):
        return function(*args)

    def preview(self, status, *, generation_id, preview_action):
        self.node._hmb_generation_preview_state = {
            "phase": self.node._generation_preview_phase_for_status(status),
            "job_id": generation_id, "action": preview_action,
        }

    def emit(self, status, code=None):
        self.native.parameter_output_values.update(generation_id=JOB, generation_status=status)
        self.native._handle_terminal_status(status, {"status_detail": {"provider_status_code": code}})

    def run_stock(self, side_effect):
        with patch("_hmb_kling_native.run_stock", side_effect=side_effect):
            asyncio.run(self.node._process_local_kling())

    def test_kling_dispatch_never_enters_seedance(self):
        with (patch.object(self.node, "_process_local_kling", new_callable=AsyncMock) as kling,
              patch.object(self.node, "_uses_managed_seedance", side_effect=AssertionError("Seedance was reached"))):
            asyncio.run(self.node._process_generation())
        kling.assert_awaited_once_with()

    def test_seedance_refresh_does_not_follow_a_stale_kling_output_id(self):
        checkpoint = {"generation_id": JOB, "status": "result_failed"}
        self.values[target.KLING_4_CHECKPOINT] = checkpoint
        self.node.parameter_output_values["generation_id"] = JOB
        self.node._uses_local_kling = lambda: False
        self.node._generation_run_active = SimpleNamespace(is_set=lambda: False)
        self.node._generation_recovery_blocks_new_submission = lambda: False
        self.node._managed_seedance_pending = lambda: True
        self.node._process_managed_seedance = AsyncMock()
        self.node._process_local_kling = AsyncMock(side_effect=AssertionError("Kling was reached"))

        asyncio.run(self.node._refresh_async())

        self.node._process_managed_seedance.assert_awaited_once_with(refresh=True)
        self.node._process_local_kling.assert_not_called()
        self.assertEqual(self.values[target.KLING_4_CHECKPOINT], checkpoint)

    def test_unregistered_renderer_never_falls_back_to_existing_providers(self):
        self.values["model_id"] = "unregistered-model"
        self.node._uses_local_kling = lambda: False
        self.node._generation_run_active = SimpleNamespace(is_set=lambda: False)
        self.node._process_managed_seedance = AsyncMock()
        self.node._process_local_kling = AsyncMock()
        self.node._process_generation_impl = AsyncMock()

        asyncio.run(self.node._aprocess_impl())
        asyncio.run(self.node._refresh_async())
        with self.assertRaisesRegex(ValueError, target.UNSUPPORTED_VIDEO_RENDERER):
            asyncio.run(self.node._process_generation())

        for execute in (self.node._process_managed_seedance, self.node._process_local_kling,
                        self.node._process_generation_impl):
            execute.assert_not_called()

    def assert_terminal(self, expected_code, status="failed"):
        checkpoint = self.values[target.KLING_4_CHECKPOINT]
        self.assertEqual(checkpoint["status"], status)
        self.assertEqual(checkpoint.get("provider_status_code"), expected_code)
        self.assertTrue(self.button.hide and self.button.hide_property)
        self.assertEqual(self.node._hmb_generation_preview_state["action"], "none")
        preview = target._seedance_generation_preview_value(self.node._generation_preview_for_widget())
        self.assertEqual(preview["action"], "none")
        details = self.node._set_status_results.call_args.kwargs["result_details"]
        self.assertNotIn("다시 불러", details)
        self.assertNotIn("저장에 실패", details)
        self.assertEqual(self.node._local_kling_refresh_id(), "")
        if expected_code == 429:
            self.assertIn("Griptape 공급자 요청 제한(HTTP 429)으로 Kling 생성이 실패했습니다.", details)
            self.assertEqual(preview["guidance"], target.KLING_4_RATE_LIMIT_MESSAGE)

    def test_poll_rate_limit_survives_native_exception_restart_and_refresh_attempt(self):
        async def run(*_, **__):
            self.emit("ERRORED", 429)

        self.run_stock(run)
        self.assert_terminal(429)
        self.node._publish_delivery_mov.assert_not_awaited()
        self.node._hmb_generation_preview_state = {}
        self.button.hide = self.button.hide_property = False
        self.node._sync_kling_refresh_visibility()
        self.assertTrue(self.node._restore_local_kling_preview(None))
        self.assert_terminal(429)
        asyncio.run(self.node._process_local_kling(refresh=True))
        self.stock.assert_not_called()

    def test_manual_lookup_hides_the_controls_once_provider_confirms_failure(self):
        self.values[target.KLING_4_CHECKPOINT] = {"generation_id": JOB, "status": "result_failed"}
        self.raw.unlink()

        async def refresh():
            self.native.parameter_output_values["generation_status"] = "FAILED"
            self.native._refresh_render_status(JOB, "FAILED", {"status_detail": {"provider_status_code": "429"}})

        self.native._refresh_async = refresh
        asyncio.run(self.node._process_local_kling(refresh=True))
        self.assert_terminal(429)

    def test_submission_rate_limit_has_no_retrieval_id(self):
        async def run(*_, **__):
            request = httpx.Request("POST", "https://example.invalid/generations")
            try:
                httpx.Response(429, request=request).raise_for_status()
            except httpx.HTTPStatusError as cause:
                error = RuntimeError("request throttled")
                error.__cause__ = cause
                self.native._handle_submission_error(error)

        self.run_stock(run)
        self.assert_terminal(429)
        self.assertEqual(self.values[target.KLING_4_CHECKPOINT]["generation_id"], "")

    def test_other_provider_errors_and_remote_cancel_are_terminal(self):
        for status in ("FAILED", "CANCELLED"):
            async def run(*_, **__):
                self.emit(status, 400)

            self.run_stock(run)
            self.assert_terminal(400, "cancelled" if status == "CANCELLED" else "failed")

    def _recover_publication(self, *, change_session=False, timeout=False, queued=True):
        node, native = self.node, self.native
        scope = {"project_id": "superwings12", "report_session": "b" * 32}
        node._pin_local_kling_report = lambda cp, *_: cp.update(report=dict(scope))
        node._enqueue_local_kling_report = Mock(return_value=queued)
        native.get_parameter_value = {"model_name": "kling-4.0"}.get
        native._reference_image_inputs = lambda: []
        native._submit_generation = AsyncMock(return_value=JOB)
        payload = {"settings": {}, "contents": [{"type": "prompt", "text": "Original final text"}]}

        async def complete():
            native.parameter_output_values.update(generation_id=JOB, generation_status="COMPLETED", video_url=self.raw)
            native._execution_succeeded = True
            self.raw.write_bytes(b"existing provider result")

        async def run(*_, **__):
            await native._submit_generation(payload, {}, "kling-4.0")
            if timeout:
                native.parameter_output_values.update(generation_id=JOB, generation_status="timed_out")
                self.raw.unlink()
            else:
                await complete()

        self.run_stock(run)
        node._enqueue_local_kling_report.assert_not_called()
        cp = self.values[target.KLING_4_CHECKPOINT]
        self.assertNotIn("Original final text", str(cp))
        payload["contents"][0]["text"] = "New unrelated edit"
        if change_session:
            cp["report"]["report_session"] = "c" * 32
        native._refresh_async = complete
        node._publish_delivery_mov = AsyncMock(return_value=(
            SimpleNamespace(resolve=lambda: str(self.saved), name=self.saved.name, location=str(self.saved)), "a" * 64))
        asyncio.run(node._process_local_kling(refresh=True))
        native._submit_generation.assert_awaited_once()
        self.assertEqual(self.values[target.KLING_4_CHECKPOINT]["status"], "succeeded")
        node._enqueue_local_kling_report.assert_called_once()
        return node._enqueue_local_kling_report.call_args.args[-1]

    def test_mov_recovery_keeps_original_submitted_text(self):
        self.assertEqual(self._recover_publication().prompt, "Original final text")
        self.assertFalse(self.node._hmb_kling_input_capture[1])

    def test_source_persistence_failure_keeps_capture_and_movie_success(self):
        snapshot = self._recover_publication(queued="sources_capture_failed")
        self.assertIs(self.node._hmb_kling_input_capture[1][JOB], snapshot)
        self.assertTrue(self.node._set_status_results.call_args.kwargs["was_successful"])
        self.assertNotIn(snapshot.prompt, str(self.values[target.KLING_4_CHECKPOINT]))
        self.assertNotIn(snapshot.prompt, self.node._set_status_results.call_args.kwargs["result_details"])

    def test_timeout_recovery_keeps_original_submitted_text(self):
        self.assertEqual(self._recover_publication(timeout=True).prompt, "Original final text")

    def test_recovery_cannot_borrow_another_report_session(self):
        self.assertIsNone(self._recover_publication(change_session=True))

    def test_actual_save_failure_keeps_same_job_and_hdr_mov_recovery(self):
        async def run(*_, **__):
            self.native.parameter_output_values.update(generation_id=JOB, generation_status="COMPLETED", video_url=self.raw)
            self.native._execution_succeeded = True

        self.node._publish_delivery_mov.side_effect = target._VideoDestinationError(network_error())
        self.run_stock(run)
        checkpoint = self.values[target.KLING_4_CHECKPOINT]
        self.assertEqual((checkpoint["generation_id"], checkpoint["status"]), (JOB, "result_failed"))
        self.assertEqual(checkpoint["save_failure"], {"kind": "share_unavailable", "winerror": 59})
        self.assertEqual(self.node._hmb_generation_preview_state["action"], "refresh_existing")
        self.assertFalse(self.button.hide or self.button.hide_property)
        self.assertIn("영상 저장에 실패했습니다", self.node._set_status_results.call_args.kwargs["result_details"])
        self.assertTrue(self.raw.is_file())

        self.node._hmb_generation_preview_state = {}
        self.assertTrue(self.node._restore_local_kling_preview(None))
        self.assertEqual(self.node._hmb_generation_preview_state["action"], "refresh_existing")

        async def save_again(raw, destination, **options):
            self.assertEqual((raw, destination), (self.raw, self.saved))
            self.assertTrue(options["preserve_hdr"])
            return SimpleNamespace(resolve=lambda: str(self.saved), name=self.saved.name, location=str(self.saved)), "sha"

        self.node._publish_delivery_mov.side_effect = save_again
        asyncio.run(self.node._process_local_kling(refresh=True))
        self.stock.assert_not_called()
        self.assertEqual(self.values[target.KLING_4_CHECKPOINT]["status"], "succeeded")
        self.assertNotIn("save_failure", self.values[target.KLING_4_CHECKPOINT])


if __name__ == "__main__":
    unittest.main()
