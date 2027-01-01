from __future__ import annotations

from collections import Counter, OrderedDict
from concurrent.futures import Future
from array import array
from contextlib import contextmanager
from functools import lru_cache
from itertools import islice
from pathlib import Path
import asyncio
import base64
import copy
import contextvars
import errno
import hashlib
import importlib.util
import inspect
from io import BytesIO
import json
import logging
import os
import re
import shutil
import stat
import struct
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Sequence
import unicodedata
from urllib.parse import unquote, urlparse
import uuid
import weakref


_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from _hmb_deletion_guard import hmb_binding_mutation
from _hmb_image_asset_sites import (
    _mapped_path, run_site_folder_command, get_site_settings, save_site_settings,
    site_profiles, verify_folder_identity, image_execution_workspace,
)
from _hmb_node_controls import add_project_folder_parameter, add_site_folder_parameter, create_image_canvas_loader
from _hmb_project import (
    PRODUCTION_PROJECTS_ROOT,
    project_display_name,
    project_from_asset_payload,
    relocate_production_projects_path,
    resolve_project_drive_path as _resolve_image_path,
)


def _load_hmb_common():
    module_path = _THIS_DIR / "_hmb_common.py"
    module_name = "_hmb_gp_production_common"
    existing = sys.modules.get(module_name)
    if (
        existing is not None
        and Path(getattr(existing, "__file__", "")).resolve() == module_path.resolve()
    ):
        return existing
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load HMB common module: {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_hmb = _load_hmb_common()
try:
    import _hmb_shot_routing  # type: ignore
except Exception:
    _hmb_shot_routing = None  # type: ignore

DataNode = _hmb.DataNode
Parameter = _hmb.Parameter
ParameterMode = _hmb.ParameterMode
set_output = _hmb.set_output
parameter_exists = getattr(
    _hmb,
    "parameter_exists",
    lambda node, name: name in getattr(node, "parameters", {}),
)

IMAGE_SOURCE_TYPE_CHOICES = _hmb.IMAGE_SOURCE_TYPE_CHOICES
PROJECT_REFRESH_TIMEOUT_SECONDS = 30
IMAGE_MAIN_TYPE_UNCLASSIFIED = _hmb.IMAGE_MAIN_TYPE_UNCLASSIFIED
IMAGE_MAIN_TYPE_CHOICES = _hmb.IMAGE_MAIN_TYPE_CHOICES
IMAGE_SUB_TYPE_CHOICES = _hmb.IMAGE_SUB_TYPE_CHOICES
IMAGE_SOURCE_TYPE_UNCLASSIFIED = _hmb.IMAGE_SOURCE_TYPE_UNCLASSIFIED
IMAGE_SOURCE_TYPE_LEGACY_UNCLASSIFIED = _hmb.IMAGE_SOURCE_TYPE_LEGACY_UNCLASSIFIED
ACTOR_COLOR_PICK_CHOICES = _hmb.ACTOR_COLOR_PICK_CHOICES
OBJECT_COLOR_PICK_CHOICES = _hmb.OBJECT_COLOR_PICK_CHOICES
image_color_pick_choices_for_taxonomy = _hmb.image_color_pick_choices_for_taxonomy
image_sub_type_choices_for_main_type = _hmb.image_sub_type_choices_for_main_type
image_taxonomy_wire_pair = _hmb.image_taxonomy_wire_pair
image_taxonomy_payload = _hmb.image_taxonomy_payload

try:
    from griptape_nodes.exe_types.core_types import ParameterList  # type: ignore
except Exception:
    ParameterList = None  # type: ignore

try:
    from griptape_nodes.traits.widget import Widget  # type: ignore
except Exception:
    Widget = None  # type: ignore


WIDGET_NAME = "HMBImageAssetLibraryWidget"
WIDGET_LIBRARY_NAME = "HMB_GP_Production"
WIDGET_STATE_PARAMETER = "HMB_IMAGE_ASSET_STATE"
THUMBNAIL_PATCH_PARAMETER = "HMB_IMAGE_ASSET_THUMBNAIL_PATCH"
THUMBNAIL_BRIDGE_WIDGET_NAME = "HMBImageAssetThumbnailPatchBridgeWidget"
THUMBNAIL_BRIDGE_SCHEMA = "hmb-image-asset-thumbnail-bridge"
THUMBNAIL_BRIDGE_VERSION = 1
PROJECT_ROOT_PARAMETER = "PROJECT_ROOT"
SITE_FOLDER_DRAFT_PARAMETER = "HMB_SITE_FOLDER_DRAFT"
IMAGE_IMPORT_PARAMETER = "IMAGE_IMPORT_IN"
OUTPUT_PARAMETER = "IMAGE_ASSET_OUT"
MEDIA_OUTPUT_PARAMETER = "IMAGE_OUT"
SHOT_ASSET_OUTPUT_PARAMETER = "SHOT_ASSET_OUT"
IMAGE_BASH_IMAGES_OUTPUT_PARAMETER = "IMAGE_BASH_IMAGES_OUT"
IMAGE_BASH_CONTEXT_OUTPUT_PARAMETER = "IMAGE_BASH_CONTEXT_OUT"
IMAGE_BASH_CONTEXT_SCHEMA = "hmb-image-bash-inputs-v1"
IMAGE_BASH_WORKSPACE_REQUEST_SCHEMA = "hmb-image-bash-workspace-edit-v1"
IMAGE_BASH_WORKSPACE_EDIT_SCHEMA = "hmb-image-bash-workspace-mutation-v1"
IMAGE_BASH_WORKSPACE_EDIT_KEY = "image_bash_workspace_edit"
MAX_IMAGE_BASH_MUTATION_RECEIPTS = 128
MAX_IMAGE_BASH_AUTHORITY_VIEW_BYTES = 512 * 1024
_WIDGET_AUTHORITY_ERRORS = {"state_changed", "view_too_large", "unavailable"}
OUTPUT_DISPLAY_NAME = "ASSET_OUT"
MEDIA_OUTPUT_DISPLAY_NAME = "Video Generation Out"
STATE_SCHEMA = "hmb-image-asset-library-state"
OUTPUT_SCHEMA = "hmb-image-asset-library-binding"
STATE_VERSION = 4
RESET_HANDOFF_SCHEMA = "hmb-image-asset-reset-handoff"
RESET_HANDOFF_VERSION = 1
RESET_HANDOFF_IDENTITY_CONTRACT = (
    "preserve-channel-shot-new-publisher-runtime-v1"
)
UI_EDIT_REVISION_KEY = "ui_edit_revision"
IMAGE_ASSET_EDIT_SCHEMA = "hmb-image-asset-edit-v1"
IMAGE_ASSET_CANVAS_LOAD_SCHEMA = "hmb-image-asset-canvas-load-v1"
WIDGET_RUNTIME_LEASE_KEY = "widget_runtime_lease"
IMAGE_ASSET_EDIT_CATALOG_FIELDS = (
    "catalog_root", "project_root", "project_uid", "project_cache_uid",
    "manifest_signature", "folder_signature", "scan_revision",
)
IMAGE_ASSET_EDIT_PUBLICATION_HISTORY = 3
IMAGE_ASSET_CATALOG_SEARCH_FIELDS = (
    "asset_id", "image_name", "relative_path", "image_main_type", "image_sub_type",
    "source_kind", "asset_library_id", "source_uid", "registration_revision",
)
IMAGE_ASSET_EDIT_FIELDS = (
    "root_edit_enabled", "selected_folder_path", "expanded_folders",
    "selected_main_type", "selected_sub_type", "selected_source_view", "my_upload_only",
    "search", "language", "asset_view_mode", "refresh_revision", "refresh_folder",
    "thumbnail_request", "asset_registration_request", "asset_cleanup_request", "site_settings_request",
    "disconnect_import_uid", "shot_routing", "shot_hierarchy", "shot_hierarchy_request",
    "image_bash_workspace", "image_bash_active", "image_bash_workspace_request", IMAGE_BASH_WORKSPACE_EDIT_KEY,
)
MAX_UI_EDIT_REVISION = (1 << 53) - 1
OUTPUT_VERSION = 4
IMAGE_BINDING_CAPABILITY_SCHEMA = "hmb-image-source-binding-capabilities"
IMAGE_BINDING_CAPABILITY_VERSION = 1
MAX_ASSETS = 5000
MAX_FOLDERS = 5000
MAX_PROJECTS = 500
MAX_SELECTED_IMAGES = 50
MAX_SHOTS = 5
MAX_SHOT_IMAGES = MAX_SELECTED_IMAGES
MAX_THUMBNAIL_HYDRATION_BATCH = 64
SHOT_ROUTING_SCHEMA = "hmb-shot-routing"
SHOT_ROUTING_VERSION = 1
SHOT_ROUTING_SNAPSHOT_SCHEMA = "hmb-shot-routing-snapshot"
SHOT_ROUTING_SNAPSHOT_VERSION = 1
SHOT_ROUTING_CATALOG_SCHEMA = "hmb-shot-routing-catalog"
SHOT_ROUTING_CATALOG_VERSION = 1
MAX_IMPORT_BYTES = 100 * 1024 * 1024
MAX_IMPORT_BASE64_CHARS = ((MAX_IMPORT_BYTES + 2) // 3) * 4 + 4096
try:
    _CONFIGURED_IMPORT_TOTAL_BYTES = int(
        os.environ.get("HMB_IMAGE_IMPORT_TOTAL_BYTES", 512 * 1024 * 1024)
    )
except (TypeError, ValueError):
    _CONFIGURED_IMPORT_TOTAL_BYTES = 512 * 1024 * 1024
MAX_IMPORT_TOTAL_BYTES = max(MAX_IMPORT_BYTES, _CONFIGURED_IMPORT_TOTAL_BYTES)
MAX_INPUT_NESTING = 64
MAX_INPUT_NODES = max(MAX_ASSETS * 16, 8192)
MANIFEST_NAMES = ("hmb_image_assets.json", ".hmb_image_assets.json")
ASSET_METADATA_DIRECTORY_NAME = ".json"
ASSET_MANIFEST_SCHEMA = "hmb-image-assets"
ASSET_MANIFEST_VERSION = 1
ASSET_MANIFEST_LOCK_NAME = ".hmb_image_assets.lock"
ASSET_MANIFEST_LOCK_TIMEOUT_SECONDS = 60.0
ASSET_THUMBNAIL_LOCK_TIMEOUT_SECONDS = 10.0
# Historic ImageAsset layouts are recognized only when converting saved paths.
_RETIRED_PROJECTS_ROOT = "//fin-rcomp1/Composite_Team/projects_AI"


def _relocate_image_project_path(value: Any) -> str:
    """Replace retired saved addresses in memory; never read the old storage."""
    text = str(value or "").strip()
    if not text or text.startswith(("http://", "https://", "data:", "blob:")):
        return text
    # This conversion is string-only. Cache short project paths, never media,
    # remote URLs, filesystem facts, selected rows or mutable catalog objects.
    if len(text) <= 512 and text.startswith(PRODUCTION_PROJECTS_ROOT + "/") and "?" not in text and "#" not in text:
        return _mapped_image_path(text, PRODUCTION_PROJECTS_ROOT)
    return _relocated_image_path(text, PRODUCTION_PROJECTS_ROOT)


@lru_cache(maxsize=4096)
def _mapped_image_path(text: str, destination: str) -> str:
    return _relocated_image_path(text, destination)


def _relocated_image_path(text: str, destination: str) -> str:
    path = text.replace("\\", "/")
    prefix = _RETIRED_PROJECTS_ROOT
    if path.casefold() == prefix.casefold() or path.casefold().startswith(prefix.casefold() + "/"):
        parts = path[len(prefix):].strip("/").split("/")
        if not parts[0]:
            return destination
        if any(part in (".", "..") for part in parts):
            return text
        if len(parts) > 1 and parts[1].casefold() == "ai_ct_image":
            parts.pop(1)
        path = "/".join((destination, parts[0], "Ai_Ct_image", *parts[1:]))
    if any(part in (".", "..") for part in path.split("/")):
        return text
    path = relocate_production_projects_path(path)
    if not (path == destination or path.startswith(destination + "/")):
        return text
    flat = re.fullmatch(r"(.*?/projects)/ai_ct_image(?:/([^/]+)(/.*)?)?/?", path, re.IGNORECASE)
    if flat:
        base, show, suffix = flat.groups()
        return base if not show else base + "/" + show + "/Ai_Ct_image" + (suffix or "")
    nested = re.fullmatch(r"(.*?/projects/([^/]+)/ai_ct_image)/([^/]+)(/.*)?", path, re.IGNORECASE)
    if nested and nested[2].casefold() == nested[3].casefold():
        return nested[1] + (nested[4] or "")
    return path


DEFAULT_PROJECTS_ROOT = Path(PRODUCTION_PROJECTS_ROOT)
IMAGE_EXTENSIONS = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".tif",
        ".tiff",
        ".bmp",
        ".gif",
        ".exr",
    }
)
ASSET_NODE_WIDTH = 1600
ASSET_NODE_HEIGHT = 1200
_LOGGER = logging.getLogger("griptape_nodes")
_DIAGNOSTIC_PREFIX = "[HMB_GP_Production][HMBImageAssetLibrary]"
_ASSET_MANIFEST_LOCK_GUARD = threading.Lock()
_ASSET_MANIFEST_LOCKS: Dict[str, threading.Lock] = {}
_ASSET_MANIFEST_CACHE_LOCK = threading.Lock()
_ASSET_MANIFEST_CACHE: Dict[
    tuple[str, str], Dict[str, Dict[str, Any]]
] = {}
_ASSET_MANIFEST_CACHE_LIMIT = 32
_ASSET_RESOLUTION_CACHE_LIMIT = 256
_ASSET_THUMBNAIL_LOCK = threading.Lock()
_ASSET_THUMBNAIL_URLS: "OrderedDict[str, str]" = OrderedDict()
_ASSET_THUMBNAIL_FLIGHTS: Dict[str, tuple[threading.Lock, int]] = {}
try:
    _ASSET_THUMBNAIL_CACHE_MAX_ENTRIES = max(
        64,
        min(
            4096,
            int(os.environ.get("HMB_IMAGE_THUMBNAIL_CACHE_ENTRIES", "1024")),
        ),
    )
except (TypeError, ValueError):
    _ASSET_THUMBNAIL_CACHE_MAX_ENTRIES = 1024
try:
    _ASSET_THUMBNAIL_CACHE_MAX_BYTES = max(
        32 * 1024 * 1024,
        min(
            2 * 1024 * 1024 * 1024,
            int(
                os.environ.get(
                    "HMB_IMAGE_THUMBNAIL_CACHE_BYTES",
                    str(256 * 1024 * 1024),
                )
            ),
        ),
    )
except (TypeError, ValueError):
    _ASSET_THUMBNAIL_CACHE_MAX_BYTES = 256 * 1024 * 1024
_ASSET_THUMBNAIL_CACHE_ROOT = Path(
    os.environ.get("HMB_IMAGE_THUMBNAIL_CACHE", "")
    or (
        Path(os.environ["LOCALAPPDATA"])
        / "HMB_GP_Production"
        / "cache"
        / "image_thumbnails"
        if os.environ.get("LOCALAPPDATA")
        else _THIS_DIR / ".tmp" / "image_thumbnails"
    )
)
_ASSET_THUMBNAIL_CACHE_WARNING_EMITTED = False
_ASSET_THUMBNAIL_CACHE_PRUNE_PENDING = False
_ASSET_THUMBNAIL_CACHE_DEFER_COUNT = 0
def _configured_catalog_index_root() -> Path:
    """Keep the workstation index in the global workspace across workflow/project changes."""
    workspace = os.environ.get("GTN_CONFIG_WORKSPACE_DIRECTORY", "")
    try:
        from griptape_nodes.retained_mode.engine import has_current_engine
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

        if has_current_engine():
            workspace = GriptapeNodes.ConfigManager().configured_global_workspace_path()
    except (ImportError, AttributeError, OSError, RuntimeError, ValueError):
        pass
    # Older SDKs and standalone workers need the Desktop workspace setting.
    if not workspace and os.environ.get("APPDATA"):
        desktop_config = Path(os.environ["APPDATA"]) / "Griptape Nodes" / "gtn-workspace.json"
        try:
            workspace = json.loads(desktop_config.read_text(encoding="utf-8-sig"))["workspaceDirectory"]
        except (OSError, ValueError, TypeError, KeyError):
            pass
    if not isinstance(workspace, (Path, str)) or not Path(workspace).expanduser().is_absolute():
        workspace = Path.home() / "Documents" / "GriptapeNodes"
    return Path(workspace).expanduser() / ".json" / "hmb_image_catalogs"


_ASSET_CATALOG_INDEX_ROOT = _configured_catalog_index_root()
_LEGACY_CATALOG_INDEX_ROOT = _ASSET_THUMBNAIL_CACHE_ROOT.parent / "image_catalogs"
_ASSET_CATALOG_INDEX_SCHEMA = "hmb-image-asset-catalog-index"
_ASSET_CATALOG_INDEX_VERSION = 2
_ASSET_CATALOG_INDEX_MAX_BYTES = 32 * 1024 * 1024
_ASSET_CATALOG_INDEX_LOCK = threading.Lock()
_ASSET_THUMBNAIL_CACHE_PROCESS_LOCK_NAME = ".hmb-thumbnail-cache.lock"
_ASSET_PROJECT_CACHE_UID_FIELD = "project_cache_uid"
_ASSET_PROJECT_CACHE_UID_PREFIX = "hmbpc1:"
_ASSET_PROJECT_CACHE_UID_LOCK = threading.Lock()
_ASSET_PROJECT_CACHE_UIDS: "OrderedDict[tuple[str, str], str]" = OrderedDict()
_ASSET_PROJECT_CACHE_UID_LIMIT = 64
_SHARED_CATALOG_CACHE_LOCK = threading.RLock()
_SHARED_CATALOG_CACHE: "OrderedDict[tuple[str, str, str], Dict[str, Any]]" = OrderedDict()
_SHARED_CATALOG_ROOT_BINDINGS: "OrderedDict[str, tuple[str, str, str]]" = OrderedDict()
_SHARED_CATALOG_CACHE_LIMIT = 32
_CATALOG_READS: Dict[tuple, Future] = {}
_CATALOG_SESSION_LOCKS: Dict[tuple, Any] = {}
_WARM_PROJECT_LIST: Dict[str, Any] = {}
_LOCAL_CATALOG_PREVIEWS: "OrderedDict[tuple, Dict[str, Any]]" = OrderedDict()
_LOCAL_CATALOG_PREVIEW_LIMIT = 4
# Process-only directory facts. Workflow or local-index data cannot seed these.
_CATALOG_INVENTORIES = OrderedDict()
_CATALOG_INVENTORIES_LOCK = threading.Lock()
_RAW_FOLDER_PROBE_BATCH = 8
CATALOG_PROBE_OPERATION = "catalog_probe"
CATALOG_PROBE_MANIFEST_SECONDS = 3.0
CATALOG_PROBE_FOLDER_SECONDS = 10.0
CATALOG_PROBE_STABLE_WRITE_SECONDS = 1.0
_SHARED_PROBE_LOCK = threading.RLock()
_SHARED_PROBE_FLIGHTS: Dict[tuple, Dict[str, Any]] = {}
_SHARED_PROBE_RESULTS: OrderedDict = OrderedDict()
_SHARED_PROBE_LIMIT = 96


def _shared_project_probe_value(state, kind, read, *, ttl=0.0):
    """Share read-only catalog work, never a node's authoring state.

    Baseline signatures isolate a refreshed/rebound node from older work.
    Manual refresh bypasses this helper. Each recipient owns its completion
    generation and merges with its live selections on its own host loop.
    """
    fields = ("catalog_root", "project_root", "project_id", "project_uid",
              "project_cache_uid", "manifest_signature", "folder_signature")
    identity = tuple(str(state.get(field) or "").replace("\\", "/") for field in fields)
    if not all(identity):
        return read()
    key = (*identity, kind)
    with _SHARED_PROBE_LOCK:
        cached = _SHARED_PROBE_RESULTS.get(key)
        if cached is not None:
            if time.monotonic() < cached[0]:
                _SHARED_PROBE_RESULTS.move_to_end(key)
                return copy.deepcopy(cached[1])
            _SHARED_PROBE_RESULTS.pop(key, None)
        job = _SHARED_PROBE_FLIGHTS.get(key)
        owner = job is None
        if owner:
            job = {"done": threading.Event(), "result": None, "error": None}
            _SHARED_PROBE_FLIGHTS[key] = job
    if not owner:
        if not job["done"].wait(30):
            raise TimeoutError("Shared ImageAsset catalog probe is still pending")
        if job["error"] is not None:
            raise job["error"]
        return copy.deepcopy(job["result"])
    try:
        result = read()
        job["result"] = copy.deepcopy(result)
        if ttl > 0:
            with _SHARED_PROBE_LOCK:
                _SHARED_PROBE_RESULTS[key] = (time.monotonic() + ttl, job["result"])
                _SHARED_PROBE_RESULTS.move_to_end(key)
                while len(_SHARED_PROBE_RESULTS) > _SHARED_PROBE_LIMIT:
                    _SHARED_PROBE_RESULTS.popitem(last=False)
        return result
    except BaseException as exc:
        job["error"] = exc
        raise
    finally:
        with _SHARED_PROBE_LOCK:
            _SHARED_PROBE_FLIGHTS.pop(key, None)
            job["done"].set()


def _diagnostic_exception(context: str, exc: BaseException) -> None:
    try:
        _LOGGER.exception("%s %s: %s", _DIAGNOSTIC_PREFIX, context, exc)
    except Exception:
        return


def _diagnostic_warning(context: str, message: Any) -> None:
    try:
        _LOGGER.warning("%s %s: %s", _DIAGNOSTIC_PREFIX, context, _clean(message))
    except Exception:
        return


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _project_root_text(value: Any) -> str:
    """Resolve FileSystemPicker values without recursive/cyclic traversal."""
    keys = ("path", "file_path", "filepath", "value", "uri", "url", "filename")
    stack: List[tuple[Any, int]] = [(value, 0)]
    visited: set[int] = set()
    examined = 0
    while stack and examined < MAX_INPUT_NODES:
        current, depth = stack.pop()
        examined += 1
        if current is None or depth > MAX_INPUT_NESTING:
            continue
        if isinstance(current, Path):
            return _relocate_image_project_path(current)
        if isinstance(current, bytes):
            return _relocate_image_project_path(current.decode("utf-8", errors="replace"))
        if isinstance(current, dict):
            identity = id(current)
            if identity in visited:
                continue
            visited.add(identity)
            for key in reversed(keys):
                if key in current:
                    stack.append((current.get(key), depth + 1))
            continue
        if isinstance(current, (list, tuple, set)):
            identity = id(current)
            if identity in visited:
                continue
            visited.add(identity)
            items = list(current)
            for item in reversed(items):
                stack.append((item, depth + 1))
            continue
        if not isinstance(current, str):
            identity = id(current)
            if identity in visited:
                continue
            visited.add(identity)
            found_attribute = False
            for attribute in reversed(keys):
                try:
                    candidate = getattr(current, attribute, None)
                except Exception:
                    continue
                if candidate is not None:
                    found_attribute = True
                    stack.append((candidate, depth + 1))
            if found_attribute:
                continue
        text = _clean(current).strip('"').strip("'")
        if text[:1] in {"[", "{"} and depth < MAX_INPUT_NESTING:
            try:
                stack.append((json.loads(text), depth + 1))
                continue
            except Exception:
                pass
        if text.casefold().startswith("file:"):
            text = _decode_file_uri(text)
        return _relocate_image_project_path(os.path.expandvars(text))
    return ""


def _non_negative_int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except Exception:
        return 0


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _image_asset_source_view(value: Any) -> str:
    view = _clean(value).casefold()
    return view if view in {"project", "user", "owned", "default"} else "project"


def _count_catalog_asset_folders(counts: Dict[str, int], relative_path: Any) -> None:
    parts = _clean(relative_path).replace("\\", "/").strip("/").split("/")[:-1]
    for depth in range(len(parts) + 1):
        folder = "/".join(parts[:depth])
        counts[folder] = counts.get(folder, 0) + 1


def _catalog_project_folder_counts(assets: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    counts = {"": 0}
    for asset in assets:
        if asset.get("source_kind") == "project":
            _count_catalog_asset_folders(counts, asset.get("relative_path"))
    return counts


class _ImageCatalogSearchIndex:
    """Immutable, background-built substring index; no files or SDK access."""

    def __init__(self, assets: Sequence[Dict[str, Any]], cancelled: Callable[[], bool] = lambda: False):
        self.assets = tuple({key: _clean(asset.get(key)) for key in IMAGE_ASSET_CATALOG_SEARCH_FIELDS}
                            for asset in assets)
        self.texts: List[str] = []
        self.postings: Dict[str, Any] = {}
        self.owned_rows = array("I")
        self.folder_counts: Dict[str, int] = {}
        self.stats = {"records": len(assets), "queries": 0, "candidate_checks": 0}
        for number, asset in enumerate(self.assets):
            if number % 256 == 0 and cancelled():
                raise InterruptedError("Catalog index retired")
            text = "\n".join(_clean(asset.get(key)).lower() for key in
                ("asset_id", "image_name", "relative_path", "image_main_type", "image_sub_type"))
            self.texts.append(text)
            for gram in set(text[pos:pos + 3] for pos in range(max(0, len(text) - 2))):
                self.postings.setdefault(gram, array("I")).append(number)
            if asset.get("source_kind") == "project":
                if asset["registration_revision"]:
                    self.owned_rows.append(number)
                _count_catalog_asset_folders(self.folder_counts, asset.get("relative_path"))

    def query(self, request: Dict[str, Any], cancelled: Callable[[], bool] = lambda: False) -> Dict[str, Any]:
        needle = str(request.get("query") or "").strip().lower()
        folder = _clean(request.get("folder")).replace("\\", "/").strip("/").lower()
        view = _image_asset_source_view(request.get("source_view"))
        source = "user" if view == "user" else "project"
        candidates: Any = self.owned_rows if view == "owned" else range(len(self.assets))
        if len(needle) >= 3:
            grams = {needle[pos:pos + 3] for pos in range(len(needle) - 2)}
            candidates = min([candidates, *(self.postings.get(gram, ()) for gram in grams)], key=len)
        matches = []
        for position, number in enumerate(candidates):
            if position % 256 == 0 and cancelled():
                raise InterruptedError("Catalog query retired")
            asset = self.assets[number]
            relative = _clean(asset.get("relative_path")).replace("\\", "/").lower()
            if (asset.get("source_kind") != source
                    or (view == "owned" and not asset["registration_revision"])
                    or (view == "default" and relative.startswith("site:"))):
                continue
            if (view == "project" and folder
                    and not (relative == folder or relative.startswith(folder + "/"))):
                continue
            self.stats["candidate_checks"] += 1
            if not needle or needle in self.texts[number]:
                matches.append(number)
        self.stats["queries"] += 1
        limit = min(80, max(1, _non_negative_int(request.get("limit")) or 80))
        offset = min(_non_negative_int(request.get("offset")), ((len(matches) - 1) // limit) * limit if matches else 0)
        return {"total": len(matches), "offset": offset, "limit": limit,
            "asset_library_ids": [_clean(self.assets[number].get("asset_library_id")) for number in matches[offset:offset + limit]]}


def _default_thumbnail_bridge(runtime_instance_id: Any = "") -> Dict[str, Any]:
    return {
        "schema": THUMBNAIL_BRIDGE_SCHEMA,
        "version": THUMBNAIL_BRIDGE_VERSION,
        "runtime_instance_id": _clean(runtime_instance_id),
        WIDGET_RUNTIME_LEASE_KEY: "",
        "operation": "idle",
        "phase": "idle",
        "request_id": "",
        "catalog_page_version": 1,
    }


def _normalize_thumbnail_bridge(value: Any) -> Dict[str, Any]:
    raw = _parse_mapping(value)
    bridge = _default_thumbnail_bridge(raw.get("runtime_instance_id"))
    bridge[WIDGET_RUNTIME_LEASE_KEY] = _uuid_text(raw.get(WIDGET_RUNTIME_LEASE_KEY))
    operation = _clean(raw.get("operation")).casefold()
    phase = _clean(raw.get("phase")).casefold()
    if operation == "widget_authority" and phase in {"request", "result"}:
        bridge.update(operation=operation, phase=phase,
            request_id=_clean(raw.get("request_id"))[:128])
        if phase == "request" and raw.get("include_view") is True:
            bridge["include_view"] = True
        if phase == "result":
            bridge["canonical_node_name"] = _clean(raw.get("canonical_node_name"))[:512]
            request_runtime = _uuid_text(raw.get("request_runtime_instance_id"))
            if request_runtime:
                bridge["request_runtime_instance_id"] = request_runtime
            error = _clean(raw.get("authority_error"))
            if error in _WIDGET_AUTHORITY_ERRORS:
                bridge["authority_error"] = error
                return bridge
            scope = raw.get("canonical_scope")
            if isinstance(scope, dict) and scope.get("schema") == "hmb-image-bash-widget-authority-v1":
                wire = _json_text(scope)
                if len(wire.encode("utf-8")) <= 65536:
                    bridge["canonical_scope"] = copy.deepcopy(scope)
                    bridge["canonical_scope_sha256"] = hashlib.sha256(wire.encode("utf-8")).hexdigest()
                    view = raw.get("canonical_view")
                    if isinstance(view, str) and len(view.encode("utf-8")) <= MAX_IMAGE_BASH_AUTHORITY_VIEW_BYTES:
                        bridge["canonical_view"] = view
        return bridge
    if operation in {"cgt_catalog", "cgt_confirm", "cgt_cancel"} and phase in {"request", "result"}:
        bridge.update(operation=operation, phase=phase)
        for key in ("request_id", "session_id", "project_identity"):
            bridge[key] = str(raw.get(key) or "")[:4096 if key == "project_identity" else 128]
        bridge["cgt_project_id"] = _clean(raw.get("cgt_project_id"))[:128]
        if operation == "cgt_confirm" and phase == "request":
            command = raw.get("hierarchy_request")
            if isinstance(command, dict) and len(_json_text(command)) <= 32768:
                bridge["hierarchy_request"] = command
            if raw.get("bind_only") is True:
                bridge["bind_only"] = True
        if phase == "result":
            bridge["outcome"] = _clean(raw.get("outcome"))[:40]
            bridge["state"] = raw.get("state") if isinstance(raw.get("state"), dict) else {}
        return bridge
    if operation == "catalog_page" and phase in {"request", "result"}:
        for field in ("request_id", "session_id", "project_uid", "project_cache_uid", "manifest_signature", "folder_signature"):
            bridge[field] = _clean(raw.get(field))[:256]
        bridge.update(operation=operation, phase=phase,
            scan_revision=_non_negative_int(raw.get("scan_revision")),
            import_revision=_non_negative_int(raw.get("import_revision")),
            sequence=_non_negative_int(raw.get("sequence")),
            query=str(raw.get("query") or "")[:256],
            folder=_clean(raw.get("folder")).replace("\\", "/").strip("/")[:4096],
            source_view=_image_asset_source_view(raw.get("source_view")),
            offset=_non_negative_int(raw.get("offset")), limit=min(80, max(1, _non_negative_int(raw.get("limit")) or 80)))
        if phase == "result":
            bridge["state"] = raw.get("state") if isinstance(raw.get("state"), dict) else {}
            bridge["outcome"] = _clean(raw.get("outcome"))[:32]
        return bridge
    if operation == CATALOG_PROBE_OPERATION and phase in {"request", "result"}:
        bridge.update(
            {
                "operation": CATALOG_PROBE_OPERATION,
                "phase": phase,
                "request_id": _clean(raw.get("request_id"))[:128],
                "project_uid": _clean(raw.get("project_uid"))[:128],
                "project_cache_uid": _clean(raw.get("project_cache_uid"))[:256],
                "project_root": _project_root_text(raw.get("project_root"))
                .replace("\\", "/")[:4096],
                "manifest_signature": _clean(raw.get("manifest_signature"))[:128],
                "folder_signature": _clean(raw.get("folder_signature"))[:128],
                "scan_revision": _non_negative_int(raw.get("scan_revision")),
                "probe_kind": (
                    "folder"
                    if _clean(raw.get("probe_kind")).casefold() == "folder"
                    else "manifest"
                ),
            }
        )
        if phase == "result":
            outcome = _clean(raw.get("outcome")).casefold()
            bridge["outcome"] = (
                outcome
                if outcome in {"no_change", "changed", "deferred", "offline"}
                else "deferred"
            )
        return bridge
    if operation != "hydrate" or phase not in {"request", "result"}:
        return bridge
    bridge.update(
        {
            "operation": "hydrate",
            "phase": phase,
            "request_id": _clean(raw.get("request_id"))[:128],
            "project_uid": _clean(raw.get("project_uid"))[:128],
            "project_cache_uid": _clean(raw.get("project_cache_uid"))[:256],
            "manifest_signature": _clean(raw.get("manifest_signature"))[:128],
            "scan_revision": _non_negative_int(raw.get("scan_revision")),
            "thumbnail_revision": _non_negative_int(raw.get("thumbnail_revision")),
        }
    )
    ids = raw.get("asset_library_ids")
    if isinstance(ids, list):
        bridge["asset_library_ids"] = list(
            # Match the canonical path-derived identity contract. Truncating
            # only the compact bridge prevents a completed thumbnail from
            # resolving back to its card and leaves the loader spinning.
            dict.fromkeys(_clean(item)[:512] for item in ids if _clean(item))
        )[:MAX_THUMBNAIL_HYDRATION_BATCH]
    if phase == "result":
        entries = raw.get("completed_assets")
        bridge["completed_assets"] = [
            {
                # Asset-library IDs and source UIDs are path-derived and the
                # canonical widget/backend contract permits up to 512 chars.
                # Truncating them only on the compact bridge makes a completed
                # thumbnail impossible to match back to its card, leaving the
                # presentation loader active forever even though the file was
                # generated successfully.
                "asset_library_id": _clean(item.get("asset_library_id"))[:512],
                "source_uid": _clean(item.get("source_uid"))[:512],
                "media_signature": _clean(item.get("media_signature"))[:128],
                "thumbnail_url": _clean(item.get("thumbnail_url"))[:4096],
            }
            for item in (entries if isinstance(entries, list) else [])
            if isinstance(item, dict) and _clean(item.get("asset_library_id"))
        ][:MAX_THUMBNAIL_HYDRATION_BATCH]
        failed = raw.get("failed_asset_library_ids")
        bridge["failed_asset_library_ids"] = list(
            dict.fromkeys(
                _clean(item)[:512]
                for item in (failed if isinstance(failed, list) else [])
                if _clean(item)
            )
        )[:MAX_THUMBNAIL_HYDRATION_BATCH]
    return bridge


def _parse_mapping(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _mode_set(*names: str):
    if ParameterMode is None:
        return None
    values = {
        getattr(ParameterMode, name)
        for name in names
        if getattr(ParameterMode, name, None) is not None
    }
    return values or None


def _parameter_attempts(kwargs: Dict[str, Any]) -> List[Dict[str, Any]]:
    modern = dict(kwargs)
    if modern.get("allowed_modes") is not None:
        modern.pop("allow_input", None)
        modern.pop("allow_output", None)
        modern.pop("allow_property", None)
    attempts = [modern]
    reduced = dict(modern)
    reduced.pop("settable", None)
    attempts.append(reduced)
    legacy = dict(kwargs)
    legacy.pop("settable", None)
    legacy.pop("allowed_modes", None)
    attempts.append(legacy)
    return attempts


def _safe_add_parameter(node: Any, **kwargs: Any) -> None:
    last: Exception | None = None
    for attempt in _parameter_attempts(kwargs):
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
            return getter(name)
    except Exception:
        pass
    parameters = getattr(node, "parameters", {})
    return parameters.get(name) if isinstance(parameters, dict) else None


def _get_parameter_raw(node: Any, name: str) -> Any:
    try:
        return node.get_parameter_value(name)
    except Exception:
        parameter = _get_parameter_obj(node, name)
        return getattr(parameter, "default_value", "") if parameter is not None else ""


def _set_parameter_value(node: Any, name: str, value: Any) -> None:
    try:
        node.set_parameter_value(name, value)
        return
    except Exception:
        parameter = _get_parameter_obj(node, name)
        if parameter is not None:
            parameter.default_value = value


def _taxonomy_payload() -> Dict[str, Any]:
    return image_taxonomy_payload()


def _normalize_image_taxonomy_fields(raw: Any) -> Dict[str, Any]:
    """Preserve authored taxonomy and derive a wire pair only when exact."""
    source = raw if isinstance(raw, dict) else {}
    main_type = _clean(source.get("image_main_type"))
    sub_type = _clean(source.get("image_sub_type"))
    wire_pair = image_taxonomy_wire_pair(main_type, sub_type)
    source_type, scope_candidate = (
        wire_pair
        if wire_pair is not None
        else (IMAGE_SOURCE_TYPE_LEGACY_UNCLASSIFIED, "")
    )
    custom_source_type = _clean(source.get("custom_source_type"))
    return {
        "image_main_type": main_type,
        "image_sub_type": sub_type,
        "source_type": source_type,
        "scope_candidate": scope_candidate,
        "custom_source_type": custom_source_type,
        "color_pick_candidates": image_color_pick_choices_for_taxonomy(
            main_type,
            sub_type,
        ),
    }


def _selectable_source_types() -> List[str]:
    return [
        value
        for value in IMAGE_SOURCE_TYPE_CHOICES
        if value not in {
            IMAGE_SOURCE_TYPE_LEGACY_UNCLASSIFIED,
            IMAGE_SOURCE_TYPE_UNCLASSIFIED,
            "Ignore / Unused",
        }
    ]


def _natural_key(value: Any) -> List[Any]:
    return [
        int(part) if part.isdigit() else part.casefold()
        for part in re.split(r"(\d+)", _clean(value))
    ]


def _is_reparse_point(path: Path) -> bool:
    try:
        attributes = int(
            getattr(path.stat(follow_symlinks=False), "st_file_attributes", 0)
        )
    except Exception:
        attributes = 0
    return bool(
        path.is_symlink()
        or attributes & int(getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))
    )


def _looks_like_direct_project(root: Path) -> bool:
    metadata_root = root / ASSET_METADATA_DIRECTORY_NAME
    if any((metadata_root / name).is_file() for name in MANIFEST_NAMES) or any(
        (root / name).is_file() for name in MANIFEST_NAMES
    ):
        return True
    try:
        children = list(root.iterdir())
    except Exception:
        return False
    visible_directories = [
        child
        for child in children
        if child.is_dir()
        and not child.name.startswith(".")
        and not _is_reparse_point(child)
    ]
    if not visible_directories:
        return True
    if any(
        child.is_file() and child.suffix.casefold() in IMAGE_EXTENSIONS
        for child in children
    ):
        return True
    taxonomy_keys = {
        _taxonomy_key(value)
        for value in _selectable_source_types()
    }
    return any(
        child.is_dir()
        and not _is_reparse_point(child)
        and _taxonomy_key(child.name) in taxonomy_keys
        for child in children
    )


def _image_project_child(root: Path, name: str) -> Path | None:
    """Find one regular child directory, without following a project redirect."""
    candidate = root / name
    try:
        if candidate.is_dir() and not _is_reparse_point(candidate):
            resolved = _resolve_image_path(candidate)
            resolved.relative_to(_resolve_image_path(root))
            return resolved
        # Windows shares are case insensitive. Keep that contract in portable
        # tests and on case-sensitive project mounts as well.
        for child in root.iterdir():
            if child.name.casefold() != name.casefold():
                continue
            if child.is_dir() and not _is_reparse_point(child):
                resolved = _resolve_image_path(child)
                resolved.relative_to(_resolve_image_path(root))
                return resolved
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return None
    return None


def _nested_image_project_root(show: Path) -> Path | None:
    """A show's own Ai_Ct_image is its image boundary, never its pipelines."""
    return _image_project_child(show, "Ai_Ct_image")


def _is_image_project_root(root: Path) -> bool:
    return root.name.casefold() == "ai_ct_image" or (
        root.parent.parent.name.casefold() == "projects"
        and re.fullmatch(r"ai_ct_image_[a-z0-9][a-z0-9_-]*", root.name, re.I) is not None
    )


def _discover_project_catalog(projects_root: Any) -> Dict[str, Any]:
    root_text = _project_root_text(projects_root) or str(DEFAULT_PROJECTS_ROOT)
    root = Path(root_text).expanduser()
    try:
        root = _resolve_image_path(root)
    except Exception:
        root = Path(root_text)
    if Path(root_text) == Path(PRODUCTION_PROJECTS_ROOT) and root != Path(root_text):
        raise ValueError(f"The production catalog must resolve to {PRODUCTION_PROJECTS_ROOT}.")
    if not root.is_dir():
        raise ValueError(
            f"Projects root does not exist or is not a directory: {root}"
        )

    project_paths: List[Path]
    own_nested_root = None if root.name.casefold() == "projects" else _nested_image_project_root(root)
    if own_nested_root is not None:
        project_paths = [own_nested_root]
    elif _is_image_project_root(root) or (root.name.casefold() != "projects" and _looks_like_direct_project(root)):
        project_paths = [root]
    else:
        project_paths = []
        try:
            candidates = list(root.iterdir())
        except Exception as exc:
            raise ValueError(f"Unable to enumerate projects in {root}: {exc}") from exc
        nested_paths: Dict[str, Path] = {}
        for candidate in candidates:
            if len(nested_paths) >= MAX_PROJECTS:
                break
            # The retired global catalog is not a project and is never probed.
            if candidate.name.casefold() == "ai_ct_image":
                continue
            try:
                if not candidate.is_dir() or _is_reparse_point(candidate):
                    continue
                resolved = _resolve_image_path(candidate)
                resolved.relative_to(root)
                nested = _nested_image_project_root(resolved)
            except (OSError, ValueError):
                # Show ACLs vary by artist. One unreadable sibling must not
                # prevent discovery of the projects the artist can open.
                continue
            if nested is not None:
                nested_paths[_project_identity_key(_project_id(nested))] = nested
        project_paths.extend(nested_paths.values())
        # Preserve unrelated explicit flat catalogs. Official projects catalogs
        # only discover <show>/Ai_Ct_image; old global storage is never scanned.
        flat_candidates = candidates if not nested_paths and root.name.casefold() != "projects" else []
        for candidate in flat_candidates:
            if len(project_paths) >= MAX_PROJECTS:
                break
            try:
                if (not candidate.is_dir() or candidate.name.startswith(".")
                        or _is_reparse_point(candidate)):
                    continue
                resolved = _resolve_image_path(candidate)
                resolved.relative_to(root)
            except (OSError, ValueError):
                continue
            if _project_identity_key(_project_id(resolved)) not in nested_paths:
                project_paths.append(resolved)
        project_paths.sort(key=lambda value: _natural_key(_project_id(value)))

    projects = [
        {
            "project_id": _project_id(path),
            "project_uid": _project_uid(path),
            "name": project_display_name(_project_id(path)),
            "path": str(path).replace("\\", "/"),
        }
        for path in project_paths
    ]
    return {
        "catalog_root": str(root).replace("\\", "/"),
        "projects": projects,
        "warning": (
            f"Project catalog reached the {MAX_PROJECTS}-project safety limit."
            if len(projects) >= MAX_PROJECTS
            else ""
        ),
    }


def _taxonomy_key(value: Any) -> str:
    return re.sub(r"[^0-9a-z]+", "", _clean(value).casefold())


_open_shared_asset_read = _hmb.open_shared_media


def _read_shared_manifest_bytes(path: Path) -> bytes:
    with _open_shared_asset_read(path) as stream:
        data = stream.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise ValueError("Image asset manifest exceeds 2 MiB.")
    return data


def _asset_dimensions(path: Path) -> tuple[int, int]:
    try:
        from PIL import Image

        with _open_shared_asset_read(path) as stream, Image.open(stream) as image:
            width, height = image.size
            return max(0, int(width)), max(0, int(height))
    except Exception:
        return 0, 0


def _exr_header_dimensions(header: bytes) -> tuple[int, int] | None:
    """Read OpenEXR's dataWindow without requiring an optional OpenEXR plugin."""
    if len(header) < 9 or header[:4] != b"\x76\x2f\x31\x01":
        return None
    offset = 8

    def read_c_string(position: int) -> tuple[bytes, int]:
        end = header.find(b"\0", position)
        if end < 0:
            raise ValueError("OpenEXR header contains an unterminated field.")
        return header[position:end], end + 1

    while offset < len(header):
        name, offset = read_c_string(offset)
        if not name:
            break
        attribute_type, offset = read_c_string(offset)
        if offset + 4 > len(header):
            raise ValueError("OpenEXR header is truncated.")
        size = struct.unpack_from("<I", header, offset)[0]
        offset += 4
        if size > 16 * 1024 * 1024 or offset + size > len(header):
            raise ValueError("OpenEXR header attribute is invalid or truncated.")
        value = header[offset : offset + size]
        offset += size
        if name == b"dataWindow" and attribute_type == b"box2i" and size == 16:
            x_min, y_min, x_max, y_max = struct.unpack("<4i", value)
            width = x_max - x_min + 1
            height = y_max - y_min + 1
            if width <= 0 or height <= 0:
                raise ValueError("OpenEXR dataWindow has invalid dimensions.")
            return width, height
    raise ValueError("OpenEXR header has no valid dataWindow attribute.")


def _verified_image_dimensions(source: Any) -> tuple[int, int]:
    """Decode enough of an image to reject corrupt or zero-sized registrations."""
    header = b""
    if isinstance(source, (str, Path)):
        try:
            with _open_shared_asset_read(Path(source)) as stream:
                return _verified_image_dimensions(stream)
        except OSError as exc:
            raise ValueError(f"Image data could not be read safely: {exc}") from exc
    elif hasattr(source, "read"):
        try:
            position = source.tell()
            header = source.read(1024 * 1024)
            source.seek(position)
        except Exception:
            header = b""
    if header[:4] == b"\x76\x2f\x31\x01":
        dimensions = _exr_header_dimensions(header)
        if dimensions is None:
            raise ValueError("OpenEXR image header is invalid.")
        return dimensions
    try:
        from PIL import Image

        with Image.open(source) as image:
            width, height = (int(image.size[0]), int(image.size[1]))
            image.verify()
    except Exception as exc:
        raise ValueError(f"Image data could not be decoded safely: {exc}") from exc
    if width <= 0 or height <= 0:
        raise ValueError("Image width and height must both be greater than zero.")
    return width, height


def _asset_content_probe(path: Path, size: int) -> str:
    """Fingerprint all bytes, preserving existing keys for images up to 64 KiB."""

    digest = hashlib.sha256()
    digest.update(str(max(0, int(size))).encode("ascii"))
    with _open_shared_asset_read(path) as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _asset_file_facts(
    path: Path,
    *,
    project_uid: Any = "",
    relative_path: Any = "",
    inventory_root: Path | None = None,
) -> tuple[Path, int, int, str]:
    """Return the stable path+size+mtime identity used by staged media work."""

    # Catalog-only discovery has already walked each directory without links.
    # Avoid repeatedly resolving every UNC ancestor for every image. Media
    # admission/thumbnail callers omit this and retain exact path resolution.
    if inventory_root is not None:
        if not path.is_absolute() or not path.is_relative_to(inventory_root) or ".." in path.parts:
            raise ValueError("Catalog image is outside the verified inventory.")
        resolved = path
        # A single fresh no-follow stat supplies type, link attributes and
        # metadata together. Avoid three further round trips on UNC paths.
        details = _refresh_manifest_regular_stat(resolved)
        if not stat.S_ISREG(details.st_mode):
            raise ValueError("Image asset is not a regular file.")
    else:
        resolved = _resolve_image_path(path)
        details = resolved.stat()
        if not resolved.is_file() or _is_reparse_point(resolved):
            raise ValueError("Image asset is not a regular file.")
    size = max(0, int(details.st_size))
    mtime_ns = max(
        0,
        int(
            getattr(
                details,
                "st_mtime_ns",
                int(float(details.st_mtime) * 1_000_000_000),
            )
        ),
    )
    portable_uid = _clean(project_uid)
    portable_relative = _clean(relative_path).replace("\\", "/").strip("/")
    if portable_uid and portable_relative:
        identity = f"project|{portable_uid}|{portable_relative.casefold()}"
    else:
        identity = os.path.normcase(str(resolved)).replace("\\", "/")
    content_probe = _asset_content_probe(resolved, size)
    signature_text = "|".join(
        (identity, str(size), str(mtime_ns), content_probe)
    )
    signature = hashlib.sha256(signature_text.encode("utf-8")).hexdigest()
    return resolved, size, mtime_ns, signature


def _thumbnail_cache_paths(
    signature: str,
    extension: str = "webp",
) -> tuple[Path, Path]:
    cache_root = Path(_ASSET_THUMBNAIL_CACHE_ROOT)
    safe_signature = signature if re.fullmatch(r"[0-9a-f]{64}", signature) else ""
    if not safe_signature:
        raise ValueError("Thumbnail cache signature is invalid.")
    safe_extension = extension if extension in {"webp", "png"} else "webp"
    return (
        cache_root / f"{safe_signature}.json",
        cache_root / f"{safe_signature}.{safe_extension}",
    )


def _persistent_thumbnail_entry(
    signature: str,
) -> tuple[Path, str, int, int] | None:
    """Find a bounded local thumbnail without reopening its source image."""

    try:
        metadata_path, _ = _thumbnail_cache_paths(signature)
        metadata_facts = metadata_path.lstat()
        if (
            not stat.S_ISREG(metadata_facts.st_mode)
            or getattr(metadata_facts, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or metadata_facts.st_size > 16 * 1024
        ):
            return None
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict) or metadata.get("signature") != signature:
            return None
        extension = _clean(metadata.get("extension")).casefold()
        if extension not in {"webp", "png"}:
            return None
        _, media_path = _thumbnail_cache_paths(signature, extension)
        media_facts = media_path.lstat()
        media_size = media_facts.st_size
        if (
            not stat.S_ISREG(media_facts.st_mode)
            or getattr(media_facts, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or media_size <= 0
            or media_size > 8 * 1024 * 1024
            or ("bytes" in metadata and metadata["bytes"] != media_size)
        ):
            return None
        width = max(0, int(metadata.get("width") or 0))
        height = max(0, int(metadata.get("height") or 0))
        # Touch metadata only. The local static driver's URL uses the image
        # inode/mtime so browser cache entries must keep a stable URL.
        try:
            os.utime(metadata_path, None)
        except Exception:
            pass
        return media_path, extension, width, height
    except Exception:
        return None


def _read_persistent_thumbnail_cache(
    signature: str,
) -> tuple[bytes, str, int, int] | None:
    entry = _persistent_thumbnail_entry(signature)
    if entry:
        path, extension, width, height = entry
        try:
            with path.open("rb") as stream:
                payload = stream.read(8 * 1024 * 1024 + 1)
            if 0 < len(payload) <= 8 * 1024 * 1024:
                return payload, extension, width, height
        except OSError:
            pass
    return None


def _prune_persistent_thumbnail_cache(cache_root: Path) -> None:
    """Keep only a bounded set of cache entries and remove safe orphan files."""

    try:
        entries: List[tuple[int, int, Path, Path | None]] = []
        referenced_media: set[str] = set()
        for metadata_path in cache_root.glob("*.json"):
            if not re.fullmatch(r"[0-9a-f]{64}\.json", metadata_path.name):
                continue
            try:
                metadata_stat = metadata_path.stat()
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                extension = _clean(
                    metadata.get("extension") if isinstance(metadata, dict) else ""
                ).casefold()
                media_path = (
                    cache_root / f"{metadata_path.stem}.{extension}"
                    if extension in {"webp", "png"}
                    else None
                )
                media_size = (
                    media_path.stat().st_size
                    if media_path is not None and media_path.is_file()
                    else 0
                )
                if media_path is not None:
                    referenced_media.add(media_path.name)
                entries.append(
                    (
                        max(
                            int(metadata_stat.st_mtime_ns),
                            int(media_path.stat().st_mtime_ns)
                            if media_path is not None and media_path.is_file()
                            else 0,
                        ),
                        max(0, int(metadata_stat.st_size)) + max(0, int(media_size)),
                        metadata_path,
                        media_path,
                    )
                )
            except Exception:
                try:
                    metadata_path.unlink(missing_ok=True)
                except Exception:
                    pass
        entries.sort(key=lambda item: item[0])
        total_bytes = sum(item[1] for item in entries)
        while entries and (
            len(entries) > _ASSET_THUMBNAIL_CACHE_MAX_ENTRIES
            or total_bytes > _ASSET_THUMBNAIL_CACHE_MAX_BYTES
        ):
            _mtime, size, metadata_path, media_path = entries.pop(0)
            total_bytes -= size
            try:
                metadata_path.unlink(missing_ok=True)
            except Exception:
                pass
            if media_path is not None:
                try:
                    media_path.unlink(missing_ok=True)
                except Exception:
                    pass
        for media_path in cache_root.iterdir():
            if (
                media_path.suffix.casefold() not in {".webp", ".png"}
                or not re.fullmatch(r"[0-9a-f]{64}\.(?:webp|png)", media_path.name)
                or media_path.name in referenced_media
            ):
                continue
            try:
                media_path.unlink(missing_ok=True)
            except Exception:
                pass
    except Exception:
        return


@contextmanager
def _thumbnail_cache_process_lock(cache_root: Path):
    """Serialize cache commit/prune pairs across local Griptape processes."""

    cache_root.mkdir(parents=True, exist_ok=True)
    lock_path = cache_root / _ASSET_THUMBNAIL_CACHE_PROCESS_LOCK_NAME
    if _is_reparse_point(lock_path):
        raise ValueError("Thumbnail cache lock must not be a reparse point.")
    deadline = time.monotonic() + ASSET_THUMBNAIL_LOCK_TIMEOUT_SECONDS
    descriptor = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    acquired = False
    try:
        if os.fstat(descriptor).st_size < 1:
            os.write(descriptor, b"\0")
            os.fsync(descriptor)
        while not acquired:
            os.lseek(descriptor, 0, os.SEEK_SET)
            try:
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.lockf(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, 0)
                acquired = True
            except (BlockingIOError, OSError):
                if time.monotonic() >= deadline:
                    raise TimeoutError(
                        "Timed out waiting for thumbnail cache maintenance."
                    )
                time.sleep(0.05)
        yield
    finally:
        if acquired:
            try:
                os.lseek(descriptor, 0, os.SEEK_SET)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.lockf(descriptor, fcntl.LOCK_UN, 1, 0)
            except Exception as exc:
                _diagnostic_exception("Thumbnail cache lock release failed", exc)
        try:
            os.close(descriptor)
        except Exception as exc:
            _diagnostic_exception("Thumbnail cache lock cleanup failed", exc)


def _write_persistent_thumbnail_cache(
    signature: str,
    payload: bytes,
    extension: str,
    width: int,
    height: int,
    *,
    prune: bool = True,
) -> None:
    global _ASSET_THUMBNAIL_CACHE_PRUNE_PENDING
    global _ASSET_THUMBNAIL_CACHE_WARNING_EMITTED
    try:
        metadata_path, media_path = _thumbnail_cache_paths(signature, extension)
        cache_root = metadata_path.parent
        cache_root.mkdir(parents=True, exist_ok=True)
        metadata = _json_text(
            {
                "schema": "hmb-image-thumbnail-cache",
                "version": 1,
                "signature": signature,
                "extension": extension,
                "bytes": len(payload),
                "width": max(0, int(width)),
                "height": max(0, int(height)),
            }
        ).encode("utf-8")
        nonce = f"{os.getpid()}.{uuid.uuid4().hex}"
        temporary_media = cache_root / f".{media_path.name}.{nonce}.tmp"
        temporary_metadata = cache_root / f".{metadata_path.name}.{nonce}.tmp"
        with _thumbnail_cache_process_lock(cache_root):
            try:
                temporary_media.write_bytes(payload)
                temporary_metadata.write_bytes(metadata)
                os.replace(temporary_media, media_path)
                os.replace(temporary_metadata, metadata_path)
                other_extension = "png" if extension == "webp" else "webp"
                _, other_path = _thumbnail_cache_paths(signature, other_extension)
                other_path.unlink(missing_ok=True)
            finally:
                temporary_media.unlink(missing_ok=True)
                temporary_metadata.unlink(missing_ok=True)
            if prune:
                _prune_persistent_thumbnail_cache(cache_root)
            else:
                with _ASSET_THUMBNAIL_LOCK:
                    _ASSET_THUMBNAIL_CACHE_PRUNE_PENDING = True
    except Exception as exc:
        with _ASSET_THUMBNAIL_LOCK:
            warn = not _ASSET_THUMBNAIL_CACHE_WARNING_EMITTED
            _ASSET_THUMBNAIL_CACHE_WARNING_EMITTED = True
        if warn:
            _diagnostic_warning("Persistent thumbnail cache write failed", exc)


def _generate_thumbnail_payload(path: Path) -> tuple[bytes, str, int, int]:
    from PIL import Image

    with _open_shared_asset_read(path) as stream, Image.open(stream) as image:
        image.seek(0)
        width, height = max(0, int(image.size[0])), max(0, int(image.size[1]))
        resampling = getattr(
            getattr(Image, "Resampling", Image),
            "LANCZOS",
            1,
        )
        image.thumbnail((360, 360), resampling)
        if image.mode not in {"RGB", "RGBA"}:
            image = image.convert(
                "RGBA" if "transparency" in image.info else "RGB"
            )
        output = BytesIO()
        extension = "webp"
        try:
            image.save(output, format="WEBP", quality=76, method=4)
        except Exception:
            output = BytesIO()
            extension = "png"
            image.save(output, format="PNG", optimize=True)
    return output.getvalue(), extension, width, height


def _publish_thumbnail_payload(
    payload: bytes,
    extension: str,
    asset_library_id: str,
    signature: str,
) -> str:
    from griptape_nodes.retained_mode.griptape_nodes import (  # type: ignore
        GriptapeNodes,
    )

    safe_asset_id = re.sub(r"[^0-9A-Za-z_-]+", "_", asset_library_id)[:32]
    filename = f"hmb_asset_thumb_{safe_asset_id}_{signature[:24]}.{extension}"
    return _clean(
        GriptapeNodes.StaticFilesManager().save_static_file(payload, filename)
    )


def _remember_thumbnail_url(signature: str, url: str) -> str:
    if url:
        with _ASSET_THUMBNAIL_LOCK:
            _ASSET_THUMBNAIL_URLS[signature] = url
            _ASSET_THUMBNAIL_URLS.move_to_end(signature)
            while len(_ASSET_THUMBNAIL_URLS) > _ASSET_THUMBNAIL_CACHE_MAX_ENTRIES:
                _ASSET_THUMBNAIL_URLS.popitem(last=False)
    return url


def _cached_asset_thumbnail_url(signature: str, driver: Any = None) -> str:
    """Serve immutable cache media through the desktop's own local file server."""
    if not re.fullmatch(r"[0-9a-f]{64}", signature):
        return ""
    try:
        if driver is None:
            driver = _local_thumbnail_storage_driver()
        if driver is None:
            return ""
        entry = _persistent_thumbnail_entry(signature)
        if entry is None:
            with _ASSET_THUMBNAIL_LOCK:
                url = _ASSET_THUMBNAIL_URLS.get(signature, "")
                if f"/{signature}." in url:
                    _ASSET_THUMBNAIL_URLS.pop(signature, None)
            return ""
        return _remember_thumbnail_url(
            signature, _clean(driver.create_signed_download_url(entry[0]))
        )
    except Exception:
        return ""


def _local_thumbnail_storage_driver() -> Any:
    try:
        from griptape_nodes.drivers.storage.local_storage_driver import LocalStorageDriver
        from griptape_nodes.retained_mode.engine import has_current_engine
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

        if has_current_engine():
            driver = GriptapeNodes.StaticFilesManager().storage_driver
            if (isinstance(driver, LocalStorageDriver)
                    and urlparse(driver.base_url).hostname in {"localhost", "127.0.0.1", "::1"}):
                return driver
    except Exception:
        pass
    return None


def _restore_cached_catalog_thumbnails(state: Dict[str, Any]) -> None:
    """Attach the first page and selected Shot previews to the catalog payload."""
    driver = _local_thumbnail_storage_driver()
    if driver is None:
        return
    rows = state.get("assets", [])
    selected = [row for row in rows if row.get("selected")]
    folder = _clean(state.get("selected_folder_path"))
    visible = [row for row in rows if row.get("source_kind") == "project" and not row.get("selected")]
    if folder:
        visible.sort(key=lambda row: not _clean(row.get("relative_path")).startswith(folder + "/"))
    for row in selected + visible[:80]:
        if (not row.get("thumbnail_url") and row.get("relative_path")
                and not _non_negative_int(row.get("import_index"))):
            url = _cached_asset_thumbnail_url(_clean(row.get("media_signature")), driver)
            if url:
                row["thumbnail_url"] = url


def _attach_published_catalog_thumbnails(state: Dict[str, Any]) -> None:
    """Reuse photos served by this engine without reopening any cache files."""
    with _ASSET_THUMBNAIL_LOCK:
        for row in state.get("assets", ()):
            if not row.get("thumbnail_url"):
                url = _ASSET_THUMBNAIL_URLS.get(row.get("media_signature"))
                if url:
                    row["thumbnail_url"] = url


def _flush_persistent_thumbnail_cache_prune() -> None:
    """Prune once after a staged hydration batch, not once per new image."""

    global _ASSET_THUMBNAIL_CACHE_PRUNE_PENDING
    with _ASSET_THUMBNAIL_LOCK:
        if not _ASSET_THUMBNAIL_CACHE_PRUNE_PENDING:
            return
        _ASSET_THUMBNAIL_CACHE_PRUNE_PENDING = False
        cache_root = Path(_ASSET_THUMBNAIL_CACHE_ROOT)
    try:
        with _thumbnail_cache_process_lock(cache_root):
            _prune_persistent_thumbnail_cache(cache_root)
    except Exception as exc:
        with _ASSET_THUMBNAIL_LOCK:
            # Cache maintenance is fail-open; the next batch can retry it.
            _ASSET_THUMBNAIL_CACHE_PRUNE_PENDING = True
        _diagnostic_warning("Thumbnail cache prune deferred", exc)


@contextmanager
def _thumbnail_signature_flight(signature: str):
    """Coalesce one media signature without blocking unrelated image decoders."""

    with _ASSET_THUMBNAIL_LOCK:
        lock, users = _ASSET_THUMBNAIL_FLIGHTS.get(signature, (threading.Lock(), 0))
        _ASSET_THUMBNAIL_FLIGHTS[signature] = (lock, users + 1)
    try:
        with lock:
            yield
    finally:
        with _ASSET_THUMBNAIL_LOCK:
            _lock, users = _ASSET_THUMBNAIL_FLIGHTS[signature]
            if users == 1:
                del _ASSET_THUMBNAIL_FLIGHTS[signature]
            else:
                _ASSET_THUMBNAIL_FLIGHTS[signature] = (lock, users - 1)


def _asset_thumbnail_url(
    path: Path,
    asset_library_id: str,
    media_signature: Any = "",
    *,
    verified_file_facts: tuple[Path, int, int, str] | None = None,
) -> str:
    """Hydrate one browser thumbnail through a bounded persistent local cache."""

    try:
        # Only the current hydration request supplies these facts, immediately
        # after exact project/path validation. Its post-decode content check is
        # still required; this does not make cached metadata source authority.
        facts = verified_file_facts
        if not facts or facts[0] != path or facts[3] != _clean(media_signature):
            facts = _asset_file_facts(path)
        resolved, _size, _mtime_ns, path_signature = facts
        signature = _clean(media_signature) or path_signature
    except Exception:
        return ""

    with _ASSET_THUMBNAIL_LOCK:
        cached_url = _ASSET_THUMBNAIL_URLS.get(signature)
        if cached_url:
            _ASSET_THUMBNAIL_URLS.move_to_end(signature)
            return cached_url
    with _thumbnail_signature_flight(signature):
        # Another owner may have completed this signature while we waited.
        with _ASSET_THUMBNAIL_LOCK:
            cached_url = _ASSET_THUMBNAIL_URLS.get(signature)
            if cached_url:
                _ASSET_THUMBNAIL_URLS.move_to_end(signature)
                return cached_url
        url = _cached_asset_thumbnail_url(signature)
        if url:
            return url
        cached = _read_persistent_thumbnail_cache(signature)
        if cached is None:
            try:
                payload, extension, width, height = _generate_thumbnail_payload(
                    resolved
                )
            except Exception:
                return ""
            with _ASSET_THUMBNAIL_LOCK:
                prune = _ASSET_THUMBNAIL_CACHE_DEFER_COUNT <= 0
            _write_persistent_thumbnail_cache(
                signature,
                payload,
                extension,
                width,
                height,
                prune=prune,
            )
            url = _cached_asset_thumbnail_url(signature)
            if url:
                return url
        else:
            payload, extension, _width, _height = cached
        try:
            url = _publish_thumbnail_payload(
                payload,
                extension,
                asset_library_id,
                signature,
            )
        except Exception:
            return ""
        return _remember_thumbnail_url(signature, url)


def _asset_thumbnail_url_for_media(
    path: Path,
    asset_library_id: str,
    media_signature: str,
    *,
    verified_file_facts: tuple[Path, int, int, str] | None = None,
) -> str:
    """Keep legacy two-argument test/host overrides source-compatible."""

    try:
        if verified_file_facts is not None:
            try:
                return _asset_thumbnail_url(path, asset_library_id, media_signature,
                                            verified_file_facts=verified_file_facts)
            except TypeError:
                # Existing host overrides may accept only two/three arguments.
                pass
        return _asset_thumbnail_url(path, asset_library_id, media_signature)
    except TypeError as exc:
        try:
            return _asset_thumbnail_url(path, asset_library_id)
        except TypeError:
            raise exc


def _thumbnail_url_is_live(media_signature: Any, thumbnail_url: Any) -> bool:
    """Return whether this process actually published the serialized URL."""

    signature = _clean(media_signature)
    url = _clean(thumbnail_url)
    if not signature or not url:
        return False
    with _ASSET_THUMBNAIL_LOCK:
        return _clean(_ASSET_THUMBNAIL_URLS.get(signature)) == url


def _flatten_import_values(value: Any) -> List[Any]:
    """Flatten aggregate inputs iteratively while ignoring cyclic containers."""
    flattened: List[Any] = []
    stack: List[tuple[Any, int]] = [(value, 0)]
    visited: set[int] = set()
    examined = 0
    while stack and len(flattened) < MAX_ASSETS and examined < MAX_INPUT_NODES:
        current, depth = stack.pop()
        examined += 1
        if current is None or depth > MAX_INPUT_NESTING:
            continue
        if isinstance(current, str):
            text = current.strip()
            if not text:
                continue
            if text.startswith("[") and depth < MAX_INPUT_NESTING:
                try:
                    stack.append((json.loads(text), depth + 1))
                    continue
                except Exception:
                    pass
            flattened.append(current)
            continue
        if isinstance(current, (list, tuple)):
            identity = id(current)
            if identity in visited:
                continue
            visited.add(identity)
            for item in reversed(current):
                stack.append((item, depth + 1))
            continue
        flattened.append(current)
    return flattened


def _canonical_import_input_identity(value: Any) -> str:
    """Fingerprint one authoritative IMAGE_IMPORT_IN aggregate without I/O.

    Griptape 0.122 reports one graph edit through both the connection hook and
    ``after_value_set``.  The descriptor intentionally hashes immutable input
    material instead of Python object identity, so an equal deep-copied host
    artifact coalesces with the first callback before dimensions/files are read.
    """

    descriptors: List[Dict[str, Any]] = []
    for raw in _flatten_import_values(value):
        artifact_value = _artifact_field(raw, "value")
        artifact_name = _clean(
            _artifact_field(raw, "name")
            or _artifact_field(raw, "filename")
        )
        byte_value: bytes | bytearray | memoryview | None = None
        if isinstance(raw, (bytes, bytearray, memoryview)):
            byte_value = raw
        elif isinstance(artifact_value, (bytes, bytearray, memoryview)):
            byte_value = artifact_value
        if byte_value is not None:
            descriptors.append(
                {
                    "kind": "bytes",
                    "length": len(byte_value),
                    "sha256": hashlib.sha256(byte_value).hexdigest(),
                    "name": artifact_name,
                }
            )
            continue
        reference: str = ""
        if isinstance(raw, Path):
            reference = str(raw)
        elif isinstance(raw, str):
            reference = raw.strip()
        elif isinstance(artifact_value, (str, Path)):
            reference = _clean(artifact_value)
        if reference:
            encoded = reference.encode("utf-8", errors="surrogatepass")
            descriptors.append(
                {
                    "kind": "reference",
                    "length": len(encoded),
                    "sha256": hashlib.sha256(encoded).hexdigest(),
                    "name": artifact_name,
                }
            )
            continue
        embedded = _artifact_field(raw, "base64")
        if isinstance(embedded, str) and embedded.strip():
            encoded = embedded.strip().encode("utf-8", errors="surrogatepass")
            descriptors.append(
                {
                    "kind": "reference",
                    "length": len(encoded),
                    "sha256": hashlib.sha256(encoded).hexdigest(),
                    "name": artifact_name,
                }
            )
            continue
        if callable(embedded):
            function = getattr(embedded, "__func__", embedded)
            descriptors.append(
                {
                    "kind": "callable-embedded",
                    "callable": (
                        f"{getattr(function, '__module__', '')}."
                        f"{getattr(function, '__qualname__', type(function).__qualname__)}"
                    ),
                    # Do not invoke opaque media merely to dedupe a callback.
                    # Same-object Griptape hook pairs coalesce; a new opaque
                    # owner is conservatively treated as a changed event and is
                    # read once by normal validation.
                    "owner_id": id(getattr(embedded, "__self__", raw)),
                    "name": artifact_name,
                }
            )
            continue
        # Unsupported values are rejected/ignored by normal import validation.
        # Keep only a stable type marker; a failed application never commits the
        # resulting identity latch.
        descriptors.append(
            {
                "kind": "unsupported",
                "type": f"{type(raw).__module__}.{type(raw).__qualname__}",
                "name": artifact_name,
            }
        )
    canonical = json.dumps(
        descriptors,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _state_has_live_imports(state: Any) -> bool:
    normalized = _normalize_state(state)
    return any(
        _clean(asset.get("source_kind")) == "user"
        and _non_negative_int(asset.get("import_index")) > 0
        for asset in normalized.get("assets", [])
        if isinstance(asset, dict)
    )


_IMPORT_EMBEDDED_UNSET = object()


def _import_payload_size(
    value: Any,
    resolved_embedded: Any = _IMPORT_EMBEDDED_UNSET,
) -> int:
    """Return a conservative byte estimate without decoding embedded media."""
    artifact_value = _artifact_field(value, "value")
    if isinstance(value, (bytes, bytearray)):
        return len(value)
    if isinstance(artifact_value, (bytes, bytearray)):
        return len(artifact_value)
    embedded = (
        _artifact_field(value, "base64")
        if resolved_embedded is _IMPORT_EMBEDDED_UNSET
        else resolved_embedded
    )
    if callable(embedded):
        try:
            embedded = embedded()
        except Exception:
            embedded = None
    if not isinstance(embedded, str) and isinstance(value, str):
        embedded = value if value.startswith("data:image/") else None
    if isinstance(embedded, str) and embedded:
        encoded = embedded.split(",", 1)[1] if embedded.startswith("data:") and "," in embedded else embedded
        return min(MAX_IMPORT_BYTES + 1, (len(encoded) * 3) // 4 + 3)
    reference = value if isinstance(value, (str, Path)) else artifact_value
    if isinstance(reference, (str, Path)):
        text = _clean(reference)
        if text and not text.startswith(("http://", "https://", "blob:", "data:", "asset://")):
            try:
                candidate = _resolve_image_path(Path(_decode_file_uri(text)).expanduser())
                if candidate.is_file():
                    return max(0, int(candidate.stat().st_size))
            except Exception:
                pass
    return 0


def _artifact_field(value: Any, field: str) -> Any:
    if isinstance(value, dict):
        return value.get(field)
    try:
        return getattr(value, field, None)
    except Exception:
        return None


# A literal braced folder such as {batch-042} or a Windows GUID is not a
# Griptape macro. Use the same token syntax for identity and file resolution.
_IMPORT_FILE_MACRO = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")


def _decode_file_uri(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme.casefold() != "file":
        return value
    path = unquote(parsed.path or "")
    if parsed.netloc:
        path = f"//{parsed.netloc}{path}"
    if re.match(r"^/[A-Za-z]:/", path):
        path = path[1:]
    return path


def _base64_dimensions(value: str) -> tuple[int, int]:
    payload = value.split(",", 1)[1] if value.startswith("data:") and "," in value else value
    if not payload or len(payload) > MAX_IMPORT_BASE64_CHARS:
        return 0, 0
    try:
        encoded = re.sub(r"\s+", "", payload)
        decoded = base64.b64decode(encoded, validate=True)
        if len(decoded) > MAX_IMPORT_BYTES:
            return 0, 0
        return _verified_image_dimensions(BytesIO(decoded))
    except Exception:
        return 0, 0


def _bytes_dimensions(value: bytes) -> tuple[int, int]:
    if not value or len(value) > MAX_IMPORT_BYTES:
        return 0, 0
    try:
        return _verified_image_dimensions(BytesIO(value))
    except Exception:
        return 0, 0


def _import_record(
    value: Any,
    index: int,
    resolved_embedded: Any = _IMPORT_EMBEDDED_UNSET,
    *,
    defer_thumbnail: bool = False,
) -> tuple[Dict[str, Any], Any] | None:
    media_value = value
    reference = ""
    media_ref_kind = "artifact"
    artifact_value = _artifact_field(value, "value")
    artifact_name = _clean(
        _artifact_field(value, "name")
        or _artifact_field(value, "filename")
    )
    artifact_bytes = (
        bytes(artifact_value)
        if isinstance(artifact_value, (bytes, bytearray))
        else bytes(value)
        if isinstance(value, (bytes, bytearray))
        else None
    )
    if isinstance(value, Path):
        reference = str(value)
    elif isinstance(value, str):
        reference = value.strip()
    elif isinstance(artifact_value, str):
        reference = artifact_value.strip()
    elif artifact_bytes:
        reference = "bytes:" + hashlib.sha256(artifact_bytes).hexdigest()
        media_ref_kind = "bytes"
    else:
        embedded = (
            _artifact_field(value, "base64")
            if resolved_embedded is _IMPORT_EMBEDDED_UNSET
            else resolved_embedded
        )
        if isinstance(embedded, str) and embedded.strip():
            reference = embedded.strip()
            media_ref_kind = "embedded"
            if (
                resolved_embedded is not _IMPORT_EMBEDDED_UNSET
                and callable(_artifact_field(value, "base64"))
            ):
                # Preserve the once-resolved payload so output synchronization
                # does not invoke the opaque provider a second time.
                media_value = reference
        elif callable(embedded):
            try:
                embedded = embedded()
            except Exception:
                embedded = None
            if isinstance(embedded, str) and embedded.strip():
                reference = embedded.strip()
                media_ref_kind = "embedded"
                media_value = reference
    if not reference:
        return None

    width = 0
    height = 0
    display_reference = ""
    thumbnail_path: Path | None = None
    identity_material = reference
    image_name = ""
    extension = ""
    if media_ref_kind == "bytes" and artifact_bytes is not None:
        identity_material = hashlib.sha256(artifact_bytes).hexdigest()
        width, height = _bytes_dimensions(artifact_bytes)
        name_path = Path(artifact_name) if artifact_name else None
        image_name = (
            name_path.stem
            if name_path is not None and name_path.stem
            else f"Imported Image {index:02d}"
        )
        extension = (
            name_path.suffix.casefold()
            if name_path is not None
            and name_path.suffix.casefold() in IMAGE_EXTENSIONS
            else ""
        )
    elif media_ref_kind == "embedded" or reference.startswith("data:image/"):
        media_ref_kind = "embedded"
        identity_material = hashlib.sha256(reference.encode("utf-8")).hexdigest()
        width, height = _base64_dimensions(reference)
        image_name = (
            Path(artifact_name).stem
            if artifact_name and Path(artifact_name).stem
            else f"Imported Image {index:02d}"
        )
        extension = (
            Path(artifact_name).suffix.casefold()
            if artifact_name
            and Path(artifact_name).suffix.casefold() in IMAGE_EXTENSIONS
            else _embedded_extension(reference)
        )
    elif reference.lower().startswith(("http://", "https://", "blob:", "asset://")):
        media_ref_kind = "url"
        display_reference = reference
        parsed = urlparse(reference)
        parsed_path = unquote(parsed.netloc if parsed.scheme == "asset" else parsed.path)
        image_name = Path(parsed_path).stem or f"Imported Image {index:02d}"
        extension = Path(parsed_path).suffix.casefold()
    else:
        path_text = _decode_file_uri(reference)
        path = Path(path_text).expanduser()
        try:
            resolved = _resolve_image_path(path)
        except Exception:
            resolved = path
        # File identity must not depend on a transient SMB/mapped-drive outage.
        # Keep the same canonical path/UID even while thumbnail I/O is unavailable.
        if (not reference.startswith("{") and resolved.suffix.casefold() in IMAGE_EXTENSIONS
                and _canonical_import_path(reference)):
            media_ref_kind = "path"
            display_reference = str(resolved).replace("\\", "/")
            identity_material = display_reference.casefold()
            image_name = resolved.stem
            extension = resolved.suffix.casefold()
            media_value = display_reference
            try:
                if resolved.is_file():
                    width, height = _asset_dimensions(resolved)
                    thumbnail_path = resolved
            except OSError:
                pass
        else:
            media_ref_kind = "url" if ":" in reference else "artifact"
            display_reference = reference
            image_name = Path(reference).stem or f"Imported Image {index:02d}"
            extension = Path(reference).suffix.casefold()

    source_uid = _import_identity_uid(media_ref_kind, identity_material)
    thumbnail_url = (
        _asset_thumbnail_url(thumbnail_path, source_uid)
        if thumbnail_path is not None and not defer_thumbnail
        else ""
    )
    asset_id_base = re.sub(r"\s+", "_", image_name).strip("_") or f"Import_{index:02d}"
    record = {
        "asset_library_id": source_uid,
        "source_uid": source_uid,
        "source_kind": "user",
        "asset_project_uid": "",
        "asset_id": asset_id_base,
        "image_name": image_name,
        "path": display_reference,
        "thumbnail_url": thumbnail_url,
        "relative_path": "",
        "extension": extension,
        "width": width,
        "height": height,
        # New imports are intentionally unclassified.  Legacy taxonomy values
        # are never inferred from their folder or copied from a previous schema.
        "image_main_type": IMAGE_MAIN_TYPE_UNCLASSIFIED,
        "image_sub_type": "",
        "source_type": IMAGE_SOURCE_TYPE_LEGACY_UNCLASSIFIED,
        "custom_source_type": "",
        "scope_candidate": "",
        "color_pick_candidates": [],
        "selected": True,
        "selection_order": 0,
        "import_index": index,
        "media_ref_kind": media_ref_kind,
        "connected": True,
    }
    return record, media_value


def _import_identity_uid(kind: str, identity: str) -> str:
    return "import:" + hashlib.sha256(f"{kind}\n{identity}".encode("utf-8")).hexdigest()[:24]


def _canonical_import_path(value: Any) -> str:
    text = _clean(value)
    if not text:
        return ""
    if "{" in text and (not os.path.isabs(_decode_file_uri(text)) or _IMPORT_FILE_MACRO.search(text)):
        if not re.match(r"^\{[A-Za-z_][A-Za-z0-9_]*\}[/\\]", text):
            return ""
        try:
            from griptape_nodes.files.file import File
            resolved = File(text).resolve()
            if not resolved or _IMPORT_FILE_MACRO.search(str(resolved)) or not os.path.isabs(resolved):
                return ""
            text = str(resolved)
        except (ImportError, ValueError, RuntimeError, OSError, KeyError):
            return ""
    if (re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", text)
        and not re.match(r"^[a-zA-Z]:[\\/]", text)
        and not text.lower().startswith("file:")):
        return ""
    try:
        return os.path.normpath(os.path.abspath(os.path.expanduser(
            _decode_file_uri(text)
        ))).replace("\\", "/").casefold()
    except (OSError, ValueError):
        return ""


def _normalize_import_input(
    value: Any,
    previous_assets: Sequence[Dict[str, Any]],
    *,
    defer_thumbnail: bool = False,
) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
    previous = {
        _clean(asset.get("source_uid") or asset.get("asset_library_id")): asset
        for asset in previous_assets
        if isinstance(asset, dict)
        and _clean(asset.get("source_kind")) == "user"
    }
    previous_paths = {path: asset for asset in previous.values()
                      if (path := _canonical_import_path(asset.get("path")))}
    # A legacy LoadImage may already have switched its path from an absolute
    # filename to a project macro while retaining the original import UID.
    # Keep that exact wire during host hydration, even before File.resolve()
    # has a bound workflow. Never match by filename or by slot position.
    saved_macros: Dict[str, Dict[str, Any] | None] = {}
    for asset in previous.values():
        if _is_macro_image_import(asset) and asset.get("import_index"):
            key = _clean(asset.get("path"))
            saved_macros[key] = asset if key not in saved_macros else None
    imports: List[Dict[str, Any]] = []
    media_by_uid: Dict[str, Any] = {}
    seen: set[str] = set()
    flattened = _flatten_import_values(value)
    total_bytes = 0
    for index, raw in enumerate(flattened, start=1):
        artifact_value = _artifact_field(raw, "value")
        has_direct_value = bool(
            isinstance(raw, (str, Path, bytes, bytearray, memoryview))
            or isinstance(
                artifact_value,
                (str, Path, bytes, bytearray, memoryview),
            )
        )
        resolved_embedded: Any = _IMPORT_EMBEDDED_UNSET
        if not has_direct_value:
            resolved_embedded = _artifact_field(raw, "base64")
            if callable(resolved_embedded):
                try:
                    resolved_embedded = resolved_embedded()
                except Exception:
                    resolved_embedded = None
        item_bytes = _import_payload_size(raw, resolved_embedded)
        if item_bytes > MAX_IMPORT_BYTES:
            raise ValueError(
                f"Imported image {index} exceeds the "
                f"{MAX_IMPORT_BYTES // (1024 * 1024)} MiB per-image safety budget."
            )
        total_bytes += item_bytes
        if total_bytes > MAX_IMPORT_TOTAL_BYTES:
            raise ValueError(
                "Combined IMAGE_IMPORT_IN media exceeds the configured "
                f"{MAX_IMPORT_TOTAL_BYTES // (1024 * 1024)} MiB safety budget. "
                "Raise HMB_IMAGE_IMPORT_TOTAL_BYTES for an approved larger batch."
            )
        imported = _import_record(
            raw,
            index,
            resolved_embedded,
            defer_thumbnail=defer_thumbnail,
        )
        if imported is None:
            continue
        record, media_value = imported
        # Griptape can reserialize the same saved File with a different macro
        # (such as {inputs} becoming {project_dir}/inputs) or an absolute path.
        # Retain the saved wire UID when the host resolves both to the same file.
        prior_path = saved_macros.get(record["path"]) if _is_macro_image_import(record) else None
        if prior_path is None:
            prior_path = previous_paths.get(_canonical_import_path(record.get("path")))
        if prior_path is not None and (
            record.get("media_ref_kind") == "path" or _is_macro_image_import(record)
        ):
            record["source_uid"] = _clean(prior_path.get("source_uid")) or record["source_uid"]
            record["asset_library_id"] = record["source_uid"]
            if defer_thumbnail and _thumbnail_url_is_live(
                prior_path.get("media_signature"),
                prior_path.get("thumbnail_url"),
            ):
                # Keep a loaded card painted while the new input snapshot is
                # validated in the background. A failed recheck clears it.
                record["media_signature"] = _clean(prior_path.get("media_signature"))
                record["thumbnail_url"] = _clean(prior_path.get("thumbnail_url"))
        uid = record["source_uid"]
        if uid in seen:
            continue
        seen.add(uid)
        prior = previous.get(uid)
        if prior is not None:
            for field in (
                "asset_id",
                "image_name",
                "selected",
                "selection_order",
                "import_shot_initialized",
            ):
                if field in prior:
                    record[field] = prior[field]
        imports.append(record)
        media_by_uid[uid] = media_value
    return imports, media_by_uid


def _embedded_extension(value: str) -> str:
    if value.startswith("data:image/"):
        mime = value[11:].split(";", 1)[0].split(",", 1)[0].casefold()
        if mime == "jpeg":
            return ".jpg"
        if re.fullmatch(r"[a-z0-9.+-]+", mime or ""):
            candidate = f".{mime}"
            if candidate in IMAGE_EXTENSIONS:
                return candidate
    return ".png"


def _project_id(root: Path) -> str:
    return root.parent.name if _is_image_project_root(root) else root.name


def _project_identity_key(value: Any) -> str:
    """Return the mount-independent logical identity used by shared projects."""
    return unicodedata.normalize("NFC", _clean(value)).casefold()


def _project_uid_from_id(project_id: Any) -> str:
    identity = _project_identity_key(project_id)
    digest = hashlib.sha256(
        f"hmb-image-project-v2\n{identity}".encode("utf-8")
    ).hexdigest()[:24]
    return f"hmbp2:{digest}"


def _project_uid(root: Path) -> str:
    # A drive letter, mapped drive, and UNC alias can all name the same shared
    # project.  The project folder name is already the identity component used
    # by asset_library_id, so use the same logical identity here instead of an
    # absolute-path hash.
    return _project_uid_from_id(_project_id(root))


def _valid_project_cache_uid(value: Any) -> str:
    candidate = _clean(value).casefold()
    if re.fullmatch(r"hmbpc1:[0-9a-f]{32,64}", candidate):
        return candidate
    return ""


def _invalidate_project_cache_uid(root: Path) -> None:
    try:
        root_key = _asset_manifest_cache_root_key(root)
    except Exception:
        return
    with _ASSET_PROJECT_CACHE_UID_LOCK:
        stale = [key for key in _ASSET_PROJECT_CACHE_UIDS if key[0] == root_key]
        for key in stale:
            _ASSET_PROJECT_CACHE_UIDS.pop(key, None)


def _project_cache_uid(root: Path) -> str:
    """Return a cache identity that is portable yet separates same-name shows.

    A manifest-backed UUID survives mapped-drive/UNC aliases and project copies.
    Projects that have never written managed metadata fall back to the directory
    file identity, which is still safe for independent same-named projects.
    """

    resolved = _resolve_image_path(root)
    root_key = _asset_manifest_cache_root_key(root)
    try:
        manifest_signature = _asset_manifest_signature(resolved)
    except Exception:
        manifest_signature = ""
    cache_key = (root_key, manifest_signature)
    with _ASSET_PROJECT_CACHE_UID_LOCK:
        cached = _ASSET_PROJECT_CACHE_UIDS.get(cache_key)
        if cached:
            _ASSET_PROJECT_CACHE_UIDS.move_to_end(cache_key)
            return cached

    persisted = ""
    try:
        manifest_path = _existing_asset_manifest_path(resolved)
        if (
            manifest_path is not None
            and manifest_path.is_file()
            and not _is_reparse_point(manifest_path)
            and manifest_path.stat().st_size <= 2 * 1024 * 1024
        ):
            payload = json.loads(_read_shared_manifest_bytes(manifest_path).decode("utf-8"))
            if isinstance(payload, dict):
                persisted = _valid_project_cache_uid(
                    payload.get(_ASSET_PROJECT_CACHE_UID_FIELD)
                )
    except Exception:
        persisted = ""

    if persisted:
        identity = persisted
    else:
        details = resolved.stat()
        device = max(0, int(getattr(details, "st_dev", 0) or 0))
        inode = max(0, int(getattr(details, "st_ino", 0) or 0))
        stable_location = (
            f"file-id|{device}|{inode}"
            if device or inode
            else f"path|{root_key}"
        )
        digest = hashlib.sha256(
            (
                f"hmb-image-project-cache-v1\n"
                f"{_project_identity_key(_project_id(resolved))}\n{stable_location}"
            ).encode("utf-8")
        ).hexdigest()[:32]
        identity = f"{_ASSET_PROJECT_CACHE_UID_PREFIX}{digest}"

    with _ASSET_PROJECT_CACHE_UID_LOCK:
        _ASSET_PROJECT_CACHE_UIDS[cache_key] = identity
        _ASSET_PROJECT_CACHE_UIDS.move_to_end(cache_key)
        while len(_ASSET_PROJECT_CACHE_UIDS) > _ASSET_PROJECT_CACHE_UID_LIMIT:
            _ASSET_PROJECT_CACHE_UIDS.popitem(last=False)
    return identity


def _match_catalog_project(
    projects: Sequence[Dict[str, Any]],
    *,
    previous_path: Any = "",
    previous_uid: Any = "",
    previous_project_id: Any = "",
    require_path_match: bool = False,
) -> Dict[str, Any] | None:
    """Restore one selection across drive-letter/UNC aliases and v1 UIDs."""
    path_key = _project_root_text(previous_path).replace("\\", "/").rstrip("/").casefold()
    if path_key:
        exact = [
            item
            for item in projects
            if _project_root_text(item.get("path")).replace("\\", "/").rstrip("/").casefold()
            == path_key
        ]
        if len(exact) == 1:
            return exact[0]
        if require_path_match:
            return None

    uid = _clean(previous_uid)
    if uid:
        uid_matches = [
            item
            for item in projects
            if _clean(item.get("project_uid")) == uid
        ]
        if len(uid_matches) == 1:
            return uid_matches[0]

    project_key = _project_identity_key(previous_project_id)
    if project_key:
        legacy_matches = [
            item
            for item in projects
            if _project_identity_key(item.get("project_id")) == project_key
        ]
        if len(legacy_matches) == 1:
            return legacy_matches[0]
    return None


def _asset_library_id(project_id: str, relative_path: str) -> str:
    payload = f"{project_id}\n{relative_path.casefold()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


# The colon cannot occur in a real Windows directory, including legacy HQ paths.
def _site_location(value: Any) -> tuple[str, str]:
    text = _clean(value).replace("\\", "/")
    if text.startswith("site:"):
        prefix, _, relative = text.partition("/")
        return prefix[5:], relative
    return "hq", text


def _site_mutation_lock(root: Any):
    return _catalog_session_lock(("site-write", _project_root_text(root).casefold()))


def _site_link(settings: dict, site: str) -> dict:
    for link in settings["links"]:
        if link["id"] == site:
            return link
    raise ValueError("연결이 해제된 등록 폴더입니다. 등록 폴더 설정을 확인하세요.")


def _site_root(root: Path, settings: dict, site: str) -> Path:
    if site == "hq":
        return root
    configured = Path(_site_link(settings, site)["root"])
    # Repeat the saved-folder boundary check when using it; a share could have
    # been remapped or replaced since setup. Never acquire a lock in HQ by mistake.
    if not configured.is_absolute() or _is_reparse_point(configured):
        raise ValueError("외주 등록 폴더의 연결을 확인하세요.")
    return verify_folder_identity(configured, root, site)


def _site_project_key(project_id: str, site: str) -> str:
    return project_id if site == "hq" else f"{project_id}\nsite:{site}"


def _site_digest(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:24]


def _site_view_row(row: dict, project_id: str, project_uid: str, site: str) -> dict:
    relative = row["relative_path"]
    library_id = _asset_library_id(_site_project_key(project_id, site), relative)
    registration_path = row.get("registration_relative_path")
    return {**row, "asset_library_id": library_id, "source_uid": f"project:{library_id}",
            "asset_project_uid": project_uid, "relative_path": f"site:{site}/{relative}",
            "registration_relative_path": f"site:{site}/{registration_path}" if registration_path else ""}


def _is_user_import_relative_path(value: Any) -> bool:
    relative = Path(_clean(value).replace("\\", "/"))
    directory_keys = [_taxonomy_key(part) for part in relative.parts[:-1]]
    return bool(
        directory_keys
        and (
            directory_keys[0] in {"user", "userimports"}
            or (
                directory_keys[0] == "custom"
                and len(directory_keys) > 1
                and directory_keys[1] in {"user", "userimports"}
            )
        )
    )


def _verified_project_relative_path(
    asset: Dict[str, Any],
    state: Dict[str, Any],
    manifest_records: Dict[str, Dict[str, Any]] | None = None,
) -> str:
    """Return the trusted project-relative path, or blank for non-assets.

    Frontend state is not sufficient to grant verified-asset authority. The
    selected file must still resolve inside the active project, match the
    server-derived library identity, and not be an IMAGE_IMPORT_IN cache.
    """
    if (
        _clean(asset.get("source_kind")).casefold() != "project"
        or not bool(asset.get("registered"))
        or asset.get("connected") is False
    ):
        return ""
    project_root = _clean(state.get("project_root"))
    project_id = _clean(state.get("project_id"))
    project_uid = _clean(state.get("project_uid"))
    asset_project_uid = _clean(asset.get("asset_project_uid"))
    if (
        not project_root
        or not project_id
        or not project_uid
        or asset_project_uid != project_uid
    ):
        return ""
    root = Path(project_root)
    path = Path(_clean(asset.get("path")))
    try:
        site, site_rel = _site_location(asset.get("relative_path"))
        resolved_root = (_site_root(root, get_site_settings(root), site) if site != "hq"
                         else _resolve_image_path(root))
        # A linked root is verified as a physical UNC by _site_root. The
        # browse cache deliberately restores the user's mapped-drive path.
        resolved_path = path.resolve(strict=True) if site != "hq" else _resolve_image_path(path)
        relative = resolved_path.relative_to(resolved_root)
        identity = _site_project_key(project_id, site)
        facts = resolved_path.lstat()
    except (OSError, ValueError) as exc:
        failure = exc.__cause__ if isinstance(exc.__cause__, OSError) else exc
        if (isinstance(failure, (TimeoutError, ConnectionError))
                or getattr(failure, "winerror", None) in {32, 33, 53, 59, 64, 121, 1231, 1232}
                or getattr(failure, "errno", None) in {errno.ENETDOWN, errno.ENETUNREACH, errno.EHOSTUNREACH}):
            raise _ImageAssetSelectionPreparing("등록 이미지의 공유 폴더 응답을 기다리고 있습니다.") from exc
        return ""
    except RuntimeError:
        # pathlib reports a symlink loop as RuntimeError on older Pythons.
        return ""
    if (
        not stat.S_ISREG(facts.st_mode)
        or resolved_path.suffix.casefold() not in IMAGE_EXTENSIONS
        or getattr(facts, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        return ""
    relative_text = relative.as_posix()
    if (
        _is_user_import_relative_path(relative_text)
        or _clean(asset.get("asset_library_id"))
        != _asset_library_id(identity, relative_text)
    ):
        return ""
    if site != "hq":
        if relative_text.casefold() != site_rel.casefold():
            return ""
        relative_text = f"site:{site}/{relative_text}"
    try:
        records = (
            manifest_records
            if isinstance(manifest_records, dict)
            else _manifest_for_selection(root, [asset], catalog_root=state.get("catalog_root"))
        )
        manifest_record = records.get(relative_text.casefold())
    except Exception:
        return ""
    if not isinstance(manifest_record, dict):
        return ""
    manifest_taxonomy = _normalize_image_taxonomy_fields(manifest_record)
    authoritative_fields = (
        ("asset_id", _clean(manifest_record.get("asset_id"))),
        (
            "image_name",
            _clean(manifest_record.get("image_name") or manifest_record.get("name")),
        ),
        ("image_main_type", manifest_taxonomy["image_main_type"]),
        ("image_sub_type", manifest_taxonomy["image_sub_type"]),
        ("source_type", manifest_taxonomy["source_type"]),
        ("custom_source_type", manifest_taxonomy["custom_source_type"]),
        (
            "scope_candidate",
            manifest_taxonomy["scope_candidate"],
        ),
    )
    if any(
        expected and _clean(asset.get(field)) != expected
        for field, expected in authoritative_fields
    ):
        return ""
    return relative_text


def _asset_metadata_directory(root: Path, *, create: bool = False) -> Path:
    """Return the hidden project-management directory without following redirects."""
    resolved_root = _resolve_image_path(root)
    metadata_root = resolved_root / ASSET_METADATA_DIRECTORY_NAME
    if create:
        metadata_root.mkdir(exist_ok=True)
    try:
        facts = metadata_root.lstat()
    except FileNotFoundError:
        return metadata_root
    if not stat.S_ISDIR(facts.st_mode) or getattr(facts, "st_file_attributes", 0) & 0x400:
        raise ValueError(f"{ASSET_METADATA_DIRECTORY_NAME} must be a regular project directory.")
    try:
        _resolve_image_path(metadata_root).relative_to(resolved_root)
    except Exception as exc:
        raise ValueError(f"{ASSET_METADATA_DIRECTORY_NAME} resolves outside the project.") from exc
    return metadata_root


def _existing_asset_manifest_path(root: Path) -> Path | None:
    """Prefer the managed layout while retaining read compatibility with root files."""
    metadata_root = _asset_metadata_directory(root)
    candidates = [
        *(metadata_root / name for name in MANIFEST_NAMES),
        *(_resolve_image_path(root) / name for name in MANIFEST_NAMES),
    ]
    for candidate in candidates:
        try:
            facts = candidate.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(facts.st_mode) or getattr(facts, "st_file_attributes", 0) & 0x400:
            raise ValueError("Image asset manifest must be a regular file.")
        return candidate
    return None


def _manifest_asset_relative_path(root: Path, record: Dict[str, Any]) -> str:
    """Read moved registrations against the new media root without rewriting JSON."""
    prefix = _relocate_image_project_path(root).replace("\\", "/").rstrip("/") + "/"
    for field in ("path", "relative_path"):
        text = _relocate_image_project_path(record.get(field)).replace("\\", "/")
        if not text:
            continue
        if text.startswith("/") or re.match(r"^[A-Za-z]:", text):
            if not text.casefold().startswith(prefix.casefold()):
                continue
            text = text[len(prefix):]
        parts = text.split("/")
        if (not text or any(not part or part in (".", "..") for part in parts)
                or ":" in text or text.startswith("/")):
            continue
        return text
    return ""


def _asset_manifest_path(root: Path) -> Path:
    """Return the canonical writable manifest path inside the .json directory."""
    return _asset_metadata_directory(root, create=True) / MANIFEST_NAMES[0]


def _cleanup_legacy_asset_metadata(root: Path) -> None:
    """Best-effort cleanup after the canonical .json manifest is durable."""
    resolved_root = _resolve_image_path(root)
    metadata_root = _asset_metadata_directory(resolved_root)
    obsolete_paths = [
        *(resolved_root / name for name in MANIFEST_NAMES),
        resolved_root / ASSET_MANIFEST_LOCK_NAME,
        *(metadata_root / name for name in MANIFEST_NAMES[1:]),
    ]
    for path in obsolete_paths:
        if not path.exists():
            continue
        if _is_reparse_point(path):
            _diagnostic_warning("Legacy asset metadata cleanup skipped", path)
            continue
        try:
            path.unlink()
        except OSError as exc:
            # A mixed-version client may still hold the former root lock. The
            # canonical write remains valid and the next writer retries cleanup.
            _diagnostic_warning("Legacy asset metadata cleanup deferred", exc)


def _asset_manifest_lock(root: Path) -> threading.Lock:
    try:
        key = _asset_manifest_cache_root_key(root)
    except Exception:
        key = str(root).casefold()
    with _ASSET_MANIFEST_LOCK_GUARD:
        return _ASSET_MANIFEST_LOCKS.setdefault(key, threading.Lock())


@contextmanager
def _manifest_ticket_gate(path: Path):
    """Keep sequence assignment and removal short; no media or JSON IO here."""
    descriptor = _open_manifest_ticket(path, os.O_CREAT | os.O_RDWR)
    try:
        deadline = time.monotonic() + ASSET_MANIFEST_LOCK_TIMEOUT_SECONDS
        while not _try_claim_manifest_ticket(descriptor):
            if time.monotonic() >= deadline:
                raise TimeoutError("Timed out waiting for the shared image registration queue.")
            time.sleep(0.05)
        yield
    finally:
        # Closing the handle releases the OS lease, including on process exit.
        os.close(descriptor)


def _open_manifest_ticket(path: Path, flags: int) -> int:
    if _is_reparse_point(path):
        raise ValueError("Image registration queue entries must be regular files.")
    descriptor = os.open(path, flags | getattr(os, "O_NOFOLLOW", 0), 0o666)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("Image registration queue entries must be regular files.")
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _try_claim_manifest_ticket(descriptor: int) -> bool:
    try:
        if os.name == "nt":
            import msvcrt
            os.lseek(descriptor, 0, os.SEEK_SET)
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            # An open-file-description lease also distinguishes independent
            # callers sharing one interpreter. The legacy commit byte stays
            # a POSIX record lock for compatibility with previous releases.
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError as exc:
        if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
            return False
        raise


@contextmanager
def _manifest_write_turn(root: Path):
    """Enter commits in server admission order, independent of client clocks."""
    directory = _asset_metadata_directory(root, create=True) / ".hmb_image_assets.queue"
    directory.mkdir(exist_ok=True)
    if _is_reparse_point(directory) or not stat.S_ISDIR(directory.lstat().st_mode):
        raise ValueError("Image registration queue must be a regular project directory.")
    gate = directory / ".admission"
    lease = None
    ticket = None
    try:
        with _manifest_ticket_gate(gate):
            names = [name for name in os.listdir(directory) if re.fullmatch(r"[0-9]{16}\.wait", name)]
            sequence = int(max(names)[:16]) + 1 if names else 1
            if sequence >= 10**16:
                raise ValueError("Image registration queue sequence is exhausted.")
            ticket = directory / f"{sequence:016d}.wait"
            lease = _open_manifest_ticket(ticket, os.O_CREAT | os.O_EXCL | os.O_RDWR)
            if not _try_claim_manifest_ticket(lease):
                raise OSError("Could not reserve the new image registration ticket.")

        previous_head = None
        while True:
            with _manifest_ticket_gate(gate):
                names = sorted(name for name in os.listdir(directory)
                               if name < ticket.name and re.fullmatch(r"[0-9]{16}\.wait", name))
                for name in names:
                    predecessor = directory / name
                    descriptor = _open_manifest_ticket(predecessor, os.O_RDWR)
                    try:
                        abandoned = _try_claim_manifest_ticket(descriptor)
                    finally:
                        os.close(descriptor)
                    if not abandoned:
                        break
                    # The shared filesystem granted its lease: the previous
                    # owner exited, including a crash during ticket creation.
                    predecessor.unlink()
                else:
                    break
            if name != previous_head:
                previous_head = name
                deadline = time.monotonic() + ASSET_MANIFEST_LOCK_TIMEOUT_SECONDS
            if time.monotonic() >= deadline:
                raise TimeoutError("The preceding shared image registration did not finish.")
            time.sleep(0.1)
        def verify_ticket() -> None:
            # Do not mistake a replaced queue entry for this lease after a
            # reconnect. The legacy lock still serializes the manifest commit.
            if not os.path.samestat(os.fstat(lease), ticket.lstat()):
                raise OSError("The shared image registration ticket changed.")

        yield verify_ticket
    finally:
        if lease is not None:
            try:
                with _manifest_ticket_gate(gate):
                    same_ticket = os.path.samestat(os.fstat(lease), ticket.lstat())
                    os.close(lease)
                    lease = None
                    if same_ticket:
                        ticket.unlink()
            except (OSError, ValueError) as exc:
                # A manifest may already be committed. Never report it as
                # failed solely because temporary ticket cleanup failed.
                _diagnostic_warning("Image registration ticket cleanup", exc)
            finally:
                if lease is not None:
                    os.close(lease)


@contextmanager
def _asset_manifest_process_lock(root: Path):
    with _manifest_write_turn(root) as verify_ticket, _legacy_asset_manifest_lock(root):
        verify_ticket()
        yield


@contextmanager
def _legacy_asset_manifest_lock(root: Path):
    """Serialize manifest writers with a persistent OS/SMB byte-range lock."""
    lock_path = (
        _asset_metadata_directory(root, create=True) / ASSET_MANIFEST_LOCK_NAME
    )
    if _is_reparse_point(lock_path):
        raise ValueError(
            "Image asset manifest lock must not be a symlink or reparse point."
        )
    deadline = time.monotonic() + ASSET_MANIFEST_LOCK_TIMEOUT_SECONDS
    descriptor = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o666)
    acquired = False
    try:
        if os.fstat(descriptor).st_size < 1:
            os.write(descriptor, b"\0")
            os.fsync(descriptor)
        while not acquired:
            os.lseek(descriptor, 0, os.SEEK_SET)
            try:
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.lockf(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, 0)
                acquired = True
            except (BlockingIOError, OSError):
                if time.monotonic() >= deadline:
                    raise TimeoutError(
                        "Timed out waiting for another user to finish updating "
                        "the shared image asset manifest."
                    )
                time.sleep(0.05)
        yield
    finally:
        if acquired:
            try:
                os.lseek(descriptor, 0, os.SEEK_SET)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.lockf(descriptor, fcntl.LOCK_UN, 1, 0)
            except Exception as exc:
                _diagnostic_exception("Manifest lock release failed", exc)
        try:
            os.close(descriptor)
        except Exception as exc:
            _diagnostic_exception("Manifest lock descriptor cleanup failed", exc)


def _asset_manifest_signature(root: Path, *, expected_manifest=None) -> str:
    """Return a low-cost signature that changes after an atomic manifest edit."""
    root = _resolve_image_path(root)
    root_stat = root.stat()
    if not root.is_dir():
        raise ValueError(f"Project root is not a directory: {root}")
    manifest_path = _existing_asset_manifest_path(root)
    if expected_manifest is not None and manifest_path != expected_manifest[0]:
        raise ValueError("Registration JSON changed during Refresh; please refresh again.")
    if manifest_path is None:
        payload = f"missing|{root_stat.st_dev}|{root_stat.st_ino}"
    else:
        if _is_reparse_point(manifest_path):
            raise ValueError(
                "Image asset manifest must not be a symlink or reparse point."
            )
        manifest_stat = manifest_path.stat()
        if manifest_stat.st_size > 2 * 1024 * 1024:
            raise ValueError("Image asset manifest exceeds 2 MiB.")
        # Fast atomic replacement (and some SMB clients) can preserve every
        # stat field. Registration/project identity must still change then.
        # Only this bounded JSON is read; image contents are not polled.
        manifest_bytes = _read_shared_manifest_bytes(manifest_path)
        digest = hashlib.sha256(manifest_bytes).hexdigest()
        if expected_manifest is not None and digest != expected_manifest[1]:
            raise ValueError("Registration JSON changed during Refresh; please refresh again.")
        payload = "|".join(
            (
                # An old registration file is a read-only source during a
                # move; include its actual location in cache invalidation.
                (manifest_path.relative_to(root).as_posix()
                 if manifest_path.is_relative_to(root)
                 else "legacy:" + manifest_path.as_posix()).casefold(),
                str(manifest_stat.st_size),
                str(manifest_stat.st_mtime_ns),
                str(manifest_stat.st_ctime_ns),
                str(manifest_stat.st_dev),
                str(manifest_stat.st_ino),
                digest,
            )
        )
    # Revalidate pre-folder-move caches and saved views once after upgrade.
    return hashlib.sha256(("folder-registration-v2|" + payload).encode("utf-8")).hexdigest()[:24]


def _folder_metadata_signature_from_inventory(
    root: Path,
    folder_paths: Sequence[str],
    image_paths: Sequence[Path],
    *,
    metadata: Dict[Path, os.stat_result] | None = None,
) -> str:
    digest = hashlib.sha256()
    directory_count = 0
    image_count = 0
    for relative in sorted(set(folder_paths), key=_natural_key)[:MAX_FOLDERS]:
        try:
            path = root / Path(relative)
            stat_result = metadata[path] if metadata is not None else path.stat()
        except Exception:
            continue
        directory_count += 1
        digest.update(
            (
                f"d|{relative}|{stat_result.st_mtime_ns}|"
                f"{getattr(stat_result, 'st_ctime_ns', 0)}\n"
            ).encode("utf-8")
        )
    for candidate in sorted(
        image_paths,
        key=lambda path: str(path).casefold(),
    )[:MAX_ASSETS]:
        try:
            relative = candidate.relative_to(root).as_posix()
            stat_result = metadata[candidate] if metadata is not None else candidate.stat()
        except Exception:
            continue
        image_count += 1
        digest.update(
            (
                f"f|{relative}|{stat_result.st_size}|"
                f"{stat_result.st_mtime_ns}|"
                f"{getattr(stat_result, 'st_ctime_ns', 0)}\n"
            ).encode("utf-8")
        )
    digest.update(f"counts|{directory_count}|{image_count}".encode("utf-8"))
    return digest.hexdigest()[:24]


def _catalog_directory_stamp(facts):
    return facts.st_dev, facts.st_ino, facts.st_mtime_ns, facts.st_ctime_ns


def _catalog_directory_entries(root, current):
    rows = []
    directory_count = image_count = 0
    with os.scandir(current) as entries:
        for entry in sorted(entries, key=lambda item: _natural_key(item.name)):
            if entry.name.startswith("."):
                continue
            if (current == root and root.name.casefold() == "ai_ct_image"
                    and entry.name.casefold() == root.parent.name.casefold()):
                continue
            facts = entry.stat(follow_symlinks=False)
            if stat.S_ISLNK(facts.st_mode) or getattr(facts, "st_file_attributes", 0) & 0x400:
                continue
            path = Path(entry.path)
            if stat.S_ISDIR(facts.st_mode) and directory_count < MAX_FOLDERS:
                directory_count += 1
                rows.append((path, facts))
            elif (image_count < MAX_ASSETS and stat.S_ISREG(facts.st_mode)
                  and path.suffix.casefold() in IMAGE_EXTENSIONS):
                image_count += 1
                rows.append((path, facts))
    return rows


def _retryable_inventory_error(exc: OSError) -> bool:
    return isinstance(exc, (FileNotFoundError, NotADirectoryError)) or getattr(exc, "winerror", None) in {32, 33, 59}


def _asset_refresh_error(exc: Exception) -> str:
    if getattr(exc, "winerror", None) in {32, 33}:
        return f"다른 프로그램이 경로를 사용 중입니다. 해당 작업이 끝나면 새로고침하세요. {exc}"
    return str(exc) or type(exc).__name__


def _read_catalog_inventory(root, previous, dirty, *, full):
    try:
        return _collect_catalog_inventory(root, previous, dirty, full=full)
    except OSError as exc:
        if not _retryable_inventory_error(exc):
            raise
    # SMB may still list a child removed during reorganization. Re-enumerate
    # from the root once without reusing any entries from the failed walk.
    return _collect_catalog_inventory(root, {}, set(), full=True)


def _catalog_file_inventory(root: Path, *, incremental=False, reconcile=False, confirm=False,
                            manifest_signature="", records=None, full=False, audited_entries=None):
    """Default full verification is kept for registration and cleanup authority.

    Display scans only reuse directory entries read by this process from this
    physical root. Check each directory's own stamp (not its parent's cached
    entry); an in-place edit need not touch that stamp, so the background raw
    file probe also revisits a rotating window. Explicit Refresh visits all.
    """
    if not incremental:
        return _read_catalog_inventory(root, {}, set(), full=True)[:3]
    root_facts = root.lstat()
    identity = (root, _asset_manifest_cache_root_key(root), root_facts.st_dev, root_facts.st_ino)
    with _CATALOG_INVENTORIES_LOCK:
        memo = _CATALOG_INVENTORIES.get(identity)
        if memo is None:
            memo = {"lock": threading.Lock(), "entries": {}, "records": {}, "manifest": "", "cursor": 0}
            _CATALOG_INVENTORIES[identity] = memo
        _CATALOG_INVENTORIES.move_to_end(identity)
        while len(_CATALOG_INVENTORIES) > _SHARED_CATALOG_CACHE_LIMIT:
            _CATALOG_INVENTORIES.popitem(last=False)
    with memo["lock"]:
        dirty = set()
        old = memo["entries"]
        if audited_entries is None and records is not None and manifest_signature != memo["manifest"]:
            # Include the nearest known parent for a registration in a new
            # directory, even on a share coalescing directory timestamps.
            directories = {p.relative_to(root).as_posix().casefold(): p for p in old}
            for key in records.keys() | memo["records"].keys():
                if records.get(key) == memo["records"].get(key):
                    continue
                parent = Path(key).parent
                while parent != parent.parent and parent.as_posix() not in directories:
                    parent = parent.parent
                dirty.add(directories.get(parent.as_posix(), root))
        cursor = memo["cursor"]
        if confirm:
            # Nodes with different saved baselines may share this root. A
            # later node's probe must not change which folders we confirm.
            witnesses = memo.get("probes", {}).get(confirm)
            if witnesses is None:
                full = True
            else:
                dirty.update(witnesses)
        elif reconcile and old:
            ordered = sorted(old, key=lambda path: path.as_posix().casefold())
            count = min(len(ordered), _RAW_FOLDER_PROBE_BATCH)
            dirty.update(ordered[(cursor + offset) % len(ordered)] for offset in range(count))
            cursor = (cursor + count) % len(ordered)
        if audited_entries is None:
            folders, images, metadata, updated, visited = _read_catalog_inventory(root, old, dirty, full=full)
        else:
            # This worker has just inspected every file, including edits that
            # did not change a directory stamp. Recheck every directory before
            # publishing, without mixing in a prior scan or a second listing.
            folders, images, metadata, updated, visited = _collect_catalog_inventory(
                root, audited_entries, set(), full=False, require_match=True)
        # Publish atomically after the complete read. A blocked or disconnected
        # share cannot replace the last verified snapshot with a partial list.
        memo["entries"] = updated if len(folders) < MAX_FOLDERS and len(images) < MAX_ASSETS else {}
        if records is not None:
            memo["records"] = records
            memo["manifest"] = manifest_signature
        if reconcile:
            memo["cursor"] = cursor
            signature = _folder_metadata_signature_from_inventory(root, folders, images, metadata=metadata)
            probes = memo.setdefault("probes", OrderedDict())
            probes.setdefault(signature, set()).update(visited)
            probes.move_to_end(signature)
            while len(probes) > 4:
                probes.popitem(last=False)
        return folders, images, metadata


def _collect_catalog_inventory(root, previous, dirty, *, full, require_match=False):
    folders: List[str] = []
    images: List[Path] = []
    metadata: Dict[Path, os.stat_result] = {}
    updated = {}
    visited = set()
    pending = [root]
    while pending:
        current = pending.pop()
        cached = previous.get(current)
        for attempt in range(2):
            if attempt:
                # SMB can publish the directory stamp just after its entries.
                # Retry only this directory, before admitting any of its rows.
                time.sleep(0.08)
            directory = current.lstat()
            if (not stat.S_ISDIR(directory.st_mode) or stat.S_ISLNK(directory.st_mode)
                    or getattr(directory, "st_file_attributes", 0) & 0x400):
                raise NotADirectoryError(f"Catalog path is no longer a regular directory: {current}")
            stamp = (current.as_posix(), _catalog_directory_stamp(directory))
            if not attempt and not full and cached is not None and cached[0] == stamp and current not in dirty:
                rows = cached[1]
                break
            if require_match:
                raise ValueError("Project folders changed during Refresh; please refresh again.")
            rows = _catalog_directory_entries(root, current)
            if _catalog_directory_stamp(current.lstat()) == stamp[1]:
                visited.add(current)
                break
        else:
            raise OSError(f"Project directory changed during catalog verification: {current}")
        if current != root:
            metadata[current] = directory
        for path, facts in rows:
            if stat.S_ISDIR(facts.st_mode) and len(folders) < MAX_FOLDERS:
                folders.append(path.relative_to(root).as_posix())
                pending.append(path)
            elif stat.S_ISREG(facts.st_mode) and len(images) < MAX_ASSETS:
                images.append(path)
                metadata[path] = facts
        if len(folders) < MAX_FOLDERS and len(images) < MAX_ASSETS:
            # Keep the directory's own stat. A parent listing may still hold
            # older timestamps after a file is added in a nested directory.
            updated[current] = (stamp, rows, directory)
    return sorted(folders, key=_natural_key), sorted(images, key=lambda path: str(path).casefold()), metadata, updated, visited


def _project_folder_metadata_signature(project_root: Any, *, reconcile=False, confirm=False) -> str:
    """Hash bounded image/directory metadata without opening image content.

    Network file notification delivery is not reliable enough to be the sole
    authority.  This intentionally cheap fallback sees raw files copied by a
    teammate while leaving dimensions/thumbnail decoding to the eventual
    changed-catalog scan.
    """

    root_text = _project_root_text(project_root)
    if not root_text:
        return ""
    root = _resolve_image_path(Path(root_text).expanduser())
    if not root.is_dir() or _is_reparse_point(root):
        raise ValueError(f"Project root is unavailable: {root}")
    folders, images, metadata = _catalog_file_inventory(
        root, incremental=reconcile or confirm, reconcile=reconcile, confirm=confirm)
    return _folder_metadata_signature_from_inventory(root, folders, images, metadata=metadata)


def _asset_manifest_cache_root_key(root: Path) -> str:
    # Keep memoization and invalidation tied to physical storage if P: is remapped.
    # This key is never used to open a file.
    return os.path.normcase(str(root.resolve()))


def _invalidate_asset_manifest_cache(root: Path) -> None:
    """Drop cached parses for one project after a local manifest write."""
    try:
        root_key = _asset_manifest_cache_root_key(root)
    except Exception:
        return
    with _ASSET_MANIFEST_CACHE_LOCK:
        stale_keys = [
            key for key in _ASSET_MANIFEST_CACHE if key[0] == root_key
        ]
        for key in stale_keys:
            _ASSET_MANIFEST_CACHE.pop(key, None)


def _load_asset_manifest_document(
    root: Path,
) -> tuple[Path, Any, List[Any]]:
    """Load the editable manifest without discarding legacy container metadata."""
    manifest_path = _asset_manifest_path(root)
    source_path = _existing_asset_manifest_path(root)
    if source_path is None:
        payload: Any = {
            "schema": ASSET_MANIFEST_SCHEMA,
            "version": ASSET_MANIFEST_VERSION,
            "assets": [],
        }
        return manifest_path, payload, payload["assets"]
    if _is_reparse_point(source_path):
        raise ValueError("Image asset manifest must not be a symlink or reparse point.")
    try:
        if source_path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError("Image asset manifest exceeds 2 MiB.")
        payload = json.loads(_read_shared_manifest_bytes(source_path).decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Unable to read {source_path.name}: {exc}") from exc
    records = payload.get("assets") if isinstance(payload, dict) else payload
    if not isinstance(records, list):
        raise ValueError(f"{manifest_path.name} must contain an assets list.")
    if len(records) > MAX_ASSETS:
        raise ValueError(
            f"{manifest_path.name} exceeds the {MAX_ASSETS}-asset safety limit."
        )
    # A subsequent explicit Add writes only the new project's canonical JSON.
    # Carry old absolute-path registrations as project-relative copies so the
    # old read-only file is neither changed nor duplicated as unregistered media.
    resolved_root = _resolve_image_path(root)
    records = [
        {**record, "path": relative}
        if isinstance(record, dict)
        and (relative := _manifest_asset_relative_path(resolved_root, record))
        else record
        for record in records
    ]
    return manifest_path, payload, records


@lru_cache(maxsize=1)
def _asset_registration_owner() -> str:
    """Fingerprint the Windows account running the engine, independent of UI input."""
    if os.name != "nt":
        return ""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    token_api = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    token_api.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    token_api.GetTokenInformation.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
    ]
    token_api.GetLengthSid.argtypes = [ctypes.c_void_p]
    token_api.GetLengthSid.restype = wintypes.DWORD
    token = wintypes.HANDLE()
    if not token_api.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
        return ""
    try:
        size = wintypes.DWORD()
        token_user = 1
        token_api.GetTokenInformation(token, token_user, None, 0, ctypes.byref(size))
        if not 0 < size.value <= 4096:
            return ""
        buffer = ctypes.create_string_buffer(size.value)
        if not token_api.GetTokenInformation(token, token_user, buffer, size.value, ctypes.byref(size)):
            return ""
        # TOKEN_USER starts with its PSID. Hash the binary SID locally without
        # resolving account names, contacting a domain controller or touching a share.
        sid = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p))[0]
        if not sid:
            return ""
        return hashlib.sha256(b"hmb-image-registration:" + ctypes.string_at(sid, token_api.GetLengthSid(sid))).hexdigest()
    finally:
        kernel.CloseHandle(token)


def _editable_registration_revision(record: Dict[str, Any]) -> str:
    revision = _clean(record.get("registration_revision"))
    if not revision:
        return ""
    owner = _asset_registration_owner()
    return revision if owner and owner == record.get("registration_owner") else ""


def _write_asset_manifest_record(root: Path, record: Dict[str, Any], *, action="add", revision="") -> Path:
    """Atomically mutate one registration using the shared manifest lock."""
    lock = _asset_manifest_lock(root)
    with lock:
        with _asset_manifest_process_lock(root):
            return _write_asset_manifest_record_locked(root, record, action=action, revision=revision)


def _replace_registration_manifest(temporary: Path, manifest: Path, *, before_retry=None) -> None:
    """A short-lived SMB reader can deny replacement even with the writer lock."""
    for delay in (0.04, 0.08, 0.16, 0.32, 0.64, 1.0):
        try:
            os.replace(temporary, manifest)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in {5, 32, 33}:
                raise
            # Keep our existing FIFO turn, prepared bytes and legacy commit
            # lock. Never remove the previous registry or repeat the Add.
            time.sleep(delay)
            if before_retry is not None:
                before_retry()
    os.replace(temporary, manifest)


class _RegistrationFieldConflict(ValueError):
    def __init__(self, field: str, value: str, existing_path: str):
        self.field = field
        self.value = value
        self.existing_path = existing_path
        super().__init__(
            f"{field} {value!r} is already registered for {existing_path or 'another image'}. "
            "If you moved the file, refresh the library and look for the old path in the missing list. "
            "Review all missing entries before choosing Confirm cleanup. Then Add the file at its new path using its original name and ID. "
            "If you copied the file, give the copy a unique image name and asset ID. Its filename can stay the same."
        )

    def korean_message(self) -> str:
        label = "에셋 ID" if self.field == "Asset ID" else "이미지 이름"
        return (
            f"‘{self.existing_path or '다른 이미지'}’에 이미 등록된 {label} ‘{self.value}’입니다. "
            "파일을 이동했다면 새로고침하세요. 보고서의 누락 목록에서 이전 경로를 찾고, 정리할 전체 목록을 검토한 뒤 ‘확인’을 누르세요. "
            "새 경로에서 기존 이름과 ID로 다시 Add하세요. "
            "파일을 복사했다면 복사본의 이미지 이름과 에셋 ID를 각각 고유한 값으로 등록하세요. 파일명은 그대로 써도 됩니다."
        )


def _write_asset_manifest_record_locked(
    root: Path,
    record: Dict[str, Any],
    *, action="add", revision="",
) -> Path:
    """Write one record while both in-process and shared-file locks are held."""
    relative_text = _clean(record.get("path")).replace("\\", "/")
    relative_key = relative_text.casefold()
    manifest_path, payload, records = _load_asset_manifest_document(root)
    matching_indices = [
        index
        for index, raw in enumerate(records)
        if isinstance(raw, dict)
        and _clean(raw.get("path") or raw.get("relative_path"))
        .replace("\\", "/")
        .casefold()
        == relative_key
    ]
    if len(matching_indices) > 1:
        raise ValueError(
            f"{manifest_path.name} contains duplicate records for {relative_text}."
        )
    if action != "add":
        if len(matching_indices) != 1 or not revision or _editable_registration_revision(records[matching_indices[0]]) != revision:
            raise ValueError("등록한 계정만 수정하거나 삭제할 수 있습니다. 등록 정보가 바뀌었다면 새로고침하세요.")
    elif matching_indices:
        raise ValueError("This image asset is already registered and cannot be edited. Only unregistered assets can be added.")
    if not matching_indices and len(records) >= MAX_ASSETS:
        raise ValueError(
            f"{manifest_path.name} reached the {MAX_ASSETS}-asset safety limit."
        )

    asset_id_key = _clean(record.get("asset_id")).casefold()
    image_name_key = _clean(record.get("image_name")).casefold()
    for index, raw in enumerate(records if action != "delete" else ()):
        if not isinstance(raw, dict) or index in matching_indices:
            continue
        other_path = _clean(raw.get("path") or raw.get("relative_path"))
        if (
            asset_id_key
            and _clean(raw.get("asset_id")).casefold() == asset_id_key
        ):
            raise _RegistrationFieldConflict("Asset ID", _clean(record.get("asset_id")), other_path)
        if (
            image_name_key
            and _clean(raw.get("image_name") or raw.get("name")).casefold()
            == image_name_key
        ):
            raise _RegistrationFieldConflict("Image Name", _clean(record.get("image_name")), other_path)

    updated_records = list(records)
    saved_record = {}
    if action == "delete":
        del updated_records[matching_indices[0]]
    elif action == "edit":
        index = matching_indices[0]
        saved_record = {**records[index], **record, "registration_revision": uuid.uuid4().hex}
        updated_records[index] = saved_record
    else:
        owner = _asset_registration_owner()
        saved_record = ({**record, "registration_owner": owner, "registration_revision": uuid.uuid4().hex}
                        if owner else dict(record))
        updated_records.append(saved_record)

    persisted_cache_uid = (
        _valid_project_cache_uid(payload.get(_ASSET_PROJECT_CACHE_UID_FIELD))
        if isinstance(payload, dict)
        else ""
    )
    if not persisted_cache_uid:
        # Freeze the already-active directory identity into managed metadata.
        # Generating a different UUID here would invalidate every media
        # signature during the first Add and make the just-hydrated cards go
        # blank until a later full catalog refresh.
        persisted_cache_uid = _valid_project_cache_uid(
            _project_cache_uid(root)
        ) or f"{_ASSET_PROJECT_CACHE_UID_PREFIX}{uuid.uuid4().hex}"
    if isinstance(payload, dict):
        output_payload: Any = dict(payload)
    else:
        output_payload = {
            "schema": ASSET_MANIFEST_SCHEMA,
            "version": ASSET_MANIFEST_VERSION,
        }
    output_payload[_ASSET_PROJECT_CACHE_UID_FIELD] = persisted_cache_uid
    output_payload["assets"] = updated_records
    encoded = json.dumps(
        output_payload,
        ensure_ascii=False,
        indent=2,
    ) + "\n"
    if len(encoded.encode("utf-8")) > 2 * 1024 * 1024:
        raise ValueError("Image asset manifest would exceed 2 MiB.")

    temporary = manifest_path.with_name(
        f".{manifest_path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    )
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        _replace_registration_manifest(temporary, manifest_path)
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except Exception:
            pass
        raise
    _invalidate_asset_manifest_cache(root)
    _invalidate_project_cache_uid(root)
    _cleanup_legacy_asset_metadata(root)
    record.update(saved_record)
    return manifest_path


def _read_asset_manifest(root: Path, *, signature: str = "") -> Dict[str, Dict[str, Any]]:
    resolved_root = _resolve_image_path(root)
    signature = signature or _asset_manifest_signature(resolved_root)
    root_key = _asset_manifest_cache_root_key(resolved_root)
    cache_key = (root_key, signature)
    with _ASSET_MANIFEST_CACHE_LOCK:
        cached = _ASSET_MANIFEST_CACHE.get(cache_key)
    if cached is not None:
        return dict(cached)

    manifest_path = _existing_asset_manifest_path(resolved_root)
    if manifest_path is None:
        overrides: Dict[str, Dict[str, Any]] = {}
    else:
        try:
            if manifest_path.stat().st_size > 2 * 1024 * 1024:
                raise ValueError("Image asset manifest exceeds 2 MiB.")
            payload = json.loads(_read_shared_manifest_bytes(manifest_path).decode("utf-8"))
        except OSError:
            raise
        except Exception as exc:
            raise ValueError(f"Unable to read {manifest_path.name}: {exc}") from exc
        records = payload.get("assets") if isinstance(payload, dict) else payload
        if not isinstance(records, list):
            raise ValueError(f"{manifest_path.name} must contain an assets list.")
        overrides = {}
        for raw in records[:MAX_ASSETS]:
            if not isinstance(raw, dict):
                continue
            relative_text = _manifest_asset_relative_path(resolved_root, raw)
            if relative_text:
                overrides[relative_text.casefold()] = raw

    # Do not cache a parse under an obsolete signature if another workstation
    # atomically replaces the shared manifest while this process is reading it.
    if _asset_manifest_signature(resolved_root) != signature:
        raise OSError("ImageAsset registration changed during catalog verification; retry the read.")
    with _ASSET_MANIFEST_CACHE_LOCK:
        stale_keys = [
            key for key in _ASSET_MANIFEST_CACHE if key[0] == root_key
        ]
        for key in stale_keys:
            _ASSET_MANIFEST_CACHE.pop(key, None)
        while len(_ASSET_MANIFEST_CACHE) >= _ASSET_MANIFEST_CACHE_LIMIT:
            _ASSET_MANIFEST_CACHE.pop(next(iter(_ASSET_MANIFEST_CACHE)))
        _ASSET_MANIFEST_CACHE[cache_key] = dict(overrides)
    return overrides


def _refresh_manifest_regular_stat(path: Path) -> os.stat_result:
    """Unlike a best-effort catalog probe, never hide inaccessible/reparse paths."""
    facts = path.lstat()
    if stat.S_ISLNK(facts.st_mode) or int(
        getattr(facts, "st_file_attributes", 0)
    ) & int(getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise ValueError(f"Refresh cannot verify a symlink or reparse point: {path}")
    return facts


def _refresh_manifest_document(
    root: Path,
) -> tuple[Path | None, bytes, Any, List[Any]]:
    """Read without creating metadata or silently ignoring a permissions error."""
    metadata = root / ASSET_METADATA_DIRECTORY_NAME
    try:
        metadata_facts = _refresh_manifest_regular_stat(metadata)
    except FileNotFoundError:
        metadata_exists = False
    else:
        metadata_exists = True
        if not stat.S_ISDIR(metadata_facts.st_mode):
            raise ValueError("Refresh requires .json to be a regular directory.")
    candidates = (
        [metadata / name for name in MANIFEST_NAMES] if metadata_exists else []
    ) + [root / name for name in MANIFEST_NAMES]
    inherited = _existing_asset_manifest_path(root)
    if inherited is not None and inherited not in candidates:
        candidates.append(inherited)
    for candidate in candidates:
        try:
            facts = _refresh_manifest_regular_stat(candidate)
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(facts.st_mode):
            raise ValueError(f"Refresh manifest is not a regular file: {candidate}")
        if facts.st_size > 2 * 1024 * 1024:
            raise ValueError("Refresh manifest exceeds 2 MiB.")
        original = _read_shared_manifest_bytes(candidate)
        if len(original) > 2 * 1024 * 1024:
            raise ValueError("Refresh manifest exceeds 2 MiB.")
        payload = json.loads(original.decode("utf-8-sig"))
        records = payload.get("assets") if isinstance(payload, dict) else payload
        if not isinstance(records, list) or len(records) > MAX_ASSETS:
            raise ValueError("Refresh requires a complete, bounded assets list.")
        records = [
            {**record, "path": relative}
            if isinstance(record, dict)
            and (relative := _manifest_asset_relative_path(root, record))
            else record
            for record in records
        ]
        return candidate, original, payload, records
    return None, b"", None, []


def _refresh_manifest_relative_path(record: Any) -> str:
    if not isinstance(record, dict):
        raise ValueError("Refresh cannot clean a malformed manifest record.")
    raw = record.get("path") or record.get("relative_path")
    if not isinstance(raw, str):
        raise ValueError("Refresh manifest record has no relative image path.")
    relative = raw.replace("\\", "/")
    parts = relative.split("/")
    if (
        not relative
        or relative.startswith("/")
        or ":" in relative
        or any(
            not part or part.startswith(".") or part.endswith((".", " "))
            for part in parts
        )
        or Path(relative).suffix.casefold() not in IMAGE_EXTENSIONS
    ):
        raise ValueError(f"Refresh cannot verify this manifest image path: {relative}")
    return relative


def _refresh_registered_paths(records: List[Any]) -> Dict[str, tuple[str, Dict[str, Any]]]:
    registered = {}
    for record in records:
        relative = _refresh_manifest_relative_path(record)
        key = relative.casefold()
        if key in registered:
            raise ValueError(f"Refresh found duplicate registration paths: {relative}")
        registered[key] = (relative, record)
    return registered


def _refresh_registration_is_missing(root: Path, relative: str) -> bool:
    parts = relative.split("/")
    try:
        _refresh_manifest_regular_stat(root.joinpath(*parts))
    except FileNotFoundError:
        return True
    except OSError as exc:
        if getattr(exc, "winerror", None) != 59:
            raise
        # Some SMB servers return ERROR_UNEXP_NET_ERR for lookups under a
        # deleted directory. Only a complete listing of a stable, accessible
        # parent can distinguish that case from loss of the share.
        directory = root
        for part in parts:
            before = _refresh_manifest_regular_stat(directory)
            if not stat.S_ISDIR(before.st_mode):
                raise
            with os.scandir(directory) as entries:
                names = {entry.name.casefold() for entry in entries}
            if _catalog_directory_stamp(before) != _catalog_directory_stamp(_refresh_manifest_regular_stat(directory)):
                raise
            if part.casefold() not in names:
                return True
            directory /= part
        raise
    return False


def _audit_project_manifest_refresh(root: Path, *, _retry: bool = True, inventories=None) -> Dict[str, Any]:
    """Explicit Refresh only: compare a stable, fully accessible image inventory.

    Ordinary polling deliberately remains best effort. This separate audit is
    fail-closed because a missing inventory row alone never authorizes deletion.
    It does not create folders, rewrite JSON, or read image pixels.
    """
    review: Dict[str, Any] = {
        "project_root": str(root).replace("\\", "/"),
        "manifest_path": "",
        "manifest_digest": "",
        "inventory_digest": "",
        "missing_records": [],
        "missing_paths": [],
        "unregistered_paths": [],
        "registered_count": 0,
        "file_count": 0,
        "missing_count": 0,
        "unregistered_count": 0,
        "safe_to_clean": False,
        "error": "",
    }
    try:
        root = Path(_project_root_text(root)).expanduser()
        root_facts = _refresh_manifest_regular_stat(root)
        if not stat.S_ISDIR(root_facts.st_mode):
            raise ValueError("Refresh project root is not a regular directory.")
        root = _resolve_image_path(root, strict=True)
        review["project_root"] = root.as_posix()
        source_path, original, _payload, records = _refresh_manifest_document(root)
        review["manifest_path"] = source_path.as_posix() if source_path else ""
        review["manifest_digest"] = hashlib.sha256(original).hexdigest()
        review["registered_count"] = len(records)
        registered = _refresh_registered_paths(records)

        directories: Dict[Path, tuple[int, int, int, int]] = {}
        inventory: Dict[str, tuple[str, int, int, int, int]] = {}
        catalog_entries = {}
        pending = [root]
        while pending:
            directory = pending.pop()
            facts = _refresh_manifest_regular_stat(directory)
            if not stat.S_ISDIR(facts.st_mode):
                raise ValueError(f"Refresh folder changed during inspection: {directory}")
            directories[directory] = _catalog_directory_stamp(facts)
            if len(directories) - 1 > MAX_FOLDERS:
                raise ValueError("Refresh exceeded the complete-folder inspection limit.")
            rows = []
            with os.scandir(directory) as entries:
                for entry in entries:
                    if directory == root and root.name.casefold() == "ai_ct_image" and entry.name.casefold() == root.parent.name.casefold():
                        continue
                    path = Path(entry.path)
                    entry_facts = _refresh_manifest_regular_stat(path)
                    # Match the normal catalog's intentional hidden-file scope.
                    # Registered hidden paths were rejected above, not deleted.
                    if entry.name.startswith("."):
                        continue
                    if stat.S_ISDIR(entry_facts.st_mode):
                        rows.append((path, entry_facts))
                        pending.append(path)
                        if len(directories) + len(pending) - 1 > MAX_FOLDERS:
                            raise ValueError("Refresh exceeded the complete-folder inspection limit.")
                    elif path.suffix.casefold() in IMAGE_EXTENSIONS:
                        if not stat.S_ISREG(entry_facts.st_mode):
                            raise ValueError(f"Refresh image is not a regular file: {path}")
                        relative = path.relative_to(root).as_posix()
                        key = relative.casefold()
                        if key in inventory:
                            raise ValueError(f"Refresh found case-colliding image paths: {relative}")
                        inventory[key] = (
                            relative,
                            entry_facts.st_size,
                            entry_facts.st_mtime_ns,
                            entry_facts.st_dev,
                            entry_facts.st_ino,
                        )
                        if len(inventory) > MAX_ASSETS:
                            raise ValueError("Refresh exceeded the complete-image inspection limit.")
                        rows.append((path, entry_facts))
            if inventories is not None:
                stamp = (directory.as_posix(), directories[directory])
                catalog_entries[directory] = (stamp, rows, facts)
        review["file_count"] = len(inventory)
        missing_records: List[Dict[str, Any]] = []
        missing_paths: List[str] = []
        for key, (relative, record) in registered.items():
            if key in inventory:
                continue
            # A full successful walk must agree with a direct lookup. A
            # permission/network error, changed folder, or restored file aborts.
            if _refresh_registration_is_missing(root, relative):
                missing_records.append(copy.deepcopy(record))
                missing_paths.append(relative)
            else:
                raise ValueError(f"Refresh image changed during inspection: {relative}")
        for directory, before in directories.items():
            after = _refresh_manifest_regular_stat(directory)
            if not stat.S_ISDIR(after.st_mode) or _catalog_directory_stamp(after) != before:
                raise ValueError("Project folders changed during Refresh; please refresh again.")
        after_path, after_bytes, _after_payload, _after_records = _refresh_manifest_document(root)
        if after_path != source_path or after_bytes != original:
            raise ValueError("Registration JSON changed during Refresh; please refresh again.")
        # Final enumeration confirms that the share/root did not disappear
        # while ENOENT candidates were being checked.
        with os.scandir(root) as entries:
            for _entry in entries:
                pass
        unregistered = sorted(
            (row[0] for key, row in inventory.items() if key not in registered),
            key=str.casefold,
        )
        inventory_payload = {
            "files": [inventory[key] for key in sorted(inventory)],
            "folders": sorted(
                directory.relative_to(root).as_posix() for directory in directories
            ),
        }
        review.update({
            "inventory_digest": hashlib.sha256(
                json.dumps(inventory_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest(),
            "missing_records": missing_records,
            "missing_paths": missing_paths,
            "unregistered_paths": unregistered,
            "missing_count": len(missing_paths),
            "unregistered_count": len(unregistered),
            "safe_to_clean": source_path is None or source_path.is_relative_to(root),
        })
        if inventories is not None and review["safe_to_clean"]:
            # Worker-local only. Neither the widget nor cleanup authority
            # receives file stats, and confirmation always does a new audit.
            inventories[root] = ((source_path, review["manifest_digest"]), catalog_entries)
    except Exception as exc:
        if _retry and isinstance(exc, OSError) and _retryable_inventory_error(exc):
            return _audit_project_manifest_refresh(root, _retry=False, inventories=inventories)
        review["safe_to_clean"] = False
        review["error"] = _asset_refresh_error(exc)
    return review


def _clean_project_manifest_refresh(
    review: Dict[str, Any],
    is_current: Callable[[], bool],
) -> Dict[str, Any]:
    """Remove only confirmed missing registrations; never delete media files."""
    if not isinstance(review, dict) or review.get("safe_to_clean") is not True:
        raise ValueError("Refresh inspection is incomplete; no registrations were removed.")
    root = Path(_clean(review.get("project_root")))
    if not root.is_absolute() or not _clean(review.get("manifest_path")):
        raise ValueError("No verified registration JSON is available for cleanup.")
    if not is_current():
        raise ValueError("Refresh confirmation expired; please refresh again.")
    with _asset_manifest_lock(root):
        with _asset_manifest_process_lock(root):
            if not is_current():
                raise ValueError("Refresh confirmation expired while waiting for the project lock.")
            current = _audit_project_manifest_refresh(root)
            if current.get("safe_to_clean") is not True:
                raise ValueError(current.get("error") or "Project inspection could not be completed.")
            for field in (
                "project_root", "manifest_path", "manifest_digest", "inventory_digest",
                "missing_paths", "missing_records",
            ):
                if current.get(field) != review.get(field):
                    raise ValueError("Project files or registration JSON changed; please refresh and confirm again.")
            missing_keys = {
                _refresh_manifest_relative_path(record).casefold()
                for record in current["missing_records"]
            }
            if not missing_keys:
                return {**current, "cleaned_count": 0, "backup_path": ""}
            manifest_path, original, payload, records = _refresh_manifest_document(root)
            if (
                manifest_path is None
                or manifest_path.as_posix() != current["manifest_path"]
                or hashlib.sha256(original).hexdigest() != current["manifest_digest"]
            ):
                raise ValueError("Registration JSON changed; please refresh again.")
            remaining = [
                record for record in records
                if _refresh_manifest_relative_path(record).casefold() not in missing_keys
            ]
            if isinstance(payload, dict):
                updated: Any = dict(payload)
                updated["assets"] = remaining
            else:
                updated = remaining
            encoded = (json.dumps(updated, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            if len(encoded) > 2 * 1024 * 1024:
                raise ValueError("Updated registration JSON would exceed 2 MiB.")
            metadata = _asset_metadata_directory(root, create=True)
            backup = metadata / f"hmb_image_assets.refresh-{time.time_ns()}-{uuid.uuid4().hex}.json.bak"
            temporary = manifest_path.with_name(f".{manifest_path.name}.refresh-{uuid.uuid4().hex}.tmp")
            replace_attempted = False
            try:
                if not is_current():
                    raise ValueError("Refresh confirmation expired before cleanup.")
                with backup.open("xb") as handle:
                    handle.write(original)
                    handle.flush()
                    os.fsync(handle.fileno())
                with temporary.open("xb") as handle:
                    handle.write(encoded)
                    handle.flush()
                    os.fsync(handle.fileno())
                def verify_before_replace():
                    latest_path, latest_bytes, _latest_payload, _latest_records = _refresh_manifest_document(root)
                    if latest_path != manifest_path or latest_bytes != original:
                        raise ValueError("Registration JSON changed before cleanup; please refresh again.")
                    for relative in current["missing_paths"]:
                        if not _refresh_registration_is_missing(root, relative):
                            raise ValueError("An image was restored before cleanup; please refresh again.")
                    with os.scandir(root) as entries:
                        for _entry in entries:
                            pass
                    if not is_current():
                        raise ValueError("Refresh confirmation expired before saving; nothing was removed.")

                verify_before_replace()
                replace_attempted = True
                _replace_registration_manifest(temporary, manifest_path, before_retry=verify_before_replace)
            except Exception as exc:
                # SMB may commit a rename before its acknowledgement is lost.
                # Retain rollback bytes whenever the commit outcome is unknown.
                for staged in ((temporary,) if replace_attempted else (temporary, backup)):
                    try:
                        staged.unlink(missing_ok=True)
                    except OSError:
                        pass
                if replace_attempted:
                    if getattr(exc, "winerror", None) in {5, 32, 33}:
                        raise RuntimeError(
                            f"등록 JSON을 교체할 수 없습니다. 파일 사용 중 여부와 쓰기 권한을 확인한 뒤 "
                            f"새로고침하세요. 원본 백업: {backup}. {exc}"
                        ) from exc
                    raise RuntimeError(
                        f"Registration cleanup save could not be confirmed. Refresh to verify the current JSON; backup retained: {backup}. {exc}"
                    ) from exc
                raise
            _invalidate_asset_manifest_cache(root)
            _invalidate_project_cache_uid(root)
            # Rotate only this feature's own regular backups, never arbitrary
            # user backup files or legacy manifests. A completed write remains
            # successful even if a later network outage delays backup pruning.
            backup_warning = ""
            try:
                backups = []
                with os.scandir(metadata) as entries:
                    for entry in entries:
                        if re.fullmatch(r"hmb_image_assets\.refresh-\d+-[0-9a-f]{32}\.json\.bak", entry.name):
                            candidate = Path(entry.path)
                            facts = _refresh_manifest_regular_stat(candidate)
                            if not stat.S_ISREG(facts.st_mode):
                                raise ValueError("Refresh backup is not a regular file.")
                            backups.append(candidate)
                for obsolete in sorted(backups, key=lambda path: path.name, reverse=True)[3:]:
                    obsolete.unlink()
            except Exception as exc:
                backup_warning = f"Registration cleanup completed; older backup pruning was deferred: {exc}"
            result = _audit_project_manifest_refresh(root)
            result.update({
                "cleaned_count": len(missing_keys),
                "backup_path": backup.as_posix(),
                "backup_warning": backup_warning,
            })
            return result


def _restore_manifest_registration(asset, root, relative, overrides, stems):
    override = overrides.get(relative.as_posix().casefold())
    values = override or {}
    asset.pop("registration_default_name", None)
    asset.update(_normalize_image_taxonomy_fields(values))
    asset["asset_id"] = _clean(values.get("asset_id")) or (
        relative.with_suffix("").as_posix() if stems.get(relative.stem.casefold(), 0) > 1 else relative.stem
    )
    asset["image_name"] = _clean(values.get("image_name") or values.get("name")) or relative.stem
    asset["registered"] = override is not None
    asset["registration_relative_path"] = _manifest_asset_relative_path(root, values)
    asset["registration_revision"] = _editable_registration_revision(values)
    # Reconstructed cache rows follow the same registry defaults as a cold
    # scan. The subsequent per-workflow merge owns explicit local selections.
    asset["selected"] = override is not None and bool(values.get("selected"))
    asset["selection_order"] = _non_negative_int(values.get("selection_order"))
    asset["import_source_uid"] = _clean(values.get("import_source_uid"))


def _read_selection_registrations(root, selected):
    """Verify the selected registrations without joining the full image catalog scan."""
    settings = get_site_settings(root)
    selected_sites = {}
    for row in selected:
        if row.get("source_kind") == "project" and row.get("registered"):
            site, relative = _site_location(row.get("relative_path"))
            selected_sites.setdefault(site, set()).add(relative.casefold())
    records = {}
    for site, wanted in selected_sites.items():
        try:
            physical = _site_root(root, settings, site)
            entries = _read_asset_manifest(physical)
        except OSError as exc:
            raise _ImageAssetSelectionPreparing("등록 폴더를 읽을 수 없어 이미지 확인을 기다리고 있습니다.") from exc
        except ValueError as exc:
            if isinstance(exc.__cause__, OSError):
                raise _ImageAssetSelectionPreparing("등록 폴더 연결을 확인하는 중입니다.") from exc
            continue
        prefix = "" if site == "hq" else f"site:{site}/"
        for relative in wanted & entries.keys():
            records[prefix + relative] = entries[relative]
    return records


def _shared_registration_contains(root: Path, relative: Path) -> bool:
    address = relative.as_posix()
    return (not _is_user_import_relative_path(address)
            and address.casefold() in _read_asset_manifest(root))


def _is_shared_unc_path(path: Path) -> bool:
    if not path.drive.startswith("\\\\"):
        return False
    server = path.drive[2:].partition("\\")[0].casefold().rstrip(".")
    station = os.environ.get("COMPUTERNAME", "").casefold()
    return server.split(".", 1)[0] not in {"", "?", "localhost", "localhost6", "127", "--1", station}


def _registered_linked_shared_image(path: Path, resolved: Path, shared: Path) -> bool:
    if not _is_shared_unc_path(resolved):
        return False
    projects = _discover_shared_image_projects(shared)["projects"]
    profiles = site_profiles(projects, "image")
    for project in projects:
        profile = profiles.get(project.get("project_uid") or project.get("project_id"))
        if not profile:
            continue
        for link in profile["links"]:
            configured = Path(link["root"])
            # Ignore links on other servers without probing their directories.
            if not (resolved.is_relative_to(_mapped_path(configured)) or path.is_relative_to(configured)):
                continue
            try:
                headquarters = Path(project["path"])
                root = _site_root(headquarters, get_site_settings(headquarters, fresh=True), link["id"])
                if not _is_shared_unc_path(root):
                    continue
                if _shared_registration_contains(root, resolved.relative_to(root)):
                    return True
            except (OSError, ValueError):
                continue
    return False


def resolve_render_import(reference: str, *, workflow=None) -> str:
    """Resolve one selected IMAGE_IMPORT_IN reference in the owning workflow."""
    if reference.startswith(("data:image/", "https://", "http://")):
        return reference  # Media preparation validates the actual image bytes.
    text = _relocate_image_project_path(_decode_file_uri(reference))
    if "://" not in text:
        try:
            path = Path(text)
            if not path.is_absolute():
                from griptape_nodes.files.file import File

                file = File(text, workflow=workflow) if workflow is not None else File(text)
                path = Path(_relocate_image_project_path(file.resolve()))
            if path.is_absolute() and path.is_file() and path.suffix.casefold() in IMAGE_EXTENSIONS:
                return str(path)
        except (OSError, RuntimeError, ValueError):
            pass
    raise ValueError("IMAGE_IMPORT_IN에서 선택한 원본 이미지 파일을 읽을 수 없습니다.")


_REGISTERED_IMAGE_REQUIRED = "소스 누락: 서버 프로젝트에 등록된 원본 이미지를 선택하세요."


def _registered_source_paths(value: Any) -> tuple[Path, Path]:
    """Read the selected file's physical address before consulting any registry."""
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ValueError(_REGISTERED_IMAGE_REQUIRED)
    text = str(value).strip()
    if re.match(r"^(?:data:|[A-Za-z][A-Za-z0-9+.-]*://)", text, re.IGNORECASE):
        raise ValueError(_REGISTERED_IMAGE_REQUIRED)
    try:
        path = Path(_relocate_image_project_path(text))
        if not path.is_absolute():
            from griptape_nodes.files.file import File

            path = Path(_relocate_image_project_path(File(text).resolve()))
        if not path.is_absolute() or path.suffix.casefold() not in IMAGE_EXTENSIONS or _is_reparse_point(path):
            raise ValueError(_REGISTERED_IMAGE_REQUIRED)
        resolved = _resolve_image_path(path, strict=True)
        if not resolved.is_file():
            raise ValueError(_REGISTERED_IMAGE_REQUIRED)
        return path, resolved
    except (OSError, RuntimeError, ValueError) as exc:
        raise ValueError(_REGISTERED_IMAGE_REQUIRED) from exc


def require_registered_shared_image(value: Any) -> Path:
    """Resolve an image for ImageAsset's cross-project registration copy."""
    path, resolved = _registered_source_paths(value)
    shared = Path(PRODUCTION_PROJECTS_ROOT)
    try:
        if resolved.is_relative_to(shared):
            relative = resolved.relative_to(shared)
            if (len(relative.parts) >= 3 and relative.parts[1].casefold() == "ai_ct_image"
                    and _shared_registration_contains(shared.joinpath(*relative.parts[:2]), Path(*relative.parts[2:]))):
                return resolved
        if _registered_linked_shared_image(path, resolved, shared):
            return resolved
    except (OSError, RuntimeError, ValueError) as exc:
        raise ValueError(_REGISTERED_IMAGE_REQUIRED) from exc
    raise ValueError(_REGISTERED_IMAGE_REQUIRED)


def _manual_render_project_roots(path: Path, project_id: str) -> tuple[Path, ...]:
    """Find the selected show's registry roots for Only without an ImageAsset edge."""
    from _hmb_project import resolve_routing_project

    child = None
    for parent in path.parents:
        try:
            identity = resolve_routing_project(parent.name, default_legacy=False)
        except ValueError:
            identity = {}
        if identity.get("project_id"):
            if identity["project_id"] != project_id:
                return ()
            return (parent,) if child is None else (child, parent)
        child = parent
    return ()


def require_registered_render_image(value: Any, *, project_id: str, project_roots=()) -> Path:
    """Require the original from this run's registered project or connected site."""
    path, resolved = _registered_source_paths(value)
    roots = tuple(Path(_relocate_image_project_path(root)) for root in project_roots)
    direct_roots = roots or _manual_render_project_roots(resolved, project_id)
    for root in direct_roots:
        if not root.is_absolute():
            continue
        try:
            if path.is_relative_to(root) or resolved.is_relative_to(_mapped_path(root)):
                if not _is_reparse_point(root):
                    physical = _resolve_image_path(root, strict=True)
                    if resolved.is_relative_to(physical) and _shared_registration_contains(physical, resolved.relative_to(physical)):
                        return resolved
        except (OSError, RuntimeError, ValueError):
            pass  # A disconnected root must not hide another verified registration.

    # The project resolver keeps the workstation's P: spelling. Linked site
    # identities, however, are verified against their physical folder.
    try:
        physical_source = (resolved.resolve(strict=True)
                           if resolved.is_relative_to(Path(PRODUCTION_PROJECTS_ROOT)) else resolved)
    except (OSError, RuntimeError, ValueError) as exc:
        raise ValueError(_REGISTERED_IMAGE_REQUIRED) from exc
    with image_execution_workspace():
        for root in roots or (None,):
            try:
                if root is None:
                    from _hmb_image_asset_sites import image_site_settings_for_project

                    settings = image_site_settings_for_project(project_id)
                else:
                    settings = get_site_settings(root, fresh=True)
            except (OSError, ValueError):
                continue
            for link in settings["links"]:
                configured = Path(link["root"])
                if path.is_relative_to(configured):
                    relative = path.relative_to(configured)
                else:
                    mapped_source, mapped_root = _mapped_path(path), _mapped_path(configured)
                    if not mapped_source.is_relative_to(mapped_root):
                        continue
                    relative = mapped_source.relative_to(mapped_root)
                try:
                    physical = (_site_root(root, settings, link["id"]) if root is not None else
                                verify_folder_identity(configured, None, link["id"]))
                    if physical_source == physical / relative and _shared_registration_contains(physical, relative):
                        return path if path.is_relative_to(Path(PRODUCTION_PROJECTS_ROOT)) else configured / relative
                except (OSError, RuntimeError, ValueError):
                    continue
    raise ValueError(_REGISTERED_IMAGE_REQUIRED)


def registered_render_image_candidates(filename: str, *, project_id: str, project_roots=()) -> tuple[Path, ...]:
    """Look up regular, registered originals by filename within the selected project's registries."""
    from _hmb_image_asset_sites import image_site_settings_for_project
    from _hmb_project import resolve_routing_project

    if (not isinstance(filename, str) or not filename or Path(filename).suffix.casefold() not in IMAGE_EXTENSIONS
            or any(char in filename for char in ("/", "\\", ":", "\0"))):
        return ()
    try:
        project = resolve_routing_project(project_id, default_legacy=False)
    except ValueError:
        return ()

    roots = set()
    for hint in project_roots:
        root = Path(_relocate_image_project_path(hint))
        if root.is_absolute() and _project_identity_key(_project_id(root)) == project["project_id"]:
            roots.add(root)
    # Include this project's catalog even when the open workflow points at a partner site.
    base = Path(_project_root_text(DEFAULT_PROJECTS_ROOT))
    try:
        show = base
        if _project_identity_key(_project_id(base)) != project["project_id"]:
            show = _image_project_child(base, project["project_folder"])
        if show is not None:
            roots.add(_nested_image_project_root(show) or show)
    except (OSError, RuntimeError, ValueError):
        pass

    with image_execution_workspace():
        try:
            links = image_site_settings_for_project(project["project_id"])["links"]
        except (OSError, ValueError):
            links = ()
        for link in links:
            try:
                roots.add(verify_folder_identity(Path(link["root"]), None, link["id"]))
            except (OSError, RuntimeError, ValueError):
                continue

    paths = set()
    for root in roots:
        try:
            if _is_reparse_point(root):
                continue
            physical = _resolve_image_path(root, strict=True)
            records = _read_asset_manifest(physical)
        except (OSError, RuntimeError, ValueError):
            continue
        for relative, record in records.items():
            if Path(relative).name != filename.casefold():
                continue
            original = _manifest_asset_relative_path(physical, record)
            try:
                paths.add(require_registered_render_image(physical / original, project_id=project["project_id"],
                                                         project_roots=(physical,)))
            except (OSError, RuntimeError, ValueError):
                continue
    return tuple(sorted(paths))


def _is_production_selection_root(root: Path, catalog_root: Any) -> bool:
    production = Path(PRODUCTION_PROJECTS_ROOT)
    if Path(_project_root_text(catalog_root)) != production or root.parent.parent != production:
        return False
    if root.name.casefold() != "ai_ct_image" or root.parent.name.startswith("."):
        return False
    return not any(_is_reparse_point(part) for part in (production, root.parent, root))


def _manifest_for_selection(root, selected, *, catalog_root=None, wait_for_catalog=False):
    # Only rows obtained from a verified project read or a successful local Add
    # can authorize a handover. Workflow/preview metadata is never authority.
    if wait_for_catalog:
        if _is_production_selection_root(root, catalog_root):
            return _read_selection_registrations(root, selected)
        registered = [row for row in selected if row.get("source_kind") == "project" and row.get("registered")]
        if registered and all(_site_location(row.get("relative_path"))[0] != "hq" for row in registered):
            return _read_selection_registrations(root, registered)
    key = _session_catalog_key("catalog", root)
    roster_key = _session_catalog_key("projects", catalog_root) if catalog_root else None
    with _SHARED_CATALOG_CACHE_LOCK:
        pinned = _CATALOG_READS.get(key)
        session_started = roster_key in _CATALOG_SESSION_LOCKS
        roster = _CATALOG_READS.get(roster_key)
    if wait_for_catalog and (pinned is not None or not session_started):
        return _read_selection_registrations(root, selected)
    if pinned is not None and pinned.exception() is None:
        facts = pinned.result()
    elif session_started or pinned is not None:
        if roster is None and (not wait_for_catalog or not catalog_root):
            raise _ImageAssetSelectionPreparing("ImageAsset project registrations are still preparing.")
        try:
            catalog = roster.result() if roster is not None else _discover_shared_image_projects(catalog_root)
            project = next((row for row in catalog["projects"] if Path(row["path"]) == root), None)
            if project is None:
                return {}
            if not wait_for_catalog:
                raise _ImageAssetSelectionPreparing("ImageAsset project registrations are still preparing.")
            # The selection worker can verify the approved root's registries
            # while another thread hydrates the browse catalog. The latter may
            # be opening image headers for hundreds of unrelated files.
            return _read_selection_registrations(Path(project["path"]), selected)
        except OSError as exc:
            raise _ImageAssetSelectionPreparing("ImageAsset project registrations are still preparing.") from exc
    else:
        return _read_selection_registrations(root, selected)
    requested = {_clean(row.get("relative_path")).casefold() for row in selected}
    records = {}
    for row in facts["assets"]:
        if not row.get("registered") or not row.get("connected", True):
            continue
        relative = row["relative_path"].casefold()
        if relative in requested:
            records[relative] = row
    return records


def _revalidate_saved_registration(asset, state, records):
    """Read current registry metadata for the exact file in an older save."""
    relative = _clean(asset.get("relative_path"))
    record = records.get(relative.casefold())
    if record is None:
        return asset, ""
    current = {**asset, **_normalize_image_taxonomy_fields(record)}
    current["asset_id"] = _clean(record.get("asset_id")) or asset["asset_id"]
    current["image_name"] = _clean(record.get("image_name") or record.get("name")) or asset["image_name"]
    verified = _verified_project_relative_path(current, state, records)
    return (current, verified) if verified and verified.casefold() == relative.casefold() else (asset, "")


def _suggest_registration_names(assets, *, writer="hq", manifest_records=()):
    """Offer names for new drafts, scoped to each physical registration file."""
    counts = {}
    occupied = {("hq", name.casefold()) for row in manifest_records
                if (name := _clean(row.get("image_name") or row.get("name")))}
    candidates = []
    for asset in assets:
        name = _clean(asset.get("image_name"))
        if not name:
            continue
        site, relative = _site_location(asset.get("relative_path"))
        if asset.get("source_kind") == "user" and asset.get("import_index"):
            site = writer
        key = site, name.casefold()
        counts[key] = counts.get(key, 0) + 1
        if not asset.get("registered"):
            candidates.append((asset, site, relative, name, key))
    reserved = occupied | counts.keys()
    suffix_counts = {}
    for asset, site, relative, name, key in candidates:
        previous = _clean(asset.get("registration_default_name"))
        if not previous and counts[key] == 1 and key not in occupied:
            continue
        # Retain a scan's suggestion even in an offline cache, including a
        # name reserved by a manifest row whose image is currently missing.
        if previous and (site, previous.casefold()) not in reserved:
            proposed = previous
        else:
            folder = relative.rpartition("/")[0] or relative or _clean(asset.get("asset_id"))
            if len(folder) > 100:
                folder = folder[:90] + "…" + hashlib.sha256(folder.encode()).hexdigest()[:8]
            label = f" [{folder}]"
            base = name[:256 - len(label)] + label
            proposed = base
            base_key = site, base.casefold()
            number = suffix_counts.get(base_key, 1)
            while (site, proposed.casefold()) in reserved:
                number += 1
                suffix = f" ({number})"
                proposed = base[:256 - len(suffix)] + suffix
            suffix_counts[base_key] = number
        asset["registration_default_name"] = proposed
        reserved.add((site, proposed.casefold()))


@lru_cache(maxsize=256)
def _image_content_digest(path, size, modified, changed, inode):
    # The stat fields key the cache for the small number of import collisions.
    with _open_shared_asset_read(path) as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        return digest.digest()


def _file_content_key(path):
    facts = path.stat()
    return (path, facts.st_size, facts.st_mtime_ns, facts.st_ctime_ns, facts.st_ino)


def _legacy_import_originals(root, paths, registrations):
    """Keep the registered Shot identity when an older Add copied its own input."""
    originals = set()
    for copy_path in paths:
        match = re.fullmatch(r"(.+)_([1-9][0-9]*)", copy_path.stem)
        if not match or int(match[2]) < 2:
            continue
        record = registrations.get(copy_path.relative_to(root).as_posix().casefold()) or {}
        uid = record.get("import_source_uid")
        if not uid:
            continue
        original = copy_path.with_name(match[1] + copy_path.suffix)
        if (original.relative_to(root).as_posix().casefold() in registrations
                or uid != _import_identity_uid("path", original.as_posix().casefold())):
            continue
        try:
            if _is_reparse_point(original) or _is_reparse_point(copy_path):
                continue
            left, right = _file_content_key(original), _file_content_key(copy_path)
            if left[1] == right[1] and _image_content_digest(*left) == _image_content_digest(*right):
                originals.add(original)
        except OSError:
            continue
    return originals


def _windows_folder_change_times(folder: Path) -> dict[str, int]:
    """Get filesystem ChangeTime in directory batches; Python's Windows ctime is creation time."""
    import _winapi
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    query = kernel.GetFileInformationByHandleEx
    query.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    query.restype = wintypes.BOOL
    times = {}
    remote = folder.drive.startswith("\\\\") or kernel.GetDriveTypeW(ctypes.c_wchar_p(folder.anchor)) == 4
    buffer = ctypes.create_string_buffer(64 * 1024)
    # FILE_LIST_DIRECTORY, all share modes, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS.
    try:
        handle = _hmb.open_windows_shared_handle(folder, access=1, flags=0x02000000)
    except OSError:
        return {}
    try:
        while query(handle, 14, buffer, len(buffer)):  # FileFullDirectoryInfo
            offset = 0
            while True:
                # FILE_FULL_DIR_INFO has a 68-byte header followed by a UTF-16 name.
                if offset + 68 > len(buffer):
                    return {}
                step = struct.unpack_from("<I", buffer, offset)[0]
                created, _, modified, changed = struct.unpack_from("<4q", buffer, offset + 8)
                length = struct.unpack_from("<I", buffer, offset + 60)[0]
                end = offset + 68 + length
                if length % 2 or end > len(buffer) or (step and step < 68 + length):
                    return {}
                name = buffer[offset + 68:end].decode("utf-16-le", "surrogatepass")
                # Some NAS implementations supply creation or write time in both fields.
                if changed > 0 and not (remote and changed in (created, modified)):
                    times[name] = changed
                if not step:
                    break
                offset += step
        # Unsupported queries and incomplete listings require content verification.
        return times if ctypes.get_last_error() == 18 else {}  # ERROR_NO_MORE_FILES
    finally:
        _winapi.CloseHandle(handle)


def _scan_project_assets(project_root: Any, *, previous_scan: Dict[str, Any] | None = None,
                         verify_all_files: bool = False, refresh_folder: str | None = None,
                         on_additions: Callable | None = None, refresh_inventories=None) -> Dict[str, Any]:
    """Scan one selected project and classify image files with common taxonomy."""
    root_text = _project_root_text(project_root)
    if not root_text:
        return {
            "project_root": "",
            "project_id": "",
            "project_uid": "",
            "project_cache_uid": "",
            "manifest_signature": "",
            "folder_signature": "",
            "folders": [],
            "assets": [],
            "warnings": [],
        }
    root = Path(root_text).expanduser()
    if refresh_folder is not None:
        _refresh_manifest_regular_stat(root)
    try:
        root = _resolve_image_path(root)
    except Exception:
        root = Path(root_text)
    if not root.is_dir():
        raise ValueError(f"Project root does not exist or is not a directory: {root}")

    project_id = _project_id(root)
    project_uid = _project_uid(root)
    project_cache_uid = _project_cache_uid(root)
    if refresh_inventories is not None:
        if root not in refresh_inventories:
            raise ValueError("Project folder was not verified during Refresh.")
        expected_manifest, audited_entries = refresh_inventories[root]
        manifest_signature = _asset_manifest_signature(root, expected_manifest=expected_manifest)
    else:
        audited_entries = None
        manifest_signature = _asset_manifest_signature(root)
    if refresh_folder is None:
        manifest_overrides = _read_asset_manifest(root, signature=manifest_signature)
        folders, paths, metadata = _catalog_file_inventory(
            root, incremental=True, full=verify_all_files or previous_scan is None,
            manifest_signature=manifest_signature, records=manifest_overrides, audited_entries=audited_entries)
    else:
        # Resolve only descendants of a previously catalogued folder. Preserve
        # the real project root for manifest keys, file stamps and library IDs.
        records = _refresh_manifest_document(root)[3]
        manifest_overrides = {k: row for k, (_, row) in _refresh_registered_paths(records).items()}
        directory = root
        for part in refresh_folder.split("/") if refresh_folder else ():
            if not part or part.startswith(".") or part.endswith((".", " ")) or ":" in part or "\\" in part:
                raise ValueError("Invalid ImageAsset refresh folder.")
            directory = directory / part
            if not stat.S_ISDIR(_refresh_manifest_regular_stat(directory).st_mode):
                raise NotADirectoryError(str(directory))
        folders, paths, metadata, refreshed_entries, _ = _read_catalog_inventory(directory, {}, set(), full=True)
        if len(folders) >= MAX_FOLDERS or len(paths) >= MAX_ASSETS:
            raise ValueError("Folder scan incomplete. Run a full project refresh.")
        if len({p.as_posix().casefold() for p in paths}) != len(paths):
            raise ValueError("Refresh found case-colliding image paths.")
        if refresh_folder:
            folders = [f"{refresh_folder}/{name}" for name in folders]
    warnings: List[str] = []
    folder_signature = _folder_metadata_signature_from_inventory(root, folders, paths, metadata=metadata)
    previous = previous_scan or {}
    reusable = {
        _clean(item.get("relative_path")).casefold(): item for item in previous.get("assets", [])
        if isinstance(item, dict)
    } if _clean(previous.get("project_cache_uid")) == project_cache_uid else {}

    stem_counts: Dict[str, int] = {}
    for path in paths:
        stem_key = path.stem.casefold()
        stem_counts[stem_key] = stem_counts.get(stem_key, 0) + 1

    assets: List[Dict[str, Any]] = []
    legacy_originals = _legacy_import_originals(root, paths, manifest_overrides)
    # A NAS without independent ChangeTime needs a full byte check even for
    # known rows. Verify newly copied originals first, in the same walk.
    new_paths = set()
    if on_additions and any(r.get("catalog_file_stamp") == "v2:unverified" for r in reusable.values()):
        new_paths = {p for p in paths if p.relative_to(root).as_posix().casefold() not in reusable}
        if new_paths:
            paths.sort(key=lambda p: p not in new_paths)
    change_times = {}
    for index, path in enumerate(paths):
        if new_paths and index == len(new_paths) and on_additions:
            additions = [r for r in assets if r["media_signature"] and not r["registered"]]
            if additions and _asset_manifest_signature(root) == manifest_signature:
                on_additions(additions, folders)
        if path in legacy_originals:
            continue
        relative = path.relative_to(root)
        relative_text = relative.as_posix()
        override = manifest_overrides.get(relative_text.casefold())
        registered = override is not None
        override_values = override or {}
        taxonomy = _normalize_image_taxonomy_fields(override_values)
        image_main_type = taxonomy["image_main_type"]
        image_sub_type = taxonomy["image_sub_type"]
        source_type = taxonomy["source_type"]
        custom_source_type = taxonomy["custom_source_type"]
        scope_candidate = taxonomy["scope_candidate"]

        default_asset_id = path.stem
        if stem_counts.get(path.stem.casefold(), 0) > 1:
            default_asset_id = relative.with_suffix("").as_posix()
        asset_id = _clean(override_values.get("asset_id")) or default_asset_id
        image_name = (
            _clean(
                override_values.get("image_name") or override_values.get("name")
            )
            or path.stem
        )
        library_id = _asset_library_id(project_id, relative_text)
        facts = metadata[path]
        if os.name == "nt":
            parent = path.parent
            if parent not in change_times:
                change_times[parent] = _windows_folder_change_times(parent)
            change_time = change_times[parent].get(path.name)
        else:
            change_time = facts.st_ctime_ns
        file_stamp = "v2:unverified"
        if change_time:
            stamp_values = (facts.st_size, facts.st_mtime_ns, facts.st_ctime_ns, change_time)
            stamp_key = f"{str(root).casefold()}|{relative_text.casefold()}|{stamp_values}"
            file_stamp = "v2:" + hashlib.sha256(stamp_key.encode("utf-8")).hexdigest()[:61]
        prior = reusable.get(relative_text.casefold(), {})
        if change_time and prior.get("catalog_file_stamp") == file_stamp and _clean(prior.get("media_signature")):
            width, height = _non_negative_int(prior.get("width")), _non_negative_int(prior.get("height"))
            media_signature = _clean(prior["media_signature"])
        else:
            width, height = 0, 0
            try:
                _resolved, _size, _mtime_ns, media_signature = _asset_file_facts(
                    path, project_uid=project_cache_uid, relative_path=relative_text, inventory_root=root,
                )
                if media_signature == prior.get("media_signature"):
                    width, height = _non_negative_int(prior.get("width")), _non_negative_int(prior.get("height"))
                else:
                    width, height = _asset_dimensions(path)
                # Reuse is presentation-only, never media/cleanup authority.
                # Do not stamp a file that changed while it was being read.
                after = _refresh_manifest_regular_stat(path)
                if (after.st_size, after.st_mtime_ns, after.st_ctime_ns) != (
                        facts.st_size, facts.st_mtime_ns, facts.st_ctime_ns):
                    file_stamp = ""
                if audited_entries is not None and (
                        not file_stamp or not stat.S_ISREG(after.st_mode)
                        or (after.st_dev, after.st_ino) != (facts.st_dev, facts.st_ino)):
                    raise ValueError(f"Refresh image changed during inspection: {relative_text}")
            except Exception:
                if audited_entries is not None:
                    raise
                media_signature = ""
                file_stamp = ""
        color_candidates = taxonomy["color_pick_candidates"]
        is_user_import = _is_user_import_relative_path(relative_text)
        assets.append(
            {
                "asset_library_id": library_id,
                "source_uid": f"project:{library_id}",
                "source_kind": "user" if is_user_import else "project",
                "import_source_uid": _clean(override_values.get("import_source_uid")),
                "asset_project_uid": project_uid,
                "asset_id": asset_id,
                "image_name": image_name,
                "path": str(path).replace("\\", "/"),
                # Catalog discovery is metadata-first. Browser-safe thumbnails
                # are hydrated later for the selected/visible bounded window.
                "thumbnail_url": "",
                "media_signature": media_signature,
                "catalog_file_stamp": file_stamp,
                "relative_path": relative_text,
                "registration_relative_path": _manifest_asset_relative_path(root, override_values),
                "registration_revision": _editable_registration_revision(override_values) if registered else "",
                "extension": path.suffix.casefold(),
                "width": width,
                "height": height,
                "image_main_type": image_main_type,
                "image_sub_type": image_sub_type,
                "source_type": source_type,
                "custom_source_type": custom_source_type,
                "scope_candidate": scope_candidate,
                "color_pick_candidates": color_candidates,
                "registered": registered,
                "selected": bool(
                    registered and override_values.get("selected", False)
                ),
                "selection_order": _non_negative_int(
                    override_values.get("selection_order")
                ),
                "import_index": 0,
                "media_ref_kind": "path",
                "connected": True,
            }
        )
    if audited_entries is not None and _asset_manifest_signature(root) != manifest_signature:
        raise ValueError("Registration JSON changed during Refresh; please refresh again.")
    _suggest_registration_names(assets, manifest_records=manifest_overrides.values())
    if len(paths) >= MAX_ASSETS:
        warnings.append(
            f"Project scan reached the {MAX_ASSETS}-asset safety limit."
        )
    if len(folders) >= MAX_FOLDERS:
        warnings.append(
            f"Project scan reached the {MAX_FOLDERS}-folder safety limit."
        )
    return {
        "project_root": str(root).replace("\\", "/"),
        "project_id": project_id,
        "project_uid": project_uid,
        "project_cache_uid": project_cache_uid,
        "manifest_signature": manifest_signature,
        "folder_signature": folder_signature,
        "folders": folders,
        "assets": assets,
        "warnings": warnings,
        **({"_refreshed_entries": refreshed_entries} if refresh_folder is not None else {}),
    }


# Every saved catalog row commonly carries the same 35 clean, unique choices.
# Compare the entire ordered list and return fresh storage for every asset.
_DEFAULT_ASSET_COLORS = list(dict.fromkeys(
    color.strip() for color in (*ACTOR_COLOR_PICK_CHOICES, *OBJECT_COLOR_PICK_CHOICES) if color.strip()
))


def _normalize_asset(raw: Any) -> Dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    library_id = _clean(raw.get("asset_library_id") or raw.get("asset_key"))
    asset_id = _clean(raw.get("asset_id"))
    image_name = _clean(raw.get("image_name") or raw.get("label"))
    path = _relocate_image_project_path(raw.get("path") or raw.get("asset_path")).replace("\\", "/")
    if not library_id or not asset_id or not image_name:
        return None
    source_kind = _clean(raw.get("source_kind")).casefold()
    if source_kind not in {"project", "user"}:
        source_kind = "user"
    registered = source_kind == "project" and bool(raw.get("registered"))
    source_uid = _clean(raw.get("source_uid")) or (
        f"project:{library_id}" if source_kind == "project" else library_id
    )
    taxonomy = _normalize_image_taxonomy_fields(raw)
    image_main_type = taxonomy["image_main_type"]
    image_sub_type = taxonomy["image_sub_type"]
    source_type = taxonomy["source_type"]
    scope_candidate = taxonomy["scope_candidate"]
    raw_colors = raw.get("color_pick_candidates")
    if not isinstance(raw_colors, (list, tuple)):
        raw_colors = taxonomy["color_pick_candidates"]
    if type(raw_colors) is list and raw_colors == _DEFAULT_ASSET_COLORS:
        colors = _DEFAULT_ASSET_COLORS.copy()
    else:
        colors = list(dict.fromkeys(color for value in raw_colors if (color := _clean(value))))
    try:
        width = max(0, int(raw.get("width") or 0))
        height = max(0, int(raw.get("height") or 0))
    except Exception:
        width = 0
        height = 0
    return {
        "asset_library_id": library_id,
        "source_uid": source_uid,
        "source_kind": source_kind,
        "import_source_uid": _clean(raw.get("import_source_uid")),
        "asset_project_uid": _clean(raw.get("asset_project_uid")),
        "asset_id": asset_id,
        "image_name": image_name,
        **({"registration_default_name": _clean(raw["registration_default_name"])[:256]}
           if raw.get("registration_default_name") and not registered else {}),
        "path": path,
        "thumbnail_url": _relocate_image_project_path(raw.get("thumbnail_url")),
        **({"import_thumbnail_failed": True} if source_kind == "user" and raw.get("import_thumbnail_failed") is True
           and not raw.get("thumbnail_url") and _non_negative_int(raw.get("import_index")) else {}),
        "media_signature": _clean(raw.get("media_signature"))[:64],
        "catalog_file_stamp": _clean(raw.get("catalog_file_stamp"))[:64],
        "relative_path": _clean(raw.get("relative_path")).replace("\\", "/"),
        **({"registration_relative_path": _clean(raw["registration_relative_path"])[:4096]}
           if registered and raw.get("registration_relative_path") else {}),
        **({"registration_revision": _clean(raw["registration_revision"])[:128]}
           if registered and raw.get("registration_revision") else {}),
        "extension": _clean(raw.get("extension")).casefold(),
        "width": width,
        "height": height,
        "image_main_type": image_main_type,
        "image_sub_type": image_sub_type,
        "source_type": source_type,
        "custom_source_type": taxonomy["custom_source_type"],
        "scope_candidate": scope_candidate,
        "color_pick_candidates": colors,
        "registered": registered,
        "selected": bool(raw.get("selected")) and (
            source_kind == "user" or registered
        ),
        "selection_order": _non_negative_int(raw.get("selection_order")),
        "import_index": _non_negative_int(raw.get("import_index")),
        **({"import_shot_initialized": True} if source_kind == "user" and raw.get("import_shot_initialized") is True else {}),
        "media_ref_kind": _clean(raw.get("media_ref_kind")) or "path",
        "connected": bool(raw.get("connected", True)),
    }


def _normalize_folder_paths(
    value: Any,
    assets: Sequence[Dict[str, Any]] = (),
) -> List[str]:
    """Return safe project-relative folders, including parents used by assets."""
    paths: set[str] = set()

    def add_path(raw: Any) -> None:
        text = _clean(raw).replace("\\", "/").strip("/")
        if not text or text in paths:
            return
        parts = [part for part in text.split("/") if part and part != "."]
        if not parts or any(part == ".." for part in parts):
            return
        current: List[str] = []
        for part in parts:
            current.append(part)
            paths.add("/".join(current))

    if isinstance(value, (list, tuple)):
        for raw in value[:MAX_FOLDERS]:
            add_path(raw)
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        relative = _clean(asset.get("relative_path")).replace("\\", "/").strip("/")
        if "/" in relative:
            add_path(relative.rsplit("/", 1)[0])
    return sorted(paths, key=_natural_key)[:MAX_FOLDERS]


def _build_asset_tree(
    project_root: str,
    project_id: str,
    folders: Sequence[str],
    assets: Sequence[Dict[str, Any]],
    *,
    normalized_folders: bool = False,
) -> Dict[str, Any]:
    """Build a persistent tree from folders that really exist in the project."""
    root: Dict[str, Any] = {
        "kind": "root",
        "id": "$root",
        "label": (project_id or Path(project_root).name) if project_root else "Select Project",
        "path": project_root,
        "folder_path": "",
        "asset_count": 0,
        "children": [],
    }
    folder_nodes: Dict[str, Dict[str, Any]] = {"": root}
    # A complete normalized list already contains every asset parent.
    # Preserve the second sort for tied natural keys. A capped list or
    # a parent that changes when stripped still needs the original rows.
    complete = (normalized_folders and len(folders) < MAX_FOLDERS
                and all(path == path.strip() for path in folders))
    for folder_path in _normalize_folder_paths(folders, () if complete else assets):
        parent_path = folder_path.rsplit("/", 1)[0] if "/" in folder_path else ""
        node = {
            "kind": "folder",
            "id": f"folder:{folder_path.casefold()}",
            "label": folder_path.rsplit("/", 1)[-1],
            "value": folder_path,
            "folder_path": folder_path,
            "asset_count": 0,
            "children": [],
        }
        folder_nodes[folder_path] = node
        folder_nodes.get(parent_path, root)["children"].append(node)

    for asset in assets:
        if not isinstance(asset, dict):
            continue
        relative = _clean(asset.get("relative_path")).replace("\\", "/").strip("/")
        parent_path = relative.rsplit("/", 1)[0] if "/" in relative else ""
        parent = folder_nodes.get(parent_path, root)
        parent["children"].append(
            {
                "kind": "asset",
                "id": _clean(asset.get("asset_library_id")),
                "label": _clean(asset.get("image_name")),
                "asset_id": _clean(asset.get("asset_id")),
                "selected": bool(asset.get("selected")),
            }
        )

    def finalize(node: Dict[str, Any]) -> int:
        folders_only = [
            child for child in node["children"] if child.get("kind") == "folder"
        ]
        asset_nodes = [
            child for child in node["children"] if child.get("kind") == "asset"
        ]
        folders_only.sort(key=lambda item: _natural_key(item.get("label")))
        asset_nodes.sort(key=lambda item: _natural_key(item.get("label")))
        count = len(asset_nodes)
        for child in folders_only:
            count += finalize(child)
        node["children"] = [*folders_only, *asset_nodes]
        node["asset_count"] = count
        return count

    finalize(root)
    return root


def _normalize_project_catalog(value: Any) -> List[Dict[str, str]]:
    if not isinstance(value, list):
        return []
    projects: List[Dict[str, str]] = []
    seen: set[str] = set()
    for raw in value[:MAX_PROJECTS]:
        if not isinstance(raw, dict):
            continue
        path = _project_root_text(raw.get("path")).replace("\\", "/")
        name = _clean(raw.get("name")) or (Path(path).name if path else "")
        project_id = _clean(raw.get("project_id"))
        project_uid = _clean(raw.get("project_uid"))
        key = path.casefold()
        if not path or not name or not project_id or key in seen:
            continue
        seen.add(key)
        projects.append(
            {
                "project_id": project_id,
                "project_uid": project_uid,
                "name": project_display_name(project_id, name),
                "path": path,
            }
        )
    projects.sort(key=lambda item: _natural_key(item["name"]))
    return projects


def _compact_selection_order(assets: List[Dict[str, Any]]) -> None:
    selected = [
        (index, asset)
        for index, asset in enumerate(assets)
        if bool(asset.get("selected"))
    ]
    selected.sort(
        key=lambda pair: (
            _non_negative_int(pair[1].get("selection_order")) or MAX_ASSETS + pair[0],
            pair[0],
        )
    )
    for _index, asset in selected[MAX_SELECTED_IMAGES:]:
        asset["selected"] = False
        asset["selection_order"] = 0
    selected = selected[:MAX_SELECTED_IMAGES]
    for order, (_index, asset) in enumerate(selected, start=1):
        asset["selection_order"] = order
    for asset in assets:
        if not bool(asset.get("selected")):
            asset["selection_order"] = 0


def _site_settings_project(state, uid):
    if not uid or not isinstance(state, dict):
        return ""
    if uid == state.get("project_uid") and state.get("project_root"):
        return state["project_root"]
    return next((p["path"] for p in state.get("projects", [])
                 if isinstance(p, dict) and (p.get("project_uid") or p.get("project_id")) == uid and p.get("path")), "")


def _normalize_asset_registration_request(value: Any) -> Dict[str, str]:
    if not isinstance(value, dict):
        return {}
    request_id = _clean(value.get("request_id"))[:128]
    asset_library_id = _clean(value.get("asset_library_id"))[:512]
    source_kind = (
        "user"
        if _clean(value.get("source_kind")).casefold() == "user"
        else "project"
    )
    relative_path = _clean(value.get("relative_path")).replace("\\", "/")[:1024]
    source_uid = _clean(value.get("source_uid"))[:512]
    target_folder = _clean(value.get("target_folder")).replace("\\", "/")[:1024]
    action = _clean(value.get("action")) or "add"
    if (
        not request_id
        or not asset_library_id
        or action not in {"add", "edit", "delete"}
        or (action != "add" and (source_kind != "project" or not _clean(value.get("registration_revision"))))
        or (source_kind == "project" and not relative_path)
        or (source_kind == "user" and not source_uid)
    ):
        return {}
    return {
        "request_id": request_id,
        "action": action,
        "registration_revision": _clean(value.get("registration_revision"))[:128],
        "project_uid": _clean(value.get("project_uid"))[:256],
        "asset_library_id": asset_library_id,
        "source_kind": source_kind,
        "source_uid": source_uid,
        "relative_path": relative_path,
        "target_folder": target_folder,
        "target_site_id": _clean(value.get("target_site_id"))[:128],
        "site_settings_revision": _clean(value.get("site_settings_revision"))[:128],
        "image_name": _clean(value.get("image_name"))[:256],
        "asset_id": _clean(value.get("asset_id"))[:256],
        "image_main_type": _clean(value.get("image_main_type"))[:256],
        "image_sub_type": _clean(value.get("image_sub_type"))[:256],
        "custom_source_type": _clean(value.get("custom_source_type"))[:256],
    }


def _normalize_asset_registration_result(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    request_id = _clean(value.get("request_id"))[:128]
    if not request_id:
        return {}
    return {
        "request_id": request_id,
        "ok": bool(value.get("ok")),
        "asset_library_id": _clean(value.get("asset_library_id"))[:512],
        "message": _clean(value.get("message"))[:1000],
    }


def _normalize_thumbnail_request(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    request_id = _clean(value.get("request_id"))[:128]
    project_uid = _clean(value.get("project_uid"))[:256]
    raw_ids = value.get("asset_library_ids")
    if not isinstance(raw_ids, (list, tuple)):
        return {}
    asset_library_ids: List[str] = []
    seen: set[str] = set()
    for raw_id in raw_ids:
        library_id = _clean(raw_id)[:512]
        if not library_id or library_id in seen:
            continue
        seen.add(library_id)
        asset_library_ids.append(library_id)
        if len(asset_library_ids) >= MAX_THUMBNAIL_HYDRATION_BATCH:
            break
    if not request_id or not project_uid or not asset_library_ids:
        return {}
    return {
        "request_id": request_id,
        "project_uid": project_uid,
        "project_cache_uid": _clean(value.get("project_cache_uid"))[:256],
        "manifest_signature": _clean(value.get("manifest_signature"))[:128],
        "scan_revision": _non_negative_int(value.get("scan_revision")),
        "asset_library_ids": asset_library_ids,
    }


def _normalize_thumbnail_result(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    request_id = _clean(value.get("request_id"))[:128]
    if not request_id:
        return {}

    def normalized_ids(field: str) -> List[str]:
        raw_ids = value.get(field)
        if not isinstance(raw_ids, (list, tuple)):
            return []
        result: List[str] = []
        seen: set[str] = set()
        for raw_id in raw_ids:
            library_id = _clean(raw_id)[:512]
            if library_id and library_id not in seen:
                seen.add(library_id)
                result.append(library_id)
            if len(result) >= MAX_THUMBNAIL_HYDRATION_BATCH:
                break
        return result

    return {
        "request_id": request_id,
        "project_uid": _clean(value.get("project_uid"))[:256],
        "project_cache_uid": _clean(value.get("project_cache_uid"))[:256],
        "manifest_signature": _clean(value.get("manifest_signature"))[:128],
        "scan_revision": _non_negative_int(value.get("scan_revision")),
        "completed_asset_library_ids": normalized_ids(
            "completed_asset_library_ids"
        ),
        "failed_asset_library_ids": normalized_ids("failed_asset_library_ids"),
    }


def _normalize_disconnect_import_uid(value: Any) -> str:
    source_uid = _clean(value)[:512]
    return source_uid if source_uid.startswith("import:") else ""


def _uuid_text(value: Any) -> str:
    text = _clean(value)
    try:
        return str(uuid.UUID(text))
    except (ValueError, TypeError, AttributeError):
        return ""


def _new_uuid_text() -> str:
    return str(uuid.uuid4())


def _normalize_image_bash_workspace(value: Any, channel_uuid: str) -> Dict[str, Any]:
    if not value:
        return {}
    raw = value if isinstance(value, dict) else {}
    identity = _uuid_text(raw.get("workspace_id"))
    if not identity:
        raise ValueError("Image Bash 작업 공간에는 고유한 ID가 필요합니다.")
    instances: List[Dict[str, str]] = []
    seen: set[str] = set()
    for row in raw.get("instances", []) if isinstance(raw.get("instances"), list) else []:
        if not isinstance(row, dict) or set(row) != {"instance_id", "source_uid"}:
            raise ValueError("Image Bash 이미지 인스턴스 구성이 올바르지 않습니다.")
        instance, source = _uuid_text(row.get("instance_id")), _clean(row.get("source_uid"))
        if not instance or not source or len(source) > 512 or instance in seen:
            raise ValueError("Image Bash 이미지마다 고유한 인스턴스 ID가 필요합니다.")
        instances.append({"instance_id": instance, "source_uid": source})
        seen.add(instance)
    if len(instances) > MAX_SELECTED_IMAGES:
        raise ValueError(f"Image Bash에는 최대 {MAX_SELECTED_IMAGES}개 이미지를 배치할 수 있습니다.")
    return {"workspace_id": identity, "revision": min(MAX_UI_EDIT_REVISION, _non_negative_int(raw.get("revision"))),
            "instances": instances}


def _normalize_image_bash_workspace_request(value: Any) -> Dict[str, Any]:
    if not value:
        return {}
    fields = {"schema", "version", "operation", "request_id", "workspace_id", "expected_revision"}
    if (not isinstance(value, dict) or set(value) != fields
            or value.get("schema") != IMAGE_BASH_WORKSPACE_REQUEST_SCHEMA or type(value.get("version")) is not int
            or value["version"] != 1 or value.get("operation") != "create"
            or not _uuid_text(value.get("request_id")) or not _uuid_text(value.get("workspace_id"))
            or type(value.get("expected_revision")) is not int or not 0 <= value["expected_revision"] <= MAX_UI_EDIT_REVISION):
        raise ValueError("Image Bash 추가 요청이 올바르지 않습니다.")
    return copy.deepcopy(value)


def _normalize_image_bash_workspace_edit(value: Any) -> Dict[str, Any]:
    if not value:
        return {}
    if not isinstance(value, dict):
        raise ValueError("Image Bash 편집 요청의 형식이 올바르지 않습니다.")
    fields = {"schema", "version", "operation_id", "operation", "workspace_id", "expected_revision"}
    operation = value.get("operation")
    extras = {"add": {"source_uid", "new_instance_id"}, "copy": {"instance_id", "new_instance_id"},
              "remove": {"instance_id"}, "reorder": {"instance_id", "target_instance_id"}}
    if (not isinstance(operation, str) or operation not in extras or set(value) != fields | extras[operation]
            or value.get("schema") != IMAGE_BASH_WORKSPACE_EDIT_SCHEMA
            or type(value.get("version")) is not int or value["version"] != 1
            or type(value.get("expected_revision")) is not int
            or not 0 <= value["expected_revision"] <= MAX_UI_EDIT_REVISION):
        raise ValueError("Image Bash 편집 요청을 확인한 뒤 다시 시도하세요.")
    result = dict(value)
    for field in ("operation_id", "workspace_id", *(key for key in extras[operation] if key.endswith("instance_id"))):
        identity = _uuid_text(value.get(field))
        if not identity:
            raise ValueError("Image Bash 편집 요청에 고유한 작업·인스턴스 ID가 필요합니다.")
        result[field] = identity
    if operation == "add":
        source = _clean(value.get("source_uid"))
        if not isinstance(value.get("source_uid"), str) or not source or len(source) > 512:
            raise ValueError("Image Bash 이미지 원본 ID가 올바르지 않습니다.")
        result["source_uid"] = source
    return result


def _image_bash_widget_authority_scope(state: Dict[str, Any]) -> Dict[str, Any]:
    """Bounded semantic projection, identical for full and paged UI values."""
    routing = state.get("shot_routing") if isinstance(state.get("shot_routing"), dict) else {}
    project = {key: _clean(state.get(key)).replace("\\", "/") for key in (
        "catalog_root", "project_root", "project_id", "project_uid", "project_cache_uid",
        "manifest_signature", "folder_signature")}
    return {"schema": "hmb-image-bash-widget-authority-v1",
        WIDGET_RUNTIME_LEASE_KEY: _clean(state.get(WIDGET_RUNTIME_LEASE_KEY)), "project": project,
        "publisher_instance_uuid": _clean(routing.get("publisher_instance_uuid")),
        "channel_uuid": _clean(routing.get("channel_uuid")),
        "scan_revision": _non_negative_int(state.get("scan_revision")),
        UI_EDIT_REVISION_KEY: _non_negative_int(state.get(UI_EDIT_REVISION_KEY)),
        "thumbnail_revision": _non_negative_int(state.get("thumbnail_revision")),
        "image_bash_workspace": _normalize_image_bash_workspace(state.get("image_bash_workspace"),
            _clean(routing.get("channel_uuid"))), "image_bash_active": state.get("image_bash_active") is True}


def _sha256_canonical(value: Any) -> str:
    canonical = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _shot_link_notices(entries):
    notices = {}
    for entry in entries if isinstance(entries, list) else ():
        if isinstance(entry, dict) and (uid := _clean(entry.get("uid"))[:512]):
            path = _clean(entry.get("path"))
            if len(path) > 4096 or re.match(r"^(?:data:|blob:|[a-z][a-z0-9+.-]*://)", path, re.I):
                path = ""
            notices[uid] = dict(uid=uid, label=_clean(entry.get("label"))[:256], path=path)
    return list(notices.values())[-MAX_SHOT_IMAGES:]


def _dismissed_shot_image_links(entries):
    if not isinstance(entries, list):
        return []
    uids = dict.fromkeys(uid for value in entries if isinstance(value, str) and (uid := value.strip()[:512]))
    return list(uids)[-MAX_SHOT_IMAGES * 4:]


def _dismiss_shot_image_links(shot, uids):
    notices = shot.get("image_link_notices", [])
    removed = [notice["uid"] for notice in notices if notice["uid"] in uids]
    if removed:
        shot.pop("image_link_notices")
        shot["dismissed_image_link_uids"] = _dismissed_shot_image_links(
            [*shot.get("dismissed_image_link_uids", []), *removed],
        )
        shot["image_link_notices"] = [notice for notice in notices if notice["uid"] not in uids]
    return bool(removed)


def _retain_shot_image_link_history(row, previous):
    proposed = row.pop("image_link_notices", None)
    row.pop("dismissed_image_link_uids", None)
    if previous is None:
        return
    if "dismissed_image_link_uids" in previous:
        row["dismissed_image_link_uids"] = previous["dismissed_image_link_uids"]
    if "image_link_notices" in previous:
        notices = previous["image_link_notices"]
        row["image_link_notices"] = notices
        if isinstance(proposed, list) and _non_negative_int(row.get("revision")) > previous["revision"]:
            retained = {notice["uid"] for notice in _shot_link_notices(proposed)}
            _dismiss_shot_image_links(row, {notice["uid"] for notice in notices} - retained)


def _normalize_shot_routing(
    value: Any,
    ordered_selected_source_uids: Sequence[str],
) -> Dict[str, Any]:
    """Normalize compact, serializable per-shot membership only.

    Media is deliberately excluded from widget state.  A legacy workflow gets
    one Shot 1 containing its first 30 selected assets, so existing selection
    behavior remains useful without migration UI.
    """
    raw = value if isinstance(value, dict) else {}
    master = list(dict.fromkeys(
        _clean(item) for item in ordered_selected_source_uids if _clean(item)
    ))
    master_set = set(master)
    publisher_instance_uuid = _uuid_text(raw.get("publisher_instance_uuid"))
    channel_uuid = _uuid_text(raw.get("channel_uuid"))
    seen_shot_uuids: set[str] = set()
    shots: List[Dict[str, Any]] = []
    compacted = False
    raw_shots = raw.get("shots")
    for item in (
        raw_shots[:MAX_SHOTS] if isinstance(raw_shots, list) else []
    ):
        if not isinstance(item, dict):
            continue
        shot_uuid = _uuid_text(item.get("shot_uuid"))
        if not shot_uuid or shot_uuid in seen_shot_uuids:
            shot_uuid = _new_uuid_text()
        seen_shot_uuids.add(shot_uuid)
        selected_source_uids: List[str] = []
        for raw_uid in (
            item.get("selected_source_uids")
            if isinstance(item.get("selected_source_uids"), list)
            else []
        ):
            source_uid = _clean(raw_uid)
            if (
                source_uid
                and source_uid in master_set
                and source_uid not in selected_source_uids
            ):
                selected_source_uids.append(source_uid)
            if len(selected_source_uids) >= MAX_SHOT_IMAGES:
                break
        number = len(shots) + 1
        previous_number = _non_negative_int(item.get("number")) or number
        previous_name = _clean(item.get("name"))[:128]
        name_is_custom = item.get("name_is_custom")
        if not isinstance(name_is_custom, bool):
            name_is_custom = bool(
                previous_name and previous_name != f"Shot {previous_number}"
            )
        reindexed = previous_number != number
        compacted = compacted or reindexed
        name = (
            (previous_name or f"Shot {number}")
            if name_is_custom
            else f"Shot {number}"
        )
        revision = max(0, _non_negative_int(item.get("revision")))
        if reindexed:
            revision += 1
        metadata_sha256 = _clean(item.get("metadata_sha256")).casefold()
        media_sha256 = _clean(item.get("media_sha256")).casefold()
        if not re.fullmatch(r"[0-9a-f]{64}", metadata_sha256):
            metadata_sha256 = ""
        if not re.fullmatch(r"[0-9a-f]{64}", media_sha256):
            media_sha256 = ""
        dismissed = _dismissed_shot_image_links(item.get("dismissed_image_link_uids"))
        notices = [notice for notice in _shot_link_notices(item.get("image_link_notices"))
                   if notice["uid"] not in dismissed]
        shots.append(
            {
                "shot_uuid": shot_uuid,
                "number": number,
                "name": name,
                "name_is_custom": name_is_custom,
                "revision": revision,
                "selected_source_uids": selected_source_uids,
                "media_count": min(
                    len(selected_source_uids),
                    _non_negative_int(item.get("media_count")),
                ),
                "metadata_sha256": metadata_sha256,
                "media_sha256": media_sha256,
                # Match the append order in _retain_shot_image_link_history so
                # the SDK echo can reuse the already normalized asset catalog.
                **({"dismissed_image_link_uids": dismissed} if dismissed else {}),
                **({"image_link_notices": notices}
                   if "image_link_notices" in item else {}),
            }
        )
    if not shots:
        shots = [
            {
                "shot_uuid": _new_uuid_text(),
                "number": 1,
                "name": "Shot 1",
                "name_is_custom": False,
                "revision": 1 if master else 0,
                "selected_source_uids": master[:MAX_SHOT_IMAGES],
                "media_count": 0,
                "metadata_sha256": "",
                "media_sha256": "",
            }
        ]
    active_shot_uuid = _uuid_text(raw.get("active_shot_uuid"))
    if active_shot_uuid not in {item["shot_uuid"] for item in shots}:
        active_shot_uuid = shots[0]["shot_uuid"]
    return {
        "schema": SHOT_ROUTING_SCHEMA,
        "version": SHOT_ROUTING_VERSION,
        "publisher_instance_uuid": publisher_instance_uuid or _new_uuid_text(),
        "channel_uuid": channel_uuid or _new_uuid_text(),
        "generation": (
            max(1, _non_negative_int(raw.get("generation")) or 1)
            + (1 if compacted else 0)
        ),
        "active_shot_uuid": active_shot_uuid,
        "expanded": bool(raw.get("expanded", False)),
        "shots": shots,
    }


def _catalog_read_view(node: Any) -> Dict[str, Any]:
    """Read catalog/routing facts only for an exact committed echo.

    Do not mutate this view or use it for transient CGT notices. A detached
    owner, a changed native value or a pending setter needs its live state.
    """
    # Native getters and status publication can re-enter the node. Read
    # the raw value first and match a single completed publication, never
    # the authority from one assignment and the JSON from another.
    raw = _get_parameter_raw(node, WIDGET_STATE_PARAMETER)
    state = _committed_catalog_state(node, raw)
    return state if state is not None else node._current_state()


def _committed_catalog_state(node: Any, raw: Any) -> Dict[str, Any] | None:
    """Borrow the exact normalized catalog for read-only use, never a pending edit."""
    baseline = getattr(node, "_hmb_catalog_read_baseline", None)
    if baseline is not None and isinstance(raw, str) and raw:
        accepted, state, _ = baseline
        if (raw == accepted
                and accepted is getattr(node, "_hmb_last_accepted_widget_state", None)
                and raw == getattr(node, "_hmb_normalized_widget_json", None)
                and state is getattr(node, "_hmb_catalog_search_authority", None)):
            return state
    return None


def _shot_routing_catalog_identity(
    state: Any,
    *,
    normalized: bool = False,
) -> str:
    """Hash every ImageAsset fact that can change a routing pass.

    ``active_shot_uuid`` is intentionally not part of the public compact
    catalog, but it is part of the ImageAsset subscription used by the central
    router.  Including it in this private scheduling identity ensures that a
    pure Shot selection change cannot be mistaken for a presentation-only
    echo and skipped before the router sees the new subscription.
    """

    normalized_state = state if normalized else _normalize_state(state)
    routing = normalized_state["shot_routing"]
    return _sha256_canonical(
        {
            "publisher_instance_uuid": routing["publisher_instance_uuid"],
            "channel_uuid": routing["channel_uuid"],
            "generation": routing["generation"],
            "active_shot_uuid": routing["active_shot_uuid"],
            "shots": [
                {
                    "shot_uuid": shot["shot_uuid"],
                    "number": shot["number"],
                    "name": shot["name"],
                    "revision": shot["revision"],
                }
                for shot in routing["shots"]
            ],
        }
    )


def _manual_shot_name_changes(previous: dict, current: dict, *, hierarchy_edit: bool) -> tuple[str, ...]:
    """Only authored names count. Grouping and detaching also change display names."""
    old, new = previous.get("shot_routing") or {}, current["shot_routing"]
    if (any(old.get(k) != new[k] for k in ("publisher_instance_uuid", "channel_uuid"))
            or new["generation"] <= old.get("generation", 0)
            or current[UI_EDIT_REVISION_KEY] <= previous.get(UI_EDIT_REVISION_KEY, 0)):
        return ()
    before = {m["gp_shot_uuid"]: m["source_name"] for m in (previous.get("shot_hierarchy") or {}).get("members", ())}
    members = (current.get("shot_hierarchy") or {}).get("members", ())
    if hierarchy_edit:
        return tuple(m["gp_shot_uuid"] for m in members if m["origin"] == "manual" and m["parent_id"] is None
                     and before.get(m["gp_shot_uuid"]) != m["source_name"])
    bound = set(before) | {m["gp_shot_uuid"] for m in members}
    prior = {s["shot_uuid"]: s for s in old.get("shots", ())}
    return tuple(s["shot_uuid"] for s in new["shots"] if s["name_is_custom"]
                 and s["shot_uuid"] not in bound and s["shot_uuid"] in prior
                 and s["name"] != prior[s["shot_uuid"]]["name"]
                 and s["revision"] > prior[s["shot_uuid"]]["revision"])


def _authored_picker_sources(state: dict) -> dict[str, str]:
    """A representative's own source survives grouping and display-label changes."""
    members = {m["gp_shot_uuid"]: m for m in (state.get("shot_hierarchy") or {}).get("members", ())}
    result = {}
    for row in (state.get("shot_routing") or {}).get("shots", ()):
        uid = row["shot_uuid"]
        member = members.get(uid)
        if not member and not row.get("name_is_custom"):
            continue  # First naming must preserve a scene already chosen by hand.
        result[uid] = _hmb_shot_routing.picker_source_name(
            member["source_name"] if member else row["name"], typed=not member or member["origin"] == "manual")
    return result


def _picker_shot_structure(state: dict) -> tuple:
    """Exclude image selections, transient catalog revisions and other non-shot edits."""
    routing = state.get("shot_routing") or {}
    return (state.get("project_id"), _hmb_shot_routing.hierarchy_project_key(state),
            routing.get("publisher_instance_uuid"), routing.get("channel_uuid"), routing.get("active_shot_uuid"),
            tuple((row.get("shot_uuid"), row.get("number"), row.get("name"), row.get("name_is_custom"))
                  for row in routing.get("shots", ())), state.get("shot_hierarchy") or {})


class _PickerReadBusy(ValueError):
    """A live Picker owns the current shot roster until its READ finishes."""


def _normalize_asset_refresh_review(value: Any) -> Dict[str, Any]:
    """Presentation only: cleanup authority is never restored from widget JSON."""
    source = _parse_mapping(value)
    token = _clean(source.get("request_id"))[:128]
    if not token:
        return {}
    result = {
        "request_id": token,
        "project_root": _clean(source.get("project_root")).replace("\\", "/"),
        "project_id": _clean(source.get("project_id"))[:256],
        "status": _clean(source.get("status")) if source.get("status") in (
            "review", "cleaned", "error"
        ) else "review",
        "safe_to_clean": source.get("safe_to_clean") is True,
        "error": _clean(source.get("error"))[:4096],
        "backup_path": _clean(source.get("backup_path"))[:4096],
        "folders": [],
    }
    for key in ("registered_count", "file_count", "missing_count",
                "unregistered_count", "cleaned_count"):
        result[key] = _non_negative_int(source.get(key))
    for key in ("missing_paths", "unregistered_paths"):
        values = source.get(key)
        result[key] = [
            _clean(item)[:4096] for item in values if isinstance(item, str) and _clean(item)
        ][:MAX_ASSETS] if isinstance(values, list) else []
    for folder in (source.get("folders", []) if isinstance(source.get("folders"), list) else [])[:129]:
        if not isinstance(folder, dict):
            continue
        result["folders"].append({
            "label": _clean(folder.get("label"))[:128],
            "project_root": _clean(folder.get("project_root"))[:4096],
            "error": _clean(folder.get("error"))[:4096],
            "backup_path": _clean(folder.get("backup_path"))[:4096],
            **{key: _non_negative_int(folder.get(key)) for key in (
                "registered_count", "file_count", "missing_count", "unregistered_count", "cleaned_count")},
        })
    return result


def _summarize_asset_refresh_folders(folders: list[dict[str, Any]]) -> Dict[str, Any]:
    """Keep per-directory proofs private and report paths with their folder names."""
    summary = dict(folders=folders, safe_to_clean=any(folder.get("safe_to_clean") for folder in folders),
                   backup_path=next((folder["backup_path"] for folder in folders if folder.get("backup_path")), ""))
    for key in ("registered_count", "file_count", "missing_count", "unregistered_count", "cleaned_count"):
        summary[key] = sum(_non_negative_int(folder.get(key)) for folder in folders)
    for key in ("missing_paths", "unregistered_paths"):
        summary[key] = [path if folder["site_id"] == "hq" else f"{folder['label']} / {path}"
                        for folder in folders for path in folder.get(key, [])]
    summary["error"] = "\n".join(f"{folder['label']}: {message}" for folder in folders
        for message in (folder.get("error"), folder.get("backup_warning")) if message)
    return summary


def _normalize_cgt_work_start_notice(value: Any) -> Dict[str, Any]:
    source = _parse_mapping(value)
    if (source.get("schema") != "hmb-cgt-work-start-notice-v1"
            or source.get("status") not in {"queued", "running", "completed", "partial", "failed", "unknown"}
            or re.fullmatch(r"[a-zA-Z0-9_.:-]{1,128}", _clean(source.get("request_id"))) is None):
        return {}
    result = {"schema": "hmb-cgt-work-start-notice-v1", "status": source["status"],
              "request_id": source["request_id"]}
    for name in ("updated_count", "already_work_count", "skipped_count", "failed_count"):
        result[name] = min(5, _non_negative_int(source.get(name)))
    return result


def _default_state() -> Dict[str, Any]:
    state = {
        "schema": STATE_SCHEMA,
        "version": STATE_VERSION,
        WIDGET_RUNTIME_LEASE_KEY: "",
        "edit_transport_schema": IMAGE_ASSET_EDIT_SCHEMA,
        "catalog_root": str(DEFAULT_PROJECTS_ROOT).replace("\\", "/"),
        "projects": [],
        "project_root": "",
        "project_id": "",
        "project_uid": "",
        "project_cache_uid": "",
        "manifest_signature": "",
        "folder_signature": "",
        "taxonomy": _taxonomy_payload(),
        "folders": [],
        "assets": [],
        "tree": _build_asset_tree("", "", [], []),
        "root_edit_enabled": False,
        "selected_folder_path": "",
        "expanded_folders": ["$root", "$default"],
        "selected_main_type": "",
        "selected_sub_type": "",
        "selected_source_view": "project",
        "my_upload_only": False,
        "search": "",
        "language": "ko",
        "asset_view_mode": "image",
        UI_EDIT_REVISION_KEY: 0,
        "scan_revision": 0,
        "refresh_revision": 0,
        "scan_busy": False,
        "scan_delayed": False,
        "scan_request_id": "",
        "thumbnail_request": {},
        "thumbnail_result": {},
        "thumbnail_revision": 0,
        "thumbnail_busy": False,
        "asset_registration_request": {},
        "asset_registration_result": {},
        "asset_refresh_review": {},
        "cgt_work_start_notice": {},
        "asset_cleanup_request": {},
        "disconnect_import_uid": "",
        "warnings": [],
        "error": "",
        "status": {
            "asset_count": 0,
            "selected_count": 0,
        },
    }
    state["shot_routing"] = _normalize_shot_routing({}, [])
    state["shot_hierarchy"] = {}
    state["image_bash_workspace"] = {}
    state["image_bash_active"] = False
    state["image_bash_workspace_request"] = {}
    return state


def _cgt_path_restore_candidate(state: Dict[str, Any]) -> tuple[str, str, Dict[str, Any]] | None:
    """Find a recognized path move. Saved catalog data supplies no authority."""
    current = _hmb_shot_routing.hierarchy_project_key(state)
    project_root = _clean(state.get("project_root"))
    authored_project = _clean(state.get("project_id"))
    if not project_root or not authored_project:
        return None
    try:
        binding = _hmb_shot_routing.validate_shot_hierarchy_routing(
            state.get("shot_hierarchy"), state["shot_routing"],
        )
        if (not binding.get("cgt_scope") or not binding.get("cgt_account_id")
                or binding["project_identity"] == current):
            return None
        moved_root = _relocate_image_project_path(binding["project_identity"])
        selected_root = _relocate_image_project_path(project_root)
        if (_hmb_shot_routing.hierarchy_project_key({"project_root": moved_root})
                != _hmb_shot_routing.hierarchy_project_key({"project_root": selected_root})):
            return None
        project_id = project_from_asset_payload({"project_id": authored_project,
            "project_root": project_root}, default_legacy=False)["project_id"]
        if authored_project.casefold() != project_id:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    return current, project_id, binding


def _normalize_state(value: Any) -> Dict[str, Any]:
    source = _parse_mapping(value)
    state = _default_state()
    catalog_root = (
        _project_root_text(source.get("catalog_root")).replace("\\", "/")
        or str(DEFAULT_PROJECTS_ROOT).replace("\\", "/")
    )
    projects = _normalize_project_catalog(source.get("projects"))
    project_root = _project_root_text(source.get("project_root")).replace("\\", "/")
    project_id = _clean(source.get("project_id"))
    project_uid = _clean(source.get("project_uid"))
    project_cache_uid = _clean(source.get("project_cache_uid"))
    assets: List[Dict[str, Any]] = []
    seen_library_ids: set[str] = set()
    raw_assets = source.get("assets")
    if isinstance(raw_assets, list):
        for raw in raw_assets[:MAX_ASSETS]:
            asset = _normalize_asset(raw)
            if asset is None:
                continue
            if asset["asset_library_id"] in seen_library_ids:
                continue
            seen_library_ids.add(asset["asset_library_id"])
            assets.append(asset)
    seen_asset_ids: set[tuple[str, str, str]] = set()
    for asset in assets:
        asset_identity = (asset["source_kind"], _site_location(asset["relative_path"])[0], asset["asset_id"])
        if asset_identity in seen_asset_ids:
            asset["selected"] = False
        seen_asset_ids.add(asset_identity)
    _compact_selection_order(assets)
    ordered_selected_source_uids = [
        _clean(asset.get("source_uid"))
        for asset in sorted(
            (asset for asset in assets if bool(asset.get("selected"))),
            key=lambda asset: _non_negative_int(asset.get("selection_order")),
        )
        if _clean(asset.get("source_uid"))
    ]
    folders = _normalize_folder_paths(source.get("folders"), assets)
    selected_folder_path = (
        _clean(source.get("selected_folder_path")).replace("\\", "/").strip("/")
    )
    if selected_folder_path not in folders:
        selected_folder_path = ""
    expanded_folders: List[str] = []
    raw_expanded = source.get("expanded_folders")
    if isinstance(raw_expanded, list):
        for raw in raw_expanded:
            folder = _clean(raw).replace("\\", "/").strip("/")
            if folder in {"$root", "$default"} or folder in folders:
                if folder not in expanded_folders:
                    expanded_folders.append(folder)
    if not isinstance(raw_expanded, list) and project_root:
        expanded_folders = ["$root", "$default"]
    selected_main_type = _clean(source.get("selected_main_type"))
    selected_sub_type = _clean(source.get("selected_sub_type"))
    if selected_main_type == IMAGE_MAIN_TYPE_UNCLASSIFIED:
        selected_main_type = ""
    if selected_main_type not in IMAGE_MAIN_TYPE_CHOICES:
        selected_main_type = ""
    if (
        selected_sub_type
        and selected_sub_type
        not in image_sub_type_choices_for_main_type(selected_main_type)
    ):
        selected_sub_type = ""
    selected_source_view = _image_asset_source_view(source.get("selected_source_view"))
    if selected_source_view == "owned":
        selected_source_view = "project"
    try:
        scan_revision = max(0, int(source.get("scan_revision") or 0))
    except Exception:
        scan_revision = 0
    try:
        refresh_revision = max(0, int(source.get("refresh_revision") or 0))
    except Exception:
        refresh_revision = 0
    try:
        ui_edit_revision = int(source.get(UI_EDIT_REVISION_KEY) or 0)
    except Exception:
        ui_edit_revision = 0
    ui_edit_revision = max(
        0,
        min(MAX_UI_EDIT_REVISION, ui_edit_revision),
    )
    warnings = source.get("warnings")
    if not isinstance(warnings, list):
        warnings = []
    state.update(
        {
            WIDGET_RUNTIME_LEASE_KEY: _uuid_text(source.get(WIDGET_RUNTIME_LEASE_KEY)),
            "catalog_root": catalog_root,
            "projects": projects,
            "project_root": project_root,
            "project_id": project_id,
            "project_display_name": project_display_name(project_id),
            "project_uid": project_uid,
            "project_cache_uid": project_cache_uid,
            "manifest_signature": _clean(source.get("manifest_signature"))[:128],
            "folder_signature": _clean(source.get("folder_signature"))[:128],
            "folders": folders,
            "assets": assets,
            "site_selection_memory": _normalize_site_selection_memory(source.get("site_selection_memory")),
            "shot_routing": _normalize_shot_routing(
                source.get("shot_routing"),
                ordered_selected_source_uids,
            ),
            "tree": _build_asset_tree(project_root, project_id, folders, assets, normalized_folders=True),
            "root_edit_enabled": bool(source.get("root_edit_enabled", False)),
            "selected_folder_path": selected_folder_path,
            "expanded_folders": expanded_folders,
            "selected_main_type": selected_main_type,
            "selected_sub_type": selected_sub_type,
            "selected_source_view": selected_source_view,
            "my_upload_only": source.get("my_upload_only") is True,
            "search": _clean(source.get("search"))[:256],
            "language": "ko",
            "asset_view_mode": (
                "detail"
                if _clean(source.get("asset_view_mode")).casefold() == "detail"
                else "image"
            ),
            UI_EDIT_REVISION_KEY: ui_edit_revision,
            "scan_revision": scan_revision,
            "refresh_revision": refresh_revision,
            **({"refresh_folder": selected_folder_path}
               if selected_folder_path and source.get("refresh_folder") == selected_folder_path else {}),
            "scan_busy": bool(source.get("scan_busy", False)),
            "scan_delayed": bool(source.get("scan_busy") and source.get("scan_delayed")),
            "scan_request_id": _clean(source.get("scan_request_id"))[:128],
            "thumbnail_request": _normalize_thumbnail_request(
                source.get("thumbnail_request")
            ),
            "thumbnail_result": _normalize_thumbnail_result(
                source.get("thumbnail_result")
            ),
            "thumbnail_revision": _non_negative_int(
                source.get("thumbnail_revision")
            ),
            "thumbnail_busy": bool(source.get("thumbnail_busy", False)),
            "asset_registration_request": _normalize_asset_registration_request(
                source.get("asset_registration_request")
            ),
            "asset_registration_result": _normalize_asset_registration_result(
                source.get("asset_registration_result")
            ),
            "site_settings": _parse_mapping(source.get("site_settings")),
            "site_profiles": _parse_mapping(source.get("site_profiles")),
            "site_catalog_revision": _clean(source.get("site_catalog_revision")),
            "site_settings_result": _parse_mapping(source.get("site_settings_result")),
            "site_picker_draft": _parse_mapping(source.get("site_picker_draft")),
            "site_settings_request": _parse_mapping(source.get("site_settings_request")),
            "asset_refresh_review": _normalize_asset_refresh_review(
                source.get("asset_refresh_review")
            ),
            "asset_cleanup_request": {
                "request_id": _clean(
                    _parse_mapping(source.get("asset_cleanup_request")).get("request_id")
                )[:128]
            } if _clean(_parse_mapping(source.get("asset_cleanup_request")).get("request_id")) else {},
            "disconnect_import_uid": _normalize_disconnect_import_uid(
                source.get("disconnect_import_uid")
            ),
            "warnings": [_clean(item) for item in warnings if _clean(item)][:100],
            "error": _clean(source.get("error")),
            "status": {
                "asset_count": len(assets),
                "selected_count": sum(
                    1 for asset in assets if bool(asset.get("selected"))
                ),
                "project_asset_count": sum(
                    1 for asset in assets if asset.get("source_kind") == "project"
                ),
                "user_asset_count": sum(
                    1 for asset in assets if asset.get("source_kind") == "user"
                ),
                "registered_asset_count": sum(
                    1
                    for asset in assets
                    if asset.get("source_kind") == "project"
                    and bool(asset.get("registered"))
                ),
                "unregistered_asset_count": sum(
                    1
                    for asset in assets
                    if asset.get("source_kind") == "project"
                    and not bool(asset.get("registered"))
                ),
            },
        }
    )
    state["shot_hierarchy"] = _hmb_shot_routing.validate_shot_hierarchy_routing(
        source.get("shot_hierarchy"), state["shot_routing"]
    )
    state["cgt_work_start_notice"] = _normalize_cgt_work_start_notice(source.get("cgt_work_start_notice"))
    state["image_bash_workspace"] = _normalize_image_bash_workspace(source.get("image_bash_workspace"),
        state["shot_routing"]["channel_uuid"])
    state["image_bash_active"] = source.get("image_bash_active") is True
    state["image_bash_workspace_request"] = _normalize_image_bash_workspace_request(source.get("image_bash_workspace_request"))
    binding = state["shot_hierarchy"]
    if binding.get("cgt_account_id"):
        saved_root = source.get("project_root")
        current = _hmb_shot_routing.hierarchy_project_key(state)
        if isinstance(saved_root, str) and saved_root and binding["project_identity"] == current:
            saved_key = _hmb_shot_routing.hierarchy_project_key({"project_root": saved_root})
            if saved_key != current and _hmb_shot_routing.hierarchy_project_key({
                    "project_root": _project_root_text(saved_root)}) == current:
                # Older widgets could relabel the binding before the saved
                # catalog path moved. Retain that remaining migration evidence.
                binding["project_identity"] = saved_key
    if binding and binding["project_identity"] and not binding.get("cgt_account_id"):
        previous_identity = binding["project_identity"]
        previous_key = _hmb_shot_routing.hierarchy_project_key({"project_root": previous_identity})
        canonical_identity = _relocate_image_project_path(previous_identity).replace("\\", "/").rstrip("/").lower()
        if (canonical_identity != previous_key
                and canonical_identity == _hmb_shot_routing.hierarchy_project_key(state)):
            # A retired address of this same project is metadata, not a new
            # binding. Preserve its IDs, revision, CGT scope and membership.
            binding["project_identity"] = canonical_identity
    if (binding and not binding["project_identity"]
            and _hmb_shot_routing.hierarchy_project_key(state)
            and all(row["origin"] == "manual" for row in binding["members"])):
        # Locally named Shots may be added before selecting a project. Adopt
        # only that previously empty scope on the first project selection;
        # never relabel an authenticated CGT or another project's binding.
        # Slot UUIDs, selected media, authored names and downstream results
        # remain untouched by this metadata-only transition.
        binding["project_identity"] = _hmb_shot_routing.hierarchy_project_key(state)
        binding["revision"] = min((1 << 53) - 1, binding["revision"] + 1)
    return state


_IMAGE_ASSET_RESET_DURABLE_FIELDS = (
    "catalog_root",
    "projects",
    "project_root",
    "project_id",
    "project_uid",
    "project_cache_uid",
    "manifest_signature",
    "folder_signature",
    "folders",
    "assets",
    "shot_hierarchy",
    "image_bash_workspace",
)


def _reset_image_asset_state_preserving_shot_media(value: Any) -> Dict[str, Any]:
    """Reset transient UI/work state while retaining the Shot image library.

    Griptape implements Reset Node by constructing a temporary replacement and
    retiring the old object.  The replacement must start with no scan, request,
    registration, error, filter, or layout draft, but the selected asset rows
    and their per-Shot membership are workflow data rather than authoring
    scratch state.  Preserve those fields as one normalized snapshot so order,
    selection and active Shot cannot drift during the replacement transaction.
    """

    source = _normalize_state(value)
    reset = _default_state()
    for field in _IMAGE_ASSET_RESET_DURABLE_FIELDS:
        reset[field] = copy.deepcopy(source.get(field))
    ordered_selected_source_uids = [
        _clean(asset.get("source_uid"))
        for asset in sorted(
            (
                asset
                for asset in source.get("assets", [])
                if isinstance(asset, dict) and bool(asset.get("selected"))
            ),
            key=lambda asset: _non_negative_int(
                asset.get("selection_order")
            ),
        )
        if _clean(asset.get("source_uid"))
    ]
    source_routing = source.get("shot_routing")
    source_routing = source_routing if isinstance(source_routing, dict) else {}
    source_shots = [
        item
        for item in source_routing.get("shots", [])
        if isinstance(item, dict)
    ][:MAX_SHOTS]
    source_active_uuid = _uuid_text(source_routing.get("active_shot_uuid"))
    replacement_shots: List[Dict[str, Any]] = []
    for index, shot in enumerate(source_shots, start=1):
        replacement_shots.append(
            {
                # Channel and Shot UUIDs are durable workflow addresses used
                # by downstream Shot participants. Reset changes the publisher
                # runtime, not the content address of an existing Shot.
                "shot_uuid": _uuid_text(shot.get("shot_uuid")),
                "number": index,
                "name": _clean(shot.get("name"))[:128] or f"Shot {index}",
                "name_is_custom": bool(shot.get("name_is_custom")),
                "revision": _non_negative_int(shot.get("revision")) + 1,
                "selected_source_uids": copy.deepcopy(
                    shot.get("selected_source_uids")
                    if isinstance(shot.get("selected_source_uids"), list)
                    else []
                ),
                "dismissed_image_link_uids": list(shot.get("dismissed_image_link_uids", [])),
                # Media hashes are derived again by the new publisher runtime;
                # no previous process cache is authority after Reset.
                "media_count": 0,
                "metadata_sha256": "",
                "media_sha256": "",
            }
        )
    replacement_routing = {
        "publisher_instance_uuid": _new_uuid_text(),
        "channel_uuid": _uuid_text(source_routing.get("channel_uuid")),
        "generation": 1,
        "active_shot_uuid": source_active_uuid,
        "expanded": False,
        "shots": replacement_shots,
    }
    reset["shot_routing"] = _normalize_shot_routing(
        replacement_routing,
        ordered_selected_source_uids,
    )
    # Monotonic revisions reject any browser echo queued for the retired
    # object without treating Reset itself as a filesystem refresh request.
    reset["scan_revision"] = _non_negative_int(source.get("scan_revision")) + 1
    reset["refresh_revision"] = _non_negative_int(
        source.get("refresh_revision")
    )
    reset[UI_EDIT_REVISION_KEY] = min(
        MAX_UI_EDIT_REVISION,
        _non_negative_int(source.get(UI_EDIT_REVISION_KEY)) + 1,
    )
    return _normalize_state(reset)


def _normalize_site_selection_memory(value):
    """Workflow-only bookmarks. A bookmark cannot grant file access."""
    if not isinstance(value, dict):
        return {}
    result = {}
    for uid, entry in value.items():
        if (not isinstance(uid, str) or not re.fullmatch(r"project:[a-f0-9]{24}", uid)
                or not isinstance(entry, dict) or not re.fullmatch(r"site-[a-f0-9]{32}", _clean(entry.get("site")))):
            continue
        ranks = entry.get("shots")
        ranks = {_uuid_text(k): min(MAX_SHOT_IMAGES, _non_negative_int(v)) for k, v in ranks.items()
                 if _uuid_text(k) and _non_negative_int(v)} if isinstance(ranks, dict) else {}
        result[uid] = {"site": entry["site"], "rank": min(MAX_SELECTED_IMAGES, max(1, _non_negative_int(entry.get("rank")))),
                       "shots": dict(list(ranks.items())[:MAX_SHOTS])}
        if len(result) >= MAX_ASSETS:
            break
    return result


def _retire_shot_image_links(state, removed):
    """Retain the old label and path outside the playable Shot membership."""
    if removed:
        state["shot_routing"] = copy.deepcopy(state["shot_routing"])
        for shot in state["shot_routing"]["shots"]:
            members = shot["selected_source_uids"]
            lost = [dict(uid=uid, label=removed[uid].get("image_name"), path=removed[uid].get("path"))
                    for uid in members if uid in removed]
            if lost:
                # A verified removal from live membership starts a new notice
                # even if an earlier loss of this same source was dismissed.
                retired_uids = {notice["uid"] for notice in lost}
                if "dismissed_image_link_uids" in shot:
                    shot["dismissed_image_link_uids"] = [
                        uid for uid in shot["dismissed_image_link_uids"] if uid not in retired_uids
                    ]
                shot["image_link_notices"] = _shot_link_notices([*shot.get("image_link_notices", []), *lost])
                shot["selected_source_uids"] = [uid for uid in members if uid not in removed]
                shot["revision"] += 1
                state["shot_routing"]["generation"] += 1


def _restore_site_selection(state, previous, same_project):
    memory = _normalize_site_selection_memory(previous.get("site_selection_memory")) if same_project else {}
    state["site_selection_memory"] = memory
    if not same_project:
        return
    indexed = {a["source_uid"]: a for a in state["assets"]}
    routing = previous.get("shot_routing") or {}
    # Only a disconnected folder generates bookmarks. Removal of a registered
    # image inside a connected folder still follows the normal removal rules.
    active_sites = {f[5:] for f in state.get("folders", []) if f.startswith("site:") and "/" not in f}
    removed = {}
    for asset in previous.get("assets", []):
        if asset.get("source_kind") != "project" or not asset.get("selected"):
            continue
        site = _site_location(asset.get("relative_path"))[0]
        uid = asset["source_uid"]
        if site == "hq" or site in active_sites:
            current = indexed.get(uid)
            if asset.get("registered") and not (current and current.get("registered")) and not state.get("warnings"):
                removed[uid] = asset
                if current:
                    current.update(selected=False, selection_order=0)
            continue
        if uid in indexed:
            continue
        memory[uid] = {"site": site, "rank": asset["selection_order"], "shots": {
            shot["shot_uuid"]: shot["selected_source_uids"].index(uid) + 1 for shot in routing.get("shots", [])
            if uid in shot.get("selected_source_uids", [])}}
    _retire_shot_image_links(state, removed)
    if not memory:
        return
    ordered = sorted((a for a in state["assets"] if a.get("selected")), key=lambda a: a["selection_order"])
    restored = {}
    for uid, entry in sorted(memory.items(), key=lambda item: item[1]["rank"]):
        row = indexed.get(uid)
        if (not row or not row.get("registered") or row.get("connected") is False
                or _site_location(row.get("relative_path"))[0] != entry["site"]):
            continue
        if row not in ordered:
            if len(ordered) >= MAX_SELECTED_IMAGES:
                continue
            ordered.insert(entry["rank"] - 1, row)
        restored[uid] = entry
    if not restored:
        return
    for rank, row in enumerate(ordered, 1):
        row.update(selected=True, selection_order=rank)
    state["shot_routing"] = copy.deepcopy(state.get("shot_routing") or {})
    for shot in state["shot_routing"].get("shots", []):
        members = shot["selected_source_uids"]
        positions = [(item["shots"][shot["shot_uuid"]], uid) for uid, item in restored.items()
                     if shot["shot_uuid"] in item["shots"] and uid not in members]
        for rank, uid in sorted(positions):
            if len(members) < MAX_SHOT_IMAGES:
                members.insert(rank - 1, uid)
    for uid in restored:
        del memory[uid]


def _same_image_catalog(scan: Dict[str, Any], previous_state: Dict[str, Any]) -> bool:
    scan_cache_uid = _clean(scan.get("project_cache_uid"))
    previous_cache_uid = _clean(previous_state.get("project_cache_uid"))
    same_project = bool(
        scan_cache_uid
        and previous_cache_uid
        and scan_cache_uid == previous_cache_uid
    )
    if not previous_cache_uid:
        same_project = bool(
            _clean(scan.get("project_uid"))
            and _clean(scan.get("project_uid"))
            == _clean(previous_state.get("project_uid"))
            and _clean(scan.get("project_root")).replace("\\", "/").casefold()
            == _clean(previous_state.get("project_root"))
            .replace("\\", "/")
            .casefold()
        )
    return same_project


def _catalog_conflicts_with_saved_selection(scan: Dict[str, Any], state: Dict[str, Any]) -> bool:
    if not _same_image_catalog(scan, state):
        return False
    registered = {row["source_uid"] for row in scan["assets"] if row.get("registered")}
    return any(row.get("selected") and row.get("registered") and row.get("source_kind") == "project"
               and row["source_uid"] not in registered for row in state["assets"])


def _merge_scan_with_state(
    scan: Dict[str, Any],
    previous_state: Dict[str, Any],
) -> Dict[str, Any]:
    same_project = _same_image_catalog(scan, previous_state)
    previous_assets = {
        _clean(asset.get("asset_library_id")): asset
        for asset in previous_state.get("assets", [])
        if same_project
        and isinstance(asset, dict)
        and _clean(asset.get("asset_library_id"))
    }
    assets: List[Dict[str, Any]] = []
    for scanned in scan.get("assets", []):
        asset = dict(scanned)
        previous = previous_assets.get(asset["asset_library_id"])
        if previous is not None:
            asset["selected"] = bool(previous.get("selected")) and (
                asset.get("source_kind") == "user"
                or bool(asset.get("registered"))
            )
            asset["selection_order"] = _non_negative_int(
                previous.get("selection_order")
            )
            if (
                _clean(asset.get("media_signature"))
                and _clean(asset.get("media_signature"))
                == _clean(previous.get("media_signature"))
                and _thumbnail_url_is_live(
                    previous.get("media_signature"),
                    previous.get("thumbnail_url"),
                )
            ):
                # A metadata refresh keeps already hydrated thumbnails only
                # while path+size+mtime still identify the same file.
                asset["thumbnail_url"] = _clean(previous.get("thumbnail_url"))
        assets.append(asset)
    assets.extend(
        dict(asset)
        for asset in previous_state.get("assets", [])
        if isinstance(asset, dict)
        and _clean(asset.get("source_kind")) == "user"
        and _non_negative_int(asset.get("import_index")) > 0
    )
    state = dict(previous_state)
    _suggest_registration_names(assets, writer=_parse_mapping(previous_state.get("site_settings")).get("write_site_id") or "hq")
    state.update(
        {
            "project_root": scan.get("project_root", ""),
            "project_id": scan.get("project_id", ""),
            "project_uid": scan.get("project_uid", ""),
            "project_cache_uid": scan.get("project_cache_uid", ""),
            "manifest_signature": scan.get("manifest_signature", ""),
            "folder_signature": scan.get("folder_signature", ""),
            "folders": scan.get("folders", []),
            "assets": assets,
            "warnings": scan.get("warnings", []),
            "error": "",
            "scan_revision": int(previous_state.get("scan_revision") or 0) + 1,
        }
    )
    _restore_site_selection(state, previous_state, same_project)
    return _normalize_state(state)


_ASYNC_SCAN_LIVE_STATE_FIELDS = (
    "image_bash_workspace",
    "image_bash_active",
    "root_edit_enabled",
    "selected_folder_path",
    "expanded_folders",
    "selected_main_type",
    "selected_sub_type",
    "selected_source_view",
    "my_upload_only",
    "search",
    "language",
    "asset_view_mode",
    UI_EDIT_REVISION_KEY,
    "refresh_revision",
    "thumbnail_request",
    "thumbnail_result",
    "thumbnail_revision",
    "thumbnail_busy",
    "shot_routing",
    "shot_hierarchy",
    "asset_registration_request",
    "asset_registration_result",
    "disconnect_import_uid",
)


_ASYNC_SCAN_USER_ASSET_FIELDS = (
    "asset_id",
    "image_name",
    "registered",
    "registration_revision",
    "registration_relative_path",
    "import_source_uid",
    "image_main_type",
    "image_sub_type",
    "source_type",
    "custom_source_type",
    "scope_candidate",
    "color_pick_candidates",
)


def _async_scan_asset_key(asset: Any) -> str:
    if not isinstance(asset, dict):
        return ""
    library_id = _clean(asset.get("asset_library_id"))
    if library_id:
        return f"library:{library_id}"
    source_uid = _clean(asset.get("source_uid"))
    return f"source:{source_uid}" if source_uid else ""


def _merge_async_scan_result_with_live_state(
    scan_result: Dict[str, Any],
    scan_base: Dict[str, Any],
    live_state: Dict[str, Any],
    *, normalized: bool = False,
) -> Dict[str, Any]:
    """Merge filesystem authority without rolling back in-flight UI edits.

    A scan owns catalog/project/filesystem facts.  Language, filters, Shot
    membership, selection, and explicit registration edits remain live while
    that scan is running, so its older captured snapshot cannot overwrite
    them when the generation completes.
    """

    scanned = dict(scan_result) if normalized else _normalize_state(scan_result)
    base = scan_base if normalized else _normalize_state(scan_base)
    live = live_state if normalized else _normalize_state(live_state)
    live_revision = live.get("site_catalog_revision")
    if (live_revision and scanned.get("site_catalog_revision") != live_revision and live.get("project_root")
            and live["project_root"] == scanned.get("project_root") and base.get("site_catalog_revision") != live_revision
            and live_revision == get_site_settings(live["project_root"])["revision"]):
        for field in ("assets","folders","manifest_signature","folder_signature","warnings","site_catalog_revision"):
            scanned[field] = live[field]
    merged = dict(scanned)
    for field in _ASYNC_SCAN_LIVE_STATE_FIELDS:
        value = live.get(field)
        if isinstance(value, dict):
            merged[field] = dict(value)
        elif isinstance(value, list):
            merged[field] = list(value)
        else:
            merged[field] = value

    base_assets = {
        _async_scan_asset_key(asset): asset
        for asset in base.get("assets", [])
        if _async_scan_asset_key(asset)
    }
    live_assets = {
        _async_scan_asset_key(asset): asset
        for asset in live.get("assets", [])
        if _async_scan_asset_key(asset)
    }
    assets: List[Dict[str, Any]] = []
    scanned_keys: set[str] = set()
    for raw_asset in scanned.get("assets", []):
        asset = dict(raw_asset)
        if (
            _clean(asset.get("source_kind")) == "user"
            and _non_negative_int(asset.get("import_index")) > 0
        ):
            # Worker state contains the IMAGE_IMPORT_IN snapshot captured when
            # the scan started. Rebuild that portion only from current live
            # state below so a disconnect cannot be resurrected.
            continue
        key = _async_scan_asset_key(asset)
        if key:
            scanned_keys.add(key)
        current = live_assets.get(key)
        baseline = base_assets.get(key)
        if current is not None:
            # Selection and Shot membership are interactive state, not
            # filesystem authority.  Always take their latest committed form.
            asset["selected"] = bool(current.get("selected"))
            asset["selection_order"] = _non_negative_int(
                current.get("selection_order")
            )
            # Registration can complete during a reload. Preserve only fields
            # that actually diverged from the scan's starting snapshot; an
            # unchanged field still accepts a newer manifest value.
            for field in _ASYNC_SCAN_USER_ASSET_FIELDS:
                if baseline is None or current.get(field) != baseline.get(field):
                    value = current.get(field)
                    asset[field] = list(value) if isinstance(value, list) else value
            if (
                _clean(asset.get("media_signature"))
                and _clean(asset.get("media_signature"))
                == _clean(current.get("media_signature"))
                and _thumbnail_url_is_live(
                    current.get("media_signature"),
                    current.get("thumbnail_url"),
                )
            ):
                # A thumbnail worker may finish while this catalog generation
                # is walking the project. Keep that newer presentation-only
                # field when the filesystem identity is still exact.
                asset["thumbnail_url"] = _clean(current.get("thumbnail_url"))
        assets.append(asset)

    # A new project row can commit while a scan is in flight. A row absent
    # from both the baseline and the old scan was never observed as removed.
    same_project = bool(scanned.get("project_cache_uid")) and scanned["project_cache_uid"] == live.get("project_cache_uid")
    if same_project and live.get("site_catalog_revision") == scanned.get("site_catalog_revision"):
        assets.extend(dict(row) for key, row in live_assets.items()
                      if key not in scanned_keys and key not in base_assets
                      and row.get("source_kind") == "project" and row.get("registered"))

    # IMAGE_IMPORT_IN can change while a slow UNC scan is blocked.  Its latest
    # live rows are authoritative and never come from project filesystem walk.
    assets.extend(
        dict(asset)
        for asset in live.get("assets", [])
        if _clean(asset.get("source_kind")) == "user"
        and _non_negative_int(asset.get("import_index")) > 0
    )
    merged["assets"] = assets
    _restore_site_selection(merged, live, same_project)
    merged["scan_revision"] = max(
        _non_negative_int(scanned.get("scan_revision")),
        _non_negative_int(live.get("scan_revision")),
    )
    merged[UI_EDIT_REVISION_KEY] = max(
        _non_negative_int(scanned.get(UI_EDIT_REVISION_KEY)),
        _non_negative_int(live.get(UI_EDIT_REVISION_KEY)),
    )
    return _normalize_state(merged)


def _merge_async_registration_result_with_live_state(
    registration_result: Dict[str, Any],
    registration_base: Dict[str, Any],
    live_state: Dict[str, Any],
    request_value: Any,
    *,
    for_publication: bool = False,
) -> Dict[str, Any]:
    """Apply one durable registration without rolling back later UI edits.

    Registration owns the manifest-backed passport fields and, for an imported
    image, the exact source-row replacement.  Filters, Shot membership and any
    selection edits made while the filesystem worker was running remain live.
    A failed worker owns only its error/result acknowledgement and therefore
    leaves the previously usable asset snapshot intact.
    """

    # The scan worker and _current_state already supplied canonical snapshots.
    # Both completion paths normalize the merged rows in _publish_completed_catalog_scan.
    scanned = registration_result if for_publication else _normalize_state(registration_result)
    live = live_state if for_publication else _normalize_state(live_state)
    request = _normalize_asset_registration_request(request_value)
    merged = dict(live)
    result = _normalize_asset_registration_result(scanned.get("asset_registration_result"))
    if not result and scanned.get("error"):
        result = {"request_id": _clean(request.get("request_id")), "ok": False,
                  "asset_library_id": _clean(request.get("asset_library_id")), "message": scanned["error"]}
    if live.get("project_root") != scanned.get("project_root") or live.get("site_catalog_revision") != scanned.get("site_catalog_revision"):
        return merged
    merged["asset_registration_result"] = result
    if not result or not result.get("ok"):
        if result:
            merged["error"] = f"Asset registration: {result['message']}"
        return merged if for_publication else _normalize_state(merged)

    # The worker owns only the registered row. A newer refresh may already
    # have added or removed other files while the shared writer was pending.
    target_id = result["asset_library_id"]
    target = next((dict(row) for row in scanned["assets"] if row["asset_library_id"] == target_id), None)
    if target is None:
        return dict(live)
    import_uid = request.get("source_uid") if request.get("source_kind") == "user" else None
    rows = []
    selected_order = 0
    inserted = False
    for row in live["assets"]:
        is_target = row["asset_library_id"] == target_id
        is_import = import_uid and row["source_uid"] == import_uid
        if is_target or is_import:
            if row.get("selected"):
                selected_order = selected_order or row["selection_order"]
            if not inserted:
                rows.append(target)
                inserted = True
        else:
            # Name suggestions may update unregistered rows. Never mutate a live snapshot.
            rows.append(dict(row) if for_publication and not row.get("registered") else row)
    if not inserted:
        rows.append(target)
    target["selected"] = bool(selected_order and target.get("registered"))
    target["selection_order"] = selected_order if target["selected"] else 0
    merged["assets"] = rows
    if request.get("action") == "delete":
        _retire_shot_image_links(merged, {target["source_uid"]: target})
    if import_uid:
        _remap_shot_routing_source_uid(merged, import_uid, target["source_uid"])
    for field in ("scan_revision", "thumbnail_revision"):
        merged[field] = max(scanned[field], live[field])
    if live.get("manifest_signature") == registration_base.get("manifest_signature"):
        merged["manifest_signature"] = scanned["manifest_signature"]
    _suggest_registration_names(rows, writer=(live.get("site_settings") or {}).get("write_site_id") or "hq")

    merged["error"] = ""
    return merged if for_publication else _normalize_state(merged)


def _shared_catalog_cache_key(state: Dict[str, Any]) -> tuple[str, str, str] | None:
    uid = _clean(state.get("project_cache_uid"))
    manifest_signature = _clean(state.get("manifest_signature"))
    folder_signature = _clean(state.get("folder_signature"))
    if not uid or not manifest_signature or not folder_signature:
        return None
    return uid, manifest_signature, folder_signature


def _shared_catalog_snapshot(state: Dict[str, Any], *, registry_defaults: bool = False,
                             normalized: bool = False) -> Dict[str, Any]:
    """Copy project catalog authority without copying any Shot/UI selection."""

    normalized = state if normalized else _normalize_state(state)
    assets: List[Dict[str, Any]] = []
    for raw_asset in normalized["assets"]:
        if (_clean(raw_asset.get("source_kind")).casefold() != "project"
                and not (_clean(raw_asset.get("relative_path"))
                         and _non_negative_int(raw_asset.get("import_index")) == 0)):
            continue
        asset = dict(raw_asset)
        if not registry_defaults:
            asset["selected"] = False
            asset["selection_order"] = 0
        if not _thumbnail_url_is_live(
            asset.get("media_signature"), asset.get("thumbnail_url")
        ):
            asset["thumbnail_url"] = ""
        assets.append(asset)
    return {
        "catalog_root": normalized["catalog_root"],
        "projects": [dict(item) for item in normalized["projects"]],
        "project_root": normalized["project_root"],
        "project_id": normalized["project_id"],
        "project_uid": normalized["project_uid"],
        "project_cache_uid": normalized["project_cache_uid"],
        "manifest_signature": normalized["manifest_signature"],
        "folder_signature": normalized["folder_signature"],
        "folders": list(normalized["folders"]),
        "assets": assets,
        "warnings": list(normalized["warnings"]),
    }


def _store_shared_catalog_snapshot(
    state: Dict[str, Any],
    *,
    normalized: bool = False,
) -> None:
    normalized_state = state if normalized else _normalize_state(state)
    key = _shared_catalog_cache_key(normalized_state)
    if key is None or _clean(normalized_state.get("error")):
        return
    snapshot = _shared_catalog_snapshot(normalized_state, normalized=True)
    root_key = _clean(snapshot.get("project_root")).replace("\\", "/").casefold()
    with _SHARED_CATALOG_CACHE_LOCK:
        _SHARED_CATALOG_CACHE[key] = snapshot
        _SHARED_CATALOG_CACHE.move_to_end(key)
        if root_key:
            _SHARED_CATALOG_ROOT_BINDINGS[root_key] = key
            _SHARED_CATALOG_ROOT_BINDINGS.move_to_end(root_key)
        while len(_SHARED_CATALOG_CACHE) > _SHARED_CATALOG_CACHE_LIMIT:
            retired_key, _retired = _SHARED_CATALOG_CACHE.popitem(last=False)
            stale_roots = [
                item_root
                for item_root, item_key in _SHARED_CATALOG_ROOT_BINDINGS.items()
                if item_key == retired_key
            ]
            for item_root in stale_roots:
                _SHARED_CATALOG_ROOT_BINDINGS.pop(item_root, None)
        while len(_SHARED_CATALOG_ROOT_BINDINGS) > _SHARED_CATALOG_CACHE_LIMIT * 4:
            _SHARED_CATALOG_ROOT_BINDINGS.popitem(last=False)


def _rebind_shared_catalog_snapshot(
    snapshot: Dict[str, Any],
    project_record: Dict[str, Any],
    catalog: Dict[str, Any],
    *,
    refresh_manifest: bool = False,
) -> Dict[str, Any] | None:
    """Bind cached relative identities to the currently selected drive alias."""

    project_root_text = _clean(project_record.get("path"))
    project_id = _clean(project_record.get("project_id"))
    project_uid = _clean(project_record.get("project_uid"))
    project_cache_uid = _clean(project_record.get("project_cache_uid"))
    if not project_cache_uid and project_root_text:
        try:
            project_cache_uid = _project_cache_uid(Path(project_root_text))
        except Exception:
            project_cache_uid = ""
    if not project_root_text or not project_id or not project_uid or not project_cache_uid:
        return None
    try:
        root = _resolve_image_path(Path(project_root_text))
        if not root.is_dir() or _is_reparse_point(root):
            return None
        if project_uid != _project_uid(root) or project_cache_uid != _project_cache_uid(root):
            return None
        if _clean(snapshot.get("project_uid")) != project_uid:
            return None
        if _clean(snapshot.get("project_cache_uid")) != project_cache_uid:
            return None
        manifest_signature = _asset_manifest_signature(root)
        manifest_changed = _clean(snapshot.get("manifest_signature")) != manifest_signature
        if manifest_changed and not refresh_manifest:
            return None
        records = _read_asset_manifest(root, signature=manifest_signature)
        folders, paths, metadata = _catalog_file_inventory(root, incremental=True,
            manifest_signature=manifest_signature, records=records)
        if _clean(snapshot.get("folder_signature")) != _folder_metadata_signature_from_inventory(
            root, folders, paths, metadata=metadata
        ):
            return None
        verified_paths = set(paths) - _legacy_import_originals(root, paths, records)
        stems = Counter(path.stem.casefold() for path in paths)
        assets: List[Dict[str, Any]] = []
        for raw_asset in snapshot.get("assets", []):
            if not isinstance(raw_asset, dict):
                return None
            asset = dict(raw_asset)
            relative_text = _clean(asset.get("relative_path")).replace("\\", "/")
            relative = Path(relative_text)
            if (
                not relative_text
                or relative.is_absolute()
                or bool(relative.drive)
                or ".." in relative.parts
                or _clean(asset.get("asset_library_id"))
                != _asset_library_id(project_id, relative.as_posix())
            ):
                return None
            rebound = root / relative
            if rebound not in verified_paths:
                return None
            if metadata[rebound].st_size > 65536 and not _clean(asset.get("catalog_file_stamp")).startswith("v2:"):
                return None  # Older cache keys only covered the ends of large files.
            asset["path"] = str(rebound).replace("\\", "/")
            asset["asset_project_uid"] = project_uid
            _restore_manifest_registration(asset, root, relative, records, stems)
            if not _thumbnail_url_is_live(
                asset.get("media_signature"), asset.get("thumbnail_url")
            ):
                asset["thumbnail_url"] = ""
            assets.append(asset)
        if {Path(asset["path"]) for asset in assets} != verified_paths:
            return None
        _suggest_registration_names(assets, manifest_records=records.values())
        rebound_snapshot = dict(snapshot)
        rebound_snapshot.update(
            {
                "catalog_root": catalog["catalog_root"],
                "projects": [dict(item) for item in catalog["projects"]],
                "project_root": str(root).replace("\\", "/"),
                "project_id": project_id,
                "project_uid": project_uid,
                "project_cache_uid": project_cache_uid,
                "manifest_signature": manifest_signature,
                "assets": assets,
            }
        )
        return rebound_snapshot
    except Exception:
        return None


def _adopt_shared_catalog_snapshot(
    catalog: Dict[str, Any],
    project_record: Dict[str, Any],
    previous_state: Dict[str, Any],
) -> Dict[str, Any] | None:
    """Adopt a process snapshot after cheap identity/version validation."""

    project_root = _clean(project_record.get("path"))
    project_uid = _clean(project_record.get("project_uid"))
    try:
        project_cache_uid = _project_cache_uid(Path(project_root)) if project_root else ""
    except Exception:
        project_cache_uid = ""
    if not project_root or not project_uid or not project_cache_uid:
        return None
    try:
        manifest_signature = _asset_manifest_signature(Path(project_root))
    except Exception:
        return None
    root_key = project_root.replace("\\", "/").casefold()
    with _SHARED_CATALOG_CACHE_LOCK:
        exact_key = _SHARED_CATALOG_ROOT_BINDINGS.get(root_key)
        candidates: List[tuple[tuple[str, str, str], Dict[str, Any]]] = []
        if exact_key is not None:
            snapshot = _SHARED_CATALOG_CACHE.get(exact_key)
            if snapshot is not None:
                candidates.append((exact_key, dict(snapshot)))
        for key, snapshot in reversed(_SHARED_CATALOG_CACHE.items()):
            if key == exact_key:
                continue
            if key[0] == project_cache_uid and key[1] == manifest_signature:
                candidates.append((key, dict(snapshot)))
    candidates = [
        item
        for item in candidates
        if item[0][0] == project_cache_uid and item[0][1] == manifest_signature
    ]
    if not candidates:
        return None
    # Same-name projects can share a derived UID. An exact root is sufficient;
    # cross-drive aliases additionally require the current folder fingerprint
    # to match exactly before a cached catalog may cross that boundary.
    if candidates[0][0] != exact_key:
        try:
            current_folder_signature = _project_folder_metadata_signature(project_root)
        except Exception:
            return None
        candidates = [item for item in candidates if item[0][2] == current_folder_signature]
        if not candidates:
            return None
    selected_key, snapshot = candidates[0]
    rebound = _rebind_shared_catalog_snapshot(snapshot, project_record, catalog)
    if rebound is None:
        return None
    merged = _merge_scan_with_state(rebound, previous_state)
    merged["scan_revision"] = _non_negative_int(previous_state.get("scan_revision"))
    merged["catalog_root"] = catalog["catalog_root"]
    merged["projects"] = catalog["projects"]
    _store_shared_catalog_snapshot(merged)
    with _SHARED_CATALOG_CACHE_LOCK:
        _SHARED_CATALOG_ROOT_BINDINGS[root_key] = selected_key
        _SHARED_CATALOG_ROOT_BINDINGS.move_to_end(root_key)
    return _normalize_state(merged)


def _session_catalog_key(kind: str, root: Any) -> tuple:
    path_key = _project_root_text(root).replace("\\", "/").rstrip("/").casefold()
    if kind == "catalog" and path_key:
        settings = get_site_settings(root)
        if settings.get("revision") and settings["revision"] != "0":
            return kind, path_key, settings["revision"]
    return kind, path_key


def _catalog_session_lock(key: tuple):
    with _SHARED_CATALOG_CACHE_LOCK:
        return _CATALOG_SESSION_LOCKS.setdefault(key, threading.RLock())


def _catalog_read_once(key: tuple, read: Callable[[], Any], *, refresh: bool = False) -> Any:
    """Pin one result per project for this engine session. Only Refresh replaces it."""
    lock = _catalog_session_lock(key)
    with _SHARED_CATALOG_CACHE_LOCK:
        cached = _CATALOG_READS.get(key)
    if cached is not None and not refresh:
        return cached.result()
    if not lock.acquire(timeout=PROJECT_REFRESH_TIMEOUT_SECONDS):
        raise TimeoutError("ImageAsset project read is still pending.")
    try:
        with _SHARED_CATALOG_CACHE_LOCK:
            cached = _CATALOG_READS.get(key)
        if cached is not None and not refresh:
            return cached.result()
        complete = Future()
        try:
            result = read()
        except Exception as exc:
            # An offline startup gets one attempt. Keep the last good view on
            # a failed manual refresh; ordinary opens never retry the share.
            if cached is None:
                complete.set_exception(OSError(str(exc)))
                with _SHARED_CATALOG_CACHE_LOCK:
                    _CATALOG_READS[key] = complete
            raise
        complete.set_result(result)
        with _SHARED_CATALOG_CACHE_LOCK:
            _CATALOG_READS[key] = complete
        return result
    finally:
        lock.release()


def _discover_shared_image_projects(root: Any, *, refresh: bool = False) -> Dict[str, Any]:
    def discover():
        catalog = _discover_project_catalog(root)
        requested = Path(_project_root_text(root))
        if _windows_short_catalog_path(requested):
            # Remember the spelling actually resolved during the online check.
            # Offline lookup must not ask the mapped drive to expand an 8.3 name.
            canonical = Path(catalog["catalog_root"])
            if not _compatible_catalog_spelling(requested, canonical):
                canonical = requested
            try:
                path = _catalog_lookup_path("spelling", requested)
                path.parent.mkdir(parents=True, exist_ok=True)
                _atomic_local_index_write(path, _json_text(canonical.as_posix()).encode("utf-8"))
            except OSError as exc:
                _diagnostic_warning("Local catalog spelling write failed", exc)
        return catalog

    return _catalog_read_once(_session_catalog_key("projects", root), discover, refresh=refresh)


def _cached_project_roster(root: Any) -> Future | None:
    requested = _session_catalog_key("projects", root)
    with _SHARED_CATALOG_CACHE_LOCK:
        direct = _CATALOG_READS.get(requested)
        if direct is not None:
            return direct
        # Discovery can run under a Windows short name while the node later
        # supplies the expanded name. Use the destination discovery verified.
        for key, completed in reversed(_CATALOG_READS.items()):
            if key[0] == "projects" and completed.done() and not completed.cancelled() and completed.exception() is None:
                if _session_catalog_key("projects", completed.result()["catalog_root"]) == requested:
                    return completed
    return None


def _scan_linked_sites(project: Path, settings: dict, prior: dict, *, pinned=None, verify_all_files=False,
                       refresh_inventories=None) -> dict:
    # On a profile edit the pinned facts are from this engine's last verified
    # read. Workflow data may preserve selections but cannot replace those facts.
    known_sites = set(pinned.get("folders", [])) if pinned is not None else set()
    if pinned is not None:
        home = {**pinned, "assets": [row for row in pinned["assets"] if _site_location(row["relative_path"])[0] == "hq"],
                "folders": [folder for folder in pinned["folders"] if not folder.startswith("site:")]}
    else:
        home = _scan_project_assets(project, previous_scan=prior, verify_all_files=verify_all_files,
                                    refresh_inventories=refresh_inventories)
    rows = list(home["assets"])
    folders = list(home["folders"])
    warnings = list(home["warnings"])
    manifest_signatures = [home["manifest_signature"]]
    folder_signatures = [home["folder_signature"]]
    pending_audits = set(refresh_inventories or ()) - {Path(home["project_root"])}
    for link in settings["links"]:
        site = link["id"]
        prefix = f"site:{site}"
        previous_rows = [r for r in prior.get("assets", []) if _site_location(r.get("relative_path"))[0] == site]
        folders.append(prefix)
        if prefix in known_sites:
            rows.extend(previous_rows)
            folders.extend(folder for folder in pinned["folders"] if folder.startswith(prefix + "/"))
            manifest_signatures.append(site)
            folder_signatures.append(site)
            continue
        try:
            physical = _site_root(project, settings, site)
            previous = {"project_cache_uid": _project_cache_uid(physical),
                        "assets": [{**r, "relative_path": _site_location(r["relative_path"])[1]} for r in previous_rows]}
            external = _scan_project_assets(physical, previous_scan=previous, verify_all_files=verify_all_files,
                                            refresh_inventories=refresh_inventories)
        except (OSError, ValueError) as exc:
            # Preserve the author's selection while this link is temporarily
            # offline. Offline rows are display data, never handover authority.
            rows.extend({**r, "connected": False} for r in previous_rows)
            folders.extend(f for f in prior.get("folders", []) if f.startswith(prefix + "/"))
            warnings.append(f'{link["label"]}: 등록 폴더를 확인할 수 없습니다. {_asset_refresh_error(exc)}')
            manifest_signatures.extend((site, "offline"))
            folder_signatures.extend((site, "offline"))
            continue
        pending_audits.discard(Path(external["project_root"]))
        rows.extend(_site_view_row(row, home["project_id"], home["project_uid"], site) for row in external["assets"])
        folders.extend(f"{prefix}/{name}" for name in external["folders"])
        warnings.extend(external["warnings"])
        manifest_signatures.extend((site, external["manifest_signature"]))
        folder_signatures.extend((site, external["folder_signature"]))
    if pending_audits:
        # A site already offline at audit has no proof. A site that failed
        # afterwards must not issue its earlier cleanup proof or pin stale rows.
        raise ValueError("A verified linked folder changed or became unavailable during Refresh.")
    if len(rows) > MAX_ASSETS or len(folders) > MAX_FOLDERS:
        raise ValueError("연결한 이미지 목록이 프로젝트의 최대 에셋 또는 폴더 수를 초과합니다.")
    return {**home, "assets": rows, "folders": folders, "warnings": warnings,
            "manifest_signature": _site_digest(*manifest_signatures),
            "folder_signature": _site_digest(*folder_signatures)}


def _read_verified_image_catalog(
    catalog: Dict[str, Any], selected: Dict[str, Any], state: Dict[str, Any], *,
    use_shared_cache: bool = True, reuse_saved: bool = False, recheck: bool = False, refresh_inventories=None,
) -> Dict[str, Any]:
    """Share filesystem facts across warmup, new nodes and workflow restores."""
    project = Path(selected["path"])

    def read():
        # Never share a node's Shot, imported media, selected assets or UI state.
        neutral = {"catalog_root": catalog["catalog_root"], "projects": catalog["projects"]}
        facts = None
        settings = get_site_settings(project)
        pinned = None
        if use_shared_cache and not recheck:
            prefix = _session_catalog_key("projects", project)[1]
            with _SHARED_CATALOG_CACHE_LOCK:
                pinned = next((value.result() for key, value in reversed(_CATALOG_READS.items())
                               if key[:2] == ("catalog", prefix) and value.done() and not value.cancelled()
                               and value.exception() is None), None)
        if pinned is not None:
            facts = _scan_linked_sites(project, settings, pinned, pinned=pinned)
        elif settings.get("links"):
            previous = _read_local_catalog_snapshot(project, {**neutral, **state}) or state
            if _clean(previous.get("project_cache_uid")) != _project_cache_uid(project):
                previous = {}
            facts = _scan_linked_sites(project, settings, previous, verify_all_files=not use_shared_cache,
                                       refresh_inventories=refresh_inventories)
        elif use_shared_cache and reuse_saved and state.get("project_cache_uid"):
            facts = _rebind_shared_catalog_snapshot(
                _shared_catalog_snapshot(state), selected, catalog, refresh_manifest=True
            )
        if facts is None and use_shared_cache and not recheck:
            facts = _read_catalog_index(project, neutral)
        if facts is None:
            facts = _scan_project_assets(project, previous_scan=state, verify_all_files=not use_shared_cache,
                                         refresh_inventories=refresh_inventories)
        # Only the just-verified catalog may supply legacy manifest defaults.
        # Workflow-authored choices are merged after this neutral session read.
        facts = _shared_catalog_snapshot({**facts, **neutral}, registry_defaults=True)
        facts["_site_catalog_revision"] = settings["revision"]
        _prepare_catalog_scan_index(facts, normalized=True)
        return facts

    if not use_shared_cache:
        get_site_settings(project, fresh=True)
    return _catalog_read_once(_session_catalog_key("catalog", project), read, refresh=recheck or not use_shared_cache)


def _saved_catalog_requires_shared_recheck(facts, state, project, had_snapshot):
    if _catalog_conflicts_with_saved_selection(facts, state):
        return True
    if not had_snapshot or not _same_image_catalog(facts, state):
        return False
    selected = [row for row in state["assets"] if row.get("selected") and row.get("registered")
                and row.get("source_kind") == "project"]
    if not selected:
        return False
    registrations = _read_selection_registrations(project, selected)
    current = {row["source_uid"]: row for row in facts["assets"]}
    return any(not _verified_project_relative_path(current[row["source_uid"]], facts, registrations)
               for row in selected)


def _merge_folder_inventory(root: Path, directory: Path, entries: dict, old_signature: str) -> str:
    """Keep the local index reusable only for a matching complete inventory.

    The next cold open still compares the computed digest with a fresh walk.
    No sibling directory is accessed here, including on timestamp-coalescing SMB.
    """
    def digest(inventory):
        metadata = {path: facts for _, rows, _ in inventory.values() for path, facts in rows
                    if stat.S_ISREG(facts.st_mode)}
        files = list(metadata)
        folders = [p.relative_to(root).as_posix() for p in inventory if p != root]
        metadata.update({p: info[2] for p, info in inventory.items()})
        return _folder_metadata_signature_from_inventory(root, folders, files, metadata=metadata)

    current = _refresh_manifest_regular_stat(directory)
    if entries[directory][0][1] != _catalog_directory_stamp(current):
        raise OSError(f"Folder changed during refresh: {directory}")
    with _CATALOG_INVENTORIES_LOCK:
        memos = [memo for key, memo in _CATALOG_INVENTORIES.items() if key[0] == root]
    signature = ""
    for memo in memos:
        with memo["lock"]:
            old = memo["entries"]
            updated = {p: row for p, row in old.items() if not p.is_relative_to(directory)}
            if directory in old and directory.parent in updated and old_signature and digest(old) == old_signature:
                updated.update(entries)
                signature = digest(updated)
            # Even without a matching baseline, retire the old subtree so the
            # next incremental pass cannot resurrect a removed or replaced file.
            memo["entries"] = updated
    return signature


def _refresh_image_folder(state: dict, catalog_root: str, folder: str,
                          on_preview: Callable | None = None) -> dict:
    """Replace one subtree of this engine's verified catalog, never a widget page."""
    project = Path(_project_root_text(state.get("project_root")))
    key = _session_catalog_key("catalog", project)
    lock = _catalog_session_lock(key)
    locked = lock.acquire(timeout=PROJECT_REFRESH_TIMEOUT_SECONDS)
    if not locked:
        raise TimeoutError("ImageAsset project read is still pending.")
    try:
        with _SHARED_CATALOG_CACHE_LOCK:
            pinned = _CATALOG_READS.get(key)
        if pinned is None or pinned.exception() is not None:
            # A restored preview is not a complete catalog. Never broaden a folder choice.
            raise ValueError(
                "The project list is not ready. Choose ‘All folders’ to load it."
                if state.get("language") == "en"
                else "프로젝트 목록이 준비되지 않았습니다. 새로고침에서 ‘전체 폴더’를 선택하세요."
            )
        prior = pinned.result()
        if (folder != state.get("selected_folder_path") or folder not in prior["folders"]
                or not _state_project_belongs_to_catalog(prior, catalog_root)
                or any(state.get(k) != prior.get(k) for k in ("project_uid", "project_cache_uid"))
                or _project_cache_uid(project) != prior["project_cache_uid"]):
            raise ValueError("폴더 또는 프로젝트가 변경되었습니다. 전체 새로고침을 실행하세요.")
        settings = get_site_settings(project, fresh=True)
        if settings["revision"] != prior.get("_site_catalog_revision"):
            raise ValueError("연결 폴더가 변경되었습니다. 전체 새로고침을 실행하세요.")
        site, relative = _site_location(folder)
        physical = _site_root(project, settings, site)
        prefix = folder + "/"
        other_rows, previous = [], []
        for row in prior["assets"]:
            path = row["relative_path"]
            if path.startswith(prefix):
                previous.append({**row, "relative_path": _site_location(path)[1]})
            else:
                other_rows.append(row)
        def show_copies(additions, children):
            nonlocal locked
            if site != "hq":
                additions = [_site_view_row(r, prior["project_id"], prior["project_uid"], site) for r in additions]
                children = [f"site:{site}/{f}" for f in children]
            known = {r["source_uid"] for r in state["assets"]}
            additions = [r for r in additions if r["source_uid"] not in known]
            folders = sorted(set(state["folders"]).union(children), key=_natural_key)
            if (not on_preview or not additions or len(state["assets"]) + len(additions) > MAX_ASSETS
                    or len(folders) > MAX_FOLDERS or get_site_settings(project, fresh=True)["revision"] != settings["revision"]):
                return
            # Only the requesting widget sees this preview. Keep its existing
            # Shot rows untouched and allow Add to verify the file independently.
            preview = _normalize_state({**state, "assets": state["assets"] + additions, "folders": folders,
                                        "scan_revision": state["scan_revision"] + 1,
                                        "folder_signature": _site_digest("preview", uuid.uuid4().hex)})
            lock.release()
            locked = False
            on_preview(preview)

        scanned = _scan_project_assets(
            physical, refresh_folder=relative,
            previous_scan={"project_cache_uid": _project_cache_uid(physical), "assets": previous},
            on_additions=show_copies if on_preview else None,
        )
        previewed = not locked
        if previewed:
            locked = lock.acquire(timeout=PROJECT_REFRESH_TIMEOUT_SECONDS)
            if not locked:
                raise TimeoutError("ImageAsset project read is still pending.")
            with _SHARED_CATALOG_CACHE_LOCK:
                if _CATALOG_READS.get(key) is not pinned:
                    raise ValueError("등록 정보가 갱신되었습니다. 최신 목록에서 다시 새로고침하세요.")
        if (get_site_settings(project, fresh=True)["revision"] != settings["revision"]
                or _project_cache_uid(project) != prior["project_cache_uid"]
                or _asset_manifest_signature(physical) != scanned["manifest_signature"]):
            raise ValueError("검사 도중 등록 정보가 변경되었습니다. 새로고침 후 다시 확인하세요.")
        rows = scanned["assets"]
        registered = {r["relative_path"].casefold() for r in rows if r["registered"]}
        if any(r["registered"] and r["relative_path"].casefold() not in registered for r in previous):
            raise ValueError("등록 이미지가 누락되었습니다. 새로고침에서 ‘전체 폴더’를 선택해 확인하세요.")
        children = scanned["folders"]
        if site != "hq":
            rows = [_site_view_row(r, prior["project_id"], prior["project_uid"], site) for r in rows]
            children = [f"site:{site}/{name}" for name in children]
        folders = [f for f in prior["folders"] if not f.startswith(prefix)] + children
        rows = other_rows + rows
        imports = sum(1 for r in state["assets"] if r.get("source_kind") == "user" and r.get("import_index"))
        if len(rows) + imports > MAX_ASSETS or len(folders) > MAX_FOLDERS:
            raise ValueError("Folder refresh would exceed the project catalog limit.")
        # Match full-scan default names when a newly copied file collides
        # with a sibling's stem. Never rename a registered asset or its UID.
        local_paths = []
        for i, row in enumerate(rows):
            owner, path = _site_location(row["relative_path"])
            if owner == site:
                local_paths.append((i, Path(path)))
        counts = Counter(path.stem.casefold() for _, path in local_paths)
        for i, path in local_paths:
            if not rows[i]["registered"]:
                default = path.with_suffix("").as_posix() if counts[path.stem.casefold()] > 1 else path.stem
                if rows[i]["asset_id"] != default:
                    rows[i] = {**rows[i], "asset_id": default}
        order = {"hq": 0, **{link["id"]: i for i, link in enumerate(settings["links"], 1)}}
        rows.sort(key=lambda r: (order[_site_location(r["relative_path"])[0]], r["relative_path"].casefold()))
        folders.sort(key=lambda f: (order[_site_location(f)[0]], _natural_key(f)))
        warnings = prior["warnings"]
        if site != "hq" and not relative:
            label = _site_link(settings, site)["label"]
            warnings = [w for w in warnings if not w.startswith(f"{label}: 등록 폴더를 확인할 수 없습니다.")]
        snapshot = {**prior, "assets": rows, "folders": folders, "warnings": warnings}
        if _catalog_conflicts_with_saved_selection(snapshot, state):
            raise ValueError("샷에 연결된 이미지가 누락되었습니다. 새로고침에서 ‘전체 폴더’를 선택해 확인하세요.")
        root = Path(scanned["project_root"])
        reusable = not settings["links"] and scanned["manifest_signature"] == prior["manifest_signature"]
        signature = _merge_folder_inventory(root, root / relative, scanned["_refreshed_entries"],
                                            prior["folder_signature"] if reusable else "")
        # Without a complete baseline, mark the local snapshot as preview only.
        snapshot["folder_signature"] = signature or _site_digest("partial", folder, scanned["folder_signature"],
                                                                  prior["folder_signature"])
        if not signature:
            snapshot["manifest_signature"] = _site_digest("partial", folder, scanned["manifest_signature"])
        merged = _merge_scan_with_state(snapshot, state)
        if previewed:
            merged["scan_revision"] += 1
        merged["site_catalog_revision"] = settings["revision"]
        _attach_published_catalog_thumbnails(merged)
        _prepare_catalog_scan_index(snapshot, normalized=True)
        ready = Future()
        ready.set_result(snapshot)
        with _SHARED_CATALOG_CACHE_LOCK:
            _CATALOG_READS[key] = ready
        return merged
    finally:
        if locked:
            lock.release()


def _read_selected_image_catalog(
    catalog: Dict[str, Any], selected: Dict[str, Any], state: Dict[str, Any], *,
    use_shared_cache: bool = True, reuse_saved: bool = False, refresh_inventories=None,
) -> Dict[str, Any]:
    project = Path(selected["path"])
    key = _session_catalog_key("catalog", project)
    with _SHARED_CATALOG_CACHE_LOCK:
        had_snapshot = key in _CATALOG_READS
    try:
        facts = _read_verified_image_catalog(
            catalog, selected, state, use_shared_cache=use_shared_cache, reuse_saved=reuse_saved,
            refresh_inventories=refresh_inventories,
        )
    except (OSError, ValueError):
        if not use_shared_cache:
            raise
        offline = _read_local_catalog_snapshot(project, {**state, "catalog_root": catalog["catalog_root"]})
        if offline is None:
            raise
        facts = offline
    rechecked = False
    try:
        # Compare exact selected sources against the shared registry. A catalogue
        # cached before another workstation's edits cannot retire a saved link.
        check_shared = (use_shared_cache and reuse_saved
                        and _saved_catalog_requires_shared_recheck(facts, state, project, had_snapshot))
        if check_shared:
            facts = _read_verified_image_catalog(catalog, selected, state, reuse_saved=True, recheck=True)
    except (OSError, ValueError) as exc:
        raise _ImageAssetSelectionPreparing("공유 프로젝트의 이미지 등록을 확인하는 중입니다.") from exc
    if check_shared:
        if facts.get("warnings") and _catalog_conflicts_with_saved_selection(facts, state):
            raise _ImageAssetSelectionPreparing("공유 프로젝트의 이미지 등록을 확인하는 중입니다.")
        rechecked = True
    same_revision = use_shared_cache and ((had_snapshot and not rechecked) or (
        state.get("manifest_signature") == facts["manifest_signature"]
        and state.get("folder_signature") == facts["folder_signature"]))
    merged = _merge_scan_with_state(facts, state)
    merged["site_catalog_revision"] = facts.get("_site_catalog_revision", "")
    # A replacement node can adopt thumbnails published by this engine after
    # the immutable catalog was pinned, without reopening the source files.
    _attach_published_catalog_thumbnails(merged)
    if same_revision:
        merged["scan_revision"] = _non_negative_int(state.get("scan_revision"))
    merged["catalog_root"] = catalog["catalog_root"]
    merged["projects"] = [dict(item) for item in catalog["projects"]]
    return merged


def _load_project_catalog(
    projects_root: Any,
    previous_state: Dict[str, Any],
    *,
    use_shared_cache: bool = True,
    refresh_inventories=None,
) -> Dict[str, Any]:
    previous_state = _normalize_state(previous_state)
    requested_root = _project_root_text(projects_root)
    require_path_match = requested_root.rstrip("/").casefold() == PRODUCTION_PROJECTS_ROOT.casefold()
    try:
        catalog = _discover_shared_image_projects(projects_root, refresh=not use_shared_cache)
    except (OSError, ValueError):
        if not use_shared_cache:
            raise
        projects = _read_local_project_list(projects_root)
        if not projects:
            raise
        selected = _match_catalog_project(projects, previous_path=previous_state.get("project_root"),
                                          previous_uid=previous_state.get("project_uid"),
                                           previous_project_id=previous_state.get("project_id"),
                                           require_path_match=require_path_match)
        local_state = {**previous_state, "catalog_root": _project_root_text(projects_root), "projects": projects}
        if not selected:
            if previous_state.get("project_root"):
                raise
            return local_state
        offline = _read_local_catalog_snapshot(selected["path"], local_state)
        if offline is None:
            raise
        return offline
    state = dict(previous_state)
    state["catalog_root"] = catalog["catalog_root"]
    state["projects"] = catalog["projects"]
    selected = _match_catalog_project(
        catalog["projects"],
        previous_path=previous_state.get("project_root"),
        previous_uid=previous_state.get("project_uid"),
        previous_project_id=previous_state.get("project_id"),
        require_path_match=require_path_match,
    )
    selected_path = _clean(selected.get("path")) if selected else ""
    previous_catalog = _project_root_text(previous_state.get("catalog_root")).replace("\\", "/").rstrip("/").casefold()
    discovered_catalog = _project_root_text(catalog.get("catalog_root")).replace("\\", "/").rstrip("/").casefold()
    if (not selected_path and _clean(previous_state.get("project_root"))
            and (require_path_match or (previous_catalog and previous_catalog == discovered_catalog))):
        raise ValueError("The selected ImageAsset project is no longer available in this catalog. Reconnect the project and retry.")
    if not selected_path and len(catalog["projects"]) == 1:
        only_project = catalog["projects"][0]
        direct_root = Path(catalog["catalog_root"])
        nested_root = direct_root / "Ai_Ct_image" if direct_root.name.casefold() != "projects" else None
        if (_clean(only_project.get("path")).casefold() == _clean(
            catalog["catalog_root"]
        ).casefold() or (nested_root is not None
                        and _clean(only_project.get("path")).casefold() == nested_root.as_posix().casefold())):
            selected = only_project
            selected_path = _clean(selected.get("path"))
    if selected_path:
        state = _read_selected_image_catalog(
            catalog, selected, state, use_shared_cache=use_shared_cache, reuse_saved=True,
            refresh_inventories=refresh_inventories,
        )
    else:
        state.update(
            {
                "project_root": "",
                "project_id": "",
                "project_uid": "",
                "project_cache_uid": "",
                "manifest_signature": "",
                "folder_signature": "",
                "folders": [],
                "assets": [
                    dict(asset)
                    for asset in previous_state.get("assets", [])
                    if isinstance(asset, dict)
                    and _clean(asset.get("source_kind")) == "user"
                    and _non_negative_int(asset.get("import_index")) > 0
                ],
            }
        )
    if catalog.get("warning"):
        state["warnings"] = [
            *(
                state.get("warnings")
                if isinstance(state.get("warnings"), list)
                else []
            ),
            catalog["warning"],
        ]
    return _normalize_state(state)


def _catalog_index_path(project_root: Any) -> Path:
    root_text = _project_root_text(project_root)
    identity = _project_cache_uid(Path(root_text)) if root_text else ""
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return Path(_ASSET_CATALOG_INDEX_ROOT) / f"{digest}.json"


def _catalog_index_path_for_verified_uid(project_cache_uid: Any) -> Path:
    """Compute a local write path without revisiting the project filesystem."""

    identity = _valid_project_cache_uid(project_cache_uid)
    if not identity:
        raise ValueError("A verified project cache identity is required.")
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return Path(_ASSET_CATALOG_INDEX_ROOT) / f"{digest}.json"


def _catalog_lookup_path(kind: str, root: Path) -> Path:
    # A lexical key works when the mapped drive is disconnected. Never resolve it here.
    key = os.path.normcase(str(root)).encode("utf-8")
    return Path(_ASSET_CATALOG_INDEX_ROOT) / f"{kind}-{hashlib.sha256(key).hexdigest()}.json"


_DOS_SHORT_COMPONENT = re.compile(r"[^.\\/~]{1,6}~[1-9][0-9]*(?:\.[^./\\]{1,3})?", re.IGNORECASE)


def _windows_short_catalog_path(path: Path) -> bool:
    return (os.name == "nt" and "~" in str(path) and path.is_absolute()
            and any(_DOS_SHORT_COMPONENT.fullmatch(part) for part in path.parts[1:]))


def _compatible_catalog_spelling(requested: Path, canonical: Path) -> bool:
    """Only previously verified component expansions on the same absolute volume."""
    return (requested.anchor.casefold() == canonical.anchor.casefold()
            and len(requested.parts) == len(canonical.parts)
            and ".." not in (*requested.parts, *canonical.parts)
            and all(a.casefold() == b.casefold() or _DOS_SHORT_COMPONENT.fullmatch(a)
                    for a, b in zip(requested.parts[1:], canonical.parts[1:])))


def _cached_catalog_spelling(requested: Path) -> Path:
    if _windows_short_catalog_path(requested):
        try:
            value = _read_local_index_json(_catalog_lookup_path("spelling", requested), limit=32768)
            if isinstance(value, str) and _compatible_catalog_spelling(requested, Path(value)):
                return Path(value)
        except (OSError, TypeError, ValueError):
            pass
    return requested


def _read_local_index_json(path: Path, *, limit: int = _ASSET_CATALOG_INDEX_MAX_BYTES) -> Any:
    if _is_reparse_point(path) or path.stat().st_size > limit:
        raise ValueError("Unsafe or oversized local catalog index")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Oversized local catalog index")
    return json.loads(data)


def _read_index_or_legacy(path: Path) -> tuple[Any, bool]:
    try:
        return _read_local_index_json(path), False
    except FileNotFoundError:
        return _read_local_index_json(_LEGACY_CATALOG_INDEX_ROOT / path.name), True


def _atomic_local_index_write(path: Path, payload: bytes) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _read_local_project_list(catalog_root: Any) -> List[Dict[str, str]]:
    catalog = _cached_catalog_spelling(Path(_project_root_text(catalog_root)))
    if not catalog.is_absolute():
        return []
    try:
        roster = _read_local_index_json(_catalog_lookup_path("catalog", catalog), limit=1024 * 1024)
        if not isinstance(roster, dict) or Path(_clean(roster.get("catalog_root"))) != catalog:
            return []
        projects = _normalize_project_catalog(roster.get("projects"))
        for project in projects:
            relative = Path(project["path"]).relative_to(catalog)
            if ".." in relative.parts or (len(relative.parts) > 1 and
                    not (len(relative.parts) == 2 and relative.name.casefold() == "ai_ct_image")):
                return []
        return projects
    except (OSError, ValueError, TypeError):
        return []


def _read_local_catalog_facts(
    index_path: Path, root: Path, catalog: Path, identity: str, links: Dict[str, str],
) -> Dict[str, Any] | None:
    """Cache validated workstation preview rows, never shared-drive authority."""
    try:
        file = index_path
        details = file.lstat()
    except FileNotFoundError:
        file = _LEGACY_CATALOG_INDEX_ROOT / index_path.name
        details = file.lstat()
    if (not stat.S_ISREG(details.st_mode) or details.st_size > _ASSET_CATALOG_INDEX_MAX_BYTES
            or getattr(details, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        return None
    token = (details.st_mtime_ns, details.st_ctime_ns, details.st_size, details.st_ino)
    key = (file, root, catalog, identity, tuple(sorted(links.items())), token)
    with _SHARED_CATALOG_CACHE_LOCK:
        cached = _LOCAL_CATALOG_PREVIEWS.get(key)
        if cached is not None:
            _LOCAL_CATALOG_PREVIEWS.move_to_end(key)
            return cached
    raw = _read_local_index_json(file)
    project_id = _project_id(root)
    if (not isinstance(raw, dict) or raw.get("schema") != _ASSET_CATALOG_INDEX_SCHEMA
            or raw.get("version") != _ASSET_CATALOG_INDEX_VERSION or raw.get("project_cache_uid") != identity
            or Path(_project_root_text(raw.get("project_root"))) != root
            or Path(_project_root_text(raw.get("catalog_root"))) != catalog
            or raw.get("project_id") != project_id or raw.get("project_uid") != _project_uid(root)):
        return None
    assets = raw.get("assets")
    if not isinstance(assets, list) or len(assets) > MAX_ASSETS:
        return None
    for asset in assets:
        if not isinstance(asset, dict):
            return None
        virtual_path = _clean(asset.get("relative_path"))
        site, site_rel = _site_location(virtual_path)
        relative = Path(site_rel)
        row_root, identity_project = root, project_id
        if site != "hq":
            if site not in links or raw.get("linked_site_roots", {}).get(site) != links[site]:
                return None
            row_root, identity_project = Path(links[site]), _site_project_key(project_id, site)
        if (relative.anchor or ".." in relative.parts or relative.suffix.casefold() not in IMAGE_EXTENSIONS
                or asset.get("asset_library_id") != _asset_library_id(identity_project, relative.as_posix())):
            return None
        asset["path"] = (row_root / relative).as_posix()
        asset["thumbnail_url"] = ""
        # Older indexes may carry registrations inferred from a moved filename.
        origin = _clean(asset.get("registration_relative_path"))
        if origin and origin.casefold() != virtual_path.casefold():
            return None
        asset.pop("registration_relative_path", None)
    with _SHARED_CATALOG_CACHE_LOCK:
        _LOCAL_CATALOG_PREVIEWS[key] = raw
        _LOCAL_CATALOG_PREVIEWS.move_to_end(key)
        while len(_LOCAL_CATALOG_PREVIEWS) > _LOCAL_CATALOG_PREVIEW_LIMIT:
            _LOCAL_CATALOG_PREVIEWS.popitem(last=False)
    return raw


def _read_local_catalog_snapshot(project_root: Any, previous_state: Dict[str, Any]) -> Dict[str, Any] | None:
    """Show the last verified workstation catalog without touching the shared drive."""
    root = Path(_project_root_text(project_root))
    requested = Path(_project_root_text(previous_state.get("catalog_root")))
    catalog = _cached_catalog_spelling(requested)
    if requested != catalog:
        if root.is_relative_to(requested):
            root = catalog / root.relative_to(requested)
        saved = Path(_project_root_text(previous_state.get("project_root")))
        previous_state = {**previous_state, "catalog_root": catalog.as_posix()}
        if saved.is_relative_to(requested):
            previous_state["project_root"] = (catalog / saved.relative_to(requested)).as_posix()
    if not root.is_absolute() or not catalog.is_absolute() or not root.is_relative_to(catalog):
        return None
    try:
        links = {link["id"]: link["root"] for link in get_site_settings(root)["links"]}
        identity = ""
        if root == Path(_project_root_text(previous_state.get("project_root"))):
            identity = _valid_project_cache_uid(previous_state.get("project_cache_uid"))
        # A project can be replaced at the same location. Never use a retired
        # saved identity when a newer verified identity is known at this path.
        try:
            current = _valid_project_cache_uid(_read_local_index_json(_catalog_lookup_path("project", root), limit=128))
            if not current or (identity and current != identity):
                return None
            identity = current
        except FileNotFoundError:
            pass  # Older local indexes only had the saved identity.
        if not identity:
            return None
        raw = _read_local_catalog_facts(_catalog_index_path_for_verified_uid(identity), root, catalog, identity, links)
        if raw is None:
            return None
        if _catalog_conflicts_with_saved_selection(raw, previous_state):
            return {**previous_state, "warnings": ["공유 프로젝트의 이미지 등록을 확인하는 중입니다."]}
        merged = _merge_scan_with_state(raw, previous_state)
        merged["scan_revision"] = _non_negative_int(previous_state.get("scan_revision"))
        return merged
    except (KeyError, OSError, TypeError, ValueError):
        return None


def _catalog_index_projection(
    state: Dict[str, Any],
    *,
    normalized: bool = False,
) -> Dict[str, Any]:
    """Return catalog facts only; UI selection and transient URLs stay in state."""

    normalized_state = state if normalized else _normalize_state(state)
    assets: List[Dict[str, Any]] = []
    for raw_asset in normalized_state["assets"]:
        if (_clean(raw_asset.get("source_kind")).casefold() != "project"
                and not (_clean(raw_asset.get("relative_path"))
                         and _non_negative_int(raw_asset.get("import_index")) == 0)):
            continue
        asset = dict(raw_asset)
        asset["selected"] = False
        asset["selection_order"] = 0
        asset["thumbnail_url"] = ""
        assets.append(asset)
    return {
        "schema": _ASSET_CATALOG_INDEX_SCHEMA,
        "linked_site_roots": {link["id"]: link["root"] for link in get_site_settings(normalized_state["project_root"])["links"]},
        "version": _ASSET_CATALOG_INDEX_VERSION,
        "catalog_root": normalized_state["catalog_root"],
        "projects": normalized_state["projects"],
        "project_root": normalized_state["project_root"],
        "project_id": normalized_state["project_id"],
        "project_uid": normalized_state["project_uid"],
        "project_cache_uid": normalized_state["project_cache_uid"],
        "manifest_signature": normalized_state["manifest_signature"],
        "folder_signature": normalized_state["folder_signature"],
        "folders": normalized_state["folders"],
        "assets": assets,
    }


def _write_catalog_index(
    state: Dict[str, Any],
    *,
    normalized: bool = False,
) -> None:
    """Atomically persist one bounded, non-authoritative local scan snapshot."""

    project_root = _clean(state.get("project_root"))
    if not project_root:
        return
    try:
        projection = _catalog_index_projection(state, normalized=normalized)
        payload = _json_text(projection).encode("utf-8")
        if len(payload) > _ASSET_CATALOG_INDEX_MAX_BYTES:
            return
        # Runtime writes follow worker-side identity verification.  In
        # particular, calculating this local filename must not stat/resolve an
        # unavailable UNC project again on a retained completion callback.
        index_path = _catalog_index_path_for_verified_uid(
            projection.get("project_cache_uid")
        )
        with _ASSET_CATALOG_INDEX_LOCK:
            index_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                unchanged = index_path.stat().st_size == len(payload) and index_path.read_bytes() == payload
            except FileNotFoundError:
                unchanged = False
            if not unchanged:
                _atomic_local_index_write(index_path, payload)
            lookups = (
                (_catalog_lookup_path("project", Path(project_root)), projection["project_cache_uid"]),
                (_catalog_lookup_path("catalog", Path(projection["catalog_root"])),
                 {"catalog_root": projection["catalog_root"], "projects": projection["projects"]}),
            )
            for path, value in lookups:
                try:
                    if _read_local_index_json(path, limit=1024 * 1024) == value:
                        continue
                except (OSError, ValueError):
                    pass
                _atomic_local_index_write(path, _json_text(value).encode("utf-8"))
    except Exception as exc:
        _diagnostic_warning("Local catalog index write failed", exc)


def _prepare_catalog_scan_index(
    state: Dict[str, Any],
    *,
    normalized: bool = False,
) -> None:
    """Verify and persist scan facts on the filesystem worker, never the host loop.

    The identity supplied by a live widget edit is not write authority.  Confirm
    it against the actual project here; the read path independently verifies
    the catalog, project, manifest, folder signature and contained asset paths.
    A replaced project gets a different local filename, so a late old worker
    cannot overwrite that replacement's index.
    """

    normalized_state = state if normalized else _normalize_state(state)
    root_text = _clean(normalized_state.get("project_root"))
    identity = _valid_project_cache_uid(normalized_state.get("project_cache_uid"))
    if not root_text or not identity or _clean(normalized_state.get("error")):
        return
    try:
        if _project_cache_uid(Path(root_text)) != identity:
            return
        _write_catalog_index(normalized_state, normalized=True)
    except Exception as exc:
        # A local cache failure must not turn a successful catalog into an
        # offline/error result or delay the host loop with a retry.
        _diagnostic_warning("Local catalog index preparation failed", exc)


def _read_catalog_index(
    project_root: Any,
    previous_state: Dict[str, Any],
) -> Dict[str, Any] | None:
    """Adopt a local index only when project identity and manifest still match."""

    root_text = _clean(project_root)
    if not root_text:
        return None
    try:
        index_path = _catalog_index_path(root_text)
        raw, legacy = _read_index_or_legacy(index_path)
        expected_catalog_root = _project_root_text(
            previous_state.get("catalog_root")
        ).replace("\\", "/")
        if (
            not isinstance(raw, dict)
            or raw.get("schema") != _ASSET_CATALOG_INDEX_SCHEMA
            or raw.get("version") != _ASSET_CATALOG_INDEX_VERSION
            or _project_uid(Path(_clean(raw.get("project_root"))))
            != _clean(raw.get("project_uid"))
            or not expected_catalog_root
        ):
            return None
        catalog = _discover_project_catalog(expected_catalog_root)
        selected = _match_catalog_project(
            catalog["projects"],
            previous_path=root_text,
            previous_uid=raw.get("project_uid"),
            previous_project_id=raw.get("project_id"),
        )
        if selected is None:
            return None
        resolved_root = _resolve_image_path(Path(_clean(selected.get("path"))))
        if (
            _clean(raw.get("project_id")) != _project_id(resolved_root)
            or _clean(raw.get("project_uid")) != _project_uid(resolved_root)
            or _clean(raw.get("project_cache_uid"))
            != _project_cache_uid(resolved_root)
            or _clean(raw.get("manifest_signature"))
            != _asset_manifest_signature(resolved_root)
        ):
            return None
        records = _read_asset_manifest(resolved_root, signature=raw["manifest_signature"])
        # A local file cannot establish live inventory. Even an immediately
        # added file may share its directory's timestamp on NTFS or SMB.
        # Warm in-process restores take the verified snapshot path above.
        folders, paths, metadata = _catalog_file_inventory(
            resolved_root, incremental=True, full=True,
            manifest_signature=raw["manifest_signature"], records=records)
        if _clean(raw.get("folder_signature")) != _folder_metadata_signature_from_inventory(
            resolved_root, folders, paths, metadata=metadata
        ):
            return None
        verified_paths = set(paths) - _legacy_import_originals(resolved_root, paths, records)
        stems = Counter(path.stem.casefold() for path in paths)
        assets = raw.get("assets")
        if not isinstance(assets, list) or len(assets) > MAX_ASSETS:
            return None
        for asset in assets:
            if not isinstance(asset, dict):
                return None
            relative_text = _clean(asset.get("relative_path")).replace("\\", "/")
            relative = Path(relative_text)
            if (
                not relative_text
                or relative.is_absolute()
                or bool(relative.drive)
                or ".." in relative.parts
                or relative.suffix.casefold() not in IMAGE_EXTENSIONS
                or _clean(asset.get("asset_library_id"))
                != _asset_library_id(_project_id(resolved_root), relative.as_posix())
            ):
                return None
            resolved_asset = resolved_root / relative
            if resolved_asset not in verified_paths:
                return None
            if metadata[resolved_asset].st_size > 65536 and not _clean(asset.get("catalog_file_stamp")).startswith("v2:"):
                return None
            asset["path"] = str(resolved_asset).replace("\\", "/")
            _restore_manifest_registration(asset, resolved_root, relative, records, stems)
            asset["thumbnail_url"] = ""
        if {Path(asset["path"]) for asset in assets} != verified_paths:
            return None
        _suggest_registration_names(assets, manifest_records=records.values())
        indexed = dict(previous_state)
        indexed.update(raw)
        indexed["catalog_root"] = catalog["catalog_root"]
        indexed["projects"] = catalog["projects"]
        indexed["project_root"] = str(resolved_root).replace("\\", "/")
        indexed["catalog_root"] = catalog["catalog_root"]
        merged = _merge_scan_with_state(indexed, previous_state)
        merged["scan_revision"] = _non_negative_int(
            previous_state.get("scan_revision")
        )
        if legacy:
            _write_catalog_index(merged, normalized=True)
        return merged
    except Exception:
        return None


def _state_catalog_is_current(state: Dict[str, Any], catalog_root: Any = None) -> bool:
    """Compare with the verified session in memory, including its catalog boundary."""
    key = _session_catalog_key("catalog", state.get("project_root"))
    requested = _session_catalog_key("projects", catalog_root or state.get("catalog_root"))
    with _SHARED_CATALOG_CACHE_LOCK:
        pinned = _CATALOG_READS.get(key)
        roster = _CATALOG_READS.get(requested)
    if pinned is None or pinned.exception() is not None:
        return False
    facts = pinned.result()
    canonical = _session_catalog_key("projects", facts["catalog_root"])
    if requested != canonical:
        # A Windows short path can be expanded during discovery. Only accept
        # this spelling if discovery already verified its destination in this session.
        if roster is None or roster.exception() is not None:
            return False
        if _session_catalog_key("projects", roster.result()["catalog_root"]) != canonical:
            return False
    return all(state.get(field) == facts.get(field) for field in
               ("project_uid", "project_cache_uid", "manifest_signature", "folder_signature"))


def _state_project_belongs_to_catalog(
    state: Dict[str, Any],
    catalog_root: Any,
) -> bool:
    """Reject a valid old project after PROJECT_ROOT switches catalogs."""

    project_text = _clean(state.get("project_root"))
    catalog_text = _project_root_text(catalog_root)
    if not project_text or not catalog_text:
        return False
    try:
        project = _resolve_image_path(Path(_project_root_text(project_text)))
        catalog = _resolve_image_path(Path(catalog_text))
        if project == catalog or project.parent == catalog:
            return True
        try:
            parts = project.relative_to(catalog).parts
        except ValueError:
            return False
        keys = tuple(part.casefold() for part in parts)
        # One direct show/Ai_Ct_image boundary. Retired saved addresses are
        # replaced before this check; unrelated descendants stay out of scope.
        return bool(
            (len(keys) == 2 and keys[1] == "ai_ct_image")
            or (len(keys) == 1 and keys[0] == "ai_ct_image"
                and _project_id(project).casefold() == catalog.name.casefold())
        )
    except Exception:
        return False


def _project_switch_preview_baseline(state: Dict[str, Any], project_path: Any) -> Dict[str, Any]:
    """A project picker request carries the outgoing project's cache identity."""
    requested = _project_root_text(project_path).casefold()
    if not requested or _project_root_text(state.get("project_root")).casefold() != requested:
        return state
    current_uid = _clean(state.get("project_uid"))
    for project in state.get("projects", ()):
        if _project_root_text(project.get("path")).casefold() == requested:
            destination_uid = _clean(project.get("project_uid"))
            if destination_uid and destination_uid != current_uid:
                return {**state, "project_cache_uid": ""}
            break
    return state


def _select_catalog_project(
    state: Dict[str, Any],
    project_path: Any,
) -> Dict[str, Any]:
    normalized = _normalize_state(state)
    requested = _clean(project_path).replace("\\", "/")
    selected = next(
        (
            item
            for item in normalized["projects"]
            if _clean(item.get("path")).casefold() == requested.casefold()
        ),
        None,
    )
    if selected is None:
        raise ValueError("Selected project is outside the enumerated project catalog.")
    if (Path(normalized["catalog_root"]) == Path(PRODUCTION_PROJECTS_ROOT)
            and not _state_project_belongs_to_catalog(
                {"project_root": selected["path"]}, PRODUCTION_PROJECTS_ROOT,
            )):
        raise ValueError("Selected project is outside the production project catalog.")
    catalog = {
        "catalog_root": normalized["catalog_root"],
        "projects": normalized["projects"],
    }
    baseline = _project_switch_preview_baseline(normalized, requested)
    merged = _read_selected_image_catalog(catalog, selected, baseline)
    merged["selected_main_type"] = ""
    merged["selected_sub_type"] = ""
    merged["selected_source_view"] = "project"
    merged["selected_folder_path"] = ""
    merged["expanded_folders"] = ["$root", "$default"]
    return _normalize_state(merged)


class _CgtProjectInUse(ValueError):
    """Existing authored work cannot be reassigned by a catalog selection."""


def _cgt_image_project(projects, entity):
    """Use the project code, never a display alias, database or guessed folder."""
    key = _project_identity_key(entity)
    matches = [row for row in projects if key and _project_identity_key(row.get("project_id")) == key]
    if len(matches) != 1 or not _clean(matches[0].get("path")):
        return None
    return matches[0]


def _cgt_project_identity(row):
    return _hmb_shot_routing.hierarchy_project_key({"project_root": row["path"]})


def _read_cgt_image_project(target):
    """Resolve the chosen project again on the worker, without a saved/offline fallback."""
    catalog = _discover_shared_image_projects(PRODUCTION_PROJECTS_ROOT, refresh=True)
    selected = _cgt_image_project(catalog["projects"], target["project_id"])
    if (not selected or _cgt_project_identity(selected) != _cgt_project_identity(target)
            or not _state_project_belongs_to_catalog({"project_root": selected["path"]}, PRODUCTION_PROJECTS_ROOT)):
        raise ValueError("이미지 프로젝트 경로가 변경되었습니다.")
    facts = _read_verified_image_catalog(catalog, selected, {}, recheck=True)
    if (facts.get("error") or not facts.get("project_uid")
            or facts["project_uid"] != selected["project_uid"]
            or _project_identity_key(facts["project_id"]) != _project_identity_key(selected["project_id"])
            or _hmb_shot_routing.hierarchy_project_key(facts) != _cgt_project_identity(selected)):
        raise ValueError("이미지 프로젝트를 확인할 수 없습니다.")
    return catalog, facts


def _is_local_shot_confirmation(stored_binding, command):
    """A pure reorder grants no new CGT access and changes no task or group."""
    if command["version"] != 2:
        return False
    binding = command["binding"]
    if not binding.get("cgt_scope"):
        return True
    if ("ordered_shot_uuids" not in command or command["removed_shot_uuids"]
            or command["removed_member_ids"] or not stored_binding):
        return False
    # Compare the persisted project, before any path-restoration projection.
    # Rebase has already restored current statuses on surviving task IDs.
    def unordered(value):
        return dict(value, revision=0, members={
            row["member_id"]: dict(row, selection_order=0) for row in value["members"]
        })
    return unordered(binding) == unordered(stored_binding)


def _apply_cgt_project_edit(current, command, target, catalog_read=None):
    """Rebase against the original project first. Publish only the final combined state."""
    if not target:
        return _hmb_shot_routing.apply_shot_hierarchy_edit(current, command)
    prior = current.get("shot_hierarchy") or {}
    rows = current["shot_routing"]["shots"]
    if (prior.get("cgt_account_id") or (prior.get("project_identity") and prior.get("members"))
            or current.get("scan_busy") or current.get("asset_registration_request")
            or current.get("asset_cleanup_request") or current.get("image_bash_workspace")
            or ((_hmb_shot_routing.hierarchy_project_key(current) or current.get("project_id"))
                and (len(rows) > 1 or any(r.get("name_is_custom") or r.get("selected_source_uids")
                                         or r.get("media_count") for r in rows)
                     or any(a.get("selected") or a.get("source_kind") == "user" for a in current["assets"])))):
        raise _CgtProjectInUse("기존 프로젝트에 작업 중인 샷이나 미디어가 있습니다.")
    # A previously unscoped manual group adopts its first project with the
    # confirmed edit's single revision. Keep all native slot identities.
    projected = {**current, "project_root": target["path"], "project_id": target["project_id"],
                 "project_uid": target["project_uid"]}
    if prior:
        projected["shot_hierarchy"] = dict(prior, project_identity=_cgt_project_identity(target))
    if command.get("version") == 2:
        # The original owner was checked before resolving the target. Rebase
        # the validated command only onto the server's projected project.
        command = dict(command, expected_structure=_hmb_shot_routing.shot_hierarchy_edit_structure(projected),
                       expected_generation=projected["shot_routing"]["generation"])
    else:
        command = {key: value for key, value in command.items() if key != "expected_structure"}
    prepared = _hmb_shot_routing.apply_shot_hierarchy_edit(projected, command)
    if catalog_read is None:
        return prepared
    catalog, facts = catalog_read
    # Merge neutral filesystem facts into the *latest* node, not the worker's
    # starting snapshot, so a concurrent user import cannot disappear.
    expected_media = {row["shot_uuid"]: row["selected_source_uids"] for row in prepared["shot_routing"]["shots"]}
    prepared = _merge_scan_with_state(facts, {**current, "shot_routing": prepared["shot_routing"],
                                               "assets": prepared["assets"], "shot_hierarchy": prepared["shot_hierarchy"]})
    retained = {row["source_uid"] for row in prepared["assets"]}
    if (expected_media != {row["shot_uuid"]: row["selected_source_uids"] for row in prepared["shot_routing"]["shots"]}
            or any(a.get("source_kind") == "user" and a.get("source_uid") not in retained
                   for a in current["assets"])):
        raise _CgtProjectInUse("연결된 이미지를 유지할 수 없습니다.")
    prepared.update(catalog_root=catalog["catalog_root"], projects=catalog["projects"],
                    selected_main_type="", selected_sub_type="", selected_source_view="project",
                    selected_folder_path="", expanded_folders=["$root", "$default"], search="",
                    site_catalog_revision=facts.get("_site_catalog_revision", ""), cgt_work_start_notice={})
    _attach_published_catalog_thumbnails(prepared)
    return prepared


def _registration_identifier(value: Any, label: str) -> str:
    text = _clean(value)
    if not text:
        raise ValueError(f"{label} is required.")
    if len(text) > 256:
        raise ValueError(f"{label} exceeds 256 characters.")
    if any(ord(character) < 32 or ord(character) == 127 for character in text):
        raise ValueError(f"{label} contains unsupported control characters.")
    return text


def _registration_record(
    request: Dict[str, str],
    scanned_asset: Dict[str, Any],
) -> Dict[str, Any]:
    image_name = _registration_identifier(request.get("image_name"), "Image Name")
    asset_id = _registration_identifier(request.get("asset_id"), "Asset ID")
    requested_main_type = _clean(request.get("image_main_type"))
    requested_sub_type = _clean(request.get("image_sub_type"))
    taxonomy = _normalize_image_taxonomy_fields({
        "image_main_type": requested_main_type,
        "image_sub_type": requested_sub_type,
        "custom_source_type": request.get("custom_source_type"),
    })
    custom_source_type = taxonomy["custom_source_type"]
    if len(custom_source_type) > 256:
        raise ValueError("Custom Main Type exceeds 256 characters.")
    if any(
        ord(character) < 32 or ord(character) == 127
        for character in custom_source_type
    ):
        raise ValueError("Custom Main Type contains unsupported control characters.")
    relative_text = _clean(scanned_asset.get("relative_path")).replace("\\", "/")
    return {
        "path": relative_text,
        "asset_id": asset_id,
        "image_name": image_name,
        "image_main_type": taxonomy["image_main_type"],
        "image_sub_type": taxonomy["image_sub_type"],
        "source_type": taxonomy["source_type"],
        "custom_source_type": custom_source_type,
        "scope": taxonomy["scope_candidate"],
    }


def _registration_folder_path(project_root: Path, folder_value: Any) -> Path:
    """Resolve one existing project folder without creating or following redirects."""
    folder_text = _clean(folder_value).replace("\\", "/").strip("/")
    parts = [part for part in folder_text.split("/") if part]
    if folder_text == "$default":
        parts = []
    elif not parts:
        raise ValueError("Select an existing Asset Folder before registering.")
    if any(part in {".", ".."} for part in parts):
        raise ValueError("Project Folder contains an unsafe path segment.")
    if Path(folder_text).is_absolute() or re.match(r"^[A-Za-z]:", folder_text):
        raise ValueError("Project Folder must be relative to the selected project.")
    resolved_root = _resolve_image_path(project_root)
    destination = resolved_root.joinpath(*parts)
    try:
        resolved_destination = _resolve_image_path(destination)
        resolved_destination.relative_to(resolved_root)
    except Exception as exc:
        raise ValueError("Project Folder resolves outside the selected project.") from exc
    if not resolved_destination.is_dir():
        raise ValueError("Select an existing Project Folder before registering.")
    current = resolved_destination
    while current != resolved_root:
        if _is_reparse_point(current):
            raise ValueError("Project Folder cannot be a symlink or reparse point.")
        current = current.parent
    return resolved_destination


def _resolve_import_file_reference(value: str, *, workflow=None) -> Path | None:
    """Resolve a server-local path, including Griptape project macros."""
    text = _decode_file_uri(value)
    if _IMPORT_FILE_MACRO.search(text):
        try:
            from griptape_nodes.files.file import File  # type: ignore

            file = File(text, workflow=workflow) if workflow is not None else File(text)
            text = file.resolve()
        except Exception:
            return None
    try:
        return _resolve_image_path(Path(_relocate_image_project_path(text)).expanduser())
    except Exception:
        return None


def _local_import_source(asset: Dict[str, Any], media_value: Any) -> Path | None:
    artifact_value = _artifact_field(media_value, "value")
    candidates = [
        asset.get("path"),
        media_value if isinstance(media_value, (str, Path)) else "",
        artifact_value if isinstance(artifact_value, (str, Path)) else "",
    ]
    for raw in candidates:
        text = _clean(raw)
        if not text or text.startswith(("data:image/", "http://", "https://", "blob:")):
            continue
        resolved = _resolve_import_file_reference(text)
        if resolved is None:
            continue
        if (
            resolved.is_file()
            and resolved.suffix.casefold() in IMAGE_EXTENSIONS
            and not _is_reparse_point(resolved)
        ):
            try:
                if resolved.stat().st_size > MAX_IMPORT_BYTES:
                    raise ValueError(
                        f"Imported image exceeds the {MAX_IMPORT_BYTES // (1024 * 1024)} MiB limit."
                    )
            except OSError as exc:
                raise ValueError(f"Unable to read imported image: {exc}") from exc
            return resolved
    return None


def _import_media_bytes(media_value: Any) -> bytes | None:
    artifact_value = _artifact_field(media_value, "value")
    if isinstance(media_value, (bytes, bytearray)):
        payload = bytes(media_value)
    elif isinstance(artifact_value, (bytes, bytearray)):
        payload = bytes(artifact_value)
    else:
        embedded = _artifact_field(media_value, "base64")
        if callable(embedded):
            try:
                embedded = embedded()
            except Exception as exc:
                raise ValueError(f"Unable to read imported image payload: {exc}") from exc
        if not isinstance(embedded, str) and isinstance(media_value, str):
            embedded = media_value if media_value.startswith("data:image/") else None
        if not isinstance(embedded, str) or not embedded.strip():
            return None
        encoded = embedded.split(",", 1)[1] if embedded.startswith("data:") and "," in embedded else embedded
        encoded = re.sub(r"\s+", "", encoded)
        if len(encoded) > MAX_IMPORT_BASE64_CHARS:
            raise ValueError(
                f"Imported image exceeds the {MAX_IMPORT_BYTES // (1024 * 1024)} MiB limit."
            )
        try:
            payload = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise ValueError("Imported image payload is not valid base64 data.") from exc
    if not payload:
        return None
    if len(payload) > MAX_IMPORT_BYTES:
        raise ValueError(
            f"Imported image exceeds the {MAX_IMPORT_BYTES // (1024 * 1024)} MiB limit."
        )
    return payload


def _safe_import_filename(
    asset: Dict[str, Any],
    media_value: Any,
    local_source: Path | None,
) -> str:
    artifact_name = _clean(
        _artifact_field(media_value, "name")
        or _artifact_field(media_value, "filename")
    )
    extension = (
        local_source.suffix.casefold()
        if local_source is not None
        else Path(artifact_name).suffix.casefold()
        if artifact_name
        else _clean(asset.get("extension")).casefold()
    )
    if extension not in IMAGE_EXTENSIONS:
        extension = ".png"
    original_name = (
        local_source.name
        if local_source is not None
        else Path(artifact_name).name
        if artifact_name
        else f"{_clean(asset.get('image_name')) or 'Imported Image'}{extension}"
    )
    stem = Path(original_name).stem
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", stem).strip(" .")
    if not stem:
        stem = "Imported_Image"
    if stem.casefold() in {
        "con", "prn", "aux", "nul", "com1", "com2", "com3", "com4", "com5",
        "com6", "com7", "com8", "com9", "lpt1", "lpt2", "lpt3", "lpt4",
        "lpt5", "lpt6", "lpt7", "lpt8", "lpt9",
    }:
        stem = f"_{stem}"
    return f"{stem[:180]}{extension}"


def _import_original(asset: Dict[str, Any], media_value: Any) -> tuple[Path | None, bytes | None]:
    """Resolve the connected file or the image bytes already supplied by its node."""
    source = _local_import_source(asset, media_value)
    if source is not None:
        return source, None
    if asset.get("media_ref_kind") in {"bytes", "embedded"}:
        payload = _import_media_bytes(media_value)
        if payload is not None:
            return None, payload
    raise ValueError("IMAGE_IMPORT_IN에 읽을 수 있는 원본 파일 또는 이미지 데이터를 연결하세요.")


def _copy_import_to_project(
    asset: Dict[str, Any],
    media_value: Any,
    project_root: Path,
    target_folder: Any,
    *,
    original: tuple[Path | None, bytes | None] | None = None,
) -> Path:
    target_parent = _registration_folder_path(project_root, target_folder)
    local_source, payload = original if original is not None else _import_original(asset, media_value)
    if local_source is not None:
        _verified_image_dimensions(local_source)
    else:
        _verified_image_dimensions(BytesIO(payload or b""))
    try:
        resolved_root = _resolve_image_path(project_root)
        resolved_folder = _resolve_image_path(target_parent)
        resolved_folder.relative_to(resolved_root)
    except Exception as exc:
        raise ValueError("Selected Asset Folder resolves outside the project.") from exc
    if not resolved_folder.is_dir() or _is_reparse_point(resolved_folder):
        raise ValueError(
            "Selected Asset Folder must be a regular directory inside the project."
        )
    filename = _safe_import_filename(asset, media_value, local_source)
    stem = Path(filename).stem
    extension = Path(filename).suffix.casefold()
    for number in range(1, 10001):
        candidate_name = filename if number == 1 else f"{stem}_{number}{extension}"
        destination = resolved_folder / candidate_name
        try:
            with destination.open("xb") as output:
                if local_source is not None:
                    with _open_shared_asset_read(local_source) as source:
                        shutil.copyfileobj(source, output, length=1024 * 1024)
                else:
                    output.write(payload or b"")
                output.flush()
                os.fsync(output.fileno())
            _verified_image_dimensions(destination)
            return destination
        except FileExistsError:
            continue
        except Exception as exc:
            cleanup_error: Exception | None = None
            try:
                destination.unlink(missing_ok=True)
            except Exception as cleanup_exc:
                cleanup_error = cleanup_exc
            if cleanup_error is not None:
                raise RuntimeError(
                    "Image copy failed and the incomplete destination could not be "
                    f"removed: {cleanup_error}"
                ) from exc
            raise
    raise ValueError("Unable to choose a unique filename in the selected Asset Folder.")


def _register_external_file(asset, media, root, folder, project_id, record):
    root = _resolve_image_path(root, strict=True)
    parent = _registration_folder_path(root, folder)
    source, payload = _import_original(asset, media)
    if source is not None and (_is_shared_unc_path(source) or source.is_relative_to(Path(PRODUCTION_PROJECTS_ROOT))):
        source = require_registered_shared_image(source)
    embedded_digest = hashlib.sha256(payload).digest() if payload is not None else None
    filename = Path(_safe_import_filename(asset, media, source))
    numbered_name = re.compile(re.escape(filename.stem) + r"_[1-9][0-9]*" + re.escape(filename.suffix), re.I)
    # Choose or create the file and claim its registration in one shared
    # writer turn. A second workstation must see the first one's decision.
    with _asset_manifest_lock(root), _asset_manifest_process_lock(root):
        records = _read_asset_manifest(root)
        candidates = []
        for prior in records.values():
            origin = prior.get("import_source_uid")
            if not origin:
                continue
            relative = _manifest_asset_relative_path(root, prior)
            candidate = root / relative
            if candidate.parent == parent and (origin == record["import_source_uid"] or numbered_name.fullmatch(candidate.name)):
                candidates.append(candidate)
        # Colleagues may mount the same input at different drive letters.
        # Path-derived import IDs can differ even when the destination name
        # and all source bytes agree.
        candidates.append(parent / filename)
        destination = None
        for candidate in dict.fromkeys(candidates):
            if not candidate.is_file() or _is_reparse_point(candidate):
                continue
            if candidate == source:
                destination = candidate
                break
            if source is not None:
                left, right = _file_content_key(source), _file_content_key(candidate)
                same = left[1] == right[1] and _image_content_digest(*left) == _image_content_digest(*right)
            else:
                same = embedded_digest == _image_content_digest(*_file_content_key(candidate))
            if same:
                destination = candidate
                break
        if destination is None and source is not None and source.parent.samefile(parent):
            destination = parent / source.name
        created = destination is None
        if created:
            destination = _copy_import_to_project(asset, media, root, folder, original=(source, payload))
        try:
            relative = destination.relative_to(root).as_posix()
            path, relative, _ = _resolve_project_asset_file(root, project_id, relative, allow_user_import_path=False)
            dimensions = _verified_image_dimensions(path)
            existing = records.get(relative.casefold())
            if existing is None:
                record["path"] = relative
                _write_asset_manifest_record_locked(root, record)
            else:
                # Keep the original author's metadata and edit permissions.
                record = existing
        except Exception:
            if created:
                destination.unlink(missing_ok=True)
            raise
    return relative, record, dimensions


def _resolve_project_asset_file(
    project_root: Path,
    project_id: str,
    relative_value: Any,
    expected_library_id: Any = "",
    *,
    allow_user_import_path: bool = True,
    verified_file_facts: Dict[str, tuple[Path, int, int, str]] | None = None,
    project_cache_uid: str = "",
    site_scopes: dict | None = None,
    include_media_signature: bool = True,
) -> tuple[Path, str, str]:
    """Resolve one exact image row, optionally fingerprinting its contents."""

    relative_text = _clean(relative_value).replace("\\", "/").strip("/")
    site, site_rel = _site_location(relative_text)
    if site != "hq":
        scope = site_scopes.get(site) if site_scopes is not None else None
        if scope is None:
            physical = _site_root(project_root, get_site_settings(project_root), site)
            scope = (physical, _project_cache_uid(physical))
            if site_scopes is not None:
                site_scopes[site] = scope
        physical, uid = scope
        resolved, physical_rel, signature = _resolve_project_asset_file(
            physical, _site_project_key(project_id, site), site_rel, expected_library_id,
            allow_user_import_path=allow_user_import_path, verified_file_facts=verified_file_facts,
            project_cache_uid=uid, include_media_signature=include_media_signature)
        return resolved, f"site:{site}/{physical_rel}", signature
    relative_path = Path(relative_text)
    parts = [part for part in relative_path.parts if part]
    if (
        not parts
        or relative_path.is_absolute()
        or re.match(r"^[A-Za-z]:", relative_text)
        or any(part in {".", ".."} or part.startswith(".") for part in parts)
    ):
        raise ValueError("The image path is not a safe project-relative file.")
    if relative_path.suffix.casefold() not in IMAGE_EXTENSIONS:
        raise ValueError("The selected project file is not a supported image.")
    if not allow_user_import_path and _is_user_import_relative_path(relative_text):
        raise ValueError("External or User Import images cannot be registered in place.")
    resolved_root = _resolve_image_path(project_root)
    try:
        resolved = _resolve_image_path(resolved_root.joinpath(*parts))
        canonical_relative = resolved.relative_to(resolved_root).as_posix()
    except Exception as exc:
        raise ValueError("The image resolves outside the selected project.") from exc
    if canonical_relative.casefold() != relative_text.casefold():
        raise ValueError("The image path changed while the operation was pending.")
    if not resolved.is_file() or _is_reparse_point(resolved):
        raise ValueError("The image file changed or is no longer available.")
    current = resolved.parent
    while current != resolved_root:
        if _is_reparse_point(current):
            raise ValueError("Image paths cannot traverse a symlink or reparse point.")
        current = current.parent
    library_id = _asset_library_id(project_id, canonical_relative)
    expected_id = _clean(expected_library_id)
    if expected_id and library_id != expected_id:
        raise ValueError("The image identity changed while the operation was pending.")
    if not include_media_signature:
        return resolved, canonical_relative, ""
    facts = _asset_file_facts(
        resolved,
        project_uid=project_cache_uid or _project_cache_uid(resolved_root),
        relative_path=canonical_relative,
    )
    if verified_file_facts is not None:
        verified_file_facts[library_id] = facts
    _resolved, _size, _mtime_ns, media_signature = facts
    return resolved, canonical_relative, media_signature


def resolve_image_asset_canvas_original(root: str, project_id: str, relative_path: str, identity: str) -> Path:
    if not _state_project_belongs_to_catalog({"project_root": root}, PRODUCTION_PROJECTS_ROOT):
        raise ValueError("현재 프로젝트의 원본 이미지를 찾을 수 없습니다.")
    original, _, _ = _resolve_project_asset_file(Path(root), project_id, relative_path, identity,
        include_media_signature=False)
    return original


def resolve_generator_catalog_canvas_original(root: str, project_id: str, relative_path: str, identity: str) -> Path:
    """Limit image-generation reuse to an exact production catalog or its verified site."""
    production = Path(PRODUCTION_PROJECTS_ROOT)
    project_root = Path(_relocate_image_project_path(root))
    if not project_root.is_absolute() or not project_root.is_relative_to(production):
        raise ValueError("연결한 이미지가 프로젝트 이미지 카탈로그에 속하지 않습니다.")
    parts = project_root.relative_to(production).parts
    if (len(parts) != 2 or parts[1].casefold() != "ai_ct_image" or parts[0].startswith(".") or ":" in parts[0]
            or _project_identity_key(project_id) != _project_identity_key(_project_id(project_root))
            or any(_is_reparse_point(path) for path in (production, project_root.parent, project_root))):
        raise ValueError("연결한 이미지가 프로젝트 이미지 카탈로그에 속하지 않습니다.")
    site, relative = _site_location(relative_path)
    if (not re.fullmatch(r"[A-Za-z0-9_-]+", site)
            or any(not part or part.startswith(".") or ":" in part or re.search(r"[\x00-\x1f\x7f]", part)
                for part in relative.split("/"))):
        raise ValueError("연결한 이미지의 원본 경로를 확인해 주세요.")
    return resolve_image_asset_canvas_original(str(project_root), project_id, relative_path, identity)


def resolve_legacy_image_asset_canvas_original(source: str) -> Path | None:
    """Revalidate an old canvas loader saved before its catalog marker was retained."""
    if not source or any(part in {".", ".."} for part in source.replace("\\", "/").split("/")):
        return None
    root = Path(PRODUCTION_PROJECTS_ROOT)
    path = Path(_relocate_image_project_path(source))
    if not path.is_absolute() or not path.is_relative_to(root):
        return None
    parts = path.relative_to(root).parts
    if len(parts) < 3 or parts[1].casefold() != "ai_ct_image":
        return None
    project_root = root.joinpath(*parts[:2])
    relative = Path(*parts[2:]).as_posix()
    project_id = _project_id(project_root)
    return resolve_generator_catalog_canvas_original(str(project_root), project_id, relative, _asset_library_id(project_id, relative))


def _registered_project_asset_row(
    *,
    project_root: Path,
    project_id: str,
    project_cache_uid: str,
    relative_text: str,
    manifest_record: Dict[str, Any],
    previous_asset: Dict[str, Any] | None = None,
    selected: bool = False,
    selection_order: int = 0,
    verified_dimensions: tuple[int, int] | None = None,
    hydrate_thumbnail: bool = False,
) -> Dict[str, Any]:
    """Build the authoritative row for one committed manifest record."""

    # ``asset_project_uid`` remains the logical routing identity used by Shot
    # contracts.  ``project_cache_uid`` is deliberately separate and exists
    # only to isolate/reuse catalog and thumbnail caches safely.
    project_uid = _project_uid(project_root)
    path, canonical_relative, media_signature = _resolve_project_asset_file(
        project_root,
        project_id,
        relative_text,
        allow_user_import_path=False,
    )
    taxonomy = _normalize_image_taxonomy_fields(manifest_record)
    previous = previous_asset if isinstance(previous_asset, dict) else {}
    width, height = (
        verified_dimensions
        if verified_dimensions is not None
        else _asset_dimensions(path)
    )
    library_id = _asset_library_id(project_id, canonical_relative)
    thumbnail_url = (
        _asset_thumbnail_url_for_media(path, library_id, media_signature)
        if hydrate_thumbnail
        else _clean(previous.get("thumbnail_url"))
        if (
            _clean(previous.get("media_signature")) == media_signature
            and _thumbnail_url_is_live(
                previous.get("media_signature"),
                previous.get("thumbnail_url"),
            )
        )
        else ""
    )
    if thumbnail_url:
        try:
            _resolved, _size, _mtime_ns, hydrated_signature = _asset_file_facts(
                path,
                project_uid=project_cache_uid,
                relative_path=canonical_relative,
            )
            if hydrated_signature != media_signature:
                thumbnail_url = ""
        except Exception:
            thumbnail_url = ""
    return {
        "asset_library_id": library_id,
        "source_uid": f"project:{library_id}",
        "source_kind": "project",
        "import_source_uid": _clean(manifest_record.get("import_source_uid")),
        "asset_project_uid": project_uid,
        "asset_id": _clean(manifest_record.get("asset_id")) or path.stem,
        "image_name": _clean(
            manifest_record.get("image_name") or manifest_record.get("name")
        )
        or path.stem,
        "path": str(path).replace("\\", "/"),
        "thumbnail_url": thumbnail_url,
        "media_signature": media_signature,
        "relative_path": canonical_relative,
        "extension": path.suffix.casefold(),
        "width": max(0, int(width)),
        "height": max(0, int(height)),
        "image_main_type": taxonomy["image_main_type"],
        "image_sub_type": taxonomy["image_sub_type"],
        "source_type": taxonomy["source_type"],
        "custom_source_type": taxonomy["custom_source_type"],
        "scope_candidate": taxonomy["scope_candidate"],
        "color_pick_candidates": taxonomy["color_pick_candidates"],
        "registered": True,
        "selected": bool(selected),
        "selection_order": (
            _non_negative_int(selection_order) if bool(selected) else 0
        ),
        "import_index": 0,
        "media_ref_kind": "path",
        "connected": True,
    }


def _remap_shot_routing_source_uid(
    state: Dict[str, Any],
    old_source_uid: Any,
    new_source_uid: Any,
) -> None:
    """Replace one Add source identity in-place across every Shot."""

    old_uid = _clean(old_source_uid)
    new_uid = _clean(new_source_uid)
    if not old_uid or not new_uid or old_uid == new_uid:
        return
    workspace = copy.deepcopy(state.get("image_bash_workspace") or {})
    if workspace and any(row["source_uid"] == old_uid for row in workspace.get("instances", [])):
        for row in workspace["instances"]:
            if row["source_uid"] == old_uid:
                row["source_uid"] = new_uid
        workspace["revision"] = min(MAX_UI_EDIT_REVISION, _non_negative_int(workspace.get("revision")) + 1)
        state["image_bash_workspace"] = workspace
    routing = copy.deepcopy(state.get("shot_routing"))
    if not isinstance(routing, dict):
        return
    changed_any = False
    raw_shots = routing.get("shots")
    if not isinstance(raw_shots, list):
        return
    for shot in raw_shots:
        if not isinstance(shot, dict):
            continue
        raw_uids = shot.get("selected_source_uids")
        if not isinstance(raw_uids, list) or old_uid not in {
            _clean(item) for item in raw_uids
        }:
            continue
        remapped: List[str] = []
        for raw_uid in raw_uids:
            uid = _clean(raw_uid)
            if not uid:
                continue
            if uid == new_uid:
                # If both identities somehow exist, the old row's exact slot
                # owns the durable replacement and this duplicate is retired.
                continue
            candidate = new_uid if uid == old_uid else uid
            if candidate not in remapped:
                remapped.append(candidate)
            if len(remapped) >= MAX_SHOT_IMAGES:
                break
        shot["selected_source_uids"] = remapped
        shot["revision"] = _non_negative_int(shot.get("revision")) + 1
        shot["media_count"] = min(
            len(remapped),
            _non_negative_int(shot.get("media_count")),
        )
        shot["metadata_sha256"] = ""
        shot["media_sha256"] = ""
        changed_any = True
    if changed_any:
        routing["generation"] = max(
            1,
            _non_negative_int(routing.get("generation")) + 1,
        )
        state["shot_routing"] = routing


def _apply_asset_registration(
    state: Dict[str, Any],
    request_value: Any,
    import_media_by_uid: Dict[str, Any] | None = None,
    *,
    normalized: bool = False,
) -> Dict[str, Any]:
    """Serialize this client's Add with its project refresh and patch only that row."""
    if not normalized:
        state = _normalize_state(state)
    root = state.get("project_root")
    with _site_mutation_lock(root):
        settings = get_site_settings(root, fresh=True)
        expected = _clean(request_value.get("site_settings_revision")) if isinstance(request_value, dict) else ""
        if (expected or settings.get("links") or settings.get("write_site_id") != "hq") and expected != settings["revision"]:
            raise ValueError("등록 폴더 설정이 바뀌었습니다. 현재 프로젝트에서 등록 창을 다시 여세요.")
        return _apply_asset_registration_for_site(state, request_value, import_media_by_uid)


def _apply_asset_registration_for_site(state, request_value, import_media_by_uid):
    key = _session_catalog_key("catalog", state.get("project_root"))
    with _catalog_session_lock(key):
        # A user can press Add on the local preview before startup reaches this
        # project. Join or perform the same one-time authoritative read before
        # granting registration authority. Never promote a saved node's rows.
        with _SHARED_CATALOG_CACHE_LOCK:
            pinned = _CATALOG_READS.get(key)
        if pinned is None:
            _load_project_catalog(state.get("catalog_root"), state)
            with _SHARED_CATALOG_CACHE_LOCK:
                pinned = _CATALOG_READS.get(key)
        if pinned is None or pinned.exception() is not None:
            raise ValueError("프로젝트의 서버 등록부를 확인할 수 없습니다. 새로고침 후 등록하세요.")
        result = _commit_asset_registration(state, request_value, import_media_by_uid)
        library_id = result["asset_registration_result"]["asset_library_id"]
        row = next(asset for asset in result["assets"] if asset["asset_library_id"] == library_id)
        snapshot = dict(pinned.result())
        rows = list(snapshot["assets"])
        clean_row = dict(row, selected=False, selection_order=0)
        index = next((i for i, item in enumerate(rows) if item["asset_library_id"] == library_id), len(rows))
        if index == len(rows):
            rows.append(clean_row)
            # Add can commit from a preview before the folder scan finishes.
            # Publish only this verified file's ancestors, never the rest of the preview.
            folder = clean_row["relative_path"].rpartition("/")[0]
            if folder and folder not in snapshot["folders"]:
                snapshot["folders"] = _normalize_folder_paths(snapshot["folders"], [clean_row])
        else:
            rows[index] = clean_row
        snapshot.update(assets=rows, manifest_signature=result["manifest_signature"])
        complete = Future()
        complete.set_result(snapshot)
        with _SHARED_CATALOG_CACHE_LOCK:
            _CATALOG_READS[key] = complete
        _prepare_catalog_scan_index(snapshot, normalized=True)
        return result


def _commit_asset_registration(
    normalized: Dict[str, Any], request_value: Any, import_media_by_uid: Dict[str, Any] | None,
) -> Dict[str, Any]:
    """Commit and hydrate one row from the normalized registration snapshot."""
    request = _normalize_asset_registration_request(request_value)
    if not request:
        raise ValueError("Asset registration request is incomplete.")
    project_root_text = _clean(normalized.get("project_root")).replace("\\", "/")
    project_uid = _clean(normalized.get("project_uid"))
    if not project_root_text or not project_uid:
        raise ValueError("Select a project before registering an image asset.")
    if request.get("project_uid") != project_uid:
        raise ValueError("The asset registration request belongs to a stale project.")

    catalog = _discover_shared_image_projects(normalized.get("catalog_root"))
    selected_project = next(
        (
            item
            for item in catalog["projects"]
            if _clean(item.get("path")).casefold() == project_root_text.casefold()
            and _clean(item.get("project_uid")) == project_uid
        ),
        None,
    )
    if selected_project is None:
        raise ValueError("The selected project is outside the active project catalog.")

    request_source_kind = request.get("source_kind", "project")
    selected_root = _resolve_image_path(Path(selected_project["path"]))
    if (not _state_project_belongs_to_catalog(normalized, catalog["catalog_root"])
            or _is_reparse_point(Path(selected_project["path"]))
            or _clean(normalized.get("project_cache_uid")) != _project_cache_uid(selected_root)):
        raise ValueError("The selected image project changed; refresh before registering.")
    settings = get_site_settings(selected_root)
    writer = settings["write_site_id"]
    action = request["action"]
    explicit_site = request["target_site_id"] if request_source_kind == "user" else ""
    site, site_rel = _site_location(request.get("relative_path") if request_source_kind == "project"
                                    else request.get("target_folder"))
    if explicit_site and site != explicit_site:
        raise ValueError("선택한 에셋 폴더를 다시 확인하세요.")
    write_root = selected_root
    project_id = _clean(selected_project["project_id"])
    write_project_id = project_id
    if site != "hq":
        write_root = _site_root(selected_root, settings, site)
        write_project_id = _site_project_key(project_id, site)
    registered_library_id = request["asset_library_id"]
    registration_message = ""
    source_selection = False
    source_selection_order = 0
    registered_row: Dict[str, Any]
    source_index = -1

    if request_source_kind == "project":
        matches = [
            (index, asset)
            for index, asset in enumerate(normalized["assets"])
            if _clean(asset.get("asset_library_id"))
            == request.get("asset_library_id")
            and _clean(asset.get("source_kind")) == "project"
            and _non_negative_int(asset.get("import_index")) == 0
        ]
        if len(matches) > 1:
            raise ValueError("The image file changed or no longer belongs to this project.")
        if matches:
            source_index, source_asset = matches[0]
        else:
            # A file may appear after the last metadata refresh. Its stable
            # project-relative identity is sufficient to validate this exact
            # Add without falling back to a whole-project walk.
            source_index = len(normalized["assets"])
            source_asset = {
                "asset_library_id": request["asset_library_id"],
                "source_uid": f"project:{request['asset_library_id']}",
                "source_kind": "project",
                "relative_path": request.get("relative_path"),
                "registered": False,
                "selected": False,
                "selection_order": 0,
            }
        if action == "add" and bool(source_asset.get("registered")):
            raise ValueError(
                "This image asset is already registered and cannot be edited. "
                "Only unregistered assets can be added."
            )
        relative_text = _clean(source_asset.get("relative_path")).replace("\\", "/")
        if relative_text.casefold() != request.get("relative_path", "").casefold():
            raise ValueError("The image path changed while the registration window was open.")
        source_path, relative_text, _media_signature = _resolve_project_asset_file(
            write_root,
            write_project_id,
            site_rel if site != "hq" else relative_text,
            request.get("asset_library_id"),
            allow_user_import_path=False,
        )
        # Add checks duplicate paths, names and IDs against the current manifest
        # under the shared writer lock. Avoid an extra unlocked read of the share.
        if action != "add":
            current_record = _read_asset_manifest(write_root).get(relative_text.casefold())
            if not current_record or _editable_registration_revision(current_record) != request["registration_revision"]:
                raise ValueError("등록한 계정만 수정하거나 삭제할 수 있습니다. 등록 정보가 바뀌었다면 새로고침하세요.")
        verified_dimensions = _verified_image_dimensions(source_path) if action != "delete" else None
        record = _registration_record(
            request,
            {"relative_path": relative_text},
        ) if action != "delete" else {"path": relative_text}
        registered_row = _registered_project_asset_row(
            project_root=write_root,
            project_id=write_project_id,
            project_cache_uid=_project_cache_uid(write_root),
            relative_text=relative_text,
            manifest_record=record,
            previous_asset=source_asset,
            selected=action != "delete" and bool(source_asset.get("selected")),
            selection_order=_non_negative_int(source_asset.get("selection_order")),
            verified_dimensions=verified_dimensions,
            hydrate_thumbnail=True,
        )
        if action == "add":
            manifest_path = _write_asset_manifest_record(write_root, record)
            registration_message = f"Registered in {manifest_path.name}."
        else:
            _write_asset_manifest_record(write_root, record, action=action, revision=request["registration_revision"])
            registration_message = "Registration updated." if action == "edit" else "Registration removed; the image file is kept."
            if action == "delete":
                registered_row["registered"] = False
            else:
                registered_row["import_source_uid"] = _clean(record.get("import_source_uid"))
    else:
        source_matches = [
            (index, asset)
            for index, asset in enumerate(normalized["assets"])
            if _clean(asset.get("asset_library_id")) == request["asset_library_id"]
            and _clean(asset.get("source_uid")) == request["source_uid"]
            and _clean(asset.get("source_kind")) == "user"
            and _non_negative_int(asset.get("import_index")) > 0
        ]
        if len(source_matches) != 1:
            raise ValueError("The external IMAGE_IMPORT_IN source changed or is unavailable.")
        source_index, source_asset = source_matches[0]
        requested_folder = _clean(request.get("target_folder")).replace("\\", "/").strip("/")
        available_folders = {
            _clean(folder).casefold(): _clean(folder)
            for folder in normalized.get("folders", [])
            if _clean(folder)
            and not _is_user_import_relative_path(f"{_site_location(folder)[1]}/asset.png")
        }
        if not requested_folder:
            raise ValueError("Select an existing Asset Folder before registering.")
        if requested_folder == "$default" or (site != "hq" and requested_folder == f"site:{site}"):
            target_folder = "$default"
        elif requested_folder.casefold() not in available_folders:
            raise ValueError("The selected Project Folder is no longer available.")
        else:
            target_folder = site_rel if site != "hq" else available_folders[requested_folder.casefold()]
        media_lookup = import_media_by_uid or {}
        if request["source_uid"] not in media_lookup:
            raise ValueError("The external IMAGE_IMPORT_IN payload is no longer available.")
        media_value = media_lookup[request["source_uid"]]
        authoritative_rows, _ = _normalize_import_input([media_value], [source_asset])
        authoritative_import = (authoritative_rows[0], media_value) if len(authoritative_rows) == 1 else None
        if (
            authoritative_import is None
            or _clean(authoritative_import[0].get("source_uid"))
            != request["source_uid"]
        ):
            raise ValueError("The external IMAGE_IMPORT_IN identity changed.")
        copy_source_asset = dict(source_asset)
        for field in ("path", "extension", "media_ref_kind"):
            copy_source_asset[field] = authoritative_import[0].get(field)
        record = _registration_record(request, {"relative_path": ""})
        record["import_source_uid"] = request["source_uid"]
        relative_text, record, dimensions = _register_external_file(
            copy_source_asset, media_value, write_root, target_folder, write_project_id, record)
        registered_library_id = _asset_library_id(
            write_project_id,
            relative_text,
        )
        source_selection = bool(source_asset.get("selected"))
        source_selection_order = _non_negative_int(source_asset.get("selection_order"))
        registered_row = _registered_project_asset_row(
            project_root=write_root,
            project_id=write_project_id,
            project_cache_uid=_project_cache_uid(write_root),
            relative_text=relative_text,
            manifest_record=record,
            selected=source_selection,
            selection_order=source_selection_order,
            verified_dimensions=dimensions,
            hydrate_thumbnail=True,
        )
        registration_message = f"Registered at {relative_text}."

    registered_row["registration_revision"] = _editable_registration_revision(record) if action != "delete" else ""
    if site != "hq":
        registered_row = _site_view_row(registered_row, project_id, project_uid, site)
    refreshed = dict(normalized)
    assets = [dict(asset) for asset in normalized["assets"]]
    if source_index < 0 or source_index > len(assets):
        raise RuntimeError("The registered asset row is no longer available.")
    if source_index == len(assets):
        assets.append(registered_row)
    else:
        assets[source_index] = registered_row
    if request_source_kind == "user":
        # An in-place Add replaces both the scanned file and the live wire.
        for item in assets:
            if item is not registered_row and item["asset_library_id"] == registered_library_id and item.get("selected"):
                registered_row.update(selected=True, selection_order=item["selection_order"])
        assets = [item for item in assets if item is registered_row or item["asset_library_id"] != registered_library_id]
    _suggest_registration_names(assets, writer=writer)
    refreshed["assets"] = assets
    refreshed["catalog_root"] = catalog["catalog_root"]
    refreshed["projects"] = catalog["projects"]
    try:
        # The pinned snapshot only incorporates our own Add. Do not poll other
        # sites or advance their signatures here; Refresh or restart reads them.
        signature = _asset_manifest_signature(write_root)
        if settings.get("links"):
            signature = _site_digest(normalized.get("manifest_signature",""), site, signature)
        refreshed["manifest_signature"] = signature
    except Exception as exc:
        # The manifest is already durable; retain the previous signature until
        # explicit refresh if the share became temporarily unavailable.
        _diagnostic_warning("Post-registration manifest signature refresh", exc)
    refreshed["scan_revision"] = _non_negative_int(
        normalized.get("scan_revision")
    ) + 1
    if _clean(registered_row.get("thumbnail_url")):
        refreshed["thumbnail_revision"] = _non_negative_int(
            normalized.get("thumbnail_revision")
        ) + 1
    if request_source_kind == "user":
        _remap_shot_routing_source_uid(
            refreshed,
            request.get("source_uid"),
            registered_row.get("source_uid"),
        )
    if action == "delete":
        _retire_shot_image_links(refreshed, {registered_row["source_uid"]: registered_row})
    refreshed["asset_registration_request"] = {}
    refreshed["asset_registration_result"] = {
        "request_id": request["request_id"],
        "ok": True,
        "asset_library_id": registered_library_id,
        "message": registration_message,
    }
    refreshed["error"] = ""
    return _normalize_state(refreshed)


def _hydrate_asset_thumbnails(
    state: Dict[str, Any],
    request_value: Any,
    *,
    normalized: bool = False,
    request_normalized: bool = False,
) -> Dict[str, Any]:
    """Hydrate a bounded selected/visible batch without changing media facts."""

    normalized_state = state if normalized else _normalize_state(state)
    request = (
        dict(request_value)
        if request_normalized and isinstance(request_value, dict)
        else _normalize_thumbnail_request(request_value)
    )
    if not request:
        return normalized_state
    requested_ids = list(request["asset_library_ids"])
    completed: List[str] = []
    failed: List[str] = []
    hydrated = dict(normalized_state)
    hydrated["thumbnail_request"] = {}

    context_matches = (
        request.get("project_uid") == _clean(normalized_state.get("project_uid"))
        and (
            not _clean(request.get("project_cache_uid"))
            or request.get("project_cache_uid")
            == _clean(normalized_state.get("project_cache_uid"))
        )
        and request.get("manifest_signature")
        == _clean(normalized_state.get("manifest_signature"))
        and _non_negative_int(request.get("scan_revision"))
        == _non_negative_int(normalized_state.get("scan_revision"))
    )
    project_root_text = _clean(normalized_state.get("project_root"))
    project_id = _clean(normalized_state.get("project_id"))

    assets = [dict(asset) for asset in normalized_state["assets"]]
    by_library_id = {
        _clean(asset.get("asset_library_id")): (index, asset)
        for index, asset in enumerate(assets)
        if _clean(asset.get("asset_library_id"))
    }
    shot_selected_uids = {
        _clean(source_uid)
        for shot in normalized_state.get("shot_routing", {}).get("shots", [])
        if isinstance(shot, dict)
        for source_uid in (
            shot.get("selected_source_uids")
            if isinstance(shot.get("selected_source_uids"), list)
            else []
        )
        if _clean(source_uid)
    }
    request_order = {library_id: index for index, library_id in enumerate(requested_ids)}
    requested_ids.sort(
        key=lambda library_id: (
            0
            if (
                library_id in by_library_id
                and (
                    bool(by_library_id[library_id][1].get("selected"))
                    or _clean(by_library_id[library_id][1].get("source_uid"))
                    in shot_selected_uids
                )
            )
            else 1,
            request_order[library_id],
        )
    )

    if context_matches:
        project_root = Path(project_root_text)
        # Lifetime is one bounded request; never reuse these facts across
        # edits, catalog revisions or source selection/generation requests.
        verified_file_facts: Dict[str, tuple[Path, int, int, str]] = {}
        site_scopes = {}
        global _ASSET_THUMBNAIL_CACHE_DEFER_COUNT
        with _ASSET_THUMBNAIL_LOCK:
            _ASSET_THUMBNAIL_CACHE_DEFER_COUNT += 1
        try:
            for library_id in requested_ids:
                match = by_library_id.get(library_id)
                if match is None:
                    failed.append(library_id)
                    continue
                index, asset = match
                if (
                    _non_negative_int(asset.get("import_index")) > 0
                    or not _clean(asset.get("relative_path"))
                ):
                    failed.append(library_id)
                    continue
                expected_signature = _clean(asset.get("media_signature"))
                cached_url = _cached_asset_thumbnail_url(expected_signature)
                if cached_url:
                    asset["thumbnail_url"] = cached_url
                    assets[index] = asset
                    completed.append(library_id)
                    continue
                try:
                    path, _relative_text, media_signature = _resolve_project_asset_file(
                        project_root,
                        project_id,
                        asset.get("relative_path"),
                        library_id,
                        allow_user_import_path=True,
                        verified_file_facts=verified_file_facts,
                        project_cache_uid=_clean(normalized_state.get("project_cache_uid")),
                        site_scopes=site_scopes,
                    )
                    if expected_signature and media_signature != expected_signature:
                        failed.append(library_id)
                        continue
                    thumbnail_url = _asset_thumbnail_url_for_media(
                        path,
                        library_id,
                        media_signature,
                        verified_file_facts=verified_file_facts.get(library_id),
                    )
                    if not thumbnail_url:
                        failed.append(library_id)
                        continue
                    site, raw_relative = _site_location(asset["relative_path"])
                    _resolved, _size, _mtime_ns, hydrated_signature = (
                        _asset_file_facts(
                            path,
                            project_uid=(site_scopes[site][1] if site != "hq" else normalized_state.get("project_cache_uid")),
                            relative_path=raw_relative,
                        )
                    )
                    if hydrated_signature != media_signature:
                        failed.append(library_id)
                        continue
                    asset["thumbnail_url"] = thumbnail_url
                    asset["media_signature"] = media_signature
                    assets[index] = asset
                    completed.append(library_id)
                except Exception as exc:
                    failed.append(library_id)
                    _diagnostic_warning(
                        f"Thumbnail hydration failed for {library_id}",
                        exc,
                    )
        finally:
            with _ASSET_THUMBNAIL_LOCK:
                _ASSET_THUMBNAIL_CACHE_DEFER_COUNT = max(
                    0,
                    _ASSET_THUMBNAIL_CACHE_DEFER_COUNT - 1,
                )
                should_prune = _ASSET_THUMBNAIL_CACHE_DEFER_COUNT == 0
            if should_prune:
                _flush_persistent_thumbnail_cache_prune()
    else:
        failed.extend(requested_ids)

    hydrated["assets"] = assets
    hydrated["thumbnail_busy"] = False
    hydrated["thumbnail_revision"] = _non_negative_int(
        normalized_state.get("thumbnail_revision")
    ) + 1
    hydrated["thumbnail_result"] = {
        "request_id": request["request_id"],
        "project_uid": request["project_uid"],
        "project_cache_uid": _clean(
            request.get("project_cache_uid")
            or normalized_state.get("project_cache_uid")
        ),
        "manifest_signature": request["manifest_signature"],
        "scan_revision": request["scan_revision"],
        "completed_asset_library_ids": completed,
        "failed_asset_library_ids": failed,
    }
    return hydrated if normalized else _normalize_state(hydrated)


def _merge_async_thumbnail_result_with_live_state(
    hydration_result: Dict[str, Any],
    hydration_base: Dict[str, Any],
    live_state: Dict[str, Any],
    request_value: Any,
    *,
    inputs_normalized: bool = False,
    request_normalized: bool = False,
) -> Dict[str, Any]:
    """Patch thumbnail_url only when worker and live filesystem identities agree."""

    hydrated = (
        hydration_result
        if inputs_normalized
        else _normalize_state(hydration_result)
    )
    base = hydration_base if inputs_normalized else _normalize_state(hydration_base)
    live = live_state if inputs_normalized else _normalize_state(live_state)
    request = (
        dict(request_value)
        if request_normalized and isinstance(request_value, dict)
        else _normalize_thumbnail_request(request_value)
    )
    result = _normalize_thumbnail_result(hydrated.get("thumbnail_result"))
    result_matches_request = bool(request) and bool(result) and (
        result.get("request_id") == request.get("request_id")
        and result.get("project_uid") == request.get("project_uid")
        and (
            not _clean(request.get("project_cache_uid"))
            or result.get("project_cache_uid") == request.get("project_cache_uid")
        )
        and result.get("manifest_signature") == request.get("manifest_signature")
        and _non_negative_int(result.get("scan_revision"))
        == _non_negative_int(request.get("scan_revision"))
        and _clean(hydrated.get("project_uid")) == request.get("project_uid")
        and (
            not _clean(request.get("project_cache_uid"))
            or _clean(hydrated.get("project_cache_uid"))
            == request.get("project_cache_uid")
        )
        and _clean(hydrated.get("manifest_signature"))
        == request.get("manifest_signature")
        and _non_negative_int(hydrated.get("scan_revision"))
        == _non_negative_int(request.get("scan_revision"))
        and _clean(base.get("project_uid")) == request.get("project_uid")
        and (
            not _clean(request.get("project_cache_uid"))
            or _clean(base.get("project_cache_uid"))
            == request.get("project_cache_uid")
        )
        and _clean(base.get("manifest_signature"))
        == request.get("manifest_signature")
        and _non_negative_int(base.get("scan_revision"))
        == _non_negative_int(request.get("scan_revision"))
    )
    if not result_matches_request:
        return live
    merged = dict(live)
    # Any request received during this single-flight batch was deliberately
    # rejected; completion clears the intent and the browser recomputes the
    # next bounded missing-ID batch from this authoritative result.
    merged["thumbnail_request"] = {}
    context_matches = (
        request.get("project_uid") == _clean(live.get("project_uid"))
        and (
            not _clean(request.get("project_cache_uid"))
            or request.get("project_cache_uid")
            == _clean(live.get("project_cache_uid"))
        )
        and request.get("manifest_signature") == _clean(live.get("manifest_signature"))
        and _non_negative_int(request.get("scan_revision"))
        == _non_negative_int(live.get("scan_revision"))
    )
    completed_ids = set(result.get("completed_asset_library_ids", []))
    hydrated_assets = {
        _clean(asset.get("asset_library_id")): asset
        for asset in hydrated.get("assets", [])
        if _clean(asset.get("asset_library_id")) in completed_ids
    }
    assets: List[Dict[str, Any]] = []
    actually_completed: List[str] = []
    for raw_asset in live.get("assets", []):
        asset = dict(raw_asset)
        library_id = _clean(asset.get("asset_library_id"))
        worker_asset = hydrated_assets.get(library_id) if context_matches else None
        if (
            worker_asset is not None
            and _clean(worker_asset.get("media_signature"))
            and _clean(worker_asset.get("media_signature"))
            == _clean(asset.get("media_signature"))
            and _clean(worker_asset.get("thumbnail_url"))
        ):
            asset["thumbnail_url"] = _clean(worker_asset.get("thumbnail_url"))
            actually_completed.append(library_id)
        assets.append(asset)
    failed_ids = list(result.get("failed_asset_library_ids", []))
    for library_id in result.get("completed_asset_library_ids", []):
        if library_id not in actually_completed and library_id not in failed_ids:
            failed_ids.append(library_id)
    merged["assets"] = assets
    merged["thumbnail_busy"] = False
    merged["thumbnail_revision"] = max(
        _non_negative_int(live.get("thumbnail_revision")),
        _non_negative_int(hydrated.get("thumbnail_revision")),
    )
    if result:
        merged["thumbnail_result"] = {
            **result,
            "completed_asset_library_ids": actually_completed,
            "failed_asset_library_ids": failed_ids,
        }
    return merged if inputs_normalized else _normalize_state(merged)


def _merge_import_input(
    state: Dict[str, Any],
    value: Any,
    *,
    defer_thumbnail: bool = False,
    reconnected_uids: set[str] | None = None,
    restored_catalog: bool = False,
) -> tuple[Dict[str, Any], Dict[str, Any]]:
    if not _flatten_import_values(value):
        return _normalize_state(state), {}
    # after_deserialize already read a normalized, detached catalog. We
    # copy asset rows below and only edit Shot membership before the final
    # full normalization. Keep even failed restores isolated from the input.
    normalized = ({**state, "shot_routing": copy.deepcopy(state["shot_routing"])}
                  if restored_catalog else _normalize_state(state))
    imports, media_by_uid = _normalize_import_input(
        value,
        normalized["assets"],
        defer_thumbnail=defer_thumbnail,
    )
    # IMAGE_IMPORT_IN is an authoritative ParameterList snapshot.  Preserve
    # verified project assets, but rebuild live external rows from the current
    # aggregate so disconnecting one edge removes only that source and never
    # leaves stale imports behind.
    assets = [
        dict(asset)
        for asset in normalized["assets"]
        if not (
            _clean(asset.get("source_kind")) == "user"
            and _non_negative_int(asset.get("import_index")) > 0
        )
    ]
    by_library_id = {
        _clean(asset.get("asset_library_id")): index
        for index, asset in enumerate(assets)
    }
    by_source_uid = {
        _clean(asset.get("source_uid")): index
        for index, asset in enumerate(assets)
    }
    existing_asset_ids = {
        _clean(asset.get("asset_id")): _clean(asset.get("source_uid"))
        for asset in assets
        if _clean(asset.get("asset_id"))
    }
    registered_imports = {asset["import_source_uid"] for asset in assets
                          if asset["registered"] and asset.get("import_source_uid")}
    previous_uids = {asset["source_uid"] for asset in normalized["assets"]}
    previous_live_uids = {asset["source_uid"] for asset in normalized["assets"]
                          if asset["source_kind"] == "user" and asset["import_index"]}
    if media_by_uid:
        _retire_shot_image_links(normalized, {asset["source_uid"]: asset for asset in normalized["assets"]
            if asset["source_uid"] in previous_live_uids and asset["source_uid"] not in media_by_uid})
    routing = normalized["shot_routing"]
    shots = routing["shots"]
    active = next(shot for shot in shots if shot["shot_uuid"] == routing["active_shot_uuid"])
    owned = {uid for shot in shots for uid in shot["selected_source_uids"]}
    added_to_shot = []
    for imported in imports:
        imported["asset_project_uid"] = ""
        uid = _clean(imported.get("source_uid"))
        # Explicit Add retires its live row. A catalog refresh can also see an
        # Add from another workflow, which cannot retire this workflow's wire.
        if (uid in registered_imports and uid not in previous_live_uids
                and uid not in (reconnected_uids or ())):
            continue
        if not imported.get("import_shot_initialized"):
            # A new wire participates in the currently active Shot. Older single-Shot
            # saves sometimes contain selected imports only in the global image list.
            # Older multi-Shot saves do not identify which row owned an orphan.
            if (imported["selected"] and uid not in owned
                    and (uid not in previous_uids or len(shots) == 1)
                    and len(active["selected_source_uids"]) + len(added_to_shot) < MAX_SHOT_IMAGES):
                added_to_shot.append(uid)
            imported["import_shot_initialized"] = True
        library_id = _clean(imported.get("asset_library_id"))
        match_index = by_source_uid.get(uid)
        if match_index is None:
            match_index = by_library_id.get(library_id)
        if match_index is not None:
            previous = assets[match_index]
            for field in (
                "asset_id",
                "image_name",
                "selected",
                "selection_order",
            ):
                if field in previous:
                    imported[field] = previous[field]
            assets[match_index] = imported
            continue
        asset_id = _clean(imported.get("asset_id"))
        if asset_id in existing_asset_ids and existing_asset_ids[asset_id] != uid:
            imported["asset_id"] = f"{asset_id}_{uid[-6:]}"
        assets.append(imported)
        by_library_id[library_id] = len(assets) - 1
        by_source_uid[uid] = len(assets) - 1
        existing_asset_ids[_clean(imported.get("asset_id"))] = uid
    if added_to_shot:
        active["selected_source_uids"].extend(added_to_shot)
        active.update(revision=active["revision"] + 1, media_count=0, metadata_sha256="", media_sha256="")
        routing["generation"] += 1
    _suggest_registration_names(assets, writer=(normalized.get("site_settings") or {}).get("write_site_id") or "hq")
    normalized["assets"] = assets
    normalized["scan_revision"] = _non_negative_int(
        normalized.get("scan_revision")
    ) + 1
    return _normalize_state(normalized), media_by_uid


def _is_macro_image_import(asset: Dict[str, Any]) -> bool:
    """A native File macro keeps its serialized artifact identity and Shot selection."""
    path = _clean(asset.get("path"))
    return (
        asset.get("media_ref_kind") == "artifact"
        and re.match(r"^\{[A-Za-z_][A-Za-z0-9_]*\}[/\\]", path) is not None
        and Path(path).suffix.casefold() in IMAGE_EXTENSIONS
    )


def _hydrate_live_import_thumbnails(
    rows: Sequence[tuple[str, str]],
    is_current: Callable[[], bool],
) -> Dict[str, tuple[str, str, str]]:
    """Decode path previews off-thread; never use these as media validation."""

    results: Dict[str, tuple[str, str, str]] = {}
    for uid, path_text in rows:
        if not is_current():
            break
        signature = ""
        url = ""
        try:
            path = _resolve_import_file_reference(path_text) if path_text.startswith("{") else Path(path_text)
            if path is None:
                results[uid] = (path_text, "", "")
                continue
            path, _size, _mtime_ns, signature = _asset_file_facts(path)
            url = _asset_thumbnail_url_for_media(path, uid, signature)
            if url:
                _resolved, _size, _mtime_ns, current_signature = (
                    _asset_file_facts(path)
                )
            else:
                current_signature = ""
            if current_signature != signature:
                signature = ""
                url = ""
        except Exception:
            signature = ""
            url = ""
        results[uid] = (path_text, signature, url)
    return results


def _merge_live_import_thumbnail_result(
    live_state: Dict[str, Any],
    results: Dict[str, tuple[str, str, str]],
    *,
    detached_baseline: bool = False,
) -> Dict[str, Any] | None:
    """Patch presentation only for the same still-connected input path.

    A private decode of this owner's committed wire has canonical selections,
    folders and tree. Only the touched preview rows need rechecking before
    publication. The native value-set hook still validates the full catalog.
    """

    merged = dict(live_state)
    assets: List[Dict[str, Any]] = []
    changed = False
    for asset in live_state.get("assets", []):
        uid = _clean(asset.get("source_uid"))
        update = results.get(uid)
        if (
            update is not None
            and _clean(asset.get("source_kind")) == "user"
            and _non_negative_int(asset.get("import_index")) > 0
            and (_clean(asset.get("media_ref_kind")) == "path" or _is_macro_image_import(asset))
            and _clean(asset.get("path")) == update[0]
        ):
            _path, signature, url = update
            if (
                _clean(asset.get("media_signature")) != signature
                or _clean(asset.get("thumbnail_url")) != url
                or bool(asset.get("import_thumbnail_failed")) != (not url)
            ):
                asset = dict(asset)
                asset["media_signature"] = signature
                asset["thumbnail_url"] = url
                if url:
                    asset.pop("import_thumbnail_failed", None)
                else:
                    asset["import_thumbnail_failed"] = True
                if detached_baseline:
                    canonical = _normalize_asset(asset)
                    if canonical != asset:
                        # A relocated URL, truncated signature or other
                        # normalization needs the original full merge.
                        detached_baseline = False
                    else:
                        asset = canonical
                changed = True
        assets.append(asset)
    if not changed:
        return None
    merged["assets"] = assets
    merged["thumbnail_revision"] = (
        _non_negative_int(live_state.get("thumbnail_revision")) + 1
    )
    return merged if detached_baseline else _normalize_state(merged)


def _remove_live_imports(state: Dict[str, Any]) -> Dict[str, Any]:
    normalized = _normalize_state(state)
    _retire_shot_image_links(normalized, {asset["source_uid"]: asset for asset in normalized["assets"]
        if asset.get("source_kind") == "user" and asset.get("import_index")})
    normalized["assets"] = [
        dict(asset)
        for asset in normalized["assets"]
        if not (
            _clean(asset.get("source_kind")) == "user"
            and _non_negative_int(asset.get("import_index")) > 0
        )
    ]
    normalized["scan_revision"] = _non_negative_int(
        normalized.get("scan_revision")
    ) + 1
    return _normalize_state(normalized)


def _source_parameter_output_value(
    source_node: Any,
    parameter_name: str,
) -> tuple[bool, Any]:
    """Read one connected output without guessing when the host hides it."""
    for attribute_name in ("parameter_output_values", "parameter_values"):
        values = getattr(source_node, attribute_name, None)
        if isinstance(values, dict) and parameter_name in values:
            return True, values[parameter_name]
    getter = getattr(source_node, "get_parameter_value", None)
    if callable(getter):
        try:
            return True, getter(parameter_name)
        except Exception:
            pass
    parameter = _get_parameter_obj(source_node, parameter_name)
    if parameter is not None and hasattr(parameter, "default_value"):
        return True, getattr(parameter, "default_value")
    return False, None


def _is_image_import_parameter(parameter: Any) -> bool:
    return (
        _clean(getattr(parameter, "name", "")) == IMAGE_IMPORT_PARAMETER
        or _clean(getattr(parameter, "parent_container_name", ""))
        == IMAGE_IMPORT_PARAMETER
    )


def _image_import_target_parameter_names(node: Any) -> set[str]:
    names = {IMAGE_IMPORT_PARAMETER}
    parameter_list = _get_parameter_obj(node, IMAGE_IMPORT_PARAMETER)
    if parameter_list is None:
        return names
    getter = getattr(parameter_list, "get_child_parameters", None)
    try:
        children = getter() if callable(getter) else []
    except Exception:
        children = []
    for child in children:
        name = _clean(getattr(child, "name", ""))
        if name:
            names.add(name)
    return names


def _single_import_connection_for_uid(
    node_manager: Any,
    incoming_connections: Sequence[Any],
    source_uid: str,
    target_parameter_names: Sequence[str] | None = None,
    previous_assets: Sequence[Dict[str, Any]] = (),
) -> Any:
    """Resolve exactly one single-image IMAGE_IMPORT_IN edge for a card X."""
    requested_uid = _normalize_disconnect_import_uid(source_uid)
    if not requested_uid:
        raise ValueError("The external image identity is invalid.")

    allowed_targets = {
        _clean(name)
        for name in (target_parameter_names or (IMAGE_IMPORT_PARAMETER,))
        if _clean(name)
    }
    matches: List[tuple[Any, set[str]]] = []
    unresolved: List[str] = []
    for connection in incoming_connections:
        if _clean(getattr(connection, "target_parameter_name", "")) not in allowed_targets:
            continue
        source_node_name = _clean(getattr(connection, "source_node_name", ""))
        source_parameter_name = _clean(
            getattr(connection, "source_parameter_name", "")
        )
        if not source_node_name or not source_parameter_name:
            unresolved.append(source_node_name or "unknown source")
            continue
        try:
            source_node = node_manager.get_node_by_name(source_node_name)
            readable, source_value = _source_parameter_output_value(
                source_node,
                source_parameter_name,
            )
            if not readable:
                unresolved.append(source_node_name)
                continue
            imports, _media_by_uid = _normalize_import_input(source_value, previous_assets)
        except Exception:
            unresolved.append(source_node_name)
            continue
        connected_uids = {
            _clean(item.get("source_uid"))
            for item in imports
            if _clean(item.get("source_uid"))
        }
        if requested_uid in connected_uids:
            matches.append((connection, connected_uids))

    if unresolved:
        raise RuntimeError(
            "Not every IMAGE_IMPORT_IN source could be inspected safely; "
            "disconnect the wire at the input port."
        )
    if not matches:
        raise RuntimeError(
            "No IMAGE_IMPORT_IN edge uniquely matches this external image; "
            "disconnect the wire at the input port."
        )
    if len(matches) != 1:
        raise RuntimeError(
            "More than one IMAGE_IMPORT_IN edge matches this external image; "
            "disconnect the intended wire at the input port."
        )
    connection, connected_uids = matches[0]
    if connected_uids != {requested_uid}:
        raise RuntimeError(
            "This IMAGE_IMPORT_IN edge carries multiple images and cannot be "
            "removed from a single card; disconnect the wire at the input port."
        )
    return connection


def _disconnect_import_connection(node: Any, source_uid: str) -> None:
    """Delete one proven single-image incoming edge through retained mode."""
    try:
        from griptape_nodes.retained_mode.events.connection_events import (  # type: ignore
            DeleteConnectionRequest,
            DeleteConnectionResultSuccess,
            ListConnectionsForNodeRequest,
            ListConnectionsForNodeResultSuccess,
        )
        from griptape_nodes.retained_mode.griptape_nodes import (  # type: ignore
            GriptapeNodes,
        )
    except Exception as exc:
        raise RuntimeError(
            "Graph disconnection is unavailable in this host; disconnect the "
            "wire at IMAGE_IMPORT_IN."
        ) from exc

    node_name = _clean(getattr(node, "name", ""))
    if not node_name:
        raise RuntimeError("The Image Asset node has no graph identity.")
    result = GriptapeNodes.handle_request(
        ListConnectionsForNodeRequest(node_name=node_name)
    )
    if not isinstance(result, ListConnectionsForNodeResultSuccess):
        details = _clean(getattr(result, "result_details", ""))
        raise RuntimeError(
            details or "IMAGE_IMPORT_IN connections could not be inspected safely."
        )
    connection = _single_import_connection_for_uid(
        GriptapeNodes.NodeManager(),
        result.incoming_connections,
        source_uid,
        _image_import_target_parameter_names(node),
        node._current_state().get("assets", []),
    )
    delete_result = GriptapeNodes.handle_request(
        DeleteConnectionRequest(
            source_node_name=connection.source_node_name,
            source_parameter_name=connection.source_parameter_name,
            target_node_name=node_name,
            target_parameter_name=connection.target_parameter_name,
        )
    )
    if not isinstance(delete_result, DeleteConnectionResultSuccess):
        details = _clean(getattr(delete_result, "result_details", ""))
        raise RuntimeError(
            details or "Griptape could not disconnect the selected external image."
        )


def _import_connection_snapshot(node: Any) -> Any:
    from griptape_nodes.retained_mode.events.connection_events import (
        ListConnectionsForNodeRequest, ListConnectionsForNodeResultSuccess,
    )
    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

    node_name = _clean(getattr(node, "name", ""))
    if not node_name:
        raise RuntimeError("The Image Asset node has no graph identity.")
    result = GriptapeNodes.handle_request(ListConnectionsForNodeRequest(node_name=node_name))
    if not isinstance(result, ListConnectionsForNodeResultSuccess):
        raise RuntimeError("IMAGE_IMPORT_IN connections could not be inspected safely.")
    return result


def _ensure_import_child_removal_observers(node: Any) -> Dict[str, Any]:
    """Observe native removals before their nested disconnect callbacks run.

    A next-loop callback is not an operation-completion barrier: the native
    RemoveParameter handler may still be disconnecting its child on a worker.
    Only proven, successfully removed UUID children are idempotent here.
    """
    state = getattr(node, "_hmb_import_child_removal_state", None)
    if not isinstance(state, dict):
        state = {"lock": threading.RLock(), "active": {}, "retired": {}, "pending": {}, "generations": {}}
        node._hmb_import_child_removal_state = state
    state.setdefault("generations", {})
    try:
        from griptape_nodes.retained_mode.events.parameter_events import (
            RemoveParameterFromNodeRequest, RemoveParameterFromNodeResultSuccess,
        )
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

        manager = GriptapeNodes.EventManager()
        if state.get("manager") is manager:
            return state
        if not all(callable(getattr(manager, name, None)) for name in (
            "add_pre_dispatch_hook", "remove_pre_dispatch_hook",
            "add_post_dispatch_hook", "remove_post_dispatch_hook",
        )):
            return state
        owner_ref = weakref.ref(node)
        observer_owner = object()

        def before_remove(request: Any, _context: Any) -> Any:
            # Observer exceptions must never prevent unrelated host operations.
            try:
                if state.get("observer_owner") is not observer_owner:
                    return None
                owner = owner_ref()
                if (owner is None or not isinstance(request, RemoveParameterFromNodeRequest)
                    or _clean(getattr(request, "node_name", "")) != _clean(owner.name)
                    or not owner._scan_owner_is_current() or bool(getattr(owner, "lock", False))):
                    return None
                name = _clean(getattr(request, "parameter_name", ""))
                if not name or name == IMAGE_IMPORT_PARAMETER:
                    return None
                child = _get_parameter_obj(owner, name)
                with state["lock"]:
                    generation = state["generations"].get(name)
                    if child is None and generation is not None and (
                        state["retired"].get(name) is generation[1] or any(
                            entry[1] == name and entry[3] is generation[1]
                            for entry in state["active"].values()
                        )
                    ):
                        return RemoveParameterFromNodeResultSuccess(
                            result_details="The image input was already removed."
                        )
                    if child is not None and _is_image_import_parameter(child):
                        if generation is None or generation[0]() is not child:
                            generation = (weakref.ref(child), object())
                            state["generations"][name] = generation
                            state["retired"].pop(name, None)
                        state["active"][id(request)] = (request, name, generation[0], generation[1])
                    elif child is not None:
                        state["retired"].pop(name, None)
                        state["generations"].pop(name, None)
                    while len(state["generations"]) > MAX_SELECTED_IMAGES * 8:
                        oldest = next(iter(state["generations"]))
                        state["generations"].pop(oldest)
                        state["retired"].pop(oldest, None)
                return None
            except Exception:
                return None

        def after_remove(request: Any, result: Any) -> None:
            try:
                if state.get("observer_owner") is not observer_owner:
                    return
                with state["lock"]:
                    entry = state["active"].pop(id(request), None)
                    if entry is None or entry[0] is not request:
                        return
                    owner = owner_ref()
                    name = entry[1]
                    generation = state["generations"].get(name)
                    if (owner is not None and isinstance(result, RemoveParameterFromNodeResultSuccess)
                        and generation is not None and generation[1] is entry[3]
                        and _get_parameter_obj(owner, name) is None):
                        state["retired"][name] = entry[3]
                        while len(state["retired"]) > MAX_SELECTED_IMAGES * 8:
                            state["retired"].pop(next(iter(state["retired"])))
            except Exception:
                return

        manager.add_pre_dispatch_hook(before_remove)
        try:
            manager.add_post_dispatch_hook(RemoveParameterFromNodeRequest, after_remove)
        except Exception:
            manager.remove_pre_dispatch_hook(before_remove)
            return state

        def unregister() -> None:
            for remove, args in (
                (manager.remove_pre_dispatch_hook, (before_remove,)),
                (manager.remove_post_dispatch_hook, (RemoveParameterFromNodeRequest, after_remove)),
            ):
                try:
                    remove(*args)
                except Exception:
                    pass

        def finalize_unregister() -> None:
            # GC can run while the SDK snapshots hooks under its non-reentrant
            # pre/post-dispatch locks. Removing hooks on this thread deadlocks
            # the request that triggered collection. This short-lived worker
            # owns only callbacks/manager (the node is weak), requires no engine
            # loop, and may acquire the locks after the finalizer has returned.
            try:
                threading.Thread(target=unregister, name="HMBImageImportHookCleanup", daemon=True).start()
            except (RuntimeError, OSError):
                # Interpreter shutdown may refuse new threads. Weak-owner and
                # registration-token guards keep any remaining callback inert.
                pass

        previous_finalizer = state.get("finalizer")
        if callable(previous_finalizer):
            previous_finalizer()
        state["manager"] = manager
        state["observer_owner"] = observer_owner
        state["unregister"] = unregister
        state["finalizer"] = weakref.finalize(node, finalize_unregister)
    except Exception:
        # Older hosts retain explicit registration cleanup, but must not race a
        # native minus operation through an unobserved asynchronous callback.
        pass
    return state


def _release_import_child_removal_observers(node: Any) -> None:
    state = getattr(node, "_hmb_import_child_removal_state", None)
    if not isinstance(state, dict):
        return
    finalizer = state.get("finalizer")
    # Normal node deletion runs outside the dispatch-hook locks. Keep that
    # explicit cleanup synchronous, and detach the GC-only deferred fallback.
    state["observer_owner"] = None
    detach = getattr(finalizer, "detach", None)
    if callable(detach):
        detach()
    unregister = state.pop("unregister", None)
    if callable(unregister):
        unregister()
    elif callable(finalizer):
        finalizer()
    with state["lock"]:
        for key in ("active", "retired", "pending", "generations"):
            state[key].clear()
        state["manager"] = None


def _remove_import_child_parameter(node: Any, parameter_name: str) -> bool:
    """Remove only an empty, disconnected child; never its aggregate parent."""
    from griptape_nodes.retained_mode.events.parameter_events import (
        RemoveParameterFromNodeRequest, RemoveParameterFromNodeResultSuccess,
    )
    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

    name = _clean(parameter_name)
    if not name or name == IMAGE_IMPORT_PARAMETER:
        raise RuntimeError("The IMAGE_IMPORT_IN aggregate must not be removed.")
    if name not in _image_import_target_parameter_names(node):
        if _get_parameter_obj(node, name) is None:
            return False  # Already removed by the host's minus-button request.
        raise RuntimeError("The input is not an IMAGE_IMPORT_IN child.")
    child = _get_parameter_obj(node, name)
    if child is None or not _is_image_import_parameter(child):
        raise RuntimeError("The input no longer belongs to IMAGE_IMPORT_IN.")
    removal_state = _ensure_import_child_removal_observers(node)
    with removal_state["lock"]:
        if any(entry[1] == name for entry in removal_state["active"].values()):
            return False
    snapshot = _import_connection_snapshot(node)
    # Listing connections dispatches another host request. Its callbacks may
    # remove or replace this exact child before control returns here.
    if _get_parameter_obj(node, name) is not child:
        return False
    with removal_state["lock"]:
        if any(entry[1] == name for entry in removal_state["active"].values()):
            return False
    if any(_clean(getattr(edge, "target_parameter_name", "")) == name
           for edge in snapshot.incoming_connections) or any(
        _clean(getattr(edge, "source_parameter_name", "")) == name
        for edge in getattr(snapshot, "outgoing_connections", [])
    ):
        raise RuntimeError("The input is still connected; it was not removed.")
    if _flatten_import_values(_get_parameter_raw(node, name)):
        raise RuntimeError("The input still contains media; it was not removed.")
    previous_guard = bool(getattr(node, "_hmb_import_cleanup_active", False))
    node._hmb_import_cleanup_active = True
    try:
        result = GriptapeNodes.handle_request(RemoveParameterFromNodeRequest(
            node_name=_clean(getattr(node, "name", "")), parameter_name=name,
        ))
    finally:
        node._hmb_import_cleanup_active = previous_guard
    if not isinstance(result, RemoveParameterFromNodeResultSuccess):
        if _get_parameter_obj(node, name) is None:
            return False
        raise RuntimeError("Griptape could not remove the empty image input.")
    if name in _image_import_target_parameter_names(node):
        raise RuntimeError("The empty image input is still present.")
    return True


def _retire_registered_import_connection(
    node: Any, source_uid: str, target_parameter_name: str | None = None,
    *, previous_assets: Sequence[Dict[str, Any]] = (),
) -> bool:
    """Disconnect one proven image, verify it, then remove its exact UUID child."""
    from griptape_nodes.retained_mode.events.connection_events import (
        DeleteConnectionRequest, DeleteConnectionResultSuccess,
    )
    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

    targets = _image_import_target_parameter_names(node)
    if target_parameter_name:
        targets &= {_clean(target_parameter_name)}
    connection = _single_import_connection_for_uid(
        GriptapeNodes.NodeManager(), _import_connection_snapshot(node).incoming_connections,
        source_uid, targets, previous_assets,
    )
    name = _clean(connection.target_parameter_name)
    if name == IMAGE_IMPORT_PARAMETER:
        raise RuntimeError("A list-level image connection cannot be removed as one image input.")
    previous_guard = bool(getattr(node, "_hmb_import_cleanup_active", False))
    node._hmb_import_cleanup_active = True
    try:
        result = GriptapeNodes.handle_request(DeleteConnectionRequest(
            source_node_name=connection.source_node_name,
            source_parameter_name=connection.source_parameter_name,
            target_node_name=_clean(getattr(node, "name", "")),
            target_parameter_name=name,
        ))
        if not isinstance(result, DeleteConnectionResultSuccess):
            raise RuntimeError("Griptape could not disconnect the registered image.")
        return _remove_import_child_parameter(node, name)
    finally:
        node._hmb_import_cleanup_active = previous_guard


def _capture_import_registration_edges(node: Any, source_uid: str) -> List[tuple[Any, str, str]]:
    """Capture exact source objects and UUID slots, not mutable display numbers."""
    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

    captured = []
    targets = _image_import_target_parameter_names(node) - {IMAGE_IMPORT_PARAMETER}
    snapshot = _import_connection_snapshot(node)
    for edge in snapshot.incoming_connections:
        name = _clean(getattr(edge, "target_parameter_name", ""))
        if name not in targets:
            continue
        try:
            match = _single_import_connection_for_uid(
                GriptapeNodes.NodeManager(), [edge], source_uid, {name},
                node._current_state().get("assets", []),
            )
        except RuntimeError:
            # Multi-image edges must keep their other unregistered inputs.
            continue
        captured.append((
            GriptapeNodes.NodeManager().get_node_by_name(match.source_node_name),
            _clean(match.source_parameter_name), name,
        ))
    return captured


def _defer_empty_import_child_cleanup(node: Any, parameter_name: str) -> None:
    """Wait for a native minus request to finish before pruning a detached slot."""
    name = _clean(parameter_name)
    state = _ensure_import_child_removal_observers(node)
    if state.get("manager") is None:
        return
    child = _get_parameter_obj(node, name)
    if child is None:
        return
    child_ref = weakref.ref(child)
    with state["lock"]:
        if name in state["pending"] or any(entry[1] == name for entry in state["active"].values()):
            return
        state["pending"][name] = child_ref
    node_ref = weakref.ref(node)
    host_context = contextvars.copy_context()

    def cleanup() -> None:
        try:
            owner = node_ref()
            expected_child = child_ref()
            with state["lock"]:
                if state["pending"].get(name) is not child_ref:
                    return
            if (owner is None or not owner._scan_owner_is_current()
                or expected_child is None or _get_parameter_obj(owner, name) is not expected_child):
                return
            _remove_import_child_parameter(owner, name)
        except Exception as exc:
            _diagnostic_warning("Empty image input cleanup deferred", exc)
        finally:
            with state["lock"]:
                if state["pending"].get(name) is child_ref:
                    state["pending"].pop(name, None)

    try:
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        loop = GriptapeNodes.EventManager().event_loop
        if loop is not None and loop.is_running() and not loop.is_closed():
            loop.call_soon_threadsafe(host_context.run, cleanup)
            return
    except Exception as exc:
        # No worker-thread graph mutation or nested parameter deletion fallback.
        _diagnostic_warning("Empty image input cleanup unavailable", exc)
    with state["lock"]:
        if state["pending"].get(name) is child_ref:
            state["pending"].pop(name, None)


def _resolved_media_value(media_value: Any) -> str:
    """Return the exact string accepted by a generator media-list input."""
    if isinstance(media_value, str) and media_value.strip():
        return media_value.strip()
    artifact_value = _artifact_field(media_value, "value")
    if isinstance(artifact_value, str) and artifact_value.strip():
        return artifact_value.strip()
    raw_bytes = (
        bytes(artifact_value)
        if isinstance(artifact_value, (bytes, bytearray))
        else bytes(media_value)
        if isinstance(media_value, (bytes, bytearray))
        else b""
    )
    if raw_bytes:
        return (
            "data:image/png;base64,"
            + base64.b64encode(raw_bytes).decode("ascii")
        )
    embedded = _artifact_field(media_value, "base64")
    if callable(embedded):
        try:
            embedded = embedded()
        except Exception:
            embedded = None
    if isinstance(embedded, str) and embedded:
        if embedded.startswith("data:image/"):
            return embedded
        image_format = _clean(
            _artifact_field(media_value, "format")
        ).casefold() or "png"
        return f"data:image/{image_format};base64,{embedded}"
    return ""


_PROJECT_RESOLUTION_KEY_FIELDS = (
    "asset_library_id",
    "source_uid",
    "source_kind",
    "asset_project_uid",
    "asset_id",
    "image_name",
    "path",
    "relative_path",
    "extension",
    "width",
    "height",
    "media_signature",
    "image_main_type",
    "image_sub_type",
    "source_type",
    "custom_source_type",
    "scope_candidate",
    "registered",
    "media_ref_kind",
    "connected",
)


def _media_resolution_identity(value: Any, import_revision: int) -> Dict[str, Any]:
    """Describe imported media without decoding or copying its payload.

    IMAGE_IMPORT_IN updates advance ``import_revision``.  Object identity is
    therefore sufficient for opaque host artifacts, while immutable textual
    references use a bounded digest so a large data URI never becomes a cache
    key itself.
    """
    if isinstance(value, Path):
        value = str(value)
    if isinstance(value, str):
        encoded = value.encode("utf-8", errors="surrogatepass")
        return {
            "kind": "str",
            "length": len(encoded),
            "digest": hashlib.sha256(encoded).hexdigest(),
        }
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {
            "kind": type(value).__name__,
            "length": len(value),
            "object_id": id(value),
            "import_revision": _non_negative_int(import_revision),
        }
    return {
        "kind": type(value).__name__,
        "object_id": id(value),
        "import_revision": _non_negative_int(import_revision),
    }


def _asset_resolution_cache_key(
    asset: Dict[str, Any],
    state: Dict[str, Any],
    import_revision: int,
) -> str:
    source_kind = _clean(asset.get("source_kind")).casefold()
    if source_kind == "project":
        payload: Dict[str, Any] = {
            "kind": "project",
            "project_root": _clean(state.get("project_root")),
            "project_id": _clean(state.get("project_id")),
            "project_uid": _clean(state.get("project_uid")),
            "project_cache_uid": _clean(state.get("project_cache_uid")),
            "manifest_signature": _clean(state.get("manifest_signature")),
            "scan_revision": _non_negative_int(state.get("scan_revision")),
            "asset": {
                field: asset.get(field)
                for field in _PROJECT_RESOLUTION_KEY_FIELDS
            },
        }
    else:
        source_uid = _clean(asset.get("source_uid"))
        payload = {
            "kind": "user",
            "source_uid": source_uid,
            "asset_library_id": _clean(asset.get("asset_library_id")),
            "path": _clean(asset.get("path")),
            "media_ref_kind": _clean(asset.get("media_ref_kind")),
            "connected": bool(asset.get("connected", True)),
            "import_revision": _non_negative_int(import_revision),
        }
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _resolution_cache_get(
    cache: OrderedDict[str, Dict[str, Any]] | None,
    key: str,
    edit_revision: int,
) -> Dict[str, Any] | None:
    if not isinstance(cache, OrderedDict) or not key:
        return None
    cached = cache.get(key)
    if not isinstance(cached, dict):
        return None
    if "failed_edit_revision" in cached and cached["failed_edit_revision"] != edit_revision:
        return None
    cache.move_to_end(key)
    return cached


def _resolution_cache_put(
    cache: OrderedDict[str, Dict[str, Any]] | None,
    key: str,
    value: Dict[str, Any],
) -> None:
    if not isinstance(cache, OrderedDict) or not key:
        return
    cache[key] = dict(value)
    cache.move_to_end(key)
    while len(cache) > _ASSET_RESOLUTION_CACHE_LIMIT:
        cache.popitem(last=False)


def _import_media_map_identity(media_by_uid: Dict[str, Any]) -> str:
    payload = [
        (
            _clean(source_uid),
            _media_resolution_identity(media_value, 0),
        )
        for source_uid, media_value in sorted(
            (media_by_uid or {}).items(),
            key=lambda item: _clean(item[0]),
        )
    ]
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _resolution_cache_state_identity(state: Dict[str, Any]) -> str:
    canonical = json.dumps(
        {
            "catalog_root": _clean(state.get("catalog_root")),
            "project_root": _clean(state.get("project_root")),
            "project_id": _clean(state.get("project_id")),
            "project_uid": _clean(state.get("project_uid")),
            "project_cache_uid": _clean(state.get("project_cache_uid")),
            "manifest_signature": _clean(state.get("manifest_signature")),
            "scan_revision": _non_negative_int(state.get("scan_revision")),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _resolve_selected_assets(
    state: Dict[str, Any],
    media_by_uid: Dict[str, Any] | None = None,
    *,
    resolution_cache: OrderedDict[str, Dict[str, Any]] | None = None,
    import_revision: int = 0,
    force: bool = False,
    normalized: bool = False,
    wait_for_catalog: bool = False,
) -> Dict[str, Any]:
    """Resolve one authoritative selection for metadata and generator media.

    Selection order in widget state is the requested order.  Only rows with
    concrete media enter the published order; omitted rows retain their
    requested order and source identity in diagnostics so a missing image can
    never shift ``@imageN`` onto a different fan-out item silently.
    """
    normalized_state = state if normalized else _normalize_state(state)
    normalized = normalized_state
    media_lookup = media_by_uid if isinstance(media_by_uid, dict) else {}
    ordered = sorted(
        [
            asset
            for asset in normalized["assets"]
            if bool(asset.get("selected"))
        ],
        key=lambda asset: _non_negative_int(asset.get("selection_order")),
    )[:MAX_SELECTED_IMAGES]
    manifest_records: Dict[str, Dict[str, Any]] | None = None
    manifest_loaded = False
    manifest_pending = False
    resolved: List[Dict[str, Any]] = []
    unresolved: List[Dict[str, Any]] = []
    for asset in ordered:
        requested_order = _non_negative_int(asset.get("selection_order"))
        source_uid = _clean(asset.get("source_uid"))
        image_name = _clean(asset.get("image_name"))
        source_kind = _clean(asset.get("source_kind")).casefold()
        cache_key = _asset_resolution_cache_key(
            asset,
            normalized,
            import_revision,
        )
        cached = (
            None
            if force
            else _resolution_cache_get(resolution_cache, cache_key, _non_negative_int(normalized.get(UI_EDIT_REVISION_KEY)))
        )
        if cached is None:
            relative_path = ""
            media_value = ""
            reason = ""
            verified_asset = asset
            if source_kind == "project":
                if not manifest_loaded:
                    manifest_loaded = True
                    try:
                        project_root = _clean(normalized.get("project_root"))
                        manifest_records = (
                            _manifest_for_selection(
                                Path(project_root), ordered, catalog_root=normalized["catalog_root"],
                                wait_for_catalog=wait_for_catalog,
                            )
                            if project_root
                            else {}
                        )
                    except _ImageAssetSelectionPreparing:
                        manifest_pending = True
                        manifest_records = {}
                    except Exception:
                        # One failed shared-manifest read invalidates all project
                        # selections in this immutable resolution snapshot.
                        manifest_records = {}
                file_pending = False
                if manifest_records:
                    # A transient file probe after reading a valid registry is
                    # not evidence of a deleted source. The verification worker
                    # can repeat that probe once, without rescanning the catalog.
                    for _ in range(2 if wait_for_catalog else 1):
                        try:
                            relative_path = _verified_project_relative_path(asset, normalized, manifest_records)
                            if not relative_path and wait_for_catalog:
                                verified_asset, relative_path = _revalidate_saved_registration(asset, normalized, manifest_records)
                            file_pending = False
                            break
                        except _ImageAssetSelectionPreparing:
                            file_pending = True
                if relative_path:
                    catalog_asset = manifest_records.get(relative_path.casefold(), {})
                    if (catalog_asset.get("asset_library_id") == asset.get("asset_library_id")
                            and catalog_asset.get("asset_project_uid") == asset.get("asset_project_uid")):
                        # Pinned catalog rows provide verified media facts; a
                        # raw registration JSON has neither catalog identity.
                        facts = {key: catalog_asset[key] for key in
                                 ("width", "height", "media_signature") if catalog_asset.get(key)}
                        if any(verified_asset.get(key) != value for key, value in facts.items()):
                            verified_asset = {**verified_asset, **facts}
                    media_value = _resolved_media_value(verified_asset.get("path"))
                else:
                    reason = "project_catalog_preparing" if manifest_pending or file_pending else "project_asset_verification_failed"
            else:
                media_value = _resolved_media_value(asset.get("path"))
                if not media_value:
                    media_value = _resolved_media_value(media_lookup.get(source_uid))
                if not media_value:
                    reason = "external_media_unavailable"
            cached = {
                "relative_path": relative_path,
                "media": media_value,
                "reason": reason,
                "asset": verified_asset if verified_asset is not asset else None,
                # Only a manifest-backed registration may carry an identity
                # handover. A frontend-edited alias cannot claim a Prompt row.
                "import_source_uid": _clean(
                    (manifest_records or {}).get(relative_path.casefold(), {}).get("import_source_uid")
                ) if relative_path else "",
            }
            if reason != "project_catalog_preparing":
                if reason and source_kind == "project":
                    # A fresh authored selection can revisit a recovered path
                    # even when its UID, catalog revision and filename match.
                    cached["failed_edit_revision"] = _non_negative_int(normalized.get(UI_EDIT_REVISION_KEY))
                _resolution_cache_put(resolution_cache, cache_key, cached)
        relative_path = _clean(cached.get("relative_path"))
        media_value = _clean(cached.get("media"))
        reason = _clean(cached.get("reason"))
        if not media_value:
            unresolved.append(
                {
                    "source_uid": source_uid,
                    "image_name": image_name,
                    "requested_selection_order": requested_order,
                    "reason": reason or "media_unavailable",
                }
            )
            continue
        resolved.append(
            {
                "asset": cached.get("asset") or asset,
                "media": media_value,
                "source_uid": source_uid,
                "requested_selection_order": requested_order,
                "selection_order": len(resolved) + 1,
                "relative_path": relative_path,
                "import_source_uid": _clean(cached.get("import_source_uid")),
            }
        )
    warnings = [
        (
            f'Selected image #{item["requested_selection_order"]} '
            f'"{item["image_name"]}" ({item["source_uid"] or "missing source_uid"}) '
            "has no resolvable media and was omitted from both ASSET_OUT and "
            "Video Generation Out."
        )
        for item in unresolved
    ]
    return {
        "state": normalized,
        "selected_count": len(ordered),
        "resolved": resolved,
        "unresolved": unresolved,
        "warnings": warnings,
    }


def _selected_media_values(
    state: Dict[str, Any],
    media_by_uid: Dict[str, Any],
) -> List[str]:
    selection = _resolve_selected_assets(state, media_by_uid)
    return [item["media"] for item in selection["resolved"]]


def _selection_id(
    state: Dict[str, Any],
    resolved_selection: Dict[str, Any] | None = None,
) -> str:
    if isinstance(resolved_selection, dict):
        selected_assets = [
            item
            for item in resolved_selection.get("resolved", [])
            if isinstance(item, dict) and isinstance(item.get("asset"), dict)
        ]
    else:
        ordered_assets = sorted(
            [
                asset
                for asset in state.get("assets", [])
                if isinstance(asset, dict) and bool(asset.get("selected"))
            ],
            key=lambda asset: _non_negative_int(asset.get("selection_order")),
        )
        manifest_records: Dict[str, Dict[str, Any]] | None = None
        if any(
            _clean(asset.get("source_kind")).casefold() == "project"
            and bool(asset.get("registered"))
            for asset in ordered_assets
        ):
            try:
                project_root = _clean(state.get("project_root"))
                manifest_records = (
                    _manifest_for_selection(Path(project_root), ordered_assets, catalog_root=state.get("catalog_root")) if project_root else {}
                )
            except Exception:
                manifest_records = {}
        selected_assets = [
            {
                "asset": asset,
                "selection_order": _non_negative_int(
                    asset.get("selection_order")
                ),
                "relative_path": _verified_project_relative_path(
                    asset,
                    state,
                    manifest_records,
                ),
            }
            for asset in ordered_assets
        ]
    selected: List[Dict[str, Any]] = []
    for resolved_item in selected_assets:
        asset = resolved_item["asset"]
        selection_order = _non_negative_int(
            resolved_item.get("selection_order")
        )
        relative_path = _clean(resolved_item.get("relative_path"))
        if relative_path:
            selected.append(
                {
                    "order_key": asset["source_uid"],
                    "verified_asset": True,
                    "asset_library_id": asset["asset_library_id"],
                    "asset_id": asset["asset_id"],
                    "image_name": asset["image_name"],
                    "relative_path": relative_path,
                    "image_main_type": asset["image_main_type"],
                    "image_sub_type": asset["image_sub_type"],
                    "source_type": asset["source_type"],
                    "scope_candidate": asset["scope_candidate"],
                    "selection_order": selection_order,
                }
            )
        elif _clean(asset.get("source_kind")).casefold() == "user":
            selected.append(
                {
                    "order_key": asset["source_uid"],
                    "image_name": asset["image_name"],
                    "selection_order": selection_order,
                }
            )
    canonical = json.dumps(
        {
            "project_id": state.get("project_id", ""),
            "selected": selected,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _build_output_payload(
    state: Dict[str, Any],
    media_by_uid: Dict[str, Any] | None = None,
    resolved_selection: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    selection = (
        resolved_selection
        if isinstance(resolved_selection, dict)
        else _resolve_selected_assets(state, media_by_uid)
    )
    normalized = selection["state"]
    ordered_images: List[Dict[str, Any]] = []
    verified_assets: List[Dict[str, Any]] = []
    imported_images: List[Dict[str, Any]] = []
    for resolved_item in selection["resolved"]:
        asset = resolved_item["asset"]
        relative_path = _clean(resolved_item.get("relative_path"))
        output_index = _non_negative_int(resolved_item.get("selection_order"))
        descriptor = {
            "order_key": asset["source_uid"],
            "image_name": asset["image_name"],
            "selection_order": output_index,
        }
        ordered_images.append(descriptor)
        if not relative_path:
            imported_images.append(dict(descriptor))
            continue
        verified_assets.append(
            {
                "selected": True,
                "verified_asset": True,
                "binding_mode": "verified_asset",
                "order_key": asset["source_uid"],
                "source_uid": asset["source_uid"],
                "import_source_uid": _clean(resolved_item.get("import_source_uid")),
                "source_kind": "project",
                "asset_library_id": asset["asset_library_id"],
                "asset_id": asset["asset_id"],
                "image_name": asset["image_name"],
                "path": asset["path"],
                "relative_path": relative_path,
                "width": asset["width"],
                "height": asset["height"],
                "image_main_type": asset["image_main_type"],
                "image_sub_type": asset["image_sub_type"],
                "source_type": asset["source_type"],
                "custom_source_type": asset["custom_source_type"],
                "scope_candidate": asset["scope_candidate"],
                "color_pick_candidates": list(asset["color_pick_candidates"]),
                "selection_order": output_index,
                "binding_capabilities": {
                    "schema": IMAGE_BINDING_CAPABILITY_SCHEMA,
                    "version": IMAGE_BINDING_CAPABILITY_VERSION,
                    "image_source_frame_range": True,
                },
            }
        )
    return {
        "schema": OUTPUT_SCHEMA,
        "version": OUTPUT_VERSION,
        "mode": "image_asset",
        "project_id": normalized["project_id"],
        "project_uid": normalized["project_uid"],
        "project_root": normalized["project_root"],
        "selection_id": _selection_id(normalized, selection),
        "ordered_images": ordered_images,
        "verified_assets": verified_assets,
        "selected_assets": verified_assets,
        "imported_images": imported_images,
        "binding_contract": {
            "schema": IMAGE_BINDING_CAPABILITY_SCHEMA,
            "version": IMAGE_BINDING_CAPABILITY_VERSION,
            "source_identity_fields": ["source_uid", "order_key"],
            "image_source_frame_range": {
                "supported": True,
                "enabled_by_default": False,
            },
        },
        "media_resolution": {
            "selected_count": selection["selected_count"],
            "resolved_count": len(selection["resolved"]),
            "unresolved_count": len(selection["unresolved"]),
            "status": "partial" if selection["unresolved"] else "complete",
            "resolved": [
                {
                    "source_uid": item["source_uid"],
                    "requested_selection_order": item["requested_selection_order"],
                    "selection_order": item["selection_order"],
                }
                for item in selection["resolved"]
            ],
            "unresolved": [dict(item) for item in selection["unresolved"]],
        },
        "warnings": list(selection["warnings"]),
    }


def _build_synchronized_outputs(
    state: Dict[str, Any],
    media_by_uid: Dict[str, Any],
    *,
    resolution_cache: OrderedDict[str, Dict[str, Any]] | None = None,
    import_revision: int = 0,
    force: bool = False,
    normalized: bool = False,
) -> tuple[Dict[str, Any], List[str]]:
    """Build both public outputs from one immutable resolution snapshot."""
    selection = _resolve_selected_assets(
        state,
        media_by_uid,
        resolution_cache=resolution_cache,
        import_revision=import_revision,
        force=force,
        normalized=normalized,
    )
    return (
        _build_output_payload(
            selection["state"],
            media_by_uid,
            resolved_selection=selection,
        ),
        [item["media"] for item in selection["resolved"]],
    )


def _shot_asset_metadata(
    resolved_item: Dict[str, Any],
) -> Dict[str, Any]:
    """Return the rich per-image ASSET_OUT record used by remote consumers."""
    asset = resolved_item["asset"]
    source_uid = _clean(resolved_item.get("source_uid"))
    selection_order = _non_negative_int(resolved_item.get("selection_order"))
    relative_path = _clean(resolved_item.get("relative_path"))
    verified = bool(relative_path)
    metadata = {
        "selected": True,
        "verified_asset": verified,
        "binding_mode": "verified_asset" if verified else "external_image",
        "order_key": source_uid,
        "source_uid": source_uid,
        "import_source_uid": _clean(resolved_item.get("import_source_uid")) if verified else "",
        "source_kind": _clean(asset.get("source_kind")),
        "asset_project_uid": _clean(asset.get("asset_project_uid")),
        "asset_library_id": _clean(asset.get("asset_library_id")),
        "asset_id": _clean(asset.get("asset_id")),
        "image_name": _clean(asset.get("image_name")),
        "label": _clean(asset.get("image_name")),
        "width": _non_negative_int(asset.get("width")),
        "height": _non_negative_int(asset.get("height")),
        "image_main_type": _clean(asset.get("image_main_type")),
        "image_sub_type": _clean(asset.get("image_sub_type")),
        "source_type": _clean(asset.get("source_type")),
        "custom_source_type": _clean(asset.get("custom_source_type")),
        "scope_candidate": _clean(asset.get("scope_candidate")),
        "color_pick_candidates": [
            _clean(item)
            for item in (asset.get("color_pick_candidates") or [])
            if _clean(item)
        ],
        "selection_order": selection_order,
        "identity": {
            "asset_id": _clean(asset.get("asset_id")),
            "asset_library_id": _clean(asset.get("asset_library_id")),
            "source_uid": source_uid,
            "project_uid": _clean(asset.get("asset_project_uid")),
            "selection_order": selection_order,
            "source_kind": _clean(asset.get("source_kind")),
            "verified": verified,
        },
        "binding_capabilities": {
            "schema": IMAGE_BINDING_CAPABILITY_SCHEMA,
            "version": IMAGE_BINDING_CAPABILITY_VERSION,
            "image_source_frame_range": True,
        },
    }
    if asset.get("media_signature"):
        metadata["media_signature"] = _clean(asset["media_signature"])
    if verified:
        # This address stays in the internal Shot envelope. The actual local
        # file reference is paired separately in media_by_source_uid.
        metadata["relative_path"] = relative_path
    return metadata


def _shot_media_descriptors(
    ordered_source_uids: Sequence[str],
    media_by_source_uid: Dict[str, str],
) -> List[Dict[str, str]]:
    return [
        {
            "source_uid": source_uid,
            "media_value_sha256": hashlib.sha256(
                media_by_source_uid[source_uid].encode("utf-8")
            ).hexdigest(),
        }
        for source_uid in ordered_source_uids
        if source_uid in media_by_source_uid
    ]


def _shot_routing_metadata_sha256(snapshot: Dict[str, Any], generation: int) -> str:
    return _sha256_canonical({
        "channel_uuid": snapshot["channel_uuid"],
        "generation": generation,
        "project_id": snapshot["project_id"],
        "shots": snapshot["shots"],
        "ordered_assets": snapshot["ordered_assets"],
    })


def _build_shot_routing_snapshot(
    state: Dict[str, Any],
    media_by_uid: Dict[str, Any] | None = None,
    *,
    resolution_cache: OrderedDict[str, Dict[str, Any]] | None = None,
    import_revision: int = 0,
    force: bool = False,
    generation: int | None = None,
    normalized: bool = False,
) -> Dict[str, Any]:
    """Resolve one immutable metadata/media pair for every configured shot."""
    selection = _resolve_selected_assets(
        state,
        media_by_uid,
        resolution_cache=resolution_cache,
        import_revision=import_revision,
        force=force,
        normalized=normalized,
    )
    normalized = selection["state"]
    routing = normalized["shot_routing"]
    ordered_assets: List[Dict[str, Any]] = []
    media_by_source_uid: Dict[str, str] = {}
    seen_source_uids: set[str] = set()
    for item in selection["resolved"]:
        source_uid = _clean(item.get("source_uid"))
        media_value = _clean(item.get("media"))
        if not source_uid or not media_value or source_uid in seen_source_uids:
            continue
        seen_source_uids.add(source_uid)
        ordered_assets.append(
            {
                "source_uid": source_uid,
                "metadata": _shot_asset_metadata(item),
            }
        )
        media_by_source_uid[source_uid] = media_value
    resolved_uids = [item["source_uid"] for item in ordered_assets]
    resolved_set = set(resolved_uids)
    shots = [
        {
            "shot_uuid": shot["shot_uuid"],
            "number": shot["number"],
            "name": shot["name"],
            "revision": shot["revision"],
            "selected_source_uids": [
                uid
                for uid in shot["selected_source_uids"]
                if uid in resolved_set
            ],
        }
        for shot in routing["shots"]
    ]
    resolved_generation = max(
        1,
        _non_negative_int(
            routing.get("generation") if generation is None else generation
        ),
    )
    media_document = {
        "media_descriptors": _shot_media_descriptors(
            resolved_uids,
            media_by_source_uid,
        )
    }
    snapshot = {
        "schema": SHOT_ROUTING_SNAPSHOT_SCHEMA,
        "version": SHOT_ROUTING_SNAPSHOT_VERSION,
        "publisher_instance_uuid": routing["publisher_instance_uuid"],
        "channel_uuid": routing["channel_uuid"],
        "generation": resolved_generation,
        "project_id": _clean(normalized.get("project_id")),
        "media_sha256": _sha256_canonical(media_document),
        "shots": shots,
        "ordered_assets": ordered_assets,
        "media_by_source_uid": media_by_source_uid,
    }
    snapshot["metadata_sha256"] = _shot_routing_metadata_sha256(snapshot, resolved_generation)
    return snapshot


def _apply_shot_routing_state_facts(
    state: Dict[str, Any],
    snapshot: Dict[str, Any],
    publisher: Any = None,
) -> None:
    """Copy only compact counts/hashes from a private runtime snapshot."""
    routing_state = state.get("shot_routing")
    if not isinstance(routing_state, dict):
        return
    generation = _non_negative_int(snapshot.get("generation"))
    routing_state["generation"] = max(1, generation)
    # Only reuse the current publisher's private, immutable snapshot. Every
    # publication (including a forced refresh) creates a new snapshot object.
    shots = routing_state.get("shots", [])
    cached = getattr(publisher, "_hmb_shot_routing_facts", None)
    if cached and cached[0] is snapshot and cached[1] == generation:
        facts = cached[2]
        if all(isinstance(row, dict) and _clean(row.get("shot_uuid")) in facts for row in shots):
            for row in shots:
                row["media_count"], row["metadata_sha256"], row["media_sha256"] = facts[_clean(row["shot_uuid"])]
            return
    snapshot_shots = {
        item["shot_uuid"]: item
        for item in snapshot.get("shots", [])
        if isinstance(item, dict) and _clean(item.get("shot_uuid"))
    }
    assets_by_uid = {
        item["source_uid"]: item
        for item in snapshot.get("ordered_assets", [])
        if isinstance(item, dict) and _clean(item.get("source_uid"))
    }
    snapshot_media = snapshot.get("media_by_source_uid")
    if not isinstance(snapshot_media, dict):
        snapshot_media = {}
    facts = {}
    for shot in shots:
        if not isinstance(shot, dict):
            continue
        resolved_shot = snapshot_shots.get(_clean(shot.get("shot_uuid")))
        selected_uids = (
            list(resolved_shot.get("selected_source_uids", []))
            if isinstance(resolved_shot, dict)
            else []
        )
        selected_assets = [
            assets_by_uid[uid]
            for uid in selected_uids
            if uid in assets_by_uid
        ]
        selected_media = {
            uid: snapshot_media[uid]
            for uid in selected_uids
            if uid in snapshot_media
        }
        shot["media_count"] = len(selected_media)
        shot["metadata_sha256"] = _sha256_canonical(
            {
                "channel_uuid": snapshot.get("channel_uuid", ""),
                "generation": max(1, generation),
                "shot": resolved_shot or {},
                "ordered_assets": selected_assets,
            }
        )
        shot["media_sha256"] = _sha256_canonical(
            {
                "media_descriptors": _shot_media_descriptors(
                    selected_uids,
                    selected_media,
                )
            }
        )
        if resolved_shot is not None:
            facts[resolved_shot["shot_uuid"]] = (shot["media_count"], shot["metadata_sha256"], shot["media_sha256"])
    if publisher is not None and getattr(publisher, "_hmb_shot_routing_cache", None) is snapshot:
        publisher._hmb_shot_routing_facts = (snapshot, generation, facts)


_OUTPUT_FINGERPRINT_ASSET_FIELDS = (
    "asset_library_id",
    "media_signature",
    "source_uid",
    "import_source_uid",
    "source_kind",
    "asset_project_uid",
    "asset_id",
    "image_name",
    "path",
    "relative_path",
    "width",
    "height",
    "image_main_type",
    "image_sub_type",
    "source_type",
    "custom_source_type",
    "scope_candidate",
    "registered",
    "selection_order",
    "media_ref_kind",
    "connected",
)


def _catalog_shot_rows(routing: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Only these ordered fields are public in a media-free catalog."""
    return [
        {"shot_uuid": row["shot_uuid"], "number": row["number"],
         "name": row["name"], "revision": row["revision"]}
        for row in routing["shots"]
    ]


def _project_output_fingerprint(
    state: Dict[str, Any],
    media_by_uid: Dict[str, Any] | None = None,
    import_revision: int = 0,
) -> str:
    """Fingerprint an in-memory output-resolution snapshot.

    UI fields are intentionally excluded so a search, language, or panel click
    does not touch the filesystem. Manifest polling advances the state signature
    for normal UI updates, while ``process()`` forces a fresh filesystem-backed
    resolution before execution.
    """
    selected = sorted(
        [
            asset
            for asset in state.get("assets", [])
            if isinstance(asset, dict) and bool(asset.get("selected"))
        ],
        key=lambda asset: _non_negative_int(asset.get("selection_order")),
    )[:MAX_SELECTED_IMAGES]
    selected_payload: List[Dict[str, Any]] = []
    for asset in selected:
        item = {
            field: asset.get(field)
            for field in _OUTPUT_FINGERPRINT_ASSET_FIELDS
        }
        item["color_pick_candidates"] = list(
            asset.get("color_pick_candidates") or []
        )
        if _clean(asset.get("source_kind")).casefold() != "project":
            item["import_revision"] = _non_negative_int(import_revision)
        selected_payload.append(item)

    canonical = json.dumps(
        {
            "project_root": _clean(state.get("project_root")),
            "project_id": _clean(state.get("project_id")),
            "project_uid": _clean(state.get("project_uid")),
            "project_cache_uid": _clean(state.get("project_cache_uid")),
            "manifest_signature": _clean(state.get("manifest_signature")),
            "scan_revision": _non_negative_int(state.get("scan_revision")),
            "selected": selected_payload,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _repair_output_port(
    node: Any,
    parameter_name: str,
    display_name: str,
) -> None:
    parameter = _get_parameter_obj(node, parameter_name)
    if parameter is None:
        return
    try:
        parameter.hide = True
    except Exception as exc:
        _diagnostic_exception(
            f"{parameter_name} hide repair failed",
            exc,
        )
    try:
        parameter.hide_property = True
    except Exception as exc:
        _diagnostic_exception(
            f"{parameter_name} hide-property repair failed",
            exc,
        )
    try:
        current_ui = (
            getattr(parameter, "ui_options", None)
            or getattr(parameter, "_ui_options", None)
            or {}
        )
        if not isinstance(current_ui, dict):
            current_ui = {}
        current_ui.update(
            {
                "display_name": "",
                "compact": True,
                "height": 1,
                "min_height": 0,
                "max_height": 1,
                "is_full_width": True,
                "expandable": False,
                "hide": True,
                "hide_property": True,
                "hide_label": True,
                "hide_handles": True,
            }
        )
        parameter.ui_options = current_ui
    except Exception as exc:
        _diagnostic_exception(
            f"{parameter_name} UI repair failed",
            exc,
        )


def _add_output(node: Any) -> None:
    if parameter_exists(node, OUTPUT_PARAMETER):
        _repair_output_port(node, OUTPUT_PARAMETER, OUTPUT_DISPLAY_NAME)
        return
    kwargs: Dict[str, Any] = {
        "name": OUTPUT_PARAMETER,
        "tooltip": (
            "ASSET_OUT optionally shares selected images and available project, name, "
            "order, and taxonomy metadata with any downstream node. A verified "
            "registration may be edited by its registering account. HMBPromptLibrary may still "
            "select an effective per-shot Look Sub Type where its own taxonomy permits "
            "it, without making Prompt a prerequisite."
        ),
        "default_value": "",
        "type": "str",
        "output_type": "str",
        "input_types": [],
        "allow_input": False,
        "allow_output": True,
        "allow_property": False,
        "hide_property": True,
        "settable": False,
        "ui_options": {
            "display_name": "",
            "compact": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "is_full_width": True,
            "expandable": False,
            "hide": True,
            "hide_property": True,
            "hide_label": True,
            "hide_handles": True,
        },
    }
    modes = _mode_set("OUTPUT")
    if modes is not None:
        kwargs["allowed_modes"] = modes
    try:
        _safe_add_parameter(node, **kwargs)
    finally:
        _repair_output_port(node, OUTPUT_PARAMETER, OUTPUT_DISPLAY_NAME)


def _add_media_output(node: Any) -> None:
    if parameter_exists(node, MEDIA_OUTPUT_PARAMETER):
        _repair_output_port(
            node,
            MEDIA_OUTPUT_PARAMETER,
            MEDIA_OUTPUT_DISPLAY_NAME,
        )
        return
    kwargs: Dict[str, Any] = {
        "name": MEDIA_OUTPUT_PARAMETER,
        "tooltip": (
            "Ordered selected image media list. Connect this output to a "
            "generator multi-image input; its order exactly matches "
            "ordered_images in IMAGE_ASSET_OUT and Prompt @image1 through "
            "@image50."
        ),
        "default_value": [],
        "type": "list[str]",
        "output_type": "list[str]",
        "input_types": [],
        "allow_input": False,
        "allow_output": True,
        "allow_property": False,
        "hide_property": True,
        "settable": False,
        "ui_options": {
            "display_name": "",
            "compact": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "is_full_width": True,
            "expandable": False,
            "hide": True,
            "hide_property": True,
            "hide_label": True,
            "hide_handles": True,
        },
    }
    modes = _mode_set("OUTPUT")
    if modes is not None:
        kwargs["allowed_modes"] = modes
    try:
        _safe_add_parameter(node, **kwargs)
    finally:
        _repair_output_port(
            node,
            MEDIA_OUTPUT_PARAMETER,
            MEDIA_OUTPUT_DISPLAY_NAME,
        )


def _add_image_bash_outputs(node: Any) -> None:
    for name, kind, default in ((IMAGE_BASH_IMAGES_OUTPUT_PARAMETER, "list[ImageUrlArtifact]", []),
                                (IMAGE_BASH_CONTEXT_OUTPUT_PARAMETER, "dict", {})):
        if not parameter_exists(node, name):
            kwargs = {"name": name, "type": kind, "output_type": kind, "default_value": default,
                "input_types": [], "allow_input": False, "allow_output": True, "allow_property": False,
                "settable": False, "ui_options": {"hide": True, "hide_property": True, "hide_handles": True,
                    "height": 1, "min_height": 0, "max_height": 1}}
            modes = _mode_set("OUTPUT")
            if modes is not None:
                kwargs["allowed_modes"] = modes
            _safe_add_parameter(node, **kwargs)


def _build_image_bash_outputs(state: Dict[str, Any], media_by_uid: Dict[str, Any] | None = None,
                              *, resolution_cache: Any = None, import_revision: int = 0,
                              force: bool = False) -> tuple[list[Any], Dict[str, Any]] | None:
    """Resolve a separate workspace; never modify the five Shot selections.

    Missing inputs retain the last good pair instead of silently deleting
    canvas layers. Duplicate catalog assets remain distinct input instances.
    """
    workspace = state["image_bash_workspace"]
    if not workspace:
        return [], {}
    instances = workspace["instances"]
    scoped = _image_bash_selection_state(state)
    selection = _resolve_selected_assets(scoped, media_by_uid, resolution_cache=resolution_cache,
        import_revision=import_revision, force=force, normalized=True)
    resolved = {row["source_uid"]: row for row in selection["resolved"]}
    if any(row["source_uid"] not in resolved for row in instances):
        return None
    if instances:
        from griptape.artifacts.image_url_artifact import ImageUrlArtifact
    records, images = [], []
    for instance in instances:
        item = resolved[instance["source_uid"]]
        asset, url = item["asset"], item["media"]
        record = {"source_uid": instance["instance_id"], "catalog_uid": instance["source_uid"],
                  "url": url, "name": _clean(asset.get("image_name")) or "Image"}
        if asset.get("media_signature"):
            record["media_signature"] = _clean(asset["media_signature"])
        records.append(record)
        images.append(ImageUrlArtifact(value=url, name=record["name"]))
    return images, {"schema": IMAGE_BASH_CONTEXT_SCHEMA, "workspace_id": workspace["workspace_id"],
                    "revision": workspace["revision"], "ready": True, "records": records,
                    "preparation_phase": "ready", "requested_count": len(instances)}


def _image_bash_selection_state(state: Dict[str, Any]) -> Dict[str, Any]:
    """Select workspace assets without changing any authored Shot selection."""
    instances = state.get("image_bash_workspace", {}).get("instances", [])
    order = {row["source_uid"]: index + 1 for index, row in enumerate(instances)}
    return dict(state, assets=[dict(asset, selected=asset["source_uid"] in order,
        selection_order=order.get(asset["source_uid"], 0)) for asset in state["assets"]])


def _add_shot_asset_output(node: Any) -> None:
    """Add the tiny dependency token used by cable-free Shot routing.

    The token is deliberately not a second metadata payload.  Prompt resolves
    the exact registered source node behind this edge and reads one private,
    atomically paired metadata/media snapshot from it.
    """

    if parameter_exists(node, SHOT_ASSET_OUTPUT_PARAMETER):
        parameter = _get_parameter_obj(node, SHOT_ASSET_OUTPUT_PARAMETER)
    else:
        kwargs: Dict[str, Any] = {
            "name": SHOT_ASSET_OUTPUT_PARAMETER,
            "tooltip": "Hidden compact Shot dependency token; no media is stored here.",
            "default_value": "",
            "type": "str",
            "output_type": "str",
            "input_types": [],
            "allow_input": False,
            "allow_output": True,
            "allow_property": False,
            "hide_property": True,
            "settable": False,
            "ui_options": {
                "display_name": "",
                "hide": True,
                "hide_property": True,
                "hide_label": True,
                "hide_handles": True,
                "height": 1,
                "min_height": 0,
                "max_height": 1,
                "compact": True,
                "is_full_width": True,
                "expandable": False,
            },
        }
        modes = _mode_set("OUTPUT")
        if modes is not None:
            kwargs["allowed_modes"] = modes
        _safe_add_parameter(node, **kwargs)
        parameter = _get_parameter_obj(node, SHOT_ASSET_OUTPUT_PARAMETER)
    if parameter is None:
        return
    try:
        parameter.hide = True
        parameter.hide_property = True
        options = dict(getattr(parameter, "ui_options", {}) or {})
        options.update(
            {
                "display_name": "",
                "hide": True,
                "hide_property": True,
                "hide_label": True,
                "hide_handles": True,
                "height": 1,
                "min_height": 0,
                "max_height": 1,
                "compact": True,
                "is_full_width": True,
                "expandable": False,
            }
        )
        parameter.ui_options = options
    except Exception:
        pass


def _add_image_import_input(node: Any) -> None:
    if parameter_exists(node, IMAGE_IMPORT_PARAMETER):
        return
    _ensure_import_child_removal_observers(node)
    tooltip = (
        "Optional external images appended to IMAGE_OUT with their readable content "
        "and available name/order metadata. Project verification fields remain "
        "unspecified until registered, but their absence never restricts creative use. "
        "Accepts ImageArtifact, ImageUrlArtifact, local paths, and image lists. "
        f"At most {MAX_SELECTED_IMAGES} images are published."
    )
    modes = _mode_set("INPUT")
    if ParameterList is not None:
        kwargs: Dict[str, Any] = {
            "name": IMAGE_IMPORT_PARAMETER,
            "input_types": [
                "ImageUrlArtifact",
                "ImageArtifact",
                "str",
            ],
            "default_value": [],
            "tooltip": tooltip,
            "max_items": MAX_SELECTED_IMAGES,
            "collapsed": True,
            "grid": False,
            "ui_options": {
                "display_name": "IMAGE_IMPORT_IN",
                "expander": True,
                "collapsed": True,
                "hide_property": True,
            },
        }
        if modes is not None:
            kwargs["allowed_modes"] = modes
        try:
            node.add_parameter(ParameterList(**kwargs))
            return
        except Exception as exc:
            _diagnostic_exception("IMAGE_IMPORT_IN ParameterList setup failed", exc)
    kwargs = {
        "name": IMAGE_IMPORT_PARAMETER,
        "default_value": [],
        "type": "list",
        "input_types": [
            "ImageUrlArtifact",
            "ImageArtifact",
            "str",
            "list",
        ],
        "allow_input": True,
        "allow_output": False,
        "allow_property": False,
        "tooltip": tooltip,
        "ui_options": {
            "display_name": "IMAGE_IMPORT_IN",
            "compact": True,
            "hide_property": True,
        },
    }
    if modes is not None:
        kwargs["allowed_modes"] = modes
    _safe_add_parameter(node, **kwargs)


def _add_widget_state(node: Any) -> None:
    if parameter_exists(node, WIDGET_STATE_PARAMETER):
        return
    kwargs: Dict[str, Any] = {
        "name": WIDGET_STATE_PARAMETER,
        "default_value": _json_text(_default_state()),
        "type": "str",
        "input_types": [],
        "allow_input": False,
        "allow_output": False,
        "allow_property": True,
        "ui_options": {
            "display_name": "HMBImageAssetLibrary",
            "is_full_width": True,
            "height": ASSET_NODE_HEIGHT,
            "min_height": 560,
            "width": ASSET_NODE_WIDTH,
            "min_width": 760,
            "resizable": True,
        },
    }
    modes = _mode_set("PROPERTY")
    if modes is not None:
        kwargs["allowed_modes"] = modes
    parameter = None
    last: Exception | None = None
    for attempt in _parameter_attempts(kwargs):
        if Widget is not None:
            try:
                parameter = Parameter(
                    **{
                        **attempt,
                        "traits": {
                            Widget(
                                name=WIDGET_NAME,
                                library=WIDGET_LIBRARY_NAME,
                            )
                        },
                    }
                )
                break
            except Exception as exc:
                last = exc
        try:
            parameter = Parameter(**attempt)
            break
        except Exception as exc:
            last = exc
    if parameter is None:
        raise last or RuntimeError("Unable to add HMB image asset widget state.")
    if Widget is not None:
        try:
            find = getattr(parameter, "find_elements_by_type", None)
            existing = list(find(Widget, True)) if callable(find) else []
            if not existing:
                parameter.add_trait(
                    Widget(name=WIDGET_NAME, library=WIDGET_LIBRARY_NAME)
                )
        except Exception:
            pass
    node.add_parameter(parameter)


def _add_thumbnail_patch_bridge(node: Any) -> None:
    if parameter_exists(node, THUMBNAIL_PATCH_PARAMETER):
        parameter = _get_parameter_obj(node, THUMBNAIL_PATCH_PARAMETER)
    else:
        # Only a new bridge needs a default. A restored one already has an owner.
        try:
            runtime_id = _normalize_state(
                _get_parameter_raw(node, WIDGET_STATE_PARAMETER)
            )["shot_routing"]["publisher_instance_uuid"]
        except Exception:
            runtime_id = ""
        kwargs: Dict[str, Any] = {
            "name": THUMBNAIL_PATCH_PARAMETER,
            "default_value": _default_thumbnail_bridge(runtime_id),
            "type": "dict",
            "input_types": ["dict"],
            "allow_input": False,
            "allow_output": False,
            "allow_property": True,
            "settable": True,
            "ui_options": {
                "display_name": "",
                "is_full_width": True,
                "height": 0,
                "min_height": 0,
                "max_height": 0,
                "expandable": False,
                "compact": True,
                "resizable": False,
                "hide_label": True,
                "hide_handles": True,
                # Native hide=True excludes the property from the editor's
                # allocator entirely, so no transport widget would mount.
                # The dedicated inert widget hides itself without removing
                # its supported PROPERTY/onChange transport lifecycle.
                "hide": False,
                "hide_property": False,
            },
        }
        modes = _mode_set("PROPERTY")
        if modes is not None:
            kwargs["allowed_modes"] = modes
        parameter = None
        last: Exception | None = None
        for attempt in _parameter_attempts(kwargs):
            try:
                parameter = Parameter(**attempt)
                break
            except Exception as exc:
                last = exc
        if parameter is None:
            raise last or RuntimeError(
                "Unable to add HMB image thumbnail patch bridge."
            )
        if Widget is not None:
            try:
                parameter.add_trait(
                    Widget(
                        name=THUMBNAIL_BRIDGE_WIDGET_NAME,
                        library=WIDGET_LIBRARY_NAME,
                    )
                )
            except Exception:
                pass
        node.add_parameter(parameter)
    for attribute, setting in (
        ("type", "dict"),
        ("input_types", ["dict"]),
        ("settable", True),
        ("hide", False),
        ("hide_property", False),
        ("serializable", True),
    ):
        try:
            setattr(parameter, attribute, setting)
        except Exception:
            pass
    if Widget is not None:
        try:
            finder = getattr(parameter, "find_elements_by_type", None)
            existing = list(finder(Widget, True)) if callable(finder) else []
            if not existing:
                parameter.add_trait(
                    Widget(
                        name=THUMBNAIL_BRIDGE_WIDGET_NAME,
                        library=WIDGET_LIBRARY_NAME,
                    )
                )
        except Exception:
            pass
    try:
        options = dict(getattr(parameter, "ui_options", {}) or {})
        options.update(
            {
                "display_name": "",
                "height": 0,
                "min_height": 0,
                "max_height": 0,
                "expandable": False,
                "compact": True,
                "resizable": False,
                "hide_label": True,
                "hide_handles": True,
                "hide": False,
                "hide_property": False,
            }
        )
        parameter.ui_options = options
    except Exception:
        pass


def _image_output_side_effect_local(node: Any) -> Any:
    local = getattr(node, "_hmb_output_side_effect_local", None)
    if local is None:
        local = threading.local()
        setattr(node, "_hmb_output_side_effect_local", local)
    return local


def _is_image_output_side_effect_callback(node: Any) -> bool:
    return int(
        getattr(_image_output_side_effect_local(node), "depth", 0) or 0
    ) > 0


def _begin_image_output_side_effect_callback(node: Any) -> None:
    local = _image_output_side_effect_local(node)
    local.depth = int(getattr(local, "depth", 0) or 0) + 1


def _end_image_output_side_effect_callback(node: Any) -> None:
    local = _image_output_side_effect_local(node)
    local.depth = max(0, int(getattr(local, "depth", 0) or 0) - 1)


def _propagate_image_output_to_connections(
    node: Any,
    name: str,
    value: Any,
    *,
    owner_pending: Any = None,
    pending_attribute: str = "_hmb_pending_output_notifications",
) -> None:
    """Forward one late compact output through real retained-mode edges."""

    def still_owned() -> bool:
        if owner_pending is None:
            return True
        pending = getattr(node, pending_attribute, None)
        return isinstance(pending, dict) and pending.get(name) is owner_pending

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

    node_name = _clean(getattr(node, "name", ""))
    if not node_name or not still_owned():
        return
    if not node._scan_owner_is_current() or not still_owned():
        return
    workflow = getattr(node, "workflow", None)
    if workflow is None:
        # A detached node can stage its outputs before a workflow opens. There
        # are no live graph edges to notify during that interval.
        try:
            from griptape_nodes.retained_mode.engine import current_engine, has_current_engine
        except ImportError:
            pass
        else:
            if not has_current_engine():
                return
            open_workflows = getattr(current_engine(), "open_workflows", None)
            if open_workflows is not None and not open_workflows.all_open():
                return
    request = getattr(workflow, "handle_request", GriptapeNodes.handle_request)
    result = request(
        ListConnectionsForNodeRequest(
            node_name=node_name,
            broadcast_result=False,
            failure_log_level=logging.DEBUG,
        )
    )
    if not isinstance(result, ListConnectionsForNodeResultSuccess):
        details = _clean(getattr(result, "result_details", ""))
        raise RuntimeError(
            details or f"Griptape could not inspect outgoing {name} connections."
        )
    source_parameter = _get_parameter_obj(node, name)
    data_type = _clean(getattr(source_parameter, "output_type", "")) or _clean(
        getattr(source_parameter, "type", "")
    )
    for connection in result.outgoing_connections:
        if not still_owned():
            return
        if _clean(getattr(connection, "source_parameter_name", "")) != name:
            continue
        target_node_name = _clean(getattr(connection, "target_node_name", ""))
        target_parameter_name = _clean(
            getattr(connection, "target_parameter_name", "")
        )
        if not target_node_name or not target_parameter_name:
            continue
        set_result = request(
            SetParameterValueRequest(
                node_name=target_node_name,
                parameter_name=target_parameter_name,
                value=value,
                data_type=data_type or None,
                incoming_connection_source_node_name=node_name,
                incoming_connection_source_parameter_name=name,
                failure_log_level=logging.DEBUG,
            )
        )
        if not still_owned():
            return
        if not isinstance(set_result, SetParameterValueResultSuccess):
            from griptape_nodes.retained_mode.events.node_events import GetAllNodeInfoRequest

            details = _clean(getattr(set_result, "result_details", ""))
            # The SDK checks the destination's current lock while applying the
            # write, including when the destination lives in another process.
            target = request(GetAllNodeInfoRequest(node_name=target_node_name,
                             broadcast_result=False, failure_log_level=logging.DEBUG))
            if getattr(target, "locked", False):
                continue
            raise RuntimeError(
                details
                or (
                    f"Griptape rejected {node_name}.{name} propagation to "
                    f"{target_node_name}.{target_parameter_name}."
                )
            )


def _stage_and_notify_image_output_pair(
    node: Any,
    asset_output: Any,
    media_output: Any,
    shot_asset_output: Any | None = None,
    *,
    stage_outputs: bool = True,
    replace_pending: bool = True,
    notify_unchanged_shot: bool = False,
) -> None:
    """Stage both sibling caches, then independently notify live connections."""
    output_values = getattr(node, "parameter_output_values", None)
    synchronized_outputs: tuple[tuple[str, Any], ...] = (
        (OUTPUT_PARAMETER, asset_output),
        (MEDIA_OUTPUT_PARAMETER, media_output),
    )
    current_shot_output = (
        output_values.get(SHOT_ASSET_OUTPUT_PARAMETER)
        if isinstance(output_values, dict)
        else getattr(node, SHOT_ASSET_OUTPUT_PARAMETER, None)
    )
    # Exact media readiness can change while a restored Shot token stays equal.
    # Only its validated completion callback requests this one extra wake.
    shot_output_changed = bool(
        shot_asset_output is not None
        and (current_shot_output != shot_asset_output or notify_unchanged_shot)
    )
    if shot_output_changed:
        synchronized_outputs += ((SHOT_ASSET_OUTPUT_PARAMETER, shot_asset_output),)
    # A synchronous subscriber to the first notification can read the sibling
    # port immediately, so both retained-mode caches must already be current.
    if stage_outputs:
        staged_outputs = synchronized_outputs
        if shot_asset_output is not None and not shot_output_changed:
            staged_outputs += ((SHOT_ASSET_OUTPUT_PARAMETER, shot_asset_output),)
        for name, value in staged_outputs:
            set_output(node, name, value)

    if replace_pending:
        generation = (
            int(getattr(node, "_hmb_output_notification_generation", 0)) + 1
        )
        node._hmb_output_notification_generation = generation
        node._hmb_pending_output_notifications = {
            name: (generation, value)
            for name, value in synchronized_outputs
        }

    publisher = getattr(node, "publish_update_to_parameter", None)
    if not callable(publisher):
        node._hmb_pending_output_notifications = {}
        return
    pending = getattr(node, "_hmb_pending_output_notifications", {})
    if not isinstance(pending, dict) or not pending:
        return
    notification_errors: List[tuple[str, Exception]] = []
    for name, pending_item in list(pending.items()):
        if (
            not isinstance(pending_item, tuple)
            or len(pending_item) != 2
        ):
            continue
        owner_generation, value = pending_item
        current_pending = getattr(
            node,
            "_hmb_pending_output_notifications",
            {},
        )
        current_item = (
            current_pending.get(name)
            if isinstance(current_pending, dict)
            else None
        )
        if (
            not isinstance(current_item, tuple)
            or len(current_item) != 2
            or current_item[0] != owner_generation
            or current_item is not pending_item
        ):
            continue
        try:
            publisher(name, value)
        except Exception as error:
            current_pending = getattr(
                node,
                "_hmb_pending_output_notifications",
                {},
            )
            current_item = (
                current_pending.get(name)
                if isinstance(current_pending, dict)
                else None
            )
            if (
                isinstance(current_item, tuple)
                and len(current_item) == 2
                and current_item[0] == owner_generation
                and current_item is pending_item
            ):
                notification_errors.append((name, error))
        else:
            current_pending = getattr(
                node,
                "_hmb_pending_output_notifications",
                {},
            )
            current_item = (
                current_pending.get(name)
                if isinstance(current_pending, dict)
                else None
            )
            if (
                isinstance(current_item, tuple)
                and len(current_item) == 2
                and current_item[0] == owner_generation
                and current_item is pending_item
            ):
                try:
                    if (
                        name == SHOT_ASSET_OUTPUT_PARAMETER
                        and not _is_image_output_side_effect_callback(node)
                    ):
                        _propagate_image_output_to_connections(
                            node,
                            name,
                            value,
                            owner_pending=pending_item,
                        )
                except Exception as error:
                    current_pending = getattr(
                        node,
                        "_hmb_pending_output_notifications",
                        {},
                    )
                    if (
                        isinstance(current_pending, dict)
                        and current_pending.get(name) is pending_item
                    ):
                        notification_errors.append((f"{name} graph", error))
                else:
                    current_pending = getattr(
                        node,
                        "_hmb_pending_output_notifications",
                        {},
                    )
                    if (
                        isinstance(current_pending, dict)
                        and current_pending.get(name) is pending_item
                    ):
                        current_pending.pop(name, None)
    if notification_errors:
        failed_ports = ", ".join(
            f"{name} ({type(error).__name__})"
            for name, error in notification_errors
        )
        raise RuntimeError(
            "Synchronized image output notification failed after both output "
            f"caches were staged: {failed_ports}."
        ) from notification_errors[0][1]


class _ImageAssetSelectionPreparing(ValueError):
    hmb_image_asset_selection_preparing = True


def _widget_assignment_digest(value: Any) -> str:
    raw = dict(_parse_mapping(value))
    raw.pop(WIDGET_RUNTIME_LEASE_KEY, None)
    return hashlib.sha256(json.dumps(raw, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode("utf-8")).hexdigest()


def _is_registered_asset_node(engine: Any, node: Any) -> bool:
    try:
        from griptape_nodes.node_library.library_registry import LibraryRegistry
        metadata = getattr(node, "metadata", {})
        library = LibraryRegistry.get_library_for_node_type("HMBImageAssetLibrary", WIDGET_LIBRARY_NAME)
        return (isinstance(metadata, dict) and metadata.get("library") == WIDGET_LIBRARY_NAME
            and metadata.get("node_type") == "HMBImageAssetLibrary"
            and type(node) is library.get_node_class("HMBImageAssetLibrary")
            and Path(inspect.getfile(type(node))).resolve() == (_THIS_DIR / "HMBImageAssetLibrary.py").resolve()
            and engine.node_manager.get_node_by_name(node.name) is node)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def _install_asset_initial_value_admission(engine: Any) -> None:
    """Carry only a real, revocable SDK initial assignment into value hooks.

    Saved files and clipboard imports can restore legacy values before inputs
    exist. They may initialize a pristine node once, never overwrite a live
    node merely by claiming initial_setup in their JSON. The context is shared
    by this engine across module reloads, and expires even in copied contexts.
    """
    from griptape_nodes.exe_types.node_types import BaseNode
    from griptape_nodes.retained_mode.events.parameter_events import (
        SetParameterValueRequest,
        SetParameterValueResultSuccess,
    )
    altered_state_field = SetParameterValueResultSuccess.__dataclass_fields__["altered_workflow_state"]
    retired_result_fields = {"altered_workflow_state": False} if altered_state_field.init else {}
    manager = engine.event_manager
    mapping = getattr(manager, "_request_type_to_manager", None)
    if not isinstance(mapping, dict):
        raise RuntimeError("SDK 이미지 라이브러리 복원 요청 경계를 확인할 수 없습니다.")
    original = mapping.get(SetParameterValueRequest)
    installed = getattr(manager, "_hmb_asset_initial_value_admission", None)
    if original is installed and installed is not None:
        return
    # The existing Bash wrapper shares this handler. Recognize its exact
    # captured predecessor so alternating Asset/Bash constructors do not grow
    # a new wrapper per node. Do not alter the Bash installer or its identity.
    bash = getattr(manager, "_hmb_bash_initial_value_admission", None)
    if installed is not None and original is bash and inspect.isfunction(bash):
        if inspect.getclosurevars(bash).nonlocals.get("original") is installed:
            return
    if not callable(original):
        raise RuntimeError("SDK 이미지 라이브러리 복원 핸들러를 확인할 수 없습니다.")
    try:
        dispatch = inspect.unwrap(original)
    except ValueError as exc:
        raise RuntimeError("SDK 이미지 라이브러리 복원 핸들러 체인이 올바르지 않습니다.") from exc
    # RemoteHandler and other callable objects have special dispatch identity.
    if not (inspect.isfunction(dispatch) or inspect.ismethod(dispatch)):
        return
    if inspect.ismethod(dispatch) and (dispatch.__self__ is not engine.node_manager
            or getattr(dispatch.__self__, dispatch.__name__, None) != dispatch):
        return
    context = getattr(manager, "_hmb_asset_initial_assignment_context", None)
    if not isinstance(context, contextvars.ContextVar):
        context = contextvars.ContextVar("hmb_asset_initial_assignment", default=None)
        manager._hmb_asset_initial_assignment_context = context
    workspace_context = getattr(manager, "_hmb_asset_workspace_assignment_context", None)
    if not isinstance(workspace_context, contextvars.ContextVar):
        workspace_context = contextvars.ContextVar("hmb_asset_workspace_assignment", default=None)
        manager._hmb_asset_workspace_assignment_context = workspace_context
    def target(request):
        if request.initial_setup is not True or request.parameter_name not in {
                WIDGET_STATE_PARAMETER, THUMBNAIL_PATCH_PARAMETER}:
            return None
        try:
            node = (engine.node_manager.get_node_by_name(request.node_name)
                if request.node_name is not None else engine.context_manager.get_current_node())
        except (AttributeError, KeyError, RuntimeError, ValueError):
            return None
        return node if _is_registered_asset_node(engine, node) else None
    def lease_for(request):
        return {"node": target(request), "parameter": request.parameter_name,
            "active": True, "allowed": set()}
    def workspace_lease_for(request):
        node = None
        if request.parameter_name == WIDGET_STATE_PARAMETER and request.initial_setup is not True:
            try:
                candidate = (engine.node_manager.get_node_by_name(request.node_name)
                    if request.node_name is not None else engine.context_manager.get_current_node())
                if _is_registered_asset_node(engine, candidate):
                    node = candidate
            except (AttributeError, KeyError, RuntimeError, ValueError):
                pass
        return {"node": node, "active": True, "is_output": getattr(request, "is_output", False), "stage": None}
    def finish_workspace(lease):
        node = lease.get("node")
        if node is not None:
            node._finish_workspace_assignment(lease)

    def discard_retired_background_read(request, workflow):
        # A request already queued by the editor can outlive its node. The SDK
        # normally rejects it before calling a node hook. This transient,
        # non-authoring carrier has nothing to update in the bound workflow.
        if (request.parameter_name != THUMBNAIL_PATCH_PARAMETER or not request.node_name
                or request.initial_setup or request.is_output
                or request.incoming_connection_source_node_name is not None
                or request.incoming_connection_source_parameter_name is not None or workflow is None):
            return None
        raw = _parse_mapping(request.value)
        operation = raw.get("operation")
        request_id = raw.get("request_id")
        if (raw.get("schema") != THUMBNAIL_BRIDGE_SCHEMA
                or type(raw.get("version")) is not int or raw["version"] != THUMBNAIL_BRIDGE_VERSION
                or raw.get("phase") != "request"
                or operation not in ("widget_authority", "hydrate", "catalog_probe", "catalog_page")
                or not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 128
                or not _uuid_text(raw.get("runtime_instance_id"))):
            return None
        if workflow.objects.get_as_type(request.node_name, BaseNode) is not None:
            return None
        result = SetParameterValueResultSuccess(
            finalized_value=None, data_type="dict",
            result_details="Obsolete ImageAsset background request discarded.",
            **retired_result_fields,
        )
        if not altered_state_field.init:
            result.altered_workflow_state = False
        return result

    if inspect.iscoroutinefunction(original) or inspect.iscoroutinefunction(getattr(original, "__call__", None)):
        async def wrapped(request, *args, **kwargs):
            retired = discard_retired_background_read(request, kwargs.get("workflow"))
            if retired is not None:
                return retired
            lease = lease_for(request)
            token = context.set(lease)
            workspace = workspace_lease_for(request)
            workspace_token = workspace_context.set(workspace)
            try:
                return await original(request, *args, **kwargs)
            finally:
                try:
                    finish_workspace(workspace)
                finally:
                    workspace["active"] = False
                    workspace_context.reset(workspace_token)
                    lease["active"] = False
                    lease.pop("normalized_echo", None)
                    lease.pop("pending_normalized_wires", None)
                    context.reset(token)
    else:
        def wrapped(request, *args, **kwargs):
            retired = discard_retired_background_read(request, kwargs.get("workflow"))
            if retired is not None:
                return retired
            lease = lease_for(request)
            token = context.set(lease)
            workspace = workspace_lease_for(request)
            workspace_token = workspace_context.set(workspace)
            try:
                return original(request, *args, **kwargs)
            finally:
                try:
                    finish_workspace(workspace)
                finally:
                    workspace["active"] = False
                    workspace_context.reset(workspace_token)
                    lease["active"] = False
                    lease.pop("normalized_echo", None)
                    lease.pop("pending_normalized_wires", None)
                    context.reset(token)
    if mapping.get(SetParameterValueRequest) is not original:
        raise RuntimeError("SDK 이미지 라이브러리 복원 핸들러가 설치 중 변경되었습니다.")
    mapping[SetParameterValueRequest] = wrapped
    manager._hmb_asset_initial_value_admission = wrapped


class HMBImageAssetLibrary(DataNode):
    """Independent project image library and optional metadata source.

    The node owns project discovery plus the selected images and their available
    Asset ID / Image Name / taxonomy metadata. All readable image content and
    user metadata remain directly usable under the current goal. ASSET_OUT may
    optionally share them with a downstream Prompt. A verified registered Sub
    Type remains bound there while Target and Color Pick stay freely editable.
    """

    @staticmethod
    def start_catalog_warmup(stop: threading.Event) -> threading.Thread:
        """Prepare the workstation's visible catalog before verifying the share."""
        root = DEFAULT_PROJECTS_ROOT
        host_context = contextvars.copy_context()

        def prepare() -> None:
            started = time.monotonic()
            discovered = failures = 0
            _LOGGER.info("[HMB_IMAGE_CATALOG_WARMUP] started root=%s", root)
            catalog_root = _cached_catalog_spelling(Path(_project_root_text(root))).as_posix()
            prepared: set[str] = set()

            def warm(catalog: Dict[str, Any]) -> None:
                if stop.is_set():
                    return
                with _SHARED_CATALOG_CACHE_LOCK:
                    _WARM_PROJECT_LIST.update(catalog)
                # Decode a bounded number of local indexes and prepare their
                # cached posters. This does not open any source image or pin
                # a share read for a project the user has not selected.
                for project in catalog["projects"]:
                    path = project["path"]
                    if stop.is_set() or len(prepared) >= _LOCAL_CATALOG_PREVIEW_LIMIT:
                        break
                    if path in prepared:
                        continue
                    baseline = {"catalog_root": catalog["catalog_root"], "projects": catalog["projects"], "assets": []}
                    preview = _read_local_catalog_snapshot(path, baseline)
                    if preview is not None:
                        prepared.add(path)
                        _restore_cached_catalog_thumbnails(preview)

            try:
                local_projects = _read_local_project_list(catalog_root)
                if local_projects:
                    warm({"catalog_root": catalog_root, "projects": local_projects})
                if stop.is_set():
                    return
                catalog = _discover_shared_image_projects(root)
                discovered = len(catalog["projects"])
                warm(catalog)
            except Exception as exc:
                failures += 1
                _diagnostic_warning("Startup project discovery", exc)
            finally:
                _LOGGER.info(
                    "[HMB_IMAGE_CATALOG_WARMUP] %s projects=%d errors=%d elapsed=%.2fs",
                    "cancelled" if stop.is_set() else "finished", discovered, failures,
                    time.monotonic() - started,
                )

        worker = threading.Thread(target=host_context.run, args=(prepare,), name="HMBImageCatalogWarmup", daemon=True)
        worker.start()
        return worker

    def __init__(self, **kwargs: Any):
        self._hmb_widget_runtime_lease = str(uuid.uuid4())
        self._hmb_shot_status_lock = threading.RLock()
        self._hmb_image_bash_mutation_receipts: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._hmb_workspace_local_assignment = contextvars.ContextVar("hmb_asset_workspace_local", default=None)
        self._hmb_widget_constructing = True
        self._hmb_widget_live_authored = False
        self._hmb_widget_hydration_digest = ""
        # Widget callbacks can be delivered after a later click has already
        # committed. Keep the latest canonical local transaction so an older
        # callback cannot roll back selection/filter/dropdown state.
        self._hmb_last_accepted_widget_state: str | None = None
        self._hmb_last_accepted_widget_revisions = (0, 0)
        self._hmb_last_accepted_thumbnail_revision = 0
        self._hmb_restoring_widget_state = False
        serialized_metadata = kwargs.get("metadata")
        restored_size = (
            dict(serialized_metadata.get("size") or {})
            if isinstance(serialized_metadata, dict)
            and isinstance(serialized_metadata.get("size"), dict)
            else {}
        )
        super().__init__(**kwargs)
        if restored_size:
            current_metadata = dict(getattr(self, "metadata", {}) or {})
            current_metadata["size"] = restored_size
            self.metadata = current_metadata
        self.category = "HMB_GP_Production"
        self.description = (
            "Independent project image asset tree with optional Main Type/Sub Type "
            "metadata and additive downstream binding output."
        )
        self._hmb_state_syncing = False
        self._hmb_thumbnail_bridge_syncing = False
        self._hmb_refresh_revision = 0
        self._hmb_refresh_authority = None
        self._hmb_manifest_poll_received = False
        self._hmb_manifest_poll_pending = False
        self._hmb_last_manifest_poll_nonce = ""
        self._hmb_last_manifest_poll_error = ""
        self._hmb_scan_lock = threading.RLock()
        self._hmb_scan_generation = 0
        self._hmb_scan_pending_key = ""
        self._hmb_scan_thread: threading.Thread | None = None
        self._hmb_scan_pending_result: tuple[int, str, str, Dict[str, Any]] | None = None
        self._hmb_thumbnail_lock = threading.RLock()
        self._hmb_thumbnail_generation = 0
        self._hmb_thumbnail_pending_key = ""
        self._hmb_thumbnail_thread: threading.Thread | None = None
        self._hmb_thumbnail_pending_result: tuple[
            int,
            str,
            Dict[str, Any],
        ] | None = None
        self._hmb_import_thumbnail_lock = threading.RLock()
        self._hmb_import_thumbnail_generation = 0
        self._hmb_import_thumbnail_processing_generation = 0
        self._hmb_import_thumbnail_active_workers = 0
        self._hmb_import_thumbnail_queued_task: tuple[int, Callable[[], None]] | None = None
        self._hmb_import_thumbnail_thread: threading.Thread | None = None
        self._hmb_import_thumbnail_pending_result: tuple[
            int,
            Dict[str, tuple[str, str, str]],
        ] | None = None
        self._hmb_catalog_probe_lock = threading.RLock()
        self._hmb_catalog_probe_generation = 0
        self._hmb_catalog_probe_pending_key = ""
        self._hmb_catalog_probe_thread: threading.Thread | None = None
        self._hmb_catalog_probe_pending_result: tuple[
            int,
            str,
            Dict[str, Any],
        ] | None = None
        self._hmb_catalog_probe_last_manifest_at = 0.0
        self._hmb_catalog_probe_last_folder_at = 0.0
        self._hmb_catalog_probe_pending_folder_signature = ""
        self._hmb_catalog_probe_pending_folder_since = 0.0
        self._hmb_node_deleted = False
        self._hmb_initial_catalog_scan_pending = True
        # A newly registered ImageAsset may appear after Prompt. Its first
        # exact catalog result must advertise once, but a subsequently hydrated
        # saved workflow must never let this constructor-default scan win.
        self._hmb_fresh_registration_scan_key = ""
        # Constructor/default catalog scans are not serialized workflow
        # authority. The host initial_setup lifecycle or an explicit user
        # action adopts the aggregate before any whole-flow reconciliation.
        self._hmb_hydration_adopted = False
        try:
            # Griptape's outer React Flow node reads its first-render size from
            # metadata["size"].  Only fill a missing size so a restored node's
            # user-resized dimensions remain authoritative.
            metadata = dict(getattr(self, "metadata", {}) or {})
            saved_size = metadata.get("size")
            try:
                has_saved_size = (
                    isinstance(saved_size, dict)
                    and float(saved_size.get("width") or 0) > 0
                    and float(saved_size.get("height") or 0) > 0
                )
            except (TypeError, ValueError):
                has_saved_size = False
            initial_size_setter = getattr(self, "set_initial_node_size", None)
            if not has_saved_size and callable(initial_size_setter):
                initial_size_setter(width=ASSET_NODE_WIDTH, height=ASSET_NODE_HEIGHT)
            elif not has_saved_size:
                metadata.setdefault(
                    "size",
                    {"width": ASSET_NODE_WIDTH, "height": ASSET_NODE_HEIGHT},
                )
                self.metadata = metadata
            self.ui_options = {
                "width": ASSET_NODE_WIDTH,
                "height": ASSET_NODE_HEIGHT,
                "default_width": ASSET_NODE_WIDTH,
                "default_height": ASSET_NODE_HEIGHT,
                "preferred_width": ASSET_NODE_WIDTH,
                "preferred_height": ASSET_NODE_HEIGHT,
                "initial_width": ASSET_NODE_WIDTH,
                "initial_height": ASSET_NODE_HEIGHT,
                "min_width": 760,
                "min_height": 560,
                "resizable": True,
            }
            self.width = saved_size.get("width") if has_saved_size else ASSET_NODE_WIDTH
            self.height = saved_size.get("height") if has_saved_size else ASSET_NODE_HEIGHT
        except Exception as exc:
            _diagnostic_exception("Image asset node UI sizing failed", exc)

        self._hmb_import_media_by_uid: Dict[str, Any] = {}
        self._hmb_import_revision = 0
        self._hmb_import_media_identity = _import_media_map_identity({})
        self._hmb_last_applied_import_identity = _canonical_import_input_identity(None)
        self._hmb_resolution_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._hmb_resolution_cache_identity = ""
        self._hmb_last_resolution_warning = ""
        self._hmb_last_output_fingerprint = ""
        self._hmb_last_output_pair: tuple[Any, Any] | None = None
        self._hmb_output_notification_generation = 0
        self._hmb_pending_output_notifications: Dict[str, tuple[int, Any]] = {}
        self._hmb_output_side_effect_local = threading.local()
        self._hmb_shot_routing_cache: Dict[str, Any] | None = None
        self._hmb_shot_routing_input_identity = ""
        self._hmb_shot_routing_identity = ""
        self._hmb_shot_routing_generation = 0
        self._hmb_last_reconciled_shot_catalog_identity = ""
        self._hmb_reserved_shot_catalog_identity = ""
        self._hmb_pending_named_shots = None
        self._hmb_shot_retirement = None
        self._hmb_redistribution_reply = None
        self._hmb_redistribution_token = None
        self._ensure_parameters()
        self._accept_widget_state_baseline(
            _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
        )
        # Offline/empty nodes need authority immediately, without a catalog
        # scan or network request. Keep both native storage slots current.
        current = _parse_mapping(self._hmb_last_accepted_widget_state)
        self._hmb_state_syncing = True
        try:
            self.set_parameter_value(WIDGET_STATE_PARAMETER, _json_text(current),
                emit_change=False, skip_before_value_set=True)
            self._sync_thumbnail_bridge_identity(current)
        finally:
            self._hmb_state_syncing = False
        if ParameterMode is not None:
            _install_asset_initial_value_admission(self.engine)
        self._hmb_widget_constructing = False
        scheduler = getattr(
            _hmb_shot_routing, "schedule_post_registration_reconcile", None
        )
        if callable(scheduler):
            scheduler(self)

    def _ensure_parameters(self) -> None:
        _add_output(self)
        _add_media_output(self)
        _add_shot_asset_output(self)
        _add_image_bash_outputs(self)
        _add_image_import_input(self)
        add_project_folder_parameter(self, PROJECT_ROOT_PARAMETER, PRODUCTION_PROJECTS_ROOT,
            "Fixed ImageAsset projects catalog. Each project has an Ai_Ct_image folder. Optional "
            "hmb_image_assets.json records may override inferred Asset ID, Image "
            "Name, optional Main/Sub metadata, and default selection. Registered "
            "records are read-only; only unregistered project media can use Add."
        )
        add_site_folder_parameter(self)
        _add_widget_state(self)
        # This parameter carries serialized JSON. Substituting a Windows
        # workspace path inside that JSON inserts unescaped backslashes.
        widget_state = _get_parameter_obj(self, WIDGET_STATE_PARAMETER)
        if getattr(widget_state, "allow_variable_substitution", False):
            widget_state.allow_variable_substitution = False
        _add_thumbnail_patch_bridge(self)

    def _widget_initial_assignment(self, name: str) -> Dict[str, Any] | None:
        try:
            context = getattr(self.engine.event_manager, "_hmb_asset_initial_assignment_context", None)
            lease = context.get() if isinstance(context, contextvars.ContextVar) else None
            if (isinstance(lease, dict) and lease.get("active") is True
                    and lease.get("node") is self and lease.get("parameter") == name
                    and _is_registered_asset_node(self.engine, self)):
                return lease
        except (AttributeError, KeyError, RuntimeError, ValueError):
            pass
        return None

    def _workspace_assignment(self) -> Dict[str, Any] | None:
        contexts = [getattr(self, "_hmb_workspace_local_assignment", None)]
        try:
            contexts.insert(0, getattr(self.engine.event_manager, "_hmb_asset_workspace_assignment_context", None))
        except (AttributeError, RuntimeError):
            pass
        for context in contexts:
            lease = context.get() if isinstance(context, contextvars.ContextVar) else None
            if isinstance(lease, dict) and lease.get("active") is True and lease.get("node") is self:
                return lease
        return None

    @contextmanager
    def _workspace_assignment_scope(self):
        current = self._workspace_assignment()
        if current is not None:
            yield current
            return
        context = getattr(self, "_hmb_workspace_local_assignment", None)
        if not isinstance(context, contextvars.ContextVar):
            context = contextvars.ContextVar("hmb_asset_workspace_local", default=None)
            self._hmb_workspace_local_assignment = context
        lease = {"node": self, "active": True, "is_output": False, "stage": None}
        token = context.set(lease)
        try:
            yield lease
        finally:
            try:
                self._finish_workspace_assignment(lease)
            finally:
                lease["active"] = False
                context.reset(token)

    def _finish_workspace_assignment(self, lease: Dict[str, Any]) -> None:
        stage = lease.get("stage")
        if not isinstance(stage, dict) or lease.get("node") is not self:
            return
        lease["stage"] = None
        if getattr(self, "_hmb_node_deleted", False) or not self._scan_owner_is_current():
            return
        actual = _parse_mapping(_get_parameter_raw(self, WIDGET_STATE_PARAMETER))
        accepted = _parse_mapping(getattr(self, "_hmb_last_accepted_widget_state", ""))
        result = stage["workspace"]
        if (actual.get("image_bash_workspace") == result and actual.get("schema") == STATE_SCHEMA
                and actual.get(WIDGET_RUNTIME_LEASE_KEY) == self._hmb_widget_runtime_lease):
            if accepted.get("image_bash_workspace") != result:
                self._accept_normalized_widget_state_baseline(_normalize_state(actual), _json_text(actual))
            receipts = self._hmb_image_bash_mutation_receipts
            receipts[stage["operation_id"]] = {"fingerprint": stage["fingerprint"]}
            receipts.move_to_end(stage["operation_id"])
            while len(receipts) > MAX_IMAGE_BASH_MUTATION_RECEIPTS:
                receipts.popitem(last=False)
        elif (accepted.get("image_bash_workspace") == result
                and actual.get("schema") == STATE_SCHEMA
                and actual.get(WIDGET_RUNTIME_LEASE_KEY) == self._hmb_widget_runtime_lease):
            # A before hook may stage accepted metadata before a native write
            # fails. Reconcile to actual storage, without overwriting a later
            # authored workspace or treating a failed write as an operation.
            self._accept_normalized_widget_state_baseline(_normalize_state(actual), _json_text(actual))

    def _workspace_edit_from_value(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        if raw.get("schema") == IMAGE_ASSET_EDIT_SCHEMA:
            edits = raw.get("edits")
            return _normalize_image_bash_workspace_edit(edits.get(IMAGE_BASH_WORKSPACE_EDIT_KEY)) if isinstance(edits, dict) else {}
        return _normalize_image_bash_workspace_edit(raw.get(IMAGE_BASH_WORKSPACE_EDIT_KEY))

    def _replayed_workspace_edit(self, raw: Dict[str, Any]) -> Dict[str, Any] | None:
        intent = self._workspace_edit_from_value(raw)
        if not intent:
            return None
        receipt = getattr(self, "_hmb_image_bash_mutation_receipts", {}).get(intent["operation_id"])
        if receipt is None:
            return None
        if receipt["fingerprint"] != _sha256_canonical(intent):
            raise ValueError("같은 Image Bash 작업 ID에 다른 편집 요청을 사용할 수 없습니다.")
        # Replays never replay other stale filters/project/selection fields.
        return dict(_parse_mapping(self._hmb_last_accepted_widget_state))

    def _canonical_workspace_edit(self, candidate: Dict[str, Any], intent: Any = None) -> Dict[str, Any]:
        candidate = dict(candidate)
        candidate.pop(IMAGE_BASH_WORKSPACE_EDIT_KEY, None)
        if (getattr(self, "_hmb_widget_constructing", False) or getattr(self, "_hmb_state_syncing", False)
                or getattr(self, "_hmb_restoring_widget_state", False)
                or self._widget_initial_assignment(WIDGET_STATE_PARAMETER) is not None):
            return candidate
        base = _parse_mapping(getattr(self, "_hmb_last_accepted_widget_state", ""))
        if base.get("schema") != STATE_SCHEMA:
            raise ValueError("이미지 라이브러리의 현재 작업 정보를 먼저 확인하세요.")
        current = copy.deepcopy(base.get("image_bash_workspace") or {})
        lease = self._workspace_assignment()
        stage = lease.get("stage") if isinstance(lease, dict) else None
        command = _normalize_image_bash_workspace_edit(intent)
        if not command:
            if isinstance(stage, dict) and candidate.get("image_bash_workspace") == stage["workspace"]:
                candidate["image_bash_workspace"] = copy.deepcopy(stage["workspace"])
                return candidate
            # A legacy explicit Create may initialize an empty workspace. A
            # passive snapshot, project edit or thumbnail may never add rows.
            creation = _normalize_image_bash_workspace_request(candidate.get("image_bash_workspace_request"))
            if not current and creation:
                proposed = _normalize_image_bash_workspace(candidate.get("image_bash_workspace"), "")
                if (not proposed or proposed["instances"] or proposed["revision"] != 0
                        or creation["workspace_id"] != proposed["workspace_id"] or creation["expected_revision"] != 0):
                    raise ValueError("새 Image Bash 작업 공간은 빈 목록으로 생성해야 합니다.")
                current = proposed
            candidate["image_bash_workspace"] = current
            return candidate
        if lease is None or lease.get("is_output"):
            raise ValueError("Image Bash 편집은 현재 노드의 속성 변경 요청으로만 적용할 수 있습니다.")
        if bool(getattr(self, "lock", False)) or bool(getattr(self, "_hmb_node_deleted", False)):
            raise ValueError("이미지 라이브러리 편집 잠금을 해제한 뒤 다시 시도하세요.")
        fingerprint = _sha256_canonical(command)
        if isinstance(stage, dict):
            if stage["operation_id"] != command["operation_id"] or stage["fingerprint"] != fingerprint:
                raise ValueError("하나의 Image Bash 변경에는 하나의 편집 요청만 적용할 수 있습니다.")
            candidate["image_bash_workspace"] = copy.deepcopy(stage["workspace"])
            return candidate
        if not current:
            if command["operation"] != "add" or command["expected_revision"] != 0:
                raise ValueError("현재 Image Bash 작업 공간을 먼저 준비하세요.")
            current = {"workspace_id": command["workspace_id"], "revision": 0, "instances": []}
        if command["workspace_id"] != current["workspace_id"] or command["expected_revision"] != current["revision"]:
            raise ValueError("Image Bash 목록이 변경되었습니다. 현재 목록을 확인하고 다시 시도하세요.")
        rows = copy.deepcopy(current["instances"])
        by_id = {row["instance_id"]: row for row in rows}
        operation = command["operation"]
        if operation == "add":
            known = {_clean(row.get("source_uid")) for row in base.get("assets", [])}
            if command["source_uid"] not in known:
                raise ValueError("선택한 Image Bash 이미지 원본이 현재 라이브러리에 없습니다.")
            if not any(row["source_uid"] == command["source_uid"] for row in rows):
                if command["new_instance_id"] in by_id:
                    raise ValueError("Image Bash 새 인스턴스 ID가 이미 사용 중입니다.")
                rows.append({"instance_id": command["new_instance_id"], "source_uid": command["source_uid"]})
        else:
            source = by_id.get(command["instance_id"])
            if source is None:
                raise ValueError("편집할 Image Bash 인스턴스가 변경되었습니다.")
            if operation == "copy":
                if command["new_instance_id"] in by_id:
                    raise ValueError("Image Bash 복제 인스턴스 ID가 이미 사용 중입니다.")
                index = next(i for i, row in enumerate(rows) if row["instance_id"] == command["instance_id"])
                rows.insert(index + 1, {"instance_id": command["new_instance_id"], "source_uid": source["source_uid"]})
            elif operation == "remove":
                rows = [row for row in rows if row["instance_id"] != command["instance_id"]]
            else:
                if command["target_instance_id"] not in by_id:
                    raise ValueError("Image Bash 이동 대상이 변경되었습니다.")
                old_index = next(i for i, row in enumerate(rows) if row["instance_id"] == command["instance_id"])
                target_index = next(i for i, row in enumerate(rows) if row["instance_id"] == command["target_instance_id"])
                rows.insert(target_index, rows.pop(old_index))
        if len(rows) > MAX_SELECTED_IMAGES:
            raise ValueError(f"Image Bash에는 최대 {MAX_SELECTED_IMAGES}개 이미지를 배치할 수 있습니다.")
        changed = rows != current["instances"]
        if changed and current["revision"] >= MAX_UI_EDIT_REVISION:
            raise ValueError("Image Bash 입력 버전 한도에 도달했습니다. 새 작업 공간이 필요합니다.")
        result = {"workspace_id": current["workspace_id"], "revision": current["revision"] + int(changed), "instances": rows}
        lease["stage"] = {"operation_id": command["operation_id"], "fingerprint": fingerprint, "workspace": copy.deepcopy(result)}
        candidate["image_bash_workspace"] = result
        return candidate

    def _admit_widget_state(self, value: Any) -> Dict[str, Any]:
        raw = dict(_parse_mapping(value))
        if type(value) is str and getattr(self, "_hmb_pending_image_dimensions_wire", None) is value:
            # Record authored dimensions before normalization can clear missing media.
            from _hmb_legacy_shared_media import finish_saved_image_dimensions
            finish_saved_image_dimensions(self, value, raw)
        lease_id = self._hmb_widget_runtime_lease
        if (getattr(self, "_hmb_widget_constructing", False)
                or getattr(self, "_hmb_state_syncing", False)
                or getattr(self, "_hmb_restoring_widget_state", False)):
            raw[WIDGET_RUNTIME_LEASE_KEY] = lease_id
            assignment = None
        else:
            assignment = self._widget_initial_assignment(WIDGET_STATE_PARAMETER)
        if assignment is not None:
            digest = _widget_assignment_digest(raw)
            if digest not in assignment["allowed"]:
                # An SDK copy or a reentrant callback must still pass the
                # canonical check. Derive permissions only from our private
                # immutable snapshots, never from the incoming candidate.
                for wire in assignment.pop("pending_normalized_wires", ()):
                    assignment["allowed"].add(_widget_assignment_digest(json.loads(wire)))
            if digest not in assignment["allowed"]:
                accepted = _parse_mapping(getattr(self, "_hmb_last_accepted_widget_state", ""))
                pristine = (not getattr(self, "_hmb_widget_live_authored", False)
                    and not getattr(self, "_hmb_widget_hydration_digest", "")
                    and not accepted.get("image_bash_workspace")
                    and not any(row.get("selected") for row in accepted.get("assets", []))
                    and not accepted.get("shot_hierarchy")
                    and _non_negative_int(accepted.get(UI_EDIT_REVISION_KEY)) == 0
                    and not any(accepted.get(key) for key in ("asset_registration_request",
                        "asset_cleanup_request", "image_bash_workspace_request", "shot_hierarchy_request")))
                duplicate = (not getattr(self, "_hmb_widget_live_authored", False)
                    and digest == getattr(self, "_hmb_widget_hydration_digest", ""))
                if (raw.get("schema") != STATE_SCHEMA or not (pristine or duplicate)):
                    raise ValueError("이미 사용 중인 이미지 라이브러리는 저장된 이전 화면으로 덮어쓸 수 없습니다.")
                if not duplicate:
                    assignment["hydration_digest"] = digest
                assignment["allowed"].add(digest)
            raw[WIDGET_RUNTIME_LEASE_KEY] = lease_id
        if _clean(raw.get(WIDGET_RUNTIME_LEASE_KEY)) != lease_id:
            raise ValueError("이미지 라이브러리 화면 연결이 갱신되었습니다. 최신 화면을 확인한 뒤 다시 시도하세요.")
        # The digest excludes the runtime lease. Only a root rewrite can
        # change the admitted payload between the two assignment hooks.
        if raw.get("schema") == STATE_SCHEMA and raw.get("catalog_root") != PRODUCTION_PROJECTS_ROOT:
            raw["catalog_root"] = PRODUCTION_PROJECTS_ROOT
            if assignment is not None:
                assignment["allowed"].add(_widget_assignment_digest(raw))
        return raw

    def _admit_thumbnail_bridge(self, value: Any) -> Dict[str, Any]:
        raw = dict(_parse_mapping(value))
        internal = (getattr(self, "_hmb_widget_constructing", False)
            or getattr(self, "_hmb_thumbnail_bridge_syncing", False))
        initial = self._widget_initial_assignment(THUMBNAIL_PATCH_PARAMETER)
        if internal:
            raw[WIDGET_RUNTIME_LEASE_KEY] = self._hmb_widget_runtime_lease
            return _normalize_thumbnail_bridge(raw)
        if initial is not None:
            # A saved hidden transport is inert, not a new worker/CGT command.
            raw = _default_thumbnail_bridge(self._thumbnail_runtime_id(_catalog_read_view(self)))
            raw[WIDGET_RUNTIME_LEASE_KEY] = self._hmb_widget_runtime_lease
            return raw
        if raw.get("operation") == "widget_authority":
            allowed = {"schema", "version", "operation", "phase", "request_id",
                "runtime_instance_id", WIDGET_RUNTIME_LEASE_KEY, "catalog_page_version", "include_view"}
            if (set(raw) - allowed or raw.get("schema") != THUMBNAIL_BRIDGE_SCHEMA
                    or type(raw.get("version")) is not int or raw["version"] != THUMBNAIL_BRIDGE_VERSION
                    or raw.get("phase") != "request" or not _clean(raw.get("request_id"))
                    or len(_clean(raw.get("request_id"))) > 128):
                raise ValueError("이미지 라이브러리 화면 권위 확인 요청이 올바르지 않습니다.")
            return _normalize_thumbnail_bridge(raw)
        if _clean(raw.get(WIDGET_RUNTIME_LEASE_KEY)) != self._hmb_widget_runtime_lease:
            raise ValueError("이미지 라이브러리의 이전 화면 요청입니다. 최신 연결로 다시 시도하세요.")
        if raw.get("schema") == IMAGE_ASSET_CANVAS_LOAD_SCHEMA:
            return raw
        return _normalize_thumbnail_bridge(raw)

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
        if param_name == WIDGET_STATE_PARAMETER and not (
            getattr(self, "_hmb_widget_constructing", False) or getattr(self, "_hmb_state_syncing", False)
            or getattr(self, "_hmb_restoring_widget_state", False)
        ):
            with self._workspace_assignment_scope() as lease:
                if initial_setup and ParameterMode is None:
                    lease["legacy_restore"] = True
                return self._set_parameter_value_guarded(param_name, value, initial_setup=initial_setup,
                    emit_change=emit_change, skip_before_value_set=skip_before_value_set)
        return self._set_parameter_value_guarded(param_name, value, initial_setup=initial_setup,
            emit_change=emit_change, skip_before_value_set=skip_before_value_set)

    def _set_parameter_value_guarded(
        self, param_name: str, value: Any, *, initial_setup: bool = False,
        emit_change: bool = True, skip_before_value_set: bool = False,
    ) -> None:
        """Adopt serialized hydration as a fresh instance-local baseline."""

        parent_setter = getattr(super(), "set_parameter_value")
        # The SDK hands the immutable result of before_value_set straight
        # back to this setter. Only consume that very same admitted wire,
        # once, within its native initial-assignment lease. Changed values,
        # detached nodes and direct initial_setup calls must re-enter admission.
        initial_echo = False
        if initial_setup and skip_before_value_set and param_name == WIDGET_STATE_PARAMETER:
            assignment = self._widget_initial_assignment(param_name)
            if assignment is not None:
                initial_echo = (type(value) is str
                                and assignment.pop("normalized_echo", None) is value
                                and value is self._hmb_last_accepted_widget_state
                                and value is getattr(self, "_hmb_normalized_widget_json", None))
        # During a full native publication before_value_set still admits,
        # expands and normalizes this exact private string. Expanding it
        # here too would round-trip the entire catalog before that hook.
        publishing = (param_name == WIDGET_STATE_PARAMETER and not initial_setup
                      and not skip_before_value_set and getattr(self, "_hmb_state_syncing", False)
                      and type(value) is str and value is getattr(self, "_hmb_publication_wire", None)
                      and value is self._hmb_last_accepted_widget_state)
        if param_name == WIDGET_STATE_PARAMETER and not initial_echo and not publishing:
            expanded = self._expand_widget_edit(value)
            if (skip_before_value_set and not initial_setup and not self._hmb_state_syncing
                    and not self._hmb_restoring_widget_state and not self._hmb_widget_constructing):
                self._assert_picker_shots_preserved(
                    getattr(self, "_hmb_catalog_search_authority", None), _normalize_state(expanded))
            value = _json_text(expanded)
        elif param_name == THUMBNAIL_PATCH_PARAMETER:
            value = self._admit_thumbnail_bridge(value)
        elif param_name == PROJECT_ROOT_PARAMETER:
            value = PRODUCTION_PROJECTS_ROOT
        if initial_setup and param_name == THUMBNAIL_PATCH_PARAMETER:
            saved_request = _normalize_thumbnail_bridge(value)
            if saved_request.get("operation") in {"cgt_catalog", "cgt_confirm", "cgt_cancel"} and saved_request.get("phase") == "request":
                # A saved dialog command is not a fresh user confirmation.
                # Retire it before even the native hydration callbacks see it.
                value = _default_thumbnail_bridge(saved_request.get("runtime_instance_id", ""))
        if initial_setup and param_name in {WIDGET_STATE_PARAMETER, THUMBNAIL_PATCH_PARAMETER}:
            # Native cold restore applies saved AlterParameterDetails after
            # construction and does not invoke our legacy after_deserialize
            # helper. Repair only the inert transport's UI contract when the
            # supported initial-setup value hydration reaches this node.
            _add_thumbnail_patch_bridge(self)
        if (
            ParameterMode is None
            and param_name == WIDGET_STATE_PARAMETER
            and not emit_change
            and skip_before_value_set
        ):
            values = getattr(self, "parameter_values", None)
            if isinstance(values, dict):
                values[WIDGET_STATE_PARAMETER] = value
            parameter = _get_parameter_obj(self, WIDGET_STATE_PARAMETER)
            if parameter is not None:
                parameter.default_value = value
            return
        if initial_setup and param_name in {
            WIDGET_STATE_PARAMETER,
            PROJECT_ROOT_PARAMETER,
            IMAGE_IMPORT_PARAMETER,
            THUMBNAIL_PATCH_PARAMETER,
        }:
            self._hmb_fresh_registration_scan_key = ""
        if initial_setup and param_name == WIDGET_STATE_PARAMETER:
            self._hmb_pending_named_shots = None
            self._forget_cgt_path_restore()
            self._hmb_publication_cursor_restore_pending = True
            if not initial_echo:
                self._accept_widget_state_baseline(value)
        if (
            ParameterMode is None
            and param_name in {WIDGET_STATE_PARAMETER, THUMBNAIL_PATCH_PARAMETER}
            and not initial_setup
        ):
            if param_name == WIDGET_STATE_PARAMETER and not self._hmb_state_syncing and not getattr(
                self, "_hmb_restoring_widget_state", False
            ):
                self._hmb_hydration_adopted = True
            parameter = _get_parameter_obj(self, param_name)
            final_value = (
                value
                if skip_before_value_set
                else self.before_value_set(parameter, value)
            )
            parent_setter(param_name, final_value)
            self.after_value_set(parameter, final_value)
            return
        if ParameterMode is None:
            parent_setter(param_name, value)
            if initial_setup and param_name == WIDGET_STATE_PARAMETER:
                self._hmb_hydration_adopted = True
                self._schedule_post_hydration_shot_reconcile()
                self._hmb_publish_shot_link_notice_changes()
            return
        parent_setter(
            param_name,
            value,
            initial_setup=initial_setup,
            emit_change=emit_change,
            skip_before_value_set=skip_before_value_set,
        )
        if initial_setup and param_name == WIDGET_STATE_PARAMETER:
            self._hmb_hydration_adopted = True
            assignment = self._widget_initial_assignment(WIDGET_STATE_PARAMETER)
            if assignment is not None and assignment.get("hydration_digest"):
                self._hmb_widget_hydration_digest = assignment["hydration_digest"]
            self._schedule_post_hydration_shot_reconcile()
            self._hmb_publish_shot_link_notice_changes()

    def _schedule_post_hydration_shot_reconcile(self) -> bool:
        """Re-advertise the restored Shot catalog after host hydration."""

        if not bool(getattr(self, "_hmb_hydration_adopted", False)):
            return False
        identity = _shot_routing_catalog_identity(_catalog_read_view(self), normalized=True)
        self._reconcile_hmb_shot_routing(identity)
        self._schedule_cgt_path_restore()
        return bool(
            identity
            and (
                _clean(
                    getattr(
                        self,
                        "_hmb_reserved_shot_catalog_identity",
                        "",
                    )
                ) == identity
                or _clean(
                    getattr(
                        self,
                        "_hmb_last_reconciled_shot_catalog_identity",
                        "",
                    )
                ) == identity
            )
        )

    def _hmb_post_registration_shot_discovery(self) -> None:
        """Start the first catalog scan only after exact host registration.

        Constructor state is the immutable last-known snapshot.  Registration
        may race workflow hydration or an explicit root edit, so any newer scan
        generation remains authoritative and suppresses this default request.
        """

        # Publish the registered Shot identities independently of the asset scan.
        # The router defers saved workflows until their hydration barrier closes.
        _hmb_shot_routing.reconcile_shot_routing(self)
        self._ensure_scan_runtime_state()
        self._ensure_thumbnail_runtime_state()
        self._ensure_catalog_probe_runtime_state()
        with self._hmb_scan_lock:
            if not bool(getattr(self, "_hmb_initial_catalog_scan_pending", False)):
                return
            self._hmb_initial_catalog_scan_pending = False
            if self._hmb_scan_pending_key or bool(
                getattr(self, "_hmb_node_deleted", False)
            ):
                return
            registration_generation = self._hmb_scan_generation

        snapshot = self._current_state()
        requested_root = PRODUCTION_PROJECTS_ROOT
        candidate = dict(snapshot)
        candidate["catalog_root"] = requested_root
        candidate["error"] = ""
        with _SHARED_CATALOG_CACHE_LOCK:
            if (not candidate.get("projects") and requested_root.rstrip("/").casefold()
                    == _clean(_WARM_PROJECT_LIST.get("catalog_root")).rstrip("/").casefold()):
                candidate["projects"] = [dict(item) for item in _WARM_PROJECT_LIST.get("projects", [])]
        captured_import_value = _get_parameter_raw(
            self,
            IMAGE_IMPORT_PARAMETER,
        )
        request_key = f"initial:{requested_root.casefold()}"
        with self._hmb_scan_lock:
            # Snapshot/root resolution happens outside the lock. An explicit
            # root edit or hydrated workflow can complete its own scan during
            # that interval, including quickly enough to leave no pending key.
            # Generation is therefore the authority, not pending-key presence
            # alone. Keep the final reservation and schedule atomic under the
            # RLock so the constructor-default scan can never supersede newer
            # user or hydration state.
            if (
                registration_generation != self._hmb_scan_generation
                or self._hmb_scan_pending_key
                or bool(getattr(self, "_hmb_node_deleted", False))
            ):
                return
            self._hmb_fresh_registration_scan_key = request_key
            self._schedule_catalog_scan(
                request_key,
                candidate,
                lambda: self._merge_captured_imports_into_scan(
                    _load_project_catalog(requested_root, snapshot),
                    captured_import_value,
                ),
                failure_state=snapshot,
                keep_editable=bool(candidate.get("projects")),
                timeout_seconds=PROJECT_REFRESH_TIMEOUT_SECONDS,
            )

    def _basket_status_state(self) -> Dict[str, Any]:
        return _catalog_read_view(self)

    def _current_state(self) -> Dict[str, Any]:
        raw = _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
        if isinstance(raw, str) and raw == getattr(self, "_hmb_normalized_widget_json", None):
            state = json.loads(raw)
        else:
            state = _normalize_state(raw)
        return self._with_current_work_notice(state)

    def _with_current_work_notice(self, state: Dict[str, Any]) -> Dict[str, Any]:
        authority = getattr(self, "_hmb_cgt_work_notice", None)
        if authority and authority[0] == _hmb_shot_routing.hierarchy_project_key(state):
            state["cgt_work_start_notice"] = dict(authority[1])
        notice = state.get("cgt_work_start_notice") or {}
        if (notice.get("status") in {"queued", "running"}
                and notice.get("request_id") not in getattr(self, "_hmb_cgt_work_seen", set())):
            # A saved in-flight notice is never a command to resume a write.
            state["cgt_work_start_notice"] = {**notice, "status": "unknown"}
        return state

    def _selected_routing_state(self, *, for_publication: bool = False) -> Dict[str, Any]:
        """Detach a Shot query from the browse catalog. Only selected sources feed routing."""
        raw = _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
        committed = _committed_catalog_state(self, raw)
        # A selection-ready wake publishes only selected media and routing
        # facts. Bash can also use unselected images, including when retiring
        # its last pair. Preserve full reads for it and for in-flight setters.
        if for_publication and (committed is None or committed.get("image_bash_workspace")
                                or getattr(self, "_hmb_last_image_bash_pair", None) is not None):
            return self._current_state()
        cached = getattr(self, "_hmb_selected_routing_view", None)
        if isinstance(raw, str) and cached is not None and raw == cached[0]:
            detached = json.loads(cached[1])
            if for_publication:
                # Notices may have advanced independently of the widget JSON.
                detached["cgt_work_start_notice"] = dict(committed.get("cgt_work_start_notice") or {})
                self._with_current_work_notice(detached)
            return detached
        # Detach only the small selection. Decoding all browse rows first
        # can stall every Shot even though none of those rows is routed.
        state = (self._with_current_work_notice(dict(committed))
                 if committed is not None else self._current_state())
        state["assets"] = [asset for asset in state["assets"] if asset["selected"]]
        for key in ("tree", "folders", "projects", "expanded_folders"):
            state.pop(key, None)
        if isinstance(raw, str):
            detached = _json_text(state)
            if raw == _get_parameter_raw(self, WIDGET_STATE_PARAMETER):
                self._hmb_selected_routing_view = (raw, detached)
            if committed is not None:
                return json.loads(detached)
        return state

    def _hmb_current_source_shot_key(self, channel, shot):
        return self._hmb_source_shot_key(self._selected_routing_state(), channel, shot)

    def _hmb_render_selected_image_uids(self, channel, shot):
        """Read the Shot's authored order before resolving upstream LoadImage nodes."""
        routing = self._selected_routing_state()["shot_routing"]
        if routing["channel_uuid"] == channel:
            for row in routing["shots"]:
                if row["shot_uuid"] == shot:
                    return tuple(row["selected_source_uids"])
        return None

    def _hmb_prompt_view_epoch(self, channel, shot):
        routing = self._selected_routing_state()["shot_routing"]
        if routing["channel_uuid"] == channel:
            for row in routing["shots"]:
                if row["shot_uuid"] == shot:
                    return row["revision"], getattr(self, "_hmb_import_revision", 0)
        return None

    @staticmethod
    def _hmb_source_shot_key(state, channel, shot, *, selected=None):
        routing = state.get("shot_routing") or {}
        row = next((r for r in routing.get("shots", ()) if r.get("shot_uuid") == shot), None)
        if not row or routing.get("channel_uuid") != channel:
            return None
        order = tuple(row.get("selected_source_uids", ()))
        if selected is None:
            selected = {a.get("source_uid"): a for a in state.get("assets", ()) if a.get("selected")}
        fields = _PROJECT_RESOLUTION_KEY_FIELDS
        hierarchy = state.get("shot_hierarchy") or {}
        members = hierarchy.get("members") or ()
        member = next((item for item in members if item["gp_shot_uuid"] == shot), None)
        relation = None
        if member:
            relation = (hierarchy.get("binding_id"), member["member_id"], member.get("parent_id"),
                        tuple(item["member_id"] for item in members if item.get("parent_id") == member["member_id"]))
        return (state.get("project_uid"), row.get("name"), order,
                tuple(tuple(selected.get(uid, {}).get(k) for k in fields) for uid in order),
                row.get("number"), row.get("name_is_custom"), relation)

    def _hmb_source_shot_keys(self, state, scopes):
        selected = {asset.get("source_uid"): asset for asset in state.get("assets", ()) if asset.get("selected")}
        return {scope: self._hmb_source_shot_key(state, *scope, selected=selected) for scope in scopes}

    def _channel_picker_read_busy(self, channel: str) -> bool:
        if not channel or getattr(self, "_hmb_node_deleted", False):
            return False
        _, nodes = _hmb_shot_routing._same_flow_nodes(self)
        for node in nodes:
            check = getattr(node, "_hmb_picker_read_busy", None)
            if callable(check) and not getattr(node, "_hmb_node_deleted", False) and check(channel):
                return True
        return False

    def _assert_picker_shots_preserved(self, previous, candidate, *, confirming=False):
        if not previous or (not confirming and _picker_shot_structure(previous) == _picker_shot_structure(candidate)):
            return
        if self._channel_picker_read_busy((previous.get("shot_routing") or {}).get("channel_uuid")):
            raise _PickerReadBusy("피커가 파일을 읽는 중입니다. 읽기가 끝난 뒤 샷을 변경하세요.")

    def _assert_locked_sources_preserved(self, previous, candidate, *, confirming=False):
        previous = _parse_mapping(previous)
        self._assert_picker_shots_preserved(previous, candidate, confirming=confirming)
        locks = _hmb_shot_routing.shot_edit_locks(self)
        if not locks:
            return
        scopes = [(lock["channel_uuid"], lock["shot_uuid"]) for lock in locks]
        before_keys = self._hmb_source_shot_keys(previous, scopes)
        after_keys = self._hmb_source_shot_keys(candidate, scopes)
        for channel, shot in scopes:
            before = before_keys[channel, shot]
            after = after_keys[channel, shot]
            registration = candidate.get("asset_registration_request") or {}
            edits_selected = before and (candidate.get("disconnect_import_uid") in before[2]
                or (registration.get("action") in {"edit", "delete"}
                    and any(entry[0] == registration.get("asset_library_id") for entry in before[3])))
            if before != after or edits_selected:
                _hmb_shot_routing.assert_shot_editable(self, channel, shot)

    def _assert_shot_confirmation_allowed(self, current, prepared, command):
        self._assert_locked_sources_preserved(current, prepared, confirming=True)
        if command["version"] != 2:
            return
        channel = current["shot_routing"]["channel_uuid"]
        scopes = [(channel, row["shot_uuid"]) for row in current["shot_routing"]["shots"]]
        before = self._hmb_source_shot_keys(current, scopes)
        after = self._hmb_source_shot_keys(prepared, scopes)
        # A survivor can also be working. Its number, parent or ownership
        # must not change while an asynchronous consumer owns that Shot.
        affected = frozenset(uid for _, uid in scopes if before[channel, uid] != after[channel, uid])
        _hmb_shot_routing.assert_shots_retirable(self, channel, affected)

    def _hmb_shot_edit_locks_changed(self):
        if getattr(self, "workflow", None) and not getattr(self, "_hmb_node_deleted", False):
            state = getattr(self, "_hmb_catalog_search_authority", None)
            if state:
                self._publish_source_status_if_changed(state)

    def _hmb_picker_read_busy_changed(self):
        self._hmb_shot_edit_locks_changed()

    def _picker_read_view(self, state):
        # Events and paged views may arrive out of order. Only the live node
        # owns this clock, never the saved workflow or an echoed widget edit.
        if not hasattr(self, "_hmb_picker_view_lock"):
            self._hmb_picker_view_lock = threading.RLock()
        with self._hmb_picker_view_lock:
            busy = self._channel_picker_read_busy((state.get("shot_routing") or {}).get("channel_uuid"))
            previous, revision = getattr(self, "_hmb_picker_view", (False, 0))
            if busy != previous:
                revision += 1
                self._hmb_picker_view = (busy, revision)
            return {"picker_read_busy": busy, "picker_read_revision": revision}

    def _shot_status_view(self, state, *, committed=False):
        # A render can both start and finish within one UI edit. Order page
        # snapshots and status events by the live node's own observations,
        # independent of scans, picker reads and clocks in a restored save.
        if not hasattr(self, "_hmb_shot_status_lock"):
            self._hmb_shot_status_lock = threading.RLock()
        with self._hmb_shot_status_lock:
            fields = _hmb_shot_routing.source_shot_status_fields(self, state, committed=committed, require_render=True)
            previous, revision = getattr(self, "_hmb_shot_status_view", (None, 0))
            if fields != previous:
                if previous is not None or any(fields.values()):
                    revision += 1
                self._hmb_shot_status_view = (fields, revision)
            return {**fields, "shot_status_revision": revision}

    def _publish_source_status_if_changed(self, state, *, committed=False):
        view = self._shot_status_view(state, committed=committed)
        view.update(self._picker_read_view(state))
        previous = getattr(self, "_hmb_last_shot_status", None)
        if view == previous or (previous is None and not any(view.values())):
            return
        # The editor can mount a second view from its most recent event alone.
        # Carry the visible page and selected sources so that view retains its
        # owner/Shot IDs. Existing mounts only apply the live status fields.
        _hmb_shot_routing.publish_source_widget_view(self, WIDGET_STATE_PARAMETER,
            _json_text({"schema":"hmb-image-shot-status", WIDGET_RUNTIME_LEASE_KEY:self._hmb_widget_runtime_lease,
                        "channel_uuid":state["shot_routing"]["channel_uuid"],
                        "document": self._catalog_page_projection(state, shot_status=view), **view}))
        self._hmb_last_shot_status = view

    def _hmb_normalized_project_fields(self, raw: Any) -> Dict[str, str] | None:
        """Project metadata for the exact accepted JSON. Share the original string, never a second catalog."""
        if (type(raw) is not str or not raw or getattr(self, "_hmb_node_deleted", False)
                or raw != getattr(self, "_hmb_normalized_widget_json", None)):
            return None
        cached = getattr(self, "_hmb_project_fields_cache", None)
        if cached is not None and raw == cached[0]:
            return dict(cached[1])
        return self._cache_project_fields(raw, json.loads(raw))

    def _cache_project_fields(self, raw: str, state: Any) -> Dict[str, str] | None:
        # Nested or non-string project candidates need the full identity validator.
        if not isinstance(state, dict) or any(key in state for key in (
                "project", "library", "image_asset", "asset_payload")):
            return None
        fields = {key: state[key] for key in (
            "project_id", "project_name", "project_folder", "project_root", "project_uid") if key in state}
        if not all(isinstance(value, str) for value in fields.values()):
            return None
        self._hmb_project_fields_cache = (raw, tuple(fields.items()))
        return fields

    def _hmb_project_identity(self) -> Dict[str, str]:
        """Read the selected project without scanning, publishing, or changing UI."""
        from _hmb_project import project_from_asset_payload

        fields = self._hmb_normalized_project_fields(_get_parameter_raw(self, WIDGET_STATE_PARAMETER))
        return project_from_asset_payload(fields if fields is not None else self._current_state(), default_legacy=False)

    def _hmb_render_project_root(self) -> str:
        """Capture the live selected registry root without scanning the share."""
        fields = self._hmb_normalized_project_fields(_get_parameter_raw(self, WIDGET_STATE_PARAMETER))
        return _clean((fields if fields is not None else self._current_state()).get("project_root"))

    @hmb_binding_mutation
    def _cache_shot_routing_snapshot(
        self,
        state: Dict[str, Any],
        *,
        force: bool = False,
        normalized: bool = False,
        cached_only: bool = False,
        catalog_only: bool = False,
    ) -> Dict[str, Any]:
        import_media = getattr(self, "_hmb_import_media_by_uid", {})
        if not isinstance(import_media, dict):
            import_media = {}
        resolution_cache = getattr(self, "_hmb_resolution_cache", None)
        if not isinstance(resolution_cache, OrderedDict):
            resolution_cache = OrderedDict()
            self._hmb_resolution_cache = resolution_cache
        import_revision = _non_negative_int(
            getattr(self, "_hmb_import_revision", 0)
        )
        normalized_state = state if normalized else _normalize_state(state)
        routing = normalized_state["shot_routing"]
        if catalog_only and cached_only and not force:
            # Inside the normal binding guard, compare both possible catalog
            # results. If a cache hit and miss expose the same ordered roster
            # and publication clock, no asset fingerprint can alter this read.
            # Do not certify a media hit or update the rich snapshot here.
            candidate = getattr(self, "_hmb_shot_routing_cache", None)
            generation = max(1, _non_negative_int(routing.get("generation")),
                             _non_negative_int(getattr(self, "_hmb_shot_routing_generation", 0)))
            if (not isinstance(candidate, dict)
                    or not getattr(self, "_hmb_shot_routing_input_identity", "")
                    or (candidate.get("generation") == generation
                        and candidate.get("publisher_instance_uuid") == routing["publisher_instance_uuid"]
                        and candidate.get("channel_uuid") == routing["channel_uuid"]
                        and isinstance(candidate.get("shots"), list)
                        and _catalog_shot_rows(candidate) == _catalog_shot_rows(routing))):
                return {**routing, "generation": generation}
        routing_contract = {
            "publisher_instance_uuid": routing["publisher_instance_uuid"],
            "channel_uuid": routing["channel_uuid"],
            "shots": [
                {
                    "shot_uuid": shot["shot_uuid"],
                    "number": shot["number"],
                    "name": shot["name"],
                    "revision": shot["revision"],
                    "selected_source_uids": list(shot["selected_source_uids"]),
                }
                for shot in routing["shots"]
            ],
        }
        input_identity = _sha256_canonical(
            {
                "routing": routing_contract,
                "selected_assets": _project_output_fingerprint(
                    normalized_state,
                    import_media,
                    import_revision,
                ),
            }
        )
        cached_snapshot = getattr(self, "_hmb_shot_routing_cache", None)
        if (
            not force
            and input_identity
            and input_identity
            == getattr(self, "_hmb_shot_routing_input_identity", "")
            and isinstance(cached_snapshot, dict)
        ):
            _apply_shot_routing_state_facts(state, cached_snapshot, self)
            return cached_snapshot
        if cached_only:
            # Readiness must never resolve a network project on the engine
            # event loop. Normal source publication refreshes this cache.
            raise _ImageAssetSelectionPreparing("ImageAsset Shot publication is still preparing.")
        snapshot = _build_shot_routing_snapshot(
            normalized_state,
            import_media,
            resolution_cache=resolution_cache,
            import_revision=import_revision,
            generation=1,
            normalized=True,
        )
        # The probe uses a fixed generation so these hashes report content
        # changes independently from the source-owned publication cursor.
        identity = _sha256_canonical((
            snapshot["publisher_instance_uuid"],
            snapshot["metadata_sha256"],
            snapshot["media_sha256"],
        ))
        configured_generation = _non_negative_int(
            normalized_state["shot_routing"].get("generation")
        )
        previous_generation = _non_negative_int(
            getattr(self, "_hmb_shot_routing_generation", 0)
        )
        previous_identity = _clean(
            getattr(self, "_hmb_shot_routing_identity", "")
        )
        # A saved output token is the durable identity of the last published
        # catalog. After a cold reopen the private in-memory identity is empty;
        # changing project or Shot before the first rich snapshot would
        # otherwise reuse the saved generation for different content. Picker
        # correctly rejects that same-generation hash conflict and never
        # reconstructs its transient validated catalog. Compare the current
        # source-owned content with the saved token before allocating the first
        # generation. This does not accept a recipient's stale catalog or
        # weaken its generation/hash check.
        if not previous_identity and configured_generation:
            output_values = getattr(self, "parameter_output_values", None)
            saved_token = _parse_mapping(
                output_values.get(SHOT_ASSET_OUTPUT_PARAMETER)
                if isinstance(output_values, dict) else None
            )
            if (saved_token.get("schema") == "hmb-shot-asset-dependency"
                    and saved_token.get("publisher_instance_uuid") == routing["publisher_instance_uuid"]
                    and saved_token.get("channel_uuid") == routing["channel_uuid"]):
                token_generation = _non_negative_int(saved_token.get("generation"))
                if token_generation >= configured_generation:
                    if token_generation >= 9007199254740991:
                        raise ValueError("ImageAsset Shot generation exceeds the safe publication range.")
                    # The output token can be newer than the property state
                    # when a prior publication was saved mid-sync. Never
                    # replay below its source-owned cursor.
                    configured_generation = token_generation
                    if _shot_routing_metadata_sha256(snapshot, token_generation) != saved_token.get("metadata_sha256"):
                        configured_generation += 1
        if previous_identity and identity != previous_identity:
            generation = max(1, configured_generation, previous_generation + 1)
        else:
            generation = max(1, configured_generation, previous_generation)
        # Generation affects only the metadata digest. Publish the already
        # resolved assets instead of rebuilding the same snapshot a second time.
        if generation != snapshot["generation"]:
            snapshot["generation"] = generation
            snapshot["metadata_sha256"] = _shot_routing_metadata_sha256(snapshot, generation)
        self._hmb_shot_routing_identity = identity
        self._hmb_shot_routing_input_identity = input_identity
        self._hmb_shot_routing_generation = generation
        self._hmb_shot_routing_cache = snapshot
        self._hmb_render_shot_media_digests = (snapshot, {})
        _apply_shot_routing_state_facts(state, snapshot, self)
        return snapshot

    @property
    def _hmb_sound_unchanged_image_token(self):
        """The live projection for the last admitted image-only editor request."""
        if getattr(self, "_hmb_sound_unchanged_image_request_id", None):
            return self.parameter_output_values.get(SHOT_ASSET_OUTPUT_PARAMETER)
        return None

    @staticmethod
    def _shot_asset_dependency_token(snapshot: Dict[str, Any]) -> str:
        """Return one bounded routing identity with no source or media data."""

        return _json_text(
            {
                "schema": "hmb-shot-asset-dependency",
                "version": 1,
                "publisher_instance_uuid": _clean(
                    snapshot.get("publisher_instance_uuid")
                ),
                "channel_uuid": _clean(snapshot.get("channel_uuid")),
                "generation": _non_negative_int(snapshot.get("generation")),
                "metadata_sha256": _clean(snapshot.get("metadata_sha256")),
                "media_sha256": _clean(snapshot.get("media_sha256")),
                "shot_count": len(snapshot.get("shots") or []),
            }
        )

    def _hmb_render_shot_media_digest(self, token: Any, *, channel_uuid: str, shot_uuid: str) -> str:
        """Read only the published snapshot's selected image identities. Never resolve files here."""
        snapshot = getattr(self, "_hmb_shot_routing_cache", None)
        dependency = _parse_mapping(token)
        if (getattr(self, "_hmb_node_deleted", False) or not isinstance(snapshot, dict)
                or dependency.get("schema") != "hmb-shot-asset-dependency"
                or channel_uuid != dependency.get("channel_uuid") or channel_uuid != snapshot.get("channel_uuid")
                or snapshot.get("publisher_instance_uuid") != dependency.get("publisher_instance_uuid")):
            return ""
        cached = getattr(self, "_hmb_render_shot_media_digests", None)
        if not cached or cached[0] is not snapshot:
            cached = (snapshot, {})
            self._hmb_render_shot_media_digests = cached
        digests = cached[1]
        if shot_uuid not in digests:
            shots = [row for row in snapshot["shots"] if row["shot_uuid"] == shot_uuid]
            if len(shots) != 1:
                return ""
            signatures = {row["source_uid"]: row["metadata"].get("media_signature", "")
                          for row in snapshot["ordered_assets"]}
            media = snapshot["media_by_source_uid"]
            members = shots[0]["selected_source_uids"]
            if any(uid not in media or uid not in signatures for uid in members):
                return ""
            # Master selection order and publication clocks also change when a sibling Shot is edited.
            # Only the exact Shot's order, identity, original reference and content belong in this digest.
            digests[shot_uuid] = _sha256_canonical([snapshot["project_id"], _shot_media_descriptors(members, media),
                                                    [signatures[uid] for uid in members]])
        return digests[shot_uuid]

    def _hmb_shot_routing_snapshot(
        self,
        expected_channel_uuid: str = "",
        *,
        cached_only: bool = False,
    ) -> Dict[str, Any]:
        """Return a private atomic shot metadata/media snapshot."""
        state = self._current_state()
        if not cached_only:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is not None and self._defer_project_selection_resolution(state):
                raise _ImageAssetSelectionPreparing("ImageAsset Shot publication is still preparing.")
        snapshot = self._cache_shot_routing_snapshot(state, cached_only=cached_only, normalized=True)
        expected = _clean(expected_channel_uuid)
        if expected and expected != snapshot["channel_uuid"]:
            raise ValueError(
                "HMB shot routing channel mismatch: expected "
                f"{expected!r}, publisher has {snapshot['channel_uuid']!r}."
            )
        result = {
            "schema": snapshot["schema"],
            "version": snapshot["version"],
            "publisher_instance_uuid": snapshot["publisher_instance_uuid"],
            "channel_uuid": snapshot["channel_uuid"],
            "generation": snapshot["generation"],
            "project_id": snapshot["project_id"],
            "metadata_sha256": snapshot["metadata_sha256"],
            "media_sha256": snapshot["media_sha256"],
            "shots": [
                {
                    "shot_uuid": item["shot_uuid"],
                    "number": item["number"],
                    "name": item["name"],
                    "revision": item["revision"],
                    "selected_source_uids": list(item["selected_source_uids"]),
                }
                for item in snapshot["shots"]
            ],
            "ordered_assets": [
                {
                    "source_uid": item["source_uid"],
                    "metadata": dict(item["metadata"]),
                }
                for item in snapshot["ordered_assets"]
            ],
            "media_by_source_uid": dict(snapshot["media_by_source_uid"]),
        }
        return self._hmb_image_shot_snapshot_view(result)

    def _hmb_image_shot_snapshot_view(self, snapshot: Dict[str, Any], *, scoped: bool = False) -> Dict[str, Any]:
        """Give full/scoped reads one monotonic private snapshot hash clock.

        The reusable catalog, serialized widget and output dependency caches
        keep their own publication generation. Only this returned immutable
        view changes: alternating exact Shots cannot reuse one generation for
        different hashes or invalidate an older full-read document on upgrade.
        """
        identity = _sha256_canonical({key: snapshot[key] for key in (
            "publisher_instance_uuid", "channel_uuid", "project_id", "shots",
            "ordered_assets", "media_sha256")})
        lock = getattr(self, "_hmb_scan_lock", None)
        if lock is None:
            lock = threading.RLock()
            self._hmb_scan_lock = lock
        with lock:
            previous = getattr(self, "_hmb_image_snapshot_view_identity", "")
            previous_generation = _non_negative_int(getattr(self, "_hmb_image_snapshot_view_generation", 0))
            floor = max(1, _non_negative_int(snapshot["generation"]),
                        _non_negative_int(getattr(self, "_hmb_shot_routing_generation", 0)))
            generation = max(floor, previous_generation)
            if identity != previous:
                # A saved older workflow may already contain the full hash at
                # floor before this private view clock has been created.
                generation = max(generation, previous_generation + 1, floor + int(scoped))
            self._hmb_image_snapshot_view_identity = identity
            self._hmb_image_snapshot_view_generation = generation
        result = dict(snapshot, generation=generation)
        result["metadata_sha256"] = _sha256_canonical({key: result[key] for key in (
            "channel_uuid", "generation", "project_id", "shots", "ordered_assets")})
        return result

    def _hmb_shot_routing_snapshot_for(
        self,
        *,
        channel_uuid: str,
        shot_uuid: str,
        cached_only: bool = False,
        include_link_notices: bool = False,
    ):
        """Resolve only one exact Shot and reject every missing owned source.

        Another Shot's unavailable share/file must not erase or block this
        Shot's references. Authored empty [] remains valid; selected missing
        media is an error, never a successful empty/partial publication.
        """
        state = self._selected_routing_state()
        try:
            result = self._read_image_shot(state, channel_uuid, shot_uuid, cached_only, include_link_notices)
        except (_hmb_shot_routing.ShotImageUnavailable, ValueError):
            _hmb_shot_routing.clear_source_shot_check(self, channel_uuid, shot_uuid)
            raise
        _hmb_shot_routing.observe_prompt_source_read(self, state, channel_uuid, shot_uuid)
        return result

    def _read_image_shot(self, state, channel_uuid, shot_uuid, cached_only, include_link_notices):
        routing = state["shot_routing"]
        channel, target = _uuid_text(channel_uuid), _uuid_text(shot_uuid)
        if not channel or not target or channel != routing["channel_uuid"]:
            raise ValueError("ImageAsset exact Shot channel or identity is unavailable.")
        selected = next((row for row in routing["shots"] if row["shot_uuid"] == target), None)
        if selected is None:
            raise ValueError("ImageAsset exact Shot is no longer in the current catalog.")
        requested = list(selected["selected_source_uids"])
        by_uid = {_clean(row.get("source_uid")): row for row in state["assets"]
                  if row.get("selected")}
        if any(uid not in by_uid for uid in requested):
            raise ValueError("ImageAsset exact Shot addresses an unavailable selected image.")
        scoped = dict(state)
        scoped["assets"] = [dict(by_uid[uid], selected=True, selection_order=index)
                            for index, uid in enumerate(requested, 1)]
        scoped["shot_routing"] = dict(routing, shots=[dict(selected, selected_source_uids=requested)],
                                       active_shot_uuid=target)
        self._consume_selection_resolution()
        cache = self._resolution_cache_for_state(scoped)
        revision = _non_negative_int(getattr(self, "_hmb_import_revision", 0))
        if cached_only:
            edit_revision = _non_negative_int(scoped.get(UI_EDIT_REVISION_KEY))
            if any(_resolution_cache_get(cache, _asset_resolution_cache_key(row, scoped, revision), edit_revision) is None
                   for row in scoped["assets"]):
                raise _ImageAssetSelectionPreparing("ImageAsset exact Shot media cache is still preparing.")
        else:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is not None and self._defer_project_selection_resolution(scoped):
                raise _ImageAssetSelectionPreparing("ImageAsset exact Shot media is still preparing.")
        snapshot = _build_shot_routing_snapshot(scoped,
            getattr(self, "_hmb_import_media_by_uid", {}), resolution_cache=cache,
            import_revision=revision, generation=max(1, _non_negative_int(routing["generation"])), normalized=True)
        media = snapshot["media_by_source_uid"]
        resolved_order = snapshot["shots"][0]["selected_source_uids"]
        if resolved_order != [uid for uid in requested if uid in media] or set(media) != set(resolved_order):
            raise ValueError("ImageAsset exact Shot media order does not match its selection.")
        missing_files = {uid: _clean(by_uid[uid].get("path")) for uid in requested if uid not in media}
        if any(_asset_resolution_cache_key(by_uid[uid], scoped, revision) not in cache for uid in missing_files):
            raise _ImageAssetSelectionPreparing("ImageAsset exact Shot media is still preparing.")
        for uid, reference in media.items():
            asset = by_uid[uid]
            if asset.get("source_kind") == "user" and len(reference) <= 4096 and (
                Path(reference).is_absolute() or reference[:5].lower() == "file:"
                or re.match(r"^\{[A-Za-z_][A-Za-z0-9_]*\}[/\\]", reference)
            ):
                local_path = _resolve_import_file_reference(reference, workflow=getattr(self, "workflow", None))
                if local_path is None or not local_path.is_file():
                    missing_files[uid] = reference
        if missing_files:
            dashboard_selection = None
            if include_link_notices:
                # Only the dashboard can see the surviving rows while a
                # sibling is missing. No partial media list crosses this API.
                metadata = {row["source_uid"]: row["metadata"] for row in snapshot["ordered_assets"]}
                display_order = [uid for uid in requested if uid not in missing_files]
                display_order.extend(uid for uid in requested if uid in missing_files)
                rows = [dict(metadata[uid], selection_order=index) if uid not in missing_files
                        else {"source_uid": uid, "image_name": by_uid[uid].get("image_name") or uid,
                              "selection_order": index}
                        for index, uid in enumerate(display_order, 1)]
                dashboard_selection = {"channel_uuid": channel, "shot_uuid": target,
                    "publisher_instance_uuid": routing["publisher_instance_uuid"],
                    "project_id": scoped.get("project_id"), "ordered_images": rows}
            raise _hmb_shot_routing.ShotImageUnavailable(missing_files, dashboard_selection=dashboard_selection)
        result = self._hmb_image_shot_snapshot_view(snapshot, scoped=True)
        if include_link_notices:
            return result, selected.get("image_link_notices")
        return result

    def _hmb_prompt_snapshot_and_link_notices(self, *, channel_uuid, shot_uuid):
        return self._hmb_shot_routing_snapshot_for(channel_uuid=channel_uuid, shot_uuid=shot_uuid, include_link_notices=True)

    def _hmb_shot_link_notice_projection(self, channel_uuid, shot_uuids, *, include_empty=False):
        routing = getattr(self, "_hmb_catalog_search_authority", {}).get("shot_routing", {})
        if routing.get("channel_uuid") != channel_uuid:
            return {}
        return {row["shot_uuid"]: row.get("image_link_notices", []) for row in routing.get("shots", ())
                if row["shot_uuid"] in shot_uuids and (include_empty or "image_link_notices" in row)}

    def _hmb_publish_shot_link_notice_changes(self):
        pending = getattr(self, "_hmb_pending_shot_link_notice_changes", None)
        if not pending:
            return
        self._hmb_pending_shot_link_notice_changes = None
        channel_uuid, shot_uuids = pending
        try:
            targets = {edge.target_node_name for edge in _import_connection_snapshot(self).outgoing_connections
                       if (edge.source_parameter_name, edge.target_parameter_name) in {
                           (SHOT_ASSET_OUTPUT_PARAMETER, "SHOT_ASSET_IN"), (OUTPUT_PARAMETER, "IMAGE_ASSET_IN"),
                       }}
            if not targets:
                return
            _flow, nodes = _hmb_shot_routing._same_flow_nodes(self)
            for node in nodes:
                publish = getattr(node, "_hmb_receive_image_shot_link_notices", None)
                if node.name in targets and callable(publish):
                    try:
                        publish(self, channel_uuid, shot_uuids)
                    except Exception as exc:
                        _diagnostic_warning("Prompt image-link history observer failed", exc)
        except Exception as exc:
            _diagnostic_warning("Prompt image-link history could not be published", exc)

    @hmb_binding_mutation
    def _hmb_update_shot_link_notices(self, channel_uuid, shot_uuid, *, additions=(), dismiss=()):
        state = self._current_state()
        routing = state["shot_routing"]
        if routing["channel_uuid"] != channel_uuid:
            raise ValueError("Image history belongs to a different publisher.")
        shot = next(row for row in routing["shots"] if row["shot_uuid"] == shot_uuid)
        prior = shot.get("image_link_notices", [])
        prior_dismissed = shot.get("dismissed_image_link_uids", [])
        dismissed = _dismissed_shot_image_links([*prior_dismissed, *sorted(dismiss)])
        blocked = set(dismissed)
        incoming = [notice for notice in _shot_link_notices(list(additions)) if notice["uid"] not in blocked]
        notices = _shot_link_notices([*(notice for notice in prior if notice["uid"] not in blocked), *incoming])
        if notices != prior or dismissed != prior_dismissed:
            if dismissed:
                shot["dismissed_image_link_uids"] = dismissed
            shot["image_link_notices"] = notices
            shot["revision"] += 1
            routing["generation"] += 1
            self._publish_state(state, preserve_outputs=True, reconcile_graph=False)
        return notices

    @hmb_binding_mutation
    def _hmb_dismiss_prompt_image_link(self, request, notice, *, legacy_visible=False):
        state = self._current_state()
        routing = state["shot_routing"]
        channel_uuid, shot_uuid = request["channel"], request["shot"]
        shot = next((row for row in routing["shots"] if row["shot_uuid"] == shot_uuid), None)
        if (routing["channel_uuid"] != channel_uuid or routing["publisher_instance_uuid"] != request["publisher"]
                or shot is None or getattr(self, "lock", False)):
            raise ValueError("이미지 라이브러리와 현재 샷 연결을 확인하세요.")
        _hmb_shot_routing.assert_shot_editable(self, channel_uuid, shot_uuid)
        uid = notice["uid"]
        current = next((row for row in shot.get("image_link_notices", ()) if row["uid"] == uid), None)
        # A delayed click for an older occurrence must not remove its replacement.
        if current == notice or (current is None and legacy_visible
                and uid not in shot.get("dismissed_image_link_uids", ())):
            self._hmb_update_shot_link_notices(channel_uuid, shot_uuid, dismiss={uid})

    def _hmb_prompt_known_image_sources(self, source_uids: set[str]) -> set[str]:
        return {row["source_uid"] for row in self._current_state()["assets"]
                if row["source_uid"] in source_uids}

    @hmb_binding_mutation
    def _hmb_move_prompt_image(self, request: dict) -> None:
        _hmb_shot_routing.assert_shot_editable(self, request.get("channel"), request.get("shot"))
        state = self._current_state()
        routing = state["shot_routing"]
        shot = next((item for item in routing["shots"] if item["shot_uuid"] == request.get("shot")), None)
        if (getattr(self, "lock", False) or shot is None
                or routing["publisher_instance_uuid"] != request.get("publisher")
                or routing["channel_uuid"] != request.get("channel")):
            raise ValueError("현재 샷의 이미지 라이브러리 연결을 확인하세요.")
        order = shot["selected_source_uids"]
        source, target = request.get("source"), request.get("target")
        if order != request.get("order") or source not in order or target not in order:
            raise ValueError("샷의 이미지 순서가 변경되었습니다. 현재 순서에서 다시 이동하세요.")
        if source != target:
            to = order.index(target)
            order.remove(source)
            order.insert(to, source)
            shot.update(revision=shot["revision"] + 1, media_count=0, metadata_sha256="", media_sha256="")
            routing["generation"] += 1
            state[UI_EDIT_REVISION_KEY] += 1
            self._publish_state(state, normalized=True)

    @hmb_binding_mutation
    def _hmb_dismiss_unavailable_prompt_images(self, channel_uuid: str, shot_uuid: str, uids: set[str]) -> None:
        _hmb_shot_routing.assert_shot_editable(self, channel_uuid, shot_uuid)
        state = self._current_state()
        routing = state["shot_routing"]
        selected = next((row for row in routing["shots"] if row["shot_uuid"] == shot_uuid), None)
        if channel_uuid != routing["channel_uuid"] or selected is None:
            raise ValueError("The image selection belongs to a different Shot.")
        remove = uids.intersection(selected["selected_source_uids"])
        if not remove:
            return
        try:
            self._hmb_shot_routing_snapshot_for(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        except _hmb_shot_routing.ShotImageUnavailable as error:
            if remove <= error.source_paths.keys():
                selected["selected_source_uids"] = [uid for uid in selected["selected_source_uids"] if uid not in remove]
                selected.update(revision=selected["revision"] + 1, media_count=0, metadata_sha256="", media_sha256="")
                routing["generation"] += 1
                self._publish_state(state)
                return
        raise ValueError("The image source has recovered. Refresh the Shot before editing its selection.")

    def _hmb_shot_routing_catalog(self) -> Dict[str, Any]:
        """Return the bounded, media-free Shot catalog used by same-flow peers."""

        # Only an exact native echo can use the committed roster. Keep
        # routing rows detached because a differing publication clock or
        # roster still needs full verification and may refresh Shot facts.
        committed = _committed_catalog_state(self, _get_parameter_raw(self, WIDGET_STATE_PARAMETER))
        if committed is not None:
            routing = committed["shot_routing"]
            state = {**committed, "shot_routing": {
                **routing, "shots": [dict(row) for row in routing["shots"]],
            }}
        else:
            state = self._selected_routing_state()
        try:
            snapshot = self._cache_shot_routing_snapshot(
                state, normalized=True, cached_only=True, catalog_only=committed is not None,
            )
        except ValueError:
            # Discovery needs only authored Shot names/IDs. Resolving images
            # here would put UNC IO back on the event loop while a selection
            # worker is preparing that separate media snapshot.
            snapshot = dict(state["shot_routing"])
            snapshot["generation"] = max(
                1, _non_negative_int(snapshot.get("generation")),
                _non_negative_int(getattr(self, "_hmb_shot_routing_generation", 0)),
            )
        shots = _catalog_shot_rows(snapshot)
        catalog_document = {
            "channel_uuid": snapshot["channel_uuid"],
            "generation": snapshot["generation"],
            "shots": shots,
        }
        return {
            "schema": SHOT_ROUTING_CATALOG_SCHEMA,
            "version": SHOT_ROUTING_CATALOG_VERSION,
            "publisher_instance_uuid": snapshot["publisher_instance_uuid"],
            "channel_uuid": snapshot["channel_uuid"],
            "generation": snapshot["generation"],
            "metadata_sha256": _sha256_canonical(catalog_document),
            "shots": shots,
        }

    def _hmb_shot_channel_subscription(self) -> Dict[str, Any]:
        # The accepted canonical native value owns this bounded scalar view.
        # A pending setter/hydration with a different raw value must follow the
        # original normalizer; never reuse another generation by names/count.
        baseline = getattr(self, "_hmb_shot_subscription_baseline", None)
        raw = _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
        if (isinstance(baseline, tuple) and len(baseline) == 2
                and isinstance(baseline[0], str)
                and isinstance(raw, str) and raw == baseline[0]):
            return dict(baseline[1])
        return self._hmb_shot_subscription_value(self._current_state()["shot_routing"])

    def _hmb_shot_hierarchy_snapshot(self, channel_uuid: str, shot_uuid: str) -> Dict[str, Any]:
        state = self._current_state()
        binding = _hmb_shot_routing.validate_shot_hierarchy_routing(
            state.get("shot_hierarchy"), state["shot_routing"]
        )
        binding = HMBImageAssetLibrary._cgt_binding_for_active_path(self, state, binding)
        if (not binding or binding["channel_uuid"] != channel_uuid
                or binding["project_identity"] != _hmb_shot_routing.hierarchy_project_key(state)
                or not any(row["gp_shot_uuid"] == shot_uuid for row in binding["members"])):
            return {}
        return copy.deepcopy(binding)

    def _cgt_binding_for_active_path(self, state: Dict[str, Any], binding: Dict[str, Any]) -> Dict[str, Any]:
        proof = getattr(self, "_hmb_cgt_restore_authority", None)
        if not proof or not binding:
            return binding
        candidate = _cgt_path_restore_candidate(state)
        if candidate is not None and candidate == proof and candidate[2] == binding:
            return {**binding, "project_identity": candidate[0]}
        return binding

    def _with_verified_cgt_path(self, state: Dict[str, Any]) -> Dict[str, Any]:
        # The view grants no permission to persist the move. Explicit CGT
        # edits still follow the existing fresh confirmation transaction.
        binding = state.get("shot_hierarchy", {})
        projected = self._cgt_binding_for_active_path(state, binding)
        return {**state, "shot_hierarchy": projected} if projected is not binding else state

    def _forget_cgt_path_restore(self) -> None:
        self._hmb_cgt_restore_epoch = getattr(self, "_hmb_cgt_restore_epoch", 0) + 1
        self._hmb_cgt_restore_attempt = None
        self._hmb_cgt_restore_authority = None

    def _schedule_cgt_path_restore(self) -> None:
        state = _catalog_read_view(self)
        candidate = _cgt_path_restore_candidate(state)
        if candidate is None:
            return
        epoch = getattr(self, "_hmb_cgt_restore_epoch", 0)
        attempt = (epoch, self._thumbnail_runtime_id(state), candidate)
        if attempt == getattr(self, "_hmb_cgt_restore_attempt", None):
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            try:
                from griptape_nodes.retained_mode.engine import has_current_engine
                from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
                loop = GriptapeNodes.EventManager().event_loop if has_current_engine() else None
            except (ImportError, AttributeError):
                loop = None
        if loop is None or not loop.is_running():
            return
        self._hmb_cgt_restore_attempt = attempt
        owner_ref = weakref.ref(self)

        def start() -> None:
            owner = owner_ref()
            if owner is None or getattr(owner, "_hmb_cgt_restore_attempt", None) != attempt:
                return
            if not owner._scan_owner_is_current():
                owner._hmb_cgt_restore_attempt = None
                return
            request_id = str(uuid.uuid4())
            owner._request_cgt_read({"operation": "cgt_path_restore", "session_id": request_id,
                "request_id": request_id, "runtime_instance_id": attempt[1], "project_identity": candidate[0]},
                path_restore=(epoch, candidate))

        loop.call_soon_threadsafe(start)

    def _accept_cgt_path_restore(self, state: Dict[str, Any], candidate: tuple[str, str, Dict[str, Any]],
                                 result: Dict[str, Any]) -> bool:
        import _hmb_cgt

        if not candidate or candidate != _cgt_path_restore_candidate(state):
            return False
        self._hmb_cgt_restore_authority = None
        if (not isinstance(result, dict) or result.get("schema") != _hmb_cgt.SCHEMA
                or type(result.get("version")) is not int or result["version"] != 1
                or result.get("tls_verified") is not True or result.get("hostname_verified") is not True
                or result.get("can_bind") is not True):
            return False
        try:
            _hmb_cgt.verify_binding(candidate[2], candidate[1], result, refresh_status=True)
        except (AttributeError, KeyError, TypeError, ValueError):
            return False
        # Keep the original path in the workflow so another account or a new
        # session must establish ownership independently on its next open.
        self._hmb_cgt_restore_authority = copy.deepcopy(candidate)
        return True

    @staticmethod
    def _hmb_shot_subscription_value(routing: Dict[str, Any]) -> Dict[str, Any]:
        active = next(
            (
                item
                for item in routing["shots"]
                if item["shot_uuid"] == routing["active_shot_uuid"]
            ),
            routing["shots"][0],
        )
        return {
            "schema": "hmb-shot-channel-subscription",
            "version": 1,
            "participant_kind": "image_asset",
            "enabled": True,
            "channel_uuid": routing["channel_uuid"],
            "shot_uuid": active["shot_uuid"],
            "shot_number": active["number"],
            "shot_name": active["name"],
        }

    def _hmb_export_reset_handoff(self) -> Dict[str, Any]:
        """Export only durable image/Shot state for an in-flow node reset."""

        self._ensure_scan_runtime_state()
        self._ensure_thumbnail_runtime_state()
        self._ensure_catalog_probe_runtime_state()
        with self._hmb_scan_lock:
            state = _normalize_state(self._current_state())
            import_value = _get_parameter_raw(self, IMAGE_IMPORT_PARAMETER)
            import_media = dict(
                getattr(self, "_hmb_import_media_by_uid", {}) or {}
            )
        try:
            import_value = copy.deepcopy(import_value)
        except Exception:
            # Artifact/media wrappers may deliberately be non-copyable. The
            # handoff is synchronous and in-process, so retaining that exact
            # immutable host value is safer than dropping the imported image.
            pass
        return {
            "schema": RESET_HANDOFF_SCHEMA,
            "version": RESET_HANDOFF_VERSION,
            "identity_contract": RESET_HANDOFF_IDENTITY_CONTRACT,
            "participant_kind": "image_asset",
            "state": state,
            "project_root": _project_root_text(state.get("catalog_root")),
            "import_value": import_value,
            "import_media_by_uid": import_media,
        }

    def _hmb_adopt_reset_handoff(self, value: Any) -> bool:
        self._hmb_refresh_authority = None
        """Adopt a predecessor's Shot images without restoring its UI/error state."""

        payload = value if isinstance(value, dict) else {}
        if (
            payload.get("schema") != RESET_HANDOFF_SCHEMA
            or payload.get("version") != RESET_HANDOFF_VERSION
            or payload.get("identity_contract")
            != RESET_HANDOFF_IDENTITY_CONTRACT
            or _clean(payload.get("participant_kind")) != "image_asset"
            or bool(getattr(self, "_hmb_node_deleted", False))
        ):
            return False
        state = _reset_image_asset_state_preserving_shot_media(
            payload.get("state")
        )
        import_value = payload.get("import_value")
        import_media = payload.get("import_media_by_uid")
        if not isinstance(import_media, dict):
            return False

        self._ensure_scan_runtime_state()
        self._ensure_thumbnail_runtime_state()
        self._ensure_catalog_probe_runtime_state()
        with self._hmb_scan_lock:
            self._hmb_scan_generation += 1
            self._hmb_scan_pending_key = ""
            self._hmb_scan_pending_result = None
            self._hmb_scan_thread = None
            self._hmb_initial_catalog_scan_pending = False
        with self._hmb_thumbnail_lock:
            self._hmb_thumbnail_generation += 1
            self._hmb_thumbnail_pending_key = ""
            self._hmb_thumbnail_pending_result = None
            self._hmb_thumbnail_thread = None
            self._hmb_thumbnail_queued_bridge_request = None
        with self._hmb_catalog_probe_lock:
            self._hmb_catalog_probe_generation += 1
            self._hmb_catalog_probe_pending_key = ""
            self._hmb_catalog_probe_pending_result = None
            self._hmb_catalog_probe_thread = None
        self._replace_import_media(dict(import_media))
        self._hmb_last_applied_import_identity = (
            _canonical_import_input_identity(import_value)
        )

        # Store reconstructed connection aggregates through the ordinary host
        # lifecycle, but keep their callbacks inert until the one coherent
        # durable snapshot is published below.
        self._hmb_state_syncing = True
        try:
            self.set_parameter_value(
                PROJECT_ROOT_PARAMETER,
                PRODUCTION_PROJECTS_ROOT,
                initial_setup=True,
                emit_change=False,
                skip_before_value_set=True,
            )
            self.set_parameter_value(
                IMAGE_IMPORT_PARAMETER,
                import_value,
                initial_setup=True,
                emit_change=False,
                skip_before_value_set=True,
            )
        finally:
            self._hmb_state_syncing = False

        state["catalog_root"] = PRODUCTION_PROJECTS_ROOT
        self._hmb_hydration_adopted = False
        adopted = self._publish_state(state)
        self._hmb_hydration_adopted = True
        # Publishing assigns the replacement's own publisher identity and
        # recomputes media summaries; neither changes durable Shot membership.
        expected_routing = copy.deepcopy(state.get("shot_routing") or {})
        actual_routing = copy.deepcopy(adopted.get("shot_routing") or {})
        expected_routing.pop("publisher_instance_uuid", None)
        publisher = actual_routing.pop("publisher_instance_uuid", "")
        for routing in (expected_routing, actual_routing):
            for shot in routing.get("shots", []):
                for key in ("media_count", "metadata_sha256", "media_sha256"):
                    shot.pop(key, None)
        return bool(
            _uuid_text(publisher)
            and adopted.get("assets") == state.get("assets")
            and actual_routing == expected_routing
            and adopted.get("image_bash_workspace") == state.get("image_bash_workspace")
            and adopted.get("image_bash_active") == state.get("image_bash_active")
            and _canonical_import_input_identity(_get_parameter_raw(self, IMAGE_IMPORT_PARAMETER))
                == _canonical_import_input_identity(import_value)
            and dict(getattr(self, "_hmb_import_media_by_uid", {}) or {}) == import_media
        )

    def _hmb_resume_loaded_shot_routing(self) -> None:
        self._reconcile_hmb_shot_routing(after_load=True)

    def _reconcile_hmb_shot_routing(
        self,
        catalog_identity: str = "",
        *,
        after_load: bool = False,
    ) -> None:
        if not bool(getattr(self, "_hmb_hydration_adopted", False)):
            return
        scheduler = getattr(
            _hmb_shot_routing, "schedule_post_hydration_reconcile", None
        )
        if not callable(scheduler):
            return
        identity = (
            _clean(catalog_identity)
            or _shot_routing_catalog_identity(_catalog_read_view(self), normalized=True)
        )
        if not identity or identity == _clean(
            getattr(self, "_hmb_last_reconciled_shot_catalog_identity", "")
        ):
            return
        # Reservation and completion are deliberately separate.  The router
        # snapshots this token into its queued generation and acknowledges it
        # only after a registered, exact-flow ``ready`` pass.  Repeated state
        # setters may still call the scheduler so a changed subscription
        # fingerprint supersedes an older pending callback safely.
        self._hmb_reserved_shot_catalog_identity = identity
        try:
            scheduled = bool(scheduler(self, after_load=True) if after_load else scheduler(self))
            if (
                not scheduled
                and _clean(
                    getattr(
                        self,
                        "_hmb_reserved_shot_catalog_identity",
                        "",
                    )
                ) == identity
            ):
                self._hmb_reserved_shot_catalog_identity = ""
                if not getattr(self, "_hmb_shot_retirement", None):
                    self._hmb_pending_named_shots = None
        except Exception as exc:
            if _clean(
                getattr(
                    self,
                    "_hmb_reserved_shot_catalog_identity",
                    "",
                )
            ) == identity:
                self._hmb_reserved_shot_catalog_identity = ""
                if not getattr(self, "_hmb_shot_retirement", None):
                    self._hmb_pending_named_shots = None
            _diagnostic_exception("Shot routing reconciliation failed", exc)

    def _queue_named_shots(self, state: dict, shot_uuids: tuple[str, ...], *,
                           previous_sources: dict[str, str] | None = None) -> None:
        """Remember the live commit only in memory, across a pending project scan."""
        if not shot_uuids or not state or getattr(self, "_hmb_node_deleted", False):
            return
        token = _shot_routing_catalog_identity(state, normalized=True)
        ready = token in (getattr(self, "_hmb_last_reconciled_shot_catalog_identity", ""),
                          getattr(self, "_hmb_redistribution_token", None))
        if not (ready or token == getattr(self, "_hmb_reserved_shot_catalog_identity", "")
                or getattr(self, "_hmb_shot_retirement", None)
                or state.get("scan_busy") or state.get("thumbnail_busy")
                or (getattr(self, "_hmb_selection_resolution_work", None) or {}).get("active")):
            return
        routing = state["shot_routing"]
        scope = (_hmb_shot_routing.hierarchy_project_key(state), routing["publisher_instance_uuid"], routing["channel_uuid"])
        names = {s["shot_uuid"]: s["name"] for s in routing["shots"] if s["shot_uuid"] in shot_uuids}
        prior = {uid: (previous_sources or {}).get(uid) for uid in names}
        pending = getattr(self, "_hmb_pending_named_shots", None)
        if pending and pending[0] == scope:
            names = {**pending[1], **names}
            # Compare against the last delivered assignment even if several
            # edits coalesce before the router acknowledges the new catalog.
            prior.update(pending[2])
        self._hmb_pending_named_shots = (scope, names, prior)
        # A synchronous router can already have acknowledged the exact catalog.
        if ready:
            self._deliver_named_shots(state)

    def _deliver_named_shots(self, state: dict) -> None:
        pending, self._hmb_pending_named_shots = getattr(self, "_hmb_pending_named_shots", None), None
        if not pending or state.get("error"):
            return
        scope, names, prior = pending
        routing = state["shot_routing"]
        channel = routing["channel_uuid"]
        if scope != (_hmb_shot_routing.hierarchy_project_key(state), routing["publisher_instance_uuid"], channel):
            return
        current = {s["shot_uuid"]: s["name"] for s in routing["shots"]}
        shots = tuple(uid for uid, name in names.items() if current.get(uid) == name)
        if not shots:
            return
        try:
            sources = _authored_picker_sources(state)
            changed = tuple(uid for uid in shots if prior.get(uid) is not None and prior[uid] != sources.get(uid))
            _, nodes = _hmb_shot_routing._same_flow_nodes(self)
            for node in nodes:
                read = getattr(node, "_hmb_auto_read_named_shots", None)
                if callable(read) and not getattr(node, "_hmb_node_deleted", False):
                    try:
                        if changed:
                            read(channel, shots, rebind_shot_uuids=changed)
                        else:
                            read(channel, shots)
                    except Exception as exc:
                        _diagnostic_warning("Picker could not accept confirmed Shot names", exc)
        except Exception as exc:
            _diagnostic_warning("Could not locate Pickers in this flow", exc)

    def _hmb_redistribution_matches(self, snapshot):
        """Verify the exact source before any consumer archives an outgoing page."""
        routing = _catalog_read_view(self)["shot_routing"]
        document = {"channel_uuid": routing["channel_uuid"], "generation": routing["generation"],
                    "shots": _catalog_shot_rows(routing)}
        return (snapshot.get("publisher_instance_uuid") == routing["publisher_instance_uuid"]
                and all(snapshot.get(key) == value for key, value in document.items())
                and snapshot.get("metadata_sha256") == _sha256_canonical(document))

    def _hmb_shot_routing_reconcile_finished(
        self,
        acknowledgement: Any,
    ) -> None:
        """Commit one catalog identity only after the router really finished."""

        if (
            bool(getattr(self, "_hmb_node_deleted", False))
            or not isinstance(acknowledgement, dict)
            or acknowledgement.get("schema")
            != "hmb-shot-routing-reconcile-ack"
            or acknowledgement.get("version") != 1
            or acknowledgement.get("phase") != "hydrated"
        ):
            return
        token = _clean(acknowledgement.get("owner_token"))
        if not token or token != _clean(
            getattr(self, "_hmb_reserved_shot_catalog_identity", "")
        ):
            return
        self._hmb_reserved_shot_catalog_identity = ""
        ready = acknowledgement.get("completed") is True and _clean(acknowledgement.get("code")) == "ready"
        retiring = getattr(self, "_hmb_shot_retirement", None)
        confirming = getattr(self, "_hmb_redistribution_token", None) is not None
        catalog_only = ((retiring or confirming) and acknowledgement.get("completed") is False
                        and acknowledgement.get("code") == "catalog_delivered")
        if not ready and not catalog_only:
            if not retiring:
                self._hmb_pending_named_shots = None
            if getattr(self, "_hmb_redistribution_reply", None):
                self._finish_shot_redistribution(False)
            return
        state = _catalog_read_view(self)
        current_identity = _shot_routing_catalog_identity(state, normalized=True)
        if current_identity == token:
            if ready:
                self._hmb_last_reconciled_shot_catalog_identity = token
            elif confirming:
                # This receipt is local to the edit. Leave normal route retry
                # and the missing Prompt notice active for the Agent.
                self._hmb_redistribution_token = token
            self._hmb_shot_retirement = None
            if getattr(self, "_hmb_pending_named_shots", None):
                self._deliver_named_shots(state)
            if getattr(self, "_hmb_redistribution_reply", None):
                self._finish_shot_redistribution(True)
            if ready:
                from _hmb_analysis_delivery import schedule_analysis_refresh
                schedule_analysis_refresh(self)
        elif getattr(self, "_hmb_redistribution_reply", None):
            self._finish_shot_redistribution(False)

    def _await_shot_redistribution(self, request, response, committed):
        """Only an exact, hydrated router pass can acknowledge an applied edit."""
        token = _shot_routing_catalog_identity(committed, normalized=True)
        self._hmb_redistribution_reply = (response, _hmb_shot_routing.shot_hierarchy_edit_structure(committed))
        if token in (getattr(self, "_hmb_last_reconciled_shot_catalog_identity", ""),
                     getattr(self, "_hmb_redistribution_token", None)):
            self._hmb_shot_retirement = None
            self._finish_shot_redistribution(True)
            return
        if not (getattr(self, "_hmb_reserved_shot_catalog_identity", "") or committed.get("scan_busy")
                or committed.get("thumbnail_busy") or (getattr(self, "_hmb_selection_resolution_work", None) or {}).get("active")):
            self._finish_shot_redistribution(False)
            return
        # A lookup, scan or superseding media update can consume the pending
        # generation. Never leave an editor waiting indefinitely for a callback.
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = getattr(getattr(getattr(self, "engine", None), "event_manager", None), "event_loop", None)
        if loop is None or loop.is_closed():
            self._finish_shot_redistribution(False)
            return
        delay = max(0, request["_deadline"] - time.monotonic())
        try:
            self._hmb_redistribution_timeout = loop.call_later(delay, self._finish_shot_redistribution, False, response)
        except RuntimeError:
            self._finish_shot_redistribution(False, response)

    def _finish_shot_redistribution(self, ready, expected=None):
        pending = getattr(self, "_hmb_redistribution_reply", None)
        if not pending or (expected is not None and pending[0] is not expected):
            return
        self._hmb_redistribution_reply = None
        self._hmb_redistribution_token = None
        timer = getattr(self, "_hmb_redistribution_timeout", None)
        if timer:
            timer.cancel()
            self._hmb_redistribution_timeout = None
        if not self._scan_owner_is_current():
            return
        response, structure = pending
        try:
            current = self._current_state()
            ready = ready and structure == _hmb_shot_routing.shot_hierarchy_edit_structure(current)
            # Deliver the authoritative screen before the bridge closes the
            # modal, including the case where the source committed but a
            # downstream owner failed to accept the new catalog.
            if self._publish_widget_authority_view(current) == "":
                ready = False
        except Exception:
            ready = False
            _LOGGER.exception("Could not publish the redistributed Shot catalog.")
        if not ready:
            response.update(outcome="rejected", state={"status": "REDISTRIBUTION_FAILED"})
        self._set_thumbnail_bridge_value(response)

    def _publish_completed_catalog_scan(
        self,
        state: Dict[str, Any],
        request_key: Any,
    ) -> Dict[str, Any]:
        """Publish one worker result and adopt only a fresh registered scan.

        The request has already passed generation, key, deletion, and exact
        NodeManager identity checks at every call site.  Clearing the key here
        makes the late-discovery advertisement exactly once.
        """

        key = _clean(request_key)[:512]
        with self._hmb_scan_lock:
            fresh_registration = bool(
                key
                and key
                == _clean(
                    getattr(self, "_hmb_fresh_registration_scan_key", "")
                )[:512]
                and not bool(getattr(self, "_hmb_node_deleted", False))
            )
            if fresh_registration:
                self._hmb_fresh_registration_scan_key = ""
        if fresh_registration:
            self._hmb_hydration_adopted = True
        normalized_state = _normalize_state(state)
        if key.startswith(("project:", "refresh:")) and not normalized_state.get("scan_busy"):
            live = self._current_state()
            if (live.get("scan_busy")
                and _project_root_text(live.get("project_root")).casefold()
                == _project_root_text(normalized_state.get("project_root")).casefold()):
                # A cache hit preserves the source snapshot's scan clock.
                # Completion must still supersede its empty/busy ACK, which
                # the editor can deliver after these terminal catalog facts.
                normalized_state["scan_revision"] = max(
                    _non_negative_int(normalized_state.get("scan_revision")),
                    _non_negative_int(live.get("scan_revision")) + 1,
                )
        if not _clean(normalized_state.get("error")) and _clean(
            normalized_state.get("project_root")
        ):
            _store_shared_catalog_snapshot(normalized_state, normalized=True)
            # Durable cache IO was completed on the scan/probe worker.  This
            # retained callback also handles pending results and cache hits;
            # none of those routes may revisit a project path or write a file.
        published = self._publish_scanned_catalog_state(normalized_state)
        if key.startswith("refresh:") and any(asset.get("import_thumbnail_failed") for asset in published["assets"]):
            # Catalog hydration deliberately excludes external wires.
            self._schedule_live_import_thumbnail_hydration(published)
        if _cgt_path_restore_candidate(normalized_state) is not None:
            self._schedule_cgt_path_restore()
        return published

    def _publish_scanned_catalog_state(
        self, state: Dict[str, Any], *, preserve_outputs: bool = False,
    ) -> Dict[str, Any]:
        """Record the visible catalog transitions used to admit in-flight edits."""
        before_publication = getattr(self, "_hmb_last_accepted_widget_state", "")
        previous_authority = getattr(self, "_hmb_catalog_search_authority", None) or {}
        if (previous_authority.get("project_root")
                and all(previous_authority.get(field) == state.get(field) for field in (
                    "catalog_root", "project_root", "project_id", "project_uid", "project_cache_uid",
                ))
                and any(previous_authority.get(field) != state.get(field) for field in (
                    "manifest_signature", "folder_signature",
                ))):
            # A local cache preview retains the saved revision. If its catalog
            # is different, the visible snapshot needs its own revision before
            # fresh verification can publish a second transition.
            state = dict(state, scan_revision=max(_non_negative_int(state.get("scan_revision")),
                                                   _non_negative_int(previous_authority.get("scan_revision")) + 1))
        if preserve_outputs:
            published = self._publish_state(state, normalized=True, preserve_outputs=True)
        else:
            try:
                published = self._publish_state(state, normalized=True)
            except TypeError as exc:
                # Compatibility for legacy monkey-patched publication stubs.
                if "normalized" not in str(exc):
                    raise
                published = self._publish_state(state)
        after_publication = getattr(self, "_hmb_last_accepted_widget_state", "")
        current_authority = getattr(self, "_hmb_catalog_search_authority", None) or {}
        if (before_publication and after_publication != before_publication
                and any(previous_authority.get(field) != current_authority.get(field)
                        for field in IMAGE_ASSET_EDIT_CATALOG_FIELDS)):
            history = getattr(self, "_hmb_catalog_publication_history", ())
            self._hmb_catalog_publication_history = (*history, (before_publication, after_publication))[
                -IMAGE_ASSET_EDIT_PUBLICATION_HISTORY:]
        return published

    @staticmethod
    def _widget_revision_pair(value: Any) -> tuple[int, int] | None:
        raw = _parse_mapping(value)
        if not raw:
            return None
        scan_revision = _non_negative_int(raw.get("scan_revision"))
        try:
            ui_revision = int(raw.get(UI_EDIT_REVISION_KEY) or 0)
        except Exception:
            ui_revision = 0
        return (
            scan_revision,
            max(0, min(MAX_UI_EDIT_REVISION, ui_revision)),
        )

    def _accept_widget_state_baseline(self, value: Any) -> None:
        raw = self._expand_widget_edit(value)
        if not raw:
            return
        normalized_state = _normalize_state(raw)
        normalized_state["catalog_root"] = PRODUCTION_PROJECTS_ROOT
        self._accept_normalized_widget_state_baseline(normalized_state)

    def _expand_widget_edit(self, value: Any) -> Dict[str, Any]:
        """Expand a catalog-free edit against this node's accepted authority.

        A client can edit selection/presentation and send existing explicit
        commands; it cannot supply catalog rows, source paths or media facts.
        Legacy full snapshots keep their existing hydration/scan contract.
        """
        return self._expand_admitted_widget_edit(self._admit_widget_state(value))

    def _expand_admitted_widget_edit(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        privileged = (getattr(self, "_hmb_widget_constructing", False)
            or getattr(self, "_hmb_state_syncing", False) or getattr(self, "_hmb_restoring_widget_state", False)
            or self._widget_initial_assignment(WIDGET_STATE_PARAMETER) is not None)
        if raw.get("schema") == "hmb-image-asset-site-command-v1":
            request = raw.get("site_settings_request")
            base = _parse_mapping(self._hmb_last_accepted_widget_state)
            if (privileged or not isinstance(request, dict)
                    or set(raw) - {"schema", WIDGET_RUNTIME_LEASE_KEY, "site_settings_request"}
                    or request.get("action") not in ("browse_add", "confirm", "get", "update_links")
                    or not isinstance(request.get("request_id"), str)
                    or not 1 <= len(request["request_id"]) <= 128
                    or not _site_settings_project(base, request.get("project_uid"))):
                raise ValueError("선택한 프로젝트의 폴더 요청을 확인하세요.")
            self._hmb_live_site_request = dict(request)
            return {**base, "site_settings_request": dict(request)}
        if not privileged:
            replay = self._replayed_workspace_edit(raw)
            if replay is not None:
                return replay
        if raw.get("schema") == STATE_SCHEMA:
            raw = self._canonical_workspace_edit(raw, None if privileged else raw.get(IMAGE_BASH_WORKSPACE_EDIT_KEY))
        if raw.get("schema") == STATE_SCHEMA and raw.get("shot_hierarchy_request"):
            return self._prepare_shot_hierarchy_edit(raw, raw["shot_hierarchy_request"])
        if not privileged and (raw.get("schema") == STATE_SCHEMA or raw.get("shot_hierarchy")):
            base = _parse_mapping(getattr(self, "_hmb_last_accepted_widget_state", ""))
            current_routing = base.get("shot_routing") or {}
            routing = raw.get("shot_routing")
            if isinstance(routing, dict) and all(
                routing.get(key) == current_routing.get(key) for key in ("publisher_instance_uuid", "channel_uuid")
            ) and isinstance(routing.get("shots"), list):
                previous = {row["shot_uuid"]: row for row in current_routing.get("shots", [])}
                for row in routing["shots"]:
                    if isinstance(row, dict):
                        _retain_shot_image_link_history(row, previous.get(_uuid_text(row.get("shot_uuid"))))
            retained = base.get("shot_hierarchy") or {}
            # Full widget writes must obey the same rule as explicit edits.
            # Preserve an unchanged legacy binding on unrelated media changes.
            if retained and raw.get("shot_hierarchy") != retained:
                lease = self._workspace_assignment() or {}
                if (not lease.get("legacy_restore") and not lease.get("shot_hierarchy_edit")
                        and _hmb_shot_routing.hierarchy_project_key(raw) == _hmb_shot_routing.hierarchy_project_key(base)):
                    raise ValueError("샷 구성이 변경되었습니다. 샷 관리기에서 다시 확인하세요.")
            if raw.get("shot_hierarchy") and raw["shot_hierarchy"] != retained:
                _hmb_shot_routing.normalize_shot_hierarchy(raw["shot_hierarchy"], for_edit=True)
            if (retained.get("cgt_account_id") and raw.get("shot_hierarchy") != retained
                    and any(retained.get("project_identity") != _hmb_shot_routing.hierarchy_project_key(snapshot)
                            for snapshot in (base, raw))):
                raise ValueError("CGT 연결은 현재 계정과 프로젝트 확인 없이 변경할 수 없습니다.")
        if raw.get("schema") == STATE_SCHEMA and isinstance(raw.get("catalog_page"), dict):
            # The page contains every selected row and a window of browse rows.
            # Merge its selection intent before restoring the full catalog.
            # Source paths, registration and metadata remain server-owned.
            base = _parse_mapping(getattr(self, "_hmb_last_accepted_widget_state", ""))
            if not base or base.get("schema") != STATE_SCHEMA:
                raise ValueError("A display page requires an accepted ImageAsset catalog.")
            page_assets = raw.get("assets")
            if not isinstance(page_assets, list):
                raise ValueError("An ImageAsset page edit is missing its selection rows.")
            order_by_source = {
                (_clean(row.get("asset_library_id")), _clean(row.get("source_uid"))):
                    _non_negative_int(row.get("selection_order"))
                for row in page_assets if isinstance(row, dict) and row.get("selected") is True
            }
            raw.pop("catalog_page", None)
            raw["assets"] = []
            for row in base.get("assets", []):
                order = order_by_source.get((row["asset_library_id"], row["source_uid"]), 0)
                raw["assets"].append(dict(row, selected=bool(order), selection_order=order))
            raw["folders"] = base.get("folders", [])
        if raw.get("schema") != IMAGE_ASSET_EDIT_SCHEMA:
            # These commands are workstation preferences. Opening a workflow
            # can hydrate a view, but only a live, admitted widget edit can
            # originate one. The SDK may echo the admitted edit as a full value.
            site_request = raw.get("site_settings_request")
            if site_request and (privileged or site_request != getattr(self, "_hmb_live_site_request", None)):
                raw["site_settings_request"] = {}
                # The SDK revalidates the sanitized hydration value in its
                # nested callbacks. Admit only this projection of the already
                # admitted snapshot, and only for this initial assignment.
                assignment = self._widget_initial_assignment(WIDGET_STATE_PARAMETER)
                if assignment is not None:
                    assignment["allowed"].add(_widget_assignment_digest(raw))
            return raw
        revision = raw.get(UI_EDIT_REVISION_KEY)
        if (raw.get("version") != 1 or isinstance(raw.get("version"), bool)
                or not isinstance(revision, int) or isinstance(revision, bool)
                or not 0 <= revision <= MAX_UI_EDIT_REVISION):
            raise ValueError("Image asset edit has an invalid protocol/revision.")
        base = dict(_parse_mapping(self._hmb_last_accepted_widget_state))
        if not base or base.get("schema") != STATE_SCHEMA:
            raise ValueError("Image asset edit requires an accepted catalog; refresh and retry.")
        identity = raw.get("catalog_identity")
        if not isinstance(identity, dict):
            raise ValueError("Image asset edit is missing its catalog identity.")
        if identity != {field: base.get(field) for field in IMAGE_ASSET_EDIT_CATALOG_FIELDS}:
            raw = self._rebase_compact_edit_after_catalog_publications(raw, base)
            identity = raw["catalog_identity"]
        for field in IMAGE_ASSET_EDIT_CATALOG_FIELDS:
            supplied, current = identity.get(field), base.get(field)
            if field == "scan_revision":
                matches = isinstance(supplied, int) and not isinstance(supplied, bool) and supplied == _non_negative_int(current)
            elif field in {"catalog_root", "project_root"}:
                matches = isinstance(supplied, str) and _project_root_text(supplied).replace("\\", "/").casefold() == _project_root_text(current).replace("\\", "/").casefold()
            else:
                matches = isinstance(supplied, str) and supplied == _clean(current)
            if not matches:
                raise ValueError("Image asset catalog changed; refresh and retry this edit.")
        clock = dict(raw, scan_revision=identity["scan_revision"],
                     thumbnail_revision=base.get("thumbnail_revision", 0))
        if self._widget_state_is_stale(clock):
            raise ValueError("Image asset edit is older than the accepted state.")
        edits = raw.get("edits")
        selected = raw.get("selected_source_uids")
        if not isinstance(edits, dict) or set(edits) - set(IMAGE_ASSET_EDIT_FIELDS):
            raise ValueError("Image asset edit contains unsupported fields.")
        edits = dict(edits)
        workspace_edit = edits.pop(IMAGE_BASH_WORKSPACE_EDIT_KEY, None)
        if workspace_edit and edits.get("shot_hierarchy_request"):
            raise ValueError("Image Bash 편집과 샷 구성 확정은 각각 적용해야 합니다.")
        if edits.get("shot_hierarchy_request"):
            return self._prepare_shot_hierarchy_edit(raw, edits["shot_hierarchy_request"])
        if edits.get("shot_hierarchy", base.get("shot_hierarchy", {})) != base.get("shot_hierarchy", {}):
            raise ValueError("샷 구성은 샷 관리기에서 확정해야 합니다.")
        if (not isinstance(selected, list) or len(selected) > MAX_SELECTED_IMAGES
                or any(not isinstance(uid, str) or not uid for uid in selected)
                or len(set(selected)) != len(selected)):
            raise ValueError("Image asset edit has invalid source identities.")
        known = {_clean(item.get("source_uid")) for item in base.get("assets", [])}
        if any(uid not in known for uid in selected):
            raise ValueError("Image asset source changed; refresh and retry this edit.")
        routing = edits.get("shot_routing")
        current_routing = base.get("shot_routing") or {}
        if not isinstance(routing, dict) or not isinstance(routing.get("shots"), list):
            raise ValueError("Image asset edit is missing Shot ownership.")
        for field in ("publisher_instance_uuid", "channel_uuid"):
            if routing.get(field) != current_routing.get(field):
                raise ValueError("Image asset edit belongs to a different Shot publisher.")
        rows = routing["shots"]
        if (not 1 <= len(rows) <= MAX_SHOTS
                or any(not isinstance(row, dict) or not _uuid_text(row.get("shot_uuid")) for row in rows)
                or len({row["shot_uuid"] for row in rows}) != len(rows)):
            raise ValueError("Image asset edit has invalid Shot identities.")
        old_rows = {row["shot_uuid"]: row for row in current_routing.get("shots", [])}
        new_generation = _non_negative_int(routing.get("generation"))
        old_generation = _non_negative_int(current_routing.get("generation"))
        current_ids = list(old_rows)
        submitted_ids = [row["shot_uuid"] for row in rows]
        if base.get("shot_hierarchy") and (submitted_ids != current_ids or any(
                row.get(field) != old_rows[row["shot_uuid"]].get(field)
                for row in rows for field in ("number", "name", "name_is_custom"))):
            raise ValueError("샷 구성은 샷 관리기에서 확정해야 합니다.")
        if new_generation < old_generation:
            # File verification can advance its publication cursor before the
            # browser receives that acknowledgement. A newer click may carry
            # the older derived clock even though its Shot and edit still own
            # the selection. Rebase only the cursor; structural and row-level
            # conflicts still pass through their existing checks.
            if (revision <= _non_negative_int(base.get(UI_EDIT_REVISION_KEY))
                    or submitted_ids != current_ids
                    or any(row.get(field) != old_rows[row["shot_uuid"]].get(field)
                           for row in rows for field in ("number", "name", "name_is_custom"))):
                raise ValueError("Image asset Shot structure changed; refresh and retry.")
            new_generation = old_generation + 1
            routing = dict(routing, generation=new_generation)
            edits["shot_routing"] = routing
        if submitted_ids != current_ids and new_generation <= old_generation:
            raise ValueError("Image asset Shot structure requires a newer structure revision.")
        for row in rows:
            previous = old_rows.get(row["shot_uuid"])
            # The catalog owns notice contents. The widget may only dismiss
            # existing entries in a newer Shot edit, never author an old link.
            _retain_shot_image_link_history(row, previous)
            if previous is not None and _non_negative_int(row.get("revision")) < _non_negative_int(previous.get("revision")):
                raise ValueError("Image asset Shot edit is older than the accepted Shot.")
            members = row.get("selected_source_uids")
            if (not isinstance(members, list) or len(members) > MAX_SHOT_IMAGES
                    or any(uid not in selected for uid in members) or len(set(members)) != len(members)):
                raise ValueError("Image asset Shot contains an unselected source identity.")
            if (previous is not None and _non_negative_int(row.get("revision")) == _non_negative_int(previous.get("revision"))
                    and any(row.get(field) != previous.get(field)
                            for field in ("name", "name_is_custom", "selected_source_uids"))):
                raise ValueError("Image asset Shot membership/name requires a newer Shot revision.")
        if routing.get("active_shot_uuid") not in {row["shot_uuid"] for row in rows}:
            raise ValueError("Image asset active Shot is no longer present.")
        if "image_bash_active" in edits and type(edits["image_bash_active"]) is not bool:
            raise ValueError("Image Bash 화면 선택이 올바르지 않습니다.")
        base.update(edits)
        site_request = edits.get("site_settings_request")
        if site_request:
            if (privileged or not isinstance(site_request, dict)
                    or site_request.get("action") not in {"get", "picked", "save"}
                    or not isinstance(site_request.get("request_id"), str)
                    or not 1 <= len(site_request["request_id"]) <= 128
                    or not _site_settings_project(base, site_request.get("project_uid"))):
                raise ValueError("현재 선택한 프로젝트에서 등록 폴더 설정을 다시 여세요.")
            self._hmb_live_site_request = copy.deepcopy(site_request)
        base = self._canonical_workspace_edit(base, workspace_edit)
        if base.get("image_bash_workspace_request"):
            command = _normalize_image_bash_workspace_request(base["image_bash_workspace_request"])
            workspace = base["image_bash_workspace"]
            if not workspace or command["workspace_id"] != workspace["workspace_id"] or command["expected_revision"] != workspace["revision"]:
                raise ValueError("Image Bash 추가 요청의 작업 공간이 변경되었습니다.")
        base[UI_EDIT_REVISION_KEY] = raw.get(UI_EDIT_REVISION_KEY)
        order = {uid: index + 1 for index, uid in enumerate(selected)}
        base["assets"] = [dict(item, selected=_clean(item.get("source_uid")) in order,
                               selection_order=order.get(_clean(item.get("source_uid")), 0))
                          for item in base.get("assets", [])]
        return base

    def _rebase_compact_edit_after_catalog_publications(
        self, request: Dict[str, Any], base: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Follow a bounded contiguous chain of accepted scanned catalogs."""
        history = getattr(self, "_hmb_catalog_publication_history", ())
        identity = request["catalog_identity"]
        canonical = {field: base.get(field) for field in IMAGE_ASSET_EDIT_CATALOG_FIELDS}
        for index in reversed(range(len(history))):
            origin = _parse_mapping(history[index][0])
            if identity != {field: origin.get(field) for field in IMAGE_ASSET_EDIT_CATALOG_FIELDS}:
                continue
            expected = identity
            # Compare every boundary to the catalog the user actually saw.
            # A later scan cannot hide an intervening author or source change,
            # even if the current catalog has returned to the original values.
            for offset, (prior_json, published_json) in enumerate(history[index:]):
                prior = _parse_mapping(prior_json) if offset else origin
                if expected != {field: prior.get(field) for field in IMAGE_ASSET_EDIT_CATALOG_FIELDS}:
                    return request
                if offset and self._rebase_compact_edit_after_catalog_completion(request, origin, prior) is request:
                    return request
                published = _parse_mapping(published_json)
                checked = self._rebase_compact_edit_after_catalog_completion(request, origin, published)
                if checked is request or checked["catalog_identity"]["scan_revision"] <= expected["scan_revision"]:
                    return request
                expected = checked["catalog_identity"]
            if expected == canonical:
                return self._rebase_compact_edit_after_catalog_completion(request, origin, base)
            return request
        return request

    @staticmethod
    def _rebase_compact_edit_after_catalog_completion(
        request: Dict[str, Any], before: Dict[str, Any], after: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Keep in-flight selection/presentation edits across a same-project refresh."""
        identity = request.get("catalog_identity")
        expected = {field: before.get(field) for field in IMAGE_ASSET_EDIT_CATALOG_FIELDS}
        updates = {field: after.get(field) for field in IMAGE_ASSET_EDIT_CATALOG_FIELDS}
        if (not isinstance(identity, dict) or type(identity.get("scan_revision")) is not int
                or type(updates["scan_revision"]) is not int or identity != expected
                or updates["scan_revision"] <= identity["scan_revision"]):
            return request
        if any(before.get(field) != after.get(field) for field in (
            "catalog_root", "project_root", "project_id", "project_uid", "project_cache_uid",
            UI_EDIT_REVISION_KEY, "image_bash_workspace",
        )):
            return request
        previous_routing, current_routing = before.get("shot_routing"), after.get("shot_routing")
        derived_facts = {"media_count", "metadata_sha256", "media_sha256"}

        def authored_row(row: Dict[str, Any]) -> Dict[str, Any]:
            return {key: value for key, value in row.items() if key not in derived_facts}

        def authored_routing(routing: Dict[str, Any]) -> Dict[str, Any]:
            return {**{key: value for key, value in routing.items() if key not in {"generation", "shots"}},
                    "shots": [authored_row(row) for row in routing["shots"]]}

        # A normal terminal scan can publish fresh hashes and readiness counts
        # without changing Shot ownership, ordering, author revisions or members.
        if (not isinstance(previous_routing, dict) or not isinstance(current_routing, dict)
                or not all(isinstance(route.get("shots"), list) and all(isinstance(row, dict) for row in route["shots"])
                           for route in (previous_routing, current_routing))
                or authored_routing(previous_routing) != authored_routing(current_routing)):
            return request
        edits = request.get("edits")
        if not isinstance(edits, dict) or any(edits.get(field) for field in (
            "thumbnail_request", "asset_registration_request", "asset_cleanup_request",
            "disconnect_import_uid", "shot_hierarchy_request", "image_bash_workspace_request", "site_settings_request",
            IMAGE_BASH_WORKSPACE_EDIT_KEY,
        )):
            return request
        selected = request.get("selected_source_uids")
        if not isinstance(selected, list) or any(not isinstance(uid, str) or not uid for uid in selected):
            return request
        checked_uids = set(selected) | {_clean(asset.get("source_uid")) for asset in before.get("assets", []) if asset.get("selected")}
        source_fields = ("asset_library_id", "asset_project_uid", "source_kind", "import_source_uid", "path",
                         "media_signature", "registered", "registration_revision")
        source_identities = [{asset["source_uid"]: tuple(asset.get(field) for field in source_fields)
                              for asset in state.get("assets", []) if asset.get("source_uid") in checked_uids}
                             for state in (before, after)]
        if source_identities[0].keys() != checked_uids or source_identities[0] != source_identities[1]:
            return request
        proposed_routing = edits.get("shot_routing")
        if isinstance(proposed_routing, dict) and isinstance(proposed_routing.get("shots"), list):
            # Keep verified facts for any unchanged Shot row. Changed rows are
            # still validated and resolved by the existing admission path.
            live_rows = {row["shot_uuid"]: row for row in current_routing["shots"]}
            next_rows = [dict(live) if isinstance(row, dict) and isinstance(row.get("shot_uuid"), str)
                         and (live := live_rows.get(row["shot_uuid"])) is not None
                         and authored_row(live) == authored_row(row) else row for row in proposed_routing["shots"]]
            edits = dict(edits, shot_routing=dict(proposed_routing, shots=next_rows))
            if (all(isinstance(row, dict) for row in next_rows)
                    and authored_routing(edits["shot_routing"]) == authored_routing(current_routing)):
                edits["shot_routing"] = copy.deepcopy(current_routing)
        return dict(request, edits=edits, catalog_identity=updates, scan_revision=updates["scan_revision"])

    def _prepare_shot_hierarchy_edit(self, raw: Dict[str, Any], request: Any) -> Dict[str, Any]:
        base = dict(_parse_mapping(getattr(self, "_hmb_last_accepted_widget_state", "")))
        if not base or base.get("schema") != STATE_SCHEMA or self._widget_state_is_stale(raw):
            raise ValueError("샷 라이브러리를 새로 확인한 뒤 다시 구성하세요.")
        if not isinstance(request, dict) or request.get("version") != 1 or request.get("removed_member_ids"):
            raise ValueError("샷 삭제는 최신 샷 관리기에서 확인하세요.")
        prepared = _hmb_shot_routing.apply_shot_hierarchy_edit(base, request)
        edited = prepared.get("shot_hierarchy", {})
        if any(row.get("origin") == "cgt" for row in edited.get("members", [])):
            # Renaming a locally authored member does not change a CGT
            # selection. Allow that narrow transaction without contacting CGT;
            # all authenticated rows, grouping, scope and native identities
            # must remain byte-for-byte equivalent to accepted authority.
            prior = base.get("shot_hierarchy", {})
            old_rows, new_rows = prior.get("members", []), edited.get("members", [])
            ignored = {"revision", "members"}
            manual_name_only = bool(prior) and len(old_rows) == len(new_rows) and (
                {key: value for key, value in prior.items() if key not in ignored}
                == {key: value for key, value in edited.items() if key not in ignored})
            name_changed = False
            for old, new in zip(old_rows, new_rows):
                if old.get("origin") == new.get("origin") == "manual":
                    names = {"source_name", "canonical_name"}
                    manual_name_only = manual_name_only and (
                        {key: value for key, value in old.items() if key not in names}
                        == {key: value for key, value in new.items() if key not in names})
                    name_changed = name_changed or any(old.get(key) != new.get(key) for key in names)
                elif old != new:
                    manual_name_only = False
            if not manual_name_only or not name_changed:
                raise ValueError("CGT 샷은 본인 작업을 다시 검증한 뒤 확정해야 합니다.")
        prepared[UI_EDIT_REVISION_KEY] = raw.get(UI_EDIT_REVISION_KEY, base.get(UI_EDIT_REVISION_KEY, 0))
        lease = self._workspace_assignment()
        if lease is not None:
            lease["shot_hierarchy_edit"] = True
        return prepared

    def _accept_normalized_widget_state_baseline(
        self,
        normalized_state: Dict[str, Any],
        serialized: str = "",
        *,
        publish_if_changed: bool = False,
        initial_assignment: Dict[str, Any] | None = None,
    ) -> str | None:
        normalized_state[WIDGET_RUNTIME_LEASE_KEY] = self._hmb_widget_runtime_lease
        # For a new publication we can establish the wire's lease here.
        # Other callers may supply a different JSON projection, which must
        # still be decoded and checked independently below.
        generated = ""
        if publish_if_changed or initial_assignment is not None:
            if serialized:
                raise ValueError("A supplied catalog cannot also request a fresh widget publication.")
            generated = _json_text(normalized_state)
            generated_revision = _non_negative_int(normalized_state.get("thumbnail_revision"))
            if (publish_if_changed and generated == getattr(self, "_hmb_last_accepted_widget_state", None)
                    and generated == _get_parameter_raw(self, WIDGET_STATE_PARAMETER)):
                return None
            if initial_assignment is not None:
                # The SDK normally echoes this same string by identity. Keep
                # it until the request ends, before any callback can reenter,
                # and only sort/hash the normalized catalog on a second check.
                initial_assignment.setdefault("pending_normalized_wires", []).append(generated)
        routing = normalized_state["shot_routing"]
        shots = routing["shots"]
        history = {row["shot_uuid"]: row["image_link_notices"] for row in shots if "image_link_notices" in row}
        channel_uuid = routing["channel_uuid"]
        previous_history = getattr(self, "_hmb_shot_link_notice_baseline", None)
        self._hmb_shot_link_notice_baseline = (channel_uuid, history)
        previous_notices = previous_history[1] if previous_history and previous_history[0] == channel_uuid else {}
        changed = {row["shot_uuid"] for row in shots
                   if history.get(row["shot_uuid"]) != previous_notices.get(row["shot_uuid"])}
        if changed:
            pending = getattr(self, "_hmb_pending_shot_link_notice_changes", None)
            if pending and pending[0] == channel_uuid:
                changed.update(pending[1])
            self._hmb_pending_shot_link_notice_changes = (channel_uuid, frozenset(changed))
        sound_roster = (normalized_state["project_root"], normalized_state.get("project_uid"),
                        normalized_state.get("project_id"), normalized_state.get("project_cache_uid"),
                        routing["publisher_instance_uuid"], routing["channel_uuid"], routing["active_shot_uuid"],
                        tuple((row["shot_uuid"], row["number"], row["name"]) for row in shots))
        image_order = tuple(tuple(row["selected_source_uids"]) for row in shots)
        previous = getattr(self, "_hmb_sound_edit_projection", None)
        if previous is not None and any(previous[0][i] != sound_roster[i] for i in (0, 2, 4, 5)):
            self._forget_cgt_path_restore()
        if previous != (sound_roster, image_order):
            self._hmb_sound_unchanged_image_request_id = None
            if previous is not None and previous[0] == sound_roster and not (
                    self._hmb_state_syncing or getattr(self, "_hmb_restoring_widget_state", False)):
                try:
                    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
                    from griptape_nodes.retained_mode.managers.event_manager import current_request_id, current_request_type
                    if current_request_type() is SetParameterValueRequest:
                        self._hmb_sound_unchanged_image_request_id = current_request_id()
                except ImportError:
                    pass
            self._hmb_sound_edit_projection = (sound_roster, image_order)
        if serialized:
            parsed = _parse_mapping(serialized)
            if parsed.get(WIDGET_RUNTIME_LEASE_KEY) != self._hmb_widget_runtime_lease:
                parsed = normalized_state
                serialized = _json_text(normalized_state)
        # A detached scalar search projection owns index invalidation. Selection
        # and thumbnail edits do not rebuild it; same-count metadata edits do.
        projection = tuple(tuple(_clean(asset.get(key)) for key in IMAGE_ASSET_CATALOG_SEARCH_FIELDS)
                           for asset in normalized_state.get("assets", []))
        if projection != getattr(self, "_hmb_catalog_search_projection", None):
            self._hmb_catalog_search_projection = projection
            self._hmb_catalog_search_catalog_revision = (
                getattr(self, "_hmb_catalog_search_catalog_revision", 0) + 1)
            self._hmb_catalog_folder_counts = _catalog_project_folder_counts(normalized_state.get("assets", []))
        # Owner-local accepted read view; never authority supplied by a page.
        self._hmb_catalog_search_authority = normalized_state
        self._hmb_catalog_search_assets = {
            _clean(asset.get("asset_library_id")): asset for asset in normalized_state.get("assets", [])}
        self._hmb_catalog_search_selected = tuple(
            asset for asset in normalized_state.get("assets", []) if asset.get("selected"))
        if getattr(self, "_hmb_source_checks", None) or getattr(self, "_hmb_last_shot_status", None):
            self._publish_source_status_if_changed(normalized_state, committed=True)
        accepted = serialized or generated or _json_text(normalized_state)
        self._hmb_last_accepted_widget_state = accepted
        self._hmb_durable_shot_generation = (
            self._hmb_last_accepted_widget_state,
            normalized_state["shot_routing"]["generation"],
        )
        workspace = normalized_state.get("image_bash_workspace", {})
        routing = normalized_state["shot_routing"]
        self._hmb_image_bash_catalog_baseline = (self._hmb_last_accepted_widget_state,
            {"schema": "hmb-image-bash-workspace-catalog-v1", "source_node": self.name,
             "channel_uuid": routing["channel_uuid"], "publisher_instance_uuid": routing["publisher_instance_uuid"],
             "workspaces": ([{"workspace_id": workspace["workspace_id"], "name": "HMBImageBash",
                 "revision": workspace["revision"], "count": len(workspace["instances"])}] if workspace else [])})
        self._hmb_shot_subscription_baseline = (
            self._hmb_last_accepted_widget_state,
            self._hmb_shot_subscription_value(normalized_state["shot_routing"]),
        )
        self._hmb_last_accepted_widget_revisions = (
            _non_negative_int(normalized_state.get("scan_revision")),
            _non_negative_int(normalized_state.get(UI_EDIT_REVISION_KEY)),
        )
        revision = _non_negative_int(normalized_state.get("thumbnail_revision"))
        self._hmb_last_accepted_thumbnail_revision = revision
        # The exact wire was decoded for its lease above. Record its
        # actual clock even if a caller supplied a different projection.
        wire_revision = (_non_negative_int(parsed.get("thumbnail_revision")) if serialized
                         else generated_revision if generated else revision)
        self._hmb_catalog_read_baseline = (accepted, normalized_state, wire_revision)
        return accepted

    @staticmethod
    def _rebase_fresh_project_selection(
        value: Any, previous: Dict[str, Any], latest: Dict[str, Any],
    ) -> Dict[str, Any] | None:
        """Carry only a fresh selection intent across an older scan completion."""
        raw = _parse_mapping(value)
        revision = raw.get(UI_EDIT_REVISION_KEY)
        target = _clean(raw.get("project_root")).replace("\\", "/")
        catalog = _project_root_text(raw.get("catalog_root")).replace("\\", "/").casefold()
        if (raw.get("schema") != STATE_SCHEMA or not target
                or _non_negative_int(raw.get("scan_revision")) != _non_negative_int(previous.get("scan_revision"))
                or _non_negative_int(latest.get("scan_revision")) <= _non_negative_int(previous.get("scan_revision"))
                or not isinstance(revision, int) or isinstance(revision, bool)
                or not 0 <= revision <= MAX_UI_EDIT_REVISION
                or revision <= max(_non_negative_int(previous.get(UI_EDIT_REVISION_KEY)),
                                   _non_negative_int(latest.get(UI_EDIT_REVISION_KEY)))
                or target.casefold() == _clean(previous.get("project_root")).replace("\\", "/").casefold()
                or any(_clean(raw.get(key)) for key in ("project_id", "project_uid", "project_cache_uid"))
                or not catalog or any(catalog != _project_root_text(state.get("catalog_root")).replace("\\", "/").casefold()
                                      for state in (previous, latest))):
            return None
        selected = next((row for row in latest.get("projects", [])
                         if _clean(row.get("path")).replace("\\", "/").casefold() == target.casefold()), None)
        if selected is None or _clean(latest.get("error")):
            return None
        rebased = dict(latest)
        rebased.update(project_root=selected["path"], project_id="", project_uid="", project_cache_uid="",
                       folder_signature="", selected_folder_path="", expanded_folders=["$root", "$default"],
                       selected_main_type="", selected_sub_type="", selected_source_view="project")
        rebased[UI_EDIT_REVISION_KEY] = revision
        return rebased

    def _take_pending_project_selection(self, value: Any, previous: Dict[str, Any]) -> Dict[str, Any] | None:
        """Retire a pure ready scan without emitting its old selection first."""
        if (bool(getattr(self, "_hmb_catalog_completion_active", False))
                or getattr(self, "_hmb_scan_pending_result", None) is None):
            return None
        with self._hmb_scan_lock:
            pending = self._hmb_scan_pending_result
            if pending is None or not self._scan_owner_is_current():
                return None
            generation, key, _request_id, payload = pending
            if (generation != self._hmb_scan_generation or key != self._hmb_scan_pending_key
                    or payload.get("result_merger") is not None or payload.get("on_published") is not None
                    or payload.get("media_by_uid") or getattr(self, "_hmb_import_media_by_uid", {})):
                return None  # Mutations/import handoffs keep their normal completion callbacks.
            latest = _merge_async_scan_result_with_live_state(payload.get("state"), payload.get("scan_base"), self._current_state())
            rebased = HMBImageAssetLibrary._rebase_fresh_project_selection(value, previous, latest)
            if rebased is None:
                return None
            self._hmb_scan_generation += 1  # Invalidate the already queued completion callback too.
            self._hmb_scan_pending_result = None
            self._hmb_scan_pending_key = ""
            self._hmb_scan_thread = None
            if key == getattr(self, "_hmb_fresh_registration_scan_key", ""):
                self._hmb_fresh_registration_scan_key = ""
                self._hmb_hydration_adopted = True
            return rebased

    def _widget_state_is_stale(self, value: Any) -> bool:
        incoming = self._widget_revision_pair(value)
        if (
            incoming is None
            or self._hmb_last_accepted_widget_state is None
        ):
            return False
        accepted_scan, accepted_ui = self._hmb_last_accepted_widget_revisions
        incoming_scan, incoming_ui = incoming
        if incoming_scan != accepted_scan:
            return incoming_scan < accepted_scan
        if incoming_ui != accepted_ui:
            return incoming_ui < accepted_ui
        raw = _parse_mapping(value)
        return _non_negative_int(raw.get("thumbnail_revision")) < max(
            0,
            _non_negative_int(
                getattr(self, "_hmb_last_accepted_thumbnail_revision", 0)
            ),
        )

    def _preserve_newer_thumbnail_baseline(self, value: Any) -> Dict[str, Any]:
        """Keep a completed thumbnail when a newer UI edit carries an old echo."""

        raw = dict(_parse_mapping(value))
        incoming_thumbnail_revision = _non_negative_int(raw.get("thumbnail_revision"))
        # Most echoes already include the current revision. Only a stale
        # thumbnail needs the detached full catalog below for merging.
        committed = getattr(self, "_hmb_catalog_read_baseline", None)
        if (committed and committed[0] is self._hmb_last_accepted_widget_state
                and committed[2] is not None and incoming_thumbnail_revision >= committed[2]):
            return raw
        cached_raw = _parse_mapping(self._hmb_last_accepted_widget_state)
        if not raw or not cached_raw:
            return raw
        cached_thumbnail_revision = _non_negative_int(
            cached_raw.get("thumbnail_revision")
        )
        if (
            incoming_thumbnail_revision >= cached_thumbnail_revision
            or _non_negative_int(raw.get("scan_revision"))
            != _non_negative_int(cached_raw.get("scan_revision"))
            or _clean(raw.get("project_uid")) != _clean(cached_raw.get("project_uid"))
            or _clean(raw.get("project_cache_uid"))
            != _clean(cached_raw.get("project_cache_uid"))
            or _clean(raw.get("manifest_signature"))
            != _clean(cached_raw.get("manifest_signature"))
        ):
            return raw
        cached_assets = {
            _clean(asset.get("asset_library_id")): asset
            for asset in cached_raw.get("assets", [])
            if isinstance(asset, dict) and _clean(asset.get("asset_library_id"))
        }
        merged_assets: List[Any] = []
        for raw_asset in raw.get("assets", []):
            if not isinstance(raw_asset, dict):
                merged_assets.append(raw_asset)
                continue
            asset = dict(raw_asset)
            cached_asset = cached_assets.get(_clean(asset.get("asset_library_id")))
            if (
                cached_asset is not None
                and _clean(asset.get("media_signature"))
                and _clean(asset.get("media_signature"))
                == _clean(cached_asset.get("media_signature"))
                and _clean(cached_asset.get("thumbnail_url"))
            ):
                asset["thumbnail_url"] = _clean(cached_asset.get("thumbnail_url"))
            merged_assets.append(asset)
        raw["assets"] = merged_assets
        raw["thumbnail_revision"] = cached_thumbnail_revision
        raw["thumbnail_result"] = cached_raw.get("thumbnail_result", {})
        raw["thumbnail_busy"] = bool(cached_raw.get("thumbnail_busy", False))
        return raw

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
                parent_setter(WIDGET_STATE_PARAMETER, cached)
            else:
                parent_setter(
                    WIDGET_STATE_PARAMETER,
                    cached,
                    initial_setup=False,
                    emit_change=False,
                    skip_before_value_set=True,
                )
        finally:
            self._hmb_restoring_widget_state = False

    def _replace_import_media(self, media_by_uid: Dict[str, Any] | None) -> None:
        """Install one authoritative import snapshot and retire stale resolutions."""
        normalized_media = (
            dict(media_by_uid) if isinstance(media_by_uid, dict) else {}
        )
        identity = _import_media_map_identity(normalized_media)
        if identity != getattr(self, "_hmb_import_media_identity", ""):
            self._hmb_import_revision = (
                _non_negative_int(getattr(self, "_hmb_import_revision", 0)) + 1
            )
            cache = getattr(self, "_hmb_resolution_cache", None)
            if isinstance(cache, OrderedDict):
                cache.clear()
            self._hmb_resolution_cache_identity = ""
            # Keep the last pair staged until its replacement is complete, but
            # never treat it as current after IMAGE_IMPORT_IN changed.
            self._hmb_last_output_fingerprint = ""
            self._hmb_import_media_identity = identity
        self._hmb_import_media_by_uid = normalized_media

    def _resolution_cache_for_state(self, state: Dict[str, Any]) -> OrderedDict:
        cache = getattr(self, "_hmb_resolution_cache", None)
        if not isinstance(cache, OrderedDict):
            cache = OrderedDict()
            self._hmb_resolution_cache = cache
        identity = _resolution_cache_state_identity(state)
        if identity != getattr(self, "_hmb_resolution_cache_identity", ""):
            cache.clear()
            self._hmb_resolution_cache_identity = identity
        return cache

    def _consume_selection_resolution(self, *, publish: bool = False) -> bool:
        work = getattr(self, "_hmb_selection_resolution_work", None)
        if not isinstance(work, dict):
            return False
        with work["lock"]:
            ready = work.get("ready")
            # A snapshot reader may warm the cache before the queued host
            # callback runs. Only that publishing callback may consume its
            # notification; otherwise the ready Prompt/Agent wake is lost.
            if publish:
                work["ready"] = None
        if ready is None or not self._scan_owner_is_current():
            return False
        identity, epoch, entries = ready
        # Cache warming only reads the identity. A publisher still needs
        # the detached live document, including transient work notices.
        live = self._selected_routing_state(for_publication=True) if publish else _catalog_read_view(self)
        if (identity != _resolution_cache_state_identity(live)
            or epoch != work["epoch"]):
            return False
        cache = self._resolution_cache_for_state(live)
        for key, entry in entries.items():
            _resolution_cache_put(cache, key, entry)
        if publish and (not live.get("scan_busy") or
                        _clean(getattr(self, "_hmb_scan_pending_key", "")).startswith("refresh:")):
            # Only the current selection owns publication. A late completion
            # can warm its exact project cache, never restore a previous click.
            # Refresh keeps the same project and can outlive many edits. Its
            # folder scan must not swallow the verified Shot's readiness wake.
            self._sync_output(live, normalized=True, selection_ready=True)
            self._reconcile_hmb_shot_routing(
                _shot_routing_catalog_identity(live, normalized=True)
            )
        return True

    def _defer_project_selection_resolution(self, state: Dict[str, Any]) -> bool:
        """Keep first-selection UNC verification off the retained event loop."""
        self._consume_selection_resolution()
        cache = self._resolution_cache_for_state(state)
        revision = _non_negative_int(getattr(self, "_hmb_import_revision", 0))
        # Explicit Bash Retry may also need to revisit an imported UNC file.
        # Only those scoped keys join the existing bounded worker; ordinary
        # imports keep their established resolution/publication behavior.
        retry_keys = getattr(self, "_hmb_image_bash_retry_cache_keys", set())
        if not isinstance(retry_keys, set):
            retry_keys = set()
        # Workspace-only project sources need the same asynchronous share
        # verification as Shot selections. Resolve the two independently so
        # each selection retains its own 50-image limit.
        selections = [state]
        if state.get("image_bash_workspace"):
            selections.append(_image_bash_selection_state(state))
        missing = set()
        pending_rows = []
        edit_revision = _non_negative_int(state.get(UI_EDIT_REVISION_KEY))
        for selection in selections:
            rows = []
            for asset in selection.get("assets", []):
                if not asset.get("selected"):
                    continue
                cache_key = _asset_resolution_cache_key(asset, state, revision)
                if cache_key in missing or _resolution_cache_get(cache, cache_key, edit_revision) is not None:
                    continue
                if _clean(asset.get("source_kind")).casefold() == "project" or cache_key in retry_keys:
                    rows.append(asset)
                    missing.add(cache_key)
            if rows:
                pending_rows.append((selection, rows))
        if not missing:
            return False
        loop = None
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            pass
        if loop is None:
            try:
                from griptape_nodes.retained_mode.engine import has_current_engine
                from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

                if has_current_engine():
                    loop = GriptapeNodes.EventManager().event_loop
            except ImportError:
                pass
        if loop is None or not loop.is_running() or loop.is_closed():
            # Synchronous legacy hosts and process(force=True) retain their
            # existing verification contract; never construct an Engine here.
            return False
        work = getattr(self, "_hmb_selection_resolution_work", None)
        if not isinstance(work, dict):
            work = {"lock": threading.RLock(), "active": False,
                    "key": "", "queued": None, "ready": None, "epoch": 0}
            self._hmb_selection_resolution_work = work
        identity = _resolution_cache_state_identity(state)
        key = _sha256_canonical([identity, sorted(missing), work["epoch"]])
        with work["lock"]:
            if key == work["key"]:
                work["queued"] = None
                return True
            if work["queued"] and work["queued"][0] == key:
                return True
            # The worker reads these scalar catalog fields and its own rows.
            # Copying every unselected card also copied the full thumbnail
            # catalog on the UI thread each time a new image was clicked.
            snapshots = [{**selection, "assets": copy.deepcopy(rows)} for selection, rows in pending_rows]
            task = (key, identity, work["epoch"], snapshots,
                    dict(getattr(self, "_hmb_import_media_by_uid", {}) or {}), revision)
            if work["active"]:
                # Bound a stalled share to one worker and retain only the
                # newest pending selection instead of spawning on every click.
                work["queued"] = task
                return True
            work["active"] = True
            work["key"] = key
        node_ref = weakref.ref(self)
        host_context = contextvars.copy_context()

        def publish_ready() -> None:
            owner = node_ref()
            if owner is not None:
                owner._consume_selection_resolution(publish=True)

        def worker() -> None:
            current_task = task
            previous_scope = None
            verified_entries = OrderedDict()
            try:
                while current_task is not None:
                    _, project_identity, epoch, snapshots, imports, import_revision = current_task
                    # A newer click can be queued before the host receives the
                    # previous result. Reuse those exact file checks within
                    # the same catalog, without mutating a published snapshot.
                    scope = (project_identity, epoch, import_revision)
                    resolved_cache = verified_entries.copy() if scope == previous_scope else OrderedDict()
                    try:
                        pending_registration = False
                        for snapshot in snapshots:
                            selection = _resolve_selected_assets(
                                snapshot, imports, resolution_cache=resolved_cache,
                                import_revision=import_revision, normalized=True, wait_for_catalog=True,
                            )
                            pending_registration |= any(row["reason"] == "project_catalog_preparing"
                                                        for row in selection["unresolved"])
                    except Exception as exc:
                        # A failed task must release its slot and still drain a
                        # newer queued selection. Never publish a partial cache.
                        _diagnostic_exception("Selected project image verification failed", exc)
                    else:
                        with work["lock"]:
                            if not pending_registration and epoch == work["epoch"]:
                                previous_scope, verified_entries = scope, resolved_cache
                                work["ready"] = (project_identity, epoch, resolved_cache)
                        try:
                            # No ready result exists while the registry is
                            # pending. The next catalog publication or edit
                            # retries; self-notification here starts a loop.
                            if not pending_registration:
                                loop.call_soon_threadsafe(host_context.copy().run, publish_ready)
                        except RuntimeError:
                            # A retained callback will consume the ready cache if
                            # the host loop stopped between lookup and handoff.
                            pass
                    with work["lock"]:
                        current_task = work["queued"]
                        work["queued"] = None
                        work["key"] = current_task[0] if current_task else ""
                        if current_task is None:
                            work["active"] = False
                            return
            finally:
                with work["lock"]:
                    if current_task is not None and work["key"] == current_task[0]:
                        work["active"] = False
                        work["key"] = ""

        thread = threading.Thread(target=worker, name="HMBImageAssetSelection", daemon=True)
        try:
            thread.start()
        except Exception:
            with work["lock"]:
                work["active"] = False
                work["key"] = ""
            raise
        return True

    def _sync_image_bash_output(self, state: Dict[str, Any], *, force: bool = False,
                                pending: bool = False) -> None:
        workspace = state["image_bash_workspace"]
        if workspace:
            wanted = {row["source_uid"] for row in workspace["instances"]}
            scoped = dict(state, assets=[dict(row, selected=row["source_uid"] in wanted)
                                        for row in state["assets"]])
            # scan_revision also advances for unrelated imported images. Keep
            # the previous usable context while only those rows are changing;
            # workspace/project/source facts still invalidate immediately.
            semantic = _sha256_canonical([workspace, _project_output_fingerprint(
                dict(scoped, scan_revision=0), getattr(self, "_hmb_import_media_by_uid", {}),
                getattr(self, "_hmb_import_revision", 0)),
                [(row["source_uid"], row.get("media_signature")) for row in state["assets"] if row["source_uid"] in wanted]])
            fingerprint = _sha256_canonical([workspace, _project_output_fingerprint(scoped,
                getattr(self, "_hmb_import_media_by_uid", {}), getattr(self, "_hmb_import_revision", 0)),
                [(row["source_uid"], row.get("media_signature")) for row in state["assets"] if row["source_uid"] in wanted]])
        else:
            semantic = "empty-workspace"
            fingerprint = "empty-workspace"
        pair = getattr(self, "_hmb_last_image_bash_pair", None)
        if pending and workspace:
            if (bool(getattr(self, "_hmb_unrelated_import_publication", False))
                    and semantic == getattr(self, "_hmb_last_image_bash_semantic", "")
                    and isinstance(pair, tuple) and pair[1].get("ready") is True):
                return
            # The saved scene is retained, but an old Apply cannot be mistaken
            # for the newly requested revision while the share is checked.
            previous = pair if isinstance(pair, tuple) else ([], {})
            same_workspace = previous[1].get("workspace_id") == workspace.get("workspace_id")
            pair = (previous[0] if same_workspace else [], {"schema": IMAGE_BASH_CONTEXT_SCHEMA,
                "workspace_id": workspace.get("workspace_id", ""), "revision": workspace.get("revision", 0),
                "ready": False, "records": copy.deepcopy(previous[1].get("records", [])) if same_workspace else [],
                "preparation_phase": "preparing", "requested_count": len(workspace["instances"]),
                "error": "Image Bash 이미지 원본을 확인하는 중입니다."})
        elif force or fingerprint != getattr(self, "_hmb_last_image_bash_fingerprint", "") or pair is None:
            pair = _build_image_bash_outputs(state, getattr(self, "_hmb_import_media_by_uid", {}),
                resolution_cache=self._resolution_cache_for_state(state),
                import_revision=getattr(self, "_hmb_import_revision", 0), force=force)
            if pair is None:
                # A temporarily missing share/image must not delete edited
                # layers. The new request still invalidates the last Apply:
                # hold its image bytes but mark this context non-runnable.
                self._hmb_last_image_bash_fingerprint = ""
                previous = getattr(self, "_hmb_last_image_bash_pair", None)
                previous = previous if isinstance(previous, tuple) else ([], {})
                same_workspace = previous[1].get("workspace_id") == workspace.get("workspace_id")
                pair = (previous[0] if same_workspace else [], {"schema": IMAGE_BASH_CONTEXT_SCHEMA,
                    "workspace_id": workspace.get("workspace_id", ""), "revision": workspace.get("revision", 0),
                    "ready": False, "records": copy.deepcopy(previous[1].get("records", [])) if same_workspace else [],
                    "preparation_phase": "error", "requested_count": len(workspace["instances"]),
                    "error": "Image Bash에서 선택한 이미지 원본을 확인할 수 없습니다. 원본 연결을 복구하세요."})
            else:
                self._hmb_last_image_bash_pair = pair
                self._hmb_last_image_bash_fingerprint = fingerprint
                self._hmb_last_image_bash_semantic = semantic
        outputs = ((IMAGE_BASH_IMAGES_OUTPUT_PARAMETER, pair[0]), (IMAGE_BASH_CONTEXT_OUTPUT_PARAMETER, pair[1]))
        changed = force or any(getattr(self, "parameter_output_values", {}).get(name) != value for name, value in outputs)
        if changed:
            generation = getattr(self, "_hmb_image_bash_output_generation", 0) + 1
            self._hmb_image_bash_output_generation = generation
            # Stage both siblings before either subscriber may read them.
            for name, value in outputs:
                set_output(self, name, value)
            self._hmb_image_bash_pending_notifications = {
                name: (generation, value) for name, value in outputs
            }
        pending = getattr(self, "_hmb_image_bash_pending_notifications", {})
        if not isinstance(pending, dict):
            return
        for name, item in list(pending.items()):
            if getattr(self, "_hmb_image_bash_pending_notifications", {}).get(name) is not item:
                continue
            _, value = item
            try:
                self.publish_update_to_parameter(name, value)
                if getattr(self, "_hmb_image_bash_pending_notifications", {}).get(name) is not item:
                    continue
                _propagate_image_output_to_connections(self, name, value, owner_pending=item,
                    pending_attribute="_hmb_image_bash_pending_notifications")
            except Exception as exc:
                _diagnostic_exception("Image Bash output notification deferred", exc)
            else:
                current = getattr(self, "_hmb_image_bash_pending_notifications", {})
                if current.get(name) is item:
                    current.pop(name, None)

    def _hmb_image_bash_catalog(self) -> Dict[str, Any]:
        """Media-free workspace discovery, separate from the five Shot rows."""
        flow_name, _ = _hmb_shot_routing._same_flow_nodes(self)
        if not flow_name or bool(getattr(self, "_hmb_node_deleted", False)):
            return {}
        baseline = getattr(self, "_hmb_image_bash_catalog_baseline", None)
        raw = _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
        if (isinstance(baseline, tuple) and len(baseline) == 2 and raw != baseline[0]
                and not getattr(self, "_hmb_hydration_adopted", False)):
            # A fresh SDK node's default JSON may differ from its normalized
            # authority in derived status fields. Adopt only exact semantic
            # equivalence; never rebase a hydrated or edited selection here.
            normalized = _normalize_state(raw)
            if normalized == getattr(self, "_hmb_catalog_search_authority", None):
                self._accept_normalized_widget_state_baseline(normalized, raw)
                baseline = self._hmb_image_bash_catalog_baseline
        if not isinstance(baseline, tuple) or len(baseline) != 2 or raw != baseline[0]:
            return {}
        return copy.deepcopy(baseline[1])

    def _hmb_image_bash_snapshot(self, workspace_id: str, cached_only: bool = True) -> tuple[Any, Dict[str, Any]]:
        """Read the exact current pair; a catalog/selector never resolves files."""
        catalog = self._hmb_image_bash_catalog()
        workspace = next((row for row in catalog.get("workspaces", []) if row["workspace_id"] == _uuid_text(workspace_id)), None)
        if workspace is None:
            raise ValueError("Image Bash 작업 공간이 변경되었습니다. 다시 선택하세요.")
        if not cached_only:
            self._sync_image_bash_output(self._current_state())
        generation = getattr(self, "_hmb_image_bash_output_generation", 0)
        values = getattr(self, "parameter_output_values", {})
        images, context = values.get(IMAGE_BASH_IMAGES_OUTPUT_PARAMETER), values.get(IMAGE_BASH_CONTEXT_OUTPUT_PARAMETER)
        if (not isinstance(images, list) or not isinstance(context, dict)
                or context.get("schema") != IMAGE_BASH_CONTEXT_SCHEMA
                or context.get("workspace_id") != workspace["workspace_id"]
                or context.get("revision") != workspace["revision"]
                or generation != getattr(self, "_hmb_image_bash_output_generation", 0)):
            raise _ImageAssetSelectionPreparing("Image Bash 이미지 작업 공간을 동기화하는 중입니다.")
        return list(images), copy.deepcopy(context)

    def _hmb_prepare_image_bash_workspace(self, target: Any) -> str:
        """Explicitly prepare one workspace for an already registered Bash node."""
        if not hasattr(self, "_hmb_image_bash_binding_lock"):
            self._hmb_image_bash_binding_lock = threading.RLock()
        with self._hmb_image_bash_binding_lock:
            flow, nodes = _hmb_shot_routing._same_flow_nodes(self)
            if not flow or type(target).__name__ != "HMBImageBash" or not any(n is target for n in nodes):
                raise ValueError("같은 워크플로의 Image Bash만 연결할 수 있습니다.")
            state = self._current_state()
            if _get_parameter_raw(self, WIDGET_STATE_PARAMETER) != getattr(self, "_hmb_last_accepted_widget_state", None):
                raise ValueError("이미지 라이브러리 변경을 적용 중입니다. 다시 시도하세요.")
            workspace = state.get("image_bash_workspace") or {}
            created = not bool(workspace)
            if created:
                workspace = {"workspace_id": str(uuid.uuid4()), "revision": 0, "instances": []}
                state["image_bash_workspace"] = workspace
                self._publish_state(state, preserve_outputs=True)
            try:
                self._hmb_bind_image_bash_workspace(target, workspace["workspace_id"])
            except Exception:
                if created:
                    try:
                        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
                        from griptape_nodes.retained_mode.events.connection_events import ListConnectionsForNodeRequest
                        result = GriptapeNodes.handle_request(ListConnectionsForNodeRequest(node_name=target.name, broadcast_result=False))
                        current = self._current_state()
                        if (result.succeeded() and not any(edge.source_node_name == self.name for edge in result.incoming_connections)
                                and current.get("image_bash_workspace") == workspace):
                            current["image_bash_workspace"] = {}
                            current["image_bash_active"] = False
                            self._publish_state(current, preserve_outputs=True)
                    except Exception as exc:
                        _diagnostic_exception("Image Bash preparation rollback requires review", exc)
                raise
            return workspace["workspace_id"]

    def _hmb_retry_image_bash_inputs(self, target: Any, workspace_id: str) -> Dict[str, Any]:
        """Revalidate only the bound Bash sources, without running either node.

        A missing-file result may remain cached after the file/share recovers.
        Retry must expire that workspace's resolution facts, not clear Shot
        selections, edited layers, Apply receipts or unrelated project caches.
        """
        if not hasattr(self, "_hmb_image_bash_binding_lock"):
            self._hmb_image_bash_binding_lock = threading.RLock()
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        from griptape_nodes.retained_mode.events.connection_events import ListConnectionsForNodeRequest
        with self._hmb_image_bash_binding_lock:
            identity, state, _ = self._image_bash_binding_state(target, workspace_id)
            metadata = getattr(target, "metadata", {})
            if (metadata.get("hmb_image_bash_workspace_id") != identity[1]
                    or metadata.get("hmb_image_bash_channel_uuid") != identity[3]):
                raise ValueError("Image Bash 연결이 변경되었습니다. 현재 작업 공간을 다시 선택하세요.")
            found = GriptapeNodes.handle_request(ListConnectionsForNodeRequest(node_name=target.name, broadcast_result=False))
            self._image_bash_binding_state(target, workspace_id, identity)
            ports = {(IMAGE_BASH_IMAGES_OUTPUT_PARAMETER, "input_images"),
                     (IMAGE_BASH_CONTEXT_OUTPUT_PARAMETER, "image_bash_context")}
            edges = [edge for edge in getattr(found, "incoming_connections", [])
                     if edge.target_parameter_name in {"input_images", "image_bash_context"}]
            if (not found.succeeded() or len(edges) != 2
                    or {(edge.source_node_name, edge.source_parameter_name, edge.target_parameter_name)
                        for edge in edges} != {(self.name, output, parameter) for output, parameter in ports}):
                raise ValueError("현재 ImageAsset와 Image Bash의 두 입력 연결을 확인하세요.")
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = getattr(GriptapeNodes.EventManager(), "event_loop", None)
            if loop is None or not loop.is_running() or loop.is_closed():
                raise ValueError("이미지 확인을 예약할 호스트 이벤트 루프가 준비되지 않았습니다. 워크플로가 열린 뒤 다시 시도하세요.")
            # Consume an already finished worker before expiring these keys;
            # otherwise its staged negative cache could undo this explicit retry.
            self._consume_selection_resolution()
            cache = self._resolution_cache_for_state(state)
            revision = _non_negative_int(getattr(self, "_hmb_import_revision", 0))
            wanted = {row["source_uid"] for row in state["image_bash_workspace"]["instances"]}
            retry_keys = set()
            for asset in state.get("assets", []):
                if asset.get("source_uid") in wanted:
                    cache_key = _asset_resolution_cache_key(asset, state, revision)
                    retry_keys.add(cache_key)
                    cache.pop(cache_key, None)
            self._hmb_image_bash_retry_cache_keys = retry_keys
            self._hmb_last_image_bash_fingerprint = ""
            # The existing verifier bounds work to one active worker and the
            # latest queued request. No forced/synchronous scan is introduced.
            self._sync_output(state, normalized=True)
            context = self.parameter_output_values.get(IMAGE_BASH_CONTEXT_OUTPUT_PARAMETER, {})
            return {key: copy.deepcopy(context.get(key)) for key in
                    ("workspace_id", "revision", "ready", "preparation_phase", "requested_count")}

    def _image_bash_binding_state(self, target: Any, workspace_id: str, expected: Any = None) -> tuple[Any, ...]:
        for node in (self, target):
            resolution = getattr(node, "state", None)
            if (bool(getattr(node, "lock", False)) or bool(getattr(node, "_hmb_node_deleted", False))
                    or _clean(getattr(resolution, "value", resolution)).casefold() == "resolving"
                    or _clean(getattr(resolution, "name", "")).casefold() == "resolving"):
                raise ValueError("ImageAsset와 Image Bash의 실행을 마치고 편집 잠금을 해제하세요.")
        flow_name, nodes = _hmb_shot_routing._same_flow_nodes(self)
        if (not flow_name or type(target).__name__ != "HMBImageBash"
                or not any(node is target for node in nodes)):
            raise ValueError("같은 워크플로에 등록된 Image Bash만 연결할 수 있습니다.")
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        manager = GriptapeNodes.NodeManager()
        if (manager.get_node_by_name(target.name) is not target
                or manager.get_node_parent_flow_by_name(target.name) != flow_name):
            raise ValueError("Image Bash 노드가 교체되었습니다. 다시 선택하세요.")
        state = getattr(self, "_hmb_catalog_search_authority", None)
        if (not isinstance(state, dict) or _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
                != getattr(self, "_hmb_last_accepted_widget_state", None)):
            raise ValueError("ImageAsset 변경을 적용하는 중입니다. 다시 연결하세요.")
        workspace, routing = state["image_bash_workspace"], state["shot_routing"]
        if not workspace or _uuid_text(workspace_id) != workspace["workspace_id"]:
            raise ValueError("Image Bash 작업 공간이 변경되었습니다. 다시 선택하세요.")
        identity = (flow_name, workspace["workspace_id"], workspace["revision"], routing["channel_uuid"], routing["publisher_instance_uuid"])
        if expected is not None and identity != expected:
            raise ValueError("Image Bash 연결 중 작업 공간이 변경되었습니다. 다시 선택하세요.")
        return identity, state, nodes

    def _hmb_bind_image_bash_workspace(self, target_node: Any, workspace_id: str, enabled: bool = True) -> None:
        """Bind exactly two native ports, or release only this source's pair."""
        if type(enabled) is not bool:
            raise ValueError("Image Bash 연결 요청이 올바르지 않습니다.")
        if not hasattr(self, "_hmb_image_bash_binding_lock"):
            self._hmb_image_bash_binding_lock = threading.RLock()
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        from griptape_nodes.retained_mode.events.connection_events import (
            CreateConnectionRequest, DeleteConnectionRequest, ListConnectionsForNodeRequest)
        from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
        target = target_node
        ports = ((IMAGE_BASH_IMAGES_OUTPUT_PARAMETER, "input_images"),
                 (IMAGE_BASH_CONTEXT_OUTPUT_PARAMETER, "image_bash_context"))
        relevant_names = {item[1] for item in ports}
        with self._hmb_image_bash_binding_lock:
            identity, state, nodes = self._image_bash_binding_state(target, workspace_id)
            def check() -> None:
                self._image_bash_binding_state(target, workspace_id, identity)
            def inspect(node: Any) -> Any:
                result = GriptapeNodes.handle_request(ListConnectionsForNodeRequest(node_name=node.name))
                check()
                if not result.succeeded():
                    raise ValueError("Image Bash 연결 상태를 확인할 수 없습니다.")
                return result
            def relevant(edge: Any) -> bool:
                return edge.target_parameter_name in relevant_names or edge.target_parameter_name.startswith("input_images_")
            incoming = [edge for edge in inspect(target).incoming_connections if relevant(edge)]
            if any(edge.source_node_name != self.name or
                    (edge.source_parameter_name, edge.target_parameter_name) not in ports for edge in incoming):
                raise ValueError("Image Bash에 다른 이미지 원본이 연결되어 있습니다. 기존 연결을 먼저 해제하세요.")
            if (not enabled and not incoming and not (
                    target.metadata.get("hmb_image_bash_workspace_id") == identity[1]
                    and target.metadata.get("hmb_image_bash_channel_uuid") == identity[3])):
                raise ValueError("이 이미지 라이브러리가 소유한 Image Bash 연결이 없습니다.")
            if enabled:
                occupied = [node for node in nodes if node is not target and type(node).__name__ == "HMBImageBash"
                    and node.metadata.get("hmb_image_bash_workspace_id") == identity[1]
                    and node.metadata.get("hmb_image_bash_channel_uuid") == identity[3]]
                outgoing = inspect(self).outgoing_connections
                names = {node.name for node in nodes if node is not target and type(node).__name__ == "HMBImageBash"}
                if occupied or any(edge.target_node_name in names and (edge.source_parameter_name, edge.target_parameter_name) in ports
                                   for edge in outgoing):
                    raise ValueError("이 Image Bash 작업 공간은 다른 노드에 연결되어 있습니다. 먼저 연결을 해제하세요.")
            # The SDK's public list getter merges the connected payload with local
            # rows. Snapshot the payload and rows independently for rollback.
            old_values = {
                "input_images": copy.deepcopy(target.parameter_values.get("input_images", [])),
                "image_bash_context": copy.deepcopy(target.get_parameter_value("image_bash_context")),
            }
            input_list = target.get_parameter_by_name("input_images")
            old_children = {child.name: child for child in input_list.get_child_parameters()}
            old_child_values = {name: copy.deepcopy(target.get_parameter_value(name)) for name in old_children}
            keys = ("hmb_image_bash_workspace_id", "hmb_image_bash_channel_uuid")
            old_metadata = {key: copy.deepcopy(target.metadata[key]) for key in keys if key in target.metadata}
            created, removed = [], []
            was_syncing = bool(getattr(target, "_hmb_syncing", False))
            target._hmb_syncing = True
            def set_transport(name: str, value: Any, *, restore: bool = False) -> None:
                result = GriptapeNodes.handle_request(SetParameterValueRequest(node_name=target.name,
                    parameter_name=name, value=value, initial_setup=restore,
                    **({"incoming_connection_source_node_name": self.name,
                        "incoming_connection_source_parameter_name": dict((item[1], item[0]) for item in ports)[name]}
                       if enabled and not restore else {})))
                if not result.succeeded():
                    raise ValueError("Image Bash 입력을 갱신할 수 없습니다.")
                if not restore:
                    check()
            try:
                if enabled:
                    # No source publication/target callback occurs until all
                    # lock, ownership, foreign-edge and occupancy checks pass.
                    self._sync_image_bash_output(state)
                    check()
                    for output, input_name in ports:
                        if not any(edge.source_parameter_name == output and edge.target_parameter_name == input_name for edge in incoming):
                            result = GriptapeNodes.handle_request(CreateConnectionRequest(source_node_name=self.name,
                                source_parameter_name=output, target_node_name=target.name, target_parameter_name=input_name))
                            if not result.succeeded():
                                raise ValueError("Image Bash 입력 연결을 완료하지 못했습니다. 다시 연결하세요.")
                            created.append((output, input_name))
                            check()
                    actual = [edge for edge in inspect(target).incoming_connections if relevant(edge)]
                    if len(actual) != 2 or {(edge.source_node_name, edge.source_parameter_name, edge.target_parameter_name)
                            for edge in actual} != {(self.name, output, name) for output, name in ports}:
                        raise ValueError("Image Bash의 두 입력 연결을 다시 확인하세요.")
                    images, context = self._hmb_image_bash_snapshot(workspace_id, cached_only=True)
                    for name, value in (("input_images", images), ("image_bash_context", context)):
                        set_transport(name, value)
                    target.metadata.update({keys[0]: identity[1], keys[1]: identity[3]})
                else:
                    for edge in reversed(incoming):
                        result = GriptapeNodes.handle_request(DeleteConnectionRequest(source_node_name=self.name,
                            source_parameter_name=edge.source_parameter_name, target_node_name=target.name,
                            target_parameter_name=edge.target_parameter_name))
                        if not result.succeeded():
                            raise ValueError("Image Bash 연결을 해제할 수 없습니다.")
                        removed.append((edge.source_parameter_name, edge.target_parameter_name))
                        check()
                    set_transport("input_images", [])
                    set_transport("image_bash_context", {})
                    # Without a whole-list wire the SDK aggregates the list's
                    # scalar children again. Retire those local transport
                    # values too; keep their parameters and the Bash scene.
                    for name in old_child_values:
                        current_child = _get_parameter_obj(target, name)
                        if current_child is None:
                            # Some hosts remove list children when the parent
                            # is cleared; there is nothing left to clear.
                            continue
                        if current_child is not old_children[name]:
                            raise ValueError("Image Bash 입력이 연결 해제 중 변경되었습니다.")
                        set_transport(name, None, restore=True)
                        check()
                    for key in keys:
                        target.metadata.pop(key, None)
                check()
            except Exception as binding_error:
                # Roll back only edges changed by this invocation. An older
                # partial pair survives and can be completed by a later bind.
                try:
                    registered = GriptapeNodes.NodeManager().get_node_by_name(target.name) is target
                    if registered:
                        live_children = list(input_list.get_child_parameters())
                        if any(old_children.get(child.name) is not child for child in live_children):
                            raise RuntimeError("Image Bash 입력 목록이 변경되어 자동 복원을 중단했습니다.")
                        for name, child in old_children.items():
                            current = _get_parameter_obj(target, name)
                            if current is not None and current is not child:
                                raise RuntimeError("Image Bash 입력이 교체되어 자동 복원을 중단했습니다.")
                        for output, name in reversed(created):
                            result = GriptapeNodes.handle_request(DeleteConnectionRequest(source_node_name=self.name,
                                source_parameter_name=output, target_node_name=target.name, target_parameter_name=name))
                            if not result.succeeded():
                                raise RuntimeError("Image Bash 연결 복원에 실패했습니다.")
                        for output, name in reversed(removed):
                            result = GriptapeNodes.handle_request(CreateConnectionRequest(source_node_name=self.name,
                                source_parameter_name=output, target_node_name=target.name, target_parameter_name=name))
                            if not result.succeeded():
                                raise RuntimeError("Image Bash 연결 복원에 실패했습니다.")
                        for name, value in old_values.items():
                            set_transport(name, value, restore=True)
                        # A parent-list reset can remove the original scalar
                        # child objects on newer hosts. Restore only this
                        # transaction's exact children; never overwrite or
                        # move a child introduced by another owner.
                        live_children = list(input_list.get_child_parameters())
                        if any(old_children.get(child.name) is not child for child in live_children):
                            raise RuntimeError("Image Bash 입력 목록이 변경되어 자동 복원을 중단했습니다.")
                        for index, (name, child) in enumerate(old_children.items()):
                            current = _get_parameter_obj(target, name)
                            if current is None:
                                if getattr(child, "_parent", None) is not None:
                                    raise RuntimeError("Image Bash 입력이 다른 곳으로 이동하여 자동 복원을 중단했습니다.")
                                input_list.add_child(child)
                            elif current is not child:
                                raise RuntimeError("Image Bash 입력이 교체되어 자동 복원을 중단했습니다.")
                            children = list(input_list.get_child_parameters())
                            position = children.index(child)
                            if position != index:
                                input_list.move_child(position, index)
                        for name, value in old_child_values.items():
                            set_transport(name, value, restore=True)
                        for key in keys:
                            if key in old_metadata:
                                target.metadata[key] = old_metadata[key]
                            else:
                                target.metadata.pop(key, None)
                except Exception as rollback_error:
                    _diagnostic_exception("Image Bash binding rollback incomplete", rollback_error)
                    raise ValueError("Image Bash 연결 복원이 완료되지 않았습니다. 입력과 연결 상태를 확인하세요.") from binding_error
                raise
            finally:
                target._hmb_syncing = was_syncing
            if enabled and not was_syncing:
                target._sync_metadata_with_input_images()
            elif not enabled and not was_syncing:
                target._clear_output()
                target._status("REMOTE 연결 해제 · 편집 내용은 유지됩니다")
            publish_header = getattr(target, "_publish_header", None)
            if callable(publish_header) and not was_syncing:
                publish_header()

    def _create_image_bash_workspace_node(self, command: Any) -> str:
        command = _normalize_image_bash_workspace_request(command)
        if not command:
            return ""
        if bool(getattr(self, "lock", False)) or bool(getattr(self, "_hmb_node_deleted", False)) or str(getattr(self, "state", "")).casefold() == "resolving":
            raise ValueError("라이브러리 편집 잠금을 해제한 뒤 Image Bash를 추가하세요.")
        state = self._current_state()
        workspace = state["image_bash_workspace"]
        if not workspace or command["workspace_id"] != workspace["workspace_id"] or command["expected_revision"] != workspace["revision"]:
            raise ValueError("Image Bash 작업 공간이 변경되었습니다. 다시 추가하세요.")
        flow_name, nodes = _hmb_shot_routing._same_flow_nodes(self)
        if not flow_name:
            raise ValueError("현재 라이브러리의 워크플로 등록이 끝난 뒤 Image Bash를 추가하세요.")
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
        from griptape_nodes.node_library.library_registry import LibraryRegistry
        bash_library = LibraryRegistry.get_library_for_node_type("HMBImageBash", WIDGET_LIBRARY_NAME)
        bash_class = bash_library.get_node_class("HMBImageBash")
        # Palette creation and this explicit command share one retained Bash.
        # An unbound node still owns its authored canvas/output; its old lease
        # metadata must not cause a second editor to be created beside it.
        candidates = [node for node in nodes if type(node) is bash_class
            and not bool(getattr(node, "_hmb_node_deleted", False))
            and isinstance(getattr(node, "metadata", None), dict)
            and node.metadata.get("library") == WIDGET_LIBRARY_NAME
            and node.metadata.get("node_type") == "HMBImageBash"]
        if len(candidates) > 1:
            raise ValueError("같은 Image Bash 작업 공간 노드가 여러 개 있습니다. 연결을 확인하세요.")
        if candidates:
            target = candidates[0]
        else:
            position = self.metadata.get("position", {})
            result = GriptapeNodes.handle_request(CreateNodeRequest(node_type="HMBImageBash", specific_library_name=WIDGET_LIBRARY_NAME,
                node_name="HMBImageBash", override_parent_flow_name=flow_name, set_as_new_context=False,
                create_error_proxy_on_failure=False, parent_group_name=getattr(getattr(self, "parent_group", None), "name", None),
                metadata={"hmb_image_bash_workspace_id": workspace["workspace_id"],
                    "hmb_image_bash_channel_uuid": state["shot_routing"]["channel_uuid"],
                    "position": {"x": float(position.get("x", 0)) + ASSET_NODE_WIDTH + 120, "y": float(position.get("y", 0))}}))
            if not result.succeeded():
                raise ValueError("HMB Image Bash 노드를 만들 수 없습니다. 라이브러리 등록 상태를 확인하세요.")
            target = GriptapeNodes.NodeManager().get_node_by_name(result.node_name)
        self._hmb_bind_image_bash_workspace(target, workspace["workspace_id"])
        return target.name

    def _hmb_restore_publication_cursor(self) -> None:
        """Repair an older saved cursor only after live hydration is complete."""
        if bool(getattr(self, "_hmb_restoring_publication_cursor", False)):
            return
        raw = _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
        committed = _committed_catalog_state(self, raw)
        state = committed if committed is not None else self._current_state()
        routing = state["shot_routing"]
        own = max(1, _non_negative_int(routing["generation"]),
                  _non_negative_int(getattr(self, "_hmb_shot_routing_generation", 0)))
        floor = _hmb_shot_routing.restored_shot_catalog_generation_floor(
            self, publisher_instance_uuid=routing["publisher_instance_uuid"],
            channel_uuid=routing["channel_uuid"], current_generation=own,
        )
        if floor <= own:
            self._hmb_publication_cursor_restore_pending = False
            return
        if floor >= 9007199254740991:
            raise ValueError("ImageAsset restored Shot generation exceeds the safe publication range.")
        if committed is not None:
            # Only the uncommon repair path needs to detach the full catalog.
            state = self._with_current_work_notice(json.loads(raw))
            routing = state["shot_routing"]
        routing["generation"] = floor + 1
        self._hmb_restoring_publication_cursor = True
        self._hmb_publication_cursor_restore_pending = False
        try:
            self._hmb_shot_routing_input_identity = ""
            self._publish_state(state, normalized=True)
        except Exception:
            self._hmb_publication_cursor_restore_pending = True
            raise
        finally:
            self._hmb_restoring_publication_cursor = False

    def _persist_shot_routing_facts(self, state: Dict[str, Any], snapshot: Dict[str, Any]) -> None:
        """Save the live publication cursor before any peer can accept it.

        UI edits and async selection completion can publish without going through
        _publish_state. Persist only derived routing facts on the matching live
        authored state, never a saved output token or another worker's document.
        """
        raw = _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
        baseline = getattr(self, "_hmb_durable_shot_generation", None)
        if (isinstance(baseline, tuple) and len(baseline) == 2
                and raw == baseline[0] and baseline[1] == snapshot.get("generation")):
            return
        current = self._current_state()
        current_routing = current["shot_routing"]
        if current_routing.get("generation") == snapshot.get("generation"):
            return

        def authored_routing(value: Dict[str, Any]) -> tuple:
            routing = value["shot_routing"]
            return (routing["publisher_instance_uuid"], routing["channel_uuid"],
                    tuple((row["shot_uuid"], row["number"], row["name"], row["revision"],
                           tuple(row["selected_source_uids"])) for row in routing["shots"]))

        if authored_routing(current) != authored_routing(state):
            return
        media = getattr(self, "_hmb_import_media_by_uid", {})
        revision = _non_negative_int(getattr(self, "_hmb_import_revision", 0))
        if (_project_output_fingerprint(current, media, revision)
                != _project_output_fingerprint(state, media, revision)):
            return
        if _non_negative_int(current_routing.get("generation")) > _non_negative_int(snapshot.get("generation")):
            return
        _apply_shot_routing_state_facts(current, snapshot, self)
        serialized = _json_text(current)
        previous_syncing = bool(getattr(self, "_hmb_state_syncing", False))
        self._hmb_state_syncing = True
        try:
            _set_parameter_value(self, WIDGET_STATE_PARAMETER, serialized)
            if _get_parameter_raw(self, WIDGET_STATE_PARAMETER) != serialized:
                raise ValueError("ImageAsset Shot publication could not persist its current routing cursor.")
            self._accept_normalized_widget_state_baseline(current, serialized)
        finally:
            self._hmb_state_syncing = previous_syncing

    def _sync_output(
        self,
        state: Dict[str, Any],
        *,
        force: bool = False,
        normalized: bool = False,
        selection_ready: bool = False,
    ) -> Dict[str, Any]:
        normalized_state = state if normalized else _normalize_state(state)
        work_notice = getattr(self, "_hmb_cgt_work_notice", None)
        if (isinstance(work_notice, tuple) and len(work_notice) == 2
                and work_notice[0] == _hmb_shot_routing.hierarchy_project_key(normalized_state)):
            normalized_state["cgt_work_start_notice"] = dict(work_notice[1])
        normalized = normalized_state
        resolution_cache = self._resolution_cache_for_state(normalized)
        if force:
            work = getattr(self, "_hmb_selection_resolution_work", None)
            if isinstance(work, dict):
                with work["lock"]:
                    work["epoch"] += 1
                    work["queued"] = None
                    work["ready"] = None
        elif self._defer_project_selection_resolution(normalized):
            if normalized.get("image_bash_workspace"):
                self._sync_image_bash_output(normalized, pending=True)
            return normalized
        if normalized.get("image_bash_workspace") or getattr(self, "_hmb_last_image_bash_pair", None) is not None:
            self._sync_image_bash_output(normalized, force=force)
        import_media = getattr(self, "_hmb_import_media_by_uid", {})
        if not isinstance(import_media, dict):
            import_media = {}
        import_revision = _non_negative_int(
            getattr(self, "_hmb_import_revision", 0)
        )
        output_fingerprint = _project_output_fingerprint(
            normalized,
            import_media,
            import_revision,
        )
        cached_pair = getattr(self, "_hmb_last_output_pair", None)
        if (
            not force
            and
            output_fingerprint
            and output_fingerprint
            == getattr(self, "_hmb_last_output_fingerprint", "")
            and isinstance(cached_pair, tuple)
            and len(cached_pair) == 2
        ):
            output_values = getattr(self, "parameter_output_values", {})
            output_getter = getattr(output_values, "get", None)
            current_asset_output = (
                output_getter(OUTPUT_PARAMETER)
                if callable(output_getter)
                else None
            )
            current_media_output = (
                output_getter(MEDIA_OUTPUT_PARAMETER)
                if callable(output_getter)
                else None
            )
            cached_asset_output, cached_media_output = cached_pair
            shot_snapshot = self._cache_shot_routing_snapshot(
                normalized,
                normalized=True,
            )
            self._persist_shot_routing_facts(normalized, shot_snapshot)
            shot_token = self._shot_asset_dependency_token(shot_snapshot)
            current_shot_output = (
                output_getter(SHOT_ASSET_OUTPUT_PARAMETER)
                if callable(output_getter)
                else None
            )
            if (
                selection_ready
                or current_asset_output != cached_asset_output
                or current_media_output != cached_media_output
                or current_shot_output != shot_token
            ):
                # Treat the metadata/media branches as one synchronized pair.
                # If either host port was cleared or replaced, republish both
                # last-good values without touching the filesystem.
                _stage_and_notify_image_output_pair(
                    self,
                    cached_asset_output,
                    (
                        list(cached_media_output)
                        if isinstance(cached_media_output, list)
                        else cached_media_output
                    ),
                    shot_token,
                    notify_unchanged_shot=selection_ready,
                )
            elif getattr(self, "_hmb_pending_output_notifications", None):
                _stage_and_notify_image_output_pair(
                    self,
                    cached_asset_output,
                    cached_media_output,
                    shot_token,
                    stage_outputs=False,
                    replace_pending=False,
                )
            return normalized
        output_payload, media_values = _build_synchronized_outputs(
            normalized,
            import_media,
            resolution_cache=resolution_cache,
            import_revision=import_revision,
            force=force,
            normalized=True,
        )
        asset_output_value = _json_text(output_payload)
        media_output_value = (
            list(media_values) if isinstance(media_values, list) else media_values
        )
        warning_signature = "\n".join(output_payload.get("warnings", []))
        if warning_signature and warning_signature != self._hmb_last_resolution_warning:
            _diagnostic_warning("Selected media resolution", warning_signature)
        self._hmb_last_resolution_warning = warning_signature
        resolution = output_payload.get("media_resolution")
        cacheable_fingerprint = (
            output_fingerprint
            if output_fingerprint
            and not warning_signature
            and isinstance(resolution, dict)
            and _non_negative_int(resolution.get("unresolved_count")) == 0
            else ""
        )
        self._hmb_last_output_fingerprint = cacheable_fingerprint
        self._hmb_last_output_pair = (
            (
                asset_output_value,
                list(media_output_value)
                if isinstance(media_output_value, list)
                else media_output_value,
            )
            if cacheable_fingerprint
            else None
        )
        shot_snapshot = self._cache_shot_routing_snapshot(
            normalized, force=force, normalized=True
        )
        self._persist_shot_routing_facts(normalized, shot_snapshot)
        _stage_and_notify_image_output_pair(
            self,
            asset_output_value,
            media_output_value,
            self._shot_asset_dependency_token(shot_snapshot),
            notify_unchanged_shot=selection_ready,
        )
        return normalized

    @staticmethod
    def _thumbnail_runtime_id(state: Dict[str, Any]) -> str:
        return _clean(
            state.get("shot_routing", {}).get("publisher_instance_uuid")
            if isinstance(state.get("shot_routing"), dict)
            else ""
        )

    def _catalog_search_epoch(self, state: Dict[str, Any]) -> tuple:
        return tuple(_clean(state.get(key)) for key in
            ("project_uid", "project_cache_uid", "project_root", "manifest_signature", "folder_signature")) + (
            self._thumbnail_runtime_id(state), _non_negative_int(state.get("scan_revision")),
            _non_negative_int(getattr(self, "_hmb_import_revision", 0)),
            _non_negative_int(getattr(self, "_hmb_catalog_search_catalog_revision", 0)),
            len(state.get("assets", [])))

    def _catalog_page_projection(self, state: Dict[str, Any], page: Dict[str, Any] | None = None,
                                 *, shot_status: Dict[str, Any] | None = None) -> Dict[str, Any]:
        """Presentation only. The raw property and routing outputs stay full."""
        page = dict(page or getattr(self, "_hmb_catalog_search_page", {}) or {})
        epoch = self._catalog_search_epoch(state)
        current_catalog = state is getattr(self, "_hmb_catalog_search_authority", None)
        folder_counts = getattr(self, "_hmb_catalog_folder_counts", None) if current_catalog else None
        if folder_counts is None:
            folder_counts = _catalog_project_folder_counts(state.get("assets", []))
        if page.get("epoch") != epoch:
            ids = list(islice((_clean(asset.get("asset_library_id")) for asset in state.get("assets", [])
                               if asset.get("source_kind") == "project"), 80))
            page = {"query": "", "folder": "", "source_view": "project", "offset": 0,
                "limit": 80, "total": folder_counts[""],
                "asset_library_ids": ids, "epoch": epoch}
        wanted = set(page.get("asset_library_ids", []))
        if current_catalog:
            by_id = self._hmb_catalog_search_assets
            assets = list(self._hmb_catalog_search_selected)
            selected = {_clean(asset.get("asset_library_id")) for asset in assets}
            assets.extend(by_id[key] for key in page.get("asset_library_ids", [])
                          if key in by_id and key not in selected)
        else:
            assets = [asset for asset in state.get("assets", [])
                      if asset.get("selected") or _clean(asset.get("asset_library_id")) in wanted]
        retained = {row["source_uid"] for row in state.get("image_bash_workspace", {}).get("instances", [])}
        if retained:
            existing = {_clean(row.get("source_uid")) for row in assets}
            assets.extend(row for row in state.get("assets", [])
                          if row.get("source_uid") in retained and row.get("source_uid") not in existing)
        # Project-wide counts travel separately from the current browse window.
        # The retained tree repeats every asset ID, so do not send that export.
        dto = {key: value for key, value in state.items() if key not in {"assets", "catalog_page", "tree"}}
        dto["catalog_folder_counts"] = folder_counts
        binding = state.get("shot_hierarchy", {})
        projected = self._cgt_binding_for_active_path(state, binding)
        if projected is not binding:
            dto["cgt_restored_project_identity"] = projected["project_identity"]
        dto.update(shot_status if shot_status is not None else self._shot_status_view(state))
        if shot_status is None or "picker_read_busy" not in shot_status:
            dto.update(self._picker_read_view(state))
        cached = page.get("cached_thumbnails", {})
        dto["assets"] = [
            {**row, "thumbnail_url": entry[1]}
            if not row.get("thumbnail_url") and (entry := cached.get(row["asset_library_id"]))
               and entry[0] == row.get("media_signature")
            else row
            for row in assets
        ]
        dto["catalog_page"] = {key: value for key, value in page.items() if key not in {"epoch", "cached_thumbnails"}}
        dto["catalog_page"].update(version=1,
            import_revision=_non_negative_int(getattr(self, "_hmb_import_revision", 0)),
            catalog_revision=_non_negative_int(getattr(self, "_hmb_catalog_search_catalog_revision", 0)),
            runtime_instance_id=self._thumbnail_runtime_id(state),
            project_uid=state.get("project_uid", ""), project_cache_uid=state.get("project_cache_uid", ""),
            manifest_signature=state.get("manifest_signature", ""), scan_revision=state.get("scan_revision", 0))
        return dto

    def _consume_catalog_search_result(self) -> bool:
        lock = getattr(self, "_hmb_catalog_search_lock", None)
        if lock is None:
            return False
        with lock:
            pending = getattr(self, "_hmb_catalog_search_results", {})
            if not pending:
                return False
            ready = list(pending.values())
            pending.clear()
        if not ready or not self._scan_owner_is_current():
            return False
        for generation, request, page in ready:
            state = getattr(self, "_hmb_catalog_search_authority", None)
            if (not isinstance(state, dict) or generation != self._hmb_catalog_search_generations.get(request["session_id"])
                    or page["epoch"] != self._catalog_search_epoch(state)):
                continue
            self._hmb_catalog_search_page = page
            self._set_thumbnail_bridge_value({**request, "phase": "result", "outcome": "ready",
                "state": self._catalog_page_projection(state, page)})
        return True

    def _request_catalog_search(self, request: Dict[str, Any]) -> None:
        state = getattr(self, "_hmb_catalog_search_authority", None)
        if not isinstance(state, dict):
            state = self._current_state()
        if (request.get("runtime_instance_id") != self._thumbnail_runtime_id(state)
                or not request.get("session_id") or not request.get("request_id")):
            return
        if (any(_clean(request.get(key)) != _clean(state.get(key)) for key in
                    ("project_uid", "project_cache_uid", "manifest_signature", "folder_signature"))
                or _non_negative_int(request.get("scan_revision")) != _non_negative_int(state.get("scan_revision"))):
            self._set_thumbnail_bridge_value({**request, "phase": "result", "outcome": "stale"})
            return
        if not hasattr(self, "_hmb_catalog_search_lock"):
            self._hmb_catalog_search_lock = threading.RLock()
            self._hmb_catalog_search_generation = 0
            self._hmb_catalog_search_generations = {}
            self._hmb_catalog_search_sequences = OrderedDict()
            self._hmb_catalog_search_pending = OrderedDict()
            self._hmb_catalog_search_results = OrderedDict()
            self._hmb_catalog_search_index = None
            self._hmb_catalog_search_index_epoch = None
            self._hmb_catalog_search_thread = None
            self._hmb_catalog_search_builds = 0
        epoch = self._catalog_search_epoch(state)
        with self._hmb_catalog_search_lock:
            session = request["session_id"]
            previous_sequence = self._hmb_catalog_search_sequences.get(session, -1)
            if request["sequence"] <= previous_sequence:
                return
            self._hmb_catalog_search_sequences[session] = request["sequence"]
            self._hmb_catalog_search_sequences.move_to_end(session)
            while len(self._hmb_catalog_search_sequences) > 16:
                retired, _ = self._hmb_catalog_search_sequences.popitem(last=False)
                self._hmb_catalog_search_generations.pop(retired, None)
                self._hmb_catalog_search_pending.pop(retired, None)
                self._hmb_catalog_search_results.pop(retired, None)
            self._hmb_catalog_search_generation += 1
            generation = self._hmb_catalog_search_generation
            self._hmb_catalog_search_generations[session] = generation
            self._hmb_catalog_search_pending[session] = (
                generation, dict(request), epoch,
                getattr(self, "_hmb_catalog_search_projection", ()))
            if self._hmb_catalog_search_thread is not None:
                return
            host_context = contextvars.copy_context()
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is None:
                try:
                    from griptape_nodes.retained_mode.engine import has_current_engine
                    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
                    if has_current_engine():
                        loop = GriptapeNodes.EventManager().event_loop
                except (ImportError, AttributeError):
                    pass
            node_ref = weakref.ref(self)

            def worker() -> None:
                owner = node_ref()
                if owner is None:
                    return
                while True:
                    with owner._hmb_catalog_search_lock:
                        if not owner._hmb_catalog_search_pending:
                            owner._hmb_catalog_search_thread = None
                            return
                        _, job = owner._hmb_catalog_search_pending.popitem(last=False)
                    current_generation, intent, identity, projection = job
                    def epoch_retired() -> bool:
                        live = getattr(owner, "_hmb_catalog_search_authority", {})
                        return bool(getattr(owner, "_hmb_node_deleted", False)) or identity != owner._catalog_search_epoch(live)

                    def request_retired() -> bool:
                        return epoch_retired() or current_generation != owner._hmb_catalog_search_generations.get(intent["session_id"])

                    try:
                        if owner._hmb_catalog_search_index_epoch != identity:
                            index = _ImageCatalogSearchIndex(
                                [dict(zip(IMAGE_ASSET_CATALOG_SEARCH_FIELDS, row)) for row in projection], epoch_retired)
                            if epoch_retired():
                                continue
                            owner._hmb_catalog_search_index = index
                            owner._hmb_catalog_search_index_epoch = identity
                            owner._hmb_catalog_search_builds += 1
                        index = owner._hmb_catalog_search_index
                        if index is None or epoch_retired():
                            continue
                        page = index.query(intent, request_retired)
                        if request_retired():
                            continue
                        driver = host_context.copy().run(_local_thumbnail_storage_driver)
                        if driver is not None:
                            cached = {}
                            rows = getattr(owner, "_hmb_catalog_search_assets", {})
                            for asset_id in page["asset_library_ids"]:
                                if request_retired():
                                    raise InterruptedError
                                row = rows.get(asset_id, {})
                                if (row.get("relative_path") and not row.get("thumbnail_url")
                                        and not _non_negative_int(row.get("import_index"))):
                                    signature = _clean(row.get("media_signature"))
                                    url = _cached_asset_thumbnail_url(signature, driver)
                                    if url:
                                        cached[asset_id] = (signature, url)
                            page["cached_thumbnails"] = cached
                        page.update({key: intent[key] for key in ("query", "folder", "source_view", "session_id", "sequence")})
                        page.update(epoch=identity, folder_counts=index.folder_counts,
                            index_builds=owner._hmb_catalog_search_builds)
                        with owner._hmb_catalog_search_lock:
                            if current_generation != owner._hmb_catalog_search_generations.get(intent["session_id"]):
                                continue
                            owner._hmb_catalog_search_results[intent["session_id"]] = (current_generation, intent, page)
                        if loop is not None and loop.is_running():
                            loop.call_soon_threadsafe(host_context.copy().run, owner._consume_catalog_search_result)
                    except InterruptedError:
                        continue
                    except Exception as exc:
                        _diagnostic_exception("ImageAsset catalog page preparation failed", exc)

            thread = threading.Thread(target=worker, name="HMB-image-catalog-search", daemon=True)
            self._hmb_catalog_search_thread = thread
            thread.start()

    def _set_thumbnail_bridge_value(self, value: Dict[str, Any]) -> None:
        normalized = _normalize_thumbnail_bridge(dict(value,
            **{WIDGET_RUNTIME_LEASE_KEY: self._hmb_widget_runtime_lease}))
        self._hmb_thumbnail_bridge_syncing = True
        try:
            publisher = getattr(self, "publish_update_to_parameter", None)
            if callable(publisher):
                # Stage the hidden property without emitting the full node
                # state, then publish exactly the compact bridge envelope.
                # Unlike the generic compatibility helper, this path must not
                # silently fall back to changing only Parameter.default_value:
                # doing so produces no lifecycle event and leaves the browser
                # loader waiting forever.
                try:
                    self.set_parameter_value(
                        THUMBNAIL_PATCH_PARAMETER,
                        normalized,
                        emit_change=False,
                        skip_before_value_set=True,
                    )
                except TypeError:
                    self.set_parameter_value(
                        THUMBNAIL_PATCH_PARAMETER,
                        normalized,
                    )
                publisher(THUMBNAIL_PATCH_PARAMETER, normalized)
            else:
                # Legacy/unit hosts have no explicit compact publisher. Keep
                # their ordinary setter semantics so existing tests and saved
                # workflows remain operable.
                _set_parameter_value(
                    self,
                    THUMBNAIL_PATCH_PARAMETER,
                    normalized,
                )
        finally:
            self._hmb_thumbnail_bridge_syncing = False

    def _sync_thumbnail_bridge_identity(self, state: Dict[str, Any]) -> None:
        runtime_id = self._thumbnail_runtime_id(state)
        current = _normalize_thumbnail_bridge(
            _get_parameter_raw(self, THUMBNAIL_PATCH_PARAMETER)
        )
        if (_clean(current.get("runtime_instance_id")) != runtime_id
                or current.get(WIDGET_RUNTIME_LEASE_KEY) != self._hmb_widget_runtime_lease):
            self._set_thumbnail_bridge_value(
                _default_thumbnail_bridge(runtime_id)
            )

    def _store_thumbnail_state_silently(
        self,
        state: Dict[str, Any],
        *,
        normalized: bool = False,
    ) -> Dict[str, Any]:
        normalized_state = state if normalized else _normalize_state(state)
        normalized_state[WIDGET_RUNTIME_LEASE_KEY] = self._hmb_widget_runtime_lease
        _store_shared_catalog_snapshot(normalized_state, normalized=True)
        serialized = _json_text(normalized_state)
        self._accept_normalized_widget_state_baseline(normalized_state, serialized)
        self._hmb_state_syncing = True
        try:
            self.set_parameter_value(
                WIDGET_STATE_PARAMETER,
                serialized,
                emit_change=False,
                skip_before_value_set=True,
            )
        finally:
            self._hmb_state_syncing = False
        return normalized_state

    def _publish_thumbnail_bridge_result(
        self,
        state: Dict[str, Any],
        request: Dict[str, Any],
    ) -> None:
        result = state.get("thumbnail_result")
        result = result if isinstance(result, dict) else {}
        completed_ids = {
            _clean(item)
            for item in result.get("completed_asset_library_ids", [])
            if _clean(item)
        }
        entries = [
            {
                "asset_library_id": _clean(asset.get("asset_library_id")),
                "source_uid": _clean(asset.get("source_uid")),
                "media_signature": _clean(asset.get("media_signature")),
                "thumbnail_url": _clean(asset.get("thumbnail_url")),
            }
            for asset in state.get("assets", [])
            if isinstance(asset, dict)
            and _clean(asset.get("asset_library_id")) in completed_ids
            and _clean(asset.get("thumbnail_url"))
        ]
        self._set_thumbnail_bridge_value(
            {
                "schema": THUMBNAIL_BRIDGE_SCHEMA,
                "version": THUMBNAIL_BRIDGE_VERSION,
                "runtime_instance_id": self._thumbnail_runtime_id(state),
                "operation": "hydrate",
                "phase": "result",
                "request_id": request.get("request_id"),
                "project_uid": state.get("project_uid"),
                "project_cache_uid": state.get("project_cache_uid"),
                "manifest_signature": state.get("manifest_signature"),
                "scan_revision": state.get("scan_revision"),
                "thumbnail_revision": state.get("thumbnail_revision"),
                "completed_assets": entries,
                "failed_asset_library_ids": result.get(
                    "failed_asset_library_ids", []
                ),
            }
        )

    @hmb_binding_mutation
    def _publish_state(
        self,
        state: Dict[str, Any],
        *,
        normalized: bool = False,
        preserve_outputs: bool = False,
        reconcile_graph: bool = True,
    ) -> Dict[str, Any]:
        state = dict(state)
        state["catalog_root"] = PRODUCTION_PROJECTS_ROOT
        state[WIDGET_RUNTIME_LEASE_KEY] = self._hmb_widget_runtime_lease
        state["site_settings_request"] = {}
        try:
            state["site_settings"] = get_site_settings(state.get("project_root"))
        except (ValueError, OSError) as exc:
            state["site_settings"] = {"links": [], "write_site_id": "", "revision": ""}
            state["error"] = f"등록 폴더 설정: {exc}"
        result = getattr(self, "_hmb_site_settings_result", {})
        state["site_settings_result"] = result if result and _site_settings_project(state, result.get("project_uid")) else {}
        state["site_profiles"] = site_profiles(state.get("projects", []), "image")
        picked = getattr(self, "_hmb_site_picker_draft", {})
        state["site_picker_draft"] = picked if picked.get("project_uid") == state.get("project_uid") else {}
        state["asset_registration_request"] = {}
        state["asset_cleanup_request"] = {}
        state["disconnect_import_uid"] = ""
        state["image_bash_workspace_request"] = {}
        normalized_state = state if normalized else _normalize_state(state)
        normalized = normalized_state
        normalized["project_display_name"] = project_display_name(normalized.get("project_id"))
        pending_only = preserve_outputs or bool(
            normalized.get("scan_busy") or normalized.get("thumbnail_busy")
        )
        resolution_pending = False
        if not pending_only:
            resolution_pending = self._defer_project_selection_resolution(normalized)
            pending_only = resolution_pending
        if not pending_only:
            # Resolve the compact shot facts before serialization.  The private
            # cache retains media while widget state receives hashes/counts only.
            # A busy acknowledgement deliberately keeps the last staged outputs:
            # it must be paintable without touching a manifest, image, or share.
            self._cache_shot_routing_snapshot(normalized, normalized=True)
        # An unchanged catalog can still owe downstream ports a readiness
        # notification. Skip only the redundant editor publication.
        serialized = self._accept_normalized_widget_state_baseline(normalized, publish_if_changed=True)
        if serialized is not None:
            previous_wire = getattr(self, "_hmb_publication_wire", None)
            self._hmb_publication_wire = serialized
            self._hmb_state_syncing = True
            try:
                _set_parameter_value(self, WIDGET_STATE_PARAMETER, serialized)
            finally:
                self._hmb_publication_wire = previous_wire
                self._hmb_state_syncing = False
        self._hmb_refresh_revision = _non_negative_int(
            normalized.get("refresh_revision")
        )
        if not pending_only:
            normalized = self._sync_output(normalized, normalized=True)
            if reconcile_graph:
                self._reconcile_hmb_shot_routing(
                    _shot_routing_catalog_identity(normalized, normalized=True)
                )
        elif resolution_pending and normalized.get("image_bash_workspace"):
            self._sync_image_bash_output(normalized, pending=True)
        self._sync_thumbnail_bridge_identity(normalized)
        self._hmb_publish_shot_link_notice_changes()
        # Optional finishing UI only; no catalog scan, selection or output change.
        if reconcile_graph:
            try:
                _hmb_shot_routing.notify_color_lut_project_change(self, normalized)
            except Exception:
                pass
        return normalized

    def _scan_owner_is_current(self) -> bool:
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return False
        try:
            workflow = getattr(self, "workflow", None)
            lookup = getattr(getattr(workflow, "objects", None), "get", None)
            if callable(lookup):
                # A running node (including a worker copy) belongs to this
                # workflow even if the editor has activated another document.
                return not getattr(workflow, "closed", False) and lookup(self.name) is self
            from griptape_nodes.retained_mode.engine import has_current_engine  # type: ignore
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

            # Unit/legacy hosts may expose the package without an active Engine.
            # Identity cannot be stale before registration exists, and probing
            # GriptapeNodes here would synchronously construct the whole Engine.
            if not has_current_engine():
                return True
            node_name = _clean(getattr(self, "name", ""))
            if node_name:
                registered = GriptapeNodes.NodeManager().get_node_by_name(node_name)
                return registered is self
        except ImportError:
            return True
        except Exception:
            # When the host exists but identity cannot be proven, never let an
            # old same-name worker publish into a replacement node.
            return False
        return True

    def _ensure_scan_runtime_state(self) -> None:
        if not hasattr(self, "_hmb_scan_lock"):
            self._hmb_scan_lock = threading.RLock()
        if not hasattr(self, "_hmb_project_refresh_io_lock"):
            self._hmb_project_refresh_io_lock = threading.Lock()
        if not hasattr(self, "_hmb_scan_generation"):
            self._hmb_scan_generation = 0
        if not hasattr(self, "_hmb_scan_pending_key"):
            self._hmb_scan_pending_key = ""
        if not hasattr(self, "_hmb_scan_thread"):
            self._hmb_scan_thread = None
        if not hasattr(self, "_hmb_scan_pending_result"):
            self._hmb_scan_pending_result = None
        if not hasattr(self, "_hmb_node_deleted"):
            self._hmb_node_deleted = False

    def _ensure_thumbnail_runtime_state(self) -> None:
        if not hasattr(self, "_hmb_thumbnail_lock"):
            self._hmb_thumbnail_lock = threading.RLock()
        if not hasattr(self, "_hmb_thumbnail_generation"):
            self._hmb_thumbnail_generation = 0
        if not hasattr(self, "_hmb_thumbnail_pending_key"):
            self._hmb_thumbnail_pending_key = ""
        if not hasattr(self, "_hmb_thumbnail_thread"):
            self._hmb_thumbnail_thread = None
        if not hasattr(self, "_hmb_thumbnail_pending_result"):
            self._hmb_thumbnail_pending_result = None
        if not hasattr(self, "_hmb_thumbnail_queued_bridge_request"):
            self._hmb_thumbnail_queued_bridge_request = None
        if not hasattr(self, "_hmb_node_deleted"):
            self._hmb_node_deleted = False

    def _ensure_import_thumbnail_runtime_state(self) -> None:
        if not hasattr(self, "_hmb_import_thumbnail_lock"):
            self._hmb_import_thumbnail_lock = threading.RLock()
        if not hasattr(self, "_hmb_import_thumbnail_generation"):
            self._hmb_import_thumbnail_generation = 0
        if not hasattr(self, "_hmb_import_thumbnail_processing_generation"):
            self._hmb_import_thumbnail_processing_generation = 0
        if not hasattr(self, "_hmb_import_thumbnail_active_workers"):
            self._hmb_import_thumbnail_active_workers = 0
        if not hasattr(self, "_hmb_import_thumbnail_queued_task"):
            self._hmb_import_thumbnail_queued_task = None
        if not hasattr(self, "_hmb_import_thumbnail_thread"):
            self._hmb_import_thumbnail_thread = None
        if not hasattr(self, "_hmb_import_thumbnail_pending_result"):
            self._hmb_import_thumbnail_pending_result = None

    def _ensure_catalog_probe_runtime_state(self) -> None:
        if not hasattr(self, "_hmb_catalog_probe_lock"):
            self._hmb_catalog_probe_lock = threading.RLock()
        if not hasattr(self, "_hmb_catalog_probe_generation"):
            self._hmb_catalog_probe_generation = 0
        if not hasattr(self, "_hmb_catalog_probe_pending_key"):
            self._hmb_catalog_probe_pending_key = ""
        if not hasattr(self, "_hmb_catalog_probe_thread"):
            self._hmb_catalog_probe_thread = None
        if not hasattr(self, "_hmb_catalog_probe_pending_result"):
            self._hmb_catalog_probe_pending_result = None
        if not hasattr(self, "_hmb_catalog_probe_last_manifest_at"):
            self._hmb_catalog_probe_last_manifest_at = 0.0
        if not hasattr(self, "_hmb_catalog_probe_last_folder_at"):
            self._hmb_catalog_probe_last_folder_at = 0.0
        if not hasattr(self, "_hmb_catalog_probe_pending_folder_signature"):
            self._hmb_catalog_probe_pending_folder_signature = ""
        if not hasattr(self, "_hmb_catalog_probe_pending_folder_since"):
            self._hmb_catalog_probe_pending_folder_since = 0.0
        if not hasattr(self, "_hmb_node_deleted"):
            self._hmb_node_deleted = False

    def _catalog_probe_result_envelope(
        self,
        request: Dict[str, Any],
        outcome: str,
        state: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        current = state if isinstance(state, dict) else self._current_state()
        return {
            "schema": THUMBNAIL_BRIDGE_SCHEMA,
            "version": THUMBNAIL_BRIDGE_VERSION,
            "operation": CATALOG_PROBE_OPERATION,
            "phase": "result",
            "request_id": _clean(request.get("request_id")),
            "runtime_instance_id": _clean(request.get("runtime_instance_id")),
            "project_uid": _clean(current.get("project_uid")),
            "project_cache_uid": _clean(current.get("project_cache_uid")),
            "project_root": _clean(current.get("project_root")),
            "manifest_signature": _clean(current.get("manifest_signature")),
            "folder_signature": _clean(current.get("folder_signature")),
            "scan_revision": _non_negative_int(current.get("scan_revision")),
            "probe_kind": (
                "folder"
                if _clean(request.get("probe_kind")).casefold() == "folder"
                else "manifest"
            ),
            "outcome": outcome,
        }

    def _compute_catalog_probe(self, state, request):
        """Compatibility with pre-session widgets. Browsing never checks the share."""
        return "no_change", None

    def _consume_pending_catalog_probe_result(self) -> bool:
        return False

    def _schedule_catalog_probe(self, request: Dict[str, Any], state: Dict[str, Any]) -> None:
        self._set_thumbnail_bridge_value(self._catalog_probe_result_envelope(request, "no_change", state))

    def _drain_queued_thumbnail_bridge_request(self) -> bool:
        """Start the latest compact request deferred by thumbnail single-flight."""

        self._ensure_thumbnail_runtime_state()
        with self._hmb_thumbnail_lock:
            if self._hmb_thumbnail_pending_key:
                return False
            queued = self._hmb_thumbnail_queued_bridge_request
            self._hmb_thumbnail_queued_bridge_request = None
        if not isinstance(queued, dict):
            return False
        current = self._current_state()
        if (
            _clean(queued.get("runtime_instance_id"))
            != self._thumbnail_runtime_id(current)
            or _clean(queued.get("project_uid"))
            != _clean(current.get("project_uid"))
            or _clean(queued.get("manifest_signature"))
            != _clean(current.get("manifest_signature"))
            or _non_negative_int(queued.get("scan_revision"))
            != _non_negative_int(current.get("scan_revision"))
        ):
            return False
        self._schedule_thumbnail_hydration(
            current,
            queued,
            compact_bridge=True,
            candidate_normalized=True,
            request_normalized=True,
        )
        return True

    def _schedule_thumbnail_hydration(
        self,
        candidate_state: Dict[str, Any],
        request_value: Any,
        *,
        compact_bridge: bool = False,
        candidate_normalized: bool = False,
        request_normalized: bool = False,
    ) -> Dict[str, Any]:
        """Hydrate one bounded batch off-thread with its own stale generation."""

        request = (
            dict(request_value)
            if request_normalized and isinstance(request_value, dict)
            else _normalize_thumbnail_request(request_value)
        )
        if not request:
            return _normalize_state(candidate_state)
        self._ensure_thumbnail_runtime_state()
        key = _clean(request.get("request_id"))[:128]
        active_request = False
        with self._hmb_thumbnail_lock:
            if self._hmb_thumbnail_pending_key:
                # True single-flight: a different request cannot spawn another
                # decoder thread. The browser recomputes remaining missing IDs
                # after this active bounded batch completes.
                active_request = True
                generation = self._hmb_thumbnail_generation
                if (
                    compact_bridge
                    and key != self._hmb_thumbnail_pending_key
                ):
                    # A remount may replace the browser's pending request while
                    # the previous decoder batch is still active. Retain only
                    # the latest compact intent and start it after completion;
                    # otherwise the old result is rejected by the new request
                    # ID and the loader can wait forever.
                    self._hmb_thumbnail_queued_bridge_request = dict(request)
            else:
                self._hmb_thumbnail_generation += 1
                generation = self._hmb_thumbnail_generation
                self._hmb_thumbnail_pending_key = key
                self._hmb_thumbnail_pending_result = None
                # A queued request from an older completed flight must never
                # run after this newer flight. This closes the small interval
                # between completion and deferred-queue draining.
                self._hmb_thumbnail_queued_bridge_request = None
        if active_request:
            current = dict(self._current_state())
            current["thumbnail_request"] = {}
            if not compact_bridge:
                current["thumbnail_busy"] = True
            return current

        hydration_base = (
            candidate_state
            if candidate_normalized
            else _normalize_state(candidate_state)
        )
        hydration_base["thumbnail_request"] = {}
        busy = dict(hydration_base)
        busy["thumbnail_busy"] = True
        busy["thumbnail_result"] = {}
        node_ref = weakref.ref(self)
        def resolve_host_event_loop(preferred: Any = None) -> Any:
            """Return only a live engine loop without constructing an Engine.

            Retained-mode value callbacks can be dispatched from a synchronous
            request thread, so ``asyncio.get_running_loop()`` alone is not a
            sufficient host contract.  EventManager owns the engine loop and
            exposes it specifically for cross-thread scheduling.
            """

            candidates: List[Any] = []
            if preferred is not None:
                candidates.append(preferred)
            try:
                candidates.append(asyncio.get_running_loop())
            except RuntimeError:
                pass
            except Exception as exc:
                _diagnostic_exception("Thumbnail hydration event-loop lookup", exc)
            try:
                from griptape_nodes.retained_mode.engine import has_current_engine  # type: ignore
                from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

                if has_current_engine():
                    candidates.append(GriptapeNodes.EventManager().event_loop)
            except ImportError:
                pass
            except Exception as exc:
                _diagnostic_exception(
                    "Active thumbnail hydration event-loop lookup",
                    exc,
                )
            seen: set[int] = set()
            for candidate in candidates:
                if candidate is None or id(candidate) in seen:
                    continue
                seen.add(id(candidate))
                try:
                    if candidate.is_running() and not candidate.is_closed():
                        return candidate
                except Exception:
                    continue
            return None

        event_loop = resolve_host_event_loop()
        host_context = contextvars.copy_context()

        def apply_result(result: Dict[str, Any]) -> None:
            owner = node_ref()
            if owner is None:
                return
            with owner._hmb_thumbnail_lock:
                generation_matches = (
                    generation == owner._hmb_thumbnail_generation
                    and key == owner._hmb_thumbnail_pending_key
                )
                if not generation_matches:
                    return
                if not owner._scan_owner_is_current():
                    # A deleted/replaced same-name node must not retain a dead
                    # single-flight slot that can later drain into a new node.
                    owner._hmb_thumbnail_pending_key = ""
                    owner._hmb_thumbnail_pending_result = None
                    owner._hmb_thumbnail_thread = None
                    owner._hmb_thumbnail_queued_bridge_request = None
                    return
            try:
                merged = _merge_async_thumbnail_result_with_live_state(
                    result,
                    hydration_base,
                    owner._current_state(),
                    request,
                    inputs_normalized=True,
                    request_normalized=True,
                )
                _store_shared_catalog_snapshot(merged, normalized=True)
                if compact_bridge:
                    merged = owner._store_thumbnail_state_silently(
                        merged,
                        normalized=True,
                    )
                    owner._publish_thumbnail_bridge_result(merged, request)
                else:
                    owner._publish_state(merged, normalized=True)
            except Exception as exc:
                # Keep the immutable worker result retrievable.  The next
                # retained-mode callback (including the browser watchdog's
                # idempotent same-request probe) can safely drain it on the
                # engine thread instead of leaving the UI permanently busy.
                _diagnostic_exception(
                    "Thumbnail completion publication failed",
                    exc,
                )
                with owner._hmb_thumbnail_lock:
                    if (
                        generation == owner._hmb_thumbnail_generation
                        and key == owner._hmb_thumbnail_pending_key
                        and not bool(getattr(owner, "_hmb_node_deleted", False))
                    ):
                        owner._hmb_thumbnail_pending_result = (
                            generation,
                            key,
                            {
                                "state": result,
                                "base": hydration_base,
                                "request": request,
                                "compact_bridge": compact_bridge,
                            },
                        )
                return
            with owner._hmb_thumbnail_lock:
                if (
                    generation != owner._hmb_thumbnail_generation
                    or key != owner._hmb_thumbnail_pending_key
                ):
                    return
                owner._hmb_thumbnail_pending_key = ""
                owner._hmb_thumbnail_thread = None
                owner._hmb_thumbnail_pending_result = None
            owner._drain_queued_thumbnail_bridge_request()

        def worker() -> None:
            owner = node_ref()
            if owner is None:
                return
            try:
                result = _hydrate_asset_thumbnails(
                    hydration_base,
                    request,
                    normalized=True,
                    request_normalized=True,
                )
            except Exception as exc:
                result = dict(hydration_base)
                result["thumbnail_busy"] = False
                result["thumbnail_revision"] = _non_negative_int(
                    hydration_base.get("thumbnail_revision")
                ) + 1
                result["thumbnail_result"] = {
                    "request_id": request["request_id"],
                    "project_uid": request["project_uid"],
                    "project_cache_uid": _clean(
                        request.get("project_cache_uid")
                        or hydration_base.get("project_cache_uid")
                    ),
                    "manifest_signature": request["manifest_signature"],
                    "scan_revision": request["scan_revision"],
                    "completed_asset_library_ids": [],
                    "failed_asset_library_ids": list(
                        request["asset_library_ids"]
                    ),
                }
                _diagnostic_exception("Background thumbnail hydration failed", exc)
            owner = node_ref()
            if owner is None:
                return
            with owner._hmb_thumbnail_lock:
                is_current = (
                    generation == owner._hmb_thumbnail_generation
                    and key == owner._hmb_thumbnail_pending_key
                    and not bool(getattr(owner, "_hmb_node_deleted", False))
                )
            if not is_current:
                return
            # Store the immutable completion before queueing it to the host.
            # ``call_soon_threadsafe`` may accept a callback immediately before
            # its loop is stopped/replaced; retaining this copy lets the next
            # official value callback/watchdog probe finish the same request.
            with owner._hmb_thumbnail_lock:
                if (
                    generation == owner._hmb_thumbnail_generation
                    and key == owner._hmb_thumbnail_pending_key
                    and not bool(getattr(owner, "_hmb_node_deleted", False))
                ):
                    owner._hmb_thumbnail_pending_result = (
                        generation,
                        key,
                        {
                            "state": result,
                            "base": hydration_base,
                            "request": request,
                            "compact_bridge": compact_bridge,
                        },
                    )
            # Resolve the manager-owned loop again after decoding.  Some hosts
            # deliver the request during a short bootstrap/remount interval in
            # which the loop was not yet observable at scheduling time.
            for retry_delay in (0.0, 0.02, 0.08, 0.20):
                if retry_delay:
                    time.sleep(retry_delay)
                completion_loop = host_context.copy().run(
                    resolve_host_event_loop,
                    event_loop,
                )
                if completion_loop is None:
                    continue
                try:
                    try:
                        completion_loop.call_soon_threadsafe(
                            apply_result,
                            result,
                            context=host_context.copy(),
                        )
                    except TypeError:
                        # Python/legacy loop compatibility; current bundled
                        # hosts support the explicit context argument. Keep
                        # the captured host identity on older loops as well.
                        completion_loop.call_soon_threadsafe(
                            host_context.copy().run,
                            apply_result,
                            result,
                        )
                    return
                except Exception as exc:
                    _diagnostic_exception(
                        "Background thumbnail result queue unavailable",
                        exc,
                    )
            # No loop accepted the callback. The pre-stored result remains
            # available to the next retained-mode callback.

        with self._hmb_thumbnail_lock:
            if (
                generation != self._hmb_thumbnail_generation
                or key != self._hmb_thumbnail_pending_key
                or bool(getattr(self, "_hmb_node_deleted", False))
            ):
                return busy
            thread = threading.Thread(
                target=worker,
                name=f"HMBImageAssetThumbnail-{generation}",
                daemon=True,
            )
            self._hmb_thumbnail_thread = thread
        thread.start()
        return busy

    def _consume_pending_thumbnail_result(self) -> bool:
        self._ensure_thumbnail_runtime_state()
        with self._hmb_thumbnail_lock:
            pending = self._hmb_thumbnail_pending_result
            if pending is None:
                return False
            generation, key, payload = pending
            generation_matches = (
                generation == self._hmb_thumbnail_generation
                and key == self._hmb_thumbnail_pending_key
            )
            if not generation_matches:
                self._hmb_thumbnail_pending_result = None
                return False
            if not self._scan_owner_is_current():
                self._hmb_thumbnail_pending_result = None
                self._hmb_thumbnail_pending_key = ""
                self._hmb_thumbnail_thread = None
                self._hmb_thumbnail_queued_bridge_request = None
                return False
        try:
            merged = _merge_async_thumbnail_result_with_live_state(
                payload.get("state"),
                payload.get("base"),
                self._current_state(),
                payload.get("request"),
                inputs_normalized=True,
                request_normalized=True,
            )
            _store_shared_catalog_snapshot(merged, normalized=True)
            if bool(payload.get("compact_bridge")):
                merged = self._store_thumbnail_state_silently(
                    merged,
                    normalized=True,
                )
                self._publish_thumbnail_bridge_result(
                    merged,
                    payload.get("request") or {},
                )
            else:
                self._publish_state(merged, normalized=True)
        except Exception as exc:
            # Leave the immutable completion retrievable for the next official
            # retained-mode callback instead of losing its terminal event.
            _diagnostic_exception("Pending thumbnail publication failed", exc)
            return False
        with self._hmb_thumbnail_lock:
            if (
                generation != self._hmb_thumbnail_generation
                or key != self._hmb_thumbnail_pending_key
            ):
                return False
            self._hmb_thumbnail_pending_result = None
            self._hmb_thumbnail_pending_key = ""
            self._hmb_thumbnail_thread = None
        self._drain_queued_thumbnail_bridge_request()
        return True

    def _schedule_catalog_scan(
        self,
        request_key: str,
        candidate_state: Dict[str, Any],
        scan: Callable[..., Any],
        failure_state: Dict[str, Any] | None = None,
        result_merger: Callable[
            [Dict[str, Any], Dict[str, Any], Dict[str, Any]],
            Dict[str, Any],
        ]
        | None = None,
        on_published: Callable[[Dict[str, Any]], None] | None = None,
        *,
        timeout_seconds: float | None = None,
        delay_notice_seconds: float | None = None,
        keep_editable: bool = False,
        candidate_normalized: bool = False,
        preview_additions: bool = False,
    ) -> Dict[str, Any]:
        """Publish a busy snapshot and run filesystem work off the UI thread.

        Identical reloads coalesce. A newer request, node deletion, or same-name
        replacement invalidates the older worker before it can publish.
        """

        self._ensure_scan_runtime_state()
        key = _clean(request_key)[:512] or "catalog-scan"
        with self._hmb_scan_lock:
            if self._hmb_scan_pending_key == key:
                current = self._current_state()
                current["scan_busy"] = not keep_editable
                return current
            if (
                getattr(self, "_hmb_fresh_registration_scan_key", "")
                and self._hmb_fresh_registration_scan_key != key
            ):
                self._hmb_fresh_registration_scan_key = ""
            self._hmb_scan_generation += 1
            generation = self._hmb_scan_generation
            request_id = f"scan-{generation}-{uuid.uuid4().hex[:12]}"
            self._hmb_scan_pending_key = key
            # A result stored by a host without a running event loop belongs
            # to the prior generation and must not be retained after a newer
            # user request supersedes it.
            self._hmb_scan_pending_result = None
            self._hmb_scan_delay_notice = None

        scan_base = dict(candidate_state) if candidate_normalized else _normalize_state(candidate_state)
        scan_import_revision = _non_negative_int(
            getattr(self, "_hmb_import_revision", 0)
        )
        busy = dict(scan_base)
        busy["scan_busy"] = not keep_editable
        busy["scan_delayed"] = False
        busy["scan_request_id"] = request_id
        busy["error"] = ""
        if candidate_normalized:
            busy = self._publish_state(busy, normalized=True, preserve_outputs=keep_editable)
        else:
            busy = self._publish_state(busy, preserve_outputs=True) if keep_editable else self._publish_state(busy)
        node_ref = weakref.ref(self)
        # Never instantiate/resolve Griptape's Engine from this UI callback.
        # In actual-host tests a cold EventManager lookup can take seconds.  A
        # running callback loop is sufficient for thread-safe publication; a
        # synchronous/legacy host uses the existing retained-mode consumption
        # fallback instead.
        event_loop = None
        try:
            event_loop = asyncio.get_running_loop()
        except RuntimeError:
            event_loop = None
        except Exception as exc:
            _diagnostic_exception("Background project scan event-loop lookup", exc)
        if event_loop is None:
            try:
                from griptape_nodes.retained_mode.engine import has_current_engine  # type: ignore
                from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

                # This guard is the important boundary: never let a catalog UI
                # callback lazily construct an Engine just to locate its loop.
                if has_current_engine():
                    event_loop = GriptapeNodes.EventManager().event_loop
            except ImportError:
                event_loop = None
            except Exception as exc:
                _diagnostic_exception(
                    "Active background project scan event-loop lookup",
                    exc,
                )
        host_context = contextvars.copy_context()

        def resolve_scan_event_loop(preferred: Any = None) -> Any:
            """Re-resolve the official host loop without constructing Engine."""

            candidates: List[Any] = []
            if preferred is not None:
                candidates.append(preferred)
            try:
                candidates.append(asyncio.get_running_loop())
            except RuntimeError:
                pass
            except Exception as exc:
                _diagnostic_exception(
                    "Background project scan event-loop refresh",
                    exc,
                )
            try:
                from griptape_nodes.retained_mode.engine import has_current_engine  # type: ignore
                from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

                if has_current_engine():
                    candidates.append(GriptapeNodes.EventManager().event_loop)
            except ImportError:
                pass
            except Exception as exc:
                _diagnostic_exception(
                    "Active background project scan event-loop refresh",
                    exc,
                )
            seen: set[int] = set()
            for candidate in candidates:
                if candidate is None or id(candidate) in seen:
                    continue
                seen.add(id(candidate))
                try:
                    if candidate.is_running() and not candidate.is_closed():
                        return candidate
                except Exception:
                    continue
            return None

        def apply_result(
            result: Dict[str, Any],
            media_by_uid: Dict[str, Any] | None,
        ) -> None:
            owner = node_ref()
            if owner is None:
                return
            with owner._hmb_scan_lock:
                generation_matches = (
                    generation == owner._hmb_scan_generation
                    and key == owner._hmb_scan_pending_key
                )
                if not generation_matches:
                    return
                if not owner._scan_owner_is_current():
                    owner._hmb_scan_pending_key = ""
                    owner._hmb_scan_thread = None
                    owner._hmb_scan_pending_result = None
                    return
            worker_result = result
            try:
                live_state = owner._current_state()
                merger = result_merger or _merge_async_scan_result_with_live_state
                result = merger(worker_result, scan_base, live_state)
                if (
                    media_by_uid is not None
                    and _non_negative_int(
                        getattr(owner, "_hmb_import_revision", 0)
                    ) == scan_import_revision
                ):
                    owner._replace_import_media(media_by_uid)
                result["scan_busy"] = False
                result["scan_delayed"] = False
                result["scan_request_id"] = request_id
                published = owner._publish_completed_catalog_scan(result, key)
                if on_published is not None:
                    owner._run_catalog_publication_callback(on_published, published)
            except Exception as exc:
                _diagnostic_exception("Catalog completion publication failed", exc)
                with owner._hmb_scan_lock:
                    if (
                        generation == owner._hmb_scan_generation
                        and key == owner._hmb_scan_pending_key
                        and not bool(getattr(owner, "_hmb_node_deleted", False))
                    ):
                        owner._hmb_scan_pending_result = (
                            generation,
                            key,
                            request_id,
                            {
                                "state": worker_result,
                                "media_by_uid": media_by_uid,
                                "scan_base": scan_base,
                                "scan_import_revision": scan_import_revision,
                                "result_merger": result_merger,
                                "on_published": on_published,
                            },
                        )
                return
            with owner._hmb_scan_lock:
                if (
                    generation != owner._hmb_scan_generation
                    or key != owner._hmb_scan_pending_key
                ):
                    return
                owner._hmb_scan_pending_key = ""
                owner._hmb_scan_thread = None
                owner._hmb_scan_pending_result = None

        completion_claimed = False
        watchdog: threading.Timer | None = None
        first_paint = None

        def scan_failure(exc: Exception) -> Dict[str, Any]:
            result = _normalize_state(first_paint or failure_state or candidate_state)
            result["error"] = str(exc)
            return result

        def publish_preview(preview: Dict[str, Any]) -> None:
            nonlocal scan_base
            owner = node_ref()
            if owner is None:
                return
            with owner._hmb_scan_lock:
                if (completion_claimed or generation != owner._hmb_scan_generation
                        or key != owner._hmb_scan_pending_key or not owner._scan_owner_is_current()):
                    return
            live = owner._current_state()
            visible = _merge_async_scan_result_with_live_state(preview, scan_base, live, normalized=True)
            visible.update(scan_busy=False, scan_request_id=request_id)
            # The visible cached metadata is the new baseline. Subsequent
            # changes from the startup check must supersede its old values.
            scan_base = owner._publish_scanned_catalog_state(visible, preserve_outputs=True)

        def worker() -> None:
            nonlocal first_paint
            owner = node_ref()
            if owner is None:
                return
            restore_persistent_thumbnails = True
            if key.startswith(("initial:", "project:", "deserialize:", "catalog:")):
                project = _project_root_text(scan_base.get("project_root"))
                scope = _project_root_text(scan_base.get("catalog_root"))
                session_key = _session_catalog_key("catalog", project) if project else _session_catalog_key("projects", scope)
                with _SHARED_CATALOG_CACHE_LOCK:
                    session = _CATALOG_READS.get(session_key)
                has_session = session is not None and session.done() and not session.cancelled() and session.exception() is None
                restore_persistent_thumbnails = not has_session
                if not has_session and scope:
                    try:
                        if project:
                            preview_base = scan_base
                            if key.startswith("project:"):
                                preview_base = _project_switch_preview_baseline(scan_base, project)
                            first_paint = _read_local_catalog_snapshot(project, preview_base)
                            if first_paint is not None:
                                _attach_published_catalog_thumbnails(first_paint)
                        else:
                            roster = _read_local_project_list(scope)
                            if roster:
                                first_paint = {**scan_base, "projects": roster}
                        if first_paint is not None and event_loop is not None and event_loop.is_running():
                            event_loop.call_soon_threadsafe(host_context.copy().run, publish_preview, first_paint)
                    except Exception as exc:
                        _diagnostic_warning("Local catalog preview unavailable", exc)
            try:
                if preview_additions and event_loop is not None and event_loop.is_running():
                    def offer_preview(value):
                        try:
                            event_loop.call_soon_threadsafe(host_context.copy().run, publish_preview, value)
                        except RuntimeError:
                            # A closing host can still consume the final retained result.
                            pass
                    scanned = scan(offer_preview)
                else:
                    scanned = scan()
                if (
                    isinstance(scanned, tuple)
                    and len(scanned) == 2
                    and isinstance(scanned[0], dict)
                ):
                    scanned_state, scanned_media = scanned
                    media_by_uid = (
                        dict(scanned_media)
                        if isinstance(scanned_media, dict)
                        else None
                    )
                else:
                    scanned_state = scanned
                    media_by_uid = None
                result = _normalize_state(scanned_state)
                if restore_persistent_thumbnails:
                    host_context.copy().run(_restore_cached_catalog_thumbnails, result)
                result["error"] = ""
            except Exception as exc:
                # A successful Add may supersede the preview's pending read.
                # Discard its obsolete result without reporting a failed refresh.
                if preview_additions:
                    with owner._hmb_scan_lock:
                        if generation != owner._hmb_scan_generation or key != owner._hmb_scan_pending_key:
                            return
                result = scan_failure(exc)
                media_by_uid = None
                _diagnostic_exception("Background project scan failed", exc)
            owner = node_ref()
            if owner is None:
                return
            with owner._hmb_scan_lock:
                is_current = (
                    generation == owner._hmb_scan_generation
                    and key == owner._hmb_scan_pending_key
                    and not bool(getattr(owner, "_hmb_node_deleted", False))
                )
                if not is_current:
                    return
            complete(result, media_by_uid)

        def complete(result: Dict[str, Any], media_by_uid: Dict[str, Any] | None) -> None:
            nonlocal completion_claimed
            owner = node_ref()
            if owner is None:
                return
            with owner._hmb_scan_lock:
                if (
                    completion_claimed
                    or generation != owner._hmb_scan_generation
                    or key != owner._hmb_scan_pending_key
                    or bool(getattr(owner, "_hmb_node_deleted", False))
                ):
                    return
                completion_claimed = True
                owner._hmb_scan_delay_notice = None
                if watchdog is not None:
                    watchdog.cancel()
                # Retain before enqueue for the same loop-stop race handled by
                # thumbnail hydration. A later retained callback and the
                # scheduled callback race on generation/key; only one can win.
                owner._hmb_scan_pending_result = (
                    generation,
                    key,
                    request_id,
                    {
                        "state": result,
                        "media_by_uid": media_by_uid,
                        "scan_base": scan_base,
                        "scan_import_revision": scan_import_revision,
                        "result_merger": result_merger,
                        "on_published": on_published,
                    },
                )
            # The host loop can become observable shortly after a remount. Use
            # the captured host ContextVar identity while re-resolving it, then
            # marshal the completion exactly once onto that loop.
            for retry_delay in (0.0, 0.02, 0.08, 0.20):
                if retry_delay:
                    time.sleep(retry_delay)
                completion_loop = host_context.copy().run(
                    resolve_scan_event_loop,
                    event_loop,
                )
                if completion_loop is None:
                    continue
                try:
                    try:
                        completion_loop.call_soon_threadsafe(
                            apply_result,
                            result,
                            media_by_uid,
                            context=host_context.copy(),
                        )
                    except TypeError:
                        completion_loop.call_soon_threadsafe(
                            host_context.copy().run,
                            apply_result,
                            result,
                            media_by_uid,
                        )
                    return
                except Exception as exc:
                    _diagnostic_exception(
                        "Background scan result queue unavailable",
                        exc,
                    )
            # Never call retained-mode host APIs from the worker.
            # A host without a running event loop consumes this result on its
            # next retained-mode callback or explicit process().
            # No loop accepted the callback. The pre-stored result remains
            # available to the next retained-mode callback/process().

        def launch() -> None:
            owner = node_ref()
            if owner is None:
                return
            with owner._hmb_scan_lock:
                if (
                    generation != owner._hmb_scan_generation
                    or key != owner._hmb_scan_pending_key
                    or bool(getattr(owner, "_hmb_node_deleted", False))
                ):
                    return
                thread = threading.Thread(
                    target=worker,
                    name=f"HMBImageAssetScan-{generation}",
                    daemon=True,
                )
                owner._hmb_scan_thread = thread
            thread.start()

        # Starting a daemon thread is bounded and does not require any retained-
        # mode manager.  Only the completed result is marshalled back to the
        # captured UI loop.
        if delay_notice_seconds is not None:
            def mark_delayed() -> None:
                owner = node_ref()
                if owner is None:
                    return
                with owner._hmb_scan_lock:
                    if (completion_claimed or generation != owner._hmb_scan_generation
                            or key != owner._hmb_scan_pending_key or owner._hmb_node_deleted):
                        return
                    owner._hmb_scan_delay_notice = (generation, key, request_id)
                loop = host_context.copy().run(resolve_scan_event_loop, event_loop)
                if loop is not None:
                    try:
                        loop.call_soon_threadsafe(host_context.copy().run, owner._publish_catalog_delay_notice)
                    except RuntimeError:
                        pass  # The next retained callback will consume the notice.

            watchdog = threading.Timer(delay_notice_seconds, mark_delayed)
        elif timeout_seconds is not None:
            def expire() -> None:
                message = (
                    "프로젝트 폴더 읽기가 지연되어 새로고침을 종료했습니다. 드라이브 연결을 확인한 뒤 다시 시도하세요."
                    if scan_base.get("language") != "en"
                    else "Project folder read timed out. Check the drive connection and try again."
                )
                complete(scan_failure(TimeoutError(message)), None)

            watchdog = threading.Timer(timeout_seconds, expire)
        if watchdog is not None:
            watchdog.daemon = True
            watchdog.start()
        launch()
        return busy

    def _run_catalog_publication_callback(
        self, callback: Callable[[Dict[str, Any]], None], published: Dict[str, Any],
    ) -> None:
        previous = bool(getattr(self, "_hmb_catalog_completion_active", False))
        self._hmb_catalog_completion_active = True
        try:
            callback(published)
        finally:
            self._hmb_catalog_completion_active = previous

    def _consume_pending_catalog_scan_result(self) -> bool:
        """Apply a worker result only from a retained-mode/UI callback."""

        self._ensure_scan_runtime_state()
        if bool(getattr(self, "_hmb_catalog_completion_active", False)):
            return False
        self._publish_catalog_delay_notice()
        with self._hmb_scan_lock:
            pending = self._hmb_scan_pending_result
            if pending is None:
                return False
            generation, key, request_id, payload = pending
            generation_matches = (
                generation == self._hmb_scan_generation
                and key == self._hmb_scan_pending_key
            )
            if not generation_matches:
                self._hmb_scan_pending_result = None
                return False
            if not self._scan_owner_is_current():
                self._hmb_scan_pending_result = None
                self._hmb_scan_pending_key = ""
                self._hmb_scan_thread = None
                return False
        try:
            live_state = self._current_state()
            merger = payload.get("result_merger")
            if not callable(merger):
                merger = _merge_async_scan_result_with_live_state
            result = merger(
                payload.get("state"),
                payload.get("scan_base"),
                live_state,
            )
            media_by_uid = payload.get("media_by_uid")
            if (
                isinstance(media_by_uid, dict)
                and _non_negative_int(
                    getattr(self, "_hmb_import_revision", 0)
                ) == _non_negative_int(payload.get("scan_import_revision"))
            ):
                self._replace_import_media(media_by_uid)
            result["scan_busy"] = False
            result["scan_delayed"] = False
            result["scan_request_id"] = request_id
            published = self._publish_completed_catalog_scan(result, key)
            on_published = payload.get("on_published")
            if callable(on_published):
                self._run_catalog_publication_callback(on_published, published)
        except Exception as exc:
            _diagnostic_exception("Pending catalog publication failed", exc)
            return False
        with self._hmb_scan_lock:
            if (
                generation != self._hmb_scan_generation
                or key != self._hmb_scan_pending_key
            ):
                return False
            self._hmb_scan_pending_result = None
            self._hmb_scan_pending_key = ""
            self._hmb_scan_thread = None
        return True

    def _publish_catalog_delay_notice(self) -> None:
        with self._hmb_scan_lock:
            notice = getattr(self, "_hmb_scan_delay_notice", None)
            if notice is None:
                return
            self._hmb_scan_delay_notice = None
            generation, key, request_id = notice
            if (generation != self._hmb_scan_generation or key != self._hmb_scan_pending_key
                    or self._hmb_scan_pending_result is not None or not self._scan_owner_is_current()):
                return
        live = self._current_state()
        if live.get("scan_busy") and live.get("scan_request_id") == request_id:
            self._publish_state({**live, "scan_delayed": True})

    def _load_catalog(self, root_value: Any) -> Dict[str, Any]:
        previous = self._current_state()
        preserve_outputs = False
        try:
            state = _load_project_catalog(
                root_value or str(DEFAULT_PROJECTS_ROOT),
                previous,
            )
        except Exception as exc:
            # Preserve the last verified pair when an owned project becomes
            # unavailable. Publishing an error must not publish stale media as
            # a fresh successful result.
            preserve_outputs = bool(_clean(previous.get("project_root")))
            state = dict(previous)
            state.update(
                {
                    "catalog_root": _project_root_text(root_value).replace("\\", "/"),
                    "error": str(exc),
                    "scan_revision": _non_negative_int(
                        previous.get("scan_revision")
                    )
                    + 1,
                }
            )
            state = _normalize_state(state)
            _diagnostic_exception("Project catalog scan failed", exc)
        return self._publish_state(state, preserve_outputs=True) if preserve_outputs else self._publish_state(state)

    def _retry_catalog_scan(self) -> Dict[str, Any]:
        """Retry discovery of the fixed catalog off-thread."""

        self._hmb_initial_catalog_scan_pending = False
        self._hmb_refresh_authority = None
        self._ensure_catalog_probe_runtime_state()
        with self._hmb_catalog_probe_lock:
            # Retire probes from the previous catalog snapshot before retrying.
            self._hmb_catalog_probe_generation += 1
            self._hmb_catalog_probe_pending_key = ""
            self._hmb_catalog_probe_pending_result = None
            self._hmb_catalog_probe_thread = None
            self._hmb_catalog_probe_pending_folder_signature = ""
            self._hmb_catalog_probe_pending_folder_since = 0.0
        requested_root = PRODUCTION_PROJECTS_ROOT
        previous = self._current_state()
        previous["asset_refresh_review"] = {}
        previous["asset_cleanup_request"] = {}
        candidate = dict(previous)
        candidate["catalog_root"] = requested_root
        candidate["error"] = ""
        captured_import_value = _get_parameter_raw(
            self,
            IMAGE_IMPORT_PARAMETER,
        )
        return self._schedule_catalog_scan(
            f"catalog:{requested_root.casefold()}",
            candidate,
            lambda: self._merge_captured_imports_into_scan(
                _load_project_catalog(requested_root, previous, use_shared_cache=False),
                captured_import_value,
            ),
            failure_state=candidate,
        )

    def _consume_pending_import_thumbnail_result(self) -> bool:
        """Apply a path preview only from the retained-mode callback thread."""

        self._ensure_import_thumbnail_runtime_state()
        with self._hmb_import_thumbnail_lock:
            pending = self._hmb_import_thumbnail_pending_result
            if pending is None:
                return False
            generation, results = pending
            if generation != self._hmb_import_thumbnail_generation:
                self._hmb_import_thumbnail_pending_result = None
                return False
            if self._hmb_import_thumbnail_processing_generation == generation:
                return False
            if not self._scan_owner_is_current():
                self._hmb_import_thumbnail_pending_result = None
                self._hmb_import_thumbnail_thread = None
                return False
            self._hmb_import_thumbnail_processing_generation = generation
        completed = False
        try:
            wire = _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
            detached_baseline = (
                type(wire) is str and wire is getattr(self, "_hmb_normalized_widget_json", None)
                and wire is self._hmb_last_accepted_widget_state
                and _committed_catalog_state(self, wire) is not None
                and not getattr(self, "_hmb_state_syncing", False)
                and not getattr(self, "_hmb_restoring_widget_state", False)
                and not getattr(self, "_hmb_widget_constructing", False)
            )
            # Decode our immutable wire, never borrow rows from the mutable
            # search view or normalize a client edit as a preview-only delta.
            if detached_baseline:
                live = self._with_current_work_notice(json.loads(wire))
                detached_baseline = live.get(WIDGET_RUNTIME_LEASE_KEY) == self._hmb_widget_runtime_lease
            else:
                live = self._current_state()
            if getattr(self, "_hmb_active_image_resolves", 0) and not any(
                row.get("selected") and row.get("media_signature")
                and row.get("path") == update[0] and row["media_signature"] != update[1]
                for row in live["assets"] if (update := results.get(row["source_uid"]))
            ):
                # Keep the newest preview queued until the verified selection
                # is published. A first thumbnail signature is presentation
                # metadata. A replacement of an already known file signature
                # must still invalidate an execution that captured the old one.
                return False
            merged = _merge_live_import_thumbnail_result(live, results, detached_baseline=detached_baseline)
            with self._hmb_import_thumbnail_lock:
                if (
                    generation != self._hmb_import_thumbnail_generation
                    or not self._scan_owner_is_current()
                ):
                    return False
            if merged is not None:
                self._publish_state(merged, normalized=True, preserve_outputs=True, reconcile_graph=False)
            completed = True
            return True
        except Exception as exc:
            _diagnostic_exception(
                "Imported image preview publication failed", exc,
            )
            return False
        finally:
            with self._hmb_import_thumbnail_lock:
                if self._hmb_import_thumbnail_processing_generation == generation:
                    self._hmb_import_thumbnail_processing_generation = 0
                if completed and generation == self._hmb_import_thumbnail_generation:
                    self._hmb_import_thumbnail_pending_result = None
                    self._hmb_import_thumbnail_thread = None

    def _hmb_commit_restored_image_media(self, state: Dict[str, Any]) -> None:
        """Accept verified legacy references without waking a half-restored graph."""
        self._hmb_last_applied_import_identity = None
        self._publish_state(
            dict(state, scan_revision=_non_negative_int(state.get("scan_revision")) + 1),
            preserve_outputs=True, reconcile_graph=False,
        )
        self._hmb_restored_image_media_pending = True

    def _hmb_restore_current_ui(self) -> None:
        """After consolidation, refresh only the live owner's media and previews."""
        if not getattr(self, "_hmb_restored_image_media_pending", False) or not self._scan_owner_is_current():
            return
        self._hmb_restored_image_media_pending = False
        live = self._current_state()
        self._schedule_live_import_thumbnail_hydration(live)
        # A running startup scan merges the live imports and publishes its
        # verified selection on completion. Never bypass that verification.
        if not live.get("scan_busy"):
            self._sync_output(live, normalized=True, selection_ready=True)

    def _schedule_live_import_thumbnail_hydration(
        self, state: Dict[str, Any],
    ) -> None:
        """Keep validated media immediate while decoding path previews later."""

        self._ensure_import_thumbnail_runtime_state()
        rows = [
            (_clean(asset.get("source_uid")), _clean(asset.get("path")))
            for asset in state.get("assets", [])
            if isinstance(asset, dict)
            and _clean(asset.get("source_kind")) == "user"
            and _non_negative_int(asset.get("import_index")) > 0
            and (_clean(asset.get("media_ref_kind")) == "path" or _is_macro_image_import(asset))
            and _clean(asset.get("source_uid"))
            and _clean(asset.get("path"))
        ]
        with self._hmb_import_thumbnail_lock:
            self._hmb_import_thumbnail_generation += 1
            self._hmb_import_thumbnail_processing_generation = 0
            generation = self._hmb_import_thumbnail_generation
            self._hmb_import_thumbnail_pending_result = None
            self._hmb_import_thumbnail_queued_task = None
        if not rows:
            return
        node_ref = weakref.ref(self)
        workflow = getattr(self, "workflow", None)
        if workflow is not None:
            with workflow.engine.bind_workflow(workflow):
                host_context = contextvars.copy_context()
        else:
            host_context = contextvars.copy_context()

        def active_loop() -> Any:
            try:
                loop = asyncio.get_running_loop()
                if loop.is_running() and not loop.is_closed():
                    return loop
            except RuntimeError:
                pass
            except Exception:
                pass
            try:
                from griptape_nodes.retained_mode.engine import has_current_engine  # type: ignore
                from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

                if has_current_engine():
                    loop = GriptapeNodes.EventManager().event_loop
                    if loop.is_running() and not loop.is_closed():
                        return loop
            except Exception:
                pass
            return None

        event_loop = active_loop()

        def is_current() -> bool:
            owner = node_ref()
            if owner is None:
                return False
            with owner._hmb_import_thumbnail_lock:
                return (
                    generation == owner._hmb_import_thumbnail_generation
                    and owner._scan_owner_is_current()
                )

        def run_once() -> None:
            results = host_context.copy().run(_hydrate_live_import_thumbnails, rows, is_current)
            owner = node_ref()
            if owner is None or not is_current():
                return
            with owner._hmb_import_thumbnail_lock:
                if generation != owner._hmb_import_thumbnail_generation:
                    return
                owner._hmb_import_thumbnail_pending_result = (
                    generation, results,
                )
            loop = host_context.copy().run(active_loop) or event_loop
            if loop is not None:
                try:
                    try:
                        loop.call_soon_threadsafe(
                            owner._consume_pending_import_thumbnail_result,
                            context=host_context.copy(),
                        )
                    except TypeError:
                        loop.call_soon_threadsafe(
                            host_context.copy().run,
                            owner._consume_pending_import_thumbnail_result,
                        )
                except Exception as exc:
                    _diagnostic_warning(
                        "Imported image preview callback queue unavailable", exc,
                    )
            # With no running host loop, the next retained-mode callback or
            # process() consumes the saved completion on its own thread.

        def worker() -> None:
            task: Callable[[], None] | None = run_once
            released = False
            try:
                while task is not None:
                    try:
                        task()
                    except Exception as exc:
                        _diagnostic_exception(
                            "Imported image preview worker failed", exc,
                        )
                    owner = node_ref()
                    if owner is None:
                        return
                    with owner._hmb_import_thumbnail_lock:
                        queued = owner._hmb_import_thumbnail_queued_task
                        if queued and queued[0] == owner._hmb_import_thumbnail_generation:
                            task = queued[1]
                            owner._hmb_import_thumbnail_queued_task = None
                        else:
                            owner._hmb_import_thumbnail_active_workers = max(
                                0, owner._hmb_import_thumbnail_active_workers - 1,
                            )
                            released = True
                            return
            finally:
                owner = node_ref()
                if owner is not None and not released:
                    with owner._hmb_import_thumbnail_lock:
                        owner._hmb_import_thumbnail_active_workers = max(
                            0, owner._hmb_import_thumbnail_active_workers - 1,
                        )

        thread = threading.Thread(
            target=worker,
            name=f"HMBImageImportPreview-{generation}",
            daemon=True,
        )
        with self._hmb_import_thumbnail_lock:
            if generation != self._hmb_import_thumbnail_generation:
                return
            if self._hmb_import_thumbnail_active_workers >= 2:
                # Keep only the newest pending input. An older blocked decoder
                # must not create an unbounded thread for every rapid edit.
                self._hmb_import_thumbnail_queued_task = (generation, run_once)
                return
            self._hmb_import_thumbnail_active_workers += 1
            self._hmb_import_thumbnail_thread = thread
            try:
                thread.start()
            except Exception as exc:
                self._hmb_import_thumbnail_active_workers = max(
                    0, self._hmb_import_thumbnail_active_workers - 1,
                )
                if generation == self._hmb_import_thumbnail_generation:
                    self._hmb_import_thumbnail_thread = None
                _diagnostic_warning("Imported image preview worker unavailable", exc)

    def _apply_import_value(self, value: Any, *, restored_state: Dict[str, Any] | None = None,
                            reconnected_value: Any = None) -> Dict[str, Any]:
        state = self._current_state() if restored_state is None else restored_state
        input_identity = _canonical_import_input_identity(value)
        last_identity = getattr(self, "_hmb_last_applied_import_identity", None)
        reconnected_uids: set[str] = set()
        if _flatten_import_values(reconnected_value):
            reconnected, _media = _normalize_import_input(reconnected_value, state["assets"], defer_thumbnail=True)
            previous_live = {row["source_uid"] for row in state["assets"]
                             if row["source_kind"] == "user" and row["import_index"]}
            reconnected_uids = {row["source_uid"] for row in reconnected} - previous_live
        if input_identity == last_identity and not reconnected_uids:
            # A fresh empty node is already authoritative. A hydrated state with
            # stale live rows is the sole empty-input exception and must still
            # execute once to remove them.
            if _flatten_import_values(value) or not _state_has_live_imports(state):
                return state
        if not _flatten_import_values(value):
            self._replace_import_media({})
            published = self._publish_state(_remove_live_imports(state))
            self._schedule_live_import_thumbnail_hydration(published)
            self._hmb_last_applied_import_identity = input_identity
            return published
        try:
            previous_imports = {_clean(row.get("source_uid")) for row in state.get("assets", [])}
            feedback_uids = set()
            workspace = state.get("image_bash_workspace") or {}
            if workspace:
                try:
                    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
                    for edge in _import_connection_snapshot(self).incoming_connections:
                        if (_clean(getattr(edge, "source_parameter_name", "")) != "output_image"
                                or not _clean(getattr(edge, "target_parameter_name", "")).startswith(IMAGE_IMPORT_PARAMETER)):
                            continue
                        owner = GriptapeNodes.NodeManager().get_node_by_name(edge.source_node_name)
                        metadata = getattr(owner, "metadata", {})
                        if (type(owner).__name__ != "HMBImageBash"
                                or metadata.get("hmb_image_bash_workspace_id") != workspace.get("workspace_id")
                                or metadata.get("hmb_image_bash_channel_uuid") != state["shot_routing"]["channel_uuid"]):
                            continue
                        output = getattr(owner, "parameter_output_values", {}).get("output_image")
                        for item in _flatten_import_values(output):
                            record = _import_record(item, 1, defer_thumbnail=True)
                            if record:
                                feedback_uids.add(record[0]["source_uid"])
                except Exception as exc:
                    _diagnostic_warning("Image Bash feedback classification unavailable", exc)
            state, media_by_uid = _merge_import_input(
                state, value, defer_thumbnail=True, reconnected_uids=reconnected_uids,
                restored_catalog=restored_state is not None,
            )
            if feedback_uids:
                for row in state.get("assets", []):
                    if row.get("source_uid") in feedback_uids and row.get("source_uid") not in previous_imports:
                        row["selected"] = False
                        row["selection_order"] = 0
                state = _normalize_state(state)
            self._replace_import_media(media_by_uid)
            previous_import_publication = bool(getattr(self, "_hmb_unrelated_import_publication", False))
            self._hmb_unrelated_import_publication = True
            try:
                # Both the import merger and the feedback branch above
                # already normalized the fresh, detached restore result.
                published = (self._publish_state(state, normalized=True)
                             if restored_state is not None else self._publish_state(state))
            finally:
                self._hmb_unrelated_import_publication = previous_import_publication
            self._schedule_live_import_thumbnail_hydration(published)
            # A non-empty aggregate that normalized to no concrete media is an
            # incomplete/unsupported host snapshot. Never latch it as success.
            if media_by_uid:
                self._hmb_last_applied_import_identity = input_identity
            else:
                self._hmb_last_applied_import_identity = None
            if reconnected_uids.intersection(media_by_uid):
                self._wake_prompt_image_reconnect()
            return published
        except Exception as exc:
            self._hmb_last_applied_import_identity = None
            state = dict(state)
            state["error"] = f"IMAGE_IMPORT_IN: {exc}"
            _diagnostic_exception("Image import failed", exc)
            return self._publish_state(state)

    def _wake_prompt_image_reconnect(self) -> None:
        """Wake red-row owners even when the recovered compact token is unchanged."""
        try:
            targets = {edge.target_node_name for edge in _import_connection_snapshot(self).outgoing_connections
                       if (edge.source_parameter_name, edge.target_parameter_name) in {
                           (SHOT_ASSET_OUTPUT_PARAMETER, "SHOT_ASSET_IN"), (OUTPUT_PARAMETER, "IMAGE_ASSET_IN"),
                       }}
            if not targets:
                return
            _flow, nodes = _hmb_shot_routing._same_flow_nodes(self)
            for node in nodes:
                wake = getattr(node, "_hmb_wake_reconnected_prompt_images", None)
                if node.name in targets and callable(wake):
                    wake(self)
        except Exception as exc:
            _diagnostic_warning("Prompt reconnect refresh could not be scheduled", exc)

    @staticmethod
    def _merge_captured_imports_into_scan(
        state: Dict[str, Any],
        import_value: Any,
        *,
        defer_thumbnail: bool = False,
    ) -> tuple[Dict[str, Any], Dict[str, Any] | None]:
        if not _flatten_import_values(import_value):
            return state, None
        merged, media_by_uid = _merge_import_input(
            state, import_value, defer_thumbnail=defer_thumbnail,
        )
        return merged, media_by_uid

    def _compute_manifest_poll(self, state, import_value=None):
        """A legacy poll is only an acknowledgement in manual-refresh sessions."""
        return state, None

    def _apply_manifest_poll(self, state: Dict[str, Any]) -> Dict[str, Any]:
        return state

    def _schedule_project_manifest_refresh(
        self, state: Dict[str, Any], catalog_root: str, import_value: Any
    ) -> Dict[str, Any]:
        """Explicit Refresh only: audit in the worker, never prune implicitly."""
        self._ensure_scan_runtime_state()
        self._hmb_refresh_authority = None
        state = dict(state)
        state["asset_refresh_review"] = {}
        folder = state.pop("refresh_folder", "")
        token = uuid.uuid4().hex
        project_root = _project_root_text(state.get("project_root"))
        report: Dict[str, Any] = {}

        def read_project(on_preview=None) -> Any:
            if folder:
                if not project_root:
                    raise ValueError("Select a project first." if state.get("language") == "en" else "프로젝트를 먼저 선택하세요.")
                scoped = _refresh_image_folder(state, catalog_root, folder, on_preview=on_preview)
                return self._merge_captured_imports_into_scan(scoped, import_value)
            refresh_inventories = {} if project_root else None
            if project_root:
                settings = get_site_settings(project_root, fresh=True)
                folders = []
                for link in [{"id": "hq", "label": "Ai_Ct_image", "root": project_root}, *settings["links"]]:
                    try:
                        audit_root = _site_root(Path(project_root), settings, link["id"])
                        audit = _audit_project_manifest_refresh(audit_root, inventories=refresh_inventories)
                    except (OSError, ValueError) as exc:
                        audit = {"project_root": link["root"], "safe_to_clean": False, "error": str(exc)}
                    folders.append({**audit, "site_id": link["id"], "label": link["label"]})
                report.update(_summarize_asset_refresh_folders(folders))
                report.update({
                    "request_id": token,
                    "project_root": project_root,
                    "site_revision": settings["revision"],
                    "project_uid": _clean(state.get("project_uid")),
                    "project_id": _clean(state.get("project_id")),
                    "status": "review" if report["safe_to_clean"] else "error",
                })
                if not report["safe_to_clean"]:
                    # Do not replace a verified catalog with a partial share walk.
                    return state
            loaded = _load_project_catalog(catalog_root, state, use_shared_cache=False,
                                           refresh_inventories=refresh_inventories)
            if project_root and (
                _project_root_text(loaded.get("project_root")).casefold() != project_root.casefold()
                or _clean(loaded.get("project_uid")) != _clean(state.get("project_uid"))
            ):
                raise ValueError("The selected project is no longer available; the previous catalog was retained.")
            if project_root and get_site_settings(project_root)["revision"] != report["site_revision"]:
                raise ValueError("검사 중 폴더 연결이 변경되었습니다. 새로고침 후 다시 확인하세요.")
            return self._merge_captured_imports_into_scan(loaded, import_value)

        def refresh(on_preview=None) -> Any:
            # An SMB read can outlive its UI deadline. Keep at most one such
            # explicit refresh active per node until the filesystem returns.
            if not self._hmb_project_refresh_io_lock.acquire(blocking=False):
                raise TimeoutError(
                    "이전 프로젝트 폴더 읽기가 아직 응답하지 않습니다. 드라이브 연결을 확인한 뒤 다시 시도하세요."
                    if state.get("language") != "en"
                    else "A previous project folder read is still pending. Check the drive connection and try again."
                )
            try:
                return read_project(on_preview)
            finally:
                self._hmb_project_refresh_io_lock.release()

        def merge(result: Dict[str, Any], base: Dict[str, Any], live: Dict[str, Any]) -> Dict[str, Any]:
            merged = _merge_async_scan_result_with_live_state(result, base, live, normalized=True)
            if not project_root or (folder and not report and not result.get("error")):
                return merged
            refresh_report = report
            if result.get("error"):
                refresh_report = {"request_id": token, "project_root": project_root,
                               "status": "error", "safe_to_clean": False,
                               "error": _clean(result.get("error"))}
            same_project = (
                _project_root_text(merged.get("project_root")).casefold() == project_root.casefold()
                and _clean(merged.get("project_uid")) == _clean(state.get("project_uid"))
            )
            if same_project:
                merged["asset_refresh_review"] = _normalize_asset_refresh_review(refresh_report)
                if refresh_report.get("error"):
                    merged["error"] = _clean(refresh_report["error"])
                if refresh_report.get("safe_to_clean") and refresh_report.get("missing_count"):
                    # Assigned only after the scheduler's owner/generation guard.
                    self._hmb_refresh_authority = copy.deepcopy(refresh_report)
            return _normalize_state(merged)

        return self._schedule_catalog_scan(
            f"refresh:{catalog_root.casefold()}:{_non_negative_int(state.get('refresh_revision'))}",
            state, refresh, failure_state=state, result_merger=merge,
            candidate_normalized=bool(folder), preview_additions=bool(folder),
            delay_notice_seconds=PROJECT_REFRESH_TIMEOUT_SECONDS,
        )

    def _schedule_project_manifest_cleanup(
        self, state: Dict[str, Any], request: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Consume one locally issued review token, then revalidate under lock."""
        self._ensure_scan_runtime_state()
        token = _clean(request.get("request_id"))
        key = f"refresh-cleanup:{token}"
        if self._hmb_scan_pending_key == key:
            return self._current_state()
        authority = getattr(self, "_hmb_refresh_authority", None)
        valid = (
            isinstance(authority, dict)
            and token and token == authority.get("request_id")
            and authority.get("safe_to_clean") is True
            and _project_root_text(authority.get("project_root")).casefold()
            == _project_root_text(state.get("project_root")).casefold()
            and _clean(authority.get("project_uid")) == _clean(state.get("project_uid"))
            and self._scan_owner_is_current()
        )
        if not valid:
            failed = dict(state)
            message = "Refresh this project again before confirming registration cleanup."
            failed["asset_refresh_review"] = {
                **dict(state.get("asset_refresh_review") or {}),
                "request_id": token or uuid.uuid4().hex,
                "project_root": _clean(state.get("project_root")),
                "status": "error", "safe_to_clean": False, "error": message,
            }
            failed["error"] = message
            return self._publish_state(failed)
        confirmed = copy.deepcopy(authority)
        logical_root = _project_root_text(confirmed["project_root"])
        self._hmb_refresh_authority = None  # Single use; even failure needs a new review.
        expected_generation = self._hmb_scan_generation + 1
        report: Dict[str, Any] = dict(confirmed)
        report["safe_to_clean"] = False
        captured_import = _get_parameter_raw(self, IMAGE_IMPORT_PARAMETER)

        def is_current() -> bool:
            if (bool(getattr(self, "_hmb_node_deleted", False))
                or self._hmb_scan_generation != expected_generation
                or self._hmb_scan_pending_key != key):
                return False
            current = self._current_state()
            return (
                _project_root_text(current.get("project_root")).casefold()
                == logical_root.casefold()
                and _clean(current.get("project_uid")) == _clean(confirmed.get("project_uid"))
                and get_site_settings(logical_root)["revision"] == confirmed["site_revision"]
            )

        def cleanup() -> Any:
            folders = []
            post_commit_read_failed = False
            with _site_mutation_lock(logical_root):
                settings = get_site_settings(logical_root, fresh=True)
                if settings["revision"] != confirmed["site_revision"]:
                    raise ValueError("폴더 연결이 변경되었습니다. 새로고침 후 다시 확인하세요.")
                for review in confirmed["folders"]:
                    result = review
                    if review.get("safe_to_clean") and review.get("missing_count"):
                        try:
                            owner = _site_root(Path(logical_root), settings, review["site_id"])
                            if _resolve_image_path(owner, strict=True) != Path(review["project_root"]):
                                raise ValueError("검사한 폴더가 변경되었습니다. 새로고침 후 다시 확인하세요.")
                            cleaned = _clean_project_manifest_refresh({**review, "request_id": token}, is_current)
                            post_commit_read_failed |= bool(cleaned.get("error"))
                            result = {**review, **cleaned}
                        except (OSError, ValueError, RuntimeError) as exc:
                            result = {**review, "safe_to_clean": False, "error": str(exc)}
                    folders.append(result)
            report.update(_summarize_asset_refresh_folders(folders))
            report.update({"status": "cleaned" if report["cleaned_count"] else "error", "safe_to_clean": False})
            if post_commit_read_failed or not report["cleaned_count"]:
                # The manifest commit succeeded; retain the last usable catalog
                # if the share became unavailable during post-write verification.
                return state
            loaded = _load_project_catalog(
                state["catalog_root"], state, use_shared_cache=False
            )
            if (
                _project_root_text(loaded.get("project_root")).casefold()
                != logical_root.casefold()
                or _clean(loaded.get("project_uid")) != _clean(confirmed.get("project_uid"))
            ):
                raise ValueError("Registration cleanup completed, but the project became unavailable; the previous catalog was retained.")
            return self._merge_captured_imports_into_scan(loaded, captured_import)

        def merge(result: Dict[str, Any], base: Dict[str, Any], live: Dict[str, Any]) -> Dict[str, Any]:
            merged = _merge_async_scan_result_with_live_state(result, base, live)
            if result.get("error"):
                report.update({"status": "cleaned" if report.get("cleaned_count") else "error", "safe_to_clean": False,
                               "error": _clean(result["error"])})
            merged["asset_refresh_review"] = _normalize_asset_refresh_review(report)
            if report.get("error"):
                merged["error"] = _clean(report["error"])
            return _normalize_state(merged)

        return self._schedule_catalog_scan(
            key, state, cleanup, failure_state=state, result_merger=merge,
            timeout_seconds=PROJECT_REFRESH_TIMEOUT_SECONDS,
        )

    @hmb_binding_mutation
    def _apply_site_settings(self, state, request):
        project_uid = request["project_uid"]
        root = _site_settings_project(state, project_uid)
        if not root:
            raise ValueError("프로젝트 목록을 새로고침 후 등록 폴더 설정을 다시 여세요.")
        receipt = {"request_id": request["request_id"], "project_uid": project_uid, "base_root": root}
        if request["action"] in ("browse_add", "update_links", "confirm"):
            confirmed_facts = None
            def prepare(profile):
                nonlocal confirmed_facts
                if state.get("project_root") == root:
                    catalog = {"catalog_root": state["catalog_root"], "projects": state["projects"]}
                    confirmed_facts = _read_verified_image_catalog(catalog, {"path": root}, state)
            def publish(result):
                if not self._scan_owner_is_current():
                    return
                self._hmb_site_settings_result = result
                live = self._current_state()
                changed = False
                if root == live.get("project_root") and "revision" in result:
                    profile = get_site_settings(root)
                    revision = profile["revision"]
                    if result["revision"] == revision:
                        if result["ok"] and confirmed_facts and confirmed_facts.get("_site_catalog_revision") == revision:
                            changed = (live.get("site_catalog_revision"), live.get("manifest_signature"), live.get("folder_signature")) != (
                                revision, confirmed_facts["manifest_signature"], confirmed_facts["folder_signature"])
                            if changed:
                                live = _merge_scan_with_state(confirmed_facts, live)
                                live["site_catalog_revision"] = revision
                        else:
                            # If a catalog read failed after an unlink was saved,
                            # immediately retire only rows from removed roots.
                            allowed = {"hq", *(link["id"] for link in profile["links"])}
                            folders = [folder for folder in live["folders"] if _site_location(folder)[0] in allowed]
                            if folders != live["folders"]:
                                facts = {**live, "folders": folders, "assets": [asset for asset in live["assets"]
                                    if asset.get("source_kind") == "project" and _site_location(asset.get("relative_path"))[0] in allowed]}
                                live = _merge_scan_with_state(facts, live)
                                live["site_catalog_revision"] = revision
                                changed = True
                if changed:
                    self._hmb_refresh_authority = None
                    live["asset_refresh_review"] = {}
                self._publish_state(live, preserve_outputs=not changed)
            published = self._publish_state(state, preserve_outputs=True)
            run_site_folder_command(self, root, project_uid, request, "image", publish, prepare_catalog=prepare)
            return published
        if request["action"] != "save":
            try:
                receipt.update(get_site_settings(root, fresh=request["action"] == "get"), ok=True, message="")
                if request["action"] == "picked":
                    receipt["picked_root"] = _clean(_get_parameter_raw(self, SITE_FOLDER_DRAFT_PARAMETER))
            except (OSError, ValueError) as exc:
                receipt.update(ok=False, message=str(exc))
            self._hmb_site_settings_result = receipt
            return self._publish_state(state, preserve_outputs=True)
        captured = _get_parameter_raw(self, IMAGE_IMPORT_PARAMETER)

        def save_and_read():
            revision = request.get("expected_revision")
            if not isinstance(revision, str) or not revision:
                raise ValueError("등록 폴더 설정을 다시 열어 최신 목록을 확인하세요.")
            with _site_mutation_lock(root):
                profile = save_site_settings(root, request.get("links"), request.get("write_site_id"), revision)
            receipt.update(profile, ok=True, message="")
            if project_uid != state.get("project_uid"):
                return state
            loaded = _load_project_catalog(state["catalog_root"], state, use_shared_cache=False)
            return self._merge_captured_imports_into_scan(loaded, captured)

        def merge(result, base, live):
            error = _clean(result.get("error"))
            if not receipt.get("ok"):
                receipt.update(ok=False, message=error or "등록 폴더 설정을 저장하지 못했습니다.")
            elif error:
                receipt["message"] = f"등록 폴더를 저장했습니다. 목록을 다시 읽는 중 오류: {error}"
            self._hmb_site_settings_result = dict(receipt)
            return _merge_async_scan_result_with_live_state(result, base, live)

        self._hmb_refresh_authority = None
        state["asset_refresh_review"] = {}
        return self._schedule_catalog_scan(
            "sites:" + request["request_id"], state, save_and_read, failure_state=state, result_merger=merge,
        )

    def _apply_widget_state(self, value: Any) -> Dict[str, Any]:
        expanded = self._expand_widget_edit(value)
        # The native setter echoes the exact canonical value it received from
        # before_value_set. Admission above still validates the live lease and
        # workspace commands. Reuse the detached rows from decoding that echo.
        if (isinstance(value, str) and value == getattr(self, "_hmb_normalized_widget_json", None)
                and value == self._hmb_last_accepted_widget_state):
            state = expanded
        else:
            state = _normalize_state(expanded)
        state["catalog_root"] = PRODUCTION_PROJECTS_ROOT
        site_request = state.pop("site_settings_request", None)
        if site_request and site_request == getattr(self, "_hmb_live_site_request", None):
            self._hmb_live_site_request = None
            return self._apply_site_settings(state, site_request)
        cleanup_request = dict(state.get("asset_cleanup_request") or {})
        state["asset_cleanup_request"] = {}
        # A displayed report is not a durable permission to modify a project.
        # Switching projects invalidates both the report and its private token.
        authority = getattr(self, "_hmb_refresh_authority", None)
        if isinstance(authority, dict) and (
            _project_root_text(authority.get("project_root")).casefold()
            != _project_root_text(state.get("project_root")).casefold()
            or _clean(authority.get("project_uid")) != _clean(state.get("project_uid"))
        ):
            self._hmb_refresh_authority = None
        review = state.get("asset_refresh_review") or {}
        if review and _project_root_text(review.get("project_root")).casefold() != _project_root_text(state.get("project_root")).casefold():
            state["asset_refresh_review"] = {}
        if cleanup_request:
            return self._schedule_project_manifest_cleanup(state, cleanup_request)
        thumbnail_request = dict(state.get("thumbnail_request") or {})
        state["thumbnail_request"] = {}
        disconnect_import_uid = _normalize_disconnect_import_uid(
            state.get("disconnect_import_uid")
        )
        state["disconnect_import_uid"] = ""
        if disconnect_import_uid:
            try:
                authoritative_matches = [
                    asset
                    for asset in state.get("assets", [])
                    if _clean(asset.get("source_uid")) == disconnect_import_uid
                    and _clean(asset.get("source_kind")) == "user"
                    and _non_negative_int(asset.get("import_index")) > 0
                ]
                if (
                    len(authoritative_matches) != 1
                    or disconnect_import_uid not in self._hmb_import_media_by_uid
                ):
                    raise RuntimeError(
                        "The requested external image is no longer an active "
                        "IMAGE_IMPORT_IN source."
                    )
                _disconnect_import_connection(self, disconnect_import_uid)

                # DeleteConnectionRequest is authoritative.  Its removal hook
                # normally refreshes the ParameterList synchronously; this
                # exact-UID filter also prevents a successful graph deletion
                # from briefly repainting the stale card during host updates.
                state = self._current_state()
                state["disconnect_import_uid"] = ""
                state["assets"] = [
                    dict(asset)
                    for asset in state.get("assets", [])
                    if not (
                        _clean(asset.get("source_kind")) == "user"
                        and _clean(asset.get("source_uid"))
                        == disconnect_import_uid
                    )
                ]
                remaining_media = dict(self._hmb_import_media_by_uid)
                remaining_media.pop(disconnect_import_uid, None)
                self._replace_import_media(remaining_media)
                state["scan_revision"] = _non_negative_int(
                    state.get("scan_revision")
                ) + 1
                state["error"] = ""
                return self._publish_state(state)
            except Exception as exc:
                state["error"] = f"IMAGE_IMPORT_IN disconnect: {exc}"
                _diagnostic_warning("External image disconnect rejected", exc)
                return self._publish_state(state)
        registration_request = dict(state.get("asset_registration_request") or {})
        state["asset_registration_request"] = {}
        if registration_request:
            request_snapshot = _normalize_asset_registration_request(
                registration_request
            )
            if not request_snapshot:
                state["asset_registration_result"] = {
                    "request_id": _clean(registration_request.get("request_id")),
                    "ok": False,
                    "asset_library_id": _clean(
                        registration_request.get("asset_library_id")
                    ),
                    "message": "Asset registration request is incomplete.",
                }
                state["error"] = (
                    "Asset registration: Asset registration request is incomplete."
                )
                return self._publish_state(state)

            # The request itself is only an intent.  Keep the last verified
            # catalog and outputs visible while copy/fsync/manifest locking and
            # the authoritative single-row patch are owned by this worker.
            state["asset_registration_result"] = {}
            captured_import_value = _get_parameter_raw(
                self,
                IMAGE_IMPORT_PARAMETER,
            )
            captured_import_media = dict(self._hmb_import_media_by_uid)
            cleanup_edges: List[tuple[Any, str, str]] = []
            cleanup_capture_error = ""
            if _clean(request_snapshot.get("source_kind")) == "user":
                try:
                    cleanup_edges = _capture_import_registration_edges(
                        self, _clean(request_snapshot.get("source_uid")),
                    )
                except Exception as exc:
                    cleanup_capture_error = str(exc)

            def register_and_patch() -> Any:
                try:
                    registered = _apply_asset_registration(state, request_snapshot, captured_import_media, normalized=True)
                except _RegistrationFieldConflict as exc:
                    if state.get("language") == "ko":
                        raise ValueError(exc.korean_message()) from exc
                    raise
                if not _flatten_import_values(captured_import_value):
                    return registered
                return _merge_import_input(registered, captured_import_value)

            cleanup_finished = False

            def finish_registration(published: Dict[str, Any]) -> None:
                nonlocal cleanup_finished
                if cleanup_finished:
                    return
                cleanup_finished = True
                result = dict(published.get("asset_registration_result") or {})
                if (not result.get("ok")
                    or _clean(result.get("request_id")) != _clean(request_snapshot.get("request_id"))
                    or _clean(request_snapshot.get("source_kind")) != "user"
                    or not self._scan_owner_is_current()):
                    return
                # Publication above transfers every Shot and its authored Prompt
                # row before any connection callback can retire the live import.
                warnings = []
                if cleanup_capture_error:
                    warnings.append("The registered image is saved; input cleanup was unavailable.")
                try:
                    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

                    for source_node, source_parameter, target_name in cleanup_edges:
                        try:
                            # A changed/replaced connection during a slow Add is
                            # newer user intent; never delete it by display index.
                            snapshot = _import_connection_snapshot(self)
                            current = [edge for edge in snapshot.incoming_connections
                                       if _clean(getattr(edge, "target_parameter_name", "")) == target_name]
                            if not current:
                                _remove_import_child_parameter(self, target_name)
                                continue
                            if (len(current) != 1
                                or GriptapeNodes.NodeManager().get_node_by_name(current[0].source_node_name) is not source_node
                                or _clean(current[0].source_parameter_name) != source_parameter):
                                warnings.append("An input changed during Add and was left connected.")
                                continue
                            _retire_registered_import_connection(
                                self, _clean(request_snapshot.get("source_uid")), target_name,
                                previous_assets=state.get("assets", []),
                            )
                        except Exception as exc:
                            warnings.append(f"Registered image saved; input cleanup: {exc}")
                    if not cleanup_edges and not cleanup_capture_error and _flatten_import_values(
                        _get_parameter_raw(self, IMAGE_IMPORT_PARAMETER)
                    ):
                        warnings.append("A shared/multi-image input was retained to preserve its other images.")
                except Exception as exc:
                    warnings.append(f"Registered image saved; input cleanup: {exc}")
                if warnings:
                    state_now = dict(self._current_state())
                    result["message"] = " ".join(filter(None, (
                        _clean(result.get("message")), *dict.fromkeys(warnings),
                    )))
                    state_now["asset_registration_result"] = result
                    self._publish_state(state_now)

            return self._schedule_catalog_scan(
                (
                    f"registration:{_clean(request_snapshot.get('project_uid'))}:"
                    f"{_clean(request_snapshot.get('request_id'))}"
                ),
                state,
                register_and_patch,
                failure_state=state,
                candidate_normalized=True,
                result_merger=lambda result, base, live: (
                    _merge_async_registration_result_with_live_state(
                        result,
                        base,
                        live,
                        request_snapshot,
                        for_publication=True,
                    )
                ),
                on_published=finish_registration,
            )
        refresh_requested = _non_negative_int(
            state.get("refresh_revision")
        ) > _non_negative_int(self._hmb_refresh_revision)
        captured_import_value = _get_parameter_raw(
            self,
            IMAGE_IMPORT_PARAMETER,
        )
        if refresh_requested and state.get("error"):
            return self._retry_catalog_scan()
        if refresh_requested:
            return self._schedule_project_manifest_refresh(
                state, PRODUCTION_PROJECTS_ROOT, captured_import_value
            )
        requested_path = _clean(state.get("project_root")).replace("\\", "/")
        selected_record = next(
            (
                item
                for item in state["projects"]
                if _clean(item.get("path")).casefold()
                == requested_path.casefold()
            ),
            None,
        )
        expected_uid = (
            _clean(selected_record.get("project_uid"))
            if isinstance(selected_record, dict)
            else ""
        )
        if (
            requested_path
            and selected_record is not None
            and _clean(state.get("project_uid")) != expected_uid
        ):
            return self._schedule_catalog_scan(
                f"project:{requested_path.casefold()}:{expected_uid}",
                state,
                lambda: self._merge_captured_imports_into_scan(
                    _select_catalog_project(state, requested_path),
                    captured_import_value,
                ),
                candidate_normalized=True,
            )
        if thumbnail_request:
            self._ensure_thumbnail_runtime_state()
            with self._hmb_thumbnail_lock:
                thumbnail_worker_active = bool(
                    self._hmb_thumbnail_pending_key
                )
            if not thumbnail_worker_active:
                return self._schedule_thumbnail_hydration(
                    state,
                    thumbnail_request,
                    candidate_normalized=True,
                    request_normalized=True,
                )
            # A repeated presentation request may ride along with a newer
            # selection/order edit while the single worker is active. Ignore
            # only the thumbnail intent; semantic output/reconcile below must
            # still observe that live edit immediately.
        normalized = self._sync_output(state, normalized=True)
        # Search, language, folder, and display edits must not scan the flow.
        # Advertise only when the bounded catalog visible to peers changed;
        # lifecycle reloads and process() retain their force-style paths.
        catalog_identity = _shot_routing_catalog_identity(normalized, normalized=True)
        if catalog_identity != getattr(
            self, "_hmb_last_reconciled_shot_catalog_identity", ""
        ):
            self._reconcile_hmb_shot_routing(catalog_identity)
        return normalized

    def _queue_cgt_work_start(self, request: Dict[str, Any], previous: Dict[str, Any], committed: Dict[str, Any]) -> None:
        """Notify a successful explicit commit, independently of dialog reads.

        The CGT child owns its durable single-write claim. This queue is never
        populated by Run, catalog/preview, serialization, or workflow restore.
        """
        before = copy.deepcopy(previous.get("shot_hierarchy") or {})
        binding = copy.deepcopy(committed.get("shot_hierarchy") or {})
        candidates = [m for m in binding.get("members", []) if m.get("origin") == "cgt"]
        if not any(member.get("status") == "Wait" for member in candidates):
            return
        identity = _hmb_shot_routing.hierarchy_project_key(committed)
        operation = "cgt-" + _sha256_canonical({"session": request["session_id"], "request": request["request_id"],
            "project": identity, "members": sorted(m["cgt_task_id"] for m in candidates)})
        if not hasattr(self, "_hmb_cgt_work_lock"):
            self._hmb_cgt_work_lock = threading.RLock()
            self._hmb_cgt_work_seen = set()
            self._hmb_cgt_work_pending = []
            self._hmb_cgt_work_ready = []
            self._hmb_cgt_work_thread = None
        with self._hmb_cgt_work_lock:
            if operation in self._hmb_cgt_work_seen:
                return
            if len(self._hmb_cgt_work_pending) >= 8 or len(self._hmb_cgt_work_seen) >= 256:
                raise RuntimeError("CGT start notification queue is full")
            self._hmb_cgt_work_seen.add(operation)
            notice = _normalize_cgt_work_start_notice({"schema": "hmb-cgt-work-start-notice-v1",
                "request_id": operation, "status": "queued"})
            self._hmb_cgt_work_notice = (identity, notice)
            self._publish_state({**committed, "cgt_work_start_notice": notice}, preserve_outputs=True)
            self._hmb_cgt_work_pending.append({"operation": operation, "identity": identity,
                "project_id": _clean(committed.get("project_id")), "previous": before, "binding": binding,
                "cgt_project_id": (binding.get("cgt_scope") or {}).get("project_id")})
            if self._hmb_cgt_work_thread is not None:
                return
            context = contextvars.copy_context()
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is None:
                try:
                    from griptape_nodes.retained_mode.engine import has_current_engine
                    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
                    if has_current_engine():
                        loop = GriptapeNodes.EventManager().event_loop
                except (ImportError, AttributeError):
                    pass
            owner = self

            def worker() -> None:
                import _hmb_cgt
                while True:
                    with owner._hmb_cgt_work_lock:
                        if not owner._hmb_cgt_work_pending:
                            owner._hmb_cgt_work_thread = None
                            return
                        job = owner._hmb_cgt_work_pending.pop(0)
                    try:
                        result = _hmb_cgt.start_own_wait_after_commit(job["project_id"],
                            previous_binding=job["previous"], committed_binding=job["binding"],
                            commit_request_id=job["operation"], cgt_project_id=job["cgt_project_id"], include_bound_wait=True)
                    except Exception:
                        result = {"schema": "hmb-cgt-work-start-result-v1", "status": "unknown", "failed_count": 1}
                    with owner._hmb_cgt_work_lock:
                        owner._hmb_cgt_work_ready.append((job, result))
                    if loop is not None and loop.is_running():
                        loop.call_soon_threadsafe(context.copy().run, owner._consume_cgt_work_results)

            self._hmb_cgt_work_thread = threading.Thread(target=worker, name="HMB-CGT-work-start", daemon=True)
            self._hmb_cgt_work_thread.start()

    @hmb_binding_mutation
    def _consume_cgt_work_results(self) -> None:
        lock = getattr(self, "_hmb_cgt_work_lock", None)
        if lock is None:
            return
        with lock:
            ready, self._hmb_cgt_work_ready = self._hmb_cgt_work_ready, []
        for job, result in ready:
            if bool(getattr(self, "_hmb_node_deleted", False)) or not self._scan_owner_is_current():
                continue
            current = self._current_state()
            if _hmb_shot_routing.hierarchy_project_key(current) != job["identity"]:
                continue
            binding = current.get("shot_hierarchy") or {}
            if binding.get("cgt_scope") != job["binding"].get("cgt_scope"):
                continue
            # Rebase only authenticated factual status, never names, grouping,
            # Shot UUIDs, inputs, or media. A newer status wins over this reply.
            old = {m.get("cgt_task_id"): m for m in job["binding"].get("members", []) if m.get("origin") == "cgt"}
            observed = {m.get("task_id"): m for m in result.get("observed_tasks", []) if isinstance(m, dict)}
            changed = False
            for member in binding.get("members", []):
                prior, fact = old.get(member.get("cgt_task_id")), observed.get(member.get("cgt_task_id"))
                if (member.get("origin") != "cgt" or not prior or not fact
                        or any(member.get(k) != prior.get(k) for k in ("cgt_identity", "source_name", "artist", "status"))
                        or member.get("cgt_identity") != fact.get("identity")
                        or member.get("source_name") != fact.get("source_name") or member.get("artist") != fact.get("artist")):
                    continue
                status = fact.get("status")
                if (isinstance(status, str) and status and len(status) <= 256
                        and all(ord(char) >= 32 for char in status) and status != member.get("status")):
                    member["status"] = status
                    changed = True
            if changed:
                binding["revision"] = min((1 << 53) - 1, _non_negative_int(binding.get("revision")) + 1)
                current["shot_hierarchy"] = binding
            active = getattr(self, "_hmb_cgt_work_notice", None)
            if active and active[1].get("request_id") == job["operation"]:
                status = result.get("status") if result.get("schema") == "hmb-cgt-work-start-result-v1" else "unknown"
                notice = _normalize_cgt_work_start_notice({**result, "schema": "hmb-cgt-work-start-notice-v1",
                    "status": status if status in {"completed", "partial", "failed", "unknown"} else "unknown",
                    "request_id": job["operation"]})
                self._hmb_cgt_work_notice = (job["identity"], notice)
                current["cgt_work_start_notice"] = notice
            self._publish_state(current, preserve_outputs=True)

    def _request_cgt_read(self, request: Dict[str, Any], *, path_restore: tuple | None = None) -> None:
        """One bounded worker, newest pending intent, host-loop-only publication."""
        current = self._current_state()
        if (request.get("runtime_instance_id") != self._thumbnail_runtime_id(current)
                or request.get("project_identity") != _hmb_shot_routing.hierarchy_project_key(current)
                or not request.get("session_id") or not request.get("request_id")):
            return
        if request.get("operation") == "cgt_path_restore":
            if (path_restore is None or not path_restore[1]
                    or path_restore != (getattr(self, "_hmb_cgt_restore_epoch", 0), _cgt_path_restore_candidate(current))):
                return
        elif path_restore is not None:
            return
        if not hasattr(self, "_hmb_cgt_lock"):
            self._hmb_cgt_lock = threading.RLock()
            self._hmb_cgt_generation = 0
            self._hmb_cgt_pending = None
            self._hmb_cgt_ready = None
            self._hmb_cgt_thread = None
            self._hmb_cgt_session = None
            self._hmb_cgt_cancel = threading.Event()
        with self._hmb_cgt_lock:
            if path_restore is not None and self._hmb_cgt_session is not None:
                # Never replace a user's open CGT chooser with a background read.
                self._hmb_cgt_restore_attempt = None
                return
            if request["operation"] == "cgt_cancel":
                if request["session_id"] != self._hmb_cgt_session:
                    return
                self._hmb_cgt_cancel.set()
                self._hmb_cgt_generation += 1
                self._hmb_cgt_session = None
                self._hmb_cgt_image_choice = None
                self._hmb_cgt_pending = None
                self._hmb_cgt_ready = None
                self._schedule_cgt_path_restore()
                return
            if (path_restore is None and self._hmb_cgt_session is not None
                    and self._hmb_cgt_session == getattr(self, "_hmb_cgt_restore_session", None)):
                self._hmb_cgt_restore_session = None
                self._hmb_cgt_restore_attempt = None
            command = request.get("hierarchy_request")
            if request["operation"] == "cgt_confirm":
                stored_binding = current.get("shot_hierarchy")
                current = self._with_verified_cgt_path(current)
                failure = "EDIT_LOCKED"
                try:
                    if getattr(self, "_hmb_redistribution_reply", None):
                        raise ValueError("샷 재분배가 끝난 뒤 다시 시도하세요.")
                    if getattr(self, "_hmb_shot_retirement", None):
                        self._reconcile_hmb_shot_routing()
                        raise ValueError("이전 샷 삭제를 동기화한 뒤 다시 시도하세요.")
                    if bool(getattr(self, "lock", False)) or str(getattr(self, "state", "")).casefold() == "resolving":
                        raise ValueError("Griptape 편집 잠금")
                    failure = "SOURCE_CHANGED"
                    if request.get("bind_only"):
                        basket = (getattr(self, "metadata", {}) or {}).get("hmb_shot_basket_v1")
                        if (not isinstance(basket, dict) or basket.get("kind") != "image"
                                or basket.get("cgt_required") is not True
                                or basket.get("project_id") != current.get("project_id")):
                            raise ValueError("현재 로동마트 프로젝트에서 CGT 샷을 선택하세요.")
                    failure = "SHOT_STRUCTURE_CHANGED"
                    # A media/status refresh is not an edit of the Shot forest.
                    command = _hmb_shot_routing.rebase_shot_hierarchy_edit(current, command)
                    if (command["version"] == 1 and command["removed_member_ids"]
                            or command["version"] == 2 and request.get("bind_only")):
                        raise ValueError("샷 삭제는 최신 샷 관리기에서 확인하세요.")
                    binding = command.get("binding") or {}
                    scope_id = (binding.get("cgt_scope") or {}).get("project_id")
                    target = None
                    local = _is_local_shot_confirmation(stored_binding, command)
                    if binding.get("project_identity") != request["project_identity"] or (not request["project_identity"] and not local):
                        failure = "PROJECT_UNAVAILABLE"
                        # Only a target resolved for this dialog may cross project
                        # scopes. No path from a widget becomes a scan root.
                        choice = getattr(self, "_hmb_cgt_image_choice", None)
                        if (request.get("bind_only") or not scope_id or not choice
                                or choice[:3] != (request["session_id"], scope_id, binding.get("cgt_account_id"))
                                or _cgt_project_identity(choice[3]) != binding.get("project_identity")):
                            raise ValueError("CGT 프로젝트와 일치하는 이미지 프로젝트를 선택하세요.")
                        target = choice[3]
                        request = dict(request, _image_target=target)
                    failure = "SHOT_STRUCTURE_CHANGED"
                    prepared = _apply_cgt_project_edit(current, command, target)
                    failure = "EDIT_LOCKED"
                    self._assert_shot_confirmation_allowed(current, prepared, command)
                    failure = "SOURCE_CHANGED"
                    if (request.get("cgt_project_id") and scope_id
                            and request["cgt_project_id"].lower() != scope_id.lower()):
                        raise ValueError("확정할 CGT 프로젝트가 선택한 샷 범위와 다릅니다.")
                    request = dict(request, hierarchy_request=command, _local_confirm=local,
                                   cgt_project_id=scope_id or request.get("cgt_project_id", ""))
                except (ValueError, TypeError, KeyError, RuntimeError) as exc:
                    # The editor must receive a terminal response, not a native
                    # SetParameterValue failure followed by a 30-second wait.
                    if isinstance(exc, _PickerReadBusy):
                        failure = "PICKER_READ_BUSY"
                    elif isinstance(exc, _CgtProjectInUse):
                        failure = "PROJECT_IN_USE"
                    self._hmb_cgt_cancel.set()
                    self._hmb_cgt_generation += 1
                    self._hmb_cgt_pending = None
                    self._hmb_cgt_ready = None
                    response = {key: request[key] for key in ("schema", "version", "runtime_instance_id",
                        "session_id", "request_id", "project_identity", "operation")}
                    response.update(phase="result", outcome="rejected",
                                    state={"status": failure, "tasks": [], "projects": []})
                    self._set_thumbnail_bridge_value(response)
                    return
            self._hmb_cgt_cancel.set()
            self._hmb_cgt_cancel = threading.Event()
            self._hmb_cgt_generation += 1
            self._hmb_cgt_session = request["session_id"]
            request = dict(request, _deadline=time.monotonic() + 27)
            if request["operation"] == "cgt_catalog":
                self._hmb_cgt_image_choice = None
                request["_projects"] = current.get("projects", [])
            if path_restore is not None:
                self._hmb_cgt_restore_session = request["session_id"]
                request["_path_restore"] = path_restore
            if request["operation"] == "cgt_catalog" and not request.get("cgt_project_id"):
                try:
                    from _hmb_shot_basket import prepared_cgt_reader
                    request["_prepared_reader"] = prepared_cgt_reader(self.engine, _clean(current.get("project_id")))
                except (AttributeError, RuntimeError):
                    pass
            self._hmb_cgt_pending = (self._hmb_cgt_generation, copy.deepcopy(request),
                                     _clean(current.get("project_id")), self._hmb_cgt_cancel)
            if self._hmb_cgt_thread is not None:
                return
            host_context = contextvars.copy_context()
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is None:
                try:
                    from griptape_nodes.retained_mode.engine import has_current_engine
                    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
                    if has_current_engine():
                        loop = GriptapeNodes.EventManager().event_loop
                except (ImportError, AttributeError):
                    pass
            node_ref = weakref.ref(self)

            def worker() -> None:
                import _hmb_cgt
                owner = node_ref()
                if owner is None:
                    return
                while True:
                    with owner._hmb_cgt_lock:
                        job = owner._hmb_cgt_pending
                        owner._hmb_cgt_pending = None
                        if job is None:
                            owner._hmb_cgt_thread = None
                            return
                    serial, intent, project_id, cancel = job
                    command = intent.get("hierarchy_request") or {}
                    binding = command.get("binding") if intent["operation"] == "cgt_confirm" else None
                    target = intent.get("_image_target")
                    try:
                        prepared_reader = intent.get("_prepared_reader")
                        restore = intent.get("_path_restore")
                        if intent.get("_local_confirm"):
                            # Manual-only selections and unchanged task rosters
                            # being reordered need no CGT SDK request.
                            result = {"status": "ready", "tasks": []}
                        elif restore is not None:
                            result = _hmb_cgt.catalog(restore[1][1], binding=restore[1][2],
                                cancel=cancel, restore_path=True)
                        elif callable(prepared_reader) and binding is None:
                            result = prepared_reader(cancel)
                        elif target:
                            try:
                                intent["_catalog_read"] = _read_cgt_image_project(target)
                            except (OSError, ValueError, RuntimeError, KeyError):
                                result = {"status": "PROJECT_UNAVAILABLE", "tasks": [], "projects": []}
                            else:
                                if cancel.is_set():
                                    continue
                                result = _hmb_cgt.catalog(target["project_id"], binding=binding,
                                    cgt_project_id=intent["cgt_project_id"], cancel=cancel)
                        else:
                            result = _hmb_cgt.catalog(project_id, binding=binding,
                                cgt_project_id=intent.get("cgt_project_id") or None, cancel=cancel)
                        # The restored roster may list only an older subset of
                        # shows. Refresh a miss once; never resolve duplicates
                        # by picking the first row or by guessing a path.
                        if (intent["operation"] == "cgt_catalog" and result.get("status") == "ready"
                                and not result.get("can_bind") and result.get("project") and not cancel.is_set()
                                and not any(_project_identity_key(row.get("project_id"))
                                            == _project_identity_key(result["project"].get("entity"))
                                            for row in intent["_projects"])):
                            try:
                                intent["_projects"] = _discover_shared_image_projects(
                                    PRODUCTION_PROJECTS_ROOT, refresh=True)["projects"]
                            except (OSError, ValueError, RuntimeError):
                                pass  # Keep the authenticated CGT list available.
                    except Exception:
                        result = {"status": "SDK_UNAVAILABLE", "tasks": [], "projects": []}
                    with owner._hmb_cgt_lock:
                        if serial != owner._hmb_cgt_generation or bool(getattr(owner, "_hmb_node_deleted", False)):
                            continue
                        owner._hmb_cgt_ready = (serial, intent, project_id, result)
                    if loop is not None and loop.is_running():
                        loop.call_soon_threadsafe(host_context.copy().run, owner._consume_cgt_result)

            self._hmb_cgt_thread = threading.Thread(target=worker, name="HMB-CGT-own-tasks", daemon=True)
            self._hmb_cgt_thread.start()

    def _consume_cgt_result(self) -> None:
        lock = getattr(self, "_hmb_cgt_lock", None)
        if lock is None:
            return
        with lock:
            ready = self._hmb_cgt_ready
            self._hmb_cgt_ready = None
            if not ready or ready[0] != self._hmb_cgt_generation or bool(getattr(self, "_hmb_node_deleted", False)):
                return
        serial, request, project_id, result = ready
        current = self._current_state()
        if (request["runtime_instance_id"] != self._thumbnail_runtime_id(current)
                or request["project_identity"] != _hmb_shot_routing.hierarchy_project_key(current)
                or project_id != _clean(current.get("project_id"))):
            result = {"status": "SOURCE_CHANGED", "tasks": [], "projects": []}
        elif time.monotonic() >= request["_deadline"]:
            result = {"status": "TIMEOUT", "tasks": [], "projects": []}
        if request["operation"] == "cgt_path_restore":
            with lock:
                if serial != self._hmb_cgt_generation:
                    return
                self._hmb_cgt_session = None
                self._hmb_cgt_restore_session = None
            epoch, candidate = request["_path_restore"]
            if not self._scan_owner_is_current():
                return
            if epoch != getattr(self, "_hmb_cgt_restore_epoch", 0) or candidate != _cgt_path_restore_candidate(current):
                self._schedule_cgt_path_restore()
                return
            if self._accept_cgt_path_restore(current, candidate, result):
                try:
                    self._publish_widget_authority_view(current)
                except Exception as exc:
                    _diagnostic_exception("CGT path restore view publication failed", exc)
            return
        restored = getattr(self, "_hmb_cgt_restore_authority", None)
        if restored:
            signed_in_account = result.get("account_id")
            if ((signed_in_account and signed_in_account != restored[2]["cgt_account_id"])
                    or result.get("status") in {"LOGIN_REQUIRED", "ACCESS_DENIED"}):
                self._forget_cgt_path_restore()
                try:
                    self._publish_widget_authority_view(current)
                except Exception as exc:
                    _diagnostic_exception("CGT path restore view invalidation failed", exc)
        outcome = "ready" if result.get("status") == "ready" else "rejected"
        redistribute = False
        if request["operation"] == "cgt_confirm" and outcome == "ready":
            stored_binding = current.get("shot_hierarchy")
            current = self._with_verified_cgt_path(current)
            failure = "SHOT_STRUCTURE_CHANGED"
            try:
                import _hmb_cgt
                command = _hmb_shot_routing.rebase_shot_hierarchy_edit(current, request["hierarchy_request"])
                failure = "EDIT_LOCKED"
                if bool(getattr(self, "lock", False)) or str(getattr(self, "state", "")).casefold() == "resolving":
                    raise ValueError("Griptape 편집 잠금")
                failure = "SOURCE_CHANGED"
                target = request.get("_image_target")
                if target and (result.get("can_bind") is not True or result.get("truncated") is not False
                               or result.get("tls_verified") is not True or result.get("hostname_verified") is not True
                               or not request.get("_catalog_read")):
                    raise ValueError("CGT 프로젝트를 다시 확인하세요.")
                if request.get("_local_confirm"):
                    if target or not _is_local_shot_confirmation(stored_binding, command):
                        raise ValueError("샷 구성이 변경되었습니다. 현재 구성을 다시 확인하세요.")
                else:
                    _hmb_cgt.verify_binding(command["binding"], target["project_id"] if target else project_id,
                                            result, refresh_status=True)
                failure = "SHOT_STRUCTURE_CHANGED"
                prepared = _apply_cgt_project_edit(current, command, target, request.get("_catalog_read"))
                failure = "EDIT_LOCKED"
                # Status belongs to the authenticated read. The local structural
                # rebase above may carry the previous Wait/Work value forward.
                if not request.get("_local_confirm"):
                    statuses = {task["task_id"]: task["status"] for task in result["tasks"]}
                    for member in prepared["shot_hierarchy"]["members"]:
                        if member["origin"] == "cgt":
                            member["status"] = statuses[member["cgt_task_id"]]
                # A Picker READ can start during the authenticated CGT lookup.
                self._assert_shot_confirmation_allowed(current, prepared, command)
                with lock:
                    if serial != self._hmb_cgt_generation or getattr(self, "_hmb_node_deleted", False):
                        return
                failure = "APPLY_FAILED"
                redistribute = command["version"] == 2
                if redistribute:
                    self._hmb_redistribution_token = ""
                    removed = frozenset(command["removed_shot_uuids"])
                    if removed:
                        self._hmb_shot_retirement = (current["shot_routing"]["channel_uuid"], removed)
                    prepared[UI_EDIT_REVISION_KEY] = min(MAX_UI_EDIT_REVISION, current[UI_EDIT_REVISION_KEY] + 1)
                    self._hmb_hydration_adopted = True
                try:
                    committed = self._publish_state(prepared)
                    if redistribute:
                        self._hmb_widget_live_authored = True
                except Exception:
                    # A local publication failure must not strand a partially
                    # accepted name/binding snapshot or trigger another CGT read.
                    if redistribute:
                        self._hmb_shot_retirement = None
                        self._hmb_redistribution_token = None
                    self._publish_state(current)
                    raise
                outcome = "committed"
                # The closing dialog still carries the original project. Once
                # switched, that cancel packet cannot retire the old session.
                with lock:
                    if (target and serial == self._hmb_cgt_generation
                            and self._hmb_cgt_session == request["session_id"]):
                        self._hmb_cgt_session = None
                        self._hmb_cgt_image_choice = None
                previous_sources = _authored_picker_sources(current)
                sources = _authored_picker_sources(committed)
                self._queue_named_shots(committed, tuple(
                    member["gp_shot_uuid"] for member in prepared["shot_hierarchy"]["members"]
                    if member["parent_id"] is None
                    and (not redistribute or previous_sources.get(member["gp_shot_uuid"]) != sources.get(member["gp_shot_uuid"]))
                ), previous_sources=previous_sources)
                try:
                    old_tasks = {m["cgt_task_id"] for m in (current.get("shot_hierarchy") or {}).get("members", [])
                                 if m["origin"] == "cgt"}
                    added_task = any(m["origin"] == "cgt" and m["cgt_task_id"] not in old_tasks
                                     for m in prepared["shot_hierarchy"]["members"])
                    if not request.get("bind_only") and (not redistribute or added_task):
                        self._queue_cgt_work_start(request, current, prepared)
                except Exception:
                    # The accepted Shot commit is not rolled back because its
                    # optional CGT start notification could not be queued.
                    notice = _normalize_cgt_work_start_notice({"schema": "hmb-cgt-work-start-notice-v1",
                        "request_id": "cgt-" + _sha256_canonical(request["request_id"]), "status": "failed", "failed_count": 1})
                    self._hmb_cgt_work_notice = (_hmb_shot_routing.hierarchy_project_key(prepared), notice)
                    try:
                        self._publish_state({**prepared, "cgt_work_start_notice": notice}, preserve_outputs=True)
                    except Exception:
                        _LOGGER.warning("CGT start notice could not be published; the accepted Shot commit is retained.")
                # The live list belongs to this dialog, not to persistent native
                # media/Prompt/Agent state. Save only the confirmed binding.
                # SDK 0.104's property lifecycle event updates retained storage,
                # but Editor 0.130 does not deliver that event as a widget value.
                # Publish the bounded canonical view before acknowledging the
                # commit, without writing a presentation page into saved state.
                if not redistribute:
                    try:
                        self._publish_widget_authority_view(self._current_state())
                    except Exception:
                        _LOGGER.exception("CGT Shot commit was saved but its widget view could not be published.")
                result = {"status": "committed"}
            except Exception as exc:
                outcome = "rejected"
                if isinstance(exc, _PickerReadBusy):
                    failure = "PICKER_READ_BUSY"
                elif isinstance(exc, _CgtProjectInUse):
                    failure = "PROJECT_IN_USE"
                if failure == "APPLY_FAILED":
                    _LOGGER.exception("Could not publish the confirmed CGT shot selection.")
                result = {"status": failure, "tasks": [], "projects": []}
        response = {key: request[key] for key in ("schema", "version", "runtime_instance_id", "session_id", "request_id", "project_identity", "operation")}
        response["cgt_project_id"] = request.get("cgt_project_id", "")
        if outcome == "ready":
            # CGT's project code is authoritative for display. Keep the
            # original entity, GUID, name and database for matching and commits.
            def display_row(row):
                return {**row, "display_name": project_display_name(row.get("entity") or row.get("name"))}
            result = {**result, "projects": [display_row(row) for row in result.get("projects", [])]}
            if isinstance(result.get("project"), dict):
                result["project"] = display_row(result["project"])
                project = result["project"]
                if result.get("can_bind") and request["project_identity"]:
                    result["target_project_identity"] = request["project_identity"]
                elif (result.get("tls_verified") is True and result.get("hostname_verified") is True
                      and result.get("account_id") and project.get("id")
                      and _project_identity_key(project.get("entity")) != _project_identity_key(project_id)):
                    target = _cgt_image_project(request.get("_projects", ()), project.get("entity"))
                    if target:
                        self._hmb_cgt_image_choice = (request["session_id"], project["id"],
                                                      result["account_id"], target)
                        result.update(can_bind=True, target_project_identity=_cgt_project_identity(target))
        response.update(phase="result", outcome=outcome, state=result)
        if outcome == "committed" and redistribute:
            self._await_shot_redistribution(request, response, committed)
        else:
            self._set_thumbnail_bridge_value(response)

    def _publish_widget_authority_view(self, state: Dict[str, Any]) -> str:
        """Public view event only; never write a property/output storage slot."""
        from griptape_nodes.retained_mode.events.base_events import ExecutionEvent, ExecutionGriptapeNodeEvent
        from griptape_nodes.retained_mode.events.execution_events import ParameterValueUpdateEvent
        parameter = self.get_parameter_by_name(WIDGET_STATE_PARAMETER)
        if parameter is None:
            raise ValueError("이미지 라이브러리 화면 파라미터를 확인할 수 없습니다.")
        dto = self._catalog_page_projection(state)
        wire = _json_text(dto)
        if len(wire.encode("utf-8")) > MAX_IMAGE_BASH_AUTHORITY_VIEW_BYTES:
            return ""
        payload = ParameterValueUpdateEvent(node_name=self.name, parameter_name=WIDGET_STATE_PARAMETER,
            data_type=parameter.type, value=wire)
        scoped_event = getattr(self, "execution_event", None)
        event = (scoped_event(payload) if callable(scoped_event)
                 else ExecutionGriptapeNodeEvent(wrapped_event=ExecutionEvent(payload=payload)))
        self.engine.event_manager.put_event(event)
        return wire

    def _reply_to_widget_authority(self, request: Dict[str, Any]) -> None:
        # The editor's retained setter callback returns void. Report safe
        # failures over the same scoped carrier instead of making them look
        # like a dropped response. A retired node cannot acknowledge anything.
        if not self._scan_owner_is_current():
            return
        scope = None
        error = ""
        view = ""
        runtime_id = _uuid_text(request.get("runtime_instance_id"))
        try:
            current = _parse_mapping(getattr(self, "_hmb_last_accepted_widget_state", ""))
            scope = _image_bash_widget_authority_scope(current)
            live_scope = _image_bash_widget_authority_scope(self._current_state())
            runtime_id = live_scope["publisher_instance_uuid"]
            if (current.get("schema") != STATE_SCHEMA
                    or scope != live_scope):
                error = "state_changed"
            elif len(_json_text(scope).encode("utf-8")) > 65536 or not (view := self._publish_widget_authority_view(current)):
                error = "view_too_large"
            elif (_image_bash_widget_authority_scope(_parse_mapping(self._hmb_last_accepted_widget_state)) != scope
                    or _image_bash_widget_authority_scope(self._current_state()) != scope):
                error = "state_changed"
        except Exception:
            error = "unavailable"
        if not self._scan_owner_is_current():
            return
        response = {
            "schema": THUMBNAIL_BRIDGE_SCHEMA, "version": THUMBNAIL_BRIDGE_VERSION,
            "operation": "widget_authority", "phase": "result", "request_id": request["request_id"],
            "runtime_instance_id": runtime_id,
            "request_runtime_instance_id": request.get("runtime_instance_id", ""),
            WIDGET_RUNTIME_LEASE_KEY: self._hmb_widget_runtime_lease,
            "canonical_node_name": self.name,
        }
        if error:
            response["authority_error"] = error
        else:
            response["canonical_scope"] = scope
            if request.get("include_view") is True:
                response["canonical_view"] = view
        self._set_thumbnail_bridge_value(response)

    def _apply_thumbnail_bridge_request(self, value: Any) -> None:
        early = self._admit_thumbnail_bridge(value)
        if early.get("operation") == "widget_authority" and early.get("phase") == "request":
            self._reply_to_widget_authority(early)
            return
        self._consume_cgt_work_results()
        if early.get("operation") == "cgt_cancel" and early.get("phase") == "request":
            self._request_cgt_read(early)
            return
        self._consume_cgt_result()
        self._consume_catalog_search_result()
        self._consume_pending_catalog_probe_result()
        bridge = _normalize_thumbnail_bridge(value)
        if bridge.get("operation") in {"cgt_catalog", "cgt_confirm", "cgt_cancel"} and bridge.get("phase") == "request":
            self._request_cgt_read(bridge)
            return
        if bridge.get("operation") == "catalog_page" and bridge.get("phase") == "request":
            self._request_catalog_search(bridge)
            return
        if (
            bridge.get("operation") == CATALOG_PROBE_OPERATION
            and bridge.get("phase") == "request"
            and _clean(bridge.get("request_id"))
        ):
            current = self._current_state()
            runtime_id = self._thumbnail_runtime_id(current)
            if _clean(bridge.get("runtime_instance_id")) != runtime_id:
                return
            if (
                _clean(bridge.get("project_uid"))
                != _clean(current.get("project_uid"))
                or (
                    _clean(bridge.get("project_cache_uid"))
                    and _clean(bridge.get("project_cache_uid"))
                    != _clean(current.get("project_cache_uid"))
                )
                or _clean(bridge.get("project_root")).replace("\\", "/").casefold()
                != _clean(current.get("project_root")).replace("\\", "/").casefold()
                or _clean(bridge.get("manifest_signature"))
                != _clean(current.get("manifest_signature"))
                or (
                    _clean(bridge.get("folder_signature"))
                    and _clean(bridge.get("folder_signature"))
                    != _clean(current.get("folder_signature"))
                )
                or _non_negative_int(bridge.get("scan_revision"))
                != _non_negative_int(current.get("scan_revision"))
            ):
                return
            self._schedule_catalog_probe(bridge, current)
            return
        if (
            bridge.get("operation") != "hydrate"
            or bridge.get("phase") != "request"
            or not _clean(bridge.get("request_id"))
        ):
            return
        current = self._current_state()
        runtime_id = self._thumbnail_runtime_id(current)
        if _clean(bridge.get("runtime_instance_id")) != runtime_id:
            return
        if (
            _clean(bridge.get("project_uid")) != _clean(current.get("project_uid"))
            or (
                _clean(bridge.get("project_cache_uid"))
                and _clean(bridge.get("project_cache_uid"))
                != _clean(current.get("project_cache_uid"))
            )
            or _clean(bridge.get("manifest_signature"))
            != _clean(current.get("manifest_signature"))
            or _non_negative_int(bridge.get("scan_revision"))
            != _non_negative_int(current.get("scan_revision"))
        ):
            return
        canonical_ids = {
            _clean(asset.get("asset_library_id"))
            for asset in current.get("assets", [])
            if isinstance(asset, dict)
            and _clean(asset.get("source_kind")).casefold() == "project"
            and _clean(asset.get("asset_library_id"))
        }
        requested_ids = list(bridge.get("asset_library_ids", []))
        if not requested_ids or any(item not in canonical_ids for item in requested_ids):
            return
        request = {
            "runtime_instance_id": runtime_id,
            "request_id": bridge["request_id"],
            "project_uid": current["project_uid"],
            "project_cache_uid": current["project_cache_uid"],
            "manifest_signature": current["manifest_signature"],
            "scan_revision": current["scan_revision"],
            "asset_library_ids": requested_ids,
        }
        current_result = _normalize_thumbnail_result(
            current.get("thumbnail_result")
        )
        if (
            not bool(current.get("thumbnail_busy"))
            and current_result.get("request_id") == request["request_id"]
            and current_result.get("project_uid") == request["project_uid"]
            and current_result.get("project_cache_uid")
            == request["project_cache_uid"]
            and current_result.get("manifest_signature")
            == request["manifest_signature"]
            and _non_negative_int(current_result.get("scan_revision"))
            == _non_negative_int(request["scan_revision"])
        ):
            # Idempotent result retrieval. The browser watchdog may repeat the
            # exact compact request if its first response was lost during a
            # mount/update race. Re-publish the already completed envelope;
            # never decode again or create a duplicate hydration worker.
            self._publish_thumbnail_bridge_result(current, request)
            return
        self._schedule_thumbnail_hydration(
            current,
            request,
            compact_bridge=True,
            candidate_normalized=True,
            request_normalized=True,
        )

    def _load_catalog_image_on_canvas(self, command: Dict[str, Any]) -> str:
        identity = command.get("asset_library_id")
        x, y = command.get("x"), command.get("y")
        required = {"schema", WIDGET_RUNTIME_LEASE_KEY, "asset_library_id", "x", "y"}
        if (set(command) - {"drop_selection"} != required
                or self._widget_initial_assignment(WIDGET_STATE_PARAMETER) is not None
                or any(getattr(self, name, False) for name in ("_hmb_node_deleted", "_hmb_widget_constructing",
                    "_hmb_state_syncing", "_hmb_restoring_widget_state", "lock"))
                or not isinstance(identity, str) or not re.fullmatch(r"[a-f0-9]{24}", identity)
                or not all(type(value) in (int, float) and -1_000_000 <= value <= 1_000_000 for value in (x, y))):
            raise ValueError("현재 프로젝트에서 이미지를 선택하고 캔버스에 놓아 주세요.")
        accepted = self._hmb_last_accepted_widget_state
        state = getattr(self, "_hmb_catalog_search_authority", None)
        if state is None:
            state = _parse_mapping(accepted)
            asset = next((row for row in state.get("assets", ())
                if isinstance(row, dict) and row.get("asset_library_id") == identity), None)
        else:
            asset = self._hmb_catalog_search_assets.get(identity)
        root = _project_root_text(state.get("project_root"))
        project_id = _clean(state.get("project_id"))
        if (not asset or asset.get("source_uid") != f"project:{identity}"
                or not asset.get("relative_path") or not root or not project_id):
            raise ValueError("현재 프로젝트의 원본 이미지를 찾을 수 없습니다.")
        reference = (root, project_id, asset["relative_path"], identity)
        signature = _clean(asset.get("media_signature"))
        with _ASSET_THUMBNAIL_LOCK:
            thumbnail = _ASSET_THUMBNAIL_URLS.get(signature, "")
        loop = getattr(self.engine.event_manager, "event_loop", None)
        if getattr(self, "workflow", None) is not None and loop is not None and loop.is_running():
            # The accepted row identifies the reference. Resolve its shared
            # file after the native editor can already display the Loader.
            create_image_canvas_loader(self, None, x, y, drop_selection=command.get("drop_selection"),
                preview_hint=thumbnail, catalog_reference=reference, catalog_loop=loop)
            return accepted
        try:
            path = resolve_image_asset_canvas_original(*reference)
        except (OSError, ValueError) as exc:
            raise ValueError("현재 프로젝트의 원본 이미지를 열 수 없습니다.") from exc
        if not thumbnail:
            thumbnail = _cached_asset_thumbnail_url(signature)
        create_image_canvas_loader(self, path, x, y, drop_selection=command.get("drop_selection"),
            catalog_original=True, preview_hint=thumbnail, catalog_reference=reference)
        return accepted

    def before_value_set(self, parameter: Any, value: Any) -> Any:
        name = _clean(getattr(parameter, "name", ""))
        # Reject old live containers before consuming pending work or changing
        # any baseline. Only real initial native assignments may rebase a file.
        initial_wire = None
        publishing_wire = None
        if name == WIDGET_STATE_PARAMETER:
            if type(value) is str:
                initial_wire = self._widget_initial_assignment(name)
                if getattr(self, "_hmb_state_syncing", False) and value is getattr(self, "_hmb_publication_wire", None):
                    publishing_wire = value
            value = self._admit_widget_state(value)
            if value.get("schema") == IMAGE_ASSET_CANVAS_LOAD_SCHEMA:
                return self._load_catalog_image_on_canvas(value)
        elif name == THUMBNAIL_PATCH_PARAMETER:
            value = self._admit_thumbnail_bridge(value)
            if value.get("schema") == IMAGE_ASSET_CANVAS_LOAD_SCHEMA:
                self._load_catalog_image_on_canvas(value)
                state = getattr(self, "_hmb_catalog_search_authority", None) or {}
                bridge = _default_thumbnail_bridge(self._thumbnail_runtime_id(state))
                bridge[WIDGET_RUNTIME_LEASE_KEY] = self._hmb_widget_runtime_lease
                return bridge
            return value
        previous: Dict[str, Any] = {}
        compact_before: str | None = None
        external_state = name == WIDGET_STATE_PARAMETER and not (
            bool(getattr(self, "_hmb_state_syncing", False)) or bool(getattr(self, "_hmb_restoring_widget_state", False))
        )
        if external_state:
            value = dict(_parse_mapping(value))
            if value.get("schema") == IMAGE_ASSET_EDIT_SCHEMA:
                compact_before = getattr(self, "_hmb_last_accepted_widget_state", None)
            elif (value.get("schema") == STATE_SCHEMA and _clean(value.get("project_root"))
                    and not any(_clean(value.get(key)) for key in ("project_id", "project_uid", "project_cache_uid"))):
                previous = dict(_parse_mapping(getattr(self, "_hmb_last_accepted_widget_state", None)))
        original_value = value
        taken_selection = None
        if not bool(getattr(self, "_hmb_state_syncing", False)) and not bool(
            getattr(self, "_hmb_restoring_widget_state", False)
        ):
            if previous:
                rebased = HMBImageAssetLibrary._take_pending_project_selection(self, value, previous)
                if rebased is not None:
                    taken_selection = rebased
                    value = rebased
            self._consume_pending_catalog_scan_result()
            self._consume_pending_thumbnail_result()
            self._consume_pending_catalog_probe_result()
            if compact_before and compact_before != self._hmb_last_accepted_widget_state:
                value = self._rebase_compact_edit_after_catalog_completion(
                    value, _parse_mapping(compact_before), _parse_mapping(self._hmb_last_accepted_widget_state),
                )
            if taken_selection is not None:
                latest = dict(_parse_mapping(self._hmb_last_accepted_widget_state))
                if latest != previous:
                    # A later probe/thumbnail completion owns these facts, even
                    # when it used the same scan clock. Preserve the ready
                    # scan's proven clock, but never overwrite newer facts.
                    latest["scan_revision"] = max(_non_negative_int(latest.get("scan_revision")),
                                                  _non_negative_int(taken_selection.get("scan_revision")))
                    rebased = HMBImageAssetLibrary._rebase_fresh_project_selection(original_value, previous, latest)
                    if rebased is None or not self._scan_owner_is_current():
                        return self._hmb_last_accepted_widget_state
                    value = rebased
        if name == WIDGET_STATE_PARAMETER:
            # A parsed initial string is private to this hook. Reuse its
            # admission only if no project/rebase helper received that dict.
            # Mutable requests and every live edit still take the full path.
            if (initial_wire is not None and initial_wire is self._widget_initial_assignment(name)
                    and value is original_value and not previous and compact_before is None
                    and value.get("schema") == STATE_SCHEMA):
                raw_state = self._expand_admitted_widget_edit(value)
            else:
                raw_state = self._expand_widget_edit(value)
            if not bool(getattr(self, "_hmb_restoring_widget_state", False)):
                authority = getattr(self, "_hmb_cgt_work_notice", None)
                accepted = (original_value if publishing_wire is not None
                            and publishing_wire is self._hmb_last_accepted_widget_state
                            else _parse_mapping(getattr(self, "_hmb_last_accepted_widget_state", {})))
                retained_notice = (authority[1] if authority and authority[0] == _hmb_shot_routing.hierarchy_project_key(raw_state)
                    else accepted.get("cgt_work_start_notice") if _hmb_shot_routing.hierarchy_project_key(accepted) == _hmb_shot_routing.hierarchy_project_key(raw_state) else {})
                raw_state["cgt_work_start_notice"] = _normalize_cgt_work_start_notice(retained_notice)
            poll_nonce = _clean(raw_state.pop("__hmb_manifest_poll_nonce", ""))[:128]
            # Poll flags describe this exact value-set only.  In particular,
            # never leave a pending flag behind when an unchanged canonical
            # value is suppressed by the host and no post-set hook follows.
            self._hmb_manifest_poll_received = False
            self._hmb_manifest_poll_pending = False
            if not poll_nonce:
                if self._widget_state_is_stale(raw_state):
                    latest = dict(_parse_mapping(self._hmb_last_accepted_widget_state))
                    rebased = HMBImageAssetLibrary._rebase_fresh_project_selection(original_value, previous, latest) if previous else None
                    if rebased is None or not self._scan_owner_is_current():
                        return self._hmb_last_accepted_widget_state
                    raw_state = rebased
                raw_state = self._preserve_newer_thumbnail_baseline(raw_state)
                normalized = _normalize_state(raw_state)
                assignment = self._widget_initial_assignment(WIDGET_STATE_PARAMETER)
                if external_state and assignment is None:
                    self._assert_locked_sources_preserved(accepted, normalized)
                    lease = self._workspace_assignment()
                    if lease is not None and not lease.get("is_output"):
                        lease["named_shots"] = _manual_shot_name_changes(
                            accepted, normalized, hierarchy_edit=bool(lease.get("shot_hierarchy_edit")),
                        )
                        if lease["named_shots"]:
                            lease["previous_picker_sources"] = _authored_picker_sources(accepted)
                if assignment is not None and assignment is initial_wire:
                    self._accept_normalized_widget_state_baseline(normalized, initial_assignment=assignment)
                else:
                    if assignment is not None:
                        assignment["allowed"].add(_widget_assignment_digest(normalized))
                    self._accept_normalized_widget_state_baseline(normalized)
                # Seed immutable project fields from the same normalized
                # snapshot that produced this JSON. Every read still checks
                # the exact current native wire before exposing those fields.
                self._hmb_project_fields_cache = None
                self._hmb_normalized_widget_json = self._hmb_last_accepted_widget_state
                self._cache_project_fields(self._hmb_normalized_widget_json, normalized)
                if assignment is not None:
                    assignment["normalized_echo"] = self._hmb_normalized_widget_json
                if external_state and assignment is None:
                    # SDK is_output assignments still run this hook but may
                    # skip after_value_set. They must retire the first-load
                    # duplicate exception just like ordinary live edits.
                    self._hmb_widget_live_authored = True
                return self._hmb_normalized_widget_json

            current_raw = dict(
                _parse_mapping(
                    _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
                )
            )
            # Older tests/hosts may not expose the pre-set value.  A full
            # legacy poll payload remains a valid fallback, while lightweight
            # polls merge only their identity fields into this authoritative
            # current snapshot and never normalize a client-sent catalog.
            candidate = _normalize_state(current_raw or raw_state)
            # Restored pre-session widgets can still send periodic poll nonces.
            # Return the current state without treating the nonce as a user edit.
            return _json_text(candidate)
        if name == PROJECT_ROOT_PARAMETER:
            return PRODUCTION_PROJECTS_ROOT
        if name == THUMBNAIL_PATCH_PARAMETER:
            return _normalize_thumbnail_bridge(value)
        return value

    @hmb_binding_mutation
    def after_value_set(self, parameter: Any, value: Any) -> Any:
        name = _clean(getattr(parameter, "name", ""))
        # Only the exact output of before_value_set, already committed by
        # this synchronous publication, has nothing left to reconcile.
        publication_echo = (name == WIDGET_STATE_PARAMETER and self._hmb_state_syncing
                            and type(value) is str and getattr(self, "_hmb_publication_wire", None) is not None
                            and value is getattr(self, "_hmb_normalized_widget_json", None)
                            and value is self._hmb_last_accepted_widget_state
                            and value == _get_parameter_raw(self, WIDGET_STATE_PARAMETER))
        if name == WIDGET_STATE_PARAMETER and not publication_echo:
            try:
                clean_state = self._expand_widget_edit(value)
                value = _json_text(clean_state)
                actual_value = _get_parameter_raw(self, WIDGET_STATE_PARAMETER)
                actual = clean_state if actual_value == value else _parse_mapping(actual_value)
                if actual.get("image_bash_workspace") != clean_state.get("image_bash_workspace") or actual.get(IMAGE_BASH_WORKSPACE_EDIT_KEY):
                    self._hmb_state_syncing = True
                    try:
                        self.set_parameter_value(WIDGET_STATE_PARAMETER, value, emit_change=False, skip_before_value_set=True)
                    finally:
                        self._hmb_state_syncing = False
            except ValueError:
                self._restore_accepted_widget_state()
                raise
        elif name == THUMBNAIL_PATCH_PARAMETER:
            value = self._admit_thumbnail_bridge(value)
        result = None
        try:
            parent = getattr(super(), "after_value_set", None)
            if callable(parent):
                result = parent(parameter, value)
        except Exception as exc:
            _diagnostic_exception("Parent after_value_set failed", exc)
        if (publication_echo or self._hmb_state_syncing or self._hmb_thumbnail_bridge_syncing
                or self._hmb_restoring_widget_state):
            return result
        name = _clean(getattr(parameter, "name", ""))
        if name == SITE_FOLDER_DRAFT_PARAMETER:
            current = self._current_state()
            self._hmb_site_picker_draft = {
                "project_uid": current.get("project_uid", ""), "path": _clean(value),
                "token": uuid.uuid4().hex,
            }
            self._publish_state(current, preserve_outputs=True)
            return result
        if name == THUMBNAIL_PATCH_PARAMETER:
            self._apply_thumbnail_bridge_request(value)
            return result
        self._consume_pending_import_thumbnail_result()
        if name in {
            IMAGE_IMPORT_PARAMETER,
            WIDGET_STATE_PARAMETER,
        }:
            self._hmb_hydration_adopted = True
        if name == WIDGET_STATE_PARAMETER and self._widget_initial_assignment(name) is None:
            self._hmb_widget_live_authored = True
        _begin_image_output_side_effect_callback(self)
        try:
            if name == IMAGE_IMPORT_PARAMETER:
                self._apply_import_value(value)
            elif name == WIDGET_STATE_PARAMETER:
                if clean_state.get("schema") == IMAGE_ASSET_EDIT_SCHEMA:
                    try:
                        value = _json_text(self._expand_widget_edit(value))
                    except ValueError:
                        self._restore_accepted_widget_state()
                        raise
                if (
                    not self._hmb_state_syncing
                    and not self._hmb_restoring_widget_state
                    and self._widget_state_is_stale(clean_state)
                ):
                    # A host may assign the raw Parameter and call this hook with
                    # skip_before_value_set=True. Restore the accepted B snapshot
                    # before any output or filesystem side effect can observe A.
                    self._restore_accepted_widget_state()
                    return result
                if not self._hmb_state_syncing and not self._hmb_restoring_widget_state:
                    if value != self._hmb_last_accepted_widget_state:
                        if self._widget_initial_assignment(name) is None:
                            try:
                                self._assert_picker_shots_preserved(
                                    getattr(self, "_hmb_catalog_search_authority", None), _normalize_state(clean_state))
                            except _PickerReadBusy:
                                self._restore_accepted_widget_state()
                                raise
                        self._accept_widget_state_baseline(value)
                committed = self._apply_widget_state(value)
                lease = self._workspace_assignment()
                if lease is not None:
                    self._queue_named_shots(committed, lease.pop("named_shots", ()),
                                            previous_sources=lease.pop("previous_picker_sources", None))
                self._hmb_publish_shot_link_notice_changes()
                command = clean_state.get("image_bash_workspace_request")
                if command:
                    # A presentation-only edit can leave all normal Shot
                    # outputs unchanged, so _apply_widget_state need not
                    # publish. Consume explicit intent even on that path (or
                    # on a partial wiring failure) before performing it.
                    self._publish_state(self._current_state())
                    self._create_image_bash_workspace_node(command)
            elif name == THUMBNAIL_PATCH_PARAMETER:
                self._apply_thumbnail_bridge_request(value)
        finally:
            _end_image_output_side_effect_callback(self)
        return result

    def after_incoming_connection(
        self,
        source_node: Any,
        source_parameter: Any,
        target_parameter: Any,
    ) -> Any:
        result = None
        try:
            result = super().after_incoming_connection(
                source_node,
                source_parameter,
                target_parameter,
            )
        except Exception:
            result = None
        try:
            if _is_image_import_parameter(target_parameter):
                self._hmb_hydration_adopted = True
                # ParameterList owns the authoritative aggregate.  Read it
                # after the framework has installed the new edge instead of
                # replacing the whole list with only the newly connected
                # source value.
                value = _get_parameter_raw(self, IMAGE_IMPORT_PARAMETER)
                source_name = _clean(getattr(source_parameter, "name", ""))
                readable, source_value = _source_parameter_output_value(source_node, source_name)
                if readable and not _flatten_import_values(value):
                    # Some hosts populate the aggregate after this callback.
                    value = source_value
                self._apply_import_value(value, reconnected_value=source_value if readable else None)
        except Exception as exc:
            _diagnostic_exception("Incoming image import synchronization failed", exc)
        return result

    def after_incoming_connection_removed(
        self,
        source_node: Any,
        source_parameter: Any,
        target_parameter: Any,
    ) -> Any:
        result = None
        try:
            result = super().after_incoming_connection_removed(
                source_node,
                source_parameter,
                target_parameter,
            )
        except Exception:
            result = None
        try:
            if _is_image_import_parameter(target_parameter):
                # One ParameterList edge was removed.  The framework has
                # already rebuilt the aggregate value, so preserve every
                # remaining source and remove only the media no longer present.
                self._apply_import_value(
                    _get_parameter_raw(self, IMAGE_IMPORT_PARAMETER)
                )
                if (not bool(getattr(self, "_hmb_import_cleanup_active", False))
                    and _clean(getattr(target_parameter, "name", "")) != IMAGE_IMPORT_PARAMETER):
                    # A manually severed wire retires its empty UUID slot too.
                    # The native list reindexes labels without renaming survivors.
                    _defer_empty_import_child_cleanup(self, target_parameter.name)
        except Exception as exc:
            _diagnostic_exception("Image import disconnect synchronization failed", exc)
        return result

    def after_deserialize(self, *args: Any, **kwargs: Any) -> Any:
        self._hmb_restored_image_media_pending = False
        self._hmb_pending_named_shots = None
        self._forget_cgt_path_restore()
        self._hmb_publication_cursor_restore_pending = True
        self._hmb_refresh_authority = None
        removal_state = getattr(self, "_hmb_import_child_removal_state", None)
        if isinstance(removal_state, dict):
            with removal_state["lock"]:
                for key in ("retired", "generations", "pending"):
                    removal_state[key].clear()
        result = None
        try:
            parent = getattr(super(), "after_deserialize", None)
            if callable(parent):
                result = parent(*args, **kwargs)
        except Exception as exc:
            _diagnostic_exception("Parent after_deserialize failed", exc)
        # Deserialization may replace both widget state and ParameterList values
        # without replaying their normal hooks. Force the hydrated aggregate to
        # establish a fresh per-instance identity on its first event.
        self._hmb_last_applied_import_identity = None
        self._ensure_parameters()
        self._ensure_scan_runtime_state()
        self._ensure_thumbnail_runtime_state()
        self._ensure_import_thumbnail_runtime_state()
        self._ensure_catalog_probe_runtime_state()
        with self._hmb_scan_lock:
            # Constructor/initial-scan workers belong to the pre-hydration
            # snapshot and must not overwrite the saved workflow or index.
            self._hmb_scan_generation += 1
            self._hmb_scan_pending_key = ""
            self._hmb_scan_pending_result = None
            self._hmb_scan_thread = None
        with self._hmb_thumbnail_lock:
            self._hmb_thumbnail_generation += 1
            self._hmb_thumbnail_pending_key = ""
            self._hmb_thumbnail_pending_result = None
            self._hmb_thumbnail_thread = None
            self._hmb_thumbnail_queued_bridge_request = None
        with self._hmb_import_thumbnail_lock:
            self._hmb_import_thumbnail_generation += 1
            self._hmb_import_thumbnail_processing_generation = 0
            self._hmb_import_thumbnail_queued_task = None
            self._hmb_import_thumbnail_pending_result = None
            self._hmb_import_thumbnail_thread = None
        with self._hmb_catalog_probe_lock:
            self._hmb_catalog_probe_generation += 1
            self._hmb_catalog_probe_pending_key = ""
            self._hmb_catalog_probe_pending_result = None
            self._hmb_catalog_probe_thread = None
        self._hmb_initial_catalog_scan_pending = False
        self._hmb_fresh_registration_scan_key = ""
        saved_state = dict(self._current_state())
        saved_state["asset_refresh_review"] = {}
        saved_state.pop("refresh_folder", None)
        saved_state["asset_cleanup_request"] = {}
        saved_assets: List[Dict[str, Any]] = []
        retired_thumbnail_url = False
        for raw_asset in saved_state.get("assets", []):
            asset = dict(raw_asset)
            # A workflow can come from another account. Its saved UI edit
            # marker never supplies My Upload membership on this workstation.
            asset.pop("registration_revision", None)
            if (
                _clean(asset.get("thumbnail_url"))
                and not _thumbnail_url_is_live(
                    asset.get("media_signature"),
                    asset.get("thumbnail_url"),
                )
            ):
                asset["thumbnail_url"] = ""
                retired_thumbnail_url = True
            saved_assets.append(asset)
        saved_state["assets"] = saved_assets
        if retired_thumbnail_url:
            saved_state["thumbnail_revision"] = _non_negative_int(
                saved_state.get("thumbnail_revision")
            ) + 1
        # A serialized busy/request/result belongs to a worker that no longer
        # exists after restart. Never let that transient snapshot permanently
        # block the new process's visible-window scheduler.
        saved_state["thumbnail_busy"] = False
        saved_state["thumbnail_request"] = {}
        saved_state["thumbnail_result"] = {}
        root_value = PRODUCTION_PROJECTS_ROOT
        self.set_parameter_value(
            PROJECT_ROOT_PARAMETER, root_value, emit_change=False, skip_before_value_set=True,
        )
        candidate_state = dict(saved_state)
        candidate_state["catalog_root"] = root_value.replace("\\", "/")
        import_value = _get_parameter_raw(self, IMAGE_IMPORT_PARAMETER)
        if _flatten_import_values(import_value):
            # The native load has finished replaying the exact wired aggregate.
            # Restore live media and legacy Shot membership before the scan
            # captures its base. The scan merger correctly defers to live
            # membership and would discard any restoration done in its worker.
            candidate_state = self._apply_import_value(import_value, restored_state=candidate_state)
        # Even a local index verifies the share. Run that verification in the
        # same detached path as startup or a new node; paint the saved authoring
        # state immediately and merge only this generation's verified facts.
        self._schedule_catalog_scan(
            f"deserialize:{root_value.casefold()}:{_non_negative_int(saved_state.get('scan_revision'))}",
            candidate_state,
            lambda: _load_project_catalog(root_value, candidate_state),
            failure_state=candidate_state,
            keep_editable=bool(saved_state.get("projects") or saved_assets),
            timeout_seconds=PROJECT_REFRESH_TIMEOUT_SECONDS,
        )
        self._hmb_hydration_adopted = True
        self._schedule_post_hydration_shot_reconcile()
        return result

    def after_node_deleted(self, *args: Any, **kwargs: Any) -> Any:
        """Reconcile surviving Shot participants exactly once on deletion."""

        prepare = getattr(
            _hmb_shot_routing,
            "prepare_node_deletion",
            None,
        )
        if callable(prepare) and not bool(
            getattr(self, "_hmb_node_deleted", False)
        ):
            try:
                prepare(self)
            except Exception as exc:
                _diagnostic_exception(
                    "ImageAsset reset handoff preparation failed",
                    exc,
                )
        self._ensure_scan_runtime_state()
        self._ensure_thumbnail_runtime_state()
        self._ensure_import_thumbnail_runtime_state()
        self._ensure_catalog_probe_runtime_state()
        first_delete = not bool(getattr(self, "_hmb_node_deleted", False))
        if first_delete:
            self._hmb_node_deleted = True
            self._hmb_project_fields_cache = None
            search_lock = getattr(self, "_hmb_catalog_search_lock", None)
            if search_lock is not None:
                with search_lock:
                    self._hmb_catalog_search_pending.clear()
                    self._hmb_catalog_search_results.clear()
                    self._hmb_catalog_search_generations.clear()
                    self._hmb_catalog_search_index = None
                    self._hmb_catalog_search_index_epoch = None
            _release_import_child_removal_observers(self)
            self._hmb_reserved_shot_catalog_identity = ""
            self._hmb_pending_named_shots = None
            self._hmb_shot_retirement = None
            self._hmb_redistribution_reply = None
            self._hmb_redistribution_token = None
            timer = getattr(self, "_hmb_redistribution_timeout", None)
            if timer:
                timer.cancel()
            self._hmb_fresh_registration_scan_key = ""
            release = getattr(
                _hmb_shot_routing,
                "release_node_lifecycle",
                None,
            )
            if callable(release):
                try:
                    release(self)
                except Exception as exc:
                    _diagnostic_exception(
                        "ImageAsset lifecycle release failed",
                        exc,
                    )
            with self._hmb_scan_lock:
                self._hmb_scan_generation += 1
                self._hmb_scan_pending_key = ""
                self._hmb_scan_pending_result = None
                self._hmb_scan_thread = None
            with self._hmb_thumbnail_lock:
                self._hmb_thumbnail_generation += 1
                self._hmb_thumbnail_pending_key = ""
                self._hmb_thumbnail_pending_result = None
                self._hmb_thumbnail_thread = None
                self._hmb_thumbnail_queued_bridge_request = None
            with self._hmb_import_thumbnail_lock:
                self._hmb_import_thumbnail_generation += 1
                self._hmb_import_thumbnail_processing_generation = 0
                self._hmb_import_thumbnail_queued_task = None
                self._hmb_import_thumbnail_pending_result = None
                self._hmb_import_thumbnail_thread = None
            with self._hmb_catalog_probe_lock:
                self._hmb_catalog_probe_generation += 1
                self._hmb_catalog_probe_pending_key = ""
                self._hmb_catalog_probe_pending_result = None
                self._hmb_catalog_probe_thread = None
        if first_delete and not bool(
            getattr(self, "_hmb_deletion_reconcile_called", False)
        ):
            self._hmb_deletion_reconcile_called = True
            try:
                scheduler = getattr(
                    _hmb_shot_routing,
                    "schedule_post_deletion_reconcile",
                    None,
                )
                if callable(scheduler):
                    scheduler(self)
            except Exception as exc:
                _diagnostic_exception(
                    "Post-deletion Shot routing schedule failed", exc
                )
        if bool(getattr(self, "_hmb_delete_parent_called", False)):
            return None
        self._hmb_delete_parent_called = True
        parent = getattr(super(), "after_node_deleted", None)
        return parent(*args, **kwargs) if callable(parent) else None

    def _execution_preparation_identity(self, state: Dict[str, Any]) -> str:
        imports = _get_parameter_raw(self, IMAGE_IMPORT_PARAMETER)
        routing = state["shot_routing"]
        return _sha256_canonical({
            "root": PRODUCTION_PROJECTS_ROOT,
            "selection": _project_output_fingerprint(
                state, getattr(self, "_hmb_import_media_by_uid", {}),
                _non_negative_int(getattr(self, "_hmb_import_revision", 0)),
            ),
            "imports": _canonical_import_input_identity(imports),
            "import_revision": _non_negative_int(getattr(self, "_hmb_import_revision", 0)),
            # The routing generation acknowledges publication. A downstream
            # reader can advance it for these same shots while files are read.
            "publisher": routing["publisher_instance_uuid"],
            "channel": routing["channel_uuid"],
            "active_shot": routing["active_shot_uuid"],
            "shots": [
                (shot["shot_uuid"], shot["number"], shot["name"], shot["revision"], shot["selected_source_uids"])
                for shot in routing["shots"]
            ],
        })

    @staticmethod
    def _prepare_execution_files(
        current: Dict[str, Any], root_value: str, import_value: Any,
        import_media: Dict[str, Any], import_revision: int,
    ) -> tuple[Dict[str, Any], Dict[str, Any], int, OrderedDict]:
        """Detached filesystem preparation: no node, ports, or graph mutation."""
        state = current
        has_imports = bool(_flatten_import_values(import_value))
        selected = [row for row in current["assets"] if row.get("selected")]
        imports_only = has_imports and not current.get("site_selection_memory") and all(
            row.get("source_kind") != "project" for row in selected
        )
        if not imports_only and not _state_catalog_is_current(current, root_value):
            # A browse snapshot can be ready before the whole project's scan.
            # Only take this shortcut for a project in the verified roster and
            # only when all saved bookmarks are already represented in state.
            root = Path(current.get("project_root") or ".")
            roster = _cached_project_roster(root_value)
            catalog_key = _session_catalog_key("catalog", root)
            with _SHARED_CATALOG_CACHE_LOCK:
                pinned = _CATALOG_READS.get(catalog_key)
            fixed_project = (_is_production_selection_root(root, root_value)
                             and current.get("project_uid") == _project_uid(root)
                             and _project_identity_key(current.get("project_id")) == _project_identity_key(_project_id(root)))
            roster_project = (
                (pinned is None or pinned.exception() is not None)
                and roster is not None and roster.exception() is None
                and Path(roster.result()["catalog_root"]) == Path(current["catalog_root"])
                and any(Path(row["path"]) == root and row["project_uid"] == current["project_uid"]
                        and row["project_id"] == current["project_id"] for row in roster.result()["projects"])
            )
            verified_project = (
                (fixed_project or roster_project)
                and bool(selected)
                and current.get("project_cache_uid") == _project_cache_uid(root)
                and set(current.get("site_selection_memory", {})).issubset(
                    row["source_uid"] for row in current["assets"])
            )
            if not verified_project:
                state = _load_project_catalog(root_value, current)
        media = import_media
        revision = import_revision
        if has_imports:
            state, media = _merge_import_input(state, import_value, defer_thumbnail=True)
            if _import_media_map_identity(media) != _import_media_map_identity(import_media):
                revision += 1
        state = _normalize_state(state)
        if current.get("site_selection_memory"):
            # A reconnected folder can restore a saved selection during the
            # live merge. Verify the same bookmarked files on this worker.
            same_project = bool(state.get("project_cache_uid")) and (
                state["project_cache_uid"] == current.get("project_cache_uid")
            )
            _restore_site_selection(state, current, same_project)
        cache: OrderedDict = OrderedDict()
        # This runs off the editor loop. A disk-backed browse snapshot can
        # precede the complete catalog; verify its selected registrations now.
        selection = _resolve_selected_assets(
            state, media, resolution_cache=cache, import_revision=revision,
            force=True, normalized=True, wait_for_catalog=True,
        )
        if any(row["reason"] == "project_catalog_preparing" for row in selection["unresolved"]):
            raise _ImageAssetSelectionPreparing("ImageAsset project registrations are still preparing.")
        return state, media, revision, cache

    async def aprocess(self) -> None:
        """Verify shared files off-loop, then publish one current pair on-loop."""
        with image_execution_workspace():
            self._consume_pending_import_thumbnail_result()
            self._hmb_active_image_resolves = getattr(self, "_hmb_active_image_resolves", 0) + 1
            try:
                await self._execute_image_selection()
            finally:
                self._hmb_active_image_resolves -= 1
                if not self._hmb_active_image_resolves:
                    self._consume_pending_import_thumbnail_result()

    async def _execute_image_selection(self) -> None:
        self._hmb_hydration_adopted = True
        self._consume_pending_catalog_scan_result()
        self._consume_pending_thumbnail_result()
        self._consume_pending_catalog_probe_result()
        self._ensure_parameters()
        generation = _non_negative_int(getattr(self, "_hmb_execution_prepare_generation", 0)) + 1
        self._hmb_execution_prepare_generation = generation
        work = getattr(self, "_hmb_selection_resolution_work", None)
        if isinstance(work, dict):
            with work["lock"]:
                work["epoch"] += 1
                work["queued"] = None
                work["ready"] = None
        if bool(getattr(self, "is_cancellation_requested", False)):
            raise asyncio.CancelledError()
        base = self._current_state()
        if base.get("scan_busy") and not self._hmb_scan_pending_key.startswith("refresh:"):
            raise _ImageAssetSelectionPreparing("ImageAsset project catalog is still preparing.")
        identity = self._execution_preparation_identity(base)
        root_value = PRODUCTION_PROJECTS_ROOT
        import_value = _get_parameter_raw(self, IMAGE_IMPORT_PARAMETER)
        media = dict(getattr(self, "_hmb_import_media_by_uid", {}) or {})
        revision = _non_negative_int(getattr(self, "_hmb_import_revision", 0))
        prepared, prepared_media, prepared_revision, cache = await asyncio.to_thread(
            self._prepare_execution_files, base, root_value, import_value, media, revision,
        )
        if bool(getattr(self, "is_cancellation_requested", False)):
            raise asyncio.CancelledError()
        live = self._current_state()
        if (generation != getattr(self, "_hmb_execution_prepare_generation", 0)
            or not self._scan_owner_is_current()
                or (live.get("scan_busy") and not self._hmb_scan_pending_key.startswith("refresh:"))
            or identity != self._execution_preparation_identity(live)):
            raise ValueError("ImageAsset inputs changed while preparing execution; run again with the current selection.")
        worker_state = prepared
        prepared = _merge_async_scan_result_with_live_state(prepared, base, live, normalized=True)
        for field in ("scan_busy", "scan_delayed", "scan_request_id", "error"):
            prepared[field] = live.get(field)
        if _flatten_import_values(import_value):
            # Unlike a background catalog scan, execution already proved that
            # IMAGE_IMPORT_IN is unchanged. Preserve its freshly prepared rows
            # even when a legacy/programmatic write skipped the input callback.
            prepared["assets"] = [row for row in prepared["assets"] if not (
                _clean(row.get("source_kind")) == "user"
                and _non_negative_int(row.get("import_index")) > 0
            )] + [dict(row) for row in worker_state["assets"] if (
                _clean(row.get("source_kind")) == "user"
                and _non_negative_int(row.get("import_index")) > 0
            )]
            prepared["shot_routing"] = copy.deepcopy(worker_state["shot_routing"])
            prepared["shot_routing"]["expanded"] = live["shot_routing"]["expanded"]
            prepared["shot_routing"]["generation"] = max(
                prepared["shot_routing"]["generation"], live["shot_routing"]["generation"],
            )
            prepared = _normalize_state(prepared)
        # The merge may retain newer presentation facts, but every selected
        # project row must still have the exact worker-verified cache key.
        if any(
            row.get("selected") and _clean(row.get("source_kind")).casefold() == "project"
            and _asset_resolution_cache_key(row, prepared, prepared_revision) not in cache
            for row in prepared.get("assets", [])
        ):
            raise ValueError("ImageAsset selection changed during verification; run again.")
        if _flatten_import_values(import_value):
            self._replace_import_media(prepared_media)
            if self._hmb_import_revision != prepared_revision:
                raise ValueError("ImageAsset imports changed during verification; run again.")
            self._hmb_last_applied_import_identity = _canonical_import_input_identity(import_value)
        self._hmb_resolution_cache = cache
        self._hmb_resolution_cache_identity = _resolution_cache_state_identity(prepared)
        self._hmb_last_output_fingerprint = ""
        self._hmb_shot_routing_input_identity = ""
        published = self._publish_state(prepared, normalized=True, reconcile_graph=False)
        # Thumbnail hydration is presentation work and may still be busy.
        # _publish_state intentionally preserves old outputs for a busy UI
        # acknowledgement; execution must stage the verified pair regardless.
        self._sync_output(published, normalized=True)
        self._schedule_execution_graph_updates(generation)
        if _flatten_import_values(import_value):
            self._schedule_live_import_thumbnail_hydration(published)

    def _schedule_execution_graph_updates(self, generation: int) -> None:
        # Shot routing and following the selected project belong to the retained
        # editor graph. Native execution has already published the verified ports.
        workflow = getattr(self, "workflow", None)
        if workflow is None or self.engine.library_manager.is_worker:
            return

        def reconcile() -> None:
            if (generation != self._hmb_execution_prepare_generation
                    or not self._scan_owner_is_current()):
                return
            with self.engine.bind_workflow(workflow):
                state = self._current_state()
                self._reconcile_hmb_shot_routing(_shot_routing_catalog_identity(state, normalized=True))
                _hmb_shot_routing.notify_color_lut_project_change(self, state)

        asyncio.get_running_loop().call_soon(reconcile)

    def process(self) -> None:
        self._hmb_hydration_adopted = True
        self._consume_pending_catalog_scan_result()
        self._consume_pending_thumbnail_result()
        import_thumbnail_consumer = getattr(
            self, "_consume_pending_import_thumbnail_result", None,
        )
        if callable(import_thumbnail_consumer):
            import_thumbnail_consumer()
        probe_consumer = getattr(self, "_consume_pending_catalog_probe_result", None)
        if callable(probe_consumer):
            probe_consumer()
        self._ensure_parameters()
        root_value = PRODUCTION_PROJECTS_ROOT
        current = self._current_state()
        loaded_catalog = not _state_catalog_is_current(current, root_value)
        state = self._load_catalog(root_value) if loaded_catalog else current
        if loaded_catalog and _clean(current.get("project_root")) and _clean(state.get("error")):
            raise ValueError("ImageAsset project catalog could not be read; the previous selection and outputs were retained. " + _clean(state.get("error")))
        import_value = _get_parameter_raw(self, IMAGE_IMPORT_PARAMETER)
        if _flatten_import_values(import_value):
            self._apply_import_value(import_value)
        synchronized = self._sync_output(self._current_state(), force=True)
        self._reconcile_hmb_shot_routing(
            _shot_routing_catalog_identity(synchronized)
        )
        return None
