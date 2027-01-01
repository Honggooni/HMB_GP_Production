from __future__ import annotations

import copy
from contextlib import nullcontext
from functools import cached_property, lru_cache
from pathlib import Path
import hashlib
import importlib.util
import json
import logging
import math
import re
import sys
import threading
import weakref
from typing import Any, Callable, Dict, List, Sequence
from urllib.parse import urlsplit
from urllib.request import url2pathname

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from _hmb_deletion_guard import hmb_binding_mutation
import _hmb_sound


def _load_hmb_common():
    module_path = _THIS_DIR / "_hmb_common.py"
    module_name = "_hmb_gp_production_common"
    existing = sys.modules.get(module_name)
    if existing is not None and Path(getattr(existing, "__file__", "")).resolve() == module_path.resolve():
        return existing
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load HMB common module: {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_hmb = _load_hmb_common()
DataNode = _hmb.DataNode
Parameter = _hmb.Parameter
ParameterMode = _hmb.ParameterMode
add_group = _hmb.add_group
set_output = _hmb.set_output
parameter_exists = getattr(_hmb, "parameter_exists", lambda node, name: name in getattr(node, "parameters", {}))
_LOGGER = logging.getLogger("griptape_nodes")
_DIAGNOSTIC_PREFIX = "[HMB_GP_Production][HMBPromptLibrary]"


def _diagnostic(message: str) -> None:
    try:
        _LOGGER.info("%s %s", _DIAGNOSTIC_PREFIX, message)
    except Exception:
        return


class _IssuedPromptDocument(dict):
    """Allow identity checks without retaining the selected Shot's media."""


def _generation_settings_view(candidate, subscription, shot):
    """Read the requested row without switching or writing the native controls."""
    if subscription.shot_uuid == shot["shot_uuid"]:
        if subscription.shot_number != shot["number"] or subscription.shot_name != shot["name"]:
            return None
        return candidate
    if not isinstance(getattr(candidate, "_hmb_row_runs", None), dict):
        return None
    from _hmb_generator_rows import settings_view

    # Respect legacy sibling claims and an unavailable or ambiguous source.
    # Only and waiting subscriptions have already been excluded by the caller.
    return settings_view(candidate, shot)


def _diagnostic_exception(context: str, exc: BaseException) -> None:
    try:
        _LOGGER.exception("%s %s: %s", _DIAGNOSTIC_PREFIX, context, exc)
    except Exception:
        return


def _source_is_preparing(exc: BaseException) -> bool:
    return isinstance(exc, ValueError) and (
        getattr(exc, "hmb_image_asset_selection_preparing", False) is True
        or getattr(exc, "hmb_picker_media_preparing", False) is True
        or getattr(exc, "hmb_sound_preparing", False) is True
    )


try:
    from griptape_nodes.traits.widget import Widget  # type: ignore
except Exception:
    Widget = None  # type: ignore

try:
    from griptape_nodes.exe_types.param_types.parameter_button import ParameterButton
except ImportError:
    ParameterButton = None


# Manual and remote Shot authoring share the same fifty-image capacity.
# Generator/provider-specific media limits remain downstream.
MAX_IMAGES = 50
MAX_SHOT_IMAGES = MAX_IMAGES
MAX_VIDEOS = 10
PICKER_DEPTH_PROFILE = "hmb_camera_space_depth_v8"
PICKER_MOTION_GUIDE_PROFILE = "hmb_target_neutral_motion_guide_v5"
BLENDER_DEPTH_PROFILE = "hmb_blender_camera_depth_v1"
BLENDER_MOTION_GUIDE_PROFILE = "hmb_blender_motion_guide_v1"
PICKER_LEGACY_MOTION_GUIDE_PROFILES = frozenset({
    "hmb_target_neutral_motion_guide_v4",
})
PICKER_MOTION_GUIDE_PROFILES = frozenset({
    PICKER_MOTION_GUIDE_PROFILE,
})
MAX_COLOR_PICKS = 3
MAX_IDENTIFIER_CHARS = 256
MAX_DESCRIPTION_CHARS = 6000
MAX_VIDEO_VFX_CHARS = 20000
MAX_KEEP_OUT_CHARS = 4000
MAX_PROMPT_CHARS = 55000
MAX_FRAME_RANGES_PER_BINDING = 100
MIN_MANUAL_FRAME_NUMBER = -(2**31)
MAX_MANUAL_FRAME_NUMBER = (2**31) - 1
VIDEO_WIDE_RANGE_MARKER = "Video-wide"
VIDEO_REFERENCE_CAPABILITIES_SCHEMA = "hmb-video-reference-capabilities"
VIDEO_REFERENCE_CAPABILITIES_VERSION = 1
VIDEO_FRAME_DOMAIN_SCHEMA = "hmb-video-frame-domain"
VIDEO_FRAME_DOMAIN_VERSION = 1
FX_TIMING_CONTRACT_SCHEMA = "hmb-fx-timing-source-facts"
FX_TIMING_CONTRACT_VERSION = 3
FX_TIMING_CONTRACT_HEADER = "FX/TIMING SOURCE DATA (JSON):"
PUBLIC_JOB_CONTRACT_SCHEMA = "hmb-public-job-data"
PUBLIC_JOB_CONTRACT_VERSION = 3
PUBLIC_JOB_CONTRACT_HEADER = "HMB JOB DATA (JSON):"
USER_DESCRIPTION_DATA_HEADER = "USER DESCRIPTION DATA (JSON):"
MAX_PUBLIC_PROMPT_FIELD_CHARS = 512
MAX_PUBLIC_PROMPT_LINE_CHARS = 4096
_PUBLIC_PROMPT_SECTION_HEADERS = (
    "TARGET GENERATOR:",
    "IMAGE SOURCE:",
    "IMAGE ROLE MAP:",
    "REPLACEMENT BINDING:",
    "VIDEO SOURCE:",
)
_PUBLIC_WINDOWS_PATH_PATTERN = re.compile(
    r"(?i)(?<![A-Z0-9_])(?:[A-Z]:[\\/]|\\\\)[^|;]*?(?=\s+/\s+|\s+\|\s+|;|$)"
)
IMAGE_SOURCE_TYPE_LEGACY_UNCLASSIFIED = _hmb.IMAGE_SOURCE_TYPE_LEGACY_UNCLASSIFIED
IMAGE_MAIN_TYPE_UNCLASSIFIED = _hmb.IMAGE_MAIN_TYPE_UNCLASSIFIED
IMAGE_MAIN_TYPE_CHOICES = _hmb.IMAGE_MAIN_TYPE_CHOICES
IMAGE_SUB_TYPE_CHOICES = _hmb.IMAGE_SUB_TYPE_CHOICES
IMAGE_SCALE_REFERENCE_SUB_TYPES = _hmb.IMAGE_SCALE_REFERENCE_SUB_TYPES
IMAGE_SCALE_REFERENCE_DEFAULT_TARGETS = _hmb.IMAGE_SCALE_REFERENCE_DEFAULT_TARGETS
IMAGE_GENERAL_LOOK_REFERENCE_SUB_TYPES = (
    _hmb.IMAGE_GENERAL_LOOK_REFERENCE_SUB_TYPES
)
IMAGE_GLOBAL_SCOPE_LOOK_REFERENCE_SUB_TYPES = (
    _hmb.IMAGE_GLOBAL_SCOPE_LOOK_REFERENCE_SUB_TYPES
)
IMAGE_GLOBAL_LOOK_TARGET = _hmb.IMAGE_GLOBAL_LOOK_TARGET
IMAGE_CUSTOM_LOOK_TARGET = _hmb.IMAGE_CUSTOM_LOOK_TARGET
IMAGE_GENERAL_LOOK_ALLOWED_SYSTEM_TARGETS = (
    _hmb.IMAGE_GENERAL_LOOK_ALLOWED_SYSTEM_TARGETS
)
IMAGE_GLOBAL_SCOPE_LOOK_ALLOWED_TARGETS = (
    _hmb.IMAGE_GLOBAL_SCOPE_LOOK_ALLOWED_TARGETS
)
IMAGE_GENERAL_LOOK_NAMED_TARGET_MAIN_TYPES = (
    _hmb.IMAGE_GENERAL_LOOK_NAMED_TARGET_MAIN_TYPES
)
image_target_key = _hmb.image_target_key
is_image_system_target = _hmb.is_image_system_target
image_color_pick_choices_for_taxonomy = _hmb.image_color_pick_choices_for_taxonomy
image_sub_type_choices_for_main_type = _hmb.image_sub_type_choices_for_main_type
image_taxonomy_wire_pair = _hmb.image_taxonomy_wire_pair
image_taxonomy_payload = _hmb.image_taxonomy_payload
WIDGET_PARAMETER_NAME = "HMB_UI_STATE"
_PROMPT_NODE_RESIZE_COMMAND = "__hmb_prompt_node_resize__"
_PROMPT_IMAGE_LINK_DISMISS_SCHEMA = "hmb-prompt-image-link-dismiss-v1"
_PROMPT_NODE_MAX_RESIZE = 6000
_ANALYSIS_SUB_TYPE = "Analysis"
PICKER_INPUT_PARAMETER_NAME = "PICKER_IN"
IMAGE_ASSET_INPUT_PARAMETER_NAME = "IMAGE_ASSET_IN"
IMAGE_ASSET_INPUT_DISPLAY_NAME = "ASSET_IN"
SOUND_INPUT_PARAMETER_NAME = "SOUND_IN"
SHOT_ASSET_INPUT_PARAMETER_NAME = "SHOT_ASSET_IN"
SHOT_IMAGE_OUTPUT_PARAMETER_NAME = "SHOT_IMAGE_OUT"
SHOT_PICKER_INPUT_PARAMETER_NAME = "SHOT_PICKER_IN"
SHOT_VIDEO_OUTPUT_PARAMETER_NAME = "SHOT_VIDEO_OUT"
SHOT_PICKER_LEGACY_JSON_MAX_BYTES = 1024 * 1024
SHOT_ROUTING_SNAPSHOT_SCHEMA = "hmb-shot-routing-snapshot"
SHOT_ROUTING_SNAPSHOT_VERSION = 1
SHOT_ROUTING_CATALOG_SCHEMA = "hmb-shot-routing-catalog"
SHOT_ROUTING_CATALOG_VERSION = 1
PICKER_SHOT_ROUTING_SNAPSHOT_SCHEMA = "hmb-picker-shot-routing-snapshot"
PICKER_SHOT_ROUTING_SNAPSHOT_VERSION = 1
SHOT_SELECTION_SCHEMA = "hmb-shot-selection"
SHOT_SELECTION_VERSION = 1
MAX_SHOTS = 5
WIDGET_NAME = "HMBPromptLibraryScopedBindingWidget"
WIDGET_LIBRARY_NAME = "HMB_GP_Production"
STATE_SCHEMA = "prompt-library-state"
MODE_NAME = "prompt_only_role_dashboard"
SOURCE_SYNC_REVISION_KEY = "source_sync_revision"
UI_EDIT_REVISION_KEY = "ui_edit_revision"
MANUAL_VIDEO_CONTEXT_KEY = "manual_video_context"
MAX_SOURCE_SYNC_REVISION = (1 << 53) - 1
# Picker/ImageAsset can publish sibling public and exact-Shot updates for one
# pointer action. Keep that burst outside the source widget's critical path and
# compile only its newest generation on the retained host loop.
# Allow companion inputs to collect on the host loop for one 60 Hz frame.
PROMPT_SOURCE_BURST_DELAY_SECONDS = 0.016
UI_RESIZE_MODE = "stacked_outer_1000"
UI_HEADER_LAYOUT_VERSION = 2
LEGACY_IMAGE_SOURCES_DEFAULT_HEIGHT = 542
GROUP_START_HEIGHTS = {
    "imageSources": 500,
    "imageText": 230,
    "videoSources": 200,
    "soundSources": 260,
    "videoText": 210,
}
GROUP_MIN_HEIGHTS = {
    "imageSources": 347,
    "imageText": 158,
    "videoSources": 150,
    "soundSources": 150,
    "videoText": 150,
}
GROUP_START_TOTAL_HEIGHT = sum(GROUP_START_HEIGHTS.values())
PROMPT_DASHBOARD_FIXED_HEIGHT = 133
# Native compatibility/dependency ports are retained on the graph but rendered
# as hidden rows. The custom dashboard therefore owns the full node.
PROMPT_NATIVE_ASSET_INPUT_ROW_HEIGHT = 0
# Fresh nodes include the Sound card; positive saved shell dimensions and
# authored inner group heights remain independent of the new defaults.
PROMPT_START_WIDTH = 1600
# Reserve space for the native header, Shot tabs, insets and final VFX handle.
PROMPT_START_SHELL_EXTRA_HEIGHT = 217
PROMPT_START_HEIGHT = GROUP_START_TOTAL_HEIGHT + PROMPT_DASHBOARD_FIXED_HEIGHT + PROMPT_START_SHELL_EXTRA_HEIGHT
PROMPT_MIN_HEIGHT = sum(GROUP_MIN_HEIGHTS.values()) + PROMPT_DASHBOARD_FIXED_HEIGHT
GROUP_MAX_HEIGHT = 6000
KEEP_OUT_TEXTAREA_MIN_HEIGHT = 34
KEEP_OUT_TEXTAREA_MAX_HEIGHT = 1200

# Target is the dashboard's compact relationship field. Saved/custom Targets
# and additional relationship Targets remain ordinary user intent; suggestions
# never limit how the current goal may use them.
VIDEO_SOURCE_TYPE_CHOICES = [
    "Role Required / Select Video Type",
    "Ignore / Unused",
    "Maya Preview / Playblast",
    "Unified Shot-Control Video",
    "Motion Reference",
    "Camera / Layout Reference",
    "Depth / Spatial Reference",
    "Motion Guide / Retargeting Reference",
    "FX Reference",
    "Timing / Edit Reference",
    "Lighting / Look Reference",
    "Simulation Reference",
    "Mask / Control Reference",
    "Custom",
]

LAYOUT_REFERENCE_CONTROL_ROLE = "Camera / Layout Preserved; Free Character Motion"
LAYOUT_REFERENCE_SCOPE = {
    "camera": "preserve framing, lens, camera movement and camera timing",
    "layout": (
        "preserve background structure, relative scale and spatial staging; "
        "character movement within that layout remains flexible"
    ),
    "character_motion": (
        "allow full reinterpretation of body and limb motion, poses, gestures, "
        "facial expressions, acting, in-betweens and character-motion timing; "
        "not limited to interpolation between the source key poses"
    ),
    "lip_sync": (
        "regenerate speech-related mouth motion and facial performance from "
        "explicitly assigned speech audio or dialogue, including reference-video "
        "audio when assigned; preserve the supplied words and any assigned speech "
        "timing, not the source mouth poses; no invented speech when none is supplied"
    ),
    "required_action": "user-specified action intent, event order and contact conditions",
    "frame_by_frame_motion_matching": False,
    "appearance": "unchanged assigned image and look-reference authority",
}

VIDEO_CONTROL_ROLE_CHOICES = [
    "",
    "Primary Unified Shot Control",
    "Timing Only",
    "Local Motion Detail Only",
    "Secondary Motion Only",
    LAYOUT_REFERENCE_CONTROL_ROLE,
    "Spatial Alignment Verification Only",
    "Derived Motion Decoding Only",
    "FX Effect Only",
    "Lighting / Look Only",
    "Local Composition Check Only",
    "Mask / Guide Only",
    "Context Only",
    "Custom Role",
]

# User-facing video taxonomy.  The signed Agent contract continues to receive
# the stable ``source_type``/``control_role`` wire pair below; these compact
# main/sub values are Prompt authoring state only.  That separation lets the UI
# remove duplicate categories without changing the protected public schema.
# Legacy/intermediate Depth/Motion placements and the former FX effect
# subcategories are migrated below; unrelated legacy selections are still
# intentionally released.
VIDEO_MAIN_TYPE_CHOICES = [
    "Select Video Main Type",
    "Maya Preview / Playblast",
    "Blender Preview / Render",
    "Motion Reference",
    "Scene / Look Reference",
    "FX Reference",
    "Custom / Context",
]
VIDEO_SUB_TYPE_CHOICES = {
    "Maya Preview / Playblast": [
        "Original Preview",
        "Mask",
        "Depth",
        "Motion Guide",
        "Timing / Edit",
    ],
    "Blender Preview / Render": [
        "Original Preview",
        "Mask",
        "Depth",
        "Motion Guide",
        "Timing / Edit",
    ],
    "Motion Reference": [
        "Local Motion",
        "Secondary Motion",
        "Layout Reference",
    ],
    "Scene / Look Reference": [
        "Camera / Layout",
        "Lighting / Look",
        "Composition",
    ],
    "FX Reference": [
        "FX Effect Only",
    ],
    "Custom / Context": [
        "Context",
        "Custom",
    ],
}
VIDEO_TAXONOMY_WIRE_MAP = {
    ("Maya Preview / Playblast", "Original Preview"): (
        "Unified Shot-Control Video",
        "Primary Unified Shot Control",
    ),
    ("Maya Preview / Playblast", "Mask"): (
        "Maya Preview / Playblast",
        "Mask / Guide Only",
    ),
    ("Maya Preview / Playblast", "Depth"): (
        "Depth / Spatial Reference",
        "Spatial Alignment Verification Only",
    ),
    ("Maya Preview / Playblast", "Motion Guide"): (
        "Motion Guide / Retargeting Reference",
        "Derived Motion Decoding Only",
    ),
    ("Maya Preview / Playblast", "Timing / Edit"): (
        "Timing / Edit Reference",
        "Timing Only",
    ),
    ("Blender Preview / Render", "Original Preview"): (
        "Unified Shot-Control Video",
        "Primary Unified Shot Control",
    ),
    ("Blender Preview / Render", "Mask"): (
        "Mask / Control Reference",
        "Mask / Guide Only",
    ),
    ("Blender Preview / Render", "Depth"): (
        "Depth / Spatial Reference",
        "Spatial Alignment Verification Only",
    ),
    ("Blender Preview / Render", "Motion Guide"): (
        "Motion Guide / Retargeting Reference",
        "Derived Motion Decoding Only",
    ),
    ("Blender Preview / Render", "Timing / Edit"): (
        "Timing / Edit Reference",
        "Timing Only",
    ),
    ("Motion Reference", "Local Motion"): (
        "Motion Reference",
        "Local Motion Detail Only",
    ),
    ("Motion Reference", "Secondary Motion"): (
        "Motion Reference",
        "Secondary Motion Only",
    ),
    ("Motion Reference", "Layout Reference"): (
        "Motion Reference",
        LAYOUT_REFERENCE_CONTROL_ROLE,
    ),
    ("Scene / Look Reference", "Camera / Layout"): (
        "Camera / Layout Reference",
        "Spatial Alignment Verification Only",
    ),
    ("Scene / Look Reference", "Lighting / Look"): (
        "Lighting / Look Reference",
        "Lighting / Look Only",
    ),
    ("Scene / Look Reference", "Composition"): (
        "Camera / Layout Reference",
        "Local Composition Check Only",
    ),
    ("FX Reference", "FX Effect Only"): (
        "FX Reference",
        "FX Effect Only",
    ),
    ("Custom / Context", "Context"): (
        "Custom",
        "Context Only",
    ),
    ("Custom / Context", "Custom"): (
        "Custom",
        "Custom Role",
    ),
}

TEXT_FIELD_NAMES = [
    "PROJECT_STYLE_LOOK",
    "SCENE_CONTEXT",
    "EMOTION_INTENT",
    "VIDEO_VFX",
    "PRESERVED_TEXT",
]
TEXT_FIELD_DEFAULTS = {name: "" for name in TEXT_FIELD_NAMES}


def _canonical_video_role(value: Any) -> str:
    return _clean_string(value) if "_clean_string" in globals() else str(value or "").strip()


def _migrate_video_taxonomy_pair(main_type: Any, sub_type: Any) -> tuple[str, str]:
    """Return the authored pair without compatibility reinterpretation."""

    return _clean_string(main_type), _clean_string(sub_type)


def _normalize_video_taxonomy(item: Dict[str, Any]) -> tuple[str, str]:
    """Preserve authored taxonomy and derive a wire pair only when exact."""

    main_type = _clean_string(item.get("video_main_type"))
    sub_type = _clean_string(item.get("video_sub_type"))
    item["video_main_type"] = main_type
    item["video_sub_type"] = sub_type
    wire_pair = VIDEO_TAXONOMY_WIRE_MAP.get((main_type, sub_type))
    if wire_pair is None:
        item["source_type"] = "Role Required / Select Video Type"
        item["control_role"] = ""
    else:
        item["source_type"], item["control_role"] = wire_pair
    return main_type, sub_type


def _mode_output():
    if ParameterMode is None:
        return None
    return {ParameterMode.OUTPUT}


def _mode_property():
    if ParameterMode is None:
        return None
    return {ParameterMode.PROPERTY}


def _parameter_attempts(kwargs: Dict[str, Any]) -> List[Dict[str, Any]]:
    modern = dict(kwargs)
    if modern.get("allowed_modes") is not None:
        for key in ("allow_input", "allow_output", "allow_property"):
            modern.pop(key, None)

    legacy = dict(kwargs)
    legacy.pop("allowed_modes", None)

    attempts: List[Dict[str, Any]] = []
    for candidate in (modern, legacy):
        attempts.append(candidate)
        no_type = dict(candidate)
        no_type.pop("type", None)
        if no_type != candidate:
            attempts.append(no_type)
    return attempts


def _safe_add_parameter(node: Any, **kwargs: Any) -> None:
    last: Exception | None = None
    for attempt in _parameter_attempts(dict(kwargs)):
        try:
            node.add_parameter(Parameter(**attempt))
            return
        except Exception as exc:
            last = exc
    raise last or RuntimeError(f"Unable to add parameter {kwargs.get('name')}")


def _get_parameter_obj(node: Any, name: str) -> Any:
    try:
        getter = getattr(node, "get_parameter_by_name", None)
        if callable(getter):
            obj = getter(name)
            if obj is not None:
                return obj
    except Exception as exc:
        _diagnostic_exception(f"Parameter lookup failed for {name}", exc)
    return getattr(node, "parameters", {}).get(name)


def _get_parameter_raw(node: Any, name: str) -> Any:
    try:
        return node.get_parameter_value(name)
    except Exception:
        parameter = _get_parameter_obj(node, name)
        return getattr(parameter, "default_value", None)


def _set_parameter_value(node: Any, name: str, value: Any) -> None:
    try:
        setter = getattr(node, "set_parameter_value", None)
        if callable(setter):
            setter(name, value)
            return
    except Exception as exc:
        _diagnostic_exception(f"Runtime parameter write failed for {name}; using compatibility fallback", exc)
    parameter = _get_parameter_obj(node, name)
    if parameter is None:
        return
    for attr in ("default_value", "value"):
        try:
            setattr(parameter, attr, value)
        except Exception as exc:
            _diagnostic_exception(f"Compatibility parameter write failed for {name}.{attr}", exc)


def _clean_string(value: Any) -> str:
    return str(value or "").strip()


def _verbatim_text(value: Any) -> str:
    """Return authored text without trimming, splitting, or deduplication."""

    if value is None:
        return ""
    return value if isinstance(value, str) else str(value)


def _media_basename(text: str) -> str:
    # Keep literal '#' in local folders and file names. A drive letter is
    # not a URL scheme, even when the picker uses forward slashes.
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]+:/", text):
        text = text.split("?", 1)[0].split("#", 1)[0]
    return text.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


def _video_file_stem(value: Any) -> str:
    """Return only a video's file name without its path or final extension."""
    text = _clean_string(value)
    if not text:
        return ""
    filename = _media_basename(text)
    if not filename:
        return text
    stem = Path(filename).stem
    return stem or filename


def _public_single_line(value: Any, max_chars: int = MAX_PUBLIC_PROMPT_FIELD_CHARS) -> str:
    """Normalize untrusted public Prompt text to one bounded, control-free line."""
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()

    def replace_local_path(match: re.Match[str]) -> str:
        raw = match.group(0).strip().replace("\\", "/").rstrip("/")
        filename = raw.rsplit("/", 1)[-1].strip(" \t\"'")
        return filename or "[local path]"

    text = _PUBLIC_WINDOWS_PATH_PATTERN.sub(replace_local_path, text)
    return text[: max(0, int(max_chars))].rstrip()


def _public_path_basename(value: Any, fallback: str, *, strip_extension: bool) -> str:
    """Return a safe display label without publishing a local or remote path."""
    text = _public_single_line(value, MAX_PUBLIC_PROMPT_FIELD_CHARS)
    if not text:
        text = _public_single_line(fallback, MAX_PUBLIC_PROMPT_FIELD_CHARS)
    filename = _media_basename(text) or _public_single_line(
        fallback,
        MAX_PUBLIC_PROMPT_FIELD_CHARS,
    )
    if strip_extension:
        filename = Path(filename).stem or filename
    return _public_single_line(filename, MAX_PUBLIC_PROMPT_FIELD_CHARS)


def _normalize_image_taxonomy(item: Dict[str, Any]) -> tuple[str, str]:
    """Normalize image metadata without making Main/Sub an execution gate.

    An exact pair still receives its stable wire role.  Main Type by itself is
    deliberately broader metadata and remains publishable with an unclassified
    wire role.  Missing or stale Sub Type values never erase media identity,
    Target, bindings, or user-authored context.
    """

    main_type = _clean_string(item.get("image_main_type"))
    sub_type = _clean_string(item.get("image_sub_type"))
    item["image_main_type"] = main_type
    item["image_sub_type"] = sub_type
    item["surface_2d"] = main_type == "Character" and item.get("surface_2d") is True

    candidate_main_type = _clean_string(
        item.get("asset_image_main_type_candidate")
    )
    candidate_sub_type = _clean_string(
        item.get("asset_image_sub_type_candidate")
    )
    if candidate_main_type or candidate_sub_type:
        candidate_wire_pair = image_taxonomy_wire_pair(
            candidate_main_type,
            candidate_sub_type,
        )
        item["asset_image_main_type_candidate"] = candidate_main_type
        item["asset_image_sub_type_candidate"] = candidate_sub_type
        item["asset_source_type_candidate"] = (
            candidate_wire_pair[0]
            if candidate_wire_pair is not None
            else IMAGE_SOURCE_TYPE_LEGACY_UNCLASSIFIED
        )
        item["asset_scope_candidate"] = (
            candidate_wire_pair[1] if candidate_wire_pair is not None else ""
        )

    wire_pair = image_taxonomy_wire_pair(main_type, sub_type)
    if wire_pair is None:
        scope = ""
        item["source_type"] = IMAGE_SOURCE_TYPE_LEGACY_UNCLASSIFIED
        item["scope"] = scope
    else:
        source_type, scope = wire_pair
        item["source_type"] = source_type
        item["scope"] = scope

    # Target and custom instructions are authored data, not validity gates.
    # Normalize their representation but never infer, clear, or retarget them.
    item["owner"] = _clean_string(item.get("owner"))
    item["look_custom_instruction"] = _clean_string(
        item.get("look_custom_instruction")
    )
    item["custom_source_type"] = _clean_string(item.get("custom_source_type"))

    raw_colors = item.get("color_picks")
    colors = raw_colors if isinstance(raw_colors, (list, tuple)) else []
    # Empty values are structural slots created by the + control.  Keeping
    # those placeholders is what allows the user to fill bindings 2 and 3;
    # only invalid non-empty marker values are discarded.
    filtered = [_clean_string(value) for value in colors][:MAX_COLOR_PICKS]
    item["color_picks"] = filtered or [""]
    count = len(item["color_picks"])
    raw_scopes = (
        item.get("binding_scopes")
        if isinstance(item.get("binding_scopes"), (list, tuple))
        else []
    )
    raw_custom_scopes = (
        item.get("binding_custom_scopes")
        if isinstance(item.get("binding_custom_scopes"), (list, tuple))
        else []
    )
    item["binding_scopes"] = [
        _clean_string(raw_scopes[index]) if index < len(raw_scopes) else ""
        for index in range(count)
    ]
    item["binding_custom_scopes"] = [
        _clean_string(raw_custom_scopes[index])
        if index < len(raw_custom_scopes)
        else ""
        for index in range(count)
    ]
    return main_type, sub_type


def _json_dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _connected_source_fingerprint(payload: Any, connected: bool) -> str:
    """Identify one authoritative Picker/Image input generation.

    Prompt widget edits round-trip through the frontend without the Picker-only
    transport fields stored on video rows.  Reapplying an unchanged connected
    payload restores those fields, but that enrichment is not a new upstream
    generation and must not advance ``source_sync_revision``.  The connection
    bit is part of the identity so a real disconnect remains authoritative.
    """

    source = payload if connected and isinstance(payload, dict) else {}
    try:
        canonical = json.dumps(
            {"connected": bool(connected), "payload": source},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except Exception:
        canonical = repr((bool(connected), source))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _dashboard_without_route_clocks(state: Dict[str, Any]) -> Dict[str, Any]:
    """Compare display state without read-only exact-view publication clocks.

    Call only after full snapshot validation and equal source content proofs.
    Actual media, selection, authored fields and publisher identity remain in
    the comparison. Execution and persisted hydration validation are unchanged.
    """
    result = dict(state)
    for kind in ("image_asset", "picker"):
        source = state.get(kind)
        if not isinstance(source, dict) or not isinstance(source.get("shot_routing"), dict):
            continue
        result[kind] = dict(source, shot_routing={key: value
            for key, value in source["shot_routing"].items()
            if key not in ("generation", "metadata_sha256")})
        if kind == "image_asset":
            # Exact ImageAsset selection_id is derived from metadata_sha256.
            # The complete validated snapshot proof includes ordered UIDs.
            result[kind].pop("selection_id", None)
    return result


_UNSTRUCTURED_INPUT_KEY = "__hmb_unstructured_input__"
_SOURCE_INTENT_FALLBACKS_KEY = "source_intent_fallbacks"
_SOURCE_PARSE_DIAGNOSTIC_KIND = "parse_diagnostic"
_SOURCE_PARSE_DIAGNOSTIC_REASON = "invalid JSON connected input"
_SOURCE_PARSE_DIAGNOSTIC_ERROR_CODE = "invalid_json"
_LEGACY_SOURCE_PARSE_FAILURE_REASON = "readable non-JSON connected input"
_HMB_CONNECTED_SIGNATURE_PREFIX_CHARS = 4096
_HMB_CONNECTED_SIGNATURES = {
    PICKER_INPUT_PARAMETER_NAME: {
        "schema": frozenset({"hmb-prompt-library-picker-binding"}),
        "mode": frozenset({"maya", "blender"}),
    },
    IMAGE_ASSET_INPUT_PARAMETER_NAME: {
        "schema": frozenset({"hmb-image-asset-library-binding"}),
        "mode": frozenset({"image_asset"}),
    },
}
_JSON_STRING_FIELD_PATTERN = re.compile(
    r'(?:\A|[,{])\s*"(?P<key>schema|mode)"\s*:\s*"(?P<value>[^"\\]*)"'
)
_IMAGE_ASSET_PAYLOAD_KEYS = frozenset({
    "schema",
    "version",
    "mode",
    "project_id",
    "project_uid",
    "project_root",
    "selection_id",
    "ordered_images",
    "verified_assets",
    "selected_assets",
    "imported_images",
    "assets",
    "authority",
    # HMBImageAssetLibrary publishes these diagnostics alongside the resolved
    # ordered_images list.  They are transport metadata, not prompt intent.
    "media_resolution",
    "warnings",
})
_IMAGE_ASSET_IDENTITY_KEYS = frozenset({
    "project_id",
    "project_uid",
    "project_root",
    "selection_id",
    "ordered_images",
    "verified_assets",
    "selected_assets",
    "imported_images",
    "assets",
})
_IMAGE_ASSET_ROW_KEYS = frozenset({
    "selected",
    "verified_asset",
    "binding_mode",
    "order_key",
    "source_uid",
    "source_kind",
    "import_source_uid",
    "asset_library_id",
    "asset_key",
    "asset_id",
    "asset_project_uid",
    "image_name",
    "label",
    "path",
    "asset_path",
    "relative_path",
    "width",
    "height",
    "media_signature",
    "project_uid",
    "image_main_type",
    "image_sub_type",
    "source_type",
    "custom_source_type",
    "scope_candidate",
    "scope",
    "sub_type",
    "color_pick_candidates",
    "selection_order",
    "slot",
    "identity",
    "binding_capabilities",
})
_PICKER_PAYLOAD_KEYS = frozenset({
    "schema",
    "schema_version",
    "mode",
    "run_id",
    "scene_path",
    "scene_engine",
    "scene_fingerprint",
    "marker_catalog_version",
    "media_ready",
    "active_slot_count",
    "selected_video_count",
    "max_selected_videos",
    "selection_id",
    "ordered_video_uids",
    "catalog_video_count",
    "warnings",
    "videos",
    "video",
    "video_path",
    "video_slot",
    "camera",
    "markers",
    "frame_metadata",
    "frame_metadata_schema_version",
})
_PICKER_IDENTITY_KEYS = frozenset({
    "run_id",
    "scene_path",
    "scene_fingerprint",
    "media_ready",
    "active_slot_count",
    "selected_video_count",
    "max_selected_videos",
    "selection_id",
    "ordered_video_uids",
    "videos",
    "video",
    "video_path",
    "video_slot",
    "camera",
    "markers",
    "frame_metadata",
})
_PICKER_VIDEO_ROW_KEYS = frozenset({
    "video_uid",
    "source_uid",
    "selection_order",
    "order_key",
    "selected",
    "video_slot",
    "video_path",
    "local_video_path",
    "project_video_path",
    "camera",
    "markers",
    "fps",
    "start_frame",
    "end_frame",
    "frame_count",
    "duration_seconds",
    "timebase",
    "width",
    "height",
    "resolution",
    "available_color_picks",
    "frame_metadata",
    "run_id",
    "pair_run_id",
    "bundle_run_id",
    "media_kind",
    "generation_role",
    "video_role",
    "label",
    "source_type_hint",
    "control_role_hint",
    "depth_profile",
    "motion_guide_profile",
    "companion_of_video_slot",
    "source_video_slot",
    "companion_of_video_uid",
    "source_video_uid",
    "companion_video_uid",
    "depth_range_report",
    "motion_guide_report",
    "reference_capabilities",
    "frame_domain",
    "timing_cues",
    "conflict",
    "valid",
    "warnings",
})
_PICKER_MARKER_CONSUMED_KEYS = frozenset({
    "color",
    "asset_id",
    "subject_root",
    "video_slot",
    "video_uid",
    "source_uid",
    "selection_order",
    "order_key",
    "picker_order",
})
_PICKER_FRAME_METADATA_KEYS = frozenset({
    "video_slot",
    "video_uid",
    "source_uid",
    "bundle_run_id",
    "pair_run_id",
    "selection_order",
    "order_key",
    "fps",
    "start_frame",
    "end_frame",
    "frame_count",
    "duration_seconds",
    "timebase",
    "width",
    "height",
    "resolution",
    "available_color_picks",
    "conflict",
    "valid",
    "warnings",
})


def _readable_original(value: Any) -> str:
    """Return a stable readable representation without inventing structure."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    except Exception:
        try:
            return str(value).strip()
        except Exception:
            return ""


def _machine_port_hmb_signature(source: Any, value: Any) -> bool:
    """Recognize an HMB machine payload without parsing or retaining its body."""

    source_name = _clean_string(source)
    allowed = _HMB_CONNECTED_SIGNATURES.get(source_name)
    text = value if isinstance(value, str) else ""
    prefix = text[:_HMB_CONNECTED_SIGNATURE_PREFIX_CHARS]
    if not allowed or not prefix.startswith("{"):
        return False
    matched: set[str] = set()
    for match in _JSON_STRING_FIELD_PATTERN.finditer(prefix):
        key = match.group("key")
        if match.group("value") in allowed.get(key, frozenset()):
            matched.add(key)
    return matched == set(allowed)


def _known_hmb_connected_payload(source: Any, payload: Any) -> bool:
    source_name = _clean_string(source)
    allowed = _HMB_CONNECTED_SIGNATURES.get(source_name)
    if not allowed or not isinstance(payload, dict):
        return False
    return all(
        _clean_string(payload.get(key)) in values
        for key, values in allowed.items()
    )


def _json_error_offset(value: str) -> int:
    try:
        json.loads(value)
    except json.JSONDecodeError as exc:
        return max(-1, int(exc.pos))
    except Exception:
        return -1
    return -1


def _source_parse_diagnostic(
    source: Any,
    value: Any,
    *,
    error_offset: Any = None,
    require_hmb_signature: bool = True,
) -> Dict[str, Any] | None:
    text = value if isinstance(value, str) else _readable_original(value)
    source_name = _clean_string(source)
    if (
        not text
        or source_name not in _HMB_CONNECTED_SIGNATURES
        or (
            require_hmb_signature
            and not _machine_port_hmb_signature(source_name, text)
        )
    ):
        return None
    try:
        offset = int(error_offset)
    except Exception:
        offset = _json_error_offset(text)
    raw = text.encode("utf-8")
    return {
        "kind": _SOURCE_PARSE_DIAGNOSTIC_KIND,
        "source": source_name,
        "reason": _SOURCE_PARSE_DIAGNOSTIC_REASON,
        "error_code": _SOURCE_PARSE_DIAGNOSTIC_ERROR_CODE,
        "byte_length": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "error_offset": max(-1, offset),
    }


def _normalize_source_parse_diagnostic(value: Any) -> Dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    source = _clean_string(value.get("source"))
    if (
        value.get("kind") != _SOURCE_PARSE_DIAGNOSTIC_KIND
        or source not in _HMB_CONNECTED_SIGNATURES
        or _clean_string(value.get("error_code"))
        != _SOURCE_PARSE_DIAGNOSTIC_ERROR_CODE
    ):
        return None
    try:
        byte_length = max(0, int(value.get("byte_length")))
        error_offset = max(-1, int(value.get("error_offset")))
    except Exception:
        return None
    sha256 = _clean_string(value.get("sha256")).lower()
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        return None
    return {
        "kind": _SOURCE_PARSE_DIAGNOSTIC_KIND,
        "source": source,
        "reason": _SOURCE_PARSE_DIAGNOSTIC_REASON,
        "error_code": _SOURCE_PARSE_DIAGNOSTIC_ERROR_CODE,
        "byte_length": byte_length,
        "sha256": sha256,
        "error_offset": error_offset,
    }


def _source_intent_entry(source: Any, reason: Any, value: Any) -> Dict[str, str] | None:
    # Connected operator prose is ordinary user data, not a transport budget.
    # Preserve string bytes exactly; use trimming only to reject blank values.
    text = value if isinstance(value, str) else _readable_original(value)
    if not text or not text.strip():
        return None
    return {
        "source": _clean_string(source) or "CONNECTED_SOURCE",
        "reason": _clean_string(reason) or "readable unstructured input",
        "text": text,
    }


def _normalize_source_intent_fallbacks(value: Any) -> List[Dict[str, Any]]:
    raw_entries = value if isinstance(value, (list, tuple)) else [value]
    out: List[Dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    diagnostic_positions: Dict[str, int] = {}
    for raw in raw_entries:
        if isinstance(raw, dict):
            diagnostic = _normalize_source_parse_diagnostic(raw)
            if (
                diagnostic is None
                and raw.get("kind") == _SOURCE_PARSE_DIAGNOSTIC_KIND
            ):
                diagnostic = _source_parse_diagnostic(
                    raw.get("source"),
                    raw.get("text"),
                    error_offset=raw.get("error_offset"),
                )
                if diagnostic is None:
                    entry = _source_intent_entry(
                        raw.get("source"),
                        raw.get("reason"),
                        raw.get("text"),
                    )
                    if entry is not None:
                        signature = (
                            entry["source"],
                            entry["reason"],
                            entry["text"],
                        )
                        if signature not in seen:
                            seen.add(signature)
                            out.append(entry)
                    continue
            if diagnostic is None and (
                _clean_string(raw.get("reason"))
                == _LEGACY_SOURCE_PARSE_FAILURE_REASON
            ):
                diagnostic = _source_parse_diagnostic(
                    raw.get("source"),
                    raw.get("text"),
                )
            if diagnostic is not None:
                source = diagnostic["source"]
                position = diagnostic_positions.get(source)
                if position is None:
                    diagnostic_positions[source] = len(out)
                    out.append(diagnostic)
                else:
                    out[position] = diagnostic
                continue
            entry = _source_intent_entry(
                raw.get("source"),
                raw.get("reason"),
                raw.get("text"),
            )
        else:
            entry = _source_intent_entry("CONNECTED_SOURCE", "readable unstructured input", raw)
        if entry is None:
            continue
        signature = (entry["source"], entry["reason"], entry["text"])
        if signature in seen:
            continue
        seen.add(signature)
        out.append(entry)
    return out


def _prune_source_parse_diagnostic(state: Dict[str, Any], source: Any) -> None:
    source_name = _clean_string(source)
    state[_SOURCE_INTENT_FALLBACKS_KEY] = [
        entry
        for entry in _normalize_source_intent_fallbacks(
            state.get(_SOURCE_INTENT_FALLBACKS_KEY)
        )
        if not (
            entry.get("kind") == _SOURCE_PARSE_DIAGNOSTIC_KIND
            and entry.get("source") == source_name
        )
    ]


def _append_source_intent(
    state: Dict[str, Any],
    source: Any,
    reason: Any,
    value: Any,
) -> None:
    entries = _normalize_source_intent_fallbacks(
        state.get(_SOURCE_INTENT_FALLBACKS_KEY)
    )
    entry = _source_intent_entry(source, reason, value)
    if entry is not None:
        entries = _normalize_source_intent_fallbacks([*entries, entry])
    state[_SOURCE_INTENT_FALLBACKS_KEY] = entries


def _append_source_parse_diagnostic(
    state: Dict[str, Any], diagnostic: Any
) -> None:
    entry = _normalize_source_parse_diagnostic(diagnostic)
    if entry is None:
        return
    state[_SOURCE_INTENT_FALLBACKS_KEY] = _normalize_source_intent_fallbacks(
        [
            *_normalize_source_intent_fallbacks(
                state.get(_SOURCE_INTENT_FALLBACKS_KEY)
            ),
            entry,
        ]
    )


def _append_unconsumed_connected_fields(
    state: Dict[str, Any],
    source: str,
    payload: Dict[str, Any],
    consumed_keys: frozenset[str],
) -> None:
    """Preserve every readable field that a known HMB schema does not consume."""

    extras = {
        key: value
        for key, value in payload.items()
        if key not in consumed_keys and key != _UNSTRUCTURED_INPUT_KEY
    }
    if extras:
        _append_source_intent(
            state,
            source,
            "additional connected fields retained as ordinary user intent",
            extras,
        )


def _append_unconsumed_connected_rows(
    state: Dict[str, Any],
    source: str,
    rows: Any,
    consumed_keys: frozenset[str],
    row_label: str,
    limit: int,
) -> None:
    """Preserve readable extension fields nested inside structured rows."""

    if not isinstance(rows, (list, tuple)):
        return
    for index, row in enumerate(rows[: max(0, int(limit))], start=1):
        if not isinstance(row, dict):
            continue
        extras = {
            key: value
            for key, value in row.items()
            if key not in consumed_keys
        }
        if extras:
            _append_source_intent(
                state,
                source,
                f"{row_label} {index} additional fields retained as ordinary user intent",
                extras,
            )


def _unstructured_payload_entries(payload: Any) -> List[Dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    return _normalize_source_intent_fallbacks(payload.get(_UNSTRUCTURED_INPUT_KEY))


_TIMING_CUE_PHASES = frozenset({"point", "onset", "peak", "falloff", "end"})
_LOCAL_POINT_UNITS = frozenset({
    "scene_unit", "millimeter", "centimeter", "meter", "inch", "foot"
})
_LOCAL_POINT_UNIT_ALIASES = {
    "scene_unit": "scene_unit",
    "scene unit": "scene_unit",
    "mm": "millimeter",
    "millimeter": "millimeter",
    "millimeters": "millimeter",
    "cm": "centimeter",
    "centimeter": "centimeter",
    "centimeters": "centimeter",
    "m": "meter",
    "meter": "meter",
    "meters": "meter",
    "in": "inch",
    "inch": "inch",
    "inches": "inch",
    "ft": "foot",
    "foot": "foot",
    "feet": "foot",
}
_MAX_TIMING_CUES_PER_VIDEO = 256


def _strict_int(value: Any) -> int | None:
    """Return an exact integer without coercing arbitrary transport text."""

    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _normalize_video_reference_capabilities(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict) or not value:
        return {}
    version = _strict_int(value.get("version"))
    identity_fields = value.get("marker_instance_identity_fields")
    return {
        "schema": _clean_string(value.get("schema")),
        "version": version,
        "frame_addressable": value.get("frame_addressable")
        if isinstance(value.get("frame_addressable"), bool)
        else None,
        "exact_emitter_cues": value.get("exact_emitter_cues")
        if isinstance(value.get("exact_emitter_cues"), bool)
        else None,
        "image_source_frame_ranges": value.get("image_source_frame_ranges")
        if isinstance(value.get("image_source_frame_ranges"), bool)
        else None,
        "marker_instance_identity_fields": [
            _clean_string(field)
            for field in identity_fields
            if _clean_string(field)
        ][:4]
        if isinstance(identity_fields, (list, tuple))
        else [],
    }


def _normalize_video_frame_domain(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict) or not value:
        return {}
    return {
        "schema": _clean_string(value.get("schema")),
        "version": _strict_int(value.get("version")),
        "timebase": _clean_string(value.get("timebase")),
        "start_frame": _strict_int(value.get("start_frame")),
        "end_frame": _strict_int(value.get("end_frame")),
        "frame_count": _strict_int(value.get("frame_count")),
        "range_addressable": value.get("range_addressable")
        if isinstance(value.get("range_addressable"), bool)
        else None,
    }


def _normalize_emitter(value: Any) -> Dict[str, str]:
    raw = value if isinstance(value, dict) else {}
    return {
        key: _clean_string(raw.get(key))
        for key in (
            "marker_color", "asset_id", "subject_root", "maya_uuid", "full_dag_path"
        )
        if _clean_string(raw.get(key))
    }


def _normalize_local_point(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    kind = _clean_string(value.get("kind")).casefold()
    if kind == "locator":
        locator_id = _clean_string(value.get("locator_id"))[:MAX_IDENTIFIER_CHARS]
        locator_path = _clean_string(value.get("locator_path"))[:MAX_DESCRIPTION_CHARS]
        if not locator_id and not locator_path:
            return {}
        return {
            "kind": "locator",
            "locator_id": locator_id,
            "locator_path": locator_path,
        }
    if kind == "coordinates":
        space = _clean_string(value.get("space")).casefold()
        raw_unit = _clean_string(value.get("unit")).casefold()
        unit = _LOCAL_POINT_UNIT_ALIASES.get(raw_unit, "")
        xyz = value.get("xyz")
        if (
            space not in {"local", "object"}
            or unit not in _LOCAL_POINT_UNITS
            or not isinstance(xyz, (list, tuple))
            or len(xyz) != 3
            or any(
                isinstance(component, bool)
                or not isinstance(component, (int, float))
                or not math.isfinite(float(component))
                for component in xyz
            )
        ):
            return {}
        return {
            "kind": "coordinates",
            "space": space,
            "unit": unit,
            "xyz": [float(component) for component in xyz],
        }
    return {}


def _normalize_video_timing_cues(value: Any) -> List[Dict[str, Any]]:
    if not isinstance(value, (list, tuple)):
        return []
    out: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for raw in value[:_MAX_TIMING_CUES_PER_VIDEO]:
        if not isinstance(raw, dict):
            continue
        emitter = _normalize_emitter(raw.get("emitter"))
        local_point = _normalize_local_point(raw.get("local_point"))
        cue = {
            "schema": _clean_string(raw.get("schema")),
            "version": _strict_int(raw.get("version")),
            "cue_id": _clean_string(raw.get("cue_id"))[:MAX_IDENTIFIER_CHARS],
            "cue_type": _clean_string(raw.get("cue_type")),
            "cue_phase": _clean_string(raw.get("cue_phase")).casefold(),
            "frame": _strict_int(raw.get("frame")),
            "emitter": emitter,
            "local_point": local_point,
        }
        description = _clean_string(raw.get("description"))
        if description:
            cue["description"] = description[:MAX_DESCRIPTION_CHARS]
        signature = json.dumps(
            cue,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        if signature in seen:
            continue
        seen.add(signature)
        out.append(cue)

    # Picker-authored IDs identify a cue only when they are unique.  If two
    # distinct valid cues reuse one supplied ID, suffix every member with its
    # content signature.  The result is stable across Picker row reordering and
    # stays within the same 256-character public identifier bound.
    cue_id_counts: Dict[str, int] = {}
    for cue in out:
        cue_id = _clean_string(cue.get("cue_id"))
        cue_id_counts[cue_id] = cue_id_counts.get(cue_id, 0) + 1
    for cue in out:
        cue_id = _clean_string(cue.get("cue_id"))
        if not cue_id or cue_id_counts.get(cue_id, 0) < 2:
            continue
        content = {
            key: nested
            for key, nested in cue.items()
            if key != "cue_id"
        }
        digest = hashlib.sha256(
            json.dumps(
                content,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        prefix = cue_id[: MAX_IDENTIFIER_CHARS - len(digest) - 1]
        cue["cue_id"] = f"{prefix}-{digest}"
    return out


def _is_retired_analysis_pick(value: Any) -> bool:
    """Ignore stale Prompt widget commands without overwriting authored state."""
    schema = "hmb-prompt-analysis-pick"
    if isinstance(value, str) and schema in value:
        value = _parse_state(value)
    return isinstance(value, dict) and value.get("schema") == schema


def _parse_state(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value) if value.strip() else {}
            if isinstance(parsed, dict):
                return parsed
            entry = _source_intent_entry(
                WIDGET_PARAMETER_NAME,
                "readable non-object dashboard state",
                parsed,
            )
            return {_SOURCE_INTENT_FALLBACKS_KEY: [entry] if entry else []}
        except Exception:
            entry = _source_intent_entry(
                WIDGET_PARAMETER_NAME,
                "readable non-JSON dashboard state",
                value,
            )
            return {_SOURCE_INTENT_FALLBACKS_KEY: [entry] if entry else []}
    entry = _source_intent_entry(
        WIDGET_PARAMETER_NAME,
        "readable non-object dashboard state",
        value,
    )
    return {_SOURCE_INTENT_FALLBACKS_KEY: [entry] if entry else []}


def _prompt_write_reader() -> Callable[[Any], Dict[str, Any]]:
    """Share read-only JSON inputs only within one synchronous widget write."""
    documents: dict[str, Dict[str, Any]] = {}

    def read(value: Any) -> Dict[str, Any]:
        # Mutable caller objects keep their original copy/ownership rules.
        # A merged or filtered wire must match in full, including dormant Shots.
        if type(value) is not str:
            return _parse_state(value)
        if value not in documents:
            documents[value] = _parse_state(value)
        return documents[value]

    return read


def _slot_name(prefix: str, index: int) -> str:
    return f"{prefix}_{index:02d}"


def _image_taxonomy_payload() -> Dict[str, Any]:
    return image_taxonomy_payload()


def _default_image_item(slot: int) -> Dict[str, Any]:
    return {
        "slot": slot,
        "token": f"@image{slot}",
        "name": _slot_name("IMAGE", slot),
        "present": False,
        "label": "",
        "asset_id": "",
        "asset_path": "",
        "asset_library_id": "",
        "asset_source_uid": "",
        "asset_project_uid": "",
        "asset_selection_order": 0,
        "asset_image_main_type_candidate": "",
        "asset_image_sub_type_candidate": "",
        "asset_source_type_candidate": "",
        "asset_scope_candidate": "",
        "asset_color_pick_candidates": [],
        "asset_default_target": "",
        "asset_managed": False,
        "asset_verified": False,
        "asset_source_kind": "",
        "image_main_type": IMAGE_MAIN_TYPE_UNCLASSIFIED,
        "image_sub_type": "",
        "source_type": "Role Required / Select Source Type",
        "custom_source_type": "",
        "owner": "",
        # Used only when a lighting-bearing Look subtype selects the reserved
        # Custom scope mode. It is never interpreted as an image Target ID.
        "look_custom_instruction": "",
        "surface_2d": False,
        "scope": "",
        "binding_scopes": [""],
        "binding_custom_scopes": [""],
        "binding_video_slots": [1],
        "color_picks": [""],
        "marker_video": 1,
        "preview_marker": "",
        "picker_auto_color": "",
        "picker_auto_video": 0,
        "picker_auto_source": "",
        # Prompt-owned, per-image Range draft.  It deliberately contains no
        # Picker/video/color address: source synchronization may change those
        # transport details without changing the user's temporal instruction.
        "frame_range_intent": {
            "version": 1,
            "enabled": False,
            "start_frame": None,
            "end_frame": None,
            "ranges": [],
            "selected_index": -1,
        },
        # Compatibility projection fields. Existing addressed entries remain
        # authored data; ``frame_range_intent`` supplies only the current UI
        # projection and must not erase other accepted addresses.
        "frame_range_enabled": False,
        "frame_range_color_index": 0,
        "frame_range_bindings": {},
        "frame_range_binding": None,
        "frame_range_selected_index": -1,
        "manual": True,
    }


def _default_video_item(slot: int) -> Dict[str, Any]:
    return {
        "slot": slot,
        "token": f"@video{slot}",
        "name": _slot_name("VIDEO", slot),
        # ``video_uid`` is the durable Picker-library identity. ``slot`` and
        # ``token`` are deliberately transient generator addresses derived
        # from the current selection order.
        "video_uid": "",
        "source_uid": "",
        "selection_order": 0,
        "order_key": "",
        "picker_managed": False,
        "present": False,
        "label": "",
        "video_main_type": "Select Video Main Type",
        "video_sub_type": "",
        "source_type": "Role Required / Select Video Type",
        "custom_source_type": "",
        "control_role": "",
        "custom_control_role": "",
        "keep_out": "",
        "picker_auto_label": "",
        "picker_auto_video_main_type": "",
        "picker_auto_video_sub_type": "",
        "picker_auto_depth": {},
        "picker_auto_motion_guide": {},
        "picker_motion_guide_summary": {},
        # Picker-authored transport facts. They do not change any dashboard
        # control; they make FX/Timing frame addresses machine-verifiable.
        "reference_capabilities": {},
        "frame_domain": {},
        "timing_cues": [],
        # Stable companion provenance.  These fields describe the Picker
        # relationship; ``slot`` remains only the current transient address.
        "picker_companion_kind": "",
        "picker_companion_source_slot": -1,
        "picker_companion_source_uid": "",
        "picker_companion_validated": False,
        "manual": slot == 1,
        "video_main_type_choices": VIDEO_MAIN_TYPE_CHOICES,
        "video_sub_type_choices": VIDEO_SUB_TYPE_CHOICES,
        "source_type_choices": VIDEO_SOURCE_TYPE_CHOICES,
        "control_role_choices": VIDEO_CONTROL_ROLE_CHOICES,
    }


def _default_widget_state() -> Dict[str, Any]:
    return {
        "schema": STATE_SCHEMA,
        "mode": MODE_NAME,
        SOURCE_SYNC_REVISION_KEY: 0,
        UI_EDIT_REVISION_KEY: 0,
        "image_taxonomy": _image_taxonomy_payload(),
        # This is the only durable Prompt-side shot selection.  The upstream
        # catalog and its media stay on the graph-connected Image Asset node.
        "shot": {
            "shot_uuid": "",
            "channel_uuid": "",
            "name": "Only",
            "number": 1,
            "selected_source_uids": [],
        },
        "images": [_default_image_item(slot) for slot in range(1, 5)],
        "videos": [_default_video_item(1)],
        "text": dict(TEXT_FIELD_DEFAULTS),
        "sound_sources": [],
        "sound_overlays": {},
        "sound_direction": "",
        "sound_connection": {},
        _SOURCE_INTENT_FALLBACKS_KEY: [],
        "ui": {
            "group_heights": {},
            "textarea_heights": {},
            "resize_mode": UI_RESIZE_MODE,
            "header_layout_version": UI_HEADER_LAYOUT_VERSION,
            "language": "ko",
        },
        "picker": {
            "enabled": False,
            "awaiting_data": False,
            "run_id": "",
            "selection_id": "",
            "selected_video_count": 0,
            "ordered_video_uids": [],
            "order_managed": False,
            "dormant_video_rows": [],
            "dormant_manual_rows": [],
            MANUAL_VIDEO_CONTEXT_KEY: {},
            "slot_suppressions": {},
            "scene": "",
            "video_path": "",
            "camera": "",
            "markers": [],
            "frame_metadata": [],
            "matched_images": 0,
            "shot_catalog": [],
            "shot_routing": {},
        },
        "image_asset": {
            "enabled": False,
            "project_id": "",
            "project_uid": "",
            "project_root": "",
            "selection_id": "",
            "selected_assets": 0,
            "verified_assets": 0,
            "imported_images": 0,
            "ordered_source_uids": [],
            "order_managed": False,
            # IMAGE_ASSET_IN temporarily owns the visible @image slots.  Keep
            # native rows outside that slot namespace so they can return
            # byte-for-byte (apart from slot numbering) when the edge is
            # removed.  Upstream-owned rows use a separate source_uid cache so
            # deselect/reselect restores Target, Role, Color Pick, and Range.
            "dormant_manual_rows": [],
            "dormant_asset_rows": [],
            # Read-only transport projection used to render the five remote
            # shot choices. It is rebuilt from the connected source snapshot;
            # no media is serialized into HMB_UI_STATE.
            "shot_catalog": [],
            "shot_catalog_routing": {},
            "shot_routing": {},
        },
        "status": {
            "active_images": 0,
            "active_videos": 0,
            "visible_image_slots": 4,
            "visible_video_slots": 1,
            "max_images": MAX_IMAGES,
            "max_videos": MAX_VIDEOS,
        },
    }


def _normalize_color_picks(value: Any) -> List[str]:
    if isinstance(value, list):
        raw = []
        for item in value[:MAX_COLOR_PICKS]:
            if isinstance(item, dict):
                raw.append(item.get("color") or item.get("value") or item.get("name") or "")
            else:
                raw.append(item)
    elif isinstance(value, str):
        raw = re.split(r"[,+/]", value)[:MAX_COLOR_PICKS]
    else:
        raw = []
    out: List[str] = []
    for item in raw:
        color = _clean_string(item)
        # Known colors drive the standard picker UI, but a readable custom
        # marker is still user intent and remains directly usable.
        out.append(color)
    if not out:
        out.append("")
    return out[:MAX_COLOR_PICKS]


def _normalize_binding_scopes(value: Any, fallback_scope: Any = "", count: int = 1) -> List[str]:
    if isinstance(value, list):
        raw = list(value[:MAX_COLOR_PICKS])
    elif isinstance(value, tuple):
        raw = list(value[:MAX_COLOR_PICKS])
    elif isinstance(value, str) and value.strip():
        raw = [value]
    else:
        raw = []

    fallback = _clean_string(fallback_scope)
    target_count = max(1, min(MAX_COLOR_PICKS, int(count or len(raw) or 1)))
    if not raw and fallback:
        raw = [fallback]

    out: List[str] = []
    for item in raw[:target_count]:
        scope = _clean_string(item)
        out.append(scope)
    while len(out) < target_count:
        out.append("")
    return out[:MAX_COLOR_PICKS]


def _normalize_parallel_text_list(value: Any, count: int, max_count: int) -> List[str]:
    if isinstance(value, list):
        raw = list(value[:max_count])
    elif isinstance(value, tuple):
        raw = list(value[:max_count])
    elif isinstance(value, str) and value.strip():
        raw = [value]
    else:
        raw = []
    target_count = max(1, min(max_count, int(count or len(raw) or 1)))
    out = [_clean_string(item) for item in raw[:target_count]]
    while len(out) < target_count:
        out.append("")
    return out[:max_count]


def _normalize_binding_video_slots(value: Any, fallback: Any, count: int, video_count: int = MAX_VIDEOS) -> List[int]:
    if isinstance(value, list):
        raw = list(value[:MAX_COLOR_PICKS])
    elif isinstance(value, tuple):
        raw = list(value[:MAX_COLOR_PICKS])
    elif value not in (None, ""):
        raw = [value]
    else:
        raw = []
    target_count = max(1, min(MAX_COLOR_PICKS, int(count or len(raw) or 1)))
    out = [_normalize_marker_video(item, video_count) for item in raw[:target_count]]
    if not out:
        out.append(_normalize_marker_video(fallback, video_count))
    while len(out) < target_count:
        out.append(out[-1])
    return out[:MAX_COLOR_PICKS]


def _video_slot_number(value: Any, video_count: int = MAX_VIDEOS) -> int:
    text = _clean_string(value)
    match = re.search(r"(?:@?video)?\s*(\d+)", text, re.IGNORECASE)
    return _normalize_marker_video(match.group(1) if match else value, video_count)


def _frame_binding_key(video_slot: Any, color_pick: Any) -> str:
    slot = _video_slot_number(video_slot, MAX_VIDEOS)
    color = _clean_string(color_pick)
    return f"@video{slot}::{color}"


def _normalize_frame_ranges(value: Any) -> List[Dict[str, int]]:
    raw_ranges = value if isinstance(value, list) else []
    ranges: List[Dict[str, int]] = []
    for raw in raw_ranges[:MAX_FRAME_RANGES_PER_BINDING]:
        if not isinstance(raw, dict):
            continue
        start = _optional_frame_number(raw.get("start"))
        end = _optional_frame_number(raw.get("end"))
        if start is None or end is None:
            continue
        ranges.append({"start": start, "end": end})
    return ranges[:MAX_FRAME_RANGES_PER_BINDING]


def _optional_frame_number(value: Any) -> int | None:
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        number = float(value)
        if not math.isfinite(number):
            return None
        if not MIN_MANUAL_FRAME_NUMBER <= number <= MAX_MANUAL_FRAME_NUMBER:
            return None
        # Match JavaScript Math.round used by the widget (ties move toward
        # positive infinity) instead of Python's bankers-rounding semantics.
        rounded = math.floor(number + 0.5)
        if not MIN_MANUAL_FRAME_NUMBER <= rounded <= MAX_MANUAL_FRAME_NUMBER:
            return None
        return rounded
    except Exception:
        return None


def _normalize_frame_range_bindings(value: Any, legacy_binding: Any = None) -> Dict[str, Dict[str, Any]]:
    raw_map = value if isinstance(value, dict) else {}
    candidates: List[tuple[Any, Any]] = []
    if isinstance(legacy_binding, dict):
        candidates.append(("", legacy_binding))
    candidates.extend(raw_map.items())
    out: Dict[str, Dict[str, Any]] = {}
    for raw_key, raw in candidates:
        if not isinstance(raw, dict):
            continue
        slot = _video_slot_number(
            raw.get("video_slot")
            or raw.get("video")
            or str(raw_key).split("::", 1)[0],
            MAX_VIDEOS,
        )
        color = _clean_string(
            raw.get("color_pick")
            or raw.get("color")
            or (
                str(raw_key).split("::", 1)[1]
                if "::" in str(raw_key)
                else ""
            )
        )
        key = _frame_binding_key(slot, color)
        previous = out.get(key) if isinstance(out.get(key), dict) else {}
        has_start = "start_frame" in raw or "manual_start_frame" in raw
        has_end = "end_frame" in raw or "manual_end_frame" in raw
        normalized_binding = {
            "video_slot": f"@video{slot}",
            "color_pick": color,
            "origin": _clean_string(raw.get("origin")) or "manual",
            "start_frame": (
                _optional_frame_number(
                    raw.get("start_frame")
                    if "start_frame" in raw
                    else raw.get("manual_start_frame")
                )
                if has_start
                else _optional_frame_number(previous.get("start_frame"))
            ),
            "end_frame": (
                _optional_frame_number(
                    raw.get("end_frame")
                    if "end_frame" in raw
                    else raw.get("manual_end_frame")
                )
                if has_end
                else _optional_frame_number(previous.get("end_frame"))
            ),
            "ranges": _normalize_frame_ranges(raw.get("ranges")),
        }
        if "enabled" in raw or "enabled" in previous:
            normalized_binding["enabled"] = (
                raw.get("enabled") is True
                if "enabled" in raw
                else previous.get("enabled") is True
            )
        index = raw.get("picker_binding_index")
        if type(index) is int and 0 <= index < MAX_COLOR_PICKS:
            normalized_binding["picker_binding_index"] = index
        out[key] = normalized_binding
    return out


_PICKER_FRAME_RANGE_ORIGINS = frozenset({
    "picker",
    "picker_auto",
    "picker-authored",
})


def _default_frame_range_intent() -> Dict[str, Any]:
    return {
        "version": 1,
        "enabled": False,
        "start_frame": None,
        "end_frame": None,
        "ranges": [],
        "selected_index": -1,
    }


def _normalize_frame_range_intent(value: Any) -> Dict[str, Any]:
    """Normalize the Prompt-owned temporal draft without source context."""

    if not isinstance(value, dict):
        return _default_frame_range_intent()
    ranges = _normalize_frame_ranges(value.get("ranges"))
    enabled = value.get("enabled") is True
    try:
        raw_selected_index = value.get("selected_index")
        if isinstance(raw_selected_index, bool):
            raise ValueError("boolean selected_index")
        selected_index = int(raw_selected_index)
    except Exception:
        selected_index = -1
    if not ranges or selected_index < 0 or selected_index >= len(ranges):
        selected_index = -1
    return {
        "version": 1,
        "enabled": enabled,
        "start_frame": _optional_frame_number(value.get("start_frame")),
        "end_frame": _optional_frame_number(value.get("end_frame")),
        "ranges": ranges,
        "selected_index": selected_index,
    }


def _manual_legacy_frame_binding(value: Any) -> Dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    origin = _clean_string(value.get("origin")).casefold()
    if origin in _PICKER_FRAME_RANGE_ORIGINS:
        return None
    return dict(value)


def _legacy_frame_range_binding_for_migration(
    item: Dict[str, Any],
) -> Dict[str, Any] | None:
    """Select one legacy manual draft deterministically for one-time migration."""

    current = _manual_legacy_frame_binding(item.get("frame_range_binding"))
    if current is not None:
        return current

    bindings = _normalize_frame_range_bindings(item.get("frame_range_bindings"))
    picks = _normalize_color_picks(item.get("color_picks"))
    try:
        color_index = int(item.get("frame_range_color_index") or 0)
    except Exception:
        color_index = 0
    color_index = max(0, min(len(picks) - 1, color_index))
    slots = _normalize_binding_video_slots(
        item.get("binding_video_slots"),
        item.get("marker_video") or 1,
        len(picks),
        MAX_VIDEOS,
    )
    current_key = _frame_binding_key(
        slots[color_index],
        picks[color_index] if picks else "",
    )
    current = _manual_legacy_frame_binding(bindings.get(current_key))
    if current is not None:
        return current
    for key in sorted(bindings):
        candidate = _manual_legacy_frame_binding(bindings.get(key))
        if candidate is not None:
            return candidate
    return None


def _migrate_legacy_frame_range_intent(item: Dict[str, Any]) -> Dict[str, Any]:
    """Import legacy manual intent once; Picker-authored drafts stay source data."""

    binding = _legacy_frame_range_binding_for_migration(item)
    ranges = _normalize_frame_ranges(binding.get("ranges")) if binding else []
    start = _optional_frame_number(binding.get("start_frame")) if binding else None
    end = _optional_frame_number(binding.get("end_frame")) if binding else None
    if ranges:
        if start is None:
            start = min(frame_range["start"] for frame_range in ranges)
        if end is None:
            end = max(frame_range["end"] for frame_range in ranges)
    try:
        raw_selected_index = item.get("frame_range_selected_index")
        if isinstance(raw_selected_index, bool):
            raise ValueError("boolean frame_range_selected_index")
        selected_index = int(raw_selected_index)
    except Exception:
        selected_index = -1
    return _normalize_frame_range_intent({
        "version": 1,
        "enabled": bool(
            item.get("frame_range_enabled")
            or (binding and binding.get("enabled") is True)
        ),
        "start_frame": start,
        "end_frame": end,
        "ranges": ranges,
        "selected_index": selected_index,
    })


def _canonical_frame_range_intent(item: Dict[str, Any]) -> Dict[str, Any]:
    # Presence is the migration sentinel.  Even an empty/disabled canonical
    # object wins forever, preventing old Picker records from being re-imported.
    if "frame_range_intent" in item:
        return _normalize_frame_range_intent(item.get("frame_range_intent"))
    return _migrate_legacy_frame_range_intent(item)


def _release_picker_auto_frame_binding(
    item: Dict[str, Any], video_slot: Any, color_pick: Any
) -> bool:
    """Release a Picker-authored range while retaining every manual range."""
    bindings = _normalize_frame_range_bindings(
        item.get("frame_range_bindings"),
        item.get("frame_range_binding"),
    )
    key = _frame_binding_key(video_slot, color_pick)
    binding = bindings.get(key)
    origin = _clean_string(binding.get("origin")).casefold() if isinstance(binding, dict) else ""
    if origin not in {"picker", "picker_auto", "picker-authored"}:
        return False
    bindings.pop(key, None)
    item["frame_range_bindings"] = bindings
    current = item.get("frame_range_binding")
    if isinstance(current, dict):
        current_key = _frame_binding_key(
            current.get("video_slot") or current.get("video"),
            current.get("color_pick") or current.get("color"),
        )
        if current_key == key:
            item["frame_range_binding"] = None
    return True


def _normalize_frame_metadata(value: Any) -> List[Dict[str, Any]]:
    raw_items = value if isinstance(value, list) else []
    by_slot: Dict[int, Dict[str, Any]] = {}
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        slot = _video_slot_number(raw.get("video_slot") or raw.get("video"), MAX_VIDEOS)
        try:
            fps = float(raw.get("fps") or 0.0)
        except Exception:
            fps = 0.0
        try:
            start_frame = int(round(float(raw.get("start_frame"))))
            end_frame = int(round(float(raw.get("end_frame"))))
            frame_count = int(round(float(raw.get("frame_count") or 0)))
        except Exception:
            start_frame = 0
            end_frame = -1
            frame_count = 0
        try:
            duration_seconds = float(raw.get("duration_seconds") or 0.0)
        except Exception:
            duration_seconds = 0.0
        resolution = (
            raw.get("resolution")
            if isinstance(raw.get("resolution"), dict)
            else {}
        )
        try:
            width = max(
                0,
                int(round(float(raw.get("width") or resolution.get("width") or 0))),
            )
        except Exception:
            width = 0
        try:
            height = max(
                0,
                int(round(float(raw.get("height") or resolution.get("height") or 0))),
            )
        except Exception:
            height = 0
        warnings = [
            _clean_string(item)
            for item in raw.get("warnings", [])
            if _clean_string(item)
        ] if isinstance(raw.get("warnings"), list) else []
        colors: List[str] = []
        for color_value in raw.get("available_color_picks", []) if isinstance(raw.get("available_color_picks"), list) else []:
            color = _clean_string(color_value)
            if color and color not in colors:
                colors.append(color)
        range_count = end_frame - start_frame + 1 if end_frame >= start_frame else 0
        conflict = bool(raw.get("conflict")) or bool(
            frame_count > 0 and range_count > 0 and frame_count != range_count
        )
        if conflict and not warnings:
            warnings.append(
                f"Frame count {frame_count} does not match display range "
                f"{start_frame}–{end_frame} ({range_count} frames)."
            )
        structurally_valid = (
            fps > 0
            and frame_count > 0
            and end_frame >= start_frame
        )
        declared_valid = raw.get("valid")
        metadata_valid = (
            structurally_valid
            if declared_valid in (None, "")
            else bool(declared_valid)
        )
        by_slot[slot] = {
            "video_slot": f"@video{slot}",
            "video_uid": _clean_string(raw.get("video_uid") or raw.get("source_uid")),
            "source_uid": _clean_string(raw.get("video_uid") or raw.get("source_uid")),
            "bundle_run_id": _clean_string(raw.get("bundle_run_id")),
            "pair_run_id": _clean_string(raw.get("pair_run_id")),
            "selection_order": slot,
            "order_key": _clean_string(raw.get("order_key"))
            or _clean_string(raw.get("video_uid") or raw.get("source_uid")),
            "fps": fps,
            "start_frame": start_frame,
            "end_frame": end_frame,
            "frame_count": frame_count,
            "duration_seconds": duration_seconds,
            "timebase": _clean_string(raw.get("timebase")),
            "width": width,
            "height": height,
            "resolution": {"width": width, "height": height},
            "available_color_picks": colors,
            "origin": _clean_string(raw.get("origin")),
            "conflict": conflict,
            "valid": metadata_valid and structurally_valid and not conflict,
            "warnings": warnings,
        }
    return [by_slot[slot] for slot in sorted(by_slot)]


def _has_range_draft(intent: Dict[str, Any]) -> bool:
    return bool(intent["enabled"] or intent["ranges"]
                or intent["start_frame"] is not None or intent["end_frame"] is not None)


def _move_picker_range(item: Dict[str, Any], slot: int, color: str, index: int | None = None) -> None:
    """Follow a replaced auto-pick without retargeting independent manual ranges."""
    if not slot or (not color and index is None):
        return
    bindings = item["frame_range_bindings"]
    old_key = _frame_binding_key(slot, color)
    if old_key not in bindings:
        return
    pairs = list(zip(item["binding_video_slots"], item["color_picks"]))
    if (slot, color) in pairs:
        return
    if index is None:
        # Local edit. Only follow an unambiguous replacement on this video.
        candidates = [i for i, (v, _) in enumerate(pairs) if v == slot]
        if len(candidates) > 1:
            candidates = [i for i in candidates if _frame_binding_key(*pairs[i]) not in bindings]
        if len(candidates) != 1:
            return
        index = candidates[0]
    video, pick = pairs[index]
    key = _frame_binding_key(video, pick)
    old = bindings.pop(old_key)
    current = item.get("frame_range_binding")
    if isinstance(current, dict) and _frame_binding_key(current.get("video_slot"), current.get("color_pick")) == old_key:
        item["frame_range_binding"] = None
    # Keep the edited index even when an upstream refresh clears the swatch.
    # The current draft is projected separately after this move.
    if _manual_legacy_frame_binding(old):
        bindings.setdefault(key, {**old, "video_slot": f"@video{video}", "color_pick": pick, "picker_binding_index": index})


def _current_frame_range_binding(item: Dict[str, Any]) -> Dict[str, Any] | None:
    intent = _canonical_frame_range_intent(item)
    picks = _normalize_color_picks(item.get("color_picks"))
    try:
        selected_index = int(item.get("frame_range_color_index") or 0)
    except Exception:
        selected_index = 0
    selected_index = max(0, min(len(picks) - 1, selected_index))
    color = _clean_string(picks[selected_index] if picks else "")
    video_slots = _normalize_binding_video_slots(
        item.get("binding_video_slots"),
        item.get("marker_video") or 1,
        len(picks),
        MAX_VIDEOS,
    )
    return _project_frame_range_binding(intent, video_slots[selected_index], color)


def _project_frame_range_binding(intent: Dict[str, Any], slot: int, color: str) -> Dict[str, Any] | None:
    """Project one canonical draft without sharing its editable ranges."""
    if not _has_range_draft(intent):
        return None
    return {
        "video_slot": f"@video{slot}",
        "color_pick": color,
        "origin": "manual",
        "start_frame": intent["start_frame"],
        "end_frame": intent["end_frame"],
        "ranges": copy.deepcopy(intent["ranges"]),
        "enabled": intent["enabled"],
    }


def _video_wide_frame_range_allowed(
    state: Dict[str, Any], video_slot: Any, color_pick: Any
) -> bool:
    """A blank user marker always means the whole addressed real video."""

    return not bool(_clean_string(color_pick))


def _active_frame_range_bindings(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return every authored video range while the image Range switch is on.

    One image may address several reference videos and each video may carry a
    different range.  Switching the editor's current color/video address must
    not silently hide the other preserved bindings from Agent.
    """

    intent = _canonical_frame_range_intent(item)
    if not intent["enabled"]:
        return []
    bindings = _normalize_frame_range_bindings(
        item.get("frame_range_bindings"),
        item.get("frame_range_binding"),
    )
    current = _current_frame_range_binding(item)
    if isinstance(current, dict):
        current_key = _frame_binding_key(
            current.get("video_slot"), current.get("color_pick")
        )
        bindings[current_key] = dict(current)
    return [
        {**dict(binding), "enabled": True}
        for binding in bindings.values()
        if isinstance(binding, dict)
    ]



def _default_image_target_for_main_type(
    source_type: Any,
    image_name: Any = "",
    asset_id: Any = "",
    image_sub_type: Any = "",
) -> str:
    """Return the editable initial Target implied by a verified Main Type."""
    main_type = _clean_string(source_type)
    sub_type = _clean_string(image_sub_type)
    # A Main Type alone describes only a broad authority class.  Do not invent
    # a Target until the registered asset also supplies a concrete Sub Type.
    if not sub_type:
        return ""
    if main_type == "Ignore / Unused":
        return "None"
    # Every verified Environment / Background asset starts with its own readable
    # name as an editable Target, just like Character assets.  This is only an
    # initial value for a newly created Prompt row; saved user edits (including
    # an intentionally cleared Target) are preserved by the caller.
    if main_type in {
        "Environment / Background",
        "Sky / Exterior Background",
        "Foreground / Ground",
    }:
        return _clean_string(image_name) or _clean_string(asset_id)
    if main_type == "Set / Structure":
        return _clean_string(image_name) or _clean_string(asset_id)
    if main_type == "Relative Size Reference":
        return IMAGE_SCALE_REFERENCE_DEFAULT_TARGETS.get(
            sub_type,
            "",
        )
    if main_type in {
        "Color / Look Reference",
        "Color + Look + Lighting Mood Reference",
        "Lighting / Atmosphere Reference",
    }:
        if sub_type in IMAGE_GLOBAL_SCOPE_LOOK_REFERENCE_SUB_TYPES:
            return IMAGE_GLOBAL_LOOK_TARGET
        if sub_type in {"Color Mood", "Render Style"}:
            return _clean_string(image_name) or _clean_string(asset_id)
        return ""
    if (
        main_type == "Camera / Composition Reference"
        and sub_type == "Camera / Composition"
    ):
        return IMAGE_GLOBAL_LOOK_TARGET
    if main_type in {
        "Character Appearance",
        "Partial Character Detail",
        "Prop / Accessory",
        "Costume / Clothing",
    }:
        return _clean_string(image_name) or _clean_string(asset_id)
    return ""


def _normalize_image_binding_fields(item: Dict[str, Any], video_count: int = MAX_VIDEOS) -> Dict[str, Any]:
    _normalize_image_taxonomy(item)
    frame_range_intent = _canonical_frame_range_intent(item)
    picks = _normalize_color_picks(item.get("color_picks"))
    raw_scopes = item.get("binding_scopes")
    scopes = _normalize_binding_scopes(raw_scopes, item.get("scope"), len(picks))
    raw_custom_scopes = item.get("binding_custom_scopes")
    custom_scope_values = (
        list(raw_custom_scopes)
        if isinstance(raw_custom_scopes, (list, tuple))
        else ([raw_custom_scopes] if raw_custom_scopes not in (None, "") else [])
    )
    raw_video_slots = item.get("binding_video_slots")
    video_slot_values = (
        list(raw_video_slots)
        if isinstance(raw_video_slots, (list, tuple))
        else ([raw_video_slots] if raw_video_slots not in (None, "") else [])
    )
    count = max(
        1,
        min(
            MAX_COLOR_PICKS,
            max(len(picks), len(scopes), len(custom_scope_values), len(video_slot_values)),
        ),
    )
    while len(picks) < count:
        picks.append("")
    while len(scopes) < count:
        scopes.append("")
    custom_scopes = _normalize_parallel_text_list(item.get("binding_custom_scopes"), count, MAX_COLOR_PICKS)
    legacy_video_slots = _normalize_binding_video_slots(
        item.get("binding_video_slots"),
        item.get("marker_video") or item.get("color_video") or item.get("video_slot") or 1,
        count,
        MAX_VIDEOS,
    )
    item["color_picks"] = picks[:count]
    item["binding_scopes"] = scopes[:count]
    item["binding_custom_scopes"] = custom_scopes[:count]
    item["binding_video_slots"] = legacy_video_slots[:count]
    item["marker_video"] = item["binding_video_slots"][0]
    # Normalize every authored address once before updating the visible draft.
    item["frame_range_bindings"] = _normalize_frame_range_bindings(
        item.get("frame_range_bindings"), item.get("frame_range_binding"),
    )
    return _refresh_image_frame_bindings(item, count, frame_range_intent)


def _refresh_image_frame_bindings(
    item: Dict[str, Any], count: int, frame_range_intent: Dict[str, Any],
) -> Dict[str, Any]:
    item["frame_range_intent"] = frame_range_intent
    item["frame_range_enabled"] = frame_range_intent["enabled"]
    try:
        frame_color_index = int(item.get("frame_range_color_index") or 0)
    except Exception:
        frame_color_index = 0
    item["frame_range_color_index"] = max(0, min(count - 1, frame_color_index))
    if (not _clean_string(item["color_picks"][item["frame_range_color_index"]])
            and not _has_range_draft(frame_range_intent)):
        item["frame_range_color_index"] = next(
            (
                index
                for index, color in enumerate(item["color_picks"])
                if _clean_string(color)
            ),
            item["frame_range_color_index"],
        )
    # Carry the original control index through repeated edits and save/reload.
    # This is private widget state. It never becomes an Agent range field.
    tracked = set()
    for binding in list(item["frame_range_bindings"].values()):
        index = binding.get("picker_binding_index")
        if index is None or index >= count:
            continue
        slot = _video_slot_number(binding["video_slot"])
        if slot == item["binding_video_slots"][index]:
            tracked.add(index)
            _move_picker_range(item, slot, binding["color_pick"], index)
    _move_picker_range(item, item.get("picker_auto_video"), item.get("picker_auto_color"))
    item["frame_range_selected_index"] = frame_range_intent["selected_index"]
    selected = item["frame_range_color_index"]
    slot = item["binding_video_slots"][selected]
    projected_binding = _project_frame_range_binding(frame_range_intent, slot, item["color_picks"][selected])
    item["frame_range_binding"] = projected_binding
    if isinstance(projected_binding, dict):
        key = _frame_binding_key(
            projected_binding.get("video_slot"),
            projected_binding.get("color_pick"),
        )
        if selected in tracked or (
            slot == item.get("picker_auto_video")
            and item.get("picker_auto_color")
            and (item["color_picks"][selected] == item["picker_auto_color"]
                 or item["binding_video_slots"].count(slot) == 1)
        ):
            projected_binding["picker_binding_index"] = selected
        item["frame_range_bindings"][key] = copy.deepcopy(projected_binding)
    return item

def _image_binding_entries(item: Dict[str, Any], video_count: int = MAX_VIDEOS) -> List[Dict[str, Any]]:
    normalized = _normalize_image_binding_fields(dict(item), video_count)
    entries: List[Dict[str, Any]] = []
    scopes = normalized.get("binding_scopes", [""])
    custom_scopes = normalized.get("binding_custom_scopes", [""])
    colors = normalized.get("color_picks", [""])
    video_slots = normalized.get("binding_video_slots", [1])
    count = max(len(scopes), len(custom_scopes), len(colors), len(video_slots), 1)
    for index in range(count):
        scope_choice = _clean_string(scopes[index] if index < len(scopes) else "")
        custom_scope = _clean_string(custom_scopes[index] if index < len(custom_scopes) else "")
        if scope_choice == "Custom scope":
            effective_scope = custom_scope
        else:
            effective_scope = scope_choice
        entries.append({
            "index": index,
            "scope": effective_scope,
            "scope_choice": scope_choice,
            "custom_scope": custom_scope,
            "color": _clean_string(colors[index] if index < len(colors) else ""),
            "marker_video": _normalize_marker_video(video_slots[index] if index < len(video_slots) else 1, video_count),
        })
    return entries

def _normalize_marker_video(value: Any, video_count: int = 1) -> int:
    if type(value) is int and type(video_count) is int and 1 <= value <= MAX_VIDEOS and value <= video_count:
        return value
    max_video = max(1, min(MAX_VIDEOS, int(video_count or 1)))
    try:
        parsed = int(round(float(value)))
    except Exception:
        return 1
    return max(1, min(max_video, parsed))


_CONTROL_ONLY_BINDING_PREFIX_RE = re.compile(
    r"^\s*(?:CONTROL_ONLY_BINDING|VFX_CONTROL_BINDING)\s*:\s*(.+?)\s*$",
    re.IGNORECASE,
)
def _control_binding_value(payload: str, key: str) -> str:
    key_pattern = r"(?:Marker|Color\s*Pick)" if key == "Marker" else re.escape(key)
    next_keys = r"Target|Function|Marker|Color\s*Pick|Boundary"
    match = re.search(
        rf"(?:^|[|;]\s*|/\s*)(?:{key_pattern})\s*=\s*(.+?)(?=\s*(?:[|;]|/\s*(?:{next_keys})\s*=)|$)",
        payload,
        re.IGNORECASE,
    )
    return _clean_string(match.group(1)) if match else ""


def _parse_control_only_bindings(descriptive_fields: Dict[str, Any] | None) -> tuple[List[Dict[str, Any]], List[str]]:
    """Parse optional bindings while retaining every authored matching line.

    Supported line syntax inside SCENE_CONTEXT or VIDEO_VFX:
    CONTROL_ONLY_BINDING: @video2 | Target = ExactName | Function = emitter | Marker = Blue | Boundary = exact local point
    """
    fields = descriptive_fields if isinstance(descriptive_fields, dict) else {}
    entries: List[Dict[str, Any]] = []
    errors: List[str] = []
    seen: set[tuple] = set()
    for field_name in ("SCENE_CONTEXT", "VIDEO_VFX"):
        for line_number, raw_line in enumerate(str(fields.get(field_name, "") or "").splitlines(), 1):
            match = _CONTROL_ONLY_BINDING_PREFIX_RE.match(raw_line)
            if not match:
                continue
            payload = match.group(1).strip()
            video_match = re.search(r"@video(10|[1-9])\b", payload, re.IGNORECASE)
            entry = {
                "field": field_name,
                "line": line_number,
                "raw": payload,
                "video": int(video_match.group(1)) if video_match else 0,
                "target": _control_binding_value(payload, "Target"),
                "function": _control_binding_value(payload, "Function"),
                "marker": _control_binding_value(payload, "Marker"),
                "boundary": _control_binding_value(payload, "Boundary"),
            }
            signature = (
                entry["field"],
                entry["line"],
                entry["raw"],
                entry["video"],
                entry["target"],
                entry["function"],
                entry["marker"],
                entry["boundary"],
            )
            if signature in seen:
                continue
            seen.add(signature)
            entries.append(entry)
    return entries, errors


def _normalize_text(state: Dict[str, Any]) -> Dict[str, str]:
    text = state.get("text") if isinstance(state.get("text"), dict) else {}
    return {
        name: _verbatim_text(text.get(name, ""))
        for name in TEXT_FIELD_NAMES
    }


def _normalize_analysis_generated_text(value: Any) -> Dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {name: value[name] for name in TEXT_FIELD_NAMES
        if isinstance(value.get(name), str) and 0 < len(value[name]) <= 20000}


def _merge_analysis_generated_text(document: Dict[str, Any], fields: Dict[str, Any]) -> bool:
    """Replace an intact generated suffix and preserve anything the artist edited."""
    text = document["text"]
    generated = _normalize_analysis_generated_text(document.get("analysis_generated_text"))
    changed = False
    for name in TEXT_FIELD_NAMES:
        if name not in fields or not isinstance(fields[name], str):
            continue
        replacement = fields[name]
        if len(replacement) > (20000 if name == "VIDEO_VFX" else 6000):
            continue
        current, previous = text[name], generated.get(name, "")
        authored = current
        if previous:
            if current == previous:
                authored = ""
            elif current.endswith("\n\n" + previous):
                authored = current[:-(len(previous) + 2)]
            elif current:
                # An edited generated section has become authored text.
                continue
        updated = "\n\n".join(part for part in (authored, replacement) if part)
        if updated == current:
            continue
        changed = True
        text[name] = updated
        if replacement:
            generated[name] = replacement
        else:
            generated.pop(name, None)
    if generated:
        document["analysis_generated_text"] = generated
    else:
        document.pop("analysis_generated_text", None)
    return changed


def _normalize_ui(state: Dict[str, Any]) -> Dict[str, Any]:
    ui = state.get("ui") if isinstance(state.get("ui"), dict) else {}
    compatible = _clean_string(ui.get("resize_mode")) == UI_RESIZE_MODE
    source_heights = ui.get("group_heights") if compatible and isinstance(ui.get("group_heights"), dict) else {}
    try:
        header_layout_version = max(0, int(float(ui.get("header_layout_version") or 0)))
    except Exception:
        header_layout_version = 0
    try:
        legacy_image_height = int(round(float(source_heights.get("imageSources"))))
    except Exception:
        legacy_image_height = -1
    legacy_companion_defaults = True
    for key, legacy_default in (("imageText", 200), ("videoSources", 200), ("videoText", 150)):
        if key not in source_heights:
            continue
        try:
            if int(round(float(source_heights.get(key)))) != legacy_default:
                legacy_companion_defaults = False
        except Exception:
            legacy_companion_defaults = False
    legacy_default_layout = bool(
        compatible
        and header_layout_version < UI_HEADER_LAYOUT_VERSION
        and legacy_image_height == LEGACY_IMAGE_SOURCES_DEFAULT_HEIGHT
        and legacy_companion_defaults
    )
    group_heights: Dict[str, int] = {}
    for key, min_height in GROUP_MIN_HEIGHTS.items():
        try:
            value = (
                514
                if key == "imageSources" and legacy_default_layout
                else int(round(float(source_heights.get(key))))
            )
        except Exception:
            continue
        if min_height <= value <= GROUP_MAX_HEIGHT:
            group_heights[key] = value

    source_textarea_heights = ui.get("textarea_heights") if compatible and isinstance(ui.get("textarea_heights"), dict) else {}
    textarea_heights: Dict[str, int] = {}
    for key, raw_value in source_textarea_heights.items():
        normalized_key = _clean_string(key)
        if not re.fullmatch(r"video:(?:10|[1-9]):keep_out", normalized_key):
            continue
        try:
            value = int(round(float(raw_value)))
        except Exception:
            continue
        if KEEP_OUT_TEXTAREA_MIN_HEIGHT <= value <= KEEP_OUT_TEXTAREA_MAX_HEIGHT:
            textarea_heights[normalized_key] = value

    return {
        "group_heights": group_heights,
        "textarea_heights": textarea_heights,
        "resize_mode": UI_RESIZE_MODE,
        "header_layout_version": UI_HEADER_LAYOUT_VERSION,
        "language": "ko",
        "shot_editor_expanded": ui.get("shot_editor_expanded") is not False,
    }


# Only reuse the fixed, ordered palette. Edited, reordered and legacy rows
# must still follow their own duplicate and whitespace rules.
_DEFAULT_REGISTRATION_COLORS = list(dict.fromkeys(
    color.strip() for color in (*_hmb.ACTOR_COLOR_PICK_CHOICES, *_hmb.OBJECT_COLOR_PICK_CHOICES)
    if color.strip()
))


def _prompt_asset_colors(colors: Any, *, unique: bool) -> list[str]:
    if type(colors) is list and colors == _DEFAULT_REGISTRATION_COLORS:
        return _DEFAULT_REGISTRATION_COLORS.copy()
    if not isinstance(colors, (list, tuple)):
        return []
    cleaned = [text for color in colors if (text := _clean_string(color))]
    return list(dict.fromkeys(cleaned)) if unique else cleaned


def _normalize_asset_registration(value: Any) -> Dict[str, Any]:
    """Keep the registered source description distinct from Shot authoring."""
    if not isinstance(value, dict) or not _clean_string(value.get("image_name")):
        return {}
    registration = {
        key: _clean_string(value.get(key))
        for key in (
            "image_name", "image_main_type", "image_sub_type", "source_type",
            "custom_source_type", "scope_candidate",
        )
    }
    colors = value.get("color_pick_candidates")
    registration["color_pick_candidates"] = _prompt_asset_colors(colors, unique=True)
    for axis in ("width", "height"):
        dimension = value.get(axis)
        if type(dimension) is int and dimension > 0:
            registration[axis] = dimension
    return registration if not _metadata_contains_private_media(registration) else {}


def _normalize_image_controls(item: Dict[str, Any], out: Dict[str, Any]) -> None:
    """Populate a fresh row with authored controls shared by images and manual undo."""
    out["image_main_type"] = _clean_string(item.get("image_main_type"))
    out["image_sub_type"] = _clean_string(item.get("image_sub_type"))
    out["source_type"] = _clean_string(item.get("source_type")) or out["source_type"]
    out["custom_source_type"] = _clean_string(item.get("custom_source_type"))
    out["look_custom_instruction"] = _clean_string(
        item.get("look_custom_instruction")
    )[:MAX_DESCRIPTION_CHARS]
    out["surface_2d"] = item.get("surface_2d") is True
    out["scope"] = _clean_string(item.get("scope"))
    out["color_picks"] = _normalize_color_picks(item.get("color_picks") or item.get("colorPick") or item.get("color_pick") or item.get("color") or item.get("preview_color"))
    out["binding_custom_scopes"] = _normalize_parallel_text_list(item.get("binding_custom_scopes") or item.get("custom_scopes"), len(out["color_picks"]), MAX_COLOR_PICKS)
    legacy_video_slots = _normalize_binding_video_slots(item.get("binding_video_slots"), item.get("marker_video") or item.get("color_video") or item.get("video_slot") or item.get("video_number") or item.get("video_pick"), len(out["color_picks"]), MAX_VIDEOS)
    out["binding_video_slots"] = legacy_video_slots
    out["marker_video"] = legacy_video_slots[0]
    raw_binding_scopes = item.get("binding_scopes")
    out["owner"] = _clean_string(item.get("owner"))
    out["preview_marker"] = _clean_string(item.get("preview_marker") or item.get("target_marker") or item.get("replacement_target"))
    out["picker_auto_color"] = _clean_string(item.get("picker_auto_color"))
    try:
        out["picker_auto_video"] = int(item.get("picker_auto_video") or 0)
    except Exception:
        out["picker_auto_video"] = 0
    out["picker_auto_source"] = _clean_string(item.get("picker_auto_source"))
    out["binding_scopes"] = _normalize_binding_scopes(raw_binding_scopes, out["scope"], len(out["color_picks"]))
    _normalize_image_taxonomy(out)


def _normalize_image_item(item: Dict[str, Any], slot: int) -> Dict[str, Any]:
    out = _default_image_item(slot)
    out["label"] = _clean_string(item.get("label") or item.get("name_override") or item.get("description"))
    out["present"] = bool(item.get("present")) or bool(out["label"])
    out["asset_id"] = _clean_string(item.get("asset_id"))
    out["asset_path"] = _clean_string(item.get("asset_path"))
    out["asset_library_id"] = _clean_string(item.get("asset_library_id"))
    out["asset_source_uid"] = _clean_string(
        item.get("asset_source_uid") or item.get("source_uid")
    )
    import_uid = _clean_string(item.get("asset_import_source_uid"))
    if (import_uid.startswith("import:") and len(import_uid) <= MAX_IDENTIFIER_CHARS
            and item.get("asset_verified") is True and item.get("asset_source_kind") == "project"
            and out["asset_library_id"] and out["asset_source_uid"] == f"project:{out['asset_library_id']}"):
        out["asset_import_source_uid"] = import_uid
    if out["asset_source_uid"]:
        saved_path = _prompt_image_display_path(item.get("asset_last_source_path"))
        if saved_path:
            out["asset_last_source_path"] = saved_path
        if item.get("asset_source_unavailable") is True:
            out["asset_source_unavailable"] = True
    out["asset_project_uid"] = _clean_string(item.get("asset_project_uid"))
    try:
        out["asset_selection_order"] = max(
            0,
            int(item.get("asset_selection_order") or item.get("selection_order") or 0),
        )
    except Exception:
        out["asset_selection_order"] = 0
    out["asset_image_main_type_candidate"] = _clean_string(
        item.get("asset_image_main_type_candidate")
    )
    out["asset_image_sub_type_candidate"] = _clean_string(
        item.get("asset_image_sub_type_candidate")
    )
    out["asset_source_type_candidate"] = _clean_string(
        item.get("asset_source_type_candidate")
    )
    out["asset_scope_candidate"] = _clean_string(item.get("asset_scope_candidate"))
    raw_asset_colors = item.get("asset_color_pick_candidates")
    if isinstance(raw_asset_colors, (list, tuple)):
        out["asset_color_pick_candidates"] = _prompt_asset_colors(raw_asset_colors, unique=False)
    out["asset_default_target"] = _clean_string(item.get("asset_default_target"))
    out["asset_managed"] = bool(item.get("asset_managed"))
    asset_source_kind = _clean_string(item.get("asset_source_kind")).casefold()
    if asset_source_kind not in {"project", "user"}:
        asset_source_kind = ""
    out["asset_source_kind"] = asset_source_kind
    out["asset_verified"] = bool(
        item.get("asset_verified")
        and asset_source_kind == "project"
    )
    registration = _normalize_asset_registration(item.get("asset_registration"))
    if registration and out["asset_verified"] and out["asset_managed"]:
        out["asset_registration"] = registration
    _normalize_image_controls(item, out)
    out["frame_range_intent"] = (
        _normalize_frame_range_intent(item.get("frame_range_intent"))
        if "frame_range_intent" in item
        else _migrate_legacy_frame_range_intent(item)
    )
    out["frame_range_enabled"] = bool(item.get("frame_range_enabled"))
    try:
        out["frame_range_color_index"] = int(item.get("frame_range_color_index") or 0)
    except Exception:
        out["frame_range_color_index"] = 0
    out["frame_range_bindings"] = _normalize_frame_range_bindings(
        item.get("frame_range_bindings"),
        item.get("frame_range_binding"),
    )
    try:
        out["frame_range_selected_index"] = int(item.get("frame_range_selected_index"))
    except Exception:
        out["frame_range_selected_index"] = -1
    out["manual"] = bool(item.get("manual", True))

    # The controls above already own normalized, equally sized binding lists.
    _refresh_image_frame_bindings(out, len(out["color_picks"]), out["frame_range_intent"])
    return out

def _migrate_old_video_item(item: Dict[str, Any], slot: int) -> Dict[str, Any]:
    out = _default_video_item(slot)
    video_uid = _clean_string(item.get("video_uid") or item.get("source_uid"))
    out["video_uid"] = video_uid
    out["source_uid"] = video_uid
    try:
        out["selection_order"] = max(
            0,
            int(item.get("selection_order") or item.get("video_selection_order") or 0),
        )
    except Exception:
        out["selection_order"] = 0
    out["order_key"] = _clean_string(item.get("order_key")) or video_uid
    out["picker_managed"] = bool(item.get("picker_managed") or video_uid)
    out["label"] = _clean_string(item.get("label") or item.get("name_override") or item.get("description"))
    out["present"] = bool(item.get("present")) or bool(out["label"])
    out["video_main_type"] = _clean_string(item.get("video_main_type"))
    out["video_sub_type"] = _clean_string(item.get("video_sub_type"))
    out["source_type"] = _clean_string(item.get("source_type")) or out["source_type"]
    out["custom_source_type"] = _clean_string(item.get("custom_source_type"))
    out["control_role"] = _canonical_video_role(item.get("control_role"))
    out["custom_control_role"] = _clean_string(item.get("custom_control_role"))
    # Keep Out is a current authored field. Do not merge retired aliases into
    # it or normalize its lines; repeated lines and whitespace can be intentional.
    out["keep_out"] = _verbatim_text(item.get("keep_out"))
    out["picker_auto_label"] = _clean_string(item.get("picker_auto_label"))
    if item.get("picker_speaker_mask") is True:
        out["picker_speaker_mask"] = True
    (
        out["picker_auto_video_main_type"],
        out["picker_auto_video_sub_type"],
    ) = _migrate_video_taxonomy_pair(
        item.get("picker_auto_video_main_type"),
        item.get("picker_auto_video_sub_type"),
    )
    out["picker_auto_depth"] = _normalize_picker_auto_depth(
        item.get("picker_auto_depth")
    )
    out["picker_auto_motion_guide"] = (
        _normalize_picker_auto_motion_guide(
            item.get("picker_auto_motion_guide")
        )
    )
    out["picker_motion_guide_summary"] = (
        _normalize_picker_motion_guide_summary(
            item.get("picker_motion_guide_summary")
        )
    )
    out["reference_capabilities"] = _normalize_video_reference_capabilities(
        item.get("reference_capabilities")
    )
    out["frame_domain"] = _normalize_video_frame_domain(
        item.get("frame_domain")
    )
    out["timing_cues"] = _normalize_video_timing_cues(
        item.get("timing_cues")
    )
    companion_kind = _clean_string(item.get("picker_companion_kind")).casefold()
    if companion_kind not in {"depth", "motion_guide"}:
        media_kind = re.sub(
            r"[^a-z0-9]+",
            "_",
            _clean_string(item.get("media_kind")).casefold(),
        ).strip("_")
        if media_kind in {"maya_depth_playblast", "blender_depth_render"} or out["picker_auto_depth"]:
            companion_kind = "depth"
        elif media_kind in {"maya_motion_guide", "blender_motion_guide"} or out["picker_auto_motion_guide"]:
            companion_kind = "motion_guide"
    out["picker_companion_kind"] = (
        companion_kind if companion_kind in {"depth", "motion_guide"} else ""
    )
    raw_companion_source_slot = (
        item.get("picker_companion_source_slot")
        if item.get("picker_companion_source_slot") not in (None, "")
        else item.get("source_video_slot")
        if item.get("source_video_slot") not in (None, "")
        else item.get("companion_of_video_slot")
    )
    try:
        source_slot_text = _clean_string(raw_companion_source_slot)
        source_slot_match = re.fullmatch(
            r"(?:@?video)?\s*(-?[0-9]+)",
            source_slot_text,
            re.IGNORECASE,
        )
        companion_source_slot = int(
            source_slot_match.group(1)
            if source_slot_match is not None
            else raw_companion_source_slot
        )
    except Exception:
        companion_source_slot = -1
    out["picker_companion_source_slot"] = (
        companion_source_slot
        if companion_source_slot in range(0, MAX_VIDEOS + 1)
        else -1
    )
    out["picker_companion_source_uid"] = _clean_string(
        item.get("picker_companion_source_uid")
        or item.get("source_video_uid")
        or item.get("companion_of_video_uid")
        or item.get("companion_video_uid")
    )
    out["picker_companion_validated"] = bool(
        item.get("picker_companion_validated")
        or out["picker_auto_depth"]
        or out["picker_auto_motion_guide"]
    )
    out["manual"] = bool(item.get("manual")) or slot == 1

    # Main/Sub are the authored contract. Exact pairs receive their stable wire
    # metadata below; retired role labels and unknown wire values are never
    # reinterpreted into a different current taxonomy or custom instruction.
    _normalize_video_taxonomy(out)
    return out


def _has_image_meaning(item: Dict[str, Any]) -> bool:
    return bool(
        item.get("present")
        or _clean_string(item.get("label"))
        or _clean_string(item.get("asset_id"))
        or _clean_string(item.get("asset_path"))
        or _clean_string(item.get("asset_source_uid"))
        or _clean_string(item.get("asset_library_id"))
        or item.get("asset_managed")
        or item.get("asset_verified")
        or item.get("source_type")
        not in ("", "Role Required / Select Source Type")
        or _clean_string(item.get("custom_source_type"))
        or _clean_string(item.get("owner"))
        or any(_clean_string(value) for value in item.get("binding_scopes", []))
        or any(_clean_string(value) for value in item.get("binding_custom_scopes", []))
        or any(_clean_string(value) for value in item.get("color_picks", []))
        or _clean_string(item.get("preview_marker"))
    )


def _has_video_meaning(item: Dict[str, Any]) -> bool:
    return (
        bool(item.get("present"))
        or bool(_clean_string(item.get("video_uid") or item.get("source_uid")))
        or bool(_clean_string(item.get("label")))
        or bool(_clean_string(item.get("keep_out")))
        or item.get("source_type") not in ("", "Role Required / Select Video Type")
        or bool(item.get("control_role"))
        or bool(_clean_string(item.get("custom_source_type")))
        or bool(_clean_string(item.get("custom_control_role")))
    )


def _normalize_items(state: Dict[str, Any], key: str, max_count: int) -> List[Dict[str, Any]]:
    source = state.get(key) if isinstance(state.get(key), list) else []
    migrated: List[Dict[str, Any]] = []
    for slot, item in enumerate(source[:max_count], start=1):
        if not isinstance(item, dict):
            migrated.append(_default_image_item(slot) if key == "images" else _default_video_item(slot))
            continue
        migrated.append(_normalize_image_item(item, slot) if key == "images" else _migrate_old_video_item(item, slot))
    if not migrated:
        if key == "images":
            migrated = [_default_image_item(slot) for slot in range(1, 5)]
        else:
            migrated = [_default_video_item(1)]

    if key == "videos":
        last_visible = 0
        for idx, item in enumerate(migrated):
            if idx == 0 or item.get("manual") or _has_video_meaning(item):
                last_visible = idx
        visible_count = max(1, min(max_count, last_visible + 1))
        result: List[Dict[str, Any]] = []
        for idx in range(1, visible_count + 1):
            prev = migrated[idx - 1] if idx <= len(migrated) else {}
            row = _migrate_old_video_item(prev, idx)
            row["slot"] = idx
            row["token"] = f"@video{idx}"
            row["name"] = _slot_name("VIDEO", idx)
            row["present"] = _has_video_meaning(row)
            row["manual"] = bool(row.get("manual")) or idx == 1
            result.append(row)
        return result

    # Image rows are explicitly managed by the user. A new library starts with
    # four rows, but users may remove rows down to one. Editing a name or any
    # other field never creates another image row automatically.
    visible_count = max(1, min(max_count, len(migrated)))
    result: List[Dict[str, Any]] = []
    for idx in range(1, visible_count + 1):
        prev = migrated[idx - 1] if idx <= len(migrated) else {}
        # The first pass already owns independent nested data. Reuse that
        # fresh result for a canonical row, never the caller's object. Retain
        # the second migration pass for legacy, partial and malformed rows.
        original = source[idx - 1] if idx <= len(source) else None
        row = prev if type(original) is dict and prev == original else _normalize_image_item(prev, idx)
        row["slot"] = idx
        row["token"] = f"@image{idx}"
        row["name"] = _slot_name("IMAGE", idx)
        row["present"] = _has_image_meaning(row)
        row["manual"] = True
        result.append(row)
    return result


def _is_active_image(item: Dict[str, Any]) -> bool:
    return (not item.get("asset_source_unavailable") and _has_image_meaning(item)
            and item.get("source_type") != "Ignore / Unused")


def _reconcile_image_target_contract(
    images: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Remove hidden Look-only Target state from non-Look image rows.

    Target choices are an authoring aid rather than a general semantic gate,
    so ordinary named targets remain untouched.  The three UI mode tokens are
    different: Global Look and Custom belong only to Look Reference, while
    Camera / Composition is a Sub Type and is never a Target.  A named target
    supplied exclusively by another Look Reference row is likewise not a
    valid Character/Prop/Environment address.
    """

    global_key = image_target_key(IMAGE_GLOBAL_LOOK_TARGET)
    custom_key = image_target_key(IMAGE_CUSTOM_LOOK_TARGET)
    camera_key = image_target_key("Camera / Composition")
    mode_keys = {global_key, custom_key, camera_key}
    active_rows = [item for item in images if _is_active_image(item)]
    look_target_keys: set[str] = set()

    for row in active_rows:
        keys = {
            image_target_key(value)
            for value in (row.get("owner"), row.get("label"))
            if _clean_string(value)
        } - mode_keys
        if _clean_string(row.get("image_main_type")) == "Look Reference":
            look_target_keys.update(keys)

    for item in images:
        is_look_reference = (
            _clean_string(item.get("image_main_type")) == "Look Reference"
        )
        owner = _clean_string(item.get("owner"))
        owner_key = image_target_key(owner)
        invalid_owner = owner_key == camera_key
        if not is_look_reference:
            invalid_owner = invalid_owner or owner_key in {global_key, custom_key}
            if bool(owner_key) and owner_key in look_target_keys:
                supported_non_look_keys: set[str] = set()
                for row in active_rows:
                    if _clean_string(row.get("image_main_type")) == "Look Reference":
                        continue
                    candidate_values = [row.get("label")]
                    if row is not item:
                        candidate_values.append(row.get("owner"))
                    supported_non_look_keys.update(
                        image_target_key(value)
                        for value in candidate_values
                        if _clean_string(value)
                    )
                supported_non_look_keys.difference_update(mode_keys)
                invalid_owner = (
                    invalid_owner or owner_key not in supported_non_look_keys
                )
            item["look_custom_instruction"] = ""
        if invalid_owner:
            item["owner"] = ""
    return images


def _image_asset_connection_enabled(state: Dict[str, Any]) -> bool:
    image_asset = state.get("image_asset")
    return bool(
        isinstance(image_asset, dict)
        and image_asset.get("enabled")
    )


def _active_image_rows_for_state(
    images: List[Dict[str, Any]],
    state: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Return the only rows that may own active ``@imageN`` tokens.

    With no ASSET_IN edge this is the historical/manual policy.  While the
    edge is present, however, generator media contains only the selected
    upstream assets, so a native/manual row must remain dormant and cannot
    claim an extra Prompt token.
    """
    connection_owned = _image_asset_connection_enabled(state)
    return [
        item
        for item in images
        if _is_active_image(item)
        and (not connection_owned or bool(item.get("asset_managed")))
    ]


def _normalize_dormant_image_rows(
    value: Any,
    *,
    asset_rows: bool,
) -> List[Dict[str, Any]]:
    """Normalize hidden image rows without inventing visible placeholder rows."""
    if not isinstance(value, (list, tuple)):
        return []
    limit = MAX_IMAGES * 4 if asset_rows else MAX_IMAGES
    out: List[Dict[str, Any]] = []
    for raw in value[:limit]:
        if not isinstance(raw, dict):
            continue
        row = _normalize_image_item(raw, len(out) + 1)
        row["manual"] = True
        if asset_rows:
            if not _clean_string(
                row.get("asset_source_uid") or row.get("asset_library_id")
            ):
                continue
            row["asset_managed"] = True
        else:
            row["asset_managed"] = False
            row["asset_verified"] = False
            row["asset_source_kind"] = ""
            row["asset_selection_order"] = 0
        out.append(row)
    return out


def _is_active_video(item: Dict[str, Any]) -> bool:
    return _has_video_meaning(item) and item.get("source_type") != "Ignore / Unused"


def _published_image_fields(item: Dict[str, Any]) -> Dict[str, Any]:
    """Keep drafts on the editor row and publish only fields for the selected role."""
    if not (item.get("custom_source_type") or item.get("look_custom_instruction")):
        return item
    main, sub = item.get("image_main_type"), item.get("image_sub_type")
    custom = (main, sub) == ("Custom / Context", "Custom")
    look = main == "Look Reference" and image_target_key(item.get("owner")) == image_target_key(IMAGE_CUSTOM_LOOK_TARGET)
    return dict(item, custom_source_type=item.get("custom_source_type") if custom else "",
                look_custom_instruction=item.get("look_custom_instruction") if look else "")


def _published_video_fields(item: Dict[str, Any]) -> Dict[str, Any]:
    """Job and FX consume the same video fields, including explicit adjacent-shot roles."""
    if not (item.get("custom_source_type") or item.get("custom_control_role")):
        return item
    main, sub = item.get("video_main_type"), item.get("video_sub_type")
    source = main == "Custom / Context" and (main, sub) in VIDEO_TAXONOMY_WIRE_MAP
    return dict(item, custom_source_type=item.get("custom_source_type") if source else "",
                custom_control_role=item.get("custom_control_role") if source and sub == "Custom" else "")


def _normal_prompt_visual_rows(
    state: Dict[str, Any],
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]], set[int]]:
    """Keep Analysis-only sources out of the ordinary Prompt publication.

    The authored slot is deliberately retained.  An ordinary @image2 stays
    @image2 even when @image1 belongs exclusively to Analysis Agent.
    """
    active_images = _active_image_rows_for_state(state["images"], state)
    active_videos = [item for item in state["videos"] if _is_active_video(item)]
    excluded_video_slots = {
        int(item.get("slot") or 1)
        for item in state["videos"]
        if _clean_string(item.get("video_sub_type")) == _ANALYSIS_SUB_TYPE
    }
    picker = state["picker"]
    if (
        picker["enabled"]
        and picker["order_managed"]
        and not picker["awaiting_data"]
        and picker["selected_video_count"] == 0
    ):
        # The connected Picker confirmed an empty selection. Keep the saved
        # editing fields but publish no addresses from video slot placeholders.
        excluded_video_slots.update(range(1, MAX_VIDEOS + 1))
    return (
        [_published_image_fields(item) for item in active_images
         if _clean_string(item.get("image_sub_type")) != _ANALYSIS_SUB_TYPE],
        [_published_video_fields(item) for item in active_videos
         if int(item.get("slot") or 1) not in excluded_video_slots],
        excluded_video_slots,
    )


def _normalize_picker_slot_suppressions(value: Any) -> Dict[str, str]:
    """Keep same-run Picker deletions local to their exact video slot."""
    if not isinstance(value, dict):
        return {}
    normalized: Dict[str, str] = {}
    for raw_slot, raw_payload_id in value.items():
        try:
            slot = int(raw_slot)
        except (TypeError, ValueError):
            continue
        payload_id = _clean_string(raw_payload_id)
        if 1 <= slot <= MAX_VIDEOS and payload_id:
            normalized[str(slot)] = payload_id
    return normalized


def _normalize_dormant_video_rows(
    value: Any,
    *,
    managed: bool,
) -> List[Dict[str, Any]]:
    """Normalize hidden video rows without assigning active ``@videoN`` tokens."""
    if not isinstance(value, (list, tuple)):
        return []
    normalized: List[Dict[str, Any]] = []
    seen_uids: set[str] = set()
    for raw in value:
        if not isinstance(raw, dict):
            continue
        row = _migrate_old_video_item(raw, len(normalized) + 1)
        uid = _clean_string(row.get("video_uid") or row.get("source_uid"))
        if managed:
            if not uid or uid in seen_uids:
                continue
            seen_uids.add(uid)
            row["video_uid"] = uid
            row["source_uid"] = uid
            row["picker_managed"] = True
        else:
            if uid or bool(row.get("picker_managed")):
                continue
            row["picker_managed"] = False
            row["selection_order"] = 0
            row["order_key"] = ""
        row["slot"] = 0
        row["token"] = ""
        row["name"] = ""
        normalized.append(row)
    return normalized


_MANUAL_VIDEO_CONTEXT_IMAGE_FIELDS = (
    "image_main_type",
    "image_sub_type",
    "custom_source_type",
    "look_custom_instruction",
    "surface_2d",
    "color_picks",
    "binding_scopes",
    "binding_custom_scopes",
    "binding_video_slots",
    "marker_video",
    "preview_marker",
    "picker_auto_video",
    "picker_auto_color",
    "picker_auto_source",
)


def _manual_video_context_image_identity(
    item: Dict[str, Any],
    index: int,
) -> str:
    source_uid = _clean_string(
        item.get("asset_source_uid") or item.get("source_uid")
    )
    if source_uid:
        return f"uid:{source_uid}"
    asset_id = _clean_string(item.get("asset_id"))
    if asset_id:
        return f"asset:{asset_id}"
    return f"slot:{index + 1}"


def _manual_video_context_snapshot(state: Dict[str, Any]) -> Dict[str, Any]:
    """Capture only fields that video-slot remapping may mutate."""

    text_source = state.get("text") if isinstance(state.get("text"), dict) else {}
    text = {
        key: copy.deepcopy(text_source.get(key, ""))
        for key in TEXT_FIELD_DEFAULTS
        if key != "PRESERVED_TEXT"
    }
    images: List[Dict[str, Any]] = []
    for index, item in enumerate(
        state.get("images", []) if isinstance(state.get("images"), list) else []
    ):
        if not isinstance(item, dict) or index >= MAX_IMAGES:
            continue
        images.append({
            "identity": _manual_video_context_image_identity(item, index),
            "index": index,
            "fields": {
                field: copy.deepcopy(item.get(field))
                for field in _MANUAL_VIDEO_CONTEXT_IMAGE_FIELDS
            },
        })
    ui = state.get("ui") if isinstance(state.get("ui"), dict) else {}
    textarea_heights = (
        ui.get("textarea_heights")
        if isinstance(ui.get("textarea_heights"), dict)
        else {}
    )
    return {
        "text": text,
        "images": images,
        "textarea_heights": copy.deepcopy(textarea_heights),
    }


def _normalize_manual_video_context_snapshot(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        value = {}
    text_source = value.get("text") if isinstance(value.get("text"), dict) else {}
    text = {
        key: _clean_string(text_source.get(key))[:MAX_PROMPT_CHARS]
        for key in TEXT_FIELD_DEFAULTS
        if key != "PRESERVED_TEXT"
    }
    images: List[Dict[str, Any]] = []
    raw_images = value.get("images") if isinstance(value.get("images"), list) else []
    for fallback_index, raw in enumerate(raw_images[:MAX_IMAGES]):
        if not isinstance(raw, dict):
            continue
        try:
            index = max(0, min(MAX_IMAGES - 1, int(raw.get("index", fallback_index))))
        except Exception:
            index = fallback_index
        fields_source = raw.get("fields") if isinstance(raw.get("fields"), dict) else {}
        # Undo snapshots only store controls. Build their own lists directly,
        # without constructing discarded registration or frame-range data.
        normalized_item = _default_image_item(index + 1)
        _normalize_image_controls(fields_source, normalized_item)
        images.append({
            "identity": _clean_string(raw.get("identity")) or f"slot:{index + 1}",
            "index": index,
            "fields": {
                field: normalized_item[field]
                for field in _MANUAL_VIDEO_CONTEXT_IMAGE_FIELDS
            },
        })
    textarea_source = (
        value.get("textarea_heights")
        if isinstance(value.get("textarea_heights"), dict)
        else {}
    )
    textarea_heights = _normalize_ui({
        "ui": {
            "textarea_heights": textarea_source,
            "resize_mode": UI_RESIZE_MODE,
        },
    }).get("textarea_heights", {})
    return {
        "text": text,
        "images": images,
        "textarea_heights": textarea_heights,
    }


def _normalize_manual_video_context(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    version = value.get("version")
    if (
        not isinstance(version, int)
        or isinstance(version, bool)
        or version != 1
        or not isinstance(value.get("before"), dict)
        or not isinstance(
        value.get("after"), dict
        )
    ):
        return {}
    return {
        "version": 1,
        "before": _normalize_manual_video_context_snapshot(value.get("before")),
        "after": _normalize_manual_video_context_snapshot(value.get("after")),
    }


def _mapping_entry_matches(
    left: Dict[str, Any],
    right: Dict[str, Any],
    key: str,
) -> bool:
    return (key in left) == (key in right) and left.get(key) == right.get(key)


def _replace_mapping_entry(
    target: Dict[str, Any],
    source: Dict[str, Any],
    key: str,
) -> None:
    if key in source:
        target[key] = copy.deepcopy(source[key])
    else:
        target.pop(key, None)


def _manual_video_context_image_records(
    snapshot: Dict[str, Any],
) -> Dict[tuple[str, Any], Dict[str, Any]]:
    raw_records = [
        record
        for record in snapshot.get("images", [])
        if isinstance(record, dict)
    ]
    stable_identity_counts: Dict[str, int] = {}
    for record in raw_records:
        identity = _clean_string(record.get("identity"))
        if identity.startswith(("uid:", "asset:")):
            stable_identity_counts[identity] = (
                stable_identity_counts.get(identity, 0) + 1
            )

    records: Dict[tuple[str, Any], Dict[str, Any]] = {}
    for fallback_index, record in enumerate(raw_records):
        if not isinstance(record, dict):
            continue
        try:
            index = int(record.get("index", fallback_index))
        except Exception:
            index = fallback_index
        identity = _clean_string(record.get("identity")) or f"slot:{index + 1}"
        # Asset/source identity survives ImageAsset reorder.  Index is only a
        # fallback for anonymous or duplicate rows where identity cannot pick
        # one record unambiguously.
        key: tuple[str, Any] = (
            ("identity", identity)
            if identity.startswith(("uid:", "asset:"))
            and stable_identity_counts.get(identity) == 1
            else ("index", index)
        )
        records[key] = record
    return records


def _advance_manual_video_context(
    current_context: Any,
    before_sync: Dict[str, Any],
    after_sync: Dict[str, Any],
) -> Dict[str, Any]:
    """Advance automatic baselines without claiming user-authored edits."""

    normalized = _normalize_manual_video_context(current_context)
    if not normalized:
        return {
            "version": 1,
            "before": copy.deepcopy(before_sync),
            "after": copy.deepcopy(after_sync),
        }
    old_after = normalized["after"]
    next_after = copy.deepcopy(old_after)
    old_text = old_after.get("text", {})
    before_text = before_sync.get("text", {})
    after_text = after_sync.get("text", {})
    next_text = next_after.setdefault("text", {})
    for key in set(old_text) | set(before_text) | set(after_text):
        if _mapping_entry_matches(before_text, old_text, key):
            _replace_mapping_entry(next_text, after_text, key)

    old_images = _manual_video_context_image_records(old_after)
    before_images = _manual_video_context_image_records(before_sync)
    after_images = _manual_video_context_image_records(after_sync)
    next_images = _manual_video_context_image_records(next_after)
    for record_key, old_record in old_images.items():
        before_record = before_images.get(record_key)
        after_record = after_images.get(record_key)
        next_record = next_images.get(record_key)
        if not before_record or not after_record or not next_record:
            continue
        old_fields = old_record.get("fields", {})
        before_fields = before_record.get("fields", {})
        after_fields = after_record.get("fields", {})
        next_fields = next_record.setdefault("fields", {})
        for field in _MANUAL_VIDEO_CONTEXT_IMAGE_FIELDS:
            if _mapping_entry_matches(before_fields, old_fields, field):
                _replace_mapping_entry(next_fields, after_fields, field)

    old_heights = old_after.get("textarea_heights", {})
    before_heights = before_sync.get("textarea_heights", {})
    after_heights = after_sync.get("textarea_heights", {})
    next_heights = next_after.setdefault("textarea_heights", {})
    for key in set(old_heights) | set(before_heights) | set(after_heights):
        if _mapping_entry_matches(before_heights, old_heights, key):
            _replace_mapping_entry(next_heights, after_heights, key)
    return {
        "version": 1,
        "before": normalized["before"],
        "after": next_after,
    }


def _restore_manual_video_context(
    state: Dict[str, Any],
    context: Any,
) -> None:
    """Three-way restore automatic remaps while preserving later user edits."""

    normalized = _normalize_manual_video_context(context)
    if not normalized:
        return
    original = normalized["before"]
    automatic = normalized["after"]
    current = _manual_video_context_snapshot(state)

    state_text = state.get("text") if isinstance(state.get("text"), dict) else {}
    state["text"] = state_text
    original_text = original.get("text", {})
    automatic_text = automatic.get("text", {})
    current_text = current.get("text", {})
    for key in set(original_text) | set(automatic_text):
        if _mapping_entry_matches(current_text, automatic_text, key):
            _replace_mapping_entry(state_text, original_text, key)

    original_images = _manual_video_context_image_records(original)
    automatic_images = _manual_video_context_image_records(automatic)
    current_images = _manual_video_context_image_records(current)
    state_images = state.get("images") if isinstance(state.get("images"), list) else []
    for record_key, automatic_record in automatic_images.items():
        original_record = original_images.get(record_key)
        current_record = current_images.get(record_key)
        if not original_record or not current_record:
            continue
        try:
            index = int(current_record.get("index", -1))
        except Exception:
            continue
        if index < 0 or index >= len(state_images) or not isinstance(state_images[index], dict):
            continue
        automatic_fields = automatic_record.get("fields", {})
        original_fields = original_record.get("fields", {})
        current_fields = current_record.get("fields", {})
        for field in _MANUAL_VIDEO_CONTEXT_IMAGE_FIELDS:
            if _mapping_entry_matches(current_fields, automatic_fields, field):
                _replace_mapping_entry(state_images[index], original_fields, field)

    ui = state.get("ui") if isinstance(state.get("ui"), dict) else {}
    state["ui"] = ui
    state_heights = (
        ui.get("textarea_heights")
        if isinstance(ui.get("textarea_heights"), dict)
        else {}
    )
    ui["textarea_heights"] = state_heights
    original_heights = original.get("textarea_heights", {})
    automatic_heights = automatic.get("textarea_heights", {})
    current_heights = current.get("textarea_heights", {})
    for key in set(original_heights) | set(automatic_heights):
        if _mapping_entry_matches(current_heights, automatic_heights, key):
            _replace_mapping_entry(state_heights, original_heights, key)


def _normalize_shot_selection(value: Any) -> Dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    shot_uuid = _clean_string(source.get("shot_uuid"))[:128]
    channel_uuid = _clean_string(source.get("channel_uuid"))[:128]
    bound = bool(shot_uuid and channel_uuid)
    try:
        number = int(source.get("number") or 1) if bound else 1
    except Exception:
        number = 1
    number = max(1, min(MAX_SHOTS, number))
    selected_source_uids: List[str] = []
    seen: set[str] = set()
    raw_uids = source.get("selected_source_uids") if bound else []
    if isinstance(raw_uids, (list, tuple)):
        for raw_uid in raw_uids:
            uid = _clean_string(raw_uid)[:MAX_IDENTIFIER_CHARS]
            if not uid or uid in seen:
                continue
            seen.add(uid)
            selected_source_uids.append(uid)
            if len(selected_source_uids) >= MAX_SHOT_IMAGES:
                break
    name = (
        _clean_string(source.get("name"))[:128] or f"Shot {number}"
        if bound
        else "Only"
    )
    return {
        "shot_uuid": shot_uuid if bound else "",
        "channel_uuid": channel_uuid if bound else "",
        "name": name,
        "number": number,
        "selected_source_uids": selected_source_uids,
    }


def _normalize_manual_rebind_notice(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict) or value.get("required") is not True:
        return {}
    digest = _clean_string(value.get("expected_source_digest"))
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        return {}
    notice = {"required": True, "source_node_name": _clean_string(value.get("source_node_name"))[:256],
        "expected_source_digest": digest,
        "message": _clean_string(value.get("message"))[:512]}
    confirmation = value.get("confirmation")
    if isinstance(confirmation, dict):
        notice["confirmation"] = {key: _clean_string(confirmation.get(key))[:128]
            for key in ("channel_uuid", "shot_uuid")}
    return notice


def _normalize_shot_catalog(value: Any) -> List[Dict[str, Any]]:
    if not isinstance(value, (list, tuple)):
        return []
    result: List[Dict[str, Any]] = []
    seen_uuids: set[str] = set()
    seen_numbers: set[int] = set()
    for raw in value:
        if not isinstance(raw, dict):
            continue
        shot = _normalize_shot_selection(raw)
        shot_uuid = shot["shot_uuid"]
        number = shot["number"]
        if not shot_uuid or shot_uuid in seen_uuids or number in seen_numbers:
            continue
        seen_uuids.add(shot_uuid)
        seen_numbers.add(number)
        result.append(shot)
        if len(result) >= MAX_SHOTS:
            break
    return sorted(result, key=lambda item: (int(item["number"]), item["shot_uuid"]))


def _normalize_shot_routing(value: Any) -> Dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    try:
        generation = int(source.get("generation") or 0)
    except Exception:
        generation = 0
    generation = max(0, min(MAX_SOURCE_SYNC_REVISION, generation))
    try:
        media_count = max(0, int(source.get("media_count") or 0))
    except Exception:
        media_count = 0
    result = {
        "publisher_instance_uuid": _clean_string(
            source.get("publisher_instance_uuid")
        ),
        "channel_uuid": _clean_string(source.get("channel_uuid")),
        "generation": generation,
        "metadata_sha256": _clean_string(source.get("metadata_sha256")),
        "media_sha256": _clean_string(source.get("media_sha256")),
        "media_count": media_count,
        "media_order_sha256": _clean_string(
            source.get("media_order_sha256")
        ),
    }
    return result if any(result.values()) else {}


def _normalize_shot_catalog_routing(value: Any) -> Dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    try:
        generation = int(source.get("generation") or 0)
    except Exception:
        generation = 0
    generation = max(0, min(MAX_SOURCE_SYNC_REVISION, generation))
    result = {
        "publisher_instance_uuid": _clean_string(
            source.get("publisher_instance_uuid")
        )[:128],
        "channel_uuid": _clean_string(source.get("channel_uuid"))[:128],
        "generation": generation,
        "metadata_sha256": _clean_string(source.get("metadata_sha256")),
    }
    return result if any(result.values()) else {}


class _ShotRoutingContractError(RuntimeError):
    """The graph-connected shot publisher failed its closed snapshot contract."""


_SHOT_METADATA_PRIVATE_MEDIA_KEYS = frozenset({
    "path",
    "asset_path",
    "video_path",
    "project_video_path",
    "video_url",
    "media",
    "media_value",
    "data",
    "data_uri",
    "base64",
    "blob",
    "bytes",
    "binary",
    "url",
    "relative_path",
})
_SHOT_METADATA_PRIVATE_KEY_TOKENS = (
    "sidecar",
    "thumbnail",
    "thumb",
    "cache",
)
_SHOT_METADATA_IDENTITY_PATH_KEYS = frozenset({
    # Maya DAG identities are semantic scene addresses, not local media paths.
    "full_dag_path",
})


def _is_maya_full_dag_path(value: Any) -> bool:
    """Recognize a Maya DAG identity without accepting disguised file paths."""

    if not isinstance(value, str) or value != value.strip():
        return False
    if not value.startswith("|") or len(value) > 4096:
        return False
    if "/" in value or "\\" in value:
        return False
    parts = value[1:].split("|")
    return bool(parts) and all(
        part and not any(ord(character) < 32 for character in part)
        for part in parts
    )


def _looks_like_private_media_string(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()
    if text.startswith(("\\\\", "//", "/", "~/", "~\\")):
        return True
    # Every remaining scheme and drive path requires a colon. Most image
    # registration labels have none, even when their state is normalized again.
    if ":" not in text:
        return False
    return bool(
        text.casefold().startswith(("data:", "file:", "http://", "https://"))
        or re.match(r"^[a-z][a-z0-9+.-]*://", text, re.IGNORECASE)
        or re.match(r"^[a-z]:[\\/]", text, re.IGNORECASE)
    )


def _metadata_contains_private_media(value: Any) -> bool:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized_key = _clean_string(key).casefold()
            if (
                normalized_key in _SHOT_METADATA_PRIVATE_MEDIA_KEYS
                or "base64" in normalized_key
                or any(
                    token in normalized_key
                    for token in _SHOT_METADATA_PRIVATE_KEY_TOKENS
                )
                or (
                    normalized_key not in _SHOT_METADATA_IDENTITY_PATH_KEYS
                    and (
                        normalized_key.endswith("_path")
                        or normalized_key.endswith("_url")
                        or normalized_key.endswith("_file")
                        or normalized_key.endswith("_folder")
                        or normalized_key.endswith("_directory")
                    )
                )
                or (
                    normalized_key == "full_dag_path"
                    and not _is_maya_full_dag_path(item)
                )
            ):
                return True
            if _metadata_contains_private_media(item):
                return True
        return False
    if isinstance(value, (list, tuple)):
        return any(_metadata_contains_private_media(item) for item in value)
    return _looks_like_private_media_string(value)


def _image_snapshot_metadata_contains_private_media(metadata: Dict[str, Any], source_uid: str) -> bool:
    if "relative_path" not in metadata:
        return _metadata_contains_private_media(metadata)
    path = metadata["relative_path"]
    library_id = _clean_string(metadata.get("asset_library_id"))
    if (metadata.get("verified_asset") is not True or metadata.get("source_kind") != "project"
            or not library_id or source_uid != f"project:{library_id}"
            or not isinstance(path, str) or not path or len(path) > 4096
            or path != path.strip() or any(ord(character) < 32 for character in path)):
        return True
    parts = path.split("/")
    if re.fullmatch(r"site:[0-9A-Za-z_-]{1,128}", parts[0]):
        parts = parts[1:]
    if not parts or any(part in {"", ".", ".."} or any(mark in part for mark in '\\:<>"|?*') for part in parts):
        return True
    return _metadata_contains_private_media({key: value for key, value in metadata.items() if key != "relative_path"})


def _canonical_sha256(value: Any) -> str:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except Exception as exc:
        raise _ShotRoutingContractError(
            "Shot routing snapshot contains non-serializable metadata."
        ) from exc
    return hashlib.sha256(encoded).hexdigest()


def _validate_shot_routing_catalog(
    value: Any,
    *,
    expected_channel_uuid: str = "",
) -> Dict[str, Any]:
    """Validate compact selector identity without accepting any media facts."""

    if not isinstance(value, dict) or set(value) != {
        "schema",
        "version",
        "publisher_instance_uuid",
        "channel_uuid",
        "generation",
        "metadata_sha256",
        "shots",
    }:
        raise _ShotRoutingContractError("Shot routing catalog is malformed.")
    if (
        value.get("schema") != SHOT_ROUTING_CATALOG_SCHEMA
        or value.get("version") != SHOT_ROUTING_CATALOG_VERSION
    ):
        raise _ShotRoutingContractError("Shot routing catalog schema is invalid.")
    publisher = _clean_string(value.get("publisher_instance_uuid"))
    channel = _clean_string(value.get("channel_uuid"))
    generation = value.get("generation")
    if (
        not publisher
        or len(publisher) > 128
        or not channel
        or len(channel) > 128
        or (expected_channel_uuid and channel != _clean_string(expected_channel_uuid))
        or not isinstance(generation, int)
        or isinstance(generation, bool)
        or not 0 <= generation <= MAX_SOURCE_SYNC_REVISION
    ):
        raise _ShotRoutingContractError(
            "Shot routing catalog publisher/channel/generation is invalid."
        )
    raw_shots = value.get("shots")
    if not isinstance(raw_shots, list) or not 1 <= len(raw_shots) <= MAX_SHOTS:
        raise _ShotRoutingContractError(
            "Shot routing catalog must contain one to five shots."
        )
    shots: List[Dict[str, Any]] = []
    shot_uuids: set[str] = set()
    shot_numbers: set[int] = set()
    for raw in raw_shots:
        if not isinstance(raw, dict) or set(raw) != {
            "shot_uuid", "number", "name", "revision"
        }:
            raise _ShotRoutingContractError(
                "A shot routing catalog record is invalid."
            )
        shot_uuid = _clean_string(raw.get("shot_uuid"))
        name = _clean_string(raw.get("name"))
        number = raw.get("number")
        revision = raw.get("revision")
        if (
            not shot_uuid
            or len(shot_uuid) > 128
            or shot_uuid in shot_uuids
            or not name
            or len(name) > 128
            or not isinstance(number, int)
            or isinstance(number, bool)
            or not 1 <= number <= MAX_SHOTS
            or number in shot_numbers
            or not isinstance(revision, int)
            or isinstance(revision, bool)
            or not 0 <= revision <= MAX_SOURCE_SYNC_REVISION
        ):
            raise _ShotRoutingContractError(
                "A shot routing catalog value is invalid or duplicated."
            )
        shot_uuids.add(shot_uuid)
        shot_numbers.add(number)
        shots.append({
            "shot_uuid": shot_uuid,
            "number": number,
            "name": name,
            "revision": revision,
        })
    contract = {
        "channel_uuid": channel,
        "generation": generation,
        "shots": shots,
    }
    metadata_sha256 = _clean_string(value.get("metadata_sha256"))
    if metadata_sha256 != _canonical_sha256(contract):
        raise _ShotRoutingContractError("Shot routing catalog hash is invalid.")
    return {
        "schema": SHOT_ROUTING_CATALOG_SCHEMA,
        "version": SHOT_ROUTING_CATALOG_VERSION,
        "publisher_instance_uuid": publisher,
        **contract,
        "metadata_sha256": metadata_sha256,
    }


def _validate_shot_routing_snapshot(
    value: Any,
    *,
    expected_channel_uuid: str = "",
    max_selected_sources: int = MAX_SHOT_IMAGES,
) -> Dict[str, Any]:
    """Validate one exact metadata/media generation from an upstream node.

    The two hashes deliberately cover both halves of the source publication.
    Prompt never joins a target-side JSON cache with media from another source
    generation; an address, order, duplicate publisher, or hash mismatch fails
    before PROMPT_OUT or either shot-media output can be published.
    """

    if not isinstance(value, dict):
        raise _ShotRoutingContractError("Shot routing snapshot is unavailable.")
    required = {
        "schema",
        "version",
        "publisher_instance_uuid",
        "channel_uuid",
        "generation",
        "metadata_sha256",
        "media_sha256",
        "shots",
        "ordered_assets",
        "media_by_source_uid",
    }
    if set(value) not in (required, required | {"project_id"}):
        raise _ShotRoutingContractError(
            "Shot routing snapshot has an unknown or missing field."
        )
    project_fields: Dict[str, str] = {}
    if "project_id" in value:
        project_id = value["project_id"]
        if not isinstance(project_id, str) or len(project_id) > 256 or project_id != project_id.strip():
            raise _ShotRoutingContractError("Shot routing project identity is invalid.")
        project_fields["project_id"] = project_id
    if (
        value.get("schema") != SHOT_ROUTING_SNAPSHOT_SCHEMA
        or value.get("version") != SHOT_ROUTING_SNAPSHOT_VERSION
    ):
        raise _ShotRoutingContractError("Shot routing snapshot schema is invalid.")
    publisher_instance_uuid = _clean_string(
        value.get("publisher_instance_uuid")
    )
    channel_uuid = _clean_string(value.get("channel_uuid"))
    if (
        not publisher_instance_uuid
        or not channel_uuid
        or len(publisher_instance_uuid) > 128
        or len(channel_uuid) > 128
    ):
        raise _ShotRoutingContractError(
            "Shot routing publisher or channel identity is missing."
        )
    expected_channel_uuid = _clean_string(expected_channel_uuid)
    if expected_channel_uuid and channel_uuid != expected_channel_uuid:
        raise _ShotRoutingContractError(
            "Shot routing channel does not match the Prompt subscription."
        )
    generation = value.get("generation")
    if (
        not isinstance(generation, int)
        or isinstance(generation, bool)
        or generation < 0
        or generation > MAX_SOURCE_SYNC_REVISION
    ):
        raise _ShotRoutingContractError("Shot routing generation is invalid.")

    raw_shots = value.get("shots")
    if not isinstance(raw_shots, list) or not 1 <= len(raw_shots) <= MAX_SHOTS:
        raise _ShotRoutingContractError("Shot routing must contain one to five shots.")
    shots: List[Dict[str, Any]] = []
    shot_uuids: set[str] = set()
    shot_numbers: set[int] = set()
    for raw_shot in raw_shots:
        if not isinstance(raw_shot, dict) or set(raw_shot) != {
            "shot_uuid",
            "number",
            "name",
            "revision",
            "selected_source_uids",
        }:
            raise _ShotRoutingContractError("A shot routing record is invalid.")
        shot_uuid = _clean_string(raw_shot.get("shot_uuid"))
        name = _clean_string(raw_shot.get("name"))
        number = raw_shot.get("number")
        revision = raw_shot.get("revision")
        raw_uids = raw_shot.get("selected_source_uids")
        if (
            not shot_uuid
            or len(shot_uuid) > 128
            or not name
            or len(name) > 128
            or not isinstance(number, int)
            or isinstance(number, bool)
            or not 1 <= number <= MAX_SHOTS
            or not isinstance(revision, int)
            or isinstance(revision, bool)
            or revision < 0
            or revision > MAX_SOURCE_SYNC_REVISION
            or not isinstance(raw_uids, list)
            or len(raw_uids) > max_selected_sources
        ):
            raise _ShotRoutingContractError("A shot routing value is invalid.")
        uids = [_clean_string(uid) for uid in raw_uids]
        if (
            any(not uid or len(uid) > MAX_IDENTIFIER_CHARS for uid in uids)
            or len(set(uids)) != len(uids)
        ):
            raise _ShotRoutingContractError(
                "A shot contains an empty or duplicate source address."
            )
        if shot_uuid in shot_uuids or number in shot_numbers:
            raise _ShotRoutingContractError("Shot identity is duplicated.")
        shot_uuids.add(shot_uuid)
        shot_numbers.add(number)
        shots.append(
            {
                "shot_uuid": shot_uuid,
                "number": number,
                "name": name,
                "revision": revision,
                "selected_source_uids": uids,
            }
        )

    raw_assets = value.get("ordered_assets")
    raw_media = value.get("media_by_source_uid")
    if not isinstance(raw_assets, list) or not isinstance(raw_media, dict):
        raise _ShotRoutingContractError("Shot routing source arrays are invalid.")
    ordered_assets: List[Dict[str, Any]] = []
    ordered_uids: List[str] = []
    for raw_asset in raw_assets:
        if not isinstance(raw_asset, dict) or set(raw_asset) != {
            "source_uid",
            "metadata",
        }:
            raise _ShotRoutingContractError("A routed source record is invalid.")
        source_uid = _clean_string(raw_asset.get("source_uid"))
        metadata = raw_asset.get("metadata")
        if (
            not source_uid
            or len(source_uid) > MAX_IDENTIFIER_CHARS
            or source_uid in ordered_uids
            or not isinstance(metadata, dict)
            or _image_snapshot_metadata_contains_private_media(metadata, source_uid)
        ):
            raise _ShotRoutingContractError(
                "A routed source address is empty/duplicated or exposes media."
            )
        ordered_uids.append(source_uid)
        ordered_assets.append(
            {"source_uid": source_uid, "metadata": copy.deepcopy(metadata)}
        )
    if set(raw_media) != set(ordered_uids):
        raise _ShotRoutingContractError(
            "Shot routing metadata and media addresses do not match."
        )
    media_by_source_uid: Dict[str, str] = {}
    for source_uid in ordered_uids:
        media = raw_media.get(source_uid)
        if not isinstance(media, str) or not media:
            raise _ShotRoutingContractError("A routed source has no media value.")
        media_by_source_uid[source_uid] = media
    known = set(ordered_uids)
    if any(uid not in known for shot in shots for uid in shot["selected_source_uids"]):
        raise _ShotRoutingContractError(
            "A shot addresses media outside the published source generation."
        )

    metadata_contract = {
        "channel_uuid": channel_uuid,
        "generation": generation,
        "shots": shots,
        "ordered_assets": ordered_assets,
        **project_fields,
    }
    if _clean_string(value.get("metadata_sha256")) != _canonical_sha256(
        metadata_contract
    ):
        raise _ShotRoutingContractError("Shot metadata hash does not match.")
    media_descriptors = [
        {
            "source_uid": uid,
            "media_value_sha256": hashlib.sha256(
                media_by_source_uid[uid].encode("utf-8")
            ).hexdigest(),
        }
        for uid in ordered_uids
    ]
    if _clean_string(value.get("media_sha256")) != _canonical_sha256(
        {"media_descriptors": media_descriptors}
    ):
        raise _ShotRoutingContractError("Shot media hash does not match.")
    return {
        "schema": SHOT_ROUTING_SNAPSHOT_SCHEMA,
        "version": SHOT_ROUTING_SNAPSHOT_VERSION,
        "publisher_instance_uuid": publisher_instance_uuid,
        "channel_uuid": channel_uuid,
        "generation": generation,
        "metadata_sha256": _clean_string(value.get("metadata_sha256")),
        "media_sha256": _clean_string(value.get("media_sha256")),
        "shots": shots,
        "ordered_assets": ordered_assets,
        "media_by_source_uid": media_by_source_uid,
        **project_fields,
    }


def _validate_picker_shot_routing_snapshot(
    value: Any,
    *,
    expected_channel_uuid: str,
) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise _ShotRoutingContractError("Picker shot routing snapshot is unavailable.")
    required = {
        "schema",
        "version",
        "publisher_instance_uuid",
        "channel_uuid",
        "generation",
        "metadata_sha256",
        "media_sha256",
        "shots",
        "ordered_videos",
        "media_by_source_uid",
    }
    if set(value) != required:
        raise _ShotRoutingContractError(
            "Picker shot routing snapshot has an unknown or missing field."
        )
    if (
        value.get("schema") != PICKER_SHOT_ROUTING_SNAPSHOT_SCHEMA
        or value.get("version") != PICKER_SHOT_ROUTING_SNAPSHOT_VERSION
    ):
        raise _ShotRoutingContractError(
            "Picker shot routing snapshot schema is invalid."
        )
    publisher = _clean_string(value.get("publisher_instance_uuid"))
    channel = _clean_string(value.get("channel_uuid"))
    if (
        not publisher
        or len(publisher) > 128
        or not channel
        or len(channel) > 128
        or channel != _clean_string(expected_channel_uuid)
    ):
        raise _ShotRoutingContractError(
            "Picker routing publisher/channel does not match Prompt."
        )
    generation = value.get("generation")
    if (
        not isinstance(generation, int)
        or isinstance(generation, bool)
        or not 0 <= generation <= MAX_SOURCE_SYNC_REVISION
    ):
        raise _ShotRoutingContractError("Picker routing generation is invalid.")
    raw_shots = value.get("shots")
    if not isinstance(raw_shots, list) or not 1 <= len(raw_shots) <= MAX_SHOTS:
        raise _ShotRoutingContractError(
            "Picker routing must contain one to five shots."
        )
    shots: List[Dict[str, Any]] = []
    shot_ids: set[str] = set()
    shot_numbers: set[int] = set()
    for raw in raw_shots:
        if not isinstance(raw, dict) or set(raw) != {
            "shot_uuid",
            "number",
            "name",
            "revision",
            "selected_source_uids",
            "picker_payload",
        }:
            raise _ShotRoutingContractError("A Picker shot record is invalid.")
        shot_uuid = _clean_string(raw.get("shot_uuid"))
        name = _clean_string(raw.get("name"))
        number = raw.get("number")
        revision = raw.get("revision")
        selected = raw.get("selected_source_uids")
        picker_payload = raw.get("picker_payload")
        if (
            not shot_uuid
            or len(shot_uuid) > 128
            or not name
            or len(name) > 128
            or not isinstance(number, int)
            or isinstance(number, bool)
            or not 1 <= number <= MAX_SHOTS
            or not isinstance(revision, int)
            or isinstance(revision, bool)
            or not 0 <= revision <= MAX_SOURCE_SYNC_REVISION
            or not isinstance(selected, list)
            or len(selected) > MAX_VIDEOS
            or not isinstance(picker_payload, dict)
        ):
            raise _ShotRoutingContractError("A Picker shot value is invalid.")
        uids = [_clean_string(uid) for uid in selected]
        if (
            any(not uid or len(uid) > MAX_IDENTIFIER_CHARS for uid in uids)
            or len(set(uids)) != len(uids)
            or shot_uuid in shot_ids
            or number in shot_numbers
        ):
            raise _ShotRoutingContractError(
                "Picker shot identity or source address is duplicated."
            )
        shot_ids.add(shot_uuid)
        shot_numbers.add(number)
        shots.append(
            {
                "shot_uuid": shot_uuid,
                "number": number,
                "name": name,
                "revision": revision,
                "selected_source_uids": uids,
                "picker_payload": copy.deepcopy(picker_payload),
            }
        )
    raw_videos = value.get("ordered_videos")
    raw_media = value.get("media_by_source_uid")
    if not isinstance(raw_videos, list) or not isinstance(raw_media, dict):
        raise _ShotRoutingContractError("Picker routing source arrays are invalid.")
    videos: List[Dict[str, Any]] = []
    ordered_uids: List[str] = []
    for raw in raw_videos:
        if not isinstance(raw, dict) or set(raw) != {"source_uid", "metadata"}:
            raise _ShotRoutingContractError("A routed video record is invalid.")
        uid = _clean_string(raw.get("source_uid"))
        metadata = raw.get("metadata")
        if (
            not uid
            or len(uid) > MAX_IDENTIFIER_CHARS
            or uid in ordered_uids
            or not isinstance(metadata, dict)
            or _metadata_contains_private_media(metadata)
        ):
            raise _ShotRoutingContractError(
                "A routed video address is empty/duplicated or exposes media."
            )
        ordered_uids.append(uid)
        videos.append({"source_uid": uid, "metadata": copy.deepcopy(metadata)})
    if set(raw_media) != set(ordered_uids):
        raise _ShotRoutingContractError(
            "Picker routing metadata and media addresses do not match."
        )
    media: Dict[str, str] = {}
    for uid in ordered_uids:
        value_at_uid = raw_media.get(uid)
        if not isinstance(value_at_uid, str) or not value_at_uid:
            raise _ShotRoutingContractError("A routed video has no media value.")
        media[uid] = value_at_uid
    known = set(ordered_uids)
    if any(uid not in known for shot in shots for uid in shot["selected_source_uids"]):
        raise _ShotRoutingContractError(
            "A Picker shot addresses unpublished video media."
        )
    if _clean_string(value.get("metadata_sha256")) != _canonical_sha256(
        {
            "channel_uuid": channel,
            "generation": generation,
            "shots": shots,
            "ordered_videos": videos,
        }
    ):
        raise _ShotRoutingContractError("Picker routing metadata hash does not match.")
    descriptors = [
        {
            "source_uid": uid,
            "media_value_sha256": hashlib.sha256(
                media[uid].encode("utf-8")
            ).hexdigest(),
        }
        for uid in ordered_uids
    ]
    if _clean_string(value.get("media_sha256")) != _canonical_sha256(
        {"media_descriptors": descriptors}
    ):
        raise _ShotRoutingContractError("Picker routing media hash does not match.")
    return {
        "schema": PICKER_SHOT_ROUTING_SNAPSHOT_SCHEMA,
        "version": PICKER_SHOT_ROUTING_SNAPSHOT_VERSION,
        "publisher_instance_uuid": publisher,
        "channel_uuid": channel,
        "generation": generation,
        "metadata_sha256": _clean_string(value.get("metadata_sha256")),
        "media_sha256": _clean_string(value.get("media_sha256")),
        "shots": shots,
        "ordered_videos": videos,
        "media_by_source_uid": media,
    }


def _select_routed_shot(
    snapshot: Dict[str, Any],
    current_shot: Any,
) -> Dict[str, Any]:
    current = _normalize_shot_selection(current_shot)
    shots = snapshot["shots"]
    selected: Dict[str, Any] | None = None
    if current["shot_uuid"]:
        selected = next(
            (
                shot
                for shot in shots
                if shot["shot_uuid"] == current["shot_uuid"]
            ),
            None,
        )
        if selected is None:
            raise _ShotRoutingContractError(
                "The selected shot is not present in the connected channel."
            )
    else:
        selected = next(
            (
                shot
                for shot in shots
                if int(shot["number"]) == int(current["number"])
            ),
            shots[0],
        )
    return {
        "shot_uuid": selected["shot_uuid"],
        "channel_uuid": snapshot["channel_uuid"],
        "name": selected["name"],
        "number": selected["number"],
        "selected_source_uids": list(selected["selected_source_uids"]),
    }


def _shot_catalog_from_snapshot(snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        {
            "shot_uuid": shot["shot_uuid"],
            "channel_uuid": snapshot["channel_uuid"],
            "name": shot["name"],
            "number": shot["number"],
            "selected_source_uids": list(shot["selected_source_uids"]),
        }
        for shot in snapshot["shots"]
    ]


def _shot_catalog_from_exact_snapshot(
    snapshot: Dict[str, Any],
    catalog: Dict[str, Any],
    previous: Any,
) -> List[Dict[str, Any]]:
    """Keep full selector choices while one exact Shot supplies media facts."""
    if snapshot["channel_uuid"] != catalog["channel_uuid"]:
        raise _ShotRoutingContractError("Exact Shot snapshot and selector channels differ.")
    previous_by_uuid = {row["shot_uuid"]: row for row in _normalize_shot_catalog(previous)
        if row["channel_uuid"] == snapshot["channel_uuid"]}
    exact_by_uuid = {row["shot_uuid"]: row for row in snapshot["shots"]}
    catalog_by_uuid = {row["shot_uuid"]: row for row in catalog["shots"]}
    for shot_uuid, row in exact_by_uuid.items():
        expected = catalog_by_uuid.get(shot_uuid)
        if expected is None or any(row[key] != expected[key] for key in ("number", "name")):
            raise _ShotRoutingContractError("Exact Shot snapshot and selector metadata differ.")
    return [{"shot_uuid": row["shot_uuid"], "channel_uuid": catalog["channel_uuid"],
        "name": row["name"], "number": row["number"],
        "selected_source_uids": list(exact_by_uuid.get(row["shot_uuid"],
            previous_by_uuid.get(row["shot_uuid"], {})).get("selected_source_uids", []))}
        for row in catalog["shots"]]


def _compact_catalog_from_snapshot(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    shots = [
        {
            "shot_uuid": shot["shot_uuid"],
            "number": shot["number"],
            "name": shot["name"],
            "revision": shot["revision"],
        }
        for shot in snapshot["shots"]
    ]
    contract = {
        "channel_uuid": snapshot["channel_uuid"],
        "generation": snapshot["generation"],
        "shots": shots,
    }
    return {
        "schema": SHOT_ROUTING_CATALOG_SCHEMA,
        "version": SHOT_ROUTING_CATALOG_VERSION,
        "publisher_instance_uuid": snapshot["publisher_instance_uuid"],
        **contract,
        "metadata_sha256": _canonical_sha256(contract),
    }


def _catalog_routing_projection(catalog: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "publisher_instance_uuid": catalog["publisher_instance_uuid"],
        "channel_uuid": catalog["channel_uuid"],
        "generation": catalog["generation"],
        "metadata_sha256": catalog["metadata_sha256"],
    }


def _assert_monotonic_shot_catalog(
    previous: Any,
    catalog: Dict[str, Any],
) -> None:
    current = _normalize_shot_catalog_routing(previous)
    if not current:
        return
    if current["channel_uuid"] and current["channel_uuid"] != catalog["channel_uuid"]:
        raise _ShotRoutingContractError(
            "ImageAsset shot catalog channel changed unexpectedly."
        )
    if (
        current["publisher_instance_uuid"]
        and current["publisher_instance_uuid"] != catalog["publisher_instance_uuid"]
    ):
        raise _ShotRoutingContractError(
            "ImageAsset shot catalog duplicate/replaced publisher was rejected."
        )
    previous_generation = int(current["generation"])
    generation = int(catalog["generation"])
    if generation < previous_generation:
        raise _ShotRoutingContractError("ImageAsset shot catalog generation is stale.")
    if (
        generation == previous_generation
        and previous_generation
        and current.get("metadata_sha256")
        and current["metadata_sha256"] != catalog["metadata_sha256"]
    ):
        raise _ShotRoutingContractError(
            "ImageAsset shot catalog reused one generation with different data."
        )


def _routing_projection(
    snapshot: Dict[str, Any],
    selected_source_uids: List[str],
) -> Dict[str, Any]:
    return {
        "publisher_instance_uuid": snapshot["publisher_instance_uuid"],
        "channel_uuid": snapshot["channel_uuid"],
        "generation": snapshot["generation"],
        "metadata_sha256": snapshot["metadata_sha256"],
        "media_sha256": snapshot["media_sha256"],
        "media_count": len(selected_source_uids),
        "media_order_sha256": _canonical_sha256(
            {"selected_source_uids": selected_source_uids}
        ),
    }


def _assert_monotonic_shot_route(
    previous: Any,
    snapshot: Dict[str, Any],
    *,
    label: str,
) -> None:
    current = _normalize_shot_routing(previous)
    if not current:
        return
    publisher = snapshot["publisher_instance_uuid"]
    channel = snapshot["channel_uuid"]
    if current["channel_uuid"] and current["channel_uuid"] != channel:
        raise _ShotRoutingContractError(f"{label} channel changed unexpectedly.")
    if (
        current["publisher_instance_uuid"]
        and current["publisher_instance_uuid"] != publisher
    ):
        raise _ShotRoutingContractError(
            f"{label} duplicate/replaced publisher was rejected."
        )
    previous_generation = int(current["generation"])
    generation = int(snapshot["generation"])
    if generation < previous_generation:
        raise _ShotRoutingContractError(f"{label} generation is stale.")
    if generation == previous_generation and previous_generation:
        for key in ("metadata_sha256", "media_sha256"):
            previous_hash = current.get(key)
            if previous_hash and previous_hash != snapshot[key]:
                raise _ShotRoutingContractError(
                    f"{label} reused one generation with different data."
                )


def _shot_image_payload_from_snapshot(
    snapshot: Dict[str, Any],
    shot: Dict[str, Any],
) -> tuple[Dict[str, Any], List[str]]:
    by_uid = {
        item["source_uid"]: item for item in snapshot["ordered_assets"]
    }
    ordered_images: List[Dict[str, Any]] = []
    verified_assets: List[Dict[str, Any]] = []
    imported_images: List[Dict[str, Any]] = []
    media: List[str] = []
    for selection_order, source_uid in enumerate(
        shot["selected_source_uids"], start=1
    ):
        source = by_uid[source_uid]
        metadata = copy.deepcopy(source["metadata"])
        metadata["source_uid"] = source_uid
        metadata["order_key"] = source_uid
        metadata["selection_order"] = selection_order
        ordered_images.append(copy.deepcopy(metadata))
        if (
            metadata.get("verified_asset") is True
            and _clean_string(metadata.get("source_kind")).casefold()
            == "project"
        ):
            verified_assets.append(copy.deepcopy(metadata))
        else:
            imported_images.append(copy.deepcopy(metadata))
        media.append(snapshot["media_by_source_uid"][source_uid])
    first_metadata = (
        ordered_images[0] if ordered_images else {}
    )
    payload = {
        "schema": "hmb-image-asset-library-binding",
        "version": 2,
        "mode": "image_asset",
        "project_id": _clean_string(snapshot.get("project_id", first_metadata.get("project_id"))),
        "project_uid": _clean_string(
            first_metadata.get("project_uid")
            or first_metadata.get("asset_project_uid")
        ),
        "project_root": "",
        "selection_id": _canonical_sha256(
            {
                "channel_uuid": snapshot["channel_uuid"],
                "generation": snapshot["generation"],
                "shot_uuid": shot["shot_uuid"],
                "selected_source_uids": shot["selected_source_uids"],
            }
        ),
        "ordered_images": ordered_images,
        "verified_assets": verified_assets,
        "selected_assets": verified_assets,
        "imported_images": imported_images,
    }
    return payload, media


def _prompt_image_display_path(reference: Any) -> str:
    path = _clean_string(reference)
    if len(path) > 4096 or re.match(r"^(?:data|blob|[A-Za-z][A-Za-z0-9+.-]*://)", path, re.IGNORECASE):
        return ""
    return path


def _image_link_notices(value: Any) -> list[dict[str, str]]:
    notices = {}
    for item in value if isinstance(value, list) else ():
        if not isinstance(item, dict):
            continue
        uid = _clean_string(item.get("uid"))[:512]
        if uid:
            notices[uid] = {"uid": uid, "label": _clean_string(item.get("label"))[:256],
                            "path": _prompt_image_display_path(item.get("path"))}
    return list(notices.values())[-MAX_IMAGES:]


def _remember_image_link_notices(state: Dict[str, Any], lost: set[str]) -> None:
    previous = state.get("image_link_notices", [])
    new = [{"uid": _image_asset_row_uid(row), "label": row.get("label"),
            "path": row.get("asset_last_source_path") or row.get("asset_path")}
           for row in state["images"]
           if row.get("asset_source_unavailable") or _image_asset_row_uid(row) in lost]
    if new:
        state["image_link_notices"] = _image_link_notices([*previous, *new])


def _project_unavailable_prompt_images(state: Dict[str, Any], missing: Dict[str, str]) -> None:
    for row in state["images"]:
        uid = _image_asset_row_uid(row)
        if uid not in missing:
            row.pop("asset_source_unavailable", None)
            continue
        row["asset_source_unavailable"] = True
        path = _prompt_image_display_path(missing[uid] or row.get("asset_last_source_path") or row.get("asset_path"))
        if path:
            row["asset_last_source_path"] = path


def _restore_shared_image_row_identity(state, selected_source_uids, aliases):
    """Keep the authored row when workflow loading proves its new file identity."""
    rows = [*state["images"], *state["image_asset"]["dormant_asset_rows"]]
    existing = {_image_asset_row_uid(row) for row in rows}
    selected = set(selected_source_uids)
    for row in rows:
        old = _image_asset_row_uid(row)
        new = aliases.get(old)
        if new not in selected or new in existing:
            continue
        row["asset_source_uid"] = new
        row["asset_library_id"] = new.removeprefix("project:") if new.startswith("project:") else ""
        existing.add(new)


def _same_griptape_input_file(first: Path, second: Path | None) -> bool:
    if second is None:
        return False
    if first == second:
        return True
    try:
        if first.samefile(second):
            return True
        # A copied workflow can resolve {inputs} inside its own folder while
        # {project_dir}/inputs still points at the byte-identical project copy.
        one, two = first.stat(), second.stat()
        if one.st_size != two.st_size or not 0 < one.st_size <= 64 * 1024 * 1024:
            return False
        with first.open("rb") as left, second.open("rb") as right:
            for chunk in iter(lambda: left.read(256 * 1024), b""):
                if chunk != right.read(len(chunk)):
                    return False
            after_one, after_two = first.stat(), second.stat()
            return (not right.read(1)
                    and (after_one.st_size, after_one.st_mtime_ns) == (one.st_size, one.st_mtime_ns)
                    and (after_two.st_size, after_two.st_mtime_ns) == (two.st_size, two.st_mtime_ns))
    except OSError:
        return False


def _restore_external_macro_row_authoring(
    state: Dict[str, Any], snapshot: Dict[str, Any], shot: Dict[str, Any],
    *, unavailable: bool = False, workflow: Any = None,
) -> tuple[set[str], set[str]]:
    """Recover authored rows when the live Shot resolves the same local file."""
    visible = state["images"]
    dormant = state["image_asset"]["dormant_asset_rows"]

    def by_source(rows):
        return {_image_asset_row_uid(row): row for row in rows
                if row.get("asset_source_kind") == "user" and not row.get("asset_verified")}

    visible_by_uid, dormant_by_uid = by_source(visible), by_source(dormant)
    old_rows = {**dormant_by_uid, **visible_by_uid}
    active_uids = set(shot["selected_source_uids"])
    if not old_rows.keys() - active_uids:
        return set(), set()

    from griptape_nodes.files.file import File, FileLoadError
    from _hmb_project import production_project_path_identity, relocate_production_projects_path

    def resolve(reference: str) -> Path | None:
        try:
            file = File(reference, workflow=workflow) if workflow is not None else File(reference)
            path = Path(file.resolve())
            # A verified file may live in a folder with literal braces. For
            # unavailable media, keep rejecting unresolved macro spellings.
            if path.is_absolute() and (not unavailable or "{" not in str(path)):
                canonical = path.resolve(strict=not unavailable)
                if unavailable or canonical.is_file():
                    return canonical
        except (FileLoadError, OSError, ValueError, RuntimeError, KeyError):
            pass
        return None

    def import_uid(kind: str, reference: str) -> str:
        return "import:" + hashlib.sha256(f"{kind}\n{reference}".encode("utf-8")).hexdigest()[:24]

    aliases: Dict[str, List[str]] = {}
    for source in snapshot["ordered_assets"]:
        uid = source["source_uid"]
        metadata = source["metadata"]
        if uid not in active_uids or metadata.get("source_kind") != "user" or metadata.get("verified_asset"):
            continue
        reference = snapshot["media_by_source_uid"][uid]
        if len(reference) > 4096 or not re.match(r"^\{[A-Za-z_][A-Za-z0-9_]*\}[/\\]", reference):
            continue
        if uid != import_uid("artifact", reference):
            continue
        canonical = resolve(reference)
        if canonical is None:
            continue
        canonical_path = canonical.as_posix()
        # Windows may resolve the same mapped source to its physical UNC spelling.
        path_spellings = {
            canonical_path,
            relocate_production_projects_path(canonical_path),
            production_project_path_identity(canonical),
        }
        candidates = {import_uid("path", path.casefold()) for path in path_spellings}
        inputs = re.fullmatch(r"\{inputs\}(?P<tail>[/\\].+)", reference)
        project = re.fullmatch(r"\{project_dir\}[/\\]inputs(?P<tail>[/\\].+)", reference)
        alternate = ("{project_dir}/inputs" + inputs["tail"] if inputs else
                     "{inputs}" + project["tail"] if project else "")
        if alternate:
            alternate_uid = import_uid("artifact", alternate)
            if (alternate_uid in old_rows and alternate_uid not in active_uids
                    and _same_griptape_input_file(canonical, resolve(alternate))):
                candidates.add(alternate_uid)
        for old_uid in (candidates & old_rows.keys()) - active_uids:
            aliases.setdefault(old_uid, []).append(uid)

    restored: set[str] = set()
    replacements: Dict[str, List[str]] = {}
    for old_uid, matches in aliases.items():
        if len(matches) == 1:
            replacements.setdefault(matches[0], []).append(old_uid)
    retired: set[str] = set()
    for uid, previous_uids in replacements.items():
        previous_visible = [row_uid for row_uid in visible_by_uid if row_uid in previous_uids]
        previous_authored = [row_uid for row_uid in previous_uids if not _external_image_authoring_is_blank(old_rows[row_uid])]
        if len(previous_visible) > 1 or len(previous_authored) > 1:
            continue
        current = old_rows.get(uid)
        if current is None:
            source_uid = (previous_visible or previous_authored or previous_uids)[0]
            current = old_rows[source_uid]
            current["asset_source_uid"] = uid
        if previous_authored and _external_image_authoring_is_blank(current):
            old_uid = previous_authored[0]
            _copy_prompt_ui_fields(current, old_rows[old_uid], _EXTERNAL_IMAGE_AUTHORING_FIELDS)
            _pop_dormant_asset_row(dormant, old_uid)
            restored.add(uid)
        retired.update(previous_uids)
    return restored, retired


def _shot_selection_contract(state: Dict[str, Any]) -> Dict[str, Any]:
    shot = _normalize_shot_selection(state.get("shot"))
    image_asset = (
        state.get("image_asset")
        if isinstance(state.get("image_asset"), dict)
        else {}
    )
    picker = state.get("picker") if isinstance(state.get("picker"), dict) else {}
    result: Dict[str, Any] = {
        "schema": SHOT_SELECTION_SCHEMA,
        "version": SHOT_SELECTION_VERSION,
        **shot,
    }
    image_routing = _normalize_shot_routing(image_asset.get("shot_routing"))
    video_routing = _normalize_shot_routing(picker.get("shot_routing"))
    if image_routing:
        result["image_routing"] = image_routing
    if video_routing:
        result["video_routing"] = video_routing
    return result


def _normalized_prompt_catalog_fields(image_asset: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "shot_catalog": _normalize_shot_catalog(image_asset.get("shot_catalog")),
        "shot_catalog_routing": _normalize_shot_catalog_routing(image_asset.get("shot_catalog_routing")),
    }


def _normalized_prompt_sound_controls(state: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "sound_overlays": _normalize_sound_overlays(state.get("sound_overlays")),
        "sound_direction": _verbatim_text(state.get("sound_direction"))[:20000],
        **({"sound_prompt": _verbatim_text(state["sound_prompt"])[:20000]}
           if isinstance(state.get("sound_prompt"), str) else {}),
    }


def _normalize_state(state: Dict[str, Any]) -> Dict[str, Any]:
    try:
        source_sync_revision = int(state.get(SOURCE_SYNC_REVISION_KEY) or 0)
    except Exception:
        source_sync_revision = 0
    source_sync_revision = max(
        0,
        min(MAX_SOURCE_SYNC_REVISION, source_sync_revision),
    )
    try:
        ui_edit_revision = int(state.get(UI_EDIT_REVISION_KEY) or 0)
    except Exception:
        ui_edit_revision = 0
    ui_edit_revision = max(
        0,
        min(MAX_SOURCE_SYNC_REVISION, ui_edit_revision),
    )
    source_intent_fallbacks = _normalize_source_intent_fallbacks(
        state.get(_SOURCE_INTENT_FALLBACKS_KEY)
    )
    for row_group in ("images", "videos"):
        raw_rows = state.get(row_group)
        if not isinstance(raw_rows, list):
            if raw_rows not in (None, ""):
                entry = _source_intent_entry(
                    WIDGET_PARAMETER_NAME,
                    f"readable non-list {row_group} value",
                    raw_rows,
                )
                if entry is not None:
                    source_intent_fallbacks.append(entry)
            continue
        for row_index, raw_row in enumerate(raw_rows, start=1):
            if isinstance(raw_row, dict) or raw_row in (None, ""):
                continue
            entry = _source_intent_entry(
                WIDGET_PARAMETER_NAME,
                f"readable non-object {row_group} row {row_index}",
                raw_row,
            )
            if entry is not None:
                source_intent_fallbacks.append(entry)
    source_intent_fallbacks = _normalize_source_intent_fallbacks(
        source_intent_fallbacks
    )
    videos = _normalize_items(state, "videos", MAX_VIDEOS)

    images = _reconcile_image_target_contract(
        _normalize_items(state, "images", MAX_IMAGES)
    )
    active_images = len(_active_image_rows_for_state(images, state))
    active_videos = sum(1 for item in videos if _is_active_video(item))

    picker_source = state.get("picker") if isinstance(state.get("picker"), dict) else {}
    try:
        matched_images = max(0, int(float(picker_source.get("matched_images") or 0)))
    except Exception:
        matched_images = 0
    picker_markers = picker_source.get("markers") if isinstance(picker_source.get("markers"), list) else []
    picker_frame_metadata = _normalize_frame_metadata(picker_source.get("frame_metadata"))
    picker_contract_errors = [
        _clean_string(item)
        for item in picker_source.get("contract_errors", [])
        if _clean_string(item)
    ] if isinstance(picker_source.get("contract_errors"), list) else []
    try:
        selected_video_count = max(
            0,
            min(
                MAX_VIDEOS,
                int(picker_source.get("selected_video_count") or 0),
            ),
        )
    except Exception:
        selected_video_count = 0
    picker = {
        "enabled": bool(picker_source.get("enabled")),
        "awaiting_data": bool(picker_source.get("awaiting_data")),
        "run_id": _clean_string(picker_source.get("run_id")),
        "selection_id": _clean_string(picker_source.get("selection_id")),
        "selected_video_count": selected_video_count,
        "ordered_video_uids": [
            _clean_string(value)
            for value in (
                picker_source.get("ordered_video_uids")
                if isinstance(picker_source.get("ordered_video_uids"), (list, tuple))
                else []
            )
            if _clean_string(value)
        ][:MAX_VIDEOS],
        "order_managed": bool(picker_source.get("order_managed")),
        "dormant_video_rows": _normalize_dormant_video_rows(
            picker_source.get("dormant_video_rows"),
            managed=True,
        ),
        "dormant_manual_rows": _normalize_dormant_video_rows(
            picker_source.get("dormant_manual_rows"),
            managed=False,
        ),
        MANUAL_VIDEO_CONTEXT_KEY: _normalize_manual_video_context(
            picker_source.get(MANUAL_VIDEO_CONTEXT_KEY)
        ),
        "slot_suppressions": _normalize_picker_slot_suppressions(
            picker_source.get("slot_suppressions")
        ),
        "scene": _clean_string(picker_source.get("scene")),
        "video_path": _clean_string(picker_source.get("video_path")),
        "camera": _clean_string(picker_source.get("camera")),
        "markers": [item for item in picker_markers if isinstance(item, dict)],
        "frame_metadata": picker_frame_metadata,
        "contract_errors": picker_contract_errors,
        "matched_images": matched_images,
        "shot_catalog": _normalize_shot_catalog(
            picker_source.get("shot_catalog")
        ),
        "shot_routing": _normalize_shot_routing(
            picker_source.get("shot_routing")
        ),
    }
    image_asset_source = (
        state.get("image_asset")
        if isinstance(state.get("image_asset"), dict)
        else {}
    )
    try:
        selected_asset_count = max(
            0,
            int(float(image_asset_source.get("selected_assets") or 0)),
        )
    except Exception:
        selected_asset_count = 0
    try:
        verified_asset_count = max(
            0,
            int(float(image_asset_source.get("verified_assets") or 0)),
        )
    except Exception:
        verified_asset_count = 0
    try:
        imported_image_count = max(
            0,
            int(float(image_asset_source.get("imported_images") or 0)),
        )
    except Exception:
        imported_image_count = 0
    image_asset = {
        "enabled": bool(image_asset_source.get("enabled")),
        "project_id": _clean_string(image_asset_source.get("project_id")),
        "project_uid": _clean_string(image_asset_source.get("project_uid")),
        "project_root": _clean_string(image_asset_source.get("project_root")),
        "selection_id": _clean_string(image_asset_source.get("selection_id")),
        "selected_assets": selected_asset_count,
        "verified_assets": verified_asset_count,
        "imported_images": imported_image_count,
        "ordered_source_uids": [
            _clean_string(value)
            for value in (
                image_asset_source.get("ordered_source_uids")
                if isinstance(
                    image_asset_source.get("ordered_source_uids"),
                    (list, tuple),
                )
                else []
            )
            if _clean_string(value)
        ][:MAX_IMAGES],
        "order_managed": bool(image_asset_source.get("order_managed")),
        "dormant_manual_rows": _normalize_dormant_image_rows(
            image_asset_source.get("dormant_manual_rows"),
            asset_rows=False,
        ),
        "dormant_asset_rows": _normalize_dormant_image_rows(
            image_asset_source.get("dormant_asset_rows"),
            asset_rows=True,
        ),
        **_normalized_prompt_catalog_fields(image_asset_source),
        "shot_routing": _normalize_shot_routing(
            image_asset_source.get("shot_routing")
        ),
    }

    normalized = {
        "schema": STATE_SCHEMA,
        "mode": MODE_NAME,
        **({"manual_rebind": _normalize_manual_rebind_notice(state.get("manual_rebind"))}
            if _normalize_manual_rebind_notice(state.get("manual_rebind")) else {}),
        "multi_shot_enabled": state.get("multi_shot_enabled") is True,
        # Dormant editors remain encoded data. Normalizing one visible editor
        # must not parse and rebuild another four source dashboards.
        "shot_documents": _normalize_prompt_shot_documents(state.get("shot_documents")),
        **({"image_link_notices": notices} if (notices := _image_link_notices(state.get("image_link_notices"))) else {}),
        SOURCE_SYNC_REVISION_KEY: source_sync_revision,
        UI_EDIT_REVISION_KEY: ui_edit_revision,
        "image_taxonomy": _image_taxonomy_payload(),
        "shot": _normalize_shot_selection(state.get("shot")),
        "images": images,
        "videos": videos,
        "text": _normalize_text(state),
        **({"analysis_generated_text": generated_text}
            if (generated_text := _normalize_analysis_generated_text(state.get("analysis_generated_text"))) else {}),
        "sound_sources": _normalize_prompt_sound_sources(state.get("sound_sources")),
        **_normalized_prompt_sound_controls(state),
        "sound_connection": {key: copy.deepcopy(value) for key, value in
            (state.get("sound_connection") if isinstance(state.get("sound_connection"), dict) else {}).items()
            if key in {"enabled", "project_id", "revision", "error"}},
        _SOURCE_INTENT_FALLBACKS_KEY: source_intent_fallbacks,
        "ui": _normalize_ui(state),
        "picker": picker,
        "image_asset": image_asset,
        "status": {
            "active_images": active_images,
            "active_videos": active_videos,
            "visible_image_slots": len(images),
            "visible_video_slots": len(videos),
            "max_images": MAX_IMAGES,
            "max_videos": MAX_VIDEOS,
        },
    }
    normalized["speaker_sources"] = _sound_speaker_sources(normalized)
    return normalized


_PROMPT_SOUND_FIELDS = ("role", "purpose", "transcript", "prompt", "target", "in_seconds", "out_seconds",
                       "start_seconds", "gain_db", "enabled", "loop", "lipsync", "ranges")
_PROMPT_AUDIO_SUB_TYPES = ("Apply", "Ignore", "Analysis")

# A standalone cue edits the authored placement once per fresh snapshot.
# Ordinary dialogue and descriptive prose remain verbatim model directions.
_SOUND_RANGE_CUE = re.compile(
    r"(?:(@(?:audio|sound|mix)\d+)\s*[:,·]?\s*)?"
    r"(?:(\d+)\s*번(?:째)?|(첫|두|세|네|다섯)\s*번째)\s*(?:구간|레인지)(?:\s*선택)?[을를은는]?\s*"
    r"(\d+(?:\.\d+)?)\s*초?\s*(늦게|빠르게|일찍)\s*시작(?:하라|해\s*줘|하세요|한다)?[.!]?",
    re.IGNORECASE,
)

_SOUND_SHOT_INTERVAL = re.compile(
    r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:초\s*부터|(?:초\s*)?[~～−–—-])\s*"
    r"(\d+(?:\.\d+)?)\s*초(?:\s*까지)?"
)
_SOUND_QUOTED_TEXT = re.compile(r'“[^”]*”|‘[^’]*’|"[^"\r\n]*"')
_SOUND_SOURCE_CLOCK = re.compile(r"원음|원본|source\s+(?:time|clock|in|out)", re.IGNORECASE)
_SOUND_SENTENCE_END = re.compile(r'[\r\n]+|[.!?。！？]+(?=\s|$|[가-힣])')


def _sound_direction_chunks(direction):
    # Keep indices into the original text. Dialogue can contain punctuation and time codes.
    masked = _SOUND_QUOTED_TEXT.sub(lambda hit: " " * len(hit.group()), direction)
    start = 0
    for boundary in _SOUND_SENTENCE_END.finditer(masked):
        end = boundary.end()
        yield from _sound_timed_clauses(direction[start:end], masked[start:end])
        start = end
    if start < len(direction):
        yield from _sound_timed_clauses(direction[start:], masked[start:])


def _sound_timed_clauses(text, masked):
    # Only split independent timed instructions. Lists of times, alternatives and
    # source-clock notes do not identify separate shot directions.
    spans = list(_SOUND_SHOT_INTERVAL.finditer(masked))
    if len(spans) > 1 and not _SOUND_SOURCE_CLOCK.search(masked):
        parts = list(re.finditer(r"[^,，]*[,，]|[^,，]+$", masked))
        if len(parts) == len(spans) and all(
                part.start() <= span.start() and span.end() <= part.end()
                and re.search(r"\w", masked[span.end():part.end()])
                for part, span in zip(parts, spans)):
            for part in parts:
                yield text[part.start():part.end()], part.group()
            return
    yield text, masked


def _bind_timed_sound_directions(record):
    """Route a timed sentence only to a uniquely matching authored shot range."""
    direction = record.get("prompt")
    ranges = record.get("ranges")
    if not direction or not ranges:
        return
    remaining = []
    assigned = False
    for chunk, unquoted in _sound_direction_chunks(direction):
        intervals = _SOUND_SHOT_INTERVAL.findall(unquoted)
        if len(intervals) != 1 or _SOUND_SOURCE_CLOCK.search(unquoted):
            remaining.append(chunk)
            continue
        start, end = map(float, intervals[0])
        matches = [clip for clip in ranges if end > start and
                   math.isclose(start, clip["start_seconds"], rel_tol=0, abs_tol=0.0005) and
                   math.isclose(end, clip["start_seconds"] + clip["out_seconds"] - clip["in_seconds"],
                                rel_tol=0, abs_tol=0.0005)]
        if len(matches) != 1:
            remaining.append(chunk)
            continue
        matches[0].setdefault("timed_directions", []).append(chunk.strip())
        assigned = True
    if assigned:
        common = "".join(remaining).strip()
        if common:
            record["prompt"] = common
        else:
            record.pop("prompt")


def _apply_sound_range_cues(snapshot, shot, selected_tracks, common_prompt):
    tracks = [row for row in selected_tracks if row["enabled"]]
    if not any(row.get("ranges") for row in tracks):
        return
    directions = [(None, common_prompt), *((row, row.get("prompt", "")) for row in tracks)]
    cues = [(owner, match) for owner, direction in directions for line in direction.splitlines()
            if (match := _SOUND_RANGE_CUE.fullmatch(line.strip())) is not None]
    if not cues:
        return
    tokens = _hmb_sound.public_sound_directions(snapshot, channel_uuid=shot["channel_uuid"], shot_uuid=shot["shot_uuid"])
    by_token = {token["audio"]: row for token, row in zip(tokens, tracks)}
    for owner, match in cues:
        token, number, word, seconds, shift = match.groups()
        row = by_token.get(token.lower()) if token else (owner or (tracks[0] if len(tracks) == 1 else None))
        if owner is not None and row is not owner:
            raise _hmb_sound.SoundError("SOUND_RANGE_TARGET", "이 지시는 같은 음원의 구간만 변경할 수 있습니다.")
        if row is None:
            raise _hmb_sound.SoundError("SOUND_RANGE_TARGET", "구간 지시 앞에 현재 샷의 음원 번호를 입력하세요. 예: @audio1 2번 구간을 0.5초 늦게 시작")
        if not row.get("ranges"):
            continue
        index = int(number) if number else ("첫", "두", "세", "네", "다섯").index(word) + 1
        if not 1 <= index <= len(row.get("ranges", [])):
            raise _hmb_sound.SoundError("SOUND_RANGE_TARGET", "구간 지시가 가리키는 음원과 활성 구간 번호를 확인하세요.")
        clip = row["ranges"][index - 1]
        start = clip["start_seconds"] + float(seconds) * (1 if shift == "늦게" else -1)
        if not 0 <= start <= 86400:
            raise _hmb_sound.SoundError("SOUND_INVALID_TIMING", "지시를 적용한 구간 시작 위치가 샷 타이밍 범위를 벗어났습니다.")
        clip["start_seconds"] = round(start, 9)


def _sound_speaker_sources(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Offer only attached, active sources, keyed independently of row order."""
    image_uids = set(state["image_asset"]["ordered_source_uids"])
    picker = state["picker"]
    video_uids = set(picker["ordered_video_uids"])
    if not image_uids and not video_uids:
        return []
    images, videos, _ = _normal_prompt_visual_rows(state)
    colors_by_video: Dict[str, Dict[str, set[tuple[str, str]]]] = {}
    for marker in picker["markers"]:
        uid, color = _picker_video_uid(marker), _clean_string(marker.get("color"))
        if uid in video_uids and 0 < len(color) <= 64:
            region = (_clean_string(marker.get("asset_id")), _clean_string(marker.get("subject_root")))
            colors_by_video.setdefault(uid, {}).setdefault(color, set()).add(region)
    sources = []
    for image in images:
        uid = _image_asset_row_uid(image)
        if uid not in image_uids or image["image_main_type"] == "Look Reference":
            continue
        token = image["token"]
        label = _public_path_basename(image["label"], token, strip_extension=True)
        sources.append({"kind": "image", "source_id": uid, "reference": token,
                        "label": f"{token} · {label}", "is_mask": False, "colors": []})
    for video in videos:
        uid = _picker_video_uid(video)
        if uid not in video_uids or video["source_type"] == "Lighting / Look Reference":
            continue
        token = video["token"]
        # Picker labels are already stems. A second pass loses version suffixes.
        label = _public_path_basename(
            video["label"], token, strip_extension=video["label"] != video.get("picker_auto_label")
        )
        is_mask = (video.get("picker_speaker_mask") is True
                   or video.get("picker_auto_video_sub_type") == "Mask"
                   or video["video_sub_type"] == "Mask")
        colors = [color for color, regions in colors_by_video.get(uid, {}).items()
                  if len(regions) == 1 and ("", "") not in regions] if is_mask else []
        sources.append({"kind": "video", "source_id": uid, "reference": token,
                        "label": f"{token} · {label}", "is_mask": is_mask, "colors": colors})
    return sources


def _sound_speaker_lookup(state: Dict[str, Any]) -> Dict[tuple[str, str], Dict[str, Any] | None]:
    sources = {}
    for source in state["speaker_sources"]:
        key = (source["kind"], source["source_id"])
        sources[key] = None if key in sources else source
    return sources


def _resolve_sound_speaker(sources, binding: Dict[str, str] | None) -> Dict[str, str] | None:
    if not binding:
        return None
    source = sources.get((binding["kind"], binding["source_id"]))
    if source is None:
        return None
    color = binding["color"]
    if source["is_mask"]:
        return {"source": source["reference"], "mask_color": color} if color in source["colors"] else None
    return {"source": source["reference"]} if not color else None


def _authored_sound_bindings(record: Dict[str, Any]) -> list[Dict[str, str] | None]:
    if "speaker_bindings" in record:
        return record["speaker_bindings"]
    return [record["speaker_binding"]] if "speaker_binding" in record else []


def _sound_range_mode(overlay, audio) -> bool:
    if "range_enabled" in overlay:
        return overlay["range_enabled"]
    # A legacy single trim has no clip to own a speaker. Keep its track
    # assignment and original timing until the artist authors actual ranges.
    return bool(audio.get("ranges"))


def _resolved_sound_speakers(state, audio, sources) -> tuple[list[Dict[str, str]], list[list[Dict[str, str]]]]:
    if audio.get("purpose") not in ("reference", "both"):
        return [], []
    def resolve(record):
        return [result for binding in _authored_sound_bindings(record)
                if (result := _resolve_sound_speaker(sources, binding)) is not None]

    overlay = state["sound_overlays"].get(audio["instance_id"], {})
    if _sound_range_mode(overlay, audio):
        return [], [resolve(clip) for clip in audio.get("ranges", [])]
    return resolve(overlay), []


def _sound_speaker_fields(speakers: list[Dict[str, str]], *, range_target: bool = False) -> Dict[str, Any]:
    if len(speakers) > 1:
        return {"speaker_references": speakers}
    if speakers or range_target:
        return {"speaker_reference": speakers[0] if speakers else None}
    return {}


def _common_sound_prompt(state: Dict[str, Any], rows: list[Dict[str, Any]]) -> tuple[str, str]:
    # The shared direction is shown only in the lowest stable track ID.
    # Editing or clearing that row's replacement suppresses the shared text.
    owner = min(rows, key=lambda row: row["instance_id"], default={})
    if "prompt" in owner:
        return "", ""
    if "sound_prompt" in state:
        return "sound_prompt", state["sound_prompt"]
    if state.get("sound_direction"):
        return "sound_direction", state["sound_direction"]
    return "", ""


def _prompt_audio_sub_type(row: Dict[str, Any]) -> str:
    subtype = row.get("audio_sub_type")
    if subtype in _PROMPT_AUDIO_SUB_TYPES:
        return subtype
    return "Ignore" if row.get("enabled") is False else "Apply"


def _sound_concat_controls(state, tracks):
    """Project the selected Shot's authored controls onto one contiguous WAV."""
    def conflict(detail):
        raise _hmb_sound.SoundError("SOUND_CONCAT_PROMPT_CONFLICT", f"Prompt에서 {detail} 원본 음원은 유지됩니다.")

    overlays = [state["sound_overlays"].get(track["instance_id"], {}) for track in tracks]
    rows = [{**track, **overlay} for track, overlay in zip(tracks, overlays)]
    for row in rows:
        if row.get("range_enabled") is False:
            row.pop("ranges", None)  # Dormant clips cannot veto a join with stale cues.
    common = state.get("sound_prompt", state.get("sound_direction", ""))
    if common and "prompt" in min(rows, key=lambda row: row["instance_id"]):
        conflict("공통 음원 지시와 개별 지시를 정리한 뒤 연결하세요.")
    # Numbered cues still refer to the old set of sources/ranges. Never let
    # the ordinary Prompt refresh silently apply them to a different clip.
    directions = [common, *(row.get("prompt", "") for row in rows),
                  *(clip.get("prompt", "") for row in rows for clip in row.get("ranges", []))]
    if any(_SOUND_RANGE_CUE.fullmatch(line.strip()) or re.search(r"@(?:audio|sound|mix)\d+", line, re.I)
           for direction in directions for line in direction.splitlines()):
        conflict("음원 번호와 구간 번호를 지정한 지시를 먼저 확인하세요.")
    if not any(overlays) and not any(row.get("ranges") or "prompt" in row for row in rows):
        return None

    controls = {}
    clips, transcripts = [], []
    offset = 0.0
    use_ranges = False
    for raw, overlay, row in zip(tracks, overlays, rows):
        if (_prompt_audio_sub_type(row) != "Apply" or row["loop"]
                or (overlay.get("range_enabled") is not False and any(overlay.get("pending_range_speaker_bindings", [])))):
            conflict("모든 음원을 적용으로 설정하고 반복 및 미완성 화자 구간을 확인하세요.")
        shared = {key: row[key] for key in ("role", "purpose", "target")}
        shared["lipsync"] = _hmb_sound.effective_sound_lipsync(row)
        # The WAV already incorporates each Sound Library gain. Only a common
        # additional gain can be represented by a single resulting track.
        shared["gain_db"] = round(row["gain_db"] - raw["gain_db"], 9)
        if (controls and shared != controls) or not -60 <= shared["gain_db"] <= 12:
            conflict("음원 유형, 출력, 대상, 립싱크와 추가 음량을 동일하게 설정하세요.")
        controls = shared
        if row["transcript"] and not (row.get("prompt") == "" and "transcript" not in overlay):
            transcripts.append(row["transcript"])
        begin = raw["in_seconds"]
        end = raw["out_seconds"] if raw["out_seconds"] is not None else raw["duration_seconds"]
        # The decoder may remove compressed-stream padding. Rebase the source
        # clock using the measured PCM length while retaining authored Shot time.
        duration = raw.get("_concat_duration_seconds", end - begin)
        range_mode = _sound_range_mode(overlay, row)
        reset_timing = overlay.get("range_enabled") is False or row.get("ranges") == []
        if reset_timing:
            # Range OFF clears Prompt timing. The decoder has already applied
            # Sound Library's own source trims to the concatenated WAV.
            row.update(start_seconds=0, in_seconds=begin, out_seconds=end, ranges=[])
        ranges = row.get("ranges")
        for item in ranges or [row]:
            bindings = _authored_sound_bindings(item) if ranges or not range_mode else []
            placed = bool(ranges) or ("start_seconds" in overlay and not reset_timing)
            start = item["start_seconds"] if placed else offset
            left = item["in_seconds"] - begin
            right = item["out_seconds"] if item["out_seconds"] is not None else raw["duration_seconds"]
            right = duration if right == end else right - begin
            if not 0 <= left < right <= duration + 1e-6:
                conflict("음원 사용 구간이 연결할 원본 범위 안에 있는지 확인하세요.")
            clip = {"in_seconds": offset + left, "out_seconds": offset + min(duration, right), "start_seconds": start}
            if bindings:
                clip["speaker_bindings"] = copy.deepcopy(bindings)
            prompts = [row["prompt"]] if "prompt" in row else []
            if ranges and "prompt" in item:
                prompts.append(item["prompt"])
            if prompts:
                clip["prompt"] = "\n".join(prompts)
                if len(clip["prompt"]) > 20000:
                    conflict("합칠 구간 지시를 20,000자 이내로 줄이세요.")
            use_ranges |= bool(bindings or prompts or ranges or left or right != duration or start != offset)
            clips.append(clip)
        offset += duration
    # Keep a common authored preference. If only dormant Prompt switches
    # differ, retain Sound's original setting rather than writing execution state.
    controls["lipsync"] = (rows[0]["lipsync"] if all(r["lipsync"] == rows[0]["lipsync"] for r in rows)
                            else tracks[0]["lipsync"])
    controls["transcript"] = "\n".join(transcripts)
    if len(controls["transcript"]) > 20000:
        conflict("합칠 대사를 20,000자 이내로 줄이세요.")
    if use_ranges:
        if controls["target"]:
            conflict("구간별 화자와 기존 문자 대상을 함께 사용할 수 없습니다. 화자를 구간별로 지정하세요.")
        controls["ranges"] = _hmb_sound.normalize_sound_ranges(clips, offset)
    return controls


def _normalize_sound_overlays(value: Any) -> Dict[str, Any]:
    """Authored controls only; a widget can never supply a sound path or hash."""
    if not isinstance(value, dict):
        return {}
    result = {}
    for instance, raw in list(value.items())[:_hmb_sound.MAX_TRACKS]:
        if not isinstance(instance, str) or not instance or len(instance) > 128 or not isinstance(raw, dict):
            continue
        row = {}
        if type(raw.get("range_enabled")) is bool:
            row["range_enabled"] = raw["range_enabled"]
        if "pending_range_speaker_bindings" in raw:
            row["pending_range_speaker_bindings"] = _hmb_sound.normalize_sound_speaker_bindings(
                raw["pending_range_speaker_bindings"])
        for field in _PROMPT_SOUND_FIELDS:
            if field not in raw:
                continue
            item = raw[field]
            if field == "ranges":
                row[field] = [] if item == [] else _hmb_sound.normalize_sound_ranges(item)
            elif field in {"enabled", "loop", "lipsync"}:
                if type(item) is bool:
                    row[field] = item
            elif field in {"in_seconds", "out_seconds", "start_seconds", "gain_db"}:
                if item is None and field == "out_seconds":
                    row[field] = None
                elif type(item) in {int, float} and math.isfinite(item):
                    row[field] = item
            elif isinstance(item, str):
                row[field] = item[:20000 if field in {"transcript", "prompt"} else 512]
        subtype = raw.get("audio_sub_type")
        if subtype in _PROMPT_AUDIO_SUB_TYPES:
            row["audio_sub_type"] = subtype
            row.pop("enabled", None)
        if "speaker_bindings" in raw:
            row["speaker_bindings"] = _hmb_sound.normalize_sound_speaker_bindings(raw["speaker_bindings"])
        elif "speaker_binding" in raw:
            binding = _hmb_sound.normalize_sound_speaker_binding(raw["speaker_binding"])
            if raw["speaker_binding"] is None or binding:
                row["speaker_binding"] = binding
        if row:
            result[instance] = row
    return result


def _normalize_prompt_sound_sources(value: Any) -> List[Dict[str, Any]]:
    allowed = ("instance_id", "source_uid", "name", "audio", "duration_seconds", *_PROMPT_SOUND_FIELDS)
    sources = []
    for row in (value if isinstance(value, list) else [])[:_hmb_sound.MAX_TRACKS]:
        if not isinstance(row, dict) or not isinstance(row.get("instance_id"), str):
            continue
        source = {key: copy.deepcopy(row[key]) for key in allowed if key in row and key != "ranges"}
        source.setdefault("role", _hmb_sound.DEFAULT_ROLE)
        source["audio_sub_type"] = _prompt_audio_sub_type(row)
        if "ranges" in row:
            try:
                clips = [] if row["ranges"] == [] else _hmb_sound.normalize_sound_ranges(row["ranges"])
            except _hmb_sound.SoundError:
                # This is an editor preview cache. Execution obtains timing
                # anew from the connected Sound snapshot and authored overlay.
                pass
            else:
                source["ranges"] = [dict(range_number=i, **clip) for i, clip in enumerate(clips, 1)]
        sources.append(source)
    return sources


def _prompt_document_key(shot: Any) -> str:
    selected = _normalize_shot_selection(shot)
    if selected["channel_uuid"] and selected["shot_uuid"]:
        return selected["channel_uuid"] + "/" + selected["shot_uuid"]
    return "__unbound__"


def _normalize_prompt_shot_documents(value: Any) -> Dict[str, str]:
    if not isinstance(value, dict):
        return {}
    result: Dict[str, str] = {}
    for key, document in value.items():
        if not isinstance(key, str) or len(key) > 300 or "\x00" in key:
            continue
        if key != "__unbound__" and len(key.split("/")) != 2:
            continue
        if isinstance(document, dict):
            document = _json_dumps({k: v for k, v in document.items() if k != "shot_documents"})
        if isinstance(document, str) and document:
            result[key] = document
    return result


def _store_prompt_shot_document(state: Dict[str, Any]) -> Dict[str, Any]:
    if state.get("multi_shot_enabled") is not True:
        return state
    documents = _normalize_prompt_shot_documents(state.get("shot_documents"))
    payload = {key: value for key, value in state.items() if key not in {"shot_documents", "disabled", "manual_rebind"}}
    documents[_prompt_document_key(state.get("shot"))] = _json_dumps(payload)
    state["shot_documents"] = documents
    return state


def _prompt_authoring_sync_fingerprint(value: Any) -> str:
    state = _normalize_state(value if isinstance(value, dict) else _parse_state(value))
    return _canonical_sha256({key: item for key, item in state.items()
        if key not in {"ui", "shot_documents", "manual_rebind", SOURCE_SYNC_REVISION_KEY, UI_EDIT_REVISION_KEY}})


def _prompt_document_intent_fingerprint(value: Any) -> str:
    state = _normalize_state(value if isinstance(value, dict) else _parse_state(value))
    return _canonical_sha256({"document": _prompt_document_key(state.get("shot")),
        **{key: state.get(key) for key in ("images", "videos", "text", "sound_overlays", "sound_direction", "sound_prompt", _SOURCE_INTENT_FALLBACKS_KEY)}})


def _prompt_same_authoring_write(previous: Any, incoming: Any) -> bool:
    """UI-only writes cannot hide an edit to a dormant Shot document."""
    before = previous if isinstance(previous, dict) else _parse_state(previous)
    after = incoming if isinstance(incoming, dict) else _parse_state(incoming)
    if _prompt_authoring_sync_fingerprint(before) != _prompt_authoring_sync_fingerprint(after):
        return False
    old_docs = _normalize_prompt_shot_documents(before.get("shot_documents"))
    new_docs = _normalize_prompt_shot_documents(after.get("shot_documents"))
    return old_docs.keys() == new_docs.keys() and all(old_docs[key] == new_docs[key] or
        _prompt_authoring_sync_fingerprint(old_docs[key]) == _prompt_authoring_sync_fingerprint(new_docs[key])
        for key in old_docs)


def _prompt_page_only_write(previous: Any, incoming: Any, *, read=_parse_state) -> bool:
    """Recognize a durable editor-page move, without treating it as Run.

    Compare the requested page with the already saved document, including all
    authored controls. A combined edit+selection, changed source proof or stale
    document is deliberately left on the normal synchronization path.
    """
    before = read(previous) if not isinstance(previous, dict) else previous
    after = read(incoming) if not isinstance(incoming, dict) else incoming
    if not before.get("multi_shot_enabled") or not after.get("multi_shot_enabled"):
        return False
    selected = _normalize_shot_selection(after.get("shot"))
    same_page = _prompt_document_key(before.get("shot")) == _prompt_document_key(selected)
    if same_page:
        # Expanding/collapsing the active row only changes one UI flag. Replay
        # it against the accepted document before the full byte comparison.
        ui = after.get("ui")
        if not isinstance(ui, dict) or not isinstance(before.get("ui"), dict):
            return False
        expanded = ui.get("shot_editor_expanded")
        if type(expanded) is not bool or expanded is before["ui"].get("shot_editor_expanded"):
            return False
        if _store_prompt_shot_document(before.copy()).get("shot_documents") != before.get("shot_documents"):
            return False  # A stale active archive needs a semantic comparison too.
        expected = {**before, "ui": {**before["ui"], "shot_editor_expanded": expanded}}
    else:
        if not any(item["channel_uuid"] == selected["channel_uuid"] and
                   item["shot_uuid"] == selected["shot_uuid"]
                   for item in _verified_prompt_shot_catalog(before)):
            return False
        expected = _select_prompt_shot_document(copy.deepcopy(before), selected)
    # A canonical page turn advances only the UI revision. Replay that one
    # field and the normal page archive, then compare the entire serialized
    # request (including every dormant Shot). No dict equality: False and 0
    # must stay distinct. All other writes retain the full semantic checks.
    revision = after.get(UI_EDIT_REVISION_KEY)
    if (type(previous) is str and type(incoming) is str and before.get("multi_shot_enabled") is True
            and type(revision) is int and type(expected.get(UI_EDIT_REVISION_KEY)) is int
            and expected[UI_EDIT_REVISION_KEY] < revision <= MAX_SOURCE_SYNC_REVISION):
        projected = expected.copy()
        projected[UI_EDIT_REVISION_KEY] = revision
        if _json_dumps(_store_prompt_shot_document(projected)) == incoming:
            try:
                incoming.encode("utf-8")
            except UnicodeEncodeError:
                pass  # Let the existing fingerprint validation handle malformed text.
            else:
                return True
    if same_page:
        return False
    if _prompt_authoring_sync_fingerprint(expected) != _prompt_authoring_sync_fingerprint(after):
        return False
    _store_prompt_shot_document(expected)
    # The outgoing visible document can legitimately acquire the latest clocks
    # when the browser stores it. No authored sibling edit may be discarded.
    expected_docs = _normalize_prompt_shot_documents(expected.get("shot_documents"))
    incoming_docs = _normalize_prompt_shot_documents(after.get("shot_documents"))
    if expected_docs.keys() != incoming_docs.keys():
        return False
    return all(expected_docs[key] == incoming_docs[key] or
        _prompt_authoring_sync_fingerprint(expected_docs[key]) ==
        _prompt_authoring_sync_fingerprint(incoming_docs[key]) for key in expected_docs)


def _select_prompt_shot_document(state: Dict[str, Any], selected: Any) -> Dict[str, Any]:
    """Switch only the editing projection; every UUID retains its own inputs."""
    selected = _normalize_shot_selection(selected)
    if state.get("multi_shot_enabled") is not True:
        state["shot"] = selected
        return state
    return _project_normalized_prompt_shot(_normalize_state(state), selected)


def _read_archived_prompt_shot(state: Dict[str, Any], documents: Dict[str, str],
                               current_key: str, key: str) -> Dict[str, Any]:
    saved = _parse_state(documents.get(key, ""))
    # The first chosen Shot adopts pre-publisher work. A read-only lookup
    # need not serialize the outgoing editor to decide if any sibling exists.
    if not saved and current_key == "__unbound__" and not any(k != current_key for k in documents):
        return {k: v for k, v in state.items() if k != "shot_documents"}
    return saved


def _project_normalized_prompt_shot(state: Dict[str, Any], selected: Dict[str, Any]) -> Dict[str, Any]:
    """Consume a private normalized multi-Shot state and normalized selection."""
    key = _prompt_document_key(selected)
    current_key = _prompt_document_key(state.get("shot"))
    if key == current_key:
        # The visible body already durably owns this active Shot. A catalog
        # acknowledgement must not copy the outer source/UI clocks into its
        # saved document: that document-only difference would advance the
        # outer source clock on every identical catalog callback forever.
        state["shot"] = selected
        return state
    state = _store_prompt_shot_document(state)
    documents = state["shot_documents"]
    saved = _read_archived_prompt_shot(state, documents, current_key, key)
    target = _normalize_state(saved or _default_widget_state())
    target["multi_shot_enabled"] = True
    target["shot_documents"] = documents
    target["shot"] = selected
    for revision in (SOURCE_SYNC_REVISION_KEY, UI_EDIT_REVISION_KEY):
        target[revision] = state[revision]
    for owner, fields in (("image_asset", ("shot_catalog", "shot_catalog_routing")), ("picker", ("shot_catalog",))):
        for field in fields:
            target[owner][field] = copy.deepcopy(state.get(owner, {}).get(field, [] if field == "shot_catalog" else {}))
    return target


def _prompt_shot_sound_input(state: Dict[str, Any], channel_uuid: Any, shot_uuid: Any) -> Dict[str, Any]:
    """Read current authoring for a Sound lookup without rebuilding or storing media rows."""
    asset = state.get("image_asset") if isinstance(state.get("image_asset"), dict) else {}
    controls = _normalized_prompt_sound_controls(state)
    catalog = _verified_prompt_shot_catalog({"image_asset": _normalized_prompt_catalog_fields(asset)})
    selected = next((row for row in catalog
        if row["channel_uuid"] == channel_uuid and row["shot_uuid"] == shot_uuid), None)
    if selected is None:
        raise _hmb_sound.SoundError("SOUND_SHOT_MISMATCH", "현재 Prompt에 존재하는 샷의 사운드를 요청하세요.")
    current_key = _prompt_document_key(_normalize_shot_selection(state.get("shot")))
    key = _prompt_document_key(selected)
    if key != current_key:
        if state.get("multi_shot_enabled") is not True:
            raise RuntimeError("Legacy Prompt owns a different Shot.")
        documents = _normalize_prompt_shot_documents(state.get("shot_documents"))
        saved = _read_archived_prompt_shot(
            {"image_asset": asset, **controls}, documents, current_key, key)
        asset = saved.get("image_asset") if isinstance(saved.get("image_asset"), dict) else {}
        controls = _normalized_prompt_sound_controls(saved)
    return {"shot": _normalize_shot_selection(selected),
            "image_asset": {"project_id": _clean_string(asset.get("project_id"))}, **controls}


_PROMPT_IMAGE_UI_FIELDS = (
    # Prompt-owned controls. Picker/ImageAsset synchronization may replace the
    # row's transport envelope, but it must not replace these user decisions.
    "owner",
    "image_sub_type",
    "custom_source_type",
    "look_custom_instruction",
    "surface_2d",
    "color_picks",
    "binding_scopes",
    "binding_custom_scopes",
    "binding_video_slots",
    "marker_video",
    "preview_marker",
    "frame_range_intent",
)

_PROMPT_EDITABLE_IMAGE_UI_FIELDS = (
    # Verified project assets lock these fields in the widget. Native and user-
    # imported rows keep taxonomy as Prompt-owned authoring controls.
    "image_main_type",
)

_EXTERNAL_IMAGE_AUTHORING_FIELDS = (
    *_PROMPT_IMAGE_UI_FIELDS, *_PROMPT_EDITABLE_IMAGE_UI_FIELDS, "frame_range_bindings",
)


def _external_image_authoring_is_blank(row: Dict[str, Any]) -> bool:
    defaults = _normalize_image_item(_default_image_item(1), 1)
    return all(row[field] == defaults[field] for field in _EXTERNAL_IMAGE_AUTHORING_FIELDS)


_PROMPT_MANUAL_IMAGE_UI_FIELDS = (
    "label",
)

_PROMPT_VIDEO_UI_FIELDS = (
    "video_main_type",
    "video_sub_type",
    "custom_source_type",
    "custom_control_role",
    "keep_out",
)


def _prompt_revision_image_identity(item: Dict[str, Any], index: int) -> str:
    """Return one persisted identity shared by source and UI generations."""

    source_uid = _clean_string(
        item.get("asset_source_uid") or item.get("source_uid")
    )
    if source_uid:
        return f"uid:{source_uid}"
    library_id = _clean_string(item.get("asset_library_id"))
    asset_id = _clean_string(item.get("asset_id"))
    if library_id or asset_id:
        return f"asset:{library_id}:{asset_id}"
    asset_path = _clean_string(item.get("asset_path"))
    if asset_path:
        return f"path:{asset_path}"
    return f"slot:{index + 1}"


def _prompt_revision_video_identity(item: Dict[str, Any], index: int) -> str:
    video_uid = _clean_string(item.get("video_uid") or item.get("source_uid"))
    return f"uid:{video_uid}" if video_uid else f"slot:{index + 1}"


def _verified_project_image(item: Dict[str, Any]) -> bool:
    return bool(
        item.get("asset_managed")
        and item.get("asset_verified")
        and _clean_string(item.get("asset_source_kind")).casefold() == "project"
    )


def _uses_registered_image_default(item: Dict[str, Any], field: str) -> bool:
    if not _verified_project_image(item):
        return False
    registration = item.get("asset_registration") or {}
    if field == "image_sub_type":
        if not registration and not _clean_string(item.get("asset_image_main_type_candidate")):
            return False
        value = registration.get("image_sub_type", item.get("asset_image_sub_type_candidate"))
        default = "" if value == _ANALYSIS_SUB_TYPE else _clean_string(value)
    elif field == "custom_source_type":
        if not registration:
            return False
        default = _clean_string(registration.get("custom_source_type"))
    else:
        default = _clean_string(item.get("asset_default_target"))
        if not default:
            return False
    return _clean_string(item.get(field)) == default


def _source_managed_image(item: Dict[str, Any]) -> bool:
    return bool(
        item.get("asset_managed")
        or _clean_string(item.get("asset_source_uid"))
        or _clean_string(item.get("asset_library_id"))
        or _clean_string(item.get("asset_id"))
        or _clean_string(item.get("asset_path"))
    )


def _source_managed_video(item: Dict[str, Any]) -> bool:
    return bool(
        item.get("picker_managed")
        or _clean_string(item.get("video_uid") or item.get("source_uid"))
    )


def _copy_prompt_ui_fields(
    target: Dict[str, Any],
    source: Dict[str, Any],
    fields: Sequence[str],
) -> None:
    for field in fields:
        target[field] = copy.deepcopy(source.get(field))


def _verified_prompt_shot_catalog(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return only the backend-proven catalog exposed to the Shot selector.

    The browser uses the same proof before it carries a newer local Shot choice
    across a simultaneous source refresh. Keeping that rule on both sides
    prevents the Python revision merge from either rolling the selection back
    or accepting an unverified process-global UI catalog.
    """

    image_asset = (
        state.get("image_asset")
        if isinstance(state.get("image_asset"), dict)
        else {}
    )
    routing = _normalize_shot_catalog_routing(
        image_asset.get("shot_catalog_routing")
    )
    if (
        not routing.get("publisher_instance_uuid")
        or not routing.get("channel_uuid")
        or int(routing.get("generation") or 0) < 1
        or re.fullmatch(
            r"[0-9a-fA-F]{64}",
            _clean_string(routing.get("metadata_sha256")),
        )
        is None
    ):
        return []
    catalog = [
        item
        for item in _normalize_shot_catalog(image_asset.get("shot_catalog"))
        if item["channel_uuid"] == routing["channel_uuid"]
    ]
    if not catalog:
        return []
    previous_number = 0
    for item in catalog:
        number = int(item.get("number") or 0)
        if number < 1 or number > MAX_SHOTS or number <= previous_number:
            return []
        previous_number = number
    return catalog


def _prompt_only_intent_matches_source_authority(
    ui_state: Dict[str, Any],
    source_state: Dict[str, Any],
) -> bool:
    """Return whether a blank UI Shot is an explicit Only selection.

    A Prompt created before ImageAsset starts with a catalog-less default Only.
    That placeholder must accept the first backend-proven Shot.  Once the UI has
    already seen the same verified publisher/channel, however, blank is a real
    user choice and must survive later generations from that publisher.
    """

    if not _verified_prompt_shot_catalog(ui_state):
        return False
    ui_image_asset = (
        ui_state.get("image_asset")
        if isinstance(ui_state.get("image_asset"), dict)
        else {}
    )
    source_image_asset = (
        source_state.get("image_asset")
        if isinstance(source_state.get("image_asset"), dict)
        else {}
    )
    ui_routing = _normalize_shot_catalog_routing(
        ui_image_asset.get("shot_catalog_routing")
    )
    source_routing = _normalize_shot_catalog_routing(
        source_image_asset.get("shot_catalog_routing")
    )
    return bool(
        ui_routing.get("publisher_instance_uuid")
        and ui_routing.get("publisher_instance_uuid")
        == source_routing.get("publisher_instance_uuid")
        and ui_routing.get("channel_uuid")
        and ui_routing.get("channel_uuid") == source_routing.get("channel_uuid")
    )


def _merge_prompt_shot_document_revisions(source: Dict[str, str], ui: Dict[str, str]) -> Dict[str, str]:
    """Merge dormant authoring by each document's clocks, not outer ownership.

    The active editor is newer than its saved JSON until a switch. Source
    deletion materializes that editor before clearing authority; an accepted UI
    echo may still carry the preceding dormant JSON for that same UUID.
    """
    merged = dict(source)
    for key, incoming in ui.items():
        existing = merged.get(key)
        if existing is None:
            merged[key] = incoming
            continue
        if existing == incoming:
            continue
        source_document, ui_document = _parse_state(existing), _parse_state(incoming)
        def revisions(document: Dict[str, Any]) -> tuple[int, int]:
            def revision(field: str) -> int:
                try:
                    return max(0, min(MAX_SOURCE_SYNC_REVISION, int(document.get(field) or 0)))
                except (TypeError, ValueError, OverflowError):
                    return 0
            return revision(UI_EDIT_REVISION_KEY), revision(SOURCE_SYNC_REVISION_KEY)
        if ui_document and (not source_document or revisions(ui_document) > revisions(source_document)):
            merged[key] = incoming
    return merged


def _merge_prompt_revision_axes(
    source_state: Dict[str, Any],
    ui_state: Dict[str, Any],
    *,
    restored_external_rows: set[str] | None = None,
    restored_image_aliases: Dict[str, str] | None = None,
) -> Dict[str, Any]:
    """Merge a newer source snapshot with newer Prompt-authored UI intent.

    ``source_sync_revision`` and ``ui_edit_revision`` are independent writer
    clocks.  A Picker/Asset snapshot may therefore be newer on the source axis
    while an in-flight Prompt edit is newer on the UI axis.  Treating that
    crossed pair lexicographically used to accept the whole source snapshot and
    roll Range ON back to OFF.  Keep the higher-source state as the structural
    base, then carry Prompt-owned controls from the higher-UI state for stable
    image/video identities that still exist in that source generation.
    """

    source = _normalize_state(copy.deepcopy(source_state))
    ui = _normalize_state(copy.deepcopy(ui_state))
    source_shot = _normalize_shot_selection(source.get("shot"))
    if source.get("multi_shot_enabled") and ui.get("multi_shot_enabled"):
        documents = _merge_prompt_shot_document_revisions(source["shot_documents"], ui["shot_documents"])
        source["shot_documents"] = documents
        ui_selection = _normalize_shot_selection(ui.get("shot"))
        if (_prompt_document_key(source_shot) != _prompt_document_key(ui_selection)
                and any(item["shot_uuid"] == ui_selection["shot_uuid"] and item["channel_uuid"] == ui_selection["channel_uuid"] for item in _verified_prompt_shot_catalog(source))):
            source = _select_prompt_shot_document(source, ui_selection)
            source["shot_documents"] = documents
    # UI intent belongs to its channel/UUID document, not the displayed slot
    # number. A source-only restore can select an archived UUID while the last
    # accepted UI is unbound or belongs to a deleted/foreign channel. Keep the
    # selected document's authoring until a valid UI document owns that UUID.
    authored_ui = ui
    if (source.get("multi_shot_enabled") and ui.get("multi_shot_enabled")
            and _prompt_document_key(source.get("shot")) != _prompt_document_key(ui.get("shot"))):
        authored_ui = source
    import_slots = {}
    if (authored_ui is not source and
            _prompt_document_key(authored_ui.get("shot")) == _prompt_document_key(source.get("shot"))):
        # Authored slots refer to the order visible to their writer. Match the
        # Picker's UIDs before copying intent onto a reordered selection.
        for field, owner, row_uid, remap in (
            ("images", "image_asset", _image_asset_row_uid, _remap_image_source_references_in_state),
            ("videos", "picker", _picker_video_uid, _remap_video_source_references_in_state),
        ):
            if not source[owner].get("order_managed"):
                continue
            new_slots = {uid: index for index, row in enumerate(source[field], 1) if (uid := row_uid(row))}
            if field == "images":
                # The UI may still identify a recovered image by its pre-move
                # import UID. Resolve it before treating an absent UID as deleted.
                if restored_image_aliases:
                    _restore_shared_image_row_identity(authored_ui, new_slots, restored_image_aliases)
                for index, row in enumerate(source[field], 1):
                    alias = row.get("asset_import_source_uid")
                    if alias and alias not in new_slots:
                        import_slots[alias] = index if alias not in import_slots else 0
                new_slots.update(import_slots)
            moved = {
                index: new_slots.get(uid, 0) for index, row in enumerate(authored_ui[field], 1)
                if (uid := row_uid(row)) and new_slots.get(uid, 0) != index
            }
            if moved:
                remap(authored_ui, moved)
    ui_images: Dict[str, Dict[str, Any]] = {}
    for index, item in enumerate(authored_ui.get("images", [])):
        if not isinstance(item, dict):
            continue
        identity = _prompt_revision_image_identity(item, index)
        ui_images.setdefault(identity, item)

    for index, item in enumerate(source.get("images", [])):
        if not isinstance(item, dict):
            continue
        ui_item = ui_images.get(_prompt_revision_image_identity(item, index))
        alias = item.get("asset_import_source_uid")
        if ui_item is None and alias and import_slots.get(alias) == index + 1:
            ui_item = ui_images.get(f"uid:{alias}")
        if not isinstance(ui_item, dict):
            continue
        if (restored_external_rows and _image_asset_row_uid(item) in restored_external_rows
                and _external_image_authoring_is_blank(ui_item)):
            # This publication recovered the saved row for the same external
            # file. Its previous blank projection is only a hydration echo.
            continue
        ui_fields = _PROMPT_IMAGE_UI_FIELDS
        if (item.get("asset_registration") and
                item.get("asset_registration") != ui_item.get("asset_registration")):
            # Preserve edits against the old registration, but an unchanged
            # default may not roll back the newly synchronized source default.
            ui_fields = tuple(field for field in ui_fields if
                field not in {"owner", "image_sub_type", "custom_source_type"} or
                not _uses_registered_image_default(ui_item, field))
        auto_slot = item.get("picker_auto_video")
        auto_color = item.get("picker_auto_color")
        previous = list(zip(item["binding_video_slots"], item["color_picks"]))
        _copy_prompt_ui_fields(item, ui_item, ui_fields)
        if auto_slot and auto_color and (auto_slot, auto_color) in previous:
            index = previous.index((auto_slot, auto_color))
            if index < len(item["color_picks"]) and item["binding_video_slots"][index] == auto_slot:
                _move_picker_range(item, auto_slot, auto_color, index)
        if not _verified_project_image(item):
            _copy_prompt_ui_fields(
                item,
                ui_item,
                _PROMPT_EDITABLE_IMAGE_UI_FIELDS,
            )
        if not _source_managed_image(item):
            _copy_prompt_ui_fields(
                item,
                ui_item,
                _PROMPT_MANUAL_IMAGE_UI_FIELDS,
            )

    ui_videos: Dict[str, Dict[str, Any]] = {}
    for index, item in enumerate(authored_ui.get("videos", [])):
        if not isinstance(item, dict):
            continue
        identity = _prompt_revision_video_identity(item, index)
        ui_videos.setdefault(identity, item)

    for index, item in enumerate(source.get("videos", [])):
        if not isinstance(item, dict):
            continue
        ui_item = ui_videos.get(_prompt_revision_video_identity(item, index))
        if not isinstance(ui_item, dict):
            continue
        _copy_prompt_ui_fields(item, ui_item, _PROMPT_VIDEO_UI_FIELDS)
        if not _source_managed_video(item):
            item["label"] = copy.deepcopy(ui_item.get("label"))

    # Connected source inputs do not author Prompt prose. A crossed source/UI
    # callback therefore keeps the latest accepted text generation.
    source["text"] = copy.deepcopy(authored_ui.get("text"))
    if authored_ui.get("analysis_generated_text"):
        source["analysis_generated_text"] = copy.deepcopy(authored_ui["analysis_generated_text"])
    source["sound_overlays"] = copy.deepcopy(authored_ui.get("sound_overlays", {}))
    source["sound_direction"] = authored_ui.get("sound_direction", "")
    if "sound_prompt" in authored_ui:
        source["sound_prompt"] = authored_ui["sound_prompt"]
    else:
        source.pop("sound_prompt", None)
    # These fields are also authored only by the Prompt dashboard. In
    # particular, carrying the selected Shot from the newer UI axis prevents a
    # fast Shot 1 -> Shot 2 choice from being repainted by an overlapping Shot
    # 1 source callback. The selected row is re-read from the source-proven
    # catalog so UI data can never mint or alter Shot authority.
    source["ui"] = copy.deepcopy(authored_ui.get("ui"))
    # Source-intent fallbacks are generated while parsing the newest connected
    # ImageAsset/Picker payload. They are source-owned diagnostics, not Prompt
    # dashboard edits, so an older UI snapshot must never replace them.

    source_picker = (
        source.get("picker") if isinstance(source.get("picker"), dict) else {}
    )
    ui_picker = authored_ui.get("picker") if isinstance(authored_ui.get("picker"), dict) else {}
    source_picker["slot_suppressions"] = copy.deepcopy(
        ui_picker.get("slot_suppressions")
    )
    source["picker"] = source_picker

    ui_shot = _normalize_shot_selection(ui.get("shot"))
    if not ui_shot["shot_uuid"]:
        if _prompt_only_intent_matches_source_authority(ui, source):
            source["shot"] = _normalize_shot_selection({})
    else:
        selected = next(
            (
                item
                for item in _verified_prompt_shot_catalog(source)
                if item["shot_uuid"] == ui_shot["shot_uuid"]
                and item["channel_uuid"] == ui_shot["channel_uuid"]
            ),
            None,
        )
        if selected is not None:
            source["shot"] = _normalize_shot_selection(selected)
            if (source_shot["shot_uuid"], source_shot["channel_uuid"]) == (selected["shot_uuid"], selected["channel_uuid"]):
                # Catalog rows carry the last proven selection while an exact
                # image read can already contain the new add/remove/order.
                source["shot"]["selected_source_uids"] = source_shot["selected_source_uids"]

    source[SOURCE_SYNC_REVISION_KEY] = max(
        int(source.get(SOURCE_SYNC_REVISION_KEY) or 0),
        int(ui.get(SOURCE_SYNC_REVISION_KEY) or 0),
    )
    source[UI_EDIT_REVISION_KEY] = max(
        int(source.get(UI_EDIT_REVISION_KEY) or 0),
        int(ui.get(UI_EDIT_REVISION_KEY) or 0),
    )
    return _normalize_state(source)


def _picker_input_kwargs() -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {
        "name": PICKER_INPUT_PARAMETER_NAME,
        "tooltip": "Connect HMBVideoPickerLibrary PICKER_OUT to synchronize available video slots, source labels, and Asset ID-to-Image Name Color Pick relationships used by the public source and replacement sections. Decoded metadata, diagnostics, descriptive control data, and unknown connected values remain local dashboard state and are not serialized into PROMPT_OUT. Missing companions, slots, metadata, Color Picks, or local bindings are optional and never block Prompt output.",
        "default_value": "",
        "type": "str",
        "input_types": ["any"],
        "allow_input": True,
        "allow_output": False,
        "allow_property": False,
        "hide_property": True,
        "ui_options": {
            "display_name": "",
            "compact": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "expandable": False,
            "is_full_width": True,
            "hide_property": True,
            "hide_label": True,
            "hide": True,
            "hide_handles": True,
        },
    }
    if ParameterMode is not None:
        kwargs["allowed_modes"] = {ParameterMode.INPUT}
    return kwargs


def _image_asset_input_kwargs() -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {
        "name": IMAGE_ASSET_INPUT_PARAMETER_NAME,
        "tooltip": (
            "Connect HMBImageAssetLibrary ASSET_OUT. Verified Project "
            "assets provide Asset ID, Image Name, optional Main/Sub metadata, "
            "and Color Pick candidates. Main Type alone is valid broad metadata; "
            "an optional Sub Type narrows its intended authority. Target and custom "
            "instructions remain independent per-shot authored values. "
            "IMAGE_IMPORT_IN sources provide only Image Name and generator order. "
            "Recognized source, role, Color Pick, and replacement fields compile into the public Prompt sections. "
            "Other connected or descriptive values remain local dashboard state and are not serialized into PROMPT_OUT."
        ),
        "default_value": "",
        "type": "str",
        "input_types": ["any"],
        "allow_input": True,
        "allow_output": False,
        "allow_property": False,
        "hide_property": True,
        "ui_options": {
            "display_name": "",
            "compact": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "expandable": False,
            "is_full_width": True,
            "hide_property": True,
            "hide_label": True,
            "hide": True,
            "hide_handles": True,
        },
    }
    if ParameterMode is not None:
        kwargs["allowed_modes"] = {ParameterMode.INPUT}
    return kwargs


def _repair_source_input_parameter(
    node: Any,
    parameter_name: str,
    kwargs: Dict[str, Any],
) -> None:
    parameter = _get_parameter_obj(node, parameter_name)
    if parameter is None:
        return
    shot_picker_value = (
        _get_parameter_raw(node, parameter_name)
        if parameter_name == SHOT_PICKER_INPUT_PARAMETER_NAME
        else None
    )
    try:
        parameter.hide = True
        parameter.hide_property = True
    except Exception as exc:
        _diagnostic_exception(
            f"{parameter_name} hide-property repair failed",
            exc,
        )
    try:
        parameter.type = kwargs["type"]
        parameter.input_types = list(kwargs["input_types"])
        if parameter_name == SHOT_PICKER_INPUT_PARAMETER_NAME and hasattr(
            parameter, "accept_any"
        ):
            parameter.accept_any = False
        if parameter_name == SHOT_PICKER_INPUT_PARAMETER_NAME:
            migrated_value = _migrate_shot_picker_input_value(
                shot_picker_value
            )
            parameter_values = getattr(node, "parameter_values", None)
            if (
                isinstance(parameter_values, dict)
                and parameter_name in parameter_values
            ):
                parameter.default_value = copy.deepcopy(
                    kwargs["default_value"]
                )
                parameter_values[parameter_name] = migrated_value
            else:
                # The local-validation/legacy fallback stores the effective
                # value directly on Parameter.default_value. Preserve that
                # value while migrating only this formerly-string port.
                parameter.default_value = migrated_value
    except Exception as exc:
        _diagnostic_exception(f"{parameter_name} input-type repair failed", exc)
    try:
        current_ui = (
            getattr(parameter, "ui_options", None)
            or getattr(parameter, "_ui_options", None)
            or {}
        )
        if not isinstance(current_ui, dict):
            current_ui = {}
        current_ui.update(kwargs["ui_options"])
        parameter.ui_options = current_ui
    except Exception as exc:
        _diagnostic_exception(f"{parameter_name} UI repair failed", exc)


def _repair_picker_input_parameter(node: Any) -> None:
    _repair_source_input_parameter(
        node,
        PICKER_INPUT_PARAMETER_NAME,
        _picker_input_kwargs(),
    )


def _repair_image_asset_input_parameter(node: Any) -> None:
    _repair_source_input_parameter(
        node,
        IMAGE_ASSET_INPUT_PARAMETER_NAME,
        _image_asset_input_kwargs(),
    )


def _add_picker_input(node: Any) -> None:
    if parameter_exists(node, PICKER_INPUT_PARAMETER_NAME):
        _repair_picker_input_parameter(node)
        return
    try:
        _safe_add_parameter(node, **_picker_input_kwargs())
    finally:
        _repair_picker_input_parameter(node)


def _add_image_asset_input(node: Any) -> None:
    if parameter_exists(node, IMAGE_ASSET_INPUT_PARAMETER_NAME):
        _repair_image_asset_input_parameter(node)
        return
    try:
        _safe_add_parameter(node, **_image_asset_input_kwargs())
    finally:
        _repair_image_asset_input_parameter(node)


def _add_sound_input(node: Any) -> None:
    kwargs = _image_asset_input_kwargs()
    kwargs.update(name=SOUND_INPUT_PARAMETER_NAME, type="dict", input_types=["dict"], default_value={},
                  tooltip="Connect HMBSoundLibrary SOUND_OUT or SHOT_SOUND_OUT. Sound selection/timeline stay on Sound Library; this Prompt authors exact Shot sound direction.")
    if not parameter_exists(node, SOUND_INPUT_PARAMETER_NAME):
        _safe_add_parameter(node, **kwargs)
    _repair_source_input_parameter(node, SOUND_INPUT_PARAMETER_NAME, kwargs)


def _shot_asset_input_kwargs() -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {
        "name": SHOT_ASSET_INPUT_PARAMETER_NAME,
        "tooltip": (
            "Hidden compact dependency for the active shot's ImageAsset "
            "snapshot. The raw string is never used as routing authority."
        ),
        "default_value": "",
        "type": "str",
        "input_types": ["any"],
        "allow_input": True,
        "allow_output": False,
        "allow_property": False,
        "hide_property": True,
        "ui_options": {
            "display_name": "",
            "compact": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "expandable": False,
            "is_full_width": True,
            "hide_property": True,
            "hide_label": True,
            "hide": True,
            "hide_handles": True,
        },
    }
    if ParameterMode is not None:
        kwargs["allowed_modes"] = {ParameterMode.INPUT}
    return kwargs


def _add_shot_asset_input(node: Any) -> None:
    kwargs = _shot_asset_input_kwargs()
    if parameter_exists(node, SHOT_ASSET_INPUT_PARAMETER_NAME):
        _repair_source_input_parameter(
            node, SHOT_ASSET_INPUT_PARAMETER_NAME, kwargs
        )
        return
    try:
        _safe_add_parameter(node, **kwargs)
    finally:
        _repair_source_input_parameter(
            node, SHOT_ASSET_INPUT_PARAMETER_NAME, kwargs
        )


def _shot_picker_input_kwargs() -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {
        "name": SHOT_PICKER_INPUT_PARAMETER_NAME,
        "tooltip": (
            "Hidden exact-source dependency for the active shot's VideoPicker "
            "snapshot. Legacy serialized JSON is migrated to a dict, but the "
            "connected source node remains the only routing authority."
        ),
        "default_value": {},
        "type": "dict",
        "input_types": ["dict"],
        "allow_input": True,
        "allow_output": False,
        "allow_property": False,
        "hide_property": True,
        "ui_options": {
            "display_name": "",
            "compact": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "expandable": False,
            "is_full_width": True,
            "hide_property": True,
            "hide_label": True,
            "hide": True,
            "hide_handles": True,
        },
    }
    if ParameterMode is not None:
        kwargs["allowed_modes"] = {ParameterMode.INPUT}
    return kwargs


def _migrate_shot_picker_input_value(value: Any) -> Dict[str, Any]:
    """Normalize the pre-v0.6.46 string transport to the typed dict contract.

    This hidden value is only a connection transport cache. Downstream routing
    still resolves the exact registered VideoPicker and reads its private atomic
    snapshot. Bounding the one-time parse prevents an old workflow value from
    becoming an unbounded JSON migration.
    """

    if isinstance(value, dict):
        return copy.deepcopy(value)
    if not isinstance(value, str):
        return {}
    text = value.strip()
    if not text:
        return {}
    if (
        len(text) > SHOT_PICKER_LEGACY_JSON_MAX_BYTES
        or len(text.encode("utf-8", errors="ignore"))
        > SHOT_PICKER_LEGACY_JSON_MAX_BYTES
    ):
        _diagnostic("SHOT_PICKER_IN legacy JSON exceeded the migration limit")
        return {}
    try:
        parsed = json.loads(text)
    except (TypeError, ValueError):
        return {}
    return copy.deepcopy(parsed) if isinstance(parsed, dict) else {}


def _source_transport_values_equal(
    parameter_name: str,
    current_value: Any,
    next_value: Any,
) -> bool:
    """Compare graph transport caches without publishing an unchanged value.

    ``SHOT_PICKER_IN`` changed from serialized JSON to a typed dict in v0.6.46,
    so its legacy and current representations are semantically equivalent.
    Other source ports retain their exact string/``any`` contract; the readable
    fallback only covers host wrappers that expose the same underlying value.
    """

    if parameter_name == SHOT_PICKER_INPUT_PARAMETER_NAME:
        # Semantic equality is not enough for the one-time v0.6.46 migration:
        # a legacy JSON string must still be written once as the typed dict
        # contract, then every identical graph reconciliation becomes a no-op.
        return isinstance(current_value, dict) and current_value == (
            _migrate_shot_picker_input_value(next_value)
        )
    try:
        if current_value == next_value:
            return True
    except Exception:
        pass
    return _readable_original(current_value) == _readable_original(next_value)


def _add_shot_picker_input(node: Any) -> None:
    kwargs = _shot_picker_input_kwargs()
    if parameter_exists(node, SHOT_PICKER_INPUT_PARAMETER_NAME):
        _repair_source_input_parameter(
            node, SHOT_PICKER_INPUT_PARAMETER_NAME, kwargs
        )
        return
    try:
        _safe_add_parameter(node, **kwargs)
    finally:
        _repair_source_input_parameter(
            node, SHOT_PICKER_INPUT_PARAMETER_NAME, kwargs
        )


def _parse_connected_payload(value: Any, source_name: str) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    text = value if isinstance(value, str) else _readable_original(value)
    if not text or not text.strip():
        return {}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        diagnostic = _source_parse_diagnostic(
            source_name,
            text,
            error_offset=exc.pos,
        )
        if diagnostic is not None:
            return {_UNSTRUCTURED_INPUT_KEY: [diagnostic]}
        entry = _source_intent_entry(
            source_name,
            _LEGACY_SOURCE_PARSE_FAILURE_REASON,
            value,
        )
        return {_UNSTRUCTURED_INPUT_KEY: [entry] if entry else []}
    except Exception:
        diagnostic = _source_parse_diagnostic(source_name, text)
        if diagnostic is not None:
            return {_UNSTRUCTURED_INPUT_KEY: [diagnostic]}
        entry = _source_intent_entry(
            source_name,
            _LEGACY_SOURCE_PARSE_FAILURE_REASON,
            value,
        )
        return {_UNSTRUCTURED_INPUT_KEY: [entry] if entry else []}
    if isinstance(payload, dict):
        return payload
    entry = _source_intent_entry(
        source_name,
        "readable non-object connected input",
        text,
    )
    return {_UNSTRUCTURED_INPUT_KEY: [entry] if entry else []}


def _parse_picker_payload(value: Any) -> Dict[str, Any]:
    return _parse_connected_payload(value, PICKER_INPUT_PARAMETER_NAME)


def _parse_image_asset_payload(value: Any) -> Dict[str, Any]:
    return _parse_connected_payload(value, IMAGE_ASSET_INPUT_PARAMETER_NAME)


def _image_asset_selection_id(payload: Dict[str, Any]) -> str:
    selection_id = _clean_string(payload.get("selection_id"))
    if selection_id:
        return selection_id
    try:
        canonical = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except Exception:
        canonical = str(payload)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _image_asset_row_uid(item: Dict[str, Any]) -> str:
    return _clean_string(
        item.get("asset_source_uid")
        or item.get("source_uid")
        or item.get("asset_library_id")
    )


def _has_image_asset_provenance(item: Dict[str, Any]) -> bool:
    try:
        selection_order = int(item.get("asset_selection_order") or 0)
    except Exception:
        selection_order = 0
    return bool(
        item.get("asset_managed")
        or item.get("asset_verified")
        or _clean_string(item.get("asset_source_uid"))
        or _clean_string(item.get("asset_library_id"))
        or _clean_string(item.get("asset_project_uid"))
        or selection_order > 0
    )


def _asset_cache_key(item: Dict[str, Any]) -> str:
    source_uid = _clean_string(
        item.get("asset_source_uid") or item.get("source_uid")
    )
    if source_uid:
        return f"uid:{source_uid}"
    library_id = _clean_string(item.get("asset_library_id"))
    return f"library:{library_id}" if library_id else ""


def _upsert_dormant_asset_row(
    rows: List[Dict[str, Any]],
    item: Dict[str, Any],
) -> None:
    """Store the latest authored row by stable upstream identity."""
    normalized_rows = _normalize_dormant_image_rows([item], asset_rows=True)
    if not normalized_rows:
        return
    row = normalized_rows[0]
    key = _asset_cache_key(row)
    if not key:
        return
    for index, existing in enumerate(rows):
        if _asset_cache_key(existing) == key:
            rows[index] = row
            return
    rows.append(row)
    if len(rows) > MAX_IMAGES * 4:
        del rows[: len(rows) - (MAX_IMAGES * 4)]


def _pop_dormant_asset_row(
    rows: List[Dict[str, Any]],
    source_uid: str,
    library_id: str = "",
) -> Dict[str, Any] | None:
    keys = {f"uid:{source_uid}"} if source_uid else set()
    if library_id:
        keys.add(f"library:{library_id}")
    for index, item in enumerate(rows):
        if _asset_cache_key(item) in keys:
            return rows.pop(index)
    return None


def _manual_cache_rows_from_visible(
    images: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    return _normalize_dormant_image_rows(
        [
            item
            for item in images
            if isinstance(item, dict)
            and not bool(item.get("asset_managed"))
            and not _has_image_asset_provenance(item)
        ],
        asset_rows=False,
    )


def _image_asset_order_value(item: Any) -> int:
    if not isinstance(item, dict):
        return MAX_IMAGES + 1
    try:
        order = int(item.get("selection_order") or item.get("slot") or 0)
    except Exception:
        order = 0
    return order if order > 0 else MAX_IMAGES + 1


def _remap_image_source_references(value: Any, slot_map: Dict[int, int]) -> str:
    source = "" if value is None else str(value)
    if not source or not slot_map:
        return source

    def replace(match: re.Match[str]) -> str:
        slot = int(match.group(1))
        if slot not in slot_map:
            return match.group(0)
        next_slot = int(slot_map.get(slot) or 0)
        # A removed row cannot keep its old token: a later row may be promoted
        # into that slot. Preserve the reference as a non-token tombstone so it
        # cannot silently bind to a different source.
        return f"@image{next_slot}" if next_slot > 0 else f"[deselected image source #{slot}]"

    return _hmb.substitute_prompt_references(source, re.compile(r"@image(\d+)(?!\d)", re.IGNORECASE), replace)


def _remap_image_source_references_in_state(
    state: Dict[str, Any],
    slot_map: Dict[int, int],
) -> None:
    if not slot_map:
        return
    for text in (state.get("text"), state.get("analysis_generated_text")):
        if isinstance(text, dict):
            for key, value in text.items():
                if key != "PRESERVED_TEXT":
                    text[key] = _remap_image_source_references(value, slot_map)
    # An edited range can be shared by its saved overlay and the visible track.
    # Remap each physical range once, including dormant overlays for this shot.
    seen_clips = set()
    for row in (*state.get("sound_overlays", {}).values(), *state.get("sound_sources", [])):
        for clip in row.get("ranges", []):
            if isinstance(clip.get("prompt"), str) and id(clip) not in seen_clips:
                clip["prompt"] = _remap_image_source_references(clip["prompt"], slot_map)
                seen_clips.add(id(clip))
    videos = state.get("videos")
    if isinstance(videos, list):
        for item in videos:
            if isinstance(item, dict):
                item["keep_out"] = _remap_image_source_references(
                    item.get("keep_out"),
                    slot_map,
                )


def _renumber_image_rows(images: Sequence[Dict[str, Any]]) -> None:
    for index, item in enumerate(images, start=1):
        item["slot"] = index
        item["token"] = f"@image{index}"
        item["name"] = _slot_name("IMAGE", index)


def _merge_unstructured_payload_intent(
    state: Dict[str, Any], payload: Any
) -> bool:
    entries = _unstructured_payload_entries(payload)
    for entry in entries:
        if entry.get("kind") == _SOURCE_PARSE_DIAGNOSTIC_KIND:
            _append_source_parse_diagnostic(state, entry)
        else:
            _append_source_intent(
                state,
                entry.get("source"),
                entry.get("reason"),
                entry.get("text"),
            )
    return bool(entries)


def _release_image_asset_row_provenance(item: Dict[str, Any]) -> None:
    """Release connection authority while retaining a resumable native row.

    The stable addresses are deliberately kept.  They do not make a row
    upstream-managed while ASSET_IN is absent, but let a later reconnect merge
    edits back into the correct source_uid cache instead of matching by label.
    """
    item["asset_managed"] = False
    item["asset_verified"] = False
    item["asset_source_kind"] = ""
    item["asset_selection_order"] = 0
    item.pop("asset_registration", None)


def _apply_image_asset_payload(
    state: Dict[str, Any],
    payload: Dict[str, Any],
    connected: bool = False,
) -> Dict[str, Any]:
    """Import selected image assets without imposing semantic validity gates.

    HMBImageAssetLibrary establishes Project metadata only for verified project
    assets. External IMAGE_IMPORT_IN rows carry Image Name and generator order
    only and otherwise behave like native Prompt rows. Main Type alone remains
    valid broad metadata; an optional Sub Type narrows authority. Targets and
    custom instructions remain Prompt-owned and are preserved as authored.
    Neither mode writes final Color Pick, video slot, or frame range.
    """
    normalized = _normalize_state(state)
    has_unstructured_input = _merge_unstructured_payload_intent(
        normalized,
        payload,
    )
    if has_unstructured_input and set(payload).issubset({_UNSTRUCTURED_INPUT_KEY}):
        previous = normalized.get("image_asset")
        if isinstance(previous, dict):
            previous["enabled"] = bool(connected or previous.get("enabled"))
        return _normalize_state(normalized)
    mode = (
        _clean_string(payload.get("mode")).lower()
        if isinstance(payload, dict)
        else ""
    )
    schema = (
        _clean_string(payload.get("schema"))
        if isinstance(payload, dict)
        else ""
    )
    payload_has_foreign_identity = bool(
        payload
        and (
            mode not in {"", "image_asset"}
            or schema not in {"", "hmb-image-asset-library-binding"}
        )
    )
    payload_has_asset_identity = bool(
        payload
        and (
            mode == "image_asset"
            or schema == "hmb-image-asset-library-binding"
            or any(key in payload for key in _IMAGE_ASSET_IDENTITY_KEYS)
        )
    )
    if payload and (payload_has_foreign_identity or not payload_has_asset_identity):
        _append_source_intent(
            normalized,
            IMAGE_ASSET_INPUT_PARAMETER_NAME,
            (
                "foreign mode or schema retained as ordinary user intent"
                if payload_has_foreign_identity
                else "readable connected object retained as ordinary user intent"
            ),
            {
                key: value
                for key, value in payload.items()
                if key != _UNSTRUCTURED_INPUT_KEY
            },
        )
        previous = normalized.get("image_asset")
        if isinstance(previous, dict):
            previous["enabled"] = bool(connected or previous.get("enabled"))
        return _normalize_state(normalized)

    if payload_has_asset_identity:
        _append_unconsumed_connected_fields(
            normalized,
            IMAGE_ASSET_INPUT_PARAMETER_NAME,
            payload,
            _IMAGE_ASSET_PAYLOAD_KEYS,
        )

    if not payload:
        previous = (
            normalized.get("image_asset")
            if isinstance(normalized.get("image_asset"), dict)
            else {}
        )
        previous_enabled = bool(previous.get("enabled"))
        images = [
            item
            for item in normalized.get("images", [])
            if isinstance(item, dict)
        ]
        old_rows = list(images)
        manual_cache = _normalize_dormant_image_rows(
            previous.get("dormant_manual_rows"),
            asset_rows=False,
        )
        asset_cache = _normalize_dormant_image_rows(
            previous.get("dormant_asset_rows"),
            asset_rows=True,
        )

        if connected:
            # An edge with no selected payload owns zero active image slots.
            # Snapshot native rows only on the transition into connection mode;
            # the blank row normalized for an empty connected UI is not a new
            # manual row on every refresh.
            visible_manual = _manual_cache_rows_from_visible(images)
            if not previous_enabled or (not manual_cache and visible_manual):
                manual_cache = visible_manual
            for item in images:
                if _has_image_asset_provenance(item):
                    _upsert_dormant_asset_row(asset_cache, item)
            if old_rows:
                _remap_image_source_references_in_state(
                    normalized,
                    {slot: 0 for slot in range(1, len(old_rows) + 1)},
                )
            normalized["images"] = [_default_image_item(1)]
        elif previous_enabled:
            # Restore pre-connection native rows first.  Only assets that were
            # selected at disconnect become native rows; already-deselected
            # upstream rows remain in the source_uid cache for a later reselect.
            selected_rows = [
                item for item in images if bool(item.get("asset_managed"))
            ]
            for item in selected_rows:
                _upsert_dormant_asset_row(asset_cache, item)
            restored = _normalize_dormant_image_rows(
                manual_cache,
                asset_rows=False,
            )
            restored_by_uid: Dict[str, int] = {}
            for item in selected_rows:
                released_rows = _normalize_dormant_image_rows(
                    [item],
                    asset_rows=True,
                )
                if not released_rows:
                    continue
                released = released_rows[0]
                _release_image_asset_row_provenance(released)
                if len(restored) >= MAX_IMAGES:
                    break
                restored.append(released)
                key = _asset_cache_key(item)
                if key:
                    restored_by_uid[key] = len(restored)
            if not restored:
                # Foreign/unstructured connected values never moved the user's
                # rows into the managed cache; preserve those rows verbatim.
                restored = _normalize_dormant_image_rows(
                    images,
                    asset_rows=False,
                )
            slot_map: Dict[int, int] = {}
            for old_slot, item in enumerate(old_rows, start=1):
                key = _asset_cache_key(item)
                slot_map[old_slot] = restored_by_uid.get(key, 0) if key else 0
            if any(
                old_slot != new_slot
                for old_slot, new_slot in slot_map.items()
            ):
                _remap_image_source_references_in_state(normalized, slot_map)
            _renumber_image_rows(restored)
            normalized["images"] = restored or [_default_image_item(1)]
        else:
            # Historical independent mode: no ASSET_IN edge means no row is
            # removed, hidden, reordered, or activated by this synchronization.
            for item in images:
                if bool(item.get("asset_managed")):
                    _upsert_dormant_asset_row(asset_cache, item)
                    _release_image_asset_row_provenance(item)
        normalized["image_asset"] = {
            "enabled": bool(connected),
            "project_id": _clean_string(previous.get("project_id")),
            "project_uid": _clean_string(previous.get("project_uid")),
            "project_root": _clean_string(previous.get("project_root")),
            "selection_id": (
                _clean_string(previous.get("selection_id"))
                if connected
                else ""
            ),
            "selected_assets": 0,
            "verified_assets": 0,
            "imported_images": 0,
            "ordered_source_uids": [],
            "order_managed": bool(connected),
            "dormant_manual_rows": manual_cache,
            "dormant_asset_rows": asset_cache,
        }
        return _normalize_state(normalized)

    raw_assets = (
        payload.get("ordered_images")
        if isinstance(payload.get("ordered_images"), list)
        else payload.get("selected_assets")
        if isinstance(payload.get("selected_assets"), list)
        else payload.get("assets")
        if isinstance(payload.get("assets"), list)
        else []
    )
    if (
        not isinstance(payload.get("ordered_images"), list)
        and isinstance(raw_assets, list)
    ):
        raw_assets = sorted(
            raw_assets,
            key=_image_asset_order_value,
        )
    split_verified_records = (
        payload.get("verified_assets")
        if isinstance(payload.get("verified_assets"), list)
        else None
    )
    for overflow_index, overflow_row in enumerate(
        raw_assets[MAX_IMAGES:],
        start=MAX_IMAGES + 1,
    ):
        _append_source_intent(
            normalized,
            IMAGE_ASSET_INPUT_PARAMETER_NAME,
            (
                f"image row {overflow_index} exceeds the structured "
                f"@image1 through @image{MAX_IMAGES} capacity and remains ordinary intent"
            ),
            overflow_row,
        )
    if split_verified_records is not None:
        for overflow_index, overflow_row in enumerate(
            split_verified_records[MAX_IMAGES:],
            start=MAX_IMAGES + 1,
        ):
            _append_source_intent(
                normalized,
                IMAGE_ASSET_INPUT_PARAMETER_NAME,
                (
                    f"verified asset row {overflow_index} exceeds the structured "
                    f"@image1 through @image{MAX_IMAGES} capacity and remains ordinary intent"
                ),
                overflow_row,
            )
    _append_unconsumed_connected_rows(
        normalized,
        IMAGE_ASSET_INPUT_PARAMETER_NAME,
        raw_assets,
        _IMAGE_ASSET_ROW_KEYS,
        "image row",
        MAX_IMAGES,
    )
    if split_verified_records is not None:
        _append_unconsumed_connected_rows(
            normalized,
            IMAGE_ASSET_INPUT_PARAMETER_NAME,
            split_verified_records,
            _IMAGE_ASSET_ROW_KEYS,
            "image row",
            MAX_IMAGES,
        )
    verified_by_order_key: Dict[str, Dict[str, Any]] = {}
    verified_by_selection_order: Dict[int, Dict[str, Any]] = {}
    if split_verified_records is not None:
        for verified_index, raw_verified in enumerate(
            split_verified_records[:MAX_IMAGES],
            start=1,
        ):
            if not isinstance(raw_verified, dict):
                _append_source_intent(
                    normalized,
                    IMAGE_ASSET_INPUT_PARAMETER_NAME,
                    f"readable non-object verified asset row {verified_index}",
                    raw_verified,
                )
                continue
            order_key = _clean_string(
                raw_verified.get("order_key")
                or raw_verified.get("source_uid")
            )
            if order_key:
                verified_by_order_key[order_key] = raw_verified
            order = _image_asset_order_value(raw_verified)
            if order <= MAX_IMAGES:
                verified_by_selection_order[order] = raw_verified

    selected_assets: List[Dict[str, Any]] = []
    seen_source_uids: set[str] = set()
    seen_library_ids: set[str] = set()
    project_uid = _clean_string(payload.get("project_uid"))
    for selection_order, raw in enumerate(raw_assets[:MAX_IMAGES], start=1):
        if not isinstance(raw, dict):
            _append_source_intent(
                normalized,
                IMAGE_ASSET_INPUT_PARAMETER_NAME,
                f"readable non-object image row {selection_order}",
                raw,
            )
            continue
        if raw.get("selected") is False:
            continue
        order_key = _clean_string(
            raw.get("order_key")
            or raw.get("source_uid")
            or raw.get("asset_library_id")
        )
        verified_raw: Dict[str, Any] | None = None
        if split_verified_records is not None:
            verified_raw = (
                verified_by_order_key.get(order_key)
                if order_key
                else None
            )
            if verified_raw is None:
                positional = verified_by_selection_order.get(selection_order)
                # An explicitly different source must never supply this row's
                # registration. Only an unaddressed legacy row may use position.
                if positional is not None and (not order_key or not
                        _clean_string(positional.get("order_key") or positional.get("source_uid"))):
                    verified_raw = positional
        else:
            verified_raw = raw

        verified_source_kind = (
            _clean_string(verified_raw.get("source_kind")).casefold()
            if isinstance(verified_raw, dict)
            else ""
        )
        if split_verified_records is not None:
            project_verified = bool(
                isinstance(verified_raw, dict)
                and verified_raw.get("verified_asset") is True
                and verified_source_kind == "project"
                and _clean_string(
                    verified_raw.get("binding_mode") or "verified_asset"
                ).casefold()
                == "verified_asset"
            )
        else:
            # Legacy rich records are accepted only when they explicitly
            # declare project provenance. Missing/unknown kinds fail closed.
            project_verified = bool(
                isinstance(verified_raw, dict)
                and verified_source_kind == "project"
            )

        metadata = verified_raw if project_verified else {}
        asset_path = _clean_string(
            metadata.get("path") or metadata.get("asset_path")
        )
        image_name = _clean_string(
            raw.get("image_name")
            or raw.get("label")
            or metadata.get("image_name")
            or metadata.get("label")
            or (Path(asset_path).stem if asset_path else "")
        )
        asset_id = (
            _clean_string(metadata.get("asset_id"))
            if project_verified
            else ""
        )
        library_id = (
            _clean_string(
                metadata.get("asset_library_id")
                or metadata.get("asset_key")
            )
            if project_verified
            else ""
        )
        if project_verified and (not asset_id or not library_id):
            project_verified = False
            metadata = {}
            asset_id = ""
            library_id = ""
            asset_path = ""
        source_uid = (
            order_key
            or _clean_string(metadata.get("source_uid"))
            or (
                "external:"
                + hashlib.sha256(
                    f"{selection_order}\n{image_name}".encode("utf-8")
                ).hexdigest()[:24]
            )
        )
        import_source_uid = _clean_string(metadata.get("import_source_uid"))
        if not (
            project_verified
            and metadata.get("verified_asset") is True
            and source_uid == f"project:{library_id}"
            and _clean_string(
                metadata.get("source_uid") or metadata.get("order_key")
            ) == source_uid
            and import_source_uid.startswith("import:")
            and len(import_source_uid) <= MAX_IDENTIFIER_CHARS
        ):
            import_source_uid = ""
        if not image_name or not source_uid:
            _append_source_intent(
                normalized,
                IMAGE_ASSET_INPUT_PARAMETER_NAME,
                f"image row {selection_order} lacks a structured address but remains ordinary intent",
                raw,
            )
            continue
        if (
            source_uid in seen_source_uids
            or (library_id and library_id in seen_library_ids)
        ):
            _append_source_intent(
                normalized,
                IMAGE_ASSET_INPUT_PARAMETER_NAME,
                f"duplicate image row {selection_order} retained as ordinary intent",
                raw,
            )
            continue
        seen_source_uids.add(source_uid)
        if library_id:
            seen_library_ids.add(library_id)
        taxonomy_item: Dict[str, Any] = {
            "image_main_type": (
                _clean_string(metadata.get("image_main_type"))
                if project_verified
                else ""
            ),
            "image_sub_type": (
                _clean_string(metadata.get("image_sub_type"))
                if project_verified
                else ""
            ),
            "custom_source_type": (
                _clean_string(metadata.get("custom_source_type"))
                if project_verified
                else ""
            ),
        }
        _normalize_image_taxonomy(taxonomy_item)
        image_main_type = taxonomy_item["image_main_type"]
        image_sub_type = taxonomy_item["image_sub_type"]
        source_type = taxonomy_item["source_type"]
        scope_candidate = taxonomy_item["scope"]
        custom_source_type = taxonomy_item.get("custom_source_type", "")
        raw_colors = metadata.get("color_pick_candidates")
        if not isinstance(raw_colors, (list, tuple)):
            raw_colors = image_color_pick_choices_for_taxonomy(
                image_main_type,
                image_sub_type,
            ) if project_verified else []
        allowed_colors = image_color_pick_choices_for_taxonomy(
            image_main_type,
            image_sub_type,
        )
        color_candidates = [
            _clean_string(value)
            for value in raw_colors
            if _clean_string(value) in allowed_colors
        ]
        for custom_color in color_candidates:
            if custom_color not in allowed_colors:
                _append_source_intent(
                    normalized,
                    IMAGE_ASSET_INPUT_PARAMETER_NAME,
                    f"custom Color Pick candidate for {image_name}",
                    custom_color,
                )
        selected_assets.append(
            {
                "source_uid": source_uid,
                "import_source_uid": import_source_uid,
                "asset_library_id": library_id,
                "asset_project_uid": (
                    _clean_string(metadata.get("asset_project_uid"))
                    or project_uid
                    if project_verified
                    else ""
                ),
                "asset_id": asset_id,
                "image_name": image_name,
                "asset_path": asset_path,
                "image_main_type": image_main_type,
                "image_sub_type": image_sub_type,
                "source_type": source_type,
                "custom_source_type": custom_source_type,
                "scope_candidate": scope_candidate,
                "color_pick_candidates": list(dict.fromkeys(color_candidates)),
                "width": metadata.get("width"),
                "height": metadata.get("height"),
                "selection_order": selection_order,
                "source_kind": "project" if project_verified else "user",
                "verified": project_verified,
            }
        )

    images = (
        normalized.get("images")
        if isinstance(normalized.get("images"), list)
        else []
    )
    old_rows = list(images)
    previous_asset_state = (
        normalized.get("image_asset")
        if isinstance(normalized.get("image_asset"), dict)
        else {}
    )
    previous_enabled = bool(previous_asset_state.get("enabled"))
    manual_cache = _normalize_dormant_image_rows(
        previous_asset_state.get("dormant_manual_rows"),
        asset_rows=False,
    )
    asset_cache = _normalize_dormant_image_rows(
        previous_asset_state.get("dormant_asset_rows"),
        asset_rows=True,
    )

    visible_manual = _manual_cache_rows_from_visible(images)
    if not previous_enabled:
        # The visible independent rows are canonical on connection entry.  A
        # full cache means even 50 manual rows can sleep while all selected
        # upstream rows receive the generator-aligned token namespace.
        manual_cache = visible_manual
    elif any(_has_image_meaning(item) for item in visible_manual):
        # Migration path for states saved by versions that retained manual rows
        # after the managed rows.  Do not mistake the one normalized blank
        # placeholder of a zero-selection connected state for user content.
        if not manual_cache:
            manual_cache = visible_manual
        else:
            existing_serialized = {
                json.dumps(item, ensure_ascii=False, sort_keys=True)
                for item in manual_cache
            }
            for item in visible_manual:
                serialized = json.dumps(item, ensure_ascii=False, sort_keys=True)
                if serialized not in existing_serialized and len(manual_cache) < MAX_IMAGES:
                    manual_cache.append(item)
                    existing_serialized.add(serialized)

    # Exact source provenance is eligible for upstream reuse.  Native/manual
    # rows are never candidates, including same-label and blank-label rows.
    candidates = [
        item
        for item in images
        if isinstance(item, dict) and _has_image_asset_provenance(item)
    ]
    initial_manual_seeds = [
        item
        for item in images
        if isinstance(item, dict)
        and not _has_image_asset_provenance(item)
        and _has_image_meaning(item)
    ] if not previous_enabled else []
    used_initial_manual_seed_ids: set[int] = set()
    assigned: set[int] = set()
    ordered_managed_rows: List[Dict[str, Any]] = []
    registration_claims: Dict[str, int] = {}
    for asset in selected_assets:
        import_uid = asset["import_source_uid"]
        if import_uid:
            registration_claims[import_uid] = registration_claims.get(import_uid, 0) + 1
    for asset in selected_assets:
        match_index: int | None = None
        for index, item in enumerate(candidates):
            if index in assigned or not isinstance(item, dict):
                continue
            if (
                _image_asset_row_uid(item) == asset["source_uid"]
                or (
                    bool(asset["asset_library_id"])
                    and _clean_string(item.get("asset_library_id"))
                    == asset["asset_library_id"]
                )
            ):
                match_index = index
                break
        if match_index is None:
            for index, item in enumerate(candidates):
                if index in assigned or not isinstance(item, dict):
                    continue
                if not _has_image_asset_provenance(item):
                    continue
                # A stable address belongs to exactly one upstream source.
                # Never relink an addressed dormant/current row by a readable
                # label or Asset ID when a different source_uid arrives.
                if (
                    _image_asset_row_uid(item)
                    or _clean_string(item.get("asset_library_id"))
                ):
                    continue
                row_asset_id = _clean_string(item.get("asset_id"))
                row_label = _clean_string(item.get("label"))
                row_project_uid = _clean_string(item.get("asset_project_uid"))
                same_project = (
                    not project_uid
                    or not row_project_uid
                    or row_project_uid == project_uid
                )
                if (
                    asset["verified"]
                    and same_project
                    and (
                        (
                            bool(asset["asset_id"])
                            and row_asset_id == asset["asset_id"]
                        )
                        or (
                            not row_asset_id
                            and row_label == asset["image_name"]
                        )
                    )
                ):
                    match_index = index
                    break
                if (
                    not asset["verified"]
                    and not bool(item.get("asset_verified"))
                    and row_label == asset["image_name"]
                ):
                    match_index = index
                    break
        if match_index is None:
            cached = _pop_dormant_asset_row(
                asset_cache,
                asset["source_uid"],
                asset["asset_library_id"],
            )
            if cached is not None:
                candidates.append(cached)
                match_index = len(candidates) - 1
        import_uid = asset["import_source_uid"]
        if (
            match_index is None
            and import_uid
            and registration_claims.get(import_uid) == 1
            and import_uid not in seen_source_uids
        ):
            # A committed Add supplies the only accepted identity handover.
            # Reuse the exact import row object so authored fields and @imageN
            # references follow its durable replacement through slot remapping.
            import_matches = [
                index
                for index, item in enumerate(candidates)
                if index not in assigned
                and _image_asset_row_uid(item) == import_uid
                and not item.get("asset_verified")
                and item.get("asset_source_kind") == "user"
            ]
            if len(import_matches) == 1:
                match_index = import_matches[0]
                _pop_dormant_asset_row(asset_cache, import_uid)
            elif not import_matches:
                cached_matches = [
                    item for item in asset_cache
                    if _image_asset_row_uid(item) == import_uid
                    and not item.get("asset_verified")
                    and item.get("asset_source_kind") == "user"
                ]
                if len(cached_matches) == 1:
                    cached = _pop_dormant_asset_row(asset_cache, import_uid)
                    if cached is not None:
                        candidates.append(cached)
                        match_index = len(candidates) - 1
        if match_index is None:
            # First connection only: a unique exact native identity may seed
            # the newly managed row, preserving already-authored Role/Target/
            # Color fields.  Later updates never use labels and must resume by
            # source_uid, preventing accidental rebinding after deselection.
            exact_manual_matches = [
                item
                for item in initial_manual_seeds
                if id(item) not in used_initial_manual_seed_ids
                and (
                    _clean_string(item.get("asset_id")) == asset["asset_id"]
                    if _clean_string(item.get("asset_id")) and asset["asset_id"]
                    else _clean_string(item.get("label")) == asset["image_name"]
                )
            ]
            if len(exact_manual_matches) == 1:
                seed = exact_manual_matches[0]
                used_initial_manual_seed_ids.add(id(seed))
                candidates.append(seed)
                match_index = len(candidates) - 1
                normalized_seed_rows = _normalize_dormant_image_rows(
                    [seed],
                    asset_rows=False,
                )
                if normalized_seed_rows:
                    seed_json = json.dumps(
                        normalized_seed_rows[0],
                        ensure_ascii=False,
                        sort_keys=True,
                    )
                    for cache_index, cached_manual in enumerate(manual_cache):
                        if json.dumps(
                            cached_manual,
                            ensure_ascii=False,
                            sort_keys=True,
                        ) == seed_json:
                            manual_cache.pop(cache_index)
                            break
        created_prompt_row = match_index is None
        if match_index is None:
            cached = _default_image_item(len(candidates) + 1)
            candidates.append(cached)
            match_index = len(candidates) - 1

        item = candidates[match_index]
        if (import_uid and registration_claims.get(import_uid) == 1 and import_uid not in seen_source_uids
                and (_image_asset_row_uid(item) == import_uid or item.get("asset_import_source_uid") == import_uid)):
            item["asset_import_source_uid"] = import_uid
        else:
            item.pop("asset_import_source_uid", None)
        follows_sub_type = created_prompt_row or _uses_registered_image_default(item, "image_sub_type")
        follows_custom_source = created_prompt_row or _uses_registered_image_default(item, "custom_source_type")
        follows_target = (created_prompt_row and not _clean_string(item.get("owner"))) or _uses_registered_image_default(item, "owner")
        assigned.add(match_index)
        # Remove an older cached snapshot when the visible/resumable row won.
        _pop_dormant_asset_row(
            asset_cache,
            asset["source_uid"],
            asset["asset_library_id"],
        )
        ordered_managed_rows.append(item)
        item["present"] = True
        if asset["verified"] or not _clean_string(item.get("label")):
            item["label"] = asset["image_name"]
        item["asset_source_uid"] = asset["source_uid"]
        item["asset_selection_order"] = asset["selection_order"]
        item["asset_managed"] = True
        item["asset_verified"] = bool(asset["verified"])
        item["asset_source_kind"] = asset["source_kind"]
        if asset["verified"]:
            item["asset_registration"] = _normalize_asset_registration(asset)
            item["asset_id"] = asset["asset_id"]
            item["asset_path"] = asset["asset_path"]
            item["asset_library_id"] = asset["asset_library_id"]
            item["asset_project_uid"] = asset["asset_project_uid"]
            item["asset_image_main_type_candidate"] = asset["image_main_type"]
            item["asset_image_sub_type_candidate"] = asset["image_sub_type"]
            item["asset_source_type_candidate"] = asset["source_type"]
            item["asset_scope_candidate"] = asset["scope_candidate"]
            item["asset_color_pick_candidates"] = asset["color_pick_candidates"]
            item["image_main_type"] = asset["image_main_type"]
            if follows_sub_type:
                item["image_sub_type"] = (
                    "" if asset["image_sub_type"] == _ANALYSIS_SUB_TYPE else asset["image_sub_type"]
                )
            item["source_type"] = asset["source_type"]
            if follows_custom_source:
                item["custom_source_type"] = asset["custom_source_type"]
            default_target = _default_image_target_for_main_type(
                item.get("source_type"),
                asset.get("image_name"),
                asset.get("asset_id"),
                item.get("image_sub_type"),
            )
            if follows_target:
                item["owner"] = default_target
            item["asset_default_target"] = default_target
            _normalize_image_binding_fields(item, MAX_VIDEOS)
        else:
            # External/imported selection contributes its readable name/order.
            # It never erases an existing Asset ID/path note, candidate, or user
            # role merely because project verification is not supplied.
            pass

    # Deselecting does not destroy authored fields.  It moves the complete row
    # out of the active token namespace and indexes it by source_uid for a later
    # reselect.  While connected, *only* the ordered selected rows stay visible
    # and active, so Prompt @imageN is identical to generator fan-out order.
    for index, item in enumerate(candidates):
        if index not in assigned:
            _upsert_dormant_asset_row(asset_cache, item)
    images = ordered_managed_rows[:MAX_IMAGES]
    if not images:
        images = [_default_image_item(1)]

    new_slots_by_object = {
        id(item): index
        for index, item in enumerate(images, start=1)
    }
    slot_map = {
        old_slot: new_slots_by_object.get(id(item), 0)
        for old_slot, item in enumerate(old_rows, start=1)
    }
    if any(old_slot != new_slot for old_slot, new_slot in slot_map.items()):
        _remap_image_source_references_in_state(normalized, slot_map)
    _renumber_image_rows(images)
    normalized["images"] = images
    normalized["image_asset"] = {
        "enabled": bool(connected),
        "project_id": _clean_string(payload.get("project_id")),
        "project_uid": project_uid,
        "project_root": _clean_string(payload.get("project_root")),
        "selection_id": _image_asset_selection_id(payload),
        "selected_assets": len(selected_assets),
        "verified_assets": sum(
            1 for asset in selected_assets if asset["verified"]
        ),
        "imported_images": sum(
            1 for asset in selected_assets if not asset["verified"]
        ),
        "ordered_source_uids": [
            asset["source_uid"] for asset in selected_assets
        ],
        "order_managed": True,
        "dormant_manual_rows": manual_cache,
        "dormant_asset_rows": asset_cache,
    }
    if _known_hmb_connected_payload(IMAGE_ASSET_INPUT_PARAMETER_NAME, payload):
        _prune_source_parse_diagnostic(
            normalized,
            IMAGE_ASSET_INPUT_PARAMETER_NAME,
        )
    return _normalize_state(normalized)


def _picker_payload_id(payload: Dict[str, Any]) -> str:
    run_id = _clean_string(payload.get("run_id"))
    if run_id:
        return run_id
    try:
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    except Exception:
        canonical = str(payload)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _source_identity_already_applied(
    state: Dict[str, Any],
    source_name: str,
    payload: Dict[str, Any],
    connected: bool,
) -> bool:
    """Return whether a persisted dashboard already represents one input.

    Source fingerprints intentionally live only for the lifetime of a node.
    Consequently, a restored workflow first observes both inputs as the
    disconnected fingerprint even when its serialized dashboard already
    contains the exact Picker/Image selection.  Frontend serialization also
    omits transport-only helper fields, so reapplying that same source can make
    the normalized JSON differ without representing a new upstream selection.

    This check is used only while establishing a disconnected in-memory
    fingerprint baseline.  Once a connected fingerprint has been observed,
    the full payload fingerprint remains authoritative, including metadata
    changes that retain the same run/selection identifiers.
    """

    if source_name == PICKER_INPUT_PARAMETER_NAME:
        applied = state.get("picker")
        if not isinstance(applied, dict):
            return False
        if bool(applied.get("enabled")) != bool(connected):
            return False
        if not connected:
            return True
        if not payload:
            return True
        if _clean_string(applied.get("run_id")) != _picker_payload_id(payload):
            return False
        if _clean_string(applied.get("selection_id")) != _clean_string(
            payload.get("selection_id")
        ):
            return False

        raw_videos = (
            payload.get("videos")
            if isinstance(payload.get("videos"), list)
            else []
        )
        canonical_videos, uid_managed = _canonical_uid_picker_video_rows(
            raw_videos
        )
        if uid_managed:
            expected_uids = [
                _picker_video_uid(item)
                for item in canonical_videos
                if isinstance(item, dict)
                and item.get("selected") is not False
                and _picker_video_uid(item)
            ][:MAX_VIDEOS]
            if list(applied.get("ordered_video_uids") or []) != expected_uids:
                return False
        return True

    if source_name == IMAGE_ASSET_INPUT_PARAMETER_NAME:
        applied = state.get("image_asset")
        if not isinstance(applied, dict):
            return False
        if bool(applied.get("enabled")) != bool(connected):
            return False
        if not connected:
            return True
        if not payload:
            return True
        if _clean_string(applied.get("selection_id")) != (
            _image_asset_selection_id(payload)
        ):
            return False
        if _clean_string(applied.get("project_uid")) != _clean_string(
            payload.get("project_uid")
        ):
            return False
        if _clean_string(applied.get("project_id")) != _clean_string(
            payload.get("project_id")
        ):
            return False
        return True

    return False


def _picker_video_uid(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    return _clean_string(item.get("video_uid") or item.get("source_uid"))


def _picker_video_order_value(item: Any, fallback: int) -> int:
    if not isinstance(item, dict):
        return fallback
    try:
        value = int(item.get("selection_order") or item.get("video_slot") or fallback)
    except Exception:
        value = fallback
    return value if value > 0 else fallback


def _canonical_uid_picker_video_rows(value: Any) -> tuple[List[Any], bool]:
    """Derive transient slots from stable-UID selection order.

    A legacy payload with no UID is returned byte-for-byte in its original row
    order. Once any selected row carries a UID, all UID rows are sorted by
    ``selection_order`` (with input order as the stable tie breaker) and receive
    the contiguous ``@video1..N`` addresses consumed by Prompt and Generator.
    """
    raw_rows = list(value) if isinstance(value, list) else []
    uid_managed = any(_picker_video_uid(row) for row in raw_rows)
    if not uid_managed:
        return raw_rows, False
    object_rows = [
        (index, row)
        for index, row in enumerate(raw_rows, start=1)
        if isinstance(row, dict)
    ]
    object_rows.sort(
        key=lambda entry: (
            _picker_video_order_value(entry[1], entry[0]),
            entry[0],
        )
    )
    original_uid_by_slot: Dict[int, str] = {}
    for fallback, (_, raw) in enumerate(object_rows, start=1):
        uid = _picker_video_uid(raw)
        if not uid:
            continue
        try:
            original_slot = int(raw.get("video_slot") or fallback)
        except Exception:
            original_slot = fallback
        if original_slot > 0:
            original_uid_by_slot[original_slot] = uid
    transient_slot_by_uid = {
        _picker_video_uid(raw): slot
        for slot, (_, raw) in enumerate(object_rows, start=1)
        if _picker_video_uid(raw)
    }
    ordered: List[Any] = []
    for transient_slot, (_, raw) in enumerate(object_rows, start=1):
        row = dict(raw)
        uid = _picker_video_uid(row)
        if uid:
            row["video_uid"] = uid
            row["source_uid"] = uid
            row["selection_order"] = transient_slot
            row["order_key"] = _clean_string(row.get("order_key")) or uid
            row["video_slot"] = transient_slot
            source_uid = _clean_string(
                row.get("source_video_uid")
                or row.get("companion_of_video_uid")
                or row.get("companion_video_uid")
            )
            explicit_source_fields = [
                key
                for key in ("source_video_slot", "companion_of_video_slot")
                if key in row and row.get(key) not in (None, "")
            ]
            declared_source_slot = 0
            if not source_uid:
                for source_slot_key in explicit_source_fields:
                    try:
                        old_source_slot = int(row.get(source_slot_key))
                    except Exception:
                        continue
                    declared_source_slot = old_source_slot
                    source_uid = original_uid_by_slot.get(old_source_slot, "")
                    if source_uid:
                        break
            if source_uid and source_uid in transient_slot_by_uid:
                source_slot = transient_slot_by_uid[source_uid]
                row["source_video_uid"] = source_uid
                row["companion_of_video_uid"] = source_uid
                if "source_video_slot" in row:
                    row["source_video_slot"] = source_slot
                if "companion_of_video_slot" in row:
                    row["companion_of_video_slot"] = source_slot
            elif source_uid or declared_source_slot > 0:
                # A companion source outside the selected list must not retain
                # a stale number that can now identify a different video.
                for source_slot_key in explicit_source_fields:
                    row[source_slot_key] = -1
        ordered.append(row)
    ordered.extend(row for row in raw_rows if not isinstance(row, dict))
    return ordered, True


def _remap_video_source_references(value: Any, slot_map: Dict[int, int]) -> str:
    source = "" if value is None else str(value)
    if not source or not slot_map:
        return source

    def replace(match: re.Match[str]) -> str:
        slot = int(match.group(1))
        if slot not in slot_map:
            return match.group(0)
        next_slot = int(slot_map.get(slot) or 0)
        return (
            f"@video{next_slot}"
            if next_slot > 0
            else f"[deselected video source #{slot}]"
        )

    return _hmb.substitute_prompt_references(source, re.compile(r"@video(\d+)(?!\d)", re.IGNORECASE), replace)


def _remap_video_slots_in_image(item: Dict[str, Any], slot_map: Dict[int, int]) -> None:
    if not slot_map:
        return
    _normalize_image_binding_fields(item, MAX_VIDEOS)
    picks = list(item.get("color_picks", [""]))
    scopes = list(item.get("binding_scopes", [""]))
    custom_scopes = list(item.get("binding_custom_scopes", [""]))
    slots = list(item.get("binding_video_slots", [1]))
    for index, old_slot in enumerate(slots):
        if old_slot not in slot_map:
            continue
        next_slot = int(slot_map.get(old_slot) or 0)
        if next_slot > 0:
            slots[index] = next_slot
        else:
            # A deselected source cannot leave an address that silently binds
            # the Color Pick to a different video promoted into that slot.
            picks[index] = ""
            slots[index] = 1
    item["color_picks"] = picks
    item["binding_scopes"] = scopes
    item["binding_custom_scopes"] = custom_scopes
    item["binding_video_slots"] = slots
    item["marker_video"] = slots[0] if slots else 1
    item["preview_marker"] = _remap_video_source_references(
        item.get("preview_marker"),
        slot_map,
    )
    try:
        old_auto_slot = int(item.get("picker_auto_video") or 0)
    except Exception:
        old_auto_slot = 0
    if old_auto_slot in slot_map:
        next_auto_slot = int(slot_map.get(old_auto_slot) or 0)
        item["picker_auto_video"] = next_auto_slot
        if next_auto_slot <= 0:
            item["picker_auto_color"] = ""
            item["picker_auto_source"] = ""

    bindings = _normalize_frame_range_bindings(
        item.get("frame_range_bindings"),
        item.get("frame_range_binding"),
    )
    remapped_bindings: Dict[str, Dict[str, Any]] = {}
    for binding in bindings.values():
        old_slot = _video_slot_number(binding.get("video_slot"), MAX_VIDEOS)
        next_slot = int(slot_map.get(old_slot, old_slot) or 0)
        if next_slot <= 0:
            continue
        next_binding = dict(binding)
        next_binding["video_slot"] = f"@video{next_slot}"
        color = _clean_string(next_binding.get("color_pick"))
        remapped_bindings[_frame_binding_key(next_slot, color)] = next_binding
    item["frame_range_bindings"] = remapped_bindings
    item["frame_range_binding"] = None


def _remap_video_source_references_in_state(
    state: Dict[str, Any],
    slot_map: Dict[int, int],
) -> None:
    if not slot_map:
        return
    for text in (state.get("text"), state.get("analysis_generated_text")):
        if isinstance(text, dict):
            for key, value in text.items():
                if key != "PRESERVED_TEXT":
                    text[key] = _remap_video_source_references(value, slot_map)
    videos = state.get("videos")
    if isinstance(videos, list):
        for item in videos:
            if isinstance(item, dict):
                item["keep_out"] = _remap_video_source_references(
                    item.get("keep_out"),
                    slot_map,
                )
    images = state.get("images")
    if isinstance(images, list):
        for item in images:
            if isinstance(item, dict):
                _remap_video_slots_in_image(item, slot_map)
    ui = state.get("ui")
    textarea_heights = ui.get("textarea_heights") if isinstance(ui, dict) else None
    if isinstance(textarea_heights, dict):
        remapped_heights: Dict[str, Any] = {}
        for key, height in textarea_heights.items():
            match = re.fullmatch(r"video:(\d+):keep_out", _clean_string(key))
            if match is None:
                remapped_heights[key] = height
                continue
            old_slot = int(match.group(1))
            next_slot = int(slot_map.get(old_slot, old_slot) or 0)
            if next_slot > 0:
                remapped_heights[f"video:{next_slot}:keep_out"] = height
        ui["textarea_heights"] = remapped_heights


def _upsert_dormant_video_row(
    rows: List[Dict[str, Any]],
    item: Dict[str, Any],
) -> None:
    uid = _picker_video_uid(item)
    if not uid:
        return
    row = _migrate_old_video_item(item, len(rows) + 1)
    row["video_uid"] = uid
    row["source_uid"] = uid
    try:
        previous_selection_order = int(
            item.get("selection_order") or item.get("slot") or 0
        )
    except Exception:
        previous_selection_order = 0
    row["selection_order"] = max(
        0,
        min(MAX_VIDEOS, previous_selection_order),
    )
    row["order_key"] = uid
    row["picker_managed"] = True
    row["slot"] = 0
    row["token"] = ""
    row["name"] = ""
    for index, existing in enumerate(rows):
        if _picker_video_uid(existing) == uid:
            rows[index] = row
            return
    rows.append(row)


def _prepare_uid_managed_video_rows(
    state: Dict[str, Any],
    payload_videos: List[Dict[str, Any]],
) -> tuple[
    List[Dict[str, Any]],
    List[Dict[str, Any]],
    List[Dict[str, Any]],
    Dict[str, Any],
]:
    """Merge selected Picker rows by UID and derive their transient slots."""
    picker = state.get("picker") if isinstance(state.get("picker"), dict) else {}
    old_rows = [
        item
        for item in state.get("videos", [])
        if isinstance(item, dict)
    ] if isinstance(state.get("videos"), list) else []
    dormant = _normalize_dormant_video_rows(
        picker.get("dormant_video_rows"),
        managed=True,
    )
    manual_cache = _normalize_dormant_video_rows(
        picker.get("dormant_manual_rows"),
        managed=False,
    )
    manual_context = _normalize_manual_video_context(
        picker.get(MANUAL_VIDEO_CONTEXT_KEY)
    )
    candidates_by_uid: Dict[str, Dict[str, Any]] = {}
    for item in [*dormant, *old_rows]:
        uid = _picker_video_uid(item)
        if uid:
            candidates_by_uid[uid] = item

    previously_uid_managed = bool(picker.get("order_managed"))
    generated_empty_placeholder = bool(
        int(picker.get("selected_video_count") or 0) == 0
        and len(old_rows) == 1
        and _migrate_old_video_item(old_rows[0], 1)
        == _migrate_old_video_item(_default_video_item(1), 1)
    )
    if not previously_uid_managed:
        # Snapshot every native row before positional Picker adoption assigns a
        # UID to it.  The old implementation cached only rows outside the new
        # selected count, so @video1 could never return on disconnect.
        manual_cache = (
            []
            if generated_empty_placeholder
            else _normalize_dormant_video_rows(
                old_rows,
                managed=False,
            )[:MAX_VIDEOS]
        )
        entry_snapshot = _manual_video_context_snapshot(state)
        manual_context = {
            "version": 1,
            "before": copy.deepcopy(entry_snapshot),
            "after": copy.deepcopy(entry_snapshot),
        }
    used_old_row_ids: set[int] = set()
    new_slot_by_old_row_id: Dict[int, int] = {}
    selected_rows: List[Dict[str, Any]] = []
    for slot, payload_row in enumerate(payload_videos, start=1):
        uid = _picker_video_uid(payload_row)
        if not uid:
            continue
        previous = candidates_by_uid.pop(uid, None)
        if previous is None and not previously_uid_managed and slot <= len(old_rows):
            positional = old_rows[slot - 1]
            if not _picker_video_uid(positional):
                previous = positional
        if previous is None:
            row = _default_video_item(slot)
        else:
            used_old_row_ids.add(id(previous))
            new_slot_by_old_row_id[id(previous)] = slot
            row = _migrate_old_video_item(previous, slot)
        row["slot"] = slot
        row["token"] = f"@video{slot}"
        row["name"] = _slot_name("VIDEO", slot)
        row["video_uid"] = uid
        row["source_uid"] = uid
        row["selection_order"] = slot
        row["order_key"] = _clean_string(payload_row.get("order_key")) or uid
        row["picker_managed"] = True
        row["manual"] = True
        selected_rows.append(row)

    selected_uids = {_picker_video_uid(item) for item in selected_rows}
    dormant_out: List[Dict[str, Any]] = []
    for item in [*dormant, *old_rows]:
        uid = _picker_video_uid(item)
        if uid and uid not in selected_uids:
            _upsert_dormant_video_row(dormant_out, item)
        # While UID order is managed, Prompt's add/delete controls are locked.
        # Any UID-less visible row is a transient placeholder, never a new
        # manual asset to append to the immutable pre-connection snapshot.

    new_slot_by_uid = {
        _picker_video_uid(item): slot
        for slot, item in enumerate(selected_rows, start=1)
    }
    previous_picker_slot_by_uid: Dict[str, int] = {}
    for item in [*dormant, *old_rows]:
        uid = _picker_video_uid(item)
        if not uid:
            continue
        try:
            previous_slot = int(
                item.get("selection_order") or item.get("slot") or 0
            )
        except Exception:
            previous_slot = 0
        if previous_slot > 0:
            previous_picker_slot_by_uid[uid] = previous_slot
    picker_row_slot_map = {
        previous_slot: new_slot_by_uid.get(uid, 0)
        for uid, previous_slot in previous_picker_slot_by_uid.items()
    }
    slot_map: Dict[int, int] = {}
    for old_slot, item in enumerate(old_rows, start=1):
        uid = _picker_video_uid(item)
        if uid:
            slot_map[old_slot] = new_slot_by_uid.get(uid, 0)
        elif id(item) in used_old_row_ids:
            slot_map[old_slot] = new_slot_by_old_row_id.get(id(item), old_slot)
        else:
            slot_map[old_slot] = 0
    if generated_empty_placeholder and picker_row_slot_map:
        # The restored empty row is not a real source that was deselected.
        # Only an exact dormant UID can carry its former address forward;
        # missing/foreign UIDs still map to zero and clear invalid bindings.
        slot_map.update(picker_row_slot_map)
    if previously_uid_managed and generated_empty_placeholder and not selected_rows:
        # The already-empty Picker still displays the same blank row. Dormant
        # sources were remapped on their actual deselection, not on this read.
        # Repeating it erases the Editor's measured textarea height forever.
        slot_map = {}
    if any(old != new for old, new in slot_map.items()):
        context_before_sync = _manual_video_context_snapshot(state)
        _remap_video_source_references_in_state(state, slot_map)
        for item in selected_rows:
            item["keep_out"] = _remap_video_source_references(
                item.get("keep_out"),
                picker_row_slot_map or slot_map,
            )
        manual_context = _advance_manual_video_context(
            manual_context,
            context_before_sync,
            _manual_video_context_snapshot(state),
        )
    return selected_rows, dormant_out, manual_cache[:MAX_VIDEOS], manual_context


_PICKER_AUTO_DEPTH_FIELDS = (
    "label",
    "present",
    "video_main_type",
    "video_sub_type",
    "source_type",
    "custom_source_type",
    "control_role",
    "custom_control_role",
    "picker_auto_label",
)


def _picker_auto_depth_field_value(field: str, value: Any) -> Any:
    if field == "present":
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value != 0
        return _clean_string(value).casefold() in {
            "1",
            "true",
            "yes",
            "on",
        }
    if field == "control_role":
        return _canonical_video_role(value)
    return _clean_string(value)


def _normalize_picker_auto_depth(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    raw_fields = value.get("fields")
    if not isinstance(raw_fields, dict):
        return {}
    fields: Dict[str, Dict[str, Any]] = {}
    for field in _PICKER_AUTO_DEPTH_FIELDS:
        entry = raw_fields.get(field)
        if not isinstance(entry, dict) or "assigned" not in entry or "previous" not in entry:
            continue
        fields[field] = {
            "assigned": _picker_auto_depth_field_value(
                field,
                entry.get("assigned"),
            ),
            "previous": _picker_auto_depth_field_value(
                field,
                entry.get("previous"),
            ),
        }
    main_entry = fields.get("video_main_type")
    sub_entry = fields.get("video_sub_type")
    if isinstance(main_entry, dict) and isinstance(sub_entry, dict):
        for state_key in ("assigned", "previous"):
            migrated_main, migrated_sub = _migrate_video_taxonomy_pair(
                main_entry.get(state_key),
                sub_entry.get(state_key),
            )
            main_entry[state_key] = migrated_main
            sub_entry[state_key] = migrated_sub
    if not fields:
        return {}
    return {
        "pair_run_id": _clean_string(value.get("pair_run_id")),
        "fields": fields,
    }


def _picker_video_claims_generated_depth(item: Any, slot: int) -> bool:
    if not isinstance(item, dict) or int(slot or 0) not in range(1, MAX_VIDEOS + 1):
        return False
    media_kind = re.sub(
        r"[^a-z0-9]+",
        "_",
        _clean_string(item.get("media_kind")).casefold(),
    ).strip("_")
    if media_kind in {"maya_depth_playblast", "blender_depth_render"}:
        return True
    source_type_hint = _clean_string(item.get("source_type_hint"))
    control_role_hint = _canonical_video_role(item.get("control_role_hint"))
    source_slot_value = (
        item.get("source_video_slot")
        if item.get("source_video_slot") not in (None, "")
        else item.get("companion_of_video_slot")
    )
    if source_slot_value in (None, ""):
        return False
    return (
        source_type_hint == "Depth / Spatial Reference"
        and control_role_hint == "Spatial Alignment Verification Only"
        and _picker_companion_source_slot(item) in range(1, MAX_VIDEOS + 1)
    )


def _picker_companion_source_slot(item: Any) -> int:
    """Return a Picker companion source slot without coercing zero to one.

    Prompt's ordinary video-slot normalizer deliberately maps an empty/zero
    address to ``@video1``. Packed Picker provenance uses an explicit zero to
    mean that a selected Depth or Motion Guide was published without a Mask.
    A missing source field is incomplete provenance, so companion validation
    needs a lossless source address instead.
    """

    if not isinstance(item, dict):
        return -1
    source_is_explicit = (
        "source_video_slot" in item
        and item.get("source_video_slot") not in (None, "")
    )
    companion_is_explicit = (
        "companion_of_video_slot" in item
        and item.get("companion_of_video_slot") not in (None, "")
    )
    if not source_is_explicit and not companion_is_explicit:
        return -1

    def parse_slot(value: Any) -> int:
        text = _clean_string(value)
        match = re.fullmatch(
            r"(?:@?video)?\s*([0-9]+)",
            text,
            re.IGNORECASE,
        )
        try:
            parsed = int(match.group(1) if match is not None else value)
        except Exception:
            return -1
        return parsed if parsed in range(0, MAX_VIDEOS + 1) else -1

    source_slot = (
        parse_slot(item.get("source_video_slot"))
        if source_is_explicit
        else -1
    )
    companion_slot = (
        parse_slot(item.get("companion_of_video_slot"))
        if companion_is_explicit
        else -1
    )
    if source_is_explicit and companion_is_explicit:
        return source_slot if source_slot == companion_slot else -1
    return source_slot if source_is_explicit else companion_slot


def _picker_video_is_generated_depth(
    item: Any,
    slot: int,
    source_pair_run_id: str = "",
    picker_mode: str = "",
) -> bool:
    """Recognize a validated Picker relative-depth output.

    A companion linked to a Mask must carry the Mask source's non-empty
    pair/bundle identity.  A packed standalone Depth row uses source slot zero
    and is authoritative from its own non-empty identity.  The caller resolves
    whether a non-zero source is an actual Mask; retaining the string argument
    keeps the legacy ``@video1`` Color bundle API compatible.
    ``media_kind`` is the primary discriminator.  The exact source/role hints
    plus a source-slot link are accepted as a compatibility shape.  The
    declared media type is honored in whichever valid Prompt video slot the
    Picker supplies; Prompt does not reserve a slot for a creative role.
    """
    if not _picker_video_claims_generated_depth(item, slot):
        return False
    source_slot = _picker_companion_source_slot(item)
    depth_pair_run_id = _clean_string(
        item.get("bundle_run_id") or item.get("pair_run_id")
    )
    expected_pair_run_id = _clean_string(source_pair_run_id)
    if source_slot < 0 or not depth_pair_run_id:
        return False
    if source_slot > 0 and (
        not expected_pair_run_id
        or depth_pair_run_id != expected_pair_run_id
    ):
        return False
    media_contract = (
        _clean_string(item.get("media_kind")),
        _clean_string(item.get("video_role")),
        _clean_string(item.get("depth_profile")),
    )
    maya_contract = (
        "maya_depth_playblast",
        "maya_depth_companion",
        PICKER_DEPTH_PROFILE,
    )
    blender_contract = (
        "blender_depth_render",
        "blender_depth_companion",
        BLENDER_DEPTH_PROFILE,
    )
    source_mode = _clean_string(picker_mode).casefold()
    return bool(
        (source_mode in {"", "maya"} and media_contract == maya_contract)
        or (source_mode == "blender" and media_contract == blender_contract)
    )


def _normalize_picker_auto_motion_guide(value: Any) -> Dict[str, Any]:
    normalized = _normalize_picker_auto_depth(value)
    if not normalized:
        return {}
    return {
        "bundle_run_id": _clean_string(
            value.get("bundle_run_id") or value.get("pair_run_id")
        ),
        "fields": normalized["fields"],
    }


def _normalize_picker_motion_guide_summary(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    profile = _clean_string(value.get("profile"))
    if profile not in (PICKER_MOTION_GUIDE_PROFILES | {BLENDER_MOTION_GUIDE_PROFILE}):
        return {}

    def bounded_count(field: str) -> int:
        try:
            return max(0, int(value.get(field) or 0))
        except Exception:
            return 0

    if profile == BLENDER_MOTION_GUIDE_PROFILE:
        # The Blender guide is a camera-projected spatial/rig guide. It does
        # not carry Maya's face-channel or blendshape provenance, even when a
        # restored dashboard state contains stale or hand-edited face fields.
        return {
            "profile": profile,
            "semantic_face": False,
            "target_count": 0,
            "channel_count": 0,
            "driver_count": 0,
            "landmark_count": 0,
            "rasterized_sample_count": 0,
            "hidden_or_occluded_sample_count": 0,
            "semantic_groups": [],
            "final_blendshape_values_in_sidecar": False,
            "raw_curve_geometry_rendered": False,
        }

    groups = sorted({
        _clean_string(item)
        for item in value.get("semantic_groups", [])
        if _clean_string(item) in {"brow", "eyelid", "mouth", "jaw"}
    }) if isinstance(value.get("semantic_groups"), list) else []
    return {
        "profile": profile,
        "semantic_face": bool(value.get("semantic_face")),
        "target_count": bounded_count("target_count"),
        "channel_count": bounded_count("channel_count"),
        "driver_count": bounded_count("driver_count"),
        "landmark_count": bounded_count("landmark_count"),
        "rasterized_sample_count": bounded_count("rasterized_sample_count"),
        "hidden_or_occluded_sample_count": bounded_count(
            "hidden_or_occluded_sample_count"
        ),
        "semantic_groups": groups,
        "final_blendshape_values_in_sidecar": bool(
            value.get("final_blendshape_values_in_sidecar")
        ),
        "raw_curve_geometry_rendered": False,
    }


def _picker_motion_guide_summary(item: Any) -> Dict[str, Any]:
    if not isinstance(item, dict):
        return {}
    profile = _clean_string(item.get("motion_guide_profile"))
    if profile not in (PICKER_MOTION_GUIDE_PROFILES | {BLENDER_MOTION_GUIDE_PROFILE}):
        return {}
    report = (
        item.get("motion_guide_report")
        if isinstance(item.get("motion_guide_report"), dict)
        else {}
    )
    face = (
        report.get("face_semantics")
        if isinstance(report.get("face_semantics"), dict)
        else {}
    )

    def safe_count(field: str) -> int:
        try:
            return max(0, int(face.get(field) or 0))
        except Exception:
            return 0

    allowed_groups = {"brow", "eyelid", "mouth", "jaw"}
    groups = {
        _clean_string(group)
        for group in (
            report.get("semantic_groups")
            if isinstance(report.get("semantic_groups"), list)
            else []
        )
        if _clean_string(group) in allowed_groups
    }
    targets = report.get("targets")
    if isinstance(targets, list):
        for target in targets:
            if isinstance(target, dict):
                groups.update(
                    _clean_string(group)
                    for group in (
                        target.get("semantic_groups")
                        if isinstance(target.get("semantic_groups"), list)
                        else []
                    )
                    if _clean_string(group) in allowed_groups
                )
            channels = (
                target.get("face_channels")
                if isinstance(target, dict)
                and isinstance(target.get("face_channels"), list)
                else []
            )
            for channel in channels:
                group = (
                    _clean_string(channel.get("group"))
                    if isinstance(channel, dict)
                    else ""
                )
                if group in allowed_groups:
                    groups.add(group)
    try:
        face_schema_version = int(face.get("schema_version") or 0)
    except Exception:
        face_schema_version = 0
    semantic_face = bool(
        profile == PICKER_MOTION_GUIDE_PROFILE
        and _clean_string(face.get("schema")) == "hmb-maya-face-semantics"
        and face_schema_version == 2
        and _clean_string(face.get("channel_source_policy"))
        == "final_evaluated_blendshape_weight_raw_value"
        and _clean_string(face.get("controller_policy"))
        == "connected_numeric_nurbs_curve_controller_plug_raw_value_provenance_only"
        and _clean_string(face.get("raster_policy"))
        == (
            "surface_pinned_brow_eyelid_mouth_jaw_landmarks_only;"
            "raw_nurbs_curve_geometry_never_rendered"
        )
        and _clean_string(face.get("visibility_policy"))
        == "front_facing_vertex_normal_plus_camera_ray_first_hit_visible_only"
        and face.get("curve_geometry_rendered") is False
    )
    return _normalize_picker_motion_guide_summary({
        "profile": profile,
        "semantic_face": semantic_face,
        "target_count": safe_count("target_count"),
        "channel_count": safe_count("channel_count"),
        "driver_count": safe_count("driver_count"),
        "landmark_count": safe_count("landmark_count"),
        "rasterized_sample_count": safe_count("rasterized_sample_count"),
        "hidden_or_occluded_sample_count": safe_count(
            "hidden_or_occluded_sample_count"
        ),
        "semantic_groups": sorted(groups),
        "final_blendshape_values_in_sidecar": semantic_face,
        "raw_curve_geometry_rendered": False,
    })


def _picker_video_claims_generated_motion_guide(
    item: Any,
    slot: int,
) -> bool:
    if not isinstance(item, dict) or int(slot or 0) not in range(1, MAX_VIDEOS + 1):
        return False
    media_kind = re.sub(
        r"[^a-z0-9]+",
        "_",
        _clean_string(item.get("media_kind")).casefold(),
    ).strip("_")
    if media_kind in {"maya_motion_guide", "blender_motion_guide"}:
        return True
    source_slot_value = (
        item.get("source_video_slot")
        if item.get("source_video_slot") not in (None, "")
        else item.get("companion_of_video_slot")
    )
    return (
        _clean_string(item.get("source_type_hint"))
        == "Motion Guide / Retargeting Reference"
        and _canonical_video_role(item.get("control_role_hint"))
        == "Derived Motion Decoding Only"
        and _picker_companion_source_slot(item) in range(1, MAX_VIDEOS + 1)
    )


def _picker_video_is_generated_motion_guide(
    item: Any,
    slot: int,
    source_bundle_run_id: str = "",
    picker_mode: str = "",
) -> bool:
    if not _picker_video_claims_generated_motion_guide(item, slot):
        return False
    source_slot = _picker_companion_source_slot(item)
    item_bundle_run_id = _clean_string(item.get("bundle_run_id"))
    expected_bundle_run_id = _clean_string(source_bundle_run_id)
    valid_provenance = bool(
        source_slot >= 0
        and item_bundle_run_id
        and (
            source_slot == 0
            or (
                expected_bundle_run_id
                and item_bundle_run_id == expected_bundle_run_id
            )
        )
    )
    media_contract = (
        _clean_string(item.get("media_kind")),
        _clean_string(item.get("video_role")),
        _clean_string(item.get("motion_guide_profile")),
    )
    source_mode = _clean_string(picker_mode).casefold()
    return bool(
        valid_provenance
        and (
            (
                source_mode in {"", "maya"}
                and media_contract[:2]
                == ("maya_motion_guide", "maya_motion_guide_companion")
                and media_contract[2] == PICKER_MOTION_GUIDE_PROFILE
            )
            or (
                source_mode == "blender"
                and media_contract
                == (
                    "blender_motion_guide",
                    "blender_motion_guide_companion",
                    BLENDER_MOTION_GUIDE_PROFILE,
                )
            )
        )
    )


def _assign_picker_generated_motion_guide(
    item: Dict[str, Any],
    bundle_run_id: str,
    assigned_values: Dict[str, Any],
) -> None:
    previous_auto = _normalize_picker_auto_motion_guide(
        item.get("picker_auto_motion_guide")
    )
    normalized_bundle_run_id = _clean_string(bundle_run_id)
    same_generation = bool(
        normalized_bundle_run_id
        and previous_auto.get("bundle_run_id") == normalized_bundle_run_id
    )
    previous_fields = previous_auto.get("fields", {})
    next_fields: Dict[str, Dict[str, Any]] = {}
    for field, raw_assigned in assigned_values.items():
        if field not in _PICKER_AUTO_DEPTH_FIELDS:
            continue
        current = _picker_auto_depth_field_value(field, item.get(field))
        assigned = _picker_auto_depth_field_value(field, raw_assigned)
        previous_entry = previous_fields.get(field)
        previous_assigned = (
            _picker_auto_depth_field_value(
                field,
                previous_entry.get("assigned"),
            )
            if isinstance(previous_entry, dict)
            else None
        )
        if (
            same_generation
            and isinstance(previous_entry, dict)
            and current != previous_assigned
        ):
            # The same Picker generation has already assigned this field. A
            # different current value is a later Prompt edit, not stale source
            # data. Keep the override and retain the old automation fingerprint
            # so disconnect/invalid provenance will not roll it back.
            next_fields[field] = dict(previous_entry)
            continue
        if (
            isinstance(previous_entry, dict)
            and current == previous_assigned
        ):
            previous = _picker_auto_depth_field_value(
                field,
                previous_entry.get("previous"),
            )
        else:
            previous = current
        item[field] = assigned
        next_fields[field] = {
            "assigned": assigned,
            "previous": previous,
        }
    item["picker_auto_motion_guide"] = {
        "bundle_run_id": normalized_bundle_run_id,
        "fields": next_fields,
    }


def _release_picker_generated_motion_guide(
    item: Dict[str, Any],
) -> bool:
    had_summary = bool(
        _normalize_picker_motion_guide_summary(
            item.get("picker_motion_guide_summary")
        )
    )
    previous_auto = _normalize_picker_auto_motion_guide(
        item.get("picker_auto_motion_guide")
    )
    if not previous_auto:
        item["picker_auto_motion_guide"] = {}
        item["picker_motion_guide_summary"] = {}
        return had_summary
    for field, entry in previous_auto.get("fields", {}).items():
        current = _picker_auto_depth_field_value(field, item.get(field))
        assigned = _picker_auto_depth_field_value(
            field,
            entry.get("assigned"),
        )
        if current == assigned:
            item[field] = _picker_auto_depth_field_value(
                field,
                entry.get("previous"),
            )
    item["picker_auto_motion_guide"] = {}
    item["picker_motion_guide_summary"] = {}
    return True


def _invalidate_picker_generated_motion_guide(
    item: Dict[str, Any],
) -> bool:
    if _release_picker_generated_motion_guide(item):
        return True
    auto_label = _clean_string(item.get("picker_auto_label"))
    if (
        auto_label
        and _clean_string(item.get("label")) == auto_label
        and _clean_string(item.get("source_type"))
        == "Motion Guide / Retargeting Reference"
        and _canonical_video_role(item.get("control_role"))
        == "Derived Motion Decoding Only"
        and not _clean_string(item.get("custom_source_type"))
        and not _clean_string(item.get("custom_control_role"))
    ):
        item["label"] = ""
        item["present"] = False
        item["source_type"] = "Role Required / Select Video Type"
        item["custom_source_type"] = ""
        item["control_role"] = ""
        item["custom_control_role"] = ""
        item["picker_auto_label"] = ""
        return True
    return False


def _assign_picker_generated_depth(
    item: Dict[str, Any],
    pair_run_id: str,
    assigned_values: Dict[str, Any],
) -> None:
    previous_auto = _normalize_picker_auto_depth(
        item.get("picker_auto_depth")
    )
    normalized_pair_run_id = _clean_string(pair_run_id)
    same_generation = bool(
        normalized_pair_run_id
        and previous_auto.get("pair_run_id") == normalized_pair_run_id
    )
    previous_fields = previous_auto.get("fields", {})
    next_fields: Dict[str, Dict[str, Any]] = {}
    for field, raw_assigned in assigned_values.items():
        if field not in _PICKER_AUTO_DEPTH_FIELDS:
            continue
        current = _picker_auto_depth_field_value(field, item.get(field))
        assigned = _picker_auto_depth_field_value(field, raw_assigned)
        previous_entry = previous_fields.get(field)
        previous_assigned = (
            _picker_auto_depth_field_value(
                field,
                previous_entry.get("assigned"),
            )
            if isinstance(previous_entry, dict)
            else None
        )
        if (
            same_generation
            and isinstance(previous_entry, dict)
            and current != previous_assigned
        ):
            # Preserve a Prompt-authored override while the exact generated
            # Depth source is merely being re-applied during a local UI commit.
            next_fields[field] = dict(previous_entry)
            continue
        if (
            isinstance(previous_entry, dict)
            and current == previous_assigned
        ):
            previous = _picker_auto_depth_field_value(
                field,
                previous_entry.get("previous"),
            )
        else:
            previous = current
        item[field] = assigned
        next_fields[field] = {
            "assigned": assigned,
            "previous": previous,
        }
    item["picker_auto_depth"] = {
        "pair_run_id": normalized_pair_run_id,
        "fields": next_fields,
    }


def _release_picker_generated_depth(item: Dict[str, Any]) -> bool:
    previous_auto = _normalize_picker_auto_depth(
        item.get("picker_auto_depth")
    )
    if not previous_auto:
        item["picker_auto_depth"] = {}
        return False
    for field, entry in previous_auto.get("fields", {}).items():
        current = _picker_auto_depth_field_value(field, item.get(field))
        assigned = _picker_auto_depth_field_value(
            field,
            entry.get("assigned"),
        )
        if current == assigned:
            item[field] = _picker_auto_depth_field_value(
                field,
                entry.get("previous"),
            )
    item["picker_auto_depth"] = {}
    return True


def _invalidate_picker_generated_depth(item: Dict[str, Any]) -> bool:
    """Release tracked Depth automation or deactivate an untracked legacy row."""
    if _release_picker_generated_depth(item):
        return True
    auto_label = _clean_string(item.get("picker_auto_label"))
    if (
        auto_label
        and _clean_string(item.get("label")) == auto_label
        and _clean_string(item.get("source_type"))
        == "Depth / Spatial Reference"
        and _canonical_video_role(item.get("control_role"))
        == "Spatial Alignment Verification Only"
        and not _clean_string(item.get("custom_source_type"))
        and not _clean_string(item.get("custom_control_role"))
    ):
        item["label"] = ""
        item["present"] = False
        item["source_type"] = "Role Required / Select Video Type"
        item["custom_source_type"] = ""
        item["control_role"] = ""
        item["custom_control_role"] = ""
        item["picker_auto_label"] = ""
        return True
    return False


def _clear_image_bindings_for_generated_depth(
    images: List[Dict[str, Any]],
    depth_slots: set[int],
    video_count: int,
) -> None:
    """Compatibility hook that preserves every user-authored image binding.

    A generated typed source may change how a binding is interpreted, but a
    connection is additive and cannot erase Color Picks, local bindings, or
    optional frame ranges. Invalid or unsuitable bindings are reported as
    non-blocking notes by Prompt compilation and remain editable by the user.
    """
    return


def _picker_match_candidates(images: List[Dict[str, Any]], marker: Dict[str, Any], assigned: set[int]) -> List[int]:
    asset_id = _clean_string(marker.get("asset_id"))
    if not asset_id:
        return []
    matches = [
        index
        for index, item in enumerate(images)
        if (
            _clean_string(item.get("asset_id")) == asset_id
            or (
                not _clean_string(item.get("asset_id"))
                and not _clean_string(item.get("asset_source_uid"))
                and not bool(item.get("asset_managed"))
                and _clean_string(item.get("label")) == asset_id
            )
        )
    ]
    root = _clean_string(marker.get("subject_root"))
    if root and len(matches) > 1:
        by_root = [i for i in matches if _clean_string(images[i].get("owner")) == root]
        if by_root:
            matches = by_root
    # A prior match cannot make an otherwise ambiguous asset unique.
    return [] if len(matches) == 1 and matches[0] in assigned else matches


def _picker_video_has_media(value: Any) -> bool:
    """Return whether a PICKER_OUT video row names concrete media.

    Picker UI slot rows can exist before the DCC/FFmpeg has produced anything.
    Those rows are configuration placeholders and must never activate Prompt
    @video slots.
    """
    return bool(
        isinstance(value, dict)
        and _clean_string(value.get("video_path") or value.get("video"))
    )


def _picker_video_is_mask_bundle_source(item: Any, slot: int) -> bool:
    """Recognize a typed Mask or the untyped legacy Maya @video1 Color source."""

    if not isinstance(item, dict):
        return False
    media_kind = re.sub(
        r"[^a-z0-9]+",
        "_",
        _clean_string(item.get("media_kind")).casefold(),
    ).strip("_")
    video_role = re.sub(
        r"[^a-z0-9]+",
        "_",
        _clean_string(item.get("video_role")).casefold(),
    ).strip("_")
    if (
        media_kind == "maya_color_assignment_mask"
        or video_role == "maya_color_assignment_mask"
    ):
        return True
    if (
        media_kind == "blender_color_assignment_mask"
        or video_role == "blender_color_assignment_mask"
    ):
        return bool(
            media_kind == "blender_color_assignment_mask"
            and video_role == "blender_color_assignment_mask"
        )
    # Pre-packed Picker payloads authored the Color bundle at @video1 without
    # a media_kind/video_role discriminator.  Do not let a typed Original (or
    # another typed row) inherit that compatibility authority merely because
    # packing placed it first.
    return bool(int(slot or 0) == 1 and not media_kind and not video_role)


def _picker_media_engine(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    media_kind = _clean_string(item.get("media_kind")).casefold()
    video_role = _clean_string(item.get("video_role")).casefold()
    if media_kind.startswith("blender_") or video_role.startswith("blender_"):
        return "blender"
    if media_kind.startswith("maya_") or video_role.startswith("maya_"):
        return "maya"
    return ""


def _picker_video_is_imported_reference(item: Any) -> bool:
    """Read the explicit import contract independently of the active DCC."""
    return isinstance(item, dict) and all(
        _clean_string(item.get(key)).casefold() == expected
        for key, expected in (("generation_role", "imported"),
                              ("media_kind", "imported_mp4_reference"),
                              ("video_role", "user_imported_reference")))


def _picker_blender_media_role_valid(item: Any) -> bool:
    """Require an exact Blender kind/role pair before claiming DCC provenance."""

    if not isinstance(item, dict):
        return False
    blender_roles = {
        "blender_original_render": "blender_original_render",
        "blender_color_assignment_mask": "blender_color_assignment_mask",
        "blender_depth_render": "blender_depth_companion",
        "blender_motion_guide": "blender_motion_guide_companion",
    }
    media_kind = _clean_string(item.get("media_kind"))
    return (
        media_kind in blender_roles
        and _clean_string(item.get("video_role")) == blender_roles[media_kind]
    )


def _picker_companion_expected_run_id(
    item: Dict[str, Any],
    slot: int,
    videos_by_slot: Dict[int, Dict[str, Any]],
) -> str | None:
    """Resolve the actual Mask identity for a typed Picker output.

    ``""`` is the valid standalone sentinel (source slot zero); ``None`` means
    a non-zero source is missing, is not a Mask, or has no bundle identity.
    """

    source_slot = _picker_companion_source_slot(item)
    if source_slot < 0:
        return None
    if source_slot == 0:
        return ""
    source = videos_by_slot.get(source_slot)
    if not isinstance(source, dict):
        return None
    # Preserve the historical typed-@video1 shape, where the companion row
    # itself also carried the old implicit Color bundle identity.
    if (
        source is item
        and source_slot == int(slot or 0) == 1
        and _picker_media_engine(item) != "blender"
    ):
        return _clean_string(
            item.get("bundle_run_id") or item.get("pair_run_id")
        ) or None
    if not _picker_video_is_mask_bundle_source(source, source_slot):
        return None
    companion_engine = _picker_media_engine(item)
    mask_engine = _picker_media_engine(source)
    if companion_engine == "blender" and mask_engine != "blender":
        return None
    if companion_engine == "maya" and mask_engine == "blender":
        return None
    return _clean_string(
        source.get("bundle_run_id") or source.get("pair_run_id")
    ) or None


def _release_picker_video_row_provenance(
    item: Dict[str, Any],
    slot: int,
) -> Dict[str, Any]:
    """Convert one connected Picker row back into an ordinary Prompt row."""

    row = _migrate_old_video_item(item, slot)
    _invalidate_picker_generated_depth(row)
    _invalidate_picker_generated_motion_guide(row)
    row.update({
        "slot": slot,
        "token": f"@video{slot}",
        "name": _slot_name("VIDEO", slot),
        "video_uid": "",
        "source_uid": "",
        "selection_order": 0,
        "order_key": "",
        "picker_managed": False,
        "picker_companion_kind": "",
        "picker_companion_source_slot": -1,
        "picker_companion_source_uid": "",
        "picker_companion_validated": False,
        "manual": True,
    })
    return row


def _renumber_video_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        _release_picker_video_row_provenance(item, slot)
        if bool(item.get("picker_managed") or _picker_video_uid(item))
        else {
            **_migrate_old_video_item(item, slot),
            "slot": slot,
            "token": f"@video{slot}",
            "name": _slot_name("VIDEO", slot),
            "manual": True,
        }
        for slot, item in enumerate(rows[:MAX_VIDEOS], start=1)
        if isinstance(item, dict)
    ]


def _apply_picker_payload(state: Dict[str, Any], payload: Dict[str, Any], connected: bool = False) -> Dict[str, Any]:
    """Apply DCC picker binding data while preserving manual Color Pick edits.

    A marker is assigned only when its exact Asset ID equals the image row's
    Asset ID, or its Image Name for native legacy rows with no upstream
    provenance. External IMAGE_IMPORT_IN rows never enter this fallback.
    Picker data never authors image Main Type, Target, Image Sub Type,
    ordinary-video roles, Keep Out, or VFX. Valid generated DCC media adds its
    declared type/role and provenance without deleting user Color Picks, local
    bindings, or optional frame ranges. Invalid companion provenance keeps the
    connected file as an independent ordinary source while dropping only its
    matched-bundle authority. Row order, normalized text, visual similarity,
    and fallback assignment never create a binding.
    """
    normalized = _normalize_state(state)
    previous_picker = normalized.get("picker") if isinstance(normalized.get("picker"), dict) else {}
    has_unstructured_input = _merge_unstructured_payload_intent(
        normalized,
        payload,
    )
    if has_unstructured_input and set(payload).issubset({_UNSTRUCTURED_INPUT_KEY}):
        if isinstance(previous_picker, dict):
            previous_picker["enabled"] = bool(
                connected or previous_picker.get("enabled")
            )
        return _normalize_state(normalized)
    payload_mode = _clean_string(payload.get("mode")).lower() if isinstance(payload, dict) else ""
    payload_schema = _clean_string(payload.get("schema")) if isinstance(payload, dict) else ""
    scene_engine = _clean_string(payload.get("scene_engine")).lower() if isinstance(payload, dict) else ""
    payload_has_foreign_identity = bool(
        payload
        and (
            payload_mode not in {"", "maya", "blender"}
            or payload_schema not in {"", "hmb-prompt-library-picker-binding"}
            or (payload_mode == "blender" and scene_engine not in {"", "blender"})
        )
    )
    payload_has_picker_identity = bool(
        payload
        and (
            payload_mode in {"maya", "blender"}
            or payload_schema == "hmb-prompt-library-picker-binding"
            or any(key in payload for key in _PICKER_IDENTITY_KEYS)
        )
    )
    if payload and (payload_has_foreign_identity or not payload_has_picker_identity):
        _append_source_intent(
            normalized,
            PICKER_INPUT_PARAMETER_NAME,
            (
                "foreign mode or schema retained as ordinary user intent"
                if payload_has_foreign_identity
                else "readable connected object retained as ordinary user intent"
            ),
            {
                key: value
                for key, value in payload.items()
                if key != _UNSTRUCTURED_INPUT_KEY
            },
        )
        if isinstance(previous_picker, dict):
            previous_picker["enabled"] = bool(
                connected or previous_picker.get("enabled")
            )
        return _normalize_state(normalized)
    if payload_has_picker_identity:
        _append_unconsumed_connected_fields(
            normalized,
            PICKER_INPUT_PARAMETER_NAME,
            payload,
            _PICKER_PAYLOAD_KEYS,
        )
    raw_payload_videos_source = (
        payload.get("videos")
        if isinstance(payload, dict) and isinstance(payload.get("videos"), list)
        else []
    )
    raw_payload_videos, uid_order_managed = _canonical_uid_picker_video_rows(
        raw_payload_videos_source
    )
    _append_unconsumed_connected_rows(
        normalized,
        PICKER_INPUT_PARAMETER_NAME,
        raw_payload_videos,
        _PICKER_VIDEO_ROW_KEYS,
        "video row",
        len(raw_payload_videos),
    )
    for video_index, raw_video in enumerate(raw_payload_videos, start=1):
        if not isinstance(raw_video, dict):
            continue
        _append_unconsumed_connected_rows(
            normalized,
            PICKER_INPUT_PARAMETER_NAME,
            raw_video.get("markers"),
            _PICKER_MARKER_CONSUMED_KEYS,
            f"video row {video_index} marker",
            MAX_COLOR_PICKS,
        )
        nested_frame_metadata = raw_video.get("frame_metadata")
        if isinstance(nested_frame_metadata, dict):
            _append_unconsumed_connected_rows(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                [nested_frame_metadata],
                _PICKER_FRAME_METADATA_KEYS,
                f"video row {video_index} frame metadata",
                1,
            )
    payload_videos: List[Dict[str, Any]] = []
    accepted_payload_slots: set[int] = set()
    accepted_payload_uids: set[str] = set()
    rejected_video_contract_errors: List[str] = []
    has_readable_unstructured_video_rows = False
    for video_index, item in enumerate(raw_payload_videos, start=1):
        if not isinstance(item, dict):
            has_readable_unstructured_video_rows = True
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                f"readable non-object video row {video_index}",
                item,
            )
            continue
        item_uid = _picker_video_uid(item)
        if (payload_mode == "blender" and not _picker_blender_media_role_valid(item)
                and not _picker_video_is_imported_reference(item)):
            has_readable_unstructured_video_rows = True
            error = (
                f"PICKER_OUT Blender video row {video_index} has no exact "
                "Blender media kind/role pair; the row remains ordinary intent."
            )
            rejected_video_contract_errors.append(error)
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                error,
                item,
            )
            continue
        if uid_order_managed and item.get("selected") is False:
            error = (
                f"PICKER_OUT UID-managed video row {video_index} is not selected; "
                "the row remains ordinary intent."
            )
            rejected_video_contract_errors.append(error)
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                error,
                item,
            )
            continue
        if uid_order_managed and not item_uid:
            has_readable_unstructured_video_rows = True
            error = (
                f"PICKER_OUT UID-managed video row {video_index} has no video_uid; "
                "the row remains ordinary intent."
            )
            rejected_video_contract_errors.append(error)
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                error,
                item,
            )
            continue
        if item_uid and item_uid in accepted_payload_uids:
            error = (
                f"PICKER_OUT contains an additional row for video_uid {item_uid}; "
                "the first valid row remains structured and this row remains ordinary intent."
            )
            rejected_video_contract_errors.append(error)
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                error,
                item,
            )
            continue
        if _picker_video_has_media(item):
            try:
                raw_slot = int(item.get("video_slot") or 1)
            except Exception:
                has_readable_unstructured_video_rows = True
                error = (
                    f"PICKER_OUT video row {video_index} has an invalid video_slot; "
                    "the row remains ordinary intent."
                )
                rejected_video_contract_errors.append(error)
                _append_source_intent(
                    normalized,
                    PICKER_INPUT_PARAMETER_NAME,
                    error,
                    item,
                )
                continue
            if raw_slot < 1 or raw_slot > MAX_VIDEOS:
                has_readable_unstructured_video_rows = True
                error = (
                    f"PICKER_OUT video_slot {raw_slot} is outside @video1 through "
                    f"@video{MAX_VIDEOS}; the row remains ordinary intent."
                )
                rejected_video_contract_errors.append(error)
                _append_source_intent(
                    normalized,
                    PICKER_INPUT_PARAMETER_NAME,
                    error,
                    item,
                )
                continue
            if raw_slot in accepted_payload_slots:
                error = (
                    f"PICKER_OUT contains an additional row for @video{raw_slot}; "
                    "the first valid row remains structured and this row remains ordinary intent."
                )
                rejected_video_contract_errors.append(error)
                _append_source_intent(
                    normalized,
                    PICKER_INPUT_PARAMETER_NAME,
                    error,
                    item,
                )
                continue
            accepted_payload_slots.add(raw_slot)
            if item_uid:
                accepted_payload_uids.add(item_uid)
            payload_videos.append(item)
        elif any(_clean_string(value) for value in item.values()):
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                f"video row {video_index} without concrete media retained as ordinary intent",
                item,
            )
    if uid_order_managed:
        # Contract-invalid or unreadable rows may have been rejected above.
        # Re-derive a contiguous transient namespace from the accepted media so
        # no gap can make Prompt and the generator list disagree.
        canonical_payload_videos, _ = _canonical_uid_picker_video_rows(
            payload_videos
        )
        payload_videos = [
            item for item in canonical_payload_videos if isinstance(item, dict)
        ]
        accepted_payload_slots = {
            int(item.get("video_slot") or 1) for item in payload_videos
        }
    legacy_video_path = (
        _clean_string(payload.get("video_path") or payload.get("video"))
        if isinstance(payload, dict)
        else ""
    )
    payload_declares_not_ready = bool(
        isinstance(payload, dict)
        and "media_ready" in payload
        and payload.get("media_ready") is not True
    )
    picker_has_media = bool(
        payload
        and not payload_declares_not_ready
        and (payload_videos or legacy_video_path)
    )
    try:
        declared_selected_video_count = int(
            payload.get("selected_video_count")
            if isinstance(payload, dict)
            and payload.get("selected_video_count") not in (None, "")
            else len(payload_videos)
        )
    except Exception:
        declared_selected_video_count = len(payload_videos)
    uid_selection_contract = bool(
        uid_order_managed
        or (
            isinstance(payload, dict)
            and any(
                key in payload
                for key in (
                    "selection_id",
                    "selected_video_count",
                    "max_selected_videos",
                )
            )
        )
    )
    # A complete Picker selection can lose all its structured rows when their
    # provenance is rejected. Deactivate the previous selection in that case
    # so its Mask/Depth authority cannot be published for different media.
    packed_selection_rejected = (
        uid_order_managed and bool(rejected_video_contract_errors)
        and payload_schema == "hmb-prompt-library-picker-binding"
        and payload.get("media_ready") is True and bool(payload.get("selection_id"))
    )
    authoritative_empty_uid_selection = bool(
        uid_selection_contract
        and (declared_selected_video_count <= 0 or packed_selection_rejected)
        and not payload_videos
        and not legacy_video_path
    )
    if authoritative_empty_uid_selection:
        (
            _,
            dormant_video_rows,
            dormant_manual_rows,
            manual_video_context,
        ) = (
            _prepare_uid_managed_video_rows(normalized, [])
        )
        normalized["videos"] = [_default_video_item(1)]
        normalized["picker"] = {
            "enabled": bool(connected),
            "awaiting_data": False,
            "run_id": _picker_payload_id(payload),
            "selection_id": _clean_string(payload.get("selection_id")),
            "selected_video_count": 0,
            "ordered_video_uids": [],
            "order_managed": True,
            "dormant_video_rows": dormant_video_rows,
            "dormant_manual_rows": dormant_manual_rows,
            MANUAL_VIDEO_CONTEXT_KEY: manual_video_context,
            "slot_suppressions": {},
            "scene": _clean_string(payload.get("scene") or payload.get("scene_path")),
            "video_path": "",
            "camera": _clean_string(payload.get("camera")),
            "markers": [],
            "frame_metadata": [],
            "contract_errors": list(dict.fromkeys(rejected_video_contract_errors)),
            "matched_images": 0,
        }
        if _known_hmb_connected_payload(PICKER_INPUT_PARAMETER_NAME, payload):
            _prune_source_parse_diagnostic(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
            )
        return _normalize_state(normalized)
    if not picker_has_media:
        if has_readable_unstructured_video_rows:
            if isinstance(previous_picker, dict):
                previous_picker["enabled"] = bool(
                    connected or previous_picker.get("enabled")
                )
            return _normalize_state(normalized)
        previous_enabled = bool(previous_picker.get("enabled"))
        previous_order_managed = bool(previous_picker.get("order_managed"))
        dormant_video_rows = _normalize_dormant_video_rows(
            previous_picker.get("dormant_video_rows"),
            managed=True,
        )
        dormant_manual_rows = _normalize_dormant_video_rows(
            previous_picker.get("dormant_manual_rows"),
            managed=False,
        )
        manual_video_context = _normalize_manual_video_context(
            previous_picker.get(MANUAL_VIDEO_CONTEXT_KEY)
        )
        has_manual_restore_snapshot = bool(manual_video_context)
        if (
            not connected
            and previous_enabled
            and (previous_order_managed or has_manual_restore_snapshot)
        ):
            selected_picker_rows = [
                item
                for item in normalized.get("videos", [])
                if isinstance(item, dict)
                and bool(item.get("picker_managed") or _picker_video_uid(item))
            ]
            for item in selected_picker_rows:
                _upsert_dormant_video_row(dormant_video_rows, item)
            if manual_video_context:
                # New states carry a complete pre-connection snapshot,
                # including rows that were positionally adopted by Picker.
                restored_rows = dormant_manual_rows
            else:
                # Backward-compatible recovery for workflows saved before the
                # complete snapshot existed: adopted rows were not in the old
                # manual cache, so release them ahead of the cached tail.
                restored_rows = [
                    _release_picker_video_row_provenance(item, slot)
                    for slot, item in enumerate(selected_picker_rows, start=1)
                ]
                restored_rows.extend(dormant_manual_rows)
            normalized["videos"] = (
                _renumber_video_rows(restored_rows)
                or [_default_video_item(1)]
            )
            _restore_manual_video_context(normalized, manual_video_context)
            manual_video_context = {}

        # Release only fields previously auto-authored by Picker companion
        # provenance. A connected semantic payload containing only empty UI
        # placeholders remains awaiting data; only a true edge disconnect takes
        # the restoration branch above.
        for video_item in normalized.get("videos", []):
            if isinstance(video_item, dict):
                _invalidate_picker_generated_depth(video_item)
                _invalidate_picker_generated_motion_guide(video_item)
                video_item["picker_companion_kind"] = ""
                video_item["picker_companion_source_slot"] = -1
                video_item["picker_companion_source_uid"] = ""
                video_item["picker_companion_validated"] = False
        normalized["picker"] = {
            "enabled": bool(connected),
            "awaiting_data": bool(connected),
            "run_id": "",
            "selection_id": "",
            "selected_video_count": 0,
            "ordered_video_uids": [],
            "order_managed": bool(connected and previous_order_managed),
            "dormant_video_rows": dormant_video_rows,
            "dormant_manual_rows": dormant_manual_rows,
            MANUAL_VIDEO_CONTEXT_KEY: manual_video_context,
            "slot_suppressions": (
                _normalize_picker_slot_suppressions(
                    previous_picker.get("slot_suppressions")
                )
                if connected
                else {}
            ),
            "scene": "",
            "video_path": "",
            "camera": "",
            "markers": [],
            "frame_metadata": [],
            "matched_images": 0,
        }
        return _normalize_state(normalized)

    if not payload_videos and legacy_video_path:
        payload_videos = [{
            "video_slot": payload.get("video_slot") or 1,
            "video_path": legacy_video_path,
            "camera": payload.get("camera") or "",
        }]

    payload_id = _picker_payload_id(payload)
    slot_suppressions = {} if uid_order_managed else {
        slot: suppressed_payload_id
        for slot, suppressed_payload_id in _normalize_picker_slot_suppressions(
            previous_picker.get("slot_suppressions")
        ).items()
        if suppressed_payload_id == payload_id
    }
    suppressed_payload_slots = {int(slot) for slot in slot_suppressions}

    dormant_video_rows = previous_picker.get("dormant_video_rows", [])
    dormant_manual_rows = previous_picker.get("dormant_manual_rows", [])
    manual_video_context = previous_picker.get(MANUAL_VIDEO_CONTEXT_KEY, {})
    if (
        not uid_order_managed
        and not _normalize_manual_video_context(manual_video_context)
    ):
        # Legacy Picker payloads have no stable video UID/order contract, but
        # disconnect must still be lossless. Snapshot their pre-connection
        # manual rows and every remap-affected Prompt field before applying the
        # first connected payload.
        dormant_manual_rows = _normalize_dormant_video_rows(
            normalized.get("videos"),
            managed=False,
        )[:MAX_VIDEOS]
        legacy_entry_snapshot = _manual_video_context_snapshot(normalized)
        manual_video_context = {
            "version": 1,
            "before": copy.deepcopy(legacy_entry_snapshot),
            "after": copy.deepcopy(legacy_entry_snapshot),
        }
    if uid_order_managed:
        (
            selected_rows,
            dormant_video_rows,
            dormant_manual_rows,
            manual_video_context,
        ) = (
            _prepare_uid_managed_video_rows(normalized, payload_videos)
        )
        normalized["videos"] = selected_rows or [_default_video_item(1)]
    picker_automatic_context_before = (
        _manual_video_context_snapshot(normalized)
        if _normalize_manual_video_context(manual_video_context)
        else None
    )

    payload_videos_by_slot: Dict[int, Dict[str, Any]] = {}
    for raw_video in payload_videos:
        if not isinstance(raw_video, dict):
            continue
        try:
            candidate_slot = int(raw_video.get("video_slot") or 1)
        except Exception:
            candidate_slot = 1
        if candidate_slot in range(1, MAX_VIDEOS + 1):
            payload_videos_by_slot[candidate_slot] = raw_video
    payload_slot_by_uid = {
        _picker_video_uid(raw_video): slot
        for slot, raw_video in payload_videos_by_slot.items()
        if _picker_video_uid(raw_video)
    }
    claimed_depth_slots: set[int] = set()
    generated_depth_slots: set[int] = set()
    generated_depth_run_ids: Dict[int, str] = {}
    claimed_motion_guide_slots: set[int] = set()
    generated_motion_guide_slots: set[int] = set()
    generated_motion_guide_run_ids: Dict[int, str] = {}
    picker_contract_errors: List[str] = list(rejected_video_contract_errors)
    raw_slot_counts: Dict[int, int] = {}
    for raw_video in payload_videos:
        if not isinstance(raw_video, dict):
            continue
        try:
            raw_slot = int(raw_video.get("video_slot") or 1)
        except Exception:
            raw_slot = 1
        if raw_slot < 1 or raw_slot > MAX_VIDEOS:
            picker_contract_errors.append(
                f"PICKER_OUT video_slot {raw_slot} is outside @video1 through @video{MAX_VIDEOS}."
            )
        candidate_slot = max(1, min(MAX_VIDEOS, raw_slot))
        raw_slot_counts[candidate_slot] = raw_slot_counts.get(candidate_slot, 0) + 1
        if _picker_video_claims_generated_depth(
            raw_video,
            candidate_slot,
        ):
            claimed_depth_slots.add(candidate_slot)
        expected_run_id = _picker_companion_expected_run_id(
            raw_video,
            candidate_slot,
            payload_videos_by_slot,
        )
        if (
            expected_run_id is not None
            and _picker_video_is_generated_depth(
                raw_video,
                candidate_slot,
                expected_run_id,
                picker_mode=payload_mode,
            )
        ):
            generated_depth_slots.add(candidate_slot)
            generated_depth_run_ids[candidate_slot] = _clean_string(
                raw_video.get("bundle_run_id")
                or raw_video.get("pair_run_id")
            )
        if _picker_video_claims_generated_motion_guide(
            raw_video,
            candidate_slot,
        ):
            claimed_motion_guide_slots.add(candidate_slot)
        if (
            expected_run_id is not None
            and _picker_video_is_generated_motion_guide(
                raw_video,
                candidate_slot,
                expected_run_id,
                picker_mode=payload_mode,
            )
        ):
            generated_motion_guide_slots.add(candidate_slot)
            generated_motion_guide_run_ids[candidate_slot] = _clean_string(
                raw_video.get("bundle_run_id")
            )
    for duplicate_slot, count in sorted(raw_slot_counts.items()):
        if count > 1:
            picker_contract_errors.append(
                f"PICKER_OUT contains {count} rows for @video{duplicate_slot}; each slot must be unique."
            )
    for invalid_slot in sorted(claimed_depth_slots - generated_depth_slots):
        picker_contract_errors.append(
            f"@video{invalid_slot} has incomplete or mismatched generated Depth provenance."
        )
    for invalid_slot in sorted(
        claimed_motion_guide_slots - generated_motion_guide_slots
    ):
        picker_contract_errors.append(
            f"@video{invalid_slot} has incomplete or mismatched generated Motion Guide provenance."
        )
    claimed_companion_slots = (
        claimed_depth_slots | claimed_motion_guide_slots
    )
    generated_companion_slots = (
        generated_depth_slots | generated_motion_guide_slots
    )

    raw_markers = payload.get("markers") if isinstance(payload.get("markers"), list) else []
    _append_unconsumed_connected_rows(
        normalized,
        PICKER_INPUT_PARAMETER_NAME,
        raw_markers,
        _PICKER_MARKER_CONSUMED_KEYS,
        "marker row",
        len(raw_markers),
    )
    markers: List[Dict[str, Any]] = []
    for order_index, raw in enumerate(raw_markers, start=1):
        if not isinstance(raw, dict):
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                f"readable non-object marker row {order_index}",
                raw,
            )
            continue
        color = _clean_string(raw.get("color"))
        if not color:
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                f"marker row {order_index} without a structured color retained as ordinary intent",
                raw,
            )
            continue
        try:
            marker_uid = _clean_string(raw.get("video_uid") or raw.get("source_uid"))
            if marker_uid and payload_slot_by_uid and marker_uid not in payload_slot_by_uid:
                # A detached Mask can share a slot number with the current
                # video. Its assignment cannot author a binding on that video.
                continue
            video_slot = int(
                payload_slot_by_uid.get(marker_uid)
                or raw.get("video_slot")
                or payload.get("video_slot")
                or 1
            )
        except Exception:
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                f"marker row {order_index} has an invalid video_slot and remains ordinary intent",
                raw,
            )
            continue
        if video_slot < 1 or video_slot > MAX_VIDEOS:
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                (
                    f"marker row {order_index} targets @video{video_slot}, outside "
                    f"@video1 through @video{MAX_VIDEOS}, and remains ordinary intent"
                ),
                raw,
            )
            continue
        if video_slot in generated_companion_slots:
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                f"marker row {order_index} associated with a companion slot",
                raw,
            )
            continue
        try:
            picker_order = int(raw.get("picker_order") or order_index)
        except Exception:
            picker_order = order_index
        markers.append({
            "color": color,
            "asset_id": _clean_string(raw.get("asset_id")),
            "subject_root": _clean_string(raw.get("subject_root")),
            "video_slot": video_slot,
            "video_uid": _clean_string(
                raw.get("video_uid")
                or raw.get("source_uid")
                or _picker_video_uid(payload_videos_by_slot.get(video_slot))
            ),
            "picker_order": picker_order,
        })
    markers.sort(key=lambda item: (int(item.get("video_slot") or 1), int(item.get("picker_order") or 0)))

    video_path = _clean_string(payload.get("video_path") or payload.get("video"))
    previous_video_path = _clean_string(previous_picker.get("video_path"))
    videos = normalized.get("videos") if isinstance(normalized.get("videos"), list) else []
    if not videos:
        videos = [_default_video_item(1)]
        normalized["videos"] = videos

    top_level_frame_metadata = (
        payload.get("frame_metadata")
        if isinstance(payload.get("frame_metadata"), list)
        else []
    )
    _append_unconsumed_connected_rows(
        normalized,
        PICKER_INPUT_PARAMETER_NAME,
        top_level_frame_metadata,
        _PICKER_FRAME_METADATA_KEYS,
        "frame metadata row",
        len(top_level_frame_metadata),
    )
    raw_frame_metadata = list(top_level_frame_metadata)
    if not raw_frame_metadata:
        raw_frame_metadata = []
        for raw_video in payload_videos:
            if not isinstance(raw_video, dict):
                continue
            nested = raw_video.get("frame_metadata")
            if isinstance(nested, dict):
                raw_frame_metadata.append(nested)
            elif any(
                key in raw_video
                for key in ("fps", "start_frame", "end_frame", "frame_count")
            ):
                raw_frame_metadata.append({
                    "video_slot": raw_video.get("video_slot"),
                    "video_uid": raw_video.get("video_uid") or raw_video.get("source_uid"),
                    "source_uid": raw_video.get("video_uid") or raw_video.get("source_uid"),
                    "selection_order": raw_video.get("selection_order"),
                    "order_key": raw_video.get("order_key"),
                    "fps": raw_video.get("fps"),
                    "start_frame": raw_video.get("start_frame"),
                    "end_frame": raw_video.get("end_frame"),
                    "frame_count": raw_video.get("frame_count"),
                    "duration_seconds": raw_video.get("duration_seconds"),
                    "timebase": raw_video.get("timebase"),
                    "width": raw_video.get("width"),
                    "height": raw_video.get("height"),
                    "resolution": raw_video.get("resolution"),
                    "available_color_picks": raw_video.get("available_color_picks"),
                    "conflict": raw_video.get("conflict"),
                    "valid": raw_video.get("valid"),
                    "warnings": raw_video.get("warnings"),
                })
    structured_frame_metadata: List[Dict[str, Any]] = []
    seen_frame_metadata_slots: set[int] = set()
    for metadata_index, raw_metadata in enumerate(raw_frame_metadata, start=1):
        if not isinstance(raw_metadata, dict):
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                f"readable non-object frame metadata row {metadata_index}",
                raw_metadata,
            )
            continue
        try:
            metadata_uid = _clean_string(
                raw_metadata.get("video_uid") or raw_metadata.get("source_uid")
            )
            raw_metadata_slot = (
                payload_slot_by_uid.get(metadata_uid)
                or raw_metadata.get("video_slot")
                or raw_metadata.get("video")
                or 1
            )
            metadata_slot_token = _clean_string(raw_metadata_slot)
            metadata_slot_match = re.fullmatch(
                r"@video([0-9]+)",
                metadata_slot_token,
                re.IGNORECASE,
            )
            metadata_slot = int(
                metadata_slot_match.group(1)
                if metadata_slot_match is not None
                else raw_metadata_slot
            )
        except Exception:
            error = (
                f"frame metadata row {metadata_index} has an invalid video_slot and "
                "remains ordinary intent"
            )
            picker_contract_errors.append(error)
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                error,
                raw_metadata,
            )
            continue
        if metadata_slot < 1 or metadata_slot > MAX_VIDEOS:
            error = (
                f"frame metadata row {metadata_index} targets @video{metadata_slot}, outside "
                f"@video1 through @video{MAX_VIDEOS}, and remains ordinary intent"
            )
            picker_contract_errors.append(error)
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                error,
                raw_metadata,
            )
            continue
        if metadata_slot in seen_frame_metadata_slots:
            error = (
                f"frame metadata row {metadata_index} duplicates @video{metadata_slot}; "
                "the first valid row remains structured and this row remains ordinary intent"
            )
            picker_contract_errors.append(error)
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                error,
                raw_metadata,
            )
            continue
        seen_frame_metadata_slots.add(metadata_slot)
        structured_metadata = dict(raw_metadata)
        structured_metadata["video_slot"] = metadata_slot
        # Retain pairing provenance from this exact selected Picker row, never
        # borrow IDs from a top-level active run or an unrelated metadata row.
        selected_row = payload_videos_by_slot.get(metadata_slot, {})
        selected_uid = _picker_video_uid(selected_row)
        provenance_matches = bool(selected_uid and metadata_uid == selected_uid)
        for pairing_field in ("bundle_run_id", "pair_run_id"):
            structured_metadata[pairing_field] = (
                _clean_string(selected_row.get(pairing_field)) if provenance_matches else ""
            )
        if metadata_uid:
            structured_metadata["video_uid"] = metadata_uid
            structured_metadata["source_uid"] = metadata_uid
            structured_metadata["selection_order"] = metadata_slot
            structured_metadata["order_key"] = (
                _clean_string(raw_metadata.get("order_key")) or metadata_uid
            )
        structured_frame_metadata.append(structured_metadata)
    frame_metadata = _normalize_frame_metadata(structured_frame_metadata)
    try:
        picker_slot_count = max(1, min(MAX_VIDEOS, int(payload.get("active_slot_count") or len(payload_videos) or 1)))
    except Exception:
        picker_slot_count = max(1, min(MAX_VIDEOS, len(payload_videos) or 1))
    payload_slots = {
        max(1, min(MAX_VIDEOS, int(item.get("video_slot") or 1)))
        for item in payload_videos if isinstance(item, dict)
    }
    effective_payload_slots = payload_slots - suppressed_payload_slots
    highest_payload_slot = max(effective_payload_slots, default=1)
    effective_picker_slot_count = (
        picker_slot_count
        if not suppressed_payload_slots
        else highest_payload_slot
    )
    merged_slot_count = max(
        1,
        min(
            MAX_VIDEOS,
            max(len(videos), effective_picker_slot_count, highest_payload_slot),
        ),
    )
    # PICKER_OUT contributes rows but does not own Prompt's slot lifecycle.
    # Existing manual/user-edited rows survive a shorter Picker payload. Only
    # unchanged fields that Prompt can identify as Picker-authored are released.
    videos = videos[:MAX_VIDEOS]
    while len(videos) < merged_slot_count:
        videos.append(_default_video_item(len(videos) + 1))
    for slot in range(1, merged_slot_count + 1):
        if slot not in payload_slots:
            video_item = videos[slot - 1]
            depth_auto_released = _release_picker_generated_depth(video_item)
            motion_auto_released = (
                _release_picker_generated_motion_guide(video_item)
            )
            if not depth_auto_released and not motion_auto_released:
                auto_label = _clean_string(video_item.get("picker_auto_label"))
                current_label = _clean_string(video_item.get("label"))
                if auto_label and current_label == auto_label:
                    video_item["label"] = ""
                    video_item["picker_auto_label"] = ""
                    video_item["present"] = False
                    auto_main_type = _clean_string(
                        video_item.get("picker_auto_video_main_type")
                    )
                    auto_sub_type = _clean_string(
                        video_item.get("picker_auto_video_sub_type")
                    )
                    if (
                        auto_main_type
                        and auto_sub_type
                        and _clean_string(video_item.get("video_main_type"))
                        == auto_main_type
                        and _clean_string(video_item.get("video_sub_type"))
                        == auto_sub_type
                    ):
                        video_item["video_main_type"] = "Select Video Main Type"
                        video_item["video_sub_type"] = ""
                        video_item["source_type"] = (
                            "Role Required / Select Video Type"
                        )
                        video_item["control_role"] = ""
                    video_item["picker_auto_video_main_type"] = ""
                    video_item["picker_auto_video_sub_type"] = ""
                    if (
                        video_item.get("source_type")
                        in {"Maya Preview / Playblast", "Blender Preview / Render"}
                        and not _clean_string(video_item.get("control_role"))
                        and not _clean_string(video_item.get("keep_out"))
                    ):
                        video_item["source_type"] = "Role Required / Select Video Type"
            video_item["picker_companion_kind"] = ""
            video_item["picker_companion_source_slot"] = -1
            video_item["picker_companion_source_uid"] = ""
            video_item["picker_companion_validated"] = False
            video_item["reference_capabilities"] = {}
            video_item["frame_domain"] = {}
            video_item["timing_cues"] = []
            video_item["manual"] = True
    for slot in payload_slots:
        if (
            slot <= len(videos)
            and slot not in suppressed_payload_slots
            and slot not in generated_companion_slots
        ):
            _invalidate_picker_generated_depth(videos[slot - 1])
            _invalidate_picker_generated_motion_guide(videos[slot - 1])
    for raw_video in payload_videos:
        if not isinstance(raw_video, dict):
            continue
        try:
            slot = max(1, min(MAX_VIDEOS, int(raw_video.get("video_slot") or 1)))
        except Exception:
            slot = 1
        if slot in suppressed_payload_slots:
            continue
        while len(videos) < slot:
            videos.append(_default_video_item(len(videos) + 1))
        video_item = videos[slot - 1]
        if _clean_string(video_item.get("source_type")) == "Ignore / Unused":
            continue
        video_item["reference_capabilities"] = (
            _normalize_video_reference_capabilities(
                raw_video.get("reference_capabilities")
            )
        )
        video_item["frame_domain"] = _normalize_video_frame_domain(
            raw_video.get("frame_domain")
        )
        video_item["timing_cues"] = _normalize_video_timing_cues(
            raw_video.get("timing_cues")
        )
        row_uid = _picker_video_uid(raw_video)
        if row_uid:
            video_item["video_uid"] = row_uid
            video_item["source_uid"] = row_uid
            video_item["selection_order"] = slot
            video_item["order_key"] = (
                _clean_string(raw_video.get("order_key")) or row_uid
            )
            video_item["picker_managed"] = True
        slot_path = _clean_string(raw_video.get("video_path") or raw_video.get("video"))
        current_label = _clean_string(video_item.get("label"))
        previous_auto_label = _clean_string(video_item.get("picker_auto_label"))
        generated_depth = slot in generated_depth_slots
        generated_motion_guide = slot in generated_motion_guide_slots
        raw_generation_role = _clean_string(
            raw_video.get("generation_role")
        ).casefold()
        raw_media_kind = _clean_string(raw_video.get("media_kind")).casefold()
        raw_video_role = _clean_string(raw_video.get("video_role")).casefold()
        imported_reference = _picker_video_is_imported_reference(raw_video)
        picker_main_type = (
            "Blender Preview / Render"
            if payload_mode == "blender"
            else "Maya Preview / Playblast"
        )
        generated_mask = bool(
            raw_generation_role == "mask"
            or raw_media_kind in {
                "maya_color_assignment_mask",
                "blender_color_assignment_mask",
            }
            or raw_video_role in {
                "maya_color_assignment_mask",
                "blender_color_assignment_mask",
            }
        )
        if generated_mask:
            video_item["picker_speaker_mask"] = True
        else:
            video_item.pop("picker_speaker_mask", None)
        declared_depth = slot in claimed_depth_slots
        declared_motion_guide = slot in claimed_motion_guide_slots
        if declared_depth or declared_motion_guide:
            companion_source_slot = _picker_companion_source_slot(raw_video)
            companion_source_uid = _clean_string(
                raw_video.get("source_video_uid")
                or raw_video.get("companion_of_video_uid")
                or raw_video.get("companion_video_uid")
            )
            video_item["picker_companion_kind"] = (
                "depth" if declared_depth else "motion_guide"
            )
            video_item["picker_companion_source_slot"] = companion_source_slot
            video_item["picker_companion_source_uid"] = companion_source_uid
            video_item["picker_companion_validated"] = bool(
                generated_depth or generated_motion_guide
            )
        else:
            video_item["picker_companion_kind"] = ""
            video_item["picker_companion_source_slot"] = -1
            video_item["picker_companion_source_uid"] = ""
            video_item["picker_companion_validated"] = False
        if generated_depth:
            assigned_depth_values: Dict[str, Any] = {
                "video_main_type": picker_main_type,
                "video_sub_type": "Depth",
                "source_type": "Depth / Spatial Reference",
                "custom_source_type": "",
                "control_role": "Spatial Alignment Verification Only",
                "custom_control_role": "",
            }
            if slot_path:
                depth_label = _video_file_stem(slot_path)
                assigned_depth_values.update({
                    "label": depth_label,
                    "present": True,
                    "picker_auto_label": depth_label,
                })
            _assign_picker_generated_depth(
                video_item,
                generated_depth_run_ids.get(slot, ""),
                assigned_depth_values,
            )
        elif generated_motion_guide:
            assigned_motion_values: Dict[str, Any] = {
                "video_main_type": picker_main_type,
                "video_sub_type": "Motion Guide",
                "source_type": "Motion Guide / Retargeting Reference",
                "custom_source_type": "",
                "control_role": "Derived Motion Decoding Only",
                "custom_control_role": "",
            }
            if slot_path:
                motion_label = _video_file_stem(slot_path)
                assigned_motion_values.update({
                    "label": motion_label,
                    "present": True,
                    "picker_auto_label": motion_label,
                })
            _assign_picker_generated_motion_guide(
                video_item,
                generated_motion_guide_run_ids.get(slot, ""),
                assigned_motion_values,
            )
            video_item["picker_motion_guide_summary"] = (
                _picker_motion_guide_summary(raw_video)
            )
        elif declared_depth or declared_motion_guide:
            # A claimed but unverified companion may contribute its label and
            # diagnostic provenance, but it cannot resurrect a released legacy
            # Main/Sub selection or author an Agent wire role.
            if slot_path and (
                not current_label
                or current_label == previous_auto_label
                or current_label == previous_video_path
                or current_label == _video_file_stem(previous_video_path)
                or current_label
                == _clean_string(previous_picker.get(f"video{slot}_path"))
            ):
                video_item["label"] = _video_file_stem(slot_path)
                video_item["picker_auto_label"] = video_item["label"]
                video_item["present"] = True
        elif slot_path:
            if (
                not current_label
                or current_label == previous_auto_label
                or current_label == previous_video_path
                or current_label == _video_file_stem(previous_video_path)
                or current_label
                == _clean_string(previous_picker.get(f"video{slot}_path"))
            ):
                video_item["label"] = _video_file_stem(slot_path)
                video_item["picker_auto_label"] = video_item["label"]
                video_item["present"] = True
            previous_auto_main = _clean_string(
                video_item.get("picker_auto_video_main_type")
            )
            previous_auto_sub = _clean_string(
                video_item.get("picker_auto_video_sub_type")
            )
            current_main = _clean_string(video_item.get("video_main_type"))
            current_sub = _clean_string(video_item.get("video_sub_type"))
            taxonomy_is_picker_owned = bool(
                current_main in {"", "Select Video Main Type"}
                or (
                    previous_auto_main
                    and previous_auto_sub
                    and current_main == previous_auto_main
                    and current_sub == previous_auto_sub
                )
            )
            if taxonomy_is_picker_owned:
                # Picker transport does not make a user-imported reference an
                # approved DCC playblast. Correct only Picker-owned defaults;
                # authored roles and actual generated companions stay intact.
                auto_main_type = "Custom / Context" if imported_reference and not generated_mask else picker_main_type
                auto_sub_type = "Mask" if generated_mask else "Context" if imported_reference else "Original Preview"
                video_item["video_main_type"] = auto_main_type
                video_item["video_sub_type"] = auto_sub_type
                video_item["picker_auto_video_main_type"] = (
                    auto_main_type
                )
                video_item["picker_auto_video_sub_type"] = auto_sub_type
                _normalize_video_taxonomy(video_item)
        if (
            not generated_depth
            and not generated_motion_guide
            and (
                payload_mode != "blender"
                or not (declared_depth or declared_motion_guide)
            )
            and video_item.get("source_type")
            in ("", "Role Required / Select Video Type")
        ):
            video_item["source_type"] = picker_main_type
        video_item["manual"] = True
    normalized["videos"] = videos

    images = normalized.get("images") if isinstance(normalized.get("images"), list) else []
    _clear_image_bindings_for_generated_depth(
        images,
        generated_companion_slots,
        len(videos),
    )
    picker_source = _clean_string(payload.get("scene_path") or payload.get("video_path") or payload.get("video") or payload.get("mode") or "picker")

    # Clear only unchanged values that were previously assigned by Picker. A
    # user-edited Color Pick is never removed or overwritten.
    auto_replacement_indices: Dict[int, int] = {}
    prior_addresses: Dict[int, tuple[int, str]] = {}
    for item in images:
        _normalize_image_binding_fields(item, max(1, len(videos)))
        auto_color = _clean_string(item.get("picker_auto_color"))
        try:
            auto_video = int(item.get("picker_auto_video") or 0)
        except Exception:
            auto_video = 0
        picks = list(item.get("color_picks", [""]))
        slots = list(item.get("binding_video_slots", [1]))
        auto_index = next(
            (
                index
                for index, color in enumerate(picks)
                if _clean_string(color) == auto_color
                and index < len(slots)
                and slots[index] == auto_video
            ),
            -1,
        )
        if auto_color and auto_index >= 0:
            _release_picker_auto_frame_binding(item, auto_video, auto_color)
            picks[auto_index] = ""
            item["color_picks"] = picks
            item["marker_video"] = slots[0] if slots else 1
            item["picker_auto_color"] = ""
            item["picker_auto_video"] = 0
            item["picker_auto_source"] = ""
            auto_replacement_indices[id(item)] = auto_index
            prior_addresses[id(item)] = (auto_video, auto_color)

    matched_images = 0
    assigned_image_ids: set[int] = set()
    assigned_marker_addresses: set[tuple[int, str, str, str]] = set()
    # Match repeated assets to the explicit instance if an owner names a root.
    roots_by_asset: dict[tuple[int, str], set[str]] = {}
    for row in markers:
        if row["subject_root"] and row["asset_id"]:
            roots_by_asset.setdefault((row["video_slot"], row["asset_id"]), set()).add(row["subject_root"])

    def apply_marker(item: Dict[str, Any], marker: Dict[str, Any]) -> bool:
        nonlocal matched_images
        video_count = max(1, len(videos))
        # The image was normalized before clearing the temporary auto slot.
        # Projecting that transient empty slot would invent a video-wide range.
        picks = list(item.get("color_picks", [""]))
        slots = list(item.get("binding_video_slots", [1]))
        replacement_index = auto_replacement_indices.get(id(item))
        # A cleared auto-pick still carries the old address until disconnect.
        if replacement_index is None and item.get("picker_auto_color"):
            return False
        current_colors = [value for value in picks if _clean_string(value)]
        if current_colors and replacement_index is None:
            return False
        slot = max(1, min(MAX_VIDEOS, int(marker.get("video_slot") or 1)))
        if replacement_index is None:
            replacement_index = next(
                (index for index, color in enumerate(picks) if not _clean_string(color)),
                -1,
            )
        if replacement_index < 0 and len(picks) < MAX_COLOR_PICKS:
            picks.append("")
            slots.append(slots[-1] if slots else slot)
            primary_scope = _clean_string(item.get("scope"))
            primary_custom_scope = (
                _clean_string((item.get("binding_custom_scopes") or [""])[0])
                if primary_scope == "Custom scope"
                else ""
            )
            item["binding_scopes"] = [primary_scope] * len(picks)
            item["binding_custom_scopes"] = [primary_custom_scope] * len(picks)
            replacement_index = len(picks) - 1
        if replacement_index < 0 or replacement_index >= len(picks):
            return False
        if any(
            index != replacement_index
            and index < len(slots)
            and slots[index] == slot
            and _clean_string(color) == marker["color"]
            for index, color in enumerate(picks)
        ):
            return False
        picks[replacement_index] = marker["color"]
        slots[replacement_index] = slot
        item["color_picks"] = picks
        item["binding_video_slots"] = slots
        item["marker_video"] = slots[0]
        item["picker_auto_color"] = marker["color"]
        item["picker_auto_video"] = slot
        item["picker_auto_source"] = picker_source
        _normalize_image_binding_fields(item, video_count)
        matched_images += 1
        return True

    # Exact Asset ID binding only. One Maya Asset ID must equal one active image Name.
    for marker_index, marker in enumerate(markers):
        if not marker.get("asset_id") and not marker.get("name"):
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                f"marker row {marker_index + 1} without an exact Asset ID",
                marker,
            )
            continue
        marker_address = (
            max(1, min(MAX_VIDEOS, int(marker.get("video_slot") or 1))),
            _clean_string(marker.get("color")),
        )
        # Keep the Picker marker catalog for inspection and future runs, but a
        # locally suppressed video slot cannot continue authoring an active
        # image/Color Pick binding. Other slots remain independent.
        if marker_address[0] in suppressed_payload_slots:
            continue
        # Mask swatches may be reused. Preserve the legacy address on other videos.
        slot = marker_address[0]
        is_mask = 0 < slot <= len(videos) and videos[slot - 1].get("video_sub_type") == "Mask"
        asset, root = marker["asset_id"], marker["subject_root"]
        marker_address += (asset, root) if is_mask else ("", "")
        if marker_address in assigned_marker_addresses:
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                f"additional marker at @video{marker_address[0]} / {marker_address[1]}",
                marker,
            )
            continue
        candidates = _picker_match_candidates(images, marker, assigned_image_ids)
        if len(candidates) != 1:
            _append_source_intent(
                normalized,
                PICKER_INPUT_PARAMETER_NAME,
                (
                    f"marker row {marker_index + 1} with "
                    f"{len(candidates)} exact image matches"
                ),
                marker,
            )
            continue
        image_index = candidates[0]
        item = images[image_index]
        if is_mask:
            owner = _clean_string(item.get("owner"))
            roots = roots_by_asset.get((slot, asset), set())
            if (len(roots) > 1 or owner in roots) and owner != root:
                continue
        if apply_marker(item, marker):
            assigned_image_ids.add(image_index)
            assigned_marker_addresses.add(marker_address)

    for item in images:
        if id(item) in prior_addresses:
            _move_picker_range(item, *prior_addresses[id(item)], auto_replacement_indices[id(item)])

    if picker_automatic_context_before is not None:
        manual_video_context = _advance_manual_video_context(
            manual_video_context,
            picker_automatic_context_before,
            _manual_video_context_snapshot(normalized),
        )

    normalized["picker"] = {
        "enabled": True,
        "awaiting_data": False,
        "run_id": payload_id,
        "selection_id": _clean_string(payload.get("selection_id")),
        "selected_video_count": len(payload_videos),
        "ordered_video_uids": [
            uid
            for uid in (_picker_video_uid(item) for item in payload_videos)
            if uid
        ],
        "order_managed": uid_order_managed,
        "dormant_video_rows": dormant_video_rows,
        "dormant_manual_rows": dormant_manual_rows,
        MANUAL_VIDEO_CONTEXT_KEY: manual_video_context,
        "slot_suppressions": slot_suppressions,
        "scene": _clean_string(payload.get("scene") or payload.get("scene_path")),
        "video_path": video_path,
        "camera": _clean_string(payload.get("camera")),
        "markers": markers,
        "frame_metadata": frame_metadata,
        "contract_errors": list(dict.fromkeys(picker_contract_errors)),
        "matched_images": matched_images,
    }
    if _known_hmb_connected_payload(PICKER_INPUT_PARAMETER_NAME, payload):
        _prune_source_parse_diagnostic(
            normalized,
            PICKER_INPUT_PARAMETER_NAME,
        )
    return _normalize_state(normalized)

def _prompt_output_kwargs() -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {
        "name": "PROMPT_OUT",
        "tooltip": "Prompt output for HMBAgentLibrary. When direct media conditioning is desired, external loaders may also connect those media files to the agent/generator.",
        "default_value": "",
        "type": "str",
        "output_type": "str",
        "input_types": [],
        "allow_input": False,
        "allow_output": True,
        "allow_property": False,
        "settable": False,
        "hide_property": True,
        "ui_options": {
            "display_name": "",
            "compact": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "expandable": False,
            "is_full_width": True,
            "hide_property": True,
            "hide_label": True,
            "hide": True,
            "hide_handles": True,
        },
    }
    mode = _mode_output()
    if mode is not None:
        kwargs["allowed_modes"] = mode
    return kwargs


def _repair_prompt_output_parameter(node: Any) -> None:
    parameter = _get_parameter_obj(node, "PROMPT_OUT")
    if parameter is None:
        return
    kwargs = _prompt_output_kwargs()
    modern_modes = kwargs.get("allowed_modes") is not None
    for key, value in kwargs.items():
        if key == "ui_options":
            continue
        if modern_modes and key in ("allow_input", "allow_output", "allow_property"):
            continue
        try:
            setattr(parameter, key, value)
        except Exception as exc:
            _diagnostic_exception(f"PROMPT_OUT attribute repair failed for {key}", exc)
    try:
        current_ui = getattr(parameter, "ui_options", None) or getattr(parameter, "_ui_options", None) or {}
        if not isinstance(current_ui, dict):
            current_ui = {}
        current_ui.update(kwargs["ui_options"])
        parameter.ui_options = current_ui
    except Exception as exc:
        _diagnostic_exception("PROMPT_OUT UI option repair failed", exc)


def _add_prompt_output(node: Any) -> None:
    if parameter_exists(node, "PROMPT_OUT"):
        _repair_prompt_output_parameter(node)
        return
    kwargs = _prompt_output_kwargs()
    try:
        _safe_add_parameter(node, **kwargs)
    finally:
        _repair_prompt_output_parameter(node)


def _shot_media_output_kwargs(name: str) -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {
        "name": name,
        "tooltip": (
            "Hidden ordered media output for the exact active Prompt shot. "
            "Its order is generation-paired with PROMPT_OUT."
        ),
        "default_value": [],
        "type": "list[str]",
        "output_type": "list[str]",
        "input_types": [],
        "allow_input": False,
        "allow_output": True,
        "allow_property": False,
        "settable": False,
        "hide_property": True,
        "ui_options": {
            "display_name": "",
            "compact": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "expandable": False,
            "is_full_width": True,
            "hide_property": True,
            "hide_label": True,
            "hide": True,
            "hide_handles": True,
        },
    }
    mode = _mode_output()
    if mode is not None:
        kwargs["allowed_modes"] = mode
    return kwargs


def _repair_shot_media_output(node: Any, name: str) -> None:
    parameter = _get_parameter_obj(node, name)
    if parameter is None:
        return
    kwargs = _shot_media_output_kwargs(name)
    for key, value in kwargs.items():
        if key == "ui_options":
            continue
        if kwargs.get("allowed_modes") is not None and key in {
            "allow_input",
            "allow_output",
            "allow_property",
        }:
            continue
        try:
            setattr(parameter, key, value)
        except Exception as exc:
            _diagnostic_exception(f"{name} attribute repair failed", exc)
    try:
        current_ui = dict(
            getattr(parameter, "ui_options", None)
            or getattr(parameter, "_ui_options", None)
            or {}
        )
        current_ui.update(kwargs["ui_options"])
        parameter.ui_options = current_ui
    except Exception as exc:
        _diagnostic_exception(f"{name} UI repair failed", exc)


def _add_shot_media_output(node: Any, name: str) -> None:
    if parameter_exists(node, name):
        _repair_shot_media_output(node, name)
        return
    try:
        _safe_add_parameter(node, **_shot_media_output_kwargs(name))
    finally:
        _repair_shot_media_output(node, name)


def _prompt_widget_ui_options() -> Dict[str, Any]:
    return {
        "display_name": "HMB_GP_Production",
        "is_full_width": True,
        "height": PROMPT_START_HEIGHT,
        "min_height": 0,
        "widget_height": PROMPT_START_HEIGHT,
        "width": PROMPT_START_WIDTH,
        "min_width": 760,
        "preferred_width": PROMPT_START_WIDTH,
        "preferred_height": PROMPT_START_HEIGHT,
        "default_width": PROMPT_START_WIDTH,
        "default_height": PROMPT_START_HEIGHT,
        "initial_width": PROMPT_START_WIDTH,
        "initial_height": PROMPT_START_HEIGHT,
        "node_size": {"width": PROMPT_START_WIDTH, "height": PROMPT_START_HEIGHT},
        "default_size": {"width": PROMPT_START_WIDTH, "height": PROMPT_START_HEIGHT},
        "initial_size": {"width": PROMPT_START_WIDTH, "height": PROMPT_START_HEIGHT},
        "resizable": True,
        "compact": False,
    }


def _add_widget_state_parameter(node: Any) -> None:
    if parameter_exists(node, WIDGET_PARAMETER_NAME):
        parameter = _get_parameter_obj(node, WIDGET_PARAMETER_NAME)
        if hasattr(parameter, "allow_variable_substitution"):
            parameter.allow_variable_substitution = False
        return
    kwargs: Dict[str, Any] = {
        "name": WIDGET_PARAMETER_NAME,
        "tooltip": "HMB_GP_Production additive source-binding dashboard. Supplied Image Target, Sub Type, video role, Color Pick, and optional local bindings add authority without making another source or slot mandatory. Missing semantic fields remain unspecified. Explicit Picker companion provenance alone activates cross-file bundle integrity checks.",
        "default_value": _json_dumps({**_default_widget_state(), "multi_shot_enabled": True}),
        "type": "str",
        "input_types": [],
        "allow_input": False,
        "allow_output": False,
        "allow_property": True,
        "ui_options": _prompt_widget_ui_options(),
    }
    mode = _mode_property()
    if mode is not None:
        kwargs["allowed_modes"] = mode
    param = None
    trait_attached = False
    last: Exception | None = None
    for attempt in _parameter_attempts(kwargs):
        if Widget is not None:
            try:
                param = Parameter(**{**attempt, "traits": {Widget(name=WIDGET_NAME, library=WIDGET_LIBRARY_NAME)}})
                trait_attached = True
                break
            except Exception as exc:
                last = exc
        try:
            if param is None:
                param = Parameter(**attempt)
            break
        except Exception as exc:
            last = exc
    if param is None:
        raise last or RuntimeError(f"Unable to add parameter {WIDGET_PARAMETER_NAME}")
    # This property contains serialized UI state. The SDK must read the JSON
    # literally during shot routing, including any braces in authored text.
    if hasattr(param, "allow_variable_substitution"):
        param.allow_variable_substitution = False
    if Widget is not None and not trait_attached:
        try:
            param.add_trait(Widget(name=WIDGET_NAME, library=WIDGET_LIBRARY_NAME))
        except Exception as exc:
            _diagnostic_exception("Prompt widget compatibility trait registration failed", exc)
    node.add_parameter(param)


def _build_fx_timing_source_contract(
    state: Dict[str, Any],
    active_images: List[Dict[str, Any]],
    active_videos: List[Dict[str, Any]],
    control_only_bindings: List[Dict[str, Any]],
    excluded_video_slots: set[int] | None = None,
) -> Dict[str, Any]:
    """Serialize authored video, range, timing, and control data neutrally."""

    sources: List[Dict[str, Any]] = []
    excluded_video_slots = excluded_video_slots or set()
    for item in active_videos:
        slot = int(item.get("slot") or 1)
        token = f"@video{slot}"
        selected_role = _clean_string(item.get("control_role"))

        segments = [
            {
                "image": f"@image{int(image.get('slot') or 1)}",
                "video": token,
                "marker_color": _clean_string(binding.get("color_pick")),
                "start_frame": int(frame_range.get("start") or 0),
                "end_frame": int(frame_range.get("end") or 0),
            }
            for image in active_images
            for binding in _active_frame_range_bindings(image)
            if _video_slot_number(binding.get("video_slot"), MAX_VIDEOS) == slot
            for frame_range in _normalize_frame_ranges(binding.get("ranges"))
        ]
        source: Dict[str, Any] = {
            "video": token,
            "video_main_type": _clean_string(item.get("video_main_type")),
            "video_sub_type": _clean_string(item.get("video_sub_type")),
            "custom_source_type": _clean_string(item.get("custom_source_type")),
            "role": selected_role,
            "custom_role": _clean_string(item.get("custom_control_role")),
            "keep_out": _verbatim_text(item.get("keep_out")),
            "range_segments": segments,
            "authored_timing_cues": copy.deepcopy(item.get("timing_cues")),
        }
        video_uid = _clean_string(item.get("video_uid") or item.get("source_uid"))
        if video_uid:
            source["video_uid"] = video_uid
        sources.append(source)

    return {
        "schema": FX_TIMING_CONTRACT_SCHEMA,
        "version": FX_TIMING_CONTRACT_VERSION,
        "sources": sources,
        "control_bindings": [copy.deepcopy(entry) for entry in control_only_bindings
                             if int(entry.get("video") or 0) not in excluded_video_slots],
    }


def _nonempty_identity(values: Dict[str, Any]) -> Dict[str, Any]:
    return {
        key: value
        for key, value in values.items()
        if value not in (None, "", [], {})
    }


def _valid_public_frame_domain_for_prompt(value: Any) -> bool:
    """Return whether an optional frame domain is safe to publish to Agent."""

    if not isinstance(value, dict) or set(value) != {
        "schema",
        "version",
        "timebase",
        "start_frame",
        "end_frame",
        "frame_count",
        "range_addressable",
    }:
        return False
    start = value.get("start_frame")
    end = value.get("end_frame")
    count = value.get("frame_count")
    return bool(
        value.get("schema") == VIDEO_FRAME_DOMAIN_SCHEMA
        and value.get("version") == VIDEO_FRAME_DOMAIN_VERSION
        and isinstance(value.get("timebase"), str)
        and all(
            isinstance(item, int) and not isinstance(item, bool)
            for item in (start, end, count)
        )
        and start <= end
        and count == end - start + 1
        and isinstance(value.get("range_addressable"), bool)
    )


def _uses_sheet_mouth(state: Dict[str, Any]) -> bool:
    if not _image_asset_connection_enabled(state) or state.get("manual_rebind", {}).get("required"):
        return False
    return _clean_string(state["image_asset"].get("project_id")).casefold() == "superwings12"


def _publish_surface_2d(
    state: Dict[str, Any], item: Dict[str, Any], excluded_video_slots: set[int]
) -> bool:
    """Do not promote a withheld, addressed selection to a whole-shot mouth."""
    if item.get("image_main_type") != "Character" or item.get("surface_2d") is not True:
        return False
    if not excluded_video_slots or not _uses_sheet_mouth(state):
        return True
    addressed = {
        _video_slot_number(binding.get("video_slot"), MAX_VIDEOS)
        for binding in _active_frame_range_bindings(item)
    }
    # An empty marker in a fresh row is a placeholder, not a video assignment.
    addressed.update(
        entry["marker_video"] for entry in _image_binding_entries(item) if entry["color"]
    )
    return not addressed or bool(addressed - excluded_video_slots)


def _surface_2d_instruction(item: Dict[str, Any], *, sheet_graphic: bool = False) -> str:
    """Expand only the user's opt-in mouth treatment; never change motion authority."""

    if item.get("image_main_type") != "Character" or item.get("surface_2d") is not True:
        return ""
    image_token = f"@image{int(item.get('slot') or 1)}"
    target = _clean_string(item.get("owner"))
    target_scope = f"Target {json.dumps(target, ensure_ascii=False)}" if target else "its assigned character"
    if sheet_graphic:
        return (
            f"User-selected 2DSurface for {image_token}, {target_scope}, within this image connection's active range: "
            "apply a surface-conforming graphic mouth only. Keep one flat color texture on the continuous "
            "curved 3D facial surface even over a recessed reference. Keep the directed opening only. "
            "If the acting opens the mouth wide, the drawing stays flush. Apply explicit shot "
            "edits to shape, color and linework first. Elsewhere match the sheet, keeping unlined edges unlined. "
            "Paint any assigned teeth, "
            "tongue or dark fill in the same layer. In close-up, low angle and profile, match foreshortening, "
            "occlusion and the shared scene-lighting response. Keep the surface smooth without recessed oral depth, "
            "rim light or local shading at the graphic edge. Respect each explicit mouth hold. At all other times "
            "follow the assigned performance and lip-sync authority, including silence. Carry this treatment into "
            "the final direction for the assigned mouth, not other targets. Preserve other design and camera choices."
        )
    return (
        f"User-selected 2DSurface for {image_token}, {target_scope}, within this image connection's active range: "
        "apply a surface-conforming graphic mouth only. Explicitly carry this choice into the final direction. "
        "The face panel stays smooth and continuous even with the mouth wide open. Animate a thin drawn "
        "outline and flat color patches for the mouth, including any visible teeth and tongue, at exactly "
        "the same depth as the face. Preserve the sheet's shapes and colors. Keep them registered to the "
        "curved 3D facial surface, following its perspective, orientation, occlusion, and shared "
        "scene-lighting response, not a detached or independently lit flat sticker. Do not reinterpret "
        "it as a volumetric opening or add recessed oral depth, extruded lips, a bright bevel, a dark "
        "inner shadow or edge highlights, even in close-up or profile. Lighting may follow the existing facial "
        "surface without creating new mouth geometry. Hold the specified mouth shape throughout each "
        "explicit mouth hold. At all other times follow the assigned performance and lip-sync authority. "
        "Preserve protected "
        "motion, timing, or camera. Keep the rest of the character's approved design, geometry, and "
        "materials unchanged. This selection applies only to this character's mouth, not other targets."
    )


def _public_job_data_contract(
    state: Dict[str, Any],
    active_images: List[Dict[str, Any]],
    active_videos: List[Dict[str, Any]],
    control_only_bindings: List[Dict[str, Any]],
    excluded_video_slots: set[int] | None = None,
) -> Dict[str, Any]:
    """Build source, role, target, and range addresses without policy prose."""

    excluded_video_slots = excluded_video_slots or set()
    active_video_slots = {
        int(item.get("slot") or 1) for item in active_videos
    }
    images: List[Dict[str, Any]] = []
    for item in active_images:
        slot = int(item.get("slot") or 1)
        video_wide_range_slots = {
            _video_slot_number(binding.get("video_slot"), MAX_VIDEOS)
            for binding in _active_frame_range_bindings(item)
            if _video_wide_frame_range_allowed(
                state,
                binding.get("video_slot"),
                binding.get("color_pick"),
            )
        }
        bindings = [
            {
                "video": f"@video{int(entry.get('marker_video') or 1)}",
                "marker_color": (
                    _clean_string(entry.get("color"))
                    or (
                        VIDEO_WIDE_RANGE_MARKER
                        if int(entry.get("marker_video") or 1)
                        in video_wide_range_slots
                        else ""
                    )
                ),
                "target_scope": _clean_string(entry.get("scope")),
            }
            for entry in _image_binding_entries(item)
            if int(entry.get("marker_video") or 0) not in excluded_video_slots
        ]
        image_record = {
            "image": f"@image{slot}",
            "label": _clean_string(item.get("label")),
            # Preserve the exact user-facing taxonomy. ``source_type`` remains
            # the stable Agent wire role, but it is not one-to-one: 27 valid
            # Main/Sub pairs previously collapsed to 13 no-video records.
            "image_main_type": _clean_string(item.get("image_main_type")),
            "image_sub_type": _clean_string(item.get("image_sub_type")),
            "source_type": (
                ""
                if _clean_string(item.get("source_type"))
                == IMAGE_SOURCE_TYPE_LEGACY_UNCLASSIFIED
                else _clean_string(item.get("source_type"))
            ),
            "source_scope": _clean_string(item.get("scope")),
            "custom_source_type": _clean_string(item.get("custom_source_type")),
            "target_id": _clean_string(item.get("owner")),
            "relationship_targets": [],
            "bindings": bindings,
            "identity": _nonempty_identity({
                "asset_id": _clean_string(item.get("asset_id")),
                "asset_library_id": _clean_string(item.get("asset_library_id")),
                "source_uid": _clean_string(
                    item.get("asset_source_uid") or item.get("source_uid")
                ),
                "project_uid": _clean_string(item.get("asset_project_uid")),
                "selection_order": int(item.get("asset_selection_order") or 0),
                "source_kind": _clean_string(item.get("asset_source_kind")),
                "verified": bool(item.get("asset_verified")),
            }),
        }
        image_record["custom_look_instruction"] = _clean_string(
            item.get("look_custom_instruction")
        )
        if _verified_project_image(item) and item.get("asset_registration"):
            image_record["registration"] = copy.deepcopy(item["asset_registration"])
        if _publish_surface_2d(state, item, excluded_video_slots):
            image_record["surface_2d"] = True
            image_record["surface_2d_instruction"] = _surface_2d_instruction(
                item, sheet_graphic=_uses_sheet_mouth(state)
            )
        images.append(image_record)

    videos: List[Dict[str, Any]] = []
    for item in active_videos:
        slot = int(item.get("slot") or 1)
        source_type = _clean_string(item.get("source_type"))
        public_source_type = (
            "" if source_type == "Role Required / Select Video Type" else source_type
        )
        selected_role = _clean_string(item.get("control_role"))
        record: Dict[str, Any] = {
            "video": f"@video{slot}",
            "label": _clean_string(item.get("label")),
            "video_main_type": _clean_string(item.get("video_main_type")),
            "video_sub_type": _clean_string(item.get("video_sub_type")),
            "source_type": public_source_type,
            "custom_source_type": _clean_string(item.get("custom_source_type")),
            "control_role": selected_role,
            "custom_control_role": _clean_string(item.get("custom_control_role")),
            "control_role_explicit": bool(selected_role),
            "keep_out": _verbatim_text(item.get("keep_out")),
            "identity": _nonempty_identity({
                "video_uid": _clean_string(item.get("video_uid")),
                "source_uid": _clean_string(item.get("source_uid")),
                "order_key": _clean_string(item.get("order_key")),
                "selection_order": int(item.get("selection_order") or 0),
            }),
        }
        if (record["video_sub_type"] == "Original Preview"
                and _image_asset_connection_enabled(state)
                and state["image_asset"].get("project_id") == "superwings12"):
            # An editor row can survive Picker hydration or disconnection. Keep
            # the authored role, but distinguish it from this Shot's selection.
            picker = state["picker"]
            order = picker["ordered_video_uids"]
            uid = _picker_video_uid(item)
            if (not picker["enabled"] or picker["awaiting_data"] or not uid
                    or picker["selected_video_count"] != len(order)
                    or not 1 <= slot <= len(order) or order[slot - 1] != uid
                    or order.count(uid) != 1):
                record["picker_selection_pending"] = True
        if (
            _clean_string(item.get("video_main_type")) == "Motion Reference"
            and _clean_string(item.get("video_sub_type")) == "Layout Reference"
        ):
            # Selection-derived source scope, not a validator or a policy
            # override. Derive it only at publication so changing Sub Type
            # cannot leave free-motion authority in a saved Original Preview.
            record["reference_scope"] = copy.deepcopy(LAYOUT_REFERENCE_SCOPE)
        capabilities = _normalize_video_reference_capabilities(
            item.get("reference_capabilities")
        )
        frame_domain = _normalize_video_frame_domain(item.get("frame_domain"))
        if capabilities:
            record["reference_capabilities"] = capabilities
        # Picker uses 1..0/count=0 as an internal "not addressable" sentinel.
        # The Agent's optional public field is a real domain only, so omit that
        # sentinel instead of turning one unavailable source into a global gate.
        if _valid_public_frame_domain_for_prompt(frame_domain):
            record["frame_domain"] = frame_domain
        if bool(item.get("picker_companion_validated")):
            record["companion"] = _nonempty_identity({
                "kind": _clean_string(item.get("picker_companion_kind")),
                "source_slot": int(item.get("picker_companion_source_slot") or 0),
                "source_uid": _clean_string(item.get("picker_companion_source_uid")),
                "validated": True,
            })
        videos.append(record)

    # Replace the legacy validation view with a literal authored range view.
    # Range order, distinct segments, inactive addresses, and differing source
    # domains are descriptive data for Agent, not Prompt validity conditions.
    frame_ranges = [
        {
            "image": f"@image{int(item.get('slot') or 1)}",
            "video": f"@video{_video_slot_number(binding.get('video_slot'), MAX_VIDEOS)}",
            "marker_color": _clean_string(binding.get("color_pick")),
            "enabled": bool(binding.get("enabled")),
            "origin": _clean_string(binding.get("origin")) or "manual",
            "domain": _nonempty_identity({
                "start_frame": _strict_int(binding.get("start_frame")),
                "end_frame": _strict_int(binding.get("end_frame")),
            }),
            "segments": [
                {
                    "start_frame": int(frame_range.get("start") or 0),
                    "end_frame": int(frame_range.get("end") or 0),
                }
                for frame_range in _normalize_frame_ranges(binding.get("ranges"))
            ],
        }
        for item in active_images
        for binding in _active_frame_range_bindings(item)
        if _video_slot_number(binding.get("video_slot"), MAX_VIDEOS)
        not in excluded_video_slots
    ]

    controls = [
        {
            "source_field": _clean_string(entry.get("field")),
            "line": int(entry.get("line") or 0),
            "raw": _clean_string(entry.get("raw")),
            "video": (
                f"@video{int(entry.get('video') or 0)}"
                if int(entry.get("video") or 0) > 0
                else ""
            ),
            "target_id": _clean_string(entry.get("target")),
            "function": _clean_string(entry.get("function")),
            "marker_color": _clean_string(entry.get("marker")),
            "boundary": _clean_string(entry.get("boundary")),
        }
        for entry in control_only_bindings
        if int(entry.get("video") or 0) not in excluded_video_slots
    ]
    return {
        "schema": PUBLIC_JOB_CONTRACT_SCHEMA,
        "version": PUBLIC_JOB_CONTRACT_VERSION,
        "images": images,
        "videos": videos,
        "control_only_bindings": controls,
        "frame_ranges": frame_ranges,
        "connections": {
            "image_asset": _image_asset_connection_enabled(state),
            "picker": bool(
                isinstance(state.get("picker"), dict)
                and state["picker"].get("enabled")
            ),
        },
    }


def _public_user_description_data(
    state: Dict[str, Any], text: Dict[str, Any]
) -> Dict[str, Any]:
    """Return user-authored text verbatim after ordinary field normalization."""

    payload: Dict[str, Any] = {}
    for key in TEXT_FIELD_NAMES:
        value = _verbatim_text(text.get(key))
        if value:
            payload[key] = value
    return payload


def _super_wings_prompt_shots(state: Dict[str, Any]) -> set[tuple[str, str]]:
    """Use the same verified bindings as the Prompt widget's project field labels."""
    if (not _image_asset_connection_enabled(state)
            or state["image_asset"].get("project_id") != "superwings12" or state.get("manual_rebind", {}).get("required")):
        return set()
    return {(row["channel_uuid"], row["shot_uuid"]) for row in _verified_prompt_shot_catalog(state)}


def _shot_analysis_field_sources(state: Dict[str, Any], fields: Dict[str, str]) -> dict:
    generated = state.get("analysis_generated_text")
    if not generated:
        return {}
    shot = state["shot"]
    if (shot["channel_uuid"], shot["shot_uuid"]) not in _super_wings_prompt_shots(state):
        return {}
    result = {}
    for key, suffix in generated.items():
        value = fields.get(key, "")
        if value == suffix:
            result[key] = {"source": "analysis"}
        elif value.endswith("\n\n" + suffix):
            result[key] = {"source": "artist_then_analysis", "analysis_suffix_lines": suffix.count("\n") + 1}
    return result


@lru_cache(maxsize=1)
def _marker_annotations() -> dict[str, dict[str, str]]:
    """Catalog metadata for selected addresses only. Never derive a group from a pixel."""
    path = _THIS_DIR / "resources" / "picker" / "HMB_Marker_Catalog.json"
    try:
        catalog = json.loads(path.read_text(encoding="utf-8"))
        annotations = {}
        for section, group in (("character", "Actor"), ("background", "Ghost")):
            for item in catalog[section]:
                if item["kind"] == "solid":
                    code = "#" + "".join(f"{int(x * 255 + 0.5):02X}" for x in item["rgb"])
                    annotations[item["name"]] = {"marker_group": group, "reference_hex": code}
                elif item["kind"] == "pattern":
                    annotations[item["name"]] = {"marker_group": "Pattern"}
        return annotations
    except (OSError, KeyError, ValueError, TypeError, OverflowError):
        _diagnostic("Picker marker catalog unavailable for optional annotations")
        return {}


def _add_selected_mask_targets(state: dict, job: dict) -> None:
    """Resolve this Shot's selections against their own Picker Mask only."""
    picker = state["picker"]
    if not picker["enabled"]:
        return
    sources = {row["token"]: row for row in state["videos"]}
    for video in job["videos"]:
        token = video["video"]
        source = sources[token]
        if source["video_sub_type"] != "Mask" or source.get("picker_companion_validated"):
            continue
        uid = _picker_video_uid(source)
        if uid and uid not in picker["ordered_video_uids"]:
            continue
        # Older Picker records have slot addresses only. Never fall back to
        # the current occupant of a slot when the saved record carries a UID.
        if uid:
            markers = [row for row in picker["markers"] if _picker_video_uid(row) == uid]
        else:
            markers = [row for row in picker["markers"] if not _picker_video_uid(row)
                       and not picker["order_managed"] and row.get("video_slot") == source["slot"]]
        if not markers and not (uid and source.get("picker_managed")):
            continue

        # An empty/removed local binding still takes precedence over the
        # assignments in the source Mask. A palette option is never a selection.
        selections = [
            (binding["marker_color"], image["target_id"], image["identity"].get("asset_id", ""), image["image"])
            for image in job["images"] for binding in image["bindings"] if binding["video"] == token
        ]
        selections.extend((row["marker_color"], row["target_id"], "", "")
                          for row in job["control_only_bindings"] if row["video"] == token)
        for audio in job.get("audios", []):
            for item in (audio, *audio.get("ranges", [])):
                for speaker in item.get("speaker_references", [item.get("speaker_reference")]):
                    if speaker and speaker.get("source") == token:
                        selections.append((speaker.get("mask_color", ""), "", "", audio["audio"]))

        targets = []
        for color, target, asset, reference in selections:
            if not color or color == VIDEO_WIDE_RANGE_MARKER:
                continue
            row = _nonempty_identity({"marker_color": color, "target_id": target, "reference": reference})
            matches = [marker for marker in markers if marker.get("color") == color]
            if asset or target:
                # A named instance on this Mask is more precise than a shared asset ID.
                by_root = [marker for marker in matches if target and target == marker.get("subject_root")]
                matches = by_root or [marker for marker in matches if marker.get("asset_id") == (asset or target)]
            if len(matches) == 1:
                row.update(_nonempty_identity({key: matches[0].get(key) for key in ("asset_id", "subject_root")}))
            if row not in targets:
                targets.append(row)
        if not selections:
            for marker in markers:
                if marker.get("color") and (marker.get("subject_root") or marker.get("asset_id")):
                    row = _nonempty_identity({"marker_color": marker["color"], "asset_id": marker.get("asset_id"),
                                              "subject_root": marker.get("subject_root")})
                    if row not in targets:
                        targets.append(row)
        if targets:
            annotations = _marker_annotations()
            for row in targets:
                row.update(annotations.get(row["marker_color"], {}))
            video["selected_mask_targets"] = targets


def _build_data_only_prompt_package(state: Dict[str, Any]) -> str:
    state = _normalize_state(state)
    text = state["text"]
    active_images, active_videos, excluded_video_slots = _normal_prompt_visual_rows(state)
    control_only_bindings = _parse_control_only_bindings(text)[0]
    job_data = _public_job_data_contract(
        state, active_images, active_videos, control_only_bindings,
        excluded_video_slots,
    )
    sound_sources = state.get("sound_sources", [])
    sound_rows = [row for row in sound_sources
                  if row.get("enabled") is True and row["audio_sub_type"] == "Apply"]
    if sound_rows:
        # These are authored directions, never a claim that audio was heard.
        job_data["audios"] = []
        speaker_sources = _sound_speaker_lookup(state)
        for row in sound_rows:
            record = {key: copy.deepcopy(row[key]) for key in
                      ("audio", "name", *_PROMPT_SOUND_FIELDS) if key in row and key != "ranges"}
            record["lipsync"] = _hmb_sound.effective_sound_lipsync(row)
            overlay = state["sound_overlays"].get(row["instance_id"], {})
            if "prompt" in record and not record["prompt"] and "transcript" not in overlay:
                record.pop("transcript", None)  # An explicit clear in the legacy shared input.
            range_mode = _sound_range_mode(overlay, row)
            if overlay.get("range_enabled") is False:
                # A restored preview may still cache the previous trim.
                record.update(start_seconds=0, in_seconds=0, out_seconds=None)
            if range_mode:
                record["target"] = ""
            speakers, clip_speakers = _resolved_sound_speakers(state, row, speaker_sources)
            record.update(_sound_speaker_fields(speakers))
            if range_mode and row.get("ranges"):
                record["ranges"] = _hmb_sound.public_sound_ranges(row["ranges"])
                # Mix-only clips carry authored directions but have no visual speaker list.
                for index, (clip, original) in enumerate(zip(record["ranges"], row["ranges"])):
                    if index < len(clip_speakers):
                        clip.update(_sound_speaker_fields(clip_speakers[index], range_target=True))
                    if "prompt" in original:
                        clip["prompt"] = original["prompt"]
                _bind_timed_sound_directions(record)
            job_data["audios"].append(record)
        job_data["connections"]["sound"] = True
    common_field, common_prompt = _common_sound_prompt(state, sound_sources)
    if common_field:
        job_data[common_field] = common_prompt
    _add_selected_mask_targets(state, job_data)
    fx_timing_contract = _build_fx_timing_source_contract(
        state,
        active_images,
        active_videos,
        control_only_bindings,
        excluded_video_slots,
    )
    user_data = _public_user_description_data(state, text)
    if field_sources := _shot_analysis_field_sources(state, user_data):
        job_data["analysis_field_sources"] = field_sources
    return "\n".join([
        "HMB_GP_Production",
        PUBLIC_JOB_CONTRACT_HEADER,
        json.dumps(job_data, ensure_ascii=False, separators=(",", ":")),
        FX_TIMING_CONTRACT_HEADER,
        json.dumps(fx_timing_contract, ensure_ascii=False, separators=(",", ":")),
        USER_DESCRIPTION_DATA_HEADER,
        json.dumps(user_data, ensure_ascii=False, separators=(",", ":")),
        "",
    ])


def _compile_prompt_with_budget(lines: List[str]) -> str:
    """Compile the bounded user-readable view without machine metadata."""

    safe_lines = [
        _public_single_line(line, MAX_PUBLIC_PROMPT_LINE_CHARS)
        for line in lines
    ]
    compiled = "\n".join(safe_lines).strip() + "\n"
    if len(compiled) <= MAX_PROMPT_CHARS:
        return compiled

    notice = "[Additional source lines omitted from the display view.]"
    kept: List[str] = []
    used = len(notice) + 2
    for line in safe_lines:
        added = len(line) + 1
        if used + added > MAX_PROMPT_CHARS:
            break
        kept.append(line)
        used += added
    while kept and not kept[-1]:
        kept.pop()
    kept.extend(["", notice])
    return "\n".join(kept).strip() + "\n"


def _build_user_readable_prompt_package(state: Dict[str, Any]) -> str:
    """Show connection summaries, not the detailed model-bound instructions."""

    state = _normalize_state(state)
    active_images, active_videos, excluded_video_slots = _normal_prompt_visual_rows(state)
    lines: List[str] = ["HMB_GP_Production", ""]

    korean = state.get("ui", {}).get("language") == "ko"
    lines.append("IMAGE SOURCE:")
    if active_images:
        for item in active_images:
            seq = int(item.get("slot") or 1)
            label = _public_path_basename(
                item.get("label"),
                f"image source {seq}",
                strip_extension=False,
            )
            summary = [f"@image{seq} = {label}"]
            for title, key in (
                ("Main Type", "image_main_type"),
                ("Sub Type", "image_sub_type"),
                ("Target", "owner"),
            ):
                value = _public_single_line(item.get(key))
                if value:
                    summary.append(f"{title}: {value}")
            if _publish_surface_2d(state, item, excluded_video_slots):
                summary.append("2D표현: 사용" if korean else "2DSurface: On")
            lines.append(" / ".join(summary))
            for binding in _image_binding_entries(item):
                if int(binding.get("marker_video") or 0) in excluded_video_slots:
                    continue
                summary = [
                    f"Binding {int(binding.get('index') or 0) + 1}",
                    f"Video: @video{int(binding.get('marker_video') or 1)}",
                ]
                for title, key in (("Color", "color"), ("Scope", "scope_choice")):
                    value = _public_single_line(binding.get(key))
                    if value:
                        summary.append(f"{title}: {value}")
                lines.append(" / ".join(summary))
    else:
        lines.append("No image source assigned in HMBPromptLibrary.")
    lines.append("")

    lines.append("VIDEO SOURCE:")
    if active_videos:
        for item in active_videos:
            seq = int(item.get("slot") or 1)
            label = _public_path_basename(
                item.get("label"),
                f"video source {seq}",
                strip_extension=False,  # Picker stems and authored labels are both ready to display.
            )
            summary = [f"@video{seq} = {label}"]
            for title, key in (("Main Type", "video_main_type"), ("Sub Type", "video_sub_type")):
                value = _public_single_line(item.get(key))
                if value:
                    summary.append(f"{title}: {value}")
            lines.append(" / ".join(summary))
    else:
        lines.append("No video source assigned in HMBPromptLibrary.")
    lines.append("")
    sound_rows = [row for row in state.get("sound_sources", [])
                  if row.get("enabled") is True and row["audio_sub_type"] == "Apply"]
    if sound_rows:
        lines.append("SOUND SOURCE:")
        speaker_sources = _sound_speaker_lookup(state)
        for row in sound_rows:
            summary = [_public_single_line(row.get("audio")),
                       _public_single_line(row.get("name")), _public_single_line(row.get("role"))]
            speakers, clip_speakers = _resolved_sound_speakers(state, row, speaker_sources)
            for speaker in speakers:
                summary.append("Speaker reference: " + speaker["source"])
                if color := speaker.get("mask_color"):
                    summary.append("Mask color: " + color)
            for index, targets in enumerate(clip_speakers, 1):
                for speaker in targets:
                    summary.append(f"Range {index} speaker: {speaker['source']}")
                    if color := speaker.get("mask_color"):
                        summary.append("Mask color: " + color)
            lines.append(" / ".join(summary))
        lines.append("")
    return _compile_prompt_with_budget(lines)


def _build_prompt_package(state: Dict[str, Any]) -> str:
    # PROMPT_OUT is the concise, user-verifiable source map. The exact typed
    # machine envelope is paired privately by HMBPromptLibrary and consumed only
    # by the directly connected HMBAgentLibrary.
    return _build_user_readable_prompt_package(state)

def _prompt_semantic_fingerprint(
    state: Dict[str, Any],
    public_prompt: str | None = None,
    machine_prompt: str | None = None,
) -> str:
    """Identify the atomic visible/machine pair, excluding irrelevant UI state."""

    visible = public_prompt
    if visible is None:
        visible = _build_user_readable_prompt_package(state)
    machine = machine_prompt
    if machine is None:
        machine = _build_data_only_prompt_package(state)
    # Shot identity and upstream media hashes are private pairing facts. They
    # must advance the Prompt generation even when the concise document and
    # machine job JSON happen to remain textually identical (for example, a
    # source file was replaced in place without changing its label).
    shot_pairing = _canonical_sha256(_shot_selection_contract(state))
    return hashlib.sha256(
        (str(visible) + "\0" + str(machine) + "\0" + shot_pairing).encode(
            "utf-8"
        )
    ).hexdigest()


def _media_list_sha256(values: List[str]) -> str:
    if not isinstance(values, list) or any(
        not isinstance(value, str) for value in values
    ):
        raise _ShotRoutingContractError("Shot media output is not list[str].")
    return _canonical_sha256({"media": values})


def _agent_shot_context(
    state: Dict[str, Any],
    *,
    prompt_generation: int,
    visible_prompt: str,
    image_media: List[str],
    video_media: List[str],
) -> Dict[str, Any]:
    shot = _normalize_shot_selection(state.get("shot"))
    if not shot["channel_uuid"] or not shot["shot_uuid"]:
        raise _ShotRoutingContractError("Active Prompt shot identity is unavailable.")
    return {
        "schema": "hmb-agent-shot-context",
        "version": 1,
        "channel_uuid": shot["channel_uuid"],
        "shot_uuid": shot["shot_uuid"],
        "shot_number": shot["number"],
        "shot_name": shot["name"],
        "prompt_generation": int(prompt_generation),
        "visible_prompt_sha256": hashlib.sha256(
            visible_prompt.rstrip("\r\n").encode("utf-8")
        ).hexdigest(),
        "image_media_sha256": _media_list_sha256(image_media),
        "video_media_sha256": _media_list_sha256(video_media),
    }


def _prompt_output_side_effect_local(node: Any) -> Any:
    local = getattr(node, "_hmb_output_side_effect_local", None)
    if local is None:
        local = threading.local()
        setattr(node, "_hmb_output_side_effect_local", local)
    return local


def _is_prompt_output_side_effect_callback(node: Any) -> bool:
    return int(
        getattr(_prompt_output_side_effect_local(node), "depth", 0) or 0
    ) > 0


def _begin_prompt_output_side_effect_callback(node: Any) -> None:
    local = _prompt_output_side_effect_local(node)
    local.depth = int(getattr(local, "depth", 0) or 0) + 1


def _end_prompt_output_side_effect_callback(node: Any) -> None:
    local = _prompt_output_side_effect_local(node)
    local.depth = max(0, int(getattr(local, "depth", 0) or 0) - 1)


def _propagate_prompt_output_to_connections(
    node: Any,
    value: Any,
    *,
    owner_pending: Any = None,
    output_name: str = "PROMPT_OUT",
    pending_attribute: str = "_hmb_pending_prompt_notification",
) -> None:
    """Forward one late Prompt output through retained-mode edges."""

    def still_owned() -> bool:
        if bool(getattr(node, "_hmb_node_deleted", False)):
            return False
        if owner_pending is None:
            return True
        current = getattr(node, pending_attribute, None)
        if isinstance(current, dict):
            return current.get(output_name) is owner_pending
        return current is owner_pending

    try:
        from griptape_nodes.retained_mode.events.connection_events import (  # type: ignore
            ListConnectionsForNodeRequest,
            ListConnectionsForNodeResultSuccess,
        )
        from griptape_nodes.retained_mode.events.parameter_events import (  # type: ignore
            SetParameterValueRequest,
            SetParameterValueResultSuccess,
        )
        from griptape_nodes.retained_mode.griptape_nodes import (  # type: ignore
            GriptapeNodes,
        )
    except Exception:
        return

    node_name = _clean_string(getattr(node, "name", ""))
    if not node_name:
        return
    try:
        registered_node = GriptapeNodes.NodeManager().get_node_by_name(
            node_name
        )
    except Exception:
        return
    if registered_node is not node:
        return
    if not still_owned():
        return

    connections_result = GriptapeNodes.handle_request(
        ListConnectionsForNodeRequest(
            node_name=node_name,
            broadcast_result=False,
            failure_log_level=logging.DEBUG,
        )
    )
    if not isinstance(connections_result, ListConnectionsForNodeResultSuccess):
        details = _clean_string(
            getattr(connections_result, "result_details", "")
        )
        raise RuntimeError(
            details or f"Griptape could not inspect outgoing {output_name} connections."
        )

    source_parameter = _get_parameter_obj(node, output_name)
    data_type = _clean_string(
        getattr(source_parameter, "output_type", "")
    ) or _clean_string(getattr(source_parameter, "type", ""))
    for connection in connections_result.outgoing_connections:
        if not still_owned():
            return
        if _clean_string(
            getattr(connection, "source_parameter_name", "")
        ) != output_name:
            continue
        target_node_name = _clean_string(
            getattr(connection, "target_node_name", "")
        )
        target_parameter_name = _clean_string(
            getattr(connection, "target_parameter_name", "")
        )
        if not target_node_name or not target_parameter_name:
            continue
        try:
            target_node = GriptapeNodes.NodeManager().get_node_by_name(
                target_node_name
            )
        except Exception:
            target_node = None
        if bool(getattr(target_node, "lock", False)):
            continue
        set_result = GriptapeNodes.handle_request(
            SetParameterValueRequest(
                node_name=target_node_name,
                parameter_name=target_parameter_name,
                value=value,
                data_type=data_type or None,
                incoming_connection_source_node_name=node_name,
                incoming_connection_source_parameter_name=output_name,
            )
        )
        if not still_owned():
            return
        if not isinstance(set_result, SetParameterValueResultSuccess):
            details = _clean_string(getattr(set_result, "result_details", ""))
            raise RuntimeError(
                details
                or (
                    f"Griptape rejected {node_name}.{output_name} propagation to "
                    f"{target_node_name}.{target_parameter_name}."
                )
            )


def _notify_prompt_shot_media_outputs(
    node: Any,
    synchronized_outputs: Sequence[tuple[str, List[str]]],
) -> None:
    """Publish changed Shot media after both caches are atomically staged."""

    if bool(getattr(node, "_hmb_node_deleted", False)) or not synchronized_outputs:
        return
    generation = int(
        getattr(node, "_hmb_shot_media_notification_generation", 0) or 0
    ) + 1
    node._hmb_shot_media_notification_generation = generation
    node._hmb_pending_shot_media_notifications = {
        name: (generation, list(value))
        for name, value in synchronized_outputs
    }
    publisher = getattr(node, "publish_update_to_parameter", None)
    pending = getattr(node, "_hmb_pending_shot_media_notifications", {})
    if not isinstance(pending, dict):
        return
    for name, pending_item in list(pending.items()):
        if bool(getattr(node, "_hmb_node_deleted", False)):
            return
        current = getattr(node, "_hmb_pending_shot_media_notifications", {})
        if not isinstance(current, dict) or current.get(name) is not pending_item:
            continue
        owner_generation, value = pending_item
        try:
            if callable(publisher):
                publisher(name, value)
            if bool(getattr(node, "_hmb_node_deleted", False)):
                return
            current = getattr(node, "_hmb_pending_shot_media_notifications", {})
            if (
                not isinstance(current, dict)
                or current.get(name) is not pending_item
                or pending_item[0] != owner_generation
            ):
                continue
            if not _is_prompt_output_side_effect_callback(node):
                _propagate_prompt_output_to_connections(
                    node,
                    value,
                    owner_pending=pending_item,
                    output_name=name,
                    pending_attribute="_hmb_pending_shot_media_notifications",
                )
        except Exception:
            current = getattr(node, "_hmb_pending_shot_media_notifications", {})
            if isinstance(current, dict) and current.get(name) is pending_item:
                raise
            continue
        current = getattr(node, "_hmb_pending_shot_media_notifications", {})
        if isinstance(current, dict) and current.get(name) is pending_item:
            current.pop(name, None)


def _stage_and_notify_prompt_output(
    node: Any,
    value: Any,
    *,
    stage_output: bool = True,
    replace_pending: bool = True,
) -> None:
    """Stage PROMPT_OUT before notifying an already-connected downstream node."""
    if bool(getattr(node, "_hmb_node_deleted", False)):
        return
    if stage_output:
        set_output(node, "PROMPT_OUT", value)
    if replace_pending:
        generation = (
            int(getattr(node, "_hmb_prompt_notification_generation", 0)) + 1
        )
        node._hmb_prompt_notification_generation = generation
        node._hmb_pending_prompt_notification = (generation, value)
    publisher = getattr(node, "publish_update_to_parameter", None)
    pending = getattr(node, "_hmb_pending_prompt_notification", None)
    if not isinstance(pending, tuple) or len(pending) != 2:
        return
    owner_generation, pending_value = pending
    current_pending = getattr(node, "_hmb_pending_prompt_notification", None)
    if (
        not isinstance(current_pending, tuple)
        or len(current_pending) != 2
        or current_pending[0] != owner_generation
        or current_pending is not pending
    ):
        return
    try:
        if callable(publisher):
            publisher("PROMPT_OUT", pending_value)
        if bool(getattr(node, "_hmb_node_deleted", False)):
            return
        current_pending = getattr(
            node,
            "_hmb_pending_prompt_notification",
            None,
        )
        if (
            not isinstance(current_pending, tuple)
            or len(current_pending) != 2
            or current_pending[0] != owner_generation
            or current_pending is not pending
        ):
            # A synchronous subscriber published a newer paired generation.
            # The superseded callback may never forward its older visible text
            # after the newer generation has reached downstream nodes.
            return
        if not _is_prompt_output_side_effect_callback(node):
            _propagate_prompt_output_to_connections(
                node,
                pending_value,
                owner_pending=pending,
            )
    except Exception:
        # A synchronous subscriber may re-enter this node and publish a newer
        # generation before the older callback returns (or throws).  Only the
        # still-owned generation may remain pending or surface its failure.
        current_pending = getattr(
            node,
            "_hmb_pending_prompt_notification",
            None,
        )
        if (
            isinstance(current_pending, tuple)
            and len(current_pending) == 2
            and current_pending[0] == owner_generation
            and current_pending is pending
        ):
            raise
        return
    current_pending = getattr(node, "_hmb_pending_prompt_notification", None)
    if (
        isinstance(current_pending, tuple)
        and len(current_pending) == 2
        and current_pending[0] == owner_generation
        and current_pending is pending
    ):
        node._hmb_pending_prompt_notification = None


def _prompt_start_metadata(value: Any) -> Dict[str, Any]:
    """Normalize only startup geometry, without mutating saved workflow data."""
    metadata = dict(value) if isinstance(value, dict) else {}
    saved_size = metadata.get("size")
    size = dict(saved_size) if isinstance(saved_size, dict) else {}
    for key, fallback in (("width", PROMPT_START_WIDTH), ("height", PROMPT_START_HEIGHT)):
        if type(size.get(key)) not in {int, float} or not math.isfinite(size[key]) or size[key] <= 0:
            size[key] = fallback
    metadata["size"] = size
    return metadata


class _PromptAuthoring:
    """Revision guard and indexes derived from HMB_UI_STATE, including initial_setup."""

    def __init__(self):
        self.serialized = None
        self.revisions = (0, 0)
        self.selector = self.catalog_keys = self.manual_rebind = None
        self.fingerprints = {port: _connected_source_fingerprint({}, False) for port in (
            SOUND_INPUT_PARAMETER_NAME, PICKER_INPUT_PARAMETER_NAME, IMAGE_ASSET_INPUT_PARAMETER_NAME)}

    def accept(self, value, normalized):
        self.catalog_keys = frozenset(
            _prompt_document_key(row) for row in _verified_prompt_shot_catalog(normalized))
        self.serialized = _json_dumps(normalized)
        self.selector = (value if isinstance(value, str) else None,
            self.serialized, {"shot": normalized["shot"],
                "multi_shot_enabled": normalized["multi_shot_enabled"],
                "image_asset": {key: normalized["image_asset"].get(key)
                    for key in ("enabled", "project_id", "shot_catalog", "shot_catalog_routing")}})
        self.manual_rebind = (self.serialized, normalized.get("manual_rebind", {}).get("required") is True)
        self.revisions = (int(normalized.get(SOURCE_SYNC_REVISION_KEY) or 0),
                          int(normalized.get(UI_EDIT_REVISION_KEY) or 0))

    def checkpoint(self):
        # A native setter may reject the edit after it has re-entered the node.
        # Roll back source watermarks with the document and selector, too.
        return (self.serialized, self.revisions, self.selector, self.catalog_keys,
                self.manual_rebind, self.fingerprints.copy())

    def restore(self, checkpoint):
        (self.serialized, self.revisions, self.selector, self.catalog_keys,
         self.manual_rebind, self.fingerprints) = checkpoint


class _PromptSources:
    """One graph observation. Refresh registered owners before every execution."""

    def __init__(self):
        self.picker_connected = self.asset_connected = self.sound_connected = False
        self.nodes, self.ports = {}, {}
        self.registered_asset = None
        self.dashboard_routes = {}
        self.restored_rows = set()
        self.validated, self.execution_key = {}, ""
        self.images, self.videos, self.sound = [], [], {}

    def for_shot(self):
        # Keep the live edges by identity. A Shot view must make its own proof
        # and media projection; it cannot inherit another Shot's execution key.
        child = _PromptSources()
        child.nodes, child.ports = self.nodes.copy(), self.ports.copy()
        child.picker_connected = self.picker_connected
        child.asset_connected = self.asset_connected
        child.sound_connected = self.sound_connected
        child.registered_asset = self.registered_asset
        return child


class _PromptPublication:
    """Ephemeral compiled pair and page cache, never a serialized prompt input."""

    def __init__(self):
        self.visible = self.machine = None
        self.fingerprint = ""
        self.shot_context = {}
        self.generation = self.page_revision = 0
        self.pages = {}

    def pair(self, visible, machine, fingerprint):
        self.generation += 1
        self.visible, self.machine, self.fingerprint = visible, machine, fingerprint


class _PromptDelivery:
    """Host-loop work, scoped to a single live node, never to a saved Shot."""

    def __init__(self):
        self.generation = self.notification = 0
        self.token = self.failure = None
        self.burst = self.publish_media = self.hydrating = self.reconciling = False

    def supersede(self):
        self.failure = self.token = None
        self.generation += 1
        pending = self.publish_media
        self.publish_media = self.burst = False
        return pending


def _prompt_cache_field(cache, name):
    """Keep the existing field interface for native callbacks and shot routing."""
    return property(lambda node: getattr(cache(node), name),
                    lambda node, value: setattr(cache(node), name, value))


class HMBPromptLibrary(DataNode):
    """HMBPromptLibrary.

    Source-binding and prompt-authoring dashboard for ImageAsset-managed Shots.
    A verified managed Shot enables PROMPT_OUT for HMBAgentLibrary automation.
    Video Picker and Sound are optional same-Shot inputs.
    Verified Project Asset data establishes Project, Asset ID, Image Name, and
    optional Main/Sub metadata. Main Type alone is valid broad metadata; an
    optional Sub Type narrows its intended authority. Target and custom intent
    stay independently editable and are never validity gates. External
    IMAGE_IMPORT_IN rows establish
    Image Name and generator order only. Prompt keeps Target, Color Pick, and
    custom user intent editable.
    Picker data synchronizes video-slot lifecycle, generated video paths, and exact Asset ID-to-Image Name appearance-replacement Color Pick bindings.
    Native image rows may bind one or many supplied Targets, optional Image Sub Types, video addresses, and appearance markers.
    Every video row is independently usable in any slot. Video Sub Type, Keep Out, image-derived boundaries, and structured CONTROL_ONLY_BINDING lines add meaning when supplied; omitted fields remain optional and never require another source or companion.
    Media remains connected through external loaders.
    """

    # Partial native execution views may be constructed without __init__.
    # Normal nodes own these projections from construction, even before the
    # first SDK setter. No queued callback or live edge is serialized.
    @cached_property
    def _hmb_authoring_cache(self) -> _PromptAuthoring:
        return _PromptAuthoring()

    @cached_property
    def _hmb_sources_cache(self) -> _PromptSources:
        return _PromptSources()

    @cached_property
    def _hmb_publication_cache(self) -> _PromptPublication:
        return _PromptPublication()

    @cached_property
    def _hmb_delivery_cache(self) -> _PromptDelivery:
        return _PromptDelivery()

    _hmb_last_accepted_widget_state = _prompt_cache_field(lambda n: n._hmb_authoring_cache, "serialized")
    _hmb_last_accepted_widget_revisions = _prompt_cache_field(lambda n: n._hmb_authoring_cache, "revisions")
    _hmb_prompt_selector_projection = _prompt_cache_field(lambda n: n._hmb_authoring_cache, "selector")
    _hmb_prompt_view_catalog_keys = _prompt_cache_field(lambda n: n._hmb_authoring_cache, "catalog_keys")
    _hmb_last_accepted_manual_rebind_pending = _prompt_cache_field(lambda n: n._hmb_authoring_cache, "manual_rebind")
    _hmb_source_input_fingerprints = _prompt_cache_field(lambda n: n._hmb_authoring_cache, "fingerprints")

    _hmb_picker_connected = _prompt_cache_field(lambda n: n._hmb_sources_cache, "picker_connected")
    _hmb_image_asset_connected = _prompt_cache_field(lambda n: n._hmb_sources_cache, "asset_connected")
    _hmb_sound_connected = _prompt_cache_field(lambda n: n._hmb_sources_cache, "sound_connected")
    _hmb_connected_source_nodes = _prompt_cache_field(lambda n: n._hmb_sources_cache, "nodes")
    _hmb_media_preview_source_ports = _prompt_cache_field(lambda n: n._hmb_sources_cache, "ports")
    _hmb_registered_image_shot_source = _prompt_cache_field(lambda n: n._hmb_sources_cache, "registered_asset")
    _hmb_validated_route_content = _prompt_cache_field(lambda n: n._hmb_sources_cache, "validated")
    _hmb_verified_image_execution_key = _prompt_cache_field(lambda n: n._hmb_sources_cache, "execution_key")
    _hmb_dashboard_route_content = _prompt_cache_field(lambda n: n._hmb_sources_cache, "dashboard_routes")
    _hmb_restored_external_rows = _prompt_cache_field(lambda n: n._hmb_sources_cache, "restored_rows")
    _hmb_current_sound_snapshot = _prompt_cache_field(lambda n: n._hmb_sources_cache, "sound")
    _hmb_current_shot_images = _prompt_cache_field(lambda n: n._hmb_sources_cache, "images")
    _hmb_current_shot_videos = _prompt_cache_field(lambda n: n._hmb_sources_cache, "videos")

    _hmb_last_prompt_output = _prompt_cache_field(lambda n: n._hmb_publication_cache, "visible")
    _hmb_last_machine_prompt_output = _prompt_cache_field(lambda n: n._hmb_publication_cache, "machine")
    _hmb_last_prompt_semantic_fingerprint = _prompt_cache_field(lambda n: n._hmb_publication_cache, "fingerprint")
    _hmb_last_shot_context = _prompt_cache_field(lambda n: n._hmb_publication_cache, "shot_context")
    _hmb_prompt_snapshot_generation = _prompt_cache_field(lambda n: n._hmb_publication_cache, "generation")
    _hmb_prompt_shot_views = _prompt_cache_field(lambda n: n._hmb_publication_cache, "pages")
    _hmb_prompt_view_revision = _prompt_cache_field(lambda n: n._hmb_publication_cache, "page_revision")

    _hmb_sync_generation = _prompt_cache_field(lambda n: n._hmb_delivery_cache, "generation")
    _hmb_sync_queued_token = _prompt_cache_field(lambda n: n._hmb_delivery_cache, "token")
    _hmb_sync_queued_source_burst = _prompt_cache_field(lambda n: n._hmb_delivery_cache, "burst")
    _hmb_sync_publish_shot_media_pending = _prompt_cache_field(lambda n: n._hmb_delivery_cache, "publish_media")
    _hmb_initial_source_hydration_pending = _prompt_cache_field(lambda n: n._hmb_delivery_cache, "hydrating")
    _hmb_hydration_reconciling = _prompt_cache_field(lambda n: n._hmb_delivery_cache, "reconciling")
    _hmb_prompt_notification_generation = _prompt_cache_field(lambda n: n._hmb_delivery_cache, "notification")
    _hmb_prompt_sync_failure = _prompt_cache_field(lambda n: n._hmb_delivery_cache, "failure")

    def _new_shot_view(self):
        view = copy.copy(self)
        view._hmb_sources_cache = self._hmb_sources_cache.for_shot()
        view._hmb_publication_cache = _PromptPublication()
        view._hmb_delivery_cache = _PromptDelivery()
        view._hmb_authoring_cache = copy.copy(self._hmb_authoring_cache)
        view._hmb_authoring_cache.fingerprints = self._hmb_authoring_cache.fingerprints.copy()
        view._hmb_sync_lock = threading.RLock()
        view._hmb_agent_pair_local = threading.local()
        return view

    def __init__(self, **kwargs: Any):
        prepared_kwargs = dict(kwargs)
        prepared_metadata = _prompt_start_metadata(kwargs.get("metadata"))
        prepared_kwargs["metadata"] = prepared_metadata
        self._hmb_node_deleted = False
        self._hmb_delete_parent_called = False
        self._hmb_deletion_reconcile_called = False
        self._hmb_authoring_cache = _PromptAuthoring()
        self._hmb_sources_cache = _PromptSources()
        self._hmb_publication_cache = _PromptPublication()
        self._hmb_delivery_cache = _PromptDelivery()
        self._hmb_widget_write_in_progress = False
        self._hmb_restoring_widget_state = False
        # Publisher instance UUIDs and routing generations are intentionally
        # process-local. A saved Flow therefore contains valid media ownership
        # together with watermarks that cannot match the newly constructed
        # ImageAsset/VideoPicker instances. Arm one narrowly scoped rebase when
        # the host hydrates such a saved dashboard. The first successful exact
        # graph-source projection consumes it; all later live updates continue
        # to use strict monotonic validation.
        self._hmb_routing_hydration_rebase_pending = False
        self._hmb_routing_hydration_epoch_started = False
        # A saved Prompt can hydrate before its connected VideoPicker has
        # accepted the restored ImageAsset channel. That short window is not a
        # routing contract failure: preserve the saved loader projection and
        # let the identity-bound post-hydration reconcile retry it. Normal UI
        # Explicit execution still requires the exact Picker route.
        self._hmb_picker_route_hydration_pending = False
        self._hmb_prompt_pair_waiting_for_picker = False
        # A newly dragged Prompt should immediately adopt the ImageAsset's
        # active Shot and exact Picker snapshot. Serialized workflows disable
        # this one-shot path as soon as their initial widget state arrives, so
        # an intentionally saved unbound document stays unbound after reload.
        self._hmb_initial_shot_autoclaim_pending = True
        self._hmb_initial_shot_preferred_uuid = ""
        self._hmb_initial_shot_exact_refresh_pending = False
        # Normalize saved geometry before the SDK can publish the node, so an
        # old large/small shell does not flash before the dashboard is mounted.
        super().__init__(**prepared_kwargs)
        current_metadata = dict(prepared_metadata)
        current_metadata.update(getattr(self, "metadata", {}) or {})
        current_metadata["size"] = dict(prepared_metadata["size"])
        self.metadata = current_metadata
        self.category = "HMB_GP_Production"
        self.description = (
            "Author prompts for ImageAsset-managed Shots with optional video "
            "and sound. PROMPT_OUT supplies the verified Shot to HMBAgentLibrary."
        )
        self._hmb_ui_syncing = False
        # Prepared display pages are independent of execution snapshots.
        self._hmb_completed_prompt_shots = set()
        self._hmb_retired_shot_keys = set()
        self._hmb_agent_ack_documents = {}
        self._hmb_prompt_receivers = {}
        self._hmb_prompt_view_warmup_pending = False
        self._hmb_last_agent_context_pair: Dict[str, Any] = {}
        self._hmb_agent_pair_local = threading.local()
        self._hmb_shot_route_status: Dict[str, Any] = {}
        self._hmb_shared_routing_in_progress = False
        self._hmb_compact_route_syncing = False
        self._hmb_sync_lock = threading.RLock()
        self._hmb_output_side_effect_local = threading.local()
        self._hmb_compiled_prompt_pairs: Dict[str, Any] = {}
        self._hmb_compile_cache_epoch = 0
        self._hmb_pending_prompt_notification = None
        self._hmb_shot_media_notification_generation = 0
        self._hmb_pending_shot_media_notifications: Dict[
            str, tuple[int, List[str]]
        ] = {}
        try:
            size = {"width": PROMPT_START_WIDTH, "height": PROMPT_START_HEIGHT}
            self.ui_options = {**size, "default_width": PROMPT_START_WIDTH, "default_height": PROMPT_START_HEIGHT,
                "preferred_width": PROMPT_START_WIDTH, "preferred_height": PROMPT_START_HEIGHT,
                "initial_width": PROMPT_START_WIDTH, "initial_height": PROMPT_START_HEIGHT,
                "node_size": dict(size), "default_size": dict(size), "initial_size": dict(size),
                "min_width": 760, "min_height": PROMPT_MIN_HEIGHT, "resizable": True}
            startup_size = dict(prepared_metadata["size"])
            startup_width, startup_height = startup_size["width"], startup_size["height"]
            self.ui_options.update(width=startup_width, height=startup_height,
                preferred_width=startup_width, preferred_height=startup_height,
                initial_width=startup_width, initial_height=startup_height,
                node_size=dict(startup_size), initial_size=dict(startup_size),
                min_width=min(760, startup_width), min_height=min(PROMPT_MIN_HEIGHT, startup_height))
            self.width = startup_width
            self.height = startup_height
        except Exception as exc:
            _diagnostic_exception("Prompt node UI sizing failed", exc)

        _add_image_asset_input(self)
        _add_picker_input(self)
        _add_sound_input(self)
        _add_shot_asset_input(self)
        _add_shot_picker_input(self)
        self._ensure_prompt_output()
        add_group(self, "A_HMB_PROMPT_LIBRARY_DASHBOARD", "HMB_GP_Production", collapsed=False)
        if ParameterButton is not None:
            self.add_parameter(ParameterButton(name="hmb_prompt_flow_view", label="HMB Flow", icon="workflow",
                tooltip="현재 워크플로의 샷과 라이브러리 연결을 봅니다.", hide_label=True,
                serializable=False, on_click=self._open_flow_view))
        _add_widget_state_parameter(self)
        self._accept_widget_state_baseline(
            _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
        )
        self._ensure_prompt_output()
        try:
            self._sync_prompt_output_from_state()
        except Exception as exc:
            _diagnostic_exception("Initial PROMPT_OUT synchronization failed", exc)
        try:
            from _hmb_shot_routing import schedule_post_registration_reconcile

            schedule_post_registration_reconcile(self)
        except Exception as exc:
            _diagnostic_exception("Initial Shot routing schedule failed", exc)

    def _open_flow_view(self, _button, details):
        from griptape_nodes.exe_types.core_types import NodeMessageResult
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        from _hmb_flow_window import open_prompt_view
        from _hmb_shot_basket import BasketError

        try:
            open_prompt_view(GriptapeNodes.get_instance(), self)
        except BasketError as exc:
            return NodeMessageResult(success=False, details=str(exc), response=details, altered_workflow_state=False)
        except Exception as exc:
            _diagnostic_exception("Prompt Flow window failed", exc)
            return NodeMessageResult(success=False, details="현재 워크플로의 HMB Flow를 열 수 없습니다.",
                                     response=details, altered_workflow_state=False)
        return NodeMessageResult(success=True, details="HMB Flow 창을 열고 있습니다.",
                                 response=details, altered_workflow_state=False)

    @staticmethod
    def _state_has_persisted_shot_routing(value: Any) -> bool:
        state = value if isinstance(value, dict) else _parse_state(value)
        if not isinstance(state, dict) or not state:
            return False
        image_asset = state.get("image_asset")
        picker = state.get("picker")
        return bool(
            isinstance(image_asset, dict)
            and (
                _normalize_shot_catalog_routing(
                    image_asset.get("shot_catalog_routing")
                )
                or _normalize_shot_routing(image_asset.get("shot_routing"))
            )
            or isinstance(picker, dict)
            and _normalize_shot_routing(picker.get("shot_routing"))
        )

    def _arm_routing_hydration_rebase(self, value: Any) -> None:
        if bool(getattr(self, "_hmb_routing_hydration_epoch_started", False)):
            return
        state = value if isinstance(value, dict) else _parse_state(value)
        if not self._state_has_persisted_shot_routing(state):
            saved = state.get("shot_documents") if isinstance(state, dict) else None
            if not isinstance(saved, dict) or not any(self._state_has_persisted_shot_routing(document)
                    for document in saved.values()):
                return
        self._hmb_routing_hydration_epoch_started = True
        self._hmb_routing_hydration_rebase_pending = True
        self._register_hydrated_document_routes(value)

    def _register_hydrated_document_routes(self, value: Any) -> None:
        """Grant a saved document one source rebase in this hydration epoch.

        This seam is used only by initial hydration and verified migration,
        never by ordinary browser edits. Consumed entries retain their current
        watermarks so reading a dormant saved JSON copy cannot revive old proof.
        """
        state = value if isinstance(value, dict) else _parse_state(value)
        if not isinstance(state, dict):
            return
        ledger = getattr(self, "_hmb_hydrated_document_routes", None)
        if not isinstance(ledger, dict):
            ledger = {}
            self._hmb_hydrated_document_routes = ledger
        documents = [state]
        saved = state.get("shot_documents")
        for serialized in saved.values() if isinstance(saved, dict) else ():
            document = serialized if isinstance(serialized, dict) else _parse_state(serialized)
            if isinstance(document, dict):
                documents.append(document)
        for document in documents:
            key = _prompt_document_key(document.get("shot"))
            if key == "__unbound__":
                continue
            for kind, field in (("image_asset", "image_asset"), ("video_picker", "picker")):
                payload = document.get(field)
                if isinstance(payload, dict) and _normalize_shot_routing(payload.get("shot_routing")):
                    ledger.setdefault((key, kind), None)

    def _mark_deleted_document_source(self, source: Any, target_name: str) -> None:
        """Remember only an official deletion's exact previously connected owner."""
        kinds = {SHOT_ASSET_INPUT_PARAMETER_NAME: "image_asset", IMAGE_ASSET_INPUT_PARAMETER_NAME: "image_asset",
                 SHOT_PICKER_INPUT_PARAMETER_NAME: "video_picker"}
        kind = kinds.get(target_name)
        if not kind or getattr(source, "_hmb_node_deleted", False) is not True:
            return
        metadata = getattr(source, "metadata", {})
        expected = "HMBImageAssetLibrary" if kind == "image_asset" else "HMBVideoPickerLibrary"
        if not isinstance(metadata, dict) or metadata.get("library") != "HMB_GP_Production" or metadata.get("node_type") != expected:
            return
        owner = getattr(self, "_hmb_execution_registered_owner", self)
        pinned = getattr(owner, "_hmb_hydrated_document_sources", {}).get(kind)
        if pinned is not None and pinned is not source:
            return
        pending = getattr(owner, "_hmb_deleted_document_sources", None)
        if not isinstance(pending, dict):
            pending = {}
            owner._hmb_deleted_document_sources = pending
        pending[kind] = source
        if kind == "video_picker" and getattr(owner, "_hmb_connected_source_nodes", {}).get(target_name) is source:
            state = owner._current_state()
            picker = state.get("picker") if isinstance(state.get("picker"), dict) else {}
            uids = tuple(_clean_string(uid) for uid in picker.get("ordered_video_uids", []))
            key = _prompt_document_key(state.get("shot"))
            if key != "__unbound__" and uids and all(uids) and len(set(uids)) == len(uids):
                records = getattr(owner, "_hmb_deleted_picker_authoring", None)
                if not isinstance(records, dict):
                    records = {}
                    owner._hmb_deleted_picker_authoring = records
                existing = records.get(key)
                if not isinstance(existing, dict) or existing.get("source") is not source:
                    records[key] = {"source": source, "video_uids": uids,
                        "before": self._deleted_picker_authoring_snapshot(state), "after": None}

    @staticmethod
    def _deleted_picker_authoring_snapshot(state: Dict[str, Any]) -> Dict[str, Any]:
        snapshot = _manual_video_context_snapshot(state)
        for record in snapshot["images"]:
            index = record["index"]
            for field in _PROMPT_IMAGE_UI_FIELDS:
                record["fields"][field] = copy.deepcopy(state["images"][index].get(field))
        return snapshot

    def _remember_deleted_picker_projection(self, state: Dict[str, Any]) -> None:
        """Retain the first unavailable projection, never a later user edit."""
        owner = getattr(self, "_hmb_execution_registered_owner", self)
        if owner is not self:
            return
        sources = getattr(owner, "_hmb_connected_source_nodes", {})
        if sources.get(SHOT_PICKER_INPUT_PARAMETER_NAME) is not None or sources.get(PICKER_INPUT_PARAMETER_NAME) is not None:
            return
        records = getattr(owner, "_hmb_deleted_picker_authoring", {})
        record = records.get(_prompt_document_key(state.get("shot")))
        if isinstance(record, dict) and record.get("after") is None:
            record["after"] = self._deleted_picker_authoring_snapshot(state)

    def _restore_deleted_picker_authoring(self, state: Dict[str, Any], selected_uids: List[str],
        *, authored_snapshot: Dict[str, Any] | None = None) -> None:
        """Restore only exact UID bindings unchanged since an official deletion.

        The unavailable projection still clears media and dangling Color Picks.
        A live deselection creates no record, and foreign/new UID membership can
        never revive a saved address merely because its slot/name is reused.
        """
        owner = getattr(self, "_hmb_execution_registered_owner", self)
        records = getattr(owner, "_hmb_deleted_picker_authoring", {})
        key = _prompt_document_key(state.get("shot"))
        record = records.get(key)
        if not isinstance(record, dict):
            return
        expected = record.get("video_uids")
        if tuple(selected_uids) != expected:
            records.pop(key, None)
            return
        if isinstance(record.get("after"), dict):
            original, automatic = record["before"], record["after"]
            restored_change = False
            current = authored_snapshot or self._deleted_picker_authoring_snapshot(state)
            original_images = _manual_video_context_image_records(original)
            automatic_images = _manual_video_context_image_records(automatic)
            current_images = _manual_video_context_image_records(current)
            projected_images = _manual_video_context_image_records(self._deleted_picker_authoring_snapshot(state))
            for identity, automatic_row in automatic_images.items():
                # Recreated ImageAsset rows may not borrow an old image's input
                # through the same display name or row number.
                if identity[0] != "identity" or not str(identity[1]).startswith("uid:"):
                    continue
                original_row, current_row, projected_row = original_images.get(identity), current_images.get(identity), projected_images.get(identity)
                if not original_row or not current_row or not projected_row:
                    continue
                original_fields, automatic_fields, current_fields = original_row["fields"], automatic_row["fields"], current_row["fields"]
                target = state["images"][projected_row["index"]]
                for field in _PROMPT_IMAGE_UI_FIELDS:
                    if _mapping_entry_matches(original_fields, automatic_fields, field) and _mapping_entry_matches(current_fields, automatic_fields, field):
                        continue
                    chosen = original_fields if _mapping_entry_matches(current_fields, automatic_fields, field) else current_fields
                    restored_change = restored_change or not _mapping_entry_matches(target, chosen, field)
                    _replace_mapping_entry(target, chosen, field)
            for field in TEXT_FIELD_DEFAULTS:
                if field == "PRESERVED_TEXT":
                    continue
                original_text, automatic_text, current_text = original["text"], automatic["text"], current["text"]
                if _mapping_entry_matches(original_text, automatic_text, field) and _mapping_entry_matches(current_text, automatic_text, field):
                    continue
                chosen = original_text if _mapping_entry_matches(current_text, automatic_text, field) else current_text
                restored_change = restored_change or not _mapping_entry_matches(state["text"], chosen, field)
                _replace_mapping_entry(state["text"], chosen, field)
            if restored_change:
                # This is an authored-intent restoration, not a source-only
                # metadata echo. Advance its UI axis once so neither Python
                # nor a retained browser merges the former unavailable values
                # over this validated three-way result.
                state[UI_EDIT_REVISION_KEY] = min(MAX_SOURCE_SYNC_REVISION,
                    int(state.get(UI_EDIT_REVISION_KEY) or 0) + 1)
        # Execution snapshots are read-only views of this authored archive.
        # Only the canonical editor commit can finish its restoration.
        if owner is self:
            records.pop(key, None)

    def _retire_deleted_document_sources(self) -> None:
        """Release stale proof only after the deleted object is unregistered.

        Connection removal happens before SDK node deregistration. An ordinary
        edge swap to a second live publisher never grants a new source epoch.
        The next owner must still pass the same-flow physical-edge checks below.
        """
        owner = getattr(self, "_hmb_execution_registered_owner", self)
        pending = getattr(owner, "_hmb_deleted_document_sources", None)
        if not isinstance(pending, dict) or not pending:
            return
        try:
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
            manager = GriptapeNodes.NodeManager()
        except Exception:
            return
        for kind, source in tuple(pending.items()):
            if getattr(source, "_hmb_node_deleted", False) is not True:
                continue
            try:
                if manager.get_node_by_name(source.name) is source:
                    continue
            except ValueError:
                # The SDK raises ValueError for a missing node name. Confirm
                # absence through its independent public object registry too.
                try:
                    if GriptapeNodes.ObjectManager().attempt_get_object_by_name(source.name) is not None:
                        continue
                except Exception:
                    continue
            except Exception:
                continue
            pinned = getattr(owner, "_hmb_hydrated_document_sources", {})
            if pinned.get(kind) is not None and pinned[kind] is not source:
                pending.pop(kind, None)
                continue
            ledger = getattr(owner, "_hmb_hydrated_document_routes", None)
            if not isinstance(ledger, dict):
                ledger = {}
                owner._hmb_hydrated_document_routes = ledger
            state = owner._current_state()
            documents = [state]
            saved = state.get("shot_documents")
            for raw in saved.values() if isinstance(saved, dict) else ():
                document = raw if isinstance(raw, dict) else _parse_state(raw)
                if isinstance(document, dict):
                    documents.append(document)
            for document in documents:
                key = _prompt_document_key(document.get("shot"))
                field = "image_asset" if kind == "image_asset" else "picker"
                payload = document.get(field)
                if key != "__unbound__" and isinstance(payload, dict) and _normalize_shot_routing(payload.get("shot_routing")):
                    ledger[(key, kind)] = None
            for key in tuple(ledger):
                if isinstance(key, tuple) and len(key) == 2 and key[1] == kind:
                    ledger[key] = None
            pinned.pop(kind, None)
            pending.pop(kind, None)
            owner._hmb_document_source_epoch = int(getattr(owner, "_hmb_document_source_epoch", 0)) + 1

    def _validate_document_route_watermark(self, state: Dict[str, Any], *, kind: str,
        source: Any, snapshot: Dict[str, Any], previous: Any, label: str) -> None:
        self._retire_deleted_document_sources()
        owner = getattr(self, "_hmb_execution_registered_owner", self)
        ledger = getattr(owner, "_hmb_hydrated_document_routes", {})
        key = (_prompt_document_key(state.get("shot")), kind)
        pinned_sources = getattr(owner, "_hmb_hydrated_document_sources", {})
        if kind in pinned_sources and pinned_sources[kind] is not source:
            raise _ShotRoutingContractError(f"{label} duplicate/replaced publisher was rejected.")
        if key not in ledger:
            _assert_monotonic_shot_route(self._routing_watermark_for_validation(previous), snapshot, label=label)
            return
        # A fresh process may replace persisted publisher UUIDs, but only the
        # exact registered source on this Prompt's same-flow physical port can
        # establish the new epoch. It is then pinned for every dormant document.
        from _hmb_shot_routing import _same_flow_nodes
        flow_name, nodes = _same_flow_nodes(owner)
        if not flow_name:
            # Preserve the existing non-retained compatibility path. No new
            # per-document authority is consumed without real graph evidence.
            _assert_monotonic_shot_route(self._routing_watermark_for_validation(previous), snapshot, label=label)
            return
        from griptape_nodes.retained_mode.events.connection_events import ListConnectionsForNodeRequest, ListConnectionsForNodeResultSuccess
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        expected_type = "HMBImageAssetLibrary" if kind == "image_asset" else "HMBVideoPickerLibrary"
        metadata = getattr(source, "metadata", {})
        if (not any(node is source for node in nodes)
                or metadata.get("library") != "HMB_GP_Production" or metadata.get("node_type") != expected_type
                or GriptapeNodes.NodeManager().get_node_by_name(source.name) is not source):
            raise _ShotRoutingContractError(f"{label} hydration source is not the registered same-flow publisher.")
        result = GriptapeNodes.handle_request(ListConnectionsForNodeRequest(node_name=owner.name, broadcast_result=False))
        ports = ({SHOT_ASSET_INPUT_PARAMETER_NAME: "SHOT_ASSET_OUT", IMAGE_ASSET_INPUT_PARAMETER_NAME: "IMAGE_ASSET_OUT"}
            if kind == "image_asset" else {SHOT_PICKER_INPUT_PARAMETER_NAME: "SHOT_PICKER_OUT"})
        matching = [edge for edge in getattr(result, "incoming_connections", ())
            if getattr(edge, "target_parameter_name", "") in ports]
        if (not isinstance(result, ListConnectionsForNodeResultSuccess) or len(matching) != 1
                or matching[0].source_node_name != source.name
                or matching[0].source_parameter_name != ports[matching[0].target_parameter_name]):
            raise _ShotRoutingContractError(f"{label} hydration source has no unique physical connection.")
        shot = _normalize_shot_selection(state.get("shot"))
        target = next((row for row in snapshot["shots"] if row["shot_uuid"] == shot["shot_uuid"]), None)
        if (snapshot["channel_uuid"] != shot["channel_uuid"] or target is None
                or target["number"] != shot["number"] or target["name"] != shot["name"]):
            raise _ShotRoutingContractError(f"{label} hydration source does not own the exact Shot.")
        pinned = getattr(owner, "_hmb_hydrated_document_sources", None)
        if not isinstance(pinned, dict):
            pinned = {}
            owner._hmb_hydrated_document_sources = pinned
        if kind in pinned and pinned[kind] is not source:
            raise _ShotRoutingContractError(f"{label} duplicate/replaced publisher was rejected.")
        baseline = ledger[key]
        _assert_monotonic_shot_route(baseline or {}, snapshot, label=label)
        pinned[kind] = source
        ledger[key] = _routing_projection(snapshot, target["selected_source_uids"])

    def _routing_watermark_for_validation(self, value: Any) -> Any:
        if bool(getattr(self, "_hmb_routing_hydration_rebase_pending", False)):
            return {}
        return value

    def _consume_routing_hydration_rebase(self) -> None:
        self._hmb_routing_hydration_rebase_pending = False

    def _ensure_prompt_output(self) -> None:
        try:
            _add_image_asset_input(self)
        except Exception as exc:
            _diagnostic_exception("IMAGE_ASSET_IN parameter setup failed", exc)
        try:
            _add_picker_input(self)
        except Exception as exc:
            _diagnostic_exception("PICKER_IN parameter setup failed", exc)
        try:
            _add_sound_input(self)
        except Exception as exc:
            _diagnostic_exception("SOUND_IN parameter setup failed", exc)
        try:
            _add_shot_asset_input(self)
        except Exception as exc:
            _diagnostic_exception("SHOT_ASSET_IN parameter setup failed", exc)
        try:
            _add_shot_picker_input(self)
        except Exception as exc:
            _diagnostic_exception("SHOT_PICKER_IN parameter setup failed", exc)
        try:
            _add_prompt_output(self)
        except Exception as exc:
            _diagnostic_exception("PROMPT_OUT parameter setup failed", exc)
        for name in (
            SHOT_IMAGE_OUTPUT_PARAMETER_NAME,
            SHOT_VIDEO_OUTPUT_PARAMETER_NAME,
        ):
            try:
                _add_shot_media_output(self, name)
            except Exception as exc:
                _diagnostic_exception(f"{name} parameter setup failed", exc)

    def _registered_sound_source(self) -> Any:
        """Prove one retained physical edge; raw SOUND_IN is never authority."""
        owner = getattr(self, "_hmb_execution_registered_owner", self)
        known = getattr(owner, "_hmb_connected_source_nodes", {}).get(SOUND_INPUT_PARAMETER_NAME)
        possible = bool(known is not None or getattr(owner, "_hmb_sound_connected", False)
                        or _get_parameter_raw(owner, SOUND_INPUT_PARAMETER_NAME))
        if not possible:
            return None
        try:
            from griptape_nodes.retained_mode.engine import has_current_engine
            from griptape_nodes.retained_mode.events.connection_events import ListConnectionsForNodeRequest, ListConnectionsForNodeResultSuccess
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
            from _hmb_shot_routing import _same_flow_nodes
            if not has_current_engine():
                raise ValueError("Sound requires an existing retained host")
            if GriptapeNodes.NodeManager().get_node_by_name(owner.name) is not owner:
                raise ValueError("Prompt is not the registered owner")
            result = GriptapeNodes.handle_request(ListConnectionsForNodeRequest(node_name=owner.name, broadcast_result=False))
            if not isinstance(result, ListConnectionsForNodeResultSuccess):
                raise ValueError("Sound connection inspection failed")
            edges = [edge for edge in result.incoming_connections if edge.target_parameter_name == SOUND_INPUT_PARAMETER_NAME]
            if not edges:
                return None
            if len(edges) != 1 or edges[0].source_parameter_name not in {"SOUND_OUT", "SHOT_SOUND_OUT"}:
                raise ValueError("Sound requires one SOUND_OUT/SHOT_SOUND_OUT physical edge")
            source = GriptapeNodes.NodeManager().get_node_by_name(edges[0].source_node_name)
            source_file = Path(getattr(sys.modules.get(type(source).__module__), "__file__", "")).resolve()
            metadata = getattr(source, "metadata", {})
            flow, nodes = _same_flow_nodes(owner)
            if (source_file != (_THIS_DIR / "HMBSoundLibrary.py").resolve()
                    or type(source).__name__ != "HMBSoundLibrary"
                    or metadata.get("library") != WIDGET_LIBRARY_NAME
                    or metadata.get("node_type") != "HMBSoundLibrary"
                    or not flow or not any(node is source for node in nodes)
                    or bool(getattr(source, "_hmb_node_deleted", False))
                    or not callable(getattr(source, "_hmb_sound_snapshot_for", None))):
                raise ValueError("Connected source is not the live registered HMBSoundLibrary")
            if known is not None and known is not source:
                raise ValueError("Connected Sound publisher changed")
            return source
        except _hmb_sound.SoundError:
            raise
        except Exception as exc:
            raise _hmb_sound.SoundError("SOUND_CONNECTION_INVALID", "사운드 라이브러리의 실제 연결과 현재 노드를 확인하세요.") from exc

    def _hmb_preflight_sound_concat(self, source, channel_uuid, shot_uuid, tracks):
        """Read only this Shot's document. Sound owns the eventual atomic publish."""
        # Sound can already hold its lock. A concurrent Prompt refresh acquires
        # these in the opposite order, so never wait on it inside this check.
        if not self._hmb_sync_lock.acquire(blocking=False):
            raise _hmb_sound.SoundError("SOUND_PROMPT_BUSY", "Prompt 갱신이 끝난 뒤 음원을 다시 연결하세요.")
        try:
            if (self._hmb_node_deleted or self._hmb_manual_rebind_pending()
                    or self._registered_sound_source() is not source):
                raise _hmb_sound.SoundError("SOUND_CONNECTION_INVALID", "Prompt와 현재 사운드 라이브러리의 연결을 확인하세요.")
            scope = (channel_uuid, shot_uuid)
            if len(tracks) < 2 or any((row["channel_uuid"], row["shot_uuid"]) != scope for row in tracks):
                raise _hmb_sound.SoundError("SOUND_SHOT_MISMATCH", "동일한 샷에 연결된 음원을 선택하세요.")
            state = _normalize_state(self._current_state())
            if (state["shot"]["channel_uuid"], state["shot"]["shot_uuid"]) != scope:
                if not state.get("multi_shot_enabled"):
                    return None
                selected = next((row for row in _verified_prompt_shot_catalog(state)
                                 if (row["channel_uuid"], row["shot_uuid"]) == scope), None)
                if selected is None:
                    return None
                state = _select_prompt_shot_document(state, selected)
            return _sound_concat_controls(state, tracks)
        finally:
            self._hmb_sync_lock.release()

    def _sound_snapshot_for_state(self, state: Dict[str, Any]) -> Dict[str, Any]:
        source = self._registered_sound_source()
        if source is None:
            return {}
        shot = _normalize_shot_selection(state.get("shot"))
        raw_snapshot = source._hmb_sound_snapshot_for(channel_uuid=shot["channel_uuid"], shot_uuid=shot["shot_uuid"])
        if isinstance(raw_snapshot, dict) and not raw_snapshot:
            # A newly dragged, physically verified Sound Library has no
            # selected project yet. It remains an optional third source.
            self._hmb_connected_sound_snapshot = {}
            return {}
        snapshot = _hmb_sound.normalize_sound_snapshot(raw_snapshot)
        if not snapshot:
            raise _hmb_sound.SoundError("SOUND_SNAPSHOT_INVALID", "연결된 사운드 라이브러리의 프로젝트를 선택하세요.")
        if snapshot.get("preparing") is True:
            raise _hmb_sound.SoundPreparingError()
        if snapshot.get("preparation_error"):
            raise _hmb_sound.SoundError("SOUND_PREPARATION_FAILED", "선택한 사운드 준비에 실패했습니다. 음원 연결을 확인하고 다시 선택하세요.")
        self._hmb_connected_sound_snapshot = copy.deepcopy(snapshot)
        project = state.get("image_asset", {}).get("project_id", "")
        if project and snapshot["project_id"].casefold() != project.casefold():
            raise _hmb_sound.SoundError("SOUND_PROJECT_MISMATCH", "현재 샷과 같은 프로젝트의 사운드를 연결하세요.")
        if snapshot["channel_uuid"] != shot["channel_uuid"]:
            raise _hmb_sound.SoundError("SOUND_SHOT_MISMATCH", "사운드 라이브러리와 Prompt의 샷 채널을 확인하세요.")
        overlays = _normalize_sound_overlays(state.get("sound_overlays"))
        selected_tracks = []
        for row in snapshot["tracks"]:
            if row["channel_uuid"] == shot["channel_uuid"] and row["shot_uuid"] == shot["shot_uuid"]:
                overlay = overlays.get(row["instance_id"], {})
                row.update(copy.deepcopy(overlay))
                if _sound_range_mode(overlay, row):
                    row["target"] = ""  # A saved track-level speaker applies only outside range mode.
                if row.pop("range_enabled", None) is False or row.get("ranges") == []:
                    row.pop("ranges", None)
                    row.update(start_seconds=0, in_seconds=0, out_seconds=None)
                row["enabled"] = _prompt_audio_sub_type(row) == "Apply"
                selected_tracks.append(row)
        _, common_prompt = _common_sound_prompt(state, selected_tracks)
        _apply_sound_range_cues(snapshot, shot, selected_tracks, common_prompt)
        return _hmb_sound.normalize_sound_snapshot(snapshot, for_execution=True)

    def _apply_sound_source(self, state: Dict[str, Any]) -> Dict[str, Any]:
        snapshot = self._sound_snapshot_for_state(state)
        self._hmb_current_sound_snapshot = copy.deepcopy(snapshot)
        state["sound_sources"] = []
        state["sound_connection"] = {}
        if snapshot:
            shot = _normalize_shot_selection(state.get("shot"))
            overlays = _normalize_sound_overlays(state.get("sound_overlays"))
            # Use the shared public formatter; even disabled rows remain
            # editable, while the model-bound formatter skips them below.
            rows = [row for row in snapshot["tracks"] if row["channel_uuid"] == shot["channel_uuid"] and row["shot_uuid"] == shot["shot_uuid"]]
            # The editor serializes the first 64 overlays. Reserve an entry
            # for each current row (including a newly joined WAV), evicting
            # only the minimum number of retired IDs in this document.
            overflow = len(overlays.keys() | {row["instance_id"] for row in rows}) - _hmb_sound.MAX_TRACKS
            if overflow > 0:
                live = {row["instance_id"] for row in snapshot["tracks"]}
                retired = [key for key in overlays if key not in live]
                for key in retired[:overflow]:
                    del overlays[key]
                state["sound_overlays"] = overlays
            enabled_rows = [row for row in rows if row["enabled"]]
            canonical = _hmb_sound.public_sound_directions(snapshot, channel_uuid=shot["channel_uuid"], shot_uuid=shot["shot_uuid"])
            by_instance = {row["instance_id"]: direction for row, direction in zip(enabled_rows, canonical)}
            for row in rows:
                if row["enabled"]:
                    direction = copy.deepcopy(by_instance[row["instance_id"]])
                else:
                    preview = dict(snapshot, tracks=[dict(row, enabled=True)])
                    direction = _hmb_sound.public_sound_directions(preview, channel_uuid=shot["channel_uuid"], shot_uuid=shot["shot_uuid"])[0]
                    direction["audio"] = ""  # Disabled cards never claim a model slot.
                for view_clip, saved_clip in zip(direction.get("ranges", []), row.get("ranges", [])):
                    for key in ("speaker_bindings", "speaker_binding", "prompt"):
                        if key in saved_clip:
                            view_clip[key] = copy.deepcopy(saved_clip[key])
                direction.update(instance_id=row["instance_id"],
                    source_uid=row["source_uid"], enabled=row["enabled"], duration_seconds=row["duration_seconds"],
                    audio_sub_type=_prompt_audio_sub_type({**row, **overlays.get(row["instance_id"], {})}))
                state["sound_sources"].append(direction)
            state["sound_connection"] = {"enabled": True, "project_id": snapshot["project_id"], "revision": snapshot["revision"]}
        return state

    def _hmb_sound_snapshot_for(self, channel_uuid: Any = "", shot_uuid: Any = "") -> Dict[str, Any]:
        with self._hmb_sync_lock:
            state = self._current_state()
            if channel_uuid or shot_uuid:
                if self._hmb_node_deleted or self._hmb_manual_rebind_pending():
                    raise RuntimeError("The requested Prompt Shot is no longer bound.")
                state = _prompt_shot_sound_input(state, channel_uuid, shot_uuid)
            else:
                state = _normalize_state(state)
            return copy.deepcopy(self._sound_snapshot_for_state(state))

    def _hmb_agent_sound_snapshot(self, expected_machine: Any) -> Dict[str, Any]:
        with self._hmb_sync_lock:
            if self._registered_sound_source() is None:
                return {}
            incoming = str(getattr(expected_machine, "value", expected_machine) or "")
            _state, _visible, machine, _fingerprint = self._compile_current_prompt_pair(refresh_sources=False)
            if incoming.rstrip("\r\n") != machine.rstrip("\r\n"):
                raise _hmb_sound.SoundError("SOUND_PROMPT_PAIR_CHANGED", "사운드 방향과 Prompt가 변경되었습니다. 현재 샷을 다시 실행하세요.")
            return copy.deepcopy(getattr(self, "_hmb_current_sound_snapshot", {}))

    def _hmb_hydrate_sound_source(self, source: Any) -> None:
        # The routing helper invokes this after establishing the physical edge.
        self._hmb_connected_source_nodes[SOUND_INPUT_PARAMETER_NAME] = source
        self._hmb_sound_connected = True
        self._registered_sound_source()
        self._schedule_prompt_sync(source_burst=True)

    def _hmb_refresh_media_preview_sources(self) -> None:
        """Expose live physical input identities only to the editor widget."""
        element = _get_parameter_obj(self, WIDGET_PARAMETER_NAME)
        if element is None:
            return
        ports = getattr(self, "_hmb_media_preview_source_ports", {})
        sources = getattr(self, "_hmb_connected_source_nodes", {})
        identities = {}
        for kind, target, output, routed_input, attr in (
            ("picker", PICKER_INPUT_PARAMETER_NAME, "PICKER_OUT", SHOT_PICKER_INPUT_PARAMETER_NAME, "_hmb_picker_publisher_uuid"),
            ("image_asset", IMAGE_ASSET_INPUT_PARAMETER_NAME, "IMAGE_ASSET_OUT", SHOT_ASSET_INPUT_PARAMETER_NAME, "_hmb_widget_runtime_lease"),
        ):
            source = sources.get(target)
            if routed_input in ports or ports.get(target) != output or getattr(source, "_hmb_node_deleted", False):
                continue
            identity = getattr(source, attr, "")
            if identity:
                identities[kind] = identity
        authored_options = getattr(element, "authored_ui_options", None)
        options = dict((authored_options() if callable(authored_options) else getattr(element, "ui_options", {})) or {})
        if options.get("media_preview_sources", {}) == identities:
            return
        if identities:
            options["media_preview_sources"] = identities
        else:
            options.pop("media_preview_sources", None)
        element.ui_options = options

    def _hmb_restore_current_ui(self) -> None:
        """Rebuild the Prompt view without changing its document, graph or node lock."""
        if getattr(self, "_hmb_node_deleted", False):
            return
        element = _get_parameter_obj(self, WIDGET_PARAMETER_NAME)
        if element is None:
            raise RuntimeError("구형 프롬프트 화면을 복원할 수 없습니다. 원본을 보관하고 새 HMBPrompt 노드로 교체하세요.")
        getter = getattr(element, "authored_ui_options", None)
        options = dict((getter() if callable(getter) else element.ui_options) or {})
        # Keep user-resized dimensions. Widget and library are SDK trait-owned.
        current = _prompt_widget_ui_options()
        restored = {**current, **options}
        for key in ("is_full_width", "resizable", "compact"):
            restored[key] = current[key]
        if restored != options:
            element.ui_options = restored
        self._hmb_shot_edit_locks_changed(restoring=True)
        self._hmb_refresh_media_preview_sources()

    def _hmb_shot_edit_locks_changed(self, *, restoring: bool = False) -> None:
        """Editor presentation only. Runtime locks never enter saved Shot documents."""
        from _hmb_shot_routing import publish_source_widget_view, shot_edit_locks
        element = _get_parameter_obj(self, WIDGET_PARAMETER_NAME)
        if element is None:
            return
        getter = getattr(element, "authored_ui_options", None)
        options = dict((getter() if callable(getter) else element.ui_options) or {})
        values = {"shot_edit_locks": shot_edit_locks(self, prompt_document=True),
                  "completed_prompt_shots": sorted(getattr(self, "_hmb_completed_prompt_shots", ()))}
        # A saved editor can replay its old ui_options after this instance
        # already sent a lock. Reassert the registered flow's state once, above
        # both revisions, even when the replay itself contains an empty list.
        saved = max(0, _strict_int(options.get("shot_status_revision")) or 0)
        live = getattr(self, "_hmb_shot_status_revision", 0)
        if (saved < live or (restoring and saved > live)
                or any(options.get(key, []) != value for key, value in values.items())):
            values["shot_status_revision"] = max(saved, live) + 1
            self._hmb_shot_status_revision = values["shot_status_revision"]
            element.ui_options = {**options, **values}
            # The pinned editor updates mounted widgets on value changes, but a
            # ui_options-only transition does not reach their update callback.
            # Include the current document for a first mount during a render.
            # This is a view event only, never an authored parameter change.
            if getattr(self, "workflow", None):
                raw = _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
                if isinstance(raw, dict):
                    raw = json.dumps(raw, ensure_ascii=False, separators=(",", ":"))
                if isinstance(raw, str) and raw.lstrip().startswith("{"):
                    header = json.dumps(values, ensure_ascii=False, separators=(",", ":"))
                    wire = '{"schema":"hmb-prompt-shot-status","status":' + header + ',"document":' + raw + '}'
                    publish_source_widget_view(self, WIDGET_PARAMETER_NAME, wire)

    def _hmb_check_locked_prompt_documents(self, value):
        from _hmb_shot_routing import shot_edit_locks, assert_shot_editable
        locks = shot_edit_locks(self, prompt_document=True)
        if not locks:
            return
        before = _parse_state(getattr(self, "_hmb_last_accepted_widget_state", "")) or self._current_state()
        incoming = value if isinstance(value, dict) else _parse_state(value)
        documents = incoming.get("shot_documents") or {}
        active = _prompt_document_key(incoming.get("shot"))
        for lock in locks:
            key = _prompt_document_key(lock)
            if key != active and key not in documents:
                continue
            saved_before = (before.get("shot_documents") or {}).get(key)
            archived = documents.get(key)
            if key != active and archived == saved_before:
                continue
            # Switching pages archives the outgoing editor with fresh clocks.
            # Compare authored fields, including a changed locked sibling.
            expected = _select_prompt_shot_document(copy.deepcopy(before), lock)
            for item in (incoming if key == active else None, archived if archived != saved_before else None):
                if item is None:
                    continue
                actual = item if isinstance(item, dict) else _parse_state(item)
                if (_prompt_document_intent_fingerprint(actual) != _prompt_document_intent_fingerprint(expected)
                        or actual.get("image_link_notices", []) != expected.get("image_link_notices", [])):
                    assert_shot_editable(self, lock["channel_uuid"], lock["shot_uuid"])

    def _hmb_set_prompt_completion(self, keys, completed):
        if not completed:
            for key in keys:
                getattr(self, "_hmb_agent_ack_documents", {}).pop(key, None)
                getattr(self, "_hmb_prompt_receivers", {}).pop(key, None)
        observed = getattr(self, "_hmb_completed_prompt_shots", None)
        if observed is None:
            return
        changed = (set(keys) - observed) if completed else observed.intersection(keys)
        if changed:
            if completed:
                observed.update(changed)
            else:
                observed.difference_update(changed)
            self._hmb_shot_edit_locks_changed()

    def _reconcile_connected_source_inputs_from_graph(self) -> bool:
        """Refresh source inputs from their actual connected output caches.

        Saved workflows create edges before hydrating output values, and
        ``initial_setup`` deliberately skips normal value propagation.  The
        separately serialized target input may therefore be stale.  Inspecting
        the real incoming edges at the end of Prompt state hydration makes the
        connected source authoritative without accepting or repairing a stale
        target-side payload.
        """

        self._hmb_registered_image_shot_source = None
        from _hmb_connection_management import target_has_suspended_role
        if target_has_suspended_role(self):
            # Managed detach retains authored source inputs across cold replay.
            # Execution is separately fenced by the native request guard.
            return True

        try:
            from griptape_nodes.retained_mode.events.connection_events import (  # type: ignore
                ListConnectionsForNodeRequest,
                ListConnectionsForNodeResultSuccess,
            )
            from griptape_nodes.retained_mode.griptape_nodes import (  # type: ignore
                GriptapeNodes,
            )
        except Exception:
            return False

        node_name = _clean_string(getattr(self, "name", ""))
        if not node_name:
            return False
        try:
            registered_node = GriptapeNodes.NodeManager().get_node_by_name(
                node_name
            )
        except Exception:
            return False
        if registered_node is not self:
            return False
        request_handler = getattr(GriptapeNodes, "handle_request", None)
        if not callable(request_handler):
            return False
        try:
            result = request_handler(
                ListConnectionsForNodeRequest(
                    node_name=node_name,
                    broadcast_result=False,
                    failure_log_level=logging.DEBUG,
                )
            )
        except Exception:
            return False
        if not isinstance(result, ListConnectionsForNodeResultSuccess):
            return False

        source_targets = {
            SOUND_INPUT_PARAMETER_NAME,
            PICKER_INPUT_PARAMETER_NAME,
            IMAGE_ASSET_INPUT_PARAMETER_NAME,
            SHOT_ASSET_INPUT_PARAMETER_NAME,
            SHOT_PICKER_INPUT_PARAMETER_NAME,
        }
        incoming_groups: Dict[str, List[Any]] = {
            name: [] for name in source_targets
        }
        for connection in result.incoming_connections:
            target_name = _clean_string(
                getattr(connection, "target_parameter_name", "")
            )
            if target_name in incoming_groups:
                incoming_groups[target_name].append(connection)
        duplicated = [
            name for name, connections in incoming_groups.items()
            if len(connections) > 1
        ]
        if duplicated:
            raise _ShotRoutingContractError(
                "Duplicate shot/source publisher connection: "
                + ", ".join(sorted(duplicated))
            )
        incoming_by_target = {
            name: connections[0]
            for name, connections in incoming_groups.items()
            if connections
        }
        self._hmb_picker_connected = PICKER_INPUT_PARAMETER_NAME in incoming_by_target
        self._hmb_image_asset_connected = (
            IMAGE_ASSET_INPUT_PARAMETER_NAME in incoming_by_target
            or SHOT_ASSET_INPUT_PARAMETER_NAME in incoming_by_target
        )
        self._hmb_sound_connected = SOUND_INPUT_PARAMETER_NAME in incoming_by_target
        self._hmb_connected_source_nodes = {}
        image_ports = {
            SHOT_ASSET_INPUT_PARAMETER_NAME: "SHOT_ASSET_OUT",
            IMAGE_ASSET_INPUT_PARAMETER_NAME: "IMAGE_ASSET_OUT",
        }
        image_routes = [edge for port, edge in incoming_by_target.items() if port in image_ports]
        if image_routes:
            from _hmb_shot_routing import _same_flow_nodes
            _, registered = _same_flow_nodes(self)
            source_name = image_routes[0].source_node_name
            source = next((item for item in registered if getattr(item, "name", None) == source_name), None)
            metadata = getattr(source, "metadata", {})
            if (source is not None and isinstance(metadata, dict)
                    and metadata.get("library") == "HMB_GP_Production"
                    and metadata.get("node_type") == "HMBImageAssetLibrary"
                    and GriptapeNodes.NodeManager().get_node_by_name(source_name) is source
                    and all(edge.source_node_name == source_name
                            and edge.source_parameter_name == image_ports[edge.target_parameter_name]
                            for edge in image_routes)):
                self._hmb_registered_image_shot_source = source
        sentinel = object()
        parent_setter = getattr(super(), "set_parameter_value", None)
        if not callable(parent_setter):
            return True
        # Once graph inspection succeeds, a missing edge is authoritative too.
        # Saved target-side input values are merely connection transport caches;
        # retaining one after its edge is absent can make ``or payload`` below
        # resurrect a disconnected Picker/ImageAsset during hydration.
        for target_name in source_targets - incoming_by_target.keys():
            empty_value: Any = (
                {} if target_name in {SHOT_PICKER_INPUT_PARAMETER_NAME, SOUND_INPUT_PARAMETER_NAME} else ""
            )
            if _source_transport_values_equal(
                target_name,
                _get_parameter_raw(self, target_name),
                empty_value,
            ):
                continue
            if ParameterMode is None:
                parent_setter(target_name, empty_value)
            else:
                parent_setter(target_name, empty_value, initial_setup=True)
        for target_name, connection in incoming_by_target.items():
            source_node_name = _clean_string(
                getattr(connection, "source_node_name", "")
            )
            source_parameter_name = _clean_string(
                getattr(connection, "source_parameter_name", "")
            )
            if not source_node_name or not source_parameter_name:
                continue
            try:
                source_node = GriptapeNodes.NodeManager().get_node_by_name(
                    source_node_name
                )
            except Exception:
                continue
            self._hmb_connected_source_nodes[target_name] = source_node
            value: Any = sentinel
            output_values = getattr(source_node, "parameter_output_values", {})
            if source_parameter_name in output_values:
                value = output_values[source_parameter_name]
            else:
                parameter_values = getattr(source_node, "parameter_values", {})
                if source_parameter_name in parameter_values:
                    value = parameter_values[source_parameter_name]
                else:
                    try:
                        value = source_node.get_parameter_value(
                            source_parameter_name
                        )
                    except Exception:
                        value = sentinel
            if value is sentinel:
                continue
            if _source_transport_values_equal(
                target_name,
                _get_parameter_raw(self, target_name),
                value,
            ):
                continue
            if ParameterMode is None:
                parent_setter(target_name, value)
            else:
                # Bypass this class's hydration reconciliation and all normal
                # before/after hooks while retaining parameter conversion.
                parent_setter(target_name, value, initial_setup=True)
        self._hmb_media_preview_source_ports = {
            target: edge.source_parameter_name for target, edge in incoming_by_target.items()
        }
        self._hmb_refresh_media_preview_sources()
        return True

    def _apply_exact_shot_routes(
        self,
        state: Dict[str, Any],
        *,
        image_source_node: Any = None,
        picker_source_node: Any = None,
        allow_picker_hydration_pending: bool = False,
        already_normalized: bool = False,
        show_unavailable_images: bool = False,
    ) -> tuple[Dict[str, Any], List[str], List[str], bool, bool]:
        """Project one graph-owned shot generation onto Prompt state/media."""

        if self._hmb_manual_rebind_pending():
            raise _ShotRoutingContractError("Legacy Prompt requires an explicit Shot rebind before execution.")

        self._hmb_picker_route_hydration_pending = False
        self._hmb_validated_route_content = {}
        self._hmb_verified_image_execution_key = ""
        normalized = state if already_normalized else _normalize_state(state)
        sources = getattr(self, "_hmb_connected_source_nodes", {})
        legacy_image_source_selected = False
        if image_source_node is None and isinstance(sources, dict):
            compact_image_source = sources.get(SHOT_ASSET_INPUT_PARAMETER_NAME)
            legacy_image_source = sources.get(IMAGE_ASSET_INPUT_PARAMETER_NAME)
            if (
                compact_image_source is not None
                and legacy_image_source is not None
                and compact_image_source is not legacy_image_source
            ):
                raise _ShotRoutingContractError(
                    "Duplicate ImageAsset shot publishers are connected."
                )
            # New automatic routing uses only the compact dependency. A saved
            # legacy IMAGE_ASSET_IN edge remains a supported exact-source
            # fallback, but its serialized rich payload is never preferred.
            image_source_node = compact_image_source or legacy_image_source
            legacy_image_source_selected = bool(
                compact_image_source is None and legacy_image_source is not None
            )
        if picker_source_node is None and isinstance(sources, dict):
            picker_source_node = sources.get(SHOT_PICKER_INPUT_PARAMETER_NAME)

        current_shot = _normalize_shot_selection(normalized.get("shot"))
        # IMAGE_ASSET_IN predates Shot routing and intentionally accepts any
        # third-party source.  Keep that legacy wildcard contract while Shot
        # mode is disabled; only a compact SHOT_ASSET_IN edge or an explicitly
        # persisted Shot identity may require the private exact-snapshot API.
        if legacy_image_source_selected and not (
            current_shot["channel_uuid"] and current_shot["shot_uuid"]
        ):
            image_source_node = None
        expected_channel = current_shot["channel_uuid"]
        image_media: List[str] = []
        video_media: List[str] = []
        image_exact = False
        picker_exact = False

        image_api = getattr(
            image_source_node, "_hmb_shot_routing_snapshot", None
        )
        image_target_api = getattr(image_source_node, "_hmb_shot_routing_snapshot_for", None)
        image_catalog_api = getattr(image_source_node, "_hmb_shot_routing_catalog", None)
        compact_catalog = None
        if image_source_node is not None and not callable(image_api):
            raise _ShotRoutingContractError(
                "Connected ImageAsset publisher has no exact Shot snapshot API."
            )
        if callable(image_api):
            image_exact = True
            if callable(image_target_api) and callable(image_catalog_api) and current_shot["shot_uuid"]:
                compact_catalog = _validate_shot_routing_catalog(image_catalog_api(),
                    expected_channel_uuid=expected_channel)
            image_targeted = bool(compact_catalog and any(
                row["shot_uuid"] == current_shot["shot_uuid"] for row in compact_catalog["shots"]))
            from _hmb_shot_routing import ShotImageUnavailable

            try:
                stored_notices = None
                read_with_notices = getattr(image_source_node, "_hmb_prompt_snapshot_and_link_notices", None)
                if image_targeted and callable(read_with_notices):
                    raw_snapshot, stored_notices = read_with_notices(channel_uuid=expected_channel, shot_uuid=current_shot["shot_uuid"])
                else:
                    raw_snapshot = (image_target_api(channel_uuid=expected_channel, shot_uuid=current_shot["shot_uuid"])
                        if image_targeted else image_api(expected_channel_uuid=expected_channel))
            except ShotImageUnavailable as error:
                if not show_unavailable_images:
                    raise _ShotRoutingContractError(str(error)) from error
                project_history = getattr(image_source_node, "_hmb_shot_link_notice_projection", None)
                if image_targeted and callable(project_history):
                    shot_id = current_shot["shot_uuid"]
                    history = project_history(expected_channel, {shot_id})
                    if shot_id in history:
                        normalized["image_link_notices"] = _image_link_notices(history[shot_id])
                restored, _retired = _restore_external_macro_row_authoring(normalized, {
                    "ordered_assets": [{"source_uid": uid, "metadata": {"source_kind": "user"}}
                                       for uid in error.source_paths if uid.startswith("import:")],
                    "media_by_source_uid": error.source_paths,
                }, current_shot, unavailable=True, workflow=getattr(image_source_node, "workflow", None))
                if restored and getattr(self, "_hmb_ui_syncing", False):
                    self._hmb_restored_external_rows = restored
                display = error.dashboard_selection
                if display is not None:
                    if (not image_targeted or display["channel_uuid"] != expected_channel
                            or display["shot_uuid"] != current_shot["shot_uuid"]
                            or display["publisher_instance_uuid"] != compact_catalog["publisher_instance_uuid"]):
                        raise _ShotRoutingContractError("Disconnected image rows belong to another Shot.") from error
                    rows = display["ordered_images"]
                    # One missing source must not reset the authored settings of
                    # another source whose identity was verified on reopen.
                    aliases = getattr(self, "_hmb_legacy_image_aliases", None)
                    if aliases:
                        _restore_shared_image_row_identity(
                            normalized, [_image_asset_row_uid(item) for item in rows], aliases
                        )
                    previous_missing = {_image_asset_row_uid(row): row for row in normalized["images"]
                                        if _image_asset_row_uid(row) in error.source_paths}
                    previous_binding = normalized["image_asset"]
                    verified = [row for row in rows if row.get("verified_asset")]
                    normalized = _apply_image_asset_payload(normalized, {
                        "schema": "hmb-image-asset-library-binding", "mode": "image_asset",
                        "project_id": display["project_id"], "project_uid": previous_binding.get("project_uid"),
                        "ordered_images": rows, "verified_assets": verified,
                    }, connected=True)
                    # A display-only pass must not replace the last complete
                    # route proof or discard authored options on a broken row.
                    for key in ("shot_catalog", "shot_catalog_routing", "shot_routing"):
                        normalized["image_asset"][key] = previous_binding.get(key)
                    for index, row in enumerate(normalized["images"]):
                        previous = previous_missing.get(_image_asset_row_uid(row))
                        if previous is not None:
                            normalized["images"][index] = dict(previous, slot=row["slot"],
                                asset_selection_order=row["asset_selection_order"])
                _project_unavailable_prompt_images(normalized, error.source_paths)
                if not any(row.get("asset_source_unavailable") for row in normalized["images"]):
                    raise _ShotRoutingContractError(str(error)) from error
                return normalized, [], [], True, False
            image_snapshot = _validate_shot_routing_snapshot(
                raw_snapshot,
                expected_channel_uuid=expected_channel,
                max_selected_sources=MAX_SHOT_IMAGES,
            )
            self._validate_document_route_watermark(normalized,
                kind="image_asset", source=image_source_node, snapshot=image_snapshot,
                previous=normalized.get("image_asset", {}).get("shot_routing")
                    if isinstance(normalized.get("image_asset"), dict) else {},
                label="ImageAsset shot routing",
            )
            self._hmb_validated_route_content["image_asset"] = (id(image_source_node),
                _canonical_sha256({key: value for key, value in image_snapshot.items()
                    if key not in ("generation", "metadata_sha256")}))
            if compact_catalog is None:
                compact_catalog = _compact_catalog_from_snapshot(image_snapshot)
            image_catalog_rows = (_shot_catalog_from_exact_snapshot(image_snapshot, compact_catalog,
                normalized.get("image_asset", {}).get("shot_catalog")) if image_targeted
                else _shot_catalog_from_snapshot(image_snapshot))
            selected_uuid_exists = any(
                item["shot_uuid"] == current_shot["shot_uuid"]
                for item in image_snapshot["shots"]
            )
            if normalized.get("multi_shot_enabled") and not selected_uuid_exists and image_snapshot["shots"]:
                first = {**image_snapshot["shots"][0], "channel_uuid": image_snapshot["channel_uuid"]}
                normalized = _select_prompt_shot_document(normalized, first)
                current_shot = _normalize_shot_selection(normalized.get("shot"))
                selected_uuid_exists = True
            if not (
                current_shot["channel_uuid"]
                and current_shot["shot_uuid"]
                and selected_uuid_exists
            ):
                # Keep unbound authoring available while the legacy selector
                # waits for an exact UUID from its connected ImageAsset.
                normalized = _apply_image_asset_payload(
                    normalized, {}, connected=False
                )
                normalized["shot"] = _normalize_shot_selection({})
                image_asset = (
                    normalized.get("image_asset")
                    if isinstance(normalized.get("image_asset"), dict)
                    else {}
                )
                image_asset["shot_catalog"] = (
                    self._hmb_available_prompt_shot_catalog(
                        image_catalog_rows,
                        current_shot,
                    )
                )
                image_asset["shot_catalog_routing"] = (
                    _catalog_routing_projection(compact_catalog)
                )
                image_asset["shot_routing"] = {}
                normalized["image_asset"] = image_asset
                current_shot = _normalize_shot_selection({})
                expected_channel = ""
            else:
                selected_shot = _select_routed_shot(
                    image_snapshot, current_shot
                )
                payload, image_media = _shot_image_payload_from_snapshot(
                    image_snapshot, selected_shot
                )
                normalized["shot"] = selected_shot
                aliases = getattr(self, "_hmb_legacy_image_aliases", None)
                if aliases:
                    _restore_shared_image_row_identity(normalized, selected_shot["selected_source_uids"], aliases)
                restored, retired = _restore_external_macro_row_authoring(
                    normalized, image_snapshot, selected_shot, workflow=getattr(image_source_node, "workflow", None))
                if restored and getattr(self, "_hmb_ui_syncing", False):
                    self._hmb_restored_external_rows = restored
                live_uids = set(selected_shot["selected_source_uids"])
                registered_imports = {item.get("import_source_uid") for item in payload["verified_assets"]}
                lost_uids = {_image_asset_row_uid(row) for row in normalized["images"] if row.get("asset_managed")}
                lost_uids.difference_update(live_uids, registered_imports, retired, {""})
                known_sources = getattr(image_source_node, "_hmb_prompt_known_image_sources", None)
                if lost_uids and callable(known_sources):
                    lost_uids.difference_update(known_sources(lost_uids))
                else:
                    lost_uids.clear()
                # This exact snapshot already verified every selected UID. Old
                # paths belong to the Shot's history, never its media order.
                legacy_notices = normalized.get("image_link_notices", [])
                if stored_notices is not None:
                    normalized["image_link_notices"] = _image_link_notices(stored_notices)
                _remember_image_link_notices(normalized, lost_uids)
                notices = normalized.get("image_link_notices", [])
                share = getattr(image_source_node, "_hmb_update_shot_link_notices", None)
                if image_targeted and callable(share) and notices and (
                    notices != (stored_notices or []) or (stored_notices is None and legacy_notices)
                ):
                    normalized["image_link_notices"] = share(expected_channel, selected_shot["shot_uuid"], additions=notices)
                _project_unavailable_prompt_images(normalized, {})
                normalized = _apply_image_asset_payload(
                    normalized, payload, connected=True
                )
                for row in normalized["images"]:
                    last_path = _prompt_image_display_path(image_snapshot["media_by_source_uid"].get(_image_asset_row_uid(row)))
                    if last_path:
                        row["asset_last_source_path"] = last_path
                projected_image_uids = [
                    _clean_string(
                        item.get("asset_source_uid") or item.get("source_uid")
                    )
                    for item in normalized.get("images", [])
                    if isinstance(item, dict)
                    and bool(item.get("asset_managed"))
                ]
                if projected_image_uids != selected_shot["selected_source_uids"]:
                    raise _ShotRoutingContractError(
                        "Prompt image rows do not match the active Shot media order."
                    )
                normalized["shot"] = selected_shot
                image_asset = (
                    normalized.get("image_asset")
                    if isinstance(normalized.get("image_asset"), dict)
                    else {}
                )
                image_asset["shot_catalog"] = (
                    self._hmb_available_prompt_shot_catalog(
                        image_catalog_rows,
                        current_shot,
                    )
                )
                image_asset["shot_catalog_routing"] = (
                    _catalog_routing_projection(compact_catalog)
                )
                image_asset["shot_routing"] = _routing_projection(
                    image_snapshot, selected_shot["selected_source_uids"]
                )
                normalized["image_asset"] = image_asset
                self._hmb_verified_image_execution_key = _prompt_document_key(selected_shot)
                current_shot = selected_shot
                expected_channel = selected_shot["channel_uuid"]

        picker_api = getattr(
            picker_source_node, "_hmb_shot_routing_snapshot", None
        )
        picker_target_api = getattr(
            picker_source_node, "_hmb_shot_routing_snapshot_for", None
        )
        if picker_source_node is not None and not callable(picker_api):
            raise _ShotRoutingContractError(
                "Connected VideoPicker publisher has no exact Shot snapshot API."
            )
        picker_subscription_api = getattr(
            picker_source_node, "_hmb_shot_channel_subscription", None
        )
        if callable(picker_api) and callable(picker_subscription_api):
            picker_subscription = picker_subscription_api()
            if (
                isinstance(picker_subscription, dict)
                and picker_subscription.get("participant_kind") == "video_picker"
                and not bool(picker_subscription.get("enabled"))
            ):
                if (
                    allow_picker_hydration_pending
                    and bool(expected_channel and current_shot["shot_uuid"])
                ):
                    # The durable per-Shot loader state belongs to Picker and
                    # must not be cleared merely because its channel/catalog is
                    # later in the host's deserialize stream.
                    self._hmb_picker_route_hydration_pending = True
                    return (
                        normalized,
                        image_media,
                        video_media,
                        image_exact,
                        False,
                    )
                # VideoPicker's independent Only mode is valid even while this
                # Prompt uses an ImageAsset Shot. A managed edge can survive
                # for one retained-mode callback during hydration/deletion;
                # do not ask that disabled Picker for remote Shot authority.
                picker_exact = True
                normalized = _apply_picker_payload(
                    normalized, {}, connected=False
                )
                picker_api = None
            elif (
                allow_picker_hydration_pending
                and isinstance(picker_subscription, dict)
                and picker_subscription.get("participant_kind")
                == "video_picker"
                and bool(expected_channel and current_shot["shot_uuid"])
                and _clean_string(
                    picker_subscription.get("channel_uuid")
                )
                != expected_channel
            ):
                self._hmb_picker_route_hydration_pending = True
                return (
                    normalized,
                    image_media,
                    video_media,
                    image_exact,
                    False,
                )
        if callable(picker_api):
            if not expected_channel or not current_shot["shot_uuid"]:
                # Picker may remain connected while Prompt runs independently.
                # It is another remote choice consumer and must not force Shot 1.
                picker_exact = True
                normalized = _apply_picker_payload(
                    normalized, {}, connected=False
                )
                normalized["shot"] = _normalize_shot_selection({})
                normalized = _normalize_state(normalized)
                return (
                    normalized,
                    image_media,
                    video_media,
                    image_exact,
                    picker_exact,
                )
            picker_exact = True
            restore_catalog = getattr(picker_source_node, "_hmb_restore_accepted_shot_catalog", None)
            if compact_catalog is not None and callable(restore_catalog):
                restore_catalog(compact_catalog)
            try:
                if callable(picker_target_api):
                    raw_picker_snapshot = picker_target_api(
                        channel_uuid=expected_channel,
                        shot_uuid=current_shot["shot_uuid"],
                    )
                else:
                    raw_picker_snapshot = picker_api(
                        expected_channel_uuid=expected_channel
                    )
            except ValueError as exc:
                transient_messages = {
                    "VideoPicker Shot channel is unavailable or does not match.",
                    "VideoPicker has no validated ImageAsset Shot catalog.",
                    "VideoPicker automatic Shot route is incomplete.",
                }
                if (
                    allow_picker_hydration_pending
                    and str(exc) in transient_messages
                ):
                    self._hmb_picker_route_hydration_pending = True
                    return (
                        normalized,
                        image_media,
                        video_media,
                        image_exact,
                        False,
                    )
                raise
            picker_snapshot = _validate_picker_shot_routing_snapshot(
                raw_picker_snapshot,
                expected_channel_uuid=expected_channel,
            )
            self._validate_document_route_watermark(normalized,
                kind="video_picker", source=picker_source_node, snapshot=picker_snapshot,
                previous=normalized.get("picker", {}).get("shot_routing")
                    if isinstance(normalized.get("picker"), dict) else {},
                label="VideoPicker shot routing",
            )
            self._hmb_validated_route_content["picker"] = (id(picker_source_node),
                _canonical_sha256({key: value for key, value in picker_snapshot.items()
                    if key not in ("generation", "metadata_sha256")}))
            picker_shot = next(
                (
                    item
                    for item in picker_snapshot["shots"]
                    if item["shot_uuid"] == current_shot["shot_uuid"]
                ),
                None,
            )
            if picker_shot is None:
                raise _ShotRoutingContractError(
                    "Picker routing does not contain the active Prompt shot."
                )
            if (
                int(picker_shot["number"]) != int(current_shot["number"])
                or picker_shot["name"] != current_shot["name"]
            ):
                raise _ShotRoutingContractError(
                    "Picker and ImageAsset shot metadata do not match."
                )
            owner = getattr(self, "_hmb_execution_registered_owner", self)
            retired_authoring = getattr(owner, "_hmb_deleted_picker_authoring", {})
            authored_snapshot = (self._deleted_picker_authoring_snapshot(normalized)
                if _prompt_document_key(normalized.get("shot")) in retired_authoring else None)
            normalized = _apply_picker_payload(
                normalized,
                copy.deepcopy(picker_shot["picker_payload"]),
                connected=True,
            )
            projected_video_uids = [
                _clean_string(uid)
                for uid in (
                    normalized.get("picker", {}).get("ordered_video_uids", [])
                    if isinstance(normalized.get("picker"), dict)
                    else []
                )
            ]
            if projected_video_uids != picker_shot["selected_source_uids"]:
                raise _ShotRoutingContractError(
                    "Prompt video rows do not match the active Shot media order."
                )
            self._restore_deleted_picker_authoring(
                normalized, picker_shot["selected_source_uids"], authored_snapshot=authored_snapshot
            )
            normalized["shot"] = current_shot
            picker_state = (
                normalized.get("picker")
                if isinstance(normalized.get("picker"), dict)
                else {}
            )
            picker_state["shot_catalog"] = (
                _shot_catalog_from_exact_snapshot(picker_snapshot, compact_catalog,
                    picker_state.get("shot_catalog"))
                if callable(picker_target_api) and compact_catalog is not None
                else _shot_catalog_from_snapshot(picker_snapshot)
            )
            picker_state["shot_routing"] = _routing_projection(
                picker_snapshot, picker_shot["selected_source_uids"]
            )
            normalized["picker"] = picker_state
            video_media = [
                picker_snapshot["media_by_source_uid"][uid]
                for uid in picker_shot["selected_source_uids"]
            ]

        normalized = self._apply_sound_source(_normalize_state(normalized))
        return (
            normalized,
            image_media,
            video_media,
            image_exact,
            picker_exact,
        )

    def _hmb_shot_channel_subscription(self) -> Dict[str, Any]:
        """Return the durable selector identity used by the edge helper."""

        shot = _normalize_shot_selection(self._hmb_prompt_selector_state().get("shot"))
        return {
            "schema": "hmb-shot-channel-subscription",
            "version": 1,
            "participant_kind": "prompt",
            "enabled": bool(shot["channel_uuid"] and shot["shot_uuid"] and not self._hmb_manual_rebind_pending()),
            "channel_uuid": shot["channel_uuid"],
            "shot_uuid": shot["shot_uuid"],
            "shot_number": shot["number"],
            "shot_name": shot["name"],
        }

    def _hmb_has_verified_execution_shot(self, state: Dict[str, Any]) -> bool:
        sources = self._hmb_connected_source_nodes
        source = sources.get(SHOT_ASSET_INPUT_PARAMETER_NAME) or sources.get(IMAGE_ASSET_INPUT_PARAMETER_NAME)
        if (source is None or source is not getattr(self, "_hmb_registered_image_shot_source", None)
                or getattr(source, "_hmb_node_deleted", False) is True):
            return False
        if getattr(self, "_hmb_validated_route_content", {}).get("image_asset", (None,))[0] != id(source):
            return False
        return _prompt_document_key(state.get("shot")) == getattr(self, "_hmb_verified_image_execution_key", "")

    def _hmb_clear_unbound_execution_outputs(self) -> None:
        previous = getattr(self, "_hmb_last_shot_context", {})
        key = _prompt_document_key(previous)
        if "/" in key:
            self._hmb_set_prompt_completion([key], False)
            self._hmb_invalidate_agent_stages([key])
        self._hmb_last_prompt_output = self._hmb_last_machine_prompt_output = None
        self._hmb_last_prompt_semantic_fingerprint = ""
        self._hmb_last_shot_context = self._hmb_last_agent_context_pair = {}
        self._hmb_agent_pair_local.pair = None
        self._hmb_current_shot_images = []
        self._hmb_current_shot_videos = []
        changed_media = []
        for output in (SHOT_IMAGE_OUTPUT_PARAMETER_NAME, SHOT_VIDEO_OUTPUT_PARAMETER_NAME):
            if self.parameter_output_values.get(output) != []:
                set_output(self, output, [])
                changed_media.append((output, []))
        _notify_prompt_shot_media_outputs(self, changed_media)
        if self.parameter_output_values.get("PROMPT_OUT") != "" or self._hmb_pending_prompt_notification:
            _stage_and_notify_prompt_output(self, "")

    def _hmb_shot_manager_enabled(self) -> bool:
        return self._hmb_prompt_selector_state().get("multi_shot_enabled") is True

    def _hmb_prompt_selector_state(self) -> Dict[str, Any]:
        """Reuse the accepted selector/catalog when its native value is current."""
        # Exact execution facades deliberately override their state reader for
        # a different Shot. Their registered owner's raw native value cannot
        # supply that facade's selector (nor a custom state-reader adapter's).
        if "_current_state" in vars(self):
            return self._current_state()
        cached = getattr(self, "_hmb_prompt_selector_projection", None)
        if isinstance(cached, tuple):
            raw = _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
            if isinstance(raw, str) and (raw == cached[0] or raw == cached[1]):
                return cached[2]
        return self._current_state()

    def _hmb_prompt_merge_snapshot(self) -> Dict[str, Any]:
        """Capture migration input without compiling or touching the graph."""
        with self._hmb_sync_lock:
            raw = _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
            state = _normalize_state(_parse_state(raw) or _default_widget_state())
            # The document writer replaces only the top-level shot_documents
            # map. Detach nested authoring once, with the returned snapshot.
            materialized = {**state, "multi_shot_enabled": True}
            _store_prompt_shot_document(materialized)
            return copy.deepcopy({"schema": "hmb-prompt-merge-snapshot", "version": 1,
                "node_name": self.name, "raw_widget": raw, "state": state,
                "state_sha256": _canonical_sha256(state),
                "materialized_documents": materialized["shot_documents"],
                "outputs": dict(getattr(self, "parameter_output_values", {}))})

    def _hmb_write_merged_prompt_state(self, raw: Any) -> None:
        previous = self._hmb_ui_syncing
        self._hmb_ui_syncing = True
        try:
            setter = getattr(super(), "set_parameter_value")
            if ParameterMode is None:
                setter(WIDGET_PARAMETER_NAME, raw)
            else:
                setter(WIDGET_PARAMETER_NAME, raw, initial_setup=True, emit_change=False, skip_before_value_set=True)
            self._accept_widget_state_baseline(raw)
        finally:
            self._hmb_ui_syncing = previous

    @staticmethod
    def _hmb_manual_rebind_authored(state: Dict[str, Any]) -> Dict[str, Any]:
        authored = {key: copy.deepcopy(state.get(key)) for key in
            ("images", "videos", "text", "sound_overlays", "sound_direction", "sound_prompt", "shot_documents", _SOURCE_INTENT_FALLBACKS_KEY)}
        # ``present`` is derived again when a formerly independent row gains
        # a Shot scope. It is not a user-authored value or rebind authority.
        for field in ("images", "videos"):
            for row in authored.get(field) or []:
                if isinstance(row, dict):
                    row.pop("present", None)
        return authored

    def _hmb_manual_rebind_pending(self) -> bool:
        if getattr(self, "_hmb_manual_rebind_committing", False):
            return False
        if isinstance(getattr(self, "_hmb_manual_rebind", None), dict):
            return True
        raw = _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
        baseline = getattr(self, "_hmb_last_accepted_widget_state", None)
        cached = getattr(self, "_hmb_last_accepted_manual_rebind_pending", None)
        if isinstance(raw, str) and raw == baseline and isinstance(cached, tuple) and cached[0] is baseline:
            return cached[1] is True
        return self._current_state().get("manual_rebind", {}).get("required") is True

    def _hmb_manual_rebind_state(self, state: Dict[str, Any]) -> None:
        raw = _json_dumps(state)
        self._hmb_write_merged_prompt_state(raw)
        publisher = getattr(self, "publish_update_to_parameter", None)
        if callable(publisher):
            try:
                publisher(WIDGET_PARAMETER_NAME, raw)
            except Exception as error:
                # The canonical state and controller token already own the
                # notice. A disconnected editor may retrieve it after reload;
                # a transient UI notification cannot strand that transaction.
                _diagnostic_exception("Manual Shot binding notice publication failed", error)

    @hmb_binding_mutation
    def _hmb_prepare_manual_rebind(self, catalog: Any, info: Any) -> bool:
        """Expose choices without assigning an ambiguous legacy editor's work."""
        with self._hmb_sync_lock:
            state = self._current_state()
            if self._hmb_node_deleted or state.get("multi_shot_enabled") is True:
                return False
            if isinstance(getattr(self, "_hmb_manual_rebind", None), dict):
                return True
            catalog = _validate_shot_routing_catalog(catalog)
            digest = _clean_string(info.get("expected_source_digest")) if isinstance(info, dict) else ""
            if digest != self._hmb_prompt_merge_snapshot()["state_sha256"]:
                return False
            self._hmb_manual_rebind = {"catalog": copy.deepcopy(catalog), "info": copy.deepcopy(info),
                "authored": self._hmb_manual_rebind_authored(state), "original_state": copy.deepcopy(state),
                "outputs": copy.deepcopy(dict(self.parameter_output_values))}
            self._hmb_initial_shot_autoclaim_pending = False
            self._hmb_initial_shot_preferred_uuid = ""
            self._hmb_sync_generation += 1
            self._hmb_sync_queued_token = None
            state["image_asset"]["shot_catalog"] = [{**row, "channel_uuid": catalog["channel_uuid"],
                "selected_source_uids": []} for row in catalog["shots"]]
            state["image_asset"]["shot_catalog_routing"] = _catalog_routing_projection(catalog)
            state["manual_rebind"] = {"required": True, "expected_source_digest": digest,
                "source_node_name": _clean_string(info.get("source_node_name"))[:256],
                "message": "기존 입력과 결과를 보존했습니다. 상단 샷 선택에서 연결할 샷을 직접 선택하세요."}
            state[SOURCE_SYNC_REVISION_KEY] = min(MAX_SOURCE_SYNC_REVISION,
                int(state.get(SOURCE_SYNC_REVISION_KEY) or 0) + 1)
            self._hmb_manual_rebind_state(state)
            return True

    def _hmb_apply_manual_rebind(self, value: Any) -> bool:
        """Consume one explicit legacy dropdown action; never a manager tab."""
        with self._hmb_sync_lock:
            return self._hmb_apply_manual_rebind_locked(value)

    def _hmb_apply_manual_rebind_locked(self, value: Any) -> bool:
        marker = getattr(self, "_hmb_manual_rebind", None)
        if not isinstance(marker, dict):
            return False
        state = self._current_state()
        incoming = value if isinstance(value, dict) else _parse_state(value)
        raw_notice = incoming.get("manual_rebind", {}) if isinstance(incoming, dict) else {}
        confirmation = raw_notice.get("confirmation") if isinstance(raw_notice, dict) else None
        runtime_fields = ("_hmb_last_prompt_output", "_hmb_last_machine_prompt_output",
            "_hmb_last_prompt_semantic_fingerprint", "_hmb_compile_cache_epoch", "_hmb_compiled_prompt_pairs",
            "_hmb_last_shot_context", "_hmb_last_agent_context_pair", "_hmb_current_shot_images",
            "_hmb_current_shot_videos", "_hmb_pending_prompt_notification", "_hmb_prompt_notification_generation",
            "_hmb_hydrated_document_sources", "_hmb_hydrated_document_routes")
        sentinel = object()
        saved_runtime = {name: getattr(self, name, sentinel) for name in runtime_fields}
        saved_outputs = dict(self.parameter_output_values)
        try:
            if state.get("multi_shot_enabled") is True or not isinstance(confirmation, dict):
                raise ValueError("상단 샷 선택에서 연결할 샷을 직접 선택하세요.")
            if raw_notice.get("expected_source_digest") != marker["info"]["expected_source_digest"]:
                raise ValueError("이전 화면의 재연결 요청은 적용하지 않았습니다. 현재 샷을 다시 선택하세요.")
            normalized = _normalize_state(incoming)
            if self._hmb_manual_rebind_authored(state) != marker["authored"]:
                raise ValueError("원본 입력이 변경되어 연결을 적용하지 않았습니다. 저장한 작업을 다시 확인하세요.")
            if self._hmb_manual_rebind_authored(normalized) != marker["authored"]:
                raise ValueError("재연결 요청에 다른 입력값이 포함되어 적용하지 않았습니다. 현재 샷을 다시 선택하세요.")
            requested = _normalize_shot_selection(normalized.get("shot"))
            if any(confirmation.get(key) != requested[key] for key in ("channel_uuid", "shot_uuid")):
                raise ValueError("재연결할 샷의 UUID가 일치하지 않습니다.")
            exact = next((row for row in marker["catalog"]["shots"]
                if row["shot_uuid"] == requested["shot_uuid"] and marker["catalog"]["channel_uuid"] == requested["channel_uuid"]), None)
            if exact is None:
                raise ValueError("선택한 샷이 현재 프로젝트에 없습니다.")
            key = _prompt_document_key(requested)
            if key in _normalize_prompt_shot_documents(state.get("shot_documents")) and key != _prompt_document_key(state.get("shot")):
                raise ValueError("선택한 샷에 기존 프롬프트가 있어 덮어쓰지 않았습니다.")
            from _hmb_workflow_migration import validate_manual_rebind, confirm_manual_rebind
            admitted = validate_manual_rebind(self, marker["info"]["expected_source_digest"],
                channel_uuid=requested["channel_uuid"], shot_uuid=requested["shot_uuid"])
            if not isinstance(admitted, dict) or admitted.get("ok") is not True:
                raise ValueError("현재 워크플로와 프로젝트 연결을 확인하지 못했습니다.")
            target = copy.deepcopy(state)
            target["shot"] = {**exact, "channel_uuid": requested["channel_uuid"], "selected_source_uids": []}
            target.pop("manual_rebind", None)
            target["image_asset"]["shot_routing"] = {}
            target["picker"]["shot_routing"] = {}
            target[UI_EDIT_REVISION_KEY] = max(int(state.get(UI_EDIT_REVISION_KEY) or 0),
                int(normalized.get(UI_EDIT_REVISION_KEY) or 0)) + 1
            self._hmb_manual_rebind_committing = True
            self._hmb_manual_rebind_state(target)
            self._hmb_compile_cache_epoch = int(getattr(self, "_hmb_compile_cache_epoch", 0)) + 1
            self._hmb_compiled_prompt_pairs = {}
            self._hmb_prompt_shot_views = {}
            self._hmb_last_prompt_output = self._hmb_last_machine_prompt_output = None
            self._hmb_last_prompt_semantic_fingerprint = ""
            self._hmb_last_shot_context = self._hmb_last_agent_context_pair = {}
            self._hmb_current_shot_images = self._hmb_current_shot_videos = []
            self._hmb_pending_prompt_notification = None
            self._hmb_hydrated_document_sources = {}
            self._hmb_hydrated_document_routes = {}
            for output, empty in (("PROMPT_OUT", ""), (SHOT_IMAGE_OUTPUT_PARAMETER_NAME, []), (SHOT_VIDEO_OUTPUT_PARAMETER_NAME, [])):
                set_output(self, output, empty)
            result = confirm_manual_rebind(self, marker["info"]["expected_source_digest"])
            if not isinstance(result, dict) or result.get("ok") is not True:
                raise ValueError("재연결 확인이 완료되지 않아 원본 입력으로 복원했습니다.")
            self._hmb_manual_rebind = None
            return True
        except Exception as error:
            self._hmb_manual_rebind_committing = False
            for name, previous in saved_runtime.items():
                if previous is sentinel:
                    self.__dict__.pop(name, None)
                else:
                    setattr(self, name, previous)
            self.parameter_output_values.clear()
            self.parameter_output_values.update(saved_outputs)
            state["manual_rebind"]["message"] = _clean_string(str(error))[:512]
            state["manual_rebind"].pop("confirmation", None)
            self._hmb_manual_rebind_state(state)
            return True
        finally:
            self._hmb_manual_rebind_committing = False

    def _hmb_import_prompt_documents(self, documents: Any, *, expected_state_sha256: str) -> Dict[str, Any]:
        """CAS-import authored documents; the caller owns graph migration."""
        with self._hmb_sync_lock:
            snapshot = self._hmb_prompt_merge_snapshot()
            if snapshot["state_sha256"] != expected_state_sha256:
                raise RuntimeError("Prompt changed during migration; original nodes are retained.")
            normalized = _normalize_prompt_shot_documents(documents)
            if not isinstance(documents, dict) or set(normalized) != set(documents):
                raise ValueError("Prompt migration documents are invalid.")
            merged = dict(snapshot["materialized_documents"])
            for key, serialized in normalized.items():
                document = _parse_state(serialized)
                if not document or _prompt_document_key(document.get("shot")) != key:
                    raise ValueError("Prompt migration document identity is invalid.")
                if key in merged and _prompt_document_intent_fingerprint(merged[key]) != _prompt_document_intent_fingerprint(document):
                    raise ValueError("Conflicting Prompt documents require an explicit authoring choice.")
                merged[key] = serialized
            state = copy.deepcopy(snapshot["state"])
            state["multi_shot_enabled"] = True
            state["shot_documents"] = merged
            self._hmb_write_merged_prompt_state(_json_dumps(state))
            self._arm_routing_hydration_rebase(state)
            if bool(getattr(self, "_hmb_routing_hydration_epoch_started", False)):
                self._register_hydrated_document_routes(state)
            return self._hmb_prompt_merge_snapshot()

    @hmb_binding_mutation
    def _hmb_restore_prompt_merge_snapshot(self, snapshot: Any, *, expected_state_sha256: str) -> Dict[str, Any]:
        with self._hmb_sync_lock:
            if (not isinstance(snapshot, dict) or snapshot.get("schema") != "hmb-prompt-merge-snapshot"
                    or snapshot.get("version") != 1 or snapshot.get("node_name") != self.name
                    or snapshot.get("state_sha256") != _canonical_sha256(_normalize_state(_parse_state(snapshot.get("raw_widget")) or _default_widget_state()))):
                raise ValueError("Prompt migration rollback snapshot is invalid.")
            current = self._hmb_prompt_merge_snapshot()
            if current["state_sha256"] != expected_state_sha256:
                raise RuntimeError("Prompt changed after migration; rollback cannot overwrite that edit.")
            self._hmb_write_merged_prompt_state(snapshot["raw_widget"])
            return self._hmb_prompt_merge_snapshot()

    def _hmb_prompt_shot_subscriptions(self) -> List[Dict[str, Any]]:
        state = self._hmb_prompt_selector_state()
        if state.get("multi_shot_enabled") is not True:
            return [self._hmb_shot_channel_subscription()]
        return [{
            "schema": "hmb-shot-channel-subscription", "version": 1,
            "participant_kind": "prompt", "enabled": True,
            "channel_uuid": shot["channel_uuid"], "shot_uuid": shot["shot_uuid"],
            "shot_number": shot["number"], "shot_name": shot["name"],
        } for shot in _verified_prompt_shot_catalog(state)]

    @staticmethod
    def _hmb_prompt_view_fingerprint(state: Dict[str, Any]) -> str:
        # Source clocks and catalog-wide generations are transport proofs, not
        # changes to another Shot's displayed text. Actual execution validates
        # all those proofs again through _hmb_prompt_shot_document.
        shot = state.get("shot") or {}
        payload = {key: state.get(key) for key in (
            "images", "videos", "text", "sound_sources", "sound_overlays", "sound_direction", "sound_prompt", _SOURCE_INTENT_FALLBACKS_KEY)}
        # Renaming/re-numbering a catalog entry changes no authored model input.
        payload["shot"] = {key: shot.get(key) for key in ("channel_uuid", "shot_uuid", "selected_source_uids")}
        return _canonical_sha256(payload)

    def _hmb_remember_prompt_shot_view(self, state: Dict[str, Any], visible: str) -> bool:
        selected = _normalize_shot_selection(state.get("shot"))
        if not selected["channel_uuid"] or not selected["shot_uuid"]:
            return False
        key = _prompt_document_key(selected)
        fingerprint = self._hmb_prompt_view_fingerprint(state)
        cache = getattr(self, "_hmb_prompt_shot_views", {})
        old = cache.get(key, {})
        sources = tuple(getattr(self, "_hmb_connected_source_nodes", {}).values())
        if old.get("fingerprint") == fingerprint and old.get("visible_prompt") == visible:
            old["_sources"] = sources
            return False
        self._hmb_prompt_view_revision = int(getattr(self, "_hmb_prompt_view_revision", 0)) + 1
        cache[key] = {"schema": "hmb-prompt-shot-view", "version": 1,
            "subscription": {"channel_uuid": selected["channel_uuid"],
                "shot_uuid": selected["shot_uuid"]},
            "visible_prompt": str(visible), "revision": self._hmb_prompt_view_revision,
            "fingerprint": fingerprint,
            "_sources": sources}
        self._hmb_prompt_shot_views = cache
        return True

    def _hmb_prepare_prompt_shot_views(self, *, media_edit=False) -> set[str]:
        """Prepare changed display pages on load/content change, never on read.

        Native Run still uses the separate, fully verified execution snapshot.
        Only a changed Shot's display text is rebuilt; sibling ready pages and
        all execution inputs/results remain untouched.
        """
        with self._hmb_sync_lock:
            if self._hmb_node_deleted or self._hmb_manual_rebind_pending():
                self._hmb_prompt_shot_views = {}
                return set()
            changed: set[str] = set()
            current = _normalize_state(self._current_state())
            catalog = _verified_prompt_shot_catalog(current)
            if not current.get("multi_shot_enabled"):
                key = _prompt_document_key(current.get("shot"))
                catalog = [row for row in catalog if _prompt_document_key(row) == key]
            keys = {_prompt_document_key(row) for row in catalog}
            cache = getattr(self, "_hmb_prompt_shot_views", {})
            self._hmb_prompt_shot_views = {key: value for key, value in cache.items() if key in keys}
            from _hmb_shot_routing import collect_prompt_source_reads, current_prompt_sources
            active_key = _prompt_document_key(current.get("shot"))
            sources = {id(source) for source in getattr(self, "_hmb_connected_source_nodes", {}).values()
                       if source is not None}
            def display_epochs(reads, channel, shot):
                # A publisher may have display changes beyond render inputs,
                # such as a dismissed broken-link notice or a replaced import.
                result = []
                for node, _, _ in reads:
                    reader = getattr(node, "_hmb_prompt_view_epoch", None)
                    result.append(reader(channel, shot) if callable(reader) else None)
                return tuple(result)
            for selected in catalog:
                key = _prompt_document_key(selected)
                try:
                    cached = self._hmb_prompt_shot_views.get(key, {})
                    saved = current.get("shot_documents", {}).get(key)
                    channel, shot = selected["channel_uuid"], selected["shot_uuid"]
                    reads = cached.get("_view_source_reads", ())
                    if (media_edit and key != active_key and reads
                            and cached.get("_view_saved") == saved
                            and cached.get("_view_catalog_row") == selected
                            and {id(node) for node, _, _ in reads} == sources
                            and cached.get("_view_source_epochs") == display_epochs(reads, channel, shot)
                            and current_prompt_sources(reads, channel, shot)):
                        continue
                    # current is already normalized under the sync lock. A
                    # different bound shot reads a private JSON document and
                    # replaces only the top-level archive on its input. Active
                    # and unbound pages can inherit the body and need a deep copy.
                    if current.get("multi_shot_enabled") is True:
                        isolated = (dict(current) if key != active_key and active_key != "__unbound__"
                                    else copy.deepcopy(current))
                        state = _project_normalized_prompt_shot(isolated, _normalize_shot_selection(selected))
                    else:
                        state = _select_prompt_shot_document(copy.deepcopy(current), selected)
                    view = self._new_shot_view()
                    # Prepared pages use the same registered source proofs as
                    # execution snapshots. The clone cannot consume the live
                    # editor's deleted-source authoring recovery archive.
                    view._hmb_execution_registered_owner = self
                    with collect_prompt_source_reads(self) as observations:
                        state, _images, _videos, exact, _picker = view._apply_exact_shot_routes(
                            state, already_normalized=True)
                    if not exact or _prompt_document_key(state.get("shot")) != key:
                        self._hmb_prompt_shot_views.pop(key, None)
                        continue
                    cached = self._hmb_prompt_shot_views.get(key, {})
                    if cached.get("fingerprint") != self._hmb_prompt_view_fingerprint(state):
                        self._hmb_remember_prompt_shot_view(state, _build_prompt_package(state))
                        changed.add(key)
                    cached = self._hmb_prompt_shot_views[key]
                    cached["_sources"] = tuple(getattr(self, "_hmb_connected_source_nodes", {}).values())
                    reads = tuple(row for (ch, sh, _), row in observations.items()
                                  if ch == channel and sh == shot)
                    cached["_view_source_reads"] = reads
                    cached["_view_saved"] = saved
                    cached["_view_catalog_row"] = selected
                    cached["_view_source_epochs"] = display_epochs(reads, channel, shot)
                    sound = getattr(view, "_hmb_current_sound_snapshot", {})
                    preview = self._hmb_project_analysis_sources(state, _images, _videos, sound)
                    upstream_preview = self._hmb_project_analysis_sources(
                        state, _images, _videos, sound, include_unmarked=True)
                    exclusions = self._hmb_analysis_media_exclusions(state, _images, _videos, sound)
                    if (cached.get("_analysis_preview", []) != preview
                            or cached.get("_analysis_upstream_preview", []) != upstream_preview
                            or cached.get("_analysis_exclusions", {}) != exclusions):
                        cached["_analysis_preview"] = preview
                        cached["_analysis_upstream_preview"] = upstream_preview
                        cached["_analysis_exclusions"] = exclusions
                        changed.add(key)
                except Exception:
                    # A source can be between native hydrate/connection events.
                    # Never expose its former display under a replacement UUID.
                    self._hmb_prompt_shot_views.pop(key, None)
            missing = (getattr(self, "_hmb_completed_prompt_shots", set())
                       | getattr(self, "_hmb_agent_ack_documents", {}).keys()) - self._hmb_prompt_shot_views.keys()
            self._hmb_set_prompt_completion(missing, False)
            changed.update(missing)
            return changed

    def _hmb_notify_prompt_view_consumers(self, keys: set[str] | None = None) -> None:
        """Refresh display recipients in this Prompt's own workflow."""
        from _hmb_shot_routing import _shot_edit_workflow
        with _shot_edit_workflow(self):
            self._notify_registered_prompt_views(keys)

    def _hmb_prompt_connections(self):
        """Keep a detached Prompt out of the currently focused workflow."""
        if getattr(self, "_hmb_node_deleted", False):
            return None
        if hasattr(self, "_workflow") or hasattr(self, "workflow"):
            workflow = getattr(self, "workflow", getattr(self, "_workflow", None))
            if workflow is None or getattr(workflow, "closed", False):
                return None
            return getattr(getattr(workflow, "flows", None), "connections", None)
        # Older single-workflow hosts expose connections only on the facade.
        try:
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
            return GriptapeNodes.FlowManager().get_connections()
        except (ImportError, AttributeError, RuntimeError, KeyError):
            return None

    def _notify_registered_prompt_views(self, keys):
        """Deliver each changed page once to each connected recipient."""
        try:
            connections = self._hmb_prompt_connections()
            if connections is None:
                return
            parameter = _get_parameter_obj(self, "PROMPT_OUT")
            edges = connections.get_outgoing_connections_from_parameter(self, parameter) if parameter is not None else []
            prepared = keys.intersection(self._hmb_prompt_shot_views) if keys else set()
            seen = set()
            for edge in edges:
                target = getattr(edge, "target_node", None)
                refresh = getattr(target, "_hmb_hydrate_shot_prompt_from_source", None)
                if (getattr(edge, "source_node", None) is not self or not callable(refresh)
                        or id(target) in seen or bool(getattr(target, "lock", False))):
                    continue
                seen.add(id(target))
                try:
                    if keys is not None:
                        subscription = target._hmb_shot_channel_subscription()
                        notify = getattr(target, "_hmb_notify_shot_preview", None)
                        if callable(notify):
                            for key in keys:
                                channel, separator, shot = key.partition("/")
                                if separator and shot:
                                    notify(channel_uuid=channel, shot_uuid=shot)
                        if _prompt_document_key(subscription) not in keys:
                            # A restored inactive page can finish after the active
                            # one. Refresh only the Agent's derived rows, never
                            # hydrate its current prompt with another shot.
                            layout = getattr(target, "_hmb_request_editor_layout", None)
                            owner = getattr(target, "_hmb_prompt_display_owner", None)
                            channel = subscription.get("channel_uuid")
                            catalog = getattr(target, "_hmb_shot_catalog_snapshot", {}) or {}
                            if (prepared and callable(layout) and callable(owner) and subscription.get("enabled")
                                    and channel and catalog.get("channel_uuid") == channel
                                    and any(f"{channel}/{row['shot_uuid']}" in prepared
                                            for row in catalog.get("shots", ()))
                                    and owner() is self):
                                layout()
                            continue
                    refresh(self, "PROMPT_OUT")
                except Exception:
                    continue
        except Exception:
            pass

    def _hmb_connected_shot_agents(self):
        connections = self._hmb_prompt_connections()
        if connections is None:
            return
        output = _get_parameter_obj(self, "PROMPT_OUT")
        if output is None:
            return
        seen = set()
        for edge in connections.get_outgoing_connections_from_parameter(self, output):
            if getattr(edge, "source_node", self) is not self:
                continue
            target = getattr(edge, "target_node", None)
            parameter = getattr(edge, "target_parameter", None)
            parameter_name = getattr(parameter, "name", parameter) or getattr(edge, "target_parameter_name", None)
            if target is None or parameter_name != "SHOT_PROMPT_IN" or id(target) in seen:
                continue
            seen.add(id(target))
            yield target

    def _hmb_fill_restored_agent_pages(self, added=None):
        """Complete already-bound rows when public pages first become available."""
        from _hmb_shot_routing import _shot_edit_workflow
        with _shot_edit_workflow(self):
            for target in self._hmb_connected_shot_agents():
                try:
                    target._hmb_fill_missing_display_pages(self, added=added)
                except Exception:
                    # A receiver can disappear during graph restoration.
                    continue

    def _hmb_invalidate_agent_stages(self, keys):
        if not keys:
            return
        for target in self._hmb_connected_shot_agents():
            invalidate = getattr(target, "_hmb_invalidate_shot_stage", None)
            if not callable(invalidate):
                continue
            for key in keys:
                channel, _, shot = key.partition("/")
                if shot:
                    try:
                        invalidate(channel, shot)
                    except Exception as exc:
                        _diagnostic_exception("Connected Agent Shot invalidation failed", exc)

    def _hmb_release_agent_receipts(self, agent):
        from _hmb_shot_routing import release_source_receiver
        link = getattr(self, "_hmb_shot_receiver_links", {}).get(id(agent))
        if link is None:
            return
        release_source_receiver(self, agent)
        revoked = []
        for key, receivers in list(self._hmb_prompt_receivers.items()):
            if link in receivers:
                receivers.discard(link)
                if not receivers:
                    revoked.append(key)
        if revoked:
            self._hmb_completed_prompt_shots.difference_update(revoked)
            self._hmb_shot_edit_locks_changed()
        for analysis in list(link.analysis_observers):
            analysis._publish()

    def _hmb_source_receipts_changed(self, source, previous):
        affected = []
        for (channel, shot), token in previous.items():
            key = f"{channel}/{shot}"
            issued = self._hmb_agent_ack_documents.get(key)
            if issued and any(node is source and observed == token for node, observed, _ in issued[4]):
                affected.append(key)
        self._hmb_set_prompt_completion(affected, False)
        self._hmb_invalidate_agent_stages(affected)

    def _hmb_release_picker_receipts(self, source, target_name):
        exact_port = {IMAGE_ASSET_INPUT_PARAMETER_NAME: SHOT_ASSET_INPUT_PARAMETER_NAME,
                      PICKER_INPUT_PARAMETER_NAME: SHOT_PICKER_INPUT_PARAMETER_NAME}.get(target_name)
        if exact_port and self._hmb_connected_source_nodes.get(exact_port) is source:
            return
        from _hmb_shot_routing import release_source_receiver
        release_source_receiver(source, self)
        affected = [key for key, row in self._hmb_agent_ack_documents.items()
                    if any(node is source for node, _, _ in row[4])]
        self._hmb_set_prompt_completion(affected, False)
        self._hmb_invalidate_agent_stages(affected)

    def _hmb_invalidate_analysis_route(self, *, channel_uuid: str, shot_uuid: str, role: str) -> None:
        """An Analysis remote has no native wire to dirty its consumers."""
        from _hmb_analysis_delivery import invalidate_resolved_analysis_consumer
        if not channel_uuid or not shot_uuid or self._hmb_node_deleted:
            return
        if role == "before":
            if self.lock:
                return
            self._hmb_set_prompt_completion([f"{channel_uuid}/{shot_uuid}"], False)
            invalidate_resolved_analysis_consumer(self)
        connections = self._hmb_prompt_connections()
        if connections is None:
            return
        output = _get_parameter_obj(self, "PROMPT_OUT")
        if output is None:
            return
        for edge in connections.get_outgoing_connections_from_parameter(self, output):
            agent = edge.target_node
            if (edge.target_parameter.name != "SHOT_PROMPT_IN" or getattr(agent, "lock", False)
                    or not callable(getattr(agent, "_hmb_refresh_analysis_source_preview", None))):
                continue
            reset = getattr(agent, "_hmb_invalidate_shot_stage", None)
            if callable(reset):
                reset(channel_uuid, shot_uuid)
            invalidate_resolved_analysis_consumer(agent)
            final_text = _get_parameter_obj(agent, "output")
            if final_text is None:
                continue
            for render_edge in connections.get_outgoing_connections_from_parameter(agent, final_text):
                generator = render_edge.target_node
                identify = getattr(generator, "_shot_identity", None)
                if render_edge.target_parameter.name == "prompt" and callable(identify):
                    identity = identify()
                    if identity.get("channel_uuid") == channel_uuid and identity.get("shot_uuid") == shot_uuid:
                        invalidate_resolved_analysis_consumer(generator)

    def _hmb_notify_analysis_delivery_changed(self, *, channel_uuid: str, shot_uuid: str) -> None:
        """Refresh the analysis note on the exact connected Agent display."""
        if not channel_uuid or not shot_uuid or getattr(self, "_hmb_node_deleted", False):
            return
        key = f"{channel_uuid}/{shot_uuid}"
        issued = getattr(self, "_hmb_agent_ack_documents", {}).get(key)
        if issued:
            from _hmb_analysis_delivery import active_analysis_routes
            routes = active_analysis_routes(self, channel_uuid, shot_uuid)
            if routes != issued[6]:
                self._hmb_set_prompt_completion([key], False)
                self._hmb_invalidate_agent_stages([key])
        try:
            connections = self._hmb_prompt_connections()
            parameter = _get_parameter_obj(self, "PROMPT_OUT")
            if parameter is None or connections is None:
                return
            edges = connections.get_outgoing_connections_from_parameter(self, parameter)
        except Exception:
            return
        notified = set()
        for edge in edges:
            if (getattr(edge, "source_node", None) is not self
                    or getattr(edge, "source_parameter", None) is not parameter
                    or getattr(getattr(edge, "target_parameter", None), "name", "") != "SHOT_PROMPT_IN"):
                continue
            target = getattr(edge, "target_node", None)
            refresh = getattr(target, "_hmb_refresh_analysis_source_preview", None)
            if id(target) in notified or not callable(refresh):
                continue
            notified.add(id(target))
            try:
                refresh(self, channel_uuid=channel_uuid, shot_uuid=shot_uuid)
            except Exception:
                continue

    def _hmb_prompt_shot_view(self, *, channel_uuid: Any, shot_uuid: Any) -> Dict[str, Any]:
        """Read a prepared display only; no source IO, compile or graph work."""
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return {}
        pending = getattr(self, "_hmb_last_accepted_manual_rebind_pending", None)
        if isinstance(pending, tuple) and pending[1]:
            return {}
        key = str(channel_uuid or "").strip() + "/" + str(shot_uuid or "").strip()
        allowed = getattr(self, "_hmb_prompt_view_catalog_keys", None)
        if allowed is not None and key not in allowed:
            return {}
        cached = getattr(self, "_hmb_prompt_shot_views", {}).get(key)
        if cached and not any(bool(getattr(source, "_hmb_node_deleted", False))
                              for source in cached.get("_sources", ())):
            return {"schema": cached["schema"], "version": cached["version"],
                "subscription": dict(cached["subscription"]),
                "visible_prompt": cached["visible_prompt"], "revision": cached["revision"],
                "fingerprint": cached.get("fingerprint", "")}
        if not bool(getattr(self, "_hmb_prompt_view_warmup_pending", False)):
            try:
                from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
                loop = GriptapeNodes.EventManager().event_loop
                if loop is not None and loop.is_running():
                    self._hmb_prompt_view_warmup_pending = True
                    def warm() -> None:
                        # A first connection can request its page before the
                        # source's deferred preparation finishes. Refresh only
                        # physical Prompt consumers, without publishing output,
                        # running an Agent or probing unrelated Generators.
                        try:
                            self._hmb_prepare_prompt_shot_views()
                            self._hmb_notify_prompt_view_consumers()
                        except Exception:
                            pass
                        finally:
                            # Keep this coalescing flag while consumers read a
                            # still-preparing source, avoiding a call_soon loop.
                            self._hmb_prompt_view_warmup_pending = False
                    loop.call_soon_threadsafe(warm)
            except Exception:
                self._hmb_prompt_view_warmup_pending = False
        return {}

    def _hmb_prompt_document_for_agent_run(self, *, channel_uuid: str, shot_uuid: str) -> Dict[str, Any]:
        from _hmb_shot_routing import collect_prompt_source_reads, accept_prompt_source_reads, shot_receiver_link
        from _hmb_analysis_delivery import active_analysis_routes
        key = f"{channel_uuid}/{shot_uuid}"
        with self._hmb_sync_lock:
            # Drain pending dashboard edits before issuing the Agent receipt.
            # A queued callback can otherwise revoke that receipt during the run.
            if (self._hmb_sync_queued_token is not None
                    and _prompt_document_key(self._current_state().get("shot")) == key):
                self._sync_prompt_output_now(allow_picker_hydration_pending=True)
            self._reconcile_connected_source_inputs_from_graph()
            links = {shot_receiver_link(self, agent) for agent in self._hmb_connected_shot_agents()}
            routes = active_analysis_routes(self, channel_uuid, shot_uuid)
            try:
                with collect_prompt_source_reads(self) as reads:
                    value = self._hmb_prompt_shot_document(
                        channel_uuid=channel_uuid, shot_uuid=shot_uuid, _publish_for_agent=True)
                sources = accept_prompt_source_reads(reads, channel_uuid, shot_uuid)
                if sources is None:
                    raise _ShotRoutingContractError("Prompt source selection changed while preparing this Shot.")
            except Exception:
                self._hmb_set_prompt_completion([key], False)
                raise
            document = _IssuedPromptDocument(value)
            view = self._hmb_prompt_shot_views.get(key, {})
            accepted = _parse_state(self._hmb_last_accepted_widget_state)
            if _prompt_document_key(accepted.get("shot")) != key:
                accepted = accepted.get("shot_documents", {}).get(key, {})
            self._hmb_agent_ack_documents[key] = (weakref.ref(document), document["generation"], document["fingerprint"],
                                                  view.get("revision"), sources, links, routes,
                                                  _prompt_document_intent_fingerprint(accepted))
            return document

    def _hmb_agent_execution_source_reads_current(self, *, channel_uuid, shot_uuid):
        """Validate the issued Shot's receipt at execution without refreshing the editor."""
        from _hmb_shot_routing import current_prompt_sources
        from _hmb_analysis_delivery import active_analysis_routes
        key = f"{channel_uuid}/{shot_uuid}"
        issued = self._hmb_agent_ack_documents.get(key)
        view = self._hmb_prompt_shot_views.get(key)
        # A widget edit can be accepted one host-loop turn before publication.
        # Keep sibling receipts and source-only notifications independent.
        if issued and self._hmb_sync_queued_token is not None and not self._hmb_sync_queued_source_burst:
            pending = _parse_state(self._hmb_last_accepted_widget_state)
            if (_prompt_document_key(pending.get("shot")) == key
                    and _prompt_document_intent_fingerprint(pending) != issued[7]):
                return False
        return bool(issued and view and not self._hmb_node_deleted and issued[3] == view.get("revision")
                    and current_prompt_sources(issued[4], channel_uuid, shot_uuid)
                    and active_analysis_routes(self, channel_uuid, shot_uuid) == issued[6]
                    and self._hmb_agent_ack_documents.get(key) is issued)

    def _hmb_confirm_render_source_reads(self, *, generator, channel_uuid, shot_uuid, document=None):
        """Display only the exact source receipts inspected by the selected render."""
        from _hmb_shot_routing import accept_prompt_source_reads, collect_prompt_source_reads, confirm_render_prompt_source_reads
        key = f"{channel_uuid}/{shot_uuid}"
        with self._hmb_sync_lock:
            if document is None:
                # A single-Shot Agent can already have a valid result when
                # Generator starts. Confirm its connected Prompt's source read
                # without replacing an Agent execution document.
                with collect_prompt_source_reads(self) as reads:
                    self._hmb_prompt_shot_document(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
                sources = accept_prompt_source_reads(reads, channel_uuid, shot_uuid)
            else:
                issued = self._hmb_agent_ack_documents.get(key)
                if (not issued or issued[0]() is not document
                        or not self._hmb_agent_execution_source_reads_current(channel_uuid=channel_uuid, shot_uuid=shot_uuid)):
                    return False
                sources = issued[4]
            return sources is not None and confirm_render_prompt_source_reads(generator, sources, channel_uuid, shot_uuid)

    def _hmb_ack_agent_shot_document(self, *, agent, channel_uuid, shot_uuid, document):
        """Acknowledge the exact document only after its connected Agent has accepted it."""
        key = f"{channel_uuid}/{shot_uuid}"
        with self._hmb_sync_lock:
            issued = self._hmb_agent_ack_documents.get(key)
            if not issued or self._hmb_node_deleted or not isinstance(document, dict):
                return False
            if (issued[0]() is not document or issued[1:3] != (document.get("generation"), document.get("fingerprint"))
                    or not self._hmb_agent_execution_source_reads_current(channel_uuid=channel_uuid, shot_uuid=shot_uuid)):
                return False
            owner = getattr(agent, "_hmb_manager_prompt_owner", None)
            link = next((item for item in issued[5] if item.receiver() is agent and item.active), None)
            try:
                if (link is None or not callable(owner) or not any(node is agent for node in self._hmb_connected_shot_agents())
                        or owner(channel_uuid=channel_uuid, shot_uuid=shot_uuid) is not self):
                    return False
            except (AttributeError, KeyError, RuntimeError, ValueError):
                return False
            self._hmb_prompt_receivers.setdefault(key, set()).add(link)
            self._hmb_set_prompt_completion([key], True)
            return True

    async def _hmb_prepare_shot_analysis(self, *, channel_uuid, shot_uuid, for_agent=False, check_live=None):
        from _hmb_analysis_delivery import prepare_analysis_for_run

        for role in (("before", "after") if for_agent else ("before",)):
            if check_live is not None:
                check_live()
            await prepare_analysis_for_run(self, channel_uuid=channel_uuid, shot_uuid=shot_uuid,
                                           role=role, check_live=check_live)

    def _hmb_prompt_shot_document(
        self, *, channel_uuid: Any, shot_uuid: Any, _analysis_sources_only: bool = False,
        _analysis_exclusions_only: bool = False, _analysis_upstream: bool = False,
        _publish_for_agent: bool = False,
    ) -> Dict[str, Any]:
        """Read one exact execution document without changing the visible Shot.

        Stored JSON carries authored controls only. Every source/media/project
        assertion is rebuilt from the registered publisher before it is used.
        """
        with self._hmb_sync_lock:
            if self._hmb_manual_rebind_pending():
                raise RuntimeError("Legacy Prompt requires an explicit Shot rebind before execution.")
            if self._hmb_node_deleted:
                raise RuntimeError("HMB Prompt owner was deleted.")
            current = _normalize_state(self._current_state())
            selected = next((item for item in _verified_prompt_shot_catalog(current)
                if item["channel_uuid"] == _clean_string(channel_uuid)
                and item["shot_uuid"] == _clean_string(shot_uuid)), None)
            if selected is None:
                raise RuntimeError("Requested Prompt Shot is not in the current ImageAsset catalog.")
            if not current.get("multi_shot_enabled") and _prompt_document_key(current.get("shot")) != _prompt_document_key(selected):
                raise RuntimeError("Legacy Prompt owns a different Shot.")
            state = _select_prompt_shot_document(copy.deepcopy(current), selected)
            view = self._new_shot_view()
            view._hmb_execution_registered_owner = self
            state, images, videos, image_exact, _picker_exact = view._apply_exact_shot_routes(state)
            if not image_exact or _prompt_document_key(state.get("shot")) != _prompt_document_key(selected):
                raise RuntimeError("Requested Prompt Shot has no exact ImageAsset publisher.")
            if _publish_for_agent and not view._hmb_has_verified_execution_shot(state):
                raise _ShotRoutingContractError("Connect a registered ImageAsset in this flow and select a Shot.")
            asset = state.get("image_asset", {})
            from _hmb_project import resolve_routing_project as resolve_project
            source_nodes = getattr(self, "_hmb_connected_source_nodes", {})
            asset_owner = source_nodes.get(SHOT_ASSET_INPUT_PARAMETER_NAME) or source_nodes.get(IMAGE_ASSET_INPUT_PARAMETER_NAME)
            identity_getter = getattr(asset_owner, "_hmb_project_identity", None)
            project = resolve_project(identity_getter() if callable(identity_getter) else asset.get("project_id"), default_legacy=False)
            projected_project = resolve_project(asset.get("project_id"), default_legacy=False)
            if projected_project["project_id"] != project["project_id"]:
                raise RuntimeError("ImageAsset project changed during the Prompt snapshot.")
            if _analysis_sources_only:
                sound = getattr(view, "_hmb_current_sound_snapshot", {})
                sources = self._hmb_project_analysis_sources(
                    state, images, videos, sound, include_unmarked=_analysis_upstream)
                return {"_analysis_sound": sound, "_analysis_project": project["project_id"],
                        "analysis_sources": sources}
            if _analysis_exclusions_only:
                return {"analysis_excluded_media": self._hmb_analysis_media_exclusions(
                    state, images, videos, getattr(view, "_hmb_current_sound_snapshot", {}))}
            view._current_state = lambda: copy.deepcopy(state)
            view._hmb_current_shot_images = list(images)
            view._hmb_current_shot_videos = list(videos)
            visible, machine, fingerprint = self._compiled_prompt_pair_for_state(state)
            generation = max(1, int(state.get(UI_EDIT_REVISION_KEY) or 0) + int(state.get(SOURCE_SYNC_REVISION_KEY) or 0) + 1)
            context = _agent_shot_context(state, prompt_generation=generation, visible_prompt=visible, image_media=images, video_media=videos)
            paired = {"schema": "hmb-prompt-paired-snapshot", "version": 1,
                "generation": generation, "visible_sha256": hashlib.sha256(visible.encode("utf-8")).hexdigest(),
                "machine_sha256": hashlib.sha256(machine.encode("utf-8")).hexdigest(), "machine_prompt": machine}
            subscription = {"schema": "hmb-shot-channel-subscription", "version": 1,
                "participant_kind": "prompt", "enabled": True,
                "channel_uuid": selected["channel_uuid"], "shot_uuid": selected["shot_uuid"],
                "shot_number": selected["number"], "shot_name": selected["name"]}
            reference_media = view._hmb_agent_reference_media(machine)
            owner_metadata = getattr(asset_owner, "metadata", None)
            required_registered_images = []
            if (isinstance(owner_metadata, dict) and owner_metadata.get("library") == "HMB_GP_Production"
                    and owner_metadata.get("node_type") == "HMBImageAssetLibrary"):
                # _apply_exact_shot_routes verified these selected registrations and
                # their project-relative paths against the connected asset publisher.
                required_registered_images = [
                    {"source_uid": uid, "token": f"@image{slot}", "source": path}
                    for kind, slot, uid, path, row, excluded
                    in self._hmb_analysis_visual_rows(state, images, [])
                    if kind == "image" and not excluded and _verified_project_image(row)
                ]
                if reference_media and required_registered_images:
                    reference_media["registered_project_images"] = {
                        row["token"]: row["source"] for row in required_registered_images
                    }
            analysis_audio_generators = []
            generation_context = view._hmb_agent_generation_context(machine, analysis_audio_generators=analysis_audio_generators)
            document = copy.deepcopy({"schema": "hmb-prompt-shot-document", "version": 1,
                "shot": state["shot"], "subscription": subscription, "visible_prompt": visible,
                "machine_prompt": machine, "paired_snapshot": paired, "generation": generation,
                "fingerprint": fingerprint, "context": context, "shot_context": context,
                "image_media": images, "video_media": videos,
                "required_registered_images": required_registered_images,
                "analysis_excluded_media": self._hmb_analysis_excluded_media(state, images, videos),
                "audio_sources": copy.deepcopy(getattr(view, "_hmb_current_sound_snapshot", {})),
                "reference_media": reference_media,
                "generation_context": generation_context,
                "project_identity": {key: project[key] for key in ("project_id", "project_name")}})
            if analysis_audio_generators:
                document["analysis_audio_generators"] = analysis_audio_generators
            if (_publish_for_agent and _prompt_document_key(current.get("shot")) == _prompt_document_key(selected)
                    and (self.parameter_output_values.get("PROMPT_OUT") != visible
                         or self._hmb_last_machine_prompt_output != machine
                         or self.parameter_output_values.get(SHOT_IMAGE_OUTPUT_PARAMETER_NAME) != images
                         or self.parameter_output_values.get(SHOT_VIDEO_OUTPUT_PARAMETER_NAME) != videos)):
                self._hmb_current_shot_images = list(images)
                self._hmb_current_shot_videos = list(videos)
                # This exact read refreshes the selected Shot's output. Keep
                # sibling views whose saved state and current source proofs still match.
                self._publish_compiled_prompt_state(
                    state, visible, machine, fingerprint, publish_shot_media=True, media_edit=True,
                )
            else:
                self._hmb_remember_prompt_shot_view(state, visible)
            return document

    @staticmethod
    def _hmb_analysis_visual_rows(state: Dict[str, Any], images: List[str], videos: List[str]):
        shot = _normalize_shot_selection(state.get("shot"))
        for kind, sources, uids, uid_field in (
            ("image", images, shot["selected_source_uids"], "asset_source_uid"),
            ("video", videos, state.get("picker", {}).get("ordered_video_uids", []), "video_uid"),
        ):
            rows = {_clean_string(row.get(uid_field) or row.get("source_uid")): row
                    for row in state.get(kind + "s", []) if isinstance(row, dict)}
            for slot, (uid, source) in enumerate(zip(uids, sources), 1):
                row = rows.get(uid, {})
                marked = _clean_string(row.get(kind + "_sub_type")) == _ANALYSIS_SUB_TYPE
                yield kind, slot, uid, source, row, marked

    @staticmethod
    def _hmb_analysis_excluded_media(
        state: Dict[str, Any], images: List[str], videos: List[str],
    ) -> Dict[str, List[str]]:
        """Identify Analysis-only originals by exact same-Shot source order."""
        excluded = {"images": [], "videos": []}
        ordinary = {"images": set(), "videos": set()}
        for kind, _slot, _uid, source, _row, marked in HMBPromptLibrary._hmb_analysis_visual_rows(state, images, videos):
            if not isinstance(source, str) or not source:
                continue
            key = kind + "s"
            if marked:
                excluded[key].append(source)
            else:
                ordinary[key].add(source)
        if any(excluded.values()):
            from _hmb_analysis_delivery import reference_identity

            for key, sources in excluded.items():
                if sources:
                    ordinary_identities = {reference_identity(source) for source in ordinary[key]}
                    excluded[key] = list(dict.fromkeys(
                        source for source in sources if reference_identity(source) not in ordinary_identities
                    ))
        return excluded

    @staticmethod
    def _hmb_project_analysis_sources(
        state: Dict[str, Any], images: List[str], videos: List[str], sound: Dict[str, Any],
        *, include_unmarked: bool = False,
    ) -> List[Dict[str, Any]]:
        """Project exact publisher media without exposing the Prompt document."""
        shot = _normalize_shot_selection(state.get("shot"))
        picker = state.get("picker", {})
        durations = {row.get("video_slot"): row.get("duration_seconds") for row in picker.get("frame_metadata", [])}
        records: List[Dict[str, Any]] = []

        def add(kind: str, selector: str, source: str, name: str, **timing: Any) -> None:
            if not selector or not isinstance(source, str) or not source:
                return
            if re.match(r"^[a-z][a-z0-9+.-]*://", source, re.IGNORECASE):
                try:
                    uri = urlsplit(source)
                    if uri.scheme != "file" or uri.query or uri.fragment:
                        return
                    host = f"//{uri.netloc}" if uri.netloc and uri.netloc.casefold() != "localhost" else ""
                    source = url2pathname(host + uri.path)
                except (OSError, ValueError):
                    return
            if source.startswith("data:") and not (kind == "image" and source.startswith("data:image/")):
                return
            media_digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
            window = [timing.get("start_seconds"), timing.get("end_seconds")]
            if "time_ranges" in timing:
                window.append(timing["time_ranges"])
            identity = _canonical_sha256([kind, selector, media_digest, *window])
            records.append({"kind": kind, "selector": selector, "source_id": f"{kind}:{identity}",
                "path": source, "name": _clean_string(name)[:MAX_IDENTIFIER_CHARS] or kind, **timing})

        for kind, slot, uid, source, row, marked in HMBPromptLibrary._hmb_analysis_visual_rows(state, images, videos):
            if marked or include_unmarked:
                duration = durations.get(f"@video{slot}") if kind == "video" else None
                timing = {"duration_seconds": duration} if isinstance(duration, (int, float)) and duration > 0 else {}
                add(kind, uid, source, row.get("label") or f"@{kind}{slot}",
                    shot_reference=f"@{kind}{slot}", **timing)
        analysis_audio = {row["instance_id"] for row in state.get("sound_sources", [])
                          if row.get("audio_sub_type") == "Analysis"}
        for row in sound.get("tracks", []):
            marked = row["instance_id"] in analysis_audio
            if ((marked or include_unmarked) and row.get("channel_uuid") == shot["channel_uuid"]
                    and row.get("shot_uuid") == shot["shot_uuid"]):
                timing = {"start_seconds": row["in_seconds"],
                          "end_seconds": row["out_seconds"] if row["out_seconds"] is not None else row["duration_seconds"]}
                if marked and "ranges" in row:
                    from _hmb_analysis_delivery import project_audio_windows

                    clips = _hmb_sound.normalize_sound_ranges(row["ranges"], row["duration_seconds"])
                    spans = project_audio_windows([{"start": c["in_seconds"], "end": c["out_seconds"]}
                                                   for c in clips])
                    timing.update(start_seconds=spans[0]["start"], end_seconds=spans[-1]["end"])
                    if len(spans) > 1:
                        timing["time_ranges"] = spans
                add("audio", row["instance_id"], row["path"], row.get("name") or "Audio",
                    duration_seconds=row["duration_seconds"], **timing)
        return records

    @staticmethod
    def _hmb_analysis_media_exclusions(state: Dict[str, Any], images: List[str], videos: List[str],
                                       sound: Dict[str, Any]) -> Dict[str, List[str]]:
        from _hmb_analysis_delivery import reference_identity

        excluded = HMBPromptLibrary._hmb_analysis_excluded_media(state, images, videos)
        shot = _normalize_shot_selection(state.get("shot"))
        ordinary_audio = {reference_identity(row["path"]) for row in sound.get("tracks", [])
            if row["channel_uuid"] == shot["channel_uuid"] and row["shot_uuid"] == shot["shot_uuid"]
            and row.get("enabled") and row.get("purpose") in {"reference", "both"}}
        excluded["audio"] = [row["path"] for row in HMBPromptLibrary._hmb_project_analysis_sources(state, [], [], sound)
            if reference_identity(row["path"]) not in ordinary_audio]
        return excluded

    def _hmb_analysis_catalog(self) -> Dict[str, Any]:
        """Expose this registered Prompt's verified remote Shot identities."""
        if self._hmb_node_deleted or self._hmb_manual_rebind_pending():
            return {}
        shots = [row for row in self._hmb_prompt_shot_subscriptions() if row.get("enabled")]
        if not shots:
            return {}
        sw_shots = _super_wings_prompt_shots(self._hmb_prompt_selector_state())
        return {"channel_uuid": shots[0]["channel_uuid"], "shots": [
            {"shot_uuid": row["shot_uuid"], "number": row["shot_number"], "name": row["shot_name"],
             **({"prompt_profile": "superwings12"} if (row["channel_uuid"], row["shot_uuid"]) in sw_shots else {})}
            for row in shots]}

    def _hmb_schedule_analysis_catalog_refresh(self) -> None:
        try:
            from _hmb_analysis_delivery import schedule_analysis_refresh

            schedule_analysis_refresh(self)
        except Exception as exc:
            _diagnostic_exception("Analysis Shot catalog refresh failed", exc)

    def _hmb_analysis_fields_sha256(self, channel, shot):
        return HMBPromptLibrary._hmb_analysis_field_receipt(self, channel, shot)[0]

    def _hmb_analysis_field_receipt(self, channel, shot):
        """Return the Shot digest and intact generated suffixes, excluding authored text."""
        # The authoring field is committed before the display page is repainted.
        # Decode it at most once per retained value and only inspect the requested Shot.
        raw = _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
        cached = getattr(self, "_hmb_analysis_field_cache", None)
        if not isinstance(raw, str):
            return "", frozenset()
        if cached is None or raw != cached[0]:
            cached = self._hmb_analysis_field_cache = (raw, _parse_state(raw) or {}, {})
        _, state, receipts = cached
        key = f"{channel}/{shot}"
        if key not in receipts:
            if _prompt_document_key(state.get("shot")) == key:
                document = state
            else:
                document = _parse_state(state.get("shot_documents", {}).get(key)) or {}
            generated = _normalize_analysis_generated_text(document.get("analysis_generated_text"))
            text = document.get("text") or {}
            accepted = {name: value for name, value in generated.items()
                        if text.get(name) == value or str(text.get(name, "")).endswith("\n\n" + value)}
            receipts[key] = (_canonical_sha256(accepted) if document else "", frozenset(accepted.items()))
        return receipts[key]

    @hmb_binding_mutation
    def _hmb_apply_analysis_fields(
        self, channel_uuid: str, shot_uuid: str, fields: Dict[str, Any],
    ) -> bool:
        """Commit upstream analysis to the verified Shot without changing the selected tab."""
        if not channel_uuid or not shot_uuid or not isinstance(fields, dict):
            return False
        with self._hmb_sync_lock:
            if self._hmb_node_deleted or self.lock or self._hmb_manual_rebind_pending():
                return False
            state = self._current_state()
            selection = {"channel_uuid": channel_uuid, "shot_uuid": shot_uuid}
            key = _prompt_document_key(selection)
            if key == "__unbound__":
                return False
            active = key == _prompt_document_key(state.get("shot"))
            if state.get("multi_shot_enabled"):
                selection = next((row for row in _verified_prompt_shot_catalog(state)
                    if _prompt_document_key(row) == key), None)
                if selection is None:
                    return False
            elif not active or not self._hmb_shot_channel_subscription().get("enabled"):
                return False

            target = state if active else _select_prompt_shot_document(copy.deepcopy(state), selection)
            if not _merge_analysis_generated_text(target, fields):
                return True
            revision = min(MAX_SOURCE_SYNC_REVISION, int(state.get(UI_EDIT_REVISION_KEY) or 0) + 1)
            target[UI_EDIT_REVISION_KEY] = revision
            _store_prompt_shot_document(target)
            state[UI_EDIT_REVISION_KEY] = revision
            if not active:
                state["shot_documents"] = target["shot_documents"]
            self.set_parameter_value(WIDGET_PARAMETER_NAME, _json_dumps(state))
            self._hmb_invalidate_analysis_route(channel_uuid=channel_uuid, shot_uuid=shot_uuid, role="before")
            publisher = getattr(self, "publish_update_to_parameter", None)
            if callable(publisher):
                try:
                    publisher(WIDGET_PARAMETER_NAME, _get_parameter_raw(self, WIDGET_PARAMETER_NAME))
                except Exception as error:
                    _diagnostic_exception("Analysis field update publication failed", error)
            return True

    def _hmb_analysis_sources_for(self, *, channel_uuid: Any, shot_uuid: Any) -> List[Dict[str, Any]]:
        rows = self._hmb_prompt_shot_document(channel_uuid=channel_uuid, shot_uuid=shot_uuid,
            _analysis_sources_only=True)["analysis_sources"]
        return [{key: value for key, value in row.items() if key not in {"path", "selector"}} for row in rows]

    def _hmb_analysis_execution_rows(self, channel_uuid, shot_uuid, *, upstream=False, kind="", source_id=""):
        """Verify only the selected Sound originals after releasing the Prompt lock."""
        document = self._hmb_prompt_shot_document(channel_uuid=channel_uuid, shot_uuid=shot_uuid,
            _analysis_sources_only=True, _analysis_upstream=upstream)
        rows = document["analysis_sources"]
        if kind and kind != "audio":
            return rows
        audio = [row for row in rows if row["kind"] == "audio"]
        if kind:
            selected = self._hmb_find_analysis_reference(audio, kind, source_id)
            audio = [row for row in audio if selected and row["source_id"] == selected["source_id"]]
        if not audio:
            return rows
        # Analysis is disabled in the Apply/mix snapshot. Use a scoped copy for
        # verification so it never becomes a spoken line or an extra mix track.
        sound = document["_analysis_sound"]
        selectors = {row["selector"] for row in audio}
        # A duplicated track can point to a large WAV. Hash each identical
        # original once per read, never across reads or differing signatures.
        originals, aliases = {}, {}
        for track in sound["tracks"]:
            if track["instance_id"] in selectors:
                identity = tuple(track[k] for k in ("source_uid", "relative_path", "path", "media_signature",
                                                     "channel_uuid", "shot_uuid"))
                owner = originals.setdefault(identity, dict(track, enabled=True))
                aliases[track["instance_id"]] = owner["instance_id"]
        verified = _hmb_sound.resolve_sound_tracks(dict(sound, tracks=list(originals.values())),
            channel_uuid=channel_uuid, shot_uuid=shot_uuid, project_id=document["_analysis_project"])
        paths = {row["instance_id"]: row["path"] for row in verified}
        if aliases.keys() != selectors or paths.keys() != set(aliases.values()):
            raise _hmb_sound.SoundError("SOUND_SOURCE_UNAVAILABLE", "선택한 분석 음원을 확인하고 다시 선택하세요.")
        for row in audio:
            row["path"] = paths[aliases[row["selector"]]]
        return rows

    def _hmb_analysis_originals_for(self, *, channel_uuid: Any, shot_uuid: Any) -> List[Dict[str, Any]]:
        rows = self._hmb_analysis_execution_rows(channel_uuid, shot_uuid)
        return [{key: value for key, value in row.items() if key != "selector"} for row in rows]

    def _hmb_analysis_preview_view(self, *, channel_uuid: str, shot_uuid: str) -> Dict[str, Any]:
        """Read only the prepared exact-Shot display cache; never hydrate on a page switch."""
        key = _prompt_document_key({"channel_uuid": channel_uuid, "shot_uuid": shot_uuid})
        allowed = getattr(self, "_hmb_prompt_view_catalog_keys", None)
        if (getattr(self, "_hmb_node_deleted", False) or self._hmb_manual_rebind_pending()
                or (allowed is not None and key not in allowed)):
            return {}
        cache = getattr(self, "_hmb_prompt_shot_views", {}).get(key, {})
        if any(getattr(source, "_hmb_node_deleted", False) for source in cache.get("_sources", ())):
            return {}
        return cache

    def _hmb_analysis_preview_sources_for(self, *, channel_uuid: str, shot_uuid: str) -> List[Dict[str, Any]]:
        view = self._hmb_analysis_preview_view(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        return copy.deepcopy(view.get("_analysis_preview", []))

    def _hmb_analysis_upstream_preview_sources_for(self, *, channel_uuid: str, shot_uuid: str) -> List[Dict[str, Any]]:
        view = self._hmb_analysis_preview_view(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        return copy.deepcopy(view.get("_analysis_upstream_preview", []))

    def _hmb_analysis_upstream_sources_for(self, *, channel_uuid: str, shot_uuid: str) -> List[Dict[str, Any]]:
        rows = self._hmb_prompt_shot_document(channel_uuid=channel_uuid, shot_uuid=shot_uuid,
            _analysis_sources_only=True, _analysis_upstream=True)["analysis_sources"]
        return [{key: value for key, value in row.items() if key not in {"path", "selector"}} for row in rows]

    def _hmb_analysis_upstream_reference_for(
        self, *, channel_uuid: str, shot_uuid: str, kind: str, source_id: str,
    ) -> Dict[str, Any]:
        rows = self._hmb_analysis_execution_rows(channel_uuid, shot_uuid,
            upstream=True, kind=kind, source_id=source_id)
        return self._hmb_find_analysis_reference(rows, kind, source_id)

    @staticmethod
    def _hmb_find_analysis_reference(rows, kind, source_id):
        matches = []
        for row in rows:
            if row["kind"] != kind:
                continue
            binding = "picker:" + _canonical_sha256([kind, row["selector"]])
            if source_id in (row["source_id"], binding):
                matches.append({**{k: v for k, v in row.items() if k != "selector"}, "source_binding": binding})
        return matches[0] if len(matches) == 1 else {}

    def _hmb_analysis_preview_exclusions_for(self, *, channel_uuid: str, shot_uuid: str) -> Dict[str, List[str]]:
        view = self._hmb_analysis_preview_view(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        return copy.deepcopy(view.get("_analysis_exclusions", {}))

    def _hmb_analysis_excluded_media_for(self, *, channel_uuid: Any, shot_uuid: Any) -> Dict[str, List[str]]:
        return self._hmb_prompt_shot_document(channel_uuid=channel_uuid, shot_uuid=shot_uuid,
            _analysis_exclusions_only=True)["analysis_excluded_media"]

    def _hmb_analysis_reference_for(
        self, *, channel_uuid: Any, shot_uuid: Any, kind: str, source_id: str,
    ) -> Dict[str, Any]:
        rows = self._hmb_analysis_execution_rows(channel_uuid, shot_uuid,
            kind=kind, source_id=source_id)
        return self._hmb_find_analysis_reference(rows, kind, source_id)

    def _hmb_available_prompt_shot_catalog(
        self,
        catalog: Any,
        current_shot: Any = None,
    ) -> List[Dict[str, Any]]:
        """Hide Shot UUIDs already assigned to another Prompt in this flow."""

        normalized_catalog = _normalize_shot_catalog(catalog)
        if not normalized_catalog:
            return []
        if self._hmb_shot_manager_enabled():
            return copy.deepcopy(normalized_catalog)
        current = _normalize_shot_selection(
            current_shot
            if isinstance(current_shot, dict)
            else self._current_state().get("shot")
        )
        channel_uuid = _clean_string(
            normalized_catalog[0].get("channel_uuid")
        )
        claimed: set[str] = set()
        try:
            from _hmb_shot_routing import _same_flow_nodes

            _flow_name, nodes = _same_flow_nodes(self)
        except Exception:
            nodes = []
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
            if (
                isinstance(subscription, dict)
                and subscription.get("participant_kind") == "prompt"
                and subscription.get("enabled")
                and subscription.get("channel_uuid") == channel_uuid
                and subscription.get("shot_uuid")
            ):
                claimed.add(_clean_string(subscription["shot_uuid"]))
        current_uuid = (
            current["shot_uuid"]
            if current["channel_uuid"] == channel_uuid
            else ""
        )
        return [
            copy.deepcopy(item)
            for item in normalized_catalog
            if item["shot_uuid"] not in claimed
            or item["shot_uuid"] == current_uuid
        ]

    def _hmb_filter_prompt_widget_write(self, value: Any, *, read=_parse_state) -> Dict[str, Any] | None:
        """Return a private normalized document after checking Shot ownership."""

        incoming = value if isinstance(value, dict) else read(value)
        if not isinstance(incoming, dict) or not incoming:
            return None
        # JSON parsing already produced a private document for this write.
        state = _normalize_state(copy.deepcopy(incoming) if isinstance(value, dict) else incoming)
        # Execution facades can override the state reader for a different Shot.
        current_state = self._current_state
        baseline = (current_state(read=read)
                    if getattr(current_state, "__func__", None) is HMBPromptLibrary._current_state
                    else current_state())
        if state.get("multi_shot_enabled"):
            state["shot_documents"] = {**_normalize_prompt_shot_documents(baseline.get("shot_documents")), **state["shot_documents"]}
        # A late UI edit can legitimately win one revision axis. Keep that
        # edit, but never import retired pages through either document merge.
        retired = getattr(self, "_hmb_retired_shot_keys", set())
        removed = retired.intersection(state["shot_documents"])
        for key in removed:
            del state["shot_documents"][key]
        if retired and _prompt_document_key(state.get("shot")) in retired:
            return _normalize_state(read(self._hmb_last_accepted_widget_state) or baseline)
        current = _normalize_shot_selection(baseline.get("shot"))
        image_asset = (
            state.get("image_asset")
            if isinstance(state.get("image_asset"), dict)
            else {}
        )
        source_catalog = _normalize_shot_catalog(
            image_asset.get("shot_catalog")
        )
        if not source_catalog:
            return state if removed else None
        available_catalog = self._hmb_available_prompt_shot_catalog(
            source_catalog,
            current,
        )
        available_uuids = {
            item["shot_uuid"] for item in available_catalog
        }
        requested = _normalize_shot_selection(state.get("shot"))
        rejected = requested["shot_uuid"] and requested["shot_uuid"] not in available_uuids
        if rejected:
            state["shot"] = (
                current
                if current["shot_uuid"] in available_uuids
                else _normalize_shot_selection({})
            )
        picker = (
            state.get("picker")
            if isinstance(state.get("picker"), dict)
            else {}
        )
        available_picker = [
            item
            for item in _normalize_shot_catalog(picker.get("shot_catalog"))
            if item["shot_uuid"] in available_uuids
        ]
        if (not rejected and available_catalog == image_asset.get("shot_catalog")
                and available_picker == picker.get("shot_catalog")):
            return state
        image_asset["shot_catalog"] = available_catalog
        state["image_asset"] = image_asset
        picker["shot_catalog"] = available_picker
        state["picker"] = picker
        return _normalize_state(state)

    def _hmb_post_registration_shot_discovery(self):
        """Discover publishers even when a saved selection precludes autoclaim."""
        return self._reconcile_shared_shot_edges()

    def _hmb_prepare_initial_shot_selection(self, shot_uuid: Any = "") -> None:
        """Capture ImageAsset's active UUID before accepting its first catalog."""

        if not bool(getattr(self, "_hmb_initial_shot_autoclaim_pending", False)):
            return
        current = _normalize_shot_selection(self._current_state().get("shot"))
        if current["channel_uuid"] or current["shot_uuid"]:
            self._hmb_initial_shot_autoclaim_pending = False
            return
        self._hmb_initial_shot_preferred_uuid = _clean_string(shot_uuid)

    def _hmb_finalize_initial_shot_discovery(self) -> None:
        """Read exact ImageAsset/VideoPicker outputs after managed edges exist."""

        if not bool(
            getattr(self, "_hmb_initial_shot_exact_refresh_pending", False)
        ):
            return
        self._hmb_initial_shot_exact_refresh_pending = False
        try:
            self._hmb_reconcile_shot_routing()
        except Exception:
            self._hmb_initial_shot_exact_refresh_pending = True
            raise

    def _hmb_reject_duplicate_shot_selection(
        self, reason: str = "duplicate_prompt_shot"
    ) -> Dict[str, Any]:
        """Return only this Prompt selector to Only after a 1:1 collision.

        Remote catalog choices and all manual Prompt rows remain durable.  The
        graph coordinator performs the subsequent edge reconciliation, so this
        narrow callback deliberately does not compile or publish PROMPT_OUT.
        """

        with self._hmb_sync_lock:
            current = self._current_state()
            current_image_asset = (
                current.get("image_asset")
                if isinstance(current.get("image_asset"), dict)
                else {}
            )
            current_picker = (
                current.get("picker")
                if isinstance(current.get("picker"), dict)
                else {}
            )
            image_catalog = self._hmb_available_prompt_shot_catalog(
                current_image_asset.get("shot_catalog", []),
                {},
            )
            image_catalog_routing = copy.deepcopy(
                current_image_asset.get("shot_catalog_routing", {})
            )
            available_uuids = {
                item["shot_uuid"] for item in image_catalog
            }
            picker_catalog = [
                item
                for item in _normalize_shot_catalog(
                    current_picker.get("shot_catalog", [])
                )
                if item["shot_uuid"] in available_uuids
            ]
            # Release exact upstream authority through the standard no-loss
            # disconnect paths. Selected remote rows may remain as ordinary
            # native content, while dormant manual rows are restored exactly.
            state = _apply_image_asset_payload(
                copy.deepcopy(current), {}, connected=False
            )
            state = _apply_picker_payload(state, {}, connected=False)
            state["shot"] = _normalize_shot_selection({})
            image_asset = (
                state.get("image_asset")
                if isinstance(state.get("image_asset"), dict)
                else {}
            )
            image_asset["shot_catalog"] = image_catalog
            image_asset["shot_catalog_routing"] = image_catalog_routing
            image_asset["shot_routing"] = {}
            state["image_asset"] = image_asset
            picker = (
                state.get("picker")
                if isinstance(state.get("picker"), dict)
                else {}
            )
            picker["shot_catalog"] = picker_catalog
            picker["shot_routing"] = {}
            state["picker"] = picker
            normalized = _normalize_state(state)
            self._hmb_current_shot_images = []
            self._hmb_current_shot_videos = []
            self._hmb_last_shot_context = {}
            self._hmb_last_agent_context_pair = {}
            self._hmb_shot_route_status = {
                "ok": False,
                "code": _clean_string(reason)[:128] or "duplicate_prompt_shot",
            }
            if normalized != current:
                self._hmb_compact_route_syncing = True
                try:
                    _set_parameter_value(
                        self, WIDGET_PARAMETER_NAME, _json_dumps(normalized)
                    )
                finally:
                    self._hmb_compact_route_syncing = False
            return self._hmb_shot_channel_subscription()

    @hmb_binding_mutation
    def _hmb_clear_shot_routing_catalog(
        self, reason: str = "publisher_unavailable"
    ) -> Dict[str, Any]:
        """Drop remote Shot authority without deleting independent content.

        The graph helper calls this when the ImageAsset publisher disappears or
        becomes ambiguous.  Restore dormant manual rows and immediately publish
        the resulting local-only Prompt/media generation so downstream nodes can
        never retain the removed publisher's Shot outputs.
        """

        with self._hmb_sync_lock:
            current = self._current_state()
            # Archive the live body before removing its channel projection; the
            # last local edit may be newer than the dormant UUID document.
            state = _normalize_state(copy.deepcopy(current))
            if _prompt_document_key(state.get("shot")) != "__unbound__":
                state = _store_prompt_shot_document(state)
            state = _apply_image_asset_payload(state, {}, connected=False)
            state = _apply_picker_payload(state, {}, connected=False)
            state["shot"] = _normalize_shot_selection({})
            image_asset = (
                state.get("image_asset")
                if isinstance(state.get("image_asset"), dict)
                else {}
            )
            image_asset["shot_catalog"] = []
            image_asset["shot_catalog_routing"] = {}
            image_asset["shot_routing"] = {}
            state["image_asset"] = image_asset
            picker = (
                state.get("picker")
                if isinstance(state.get("picker"), dict)
                else {}
            )
            picker["shot_catalog"] = []
            picker["shot_routing"] = {}
            state["picker"] = picker
            normalized = _normalize_state(state)
            if normalized != current:
                try:
                    previous_source_revision = max(
                        0,
                        int(current.get(SOURCE_SYNC_REVISION_KEY) or 0),
                    )
                except Exception:
                    previous_source_revision = 0
                normalized[SOURCE_SYNC_REVISION_KEY] = min(
                    MAX_SOURCE_SYNC_REVISION,
                    previous_source_revision + 1,
                )
                normalized = _normalize_state(normalized)
            self._hmb_current_shot_images = []
            self._hmb_current_shot_videos = []
            self._hmb_last_shot_context = {}
            self._hmb_last_agent_context_pair = {}
            self._hmb_shot_route_status = {
                "ok": False,
                "code": _clean_string(reason)[:128] or "publisher_unavailable",
            }
            if normalized != current:
                self._hmb_compact_route_syncing = True
                try:
                    _set_parameter_value(
                        self, WIDGET_PARAMETER_NAME, _json_dumps(normalized)
                    )
                finally:
                    self._hmb_compact_route_syncing = False
            # The widget setter above is deliberately non-recursive. Compile
            # the restored local/Only state explicitly and publish both media
            # caches before PROMPT_OUT as one paired Prompt generation. Empty
            # video ownership remains the valid [] no-video contract.
            self._sync_prompt_output_from_state(publish_shot_media=True)
            self._hmb_schedule_analysis_catalog_refresh()
            return self._hmb_shot_channel_subscription()

    @hmb_binding_mutation
    def _hmb_retire_shots(self, channel_uuid, shot_uuids):
        # The catalog callback has already captured the outgoing editor and
        # restored the survivor. Never project the deleted page onto that UUID.
        keys = {f"{channel_uuid}/{uid}" for uid in shot_uuids}
        with self._hmb_sync_lock:
            state = self._current_state()
            docs = state.get("shot_documents", {})
            self._hmb_retired_shot_keys.update(keys)
            for key in keys:
                self._hmb_prompt_shot_views.pop(key, None)
            self._hmb_set_prompt_completion(keys, False)
            if not keys.intersection(docs):
                return
            state["shot_documents"] = {key: doc for key, doc in docs.items() if key not in keys}
            state[SOURCE_SYNC_REVISION_KEY] = min(MAX_SOURCE_SYNC_REVISION, state[SOURCE_SYNC_REVISION_KEY] + 1)
            raw = _json_dumps(state)
            self._hmb_write_merged_prompt_state(raw)
            self.publish_update_to_parameter(WIDGET_PARAMETER_NAME, raw)

    @hmb_binding_mutation
    def _hmb_reconcile_shot_routing(
        self,
        routing_snapshot: Any = None,
        image_source_node: Any = None,
        picker_source_node: Any = None,
    ) -> Dict[str, Any]:
        """Helper hook for atomic auto-edge setup/reconciliation."""

        with self._hmb_sync_lock:
            if routing_snapshot is not None:
                state = self._current_state()
                current = _normalize_shot_selection(state.get("shot"))
                catalog = _validate_shot_routing_catalog(
                    routing_snapshot,
                    expected_channel_uuid=current["channel_uuid"],
                )
                image_asset = (
                    state.get("image_asset")
                    if isinstance(state.get("image_asset"), dict)
                    else {}
                )
                _assert_monotonic_shot_catalog(
                    self._routing_watermark_for_validation(
                        image_asset.get("shot_catalog_routing")
                    ),
                    catalog,
                )
                previous_catalog = _normalize_shot_catalog(
                    image_asset.get("shot_catalog")
                )
                selected_by_uuid = {
                    item["shot_uuid"]: list(item["selected_source_uids"])
                    for item in previous_catalog
                }
                if current["shot_uuid"]:
                    selected_by_uuid[current["shot_uuid"]] = list(
                        current["selected_source_uids"]
                    )
                full_compact_shots = [
                    {
                        "shot_uuid": item["shot_uuid"],
                        "channel_uuid": catalog["channel_uuid"],
                        "name": item["name"],
                        "number": item["number"],
                        # A compact callback may preserve a selection that was
                        # already proven by a full exact-source compile, but it
                        # can never introduce a source address itself.
                        "selected_source_uids": selected_by_uuid.get(
                            item["shot_uuid"], []
                        ),
                    }
                    for item in catalog["shots"]
                ]
                compact_shots = self._hmb_available_prompt_shot_catalog(
                    full_compact_shots,
                    current,
                )
                selected = next(
                    (
                        item for item in compact_shots
                        if item["shot_uuid"] == current["shot_uuid"]
                    ),
                    None,
                )
                initial_autoclaim = bool(
                    selected is None
                    and not current["channel_uuid"]
                    and not current["shot_uuid"]
                    and getattr(
                        self,
                        "_hmb_initial_shot_autoclaim_pending",
                        False,
                    )
                    and compact_shots
                )
                if initial_autoclaim:
                    preferred_uuid = _clean_string(
                        getattr(
                            self,
                            "_hmb_initial_shot_preferred_uuid",
                            "",
                        )
                    )
                    selected = next(
                        (
                            item for item in compact_shots
                            if item["shot_uuid"] == preferred_uuid
                        ),
                        compact_shots[0],
                    )
                if selected is None and state.get("multi_shot_enabled") and compact_shots:
                    selected = compact_shots[0]
                if selected is None:
                    # Blank recipients remain independently usable. The same
                    # fallback also handles deletion of the active UUID; the
                    # renumbered catalog stays available for a new explicit pick.
                    state = _select_prompt_shot_document(state, {})
                else:
                    state = _select_prompt_shot_document(state, selected)
                    image_asset = state["image_asset"]
                if initial_autoclaim:
                    self._hmb_initial_shot_autoclaim_pending = False
                    self._hmb_initial_shot_preferred_uuid = ""
                    self._hmb_initial_shot_exact_refresh_pending = True
                image_asset["shot_catalog"] = compact_shots
                image_asset["shot_catalog_routing"] = (
                    _catalog_routing_projection(catalog)
                )
                state["image_asset"] = image_asset
                normalized = _normalize_state(state)
                persisted = self._current_state()
                if normalized != persisted:
                    # A compact Shot catalog is backend source authority, not a
                    # local dashboard edit.  Without advancing the source
                    # revision, a retained-mode props echo can be rejected by
                    # the widget whenever a more recent local UI revision is
                    # present, leaving add/rename/delete options visibly stale.
                    # Keep the UI revision untouched and advance only the
                    # source watermark once for this accepted catalog
                    # generation.
                    try:
                        previous_source_revision = max(
                            0,
                            int(
                                persisted.get(SOURCE_SYNC_REVISION_KEY)
                                or 0
                            ),
                        )
                    except Exception:
                        previous_source_revision = 0
                    normalized[SOURCE_SYNC_REVISION_KEY] = min(
                        MAX_SOURCE_SYNC_REVISION,
                        previous_source_revision + 1,
                    )
                    normalized = _normalize_state(normalized)
                    # One compact callback is only a change signal/catalog
                    # refresh. Persist that small authority update now, then
                    # resolve the exact connected source snapshot through the
                    # latest-only source-burst scheduler below. This prevents
                    # a catalog/drag callback from waiting for full Prompt and
                    # downstream publication while still publishing the newest
                    # accepted generation automatically.
                    self._hmb_compact_route_syncing = True
                    try:
                        _set_parameter_value(
                            self,
                            WIDGET_PARAMETER_NAME,
                            _json_dumps(normalized),
                        )
                    finally:
                        self._hmb_compact_route_syncing = False
                    # Active UUID deletion is also an authoritative change.
                    # Queue it with media publication so the Prompt returns to
                    # Only and publishes empty Shot media without retaining the
                    # deleted Shot until the next unrelated edit. A Prompt that
                    # was already in Only receives choices only; asking it for
                    # exact source data before managed edges exist would erase
                    # the just-accepted catalog. The exact picker empty-
                    # selection path remains valid and produces
                    # SHOT_VIDEO_OUT=[] without an error.
                    if (
                        not initial_autoclaim
                        and (selected is not None or current["shot_uuid"])
                    ):
                        self._schedule_prompt_sync(
                            source_burst=True,
                            publish_shot_media=True,
                        )
                    self._hmb_schedule_analysis_catalog_refresh()
                return self._hmb_shot_channel_subscription()
            if image_source_node is None and picker_source_node is None:
                self._reconcile_connected_source_inputs_from_graph()
            current = self._current_state()
            state, images, videos, _image_exact, _picker_exact = (
                self._apply_exact_shot_routes(
                    current,
                    image_source_node=image_source_node,
                    picker_source_node=picker_source_node,
                )
            )
            self._hmb_current_shot_images = list(images)
            self._hmb_current_shot_videos = list(videos)
            if state != current:
                # Exact peer updates can precede the scheduled dashboard sync.
                # Publish new rows on the source clock so the editor accepts
                # their order even when the user hasn't edited a Prompt field.
                if state["images"] != current["images"] or state["videos"] != current["videos"]:
                    state[SOURCE_SYNC_REVISION_KEY] = min(
                        MAX_SOURCE_SYNC_REVISION, int(current.get(SOURCE_SYNC_REVISION_KEY) or 0) + 1
                    )
                _set_parameter_value(self, WIDGET_PARAMETER_NAME, _json_dumps(state))
            if _image_exact or _picker_exact:
                self._consume_routing_hydration_rebase()
            self._sync_prompt_output_from_state(publish_shot_media=True)
            self._hmb_schedule_analysis_catalog_refresh()
            return self._hmb_shot_channel_subscription()

    def _hmb_shot_routing_status(self, value: Any) -> None:
        if isinstance(value, dict):
            self._hmb_shot_route_status = copy.deepcopy(value)
            if not value.get("ok") or value.get("code") != "ready":
                self._hmb_verified_prompt_inputs = None

    def _hmb_prompt_inputs_match(self, verified: tuple | None) -> bool:
        if verified is None:
            return False
        channel, shot, asset, video = verified
        sources = self._hmb_connected_source_nodes
        status = getattr(self, "_hmb_shot_route_status", {})
        if (not status.get("ok") or status.get("code") != "ready"
                or asset is None or getattr(asset, "_hmb_node_deleted", False)
                or getattr(video, "_hmb_node_deleted", False)
                or getattr(self, "_hmb_node_deleted", False)
                or sources.get(SHOT_ASSET_INPUT_PARAMETER_NAME) is not asset
                or sources.get(SHOT_PICKER_INPUT_PARAMETER_NAME) is not video):
            return False
        owner = self._hmb_shot_channel_subscription()
        return owner["enabled"] and owner["channel_uuid"] == channel and owner["shot_uuid"] == shot

    def _hmb_confirm_prompt_input_topology(self, channel: str, shot: str, asset: Any, video: Any) -> None:
        """Reuse a completed pass only while its incoming wires and Shot still match."""
        self._hmb_verified_prompt_inputs = None
        verified = (channel, shot, asset, video)
        if self._hmb_prompt_inputs_match(verified):
            self._hmb_verified_prompt_inputs = verified

    def _reconcile_shared_shot_edges(self):
        if bool(getattr(self, "_hmb_node_deleted", False)) or self._hmb_shared_routing_in_progress:
            return
        try:
            from _hmb_shot_routing import reconcile_shot_routing
        except Exception:
            return
        try:
            self._hmb_shared_routing_in_progress = True
            # A whole-flow success can include an input which is still preparing.
            # Only the exact per-Prompt confirmation may mark our topology ready.
            self._hmb_verified_prompt_inputs = None
            result = reconcile_shot_routing(self)
        finally:
            self._hmb_shared_routing_in_progress = False
        if isinstance(result, dict) and bool(result.get("ok", True)):
            return result
        if not isinstance(result, dict):
            return
        self._hmb_verified_prompt_inputs = None
        node_prefix = _clean_string(getattr(self, "name", "")) + ":"
        failures = result.get("failures")
        own_failures = [
            _clean_string(item)
            for item in (failures if isinstance(failures, (list, tuple)) else [])
            if _clean_string(item).startswith(node_prefix)
        ]
        if own_failures:
            raise _ShotRoutingContractError("; ".join(own_failures))
        return result

    def _schedule_post_hydration_shot_reconcile(self) -> bool:
        """Re-run same-flow routing after the serialized selector is restored."""

        try:
            from _hmb_shot_routing import schedule_post_hydration_reconcile
            return bool(schedule_post_hydration_reconcile(self))
        except Exception:
            return False

    def _hmb_apply_prompt_section_resize(self, command: dict[str, Any]) -> None:
        """Persist the section drag through the current canvas's native metadata."""
        height = command.get("height")
        if type(height) is not int or not 0 < height <= _PROMPT_NODE_MAX_RESIZE:
            return
        try:
            from griptape_nodes.retained_mode.events.node_events import SetNodeMetadataRequest
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

            engine = GriptapeNodes.get_instance()
            workflow = engine.current_workflow_or_none()
            if workflow is None or engine.node_manager.get_node_by_name_in(workflow, self.name) is not self:
                return
            recorded = self.metadata.get("size")
            size = dict(recorded) if isinstance(recorded, dict) else {}
            # An inner handle may extend the shell, never undo a larger native
            # resize that has arrived while its widget update was in flight.
            current_height = size.get("height")
            if type(current_height) in {int, float} and math.isfinite(current_height) and current_height >= height:
                return
            width = size.get("width")
            if type(width) not in {int, float} or not math.isfinite(width) or width <= 0:
                measured_width = command.get("width")
                size["width"] = (
                    measured_width if type(measured_width) is int and 0 < measured_width <= _PROMPT_NODE_MAX_RESIZE
                    else PROMPT_START_WIDTH
                )
            size["height"] = height
            result = workflow.handle_request(SetNodeMetadataRequest(node_name=self.name, metadata={"size": size}))
            if not result.succeeded():
                _LOGGER.warning("HMB Prompt section resize could not update native node metadata")
        except Exception as exc:
            _diagnostic_exception("HMB Prompt native section resize failed", exc)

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
        """Reconcile real source caches after initial Prompt hydration writes."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return

        if param_name == SHOT_PICKER_INPUT_PARAMETER_NAME:
            value = _migrate_shot_picker_input_value(value)

        parent_setter = getattr(super(), "set_parameter_value")
        is_widget_write = param_name == WIDGET_PARAMETER_NAME
        if is_widget_write and (isinstance(value, dict) or (
                isinstance(value, str) and any(schema in value[:72] for schema in (
                    "hmb-prompt-image-order-v1", _PROMPT_IMAGE_LINK_DISMISS_SCHEMA)))):
            request = value if isinstance(value, dict) else _parse_state(value)
            if request.get("schema") == _PROMPT_IMAGE_LINK_DISMISS_SCHEMA:
                if not initial_setup:
                    self._hmb_dismiss_image_link_notice(request)
                return
            if request.get("schema") == "hmb-prompt-image-order-v1":
                if initial_setup:
                    return
                current = self._current_state()
                shot = current["shot"]
                sources = getattr(self, "_hmb_connected_source_nodes", {})
                publisher = sources.get(SHOT_ASSET_INPUT_PARAMETER_NAME) or sources.get(IMAGE_ASSET_INPUT_PARAMETER_NAME)
                move = getattr(publisher, "_hmb_move_prompt_image", None)
                if (getattr(self, "lock", False) or not callable(move) or self._hmb_manual_rebind_pending()
                        or shot["shot_uuid"] != request.get("shot") or shot["channel_uuid"] != request.get("channel")):
                    raise ValueError("현재 프롬프트와 연결된 샷에서 이미지를 이동하세요.")
                from _hmb_shot_routing import assert_shot_editable
                assert_shot_editable(self, shot["channel_uuid"], shot["shot_uuid"])
                move(request)
                return
        if is_widget_write and _is_retired_analysis_pick(value):
            return
        resize_request = None
        resize_shot_key = None
        image_notice_dismissal = None
        if is_widget_write and (
            (isinstance(value, dict) and _PROMPT_NODE_RESIZE_COMMAND in value)
            or (isinstance(value, str) and _PROMPT_NODE_RESIZE_COMMAND in value)
        ):
            incoming = _parse_state(value)
            if _PROMPT_NODE_RESIZE_COMMAND in incoming:
                incoming = dict(incoming)
                command = incoming.pop(_PROMPT_NODE_RESIZE_COMMAND)
                value = incoming if isinstance(value, dict) else _json_dumps(incoming)
                revisions = self._widget_revision_pair(incoming)
                if (
                    not initial_setup
                    and isinstance(command, dict)
                    and revisions
                    and revisions[1] > self._hmb_last_accepted_widget_revisions[1]
                ):
                    resize_request = command
                    resize_shot_key = _prompt_document_key(incoming.get("shot"))
        if (is_widget_write and not initial_setup and not getattr(self, "_hmb_ui_syncing", False)
                and not getattr(self, "_hmb_compact_route_syncing", False)
                and self._hmb_apply_manual_rebind(value)):
            return
        # Routing inspection and baseline admission read the same saved wire.
        # Keep its decoded document private to this one synchronous setter.
        hydrated = None
        if is_widget_write and initial_setup:
            # An older workflow may intentionally restore its original UUIDs.
            self._hmb_retired_shot_keys = set()
            self._hmb_verified_prompt_inputs = None
            self._hmb_refresh_media_preview_sources()
            self._hmb_initial_shot_autoclaim_pending = False
            self._hmb_initial_shot_preferred_uuid = ""
            self._hmb_initial_shot_exact_refresh_pending = False
            if type(value) is str:
                hydrated = _parse_state(value)
            self._arm_routing_hydration_rebase(hydrated if hydrated is not None else value)
            # Constructor-time caches describe the default dashboard, not the
            # state the host is about to hydrate. Invalidate the pair here so a
            # same-looking visible document can never reuse an older private
            # USER DESCRIPTION/video envelope.
            if hasattr(self, "_hmb_sync_lock"):
                self._hmb_compile_cache_epoch = int(getattr(self, "_hmb_compile_cache_epoch", 0)) + 1
                self._hmb_compiled_prompt_pairs = {}
                self._hmb_prompt_shot_views = {}
                self._hmb_last_prompt_semantic_fingerprint = ""
                self._hmb_last_prompt_output = None
                self._hmb_last_machine_prompt_output = None
                self._hmb_last_shot_context = {}
        guarded_widget_write = bool(
            is_widget_write
            and not initial_setup
            and not getattr(self, "_hmb_ui_syncing", False)
            and not getattr(self, "_hmb_restoring_widget_state", False)
        )
        reconcile_revision_axes = bool(
            is_widget_write
            and not initial_setup
            and not getattr(self, "_hmb_restoring_widget_state", False)
        )
        read = _prompt_write_reader() if guarded_widget_write and type(value) is str else _parse_state
        if reconcile_revision_axes:
            value = self._merge_widget_revision_axes(value, read=read)
        if guarded_widget_write and self._widget_state_write_is_stale(read(value) if type(value) is str else value):
            # A stale request can arrive either before or after the host has
            # assigned its raw parameter value. Restore the accepted canonical
            # baseline in both cases and never compile the older selection.
            self._restore_accepted_widget_state()
            return
        filtered_state = None
        if guarded_widget_write:
            filtered_state = self._hmb_filter_prompt_widget_write(value, read=read)
            if isinstance(filtered_state, dict):
                value = _json_dumps(filtered_state)
            self._hmb_check_locked_prompt_documents(value)
            before = read(getattr(self, "_hmb_last_accepted_widget_state", "")) or self._current_state()
            if resize_request is not None and (
                _prompt_document_key(before.get("shot")) != resize_shot_key
                or _prompt_document_key(_parse_state(value).get("shot")) != resize_shot_key
            ):
                self._restore_accepted_widget_state()
                return
            if before.get("image_link_notices"):
                after = _normalize_state(value if isinstance(value, dict) else _parse_state(value))
                if _prompt_document_key(before["shot"]) == _prompt_document_key(after["shot"]):
                    removed_notices = {n["uid"] for n in before["image_link_notices"]} - {n["uid"] for n in after.get("image_link_notices", [])}
                    sources = getattr(self, "_hmb_connected_source_nodes", {})
                    source = sources.get(SHOT_ASSET_INPUT_PARAMETER_NAME) or sources.get(IMAGE_ASSET_INPUT_PARAMETER_NAME)
                    share = getattr(source, "_hmb_update_shot_link_notices", None)
                    if removed_notices and callable(share):
                        image_notice_dismissal = (share, before["shot"]["channel_uuid"],
                                                  before["shot"]["shot_uuid"], removed_notices)
            if any(row.get("asset_source_unavailable") for row in before["images"]):
                after = _normalize_state(value if isinstance(value, dict) else _parse_state(value))
                if _prompt_document_key(before["shot"]) == _prompt_document_key(after["shot"]):
                    removed = {_image_asset_row_uid(row) for row in before["images"] if row.get("asset_source_unavailable")}
                    removed.difference_update(_image_asset_row_uid(row) for row in after["images"])
                    sources = getattr(self, "_hmb_connected_source_nodes", {})
                    source = sources.get(SHOT_ASSET_INPUT_PARAMETER_NAME) or sources.get(IMAGE_ASSET_INPUT_PARAMETER_NAME)
                    dismiss = getattr(source, "_hmb_dismiss_unavailable_prompt_images", None)
                    if removed and callable(dismiss):
                        dismiss(before["shot"]["channel_uuid"], before["shot"]["shot_uuid"], removed)

        previous_widget_state = self._hmb_authoring_cache.serialized
        previous_authoring = self._hmb_authoring_cache.checkpoint() if is_widget_write else None
        previous_ui_only_write = getattr(self, "_hmb_ui_only_widget_write", False)
        self._hmb_ui_only_widget_write = bool(guarded_widget_write and previous_widget_state
            and (_prompt_page_only_write(previous_widget_state, value, read=read)
                 or _prompt_same_authoring_write(previous_widget_state, value)))
        if is_widget_write:
            baseline = filtered_state if self._hmb_ui_only_widget_write else None
            if hydrated:
                baseline = _normalize_state(hydrated)
            self._accept_widget_state_baseline(value, normalized=baseline)
            self._hmb_widget_write_in_progress = True
        try:
            if ParameterMode is None:
                parent_setter(param_name, value)
            else:
                parent_setter(
                    param_name,
                    value,
                    initial_setup=initial_setup,
                    emit_change=emit_change,
                    skip_before_value_set=skip_before_value_set,
                )
        except Exception:
            if is_widget_write:
                self._hmb_authoring_cache.restore(previous_authoring)
            raise
        finally:
            if is_widget_write:
                self._hmb_widget_write_in_progress = False
            self._hmb_ui_only_widget_write = previous_ui_only_write
        if image_notice_dismissal:
            share, channel_uuid, shot_uuid, removed_notices = image_notice_dismissal
            share(channel_uuid, shot_uuid, dismiss=removed_notices)
        if guarded_widget_write and emit_change and resize_request is not None:
            self._hmb_apply_prompt_section_resize(resize_request)
        if is_widget_write and initial_setup and not getattr(self, "_hmb_node_deleted", False):
            # A legacy save replays its runtime badges before the document.
            # Recheck them now, even if graph migration defers reconciliation.
            self._hmb_shot_edit_locks_changed(restoring=True)
        if (
            not initial_setup
            or param_name
            not in {
                WIDGET_PARAMETER_NAME,
                PICKER_INPUT_PARAMETER_NAME,
                IMAGE_ASSET_INPUT_PARAMETER_NAME,
                SHOT_ASSET_INPUT_PARAMETER_NAME,
                SHOT_PICKER_INPUT_PARAMETER_NAME,
                SOUND_INPUT_PARAMETER_NAME,
            }
            or getattr(self, "_hmb_hydration_reconciling", False)
            or not hasattr(self, "_hmb_sync_lock")
        ):
            return
        try:
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore
            loop = GriptapeNodes.EventManager().event_loop
            defer = loop is not None and loop.is_running()
        except Exception:
            defer = False
        if defer:
            # Every raw parameter and authoring baseline is already durable.
            # The identity-bound native hydration callback observes the newest
            # combined values once, after this synchronous replay has finished.
            self._hmb_initial_source_hydration_pending = True
            if self._schedule_post_hydration_shot_reconcile():
                return
            # A running loop alone does not guarantee that a callback was
            # accepted. Keep unscheduled hydration on the synchronous path.
            self._hmb_initial_source_hydration_pending = False
        self._reconcile_initial_prompt_hydration(schedule_after=not defer)

    def _reconcile_initial_prompt_hydration(
        self, *, schedule_after: bool = True, on_preparing: Callable[[], None] | None = None,
    ) -> bool:
        if self._hmb_node_deleted or getattr(self, "_hmb_hydration_reconciling", False):
            return False
        self._hmb_initial_source_hydration_pending = False
        pending_media_publication = False
        committed = False
        try:
            self._hmb_hydration_reconciling = True
            if self._reconcile_connected_source_inputs_from_graph():
                image_source = getattr(self, "_hmb_registered_image_shot_source", None)
                if image_source is not None:
                    self._hmb_receive_image_shot_link_notices(image_source)
                pending_media_publication = bool(
                    getattr(self, "_hmb_sync_publish_shot_media_pending", False)
                )
                self._sync_prompt_output_now(
                    allow_picker_hydration_pending=True
                )
                committed = not bool(
                    getattr(self, "_hmb_picker_route_hydration_pending", False)
                )
        except Exception as exc:
            if _source_is_preparing(exc):
                try:
                    self._schedule_prompt_sync(
                        source_burst=True,
                        publish_shot_media=pending_media_publication,
                    )
                    if on_preparing is not None:
                        on_preparing()
                except Exception as retry_exc:
                    _diagnostic_exception("Initial source preparation retry scheduling failed", retry_exc)
            else:
                _diagnostic_exception(
                    "Initial connected source hydration reconciliation failed",
                    exc,
                )
        finally:
            self._hmb_hydration_reconciling = False
            if schedule_after:
                self._schedule_post_hydration_shot_reconcile()
        return committed

    def _hmb_post_hydration_state_restore(self) -> None:
        self._flush_initial_prompt_hydration()
        self._hmb_refresh_media_preview_sources()
        self._hmb_shot_edit_locks_changed(restoring=True)

    def _flush_initial_prompt_hydration(self) -> bool:
        with self._hmb_sync_lock:
            if not self._hmb_node_deleted and getattr(self, "_hmb_initial_source_hydration_pending", False):
                return self._reconcile_initial_prompt_hydration()
        return False

    def _current_state(self, *, read=_parse_state) -> Dict[str, Any]:
        self._ensure_prompt_output()
        state = read(_get_parameter_raw(self, WIDGET_PARAMETER_NAME))
        if not state:
            state = _default_widget_state()
        return state

    @staticmethod
    def _widget_revision_pair(value: Any) -> tuple[int, int] | None:
        state = value if isinstance(value, dict) else _parse_state(value)
        if not isinstance(state, dict) or not state:
            return None

        def bounded_revision(key: str) -> int:
            try:
                revision = int(state.get(key) or 0)
            except Exception:
                revision = 0
            return max(0, min(MAX_SOURCE_SYNC_REVISION, revision))

        return (
            bounded_revision(SOURCE_SYNC_REVISION_KEY),
            bounded_revision(UI_EDIT_REVISION_KEY),
        )

    def _merge_widget_revision_axes(self, value: Any, *, read=_parse_state) -> Any:
        """Resolve crossed source/UI clocks without dropping either writer."""

        incoming = value if isinstance(value, dict) else read(value)
        accepted = read(
            getattr(self, "_hmb_last_accepted_widget_state", None)
        )
        incoming_pair = self._widget_revision_pair(incoming)
        accepted_pair = self._widget_revision_pair(accepted)
        if incoming_pair is None or accepted_pair is None:
            return value
        incoming_source, incoming_ui = incoming_pair
        accepted_source, accepted_ui = accepted_pair
        source_is_newer = incoming_source > accepted_source
        ui_is_newer = incoming_ui > accepted_ui
        crossed = (source_is_newer and incoming_ui < accepted_ui) or (
            ui_is_newer and incoming_source < accepted_source
        )
        source_advanced_without_ui = bool(
            source_is_newer and incoming_ui <= accepted_ui
        )
        if not (crossed or source_advanced_without_ui):
            return value
        if (source_is_newer and incoming_ui == accepted_ui
                and isinstance(value, str)
                and value is getattr(self, "_hmb_source_widget_publication", None)
                and _prompt_document_key(incoming.get("shot")) == _prompt_document_key(accepted.get("shot"))):
            # This exact value was projected by the backend from the current
            # editor generation. Reapplying the old UI here undoes Picker's
            # remap or detach restore. A newer UI epoch still merges below.
            return value
        source_state = incoming if source_is_newer else accepted
        ui_state = incoming if ui_is_newer else accepted
        if source_advanced_without_ui:
            ui_state = accepted
        restored = (getattr(self, "_hmb_restored_external_rows", None)
                    if source_is_newer and incoming_ui == accepted_ui
                    and getattr(self, "_hmb_ui_syncing", False)
                    and _prompt_document_key(incoming.get("shot")) == _prompt_document_key(accepted.get("shot"))
                    else None)
        merged = _merge_prompt_revision_axes(
            source_state, ui_state, restored_external_rows=restored,
            restored_image_aliases=getattr(self, "_hmb_legacy_image_aliases", None),
        )
        return merged if isinstance(value, dict) else _json_dumps(merged)

    def _accept_widget_state_baseline(self, value: Any, *, normalized=None) -> None:
        # The filtered UI or decoded hydration document belongs to this setter.
        if not isinstance(normalized, dict):
            state = value if isinstance(value, dict) else _parse_state(value)
            if not isinstance(state, dict) or not state:
                return
            normalized = _normalize_state(state)
        self._hmb_authoring_cache.accept(value, normalized)
        self._seed_source_fingerprint_baseline_from_state(normalized)

    def _seed_source_fingerprint_baseline_from_state(
        self,
        state: Dict[str, Any],
    ) -> None:
        """Seed restored source identities before host setter hooks can sync.

        The real Griptape setter invokes ``after_value_set`` synchronously.
        During workflow hydration, HMB_UI_STATE is commonly assigned before the
        corresponding connected input cache.  Record only a private identity
        sentinel here; once that raw source arrives, `_write_dashboard_state`
        verifies it against the persisted run/selection and consumes it without
        creating a false source revision.
        """

        fingerprints = getattr(self, "_hmb_source_input_fingerprints", None)
        if not isinstance(fingerprints, dict):
            return
        disconnected_fingerprint = _connected_source_fingerprint({}, False)
        picker = state.get("picker")
        if (
            isinstance(picker, dict)
            and bool(picker.get("enabled"))
            and fingerprints.get(PICKER_INPUT_PARAMETER_NAME)
            == disconnected_fingerprint
        ):
            fingerprints[PICKER_INPUT_PARAMETER_NAME] = (
                "persisted-picker:"
                + _clean_string(picker.get("run_id"))
                + ":"
                + _clean_string(picker.get("selection_id"))
            )
        image_asset = state.get("image_asset")
        if (
            isinstance(image_asset, dict)
            and bool(image_asset.get("enabled"))
            and fingerprints.get(IMAGE_ASSET_INPUT_PARAMETER_NAME)
            == disconnected_fingerprint
        ):
            fingerprints[IMAGE_ASSET_INPUT_PARAMETER_NAME] = (
                "persisted-image-asset:"
                + _clean_string(image_asset.get("selection_id"))
                + ":"
                + _clean_string(image_asset.get("project_uid"))
                + ":"
                + _clean_string(image_asset.get("project_id"))
            )

    def _widget_state_write_is_stale(self, value: Any) -> bool:
        incoming = self._widget_revision_pair(value)
        if incoming is None or self._hmb_last_accepted_widget_state is None:
            return False
        accepted_source, accepted_ui = self._hmb_last_accepted_widget_revisions
        incoming_source, incoming_ui = incoming
        if (incoming_source, incoming_ui) == (accepted_source, accepted_ui):
            # Equal clocks are acknowledgements, never a second writer turn.
            # Accept the exact canonical echo, but reject any semantic
            # divergence: retained-mode hosts can replay an older local payload
            # after a newer edit while carrying the same revision pair.
            incoming_state = (
                value if isinstance(value, dict) else _parse_state(value)
            )
            accepted_state = _parse_state(self._hmb_last_accepted_widget_state)
            if not isinstance(incoming_state, dict) or not incoming_state:
                return True
            if not isinstance(accepted_state, dict) or not accepted_state:
                return False
            return _normalize_state(incoming_state) != _normalize_state(
                accepted_state
            )
        return bool(
            incoming_source <= accepted_source
            and incoming_ui <= accepted_ui
        )

    def _restore_accepted_widget_state(self) -> None:
        cached = self._hmb_last_accepted_widget_state
        if cached is None:
            return
        parent_setter = getattr(super(), "set_parameter_value", None)
        if not callable(parent_setter):
            return
        try:
            self._hmb_restoring_widget_state = True
            if ParameterMode is None:
                parent_setter(WIDGET_PARAMETER_NAME, cached)
            else:
                parent_setter(
                    WIDGET_PARAMETER_NAME,
                    cached,
                    initial_setup=False,
                    emit_change=False,
                    skip_before_value_set=True,
                )
        finally:
            self._hmb_restoring_widget_state = False

    def _write_dashboard_state(
        self,
        *,
        allow_picker_hydration_pending: bool = False,
    ) -> Dict[str, Any]:
        if getattr(self, "_hmb_ui_syncing", False):
            return self._current_state()
        try:
            self._hmb_ui_syncing = True
            self._hmb_restored_external_rows = set()
            graph_sources_authoritative = (
                self._reconcile_connected_source_inputs_from_graph()
            )
            raw_widget_value = _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
            current_state = self._current_state()
            state = _normalize_state(current_state)
            source_sync_revision = int(state.get(SOURCE_SYNC_REVISION_KEY) or 0)
            state_before_source_sync = _json_dumps(state)
            source_state_before_sync: Dict[str, Any] | None = None
            previous_source_fingerprints = getattr(
                self,
                "_hmb_source_input_fingerprints",
                {},
            )
            (
                state,
                shot_images,
                shot_videos,
                image_exact,
                picker_exact,
            ) = self._apply_exact_shot_routes(
                state,
                allow_picker_hydration_pending=(
                    allow_picker_hydration_pending
                ),
                already_normalized=True,
                show_unavailable_images=True,
            )
            if any(row.get("asset_source_unavailable") for row in state["images"]):
                self._hmb_current_shot_images = []
                key = _prompt_document_key(state["shot"])
                if self._hmb_prompt_shot_views.pop(key, None) is not None:
                    self._hmb_set_prompt_completion([key], False)
                    self._hmb_invalidate_agent_stages([key])
                if state != current_state:
                    state[SOURCE_SYNC_REVISION_KEY] = min(MAX_SOURCE_SYNC_REVISION, source_sync_revision + 1)
                    _set_parameter_value(self, WIDGET_PARAMETER_NAME, _json_dumps(state))
                return state
            picker_route_hydration_pending = bool(
                getattr(self, "_hmb_picker_route_hydration_pending", False)
            )
            self._hmb_prompt_pair_waiting_for_picker = picker_route_hydration_pending
            if not picker_route_hydration_pending:
                self._hmb_current_shot_images = list(shot_images)
                self._hmb_current_shot_videos = list(shot_videos)
            image_asset_payload = _parse_image_asset_payload(
                _get_parameter_raw(self, IMAGE_ASSET_INPUT_PARAMETER_NAME)
            )
            image_asset_connected = bool(
                getattr(self, "_hmb_image_asset_connected", False)
                or image_asset_payload
            )
            pending_image_asset_hydration = bool(
                not graph_sources_authoritative
                and not image_asset_connected
                and not image_asset_payload
                and str(
                    previous_source_fingerprints.get(
                        IMAGE_ASSET_INPUT_PARAMETER_NAME,
                        "",
                    )
                ).startswith("persisted-image-asset:")
            )
            if not pending_image_asset_hydration and not image_exact:
                state = _apply_image_asset_payload(
                    state,
                    image_asset_payload,
                    connected=image_asset_connected,
                )
            picker_payload = _parse_picker_payload(_get_parameter_raw(self, PICKER_INPUT_PARAMETER_NAME))
            picker_connected = bool(getattr(self, "_hmb_picker_connected", False) or picker_payload)
            pending_picker_hydration = bool(
                picker_route_hydration_pending
                or (
                    not graph_sources_authoritative
                    and not picker_connected
                    and not picker_payload
                    and str(
                        previous_source_fingerprints.get(
                            PICKER_INPUT_PARAMETER_NAME,
                            "",
                        )
                    ).startswith("persisted-picker:")
                )
            )
            image_fingerprint_payload = (
                {"shot_routing": state["image_asset"].get("shot_routing", {})}
                if image_exact
                else image_asset_payload
            )
            picker_fingerprint_payload = (
                {"shot_routing": state["picker"].get("shot_routing", {})}
                if picker_exact
                else picker_payload
            )
            image_fingerprint_connected = image_exact or image_asset_connected
            picker_fingerprint_connected = picker_exact or picker_connected
            source_input_fingerprints = {
                SOUND_INPUT_PARAMETER_NAME: _connected_source_fingerprint(
                    getattr(self, "_hmb_connected_sound_snapshot", {}) if state.get("sound_connection") else {},
                    bool(state.get("sound_connection", {}).get("enabled"))),
                IMAGE_ASSET_INPUT_PARAMETER_NAME: (
                    previous_source_fingerprints.get(
                        IMAGE_ASSET_INPUT_PARAMETER_NAME,
                        _connected_source_fingerprint({}, False),
                    )
                    if pending_image_asset_hydration
                    else _connected_source_fingerprint(
                        image_fingerprint_payload,
                        image_fingerprint_connected,
                    )
                ),
                PICKER_INPUT_PARAMETER_NAME: (
                    previous_source_fingerprints.get(
                        PICKER_INPUT_PARAMETER_NAME,
                        _connected_source_fingerprint({}, False),
                    )
                    if pending_picker_hydration
                    else _connected_source_fingerprint(
                        picker_fingerprint_payload,
                        picker_fingerprint_connected,
                    )
                ),
            }
            source_payloads = {
                SOUND_INPUT_PARAMETER_NAME: getattr(self, "_hmb_connected_sound_snapshot", {}) if state.get("sound_connection") else {},
                IMAGE_ASSET_INPUT_PARAMETER_NAME: image_fingerprint_payload,
                PICKER_INPUT_PARAMETER_NAME: picker_fingerprint_payload,
            }
            source_connections = {
                SOUND_INPUT_PARAMETER_NAME: bool(state.get("sound_connection", {}).get("enabled")),
                IMAGE_ASSET_INPUT_PARAMETER_NAME: image_fingerprint_connected,
                PICKER_INPUT_PARAMETER_NAME: picker_fingerprint_connected,
            }
            upstream_source_changed = False
            for name, fingerprint in source_input_fingerprints.items():
                previous_fingerprint = previous_source_fingerprints.get(name)
                if previous_fingerprint == fingerprint:
                    continue
                disconnected_fingerprint = _connected_source_fingerprint(
                    {}, False
                )
                may_establish_hydrated_baseline = bool(
                    (
                        previous_fingerprint == disconnected_fingerprint
                        or str(previous_fingerprint or "").startswith(
                            "persisted-"
                        )
                    )
                )
                if may_establish_hydrated_baseline and source_state_before_sync is None:
                    # The exact-route projector can edit its normalized input.
                    # Recover the pre-sync snapshot only for an actual baseline
                    # comparison instead of cloning every large dashboard.
                    source_state_before_sync = _parse_state(state_before_source_sync)
                establishes_hydrated_baseline = bool(
                    may_establish_hydrated_baseline
                    and _source_identity_already_applied(
                        source_state_before_sync,
                        name,
                        source_payloads[name],
                        source_connections[name],
                    )
                )
                if not establishes_hydrated_baseline:
                    upstream_source_changed = True
            if not pending_picker_hydration and not picker_exact:
                state = _apply_picker_payload(
                    state,
                    picker_payload,
                    connected=picker_connected,
                )
            if not picker_exact and not picker_connected:
                self._remember_deleted_picker_projection(state)
            # The visible body is already the durable active document. Source
            # enrichment must not rewrite its dormant JSON copy on every
            # compile: a local select echo would otherwise acquire unrelated
            # backend-only fields/revisions. Switches and explicit UI writes
            # retain document snapshots; execution reads capture the current
            # visible body before reading another UUID.
            route_content = getattr(self, "_hmb_validated_route_content", {})
            if (route_content
                    and route_content == getattr(self, "_hmb_dashboard_route_content", None)
                    and _dashboard_without_route_clocks(state)
                        == _dashboard_without_route_clocks(current_state)):
                # Preparing five exact Shot views advances the publishers'
                # private view clocks. Those reads must not dirty/remount this
                # dashboard and recursively schedule another five-view refresh.
                # Keep the last published UI proof only after current snapshots
                # passed every identity, hash, media and monotonicity check.
                state = current_state
            self._hmb_dashboard_route_content = dict(route_content)
            serialized_state = _json_dumps(state)
            source_application_changed_state = (
                serialized_state != state_before_source_sync
            )
            recovered_image_source = any(row.get("asset_source_unavailable") for row in current_state["images"])
            # A late editor echo can restore an empty or older visible list at
            # the same upstream fingerprint. Publish its repaired row order
            # with a fresh clock so the widget can acknowledge this update.
            repaired_image_order = source_application_changed_state and [
                _image_asset_row_uid(row) for row in state["images"] if row.get("asset_managed")
            ] != [
                _image_asset_row_uid(row) for row in current_state["images"] if row.get("asset_managed")
            ]
            if (upstream_source_changed or recovered_image_source or repaired_image_order) and source_application_changed_state:
                state[SOURCE_SYNC_REVISION_KEY] = min(
                    MAX_SOURCE_SYNC_REVISION,
                    source_sync_revision + 1,
                )
                serialized_state = _json_dumps(state)
            # A widget edit has already stored its complete canonical state before
            # this deferred synchronization runs. Writing the same value back
            # produces a second frontend props update and can remount the full
            # dashboard after a local select/Range change. Keep canonicalization
            # and Picker synchronization authoritative, but publish the widget
            # parameter only when either operation actually changed its value.
            if state != current_state or not isinstance(raw_widget_value, str):
                self._hmb_source_widget_publication = serialized_state
                try:
                    _set_parameter_value(self, WIDGET_PARAMETER_NAME, serialized_state)
                finally:
                    self._hmb_source_widget_publication = None
                accepted = getattr(self, "_hmb_last_accepted_widget_state", None)
                if isinstance(accepted, str) and accepted != serialized_state:
                    # The host setter may have merged a newer authoring edit.
                    # Publish the same document the active editor now owns.
                    state = self._current_state()
            if (
                (image_exact or picker_exact)
                and not picker_route_hydration_pending
            ):
                self._consume_routing_hydration_rebase()
            self._hmb_source_input_fingerprints = source_input_fingerprints
            return state
        finally:
            self._hmb_restored_external_rows = set()
            self._hmb_ui_syncing = False

    def _hmb_dismiss_image_link_notice(self, request):
        fields = {"channel", "shot", "publisher", "uid", "label", "path"}
        if set(request) != fields | {"schema"} or any(not isinstance(request[key], str) for key in fields):
            raise ValueError("이전 연결 삭제 요청을 확인하세요.")
        notices = _image_link_notices([request])
        if not notices or any(notices[0][key] != request[key] for key in ("uid", "label", "path")):
            raise ValueError("이전 연결 정보를 확인하세요.")
        state = self._current_state()
        shot = state["shot"]
        channel_uuid, shot_uuid = request["channel"], request["shot"]
        sources = getattr(self, "_hmb_connected_source_nodes", {})
        source = sources.get(SHOT_ASSET_INPUT_PARAMETER_NAME) or sources.get(IMAGE_ASSET_INPUT_PARAMETER_NAME)
        dismiss = getattr(source, "_hmb_dismiss_prompt_image_link", None)
        if (getattr(self, "lock", False) or self._hmb_manual_rebind_pending() or not callable(dismiss)
                or (channel_uuid, shot_uuid) != (shot["channel_uuid"], shot["shot_uuid"])
                or not channel_uuid or not shot_uuid):
            raise ValueError("현재 프롬프트와 연결된 샷을 확인하세요.")
        from _hmb_shot_routing import assert_shot_editable
        assert_shot_editable(self, channel_uuid, shot_uuid)
        notice = notices[0]
        dismiss(request, notice, legacy_visible=notice in state.get("image_link_notices", ()))
        self._hmb_receive_image_shot_link_notices(source, channel_uuid, {shot_uuid})

    def _hmb_receive_image_shot_link_notices(self, image_source, channel_uuid="", shot_uuids=()) -> None:
        """Project only the shared history for the affected Shot documents."""
        read_history = getattr(image_source, "_hmb_shot_link_notice_projection", None)
        if not callable(read_history):
            return
        workflow = getattr(self, "workflow", None)
        engine = getattr(workflow, "engine", None)

        def apply():
            bind = getattr(engine, "bind_workflow", None)
            with bind(workflow) if callable(bind) else nullcontext(), self._hmb_sync_lock:
                sources = getattr(self, "_hmb_connected_source_nodes", {})
                connected_image = sources.get(SHOT_ASSET_INPUT_PARAMETER_NAME) or sources.get(IMAGE_ASSET_INPUT_PARAMETER_NAME)
                if (self._hmb_node_deleted or connected_image is not image_source
                        or self._hmb_manual_rebind_pending()):
                    return
                state = self._current_state()
                active = _prompt_document_key(state["shot"])
                documents = state["shot_documents"]
                owner_channel, scope = channel_uuid, shot_uuids
                if not owner_channel:
                    owner_channel = state["shot"]["channel_uuid"]
                    if not owner_channel:
                        return
                    scope = {key.split("/", 1)[1] for key in (*documents, active)
                             if key.startswith(f"{owner_channel}/")}
                history = read_history(owner_channel, scope, include_empty=bool(channel_uuid))
                changed = False
                for shot_uuid, notices in history.items():
                    key = f"{owner_channel}/{shot_uuid}"
                    notices = _image_link_notices(notices)
                    if key == active and notices != state.get("image_link_notices", []):
                        state["image_link_notices"] = notices
                        changed = True
                    if key in documents:
                        saved = _parse_state(documents[key])
                        if notices != saved.get("image_link_notices", []):
                            saved["image_link_notices"] = notices
                            documents[key] = _json_dumps(saved)
                            changed = True
                if not changed:
                    return
                state[SOURCE_SYNC_REVISION_KEY] = min(MAX_SOURCE_SYNC_REVISION, state[SOURCE_SYNC_REVISION_KEY] + 1)
                raw = _json_dumps(_normalize_state(state))
                self._hmb_write_merged_prompt_state(raw)
                from _hmb_shot_routing import publish_source_widget_view
                publish_source_widget_view(self, WIDGET_PARAMETER_NAME, raw)

        loop = getattr(getattr(engine, "event_manager", None), "event_loop", None)
        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(apply)
        else:
            apply()

    def _hmb_wake_reconnected_prompt_images(self, image_source: Any) -> None:
        sources = getattr(self, "_hmb_connected_source_nodes", {})
        if (any(sources.get(name) is image_source for name in (SHOT_ASSET_INPUT_PARAMETER_NAME, IMAGE_ASSET_INPUT_PARAMETER_NAME))
                and any(row.get("asset_source_unavailable") for row in self._current_state()["images"])):
            self._hmb_prompt_sync_failure = None
            self._schedule_prompt_sync(source_burst=True, publish_shot_media=True)

    def _sync_prompt_output_from_state(
        self,
        *,
        publish_shot_media: bool = False,
        allow_picker_hydration_pending: bool = False,
    ) -> Dict[str, Any]:
        """Commit the latest widget state and refresh PROMPT_OUT immediately.

        The paid Agent may be run directly after editing the dashboard.  PROMPT_OUT
        must therefore never depend on a separate HMBPromptLibrary run or on the
        editor losing focus first.
        """
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return {}
        from _hmb_shot_routing import collect_prompt_source_reads, accept_prompt_source_reads
        with collect_prompt_source_reads(self) as reads:
            if allow_picker_hydration_pending:
                # Wire callbacks and workflow hydration unset the topology check.
                if not self._hmb_prompt_inputs_match(getattr(self, "_hmb_verified_prompt_inputs", None)):
                    self._reconcile_shared_shot_edges()
                state = self._write_dashboard_state(allow_picker_hydration_pending=True)
                if not self._hmb_has_verified_execution_shot(state):
                    self._hmb_clear_unbound_execution_outputs()
                    return state
                if any(row.get("asset_source_unavailable") for row in state["images"]):
                    return state
                if getattr(self, "_hmb_picker_route_hydration_pending", False):
                    # Wait for the same Shot's full media generation before publishing.
                    self._hmb_sync_publish_shot_media_pending |= publish_shot_media
                    return state
                prompt, machine_prompt, fingerprint = self._compiled_prompt_pair_for_state(state)
            else:
                state, prompt, machine_prompt, fingerprint = self._compile_current_prompt_pair()
                if not self._hmb_has_verified_execution_shot(state):
                    self._hmb_clear_unbound_execution_outputs()
                    return state
        result = self._publish_compiled_prompt_state(state, prompt, machine_prompt, fingerprint,
            publish_shot_media=publish_shot_media, media_edit=allow_picker_hydration_pending)
        shot = _normalize_shot_selection(state.get("shot"))
        if reads:
            accept_prompt_source_reads(reads, shot["channel_uuid"], shot["shot_uuid"])
        return result

    def _publish_compiled_prompt_state(self, state, prompt, machine_prompt, fingerprint, *, publish_shot_media, media_edit=False):
        # Finish preparing display pages before content publication can wake an
        # Agent. Page-only writes never enter this synchronization method.
        previous_pages = set(self._hmb_prompt_shot_views) if state.get("multi_shot_enabled") else None
        active_view_changed = self._hmb_remember_prompt_shot_view(state, prompt)
        changed_prompt_views = self._hmb_prepare_prompt_shot_views(media_edit=media_edit)
        if active_view_changed:
            changed_prompt_views.add(_prompt_document_key(state.get("shot")))
        self._hmb_set_prompt_completion(changed_prompt_views, False)
        self._hmb_invalidate_agent_stages(changed_prompt_views)
        output_values = getattr(self, "parameter_output_values", {})
        output_getter = getattr(output_values, "get", None)
        current_output = output_getter("PROMPT_OUT") if callable(output_getter) else None
        shot_images = list(getattr(self, "_hmb_current_shot_images", []))
        shot_videos = list(getattr(self, "_hmb_current_shot_videos", []))
        current_images = (
            output_getter(SHOT_IMAGE_OUTPUT_PARAMETER_NAME)
            if callable(output_getter)
            else None
        )
        current_videos = (
            output_getter(SHOT_VIDEO_OUTPUT_PARAMETER_NAME)
            if callable(output_getter)
            else None
        )
        cached_output = getattr(self, "_hmb_last_prompt_output", None)
        cached_machine = getattr(self, "_hmb_last_machine_prompt_output", None)
        changed_shot_outputs: List[tuple[str, List[str]]] = []
        if current_images != shot_images:
            changed_shot_outputs.append(
                (SHOT_IMAGE_OUTPUT_PARAMETER_NAME, list(shot_images))
            )
        if current_videos != shot_videos:
            changed_shot_outputs.append(
                (SHOT_VIDEO_OUTPUT_PARAMETER_NAME, list(shot_videos))
            )
        if changed_prompt_views or changed_shot_outputs:
            # Direct source changes and authored subtype edits need the same
            # Analysis refresh as compact topology changes.
            self._hmb_schedule_analysis_catalog_refresh()
        if (
            fingerprint
            == getattr(self, "_hmb_last_prompt_semantic_fingerprint", "")
            and cached_output is not None
            and cached_machine is not None
        ):
            if changed_prompt_views:
                self._hmb_notify_prompt_view_consumers(changed_prompt_views)
            if current_images != shot_images:
                set_output(self, SHOT_IMAGE_OUTPUT_PARAMETER_NAME, shot_images)
            if current_videos != shot_videos:
                set_output(self, SHOT_VIDEO_OUTPUT_PARAMETER_NAME, shot_videos)
            if publish_shot_media:
                _notify_prompt_shot_media_outputs(self, changed_shot_outputs)
            if current_output != cached_output:
                _stage_and_notify_prompt_output(self, cached_output)
            elif getattr(self, "_hmb_pending_prompt_notification", None):
                _stage_and_notify_prompt_output(
                    self,
                    cached_output,
                    stage_output=False,
                    replace_pending=False,
                )
            return state

        # Pair both representations before publishing PROMPT_OUT. Publication can
        # synchronously re-enter the connected Agent, which must never observe a
        # new visible document with an older machine envelope.
        self._hmb_publication_cache.pair(prompt, machine_prompt, fingerprint)
        try:
            self._hmb_last_shot_context = _agent_shot_context(
                state,
                prompt_generation=self._hmb_prompt_snapshot_generation,
                visible_prompt=prompt,
                image_media=shot_images,
                video_media=shot_videos,
            )
        except _ShotRoutingContractError:
            self._hmb_last_shot_context = {}
        # Stage both ordered media halves before PROMPT_OUT wakes an Agent.
        set_output(self, SHOT_IMAGE_OUTPUT_PARAMETER_NAME, shot_images)
        set_output(self, SHOT_VIDEO_OUTPUT_PARAMETER_NAME, shot_videos)
        if publish_shot_media:
            _notify_prompt_shot_media_outputs(self, changed_shot_outputs)
        if current_output != prompt:
            _stage_and_notify_prompt_output(self, prompt)
        else:
            # Machine-only changes (for example USER DESCRIPTION or a validated
            # Range fact) keep the same concise display but must still wake the
            # directly connected Agent with the newly paired generation.
            _stage_and_notify_prompt_output(
                self,
                prompt,
                stage_output=False,
            )
        # A saved graph can publish its active output before sibling sources
        # arrive. A later full publication also needs to fill newly available
        # rows. Ordinary text changes reuse the same keys and do no extra walk.
        if previous_pages is not None and self._hmb_prompt_shot_views and not self._hmb_node_deleted:
            added = self._hmb_prompt_shot_views.keys() - previous_pages
            if cached_output is not None and not added:
                return state
            try:
                self._hmb_fill_restored_agent_pages(None if cached_output is None else added)
            except Exception as exc:
                # A closed workflow must not turn completed output into a retry.
                _diagnostic_exception("Restored Agent page refresh failed", exc)
        return state

    def _compile_current_prompt_pair(
        self,
        *,
        refresh_sources: bool = True,
    ) -> tuple[Dict[str, Any], str, str, str]:
        """Compile both Prompt representations from one current-state snapshot.

        Griptape hydrates persisted parameter values after constructing a node.
        Agent and generator snapshot readers call this with
        ``refresh_sources=False`` so compiling an already-published generation
        cannot mutate the host graph or re-enter VideoPicker routing while the
        Prompt synchronization lock is held. Normal Prompt publication keeps
        the source refresh enabled and remains the sole route-refresh owner.
        """

        if refresh_sources:
            self._reconcile_shared_shot_edges()
            state = self._write_dashboard_state()
        else:
            if getattr(self, "_hmb_prompt_pair_waiting_for_picker", False):
                raise _ShotRoutingContractError(
                    "VideoPicker is restoring the current Shot. Wait for the media connection."
                )
            state = self._apply_sound_source(_normalize_state(self._current_state()))
        prompt, machine_prompt, fingerprint = self._compiled_prompt_pair_for_state(state)
        return state, prompt, machine_prompt, fingerprint

    def _compiled_prompt_pair_for_state(self, state: Dict[str, Any]) -> tuple[str, str, str]:
        """Memoize only pure compilation, after current source verification.

        Dormant documents never feed either builder: the selected document is
        already fully materialized in ``state``. Keep every other normalized
        input (including private intent, clocks, media order and route proof)
        in the key. Source/ownership checks and contexts are never cached.
        """
        if any(row.get("asset_source_unavailable") for row in state["images"]):
            raise _ShotRoutingContractError("The Shot has disconnected image sources.")
        owner = getattr(self, "_hmb_execution_registered_owner", self)
        with owner._hmb_sync_lock:
            document = _prompt_document_key(state.get("shot"))
            sources = getattr(owner, "_hmb_connected_source_nodes", {})
            identity = _canonical_sha256({
                "instance": id(owner),
                "epoch": int(getattr(owner, "_hmb_compile_cache_epoch", 0)),
                "source_epoch": int(getattr(owner, "_hmb_document_source_epoch", 0)),
                "source_instances": {name: [id(source), bool(getattr(source, "_hmb_node_deleted", False))]
                    for name, source in sources.items()},
                "active_state": {key: value for key, value in state.items() if key != "shot_documents"},
            })
            cache = getattr(owner, "_hmb_compiled_prompt_pairs", None)
            if not isinstance(cache, dict):
                cache = {}
                owner._hmb_compiled_prompt_pairs = cache
            cached = cache.get(document)
            if not bool(getattr(owner, "_hmb_node_deleted", False)) and cached and cached[0] == identity:
                return cached[1]
            visible = _build_prompt_package(state)
            machine = _build_data_only_prompt_package(state)
            fingerprint = _prompt_semantic_fingerprint(state, public_prompt=visible, machine_prompt=machine)
            result = (visible, machine, fingerprint)
            if not bool(getattr(owner, "_hmb_node_deleted", False)):
                cache[document] = (identity, result)
                while len(cache) > MAX_SHOTS + 1:
                    del cache[next(iter(cache))]
            return result

    def _cache_prompt_pair(
        self,
        prompt: str,
        machine_prompt: str,
        fingerprint: str,
    ) -> int:
        """Atomically retain one compiled human/machine generation."""

        changed = bool(
            prompt != getattr(self, "_hmb_last_prompt_output", None)
            or machine_prompt
            != getattr(self, "_hmb_last_machine_prompt_output", None)
            or fingerprint
            != getattr(self, "_hmb_last_prompt_semantic_fingerprint", "")
            or int(getattr(self, "_hmb_prompt_snapshot_generation", 0) or 0) < 1
        )
        if changed:
            self._hmb_prompt_snapshot_generation = (
                int(getattr(self, "_hmb_prompt_snapshot_generation", 0) or 0)
                + 1
            )
        self._hmb_last_prompt_semantic_fingerprint = fingerprint
        self._hmb_last_prompt_output = prompt
        self._hmb_last_machine_prompt_output = machine_prompt
        return int(self._hmb_prompt_snapshot_generation)

    def _hmb_agent_prompt_snapshot(self, expected_visible: Any) -> Dict[str, Any]:
        """Return the exact private envelope paired with one visible PROMPT_OUT."""

        incoming = getattr(expected_visible, "value", expected_visible)
        incoming_text = str(incoming or "")
        with self._hmb_sync_lock:
            self._flush_initial_prompt_hydration()
            (
                current_state,
                current_visible,
                current_machine,
                current_fingerprint,
            ) = self._compile_current_prompt_pair(refresh_sources=False)
            if not self._hmb_has_verified_execution_shot(current_state):
                raise _ShotRoutingContractError("Connect a registered ImageAsset in this flow and select a Shot.")
            cached_visible = getattr(self, "_hmb_last_prompt_output", None)
            cached_machine = getattr(
                self, "_hmb_last_machine_prompt_output", None
            )
            use_cached_pair = bool(
                isinstance(cached_visible, str)
                and cached_visible.rstrip("\r\n")
                == incoming_text.rstrip("\r\n")
                and isinstance(cached_machine, str)
                and cached_machine
                and cached_visible == current_visible
                and cached_machine == current_machine
                and getattr(
                    self, "_hmb_last_prompt_semantic_fingerprint", ""
                )
                == current_fingerprint
            )
            # Parameter hydration bypasses after_value_set and the host does not
            # call this library's deserialize/load hooks. Recompile on every
            # Agent snapshot request so a constructor-time default cache can
            # never be paired with later hydrated state. This also catches a
            # machine-only state change whose concise visible text is unchanged.
            # A valid cached pair is already authoritative and must not be
            # rebuilt from a host parameter that may still be echoing the
            # previous generation. Every initial hydration explicitly
            # invalidates this cache in ``set_parameter_value`` above.
            if use_cached_pair:
                _state = current_state
                visible = cached_visible
                machine = cached_machine
                fingerprint = getattr(
                    self, "_hmb_last_prompt_semantic_fingerprint", ""
                )
            else:
                _state = current_state
                visible = current_visible
                machine = current_machine
                fingerprint = current_fingerprint
            # Griptape's execution hydration removes terminal line separators
            # from a string output. Treat that transport-only normalization as
            # equivalent while keeping every document character before it
            # exact; embedded line breaks and section text remain protected.
            if incoming_text.rstrip("\r\n") != visible.rstrip("\r\n"):
                raise RuntimeError("HMB Prompt paired snapshot is unavailable.")
            if use_cached_pair:
                generation = max(
                    1,
                    int(getattr(self, "_hmb_prompt_snapshot_generation", 0) or 0),
                )
                paired_shot_context = copy.deepcopy(
                    getattr(self, "_hmb_last_shot_context", {})
                )
            else:
                generation = self._cache_prompt_pair(
                    visible,
                    machine,
                    fingerprint,
                )
                try:
                    paired_shot_context = _agent_shot_context(
                        _state,
                        prompt_generation=generation,
                        visible_prompt=incoming_text,
                        image_media=list(self._hmb_current_shot_images),
                        video_media=list(self._hmb_current_shot_videos),
                    )
                except _ShotRoutingContractError:
                    paired_shot_context = {}
            self._hmb_last_agent_context_pair = {
                "visible_prompt": incoming_text.rstrip("\r\n"),
                "context": copy.deepcopy(paired_shot_context),
            }
            self._hmb_agent_pair_local.pair = copy.deepcopy(
                self._hmb_last_agent_context_pair
            )
            return {
                "schema": "hmb-prompt-paired-snapshot",
                "version": 1,
                "generation": generation,
                "visible_sha256": hashlib.sha256(
                    incoming_text.encode("utf-8")
                ).hexdigest(),
                "machine_sha256": hashlib.sha256(
                    machine.encode("utf-8")
                ).hexdigest(),
                "machine_prompt": machine,
            }

    def _hmb_agent_shot_context(
        self, expected_visible_prompt: Any
    ) -> Dict[str, Any]:
        """Return the shot/media hashes paired with one exact visible prompt."""

        incoming = getattr(
            expected_visible_prompt, "value", expected_visible_prompt
        )
        incoming_text = str(incoming or "")
        with self._hmb_sync_lock:
            self._flush_initial_prompt_hydration()
            if not self._hmb_has_verified_execution_shot(self._current_state()):
                raise _ShotRoutingContractError("Connect a registered ImageAsset in this flow and select a Shot.")
            paired = getattr(self._hmb_agent_pair_local, "pair", None)
            if (
                isinstance(paired, dict)
                and paired.get("visible_prompt") == incoming_text.rstrip("\r\n")
                and isinstance(paired.get("context"), dict)
            ):
                context = copy.deepcopy(paired["context"])
                self._hmb_last_agent_context_pair = {}
                self._hmb_agent_pair_local.pair = None
                return context
            state, visible, machine, fingerprint = (
                self._compile_current_prompt_pair(refresh_sources=False)
            )
            if incoming_text.rstrip("\r\n") != visible.rstrip("\r\n"):
                raise RuntimeError("HMB Prompt shot context is unavailable.")
            generation = self._cache_prompt_pair(
                visible, machine, fingerprint
            )
            try:
                context = _agent_shot_context(
                    state,
                    prompt_generation=generation,
                    visible_prompt=incoming_text,
                    image_media=list(self._hmb_current_shot_images),
                    video_media=list(self._hmb_current_shot_videos),
                )
            except _ShotRoutingContractError:
                if self._hmb_shot_channel_subscription().get("enabled"):
                    raise
                context = {}
            self._hmb_last_shot_context = copy.deepcopy(context)
            self._hmb_last_agent_context_pair = {
                "visible_prompt": incoming_text.rstrip("\r\n"),
                "context": copy.deepcopy(context),
            }
            self._hmb_agent_pair_local.pair = None
            return context

    def _hmb_agent_reference_media(self, expected_machine: Any) -> Dict[str, Any]:
        """Expose only media paired with this exact private Agent generation.

        Sources are the same ordered values sent to the generator. Paths from
        labels, user prose, dormant rows, or another Shot are never candidates.
        The consumer owns bounded decoding and continuation on missing media.
        """

        try:
            incoming = str(getattr(expected_machine, "value", expected_machine) or "")
            with self._hmb_sync_lock:
                state, _visible, machine, _fingerprint = self._compile_current_prompt_pair(
                    refresh_sources=False
                )
                if incoming.rstrip("\r\n") != machine.rstrip("\r\n"):
                    return {}
                image_media = list(getattr(self, "_hmb_current_shot_images", []))
                video_media = list(getattr(self, "_hmb_current_shot_videos", []))
                lines = machine.splitlines()
                job = json.loads(lines[lines.index(PUBLIC_JOB_CONTRACT_HEADER) + 1])
                fx = json.loads(lines[lines.index(FX_TIMING_CONTRACT_HEADER) + 1])
                metadata = {
                    row["video_slot"]: {key: copy.deepcopy(value) for key, value in row.items()
                                        if key != "available_color_picks"}
                    for row in state.get("picker", {}).get("frame_metadata", [])
                    if isinstance(row, dict) and row.get("video_slot")
                }
                timing = {
                    row["video"]: copy.deepcopy(row)
                    for row in fx.get("sources", [])
                    if isinstance(row, dict) and row.get("video")
                }
                result: Dict[str, Any] = {
                    "schema": "hmb-agent-reference-media",
                    "version": 1,
                    "machine_sha256": hashlib.sha256(incoming.encode("utf-8")).hexdigest(),
                    "images": [],
                    "videos": [],
                }
                analysis_only_slots = {
                    (kind, slot) for kind, slot, _uid, _source, _row, marked in
                    self._hmb_analysis_visual_rows(state, image_media, video_media) if marked
                }
                for kind, sources in (("image", image_media), ("video", video_media)):
                    for record in job.get(kind + "s", []):
                        token = str(record.get(kind) or "")
                        match = re.fullmatch(r"@" + kind + r"([1-9][0-9]*)", token)
                        if not match or (kind, int(match.group(1))) in analysis_only_slots:
                            continue
                        slot = int(match.group(1)) - 1
                        if slot >= len(sources) or not isinstance(sources[slot], str) or not sources[slot]:
                            continue
                        entry = {
                            **copy.deepcopy(record),
                            "token": token,
                            "source": sources[slot],
                            "frame_ranges": [
                                copy.deepcopy(row)
                                for row in job.get("frame_ranges", [])
                                if row.get(kind) == token
                            ],
                        }
                        if kind == "video":
                            entry["frame_metadata"] = metadata.get(token, {})
                            entry["timing"] = timing.get(token, {})
                            entry["control_bindings"] = [
                                copy.deepcopy(row)
                                for row in job.get("control_only_bindings", [])
                                if row.get("video") == token
                            ]
                        result[kind + "s"].append(entry)
                return result
        except Exception:
            # Optional visual evidence cannot turn an otherwise valid textual
            # instruction into an execution gate.
            return {}

    def _hmb_agent_generation_context_for_media(self, machine, originals, sound_snapshot):
        generators = []
        settings = self._hmb_agent_generation_context(machine, sound_snapshot=sound_snapshot, analysis_audio_generators=generators)
        return _hmb_sound.generation_context_with_analysis_audio(settings, generators, originals)

    def _hmb_agent_generation_context(self, expected_machine: Any, *, sound_snapshot=None, analysis_audio_generators=None) -> Dict[str, Any]:
        """Read current settings from exact same-Shot generators, with no edges.

        Different generators may render the same Shot at different settings.
        Retain their separate requests and publish common values only when all
        observed sources agree. Never select a winner by discovery order.
        """

        try:
            incoming = str(getattr(expected_machine, "value", expected_machine) or "")
            with self._hmb_sync_lock:
                state, _visible, machine, _fingerprint = self._compile_current_prompt_pair(
                    refresh_sources=False
                )
                if incoming.rstrip("\r\n") != machine.rstrip("\r\n"):
                    return {}
                shot = _normalize_shot_selection(state.get("shot"))
            if not shot["channel_uuid"] or not shot["shot_uuid"]:
                return {}
            from _hmb_shot_routing import _same_flow_nodes, _subscription_for

            registered_owner = getattr(self, "_hmb_execution_registered_owner", self)
            flow_name, nodes = _same_flow_nodes(registered_owner)
            if not flow_name:
                return {}
            fields = ("model_id", "task", "duration_seconds", "duration_mode", "aspect_ratio", "resolution")
            optional_fields = ("generate_audio", "output_format", "draft_action", "return_last_frame")
            scope = {key: shot[key] for key in ("channel_uuid", "shot_uuid")}
            sound = (getattr(self, "_hmb_current_sound_snapshot", {}) if sound_snapshot is None else sound_snapshot) or {}
            exact_sound = (sound.get("channel_uuid") == scope["channel_uuid"] and
                           not sound.get("preparing") and not sound.get("preparation_error"))
            reference_audio = exact_sound and any(row.get("enabled") and row.get("purpose") in {"reference", "both"}
                and all(row.get(key) == value for key, value in scope.items())
                and Path(row.get("path") or "").suffix.casefold() in _hmb_sound.REFERENCE_EXTENSIONS
                for row in sound.get("tracks", []))
            analysis_candidates = set()
            observed = []
            for candidate in nodes:
                subscription = _subscription_for(candidate)
                if (
                    subscription is None
                    or not subscription.enabled
                    or subscription.channel_uuid != shot["channel_uuid"]
                ):
                    continue
                if not callable(getattr(candidate, "_hmb_agent_generation_settings", None)):
                    continue
                try:
                    view = _generation_settings_view(candidate, subscription, shot)
                    if view is None:
                        continue
                    settings = view._hmb_agent_generation_settings()
                except Exception:
                    continue
                if _subscription_for(candidate) != subscription:
                    # A concurrent Shot switch cannot lend its settings to the
                    # request whose source identity was just matched.
                    continue
                # This capability is shared by compatible settings publishers;
                # participant kind, model and task labels do not select one.
                # Keep only the typed settings contract so a publisher cannot
                # replace its registered identity or inject unrelated metadata.
                if not isinstance(settings, dict) or not all(key in settings for key in fields):
                    continue
                if not all(
                    isinstance(settings[key], str)
                    and settings[key].strip()
                    and len(settings[key]) <= 512
                    and "\x00" not in settings[key]
                    for key in ("model_id", "task", "duration_mode", "aspect_ratio", "resolution")
                ):
                    continue
                duration = settings["duration_seconds"]
                if settings["duration_mode"] == "explicit":
                    try:
                        finite_duration = math.isfinite(duration)
                    except (TypeError, ValueError, OverflowError):
                        finite_duration = False
                    if (
                        not isinstance(duration, (int, float))
                        or isinstance(duration, bool)
                        or not finite_duration
                        or duration <= 0
                    ):
                        continue
                elif settings["duration_mode"] != "provider_smart" or duration is not None:
                    continue
                snapshot = {key: settings[key] for key in fields}
                for key in optional_fields:
                    if key not in settings:
                        continue
                    value = settings[key]
                    if key in {"generate_audio", "return_last_frame"}:
                        valid = type(value) is bool
                    else:
                        valid = (
                            isinstance(value, str) and bool(value.strip())
                            and len(value) <= 256 and "\x00" not in value
                        )
                    if valid:
                        snapshot[key] = value
                accepts_audio = getattr(candidate, "_hmb_accepts_prompt_audio_for", None)
                # Use the requested row, which may differ from the visible Generator controls.
                supports_references = getattr(candidate, "_hmb_accepts_reference_audio", None)
                if (exact_sound and snapshot.get("generate_audio") is False and callable(accepts_audio)
                        and (not callable(supports_references)
                             or supports_references(snapshot["model_id"], snapshot["task"]))):
                    if accepts_audio(registered_owner, **scope, model_id=snapshot["model_id"]):
                        if reference_audio:
                            snapshot["generate_audio"] = True
                        else:
                            analysis_candidates.add(subscription.node_name)
                observed.append((subscription, snapshot))
            current_flow_name, current_nodes = _same_flow_nodes(registered_owner)
            if current_flow_name != flow_name:
                return {}
            sources = [
                {"generator": subscription.node_name, **settings}
                for subscription, settings in observed
                if any(node is subscription.node for node in current_nodes)
                and _subscription_for(subscription.node) == subscription
            ]
            if not sources:
                return {}
            with self._hmb_sync_lock:
                current_state, _visible, current_machine, current_fingerprint = self._compile_current_prompt_pair(
                    refresh_sources=False
                )
                if (
                    incoming.rstrip("\r\n") != current_machine.rstrip("\r\n")
                    or current_fingerprint != _fingerprint
                    or _normalize_shot_selection(current_state.get("shot")) != shot
                ):
                    return {}
            sources.sort(key=lambda item: item["generator"])
            if analysis_audio_generators is not None:
                analysis_audio_generators.extend(row["generator"] for row in sources if row["generator"] in analysis_candidates)
            context_fields = (*fields, *(key for key in optional_fields if any(key in row for row in sources)))
            common = {
                key: sources[0][key]
                for key in context_fields
                if key in sources[0] and all(key in row and row[key] == sources[0][key] for row in sources)
            }
            return {
                "schema": "hmb-agent-generation-context",
                "version": 1,
                "sources": sources,
                "common": common,
                "conflicting_fields": [key for key in context_fields if key not in common],
                "settings_sha256": _canonical_sha256({"sources": sources}),
                "interpretation": (
                    "Read-only requested output settings. Adaptive aspect ratio and provider-smart "
                    "duration are unresolved output values. Compare source timing and framing only "
                    "where both source evidence and an explicit common output value are available. "
                    "Retain each differing generator request separately; continue the user's "
                    "instruction without inventing a shared crop, retiming, or source measurements."
                ),
            }
        except Exception:
            return {}

    def _hmb_generator_shot_snapshot(
        self,
        expected_images: Any,
        expected_videos: Any,
    ) -> Dict[str, Any]:
        """Validate both hidden media edges against one current Prompt pair."""

        raw_images = getattr(expected_images, "value", expected_images)
        raw_videos = getattr(expected_videos, "value", expected_videos)
        if not isinstance(raw_images, list) or not isinstance(raw_videos, list):
            raise RuntimeError("HMB Prompt shot media inputs are invalid.")
        if any(not isinstance(value, str) for value in raw_images + raw_videos):
            raise RuntimeError("HMB Prompt shot media inputs are invalid.")
        with self._hmb_sync_lock:
            self._flush_initial_prompt_hydration()
            state, visible, machine, fingerprint = (
                self._compile_current_prompt_pair(refresh_sources=False)
            )
            if not self._hmb_has_verified_execution_shot(state):
                raise _ShotRoutingContractError("Connect a registered ImageAsset in this flow and select a Shot.")
            current_images = list(self._hmb_current_shot_images)
            current_videos = list(self._hmb_current_shot_videos)
            if raw_images != current_images or raw_videos != current_videos:
                raise RuntimeError(
                    "HMB Prompt shot media generation does not match."
                )
            generation = self._cache_prompt_pair(
                visible, machine, fingerprint
            )
            context = _agent_shot_context(
                state,
                prompt_generation=generation,
                visible_prompt=visible,
                image_media=current_images,
                video_media=current_videos,
            )
            return {
                **context,
                "schema": "hmb-prompt-generator-shot-snapshot",
                "version": 1,
                "image_media": current_images,
                "video_media": current_videos,
            }

    def _sync_prompt_output_now(
        self,
        *,
        allow_picker_hydration_pending: bool = False,
    ) -> Dict[str, Any]:
        """Invalidate queued callbacks and commit one authoritative snapshot."""
        with self._hmb_sync_lock:
            if bool(getattr(self, "_hmb_node_deleted", False)):
                return {}
            if self._flush_initial_prompt_hydration():
                return self._current_state()
            # An explicit Run/refresh or changed physical connection is allowed
            # one fresh attempt. Repeated background echoes use the gate below.
            publish_shot_media = self._hmb_delivery_cache.supersede()
            try:
                if allow_picker_hydration_pending:
                    return self._sync_prompt_output_from_state(
                        publish_shot_media=publish_shot_media,
                        allow_picker_hydration_pending=True,
                    )
                if publish_shot_media:
                    return self._sync_prompt_output_from_state(
                        publish_shot_media=True,
                    )
                return self._sync_prompt_output_from_state()
            except Exception as exc:
                if isinstance(exc, _ShotRoutingContractError):
                    self._hmb_prompt_sync_failure = {"identity": self._prompt_sync_retry_identity(),
                        "code": type(exc).__name__}
                raise

    def _prompt_sync_retry_identity(self) -> str:
        raw = _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
        state = raw if isinstance(raw, dict) else _parse_state(raw)
        state = state if isinstance(state, dict) else {}
        return _canonical_sha256({
            "shot": _normalize_shot_selection(state.get("shot")),
            "source_revision": state.get(SOURCE_SYNC_REVISION_KEY, 0),
            "source_epoch": int(getattr(self, "_hmb_document_source_epoch", 0)),
            "authored": _prompt_authoring_sync_fingerprint(state),
            "inputs": {name: _connected_source_fingerprint({"value": _get_parameter_raw(self, name)}, True)
                for name in (SHOT_ASSET_INPUT_PARAMETER_NAME, SHOT_PICKER_INPUT_PARAMETER_NAME,
                    IMAGE_ASSET_INPUT_PARAMETER_NAME, PICKER_INPUT_PARAMETER_NAME, SOUND_INPUT_PARAMETER_NAME)},
        })

    def _schedule_prompt_sync(
        self,
        *,
        source_burst: bool = False,
        publish_shot_media: bool = False,
        media_retry: int = 0,
    ) -> None:
        """Schedule on the host loop, or synchronize on the current host thread.

        Griptape node/parameter APIs are host-thread state.  A raw
        ``threading.Timer`` fallback could call them concurrently with the
        editor transaction. Official retained-mode source bursts therefore use
        a short host-loop delay, while environments without a running host loop
        retain the guarded synchronous compatibility path.
        """
        with self._hmb_sync_lock:
            if bool(getattr(self, "_hmb_node_deleted", False)):
                return
            if self._hmb_manual_rebind_pending():
                return
            self._retire_deleted_document_sources()
            failure = getattr(self, "_hmb_prompt_sync_failure", None)
            # Snapshot fingerprints are needed only for the recorded-failure
            # gate. Healthy image/video notifications can join the burst
            # without parsing and hashing the same large Prompt envelope.
            if (isinstance(failure, dict)
                    and failure.get("identity") == self._prompt_sync_retry_identity()):
                return
            self._hmb_sync_publish_shot_media_pending = bool(
                getattr(
                    self,
                    "_hmb_sync_publish_shot_media_pending",
                    False,
                )
                or publish_shot_media
            )
            existing_token = getattr(self, "_hmb_sync_queued_token", None)
            existing_source_burst = bool(
                getattr(self, "_hmb_sync_queued_source_burst", False)
            )
            if existing_token is not None:
                if source_burst or not existing_source_burst:
                    return
                # A local Prompt edit must not wait behind a source-only burst.
                # Invalidate its delayed owner and enqueue one immediate owner
                # that will still read the newest combined state.
            # Queued work already owns the newest inputs. Invalidate pending
            # preparation retries only when a new reader takes ownership.
            self._hmb_sync_generation += 1
            queued_token = object()
            self._hmb_sync_queued_token = queued_token
            self._hmb_sync_queued_source_burst = bool(source_burst)

        event_loop = None

        def run_sync() -> None:
            # A shared source can finish on the host loop after another
            # workflow has become active. Resolve connections, macros and
            # notifications in the workflow which owns this Prompt.
            workflow = getattr(self, "workflow", None)
            bind = getattr(getattr(workflow, "engine", None), "bind_workflow", None)
            with bind(workflow) if callable(bind) else nullcontext():
                sync_in_workflow()

        def sync_in_workflow() -> None:
            publish_media = False
            try:
                with self._hmb_sync_lock:
                    if (
                        bool(getattr(self, "_hmb_node_deleted", False))
                        or queued_token
                        is not getattr(self, "_hmb_sync_queued_token", None)
                    ):
                        return
                    self._hmb_sync_queued_token = None
                    self._hmb_sync_queued_source_burst = False
                    publish_media = bool(
                        self._hmb_sync_publish_shot_media_pending
                    )
                    self._hmb_sync_publish_shot_media_pending = False
                    self._sync_prompt_output_from_state(
                        publish_shot_media=publish_media,
                        allow_picker_hydration_pending=True,
                    )
                    self._hmb_prompt_sync_failure = None
            except Exception as exc:
                if _source_is_preparing(exc):
                    # The exact media source is verifying this selection
                    # off-thread. Keep authored state and the previous atomic
                    # output pair until its dependency publication retries us.
                    # Explicit process() retains the exception and cannot run
                    # a paid consumer with the previous selection by accident.
                    with self._hmb_sync_lock:
                        if not bool(getattr(self, "_hmb_node_deleted", False)):
                            self._hmb_sync_publish_shot_media_pending = bool(
                                self._hmb_sync_publish_shot_media_pending or publish_media
                            )
                            # A preparation callback can be coalesced with a
                            # newer selection. Give the current Shot a bounded
                            # retry even when no additional edge signal arrives.
                            if event_loop is not None and event_loop.is_running() and media_retry < 7:
                                generation = self._hmb_sync_generation

                                def retry_current_selection() -> None:
                                    if self._hmb_sync_generation == generation:
                                        self._schedule_prompt_sync(source_burst=True, media_retry=media_retry + 1)

                                event_loop.call_later(min(1.0, 0.05 * 2**media_retry), retry_current_selection)
                    return
                # A corrupt/replaced source must remain an explicit error, but
                # an unchanged five-second refresh cannot recompile/log forever.
                # New source revision/input transport or explicit Run retries.
                if isinstance(exc, _ShotRoutingContractError):
                    identity = self._prompt_sync_retry_identity()
                    previous = getattr(self, "_hmb_prompt_sync_failure", None)
                    self._hmb_prompt_sync_failure = {"identity": identity, "code": type(exc).__name__}
                    if not isinstance(previous, dict) or previous.get("identity") != identity:
                        _diagnostic_exception("Deferred PROMPT_OUT synchronization failed", exc)
                else:
                    self._hmb_prompt_sync_failure = None
                    _diagnostic_exception("Deferred PROMPT_OUT synchronization failed", exc)

        try:
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore
            event_loop = GriptapeNodes.EventManager().event_loop
            if event_loop is not None and event_loop.is_running():
                if source_burst and hasattr(event_loop, "call_later"):
                    def arm_source_burst() -> None:
                        with self._hmb_sync_lock:
                            if queued_token is not self._hmb_sync_queued_token:
                                return
                        event_loop.call_later(
                            PROMPT_SOURCE_BURST_DELAY_SECONDS,
                            run_sync,
                        )

                    event_loop.call_soon_threadsafe(arm_source_burst)
                else:
                    event_loop.call_soon_threadsafe(run_sync)
                return
        except ImportError:
            pass
        except Exception as exc:
            _diagnostic_exception("Event-loop deferred sync scheduling failed", exc)
        run_sync()

    @hmb_binding_mutation
    def after_value_set(self, parameter: Any, value: Any) -> Any:
        if getattr(parameter, "name", "") == WIDGET_PARAMETER_NAME and _is_retired_analysis_pick(value):
            self._restore_accepted_widget_state()
            return None
        _begin_prompt_output_side_effect_callback(self)
        try:
            result = None
            try:
                parent_hook = getattr(super(), "after_value_set", None)
                if callable(parent_hook):
                    result = parent_hook(parameter, value)
            except AttributeError:
                result = None
            except Exception as exc:
                _diagnostic_exception("Parent after_value_set failed", exc)
            try:
                name = getattr(parameter, "name", "") or ""
                if self._hmb_manual_rebind_pending() and not getattr(self, "_hmb_ui_syncing", False):
                    if name == WIDGET_PARAMETER_NAME and not getattr(self, "_hmb_widget_write_in_progress", False):
                        self._restore_accepted_widget_state()
                        self._hmb_apply_manual_rebind(value)
                    return result
                ui_only_widget_write = bool(getattr(self, "_hmb_ui_only_widget_write", False))
                if (name == WIDGET_PARAMETER_NAME and not getattr(self, "_hmb_widget_write_in_progress", False)
                        and getattr(self, "_hmb_last_accepted_widget_state", None)):
                    ui_only_widget_write = (_prompt_page_only_write(self._hmb_last_accepted_widget_state, value)
                        or _prompt_same_authoring_write(self._hmb_last_accepted_widget_state, value))
                if (
                    name == WIDGET_PARAMETER_NAME
                    and not getattr(self, "_hmb_ui_syncing", False)
                    and not getattr(self, "_hmb_restoring_widget_state", False)
                    and not getattr(self, "_hmb_widget_write_in_progress", False)
                ):
                    # Some host paths assign the Parameter first and invoke only
                    # this hook, bypassing this class's set_parameter_value
                    # override. Compare against the instance baseline before
                    # any prompt compile can consume that raw rollback.
                    merged_value = self._merge_widget_revision_axes(value)
                    try:
                        self._hmb_check_locked_prompt_documents(merged_value)
                    except ValueError:
                        self._restore_accepted_widget_state()
                        raise
                    if merged_value != value:
                        self._accept_widget_state_baseline(merged_value)
                        self._restore_accepted_widget_state()
                        self._schedule_prompt_sync()
                        return result
                    if self._widget_state_write_is_stale(value):
                        self._restore_accepted_widget_state()
                        self._schedule_prompt_sync()
                        return result
                    self._accept_widget_state_baseline(value)
                if name == PICKER_INPUT_PARAMETER_NAME and _clean_string(value):
                    self._hmb_picker_connected = True
                if name == IMAGE_ASSET_INPUT_PARAMETER_NAME and _clean_string(value):
                    self._hmb_image_asset_connected = True
                if name in {
                    SOUND_INPUT_PARAMETER_NAME,
                    WIDGET_PARAMETER_NAME,
                    PICKER_INPUT_PARAMETER_NAME,
                    IMAGE_ASSET_INPUT_PARAMETER_NAME,
                    SHOT_ASSET_INPUT_PARAMETER_NAME,
                    SHOT_PICKER_INPUT_PARAMETER_NAME,
                } and not getattr(self, "_hmb_ui_syncing", False) and not getattr(
                    self, "_hmb_compact_route_syncing", False
                ) and not (name == WIDGET_PARAMETER_NAME and ui_only_widget_write):
                    self._schedule_prompt_sync(
                        # ImageAsset publishes its verified dependency and
                        # metadata in the same host transaction. The next loop
                        # turn sees both and still coalesces sibling callbacks.
                        source_burst=name in {
                            SOUND_INPUT_PARAMETER_NAME,
                            PICKER_INPUT_PARAMETER_NAME,
                            SHOT_PICKER_INPUT_PARAMETER_NAME,
                        },
                        publish_shot_media=name in {
                            IMAGE_ASSET_INPUT_PARAMETER_NAME,
                            SHOT_ASSET_INPUT_PARAMETER_NAME,
                            PICKER_INPUT_PARAMETER_NAME,
                            SHOT_PICKER_INPUT_PARAMETER_NAME,
                        },
                    )
            except Exception as exc:
                _diagnostic_exception("after_value_set scheduling failed", exc)
            return result
        finally:
            _end_prompt_output_side_effect_callback(self)

    def after_incoming_connection(
        self,
        source_node: Any,
        source_parameter: Any,
        target_parameter: Any,
    ) -> Any:
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        pending_media_publication = False
        try:
            target_name = getattr(target_parameter, "name", "")
            if target_name in {
                SOUND_INPUT_PARAMETER_NAME,
                PICKER_INPUT_PARAMETER_NAME,
                IMAGE_ASSET_INPUT_PARAMETER_NAME,
                SHOT_ASSET_INPUT_PARAMETER_NAME,
                SHOT_PICKER_INPUT_PARAMETER_NAME,
            }:
                # A just-removed wire already queued an immediate refresh. Let
                # that callback see the replacement input instead of compiling
                # the whole Prompt while the host is still creating the wire.
                coalesce_refresh = (
                    self._hmb_sync_queued_token is not None
                    and not self._hmb_sync_queued_source_burst
                )
                if target_name == PICKER_INPUT_PARAMETER_NAME:
                    self._hmb_picker_connected = True
                elif target_name == SOUND_INPUT_PARAMETER_NAME:
                    self._hmb_sound_connected = True
                elif target_name in {
                    IMAGE_ASSET_INPUT_PARAMETER_NAME,
                    SHOT_ASSET_INPUT_PARAMETER_NAME,
                }:
                    self._hmb_image_asset_connected = True
                previous = self._hmb_connected_source_nodes.get(target_name)
                if previous is not source_node:
                    self._hmb_verified_prompt_inputs = None
                if previous is not None and previous is not source_node:
                    self._hmb_release_picker_receipts(previous, target_name)
                self._hmb_connected_source_nodes[target_name] = source_node
                source_name = getattr(source_parameter, "name", "")
                if (target_name, source_name) in {
                    (SHOT_ASSET_INPUT_PARAMETER_NAME, "SHOT_ASSET_OUT"),
                    (IMAGE_ASSET_INPUT_PARAMETER_NAME, "IMAGE_ASSET_OUT"),
                }:
                    self._hmb_receive_image_shot_link_notices(source_node)
                self._hmb_media_preview_source_ports[target_name] = source_name
                self._hmb_refresh_media_preview_sources()
                sentinel = object()
                value: Any = sentinel
                outputs = getattr(source_node, "parameter_output_values", {})
                if source_name and source_name in outputs:
                    value = outputs[source_name]
                elif source_name:
                    values = getattr(source_node, "parameter_values", {})
                    if source_name in values:
                        value = values[source_name]
                    else:
                        try:
                            value = source_node.get_parameter_value(source_name)
                        except Exception:
                            value = sentinel
                if value is not sentinel:
                    _set_parameter_value(self, target_name, value)
                pending_media_publication = bool(
                    getattr(self, "_hmb_sync_publish_shot_media_pending", False)
                )
                if coalesce_refresh:
                    self._hmb_prompt_sync_failure = None
                    self._schedule_prompt_sync()
                else:
                    self._sync_prompt_output_now()
        except Exception as exc:
            if _source_is_preparing(exc):
                try:
                    self._schedule_prompt_sync(
                        source_burst=True,
                        publish_shot_media=pending_media_publication,
                    )
                except Exception as retry_exc:
                    _diagnostic_exception("Incoming source preparation retry scheduling failed", retry_exc)
            else:
                _diagnostic_exception("Incoming source connection synchronization failed", exc)
        try:
            return super().after_incoming_connection(source_node, source_parameter, target_parameter)
        except Exception as exc:
            _diagnostic_exception("Parent incoming connection hook failed", exc)
            return None

    def after_incoming_connection_removed(
        self,
        source_node: Any,
        source_parameter: Any,
        target_parameter: Any,
    ) -> Any:
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        try:
            target_name = getattr(target_parameter, "name", "")
            if target_name in {
                SOUND_INPUT_PARAMETER_NAME,
                PICKER_INPUT_PARAMETER_NAME,
                IMAGE_ASSET_INPUT_PARAMETER_NAME,
                SHOT_ASSET_INPUT_PARAMETER_NAME,
                SHOT_PICKER_INPUT_PARAMETER_NAME,
            }:
                self._mark_deleted_document_source(source_node, target_name)
                current_source = self._hmb_connected_source_nodes.get(target_name)
                self._hmb_release_picker_receipts(source_node, target_name)
                if current_source is not None and current_source is not source_node:
                    # A delayed removal for the deleted owner cannot clear a
                    # newer connection's input/cache on the same physical port.
                    return None
                if target_name == PICKER_INPUT_PARAMETER_NAME:
                    self._hmb_picker_connected = False
                elif target_name == SOUND_INPUT_PARAMETER_NAME:
                    self._hmb_sound_connected = False
                elif target_name in {
                    IMAGE_ASSET_INPUT_PARAMETER_NAME,
                    SHOT_ASSET_INPUT_PARAMETER_NAME,
                }:
                    self._hmb_image_asset_connected = False
                self._hmb_connected_source_nodes.pop(target_name, None)
                self._hmb_verified_prompt_inputs = None
                self._hmb_media_preview_source_ports.pop(target_name, None)
                self._hmb_refresh_media_preview_sources()
                try:
                    _set_parameter_value(
                        self,
                        target_name,
                        {} if target_name in {SHOT_PICKER_INPUT_PARAMETER_NAME, SOUND_INPUT_PARAMETER_NAME} else "",
                    )
                except Exception as exc:
                    _diagnostic_exception("Source input clear failed", exc)
                self._schedule_prompt_sync()
        except Exception as exc:
            _diagnostic_exception("Picker disconnect synchronization failed", exc)
        try:
            return super().after_incoming_connection_removed(source_node, source_parameter, target_parameter)
        except Exception as exc:
            _diagnostic_exception("Parent incoming connection removal hook failed", exc)
            return None

    def after_node_deleted(self, *args: Any, **kwargs: Any) -> Any:
        """Invalidate every deferred Prompt write before the host tears us down."""

        def invalidate() -> None:
            self._hmb_node_deleted = True
            self._hmb_verified_prompt_inputs = None
            self._hmb_prompt_shot_views = {}
            self._hmb_initial_source_hydration_pending = False
            self._hmb_compiled_prompt_pairs = {}
            self._hmb_compile_cache_epoch = int(getattr(self, "_hmb_compile_cache_epoch", 0)) + 1
            self._hmb_sync_generation = (
                int(getattr(self, "_hmb_sync_generation", 0) or 0) + 1
            )
            self._hmb_sync_queued_token = None
            self._hmb_prompt_notification_generation = (
                int(
                    getattr(
                        self, "_hmb_prompt_notification_generation", 0
                    )
                    or 0
                )
                + 1
            )
            self._hmb_pending_prompt_notification = None
            self._hmb_shot_media_notification_generation = (
                int(
                    getattr(
                        self,
                        "_hmb_shot_media_notification_generation",
                        0,
                    )
                    or 0
                )
                + 1
            )
            self._hmb_pending_shot_media_notifications = {}

        first_delete = not bool(getattr(self, "_hmb_node_deleted", False))
        if first_delete:
            # Do not wait for _hmb_sync_lock here. A worker can hold it while a
            # retained-mode request waits for this very deletion callback,
            # creating a host freeze. Flag/generation invalidation is immediate;
            # every deferred commit re-checks ownership before publication.
            invalidate()
            from _hmb_shot_routing import release_source_receiver
            for source in tuple(getattr(self, "_hmb_connected_source_nodes", {}).values()):
                release_source_receiver(source, self)
            self._hmb_schedule_analysis_catalog_refresh()
        if first_delete and not bool(
            getattr(self, "_hmb_deletion_reconcile_called", False)
        ):
            self._hmb_deletion_reconcile_called = True
            try:
                from _hmb_shot_routing import schedule_post_deletion_reconcile

                schedule_post_deletion_reconcile(self)
            except Exception as exc:
                _diagnostic_exception(
                    "Post-deletion Shot routing schedule failed", exc
                )
        if bool(getattr(self, "_hmb_delete_parent_called", False)):
            return None
        self._hmb_delete_parent_called = True
        parent = getattr(super(), "after_node_deleted", None)
        return parent(*args, **kwargs) if callable(parent) else None

    def _restore_picker_connection_state(self) -> None:
        try:
            image_asset_payload = _parse_image_asset_payload(
                _get_parameter_raw(self, IMAGE_ASSET_INPUT_PARAMETER_NAME)
            )
            if image_asset_payload:
                self._hmb_image_asset_connected = True
            payload = _parse_picker_payload(_get_parameter_raw(self, PICKER_INPUT_PARAMETER_NAME))
            if payload:
                self._hmb_picker_connected = True
            self._sync_prompt_output_now(
                allow_picker_hydration_pending=True
            )
        except Exception as exc:
            _diagnostic_exception("Picker connection state restore failed", exc)

    def after_deserialize(self, *args: Any, **kwargs: Any) -> Any:
        result = None
        try:
            result = super().after_deserialize(*args, **kwargs)
        except Exception as exc:
            _diagnostic_exception("Parent after_deserialize hook failed", exc)
        self._hmb_initial_shot_autoclaim_pending = False
        self._hmb_initial_shot_preferred_uuid = ""
        self._hmb_initial_shot_exact_refresh_pending = False
        self._arm_routing_hydration_rebase(
            _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
        )
        self._ensure_prompt_output()
        self._restore_picker_connection_state()
        self._schedule_post_hydration_shot_reconcile()
        return result

    def after_load(self, *args: Any, **kwargs: Any) -> Any:
        result = None
        try:
            result = super().after_load(*args, **kwargs)
        except Exception as exc:
            _diagnostic_exception("Parent after_load hook failed", exc)
        self._hmb_initial_shot_autoclaim_pending = False
        self._hmb_initial_shot_preferred_uuid = ""
        self._hmb_initial_shot_exact_refresh_pending = False
        self._arm_routing_hydration_rebase(
            _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
        )
        self._ensure_prompt_output()
        self._restore_picker_connection_state()
        self._schedule_post_hydration_shot_reconcile()
        return result

    def on_loaded(self, *args: Any, **kwargs: Any) -> Any:
        result = None
        try:
            result = super().on_loaded(*args, **kwargs)
        except Exception as exc:
            _diagnostic_exception("Parent on_loaded hook failed", exc)
        self._hmb_initial_shot_autoclaim_pending = False
        self._hmb_initial_shot_preferred_uuid = ""
        self._hmb_initial_shot_exact_refresh_pending = False
        self._arm_routing_hydration_rebase(
            _get_parameter_raw(self, WIDGET_PARAMETER_NAME)
        )
        self._ensure_prompt_output()
        self._restore_picker_connection_state()
        self._schedule_post_hydration_shot_reconcile()
        return result

    def validate_in_execution_environment(self) -> list[Exception] | None:
        from _hmb_connection_management import validate_worker_shot

        validate = getattr(super(), "validate_in_execution_environment", None)
        return validate_worker_shot(self, WIDGET_PARAMETER_NAME, validate() if callable(validate) else None)

    async def aprocess(self) -> None:
        if getattr(self, "_hmb_node_deleted", False):
            return
        self._reconcile_shared_shot_edges()
        self._reconcile_connected_source_inputs_from_graph()
        scope = self._hmb_shot_channel_subscription()
        if scope["enabled"] and self._hmb_registered_image_shot_source is not None:
            channel, shot = scope["channel_uuid"], scope["shot_uuid"]

            def check_shot():
                current = self._hmb_shot_channel_subscription()
                if (self._hmb_node_deleted or not current["enabled"]
                        or (current["channel_uuid"], current["shot_uuid"]) != (channel, shot)):
                    raise RuntimeError("분석 대기 중 실행할 Prompt 샷이 변경되었습니다.")

            await self._hmb_prepare_shot_analysis(channel_uuid=channel, shot_uuid=shot, check_live=check_shot)
            check_shot()
        self.process()

    def process(self) -> None:
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        if self._hmb_manual_rebind_pending():
            raise RuntimeError("Legacy Prompt requires an explicit Shot rebind before execution.")
        self._ensure_prompt_output()
        # The workflow executor owns normal process-output propagation.
        _begin_prompt_output_side_effect_callback(self)
        try:
            self._sync_prompt_output_now()
        finally:
            _end_prompt_output_side_effect_callback(self)
        return None
