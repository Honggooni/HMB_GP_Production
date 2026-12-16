"""Bridge HMB inputs to the installed, Griptape-authenticated Seedance node."""

from collections.abc import Callable, Mapping
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import re
from typing import Any
from urllib.parse import urlsplit

import _hmb_native_video_transport as _native


BYTEPLUS_USE_TOKEN = "BytePlus Use Token"
CHECKPOINT = "HMB_SEEDANCE_BYTEPLUS_CHECKPOINT"
DRAFT_INPUT = "byteplus_draft_task_id"
DRAFT_OUTPUT = "byteplus_draft_task_id_output"
FINAL_RESOLUTION = "byteplus_final_resolution"
_PROVIDER_ASSET = re.compile(r"asset://[A-Za-z0-9][A-Za-z0-9._-]*")
_PUBLIC_DNS_HOST = re.compile(
    r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?\Z"
)
_NON_PUBLIC_DNS_SUFFIXES = frozenset({
    "alt", "arpa", "corp", "example", "home", "internal", "intranet", "invalid",
    "lan", "local", "localhost", "onion", "test",
})


def is_public_reference_url(value: str) -> bool:
    if any(ch.isspace() or ch == "\\" or ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return False
    try:
        parts = urlsplit(value)
        host = parts.hostname
        if (parts.scheme != "https" or not host or parts.fragment
                or parts.netloc.lower() not in (host, host + ":443")):
            return False
        ascii_host = host.encode("idna").decode("ascii")
    except (UnicodeError, ValueError):
        return False
    return (_PUBLIC_DNS_HOST.fullmatch(ascii_host) is not None
            and ascii_host.rsplit(".", 1)[-1] not in _NON_PUBLIC_DNS_SUFFIXES)


def is_provider_asset_url(value: str) -> bool:
    return _PROVIDER_ASSET.fullmatch(value) is not None


def proxy_id(value: Any, *, route: str = BYTEPLUS_USE_TOKEN) -> str:
    return _native.proxy_id(value, route=route)


def stock_node(owner: Any, values: Mapping[str, Any]):
    node = _native.detached_node(owner, values, class_name="Seedance25VideoGeneration",
                                 route=BYTEPLUS_USE_TOKEN, initialize_scalars=True)
    if node._is_byok_enabled():
        raise RuntimeError(f"The installed {BYTEPLUS_USE_TOKEN} node did not initialize with Griptape authentication.")
    return node


async def run_stock(
    node: Any,
    mark: Callable[[str, str], None],
    *,
    route: str = BYTEPLUS_USE_TOKEN,
    progress: Callable[[str, str], None] | None = None,
) -> None:
    await _native.run_stock(node, mark, route=route, progress=progress)


class SeedanceGenerationMixin:
    """Drive the native BytePlus route and recover its original Griptape generation."""

    def _uses_managed_seedance(self) -> bool:
        return (self._selected_model_is_seedance()
                and self.get_parameter_value("local_video_upload_service") == BYTEPLUS_USE_TOKEN)

    def _managed_seedance_checkpoint(self) -> dict[str, Any]:
        value = self.get_parameter_value(CHECKPOINT)
        return value if isinstance(value, dict) else {}

    def _managed_seedance_pending(self) -> bool:
        return self._managed_seedance_checkpoint().get("status") in {
            "submission_unknown", "queued", "running", "timed_out", "result_failed", "cancelled_locally",
        }

    def _should_refresh_managed_seedance(self) -> bool:
        if not self._selected_model_is_seedance() or self._generation_recovery_blocks_new_submission():
            return False
        if self._managed_seedance_pending() or self._uses_managed_seedance():
            return True
        if self.get_parameter_value("resume_generation_id"):
            return False
        active_id = self.parameter_output_values.get("generation_id")
        return bool(active_id and active_id == self._managed_seedance_checkpoint().get("generation_id"))

    def _managed_stock_values(self, params: dict[str, Any]) -> dict[str, Any]:
        from _hmb_seedance_stock_request import _INPUT_TASKS

        if self._private_destination_selected():
            raise ValueError("BytePlus Use Token uses your Griptape account. Select Only without My Box, or a Shot.")
        mode = "Final" if params.get("draft_action") == self._draft_action_final else self.get_parameter_value("mode") or "Draft"
        values = {"mode": mode, **{key: params.get(key) for key in ("output_format", "watermark", "return_last_frame")}}
        for name in ("output_file", "last_frame_file"):
            values[name] = self.get_parameter_value(name)
        if mode == "Final":
            draft_id = str(self.get_parameter_value(DRAFT_INPUT) or "").strip()
            if draft_id.startswith(("job-", "hmb-")):
                raise ValueError("BytePlus Final requires a provider Draft Task ID from the Griptape Seedance route.")
            return {**values, "draft_task_id": draft_id,
                    "final_resolution": self.get_parameter_value(FINAL_RESOLUTION)}

        def source(value):
            return str(value) if isinstance(value, Path) else value

        task = _INPUT_TASKS[params[self._task_parameter]]
        values.update(task=task, prompt=self._seedance_submission_prompt(params),
                      **{key: params.get(key) for key in ("resolution", "ratio", "duration", "generate_audio")})
        for name in ("first_frame", "last_frame"):
            values[name] = source(params.get(name))
        for name, param in (("reference_images", "reference_images"),
                            ("reference_videos", "video_references"), ("reference_audio", "reference_audio")):
            values[name] = [source(value) for value in params.get(param, ())]
        return values

    async def _process_managed_seedance(self, *, refresh: bool = False) -> None:
        from griptape.artifacts.video_url_artifact import VideoUrlArtifact

        state = self._managed_seedance_checkpoint()
        resume = str(self.get_parameter_value("resume_generation_id") or "").strip()
        if refresh:
            generation_id = state.get("generation_id") if self._managed_seedance_pending() else resume or state.get("generation_id")
            if not generation_id:
                generation_id = resume
            if not generation_id:
                details = ("BytePlus submission could not be confirmed. Enter its Griptape generation ID to retrieve it."
                           if state.get("status") == "submission_unknown" else
                           "No BytePlus generation ID is available. Enter a Griptape generation ID in Resume Task ID.")
                self._set_status_results(was_successful=False, result_details=details)
                return
            generation_id = proxy_id(generation_id)
            state = state if state.get("generation_id") == generation_id else {}
            settings = state.get("settings") or {
                name: self.get_parameter_value(name) for name in ("output_format", "output_file", "last_frame_file", "return_last_frame")
            }
            native = stock_node(self, settings)
            native.parameter_output_values["generation_id"] = generation_id
            if settings.get("mode") == "Draft":
                native._submitted_draft_generation_id = generation_id
            checkpoint = {**state, "generation_id": generation_id, "settings": settings, "status": "result_failed"}
        else:
            self._require_production_shot_code()
            params = self._get_parameters()
            if not self._draft_final_requested():
                params = await self._await_render_source_read(
                    lambda: self._resolve_exact_shot_generation_inputs(params)
                )
            settings = self._managed_stock_values(params)
            native = stock_node(self, settings)
            native._validate_parameters(native._get_parameters())
            if isinstance(selection := params.get("_hmb_imageasset_project_selection"), dict):
                self._assert_imageasset_project_selection(selection)
            checkpoint = {"origin": self._capture_generated_video_origin(), "status": "preparing", "settings": {
                key: settings[key] for key in ("mode", "output_format", "output_file", "last_frame_file", "return_last_frame")
            }}
            self._hmb_pending_sound = {
                "snapshot": deepcopy(params.get("_hmb_sound_snapshot") or {}),
                "tracks": deepcopy(params.get("_hmb_sound_tracks") or []),
                "provenance": deepcopy(params.get("_hmb_sound_provenance") or {}),
                "origin": checkpoint["origin"],
            }
            self._set_safe_defaults()
            self._begin_generation_preview()
            self.parameter_output_values[DRAFT_OUTPUT] = ""

        def mark(status: str, generation_id: str) -> None:
            checkpoint.update(status="submission_unknown" if status == "submitting" else status,
                              generation_id=generation_id)
            self.set_parameter_value(CHECKPOINT, dict(checkpoint))
            self.parameter_output_values["generation_id"] = generation_id
            action = "refresh_existing" if generation_id and status in {
                "timed_out", "cancelled_locally", "result_failed", "submission_unknown",
            } else "none"
            self._set_generation_status(status, generation_id=generation_id, preview_action=action)

        local_save_started = False
        try:
            destination = native._output_file.build_file()
            with TemporaryDirectory(prefix="hmb-seedance-token-video-") as temporary:
                raw = Path(temporary) / "original.mp4"
                self._save_native_to_recovery(native, raw)
                if refresh:
                    await native._refresh_async()
                else:
                    await run_stock(native, mark, progress=self._publish_stock_generation_progress)
                outputs = native.parameter_output_values
                if native._execution_succeeded and outputs.get("video_url") is not None:
                    local_save_started = True
                    downloaded = outputs.pop("video_url")
                    if self._saved_video_path(downloaded) != raw:
                        raise ValueError("Seedance did not return its downloaded video in the staging folder.")
                    generation_id = outputs.get("generation_id") or checkpoint.get("generation_id", "")
                    self._publish_generation_preview("verifying", generation_id=generation_id)
                    saved, digest = await self._publish_delivery_mov(raw, destination, include_audio=True)
                    self._record_local_gallery_video("BytePlus", generation_id, saved.resolve(), digest,
                                                     origin=checkpoint.get("origin") or {})
                    outputs["video_url"] = VideoUrlArtifact(value=saved.location, name=saved.name)
        finally:
            outputs = native.parameter_output_values
            generation_id = outputs.get("generation_id") or checkpoint.get("generation_id", "")
            video = outputs.get("video_url")
            native_status = str(outputs.get("generation_status") or "").lower()
            succeeded = bool(native._execution_succeeded and video is not None)
            if succeeded:
                status = "succeeded"
            elif native_status == "completed" or local_save_started:
                status = "result_failed"
            elif native_status == "errored":
                status = "failed"
            elif native_status in {"failed", "cancelled", "timed_out", "running", "queued"}:
                status = native_status
            else:
                status = checkpoint["status"] if generation_id or checkpoint["status"] == "submission_unknown" else "failed"
            mark(status, generation_id)
            self.parameter_output_values["provider_response"] = self._redact_sensitive(outputs.get("provider_response"))
            if succeeded:
                self.parameter_output_values["VIDEO_OUT"] = video
                self.parameter_output_values["video_url"] = self._native_local_video_preview_artifact(video)
                self.parameter_output_values["last_frame_url"] = outputs.get("last_frame_url")
                self.parameter_output_values[DRAFT_OUTPUT] = outputs.get("draft_task_id_output") or ""
                self._record_completed_video_source(checkpoint.get("origin"), generation_id, self._open_generation_file(video.value, None))
                self._publish_generation_preview("succeeded", generation_id=generation_id)
            details = (f"Video saved as {video.name}." if succeeded else
                       "The generation completed but the local MOV could not be saved. Retrieve the same generation to retry."
                       if local_save_started else outputs.get("result_details") or "BytePlus generation result is pending.")
            self._set_status_results(was_successful=succeeded, result_details=self._safe_exception_message(details))
