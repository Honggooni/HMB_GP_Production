"""Build a versioned Broker envelope by calling the installed stock Seedance builder.

The caller negotiates which reference forms the Broker accepts. Cloud
upload evidence is kept separately from the provider URL.
"""
from __future__ import annotations

from collections.abc import Mapping
import re
from urllib.parse import urlsplit

from griptape_nodes_library.video.seedance_2_5_video_generation import (
    GenerationMode,
    Seedance25VideoGeneration,
    SeedanceTask,
)

STOCK_REQUEST_FIELD = "seedance_stock_request"
_INPUT_TASKS = {
    "Text Only": SeedanceTask.TEXT_TO_VIDEO,
    "Text to Video": SeedanceTask.TEXT_TO_VIDEO,
    "First/Last Frame": SeedanceTask.FIRST_LAST_FRAME,
    "Reference to Video": SeedanceTask.REFERENCE_TO_VIDEO,
    "Video Editing": SeedanceTask.VIDEO_EDITING,
    "Video Extension": SeedanceTask.VIDEO_EXTENSION,
}
_OUTER_FIELDS = (
    "project_id", "project_name", "project_selection_schema", "client_request_id",
    "hmb_generation_mode", "hmb_shot", "draft_job_id",
)
_PRIVATE_OUTER_FIELDS = (
    "provider", "model", "type", "my_box_selection", "my_box_title", "client_request_id",
    "hmb_generation_mode", "hmb_generation_task", "draft_job_id",
)
_REFERENCE_SLOTS = (
    ("first_frame", "image", "first_frame"),
    ("last_frame", "image", "last_frame"),
    ("image_urls", "image", "reference_image"),
    ("video_urls", "video", "reference_video"),
    ("audio_urls", "audio", "reference_audio"),
)
_BROKER_DRAFT_ID = re.compile(r"job-[a-f0-9]{32}")
_PRIVATE_DRAFT_ID = re.compile(r"job-mybox-[a-f0-9]{32}")
_ARK_DRAFT_ID = re.compile(r"cgt-[0-9]{14}-[a-z0-9]{1,32}")
_CLOUD_PROOF = re.compile(r"hmb-v1=([a-f0-9]{64}):([1-9][0-9]{0,9})")
_CLOUD_HOST = re.compile(r"[a-z0-9]{3,24}\.blob\.core\.windows\.net")
_PROVIDER_ASSET = re.compile(r"asset://[A-Za-z0-9][A-Za-z0-9._-]*")
_PUBLIC_DNS_HOST = re.compile(
    r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?\Z"
)
_NON_PUBLIC_DNS_SUFFIXES = frozenset({
    "alt", "arpa", "corp", "example", "home", "internal", "intranet", "invalid",
    "lan", "local", "localhost", "onion", "test",
})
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


class PreparedStockSeedance(Seedance25VideoGeneration):
    """Use stock request validation and media assembly without adding a graph node."""

    def __init__(self, values: Mapping[str, object]) -> None:
        self._prepared_values = values
        self._api_key_provider = None

    @property
    def name(self) -> str:
        return "HMB Seedance Stock Request"

    def get_parameter_value(self, name: str, *args, **kwargs):
        return self._prepared_values.get(name)

    def _log(self, message: str) -> None:
        # The SDK may include the source URL in its diagnostic text.
        pass

    def _private_assets_active(self) -> bool:
        # Company-Ark asset identifiers are already registered on that account.
        return False

    async def _prepare_frame_url_async(self, frame_input, *, frame_label):
        return getattr(frame_input, "value", frame_input)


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


