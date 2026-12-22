"""Kling 4.0 execution and same-task recovery for the shared HMB Video Generation node."""

from __future__ import annotations

import asyncio
import logging
import re
import subprocess
import weakref
from contextlib import contextmanager, suppress
from copy import copy, deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable, Literal, Mapping
from uuid import uuid4

import _hmb_common as _hmb_runtime

_HAS_GRIPTAPE = _hmb_runtime.griptape_nodes_installed()
if _HAS_GRIPTAPE:
    import httpx
    from griptape.artifacts.video_url_artifact import VideoUrlArtifact
    from griptape_nodes.exe_types.param_components.project_file_parameter import ProjectFileParameter
    from griptape_nodes.files.file import File, FileLoadError
    from griptape_nodes.files.project_file import ProjectFileDestination
    from griptape_nodes.retained_mode.events.os_events import ExistingFilePolicy

from _hmb_project import resolve_routing_project as resolve_project
from _hmb_video_tools import ResolvedVideoOutputDestination

logger = logging.getLogger("griptape_nodes")

KLING_4_ONLY_AUDIO_INPUT = "kling_only_audio"
MODEL_NAME_KLING_4 = "Kling 4.0"
KLING_4_MODEL_ID = "kling-4.0"
KLING_4_CHECKPOINT = "HMB_LOCAL_KLING_4_CHECKPOINT"
KLING_4_RESUME = "kling_resume_generation_id"
KLING_4_OUTPUT_NAME = "kling_omni_video.mov"
KLING_4_LEGACY_OUTPUT_NAME = "kling_omni_video.mp4"
KLING_4_AUDIO_OFF = "off"
KLING_4_DEFAULT_AUDIO_SOURCE = "sound_library"
KLING_4_DEFAULT_DYNAMIC_RANGE = "sdr"
KLING_4_HDR_RESOLUTIONS = frozenset({"1080p", "4k"})
KLING_4_RATIOS = ("adaptive", "16:9", "9:16", "1:1", "21:9")
KLING_4_DURATIONS = tuple(range(3, 31))
KLING_4_PENDING = frozenset({"submission_unknown", "queued", "running", "timed_out", "result_failed", "cancelled_locally"})
KLING_4_TERMINAL_FAILURES = frozenset({"failed", "errored", "cancelled"})
KLING_4_RATE_LIMIT_MESSAGE = "Griptape 공급자 요청 제한(HTTP 429)으로 Kling 생성이 실패했습니다."
KLING_4_TERMINAL_GUIDANCE = "Griptape에서 작업이 종료되었습니다. Status에서 상세 내용을 확인하세요."
KLING_4_REMOTE_REQUIRED = "Kling 4.0은 My Box를 끄고 Only 또는 연결된 샷으로 실행하세요."
LOCAL_PUBLICATION_STAGES = frozenset({"thumbnail", "preview", "uploading", "waiting", "failed"})


@contextmanager
def _observe_kling_sources(native, checkpoint, captured):
    """Passively observe one detached stock node. Never retry or transform its request."""
    from contextlib import ExitStack
    scope = checkpoint.get("report")
    cleanup = ExitStack()
    try:
        if scope:
            from _hmb_kling_publication_media import observe_kling_uploads, snapshot_kling_inputs
            project_id = scope["project_id"]
            mix = checkpoint.get("sound_mix", ())
            uploads = cleanup.enter_context(observe_kling_uploads(native))
            submit = native._submit_generation
            own = vars(native)
            explicit = "_submit_generation" in own

            async def capture(payload, headers, model_id):
                gid = await submit(payload, headers, model_id)
                with suppress(Exception):
                    if not captured and isinstance(gid, str) and gid.strip():
                        captured[gid.strip()] = None
                        captured[gid.strip()] = snapshot_kling_inputs(payload, native=native, project_id=project_id,
                                                                      uploads=uploads, sound_mix=mix)
                return gid

            def restore():
                if own.get("_submit_generation") is capture:
                    if explicit:
                        own["_submit_generation"] = submit
                    else:
                        own.pop("_submit_generation", None)
            cleanup.callback(restore)
            native._submit_generation = capture
    except Exception as exc:
        logger.debug("Kling input observer unavailable (%s).", type(exc).__name__)
    try:
        yield
    finally:
        with suppress(Exception):
            cleanup.close()



