"""Assemble Seedance Broker requests from HMB's already prepared inputs.

The caller negotiates the project, account, capabilities and permitted transports.
This module never resolves a local path, registers assets or submits a job.
"""
from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
import re
from urllib.parse import urlsplit


STOCK_REQUEST_FIELD = "seedance_stock_request"
_WIRE_MODEL = "dreamina-seedance-2-5-260628"
_WIRE_MODEL_26 = "dreamina-seedance-2-6-261215"
WIRE_MODELS = {
    "doubao-seedance-2-5-260628": _WIRE_MODEL,
    "doubao-seedance-2-6-261215": _WIRE_MODEL_26,
}


class SeedanceTask(StrEnum):
    """String values also used by the detached BytePlus node's task selector."""

    TEXT_TO_VIDEO = "Text to Video"
    FIRST_LAST_FRAME = "First/Last Frame"
    REFERENCE_TO_VIDEO = "Reference to Video"
    VIDEO_EDITING = "Video Editing"
    VIDEO_EXTENSION = "Video Extension"


_INPUT_TASKS = {
    "Text Only": SeedanceTask.TEXT_TO_VIDEO,
    **{task.value: task for task in SeedanceTask},
}
_REFERENCE_MODES = {
    SeedanceTask.REFERENCE_TO_VIDEO: "reference",
    SeedanceTask.VIDEO_EDITING: "edit",
    SeedanceTask.VIDEO_EXTENSION: "extend",
}
_VIDEO_INTENT = {
    SeedanceTask.VIDEO_EDITING: ("edit", "add", "delete", "remove", "modify", "replace", "change"),
    SeedanceTask.VIDEO_EXTENSION: ("extend", "continue"),
}
_RATIOS = ("adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16")
_OUTER_FIELDS = (
    "project_id", "project_name", "project_selection_schema", "client_request_id",
    "hmb_generation_mode", "hmb_shot", "draft_job_id",
)
_PRIVATE_OUTER_FIELDS = (
    "provider", "model", "type", "my_box_selection", "my_box_title", "client_request_id",
    "hmb_generation_mode", "hmb_generation_task", "draft_job_id",
)
_REFERENCE_SLOTS = (
    ("first_frame", "image", "first_frame", 1),
    ("last_frame", "image", "last_frame", 1),
    ("image_urls", "image", "reference_image", 30),
    ("video_urls", "video", "reference_video", 10),
    ("audio_urls", "audio", "reference_audio", 10),
)
_BROKER_DRAFT_ID = re.compile(r"job-[a-f0-9]{32}")
_PRIVATE_DRAFT_ID = re.compile(r"job-mybox-[a-f0-9]{32}")
_ARK_DRAFT_ID = re.compile(r"cgt-[0-9]{14}-[a-z0-9]{1,32}")
_CLOUD_PROOF = re.compile(r"hmb-v1=([a-f0-9]{64}):([1-9][0-9]{0,9})")
_CLOUD_HOST = re.compile(r"[a-z0-9]{3,24}\.blob\.core\.windows\.net")
_LEGACY_STOCK_FIELDS = {
    "quality": "resolution",
    "resolution": "resolution",
    "aspect_ratio": "ratio",
    "duration_seconds": "duration",
    "draft": "draft",
    "generate_audio": "generate_audio",
    "watermark": "watermark",
    "output_format": "output_format",
    "return_last_frame": "return_last_frame",
    "omni_reference_task_type": "omni_reference_task_type",
}