def _read_prepared_reference(value: object, cloud_host: str, kind: str, allow_mixed: bool, *, allow_tos: bool = True) -> tuple[str, tuple[str, int] | None]:
    if not isinstance(value, str):
        raise ValueError("A Stock request requires a prepared Cloud reference URL.")
    url, separator, evidence = value.partition("#")
    proof = _CLOUD_PROOF.fullmatch(evidence) if separator else None
    parts = urlsplit(url)
    if allow_mixed and not separator:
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
    """Project HMB's verified references and authored settings onto the stock SDK.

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
    fields = _PRIVATE_OUTER_FIELDS if private else _OUTER_FIELDS
    envelope = {key: flat[key] for key in fields if key in flat}
    local_draft_id = flat.get("draft_job_id")
    if local_draft_id is not None:
        parent_pattern = _PRIVATE_DRAFT_ID if private else _BROKER_DRAFT_ID
        if (not isinstance(local_draft_id, str) or not parent_pattern.fullmatch(local_draft_id)
                or not isinstance(provider_draft_id, str) or not _ARK_DRAFT_ID.fullmatch(provider_draft_id)
                or any(flat.get(field) for field, _, _ in _REFERENCE_SLOTS)):
            raise ValueError("A Stock Final requires a proven Broker Draft and its provider Draft ID.")
        values = dict(mode=GenerationMode.FINAL, draft_task_id=provider_draft_id,
                      final_resolution=flat.get("resolution"), output_format=flat.get("output_format"),
                      watermark=flat.get("watermark"), return_last_frame=flat.get("return_last_frame"))
        payload = await PreparedStockSeedance(values)._build_payload()
        envelope[STOCK_REQUEST_FIELD] = {"payload": payload, "cloud_proofs": []}
        return envelope

    if provider_draft_id or type(flat.get("draft", False)) is not bool:
        raise ValueError("A Stock Normal or Draft cannot carry a prior provider task ID.")
    task = _INPUT_TASKS.get(str(flat.get("task") or flat.get("hmb_generation_task") or ""))
    if task is None:
        raise ValueError("Choose a supported Seedance 2.5 task for the Stock request.")
    values = dict(
        mode=GenerationMode.DRAFT if flat.get("draft") else GenerationMode.NORMAL,
        task=task,
        prompt=flat.get("prompt"),
        resolution=flat.get("resolution"),
        ratio=flat.get("aspect_ratio"),
        duration=flat.get("duration_seconds"),
        output_format=flat.get("output_format"),
        generate_audio=flat.get("generate_audio"),
        watermark=flat.get("watermark"),
        return_last_frame=flat.get("return_last_frame"),
    )
    expected_content, proofs = [], []
    ready: dict[str, list[str]] = {}
    for field, kind, role in _REFERENCE_SLOTS:
        refs = flat.get(field, [])
        if not isinstance(refs, (list, tuple)) or (field in {"first_frame", "last_frame"} and len(refs) > 1):
            raise ValueError("A Stock reference list contains an invalid number or shape of inputs.")
        ready[field] = []
        for reference in refs:
            url, evidence = _read_prepared_reference(
                reference, cloud_host, kind, allow_mixed and not private, allow_tos=not private,
            )
            ready[field].append(url)
            media_key = kind + "_url"
            expected_content.append({"type": media_key, media_key: {"url": url}, "role": role})
            if evidence is not None:
                digest, size = evidence
                proofs.append({"content_index": len(expected_content), "bytes": size, "sha256": digest})
    values.update(
        first_frame=next(iter(ready["first_frame"]), None),
        last_frame=next(iter(ready["last_frame"]), None),
        reference_images=ready["image_urls"],
        reference_videos=ready["video_urls"],
        reference_audio=ready["audio_urls"],
    )
    payload = await PreparedStockSeedance(values)._build_payload()
    # Detect an SDK change that drops, rewrites or reorders references before
    # assigning source proofs to their exact positions.
    if payload["content"][1:] != expected_content:
        raise ValueError("Stock Seedance changed the prepared media order or URL.")
    if (not private and task == SeedanceTask.FIRST_LAST_FRAME and not expected_content
            and payload.get("ratio") == "adaptive" and "omni_reference_task_type" not in payload):
        prompt = (flat.get("prompt") or "").strip()
        if prompt and payload["content"] == [{"type": "text", "text": prompt}]:
            # With no frames, the Stock provider body is identical to Text to Video.
            envelope["hmb_generation_task"] = "First/Last Frame"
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
