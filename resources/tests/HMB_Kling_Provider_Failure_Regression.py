"""Kling terminal status and local-save recovery, without provider requests."""

import asyncio
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx

from _hmb_seedance_clean_ci_stubs import install_clean_ci_griptape_stubs


ROOT = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
install_clean_ci_griptape_stubs()
import HMBSeedanceGeneration as target


JOB = "11111111-2222-4333-8444-555555555555"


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
        node._save_kling_native_to_recovery = lambda *_: None
        node._publish_kling_mov = AsyncMock(side_effect=OSError("disk full"))
        node._kling_saved_media = Path
        node._enqueue_local_kling_report = lambda *_: None
        node._watch_local_kling_publication = lambda *_: None
        node._record_completed_video_source = lambda *_: None
        node._publish_local_kling_success_preview = Mock()
        node._hmb_generation_media_revision = 0
        node._native_local_video_preview_artifact = lambda artifact: artifact
        node.is_cancellation_requested = False
        node._await_render_source_read = self.run_blocking
        node._run_blocking_generation_stage = self.run_blocking
        self.enterContext(patch.object(target, "_only_review_shot", return_value=None))
        self.native = SimpleNamespace(parameter_output_values={}, _execution_succeeded=False,
            get_parameter_value=lambda name: "hdr" if name == "dynamic_range" else "proxy client error",
            _handle_terminal_status=Mock(side_effect=RuntimeError("proxy client error")),
            _refresh_render_status=Mock(), _handle_submission_error=Mock())
        self.stock = self.enterContext(patch.object(target._managed_seedance, "stock_node", return_value=self.native))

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
        with patch.object(target._managed_seedance, "run_stock", side_effect=side_effect):
            asyncio.run(self.node._process_local_kling())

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
        self.node._publish_kling_mov.assert_not_awaited()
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

    def test_actual_save_failure_keeps_same_job_and_hdr_mov_recovery(self):
        async def run(*_, **__):
            self.native.parameter_output_values.update(generation_id=JOB, generation_status="COMPLETED", video_url=self.raw)
            self.native._execution_succeeded = True

        self.run_stock(run)
        checkpoint = self.values[target.KLING_4_CHECKPOINT]
        self.assertEqual((checkpoint["generation_id"], checkpoint["status"]), (JOB, "result_failed"))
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

        self.node._publish_kling_mov.side_effect = save_again
        asyncio.run(self.node._process_local_kling(refresh=True))
        self.stock.assert_not_called()
        self.assertEqual(self.values[target.KLING_4_CHECKPOINT]["status"], "succeeded")


if __name__ == "__main__":
    unittest.main()