def _generation_settings(flat: Mapping[str, object], task: SeedanceTask, prompt: str) -> dict[str, object]:
    """Normal and Draft share a wire format. Missing flags differ from explicit False."""
    frames = flat.get("first_frame") or flat.get("last_frame")
    references = flat.get("image_urls") or flat.get("video_urls") or flat.get("audio_urls")
    if frames and task != SeedanceTask.FIRST_LAST_FRAME:
        raise ValueError("Frame inputs require the First/Last Frame task.")
    if references and task not in _REFERENCE_MODES:
        raise ValueError("Choose a reference task or remove the reference lists.")
    if task == SeedanceTask.REFERENCE_TO_VIDEO and not references:
        raise ValueError("Reference to Video requires at least one image, video or audio reference.")
    if task in _VIDEO_INTENT:
        if not flat.get("video_urls"):
            raise ValueError(f"{task} requires a reference video.")
        words = _VIDEO_INTENT[task]
        text = prompt.lower()
        if not any(word in text for word in words):
            raise ValueError(f"{task} requires a prompt containing one of: {', '.join(words)}.")

    settings: dict[str, object] = {"model": WIRE_MODELS.get(flat["model"], flat["model"])}
    if flat.get("draft"):
        settings.update(draft=True, resolution="480p")
    else:
        resolution = flat.get("resolution") or "720p"
        if resolution not in ("480p", "720p", "1080p", "4k"):
            raise ValueError("Seedance 2.5 requires 480p, 720p, 1080p or 4k.")
        settings["resolution"] = resolution
    ratio = flat.get("aspect_ratio") or "adaptive"
    if task in (SeedanceTask.TEXT_TO_VIDEO, SeedanceTask.REFERENCE_TO_VIDEO):
        if ratio not in _RATIOS:
            raise ValueError("Unsupported Seedance aspect ratio.")
    elif ratio != "adaptive":
        raise ValueError(f"{task} requires adaptive aspect ratio.")
    settings["ratio"] = ratio
    duration = flat.get("duration_seconds")
    if duration is not None:
        if duration != -1 and (task == SeedanceTask.VIDEO_EDITING or duration not in range(4, 31)):
            raise ValueError("Use -1 for video edits, or -1 or 4–30 seconds for other tasks.")
        settings["duration"] = int(duration)
    if flat.get("generate_audio") is not None:
        settings["generate_audio"] = bool(flat["generate_audio"])
    settings["output_format"] = "mov" if settings["model"] == _WIRE_MODEL_26 else flat.get("output_format") or "mp4"
    for flag in ("watermark", "return_last_frame"):
        if flat.get(flag) is not None:
            settings[flag] = bool(flat[flag])
    if task in _REFERENCE_MODES:
        settings["omni_reference_task_type"] = _REFERENCE_MODES[task]
    return settings


def _read_prepared_reference(value: object, cloud_host: str, kind: str, allow_mixed: bool, *, allow_tos: bool = True) -> tuple[str, tuple[str, int] | None]:
    if not isinstance(value, str):
        raise ValueError("A Stock request requires a prepared Cloud reference URL.")
    url, separator, evidence = value.partition("#")
    proof = _CLOUD_PROOF.fullmatch(evidence) if separator else None
    parts = urlsplit(url)
    # Video and audio previously passed through direct-URL conversion. Reject
    # inputs that would be rewritten instead of attaching a proof to changed bytes.
    if kind != "image" and (url.rstrip() != url or not url.startswith(("https://", "asset://", "data:audio/"))):
        raise ValueError("An audio or video reference must be an unchanged prepared URL.")
    if allow_mixed and not separator:
        from _hmb_seedance_managed import is_provider_asset_url, is_public_reference_url

        if is_provider_asset_url(value) or (
            is_public_reference_url(value) and parts.hostname != cloud_host
        ):
            return value, None
        if kind == "audio" and value.startswith(("data:audio/wav;base64,", "data:audio/mp3;base64,")):
            return value, None
    tos_reference = allow_tos and re.fullmatch(
        r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]\.tos(?:-[a-z0-9]+)+\.volces\.com", parts.netloc,
    ) and re.fullmatch(r"/griptape-references/[0-9a-f]{32}\.[a-z0-9]{1,12}", parts.path)
    if (proof is None or parts.scheme != "https" or (parts.netloc != cloud_host and not tos_reference)
            or not parts.path.startswith("/") or not parts.query
            or any(ord(char) < 33 or ord(char) > 126 for char in url)):
        raise ValueError("A Stock reference requires an allowed signed Cloud URL and source proof.")
    return url, (proof[1], int(proof[2]))


