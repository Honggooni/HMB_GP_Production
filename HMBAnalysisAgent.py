from __future__ import annotations

import asyncio
from concurrent.futures import Future
import copy
import hashlib
import logging
from pathlib import Path
import re
import secrets
import sys
from stat import S_ISREG
from tempfile import TemporaryDirectory
import threading
import weakref
from typing import Any
from urllib.parse import urlsplit

from _hmb_node_controls import (
    DataNode, _add_parameter, _add_widget_parameter, _mode, _set_parameter_silently,
)
from _hmb_analysis_delivery import (
    ANALYSIS_RESULT_TEXT_LIMIT, analysis_payload_sha256, invalidate_resolved_analysis_consumer,
    _ROLES, _AnalysisStateError, _analysis_role, _delivered_slot, _edited_result,
    _find_analysis_node, _live_analysis_nodes, _prompt_analysis_originals, _reference_tokens,
    _registered_node_class, _scope, analysis_render_input_preview, get_analysis_context,
    get_analysis_original, get_analysis_originals, get_analysis_results_only,
    prepare_analysis_for_run, schedule_analysis_refresh,
)
from _hmb_project import relocate_production_projects_path, resolve_project_drive_path
from _hmb_reference_analysis import ANALYSIS_CATEGORIES, AnalysisError, _source_path, analysis_model_choices
from _hmb_shot_routing import (_same_flow_nodes, assert_shot_editable, publish_source_widget_view, release_node_lifecycle,
                               schedule_post_registration_reconcile, shot_edit_locks)


UI = "HMB_ANALYSIS_UI_STATE"
STATE = "HMB_ANALYSIS_STATE"
FILE = "HMB_ANALYSIS_FILE"
_COMMAND = "__hmb_analysis_command"
_SCHEMA = "hmb-reference-analysis-state"
_KINDS = ("image", "video", "audio")
_ROLE_LOCK = threading.RLock()
_FIELD_LIMITS = {"PROJECT_STYLE_LOOK": 6000, "SCENE_CONTEXT": 6000,
                 "EMOTION_INTENT": 6000, "PRESERVED_TEXT": 6000, "VIDEO_VFX": 20000}
