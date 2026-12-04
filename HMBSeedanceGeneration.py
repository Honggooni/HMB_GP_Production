from __future__ import annotations

import asyncio
import base64
import binascii
import ctypes
import hashlib
import hmac
import inspect
import ipaddress
import io
import json
import logging
import mimetypes
import os
import re
import unicodedata
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
import weakref
from collections.abc import Generator, Iterator
from contextlib import ExitStack, asynccontextmanager, closing, contextmanager, nullcontext, suppress
from copy import copy, deepcopy
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable, Mapping
from urllib.parse import quote, unquote, urlencode, urljoin, urlparse
from uuid import UUID, uuid4

import httpx
from griptape.artifacts import ImageUrlArtifact
from griptape.artifacts.video_url_artifact import VideoUrlArtifact
try:
    from griptape_nodes.drivers.storage.griptape_cloud_storage_driver import (
        GriptapeCloudStorageDriver,
    )
except ImportError:  # Optional transport for local reference media.
    GriptapeCloudStorageDriver = None  # type: ignore[assignment,misc]
try:
    from griptape_nodes.drivers.cloud_credentials import resolve_cloud_credential
except ImportError:  # Older Griptape hosts expose only GT_CLOUD_API_KEY.
    resolve_cloud_credential = None  # type: ignore[assignment]
from griptape_nodes.exe_types.core_types import (
    Parameter,
    ParameterGroup,
    ParameterList,
    ParameterMode,
)

try:
    from griptape_nodes.exe_types.core_types import NodeMessageResult
except ImportError:  # Compatibility for older hosts and lightweight test stubs.
    @dataclass
    class NodeMessageResult:  # type: ignore[no-redef]
        success: bool
        details: str
        response: Any = None
        altered_workflow_state: bool = True

from griptape_nodes.exe_types.node_types import SuccessFailureNode
from griptape_nodes.exe_types.param_components.project_file_parameter import (
    ProjectFileParameter,
)
from griptape_nodes.exe_types.param_types.parameter_bool import ParameterBool
from griptape_nodes.exe_types.param_types.parameter_button import ParameterButton
from griptape_nodes.exe_types.param_types.parameter_dict import ParameterDict
from griptape_nodes.exe_types.param_types.parameter_image import ParameterImage
from griptape_nodes.exe_types.param_types.parameter_int import ParameterInt
from griptape_nodes.exe_types.param_types.parameter_string import ParameterString
from griptape_nodes.exe_types.param_types.parameter_video import ParameterVideo
from griptape_nodes.files.file import File, FileLoadError
from griptape_nodes.files.project_file import ProjectFileDestination
from griptape_nodes.retained_mode.events.os_events import ExistingFilePolicy
from griptape_nodes.retained_mode.events.project_events import MacroPath
from griptape_nodes.retained_mode.file_metadata.sidecar_metadata import write_sidecar
from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
from griptape_nodes.traits.options import Options

_HMB_LEGACY_PROMPT_RECOVERY_METADATA = "hmb_legacy_prompt_recovery_v1"


def _write_generation_sidecar(file_path: Path, metadata: Any, *, workflow: Any = None) -> None:
    """Use the installed host's sidecar API, without retrying a partial write."""

    parameters = inspect.signature(write_sidecar).parameters
    context = {}
    if "engine" in parameters:
        from griptape_nodes.retained_mode.engine import current_engine
        context["engine"] = getattr(workflow, "engine", None) or current_engine()
    if "workflow" in parameters:
        context["workflow"] = workflow
    positional = [file_path, metadata]
    keyword = {}
    for name, parameter in parameters.items():
        if name in context:
            if parameter.kind is inspect.Parameter.POSITIONAL_ONLY:
                positional.append(context[name])
            else:
                keyword[name] = context[name]
    write_sidecar(*positional, **keyword)


def _generation_file(path: str | MacroPath, workflow: Any) -> File:
    return File(path, workflow=workflow) if workflow is not None else File(path)


async def _write_generation_png_stage(path: Path, content: bytes, workflow: Any = None) -> Path:
    from griptape_nodes.retained_mode.events import os_events

    # In current SDKs File.awrite_bytes does not expose the image embedding
    # option. Its underlying WriteFileRequest does. Keep this local to the
    # staging write so unrelated nodes retain their own embedding settings.
    options = dict(existing_file_policy=ExistingFilePolicy.FAIL, append=False,
                   create_parents=False, coerce_extension_to_match_bytes=False)
    request_type = getattr(os_events, "WriteFileRequest", None)
    handler = getattr(workflow, "ahandle_request", None) or getattr(GriptapeNodes, "ahandle_request", None)
    if handler and request_type and "skip_metadata_injection" in inspect.signature(request_type).parameters:
        written = await handler(request_type(file_path=str(path), content=content, skip_metadata_injection=True, **options))
        if not written.succeeded():
            raise OSError(f"Generated last-frame staging write failed: {written.result_details}")
        return Path(written.final_file_path)
    writer = _generation_file(str(path), workflow).awrite_bytes
    if "skip_metadata_injection" in inspect.signature(writer).parameters:
        options["skip_metadata_injection"] = True
    return Path(await writer(content, **options))


try:
    from griptape_nodes.traits.widget import Widget
except Exception:  # Older Griptape Nodes builds keep the legacy selector alive.
    Widget = None  # type: ignore[assignment]

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from _hmb_deletion_guard import hmb_binding_mutation

from _hmb_mp4_verify import (
    MP4DecodeVerifier as _MP4DecodeVerifier,
    MP4_DECODE_PROBE_MAX_OUTPUT_BYTES,
    MP4_DECODE_PROBE_PACKET_LIMIT,
    MP4_DECODE_PROBE_TIMEOUT_SECONDS,
    MP4_DECODE_VERIFIER_START_TIMEOUT_SECONDS,
    resolve_mp4_decode_verifier as _resolve_mp4_decode_verifier,
    validate_decodable_mp4_file as _validate_decodable_mp4_file,
)
import _hmb_shot_routing as _shot_routing
from _hmb_flow_map import record_generator_media_read
from _hmb_shot_basket import SEEDANCE_SETUP_PENDING, initial_seedance_shot
import _hmb_review as _review
import _hmb_broker_config as _broker_config
import _hmb_my_box_node as _my_box_node
import _hmb_reference_leases as _reference_leases
import _hmb_seedance_managed as _managed_seedance
from _hmb_image_limits import MAX_IMAGE_BYTES, SeedanceImageLimitError, inspect_seedance_image_payload
from _hmb_project import PROJECTS, project_display_name, resolve_routing_project as resolve_project
from _hmb_build_diagnostics import get_build_diagnostics as _get_build_diagnostics
import _hmb_broker_transport as _broker_transport
from _hmb_broker_transport import (
    CLOUD_REFERENCE_PREFLIGHT_PATH,
    _HMBAIBrokerBridge as _BrokerTransport,
    AI_BROKER_DEVICE_AUTH_TIMEOUT_SECONDS,
    AI_BROKER_DEVICE_POLL_MAX_CONSECUTIVE_TRANSPORT_ERRORS,
    AI_BROKER_DEVICE_POLL_SECONDS,
    AI_BROKER_DEVICE_START_BACKOFF_SECONDS,
    AI_BROKER_INTERNAL_ORIGIN,
    AI_BROKER_INTERVAL_RETRY_MARGIN_SECONDS,
    AI_BROKER_INTERVAL_RETRY_MAX_ATTEMPTS,
    AI_BROKER_INTERVAL_RETRY_MAX_SECONDS,
    AI_BROKER_MAX_JSON_BYTES,
    AI_BROKER_SERVER_URL,
    AI_BROKER_SUBMISSION_MIN_INTERVAL_SECONDS,
    BROKER_CANCELLED_STATUSES,
    BROKER_EXPIRED_STATUSES,
    BROKER_FAILURE_STATUSES,
    MAX_REQUEST_BYTES,
    _BEARER_PATTERN,
    _BROKER_HTTP_SUBMISSION_GUARD,
    _BROKER_HTTP_SUBMISSION_STATES,
    _BROKER_LEGACY_AUTH_GATEWAY,
    _BROKER_LEGACY_AUTH_MIGRATION_LOCK,
    _BROKER_NATIVE_SUBMISSION_CONTEXT,
    _BROKER_SUBMISSION_CADENCE_LOCK,
    _BrokerAccountSnapshot,
    _BrokerAuthenticationError,
    _BrokerDataBlob,
    _BrokerError,
    _BrokerNoRedirectHandler,
    _BrokerProtocolError,
    _BrokerUnavailableError,
    _CloudReferenceCheckError,
    _DraftFinalPreflightError,
    _SubmissionCancelledBeforeStart,
    _TASK_ID_PATTERN,
    _broker_build_opener,
    _broker_check_native_submission,
    _broker_clear_token,
    _broker_device_login,
    _broker_display_server_url,
    _broker_dpapi,
    _broker_error_details,
    _broker_interval_rejection_delay,
    _broker_legacy_migration_block_path,
    _broker_load_token,
    _broker_log_transport_error,
    _broker_migrate_legacy_gateway_token,
    _broker_note_native_http_start,
    _broker_note_native_interval_rejection,
    _broker_read_json,
    _broker_require_exact_response_url,
    _broker_safe_error_text,
    _broker_same_origin,
    _broker_save_token,
    _broker_token_path,
    _broker_validated_server_url,
    _broker_wait_for_http_submission,
    _broker_wait_for_submission_slot,
    _volc_failure_reason,
)

logger = logging.getLogger("griptape_nodes")
_WEB_RERENDER_SESSION_EPOCH = str(uuid4())

GT_CLOUD_API_KEY_SECRET = "GT_CLOUD_API_KEY"
GT_CLOUD_BUCKET_ID_SECRET = "GT_CLOUD_BUCKET_ID"
TOS_ACCESS_KEY_ID_SECRET = "TOS_ACCESS_KEY_ID"
TOS_SECRET_ACCESS_KEY_SECRET = "TOS_SECRET_ACCESS_KEY"
TOS_BUCKET_NAME_SECRET = "TOS_BUCKET_NAME"
_BROKER_SETTING_NODES: weakref.WeakValueDictionary[str, Any] = weakref.WeakValueDictionary()
_WORKFLOW_CHECKPOINT_LOCKS: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop, asyncio.Lock
] = weakref.WeakKeyDictionary()
_WORKFLOW_CHECKPOINT_LOCKS_GUARD = threading.Lock()
_RECOVERY_JOURNAL_OWNERS: weakref.WeakValueDictionary[str, Any] = weakref.WeakValueDictionary()
_RECOVERY_JOURNAL_OWNERS_GUARD = threading.Lock()
_DRAFT_OWNERS: weakref.WeakValueDictionary[str, Any] = weakref.WeakValueDictionary()
_DRAFT_OWNERS_GUARD = threading.Lock()

LOCAL_VIDEO_UPLOAD_GRIPTAPE = "Griptape Cloud"
LOCAL_VIDEO_UPLOAD_TOS = "Volcengine TOS"

LOCAL_VIDEO_UPLOAD_SERVICES = (LOCAL_VIDEO_UPLOAD_GRIPTAPE, LOCAL_VIDEO_UPLOAD_TOS, _managed_seedance.BYTEPLUS_USE_TOKEN)
_TOS_REFERENCE_PROOF_FIELD = "tos_reference_proof_v1"
_TOS_REFERENCE_FIELDS = {"first_frame", "last_frame", "image_urls", "video_urls", "audio_urls"}
DEFAULT_TOS_REGION = "cn-beijing"
DEFAULT_TOS_ENDPOINT = "tos-cn-beijing.volces.com"


def _is_structurally_valid_mp4(value: bytes | bytearray) -> bool:
    """Require a complete ISO-BMFF video container before publication.

    Both MP4 and QuickTime MOV use the same top-level ``ftyp``/``moov``/``mdat``
    structure.  The requested container brand is checked separately at the
    final publication boundary.
    """

    data = bytes(value)
    if len(data) < 32:
        return False
    offset = 0
    boxes = 0
    saw_movie_box = False
    saw_media_data_box = False
    while offset + 8 <= len(data) and boxes < 4096:
        size = int.from_bytes(data[offset : offset + 4], "big")
        box_type = data[offset + 4 : offset + 8]
        header_size = 8
        if size == 1:
            if offset + 16 > len(data):
                return False
            size = int.from_bytes(data[offset + 8 : offset + 16], "big")
            header_size = 16
        elif size == 0:
            size = len(data) - offset
        if size < header_size or offset + size > len(data):
            return False
        if boxes == 0:
            if box_type != b"ftyp" or size < header_size + 8:
                return False
            if (size - header_size - 8) % 4 != 0:
                return False
        elif box_type == b"moov" and size > header_size:
            saw_movie_box = True
        elif box_type == b"mdat" and size > header_size:
            saw_media_data_box = True
        offset += size
        boxes += 1
    return offset == len(data) and saw_movie_box and saw_media_data_box


def _iso_bmff_brands(value: bytes | bytearray) -> tuple[bytes, ...]:
    """Return the bounded ``ftyp`` major/compatible brands for a valid file."""

    data = bytes(value)
    if not _is_structurally_valid_mp4(data) or len(data) < 24:
        return ()
    size = int.from_bytes(data[0:4], "big")
    header_size = 16 if size == 1 else 8
    if size == 1:
        size = int.from_bytes(data[8:16], "big")
    elif size == 0:
        size = len(data)
    if size < header_size + 8 or size > len(data):
        return ()
    payload = data[header_size:size]
    major = payload[0:4]
    compatibles = tuple(
        payload[index : index + 4]
        for index in range(8, len(payload), 4)
        if len(payload[index : index + 4]) == 4
    )
    return (major, *compatibles)


def _video_container_matches_format(
    value: bytes | bytearray,
    output_format: str,
) -> bool:
    """Refuse MP4/MOV extension spoofing at the final local-save boundary."""

    brands = _iso_bmff_brands(value)
    if not brands:
        return False
    requested = str(output_format or "").strip().lower()
    has_quicktime_brand = b"qt  " in brands
    if requested == "mov":
        return has_quicktime_brand
    if requested == "mp4":
        return not has_quicktime_brand
    return False


def _is_valid_png(value: bytes | bytearray) -> bool:
    """Validate a bounded PNG payload before it can become a local artifact."""

    data = bytes(value)
    if len(data) < 33 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    try:
        from io import BytesIO

        from PIL import Image, UnidentifiedImageError

        with Image.open(BytesIO(data)) as opened:
            if str(opened.format or "").upper() != "PNG":
                return False
            width, height = opened.size
            if width <= 0 or height <= 0 or width * height > 100_000_000:
                return False
            opened.verify()
    except (OSError, ValueError, UnidentifiedImageError):
        return False
    return True


DEFAULT_TOS_URL_VALIDITY_SECONDS = 24 * 60 * 60
MIN_TOS_URL_VALIDITY_SECONDS = 60 * 60
MAX_TOS_URL_VALIDITY_SECONDS = 30 * 24 * 60 * 60
TOS_TEMP_OBJECT_PREFIX = "griptape-references"

INPUT_MODE_TEXT_ONLY = "Text Only"
INPUT_MODE_FIRST_LAST_FRAME = "First/Last Frame"
INPUT_MODE_MULTIMODAL_REFERENCES = "Multimodal References"

OUTPUT_FORMAT_CHOICES = ("mp4", "mov")
# Keep MP4 as the compatibility fallback for existing 2.0 workflows. Only
# freshly created 2.5 nodes start with the post-production MOV option.
DEFAULT_OUTPUT_FORMAT = "mp4"
NEW_NODE_OUTPUT_FORMAT = "mov"
LAST_FRAME_FILENAME = "seedance_2_5_last_frame.png"
_AUTO_VIDEO_OUTPUT_NAME_PATTERN = re.compile(
    r"^volcengine_seedance_video(?:_shot_0[1-5])?\.(?:mp4|mov)$",
    re.IGNORECASE,
)
_AUTO_LAST_FRAME_NAME_PATTERN = re.compile(
    r"^seedance_2_5_last_frame(?:_shot_0[1-5])?\.png$",
    re.IGNORECASE,
)

# ``Task`` is the authored Seedance operation. ``input_mode`` remains a hidden
# compatibility field for workflows saved before Task existed and is derived
# from this value before validation/submission.
TASK_PARAMETER = "task"
TASK_TEXT_ONLY = "Text Only"
TASK_FIRST_LAST_FRAME = "First/Last Frame"
TASK_REFERENCE_TO_VIDEO = "Reference to Video"
TASK_VIDEO_EDITING = "Video Editing"
TASK_VIDEO_EXTENSION = "Video Extension"
TASK_STORAGE_CHOICES = (
    TASK_TEXT_ONLY,
    TASK_FIRST_LAST_FRAME,
    TASK_REFERENCE_TO_VIDEO,
    TASK_VIDEO_EDITING,
    TASK_VIDEO_EXTENSION,
)
TASK_INPUT_MODES = {
    TASK_TEXT_ONLY: INPUT_MODE_TEXT_ONLY,
    TASK_FIRST_LAST_FRAME: INPUT_MODE_FIRST_LAST_FRAME,
    TASK_REFERENCE_TO_VIDEO: INPUT_MODE_MULTIMODAL_REFERENCES,
    TASK_VIDEO_EDITING: INPUT_MODE_MULTIMODAL_REFERENCES,
    TASK_VIDEO_EXTENSION: INPUT_MODE_MULTIMODAL_REFERENCES,
}
TASK_BROKER_SLUGS = {
    TASK_TEXT_ONLY: "text_to_video",
    TASK_FIRST_LAST_FRAME: "first_last_frame",
    TASK_REFERENCE_TO_VIDEO: "reference_to_video",
    TASK_VIDEO_EDITING: "video_editing",
    TASK_VIDEO_EXTENSION: "video_extension",
}
TASK_OMNI_REFERENCE_TYPES = {
    TASK_REFERENCE_TO_VIDEO: "reference",
    TASK_VIDEO_EDITING: "edit",
    TASK_VIDEO_EXTENSION: "extend",
}
BROKER_SEEDANCE_CAPABILITIES_PATH = "/api/v1/generate/video/capabilities"
BROKER_SEEDANCE_CAPABILITIES_SCHEMA = "hmb-seedance-generation-capabilities"
BROKER_SEEDANCE_CAPABILITIES_VERSION = 2
GENERATION_MODE_METADATA_SCHEMA = "hmb-generation-mode-v1"
GENERATION_MODE_METADATA_FIELD = "hmb_generation_mode"
GENERATION_TASK_METADATA_FIELD = "hmb_generation_task"
GENERATION_SHOT_METADATA_SCHEMA = "hmb-generation-shot-metadata"
GENERATION_SHOT_METADATA_FIELD = "hmb_shot"
BROKER_SEEDANCE_DRAFT_CAPABILITIES_VERSION = 3
_STOCK_DRAFT_CAPABILITY_SCHEMA = "hmb-seedance-stock-request-v1"
_STOCK_DRAFT_CLOUD_HOST = "gtcazureservicesaprod.blob.core.windows.net"
DRAFT_ACTION_OFF = "Off"
DRAFT_ACTION_PREVIEW = "Draft 480p"
DRAFT_ACTION_FINAL = "Finalize Draft 1080p"
DRAFT_FINAL_RESOLUTIONS = ("1080p", "4k")
DRAFT_ACTION_CHOICES = (DRAFT_ACTION_OFF, DRAFT_ACTION_PREVIEW, DRAFT_ACTION_FINAL)
STOCK_MODE_ACTIONS = {"Normal": DRAFT_ACTION_OFF, "Draft": DRAFT_ACTION_PREVIEW, "Final": DRAFT_ACTION_FINAL}
DRAFT_SOURCE_PARAMETER = "HMB_SEEDANCE_DRAFT_SOURCE"
DRAFT_SOURCES_PARAMETER = "HMB_SEEDANCE_DRAFT_SOURCES"
COMPLETED_RENDER_INPUTS_PARAMETER = "HMB_SEEDANCE_COMPLETED_INPUTS"
ONLY_REFERENCE_DIGESTS_PARAMETER = "HMB_SEEDANCE_ONLY_REFERENCE_DIGESTS"
_MANUAL_REFERENCE_FIELDS = ("reference_images", "VIDEO_REFERENCES", "reference_audio", "first_frame", "last_frame",
                            "reference_video_1", "reference_video_2", "reference_video_3")
_RENDER_AUTHORING_FIELDS = frozenset((
    "model_id", "task", "input_mode", "resolution", "draft_action", "ratio", "duration",
    "generate_audio", "watermark", "output_format", "return_last_frame", "priority",
    "execution_expires_after", "prompt", "first_frame", "last_frame", "reference_images",
    "VIDEO_REFERENCES", "reference_video_1", "reference_video_2", "reference_video_3", "reference_audio",
    "only_project", "my_box_title",
))
PROJECT_SELECTION_SCHEMA = "hmb-imageasset-project-selection-v1"
ONLY_PROJECT_SELECTION_SCHEMA = "hmb-only-project-selection-v1"
ONLY_PROJECT_PARAMETER = "only_project"
ONLY_PROJECT_UNSELECTED = "Select Project"
ONLY_PROJECT_CHOICES = (ONLY_PROJECT_UNSELECTED, *(project_display_name(key) for key in PROJECTS),
                        _my_box_node.protocol.MY_BOX_LABEL)

# Public guidance for a native text Agent feeding an independent Super Wings render.
_ONLY_AGENT_PRODUCTION_RULE = (
    "Turn the artist's shot direction into the final video prompt. Return the prompt itself, in the "
    "requested language and format, without headings, commentary or clarification questions unless "
    "the artist explicitly requests a different deliverable. Preserve written dialogue, signs, tokens "
    "and deliberate overrides exactly. Use the artist's explicit instructions and configured behaviors "
    "ahead of these defaults. In animation, '원래 연기' alongside the camera or a performer's motion means "
    "the original acting and its timing. Describe smoke when the artist actually specifies smoke. "
    "When a mask points to the aircraft to replace ('마스크는 그 기체를 가리킨다'), use it to identify "
    "that instance and allow the replacement silhouette. Use the mask as a fixed matte, clip or occluder "
    "when the artist assigns that role. Keep the approved character design, camera, lighting or other "
    "properties the brief asks to preserve. Transfer acting beats and contact targets to a new body "
    "without assuming matching joints. Describe a requested wrap in depth, visible in front according "
    "to opacity, hidden behind opaque occluders and visible again as it clears them. Apply those details "
    "only where the brief calls for them. Treat references named in text as artist instructions; claim "
    "observations only from media actually available. Leave unspecified details open."
)


def _only_agent_inference(source, state, prompt, output_type):
    """Give this native call its own rules, leaving the saved node and returned AgentState alone."""
    if output_type is str:
        try:
            from griptape_nodes.exe_types.core_types import ParameterTypeBuiltin

            # One upstream run publishes one result for all consumers. A mixed route keeps the
            # artist's native Agent behavior. Re-read the actual edges, modes and project at run time.
            edges = [
                edge for edge in source.workflow.flows.connections.get_all_outgoing_connections(source)
                if edge.source_parameter.output_type != ParameterTypeBuiltin.CONTROL_TYPE.value
            ]
            if edges and all(
                edge.source_node is source and edge.source_parameter.name == "output"
                and type(edge.target_node) is HMBSeedanceGeneration and edge.target_parameter.name == "prompt"
                and edge.target_node._hmb_seedance_execution_mode() == "only"
                and edge.target_node._hmb_generation_project().get("project_id") == "superwings12"
                for edge in edges
            ):
                request_state = copy(state)
                request_state.rulesets = [
                    {"name": "HMB Only production defaults", "rules": [_ONLY_AGENT_PRODUCTION_RULE]},
                    *state.rulesets,
                ]
                state = request_state
        except Exception:
            # An unavailable/transitioning graph contributes no default. Native inference still runs.
            logging.getLogger(__name__).debug("Only Agent routing was unavailable; retaining native behavior.")
    return type(source)._process(source, state, prompt, output_type)


def _sync_only_agent_connection(source, source_parameter, *, removed=False):
    """Adapt just the registered Standard Agent instance on this prompt edge."""
    if getattr(source_parameter, "name", "") != "output" or type(source).__name__ != "Agent":
        return
    try:
        from griptape_nodes.node_library.library_registry import LibraryRegistry

        if type(source) is not LibraryRegistry.get_library("Griptape Nodes Library").get_node_class("Agent"):
            return
        instance_method = vars(source).get("_process")
        if removed:
            if getattr(instance_method, "__func__", None) is _only_agent_inference:
                remaining = source.workflow.flows.connections.get_outgoing_connections_from_parameter(source, source_parameter)
                if not any(edge.source_node is source and type(edge.target_node) is HMBSeedanceGeneration
                           and edge.target_parameter.name == "prompt" for edge in remaining):
                    del source._process
        elif "_process" not in vars(source) and tuple(inspect.signature(type(source)._process).parameters) == (
            "self", "state", "prompt", "output_type",
        ):
            source._process = _only_agent_inference.__get__(source)
    except Exception:
        logging.getLogger(__name__).debug("Native Agent connection retained without the optional Only defaults.")


class _ProjectSelectionChanged(ValueError):
    """The captured local selection lost authority before a create request."""


class _ProjectSelectionRequired(ValueError):
    """No explicit or connected project; only legacy Final may use its source."""


DRAFT_OWNER_PARAMETER = "HMB_SEEDANCE_DRAFT_OWNER"
DRAFT_SOURCE_TTL_MS = 604800000
INPUT_MODE_TASKS = {
    INPUT_MODE_TEXT_ONLY: TASK_TEXT_ONLY,
    INPUT_MODE_FIRST_LAST_FRAME: TASK_FIRST_LAST_FRAME,
    INPUT_MODE_MULTIMODAL_REFERENCES: TASK_REFERENCE_TO_VIDEO,
}

MODEL_NAME_SEEDANCE_2_0 = "Seedance 2.0"
MODEL_NAME_SEEDANCE_2_0_FAST = "Seedance 2.0 Fast"
MODEL_NAME_SEEDANCE_2_5 = "Seedance 2.5"

SEEDANCE_2_0_MODEL_ID = "doubao-seedance-2-0-260128"
SEEDANCE_2_0_FAST_MODEL_ID = "doubao-seedance-2-0-fast-260128"
SEEDANCE_2_5_MODEL_ID = "doubao-seedance-2-5-260628"

# The retired IDs are read/restore data. Only 2.5 can create a new render.
MODEL_TASK_CHOICES = {SEEDANCE_2_5_MODEL_ID: TASK_STORAGE_CHOICES}
BROKER_SUPPORTED_MODEL_IDS = frozenset(MODEL_TASK_CHOICES)
RETIRED_SEEDANCE_MODEL_VALUES = frozenset({
    MODEL_NAME_SEEDANCE_2_0,
    MODEL_NAME_SEEDANCE_2_0_FAST,
    SEEDANCE_2_0_MODEL_ID,
    SEEDANCE_2_0_FAST_MODEL_ID,
    "dreamina-seedance-2-0-260128",
    "dreamina-seedance-2-0-fast-260128",
    "Seedance 2.0 Mini",
    "dreamina-seedance-2-0-mini-260615",
    "doubao-seedance-2-0-mini-260615",
})
MODEL_ID_ALIASES = {
    MODEL_NAME_SEEDANCE_2_5: SEEDANCE_2_5_MODEL_ID,
    "dreamina-seedance-2-5-260628": SEEDANCE_2_5_MODEL_ID,
    SEEDANCE_2_5_MODEL_ID: SEEDANCE_2_5_MODEL_ID,
    **dict.fromkeys(RETIRED_SEEDANCE_MODEL_VALUES, SEEDANCE_2_5_MODEL_ID),
}
MODEL_DISPLAY_NAME_BY_ID = {SEEDANCE_2_5_MODEL_ID: MODEL_NAME_SEEDANCE_2_5}
MODEL_RESOLUTIONS = {SEEDANCE_2_5_MODEL_ID: ("480p", "720p", "1080p", "4k")}
MODEL_DEFAULT_RESOLUTIONS = {SEEDANCE_2_5_MODEL_ID: "480p"}
MODEL_DURATION_CHOICES = {SEEDANCE_2_5_MODEL_ID: tuple(range(4, 31))}
DURATION_STORAGE_CHOICES = (-1, *range(4, 31))
MODEL_REFERENCE_LIMITS = {SEEDANCE_2_5_MODEL_ID: (30, 10, 10)}

RATIOS = ("adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16")
TERMINAL_FAILURE_STATUSES = {"failed", "cancelled", "expired"}
RETRYABLE_HTTP_STATUSES = {429, 500, 502, 503, 504}

BROKER_ACTIVE_STATUSES = {
    "pending",
    "queued",
    "running",
    "processing",
    "submitted",
    "in_progress",
}
BROKER_SUCCESS_STATUSES = {"completed", "succeeded", "success", "done"}

# Local preparation states are intentionally distinct from server task states.
# They provide immediate feedback while disk/network preparation runs off the
# event loop and are converted to ``failed`` if execution stops before POST.
LOCAL_PRE_SUBMISSION_STATUSES = frozenset(
    {
        "resolving_inputs",
        "preparing_output",
        "connecting_broker",
        "preparing_media",
    }
)

# Absolute library bounds match Seedance 2.5.  Older models keep their lower
# limits in ``MODEL_REFERENCE_LIMITS`` and fail before any Broker submission.
MAX_REFERENCE_IMAGES = 30
MAX_VIDEO_REFERENCES = 10
MAX_REFERENCE_AUDIO = 10
LEGACY_VIDEO_REFERENCE_SLOTS = 3
MAX_AUDIO_BYTES = 15 * 1024 * 1024
SEEDANCE_REFERENCE_VIDEO_MAX_BYTES = 200_000_000
SEEDANCE_REFERENCE_VIDEO_MIN_FPS = 23.8
SEEDANCE_REFERENCE_VIDEO_MAX_FPS = 60
MAX_DOWNLOAD_BYTES = 1024 * 1024 * 1024
MAX_LAST_FRAME_BYTES = 64 * 1024 * 1024


def _normalize_returned_last_frame(
    data: bytes | bytearray, max_bytes: int = MAX_LAST_FRAME_BYTES,
) -> bytes:
    """Accept bounded provider JPEG/PNG frames; publish a validated PNG."""
    from io import BytesIO
    import warnings
    from PIL import Image, UnidentifiedImageError

    raw = bytes(data)
    if not raw or len(raw) > max_bytes:
        raise RuntimeError("Returned last-frame image exceeds the size limit or is empty.")

    class BoundedPNGBuffer(BytesIO):
        def write(self, value):
            if self.tell() + len(value) > max_bytes:
                raise RuntimeError("Converted last-frame PNG exceeds the size limit.")
            return super().write(value)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as image:
                kind = str(image.format or "").upper()
                width, height = image.size
                if kind not in {"PNG", "JPEG"} or not (width > 0 and height > 0 and width * height <= 100_000_000):
                    raise RuntimeError("Returned last frame must be a bounded PNG or JPEG image.")
                image.verify()
            with Image.open(BytesIO(raw)) as image:
                image.load()
                if kind == "PNG":
                    if not _is_valid_png(raw):
                        raise RuntimeError("Returned last-frame PNG is invalid.")
                    return raw
                with BoundedPNGBuffer() as output:
                    image.convert("RGB").save(output, format="PNG")
                    normalized = output.getvalue()
        if not _is_valid_png(normalized):
            raise RuntimeError("Converted last-frame PNG is invalid.")
        return normalized
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise RuntimeError("Returned last frame is not a valid PNG or JPEG image.") from exc

MEDIA_BASE64_READ_CHUNK_BYTES = 3 * 256 * 1024
CLOUD_UPLOAD_READ_CHUNK_BYTES = 1024 * 1024
MAX_ATOMIC_OUTPUT_CANDIDATES = 10_000
AMBIGUOUS_UPLOAD_CLEANUP_DELAY_SECONDS = 30 * 60
_CLOUD_DRIVER_UNSET = object()

VIDEO_REFERENCES_PARAMETER = "VIDEO_REFERENCES"
SHOT_PROMPT_INPUT_PARAMETER = "SHOT_PROMPT_IN"
SHOT_IMAGE_INPUT_PARAMETER = "SHOT_IMAGE_IN"
SHOT_VIDEO_INPUT_PARAMETER = "SHOT_VIDEO_IN"
SHOT_ASSET_INPUT_PARAMETER = "SHOT_ASSET_IN"
SHOT_PICKER_INPUT_PARAMETER = "SHOT_PICKER_IN"
SHOT_FINISH_LOOK_INPUT_PARAMETER = "SHOT_FINISH_LOOK_IN"
SHOT_SOUND_INPUT_PARAMETER = "SHOT_SOUND_IN"
PROMPT_SOUND_AUDIO_DISPLAY_PARAMETER = "hmb_prompt_sound_audio_display"
GENERATED_VIDEO_SOURCE_PARAMETER = "HMB_GENERATED_VIDEO_SOURCE"
GENERATED_VIDEO_SOURCE_SCHEMA = "hmb-generated-video-source"
GENERATION_SOUND_STORE_PARAMETER = "HMB_GENERATION_SOUND_STATES"
_GENERATION_SOUND_STORE_SCHEMA = "hmb-generation-sound-states"
_GENERATION_SOUND_STORE_LIMIT = 8
FINISH_LOOK_SHOT_SNAPSHOT_SCHEMA = "hmb-finish-look-shot-snapshot"
FINISH_LOOK_SHOT_SNAPSHOT_VERSION = 2
SHOT_PICKER_LEGACY_JSON_MAX_BYTES = 1024 * 1024
SHOT_AUTOCLAIM_ENABLED_PARAMETER = "HMB_SHOT_AUTOCLAIM_ENABLED"
SEEDANCE_EXECUTION_MODE_METADATA = "hmb_seedance_execution_mode"
PRODUCTION_SHOT_CODES_METADATA = "hmb_production_shot_codes"
ONLY_CGT_CUT_METADATA = "hmb_only_cgt_cut"
ONLY_SHOT_NAME_METADATA = "hmb_only_shot_name"
PRODUCTION_SHOT_CODE_REQUIRED = "영상을 생성할 때 샷 이름에 e000_s000 의 형식은 필수 입니다."
PRODUCTION_ONLY_PLAY_SHOT_CODE_REQUIRED = "프로젝트 · 샷 선택을 눌러 CGT 샷을 선택하세요."
PRODUCTION_BOUND_SHOT_CODE_REQUIRED = "ImageAsset Library에서 이 샷의 이름을 수정하세요. " + PRODUCTION_SHOT_CODE_REQUIRED
PRODUCTION_SHOT_CATALOG_WAITING = "ImageAsset Library의 샷 연결이 확인된 후 생성할 수 있습니다."
SEEDANCE_EXECUTION_MODE_SCHEMA = "hmb-seedance-execution-mode"
SEEDANCE_MODE_SELECTION_SCHEMA = "hmb-seedance-mode-selection"
SHOT_SELECTOR_PARAMETER = "shot_selector"
SEEDANCE_SHOT_WIDGET_PARAMETER = "HMB_SEEDANCE_SHOT_UI"
SEEDANCE_ONLY_SHOT_PARAMETER = "HMB_SEEDANCE_ONLY_SHOT_UI"
SEEDANCE_ONLY_SHOT_SCHEMA = "hmb-seedance-only-shot-ui"
SEEDANCE_ONLY_SHOT_ACTION_SCHEMA = "hmb-seedance-only-shot-action"
SEEDANCE_SHOT_WIDGET_NAME = "HMBSeedanceGenerationWidget"
SEEDANCE_SHOT_WIDGET_LIBRARY_NAME = "HMB_GP_Production"
SEEDANCE_SHOT_WIDGET_HEIGHT = 64
SEEDANCE_REFRESH_COMMAND_PARAMETER = "HMB_SEEDANCE_REFRESH_COMMAND"
SEEDANCE_PREFLIGHT_PARAMETER = "HMB_SEEDANCE_PREFLIGHT"
SEEDANCE_PREFLIGHT_SCHEMA = "hmb-seedance-render-preflight"
BROKER_SERVER_URL_PARAMETER = "broker_server_url"
SEEDANCE_REFRESH_COMMAND_SCHEMA = "hmb-seedance-refresh-command"
SEEDANCE_REFRESH_COMMAND_VERSION = 1
SEEDANCE_RECOVERY_PARAMETER = "HMB_SEEDANCE_RECOVERY"
SEEDANCE_RECOVERY_SCHEMA = "hmb-seedance-generation-recovery"
SEEDANCE_RECOVERY_VERSION = 1
SEEDANCE_RECOVERY_STAGES = frozenset(
    {
        "",
        "pre_submit",
        "accepted",
        "resume",
        "submission_unknown",
        "cancelled_locally",
        "timed_out",
        "terminal",
        "remote_succeeded",
        "local_succeeded",
        "refresh",
    }
)
SHOT_CHANNEL_UUID_PARAMETER = "shot_channel_uuid"
SHOT_UUID_PARAMETER = "shot_uuid"
SHOT_NUMBER_PARAMETER = "shot_number"
SHOT_NAME_PARAMETER = "shot_name"
_SHOT_RENDER_EDIT_FIELDS = _RENDER_AUTHORING_FIELDS | {
    SHOT_SELECTOR_PARAMETER, "output_file", "last_frame_file", "draft_job_id", "resume_generation_id",
    "poll_interval_seconds", "generation_timeout_seconds",
    SHOT_CHANNEL_UUID_PARAMETER, SHOT_UUID_PARAMETER, SHOT_NUMBER_PARAMETER, SHOT_NAME_PARAMETER,
}
SHOT_ROUTING_MAX_SHOTS = 5
SHOT_CONNECTION_PENDING_LABEL = "Shot connection pending"
# Compatibility export for tests and saved integrations that imported the old
# constant name.  It remains a diagnostic label; the visible independent mode
# is the ordinary prompt-only ``Only`` choice.
SHOT_REMOTE_WAITING_LABEL = SHOT_CONNECTION_PENDING_LABEL
SHOT_ONLY_LABEL = "Only"
SHOT_UNAVAILABLE_LABEL = SHOT_ONLY_LABEL

GENERATION_PREVIEW_SCHEMA = "hmb-seedance-generation-preview"
GENERATION_PREVIEW_VERSION = 1
GENERATION_PREVIEW_PHASES = frozenset(
    {
        "idle",
        "preparing",
        "source_preparing",
        "submitting",
        "queued",
        "running",
        "retrieving",
        "downloading",
        "verifying",
        "cancelled_locally",
        "timed_out",
        "submission_unknown",
        "failed",
        "succeeded",
    }
)
GENERATION_PREVIEW_REFRESH_PHASES = frozenset(
    {
        "queued",
        "running",
        "cancelled_locally",
        "timed_out",
        "submission_unknown",
        "failed",
    }
)
GENERATION_PREVIEW_GUIDANCE = {
    "idle": "",
    "preparing": "입력과 출력 위치를 확인하고 있습니다.",
    "source_preparing": "이 샷의 최신 참조를 기다리고 있습니다. 다른 샷은 계속 편집할 수 있습니다.",
    "submitting": "새 작업을 서버에 제출하고 있습니다.",
    "queued": "서버 렌더 대기열에서 순서를 기다리고 있습니다.",
    "running": "서버에서 영상을 생성하고 있습니다.",
    "retrieving": "새 작업을 만들지 않고 기존 작업 결과만 확인하고 있습니다.",
    "downloading": "완료된 영상을 내려받고 있습니다.",
    "verifying": "영상 파일을 검증하고 안전하게 저장하고 있습니다.",
    "cancelled_locally": (
        "서버 렌더는 계속될 수 있습니다. 기존 작업 결과만 확인합니다."
    ),
    "timed_out": (
        "자동 조회 시간이 끝났습니다. 기존 작업 결과만 다시 확인합니다."
    ),
    "submission_unknown": (
        "접수 여부를 확인하고 있습니다. 실행 또는 결과 조회를 누르면 기존 요청 ID로 상태를 확인합니다."
    ),
    "failed": "작업 상태 또는 결과 수신을 확인해야 합니다.",
    "succeeded": "",
}


def _seedance_local_preview_value(value: Any = None) -> dict[str, str]:
    """Accept only the bounded original-source/loopback read-only preview pair."""
    if not isinstance(value, dict) or set(value) != {"source", "url"}:
        return {}
    source, url = value.get("source"), value.get("url")
    if (not isinstance(source, str) or not source.strip() or len(source) > 4096
            or not isinstance(url, str) or not url or len(url) > 8192
            or re.search(r"[\x00-\x1f\x7f]", source + url)
            or "\\" in url):
        return {}
    try:
        # A drive letter is a local path, not a URL scheme. File/HTTP/data/asset
        # URLs are never resolved or proxied through this optional local path.
        if urlparse(source).scheme and not re.match(r"^[A-Za-z]:[\\/]", source):
            return {}
        parsed = urlparse(url)
        host = parsed.hostname or ""
        loopback = host.casefold() == "localhost" or ipaddress.ip_address(host).is_loopback
        if (parsed.scheme not in {"http", "https"} or not loopback
                or parsed.username is not None or parsed.password is not None
                or parsed.fragment or parsed.port == 0
                or not parsed.path.startswith(("/workspace/", "/external/"))):
            return {}
    except (ValueError, TypeError):
        return {}
    return {"source": source, "url": url}


def _seedance_generation_preview_value(value: Any = None) -> dict[str, Any]:
    """Return the bounded, browser-safe runtime preview contract.

    The optional original local preview is an engine-minted loopback read URL.
    Provider URLs/bodies and browser-supplied task authority remain excluded.
    """

    source = value if isinstance(value, dict) else {}
    phase = str(source.get("phase") or "idle").strip().lower()
    if phase not in GENERATION_PREVIEW_PHASES:
        phase = "idle"

    job_id = str(source.get("job_id") or "").strip()
    if not job_id or _TASK_ID_PATTERN.fullmatch(job_id) is None:
        job_id = ""

    def bounded_nonnegative_integer(raw: Any, maximum: int) -> int:
        if not isinstance(raw, int) or isinstance(raw, bool):
            return 0
        return min(maximum, max(0, raw))

    started_at_ms = bounded_nonnegative_integer(
        source.get("started_at_ms"),
        9_999_999_999_999,
    )
    elapsed_seconds = bounded_nonnegative_integer(
        source.get("elapsed_seconds"),
        7 * 24 * 60 * 60,
    )
    media_revision = bounded_nonnegative_integer(
        source.get("media_revision"),
        2_147_483_647,
    )
    requested_action = str(source.get("action") or "none").strip().lower()
    action = (
        "refresh_existing"
        if requested_action == "refresh_existing"
        and job_id
        and phase in GENERATION_PREVIEW_REFRESH_PHASES
        else "none"
    )
    result = {
        "schema": GENERATION_PREVIEW_SCHEMA,
        "version": GENERATION_PREVIEW_VERSION,
        "phase": phase,
        "job_id": job_id,
        "started_at_ms": started_at_ms,
        "elapsed_seconds": elapsed_seconds,
        "guidance": GENERATION_PREVIEW_GUIDANCE[phase],
        "action": action,
        "has_existing_video": source.get("has_existing_video") is True,
        "media_revision": media_revision,
    }
    local_preview = _seedance_local_preview_value(source.get("local_preview"))
    if local_preview:
        result["local_preview"] = local_preview
    return result


def _seedance_refresh_command_value(value: Any = None) -> dict[str, Any]:
    """Normalize the one-shot browser command without accepting a task ID."""

    source = value if isinstance(value, dict) else {}
    action = str(source.get("action") or "").strip().lower()
    action_id = str(source.get("action_id") or "").strip()
    if (
        source.get("schema") != SEEDANCE_REFRESH_COMMAND_SCHEMA
        or source.get("version") != SEEDANCE_REFRESH_COMMAND_VERSION
        or action not in {"refresh_existing", "open_gallery", "finalize_draft", "cancel_draft_final", "refresh_draft_final_status"}
        or not action_id
        or len(action_id) > 128
        or _TASK_ID_PATTERN.fullmatch(action_id) is None
    ):
        action = ""
        action_id = ""
    issued_at_ms = source.get("issued_at_ms")
    if not isinstance(issued_at_ms, int) or isinstance(issued_at_ms, bool):
        issued_at_ms = 0
    issued_at_ms = min(9_999_999_999_999, max(0, issued_at_ms))
    result = {
        "schema": SEEDANCE_REFRESH_COMMAND_SCHEMA,
        "version": SEEDANCE_REFRESH_COMMAND_VERSION,
        "action": action,
        "action_id": action_id,
        "issued_at_ms": issued_at_ms,
    }
    if action in {"finalize_draft", "cancel_draft_final", "refresh_draft_final_status"}:
        expected = source.get("expected_draft_job_id")
        if not isinstance(expected, str) or re.fullmatch(r"job-(?:mybox-)?[0-9a-f]{32}", expected) is None:
            result.update(action="", action_id="")
        else:
            result["expected_draft_job_id"] = expected
            if action == "finalize_draft" and "final_resolution" in source:
                if source["final_resolution"] in DRAFT_FINAL_RESOLUTIONS:
                    result["final_resolution"] = source["final_resolution"]
                else:
                    result.update(action="", action_id="")
    return result


def _generated_video_origin(value: Any = None) -> dict[str, Any]:
    """Accept only an explicitly captured Shot identity, never infer one."""
    if not isinstance(value, dict):
        return {}
    channel = _seedance_uuid_text(value.get("channel_uuid"))
    shot = _seedance_uuid_text(value.get("shot_uuid"))
    instance = _seedance_uuid_text(value.get("source_node_instance_id"))
    number = value.get("number")
    name = str(value.get("name") or "").strip()
    if (not channel or not shot or not instance or type(number) is not int
            or not 1 <= number <= 5 or not name or len(name) > 128):
        return {}
    return {"channel_uuid": channel, "shot_uuid": shot, "number": number,
            "name": name, "source_node_instance_id": instance}


def _pending_render_shot(checkpoint: Mapping[str, Any]) -> dict[str, Any]:
    """An unconfirmed POST or local stop still owns its captured Shot after reopening."""
    if not checkpoint.get("task_id"):
        return {}
    stage = checkpoint.get("stage")
    status = checkpoint.get("status")
    if (stage == "local_succeeded" or status in BROKER_SUCCESS_STATUSES
            or status != "submission_unknown" and
            (checkpoint.get("terminal") or status in TERMINAL_FAILURE_STATUSES)):
        return {}
    return _generated_video_origin(checkpoint.get("generation_origin"))


def _production_shot_name(value: Any, *, allow_compact: bool = False) -> str:
    if not isinstance(value, str):
        return ""
    name = value.strip()
    separator = "_?" if allow_compact else "_"
    match = re.match(rf"^[eE]([0-9]{{3}}){separator}[sS]([0-9]{{3}})(?![0-9])", name)
    if not match or re.search(r'[<>:"|*\x7f-\x9f\ud800-\udfff]|\.$', name) or _review._public_shot_name(name) != name:
        return ""
    return f"e{match[1]}_s{match[2]}" + name[match.end():]


def _only_shot_output_name(value: Any) -> str:
    if not _production_shot_name(value, allow_compact=True):
        return ""
    with suppress(ValueError):
        return _shot_routing.hierarchy_shot_name(value)
    return ""


def _only_review_shot(value: Any) -> dict[str, str]:
    if not isinstance(value, str) or len(value) > 128 or value.endswith("."):
        return {}
    if not re.fullmatch(r'e(?!000)[0-9]{3}_?s[0-9]{3}(?![0-9])[^/\\<>:"|*?]{0,120}', value,
                        re.IGNORECASE | re.ASCII):
        return {}
    if _review._public_shot_name(value) != value or any(unicodedata.category(ch) in {"Cc", "Cf", "Cs"} for ch in value):
        return {}
    return {"kind": "only", "name": value}


def _production_shot_scope(identity: Mapping[str, Any]) -> str:
    return json.dumps([identity.get("channel_uuid", ""), identity.get("shot_uuid", "")], separators=(",", ":"))


def _generation_submission_shot(value: Any, *, production_shot_code: str = "") -> dict[str, Any]:
    """Project only the frozen creation identity, never a live selector or path.

    Titles remain optional Broker display metadata. Keep the existing public
    name exclusion rules; an unsafe/blank name falls back to its captured slot
    number without exporting a path, URL or credential-like value.
    """
    fields = {"channel_uuid", "shot_uuid", "source_node_instance_id", "number", "name"}
    if not isinstance(value, dict) or set(value) != fields:
        return {}
    if (type(value.get("number")) is not int or not 1 <= value["number"] <= 5
            or any(not isinstance(value.get(key), str)
                or not value[key]
                or _seedance_uuid_text(value[key]) != value[key]
                for key in fields - {"number", "name"})
            or not isinstance(value.get("name"), str)):
        return {}
    name = _production_shot_name(production_shot_code) or _review._public_shot_name(value["name"])
    if not name or any(0xD800 <= ord(character) <= 0xDFFF for character in name):
        name = f"Shot {value['number']}"
    return {key: (name if key == "name" else value[key]) for key in fields}


def _generated_video_source_value(value: Any = None) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    origin = _generated_video_origin(value)
    task_id = str(value.get("task_id") or "").strip()
    path = str(value.get("path") or "").strip()
    revision = value.get("result_revision")
    if (not origin or value.get("schema") != GENERATED_VIDEO_SOURCE_SCHEMA
            or value.get("version") != 1 or value.get("completed") is not True
            or not task_id or _TASK_ID_PATTERN.fullmatch(task_id) is None
            or value.get("generation_id") != task_id
            or type(revision) is not int or not 1 <= revision <= 2_147_483_647
            or not path or len(path) > 4096 or not Path(path).is_absolute()
            or str(value.get("url") or "") != path):
        return {}
    return {"schema": GENERATED_VIDEO_SOURCE_SCHEMA, "version": 1, **origin,
            "generation_id": task_id, "task_id": task_id,
            "result_revision": revision, "path": path, "url": path,
            "completed": True}


def _draft_reuse_window_seconds(profile: dict[str, Any]) -> int:
    nested = profile.get("draft")
    values = [row[key] for row, key in ((profile, "draft_reuse_window_seconds"), (nested, "reuse_window_seconds"))
              if isinstance(row, dict) and key in row]
    if any(type(value) is not int or value <= 0 or value != values[0] for value in values):
        raise _BrokerProtocolError("The Broker Draft reuse window is invalid.")
    return values[0] if values else DRAFT_SOURCE_TTL_MS // 1000


def _seedance_draft_source_value(value: Any = None) -> dict[str, Any]:
    """Retain only local job identity, project and origin; never prompt or media URLs."""
    if (not isinstance(value, dict) or not isinstance(value.get("broker_server_url"), str)
            or not value["broker_server_url"]
            or re.fullmatch(r"job-[0-9a-f]{32}", str(value.get("draft_job_id") or "")) is None):
        return {}
    try:
        project = resolve_project(value, default_legacy=False)
        if any(value.get(key) != project[key] for key in ("project_id", "project_name")):
            return {}
        origin = _broker_validated_server_url(str(value.get("broker_server_url") or ""))
    except (ValueError, TypeError, _BrokerError):
        return {}
    result = {"draft_job_id": value["draft_job_id"],
              **{key: project[key] for key in ("project_id", "project_name")}, "broker_server_url": origin}
    if "generation_origin" in value:
        generation_origin = _generated_video_origin(value.get("generation_origin"))
        owner = _seedance_uuid_text(value.get("owner_id"))
        created = value.get("created_at_ms")
        missing_creation_time = created is None and value.get("broker_expiry_required") is True
        if (not owner or not missing_creation_time and (type(created) is not int or not 0 < created < 9_999_999_999_999)
                or value.get("completed") is not True
                or (value.get("generation_origin") != {} and not generation_origin)):
            return {}
        result.update(generation_origin=generation_origin, owner_id=owner, completed=True)
        if missing_creation_time:
            result["broker_expiry_required"] = True
        else:
            result["created_at_ms"] = created
        bindings = value.get("source_bindings", {})
        if not isinstance(bindings, dict) or set(bindings) - {"image_asset", "video_picker"}:
            return {}
        if any(not _seedance_uuid_text(item) for item in bindings.values()):
            return {}
        result["source_bindings"] = dict(bindings)
    for key in ("draft_reuse_window_seconds", "expires_at"):
        if type(value.get(key)) is int and value[key] > 0:
            result[key] = value[key]
    if re.fullmatch(r"[0-9a-f]{64}", str(value.get("render_input_sha256") or "")):
        result["render_input_sha256"] = value["render_input_sha256"]
    for name in ("final_request_id", "final_job_id"):
        identifier = value.get(name)
        if identifier:
            if not isinstance(identifier, str) or _TASK_ID_PATTERN.fullmatch(identifier) is None:
                return {}
            result[name] = identifier
    if (result.get("final_request_id") or result.get("final_job_id")) and value.get("final_resolution") in DRAFT_FINAL_RESOLUTIONS:
        result["final_resolution"] = value["final_resolution"]
    jobs = value.get("final_jobs", {})
    if not isinstance(jobs, dict) or any(target not in DRAFT_FINAL_RESOLUTIONS
            or not isinstance(job, str) or re.fullmatch(r"job-[0-9a-f]{32}", job) is None
            or job == result["draft_job_id"] for target, job in jobs.items()):
        return {}
    if (len(set(jobs.values())) != len(jobs) or result.get("final_resolution") in jobs
            and result.get("final_job_id") and result["final_job_id"] != jobs[result["final_resolution"]]):
        return {}
    if jobs:
        result["final_jobs"] = dict(jobs)
    return result


def _seedance_draft_final_request_id(draft_job_id: str, resolution: str | None = None, *, version: int = 2) -> str:
    """Canonical keys used to validate Broker receipts, including saved v2 receipts."""
    if not isinstance(draft_job_id, str) or re.fullmatch(r"job-[0-9a-f]{32}", draft_job_id) is None:
        raise ValueError("Finalization requires a canonical Broker Draft task ID.")
    if resolution is None:
        return "hmb-draft-final-v1-" + draft_job_id
    if resolution not in DRAFT_FINAL_RESOLUTIONS:
        raise ValueError("Finalization requires a supported resolution.")
    if version == 1:
        return "hmb-draft-final-v1-" + draft_job_id + ("-4k" if resolution == "4k" else "")
    return f"hmb-draft-final-v2-{draft_job_id}-{resolution}"


_DRAFT_FINAL_SERVER_STATES = frozenset({"available", "source_pending", "reserved", "running",
    "completed", "consumed", "expired", "unknown", "not_draft"})
_DRAFT_FINAL_HIDDEN_STATES = frozenset({"completed", "consumed", "expired", "not_draft"})
_DRAFT_FINAL_SYNC_SECONDS = 10.0


def _draft_final_lookup_reason(error: Exception) -> str:
    status = getattr(error, "status_code", None)
    if isinstance(error, _BrokerAuthenticationError) or status == 401:
        return "브로커 로그인이 필요합니다. 원래 계정으로 연결한 뒤 Final 상태를 다시 조회하세요."
    if status in (403, 404):
        return f"이 계정으로 Draft 상태를 조회할 수 없습니다 (HTTP {status}). 원래 계정과 프로젝트를 확인하세요."
    if type(status) is int:
        return f"브로커의 Final 상태 조회가 실패했습니다 (HTTP {status}). 다시 조회하세요."
    if isinstance(error, _BrokerProtocolError):
        return "브로커 응답에서 이 Draft의 작업과 해상도별 상태를 확인할 수 없습니다. 다시 조회하세요."
    return "브로커의 Final 상태 조회가 완료되지 않았습니다. 연결을 확인하고 다시 조회하세요."


def _seedance_draft_final_state_value(value: Any, source: dict[str, Any], *, resolution: str | None = None,
                                      scalar_target: bool = False) -> dict[str, Any]:
    """Keep only the authenticated, exact-source advisory projection."""
    required = {"schema", "state_schema", "state", "is_draft", "eligible", "consumed", "source_task_id",
                "checked_at", "expires_at", "owner_user_id", "project_id", "project_name",
                "child_task_id", "child_status", "idempotency_key"}
    if (not isinstance(value, dict) or not required.issubset(value)
            or value.get("schema") != "hmb-review-draft-final-v1"
            or value.get("state_schema") != "hmb-draft-final-state-v1"
            or value.get("source_task_id") != source["draft_job_id"]
            or resolution is not None and value.get("resolution", None if scalar_target else resolution) != resolution
            or not isinstance(value.get("state"), str) or value["state"] not in _DRAFT_FINAL_SERVER_STATES
            or type(value.get("is_draft")) is not bool
            or type(value.get("eligible")) is not bool
            or value.get("consumed") is not None and type(value["consumed"]) is not bool
            or type(value.get("checked_at")) is not int or value["checked_at"] <= 0
            or abs(time.time() - value["checked_at"]) > 300
            or type(value.get("owner_user_id")) is not int or value["owner_user_id"] <= 0
            or value.get("idempotency_key") != _seedance_draft_final_request_id(
                source["draft_job_id"], resolution, version=1 if scalar_target else 2)
            or any(value.get(key) != source[key] for key in ("project_id", "project_name"))):
        raise _BrokerProtocolError("Broker returned an invalid Draft Final state.")
    child = value.get("child_task_id")
    child_status = value.get("child_status")
    expires = value.get("expires_at")
    if (child is not None and (not isinstance(child, str) or child == source["draft_job_id"]
                              or re.fullmatch(r"job-[0-9a-f]{32}", child) is None)
            or child_status is not None and (not isinstance(child_status, str) or len(child_status) > 64
                or re.fullmatch(r"[A-Za-z0-9_-]+", child_status) is None)
            or expires is not None and (type(expires) is not int or expires <= 0)
            or child is None and child_status is not None
            or value["eligible"] != (value["state"] == "available")
            or value["eligible"] and (value.get("is_draft") is not True
                or value.get("consumed") is not False or child is not None
                or expires is None or expires <= max(value["checked_at"], time.time()))
            or value["state"] in {"reserved", "running", "completed", "consumed"}
                and (value.get("is_draft") is not True or value.get("consumed") is not True
                     or child is None or child_status is None)
            or value["state"] == "unknown" and value.get("consumed") is not None):
        raise _BrokerProtocolError("Broker returned an inconsistent Draft Final state.")
    result = {key: value.get(key) for key in ("state", "eligible", "consumed", "source_task_id",
        "checked_at", "expires_at", "owner_user_id", "project_id", "project_name",
        "child_task_id", "child_status", "idempotency_key")}
    if "stock_request_required" in value or "stock_draft_source" in value:
        stock_source = value.get("stock_draft_source")
        if (value.get("stock_request_required") is not True or not result["eligible"]
                or not isinstance(stock_source, dict)
                or set(stock_source) != {"broker_job_id", "provider_draft_id", "project_id", "expires_at", "route"}
                or stock_source["route"] != "ark"
                or stock_source["broker_job_id"] != source["draft_job_id"]
                or stock_source["project_id"] != source["project_id"]
                or type(stock_source["expires_at"]) is not int or stock_source["expires_at"] != expires
                or not isinstance(stock_source["provider_draft_id"], str)
                or re.fullmatch(r"cgt-[0-9]{14}-[a-z0-9]{2,30}", stock_source["provider_draft_id"]) is None):
            raise _BrokerProtocolError("Broker returned an invalid Stock Draft source binding.")
        result["stock_draft_source"] = dict(stock_source)
    if "finals_by_resolution" in value:
        entries = value["finals_by_resolution"]
        if resolution is not None or not isinstance(entries, dict) or set(entries) != set(DRAFT_FINAL_RESOLUTIONS):
            raise _BrokerProtocolError("Invalid resolution-scoped Draft Final response.")
        scoped = {target: _seedance_draft_final_state_value(row, source, resolution=target)
                  for target, row in entries.items()}
        return _draft_final_scoped_state(result, scoped)
    return result


def _draft_final_scoped_state(parent: dict[str, Any], rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    children = [row["child_task_id"] for row in rows.values() if row["child_task_id"]]
    if any(row["expires_at"] != parent["expires_at"] for row in rows.values()):
        raise _BrokerProtocolError("Draft Final targets disagree about the source expiration.")
    if (len(children) != len(set(children))
            or any(row["owner_user_id"] != parent["owner_user_id"] for row in rows.values())):
        raise _BrokerProtocolError("Draft Final target ownership or child identity changed.")
    available_sources = [row.get("stock_draft_source") for row in rows.values() if row["eligible"]]
    if available_sources and any(source != available_sources[0] for source in available_sources[1:]):
        raise _BrokerProtocolError("The Stock Draft source changed between resolution checks.")
    return {**parent, "finals_by_resolution": rows}


def _draft_final_target_state(state: dict[str, Any], resolution: str) -> dict[str, Any]:
    scoped = state.get("finals_by_resolution")
    if scoped is None:
        return state
    if (state.get("state") in {"source_pending", "not_draft", "expired", "unknown", "unavailable", "running", "reserved"}
            or any(row["state"] in {"reserved", "running", "unknown", "not_draft", "source_pending"} for row in scoped.values())):
        return {}
    return scoped.get(resolution, {})


def _draft_final_settled(state: dict[str, Any]) -> bool:
    scoped = state.get("finals_by_resolution")
    if scoped:
        return all(row["state"] in _DRAFT_FINAL_HIDDEN_STATES for row in scoped.values())
    return state.get("state") in _DRAFT_FINAL_HIDDEN_STATES


class _SeedanceDraftOutputDestination:
    """A distinct no-overwrite video path for each explicit paid Draft action."""
    _existing_file_policy = ExistingFilePolicy.FAIL
    _append = False
    _create_parents = True

    def __init__(self, location: str) -> None:
        self.location = location

    def resolve(self) -> str:
        return self.location


class _SeedanceResolvedOutputDestination:
    """Freeze the effective save path while retaining the SDK file policy."""

    def __init__(self, destination: Any, location: str, *, use_resolved_name: bool = False) -> None:
        self._destination = destination
        self.location = location
        self._use_resolved_name = use_resolved_name

    def resolve(self) -> str:
        return self.location

    def __getattr__(self, name: str) -> Any:
        if name == "_file" and self._use_resolved_name:
            return None
        return getattr(self._destination, name)


def _seedance_recovery_value(value: Any = None) -> dict[str, Any]:
    """Normalize the durable, non-sensitive same-task recovery checkpoint."""

    source = value if isinstance(value, dict) else {}
    task_id = str(source.get("task_id") or "").strip()
    if not task_id or _TASK_ID_PATTERN.fullmatch(task_id) is None:
        task_id = ""
    identity = str(source.get("task_identity") or "").strip().lower()
    if identity not in {"client_request", "broker_task"} or not task_id:
        identity = ""
    status = str(source.get("status") or "").strip().lower().replace("-", "_")
    allowed_statuses = (
        BROKER_ACTIVE_STATUSES
        | BROKER_SUCCESS_STATUSES
        | BROKER_FAILURE_STATUSES
        | BROKER_CANCELLED_STATUSES
        | BROKER_EXPIRED_STATUSES
        | LOCAL_PRE_SUBMISSION_STATUSES
        | {
            "",
            "submitting",
            "resuming",
            "retrieving",
            "downloading",
            "verifying",
            "cancelled_locally",
            "timed_out",
            "submission_unknown",
            "succeeded",
            "failed",
        }
    )
    if status not in allowed_statuses or not task_id:
        status = ""
    stage = str(source.get("stage") or "").strip().lower()
    if stage not in SEEDANCE_RECOVERY_STAGES or not task_id:
        stage = ""
    model_id = str(source.get("model_id") or "").strip()
    if model_id not in MODEL_DISPLAY_NAME_BY_ID and model_id not in RETIRED_SEEDANCE_MODEL_VALUES:
        model_id = ""
    output_format = str(source.get("output_format") or "").strip().lower()
    if output_format not in OUTPUT_FORMAT_CHOICES:
        output_format = ""
    output_file = str(source.get("output_file") or "").strip()
    if (
        len(output_file) > 4096
        or output_file.lower().startswith(("http://", "https://", "data:"))
    ):
        output_file = ""
    broker_server_url = ""
    if task_id:
        try:
            # Saved workflows predating per-node Broker selection belong to
            # the historical fixed endpoint. If an environment override is
            # active, their origin is unknowable and recovery fails closed.
            if "broker_server_url" in source:
                explicit_origin = str(source.get("broker_server_url") or "")
                broker_server_url = (
                    _broker_validated_server_url(explicit_origin)
                    if explicit_origin else ""
                )
            elif os.environ.get("HMB_AI_BROKER_URL", AI_BROKER_INTERNAL_ORIGIN).rstrip("/") == AI_BROKER_INTERNAL_ORIGIN:
                broker_server_url = AI_BROKER_INTERNAL_ORIGIN
        except _BrokerError:
            # A corrupt explicit origin must not silently redirect a paid
            # task to the current node setting or another server.
            broker_server_url = ""

    def bounded_integer(raw: Any, maximum: int) -> int:
        if not isinstance(raw, int) or isinstance(raw, bool):
            return 0
        return min(maximum, max(0, raw))

    checkpoint = {
        "schema": SEEDANCE_RECOVERY_SCHEMA,
        "version": SEEDANCE_RECOVERY_VERSION,
        "journal_id": _seedance_uuid_text(source.get("journal_id")),
        "revision": bounded_integer(source.get("revision"), 2_147_483_647),
        "stage": stage,
        "task_id": task_id,
        "task_identity": identity,
        "status": status,
        "terminal": source.get("terminal") is True,
        "updated_at_ms": bounded_integer(
            source.get("updated_at_ms"), 9_999_999_999_999
        ),
        "model_id": model_id,
        "output_format": output_format,
        "return_last_frame": source.get("return_last_frame") is True,
        "output_file": output_file,
        "broker_server_url": broker_server_url,
        "generation_origin": _generated_video_origin(source.get("generation_origin")) if task_id else {},
        "reference_lease_id": _reference_leases.lease_id(source.get("reference_lease_id")) if task_id else "",
    }
    diagnostic = source.get("terminal_diagnostic")
    if (stage == "terminal" and identity == "broker_task" and checkpoint["terminal"]
            and status in TERMINAL_FAILURE_STATUSES and isinstance(diagnostic, dict)):
        safe_detail = _broker_safe_error_text(diagnostic.get("error_details"))
        raw_code = diagnostic.get("error_code")
        safe_code = raw_code if isinstance(raw_code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", raw_code) else ""
        terminal_diagnostic = {key: value for key, value in (
            ("error_details", safe_detail), ("error_code", safe_code)) if value}
        if terminal_diagnostic:
            checkpoint["terminal_diagnostic"] = terminal_diagnostic
    if task_id and re.fullmatch(r"[0-9a-f]{64}", str(source.get("render_input_sha256") or "")):
        checkpoint["render_input_sha256"] = source["render_input_sha256"]
    if source.get("draft_action") in {DRAFT_ACTION_PREVIEW, DRAFT_ACTION_FINAL}:
        checkpoint["draft_action"] = source["draft_action"]
        if source["draft_action"] == DRAFT_ACTION_FINAL and source.get("draft_final_resolution") in DRAFT_FINAL_RESOLUTIONS:
            checkpoint["draft_final_resolution"] = source["draft_final_resolution"]
        try:
            checkpoint["draft_project"] = resolve_project(source.get("draft_project"), default_legacy=False)
        except (ValueError, TypeError):
            checkpoint["draft_project"] = {}
        bindings = source.get("draft_source_bindings")
        if isinstance(bindings, dict) and not set(bindings) - {"image_asset", "video_picker"} and all(_seedance_uuid_text(item) for item in bindings.values()):
            checkpoint["draft_source_bindings"] = dict(bindings)
        started = source.get("draft_started_at_ms")
        if type(started) is int and 0 < started < 9_999_999_999_999:
            checkpoint["draft_started_at_ms"] = started
        window = source.get("draft_reuse_window_seconds")
        if type(window) is int and window > 0:
            checkpoint["draft_reuse_window_seconds"] = window
    if task_id and source.get("queue_only_headers"):
        import _hmb_queue_admission as queue
        checkpoint["queue_only_headers"] = queue.identity(source["queue_only_headers"])
    draft_source = _seedance_draft_source_value(source.get("draft_source"))
    if draft_source:
        checkpoint["draft_source"] = draft_source
    if task_id and source.get("shot_hierarchy"):
        try:
            hierarchy = _shot_routing.normalize_shot_hierarchy(source["shot_hierarchy"])
            origin = checkpoint["generation_origin"]
            if (hierarchy["channel_uuid"] == origin.get("channel_uuid")
                    and _shot_routing.hierarchy_derived_names(hierarchy).get(origin.get("shot_uuid")) == origin.get("name")):
                checkpoint["shot_hierarchy"] = hierarchy
        except (ValueError, TypeError, KeyError):
            # Optional management data cannot discard an existing paid Task.
            pass
    return checkpoint


def _workflow_checkpoint_lock() -> asyncio.Lock:
    """Coordinate local checkpoint writes without touching host workflow saves."""

    loop = asyncio.get_running_loop()
    with _WORKFLOW_CHECKPOINT_LOCKS_GUARD:
        lock = _WORKFLOW_CHECKPOINT_LOCKS.get(loop)
        if lock is None:
            lock = asyncio.Lock()
            _WORKFLOW_CHECKPOINT_LOCKS[loop] = lock
        return lock


def _seedance_uuid_text(value: Any) -> str:
    text = str(value or "").strip().casefold()
    return text if re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
        text,
    ) else ""


def _seedance_recovery_journal_path(journal_id: str) -> Path:
    identity = _seedance_uuid_text(journal_id)
    if not identity:
        raise ValueError("The local recovery journal identity is missing.")
    root = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
    return root / "HMB_GP_Production" / "generation-recovery" / f"{identity}.json"


def _write_seedance_recovery_journal(checkpoint: dict[str, Any]) -> None:
    """Atomically persist task metadata only, never a workflow, prompt or key."""
    checkpoint = _seedance_recovery_value(checkpoint)
    path = _seedance_recovery_journal_path(checkpoint["journal_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.stem}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(checkpoint, stream, ensure_ascii=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        with suppress(FileNotFoundError):
            temporary.unlink()


def _seedance_widget_catalog(value: Any) -> dict[str, Any]:
    """Normalize the bounded backend catalog exposed to the custom widget."""

    if not isinstance(value, dict) or set(value) != {
        "schema", "version", "publisher_instance_uuid", "channel_uuid",
        "generation", "metadata_sha256", "shots",
    }:
        return {}
    publisher = _seedance_uuid_text(value.get("publisher_instance_uuid"))
    channel = _seedance_uuid_text(value.get("channel_uuid"))
    generation = value.get("generation")
    metadata_sha256 = str(value.get("metadata_sha256") or "").strip().casefold()
    if (
        value.get("schema") != "hmb-shot-routing-catalog"
        or value.get("version") != 1
        or not publisher
        or not channel
        or not isinstance(generation, int)
        or isinstance(generation, bool)
        or generation < 1
        or re.fullmatch(r"[0-9a-f]{64}", metadata_sha256) is None
        or not isinstance(value.get("shots"), list)
        or not 1 <= len(value["shots"]) <= SHOT_ROUTING_MAX_SHOTS
    ):
        return {}
    shots: list[dict[str, Any]] = []
    shot_ids: set[str] = set()
    numbers: set[int] = set()
    for raw in value["shots"]:
        if not isinstance(raw, dict) or set(raw) != {
            "shot_uuid", "number", "name", "revision",
        }:
            return {}
        shot_uuid = _seedance_uuid_text(raw.get("shot_uuid"))
        number = raw.get("number")
        revision = raw.get("revision")
        name = " ".join(str(raw.get("name") or "").split())
        if (
            not shot_uuid
            or shot_uuid in shot_ids
            or not isinstance(number, int)
            or isinstance(number, bool)
            or not 1 <= number <= SHOT_ROUTING_MAX_SHOTS
            or number in numbers
            or not isinstance(raw.get("name"), str)
            or raw.get("name") != name
            or not name
            or len(name) > 128
            or not isinstance(revision, int)
            or isinstance(revision, bool)
            or revision < 0
        ):
            return {}
        shot_ids.add(shot_uuid)
        numbers.add(number)
        shots.append({
            "shot_uuid": shot_uuid,
            "number": number,
            "name": name,
            "revision": revision,
        })
    shots.sort(key=lambda item: (item["number"], item["shot_uuid"]))
    return {
        "schema": "hmb-shot-routing-catalog",
        "version": 1,
        "publisher_instance_uuid": publisher,
        "channel_uuid": channel,
        "generation": generation,
        "metadata_sha256": metadata_sha256,
        "shots": shots,
    }


def _seedance_widget_value(
    shot: Any = None,
    shot_catalog: Any = None,
    generation: Any = None,
    remote_prompt_route: Any = None,
    draft: Any = None,
) -> dict[str, Any]:
    """Build the sole backend-authoritative Seedance custom-widget value."""

    catalog = _seedance_widget_catalog(shot_catalog)
    raw_shot = shot if isinstance(shot, dict) else {}
    requested_channel = _seedance_uuid_text(raw_shot.get("channel_uuid"))
    requested_uuid = _seedance_uuid_text(raw_shot.get("shot_uuid"))
    selected = None
    if catalog and requested_channel == catalog["channel_uuid"] and requested_uuid:
        selected = next(
            (item for item in catalog["shots"] if item["shot_uuid"] == requested_uuid),
            None,
        )
    shot_value = {
        "channel_uuid": catalog["channel_uuid"] if selected else "",
        "shot_uuid": selected["shot_uuid"] if selected else "",
        "number": selected["number"] if selected else 1,
        "name": selected["name"] if selected else SHOT_ONLY_LABEL,
    }
    return {
        "schema": "hmb-seedance-shot-ui",
        "schema_version": 2,
        "shot_catalog": catalog,
        "shot": shot_value,
        "generation": _seedance_generation_preview_value(generation),
        "draft": _seedance_draft_ui_value(draft),
        "remote_prompt_route": _seedance_remote_prompt_route_value(
            remote_prompt_route
        ),
    }


def _seedance_draft_ui_value(value: Any = None) -> dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    return {"visible": source.get("visible") is True,
            **({"render_completed": True} if source.get("render_completed") is True else {}),
            "run_locked": source.get("run_locked") is True,
            "action": source.get("action") if source.get("action") in DRAFT_ACTION_CHOICES else DRAFT_ACTION_OFF,
            "preview_available": source.get("preview_available") is True,
            "final_available": source.get("final_available") is True,
            "job_id": str(source.get("job_id") or "")[:128],
            "effective_resolution": str(source.get("effective_resolution") or "")[:16],
            "busy": source.get("busy") is True,
            "final_busy": source.get("final_busy") is True,
            "active_action": source.get("active_action") if source.get("active_action") in DRAFT_ACTION_CHOICES else DRAFT_ACTION_OFF,
            "cancel_available": source.get("cancel_available") is True,
            "active_job_id": str(source.get("active_job_id") or "")[:128],
            "reason": str(source.get("reason") or "")[:400],
            **({"source_completed": source["source_completed"]} if type(source.get("source_completed")) is bool else {}),
            **({"finals_by_resolution": {key: state for key, state in source["finals_by_resolution"].items()
                                         if key in DRAFT_FINAL_RESOLUTIONS and isinstance(state, str)
                                         and state in _DRAFT_FINAL_SERVER_STATES}}
               if isinstance(source.get("finals_by_resolution"), dict) else {}),
            **({"final_resolution": source["final_resolution"]} if source.get("final_resolution") in DRAFT_FINAL_RESOLUTIONS else {}),
            **({"final_state": str(source.get("final_state") or "")[:32],
                "final_visible": source.get("final_visible") is True,
                "final_task_id": str(source.get("final_task_id") or "")[:128]}
               if "final_state" in source else {})}


def _seedance_remote_prompt_route_value(value: Any = None) -> dict[str, Any]:
    """Normalize the UI-only descriptor for one managed public prompt edge.

    This descriptor never carries prompt text and never grants execution
    authority.  The retained-mode connection remains the sole source of truth;
    the widget uses these bounded endpoint names only to hide that exact edge
    line while the host keeps both public ports visibly connected.
    """

    disconnected = {
        "schema": "hmb-seedance-remote-prompt-route",
        "version": 1,
        "connected": False,
        "source_node_name": "",
        "previous_source_node_name": "",
        "target_node_name": "",
        "previous_target_node_name": "",
        "source_parameter": "output",
        "target_parameter": "prompt",
    }
    if not isinstance(value, dict) or value.get("connected") is not True:
        return disconnected
    source_name = value.get("source_node_name")
    previous_source_name = value.get("previous_source_node_name", "")
    target_name = value.get("target_node_name")
    previous_target_name = value.get("previous_target_node_name", "")
    if (
        not isinstance(source_name, str)
        or not isinstance(previous_source_name, str)
        or not isinstance(target_name, str)
        or not isinstance(previous_target_name, str)
    ):
        return disconnected
    source_name = source_name.strip()
    previous_source_name = previous_source_name.strip()
    target_name = target_name.strip()
    previous_target_name = previous_target_name.strip()
    if (
        not source_name
        or not target_name
        or len(source_name) > 512
        or len(previous_source_name) > 512
        or len(target_name) > 512
        or len(previous_target_name) > 512
        or any(
            ord(character) < 32
            for character in (
                source_name
                + previous_source_name
                + target_name
                + previous_target_name
            )
        )
    ):
        return disconnected
    return {
        **disconnected,
        "connected": True,
        "source_node_name": source_name,
        "previous_source_node_name": (
            previous_source_name
            if previous_source_name != source_name
            else ""
        ),
        "target_node_name": target_name,
        "previous_target_node_name": (
            previous_target_name
            if previous_target_name != target_name
            else ""
        ),
    }


def _merge_seedance_remote_prompt_route_aliases(
    current: Any,
    discovered: Any,
) -> dict[str, Any]:
    """Retain one reset-era alias for each exact public edge endpoint.

    Griptape resets a node through a temporary replacement name and then
    renames that same object back to the original name. React Flow may retain
    temporary endpoint names in the edge ``data-id`` while publishing final
    names in its aria label. Both proven names for each endpoint therefore
    describe the same retained edge during this bounded transition; prompt
    execution authority still comes only from the real connection.
    """

    current_route = _seedance_remote_prompt_route_value(current)
    next_route = _seedance_remote_prompt_route_value(discovered)
    if not next_route["connected"] or not current_route["connected"]:
        return next_route

    def previous_alias(
        current_name: str,
        current_previous_name: str,
        next_name: str,
        next_previous_name: str,
    ) -> str:
        if next_previous_name and next_previous_name != next_name:
            return next_previous_name
        return next(
            (
                name
                for name in (current_name, current_previous_name)
                if name and name != next_name
            ),
            "",
        )

    previous_source_name = previous_alias(
        current_route["source_node_name"],
        current_route["previous_source_node_name"],
        next_route["source_node_name"],
        next_route["previous_source_node_name"],
    )
    previous_target_name = previous_alias(
        current_route["target_node_name"],
        current_route["previous_target_node_name"],
        next_route["target_node_name"],
        next_route["previous_target_node_name"],
    )
    return _seedance_remote_prompt_route_value(
        {
            **next_route,
            "previous_source_node_name": previous_source_name,
            "previous_target_node_name": previous_target_name,
        }
    )

IMAGE_MIME_BY_SUFFIX = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".gif": "image/gif",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".heic": "image/heic",
    ".heif": "image/heif",
}
AUDIO_MIME_BY_SUFFIX = {
    ".mp3": "audio/mp3",
    ".wav": "audio/wav",
}
ALLOWED_IMAGE_MIMES = frozenset(IMAGE_MIME_BY_SUFFIX.values())
ALLOWED_AUDIO_MIMES = frozenset(AUDIO_MIME_BY_SUFFIX.values())
AUDIO_MIME_ALIASES = {
    "audio/mpeg": "audio/mp3",
    "audio/x-mp3": "audio/mp3",
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/vnd.wave": "audio/wav",
}

_BROKER_PUBLIC_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_TOS_BUCKET_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")

_TOS_RPC_BYTES = 32 * 1024
_TOS_RUNTIME_REQUIREMENT = "tos==2.9.2"
_TOS_HELPER_SOURCE = r'''
import contextlib, hashlib, importlib, importlib.metadata, importlib.util, json, logging, re, sys
from pathlib import Path
from urllib.parse import urlparse

protocol = sys.stdout
class DiscardOutput:
    def write(self, value):
        return len(value)
    def flush(self):
        pass
sys.stdout = DiscardOutput()
logging.disable(logging.CRITICAL)
client = None
request = {}
reply = {"version": 1, "ok": False}

def existing_blob(client, bucket, key, size, digest):
    # A missing object is the only negative lookup that permits an upload.
    try:
        head = client.head_object(bucket, key)
        if head.content_length != size:
            return False
        body = client.get_object(bucket, key, if_match=head.etag or None)
    except Exception as error:
        if getattr(error, "status_code", None) == 404:
            return None
        raise
    sha = hashlib.sha256()
    count = 0
    for chunk in body:
        count += len(chunk)
        if count > size:
            raise ValueError("reference object changed while verifying")
        sha.update(chunk)
    return count == size and sha.hexdigest() == digest

def reuse_or_create_blob(client, bucket, key, path, content_type, size, digest):
    same = existing_blob(client, bucket, key, size, digest)
    if same is True:
        return key, "reused"
    if same is False:
        raise ValueError("content-addressed object conflict")

    tokens = {None}
    token = None
    while True:
        page = client.list_objects_type2(bucket, prefix="griptape-references/",
                                        continuation_token=token, max_keys=1000, list_only_once=True)
        for item in page.contents:
            if (item.key != key and item.size == size
                    and re.fullmatch(r"griptape-references/[0-9a-f]{32}\.[a-z0-9]{1,12}", item.key)
                    and existing_blob(client, bucket, item.key, size, digest)):
                return item.key, "reused"
        if not page.is_truncated:
            break
        token = page.next_continuation_token
        if not token or token in tokens or len(tokens) >= 100:
            raise ValueError("incomplete reference object listing")
        tokens.add(token)

    if not path.is_file() or path.stat().st_size != size:
        raise ValueError("file")
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise ValueError("file changed after media preparation")
    try:
        response = client.put_object_from_file(bucket, key, str(path), content_type=content_type,
                                               content_length=size, content_sha256=digest, forbid_overwrite=True)
    except Exception as error:
        if getattr(error, "status_code", None) in (409, 412) and existing_blob(client, bucket, key, size, digest):
            return key, "reused"
        raise
    if not 200 <= int(response.status_code) < 300:
        raise ValueError("upload")
    return key, "created"

try:
    raw = sys.stdin.buffer.read(32769)
    if len(raw) > 32768:
        raise ValueError("request")
    request = json.loads(raw)
    if not isinstance(request, dict) or type(request.get("version")) is not int or request.get("version") != 1:
        raise ValueError("protocol")
    root = Path(request["runtime_root"]).resolve(strict=True)
    if Path(sys.prefix).resolve() != root or sys.prefix == sys.base_prefix or sys.version_info[:2] != (3, 12):
        raise ValueError("environment")
    for name, version in (("tos", "2.9.2"), ("wrapt", "1.16.0")):
        if importlib.metadata.version(name) != version:
            raise ValueError("dependency")
        spec = importlib.util.find_spec(name)
        Path(spec.origin).resolve(strict=True).relative_to(root)
    if request.get("operation") == "probe":
        importlib.import_module("tos")
        importlib.import_module("wrapt")
        reply = {"version": 1, "ok": True, "runtime_root": str(root),
                 "python": sys.version.split()[0], "tos_version": "2.9.2",
                 "wrapt_version": "1.16.0", "isolated": True}
    else:
        auth = request["auth"]
        if not isinstance(auth, dict) or any(not isinstance(auth.get(k), str) or not 0 < len(auth[k]) <= 4096 for k in ("ak", "sk", "endpoint", "region")):
            raise ValueError("auth")
        endpoint = urlparse("https://" + auth["endpoint"])
        if (not re.fullmatch(r"tos(?:-[a-z0-9]+)+\.volces\.com", auth["endpoint"])
                or endpoint.netloc != auth["endpoint"] or endpoint.path or endpoint.query or endpoint.fragment):
            raise ValueError("endpoint")
        bucket, key = request["bucket"], request["key"]
        if (not isinstance(bucket, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", bucket)
                or not isinstance(key, str) or not re.fullmatch(r"griptape-references/[0-9a-f]{32}\.[a-z0-9]{1,12}", key)):
            raise ValueError("object")
        operation = request["operation"]
        if operation not in {"put", "reuse_or_create", "presign", "delete"}:
            raise ValueError("operation")
        tos_module = importlib.import_module("tos")
        client = tos_module.TosClientV2(auth["ak"], auth["sk"], auth["endpoint"], auth["region"],
            connection_time=10, socket_timeout=30, max_retry_count=0)
        if operation in {"put", "reuse_or_create"}:
            path = Path(request["path"]).resolve(strict=True)
            if not path.is_file() or not 0 < path.stat().st_size <= 1073741824:
                raise ValueError("file")
            content_type = request["content_type"]
            if not isinstance(content_type, str) or not re.fullmatch(r"[a-zA-Z0-9.+-]+/[a-zA-Z0-9.+-]+", content_type):
                raise ValueError("content_type")
            if operation == "reuse_or_create":
                size, digest = request["size"], request["sha256"]
                if (type(size) is not int or not 0 < size <= 1073741824 or not isinstance(digest, str)
                        or not re.fullmatch(r"[0-9a-f]{64}", digest)
                        or not key.startswith(f"griptape-references/{digest[:32]}.")):
                    raise ValueError("reference proof")
                selected, disposition = reuse_or_create_blob(client, bucket, key, path, content_type, size, digest)
                reply = {"version": 1, "ok": True, "object_key": selected, "disposition": disposition}
            else:
                response = client.put_object_from_file(bucket, key, str(path), content_type=content_type)
                status = int(getattr(response, "status_code", 200) or 200)
                if not 200 <= status < 300:
                    raise ValueError("upload")
                reply = {"version": 1, "ok": True, "status_code": status}
        elif operation == "presign":
            expires = request["expires"]
            if type(expires) is not int or not 3600 <= expires <= 2592000:
                raise ValueError("expires")
            response = client.pre_signed_url(tos_module.HttpMethodType.Http_Method_Get, bucket, key, expires=expires)
            value = str(getattr(response, "signed_url", "") or "").strip()
            parsed = urlparse(value)
            if (not 0 < len(value) <= 16384 or parsed.scheme != "https" or not parsed.hostname
                    or parsed.username or parsed.password or parsed.fragment):
                raise ValueError("signed_url")
            reply = {"version": 1, "ok": True, "signed_url": value}
        else:
            client.delete_object(bucket, key)
            reply = {"version": 1, "ok": True}
except BaseException:
    reply = {"version": 1, "ok": False}
    # A failed put may have reached storage even when its response was lost.
    if client is not None and isinstance(request, dict) and request.get("operation") == "put":
        with contextlib.suppress(Exception):
            client.delete_object(request["bucket"], request["key"])
finally:
    if client is not None:
        with contextlib.suppress(Exception):
            client.close()
    encoded = json.dumps(reply, ensure_ascii=True, separators=(",", ":"))
    protocol.write(encoded if len(encoded) <= 32768 else '{"version":1,"ok":false}')
    protocol.flush()
'''


def _isolated_tos_runtime_python() -> Path:
    """Return only the dedicated, non-system-site-packages TOS environment."""
    try:
        library_root = _THIS_DIR.resolve(strict=True)
        runtime = (library_root / ".venv-tos").resolve(strict=True)
        runtime.relative_to(library_root)
        configuration = runtime / "pyvenv.cfg"
        if configuration.stat().st_size > 16384:
            raise ValueError("TOS runtime configuration is oversized")
        data = configuration.read_text(encoding="utf-8")
        isolation = re.findall(r"(?im)^include-system-site-packages\s*=\s*([^\r\n]+)", data)
        if [value.strip().lower() for value in isolation] != ["false"]:
            raise ValueError("TOS runtime must be isolated")
        # A normal POSIX venv interpreter is a symlink to its base Python.
        # Invoke the venv entry path so Python reads this environment's cfg;
        # the child verifies its actual sys.prefix before reading credentials.
        python = runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        python.parent.resolve(strict=True).relative_to(runtime)
        if not python.is_file():
            raise ValueError("TOS runtime interpreter is missing")
        return python
    except (OSError, ValueError, RuntimeError):
        raise RuntimeError(
            "The isolated Volcengine TOS runtime is not ready. Automatic preparation may still be running; "
            "retry after it finishes or restart Griptape to complete the guarded setup. "
            "The HMB installer -PrepareTosRuntime option can also prepare .venv-tos. "
            "No TOS upload or render was submitted."
        ) from None


@dataclass
class _IsolatedTOSResponse:
    status_code: int = 200
    signed_url: str = ""


class _IsolatedTOSModule:
    class HttpMethodType:
        Http_Method_Get = "GET"


class _IsolatedTOSClient:
    """One bounded stdio child per operation; no TOS import in the engine."""

    def __init__(self, python: Path, auth: dict[str, str], *, is_live: Any) -> None:
        self._python = python
        self._runtime_root = python.parent.parent
        self._auth = dict(auth)
        self._is_live = is_live
        self._lock = threading.RLock()
        self._closed = False

    def _request(self, operation: str, bucket: str, key: str, **arguments: Any) -> dict[str, Any]:
        with self._lock:
            if self._closed or operation != "delete" and not self._is_live():
                raise RuntimeError("TOS media preparation was cancelled; no render was submitted.")
            request = {"version": 1, "runtime_root": str(self._runtime_root), "auth": self._auth,
                       "operation": operation, "bucket": bucket, "key": key, **arguments}
            raw = json.dumps(request, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
            if len(raw) > _TOS_RPC_BYTES:
                raise RuntimeError("TOS helper request exceeds its bounded contract.")
            # Proxy variables and unrelated API credentials must not reach this
            # process. The selected TOS credentials travel only through stdin.
            environment = {name: os.environ[name] for name in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP") if name in os.environ}
            process = None
            try:
                process = subprocess.Popen(
                    [str(self._python), "-I", "-B", "-c", _TOS_HELPER_SOURCE],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    cwd=str(self._runtime_root), env=environment, close_fds=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                deadline = time.monotonic() + (300.0 if operation == "reuse_or_create" else 180.0 if operation == "put" else 45.0)
                first = True
                while True:
                    if time.monotonic() >= deadline or operation != "delete" and not self._is_live():
                        raise RuntimeError("TOS helper timed out or media preparation was cancelled.")
                    try:
                        output, _unused = process.communicate(input=raw if first else None, timeout=0.1)
                        break
                    except subprocess.TimeoutExpired:
                        first = False
                if operation != "delete" and not self._is_live():
                    raise RuntimeError("TOS media preparation was cancelled.")
                if process.returncode != 0 or len(output) > _TOS_RPC_BYTES:
                    raise ValueError("TOS helper response")
                result = json.loads(output)
                if (not isinstance(result, dict) or type(result.get("version")) is not int or result.get("version") != 1
                        or result.get("ok") is not True):
                    raise ValueError("TOS helper operation failed")
                return result
            except Exception:
                # Never propagate SDK stderr, credentials or signed URLs in an
                # exception chain owned by the native editor.
                raise RuntimeError("The isolated TOS operation failed or was cancelled. Check its runtime and storage settings.") from None
            finally:
                if process is not None and process.poll() is None:
                    with suppress(Exception):
                        process.kill()
                    with suppress(Exception):
                        process.communicate(timeout=2.0)

    def put_object_from_file(self, bucket: str, key: str, path: str, *, content_type: str) -> _IsolatedTOSResponse:
        try:
            result = self._request("put", bucket, key, path=path, content_type=content_type)
            return _IsolatedTOSResponse(status_code=int(result.get("status_code", 200)))
        except Exception:
            with suppress(Exception):
                self.delete_object(bucket, key)
            raise

    def pre_signed_url(self, method: Any, bucket: str, key: str, *, expires: int) -> _IsolatedTOSResponse:
        if method != "GET":
            raise ValueError("TOS media signing supports only GET.")
        result = self._request("presign", bucket, key, expires=expires)
        value = result.get("signed_url")
        parsed = urlparse(value) if isinstance(value, str) else None
        if (parsed is None or len(value) > 16384 or parsed.scheme != "https" or not parsed.hostname
                or parsed.username or parsed.password or parsed.fragment):
            raise RuntimeError("TOS did not return a signed HTTPS URL.")
        return _IsolatedTOSResponse(signed_url=value)

    def reuse_or_create_object(self, bucket: str, key: str, path: str, *, content_type: str, size: int, digest: str) -> str:
        result = self._request("reuse_or_create", bucket, key, path=path, content_type=content_type, size=size, sha256=digest)
        selected = result.get("object_key")
        if (not isinstance(selected, str)
                or not re.fullmatch(r"griptape-references/[0-9a-f]{32}\.[a-z0-9]{1,12}", selected)
                or result.get("disposition") not in {"created", "reused"}):
            raise RuntimeError("TOS did not confirm the selected reference object.")
        logger.info("TOS reference %s (%s bytes, SHA-256 %s)", result["disposition"], size, digest)
        return selected

    def delete_object(self, bucket: str, key: str) -> None:
        self._request("delete", bucket, key)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._auth.clear()
_SIGNED_URL_QUERY_PATTERN = re.compile(
    r"(?i)(?P<base>https?://[^\s'\"<>?#]+)\?[^\s'\"<>#]*"
)
_SENSITIVE_FIELD_PATTERN = re.compile(
    r"(?i)(authorization|(?:^|[_-])key(?:$|[_-])|api[_-]?key|provider[_-]?key|"
    r"token|secret|credential|cookie|session|exchange[_-]?code|usage[_-]?code)"
)
_DATA_URI_PATTERN = re.compile(
    r"^data:(?P<mime>[-\w.+/]+);base64,(?P<data>[A-Za-z0-9+/=\r\n]+)$",
    re.DOTALL,
)



def _tos_reference_host(value: Any) -> str:
    if not isinstance(value, dict) or value.get("prefix") != TOS_TEMP_OBJECT_PREFIX:
        return ""
    fields = value.get("fields")
    if (not isinstance(fields, list) or not all(isinstance(field, str) for field in fields)
            or set(fields) != _TOS_REFERENCE_FIELDS):
        return ""
    host = value.get("host")
    if not isinstance(host, str) or not re.fullmatch(
        r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]\.tos(?:-[a-z0-9]+)+\.volces\.com", host,
    ):
        return ""
    return host


def _requires_stock_seedance_settings(task: str, duration: int | None, *, audio: Any, visual: Any) -> bool:
    return (bool(audio) and not visual) or (
        duration == -1 and task not in {TASK_VIDEO_EDITING, TASK_VIDEO_EXTENSION}
    )


async def _negotiate_cloud_reference_proof(
    bridge: Any, origin: str, params: dict[str, Any], *, expected_auth_digest: str = "",
) -> bool:
    """Verify reference proof on the configured Broker through its v1 route."""
    target = os.environ.get("HMB_CLOUD_PREFLIGHT_V1_BROKER_URL", "").strip()
    required = params.get("_hmb_stock_settings_required") is True or (
        bool(target) and _broker_validated_server_url(target) == origin
    )
    wants_tos = params.get("local_video_upload_service") == LOCAL_VIDEO_UPLOAD_TOS
    params.pop("_hmb_tos_reference_host", None)
    params.pop("_hmb_managed_tos_upload", None)
    if not required and origin != _broker_config.DEFAULT_BROKER_BASE_URL and not wants_tos:
        return False
    refs = [params.get("first_frame"), params.get("last_frame")]
    for field in ("reference_images", "reference_audio", "video_references", "video_reference_slots"):
        refs.extend(params.get(field) or ())
    if not any(HMBSeedanceGeneration._has_reference_value(value) for value in refs):
        return False
    if bridge is None or bridge.server_url != origin:
        raise _BrokerProtocolError("Cloud reference preflight does not match the selected Broker.")
    # The authenticated probe has no URLs and cannot download media or create a render.
    try:
        response = await asyncio.to_thread(
            bridge._request_json, "POST", CLOUD_REFERENCE_PREFLIGHT_PATH, payload={}, timeout=10.0,
            **({"expected_auth_digest": expected_auth_digest} if expected_auth_digest else {}),
        )
    except _DraftFinalPreflightError as exc:
        if not expected_auth_digest:
            raise
        raise _StockDraftPreflightError("The Broker account changed before media preparation.") from exc
    if (not isinstance(response, dict) or response.get("_http_status") != 200
            or response.get("provider_submitted") is not False or response.get("files") != []):
        raise _BrokerProtocolError("The selected Broker could not confirm Cloud reference preflight v1.")
    if wants_tos:
        from _hmb_managed_tos import managed_upload_advertised

        host = _tos_reference_host(response.get(_TOS_REFERENCE_PROOF_FIELD))
        if "tos_managed_upload_v1" in response:
            if not host or not managed_upload_advertised(response["tos_managed_upload_v1"]):
                raise _BrokerProtocolError("The selected Broker returned an invalid managed TOS capability.")
            params["_hmb_managed_tos_upload"] = True
        if host:
            params["_hmb_tos_reference_host"] = host
            endpoint = host.split(".", 1)[1]
            params["tos_endpoint"] = endpoint
            params["tos_region"] = endpoint.removeprefix("tos-").removesuffix(".volces.com")
    return True




def _captured_display_title_operation_id(task_id: str, casecard_sha256: str, name: str) -> str:
    """One stable metadata operation per original Task, snapshot and literal name."""
    from uuid import NAMESPACE_URL, uuid5

    identity = json.dumps({"task_id": task_id, "casecard_sha256": casecard_sha256, "name": name},
                          ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return str(uuid5(NAMESPACE_URL, "hmb-captured-display-title-v1:" + identity))


def _captured_display_title_request(task_id: str, record: dict[str, Any],
                                   legacy_wire: dict[str, Any]) -> dict[str, Any]:
    """Attest only the saved creation name; never consult a live node or media."""
    if (not isinstance(record, dict) or record.get("task_id") != task_id
            or not isinstance(task_id, str) or _TASK_ID_PATTERN.fullmatch(task_id) is None):
        raise _BrokerProtocolError("Captured title has no exact original Task binding.")
    public = _review.public_evidence(record)
    name = public.get("shot", {}).get("name")
    if not isinstance(name, str) or not name:
        raise _BrokerProtocolError("Captured title has no saved public creation name.")
    legacy = deepcopy(public)
    legacy["shot"].pop("name")
    if legacy_wire != _review.public_evidence(legacy):
        raise _BrokerProtocolError("Captured title differs from the immutable casecard.")
    digest = _review._digest(legacy_wire)
    payload = {"schema": "hmb-captured-display-title", "version": 1,
               "operation_id": _captured_display_title_operation_id(task_id, digest, name),
               "name": name, "expected_casecard_sha256": digest,
               "case_id": public.get("case_id"), "input_evidence_sha256": public.get("input_evidence_sha256"),
               "project_id": public.get("project_id"), "project_name": public.get("project_name"),
               "provider": "volcengine_ark", "model": public.get("settings", {}).get("model_id"),
               "shot": {key: public.get("shot", {}).get(key) for key in
                        ("channel_uuid", "shot_uuid", "source_node_instance_id", "number")}}
    _validate_captured_display_title_request(task_id, payload)
    return payload


def _validate_captured_display_title_request(task_id: str, payload: dict[str, Any]) -> None:
    expected = {"schema", "version", "operation_id", "name", "expected_casecard_sha256", "case_id",
                "input_evidence_sha256", "project_id", "project_name", "provider", "model", "shot"}
    if (not isinstance(payload, dict) or set(payload) != expected
            or payload.get("schema") != "hmb-captured-display-title"
            or type(payload.get("version")) is not int or payload["version"] != 1
            or payload.get("provider") != "volcengine_ark"
            or payload.get("model") not in {SEEDANCE_2_0_MODEL_ID, SEEDANCE_2_0_FAST_MODEL_ID, SEEDANCE_2_5_MODEL_ID}
            or not isinstance(payload.get("name"), str)
            or _review._public_shot_name(payload["name"]) != payload["name"] or not payload["name"]
            or not _review._public_id(payload.get("case_id"))
            or not _review._hash(payload.get("expected_casecard_sha256"))
            or not _review._hash(payload.get("input_evidence_sha256"))):
        raise _BrokerProtocolError("Invalid captured display-title metadata.")
    shot = payload.get("shot")
    if (not isinstance(shot, dict) or set(shot) != {"channel_uuid", "shot_uuid", "source_node_instance_id", "number"}
            or any(not isinstance(shot[key], str) or not _review._public_id(shot[key]) for key in
                   ("channel_uuid", "shot_uuid", "source_node_instance_id"))
            or type(shot["number"]) is not int or not 1 <= shot["number"] <= 5):
        raise _BrokerProtocolError("Captured display-title Shot binding is invalid.")
    try:
        project = _review.resolve_project(payload, default_legacy=False)
    except (ValueError, TypeError):
        raise _BrokerProtocolError("Captured display-title project is invalid.") from None
    if any(payload.get(key) != project[key] for key in ("project_id", "project_name")):
        raise _BrokerProtocolError("Captured display-title project is not canonical.")
    expected_operation = _captured_display_title_operation_id(task_id, payload["expected_casecard_sha256"], payload["name"])
    if payload.get("operation_id") != expected_operation:
        raise _BrokerProtocolError("Captured display-title operation is not bound to the original snapshot.")


def _validate_captured_display_title_response(result: dict[str, Any], task_id: str,
                                             *, request: dict[str, Any] | None = None) -> None:
    expected = {"schema", "version", "task_id", "captured_title", "_http_status"}
    if request is not None:
        expected.add("created")
    if (not isinstance(result, dict) or set(result) != expected
            or result.get("schema") != "hmb-captured-display-title"
            or type(result.get("version")) is not int or result["version"] != 1
            or result.get("task_id") != task_id
            or type(result.get("_http_status")) is not int
            or result["_http_status"] not in ({200, 201} if request is not None else {200})
            or request is not None and (type(result.get("created")) is not bool
                or result["created"] != (result["_http_status"] == 201))):
        raise _BrokerProtocolError("Broker returned an invalid captured display-title response.")
    title = result.get("captured_title")
    if title is None and request is None:
        return
    expected_title = {"operation_id", "name", "provenance", "verified_generation_input", "created_at"}
    if (not isinstance(title, dict) or set(title) != expected_title
            or not isinstance(title.get("name"), str) or not title["name"]
            or _review._public_shot_name(title["name"]) != title["name"]
            or title.get("provenance") != "owner_attested_creation_snapshot"
            or title.get("verified_generation_input") is not False
            or type(title.get("created_at")) is not int or not 0 < title["created_at"] <= 10**15):
        raise _BrokerProtocolError("Broker returned invalid captured-title provenance.")
    try:
        operation = str(UUID(title.get("operation_id")))
    except (ValueError, TypeError, AttributeError):
        raise _BrokerProtocolError("Broker returned an invalid captured-title operation.") from None
    if operation != title["operation_id"]:
        raise _BrokerProtocolError("Broker returned a noncanonical captured-title operation.")
    if request is not None and any(title[key] != request[key] for key in ("operation_id", "name")):
        raise _BrokerProtocolError("Broker acknowledged another captured-title snapshot.")


def _broker_submission_is_preparing(exc: _BrokerError, server_url: str, *, task_id: str = "") -> bool:
    """Recognize only an explicit preparing reply for this exact request."""
    response = exc.__cause__
    if (
        exc.status_code != 503
        or not isinstance(response, urllib.error.HTTPError)
        or getattr(response, "_hmb_submission_preparing", False) is not True
    ):
        return False
    path = f"/api/v1/jobs/{quote(task_id, safe='')}/refresh" if task_id else "/api/v1/generate/video"
    return response.geturl() == _broker_config.join_broker_url(server_url, path)


def _broker_prior_submission_task(exc: _BrokerError, server_url: str) -> str:
    response = exc.__cause__
    if exc.status_code != 409 or not isinstance(response, urllib.error.HTTPError):
        return ""
    if response.geturl() != _broker_config.join_broker_url(server_url, "/api/v1/generate/video"):
        return ""
    return getattr(response, "_hmb_prior_submission_task", "")


class _StockDraftPreflightError(_BrokerProtocolError):
    """The Stock request failed before any create request was sent."""


@dataclass(frozen=True, repr=False)
class _VerifiedStockProject:
    bridge: object
    origin: str
    project_id: str
    mode: str
    draft: bool
    auth_digest: str
    draft_output_formats: tuple[str, ...] = ()
    return_last_frame: bool = False
    reference_draft_only: bool = False
    mixed_references: bool = False

    def require_draft_output(self, output_format: str, return_last_frame: bool) -> None:
        if output_format not in self.draft_output_formats or (return_last_frame and not self.return_last_frame):
            raise _StockDraftPreflightError("The verified Stock Draft project does not support the selected output format or last frame.")


class _HMBAIBrokerBridge(_BrokerTransport):
    """Seedance operations over the shared authenticated transport."""

    @classmethod
    def _safe_http_error_message(
        cls, exc: urllib.error.HTTPError, *, body: bytes | None = None, secret: str = ""
    ) -> str:
        # The shared transport consumes the error stream and preserves its
        # HTTPError cause. Retain only the typed flag for Generator recovery.
        content_type = (exc.headers or {}).get("Content-Type", "").partition(";")[0].strip().lower()
        if exc.code in (409, 503) and content_type == "application/json":
            if body is None:
                try:
                    body = exc.read(cls._MAX_ERROR_CLASSIFICATION_BYTES + 1)
                except Exception:
                    body = b""
            if len(body) <= cls._MAX_ERROR_CLASSIFICATION_BYTES:
                try:
                    fields = json.loads(body, object_pairs_hook=tuple)
                except (TypeError, ValueError, RecursionError):
                    fields = None
                if isinstance(fields, tuple):
                    detail = dict(fields)
                    if len(fields) == len(detail):
                        code = detail.get("error_code")
                        if exc.code == 503 and code == "submission_preparing" and detail.get("resubmit_allowed") is False:
                            exc._hmb_submission_preparing = True
                        if exc.code == 409 and code == "prior_submission_attempt":
                            task_id = detail.get("job_id")
                            if isinstance(task_id, str) and re.fullmatch(r"job-[0-9a-f]{32}", task_id):
                                exc._hmb_prior_submission_task = task_id
        return super()._safe_http_error_message(exc, body=body, secret=secret)

    _ALLOWED_GENERATION_FIELDS = frozenset(
        {
            "provider",
            "model",
            "prompt",
            "task",
            "omni_reference_task_type",
            "input_mode",
            "first_frame",
            "last_frame",
            "image_urls",
            "video_urls",
            "audio_urls",
            "duration_seconds",
            "quality",
            "resolution",
            "aspect_ratio",
            "generate_audio",
            "watermark",
            "web_search",
            "content_filter",
            "return_last_frame",
            "output_format",
            "execution_expires_after",
            "priority",
            "client_request_id",
            "project_id",
            "project_name",
            "project_selection_schema",
            "draft",
            "draft_job_id",
            GENERATION_MODE_METADATA_FIELD,
            GENERATION_TASK_METADATA_FIELD,
            GENERATION_SHOT_METADATA_FIELD,
        }
    )
    _COMMON_SEEDANCE_FIELDS = frozenset(
        {
            "provider",
            "model",
            "prompt",
            "image_urls",
            "video_urls",
            "audio_urls",
            "duration_seconds",
            "quality",
            "resolution",
            "aspect_ratio",
            "generate_audio",
            "watermark",
            "web_search",
            "content_filter",
            "client_request_id",
            "project_id",
            "project_name",
            "project_selection_schema",
            GENERATION_MODE_METADATA_FIELD,
            GENERATION_TASK_METADATA_FIELD,
            GENERATION_SHOT_METADATA_FIELD,
        }
    )
    _REFERENCE_MODE_FIELDS = frozenset(
        {
            "input_mode",
            "first_frame",
            "last_frame",
            "execution_expires_after",
        }
    )
    _SEEDANCE_V2_FIELDS = frozenset(
        {"omni_reference_task_type", "output_format", "return_last_frame"}
    )
    _MODEL_GENERATION_FIELDS = {
        SEEDANCE_2_5_MODEL_ID: _COMMON_SEEDANCE_FIELDS
        | _REFERENCE_MODE_FIELDS
        | _SEEDANCE_V2_FIELDS
        | frozenset({"draft", "draft_job_id"}),
    }
    def __init__(
        self, *, opener: Any | None = None, server_url: str | None = None,
    ) -> None:
        super().__init__(opener=opener, server_url=server_url)
        self._seedance_capabilities: dict[str, Any] | None = None
        self._stock_normal_project_scope = False
        self._stock_normal_scope_checked_at: float | None = None
        self._generation_mode_metadata_capability: dict[str, frozenset[str]] = {}
        self._generation_shot_metadata_supported = False
        self._only_named_metadata_supported = False
        self._generation_mode_metadata_checked_at: float | None = None

    @staticmethod
    def _review_task_path(task_id: str) -> str:
        if not isinstance(task_id, str) or _TASK_ID_PATTERN.fullmatch(task_id) is None or len(task_id) > 256:
            raise _BrokerProtocolError("Invalid review Task ID.")
        return "/api/v1/reviews/tasks/" + quote(task_id, safe="")

    def require_generation_project_selection(self, schema: str, *, timeout: float = 5) -> None:
        if schema == PROJECT_SELECTION_SCHEMA:
            return
        if schema != ONLY_PROJECT_SELECTION_SCHEMA:
            raise _BrokerProtocolError("The generation project selection schema is unsupported.")
        admission = self.queue_admission(timeout=timeout)
        if admission is not None:
            self._queue_admission_headers(admission, "only")
        capabilities = {"project_routing": admission.profile("project_routing")} if admission is not None else self.review_capabilities()
        routing = capabilities.get("project_routing")
        supported = routing.get("generation_project_selection_schemas") if isinstance(routing, dict) else None
        if (not isinstance(supported, list) or not supported
                or any(not isinstance(item, str) for item in supported)
                or ONLY_PROJECT_SELECTION_SCHEMA not in supported):
            raise _BrokerProtocolError(
                "This Broker does not support manual Only project selection yet. No media was uploaded or render submitted."
            )

    def get_draft_final_state(self, source: dict[str, Any], *, timeout: float = 5,
                              expected_auth_digest: str = "") -> dict[str, Any]:
        record = _seedance_draft_source_value(source)
        if not record or record["broker_server_url"] != self.server_url:
            raise _BrokerProtocolError("Draft status has no exact Broker source binding.")
        # This advisory request must not clear a saved credential on a 401.
        # It never performs refresh, reservation, submission, or media download.
        readonly = copy(self)
        readonly._clear_access_token = lambda: None
        load_token = readonly._load_access_token
        first_token = None

        def same_account_token() -> str:
            nonlocal first_token
            current = load_token()
            if expected_auth_digest and hashlib.sha256(current.encode("utf-8")).hexdigest() != expected_auth_digest:
                raise _BrokerAuthenticationError("The Broker account changed before the Draft Final resolution check.")
            if first_token is None:
                first_token = current
            elif current != first_token:
                raise _BrokerAuthenticationError("The Broker account changed between Draft Final resolution checks.")
            return current

        readonly._load_access_token = same_account_token
        route = self._review_task_path(record["draft_job_id"]) + "/draft-final?resolution="
        deadline = time.monotonic() + timeout
        first = readonly._request_json("GET", route + "1080p", payload=None, timeout=timeout)
        if "finals_by_resolution" in first or "resolution" not in first:
            # A complete v2 map or an older, source-wide receipt.
            return _seedance_draft_final_state_value(first, record)
        full_hd = _seedance_draft_final_state_value(first, record, resolution="1080p", scalar_target=True)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise _BrokerProtocolError("Draft Final resolution checks timed out.")
        second = readonly._request_json("GET", route + "4k", payload=None, timeout=remaining)
        ultra_hd = _seedance_draft_final_state_value(second, record, resolution="4k", scalar_target=True)
        if first["is_draft"] != second["is_draft"]:
            raise _BrokerProtocolError("The Draft source changed between resolution checks.")
        return _draft_final_scoped_state(full_hd, {"1080p": full_hd, "4k": ultra_hd})

    def put_task_casecard(self, task_id: str, evidence: dict[str, Any]) -> dict[str, Any]:
        if evidence.get("schema") != _review.SCHEMA or evidence.get("version") != 1:
            raise _BrokerProtocolError("Invalid supplemental casecard.")
        evidence = _review.public_evidence(evidence)
        result = self._request_json("PUT", self._review_task_path(task_id) + "/casecard",
                                    payload=evidence, timeout=5,
                                    idempotency_key=_review._digest(evidence))
        if (result.get("casecard") != evidence or type(result.get("created")) is not bool
                or result.get("task_id", task_id) != task_id):
            raise _BrokerProtocolError("Broker did not acknowledge the exact supplemental casecard.")
        return result

    def get_task_casecard(self, task_id: str) -> dict[str, Any] | None:
        result = self._request_json("GET", self._review_task_path(task_id) + "/casecard",
                                    payload=None, timeout=5)
        card = result.get("casecard")
        if ("casecard" not in result or result.get("task_id", task_id) != task_id
                or card is not None and (not isinstance(card, dict)
                    or card.get("schema") != _review.SCHEMA or type(card.get("version")) is not int
                    or card["version"] != 1 or _review.public_evidence(card) != card)):
            raise _BrokerProtocolError("Broker returned an invalid supplemental casecard.")
        return card

    def get_task_captured_title(self, task_id: str) -> dict[str, Any] | None:
        result = self._request_json("GET", self._review_task_path(task_id) + "/captured-title",
                                    payload=None, timeout=5)
        _validate_captured_display_title_response(result, task_id)
        return result["captured_title"]

    def post_task_captured_title(self, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        _validate_captured_display_title_request(task_id, payload)
        result = self._request_json("POST", self._review_task_path(task_id) + "/captured-title",
                                    payload=payload, timeout=5, idempotency_key=payload["operation_id"])
        _validate_captured_display_title_response(result, task_id, request=payload)
        return result

    def post_task_feedback(self, task_id: str, review: dict[str, Any], *, library_version: str = "") -> dict[str, Any]:
        try:
            review_id = str(UUID(str(review.get("review_id") or review.get("client_review_id") or "")))
        except (ValueError, AttributeError, TypeError):
            raise _BrokerProtocolError("Invalid review identity.") from None
        score, category = review.get("score"), review.get("category")
        if type(score) is not int or score not in {1, 2, 3, 4, 5} or category not in {
            "identity", "motion", "camera", "material", "environment", "other"}:
            raise _BrokerProtocolError("Invalid review score or category.")
        body = {"client_review_id": review_id, "score": score, "category": category,
                "note": str(review.get("note") or "")[:4000],
                "input_evidence_sha256": _review._hash(review.get("input_evidence_sha256")),
                "library_version": _review._public_text(library_version, 80)}
        return self._request_json("POST", self._review_task_path(task_id) + "/feedback",
                                  payload=body, timeout=5, idempotency_key=review_id)

    def task_feedback(self, task_id: str, *, is_live: Any = lambda: True) -> dict[str, Any]:
        path = self._review_task_path(task_id) + "/feedback"
        rows, cursor, seen = [], "", set()
        for _page in range(5):
            if not is_live():
                return {"items": rows, "has_more": True, "cancelled": True}
            result = self._request_json("GET", path + ("?" + urlencode({"cursor": cursor}) if cursor else ""),
                                        payload=None, timeout=5)
            items = result.get("items")
            if not isinstance(items, list) or len(items) > 20 or result.get("task_id", task_id) != task_id:
                raise _BrokerProtocolError("Invalid feedback page.")
            rows.extend(items)
            more = result.get("has_more") is True
            next_cursor = result.get("next_cursor")
            if not more:
                return {"items": rows, "has_more": False}
            if not isinstance(next_cursor, str) or not next_cursor or len(next_cursor) > 2048 or next_cursor in seen:
                raise _BrokerProtocolError("Invalid feedback pagination.")
            seen.add(next_cursor)
            cursor = next_cursor
        return {"items": rows, "has_more": True}

    @staticmethod
    def _seedance_v2_requested(
        *,
        task: str,
        output_format: str,
        return_last_frame: bool,
        resolution: str = "",
    ) -> bool:
        return bool(
            task
            in {
                TASK_REFERENCE_TO_VIDEO,
                TASK_VIDEO_EDITING,
                TASK_VIDEO_EXTENSION,
            }
            or output_format == "mov"
            or resolution == "4k"
            or return_last_frame
        )

    @staticmethod
    def _resolve_advertised_output_format(requested_format: str, formats: Any) -> str:
        """Resolve only an explicit valid provider list, never a failed lookup."""
        if (not isinstance(formats, (list, tuple, set, frozenset)) or not formats
                or any(not isinstance(value, str) or value not in OUTPUT_FORMAT_CHOICES for value in formats)):
            raise _BrokerProtocolError("FN AI Broker output format capabilities are malformed.")
        if requested_format in formats:
            return requested_format
        if requested_format == "mov" and "mp4" in formats:
            return "mp4"
        raise _BrokerProtocolError("FN AI Broker has not enabled the selected Seedance output format.")

    def _remember_generation_mode_capability(self, response: Any) -> None:
        """Cache optional display provenance, independently of model features."""
        self._generation_mode_metadata_checked_at = time.monotonic()
        self._generation_mode_metadata_capability = {}
        self._generation_shot_metadata_supported = False
        self._only_named_metadata_supported = False
        if (not isinstance(response, dict)
                or response.get("schema") != BROKER_SEEDANCE_CAPABILITIES_SCHEMA
                or type(response.get("version")) is not int
                or response["version"] not in {BROKER_SEEDANCE_CAPABILITIES_VERSION,
                                               BROKER_SEEDANCE_DRAFT_CAPABILITIES_VERSION}
                or not isinstance(response.get("models"), dict)):
            return
        if response["version"] == BROKER_SEEDANCE_CAPABILITIES_VERSION:
            profile = response["models"].get(SEEDANCE_2_5_MODEL_ID)
            self._stock_normal_project_scope = (
                isinstance(profile, dict) and profile.get("stock_request_scope") == "project"
            )
            self._stock_normal_scope_checked_at = time.monotonic()
        else:
            profile = response["models"].get(SEEDANCE_2_5_MODEL_ID)
            self._stock_draft_project_scope = (
                isinstance(profile, dict) and profile.get("stock_request_scope") == "project"
            )
            self._stock_draft_reference_scope = (
                isinstance(profile, dict) and profile.get("stock_draft_reference_scope") == "project"
            )
        capability = response.get("generation_mode_metadata")
        if (not isinstance(capability, dict)
                or capability.get("schema") != GENERATION_MODE_METADATA_SCHEMA
                or capability.get("field") != GENERATION_MODE_METADATA_FIELD
                or capability.get("task_field") != GENERATION_TASK_METADATA_FIELD):
            return
        modes, tasks = capability.get("choices"), capability.get("tasks")
        if (not isinstance(modes, list) or not isinstance(tasks, list)
                or any(type(value) is not str for value in modes + tasks)):
            return
        self._generation_mode_metadata_capability = {
            "modes": frozenset(modes).intersection({"only", "shot"}),
            "tasks": frozenset(tasks).intersection(TASK_STORAGE_CHOICES),
        }
        shot = response.get("generation_shot_metadata")
        self._generation_shot_metadata_supported = bool(
            isinstance(shot, dict)
            and shot.get("schema") == GENERATION_SHOT_METADATA_SCHEMA
            and type(shot.get("version")) is int and shot["version"] == 1
            and shot.get("field") == GENERATION_SHOT_METADATA_FIELD
            and shot.get("enabled") is True
        )
        self._only_named_metadata_supported = (self._generation_shot_metadata_supported
            and shot.get("only_named_edit_extend") is True)

    def _apply_generation_mode_metadata(self, payload: dict[str, Any], *,
                                        task: str, timeout: float) -> None:
        """Send captured provenance only when this Broker advertises support.

        Absence or failure of this optional feature must preserve legacy render
        semantics. Neither Task nor Only is inferred from the project's schema,
        Draft state, prompt or current widget controls.
        """
        mode = payload.pop(GENERATION_MODE_METADATA_FIELD, None)
        captured_task = payload.pop(GENERATION_TASK_METADATA_FIELD, None)
        raw_shot = payload.pop(GENERATION_SHOT_METADATA_FIELD, None)
        captured_shot = _generation_submission_shot(raw_shot)
        only_shot = (_only_review_shot(raw_shot.get("name"))
                     if isinstance(raw_shot, dict) and set(raw_shot) == {"kind", "name"}
                     and raw_shot["kind"] == "only" else {})
        if type(mode) is not str or mode not in {"only", "shot"}:
            mode = None
        if (type(captured_task) is not str or captured_task not in TASK_STORAGE_CHOICES
                or captured_task != task
                or payload.get("input_mode") not in (None, TASK_INPUT_MODES[captured_task])
                or payload.get("omni_reference_task_type") not in
                   (None, TASK_OMNI_REFERENCE_TYPES.get(captured_task))):
            captured_task = None
        if mode is None and captured_task is None:
            return
        checked = self._generation_mode_metadata_checked_at
        if checked is None or time.monotonic() - checked >= 30.0:
            try:
                readonly = copy(self)
                readonly._clear_access_token = lambda: None
                response = readonly._request_json("GET", BROKER_SEEDANCE_CAPABILITIES_PATH,
                    payload=None, timeout=max(1.0, min(float(timeout), 5.0)))
            except Exception:
                # A pre-V27 Broker, a failed discovery, or a rolling upgrade
                # must not turn optional display metadata into a render gate.
                response = None
            self._remember_generation_mode_capability(response)
        capability = self._generation_mode_metadata_capability
        if mode in capability.get("modes", ()):
            payload[GENERATION_MODE_METADATA_FIELD] = mode
        if captured_task in capability.get("tasks", ()):
            payload[GENERATION_TASK_METADATA_FIELD] = captured_task
        if (mode == "shot" and mode in capability.get("modes", ())
                and self._generation_shot_metadata_supported and captured_shot):
            payload[GENERATION_SHOT_METADATA_FIELD] = captured_shot
        if (mode == "only" and mode in capability.get("modes", ()) and self._only_named_metadata_supported
                and captured_task in {TASK_VIDEO_EDITING, TASK_VIDEO_EXTENSION}
                and captured_task in capability.get("tasks", ()) and only_shot):
            payload[GENERATION_SHOT_METADATA_FIELD] = only_shot

    def require_seedance_features(
        self,
        *,
        model_id: str,
        task: str,
        output_format: str,
        return_last_frame: bool,
        timeout: float = 10.0,
        allow_output_fallback: bool = False,
        refresh: bool = False,
        draft: bool = False,
        resolution: str = "",
    ) -> str:
        """Prove advanced 2.5 support before upload or billable submission.

        The currently deployed Broker can continue serving the established v1
        Text/Frame MP4 contract. Explicit 2.5 Reference-to-Video, editing,
        extension, MOV, and returned frames are sent only after an authenticated
        capability document confirms the exact v2 model/task/output contract.
        """

        model = str(model_id or "").strip()
        authored_task = str(task or "").strip()
        requested_format = str(output_format or DEFAULT_OUTPUT_FORMAT).strip().lower()
        if requested_format not in OUTPUT_FORMAT_CHOICES:
            raise _BrokerProtocolError("Seedance output format is unsupported.")
        if authored_task not in TASK_STORAGE_CHOICES:
            raise _BrokerProtocolError("Seedance Broker task is unsupported.")
        if not self._seedance_v2_requested(
            task=authored_task,
            output_format=requested_format,
            return_last_frame=bool(return_last_frame),
            resolution=resolution,
        ) and not (refresh and model == SEEDANCE_2_5_MODEL_ID and self._seedance_capabilities is not None):
            return requested_format
        if model != SEEDANCE_2_5_MODEL_ID:
            raise _BrokerProtocolError(
                "Advanced Seedance task/output features require Seedance 2.5."
            )

        capability = (None if refresh else
                      getattr(self, "_seedance_draft_task_capabilities", None) if draft else
                      self._seedance_capabilities)
        if capability is None:
            try:
                response = self._queue_syntax(
                    BROKER_SEEDANCE_CAPABILITIES_PATH + ("?draft=1" if draft else ""),
                    name="video_syntax",
                    timeout=max(1.0, min(float(timeout), 30.0)),
                )
            except _BrokerError:
                # Keep authentication, transport and HTTP status diagnostics
                # from the read-only capability request.  This is before any
                # upload or create request; it is not an unknown submission.
                raise
            except (TimeoutError, OSError) as exc:
                raise _BrokerUnavailableError(
                    "FN AI Broker Seedance 2.5 capabilities could not be reached. "
                    "No render was submitted."
                ) from exc
            if (
                not isinstance(response, dict)
                or response.get("schema") != BROKER_SEEDANCE_CAPABILITIES_SCHEMA
                or type(response.get("version")) is not int
                or response.get("version") not in {BROKER_SEEDANCE_CAPABILITIES_VERSION, BROKER_SEEDANCE_DRAFT_CAPABILITIES_VERSION}
                or not isinstance(response.get("models"), dict)
            ):
                raise _BrokerProtocolError(
                    "FN AI Broker returned an invalid Seedance capability contract."
                )
            self._remember_generation_mode_capability(response)
            models = response["models"]
            profile = models.get(SEEDANCE_2_5_MODEL_ID)
            if not isinstance(profile, dict):
                raise _BrokerProtocolError(
                    "FN AI Broker does not advertise the Seedance 2.5 profile."
                )
            tasks = profile.get("tasks")
            formats = profile.get("draft_output_formats") if draft else profile.get("output_formats")
            if draft and "draft_output_formats" not in profile and requested_format == "mp4" and not getattr(self, "_seedance_draft_formats_declared", False):
                # Legacy authenticated Draft contracts predate the format list
                # and permit only the established MP4 request.
                formats = ["mp4"]
            if (
                not isinstance(tasks, list)
                or not all(isinstance(value, str) for value in tasks)
                or not isinstance(formats, list)
                or not formats
                or not all(isinstance(value, str) and value in OUTPUT_FORMAT_CHOICES for value in formats)
                or not isinstance(profile.get("return_last_frame"), bool)
            ):
                raise _BrokerProtocolError(
                    "FN AI Broker Seedance 2.5 capabilities are malformed."
                )
            capability = {
                "tasks": frozenset(tasks),
                "output_formats": frozenset(
                    str(value).strip().lower() for value in formats
                ),
                "return_last_frame": profile["return_last_frame"],
                "supports_4k": isinstance(profile.get("resolutions"), list) and "4k" in profile["resolutions"],
                "stock_request_project_scope": draft and profile.get("stock_request_scope") == "project",
            }
            if draft:
                self._seedance_draft_task_capabilities = capability
            else:
                self._seedance_capabilities = capability

        if resolution == "4k" and not capability.get("supports_4k"):
            raise _BrokerProtocolError("현재 브로커에서 Seedance 2.5 일반 생성의 4K 지원을 확인할 수 없습니다. 렌더를 제출하지 않았습니다.")
        task_slug = TASK_BROKER_SLUGS[authored_task]
        if task_slug not in capability["tasks"]:
            raise _BrokerProtocolError(
                "FN AI Broker has not enabled the selected Seedance 2.5 task."
            )
        effective_format = self._resolve_advertised_output_format(requested_format, capability["output_formats"])
        if effective_format != requested_format and not allow_output_fallback:
            raise _BrokerProtocolError(
                "FN AI Broker has not enabled the selected Seedance output format."
            )
        if return_last_frame and not capability["return_last_frame"]:
            raise _BrokerProtocolError(
                "FN AI Broker has not enabled returned Seedance last frames."
            )
        return effective_format

    def _stock_project_scope(
        self, project_id: str, *, draft: bool, timeout: float, expected_auth_digest: str,
        require_discovery: bool = True, reference_draft: bool = False,
    ) -> dict[str, Any] | None:
        """Check the exact project on the authenticated company's Ark route."""
        profile = getattr(self, "_seedance_draft_task_capabilities", None)
        if not draft and require_discovery:
            checked = self._stock_normal_scope_checked_at
            if checked is None or time.monotonic() - checked >= 30.0:
                try:
                    discovery_doc = self._request_json(
                        "GET", BROKER_SEEDANCE_CAPABILITIES_PATH, payload=None,
                        timeout=max(1.0, min(float(timeout), 5.0)), expected_auth_digest=expected_auth_digest,
                    )
                except _DraftFinalPreflightError as exc:
                    raise _StockDraftPreflightError("The Broker account changed during Stock discovery.") from exc
                except _BrokerError as exc:
                    if self._stock_normal_project_scope:
                        raise _StockDraftPreflightError("The company's Stock Normal capability could not be rechecked.") from exc
                    return None
                if (discovery_doc.get("schema") != BROKER_SEEDANCE_CAPABILITIES_SCHEMA
                        or discovery_doc.get("version") != BROKER_SEEDANCE_CAPABILITIES_VERSION
                        or not isinstance(discovery_doc.get("models"), dict)):
                    if self._stock_normal_project_scope:
                        raise _StockDraftPreflightError("The company's Stock Normal capability response is invalid.")
                    return None
                self._remember_generation_mode_capability(discovery_doc)
        discovery = (bool(getattr(self, "_stock_draft_project_scope", False)
                          or profile and profile.get("stock_request_project_scope")) if draft
                     else self._stock_normal_project_scope)
        if require_discovery and not (discovery or reference_draft):
            return None
        query = {"draft": "1"} if draft else {}
        query["project_id"] = project_id
        if reference_draft:
            query["stock_draft_task"] = "reference"
        suffix = urlencode(query)
        try:
            response = self._request_json(
                "GET", f"{BROKER_SEEDANCE_CAPABILITIES_PATH}?{suffix}",
                payload=None, timeout=min(float(timeout), 15),
                expected_auth_digest=expected_auth_digest,
            )
        except _BrokerError as exc:
            raise _StockDraftPreflightError("The selected project's Stock Seedance capability could not be verified.") from exc
        version = BROKER_SEEDANCE_DRAFT_CAPABILITIES_VERSION if draft else BROKER_SEEDANCE_CAPABILITIES_VERSION
        if (response.get("schema") != BROKER_SEEDANCE_CAPABILITIES_SCHEMA
                or response.get("version") != version
                or not isinstance(response.get("models"), dict)):
            raise _StockDraftPreflightError("The selected project's Seedance capability response is invalid.")
        selected = response["models"].get(SEEDANCE_2_5_MODEL_ID)
        stock = selected.get("stock_request") if isinstance(selected, dict) else None
        operation = "draft_preview" if draft else "normal_generation"
        if (not isinstance(stock, dict) or stock.get("schema") != _STOCK_DRAFT_CAPABILITY_SCHEMA
                or stock.get(operation) is not True or stock.get("cloud_host") != _STOCK_DRAFT_CLOUD_HOST
                or stock.get("project_id") != project_id):
            return None
        if stock.get("route") != "ark":
            raise _StockDraftPreflightError("The selected project's Stock Seedance request is not enabled on the company Ark route.")
        if reference_draft and stock.get("normal_generation") is not False:
            raise _StockDraftPreflightError("The Broker returned an incompatible Reference Draft capability.")
        return selected

    def _uses_reference_draft_scope(self, *, task: str, mode: str, draft: bool, resolution: str) -> bool:
        return (
            draft and mode == "shot" and task == TASK_REFERENCE_TO_VIDEO and resolution == "480p"
            and getattr(self, "_stock_draft_reference_scope", False) is True
        )

    def _verify_stock_project(
        self, project_id: str, *, mode: str, draft: bool, timeout: float, required: bool = True,
        reference_draft: bool = False,
    ) -> _VerifiedStockProject | None:
        digest = hashlib.sha256(self._load_access_token().encode("utf-8")).hexdigest()
        profile = self._stock_project_scope(project_id, draft=draft, timeout=timeout,
                                            expected_auth_digest=digest, require_discovery=not required,
                                            reference_draft=reference_draft)
        if profile is None:
            if required:
                raise _StockDraftPreflightError(
                    "The selected project must enable this company Ark Stock operation for these inputs."
                )
            return None
        formats = profile.get("draft_output_formats")
        mixed = reference_draft and profile["stock_request"].get("reference_transports") == "mixed-v1"
        return _VerifiedStockProject(self, self.server_url, project_id, mode, draft, digest,
            tuple(item for item in formats if item in OUTPUT_FORMAT_CHOICES) if isinstance(formats, list) else (),
            profile.get("return_last_frame") is True, reference_draft, mixed)

    def _stock_generation_wire(
        self, payload: dict[str, Any], *, task: str, timeout: float, draft: bool,
        output_format: str, return_last_frame: bool, stock_scope: _VerifiedStockProject | None = None,
    ) -> tuple[dict[str, Any], _VerifiedStockProject | None]:
        """Build Stock wire and carry its authenticated scope to submission."""
        mode = payload.get(GENERATION_MODE_METADATA_FIELD)
        if (mode not in {"shot", "only"}
                or (mode == "shot" and not _generation_submission_shot(payload.get(GENERATION_SHOT_METADATA_FIELD)))
                or payload.get("execution_expires_after") not in (None, 172800)):
            return payload, stock_scope
        references = (
            reference for field in ("first_frame", "last_frame", "image_urls", "video_urls", "audio_urls")
            for reference in payload.get(field, ())
        )
        mixed_references = stock_scope is not None and stock_scope.mixed_references
        if not mixed_references and any(
            not isinstance(reference, str)
            or not reference.startswith(f"https://{_STOCK_DRAFT_CLOUD_HOST}/")
            or "#hmb-v1=" not in reference
            for reference in references
        ):
            return payload, stock_scope
        project_id = payload["project_id"]
        if stock_scope is None:
            stock_scope = self._verify_stock_project(
                project_id, mode=mode, draft=draft, timeout=timeout, required=False,
                reference_draft=self._uses_reference_draft_scope(
                    task=task, mode=mode, draft=draft, resolution=payload.get("resolution")),
            )
        elif (stock_scope.bridge is not self or stock_scope.origin != self.server_url
              or stock_scope.project_id != project_id or stock_scope.mode != mode or stock_scope.draft != draft):
            raise _StockDraftPreflightError("The verified company Ark Stock project or operation changed.")
        if stock_scope is not None and stock_scope.reference_draft_only and not (
            mode == "shot" and draft and task == TASK_REFERENCE_TO_VIDEO and payload.get("resolution") == "480p"
        ):
            raise _StockDraftPreflightError("The verified project scope requires a 480p Reference to Video Draft shot.")
        if draft and stock_scope is not None:
            stock_scope.require_draft_output(output_format, return_last_frame)
        try:
            from _hmb_seedance_stock_request import build_stock_request, legacy_project_request

            wire = asyncio.run(build_stock_request(
                {**payload, "task": task, "output_format": output_format, "return_last_frame": return_last_frame},
                cloud_host=_STOCK_DRAFT_CLOUD_HOST,
                **({"allow_mixed": True} if mixed_references else {}),
            ))
            return (wire if stock_scope is not None else legacy_project_request(payload, wire)), stock_scope
        except (AttributeError, ImportError, RuntimeError, TypeError, ValueError):
            raise _StockDraftPreflightError(
                "The installed Stock Seedance 2.5 builder could not prepare this generation request."
            ) from None

    def require_seedance_draft_features(self, *, timeout: float = 10.0,
                                       output_format: str = DEFAULT_OUTPUT_FORMAT,
                                       allow_output_fallback: bool = False,
                                       final_resolution: str | None = None,
                                       return_last_frame: bool = False,
                                       stock_output: bool = False) -> str:
        """Authenticate the exact Draft contract before uploads or either paid POST."""
        requested_format = str(output_format or "").strip().lower()
        if requested_format not in OUTPUT_FORMAT_CHOICES:
            raise _BrokerProtocolError("Unsupported Seedance Draft output format. No render was submitted.")
        try:
            response = self._queue_syntax(
                BROKER_SEEDANCE_CAPABILITIES_PATH + "?draft=1", name="video_syntax",
                timeout=max(1.0, min(float(timeout), 30.0)),
            )
        except _BrokerError:
            raise
        except (TimeoutError, OSError) as exc:
            raise _BrokerUnavailableError(
                "FN AI Broker Seedance Draft capabilities could not be reached. "
                "No render was submitted."
            ) from exc
        profile = response.get("models", {}).get(SEEDANCE_2_5_MODEL_ID) if isinstance(response, dict) and isinstance(response.get("models"), dict) else None
        if (not isinstance(response, dict)
                or response.get("schema") != BROKER_SEEDANCE_CAPABILITIES_SCHEMA
                or type(response.get("version")) is not int
                or response.get("version") != BROKER_SEEDANCE_DRAFT_CAPABILITIES_VERSION
                or not isinstance(profile, dict)
                or profile.get("draft_generation") is not True
                or profile.get("draft_preview_resolution") != "480p"
                or profile.get("draft_source_reference") != "broker_job_id"
                or type(profile.get("draft_source_ttl_seconds")) is not int
                or profile.get("draft_source_ttl_seconds") != 604800):
            raise _BrokerProtocolError(
                "FN AI Broker has not enabled Seedance 2.5 Draft. No render was submitted."
            )
        if "draft_final_resolutions" in profile:
            targets = profile["draft_final_resolutions"]
            if (not isinstance(targets, list) or not targets
                    or not all(isinstance(item, str) and item for item in targets)
                    or len(set(targets)) != len(targets)):
                raise _BrokerProtocolError("FN AI Broker Draft Final resolution capabilities are malformed. No render was submitted.")
        elif profile.get("draft_final_resolution") == "1080p":
            targets = ["1080p"]
        else:
            raise _BrokerProtocolError("FN AI Broker has not declared its Draft Final resolutions. No render was submitted.")
        if final_resolution is not None and (final_resolution not in DRAFT_FINAL_RESOLUTIONS or final_resolution not in targets):
            raise _BrokerProtocolError(
                f"FN AI Broker has not enabled Seedance 2.5 Draft Final at {final_resolution}. No render was submitted."
            )
        if return_last_frame and profile.get("return_last_frame") is not True:
            raise _BrokerProtocolError("FN AI Broker has not enabled a last frame for this Stock Draft or Final.")
        self._remember_generation_mode_capability(response)
        # A missing legacy list proves no MOV limitation. Keep old MP4 callers,
        # but stop fresh MOV requests until the server declares its actual formats.
        self._seedance_draft_reuse_window_seconds = _draft_reuse_window_seconds(profile)
        draft_formats = profile.get("draft_output_formats")
        if "draft_output_formats" not in profile:
            if not stock_output and requested_format == "mp4" and not getattr(self, "_seedance_draft_formats_declared", False):
                return requested_format
            raise _BrokerProtocolError(
                "FN AI Broker has not enabled MOV Draft/Final. Update the Broker before rendering. No render was submitted."
            )
        if not isinstance(draft_formats, list):
            raise _BrokerProtocolError("FN AI Broker Draft output format capabilities are malformed. No render was submitted.")
        effective_format = self._resolve_advertised_output_format(requested_format, draft_formats)
        self._seedance_draft_formats_declared = True
        if effective_format != requested_format and (stock_output or not allow_output_fallback):
            raise _BrokerProtocolError(
                f"FN AI Broker has not enabled {requested_format.upper()} Draft/Final. No render was submitted."
            )
        return effective_format

    def generate_seedance(
        self,
        payload: dict[str, Any],
        *,
        timeout: float,
        queue_only_headers: dict[str, str] | None = None,
        draft_final_identity: tuple[int, str] | None = None,
        expected_stock_draft_source: dict[str, Any] | None = None,
        stock_scope: _VerifiedStockProject | None = None,
    ) -> dict[str, Any]:
        if stock_scope is not None and (
            stock_scope.bridge is not self or stock_scope.origin != self.server_url
            or hashlib.sha256(self._load_access_token().encode("utf-8")).hexdigest() != stock_scope.auth_digest
        ):
            raise _StockDraftPreflightError("The Broker account changed before Stock Seedance submission.")
        if set(payload) - self._ALLOWED_GENERATION_FIELDS:
            raise _BrokerProtocolError(
                "Seedance Broker payload contained unsupported fields."
            )
        model = str(payload.get("model") or "").strip()
        if not model:
            raise _BrokerProtocolError("Seedance Broker model is missing.")
        model_fields = self._MODEL_GENERATION_FIELDS.get(model)
        if model_fields is None:
            raise _BrokerProtocolError(
                "Selected Seedance model is not supported by the HMB Broker contract."
            )
        admission = self.queue_admission(timeout=min(float(timeout), 15))
        if queue_only_headers is not None:
            import _hmb_queue_admission as queue
            expected_headers = queue.identity(queue_only_headers)
            if admission is None or admission.headers != expected_headers:
                raise queue.QueueAdmissionError("Maintenance admission changed after the request checkpoint. No create was attempted.")
        queue_operation = "draft_final" if payload.get("draft_job_id") else "only" if payload.get("project_selection_schema") == ONLY_PROJECT_SELECTION_SCHEMA else "video"
        queue_kwargs = {}
        if admission is not None:
            self._queue_admission_headers(admission, queue_operation)
            queue_kwargs = {"queue_admission": admission, "queue_operation": queue_operation}
            models = json.loads(admission._document).get("video_models")
            if not isinstance(models, list) or {"provider": "volcengine_ark", "model": payload.get("model")} not in models:
                raise _BrokerProtocolError("This maintenance queue does not advertise the selected video model.")
        request_payload = {
            key: value
            for key, value in payload.items()
            if value is not None and value != []
        }
        if "project_id" in request_payload or "project_name" in request_payload:
            project = resolve_project(request_payload, default_legacy=False)
            if any(request_payload.get(key) != project[key] for key in ("project_id", "project_name")):
                raise _BrokerProtocolError("Seedance Broker project metadata is not canonical.")
        if "project_selection_schema" in request_payload and (
            request_payload["project_selection_schema"] not in (PROJECT_SELECTION_SCHEMA, ONLY_PROJECT_SELECTION_SCHEMA)
            or not all(key in request_payload for key in ("project_id", "project_name"))
        ):
            raise _BrokerProtocolError("Seedance Broker selected-project provenance is invalid.")
        if request_payload.get("project_selection_schema") == ONLY_PROJECT_SELECTION_SCHEMA:
            self.require_generation_project_selection(ONLY_PROJECT_SELECTION_SCHEMA, timeout=min(timeout, 5))
        request_payload["provider"] = "volcengine_ark"
        draft_source = request_payload.get("draft_job_id")
        draft = request_payload.get("draft", False)
        if type(draft) is not bool or ("draft" in request_payload and model != SEEDANCE_2_5_MODEL_ID):
            raise _BrokerProtocolError("Draft requires Seedance 2.5 and a literal boolean.")
        if draft_source is not None:
            allowed = {"provider", "model", "draft_job_id", "quality", "resolution", "output_format", "client_request_id", "project_id", "project_name"}
            output_flags = {key for key in ("watermark", "return_last_frame") if key in request_payload}
            final_resolution = request_payload.get("resolution", request_payload.get("quality"))
            if (model != SEEDANCE_2_5_MODEL_ID or not isinstance(draft_source, str)
                    or re.fullmatch(r"job-[0-9a-f]{32}", draft_source) is None
                    or final_resolution not in DRAFT_FINAL_RESOLUTIONS
                    or ("quality" in request_payload and request_payload["quality"] != final_resolution)
                    or request_payload.get("output_format", DEFAULT_OUTPUT_FORMAT) not in OUTPUT_FORMAT_CHOICES
                    or not isinstance(request_payload.get("client_request_id"), str)
                    or _TASK_ID_PATTERN.fullmatch(request_payload["client_request_id"]) is None
                    or any(type(request_payload[key]) is not bool for key in output_flags)
                    or set(request_payload) - allowed - output_flags):
                raise _BrokerProtocolError("Draft Final requires a local Broker Draft ID, a 1080p or 4K target and a supported output format.")
            try:
                self.require_seedance_draft_features(
                    timeout=min(float(timeout), 30.0),
                    output_format=str(request_payload.get("output_format", DEFAULT_OUTPUT_FORMAT)),
                    final_resolution=final_resolution,
                    **({"stock_output": True, "return_last_frame": request_payload.get("return_last_frame", False)}
                       if expected_stock_draft_source is not None or output_flags else {}),
                )
            except _BrokerError as exc:
                raise _DraftFinalPreflightError(str(exc), status_code=exc.status_code) from exc
            request_id = request_payload["client_request_id"]
            scoped_intent = draft_final_identity or request_id.startswith("hmb-draft-final-")
            if scoped_intent or admission is not None:
                source = {"draft_job_id": draft_source, "broker_server_url": self.server_url,
                          **{k: request_payload.get(k) for k in ("project_id", "project_name")}}
                try:
                    if scoped_intent:
                        snapshot = self.get_draft_final_state(source, timeout=min(timeout, 15),
                            **({"expected_auth_digest": draft_final_identity[1]} if draft_final_identity else {}))
                    else:
                        # Maintenance intake may own a previously issued client
                        # ID without project fields. Keep its principal-bound check.
                        raw = self._request_json("GET", self._review_task_path(draft_source) + "/draft-final",
                                                 payload=None, timeout=min(timeout, 15))
                        if raw.get("resolution", final_resolution) != final_resolution:
                            raise _BrokerProtocolError("The queued Draft Final resolution changed.")
                        snapshot = _seedance_draft_final_state_value(raw, source) if "finals_by_resolution" in raw else raw
                except _BrokerError as exc:
                    raise _DraftFinalPreflightError(str(exc), status_code=exc.status_code) from exc
                state = _draft_final_target_state(snapshot, final_resolution)
                if (draft_final_identity and (not snapshot.get("finals_by_resolution")
                        or state.get("owner_user_id") != draft_final_identity[0])
                        or (scoped_intent or snapshot.get("finals_by_resolution")) and state.get("idempotency_key") != request_id):
                    raise _DraftFinalPreflightError("The Draft Final identity or target changed before submission.")
                if (state.get("source_task_id") != draft_source or admission is not None and state.get("owner_user_id") != admission.principal_id
                        or state.get("state") != "available" or state.get("eligible") is not True or state.get("child_task_id")
                        or type(state.get("expires_at")) is not int or time.time() >= state["expires_at"]
                        or any(state.get(k) != request_payload[k] for k in ("project_id", "project_name") if k in request_payload)):
                    raise _DraftFinalPreflightError("Draft Final source is unavailable, expired or already reserved. Retrieve the same Task.")
                stock_source = state.get("stock_draft_source")
                if expected_stock_draft_source is not None and stock_source != expected_stock_draft_source:
                    raise _DraftFinalPreflightError("The company Ark Draft binding changed before Final submission.")
                if stock_source is not None:
                    if not draft_final_identity or admission is not None:
                        raise _DraftFinalPreflightError("Stock Draft Final requires an authenticated project reservation.")
                    try:
                        from _hmb_seedance_stock_request import build_stock_request

                        request_payload = asyncio.run(build_stock_request(
                            request_payload, cloud_host=_STOCK_DRAFT_CLOUD_HOST,
                            provider_draft_id=stock_source["provider_draft_id"],
                        ))
                    except (AttributeError, ImportError, KeyError, RuntimeError, TypeError, ValueError):
                        raise _DraftFinalPreflightError(
                            "The installed Stock Seedance 2.5 builder could not prepare this Final request."
                        ) from None
            if output_flags and "seedance_stock_request" not in request_payload:
                raise _DraftFinalPreflightError("Draft Final output options require the verified company Ark Draft.")
            return self._request_json("POST", "/api/v1/generate/video", payload=request_payload, timeout=timeout,
                                      submission=True,
                                      **({"expected_auth_digest": draft_final_identity[1]} if draft_final_identity else {}),
                                      idempotency_key=str(request_payload.get("client_request_id") or ""), **queue_kwargs)
        if draft:
            if request_payload.get("quality") != "480p" or request_payload.get("resolution") != "480p":
                raise _BrokerProtocolError("Draft previews require 480p.")
            self.require_seedance_draft_features(
                timeout=min(float(timeout), 30.0),
                output_format=str(request_payload.get("output_format", DEFAULT_OUTPUT_FORMAT)),
                **({"stock_output": True, "return_last_frame": request_payload.get("return_last_frame", False)}
                   if stock_scope is not None or request_payload.get("return_last_frame") is True else {}),
            )
        task = str(request_payload.get(TASK_PARAMETER) or "").strip()
        if task:
            if task not in TASK_STORAGE_CHOICES:
                raise _BrokerProtocolError("Seedance Broker task is unsupported.")
            if task not in MODEL_TASK_CHOICES[model]:
                raise _BrokerProtocolError(
                    "Selected Seedance model does not support the requested task."
                )
        elif model == SEEDANCE_2_5_MODEL_ID:
            task = INPUT_MODE_TASKS.get(
                str(request_payload.get("input_mode") or ""),
                TASK_REFERENCE_TO_VIDEO,
            )

        requested_format = str(
            request_payload.get("output_format") or DEFAULT_OUTPUT_FORMAT
        ).strip().lower()
        requested_last_frame = request_payload.get("return_last_frame", False)
        if model == SEEDANCE_2_5_MODEL_ID:
            if requested_format not in OUTPUT_FORMAT_CHOICES:
                raise _BrokerProtocolError("Seedance output format is unsupported.")
            if not isinstance(requested_last_frame, bool):
                raise _BrokerProtocolError(
                    "Seedance return_last_frame must be a boolean."
                )
            advanced_v2 = self._seedance_v2_requested(
                task=task,
                output_format=requested_format,
                return_last_frame=requested_last_frame,
                resolution=request_payload.get("quality") or request_payload.get("resolution"),
            )
            if advanced_v2 or self._seedance_capabilities is not None:
                self.require_seedance_features(
                    model_id=model,
                    task=task,
                    output_format=requested_format,
                    return_last_frame=requested_last_frame,
                    resolution=request_payload.get("quality") or request_payload.get("resolution"),
                    timeout=min(float(timeout), 30.0),
                    refresh=True,
                    draft=bool(draft),
                )
            if advanced_v2:
                # Task is an HMB authoring value, not a Volcengine request
                # field. Stock Seedance 2.5 declares only the three reference
                # subtasks through omni_reference_task_type; text and frame
                # requests omit it and are inferred from their content roles.
                request_payload.pop(TASK_PARAMETER, None)
                omni_task = TASK_OMNI_REFERENCE_TYPES.get(task)
                if omni_task:
                    request_payload["omni_reference_task_type"] = omni_task
                else:
                    request_payload.pop("omni_reference_task_type", None)
                request_payload["output_format"] = requested_format
                request_payload["return_last_frame"] = requested_last_frame
            else:
                # Established Text/Frame v1 Broker requests remain byte-for-byte
                # compatible. Reference-to-Video is always task-declared above.
                request_payload.pop(TASK_PARAMETER, None)
                request_payload.pop("omni_reference_task_type", None)
                request_payload.pop("output_format", None)
                request_payload.pop("return_last_frame", None)
        # Capture the native, project-connected Shot before an older Broker
        # capability profile removes optional display provenance from the body.
        shot_project = (
            request_payload.get("project_selection_schema") == PROJECT_SELECTION_SCHEMA and
            request_payload.get(GENERATION_MODE_METADATA_FIELD) == "shot" and
            bool(_generation_submission_shot(request_payload.get(GENERATION_SHOT_METADATA_FIELD)))
        )
        only_project = (
            request_payload.get("project_selection_schema") in {ONLY_PROJECT_SELECTION_SCHEMA, PROJECT_SELECTION_SCHEMA} and
            request_payload.get(GENERATION_MODE_METADATA_FIELD) == "only"
        )
        requires_stock_settings = _requires_stock_seedance_settings(
            task, request_payload.get("duration_seconds"), audio=request_payload.get("audio_urls"),
            visual=request_payload.get("image_urls") or request_payload.get("video_urls"),
        )
        native_project = (
            admission is None and (shot_project or only_project) and
            getattr(_BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", False) is True
        )
        if (requires_stock_settings or stock_scope is not None) and not native_project:
            raise _StockDraftPreflightError(
                "Automatic duration and audio-only references require a verified company Ark project."
            )
        prefer_async_draft = draft and native_project and shot_project
        self._apply_generation_mode_metadata(request_payload, task=task, timeout=timeout)
        priority = request_payload.get("priority")
        if priority not in (None, 0):
            raise _BrokerProtocolError("Seedance 2.5 does not accept task priority.")
        request_payload = {
            key: value for key, value in request_payload.items() if key in model_fields
        }
        client_request_id = str(
            request_payload.get("client_request_id") or ""
        ).strip()
        if client_request_id and _TASK_ID_PATTERN.fullmatch(client_request_id) is None:
            raise _BrokerProtocolError(
                "Seedance Broker client request ID is invalid."
            )
        if native_project and client_request_id:
            request_payload, stock_scope = self._stock_generation_wire(
                request_payload, task=task, timeout=timeout, draft=draft,
                output_format=requested_format, return_last_frame=requested_last_frame, stock_scope=stock_scope,
            )
        if (requires_stock_settings or stock_scope is not None or draft and requested_last_frame) and "seedance_stock_request" not in request_payload:
            raise _StockDraftPreflightError(
                "The selected project must enable this company Ark Stock operation for these inputs."
            )
        if "seedance_stock_request" in request_payload and task != TASK_REFERENCE_TO_VIDEO:
            prefer_async_draft = False
        try:
            return self._request_json(
                "POST",
                "/api/v1/generate/video",
                payload=request_payload,
                timeout=timeout,
                submission=True,
                idempotency_key=client_request_id,
                **({"prefer_async_draft": True} if prefer_async_draft and client_request_id else {}),
                **({"expected_auth_digest": stock_scope.auth_digest} if stock_scope is not None else {}),
                **queue_kwargs,
            )
        except _DraftFinalPreflightError as exc:
            if stock_scope is None:
                raise
            raise _StockDraftPreflightError("The Broker account changed before Stock Seedance submission.") from exc

    def is_trusted_broker_url(self, url: str) -> bool:
        raw_url = str(url or "")
        candidate = urlparse(raw_url)
        broker = urlparse(self.server_url)

        def origin(parsed: Any) -> tuple[str, str, int]:
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            return parsed.scheme.lower(), (parsed.hostname or "").lower(), port

        try:
            return (
                re.fullmatch(
                    re.escape(broker.path.rstrip("/")) + r"/api/assets/[A-Za-z0-9_-]{43}", candidate.path
                )
                is not None
                and "%" not in raw_url
                and origin(candidate) == origin(broker)
                and candidate.username is None
                and candidate.password is None
                and candidate.query == ""
                and candidate.fragment == ""
            )
        except ValueError:
            return False

    def download_trusted_result(
        self,
        url: str,
        *,
        max_bytes: int,
        media_type: str = "video",
    ) -> bytes:
        if not self.is_trusted_broker_url(url):
            raise _BrokerProtocolError(
                "Broker authorization was refused for an external URL."
            )
        if media_type == "image":
            accept = "image/png,image/jpeg,application/octet-stream"
        elif media_type == "video":
            accept = "video/mp4,video/quicktime,application/octet-stream"
        else:
            raise _BrokerProtocolError("Broker result media type is invalid.")
        request = urllib.request.Request(
            url,
            headers={
                "Accept": accept,
                "Authorization": "Bearer " + self._load_access_token(),
            },
            method="GET",
        )
        try:
            with self._opener.open(request, timeout=300) as response:
                _broker_require_exact_response_url(response, request.full_url)
                raw = response.read(max_bytes + 1)
        except urllib.error.HTTPError as exc:
            raise _BrokerError(
                f"FN AI Broker result download failed with HTTP {exc.code}.",
                status_code=exc.code,
            ) from exc
        except (TimeoutError, urllib.error.URLError, OSError) as exc:
            _broker_log_transport_error(
                stage="broker_result_download",
                attempt=1,
                exc=exc,
                server_url=self.server_url,
            )
            raise _BrokerUnavailableError(
                "FN AI Broker result download failed."
            ) from exc
        if len(raw) > max_bytes:
            raise _BrokerProtocolError("Downloaded media exceeds the size limit.")
        if media_type == "video" and (
            len(raw) < 12 or raw[4:8] != b"ftyp"
        ):
            raise _BrokerProtocolError(
                "Downloaded result is not a valid video container."
            )
        if media_type == "image":
            try:
                return _normalize_returned_last_frame(raw, max_bytes=max_bytes)
            except RuntimeError as exc:
                raise _BrokerProtocolError(
                    "Downloaded result is not a valid PNG image."
                ) from exc
        return raw

class LocalReferenceVideoError(RuntimeError):
    """A selected local/project video cannot be resolved or read."""


class _UnsupportedOriginalVideoError(LocalReferenceVideoError):
    """The original must satisfy Seedance 2.5 reference-video limits."""


class _MediaDownloadSizeLimitError(RuntimeError):
    """A media response exceeded the configured download byte limit."""


class _RestoredImageChanged(ValueError):
    """A registered replacement changed after matching its original bytes."""


class _AgentResultUnavailable(RuntimeError):
    """A handled upstream failure: do not submit a replacement render."""


class HMBSeedanceGeneration(SuccessFailureNode):
    """Generate video with a supported Seedance model through FN AI Broker.

    This retains the existing HMB node identity, accepts ordered image and video
    lists from the HMB media libraries, and keeps provider credentials on the
    Broker server. Former scalar video inputs remain hidden for saved-workflow
    compatibility. No provider API key is exposed through node parameters,
    outputs, logs, or serialized workflow state.
    """

    def __init__(self, **kwargs: Any) -> None:
        metadata = kwargs.get("metadata")
        if metadata is None:
            metadata = {}
        if isinstance(metadata, dict) and "size" not in metadata:
            kwargs["metadata"] = {**metadata, "size": {"width": 750, "height": 1400}}
        super().__init__(**kwargs)
        self.category = "HMB_GP_Production"
        self.description = (
            "Generate video with a supported Seedance model through the "
            "authenticated FN AI Broker using server-managed provider credentials."
        )
        self._temporary_video_uploads: list[
            tuple[GriptapeCloudStorageDriver, Path]
        ] = []
        self._temporary_tos_video_uploads: list[tuple[Any, str, str]] = []
        self._hmb_reference_upload_lease_id = ""
        self._submission_outcome_unknown = False
        self._detached_submission_tasks: set[asyncio.Task[Any]] = set()
        self._broker_bridge_instance: _HMBAIBrokerBridge | None = None
        self._broker_action_lock = threading.Lock()
        self._broker_action_running = False
        self._generation_refresh_lock = threading.Lock()
        self._generation_refresh_running = False
        self._generation_run_active = threading.Event()
        self._hmb_draft_finalize_pending = False
        self._hmb_draft_finalize_task = None
        self._hmb_draft_final_context = None
        self._hmb_draft_controls_syncing = False
        self._hmb_draft_pending_source = {}
        self._hmb_draft_final_status_cache: dict[str, Any] = {}
        self._hmb_draft_final_status_future = None
        self._hmb_draft_final_status_scope: tuple[str, ...] = ()
        self._hmb_generation_preview_state = _seedance_generation_preview_value()
        self._hmb_generation_recovery_restore_fingerprint: (
            tuple[Any, ...] | None
        ) = None
        self._hmb_last_saved_recovery_revision = 0
        self._hmb_recovery_journal_owner_id = ""
        self._hmb_generation_started_monotonic: float | None = None
        self._hmb_generation_started_at_ms = 0
        self._hmb_generation_media_revision = 0
        self._hmb_last_success_video: VideoUrlArtifact | None = None
        self._hmb_generated_source_instance_id = str(uuid4())
        self._hmb_generated_video_source: dict[str, Any] = {}
        self._hmb_generated_video_source_published: dict[str, Any] = {}
        self._hmb_generation_run_origin: dict[str, Any] = {}
        self._hmb_review_case_id = ""
        self._hmb_review_inputs: dict[str, Any] = {}
        self._hmb_review_stage = ""
        self._hmb_review_stage_started = time.monotonic()
        self._hmb_review_stage_seconds: dict[str, float] = {}
        self._hmb_review_sync_lock = threading.Lock()
        self._hmb_review_sync_jobs: set[tuple[str, str]] = set()
        self._hmb_review_sync_epoch = 0
        self._hmb_last_success_last_frame_url: ImageUrlArtifact | None = None
        self._hmb_output_format_initial_setup_seen = False
        self._hmb_return_last_frame_initial_setup_seen = False
        self._hmb_output_contract_syncing = False
        self._hmb_pending_generation_action = False
        self._hmb_generation_action_only_update = False
        self._hmb_pending_generation_command_id = ""
        self._hmb_pending_generation_command_action = ""
        self._hmb_pending_gallery_origin = ""
        self._hmb_processed_generation_command_ids: set[str] = set()
        self._hmb_node_deleted = False
        self._hmb_my_box_controller_instance = None
        self._hmb_my_box_parameters_ready = False
        self._hmb_preflight_epoch = 0
        self._hmb_preflight_task = None
        self._hmb_preflight_command_ids: set[str] = set()
        self._hmb_preflight_active_request_id = ""
        self._hmb_preflight_client_sequences = {}
        self._hmb_preflight_active_client_session = ""
        self._hmb_preflight_publishing = False
        self._hmb_only_shot_requests: dict[str, None] = {}
        self._hmb_only_shot_catalog_task: asyncio.Task | None = None
        self._hmb_delete_parent_called = False
        self._hmb_model_migration_active = False
        self._hmb_retired_model_migration_pending = False
        self._hmb_retired_model_value = ""
        self._hmb_retired_model_replacement = False
        self._hmb_model_initial_setup_seen = False
        self._hmb_resolution_initial_setup_seen = False
        self._hmb_task_initial_setup_seen = False
        self._hmb_task_syncing = False
        self._hmb_input_mode_initial_setup_seen = False
        self._hmb_input_mode_syncing = False
        self._hmb_explicit_list_authority: set[str] = set()
        self._hmb_shot_syncing = False
        self._hmb_shared_routing_in_progress = False
        self._hmb_shot_catalog_snapshot: dict[str, Any] | None = None
        self._hmb_shot_catalog_generation = 0
        self._hmb_shot_selector_map: dict[str, dict[str, Any]] = {}
        self._hmb_shot_route_status: dict[str, Any] = {}
        self._hmb_remote_prompt_route = _seedance_remote_prompt_route_value()
        self._hmb_autoclaim_in_progress = False
        self._hmb_mode_instance_id = uuid4().hex
        self._hmb_mode_state_revision = 0
        self._hmb_mode_state_key = None

        self.add_parameter(
            ParameterString(
                name=SHOT_SELECTOR_PARAMETER,
                default_value=SHOT_ONLY_LABEL,
                tooltip="Legacy Shot selector state retained for saved-workflow compatibility.",
                allowed_modes={ParameterMode.PROPERTY},
                serializable=False,
                hide=True,
                hide_property=True,
                hide_label=True,
                traits={Options(choices=[SHOT_ONLY_LABEL])},
                ui_options={
                    "display_name": "",
                    "simple_dropdown": [SHOT_ONLY_LABEL],
                    "hide": True,
                    "hide_property": True,
                    "hide_label": True,
                    "hide_handles": True,
                    "height": 1,
                    "min_height": 0,
                    "max_height": 1,
                    "is_full_width": True,
                },
            )
        )
        for shot_parameter in (
            ParameterString(
                name=SHOT_CHANNEL_UUID_PARAMETER,
                default_value="",
                allowed_modes={ParameterMode.PROPERTY},
                hide=True,
                hide_property=True,
                hide_label=True,
                ui_options={
                    "display_name": "", "compact": True, "height": 1,
                    "min_height": 0, "max_height": 1, "is_full_width": True,
                    "hide": True, "hide_property": True, "hide_label": True,
                    "hide_handles": True,
                },
            ),
            ParameterString(
                name=SHOT_UUID_PARAMETER,
                default_value="",
                allowed_modes={ParameterMode.PROPERTY},
                hide=True,
                hide_property=True,
                hide_label=True,
                ui_options={
                    "display_name": "", "compact": True, "height": 1,
                    "min_height": 0, "max_height": 1, "is_full_width": True,
                    "hide": True, "hide_property": True, "hide_label": True,
                    "hide_handles": True,
                },
            ),
            ParameterInt(
                name=SHOT_NUMBER_PARAMETER,
                default_value=0,
                allowed_modes={ParameterMode.PROPERTY},
                hide=True,
                hide_property=True,
                hide_label=True,
                ui_options={
                    "display_name": "", "compact": True, "height": 1,
                    "min_height": 0, "max_height": 1, "is_full_width": True,
                    "hide": True, "hide_property": True, "hide_label": True,
                    "hide_handles": True,
                },
            ),
            ParameterString(
                name=SHOT_NAME_PARAMETER,
                default_value="",
                allowed_modes={ParameterMode.PROPERTY},
                hide=True,
                hide_property=True,
                hide_label=True,
                ui_options={
                    "display_name": "", "compact": True, "height": 1,
                    "min_height": 0, "max_height": 1, "is_full_width": True,
                    "hide": True, "hide_property": True, "hide_label": True,
                    "hide_handles": True,
                },
            ),
        ):
            self.add_parameter(shot_parameter)

        self.add_parameter(
            ParameterString(
                name=SHOT_PROMPT_INPUT_PARAMETER,
                default_value="",
                tooltip="Hidden exact Agent final-text dependency for the selected Shot.",
                allowed_modes={ParameterMode.INPUT},
                hide=True,
                hide_label=True,
                hide_property=True,
                ui_options={
                    "display_name": "",
                    "hide": True,
                    "hide_property": True,
                    "hide_label": True,
                    "hide_handles": True,
                    "height": 1,
                    "min_height": 0,
                    "max_height": 1,
                    "is_full_width": True,
                },
            )
        )
        hidden_shot_input_ui = {
            "display_name": "",
            "hide": True,
            "hide_property": True,
            "hide_label": True,
            "hide_handles": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "is_full_width": True,
        }
        self.add_parameter(
            Parameter(
                name=SHOT_ASSET_INPUT_PARAMETER,
                type="str",
                input_types=["str"],
                default_value="",
                tooltip=(
                    "Hidden exact ImageAsset Shot source dependency. Media is "
                    "read from the source's private atomic snapshot."
                ),
                allowed_modes={ParameterMode.INPUT},
                hide=True,
                hide_label=True,
                hide_property=True,
                ui_options=dict(hidden_shot_input_ui),
            )
        )
        self.add_parameter(
            ParameterDict(
                name=SHOT_PICKER_INPUT_PARAMETER,
                type="dict",
                input_types=["dict"],
                accept_any=False,
                default_value={},
                tooltip=(
                    "Hidden exact VideoPicker Shot source dependency. Legacy "
                    "serialized JSON is migrated to a dict; media is read from "
                    "the source's private atomic snapshot."
                ),
                allowed_modes={ParameterMode.INPUT},
                hide=True,
                hide_label=True,
                hide_property=True,
                ui_options=dict(hidden_shot_input_ui),
            )
        )
        self.add_parameter(
            ParameterDict(
                name=SHOT_FINISH_LOOK_INPUT_PARAMETER,
                type="dict",
                input_types=["dict"],
                accept_any=False,
                default_value={},
                tooltip=(
                    "Hidden exact Finish Look dependency for the selected Shot. "
                    "The public Agent prompt route remains unchanged."
                ),
                allowed_modes={ParameterMode.INPUT},
                hide=True,
                hide_label=True,
                hide_property=True,
                serializable=False,
                ui_options=dict(hidden_shot_input_ui),
            )
        )
        self.add_parameter(ParameterDict(
            name=SHOT_SOUND_INPUT_PARAMETER, type="dict", input_types=["dict"],
            accept_any=False, default_value={}, allowed_modes={ParameterMode.INPUT},
            hide=True, hide_label=True, hide_property=True, serializable=False,
            tooltip="Exact Shot Sound dependency. Reference audio informs the model; exact timing and mixing belong to local finishing.",
            ui_options=dict(hidden_shot_input_ui),
        ))
        self._hmb_sound_port_registered = True
        for name, tooltip in (
            (
                SHOT_IMAGE_INPUT_PARAMETER,
                "Hidden ordered Prompt image dependency for the selected Shot.",
            ),
            (
                SHOT_VIDEO_INPUT_PARAMETER,
                "Hidden ordered Prompt video dependency for the selected Shot.",
            ),
        ):
            self.add_parameter(
                Parameter(
                    name=name,
                    type="list[str]",
                    input_types=["list[str]"],
                    default_value=[],
                    tooltip=tooltip,
                    allowed_modes={ParameterMode.INPUT},
                    hide=True,
                    hide_property=True,
                    ui_options={
                        "display_name": "",
                        "hide": True,
                        "hide_property": True,
                        "hide_label": True,
                        "hide_handles": True,
                        "height": 1,
                        "min_height": 0,
                        "max_height": 1,
                        "is_full_width": True,
                    },
                )
            )

        shot_widget_kwargs: dict[str, Any] = {
            "name": SEEDANCE_SHOT_WIDGET_PARAMETER,
            "type": "dict",
            "input_types": ["dict"],
            "default_value": _seedance_widget_value(
                generation=self._hmb_generation_preview_state
            ),
            "tooltip": "Select one backend-verified production Shot.",
            "allowed_modes": {ParameterMode.PROPERTY},
            "serializable": False,
            "hide_label": True,
            "ui_options": {
                "display_name": "HMBSeedanceGeneration",
                "is_full_width": True,
                "height": SEEDANCE_SHOT_WIDGET_HEIGHT,
                "min_height": SEEDANCE_SHOT_WIDGET_HEIGHT,
                "max_height": SEEDANCE_SHOT_WIDGET_HEIGHT,
                "widget_height": SEEDANCE_SHOT_WIDGET_HEIGHT,
                "default_height": SEEDANCE_SHOT_WIDGET_HEIGHT,
                "preferred_height": SEEDANCE_SHOT_WIDGET_HEIGHT,
                "initial_height": SEEDANCE_SHOT_WIDGET_HEIGHT,
                "expandable": False,
                "resizable": False,
                "compact": True,
            },
        }
        try:
            if Widget is not None:
                shot_widget_parameter = Parameter(
                    **{
                        **shot_widget_kwargs,
                        "traits": {
                            Widget(
                                name=SEEDANCE_SHOT_WIDGET_NAME,
                                library=SEEDANCE_SHOT_WIDGET_LIBRARY_NAME,
                            )
                        },
                    }
                )
            else:
                shot_widget_parameter = Parameter(**shot_widget_kwargs)
        except Exception:
            shot_widget_parameter = Parameter(**shot_widget_kwargs)
            if Widget is not None:
                with suppress(Exception):
                    shot_widget_parameter.add_trait(
                        Widget(
                            name=SEEDANCE_SHOT_WIDGET_NAME,
                            library=SEEDANCE_SHOT_WIDGET_LIBRARY_NAME,
                        )
                    )
        self.add_parameter(shot_widget_parameter)

        # A separate, non-serializable property isolates inspection from Shot
        # selection, Draft/Resume commands and all generation inputs.
        preflight_kwargs = {
            "name": SEEDANCE_PREFLIGHT_PARAMETER, "type": "dict",
            "default_value": {"schema": SEEDANCE_PREFLIGHT_SCHEMA, "version": 1,
                "phase": "idle", "request_id": "", "rows": [], "issues": []},
            "allowed_modes": {ParameterMode.PROPERTY}, "serializable": False,
            "tooltip": "Read-only same-flow Shot readiness; never runs or submits a render.",
            "ui_options": {"display_name": "", "is_full_width": True, "hide_label": True,
                "hide_handles": True, "height": 38, "min_height": 38, "max_height": 38,
                "widget_height": 38, "resizable": False, "expandable": False},
        }
        if Widget is not None:
            preflight_kwargs["traits"] = {Widget(name=SEEDANCE_SHOT_WIDGET_NAME,
                library=SEEDANCE_SHOT_WIDGET_LIBRARY_NAME)}
        self.add_parameter(Parameter(**preflight_kwargs))

        # A separate, zero-height custom-widget parameter carries one-shot
        # refresh commands. Reusing HMB_SEEDANCE_SHOT_UI would make Griptape
        # reconcile the durable Shot/catalog value; programmatically clicking
        # the native ParameterButton can leave React waiting forever when its
        # SendNodeMessage response is lost. This bridge contains no task ID.
        refresh_command_kwargs: dict[str, Any] = {
            "name": SEEDANCE_REFRESH_COMMAND_PARAMETER,
            "type": "dict",
            "input_types": ["dict"],
            "default_value": _seedance_refresh_command_value(),
            "tooltip": "Ephemeral minimal command transport for existing-task retrieval.",
            "allowed_modes": {ParameterMode.PROPERTY},
            "serializable": False,
            "ui_options": {
                "display_name": "",
                "is_full_width": True,
                "height": 1,
                "min_height": 0,
                "max_height": 1,
                "widget_height": 1,
                "expandable": False,
                "resizable": False,
                "compact": True,
                "hide_label": True,
                "hide_handles": True,
            },
        }
        try:
            if Widget is not None:
                refresh_command_parameter = Parameter(
                    **{
                        **refresh_command_kwargs,
                        "traits": {
                            Widget(
                                name=SEEDANCE_SHOT_WIDGET_NAME,
                                library=SEEDANCE_SHOT_WIDGET_LIBRARY_NAME,
                            )
                        },
                    }
                )
            else:
                refresh_command_parameter = Parameter(**refresh_command_kwargs)
        except Exception:
            refresh_command_parameter = Parameter(**refresh_command_kwargs)
            if Widget is not None:
                with suppress(Exception):
                    refresh_command_parameter.add_trait(
                        Widget(
                            name=SEEDANCE_SHOT_WIDGET_NAME,
                            library=SEEDANCE_SHOT_WIDGET_LIBRARY_NAME,
                        )
                    )
        self.add_parameter(refresh_command_parameter)

        self.add_parameter(
            ParameterString(
                name="model_id",
                default_value=MODEL_NAME_SEEDANCE_2_5,
                tooltip=(
                    "Seedance 2.5 supports 4–30 second generations and optional HEVC output."
                ),
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                traits={
                    Options(
                        choices=[
                            MODEL_NAME_SEEDANCE_2_5,
                        ]
                    )
                },
                ui_options={"display_name": "Model"},
            )
        )
        broker_url_kwargs: dict[str, Any] = {
            "name": BROKER_SERVER_URL_PARAMETER,
            "default_value": _broker_display_server_url(),
            "tooltip": (
                "Shared FN AI Broker address for every Generator on this Windows account. "
                "Settings survive restarts and library updates. Clear to disconnect; "
                "existing tasks retain their original server."
            ),
            "allowed_modes": {ParameterMode.PROPERTY},
            "serializable": False,
            "ui_options": {
                "display_name": "",
                "is_full_width": True,
                "height": 1,
                "min_height": 0,
                "max_height": 1,
                "widget_height": 1,
                "expandable": False,
                "resizable": False,
                "compact": True,
                "hide_label": True,
                "hide_handles": True,
            },
        }
        try:
            if Widget is not None:
                broker_url_parameter = ParameterString(
                    **{
                        **broker_url_kwargs,
                        "traits": {
                            Widget(
                                name=SEEDANCE_SHOT_WIDGET_NAME,
                                library=SEEDANCE_SHOT_WIDGET_LIBRARY_NAME,
                            )
                        },
                    }
                )
            else:
                broker_url_parameter = ParameterString(**broker_url_kwargs)
        except Exception:
            broker_url_parameter = ParameterString(**broker_url_kwargs)
            if Widget is not None:
                with suppress(Exception):
                    broker_url_parameter.add_trait(
                        Widget(
                            name=SEEDANCE_SHOT_WIDGET_NAME,
                            library=SEEDANCE_SHOT_WIDGET_LIBRARY_NAME,
                        )
                    )
        self.add_parameter(broker_url_parameter)
        _BROKER_SETTING_NODES[str(id(self))] = self
        _broker_config.subscribe_broker_changes(self._on_shared_broker_address_changed)
        self.add_parameter(
            ParameterString(
                name="mode", default_value="Draft",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                traits={Options(choices=list(STOCK_MODE_ACTIONS))},
                tooltip="Normal generation, a 480p Draft, or Final from a completed Broker Draft.",
                ui_options={"display_name": "Mode"},
            )
        )
        self.add_parameter(
            ParameterString(
                name=TASK_PARAMETER,
                default_value=TASK_REFERENCE_TO_VIDEO,
                tooltip=(
                    "Seedance 2.5 task. Only mode keeps the authored value; a "
                    "routed Shot executes Reference to Video with its exact "
                    "same-Shot media without changing the saved task."
                ),
                allowed_modes={ParameterMode.PROPERTY},
                traits={Options(choices=list(TASK_STORAGE_CHOICES))},
                ui_options={
                    "display_name": "Task",
                    "simple_dropdown": list(
                        MODEL_TASK_CHOICES[SEEDANCE_2_5_MODEL_ID]
                    ),
                },
            )
        )
        shot_picker = Parameter(
            name=SEEDANCE_ONLY_SHOT_PARAMETER,
            type="dict",
            input_types=["dict"],
            default_value={"schema": SEEDANCE_ONLY_SHOT_SCHEMA},
            allowed_modes={ParameterMode.PROPERTY},
            serializable=False,
            hide_label=True,
            ui_options={"display_name": "프로젝트 · 샷 선택", "hide_label": True, "hide_handles": True,
                        "is_full_width": True, "height": 38, "min_height": 38, "max_height": 38,
                        "widget_height": 38, "expandable": False, "resizable": False},
        )
        if Widget is not None:
            shot_picker.add_trait(Widget(name=SEEDANCE_SHOT_WIDGET_NAME, library=SEEDANCE_SHOT_WIDGET_LIBRARY_NAME))
        self.add_parameter(shot_picker)
        # Keep private Only controls beside its explicit selection. The native
        # status/Broker/recovery footer must remain the final UI children.
        _my_box_node.install_parameters(self)
        self.add_parameter(
            ParameterString(
                name="input_mode",
                default_value=INPUT_MODE_MULTIMODAL_REFERENCES,
                tooltip=(
                    "Saved workflow input mode. Use Task to select references and frame roles."
                ),
                allowed_modes={ParameterMode.PROPERTY},
                hide=True,
                hide_property=True,
                hide_label=True,
                traits={
                    Options(
                        choices=[
                            INPUT_MODE_TEXT_ONLY,
                            INPUT_MODE_FIRST_LAST_FRAME,
                            INPUT_MODE_MULTIMODAL_REFERENCES,
                        ]
                    )
                },
                ui_options={
                    "display_name": "",
                    "hide": True,
                    "hide_property": True,
                    "hide_label": True,
                    "hide_handles": True,
                    "simple_dropdown": [
                        INPUT_MODE_TEXT_ONLY,
                        INPUT_MODE_FIRST_LAST_FRAME,
                        INPUT_MODE_MULTIMODAL_REFERENCES,
                    ],
                },
            )
        )
        self.add_parameter(
            ParameterString(
                name="prompt",
                default_value="",
                tooltip=(
                    "Text prompt for the selected Seedance model. Enter it directly or "
                    "manually connect an HMBAgentLibrary output. Shot media is resolved "
                    "independently from ImageAsset and VideoPicker."
                ),
                multiline=True,
                placeholder_text="Describe the desired video...",
                allowed_modes={ParameterMode.PROPERTY, ParameterMode.INPUT},
                allow_output=False,
                ui_options={"display_name": "Prompt"},
            )
        )
        hidden_routing_control_ui = {
            "display_name": "",
            "hide": True,
            "hide_property": True,
            "hide_label": True,
            "hide_handles": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "is_full_width": True,
        }
        self.add_parameter(
            ParameterBool(
                name=SHOT_AUTOCLAIM_ENABLED_PARAMETER,
                default_value=True,
                allowed_modes={ParameterMode.PROPERTY},
                hide=True,
                hide_property=True,
                hide_label=True,
                ui_options=dict(hidden_routing_control_ui),
            )
        )
        self.add_parameter(
            ParameterImage(
                name="first_frame",
                default_value=None,
                tooltip="First-frame image for First/Last Frame mode.",
                allowed_modes={ParameterMode.INPUT},
                hide_property=True,
                ui_options={
                    "display_name": "First Frame",
                    "hide_property": True,
                },
            )
        )
        self.add_parameter(
            ParameterImage(
                name="last_frame",
                default_value=None,
                tooltip="Optional last-frame image for First/Last Frame mode.",
                allowed_modes={ParameterMode.INPUT},
                hide_property=True,
                ui_options={
                    "display_name": "Last Frame",
                    "hide_property": True,
                },
            )
        )
        self.add_parameter(
            ParameterList(
                name="reference_images",
                # Keep the graph payload list[str]-compatible while giving
                # each stock list row the native image handle colour.
                type="ImageUrlArtifact",
                input_types=[
                    "str",
                    "ImageUrlArtifact",
                    "ImageArtifact",
                    "BytePlusImageAssetReference",
                ],
                output_type="str",
                default_value="",
                tooltip=(
                    "Ordered reference images for Only mode. Add individual items or "
                    "connect HMBImageAssetLibrary's complete list to the top handle. "
                    "List order becomes Seedance image order."
                ),
                allowed_modes={ParameterMode.INPUT},
                hide=False,
                ui_options={
                    "display_name": "Reference Images",
                    "hide": False,
                    "hide_property": True,
                    "hide_label": False,
                    "hide_handles": False,
                },
                max_items=MAX_REFERENCE_IMAGES,
            )
        )

        # Keep the former three scalar ports registered but hidden so workflows
        # saved with those exact parameter names continue to resolve. New HMB
        # workflows use the ordered VIDEO_REFERENCES list below.
        for index in range(1, LEGACY_VIDEO_REFERENCE_SLOTS + 1):
            video_parameter = Parameter(
                name=f"reference_video_{index}",
                type="VideoUrlArtifact",
                input_types=[
                    "VideoUrlArtifact",
                    "BytePlusVideoAssetReference",
                ],
                default_value="",
                tooltip=(
                    f"Optional reference video {index}. Render inputs are staged in Griptape Cloud."
                ),
                allowed_modes={ParameterMode.INPUT},
                hide_property=True,
                hide=True,
                ui_options={
                    "display_name": f"Legacy Reference Video {index}",
                    "hide": True,
                    "hide_property": True,
                },
            )
            self.add_parameter(video_parameter)
            video_parameter.set_badge(
                variant="cloud-upload",
                title="Media Upload",
                message=(
                    "Render reference files are uploaded to Griptape Cloud. Seedance reads the signed links."
                ),
                hide_clear_button=False,
            )

        # The Picker publishes one ordered list. Reusing the existing HMB list
        # name also restores workflows created before the temporary scalar UI.
        self.add_parameter(
            ParameterList(
                name=VIDEO_REFERENCES_PARAMETER,
                # Keep the graph payload list[str]-compatible while giving
                # each stock list row the native video handle colour.
                type="VideoUrlArtifact",
                input_types=[
                    "str",
                    "VideoUrlArtifact",
                    "BytePlusVideoAssetReference",
                ],
                output_type="str",
                default_value="",
                tooltip=(
                    "Ordered reference videos for Only mode. Add individual items or "
                    "connect HMBVideoPickerLibrary's complete list to the top handle. "
                    "Picker selection order becomes Seedance order."
                ),
                allowed_modes={ParameterMode.INPUT},
                hide=False,
                ui_options={
                    "display_name": "Reference Videos",
                    "hide": False,
                    "hide_property": True,
                    "hide_label": False,
                    "hide_handles": False,
                },
                max_items=MAX_VIDEO_REFERENCES,
            )
        )
        self.get_parameter_by_name(VIDEO_REFERENCES_PARAMETER).set_badge(
            variant="cloud-upload", title="Media Upload", hide_clear_button=False,
            message=("Seedance reads reference videos through a public URL. "
                     "Local videos use the selected upload service (Griptape Cloud or TOS)."),
        )
        self.add_parameter(
            ParameterList(
                name="reference_audio",
                # This was already inferred from the first input type. Make it
                # explicit so the stock audio handle remains orange if the
                # compatibility input ordering changes later.
                type="AudioArtifact",
                input_types=[
                    "AudioArtifact",
                    "AudioUrlArtifact",
                    "str",
                    "BytePlusAudioAssetReference",
                ],
                default_value=[],
                tooltip=(
                    "Optional ordered reference audio. Seedance 2.5 accepts up to "
                    "10 files with at least one reference image or video."
                ),
                allowed_modes={ParameterMode.INPUT},
                hide=False,
                ui_options={
                    "display_name": "Reference Audio",
                    "hide": False,
                    "hide_property": True,
                    "hide_label": False,
                    "hide_handles": False,
                },
                max_items=MAX_REFERENCE_AUDIO,
            )
        )

        with ParameterGroup(name="Generation Settings") as generation_settings:
            ParameterString(
                name=ONLY_PROJECT_PARAMETER,
                default_value=ONLY_PROJECT_UNSELECTED,
                tooltip="Only render destination when an ImageAsset project is not connected.",
                allowed_modes={ParameterMode.PROPERTY},
                ui_options={"display_name": "출력 프로젝트 (Only)", "simple_dropdown": list(ONLY_PROJECT_CHOICES)},
            )
            ParameterString(
                name="resolution",
                default_value=MODEL_DEFAULT_RESOLUTIONS[SEEDANCE_2_5_MODEL_ID],
                tooltip=(
                    "Seedance 2.5 starts with a 480p Draft in MOV. "
                    "Seedance 2.5 일반 생성 4K · 10-bit HEVC. Volcengine 공식 단가(100만 토큰당) "
                    "입력 영상 없음 31 CNY, 입력 영상 포함 19 CNY. "
                    "16:9 5초, 입력 영상 없음 기준 약 30.13 CNY."
                ),
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                traits={Options(choices=list(MODEL_RESOLUTIONS[SEEDANCE_2_5_MODEL_ID]))},
            )
            ParameterString(
                name="draft_action", default_value=DRAFT_ACTION_PREVIEW,
                tooltip=("Seedance 2.5 Only or Shot at 480p. MOV is the default; an explicit MP4-only provider support list uses MP4. "
                         "After reviewing the Draft, choose 1080p or 4K in the Generator header, then press Generate (생성). "
                         "Both stages are separate paid renders. No automatic final render is submitted."),
                allowed_modes={ParameterMode.PROPERTY},
                traits={Options(choices=list(DRAFT_ACTION_CHOICES))},
                ui_options={"display_name": "Draft Action", "simple_dropdown": [DRAFT_ACTION_OFF, DRAFT_ACTION_PREVIEW]},
                hide=True,
            )
            ParameterString(
                name="ratio",
                default_value="16:9",
                tooltip="Output aspect ratio.",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                traits={Options(choices=list(RATIOS))},
            )
            ParameterInt(
                name="duration",
                default_value=4,
                tooltip=(
                    "Generation uses 4–30 seconds. Supported company Ark Stock renders can use -1 for Auto. "
                    "Video Editing preserves the source duration."
                ),
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                # The storage choices preserve saved duration until the task is known
                # regardless of parameter order.
                # The visible dropdown is narrowed per model below.
                traits={
                    Options(
                        choices=list(DURATION_STORAGE_CHOICES)
                    )
                },
                ui_options={
                    "simple_dropdown": list(
                        MODEL_DURATION_CHOICES[SEEDANCE_2_5_MODEL_ID]
                    )
                },
            )
            ParameterBool(
                name="generate_audio",
                default_value=False,
                tooltip="Generate audio with the video. An enabled Sound reference bound in this Shot's HMB Prompt turns it on automatically.",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            )
            ParameterBool(
                name=PROMPT_SOUND_AUDIO_DISPLAY_PARAMETER,
                display_name="Generate Audio",
                tooltip="On while this Shot's HMB Prompt contains an enabled Sound reference.",
                allowed_modes={ParameterMode.PROPERTY},
                default_value=None,
                on_label="On",
                settable=False,
                serializable=False,
                hide=True,
                ui_options={"readonly": True},
            )
            ParameterString(
                name="output_format",
                default_value=NEW_NODE_OUTPUT_FORMAT,
                tooltip=(
                    "Seedance 2.5 output container. New nodes default to MOV for "
                    "post-production and may require an external "
                    "HEVC-capable player."
                ),
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                traits={Options(choices=list(OUTPUT_FORMAT_CHOICES))},
                ui_options={
                    "display_name": "Output Format",
                    "simple_dropdown": list(OUTPUT_FORMAT_CHOICES),
                },
                hide=True,
            )
        self.add_node_element(generation_settings)

        with ParameterGroup(name="Volcengine Advanced") as advanced_settings:
            ParameterString(
                name="draft_job_id", default_value="",
                tooltip=("Completed Draft LOCAL Broker job ID (job-...). Stored after Draft success. "
                         "Finalization reuses its original prompt/media/settings on the Broker; "
                         "The Broker gives each Draft its expiration. The reuse window starts at Draft creation "
                         "(13 days on updated servers, 7 days on legacy servers)."),
                allowed_modes={ParameterMode.PROPERTY},
                ui_options={"display_name": "Draft Broker Job ID", "readonly": True}, hide=True,
            )
            ParameterDict(
                name=DRAFT_SOURCE_PARAMETER, default_value={},
                allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_label=True, hide_property=True,
                ui_options={"hide": True, "hide_property": True, "hide_label": True, "hide_handles": True},
            )
            ParameterDict(
                name=DRAFT_SOURCES_PARAMETER, default_value={"version": 1, "sources": {}},
                allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_label=True, hide_property=True,
                ui_options={"hide": True, "hide_property": True, "hide_label": True, "hide_handles": True},
            )
            ParameterDict(
                name=COMPLETED_RENDER_INPUTS_PARAMETER, default_value={},
                allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_label=True, hide_property=True,
                ui_options={"hide": True, "hide_property": True, "hide_label": True, "hide_handles": True},
            )
            ParameterDict(
                name=ONLY_REFERENCE_DIGESTS_PARAMETER, default_value={},
                allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_label=True, hide_property=True,
                ui_options={"hide": True, "hide_property": True, "hide_label": True, "hide_handles": True},
            )
            ParameterString(
                name=DRAFT_OWNER_PARAMETER, default_value=str(uuid4()),
                allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_label=True, hide_property=True,
                ui_options={"hide": True, "hide_property": True, "hide_label": True, "hide_handles": True},
            )
            ParameterString(
                name="resume_generation_id",
                default_value="",
                tooltip=(
                    "Resume polling and download for an existing FN AI Broker task ID. "
                    "When set, this node skips the billable create-task POST."
                ),
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                ui_options={"display_name": "Resume Task ID"},
            )
            ParameterBool(
                name="watermark",
                default_value=False,
                tooltip="Add the provider watermark.",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            )
            ParameterBool(
                name="return_last_frame",
                default_value=False,
                tooltip=(
                    "Seedance 2.5 only: download the generated last frame into "
                    "a verified local PNG output. No signed provider URL is saved."
                ),
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                hide=True,
            )
            ParameterInt(
                name="execution_expires_after",
                default_value=172800,
                tooltip="Provider task expiry in seconds (3600-259200).",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            )
            ParameterInt(
                name="priority",
                default_value=0,
                tooltip=(
                    "Reserved for old saved workflows."
                ),
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            )
            ParameterInt(
                name="poll_interval_seconds",
                default_value=30,
                tooltip="Seconds between task status checks.",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            )
            ParameterInt(
                name="generation_timeout_seconds",
                default_value=3600,
                tooltip="Maximum local polling time in seconds.",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            )
            ParameterBool(
                name="auto_publish_local_videos",
                default_value=True,
                tooltip="Render reference files use Griptape Cloud.",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                ui_options={"display_name": "Auto Publish Local Videos"},
            )
            ParameterString(
                name="local_video_upload_service",
                default_value=LOCAL_VIDEO_UPLOAD_TOS,
                tooltip="Griptape Cloud and Volcengine TOS use the company Broker. BytePlus Use Token uses the installed Standard Seedance node and your Griptape account.",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                traits={Options(choices=list(LOCAL_VIDEO_UPLOAD_SERVICES))},
                ui_options={"display_name": "Render Route"},
            )
            ParameterString(
                name=_managed_seedance.DRAFT_INPUT, default_value="",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY}, hide=True,
                ui_options={"display_name": "BytePlus Draft Task ID"},
            )
            ParameterString(
                name=_managed_seedance.FINAL_RESOLUTION, default_value="1080p",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY}, hide=True,
                traits={Options(choices=list(DRAFT_FINAL_RESOLUTIONS))},
                ui_options={"display_name": "BytePlus Final Resolution"},
            )
            ParameterString(
                name=_managed_seedance.DRAFT_OUTPUT, default_value="",
                allowed_modes={ParameterMode.OUTPUT, ParameterMode.PROPERTY}, settable=False, hide=True,
                ui_options={"display_name": "BytePlus Completed Draft Task ID"},
            )
            ParameterDict(
                name=_managed_seedance.CHECKPOINT, default_value={},
                allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_label=True, hide_property=True,
            )
            ParameterString(
                name="tos_region",
                default_value=DEFAULT_TOS_REGION,
                tooltip="Region of the private TOS bucket.",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                ui_options={"display_name": "TOS Region"},
            )
            ParameterString(
                name="tos_endpoint",
                default_value=DEFAULT_TOS_ENDPOINT,
                tooltip="Public HTTPS endpoint for the TOS bucket region.",
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                ui_options={"display_name": "TOS Endpoint"},
            )
            ParameterInt(
                name="tos_url_validity_seconds",
                default_value=DEFAULT_TOS_URL_VALIDITY_SECONDS,
                tooltip=(
                    "Validity of the temporary signed HTTPS URL. 86400 seconds "
                    "is recommended so queued tasks have time to fetch the references."
                ),
                allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
                ui_options={"display_name": "TOS URL Validity (seconds)"},
            )
        advanced_settings.ui_options = {"collapsed": True}
        self.add_node_element(advanced_settings)

        self.add_parameter(
            ParameterDict(
                name="provider_response",
                default_value=None,
                tooltip="Safe FN AI Broker task metadata without credential fields.",
                allowed_modes={ParameterMode.OUTPUT},
                settable=False,
                hide_property=True,
                hide=True,
            )
        )
        self.add_parameter(
            ParameterVideo(
                name="video_url",
                default_value=None,
                tooltip=(
                    "Downloaded local MP4/MOV preview; use the video_url output "
                    "connector for connections. Some 10-bit HEVC MOV files require an "
                    "external player even when the file saved successfully."
                ),
                allowed_modes={ParameterMode.PROPERTY},
                settable=False,
                # Rendering progress is shown by the HMB overlay. Pulsing this
                # read-only retained preview also leaves the native player in
                # its loading state while a different result is being prepared.
                pulse_on_run=False,
                clickable_file_browser=False,
                ui_options={"display_name": "Video"},
            )
        )
        self.add_parameter(
            Parameter(
                name="VIDEO_OUT",
                type="VideoUrlArtifact",
                output_type="VideoUrlArtifact",
                default_value=None,
                tooltip="HMB alias of the verified local MP4/MOV output.",
                allowed_modes={ParameterMode.OUTPUT},
                settable=False,
                hide=False,
                hide_property=True,
                hide_label=False,
                ui_options={
                    "display_name": "video_url",
                    "pulse_on_run": True,
                    # Griptape classifies every VideoUrlArtifact as an
                    # expandable media row even when its property editor is
                    # hidden. Keep this output-only alias in a normal grid
                    # row so its cable endpoint stays centred on its label.
                    "grid_item": True,
                    "hide": False,
                    "hide_property": True,
                    "hide_label": False,
                    "hide_handles": False,
                },
            )
        )
        self.add_parameter(
            ParameterImage(
                name="last_frame_url",
                default_value=None,
                tooltip="Verified local PNG of the generated last frame.",
                allowed_modes={ParameterMode.OUTPUT},
                settable=False,
                hide=True,
                ui_options={"display_name": "Last Frame Image"},
            )
        )
        self.add_parameter(
            ParameterDict(
                name=GENERATED_VIDEO_SOURCE_PARAMETER,
                default_value={},
                tooltip="Verified completed video with its immutable generation Shot identity.",
                allowed_modes={ParameterMode.PROPERTY, ParameterMode.OUTPUT},
                settable=False,
                hide=True, hide_property=True, hide_label=True,
                ui_options={"hide": True, "hide_property": True, "hide_handles": True},
            )
        )
        self.add_parameter(ParameterDict(
            name=GENERATION_SOUND_STORE_PARAMETER, default_value={},
            tooltip="Effective Sound controls bound to completed local video jobs; retained across Save/Reopen.",
            allowed_modes={ParameterMode.PROPERTY}, settable=False, serializable=True,
            hide=True, hide_property=True, hide_label=True,
            ui_options={"hide": True, "hide_property": True, "hide_handles": True},
        ))
        self._output_file = ProjectFileParameter(
            node=self,
            name="output_file",
            default_filename=f"volcengine_seedance_video.{NEW_NODE_OUTPUT_FORMAT}",
        )
        self._output_file.add_parameter()
        self._last_frame_file = ProjectFileParameter(
            node=self,
            name="last_frame_file",
            default_filename=LAST_FRAME_FILENAME,
            ui_options={"hide": True},
        )
        self._last_frame_file.add_parameter()
        self._create_status_parameters(
            result_details_tooltip=(
                "FN AI Broker task result, local output path, or a safe error message."
            ),
            result_details_placeholder="Generation status will appear here.",
            parameter_group_initially_collapsed=True,
        )
        status_group = self.status_component.get_parameter_group()
        status_group.add_child(
            ParameterString(
                name="generation_id",
                default_value="",
                tooltip=(
                    "FN AI Broker task ID. Preserved so an accepted task can be "
                    "retrieved without another create request."
                ),
                allowed_modes={ParameterMode.OUTPUT},
                settable=False,
                hide=False,
                hide_property=False,
                ui_options={"display_name": "Task ID"},
            )
        )
        status_group.add_child(
            ParameterString(
                name="generation_status",
                default_value="",
                tooltip="Latest known FN AI Broker task status.",
                allowed_modes={ParameterMode.OUTPUT},
                settable=False,
            )
        )
        status_group.add_child(
            ParameterButton(
                name="generation_refresh",
                label="Refresh / Retrieve Result",
                icon="refresh-cw",
                variant="secondary",
                full_width=True,
                tooltip=(
                    "Re-check this exact Broker task. Refresh never submits a "
                    "replacement render or creates a second charge."
                ),
                on_click=self._on_refresh_clicked,
                # Keep the Status fallback visible even after a completed video
                # has replaced the viewport recovery overlay.  The callback
                # acknowledges immediately and schedules a same-task-only
                # refresh, so this control never creates a replacement render.
                state="normal",
                hide=False,
                hide_property=False,
                serializable=False,
            )
        )
        with ParameterGroup(name="AI Broker", collapsed=True) as broker_group:
            ParameterString(
                name="broker_connection_status",
                default_value="Not checked",
                tooltip="Current FN AI Broker authentication state.",
                allowed_modes={ParameterMode.PROPERTY},
                settable=False,
                serializable=False,
                ui_options={"display_name": "connection_status"},
            )
            ParameterString(
                name="broker_account",
                default_value="—",
                tooltip="Connected Broker account display name.",
                allowed_modes={ParameterMode.PROPERTY},
                settable=False,
                serializable=False,
                ui_options={"display_name": "account"},
            )
            self._broker_connect_button = ParameterButton(
                name="broker_connect_refresh",
                label="Connect / Refresh",
                icon="refresh-cw",
                variant="secondary",
                full_width=True,
                tooltip=(
                    "Use the saved permanent token, or open the one-time Broker "
                    "authorization page when this Windows account is not connected."
                ),
                on_click=self._on_broker_connect_clicked,
            )
            ParameterString(
                name="broker_notice",
                default_value=(
                    "Sign up once in the Browser. This Windows account stores only "
                    "a protected permanent access token; provider credentials and "
                    "usage controls remain on the Broker server."
                ),
                tooltip="FN AI Broker credential boundary.",
                allowed_modes={ParameterMode.PROPERTY},
                settable=False,
                serializable=False,
                multiline=True,
                ui_options={"display_name": ""},
            )
        self.add_node_element(broker_group)

        # Unlike the browser preview and one-shot command parameters, this
        # bounded checkpoint is serialized with the workflow. It contains no
        # prompt, media, signed URL, provider body, or credential. Its sole
        # purpose is to recover the same paid Broker task after a hard restart.
        #
        # Keep it as the final node parameter. Griptape Nodes 0.95.1 replays
        # saved parameter commands sequentially; placing this hydration
        # sentinel after video/status outputs guarantees that the recovery UI
        # observes the fully restored local artifact before deciding whether a
        # same-task retrieval button is required.
        self.add_parameter(
            ParameterDict(
                name=SEEDANCE_RECOVERY_PARAMETER,
                default_value=_seedance_recovery_value({"journal_id": str(uuid4())}),
                tooltip="Durable same-task Seedance crash recovery checkpoint.",
                allowed_modes={ParameterMode.PROPERTY},
                settable=False,
                serializable=True,
                hide=True,
                hide_property=True,
                hide_label=True,
                ui_options={
                    "display_name": "",
                    "hide": True,
                    "hide_property": True,
                    "hide_label": True,
                    "hide_handles": True,
                    "height": 1,
                    "min_height": 0,
                    "max_height": 1,
                    "is_full_width": True,
                },
            )
        )
        self._claim_generation_recovery_journal(
            _seedance_recovery_value(self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER))
        )
        self._hmb_my_box_parameters_ready = True
        self._update_parameter_visibility()
        _shot_routing.schedule_post_registration_reconcile(self)

    def _hmb_my_box_controller(self) -> Any:
        controller = getattr(self, "_hmb_my_box_controller_instance", None)
        if controller is None:
            controller = _my_box_node.MyBoxController(self,
                broker_factory=getattr(self, "_hmb_my_box_broker_factory", None),
                journal_root=getattr(self, "_hmb_my_box_journal_root", None))
            self._hmb_my_box_controller_instance = controller
        return controller

    def _hmb_my_box_existing_task(self) -> bool:
        controller = getattr(self, "_hmb_my_box_controller_instance", None)
        return bool((controller is not None and controller.handles_existing())
            or str(self.parameter_output_values.get("generation_id") or "").startswith("job-mybox-"))

    @staticmethod
    def _shot_uuid(value: Any) -> str:
        text = str(value or "").strip().casefold()
        return text if re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
            text,
        ) else ""

    @staticmethod
    def _canonical_sha256(value: Any) -> str:
        return hashlib.sha256(
            json.dumps(
                value,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

    @classmethod
    def _validate_shot_catalog_snapshot(cls, value: Any) -> dict[str, Any]:
        required = {
            "schema", "version", "publisher_instance_uuid", "channel_uuid",
            "generation", "metadata_sha256", "shots",
        }
        if not isinstance(value, dict) or set(value) != required:
            raise RuntimeError("HMB Shot catalog has unknown or missing fields.")
        if value.get("schema") != "hmb-shot-routing-catalog" or value.get("version") != 1:
            raise RuntimeError("HMB Shot catalog schema is invalid.")
        publisher = cls._shot_uuid(value.get("publisher_instance_uuid"))
        channel = cls._shot_uuid(value.get("channel_uuid"))
        generation = value.get("generation")
        if (
            not publisher or not channel
            or not isinstance(generation, int) or isinstance(generation, bool)
            or generation <= 0
        ):
            raise RuntimeError("HMB Shot catalog publisher identity is invalid.")
        raw_shots = value.get("shots")
        if (
            not isinstance(raw_shots, list)
            or not 1 <= len(raw_shots) <= SHOT_ROUTING_MAX_SHOTS
        ):
            raise RuntimeError("HMB Shot catalog collections are invalid.")
        shots: list[dict[str, Any]] = []
        shot_ids: set[str] = set()
        numbers: set[int] = set()
        for raw in raw_shots:
            if not isinstance(raw, dict) or set(raw) != {
                "shot_uuid", "number", "name", "revision",
            }:
                raise RuntimeError("HMB Shot catalog record is invalid.")
            shot_uuid = cls._shot_uuid(raw.get("shot_uuid"))
            number = raw.get("number")
            revision = raw.get("revision")
            name = str(raw.get("name") or "").strip()
            if (
                not shot_uuid or shot_uuid in shot_ids or not name
                or not isinstance(raw.get("name"), str)
                or raw.get("name") != name
                or len(name) > 128
                or not isinstance(number, int) or isinstance(number, bool)
                or not 1 <= number <= SHOT_ROUTING_MAX_SHOTS or number in numbers
                or not isinstance(revision, int) or isinstance(revision, bool) or revision < 0
            ):
                raise RuntimeError("HMB Shot catalog identity/revision is invalid.")
            shot_ids.add(shot_uuid)
            numbers.add(number)
            shots.append({
                "shot_uuid": shot_uuid,
                "number": number,
                "name": name,
                "revision": revision,
            })
        metadata_document = {
            "channel_uuid": channel,
            "generation": generation,
            "shots": shots,
        }
        metadata_hash = str(value.get("metadata_sha256") or "").strip().casefold()
        if metadata_hash != cls._canonical_sha256(metadata_document):
            raise RuntimeError("HMB Shot catalog metadata hash does not match.")
        return {
            **deepcopy(value),
            "publisher_instance_uuid": publisher,
            "channel_uuid": channel,
            "shots": shots,
            "metadata_sha256": metadata_hash,
        }

    def _set_shot_value(
        self,
        name: str,
        value: Any,
        *,
        emit_change: bool = False,
    ) -> None:
        if self.get_parameter_value(name) == value:
            return
        try:
            self.set_parameter_value(name, value, emit_change=emit_change)
        except TypeError:
            self.set_parameter_value(name, value)

    def _set_hidden_control_value(self, name: str, value: Any) -> None:
        """Persist one hidden routing control without exposing a graph handle."""

        if self.get_parameter_value(name) == value:
            return
        try:
            self.set_parameter_value(name, value, emit_change=False)
        except TypeError:
            self.set_parameter_value(name, value)

    def _set_seedance_shot_choices(self, labels: list[str]) -> None:
        # Prompt-only generation is always available.  Remote Shot choices are
        # appended only when at least one exact same-flow media publisher is
        # available; no placeholder can accidentally become an executable Shot.
        choices = [SHOT_ONLY_LABEL, *list(labels)]
        parameter = self.get_parameter_by_name(SHOT_SELECTOR_PARAMETER)
        if parameter is None:
            return
        for child in getattr(parameter, "_children", ()):
            if isinstance(child, Options):
                with suppress(Exception):
                    child.choices = choices
        parameter.ui_options = {
            **dict(getattr(parameter, "ui_options", {}) or {}),
            "simple_dropdown": choices,
        }

    def _hmb_other_seedance_shot_claims(
        self,
        channel_uuid: str = "",
    ) -> set[tuple[str, str]]:
        """Return exact Shot claims owned by other Seedance nodes in this flow."""

        claims: set[tuple[str, str]] = set()
        try:
            same_flow = getattr(_shot_routing, "_same_flow_nodes")
            _flow_name, nodes = same_flow(self)
        except Exception:
            return claims
        for candidate in nodes:
            if candidate is self or bool(getattr(candidate, "_hmb_node_deleted", False)):
                continue
            getter = getattr(candidate, "_hmb_shot_channel_subscription", None)
            if not callable(getter):
                continue
            try:
                subscription = getter()
            except Exception:
                continue
            if (isinstance(subscription, dict)
                    and subscription.get("participant_kind") == "seedance"
                    and not subscription.get("enabled")):
                suspended = getattr(candidate, "_hmb_suspended_shot_identity", None)
                if isinstance(suspended, dict):
                    subscription = {**subscription, **suspended, "enabled": True}
            if (
                isinstance(subscription, dict)
                and subscription.get("participant_kind") == "seedance"
                and subscription.get("enabled")
                and subscription.get("channel_uuid")
                and subscription.get("shot_uuid")
                and (
                    not channel_uuid
                    or subscription.get("channel_uuid") == channel_uuid
                )
            ):
                claims.add(
                    (
                        str(subscription["channel_uuid"]),
                        str(subscription["shot_uuid"]),
                    )
                )
        return claims

    def _hmb_available_seedance_shot_catalog(
        self,
        snapshot: Any,
    ) -> dict[str, Any]:
        """Expose Shots backed by one or both exact same-flow media sources."""

        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("shots"), list):
            return {}
        channel_uuid = str(snapshot.get("channel_uuid") or "")
        source_counts = {"image_asset": 0, "video_picker": 0}
        try:
            same_flow = getattr(_shot_routing, "_same_flow_nodes")
            _flow_name, nodes = same_flow(self)
        except Exception:
            nodes = []
        for candidate in nodes:
            if bool(getattr(candidate, "_hmb_node_deleted", False)):
                continue
            getter = getattr(candidate, "_hmb_shot_channel_subscription", None)
            if not callable(getter):
                continue
            try:
                subscription = getter()
            except Exception:
                continue
            if (
                not isinstance(subscription, dict)
                or not subscription.get("enabled")
                or subscription.get("channel_uuid") != channel_uuid
            ):
                continue
            participant_kind = str(
                subscription.get("participant_kind") or ""
            )
            if participant_kind in source_counts:
                source_counts[participant_kind] += 1
        if (
            any(count > 1 for count in source_counts.values())
            or not any(count == 1 for count in source_counts.values())
        ):
            return {}
        claimed = {
            shot_uuid
            for claim_channel, shot_uuid in self._hmb_other_seedance_shot_claims(
                channel_uuid
            )
            if claim_channel == channel_uuid
        }
        current = self._shot_identity()
        current_uuid = (
            current["shot_uuid"]
            if current["channel_uuid"] == channel_uuid
            else ""
        )
        shots = [
            deepcopy(item)
            for item in snapshot["shots"]
            if isinstance(item, dict)
            and (
                str(item.get("shot_uuid") or "") not in claimed
                or str(item.get("shot_uuid") or "") == current_uuid
            )
        ]
        return {**deepcopy(snapshot), "shots": shots} if shots else {}

    def _current_recovery_output_file(self) -> str:
        raw = self.get_parameter_value("output_file")
        location = getattr(raw, "location", getattr(raw, "value", raw))
        text = str(location or "").strip()
        if (
            len(text) > 4096
            or text.lower().startswith(("http://", "https://", "data:"))
        ):
            return ""
        return text

    def _build_recovery_output_destination(
        self,
        checkpoint: dict[str, Any],
    ) -> Any:
        """Rebuild the submitted task's saved output target, not today's UI value."""

        persisted = _seedance_recovery_value(
            self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER)
        )
        checkpoint_task_id = str(checkpoint.get("task_id") or "").strip()
        output_file = str(persisted.get("output_file") or "").strip()
        if (checkpoint_task_id and persisted.get("task_id") == checkpoint_task_id
                and persisted.get("draft_action") in {DRAFT_ACTION_PREVIEW, DRAFT_ACTION_FINAL}):
            if not output_file:
                raise _BrokerProtocolError("The saved Draft output path is unavailable. No new render was submitted.")
            # Refresh and explicit Resume share the exact paid-stage path and
            # reject collisions instead of inheriting project overwrite policy.
            return _SeedanceDraftOutputDestination(output_file)
        if (
            not checkpoint_task_id
            or persisted.get("task_id") != checkpoint_task_id
            or not output_file
        ):
            # v0.6.46 and older workflows only have legacy output fields. Their
            # live ProjectFileParameter may be connected to a destination
            # provider, so preserve that host contract rather than synthesizing
            # a new destination from the migration-only recovery view.
            return self._output_file.build_file()
        situation = str(
            getattr(
                self._output_file,
                "_situation_name",
                ProjectFileParameter.DEFAULT_SITUATION,
            )
            or ProjectFileParameter.DEFAULT_SITUATION
        )
        return ProjectFileDestination.from_situation(
            output_file,
            situation,
            node_name=self.name,
        )

    def _submission_start_is_authorized(
        self,
        *,
        require_registered: bool,
    ) -> bool:
        """Fail closed when Stop/delete wins before the billable POST starts."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return False
        if bool(getattr(self, "is_cancellation_requested", False)):
            return False
        self._assert_operation_project_selection()
        context = getattr(self, "_hmb_draft_final_context", None)
        if isinstance(context, dict):
            try:
                source = self._validated_draft_final_source(context["source"], allow_reserved=True, resolution=context["params"]["resolution"])
                if self._draft_source_record().get("draft_job_id") != source["draft_job_id"]:
                    return False
            except (ValueError, RuntimeError):
                return False
        return bool(
            not require_registered
            or self._runtime_node_is_live(require_registered=True)
        )

    async def _discard_unsent_generation_checkpoint(self, *, reason: str) -> None:
        """Clear a provisional identity after proving no create call began."""
        await self._run_blocking_generation_stage(self._reject_unsubmitted_reference_lease)
        self._release_unsubmitted_draft_reservation()
        self.parameter_output_values["generation_id"] = ""
        self.parameter_output_values["generation_status"] = ""
        self.parameter_output_values["provider_response"] = None
        self._clear_generation_recovery_checkpoint()
        if self._runtime_node_is_live(require_registered=True):
            await self._force_save_generation_recovery_checkpoint(
                required=False,
                reason=reason,
            )

    def _claim_generation_recovery_journal(self, checkpoint: dict[str, Any]) -> dict[str, Any]:
        """Fork a copied live node's journal, but retain identity on real reopen."""
        identity = checkpoint["journal_id"]
        if not identity:
            return checkpoint
        changed = False
        with _RECOVERY_JOURNAL_OWNERS_GUARD:
            if bool(getattr(self, "_hmb_node_deleted", False)):
                return checkpoint
            owner = _RECOVERY_JOURNAL_OWNERS.get(identity)
            if owner is not None and owner is not self and owner._runtime_node_is_live(require_registered=True):
                checkpoint = dict(checkpoint, journal_id=str(uuid4()))
                identity = checkpoint["journal_id"]
                changed = True
            previous = self._hmb_recovery_journal_owner_id
            if previous != identity and _RECOVERY_JOURNAL_OWNERS.get(previous) is self:
                _RECOVERY_JOURNAL_OWNERS.pop(previous, None)
            _RECOVERY_JOURNAL_OWNERS[identity] = self
            self._hmb_recovery_journal_owner_id = identity
        if changed:
            self.set_parameter_value(SEEDANCE_RECOVERY_PARAMETER, checkpoint, emit_change=False)
        return checkpoint

    def _capture_generated_video_origin(self) -> dict[str, Any]:
        """Capture the selected Shot synchronously before generation awaits."""
        try:
            subscription = self._hmb_shot_channel_subscription()
        except Exception:
            return {}
        if not subscription.get("enabled"):
            return {}
        instance = getattr(self, "_hmb_generated_source_instance_id", "")
        if not instance:
            instance = self._hmb_generated_source_instance_id = str(uuid4())
        return _generated_video_origin({
            "channel_uuid": subscription.get("channel_uuid"),
            "shot_uuid": subscription.get("shot_uuid"),
            "number": subscription.get("shot_number"),
            "name": subscription.get("shot_name"),
            "source_node_instance_id": instance,
        })

    def _hmb_generated_video_source_snapshot(self) -> dict[str, Any]:
        if self._hmb_my_box_controller().current_output_is_private():
            return {}
        source = _generated_video_source_value(getattr(self, "_hmb_generated_video_source", None))
        if not source:
            source = _generated_video_source_value(
                self.get_parameter_value(GENERATED_VIDEO_SOURCE_PARAMETER)
            )
        if not source:
            source = self._restore_completed_video_source_for_lut()
        return deepcopy(source)

    def _restore_completed_video_source_for_lut(self) -> dict[str, Any]:
        """Adopt a saved pre-LUT success, without rendering or downloading again."""
        if self._hmb_my_box_controller().current_output_is_private():
            return {}
        if getattr(self, "_hmb_node_deleted", False):
            return {}
        artifact = self.parameter_output_values.get("VIDEO_OUT") or self.parameter_output_values.get("video_url")
        location = str(getattr(artifact, "value", artifact) or "").strip()
        if not location or urlparse(location).scheme in {"http", "https"}:
            return {}
        checkpoint = _seedance_recovery_value(self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER))
        widget = self.get_parameter_value(SEEDANCE_SHOT_WIDGET_PARAMETER)
        preview = _seedance_generation_preview_value(widget.get("generation") if isinstance(widget, dict) else {})
        if preview["phase"] != "succeeded" and checkpoint.get("stage") != "local_succeeded":
            return {}
        task_id = str(preview.get("job_id") or checkpoint.get("task_id") or self.parameter_output_values.get("generation_id") or "")
        identity = _generated_video_origin(checkpoint.get("generation_origin"))
        if not identity:
            identity = self._capture_generated_video_origin()
            # Old exports encode their Shot number in the filename. Do not
            # assign a stale Shot 1 movie to a newly selected Shot 2.
            match = re.search(r"_shot_(\d+)(?:_|\.)", location, re.IGNORECASE)
            if not identity or not match or int(match.group(1)) != identity["number"]:
                return {}
        try:
            resolved = File(location).resolve()
            path = Path(str(getattr(resolved, "location", resolved)))
            if not path.is_absolute() or not path.is_file():
                return {}
        except Exception:
            return {}
        source = _generated_video_source_value({"schema": GENERATED_VIDEO_SOURCE_SCHEMA, "version": 1,
            **identity, "generation_id": task_id, "task_id": task_id, "result_revision": 1,
            "path": str(path), "url": str(path), "completed": True})
        if source:
            self._hmb_generated_video_source = deepcopy(source)
            self.parameter_values[GENERATED_VIDEO_SOURCE_PARAMETER] = deepcopy(source)
            self.parameter_output_values[GENERATED_VIDEO_SOURCE_PARAMETER] = deepcopy(source)
        return source

    @hmb_binding_mutation
    def _hmb_publish_generated_video_source(self, *, force: bool = False) -> bool:
        """Republish the last success without executing this generator."""
        if getattr(self, "_hmb_node_deleted", False):
            return False
        source = self._hmb_generated_video_source_snapshot()
        if not source:
            return False
        self.parameter_output_values[GENERATED_VIDEO_SOURCE_PARAMETER] = deepcopy(source)
        if not force and source == getattr(self, "_hmb_generated_video_source_published", None):
            return True
        publisher = getattr(self, "publish_update_to_parameter", None)
        try:
            if callable(publisher):
                publisher(GENERATED_VIDEO_SOURCE_PARAMETER, deepcopy(source))
        except Exception:
            return False
        self._hmb_generated_video_source_published = deepcopy(source)
        return True

    def _record_completed_video_source(
        self, origin: Any, generation_id: str, saved: Any,
    ) -> bool:
        """Publish only verified local success; failed/legacy runs keep the last one."""
        identity = _generated_video_origin(origin)
        if not identity or getattr(self, "_hmb_node_deleted", False):
            return False
        try:
            resolved = saved.resolve()
            path = str(getattr(resolved, "location", resolved))
        except Exception:
            path = str(getattr(saved, "location", "") or "")
        if not Path(path).is_absolute():
            path = str(getattr(saved, "location", "") or "")
        previous = self._hmb_generated_video_source_snapshot()
        source = _generated_video_source_value({
            "schema": GENERATED_VIDEO_SOURCE_SCHEMA, "version": 1,
            **identity, "generation_id": generation_id, "task_id": generation_id,
            "result_revision": min(2_147_483_647, int(previous.get("result_revision") or 0) + 1),
            "path": path, "url": path, "completed": True,
        })
        if not source:
            return False
        if previous and all(previous.get(key) == value for key, value in source.items()
                            if key != "result_revision"):
            source = previous
        self._hmb_generated_video_source = deepcopy(source)
        self.parameter_values[GENERATED_VIDEO_SOURCE_PARAMETER] = deepcopy(source)
        self.parameter_output_values[GENERATED_VIDEO_SOURCE_PARAMETER] = deepcopy(source)
        pending_sound = getattr(self, "_hmb_pending_sound", None)
        previous_sound = self._hmb_completed_sound_entries().get(str(generation_id))
        if isinstance(previous_sound, dict) and previous_sound.get("origin") == identity:
            self._hmb_captured_sound = deepcopy(previous_sound)
        elif isinstance(pending_sound, dict):
            pending_origin = pending_sound.get("origin") or {}
            if _generated_video_origin(pending_origin) == identity:
                self._hmb_captured_sound = {**deepcopy(pending_sound), "generation_id": str(generation_id)}
                self._hmb_store_completed_sound(self._hmb_captured_sound)
        # The resulting route belongs to the completed origin even if the UI
        # has already selected another Shot. This never invokes upstream work.
        try:
            _shot_routing.reconcile_completed_video_routes(self)
        except Exception:
            logger.warning("%s completed-video route refresh was unavailable.", self.name)
        return self._hmb_publish_generated_video_source()

    def _generation_recovery_state(self) -> dict[str, Any]:
        """Use this node's saved/live checkpoint, never newer external state.

        A journal is written independently of native Save. Its newer task may
        belong to edits explicitly discarded when closing the workflow. The
        shared UUID identifies a checkpoint lineage, not permission to replace
        the user's saved task or pair its saved video with a different render.
        Explicit Refresh still uses the saved/live task ID; legacy serialized
        outputs below are migrated only from this same node instance.
        """

        checkpoint = _seedance_recovery_value(
            self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER)
        )
        checkpoint = self._claim_generation_recovery_journal(checkpoint)
        journal_id = checkpoint["journal_id"]
        if checkpoint["task_id"]:
            retired = getattr(self, "_hmb_retired_model_value", "")
            if not checkpoint.get("model_id") and retired in RETIRED_SEEDANCE_MODEL_VALUES:
                # Older saves stored the model only in the retired dropdown.
                # Preserve the known identity when the next same-ID lookup
                # writes the durable checkpoint.
                checkpoint["model_id"] = retired
            return checkpoint
        if checkpoint["updated_at_ms"]:
            # An explicit clear is a durable tombstone, not an invitation to
            # revive an old non-serializable generation_id from the host.
            return checkpoint

        generation_id = str(
            self.parameter_output_values.get("generation_id") or ""
        ).strip()
        if (not generation_id or generation_id == self._managed_seedance_checkpoint().get("generation_id")
                or _TASK_ID_PATTERN.fullmatch(generation_id) is None):
            return checkpoint
        status = str(
            self.parameter_output_values.get("generation_status") or ""
        ).strip().lower().replace("-", "_")
        provider_response = self.parameter_output_values.get("provider_response")
        raw_model = str(
            self.get_parameter_value("model_id") or MODEL_NAME_SEEDANCE_2_5
        ).strip()
        model_id = getattr(self, "_hmb_retired_model_value", "") or MODEL_ID_ALIASES.get(raw_model, "")
        checkpoint = _seedance_recovery_value(
            {
                "revision": 1,
                "journal_id": journal_id,
                "stage": (
                    "pre_submit"
                    if status == "submitting"
                    else "terminal"
                    if status in TERMINAL_FAILURE_STATUSES
                    else "accepted"
                ),
                "task_id": generation_id,
                "task_identity": (
                    "client_request"
                    if status in {"submitting", "submission_unknown"}
                    and generation_id.startswith("hmb-")
                    else "broker_task"
                ),
                "status": status,
                "terminal": bool(
                    status in TERMINAL_FAILURE_STATUSES
                    or (
                        isinstance(provider_response, dict)
                        and str(provider_response.get("id") or "").strip() == generation_id
                        and provider_response.get("terminal") is True
                    )
                ),
                "updated_at_ms": int(time.time() * 1000),
                "model_id": model_id,
                "output_format": str(
                    self.get_parameter_value("output_format")
                    or DEFAULT_OUTPUT_FORMAT
                ).strip().lower(),
                "return_last_frame": bool(
                    self.get_parameter_value("return_last_frame")
                ),
                "output_file": self._current_recovery_output_file(),
                "broker_server_url": (
                    AI_BROKER_INTERNAL_ORIGIN
                    if os.environ.get("HMB_AI_BROKER_URL", AI_BROKER_INTERNAL_ORIGIN).rstrip("/") == AI_BROKER_INTERNAL_ORIGIN
                    else ""
                ),
            }
        )
        return checkpoint

    def _authoritative_existing_generation_id(self) -> str:
        """Resolve the same-task identity used by every manual refresh path.

        Griptape may briefly replay non-serializable output parameters after the
        durable recovery property has hydrated.  An unresolved checkpoint is
        therefore selected before a possibly stale output ID.  For completed
        history the existing output/resume behavior remains primary, while
        ``resume_generation_id`` can never redirect an unresolved paid task.
        """

        if _my_box_node.is_selected(self):
            checkpoint = self._hmb_my_box_controller().checkpoint()
            if checkpoint:
                return str(checkpoint.get("job_id") or checkpoint.get("client_request_id") or "")
        if self._hmb_my_box_existing_task():
            return str(self.parameter_output_values.get("generation_id") or "")
        checkpoint = self._generation_recovery_state()
        checkpoint_id = str(checkpoint.get("task_id") or "").strip()
        checkpoint_status = str(checkpoint.get("status") or "").strip().lower()
        checkpoint_requires_resolution = bool(
            checkpoint_id
            and checkpoint.get("stage") != "local_succeeded"
            and checkpoint.get("terminal") is not True
            and checkpoint_status not in TERMINAL_FAILURE_STATUSES
        )
        output_id = self.parameter_output_values.get("generation_id")
        resume_id = self.get_parameter_value("resume_generation_id")
        if self._should_refresh_managed_seedance():
            native = self._managed_seedance_checkpoint().get("generation_id")
            return str(native or resume_id or "")
        if output_id == self._managed_seedance_checkpoint().get("generation_id"):
            output_id = None
        if checkpoint_requires_resolution:
            candidates = (checkpoint_id, output_id, resume_id)
        elif checkpoint_status in TERMINAL_FAILURE_STATUSES:
            candidates = (resume_id, checkpoint_id, output_id)
        else:
            candidates = (output_id, resume_id, checkpoint_id)
        for candidate in candidates:
            task_id = str(candidate or "").strip()
            if not task_id:
                continue
            try:
                return self._validate_task_id(task_id)
            except _BrokerProtocolError:
                continue
        return ""

    def _set_generation_recovery_checkpoint(
        self,
        *,
        stage: str,
        task_id: str,
        task_identity: str,
        status: str,
        params: dict[str, Any] | None = None,
        terminal: bool = False,
        terminal_task: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update the serializable, bounded checkpoint without emitting UI state."""

        previous = self._generation_recovery_state()
        source_params = params if isinstance(params, dict) else {}
        terminal_diagnostic = (dict(previous.get("terminal_diagnostic", {}))
            if previous.get("task_id") == task_id and previous.get("status") == status else {})
        if terminal_task:
            for key in ("error_details", "error_code"):
                if terminal_task.get(key):
                    terminal_diagnostic[key] = terminal_task[key]
        previous_model = previous.get("model_id")
        historical_model = previous_model if (
            stage != "pre_submit" and previous.get("task_id") == task_id
            and previous_model in RETIRED_SEEDANCE_MODEL_VALUES
        ) else ""
        raw_model = str(
            historical_model or source_params.get("model_id")
            or previous_model
            or self.get_parameter_value("model_id")
            or MODEL_NAME_SEEDANCE_2_5
        ).strip()
        model_id = raw_model if raw_model in RETIRED_SEEDANCE_MODEL_VALUES else MODEL_ID_ALIASES.get(raw_model, raw_model)
        raw_format = str(
            source_params.get("output_format")
            or previous.get("output_format")
            or self.get_parameter_value("output_format")
            or DEFAULT_OUTPUT_FORMAT
        ).strip().lower()
        return_last_frame = (
            bool(source_params.get("return_last_frame"))
            if "return_last_frame" in source_params
            else bool(previous.get("return_last_frame"))
            if previous.get("task_id")
            else bool(self.get_parameter_value("return_last_frame"))
        )
        # Capture the UI destination exactly once, at the durable pre-submit
        # boundary.  A successful create replaces the client request identity
        # with the Broker task ID, so task-ID equality cannot identify the same
        # render across that transition.  Every later stage therefore retains
        # the submitted destination even if the user edits the visible field.
        previous_output_file = str(previous.get("output_file") or "")
        current_output_file = str(source_params.get("_hmb_output_file") or self._current_recovery_output_file())
        default_output_file = str(
            getattr(self._output_file, "_default_value", "")
            or getattr(self._output_file, "_default_filename", "") or ""
        ).strip()
        output_file = (
            current_output_file or default_output_file
            if stage == "pre_submit"
            else previous_output_file or current_output_file or default_output_file
        )
        saved_origin = (
            str(previous.get("broker_server_url") or "")
            if stage != "pre_submit" and previous.get("task_id") else ""
        )
        operation_origin = str(source_params.get("_hmb_broker_server_url") or "")
        if stage != "pre_submit" and previous.get("task_id") and not (
            saved_origin or operation_origin
        ):
            raise _BrokerProtocolError(
                "The saved Broker task has no trustworthy server origin. No request was sent."
            )
        broker_server_url = _broker_validated_server_url(
            operation_origin or saved_origin
            or self.get_parameter_value(BROKER_SERVER_URL_PARAMETER)
        )
        checkpoint = _seedance_recovery_value(
            {
                "journal_id": previous["journal_id"] or str(uuid4()),
                "revision": min(
                    2_147_483_647,
                    int(previous.get("revision") or 0) + 1,
                ),
                "stage": stage,
                "task_id": task_id,
                "task_identity": task_identity,
                "status": status,
                "terminal": terminal,
                "terminal_diagnostic": terminal_diagnostic,
                "updated_at_ms": max(int(time.time() * 1000), previous["updated_at_ms"] + 1),
                "model_id": model_id,
                "output_format": raw_format,
                "return_last_frame": return_last_frame,
                "output_file": output_file,
                "broker_server_url": broker_server_url,
                "draft_action": previous.get("draft_action", source_params.get("draft_action")) if stage != "pre_submit" else source_params.get("draft_action"),
                "render_input_sha256": (source_params.get("_hmb_render_input_sha256") if stage == "pre_submit" else
                    previous.get("render_input_sha256") or source_params.get("_hmb_recovered_render_input_sha256")),
                "draft_final_resolution": source_params.get("resolution") if stage == "pre_submit" else previous.get("draft_final_resolution"),
                "draft_project": source_params.get("_hmb_draft_project", previous.get("draft_project")),
                "draft_source": source_params.get("_hmb_draft_source", previous.get("draft_source")),
                "draft_source_bindings": source_params.get("_hmb_draft_source_bindings", previous.get("draft_source_bindings")),
                "draft_started_at_ms": (source_params.get("_hmb_draft_started_at_ms") or int(time.time() * 1000)
                    if stage == "pre_submit" and source_params.get("draft_action") == DRAFT_ACTION_PREVIEW
                    else previous.get("draft_started_at_ms")),
                "draft_reuse_window_seconds": (source_params.get("_hmb_draft_reuse_window_seconds") if stage == "pre_submit"
                    else previous.get("draft_reuse_window_seconds")),
                "generation_origin": (
                    source_params.get("_hmb_generation_origin")
                    if "_hmb_generation_origin" in source_params
                    else previous.get("generation_origin")
                    if stage != "pre_submit" and previous.get("task_id") == task_id
                    else {}
                ),
                "shot_hierarchy": (
                    source_params.get("_hmb_shot_hierarchy", {}) if stage == "pre_submit"
                    else previous.get("shot_hierarchy", {})
                ),
                "reference_lease_id": (
                    source_params.get("_hmb_reference_upload_lease_id", "") if stage == "pre_submit"
                    else previous.get("reference_lease_id", "")
                ),
                "queue_only_headers": source_params.get("_hmb_queue_only_headers", {}) if stage == "pre_submit" else previous.get("queue_only_headers", {}),
            }
        )
        self.set_parameter_value(
            SEEDANCE_RECOVERY_PARAMETER,
            checkpoint,
            emit_change=False,
        )
        try:
            _review.bind_task_origin(checkpoint["task_id"], checkpoint["broker_server_url"])
            if source_params.get("project_id"):
                _review.bind_task_project(checkpoint["task_id"], source_params)
        except (OSError, ValueError, TypeError):
            # Optional review routing never replaces the paid recovery journal
            # or changes submission/retrieval success.
            logger.warning("Optional Task review origin could not be recorded.")
        self._hmb_generation_recovery_restore_fingerprint = None
        self._sync_render_edit_lock(checkpoint)
        return checkpoint

    def _clear_generation_recovery_checkpoint(self) -> None:
        previous = _seedance_recovery_value(self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER))
        self.set_parameter_value(
            SEEDANCE_RECOVERY_PARAMETER,
            _seedance_recovery_value({
                "journal_id": previous["journal_id"] or str(uuid4()),
                "revision": previous["revision"] + 1,
                "updated_at_ms": max(int(time.time() * 1000), previous["updated_at_ms"] + 1),
            }),
            emit_change=False,
        )
        self._hmb_generation_recovery_restore_fingerprint = None
        self._sync_render_edit_lock({})

    def _sync_render_edit_lock(self, checkpoint: Mapping[str, Any]) -> None:
        if isinstance(self, _HMBWebRerenderExecution):
            return  # The detached snapshot cannot own an editor node's controls.
        draft = getattr(self, "_hmb_draft_pending_source", None) or {}
        origin = (_pending_render_shot(checkpoint) or getattr(self, "_hmb_running_edit_shot", None)
                  or _generated_video_origin(draft.get("generation_origin")))
        _shot_routing.set_shot_edit_lock(self, origin if not getattr(self, "_hmb_node_deleted", False) else None)

    def _hmb_shot_edit_locks_changed(self) -> None:
        # A sibling's progress changes only edit permissions. Do not reread
        # its media, recompute render fingerprints, or refresh Draft eligibility.
        name = SEEDANCE_SHOT_WIDGET_PARAMETER
        current = self.get_parameter_value(name)
        parameter = self.get_parameter_by_name(name)
        if not isinstance(current, dict) or parameter is None:
            return
        fields = self._shot_edit_widget_fields(self._shot_identity())
        if all(current.get(key) == value for key, value in fields.items()):
            return
        value = {**current, **fields}
        parameter.default_value = deepcopy(value)
        self.parameter_values[name] = value
        self.publish_update_to_parameter(name, value)
        self._hmb_last_published_seedance_shot_widget = deepcopy(value)

    def _shot_edit_widget_fields(self, identity: Mapping[str, Any]) -> dict[str, Any]:
        locks = _shot_routing.shot_edit_locks(self)
        selected = {key: identity.get(key) for key in ("channel_uuid", "shot_uuid")}
        return {"shot_edit_locks": locks, "shot_edit_fields": sorted(_SHOT_RENDER_EDIT_FIELDS) if selected in locks else []}

    def _assert_render_setting_editable(self, name: str) -> None:
        locks = _shot_routing.shot_edit_locks(self)
        if not locks:
            return
        identity = self._shot_identity()
        if {key: identity[key] for key in ("channel_uuid", "shot_uuid")} not in locks:
            return
        if name == "prompt" and self._hmb_managed_prompt_projection() is not None:
            return  # Canonical same-Shot Agent output is still delivered during preparation.
        if ((name == TASK_PARAMETER and getattr(self, "_hmb_task_syncing", False))
                or (name == "input_mode" and getattr(self, "_hmb_input_mode_syncing", False))):
            return
        _shot_routing.assert_shot_editable(self, identity["channel_uuid"], identity["shot_uuid"])

    async def _force_save_generation_recovery_checkpoint(
        self,
        *,
        required: bool,
        reason: str,
    ) -> bool:
        """Persist only task recovery metadata; stock Save/auto-save stay untouched.

        The historical method name is retained for the submission boundary.
        No workflow API, registry mutation, editor event or whole-graph save is
        allowed here. Required persistence still precedes the billable POST.
        """

        if bool(getattr(self, "_hmb_node_deleted", False)):
            if required:
                raise RuntimeError("The Generator was deleted or reset. No new render was submitted.")
            return False
        checkpoint = self._generation_recovery_state()
        if not checkpoint["task_id"] and required:
            raise RuntimeError(
                "Seedance recovery checkpoint has no valid task identity. "
                "No render was submitted."
            )

        failure: Exception | None = None
        attempts = 1 if required else 3
        for attempt in range(1, attempts + 1):
            try:
                async with _workflow_checkpoint_lock():
                    if bool(getattr(self, "_hmb_node_deleted", False)):
                        raise RuntimeError("The Generator was deleted or reset; its recovery journal is retired.")
                    checkpoint = self._generation_recovery_state()
                    if not checkpoint["journal_id"]:
                        checkpoint["journal_id"] = str(uuid4())
                        self.set_parameter_value(SEEDANCE_RECOVERY_PARAMETER, checkpoint, emit_change=False)
                    await asyncio.to_thread(self._write_live_generation_recovery_journal, checkpoint)
                if bool(getattr(self, "_hmb_node_deleted", False)):
                    raise RuntimeError("The Generator was deleted or reset; its recovery journal is retired.")
                self._hmb_last_saved_recovery_revision = int(
                    checkpoint.get("revision") or 0
                )
                return True
            except Exception as exc:
                failure = exc
                if bool(getattr(self, "_hmb_node_deleted", False)):
                    if required:
                        raise RuntimeError("The Generator was deleted or reset. No new render was submitted.") from exc
                    return False
                if attempt < attempts:
                    await asyncio.sleep(0.05 * attempt)

        logger.warning(
            "%s could not persist Seedance recovery checkpoint %s (%s; %s).",
            self.name,
            checkpoint["task_id"],
            reason,
            type(failure).__name__ if failure is not None else "UnknownError",
        )
        if required:
            raise RuntimeError(
                "Seedance recovery checkpoint could not be saved. "
                "No render was submitted. Check local recovery-folder write access and disk space, then retry."
            ) from failure
        return False

    def _write_live_generation_recovery_journal(self, checkpoint: dict[str, Any]) -> None:
        """Reject queued writes from a deleted/Reset instance.

        Native Reset creates a separate journal identity. Its previous node
        cannot resume publishing recovery state after replacement.
        """
        with self._generation_refresh_lock:
            if bool(getattr(self, "_hmb_node_deleted", False)):
                raise RuntimeError("The Generator was deleted or reset; its recovery journal is retired.")
            _write_seedance_recovery_journal(checkpoint)

    def _retire_deleted_generation_recovery(self) -> None:
        """Detach only this deleted instance. Never cancel a server task or delete media.

        Native Reset deletes the old instance too, so Reset and Delete/New have
        exactly the same local retirement semantics, even for uncertain jobs.
        The host also calls this hook when closing a whole workflow. Keep the
        diagnostic disk record, but never load it into a reopened saved node.
        A newly created node has a new UUID and no prior task or result.
        """
        identity = _seedance_uuid_text(getattr(self, "_hmb_recovery_journal_owner_id", ""))
        with _RECOVERY_JOURNAL_OWNERS_GUARD:
            owns_journal = bool(identity and _RECOVERY_JOURNAL_OWNERS.get(identity) is self)
            if owns_journal:
                _RECOVERY_JOURNAL_OWNERS.pop(identity, None)
        self._hmb_recovery_journal_owner_id = ""
        self._hmb_generation_recovery_restore_fingerprint = None
        self._hmb_last_saved_recovery_revision = 0
        for key in ("generation_id", "generation_status"):
            self.parameter_output_values[key] = ""
        self.parameter_output_values["provider_response"] = None
        self._hmb_generation_preview_state = _seedance_generation_preview_value()

    @staticmethod
    def _generation_artifact_is_present(value: Any) -> bool:
        if value is None:
            return False
        location = getattr(value, "value", value)
        return bool(str(location or "").strip())

    @staticmethod
    def _generation_artifact_is_locally_available(value: Any) -> bool:
        if value is None:
            return False
        location = getattr(value, "value", value)
        text = str(location or "").strip()
        if not text:
            return False
        parsed = urlparse(text)
        if parsed.scheme in {"http", "https"}:
            return True
        try:
            resolved = File(text).resolve()
            resolved_text = str(
                getattr(resolved, "location", getattr(resolved, "value", resolved))
                or ""
            ).strip()
        except Exception:
            resolved_text = text
        return bool(resolved_text and Path(resolved_text).is_file())

    def _capture_last_success_video(self) -> VideoUrlArtifact | None:
        """Keep the last complete preview visible while another task runs."""

        current = (self.parameter_output_values.get("VIDEO_OUT")
                   or self.parameter_output_values.get("video_url"))
        if (self._generation_artifact_is_present(current)
                and current is self.parameter_output_values.get("video_url")
                and not self.parameter_output_values.get("VIDEO_OUT")
                and str(getattr(current, "value", "")).startswith(("http://127.0.0.1:", "http://localhost:", "http://[::1]:"))):
            # The visible property can contain a temporary loopback read URL;
            # it is never the canonical generated file retained for rerenders.
            current = getattr(self, "_hmb_last_success_video", None)
        if self._generation_artifact_is_present(current):
            self._hmb_last_success_video = current
            current_frame = self.parameter_output_values.get("last_frame_url")
            self._hmb_last_success_last_frame_url = (
                current_frame
                if isinstance(current_frame, ImageUrlArtifact)
                else None
            )
        return self._hmb_last_success_video

    def _begin_generation_preview(self) -> None:
        self._capture_last_success_video()
        self._hmb_generation_started_monotonic = self._monotonic()
        self._hmb_generation_started_at_ms = int(time.time() * 1000)
        self._publish_generation_preview(
            "preparing",
            generation_id="",
            action="none",
        )

    @staticmethod
    def _generation_preview_phase_for_status(status: Any) -> str:
        normalized = str(status or "").strip().lower().replace("-", "_")
        if normalized in LOCAL_PRE_SUBMISSION_STATUSES or normalized in {
            "connecting_broker",
            "preparing_media",
        }:
            return "preparing"
        if normalized == "submitting":
            return "submitting"
        if normalized in {"queued", "resuming"}:
            return "queued"
        if normalized == "running":
            return "running"
        if normalized == "retrieving":
            return "retrieving"
        if normalized == "succeeded":
            # A completed remote job is not a usable preview until its MP4 has
            # been downloaded, decode-verified, and atomically published.
            return "downloading"
        if normalized == "cancelled_locally":
            return "cancelled_locally"
        if normalized == "timed_out":
            return "timed_out"
        if normalized == "submission_unknown":
            return "submission_unknown"
        if normalized in TERMINAL_FAILURE_STATUSES or normalized in {
            "failed",
            "result_failed",
        }:
            return "failed"
        return "idle"

    def _publish_generation_preview(
        self,
        phase: str,
        *,
        generation_id: str | None = None,
        action: str = "none",
        has_existing_video: bool | None = None,
    ) -> None:
        """Publish one authoritative, bounded state to the custom widget."""

        if getattr(self, "_hmb_node_deleted", False):
            return
        job_id = (
            str(generation_id).strip()
            if generation_id is not None
            else str(self.parameter_output_values.get("generation_id") or "").strip()
        )
        started_monotonic = self._hmb_generation_started_monotonic
        elapsed_seconds = 0
        if started_monotonic is not None:
            elapsed_seconds = max(
                0,
                int(self._monotonic() - started_monotonic),
            )
        state = _seedance_generation_preview_value(
            {
                "phase": phase,
                "job_id": job_id,
                "started_at_ms": self._hmb_generation_started_at_ms,
                "elapsed_seconds": elapsed_seconds,
                "action": action,
                "has_existing_video": (
                    self._generation_artifact_is_present(
                        self._capture_last_success_video()
                    )
                    if has_existing_video is None
                    else bool(has_existing_video)
                ),
                "media_revision": self._hmb_generation_media_revision,
            }
        )
        self._hmb_generation_preview_state = state
        self._record_review_stage(phase, job_id)
        self._sync_seedance_shot_widget(emit_change=True)

    def _record_review_stage(self, phase: str, task_id: str = "") -> None:
        """Observe status transitions without changing recovery or billing authority."""
        if (_my_box_node.is_selected(self) or task_id.startswith("job-mybox-")
                or getattr(getattr(self, "_hmb_my_box_controller_instance", None), "_busy", False)):
            return
        previous = getattr(self, "_hmb_review_stage", "")
        if phase == previous:
            return
        now = time.monotonic()
        durations = getattr(self, "_hmb_review_stage_seconds", {})
        if previous:
            durations[previous] = durations.get(previous, 0.) + max(0., now - getattr(self, "_hmb_review_stage_started", now))
        self._hmb_review_stage = phase
        self._hmb_review_stage_started = now
        self._hmb_review_stage_seconds = durations
        if task_id:
            try:
                _review.update_case(task_id, case_id=getattr(self, "_hmb_review_case_id", ""),
                                    status=phase, stage_elapsed_seconds=durations)
            except (OSError, ValueError, TypeError):
                logger.warning("Local task evidence update unavailable (%s).", phase)

    def _start_review_case(self, client_request_id: str, submitted_prompt: str) -> None:
        try:
            source = None if self._draft_final_requested() else self._manual_agent_prompt_source()
            getter = getattr(source, "_hmb_agent_reference_observation_snapshot", None)
            managed = getattr(self, "_hmb_managed_agent_request", None)
            observation = (deepcopy(managed["record"].get("observation") or {})
                           if isinstance(managed, dict)
                           else getter() if callable(getter) else {"status": "not_available"})
            self._hmb_review_case_id = _review.start_case(
                client_request_id, getattr(self, "_hmb_review_inputs", {}), submitted_prompt,
                _get_build_diagnostics(), observation if isinstance(observation, dict) else {},
            )
        except Exception as exc:
            # Optional evidence failure must not change the paid-task protocol.
            self._hmb_review_case_id = ""
            logger.warning("Local task evidence preparation unavailable (%s).", type(exc).__name__)

    def _review_origin_for_task(self, task_id: str) -> str:
        self._validate_task_id(task_id)
        pinned = _review.task_origin(task_id)
        checkpoint = self._generation_recovery_state()
        if pinned:
            origin = _broker_validated_server_url(pinned)
            if (checkpoint.get("task_id") == task_id and checkpoint.get("broker_server_url")
                    and _broker_validated_server_url(checkpoint["broker_server_url"]) != origin):
                raise _BrokerProtocolError("This Task has conflicting Broker origin evidence.")
            return origin
        if checkpoint.get("task_id") == task_id and checkpoint.get("broker_server_url"):
            origin = _broker_validated_server_url(checkpoint["broker_server_url"])
            _review.bind_task_origin(task_id, origin)
            return origin
        # The current settings panel is never authority for an older Task.
        raise _BrokerProtocolError("This Task has no recorded Broker origin.")

    def _review_sync_is_live(self, epoch: int) -> bool:
        return (self._runtime_node_is_live(require_registered=True)
                and int(getattr(self, "_hmb_review_sync_epoch", 0)) == epoch)

    def _set_captured_title_sync_state(self, task_id: str, status: str, reason: str = "") -> None:
        """Keep title metadata separate from generation and casecard status."""
        self._hmb_captured_title_sync_state = {"task_id": task_id, "status": status, "reason": reason}
        notice = "[CAPTURED_TITLE_SYNC] The saved video name could not be synchronized. Review metadata can be retried."
        try:
            # A background result must not replace another Task's active render status.
            current = self._authoritative_existing_generation_id()
            active = getattr(self, "_generation_run_active", None)
            if current != task_id or callable(getattr(active, "is_set", None)) and active.is_set():
                return
            getter = getattr(self, "get_parameter_value", None)
            publisher = getattr(self, "publish_update_to_parameter", None)
            if not callable(getter) or not callable(publisher):
                return
            previous = str(getter("status_details") or "")
            lines = [line for line in previous.splitlines() if line != notice]
            if status in {"failed", "login_required"}:
                lines.append(notice)
            updated = "\n".join(lines)
            if updated != previous:
                setter = getattr(self, "set_parameter_value", None)
                if callable(setter):
                    setter("status_details", updated)
                publisher("status_details", updated)
        except Exception:
            # Optional display publication cannot turn a completed render into failure.
            pass

    def _sync_captured_display_title(self, bridge: _HMBAIBrokerBridge, task_id: str,
                                     record: dict[str, Any], capabilities: dict[str, Any],
                                     *, is_live: Any) -> None:
        if not (capabilities.get("captured_title_supported") is True
                and capabilities.get("captured_title_schema") == "hmb-captured-display-title"
                and type(capabilities.get("captured_title_version")) is int
                and capabilities["captured_title_version"] == 1):
            if is_live():
                self._set_captured_title_sync_state(task_id, "unsupported")
            return
        try:
            evidence = _review.public_evidence(record)
            if not evidence.get("shot", {}).get("name"):
                if is_live():
                    self._set_captured_title_sync_state(task_id, "not_available")
                return
            # This authenticated whole-record lookup is mandatory even if an old
            # local sync digest is known. The digest alone is not owner authority.
            existing = bridge.get_task_casecard(task_id)
            if not is_live():
                return
            if existing == _review.public_evidence(evidence):
                self._set_captured_title_sync_state(task_id, "embedded")
                return
            legacy = deepcopy(evidence)
            legacy["shot"].pop("name")
            legacy_wire = _review.public_evidence(legacy)
            if existing != legacy_wire:
                raise _BrokerProtocolError("The immutable captured-title casecard does not match.")
            payload = _captured_display_title_request(task_id, record, legacy_wire)
            title = bridge.get_task_captured_title(task_id)
            if not is_live():
                return
            if title is not None:
                # Preserve any existing attestation; never replace it with today's
                # mutable Library title or write a competing metadata operation.
                if title.get("name") != payload["name"]:
                    raise _BrokerProtocolError("The Task already has another captured display name.")
            else:
                bridge.post_task_captured_title(task_id, payload)
                if not is_live():
                    return
            self._set_captured_title_sync_state(task_id, "synced")
        except Exception as exc:
            if is_live():
                status = "login_required" if isinstance(exc, _BrokerAuthenticationError) else "failed"
                self._set_captured_title_sync_state(task_id, status, "portal_title_" + status)
                logger.warning("Optional captured video name sync unavailable (%s).", type(exc).__name__)

    def _sync_review_task(self, task_id: str, origin: str, epoch: int) -> None:
        """Optional metadata only; never create/refresh/download a generation."""
        live = lambda: self._review_sync_is_live(epoch)
        if not live():
            return
        record = _review.read_case(task_id)
        try:
            if record:
                _review.mark_server_sync(task_id, status="pending")
            bridge = self._create_broker_bridge(server_url=origin)
            capabilities = bridge.review_capabilities()
            if not live():
                return
            if record:
                historical = (capabilities.get("casecard_reference_thumbnail_jpeg_v1") is True and
                              not record.get("reference_display_sources") and
                              "reference_displays" not in record and
                              any(row.get("path") for row in (record.get("inputs") or {}).get("references") or []))
                recover_names = historical and bridge.get_task_casecard(task_id) is None
                record = _review.freeze_reference_displays(task_id, record, capabilities,
                                                           recover_saved_names=recover_names)
                if not live():
                    return
                evidence = _review.public_evidence(record)
                digest = _review._digest(evidence)
                synced = record.get("server_sync", {})
                binding_confirmed = False
                # A pre-name binding is immutable. Reuse only its exact saved
                # digest; no current Shot lookup or retrospective title write.
                if "name" in evidence.get("shot", {}):
                    legacy = deepcopy(evidence)
                    legacy["shot"].pop("name")
                    legacy_digest = _review._digest(legacy)
                    if synced.get("evidence_sha256") == legacy_digest:
                        evidence = legacy
                        digest = legacy_digest
                    elif synced.get("status") != "synced" or synced.get("evidence_sha256") != digest:
                        existing = bridge.get_task_casecard(task_id)
                        if not live():
                            return
                        if existing is not None:
                            # Bridge PUT applies the existing projection once
                            # more (e.g. sparse observation defaults). Compare
                            # that exact wire shape while keeping saved hashes.
                            if existing == _review.public_evidence(legacy):
                                evidence, digest = legacy, legacy_digest
                            elif existing != _review.public_evidence(evidence):
                                raise _BrokerProtocolError("The immutable casecard differs from the saved Task inputs.")
                            binding_confirmed = True
                if not binding_confirmed and (synced.get("status") != "synced" or synced.get("evidence_sha256") != digest):
                    if (capabilities.get("casecard_reference_thumbnail_jpeg_v1") is not True and
                            any("thumbnail_jpeg" in row for row in evidence["references"])):
                        # The original PUT may have succeeded before an interrupted ACK. Read
                        # its immutable card, without transmitting JPEG to a downgraded host.
                        if bridge.get_task_casecard(task_id) != _review.public_evidence(evidence):
                            raise _BrokerProtocolError("Original casecard thumbnails are not supported by this Broker.")
                        if not live():
                            return
                        binding_confirmed = True
                if not binding_confirmed and (synced.get("status") != "synced" or synced.get("evidence_sha256") != digest):
                    result = bridge.put_task_casecard(task_id, evidence)
                    if result.get("task_id", task_id) != task_id:
                        raise _BrokerProtocolError("Review evidence response belongs to another Task.")
                    if not live():
                        return
                _review.mark_server_sync(task_id, status="synced", evidence_sha256=digest)
                self._sync_captured_display_title(bridge, task_id, record, capabilities, is_live=live)
                if not live():
                    return
                for row in record.get("reviews", []):
                    if not live():
                        return
                    if row.get("server_sync", {}).get("status") == "synced":
                        continue
                    try:
                        bridge.post_task_feedback(task_id, row,
                                                  library_version=record.get("build", {}).get("library_version", ""))
                    except _BrokerError:
                        if live():
                            _review.mark_review_sync(task_id, row["review_id"], status="failed", reason="broker_request_failed")
                        raise
                    if live():
                        _review.mark_review_sync(task_id, row["review_id"], status="synced")
            feedback = bridge.task_feedback(task_id, is_live=live)
            if live() and not feedback.get("cancelled"):
                _review.cache_server_feedback(task_id, feedback["items"], has_more=feedback["has_more"])
        except Exception as exc:
            status = ("login_required" if isinstance(exc, _BrokerAuthenticationError) else
                      "unsupported" if isinstance(exc, _BrokerError) and getattr(exc, "status_code", 0) in {404, 405, 501}
                      else "failed")
            if live() and record:
                with suppress(OSError, ValueError, TypeError):
                    _review.mark_server_sync(task_id, status=status,
                                             reason="portal_" + status)
            logger.warning("Optional Task review sync unavailable (%s).", type(exc).__name__)

    def _schedule_review_sync(self, task_id: str) -> bool:
        if not self._runtime_node_is_live(require_registered=True):
            return False
        try:
            origin = self._review_origin_for_task(task_id)
        except (OSError, ValueError, TypeError, _BrokerError):
            return False
        key = (hashlib.sha256(origin.encode()).hexdigest(), task_id)
        epoch = int(getattr(self, "_hmb_review_sync_epoch", 0))
        lock = getattr(self, "_hmb_review_sync_lock", None)
        if lock is None:
            lock = threading.Lock()
            self._hmb_review_sync_lock = lock
            self._hmb_review_sync_jobs = set()
        with lock:
            if key in self._hmb_review_sync_jobs:
                return False
            self._hmb_review_sync_jobs.add(key)
        def worker() -> None:
            try:
                self._sync_review_task(task_id, origin, epoch)
            finally:
                with lock:
                    self._hmb_review_sync_jobs.discard(key)
        try:
            from contextvars import copy_context
            context = copy_context()
            threading.Thread(target=lambda: context.run(worker), name=f"{self.name}-review-sync", daemon=True).start()
            return True
        except Exception:
            with lock:
                self._hmb_review_sync_jobs.discard(key)
            return False

    def _schedule_open_review_gallery(self, origin: str) -> None:
        """Acknowledge command first; open only an ordinary authenticated page."""
        epoch = int(getattr(self, "_hmb_review_sync_epoch", 0))
        origin = _broker_validated_server_url(origin)
        workflow = getattr(self, "workflow", None)

        def launch() -> None:
            try:
                with ExitStack() as context:
                    if workflow is not None:
                        from griptape_nodes.retained_mode.engine import engine_scope

                        engine = workflow.engine
                        context.enter_context(engine_scope(engine))
                        context.enter_context(engine.bind_workflow(workflow))
                    if not self._review_sync_is_live(epoch):
                        return
                    if self._selected_broker_server_url() != origin:
                        return
                    if not webbrowser.open(origin + "/reviews", new=2, autoraise=True):
                        logger.warning("Review gallery could not open in the default browser.")
                    task_id = self._authoritative_existing_generation_id()
                    if task_id:
                        self._schedule_review_sync(task_id)
            except Exception as exc:
                logger.warning("Review gallery could not open (%s).", type(exc).__name__)
        try:
            event_loop = getattr(GriptapeNodes.EventManager(), "event_loop", None)
            if event_loop is not None and event_loop.is_running():
                event_loop.call_soon_threadsafe(lambda: threading.Thread(
                    target=launch, name=f"{self.name}-gallery-open", daemon=True).start())
                return
        except Exception:
            pass
        threading.Thread(target=launch, name=f"{self.name}-gallery-open", daemon=True).start()

    def _restore_saved_generation_media_revision(
        self, generation_id: str, artifact: Any,
    ) -> None:
        """Resume the counter from matching completed-file provenance, never UI."""
        if not generation_id or getattr(self, "_hmb_node_deleted", False):
            return
        source = _generated_video_source_value(
            self.get_parameter_value(GENERATED_VIDEO_SOURCE_PARAMETER)
        )
        if not source or source.get("task_id") != generation_id:
            return
        output_id = str(self.parameter_output_values.get("generation_id") or "").strip()
        if output_id and output_id != generation_id:
            return
        location = getattr(artifact, "value", None)
        if not isinstance(location, str) or not location:
            return
        if urlparse(location).scheme and not re.match(r"^[A-Za-z]:[\\/]", location):
            return
        try:
            resolved = File(location).resolve()
            path = Path(str(getattr(resolved, "location", resolved))).resolve()
            if not path.is_file() or path != Path(source["path"]).resolve():
                return
        except Exception:
            return
        previous = int(getattr(self, "_hmb_generation_media_revision", 0))
        restored = max(previous, source["result_revision"])
        if restored != previous:
            self._hmb_generation_media_revision = restored
            # A later provenance replay must not be hidden by an earlier
            # recovery fingerprint made before that property was available.
            self._hmb_generation_recovery_restore_fingerprint = None

    def _restore_generation_recovery_preview(self) -> None:
        """Recreate only the same-task UI action after workflow hydration."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        checkpoint = self._generation_recovery_state()
        self._sync_render_edit_lock(checkpoint)
        generation_id = str(checkpoint.get("task_id") or "").strip()
        refresh_native = getattr(self, "_refresh_native_local_video_preview", None)
        if callable(refresh_native):
            refresh_native()
        current_video = self.parameter_output_values.get(
            "VIDEO_OUT"
        ) or self.parameter_output_values.get("video_url")
        video_present = self._generation_artifact_is_locally_available(
            current_video
        )
        if video_present:
            self._restore_saved_generation_media_revision(generation_id, current_video)
        if not generation_id:
            fingerprint = ("idle", "", video_present)
            if self._hmb_generation_recovery_restore_fingerprint == fingerprint:
                return
            self._hmb_generation_started_monotonic = None
            self._hmb_generation_started_at_ms = 0
            self._publish_generation_preview(
                "idle",
                generation_id="",
                action="none",
                has_existing_video=video_present,
            )
            self._hmb_generation_recovery_restore_fingerprint = fingerprint
            return

        status = str(checkpoint.get("status") or "").strip().lower()
        provider_response = self.parameter_output_values.get("provider_response")
        terminal = bool(
            checkpoint.get("terminal") is True
            or status in TERMINAL_FAILURE_STATUSES
            or (
                isinstance(provider_response, dict)
                and str(provider_response.get("id") or "").strip() == generation_id
                and provider_response.get("terminal") is True
            )
        )
        if status == "submitting":
            restored_status = "submission_unknown"
            phase = "submission_unknown"
            action = "refresh_existing"
        elif status in {"pending", "queued", "submitted", "resuming"}:
            restored_status = "queued" if status != "resuming" else "resuming"
            phase = "queued"
            action = "refresh_existing"
        elif status in {"running", "processing", "in_progress"}:
            restored_status = "running"
            phase = "running"
            action = "refresh_existing"
        elif status in {
            "retrieving",
            "downloading",
            "verifying",
            "cancelled_locally",
            "timed_out",
            "submission_unknown",
        }:
            restored_status = status
            phase = (
                status
                if status in GENERATION_PREVIEW_PHASES
                else "submission_unknown"
            )
            # A local crash during retrieval/publication still recovers the
            # exact server task; no create endpoint is reachable from this UI.
            if phase in {"retrieving", "downloading", "verifying"}:
                phase = "submission_unknown"
            action = "refresh_existing"
        elif terminal:
            restored_status = status or "failed"
            phase = "failed"
            action = "none"
        elif status in BROKER_SUCCESS_STATUSES or status == "succeeded":
            restored_status = "succeeded"
            phase = "succeeded" if video_present else "failed"
            action = "none" if video_present else "refresh_existing"
        else:
            restored_status = status or "submission_unknown"
            phase = "failed"
            action = "refresh_existing"

        fingerprint = (
            generation_id,
            restored_status,
            terminal,
            video_present,
            int(checkpoint.get("revision") or 0),
        )
        current_generation_id = str(
            self.parameter_output_values.get("generation_id") or ""
        ).strip()
        current_generation_status = str(
            self.parameter_output_values.get("generation_status") or ""
        ).strip().lower()
        provider_matches = bool(
            isinstance(provider_response, dict)
            and str(provider_response.get("id") or "").strip() == generation_id
            and str(provider_response.get("status") or "").strip().lower()
            == restored_status
            and (not terminal or provider_response.get("terminal") is True)
            and all(provider_response.get(key) == value
                    for key, value in checkpoint.get("terminal_diagnostic", {}).items())
        )
        outputs_match_recovery = bool(
            current_generation_id == generation_id
            and current_generation_status == restored_status
            and provider_matches
        )
        if (
            self._hmb_generation_recovery_restore_fingerprint == fingerprint
            and outputs_match_recovery
        ):
            return
        self.parameter_output_values["generation_id"] = generation_id
        self.parameter_output_values["generation_status"] = restored_status
        if isinstance(provider_response, dict) and str(
            provider_response.get("id") or ""
        ).strip() == generation_id:
            restored_response = dict(provider_response)
            restored_response["status"] = restored_status
            if terminal:
                restored_response["terminal"] = True
            self.parameter_output_values["provider_response"] = restored_response
        else:
            self.parameter_output_values["provider_response"] = {
                "transport": "fn_ai_broker",
                "id": generation_id,
                "status": restored_status,
                **({"terminal": True} if terminal else {}),
            }
        self.parameter_output_values["provider_response"].update(checkpoint.get("terminal_diagnostic", {}))
        if video_present:
            self._hmb_last_success_video = current_video
        persisted_checkpoint = _seedance_recovery_value(
            self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER)
        )
        if not persisted_checkpoint["task_id"]:
            # In-memory migration for v0.6.46 workflows whose serialized output
            # fields predate the dedicated recovery checkpoint.
            self.set_parameter_value(
                SEEDANCE_RECOVERY_PARAMETER,
                checkpoint,
                emit_change=False,
            )
        self._hmb_generation_started_monotonic = None
        self._publish_generation_preview(
            phase,
            generation_id=generation_id,
            action=action,
            has_existing_video=video_present,
        )
        self._hmb_generation_recovery_restore_fingerprint = fingerprint

    def _generation_recovery_blocks_new_submission(self) -> bool:
        checkpoint = self._generation_recovery_state()
        if not checkpoint["task_id"]:
            return False
        status = str(checkpoint.get("status") or "").strip().lower()
        stage = str(checkpoint.get("stage") or "").strip().lower()
        provider_response = self.parameter_output_values.get("provider_response")
        if stage != "local_succeeded" and (
            status == "submission_unknown"
            or (
                isinstance(provider_response, dict)
                and str(provider_response.get("id") or "") == checkpoint["task_id"]
                and provider_response.get("resubmit_allowed") is False
                and provider_response.get("error_code")
                in {"submission_unknown", "provider_overdue"}
            )
        ):
            return True
        terminal = bool(
            checkpoint.get("terminal") is True
            or status in TERMINAL_FAILURE_STATUSES
            or (
                isinstance(provider_response, dict)
                and str(provider_response.get("id") or "").strip() == checkpoint["task_id"]
                and provider_response.get("terminal") is True
            )
        )
        if terminal:
            return False
        if status in BROKER_SUCCESS_STATUSES or status == "succeeded":
            # A saved Draft receipt can precede the final local_succeeded
            # journal write. The dedicated Final already verified that receipt
            # and its exact owner; its child must not retrieve the parent again.
            final_context = self._active_draft_final_context()
            parent = final_context.get("source", {}) if final_context else {}
            if (parent.get("completed") is True and parent.get("draft_job_id") == checkpoint["task_id"]
                    and checkpoint.get("task_identity") == "broker_task"):
                return False
            # ``local_succeeded`` is persisted only after the remote result was
            # downloaded, decoded, verified, atomically published, and exposed
            # as this node's output.  Griptape does not reliably serialize the
            # video artifact outputs, so a reopened node must use this durable
            # checkpoint as the authoritative consumed-result signal.  Keep the
            # task ID for audit/recovery history; the next explicit Run replaces
            # it with the new pre-submit checkpoint.
            if stage == "local_succeeded":
                # Do not re-check provider_response/video_url here.  Griptape
                # can hydrate the hidden recovery property before output
                # parameters during StartFlow, which made a genuinely consumed
                # result look unconfirmed and permanently blocked re-rendering.
                # Identity is historical metadata; ``local_succeeded`` is the
                # durable backend-authored proof and is written only after the
                # result has passed local publication verification.
                return False

            # A remote success is not yet safe to retire: the visible local
            # artifact can belong to an earlier render.  Only stage-less legacy
            # checkpoints retain the pre-v0.6.48 artifact compatibility path.
            if stage:
                return True
            current_video = self.parameter_output_values.get(
                "VIDEO_OUT"
            ) or self.parameter_output_values.get("video_url")
            return not self._generation_artifact_is_locally_available(
                current_video
            )
        return True

    def _retired_model_recovery_only(self, checkpoint: Mapping[str, Any]) -> bool:
        return bool(
            (checkpoint.get("task_id") or checkpoint.get("job_id") or checkpoint.get("client_request_id"))
            and (checkpoint.get("model_id") in RETIRED_SEEDANCE_MODEL_VALUES
                 or (not checkpoint.get("model_id")
                     and getattr(self, "_hmb_retired_model_value", "") in RETIRED_SEEDANCE_MODEL_VALUES))
            and not getattr(self, "_hmb_retired_model_replacement", False)
        )

    def _retry_uses_existing_generation(self, checkpoint: Mapping[str, Any]) -> bool:
        if not checkpoint.get("task_id"):
            return False
        if self._generation_recovery_blocks_new_submission():
            return True
        if self._retired_model_recovery_only(checkpoint):
            return True
        return (
            checkpoint.get("status") in TERMINAL_FAILURE_STATUSES
            and str(self.get_parameter_value("resume_generation_id") or "").strip() == checkpoint["task_id"]
        )

    def _assert_new_submission_is_safe(self) -> None:
        """A Run cannot supersede a task whose provider outcome is unknown."""
        if not self._generation_recovery_blocks_new_submission():
            return
        checkpoint = self._generation_recovery_state()
        self._restore_generation_recovery_preview()
        raise RuntimeError(
            "A previously submitted Seedance task still requires confirmation. "
            f"Task ID: {checkpoint['task_id']}. Click Status > Refresh / Retrieve "
            "Result (or the central Existing Task Result button) to resolve this "
            "same request first. "
            "A replacement render was not submitted."
        )

    def _request_existing_generation_refresh(self) -> None:
        """Accept one browser pulse without accepting any browser task ID."""

        preview = _seedance_generation_preview_value(
            self._hmb_generation_preview_state
        )
        authoritative_id = self._authoritative_existing_generation_id()
        if (
            preview["action"] != "refresh_existing"
            or not authoritative_id
            or preview["job_id"] != authoritative_id
            or self._generation_run_active.is_set()
        ):
            return
        try:
            self._validate_task_id(authoritative_id)
        except _BrokerProtocolError:
            return
        self._on_refresh_clicked(None, None)

    def _schedule_existing_generation_refresh(self) -> None:
        """Launch an overlay refresh after the current value-set request returns."""

        def launch() -> None:
            if bool(getattr(self, "_hmb_node_deleted", False)):
                return
            self._request_existing_generation_refresh()

        try:
            event_loop = getattr(GriptapeNodes.EventManager(), "event_loop", None)
            if event_loop is not None and event_loop.is_running():
                # after_value_set runs inside the retained-mode request. Queue
                # the action for the next loop turn so refresh publication
                # cannot re-enter and stall that same synchronous transaction.
                event_loop.call_soon_threadsafe(launch)
                return
        except Exception:
            pass

        # Headless/compatibility hosts may not expose a running engine loop.
        # Keep their value-set callback non-blocking as well.
        threading.Thread(
            target=launch,
            name=f"{self.name}-refresh-dispatch",
            daemon=True,
        ).start()

    def _draft_workflow_context(self):
        owner = getattr(self, "workflow", None)
        return owner.engine.bind_workflow(owner) if owner is not None else nullcontext()

    def _draft_command_matches(self, job_id: str) -> bool:
        with self._draft_workflow_context():
            if not self._runtime_node_is_live(require_registered=True):
                return False
            state = self._draft_ui_state()
            return bool(state["final_available"] and state["job_id"] == job_id)

    def _on_finalize_draft_clicked(self, _button: Any, _details: Any, *, action_id: str = "",
                                   expected_draft_job_id: str = "", final_resolution: str = "1080p") -> Any:
        """Capture one exact completed Draft and dispatch only this Generator."""
        with self._draft_workflow_context():
            return self._schedule_bound_draft_final(_details, action_id, expected_draft_job_id, final_resolution)

    def _schedule_bound_draft_final(self, _details: Any, action_id: str, expected_draft_job_id: str, final_resolution: str) -> Any:
        reserved_here = False
        try:
            if final_resolution not in DRAFT_FINAL_RESOLUTIONS:
                raise ValueError("Select 1080p or 4K for Draft Final.")
            if _my_box_node.is_selected(self):
                return self._hmb_my_box_controller().schedule_final(_details, expected_draft_job_id, final_resolution=final_resolution)
            if not self._runtime_node_is_live(require_registered=True):
                raise ValueError("The Generator is inactive.")
            self._assert_draft_final_flow_idle()
            source = self._validated_draft_final_source(resolution=final_resolution)
            if expected_draft_job_id != source["draft_job_id"]:
                raise ValueError("The selected Draft changed. Review the current Shot before finalizing.")
            event_loop = getattr(GriptapeNodes.EventManager(), "event_loop", None)
            if event_loop is None or not event_loop.is_running():
                raise ValueError("The engine event loop is unavailable; no Final was submitted.")
            with self._generation_refresh_lock:
                if (self._generation_run_active.is_set() or self._generation_refresh_running
                        or self._hmb_draft_finalize_pending):
                    return NodeMessageResult(success=True, details="Generator is busy; no duplicate Final was scheduled.",
                                             response=_details, altered_workflow_state=False)
                self._hmb_draft_finalize_pending = True
                self._hmb_draft_pending_source = {**deepcopy(source), "final_resolution": final_resolution}
                reserved_here = True
            self._sync_render_edit_lock(self._generation_recovery_state())
            clear = getattr(self, "clear_cancellation", None)
            if callable(clear):
                clear()
            command_id = action_id or "final-" + uuid4().hex
            coroutine = self._run_draft_final(source, command_id, final_resolution=final_resolution)
            try:
                future = asyncio.run_coroutine_threadsafe(coroutine, event_loop)
            except Exception:
                coroutine.close()  # Dispatch failed before the loop owned it.
                raise
            self._hmb_draft_finalize_future = future
            def finished(_future: Any) -> None:
                # Cancellation before the coroutine's first instruction has
                # no finally block, so release only that unstarted dispatch.
                def release_unstarted() -> None:
                    if (getattr(self, "_hmb_draft_finalize_future", None) is _future
                            and self._hmb_draft_finalize_task is None):
                        with self._generation_refresh_lock:
                            self._hmb_draft_finalize_pending = False
                            self._hmb_draft_pending_source = {}
                        self._sync_render_edit_lock(self._generation_recovery_state())
                        with suppress(Exception):
                            self._sync_seedance_shot_widget(emit_change=True)
                if _future.cancelled():
                    event_loop.call_soon_threadsafe(release_unstarted)
            future.add_done_callback(finished)
            with suppress(Exception):
                self._sync_seedance_shot_widget(emit_change=True)
            return NodeMessageResult(success=True, details=f"Final {final_resolution} was scheduled for this Draft only.",
                                     response=_details, altered_workflow_state=False)
        except Exception as exc:
            if reserved_here:
                with self._generation_refresh_lock:
                    self._hmb_draft_finalize_pending = False
                    self._hmb_draft_pending_source = {}
                self._sync_render_edit_lock(self._generation_recovery_state())
            return NodeMessageResult(success=False, details=str(exc), response=_details, altered_workflow_state=False)

    async def _run_draft_final(self, source: dict[str, Any], action_id: str, *, final_resolution: str = "1080p") -> None:
        """No StartFlow/ResolveNode or upstream execution is invoked here."""
        self._hmb_draft_finalize_task = asyncio.current_task()
        try:
            if final_resolution not in DRAFT_FINAL_RESOLUTIONS:
                raise ValueError("Select 1080p or 4K for Draft Final.")
            if not self._runtime_node_is_live(require_registered=True) or self.is_cancellation_requested:
                raise ValueError("Finalization was cancelled before execution.")
            self._assert_draft_final_flow_idle()
            source = self._validated_draft_final_source(source, resolution=final_resolution)
            current = self._draft_source_record()
            if current.get("draft_job_id") != source["draft_job_id"]:
                raise ValueError("The completed Draft changed before Finalization started.")
            params = self._get_parameters()
            params.setdefault("_hmb_draft_authored_output", {
                "output_format": str(self.get_parameter_value("output_format") or NEW_NODE_OUTPUT_FORMAT).strip().lower(),
                "watermark": bool(self.get_parameter_value("watermark")),
                "return_last_frame": bool(self.get_parameter_value("return_last_frame")),
            })
            params.update(draft_action=DRAFT_ACTION_FINAL, draft_job_id=source["draft_job_id"],
                          _hmb_draft_source=deepcopy(source), _hmb_draft_supported=True,
                          model_id=SEEDANCE_2_5_MODEL_ID, resolution=final_resolution, output_format="mov",
                          return_last_frame=False, resume_generation_id="", prompt="", first_frame=None,
                          last_frame=None, reference_images=[], video_references=[], video_reference_slots=[], reference_audio=[],
                          _hmb_generation_origin=deepcopy(source.get("generation_origin", {})))
            self._hmb_draft_final_context = {"source": source, "params": params,
                "client_request_id": _seedance_draft_final_request_id(source["draft_job_id"]),
                "action_id": action_id}
            await self.aprocess()
        except Exception as exc:
            logger.warning("%s Finalization was not started: %s", self.name, str(exc))
            self._set_status_results(was_successful=False, result_details=str(exc))
        finally:
            self._hmb_draft_final_context = None
            self._hmb_draft_finalize_task = None
            with self._generation_refresh_lock:
                self._hmb_draft_finalize_pending = False
                self._hmb_draft_pending_source = {}
            self._sync_render_edit_lock(self._generation_recovery_state())
            with suppress(Exception):
                self._update_parameter_visibility()
                self._sync_seedance_shot_widget(emit_change=True)

    def _cancel_draft_final(self, expected_draft_job_id: str) -> Any:
        active = self._active_draft_job_id()
        if not active or active != expected_draft_job_id or not self._hmb_draft_finalize_pending:
            return NodeMessageResult(success=False, details="The active Draft Final changed; nothing was cancelled.",
                                     response=None, altered_workflow_state=False)
        cancel = getattr(self, "request_cancellation", None)
        if callable(cancel):
            cancel()
        future = getattr(self, "_hmb_draft_finalize_future", None)
        if future is not None:
            future.cancel()
        return NodeMessageResult(success=True,
            details="Final stop requested. An accepted remote task remains available through Refresh / Retrieve Result.",
            response=None, altered_workflow_state=False)

    def _active_draft_job_id(self) -> str:
        context = getattr(self, "_hmb_draft_final_context", None)
        source = context.get("source", {}) if isinstance(context, dict) else getattr(self, "_hmb_draft_pending_source", {})
        return str(source.get("draft_job_id") or "") if self._hmb_draft_finalize_pending else ""

    def _assert_draft_final_flow_idle(self) -> None:
        try:
            workflow = getattr(self, "workflow", None)
            manager = workflow.engine.flow_manager if workflow is not None else GriptapeNodes.FlowManager()
            scoped = getattr(manager, "check_for_existing_running_flow_in", None)
            if workflow is not None and callable(scoped):
                if workflow.closed:
                    raise ValueError("The Draft's workflow has closed; no Final was submitted.")
                running = scoped(workflow)
            else:
                legacy = getattr(manager, "check_for_existing_running_flow", None)
                if not callable(legacy):
                    raise ValueError("Engine execution state is unavailable.")
                running = legacy()
            if running:
                raise ValueError("Wait for the current workflow to finish before finalizing the Draft.")
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Engine execution state is unavailable; no Final was submitted.") from exc

    def _release_unsubmitted_draft_reservation(self) -> None:
        """Release only when no POST began or create was definitively rejected."""
        recovery = self._generation_recovery_state()
        source = _seedance_draft_source_value(recovery.get("draft_source"))
        if (source and source.get("final_request_id") == recovery.get("task_id")
                and recovery.get("task_identity") == "client_request"):
            source.pop("final_request_id", None)
            source.pop("final_resolution", None)
            self._store_draft_source(source)

    def _local_original_generation_preview(self) -> dict[str, str]:
        """Mint a read URL for the existing original; never publish or convert it."""
        if getattr(self, "_hmb_node_deleted", False):
            return {}
        artifact = (self.parameter_output_values.get("VIDEO_OUT")
                    or self.parameter_output_values.get("video_url")
                    or getattr(self, "_hmb_last_success_video", None))
        source = getattr(artifact, "value", None)
        if (not isinstance(source, str) or not source.strip()
                or len(source) > 4096 or re.search(r"[\x00-\x1f\x7f]", source)):
            return {}
        try:
            if urlparse(source).scheme and not re.match(r"^[A-Za-z]:[\\/]", source):
                return {}
            from griptape_nodes.drivers.storage.local_storage_driver import LocalStorageDriver
            from griptape_nodes.files.path_utils import canonicalize_to_posix, strip_windows_long_path_prefix

            driver = self.engine.static_files_manager.storage_driver
            if not isinstance(driver, LocalStorageDriver):
                return {}  # A cloud/custom driver must never receive this file.
            resolved = File(source).resolve()
            path = Path(str(getattr(resolved, "location", resolved))).resolve()
            if not path.is_file():
                return {}
            before = path.stat()
            identity = lambda stat: (stat.st_dev, stat.st_ino, stat.st_size,
                                     stat.st_mtime_ns, stat.st_ctime_ns)
            url = driver.create_signed_download_url(path)
            if identity(before) != identity(path.stat()):
                return {}  # Never bind a read URL across an original replacement.
            preview = _seedance_local_preview_value({"source": source, "url": url})
            if not preview:
                return {}
            # Prove the URL's path as well as its host: a driver returning an
            # unrelated local resource cannot bind it to this original source.
            absolute = Path(strip_windows_long_path_prefix(path))
            workspace = Path(strip_windows_long_path_prefix(driver.workspace_directory)).resolve()
            try:
                relative = absolute.relative_to(workspace)
                expected = f"{driver.base_url}/{relative.as_posix()}"
            except ValueError:
                external = canonicalize_to_posix(str(absolute)).removeprefix("/")
                expected = f"{driver.base_url.rsplit('/workspace', 1)[0]}/external/{external}"
            if urlparse(url)._replace(query="").geturl() != expected:
                return {}
            current = (self.parameter_output_values.get("VIDEO_OUT")
                       or self.parameter_output_values.get("video_url")
                       or getattr(self, "_hmb_last_success_video", None))
            if (getattr(self, "_hmb_node_deleted", False) or current is not artifact
                    or getattr(current, "value", None) != source):
                return {}
            return preview
        except Exception:
            # Preview is optional; an absent/incompatible local server must not
            # change the completed Task, existing artifact, or generation path.
            return {}

    def _native_local_video_preview_artifact(self, artifact: Any) -> Any:
        """Project an original file into the native player without conversion.

        VIDEO_OUT, recovery and finishing provenance keep the original local
        MOV/MP4. Only the read-only video_url property receives the exact local
        storage read URL. The desktop otherwise requests MOV conversion and can
        keep its center loading indicator after the original is already ready.
        """
        if artifact is None or getattr(self, "_hmb_node_deleted", False):
            return artifact
        try:
            preview = self._local_original_generation_preview()
            source = str(getattr(artifact, "value", "") or "")
            if not preview or preview.get("source") != source:
                return artifact
            url = preview["url"]
            key = (id(artifact), source, url)
            cached = getattr(self, "_hmb_native_local_video_preview", None)
            if isinstance(cached, tuple) and len(cached) == 2 and cached[0] == key:
                return cached[1]
            # A workflow can already contain this exact read URL. Reuse its
            # artifact ID as well, instead of restarting playback on hydration.
            current = self.parameter_output_values.get("video_url")
            if (current is not artifact and getattr(current, "value", None) == url
                    and getattr(current, "name", None) == getattr(artifact, "name", None)):
                projected = current
            else:
                metadata = getattr(artifact, "meta", None)
                projected = VideoUrlArtifact(value=url,
                    name=getattr(artifact, "name", None) or Path(source).name,
                    meta=deepcopy(metadata) if isinstance(metadata, dict) else {})
            self._hmb_native_local_video_preview = (key, projected)
            return projected
        except Exception:
            # Optional display transport must never turn a saved render into
            # a failure, change Task identity, or fall back to server media.
            return artifact

    def get_display_value_for_output(self, parameter_name: str, output_value: Any) -> Any:
        """Project native output replay as well as ordinary completion events.

        The SDK restores is_output=True values directly into its output dict;
        it does not call set_parameter_value or after_value_set. Both the dict's
        AlterElementEvent and the initial GetAllNodeInfo/GetNodeElementDetails
        snapshot use this supported display hook. Keep raw saved file identity
        intact and never rely on a guessed deserialization lifecycle callback.
        """
        if parameter_name == "video_url":
            projected = self._native_local_video_preview_artifact(output_value)
            if projected is not output_value:
                return projected
        parent = getattr(super(), "get_display_value_for_output", None)
        return parent(parameter_name, output_value) if callable(parent) else output_value

    def _refresh_native_local_video_preview(self) -> None:
        """Remint a local read URL after saved outputs and recovery hydrate."""
        if getattr(self, "_hmb_node_deleted", False):
            return
        artifact = (self.parameter_output_values.get("VIDEO_OUT")
                    or self.parameter_output_values.get("video_url")
                    or getattr(self, "_hmb_last_success_video", None))
        source = str(getattr(artifact, "value", "") or "")
        if not source or urlparse(source).scheme in {"http", "https"}:
            return
        projected = self._native_local_video_preview_artifact(artifact)
        if projected is artifact:
            return
        if self.parameter_output_values.get("VIDEO_OUT") is not artifact:
            self.parameter_output_values["VIDEO_OUT"] = artifact
        self._hmb_last_success_video = artifact
        if self.parameter_output_values.get("video_url") is not projected:
            self.parameter_output_values["video_url"] = projected

    def _generation_preview_for_widget(self) -> dict[str, Any]:
        """Build trusted display state for both stored values and UI events."""
        generation = dict(self._hmb_generation_preview_state)
        generation.pop("local_preview", None)
        local_preview = self._local_original_generation_preview()
        if local_preview:
            generation["local_preview"] = local_preview
        return generation

    def _sync_seedance_shot_widget(
        self, *, emit_change: bool = False, available_catalog: dict[str, Any] | None = None,
    ) -> None:
        parameter = self.get_parameter_by_name(SEEDANCE_SHOT_WIDGET_PARAMETER)
        if parameter is None:
            return
        identity = self._shot_identity()
        if available_catalog is None:
            available_catalog = self._hmb_available_seedance_shot_catalog(
                self._hmb_shot_catalog_snapshot
            )
        next_value = _seedance_widget_value(
            {
                "channel_uuid": identity["channel_uuid"],
                "shot_uuid": identity["shot_uuid"],
            },
            available_catalog,
            self._generation_preview_for_widget(),
            getattr(self, "_hmb_remote_prompt_route", None),
            self._draft_ui_state(),
        )
        mode_fields = getattr(self, "_hmb_seedance_mode_widget_fields", None)
        if callable(mode_fields):
            next_value.update(mode_fields())
        next_value.update(self._shot_edit_widget_fields(identity))
        self._sync_only_shot_picker(next_value, emit_change=emit_change)
        try:
            current = self.get_parameter_value(SEEDANCE_SHOT_WIDGET_PARAMETER)
        except Exception:
            current = getattr(parameter, "default_value", None)
        if parameter.default_value != next_value:
            parameter.default_value = deepcopy(next_value)
        last_published = getattr(
            self,
            "_hmb_last_published_seedance_shot_widget",
            None,
        )
        needs_explicit_publish = bool(
            emit_change
            and (
                not hasattr(
                    self,
                    "_hmb_last_published_seedance_shot_widget",
                )
                or last_published != next_value
            )
        )
        if current == next_value and not needs_explicit_publish:
            return
        self._hmb_shot_syncing = True
        try:
            if current != next_value:
                self._set_shot_value(
                    SEEDANCE_SHOT_WIDGET_PARAMETER,
                    next_value,
                    # Runtime preview publication has one authority path.
                    # Calling set_parameter_value(..., emit_change=True) and
                    # then the explicit publisher duplicated the same retained-
                    # mode update, amplifying React/WebSocket work.
                    emit_change=False,
                )
            if needs_explicit_publish:
                # One explicit value event is sufficient for runtime progress;
                # lifecycle invalidation here would duplicate the same state
                # and can cascade through every selected React node.
                publisher = getattr(self, "publish_update_to_parameter", None)
                if callable(publisher):
                    publisher(SEEDANCE_SHOT_WIDGET_PARAMETER, next_value)
                    self._hmb_last_published_seedance_shot_widget = deepcopy(
                        next_value
                    )
        finally:
            self._hmb_shot_syncing = False

    def _sync_only_shot_picker(self, state: Mapping[str, Any], *, emit_change: bool,
                               action_result: dict[str, Any] | None = None, finalize_action: bool = False) -> None:
        parameter = self.get_parameter_by_name(SEEDANCE_ONLY_SHOT_PARAMETER)
        if parameter is None:
            return
        value = {"schema": SEEDANCE_ONLY_SHOT_SCHEMA, "action_protocol": 1,
                 "node_name": str(self.name), **{key: state[key] for key in (
            "execution_mode", "execution_mode_instance", "execution_mode_state_revision",
            "production_shot_code",
        )}}
        if parameter.default_value != value:
            parameter.default_value = deepcopy(value)
        outgoing = {**value, "action_result": action_result} if action_result is not None else value
        # A synchronous selection is also read back by the SDK as its finalized
        # property value. Give both delivery paths the same receipt. Browsing
        # responses carry task data only in the update event.
        stored = outgoing if finalize_action else value
        if self.get_parameter_value(SEEDANCE_ONLY_SHOT_PARAMETER) != stored:
            super().set_parameter_value(SEEDANCE_ONLY_SHOT_PARAMETER, stored, initial_setup=True, emit_change=False)
        if emit_change and (action_result is not None or getattr(self, "_hmb_last_published_only_shot_picker", None) != value):
            self.publish_update_to_parameter(SEEDANCE_ONLY_SHOT_PARAMETER, outgoing)
            self._hmb_last_published_only_shot_picker = deepcopy(value)

    def _handle_only_shot_widget_action(self, command: dict[str, Any]) -> None:
        """Use the SDK-selected property owner to browse CGT or store a local name."""
        from _hmb_shot_basket import BasketError, prepare_only_shot_catalog, read_only_shot_catalog

        request_id = command["request_id"]
        seen = self._hmb_only_shot_requests
        if request_id in seen:
            return
        seen[request_id] = None
        if len(seen) > 64:
            del seen[next(iter(seen))]

        def current() -> bool:
            return self._runtime_node_is_live(require_registered=True)

        def ensure_current() -> None:
            fields = self._hmb_seedance_mode_widget_fields()
            if (not current() or self.lock or self._generation_run_active.is_set()
                    or fields["execution_mode"] != "only"
                    or fields["execution_mode_instance"] != command["instance"]
                    or fields["execution_mode_state_revision"] != command["revision"]):
                raise BasketError("제네레이터 상태가 바뀌었습니다. 프로젝트 · 샷 선택을 다시 여세요.")

        action = command["action"]

        def publish(*, data: dict[str, Any] | None = None, message: str = "") -> None:
            if not current():
                return
            result = {"request_id": request_id, "ok": data is not None}
            if data is not None:
                result["data"] = data
            else:
                result["message"] = message
            self._sync_only_shot_picker(self._hmb_seedance_mode_widget_fields(), emit_change=True,
                                        action_result=result, finalize_action=action == "select")

        try:
            ensure_current()
            if action == "prepare":
                prepare_only_shot_catalog(self.engine)
                return
            if action == "select":
                name = _only_shot_output_name(command.get("name"))
                if not name:
                    raise BasketError("선택한 네이밍을 확인하세요.")
            else:
                loop = asyncio.get_running_loop()
        except Exception as exc:
            if action != "prepare":
                publish(message=str(exc) if isinstance(exc, BasketError) else "엔진이 준비된 후 다시 시도하세요.")
            return

        previous = self._hmb_only_shot_catalog_task
        if previous is not None and not previous.done():
            previous.cancel()
        if action == "select":
            self._commit_only_shot_name(name)
            publish(data={"changed": True, "name": name})
            return

        async def load_catalog() -> None:
            try:
                ensure_current()
                data = await read_only_shot_catalog(self.engine, command["project_id"],
                    refresh=command["refresh"], ensure_current=ensure_current)
                publish(data=data)
            except BasketError as exc:
                publish(message=str(exc))
            except Exception:
                publish(message="CGT 목록을 불러오지 못했습니다. 새로고침을 눌러 다시 시도하세요.")
            finally:
                if self._hmb_only_shot_catalog_task is asyncio.current_task():
                    self._hmb_only_shot_catalog_task = None

        self._hmb_only_shot_catalog_task = loop.create_task(load_catalog())

    def _apply_seedance_shot_selection(
        self,
        requested_shot_uuid: Any,
        *,
        fallback_to_available: bool = True,
        available_catalog: dict[str, Any] | None = None,
    ) -> None:
        previous_identity = self._shot_identity()
        requested = self._shot_uuid(requested_shot_uuid)
        snapshot = self._hmb_shot_catalog_snapshot
        available_snapshot = (available_catalog if available_catalog is not None
                              else self._hmb_available_seedance_shot_catalog(snapshot))
        available_shots = (
            available_snapshot.get("shots", [])
            if isinstance(available_snapshot, dict)
            else []
        )
        selected = None
        if requested and isinstance(snapshot, dict):
            selected = next(
                (
                    item for item in available_shots
                    if isinstance(item, dict) and item.get("shot_uuid") == requested
                ),
                None,
            )
        if selected is None and fallback_to_available and isinstance(snapshot, dict):
            current_uuid = previous_identity.get("shot_uuid")
            selected = next(
                (
                    item for item in available_shots
                    if isinstance(item, dict)
                    and item.get("shot_uuid") == current_uuid
                ),
                None,
            )
        if selected is None and fallback_to_available and isinstance(snapshot, dict):
            selected = next(
                (
                    item for item in available_shots
                    if isinstance(item, dict) and item.get("shot_uuid")
                ),
                None,
            )
        self._hmb_shot_syncing = True
        try:
            if isinstance(selected, dict) and isinstance(snapshot, dict):
                label = next(
                    (
                        label for label, item in self._hmb_shot_selector_map.items()
                        if item.get("shot_uuid") == selected["shot_uuid"]
                    ),
                    SHOT_ONLY_LABEL,
                )
                self._set_shot_value(SHOT_CHANNEL_UUID_PARAMETER, snapshot["channel_uuid"])
                self._set_shot_value(SHOT_UUID_PARAMETER, selected["shot_uuid"])
                self._set_shot_value(SHOT_NUMBER_PARAMETER, selected["number"])
                self._set_shot_value(SHOT_NAME_PARAMETER, selected["name"])
                self._set_shot_value(SHOT_SELECTOR_PARAMETER, label)
            else:
                self._set_shot_value(SHOT_CHANNEL_UUID_PARAMETER, "")
                self._set_shot_value(SHOT_UUID_PARAMETER, "")
                self._set_shot_value(SHOT_NUMBER_PARAMETER, 0)
                self._set_shot_value(SHOT_NAME_PARAMETER, "")
                self._set_shot_value(SHOT_SELECTOR_PARAMETER, SHOT_ONLY_LABEL)
        finally:
            self._hmb_shot_syncing = False
        # Five concurrent Shot generators must never publish into the same
        # legacy default path. Only HMB-managed defaults are renamed; explicit
        # output destinations and connected FileOutputSettings remain owned by
        # the user/workflow.
        self._sync_shot_output_filenames()
        # Mutate silently here. The router's final status pass publishes one
        # complete widget state after any Agent route has also been pre-armed.
        # _sync_seedance_shot_widget remembers explicit publications, so an
        # equal backend value still reaches a newly mounted React widget once.
        self._sync_seedance_shot_widget(available_catalog=available_snapshot)

    def _hmb_seedance_mode_intent(self) -> dict[str, Any]:
        """Read optional author intent; never treat it as source/media authority.

        Native node metadata is already preserved by old workflow loaders.  No
        new required parameter or changed legacy save command is introduced.
        """
        metadata = getattr(self, "metadata", None)
        if not isinstance(metadata, dict) or SEEDANCE_EXECUTION_MODE_METADATA not in metadata:
            return {}
        raw = metadata[SEEDANCE_EXECUTION_MODE_METADATA]
        if (not isinstance(raw, dict) or raw.get("schema") != SEEDANCE_EXECUTION_MODE_SCHEMA
                or type(raw.get("version")) is not int or raw.get("version") != 1 or type(raw.get("revision")) is not int
                or not 0 < raw["revision"] <= 9007199254740991
                or type(raw.get("mode")) is not str
                or raw.get("mode") not in {"only", "shot"}):
            return {"mode": "invalid", "revision": 0}
        value = {"mode": raw["mode"], "revision": raw["revision"]}
        if value["mode"] == "shot":
            channel, shot = self._shot_uuid(raw.get("channel_uuid")), self._shot_uuid(raw.get("shot_uuid"))
            if not channel or not shot:
                return {"mode": "invalid", "revision": raw["revision"]}
            value.update(channel_uuid=channel, shot_uuid=shot,
                         shot_number=raw.get("shot_number", 1), shot_name=str(raw.get("shot_name") or "")[:128])
        return value

    def _hmb_seedance_requested_shot_identity(self) -> dict[str, Any]:
        intent = self._hmb_seedance_mode_intent()
        if intent.get("mode") == "shot":
            return {key: intent[key] for key in ("channel_uuid", "shot_uuid", "shot_number", "shot_name")}
        if intent:
            return {}
        suspended = getattr(self, "_hmb_suspended_shot_identity", None)
        if isinstance(suspended, dict) and self._shot_uuid(suspended.get("channel_uuid")) and self._shot_uuid(suspended.get("shot_uuid")):
            return dict(suspended)
        identity = self._shot_identity()
        return identity if identity.get("channel_uuid") and identity.get("shot_uuid") else {}

    @staticmethod
    def _hmb_seedance_catalog_shot(catalog: Any, channel: str, shot: str) -> Mapping[str, Any] | None:
        if not channel or not shot or not isinstance(catalog, dict) or catalog.get("channel_uuid") != channel:
            return None
        rows = catalog.get("shots")
        if not isinstance(rows, list):
            return None
        matches = [row for row in rows if isinstance(row, dict) and row.get("shot_uuid") == shot]
        return matches[0] if len(matches) == 1 and isinstance(matches[0].get("name"), str) else None

    def _hmb_seedance_execution_mode(self) -> str:
        intent = self._hmb_seedance_mode_intent()
        if intent.get("mode") == "only":
            return "only"
        if intent.get("mode") == "invalid":
            return "waiting"
        identity = self._shot_identity()
        if intent.get("mode") == "shot":
            catalog = getattr(self, "_hmb_shot_catalog_snapshot", None)
            matched = self._hmb_seedance_catalog_shot(catalog, intent["channel_uuid"], intent["shot_uuid"]) is not None
            return "shot" if (matched and all(identity.get(key) == intent[key] for key in ("channel_uuid", "shot_uuid"))) else "waiting"
        if identity.get("channel_uuid") and identity.get("shot_uuid"):
            return "shot"
        if self._hmb_seedance_requested_shot_identity():
            return "waiting"
        return "auto" if self.get_parameter_value(SHOT_AUTOCLAIM_ENABLED_PARAMETER) is True else "only"

    def _assert_shot_reassignment_editable(self, requested_uuid: str) -> None:
        identity = self._shot_identity()
        if requested_uuid != identity["shot_uuid"]:
            _shot_routing.assert_shot_editable(self, identity["channel_uuid"], identity["shot_uuid"])
            catalog = getattr(self, "_hmb_shot_catalog_snapshot", None) or {}
            _shot_routing.assert_shot_editable(self, catalog.get("channel_uuid", ""), requested_uuid)

    def _hmb_commit_seedance_mode(self, requested_uuid: str = "") -> None:
        """Commit one explicit selection without touching media, tasks or controls."""
        self._assert_shot_reassignment_editable(requested_uuid)
        selected = None
        catalog = getattr(self, "_hmb_shot_catalog_snapshot", None)
        if requested_uuid:
            available = self._hmb_available_seedance_shot_catalog(catalog)
            selected = next((row for row in (available or {}).get("shots", [])
                             if row.get("shot_uuid") == requested_uuid), None)
            if selected is None:
                raise ValueError("The requested Shot is no longer available. Select it again.")
        revision = self._hmb_seedance_mode_intent().get("revision", 0) + 1
        if revision > 9007199254740991:
            raise ValueError("Generator selection revision is exhausted.")
        value = {"schema": SEEDANCE_EXECUTION_MODE_SCHEMA, "version": 1,
                 "revision": revision, "mode": "shot" if selected else "only"}
        if selected is not None:
            value.update(channel_uuid=catalog["channel_uuid"], shot_uuid=selected["shot_uuid"],
                         shot_number=selected["number"], shot_name=selected["name"])
        self.metadata = {**dict(getattr(self, "metadata", {}) or {}), SEEDANCE_EXECUTION_MODE_METADATA: value}
        self.metadata.pop(SEEDANCE_SETUP_PENDING, None)
        controller = getattr(self, "_hmb_my_box_controller_instance", None)
        if controller is not None:
            controller.invalidate()

    def _production_shot_code(self, identity: Mapping[str, Any], *, catalog: dict[str, Any] | None = None) -> str:
        mode = self._hmb_seedance_execution_mode()
        channel, shot = identity.get("channel_uuid"), identity.get("shot_uuid")
        if channel and shot and mode == "shot":
            selected = self._shot_identity()
            if channel != selected["channel_uuid"] or shot != selected["shot_uuid"]:
                return ""
            catalog = getattr(self, "_hmb_shot_catalog_snapshot", None) if catalog is None else catalog
            row = self._hmb_seedance_catalog_shot(catalog, channel, shot)
            return _production_shot_name(row["name"], allow_compact=True) if row else ""
        if mode != "only" or channel or shot:
            return ""
        metadata = getattr(self, "metadata", None) or {}
        name = self._only_browsed_shot_name()
        if name:
            return name
        # Saved workflows can keep rendering with their previously authored name.
        codes = metadata.get(PRODUCTION_SHOT_CODES_METADATA)
        return _production_shot_name(codes.get(_production_shot_scope(identity))) if isinstance(codes, dict) else ""

    def _only_browsed_shot_name(self) -> str:
        metadata = getattr(self, "metadata", None) or {}
        if ONLY_SHOT_NAME_METADATA in metadata:
            return _only_shot_output_name(metadata[ONLY_SHOT_NAME_METADATA])
        legacy = metadata.get(ONLY_CGT_CUT_METADATA)
        return _only_shot_output_name(legacy.get("output_name") or legacy.get("source_name")) if isinstance(legacy, dict) else ""

    def _commit_only_shot_name(self, name: str) -> None:
        metadata = dict(self.metadata or {})
        metadata.pop(ONLY_CGT_CUT_METADATA, None)
        metadata[ONLY_SHOT_NAME_METADATA] = name
        self.metadata = metadata
        self._sync_seedance_shot_widget(emit_change=True)

    def _hmb_seedance_production_code_mode(self) -> str:
        mode = self._hmb_seedance_execution_mode()
        if mode == "shot":
            identity = self._shot_identity()
            catalog = getattr(self, "_hmb_shot_catalog_snapshot", None)
            if self._hmb_seedance_catalog_shot(catalog, identity["channel_uuid"], identity["shot_uuid"]) is None:
                return "waiting"
        return mode

    @staticmethod
    def _production_shot_code_notice(mode: str) -> str:
        if mode == "only":
            return PRODUCTION_ONLY_PLAY_SHOT_CODE_REQUIRED
        if mode == "shot":
            return PRODUCTION_BOUND_SHOT_CODE_REQUIRED
        return PRODUCTION_SHOT_CATALOG_WAITING

    def _require_production_shot_code(self, *, from_play: bool = False) -> str:
        code = self._production_shot_code(self._shot_identity())
        if not code:
            mode = self._hmb_seedance_production_code_mode()
            if from_play and mode == "only":
                raise ValueError(PRODUCTION_ONLY_PLAY_SHOT_CODE_REQUIRED)
            raise ValueError(self._production_shot_code_notice(mode))
        return code

    def _accept_production_shot_code(self, request: Any, fields: Mapping[str, Any]) -> None:
        identity = self._shot_identity()
        if (not isinstance(request, dict)
                or set(request) != {"code", "expected_instance", "expected_revision", "channel_uuid", "shot_uuid"}
                or type(request["expected_revision"]) is not int
                or request["expected_revision"] != fields["execution_mode_state_revision"]
                or request["expected_instance"] != fields["execution_mode_instance"]
                or fields["execution_mode"] != "only"
                or not fields["production_shot_code_editable"]
                or any(request[key] != identity[key] for key in ("channel_uuid", "shot_uuid"))
                or self._generation_run_active.is_set()):
            return
        code = _production_shot_name(request["code"])
        if not code and request["code"] != "":
            return
        metadata = dict(self.metadata or {})
        previous = metadata.get(PRODUCTION_SHOT_CODES_METADATA)
        codes = dict(previous) if isinstance(previous, dict) else {}
        key = _production_shot_scope(identity)
        if code:
            codes[key] = code
        else:
            codes.pop(key, None)
        self.metadata = {**metadata, PRODUCTION_SHOT_CODES_METADATA: codes}

    def _hmb_seedance_mode_widget_fields(self) -> dict[str, Any]:
        intent = self._hmb_seedance_mode_intent()
        mode = self._hmb_seedance_production_code_mode()
        pending = self._hmb_seedance_requested_shot_identity()
        requested = ("shot" if intent.get("mode") == "invalid" else intent.get("mode")) or ("shot" if pending else "only" if mode == "only" else "auto")
        fields = {"execution_mode": mode, "requested_mode": requested,
                  "execution_mode_revision": intent.get("revision", 0),
                  "pending_shot": {"channel_uuid": str(pending.get("channel_uuid") or ""),
                                   "shot_uuid": str(pending.get("shot_uuid") or ""),
                                   "number": pending.get("shot_number", 1), "name": str(pending.get("shot_name") or "")[:128]}}
        identity = self._shot_identity()
        fields["production_shot_code"] = "" if mode == "waiting" else self._production_shot_code(identity)
        fields["production_shot_code_editable"] = mode == "only"
        fields["production_shot_code_notice"] = self._production_shot_code_notice(mode)
        key = json.dumps(fields, sort_keys=True, ensure_ascii=False)
        if key != getattr(self, "_hmb_mode_state_key", None):
            self._hmb_mode_state_key = key
            self._hmb_mode_state_revision = int(getattr(self, "_hmb_mode_state_revision", 0)) + 1
        if not getattr(self, "_hmb_mode_instance_id", ""):
            self._hmb_mode_instance_id = uuid4().hex
        return {**fields, "execution_mode_state_revision": self._hmb_mode_state_revision,
                "execution_mode_instance": self._hmb_mode_instance_id}

    def _assert_only_mode_inputs(self) -> None:
        """Only never invokes a shared Shot Agent/Prompt manager implicitly."""
        if self._hmb_seedance_execution_mode() != "only":
            return
        source = self._manual_agent_prompt_source()
        manager_api = getattr(source, "_hmb_shot_manager_enabled", None)
        if callable(manager_api) and manager_api():
            raise _AgentResultUnavailable(
                "Only mode cannot run the shared HMB Shot Agent. Use a Standard Agent or a direct prompt, or explicitly select a Shot.")

    def _shot_identity(self) -> dict[str, Any]:
        intent_getter = getattr(self, "_hmb_seedance_mode_intent", None)
        intent = intent_getter() if callable(intent_getter) else {}
        if intent.get("mode") == "only":
            return {"channel_uuid": "", "shot_uuid": "", "shot_number": 1, "shot_name": SHOT_ONLY_LABEL}
        channel = self._shot_uuid(self.get_parameter_value(SHOT_CHANNEL_UUID_PARAMETER))
        shot_uuid = self._shot_uuid(self.get_parameter_value(SHOT_UUID_PARAMETER))
        bound = bool(channel and shot_uuid)
        try:
            number = int(self.get_parameter_value(SHOT_NUMBER_PARAMETER) or 1)
        except (TypeError, ValueError, OverflowError):
            number = 1
        number = max(1, min(SHOT_ROUTING_MAX_SHOTS, number))
        name = (
            str(
                self.get_parameter_value(SHOT_NAME_PARAMETER) or f"Shot {number}"
            ).strip()[:128]
            or f"Shot {number}"
        ) if bound else SHOT_ONLY_LABEL
        return {
            "channel_uuid": channel if bound else "",
            "shot_uuid": shot_uuid if bound else "",
            "shot_number": number if bound else 1,
            "shot_name": name if bound else SHOT_ONLY_LABEL,
        }

    def _hmb_shot_channel_subscription(self) -> dict[str, Any]:
        identity = self._shot_identity()
        return {
            "schema": "hmb-shot-channel-subscription",
            "version": 1,
            "participant_kind": "seedance",
            "enabled": bool(identity["channel_uuid"] and identity["shot_uuid"]),
            **identity,
        }

    def _hmb_shot_routing_status(self, value: Any) -> None:
        if isinstance(value, dict):
            self._hmb_shot_route_status = deepcopy(value)
            current_route = _seedance_remote_prompt_route_value(
                getattr(self, "_hmb_remote_prompt_route", None)
            )
            discovered_route = self._current_remote_prompt_route()
            if discovered_route["connected"]:
                self._hmb_remote_prompt_route = (
                    _merge_seedance_remote_prompt_route_aliases(
                        current_route,
                        discovered_route,
                    )
                )
            elif (
                value.get("ok") is True
                and value.get("code") == "ready"
                and current_route["connected"]
                and self._shot_identity()["shot_uuid"]
            ):
                # A reset replacement can briefly be undiscoverable between
                # its temporary and final names. Keep the already-proven,
                # pre-armed descriptor for that one ready Shot; a real
                # disconnect/Only transition still clears it below.
                self._hmb_remote_prompt_route = current_route
            else:
                self._hmb_remote_prompt_route = discovered_route
            self._hmb_refresh_managed_prompt_projection()
            self._sync_seedance_shot_widget(emit_change=True)

    def _hmb_managed_prompt_projection(self) -> str | None:
        """Read this Generator's public Shot text, never the Agent's open row.

        ``None`` keeps ordinary/Only/legacy prompt inputs native.  An exact
        manager edge opts into per-Shot presentation, including an empty result
        for a Shot that has not run.  The bounded retained connection index is
        read directly: rendering/saving a prompt must not reconcile the graph
        or perform a whole-Flow discovery pass.
        """
        if hasattr(self, "_web_owner") or bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        identity = self._shot_identity()
        if not identity.get("channel_uuid") or not identity.get("shot_uuid"):
            return None
        try:
            connections = GriptapeNodes.FlowManager().get_connections()
            prompt = self.get_parameter_by_name("prompt")
            edges = connections.get_incoming_connections_to_parameter(self, prompt) if prompt is not None else []
        except Exception:
            return None
        if not isinstance(edges, (list, tuple)) or len(edges) != 1:
            return None
        edge = edges[0]
        if (getattr(edge, "target_node", None) is not self
                or getattr(getattr(edge, "target_parameter", None), "name", "") != "prompt"
                or getattr(getattr(edge, "source_parameter", None), "name", "") != "output"):
            return None
        source = getattr(edge, "source_node", None)
        manager = getattr(source, "_hmb_shot_manager_enabled", None)
        preview = getattr(source, "_hmb_agent_shot_preview", None)
        if not callable(manager) or not callable(preview):
            return None
        try:
            if manager() is not True:
                return None
            # The edge object carries the actual node instance, so a deleted
            # or replaced owner cannot donate another instance's visible text.
            if bool(getattr(source, "_hmb_node_deleted", False)):
                return ""
            value = preview(channel_uuid=identity["channel_uuid"], shot_uuid=identity["shot_uuid"])
        except Exception:
            return ""
        if not isinstance(value, dict) or not isinstance(value.get("text"), str):
            return ""
        shot = value.get("shot")
        if (not isinstance(shot, dict)
                or any(shot.get(key) != identity.get(key)
                       for key in ("channel_uuid", "shot_uuid"))):
            return ""
        return value["text"]

    def _get_raw_parameter_value(self, param_name: str) -> Any:
        if param_name == PROMPT_SOUND_AUDIO_DISPLAY_PARAMETER:
            return True
        if param_name == "prompt":
            projected = self._hmb_managed_prompt_projection()
            if projected is not None:
                return projected
        value = super()._get_raw_parameter_value(param_name)
        if param_name in {"reference_images", VIDEO_REFERENCES_PARAMETER, "reference_audio"} and isinstance(value, list):
            # The SDK tracks each object's id while saving the workflow, but
            # produces temporary raw values for ParameterList. Keep the three
            # lists alive so a video list cannot be serialized as an image list.
            if not hasattr(self, "_hmb_native_reference_aggregates"):
                self._hmb_native_reference_aggregates = {}
            self._hmb_native_reference_aggregates[param_name] = value
        return value

    def _hmb_refresh_managed_prompt_projection(
        self, *, source_node: Any = None, channel_uuid: str = "", shot_uuid: str = "", force: bool = False,
    ) -> bool:
        """Refresh only an exact manager-owned prompt; never execute an Agent."""
        if bool(getattr(self, "_hmb_prompt_projection_syncing", False)):
            return False
        identity = self._shot_identity()
        if ((channel_uuid and channel_uuid != identity.get("channel_uuid"))
                or (shot_uuid and shot_uuid != identity.get("shot_uuid"))):
            return False
        if source_node is not None:
            try:
                connections = GriptapeNodes.FlowManager().get_connections()
                parameter = self.get_parameter_by_name("prompt")
                edges = connections.get_incoming_connections_to_parameter(self, parameter) if parameter is not None else []
                if len(edges) != 1 or getattr(edges[0], "source_node", None) is not source_node:
                    return False
            except Exception:
                return False
        self._hmb_refresh_prompt_sound_audio()
        projected = self._hmb_managed_prompt_projection()
        if projected is None:
            return False
        if not force and getattr(self, "parameter_values", {}).get("prompt") == projected:
            if self._has_saved_render_authoring():
                self._sync_seedance_shot_widget(emit_change=True)
            return False
        self._hmb_prompt_projection_syncing = True
        try:
            # Store the same value that SDK serialization and native UI events
            # read.  Public graph ports remain unchanged for old workflows.
            super().set_parameter_value("prompt", projected)
        finally:
            self._hmb_prompt_projection_syncing = False
        return True

    def after_incoming_connection(self, source_node: Any, source_parameter: Any, target_parameter: Any) -> None:
        result = super().after_incoming_connection(source_node, source_parameter, target_parameter)
        target_name = getattr(target_parameter, "name", "")
        if target_name == "prompt":
            _sync_only_agent_connection(source_node, source_parameter)
            self._hmb_refresh_managed_prompt_projection(source_node=source_node, force=True)
        elif target_name == SHOT_FINISH_LOOK_INPUT_PARAMETER:
            previous = getattr(self, "_hmb_finish_receipt_source", None)
            if previous is not None and previous() is not source_node:
                self._hmb_release_finish_receipt()
        elif target_name == SHOT_SOUND_INPUT_PARAMETER:
            self._hmb_refresh_prompt_sound_audio()
        elif getattr(target_parameter, "parent_container_name", None) == "reference_images":
            self._schedule_saved_loader_previews()
        return result

    def after_incoming_connection_removed(self, source_node: Any, source_parameter: Any, target_parameter: Any) -> None:
        result = super().after_incoming_connection_removed(source_node, source_parameter, target_parameter)
        if getattr(target_parameter, "name", "") == SHOT_FINISH_LOOK_INPUT_PARAMETER:
            _shot_routing.release_source_receiver(source_node, self)
            previous = getattr(self, "_hmb_finish_receipt_source", None)
            if previous is not None and previous() is source_node:
                self._hmb_finish_receipt_source = None
        if getattr(target_parameter, "name", "") == "prompt":
            _sync_only_agent_connection(source_node, source_parameter, removed=True)
        if getattr(target_parameter, "name", "") in {"prompt", SHOT_SOUND_INPUT_PARAMETER}:
            self._hmb_refresh_prompt_sound_audio()
        return result

    def _hmb_release_finish_receipt(self) -> None:
        reference = getattr(self, "_hmb_finish_receipt_source", None)
        self._hmb_finish_receipt_source = None
        previous = reference() if reference is not None else None
        if previous is not None:
            _shot_routing.release_source_receiver(previous, self)

    def _hmb_hydrate_sound_source(self, _source: Any) -> None:
        self._hmb_refresh_prompt_sound_audio()

    def _hmb_refresh_prompt_sound_audio(self) -> None:
        """Project the exact current Prompt binding without changing saved controls."""
        if (not getattr(self, "_hmb_sound_port_registered", False)
                or getattr(self, "_hmb_node_deleted", False) or hasattr(self, "_web_owner")):
            return
        remote = self._hmb_has_prompt_sound_audio()
        manual = self.get_parameter_by_name("generate_audio")
        display = self.get_parameter_by_name(PROMPT_SOUND_AUDIO_DISPLAY_PARAMETER)
        if manual is not None and display is not None:
            if manual.settable == remote:
                manual.settable = not remote
            if manual.hide_property != remote:
                manual.hide_property = remote
            label = "Generate Audio Input" if remote else None
            if manual.display_name != label:
                manual.display_name = label
            if display.hide == remote:
                display.hide = not remote
                display.track_change("value", True)
                self.emit_parameter_changes()

    def _hmb_has_prompt_sound_audio(self) -> bool:
        """Read authored metadata through the retained Agent/Prompt chain."""
        if not getattr(self, "_hmb_sound_port_registered", False):
            return False
        try:
            if self._hmb_seedance_execution_mode() != "shot":
                return False
            raw_model = str(self.get_parameter_value("model_id") or "").strip()
            if MODEL_ID_ALIASES.get(raw_model, raw_model) not in BROKER_SUPPORTED_MODEL_IDS:
                return False
            shot = self._hmb_shot_channel_subscription()
            scope = {key: shot[key] for key in ("channel_uuid", "shot_uuid")}
            agent = self._manual_agent_prompt_source()
            if agent is None or self._hmb_preflight_kind(agent) != "HMBAgentLibrary":
                return False
            if agent._hmb_shot_manager_enabled():
                prompt = agent._hmb_manager_prompt_owner(**scope)
                if self._hmb_preflight_kind(prompt) != "HMBPromptLibrary":
                    return False
                snapshot = prompt._hmb_sound_snapshot_for(**scope)
            else:
                snapshot = agent._hmb_sound_snapshot_for(**scope)
            if not snapshot:
                return False
            from _hmb_sound import REFERENCE_EXTENSIONS, normalize_sound_snapshot
            snapshot = normalize_sound_snapshot(snapshot)
            source = self._exact_incoming_source(SHOT_SOUND_INPUT_PARAMETER, "SHOT_SOUND_OUT", required=False)
            if source is not None:
                if self._hmb_preflight_kind(source) != "HMBSoundLibrary":
                    return False
                originals = normalize_sound_snapshot(source._hmb_sound_snapshot_for(**scope))
                if originals:
                    self._validate_prompt_sound_originals(snapshot, originals, shot)
            return (snapshot.get("channel_uuid") == scope["channel_uuid"]
                    and not snapshot.get("preparing") and not snapshot.get("preparation_error")
                    and any(row["enabled"] and row["purpose"] in {"reference", "both"}
                        and all(row[key] == value for key, value in scope.items())
                        and Path(row["path"]).suffix.casefold() in REFERENCE_EXTENSIONS
                        for row in snapshot.get("tracks", [])))
        except Exception:
            # Unavailable source information must never enable an authored control.
            return False

    @staticmethod
    def _agent_route_subscription(source_node: Any, identity: dict[str, Any]) -> Any:
        """Describe this Generator's Shot independently of the open Agent row.

        This is UI decoration only. The physical edge and immutable per-run
        result continue to establish execution authority.
        """
        try:
            manager = getattr(source_node, "_hmb_shot_manager_enabled", None)
            if callable(manager) and manager():
                declared = source_node._hmb_agent_shot_subscriptions()
                if not isinstance(declared, (list, tuple)) or len(declared) > 5:
                    return None
                fields = ("channel_uuid", "shot_uuid", "shot_number", "shot_name")
                exact = [item for item in declared if isinstance(item, dict)
                         and item.get("participant_kind") == "agent" and item.get("enabled") is True
                         and all(item.get(key) == identity.get(key) for key in fields)]
                return exact[0] if len(exact) == 1 else None
            getter = getattr(source_node, "_hmb_shot_channel_subscription", None)
            return getter() if callable(getter) else None
        except Exception:
            return None

    def _hmb_prepare_remote_prompt_route(self, source_node: Any) -> bool:
        """Pre-arm exact old/new edge hiding before retained-mode mutation.

        The real graph edge remains execution authority. This bounded UI-only
        descriptor is published first so neither the initial connection nor a
        Shot A -> B replacement can paint a transient cable.
        """

        identity = self._shot_identity()
        subscription = self._agent_route_subscription(source_node, identity)
        if (
            not identity["channel_uuid"]
            or not identity["shot_uuid"]
            or not isinstance(subscription, dict)
            or subscription.get("participant_kind") != "agent"
            or subscription.get("enabled") is not True
            or self._shot_uuid(subscription.get("channel_uuid"))
            != identity["channel_uuid"]
            or self._shot_uuid(subscription.get("shot_uuid"))
            != identity["shot_uuid"]
            or subscription.get("shot_number") != identity["shot_number"]
            or subscription.get("shot_name") != identity["shot_name"]
        ):
            return False
        current = _seedance_remote_prompt_route_value(
            getattr(self, "_hmb_remote_prompt_route", None)
        )
        next_source_name = str(getattr(source_node, "name", ""))
        prepared = _merge_seedance_remote_prompt_route_aliases(
            current,
            {
                "connected": True,
                "source_node_name": next_source_name,
                "target_node_name": str(getattr(self, "name", "")),
            },
        )
        if not prepared["connected"]:
            return False
        if prepared != current:
            self._hmb_remote_prompt_route = prepared
            self._sync_seedance_shot_widget(emit_change=True)
        return True

    def _current_remote_prompt_route(self) -> dict[str, Any]:
        """Describe one proven same-Shot public Agent prompt connection."""

        disconnected = _seedance_remote_prompt_route_value()
        identity = self._shot_identity()
        if not identity["channel_uuid"] or not identity["shot_uuid"]:
            return disconnected
        try:
            source_node = self._manual_agent_prompt_source()
        except Exception:
            # UI decoration is fail-visible. Runtime prompt text is accepted
            # independently; direct Shot media retains its own strict proof.
            return disconnected
        if source_node is None:
            return disconnected
        subscription = self._agent_route_subscription(source_node, identity)
        if (
            not isinstance(subscription, dict)
            or subscription.get("participant_kind") != "agent"
            or subscription.get("enabled") is not True
            or self._shot_uuid(subscription.get("channel_uuid"))
            != identity["channel_uuid"]
            or self._shot_uuid(subscription.get("shot_uuid"))
            != identity["shot_uuid"]
            or subscription.get("shot_number") != identity["shot_number"]
            or subscription.get("shot_name") != identity["shot_name"]
        ):
            return disconnected
        return _seedance_remote_prompt_route_value(
            {
                "connected": True,
                "source_node_name": str(getattr(source_node, "name", "")),
                "target_node_name": str(getattr(self, "name", "")),
            }
        )

    def _hmb_reconcile_basket_shot_routing(self, image: Any, routing_snapshot: Any) -> bool:
        if (getattr(self, "metadata", {}) or {}).get(SEEDANCE_SETUP_PENDING) is not True:
            return False
        self._hmb_reconcile_shot_routing(
            routing_snapshot, basket_shot_uuid=initial_seedance_shot(self, image),
        )
        return True

    @hmb_binding_mutation
    def _hmb_reconcile_shot_routing(self, routing_snapshot: Any, *, basket_shot_uuid: str = "") -> None:
        snapshot = self._validate_shot_catalog_snapshot(routing_snapshot)
        identity = self._shot_identity()
        suspended = getattr(self, "_hmb_suspended_shot_identity", None)
        intent_getter = getattr(self, "_hmb_seedance_mode_intent", None)
        intent = intent_getter() if callable(intent_getter) else {}
        if intent.get("mode") == "invalid":
            self._hmb_shot_route_status = {"ok": False, "code": "mode_invalid", "details": "Select Only or a valid Shot again."}
            return
        if intent.get("mode") == "only":
            identity = {"channel_uuid": "", "shot_uuid": ""}
            suspended = None
        elif intent.get("mode") == "shot":
            identity = {key: intent[key] for key in ("channel_uuid", "shot_uuid", "shot_number", "shot_name")}
            if identity["channel_uuid"] != snapshot["channel_uuid"]:
                self._hmb_shot_route_status = {"ok": False, "code": "remote_waiting", "details": "Waiting for the selected Shot publisher."}
                return
            suspended = identity
        if (not identity["shot_uuid"] and isinstance(suspended, dict)
                and suspended.get("channel_uuid") == snapshot["channel_uuid"]):
            identity = suspended
        if identity["channel_uuid"] and identity["channel_uuid"] != snapshot["channel_uuid"]:
            raise RuntimeError("Seedance Shot channel does not match the ImageAsset publisher.")
        previous = self._hmb_shot_catalog_snapshot
        if isinstance(previous, dict) and previous.get("channel_uuid") == snapshot["channel_uuid"]:
            previous_generation = int(previous.get("generation") or 0)
            if snapshot["generation"] < previous_generation:
                raise RuntimeError("Seedance Shot catalog generation moved backwards.")
            if snapshot["generation"] == previous_generation and (
                snapshot["metadata_sha256"] != previous.get("metadata_sha256")
            ):
                raise RuntimeError("Seedance Shot catalog changed without a new generation.")
        selected = next(
            (item for item in snapshot["shots"] if item["shot_uuid"] == identity["shot_uuid"]),
            None,
        )
        self._hmb_shot_catalog_snapshot = snapshot
        self._hmb_shot_catalog_generation = snapshot["generation"]
        available_snapshot = self._hmb_available_seedance_shot_catalog(snapshot)
        available_shots = (
            available_snapshot.get("shots", [])
            if isinstance(available_snapshot, dict)
            else []
        )
        if isinstance(selected, dict) and selected not in available_shots:
            selected = None
        if (not intent and identity.get("channel_uuid") and identity.get("shot_uuid")
                and selected is None):
            # Legacy auto-bound workflows have no explicit mode metadata yet.
            # Removing one Shot must retain its exact owner just like removing
            # the whole publisher. Otherwise clearing the visible quartet lets
            # this Generator claim another Shot on the following routing turn.
            # Persist the pending identity so saving while it is absent is safe.
            pending_identity = dict(identity)
            self._hmb_suspended_shot_identity = pending_identity
            suspended = pending_identity
            self.metadata = {
                **dict(getattr(self, "metadata", {}) or {}),
                SEEDANCE_EXECUTION_MODE_METADATA: {
                    "schema": SEEDANCE_EXECUTION_MODE_SCHEMA,
                    "version": 1,
                    "revision": 1,
                    "mode": "shot",
                    **pending_identity,
                },
            }
        labels: list[str] = []
        selector_map: dict[str, dict[str, Any]] = {}
        for item in available_shots:
            label = f"{item['number']:02d} · {item['name']}"
            labels.append(label)
            selector_map[label] = item
        self._set_seedance_shot_choices(labels)
        self._hmb_shot_selector_map = selector_map
        basket_pending = (getattr(self, "metadata", {}) or {}).get(SEEDANCE_SETUP_PENDING) is True
        if basket_pending and not intent and not identity.get("shot_uuid") and basket_shot_uuid:
            selected = next((row for row in available_shots if row["shot_uuid"] == basket_shot_uuid), None)
            if selected is not None:
                self._hmb_commit_seedance_mode(basket_shot_uuid)
        # A manually added node can auto-adopt the first available Shot.
        # Rodong Mart initializes from the active shot of its own ImageAsset.
        # Once the user explicitly chooses
        # Only, later catalog refreshes must preserve that independent mode.
        # Existing UUIDs retain authority across rename/renumber.  A deleted
        # UUID must never silently become another Shot merely because that Shot
        # inherited its display number; only a fresh, still-auto-claiming node
        # may adopt the first available UUID.
        fallback_to_available = bool(
            not intent
            and not basket_pending
            and not identity.get("shot_uuid")
            and not isinstance(suspended, dict)
            and self.get_parameter_value(SHOT_AUTOCLAIM_ENABLED_PARAMETER)
        )
        self._apply_seedance_shot_selection(
            selected["shot_uuid"] if isinstance(selected, dict) else "",
            fallback_to_available=fallback_to_available,
            available_catalog=available_snapshot,
        )
        if self._shot_identity().get("shot_uuid"):
            self._hmb_suspended_shot_identity = None
        self._hmb_shot_route_status = {
            "schema": "hmb-shot-routing-status",
            "version": 1,
            "ok": True,
            "code": (
                "catalog_ready"
                if self._hmb_shot_channel_subscription()["enabled"]
                else "remote_waiting"
            ),
            "details": "",
        }

    @hmb_binding_mutation
    def _hmb_reconcile_replacement_shot_routing(
        self,
        routing_snapshot: Any,
    ) -> None:
        """Adopt one router-proven replacement for an orphaned Image channel.

        The ordinary catalog callback deliberately rejects channel changes.
        The central reconciler calls this narrower entry point only after it has
        proven that the saved channel is absent, exactly one new Image publisher
        is active, and all old managed edges have been removed.
        """

        snapshot = self._validate_shot_catalog_snapshot(routing_snapshot)
        identity = self._shot_identity()
        if not identity["shot_uuid"]:
            suspended = getattr(self, "_hmb_suspended_shot_identity", None)
            if isinstance(suspended, dict):
                identity = suspended
        if (
            not identity["channel_uuid"]
            or identity["channel_uuid"] == snapshot["channel_uuid"]
        ):
            self._hmb_reconcile_shot_routing(snapshot)
            return
        # Validation happens before mutation. Once the central reconciler has
        # established orphan replacement, discard only remote authority and the
        # obsolete quartet, then let the strict callback adopt the new first Shot.
        self._hmb_clear_shot_routing_catalog("channel_replaced")
        self._hmb_reconcile_shot_routing(snapshot)

    @hmb_binding_mutation
    def _hmb_clear_shot_routing_catalog(
        self,
        reason: str = "publisher_unavailable",
    ) -> dict[str, Any]:
        """Clear remote authority without touching standalone generation inputs."""

        identity = self._shot_identity()
        if str(reason) == "publisher_unavailable":
            if identity["channel_uuid"] and identity["shot_uuid"]:
                # A temporary missing publisher must not reassign this node by
                # display number or borrow a standalone Picker's new channel.
                self._hmb_suspended_shot_identity = {
                    "channel_uuid": identity["channel_uuid"],
                    "shot_uuid": identity["shot_uuid"],
                }
        else:
            self._hmb_suspended_shot_identity = None
        self._hmb_shot_catalog_snapshot = None
        self._hmb_shot_catalog_generation = 0
        self._hmb_shot_selector_map = {}
        self._set_seedance_shot_choices([])
        self._apply_seedance_shot_selection("", fallback_to_available=False)
        self._hmb_shot_route_status = {
            "schema": "hmb-shot-routing-status",
            "version": 1,
            "ok": False,
            "code": "remote_waiting",
            "details": str(reason or "publisher_unavailable").strip()[:128],
        }
        mode_getter = getattr(self, "_hmb_seedance_execution_mode", None)
        if callable(mode_getter) and mode_getter() == "only":
            self._hmb_shot_route_status.update(ok=True, code="only", details="Only mode has no managed Shot dependency.")
        return self._hmb_shot_channel_subscription()

    def _hmb_reject_duplicate_shot_selection(
        self,
        reason: str = "duplicate_seedance_shot",
    ) -> dict[str, Any]:
        """Fail a duplicate claim closed by returning this generator to Only."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return self._hmb_shot_channel_subscription()
        self._hmb_suspended_shot_identity = None
        self._set_hidden_control_value(
            SHOT_AUTOCLAIM_ENABLED_PARAMETER,
            False,
        )
        self._apply_seedance_shot_selection(
            "",
            fallback_to_available=False,
        )
        self._hmb_shot_route_status = {
            "schema": "hmb-shot-routing-status",
            "version": 1,
            "ok": False,
            "code": str(reason or "duplicate_seedance_shot").strip()[:128],
            "details": "Duplicate Shot ownership was rejected; Only mode is active.",
        }
        return self._hmb_shot_channel_subscription()

    def _reconcile_shared_shot_routing(self, *, strict: bool = False) -> dict[str, Any]:
        if self._hmb_shared_routing_in_progress:
            return {"ok": True, "code": "reentrant", "changed": 0}
        initial_enabled = bool(self._hmb_shot_channel_subscription()["enabled"])
        self._hmb_shared_routing_in_progress = True
        try:
            result = _shot_routing.reconcile_shot_routing(self)
            if not initial_enabled and self._hmb_shot_channel_subscription()["enabled"]:
                result = _shot_routing.reconcile_shot_routing(self)
        finally:
            self._hmb_shared_routing_in_progress = False
        if (strict and isinstance(result, dict)
                and result.get("code") == "workflow_migration_failed"
                and self._hmb_seedance_execution_mode() != "only"):
            raise RuntimeError(
                "Legacy Shot connections need confirmation. Reconnect the original Prompt/Agent "
                "to their own Shots before rendering. Original inputs and recovery records are preserved."
            )
        if strict and self._hmb_shot_channel_subscription()["enabled"]:
            if not isinstance(result, dict):
                raise RuntimeError("Seedance Shot routing result is invalid.")
            prefix = str(getattr(self, "name", "") or "") + ":"
            failures = result.get("failures")
            own_failures = [
                str(item)
                for item in (failures if isinstance(failures, (list, tuple)) else ())
                if str(item).startswith(prefix)
            ]
            if own_failures:
                raise RuntimeError("Seedance Shot routing is incomplete or ambiguous.")
            status = self._hmb_shot_route_status
            if isinstance(status, dict) and status and not bool(status.get("ok", True)):
                raise RuntimeError("Seedance Shot routing is incomplete or ambiguous.")
        return result if isinstance(result, dict) else {
            "ok": False,
            "code": "invalid_result",
            "changed": 0,
        }

    def _hmb_post_registration_shot_discovery(self) -> None:
        """Adopt an already-hydrated Shot/Agent chain after node registration.

        Registration order is not guaranteed by the host.  A newly dragged or
        recreated Seedance node therefore performs one authoritative same-flow
        discovery pass instead of waiting for another ImageAsset/Prompt/Agent
        edit event before discovering its exact hidden Shot connections.
        """

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        try:
            self._reconcile_shared_shot_routing()
        finally:
            self._restore_generation_recovery_preview()

    def _hmb_post_hydration_state_restore(self) -> None:
        """Restore durable preview state after the newest serialized replay."""

        self._refresh_only_project_choices()
        saved = _seedance_recovery_value(self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER))
        retired = getattr(self, "_hmb_retired_model_value", "")
        if saved["task_id"] and not saved.get("model_id") and retired in RETIRED_SEEDANCE_MODEL_VALUES:
            self.parameter_values[SEEDANCE_RECOVERY_PARAMETER] = {**saved, "model_id": retired}
        self._restore_generation_recovery_preview()
        self._hmb_refresh_prompt_sound_audio()
        self._schedule_saved_loader_previews()

    def _schedule_saved_loader_previews(self) -> None:
        """Coalesce restored wires and saved values on the workflow's event loop."""
        if not self.get_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER):
            return
        try:
            loop = GriptapeNodes.EventManager().event_loop
            if loop is None or not loop.is_running():
                return
        except (AttributeError, RuntimeError):
            return
        def schedule():
            pending = getattr(self, "_hmb_loader_preview_task", None)
            if pending is not None and not pending.done():
                self._hmb_loader_previews_pending = True
                return
            self._hmb_loader_preview_task = loop.create_task(self._refresh_saved_loader_previews())
        loop.call_soon_threadsafe(schedule)

    async def _refresh_saved_loader_previews(self) -> None:
        # The SDK can send parameter replay and connection events in either order.
        while not getattr(self, "_hmb_node_deleted", False):
            self._hmb_loader_previews_pending = False
            try:
                await self._restore_saved_loader_previews()
            except (AttributeError, FileLoadError, KeyError, OSError, RuntimeError, ValueError):
                logger.debug("Could not restore saved Load Image previews", exc_info=True)
            if not self._hmb_loader_previews_pending:
                break

    async def _restore_saved_loader_previews(self, *, path_wires_only: bool = False) -> None:
        """Restore the standard loader's displayed *and* executable image before Play."""
        if self._hmb_seedance_execution_mode() != "only":
            return
        project_id = self._selected_only_project().get("project_id")
        task = self.get_parameter_value(TASK_PARAMETER)
        if not project_id or TASK_INPUT_MODES.get(task) != INPUT_MODE_MULTIMODAL_REFERENCES:
            return
        params = {"_hmb_generation_mode": "only", TASK_PARAMETER: task}
        children = self.get_parameter_by_name("reference_images").get_child_parameters()
        names = [child.name for child in children if self._has_reference_value(self.get_parameter_value(child.name))]
        for slot, name in enumerate(names, 1):
            try:
                source = str(self._coerce_reference_value(self.get_parameter_value(name)))
                binding = self._only_reference_image_loader(params, slot, source)
                if binding is None:
                    continue
                _, port, loader, _ = binding
                if path_wires_only and port != "path":
                    continue
                def loader_values():
                    return tuple(str(self._coerce_reference_value(v)) if v is not None else "" for v in (
                        loader.get_parameter_value("image"), loader.get_parameter_value("path"),
                        loader.parameter_output_values.get("image"), loader.parameter_output_values.get("path")))
                before = loader_values()
                # The input/output spellings can be different on an old save, but a new
                # selection of a different file or an upstream-driven loader wins.
                basename = Path(source.replace("\\", "/")).name.casefold()
                if any(Path(v.replace("\\", "/")).name.casefold() != basename for v in before if v):
                    continue
                resolved = None
                workspace_reference = False
                if port == "path":
                    resolved = await asyncio.to_thread(self._only_load_image_path,
                        params, slot, source, recover_missing=True)
                    workspace_reference = resolved is not None
                    if not workspace_reference:
                        # A live Path selection owns its original. Registered
                        # preview recovery is reserved for an unavailable file.
                        try:
                            await asyncio.to_thread(self._only_resolved_loader_image, source)
                        except (OSError, RuntimeError, ValueError, FileLoadError):
                            pass
                        else:
                            continue
                if not resolved:
                    resolved = await asyncio.to_thread(self._only_registered_workspace_image, params, slot, source, project_id)
                if not resolved:
                    continue
                path, digest = resolved
                if workspace_reference:
                    original = Path(path)
                    portable = f"{{project_dir}}/{original.parent.name}/{original.name}"
                    with suppress(OSError, RuntimeError, ValueError, FileLoadError):
                        if await asyncio.to_thread(self._only_resolved_loader_image, portable) == original:
                            path = portable
                if all(v == path for v in before) and source == path:
                    continue
                if (getattr(self, "_hmb_node_deleted", False) or loader_values() != before
                        or self._hmb_seedance_execution_mode() != "only" or task != self.get_parameter_value(TASK_PARAMETER)
                        or self._selected_only_project().get("project_id") != project_id
                        or self._exact_incoming_source(name, port, required=False) is not loader
                        or str(self._coerce_reference_value(self.get_parameter_value(name))) != source):
                    continue
                from griptape_nodes.retained_mode.retained_mode import RetainedMode
                if any(RetainedMode.get_connections_for_parameter(field, loader.name).incoming_connections
                       for field in ("image", "path")):
                    continue
                image = ImageUrlArtifact(path)
                # Use the SDK's restore setters to keep input and output in agreement without
                # executing the loader (which could generate a mask) or retrieving a provider job.
                for field, value in (("image", image), ("path", path)):
                    loader.set_parameter_value(field, value, initial_setup=True)
                    loader.publish_update_to_parameter(field, value)
                self.set_parameter_value(name, path if port == "path" else image, initial_setup=True)
                saved = dict(self.get_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER) or {})
                saved.update(dict.fromkeys(self._local_reference_paths(path), digest))
                self.set_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER, saved, emit_change=False)
            except (AttributeError, FileLoadError, KeyError, OSError, RuntimeError, ValueError):
                logger.debug("Could not restore Load Image in reference slot %d", slot, exc_info=True)

    @hmb_binding_mutation
    def set_parameter_value(
        self,
        param_name: str,
        value: Any,
        *,
        initial_setup: bool = False,
        emit_change: bool = True,
        skip_before_value_set: bool = False,
    ) -> None:
        """Intercept retired/unknown model values before Options coercion.

        Griptape's Options converter replaces an out-of-list saved value with
        the first choice before node callbacks run. Inspecting the raw value at
        this boundary is therefore required both to migrate retired Mini
        workflows and to prevent an unknown model from silently becoming Full.
        """

        if not initial_setup and not getattr(self, "_hmb_shot_syncing", False):
            # Options coerces stale labels to its first choice (Only). Reject the
            # original value before that conversion can detach a bound Shot.
            if (param_name == SHOT_SELECTOR_PARAMETER and value != SHOT_ONLY_LABEL
                    and getattr(self, "_hmb_shot_catalog_snapshot", None)
                    and str(value or "") not in self._hmb_shot_selector_map):
                raise ValueError("선택 가능한 샷 목록이 바뀌었습니다. 남은 번호에서 선택하세요.")
            if param_name in _SHOT_RENDER_EDIT_FIELDS and value != self.get_parameter_value(param_name):
                self._assert_render_setting_editable(param_name)
        if param_name == "mode":
            if value not in STOCK_MODE_ACTIONS:
                raise ValueError(f"Unsupported Seedance Mode: {value!r}")
            # Keep one authoring state for saved Shot, Only and wired inputs.
            # The hidden legacy property also drives the Draft receipt and Final checks.
            if self.get_parameter_by_name("draft_action") is not None:
                action = STOCK_MODE_ACTIONS[value]
                if self.get_parameter_value("draft_action") != action:
                    self.set_parameter_value("draft_action", action, initial_setup=initial_setup,
                                             emit_change=emit_change)
                return
        if initial_setup and param_name in (DRAFT_SOURCE_PARAMETER, DRAFT_SOURCES_PARAMETER, SEEDANCE_RECOVERY_PARAMETER):
            self._remember_restored_draft_picker(param_name, value)
        if param_name == "local_video_upload_service" and value not in LOCAL_VIDEO_UPLOAD_SERVICES:
            value = LOCAL_VIDEO_UPLOAD_TOS
        elif param_name == "auto_publish_local_videos":
            value = True
        if param_name == BROKER_SERVER_URL_PARAMETER:
            # Workflow hydration is never permission to replace the user's
            # PC-wide setting. Old serialized per-node values are ignored.
            if initial_setup:
                super().set_parameter_value(param_name, _broker_display_server_url(),
                    initial_setup=True, emit_change=emit_change, skip_before_value_set=True)
                return
            try:
                selected = _broker_config.normalize_broker_base_url(value, allow_empty=True)
            except ValueError as exc:
                raise _BrokerUnavailableError(str(exc)) from exc
            current = _broker_display_server_url()
            if selected != current:
                for node in tuple(_BROKER_SETTING_NODES.values()):
                    active = getattr(node, "_generation_run_active", None)
                    if ((active is not None and active.is_set())
                            or getattr(node, "_generation_refresh_running", False)
                            or getattr(node, "_broker_action_running", False)
                            or getattr(node, "_hmb_draft_finalize_pending", False)):
                        raise ValueError("Wait for active Broker work to finish before changing the shared address.")
            _broker_config.save_broker_base_url(selected)
            self._on_shared_broker_address_changed(selected)
            return
        if param_name == SEEDANCE_RECOVERY_PARAMETER:
            value = _seedance_recovery_value(value)
            if not value["journal_id"]:
                previous = _seedance_recovery_value(self.get_parameter_value(param_name))
                value["journal_id"] = previous["journal_id"] or str(uuid4())
        elif param_name == SHOT_PICKER_INPUT_PARAMETER:
            if isinstance(value, dict):
                value = deepcopy(value)
            elif isinstance(value, str):
                text = value.strip()
                parsed_value: Any = {}
                if (
                    text
                    and len(text) <= SHOT_PICKER_LEGACY_JSON_MAX_BYTES
                    and len(text.encode("utf-8", errors="ignore"))
                    <= SHOT_PICKER_LEGACY_JSON_MAX_BYTES
                ):
                    with suppress(TypeError, ValueError):
                        parsed = json.loads(text)
                        if isinstance(parsed, dict):
                            parsed_value = deepcopy(parsed)
                value = parsed_value
            else:
                value = {}
        elif param_name == "prompt":
            projected = self._hmb_managed_prompt_projection()
            if projected is not None:
                # A legacy workflow can carry an authored input even when its
                # live port is now managed by an Agent. Preserve the exact
                # serialized input before applying the per-Shot projection.
                # Recovery is inert metadata: never send it to a model, expose
                # it as a port, or overwrite an older recovery on reopen.
                metadata = getattr(self, "metadata", None)
                if (initial_setup and isinstance(value, str) and value and value != projected
                        and isinstance(metadata, dict) and _HMB_LEGACY_PROMPT_RECOVERY_METADATA not in metadata):
                    metadata[_HMB_LEGACY_PROMPT_RECOVERY_METADATA] = {
                        "schema": "hmb-legacy-prompt-recovery", "version": 1, "value": value,
                    }
                value = projected
                if (not initial_setup
                        and getattr(self, "parameter_values", {}).get("prompt") == projected):
                    # The shared native Agent output port also echoes its
                    # currently displayed Shot on ordinary editor changes.
                    # An authenticated managed receiver already has its own
                    # exact UUID result; do not publish the same full native
                    # parameter again to every connected Generator. Hydration
                    # and unmanaged/Only inputs keep the native setter path.
                    return

        previous_model_id = ""
        if param_name == "model_id":
            previous_model_raw = str(
                self.get_parameter_value("model_id") or MODEL_NAME_SEEDANCE_2_5
            ).strip()
            previous_model_id = MODEL_ID_ALIASES.get(
                previous_model_raw,
                previous_model_raw,
            )
            raw_model = str(value or "").strip()
            if raw_model in RETIRED_SEEDANCE_MODEL_VALUES:
                self._hmb_retired_model_value = raw_model
                self._hmb_retired_model_migration_pending = True
                self._hmb_retired_model_replacement = False
                value = MODEL_NAME_SEEDANCE_2_5
            elif raw_model not in MODEL_ID_ALIASES:
                raise ValueError(
                    f"Unsupported Volcengine Seedance model: {raw_model!r}."
                )
            else:
                value = MODEL_DISPLAY_NAME_BY_ID[MODEL_ID_ALIASES[raw_model]]
        elif param_name == TASK_PARAMETER:
            raw_task = str(value or "").strip()
            if raw_task not in TASK_STORAGE_CHOICES:
                raise ValueError(f"Unsupported Seedance task: {raw_task!r}.")
            # Task can arrive before model_id during saved-workflow hydration
            # or connected-input delivery. Keep the converter permissive until
            # both values are known, then narrow/fallback deterministically.
            task_parameter = self.get_parameter_by_name(TASK_PARAMETER)
            if task_parameter is not None:
                task_parameter.ui_options = {
                    **task_parameter.ui_options,
                    "simple_dropdown": list(TASK_STORAGE_CHOICES),
                }
            value = raw_task
        elif param_name == "output_format":
            raw_format = str(value or "").strip().lower()
            if raw_format not in OUTPUT_FORMAT_CHOICES:
                raise ValueError(
                    f"Unsupported Seedance output format: {raw_format!r}."
                )
            output_parameter = self.get_parameter_by_name("output_format")
            if output_parameter is not None:
                output_parameter.ui_options = {
                    **output_parameter.ui_options,
                    "simple_dropdown": list(OUTPUT_FORMAT_CHOICES),
                }
            value = raw_format
        elif param_name == "draft_action" and initial_setup:
            if (getattr(self, "_hmb_retired_model_value", "")
                    and not getattr(self, "_hmb_retired_model_replacement", False)):
                value = DRAFT_ACTION_OFF
            # Native cold replay can restore Draft before its 480p resolution
            # and Only selection. A constructor's Off-only visible menu must
            # not coerce a known saved action to Off before callbacks can run.
            if not isinstance(value, str) or value not in DRAFT_ACTION_CHOICES:
                raise ValueError("Unsupported saved Draft action.")
            draft_parameter = self.get_parameter_by_name("draft_action")
            if draft_parameter is not None:
                draft_parameter.ui_options = {**draft_parameter.ui_options,
                    "simple_dropdown": list(DRAFT_ACTION_CHOICES)}
        elif param_name == "duration":
            # Griptape's Options converter reads ``simple_dropdown`` as the
            # accepted value set. Use the 2.5 superset while storing the raw
            # value so duration=16..30 survives serialized hydration and a
            # connected duration value that arrives before its paired model.
            # Runtime delivery narrows the UI immediately; duration-first
            # hydration narrows when its serialized model value arrives.
            duration_parameter = self.get_parameter_by_name("duration")
            if duration_parameter is not None:
                duration_parameter.ui_options = {
                    **duration_parameter.ui_options,
                    "simple_dropdown": list(
                        DURATION_STORAGE_CHOICES
                    ),
                }

        authority = getattr(self, "_hmb_explicit_list_authority", None)
        if authority is None:
            authority = set()
            self._hmb_explicit_list_authority = authority
        parent_container_name = ""
        with suppress(Exception):
            parameter = self.get_parameter_by_name(param_name)
            parent_container_name = str(
                getattr(parameter, "parent_container_name", "") or ""
            )
        if (not initial_setup and parent_container_name in _MANUAL_REFERENCE_FIELDS
                and value != self.get_parameter_value(param_name)):
            self._assert_render_setting_editable(parent_container_name)
        for list_name in (
            "reference_images",
            VIDEO_REFERENCES_PARAMETER,
            "reference_audio",
        ):
            if param_name == list_name or parent_container_name == list_name:
                authority.add(list_name)

        if param_name in {
            "reference_images",
            VIDEO_REFERENCES_PARAMETER,
            "reference_audio",
        } and isinstance(value, (list, tuple)) and not bool(
            getattr(self, "_hmb_list_parent_syncing", False)
        ) and not self._has_incoming_parameter_connection(param_name):
            container = self.get_parameter_by_name(param_name)
            if isinstance(container, ParameterList):
                # ParameterList's public value is its ordered child sequence;
                # assigning the container directly otherwise stores a hidden
                # top-level cache that its getter intentionally ignores.
                values = list(value)
                # Native saved workflows restore exact dynamic child names
                # before replaying the parent aggregate and child values.
                # Reuse those children during equal-length hydration so a
                # later saved child write/connection still addresses the same
                # parameter. Explicit edits and count changes retain the
                # existing rebuild behavior.
                saved_children = (
                    list(container.get_child_parameters()) if initial_setup else []
                )
                reuse_saved_children = bool(initial_setup) and len(saved_children) == len(values)
                if not reuse_saved_children:
                    container.clear_list()
                parent_setter = super().set_parameter_value
                self._hmb_list_parent_syncing = True
                try:
                    for index, item in enumerate(values):
                        child = (
                            saved_children[index]
                            if reuse_saved_children
                            else container.append_child_parameter()
                        )
                        parent_setter(
                            child.name,
                            item,
                            initial_setup=initial_setup,
                            emit_change=emit_change,
                            skip_before_value_set=skip_before_value_set,
                        )
                    if not values:
                        parent_setter(
                            param_name,
                            [],
                            initial_setup=initial_setup,
                            emit_change=emit_change,
                            skip_before_value_set=skip_before_value_set,
                        )
                finally:
                    self._hmb_list_parent_syncing = False
                if not initial_setup:
                    self._manual_reference_reselected(value)
                return
        parent = super().set_parameter_value
        if param_name == "model_id" and not initial_setup:
            self._hmb_model_switch_previous_id = previous_model_id
        child_list_sync = parent_container_name in {
            "reference_images",
            VIDEO_REFERENCES_PARAMETER,
            "reference_audio",
        }
        previous_list_sync = bool(
            getattr(self, "_hmb_list_parent_syncing", False)
        )
        if child_list_sync:
            # BaseNode recomputes a ParameterList's aggregate value by calling
            # this override again after one child is set. Mark that recursive
            # parent write as an aggregate echo so it cannot clear and recreate
            # the very child whose stable identity Griptape just hydrated.
            self._hmb_list_parent_syncing = True
        try:
            parent(
                param_name,
                value,
                initial_setup=initial_setup,
                emit_change=emit_change,
                skip_before_value_set=skip_before_value_set,
            )
        finally:
            if child_list_sync:
                self._hmb_list_parent_syncing = previous_list_sync
            if param_name == "model_id" and not initial_setup:
                with suppress(AttributeError):
                    del self._hmb_model_switch_previous_id
        if param_name == "draft_action" and self.get_parameter_by_name("mode") is not None:
            stored = self.get_parameter_value("draft_action")
            mode = next((label for label, action in STOCK_MODE_ACTIONS.items() if action == stored), None)
            if mode is not None and self.get_parameter_value("mode") != mode:
                super().set_parameter_value("mode", mode, initial_setup=initial_setup, emit_change=emit_change)
        if (param_name == "draft_action" and not initial_setup
                and value == DRAFT_ACTION_PREVIEW
                and self.get_parameter_value("draft_action") == DRAFT_ACTION_PREVIEW
                and not self._hmb_draft_controls_syncing
                and not getattr(self, "_hmb_retired_model_migration_pending", False)):
            self._hmb_retired_model_replacement = True
        if not initial_setup and not previous_list_sync and (child_list_sync or param_name in _MANUAL_REFERENCE_FIELDS):
            self._manual_reference_reselected(value)
        if param_name == "resolution" and initial_setup:
            self._hmb_resolution_initial_setup_seen = True
        if param_name == TASK_PARAMETER and initial_setup:
            self._hmb_task_initial_setup_seen = True
        if param_name == "input_mode" and initial_setup:
            self._hmb_saved_legacy_input_mode = value
            self._hmb_input_mode_initial_setup_seen = True
        if param_name == "output_format" and initial_setup:
            self._hmb_output_format_initial_setup_seen = True
        if param_name == "return_last_frame" and initial_setup:
            self._hmb_return_last_frame_initial_setup_seen = True
        if (param_name in {ONLY_PROJECT_PARAMETER, _my_box_node.CHECKPOINT_PARAMETER}
                and getattr(self, "_hmb_my_box_parameters_ready", False)):
            # Hydration suppresses after_value_set; selection itself remains
            # pure and does not contact/create a personal server workspace.
            self._update_parameter_visibility(preserve_saved_auto=initial_setup)
            if param_name == _my_box_node.CHECKPOINT_PARAMETER and _my_box_node.is_selected(self):
                self._hmb_my_box_controller().schedule_local_restore()
        if param_name == "output_format" and not initial_setup:
            self._sync_output_filename(str(value))
        if param_name in {"output_file", "last_frame_file"}:
            # Serialized legacy defaults can arrive before or after the hidden
            # Shot quartet. Re-evaluate both managed names after either value
            # is hydrated; a user-authored path never matches the managed-name
            # patterns and is therefore left byte-for-byte intact.
            self._sync_shot_output_filenames()
        if param_name in {"output_format", "return_last_frame"} and (
            not initial_setup
            or bool(getattr(self, "_hmb_model_initial_setup_seen", False))
        ):
            self._synchronize_model_output_contract()
        if param_name == "duration" and not initial_setup:
            duration_parameter = self.get_parameter_by_name("duration")
            raw_model = str(
                self.get_parameter_value("model_id") or MODEL_NAME_SEEDANCE_2_5
            ).strip()
            current_model_id = MODEL_ID_ALIASES.get(raw_model, raw_model)
            current_task = str(
                self.get_parameter_value(TASK_PARAMETER)
                or TASK_REFERENCE_TO_VIDEO
            )
            current_choices = self._duration_control_choices(current_model_id, current_task)
            if duration_parameter is not None and current_choices is not None:
                duration_parameter.ui_options = {
                    **duration_parameter.ui_options,
                    "simple_dropdown": list(current_choices),
                }
        if (
            param_name == "model_id"
            and initial_setup
            and self.get_parameter_by_name("resolution") is not None
        ):
            # ``initial_setup`` deliberately bypasses the ordinary after-value
            # callback, so synchronize the dependent controls explicitly.
            self._hmb_model_initial_setup_seen = True
            inherited_constructor_default = not bool(
                getattr(self, "_hmb_resolution_initial_setup_seen", False)
            )
            if inherited_constructor_default:
                self._hmb_model_switch_previous_id = previous_model_id
            try:
                self._synchronize_model_resolution(preserve_saved_auto=True)
            finally:
                if inherited_constructor_default:
                    with suppress(AttributeError):
                        del self._hmb_model_switch_previous_id
        elif param_name == TASK_PARAMETER and initial_setup:
            if bool(getattr(self, "_hmb_model_initial_setup_seen", False)):
                self._synchronize_model_resolution(preserve_saved_auto=True)
        elif param_name in {"output_format", "return_last_frame"} and initial_setup:
            if bool(getattr(self, "_hmb_model_initial_setup_seen", False)):
                self._synchronize_model_output_contract()
        elif param_name == "duration" and initial_setup:
            if bool(getattr(self, "_hmb_model_initial_setup_seen", False)):
                # Saved project, task, and execution mode can arrive after
                # the raw duration. Only the final sync may narrow Auto.
                self._synchronize_model_resolution(preserve_saved_auto=True)
        if initial_setup and param_name in {
            SHOT_CHANNEL_UUID_PARAMETER,
            SHOT_UUID_PARAMETER,
            SHOT_NUMBER_PARAMETER,
            SHOT_NAME_PARAMETER,
            SEEDANCE_RECOVERY_PARAMETER,
        }:
            self._schedule_post_hydration_shot_reconcile()
        if initial_setup and (param_name == ONLY_REFERENCE_DIGESTS_PARAMETER
                              or param_name.startswith("reference_images_")):
            self._schedule_saved_loader_previews()

    def _schedule_post_hydration_shot_reconcile(self) -> bool:
        """Supersede constructor work after one authoritative Shot value loads."""

        scheduler = getattr(
            _shot_routing,
            "schedule_post_hydration_reconcile",
            None,
        )
        return bool(callable(scheduler) and scheduler(self))

    def before_value_set(self, parameter: Parameter, value: Any) -> Any:
        """Reject browser-supplied catalogs and canonicalize widget Shot requests."""

        if (parameter.name == SHOT_SELECTOR_PARAMETER and not self._hmb_shot_syncing
                and not self._hmb_autoclaim_in_progress):
            selected = self._hmb_shot_selector_map.get(str(value or "")) or {}
            self._assert_shot_reassignment_editable(selected.get("shot_uuid", ""))
        if parameter.name == SEEDANCE_ONLY_SHOT_PARAMETER:
            if isinstance(value, dict) and value.get("schema") == SEEDANCE_ONLY_SHOT_ACTION_SCHEMA:
                action, revision = value.get("action"), value.get("revision")
                request_id, instance = value.get("request_id"), value.get("instance")
                if (action in ("prepare", "catalog", "select") and type(revision) is int
                        and 0 < revision <= 9007199254740991
                        and isinstance(request_id, str) and re.fullmatch(r"[0-9a-f]{32}", request_id)
                        and isinstance(instance, str) and re.fullmatch(r"[0-9a-f]{32}", instance)):
                    command = {"schema": SEEDANCE_ONLY_SHOT_ACTION_SCHEMA, "action": action,
                               "revision": revision, "request_id": request_id, "instance": instance}
                    if action == "catalog":
                        project = value.get("project_id", "")
                        command.update(project_id=project if isinstance(project, str) and len(project) <= 128 else "",
                                       refresh=value.get("refresh") is True)
                    if action == "select":
                        command["name"] = _only_shot_output_name(value.get("name"))
                    return command
            return self.get_parameter_value(SEEDANCE_ONLY_SHOT_PARAMETER)
        if parameter.name == SEEDANCE_PREFLIGHT_PARAMETER:
            current = self.get_parameter_value(SEEDANCE_PREFLIGHT_PARAMETER)
            if not isinstance(value, dict) or value.get("schema") != SEEDANCE_PREFLIGHT_SCHEMA or value.get("version") != 1:
                return current
            action = value.get("action")
            request_id = value.get("request_id")
            if action not in {"inspect", "cancel"} or not isinstance(request_id, str) or re.fullmatch(r"[0-9a-f]{32}", request_id) is None:
                return current
            command = {"schema": SEEDANCE_PREFLIGHT_SCHEMA, "version": 1,
                "action": action, "request_id": request_id}
            if "client_session" in value or "sequence" in value:
                session, sequence = value.get("client_session"), value.get("sequence")
                if not isinstance(session, str) or re.fullmatch(r"[0-9a-f]{32}", session) is None or type(sequence) is not int or not 0 < sequence <= 9007199254740991:
                    return current
                command.update(client_session=session, sequence=sequence)
            return command
        normalized = value
        if parameter.name == SEEDANCE_RECOVERY_PARAMETER:
            normalized = _seedance_recovery_value(value)
        elif parameter.name == BROKER_SERVER_URL_PARAMETER:
            normalized = _broker_config.normalize_broker_base_url(value, allow_empty=True)
        elif parameter.name == "model_id":
            model_value = str(value or "").strip()
            if model_value in RETIRED_SEEDANCE_MODEL_VALUES:
                # Keep the old model only as a recovery boundary.
                self._hmb_retired_model_value = model_value
                self._hmb_retired_model_migration_pending = True
                self._hmb_retired_model_replacement = False
                normalized = MODEL_NAME_SEEDANCE_2_5
        elif parameter.name == SEEDANCE_REFRESH_COMMAND_PARAMETER:
            normalized = _seedance_refresh_command_value(value)
            self._hmb_pending_generation_command_id = ""
            self._hmb_pending_generation_command_action = ""
            self._hmb_pending_gallery_origin = ""
            action_id = normalized["action_id"]
            processed_ids = getattr(
                self,
                "_hmb_processed_generation_command_ids",
                set(),
            )
            preview = _seedance_generation_preview_value(
                self._hmb_generation_preview_state
            )
            authoritative_id = self._authoritative_existing_generation_id()
            if (normalized["action"] == "open_gallery" and action_id and action_id not in processed_ids
                    and self._runtime_node_is_live(require_registered=True)):
                self._hmb_pending_generation_command_id = action_id
                self._hmb_pending_generation_command_action = "open_gallery"
                self._hmb_pending_gallery_origin = self._selected_broker_server_url()
            elif (normalized["action"] == "finalize_draft" and action_id and action_id not in processed_ids
                    and self._draft_command_matches(normalized.get("expected_draft_job_id", ""))):
                self._hmb_pending_generation_command_id = action_id
                self._hmb_pending_generation_command_action = "finalize_draft"
            elif (normalized["action"] == "refresh_draft_final_status" and action_id and action_id not in processed_ids
                    and not _my_box_node.is_selected(self)
                    and normalized.get("expected_draft_job_id") == self._draft_source_record().get("draft_job_id")):
                self._hmb_pending_generation_command_id = action_id
                self._hmb_pending_generation_command_action = "refresh_draft_final_status"
            elif (normalized["action"] == "cancel_draft_final" and action_id and action_id not in processed_ids
                    and self._hmb_draft_finalize_pending
                    and self._active_draft_job_id() == normalized.get("expected_draft_job_id")):
                self._hmb_pending_generation_command_id = action_id
                self._hmb_pending_generation_command_action = "cancel_draft_final"
            elif (
                normalized["action"] == "refresh_existing"
                and action_id
                and action_id not in processed_ids
                and preview["action"] == "refresh_existing"
                and authoritative_id
                and preview["job_id"] == authoritative_id
                and not self._generation_run_active.is_set()
            ):
                try:
                    self._validate_task_id(authoritative_id)
                except _BrokerProtocolError:
                    pass
                else:
                    self._hmb_pending_generation_command_id = action_id
                    self._hmb_pending_generation_command_action = "refresh_existing"
        elif parameter.name == SEEDANCE_SHOT_WIDGET_PARAMETER:
            self._hmb_generation_action_only_update = False
            selection_request = value.get("selection_request") if isinstance(value, dict) else None
            current_mode = getattr(self, "_hmb_seedance_mode_widget_fields", None)
            if not self._hmb_shot_syncing and isinstance(value, dict) and "production_shot_code_request" in value:
                self._hmb_generation_action_only_update = True
                self._accept_production_shot_code(value["production_shot_code_request"], current_mode())
                canonical = _seedance_widget_value(
                    self._shot_identity(), self._hmb_available_seedance_shot_catalog(self._hmb_shot_catalog_snapshot),
                    self._generation_preview_for_widget(), getattr(self, "_hmb_remote_prompt_route", None), self._draft_ui_state())
                canonical.update(current_mode())
                canonical.update(self._shot_edit_widget_fields(self._shot_identity()))
                return canonical
            if (not self._hmb_shot_syncing and callable(current_mode)
                    and isinstance(value, dict)
                    and (selection_request is not None or "execution_mode" in value)):
                fields = current_mode()
                raw_shot = value.get("shot") if isinstance(value.get("shot"), dict) else {}
                requested_uuid = self._shot_uuid(raw_shot.get("shot_uuid"))
                valid_request = (
                    isinstance(selection_request, dict)
                    and selection_request.get("schema") == SEEDANCE_MODE_SELECTION_SCHEMA
                    and selection_request.get("version") == 1
                    and type(selection_request.get("expected_revision")) is int
                    and selection_request["expected_revision"] == fields["execution_mode_revision"]
                    and selection_request.get("expected_instance") == fields["execution_mode_instance"]
                    and selection_request.get("mode") == ("shot" if requested_uuid else "only")
                )
                if valid_request and requested_uuid:
                    available = self._hmb_available_seedance_shot_catalog(self._hmb_shot_catalog_snapshot) or {}
                    valid_request = (self._shot_uuid(raw_shot.get("channel_uuid")) == available.get("channel_uuid")
                                     and any(row.get("shot_uuid") == requested_uuid for row in available.get("shots", [])))
                if not valid_request and value.get("request") != {"action": "refresh_existing"}:
                    # Progress/property echoes are not user mode selections.
                    # Return the canonical state without advancing mode intent.
                    self._hmb_generation_action_only_update = True
                    canonical = _seedance_widget_value(
                        self._shot_identity(), self._hmb_available_seedance_shot_catalog(self._hmb_shot_catalog_snapshot),
                        self._generation_preview_for_widget(), getattr(self, "_hmb_remote_prompt_route", None), self._draft_ui_state())
                    canonical.update(fields)
                    canonical.update(self._shot_edit_widget_fields(self._shot_identity()))
                    return canonical
            request = value.get("request") if isinstance(value, dict) else None
            action_only = bool(
                isinstance(request, dict)
                and set(request) == {"action"}
                and request.get("action") == "refresh_existing"
            )
            if action_only:
                self._hmb_generation_action_only_update = True
                preview = _seedance_generation_preview_value(
                    self._hmb_generation_preview_state
                )
                authoritative_id = self._authoritative_existing_generation_id()
                self._hmb_pending_generation_action = bool(
                    preview["action"] == "refresh_existing"
                    and authoritative_id
                    and preview["job_id"] == authoritative_id
                )
                identity = self._shot_identity()
                requested_shot = {
                    "channel_uuid": identity["channel_uuid"],
                    "shot_uuid": identity["shot_uuid"],
                }
                current_widget = self.get_parameter_value(
                    SEEDANCE_SHOT_WIDGET_PARAMETER
                )
                stored_catalog = (
                    current_widget.get("shot_catalog")
                    if isinstance(current_widget, dict)
                    else None
                )
                normalized_stored_catalog = _seedance_widget_catalog(stored_catalog)
                stored_has_current_shot = bool(
                    normalized_stored_catalog
                    and any(
                        item.get("shot_uuid") == identity["shot_uuid"]
                        for item in normalized_stored_catalog["shots"]
                    )
                )
                authoritative_catalog = (
                    normalized_stored_catalog
                    if stored_has_current_shot
                    else self._hmb_available_seedance_shot_catalog(
                        self._hmb_shot_catalog_snapshot
                    )
                )
            else:
                requested_shot = value.get("shot") if isinstance(value, dict) else None
                if not self._hmb_shot_syncing and not self._hmb_autoclaim_in_progress:
                    selected = requested_shot if isinstance(requested_shot, dict) else {}
                    self._assert_shot_reassignment_editable(self._shot_uuid(selected.get("shot_uuid")))
                authoritative_catalog = self._hmb_available_seedance_shot_catalog(
                    self._hmb_shot_catalog_snapshot
                )
            normalized = _seedance_widget_value(
                requested_shot,
                authoritative_catalog,
                self._generation_preview_for_widget(),
                getattr(self, "_hmb_remote_prompt_route", None),
                self._draft_ui_state(),
            )
            if callable(current_mode):
                normalized.update(current_mode())
            normalized.update(self._shot_edit_widget_fields(self._shot_identity()))
            if isinstance(selection_request, dict) and not action_only:
                normalized["selection_request"] = dict(selection_request)
        parent = getattr(super(), "before_value_set", None)
        if callable(parent):
            parent_value = parent(parameter, normalized)
            if parent_value is not None:
                normalized = parent_value
        return normalized

    @hmb_binding_mutation
    def after_value_set(self, parameter: Parameter, value: Any) -> None:
        """Mirror Standard Seedance media visibility for the selected mode."""
        controller = getattr(self, "_hmb_my_box_controller_instance", None)
        if controller is not None and parameter.name in {ONLY_PROJECT_PARAMETER, BROKER_SERVER_URL_PARAMETER}:
            controller.invalidate()
        if parameter.name == _my_box_node.CHECKPOINT_PARAMETER:
            if _my_box_node.is_selected(self):
                self._hmb_my_box_controller().schedule_local_restore()
            return None
        if parameter.name == SEEDANCE_ONLY_SHOT_PARAMETER:
            if isinstance(value, dict) and value.get("schema") == SEEDANCE_ONLY_SHOT_ACTION_SCHEMA:
                self._sync_only_shot_picker(self._hmb_seedance_mode_widget_fields(), emit_change=False)
                self._handle_only_shot_widget_action(value)
            return None
        if parameter.name == SEEDANCE_PREFLIGHT_PARAMETER:
            if not getattr(self, "_hmb_preflight_publishing", False):
                self._hmb_handle_preflight_command(value)
            return None
        authored_draft = self.get_parameter_value("draft_action")
        if (parameter.name == "resolution" and value == "480p" and authored_draft == DRAFT_ACTION_OFF
                and not self._hmb_draft_controls_syncing):
            if _my_box_node.is_selected(self):
                cp = self._hmb_my_box_controller().checkpoint()
                saved = cp.get("render_input_sha256") if _my_box_node._preview_task_id(cp) else ""
            else:
                saved = self._draft_source_record().get("render_input_sha256")
            if saved and self._matches_render_digest(saved, draft_action=DRAFT_ACTION_PREVIEW):
                # The old resolution's Off-only dropdown is still installed
                # inside this callback. Restore with the saved-action converter;
                # the native resolution update below republishes the new menu.
                self.set_parameter_value("draft_action", DRAFT_ACTION_PREVIEW, initial_setup=True, emit_change=False)
                self.publish_update_to_parameter("draft_action", DRAFT_ACTION_PREVIEW)
        expected_resolution = "480p" if authored_draft == DRAFT_ACTION_PREVIEW else "1080p"
        if (parameter.name == "resolution" and str(value) != expected_resolution
                and not self._hmb_draft_controls_syncing
                and authored_draft in {DRAFT_ACTION_PREVIEW, DRAFT_ACTION_FINAL}):
            model = str(self.get_parameter_value("model_id") or "")
            if MODEL_ID_ALIASES.get(model, model) == SEEDANCE_2_5_MODEL_ID:
                self.set_parameter_value("draft_action", DRAFT_ACTION_OFF, emit_change=False)
                self.publish_update_to_parameter("draft_action", DRAFT_ACTION_OFF)
        if parameter.name == "draft_action" and not self._hmb_draft_controls_syncing:
            model = str(self.get_parameter_value("model_id") or "")
            if (MODEL_ID_ALIASES.get(model, model) == SEEDANCE_2_5_MODEL_ID and self._draft_mode_supported()
                    and value in {DRAFT_ACTION_PREVIEW, DRAFT_ACTION_FINAL}):
                self._hmb_draft_controls_syncing = True
                try:
                    resolution = "480p" if value == DRAFT_ACTION_PREVIEW else "1080p"
                    self.set_parameter_value("resolution", resolution, emit_change=False)
                    self.publish_update_to_parameter("resolution", resolution)
                finally:
                    self._hmb_draft_controls_syncing = False
        if parameter.name in {
            "model_id",
            TASK_PARAMETER,
            "input_mode",
            "output_format",
            "return_last_frame",
            "local_video_upload_service",
            "draft_action",
            "resolution",
            "draft_job_id",
            DRAFT_SOURCE_PARAMETER,
            DRAFT_SOURCES_PARAMETER,
            ONLY_PROJECT_PARAMETER,
            SHOT_CHANNEL_UUID_PARAMETER,
            SHOT_UUID_PARAMETER,
            SHOT_NUMBER_PARAMETER,
            SHOT_NAME_PARAMETER,
        }:
            self._update_parameter_visibility()
        if (
            not self._hmb_shot_syncing
            and not self._hmb_generation_action_only_update
            and parameter.name == SEEDANCE_SHOT_WIDGET_PARAMETER
        ):
            if not self._hmb_autoclaim_in_progress:
                self._hmb_suspended_shot_identity = None
                self._set_hidden_control_value(
                    SHOT_AUTOCLAIM_ENABLED_PARAMETER,
                    False,
                )
            requested = (
                value.get("shot", {}).get("shot_uuid")
                if isinstance(value, dict) and isinstance(value.get("shot"), dict)
                else ""
            )
            commit_mode = getattr(self, "_hmb_commit_seedance_mode", None)
            if not self._hmb_autoclaim_in_progress and callable(commit_mode):
                commit_mode(self._shot_uuid(requested))
            self._apply_seedance_shot_selection(
                requested,
                fallback_to_available=bool(requested),
            )
            self._reconcile_shared_shot_routing()
            self._update_parameter_visibility()
        elif not self._hmb_shot_syncing and parameter.name == SHOT_SELECTOR_PARAMETER:
            if not self._hmb_autoclaim_in_progress:
                self._hmb_suspended_shot_identity = None
                self._set_hidden_control_value(
                    SHOT_AUTOCLAIM_ENABLED_PARAMETER,
                    False,
                )
            selected = self._hmb_shot_selector_map.get(str(value or ""))
            commit_mode = getattr(self, "_hmb_commit_seedance_mode", None)
            if not self._hmb_autoclaim_in_progress and callable(commit_mode):
                commit_mode(selected.get("shot_uuid", "") if isinstance(selected, dict) else "")
            self._apply_seedance_shot_selection(
                selected.get("shot_uuid") if isinstance(selected, dict) else "",
                fallback_to_available=isinstance(selected, dict),
            )
            self._reconcile_shared_shot_routing()
            self._update_parameter_visibility()
        elif not self._hmb_shot_syncing and parameter.name in {
            SHOT_CHANNEL_UUID_PARAMETER,
            SHOT_UUID_PARAMETER,
            SHOT_NUMBER_PARAMETER,
            SHOT_NAME_PARAMETER,
        }:
            self._reconcile_shared_shot_routing()
        result = super().after_value_set(parameter, value)
        if parameter.name == BROKER_SERVER_URL_PARAMETER:
            self._broker_bridge_instance = None
            for name, reset_value in (
                ("broker_connection_status", "Not checked"),
                ("broker_account", "—"),
            ):
                if self.get_parameter_by_name(name) is not None:
                    self.set_parameter_value(name, reset_value, emit_change=False)
                    publisher = getattr(self, "publish_update_to_parameter", None)
                    if callable(publisher):
                        publisher(name, reset_value)
        if parameter.name == SEEDANCE_REFRESH_COMMAND_PARAMETER:
            action_id = str(
                getattr(self, "_hmb_pending_generation_command_id", "") or ""
            ).strip()
            self._hmb_pending_generation_command_id = ""
            command_action = str(getattr(self, "_hmb_pending_generation_command_action", ""))
            gallery_origin = str(getattr(self, "_hmb_pending_gallery_origin", ""))
            self._hmb_pending_generation_command_action = ""
            self._hmb_pending_gallery_origin = ""
            if action_id:
                processed_ids = getattr(
                    self,
                    "_hmb_processed_generation_command_ids",
                    None,
                )
                if not isinstance(processed_ids, set):
                    processed_ids = set()
                    self._hmb_processed_generation_command_ids = processed_ids
                processed_ids.add(action_id)
                if len(processed_ids) > 256:
                    retained = set(tuple(processed_ids)[-127:])
                    retained.add(action_id)
                    self._hmb_processed_generation_command_ids = retained
                if command_action == "open_gallery":
                    self._schedule_open_review_gallery(gallery_origin)
                elif command_action == "refresh_draft_final_status":
                    source = self._draft_source_record()
                    if (isinstance(value, dict) and value.get("action_id") == action_id and source
                            and source["draft_job_id"] == value.get("expected_draft_job_id")):
                        self._sync_seedance_shot_widget(emit_change=True)
                        wake = getattr(self, "_hmb_draft_final_status_wake", None)
                        if wake and wake[0] == source["draft_job_id"] and not wake[1].is_closed():
                            wake[1].call_soon_threadsafe(wake[2].set)
                elif command_action == "finalize_draft":
                    expected = value.get("expected_draft_job_id") if isinstance(value, dict) else ""
                    if isinstance(value, dict) and value.get("action_id") == action_id:
                        self._on_finalize_draft_clicked(None, None, action_id=action_id, expected_draft_job_id=expected,
                                                       final_resolution=value.get("final_resolution", "1080p"))
                elif command_action == "cancel_draft_final":
                    expected = value.get("expected_draft_job_id") if isinstance(value, dict) else ""
                    self._cancel_draft_final(str(expected or ""))
                else:
                    self._schedule_existing_generation_refresh()
        elif parameter.name == SEEDANCE_SHOT_WIDGET_PARAMETER:
            action_requested = self._hmb_pending_generation_action
            self._hmb_pending_generation_action = False
            self._hmb_generation_action_only_update = False
            if action_requested:
                self._schedule_existing_generation_refresh()
        header_changed = parameter.name in {"draft_action", "resolution", "draft_job_id", DRAFT_SOURCE_PARAMETER,
            DRAFT_SOURCES_PARAMETER, "model_id", SHOT_SELECTOR_PARAMETER, SEEDANCE_SHOT_WIDGET_PARAMETER,
            SHOT_UUID_PARAMETER, SHOT_CHANNEL_UUID_PARAMETER, BROKER_SERVER_URL_PARAMETER, ONLY_PROJECT_PARAMETER}
        render_input_changed = parameter.name in _RENDER_AUTHORING_FIELDS | {SHOT_ASSET_INPUT_PARAMETER, SHOT_PICKER_INPUT_PARAMETER,
            SHOT_SOUND_INPUT_PARAMETER, SHOT_FINISH_LOOK_INPUT_PARAMETER, "resume_generation_id"}
        if not self._hmb_shot_syncing and (header_changed or render_input_changed and self._has_saved_render_authoring()):
            # A header selection must publish its final authoritative mode once
            # routing and native parameter visibility have settled. The generic
            # setter echo may still contain the incoming request's old revision.
            with suppress(Exception):
                self._sync_seedance_shot_widget(emit_change=True)
        return result

    def _restore_seedance_shot_route(self) -> None:
        """Re-arm routing only after serialized prompt/Shot state is hydrated."""

        # Workflows saved before Task existed serialize only input_mode. Migrate
        # that legacy field once unless an authored Task was replayed explicitly.
        if (
            not bool(getattr(self, "_hmb_task_initial_setup_seen", False))
            and bool(getattr(self, "_hmb_input_mode_initial_setup_seen", False))
        ):
            legacy_task = INPUT_MODE_TASKS.get(
                str(getattr(self, "_hmb_saved_legacy_input_mode", "") or self.get_parameter_value("input_mode") or "")
            )
            if legacy_task:
                with suppress(Exception):
                    self.set_parameter_value(TASK_PARAMETER, legacy_task)

        # Complete model-dependent dropdown narrowing after every serialized
        # field has replayed. This makes model-first and duration-first loading
        # equivalent and repairs invalid cross-model values deterministically.
        with suppress(Exception):
            self._synchronize_model_resolution()
        with suppress(Exception):
            _shot_routing.schedule_post_hydration_reconcile(self)
        with suppress(Exception):
            self._reconcile_shared_shot_routing()
        with suppress(Exception):
            self._sync_seedance_shot_widget()
        with suppress(Exception):
            self._update_parameter_visibility()

    def after_deserialize(self, *args: Any, **kwargs: Any) -> Any:
        parent = getattr(super(), "after_deserialize", None)
        result = parent(*args, **kwargs) if callable(parent) else None
        self._restore_seedance_shot_route()
        self._restore_generation_recovery_preview()
        return result

    def after_load(self, *args: Any, **kwargs: Any) -> Any:
        parent = getattr(super(), "after_load", None)
        result = parent(*args, **kwargs) if callable(parent) else None
        self._restore_seedance_shot_route()
        self._restore_generation_recovery_preview()
        return result

    def on_loaded(self, *args: Any, **kwargs: Any) -> Any:
        parent = getattr(super(), "on_loaded", None)
        result = parent(*args, **kwargs) if callable(parent) else None
        self._restore_seedance_shot_route()
        self._restore_generation_recovery_preview()
        return result

    def _on_shared_broker_address_changed(self, value: str) -> None:
        if self.get_parameter_by_name(BROKER_SERVER_URL_PARAMETER) is None:
            return
        if self.get_parameter_value(BROKER_SERVER_URL_PARAMETER) == value:
            return
        super().set_parameter_value(BROKER_SERVER_URL_PARAMETER, value,
            emit_change=True, skip_before_value_set=True)

    def _selected_broker_server_url(self) -> str:
        # A claimed background web execution is a frozen operation, not a
        # new submission from the live desktop node.
        web_params = getattr(self, "_web_params", None)
        if isinstance(web_params, dict) and web_params.get("_hmb_broker_server_url"):
            return _broker_validated_server_url(web_params["_hmb_broker_server_url"])
        return _broker_validated_server_url()

    def _broker_server_for_task(
        self, task_id: str, *, checkpoint: dict[str, Any] | None = None,
    ) -> str:
        recovery = checkpoint if checkpoint is not None else self._generation_recovery_state()
        if task_id and recovery.get("task_id") == task_id:
            saved_origin = str(recovery.get("broker_server_url") or "")
            if not saved_origin:
                raise _BrokerProtocolError(
                    "The saved Broker task has no trustworthy server origin. No request was sent."
                )
            return _broker_validated_server_url(saved_origin)
        return self._selected_broker_server_url()

    def _create_broker_bridge(
        self, *, server_url: str | None = None,
    ) -> _HMBAIBrokerBridge:
        return _HMBAIBrokerBridge(server_url=server_url)

    def _get_broker_bridge(
        self, *, server_url: str | None = None,
    ) -> _HMBAIBrokerBridge:
        selected_origin = _broker_validated_server_url(server_url) if server_url is not None else self._selected_broker_server_url()
        current = self._broker_bridge_instance
        if current is None or getattr(current, "server_url", selected_origin) != selected_origin:
            self._broker_bridge_instance = self._create_broker_bridge(server_url=selected_origin)
        return self._broker_bridge_instance

    @staticmethod
    def _broker_connection_label(state: str) -> str:
        return {
            "connected": "Connected",
            "login_required": "Login required",
            "approval_pending": "Approval pending",
            "approval_rejected": "Approval rejected",
            "approval_blocked": "Approval blocked",
            "unavailable": "Unavailable",
            "error": "Connection error",
        }.get(str(state or "").strip().lower(), "Not checked")

    @staticmethod
    def _broker_error_snapshot(exc: Exception) -> _BrokerAccountSnapshot:
        if isinstance(exc, _BrokerAuthenticationError):
            state = "login_required"
        elif isinstance(exc, _BrokerUnavailableError):
            state = "unavailable"
        else:
            state = "error"
        return _BrokerAccountSnapshot(
            state=state,
            connected=False,
            account="",
        )

    def _runtime_node_is_live(self, *, require_registered: bool = False) -> bool:
        """Verify that this exact runtime object still owns its node name."""

        if getattr(self, "_hmb_node_deleted", False):
            return False
        node_name = str(getattr(self, "name", "") or "").strip()
        if not node_name:
            return not require_registered
        try:
            registered = GriptapeNodes.NodeManager().get_node_by_name(node_name)
        except Exception:
            # Constructor-time synchronous configuration is valid before the
            # retained-mode graph owns the node. Background callbacks must
            # never use that exception as permission to publish.
            return not require_registered
        return registered is self

    def _apply_broker_snapshot(
        self,
        snapshot: _BrokerAccountSnapshot,
        *,
        require_registered: bool = False,
    ) -> None:
        if not self._runtime_node_is_live(require_registered=require_registered):
            with self._broker_action_lock:
                self._broker_action_running = False
            return
        values = {
            "broker_connection_status": self._broker_connection_label(snapshot.state),
            "broker_account": snapshot.account if snapshot.connected and snapshot.account else "—",
        }
        try:
            for name, value in values.items():
                if not self._runtime_node_is_live(
                    require_registered=require_registered
                ):
                    return
                self.set_parameter_value(name, value, emit_change=False)
                publisher = getattr(self, "publish_update_to_parameter", None)
                if callable(publisher):
                    publisher(name, value)
        finally:
            with self._broker_action_lock:
                self._broker_action_running = False
            try:
                self._broker_connect_button.state = "normal"
            except Exception:
                pass
            emitter = getattr(self, "emit_parameter_changes", None)
            if callable(emitter) and self._runtime_node_is_live(
                require_registered=require_registered
            ):
                try:
                    emitter()
                except Exception:
                    pass

    def _schedule_broker_snapshot(self, snapshot: _BrokerAccountSnapshot) -> None:
        if not self._runtime_node_is_live(require_registered=True):
            with self._broker_action_lock:
                self._broker_action_running = False
            return
        def apply_if_live() -> None:
            self._apply_broker_snapshot(snapshot, require_registered=True)

        try:
            event_loop = getattr(GriptapeNodes.EventManager(), "event_loop", None)
            if event_loop is not None and event_loop.is_running():
                event_loop.call_soon_threadsafe(apply_if_live)
                return
        except Exception:
            pass
        apply_if_live()

    def _on_broker_connect_clicked(self, _button: Any, _details: Any) -> None:
        if not self._runtime_node_is_live(require_registered=True):
            return
        if self._generation_run_active.is_set() or self._generation_refresh_running or self._hmb_draft_finalize_pending:
            return
        with self._broker_action_lock:
            if self._broker_action_running:
                return
            self._broker_action_running = True
        try:
            self._broker_connect_button.state = "loading"
        except Exception:
            pass

        def _worker() -> None:
            try:
                snapshot = self._get_broker_bridge().account_snapshot(connect=True)
            except Exception as exc:
                logger.warning(
                    "%s FN AI Broker connection check failed safely: %s",
                    self.name,
                    type(exc).__name__,
                )
                snapshot = self._broker_error_snapshot(exc)
            self._schedule_broker_snapshot(snapshot)

        try:
            threading.Thread(
                target=_worker,
                name=f"{self.name}-broker-connect",
                daemon=True,
            ).start()
        except Exception:
            self._apply_broker_snapshot(
                self._broker_error_snapshot(_BrokerUnavailableError("unavailable")),
                require_registered=True,
            )

    async def _ensure_broker_connected(
        self, *, server_url: str | None = None,
    ) -> _HMBAIBrokerBridge:
        bridge = self._get_broker_bridge(server_url=server_url)
        try:
            snapshot = await asyncio.to_thread(
                bridge.account_snapshot,
                connect=True,
            )
        except Exception as exc:
            snapshot = self._broker_error_snapshot(exc)
            self._apply_broker_snapshot(snapshot)
            if isinstance(exc, _BrokerError):
                raise
            raise _BrokerUnavailableError(
                "FN AI Broker connection could not be established."
            ) from exc
        self._apply_broker_snapshot(snapshot)
        if not snapshot.connected:
            raise _BrokerAuthenticationError(
                "FN AI Broker connection or approval is required."
            )
        return bridge

    @staticmethod
    def _default_output_filename(
        output_format: str,
        shot_number: int = 0,
    ) -> str:
        suffix = (
            f"_shot_{shot_number:02d}"
            if 1 <= int(shot_number or 0) <= SHOT_ROUTING_MAX_SHOTS
            else ""
        )
        return f"volcengine_seedance_video{suffix}.{output_format}"

    @staticmethod
    def _default_last_frame_filename(shot_number: int = 0) -> str:
        suffix = (
            f"_shot_{shot_number:02d}"
            if 1 <= int(shot_number or 0) <= SHOT_ROUTING_MAX_SHOTS
            else ""
        )
        return f"seedance_2_5_last_frame{suffix}.png"

    def _bound_output_shot_number(self) -> int:
        identity = self._shot_identity()
        return (
            int(identity["shot_number"])
            if identity.get("channel_uuid") and identity.get("shot_uuid")
            else 0
        )

    @staticmethod
    def _replace_managed_filename(current_text: str, filename: str) -> str:
        current_path = Path(current_text)
        updated = current_path.with_name(filename)
        return filename if current_text == current_path.name else str(updated)

    def _sync_output_filename(self, output_format: str) -> None:
        requested = str(output_format or "").strip().lower()
        if requested not in OUTPUT_FORMAT_CHOICES:
            return
        current_value = self.get_parameter_value("output_file")
        if current_value in (None, ""):
            return
        current_text = str(current_value)
        current_path = Path(current_text)
        if _AUTO_VIDEO_OUTPUT_NAME_PATTERN.fullmatch(current_path.name) is None:
            return
        updated_value = self._replace_managed_filename(
            current_text,
            self._default_output_filename(
                requested,
                self._bound_output_shot_number(),
            ),
        )
        if current_text == updated_value:
            return
        super().set_parameter_value("output_file", updated_value)
        with suppress(Exception):
            self.publish_update_to_parameter("output_file", updated_value)

    def _sync_last_frame_filename(self) -> None:
        current_value = self.get_parameter_value("last_frame_file")
        if current_value in (None, ""):
            return
        current_text = str(current_value)
        current_path = Path(current_text)
        if _AUTO_LAST_FRAME_NAME_PATTERN.fullmatch(current_path.name) is None:
            return
        updated_value = self._replace_managed_filename(
            current_text,
            self._default_last_frame_filename(
                self._bound_output_shot_number(),
            ),
        )
        if current_text == updated_value:
            return
        super().set_parameter_value("last_frame_file", updated_value)
        with suppress(Exception):
            self.publish_update_to_parameter("last_frame_file", updated_value)

    def _sync_shot_output_filenames(
        self,
        output_format: str | None = None,
    ) -> None:
        requested = str(
            output_format
            or self.get_parameter_value("output_format")
            or DEFAULT_OUTPUT_FORMAT
        ).strip().lower()
        self._sync_output_filename(requested)
        self._sync_last_frame_filename()

    def _synchronize_model_output_contract(
        self,
        model_id: str | None = None,
    ) -> None:
        if bool(getattr(self, "_hmb_output_contract_syncing", False)):
            return
        raw_model = str(
            self.get_parameter_value("model_id") or MODEL_NAME_SEEDANCE_2_5
        ).strip()
        active_model = model_id or MODEL_ID_ALIASES.get(raw_model, raw_model)
        self._hmb_output_contract_syncing = True
        try:
            output_format = str(
                self.get_parameter_value("output_format") or DEFAULT_OUTPUT_FORMAT
            ).strip().lower()
            if output_format not in OUTPUT_FORMAT_CHOICES:
                output_format = DEFAULT_OUTPUT_FORMAT
            if active_model != SEEDANCE_2_5_MODEL_ID:
                output_format = DEFAULT_OUTPUT_FORMAT
                if self.get_parameter_value("output_format") != output_format:
                    super().set_parameter_value("output_format", output_format)
                if bool(self.get_parameter_value("return_last_frame")):
                    super().set_parameter_value("return_last_frame", False)
            self._sync_shot_output_filenames(output_format)
        finally:
            self._hmb_output_contract_syncing = False

    def _update_parameter_visibility(self, *, preserve_saved_auto: bool = False) -> None:
        if getattr(self, "_hmb_parameter_visibility_syncing", False):
            self._hmb_parameter_visibility_pending = True
            return
        self._hmb_parameter_visibility_syncing = True
        try:
            # SDK Options traits can restore their storage-union choices when
            # a dependent task/resolution value is normalized. Reapply the
            # visible choices after those callbacks, without recursive updates.
            for _ in range(3):
                self._hmb_parameter_visibility_pending = False
                self._update_parameter_visibility_impl(preserve_saved_auto=preserve_saved_auto)
                if not self._hmb_parameter_visibility_pending:
                    break
        finally:
            self._hmb_parameter_visibility_syncing = False

    def _update_parameter_visibility_impl(self, *, preserve_saved_auto: bool = False) -> None:
        model_id = self._synchronize_model_resolution(preserve_saved_auto=preserve_saved_auto)
        task = str(
            self.get_parameter_value(TASK_PARAMETER) or TASK_REFERENCE_TO_VIDEO
        )
        shot_enabled = False
        with suppress(Exception):
            subscription = self._hmb_shot_channel_subscription()
            shot_enabled = bool(
                isinstance(subscription, dict) and subscription.get("enabled")
            )
        # Shot routing fixes the effective reference operation.
        task_visible = bool(not shot_enabled and model_id == SEEDANCE_2_5_MODEL_ID)
        selector_contracts = (
            (TASK_PARAMETER, task_visible, "Task"),
            ("input_mode", False, "Input Mode"),
        )
        for name, visible, label in selector_contracts:
            parameter = self.get_parameter_by_name(name)
            if parameter is None:
                continue
            parameter.ui_options = {
                **parameter.ui_options,
                "display_name": label if visible else "",
                "hide": not visible,
                "hide_property": not visible,
                "hide_label": not visible,
                "hide_handles": True,
            }

        # Manual rows belong exclusively to Only mode. Shot mode hides them and
        # resolves immutable media snapshots at execution without clearing the
        # authored children, so Only -> Shot -> Only is lossless.
        self.hide_parameter_by_name(
            [
                "first_frame",
                "last_frame",
                "reference_images",
                VIDEO_REFERENCES_PARAMETER,
                "reference_audio",
                "reference_video_1",
                "reference_video_2",
                "reference_video_3",
            ]
        )
        if not shot_enabled and task == TASK_FIRST_LAST_FRAME:
            self.show_parameter_by_name(["first_frame", "last_frame"])
        manual_references_visible = bool(
            not shot_enabled
            and task
            in {
                TASK_REFERENCE_TO_VIDEO,
                TASK_VIDEO_EDITING,
                TASK_VIDEO_EXTENSION,
            }
        )
        reference_labels = {
            "reference_images": "Reference Images",
            VIDEO_REFERENCES_PARAMETER: "Reference Videos",
            "reference_audio": "Reference Audio",
        }
        for name, label in reference_labels.items():
            parameter = self.get_parameter_by_name(name)
            if parameter is None:
                continue
            parameter.hide = not manual_references_visible
            parameter.ui_options = {
                **parameter.ui_options,
                "display_name": label if manual_references_visible else "",
                "hide": not manual_references_visible,
                "hide_property": True,
                "hide_label": not manual_references_visible,
                "hide_handles": not manual_references_visible,
            }
            if manual_references_visible:
                self.show_parameter_by_name(name)

        raw_model = str(
            self.get_parameter_value("model_id") or MODEL_NAME_SEEDANCE_2_5
        ).strip()
        model_id = MODEL_ID_ALIASES.get(raw_model, raw_model)
        seedance_25_active = model_id == SEEDANCE_2_5_MODEL_ID
        draft_state = self._draft_ui_state()
        draft_parameter = self.get_parameter_by_name("draft_action")
        if draft_parameter is not None:
            draft_parameter.ui_options = {**draft_parameter.ui_options, "simple_dropdown": list(DRAFT_ACTION_CHOICES)}
        self.hide_parameter_by_name("draft_action")
        (self.show_parameter_by_name if seedance_25_active else self.hide_parameter_by_name)("mode")
        if draft_state["visible"] and draft_state["job_id"]:
            self.show_parameter_by_name("draft_job_id")
        else:
            self.hide_parameter_by_name("draft_job_id")
        managed = self._uses_managed_seedance()
        managed_final = managed and self.get_parameter_value("mode") == "Final"
        (self.show_parameter_by_name if managed_final else self.hide_parameter_by_name)(
            [_managed_seedance.DRAFT_INPUT, _managed_seedance.FINAL_RESOLUTION])
        (self.show_parameter_by_name if managed else self.hide_parameter_by_name)(_managed_seedance.DRAFT_OUTPUT)
        (self.hide_parameter_by_name if managed else self.show_parameter_by_name)(
            ["execution_expires_after", "poll_interval_seconds", "generation_timeout_seconds"])
        draft_output_fixed = (
            seedance_25_active
            and not managed
            and self._draft_mode_supported()
            and (
                draft_state["action"] in {DRAFT_ACTION_PREVIEW, DRAFT_ACTION_FINAL}
                or self._hmb_draft_finalize_pending
                or isinstance(self._hmb_draft_final_context, dict)
            )
        )
        manual_output_controls = seedance_25_active and not draft_output_fixed
        self._refresh_only_project_choices()
        only_parameters = [ONLY_PROJECT_PARAMETER, SEEDANCE_ONLY_SHOT_PARAMETER]
        if self._draft_only_mode():
            self.show_parameter_by_name(only_parameters)
        else:
            self.hide_parameter_by_name(only_parameters)
        for name in (_my_box_node.TITLE_PARAMETER,):
            if self.get_parameter_by_name(name) is not None:
                (self.show_parameter_by_name if _my_box_node.is_selected(self) else self.hide_parameter_by_name)(name)
        legacy_source = self.get_parameter_by_name(_my_box_node.SOURCE_PARAMETER)
        if legacy_source is not None and (not legacy_source.hide or not legacy_source.hide_property):
            legacy_source.update_ui_options({"hide": True, "hide_property": True})
        if manual_output_controls:
            self.show_parameter_by_name(["output_format", "return_last_frame"])
        else:
            self.hide_parameter_by_name(["output_format", "return_last_frame"])
        self.hide_parameter_by_name("priority")
        if manual_output_controls and bool(
            self.get_parameter_value("return_last_frame")
        ):
            self.show_parameter_by_name(["last_frame_url", "last_frame_file"])
        else:
            self.hide_parameter_by_name(["last_frame_url", "last_frame_file"])
        video_service_visible = seedance_25_active
        update_video_service = self.show_parameter_by_name if video_service_visible else self.hide_parameter_by_name
        update_video_service("local_video_upload_service")
        self.hide_parameter_by_name(["tos_region", "tos_endpoint"])
        tos_parameters = ["tos_url_validity_seconds"]
        if video_service_visible and self.get_parameter_value("local_video_upload_service") == LOCAL_VIDEO_UPLOAD_TOS:
            self.show_parameter_by_name(tos_parameters)
        else:
            self.hide_parameter_by_name(tos_parameters)
        self.hide_parameter_by_name("auto_publish_local_videos")

    def _refresh_only_project_choices(self) -> None:
        parameter = self.get_parameter_by_name(ONLY_PROJECT_PARAMETER)
        if parameter is not None:
            choices = list(ONLY_PROJECT_CHOICES)
            if parameter.ui_options.get("simple_dropdown") != choices:
                parameter.ui_options = {**parameter.ui_options, "simple_dropdown": choices}

    def _duration_control_choices(self, model_id: str, task: str) -> tuple[int, ...] | None:
        if model_id == SEEDANCE_2_5_MODEL_ID:
            if task == TASK_VIDEO_EDITING:
                return (-1,)
            route = self._hmb_seedance_execution_mode()
            has_destination = route == "shot"
            if route == "only":
                with suppress(ValueError):
                    has_destination = _my_box_node.is_selected(self) or bool(self._selected_only_project())
            if (task == TASK_VIDEO_EXTENSION
                    or (has_destination and self.get_parameter_value("draft_action") in (None, DRAFT_ACTION_OFF, DRAFT_ACTION_PREVIEW))):
                return DURATION_STORAGE_CHOICES
        return MODEL_DURATION_CHOICES.get(model_id)

    def _synchronize_model_resolution(self, *, preserve_saved_auto: bool = False) -> str:
        """Apply the selected Volcengine model's generation contract."""
        raw_model = self.get_parameter_value("model_id") or MODEL_NAME_SEEDANCE_2_5
        raw_model_text = str(raw_model).strip()
        model_id = MODEL_ID_ALIASES.get(raw_model_text, raw_model_text)
        migrated_retired_model = bool(
            self._hmb_retired_model_migration_pending
            or raw_model_text in RETIRED_SEEDANCE_MODEL_VALUES
        )
        if (
            raw_model_text in RETIRED_SEEDANCE_MODEL_VALUES
            and not self._hmb_model_migration_active
        ):
            self._hmb_model_migration_active = True
            self._hmb_retired_model_value = raw_model_text
            try:
                self.set_parameter_value("model_id", MODEL_NAME_SEEDANCE_2_5)
            finally:
                self._hmb_model_migration_active = False
        supported = MODEL_RESOLUTIONS.get(model_id)
        if supported is None:
            return model_id

        parameter = self.get_parameter_by_name("resolution")
        if parameter is not None:
            choices = list(supported)
            if parameter.ui_options.get("simple_dropdown") != choices:
                parameter.ui_options = {
                    **parameter.ui_options,
                    "simple_dropdown": choices,
                }

        current = str(self.get_parameter_value("resolution") or "")
        previous_model_id = str(
            getattr(self, "_hmb_model_switch_previous_id", "") or ""
        )
        inherited_previous_default = bool(
            previous_model_id
            and previous_model_id != model_id
            and current == MODEL_DEFAULT_RESOLUTIONS.get(previous_model_id)
        )
        if current not in supported or inherited_previous_default:
            self.set_parameter_value(
                "resolution", MODEL_DEFAULT_RESOLUTIONS[model_id]
            )

        task_parameter = self.get_parameter_by_name(TASK_PARAMETER)
        task_choices = MODEL_TASK_CHOICES[model_id]
        if task_parameter is not None:
            visible_task_choices = list(task_choices)
            if task_parameter.ui_options.get("simple_dropdown") != visible_task_choices:
                task_parameter.ui_options = {
                    **task_parameter.ui_options,
                    "simple_dropdown": visible_task_choices,
                }
        current_task = str(
            self.get_parameter_value(TASK_PARAMETER) or TASK_REFERENCE_TO_VIDEO
        )
        if current_task not in TASK_STORAGE_CHOICES:
            current_task = TASK_REFERENCE_TO_VIDEO
        if current_task not in task_choices:
            current_task = TASK_REFERENCE_TO_VIDEO
            self._hmb_task_syncing = True
            try:
                self.set_parameter_value(TASK_PARAMETER, current_task)
            finally:
                self._hmb_task_syncing = False

        derived_input_mode = TASK_INPUT_MODES[current_task]
        if self.get_parameter_value("input_mode") != derived_input_mode:
            self._hmb_input_mode_syncing = True
            try:
                self.set_parameter_value("input_mode", derived_input_mode)
            finally:
                self._hmb_input_mode_syncing = False

        duration_choices = self._duration_control_choices(model_id, current_task)
        duration_parameter = self.get_parameter_by_name("duration")
        if duration_parameter is not None:
            visible_duration_choices = list(duration_choices)
            if (
                duration_parameter.ui_options.get("simple_dropdown")
                != visible_duration_choices
            ):
                duration_parameter.ui_options = {
                    **duration_parameter.ui_options,
                    "simple_dropdown": visible_duration_choices,
                }
            current_duration = self.get_parameter_value("duration")
            if (not (preserve_saved_auto and current_duration == -1) and (
                not isinstance(current_duration, int)
                or isinstance(current_duration, bool)
                or current_duration not in duration_choices
            )):
                self.set_parameter_value(
                    "duration",
                    -1 if current_task == TASK_VIDEO_EDITING else 5,
                )

        # Editing, Only-mode First/Last Frame and Extension require adaptive
        # ratio. Shot executes Reference to Video, so its authored frame/extend
        # ratio remains independent until the node returns to Only mode.
        ratio_choices = (
            ("adaptive",)
            if model_id == SEEDANCE_2_5_MODEL_ID
            and (
                current_task == TASK_VIDEO_EDITING
                or (
                    current_task in {TASK_FIRST_LAST_FRAME, TASK_VIDEO_EXTENSION}
                    and not self._hmb_shot_channel_subscription().get("enabled")
                )
            )
            else RATIOS
        )
        ratio_parameter = self.get_parameter_by_name("ratio")
        if ratio_parameter is not None:
            visible_ratio_choices = list(ratio_choices)
            if (
                ratio_parameter.ui_options.get("simple_dropdown")
                != visible_ratio_choices
            ):
                ratio_parameter.ui_options = {
                    **ratio_parameter.ui_options,
                    "simple_dropdown": visible_ratio_choices,
                }
            if self.get_parameter_value("ratio") not in ratio_choices:
                self.set_parameter_value("ratio", "adaptive")
        if migrated_retired_model:
            if self.get_parameter_value("draft_action") not in (None, DRAFT_ACTION_OFF):
                self.set_parameter_value("draft_action", DRAFT_ACTION_OFF)
            self._hmb_retired_model_migration_pending = False
        self._synchronize_model_output_contract(model_id)
        return model_id

    @staticmethod
    def _as_list(value: Any) -> list[Any]:
        if value is None or value == "":
            return []
        if isinstance(value, list):
            return list(value)
        if isinstance(value, tuple):
            return list(value)
        return [value]

    @staticmethod
    def _has_reference_value(value: Any) -> bool:
        if value is None:
            return False
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, (list, tuple, dict)):
            return bool(value)
        return True

    def _has_incoming_parameter_connection(self, name: str) -> bool:
        """Return True for an incoming edge on *name* or one of its list rows."""

        try:
            registered = GriptapeNodes.NodeManager().get_node_by_name(
                str(self.name)
            )
        except (KeyError, ValueError):
            return False
        except Exception:
            registered = self
        if registered is not self:
            return False
        try:
            from griptape_nodes.retained_mode.retained_mode import RetainedMode  # type: ignore

            result = RetainedMode.get_connections_for_node(str(self.name))
        except Exception:
            result = None
        incoming = getattr(result, "incoming_connections", None)
        if isinstance(incoming, (list, tuple)):
            return any(
                self._connection_targets_parameter_or_list_child(
                    str(name),
                    str(getattr(item, "target_parameter_name", "") or ""),
                )
                for item in incoming
            )
        if result is not None:
            return False

        # Compatibility fallback for older hosts and isolated regression stubs
        # that expose only the parameter-scoped retained-mode query. Query the
        # parent plus every surviving dynamic row; older APIs do not expand a
        # ParameterList parent query to its children.
        query_names = [str(name)]
        container = None
        with suppress(Exception):
            container = self.get_parameter_by_name(str(name))
        if isinstance(container, ParameterList):
            with suppress(Exception):
                query_names.extend(
                    str(child.name)
                    for child in container.get_child_parameters()
                    if str(getattr(child, "name", "") or "")
                )
        for query_name in dict.fromkeys(query_names):
            try:
                result = RetainedMode.get_connections_for_parameter(
                    query_name,
                    str(self.name),
                )
            except Exception:
                continue
            incoming = getattr(result, "incoming_connections", None)
            if isinstance(incoming, (list, tuple)) and any(
                self._connection_targets_parameter_or_list_child(
                    str(name),
                    str(getattr(item, "target_parameter_name", "") or ""),
                )
                for item in incoming
            ):
                return True
        return False

    def _connection_targets_parameter_or_list_child(
        self,
        parent_name: str,
        target_name: str,
    ) -> bool:
        """Match a retained edge to a parameter or a stable ParameterList row."""

        parent = str(parent_name or "")
        target = str(target_name or "")
        if not parent or not target:
            return False
        if target == parent:
            return True
        parameter = None
        with suppress(Exception):
            parameter = self.get_parameter_by_name(target)
        if str(getattr(parameter, "parent_container_name", "") or "") == parent:
            return True
        container = None
        with suppress(Exception):
            container = self.get_parameter_by_name(parent)
        return bool(
            isinstance(container, ParameterList)
            and target.startswith(f"{parent}_ParameterListUniqueParamID_")
        )

    def _discard_dangling_owned_list_connections_before_delete(self) -> int:
        """Remove only invalid edges whose HMB list row no longer exists.

        Griptape validates both endpoint parameters before deleting an edge. A
        historic parent-list hydration could replace a connected dynamic row,
        leaving the retained connection object alive after that row disappeared.
        Such an edge makes the host abort deletion/reset before it can release
        this generator's Shot. During the node's deletion hook it is safe to
        discard only those already-invalid, HMB-owned list-row edges directly;
        valid user connections continue through the normal host lifecycle.
        """

        try:
            connections = GriptapeNodes.FlowManager().get_connections()
            incoming_index = getattr(connections, "incoming_index", {})
            connection_map = getattr(connections, "connections", {})
            by_parameter = incoming_index.get(str(self.name), {})
        except Exception:
            return 0
        if not isinstance(by_parameter, dict) or not isinstance(connection_map, dict):
            return 0

        owned_lists = (
            "reference_images",
            VIDEO_REFERENCES_PARAMETER,
            "reference_audio",
        )
        connection_ids = {
            connection_id
            for values in tuple(by_parameter.values())
            if isinstance(values, (list, tuple, set))
            for connection_id in tuple(values)
        }
        removed = 0
        failed: list[str] = []
        remover = getattr(connections, "remove_connection_by_object", None)
        for connection_id in connection_ids:
            connection = connection_map.get(connection_id)
            if connection is None:
                continue
            target_node = getattr(connection, "target_node", None)
            if target_node is not self:
                continue
            target_parameter = getattr(connection, "target_parameter", None)
            target_name = str(getattr(target_parameter, "name", "") or "")
            if not target_name or self.get_parameter_by_name(target_name) is not None:
                continue
            if not any(
                self._connection_targets_parameter_or_list_child(
                    parent_name,
                    target_name,
                )
                for parent_name in owned_lists
            ):
                continue
            if not callable(remover) or remover(connection) is not True:
                failed.append(target_name)
                continue
            removed += 1
        if failed:
            raise ValueError(
                "Unable to release dangling HMB list connection(s): "
                + ", ".join(sorted(set(failed)))
            )
        if removed:
            logger.warning(
                "Removed %d dangling HMB list connection(s) before deleting %s.",
                removed,
                self.name,
            )
        return removed

    def _get_list_input(self, name: str, *, include_empty: bool = False) -> list[Any]:
        """Read the current list value, then an older serialized top-level value."""
        slots = self._as_list(self.get_parameter_value(name))
        current = [value for value in slots if self._has_reference_value(value)]
        if (current or self._has_incoming_parameter_connection(name)
                or name in getattr(self, "_hmb_explicit_list_authority", set())):
            return slots if include_empty else current
        # Griptape's ParameterList getter (still used by reference_audio) reads
        # child elements and intentionally ignores a former top-level serialized
        # value. Retain that value only for a legacy workflow that has not since
        # authored, connected, or explicitly cleared the current list.
        slots = self._as_list(self.parameter_values.get(name))
        return slots if include_empty else [value for value in slots if self._has_reference_value(value)]

    def _list_input_is_authoritative(self, name: str) -> bool:
        return bool(
            self._has_incoming_parameter_connection(name)
            or name in getattr(self, "_hmb_explicit_list_authority", set())
        )

    def _exact_incoming_source(
        self,
        target_parameter_name: str,
        expected_source_parameter_name: str,
        *,
        required: bool = True,
    ) -> Any:
        try:
            from griptape_nodes.retained_mode.retained_mode import RetainedMode  # type: ignore

            result = RetainedMode.get_connections_for_parameter(
                target_parameter_name,
                str(self.name),
            )
        except Exception as exc:
            raise RuntimeError(
                f"Seedance could not inspect {target_parameter_name} Shot routing."
            ) from exc
        incoming = getattr(result, "incoming_connections", None)
        if not isinstance(incoming, (list, tuple)):
            raise RuntimeError(
                f"Seedance {target_parameter_name} Shot routing result is malformed."
            )
        matches = [
            item for item in incoming
            if str(getattr(item, "target_parameter_name", "") or "")
            == target_parameter_name
        ]
        if not matches and not required:
            return None
        if len(matches) != 1:
            raise RuntimeError(
                f"Seedance {target_parameter_name} requires exactly one upstream Shot source."
            )
        connection = matches[0]
        if str(getattr(connection, "source_parameter_name", "") or "") != expected_source_parameter_name:
            raise RuntimeError(
                f"Seedance {target_parameter_name} is connected to the wrong source port."
            )
        source_node_name = str(getattr(connection, "source_node_name", "") or "").strip()
        if not source_node_name:
            raise RuntimeError(
                f"Seedance {target_parameter_name} source identity is missing."
            )
        source_node = GriptapeNodes.NodeManager().get_node_by_name(source_node_name)
        if source_node is None:
            raise RuntimeError(
                f"Seedance {target_parameter_name} source node is unavailable."
            )
        return source_node

    def _manual_agent_prompt_source(self) -> Any | None:
        """Return a manually connected HMBAgent output, otherwise no authority.

        Ordinary text/property inputs and other prompt-producing nodes remain
        valid Seedance inputs.  An object that exposes the HMB Agent snapshot
        API opts into strict exact-Shot parity and must use its public
        ``output`` port.
        """

        try:
            from griptape_nodes.retained_mode.retained_mode import RetainedMode  # type: ignore

            result = RetainedMode.get_connections_for_parameter(
                "prompt",
                str(self.name),
            )
        except Exception as exc:
            raise RuntimeError("Seedance could not inspect its prompt connection.") from exc
        incoming = getattr(result, "incoming_connections", None)
        if not isinstance(incoming, (list, tuple)):
            raise RuntimeError("Seedance prompt connection result is malformed.")
        matches = [
            item
            for item in incoming
            if str(getattr(item, "target_parameter_name", "") or "") == "prompt"
        ]
        if not matches:
            return None
        if len(matches) != 1:
            raise RuntimeError("Seedance prompt connection is ambiguous.")
        connection = matches[0]
        source_name = str(getattr(connection, "source_node_name", "") or "").strip()
        if not source_name:
            raise RuntimeError("Seedance prompt source identity is missing.")
        source_node = GriptapeNodes.NodeManager().get_node_by_name(source_name)
        if source_node is None:
            raise RuntimeError("Seedance prompt source node is unavailable.")
        subscription_getter = getattr(
            source_node,
            "_hmb_shot_channel_subscription",
            None,
        )
        try:
            source_subscription = (
                subscription_getter() if callable(subscription_getter) else None
            )
        except Exception:
            source_subscription = None
        if (
            not isinstance(source_subscription, dict)
            or source_subscription.get("participant_kind") != "agent"
        ):
            return None
        if str(getattr(connection, "source_parameter_name", "") or "") != "output":
            raise RuntimeError("Seedance HMBAgent prompt must use the Agent output port.")
        return source_node

    @classmethod
    def _validate_direct_media_snapshot(
        cls,
        value: Any,
        *,
        source_kind: str,
        expected_channel_uuid: str,
    ) -> dict[str, Any]:
        """Validate one atomic ImageAsset or VideoPicker source publication."""

        if source_kind == "image_asset":
            schema = "hmb-shot-routing-snapshot"
            records_key = "ordered_assets"
            shot_fields = {
                "shot_uuid", "number", "name", "revision", "selected_source_uids",
            }
        elif source_kind == "video_picker":
            schema = "hmb-picker-shot-routing-snapshot"
            records_key = "ordered_videos"
            shot_fields = {
                "shot_uuid", "number", "name", "revision", "selected_source_uids",
                "picker_payload",
            }
        else:
            raise RuntimeError("Seedance direct Shot source kind is invalid.")
        required = {
            "schema", "version", "publisher_instance_uuid", "channel_uuid",
            "generation", "metadata_sha256", "media_sha256", "shots",
            records_key, "media_by_source_uid",
        }
        if not isinstance(value, dict) or (set(value) != required and not (
                source_kind == "image_asset" and set(value) == required | {"project_id"})):
            raise RuntimeError(
                f"Seedance {source_kind} Shot snapshot has unknown or missing fields."
            )
        channel = cls._shot_uuid(value.get("channel_uuid"))
        expected_channel = cls._shot_uuid(expected_channel_uuid)
        publisher = str(value.get("publisher_instance_uuid") or "").strip()
        generation = value.get("generation")
        if (
            value.get("schema") != schema
            or value.get("version") != 1
            or not publisher
            or len(publisher) > 128
            or not channel
            or channel != expected_channel
            or not isinstance(generation, int)
            or isinstance(generation, bool)
            or not 0 <= generation <= 10**12
        ):
            raise RuntimeError(f"Seedance {source_kind} Shot snapshot identity is invalid.")

        raw_shots = value.get("shots")
        if not isinstance(raw_shots, list) or not 1 <= len(raw_shots) <= SHOT_ROUTING_MAX_SHOTS:
            raise RuntimeError(f"Seedance {source_kind} Shot list is invalid.")
        shots: list[dict[str, Any]] = []
        shot_ids: set[str] = set()
        shot_numbers: set[int] = set()
        for raw in raw_shots:
            if not isinstance(raw, dict) or set(raw) != shot_fields:
                raise RuntimeError(f"Seedance {source_kind} Shot record is malformed.")
            shot_uuid = cls._shot_uuid(raw.get("shot_uuid"))
            number = raw.get("number")
            name = str(raw.get("name") or "").strip()
            revision = raw.get("revision")
            selected = raw.get("selected_source_uids")
            if (
                not shot_uuid
                or shot_uuid in shot_ids
                or not isinstance(number, int)
                or isinstance(number, bool)
                or not 1 <= number <= SHOT_ROUTING_MAX_SHOTS
                or number in shot_numbers
                or not name
                or len(name) > 128
                or not isinstance(revision, int)
                or isinstance(revision, bool)
                or not 0 <= revision <= 10**12
                or not isinstance(selected, list)
            ):
                raise RuntimeError(f"Seedance {source_kind} Shot identity is invalid.")
            selected_uids = [str(item or "").strip() for item in selected]
            if (
                any(not item or len(item) > 1024 for item in selected_uids)
                or len(set(selected_uids)) != len(selected_uids)
            ):
                raise RuntimeError(f"Seedance {source_kind} Shot addresses are invalid.")
            normalized = {
                "shot_uuid": shot_uuid,
                "number": number,
                "name": name,
                "revision": revision,
                "selected_source_uids": selected_uids,
            }
            if source_kind == "video_picker":
                if not isinstance(raw.get("picker_payload"), dict):
                    raise RuntimeError("Seedance VideoPicker payload is invalid.")
                normalized["picker_payload"] = deepcopy(raw["picker_payload"])
            shots.append(normalized)
            shot_ids.add(shot_uuid)
            shot_numbers.add(number)

        raw_records = value.get(records_key)
        raw_media = value.get("media_by_source_uid")
        if not isinstance(raw_records, list) or not isinstance(raw_media, dict):
            raise RuntimeError(f"Seedance {source_kind} source arrays are invalid.")
        records: list[dict[str, Any]] = []
        ordered_uids: list[str] = []
        for raw in raw_records:
            if not isinstance(raw, dict) or set(raw) != {"source_uid", "metadata"}:
                raise RuntimeError(f"Seedance {source_kind} source record is malformed.")
            source_uid = str(raw.get("source_uid") or "").strip()
            metadata = raw.get("metadata")
            if (
                not source_uid
                or len(source_uid) > 1024
                or source_uid in ordered_uids
                or not isinstance(metadata, dict)
            ):
                raise RuntimeError(f"Seedance {source_kind} source address is invalid.")
            ordered_uids.append(source_uid)
            records.append({"source_uid": source_uid, "metadata": deepcopy(metadata)})
        if set(raw_media) != set(ordered_uids):
            raise RuntimeError(f"Seedance {source_kind} metadata/media addresses differ.")
        media: dict[str, str] = {}
        for source_uid in ordered_uids:
            media_value = raw_media.get(source_uid)
            if not isinstance(media_value, str) or not media_value:
                raise RuntimeError(f"Seedance {source_kind} media value is unavailable.")
            media[source_uid] = media_value
        known_uids = set(ordered_uids)
        if any(
            uid not in known_uids
            for shot in shots
            for uid in shot["selected_source_uids"]
        ):
            raise RuntimeError(f"Seedance {source_kind} Shot addresses unpublished media.")
        metadata_document = {
            "channel_uuid": channel,
            "generation": generation,
            "shots": shots,
            records_key: records,
        }
        project_fields = {}
        if source_kind == "image_asset" and "project_id" in value:
            project_id = value["project_id"]
            if not isinstance(project_id, str) or len(project_id) > 256:
                raise RuntimeError("Seedance ImageAsset project identity is invalid.")
            project_fields["project_id"] = project_id
            metadata_document.update(project_fields)
        descriptors = [
            {
                "source_uid": uid,
                "media_value_sha256": hashlib.sha256(media[uid].encode("utf-8")).hexdigest(),
            }
            for uid in ordered_uids
        ]
        if str(value.get("metadata_sha256") or "").strip().casefold() != cls._canonical_sha256(metadata_document):
            raise RuntimeError(f"Seedance {source_kind} metadata hash does not match.")
        if str(value.get("media_sha256") or "").strip().casefold() != cls._canonical_sha256({"media_descriptors": descriptors}):
            raise RuntimeError(f"Seedance {source_kind} media hash does not match.")
        return {
            "schema": schema,
            "version": 1,
            "publisher_instance_uuid": publisher,
            "channel_uuid": channel,
            "generation": generation,
            "metadata_sha256": str(value["metadata_sha256"]).strip().casefold(),
            "media_sha256": str(value["media_sha256"]).strip().casefold(),
            "shots": shots,
            records_key: records,
            "media_by_source_uid": media,
            **project_fields,
        }

    @staticmethod
    def _direct_source_subscription(source_node: Any, expected_kind: str) -> dict[str, Any]:
        getter = getattr(source_node, "_hmb_shot_channel_subscription", None)
        try:
            subscription = getter() if callable(getter) else None
        except Exception as exc:
            raise RuntimeError("Seedance direct Shot source identity is unavailable.") from exc
        if (
            not isinstance(subscription, dict)
            or subscription.get("participant_kind") != expected_kind
            or not subscription.get("enabled")
        ):
            raise RuntimeError(f"Seedance {expected_kind} source identity is invalid.")
        return subscription

    @staticmethod
    def _finish_look_source_subscription(
        source_node: Any, expected_subscription: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Resolve a manager's exact Shot without selecting its visible editor."""

        try:
            manager = getattr(source_node, "_hmb_shot_manager_enabled", None)
            manager_flag = manager() if callable(manager) else False
            if type(manager_flag) is not bool:
                raise ValueError("Finish Look manager state is unavailable")
            if manager_flag is False:
                return HMBSeedanceGeneration._direct_source_subscription(source_node, "finish_look")
            getter = getattr(source_node, "_hmb_finish_look_shot_subscriptions", None)
            if not callable(getter):
                getter = getattr(source_node, "_hmb_shot_manager_subscriptions", None)
            declared = getter() if callable(getter) else None
            if not isinstance(declared, (list, tuple)) or not 1 <= len(declared) <= 5:
                raise ValueError("Invalid Finish Look manager catalog")
            fields = ("channel_uuid", "shot_uuid", "shot_number", "shot_name")
            identities, numbers, channels = set(), set(), set()
            for row in declared:
                if (not isinstance(row, dict)
                        or row.get("schema") != "hmb-shot-channel-subscription"
                        or type(row.get("version")) is not int or row["version"] != 1
                        or row.get("participant_kind") != "finish_look" or row.get("enabled") is not True
                        or type(row.get("shot_number")) is not int or not 1 <= row["shot_number"] <= 5
                        or any(not isinstance(row.get(key), str) or not row[key].strip()
                               or row[key] != row[key].strip() for key in ("channel_uuid", "shot_uuid", "shot_name"))):
                    raise ValueError("Invalid Finish Look manager subscription")
                key = (row["channel_uuid"], row["shot_uuid"])
                if key in identities or row["shot_number"] in numbers:
                    raise ValueError("Ambiguous Finish Look manager subscription")
                identities.add(key)
                numbers.add(row["shot_number"])
                channels.add(row["channel_uuid"])
            exact = [row for row in declared
                     if all(row.get(key) == expected_subscription.get(key) for key in fields)]
            if len(channels) != 1 or len(exact) != 1:
                raise ValueError("Finish Look manager has no exact selected Shot")
            return dict(exact[0])
        except Exception as exc:
            raise RuntimeError("Seedance Finish Look source does not match the selected Shot identity.") from exc

    @staticmethod
    def _validate_finish_look_shot_snapshot(
        value: Any,
        *,
        expected_subscription: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Verify the sidecar, then compile only its canonical Character Beauty."""

        if isinstance(value, dict) and value.get("version") == 1:
            # The retired snapshot carried only a state hash, not the state.
            # Its prose can contain removed film instructions and must never be
            # reused, guessed from text, or stripped out of the user's prompt.
            raise RuntimeError(
                "Seedance Finish Look snapshot requires a Character Beauty refresh. "
                "Refresh or reopen the Finish Look node so it republishes its saved "
                "settings in the current format. Retired filter instructions were not applied."
            )

        required = {
            "schema",
            "version",
            "channel_uuid",
            "shot_uuid",
            "shot_number",
            "shot_name",
            "generation",
            "finish_look_sha256",
            "state_sha256",
            "finish_look_out",
            "finish_look_state",
        }
        if not isinstance(value, dict) or set(value) != required:
            raise RuntimeError("Seedance Finish Look snapshot shape is invalid.")
        if (
            value.get("schema") != FINISH_LOOK_SHOT_SNAPSHOT_SCHEMA
            or type(value.get("version")) is not int
            or value.get("version") != FINISH_LOOK_SHOT_SNAPSHOT_VERSION
        ):
            raise RuntimeError("Seedance Finish Look snapshot version is invalid.")
        if (
            str(value.get("channel_uuid") or "")
            != str(expected_subscription.get("channel_uuid") or "")
            or str(value.get("shot_uuid") or "")
            != str(expected_subscription.get("shot_uuid") or "")
            or value.get("shot_number") != expected_subscription.get("shot_number")
            or value.get("shot_name") != expected_subscription.get("shot_name")
        ):
            raise RuntimeError("Seedance Finish Look snapshot does not match the selected Shot.")
        generation = value.get("generation")
        instruction = value.get("finish_look_out")
        finish_sha256 = str(value.get("finish_look_sha256") or "").casefold()
        state_sha256 = str(value.get("state_sha256") or "").casefold()
        if (
            isinstance(generation, bool)
            or not isinstance(generation, int)
            or not 1 <= generation <= (1 << 53) - 1
            or not isinstance(instruction, str)
            or re.fullmatch(r"[0-9a-f]{64}", finish_sha256) is None
            or re.fullmatch(r"[0-9a-f]{64}", state_sha256) is None
            or not hmac.compare_digest(
                finish_sha256,
                hashlib.sha256(instruction.encode("utf-8")).hexdigest(),
            )
        ):
            raise RuntimeError("Seedance Finish Look snapshot integrity is invalid.")
        state = value.get("finish_look_state")
        try:
            encoded_state = json.dumps(
                state,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError, OverflowError) as exc:
            raise RuntimeError("Seedance Finish Look state integrity is invalid.") from exc
        if not hmac.compare_digest(state_sha256, hashlib.sha256(encoded_state).hexdigest()):
            raise RuntimeError("Seedance Finish Look state integrity is invalid.")
        if (
            not isinstance(state, dict)
            or set(state) != {"schema_version", "beauty"}
            or type(state.get("schema_version")) is not int
            or state["schema_version"] != 2
        ):
            raise RuntimeError(
                "Seedance Finish Look state requires a Character Beauty refresh. "
                "Republish the Finish Look node before rendering."
            )
        try:
            from HMBFinishLookLibrary import (
                compile_finish_look_prompt,
                validate_finish_look_state,
            )

            canonical_state = validate_finish_look_state(state)
            # Even correctly hashed saved prose is not execution authority.
            # Recompile with the active Beauty-only implementation so an older
            # full-frame film block cannot return after workflow hydration.
            instruction = compile_finish_look_prompt(canonical_state)
        except Exception as exc:
            raise RuntimeError("Seedance Finish Look Character Beauty state is invalid.") from exc
        return {
            **value,
            "finish_look_out": instruction,
            "finish_look_state": canonical_state,
            "finish_look_sha256": hashlib.sha256(instruction.encode("utf-8")).hexdigest(),
            "state_sha256": hashlib.sha256(
                json.dumps(
                    canonical_state,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                ).encode("utf-8")
            ).hexdigest(),
        }

    @staticmethod
    def _compose_finish_look_prompt(base_prompt: Any, finish_look: Any) -> str:
        """Append verified Character Beauty without rewriting Agent/user text."""

        base = str(base_prompt or "")
        finish = str(finish_look or "")
        if not finish:
            return base
        return (
            "HMB RESOLVED SHOT INSTRUCTION\n"
            f"{base}\n\n"
            "HMB FINISH LOOK — APPLY AFTER THE RESOLVED GLOBAL LOOK (VERBATIM)\n"
            f"{finish}\n\n"
            "HMB FINAL RENDER RULES\n"
            "Apply compatible Finish Look values after the resolved Global Look and before "
            "final rendering. Where a Finish Look value conflicts with an explicit creative "
            "direction from the current Prompt in the resolved shot instruction, follow that "
            "Prompt direction for the affected subject, property and interval. Finish Look "
            "may affect only Character Beauty. "
            "Apply Character Beauty exclusively to character-owned surfaces, including the "
            "face, body, hair, costume, and character materials; never apply it to the "
            "background, environment, sky, ground, set dressing, independent props, FX, or "
            "the camera image as a whole. It must not alter "
            "character identity, design, geometry, camera, framing, animation, timing, FX "
            "placement, environment content, or the Global Look's lighting direction and "
            "composition. Preserve the resolved character's facial structure, feature "
            "placement, proportions, silhouette, material boundaries, markings, and "
            "asymmetries through authored expressions, deformation, perspective, and "
            "occlusion. Apply the compatible brightness, saturation, glow, diffusion, "
            "and other Beauty values inside that scope while retaining those design "
            "features. Character-surface soft focus affects optical treatment only; "
            "continue the resolved subject and camera motion and source timing."
        )

    def _hmb_agent_generation_settings(self) -> dict[str, Any]:
        """Read this Shot's execution settings without changing graph or controls.

        Mirror model-control normalization and the Shot Reference-to-Video
        execution copy. Calling ``_get_parameters`` here would run setters and
        could recursively wake the upstream Agent; this optional context must
        remain a read-only observation of the downstream request.
        """

        subscription = self._hmb_shot_channel_subscription()
        if not subscription.get("enabled"):
            return {}
        raw_model = str(
            self.get_parameter_value("model_id") or MODEL_NAME_SEEDANCE_2_5
        ).strip()
        model_id = MODEL_ID_ALIASES.get(raw_model, raw_model)
        if model_id not in MODEL_RESOLUTIONS:
            return {}
        resolution = str(self.get_parameter_value("resolution") or "")
        previous_model = str(getattr(self, "_hmb_model_switch_previous_id", "") or "")
        if (
            resolution not in MODEL_RESOLUTIONS[model_id]
            or (
                previous_model
                and previous_model != model_id
                and resolution == MODEL_DEFAULT_RESOLUTIONS.get(previous_model)
            )
        ):
            resolution = MODEL_DEFAULT_RESOLUTIONS[model_id]
        authored_task = str(self.get_parameter_value(TASK_PARAMETER) or TASK_REFERENCE_TO_VIDEO)
        if authored_task not in MODEL_TASK_CHOICES[model_id]:
            authored_task = TASK_REFERENCE_TO_VIDEO
        duration_choices = (-1,) if authored_task == TASK_VIDEO_EDITING else DURATION_STORAGE_CHOICES
        duration = self.get_parameter_value("duration")
        if (
            not isinstance(duration, int)
            or isinstance(duration, bool)
            or duration not in duration_choices
        ):
            duration = -1 if authored_task == TASK_VIDEO_EDITING else 5
        if duration == -1 and raw_model in RETIRED_SEEDANCE_MODEL_VALUES:
            duration = 5
        ratio = str(self.get_parameter_value("ratio") or "adaptive")
        if ratio not in RATIOS or (
            model_id == SEEDANCE_2_5_MODEL_ID and authored_task == TASK_VIDEO_EDITING
        ):
            ratio = "adaptive"
        output_format = str(
            self.get_parameter_value("output_format") or DEFAULT_OUTPUT_FORMAT
        ).strip().lower()
        if output_format not in OUTPUT_FORMAT_CHOICES or model_id != SEEDANCE_2_5_MODEL_ID:
            output_format = DEFAULT_OUTPUT_FORMAT
        draft_action = self.get_parameter_value("draft_action") or DRAFT_ACTION_OFF
        if (draft_action not in DRAFT_ACTION_CHOICES
                or raw_model in RETIRED_SEEDANCE_MODEL_VALUES
                or getattr(self, "_hmb_retired_model_migration_pending", False)):
            draft_action = DRAFT_ACTION_OFF
        return {
            "model_id": model_id,
            "task": TASK_REFERENCE_TO_VIDEO,
            "duration_seconds": duration if duration > 0 else None,
            "duration_mode": "explicit" if duration > 0 else "provider_smart",
            "aspect_ratio": ratio,
            "resolution": resolution,
            "generate_audio": bool(self.get_parameter_value("generate_audio")),
            "output_format": output_format,
            "draft_action": draft_action,
            "return_last_frame": bool(self.get_parameter_value("return_last_frame"))
            if model_id == SEEDANCE_2_5_MODEL_ID else False,
        }

    def _hmb_accepts_prompt_audio_for(self, owner, *, channel_uuid, shot_uuid, model_id):
        """Match the physical Generator → Agent → Prompt chain without reopening a Shot document."""
        if not getattr(self, "_hmb_sound_port_registered", False) or model_id not in BROKER_SUPPORTED_MODEL_IDS:
            return False
        try:
            agent = self._manual_agent_prompt_source()
            return (agent is not None and self._hmb_preflight_kind(agent) == "HMBAgentLibrary"
                    and agent._hmb_reference_analysis_owner(channel_uuid=channel_uuid, shot_uuid=shot_uuid) is owner)
        except (AttributeError, KeyError, RuntimeError, ValueError):
            # An unbound sibling cannot inherit this Prompt's audio setting.
            return False

    def _resolve_exact_shot_generation_inputs(
        self,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        self._hmb_flow_media_reads = {}
        # A newly added or deserialized Seedance node may still have a blank
        # durable quartet. Reconcile the same-flow catalog before deciding
        # whether remote execution can proceed; a missing catalog fails closed.
        mode_getter = getattr(self, "_hmb_seedance_execution_mode", None)
        if not callable(mode_getter) or mode_getter() != "only":
            self._reconcile_shared_shot_routing(strict=True)
        if callable(mode_getter) and mode_getter() == "waiting":
            raise ValueError("The selected Shot is waiting for its original library binding. Restore that Shot, or explicitly select Only.")
        only_guard = getattr(self, "_assert_only_mode_inputs", None)
        if callable(only_guard):
            only_guard()
        if not self._draft_only_mode() or params.get("local_video_upload_service") != _managed_seedance.BYTEPLUS_USE_TOKEN:
            selection = self._capture_imageasset_project_selection()
            params = {**params, **selection["project"], "_hmb_imageasset_project_selection": selection}
        subscription = self._hmb_shot_channel_subscription()
        # Capture the actual resolved execution branch, not the pre-reconcile
        # selector or the ImageAsset/manual project's provenance schema.
        params["_hmb_generation_mode"] = "shot" if subscription["enabled"] else "only"
        if not subscription["enabled"]:
            resolved = dict(params)
            resolved["prompt"] = str(params.get("prompt") or "")
            resolved.pop("_hmb_shot_image_sources", None)
            # Only has no exact Shot finishing source. Discard a previous
            # bound-Shot transient sidecar without touching authored text.
            resolved["_hmb_finish_look_out"] = ""
            # Only keeps its manually authored Reference Audio list. It never
            # inherits a previously selected Shot's transient Sound contract.
            for key in ("_hmb_sound_snapshot", "_hmb_sound_tracks", "_hmb_sound_provenance", "_hmb_sound_reference_bindings"):
                resolved.pop(key, None)
            resolved.pop("_hmb_reference_analysis", None)
            resolved.pop("_hmb_analysis_media_bindings", None)
            resolved.pop("_hmb_analysis_video_references", None)
            task = str(params.get(TASK_PARAMETER) or "").strip()
            if not task:
                task = INPUT_MODE_TASKS.get(
                    str(params.get("input_mode") or ""),
                    TASK_REFERENCE_TO_VIDEO,
                )
            resolved[TASK_PARAMETER] = task
            resolved["input_mode"] = TASK_INPUT_MODES.get(
                task,
                str(params.get("input_mode") or INPUT_MODE_MULTIMODAL_REFERENCES),
            )
            if task == TASK_TEXT_ONLY:
                resolved["first_frame"] = None
                resolved["last_frame"] = None
                resolved["reference_images"] = []
                resolved["video_references"] = []
                resolved["video_reference_slots"] = []
                resolved["reference_audio"] = []
            elif task == TASK_FIRST_LAST_FRAME:
                resolved["reference_images"] = []
                resolved["video_references"] = []
                resolved["video_reference_slots"] = []
                resolved["reference_audio"] = []
            elif task in {
                TASK_REFERENCE_TO_VIDEO,
                TASK_VIDEO_EDITING,
                TASK_VIDEO_EXTENSION,
            }:
                resolved["first_frame"] = None
                resolved["last_frame"] = None
            sound_snapshot, sound_tracks, sound_provenance = self._resolve_exact_shot_sound(
                {"channel_uuid": "", "shot_uuid": "", "enabled": False}, params)
            reference_tracks = [row for row in sound_tracks if row.get("purpose") in {"reference", "both"}]
            if reference_tracks and task not in {TASK_REFERENCE_TO_VIDEO, TASK_VIDEO_EDITING, TASK_VIDEO_EXTENSION}:
                raise ValueError("The selected Only task does not support reference audio. Choose a reference task or use Sound mix-only for local finishing. No request was submitted.")
            if reference_tracks:
                from _hmb_sound import REFERENCE_EXTENSIONS
                if any(Path(row["path"]).suffix.casefold() not in REFERENCE_EXTENSIONS for row in reference_tracks):
                    raise ValueError("Seedance reference audio requires WAV or MP3. Choose mix-only for other local finishing formats. No request was submitted.")
                manual_audio_count = len(resolved.get("reference_audio") or [])
                resolved["reference_audio"] = [*list(resolved.get("reference_audio") or []), *(row["path"] for row in reference_tracks)]
                audio_limit = MODEL_REFERENCE_LIMITS.get(str(params.get("model_id") or ""), MODEL_REFERENCE_LIMITS[SEEDANCE_2_5_MODEL_ID])[2]
                if len(resolved["reference_audio"]) > audio_limit:
                    raise ValueError(f"Only manual and Sound references together exceed the model's {audio_limit} audio reference limit. No request was submitted.")
                resolved["_hmb_sound_reference_bindings"] = [{"sound": f"@sound{index}", "provider_audio": f"@audio{manual_audio_count + index}"}
                    for index in range(1, len(reference_tracks) + 1)]
            if sound_snapshot:
                resolved.update(_hmb_sound_snapshot=sound_snapshot, _hmb_sound_tracks=sound_tracks, _hmb_sound_provenance=sound_provenance)
            return resolved

        image_node = self._exact_incoming_source(
            SHOT_ASSET_INPUT_PARAMETER,
            "SHOT_ASSET_OUT",
            required=False,
        )
        picker_node = self._exact_incoming_source(
            SHOT_PICKER_INPUT_PARAMETER,
            "SHOT_PICKER_OUT",
            required=False,
        )
        model_id = str(params.get("model_id") or "")
        if image_node is None and picker_node is None:
            raise RuntimeError("Seedance selected Shot has no direct media source.")
        if image_node is not None and image_node is picker_node:
            raise RuntimeError("Seedance ImageAsset and VideoPicker sources must be distinct.")
        expected_identity = (
            int(subscription["shot_number"]),
            str(subscription["shot_name"]),
        )
        images: list[str] = []
        videos: list[str] = []
        image_sources: list[dict[str, Any]] = []
        draft_source_bindings: dict[str, str] = {}
        for source_node, source_kind in (
            (image_node, "image_asset"),
            (picker_node, "video_picker"),
        ):
            if source_node is None:
                continue
            source_subscription = self._direct_source_subscription(
                source_node,
                source_kind,
            )
            if source_subscription.get("channel_uuid") != subscription["channel_uuid"]:
                raise RuntimeError(
                    "Seedance direct sources do not match the selected Shot channel."
                )
            snapshot_api = getattr(source_node, "_hmb_shot_routing_snapshot", None)
            if not callable(snapshot_api):
                raise RuntimeError(
                    "Seedance direct source does not expose the atomic Shot snapshot API."
                )
            exact_snapshot_api = getattr(source_node, "_hmb_shot_routing_snapshot_for", None)
            if callable(exact_snapshot_api):
                raw_snapshot = exact_snapshot_api(
                    channel_uuid=subscription["channel_uuid"],
                    shot_uuid=subscription["shot_uuid"],
                )
            else:
                try:
                    raw_snapshot = snapshot_api(subscription["channel_uuid"])
                except TypeError:
                    raw_snapshot = snapshot_api()
            source_snapshot = self._validate_direct_media_snapshot(
                raw_snapshot,
                source_kind=source_kind,
                expected_channel_uuid=subscription["channel_uuid"],
            )
            draft_source_bindings[source_kind] = source_snapshot["publisher_instance_uuid"]
            if source_kind == "image_asset" and "project_id" in source_snapshot:
                snapshot_project = resolve_project(source_snapshot, default_legacy=False)
                if snapshot_project["project_id"] != params["project_id"]:
                    raise RuntimeError("The selected ImageAsset project changed during input preparation.")
            source_shot = next(
                (
                    item for item in source_snapshot["shots"]
                    if item["shot_uuid"] == subscription["shot_uuid"]
                ),
                None,
            )
            if not isinstance(source_shot, dict):
                raise RuntimeError("Seedance selected Shot is missing from a direct source.")
            if (
                int(source_shot["number"]),
                str(source_shot["name"]),
            ) != expected_identity:
                raise RuntimeError(
                    "Seedance selected Shot identity does not match its direct sources."
                )
            selected_media = [
                source_snapshot["media_by_source_uid"][uid]
                for uid in source_shot["selected_source_uids"]
            ]
            if source_kind == "image_asset":
                images = selected_media
                metadata_by_uid = {
                    record["source_uid"]: record["metadata"] for record in source_snapshot["ordered_assets"]
                }
                image_sources = [
                    {"source_uid": uid, "source": media, "metadata": metadata_by_uid[uid]}
                    for uid, media in zip(source_shot["selected_source_uids"], selected_media, strict=True)
                ]
            else:
                videos = selected_media
        direct_media_reads = {SHOT_ASSET_INPUT_PARAMETER: (image_node, images),
                              SHOT_PICKER_INPUT_PARAMETER: (picker_node, videos)}
        from _hmb_analysis_delivery import analysis_video_reference_bindings, reference_identity, route_analysis_media

        originals, excluded = [], {}
        analysis_results_only = False
        analysis_agent = self._manual_agent_prompt_source()
        if analysis_agent is not None and self._hmb_preflight_kind(analysis_agent) == "HMBAgentLibrary":
            scope = {key: subscription[key] for key in ("channel_uuid", "shot_uuid")}
            read_originals = getattr(analysis_agent, "_hmb_reference_analysis_originals_for", None)
            read_results_only = getattr(analysis_agent, "_hmb_reference_analysis_results_only_for", None)
            read_owner = getattr(analysis_agent, "_hmb_reference_analysis_owner", None)
            if callable(read_results_only):
                analysis_results_only = read_results_only(**scope) is True
            if not analysis_results_only and callable(read_originals):
                originals = read_originals(**scope)
            if callable(read_owner):
                read_excluded = getattr(read_owner(**scope), "_hmb_analysis_excluded_media_for", None)
                if callable(read_excluded):
                    excluded = read_excluded(**scope)
        if not isinstance(originals, list) or any(
            not isinstance(row, dict) or row.get("kind") not in ("image", "video", "audio")
            or not isinstance(row.get("path"), str) or not row["path"].strip()
            or not isinstance(row.get("shot_reference"), str) or not row["shot_reference"].strip()
            for row in originals
        ):
            raise ValueError("The selected Shot's analysis original references are invalid. No request was submitted.")
        images, image_bindings = route_analysis_media("image", images, excluded.get("images", ()),
            originals)
        image_tokens = {f"@image{slot}": reference_identity(path) for slot, path in enumerate(images, 1)}
        routed_slots = {row["shot_reference"]: row["provider_reference"] for row in image_bindings}
        excluded_images = {reference_identity(path) for path in excluded.get("images", ()) if isinstance(path, str) and path}
        for slot, record in enumerate(image_sources, 1):
            shot_reference = f"@image{slot}"
            provider_reference = routed_slots.get(shot_reference, shot_reference)
            identity = reference_identity(record["source"])
            if provider_reference and image_tokens.get(provider_reference) != identity:
                raise ValueError(f"Shot image {slot} no longer matches its rendered reference. No request was submitted.")
            record.update(shot_reference=shot_reference, provider_reference=provider_reference,
                          analysis_excluded=identity in excluded_images)
        videos, video_bindings = route_analysis_media("video", videos, excluded.get("videos", ()),
            originals)
        image_limit, video_limit, audio_limit = MODEL_REFERENCE_LIMITS.get(
            model_id,
            MODEL_REFERENCE_LIMITS[SEEDANCE_2_5_MODEL_ID],
        )
        model_name = MODEL_DISPLAY_NAME_BY_ID.get(model_id, "Seedance")
        if len(images) > image_limit:
            raise ValueError(
                f"Selected Shot contains {len(images)} images; {model_name} accepts "
                f"at most {image_limit}. No request was submitted."
            )
        if len(videos) > video_limit:
            raise ValueError(
                f"Selected Shot contains {len(videos)} videos; {model_name} accepts "
                f"at most {video_limit}. No request was submitted."
            )

        finish_look_out = ""
        finish_node = self._exact_incoming_source(
            SHOT_FINISH_LOOK_INPUT_PARAMETER,
            "SHOT_FINISH_LOOK_OUT",
            required=False,
        )
        if finish_node is not None:
            confirm_read = (getattr(finish_node, "_hmb_confirm_finish_shot_read", None)
                            if getattr(self, "_web_owner", None) is None else None)
            if callable(confirm_read):
                previous = getattr(self, "_hmb_finish_receipt_source", None)
                if previous is not None and previous() is not finish_node:
                    self._hmb_release_finish_receipt()
                finish_link = _shot_routing.shot_receiver_link(finish_node, self)
                self._hmb_finish_receipt_source = weakref.ref(finish_node)
            finish_subscription = self._finish_look_source_subscription(finish_node, subscription)
            if (
                finish_subscription.get("channel_uuid") != subscription["channel_uuid"]
                or finish_subscription.get("shot_uuid") != subscription["shot_uuid"]
                or finish_subscription.get("shot_number") != subscription["shot_number"]
                or finish_subscription.get("shot_name") != subscription["shot_name"]
            ):
                raise RuntimeError(
                    "Seedance Finish Look source does not match the selected Shot identity."
                )
            manager = getattr(finish_node, "_hmb_shot_manager_enabled", None)
            if callable(manager) and manager() is True:
                snapshot_api = getattr(finish_node, "_hmb_finish_look_shot_snapshot_for", None)
                if not callable(snapshot_api):
                    raise RuntimeError("Seedance Finish Look manager does not expose its per-Shot snapshot API.")
                # The shared physical output may display another open row.
                # Its value is not authority for this Generator's execution.
                finish_snapshot = snapshot_api(channel_uuid=subscription["channel_uuid"],
                                               shot_uuid=subscription["shot_uuid"])
            else:
                snapshot_api = getattr(finish_node, "_hmb_finish_look_shot_snapshot", None)
                if not callable(snapshot_api):
                    raise RuntimeError("Seedance Finish Look source does not expose its atomic snapshot API.")
                routed_snapshot = self.get_parameter_value(SHOT_FINISH_LOOK_INPUT_PARAMETER)
                try:
                    finish_snapshot = snapshot_api(routed_snapshot if routed_snapshot else None)
                except TypeError:
                    finish_snapshot = snapshot_api()
            finish_snapshot = self._validate_finish_look_shot_snapshot(
                finish_snapshot,
                expected_subscription=subscription,
            )
            finish_look_out = finish_snapshot["finish_look_out"]
            if callable(confirm_read) and not confirm_read(finish_snapshot, receiver=self, link=finish_link):
                raise RuntimeError("The selected Shot's Finish Look connection or settings changed during verification.")

        resolved = dict(params)
        resolved.pop("_hmb_sound_reference_bindings", None)
        resolved["prompt"] = str(params.get("prompt") or "")
        # Keep the Agent prompt untouched through normal validation. The exact
        # Finish Look sidecar is composed only at Broker payload construction,
        # after the upstream Agent has published its final text.
        resolved["_hmb_finish_look_out"] = finish_look_out
        resolved[TASK_PARAMETER] = TASK_REFERENCE_TO_VIDEO
        reference_duration_choices = DURATION_STORAGE_CHOICES if model_id == SEEDANCE_2_5_MODEL_ID else ()
        if (
            "duration" in resolved
            and resolved.get("duration") not in reference_duration_choices
        ):
            # Normalize invalid saved authoring only in this execution
            # copy. The Stock Reference operation keeps supported Auto.
            resolved["duration"] = 5
        resolved["first_frame"] = None
        resolved["last_frame"] = None
        resolved["reference_images"] = list(images)
        resolved["_hmb_shot_image_sources"] = image_sources
        resolved["video_references"] = list(videos)
        resolved["video_reference_slots"] = []
        resolved["reference_audio"] = []
        resolved.pop("_hmb_reference_analysis", None)
        resolved.pop("_hmb_analysis_media_bindings", None)
        resolved.pop("_hmb_analysis_video_references", None)
        analysis_videos = analysis_video_reference_bindings(videos, originals, video_bindings)
        if analysis_videos:
            resolved["_hmb_analysis_video_references"] = analysis_videos
        media_bindings = image_bindings + video_bindings
        sound_snapshot, sound_tracks, sound_provenance = self._resolve_exact_shot_sound(subscription, params)
        reference_tracks = [row for row in sound_tracks if row.get("purpose") in {"reference", "both"}]
        if sound_provenance.get("kind") == "sound_library" or sound_provenance.get("base_source_node"):
            sound_source = self._exact_incoming_source(SHOT_SOUND_INPUT_PARAMETER, "SHOT_SOUND_OUT", required=False)
            direct_media_reads[SHOT_SOUND_INPUT_PARAMETER] = (sound_source, [row["path"] for row in reference_tracks])
        audio, audio_bindings = route_analysis_media("audio", [row["path"] for row in reference_tracks], (), originals)
        media_bindings.extend(audio_bindings)
        if media_bindings:
            resolved["_hmb_analysis_media_bindings"] = media_bindings
        if len(audio) > audio_limit:
            raise ValueError(f"Selected Shot contains {len(audio)} reference audio tracks; {model_name} accepts at most {audio_limit}. No request was submitted.")
        if audio:
            from _hmb_sound import REFERENCE_EXTENSIONS
            if any(Path(path).suffix.casefold() not in REFERENCE_EXTENSIONS for path in audio):
                raise ValueError("Seedance reference audio requires WAV or MP3. Choose mix-only for other local finishing formats. No request was submitted.")
            resolved["reference_audio"] = audio
            if sound_provenance.get("kind") == "exact_prompt_document" and model_id in BROKER_SUPPORTED_MODEL_IDS:
                resolved["generate_audio"] = True
        if sound_snapshot:
            resolved["_hmb_sound_snapshot"] = sound_snapshot
            resolved["_hmb_sound_tracks"] = sound_tracks
            resolved["_hmb_sound_provenance"] = sound_provenance
        else:
            for key in ("_hmb_sound_snapshot", "_hmb_sound_tracks", "_hmb_sound_provenance"):
                resolved.pop(key, None)
        if (image_bindings or video_bindings or (analysis_results_only and excluded.get("audio"))) and not (
            images or videos or audio
        ):
            resolved[TASK_PARAMETER] = TASK_TEXT_ONLY
        resolved["input_mode"] = TASK_INPUT_MODES[resolved[TASK_PARAMETER]]
        if params.get("draft_action") == DRAFT_ACTION_PREVIEW:
            resolved["_hmb_draft_source_bindings"] = draft_source_bindings
        record_generator_media_read(self, subscription, direct_media_reads, resolved)
        return resolved

    def _resolve_exact_shot_sound(self, subscription: Mapping[str, Any], params: Mapping[str, Any]) -> tuple[dict, list, dict]:
        """Keep exact Prompt authoring over the retained Sound originals.

        Only uses its direct Sound/manual audio. In Shot mode a canonical
        Prompt document owns effective enabled/purpose/timing controls; direct
        Sound proves the unchanged base originals rather than replacing them.
        """
        if not getattr(self, "_hmb_sound_port_registered", False):
            return {}, [], {}
        from _hmb_sound import normalize_sound_snapshot, resolve_sound_tracks
        source = self._exact_incoming_source(SHOT_SOUND_INPUT_PARAMETER, "SHOT_SOUND_OUT", required=False)
        provenance = {}
        base_snapshot = {}
        if source is not None:
            if self._hmb_preflight_kind(source) != "HMBSoundLibrary":
                raise RuntimeError("Generator Sound input must use the registered HMB Sound Library.")
            getter = getattr(source, "_hmb_sound_snapshot_for", None)
            if not callable(getter):
                raise RuntimeError("The Sound Library snapshot API is unavailable.")
            base_snapshot = normalize_sound_snapshot(getter(channel_uuid=subscription["channel_uuid"], shot_uuid=subscription["shot_uuid"]))
            provenance = {"kind": "sound_library", "node_name": str(source.name)}
        normalized = base_snapshot
        if subscription.get("enabled") is True:
            managed = getattr(self, "_hmb_managed_agent_request", None)
            agent = self._manual_agent_prompt_source()
            if isinstance(managed, dict) and managed.get("source") is not agent:
                raise RuntimeError("The retained Agent sound owner changed. No request was submitted.")
            if agent is not None and self._hmb_preflight_kind(agent) == "HMBAgentLibrary":
                getter = getattr(agent, "_hmb_sound_snapshot_for", None)
                if callable(getter):
                    effective = normalize_sound_snapshot(getter(channel_uuid=subscription["channel_uuid"], shot_uuid=subscription["shot_uuid"]))
                    if isinstance(managed, dict):
                        record = managed.get("record") or {}
                        result = record.get("result") or {}
                        ticket_getter = getattr(agent, "_hmb_agent_shot_result", None)
                        trusted = ticket_getter(channel_uuid=subscription["channel_uuid"], shot_uuid=subscription["shot_uuid"],
                            run_id=str(result.get("run_id") or ""), generator=self) if callable(ticket_getter) else None
                        shot = trusted.get("shot") if isinstance(trusted, dict) else None
                        if (not isinstance(shot, dict) or any(shot.get(key) != subscription[key] for key in ("channel_uuid", "shot_uuid"))
                                or not result.get("run_id") or trusted.get("result", {}).get("run_id") != result["run_id"]):
                            raise RuntimeError("The immutable Agent Sound result ticket is unavailable. No request was submitted.")
                        recorded = normalize_sound_snapshot(trusted.get("audio_sources") or {})
                        if self._shot_sound_controls(recorded, subscription) != self._shot_sound_controls(effective, subscription):
                            raise RuntimeError("The Prompt sound controls changed after Agent execution. Run this Shot again; no request was submitted.")
                    if effective:
                        if base_snapshot:
                            self._validate_prompt_sound_originals(effective, base_snapshot, subscription)
                        normalized = effective
                        provenance = {"kind": "exact_prompt_document", "node_name": str(agent.name)}
                        if source is not None:
                            provenance["base_source_node"] = str(source.name)
        tracks = resolve_sound_tracks(normalized, channel_uuid=subscription["channel_uuid"],
            shot_uuid=subscription["shot_uuid"], project_id=str(params.get("project_id") or ""))
        if normalized:
            provenance.update(channel_uuid=subscription["channel_uuid"], shot_uuid=subscription["shot_uuid"],
                project_id=normalized["project_id"], reference_semantics="model_reference_only", audio_observation="not_performed")
        return normalized, tracks, provenance

    @staticmethod
    def _shot_sound_controls(snapshot: Mapping[str, Any], subscription: Mapping[str, Any]) -> dict:
        """Compare the ordered controls captured for this render, independent of other Shots' edits."""
        if not snapshot:
            return {}
        return {
            **{key: value for key, value in snapshot.items() if key not in {"tracks", "revision"}},
            "tracks": [row for row in snapshot["tracks"]
                       if row["channel_uuid"] == subscription["channel_uuid"] and row["shot_uuid"] == subscription["shot_uuid"]],
        }

    @staticmethod
    def _validate_prompt_sound_originals(effective: Mapping[str, Any], base: Mapping[str, Any], subscription: Mapping[str, Any]) -> None:
        """Permit current-Shot authored controls, never replacement originals."""
        if any(effective.get(key) != base.get(key) for key in ("project_id", "project_uid", "project_root", "channel_uuid", "revision")):
            raise RuntimeError("Prompt and Generator Sound originals changed or belong to different projects. No request was submitted.")
        originals = {row["instance_id"]: row for row in base.get("tracks", [])}
        rows = effective.get("tracks", [])
        identity_fields = ("instance_id", "source_uid", "relative_path", "path", "media_signature", "duration_seconds", "channel_uuid", "shot_uuid")
        if len(rows) != len(originals):
            raise RuntimeError("Prompt and Generator Sound track selections differ. No request was submitted.")
        for row in rows:
            original = originals.get(row["instance_id"])
            if original is None or any(row.get(key) != original.get(key) for key in identity_fields):
                raise RuntimeError("Prompt Sound refers to a different original source. No request was submitted.")
            if (row.get("channel_uuid"), row.get("shot_uuid")) != (subscription["channel_uuid"], subscription["shot_uuid"]) and row != original:
                raise RuntimeError("Prompt Sound authoring cannot change another Shot. No request was submitted.")

    def _hmb_sound_finishing_snapshot(self) -> dict[str, Any]:
        """Read the captured contract; this never launches a generation or mix."""
        if getattr(self, "_hmb_node_deleted", False):
            return {}
        source = self._hmb_generated_video_source_snapshot()
        if not source:
            return {}
        captured = self._hmb_completed_sound_entries().get(str(source.get("generation_id")))
        if not isinstance(captured, dict):
            return {}
        if (captured.get("generation_id") != source.get("generation_id")
                or _generated_video_origin(captured.get("origin")) != _generated_video_origin(source)):
            return {}
        from _hmb_sound import normalize_sound_snapshot, resolve_sound_tracks
        snapshot = normalize_sound_snapshot(captured.get("snapshot") or {})
        tracks = resolve_sound_tracks(snapshot, channel_uuid=source["channel_uuid"], shot_uuid=source["shot_uuid"],
            project_id=str(captured.get("provenance", {}).get("project_id") or ""))
        if tracks != captured.get("tracks", []):
            raise RuntimeError("The completed video's stored Sound contract is invalid. Restore its original Sound selection.")
        return deepcopy(captured)

    def _hmb_completed_sound_entries(self) -> dict[str, Any]:
        value = getattr(self, "parameter_values", {}).get(GENERATION_SOUND_STORE_PARAMETER)
        if value is None:
            value = self.get_parameter_value(GENERATION_SOUND_STORE_PARAMETER)
        if not value:
            return {}
        if (not isinstance(value, dict) or value.get("schema") != _GENERATION_SOUND_STORE_SCHEMA
                or value.get("version") != 1 or not isinstance(value.get("entries"), dict)
                or len(value["entries"]) > _GENERATION_SOUND_STORE_LIMIT):
            raise RuntimeError("Saved completed-video Sound metadata is invalid. Original source media was not changed.")
        return deepcopy(value["entries"])

    def _hmb_store_completed_sound(self, captured: Mapping[str, Any]) -> None:
        """Persist only completed-job metadata; preparing/failed runs never write."""
        entries = self._hmb_completed_sound_entries()
        job = str(captured["generation_id"])
        entries.pop(job, None)
        entries[job] = deepcopy(dict(captured))
        while len(entries) > _GENERATION_SOUND_STORE_LIMIT:
            entries.pop(next(iter(entries)))
        while len(entries) > 1 and len(json.dumps(entries, ensure_ascii=False).encode("utf-8")) > 8 * 1024 * 1024:
            entries.pop(next(iter(entries)))
        self.parameter_values[GENERATION_SOUND_STORE_PARAMETER] = {
            "schema": _GENERATION_SOUND_STORE_SCHEMA, "version": 1, "entries": entries}

    def _project_incoming_connections(self, node: Any) -> list[Any]:
        """Read registered edges, including hidden/list-child inputs, without reconciliation."""
        from griptape_nodes.retained_mode.events.connection_events import (
            ListConnectionsForNodeRequest, ListConnectionsForNodeResultSuccess,
        )
        result = GriptapeNodes.handle_request(ListConnectionsForNodeRequest(
            node_name=str(node.name), include_internal=True, broadcast_result=False,
            failure_log_level=logging.DEBUG,
        ))
        if not isinstance(result, ListConnectionsForNodeResultSuccess):
            raise ValueError("ImageAsset project connections are unavailable. No render was submitted.")
        incoming = getattr(result, "incoming_connections", None)
        if not isinstance(incoming, (list, tuple)) or len(incoming) > 256:
            raise ValueError("ImageAsset project connection data is invalid.")
        return list(incoming)

    def _capture_imageasset_project_selection(self) -> dict[str, Any]:
        """Resolve only exact registered ImageAsset paths in this Generator's flow.

        Neither Agent execution caches nor Prompt text/media are project authority.
        The private snapshot pins node instances and edges for this operation only.
        """
        if isinstance(self, _HMBWebRerenderExecution):
            return self._web_owner._capture_imageasset_project_selection()
        from griptape_nodes.node_library.library_registry import LibraryRegistry

        manager = GriptapeNodes.NodeManager()
        owner_name = str(self.name)
        if (manager is None or manager.get_node_by_name(owner_name) is not self
                or getattr(self, "_hmb_node_deleted", False)):
            raise ValueError("Generator project source is not registered.")
        flow_name = manager.get_node_parent_flow_by_name(owner_name)
        if not isinstance(flow_name, str) or not flow_name:
            raise ValueError("Generator project flow is unavailable.")
        classes: dict[str, type] = {}
        visited: set[int] = set()
        active: set[int] = set()
        sources: dict[int, dict[str, Any]] = {}
        image_roots: set[str] = set()
        edges: set[tuple[int, str, int, str]] = set()
        supported = {"HMBImageAssetLibrary", "HMBPromptLibrary", "HMBAgentLibrary"}
        intent_getter = getattr(self, "_hmb_seedance_mode_intent", None)
        mode_intent = intent_getter() if callable(intent_getter) else {}
        independent = mode_intent.get("mode") == "only"
        mode_guard = ({"mode_guard": {key: mode_intent.get(key) for key in
                       ("mode", "channel_uuid", "shot_uuid")}}
                      if mode_intent.get("mode") in {"only", "shot"} else {})

        def registered(node: Any) -> None:
            name = str(getattr(node, "name", "") or "")
            if (not name or manager.get_node_by_name(name) is not node
                    or getattr(node, "_hmb_node_deleted", False)
                    or manager.get_node_parent_flow_by_name(name) != flow_name):
                raise ValueError("ImageAsset project source was removed, replaced, or belongs to another flow.")

        def kind(node: Any) -> str:
            registered(node)
            metadata = getattr(node, "metadata", None)
            if not isinstance(metadata, dict) or metadata.get("library") != "HMB_GP_Production":
                return ""
            name = metadata.get("node_type")
            if name not in supported:
                return ""
            if name not in classes:
                classes[name] = LibraryRegistry.get_library("HMB_GP_Production").get_node_class(name)
            if not isinstance(classes[name], type) or type(node) is not classes[name]:
                raise ValueError("ImageAsset project source class is not the registered library class.")
            return str(name)

        def walk(node: Any, node_kind: str, depth: int = 0) -> None:
            if depth > 3 or id(node) in active or len(visited) > 32:
                raise ValueError("ImageAsset project source topology is cyclic or too large.")
            registered(node)
            if id(node) in visited:
                return
            active.add(id(node))
            if node_kind == "HMBImageAssetLibrary":
                getter = getattr(node, "_hmb_project_identity", None)
                if not callable(getter):
                    raise ValueError("Selected ImageAsset project identity is unavailable.")
                project = resolve_project(getter(), default_legacy=False)
                sources[id(node)] = {key: project[key] for key in ("project_id", "project_name")}
                root_getter = getattr(node, "_hmb_render_project_root", None)
                if callable(root_getter) and (root := root_getter()):
                    image_roots.add(root)
            else:
                for edge in self._project_incoming_connections(node):
                    # SDK IncomingConnection omits target_node_name; the typed
                    # node-scoped response supplies that identity.
                    if str(getattr(edge, "target_node_name", node.name) or "") != str(node.name):
                        raise ValueError("ImageAsset project edge target does not match its registered node.")
                    target = str(getattr(edge, "target_parameter_name", "") or "")
                    source_port = str(getattr(edge, "source_parameter_name", "") or "")
                    if independent and node_kind == "generator" and target in {
                        SHOT_ASSET_INPUT_PARAMETER, "SHOT_PROMPT_IN", "SHOT_IMAGE_IN", "SHOT_VIDEO_IN", "prompt"
                    }:
                        # Only's project comes from its explicit selector or a
                        # manually connected IMAGE_OUT, never a managed Shot chain.
                        continue
                    allowed: dict[str, set[str]] = {}
                    strict = False
                    if node_kind == "generator":
                        if target == SHOT_ASSET_INPUT_PARAMETER:
                            allowed = {"HMBImageAssetLibrary": {"SHOT_ASSET_OUT"}}; strict = True
                        elif (target in {"first_frame", "last_frame"}
                              or self._connection_targets_parameter_or_list_child("reference_images", target)):
                            allowed = {"HMBImageAssetLibrary": {"IMAGE_OUT"}}
                        elif target in {"prompt", "SHOT_PROMPT_IN"}:
                            allowed = {"HMBAgentLibrary": {"output"}, "HMBPromptLibrary": {"PROMPT_OUT"}}
                            strict = target == "SHOT_PROMPT_IN"
                        elif target == "SHOT_IMAGE_IN":
                            allowed = {"HMBPromptLibrary": {"SHOT_IMAGE_OUT"}}; strict = True
                    elif node_kind == "HMBAgentLibrary" and target == "SHOT_PROMPT_IN":
                        allowed = {"HMBPromptLibrary": {"PROMPT_OUT"}}; strict = True
                    elif node_kind == "HMBPromptLibrary":
                        if target == "SHOT_ASSET_IN":
                            allowed = {"HMBImageAssetLibrary": {"SHOT_ASSET_OUT"}}; strict = True
                        elif target == "IMAGE_ASSET_IN":
                            allowed = {"HMBImageAssetLibrary": {"IMAGE_ASSET_OUT", "IMAGE_OUT"}}
                    if not allowed:
                        continue
                    source_name = str(getattr(edge, "source_node_name", "") or "")
                    source = manager.get_node_by_name(source_name) if source_name else None
                    if source is None:
                        raise ValueError("ImageAsset project edge source is unavailable.")
                    source_kind = kind(source)
                    if source_kind not in allowed:
                        if strict or source_kind:
                            raise ValueError("ImageAsset project route uses an unsupported source.")
                        continue  # Ordinary text/media cannot assert a selected project.
                    if source_port not in allowed[source_kind]:
                        raise ValueError("ImageAsset project route uses the wrong source port.")
                    edges.add((id(source), source_port, id(node), target))
                    walk(source, source_kind, depth + 1)
            active.remove(id(node))
            visited.add(id(node))

        walk(self, "generator")
        explicit_project = self._selected_only_project() if self._draft_only_mode() else {}
        if not sources:
            if explicit_project:
                return {"schema": ONLY_PROJECT_SELECTION_SCHEMA, "project": explicit_project,
                        "flow": flow_name, "owner": id(self), "sources": [], "edges": [],
                        "selection_source": "only_explicit", **mode_guard}
            if self._draft_only_mode():
                raise _ProjectSelectionRequired(
                    "Select Project (Only), or connect an ImageAsset library project, before rendering.")
            raise _ProjectSelectionRequired("Select and connect an ImageAsset library project before rendering.")
        identities = list(sources.values())
        if any(identity != identities[0] for identity in identities[1:]):
            raise ValueError("Connected ImageAsset sources belong to different projects.")
        if explicit_project and explicit_project != identities[0]:
            raise ValueError("The Only project selection does not match the connected ImageAsset project.")
        return {"schema": PROJECT_SELECTION_SCHEMA, "project": dict(identities[0]),
                "flow": flow_name, "owner": id(self),
                "sources": sorted(sources), "edges": sorted(edges),
                **({"image_roots": sorted(image_roots)} if image_roots else {}), **mode_guard}

    def _selected_only_project(self) -> dict[str, str]:
        value = self.get_parameter_value(ONLY_PROJECT_PARAMETER)
        if value in (None, "", ONLY_PROJECT_UNSELECTED):
            return {}
        if not isinstance(value, str):
            raise ValueError("Select a valid Project (Only) before rendering.")
        project = resolve_project(value, default_legacy=False)
        return {key: project[key] for key in ("project_id", "project_name")}

    def _hmb_generation_project(self) -> dict[str, str]:
        return dict(self._capture_imageasset_project_selection()["project"])

    def _assert_imageasset_project_selection(self, selection: dict[str, Any]) -> None:
        try:
            current = self._capture_imageasset_project_selection()
        except Exception as exc:
            raise _ProjectSelectionChanged("The selected ImageAsset project is unavailable. No render was submitted.") from exc
        if selection != current:
            raise _ProjectSelectionChanged("The selected ImageAsset project or connection changed. Run again with the selected project.")

    def _assert_operation_project_selection(self) -> None:
        guard = getattr(self, "_hmb_project_selection_guard", None)
        if not isinstance(guard, dict):
            return  # Final, Resume and authenticated Web use original task provenance.
        if threading.get_ident() == guard["thread"]:
            self._assert_imageasset_project_selection(guard["selection"])
            return
        async def validate() -> None:
            self._assert_imageasset_project_selection(guard["selection"])
        loop = guard["loop"]
        if not loop.is_running():
            raise _ProjectSelectionChanged("Project selection validation is unavailable. No render was submitted.")
        pending = asyncio.run_coroutine_threadsafe(validate(), loop)
        try:
            pending.result(timeout=10.0)
        except TimeoutError as exc:
            raise _ProjectSelectionChanged("Project selection validation timed out. No render was submitted.") from exc
        finally:
            if not pending.done():
                pending.cancel()

    @staticmethod
    def _hmb_preflight_issue(code: str, message: str, severity: str = "error") -> dict[str, str]:
        return {"code": code, "message": message[:300], "severity": severity}

    @staticmethod
    def _hmb_preflight_kind(node: Any) -> str:
        """Only actual registered HMB classes can describe a readiness route."""
        metadata = getattr(node, "metadata", {})
        metadata = metadata if isinstance(metadata, dict) else {}
        kind = metadata.get("node_type") if isinstance(metadata, dict) else None
        if metadata.get("library") != "HMB_GP_Production" or kind not in {
            "HMBImageAssetLibrary", "HMBVideoPickerLibrary", "HMBPromptLibrary",
            "HMBAgentLibrary", "HMBFinishLookLibrary", "HMBSoundLibrary", "HMBSeedanceGeneration",
        } or getattr(node, "_hmb_node_deleted", False):
            return ""
        from griptape_nodes.node_library.library_registry import LibraryRegistry
        return kind if type(node) is LibraryRegistry.get_library("HMB_GP_Production").get_node_class(kind) else ""

    @staticmethod
    def _hmb_preflight_declares(node: Any, kind: str, expected: dict[str, Any]) -> bool:
        hook = {"agent": "_hmb_agent_shot_subscriptions", "prompt": "_hmb_prompt_shot_subscriptions",
            "finish_look": "_hmb_finish_look_shot_subscriptions"}[kind]
        manager = getattr(node, "_hmb_shot_manager_enabled", None)
        manager_flag = manager() if callable(manager) else False
        if type(manager_flag) is not bool:
            return False
        rows = getattr(node, hook)() if manager_flag else [node._hmb_shot_channel_subscription()]
        if not isinstance(rows, (list, tuple)) or len(rows) > SHOT_ROUTING_MAX_SHOTS:
            return False
        fields = ("channel_uuid", "shot_uuid", "shot_number", "shot_name")
        return sum(isinstance(row, dict) and row.get("enabled") is True
            and row.get("participant_kind") == kind and all(row.get(key) == expected[key] for key in fields)
            for row in rows) == 1

    def _hmb_preflight_parameters(self, *, bound: bool) -> dict[str, Any]:
        """Read execution copies; deliberately never call mutating _get_parameters."""
        def read(name: str, default: Any = None) -> Any:
            value = self.get_parameter_value(name)
            return default if value is None else value
        model = str(read("model_id", MODEL_NAME_SEEDANCE_2_5)).strip()
        model = MODEL_ID_ALIASES.get(model, model)
        task = TASK_REFERENCE_TO_VIDEO if bound else str(read(TASK_PARAMETER, TASK_REFERENCE_TO_VIDEO))
        videos = self._get_list_input(VIDEO_REFERENCES_PARAMETER)
        if not videos and not self._list_input_is_authoritative(VIDEO_REFERENCES_PARAMETER):
            videos = [read(f"reference_video_{n}") for n in range(1, LEGACY_VIDEO_REFERENCE_SLOTS + 1)
                if self._has_reference_value(read(f"reference_video_{n}"))]
        params = {name: read(name, default) for name, default in {
            "duration": 4, "resolution": MODEL_DEFAULT_RESOLUTIONS.get(model, "720p"),
            "ratio": "adaptive", "poll_interval_seconds": 30, "generation_timeout_seconds": 3600,
            "execution_expires_after": 172800, "priority": 0, "return_last_frame": False,
            "first_frame": None, "last_frame": None, "tos_url_validity_seconds": 172800,
            "local_video_upload_service": LOCAL_VIDEO_UPLOAD_TOS,
            "tos_region": DEFAULT_TOS_REGION, "tos_endpoint": DEFAULT_TOS_ENDPOINT,
            "resume_generation_id": "", "draft_action": DRAFT_ACTION_OFF, "draft_job_id": "",
        }.items()}
        params["priority"] = 0
        if str(read("model_id", "")).strip() in RETIRED_SEEDANCE_MODEL_VALUES:
            params["draft_action"] = DRAFT_ACTION_OFF
        params.update(model_id=model, task=task, prompt=str(read("prompt", "")),
            output_format=str(read("output_format", NEW_NODE_OUTPUT_FORMAT if model == SEEDANCE_2_5_MODEL_ID else DEFAULT_OUTPUT_FORMAT)).lower(),
            reference_images=self._get_list_input("reference_images"), video_references=videos,
            reference_audio=self._get_list_input("reference_audio"), _hmb_draft_supported=True)
        if model != SEEDANCE_2_5_MODEL_ID:
            params.update(draft_action=DRAFT_ACTION_OFF, priority=0)
        if params["draft_action"] in {DRAFT_ACTION_PREVIEW, DRAFT_ACTION_FINAL}:
            params.update(resolution="480p" if params["draft_action"] == DRAFT_ACTION_PREVIEW else "1080p", return_last_frame=False)
            if params["draft_action"] == DRAFT_ACTION_FINAL and not params["resume_generation_id"]:
                params["output_format"] = "mov"
            raw_source = read(DRAFT_SOURCE_PARAMETER, {})
            if not params["draft_job_id"] and isinstance(raw_source, dict):
                params["draft_job_id"] = raw_source.get("draft_job_id", "")
        if task == TASK_TEXT_ONLY:
            params.update(first_frame=None, last_frame=None, reference_images=[], video_references=[], reference_audio=[])
        elif task == TASK_FIRST_LAST_FRAME:
            params.update(reference_images=[], video_references=[], reference_audio=[])
        else:
            params.update(first_frame=None, last_frame=None)
        return params

    @staticmethod
    def _hmb_route_preflight_analysis(
        params: dict[str, Any], *, agent: Any, prompt: Any, expected: dict[str, Any], image_cache_ready: bool,
    ) -> bool:
        """Apply analysis routing to prepared references without opening any media."""
        read_exclusions = getattr(prompt, "_hmb_analysis_preview_exclusions_for", None)
        if not callable(read_exclusions):
            return True  # Older Prompt implementations have no analysis cache.
        scope = {key: expected[key] for key in ("channel_uuid", "shot_uuid")}
        read_owner = getattr(agent, "_hmb_reference_analysis_owner", None)
        if not callable(read_owner) or read_owner(**scope) is not prompt:
            return False
        excluded = read_exclusions(**scope)
        if not isinstance(excluded, dict) or not {"images", "videos", "audio"} <= excluded.keys():
            return False
        from _hmb_analysis_delivery import analysis_originals, analysis_results_only, route_analysis_media

        results_only = analysis_results_only(prompt, **scope, preview=True)
        originals = [] if results_only else analysis_originals(prompt, **scope, preview=True)
        images, image_bindings = route_analysis_media("image", params["reference_images"], excluded["images"], originals)
        videos, video_bindings = route_analysis_media("video", params["video_references"], excluded["videos"], originals)
        audio, _audio_bindings = route_analysis_media("audio", params["reference_audio"], (), originals)
        params.update(reference_images=images, video_references=videos, reference_audio=audio)
        if image_cache_ready and (image_bindings or video_bindings or (results_only and excluded["audio"])) and not (
            images or videos or audio
        ):
            params[TASK_PARAMETER] = TASK_TEXT_ONLY
        return True

    def _hmb_preflight_row(self, expected: dict[str, Any], *, nodes: dict[str, Any], source: Any = None,
            source_snapshot: Any = None, source_issue: str = "", source_catalog: dict[str, Any] | None = None) -> dict[str, Any]:
        self._hmb_flow_media_reads = {}
        direct_media_reads = {}
        bound = bool(expected.get("shot_uuid"))
        row = {"channel_uuid": expected.get("channel_uuid", ""), "shot_uuid": expected.get("shot_uuid", ""),
            "number": expected.get("shot_number", 1), "name": expected.get("shot_name", SHOT_ONLY_LABEL),
            "generator": str(self.name)[:128], "model": "", "task": "", "resolution": "", "output": "",
            "media": {"images": 0, "videos": 0, "audio": 0}, "connections": {}, "issues": []}
        issue = lambda code, message, severity="error": row["issues"].append(self._hmb_preflight_issue(code, message, severity))
        params = self._hmb_preflight_parameters(bound=bound)
        analysis_cache_unavailable = False
        sparse = bool(params["resume_generation_id"] or params["draft_action"] == DRAFT_ACTION_FINAL)
        if not params["resume_generation_id"] and not self._production_shot_code(expected, catalog=source_catalog):
            issue("production_shot_code", self._production_shot_code_notice(self._hmb_seedance_production_code_mode()))
        row.update(model=MODEL_DISPLAY_NAME_BY_ID.get(params["model_id"], "알 수 없는 모델"),
            task="기존 Task 조회" if params["resume_generation_id"] else "Draft Final" if sparse else params["task"] if params["task"] in TASK_STORAGE_CHOICES else "알 수 없는 작업",
            resolution=params["resolution"] if params["resolution"] in {item for values in MODEL_RESOLUTIONS.values() for item in values} else "확인 필요")
        edges = self._project_incoming_connections(self)
        def edge_source(target: str, port: str, kind: str) -> Any:
            matches = [edge for edge in edges if str(getattr(edge, "target_parameter_name", "")) == target]
            if not matches:
                row["connections"][kind] = "선택 사항 / 미연결"
                return None
            if len(matches) != 1:
                raise ValueError("ambiguous")
            edge = matches[0]
            node = nodes.get(str(getattr(edge, "source_node_name", "")))
            if node is None or self._hmb_preflight_kind(node) != kind or getattr(edge, "source_parameter_name", "") != port:
                raise ValueError("foreign_source")
            row["connections"][kind] = "연결됨"
            return node
        try:
            selection = self._capture_imageasset_project_selection()
            project = selection["project"]
            params.update(project, _hmb_imageasset_project_selection=selection,
                          _hmb_generation_mode="shot" if bound else "only")
            row["project"] = project_display_name(project["project_id"], project["project_name"])
            if bound and source is not None:
                canonical_project = resolve_project(source._hmb_project_identity(), default_legacy=False)
                if project["project_id"] != canonical_project["project_id"]:
                    issue("project_mixed", "ImageAsset와 Generator의 프로젝트가 다릅니다.")
        except Exception:
            issue("project_unverified", "프로젝트 연결 또는 Project (Only) 선택을 확인하세요.", "warning" if sparse else "error")
        if bound and not sparse:
            identity = self._hmb_shot_channel_subscription()
            if any(identity.get(key) != expected.get(key) for key in ("channel_uuid", "shot_uuid", "shot_number", "shot_name")):
                issue("shot_identity", "ImageAsset의 UUID·순서·변경 이름과 Generator 연결이 일치하지 않습니다.")
            params.update(reference_images=[], video_references=[], reference_audio=[])
            try:
                image = edge_source(SHOT_ASSET_INPUT_PARAMETER, "SHOT_ASSET_OUT", "HMBImageAssetLibrary")
                if image is not None and image is not source:
                    raise ValueError("foreign_image_source")
                if source_issue:
                    issue("image_snapshot_unverified", "ImageAsset 선택 미디어 캐시가 준비되지 않았습니다. 준비 후 다시 점검하세요.", "warning")
                elif isinstance(source_snapshot, dict):
                    shot = next(item for item in source_snapshot["shots"] if item["shot_uuid"] == expected["shot_uuid"])
                    if (shot["number"], shot["name"]) != (expected["shot_number"], expected["shot_name"]):
                        raise ValueError("image_identity")
                    selected = [source_snapshot["media_by_source_uid"][uid] for uid in shot["selected_source_uids"]]
                    if selected and image is None:
                        issue("image_edge_missing", "선택한 이미지가 있지만 Generator의 ImageAsset 입력선이 없습니다.")
                    if image is not None:
                        params["reference_images"] = selected
                        direct_media_reads[SHOT_ASSET_INPUT_PARAMETER] = (image, selected)
                picker = edge_source(SHOT_PICKER_INPUT_PARAMETER, "SHOT_PICKER_OUT", "HMBVideoPickerLibrary")
                if picker is not None:
                    if self._direct_source_subscription(picker, "video_picker").get("channel_uuid") != expected["channel_uuid"]:
                        raise ValueError("picker_channel")
                    snap = self._validate_direct_media_snapshot(picker._hmb_shot_routing_snapshot(expected["channel_uuid"], validate_media=False),
                        source_kind="video_picker", expected_channel_uuid=expected["channel_uuid"])
                    selected = next(item for item in snap["shots"] if item["shot_uuid"] == expected["shot_uuid"])
                    if (selected["number"], selected["name"]) != (expected["shot_number"], expected["shot_name"]):
                        raise ValueError("picker_identity")
                    params["video_references"] = [snap["media_by_source_uid"][uid] for uid in selected["selected_source_uids"]]
                    direct_media_reads[SHOT_PICKER_INPUT_PARAMETER] = (picker, params["video_references"])
                else:
                    available = [candidate for candidate in nodes.values()
                        if self._hmb_preflight_kind(candidate) == "HMBVideoPickerLibrary"
                        and candidate._hmb_shot_channel_subscription().get("channel_uuid") == expected["channel_uuid"]]
                    if len(available) > 1:
                        issue("picker_duplicate", "이 채널의 VideoPicker 소스가 중복되었습니다.")
                    elif available:
                        try:
                            snap = self._validate_direct_media_snapshot(available[0]._hmb_shot_routing_snapshot(expected["channel_uuid"], validate_media=False),
                                source_kind="video_picker", expected_channel_uuid=expected["channel_uuid"])
                            selected = next(item for item in snap["shots"] if item["shot_uuid"] == expected["shot_uuid"])
                            if selected["selected_source_uids"]:
                                issue("picker_edge_missing", "Picker에 선택한 영상이 있지만 Generator의 Picker 입력선이 없습니다.")
                        except Exception:
                            issue("picker_unverified", "미연결 Picker의 선택 상태를 확인하지 못했습니다.", "warning")
                finish = edge_source(SHOT_FINISH_LOOK_INPUT_PARAMETER, "SHOT_FINISH_LOOK_OUT", "HMBFinishLookLibrary")
                if finish is not None and not self._hmb_preflight_declares(finish, "finish_look", expected):
                    raise ValueError("finish_identity")
                sound_snapshot = {}
                sound = edge_source(SHOT_SOUND_INPUT_PARAMETER, "SHOT_SOUND_OUT", "HMBSoundLibrary")
                if sound is not None:
                    from _hmb_sound import normalize_sound_snapshot
                    sound_snapshot = normalize_sound_snapshot(sound._hmb_sound_snapshot_for(
                        channel_uuid=expected["channel_uuid"], shot_uuid=expected["shot_uuid"]))
                    if sound_snapshot and (sound_snapshot["channel_uuid"] != expected["channel_uuid"]
                            or sound_snapshot["project_id"] != params.get("project_id")):
                        raise ValueError("sound_identity")
                    params["reference_audio"] = [item["path"] for item in sound_snapshot.get("tracks", [])
                        if item["enabled"] and item["channel_uuid"] == expected["channel_uuid"]
                        and item["shot_uuid"] == expected["shot_uuid"] and item["purpose"] in {"reference", "both"}]
                    row["connections"]["Sound"] = "UUID 일치 · 모델 참고/최종 믹스 분리"
                    direct_media_reads[SHOT_SOUND_INPUT_PARAMETER] = (sound, params["reference_audio"])
                agent_edges = [edge for edge in edges if getattr(edge, "target_parameter_name", "") == "prompt"]
                if len(agent_edges) > 1:
                    raise ValueError("ambiguous_prompt")
                if agent_edges:
                    edge = agent_edges[0]; agent = nodes.get(str(getattr(edge, "source_node_name", "")))
                    if agent is not None and self._hmb_preflight_kind(agent) == "HMBAgentLibrary":
                        if getattr(edge, "source_parameter_name", "") != "output" or not self._hmb_preflight_declares(agent, "agent", expected):
                            raise ValueError("agent_identity")
                        upstream = [item for item in self._project_incoming_connections(agent)
                            if getattr(item, "target_parameter_name", "") == "SHOT_PROMPT_IN"]
                        if len(upstream) != 1:
                            raise ValueError("prompt_missing")
                        prompt = nodes.get(str(getattr(upstream[0], "source_node_name", "")))
                        if (prompt is None or self._hmb_preflight_kind(prompt) != "HMBPromptLibrary"
                                or getattr(upstream[0], "source_parameter_name", "") != "PROMPT_OUT"
                                or not self._hmb_preflight_declares(prompt, "prompt", expected)):
                            raise ValueError("prompt_identity")
                        row["connections"]["Prompt → Agent"] = "UUID 일치"
                        sound_getter = getattr(prompt, "_hmb_sound_snapshot_for", None)
                        if callable(sound_getter):
                            from _hmb_sound import normalize_sound_snapshot
                            effective_sound = normalize_sound_snapshot(sound_getter(
                                channel_uuid=expected["channel_uuid"], shot_uuid=expected["shot_uuid"]))
                            if effective_sound:
                                if sound_snapshot:
                                    self._validate_prompt_sound_originals(effective_sound, sound_snapshot, expected)
                                params["reference_audio"] = [item["path"] for item in effective_sound.get("tracks", [])
                                    if item["enabled"] and item["channel_uuid"] == expected["channel_uuid"]
                                    and item["shot_uuid"] == expected["shot_uuid"] and item["purpose"] in {"reference", "both"}]
                                row["connections"]["Sound"] = "Prompt 사운드 설정 · UUID 일치"
                        analysis_cache_unavailable = not self._hmb_route_preflight_analysis(
                            params, agent=agent, prompt=prompt, expected=expected, image_cache_ready=not source_issue)
                        if analysis_cache_unavailable:
                            issue("analysis_cache_unavailable", "분석 원본 선택의 준비 상태를 확인한 뒤 다시 점검하세요.", "warning")
                        # StartFlow also validates a placeholder before Agent output
                        # exists. This sentinel is private to the copied validator.
                        if not params["prompt"].strip():
                            params["prompt"] = "HMB connected prompt pending execution"
                    else:
                        issue("manual_prompt", "일반 Prompt 입력 경로를 사용합니다. Agent 실행 여부는 점검하지 않습니다.", "warning")
                        if not params["prompt"].strip():
                            params["prompt"] = "HMB connected prompt pending execution"
            except Exception:
                issue("source_route", "Prompt·Agent·Finish·Sound·ImageAsset·Picker 중 연결선 또는 정확한 Shot UUID를 확인하세요.")
        elif sparse:
            issue("sparse_existing_task", "기존 Task 조회/Final은 새 Prompt·미디어·Agent를 요구하지 않습니다.", "info")
            if params["draft_action"] == DRAFT_ACTION_FINAL:
                issue("final_server_unverified", "Final 사용 가능 여부는 서버의 같은 Draft Task 상태 확인이 필요합니다.", "warning")
        row["media"] = {"images": len(params["reference_images"]), "videos": len(params["video_references"]), "audio": len(params["reference_audio"])}
        if bound and not sparse:
            row["task"] = params[TASK_PARAMETER]
        if analysis_cache_unavailable:
            row["media"] = {"images": None, "videos": None, "audio": None}
        if source_issue and bound and not sparse:
            row["media"]["images"] = None
        try:
            validation = dict(params)
            if analysis_cache_unavailable:
                validation.update(reference_images=["HMB unverified cached media placeholder"], video_references=[], reference_audio=[])
            elif source_issue and bound and not sparse and not (validation["reference_images"] or validation["video_references"]):
                validation["reference_images"] = ["HMB unverified cached media placeholder"]
            self._validate_parameters(validation)
            if not params["resume_generation_id"]:
                self._validate_broker_model(params["model_id"])
        except Exception as exc:
            # Native validation never includes prompt/media contents. Remove
            # authored repr strings before reporting its bounded diagnostic.
            diagnostic = re.sub(r"(['\"]).*?\1", "[값]", str(exc))[:260]
            if "Unsupported" in diagnostic or "does not support" in diagnostic:
                diagnostic = "선택한 모델·작업·해상도·출력 형식의 지원 여부를 확인하세요."
            issue("settings_invalid", diagnostic or "모델·작업·미디어 수량·설정을 확인하세요.")
        raw_output = self.get_parameter_value("output_file")
        output = str(getattr(raw_output, "location", getattr(raw_output, "value", raw_output)) or "").strip()
        row["output"] = output.replace("\\", "/").split("?", 1)[0].split("#", 1)[0].rsplit("/", 1)[-1][:128]
        if not output:
            issue("output_missing", "출력 파일 경로가 비어 있습니다.", "warning" if sparse else "error")
        elif "\x00" in output or any(part == ".." for part in output.replace("\\", "/").split("/")):
            issue("output_invalid", "출력 경로에 허용되지 않은 구성 요소가 있습니다.")
        if output and Path(output).suffix.lower() not in {".mp4", ".mov"}:
            issue("output_extension", "출력 파일 확장자를 MP4/MOV로 확인하세요.", "warning")
        issue("offline_scope", "파일 접근·서버 권한·실제 미디어 디코딩은 실행하지 않았습니다.", "info")
        row["status"] = "error" if any(item["severity"] == "error" for item in row["issues"]) else "warning" if any(item["severity"] == "warning" for item in row["issues"]) else "ready"
        if bound and not sparse and not analysis_cache_unavailable and not any(
            item["code"] in {"source_route", "shot_identity"} for item in row["issues"]
        ):
            record_generator_media_read(self, expected, direct_media_reads, params)
        return row

    def _hmb_render_preflight_report(self) -> dict[str, Any]:
        """Inspect registered same-flow state only; no reconcile/prepare/execute."""
        flow_name, candidates = _shot_routing._same_flow_nodes(self)
        result = {"schema": SEEDANCE_PREFLIGHT_SCHEMA, "version": 1, "phase": "complete", "request_id": "",
            "checked_at_ms": int(time.time() * 1000), "flow": flow_name, "rows": [], "issues": [],
            "scope": "only", "channel_uuid": "", "ok": False,
            "notice": "점검 시점의 로컬 연결·설정 검사입니다. 서버 지원·계정·실제 파일 접근·디코딩은 미확인입니다. 업로드·Agent·렌더·연결 변경 없음. 정책은 Agent에서 적용하며 정책 없음은 렌더를 차단하지 않습니다."}
        if not flow_name or self not in candidates:
            result["issues"].append(self._hmb_preflight_issue("unregistered", "현재 Flow의 등록된 Generator를 다시 여세요."))
            return result
        nodes = {str(node.name): node for node in candidates if not getattr(node, "_hmb_node_deleted", False)}
        identity = self._hmb_shot_channel_subscription()
        if self.get_parameter_value("resume_generation_id") or self.get_parameter_value("draft_action") == DRAFT_ACTION_FINAL:
            result["scope"] = "existing_task"
            result["rows"] = [self._hmb_preflight_row(identity, nodes=nodes)]
        elif not identity.get("enabled"):
            result["rows"] = [self._hmb_preflight_row(identity, nodes=nodes)]
        else:
            channel = identity["channel_uuid"]; result.update(scope="shots", channel_uuid=channel)
            sources = [node for node in nodes.values() if self._hmb_preflight_kind(node) == "HMBImageAssetLibrary"
                and node._hmb_shot_channel_subscription().get("channel_uuid") == channel]
            if len(sources) != 1:
                result["issues"].append(self._hmb_preflight_issue("catalog_source", "이 채널의 정확한 ImageAsset 소스가 없거나 중복되었습니다."))
                return result
            source = sources[0]
            catalog = self._validate_shot_catalog_snapshot(source._hmb_shot_routing_catalog())
            snapshot, source_issue = None, ""
            try:
                snapshot = self._validate_direct_media_snapshot(source._hmb_shot_routing_snapshot(channel, cached_only=True),
                    source_kind="image_asset", expected_channel_uuid=channel)
            except Exception:
                source_issue = "cache_unavailable"
            generators = [node for node in nodes.values() if self._hmb_preflight_kind(node) == "HMBSeedanceGeneration"]
            output_keys: dict[str, list[dict[str, Any]]] = {}
            for shot in sorted(catalog["shots"], key=lambda item: item["number"]):
                expected = {"channel_uuid": channel, "shot_uuid": shot["shot_uuid"], "shot_number": shot["number"], "shot_name": shot["name"]}
                matches = [node for node in generators if all(node._hmb_shot_channel_subscription().get(key) == expected[key] for key in ("channel_uuid", "shot_uuid"))]
                if len(matches) != 1:
                    result["rows"].append({"number": shot["number"], "name": shot["name"], "channel_uuid": channel,
                        "shot_uuid": shot["shot_uuid"], "generator": " / ".join(str(node.name)[:128] for node in matches),
                        "status": "error", "media": {}, "connections": {}, "issues": [self._hmb_preflight_issue(
                            "generator_missing" if not matches else "generator_duplicate", "이 Shot UUID의 Generator가 없습니다." if not matches else "동일 Shot UUID를 사용하는 Generator가 중복되었습니다.")]})
                    continue
                node = matches[0]
                try:
                    row = node._hmb_preflight_row(expected, nodes=nodes, source=source, source_snapshot=snapshot,
                                                  source_issue=source_issue, source_catalog=catalog)
                except Exception:
                    row = {"number": shot["number"], "name": shot["name"], "generator": str(node.name)[:128], "status": "error",
                        "media": {}, "connections": {}, "issues": [self._hmb_preflight_issue("row_unavailable", "이 Shot의 현재 입력을 읽지 못했습니다. 다른 Shot은 계속 점검했습니다.")]}
                result["rows"].append(row)
                raw = node.get_parameter_value("output_file")
                output = str(getattr(raw, "location", getattr(raw, "value", raw)) or "").replace("\\", "/").casefold()
                if output:
                    output_keys.setdefault(output, []).append(row)
            for duplicate_rows in output_keys.values():
                if len(duplicate_rows) > 1:
                    for row in duplicate_rows:
                        row["issues"].append(self._hmb_preflight_issue("output_duplicate", "여러 Generator가 같은 출력 파일 경로를 사용합니다.")); row["status"] = "error"
            if any(node._hmb_shot_channel_subscription().get("enabled") and node._hmb_shot_channel_subscription().get("channel_uuid") != channel for node in generators):
                result["issues"].append(self._hmb_preflight_issue("other_project_channel", "같은 Flow에 다른 프로젝트/채널의 Generator도 있습니다. 이 표는 선택한 채널만 점검합니다.", "warning"))
            known = {shot["shot_uuid"] for shot in catalog["shots"]}
            if any(node._hmb_shot_channel_subscription().get("channel_uuid") == channel
                    and node._hmb_shot_channel_subscription().get("shot_uuid") not in known for node in generators):
                result["issues"].append(self._hmb_preflight_issue("orphan_generator", "같은 채널에 ImageAsset에서 삭제되었거나 존재하지 않는 Shot UUID의 Generator가 있습니다.", "warning"))
        result["ok"] = bool(result["rows"]) and all(row["status"] != "error" for row in result["rows"]) and not any(item["severity"] == "error" for item in result["issues"])
        return result

    def _hmb_publish_preflight(self, value: dict[str, Any]) -> None:
        if getattr(self, "_hmb_node_deleted", False):
            return
        self._hmb_preflight_publishing = True
        try:
            super().set_parameter_value(SEEDANCE_PREFLIGHT_PARAMETER, value, initial_setup=True, emit_change=False)
            publisher = getattr(self, "publish_update_to_parameter", None)
            if callable(publisher):
                publisher(SEEDANCE_PREFLIGHT_PARAMETER, deepcopy(value))
        finally:
            self._hmb_preflight_publishing = False

    def _hmb_handle_preflight_command(self, value: Any) -> None:
        if not isinstance(value, dict) or value.get("action") not in {"inspect", "cancel"}:
            return
        request_id = value.get("request_id", "")
        if not isinstance(request_id, str) or re.fullmatch(r"[0-9a-f]{32}", request_id) is None:
            return
        if value["action"] == "cancel" and request_id != self._hmb_preflight_active_request_id:
            return  # A late cancel may never retire a newer inspection.
        session, sequence = value.get("client_session"), value.get("sequence")
        if session is not None or sequence is not None:
            if not isinstance(session, str) or re.fullmatch(r"[0-9a-f]{32}", session) is None or type(sequence) is not int or not 0 < sequence <= 9007199254740991:
                return
            sequences = self._hmb_preflight_client_sequences
            if value["action"] == "inspect":
                if self._hmb_preflight_active_request_id and session != self._hmb_preflight_active_client_session:
                    self._hmb_publish_preflight({"schema": SEEDANCE_PREFLIGHT_SCHEMA, "version": 1, "phase": "stale", "request_id": request_id,
                        "rows": [], "ok": False, "issues": [self._hmb_preflight_issue("inspection_busy", "다른 점검 요청이 진행 중입니다. 완료 후 다시 점검하세요.", "warning")]})
                    return
                if sequence <= sequences.get(session, 0):
                    return  # Reordered or replayed commands cannot cancel the latest request.
                if session not in sequences and len(sequences) >= 64:
                    sequences.pop(next(iter(sequences)))  # No other session can evict the in-flight owner.
                sequences.pop(session, None)
                sequences[session] = sequence
        elif value["action"] == "inspect" and self._hmb_preflight_active_request_id and request_id != self._hmb_preflight_active_request_id:
            return  # Legacy nonce-only callers cannot supersede an in-flight request.
        seen = self._hmb_preflight_command_ids
        key = value["action"] + ":" + request_id
        if key in seen:
            return
        seen.add(key)
        if len(seen) > 256:
            seen.clear(); seen.add(key)
        self._hmb_preflight_epoch += 1
        epoch = self._hmb_preflight_epoch
        self._hmb_preflight_active_request_id = request_id if value["action"] == "inspect" else ""
        self._hmb_preflight_active_client_session = (session or "") if value["action"] == "inspect" else ""
        previous = self._hmb_preflight_task
        if previous is not None and not previous.done():
            previous.cancel()
        if value["action"] == "cancel":
            self._hmb_publish_preflight({"schema": SEEDANCE_PREFLIGHT_SCHEMA, "version": 1,
                "phase": "cancelled", "request_id": request_id, "rows": [], "issues": []})
            return
        def release_owner() -> None:
            if epoch == self._hmb_preflight_epoch and self._hmb_preflight_active_request_id == request_id:
                self._hmb_preflight_active_request_id = ""
                self._hmb_preflight_active_client_session = ""
        try:
            requested_identity = self._hmb_shot_channel_subscription()
        except Exception:
            release_owner()
            return
        async def inspect_state():
            try:
                await asyncio.sleep(0)
                try:
                    report = self._hmb_render_preflight_report()
                except Exception:
                    report = {"schema": SEEDANCE_PREFLIGHT_SCHEMA, "version": 1, "phase": "complete", "rows": [], "ok": False,
                        "issues": [self._hmb_preflight_issue("inspection_unavailable", "점검 중 연결 상태가 변경되었거나 아직 준비되지 않았습니다. 다시 점검하세요.")]}
                if epoch == self._hmb_preflight_epoch and not self._hmb_node_deleted:
                    if self._hmb_shot_channel_subscription() != requested_identity:
                        report.update(phase="stale", rows=[], ok=False, issues=[self._hmb_preflight_issue(
                            "selection_changed", "점검 중 Shot 선택이 변경되었습니다. 다시 점검하세요.", "warning")])
                    report["request_id"] = request_id
                    self._hmb_publish_preflight(report)
            except Exception:
                pass  # A disconnected display can retry; never lease it indefinitely.
            finally:
                release_owner()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # Direct native callers can use the pure report API. UI inspection
            # runs only on the host loop, never a filesystem/network thread.
            try:
                self._hmb_publish_preflight({"schema": SEEDANCE_PREFLIGHT_SCHEMA, "version": 1, "phase": "complete", "request_id": request_id,
                    "rows": [], "ok": False, "issues": [self._hmb_preflight_issue("event_loop_unavailable", "엔진이 준비된 후 다시 점검하세요.", "warning")]})
            finally:
                release_owner()
        else:
            self._hmb_preflight_task = loop.create_task(inspect_state())

    def _get_parameters(self) -> dict[str, Any]:
        final_context = self._active_draft_final_context()
        if final_context is not None:
            self._validated_draft_final_source(final_context["source"], allow_reserved=True, resolution=final_context["params"]["resolution"])
            return deepcopy(final_context["params"])
        model_id = self._synchronize_model_resolution()
        legacy_video_slots = [
            self.get_parameter_value(f"reference_video_{index}")
            for index in range(1, LEGACY_VIDEO_REFERENCE_SLOTS + 1)
        ]
        ordered_video_references = self._get_list_input(VIDEO_REFERENCES_PARAMETER)
        if ordered_video_references or self._list_input_is_authoritative(
            VIDEO_REFERENCES_PARAMETER
        ):
            # The public one-wire list is authoritative. Empty active slots also
            # prevent upload preparation and legacy gap checks from switching
            # back to stale scalar values.
            video_reference_slots: list[Any] = []
            video_references = ordered_video_references
        else:
            video_reference_slots = legacy_video_slots
            video_references = [
                value
                for value in legacy_video_slots
                if self._has_reference_value(value)
            ]
        params = {
            "resume_generation_id": str(
                self.get_parameter_value("resume_generation_id") or ""
            ).strip(),
            "model_id": model_id,
            "draft_action": self.get_parameter_value("draft_action") or DRAFT_ACTION_OFF,
            "draft_job_id": str(self.get_parameter_value("draft_job_id") or "").strip(),
            "_hmb_draft_only": self._draft_only_mode(),
            "_hmb_draft_supported": self._draft_mode_supported(),
            "_hmb_draft_source": self._draft_source_record(),
            TASK_PARAMETER: str(
                self.get_parameter_value(TASK_PARAMETER)
                or TASK_REFERENCE_TO_VIDEO
            ),
            "input_mode": self.get_parameter_value("input_mode")
            or INPUT_MODE_MULTIMODAL_REFERENCES,
            "prompt": str(
                self._hmb_managed_agent_request["record"]["text"]
                if isinstance(getattr(self, "_hmb_managed_agent_request", None), dict)
                else self.get_parameter_value("prompt") or ""
            ),
            "first_frame": self.get_parameter_value("first_frame"),
            "last_frame": self.get_parameter_value("last_frame"),
            "reference_images": self._get_list_input("reference_images"),
            "video_reference_slots": video_reference_slots,
            "video_references": video_references,
            "reference_audio": self._get_list_input("reference_audio"),
            "resolution": str(
                self.get_parameter_value("resolution")
                or MODEL_DEFAULT_RESOLUTIONS.get(
                    model_id, MODEL_DEFAULT_RESOLUTIONS[SEEDANCE_2_5_MODEL_ID]
                )
            ),
            "ratio": str(self.get_parameter_value("ratio") or "adaptive"),
            "duration": self.get_parameter_value("duration"),
            "generate_audio": bool(self.get_parameter_value("generate_audio")),
            "watermark": bool(self.get_parameter_value("watermark")),
            "output_format": str(
                self.get_parameter_value("output_format")
                or (NEW_NODE_OUTPUT_FORMAT if model_id == SEEDANCE_2_5_MODEL_ID else DEFAULT_OUTPUT_FORMAT)
            ).strip().lower(),
            "return_last_frame": bool(
                self.get_parameter_value("return_last_frame")
            ),
            "execution_expires_after": self.get_parameter_value(
                "execution_expires_after"
            ),
            "priority": 0,
            "poll_interval_seconds": self.get_parameter_value(
                "poll_interval_seconds"
            ),
            "generation_timeout_seconds": self.get_parameter_value(
                "generation_timeout_seconds"
            ),
            "auto_publish_local_videos": True,
            "local_video_upload_service": self.get_parameter_value("local_video_upload_service") or LOCAL_VIDEO_UPLOAD_TOS,
            "tos_region": str(
                self.get_parameter_value("tos_region") or DEFAULT_TOS_REGION
            ).strip(),
            "tos_endpoint": str(
                self.get_parameter_value("tos_endpoint") or DEFAULT_TOS_ENDPOINT
            ).strip(),
            "tos_url_validity_seconds": self.get_parameter_value(
                "tos_url_validity_seconds"
            ),
        }
        # Hidden Only-only controls are dormant outside their supported mode.
        # Preserve the authored selection for a lossless return to Only, but
        # never let it override or block an ordinary Shot run.
        if model_id != SEEDANCE_2_5_MODEL_ID or params["_hmb_draft_supported"] is not True:
            params["draft_action"] = DRAFT_ACTION_OFF
        if params["local_video_upload_service"] == _managed_seedance.BYTEPLUS_USE_TOKEN:
            return params
        if params["draft_action"] in {DRAFT_ACTION_PREVIEW, DRAFT_ACTION_FINAL}:
            params["_hmb_draft_authored_output"] = {
                key: params[key] for key in ("output_format", "return_last_frame", "watermark")
            }
            params["resolution"] = "480p" if params["draft_action"] == DRAFT_ACTION_PREVIEW else "1080p"
            if params["draft_action"] == DRAFT_ACTION_FINAL and not params["resume_generation_id"]:
                params["output_format"] = "mov"
            params["return_last_frame"] = False
        if params["draft_action"] == DRAFT_ACTION_FINAL and not params["resume_generation_id"]:
            pending = getattr(self, "_hmb_draft_pending_source", {}) or {}
            target = pending.get("final_resolution", params["resolution"])
            source = self._validated_draft_final_source(resolution=target)
            params["_hmb_draft_source"] = source
            params["draft_job_id"] = source["draft_job_id"]
        return params

    def _draft_only_mode(self) -> bool:
        mode_getter = getattr(self, "_hmb_seedance_execution_mode", None)
        mode = mode_getter() if callable(mode_getter) else ""
        if mode == "only":
            return True
        if mode == "waiting":
            return False
        identity = self._shot_identity()
        return bool(not identity.get("shot_uuid") and self.get_parameter_value(SHOT_SELECTOR_PARAMETER) == SHOT_ONLY_LABEL)

    def _draft_mode_supported(self) -> bool:
        identity = self._shot_identity()
        return bool(self._draft_only_mode() or (identity.get("channel_uuid") and identity.get("shot_uuid")))

    def _draft_owner_id(self) -> str:
        identifier = _seedance_uuid_text(self.get_parameter_value(DRAFT_OWNER_PARAMETER))
        if not identifier:
            return ""
        changed = False
        with _DRAFT_OWNERS_GUARD:
            owner = _DRAFT_OWNERS.get(identifier)
            if owner is not None and owner is not self and owner._runtime_node_is_live(require_registered=True):
                identifier = str(uuid4())
                changed = True
            _DRAFT_OWNERS[identifier] = self
        if changed:
            # A live duplicate gets a new owner; a genuine reopen retains its
            # serialized owner after the old runtime object has gone away.
            self.set_parameter_value(DRAFT_OWNER_PARAMETER, identifier, emit_change=False)
        return identifier

    def _draft_source_key(self, source: dict[str, Any] | None = None) -> str:
        origin = (source.get("generation_origin") or {}) if source is not None else self._shot_identity()
        owner = (source or {}).get("owner_id") or self._draft_owner_id()
        return ":".join((str(origin.get("channel_uuid") or "only"), str(origin.get("shot_uuid") or "only"), str(owner)))

    @classmethod
    def _local_reference_paths(cls, values: Any) -> dict[str, str]:
        paths = {}
        for value in values if isinstance(values, (tuple, list)) else (values,):
            if value is None:
                continue
            try:
                text = str(cls._coerce_reference_value(value))
            except ValueError:
                continue  # The normal media validator handles unsupported values.
            local_uri = text.lower().startswith("file://")
            if not text or ("://" in text and not local_uri) or text.lower().startswith(("https:", "http:", "data:", "asset:")):
                continue
            key = hashlib.sha256(os.path.normcase(os.path.normpath(text)).encode("utf-8")).hexdigest()
            paths[key] = text
        return paths

    def _selected_manual_reference_paths(self, *, slot_labels: bool = False) -> dict[str, str]:
        if getattr(self, "_web_owner", None) is not None or not self._draft_only_mode():
            return {}
        model = self.get_parameter_value("model_id")
        task = self.get_parameter_value(TASK_PARAMETER) or TASK_REFERENCE_TO_VIDEO
        if MODEL_ID_ALIASES.get(model, model) != SEEDANCE_2_5_MODEL_ID:
            task = INPUT_MODE_TASKS.get(self.get_parameter_value("input_mode"), task)
        if task == TASK_TEXT_ONLY:
            return {}
        if task == TASK_FIRST_LAST_FRAME:
            fields = ("first_frame", "last_frame")
        else:
            fields = ("reference_images", VIDEO_REFERENCES_PARAMETER, "reference_audio")
        paths = {}
        for field in fields:
            values = self._get_list_input(field) if field in _MANUAL_REFERENCE_FIELDS[:3] else self.get_parameter_value(field)
            legacy_video_slots = field == VIDEO_REFERENCES_PARAMETER and not values and not self._list_input_is_authoritative(field)
            if legacy_video_slots:
                values = [self.get_parameter_value(name) for name in _MANUAL_REFERENCE_FIELDS[5:]]
            if not slot_labels:
                paths.update(self._local_reference_paths(values))
                continue
            for index, value in enumerate(values if isinstance(values, (tuple, list)) else [values], 1):
                label = f"reference_video_{index}" if legacy_video_slots else f"{field}[{index}]"
                for key in self._local_reference_paths(value):
                    paths.setdefault(key, label)
        return paths

    def _manual_reference_reselected(self, value: Any) -> None:
        if getattr(self, "_web_owner", None) is not None or not self._draft_only_mode():
            return
        selected = self._selected_manual_reference_paths()
        previous = getattr(self, "_hmb_manual_reference_dirty", {})
        requested = set(previous) | self._local_reference_paths(value).keys()
        self._hmb_manual_reference_dirty = {key: path for key, path in selected.items() if key in requested}
        self._hmb_manual_reference_revision = getattr(self, "_hmb_manual_reference_revision", 0) + 1
        failures = getattr(self, "_hmb_manual_reference_errors", {})
        self._hmb_manual_reference_errors = {key: error for key, error in failures.items() if key in selected and key not in requested}
        if self._hmb_manual_reference_dirty:
            self._schedule_manual_reference_check()
        with suppress(Exception):
            self._sync_seedance_shot_widget(emit_change=True)

    @staticmethod
    def _read_manual_reference_hashes(paths: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
        hashes, failures = {}, {}
        for key, path in paths.items():
            try:
                record = _local_reference_file_identity(path)
                hashes[key] = record["content_sha256"]
            except FileNotFoundError:
                failures[key] = "does not exist in the active project"
            except (OSError, ValueError, RuntimeError, KeyError, FileLoadError) as exc:
                failures[key] = f"could not be verified ({type(exc).__name__})"
        return hashes, failures

    def _schedule_manual_reference_check(self) -> Any:
        future = getattr(self, "_hmb_manual_reference_future", None)
        if future is not None and not future.done():
            return future
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            with suppress(Exception):
                loop = GriptapeNodes.EventManager().event_loop
                if loop is not None and loop.is_running():
                    return self._dispatch_manual_reference_check(loop)
            return None  # A synchronous host will start it before execution.
        return self._dispatch_manual_reference_check(loop)

    def _dispatch_manual_reference_check(self, loop: asyncio.AbstractEventLoop) -> Any:
        self._hmb_manual_reference_future = asyncio.run_coroutine_threadsafe(self._check_manual_reference_files(), loop)
        def finish(done):
            if (not done.cancelled() and done.exception() is None and not getattr(self, "_hmb_node_deleted", False)
                    and getattr(self, "_hmb_manual_reference_dirty", {}) and loop.is_running()
                    and self._hmb_manual_reference_future is done):
                loop.call_soon_threadsafe(self._schedule_manual_reference_check)
        self._hmb_manual_reference_future.add_done_callback(finish)
        return self._hmb_manual_reference_future

    async def _check_manual_reference_files(self) -> None:
        while dirty := getattr(self, "_hmb_manual_reference_dirty", {}):
            revision = self._hmb_manual_reference_revision
            try:
                hashes, failed = await asyncio.to_thread(self._read_manual_reference_hashes, dirty)
            except (OSError, ValueError, RuntimeError, KeyError, FileLoadError) as exc:
                hashes = {}
                failed = dict.fromkeys(dirty, f"could not be verified ({type(exc).__name__})")
            if getattr(self, "_hmb_node_deleted", False):
                return
            if revision != self._hmb_manual_reference_revision:
                continue  # A newer native edit owns the selection.
            if hashes:
                saved = self.get_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER) or {}
                selected = self._selected_manual_reference_paths()
                current = {key: hashes.get(key, saved.get(key)) for key in selected if key in hashes or key in saved}
                if current != saved:
                    self.set_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER, current, emit_change=False)
            failures = getattr(self, "_hmb_manual_reference_errors", {}).copy()
            for key in dirty:
                if key in failed:
                    failures[key] = failed[key]
                else:
                    failures.pop(key, None)
            self._hmb_manual_reference_errors = failures
            self._hmb_manual_reference_dirty = {}
            with suppress(Exception):
                self._sync_seedance_shot_widget(emit_change=True)

    def _manual_reference_unverified(self) -> bool:
        dirty = getattr(self, "_hmb_manual_reference_dirty", {})
        failures = getattr(self, "_hmb_manual_reference_errors", {})
        return bool((dirty or failures) and self._selected_manual_reference_paths().keys() & (dirty.keys() | failures.keys()))

    async def _await_manual_reference_content(self) -> None:
        if self.get_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER):
            # Play may arrive before the background cold-open preview repaired
            # a verified Path wire. Resolve it before collecting authored digests.
            await self._restore_saved_loader_previews(path_wires_only=True)
        selected = self._selected_manual_reference_paths()
        if not selected:
            return
        def raise_failed_selection():
            for key, error in getattr(self, "_hmb_manual_reference_errors", {}).items():
                if key in selected:
                    slot = self._selected_manual_reference_paths(slot_labels=True)[key]
                    name = Path(selected[key]).name
                    message = f"{slot} ({name}) {error}. Select the file again."
                    if slot.startswith(("reference_video_", VIDEO_REFERENCES_PARAMETER + "[")):
                        raise LocalReferenceVideoError(message)
                    raise ValueError(message)
        raise_failed_selection()
        saved = self.get_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER) or {}
        dirty = getattr(self, "_hmb_manual_reference_dirty", {})
        missing = {key: path for key, path in selected.items() if key not in saved and key not in dirty}
        if missing:
            self._hmb_manual_reference_dirty = {**dirty, **missing}
            self._hmb_manual_reference_revision = getattr(self, "_hmb_manual_reference_revision", 0) + 1
        revision = getattr(self, "_hmb_manual_reference_revision", 0)
        while getattr(self, "_hmb_manual_reference_dirty", {}):
            await asyncio.shield(asyncio.wrap_future(self._schedule_manual_reference_check()))
            if getattr(self, "_hmb_node_deleted", False):
                raise ValueError("The Generator was closed during local reference verification.")
            if revision != self._hmb_manual_reference_revision:
                raise ValueError("The selected references changed during verification. Run with the current selection.")
            raise_failed_selection()

    def _include_manual_reference_content(self, authored: str, selected: dict[str, str]) -> str:
        saved = self.get_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER) or {}
        hashes = {key: saved[key] for key in selected if key in saved}
        return _web_rerender_digest([authored, hashes]) if hashes and authored else authored

    def _render_authoring_digest(self, *, draft_action: str | None = None) -> str:
        """Fingerprint the current authoring and selected Shot without reading media or running a node."""
        try:
            if self._manual_reference_unverified():
                return ""
            digest = self._read_render_authoring_digest(draft_action=draft_action)
            if self.get_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER) and self._draft_only_mode():
                return self._include_manual_reference_content(digest, self._selected_manual_reference_paths())
            return digest
        except (ValueError, RuntimeError, TypeError, KeyError, AttributeError):
            # Old workflows and unhydrated retained nodes can have unsupported
            # display values. Only a trustworthy comparison may lock a control.
            return ""

    def _read_render_authoring_digest(self, *, draft_action: str | None) -> str:
        values = {name: self.get_parameter_value(name) for name in _RENDER_AUTHORING_FIELDS}
        if draft_action is not None:
            values["draft_action"] = draft_action
        identity = self._shot_identity()
        values["shot"] = [identity.get("channel_uuid"), identity.get("shot_uuid")]
        if identity.get("shot_uuid"):
            agent = self._manual_agent_prompt_source()
            read = getattr(agent, "_hmb_render_input_preview", None)
            if callable(read):
                preview = read(channel_uuid=identity["channel_uuid"], shot_uuid=identity["shot_uuid"])
                if not preview:
                    return ""
                values["agent_inputs"] = preview
            # Read the selected row only. Another Shot's edits and catalog
            # revision changes do not invalidate a completed render.
            for port in (SHOT_ASSET_INPUT_PARAMETER, SHOT_PICKER_INPUT_PARAMETER, SHOT_FINISH_LOOK_INPUT_PARAMETER, SHOT_SOUND_INPUT_PARAMETER):
                snapshot = self.get_parameter_value(port)
                if port == SHOT_ASSET_INPUT_PARAMETER and ((isinstance(snapshot, str) and snapshot)
                        or (isinstance(snapshot, dict) and snapshot.get("schema") == "hmb-shot-asset-dependency")):
                    publisher = self._exact_incoming_source(port, "SHOT_ASSET_OUT")
                    digest = publisher._hmb_render_shot_media_digest(snapshot, channel_uuid=identity["channel_uuid"],
                                                                     shot_uuid=identity["shot_uuid"])
                    if not digest:
                        return ""
                    values[port] = digest
                    continue
                if isinstance(snapshot, dict) and snapshot.get("channel_uuid") == identity["channel_uuid"]:
                    row = next((item for item in snapshot.get("shots", ()) if isinstance(item, dict)
                        and item.get("shot_uuid") == identity["shot_uuid"]), None)
                    if row is not None:
                        values[port] = {key: val for key, val in row.items() if key not in {"revision", "number", "name"}}
                        selected = set(row.get("selected_source_uids") or ())
                        if selected:
                            records = snapshot.get("ordered_assets") or snapshot.get("ordered_videos") or ()
                            values[port]["selected_media"] = {
                                record["source_uid"]: record.get("metadata", {}) for record in records
                                if isinstance(record, dict) and record.get("source_uid") in selected
                            }
                            media = snapshot.get("media_by_source_uid") or {}
                            values[port]["selected_references"] = {uid: media.get(uid) for uid in selected}
        return _web_rerender_digest(values)

    def _matches_render_digest(self, saved: Any, *, draft_action: str | None = None) -> bool:
        if not saved:
            return False
        return saved == self._render_authoring_digest(draft_action=draft_action)

    def _received_render_digest(self) -> str:
        records = self.get_parameter_value(COMPLETED_RENDER_INPUTS_PARAMETER)
        return records.get(self._draft_source_key(), "") if isinstance(records, dict) and records else ""

    def _has_saved_render_authoring(self) -> bool:
        """Refresh controls even when a reopened workflow has only a Draft receipt."""
        if (self.get_parameter_value(COMPLETED_RENDER_INPUTS_PARAMETER)
                or self.get_parameter_value(_my_box_node.CHECKPOINT_PARAMETER)
                or self.get_parameter_value(DRAFT_SOURCE_PARAMETER)):
            return True
        drafts = self.get_parameter_value(DRAFT_SOURCES_PARAMETER)
        if isinstance(drafts, dict) and drafts.get("sources"):
            return True
        checkpoint = self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER)
        return isinstance(checkpoint, dict) and bool(
            checkpoint.get("render_input_sha256") or checkpoint.get("draft_source"))

    def _matching_completed_render(self, draft_source: dict[str, Any] | None = None) -> bool:
        if getattr(self, "_web_owner", None) is not None or self.get_parameter_value("resume_generation_id"):
            return False
        draft = self._draft_source_record() if draft_source is None else draft_source
        hashes = {item for item in (self._received_render_digest(), draft.get("render_input_sha256")) if isinstance(item, str) and item}
        if not hashes:
            return False
        return self._render_authoring_digest() in hashes

    def _remember_completed_render(self, checkpoint: dict[str, Any]) -> None:
        digest = checkpoint.get("render_input_sha256")
        if not digest or checkpoint.get("draft_action") == DRAFT_ACTION_FINAL or getattr(self, "_web_owner", None) is not None:
            return
        history = self.get_parameter_value(COMPLETED_RENDER_INPUTS_PARAMETER)
        records = dict(history) if isinstance(history, dict) else {}
        origin = {"generation_origin": checkpoint.get("generation_origin") or {}}
        records[self._draft_source_key(origin)] = digest
        self.set_parameter_value(COMPLETED_RENDER_INPUTS_PARAMETER, dict(list(records.items())[-64:]), emit_change=False)

    def _store_draft_source(self, value: dict[str, Any]) -> None:
        # Web-created Drafts belong to their server operation journal. Never
        # publish them as native one-use Final sources on the retained node.
        if getattr(self, "_web_owner", None) is not None:
            return
        source = _seedance_draft_source_value(value)
        if not source:
            raise ValueError("The completed Draft source record is invalid.")
        raw = self.get_parameter_value(DRAFT_SOURCES_PARAMETER)
        records = dict(raw.get("sources", {})) if isinstance(raw, dict) and isinstance(raw.get("sources"), dict) else {}
        records[self._draft_source_key(source)] = source
        # Five production Shots plus Only; bounded even after channel changes.
        records = dict(list(records.items())[-64:])
        self.set_parameter_value(DRAFT_SOURCES_PARAMETER, {"version": 1, "sources": records}, emit_change=False)
        if not source.get("generation_origin"):
            self.set_parameter_value(DRAFT_SOURCE_PARAMETER, source, emit_change=False)

    def _active_draft_final_context(self) -> dict[str, Any] | None:
        context = getattr(self, "_hmb_draft_final_context", None)
        try:
            own_task = asyncio.current_task() is getattr(self, "_hmb_draft_finalize_task", None)
        except RuntimeError:
            own_task = False
        # Blocking submission helpers execute in a worker thread; their source
        # is separately fenced by _submission_start_is_authorized.
        return context if isinstance(context, dict) and own_task else None

    def _draft_source_record(self) -> dict[str, Any]:
        if getattr(self, "_web_owner", None) is not None:
            return {}
        raw = self.get_parameter_value(DRAFT_SOURCES_PARAMETER)
        records = raw.get("sources", {}) if isinstance(raw, dict) else {}
        source = _seedance_draft_source_value(records.get(self._draft_source_key())) if isinstance(records, dict) else {}
        if not source and self._draft_only_mode():
            source = _seedance_draft_source_value(self.get_parameter_value(DRAFT_SOURCE_PARAMETER))
            if source.get("generation_origin"):
                source = {}
        recovered = _seedance_draft_source_value(self._generation_recovery_state().get("draft_source"))
        if recovered and (not recovered.get("generation_origin") and self._draft_only_mode()
                          or recovered.get("generation_origin") and self._draft_source_key(recovered) == self._draft_source_key()):
            if not source or (source["draft_job_id"] == recovered["draft_job_id"] and recovered.get("final_request_id")):
                if source.get("draft_job_id") == recovered["draft_job_id"]:
                    if source.get("final_jobs") or recovered.get("final_jobs"):
                        if any(key in recovered.get("final_jobs", {}) and recovered["final_jobs"][key] != job
                               for key, job in source.get("final_jobs", {}).items()):
                            return {}
                        recovered["final_jobs"] = {**source.get("final_jobs", {}), **recovered.get("final_jobs", {})}
                    if source.get("final_job_id") and source.get("final_resolution") == recovered.get("final_resolution"):
                        recovered.setdefault("final_job_id", source["final_job_id"])
                source = recovered
        return source

    def _remember_restored_draft_picker(self, parameter: str, value: Any) -> None:
        if not isinstance(value, dict):
            return
        if parameter == DRAFT_SOURCES_PARAMETER:
            sources = value.get("sources")
            records = sources.values() if isinstance(sources, dict) else ()
        else:
            records = (value.get("draft_source") if parameter == SEEDANCE_RECOVERY_PARAMETER else value,)
        drafts = [record for item in records if (record := _seedance_draft_source_value(item))
                  and record.get("source_bindings", {}).get("video_picker") and record.get("render_input_sha256")]
        if not drafts:
            return
        try:
            picker = self._exact_incoming_source(SHOT_PICKER_INPUT_PARAMETER, "SHOT_PICKER_OUT", required=False)
        except (ValueError, RuntimeError):
            return
        publisher = _seedance_uuid_text(getattr(picker, "_hmb_picker_publisher_uuid", ""))
        if publisher:
            if not hasattr(self, "_hmb_restored_draft_pickers"):
                self._hmb_restored_draft_pickers = {}
            for record in drafts:
                self._hmb_restored_draft_pickers.setdefault(record["draft_job_id"], publisher)

    def _validate_draft_shot_binding(self, source: dict[str, Any]) -> None:
        origin = source.get("generation_origin") or {}
        current = self._shot_identity()
        if (source.get("owner_id") != self._draft_owner_id()
                or (origin.get("channel_uuid"), origin.get("shot_uuid")) !=
                (current.get("channel_uuid"), current.get("shot_uuid"))):
            raise ValueError("This Draft belongs to a different Generator or Shot.")
        catalog = _seedance_widget_catalog(getattr(self, "_hmb_shot_catalog_snapshot", None))
        if (not catalog or catalog["channel_uuid"] != origin["channel_uuid"]
                or not any(item["shot_uuid"] == origin["shot_uuid"] for item in catalog["shots"])):
            raise ValueError("The Draft Shot was deleted or its channel is unavailable.")
        bindings: dict[str, str] = {}
        for parameter, port, kind in ((SHOT_ASSET_INPUT_PARAMETER, "SHOT_ASSET_OUT", "image_asset"),
                                      (SHOT_PICKER_INPUT_PARAMETER, "SHOT_PICKER_OUT", "video_picker")):
            node = self._exact_incoming_source(parameter, port, required=False)
            if node is None:
                continue
            if getattr(node, "_hmb_node_deleted", False):
                raise ValueError("The Draft Shot source was deleted.")
            subscription = self._direct_source_subscription(node, kind)
            if subscription.get("channel_uuid") != origin["channel_uuid"]:
                raise ValueError("The Draft Shot source was rebound to another channel.")
            snapshot_api = getattr(node, "_hmb_shot_routing_catalog" if kind == "image_asset" else "_hmb_shot_routing_snapshot", None)
            if not callable(snapshot_api):
                raise ValueError("The Draft Shot source identity is unavailable.")
            snapshot = snapshot_api() if kind == "image_asset" else snapshot_api(origin["channel_uuid"], validate_media=False)
            if (not isinstance(snapshot, dict) or snapshot.get("channel_uuid") != origin["channel_uuid"]
                    or not any(isinstance(item, dict) and item.get("shot_uuid") == origin["shot_uuid"]
                               for item in snapshot.get("shots", []))):
                raise ValueError("The completed Draft Shot is missing from its source.")
            publisher = _seedance_uuid_text(snapshot.get("publisher_instance_uuid"))
            if not publisher:
                raise ValueError("The Draft source publisher identity is unavailable.")
            bindings[kind] = publisher
        if not bindings:
            raise ValueError("The Draft Shot source is disconnected.")
        saved = source.get("source_bindings") or {}
        if bindings != saved and not self._matches_reopened_draft_picker(source, bindings, saved):
            raise ValueError("The Draft Shot source publisher was replaced or disconnected.")
        project = self._hmb_generation_project()
        if any(project.get(key) != source.get(key) for key in ("project_id", "project_name")):
            raise ValueError("The selected project does not match the completed Draft.")

    def _matches_reopened_draft_picker(self, source: dict[str, Any], bindings: dict[str, str],
                                      saved: dict[str, str]) -> bool:
        # Picker's publisher UUID is per runtime. A saved receipt can retain
        # its original UUID only when the exact edge restored with the graph
        # still supplies this Shot and the original render authoring matches.
        picker = bindings.get("video_picker")
        if (not picker or not saved.get("video_picker") or {**saved, "video_picker": picker} != bindings
                or getattr(self, "_hmb_restored_draft_pickers", {}).get(source["draft_job_id"]) != picker):
            return False
        origin = source["generation_origin"]
        snapshot = self.get_parameter_value(SHOT_PICKER_INPUT_PARAMETER)
        if (isinstance(snapshot, dict) and snapshot.get("publisher_instance_uuid") == picker
                and snapshot.get("channel_uuid") == origin["channel_uuid"]
                and any(isinstance(row, dict) and row.get("shot_uuid") == origin["shot_uuid"]
                        for row in snapshot.get("shots", ()))):
            return True  # The exact Picker Shot contributes to the verified authoring digest.
        # Managed workflows can leave the native Generator input empty. In
        # that graph the same Picker contributes through Prompt's fingerprint.
        agent = self._manual_agent_prompt_source()
        owner = getattr(agent, "_hmb_prompt_display_owner", None)
        prompt = owner() if callable(owner) else None
        prompt_sources = getattr(prompt, "_hmb_connected_source_nodes", {})
        return any(getattr(prompt_sources.get(port), "_hmb_picker_publisher_uuid", None) == picker
                   for port in (SHOT_PICKER_INPUT_PARAMETER, "PICKER_IN"))

    def _draft_final_status_identity(self, source: dict[str, Any]) -> tuple[str, ...]:
        bridge = self._get_broker_bridge(server_url=source["broker_server_url"])
        if bridge.server_url != source["broker_server_url"]:
            raise _BrokerProtocolError("The Draft status Broker origin changed.")
        credential = bridge._load_access_token()
        if not credential:
            raise _BrokerAuthenticationError("Connect to the original Broker to check this Draft.")
        return (source["broker_server_url"], source["project_id"], source["project_name"],
                source["draft_job_id"], hashlib.sha256(credential.encode("utf-8")).hexdigest())

    def _apply_draft_final_server_state(self, source: dict[str, Any], identity: tuple[str, ...],
                                      state: dict[str, Any]) -> bool:
        current = self._draft_source_record()
        if (not self._runtime_node_is_live(require_registered=True)
                or any(current.get(key) != source.get(key) for key in
                       ("draft_job_id", "broker_server_url", "project_id", "project_name"))
                or self._draft_final_status_identity(source) != identity):
            return False
        previous = getattr(self, "_hmb_draft_final_status_cache", {})
        owner_user_id = None
        if previous.get("identity") == identity:
            old_state = previous.get("value", {})
            owner_user_id = previous.get("owner_user_id") or old_state.get("owner_user_id")
            if owner_user_id and state.get("owner_user_id") not in (None, owner_user_id):
                raise _BrokerProtocolError("The authenticated Draft owner changed during status reconciliation.")
            # Never turn a known child or consumed Final into a new intent on
            # a delayed available/expired projection or transient GET error.
            if state.get("finals_by_resolution"):
                for target, row in state["finals_by_resolution"].items():
                    old = old_state.get("finals_by_resolution", {}).get(target, {})
                    if old.get("child_task_id") and (row.get("child_task_id") != old["child_task_id"]
                            or old.get("state") == "completed" and row["state"] != "completed"):
                        raise _BrokerProtocolError("The Broker returned conflicting Final child records.")
            elif old_state.get("finals_by_resolution"):
                if state.get("state") != "unknown" or state.get("idempotency_key"):
                    raise _BrokerProtocolError("The Broker no longer confirms the Draft Final resolutions.")
                # Keep each known child across an unsuccessful GET and retry
                # the pair. A previous 1080p completion alone cannot settle it.
                rows = {target: dict(row) for target, row in old_state["finals_by_resolution"].items()}
                for row in rows.values():
                    if row["state"] not in _DRAFT_FINAL_HIDDEN_STATES:
                        row.update(state="unknown", eligible=False, consumed=None)
                state = {**state, "finals_by_resolution": rows}
            elif old_state.get("consumed") is True and state.get("consumed") is not True:
                state = {**old_state, "state": "unknown" if old_state.get("state") not in
                         _DRAFT_FINAL_HIDDEN_STATES else old_state["state"], "eligible": False}
                state.pop("finals_by_resolution", None)
            elif old_state.get("child_task_id") and not state.get("child_task_id"):
                state = {**state, "state": "unknown", "consumed": None, "child_task_id": old_state["child_task_id"],
                         "child_status": old_state.get("child_status"), "eligible": False}
        child = state.get("child_task_id")
        if state.get("finals_by_resolution") and state.get("idempotency_key"):
            scoped = state["finals_by_resolution"]
            jobs = dict(current.get("final_jobs", {}))
            last_child = current.get("final_job_id")
            last_target = current.get("final_resolution")
            if last_child and ((last_target and scoped[last_target]["child_task_id"] != last_child)
                    or not any(row["child_task_id"] == last_child for row in scoped.values())):
                raise _BrokerProtocolError("The Broker did not confirm the previous Final child for this Draft.")
            for target, row in scoped.items():
                if target in jobs and (jobs[target] != row["child_task_id"] or row["state"] != "completed"):
                    raise _BrokerProtocolError("The Broker did not confirm the saved Final at this resolution.")
                if row["state"] == "completed":
                    jobs[target] = row["child_task_id"]
            if jobs != current.get("final_jobs", {}):
                self._store_draft_source({**current, "final_jobs": jobs})
        elif child:
            record = self._draft_source_record()
            if (record.get("draft_job_id") == source["draft_job_id"] and not record.get("final_job_id")
                    and record.get("final_request_id", "") in ("", _seedance_draft_final_request_id(source["draft_job_id"]))):
                self._store_draft_source({**record, "final_job_id": child})
        self._hmb_draft_final_status_cache = {"identity": identity, "value": deepcopy(state),
            "owner_user_id": owner_user_id or state.get("owner_user_id"), "received_at": time.monotonic()}
        return True

    async def _query_draft_final_server_state(self, source: dict[str, Any], *, bridge: Any = None) -> dict[str, Any]:
        identity = self._draft_final_status_identity(source)
        if bridge is None:
            bridge = self._get_broker_bridge(server_url=source["broker_server_url"])
        try:
            state = await asyncio.wait_for(asyncio.to_thread(bridge.get_draft_final_state, source, timeout=5.0), 7.0)
            if not self._apply_draft_final_server_state(source, identity, state):
                raise _BrokerProtocolError("The Draft or Broker account changed while checking Final status.")
        except Exception as exc:
            with suppress(Exception):
                self._apply_draft_final_server_state(source, identity, {"state": "unknown", "eligible": False,
                    "consumed": None, "source_task_id": source["draft_job_id"], "child_task_id": None,
                    "status_reason": _draft_final_lookup_reason(exc)})
            raise
        return deepcopy(self._hmb_draft_final_status_cache["value"])

    def _schedule_draft_final_status_sync(self, source: dict[str, Any], identity: tuple[str, ...]) -> bool:
        if getattr(self, "_web_owner", None) is not None:
            return False
        owner = getattr(self, "workflow", None)
        if owner is not None:
            if (owner.closed or getattr(self, "_hmb_node_deleted", False)
                    or owner.objects.get(self.name) is not self):
                return False
        elif not self._runtime_node_is_live(require_registered=True):
            return False
        future = getattr(self, "_hmb_draft_final_status_future", None)
        if future is not None and not future.done():
            if getattr(self, "_hmb_draft_final_status_scope", ()) == identity:
                return True
            future.cancel()
        try:
            manager = owner.engine.event_manager if owner is not None else GriptapeNodes.EventManager()
            loop = manager.event_loop
            if loop is None or not loop.is_running():
                return False
            # A retained widget callback may run with no workflow bound. The
            # polling task inherits the source's workflow on the owning loop.
            with self._draft_workflow_context():
                task = self._poll_draft_final_server_state(deepcopy(source), identity)
                try:
                    self._hmb_draft_final_status_future = asyncio.run_coroutine_threadsafe(task, loop)
                except RuntimeError:
                    task.close()
                    raise
                self._hmb_draft_final_status_scope = identity
            return True
        except (RuntimeError, AttributeError):
            return False

    async def _poll_draft_final_server_state(self, source: dict[str, Any], identity: tuple[str, ...]) -> None:
        task = asyncio.current_task()
        while self._runtime_node_is_live(require_registered=True) and not task.cancelling():
            try:
                if (self._draft_source_record().get("draft_job_id") != source["draft_job_id"]
                        or self._draft_final_status_identity(source) != identity
                        or source.get("render_input_sha256") and not self._matches_render_digest(source["render_input_sha256"])):
                    return
                state = await self._query_draft_final_server_state(source)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                state = {"state": "unknown", "eligible": False, "consumed": None,
                         "source_task_id": source["draft_job_id"], "child_task_id": None,
                         "status_reason": _draft_final_lookup_reason(exc)}
                with suppress(Exception):
                    if not self._apply_draft_final_server_state(source, identity, state):
                        return
            # A completed lookup can race cancellation of asyncio.wait_for
            # on older supported engines. Never re-arm a cancelled poller.
            if task.cancelling():
                return
            with suppress(Exception):
                self._sync_seedance_shot_widget(emit_change=True)
            if _draft_final_settled(state):
                return
            if state.get("state") == "unknown":
                wake = (source["draft_job_id"], asyncio.get_running_loop(), asyncio.Event())
                self._hmb_draft_final_status_wake = wake
                try:
                    with suppress(TimeoutError):
                        await asyncio.wait_for(wake[2].wait(), timeout=_DRAFT_FINAL_SYNC_SECONDS)
                finally:
                    if self._hmb_draft_final_status_wake is wake:
                        self._hmb_draft_final_status_wake = None
            else:
                await asyncio.sleep(_DRAFT_FINAL_SYNC_SECONDS)

    def _draft_final_server_snapshot(self, source: dict[str, Any]) -> dict[str, Any]:
        try:
            identity = self._draft_final_status_identity(source)
        except Exception as exc:
            return {"state": "unavailable", "eligible": False, "child_task_id": None,
                    "status_reason": _draft_final_lookup_reason(exc)}
        cached = getattr(self, "_hmb_draft_final_status_cache", {})
        if cached.get("identity") == identity and _draft_final_settled(cached.get("value", {})):
            return deepcopy(cached["value"])
        scheduled = self._schedule_draft_final_status_sync(source, identity)
        if cached.get("identity") == identity:
            value = cached.get("value", {})
            if time.monotonic() - cached.get("received_at", 0) <= _DRAFT_FINAL_SYNC_SECONDS + 5:
                return deepcopy(value)
        if scheduled is False:
            return {"state": "unavailable", "eligible": False, "child_task_id": None,
                    "status_reason": "Griptape 엔진에서 이 Draft의 상태 조회를 시작할 수 없습니다. 엔진 연결 후 다시 조회하세요."}
        return {"state": "checking", "eligible": False, "child_task_id": None}

    def _bound_draft_final_source(self, source: dict[str, Any] | None = None) -> dict[str, Any]:
        model = str(self.get_parameter_value("model_id") or "")
        if MODEL_ID_ALIASES.get(model, model) != SEEDANCE_2_5_MODEL_ID:
            raise ValueError("Draft finalization requires Seedance 2.5.")
        record = _seedance_draft_source_value(source if source is not None else self._draft_source_record())
        if not record:
            raise ValueError("Complete a Draft for this Shot before finalizing.")
        if self._manual_reference_unverified():
            raise ValueError("Verify the selected local references before finalizing.")
        if record.get("render_input_sha256") and not self._matches_render_digest(record["render_input_sha256"]):
            raise ValueError("Restore the completed Draft's original inputs and settings before finalizing.")
        if record.get("owner_id") and record["owner_id"] != self._draft_owner_id():
            raise ValueError("This Draft belongs to a different Generator.")
        if record.get("generation_origin"):
            self._validate_draft_shot_binding(record)
        elif not self._draft_only_mode():
            raise ValueError("This Draft has no verified Shot identity.")
        else:
            try:
                project = self._hmb_generation_project()
            except _ProjectSelectionRequired:
                project = {}  # A legacy Only Final retains its original project.
            if project and any(project.get(key) != record[key] for key in ("project_id", "project_name")):
                raise ValueError("The selected Only project does not match the completed Draft.")
        # Legacy Only records retain their original Broker; a Shot must still
        # be bound to the same configured production endpoint.
        if record.get("generation_origin") and record["broker_server_url"] != self._selected_broker_server_url():
            raise ValueError("The selected Broker does not match the completed Draft.")
        return record

    @staticmethod
    def _require_open_draft_final(record: dict[str, Any], *, allow_reserved: bool = False, resolution: str | None = None,
                                  expires_at: int | None = None) -> None:
        created = record.get("created_at_ms")
        now_ms = int(time.time() * 1000)
        explicit_expiry = expires_at if expires_at is not None else record.get("expires_at")
        expiration_ms = None
        if type(explicit_expiry) is int and explicit_expiry > 0:
            expiration_ms = explicit_expiry * 1000
        elif record.get("broker_expiry_required"):
            raise ValueError("Check the original Draft expiration on the Broker before finalizing.")
        elif created is not None:
            expiration_ms = created + record.get("draft_reuse_window_seconds", DRAFT_SOURCE_TTL_MS // 1000) * 1000
        if (created is not None and created > now_ms) or (expiration_ms is not None and now_ms >= expiration_ms):
            raise ValueError("This Draft has expired. Create a new 480p Draft.")
        previous_target = record.get("final_resolution")
        jobs = record.get("final_jobs", {})
        last_child = record.get("final_job_id") or jobs.get(previous_target)
        if last_child and not previous_target:
            previous_target = next((target for target, child in jobs.items() if child == last_child), None)
        other_child = resolution is not None and previous_target in DRAFT_FINAL_RESOLUTIONS and last_child and resolution != previous_target
        if ((record.get("final_jobs") and resolution is None) or resolution in record.get("final_jobs", {})
                or not other_child and (record.get("final_job_id") or (record.get("final_request_id") and not allow_reserved))):
            raise ValueError("This Draft already has a Final request. Use Refresh / Retrieve Result for that task.")

    def _validated_draft_final_source(self, source: dict[str, Any] | None = None, *, allow_reserved: bool = False, resolution: str | None = None) -> dict[str, Any]:
        record = self._bound_draft_final_source(source)
        cached = getattr(self, "_hmb_draft_final_status_cache", {})
        expires_at = None
        if cached.get("value", {}).get("expires_at") is not None and cached.get("identity") == self._draft_final_status_identity(record):
            expires_at = cached["value"]["expires_at"]
        self._require_open_draft_final(record, allow_reserved=allow_reserved, resolution=resolution, expires_at=expires_at)
        return deepcopy(record)

    def _draft_ui_state(self) -> dict[str, Any]:
        if self._uses_managed_seedance():
            return _seedance_draft_ui_value()
        if _my_box_node.is_selected(self):
            return self._hmb_my_box_controller().draft_ui_state()
        model = str(self.get_parameter_value("model_id") or "")
        supported = bool(model not in RETIRED_SEEDANCE_MODEL_VALUES
                         and not getattr(self, "_hmb_retired_model_migration_pending", False)
                         and MODEL_ID_ALIASES.get(model, model) == SEEDANCE_2_5_MODEL_ID
                         and self._draft_mode_supported())
        resolution = str(self.get_parameter_value("resolution") or "")
        action = self.get_parameter_value("draft_action") or DRAFT_ACTION_OFF
        source = self._draft_source_record() if supported else {}
        verifying = self._manual_reference_unverified()
        received_digest = self._received_render_digest()
        draft_digest = source.get("render_input_sha256")
        checkpoint = self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER) or {}
        if not isinstance(checkpoint, dict) or not checkpoint.get("task_id") or self._draft_source_key(checkpoint) != self._draft_source_key():
            checkpoint = {}
        task_digest = checkpoint.get("render_input_sha256") if checkpoint.get("stage") == "local_succeeded" else ""
        current = self._render_authoring_digest() if not verifying and (received_digest or draft_digest or task_digest) else ""
        resume_id = str(self.get_parameter_value("resume_generation_id") or "").strip()
        native_input = getattr(self, "_web_owner", None) is None and not resume_id
        run_locked = bool(native_input and current and current in (received_digest, draft_digest)
                          and (not checkpoint or checkpoint.get("stage") == "local_succeeded"))
        # A reusable Draft alone can lock Run. A new task in this Shot supersedes
        # the previous video receipt until its own video has arrived.
        if checkpoint:
            render_completed = bool(current and current == task_digest and checkpoint.get("stage") == "local_succeeded"
                                    and checkpoint.get("task_identity") == "broker_task"
                                    and checkpoint.get("status") in BROKER_SUCCESS_STATUSES)
        else:
            render_completed = bool(current and current == received_digest)
        if verifying or (draft_digest and current != draft_digest):
            source = {}
        busy = bool(self._generation_run_active.is_set() or self._generation_refresh_running
                    or getattr(self, "_hmb_draft_finalize_pending", False))
        active_action = getattr(self, "_hmb_active_draft_action", DRAFT_ACTION_OFF) if busy else DRAFT_ACTION_OFF
        if self._hmb_draft_finalize_pending or isinstance(getattr(self, "_hmb_draft_final_context", None), dict):
            active_action = DRAFT_ACTION_FINAL
        final_busy = bool(busy and supported and active_action == DRAFT_ACTION_FINAL)
        final_available = False
        reason = ""
        final_state = "unavailable"
        final_task_id = ""
        source_completed = False
        target_states = None
        if supported and source:
            server = self._draft_final_server_snapshot(source)
            final_state = str(server.get("state") or "unknown")
            final_task_id = str(server.get("child_task_id") or source.get("final_job_id") or "")
            try:
                self._bound_draft_final_source(source)
                source_completed = (final_state not in {"source_pending", "not_draft"}
                    and (source.get("completed") is True or final_state in {"available", "reserved", "running", "completed", "consumed"}))
                self._require_open_draft_final(source, expires_at=server.get("expires_at"))
                final_available = not busy and final_state == "available" and server.get("eligible") is True
            except (ValueError, RuntimeError) as exc:
                reason = str(exc)
                if final_task_id and final_state in {"reserved", "running", "completed", "consumed", "unknown"}:
                    reason = "기존 Final 작업이 있습니다. Refresh / Retrieve Result로 같은 작업을 조회하세요."
                elif source.get("final_job_id") and final_state in {"available", "checking", "unavailable"}:
                    final_state = "consumed"
                elif source.get("final_request_id") and final_state in {"available", "checking", "unavailable"}:
                    final_state = "unknown"
                elif "expired" in reason.lower() and not final_task_id:
                    final_state = "expired"
            if not final_available and not reason:
                reason = server.get("status_reason") or {"checking": "Final 상태를 확인하고 있습니다.",
                    "reserved": "이 Draft의 Final 요청이 접수되었습니다. 웹에서 같은 Task를 확인하세요.",
                    "running": "이 Draft의 Final이 처리 중입니다. 웹에서 같은 Task를 확인하세요.",
                    "unknown": "Final 상태를 확인할 수 없습니다. 새 렌더 대신 기존 Task를 조회하세요.",
                    "source_pending": "Draft가 완료된 뒤 Final을 사용할 수 있습니다.",
                    "unavailable": "원래 Broker에 연결해 Final 상태를 확인하세요."}.get(final_state, "")
            if source_completed and server.get("finals_by_resolution"):
                target_states = {}
                for target, row in server["finals_by_resolution"].items():
                    target_states[target] = row["state"]
                    if row["state"] == "available":
                        try:
                            self._require_open_draft_final(source, resolution=target, expires_at=row.get("expires_at"))
                            if not _draft_final_target_state(server, target):
                                target_states[target] = "unknown"
                        except ValueError:
                            target_states[target] = "completed" if target in source.get("final_jobs", {}) else "unknown"
                final_available = not busy and "available" in target_states.values()
                if final_available:
                    reason = ""
        elif supported:
            reason = "Complete a 480p Draft to enable Final."
        pending = getattr(self, "_hmb_draft_pending_source", {}) or {}
        selected_final = source.get("final_resolution") if source_completed else None
        if final_busy and source_completed and pending.get("draft_job_id") == source["draft_job_id"]:
            selected_final = pending.get("final_resolution") or selected_final
        return _seedance_draft_ui_value({"visible": supported and (resolution == "480p" or bool(source)),
            "render_completed": render_completed and not verifying and not busy
                and (not resume_id or resume_id == checkpoint.get("task_id")),
            "run_locked": (run_locked or (verifying and native_input and bool(received_digest or draft_digest or task_digest)
                and not self._generation_recovery_blocks_new_submission())) and not busy,
            "action": action if supported else DRAFT_ACTION_OFF,
            "preview_available": supported and resolution == "480p" and not busy,
            "final_available": final_available, "job_id": source.get("draft_job_id", ""),
            "effective_resolution": (selected_final or "1080p") if final_busy or action == DRAFT_ACTION_FINAL else "480p" if action == DRAFT_ACTION_PREVIEW and supported else resolution,
            "source_completed": source_completed, "final_resolution": selected_final,
            **({"finals_by_resolution": target_states} if target_states is not None else {}),
            "busy": busy, "final_busy": final_busy, "active_action": active_action,
            "cancel_available": bool(self._hmb_draft_finalize_pending and self._active_draft_job_id()),
            "active_job_id": self._active_draft_job_id(), "reason": "Generator is busy." if busy else reason,
            "final_state": final_state, "final_visible": bool(source) and (final_available or final_state not in _DRAFT_FINAL_HIDDEN_STATES)
                and (not busy or final_busy),
            "final_task_id": final_task_id})

    def _draft_final_requested(self) -> bool:
        if isinstance(getattr(self, "_hmb_draft_final_context", None), dict):
            return True
        model = str(self.get_parameter_value("model_id") or "")
        return bool(self.get_parameter_value("draft_action") == DRAFT_ACTION_FINAL
                    and model not in RETIRED_SEEDANCE_MODEL_VALUES
                    and MODEL_ID_ALIASES.get(model, model) == SEEDANCE_2_5_MODEL_ID
                    and self._draft_mode_supported())

    @staticmethod
    def _validate_draft_parameters(params: dict[str, Any]) -> str:
        action = params.get("draft_action", DRAFT_ACTION_OFF)
        if action not in DRAFT_ACTION_CHOICES:
            raise ValueError("Unsupported Draft action.")
        if action == DRAFT_ACTION_OFF:
            return action
        if params.get("model_id") != SEEDANCE_2_5_MODEL_ID or not (params.get("_hmb_draft_only") is True or params.get("_hmb_draft_supported") is True):
            raise ValueError("Draft requires Seedance 2.5 in Only or a verified Shot.")
        resolutions = ("480p",) if action == DRAFT_ACTION_PREVIEW else DRAFT_FINAL_RESOLUTIONS
        if (params.get("resolution") not in resolutions or params.get("output_format") not in OUTPUT_FORMAT_CHOICES
                or (params.get("return_last_frame") is not False
                    and not (params.get("_hmb_stock_draft_output") is True and params.get("return_last_frame") is True))):
            raise ValueError("Draft uses a 480p preview or 1080p / 4K Final in MOV or legacy MP4, without last-frame output.")
        if action == DRAFT_ACTION_FINAL and re.fullmatch(r"job-[0-9a-f]{32}", params.get("draft_job_id", "")) is None:
            raise ValueError("Finalize Draft requires a completed LOCAL Broker Draft job ID (job-...).")
        return action

    def _only_reference_image_loader(self, params: dict[str, Any], slot: int, source: str,
                                    ports: tuple[str, ...] = ("image", "path")) -> tuple | None:
        """Prove the exact same-Flow Standard Load Image edge for a populated slot."""
        if (params.get("_hmb_generation_mode") != "only"
                or TASK_INPUT_MODES.get(params.get(TASK_PARAMETER)) != INPUT_MODE_MULTIMODAL_REFERENCES
                or getattr(self, "_web_owner", None) is not None):
            return None
        from griptape_nodes.node_library.library_registry import LibraryRegistry

        try:
            image_list = self.get_parameter_by_name("reference_images")
            populated = [child.name for child in image_list.get_child_parameters()
                         if self._has_reference_value(self.get_parameter_value(child.name))]
            child_name = populated[slot - 1]
            if str(self._coerce_reference_value(self.get_parameter_value(child_name))) != source:
                return None
            native_loader = LibraryRegistry.get_library("Griptape Nodes Library").get_node_class("LoadImage")
            flow_name, nodes = _shot_routing._same_flow_nodes(self)
            for port in ports:
                try:
                    loader = self._exact_incoming_source(child_name, port, required=False)
                except RuntimeError:
                    continue
                if flow_name and loader in nodes and type(loader) is native_loader:
                    return child_name, port, loader, nodes
                break
        except (AttributeError, IndexError, KeyError, OSError, RuntimeError, ValueError):
            pass
        return None

    def _only_resolved_loader_image(self, reference: str) -> Path:
        from HMBImageAssetLibrary import resolve_render_import

        filename = Path(resolve_render_import(reference, workflow=getattr(self, "workflow", None)))
        if not filename.is_absolute():
            raise ValueError("Load Image must point to a readable image file.")
        return filename.resolve(strict=True)

    def _only_saved_workflow_source_folder(self) -> Path | None:
        """Use the file registered for this node's workflow, never the selected tab."""
        workflow = getattr(self, "workflow", None)
        if workflow is None:
            return None
        try:
            saved = workflow.engine.workflow_registry.get(workflow.workflow_id).absolute_path
            if saved is not None and saved.is_absolute() and saved.suffix.lower() == ".py" and saved.is_file():
                return saved.parent.resolve(strict=True) / "source"
        except (AttributeError, KeyError, OSError, RuntimeError, ValueError):
            pass
        return None

    def _only_saved_loader_source(self, authored: str, references: set[str]) -> tuple[Path, str] | None:
        """Resolve a saved workspace selection without searching outside its exact source name."""
        matched = re.fullmatch(r"\{project_dir\}/staticfiles/([^/:]+)", authored.replace("\\", "/"))
        if not matched or Path(matched[1]).suffix.lower() not in IMAGE_MIME_BY_SUFFIX:
            return None
        workflow = getattr(self, "workflow", None)
        selected = Path(_generation_file(authored, workflow).resolve())
        if not selected.is_absolute() or selected.parent.name.casefold() != "staticfiles":
            return None
        directory = selected.parent.parent.resolve()
        sibling = directory / "source" / selected.name
        stale_paths = set()
        for reference in references - {authored}:
            alias = Path(_generation_file(reference, workflow).resolve())
            if alias in (selected, sibling):
                continue
            if (not alias.is_absolute() or alias.parent.name.casefold() != "staticfiles"
                    or alias.name.casefold() != selected.name.casefold()):
                return None
            stale_paths.add(alias)

        saved = self.get_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER)
        keys = self._local_reference_paths(tuple(references | {authored}))
        digests = [saved[key] for key in keys if key in saved] if isinstance(saved, dict) else []
        if not digests or any(not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                              or digest != digests[0] for digest in digests):
            return None
        expected = digests[0]

        def matches(path: Path) -> bool:
            self._check_reference_image_size(path.stat().st_size)
            return _local_reference_file_identity(str(path))["content_sha256"] == expected

        for stale in stale_paths:
            try:
                if not matches(stale):
                    return None
            except FileNotFoundError:
                pass  # The missing cached absolute name is not a new authored selection.

        try:
            selected.stat()
        except FileNotFoundError:
            with suppress(OSError, RuntimeError, ValueError, FileLoadError):
                original = self._only_resolved_loader_image(f"{{project_dir}}/source/{matched[1]}")
                if original == sibling and matches(original):
                    return original, expected

            # A standalone saved .py can be opened with a different configured
            # project directory. Prefer its exact source sibling in that case.
            folder = self._only_saved_workflow_source_folder()
            if folder is None:
                return None
            candidate = folder / matched[1]
            original = self._only_resolved_loader_image(str(candidate))
            return (original, expected) if original == candidate and matches(original) else None

        original = self._only_resolved_loader_image(authored)
        return (original, expected) if original == directory / selected.parent.name / selected.name and matches(original) else None

    def _only_load_image_path(self, params: dict[str, Any], slot: int, source: str, *,
                              recover_missing: bool = False) -> tuple[str, str] | None:
        """Read the actual tethered file on an explicitly wired Only Path input."""
        binding = self._only_reference_image_loader(params, slot, source, ports=("path",))
        if binding is None:
            return None
        child_name, port, loader, _ = binding

        def loader_references(field: str) -> tuple[str, ...]:
            return tuple(str(self._coerce_reference_value(value)) for value in (
                loader.get_parameter_value(field), loader.parameter_output_values.get(field),
            ) if self._has_reference_value(value))

        try:
            path_values, image_values = loader_references("path"), loader_references("image")
            if not path_values or not image_values:
                return None
            aliases = set(path_values + image_values) - {source}
            if recover_missing:
                # The saved output can contain an old workstation's absolute
                # path. The loader's authored macro owns the portable lookup.
                authored = loader.get_parameter_value("path")
                if not isinstance(authored, str):
                    return None
                saved = self._only_saved_loader_source(authored, aliases | {source})
                if saved is None:
                    return None
                path, digest = saved
            else:
                path = self._only_resolved_loader_image(source)
                if any(self._only_resolved_loader_image(value) != path for value in aliases):
                    return None
                self._check_reference_image_size(path.stat().st_size)
                digest = _local_reference_file_identity(str(path))["content_sha256"]
            if (str(self._coerce_reference_value(self.get_parameter_value(child_name))) != source
                    or self._exact_incoming_source(child_name, port, required=False) is not loader
                    or loader_references("path") != path_values or loader_references("image") != image_values):
                return None
        except (AttributeError, FileLoadError, KeyError, OSError, RuntimeError, ValueError):
            return None
        return str(path), digest

    def _only_registered_workspace_image(
        self, params: dict[str, Any], slot: int, source: str, project_id: str,
    ) -> tuple[str, str] | None:
        """Recover a direct workspace image only from uniquely matching registered bytes."""
        if not project_id or (binding := self._only_reference_image_loader(params, slot, source)) is None:
            return None
        _, _, loader, nodes = binding
        workspace = re.fullmatch(r"\{project_dir\}/staticfiles/([^/:]+)", source.replace("\\", "/"))
        source_path = Path(source)
        filename = workspace[1] if workspace else source_path.name
        if (not workspace and not source_path.is_absolute()) or not filename or ":" in filename:
            return None
        from HMBImageAssetLibrary import HMBImageAssetLibrary, registered_render_image_candidates
        from _hmb_image_asset_sites import _mapped_path

        try:
            current = loader.parameter_output_values.get("image") or loader.get_parameter_value("image")
            current_path = str(self._coerce_reference_value(current))
            key = next(iter(self._local_reference_paths(source)), "")
            saved = self.get_parameter_value(ONLY_REFERENCE_DIGESTS_PARAMETER)
            expected = saved.get(key) if isinstance(saved, dict) else ""
            is_remote = bool(not workspace and os.name == "nt" and
                (source_path.drive.startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(source_path.anchor) == 4))
            if not is_remote:
                workflow = getattr(self, "workflow", None)
                local = _generation_file(source, workflow).resolve() if workspace else source_path
                try:
                    expected = _local_reference_file_identity(str(local))["content_sha256"]
                except (FileNotFoundError, PermissionError):
                    pass  # Retain only the exact saved digest for the same slot path.
        except (AttributeError, FileLoadError, IndexError, KeyError, OSError, RuntimeError, ValueError):
            return None
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            return None

        selection = params.get("_hmb_imageasset_project_selection") or {}
        roots = set(selection.get("image_roots", ()))
        for library in nodes:
            if type(library) is not HMBImageAssetLibrary:
                continue
            try:
                if library._hmb_project_identity().get("project_id") != project_id:
                    continue
                root = library._hmb_render_project_root()
                if root:
                    roots.add(root)
            except (OSError, RuntimeError, ValueError):
                continue

        try:
            candidates = registered_render_image_candidates(filename, project_id=project_id, project_roots=tuple(sorted(roots)))
        except (OSError, RuntimeError, ValueError):
            return None
        matches = set()
        remote_identity = _mapped_path(source_path) if is_remote else None
        for candidate in candidates:
            try:
                registered = str(candidate)
                digest = _local_reference_file_identity(registered)["content_sha256"]
                if is_remote and _mapped_path(Path(registered)) == remote_identity and digest != expected:
                    return None  # An approved current destination now contains different bytes.
                if digest == expected:
                    matches.add(registered)
            except (FileLoadError, OSError, RuntimeError, ValueError):
                continue
        if len(matches) != 1:
            return None
        registered = next(iter(matches))
        if current_path != source:
            current_identity = Path(current_path)
            if not current_identity.is_absolute() or _mapped_path(current_identity) != _mapped_path(Path(registered)):
                return None
        return registered, expected

    def _registered_image_inputs(self, params: dict[str, Any]) -> dict[str, Any]:
        from HMBImageAssetLibrary import require_registered_render_image, resolve_render_import

        selection = params.get("_hmb_imageasset_project_selection") or {}
        project_id = params.get("project_id") or selection.get("project", {}).get("project_id", "")
        project_roots = selection.get("image_roots", ())

        # Analysis can renumber a Shot reference. Match the exact ImageAsset
        # source to its final wire slot before accepting an external import.
        imports = {
            row["provider_reference"]: row["source"] for row in params.get("_hmb_shot_image_sources", ())
            if row.get("provider_reference") and row["metadata"].get("source_kind") == "user"
            and row["metadata"].get("binding_mode") == "external_image"
            and row["metadata"].get("source_uid") == row["source_uid"]
        }
        restored_digests = {}

        def checked(field, index, value, *, token=None):
            try:
                source = str(self._coerce_reference_value(value))
                if params.get("_hmb_stock_mixed_references") and source.startswith(("asset://", "https://", "http://")):
                    return source  # The negotiated transport validates these before use.
                if token in imports and imports[token] == source:
                    return resolve_render_import(source, workflow=getattr(self, "workflow", None))
                if token and (direct := (self._only_load_image_path(params, index, source)
                        or self._only_load_image_path(params, index, source, recover_missing=True))):
                    path, digest = direct
                    restored_digests[path] = digest
                    return path
                try:
                    return str(require_registered_render_image(source, project_id=project_id, project_roots=project_roots))
                except ValueError:
                    if token and (registered := self._only_registered_workspace_image(params, index, source, project_id)):
                        path, digest = registered
                        restored_digests[path] = digest
                        return path
                    raise
            except ValueError as exc:
                name = self._reference_display_filename(value)
                raise ValueError(f"{field} {index} ({name}) · {exc}") from exc

        result = dict(params)
        for field in ("first_frame", "last_frame"):
            if self._has_reference_value(params.get(field)):
                result[field] = checked(field, 1, params[field])
        result["reference_images"] = [checked("참조 이미지", index, value, token=f"@image{index}")
                                      for index, value in enumerate(params["reference_images"], 1)]
        if restored_digests:
            result["_hmb_only_restored_image_digests"] = restored_digests
        return result

    def _validate_parameters(self, params: dict[str, Any]) -> None:
        poll_interval = params["poll_interval_seconds"]
        timeout = params["generation_timeout_seconds"]
        if not isinstance(poll_interval, int) or isinstance(poll_interval, bool):
            raise ValueError("poll_interval_seconds must be a positive integer.")
        if not isinstance(timeout, int) or isinstance(timeout, bool):
            raise ValueError("generation_timeout_seconds must be a positive integer.")
        if poll_interval <= 0 or timeout <= 0:
            raise ValueError("Polling interval and generation timeout must be positive.")
        if poll_interval > timeout:
            raise ValueError(
                "poll_interval_seconds cannot exceed generation_timeout_seconds."
            )

        resume_generation_id = params.get("resume_generation_id", "")
        if resume_generation_id:
            # Resuming an existing Broker task performs no reference upload.
            # Validate only the task ID and polling controls used by this path;
            # stale or incomplete TOS authoring settings must not make an
            # already-submitted result unrecoverable.
            self._validate_task_id(resume_generation_id)
            return

        if self._validate_draft_parameters(params) == DRAFT_ACTION_FINAL:
            # Finalization sends no new prompt/media/input/duration/audio settings.
            return

        model_id = params["model_id"]
        if model_id not in MODEL_RESOLUTIONS:
            raise ValueError(f"Unsupported Volcengine Seedance model: {model_id!r}.")
        model_name = MODEL_DISPLAY_NAME_BY_ID[model_id]
        task = str(params.get(TASK_PARAMETER) or "").strip()
        if not task:
            task = INPUT_MODE_TASKS.get(
                str(params.get("input_mode") or ""),
                TASK_REFERENCE_TO_VIDEO,
            )
        if task not in TASK_STORAGE_CHOICES:
            raise ValueError(f"Unsupported Seedance task: {task!r}.")
        if task not in MODEL_TASK_CHOICES[model_id]:
            raise ValueError(f"{model_name} does not support task {task!r}.")

        output_format = str(
            params.get("output_format") or DEFAULT_OUTPUT_FORMAT
        ).strip().lower()
        if output_format not in OUTPUT_FORMAT_CHOICES:
            raise ValueError(
                f"Unsupported Seedance output format: {output_format!r}."
            )
        return_last_frame = params.get("return_last_frame", False)
        if not isinstance(return_last_frame, bool):
            raise ValueError("return_last_frame must be a boolean.")
        params["output_format"] = output_format
        params["return_last_frame"] = return_last_frame
        resolution = params["resolution"]
        supported_resolutions = MODEL_RESOLUTIONS[model_id]
        if resolution not in supported_resolutions:
            supported = ", ".join(supported_resolutions)
            raise ValueError(
                f"{model_id} does not support {resolution}; choose one of: {supported}."
            )
        if params["ratio"] not in RATIOS:
            raise ValueError(
                f"Unsupported ratio {params['ratio']!r}; choose one of: {', '.join(RATIOS)}."
            )

        selection = params.get("_hmb_imageasset_project_selection")
        stock_settings_supported = (
            params.get("_hmb_private_stock_options") is True
            or (params.get("_hmb_generation_mode") in {"shot", "only"}
                and isinstance(selection, dict)
                and selection.get("schema") in {ONLY_PROJECT_SELECTION_SCHEMA, PROJECT_SELECTION_SCHEMA}
                and params.get("draft_action", DRAFT_ACTION_OFF) in {DRAFT_ACTION_OFF, DRAFT_ACTION_PREVIEW})
        )
        duration = params["duration"]
        if not isinstance(duration, int) or isinstance(duration, bool):
            raise ValueError("Duration must be an integer.")
        if model_id == SEEDANCE_2_5_MODEL_ID and task == TASK_VIDEO_EDITING:
            duration_choices = (-1,)
        elif model_id == SEEDANCE_2_5_MODEL_ID and (task == TASK_VIDEO_EXTENSION or stock_settings_supported):
            duration_choices = DURATION_STORAGE_CHOICES
        else:
            duration_choices = MODEL_DURATION_CHOICES[model_id]
        if duration not in duration_choices:
            maximum_duration = max(duration_choices)
            if task == TASK_VIDEO_EDITING:
                raise ValueError(
                    "Video Editing duration must be -1 so the output matches "
                    "the source video."
                )
            if task == TASK_VIDEO_EXTENSION:
                raise ValueError(
                    "Video Extension duration must be -1 or an integer from 4 "
                    "through 30."
                )
            if model_id == SEEDANCE_2_5_MODEL_ID:
                raise ValueError(
                    f"{model_name} duration must be an integer from 4 through "
                    f"{maximum_duration}."
                )
            raise ValueError(
                f"{model_name} duration must be -1 or an integer from 4 through "
                f"{maximum_duration}."
            )

        images = params["reference_images"]
        videos = params["video_references"]
        audio = params["reference_audio"]
        image_limit, video_limit, audio_limit = MODEL_REFERENCE_LIMITS[model_id]
        if len(images) > image_limit:
            raise ValueError(
                f"{model_name} accepts at most {image_limit} reference images; "
                f"received {len(images)}."
            )
        if len(videos) > video_limit:
            raise ValueError(
                f"{model_name} accepts at most {video_limit} reference videos; "
                f"received {len(videos)}. No references were discarded."
            )
        if len(audio) > audio_limit:
            raise ValueError(
                f"{model_name} accepts at most {audio_limit} reference audio files; "
                f"received {len(audio)}."
            )

        input_mode = TASK_INPUT_MODES[task]
        has_frames = bool(params["first_frame"] or params["last_frame"])
        has_references = bool(images or videos or audio)
        if input_mode == INPUT_MODE_TEXT_ONLY:
            if has_frames or has_references:
                raise ValueError(
                    "Text Only mode does not accept frame or reference media inputs."
                )
        elif input_mode == INPUT_MODE_FIRST_LAST_FRAME:
            if has_references:
                raise ValueError(
                    "First/Last Frame mode does not accept multimodal reference lists."
                )
            if model_id == SEEDANCE_2_5_MODEL_ID and params["ratio"] != "adaptive":
                raise ValueError(
                    "Seedance 2.5 First/Last Frame mode requires adaptive ratio."
                )
            if params["last_frame"] and not params["first_frame"]:
                raise ValueError("Last Frame requires First Frame to be connected first.")
            if not has_frames and not params["prompt"].strip():
                raise ValueError(
                    "First/Last Frame mode requires a prompt or at least one frame."
                )
        elif input_mode == INPUT_MODE_MULTIMODAL_REFERENCES:
            if has_frames:
                raise ValueError(
                    "Multimodal References mode does not accept first_frame/last_frame."
                )
            if audio and not (images or videos) and not (stock_settings_supported and task == TASK_REFERENCE_TO_VIDEO):
                raise ValueError(
                    "Reference audio requires at least one reference image or video."
                )
        else:
            raise ValueError(f"Unsupported input mode: {input_mode!r}.")

        prompt = str(params["prompt"] or "").strip()
        if (
            model_id == SEEDANCE_2_5_MODEL_ID
            and task == TASK_REFERENCE_TO_VIDEO
            and not has_references
        ):
            raise ValueError(
                "Reference to Video requires at least one reference image, video, "
                "or audio input."
            )
        if task in {TASK_VIDEO_EDITING, TASK_VIDEO_EXTENSION}:
            if model_id != SEEDANCE_2_5_MODEL_ID:
                raise ValueError(f"{task} is supported only by Seedance 2.5.")
            if not videos:
                raise ValueError(f"{task} requires at least one reference video.")
            if params["ratio"] != "adaptive":
                raise ValueError(f"{task} requires adaptive ratio.")

        if not prompt and not (has_frames or has_references):
            raise ValueError("Provide a prompt or supported media input before generation.")

        expires = params["execution_expires_after"]
        if not isinstance(expires, int) or isinstance(expires, bool):
            raise ValueError("execution_expires_after must be an integer.")
        if not 3600 <= expires <= 259200:
            raise ValueError("execution_expires_after must be between 3600 and 259200.")

        priority = params["priority"]
        if not isinstance(priority, int) or isinstance(priority, bool):
            raise ValueError("priority must be an integer.")
        if not 0 <= priority <= 9:
            raise ValueError("priority must be between 0 and 9.")
        if priority != 0:
            raise ValueError(
                "Seedance 2.5 does not accept task priority."
            )

    @staticmethod
    def _validate_broker_model(model_id: Any) -> None:
        if model_id not in BROKER_SUPPORTED_MODEL_IDS:
            raise ValueError(
                "FN AI Broker Generator supports only Volcengine Seedance 2.5 for new renders."
            )

    def _get_parameters_for_start_validation(self) -> dict[str, Any]:
        """Resolve safe graph inputs without requiring an upstream result yet."""

        params = self._get_parameters()
        if params.get("resume_generation_id") or params.get("draft_action") == DRAFT_ACTION_FINAL:
            return params
        only_guard = getattr(self, "_assert_only_mode_inputs", None)
        if callable(only_guard):
            only_guard()
        # Hidden ImageAsset/VideoPicker Shot wires are authoritative but are not
        # represented in the public parameter lists. Resolve them during
        # StartFlow validation as well as execution so a valid media-backed Shot
        # is not rejected as an empty node.
        params = self._resolve_exact_shot_generation_inputs(params)
        # The graph validator runs before connected Prompt/Agent nodes. A
        # temporary sentinel validates only the connection shape; it never
        # enters runtime state or a Broker payload. Execution reads the actual
        # connected output without imposing a second semantic contract.
        if (
            not str(params.get("prompt") or "").strip()
            and self._has_incoming_parameter_connection("prompt")
        ):
            params = dict(params)
            params["prompt"] = "HMB connected prompt pending execution"
        return params

    def _uses_managed_seedance(self) -> bool:
        return self.get_parameter_value("local_video_upload_service") == _managed_seedance.BYTEPLUS_USE_TOKEN

    def _managed_seedance_checkpoint(self) -> dict[str, Any]:
        value = self.get_parameter_value(_managed_seedance.CHECKPOINT)
        return value if isinstance(value, dict) else {}

    def _managed_seedance_pending(self) -> bool:
        return self._managed_seedance_checkpoint().get("status") in {
            "submission_unknown", "queued", "running", "timed_out", "result_failed", "cancelled_locally",
        }

    def _should_refresh_managed_seedance(self) -> bool:
        if self._generation_recovery_blocks_new_submission():
            return False
        if self._managed_seedance_pending() or self._uses_managed_seedance():
            return True
        if self.get_parameter_value("resume_generation_id"):
            return False
        active_id = self.parameter_output_values.get("generation_id")
        return bool(active_id and active_id == self._managed_seedance_checkpoint().get("generation_id"))

    def _managed_stock_values(self, params: dict[str, Any]) -> dict[str, Any]:
        from _hmb_seedance_stock_request import _INPUT_TASKS

        if _my_box_node.is_selected(self):
            raise ValueError("BytePlus Use Token uses your Griptape account. Select Only without My Box, or a Shot.")
        mode = self.get_parameter_value("mode") or "Draft"
        values = {"mode": mode, **{key: params.get(key) for key in ("output_format", "watermark", "return_last_frame")}}
        for name in ("output_file", "last_frame_file"):
            values[name] = self.get_parameter_value(name)
        if mode == "Final":
            draft_id = str(self.get_parameter_value(_managed_seedance.DRAFT_INPUT) or "").strip()
            if draft_id.startswith(("job-", "hmb-")):
                raise ValueError("BytePlus Final requires a provider Draft Task ID from the Griptape Seedance route.")
            return {**values, "draft_task_id": draft_id,
                    "final_resolution": self.get_parameter_value(_managed_seedance.FINAL_RESOLUTION)}

        def source(value):
            return str(value) if isinstance(value, Path) else value

        task = _INPUT_TASKS[params[TASK_PARAMETER]]
        values.update(task=task, prompt=self._seedance_submission_prompt(params),
                      **{key: params.get(key) for key in ("resolution", "ratio", "duration", "generate_audio")})
        for name in ("first_frame", "last_frame"):
            values[name] = source(params.get(name))
        for name, param in (("reference_images", "reference_images"),
                            ("reference_videos", "video_references"), ("reference_audio", "reference_audio")):
            values[name] = [source(value) for value in params.get(param, ())]
        return values

    async def _process_managed_seedance(self, *, refresh: bool = False) -> None:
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
            generation_id = _managed_seedance.proxy_id(generation_id)
            state = state if state.get("generation_id") == generation_id else {}
            settings = state.get("settings") or {
                name: self.get_parameter_value(name) for name in ("output_format", "output_file", "last_frame_file", "return_last_frame")
            }
            native = _managed_seedance.stock_node(self, settings)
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
            native = _managed_seedance.stock_node(self, settings)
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
            self.parameter_output_values[_managed_seedance.DRAFT_OUTPUT] = ""

        def mark(status: str, generation_id: str) -> None:
            checkpoint.update(status=status, generation_id=generation_id)
            self.set_parameter_value(_managed_seedance.CHECKPOINT, dict(checkpoint))
            self.parameter_output_values["generation_id"] = generation_id
            self._set_generation_status(status, generation_id=generation_id)

        try:
            if refresh:
                await native._refresh_async()
            else:
                await _managed_seedance.run_stock(native, mark)
        finally:
            outputs = native.parameter_output_values
            generation_id = outputs.get("generation_id") or checkpoint.get("generation_id", "")
            video = outputs.get("video_url")
            native_status = str(outputs.get("generation_status") or "").lower()
            succeeded = bool(native._execution_succeeded and video is not None)
            if succeeded:
                status = "succeeded"
            elif native_status == "completed":
                status = "result_failed"
            elif native_status in {"failed", "errored", "cancelled", "timed_out", "running", "queued"}:
                status = native_status
            else:
                status = checkpoint["status"] if generation_id or checkpoint["status"] == "submission_unknown" else "failed"
            mark(status, generation_id)
            self.parameter_output_values["provider_response"] = self._redact_sensitive(outputs.get("provider_response"))
            if succeeded:
                self.parameter_output_values["VIDEO_OUT"] = video
                self.parameter_output_values["video_url"] = self._native_local_video_preview_artifact(video)
                self.parameter_output_values["last_frame_url"] = outputs.get("last_frame_url")
                self.parameter_output_values[_managed_seedance.DRAFT_OUTPUT] = outputs.get("draft_task_id_output") or ""
                self._record_completed_video_source(checkpoint.get("origin"), generation_id, File(video.value))
                self._publish_generation_preview("succeeded", generation_id=generation_id)
            details = outputs.get("result_details") or "BytePlus generation result is pending."
            self._set_status_results(was_successful=succeeded, result_details=self._safe_exception_message(details))

    def _validate_local_render_preflight(self) -> dict[str, Any]:
        """Validate this render before its managed Agent or billable submission."""
        params = self._get_parameters_for_start_validation()
        if params.get("local_video_upload_service") == _managed_seedance.BYTEPLUS_USE_TOKEN:
            if not params.get("resume_generation_id"):
                native = _managed_seedance.stock_node(self, self._managed_stock_values(params))
                native._validate_parameters(native._get_parameters())
            return params
        self._validate_parameters(params)
        if not params.get("resume_generation_id"):
            self._validate_broker_model(params.get("model_id"))
        return params

    async def _await_local_render_preflight(self) -> None:
        """Allow the existing media worker to finish before starting the Agent."""
        await self._await_render_source_read(self._validate_local_render_preflight)

    async def _await_render_source_read(self, read: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        """Wait for a local source snapshot without starting Agent or provider work."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + _shot_routing._HMB_SOURCE_PREPARE_TIMEOUT_SECONDS
        delay = 0.05
        selection = None
        shot = None
        route = None
        picker = None

        def shot_key() -> tuple[Any, Any]:
            current = self._shot_identity()
            return current.get("channel_uuid"), current.get("shot_uuid")

        def picker_source() -> Any:
            return self._exact_incoming_source(SHOT_PICKER_INPUT_PARAMETER, "SHOT_PICKER_OUT", required=False)

        while True:
            if selection is not None:
                if self.is_cancellation_requested or not self._runtime_node_is_live(require_registered=True):
                    raise asyncio.CancelledError()
                self._assert_imageasset_project_selection(selection)
                if (shot != shot_key() or route != self.get_parameter_value("local_video_upload_service")
                        or (shot[1] and picker is not picker_source())):
                    raise _shot_routing._HMBSourcePreparationError("SOURCE_SHOT_IDENTITY_MISMATCH")
            try:
                return read()
            except ValueError as exc:
                if not _shot_routing._hmb_source_is_preparing(exc):
                    raise
                remaining = deadline - loop.time()
                if remaining <= 0:
                    raise _shot_routing._HMBSourcePreparationError("SOURCE_PREPARATION_TIMEOUT") from None
                if selection is None:
                    selection = self._capture_imageasset_project_selection()
                    shot = shot_key()
                    route = self.get_parameter_value("local_video_upload_service")
                    if shot[1]:
                        picker = picker_source()
                    self._publish_generation_preview("source_preparing", generation_id="")
            await asyncio.sleep(min(remaining, delay))
            delay = min(0.5, delay * 2)

    def _record_local_render_preflight(self) -> None:
        # SDK validation exceptions reject the entire Flow, including unrelated
        # Shots. Keep native structural errors global, but recheck HMB render
        # admission at execution and publish this Shot's explicit Skipped result.
        # This record is diagnostic only: a later repaired binding must recover.
        # SDK node validation can run in an executor. Never reconcile the graph
        # there: its routing callbacks can wait for Prompt's lock while the
        # engine loop holds that lock and is waiting to reconcile the same flow.
        event_manager = getattr(getattr(self, "engine", None), "event_manager", None)
        host_loop = getattr(event_manager, "event_loop", None)
        if host_loop is not None and host_loop.is_running():
            try:
                caller_loop = asyncio.get_running_loop()
            except RuntimeError:
                caller_loop = None
            if caller_loop is not host_loop:
                return
        if _my_box_node.is_selected(self) and not self._uses_managed_seedance():
            # Private selection is validated without production project/Agent IO.
            try:
                self._hmb_my_box_controller().validate_start()
            except Exception as exc:
                self._hmb_local_preflight_failure = self._safe_exception_message(exc)
            else:
                self._hmb_local_preflight_failure = ""
            return
        try:
            self._validate_local_render_preflight()
        except Exception as exc:
            self._hmb_local_preflight_failure = self._safe_exception_message(exc)
        else:
            self._hmb_local_preflight_failure = ""

    def _sdk_shot_image_order(self, workflow):
        identity = self._shot_identity()
        channel, shot = identity.get("channel_uuid"), identity.get("shot_uuid")
        if not channel or not shot:
            return None
        # The SDK validates in an executor as well as on the event loop. Read
        # the actual retained edge without dispatching a nested engine request.
        graph = workflow.flows.connections
        edge_ids = graph.incoming_index.get(self.name, {}).get(SHOT_ASSET_INPUT_PARAMETER, ())
        if len(edge_ids) != 1:
            return None
        edge = graph.connections.get(edge_ids[0])
        if (edge is None or edge.target_node is not self
                or edge.source_parameter.name != "SHOT_ASSET_OUT"):
            return None
        source = edge.source_node
        read = getattr(source, "_hmb_render_selected_image_uids", None)
        if callable(read):
            uids = read(channel, shot)
            if uids is not None:
                return source, channel, shot, uids
        return None

    def _remember_sdk_shot_image_order(self):
        workflow = getattr(self, "workflow", None)
        if workflow is None:
            return
        # A validation request while another Resolve already owns this node
        # must not replace the selection captured before its dependencies ran.
        if self.name in workflow.flows.global_dag_builder.node_to_reference:
            return
        self._hmb_before_resolve_images = None
        if (_my_box_node.is_selected(self) or self._draft_final_requested()
                or self._retry_uses_existing_generation(self._generation_recovery_state())):
            return
        self._hmb_before_resolve_images = self._sdk_shot_image_order(workflow)

    def _assert_sdk_shot_image_order(self):
        expected = getattr(self, "_hmb_before_resolve_images", None)
        if expected is None:
            return
        workflow = getattr(self, "workflow", None)
        if (workflow is not None and self.name in workflow.flows.global_dag_builder.node_to_reference
                and self._sdk_shot_image_order(workflow) != expected):
            raise ValueError("샷의 이미지 또는 순서가 원본을 읽는 동안 변경되었습니다. 이미지 목록을 확인한 뒤 다시 실행하세요.")

    def validate_before_workflow_run(self) -> list[Exception] | None:
        exceptions = super().validate_before_workflow_run() or []
        self._remember_sdk_shot_image_order()
        self._record_local_render_preflight()
        return exceptions or None

    def validate_before_node_run(self) -> list[Exception] | None:
        exceptions = super().validate_before_node_run() or []
        self._record_local_render_preflight()
        return exceptions or None

    @staticmethod
    def _normalize_audio_mime(mime: str) -> str:
        lowered = mime.lower()
        return AUDIO_MIME_ALIASES.get(lowered, lowered)

    @staticmethod
    def _is_non_public_http_url(value: str) -> bool:
        parsed = urlparse(value)
        hostname = (parsed.hostname or "").lower().rstrip(".")
        if not hostname:
            return True
        if hostname == "localhost" or hostname.endswith(".localhost"):
            return True
        if hostname.endswith(".local"):
            return True
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            return False
        return not address.is_global

    @staticmethod
    def _coerce_reference_value(value: Any, *, depth: int = 0) -> str | Path:
        if depth > 5:
            raise ValueError("Media reference nesting is too deep.")
        if isinstance(value, Path):
            return value
        if isinstance(value, str):
            return value.strip()
        if isinstance(value, dict):
            for key in ("value", "url", "path", "location"):
                if key in value and value[key] is not None:
                    return HMBSeedanceGeneration._coerce_reference_value(
                        value[key], depth=depth + 1
                    )
        to_dict = getattr(value, "to_dict", None)
        if callable(to_dict):
            serialized = to_dict()
            if serialized is not value:
                return HMBSeedanceGeneration._coerce_reference_value(
                    serialized, depth=depth + 1
                )
        for attribute in ("value", "location", "path"):
            candidate = getattr(value, attribute, None)
            if candidate is not None and candidate is not value:
                return HMBSeedanceGeneration._coerce_reference_value(
                    candidate, depth=depth + 1
                )
        raise ValueError(
            f"Unsupported media reference value of type {type(value).__name__}."
        )

    @classmethod
    def _validate_data_uri(cls, kind: str, value: str, *, reference_ordinal: int = 1) -> str:
        match = _DATA_URI_PATTERN.fullmatch(value)
        if match is None:
            raise ValueError(
                f"{kind} data URI must use a valid base64 encoding."
            )
        mime = match.group("mime").lower()
        if kind == "audio":
            mime = cls._normalize_audio_mime(mime)
            allowed_mimes = ALLOWED_AUDIO_MIMES
            maximum = MAX_AUDIO_BYTES
        elif kind == "image":
            allowed_mimes = ALLOWED_IMAGE_MIMES
            maximum = MAX_IMAGE_BYTES
        else:
            raise ValueError("Video references cannot be embedded as data URIs.")
        if mime not in allowed_mimes:
            raise ValueError(f"Unsupported {kind} data URI MIME type: {mime}.")
        try:
            decoded = base64.b64decode(match.group("data"), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"Invalid base64 data in {kind} reference.") from exc
        if not decoded:
            raise ValueError(f"{kind.capitalize()} reference is empty.")
        if kind == "image":
            cls._check_reference_image_size(len(decoded))
        exceeds_limit = kind != "image" and len(decoded) > maximum
        if exceeds_limit:
            limit = f"{maximum:,} bytes" if kind == "image" else f"{maximum // (1024 * 1024)} MB"
            raise ValueError(
                f"{kind.capitalize()} reference must be "
                f"{'smaller than' if kind == 'image' else 'no larger than'} {limit}."
            )
        if kind == "image":
            cls._validate_image_content(decoded, mime, reference_ordinal=reference_ordinal)
        encoded = base64.b64encode(decoded).decode("ascii")
        return f"data:{mime};base64,{encoded}"

    @staticmethod
    def _check_reference_image_size(size: int) -> None:
        if size >= MAX_IMAGE_BYTES:
            raise SeedanceImageLimitError(
                "SEEDANCE_IMAGE_BYTE_LIMIT",
                f"이미지는 {MAX_IMAGE_BYTES:,}바이트 미만이어야 합니다.",
                {"bytes": size, "max_bytes_exclusive": MAX_IMAGE_BYTES},
            )

    @staticmethod
    def _validate_image_content(content: bytes, mime: str, *, media_name: str = "",
                                reference_ordinal: int = 1) -> dict[str, Any]:
        info = inspect_seedance_image_payload(
            content, media_name=media_name, reference_ordinal=reference_ordinal,
        )
        actual = info["mime_type"]
        aliases = {"image/heic": "image/heif"}
        if aliases.get(mime, mime) != aliases.get(actual, actual):
            raise ValueError(
                f"Image reference {reference_ordinal} has a file type different from its declared MIME type."
            )
        return info

    @staticmethod
    def _encode_local_media_data_uri(path: Path, mime: str) -> str:
        """Base64-encode a bounded local file without a whole-file raw copy."""

        encoded = io.StringIO()
        encoded.write(f"data:{mime};base64,")
        with path.open("rb") as stream:
            remainder = b""
            while True:
                chunk = stream.read(MEDIA_BASE64_READ_CHUNK_BYTES)
                if not chunk:
                    break
                chunk = remainder + chunk
                boundary = len(chunk) - (len(chunk) % 3)
                if boundary:
                    encoded.write(
                        base64.b64encode(chunk[:boundary]).decode("ascii")
                    )
                remainder = chunk[boundary:]
            if remainder:
                encoded.write(base64.b64encode(remainder).decode("ascii"))
        return encoded.getvalue()

    @classmethod
    def _projected_prepared_reference_json_bytes(
        cls,
        kind: str,
        value: Any,
    ) -> int:
        """Bound the JSON string size before loading local media bytes."""

        reference = cls._coerce_reference_value(value)
        text = str(reference).strip()
        if not text:
            raise ValueError(f"{kind.capitalize()} reference cannot be empty.")

        if text.startswith("data:"):
            match = _DATA_URI_PATTERN.fullmatch(text)
            if match is None:
                # The normal validator supplies the precise error. This value
                # can never be submitted, so only a bounded projection is needed.
                return len(text.encode("utf-8")) + 2
            mime = match.group("mime").lower()
            if kind == "audio":
                mime = cls._normalize_audio_mime(mime)
            compact_size = len(match.group("data"))
            compact_size -= match.group("data").count("\r")
            compact_size -= match.group("data").count("\n")
            return len(f"data:{mime};base64,".encode("utf-8")) + compact_size + 2
        if text.startswith(("asset://", "http://", "https://")):
            return len(
                json.dumps(text, ensure_ascii=False, separators=(",", ":")).encode(
                    "utf-8"
                )
            )

        try:
            path = Path(File(text).resolve())
        except FileLoadError as exc:
            raise ValueError(
                f"Could not resolve {kind} reference in the active Griptape project: {text}"
            ) from exc
        if not path.exists():
            raise ValueError(
                f"{kind.capitalize()} reference file does not exist in the active "
                f"Griptape project: {text} (resolved to {path})"
            )
        if not path.is_file():
            raise ValueError(f"{kind.capitalize()} reference is not a file: {path}")
        if kind == "video":
            raise ValueError(
                "Volcengine Ark does not accept Base64/local video references. "
                "Upload the MP4 to a public http(s) URL or register a Volcengine "
                "asset:// reference before running this node."
            )

        suffix = path.suffix.lower()
        if kind == "image":
            mime = IMAGE_MIME_BY_SUFFIX.get(suffix)
            maximum = MAX_IMAGE_BYTES
        elif kind == "audio":
            mime = AUDIO_MIME_BY_SUFFIX.get(suffix)
            maximum = MAX_AUDIO_BYTES
        else:
            raise ValueError(f"Unsupported media kind: {kind!r}.")
        if mime is None:
            guessed, _ = mimetypes.guess_type(path.name)
            raise ValueError(
                f"Unsupported {kind} file type {suffix or guessed or '<none>'}: {path.name}"
            )
        size = path.stat().st_size
        if size <= 0:
            raise ValueError(f"{kind.capitalize()} reference is empty: {path}")
        if kind == "image":
            cls._check_reference_image_size(size)
        exceeds_limit = kind != "image" and size > maximum
        if exceeds_limit:
            limit = f"{maximum:,} bytes" if kind == "image" else f"{maximum // (1024 * 1024)} MB"
            raise ValueError(
                f"{kind.capitalize()} reference must be "
                f"{'smaller than' if kind == 'image' else 'no larger than'} "
                f"{limit}: {path.name}"
            )
        base64_size = 4 * ((size + 2) // 3)
        mime_size = max(map(len, ALLOWED_IMAGE_MIMES)) if kind == "image" else len(mime)
        return len("data:;base64,") + mime_size + base64_size + 2

    @classmethod
    def _preflight_broker_media_size(
        cls,
        payload: dict[str, Any],
        reference_fields: tuple[tuple[str, str, list[Any]], ...],
    ) -> None:
        """Reject an oversized request before any local media is materialized."""

        projected_payload = dict(payload)
        for field, _kind, values in reference_fields:
            if values:
                projected_payload[field] = ["" for _value in values]
        projected_bytes = len(
            json.dumps(
                projected_payload,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        )
        if projected_bytes > MAX_REQUEST_BYTES:
            raise ValueError(
                "FN AI Broker request body exceeds the 64 MB limit. "
                "Reduce or externally host reference media."
            )
        for field, kind, values in reference_fields:
            for index, value in enumerate(values, 1):
                # Each placeholder already contributed the two quote bytes.
                try:
                    projected_bytes += cls._projected_prepared_reference_json_bytes(kind, value) - 2
                except (ValueError, OSError) as exc:
                    if kind != "image":
                        raise
                    raise cls._reference_intake_error(field, kind, index, cls._reference_display_filename(value), exc) from exc
                if projected_bytes > MAX_REQUEST_BYTES:
                    raise ValueError(
                        "FN AI Broker request body exceeds the 64 MB limit. "
                        "Reduce or externally host reference media."
                    )

    @classmethod
    def _prepare_media_reference(cls, kind: str, value: Any) -> str:
        reference = cls._coerce_reference_value(value)
        text = str(reference).strip()
        if not text:
            raise ValueError(f"{kind.capitalize()} reference cannot be empty.")

        if text.startswith("data:"):
            return cls._validate_data_uri(kind, text)
        if text.startswith("asset://"):
            if not text.removeprefix("asset://").strip("/"):
                raise ValueError("asset:// reference is missing its asset ID.")
            return text
        if text.startswith(("http://", "https://")):
            if cls._is_non_public_http_url(text):
                raise ValueError(
                    f"{kind.capitalize()} URL must be publicly reachable by Volcengine; "
                    "localhost and private-network URLs are not supported."
                )
            return text

        try:
            # Griptape project artifacts intentionally use portable paths such as
            # ``inputs\\shot\\playblast.mp4``. File.resolve() anchors those paths
            # to the active project workspace instead of the engine process cwd.
            path = Path(File(text).resolve())
        except FileLoadError as exc:
            raise ValueError(
                f"Could not resolve {kind} reference in the active Griptape project: {text}"
            ) from exc
        if not path.exists():
            raise ValueError(
                f"{kind.capitalize()} reference file does not exist in the active "
                f"Griptape project: {text} (resolved to {path})"
            )
        if not path.is_file():
            raise ValueError(f"{kind.capitalize()} reference is not a file: {path}")
        if kind == "video":
            raise ValueError(
                "Volcengine Ark does not accept Base64/local video references. "
                "Upload the MP4 to a public http(s) URL or register a Volcengine "
                "asset:// reference before running this node."
            )

        suffix = path.suffix.lower()
        if kind == "image":
            mime = IMAGE_MIME_BY_SUFFIX.get(suffix)
            maximum = MAX_IMAGE_BYTES
        elif kind == "audio":
            mime = AUDIO_MIME_BY_SUFFIX.get(suffix)
            maximum = MAX_AUDIO_BYTES
        else:
            raise ValueError(f"Unsupported media kind: {kind!r}.")
        if mime is None:
            guessed, _ = mimetypes.guess_type(path.name)
            raise ValueError(
                f"Unsupported {kind} file type {suffix or guessed or '<none>'}: {path.name}"
            )
        size = path.stat().st_size
        if size <= 0:
            raise ValueError(f"{kind.capitalize()} reference is empty: {path}")
        if kind == "image":
            cls._check_reference_image_size(size)
        exceeds_limit = kind != "image" and size > maximum
        if exceeds_limit:
            limit = f"{maximum:,} bytes" if kind == "image" else f"{maximum // (1024 * 1024)} MB"
            raise ValueError(
                f"{kind.capitalize()} reference must be "
                f"{'smaller than' if kind == 'image' else 'no larger than'} "
                f"{limit}: {path.name}"
            )
        try:
            if kind == "image":
                content, actual_mime, _ = cls._read_validated_local_image(path, mime)
                return f"data:{actual_mime};base64,{base64.b64encode(content).decode('ascii')}"
            return cls._encode_local_media_data_uri(path, mime)
        except OSError as exc:
            raise ValueError(
                f"{kind.capitalize()} reference cannot be read: {path}"
            ) from exc

    def _prepare_image_payload_reference(self, field: str, slot: int, value: Any) -> str:
        try:
            return self._prepare_media_reference("image", value)
        except (ValueError, OSError) as exc:
            raise self._reference_intake_error(field, "image", slot, self._reference_display_filename(value), exc) from exc

    @staticmethod
    def _get_optional_secret(name: str) -> str:
        try:
            value = GriptapeNodes.SecretsManager().get_secret(
                name, should_error_on_not_found=False
            )
        except Exception:
            return ""
        return str(value or "").strip()

    @staticmethod
    def _normalize_gt_cloud_base_url(value: str) -> str:
        text = str(value or "").strip().rstrip("/")
        parsed = urlparse(text)
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise RuntimeError(
                "Griptape Cloud must use a credential-free HTTPS service URL."
            )
        return text

    @staticmethod
    def _resolve_gt_cloud_credential() -> str:
        secrets_manager = GriptapeNodes.SecretsManager()
        if callable(resolve_cloud_credential):
            try:
                value = resolve_cloud_credential(
                    secrets_manager,
                    secret_name=GT_CLOUD_API_KEY_SECRET,
                )
            except Exception:
                value = ""
        else:
            try:
                value = secrets_manager.get_secret(
                    GT_CLOUD_API_KEY_SECRET,
                    should_error_on_not_found=False,
                )
            except Exception:
                value = ""
        return str(value or "").strip()

    def _create_gt_cloud_storage_driver(self) -> GriptapeCloudStorageDriver:
        if GriptapeCloudStorageDriver is None:
            raise RuntimeError("The optional Griptape Cloud storage driver is unavailable.")
        cloud_credential = self._resolve_gt_cloud_credential()
        if not cloud_credential:
            raise RuntimeError(
                "Griptape Cloud authentication is unavailable. Sign in to "
                "Griptape Cloud or add GT_CLOUD_API_KEY in Settings > Secrets."
            )
        base_url = self._normalize_gt_cloud_base_url(
            os.getenv("GT_CLOUD_BASE_URL", "https://cloud.griptape.ai")
        )
        bucket_id = self._get_optional_secret(GT_CLOUD_BUCKET_ID_SECRET)
        if bucket_id:
            if not GriptapeCloudStorageDriver.bucket_exists(
                bucket_id,
                base_url=base_url,
                api_key=cloud_credential,
                timeout=30.0,
            ):
                raise RuntimeError(
                    "GT_CLOUD_BUCKET_ID does not identify an accessible Griptape "
                    "Cloud bucket. Correct it or clear it to use the default bucket."
                )
        else:
            bucket_id = str(
                GriptapeCloudStorageDriver.get_default_bucket_id(
                    base_url=base_url,
                    api_key=cloud_credential,
                    timeout=30.0,
                )
                or ""
            ).strip()
            if not bucket_id:
                raise RuntimeError(
                    "No default Griptape Cloud storage bucket is available."
                )
        config_manager = GriptapeNodes.ConfigManager()
        driver_kwargs = {
            "bucket_id": bucket_id,
            "api_key": cloud_credential,
            "base_url": base_url,
            "request_timeout": 30.0,
        }
        try:
            driver_parameters = inspect.signature(
                GriptapeCloudStorageDriver
            ).parameters
        except (TypeError, ValueError):
            driver_parameters = {}
        if "config_manager" in driver_parameters:
            # Current Griptape hosts require the ConfigManager itself so the
            # storage driver can resolve the active workspace safely.
            return GriptapeCloudStorageDriver(config_manager, **driver_kwargs)
        # Compatibility with older hosts whose driver accepted only the
        # resolved workspace directory.
        return GriptapeCloudStorageDriver(
            workspace_directory=config_manager.workspace_path,
            **driver_kwargs,
        )

    def _try_create_gt_cloud_storage_driver(
        self,
    ) -> GriptapeCloudStorageDriver | None:
        """Check Cloud availability before any upload when TOS fallback was selected."""

        try:
            return self._create_gt_cloud_storage_driver()
        except Exception as exc:
            logger.info(
                "%s Griptape Cloud media transport is unavailable; using existing "
                "media fallbacks (%s).",
                self.name,
                type(exc).__name__,
            )
            return None

    @staticmethod
    def _normalize_tos_endpoint(value: str) -> str:
        text = str(value or "").strip()
        if not text:
            raise ValueError("TOS Endpoint cannot be blank.")
        parsed = urlparse(text if "://" in text else f"https://{text}")
        if parsed.scheme.lower() != "https":
            raise ValueError("TOS Endpoint must use HTTPS.")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("TOS Endpoint must contain only the official HTTPS host.")
        if parsed.path not in ("", "/"):
            raise ValueError("TOS Endpoint must not contain a path.")
        hostname = (parsed.hostname or "").lower().rstrip(".")
        if not re.fullmatch(r"tos(?:-[a-z0-9]+)+\.volces\.com", hostname):
            raise ValueError(
                "TOS Endpoint must be an official public tos-*.volces.com host."
            )
        if parsed.port not in (None, 443):
            raise ValueError("TOS Endpoint must use the default HTTPS port 443.")
        return hostname

    def _create_tos_storage_context(
        self, params: dict[str, Any]
    ) -> tuple[Any, Any, str]:
        access_key = self._get_optional_secret(TOS_ACCESS_KEY_ID_SECRET)
        secret_key = self._get_optional_secret(TOS_SECRET_ACCESS_KEY_SECRET)
        bucket_name = self._get_optional_secret(TOS_BUCKET_NAME_SECRET)
        missing = [
            name
            for name, value in (
                (TOS_ACCESS_KEY_ID_SECRET, access_key),
                (TOS_SECRET_ACCESS_KEY_SECRET, secret_key),
                (TOS_BUCKET_NAME_SECRET, bucket_name),
            )
            if not value
        ]
        if missing:
            raise RuntimeError(
                "Volcengine TOS setup is incomplete. Add these names in "
                "Griptape Settings > Secrets: " + ", ".join(missing)
            )
        if not _TOS_BUCKET_PATTERN.fullmatch(bucket_name):
            raise ValueError(
                "TOS_BUCKET_NAME must be 3-63 lowercase letters, digits, or hyphens."
            )
        endpoint = self._normalize_tos_endpoint(params["tos_endpoint"])
        region = str(params["tos_region"] or "").strip()
        if endpoint != f"tos-{region}.volces.com" or params.get("_hmb_tos_reference_host") != f"{bucket_name}.{endpoint}":
            raise ValueError("이 TOS 버킷과 리전은 선택한 브로커에 등록돼 있지 않습니다.")
        validity = params.get("tos_url_validity_seconds")
        if type(validity) is not int or not MIN_TOS_URL_VALIDITY_SECONDS <= validity <= MAX_TOS_URL_VALIDITY_SECONDS:
            raise ValueError(f"TOS URL 유효 시간은 {MIN_TOS_URL_VALIDITY_SECONDS}~{MAX_TOS_URL_VALIDITY_SECONDS}초여야 합니다.")
        python = _isolated_tos_runtime_python()
        client = _IsolatedTOSClient(
            python,
            {"ak": access_key, "sk": secret_key, "endpoint": endpoint, "region": region},
            is_live=lambda: not bool(getattr(self, "_hmb_node_deleted", False))
            and not bool(getattr(self, "is_cancellation_requested", False))
            and self._runtime_node_is_live(require_registered=True),
        )
        return _IsolatedTOSModule, client, bucket_name

    @staticmethod
    def _resolve_local_video_path(value: str) -> Path:
        try:
            path = Path(File(value).resolve())
        except FileLoadError as exc:
            raise LocalReferenceVideoError(
                f"Could not resolve local reference video in the active project: {value}"
            ) from exc
        if not path.is_file():
            raise LocalReferenceVideoError(
                f"Local reference video does not exist in the active project: {value}"
            )
        size = path.stat().st_size
        if size <= 0:
            raise LocalReferenceVideoError(
                f"Local reference video is empty: {value}"
            )
        if size > MAX_DOWNLOAD_BYTES:
            raise LocalReferenceVideoError(
                "Local reference video exceeds the 1 GB safety limit."
            )
        return path

    @classmethod
    def _read_local_video_for_upload(cls, value: str) -> tuple[Path, bytes]:
        path = cls._resolve_local_video_path(value)
        try:
            return path, path.read_bytes()
        except OSError as exc:
            raise LocalReferenceVideoError(
                f"Local reference video cannot be read: {value}"
            ) from exc

    @staticmethod
    def _iter_local_video_upload_chunks(path: Path) -> Generator[bytes, None, None]:
        """Yield one local upload as bounded chunks for signed HTTP storage."""

        try:
            with path.open("rb") as stream:
                while True:
                    chunk = stream.read(CLOUD_UPLOAD_READ_CHUNK_BYTES)
                    if not chunk:
                        break
                    yield chunk
        except OSError as exc:
            raise LocalReferenceVideoError(
                f"Local reference video cannot be read: {path}"
            ) from exc

    @classmethod
    def _require_cloud_https_url(cls, value: Any, *, label: str) -> str:
        text = str(value or "").strip()
        parsed = urlparse(text)
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.fragment
            or cls._is_non_public_http_url(text)
        ):
            raise RuntimeError(
                f"Griptape Cloud returned an invalid public HTTPS {label} URL."
            )
        return text

    @classmethod
    def _read_image_for_cloud_upload(
        cls,
        value: Any,
        *, reference_ordinal: int = 1,
    ) -> tuple[bytes, str, str]:
        """Read one bounded image candidate without changing saved parameters."""

        reference = cls._coerce_reference_value(value)
        text = str(reference).strip()
        if text.startswith("data:"):
            normalized = cls._validate_data_uri("image", text, reference_ordinal=reference_ordinal)
            match = _DATA_URI_PATTERN.fullmatch(normalized)
            if match is None:  # _validate_data_uri already guarantees this.
                raise ValueError("Image data URI is invalid.")
            mime = match.group("mime").lower()
            content = base64.b64decode(match.group("data"), validate=True)
            suffix = next(
                (
                    candidate
                    for candidate, candidate_mime in IMAGE_MIME_BY_SUFFIX.items()
                    if candidate_mime == mime
                ),
                ".img",
            )
            return content, mime, f"reference-image{suffix}"

        try:
            path = Path(File(text).resolve())
        except FileLoadError as exc:
            raise ValueError(
                "Could not resolve image reference in the active Griptape project: "
                f"{text}"
            ) from exc
        if not path.is_file():
            raise ValueError(
                "Image reference file does not exist in the active Griptape "
                f"project: {text}"
            )
        mime = IMAGE_MIME_BY_SUFFIX.get(path.suffix.lower())
        if mime is None:
            raise ValueError(f"Unsupported image file type: {path.name}")
        size = path.stat().st_size
        if size <= 0:
            raise ValueError(f"Image reference is empty: {path}")
        cls._check_reference_image_size(size)
        try:
            return cls._read_validated_local_image(path, mime, reference_ordinal)
        except OSError as exc:
            raise ValueError(f"Image reference cannot be read: {path}") from exc

    @staticmethod
    def _read_validated_local_image(path: Path, suffix_mime: str, reference_ordinal: int = 1) -> tuple[bytes, str, str]:
        # Older saved workflows can reference PNG bytes in a JPEG-named file.
        # Keep the original path and make only the outgoing name/MIME match.
        with path.open("rb") as stream:
            content = stream.read(MAX_IMAGE_BYTES)
        mime = inspect_seedance_image_payload(
            content, media_name=path.name, reference_ordinal=reference_ordinal,
        )["mime_type"]
        if mime == suffix_mime:
            return content, mime, path.name
        suffix = next(suffix for suffix, candidate in IMAGE_MIME_BY_SUFFIX.items() if candidate == mime)
        return content, mime, path.with_suffix(suffix).name

    @staticmethod
    def _append_cloud_upload_proof(url: str, digest: str, size: int) -> str:
        if size <= 0 or "#" in url:
            raise RuntimeError("Griptape Cloud returned an invalid reference for upload proof.")
        # The storage signature covers the original query. Do not parse and rebuild it.
        return f"{url}#hmb-v1={digest}:{size}"

    def _cloud_bytes_download_url(self, value: Any, content: bytes, cloud_proof_v1: bool) -> str:
        url = self._require_cloud_https_url(value, label="download")
        if cloud_proof_v1:
            return self._append_cloud_upload_proof(url, hashlib.sha256(content).hexdigest(), len(content))
        return url

    def _remember_cloud_upload(self, url: str, key: Path) -> str:
        # Some storage drivers return opaque URLs. Bind the exact returned URL
        # to our upload handle in memory until the final wire payload is built.
        if "#hmb-v1=" in url:
            handles = getattr(self, "_hmb_cloud_proof_handles", None)
            if handles is None:
                handles = self._hmb_cloud_proof_handles = {}
            handles[url] = key.as_posix()
        return url

    def _upload_cloud_reference_bytes(
        self, driver: Any, content: bytes, filename: str, *,
        cloud_proof_v1: bool = False, content_type: str | None = None,
        expected_cloud_host: str = "",
        send_upload: Any = None,
    ) -> str:
        remote_path = Path("artifact_url_storage") / uuid4().hex / filename
        self._temporary_video_uploads.append((driver, remote_path))

        create_upload = getattr(driver, "create_signed_upload_url", None)
        create_download = getattr(driver, "create_signed_download_url", None)
        if not callable(create_upload) or not callable(create_download):
            if expected_cloud_host:
                raise _StockDraftPreflightError("This Stock Seedance operation requires signed Cloud uploads.")
            public_url = driver.upload_file(
                path=remote_path,
                file_content=content,
                timeout=120.0,
            )
            return self._remember_cloud_upload(
                self._cloud_bytes_download_url(public_url, content, cloud_proof_v1), remote_path)

        upload = create_upload(remote_path)
        if not isinstance(upload, dict):
            raise RuntimeError(
                "Griptape Cloud returned an invalid signed upload contract."
            )
        method = str(upload.get("method") or "PUT").upper()
        upload_url = self._require_cloud_https_url(
            upload.get("url"),
            label="upload",
        )
        if expected_cloud_host and urlparse(upload_url).netloc != expected_cloud_host:
            raise _StockDraftPreflightError("The signed upload does not match the project's Stock Cloud host.")
        if method not in {"PUT", "POST"}:
            raise RuntimeError("Griptape Cloud returned an invalid upload method.")
        signed_headers = dict(upload.get("headers") or {})
        signed_header_names = {str(key).lower() for key in signed_headers}
        azure_upload = method == "PUT" and (
            (urlparse(upload_url).hostname or "").endswith(".blob.core.windows.net")
            or "x-ms-blob-type" in signed_header_names
        )
        headers = {str(key): str(value) for key, value in signed_headers.items()}
        if content_type and azure_upload and "authorization" not in signed_header_names:
            # SAS URLs keep their original signature. Azure persists the explicit blob MIME.
            blob_type_headers = {"content-type", "x-ms-blob-content-type"}
            headers = {key: value for key, value in headers.items() if key.lower() not in blob_type_headers}
            headers.update({"Content-Type": content_type, "x-ms-blob-content-type": content_type})
        headers = {key: value for key, value in headers.items() if key.lower() != "content-length"}
        headers["Content-Length"] = str(len(content))
        response = (send_upload or httpx.request)(
            method,
            upload_url,
            content=content,
            headers=headers,
            timeout=120.0,
            follow_redirects=False,
            trust_env=False,
        )
        response.raise_for_status()
        return self._remember_cloud_upload(
            self._cloud_bytes_download_url(create_download(remote_path), content, cloud_proof_v1), remote_path)

    def _upload_local_video_to_griptape_cloud(
        self,
        driver: GriptapeCloudStorageDriver,
        local_path: Path,
        remote_path: Path,
        *,
        cloud_proof_v1: bool = False,
        expected_cloud_host: str = "",
        send_upload: Any = None,
    ) -> str:
        """Stream through the driver's signed URL, with legacy fallback.

        Griptape Nodes 0.95 exposes signed upload/download methods, while older
        compatible drivers expose only ``upload_file(bytes)``.  Prefer the
        streaming contract so a large reference does not require a second
        whole-file bytes allocation; retain the legacy path for old hosts and
        test doubles.
        """

        create_upload = getattr(driver, "create_signed_upload_url", None)
        create_download = getattr(driver, "create_signed_download_url", None)
        if not callable(create_upload) or not callable(create_download):
            if expected_cloud_host:
                raise _StockDraftPreflightError("This Stock Seedance operation requires signed Cloud uploads.")
            _path, content = self._read_local_video_for_upload(str(local_path))
            public_url = driver.upload_file(
                path=remote_path,
                file_content=content,
                timeout=120.0,
            )
            return self._cloud_bytes_download_url(public_url, content, cloud_proof_v1)

        upload = create_upload(remote_path)
        if not isinstance(upload, dict):
            raise RuntimeError(
                "Cloud storage returned an invalid signed upload contract."
            )
        method = str(upload.get("method") or "PUT").upper()
        upload_url = self._require_cloud_https_url(
            upload.get("url"),
            label="upload",
        )
        if expected_cloud_host and urlparse(upload_url).netloc != expected_cloud_host:
            raise _StockDraftPreflightError("The signed upload does not match the project's Stock Cloud host.")
        if method not in {"PUT", "POST"}:
            raise RuntimeError(
                "Cloud storage returned an invalid signed upload method."
            )
        headers = {
            str(key): str(value)
            for key, value in dict(upload.get("headers") or {}).items()
            if str(key).lower() != "content-length"
        }
        upload_size = local_path.stat().st_size
        headers["Content-Length"] = str(upload_size)
        digest = hashlib.sha256() if cloud_proof_v1 else None
        consumed_size = 0

        def measured_chunks(chunks: Iterator[bytes]) -> Iterator[bytes]:
            nonlocal consumed_size
            assert digest is not None
            for chunk in chunks:
                digest.update(chunk)
                consumed_size += len(chunk)
                yield chunk

        with closing(self._iter_local_video_upload_chunks(local_path)) as chunks:
            response = (send_upload or httpx.request)(
                method,
                upload_url,
                content=measured_chunks(chunks) if digest is not None else chunks,
                headers=headers,
                timeout=120.0,
                follow_redirects=False,
                trust_env=False,
            )
        response.raise_for_status()
        if digest is not None and consumed_size != upload_size:
            raise RuntimeError("Griptape Cloud did not receive the complete video reference upload body.")
        url = self._require_cloud_https_url(create_download(remote_path), label="download")
        if digest is not None:
            return self._append_cloud_upload_proof(url, digest.hexdigest(), consumed_size)
        return url

    def _upload_local_video_to_tos(
        self,
        local_path: Path,
        params: dict[str, Any],
        context: tuple[Any, Any, str],
        *,
        media_name: str | None = None,
        content_type: str | None = None,
    ) -> str:
        """Reuse a verified reference or create its shared content-addressed object."""
        tos_module, client, bucket_name = context
        name = media_name or local_path.name
        content_type = content_type or mimetypes.guess_type(name)[0] or "video/mp4"
        suffix = {"image/jpeg": ".jpg", "audio/mpeg": ".mp3"}.get(content_type)
        suffix = suffix or mimetypes.guess_extension(content_type) or Path(name).suffix.lower() or ".mp4"
        size = local_path.stat().st_size
        with local_path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        key = f"{TOS_TEMP_OBJECT_PREFIX}/{digest[:32]}{suffix}"
        object_key = client.reuse_or_create_object(
            bucket_name, key, str(local_path), content_type=content_type, size=size, digest=digest,
        )
        signed = client.pre_signed_url(
            tos_module.HttpMethodType.Http_Method_Get,
            bucket_name,
            object_key,
            expires=int(params["tos_url_validity_seconds"]),
        )
        signed_url = str(getattr(signed, "signed_url", "") or "").strip()
        parsed = urlparse(signed_url)
        if (parsed.scheme != "https" or parsed.netloc != params["_hmb_tos_reference_host"]
                or parsed.path != f"/{object_key}" or not parsed.query or parsed.fragment):
            raise RuntimeError("TOS did not return a signed HTTPS URL for the approved object.")
        # Shared objects can be used by a different job or process. Never put
        # them in the render's tempfile deletion lease.
        return self._append_cloud_upload_proof(signed_url, digest, size)

    @contextmanager
    def _cloud_reference_source(self, kind: str, value: Any) -> Iterator[str]:
        text = str(self._coerce_reference_value(value)).strip()
        if text.startswith("asset://"):
            raise ValueError("공급자 asset:// ID만으로는 원본을 읽을 수 없습니다. 원본 파일이나 다운로드 URL을 연결하세요.")
        if not text.startswith(("http://", "https://")):
            yield text
            return

        # Do not forward a third-party link or a private authorization header to Ark.
        limits = {"image": MAX_IMAGE_BYTES - 1, "video": MAX_DOWNLOAD_BYTES, "audio": MAX_AUDIO_BYTES}
        suffix = Path(urlparse(text).path).suffix.lower()
        with TemporaryDirectory(prefix="hmb-cloud-input-") as folder:
            path = Path(folder) / "reference"
            with path.open("wb") as stream:
                try:
                    asyncio.run(self._download_external_media(
                        text, accept=f"{kind}/*,application/octet-stream", max_bytes=limits[kind],
                        media_label=f"Reference {kind}", destination=stream,
                    ))
                except (ValueError, OSError, RuntimeError, httpx.HTTPError) as exc:
                    if kind == "image" and isinstance(exc, _MediaDownloadSizeLimitError):
                        raise
                    raise ConnectionError("참조 파일 다운로드 실패") from exc
            if kind == "image":
                suffix = suffix if suffix in IMAGE_MIME_BY_SUFFIX else ".png"
            elif kind == "video":
                suffix = suffix if suffix in {".mp4", ".mov", ".webm", ".mkv"} else ".mp4"
            elif suffix not in AUDIO_MIME_BY_SUFFIX:
                with path.open("rb") as stream:
                    header = stream.read(12)
                if header.startswith(b"RIFF") and header[8:12] == b"WAVE":
                    suffix = ".wav"
                elif header.startswith(b"ID3") or (len(header) >= 2 and header[0] == 255 and header[1] & 224 == 224):
                    suffix = ".mp3"
                else:
                    raise ValueError("External reference audio must be WAV or MP3.")
            yield str(path.rename(path.with_suffix(suffix)))

    @classmethod
    def _read_cloud_reference_audio(cls, source: str) -> tuple[bytes, str]:
        if source.startswith("data:"):
            inline = cls._validate_data_uri("audio", source)
            prefix, encoded = inline.split(",", 1)
            suffix = next(ext for ext, mime in AUDIO_MIME_BY_SUFFIX.items() if prefix == f"data:{mime};base64")
            return base64.b64decode(encoded, validate=True), "reference" + suffix
        path = Path(File(source).resolve())
        if path.suffix.lower() not in AUDIO_MIME_BY_SUFFIX or not path.is_file():
            raise ValueError("Reference audio must be an existing WAV or MP3 file.")
        with path.open("rb") as stream:
            content = stream.read(MAX_AUDIO_BYTES + 1)
        if not 0 < len(content) <= MAX_AUDIO_BYTES:
            raise ValueError("Reference audio must be nonempty and no larger than 15 MiB.")
        return content, path.name

    @staticmethod
    def _check_reference_track(source_args: list[str], track: str, content: bytes | None = None, *, stream: str = "") -> None:
        """Require one decodable frame. FFmpeg also handles hosts without ffprobe."""
        from _hmb_video_tools import _find_ffmpeg
        subprocess.run(
            [_find_ffmpeg(), "-nostdin", "-v", "error", "-xerror", "-abort_on", "empty_output",
             "-protocol_whitelist", "file,pipe", *source_args, "-map", stream or f"0:{track}:0",
             f"-frames:{track}", "1", "-f", "null", "-"],
            input=content, stdin=subprocess.DEVNULL if content is None else None,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    @classmethod
    def _reference_display_filename(cls, value: Any) -> str:
        name = ""
        try:
            raw = str(cls._coerce_reference_value(value))
            if isinstance(value, dict):
                name = value.get("filename") or value.get("file_name") or value.get("name") or ""
            if not isinstance(name, str) or not name:
                if raw.startswith(("http://", "https://", "asset://")):
                    name = unquote(urlparse(raw).path.rsplit("/", 1)[-1])
                elif not raw.startswith("data:") and "://" not in raw:
                    name = raw.replace("\\", "/").rsplit("/", 1)[-1]
        except (ValueError, TypeError, UnicodeError):
            name = ""
        if not isinstance(name, str) or not re.fullmatch(
            r"[\w .()+\[\]-]{1,150}\.(?:png|jpe?g|webp|gif|bmp|tiff?|avif|heic|exr|"
            r"mp4|mov|m4v|webm|mkv|avi|wav|mp3|aac|flac|m4a|ogg|aiff?)", name, re.IGNORECASE,
        ):
            name = "파일명 미제공"
        return name

    @classmethod
    def _reference_intake_error(
        cls, field: str, kind: str, slot: int, name: str, exc: Exception,
    ) -> ValueError:
        title = {"first_frame": "첫 프레임", "last_frame": "마지막 프레임",
                 "image_urls": "참조 이미지", "video_urls": "참조 영상", "audio_urls": "참조 오디오"}[field]
        if field.endswith("_urls"):
            title = f"{title} {slot}번"
        message = f"{title} ({name}) · {cls._reference_intake_guidance(kind, exc)}"
        if isinstance(exc, SeedanceImageLimitError):
            return SeedanceImageLimitError(exc.code, message, exc.details)
        if kind == "image" and isinstance(exc, _MediaDownloadSizeLimitError):
            return SeedanceImageLimitError("SEEDANCE_IMAGE_BYTE_LIMIT", message, {})
        return ValueError(message)

    @staticmethod
    def _reference_intake_guidance(kind: str, exc: Exception) -> str:
        if isinstance(exc, _RestoredImageChanged):
            return "검증 후 참조 이미지 원본이 변경됐습니다. 원본 이미지를 다시 선택하세요."
        code = getattr(exc, "code", "")
        if code == "SEEDANCE_IMAGE_PIXEL_LIMIT":
            d = exc.details
            return (f"이미지는 {d['width']}×{d['height']} ({d['pixels']:,}픽셀)이며 한도는 {d['max_pixels']:,}픽셀입니다. "
                    f"가로·세로 300~6,000px, {d['max_pixels']:,}픽셀 이하로 줄인 복사본을 첨부하세요.")
        if code == "SEEDANCE_IMAGE_BYTE_LIMIT" or "smaller than" in str(exc) or "safety limit" in str(exc):
            if kind == "image":
                size = getattr(exc, "details", {}).get("bytes")
                reason = f"파일 용량은 {size:,}바이트입니다." if isinstance(size, int) else "파일 용량이 한도를 초과했습니다."
                return f"{reason} {MAX_IMAGE_BYTES:,}바이트 미만으로 줄인 복사본을 다시 첨부하세요."
            return "파일이 허용 용량을 초과합니다. 용량을 줄인 복사본을 첨부하세요."
        if code == "SEEDANCE_IMAGE_VALIDATOR_UNAVAILABLE" or "FFmpeg is not available" in str(exc):
            return "PC에 미디어 검사 도구가 없습니다. 도구를 복구한 뒤 같은 파일로 다시 시도하세요."
        if isinstance(exc, subprocess.TimeoutExpired):
            return "PC에서 파일 검사 시간이 초과되었습니다. 파일을 로컬에 복사한 뒤 다시 시도하세요."
        if isinstance(exc, (FileLoadError, FileNotFoundError, PermissionError)) or "does not exist" in str(exc):
            return "파일을 열 수 없습니다. 원본 파일의 위치와 읽기 권한을 확인한 뒤 다시 첨부하세요."
        if isinstance(exc, httpx.HTTPError) or isinstance(exc, ConnectionError):
            return "파일을 내려받지 못했습니다. 열 수 있는 원본 파일이나 새 다운로드 주소를 연결하세요."
        if "asset://" in str(exc):
            return "asset:// ID만으로는 원본을 읽을 수 없습니다. 원본 파일이나 다운로드 주소를 연결하세요."
        if isinstance(exc, _UnsupportedOriginalVideoError):
            return str(exc)
        return {"image": "이미지 픽셀을 읽을 수 없습니다. 정상적으로 열리는 원본 이미지를 다시 첨부하세요.",
                "video": "영상 트랙을 읽을 수 없습니다. 재생되는 동영상 파일을 이 슬롯에 다시 첨부하세요.",
                "audio": "음성 트랙을 읽을 수 없습니다. 재생되는 WAV 또는 MP3를 이 슬롯에 다시 첨부하세요."}[kind]

    def _prepare_video_references_for_run(
        self, params: dict[str, Any], cloud_driver: Any = _CLOUD_DRIVER_UNSET,
        managed_tos: tuple[_HMBAIBrokerBridge, str] | None = None,
    ) -> dict[str, Any]:
        """Validate provider references and stage inputs that need Cloud storage."""
        self._assert_operation_project_selection()
        params = params.copy()
        display = params.pop("_hmb_intake_display_sources", None)
        restored_digests = params.pop("_hmb_only_restored_image_digests", {})
        use_managed_tos = params.pop("_hmb_managed_tos_upload", False) is True
        cloud_proof_v1 = params.get("_hmb_cloud_reference_proof_v1") is True
        mixed_references = params.get("_hmb_stock_mixed_references") is True
        use_tos = params.get("local_video_upload_service") == LOCAL_VIDEO_UPLOAD_TOS
        if mixed_references:
            from _hmb_seedance_stock_request import is_provider_asset_url, is_public_reference_url
        upload_options = ({"expected_cloud_host": _STOCK_DRAFT_CLOUD_HOST}
                          if params.get("_hmb_stock_settings_required") is True else {})
        images = [params.get("first_frame"), params.get("last_frame"), *(params.get("reference_images") or [])]
        videos = self._generation_video_reference_values(params)
        audio = params.get("reference_audio") or []
        model = params.get("model_id")
        task = params.get(TASK_PARAMETER)
        video_task = task in (TASK_VIDEO_EDITING, TASK_VIDEO_EXTENSION, TASK_REFERENCE_TO_VIDEO)

        def source_key(kind: str, value: Any) -> tuple[str, str]:
            text = str(self._coerce_reference_value(value)).strip()
            if not text.startswith(("http://", "https://", "asset://", "data:")):
                text = os.path.normcase(os.path.normpath(str(File(text).resolve())))
            return kind, text

        with ExitStack() as scratch:
            # Acquire and check every input before issuing the first upload. Keep
            # video files open to the preparation scope and bound in-memory bytes.
            prepared: dict[tuple[str, str], tuple[bytes | Path, str, str | None]] = {}
            direct: dict[tuple[str, str], str] = {}
            video_durations: dict[tuple[str, str], int] = {}
            video_slot_durations: dict[int, int] = {}
            memory_left = MAX_IMAGE_BYTES
            spill_dir = None
            fields = (("first_frame", "image", images[:1]), ("last_frame", "image", images[1:2]),
                      ("image_urls", "image", images[2:]), ("video_urls", "video", videos),
                      ("audio_urls", "audio", audio))
            local_slots = []
            remote_slots = []
            for field, kind, values in fields:
                selected = (value for value in values if self._has_reference_value(value))
                for index, value in enumerate(selected):
                    # Invalid local media should be reported before any remote GET.
                    try:
                        raw = str(self._coerce_reference_value(value)).strip()
                    except (TypeError, ValueError):
                        raw = ""
                    slots = remote_slots if raw.startswith(("https://", "http://")) else local_slots
                    slots.append((field, kind, index, value))
            for field, kind, index, value in (*local_slots, *remote_slots):
                try:
                    key = source_key(kind, value)
                    if key in direct:
                        continue
                    raw = key[1]
                    if mixed_references and raw.startswith(("asset://", "https://", "http://")):
                        if not (is_provider_asset_url(raw) if raw.startswith("asset://") else is_public_reference_url(raw)):
                            raise ValueError("참조는 공개 HTTPS 주소 또는 회사 Ark의 asset:// ID여야 합니다.")
                        if urlparse(raw).hostname != _STOCK_DRAFT_CLOUD_HOST:
                            direct[key] = raw
                            continue
                    if not use_tos and mixed_references and kind == "audio" and raw.startswith("data:"):
                        content, name = self._read_cloud_reference_audio(raw)
                        self._check_reference_track(["-f", Path(name).suffix[1:], "-i", "pipe:0"], "a", content)
                        mime = AUDIO_MIME_BY_SUFFIX[Path(name).suffix]
                        direct[key] = f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}"
                        continue
                    if kind == "video":
                        if key not in video_durations:
                            source = scratch.enter_context(self._cloud_reference_source(kind, value))
                            path = self._resolve_local_video_path(source)
                            staged, duration = scratch.enter_context(self._reference_video_upload_path(
                                path, model, editing=task == TASK_VIDEO_EDITING,
                                output_resolution=params.get("resolution") if video_task else None,
                            ))
                            video_durations[key] = duration
                            prepared[key] = staged, staged.name, None
                        video_slot_durations[index] = video_durations[key]
                        continue
                    if key in prepared:
                        continue
                    source = scratch.enter_context(self._cloud_reference_source(kind, value))
                    if kind == "image":
                        content, mime, name = self._read_image_for_cloud_upload(source, reference_ordinal=index + 1)
                        expected_digest = restored_digests.get(str(value))
                        if expected_digest and hashlib.sha256(content).hexdigest() != expected_digest:
                            raise _RestoredImageChanged()
                    else:
                        content, name = self._read_cloud_reference_audio(source)
                        mime = None
                        self._check_reference_track(["-f", Path(name).suffix[1:].lower(), "-i", "pipe:0"], "a", content)
                    if len(content) <= memory_left:
                        prepared[key] = content, name, mime
                        memory_left -= len(content)
                    else:
                        if spill_dir is None:
                            spill_dir = Path(scratch.enter_context(TemporaryDirectory(prefix="hmb-render-inputs-")))
                        staged = spill_dir / str(len(prepared))
                        staged.write_bytes(content)
                        prepared[key] = staged, name, mime
                    del content
                except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, FileLoadError, httpx.HTTPError) as exc:
                    if display is None:
                        display = self._cloud_reference_display_sources(params, include_widget_slots=False)
                    slot, name = display.get((field, index), (index + 1, "파일명 미제공"))
                    if name == "파일명 미제공":
                        with suppress(ValueError, TypeError):
                            raw = str(self._coerce_reference_value(value))
                            if not raw.startswith("data:") and "://" not in raw:
                                basename = raw.replace("\\", "/").rsplit("/", 1)[-1]
                                if re.fullmatch(r"[\w .()+\[\]-]{1,150}\.[\w]{1,12}", basename):
                                    name = basename
                    raise self._reference_intake_error(field, kind, slot, name, exc) from exc
            # The broker totals wire slots in selection order, including repeated sources.
            total_video_duration = 0
            for index, value in enumerate(videos):
                total_video_duration += video_slot_durations.get(index, 0)
                if total_video_duration > 30_000_000:
                    if display is None:
                        display = self._cloud_reference_display_sources(params, include_widget_slots=False)
                    slot, name = display.get(
                        ("video_urls", index), (index + 1, self._reference_display_filename(value)),
                    )
                    seconds = f"{total_video_duration / 1_000_000:.6f}".rstrip("0").rstrip(".")
                    reason = _UnsupportedOriginalVideoError(
                        f"여기까지 참조 영상 합계가 {seconds}초입니다. 참조 영상 합계를 30초 이하로 줄이세요."
                    )
                    raise self._reference_intake_error("video_urls", "video", slot, name, reason)
            uploaded: dict[tuple[str, str], str] = {}
            tos_context = None
            tos_spool = None
            if prepared and use_tos:
                if not cloud_proof_v1 or not params.get("_hmb_tos_reference_host"):
                    raise RuntimeError("선택한 브로커에서 TOS 참조 파일 검증을 활성화해야 합니다.")
                if use_managed_tos:
                    if managed_tos is None:
                        raise _BrokerProtocolError("The managed TOS upload has no authenticated Broker context.")
                    from _hmb_managed_tos import stage_references

                    bridge, auth_digest = managed_tos

                    def token_digest() -> str:
                        return hashlib.sha256(bridge._load_access_token().encode("utf-8")).hexdigest()

                    auth_digest = auth_digest or token_digest()

                    def check_live() -> None:
                        if self.is_cancellation_requested or not self._runtime_node_is_live(require_registered=True):
                            raise asyncio.CancelledError()
                        self._assert_operation_project_selection()
                        if token_digest() != auth_digest:
                            raise _BrokerAuthenticationError("The Broker account changed during managed TOS upload.")

                    entries = {}
                    for field, kind, values in fields:
                        for value in values:
                            if not self._has_reference_value(value):
                                continue
                            key = source_key(kind, value)
                            if key in prepared and key not in entries:
                                blob, name, mime = prepared[key]
                                suffix = Path(name).suffix.lower()
                                if kind == "audio":
                                    mime = "audio/mpeg" if suffix == ".mp3" else "audio/wav"
                                elif kind == "video":
                                    mime = "video/quicktime" if suffix == ".mov" else "video/mp4"
                                entries[key] = (field, mime, blob)
                    urls = stage_references(bridge, host=params["_hmb_tos_reference_host"],
                                            expected_auth_digest=auth_digest,
                                            entries=list(entries.values()), check_live=check_live)
                    uploaded.update(zip(entries, urls, strict=True))
                else:
                    tos_context = self._create_tos_storage_context(params)
                    scratch.callback(tos_context[1].close)
            elif prepared:
                if cloud_driver is _CLOUD_DRIVER_UNSET:
                    cloud_driver = self._create_gt_cloud_storage_driver()
                if cloud_driver is None:
                    raise RuntimeError("Griptape Cloud 저장소에 연결할 수 없습니다. 로그인과 버킷 설정을 확인하세요.")

            upload_client = None

            def send_cloud_upload(method, url, *, trust_env, **kwargs):
                nonlocal upload_client
                if upload_client is None:
                    upload_client = scratch.enter_context(httpx.Client(trust_env=trust_env))
                # Signed destinations do not receive ambient application cookies.
                upload_client.cookies.clear()
                return upload_client.request(method, url, **kwargs)

            def upload_once(kind: str, value: Any) -> str:
                nonlocal tos_spool
                key = source_key(kind, value)
                if key in direct:
                    return direct[key]
                if key not in uploaded:
                    blob, name, mime = prepared.pop(key)
                    if tos_context is not None:
                        if isinstance(blob, bytes):
                            if tos_spool is None:
                                tos_spool = Path(scratch.enter_context(TemporaryDirectory(prefix="hmb-tos-reference-")))
                            staged = tos_spool / uuid4().hex
                            staged.write_bytes(blob)
                        else:
                            staged = blob
                        uploaded[key] = self._upload_local_video_to_tos(
                            staged, params, tos_context, media_name=name, content_type=mime,
                        )
                    elif kind == "video":
                        remote = Path("artifact_url_storage") / uuid4().hex / name
                        self._temporary_video_uploads.append((cloud_driver, remote))
                        url = self._upload_local_video_to_griptape_cloud(
                            cloud_driver, blob, remote, cloud_proof_v1=cloud_proof_v1,
                            send_upload=send_cloud_upload, **upload_options,
                        )
                        uploaded[key] = self._remember_cloud_upload(url, remote)
                    else:
                        content = blob.read_bytes() if isinstance(blob, Path) else blob
                        uploaded[key] = self._upload_cloud_reference_bytes(
                            cloud_driver, content, name, cloud_proof_v1=cloud_proof_v1, content_type=mime,
                            send_upload=send_cloud_upload, **upload_options,
                        )
                return uploaded[key]

            for index, value in enumerate(images):
                if self._has_reference_value(value):
                    images[index] = upload_once("image", value)
            video_urls = [upload_once("video", value) for value in videos]
            audio_urls = [upload_once("audio", value) for value in audio]
        first, last, *references = images
        return dict(
            params, first_frame=first, last_frame=last, reference_images=references,
            video_references=video_urls, reference_audio=audio_urls,
        )

    def _generation_video_reference_values(self, params: dict[str, Any]) -> list[Any]:
        slots = [value for value in params.get("video_reference_slots") or [] if self._has_reference_value(value)]
        return slots or [value for value in params.get("video_references") or [] if self._has_reference_value(value)]

    def _cloud_reference_display_sources(self, params: dict, *, include_widget_slots: bool = True) -> dict:
        """Map Broker indices to authored slots without retaining paths, credentials or signed URLs."""
        videos = params.get("video_reference_slots") or []
        legacy_video_slots = any(self._has_reference_value(value) for value in videos)
        if not legacy_video_slots:
            videos = params.get("video_references") or []
        list_inputs = {"image_urls": "reference_images", "audio_urls": "reference_audio"}
        if not legacy_video_slots:
            list_inputs["video_urls"] = VIDEO_REFERENCES_PARAMETER
        image_shot_slots = {}
        for record in params.get("_hmb_shot_image_sources", ()):
            if record["provider_reference"]:
                image_shot_slots.setdefault(
                    record["provider_reference"], int(record["shot_reference"].removeprefix("@image")),
                )
        sources = {}
        for field, values in (
            ("first_frame", [params.get("first_frame")]), ("last_frame", [params.get("last_frame")]),
            ("image_urls", params.get("reference_images") or []), ("video_urls", videos),
            ("audio_urls", params.get("reference_audio") or []),
        ):
            if include_widget_slots and values and field in list_inputs:
                # The wire array omits empty widget rows. Use the authored slot numbers
                # only if that widget supplied this exact ordered selection for the shot.
                slots = self._get_list_input(list_inputs[field], include_empty=True)
                if len(slots) > len(values) and [v for v in slots if self._has_reference_value(v)] == list(values):
                    values = slots
            wire_index = 0
            for slot, value in enumerate(values, 1):
                if not self._has_reference_value(value):
                    continue
                name = self._reference_display_filename(value)
                if field == "image_urls":
                    slot = image_shot_slots.get(f"@image{wire_index + 1}", slot)
                sources[field, wire_index] = (slot, name)
                wire_index += 1
        return sources

    @staticmethod
    @contextmanager
    def _reference_video_upload_path(
        path: Path, model_id: Any, *, editing: bool = False, output_resolution: str | None = None,
    ) -> Iterator[tuple[Path, int]]:
        """Validate the source and prepare the actual reference for the requested output size."""
        from fractions import Fraction
        from _hmb_video_tools import probe_video

        if model_id != SEEDANCE_2_5_MODEL_ID:
            raise ValueError("Only Seedance 2.5 can prepare a new video render.")
        if not 0 < path.stat().st_size <= SEEDANCE_REFERENCE_VIDEO_MAX_BYTES:
            raise _UnsupportedOriginalVideoError(
                f"참조 영상은 {SEEDANCE_REFERENCE_VIDEO_MAX_BYTES:,}바이트 이하의 비어 있지 않은 파일이어야 합니다."
            )
        # Both MP4 and MOV use the same FFmpeg demuxer. Do not allow playlist
        # or image demuxers to reinterpret a file with a movie extension.
        formats = "mov,mp4,m4a,3gp,3g2,mj2"
        if path.suffix.lower() not in {".mp4", ".mov"}:
            raise _UnsupportedOriginalVideoError(
                "Seedance 2.5에는 H.264 또는 HEVC로 저장한 MP4/MOV 원본을 첨부하세요."
            )
        metadata = probe_video(path, allowed_formats=formats)
        if metadata.get("video_codec") not in {"h264", "hevc"}:
            raise _UnsupportedOriginalVideoError(
                "Seedance 2.5에는 H.264 또는 HEVC로 저장한 MP4/MOV 원본을 첨부하세요."
            )
        # Accept fractional rates around 24 fps without rewriting the source.
        frame_rate = metadata["frame_rate"]
        if not SEEDANCE_REFERENCE_VIDEO_MIN_FPS <= frame_rate <= SEEDANCE_REFERENCE_VIDEO_MAX_FPS:
            raise _UnsupportedOriginalVideoError(
                f"참조 영상은 {frame_rate:g}fps입니다. 23.8~60fps 범위의 영상 원본을 첨부하세요."
            )
        try:
            duration = Fraction(str(metadata.get("duration_text", metadata["duration"])))
        except (ValueError, ZeroDivisionError):
            raise _UnsupportedOriginalVideoError("참조 영상의 길이를 확인할 수 없습니다.") from None
        min_duration = 4 if editing else 2
        if not min_duration <= duration <= 30:
            raise _UnsupportedOriginalVideoError(
                f"참조 영상 길이는 {float(duration):g}초입니다. {min_duration}~30초인 영상 원본을 첨부하세요."
            )
        width, height = metadata["width"], metadata["height"]
        if not (
            300 <= min(width, height) <= max(width, height) <= 6000
            and 407_696 <= width * height <= 8_847_360
            and .4 <= width / height <= 2.5
        ):
            raise _UnsupportedOriginalVideoError(
                f"영상 크기는 {width}×{height}px입니다. 각 변 300~6,000px, 총 407,696~8,847,360픽셀, "
                "가로·세로 비율 0.4~2.5인 원본을 첨부하세요."
            )
        source_args = ["-format_whitelist", formats, "-i", str(path)]
        stream = f"0:{metadata['video_stream_index']}"
        microseconds = duration * 1_000_000
        rounded_duration = -(-microseconds.numerator // microseconds.denominator)
        if output_resolution == "1080p" and (max(width, height) > 1920 or min(width, height) > 1080):
            # Fit the reference to the requested output without changing the file
            # selected in Load Video. Other output resolutions keep their source.
            with TemporaryDirectory(prefix="hmb-reference-1080-") as temporary:
                staged = Path(temporary) / (path.stem + "-reference-1080p-h264-faststart.mp4")
                HMBSeedanceGeneration._prepare_1080p_reference_copy(path, staged, metadata, formats)
                yield staged, rounded_duration
            return
        HMBSeedanceGeneration._check_reference_track(source_args, "v", stream=stream)
        yield path, rounded_duration

    @staticmethod
    def _prepare_1080p_reference_copy(path: Path, staged: Path, source: dict[str, Any], formats: str) -> None:
        from _hmb_video_tools import _find_ffmpeg, probe_video

        width, height = source["width"], source["height"]
        box = "1920:1080" if width >= height else "1080:1920"
        scale = f"scale={box}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos"
        command = [
            shutil.which("ffmpeg") or _find_ffmpeg(), "-nostdin", "-v", "error", "-xerror", "-n",
            "-format_whitelist", formats, "-protocol_whitelist", "file,pipe", "-noautorotate", "-i", str(path),
            "-map", f"0:{source['video_stream_index']}", "-map", "0:a?", "-vf", scale, "-fps_mode", "passthrough",
            "-c:v", "libx264", "-threads", "6", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-maxrate", "5000000", "-bufsize", "10000000", "-c:a", "aac", "-movflags", "+faststart", str(staged),
        ]
        try:
            subprocess.run(command, check=True, timeout=180, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as exc:
            raise _UnsupportedOriginalVideoError("1080p 참조 영상의 전송 사본을 만들지 못했습니다.") from exc
        result = probe_video(staged, allowed_formats=formats)
        if (not 0 < staged.stat().st_size <= SEEDANCE_REFERENCE_VIDEO_MAX_BYTES
                or result["video_codec"] != "h264" or result["pixel_format"] != "yuv420p"
                or max(result["width"], result["height"]) > 1920 or min(result["width"], result["height"]) > 1080
                or abs(result["width"] * height - result["height"] * width) > 2 * max(width, height)
                or result["has_audio"] != source["has_audio"]
                or abs(result["frame_rate"] - source["frame_rate"]) > 0.001
                or abs(result["duration"] - source["duration"]) > 0.001):
            raise _UnsupportedOriginalVideoError("1080p 참조 영상 전송 사본의 영상 규격 또는 재생 시간이 일치하지 않습니다.")
        HMBSeedanceGeneration._check_reference_track(["-format_whitelist", formats, "-i", str(staged)], "v",
                                                    stream=f"0:{result['video_stream_index']}")


    @staticmethod
    def _delete_temporary_video_uploads(
        uploads: list[tuple[GriptapeCloudStorageDriver, Path]],
    ) -> None:
        for driver, remote_path in uploads:
            with suppress(Exception):
                driver.delete_file(remote_path)

    @staticmethod
    def _delete_temporary_tos_video_uploads(
        uploads: list[tuple[Any, str, str]],
    ) -> None:
        clients: dict[int, Any] = {}
        for client, bucket_name, object_key in uploads:
            clients[id(client)] = client
            with suppress(Exception):
                client.delete_object(bucket_name, object_key)
        for client in clients.values():
            close = getattr(client, "close", None)
            if callable(close):
                with suppress(Exception):
                    close()

    def _cleanup_temporary_video_uploads(self) -> None:
        # Only preparation-local, never-submitted objects remain on these
        # lists. Accepted/possibly accepted objects belong to a process lease.
        self._hmb_cloud_proof_handles = {}
        uploads = list(reversed(self._temporary_video_uploads))
        self._temporary_video_uploads = []
        self._delete_temporary_video_uploads(uploads)
        tos_uploads = list(reversed(self._temporary_tos_video_uploads))
        self._temporary_tos_video_uploads = []
        self._delete_temporary_tos_video_uploads(tos_uploads)

    def _defer_temporary_video_upload_cleanup(self) -> None:
        """Hold unknown inputs; a timer is not evidence of remote completion."""
        self._hmb_cloud_proof_handles = {}
        uploads = list(reversed(self._temporary_video_uploads))
        self._temporary_video_uploads = []
        tos_uploads = list(reversed(self._temporary_tos_video_uploads))
        self._temporary_tos_video_uploads = []
        _reference_leases.hold_unscoped(uploads, tos_uploads)

    def _bind_temporary_reference_lease(self, bridge: Any, origin: str, client_id: str,
                                        wire_payload: dict[str, Any] | None = None, *, scope: str = "video") -> str:
        principal_scope = getattr(bridge, "_reference_principal_scope", None)
        with principal_scope() if callable(principal_scope) else nullcontext("") as principal:
            identifier = _reference_leases.acquire(origin=origin, principal=principal,
                client_request_id=client_id, cloud=self._temporary_video_uploads,
                tos=self._temporary_tos_video_uploads, scope=scope,
                wire_payload=wire_payload, proof_handles=getattr(self, "_hmb_cloud_proof_handles", {}))
        self._hmb_reference_upload_lease_id = identifier
        self._hmb_reference_upload_origin = origin
        self._hmb_reference_upload_bridge = bridge
        self._hmb_reference_upload_client_id = client_id
        # Transfer ownership only after the metadata journal is durable.
        self._temporary_video_uploads = []
        self._temporary_tos_video_uploads = []
        self._hmb_cloud_proof_handles = {}
        return identifier

    def _reject_unsubmitted_reference_lease(self) -> None:
        uploads, tos = _reference_leases.reject_unsubmitted(getattr(self, "_hmb_reference_upload_lease_id", ""))
        self._delete_temporary_video_uploads(uploads)
        self._delete_temporary_tos_video_uploads(tos)

    def _observe_reference_lease(self, response: Any, *, bridge: Any, origin: str, requested_id: str,
                                 identifier: str = "", private_scope: bool = False) -> None:
        """Private cleanup only: never restore credentials or publish UI here."""
        try:
            if not private_scope:
                self._normalize_broker_task(response, fallback_job_id=requested_id, server_url=origin)
            identifier = identifier or getattr(self, "_hmb_reference_upload_lease_id", "")
            principal_scope = getattr(bridge, "_reference_principal_scope", None)
            with principal_scope(response) if callable(principal_scope) else nullcontext("") as principal:
                uploads, tos = _reference_leases.observe(identifier, origin=origin, principal=principal,
                    requested_id=requested_id, response=response)
        except (OSError, ValueError, TypeError, _BrokerError):
            # An unavailable journal or malformed lookup cannot authorize
            # deletion. The process-owned handles remain held for remote TTL.
            return
        self._delete_temporary_video_uploads(uploads)
        self._delete_temporary_tos_video_uploads(tos)

    def _observe_reference_lease_response(self, response: Any, bridge: Any, origin: str,
                                        requested_id: str, identifier: str) -> None:
        self._observe_reference_lease(response, bridge=bridge, origin=origin,
            requested_id=requested_id, identifier=identifier)

    async def _recover_gateway_timed_out_submission(
        self, bridge: Any, broker_origin: str, client_request_id: str, *,
        preparing_only: bool = False, expected_job_id: str = "",
    ) -> dict[str, Any] | None:
        """Look up the durable reservation for the exact key used by the create call."""
        # Refresh can wait behind the Broker's in-flight provider poll. A
        # short first lookup keeps fast responses fast; allow one longer lookup
        # of the same reservation when the first one misses or times out.
        for timeout in (6.0, 30.0):
            if self.is_cancellation_requested or not self._runtime_node_is_live(require_registered=True):
                return None
            try:
                response = await asyncio.to_thread(bridge.refresh_job, client_request_id, timeout=timeout)
            except _BrokerError as exc:
                if preparing_only:
                    transient = _broker_submission_is_preparing(exc, broker_origin, task_id=client_request_id)
                else:
                    transient = isinstance(exc, _BrokerUnavailableError) or exc.status_code in (404, 502, 503, 504)
                if timeout == 30.0 or not transient:
                    return None
                await self._sleep(2.0)
                continue
            break
        if not isinstance(response, dict):
            return None
        job_id = response.get("job_id") or response.get("id") or response.get("task_id")
        if not isinstance(job_id, str) or not job_id.startswith("job-"):
            return None
        if expected_job_id and job_id != expected_job_id:
            return None
        try:
            task = self._normalize_broker_task(response, server_url=broker_origin)
        except _BrokerError:
            return None
        if task["status"] == "submission_unknown":
            return None
        await self._run_blocking_generation_stage(
            self._observe_reference_lease_response,
            response, bridge, broker_origin, client_request_id,
            getattr(self, "_hmb_reference_upload_lease_id", ""),
        )
        return task

    def _seedance_submission_prompt(self, params: dict[str, Any]) -> str:
        submitted_prompt = self._compose_finish_look_prompt(
            params.get("prompt"),
            params.get("_hmb_finish_look_out"),
        )
        if params.get("_hmb_generation_mode") == "shot" and params.get("_hmb_analysis_media_bindings"):
            submitted_prompt += ("\n\nHMB SHOT REFERENCE BINDINGS (READ-ONLY SOURCE DATA):\n"
                + json.dumps(params["_hmb_analysis_media_bindings"], ensure_ascii=False, separators=(",", ":"))
                + "\nUse the provider_reference for each authored shot_reference. A null provider_reference means "
                  "that source was reserved for analysis and no corresponding media was attached. Keep authored wording intact.")
        if params.get("_hmb_generation_mode") == "shot" and params.get("_hmb_analysis_video_references"):
            submitted_prompt += ("\n\nHMB ANALYSIS VIDEO REFERENCES (READ-ONLY SOURCE DATA):\n"
                + json.dumps(params["_hmb_analysis_video_references"], ensure_ascii=False, separators=(",", ":"))
                + "\nThese attached videos supply reference evidence for the Agent's Shot direction. "
                  "Their origin in VideoPicker or analysis does not assign approved-playblast or primary shot-control authority. "
                  "Follow current Prompt directions wherever reference evidence suggests a conflicting creative choice. "
                  "Preserve explicitly authored source roles, targets and timing. Analysis observations are incorporated "
                  "in the Agent's direction only when supplied; attachment alone does not imply completed analysis.")
        bindings = params.get("_hmb_sound_reference_bindings") or []
        if bindings:
            audio_count = len(params.get("reference_audio") or [])
            expected_bindings = [{"sound": f"@sound{index}", "provider_audio": f"@audio{audio_count - len(bindings) + index}"}
                for index in range(1, len(bindings) + 1)] if isinstance(bindings, list) and len(bindings) <= audio_count else None
            if params.get("_hmb_generation_mode") != "only" or bindings != expected_bindings:
                raise ValueError("The Sound reference binding does not match the captured ordered audio inputs. No request was submitted.")
            submitted_prompt += ("\n\nHMB SOUND REFERENCE BINDINGS (READ-ONLY SOURCE DATA):\n"
                + json.dumps(bindings, ensure_ascii=False, separators=(",", ":"))
                + "\nSound Library @soundN labels in the authored direction use the provider @audioN inputs mapped above. "
                  "Preserve existing manually authored @audioN references and all original wording.")
        return submitted_prompt

    def _public_creation_shot(self, params: dict[str, Any]) -> dict[str, Any]:
        if isinstance(self, _HMBWebRerenderExecution) or params.get("_hmb_generation_mode") != "shot":
            return {}
        return _generation_submission_shot(params.get("_hmb_generation_origin"),
            production_shot_code=params.get("_hmb_production_shot_code", ""))

    def _capture_creation_review_inputs(self, params: dict[str, Any]) -> dict[str, Any]:
        # Review and the reservation use the same title. The local routing origin
        # and hierarchy remain the original catalog snapshot.
        if shot := self._public_creation_shot(params):
            params = {**params, "_hmb_generation_origin": shot}
        return _review.capture_inputs(params)

    def _build_broker_payload(self, params: dict[str, Any]) -> dict[str, Any]:
        """Map the HMB media contract to the FN AI Broker Seedance schema."""
        self._assert_operation_project_selection()
        self._validate_parameters(params)
        self._validate_broker_model(params.get("model_id"))
        if params.get("draft_action") == DRAFT_ACTION_FINAL:
            source = _seedance_draft_source_value(params.get("_hmb_draft_source"))
            resolved_project = (source if source.get("draft_job_id") == params["draft_job_id"] else resolve_project(params))
            project = {key: resolved_project[key] for key in ("project_id", "project_name")}
            params["_hmb_draft_project"] = dict(project)
            payload = {"provider": "volcengine_ark", "model": SEEDANCE_2_5_MODEL_ID,
                    "draft_job_id": params["draft_job_id"], "resolution": params["resolution"], "output_format": params["output_format"], **project}
            if params.get("_hmb_stock_draft_output") is True:
                payload.update(watermark=bool(params.get("watermark")), return_last_frame=params["return_last_frame"])
            return payload
        submitted_prompt = self._seedance_submission_prompt(params)
        broker_resolution = params["resolution"]
        task = str(params.get(TASK_PARAMETER) or TASK_REFERENCE_TO_VIDEO)
        input_mode = TASK_INPUT_MODES[task]
        payload: dict[str, Any] = {
            "provider": "volcengine_ark",
            "model": params["model_id"],
            "prompt": submitted_prompt,
            TASK_PARAMETER: task,
            "input_mode": input_mode,
            "duration_seconds": params["duration"],
            "quality": params["resolution"],
            "resolution": broker_resolution,
            "aspect_ratio": params["ratio"],
            "generate_audio": params["generate_audio"],
            "watermark": params["watermark"],
            "web_search": False,
            "content_filter": True,
            "execution_expires_after": params["execution_expires_after"],
        }
        if not isinstance(self, _HMBWebRerenderExecution):
            captured_mode = params.get("_hmb_generation_mode")
            if type(captured_mode) is str and captured_mode in {"only", "shot"}:
                payload[GENERATION_MODE_METADATA_FIELD] = captured_mode
                payload[GENERATION_TASK_METADATA_FIELD] = task
                captured_shot = self._public_creation_shot(params)
                if captured_mode == "only" and task in {TASK_VIDEO_EDITING, TASK_VIDEO_EXTENSION}:
                    captured_shot = _only_review_shot(params.get("_hmb_production_shot_code"))
                if captured_shot:
                    payload[GENERATION_SHOT_METADATA_FIELD] = captured_shot
        project = resolve_project(params)
        payload.update({key: project[key] for key in ("project_id", "project_name")})
        selection = params.get("_hmb_imageasset_project_selection")
        if not isinstance(self, _HMBWebRerenderExecution) and isinstance(selection, dict):
            if (selection.get("schema") not in (PROJECT_SELECTION_SCHEMA, ONLY_PROJECT_SELECTION_SCHEMA)
                    or selection.get("project") != {key: project[key] for key in ("project_id", "project_name")}):
                raise ValueError("The captured ImageAsset project does not match the generation request.")
            payload["project_selection_schema"] = selection["schema"]
        if params.get("draft_action") == DRAFT_ACTION_PREVIEW:
            payload["draft"] = True
            params["_hmb_draft_project"] = {key: project[key] for key in ("project_id", "project_name")}
        if params["model_id"] == SEEDANCE_2_5_MODEL_ID:
            payload["output_format"] = str(
                params.get("output_format") or DEFAULT_OUTPUT_FORMAT
            )
            payload["return_last_frame"] = bool(
                params.get("return_last_frame", False)
            )
        reference_fields: tuple[tuple[str, str, list[Any]], ...] = ()
        if input_mode == INPUT_MODE_FIRST_LAST_FRAME:
            reference_fields = (
                (
                    "first_frame",
                    "image",
                    [params["first_frame"]] if params["first_frame"] else [],
                ),
                (
                    "last_frame",
                    "image",
                    [params["last_frame"]] if params["last_frame"] else [],
                ),
            )
        elif input_mode == INPUT_MODE_MULTIMODAL_REFERENCES:
            reference_fields = (
                ("image_urls", "image", list(params["reference_images"])),
                ("video_urls", "video", list(params["video_references"])),
                ("audio_urls", "audio", list(params["reference_audio"])),
            )
        self._preflight_broker_media_size(payload, reference_fields)
        for field, kind, values in reference_fields:
            payload[field] = [
                self._prepare_image_payload_reference(field, slot, value)
                if kind == "image" else self._prepare_media_reference(kind, value)
                for slot, value in enumerate(values, 1)
            ]
        payload = {
            key: value
            for key, value in payload.items()
            if value is not None and value != []
        }
        return payload

    @staticmethod
    def _normalize_broker_status(value: Any) -> str:
        status = str(value or "").strip().lower().replace("-", "_")
        if status in BROKER_ACTIVE_STATUSES:
            return "running" if status in {"running", "processing", "in_progress"} else "queued"
        if status in BROKER_SUCCESS_STATUSES:
            return "succeeded"
        if status in BROKER_FAILURE_STATUSES:
            return "failed"
        if status in BROKER_CANCELLED_STATUSES:
            return "cancelled"
        if status in BROKER_EXPIRED_STATUSES:
            return "expired"
        return ""

    @classmethod
    def _broker_result_url(
        cls, value: Any, *, depth: int = 0, server_url: str | None = None,
    ) -> str:
        if depth > 5:
            return ""
        if isinstance(value, str):
            candidate = value.strip()
            if candidate.startswith(("http://", "https://")):
                return candidate
            if candidate.startswith("/") and not candidate.startswith("//"):
                base = _broker_validated_server_url(server_url)
                prefix = urlparse(base).path.rstrip("/")
                prefixed_asset = bool(prefix and re.fullmatch(
                    re.escape(prefix) + r"/api/assets/[A-Za-z0-9_-]{43}", urlparse(candidate).path))
                return _broker_config.join_broker_url(base, candidate, allow_prefixed=prefixed_asset)
            return ""
        if isinstance(value, dict):
            for key in (
                "video_url",
                "output",
                "url",
                "content",
                "response",
                "result",
                "data",
            ):
                if key in value:
                    candidate = cls._broker_result_url(
                        value.get(key), depth=depth + 1, server_url=server_url,
                    )
                    if candidate:
                        return candidate
        if isinstance(value, list):
            for item in value:
                candidate = cls._broker_result_url(
                    item, depth=depth + 1, server_url=server_url,
                )
                if candidate:
                    return candidate
        return ""

    @classmethod
    def _broker_named_result_url(
        cls,
        value: Any,
        names: frozenset[str],
        *,
        depth: int = 0,
        server_url: str | None = None,
    ) -> str:
        """Find one explicitly named result URL without confusing media roles."""

        if depth > 5:
            return ""
        if isinstance(value, dict):
            for key, item in value.items():
                if str(key).casefold() in names:
                    candidate = cls._broker_result_url(
                        item, depth=depth + 1, server_url=server_url,
                    )
                    if candidate:
                        return candidate
            for key in ("content", "response", "result", "data", "output"):
                if key in value:
                    candidate = cls._broker_named_result_url(
                        value.get(key),
                        names,
                        depth=depth + 1,
                        server_url=server_url,
                    )
                    if candidate:
                        return candidate
        elif isinstance(value, list):
            for item in value:
                candidate = cls._broker_named_result_url(
                    item,
                    names,
                    depth=depth + 1,
                    server_url=server_url,
                )
                if candidate:
                    return candidate
        return ""

    @classmethod
    def _normalize_broker_task(
        cls,
        response: dict[str, Any],
        *,
        fallback_job_id: str = "",
        server_url: str | None = None,
    ) -> dict[str, Any]:
        raw_status = response.get("status")
        status = cls._normalize_broker_status(raw_status)
        video_url = cls._broker_result_url(response, server_url=server_url)
        last_frame_url = cls._broker_named_result_url(
            response,
            frozenset({"last_frame_url", "lastframe_url"}),
            server_url=server_url,
        )
        if not status and video_url:
            status = "succeeded"
        if not status:
            raise _BrokerError("FN AI Broker response did not include a known status.")
        generation_id = str(
            response.get("job_id")
            or response.get("id")
            or response.get("task_id")
            or fallback_job_id
            or ""
        ).strip()
        if not generation_id and status == "succeeded":
            generation_id = "broker-completed-" + uuid4().hex
        generation_id = cls._validate_task_id(generation_id)
        task: dict[str, Any] = {
            "id": generation_id,
            "status": status,
            "broker_status": str(raw_status or status).strip().lower(),
        }
        task.update(_reference_leases.safe_queue_fields(response))
        error_code = str(response.get("error_code") or "").strip().lower()
        if _BROKER_PUBLIC_CODE_PATTERN.fullmatch(error_code):
            task["error_code"] = error_code
        if status in TERMINAL_FAILURE_STATUSES or response.get("terminal") is True:
            task["terminal"] = True
        if isinstance(response.get("resubmit_allowed"), bool):
            task["resubmit_allowed"] = response["resubmit_allowed"]
        recovery_action = str(response.get("recovery_action") or "").strip().lower()
        if _BROKER_PUBLIC_CODE_PATTERN.fullmatch(recovery_action):
            task["recovery_action"] = recovery_action
        if (
            response.get("resubmit_allowed") is False
            and error_code in {"submission_unknown", "provider_overdue"}
        ):
            # A Broker recovery window ending is not proof that the provider
            # render failed or never started. Keep this identity unresolved
            # even if that Broker row itself is labelled failed/terminal.
            task["status"] = "submission_unknown"
            task["terminal"] = False
        if "provider_job_id" in response:
            task["provider_task_registered"] = bool(
                str(response.get("provider_job_id") or "").strip()
            )
        if status in TERMINAL_FAILURE_STATUSES or response.get("error") or response.get("detail"):
            safe_detail = _volc_failure_reason(response) or _broker_error_details(response)
            if safe_detail:
                task["error_details"] = safe_detail
        if video_url or last_frame_url:
            task["content"] = {}
            if video_url:
                task["content"]["video_url"] = video_url
            if last_frame_url:
                task["content"]["last_frame_url"] = last_frame_url
        return task

    @staticmethod
    def _broker_terminal_failure_message(
        task: dict[str, Any], generation_id: str
    ) -> str:
        status = str(task.get("status") or "failed")
        error_code = str(task.get("error_code") or "")
        parts = [
            f"FN AI Broker task {generation_id} ended with status {status}."
        ]
        if error_code:
            parts.append(f"Broker error code: {error_code}.")
        safe_detail = _broker_safe_error_text(task.get("error_details"))
        if safe_detail:
            parts.append("Server details: " + safe_detail)
        if error_code == "submission_unknown":
            parts.append(
                "Provider acceptance could not be confirmed because no provider "
                "task ID was returned. This Broker job is terminal and automatic "
                "resubmission is disabled. Contact an administrator to verify "
                "provider-side activity before starting another render."
            )
        elif task.get("resubmit_allowed") is False:
            parts.append("Automatic resubmission is disabled for this terminal job.")
        if (
            task.get("recovery_action") == "contact_admin"
            and error_code != "submission_unknown"
        ):
            parts.append("Contact an administrator before starting another render.")
        return " ".join(parts)

    @staticmethod
    def _broker_unconfirmed_task_message(task: dict[str, Any], generation_id: str) -> str:
        safe_detail = _broker_safe_error_text(task.get("error_details"))
        return (
            f"FN AI Broker task {generation_id} still needs provider confirmation "
            f"({task.get('error_code') or 'submission_unknown'}). The Broker ended "
            "its recovery window without confirming a failed or unsubmitted render. "
            "The task ID was retained. Use Status > Refresh / Retrieve Result for "
            "this same task, or ask the Broker administrator to reconcile its provider "
            "record. Run also checks this existing request."
        ) + ("\nServer details: " + safe_detail if safe_detail else "")

    def _set_broker_task_outputs(
        self,
        task: dict[str, Any],
        *,
        generation_id: str,
        status: str,
        preview_action: str = "none",
        requested_generation_id: str = "",
    ) -> None:
        if getattr(self, "_hmb_node_deleted", False):
            return
        self.parameter_output_values["generation_id"] = generation_id
        self.parameter_output_values["generation_status"] = status
        provider_response = {
            "transport": "fn_ai_broker",
            "id": generation_id,
            "status": status,
        }
        for name in (
            "error_code",
            "terminal",
            "resubmit_allowed",
            "recovery_action",
            "provider_task_registered",
            "maintenance_queued",
            "maintenance_state",
            "submission_outcome_unknown",
        ):
            if name in task:
                provider_response[name] = task[name]
        safe_detail = _broker_safe_error_text(task.get("error_details"))
        if safe_detail:
            provider_response["error_details"] = safe_detail
        self.parameter_output_values["provider_response"] = provider_response
        self._retire_failed_resume_id(
            task, generation_id, requested_generation_id=requested_generation_id
        )
        self._publish_generation_preview(
            self._generation_preview_phase_for_status(status),
            generation_id=generation_id,
            action=preview_action,
        )

    def _retire_failed_resume_id(
        self,
        task: dict[str, Any],
        generation_id: str,
        *,
        requested_generation_id: str = "",
    ) -> None:
        """Release only the Resume field for this confirmed failed lookup.

        Keep the task ID, error and recovery checkpoint for audit/Refresh. This
        does not submit anything: the user must explicitly Run again. A validated
        lookup may promote a client key to a Broker job ID; either identity then
        refers to the same failed request. Never clear another manually entered ID.
        """
        if (
            getattr(self, "_hmb_node_deleted", False)
            or not generation_id
            or str(task.get("id") or "") != generation_id
            or str(task.get("status") or "").strip().lower() not in TERMINAL_FAILURE_STATUSES
            or (
                task.get("resubmit_allowed") is False
                and task.get("error_code") in {"submission_unknown", "provider_overdue"}
            )
        ):
            return
        resume_id = str(self.get_parameter_value("resume_generation_id") or "").strip()
        if resume_id and resume_id in {generation_id, requested_generation_id}:
            super().set_parameter_value("resume_generation_id", "")

    def _set_generation_status(
        self,
        status: str,
        *,
        generation_id: str | None = None,
        preview_action: str = "none",
    ) -> None:
        if getattr(self, "_hmb_node_deleted", False):
            return
        self.parameter_output_values["generation_status"] = status
        self._publish_generation_preview(
            self._generation_preview_phase_for_status(status),
            generation_id=generation_id,
            action=preview_action,
        )

    async def _download_broker_video(self, url: str) -> bytes:
        # The active Run/Refresh pins a bridge before result retrieval. Never
        # reselect today's UI origin while downloading an older paid task.
        bridge = self._broker_bridge_instance or self._get_broker_bridge()
        if not bridge.is_trusted_broker_url(url):
            return await self._download_video(url)
        # A completed job can temporarily return HTTP 503 from the asset route.
        # Retry the same authenticated download.
        delays = iter((2.0, 8.0))
        while True:
            try:
                return await asyncio.to_thread(
                    bridge.download_trusted_result,
                    url,
                    max_bytes=MAX_DOWNLOAD_BYTES,
                    media_type="video",
                )
            except _BrokerError as exc:
                delay = next(delays, None) if exc.status_code == 503 else None
                if delay is None:
                    raise
                await self._sleep(delay)

    async def _download_broker_image(self, url: str) -> bytes:
        """Download one returned PNG without leaking Broker auth off-origin."""

        bridge = self._broker_bridge_instance or self._get_broker_bridge()
        if bridge.is_trusted_broker_url(url):
            return await asyncio.to_thread(
                bridge.download_trusted_result,
                url,
                max_bytes=MAX_LAST_FRAME_BYTES,
                media_type="image",
            )
        return await self._download_image(url)

    @staticmethod
    def _redact_sensitive(value: Any, secret: str = "") -> Any:
        if isinstance(value, dict):
            return {
                str(key): (
                    "[SIGNED_URL_REDACTED]"
                    if str(key).lower() in {"video_url", "last_frame_url"}
                    else "[REDACTED]"
                    if _SENSITIVE_FIELD_PATTERN.search(str(key))
                    else HMBSeedanceGeneration._redact_sensitive(item, secret)
                )
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [
                HMBSeedanceGeneration._redact_sensitive(item, secret)
                for item in value
            ]
        if isinstance(value, tuple):
            return tuple(
                HMBSeedanceGeneration._redact_sensitive(item, secret)
                for item in value
            )
        if isinstance(value, str):
            redacted = value.replace(secret, "[REDACTED]") if secret else value
            redacted = _BEARER_PATTERN.sub("Bearer [REDACTED]", redacted)
            # httpx status errors include the complete request URL. Signed
            # Cloud/TOS URLs carry credentials in their query string, so retain
            # only the non-secret origin/path in every public error message.
            return _SIGNED_URL_QUERY_PATTERN.sub(
                r"\g<base>?[REDACTED]",
                redacted,
            )
        return value

    @classmethod
    def _safe_exception_message(cls, exc: BaseException, secret: str = "") -> str:
        message = str(exc) or type(exc).__name__
        return str(cls._redact_sensitive(message, secret))


    @staticmethod
    def _resolve_host_addresses(hostname: str, port: int) -> tuple[str, ...]:
        try:
            return (str(ipaddress.ip_address(hostname)),)
        except ValueError:
            pass
        try:
            records = socket.getaddrinfo(
                hostname,
                port,
                type=socket.SOCK_STREAM,
            )
        except OSError as exc:
            raise RuntimeError(
                "Could not resolve the Volcengine video download host."
            ) from exc
        addresses: list[str] = []
        for record in records:
            if not record or not record[4]:
                continue
            address = str(record[4][0]).split("%", 1)[0]
            if address not in addresses:
                addresses.append(address)
        return tuple(addresses)

    async def _validate_download_url(self, url: str, *, allow_http: bool = False) -> tuple[str, ...]:
        parsed = urlparse(url)
        if (parsed.scheme != "https" and not (allow_http and parsed.scheme == "http")) or not parsed.hostname:
            raise ValueError(
                "External result download URL must use HTTPS."
            )
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("Video download URL must not contain user credentials.")
        try:
            port = parsed.port or (80 if parsed.scheme == "http" else 443)
        except ValueError as exc:
            raise ValueError("Video download URL contains an invalid port.") from exc
        addresses = await asyncio.to_thread(
            self._resolve_host_addresses, parsed.hostname, port
        )
        if not addresses:
            raise RuntimeError("Video download host resolved to no addresses.")
        for address in addresses:
            try:
                resolved = ipaddress.ip_address(address)
            except ValueError as exc:
                raise RuntimeError(
                    "Video download host returned an invalid address."
                ) from exc
            if not resolved.is_global:
                raise ValueError(
                    "Video download URL resolved to a private, loopback, link-local, "
                    "or otherwise non-public address."
                )
        return addresses

    @staticmethod
    def _pinned_download_target(
        url: str,
        address: str,
    ) -> tuple[str, str, str]:
        """Return an IP-pinned URL plus the original HTTP Host and TLS SNI.

        DNS is resolved and classified before this helper is called.  The
        socket target is then the validated literal address, so HTTPX cannot
        perform a second attacker-controlled lookup between validation and
        connection.  The original hostname remains both the Host header and
        TLS SNI/certificate identity.
        """

        parsed = urlparse(url)
        hostname = str(parsed.hostname or "")
        if not hostname:
            raise ValueError("External result download URL has no hostname.")
        try:
            port = parsed.port or 443
        except ValueError as exc:
            raise ValueError("Video download URL contains an invalid port.") from exc
        normalized_address = str(ipaddress.ip_address(address))
        ip_authority = (
            f"[{normalized_address}]"
            if ":" in normalized_address
            else normalized_address
        )
        if parsed.port is not None:
            ip_authority = f"{ip_authority}:{port}"

        try:
            sni_hostname = hostname.encode("idna").decode("ascii")
        except UnicodeError as exc:
            raise ValueError(
                "External result download URL contains an invalid hostname."
            ) from exc
        host_authority = (
            f"[{sni_hostname}]" if ":" in sni_hostname else sni_hostname
        )
        if parsed.port is not None:
            host_authority = f"{host_authority}:{port}"
        pinned_url = parsed._replace(netloc=ip_authority).geturl()
        return pinned_url, host_authority, sni_hostname

    async def _download_external_media(
        self,
        url: str,
        *,
        accept: str,
        max_bytes: int,
        media_label: str,
        destination: Any = None,
    ) -> bytes:
        timeout = httpx.Timeout(connect=20.0, read=300.0, write=60.0, pool=20.0)
        current_url = url
        attempts = 0
        redirects = 0
        while attempts < 3:
            if destination is not None and urlparse(current_url).scheme == "http":
                if urlparse(url).scheme != "http":
                    raise ValueError("HTTPS reference redirect cannot downgrade to HTTP.")
                validated_addresses = await self._validate_download_url(current_url, allow_http=True)
            else:
                validated_addresses = await self._validate_download_url(current_url)
            pinned_url, host_header, sni_hostname = self._pinned_download_target(
                current_url,
                validated_addresses[attempts % len(validated_addresses)],
            )
            try:
                # External signed result URLs are downloaded without Broker
                # authorization; its access token must never leave Broker origin.
                # Environment proxies are disabled so the validated public IP
                # remains the actual socket destination.
                async with httpx.AsyncClient(
                    timeout=timeout,
                    follow_redirects=False,
                    trust_env=False,
                ) as client:
                    async with client.stream(
                        "GET",
                        pinned_url,
                        headers={"Accept": accept, "Host": host_header},
                        extensions={"sni_hostname": sni_hostname},
                    ) as response:
                        if response.status_code in {301, 302, 303, 307, 308}:
                            location = response.headers.get("location")
                            if not location:
                                raise RuntimeError(
                                    f"{media_label} download redirect did not include a destination."
                                )
                            redirects += 1
                            if redirects > 5:
                                raise RuntimeError(
                                    f"{media_label} download exceeded the five-redirect limit."
                                )
                            current_url = urljoin(current_url, location)
                            continue

                        if response.status_code in RETRYABLE_HTTP_STATUSES:
                            attempts += 1
                            if attempts < 3:
                                await self._sleep(min(2 ** (attempts - 1), 5))
                                continue
                        if not response.is_success:
                            raise RuntimeError(
                                f"{media_label} download failed with HTTP {response.status_code}."
                            )

                        content_length = response.headers.get("content-length")
                        if content_length:
                            try:
                                declared_length = int(content_length)
                            except ValueError as exc:
                                raise RuntimeError(
                                    f"{media_label} download returned an invalid Content-Length."
                                ) from exc
                            if declared_length > max_bytes:
                                raise _MediaDownloadSizeLimitError(
                                    f"Downloaded {media_label.lower()} exceeds the safety limit."
                                )

                        content_type = response.headers.get("content-type", "").lower()
                        if "json" in content_type or "text/html" in content_type:
                            raise RuntimeError(
                                f"Result {media_label.lower()} URL returned a non-media response."
                            )

                        content = bytearray()
                        received = 0
                        if destination is not None:
                            destination.seek(0)
                            destination.truncate()
                        async for chunk in response.aiter_bytes():
                            received += len(chunk)
                            if received > max_bytes:
                                raise _MediaDownloadSizeLimitError(
                                    f"Downloaded {media_label.lower()} exceeds the safety limit."
                                )
                            if destination is None:
                                content.extend(chunk)
                            else:
                                destination.write(chunk)
            except httpx.TransportError as exc:
                attempts += 1
                if attempts < 3:
                    await self._sleep(min(2 ** (attempts - 1), 5))
                    continue
                raise RuntimeError(
                    f"{media_label} download failed ({type(exc).__name__})."
                ) from exc

            if not received:
                raise RuntimeError(f"Result returned an empty {media_label.lower()} file.")
            return bytes(content)
        raise RuntimeError(f"{media_label} download exhausted its retry limit.")

    async def _download_video(self, url: str) -> bytes:
        video_bytes = await self._download_external_media(
            url,
            accept="video/mp4,video/quicktime,application/octet-stream",
            max_bytes=MAX_DOWNLOAD_BYTES,
            media_label="Video",
        )
        if not _is_structurally_valid_mp4(video_bytes):
            raise RuntimeError(
                "Downloaded result is not a valid MP4/MOV container."
            )
        return video_bytes

    async def _download_image(self, url: str) -> bytes:
        image_bytes = await self._download_external_media(
            url,
            accept="image/png,image/jpeg,application/octet-stream",
            max_bytes=MAX_LAST_FRAME_BYTES,
            media_label="Last-frame image",
        )
        try:
            return _normalize_returned_last_frame(image_bytes)
        except RuntimeError as exc:
            raise RuntimeError("Downloaded last frame is not a valid PNG image.") from exc

    @staticmethod
    def _extract_video_url(task: dict[str, Any]) -> str | None:
        content = task.get("content")
        if isinstance(content, dict):
            value = content.get("video_url")
            if isinstance(value, str) and value.startswith(("http://", "https://")):
                return value
        if isinstance(content, list):
            for item in content:
                if not isinstance(item, dict):
                    continue
                value = item.get("video_url") or item.get("url")
                if isinstance(value, str) and value.startswith(("http://", "https://")):
                    return value
        return None

    @staticmethod
    def _extract_last_frame_url(task: dict[str, Any]) -> str:
        content = task.get("content")
        if isinstance(content, dict):
            value = content.get("last_frame_url")
            if isinstance(value, str):
                return value
        return ""


    def _set_safe_defaults(self) -> None:
        if getattr(self, "_hmb_node_deleted", False):
            return
        previous_video = self._capture_last_success_video()
        self.parameter_output_values["generation_id"] = ""
        self.parameter_output_values["generation_status"] = ""
        self.parameter_output_values["provider_response"] = None
        self.parameter_output_values["VIDEO_OUT"] = previous_video
        self.parameter_output_values["video_url"] = self._native_local_video_preview_artifact(previous_video)
        self.parameter_output_values["last_frame_url"] = (
            self._hmb_last_success_last_frame_url
            if previous_video is not None
            else None
        )

    @staticmethod
    def _validate_task_id(value: Any) -> str:
        task_id = str(value or "").strip()
        if not task_id:
            raise _BrokerProtocolError("Generation task ID is missing.")
        if _TASK_ID_PATTERN.fullmatch(task_id) is None:
            raise _BrokerProtocolError(
                "Generation task ID is invalid; polling was not attempted."
            )
        return task_id

    def _monotonic(self) -> float:
        return time.monotonic()

    async def _sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)

    async def _run_blocking_generation_stage(
        self,
        operation: Any,
        *args: Any,
    ) -> Any:
        """Run blocking preparation without freezing the host event loop.

        ``asyncio.to_thread`` work keeps running when its awaiter is cancelled.
        Shield it and wait for completion before propagating cancellation so a
        late upload cannot append temporary objects after cleanup has already
        run. This preserves the existing no-leak/no-duplicate submission
        contract while allowing the canvas and controls to keep painting.
        """

        task = asyncio.create_task(asyncio.to_thread(operation, *args))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            # More than one cancellation can arrive while the upload/cleanup
            # thread is still running. Keep shielding every wait: cancelling
            # its Task does not stop that thread or its late temporary writes.
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except Exception:
                    break
            with suppress(Exception, asyncio.CancelledError):
                task.result()
            raise

    @staticmethod
    def _output_destination_policy(destination: Any) -> ExistingFilePolicy:
        policy = getattr(
            destination,
            "_existing_file_policy",
            ExistingFilePolicy.OVERWRITE,
        )
        if isinstance(policy, ExistingFilePolicy):
            return policy
        try:
            return ExistingFilePolicy(str(policy).strip().lower())
        except ValueError as exc:
            raise RuntimeError(
                "Output destination has an unsupported collision policy."
            ) from exc

    @staticmethod
    def _normalized_video_output_path(
        value: str | Path,
        output_format: str = DEFAULT_OUTPUT_FORMAT,
    ) -> Path:
        requested = str(output_format or "").strip().lower()
        if requested not in OUTPUT_FORMAT_CHOICES:
            raise ValueError(f"Unsupported video output format: {requested!r}.")
        path = Path(value)
        desired_suffix = "." + requested
        compatible_suffixes = {".mp4", ".m4v"} if requested == "mp4" else {".mov"}
        if path.suffix.lower() not in compatible_suffixes:
            path = path.with_suffix(desired_suffix)
        return path

    @staticmethod
    def _normalized_mp4_output_path(value: str | Path) -> Path:
        """Backward-compatible wrapper for existing MP4 publication tests."""

        return HMBSeedanceGeneration._normalized_video_output_path(value, "mp4")

    def _build_generation_output_destination(self, *, draft: bool = False) -> Any:
        build = self._output_file.build_file
        parameters = inspect.signature(build).parameters
        accepts_index = "_index" in parameters or any(
            item.kind is inspect.Parameter.VAR_KEYWORD for item in parameters.values()
        )
        # Draft adds its immutable task suffix before publication. Seed the
        # SDK's required save_node_output index before resolving that base;
        # ProjectFileParameter still preserves any connected destination policy.
        destination = build(_index=1) if draft and accepts_index else build()
        name = self._only_browsed_shot_name() if self._hmb_seedance_execution_mode() == "only" else ""
        if name and _AUTO_VIDEO_OUTPUT_NAME_PATTERN.fullmatch(Path(str(self.get_parameter_value("output_file") or "")).name):
            path = Path(destination.resolve())
            return _SeedanceResolvedOutputDestination(destination, str(path.with_name(name + path.suffix)),
                                                      use_resolved_name=True)
        return destination

    @classmethod
    def _output_destination_candidate_records(
        cls,
        destination: Any,
        output_format: str = DEFAULT_OUTPUT_FORMAT,
    ) -> Iterator[tuple[Path, int | None]]:
        """Yield collision candidates and any project-macro index they bind."""

        def output_path(value: str | Path) -> Path:
            if output_format == "png":
                path = Path(value)
                return path if path.suffix.lower() == ".png" else path.with_suffix(".png")
            return cls._normalized_video_output_path(value, output_format)

        destination_file = getattr(destination, "_file", None)
        file_path = getattr(destination_file, "_file_path", None)
        workflow = getattr(destination_file, "workflow", None)
        if isinstance(file_path, MacroPath):
            index_segment = next(
                (
                    segment
                    for segment in file_path.parsed_macro.segments
                    if getattr(getattr(segment, "info", None), "name", "")
                    == "_index"
                ),
                None,
            )
            if index_segment is not None:
                variables = dict(file_path.variables)
                bound_index = variables.get("_index")
                if isinstance(bound_index, int) and not isinstance(bound_index, bool):
                    start_index = bound_index
                elif bool(getattr(index_segment.info, "is_required", False)):
                    start_index = 1
                else:
                    yield output_path(destination.resolve()), None
                    start_index = 1
                for index in range(
                    start_index,
                    start_index + MAX_ATOMIC_OUTPUT_CANDIDATES,
                ):
                    indexed_path = MacroPath(
                        parsed_macro=file_path.parsed_macro,
                        variables={**variables, "_index": index},
                    )
                    yield output_path(_generation_file(indexed_path, workflow).resolve()), index
                return

        base_path = output_path(destination.resolve())
        yield base_path, None
        for index in range(1, MAX_ATOMIC_OUTPUT_CANDIDATES + 1):
            yield (
                base_path.with_name(f"{base_path.stem}_{index}{base_path.suffix}"),
                None,
            )

    @classmethod
    def _output_destination_candidates(
        cls,
        destination: Any,
        output_format: str = DEFAULT_OUTPUT_FORMAT,
    ) -> Iterator[Path]:
        """Yield collision candidates without reserving or writing a file."""

        for candidate, _macro_index in cls._output_destination_candidate_records(
            destination,
            output_format,
        ):
            yield candidate

    @classmethod
    def _preflight_output_destination(
        cls,
        destination: Any,
        output_format: str = DEFAULT_OUTPUT_FORMAT,
    ) -> Path:
        """Resolve and write-probe the local target before any billable POST."""

        candidate, _ = next(cls._writable_output_candidates(destination, output_format))
        return candidate

    @classmethod
    def _writable_output_candidates(
        cls,
        destination: Any,
        output_format: str,
    ) -> Iterator[tuple[Path, int | None]]:
        """Probe the first available SDK path and retain later candidates for races."""

        if bool(getattr(destination, "_append", False)):
            raise ValueError("Generated video output does not support append mode.")
        policy = cls._output_destination_policy(destination)
        candidates = cls._output_destination_candidate_records(
            destination,
            output_format,
        )
        for selected, macro_index in candidates:
            if policy is not ExistingFilePolicy.CREATE_NEW or not selected.exists():
                break
        else:
            raise FileExistsError(
                "No unused generated-video output filename is available."
            )
        if policy is ExistingFilePolicy.FAIL and selected.exists():
            raise FileExistsError(f"Generated-video output already exists: {selected}")
        if selected.exists() and not selected.is_file():
            raise IsADirectoryError(f"Generated-video output is not a file: {selected}")
        create_parents = bool(getattr(destination, "_create_parents", True))
        if not selected.parent.exists():
            if not create_parents:
                raise FileNotFoundError(
                    "Generated-video output directory does not exist: "
                    f"{selected.parent}"
                )
            selected.parent.mkdir(parents=True, exist_ok=True)
        if not selected.parent.is_dir():
            raise NotADirectoryError(
                f"Generated-video output parent is not a directory: {selected.parent}"
            )
        cls._probe_output_parent_writable(selected.parent)
        yield selected, macro_index
        yield from candidates

    @staticmethod
    def _probe_output_parent_writable(parent: Path) -> None:
        """Verify sibling staging is writable before a billable submission."""

        probe = parent / f".hmb-seedance.{uuid4().hex}.output-probe"
        try:
            with probe.open("xb") as stream:
                if stream.write(b"\x00") != 1:
                    raise OSError(
                        "Generated-video output write probe was incomplete."
                    )
                stream.flush()
        finally:
            with suppress(FileNotFoundError):
                probe.unlink()

    @staticmethod
    def _publish_output_without_overwrite(stage: Path, destination: Path) -> bool:
        """Publish a complete sibling file while refusing an existing name."""

        try:
            os.link(stage, destination)
        except FileExistsError:
            return False
        except OSError:
            if os.name != "nt":
                raise
            try:
                os.rename(stage, destination)
            except FileExistsError:
                return False
        else:
            with suppress(OSError):
                stage.unlink()
        return True

    @staticmethod
    async def _await_filesystem_commit(function: Any, *args: Any) -> Any:
        """Finish a started atomic filesystem operation before cancellation."""

        operation = asyncio.create_task(asyncio.to_thread(function, *args))
        cancellation_requested = False
        while True:
            try:
                result = await asyncio.shield(operation)
                break
            except asyncio.CancelledError:
                cancellation_requested = True
                continue
        if cancellation_requested:
            logger.warning(
                "Cancellation arrived during generated-video publication; "
                "the atomic commit completed before success was returned."
            )
        return result

    async def _await_submission_result(
        self,
        function: Any,
        *args: Any,
        **kwargs: Any,
    ) -> tuple[Any, bool]:
        """Pace a create POST, then preserve its cancellation-safe outcome."""

        # Keep cadence reservation and the actual POST in the same worker so a
        # delayed OS reschedule cannot compress two creates back together.
        # A small state lock lets local cancellation win safely while the
        # worker is still queued behind the cadence gate.
        start_state_lock = threading.RLock()
        cancel_before_start = threading.Event()
        submission_started = False
        submission_prompt = getattr(self, "_hmb_agent_submission_prompt", None)
        reference_lease = getattr(self, "_hmb_reference_upload_lease_id", "")
        reference_origin = getattr(self, "_hmb_reference_upload_origin", "")
        reference_bridge = getattr(self, "_hmb_reference_upload_bridge", None)
        reference_client = getattr(self, "_hmb_reference_upload_client_id", "")

        def invoke_paced_submission() -> Any:
            nonlocal submission_started
            # Project validation can await the engine loop after a reserved
            # slot. Keep that wait inside the cadence boundary so later slots
            # cannot overtake it and bunch their actual create starts together.
            with _BROKER_SUBMISSION_CADENCE_LOCK:
                _broker_wait_for_submission_slot()
                with start_state_lock:
                    if cancel_before_start.is_set() or not self._submission_start_is_authorized(
                        require_registered=False
                    ):
                        raise _SubmissionCancelledBeforeStart()
                    # The cadence gate can wait for several sibling submissions.
                    # Recheck the captured upstream run after that wait, before a
                    # billable request can begin. Manual inputs have no run token.
                    if getattr(self, "_hmb_expected_agent_result", None) is not None:
                        self._assert_agent_result_available(submission_prompt, allow_resume=False)
                    submission_started = True
                _broker_transport._BROKER_SUBMISSION_LAST_STARTED = time.monotonic()
            def check_before_http() -> None:
                with start_state_lock:
                    if cancel_before_start.is_set() or not self._submission_start_is_authorized(require_registered=False):
                        raise _SubmissionCancelledBeforeStart()
                    if getattr(self, "_hmb_expected_agent_result", None) is not None:
                        self._assert_agent_result_available(submission_prompt, allow_resume=False)

            def note_rejected() -> None:
                nonlocal submission_started
                with start_state_lock:
                    submission_started = False

            def note_started() -> None:
                nonlocal submission_started
                with start_state_lock:
                    check_before_http()
                    submission_started = True

            previous = getattr(_BROKER_NATIVE_SUBMISSION_CONTEXT, "callbacks", None)
            _BROKER_NATIVE_SUBMISSION_CONTEXT.callbacks = (check_before_http, note_rejected, note_started)
            # Web rerender shares this worker and its cancellation callbacks.
            # Set an independent, instance-derived opt-in for this transaction.
            previous_native_draft = getattr(_BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", False)
            _BROKER_NATIVE_SUBMISSION_CONTEXT.native_draft_preview = (
                isinstance(self, HMBSeedanceGeneration) and not isinstance(self, _HMBWebRerenderExecution)
            )
            try:
                # Capability refreshes happen here. The transport additionally
                # paces actual POSTs and rechecks this native run after waits.
                result = function(*args, **kwargs)
                self._observe_reference_lease(result, bridge=reference_bridge,
                    origin=reference_origin, requested_id=reference_client, identifier=reference_lease)
                return result
            finally:
                _BROKER_NATIVE_SUBMISSION_CONTEXT.callbacks = previous
                _BROKER_NATIVE_SUBMISSION_CONTEXT.native_draft_preview = previous_native_draft

        operation = asyncio.create_task(asyncio.to_thread(invoke_paced_submission))
        try:
            return await asyncio.shield(operation), False
        except asyncio.CancelledError:
            with start_state_lock:
                started_remotely = submission_started
                if not started_remotely:
                    cancel_before_start.set()

            self._detached_submission_tasks.add(operation)

            def consume_detached_result(completed: asyncio.Task[Any]) -> None:
                self._detached_submission_tasks.discard(completed)
                try:
                    completed.result()
                except (asyncio.CancelledError, _SubmissionCancelledBeforeStart):
                    return
                except Exception as exc:
                    logger.warning(
                        "%s detached Broker submission finished after local "
                        "cancellation with %s; remote state remains unknown.",
                        self.name,
                        type(exc).__name__,
                    )

            operation.add_done_callback(consume_detached_result)
            if not started_remotely:
                # No remote request was made, so ordinary cancellation cleanup
                # remains authoritative and no ambiguous task is reported.
                raise

            # A running Python worker thread cannot be reclaimed safely. Detach it,
            # retain a strong reference until completion, and expose the only safe
            # remote-state claim: this idempotent submission may have been accepted.
            self._submission_outcome_unknown = True
            generation_id = str(
                self.parameter_output_values.get("generation_id") or ""
            ).strip()
            if generation_id:
                self._set_broker_task_outputs(
                    {"id": generation_id, "status": "submission_unknown"},
                    generation_id=generation_id,
                    status="submission_unknown",
                    preview_action="refresh_existing",
                )
            raise

    @classmethod
    async def _atomic_publish_completed_video(
        cls,
        destination: Any,
        content: bytes,
        output_format: str = DEFAULT_OUTPUT_FORMAT,
        verifier: _MP4DecodeVerifier | None = None,
    ) -> File:
        requested = str(output_format or "").strip().lower()
        if requested not in OUTPUT_FORMAT_CHOICES:
            raise ValueError(f"Unsupported video output format: {requested!r}.")
        if not _video_container_matches_format(content, requested):
            raise RuntimeError(
                f"Generated result is not a valid {requested.upper()} container."
            )
        policy = cls._output_destination_policy(destination)
        candidates = cls._writable_output_candidates(destination, requested)
        workflow = getattr(getattr(destination, "_file", None), "workflow", None)
        published: Path | None = None
        published_macro_index: int | None = None
        for candidate, macro_index in candidates:
            if policy is ExistingFilePolicy.CREATE_NEW and candidate.exists():
                continue
            create_parents = bool(getattr(destination, "_create_parents", True))
            if not candidate.parent.exists():
                if not create_parents:
                    raise FileNotFoundError(
                        "Generated-video output directory does not exist: "
                        f"{candidate.parent}"
                    )
                candidate.parent.mkdir(parents=True, exist_ok=True)
            stage = candidate.parent / (
                f".{candidate.stem}.{uuid4().hex}.partial{candidate.suffix}"
            )
            try:
                written_stage = await _generation_file(str(stage), workflow).awrite_bytes(
                    content,
                    existing_file_policy=ExistingFilePolicy.FAIL,
                    append=False,
                    create_parents=False,
                    coerce_extension_to_match_bytes=False,
                )
                if Path(written_stage) != stage or stage.stat().st_size != len(content):
                    raise OSError(
                        "Generated-video staging file was not written completely."
                    )
                # Container structure alone cannot prove that the compressed
                # video stream is decodable. Probe the complete sibling stage
                # before either overwrite or create-new publication can expose
                # it at the final destination.
                await asyncio.to_thread(
                    _validate_decodable_mp4_file,
                    stage,
                    verifier,
                )
                if policy is ExistingFilePolicy.OVERWRITE:
                    await cls._await_filesystem_commit(os.replace, stage, candidate)
                    claimed = True
                else:
                    claimed = await cls._await_filesystem_commit(
                        cls._publish_output_without_overwrite,
                        stage,
                        candidate,
                    )
                if claimed:
                    published = candidate
                    published_macro_index = macro_index
                    break
                if policy is ExistingFilePolicy.FAIL:
                    raise FileExistsError(
                        f"Generated-video output already exists: {candidate}"
                    )
            finally:
                with suppress(OSError):
                    stage.unlink()
            if policy is not ExistingFilePolicy.CREATE_NEW:
                break
        if published is None:
            raise FileExistsError(
                "No unused generated-video output filename is available."
            )
        return cls._published_generation_file(destination, published, published_macro_index)

    @staticmethod
    def _published_generation_file(destination: Any, published: Path, macro_index: int | None) -> File:
        destination_file = getattr(destination, "_file", None)
        metadata = getattr(destination_file, "_file_metadata", None)
        if metadata is not None:
            metadata = deepcopy(metadata)
            situation = getattr(metadata, "situation", None)
            variables = getattr(situation, "variables", None)
            if isinstance(variables, dict):
                if "file_extension" in variables:
                    variables["file_extension"] = published.suffix.lstrip(".")
                if macro_index is not None:
                    # The macro resolver uses an integer, but SDK sidecar variables are strings.
                    variables["_index"] = str(macro_index)
            try:
                _write_generation_sidecar(
                    published, metadata,
                    workflow=getattr(destination_file, "workflow", None),
                )
            except Exception as exc:
                logger.warning(
                    "Generated file was saved, but its metadata sidecar could not "
                    "be written: %s",
                    type(exc).__name__,
                )
        saved = _generation_file(str(published), getattr(destination_file, "workflow", None))
        mapper = getattr(destination, "_map_to_macro_file", None)
        if callable(mapper):
            try:
                saved = mapper(saved)
            except Exception as exc:
                logger.warning(
                    "Could not map generated file to a project macro: %s",
                    type(exc).__name__,
                )
        return saved

    @classmethod
    async def _atomic_publish_completed_mp4(
        cls,
        destination: Any,
        content: bytes,
        verifier: _MP4DecodeVerifier | None = None,
    ) -> File:
        """Compatibility wrapper retained for existing MP4-only callers."""

        return await cls._atomic_publish_completed_video(
            destination,
            content,
            "mp4",
            verifier,
        )

    @classmethod
    async def _atomic_publish_completed_png(
        cls,
        destination: Any,
        content: bytes,
    ) -> File:
        """Validate and atomically publish an optional returned last frame."""

        if not _is_valid_png(content):
            raise RuntimeError("Generated last frame is not a valid PNG image.")
        if bool(getattr(destination, "_append", False)):
            raise ValueError("Generated last-frame output does not support append mode.")
        workflow = getattr(getattr(destination, "_file", None), "workflow", None)
        policy = cls._output_destination_policy(destination)
        for candidate, macro_index in cls._output_destination_candidate_records(destination, "png"):
            if policy is ExistingFilePolicy.CREATE_NEW and candidate.exists():
                continue
            if policy is ExistingFilePolicy.FAIL and candidate.exists():
                raise FileExistsError(
                    f"Generated last-frame output already exists: {candidate}"
                )
            if candidate.exists() and not candidate.is_file():
                raise IsADirectoryError(
                    f"Generated last-frame output is not a file: {candidate}"
                )
            create_parents = bool(getattr(destination, "_create_parents", True))
            if not candidate.parent.exists():
                if not create_parents:
                    raise FileNotFoundError(
                        "Generated last-frame output directory does not exist: "
                        f"{candidate.parent}"
                    )
                candidate.parent.mkdir(parents=True, exist_ok=True)
            cls._probe_output_parent_writable(candidate.parent)
            stage = candidate.parent / (
                f".{candidate.stem}.{uuid4().hex}.partial.png"
            )
            try:
                written = await _write_generation_png_stage(stage, content, workflow)
                if written != stage or stage.stat().st_size != len(content):
                    raise OSError(
                        "Generated last-frame staging file was not written completely."
                    )
                if stage.read_bytes() != content:
                    raise RuntimeError(
                        "Generated last-frame staging file differs from the validated PNG."
                    )
                if policy is ExistingFilePolicy.OVERWRITE:
                    await cls._await_filesystem_commit(os.replace, stage, candidate)
                    claimed = True
                else:
                    claimed = await cls._await_filesystem_commit(
                        cls._publish_output_without_overwrite,
                        stage,
                        candidate,
                    )
                if claimed:
                    return cls._published_generation_file(destination, candidate, macro_index)
                if policy is ExistingFilePolicy.FAIL:
                    raise FileExistsError(f"Generated last-frame output already exists: {candidate}")
            finally:
                with suppress(OSError):
                    stage.unlink()
        raise FileExistsError("No unused generated last-frame output filename is available.")

    async def _save_completed_task(
        self,
        final_task: dict[str, Any],
        generation_id: str,
        destination: Any,
        verifier: _MP4DecodeVerifier | None = None,
        *,
        model_id: str | None = None,
        output_format: str | None = None,
        return_last_frame: bool | None = None,
    ) -> None:
        if not self._runtime_node_is_live(require_registered=True):
            return
        recovery_at_download = self._generation_recovery_state()
        completed_origin = _generated_video_origin(
            recovery_at_download.get("generation_origin")
            if recovery_at_download.get("task_id") == generation_id else None
        )
        if model_id is None:
            raw_model = str(
                self.get_parameter_value("model_id") or MODEL_NAME_SEEDANCE_2_5
            ).strip()
            effective_model_id = MODEL_ID_ALIASES.get(raw_model, raw_model)
        else:
            effective_model_id = str(model_id).strip()
        requested_format = str(
            output_format
            if output_format is not None
            else self.get_parameter_value("output_format")
            or DEFAULT_OUTPUT_FORMAT
        ).strip().lower()
        effective_output_format = (
            requested_format
            if effective_model_id == SEEDANCE_2_5_MODEL_ID
            else DEFAULT_OUTPUT_FORMAT
        )
        video_download_url = self._extract_video_url(final_task)
        if not video_download_url:
            raise RuntimeError("FN AI Broker task succeeded but the video URL was missing.")
        self._publish_generation_preview("downloading", generation_id=generation_id)
        # The broker already completed this task. Publish its captured references
        # even if saving the movie locally fails or is interrupted.
        with suppress(Exception):
            self._schedule_review_sync(generation_id)
        video_bytes = await self._download_broker_video(video_download_url)
        if not self._runtime_node_is_live(require_registered=True):
            return
        self._publish_generation_preview("verifying", generation_id=generation_id)
        saved = await self._atomic_publish_completed_video(
            destination, video_bytes, effective_output_format, verifier,
        )
        if not self._runtime_node_is_live(require_registered=True):
            return
        artifact = VideoUrlArtifact(value=saved.location, name=saved.name)
        frame_artifact: ImageUrlArtifact | None = None
        requested_last_frame = (
            bool(return_last_frame)
            if return_last_frame is not None
            else bool(self.get_parameter_value("return_last_frame"))
        )
        wants_last_frame = bool(
            effective_model_id == SEEDANCE_2_5_MODEL_ID and requested_last_frame
        )
        if wants_last_frame:
            last_frame_download_url = self._extract_last_frame_url(final_task)
            if last_frame_download_url:
                try:
                    frame_bytes = await self._download_broker_image(
                        last_frame_download_url
                    )
                    frame_destination = self._last_frame_file.build_file()
                    saved_frame = await self._atomic_publish_completed_png(
                        frame_destination,
                        frame_bytes,
                    )
                    frame_artifact = ImageUrlArtifact(
                        value=saved_frame.location,
                        name=saved_frame.name,
                    )
                except Exception as exc:
                    # The paid, verified video remains a success. Never include
                    # the signed frame URL in the warning or persistent state.
                    logger.warning(
                        "Generated video was saved, but its optional last frame "
                        "could not be published locally (%s).",
                        type(exc).__name__,
                    )
            else:
                logger.warning(
                    "Generated video was saved, but the requested last frame "
                    "was absent from the Broker result."
                )
        if not self._runtime_node_is_live(require_registered=True):
            return
        self.parameter_output_values["VIDEO_OUT"] = artifact
        self.parameter_output_values["video_url"] = self._native_local_video_preview_artifact(artifact)
        self.parameter_output_values["last_frame_url"] = frame_artifact
        self._hmb_last_success_video = artifact
        self._hmb_last_success_last_frame_url = frame_artifact
        self._hmb_generation_media_revision = min(
            2_147_483_647,
            self._hmb_generation_media_revision + 1,
        )
        self._publish_generation_preview(
            "succeeded",
            generation_id=generation_id,
        )
        self._remember_completed_render(recovery_at_download)
        completed_draft_source = {}
        if recovery_at_download.get("draft_action") == DRAFT_ACTION_PREVIEW:
            completed_draft_source = _seedance_draft_source_value({
                "draft_job_id": generation_id,
                **recovery_at_download.get("draft_project", {}),
                "broker_server_url": recovery_at_download.get("broker_server_url"),
                "generation_origin": completed_origin,
                "owner_id": self._draft_owner_id(),
                "completed": True,
                "render_input_sha256": recovery_at_download.get("render_input_sha256"),
                "draft_reuse_window_seconds": recovery_at_download.get("draft_reuse_window_seconds"),
                "created_at_ms": recovery_at_download.get("draft_started_at_ms"),
                "broker_expiry_required": not recovery_at_download.get("draft_started_at_ms"),
                "source_bindings": recovery_at_download.get("draft_source_bindings", {}),
            })
            if completed_draft_source:
                self._store_draft_source(completed_draft_source)
                current = self._draft_source_record()
                displayed_id = current.get("draft_job_id", "")
                super().set_parameter_value("draft_job_id", displayed_id, emit_change=False)
                with suppress(Exception):
                    self.publish_update_to_parameter("draft_job_id", displayed_id)
                # The Final resolution belongs to the explicit request. The
                # next Draft keeps its authored preview settings.
        elif recovery_at_download.get("draft_action") == DRAFT_ACTION_FINAL:
            completed_draft_source = _seedance_draft_source_value(recovery_at_download.get("draft_source"))
            if completed_draft_source:
                completed_draft_source["final_job_id"] = generation_id
                target = completed_draft_source.get("final_resolution")
                if target in DRAFT_FINAL_RESOLUTIONS:
                    completed_draft_source.setdefault("final_jobs", {})[target] = generation_id
                self._store_draft_source(completed_draft_source)
        self._set_generation_recovery_checkpoint(
            stage="local_succeeded",
            task_id=generation_id,
            # Reaching this boundary proves that the Broker returned a
            # completed task and that its video was downloaded, decoded,
            # verified, and atomically published.  A recovery that began with
            # an idempotent ``client_request`` identity is therefore promoted
            # to an authoritative Broker task here.  Keeping the provisional
            # identity would make the completed render block every later Run.
            task_identity="broker_task",
            status="succeeded",
            params={
                "model_id": effective_model_id,
                "output_format": effective_output_format,
                "return_last_frame": requested_last_frame,
                "_hmb_generation_origin": completed_origin,
                **({"_hmb_draft_source": completed_draft_source} if completed_draft_source else {}),
            },
        )
        # Stage the verified source before the persistence await. Normal workflow
        # saves retain this property; the journal retains the pending origin.
        self._record_completed_video_source(completed_origin, generation_id, saved)
        try:
            _review.update_case(generation_id, case_id=getattr(self, "_hmb_review_case_id", ""),
                                status="succeeded", output=saved.location,
                                stage_elapsed_seconds=getattr(self, "_hmb_review_stage_seconds", {}))
        except (OSError, ValueError, TypeError):
            logger.warning("Local completed-task evidence is unavailable.")
        await self._force_save_generation_recovery_checkpoint(
            required=False,
            reason="local_succeeded",
        )
        with suppress(Exception):
            self._update_parameter_visibility()
            self._sync_seedance_shot_widget(emit_change=True)
        self._submission_outcome_unknown = False
        if not self._runtime_node_is_live(require_registered=True):
            return
        with suppress(Exception):
            self._schedule_review_sync(generation_id)
        self._set_status_results(
            was_successful=True,
            result_details=(
                f"SUCCESS: FN AI Broker task {generation_id} succeeded.\n"
                f"Saved {effective_output_format.upper()}: {saved.location}"
            ),
        )

    async def _reuse_saved_generation_result(
        self, generation_id: str, checkpoint: dict[str, Any] | None = None,
    ) -> bool:
        """Restore an exact completed task without publishing its file again.

        A True result also consumes a callback made stale during validation;
        that callback must not fall through to downloading the old task.
        """
        checkpoint = deepcopy(checkpoint if checkpoint is not None else self._generation_recovery_state())
        if (checkpoint.get("stage") != "local_succeeded"
                or checkpoint.get("task_id") != generation_id):
            return False
        if (not self._runtime_node_is_live(require_registered=True)
                or bool(getattr(self, "is_cancellation_requested", False))):
            return True
        output_id = str(self.parameter_output_values.get("generation_id") or "").strip()
        if output_id and output_id != generation_id:
            raise RuntimeError("The saved video belongs to a different current task.")

        def saved_source() -> tuple[dict[str, Any], dict[str, Any]]:
            # Do not call the legacy source snapshot: it may adopt an artifact
            # using today's Shot selection instead of its completed-task owner.
            return (deepcopy(getattr(self, "_hmb_generated_video_source", {}) or {}),
                    deepcopy(self.get_parameter_value(GENERATED_VIDEO_SOURCE_PARAMETER) or {}))

        raw_sources = saved_source()
        def artifact_values() -> tuple[str, str]:
            return tuple(str(getattr(value, "value", value) or "") for value in (
                self.parameter_output_values.get("video_url"),
                self.parameter_output_values.get("VIDEO_OUT")))
        original_artifacts = artifact_values()
        sources = []
        for raw in raw_sources:
            if not raw:
                continue
            source = _generated_video_source_value(raw)
            if not source:
                raise RuntimeError("The saved video source is invalid.")
            sources.append(source)
        if sources and any(source != sources[0] for source in sources[1:]):
            raise RuntimeError("The saved video source records disagree.")
        if sources and sources[0].get("task_id") != generation_id:
            if _generated_video_origin(checkpoint.get("generation_origin")):
                raise RuntimeError("The saved video source does not match this completed task.")
            # Only intentionally keeps a previous Shot's routable source. It
            # is not evidence for this new result; verify Only's own persisted
            # destination + artifact below without changing that older source.
            sources = []

        def artifact_path(artifact: Any) -> Path | None:
            text = str(getattr(artifact, "value", artifact) or "").strip()
            if not text or urlparse(text).scheme in {"http", "https"}:
                return None
            resolved = File(text).resolve()
            return Path(str(getattr(resolved, "location", resolved))).resolve()

        if sources:
            path = Path(sources[0]["path"]).resolve()
        else:
            # Older/Only exports have no Shot provenance. Their persisted save
            # target and actual artifact must agree; the current output field
            # is editable and is never evidence for this older task.
            saved_target = str(checkpoint.get("output_file") or "").strip()
            current = self.parameter_output_values.get("VIDEO_OUT") or self.parameter_output_values.get("video_url")
            path = artifact_path(current)
            if (not saved_target or path is None
                    or path != artifact_path(saved_target)):
                raise RuntimeError("This completed task has no matching saved-video provenance.")

        def validate_saved_file() -> tuple[int, ...] | None:
            try:
                before = path.stat()
            except FileNotFoundError:
                return None  # Recover the same task's missing file normally.
            if not path.is_file() or before.st_size <= 0:
                raise RuntimeError("The saved video is empty or is not a regular file.")
            identity = lambda stat: (stat.st_dev, stat.st_ino, stat.st_size,
                                     stat.st_mtime_ns, stat.st_ctime_ns)
            _validate_decodable_mp4_file(path)
            verified = path.stat()
            if identity(before) != identity(verified):
                raise RuntimeError("The saved video changed while it was being verified.")
            return identity(verified)

        validation_error = None
        file_identity = None
        try:
            file_identity = await asyncio.to_thread(validate_saved_file)
        except Exception as exc:
            validation_error = exc
        if (not self._runtime_node_is_live(require_registered=True)
                or bool(getattr(self, "is_cancellation_requested", False))
                or self._generation_recovery_state() != checkpoint
                or str(self.parameter_output_values.get("generation_id") or "").strip() != output_id
                or saved_source() != raw_sources
                or artifact_values() != original_artifacts):
            return True
        if validation_error is not None:
            raise validation_error
        if file_identity is None:
            return False

        artifact = self.parameter_output_values.get("VIDEO_OUT")
        if artifact_path(artifact) != path:
            artifact = self.parameter_output_values.get("video_url")
        if artifact_path(artifact) != path:
            artifact = VideoUrlArtifact(value=str(path), name=path.name)
        self.parameter_output_values["VIDEO_OUT"] = artifact
        self.parameter_output_values["video_url"] = self._native_local_video_preview_artifact(artifact)
        self._hmb_last_success_video = artifact
        self.parameter_output_values["generation_id"] = generation_id
        self.parameter_output_values["generation_status"] = "succeeded"
        previous = self.parameter_output_values.get("provider_response")
        response = {"transport": "fn_ai_broker", "id": generation_id, "status": "succeeded"}
        if isinstance(previous, dict) and previous.get("id") == generation_id:
            if type(previous.get("provider_task_registered")) is bool:
                response["provider_task_registered"] = previous["provider_task_registered"]
        self.parameter_output_values["provider_response"] = response
        self._submission_outcome_unknown = False
        self._publish_generation_preview("succeeded", generation_id=generation_id, action="none")
        with suppress(Exception):
            self._schedule_review_sync(generation_id)
        self._set_status_results(
            was_successful=True,
            result_details=(f"SUCCESS: FN AI Broker task {generation_id} succeeded.\n"
                            f"Verified existing saved video: {path}"),
        )
        return True

    async def _refresh_async(self, *, from_active_run: bool = False) -> None:
        """Refresh the original route without ever creating a replacement task."""
        if not self._runtime_node_is_live(require_registered=True):
            return
        if self._generation_run_active.is_set() and not from_active_run:
            return
        if self._should_refresh_managed_seedance():
            try:
                await self._process_managed_seedance(refresh=True)
            except Exception as exc:
                self._set_status_results(was_successful=False, result_details=self._safe_exception_message(exc))
            return
        if _my_box_node.is_selected(self) or self._hmb_my_box_existing_task():
            await self._hmb_my_box_controller().run(refresh=True)
            return
        if not self._runtime_node_is_live(require_registered=True):
            return
        # A running generation already owns automatic polling.  Mixing a
        # manual refresh into it can race output publication even though both
        # operations target the same server job.
        if self._generation_run_active.is_set() and not from_active_run:
            return
        generation_id = ""
        operation_phase = "broker_lookup"
        try:
            generation_id = self._authoritative_existing_generation_id()
            if not generation_id:
                if self._generation_run_active.is_set():
                    return
                self._set_status_results(
                    was_successful=False,
                    result_details=(
                        "No FN AI Broker task ID is available. Run the node once or "
                        "put a confirmed task ID into Resume Task ID."
                    ),
                )
                return
            if self._hmb_generation_started_monotonic is None:
                self._hmb_generation_started_monotonic = self._monotonic()
                self._hmb_generation_started_at_ms = int(time.time() * 1000)
            generation_id = self._validate_task_id(generation_id)
            # A new SDK execution clears transient outputs before the lookup.
            # Keep the saved job visible even if the Broker is unavailable.
            checkpoint = self._generation_recovery_state()
            if checkpoint.get("task_id") == generation_id:
                self.parameter_output_values["generation_id"] = generation_id
                if checkpoint.get("status") and not self.parameter_output_values.get("generation_status"):
                    self.parameter_output_values["generation_status"] = checkpoint["status"]
            self._publish_generation_preview(
                "retrieving",
                generation_id=generation_id,
                action="none",
            )
            broker_origin = self._broker_server_for_task(generation_id)
            bridge = await self._ensure_broker_connected(server_url=broker_origin)
            if not self._runtime_node_is_live(require_registered=True):
                return
            if self._authoritative_existing_generation_id() != generation_id:
                return
            # Refresh retrieves status for this authoritative job only.  In
            # particular, an uncertain submission never replays
            # generate_seedance (the create-task request) here.
            try:
                response = await asyncio.to_thread(bridge.refresh_job, generation_id, timeout=300)
            except _BrokerError as exc:
                preparing = _broker_submission_is_preparing(exc, broker_origin, task_id=generation_id)
                if exc.status_code not in {503, 504} and not preparing:
                    raise
                if preparing or exc.status_code == 503:
                    await self._sleep(2.0)
                if (not self._runtime_node_is_live(require_registered=True)
                        or self._authoritative_existing_generation_id() != generation_id):
                    return
                response = await asyncio.to_thread(bridge.refresh_job, generation_id, timeout=6.0)
            if not self._runtime_node_is_live(require_registered=True):
                return
            if self._authoritative_existing_generation_id() != generation_id:
                return
            task = self._normalize_broker_task(
                response,
                fallback_job_id=generation_id,
                server_url=broker_origin,
            )
            if not self._runtime_node_is_live(require_registered=True):
                return
            status = str(task["status"])
            recovery_contract = self._generation_recovery_state()
            requested_generation_id = generation_id
            # Retrieval is not a new Final submission. In particular an
            # authored Final menu, expired source or consumed final_request_id
            # must not prevent downloading this already accepted task.
            same_task = recovery_contract.get("task_id") == requested_generation_id
            raw_model = str((recovery_contract.get("model_id") if same_task else "")
                            or self.get_parameter_value("model_id") or MODEL_NAME_SEEDANCE_2_5)
            refresh_params = {
                "model_id": raw_model if same_task else MODEL_ID_ALIASES.get(raw_model, raw_model),
                "output_format": (recovery_contract.get("output_format") if same_task else "")
                    or self.get_parameter_value("output_format") or DEFAULT_OUTPUT_FORMAT,
                "return_last_frame": bool(recovery_contract.get("return_last_frame")) if same_task
                    else bool(self.get_parameter_value("return_last_frame")),
                "_hmb_broker_server_url": broker_origin,
            }
            refresh_params["_hmb_generation_origin"] = _generated_video_origin(
                recovery_contract.get("generation_origin")
                if recovery_contract.get("task_id") == requested_generation_id else None
            )
            resolved_generation_id = str(task["id"])
            preserve_local_success = bool(
                recovery_contract.get("stage") == "local_succeeded"
                and recovery_contract.get("task_id") == requested_generation_id
            )
            if (
                resolved_generation_id != requested_generation_id
                and not (
                    recovery_contract.get("task_identity") == "client_request"
                    and recovery_contract.get("task_id")
                    == requested_generation_id
                )
            ):
                raise _BrokerProtocolError(
                    "FN AI Broker returned a different task ID while refreshing "
                    "an identity that was not a matching provisional request."
                )
            # A successful status lookup resolves a provisional idempotency
            # key into an actual Broker task.  The Broker may retain the same
            # hmb-* value or return a canonical job ID; either form is now an
            # authoritative task identity and must replace the provisional
            # recovery identity.
            generation_id = resolved_generation_id
            await self._run_blocking_generation_stage(self._observe_reference_lease_response,
                response, bridge, broker_origin, requested_generation_id,
                recovery_contract.get("reference_lease_id", ""))
            if preserve_local_success:
                operation_phase = "local_validation"
                if await self._reuse_saved_generation_result(
                    generation_id, recovery_contract,
                ):
                    return
            if status == "succeeded":
                operation_phase = "local_result"
            recovery_destination = (
                self._build_recovery_output_destination(recovery_contract)
                if status == "succeeded"
                else None
            )
            if recovery_contract.get("task_id") == requested_generation_id:
                if recovery_contract.get("model_id"):
                    refresh_params["model_id"] = recovery_contract["model_id"]
                if recovery_contract.get("output_format"):
                    refresh_params["output_format"] = recovery_contract[
                        "output_format"
                    ]
                refresh_params["return_last_frame"] = bool(
                    recovery_contract.get("return_last_frame")
                )
            self._set_broker_task_outputs(
                task,
                generation_id=generation_id,
                status=status,
                requested_generation_id=requested_generation_id,
                preview_action=(
                    "refresh_existing"
                    if status in {"queued", "running", "submission_unknown"}
                    else "none"
                ),
            )
            if not preserve_local_success:
                if (status in TERMINAL_FAILURE_STATUSES and same_task
                        and not recovery_contract.get("render_input_sha256")):
                    # Establish a legacy signature only after a confirmed failed lookup.
                    with suppress(ValueError, RuntimeError, TypeError, KeyError, AttributeError):
                        refresh_params["_hmb_recovered_render_input_sha256"] = self._render_authoring_digest()
                self._set_generation_recovery_checkpoint(
                    stage=(
                        "remote_succeeded"
                        if status == "succeeded"
                        else "submission_unknown"
                        if status == "submission_unknown"
                        else "terminal"
                        if status in TERMINAL_FAILURE_STATUSES
                        or task.get("terminal") is True
                        else "refresh"
                    ),
                    task_id=generation_id,
                    task_identity="broker_task",
                    status=status,
                    params=refresh_params,
                    terminal=bool(
                        status in TERMINAL_FAILURE_STATUSES
                        or task.get("terminal") is True
                    ),
                    terminal_task=task if status in TERMINAL_FAILURE_STATUSES else None,
                )
                await self._force_save_generation_recovery_checkpoint(
                    required=False,
                    reason="manual_refresh",
                )
            if status == "succeeded":
                refresh_output_format = str(
                    refresh_params.get("output_format") or DEFAULT_OUTPUT_FORMAT
                )
                destination = recovery_destination
                if destination is None:
                    raise RuntimeError(
                        "Seedance recovery output destination is unavailable."
                    )
                self._preflight_output_destination(
                    destination,
                    refresh_output_format,
                )
                await self._save_completed_task(
                    task,
                    generation_id,
                    destination,
                    model_id=str(refresh_params["model_id"]),
                    output_format=refresh_output_format,
                    return_last_frame=bool(
                        refresh_params.get("return_last_frame")
                    ),
                )
                return
            if status == "submission_unknown":
                self._set_status_results(
                    was_successful=False,
                    result_details=self._broker_unconfirmed_task_message(task, generation_id),
                )
                return
            if status in TERMINAL_FAILURE_STATUSES:
                self._set_status_results(
                    was_successful=False,
                    result_details=self._broker_terminal_failure_message(
                        task, generation_id
                    ) + " The task is confirmed terminal. No replacement render was submitted.",
                )
                return
            self.status_component.clear_execution_status(
                initial_message=(
                    f"FN AI Broker task {generation_id} is still {status} on the "
                    "server. Rendering continues even if this node disconnects. "
                    "Refresh / Retrieve Result checks this same job only and never "
                    "starts a duplicate render."
                )
            )
        except Exception as exc:
            if not self._runtime_node_is_live(require_registered=True):
                return
            if bool(getattr(self, "is_cancellation_requested", False)):
                return
            if generation_id and self._authoritative_existing_generation_id() != generation_id:
                return
            if operation_phase != "local_validation" and generation_id:
                # A failed GET cannot undo an independently verified local
                # success. This path never creates a replacement server task.
                try:
                    if await self._reuse_saved_generation_result(generation_id):
                        return
                except Exception as local_exc:
                    exc = local_exc
                    operation_phase = "local_result"
            recovery_checkpoint = self._generation_recovery_state()
            if operation_phase in {"local_result", "local_validation"}:
                self._publish_generation_preview(
                    "failed", generation_id=generation_id, action="refresh_existing",
                )
                self._set_status_results(
                    was_successful=False,
                    result_details=(
                        f"Task result retrieval / local save failed ({type(exc).__name__}). "
                        f"Existing task ID: {generation_id or 'ID'}. "
                        "Check the saved video, destination permissions and available disk space. "
                        "Existing files were preserved; no new render was submitted. "
                        "Refresh / Retrieve Result checks this same task."
                    ),
                )
                return
            missing_client_request = bool(
                isinstance(exc, _BrokerError)
                and exc.status_code in {404, 410}
                and recovery_checkpoint.get("task_identity") == "client_request"
                and recovery_checkpoint.get("task_id") == generation_id
            )
            if missing_client_request:
                # A bare 404/410 can be a different account/server, an older
                # Broker without client-key lookup, or a missing audit record.
                # It does not prove the provider never accepted this request.
                # A structured expired task was handled above as terminal.
                self._publish_generation_preview(
                    "submission_unknown", generation_id=generation_id,
                    action="refresh_existing",
                )
                self._set_status_results(
                    was_successful=False,
                    result_details=(
                        f"The Broker could not find client request {generation_id} "
                        f"(HTTP {exc.status_code}). This alone does not confirm that "
                        "no render was accepted. The saved ID was retained. Check "
                        "the same Broker server and login used for submission, then "
                        "click Status > Refresh / Retrieve Result. If it still cannot "
                        "be found, ask the Broker administrator to confirm the request's "
                        "provider-side outcome; no replacement render was submitted."
                    ),
                )
                return
            safe_detail = (
                str(exc) if isinstance(exc, _BrokerError) else type(exc).__name__
            )
            saved_task = recovery_checkpoint if recovery_checkpoint.get("task_id") == generation_id else {}
            known_response = self.parameter_output_values.get("provider_response")
            if not isinstance(known_response, dict) or known_response.get("id") != generation_id:
                known_response = {}
            known_status = saved_task.get("status") or str(known_response.get("status") or "").strip().lower()
            status_code = exc.status_code if isinstance(exc, _BrokerError) else None
            if known_status in TERMINAL_FAILURE_STATUSES:
                terminal_task = {**known_response, **saved_task.get("terminal_diagnostic", {}), "status": known_status}
                if status_code in {404, 410}:
                    refresh_message = f"The Broker could not return this saved job (HTTP {status_code})."
                elif status_code in {401, 403}:
                    refresh_message = f"The Broker denied access to this saved job (HTTP {status_code})."
                elif status_code is not None:
                    refresh_message = f"The Broker returned HTTP {status_code} while checking this saved job."
                else:
                    refresh_message = "Refresh could not contact the Broker."
                saved_result = self._broker_terminal_failure_message(terminal_task, generation_id or "ID")
                if status_code == 404:
                    detail = (f"{refresh_message} Check the Broker account and project access used to submit this job. "
                              "No replacement render was submitted.\nSaved result: " + saved_result)
                else:
                    detail = (f"{refresh_message} No replacement render was submitted.\nSaved result: "
                              + saved_result + "\nLookup details: " + safe_detail)
                preview_action = "none"
            elif status_code == 404:
                detail = (f"The Broker could not return task {generation_id or 'ID'} (HTTP 404). "
                          "Its render status is unconfirmed. Check the Broker account and project access used to submit it. "
                          "Refresh / Retrieve Result checks this same task only. No replacement render was submitted.")
                preview_action = "refresh_existing" if generation_id else "none"
            else:
                detail = (
                    "The Broker connection is currently unavailable, but the existing "
                    f"task {generation_id or 'ID'} may still be rendering. Refresh / "
                    "Retrieve Result checks the same job without creating a duplicate. "
                    "Details: "
                    + safe_detail
                )
                preview_action = "refresh_existing" if generation_id else "none"
            self._publish_generation_preview(
                "failed",
                generation_id=generation_id,
                action=preview_action,
            )
            self._set_status_results(
                was_successful=False,
                result_details=detail,
            )

    def _on_refresh_clicked(
        self,
        _button: Any,
        _details: Any,
    ) -> NodeMessageResult:
        if not self._runtime_node_is_live(require_registered=True):
            return NodeMessageResult(
                success=False,
                details="Seedance refresh is unavailable because the node is inactive.",
                response=_details,
                altered_workflow_state=False,
            )
        with self._generation_refresh_lock:
            if (
                self._generation_refresh_running
                or self._generation_run_active.is_set()
                or self._hmb_draft_finalize_pending
            ):
                return NodeMessageResult(
                    success=True,
                    details=(
                        "Seedance refresh was acknowledged, but this node is already "
                        "busy; no duplicate request was scheduled."
                    ),
                    response=_details,
                    altered_workflow_state=False,
                )
            self._generation_refresh_running = True

        def _finished(_future: Any = None) -> None:
            with self._generation_refresh_lock:
                self._generation_refresh_running = False

        try:
            event_loop = getattr(GriptapeNodes.EventManager(), "event_loop", None)
            if event_loop is not None and event_loop.is_running():
                # Retained parameter/output state belongs to Griptape's engine
                # loop. _refresh_async offloads Broker and media blocking work,
                # so scheduling the coroutine here keeps node mutation ordered
                # without occupying the loop during network I/O.
                future = asyncio.run_coroutine_threadsafe(
                    self._refresh_async(), event_loop
                )
                future.add_done_callback(_finished)
                return NodeMessageResult(
                    success=True,
                    details="Existing Seedance task refresh was scheduled.",
                    response=_details,
                    altered_workflow_state=False,
                )
        except Exception:
            pass

        def _runner() -> None:
            # Compatibility hosts without an initialized EventManager loop use
            # an isolated fallback. Normal desktop execution takes the ordered
            # engine-loop path above.
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self._refresh_async())
            finally:
                loop.close()
                _finished()

        try:
            threading.Thread(
                target=_runner,
                name=f"{self.name}-refresh",
                daemon=True,
            ).start()
        except Exception as exc:
            _finished()
            logger.warning(
                "%s could not schedule the existing-task refresh (%s).",
                self.name,
                type(exc).__name__,
            )
            return NodeMessageResult(
                success=False,
                details="Existing Seedance task refresh could not be scheduled.",
                response=_details,
                altered_workflow_state=False,
            )
        return NodeMessageResult(
            success=True,
            details="Existing Seedance task refresh was scheduled.",
            response=_details,
            altered_workflow_state=False,
        )

    def after_node_deleted(self, *args: Any, **kwargs: Any) -> Any:
        """Invalidate every delayed Broker/UI callback without blocking delete."""

        # Run before marking this object deleted. If recovery cannot remove an
        # already-invalid dynamic-list edge, raising ValueError lets the host
        # abort cleanly without leaving a live node that has surrendered Shot
        # ownership.
        self._discard_dangling_owned_list_connections_before_delete()
        self._hmb_release_finish_receipt()
        controller = getattr(self, "_hmb_my_box_controller_instance", None)
        if controller is not None:
            controller.invalidate(deleted=True)
        if not bool(getattr(self, "_hmb_node_deleted", False)):
            self._hmb_node_deleted = True
            if self._hmb_only_shot_catalog_task is not None:
                self._hmb_only_shot_catalog_task.cancel()
            _shot_routing.set_shot_edit_lock(self, None)
            draft_status_future = getattr(self, "_hmb_draft_final_status_future", None)
            if draft_status_future is not None:
                draft_status_future.cancel()
            final_future = getattr(self, "_hmb_draft_finalize_future", None)
            if final_future is not None:
                final_future.cancel()
            self._hmb_review_sync_epoch = int(getattr(self, "_hmb_review_sync_epoch", 0)) + 1
            with self._generation_refresh_lock:
                self._generation_run_active.clear()
                self._generation_refresh_running = False
            with self._broker_action_lock:
                self._broker_action_running = False
            for task in tuple(self._detached_submission_tasks):
                with suppress(Exception):
                    task.cancel()
            self._detached_submission_tasks.clear()
            self._retire_deleted_generation_recovery()
            # Release this exact (channel_uuid, shot_uuid) claim while the host
            # still exposes the deleted object as a same-flow anchor.  The
            # shared helper excludes `_hmb_node_deleted`, so surviving Seedance
            # selectors immediately regain the Shot without another user edit.
            with suppress(Exception):
                _shot_routing.schedule_post_deletion_reconcile(self)
        if bool(getattr(self, "_hmb_delete_parent_called", False)):
            return None
        self._hmb_delete_parent_called = True
        parent = getattr(super(), "after_node_deleted", None)
        return parent(*args, **kwargs) if callable(parent) else None

    async def _process_generation(self) -> None:
        if self._uses_managed_seedance() and not self._generation_recovery_blocks_new_submission():
            await self._process_managed_seedance(refresh=bool(self.get_parameter_value("resume_generation_id")))
            return
        self._hmb_project_selection_guard = None
        self._hmb_review_case_id = ""
        self._hmb_review_inputs = {}
        self._hmb_review_stage = ""
        self._hmb_review_stage_started = time.monotonic()
        self._hmb_review_stage_seconds = {}
        self._hmb_generation_run_origin = (
            {} if str(self.get_parameter_value("resume_generation_id") or "").strip()
            else self._capture_generated_video_origin()
        )
        self._hmb_reference_upload_lease_id = self._generation_recovery_state().get("reference_lease_id", "")
        await self._run_blocking_generation_stage(
            self._cleanup_temporary_video_uploads
        )
        self._submission_outcome_unknown = False
        try:
            await self._process_generation_impl()
        finally:
            self._hmb_project_selection_guard = None
            if self._submission_outcome_unknown:
                self._defer_temporary_video_upload_cleanup()
            else:
                await self._run_blocking_generation_stage(
                    self._cleanup_temporary_video_uploads
                )

    async def _process_generation_impl(self) -> None:
        """Submit and poll Seedance exclusively through the FN AI Broker."""
        if not self._runtime_node_is_live(require_registered=True):
            return
        requested_resume_id = str(
            self.get_parameter_value("resume_generation_id") or ""
        ).strip()
        recovery_before_run = self._generation_recovery_state()
        if (requested_resume_id
                and await self._reuse_saved_generation_result(requested_resume_id, recovery_before_run)):
            return
        matching_resume = bool(requested_resume_id and requested_resume_id == recovery_before_run.get("task_id"))
        if (not matching_resume or recovery_before_run.get("status") in TERMINAL_FAILURE_STATUSES) and self._retry_uses_existing_generation(recovery_before_run):
            await self._refresh_async(from_active_run=True)
            return
        shot_code = "" if requested_resume_id else self._require_production_shot_code(from_play=True)
        if not requested_resume_id and (not self._draft_final_requested() or self._manual_reference_unverified()):
            await self._await_manual_reference_content()
        if not requested_resume_id or (
            self._generation_recovery_blocks_new_submission()
            and requested_resume_id != recovery_before_run.get("task_id")
        ):
            self._assert_new_submission_is_safe()
        self._set_safe_defaults()
        self._begin_generation_preview()
        self._set_generation_status("resolving_inputs", generation_id="")
        params = self._get_parameters()
        self._hmb_project_selection_guard = None
        draft_action = params.get("draft_action", DRAFT_ACTION_OFF)
        self._hmb_active_draft_action = draft_action
        draft_final = draft_action == DRAFT_ACTION_FINAL
        if not params["resume_generation_id"] and not draft_final:
            # Resolve and validate the selected ImageAsset/VideoPicker Shot
            # before destination preparation, authentication, uploads, or a
            # billable Broker create-task request. Prompt text remains manual.
            params = await self._await_render_source_read(
                lambda: self._resolve_exact_shot_generation_inputs(params)
            )
            if not isinstance(self, _HMBWebRerenderExecution):
                params["_hmb_render_input_sha256"] = self._render_authoring_digest()
                selection = params.get("_hmb_imageasset_project_selection")
                if not isinstance(selection, dict):
                    raise ValueError("A verified selected ImageAsset project is required before rendering.")
                self._assert_imageasset_project_selection(selection)
                self._hmb_project_selection_guard = {"selection": deepcopy(selection),
                    "loop": asyncio.get_running_loop(), "thread": threading.get_ident()}
            resolved_origin = self._capture_generated_video_origin()
            captured_origin = _generated_video_origin(getattr(self, "_hmb_generation_run_origin", None))
            if captured_origin and captured_origin != resolved_origin:
                raise ValueError("The selected Shot changed before generation inputs were prepared. Run the selected Shot again.")
            params["_hmb_generation_origin"] = captured_origin or resolved_origin
            if isinstance(self, _HMBWebRerenderExecution):
                params["_hmb_shot_hierarchy"] = deepcopy(self._web_params.get("_hmb_shot_hierarchy", {}))
            else:
                origin = params["_hmb_generation_origin"]
                params["_hmb_shot_hierarchy"] = _shot_routing.capture_shot_hierarchy(
                    self, origin.get("channel_uuid", ""), origin.get("shot_uuid", "")
                )
        else:
            params["_hmb_generation_origin"] = _generated_video_origin(
                params.get("_hmb_draft_source", {}).get("generation_origin") if draft_final and not params["resume_generation_id"] else
                recovery_before_run.get("generation_origin")
                if recovery_before_run.get("task_id") == params["resume_generation_id"] else None
            )
            params["_hmb_shot_hierarchy"] = deepcopy(recovery_before_run.get("shot_hierarchy", {}))
        if shot_code:
            params["_hmb_production_shot_code"] = shot_code
        self._validate_parameters(params)
        resume_generation_id = params["resume_generation_id"]
        self._hmb_pending_sound = {"snapshot": deepcopy(params.get("_hmb_sound_snapshot") or {}),
            "tracks": deepcopy(params.get("_hmb_sound_tracks") or []),
            "provenance": deepcopy(params.get("_hmb_sound_provenance") or {}),
            "origin": deepcopy(params.get("_hmb_generation_origin") or {})}
        decode_verifier: _MP4DecodeVerifier | None = None

        advanced_seedance_v2 = bool(
            not resume_generation_id
            and not draft_final
            and params.get("model_id") == SEEDANCE_2_5_MODEL_ID
            and _HMBAIBrokerBridge._seedance_v2_requested(
                task=str(
                    params.get(TASK_PARAMETER) or TASK_REFERENCE_TO_VIDEO
                ),
                output_format=str(
                    params.get("output_format") or DEFAULT_OUTPUT_FORMAT
                ),
                return_last_frame=bool(params.get("return_last_frame")),
                resolution=params.get("resolution"),
            )
        )
        if not resume_generation_id:
            # A new render can incur usage. Prove that this installation can
            # decode-verify the completed MP4 before contacting/authenticating
            # with the Broker or preparing any temporary reference uploads.
            decode_verifier = await self._run_blocking_generation_stage(
                _resolve_mp4_decode_verifier
            )
            if not self._runtime_node_is_live(require_registered=True):
                return
            logger.info(
                "%s using MP4 decode verifier %s (%s)",
                self.name,
                decode_verifier.executable,
                decode_verifier.backend,
            )
        # The Broker generation request is the sole usage/quota/accounting authority.
        prevalidated_destination = None
        if (not resume_generation_id and draft_action == DRAFT_ACTION_OFF
                and params.get("output_format") == DEFAULT_OUTPUT_FORMAT):
            # MP4 cannot fall back to another format. Preserve the established
            # local output rejection before Broker authentication for this path.
            prevalidated_destination = self._build_generation_output_destination()
            self._preflight_output_destination(prevalidated_destination, DEFAULT_OUTPUT_FORMAT)

        self._set_generation_status("connecting_broker", generation_id="")
        broker_origin = (
            self._broker_server_for_task(
                resume_generation_id, checkpoint=recovery_before_run,
            ) if resume_generation_id else self._selected_broker_server_url()
        )
        draft_source = _seedance_draft_source_value(params.get("_hmb_draft_source"))
        if (not resume_generation_id and draft_final
                and draft_source.get("draft_job_id") == params.get("draft_job_id")):
            broker_origin = draft_source["broker_server_url"]
        bridge = await self._ensure_broker_connected(server_url=broker_origin)
        params["_hmb_broker_server_url"] = broker_origin
        if not resume_generation_id:
            discover_queue = getattr(bridge, "queue_admission", None)
            admission = await asyncio.to_thread(discover_queue, refresh=True) if callable(discover_queue) else None
            if admission is not None:
                selected_project = params.get("_hmb_imageasset_project_selection")
                operation = "draft_final" if draft_final else "only" if isinstance(selected_project, dict) and selected_project.get("schema") == ONLY_PROJECT_SELECTION_SCHEMA else "video"
                params["_hmb_queue_only_headers"] = bridge._queue_admission_headers(admission, operation)
        if not self._runtime_node_is_live(require_registered=True):
            return
        final_intent = ""
        draft_final_identity = None
        expected_stock_draft_source = None
        if draft_final and not resume_generation_id and not isinstance(self, _HMBWebRerenderExecution):
            state = await self._query_draft_final_server_state(draft_source, bridge=bridge)
            target = _draft_final_target_state(state, params["resolution"])
            already_used = draft_source.get("final_request_id") or draft_source.get("final_job_id") or draft_source.get("final_jobs")
            if ((already_used and not state.get("finals_by_resolution"))
                    or target.get("state") != "available" or target.get("eligible") is not True):
                raise _BrokerProtocolError(
                    "This Draft Final is already reserved, unavailable, or awaiting confirmation. "
                    "Review the existing Draft/Final task on the web; no new render was submitted."
                )
            final_intent = target["idempotency_key"]
            if state.get("finals_by_resolution"):
                draft_final_identity = (target["owner_user_id"], self._hmb_draft_final_status_cache["identity"][-1])
                expected_stock_draft_source = target.get("stock_draft_source")
        selection = params.get("_hmb_imageasset_project_selection")
        if (not resume_generation_id and not draft_final and isinstance(selection, dict)
                and selection.get("schema") == ONLY_PROJECT_SELECTION_SCHEMA):
            await asyncio.to_thread(bridge.require_generation_project_selection,
                                    ONLY_PROJECT_SELECTION_SCHEMA, timeout=5.0)
            self._assert_operation_project_selection()
        draft_output_options = params.get("_hmb_draft_authored_output") or {}
        if expected_stock_draft_source is not None:
            params.update(draft_output_options)
            params["_hmb_stock_draft_output"] = True
        authored_output_format = str(draft_output_options.get("output_format") or params.get("output_format") or DEFAULT_OUTPUT_FORMAT)
        if not resume_generation_id and draft_action != DRAFT_ACTION_OFF:
            params["output_format"] = await asyncio.to_thread(
                bridge.require_seedance_draft_features, timeout=10.0,
                output_format=str(params.get("output_format") or DEFAULT_OUTPUT_FORMAT),
                allow_output_fallback=expected_stock_draft_source is None,
                final_resolution=params["resolution"] if draft_final else None,
                **({"stock_output": True, "return_last_frame": params.get("return_last_frame", False)}
                   if expected_stock_draft_source is not None else {}),
            )
            if not self._runtime_node_is_live(require_registered=True):
                return
        if advanced_seedance_v2:
            # Task-declared 2.5 modes must be advertised by the authenticated
            # Broker before any reference media is uploaded or any billable
            # create-task request can be made. The legacy Text/Frame v1 contract
            # returns immediately.
            params["output_format"] = await asyncio.to_thread(
                bridge.require_seedance_features,
                model_id=str(params["model_id"]),
                task=str(params.get(TASK_PARAMETER) or TASK_REFERENCE_TO_VIDEO),
                output_format=str(
                    params.get("output_format") or DEFAULT_OUTPUT_FORMAT
                ),
                return_last_frame=bool(params.get("return_last_frame")),
                timeout=10.0,
                allow_output_fallback=draft_action == DRAFT_ACTION_OFF,
                refresh=True,
                draft=draft_action != DRAFT_ACTION_OFF,
                resolution=params.get("resolution"),
            )
            if not self._runtime_node_is_live(require_registered=True):
                return

        stock_scope = None
        requires_stock_settings = not resume_generation_id and not draft_final and _requires_stock_seedance_settings(
            str(params.get(TASK_PARAMETER) or TASK_REFERENCE_TO_VIDEO), params.get("duration"),
            audio=params.get("reference_audio"),
            visual=params.get("reference_images") or self._generation_video_reference_values(params),
        )
        reference_draft_scope = _HMBAIBrokerBridge._uses_reference_draft_scope(
            bridge, task=str(params.get(TASK_PARAMETER) or TASK_REFERENCE_TO_VIDEO),
            mode=params.get("_hmb_generation_mode"), draft=draft_action == DRAFT_ACTION_PREVIEW,
            resolution=params.get("resolution"),
        )
        stock_draft_advertised = (not resume_generation_id and draft_action == DRAFT_ACTION_PREVIEW
                                  and (getattr(bridge, "_stock_draft_project_scope", False) is True or reference_draft_scope))
        if requires_stock_settings or stock_draft_advertised:
            mode = params.get("_hmb_generation_mode")
            native_stock_project = (
                not isinstance(self, _HMBWebRerenderExecution) and not params.get("_hmb_queue_only_headers")
                and params.get("execution_expires_after") in (None, 172800)
                and mode in {"shot", "only"}
                and (mode != "shot" or _generation_submission_shot(params.get("_hmb_generation_origin")))
                and isinstance(selection, dict)
                and selection.get("schema") in {PROJECT_SELECTION_SCHEMA, ONLY_PROJECT_SELECTION_SCHEMA}
            )
            if requires_stock_settings and not native_stock_project:
                raise _StockDraftPreflightError(
                    "Automatic duration and audio-only references require a verified company Ark project."
                )
            if native_stock_project:
                project = resolve_project(params)
                self._assert_operation_project_selection()
                if selection.get("project") != {key: project[key] for key in ("project_id", "project_name")}:
                    raise _StockDraftPreflightError("The Stock Seedance project selection does not match the generation request.")
                stock_scope = await asyncio.to_thread(
                    bridge._verify_stock_project, project["project_id"], mode=mode,
                    draft=draft_action == DRAFT_ACTION_PREVIEW, timeout=10.0, required=requires_stock_settings,
                    **({"reference_draft": True} if reference_draft_scope else {}),
                )
                if stock_scope is not None:
                    params["_hmb_stock_settings_required"] = True
                    params["_hmb_stock_mixed_references"] = stock_scope.mixed_references
                    if stock_scope.draft:
                        params.update(draft_output_options)
                        params["output_format"] = authored_output_format
                        stock_scope.require_draft_output(authored_output_format, params.get("return_last_frame", False))
                        params["_hmb_stock_draft_output"] = True

        if not resume_generation_id and params["output_format"] != authored_output_format:
            logger.info("%s using provider-supported %s for this request and save target; authored %s is unchanged.",
                        self.name, str(params["output_format"]).upper(), authored_output_format.upper())
        # Freeze the request and save target together only after authenticated
        # format selection. Resume uses its original format and never resolves anew.
        self._set_generation_status("preparing_output", generation_id="")
        resume_draft_checkpoint = bool(
            resume_generation_id and recovery_before_run.get("task_id") == resume_generation_id
            and recovery_before_run.get("draft_action") in {DRAFT_ACTION_PREVIEW, DRAFT_ACTION_FINAL}
        )
        resume_output_checkpoint = bool(
            resume_generation_id and recovery_before_run.get("task_id") == resume_generation_id
            and recovery_before_run.get("output_file")
        )
        if resume_draft_checkpoint and not recovery_before_run.get("output_file"):
            raise _BrokerProtocolError("The saved Draft output path is unavailable. No new render was submitted.")
        if resume_output_checkpoint:
            if not recovery_before_run.get("output_file"):
                raise _BrokerProtocolError("The saved Draft output path is unavailable. No new render was submitted.")
            destination = self._build_recovery_output_destination(recovery_before_run)
            params["_hmb_output_file"] = recovery_before_run["output_file"]
            saved_format = str(recovery_before_run.get("output_format") or "").strip().lower()
            if saved_format not in OUTPUT_FORMAT_CHOICES:
                saved_suffix = Path(recovery_before_run["output_file"]).suffix.lower().lstrip(".")
                saved_format = saved_suffix if saved_suffix in OUTPUT_FORMAT_CHOICES else DEFAULT_OUTPUT_FORMAT
            params["output_format"] = saved_format
            if type(recovery_before_run.get("return_last_frame")) is bool:
                params["return_last_frame"] = recovery_before_run["return_last_frame"]
        else:
            destination = (prevalidated_destination if prevalidated_destination is not None else
                           self._build_generation_output_destination(draft=draft_action != DRAFT_ACTION_OFF))
        draft_client_request_id = ""
        if not resume_generation_id and draft_action != DRAFT_ACTION_OFF:
            context = self._active_draft_final_context()
            draft_client_request_id = final_intent or (context["client_request_id"] if context is not None else
                _seedance_draft_final_request_id(params["draft_job_id"]) if draft_action == DRAFT_ACTION_FINAL else
                self._new_generation_client_request_id())
            if draft_action == DRAFT_ACTION_PREVIEW:
                params["_hmb_draft_started_at_ms"] = int(time.time() * 1000)
                params["_hmb_draft_reuse_window_seconds"] = getattr(bridge, "_seedance_draft_reuse_window_seconds", None)
            draft_output_format = str(params["output_format"])
            # Explicit paths and connected destinations may still contain an
            # unbound {_index} even after build_file(_index=1).
            base = next(self._output_destination_candidates(destination, draft_output_format))
            phase = "draft480p" if draft_action == DRAFT_ACTION_PREVIEW else f"final{params['resolution']}"
            unique_path = base.with_name(f"{base.stem}-{phase}-{draft_client_request_id}.{draft_output_format}")
            destination = _SeedanceDraftOutputDestination(str(unique_path))
            params["_hmb_output_file"] = str(unique_path)
        preflight_output = self._preflight_output_destination(
            destination,
            str(params.get("output_format") or DEFAULT_OUTPUT_FORMAT),
        )
        if not resume_generation_id and draft_action == DRAFT_ACTION_OFF:
            destination = _SeedanceResolvedOutputDestination(
                destination, str(preflight_output),
            )
            params["_hmb_output_file"] = str(preflight_output)

        started = self._monotonic()
        timeout = params["generation_timeout_seconds"]
        deadline = started + timeout
        poll_interval = params["poll_interval_seconds"]
        final_task: dict[str, Any] | None = None
        consecutive_status_retries = 0

        if resume_generation_id:
            generation_id = self._validate_task_id(resume_generation_id)
            if not self._runtime_node_is_live(require_registered=True):
                return
            self._set_broker_task_outputs(
                {"id": generation_id, "status": "resuming"},
                generation_id=generation_id,
                status="resuming",
            )
            self._set_generation_recovery_checkpoint(
                stage="resume",
                task_id=generation_id,
                task_identity=(
                    "client_request"
                    if recovery_before_run.get("task_id") == generation_id
                    and recovery_before_run.get("task_identity") == "client_request"
                    else "broker_task"
                ),
                status="resuming",
                params=params,
            )
            await self._force_save_generation_recovery_checkpoint(
                required=False,
                reason="resume",
            )
            logger.info("%s resuming FN AI Broker task %s", self.name, generation_id)
        else:
            if not self._runtime_node_is_live(require_registered=True):
                return
            self._set_generation_status("preparing_media", generation_id="")
            cloud_display_sources = {}
            if not draft_final:
                self._assert_operation_project_selection()
                params = await self._run_blocking_generation_stage(self._registered_image_inputs, params)
                try:
                    self._hmb_review_inputs = await self._run_blocking_generation_stage(
                        self._capture_creation_review_inputs, params,
                    )
                except (OSError, ValueError, TypeError):
                    self._hmb_review_inputs = {"status": "capture_unavailable"}
                if await _negotiate_cloud_reference_proof(
                    bridge, broker_origin, params,
                    **({"expected_auth_digest": stock_scope.auth_digest} if stock_scope is not None else {}),
                ):
                    params = dict(params, _hmb_cloud_reference_proof_v1=True)
                cloud_display_sources = self._cloud_reference_display_sources(
                    params, include_widget_slots=params.get("_hmb_cloud_reference_proof_v1") is True,
                )
                storage_context = ()
                if params.get("_hmb_managed_tos_upload") is True:
                    storage_context = (_CLOUD_DRIVER_UNSET, (bridge, stock_scope.auth_digest if stock_scope else ""))
                params = await self._run_blocking_generation_stage(
                    self._prepare_video_references_for_run,
                    dict(params, _hmb_intake_display_sources=cloud_display_sources),
                    *storage_context,
                )
                self._assert_operation_project_selection()
            if not self._runtime_node_is_live(require_registered=True):
                return
            payload = await self._run_blocking_generation_stage(
                self._build_broker_payload,
                params,
            )
            self._assert_agent_result_available(str(params.get("prompt") or ""), allow_resume=False)
            client_request_id = draft_client_request_id or self._new_generation_client_request_id()
            payload["client_request_id"] = client_request_id
            await self._run_blocking_generation_stage(
                self._start_review_case, client_request_id, str(payload.get("prompt") or ""),
            )
            if not self._runtime_node_is_live(require_registered=True):
                return
            params["_hmb_reference_upload_lease_id"] = await self._run_blocking_generation_stage(
                self._bind_temporary_reference_lease, bridge, broker_origin, client_request_id, payload)
            self._set_broker_task_outputs(
                {"id": client_request_id, "status": "submitting"},
                generation_id=client_request_id,
                status="submitting",
            )
            if draft_final:
                final_source = _seedance_draft_source_value(params.get("_hmb_draft_source"))
                if final_source:
                    previous_target = final_source.get("final_resolution")
                    if previous_target in DRAFT_FINAL_RESOLUTIONS and final_source.get("final_job_id"):
                        final_source.setdefault("final_jobs", {})[previous_target] = final_source["final_job_id"]
                    final_source.pop("final_job_id", None)
                    final_source["final_request_id"] = client_request_id
                    final_source["final_resolution"] = params["resolution"]
                    params["_hmb_draft_source"] = final_source
                    self._store_draft_source(final_source)
            self._set_generation_recovery_checkpoint(
                stage="pre_submit",
                task_id=client_request_id,
                task_identity="client_request",
                status="submitting",
                params=params,
            )
            # This is the billing boundary. A hard restart is recoverable only
            # when the idempotent client identity is on disk before the POST.
            try:
                await self._force_save_generation_recovery_checkpoint(
                    required=True,
                    reason="pre_submit",
                )
            except Exception:
                # No POST was reached. Remove the in-memory provisional ID so
                # the current session neither claims a remote render exists nor
                # blocks a corrected retry after the local journal write is
                # fixed. Atomic replacement failed before persisting this
                # mutation; the user's workflow is never written by HMB.
                self.parameter_output_values["generation_id"] = ""
                self.parameter_output_values["provider_response"] = None
                self._release_unsubmitted_draft_reservation()
                await self._run_blocking_generation_stage(self._reject_unsubmitted_reference_lease)
                self._clear_generation_recovery_checkpoint()
                self._set_generation_status(
                    "failed",
                    generation_id="",
                    preview_action="none",
                )
                raise
            try:
                self._assert_agent_result_available(str(params.get("prompt") or ""), allow_resume=False)
            except _AgentResultUnavailable:
                await self._discard_unsent_generation_checkpoint(reason="agent_result_changed_before_submission")
                raise
            try:
                authorized = self._submission_start_is_authorized(require_registered=True)
            except _ProjectSelectionChanged:
                await self._discard_unsent_generation_checkpoint(reason="project_selection_changed_before_submission")
                raise
            if not authorized:
                await self._discard_unsent_generation_checkpoint(
                    reason="cancelled_after_pre_submit_save",
                )
                raise asyncio.CancelledError(
                    "Seedance submission was cancelled before the create request started."
                )
            try:
                import _hmb_queue_admission as queue
                response, submission_cancelled = await self._await_submission_result(
                    bridge.generate_seedance,
                    payload,
                    timeout=min(float(timeout), 1200.0),
                    **({"draft_final_identity": draft_final_identity} if draft_final_identity else {}),
                    **({"expected_stock_draft_source": expected_stock_draft_source}
                       if expected_stock_draft_source is not None else {}),
                    **({"stock_scope": stock_scope} if stock_scope is not None else {}),
                    **({"queue_only_headers": params["_hmb_queue_only_headers"]} if params.get("_hmb_queue_only_headers") else {}),
                )
                try:
                    if not isinstance(response, dict):
                        raise _BrokerProtocolError("FN AI Broker returned an invalid task response.")
                    task = self._normalize_broker_task(
                        response, server_url=broker_origin,
                    )
                except _BrokerError as exc:
                    # Keep the pre-submit client key and reference uploads if
                    # the accepted response lacks a usable task identity/status.
                    # This is not a rejection and must use the existing unknown
                    # submission checkpoint/Refresh path, never a second POST.
                    raise _BrokerProtocolError(
                        "FN AI Broker returned an incomplete task response. "
                        "Submission could not be confirmed; use Refresh / Retrieve Result.",
                        submission_outcome_unknown=True,
                    ) from exc
            except queue.QueueAdmissionError:
                # This local exception can only originate before the HTTP
                # create boundary. It is never inferred from response JSON.
                await self._discard_unsent_generation_checkpoint(reason="queue_admission_changed_before_submission")
                raise
            except _ProjectSelectionChanged:
                await self._discard_unsent_generation_checkpoint(reason="project_selection_changed_at_submission_gate")
                raise
            except _AgentResultUnavailable:
                await self._discard_unsent_generation_checkpoint(
                    reason="agent_result_changed_at_submission_gate",
                )
                raise
            except _DraftFinalPreflightError:
                await self._discard_unsent_generation_checkpoint(reason="draft_final_capability_changed_before_submission")
                raise
            except _StockDraftPreflightError:
                await self._discard_unsent_generation_checkpoint(reason="stock_generation_preflight_failed")
                raise
            except _SubmissionCancelledBeforeStart:
                await self._discard_unsent_generation_checkpoint(
                    reason="cancelled_at_submission_gate",
                )
                raise asyncio.CancelledError(
                    "Seedance submission was cancelled before the create request started."
                ) from None
            except asyncio.CancelledError:
                if not self._submission_outcome_unknown:
                    await self._discard_unsent_generation_checkpoint(
                        reason="cancelled_before_submission_start",
                    )
                raise
            except _BrokerError as exc:
                if not self._runtime_node_is_live(require_registered=True):
                    return
                recovered_task = None
                prior_task_id = _broker_prior_submission_task(exc, broker_origin)
                if prior_task_id:
                    # A competing attempt may still need the same uploaded objects.
                    exc.submission_outcome_unknown = True
                if isinstance(exc, _CloudReferenceCheckError):
                    exc.with_sources(cloud_display_sources)
                if getattr(exc, "_hmb_web_submission_not_started", False) is True:
                    # The web prepared handshake failed before the normal
                    # create transport. Its provisional key is not a task.
                    await self._discard_unsent_generation_checkpoint(
                        reason="web_prepared_not_submitted",
                    )
                    self._set_generation_status("failed", generation_id="", preview_action="none")
                elif exc.submission_outcome_unknown:
                    if not self._runtime_node_is_live(require_registered=True):
                        return
                    self._submission_outcome_unknown = True
                    self._set_generation_status(
                        "submission_unknown",
                        generation_id=client_request_id,
                        preview_action="refresh_existing",
                    )
                    self.parameter_output_values["provider_response"] = {
                        "transport": "fn_ai_broker",
                        "id": client_request_id,
                        "status": "submission_unknown",
                    }
                    self._set_generation_recovery_checkpoint(
                        stage="submission_unknown",
                        task_id=client_request_id,
                        task_identity="client_request",
                        status="submission_unknown",
                        params=params,
                    )
                    await self._force_save_generation_recovery_checkpoint(
                        required=False,
                        reason="submission_unknown",
                    )
                    preparing = _broker_submission_is_preparing(exc, broker_origin)
                    if self._runtime_node_is_live(require_registered=True) and (exc.status_code == 504 or preparing or prior_task_id):
                        recovered_task = await self._recover_gateway_timed_out_submission(
                            bridge, broker_origin, client_request_id, preparing_only=preparing,
                            expected_job_id=prior_task_id,
                        )
                elif (
                    exc.status_code is not None
                    and not exc.submission_outcome_unknown
                ):
                    # An HTTP response is a definitive create rejection, not a
                    # disconnect with an accepted task hiding behind it. The
                    # hmb-* value is only this client's idempotency key until a
                    # successful Broker response returns an authoritative job ID.
                    exc.definitive_submission_rejection = True
                    # A gateway 404/5xx is not storage-release evidence, even
                    # when the legacy UI classifies that HTTP as a rejection.
                    if exc.status_code in {400, 401, 403, 409, 413, 422, 429}:
                        await self._run_blocking_generation_stage(self._reject_unsubmitted_reference_lease)
                    self._release_unsubmitted_draft_reservation()
                    self.parameter_output_values["generation_id"] = ""
                    self.parameter_output_values["provider_response"] = None
                    self._set_generation_status(
                        "failed",
                        generation_id="",
                        preview_action="none",
                    )
                    self._clear_generation_recovery_checkpoint()
                    await self._force_save_generation_recovery_checkpoint(
                        required=False,
                        reason="definitive_submission_rejection",
                    )
                if recovered_task is None:
                    raise
                task = recovered_task
                submission_cancelled = self.is_cancellation_requested
            if not self._runtime_node_is_live(require_registered=True):
                return
            generation_id = str(task["id"])
            status = str(task["status"])
            self._submission_outcome_unknown = False
            if not self._runtime_node_is_live(require_registered=True):
                return
            self._set_broker_task_outputs(
                task,
                generation_id=generation_id,
                status=status,
            )
            self._set_generation_recovery_checkpoint(
                stage=(
                    "remote_succeeded"
                    if status == "succeeded"
                    else "terminal"
                    if status in TERMINAL_FAILURE_STATUSES
                    or task.get("terminal") is True
                    else "accepted"
                ),
                task_id=generation_id,
                task_identity="broker_task",
                status=status,
                params=params,
                terminal=bool(
                    status in TERMINAL_FAILURE_STATUSES
                    or task.get("terminal") is True
                ),
                terminal_task=task if status in TERMINAL_FAILURE_STATUSES else None,
            )
            # If this best-effort save fails, the required pre-submit save still
            # retains the same idempotent client request for safe retrieval.
            await self._force_save_generation_recovery_checkpoint(
                required=False,
                reason="broker_accepted",
            )
            logger.info(
                "%s submitted Seedance model %s through FN AI Broker as task %s",
                self.name,
                params["model_id"],
                generation_id,
            )
            if status == "succeeded":
                final_task = task
            elif status in TERMINAL_FAILURE_STATUSES:
                raise RuntimeError(
                    self._broker_terminal_failure_message(task, generation_id)
                )
            if submission_cancelled:
                if not self._runtime_node_is_live(require_registered=True):
                    return
                self._set_generation_status(
                    "cancelled_locally",
                    generation_id=generation_id,
                    preview_action="refresh_existing",
                )
                self._set_generation_recovery_checkpoint(
                    stage="cancelled_locally",
                    task_id=generation_id,
                    task_identity="broker_task",
                    status="cancelled_locally",
                    params=params,
                )
                await self._force_save_generation_recovery_checkpoint(
                    required=False,
                    reason="submission_cancelled_locally",
                )
                raise asyncio.CancelledError(
                    "Local cancellation arrived during submission. The FN AI Broker "
                    f"task ID was recovered as {generation_id}; use Refresh / Retrieve "
                    "Result for this same task."
                )

        while final_task is None:
            if not self._runtime_node_is_live(require_registered=True):
                return
            if self.is_cancellation_requested:
                if not self._runtime_node_is_live(require_registered=True):
                    return
                self._set_generation_status(
                    "cancelled_locally",
                    generation_id=generation_id,
                    preview_action="refresh_existing",
                )
                self._set_generation_recovery_checkpoint(
                    stage="cancelled_locally",
                    task_id=generation_id,
                    task_identity="broker_task",
                    status="cancelled_locally",
                    params=params,
                )
                await self._force_save_generation_recovery_checkpoint(
                    required=False,
                    reason="poll_cancelled_locally",
                )
                raise asyncio.CancelledError(
                    "Local Broker polling stopped, but the server render continues. "
                    "Use Refresh / Retrieve Result for this same task."
                )
            now = self._monotonic()
            if now >= deadline:
                if not self._runtime_node_is_live(require_registered=True):
                    return
                self._set_generation_status(
                    "timed_out",
                    generation_id=generation_id,
                    preview_action="refresh_existing",
                )
                self._set_generation_recovery_checkpoint(
                    stage="timed_out",
                    task_id=generation_id,
                    task_identity="broker_task",
                    status="timed_out",
                    params=params,
                )
                await self._force_save_generation_recovery_checkpoint(
                    required=False,
                    reason="poll_timed_out",
                )
                raise TimeoutError(
                    f"FN AI Broker task {generation_id} did not finish within "
                    f"{timeout} seconds. The server render continues; use Refresh / "
                    "Retrieve Result to check this same ID. Run also checks this task."
                )

            requested_generation_id = generation_id
            try:
                response = await asyncio.to_thread(
                    bridge.refresh_job,
                    generation_id,
                    timeout=min(300.0, max(1.0, deadline - now)),
                )
            except _BrokerError as exc:
                preparing = _broker_submission_is_preparing(exc, broker_origin, task_id=generation_id)
                if consecutive_status_retries == 2 or (exc.status_code not in {503, 504} and not preparing):
                    raise
                consecutive_status_retries += 1
                remaining = deadline - self._monotonic()
                if remaining > 0:
                    await self._sleep(min(poll_interval, remaining))
                continue
            consecutive_status_retries = 0
            if not self._runtime_node_is_live(require_registered=True):
                return
            task = self._normalize_broker_task(
                response,
                fallback_job_id=generation_id,
                server_url=broker_origin,
            )
            provisional = self._generation_recovery_state()
            resolving_client_request = bool(
                provisional.get("task_identity") == "client_request"
                and provisional.get("task_id") == generation_id
            )
            if str(task["id"]) != generation_id and not resolving_client_request:
                raise _BrokerError("FN AI Broker returned a different task ID.")
            await self._run_blocking_generation_stage(self._observe_reference_lease_response,
                response, bridge, broker_origin, requested_generation_id,
                provisional.get("reference_lease_id", ""))
            if resolving_client_request:
                # Resume Task ID can explicitly resume the saved client key.
                # Only its first successful same-key lookup may promote that
                # provisional identity to the canonical Broker job ID.
                generation_id = str(task["id"])
                self._set_generation_recovery_checkpoint(
                    stage="accepted", task_id=generation_id,
                    task_identity="broker_task", status=str(task["status"]),
                    params=params,
                )
                await self._force_save_generation_recovery_checkpoint(
                    required=False, reason="resume_client_request_resolved",
                )
            status = str(task["status"])
            if not self._runtime_node_is_live(require_registered=True):
                return
            self._set_broker_task_outputs(
                task,
                generation_id=generation_id,
                status=status,
                requested_generation_id=requested_generation_id,
            )
            logger.info(
                "%s FN AI Broker task %s status: %s",
                self.name,
                generation_id,
                status,
            )
            if status == "submission_unknown":
                self._submission_outcome_unknown = True
                self._set_generation_recovery_checkpoint(
                    stage="submission_unknown", task_id=generation_id,
                    task_identity="broker_task", status=status, params=params,
                )
                await self._force_save_generation_recovery_checkpoint(
                    required=False, reason="provider_confirmation_required",
                )
                raise RuntimeError(self._broker_unconfirmed_task_message(task, generation_id))
            if status == "succeeded":
                self._set_generation_recovery_checkpoint(
                    stage="remote_succeeded",
                    task_id=generation_id,
                    task_identity="broker_task",
                    status="succeeded",
                    params=params,
                )
                await self._force_save_generation_recovery_checkpoint(
                    required=False,
                    reason="remote_succeeded",
                )
                final_task = task
                break
            if status in TERMINAL_FAILURE_STATUSES:
                self._set_generation_recovery_checkpoint(
                    stage="terminal",
                    task_id=generation_id,
                    task_identity="broker_task",
                    status=status,
                    params=params,
                    terminal=True,
                    terminal_task=task,
                )
                await self._force_save_generation_recovery_checkpoint(
                    required=False,
                    reason="broker_terminal",
                )
                raise RuntimeError(
                    self._broker_terminal_failure_message(task, generation_id)
                )
            remaining = deadline - self._monotonic()
            if remaining > 0:
                await self._sleep(min(poll_interval, remaining))
                if not self._runtime_node_is_live(require_registered=True):
                    return

        if not self._runtime_node_is_live(require_registered=True):
            return
        await self._save_completed_task(
            final_task,
            generation_id,
            destination,
            decode_verifier,
            model_id=str(params["model_id"]),
            output_format=str(
                params.get("output_format") or DEFAULT_OUTPUT_FORMAT
            ),
            return_last_frame=bool(params.get("return_last_frame")),
        )


    def _new_generation_client_request_id(self) -> str:
        """Ordinary Run always creates a new intent; web requests override privately."""
        return "hmb-" + uuid4().hex

    def _hmb_web_rerender_capture_inputs(self) -> dict[str, Any]:
        """Read a local execution snapshot without editing any retained node.

        This private value stays inside the engine. It is not a browser request
        body and contains native source references which the public readiness
        projection intentionally excludes. Authored Prompt text is never read.
        """
        if not self._runtime_node_is_live(require_registered=True):
            raise RuntimeError("The connected Generator is no longer available.")
        shot_code = self._require_production_shot_code()
        from _hmb_connection_management import target_has_suspended_role
        if target_has_suspended_role(self):
            raise RuntimeError("[HMB_CONNECTION_DETACHED] Restore the Generator connections before requesting a web rerender.")
        agent = self._manual_agent_prompt_source()
        if agent is None or not callable(getattr(agent, "_hmb_run_web_rerender", None)):
            raise RuntimeError("Connect an HMB Agent before requesting a web rerender.")
        if target_has_suspended_role(agent):
            raise RuntimeError("[HMB_CONNECTION_DETACHED] Restore the Agent connections before requesting a web rerender.")
        view = _HMBWebRerenderExecution.read_view(self)
        params = view._get_parameters()
        params["resume_generation_id"] = ""
        params = view._resolve_exact_shot_generation_inputs(params)
        params.pop("prompt", None)
        params["_hmb_production_shot_code"] = shot_code
        params["_hmb_generation_origin"] = deepcopy(self._capture_generated_video_origin())
        origin = params["_hmb_generation_origin"]
        params["_hmb_shot_hierarchy"] = _shot_routing.capture_shot_hierarchy(
            self, origin.get("channel_uuid", ""), origin.get("shot_uuid", "")
        )
        params["_hmb_broker_server_url"] = self._selected_broker_server_url()
        # Validation needs text, but neither original Prompt text nor this
        # non-submitted sentinel is put into the returned execution snapshot.
        view._validate_parameters(dict(params, prompt="Web rerender readiness"))
        try:
            flow_name = str(GriptapeNodes.NodeManager().get_node_parent_flow_by_name(self.name))
        except Exception as exc:
            raise RuntimeError("The Generator workflow binding is unavailable.") from exc
        target = {
            "flow_name": flow_name,
            "node_name": str(self.name),
            "runtime_instance_id": str(self._hmb_generated_source_instance_id),
            "session_epoch": _WEB_RERENDER_SESSION_EPOCH,
            "agent_name": str(agent.name),
            "agent_instance_id": str(id(agent)),
            "project_id": params["project_id"],
            "shot_selection": {key: _web_rerender_plain(self.get_parameter_value(key)) for key in (
                SHOT_SELECTOR_PARAMETER, SHOT_CHANNEL_UUID_PARAMETER, SHOT_UUID_PARAMETER,
                SHOT_NUMBER_PARAMETER, SHOT_NAME_PARAMETER)},
        }
        source_bindings = []
        for port, source_port in (
            (SHOT_ASSET_INPUT_PARAMETER, "SHOT_ASSET_OUT"),
            (SHOT_PICKER_INPUT_PARAMETER, "SHOT_PICKER_OUT"),
            (SHOT_FINISH_LOOK_INPUT_PARAMETER, "SHOT_FINISH_LOOK_OUT"),
        ):
            source = self._exact_incoming_source(port, source_port, required=False)
            if source is not None:
                source_bindings.append({"port": port, "source": str(source.name), "instance": str(id(source))})
        references = _web_rerender_reference_identity(params)
        digest = _web_rerender_digest({"target": target, "params": params,
                                      "source_bindings": source_bindings, "references": references,
                                      "source_snapshots": view._web_source_snapshots})
        images = list(params.get("reference_images") or [])
        if params.get("first_frame") is not None:
            images.insert(0, params["first_frame"])
        if params.get("last_frame") is not None:
            images.append(params["last_frame"])
        media = {"schema": "hmb-agent-reference-media", "version": 1,
                 "images": [{"token": f"@image{index + 1}", "source": str(self._coerce_reference_value(value)),
                             "source_type": "generator_reference"} for index, value in enumerate(images)],
                 "videos": [{"token": f"@video{index + 1}", "source": str(self._coerce_reference_value(value)),
                             "source_type": "generator_reference"}
                            for index, value in enumerate(params.get("video_references") or [])]}
        origin = params.get("_hmb_generation_origin") or {}
        image_by_token = {row["token"]: row for row in media["images"]}
        for source in params.get("_hmb_shot_image_sources", ()):
            record = image_by_token.get(source["provider_reference"])
            if record is None or "identity" in record:
                continue
            record["identity"] = {"source_uid": source["source_uid"]}
            info = source["metadata"]
            for key in ("asset_id", "image_name", "width", "height", "source_type",
                        "image_main_type", "image_sub_type", "custom_source_type", "scope_candidate",
                        "frame_metadata", "frame_domain", "reference_scope", "frame_ranges", "control_role"):
                if key in info:
                    record[key] = deepcopy(info[key])
        raw = view._web_source_snapshots.get("video_picker", {})
        shot = next((row for row in raw.get("shots", []) if row.get("shot_uuid") == origin.get("shot_uuid")), {})
        metadata = {row.get("source_uid"): row.get("metadata", {}) for row in raw.get("ordered_videos", [])}
        for record, uid in zip(media["videos"], shot.get("selected_source_uids", [])):
            info = deepcopy(metadata.get(uid) or {})
            record["identity"] = {"source_uid": uid}
            for key in ("frame_metadata", "frame_domain", "source_type", "image_main_type", "image_sub_type",
                        "video_main_type", "video_sub_type", "reference_scope", "frame_ranges", "control_role"):
                if key in info:
                    record[key] = info[key]
            role = str(info.get("generation_role") or info.get("video_role") or "").lower()
            if "video_sub_type" not in record:
                subtype = {"original": "Original Preview", "mask": "Mask", "depth": "Depth",
                           "motion_guide": "Motion Guide"}.get(role)
                if subtype:
                    record["video_sub_type"] = subtype
        return {"schema": "hmb-web-rerender-generator-snapshot", "version": 1,
                "project": {key: params[key] for key in ("project_id", "project_name")},
                "target": target, "params": deepcopy(params), "media_snapshot": deepcopy(media),
                "generation_settings": {key: deepcopy(params[key]) for key in _review.SETTINGS if key in params},
                "agent_name": str(agent.name), "source_bindings": source_bindings,
                "references": references, "binding_fingerprint": digest}

    def _hmb_web_rerender_readiness(self) -> dict[str, Any]:
        """Bounded local readiness; the worker adds auth, policy and lease checks."""
        reason = ""
        try:
            with self._generation_refresh_lock:
                if self._generation_run_active.is_set() or self._generation_refresh_running or self._hmb_draft_finalize_pending:
                    raise RuntimeError("The connected Generator is busy.")
            if self._hmb_web_rerender_recovery_blocked():
                raise RuntimeError("An earlier Generator submission still requires confirmation.")
            snapshot = self._hmb_web_rerender_capture_inputs()
        except Exception as exc:
            reason = str(exc)[:240]
            snapshot = {}
        return {"ready": not reason, "reason": reason, "target": snapshot.get("target", {}),
                "binding_fingerprint": snapshot.get("binding_fingerprint", "")}

    def _hmb_web_rerender_recovery_blocked(self) -> bool:
        """Read readiness without journal adoption or legacy artifact filesystem IO."""
        checkpoint = _seedance_recovery_value(self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER))
        task_id = str(checkpoint.get("task_id") or self.parameter_output_values.get("generation_id") or "")
        if not task_id:
            return False
        status = str(checkpoint.get("status") or self.parameter_output_values.get("generation_status") or "")
        response = self.parameter_output_values.get("provider_response")
        if status == "submission_unknown" or (isinstance(response, dict) and response.get("id") == task_id
                and response.get("resubmit_allowed") is False):
            return True
        if checkpoint.get("stage") == "local_succeeded" or checkpoint.get("terminal") or status in TERMINAL_FAILURE_STATUSES:
            return False
        # Legacy completed outputs can be ready without touching their paths.
        # The new operation has separate media preflight and its own output path.
        return not (not checkpoint.get("stage") and status in BROKER_SUCCESS_STATUSES
                    and self._generation_artifact_is_present(self.parameter_output_values.get("VIDEO_OUT")
                        or self.parameter_output_values.get("video_url")))

    @asynccontextmanager
    async def _hmb_web_rerender_claim(self, snapshot: dict[str, Any]):
        """Serialize web Agent + render with native Run and native Refresh."""
        from _hmb_connection_management import execution_reservation
        claim = None
        try:
            # Connection changes and activation share one short reservation.
            # Never retain it while awaiting the Agent, uploads, or rendering.
            with execution_reservation():
                with self._generation_refresh_lock:
                    if self._generation_run_active.is_set() or self._generation_refresh_running or self._hmb_draft_finalize_pending:
                        raise RuntimeError("The connected Generator is busy.")
                    if self._hmb_web_rerender_recovery_blocked():
                        raise RuntimeError("An earlier Generator submission still requires confirmation.")
                    claim = _HMBWebRerenderClaim(self, deepcopy(snapshot))
                    self._hmb_web_rerender_active_claim = claim
                    self._generation_run_active.set()
                    self._hmb_active_draft_action = DRAFT_ACTION_OFF
                self._hmb_web_rerender_validate_claim(claim)
            yield claim
        finally:
            if claim is not None:
                with execution_reservation():
                    with self._generation_refresh_lock:
                        if getattr(self, "_hmb_web_rerender_active_claim", None) is claim:
                            self._hmb_web_rerender_active_claim = None
                            self._generation_run_active.clear()
                        claim.active = False

    def _hmb_web_rerender_validate_claim(self, claim: Any) -> None:
        if (not isinstance(claim, _HMBWebRerenderClaim) or claim.owner is not self
                or not claim.active or getattr(self, "_hmb_web_rerender_active_claim", None) is not claim):
            raise RuntimeError("The web rerender reservation is no longer valid.")
        current = self._hmb_web_rerender_capture_inputs()
        if (current["target"] != claim.snapshot.get("target")
                or current["binding_fingerprint"] != claim.snapshot.get("binding_fingerprint")
                or _web_rerender_digest(current) != _web_rerender_digest(claim.snapshot)):
            raise RuntimeError("The Generator inputs or connection changed; request a new web rerender.")

    async def _hmb_web_rerender_prepare_media(self, claim: Any) -> dict[str, Any]:
        """Check selected local bytes off the engine loop, before invoking Agent."""
        self._hmb_web_rerender_validate_claim(claim)
        identity = await asyncio.to_thread(_web_rerender_reference_identity, claim.snapshot["params"], True)
        self._hmb_web_rerender_validate_claim(claim)
        if claim.media_identity is not None and identity != claim.media_identity:
            raise RuntimeError("A web rerender reference changed after the request was prepared.")
        claim.media_identity = identity
        prepared = deepcopy(claim.snapshot["params"])
        if claim.parent_settings is None:
            raise ValueError("web_rerender_parent_settings_contract_required")
        prepared = _web_rerender_apply_parent_settings(prepared, claim.parent_settings)
        replacements = {}
        for row in identity:
            if "resolved_path" not in row:
                continue
            field, index = row["field"], row["index"]
            current = prepared.get(field)
            authored = current[index] if isinstance(current, (list, tuple)) else current
            replacements[str(self._coerce_reference_value(authored))] = row["resolved_path"]
            if isinstance(current, (list, tuple)):
                current = list(current)
                current[index] = row["resolved_path"]
                prepared[field] = current
            else:
                prepared[field] = row["resolved_path"]
        # Legacy slots are redundant once the canonical ordered references
        # have been captured; do not re-resolve a different project later.
        prepared["video_reference_slots"] = []
        claim.prepared_params = prepared
        media = deepcopy(claim.snapshot["media_snapshot"])
        for row in media["images"] + media["videos"]:
            row["source"] = replacements.get(row["source"], row["source"])
        return media

    def _hmb_web_rerender_bind_parent_settings(self, claim: Any, frozen: dict[str, Any]) -> None:
        """Bind verified sparse wire controls before invoking either paid stage."""
        self._hmb_web_rerender_validate_claim(claim)
        if claim.parent_wire_settings is not None and _web_rerender_digest(claim.parent_wire_settings) != _web_rerender_digest(frozen):
            raise ValueError("web_rerender_parent_settings_changed")
        settings, context = _web_rerender_parent_execution_settings(frozen)
        candidate = _web_rerender_apply_parent_settings(claim.snapshot["params"], settings)
        validated = dict(deepcopy(candidate), prompt="Web rerender validation")
        _HMBWebRerenderExecution.read_view(self)._validate_parameters(validated)
        if {key: validated[key] for key in _WEB_RERENDER_PARENT_SETTINGS} != settings:
            raise ValueError("web_rerender_parent_settings_would_change")
        claim.parent_wire_settings = deepcopy(frozen)
        claim.parent_settings = settings
        claim.parent_generation_context = context

    async def _hmb_web_rerender_execute(
        self, claim: Any, agent_result: dict[str, Any], *, client_request_id: str,
        output_directory: str | Path, checkpoint_sink: Any, submission_bridge: Any,
        parent_task_id: str = "", command_id: str = "",
    ) -> dict[str, Any]:
        """Run a worker-authorized intent in an isolated, non-registered facade.

        The worker owns durable command deduplication and Broker authorization.
        A raw browser parameter cannot invoke this API or supply a valid claim.
        """
        self._hmb_web_rerender_validate_claim(claim)
        if claim.executed:
            raise RuntimeError("This web rerender reservation has already been executed.")
        if not callable(checkpoint_sink) or submission_bridge is None:
            raise ValueError("A durable checkpoint sink and command-bound Broker bridge are required.")
        if claim.media_identity is None:
            raise RuntimeError("Prepare the web rerender references before running the Agent.")
        await self._hmb_web_rerender_prepare_media(claim)
        client_request_id = self._validate_task_id(client_request_id)
        if not isinstance(agent_result, dict):
            raise ValueError("A completed Agent result is required.")
        text = agent_result.get("text")
        if (not isinstance(text, str) or not text.strip() or not agent_result.get("run_id")
                or hashlib.sha256(text.encode("utf-8")).hexdigest() != agent_result.get("output_sha256")):
            raise ValueError("The Agent result does not match its completed output.")
        claim.executed = True
        run = _HMBWebRerenderExecution.for_request(
            self, claim, agent_result, client_request_id, Path(output_directory),
            checkpoint_sink, submission_bridge, parent_task_id, command_id,
        )
        try:
            await run._process_generation()
        except BaseException:
            # The sink already holds pre-submit identity before any POST. Save
            # the last observable state too, without replacing the source node.
            with suppress(Exception):
                await run._force_save_generation_recovery_checkpoint(required=False, reason="web_interrupted")
            raise
        return {"task_id": str(run.parameter_output_values.get("generation_id") or ""),
                "project_id": claim.snapshot["project"]["project_id"],
                "project_name": claim.snapshot["project"]["project_name"],
                "client_request_id": client_request_id, "parent_task_id": parent_task_id,
                "command_id": command_id, "case_id": run._hmb_review_case_id,
                "status": str(run.parameter_output_values.get("generation_status") or ""),
                "checkpoint": deepcopy(run._generation_recovery_state()),
                "video": _web_rerender_plain(run.parameter_output_values.get("VIDEO_OUT")
                    or run.parameter_output_values.get("video_url")),
                "agent_run_id": agent_result["run_id"]}

    async def _notify_missing_only_shot_code(self) -> None:
        from griptape_nodes.retained_mode.events.parameter_events import AlterElementEvent

        parameter = self.get_parameter_by_name(SEEDANCE_SHOT_WIDGET_PARAMETER)
        value = self.get_parameter_value(SEEDANCE_SHOT_WIDGET_PARAMETER)
        if parameter is None or not isinstance(value, dict):
            return
        # This is a runtime-only update. Keep the value and the failure token out of the saved workflow.
        details = parameter.to_event(self)
        details["value"] = {**value, "production_shot_code_run_error": uuid4().hex}
        details["modification_type"] = "set"
        await self.engine.event_manager.aput_event(self.execution_event(AlterElementEvent(element_details=details)))

    async def aprocess(self) -> None:
        if not self._runtime_node_is_live(require_registered=True):
            return
        with self._generation_refresh_lock:
            if (
                self._generation_refresh_running
                or self._generation_run_active.is_set()
                or (self._hmb_draft_finalize_pending and asyncio.current_task() is not self._hmb_draft_finalize_task)
            ):
                return
            self._generation_run_active.set()
            self._hmb_active_draft_action = DRAFT_ACTION_OFF
        public_run = False
        try:
            public_run = not _my_box_node.is_selected(self)
            if public_run:
                checkpoint = self._generation_recovery_state()
                self._hmb_running_edit_shot = _pending_render_shot(checkpoint)
                self._hmb_requested_edit_shot = self._shot_identity()
                self._sync_render_edit_lock(checkpoint)
            await self._aprocess_impl()
        finally:
            # Keep the node's admission gate until this run has released or
            # transferred edit ownership to its persisted Broker checkpoint.
            try:
                if public_run:
                    self._hmb_before_resolve_images = None
                    self._hmb_requested_edit_shot = None
                    self._hmb_running_edit_shot = None
                    self._sync_render_edit_lock(self._generation_recovery_state())
            finally:
                with self._generation_refresh_lock:
                    self._generation_run_active.clear()
                    self._hmb_active_draft_action = DRAFT_ACTION_OFF
            with suppress(Exception):
                self._update_parameter_visibility()
                self._sync_seedance_shot_widget(emit_change=True)

    async def _aprocess_impl(self) -> None:
        if not self._runtime_node_is_live(require_registered=True):
            return
        if self._managed_seedance_pending() and not self._generation_recovery_blocks_new_submission():
            await self._refresh_async(from_active_run=True)
            return
        if self._uses_managed_seedance() and not self._generation_recovery_blocks_new_submission():
            if _my_box_node.is_selected(self):
                self._set_status_results(was_successful=False,
                    result_details="BytePlus Use Token uses your Griptape account. Select Only without My Box, or a Shot.")
                return
            if self.get_parameter_value("resume_generation_id"):
                await self._refresh_async(from_active_run=True)
                return
        if _my_box_node.is_selected(self):
            # Never enter production preflight, managed Agent, public recovery
            # ledger or review publishing for a private Only invocation.
            self._clear_execution_status()
            self._hmb_expected_agent_result = None
            self._hmb_agent_submission_prompt = None
            self._hmb_managed_agent_request = None
            self._hmb_project_selection_guard = None
            await self._hmb_my_box_controller().run(final=self._draft_final_requested())
            return
        self._hmb_expected_agent_result = None
        self._hmb_agent_submission_prompt = None
        self._hmb_managed_agent_request = None
        render_route = self.get_parameter_value("local_video_upload_service")
        try:
            recovery = self._generation_recovery_state()
            if self._retry_uses_existing_generation(recovery) and (
                not self._uses_managed_seedance() or self._generation_recovery_blocks_new_submission()
            ):
                resume_id = str(self.get_parameter_value("resume_generation_id") or "").strip()
                if resume_id == recovery["task_id"] and recovery["status"] not in TERMINAL_FAILURE_STATUSES:
                    # Explicit Resume validates the frozen output destination
                    # before contacting the Broker, including Draft retrievals.
                    await self._process_generation()
                else:
                    await self._refresh_async(from_active_run=True)
                return
            if (not str(self.get_parameter_value("resume_generation_id") or "").strip()
                    and self._hmb_seedance_production_code_mode() in {"only", "shot"}):
                try:
                    self._require_production_shot_code(from_play=True)
                except ValueError as exc:
                    details = str(exc)
                    self._set_status_results(was_successful=False, result_details=details)
                    if details == PRODUCTION_ONLY_PLAY_SHOT_CODE_REQUIRED:
                        await self._notify_missing_only_shot_code()
                    return
            self._clear_execution_status()
            self._hmb_local_preflight_failure = ""
            if recovery["status"] in TERMINAL_FAILURE_STATUSES and not self.get_parameter_value("resume_generation_id"):
                # A new Run owns its own diagnostics even if it fails before submit.
                # Refresh and unresolved submissions returned above with the original ID.
                self._clear_generation_recovery_checkpoint()
                self._set_safe_defaults()
                self._publish_generation_preview("preparing", generation_id="", action="none")
            if not self.get_parameter_value("resume_generation_id") and (not self._draft_final_requested() or self._manual_reference_unverified()):
                await self._await_manual_reference_content()
            try:
                await self._await_local_render_preflight()
                self._assert_sdk_shot_image_order()
                # A picker edit accepted before Run can finish asynchronously.
                # Lock the requested Shot after its sources settle and before inference.
                requested = getattr(self, "_hmb_requested_edit_shot", None)
                if requested and not self._hmb_running_edit_shot:
                    current = self._shot_identity()
                    if any(current[key] != requested[key] for key in ("channel_uuid", "shot_uuid")):
                        raise ValueError("The selected Shot changed during render preparation.")
                    self._hmb_running_edit_shot = requested
                    self._sync_render_edit_lock(self._generation_recovery_state())
                    if not self._draft_final_requested() and not self.get_parameter_value("resume_generation_id"):
                        _shot_routing.reset_render_source_markers(self, requested["channel_uuid"], requested["shot_uuid"])
            except Exception as exc:
                self._hmb_local_preflight_failure = self._safe_exception_message(exc)
                self._publish_agent_result_skipped(
                    "Render preflight failed before Agent execution or submission: "
                    + self._hmb_local_preflight_failure
                    + " Independent Shots continue."
                )
                return
            self._hmb_local_preflight_failure = ""
            await self._prepare_managed_agent_shot()
            self._assert_agent_result_available()
            if self._hmb_managed_agent_request is None:
                self._hmb_confirm_single_shot_render_sources()
            if render_route != self.get_parameter_value("local_video_upload_service"):
                raise ValueError("The render route changed during preparation. Run again with the intended route.")
            await self._process_generation()
        except _AgentResultUnavailable as exc:
            self._publish_agent_result_skipped(str(exc))
        except asyncio.CancelledError:
            if not self._runtime_node_is_live(require_registered=True):
                return
            generation_id = str(
                self.parameter_output_values.get("generation_id") or ""
            ).strip()
            current_status = str(
                self.parameter_output_values.get("generation_status") or ""
            ).strip().lower()
            if generation_id and current_status != "submission_unknown":
                self._set_generation_status(
                    "cancelled_locally",
                    generation_id=generation_id,
                    preview_action="refresh_existing",
                )
            elif not generation_id:
                self._publish_generation_preview("failed", generation_id="")
            resume_guidance = (
                f" Use Refresh / Retrieve Result for the same task {generation_id}; "
                "it never starts a replacement render."
                if generation_id
                else ""
            )
            self._set_status_results(
                was_successful=False,
                result_details=(
                    (
                        "CANCELLED: Local Seedance polling stopped. The FN AI Broker "
                        "task continues remotely and may still incur charges."
                        if generation_id
                        else "CANCELLED: Generation stopped before a task ID was received."
                    )
                    + resume_guidance
                ),
            )
            raise
        except Exception as exc:
            if not self._runtime_node_is_live(require_registered=True):
                return
            safe_message = self._safe_exception_message(exc)
            generation_id = str(
                self.parameter_output_values.get("generation_id") or ""
            ).strip()
            generation_status = str(
                self.parameter_output_values.get("generation_status") or ""
            ).strip()
            provider_response = self.parameter_output_values.get("provider_response")
            terminal = generation_status in TERMINAL_FAILURE_STATUSES or (
                isinstance(provider_response, dict)
                and bool(generation_id)
                and str(provider_response.get("id") or "").strip() == generation_id
                and provider_response.get("terminal") is True
            )
            submission_unknown = (
                isinstance(exc, _BrokerError) and exc.submission_outcome_unknown
            )
            definitive_submission_rejection = bool(
                isinstance(exc, _BrokerError)
                and exc.definitive_submission_rejection
            )
            if definitive_submission_rejection:
                safe_message += (
                    "\nThe Broker definitively rejected this create request; "
                    "no new render was started."
                )
            if generation_id:
                if submission_unknown:
                    safe_message += (
                        f"\nClient request ID: {generation_id}. Broker acceptance "
                        "could not be confirmed, so a remote task may still exist."
                    )
                elif terminal:
                    safe_message += (
                        f"\nExisting task ID: {generation_id}. This Broker job is "
                        "terminal. Run with unchanged inputs checks this same task. "
                        "Refresh / Retrieve Result only retrieves the same "
                        "final state; it does not resume, restart, or duplicate "
                        "a render. No automatic render was submitted."
                    )
                else:
                    safe_message += (
                        f"\nExisting task ID: {generation_id}. The server render can "
                        "continue after a disconnect. Use Refresh / Retrieve Result to "
                        "check this same task. Run also checks this existing task."
                    )
            if submission_unknown:
                if not self._runtime_node_is_live(require_registered=True):
                    return
                self._set_generation_status(
                    "submission_unknown",
                    generation_id=generation_id,
                    preview_action="refresh_existing",
                )
                safe_message += (
                    "\nRefresh / Retrieve Result checks the same client request ID "
                    "only. It never repeats the create-task request or creates a new "
                    "idempotency key."
                    "\nRun checks this same request. No automatic resubmission was performed."
                    "\nTemporary local video uploads are being retained for up to "
                    "30 minutes so an accepted remote task can still fetch them."
                )
            elif (
                not self.parameter_output_values.get("generation_status")
                or generation_status in LOCAL_PRE_SUBMISSION_STATUSES
            ):
                if not self._runtime_node_is_live(require_registered=True):
                    return
                self._set_generation_status(
                    "failed",
                    generation_id=generation_id,
                )
            else:
                self._publish_generation_preview(
                    "failed",
                    generation_id=generation_id,
                    action=(
                        "refresh_existing"
                        if generation_id and not terminal
                        else "none"
                    ),
                )
            if not self._runtime_node_is_live(require_registered=True):
                return
            details = f"FAILURE: {safe_message}"
            if isinstance(exc, SeedanceImageLimitError) and not generation_id:
                details = safe_message.removeprefix(f"[{exc.code}] ")
            self._set_status_results(was_successful=False, result_details=details)
            # A handled per-shot failure is a Failed result, not a global DAG
            # exception. Other shots (including their active polling) continue.
            logger.error("%s failed; independent shots continue: %s", self.name, safe_message)

        finally:
            # The frozen request belongs to this explicit Generator run only.
            # Never leave another Shot's result in the author's prompt control.
            managed = getattr(self, "_hmb_managed_agent_request", None)
            if isinstance(managed, dict):
                release = getattr(managed["source"], "_hmb_release_agent_shot_result", None)
                if callable(release):
                    with suppress(Exception):
                        release(channel_uuid=managed["channel_uuid"], shot_uuid=managed["shot_uuid"],
                                run_id=managed.get("record", {}).get("result", {}).get("run_id", ""),
                                generator=self)
            self._hmb_managed_agent_request = None

    def _managed_agent_input_fingerprint(self, params: Mapping[str, Any]) -> str:
        """Compare billable inputs around inference, excluding editor-only data."""
        keys = ("model_id", TASK_PARAMETER, "input_mode", "resolution", "ratio", "duration",
                "generate_audio", "watermark", "output_format", "return_last_frame",
                "draft_action", "draft_job_id", "resume_generation_id", "first_frame", "last_frame",
                "reference_images", "video_references", "video_reference_slots", "reference_audio",
                "_hmb_finish_look_out", "_hmb_draft_source_bindings", "_hmb_sound_snapshot", "_hmb_sound_tracks",
                "_hmb_sound_provenance", "_hmb_sound_reference_bindings",
                "_hmb_analysis_media_bindings", "_hmb_analysis_video_references", "_hmb_shot_image_sources")
        return self._canonical_sha256({key: params.get(key) for key in keys})

    @staticmethod
    def _assert_prompt_shot_image_parity(document: Any, params: Mapping[str, Any]) -> None:
        """Cross-check a new Prompt manifest against the Generator's selected images."""
        if not isinstance(document, dict) or "required_registered_images" not in document:
            return  # Older Prompt documents have no independent registration manifest.
        from _hmb_analysis_delivery import reference_identity

        def key(path):
            return reference_identity(path) if isinstance(path, str) and path else None

        sources = params.get("_hmb_shot_image_sources", ())
        prompt_images = document.get("image_media")
        required = document["required_registered_images"]
        expected = [
            (row["source_uid"], row["shot_reference"], key(row["source"]))
            for row in sources
            if row["metadata"].get("verified_asset") is True
            and str(row["metadata"].get("source_kind") or "").casefold() == "project"
            and not row["analysis_excluded"]
        ]
        if (not isinstance(prompt_images, list)
                or [key(path) for path in prompt_images] != [key(row["source"]) for row in sources]
                or not isinstance(required, list)
                or any(not isinstance(row, dict) for row in required)
                or [(row.get("source_uid"), row.get("token"), key(row.get("source"))) for row in required] != expected):
            raise _AgentResultUnavailable(
                "The Prompt and Generator received different images for this Shot. "
                "Verify the ImageAsset binding and retry. No render was submitted."
            )

    @staticmethod
    def _assert_managed_prompt_current(source, record, *, channel_uuid, shot_uuid):
        expected = record.get("upstream_intent_sha256")
        if not expected:
            return
        scope = dict(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        owner = source._hmb_manager_prompt_owner(**scope)
        if source._hmb_managed_prompt_input_digest(owner, **scope) != expected:
            raise _AgentResultUnavailable("The selected Shot Prompt or Analysis changed. Run this Shot again; no render was submitted.")

    def _hmb_confirm_single_shot_render_sources(self) -> None:
        identity = getattr(self, "_hmb_running_edit_shot", None)
        if not identity or self._draft_final_requested() or self.get_parameter_value("resume_generation_id"):
            return
        scope = {key: identity[key] for key in ("channel_uuid", "shot_uuid")}
        # Display verification is advisory. The legacy execution keeps
        # its independent source and Agent validation before submission.
        with suppress(AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError):
            source = self._manual_agent_prompt_source()
            find_prompt = getattr(source, "_hmb_reference_analysis_owner", None)
            if callable(find_prompt):
                prompt = find_prompt(**scope)
                confirm = getattr(prompt, "_hmb_confirm_render_source_reads", None)
                if callable(confirm) and self._manual_agent_prompt_source() is source:
                    confirm(generator=self, **scope)

    async def _prepare_managed_agent_shot(self) -> None:
        """Pull one exact Shot from a manager without executing sibling Agents.

        A shared SDK dependency runs once per node, so a manager dependency
        prepares its catalog only. Each Generator owns its own immutable model
        result and cancellation scope. Legacy single-shot and Only paths keep
        their normal upstream execution contract.
        """
        if str(self.get_parameter_value("resume_generation_id") or "").strip() or self._draft_final_requested():
            return
        mode_getter = getattr(self, "_hmb_seedance_execution_mode", None)
        if callable(mode_getter) and mode_getter() == "only":
            self._assert_only_mode_inputs()
            return
        source = self._manual_agent_prompt_source()
        enabled = getattr(source, "_hmb_shot_manager_enabled", None)
        if not callable(enabled) or not enabled():
            return
        self._reconcile_shared_shot_routing(strict=True)
        subscription = self._hmb_shot_channel_subscription()
        if not subscription.get("enabled"):
            raise _AgentResultUnavailable("Select a Shot before using an Agent manager. No render was submitted.")
        channel, shot = subscription["channel_uuid"], subscription["shot_uuid"]
        owner_api = getattr(source, "_hmb_manager_prompt_owner", None)
        run_api = getattr(source, "_hmb_run_agent_shot", None)
        if not callable(owner_api) or not callable(run_api):
            raise _AgentResultUnavailable("The connected Agent manager needs a compatible Prompt manager.")
        prompt_owner = owner_api(channel_uuid=channel, shot_uuid=shot)
        # First-use project/preview sources can still be decoding. Await the
        # exact source document before the Generator's own immutable-input
        # validation; this performs no Agent inference or video submission.
        prepare_api = getattr(source, "_hmb_prepare_shot_document", None)
        prompt_document = None
        if callable(prepare_api):
            prompt_document = await prepare_api(channel_uuid=channel, shot_uuid=shot, prompt_owner=prompt_owner,
                lifecycle_generation=int(getattr(source, "_hmb_lifecycle_generation", 0) or 0), generator=self)
        # Validate project and direct source identity before any model call.
        # This validation copy is never persisted or submitted as a prompt.
        validation = await self._await_render_source_read(
            lambda: self._resolve_exact_shot_generation_inputs(self._get_parameters())
        )
        HMBSeedanceGeneration._assert_prompt_shot_image_parity(prompt_document, validation)
        selection = validation.get("_hmb_imageasset_project_selection")
        if not isinstance(selection, dict):
            raise _AgentResultUnavailable("The selected Shot project is unavailable. No render was submitted.")
        prepared_inputs = self._managed_agent_input_fingerprint(validation)
        origin = self._capture_generated_video_origin()
        self._assert_sdk_shot_image_order()
        confirm = getattr(prompt_owner, "_hmb_confirm_render_source_reads", None)
        if prompt_document is not None and callable(confirm):
            with suppress(AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError):
                if self._manual_agent_prompt_source() is source:
                    confirm(generator=self, channel_uuid=channel, shot_uuid=shot, document=prompt_document)
        record = await run_api(channel_uuid=channel, shot_uuid=shot,
                               prompt_owner=prompt_owner, generator=self)
        if isinstance(record, dict):
            # Retain the ticket immediately so every later validation/cancel
            # path can release it, including an input edit during inference.
            self._hmb_managed_agent_request = {
                "source": source, "channel_uuid": channel, "shot_uuid": shot,
                "record": deepcopy(record),
            }
        if not self._runtime_node_is_live(require_registered=True) or self.is_cancellation_requested:
            raise asyncio.CancelledError()
        current_inputs = await self._await_render_source_read(
            lambda: self._resolve_exact_shot_generation_inputs(self._get_parameters())
        )
        self._assert_imageasset_project_selection(selection)
        current = self._hmb_shot_channel_subscription()
        current_origin = self._capture_generated_video_origin()
        if (self._manual_agent_prompt_source() is not source
                or current.get("channel_uuid") != channel or current.get("shot_uuid") != shot
                or any(current_origin.get(key) != origin.get(key)
                       for key in ("channel_uuid", "shot_uuid", "source_node_instance_id"))):
            raise _AgentResultUnavailable("The selected Shot changed during Agent execution. No render was submitted.")
        if self._managed_agent_input_fingerprint(current_inputs) != prepared_inputs:
            raise _AgentResultUnavailable(
                "The selected Shot media or generation settings changed during Agent execution. "
                "Run this Shot again; no render was submitted."
            )
        if not isinstance(record, dict) or not isinstance(record.get("result"), dict):
            raise _AgentResultUnavailable("The Shot Agent returned no completed result. No render was submitted.")
        audio_outputs = record.get("generator_audio_outputs")
        if isinstance(audio_outputs, dict) and (self.name in audio_outputs or
                (current_inputs.get("_hmb_sound_provenance") or {}).get("kind") == "exact_prompt_document"):
            if audio_outputs.get(self.name) is not bool(current_inputs.get("generate_audio")):
                raise _AgentResultUnavailable("Agent와 Generator의 샷 오디오 설정이 달라 렌더를 접수하지 않았습니다.")
        HMBSeedanceGeneration._assert_managed_prompt_current(source, record, channel_uuid=channel, shot_uuid=shot)
        # Display name/number may legitimately change after the worker returns.
        # The frozen ticket stays byte-for-byte intact; current catalog metadata
        # supplies the submission label, while immutable UUIDs own the result.
        identity_fields = ("channel_uuid", "shot_uuid")
        result_shot = record.get("shot")
        if (not isinstance(result_shot, dict)
                or any(result_shot.get(key) != current.get(key) for key in identity_fields)):
            raise _AgentResultUnavailable("The Agent result belongs to a different Shot. No render was submitted.")
        text, result = record.get("text"), record["result"]
        if (not isinstance(text, str) or not text.strip() or result.get("status") != "succeeded"
                or not result.get("run_id")
                or hashlib.sha256(text.strip().encode("utf-8")).hexdigest() != result.get("output_sha256")):
            raise _AgentResultUnavailable("The Shot Agent has no completed final text. No render was submitted.")
        self._hmb_managed_agent_request = {
            "source": source, "channel_uuid": channel, "shot_uuid": shot,
            "record": deepcopy(record),
        }

    def _assert_agent_result_available(self, prompt: str | None = None, *, allow_resume: bool = True) -> None:
        """Gate only failed/pending Agent results, never prompt meaning or roles."""
        if allow_resume and str(self.get_parameter_value("resume_generation_id") or "").strip():
            return  # Retrieving an already submitted task does not need an Agent.
        if self._draft_final_requested():
            return  # Explicit Draft finalization inherits the Broker's immutable source inputs.
        managed = getattr(self, "_hmb_managed_agent_request", None)
        text = str((managed["record"]["text"] if prompt is None and isinstance(managed, dict)
                    else self.get_parameter_value("prompt") if prompt is None else prompt) or "").strip()
        reserved_errors = (
            "[HMB EXECUTION FAILED]", "[HMB EXECUTION CANCELLED]",
            "[HMB OUTPUT BLOCKED]", "[HMB LOCAL POLICY REQUIRED]",
            "[HMB CONNECTION CHECK FAILED]", "[HMB SOURCE CONTRACT INVALID]",
            "[HMB SOURCE CHECK FAILED]",
            "[HMB PROJECT POLICY PENDING]",
        )
        try:
            source = self._manual_agent_prompt_source()
        except Exception:
            raise _AgentResultUnavailable(
                "Agent prompt connection is unavailable. No new render was submitted."
            ) from None
        if isinstance(managed, dict):
            if source is not managed["source"]:
                raise _AgentResultUnavailable("Agent manager connection changed before submission.")
            HMBSeedanceGeneration._assert_managed_prompt_current(source, managed["record"],
                channel_uuid=managed["channel_uuid"], shot_uuid=managed["shot_uuid"])
            getter = getattr(source, "_hmb_agent_shot_result", None)
            if not callable(getter):
                raise _AgentResultUnavailable("The Shot Agent result is unavailable.")
            record = getter(channel_uuid=managed["channel_uuid"], shot_uuid=managed["shot_uuid"],
                            run_id=managed["record"]["result"]["run_id"], generator=self)
            snapshot = record.get("result") if isinstance(record, dict) else None
            if (not isinstance(snapshot, dict) or snapshot != managed["record"]["result"]
                    or record.get("shot") != managed["record"]["shot"]
                    or record.get("text") != managed["record"]["text"]):
                raise _AgentResultUnavailable("The selected Shot Agent result changed before submission.")
        else:
            manager_api = getattr(source, "_hmb_shot_manager_enabled", None)
            if callable(manager_api) and manager_api():
                raise _AgentResultUnavailable("The selected Shot Agent has not been prepared for this Generator run.")
            native_only = getattr(source, "_hmb_native_only_enabled", None)
            native_only_mode = bool(callable(native_only) and native_only())
            getter = getattr(source, "_hmb_native_only_execution_result_snapshot" if native_only_mode
                             else "_hmb_execution_result_snapshot", None)
            snapshot = None
            if callable(getter):
                try:
                    snapshot = getter()
                except Exception:
                    raise _AgentResultUnavailable(
                        "Agent execution result is unavailable. No new render was submitted."
                    ) from None
            if not callable(getter) or (native_only_mode and snapshot == {}):
                if text.startswith(reserved_errors):
                    raise _AgentResultUnavailable("Upstream Agent failed. No new render was submitted; independent shots continue.")
                if getattr(self, "_hmb_expected_agent_result", None) is not None:
                    raise _AgentResultUnavailable("Agent source changed during preparation. No new render was submitted.")
                return  # Manual text/other nodes and valid saved legacy outputs stay native.
        if not isinstance(snapshot, dict):
            raise _AgentResultUnavailable("Agent execution result is unavailable. No new render was submitted.")
        status = snapshot.get("status")
        if status == "created" or snapshot.get("code") == "AGENT_CREATED":
            raise _AgentResultUnavailable(
                "Upstream Agent only created an object (AGENT_CREATED); no model result is available. "
                "Connect the intended HMB Prompt/Shot and run the Agent before rendering. "
                "No new render was submitted."
            )
        if status in {"failed", "running"}:
            fallback_code = "AGENT_RUNNING" if status == "running" else "AGENT_FAILED"
            code = str(snapshot.get("code") or fallback_code)
            if code not in {
                "MODEL_TIMEOUT", "MODEL_CREDENTIAL", "MODEL_ACCESS", "MODEL_RATE_LIMIT",
                "MODEL_NETWORK", "MODEL_PROVIDER", "HOST_ADAPTER", "EMPTY_OUTPUT",
                "OUTPUT_UNAVAILABLE", "POLICY_UNAVAILABLE", "SOURCE_UNAVAILABLE", "CANCELLED",
                "PROJECT_POLICY_PENDING",
            }:
                code = fallback_code
            raise _AgentResultUnavailable(
                f"Upstream Agent has no completed result ({code}). No new render was submitted; independent shots continue."
            )
        if text.startswith(reserved_errors):
            raise _AgentResultUnavailable("Upstream Agent failed. No new render was submitted; independent shots continue.")
        if not text:
            raise _AgentResultUnavailable("Upstream Agent has no final text. No new render was submitted.")
        expected = str(snapshot.get("output_sha256") or "")
        if status == "succeeded" and expected and hashlib.sha256(text.encode("utf-8")).hexdigest() != expected:
            raise _AgentResultUnavailable("Agent result changed or has not reached this Generator yet. No stale prompt was submitted.")
        token = (id(source), str(snapshot.get("run_id") or ""), expected)
        previous = getattr(self, "_hmb_expected_agent_result", None)
        if previous is not None and token != previous:
            raise _AgentResultUnavailable("Agent result changed during preparation. No new render was submitted.")
        if isinstance(managed, dict) and prompt is not None and not allow_resume:
            acknowledge = getattr(source, "_hmb_ack_generator_shot_result", None)
            if not callable(acknowledge) or not acknowledge(channel_uuid=managed["channel_uuid"],
                    shot_uuid=managed["shot_uuid"], run_id=snapshot["run_id"],
                    generator=self, record=managed["record"]):
                raise _AgentResultUnavailable("The Agent could not confirm receipt of this Shot revision. No new render was submitted.")
        self._hmb_expected_agent_result = token
        if not allow_resume:
            self._hmb_agent_submission_prompt = text

    def _publish_agent_result_skipped(self, message: str) -> None:
        if not self._runtime_node_is_live(require_registered=True):
            return
        # Output maps can be cleared by the host before a new run; the durable
        # recovery record remains authoritative for existing paid tasks.
        checkpoint = self._generation_recovery_state()
        generation_id = str(self.parameter_output_values.get("generation_id") or checkpoint.get("task_id") or "").strip()
        if generation_id:
            self.parameter_output_values["generation_id"] = generation_id
            self.parameter_output_values["generation_status"] = str(
                self.parameter_output_values.get("generation_status") or checkpoint.get("status") or ""
            )
            self._publish_generation_preview("failed", generation_id=generation_id, action="refresh_existing")
            message += f" Existing task {generation_id} is preserved; Refresh / Retrieve Result checks that same task."
        else:
            self._set_generation_status("skipped", generation_id="")
        self._set_status_results(was_successful=False, result_details=f"SKIPPED: {message}")
        logger.error("%s skipped: %s", self.name, message)

def _web_rerender_plain(value: Any) -> Any:
    """Stable private serialization of native reference artifacts, never repr()."""
    if value is None or type(value) in {str, bool, int, float}:
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [_web_rerender_plain(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _web_rerender_plain(item) for key, item in value.items()}
    native_value = getattr(value, "value", None)
    if isinstance(native_value, (str, Path)):
        return str(native_value)
    raise ValueError("The Generator contains an unsupported reference value.")


def _web_rerender_digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(_web_rerender_plain(value), ensure_ascii=False,
                                     sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def _local_reference_file_identity(text: str) -> dict[str, Any]:
    path = Path(text)
    if not path.is_absolute():
        path = Path(File(text).resolve())
    if not path.is_file():
        raise FileNotFoundError(path)
    stat = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    after = path.stat()
    if (stat.st_size, stat.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("The selected reference changed while being read.")
    return {"bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns, "content_sha256": digest.hexdigest(),
            "resolved_path": str(path)}


def _web_rerender_reference_identity(params: dict[str, Any], inspect_files: bool = False) -> list[dict[str, Any]]:
    result = []
    for field in ("reference_images", "video_references", "reference_audio", "first_frame", "last_frame"):
        raw = params.get(field)
        values = list(raw) if isinstance(raw, (list, tuple)) else [raw] if raw is not None else []
        for index, value in enumerate(values):
            text = str(HMBSeedanceGeneration._coerce_reference_value(value))
            record = {"field": field, "index": index, "source_sha256": hashlib.sha256(text.encode()).hexdigest()}
            if inspect_files and not text.startswith(("http://", "https://", "data:", "asset://")):
                try:
                    record.update(_local_reference_file_identity(text))
                except FileNotFoundError as exc:
                    raise ValueError("A selected web rerender reference is no longer available.") from exc
            result.append(record)
    return result


_WEB_RERENDER_PARENT_SETTINGS = frozenset({
    "model_id", "task", "input_mode", "resolution", "ratio", "duration",
    "generate_audio", "watermark", "output_format", "return_last_frame",
    "execution_expires_after", "priority",
    "draft_action",
})


def _web_rerender_parent_execution_settings(frozen: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Map parent wire values without reading any current node controls.

    Absent optional controls below are execution-facade scaffolding only. The
    command-bound final opener restores the parent's sparse wire key set and
    the Agent context includes only values actually present in that request.
    """
    from _hmb_web_rerender import PARENT_SETTINGS_FIELDS
    if not isinstance(frozen, dict) or set(frozen) - PARENT_SETTINGS_FIELDS:
        raise ValueError("web_rerender_parent_settings_unsupported")
    mode = frozen.get("input_mode")
    task = INPUT_MODE_TASKS.get(mode)
    omni = frozen.get("omni_reference_task_type")
    if omni is not None:
        task = {value: key for key, value in TASK_OMNI_REFERENCE_TYPES.items()}.get(omni)
        if mode != INPUT_MODE_MULTIMODAL_REFERENCES or task is None:
            raise ValueError("web_rerender_parent_task_mode_mismatch")
    if task is None:
        raise ValueError("web_rerender_parent_input_mode_unsupported")
    model = frozen.get("model")
    resolution = frozen.get("quality", frozen.get("resolution"))
    if model not in MODEL_RESOLUTIONS or resolution not in MODEL_RESOLUTIONS[model]:
        raise ValueError("web_rerender_parent_resolution_unsupported")
    if model == SEEDANCE_2_5_MODEL_ID and "quality" in frozen and "resolution" in frozen and frozen["quality"] != frozen["resolution"]:
        raise ValueError("web_rerender_parent_resolution_conflict")
    if model != SEEDANCE_2_5_MODEL_ID and omni is not None:
        raise ValueError("web_rerender_parent_task_unsupported")
    if "draft" in frozen and type(frozen["draft"]) is not bool:
        raise ValueError("web_rerender_parent_draft_invalid_type")
    if frozen.get("draft") is True and (
        model != SEEDANCE_2_5_MODEL_ID or resolution != "480p"
        or any(frozen[key] != "480p" for key in ("quality", "resolution") if key in frozen)
    ):
        raise ValueError("web_rerender_parent_draft_requires_seedance25_480p")
    mappings = {"model": "model_id", "input_mode": "input_mode", "quality": "resolution",
                "aspect_ratio": "ratio", "ratio": "ratio", "duration_seconds": "duration", "duration": "duration",
                "generate_audio": "generate_audio", "watermark": "watermark", "output_format": "output_format",
                "return_last_frame": "return_last_frame", "execution_expires_after": "execution_expires_after", "priority": "priority"}
    context = {mappings[key]: deepcopy(value) for key, value in frozen.items() if key in mappings}
    context.update(model_id=model, resolution=resolution, task=task, input_mode=mode)
    if "draft" in frozen:
        context["draft_action"] = DRAFT_ACTION_PREVIEW if frozen["draft"] else DRAFT_ACTION_OFF
    # These are never advertised as authoritative parent settings when absent.
    settings = {"ratio": "adaptive", "watermark": False, "output_format": "mp4", "return_last_frame": False,
                "execution_expires_after": 86400, "priority": 0, "draft_action": DRAFT_ACTION_OFF, **context}
    if not {"duration", "generate_audio"}.issubset(settings):
        raise ValueError("web_rerender_parent_settings_incomplete")
    return settings, context


def _web_rerender_apply_parent_settings(
    params: dict[str, Any], settings: dict[str, Any],
) -> dict[str, Any]:
    """Replace rendering controls while preserving the connected source snapshot.

    This receives a verified Broker contract, never browser-controlled values.
    Exact types and a complete key set prevent missing values, False, and zero
    from turning into the current Generator's authoring defaults.
    """
    if not isinstance(settings, dict) or set(settings) != _WEB_RERENDER_PARENT_SETTINGS:
        raise ValueError("web_rerender_parent_settings_unsupported_or_incomplete")
    for key in ("model_id", "task", "input_mode", "resolution", "ratio", "output_format"):
        if type(settings[key]) is not str or not settings[key]:
            raise ValueError("web_rerender_parent_settings_invalid_type")
    for key in ("duration", "execution_expires_after", "priority"):
        if type(settings[key]) is not int:
            raise ValueError("web_rerender_parent_settings_invalid_type")
    for key in ("generate_audio", "watermark", "return_last_frame"):
        if type(settings[key]) is not bool:
            raise ValueError("web_rerender_parent_settings_invalid_type")
    if settings["draft_action"] not in {DRAFT_ACTION_OFF, DRAFT_ACTION_PREVIEW}:
        raise ValueError("web_rerender_parent_draft_action_unsupported")
    if settings["draft_action"] == DRAFT_ACTION_PREVIEW and (
        settings["model_id"] != SEEDANCE_2_5_MODEL_ID or settings["resolution"] != "480p"
    ):
        raise ValueError("web_rerender_parent_draft_requires_seedance25_480p")
    if settings["model_id"] not in BROKER_SUPPORTED_MODEL_IDS:
        raise ValueError("web_rerender_parent_model_unsupported")
    if TASK_INPUT_MODES.get(settings["task"]) != settings["input_mode"]:
        raise ValueError("web_rerender_parent_task_mode_mismatch")
    if settings["model_id"] != SEEDANCE_2_5_MODEL_ID and (
        settings["output_format"] != DEFAULT_OUTPUT_FORMAT or settings["return_last_frame"] is not False
    ):
        raise ValueError("web_rerender_parent_output_settings_unsupported")
    result = deepcopy(params)
    for key in _review.SETTINGS:
        result.pop(key, None)
    result.update(deepcopy(settings))
    result["draft_job_id"] = ""
    result.pop("_hmb_draft_source", None)
    if settings["draft_action"] == DRAFT_ACTION_PREVIEW:
        result["_hmb_draft_supported"] = True
    return result


@dataclass(eq=False)
class _HMBWebRerenderClaim:
    owner: Any
    snapshot: dict[str, Any]
    active: bool = True
    executed: bool = False
    media_identity: Any = None
    prepared_params: Any = None
    parent_wire_settings: Any = None
    parent_settings: Any = None
    parent_generation_context: Any = None


class _HMBWebRerenderOutput:
    def __init__(self, path: Path, node_name: str):
        self.path, self.node_name = path, node_name
        self._default_filename = str(path)

    def build_file(self) -> Any:
        return ProjectFileDestination.from_situation(
            str(self.path), ProjectFileParameter.DEFAULT_SITUATION, node_name=self.node_name,
        )


class _HMBWebRerenderSource:
    """Consume source metadata with an explicit no-filesystem readiness mode."""
    def __init__(self, source: Any, snapshots: dict[str, Any], kind: str):
        self.source, self.snapshots, self.kind = source, snapshots, kind

    def __getattr__(self, name: str) -> Any:
        return getattr(self.source, name)

    def _hmb_shot_routing_snapshot(self, channel_uuid: str = "") -> dict[str, Any]:
        method = self.source._hmb_shot_routing_snapshot
        if self.kind == "video_picker":
            raw = method(channel_uuid, validate_media=False)
        else:
            raw = method(channel_uuid, cached_only=True)
        self.snapshots[self.kind] = deepcopy(raw)
        return raw

    def _hmb_shot_routing_snapshot_for(self, *, channel_uuid: str, shot_uuid: str) -> dict[str, Any]:
        method = getattr(self.source, "_hmb_shot_routing_snapshot_for", None)
        if callable(method):
            options = ({"validate_media": False} if self.kind == "video_picker"
                       else {"cached_only": True})
            raw = method(channel_uuid=channel_uuid, shot_uuid=shot_uuid, **options)
            self.snapshots[self.kind] = deepcopy(raw)
            return raw
        return self._hmb_shot_routing_snapshot(channel_uuid)


class _HMBWebRerenderExecution(HMBSeedanceGeneration):
    """Request-local adapter for the production pipeline, never registered in a flow.

    All UI/output dictionaries, upload lists, checkpoints and observation state
    are request owned. The source object remains the sole liveness authority.
    """

    @classmethod
    def read_view(cls, owner: HMBSeedanceGeneration) -> Any:
        view = object.__new__(cls)
        view.__dict__.update(owner.__dict__)
        view._web_owner = owner
        view._web_request = False
        view._web_claim = None
        view._hmb_draft_final_context = None
        view._hmb_draft_finalize_task = None
        view._hmb_draft_finalize_pending = False
        view._hmb_project_selection_guard = None
        # Web rerenders use immutable parent settings, not the owner's local
        # Draft controls. Disable before capturing inputs / binding the claim;
        # doing this only in for_request is too late for readiness validation.
        view._web_parameter_cache = {"draft_action": DRAFT_ACTION_OFF, "draft_job_id": ""}
        view._web_source_snapshots = {}
        view.parameter_values = deepcopy(getattr(owner, "parameter_values", {}))
        view.parameter_output_values = {}
        return view

    @classmethod
    def for_request(cls, owner: HMBSeedanceGeneration, claim: _HMBWebRerenderClaim,
                    agent_result: dict[str, Any], client_request_id: str, output_directory: Path,
                    checkpoint_sink: Any, bridge: Any, parent_task_id: str, command_id: str) -> Any:
        run = cls.read_view(owner)
        run._web_request = True
        run._web_claim = claim
        run._web_loop = asyncio.get_running_loop()
        run._web_engine_thread = threading.get_ident()
        run._web_agent_result = deepcopy(agent_result)
        run._web_client_request_id = client_request_id
        run._web_checkpoint_sink = checkpoint_sink
        run._web_parent_task_id = parent_task_id
        run._web_command_id = command_id
        run._web_params = deepcopy(claim.prepared_params)
        run._web_params["prompt"] = agent_result["text"]
        run._web_params["resume_generation_id"] = ""
        if run._web_params.get("draft_action", DRAFT_ACTION_OFF) not in {DRAFT_ACTION_OFF, DRAFT_ACTION_PREVIEW}:
            raise ValueError("web_rerender_parent_draft_action_unsupported")
        run._web_params.setdefault("draft_action", DRAFT_ACTION_OFF)
        run._web_params["draft_job_id"] = ""
        run._web_parameter_cache.update(run._web_params)
        run._web_parameter_cache[BROKER_SERVER_URL_PARAMETER] = run._web_params["_hmb_broker_server_url"]
        run._web_parameter_cache[SEEDANCE_RECOVERY_PARAMETER] = _seedance_recovery_value({"journal_id": str(uuid4())})
        run._temporary_video_uploads = []
        run._temporary_tos_video_uploads = []
        run._hmb_reference_upload_lease_id = ""
        run._detached_submission_tasks = set()
        run._submission_outcome_unknown = False
        run._broker_bridge_instance = bridge
        run._hmb_generation_run_origin = deepcopy(run._web_params.get("_hmb_generation_origin") or {})
        run._hmb_generation_preview_state = _seedance_generation_preview_value()
        run._hmb_generation_recovery_restore_fingerprint = None
        run._hmb_generation_started_monotonic = None
        run._hmb_generation_started_at_ms = 0
        run._hmb_generation_media_revision = 0
        run._hmb_last_success_video = None
        run._hmb_last_success_last_frame_url = None
        run._hmb_generated_video_source = {}
        run._hmb_generated_video_source_published = {}
        run._hmb_review_case_id = ""
        run._hmb_review_stage_seconds = {}
        run._hmb_review_sync_jobs = set()
        run._hmb_review_sync_lock = threading.Lock()
        run._hmb_expected_agent_result = (agent_result["run_id"], agent_result["output_sha256"])
        run._hmb_agent_submission_prompt = agent_result["text"]
        output_directory = output_directory.resolve()
        output_directory.mkdir(parents=True, exist_ok=True)
        suffix = str(run._web_params.get("output_format") or "mp4")
        basename = hashlib.sha256(client_request_id.encode()).hexdigest()
        run._output_file = _HMBWebRerenderOutput(output_directory / f"{basename}.{suffix}", owner.name)
        run._last_frame_file = _HMBWebRerenderOutput(output_directory / f"{basename}_last.png", owner.name)
        return run

    def get_parameter_value(self, name: str) -> Any:
        if name == "prompt" and not self._web_request:
            return ""
        if name in self._web_parameter_cache:
            return deepcopy(self._web_parameter_cache[name])
        value = deepcopy(self._web_owner.get_parameter_value(name))
        self._web_parameter_cache[name] = value
        return deepcopy(value)

    @hmb_binding_mutation
    def set_parameter_value(self, name: str, value: Any, *args: Any, **kwargs: Any) -> None:
        self._web_parameter_cache[name] = deepcopy(value)
        self.parameter_values[name] = deepcopy(value)

    def publish_update_to_parameter(self, *args: Any, **kwargs: Any) -> None:
        pass

    def _synchronize_model_resolution(self, *, preserve_saved_auto: bool = False) -> str:
        raw = str(self.get_parameter_value("model_id") or MODEL_NAME_SEEDANCE_2_5).strip()
        return MODEL_ID_ALIASES.get(raw, raw)

    def _exact_incoming_source(self, target_parameter_name: str, expected_source_parameter_name: str,
                               *, required: bool = True) -> Any:
        source = self._web_owner._exact_incoming_source(
            target_parameter_name, expected_source_parameter_name, required=required,
        )
        kind = {SHOT_ASSET_INPUT_PARAMETER: "image_asset", SHOT_PICKER_INPUT_PARAMETER: "video_picker"}.get(target_parameter_name)
        return _HMBWebRerenderSource(source, self._web_source_snapshots, kind) if source is not None and kind else source

    def _reconcile_shared_shot_routing(self, *, strict: bool = False) -> dict[str, Any]:
        # Reconciliation can rewrite several real nodes and graph edges. Web
        # requests only consume an already connected, hydrated source contract.
        status = getattr(self._web_owner, "_hmb_shot_route_status", {})
        if strict and self._hmb_shot_channel_subscription()["enabled"] and status and not status.get("ok", True):
            raise RuntimeError("The connected Generator Shot is not ready.")
        return {"ok": True, "code": "read_only_snapshot", "changed": 0}

    def _get_parameters(self) -> dict[str, Any]:
        return deepcopy(self._web_params) if self._web_request else super()._get_parameters()

    def _resolve_exact_shot_generation_inputs(self, params: dict[str, Any]) -> dict[str, Any]:
        if self._web_request:
            self._web_owner._hmb_web_rerender_validate_claim(self._web_claim)
            return deepcopy(params)
        return super()._resolve_exact_shot_generation_inputs(params)

    def _capture_generated_video_origin(self) -> dict[str, Any]:
        if self._web_request:
            return deepcopy(self._web_params.get("_hmb_generation_origin") or {})
        return self._web_owner._capture_generated_video_origin()

    def _runtime_node_is_live(self, *, require_registered: bool = False) -> bool:
        owner = self._web_owner
        live = (not bool(getattr(owner, "_hmb_node_deleted", False))
                if self._web_request and threading.get_ident() != self._web_engine_thread
                else owner._runtime_node_is_live(require_registered=True))
        return bool(live and (
            not self._web_request or (self._web_claim.active
                and getattr(owner, "_hmb_web_rerender_active_claim", None) is self._web_claim)))

    @property
    def is_cancellation_requested(self) -> bool:
        return bool(getattr(self._web_owner, "is_cancellation_requested", False))

    def _submission_start_is_authorized(self, *, require_registered: bool) -> bool:
        if not self._runtime_node_is_live(require_registered=True) or self.is_cancellation_requested:
            return False
        self._validate_request_on_engine_loop()
        if threading.get_ident() != self._web_engine_thread:
            current = _web_rerender_reference_identity(self._web_claim.snapshot["params"], True)
            if current != self._web_claim.media_identity:
                raise _AgentResultUnavailable("A web rerender reference changed before submission.")
        return True

    def _validate_request_on_engine_loop(self) -> None:
        async def validate() -> None:
            self._web_owner._hmb_web_rerender_validate_claim(self._web_claim)
        try:
            if threading.get_ident() == self._web_engine_thread:
                self._web_owner._hmb_web_rerender_validate_claim(self._web_claim)
            else:
                future = asyncio.run_coroutine_threadsafe(validate(), self._web_loop)
                try:
                    future.result(timeout=10)
                except BaseException:
                    future.cancel()
                    raise
        except (RuntimeError, ValueError, TimeoutError) as exc:
            raise _AgentResultUnavailable("The web rerender target changed before submission.") from exc

    def _assert_agent_result_available(self, prompt: str | None = None, *, allow_resume: bool = True) -> None:
        self._validate_request_on_engine_loop()
        text = self._web_agent_result["text"] if prompt is None else prompt
        if hashlib.sha256(text.encode("utf-8")).hexdigest() != self._web_agent_result["output_sha256"]:
            raise _AgentResultUnavailable("The web Agent result changed before submission.")

    def _new_generation_client_request_id(self) -> str:
        return self._web_client_request_id

    def _generation_recovery_state(self) -> dict[str, Any]:
        return _seedance_recovery_value(self.get_parameter_value(SEEDANCE_RECOVERY_PARAMETER))

    def _claim_generation_recovery_journal(self, checkpoint: dict[str, Any]) -> dict[str, Any]:
        return checkpoint

    def _current_recovery_output_file(self) -> str:
        return str(self._output_file.path)

    async def _force_save_generation_recovery_checkpoint(self, *, required: bool, reason: str) -> bool:
        checkpoint = deepcopy(self._generation_recovery_state())
        checkpoint.update(parent_task_id=self._web_parent_task_id, command_id=self._web_command_id,
                          client_request_id=self._web_client_request_id, case_id=self._hmb_review_case_id,
                          project_id=self._web_params["project_id"], project_name=self._web_params["project_name"])
        try:
            result = self._web_checkpoint_sink(checkpoint, reason=reason, required=required)
            if inspect.isawaitable(result):
                await result
            return True
        except Exception:
            if required:
                raise
            logger.warning("Web rerender checkpoint update was unavailable; its saved request identity remains authoritative.")
            return False

    def _get_broker_bridge(self, *, server_url: str | None = None) -> Any:
        expected = self._web_params["_hmb_broker_server_url"]
        if server_url is not None and _broker_validated_server_url(server_url) != expected:
            raise _BrokerProtocolError("The web rerender Broker origin changed.")
        return self._broker_bridge_instance

    def _apply_broker_snapshot(self, *args: Any, **kwargs: Any) -> None:
        pass

    def _sync_seedance_shot_widget(self, *args: Any, **kwargs: Any) -> None:
        pass

    def _publish_generation_preview(self, phase: str, *, generation_id: str | None = None,
                                    **kwargs: Any) -> None:
        self._hmb_generation_preview_state = {"phase": phase, "job_id": generation_id or ""}
        self._record_review_stage(phase, generation_id or "")

    def _record_completed_video_source(self, *args: Any, **kwargs: Any) -> None:
        pass

    def _set_status_results(self, **kwargs: Any) -> None:
        self._web_status_results = deepcopy(kwargs)

    def _start_review_case(self, client_request_id: str, submitted_prompt: str) -> None:
        inputs = deepcopy(self._hmb_review_inputs)
        inputs["web_rerender"] = {"parent_task_id": self._web_parent_task_id, "command_id": self._web_command_id}
        self._hmb_review_case_id = _review.start_case(
            client_request_id, inputs, submitted_prompt, _get_build_diagnostics(),
            deepcopy(self._web_agent_result.get("observation") or {}),
        )


__all__ = [
    "GT_CLOUD_API_KEY_SECRET",
    "GT_CLOUD_BUCKET_ID_SECRET",
    "TOS_ACCESS_KEY_ID_SECRET",
    "TOS_SECRET_ACCESS_KEY_SECRET",
    "TOS_BUCKET_NAME_SECRET",
    "HMBSeedanceGeneration",
    "LOCAL_VIDEO_UPLOAD_GRIPTAPE",
    "LOCAL_VIDEO_UPLOAD_TOS",
    "MODEL_NAME_SEEDANCE_2_5",
    "SEEDANCE_2_5_MODEL_ID",
    "MODEL_DURATION_CHOICES",
    "DURATION_STORAGE_CHOICES",
    "MODEL_REFERENCE_LIMITS",
    "TASK_PARAMETER",
    "TASK_TEXT_ONLY",
    "TASK_FIRST_LAST_FRAME",
    "TASK_REFERENCE_TO_VIDEO",
    "TASK_VIDEO_EDITING",
    "TASK_VIDEO_EXTENSION",
    "TASK_STORAGE_CHOICES",
    "MODEL_TASK_CHOICES",
    "MAX_REFERENCE_IMAGES",
    "MAX_VIDEO_REFERENCES",
    "MAX_REFERENCE_AUDIO",
    "LEGACY_VIDEO_REFERENCE_SLOTS",
    "VIDEO_REFERENCES_PARAMETER",
    "SHOT_FINISH_LOOK_INPUT_PARAMETER",
    "SHOT_SOUND_INPUT_PARAMETER",
    "GENERATION_SOUND_STORE_PARAMETER",
    "FINISH_LOOK_SHOT_SNAPSHOT_SCHEMA",
    "FINISH_LOOK_SHOT_SNAPSHOT_VERSION",
    "GENERATION_PREVIEW_SCHEMA",
    "GENERATION_PREVIEW_VERSION",
    "GENERATION_PREVIEW_PHASES",
    "SEEDANCE_RECOVERY_PARAMETER",
    "SEEDANCE_RECOVERY_SCHEMA",
    "SEEDANCE_RECOVERY_VERSION",
]