class KlingGenerationMixin:
    """Run the native Kling model and preserve its submission and delivery checkpoint."""

    def _uses_local_kling(self) -> bool:
        return self.get_parameter_value("model_id") in (MODEL_NAME_KLING_4, KLING_4_MODEL_ID)

    def _local_kling_checkpoint(self) -> dict[str, Any]:
        if self.get_parameter_by_name(KLING_4_CHECKPOINT) is None:
            return {}
        value = self.get_parameter_value(KLING_4_CHECKPOINT)
        return value if isinstance(value, dict) else {}

    def _kling_report_matches_shot(self, report: Mapping[str, Any]) -> bool:
        if not self._uses_local_kling():
            return False
        identity = self._shot_identity()
        code = self._production_shot_code(identity)
        if "only_shot_name" in report:
            return (self._hmb_seedance_execution_mode() == "only" and code == report["only_shot_name"]
                    and self._only_browsed_shot_project() in ("", report.get("project_id")))
        return (self._hmb_seedance_execution_mode() == "shot" and code == report.get("shot_name")
                and identity.get("shot_uuid") == report.get("shot_uuid")
                and identity.get("channel_uuid") == report.get("channel_uuid"))

    def _stop_local_kling_publication_watch(self) -> None:
        watch = getattr(self, "_hmb_local_kling_publication_watch", None)
        self._hmb_local_kling_publication_watch = None
        if watch and callable(watch.get("unsubscribe")):
            with suppress(Exception):
                watch["unsubscribe"]()

    def _watch_local_kling_publication(self, checkpoint: Mapping[str, Any], generation_id: str) -> None:
        report = checkpoint.get("report")
        workflow = self.workflow
        if not isinstance(report, dict) or not generation_id or workflow is None or workflow.closed:
            return
        current = getattr(self, "_hmb_local_kling_publication_watch", None)
        if current and current["generation_id"] == generation_id and current["report"] == report:
            return
        self._stop_local_kling_publication_watch()
        try:
            from _hmb_local_render_report import event_key_for_generation, subscribe_report_status
            from griptape_nodes.retained_mode.engine import engine_scope

            key = event_key_for_generation(KLING_4_MODEL_ID, generation_id)
            loop = workflow.engine.event_manager.event_loop
            if not key or loop is None or not loop.is_running() or not self._kling_report_matches_shot(report):
                return
        except (ImportError, AttributeError, ValueError):
            return
        watch = {"generation_id": generation_id, "report": dict(report), "stage": ""}
        self._hmb_local_kling_publication_watch = watch
        node_ref = weakref.ref(self)
        workflow_ref = weakref.ref(workflow)

        def apply_status(status: dict[str, Any]) -> None:
            node, owner = node_ref(), workflow_ref()
            if node is None or getattr(node, "_hmb_local_kling_publication_watch", None) is not watch:
                return
            if owner is None or owner.closed or getattr(node, "_hmb_node_deleted", False):
                node._stop_local_kling_publication_watch()
                return
            with engine_scope(owner.engine), owner.engine.bind_workflow(owner):
                preview = node._hmb_generation_preview_state
                live = node._runtime_node_is_live(require_registered=True)
                if (not live or preview["phase"] != "succeeded"
                        or preview["job_id"] != generation_id or not node._kling_report_matches_shot(watch["report"])):
                    changed = bool(watch["stage"])
                    node._stop_local_kling_publication_watch()
                    if changed and live:
                        node._sync_seedance_shot_widget(emit_change=True)
                    return
                stage = status.get("stage")
                stage = stage if isinstance(stage, str) and stage in LOCAL_PUBLICATION_STAGES else ""
                if status.get("state") == "sent":
                    stage = ""
                    node._stop_local_kling_publication_watch()
                if stage != watch["stage"]:
                    watch["stage"] = stage
                    node._sync_seedance_shot_widget(emit_change=True)

        def on_status(status: dict[str, Any]) -> None:
            with suppress(RuntimeError):  # Closing Desktop can close the loop first.
                loop.call_soon_threadsafe(apply_status, dict(status))

        try:
            watch["unsubscribe"] = subscribe_report_status(key, on_status)
        except Exception:
            self._stop_local_kling_publication_watch()
            logger.warning("Kling publication progress could not be subscribed.")

    def _publish_local_kling_success_preview(self, generation_id: str) -> None:
        # The original has already been saved locally. Broker success, by
        # contrast, means the server file is available to download.
        self.parameter_output_values["generation_id"] = generation_id
        self.parameter_output_values["generation_status"] = "succeeded"
        self._publish_generation_preview("succeeded", generation_id=generation_id, has_existing_video=True)

    def _restore_local_kling_success_preview(self, artifact: Any) -> bool:
        if self._generation_run_active.is_set() or self._generation_refresh_running:
            return True
        checkpoint = self._local_kling_checkpoint()
        generation_id = str(checkpoint.get("generation_id") or "")
        current_id = str(self.parameter_output_values.get("generation_id") or "")
        saved = checkpoint.get("saved_output")
        fingerprint = checkpoint.get("saved_output_sha256")
        if (checkpoint.get("status") != "succeeded" or not generation_id or current_id not in {"", generation_id}
                or not isinstance(saved, str) or not isinstance(fingerprint, str)
                or not re.fullmatch(r"[0-9a-f]{64}", fingerprint) or self._saved_video_path(artifact) != Path(saved)):
            return False
        self._record_local_gallery_video("Kling", generation_id, saved, fingerprint,
                                         origin=checkpoint.get("origin") or {}, restored=True)
        self._restore_saved_generation_media_revision(generation_id, artifact)
        state = self._hmb_generation_preview_state
        if state.get("phase") != "succeeded" or state.get("job_id") != generation_id or not state.get("has_existing_video"):
            self._hmb_generation_started_monotonic = None
            self._hmb_generation_started_at_ms = 0
            self._publish_local_kling_success_preview(generation_id)
        self._watch_local_kling_publication(checkpoint, generation_id)
        return True

    def _local_kling_refresh_id(self) -> str:
        checkpoint = self._local_kling_checkpoint()
        known = checkpoint.get("generation_id")
        resume = self.get_parameter_value(KLING_4_RESUME) if self._uses_local_kling() else ""
        status = checkpoint.get("status")
        candidate = str((known if status in KLING_4_PENDING else "") or resume or known or "").strip()
        if status in KLING_4_TERMINAL_FAILURES and candidate == str(known or "").strip():
            return ""
        return candidate

    def _sync_kling_refresh_visibility(self) -> None:
        button = self.get_parameter_by_name("generation_refresh")
        if button is not None:
            hidden = (self._uses_local_kling()
                      and self._local_kling_checkpoint().get("status") in KLING_4_TERMINAL_FAILURES
                      and not self._local_kling_refresh_id())
            if button.hide != hidden:
                button.hide = hidden
            if button.hide_property != hidden:
                button.hide_property = hidden

    @staticmethod
    def _kling_terminal_message(status: str, generation_id: str, code: int | None, reason: str = "") -> str:
        if code == 429:
            message = KLING_4_RATE_LIMIT_MESSAGE
        elif status == "cancelled":
            message = "Griptape에서 Kling 생성이 취소되었습니다."
        else:
            message = "Griptape Cloud에서 Kling 생성이 실패했습니다."
        if generation_id:
            message += f" 작업 ID {generation_id}."
        return f"{message} {reason}" if reason and code != 429 else message

    def _restore_local_kling_preview(self, artifact: Any) -> bool:
        if self._restore_local_kling_success_preview(artifact):
            return True
        checkpoint = self._local_kling_checkpoint()
        status = checkpoint.get("status")
        terminal = status in KLING_4_TERMINAL_FAILURES
        generation_id = str(checkpoint.get("generation_id") or "")
        if not terminal and not (status == "result_failed" and generation_id):
            return False
        action = "none" if terminal else "refresh_existing"
        preview = self._hmb_generation_preview_state
        if (preview.get("phase"), preview.get("job_id"), preview.get("action")) != ("failed", generation_id, action):
            self.parameter_output_values["generation_id"] = generation_id
            self._set_generation_status(status, generation_id=generation_id, preview_action=action)
            if terminal:
                self._set_status_results(was_successful=False, result_details=self._kling_terminal_message(
                    status, generation_id, checkpoint.get("provider_status_code"),
                ))
        return True

    def _resume_local_kling_reports(self) -> None:
        if not self._uses_local_kling():
            return
        try:
            from _hmb_local_render_report import resume_pending_reports

            resume_pending_reports()
        except Exception as exc:
            logger.warning("Kling Rodong Trace publication could not resume (%s).", type(exc).__name__)

    def _require_local_kling_shot(self, params: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        mode = self._hmb_seedance_execution_mode()
        if (self._private_destination_selected() or mode not in {"only", "shot"}
                or params.get("_hmb_generation_mode") != mode):
            raise ValueError(KLING_4_REMOTE_REQUIRED)
        code = self._require_production_shot_code(from_play=True)
        origin = self._capture_generated_video_origin() if mode == "shot" else {}
        if mode == "shot" and not origin:
            raise ValueError(self._shot_catalog_waiting_message)
        project_id = resolve_project(params.get("project_id"), default_legacy=False)["project_id"]
        previous_project = self._only_browsed_shot_project() if mode == "only" else self._bound_shot_project(origin)
        if previous_project and previous_project != project_id:
            raise ValueError("현재 프로젝트에서 샷 번호를 다시 선택하세요.")
        return code, origin

    def _pin_local_kling_report(self, checkpoint, params, shot_code, origin):
        """Use already verified node memory only. Never log in or defer ownership to the saving account."""
        reason = "report_scope_unavailable"
        try:
            if origin:
                scope = {"shot_name": shot_code, "shot_uuid": origin["shot_uuid"], "channel_uuid": origin["channel_uuid"],
                         "shot_number": origin["number"], "source_node_instance_id": origin["source_node_instance_id"]}
            else:
                only_shot = self._only_review_shot_name(shot_code)
                scope = {"only_shot_name": only_shot["name"]} if only_shot else {}
            if scope:
                project_id = resolve_project(params["project_id"], default_legacy=False)["project_id"]
                reason = "report_account_unverified"
                from _hmb_local_render_report import capture_report_session

                bridge = getattr(self, "_broker_bridge_instance", None)
                session = capture_report_session(self.get_parameter_value("broker_server_url"), bridge)
                if session and bridge is getattr(self, "_broker_bridge_instance", None):
                    checkpoint["report"] = {**session, "project_id": project_id, **scope}
                    return
        except Exception as exc:
            logger.warning("Kling publication scope unavailable (%s).", type(exc).__name__)
        checkpoint.update(report_unavailable=True, report_unavailable_reason=reason)

    @staticmethod
    def _enqueue_local_kling_report(checkpoint: dict[str, Any], generation_id: str, saved: File,
                                    source_snapshot=None) -> bool | Literal["sources_capture_failed"] | None:
        report = checkpoint.get("report")
        original_sha256 = checkpoint.get("saved_output_sha256")
        if not isinstance(report, dict) or not isinstance(original_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", original_sha256):
            # Legacy saves and manually entered task IDs have no verified
            # publication scope or original fingerprint.
            return None
        try:
            from _hmb_local_render_report import enqueue_completed_render, source_report_status

            resolved = saved.resolve()
            path = Path(str(getattr(resolved, "location", resolved)))
            if not path.is_absolute() or not path.is_file():
                raise ValueError("Kling Rodong Trace publication requires the saved local output.")
            scope = {"only_shot_name": report["only_shot_name"]} if "only_shot_name" in report else {
                key: report[key] for key in ("shot_name", "shot_uuid", "channel_uuid", "shot_number", "source_node_instance_id")
            }
            key = enqueue_completed_render(
                broker_url=report["broker_url"], actor_fingerprint=report.get("actor_fingerprint", ""),
                report_session=report.get("report_session"), source_snapshot=source_snapshot,
                generator=KLING_4_MODEL_ID, generation_id=generation_id, project_id=report["project_id"],
                local_path=path, expected_original_sha256=original_sha256, **scope,
            )
            if source_snapshot is not None and source_report_status(key).get("reason") == "sources_capture_failed":
                return "sources_capture_failed"
            return True
        except Exception as exc:
            logger.warning("Kling Rodong Trace publication could not be queued (%s).", type(exc).__name__)
            return False

    def _local_kling_stock_values(self, params: dict[str, Any]) -> dict[str, Any]:
        if self._private_destination_selected():
            raise ValueError(KLING_4_REMOTE_REQUIRED)
        return self._prepare_kling_stock_values(params, get_parameter=self.get_parameter_value)

    @classmethod
    def _prepare_kling_stock_values(
        cls, params: dict[str, Any], *, get_parameter: Callable[[str], Any],
    ) -> dict[str, Any]:
        if params.get("reference_audio"):
            raise ValueError("Kling 4.0에는 음원 파일 참조 입력이 없습니다. 후반 작업용 음원은 믹싱 전용으로 지정하세요.")
        images = list(params["reference_images"])
        videos = list(params["video_references"])
        if params[cls._task_parameter] == cls._video_editing_task and not videos:
            raise ValueError("Kling 4.0 Video Editing에는 첫 번째 편집 영상이 필요합니다.")
        first, last = params.get("first_frame"), params.get("last_frame")
        prompt = cls._compose_shot_render_prompt(params)
        bindings = {
            row["shot_reference"]: row["provider_reference"]
            for row in params.get("_hmb_analysis_media_bindings", ())
            if row["shot_reference"].startswith(("@image", "@video"))
        }
        limits = {"image": len(images), "video": len(videos)}

        def native_reference(match: re.Match) -> str:
            kind, underscore, index = match.groups()
            index = int(index)
            if not underscore:
                token = f"@{kind}{index}"
                replacement = bindings.get(token, token)
                if replacement is None:
                    raise ValueError(f"{token} is analysis-only and has no Kling media slot.")
                index = int(replacement.removeprefix(f"@{kind}"))
            if not 1 <= index <= limits[kind]:
                raise ValueError(f"Kling 참조 {match.group()}의 원본 입력이 없습니다.")
            return f"@{kind}_{index}"

        # Korean particles can directly follow a reference ID in Agent output.
        from _hmb_common import substitute_prompt_references

        prompt = substitute_prompt_references(
            prompt, r"@(image|video)(_?)([0-9]{1,3})(?![A-Za-z0-9_])", native_reference,
        )
        audio = params.get("kling_audio") or get_parameter("kling_audio") or KLING_4_AUDIO_OFF
        if params.get("kling_audio_source") == "sound_library":
            audio = KLING_4_AUDIO_OFF
        if audio not in (KLING_4_AUDIO_OFF, "native", "original"):
            raise ValueError("Kling 4.0 Audio에는 off, native, original 중 하나를 연결하세요.")
        if audio == "original" and not videos:
            raise ValueError("Kling 4.0 Audio Original에는 소리가 들어 있는 첫 번째 Reference Video가 필요합니다.")

        def native_source(value):
            return str(value) if isinstance(value, Path) else value

        request_range = KLING_4_DEFAULT_DYNAMIC_RANGE
        if params["resolution"] in KLING_4_HDR_RESOLUTIONS and get_parameter("kling_dynamic_range") == "hdr":
            request_range = "hdr"
        return {
            "model_name": KLING_4_MODEL_ID, "prompt": prompt,
            "first_frame_image": native_source(first), "end_frame_image": native_source(last),
            "reference_images": [native_source(value) for value in images],
            "reference_video": native_source(videos[0]) if videos else None,
            "additional_reference_videos": [native_source(value) for value in videos[1:]],
            "video_refer_type": "base" if params[cls._task_parameter] == cls._video_editing_task else "feature",
            "resolution": params["resolution"], "aspect_ratio": params["ratio"],
            # Installed Standard Kling exposes only native/original upstream.
            # The public MOV owns the Off choice and drops the audio track.
            "audio": "native" if audio == KLING_4_AUDIO_OFF else audio,
            "dynamic_range": request_range,
            "duration": params["duration"], "output_file": KLING_4_LEGACY_OUTPUT_NAME,
        }

    def _validate_local_kling_inputs(self, params: dict[str, Any]):
        _hmb_runtime.require_griptape_adapter(_HAS_GRIPTAPE)
        import _hmb_kling_native as _kling_native

        if "_hmb_sound_tracks" in params:
            self._kling_output_sound_tracks(params)
        native = _kling_native.stock_node(self, self._local_kling_stock_values(params))
        errors = native.validate_before_node_run()
        if errors:
            raise ValueError(str(errors[0]))
        return native

    def _resolve_kling_only_audio(self, values: list[Any]) -> list[dict[str, Any]]:
        from _hmb_sound import EXTENSIONS, media_signature, probe_sound

        tracks = []
        for index, value in enumerate(values, start=1):
            try:
                reference = str(self._coerce_reference_value(value))
                if not reference or "://" in reference or reference.startswith("data:"):
                    raise ValueError("Kling 믹싱에는 로컬 음원 파일이 필요합니다.")
                path = self._resolve_generation_reference(reference, getattr(self, "workflow", None))
                if path.suffix.lower() not in EXTENSIONS or not path.is_file():
                    raise ValueError("지원되는 로컬 음원 원본을 찾을 수 없습니다.")
                probe_sound(path)
                signature = media_signature(path)
            except (FileLoadError, ValueError, OSError) as error:
                raise ValueError(f"Reference Audio {index}의 로컬 파일 또는 Load Audio 연결을 확인하세요.") from error
            tracks.append({"path": str(path), "purpose": "mix", "media_signature": signature,
                           "in_seconds": 0.0, "out_seconds": None, "start_seconds": 0.0, "gain_db": 0.0, "loop": False})
        return tracks

    @staticmethod
    def _kling_output_sound_tracks(params: Mapping[str, Any]) -> list[dict[str, Any]]:
        selected = params.get("_hmb_sound_tracks") or ()
        if not selected:
            return []
        tracks = [row for row in selected if row["purpose"] in {"mix", "both"}]
        if not tracks:
            raise ValueError("Kling 4.0은 이 경로에서 음원 파일을 생성 참조로 받지 않습니다. "
                             "납품 영상에 음원을 믹싱하려면 음원 용도에서 최종 믹싱을 선택하세요.")
        duration = params["duration"]
        fields = ("path", "media_signature", "in_seconds", "out_seconds", "start_seconds", "gain_db", "loop", "ranges")
        if any(clip["start_seconds"] >= duration for row in tracks for clip in (row.get("ranges") or [row])):
            raise ValueError("HMB Sound Library의 모든 음원 시작 시간은 Kling 영상 길이 안에 있어야 합니다.")
        return deepcopy([{key: row[key] for key in fields if key in row} for row in tracks])

    def _kling_raw_media(self, checkpoint: dict[str, Any]) -> Path:
        from _hmb_video_tools import local_video_recovery_root, video_recovery_uuid

        identity = video_recovery_uuid(checkpoint.get("raw_media_id"))
        if not identity:
            identity = str(uuid4())
            checkpoint["raw_media_id"] = identity
        directory = local_video_recovery_root() / "kling-media"
        path = directory / f"{identity}.mp4"
        if path.resolve() != path.absolute():
            raise ValueError("Kling recovery media must use the local recovery folder.")
        directory.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def _verified_cached_kling_mov(cls, path: Path, expected: Any, *, include_audio: bool, preserve_hdr: bool = False) -> bool:
        from _hmb_video_delivery import (
            _container_extension, _probe_movie, _review_media_tools, _source_stamp, is_delivery_mov, is_native_hdr,
        )

        if path.suffix.lower() not in ({".mp4", ".mov"} if preserve_hdr else {".mov"}):
            return False
        try:
            before = _source_stamp(path)
            if not cls._video_matches_media(path, expected):
                return False
            _, probe = _review_media_tools()
            if not probe:
                return False
            video, audio, format_info = _probe_movie(probe, path)
            valid = (is_native_hdr(video) and path.suffix.lower() == "." + _container_extension(format_info)
                     if preserve_hdr else is_delivery_mov(video, format_info))
            return (valid
                    and (include_audio or not audio) and _source_stamp(path) == before)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            return False

    def _kling_retry_output_destination(self, checkpoint: dict[str, Any]) -> Any:
        from griptape_nodes.files.file import FileDestination

        output = checkpoint.get("output_file")
        protect_existing = checkpoint.get("status") == "succeeded"
        if checkpoint.get("output_policy") and isinstance(output, str) and Path(output).is_absolute():
            destination = FileDestination(
                output, existing_file_policy=ExistingFilePolicy(checkpoint["output_policy"]),
                create_parents=checkpoint.get("output_create_parents") is not False, workflow=self.workflow,
            )
        elif isinstance(output, str) and output and output != KLING_4_LEGACY_OUTPUT_NAME:
            destination = ProjectFileDestination.from_situation_in_workflow(
                self.workflow, output, ProjectFileParameter.DEFAULT_SITUATION, node_name=self.name,
            )
        else:
            destination = self._kling_output_file.build_file()
        if protect_existing:
            # A changed result is no longer ours to overwrite, even if the
            # original submission used an explicit overwrite destination.
            destination = copy(destination)
            destination._existing_file_policy = ExistingFilePolicy.CREATE_NEW
        return destination

    def _build_kling_output_destination(self) -> Any:
        destination = self._kling_output_file.build_file()
        if (self.get_parameter_value("kling_output_file") not in {KLING_4_OUTPUT_NAME, KLING_4_LEGACY_OUTPUT_NAME}
                or self._has_incoming_parameter_connection("kling_output_file")):
            return destination
        shared = self._build_generation_output_destination()
        path = next(self._output_destination_candidates(shared, "mov"))
        destination = ResolvedVideoOutputDestination(destination, str(path.with_name(KLING_4_OUTPUT_NAME)),
                                                          use_resolved_name=True)
        return self._name_only_output_destination(destination, "mov")

    def _pin_kling_output(self, destination: Any, checkpoint: dict[str, Any]) -> None:
        checkpoint.update(output_file=str(self._preflight_output_destination(destination, self._delivery_mov_format)),
                          output_policy=self._output_destination_policy(destination).value,
                          output_create_parents=bool(getattr(destination, "_create_parents", True)))

    @staticmethod
    def _preflight_kling_mov_export(directory: Path) -> None:
        from _hmb_video_delivery import export_delivery_mov
        from _hmb_video_tools import _find_ffmpeg

        with TemporaryDirectory(dir=directory, prefix=".hmb-kling-encoder-") as temporary:
            folder = Path(temporary)
            source = folder / "probe.mp4"
            try:
                subprocess.run(
                    [_find_ffmpeg(), "-hide_banner", "-nostdin", "-v", "error",
                     "-f", "lavfi", "-i", "color=s=64x64:r=24", "-frames:v", "1",
                     "-an", "-c:v", "libx264", str(source)],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True, timeout=15,
                )
                export_delivery_mov(source, folder / "probe.mov", include_audio=False)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                raise ValueError("Kling 생성에 필요한 10비트 HEVC MOV 인코더와 검증 도구를 확인하세요.") from exc

    @staticmethod
    @contextmanager
    def _observe_kling_provider_failure(native: Any, failure: dict[str, Any]):
        # Standard sets generation_status but discards the error payload on both
        # the Run and Refresh paths. Retain only the terminal status and code.
        handle_terminal = native._handle_terminal_status
        render_status = native._refresh_render_status
        submission_error = native._handle_submission_error

        def record(status, payload):
            status = str(status).lower()
            if status in KLING_4_TERMINAL_FAILURES:
                failure["status"] = status
                detail = payload.get("status_detail") if isinstance(payload, Mapping) else None
                code = detail.get("provider_status_code") if isinstance(detail, Mapping) else None
                if str(code).isdigit() and len(str(code)) == 3:
                    failure["provider_status_code"] = int(code)

        def on_terminal(status, payload):
            record(status, payload)
            return handle_terminal(status, payload)

        def on_refresh(generation_id, status, payload):
            record(status, payload)
            return render_status(generation_id, status, payload)

        def on_submit_error(error):
            cause = error.__cause__
            if isinstance(cause, httpx.HTTPStatusError) and cause.response.status_code == 429:
                failure.update(status="failed", provider_status_code=429)
            return submission_error(error)

        native._handle_terminal_status = on_terminal
        native._refresh_render_status = on_refresh
        native._handle_submission_error = on_submit_error
        try:
            yield
        finally:
            native._handle_terminal_status = handle_terminal
            native._refresh_render_status = render_status
            native._handle_submission_error = submission_error

    async def _process_local_kling(self, *, refresh: bool = False) -> None:
        _hmb_runtime.require_griptape_adapter(_HAS_GRIPTAPE)
        import _hmb_kling_native as _kling_native

        checkpoint = deepcopy(self._local_kling_checkpoint())
        native = None
        saved = None
        raw = None
        legacy = False
        if refresh:
            generation_id = self._local_kling_refresh_id()
            if not generation_id:
                if checkpoint.get("status") in KLING_4_TERMINAL_FAILURES:
                    return
                raise ValueError("조회할 Kling 작업이 없습니다. Griptape Generation ID에 입력하세요.")
            generation_id = _kling_native.proxy_id(generation_id, route=MODEL_NAME_KLING_4)
            if checkpoint.get("generation_id") != generation_id:
                checkpoint = {"generation_id": generation_id, "origin": {}, "status": "result_failed"}
            if checkpoint.get("status") == "succeeded":
                available = self._saved_video_path(checkpoint.get("saved_output"))
                if available and await self._run_blocking_generation_stage(
                    lambda: self._verified_cached_kling_mov(
                        available, checkpoint.get("saved_output_sha256"),
                        include_audio=bool(checkpoint.get("sound_mix")) or checkpoint.get("include_audio") is not False,
                        preserve_hdr=checkpoint.get("dynamic_range") == "hdr",
                    ),
                ):
                    saved = self._open_generation_file(str(available), self.workflow)
                elif ("saved_output" not in checkpoint and "raw_media_id" not in checkpoint
                        and self.parameter_output_values.get("generation_id") == generation_id):
                    attached = self._saved_video_path(self.parameter_output_values.get("VIDEO_OUT"))
                    if attached is not None and attached.suffix.lower() == ".mp4":
                        legacy = True
                        saved = self._open_generation_file(str(attached), self.workflow)
            if saved is None:
                destination = self._kling_retry_output_destination(checkpoint)
                # The existing task already owns its pinned destination. Probing
                # a disconnected share here would bypass the recoverable save path.
                raw = self._kling_raw_media(checkpoint)
                if not await self._run_blocking_generation_stage(self._video_matches_media, raw, checkpoint.get("raw_media_sha256")):
                    if raw.exists():
                        # Keep unrelated or damaged bytes for diagnosis. The
                        # next download belongs to the same paid generation.
                        checkpoint.pop("raw_media_id", None)
                        raw = self._kling_raw_media(checkpoint)
                    checkpoint.pop("raw_media_sha256", None)
                    native = _kling_native.stock_node(
                        self, {"model_name": KLING_4_MODEL_ID, "output_file": KLING_4_LEGACY_OUTPUT_NAME},
                    )
                    native.parameter_output_values["generation_id"] = generation_id
                self.set_parameter_value(KLING_4_CHECKPOINT, dict(checkpoint))
        else:
            generation_id = ""
            params = await self._await_render_source_read(
                lambda: self._resolve_exact_shot_generation_inputs(self._get_parameters())
            )
            if params["model_id"] != KLING_4_MODEL_ID:
                raise ValueError("The generation model changed during Kling input preparation.")
            sound_mix = self._kling_output_sound_tracks(params)
            shot_code, origin = self._require_local_kling_shot(params)
            native = self._validate_local_kling_inputs(params)
            checkpoint = {
                "origin": origin, "status": "preparing",
                "dynamic_range": native.get_parameter_value("dynamic_range") or KLING_4_DEFAULT_DYNAMIC_RANGE,
                "include_audio": params.get("kling_audio_source") != "sound_library"
                and (params.get("kling_audio") or KLING_4_AUDIO_OFF) != KLING_4_AUDIO_OFF,
            }
            if sound_mix:
                checkpoint["sound_mix"] = sound_mix
            destination = self._build_kling_output_destination()
            self._pin_kling_output(destination, checkpoint)
            raw = self._kling_raw_media(checkpoint)
            await self._run_blocking_generation_stage(self._preflight_kling_mov_export, raw.parent)
            self._pin_local_kling_report(checkpoint, params, shot_code, origin)
            if not self._runtime_node_is_live(require_registered=True):
                return
            if self.is_cancellation_requested:
                raise asyncio.CancelledError()
            if not self._uses_local_kling() or (shot_code, origin) != self._require_local_kling_shot(params):
                raise ValueError("The selected Shot or model changed during Kling preparation.")
            if isinstance(selection := params.get("_hmb_imageasset_project_selection"), dict):
                self._assert_imageasset_project_selection(selection)
            self._hmb_pending_sound = {}  # A Kling Sound mix is saved into the MOV itself.
            self._set_safe_defaults()
            self._begin_generation_preview()

        def mark(status: str, generation_id: str, *, local_saved: bool = False) -> None:
            if not self._runtime_node_is_live(require_registered=True):
                return
            checkpoint.update(status="submission_unknown" if status == "submitting" else status,
                              generation_id=generation_id)
            self.set_parameter_value(KLING_4_CHECKPOINT, dict(checkpoint))
            self._sync_kling_refresh_visibility()
            if local_saved:
                self._publish_local_kling_success_preview(generation_id)
                return
            self.parameter_output_values["generation_id"] = generation_id
            action = "refresh_existing" if generation_id and status in {
                "timed_out", "cancelled_locally", "result_failed", "submission_unknown",
            } else "none"
            self._set_generation_status(status, generation_id=generation_id, preview_action=action)

        # Keep the immutable, submitted inputs across a same-session refresh
        # (provider timeout or MOV save failure). Never serialize the payload
        # with the node, or reconstruct it from subsequently edited controls.
        source_inputs = {}
        scope = checkpoint.get("report")
        if not refresh:
            self._hmb_kling_input_capture = (dict(scope), source_inputs) if scope else None
        elif scope and scope.get("report_session"):
            held = getattr(self, "_hmb_kling_input_capture", None)
            if held and held[0] == scope and generation_id in held[1]:
                source_inputs = held[1]
        outputs = native.parameter_output_values if native is not None else {}
        completion_error = ""
        provider_failure: dict[str, Any] = {}
        saving_result = False
        try:
            if native is not None:
                self._save_native_to_recovery(native, raw)
                with self._observe_kling_provider_failure(native, provider_failure):
                    if refresh:
                        await native._refresh_async()
                    else:
                        with _observe_kling_sources(native, checkpoint, source_inputs):
                            await _kling_native.run_stock(
                                native, mark, route=MODEL_NAME_KLING_4, progress=self._publish_stock_generation_progress,
                            )
            generation_id = str(outputs.get("generation_id") or checkpoint.get("generation_id") or "")
            if source_inputs and generation_id not in source_inputs:
                # An inconsistent native result is still a local video, but has
                # no trustworthy binding to this submission or its evidence.
                checkpoint.pop("report", None)
                checkpoint.update(report_unavailable=True, report_unavailable_reason="report_generation_mismatch")
                source_inputs.clear()
            if saved is None and (native is None or native._execution_succeeded):
                if (raw is None or not generation_id or not raw.is_file()
                        or (native is not None and self._saved_video_path(outputs.get("video_url")) != raw)):
                    raise ValueError("Kling did not return a local MP4 in the recovery folder.")
                if native is not None:
                    checkpoint["raw_media_sha256"] = await self._run_blocking_generation_stage(self._video_media_sha256, raw)
                    checkpoint.update(generation_id=generation_id, status="result_failed")
                    if self._runtime_node_is_live(require_registered=True):
                        self.set_parameter_value(KLING_4_CHECKPOINT, dict(checkpoint))
                if self.is_cancellation_requested:
                    raise asyncio.CancelledError()
                self._publish_generation_preview("verifying", generation_id=generation_id)
                saving_result = True
                recovered = None
                if pending := checkpoint.get("pending_delivery"):
                    recovered = await self._run_blocking_generation_stage(self._recover_pending_delivery,
                                        destination, self._delivery_mov_format, generation_id, pending)
                if recovered is None:
                    saved, fingerprint = await self._publish_delivery_mov(raw, destination,
                        include_audio=checkpoint.get("include_audio") is not False, sound_tracks=checkpoint.get("sound_mix", ()),
                        preserve_hdr=checkpoint.get("dynamic_range") == "hdr")
                else:
                    saved, fingerprint = recovered
                checkpoint.update(saved_output=saved.resolve(), saved_output_sha256=fingerprint)
                checkpoint.pop("save_failure", None)
                checkpoint.pop("pending_delivery", None)
        except asyncio.CancelledError:
            generation_id = str(outputs.get("generation_id") or checkpoint.get("generation_id") or "")
            mark("cancelled_locally" if generation_id else checkpoint.get("status", "failed"), generation_id)
            raise
        except Exception as exc:
            generation_id = str(outputs.get("generation_id") or checkpoint.get("generation_id") or "")
            if not generation_id and not provider_failure:
                raise
            completion_error = self._safe_exception_message(exc)
            if saving_result and (failure := self._generation_save_failure(exc)):
                checkpoint["save_failure"] = failure
                if getattr(exc, "pending_path", None):
                    checkpoint["pending_delivery"] = {"path": exc.pending_path, "sha256": exc.pending_sha256,
                                                      "generation_id": generation_id}

        if saved is not None:
            if self._runtime_node_is_live(require_registered=True):
                previous = self.parameter_output_values.get("VIDEO_OUT")
                video = VideoUrlArtifact(value=saved.location, name=saved.name)
                self.parameter_output_values["provider_response"] = self._redact_sensitive(outputs.get("provider_response"))
                self.parameter_output_values["VIDEO_OUT"] = video
                self.parameter_output_values["video_url"] = self._native_local_video_preview_artifact(video)
                if raw is not None or getattr(previous, "value", None) != video.value:
                    self._hmb_generation_media_revision = min(2_147_483_647, self._hmb_generation_media_revision + 1)
                mark("succeeded", generation_id, local_saved=True)
                self._record_local_gallery_video("Kling", generation_id, checkpoint.get("saved_output"),
                                                 checkpoint.get("saved_output_sha256"), origin=checkpoint.get("origin") or {})
                self._record_completed_video_source(checkpoint.get("origin"), generation_id, saved)
                if not legacy and checkpoint.get("report"):
                    with suppress(Exception):
                        self._watch_local_kling_publication(checkpoint, generation_id)
            if raw is not None:
                with suppress(OSError):
                    raw.unlink()
            reported = None
            if not legacy and checkpoint.get("report"):
                try:
                    reported = await self._run_blocking_generation_stage(
                        self._enqueue_local_kling_report, checkpoint, generation_id, saved,
                        source_inputs.get(generation_id),
                    )
                except Exception as exc:
                    logger.warning("Kling publication scheduling failed (%s).", type(exc).__name__)
                    reported = False
            # Drop submitted bytes only once local persistence has completed.
            # A same-session refresh may retry a failed write, never generation.
            if reported is not False and reported != "sources_capture_failed":
                source_inputs.clear()
            if self._runtime_node_is_live(require_registered=True):
                details = f"Kling 영상을 저장했습니다. {saved.name}"
                if reported is False:
                    details += " 로동의 흔적 게시를 예약하지 못했습니다. 같은 결과를 다시 불러오면 재시도합니다."
                elif reported == "sources_capture_failed":
                    details += " 사용 소스와 프롬프트 기록을 저장하지 못했습니다. 같은 세션에서 결과를 다시 불러오면 재시도합니다."
                elif checkpoint.get("report_unavailable_reason") == "report_account_unverified":
                    details += " 렌더 시작 시 FN 계정을 확인하지 못해 자동으로 게시하지 않았습니다. 저장된 영상은 수동으로 보고할 수 있습니다."
                elif checkpoint.get("report_unavailable"):
                    details += " 로동의 흔적 게시 정보를 확인하지 못했습니다. 저장된 영상은 수동으로 보고할 수 있습니다."
                self._set_status_results(was_successful=True, result_details=details)
            return

        native_status = str(provider_failure.get("status") or outputs.get("generation_status") or "").lower()
        reason = outputs.get("result_details") or (native.get_parameter_value("result_details") if native else "")
        if native_status in KLING_4_TERMINAL_FAILURES:
            source_inputs.clear()
            checkpoint.pop("save_failure", None)
            checkpoint.pop("pending_delivery", None)
            status = "cancelled" if native_status == "cancelled" else "failed"
            code = provider_failure.get("provider_status_code")
            if code is not None:
                checkpoint["provider_status_code"] = code
            details = self._kling_terminal_message(status, generation_id, code, reason or completion_error)
        elif completion_error:
            status = "result_failed"
            message = "Kling 영상 저장에 실패했습니다." if saving_result else "Kling 결과를 가져오지 못했습니다."
            details = f"{message} 기존 작업 {generation_id} 결과를 다시 불러올 수 있습니다. {completion_error}"
        else:
            status = native_status
            if status not in {"timed_out", "running", "queued", "cancelled_locally"}:
                status = "result_failed" if generation_id else checkpoint.get("status", "failed")
            details = reason or "Kling 4.0 generation result is pending."
        if self._runtime_node_is_live(require_registered=True):
            mark(status, generation_id)
            self.parameter_output_values["provider_response"] = self._redact_sensitive(outputs.get("provider_response"))
            self._set_status_results(was_successful=False, result_details=self._safe_exception_message(details))