# One routing table for all projects. The Prompt's display labels may vary,
# but a camera cut or an audible effect never requests a visual effect.
_CATEGORY_FIELDS = {
    "composition": "SCENE_CONTEXT", "lighting_reference": "PROJECT_STYLE_LOOK",
    "color_look": "PROJECT_STYLE_LOOK", "character_pose": "EMOTION_INTENT",
    "appearance": "SCENE_CONTEXT", "camera": "SCENE_CONTEXT", "motion": "SCENE_CONTEXT",
    "cut_timing": "SCENE_CONTEXT", "effect_shape": "VIDEO_VFX", "effect_timing": "VIDEO_VFX",
    "audio_content": "SCENE_CONTEXT", "audio_delivery": "EMOTION_INTENT",
    "audio_rhythm": "SCENE_CONTEXT", "audio_effects": "SCENE_CONTEXT", "audio_timing": "SCENE_CONTEXT",
}
_CATEGORY_LABELS = {
    "camera": "카메라", "motion": "동작", "cut_timing": "컷 타이밍",
    "effect_shape": "이펙트 형태", "effect_timing": "이펙트 타이밍",
    "composition": "구도·프레이밍", "lighting_reference": "라이팅 참고", "color_look": "컬러 룩",
    "character_pose": "캐릭터 포즈", "appearance": "캐릭터·소품 외형",
    "audio_content": "대사·발음", "audio_delivery": "말투·감정", "audio_rhythm": "리듬·강약",
    "audio_effects": "효과음·환경음", "audio_timing": "시작·종료 타이밍",
}
_SUFFIXES = {
    "image": {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"},
    "video": {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"},
    "audio": {".wav", ".mp3", ".flac", ".m4a", ".aac", ".aif", ".aiff", ".ogg"},
}
_LOG = logging.getLogger(__name__)


def _shot_agent_module():
    # The SDK imports a node under a dynamic name. Follow the current
    # registration on each lookup so a hot reload cannot pin an old Agent.
    agent = _registered_node_class("HMBAgentLibrary")
    if agent is not None:
        module = sys.modules.get(agent.__module__)
        if module is not None and getattr(module, "HMBAgentLibrary", None) is agent:
            return module
    import HMBAgentLibrary
    return HMBAgentLibrary


def _text(value: Any, limit: int) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _seconds(value: Any) -> float | None:
    if type(value) not in (int, float) or not 0 <= value <= 86400:
        return None
    return round(float(value), 3)


def _local_file(value: Any) -> tuple[Path, str]:
    raw = relocate_production_projects_path(_text(value, 4096))
    candidate = Path(raw)
    if not raw or not candidate.is_absolute() or raw.startswith(("\\\\", "//")) or "://" in raw:
        raise _AnalysisStateError("이미지·영상·오디오의 로컬 파일을 선택하세요.")
    try:
        path = resolve_project_drive_path(candidate, strict=True)
    except (OSError, ValueError, RuntimeError):
        raise _AnalysisStateError("선택한 파일을 읽을 수 없습니다.") from None
    if str(path).startswith(("\\\\", "//")):
        raise _AnalysisStateError("이미지·영상·오디오의 로컬 파일을 선택하세요.")
    for kind, suffixes in _SUFFIXES.items():
        if path.suffix.casefold() in suffixes and path.is_file():
            return path, kind
    raise _AnalysisStateError("지원하는 이미지·영상·오디오 형식을 선택하세요.")


def _source_stamp(source: dict) -> list[Any]:
    raw, kind = source.get("path"), source.get("kind")
    if kind == "image" and isinstance(raw, str) and raw.startswith("data:image/"):
        if len(raw) > 45_000_000 or not raw.isascii():
            return []
        return ["data:" + hashlib.sha256(raw.encode("ascii")).hexdigest(), 0, 0, len(raw), 0, 0]
    try:
        path = _source_path(raw, kind).resolve(strict=True)
        stat = path.stat()
    except (OSError, ValueError, RuntimeError, TypeError):
        return []
    if not S_ISREG(stat.st_mode) or not stat.st_size:
        return []
    return [str(path), stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]


def _result(value: Any, kind: str) -> dict:
    if not isinstance(value, dict) or value.get("kind") != kind:
        return {}
    key, digest = value.get("cache_key"), value.get("source_digest")
    if not all(isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x) for x in (key, digest)):
        return {}
    supplied = value.get("observations")
    if not isinstance(supplied, dict):
        return {}
    observations = {}
    for category in ANALYSIS_CATEGORIES.get(kind, ()):
        rows = supplied.get(category)
        if not isinstance(rows, list):
            continue
        clean = []
        for row in rows[:12]:
            if not isinstance(row, dict):
                continue
            observation = _text(row.get("observation"), 480)
            interpretation = _text(row.get("interpretation"), 480)
            if not observation and not interpretation:
                continue
            item = {"observation": observation, "interpretation": interpretation}
            start, end = _seconds(row.get("start")), _seconds(row.get("end"))
            if start is not None:
                item["start"] = start
            if end is not None and start is not None and start <= end:
                item["end"] = end
            if kind == "video":
                start_frame, end_frame = row.get("start_frame"), row.get("end_frame")
                if type(start_frame) is int and start_frame >= 0:
                    item["start_frame"] = start_frame
                    if type(end_frame) is int and end_frame >= start_frame:
                        item["end_frame"] = end_frame
            clean.append(item)
        if clean:
            observations[category] = clean
    if not observations:
        return {}
    interval = value.get("range")
    interval = interval if isinstance(interval, dict) else {}
    result = {"cache_key": key, "source_digest": digest, "kind": kind, "range": {
        "start": _seconds(interval.get("start")), "end": _seconds(interval.get("end"))},
        "model": _text(value.get("model"), 128), "cache_hit": value.get("cache_hit") is True,
        "observations": observations}
    model_settings_digest = value.get("model_settings_sha256")
    if isinstance(model_settings_digest, str) and re.fullmatch("[0-9a-f]{64}", model_settings_digest):
        result["model_settings_sha256"] = model_settings_digest
    manual_run = value.get("manual_run_id")
    if isinstance(manual_run, str) and re.fullmatch("[0-9a-f]{32}", manual_run):
        result["manual_run_id"] = manual_run
    broker_request_id = value.get("broker_request_id")
    if isinstance(broker_request_id, str) and re.fullmatch("analysis-[0-9a-f]{32}", broker_request_id):
        result["broker_request_id"] = broker_request_id
    if kind in ("video", "audio"):
        field = "frame_ranges" if kind == "video" else "time_ranges"
        if ranges := _saved_ranges(value.get(field) or interval.get(field), kind):
            result[field] = ranges
    return result


_DEFAULT_ANALYSIS_MODEL = "gemini-4-carbon"


def _default_slot() -> dict:
    return {"origin": "", "kind": "", "source_id": "", "source_binding": "", "source_role": "after", "path": "",
            "model": _DEFAULT_ANALYSIS_MODEL, "guidance": "",
            "start": None, "end": None, "frame_ranges": [], "time_ranges": [], "full_video": False,
            "result": {}, "stamp": [], "categories": [], "analysis_pending": False,
            "edited_result": "", "edited_categories": [], "field_overrides": {},
            "applied": False, "prompt_applied": False, "results_only": False,
            "send_agent": False, "send_original": False, "original_stamp": [], "delivered": {},
            "needs_resend": [], "prompt_feedback": ""}


# Only the reviewed result is routed. Editing the preview must not silently
# replace the last delivery, even when a reanalysis reuses the same cache key.
_DELIVERY_FIELDS = ("source_id", "stamp", "result", "categories", "edited_result", "edited_categories",
                    "field_overrides", "model", "guidance", "start", "end", "full_video", "frame_ranges", "time_ranges")


def _delivery_snapshot(slot: dict, role: str) -> dict:
    snapshot = {"role": role, **{name: copy.deepcopy(slot[name]) for name in _DELIVERY_FIELDS}}
    if role == "before":
        snapshot["prompt_fields_sha256"] = analysis_payload_sha256(_prompt_result_fields(slot))
    return snapshot


def _retire_changed_delivery(slot: dict, *, source_changed: bool = False) -> None:
    """Discard stale material, retaining only the obligation to resend on its own route."""
    sent = slot.get("delivered")
    if not sent:
        return
    role = sent["role"]
    result = slot["result"]
    source_changed |= slot["source_id"] != sent["source_id"]
    if result:
        source_changed |= (slot["stamp"] != sent["stamp"]
                           or result["source_digest"] != sent["result"]["source_digest"])
    if not source_changed and role not in slot["needs_resend"]:
        return  # A new model, range or draft on unchanged media is still a preview.
    slot.update(needs_resend=[r for r in _ROLES if r == role or r in slot["needs_resend"]],
                delivered={}, send_agent=False, prompt_applied=False, applied=slot["send_original"])


_PROMPT_FEEDBACK = {
    "partial": "Prompt에 일부 항목만 반영됐습니다. 직접 편집한 항목과 반영 내용을 확인하세요.",
    "review": "Prompt와 미리보기가 다릅니다. 직접 편집한 항목과 반영 내용을 확인하세요.",
    "unknown": "Prompt 수신을 확인할 수 없습니다. 해당 샷의 반영 내용을 확인하세요.",
    "unsupported": "이 버전은 Prompt 수신 확인을 지원하지 않습니다. 해당 샷의 반영 내용을 확인하세요.",
}


def _prompt_receipt(owner, channel, shot, fields):
    """Verify the post-merge result. Legacy send acceptance is not a receipt."""
    confirm = getattr(owner, "_hmb_analysis_fields_sha256", None)
    if not callable(confirm):
        return "", "unsupported"
    requested = {name: value for name, value in fields.items() if value}
    try:
        received = confirm(channel, shot)
        if not received:
            return "", "unknown"
        if received == analysis_payload_sha256(requested):
            return received, ""
        read = getattr(owner, "_hmb_analysis_field_receipt", None)
        if callable(read):
            digest, accepted = read(channel, shot)
            if digest == received and accepted.intersection(requested.items()):
                return "", "partial"
    except (AttributeError, LookupError, RuntimeError, TypeError, ValueError):
        return "", "unknown"
    return "", "review"


def _preview_sent(slot: dict, role: str) -> bool:
    if role in slot.get("needs_resend", ()):
        return False
    if role == "before" and slot.get("prompt_feedback") in ("partial", "review", "unknown"):
        return False
    sent = slot.get("delivered", {})
    if not sent or sent.get("role") != role or any(sent[name] != slot[name] for name in _DELIVERY_FIELDS):
        return False
    return role != "before" or sent.get("prompt_fields_sha256") == analysis_payload_sha256(_prompt_result_fields(slot))


def _selected_result_items(slot: dict) -> list[dict]:
    selected = slot["categories"]
    return [{**item, "category": key} for key, rows in slot["result"].get("observations", {}).items()
            if not selected or key in selected for item in rows]


def _selected_categories(slot: dict, command: dict) -> list[str]:
    categories = command.get("categories", slot["categories"])
    observations = slot["result"].get("observations", {})
    if (not isinstance(categories, list)
            or any(not isinstance(key, str) or key not in observations for key in categories)):
        raise _AnalysisStateError("현재 소스의 분석 항목을 선택하세요.")
    return [key for key in observations if key in categories]


def _result_editor_text(slot: dict) -> str:
    if edited := _edited_result(slot):
        return edited
    return "\n".join(_format_result_item(row) for row in _selected_result_items(slot))[:ANALYSIS_RESULT_TEXT_LIMIT]


def _format_result_item(row: dict, *, include_interpretation: bool = True) -> str:
    timing = ""
    if "start_frame" in row:
        end = f"–{row['end_frame']}" if "end_frame" in row and row["end_frame"] != row["start_frame"] else ""
        timing = f" ({row['start_frame']}{end}프레임)"
    elif "start" in row:
        end = f"–{row['end']:g}" if "end" in row else ""
        timing = f" ({row['start']:g}{end}초)"
    text = row["observation"]
    if include_interpretation and row["interpretation"]:
        text = " · ".join(filter(None, (text, row["interpretation"])))
    return f"{_CATEGORY_LABELS[row['category']]}{timing} · {text}" if text else ""


def _bounded_prompt_lines(lines: list[str], limit: int) -> str:
    # Keep later observations (including cuts) visible even when a single
    # category alone could consume the entire field. Never shorten user edits.
    text = "\n".join(lines)
    if len(text) <= limit:
        return text
    remaining = limit - (len(lines) - 1)
    result = lines.copy()
    for index, i in enumerate(sorted(range(len(lines)), key=lambda i: len(lines[i]))):
        budget = remaining // (len(lines) - index)
        if len(lines[i]) > budget:
            result[i] = lines[i][:budget - 1] + "…"
        remaining -= len(result[i])
    return "\n".join(result)


def _prompt_result_fields(slot: dict) -> dict[str, str]:
    grouped = {field: [] for field in _FIELD_LIMITS}
    for row in _selected_result_items(slot):
        field = _CATEGORY_FIELDS[row["category"]]
        # Scene facts must come from observed source content. The analysis
        # schema contains no exact-literal evidence, so only an explicit edit
        # can fill PRESERVED_TEXT.
        line = _format_result_item(row, include_interpretation=field != "SCENE_CONTEXT")
        if line:
            grouped[field].append(" ".join(line.splitlines()))
    overrides = slot.get("field_overrides", {})
    return {field: overrides[field] if field in overrides else _bounded_prompt_lines(grouped[field], limit)
            for field, limit in _FIELD_LIMITS.items()}


def _valid_stamp(stamp: Any) -> bool:
    return (isinstance(stamp, list) and len(stamp) == 6 and isinstance(stamp[0], str)
            and all(type(part) is int for part in stamp[1:]))


def _check_prompt_audio_intervals(source, selection):
    """Never expand a Prompt clip across an unselected gap."""
    spans = source.get("time_ranges")
    if spans:
        requested = selection.get("time_ranges") or [selection]
        for clip in requested:
            if (clip.get("start") is None or clip.get("end") is None
                    or not any(row["start"] <= clip["start"] < clip["end"] <= row["end"] for row in spans)):
                raise _AnalysisStateError("Prompt에 지정된 각 음원 구간 안에서 분석 시간을 선택하세요.")


def _saved_ranges(value: Any, kind: str) -> list[dict]:
    if not value:
        return []
    from _hmb_reference_analysis import normalize_analysis_ranges

    try:
        return normalize_analysis_ranges(value, kind=kind)
    except AnalysisError:
        return []


def _normalize_slot(value: Any) -> dict:
    slot = _default_slot()
    if not isinstance(value, dict):
        return slot
    slot["results_only"] = value.get("results_only") is True
    kind, origin = value.get("kind"), value.get("origin")
    if kind not in _KINDS or origin not in ("prompt", "direct"):
        return slot
    # An explicit empty choice follows the same shot's Agent, including on reopen.
    saved_model = _text(value.get("model", slot["model"]), 128)
    slot.update(origin=origin, kind=kind, source_id=_text(value.get("source_id"), 512),
        source_binding=_text(value.get("source_binding"), 80) if origin == "prompt" else "",
        analysis_pending=value.get("analysis_pending") is True,
        source_role=value["source_role"] if value.get("source_role") in _ROLES else "after",
        path=_text(value.get("path"), 4096) if origin == "direct" else "",
        model=saved_model if saved_model in analysis_model_choices(kind) else "",
        guidance=_text(value.get("guidance"), 500),
        start=_seconds(value.get("start")) if kind != "image" else None,
        end=_seconds(value.get("end")) if kind != "image" else None)
    if kind in ("video", "audio"):
        field = "frame_ranges" if kind == "video" else "time_ranges"
        slot[field] = _saved_ranges(value.get(field), kind)
    if kind == "video":
        full_video = value.get("full_video")
        slot["full_video"] = full_video if type(full_video) is bool else (
            not slot["frame_ranges"] and slot["start"] is None and slot["end"] is None)
    result = _result(value.get("result"), kind)
    stamp, categories = value.get("stamp"), value.get("categories")
    if slot["analysis_pending"] and isinstance(categories, list):
        slot["categories"] = [key for key in ANALYSIS_CATEGORIES[kind] if key in categories]
    if result and _valid_stamp(stamp) and isinstance(categories, list):
        selected = [key for key in result["observations"] if key in categories]
        slot.update(result=result, stamp=list(stamp), categories=selected)
        edited_categories = value.get("edited_categories")
        if isinstance(edited_categories, list):
            slot.update(edited_result=_text(value.get("edited_result"), ANALYSIS_RESULT_TEXT_LIMIT),
                        edited_categories=[key for key in result["observations"] if key in edited_categories])
        overrides = value.get("field_overrides")
        if isinstance(overrides, dict):
            slot["field_overrides"] = {field: overrides[field][:limit] for field, limit in _FIELD_LIMITS.items()
                                       if isinstance(overrides.get(field), str)}
    original_stamp = value.get("original_stamp")
    original = (value.get("applied") is True
                and value.get("send_original", value.get("send_original_to_generator")) is True
                and _valid_stamp(original_stamp))
    # Legacy saves automatically set applied/send_agent on analysis completion.
    # Keep their previews and authored Prompt fields, never infer a manual send.
    pending = value.get("needs_resend")
    if isinstance(pending, list):
        slot["needs_resend"] = [role for role in _ROLES if role in pending]
    feedback = value.get("prompt_feedback")
    if isinstance(feedback, str) and feedback in _PROMPT_FEEDBACK:
        slot["prompt_feedback"] = feedback
    sent = value.get("delivered")
    if (isinstance(sent, dict) and sent.get("role") in _ROLES
            and slot["source_id"] and _text(sent.get("source_id"), 512)
            and (sent["source_id"] == slot["source_id"] or slot["source_binding"])
            and all(name in sent for name in _DELIVERY_FIELDS)):
        # Reuse the bounded result parser with no nested delivery or source override.
        clean = _normalize_slot({**slot, **{k: sent[k] for k in _DELIVERY_FIELDS}, "delivered": {}})
        if clean["result"]:
            slot["delivered"] = _delivery_snapshot(clean, sent["role"])
            if sent["role"] == "before":
                # Restoring a save never counts as sending the new field layout.
                slot["delivered"]["prompt_fields_sha256"] = _text(sent.get("prompt_fields_sha256"), 64)
    role = slot["delivered"].get("role")
    slot.update(send_agent=role == "after", send_original=original,
        prompt_applied=role == "before" and slot["prompt_feedback"] in ("", "unsupported"),
        original_stamp=list(original_stamp) if original else [], applied=original or role == "after")
    # Pre-guard saves could hold a new Picker source next to an old delivery.
    _retire_changed_delivery(slot)
    return slot


def _normalize_catalog(value: Any) -> dict:
    if not isinstance(value, dict) or not isinstance(value.get("shots"), list):
        return {}
    channel = _text(value.get("channel_uuid"), 128)
    if not channel or "\x1f" in channel:
        return {}
    rows = []
    numbers, shots = set(), set()
    for item in value["shots"][:5]:
        if not isinstance(item, dict):
            continue
        number, shot = item.get("number"), _text(item.get("shot_uuid"), 128)
        if type(number) is not int or not 1 <= number <= 5 or not shot or "\x1f" in shot or number in numbers or shot in shots:
            continue
        numbers.add(number)
        shots.add(shot)
        rows.append({"number": number, "shot_uuid": shot, "name": _text(item.get("name"), 128) or f"샷 {number}",
                     **({"prompt_profile": "superwings12"} if item.get("prompt_profile") == "superwings12" else {})})
    return {"channel_uuid": channel, "shots": sorted(rows, key=lambda row: row["number"])} if rows else {}


def _notify_prompt_media_changed(owner: Any, channel: str, shot: str, *, changed_role: str = "") -> None:
    invalidate = getattr(owner, "_hmb_invalidate_analysis_route", None)
    if changed_role in _ROLES and callable(invalidate):
        invalidate(channel_uuid=channel, shot_uuid=shot, role=changed_role)
    notify = getattr(owner, "_hmb_notify_analysis_delivery_changed", None)
    if callable(notify):
        notify(channel_uuid=channel, shot_uuid=shot)


def _local_preview_url(raw: Any) -> str:
    raw = _text(raw, 8192)
    if any(ord(char) < 32 or ord(char) == 127 for char in raw):
        return ""
    try:
        parsed = urlsplit(raw)
        if raw.startswith("/") and not raw.startswith(("//", "/\\")):
            return raw
        if (parsed.scheme in ("http", "https") and parsed.hostname in ("localhost", "127.0.0.1", "::1")
                and not parsed.username and not parsed.password):
            return raw
    except ValueError:
        pass
    return ""


def _preview(source: dict) -> str:
    raw, kind = source.get("path"), source.get("kind")
    prepared = _local_preview_url(source.get("preview_url")) if kind in ("image", "video", "audio") else ""
    try:
        if kind == "image":
            from HMBImageAssetLibrary import _asset_thumbnail_url, _generate_thumbnail_payload, _publish_thumbnail_payload

            if isinstance(raw, str) and raw.startswith("data:image/"):
                from _hmb_reference_analysis import _read_source, _source_suffix

                with TemporaryDirectory(prefix="hmb-analysis-preview-") as directory:
                    stage = Path(directory) / ("source" + _source_suffix(raw, kind))
                    digest = _read_source(raw, kind, stage=stage, is_live=lambda: True)
                    payload, extension, _, _ = _generate_thumbnail_payload(stage)
                return _local_preview_url(_publish_thumbnail_payload(payload, extension, "analysis", digest)) or prepared
            path = _source_path(raw, kind)
            return _local_preview_url(_asset_thumbnail_url(path, "analysis")) or prepared
        if kind in ("video", "audio"):
            if prepared:
                return prepared
            from HMBVideoPickerLibrary import _external_media_url

            return _local_preview_url(_external_media_url(_source_path(raw, kind)))
    except (AttributeError, ImportError, OSError, RuntimeError, TypeError, ValueError):
        pass
    return prepared


def _analysis_timeline(source: dict, legacy_start: float | None, legacy_end: float | None) -> dict:
    kind = source.get("kind")
    try:
        if kind == "video":
            from _hmb_reference_analysis import analysis_video_frame_info

            return analysis_video_frame_info(source["path"], legacy_start=legacy_start, legacy_end=legacy_end)
        if kind == "audio" and not _seconds(source.get("duration_seconds")):
            from _hmb_reference_analysis import analysis_audio_duration

            return {"duration_seconds": analysis_audio_duration(source["path"])}
    except (AnalysisError, OSError, RuntimeError, ValueError):
        return {"timeline_error": True}
    return {}


class HMBAnalysisAgent(DataNode):
    _hmb_reference_analysis_node = True

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.category = "HMB_GP_Production"
        self.metadata = {**dict(getattr(self, "metadata", {}) or {}),
            "library": "HMB_GP_Production", "node_type": "HMBAnalysisAgent",
            "hmb_native_studio_ui": {"schema": "hmb-native-studio-ui", "version": 1,
                "node_type": "HMBAnalysisAgent", "widget": "HMBAnalysisAgentWidget"}}
        self.description = "Shot-scoped reference image, video, and audio analysis."
        self._lock = threading.RLock()
        self._role: str | None = None
        self._slots: dict[str, dict] = {}
        self._retired_slots = {}
        self._hmb_analysis_receipts = {}
        self._active = ("", "")
        self._revision = 0
        self._ack = ""
        self._recent: list[str] = []
        self._status = ""
        self._error = ""
        self._job: tuple[str, threading.Event] | None = None
        self._hmb_node_deleted = False
        self._syncing = False
        self._sources_key = ("", "")
        self._sources: list[dict] = []
        self._selected_source: dict = {}
        self._catalog: dict = {}
        self._default_model: str | None = None
        self._refresh_queued = False
        self._refresh_preserve_results = False
        self._preview_request = None
        self._preview_task = None
        size = getattr(self, "set_initial_node_size", None)
        if callable(size):
            size(width=780, height=1160)
        else:
            self.metadata.setdefault("size", {"width": 780, "height": 1160})
        _add_widget_parameter(self, widget_name="HMBAnalysisAgentWidget", name=UI, default_value={},
            type="dict", input_types=["dict"], allow_input=False, allow_output=False, allow_property=True,
            allowed_modes=_mode("PROPERTY"), ui_options={"display_name": "HMB Analysis Agent",
                "is_full_width": True, "width": 736, "height": 1055, "min_width": 606, "min_height": 625,
                "expandable": True, "resizable": True})
        _add_parameter(self, name=STATE, type="dict", default_value={}, allow_input=False,
            allow_output=False, allow_property=True, allowed_modes=_mode("PROPERTY"),
            ui_options={"hide": True, "hide_property": True, "hide_handles": True})
        _add_parameter(self, name=FILE, type="str", default_value="", allow_input=False,
            allow_output=False, allow_property=True, allowed_modes=_mode("PROPERTY"),
            ui_options={"display_name": "직접 분석할 파일", "clickable_file_browser": True})
        self._publish()
        schedule_post_registration_reconcile(self)

    def _ensure_registered_role(self) -> None:
        if _analysis_role(self) is not None:
            return
        flow, nodes = _same_flow_nodes(self)
        if not flow or self not in nodes:
            return
        with _ROLE_LOCK:
            occupied = {_analysis_role(node) for node in _live_analysis_nodes(nodes)}
            if self._role is None:
                self._role = next((role for role in _ROLES if role not in occupied), None)

    def _role_options(self) -> tuple[str, list[str], bool]:
        role = _analysis_role(self) or "after"
        flow, nodes = _same_flow_nodes(self)
        if not flow or self not in nodes:
            return role, list(_ROLES), False
        live = _live_analysis_nodes(nodes)
        if len(live) > len(_ROLES):
            return role, [role], True
        occupied = {_analysis_role(node) for node in live if node is not self}
        return role, [option for option in _ROLES if option == role or option not in occupied], role in occupied

    def _set_role(self, command: dict) -> None:
        role = command.get("role")
        if role not in _ROLES:
            raise _AnalysisStateError("선행 분석 또는 후속 분석을 선택하세요.")
        flow, nodes = _same_flow_nodes(self)
        if not flow or self not in nodes:
            raise _AnalysisStateError("분석 노드가 워크플로에 등록된 뒤 다시 시도하세요.")
        with _ROLE_LOCK, self._lock:
            if self._job is not None:
                raise _AnalysisStateError("실행 중인 분석이 완료된 뒤 사용 위치를 바꾸세요.")
            if type(command.get("revision")) is not int or command["revision"] != self._revision:
                raise _AnalysisStateError("분석 상태가 변경되었습니다. 사용 위치를 다시 선택하세요.")
            live = _live_analysis_nodes(nodes)
            if len(live) > len(_ROLES) or any(node is not self and _analysis_role(node) == role for node in live):
                raise _AnalysisStateError("이 워크플로에서 해당 사용 위치의 분석 노드가 이미 있습니다.")
            self._role = role
            self._hmb_analysis_receipts.clear()
        self._refresh_sources(preserve_results=True)
        for owner, catalog in self._registered_catalogs():
            for shot in catalog["shots"]:
                _notify_prompt_media_changed(owner, catalog["channel_uuid"], shot["shot_uuid"])
        for node in live:
            if node is not self:
                node._hmb_schedule_analysis_refresh(preserve_results=True)
        self._status = "선행 분석으로 설정" if role == "before" else "후속 분석으로 설정"

    def _registered_catalogs(self, *, include_suspended: bool = False) -> list[tuple[Any, dict]]:
        from _hmb_connection_management import relationship_suspended

        flow, nodes = _same_flow_nodes(self)
        role = _analysis_role(self)
        if not flow or self not in nodes or role is None or _find_analysis_node(nodes, role=role) is not self:
            return []
        prompt_class = _registered_node_class("HMBPromptLibrary")
        catalogs = []
        for node in nodes:
            if (type(node) is not prompt_class or getattr(node, "_hmb_node_deleted", False)
                    or (not include_suspended and relationship_suspended(node, self))):
                continue
            getter = getattr(node, "_hmb_analysis_catalog", None)
            if not callable(getter):
                continue
            try:
                catalog = _normalize_catalog(getter())
            except (RuntimeError, ValueError):
                continue
            if catalog:
                catalogs.append((node, catalog))
        return catalogs

    def _hmb_connection_dependency_shots(self, source: Any, *, include_suspended: bool = False) -> list[dict]:
        catalogs = self._registered_catalogs(include_suspended=include_suspended)
        return [dict(channel_uuid=catalog["channel_uuid"], **row) for owner, catalog in catalogs if owner is source
                for row in catalog["shots"] if self._exact_owner(catalogs, catalog["channel_uuid"], row["shot_uuid"]) is source]

    def _hmb_deletion_dependencies(self) -> list[Any]:
        catalogs = self._registered_catalogs()
        return [owner for owner, catalog in catalogs if any(
            self._exact_owner(catalogs, catalog["channel_uuid"], row["shot_uuid"]) is owner for row in catalog["shots"])]

    def _hmb_refresh_retained_analysis_binding(self, source: Any) -> bool:
        # Reproject the link display without touching the stored Analysis slots.
        if _analysis_role(self) == "after":
            for row in self._hmb_connection_dependency_shots(source, include_suspended=True):
                _notify_prompt_media_changed(source, row["channel_uuid"], row["shot_uuid"])
        return self._hmb_schedule_analysis_refresh(preserve_results=True)

    @staticmethod
    def _exact_owner(catalogs: list[tuple[Any, dict]], channel: str, shot: str) -> Any | None:
        matched = [owner for owner, catalog in catalogs if catalog["channel_uuid"] == channel
                   and any(row["shot_uuid"] == shot for row in catalog["shots"])]
        return matched[0] if len(matched) == 1 else None

    def _resolve_source(self, owner: Any, channel: str, shot: str, slot: dict, *, execution: bool = False) -> dict:
        if slot["origin"] == "direct":
            try:
                path, kind = _local_file(slot["path"])
            except _AnalysisStateError:
                return {}
            if kind != slot["kind"]:
                return {}
            return {"kind": kind, "source_id": slot["source_id"], "name": path.name, "path": str(path)}
        if slot["origin"] != "prompt":
            return {}
        getter = getattr(owner, "_hmb_analysis_upstream_reference_for" if _analysis_role(self) == "before"
                         else "_hmb_analysis_reference_for", None)
        if not callable(getter):
            return {}
        try:
            row = getter(channel_uuid=channel, shot_uuid=shot, kind=slot["kind"],
                         source_id=slot.get("source_binding") or slot["source_id"])
        except (RuntimeError, ValueError):
            if execution:
                raise
            return {}
        binding = slot.get("source_binding")
        if (not isinstance(row, dict) or row.get("kind") != slot["kind"] or not _text(row.get("source_id"), 512)
                or (row.get("source_binding") != binding if binding else row["source_id"] != slot["source_id"])
                or not isinstance(row.get("path"), str) or not row["path"]):
            return {}
        return row

    def _image_catalog(self):
        from _hmb_connection_management import relationship_suspended

        flow, nodes = _same_flow_nodes(self)
        if not flow or self not in nodes:
            return {}
        image_class = _registered_node_class("HMBImageAssetLibrary")
        sources = [node for node in nodes if type(node) is image_class
                   and not getattr(node, "_hmb_node_deleted", False)
                   and not relationship_suspended(node, self)]
        if len(sources) != 1:
            return {}
        return _normalize_catalog(sources[0]._hmb_shot_routing_catalog())

    def _refresh_sources(self, *, preserve_results: bool = False, page_only: bool = False) -> None:
        self._ensure_registered_role()
        with self._lock:
            if not page_only:
                # Source/configuration changes invalidate inactive media views.
                # Saved analysis text remains in its exact UUID-owned slot.
                self._display_pages = {}
            expected_active = self._active
        channel, shot = expected_active
        catalogs = self._registered_catalogs()
        image_catalog = self._image_catalog()
        if preserve_results and channel and shot and self._exact_owner(catalogs, channel, shot) is None:
            catalogs = []  # Keep the saved selection while its connection is absent.
        channels = {catalog["channel_uuid"] for _, catalog in catalogs}
        if channel not in channels and len(channels) == 1:
            channel = next(iter(channels))
        all_rows = [row for _, catalog in catalogs if catalog["channel_uuid"] == channel
                    for row in catalog["shots"]]
        rows = [row for row in all_rows if sum(
            other["number"] == row["number"] or other["shot_uuid"] == row["shot_uuid"]
            for other in all_rows
        ) == 1]
        if image_catalog and (not preserve_results or not channel or channel == image_catalog["channel_uuid"]):
            channel = image_catalog["channel_uuid"]
            # The ImageAsset supplies row order, not the connected Prompt's labels.
            rows = [dict(row) for row in image_catalog["shots"]]
            for row in rows:
                row.pop("prompt_profile", None)
                matches = [p for _, catalog in catalogs if catalog["channel_uuid"] == channel
                           for p in catalog["shots"] if p["shot_uuid"] == row["shot_uuid"]]
                if len(matches) == 1 and "prompt_profile" in matches[0]:
                    row["prompt_profile"] = matches[0]["prompt_profile"]
        rows.sort(key=lambda row: row["number"])
        owner = None
        if rows:
            if not any(row["shot_uuid"] == shot for row in rows):
                shot = rows[0]["shot_uuid"]
            owner = self._exact_owner(catalogs, channel, shot)
        with self._lock:
            if self._active != expected_active:
                return
            if owner is None:
                self._catalog = {"channel_uuid": channel, "shots": rows} if rows else {}
                if rows:
                    self._active = (channel, shot)
                self._sources, self._selected_source = [], {}
                self._default_model = None
                self._preview_request = None
                return
            self._catalog = {"channel_uuid": channel, "shots": rows}
            self._active = (channel, shot)
            if self._active != expected_active:
                self._default_model = None
            slot = copy.deepcopy(self._slots.get(_scope(channel, shot), _default_slot()))
        try:
            default_model = _shot_agent_module().get_same_shot_analysis_model_label(
                owner, channel_uuid=channel, shot_uuid=shot)
        except (ImportError, AnalysisError):
            default_model = None
        sources = []
        preview_getter = getattr(owner, "_hmb_analysis_upstream_preview_sources_for" if _analysis_role(self) == "before"
                                 else "_hmb_analysis_preview_sources_for", None)
        prepared_page = page_only and callable(preview_getter)
        getter = preview_getter if prepared_page else getattr(
            owner, "_hmb_analysis_upstream_sources_for" if _analysis_role(self) == "before"
            else "_hmb_analysis_sources_for", None)
        if callable(getter):
            try:
                sources = getter(channel_uuid=channel, shot_uuid=shot)
            except (RuntimeError, ValueError):
                pass
        if prepared_page:
            # A page switch only reads the exact-Shot prepared display. Execution
            # and edits still resolve and stamp the current original independently.
            selected = next((row for row in sources if isinstance(row, dict)
                             and row.get("kind") == slot["kind"] and row.get("source_id") == slot["source_id"]), {}) \
                if slot["origin"] == "prompt" else {}
            if slot["origin"] == "direct":
                selected = {"kind": slot["kind"], "source_id": slot["source_id"],
                            "name": Path(slot["path"]).name, "path": slot["path"]}
        else:
            selected = self._resolve_source(owner, channel, shot, slot) if slot["origin"] else {}
        path = selected.get("path", "")
        stamp = ((slot["stamp"] or slot["original_stamp"]) if prepared_page else
                 (_source_stamp(selected) if selected and (slot["result"] or slot["send_original"]
                  or not path.startswith("data:image/")) else []))
        other_role_source = not selected and slot["origin"] == "prompt" and slot["source_role"] != _analysis_role(self)
        invalidated = not prepared_page and not other_role_source and bool(slot["result"] and (
            stamp != slot["stamp"] or selected.get("source_id") != slot["source_id"]))
        original_changed = not prepared_page and not other_role_source and slot["send_original"] and stamp != slot["original_stamp"]
        with self._lock:
            current = self._slots.get(_scope(channel, shot), _default_slot())
            if self._active != (channel, shot) or current != slot:
                return
            self._default_model = default_model
            self._sources_key = self._active
            projected = [{key: row[key] for key in ("kind", "source_id", "name")
                              if key in row} for row in sources[:160]
                if isinstance(row, dict)] if isinstance(sources, list) else []
            if projected != self._sources:
                self._sources = projected
                self._revision += 1
            previous_source = self._selected_source
            self._selected_source = {key: selected[key] for key in (
                                     "kind", "source_id", "name", "duration_seconds", "start_seconds", "end_seconds")
                                     if key in selected}
            identity = (self._active, _analysis_role(self), selected.get("kind"), selected.get("source_id"), path,
                        () if path.startswith("data:image/") else tuple(stamp), slot["start"], slot["end"])
            cached_preview = getattr(self, "_preview_cache", {}).get(identity)
            if not selected:
                self._preview_request = None
            elif cached_preview is not None:
                self._preview_request = None
                self._selected_source.update(cached_preview)
            elif self._preview_request is not None and self._preview_request[0] == identity:
                for field in ("preview_url", "frame_count", "frame_rate", "duration_seconds",
                              "legacy_frame_ranges", "timeline_error"):
                    if field in previous_source:
                        self._selected_source[field] = previous_source[field]
                if self._preview_task is None and "preview_url" not in previous_source:
                    self._queue_preview(identity, selected, slot["start"], slot["end"])
            else:
                self._queue_preview(identity, selected, slot["start"], slot["end"])
            may_invalidate = not preserve_results and not (self._job and self._job[0] == _scope(channel, shot))
            if (not prepared_page and may_invalidate and not slot.get("source_binding")
                    and selected.get("source_binding") and selected.get("source_id") == slot["source_id"]):
                current["source_binding"] = selected["source_binding"]
            if invalidated and may_invalidate:
                current.update(result={}, stamp=[], edited_result="", edited_categories=[],
                               field_overrides={}, analysis_pending=True, prompt_feedback="")
                # An unavailable source during reconnect is not proof of replacement.
                # Keep its old snapshot for execution-time verification in that case.
                _retire_changed_delivery(current, source_changed=bool(stamp))
            if original_changed and may_invalidate:
                current.update(original_stamp=[], send_original=False,
                               applied=current["send_agent"] and bool(current["result"]))
            if (invalidated or original_changed) and may_invalidate:
                self._revision += 1
                self._status = "참고 소스가 변경되어 다시 분석해야 합니다."
        if (invalidated or original_changed) and may_invalidate:
            invalidate_resolved_analysis_consumer(self)
            _notify_prompt_media_changed(owner, channel, shot, changed_role=_analysis_role(self))

    def _queue_preview(self, identity: tuple, source: dict, legacy_start: float | None, legacy_end: float | None) -> None:
        if self._preview_request is None or self._preview_request[0] != identity:
            self._preview_request = (identity, source, legacy_start, legacy_end)
        if self._preview_task is not None:
            return
        try:
            from griptape_nodes.retained_mode.engine import has_current_engine
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

            if not has_current_engine():
                return
            loop = GriptapeNodes.EventManager().event_loop
            if loop is None or not loop.is_running():
                return
        except (AttributeError, ImportError, RuntimeError):
            return

        async def render_latest() -> None:
            while True:
                with self._lock:
                    request = self._preview_request
                    if self._hmb_node_deleted or request is None:
                        self._preview_task = None
                        return
                try:
                    url, timeline = await asyncio.gather(
                        asyncio.to_thread(_preview, request[1]),
                        asyncio.to_thread(_analysis_timeline, *request[1:]),
                    )
                except Exception:
                    url, timeline = "", {"timeline_error": True}
                with self._lock:
                    if url and not timeline.get("timeline_error") and not self._hmb_node_deleted:
                        cache = getattr(self, "_preview_cache", {})
                        cache.pop(request[0], None)
                        cache[request[0]] = {"preview_url": url, **timeline}
                        while len(cache) > 10:
                            cache.pop(next(iter(cache)))
                        self._preview_cache = cache
                    if self._preview_request is not request:
                        continue
                    self._preview_task = None
                    if self._hmb_node_deleted:
                        return
                    self._selected_source["preview_url"] = url
                    self._selected_source.update(timeline)
                self._publish()
                return

        coroutine = render_latest()
        try:
            self._preview_task = asyncio.run_coroutine_threadsafe(coroutine, loop)
        except RuntimeError:
            coroutine.close()

    def _hmb_assert_shots_retirable(self, channel_uuid, shot_uuids):
        with self._lock:
            if self._job and self._job[0] in {_scope(channel_uuid, uid) for uid in shot_uuids}:
                raise ValueError("분석 작업이 끝난 뒤 샷을 변경하세요.")

    def _hmb_retire_shots(self, channel_uuid, shot_uuids):
        keys = {_scope(channel_uuid, uid) for uid in shot_uuids}
        with self._lock:
            removed = keys.intersection(self._slots)
            if not removed and _scope(*self._active) not in keys:
                return
            # Retired analyses must not consume the 32 live restore slots.
            for key in removed:
                self._retired_slots[key] = self._slots.pop(key)
                for role in _ROLES:
                    self._hmb_analysis_receipts.pop((role, key), None)
            self._revision += 1
        self._refresh_sources()
        self._publish()

    def _hmb_shot_edit_locks_changed(self) -> None:
        with self._lock:
            current = self.get_parameter_value(UI)
            locks = shot_edit_locks(self)
            if not isinstance(current, dict) or current.get("shot_edit_locks", []) == locks:
                return
            view = {**current, "shot_edit_locks": locks}
            _set_parameter_silently(self, UI, view)
            publish_source_widget_view(self, UI, view)

    def _require_editable_shot(self, channel: str, shot: str) -> None:
        try:
            assert_shot_editable(self, channel, shot)
        except ValueError as exc:
            raise _AnalysisStateError(str(exc)) from exc

    def _hmb_analysis_delivery_token(self, key):
        with self._lock:
            slot = self._slots.get(key)
            delivered = _delivered_slot(slot, _analysis_role(self))
            return analysis_payload_sha256(delivered) if delivered else ""

    def _hmb_analysis_shot_received(self, role, channel, shot):
        key = _scope(channel, shot)
        receipt = self._hmb_analysis_receipts.get((role, key))
        if (not receipt or not _preview_sent(self._slots.get(key, {}), role)
                or receipt[0] != self._hmb_analysis_delivery_token(key)):
            return False
        if role == "after":
            return any(link.active for link in receipt[2])
        owner = receipt[2]()
        return owner is not None and receipt[1] == owner._hmb_analysis_fields_sha256(channel, shot)

    @staticmethod
    def _public_slot(slot: dict, role: str, profile: str) -> dict:
        view = {k: copy.deepcopy(v) for k, v in slot.items()
                if k not in ("path", "source_role", "source_binding", "stamp", "original_stamp", "edited_result",
                             "edited_categories", "field_overrides", "prompt_applied", "delivered",
                             "needs_resend", "prompt_feedback")}
        view["needs_resend"] = role in slot.get("needs_resend", ())
        feedback = slot.get("prompt_feedback") if role == "before" else ""
        if feedback:
            view["prompt_feedback"] = _PROMPT_FEEDBACK[feedback]
        view["sent"] = _preview_sent(slot, role) and not feedback
        if role == "before":
            view["prompt_profile"] = profile
            view["fields"] = _prompt_result_fields(slot)
            view["category_fields"] = {k: _CATEGORY_FIELDS[k] for k in ANALYSIS_CATEGORIES.get(slot["kind"], ())}
        return view

    def _publish(self) -> None:
        role, available_roles, role_conflict = self._role_options()
        with self._lock:
            if self._hmb_node_deleted:
                return
            channel, shot = self._active
            key = _scope(channel, shot)
            slot = self._slots.get(key, _default_slot())
            profiles = {r["shot_uuid"]: r.get("prompt_profile", "default") for r in self._catalog.get("shots", [])}
            public = self._public_slot(slot, role, profiles.get(shot, "default"))
            source = copy.deepcopy(self._selected_source) if self._sources_key == self._active else {}
            legacy_frames = source.pop("legacy_frame_ranges", [])
            if slot["kind"] == "video" and not public["frame_ranges"]:
                public["frame_ranges"] = legacy_frames
            if slot["kind"] == "audio" and not public["time_ranges"] and (slot["start"] is not None or slot["end"] is not None):
                start = slot["start"] or 0
                end = slot["end"] if slot["end"] is not None else _seconds(source.get("duration_seconds"))
                if end is not None and 0 < end - start <= 30:
                    public["time_ranges"] = [{"start": start, "end": end}]
            jobs = self._job[0] if self._job is not None else ""
            rows = [{**row, "busy": _scope(channel, row["shot_uuid"]) == jobs,
                     "needs_resend": role in self._slots.get(_scope(channel, row["shot_uuid"]), {}).get("needs_resend", ()),
                     "applied": self._hmb_analysis_shot_received(role, channel, row["shot_uuid"])}
                    for row in self._catalog.get("shots", [])]
            state = {"schema": _SCHEMA, "version": 1, "role": role, "active": list(self._active),
                     "slots": copy.deepcopy(self._slots)}
            if self._retired_slots:
                state["retired_slots"] = copy.deepcopy(self._retired_slots)
            widget = {"revision": self._revision, "ack": self._ack, "shot_edit_locks": shot_edit_locks(self),
                "role": role, "available_roles": available_roles, "role_conflict": role_conflict,
                "channel_uuid": channel if rows else "", "shot_uuid": shot if rows else "",
                "shots": rows, "slot": public, "result_text": _result_editor_text(slot),
                "sources": copy.deepcopy(self._sources) if self._sources_key == self._active else [],
                "source": source,
                "default_model": self._default_model,
                "categories": ANALYSIS_CATEGORIES.get(slot["kind"], ()),
                "busy": jobs == key and bool(key), "running": bool(jobs),
                "status": self._status or ("사용 위치가 중복되었습니다. 사용 가능한 위치를 선택하세요." if role_conflict
                    else "Prompt의 샷을 연결하세요." if not rows else ""),
                "error": self._error}
            # Transient public pages, never saved/routed as analysis authority.
            # Inactive text is already in memory; do not probe files or compile
            # execution documents just to display another tab.
            cached = getattr(self, "_display_pages", {})
            cache_key = (channel, shot, role)
            cached[cache_key] = {name: copy.deepcopy(widget[name]) for name in
                ("slot", "result_text", "source", "sources", "default_model", "categories", "busy")}
            pages = {}
            live_keys = set()
            for row in rows:
                row_id = row["shot_uuid"]
                identity = (channel, row_id, role)
                live_keys.add(identity)
                saved = self._slots.get(_scope(channel, row_id), _default_slot())
                shown = self._public_slot(saved, role, profiles[row_id])
                page = copy.deepcopy(cached.get(identity, {}))
                if page.get("slot", {}).get("source_id") != shown["source_id"]:
                    page = {}
                page.update(slot=shown, result_text=_result_editor_text(saved),
                            categories=ANALYSIS_CATEGORIES.get(saved["kind"], ()), busy=row["busy"])
                pages[row_id] = page
            self._display_pages = {identity: value for identity, value in cached.items() if identity in live_keys}
            widget["display_pages"] = pages
            self._syncing = True
            try:
                _set_parameter_silently(self, STATE, state)
                _set_parameter_silently(self, UI, widget)
                publish = getattr(self, "publish_update_to_parameter", None)
                if callable(publish):
                    publish(UI, widget)
            finally:
                self._syncing = False

    def set_parameter_value(self, name: str, value: Any, *args: Any, **kwargs: Any) -> Any:
        if name == UI and isinstance(value, dict) and isinstance(value.get(_COMMAND), dict):
            kwargs["emit_change"] = False
        if name == STATE and kwargs.get("initial_setup") is True and hasattr(self, "_lock") and not self._syncing:
            with _ROLE_LOCK, self._lock:
                if isinstance(value, dict) and value.get("schema") == _SCHEMA and type(value.get("version")) is int and value["version"] == 1:
                    self._role = value["role"] if value.get("role") in _ROLES else "after"
                    active, supplied = value.get("active"), value.get("slots")
                    if isinstance(active, list) and len(active) == 2:
                        self._active = tuple(_text(part, 128) for part in active)
                    if isinstance(supplied, dict):
                        self._hmb_analysis_receipts.clear()
                        retired = value.get("retired_slots")
                        self._retired_slots = copy.deepcopy(retired) if isinstance(retired, dict) else {}
                        self._slots = {key: _normalize_slot(slot) for key, slot in list(supplied.items())[:32]
                            if isinstance(key, str) and len(key) <= 257 and key.count("\x1f") == 1}
        return super().set_parameter_value(name, value, *args, **kwargs)

    def _hmb_post_registration_shot_discovery(self) -> None:
        self._refresh_sources()
        self._publish()
        for owner, catalog in self._registered_catalogs():
            for shot in catalog["shots"]:
                _notify_prompt_media_changed(owner, catalog["channel_uuid"], shot["shot_uuid"])
        _, nodes = _same_flow_nodes(self)
        for node in _live_analysis_nodes(nodes):
            if node is not self:
                node._hmb_schedule_analysis_refresh(preserve_results=True)

    def _hmb_schedule_analysis_refresh(self, *, preserve_results: bool = False) -> bool:
        try:
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

            loop = GriptapeNodes.EventManager().event_loop
            if loop is None or loop.is_closed():
                return False
        except (ImportError, AttributeError, RuntimeError):
            return False
        with self._lock:
            if self._hmb_node_deleted:
                return False
            self._refresh_preserve_results = self._refresh_preserve_results or preserve_results
            if self._refresh_queued:
                return True
            self._refresh_queued = True

        def refresh() -> None:
            with self._lock:
                self._refresh_queued = False
                keep_results = self._refresh_preserve_results
                self._refresh_preserve_results = False
                if self._hmb_node_deleted:
                    return
            self._refresh_sources(preserve_results=keep_results)
            self._publish()

        try:
            from _hmb_shot_routing import _shot_edit_workflow
            with _shot_edit_workflow(self):
                loop.call_soon_threadsafe(refresh)
        except RuntimeError:
            with self._lock:
                self._refresh_queued = False
                self._refresh_preserve_results = False
            return False
        return True

    def after_deserialize(self, *args: Any, **kwargs: Any) -> Any:
        result = getattr(super(), "after_deserialize", lambda *_a, **_k: None)(*args, **kwargs)
        schedule_post_registration_reconcile(self)
        return result

    def after_node_deleted(self, *args: Any, **kwargs: Any) -> Any:
        _, nodes = _same_flow_nodes(self)
        catalogs = self._registered_catalogs()
        with self._lock:
            self._hmb_node_deleted = True
            self._hmb_analysis_receipts.clear()
            if self._job is not None:
                self._job[1].set()
        for node in _live_analysis_nodes(nodes):
            node._hmb_schedule_analysis_refresh(preserve_results=True)
        for owner, catalog in catalogs:
            for shot in catalog["shots"]:
                _notify_prompt_media_changed(owner, catalog["channel_uuid"], shot["shot_uuid"])
        release_node_lifecycle(self)
        return getattr(super(), "after_node_deleted", lambda *_a, **_k: None)(*args, **kwargs)

    def _select_source(self, channel: str, shot: str, slot: dict, *, publish: bool = True) -> None:
        self._require_editable_shot(channel, shot)
        key = _scope(channel, shot)
        with self._lock:
            if self._job is not None and self._job[0] == key:
                raise _AnalysisStateError("이 샷의 분석이 완료된 뒤 소스를 바꾸세요.")
            if key not in self._slots and len(self._slots) >= 32:
                raise _AnalysisStateError("분석 작업의 샷 저장 공간이 가득 찼습니다.")
            current = self._slots.get(key, {})
            slot["results_only"] = current.get("results_only", False)
            slot["source_role"] = _analysis_role(self) or "after"
            same_source = all(current.get(field) == slot[field] for field in
                              ("origin", "kind", "source_id", "source_binding", "source_role", "path"))
            if not same_source or any(current.get(field) != slot[field] for field in
                                      ("start", "end", "frame_ranges", "time_ranges", "full_video", "model", "guidance")):
                slot["needs_resend"] = list(current.get("needs_resend", ()))
                if same_source and current.get("delivered"):
                    # A new prompt, model or analysis range only changes the draft.
                    for field in ("delivered", "send_agent", "prompt_applied", "applied", "prompt_feedback"):
                        slot[field] = current[field]
                elif (current.get("delivered") and slot.get("source_binding")
                      and current.get("source_binding") == slot["source_binding"]
                      and current["source_id"] != slot["source_id"]):
                    # Re-selecting the replacement from the same Picker is not a send.
                    slot["delivered"] = current["delivered"]
                    _retire_changed_delivery(slot)
                else:
                    slot.update(delivered={}, send_agent=False, prompt_applied=False, applied=slot["send_original"])
                    self._hmb_analysis_receipts.pop((_analysis_role(self), key), None)
                self._slots[key] = slot
            self._active = (channel, shot)
            self._status, self._error = "참고 소스 선택 완료", ""
            self._revision += 1
        self._refresh_sources()
        if publish:
            self._publish()
        if not same_source and (current.get("delivered")
                or (_analysis_role(self) == "after" and (current.get("origin") == "direct" or slot["origin"] == "direct"))):
            owner = self._exact_owner(self._registered_catalogs(), channel, shot)
            invalidate_resolved_analysis_consumer(self)
            _notify_prompt_media_changed(owner, channel, shot, changed_role=_analysis_role(self))

    def _hmb_pick_prompt_reference(self, prompt_owner: Any, *, channel_uuid: str, shot_uuid: str,
            kind: str, source_id: str, guidance: str = "", publish: bool = True) -> bool:
        owner = self._exact_owner(self._registered_catalogs(), channel_uuid, shot_uuid)
        if owner is None or owner is not prompt_owner or kind not in _KINDS:
            return False
        slot = {**_default_slot(), "origin": "prompt", "kind": kind, "full_video": kind == "video",
                "source_id": _text(source_id, 512), "guidance": _text(guidance, 500)}
        source = self._resolve_source(owner, channel_uuid, shot_uuid, slot)
        if not source or not _source_stamp(source):
            return False
        with self._lock:
            current = copy.deepcopy(self._slots.get(_scope(channel_uuid, shot_uuid), {}))
        if current.get("origin") == "prompt" and current.get("source_id") == slot["source_id"] and current.get("kind") == kind:
            explicit_guidance = slot["guidance"]
            slot = current
            if explicit_guidance and explicit_guidance != current["guidance"]:
                slot.update(guidance=explicit_guidance, result={}, stamp=[], categories=[],
                            edited_result="", edited_categories=[], field_overrides={}, prompt_applied=False,
                            applied=slot["send_original"])
        elif kind == "audio" and source.get("time_ranges"):
            slot["time_ranges"] = copy.deepcopy(source["time_ranges"])
        elif kind != "image":
            slot.update(start=_seconds(source.get("start_seconds")), end=_seconds(source.get("end_seconds")))
        slot["source_binding"] = source.get("source_binding", "")
        try:
            self._select_source(channel_uuid, shot_uuid, slot, publish=publish)
        except _AnalysisStateError:
            return False
        return True

    def _verified_delivery(self, prompt_owner: Any, channel_uuid: str, shot_uuid: str, route: str) -> tuple[dict, dict]:
        key = _scope(channel_uuid, shot_uuid)
        with self._lock:
            current = copy.deepcopy(self._slots.get(key, {}))
        original = route == "send_original"
        slot = current if original else _delivered_slot(current, "after")
        if (self._hmb_node_deleted or _analysis_role(self) != "after" or not slot.get("applied")
                or not slot.get(route)):
            return {}, {}
        stamp_key = "original_stamp" if original else "stamp"
        if not slot.get(stamp_key):
            return {}, {}
        owner = self._exact_owner(self._registered_catalogs(), channel_uuid, shot_uuid)
        if owner is None or owner is not prompt_owner:
            return {}, {}
        source = self._resolve_source(owner, channel_uuid, shot_uuid, slot)
        stamp = _source_stamp(source)
        with self._lock:
            if (self._hmb_node_deleted or _analysis_role(self) != "after"
                    or self._slots.get(key) != current or stamp != slot[stamp_key]
                    or source.get("source_id") != slot["source_id"]):
                return {}, {}
        return slot, source

    def _send_preview(self, owner, channel, shot, slot, updated, source, command):
        """Send one reviewed shot. This path never starts inference or a downstream run."""
        from _hmb_reference_analysis import reference_source_digest

        key = _scope(channel, shot)
        role = _analysis_role(self)
        if (role not in _ROLES or command.get("role") != role or not slot["result"]
                or command.get("source_id") != slot["source_id"] or slot.get("analysis_pending")
                or command.get("cache_key") != slot["result"]["cache_key"]
                or source.get("source_id") != slot["source_id"] or _source_stamp(source) != slot["stamp"]):
            raise _AnalysisStateError("현재 샷의 분석 결과와 전송 대상을 다시 확인하세요.")
        if reference_source_digest(source["path"], slot["kind"]) != slot["result"]["source_digest"]:
            raise _AnalysisStateError("분석 원본이 변경되었습니다. 다시 분석한 후 보내세요.")
        # Hashing a large original may outlive the selection that started the click.
        fresh = self._resolve_source(owner, channel, shot, slot)
        self._require_editable_shot(channel, shot)
        if (self._exact_owner(self._registered_catalogs(), channel, shot) is not owner
                or self._role_options()[2] or fresh.get("source_id") != slot["source_id"]
                or _source_stamp(fresh) != slot["stamp"]):
            raise _AnalysisStateError("원본과 분석기의 샷 연결을 다시 확인하세요.")
        with self._lock:
            if (self._hmb_node_deleted or self._active != (channel, shot) or _analysis_role(self) != role
                    or self._slots.get(key) != slot or self._revision != command["revision"]
                    or (self._job and self._job[0] == key)):
                raise _AnalysisStateError("샷이나 분석 결과가 변경되었습니다. 다시 확인하세요.")

        expected = None
        feedback = ""
        if role == "before":
            fields = _prompt_result_fields(updated)
            apply = getattr(owner, "_hmb_apply_analysis_fields", None)
            if not callable(apply) or apply(channel, shot, fields) is not True:
                raise _AnalysisStateError("Prompt에 보내지 못했습니다. 샷 연결과 잠금을 확인하세요.")
            expected, feedback = _prompt_receipt(owner, channel, shot, fields)
            updated["prompt_feedback"] = feedback

        if feedback in ("partial", "review", "unknown"):
            # Preserve the preview and any independently accepted Prompt fields.
            # A failed receipt cannot replace a delivery or lift a source-change guard.
            updated["prompt_applied"] = False
        else:
            updated.update(delivered=_delivery_snapshot(updated, role), prompt_applied=role == "before",
                           send_agent=role == "after", applied=role == "after" or updated["send_original"],
                           needs_resend=[r for r in slot["needs_resend"] if r != role])
        with self._lock:
            if self._hmb_node_deleted or self._slots.get(key) != slot or _analysis_role(self) != role:
                raise _AnalysisStateError("전송 중 샷이 변경되었습니다. 해당 샷을 다시 확인하세요.")
            self._slots[key] = updated
            if expected:
                self._hmb_analysis_receipts[(role, key)] = (
                    self._hmb_analysis_delivery_token(key), expected, weakref.ref(owner))
            elif role == "before" or updated != slot:
                self._hmb_analysis_receipts.pop((role, key), None)
            self._error = ("ANALYSIS_PROMPT_REVIEW_REQUIRED" if feedback in ("partial", "review")
                           else "ANALYSIS_PROMPT_UNCONFIRMED" if feedback == "unknown" else "")
            self._status = _PROMPT_FEEDBACK.get(feedback) or (
                "선택한 샷의 Prompt에 반영했습니다." if role == "before"
                else "선택한 샷의 Agent 입력에 반영했습니다. 다음 실행부터 사용됩니다.")
        if updated != slot:
            _notify_prompt_media_changed(owner, channel, shot, changed_role=role)

    def _hmb_analysis_original_for(self, prompt_owner: Any, *, channel_uuid: str, shot_uuid: str) -> dict:
        slot, source = self._verified_delivery(prompt_owner, channel_uuid, shot_uuid, "send_original")
        if not source:
            return {}
        kind = source["kind"]
        original = {"kind": kind, "path": source["path"], "source_id": source["source_id"],
                    "start": slot["start"], "end": slot["end"]}
        reference = _text(source.get("shot_reference"), 24)
        if kind in ("image", "video") and re.fullmatch(r"@" + kind + r"[1-9][0-9]{0,2}", reference):
            original["shot_reference"] = reference
        return original

    def _hmb_analysis_originals_for(self, prompt_owner: Any, *, channel_uuid: str, shot_uuid: str,
                                    preview: bool = False) -> list[dict]:
        from _hmb_connection_management import relationship_suspended

        if _analysis_role(self) != "after" or relationship_suspended(prompt_owner, self):
            return []
        key = _scope(channel_uuid, shot_uuid)
        with self._lock:
            slot = copy.deepcopy(self._slots.get(key, _default_slot()))
        if slot["results_only"] or self._hmb_node_deleted:
            return []
        owner = prompt_owner if preview else self._exact_owner(self._registered_catalogs(), channel_uuid, shot_uuid)
        if owner is not prompt_owner:
            return []
        originals = _prompt_analysis_originals(owner, channel_uuid, shot_uuid, preview=preview)
        if slot["origin"] == "direct":
            direct = ({"path": slot["path"], "kind": slot["kind"], "source_id": slot["source_id"]}
                      if preview else self._resolve_source(owner, channel_uuid, shot_uuid, slot))
            if direct:
                originals.append({**direct, "start_seconds": slot["start"], "end_seconds": slot["end"]})
        with self._lock:
            current = self._slots.get(key, _default_slot())
            if (self._hmb_node_deleted or _analysis_role(self) != "after" or current["results_only"]
                    or any(current[field] != slot[field] for field in ("origin", "path", "kind", "start", "end"))):
                return []
        return _reference_tokens(originals)

    def _hmb_analysis_context_for(self, prompt_owner: Any, *, channel_uuid: str, shot_uuid: str,
            destination: str) -> dict:
        if destination != "agent":
            return {}
        slot, source = self._verified_delivery(prompt_owner, channel_uuid, shot_uuid, "send_agent")
        if not slot:
            return {}
        result = slot["result"]
        items = _selected_result_items(slot)
        if not items:
            return {}
        context = {"schema": "hmb-reference-analysis-context", "version": 1, "channel_uuid": channel_uuid,
            "shot_uuid": shot_uuid, "source_kind": slot["kind"], "items": items,
            "source_id": source["source_id"], "source_origin": slot["origin"],
            "analysis_status": "completed", "original_requested": not slot["results_only"],
            "cache_key": result["cache_key"], "range": result["range"]}
        # Resolve the current token again, since Picker order can change after
        # analysis. The source ID and freshness check above retain its identity.
        if reference := source.get("shot_reference"):
            context["source_reference"] = reference
        for field in ("frame_ranges", "time_ranges"):
            if field in result:
                context[field] = result[field]
        if edited := _edited_result(slot):
            context.update(items=[], edited_result=edited)
        return context

    async def _prepare_for_run(self, owner, channel, shot, role, check_live):
        """Validate the reviewed snapshot without applying a preview or buying a refresh."""
        from _hmb_reference_analysis import reference_source_digest

        key = _scope(channel, shot)
        with self._lock:
            current = self._slots.get(key) or {}
            if role in current.get("needs_resend", ()):
                target = "Prompt" if role == "before" else "Agent"
                if current["analysis_pending"] or not current["result"]:
                    raise _AnalysisStateError(f"전송한 분석 원본이 변경되었습니다. 다시 분석한 후 {target}에 보내세요.")
                raise _AnalysisStateError(f"변경된 원본의 분석 결과를 확인한 후 이 샷의 {target}에 다시 보내세요.")
            slot = copy.deepcopy(_delivered_slot(current, role))
        if not slot:
            return
        if self._exact_owner(self._registered_catalogs(), channel, shot) is not owner:
            raise _AnalysisStateError("분석기의 샷 연결을 확인하세요.")
        source = self._resolve_source(owner, channel, shot, slot, execution=True)
        if (not source or source["source_id"] != slot["source_id"] or _source_stamp(source) != slot["stamp"]
                or await asyncio.to_thread(reference_source_digest, source["path"], slot["kind"])
                != slot["result"]["source_digest"]):
            raise _AnalysisStateError("전송한 분석 원본이 변경되었습니다. 다시 분석한 후 보내세요.")
        if check_live is not None:
            check_live()
        if (self._hmb_node_deleted or _analysis_role(self) != role or _source_stamp(source) != slot["stamp"]
                or self._exact_owner(self._registered_catalogs(), channel, shot) is not owner
                or self._hmb_analysis_delivery_token(key) != analysis_payload_sha256(slot)):
            raise _AnalysisStateError("분석기의 샷 연결이나 전송 결과가 변경되었습니다.")

    def _start_analysis(self, owner: Any, channel: str, shot: str, slot: dict, source: dict,
                        command: dict) -> Future | None:
        if command.get("confirmed_paid") is not True:
            raise _AnalysisStateError("유료 분석 실행을 확인하세요.")
        stamp = _source_stamp(source)
        if not stamp:
            raise _AnalysisStateError("참고 소스를 읽을 수 없습니다.")
        model = slot["model"]
        model_config = None
        model_digest = ""
        if not model:
            from _hmb_reference_analysis import analysis_model_settings_digest

            model_config = _shot_agent_module().get_same_shot_analysis_model(
                owner, channel_uuid=channel, shot_uuid=shot, kind=slot["kind"])
            model = model_config.model
            model_digest = analysis_model_settings_digest(model_config)
        cached = slot["result"]
        reanalyze = command.get("reanalyze") is True
        key = _scope(channel, shot)
        source_revised = source["source_id"] != slot["source_id"]
        with self._lock:
            if self._slots.get(key) != slot:
                raise _AnalysisStateError("샷이나 소스가 변경되었습니다. 분석 상태를 다시 확인하세요.")
            if (cached and not reanalyze and not source_revised and slot["stamp"] == stamp
                    and cached["model"] == model and cached.get("model_settings_sha256", "") == model_digest):
                if source.get("source_binding") and not slot.get("source_binding"):
                    self._slots[key]["source_binding"] = source["source_binding"]
                self._status = "저장된 분석 결과 재사용 · 확인 후 보내세요."
                return
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        from _hmb_reference_analysis import analyze_reference

        loop = GriptapeNodes.EventManager().event_loop
        if loop is None or loop.is_closed() or not loop.is_running():
            raise _AnalysisStateError("엔진이 시작된 뒤 분석을 실행하세요.")
        token = threading.Event()
        completion = Future()
        with self._lock:
            if self._slots.get(key) != slot:
                raise _AnalysisStateError("샷이나 소스가 변경되었습니다. 분석 상태를 다시 확인하세요.")
            if self._job is not None:
                raise _AnalysisStateError("실행 중인 분석이 완료된 뒤 다시 시도하세요.")
            self._job = key, token
            self._job_completion = completion
            self._status, self._error = "참고 소스 분석 중…", ""

        async def run() -> None:
            failure = "분석이 취소되었거나 소스가 변경되었습니다."
            try:
                if source_revised and source.get("time_ranges") and not slot["time_ranges"]:
                    range_arguments = {"time_ranges": copy.deepcopy(source["time_ranges"])}
                elif slot["full_video"] or (source_revised and slot["kind"] == "audio" and not slot["time_ranges"]):
                    range_arguments = {"start": _seconds(source.get("start_seconds")),
                                       "end": _seconds(source.get("end_seconds"))}
                elif slot["frame_ranges"]:
                    range_arguments = {"frame_ranges": slot["frame_ranges"]}
                elif slot["time_ranges"]:
                    if source_revised and any(
                        (source.get("start_seconds") is not None and row["start"] < source["start_seconds"])
                        or (source.get("end_seconds") is not None and row["end"] > source["end_seconds"])
                        for row in slot["time_ranges"]
                    ):
                        raise _AnalysisStateError("선택한 오디오 분석 구간이 변경된 소스 범위를 벗어났습니다.")
                    range_arguments = {"time_ranges": slot["time_ranges"]}
                else:
                    range_arguments = {"start": slot["start"], "end": slot["end"]}
                _check_prompt_audio_intervals(source, range_arguments)
                source_path = source["path"]
                if slot["kind"] == "image":
                    from HMBImageAssetLibrary import require_registered_shared_image

                    try:
                        source_path = str(await asyncio.to_thread(require_registered_shared_image, source_path))
                    except ValueError as exc:
                        raise AnalysisError("ANALYSIS_SOURCE_MISSING", str(exc)) from exc
                result = await asyncio.to_thread(analyze_reference, self, source=source_path,
                    kind=slot["kind"], **range_arguments,
                    model=model, model_config=model_config, guidance=slot["guidance"], is_live=lambda: not token.is_set(),
                    analysis_context={"channel_uuid": channel, "shot_uuid": shot}, force_refresh=reanalyze)
                result = _result(result, slot["kind"])
                if not result:
                    raise _AnalysisStateError("검토할 수 있는 분석 결과를 받지 못했습니다.")
                if reanalyze:
                    result["manual_run_id"] = secrets.token_hex(16)
                current_owner = self._exact_owner(self._registered_catalogs(), channel, shot)
                fresh = self._resolve_source(owner, channel, shot, slot) if current_owner is owner else {}
                if not fresh or _source_stamp(fresh) != stamp or fresh["source_id"] != source["source_id"]:
                    raise _AnalysisStateError("분석 중 참고 소스가 바뀌었습니다.")
                committed = False
                with self._lock:
                    if not token.is_set() and self._slots.get(key) == slot:
                        previous_edit = ({name: slot[name] for name in ("categories", "edited_result", "edited_categories", "field_overrides")}
                                         if not reanalyze and slot["result"].get("cache_key") == result["cache_key"]
                                         else {"categories": [], "edited_result": "", "edited_categories": [], "field_overrides": {}})
                        self._slots[key] = {**slot, "result": result, "stamp": stamp,
                            "source_id": source["source_id"], "source_binding": source.get("source_binding", ""),
                            **previous_edit, "analysis_pending": False, "prompt_feedback": ""}
                        _retire_changed_delivery(self._slots[key])
                        retired = bool(slot["delivered"] and not self._slots[key]["delivered"])
                        if reanalyze or slot.get("analysis_pending"):
                            self._slots[key]["categories"] = [key for key in slot["categories"]
                                                              if key in result["observations"]]
                        if source_revised and slot["kind"] == "audio" and not slot["time_ranges"]:
                            self._slots[key].update(range_arguments)
                        committed = True
                        self._status = ("저장된 분석 결과 재사용" if result["cache_hit"] else "분석 완료") + " · 확인 후 보내세요."
                if committed and not token.is_set():
                    failure = ""
                    if retired:
                        invalidate_resolved_analysis_consumer(self)
                        _notify_prompt_media_changed(owner, channel, shot, changed_role=slot["delivered"]["role"])
            except (AnalysisError, _AnalysisStateError) as exc:
                failure = str(exc)
                with self._lock:
                    if not token.is_set():
                        self._error, self._status = getattr(exc, "code", "ANALYSIS_SOURCE_CHANGED"), str(exc)
            except Exception:
                _LOG.exception("Reference analysis failed")
                failure = "참고 소스 분석을 완료하지 못했습니다."
                with self._lock:
                    if not token.is_set():
                        self._error, self._status = "ANALYSIS_FAILED", "참고 소스 분석을 완료하지 못했습니다."
            finally:
                with self._lock:
                    if self._job == (key, token):
                        self._job = None
                        self._revision += 1
                        if token.is_set():
                            self._status = "분석 취소"
                completion.set_result(failure)
                self._publish()

        coroutine = run()
        try:
            asyncio.run_coroutine_threadsafe(coroutine, loop)
        except RuntimeError:
            coroutine.close()
            with self._lock:
                self._job = None
            completion.set_result("엔진에 분석 요청을 전달할 수 없습니다.")
            raise _AnalysisStateError("엔진에 분석 요청을 전달할 수 없습니다.") from None
        return completion

    def _run_command(self, command: dict) -> None:
        action = command.get("action")
        if action == "refresh":
            self._hmb_post_registration_shot_discovery()
            return
        if action == "set_role":
            if any(lock["channel_uuid"] == self._catalog.get("channel_uuid") for lock in shot_edit_locks(self)):
                raise _AnalysisStateError("렌더 중인 샷이 있어 분석기의 연결 위치를 변경할 수 없습니다.")
            self._set_role(command)
            return
        channel, shot = _text(command.get("channel_uuid"), 128), _text(command.get("shot_uuid"), 128)
        key = _scope(channel, shot)
        owner = self._exact_owner(self._registered_catalogs(), channel, shot)
        if owner is None:
            catalog = self._image_catalog() if action == "select_shot" else {}
            if channel != catalog.get("channel_uuid") or not any(row["shot_uuid"] == shot for row in catalog.get("shots", [])):
                raise _AnalysisStateError("현재 샷의 Prompt 리모트 연결을 확인하세요.")
        if action not in ("select_shot", "cancel"):
            self._require_editable_shot(channel, shot)
        with self._lock:
            if action == "select_shot":
                self._active = (channel, shot)
            elif self._active != (channel, shot):
                raise _AnalysisStateError("선택된 샷을 다시 확인하세요.")
            elif action == "cancel":
                if self._job is not None and self._job[0] == key:
                    self._job[1].set()
                return
            elif self._job is not None and self._job[0] == key:
                raise _AnalysisStateError("이 샷의 분석이 진행 중입니다.")
            elif type(command.get("revision")) is not int or command["revision"] != self._revision:
                raise _AnalysisStateError("샷이나 소스가 변경되었습니다. 분석 상태를 다시 확인하세요.")
            slot = copy.deepcopy(self._slots.get(key, _default_slot()))
        if action == "select_shot":
            self._refresh_sources(page_only=True)
            return
        if action == "select_source":
            if not self._hmb_pick_prompt_reference(owner, channel_uuid=channel, shot_uuid=shot,
                    kind=command.get("kind"), source_id=command.get("source_id"), publish=False):
                raise _AnalysisStateError("현재 샷의 참고 소스를 선택하세요.")
            return
        if action == "clear":
            with self._lock:
                if slot["results_only"]:
                    self._slots[key] = {**_default_slot(), "results_only": True}
                else:
                    self._slots.pop(key, None)
            self._refresh_sources()
            self._status = "참고 소스 선택 해제"
            if slot["delivered"] or slot["needs_resend"] or (_analysis_role(self) == "after" and slot["origin"] == "direct"):
                _notify_prompt_media_changed(owner, channel, shot, changed_role=_analysis_role(self))
            return
        route_only = (action == "delivery" and "results_only" in command and "result_text" not in command
                      and command.get("categories", slot["categories"]) == slot["categories"])
        source = self._resolve_source(owner, channel, shot, slot) if action != "unapply" and not route_only else {}
        if not source and action != "unapply" and not (action == "delivery" and "results_only" in command):
            raise _AnalysisStateError("현재 샷의 참고 소스를 선택하세요.")
        if _analysis_role(self) == "before" and action in ("delivery", "set_field", "send"):
            if not slot["result"] or _source_stamp(source) != slot["stamp"]:
                raise _AnalysisStateError("현재 샷의 참고 소스를 분석한 뒤 결과를 수정하세요.")
            updated = {**slot, "categories": _selected_categories(slot, command)}
            if action == "set_field" or "field" in command or "text" in command:
                field, value = command.get("field"), command.get("text")
                limit = _FIELD_LIMITS.get(field) if isinstance(field, str) else None
                if limit is None or not isinstance(value, str) or len(value) > limit:
                    raise _AnalysisStateError("수정할 Prompt 항목과 입력 길이를 확인하세요.")
                updated["field_overrides"] = {**slot["field_overrides"], field: value}
            if action == "send":
                self._send_preview(owner, channel, shot, slot, updated, source, command)
                return
            with self._lock:
                if self._slots.get(key) != slot or _analysis_role(self) != "before":
                    raise _AnalysisStateError("샷이나 소스가 변경되었습니다. 분석 상태를 다시 확인하세요.")
                self._slots[key] = updated
                self._status = "미리보기 저장 · 확인 후 보내세요."
            return
        if action in ("configure", "analyze"):
            if action == "analyze" and command.get("confirmed_paid") is not True:
                raise _AnalysisStateError("유료 분석 실행을 확인하세요.")
            source_start, source_end = _seconds(source.get("start_seconds")), _seconds(source.get("end_seconds"))
            range_fields = [field for field in ("frame_ranges", "time_ranges") if field in command]
            if "full_video" in command:
                from _hmb_reference_analysis import normalize_analysis_ranges

                full_video = command["full_video"]
                if (slot["kind"] != "video" or type(full_video) is not bool or "time_ranges" in command
                        or "start" in command or "end" in command):
                    raise _AnalysisStateError("영상에 맞는 분석 구간을 선택하세요.")
                selection = {"full_video": full_video}
                ranges = slot["frame_ranges"]
                if "frame_ranges" in command:
                    supplied = command["frame_ranges"]
                    ranges = [] if isinstance(supplied, list) and not supplied else normalize_analysis_ranges(supplied, kind="video")
                    selection["frame_ranges"] = ranges
                    if not ranges:
                        selection.update(start=None, end=None)
                if not full_video and not ranges:
                    raise _AnalysisStateError("분석할 영상 프레임 구간을 선택하세요.")
            elif range_fields:
                from _hmb_reference_analysis import normalize_analysis_ranges

                expected = {"video": "frame_ranges", "audio": "time_ranges"}.get(slot["kind"])
                if range_fields != [expected]:
                    raise _AnalysisStateError("미디어에 맞는 분석 구간을 선택하세요.")
                ranges = normalize_analysis_ranges(command[expected], kind=slot["kind"])
                if expected == "time_ranges" and any(
                    (source_start is not None and row["start"] < source_start)
                    or (source_end is not None and row["end"] > source_end) for row in ranges
                ):
                    raise _AnalysisStateError("Prompt에 지정된 소스 구간 안에서 분석 시간을 선택하세요.")
                selection = {expected: ranges}
                if slot["kind"] == "video":
                    selection["full_video"] = False
            else:
                start, end = _seconds(command.get("start")), _seconds(command.get("end"))
                if any(command.get(part) is not None and value is None for part, value in (("start", start), ("end", end))):
                    raise _AnalysisStateError("분석 구간을 초 단위로 입력하세요.")
                if end is not None and (start or 0) >= end:
                    raise _AnalysisStateError("끝 시간이 시작 시간보다 뒤에 있어야 합니다.")
                if slot["kind"] == "image" and (start is not None or end is not None):
                    raise _AnalysisStateError("이미지에는 분석 구간을 입력할 수 없습니다.")
                if slot["kind"] != "image" and (
                    (source_start is not None and (start or 0) < source_start)
                    or (source_end is not None and (end is None or end > source_end))
                ):
                    raise _AnalysisStateError("Prompt에 지정된 소스 구간 안에서 분석 시간을 선택하세요.")
                selection = {"start": start, "end": end, "frame_ranges": [], "time_ranges": []}
                if slot["kind"] == "video":
                    selection["full_video"] = start is None and end is None
            _check_prompt_audio_intervals(source, selection)
            model = _text(command.get("model", slot["model"]), 128)
            if model and model not in analysis_model_choices(slot["kind"]):
                raise _AnalysisStateError("이 미디어에서 사용할 수 있는 모델을 선택하세요.")
            updated = {**slot, **selection, "model": model,
                       "guidance": _text(command.get("guidance"), 500)}
            if updated != slot:
                updated.update(result={}, stamp=[], categories=[], edited_result="", edited_categories=[],
                               field_overrides={}, prompt_applied=False, applied=slot["send_original"])
                self._select_source(channel, shot, updated, publish=False)
            if action == "analyze":
                self._start_analysis(owner, channel, shot, updated, source, command)
            return
        if action in ("delivery", "apply", "unapply", "send"):
            if _analysis_role(self) != "after":
                raise _AnalysisStateError("분석기의 전송 대상을 확인하세요.")
            results_only = command.get("results_only", slot["results_only"])
            if type(results_only) is not bool:
                raise _AnalysisStateError("원본 전달 설정을 다시 확인하세요.")
            original = action == "apply" and command.get("send_original") is True
            observations = slot["result"].get("observations", {})
            selected = _selected_categories(slot, command)
            editing = "result_text" in command
            stamp = _source_stamp(source) if not route_only and (observations or original) else []
            if (original and not stamp) or (not route_only and observations and stamp != slot["stamp"] and (action=="send" or editing)):
                raise _AnalysisStateError("현재 샷의 참고 소스를 확인하세요.")
            updated = {**slot, "categories": selected, "results_only": results_only}
            if action in ("apply", "unapply"):
                updated.update(send_original=original, original_stamp=stamp if original else [])
                if action == "unapply" or command.get("send_agent") is False:
                    updated.update(delivered={}, send_agent=False, prompt_applied=False,
                                   needs_resend=[r for r in slot["needs_resend"] if r != "after"])
                updated["applied"] = original or updated["send_agent"]
            if editing:
                edited = command["result_text"]
                if not observations or not isinstance(edited, str) or len(edited) > ANALYSIS_RESULT_TEXT_LIMIT:
                    raise _AnalysisStateError("현재 분석 결과를 26,000자 이내로 입력하세요.")
                edit_scope = command.get("result_text_categories", selected)
                if (not isinstance(edit_scope, list)
                        or any(not isinstance(key, str) or key not in observations for key in edit_scope)):
                    raise _AnalysisStateError("수정할 결과의 분석 항목을 다시 확인하세요.")
                updated.update(edited_result=edited.strip(),
                               edited_categories=[key for key in observations if key in edit_scope])
            if action == "send":
                self._send_preview(owner, channel, shot, slot, updated, source, command)
                return
            with self._lock:
                if self._slots.get(key, _default_slot()) != slot:
                    raise _AnalysisStateError("샷이나 소스가 변경되었습니다. 분석 상태를 다시 확인하세요.")
                if key not in self._slots and len(self._slots) >= 32:
                    raise _AnalysisStateError("분석 작업의 샷 저장 공간이 가득 찼습니다.")
                self._slots[key] = updated
                self._status = "이 샷의 원본 전달 설정 저장" if route_only else "미리보기 저장 · 확인 후 보내세요."
            if any(updated[k] != slot[k] for k in ("delivered", "needs_resend", "results_only", "send_original", "original_stamp")):
                _notify_prompt_media_changed(owner, channel, shot, changed_role=_analysis_role(self))
            return
        raise _AnalysisStateError("분석 명령을 확인하세요.")

    def after_value_set(self, parameter: Any, value: Any) -> Any:
        result = getattr(super(), "after_value_set", lambda *_: None)(parameter, value)
        if self._syncing or self._hmb_node_deleted:
            return result
        name = getattr(parameter, "name", parameter)
        if name == FILE and isinstance(value, str) and value:
            try:
                path, kind = _local_file(value)
                self._refresh_sources()
                with self._lock:
                    channel, shot = self._active
                    if not self._catalog or not _scope(channel, shot):
                        raise _AnalysisStateError("Prompt 샷을 먼저 선택한 다음 직접 분석할 파일을 고르세요.")
                slot = {**_default_slot(), "origin": "direct", "kind": kind, "source_id": "direct",
                        "full_video": kind == "video",
                        "path": str(path)}
                self._select_source(channel, shot, slot)
            except _AnalysisStateError as exc:
                with self._lock:
                    self._error, self._status = "ANALYSIS_FILE_INVALID", str(exc)
            finally:
                _set_parameter_silently(self, FILE, "")
                publish = getattr(self, "publish_update_to_parameter", None)
                if callable(publish):
                    publish(FILE, "")
                self._publish()
            return result
        if name != UI or not isinstance(value, dict):
            return result
        command = value.get(_COMMAND)
        if isinstance(command, dict) and (request := _text(command.get("id"), 128)):
            with self._lock:
                if request in self._recent:
                    return result
                self._recent = [*self._recent[-31:], request]
                self._ack = request
                self._error = ""
                self._status = ""
            try:
                self._run_command(command)
            except AnalysisError as exc:
                with self._lock:
                    self._error, self._status = exc.code, str(exc)
            except _AnalysisStateError as exc:
                with self._lock:
                    self._error, self._status = "ANALYSIS_REQUEST_INVALID", str(exc)
            except Exception:
                _LOG.exception("Reference analysis control failed")
                with self._lock:
                    self._error, self._status = "ANALYSIS_REQUEST_FAILED", "분석 요청을 처리하지 못했습니다."
            with self._lock:
                self._revision += 1
        self._publish()
        return result

    def process(self) -> None:
        self._refresh_sources()
        self._publish()