async def build_stock_request(
    flat: Mapping[str, object],
    *,
    cloud_host: str,
    provider_draft_id: str = "",
    private: bool = False,
    allow_mixed: bool = False,
) -> dict[str, object]:
    """Serialize the Broker's stock contract without a Standard node or SDK session.

    The host is a trusted local Broker-profile value. Final uses the authorized
    provider Draft ID from the existing Broker receipt.
    """
    if not _CLOUD_HOST.fullmatch(cloud_host):
        raise ValueError("The selected Broker must advertise the exact Cloud reference host.")
    if flat.get("execution_expires_after") not in (None, 172800):
        raise ValueError("The stock Seedance request cannot carry a custom execution expiry.")

    if private:
        from _hmb_my_box import normalize_selection

        if any(key in flat for key in ("project_id", "project_name", "project_selection_schema", "hmb_shot")):
            raise ValueError("A My Box request cannot carry production project fields.")
        normalize_selection(flat.get("my_box_selection"))
        if flat.get("hmb_generation_mode") != "only":
            raise ValueError("A My Box Stock request requires a private Only selection.")
    elif any(key in flat for key in ("my_box_selection", "my_box_title")):
        raise ValueError("A project Stock request cannot carry My Box fields.")
    model = flat.get("model")
    if not isinstance(model, str) or (model not in WIRE_MODELS and model not in WIRE_MODELS.values()):
        raise ValueError("Unsupported Stock Seedance model.")
    if WIRE_MODELS.get(model, model) != _WIRE_MODEL and (
        "draft" in flat or "draft_job_id" in flat or provider_draft_id
        or flat.get("resolution", "720p") not in ("720p", "1080p", "4k")
    ):
        raise ValueError("Seedance 2.6 supports normal 720p, 1080p or 4k generation only.")
    fields = _PRIVATE_OUTER_FIELDS if private else _OUTER_FIELDS
    envelope = {key: flat[key] for key in fields if key in flat}
    local_draft_id = flat.get("draft_job_id")
    if local_draft_id is not None:
        parent_pattern = _PRIVATE_DRAFT_ID if private else _BROKER_DRAFT_ID
        if (not isinstance(local_draft_id, str) or not parent_pattern.fullmatch(local_draft_id)
                or not isinstance(provider_draft_id, str) or not _ARK_DRAFT_ID.fullmatch(provider_draft_id)
                or any(flat.get(field) for field, *_ in _REFERENCE_SLOTS)):
            raise ValueError("A Stock Final requires a proven Broker Draft and its provider Draft ID.")
        resolution = flat.get("resolution") or "1080p"
        if resolution not in ("1080p", "4k"):
            raise ValueError("A Stock Final requires 1080p or 4k.")
        # A Final references the existing Draft exclusively, even if the editor
        # still holds the original prompt, ratio, duration or audio settings.
        payload = {
            "model": _WIRE_MODEL, "resolution": resolution,
            "content": [{"type": "draft_task", "draft_task": {"id": provider_draft_id}}],
            "output_format": flat.get("output_format") or "mp4",
            "watermark": bool(flat.get("watermark")), "return_last_frame": bool(flat.get("return_last_frame")),
        }
        envelope[STOCK_REQUEST_FIELD] = {"payload": payload, "cloud_proofs": []}
        return envelope

    if provider_draft_id or type(flat.get("draft", False)) is not bool:
        raise ValueError("A Stock Normal or Draft cannot carry a prior provider task ID.")
    task = _INPUT_TASKS.get(str(flat.get("task") or flat.get("hmb_generation_task") or ""))
    if task is None:
        raise ValueError("Choose a supported Seedance task for the Stock request.")
    prompt = flat.get("prompt") or ""
    if not isinstance(prompt, str):
        raise ValueError("The Stock prompt must be text.")
    payload = _generation_settings(flat, task, prompt)
    content = [{"type": "text", "text": prompt.strip()}]
    proofs = []
    # The text always owns index zero. Preserve duplicates, slot order, and
    # the positions of proof-free references in a mixed request.
    for field, kind, role, limit in _REFERENCE_SLOTS:
        refs = flat.get(field, [])
        if not isinstance(refs, (list, tuple)) or len(refs) > limit:
            raise ValueError(f"Stock input {field} requires a list of up to {limit} items.")
        media_key = kind + "_url"
        for reference in refs:
            url, evidence = _read_prepared_reference(
                reference, cloud_host, kind, allow_mixed and not private, allow_tos=not private,
            )
            if evidence is not None:
                digest, size = evidence
                proofs.append({"content_index": len(content), "bytes": size, "sha256": digest})
            content.append({"type": media_key, media_key: {"url": url}, "role": role})
    payload["content"] = content
    if not private and task == SeedanceTask.FIRST_LAST_FRAME and len(content) == 1 and prompt.strip():
        # With no frames, the wire body is identical to Text to Video.
        envelope["hmb_generation_task"] = task.value
    envelope[STOCK_REQUEST_FIELD] = {"payload": payload, "cloud_proofs": proofs}
    return envelope


def legacy_project_request(flat: Mapping[str, object], envelope: Mapping[str, object]) -> dict[str, object]:
    """Project the Stock body onto the fields supported by an older Broker."""
    native = envelope[STOCK_REQUEST_FIELD]["payload"]
    result = dict(flat)
    for field, stock_field in _LEGACY_STOCK_FIELDS.items():
        if field in result and stock_field in native:
            result[field] = native[stock_field]
    # HMB proof URLs remain attached to their original slots. Stock payload
    # construction already verified the exact role, order and underlying URLs.
    result["prompt"] = native["content"][0]["text"]
    return result
