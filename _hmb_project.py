"""Bounded project identities shared by policy selection and video records.

Project names are identifiers, never paths supplied to a policy reader. Unknown
explicit projects fail closed; only old workflows with no project metadata use
the historical Super Wings 12 assignment.
"""
from __future__ import annotations

import json
import os
from hashlib import blake2b
from os import stat_result
from pathlib import Path
import re
import unicodedata
from typing import Any
from urllib.parse import quote, unquote, urlsplit


PRODUCTION_PROJECTS_ROOT = "P:/projects"
# This spelling is read from older workspaces and manifests. Catalog and
# source I/O under this root always uses the workstation's P: mapping.
_SAVED_PRODUCTION_PROJECTS_ROOT = "//192.168.200.19/v/projects"


def strip_windows_long_path_prefix(path: str | Path) -> str:
    """Return the ordinary drive or UNC spelling on every supported SDK."""
    text = str(path)
    windows = text.replace("/", "\\")
    if windows.upper().startswith("\\\\?\\UNC\\"):
        return text[0] * 2 + text[8:]
    if windows.startswith("\\\\?\\"):
        return text[4:]
    return text


def relocate_production_projects_path(value: Any) -> str:
    """Translate known saved addresses without touching the filesystem."""
    text = str(value or "").strip()
    path = text.replace("\\", "/")
    if path.casefold().startswith("file://"):
        try:
            parsed = urlsplit(path)
        except ValueError:
            return text
        if parsed.query or parsed.fragment:
            return text
        path = f"//{parsed.netloc}{unquote(parsed.path)}" if parsed.netloc else unquote(parsed.path)
        if re.match(r"^/[A-Za-z]:/", path):
            path = path[1:]
    # Native Windows file APIs can persist their extended spelling. Strip it
    # only after the resulting path matches one of the known roots below.
    path = strip_windows_long_path_prefix(path)
    if any(part in (".", "..") for part in path.split("/")):
        return text
    key = path.casefold()
    for alias in (_SAVED_PRODUCTION_PROJECTS_ROOT, PRODUCTION_PROJECTS_ROOT):
        prefix = alias.casefold()
        if key == prefix or key.startswith(prefix + "/"):
            return PRODUCTION_PROJECTS_ROOT + path[len(alias):]
    return text


def production_project_path_identity(path: Path) -> str:
    """Keep existing workstation sound IDs stable after drive normalization."""
    authored = relocate_production_projects_path(path)
    prefix = PRODUCTION_PROJECTS_ROOT
    if authored == prefix or authored.startswith(prefix + "/"):
        return _SAVED_PRODUCTION_PROJECTS_ROOT + authored[len(prefix):]
    return path.as_posix()


def resolve_project_drive_path(path: Path, *, strict: bool = False) -> Path:
    """Resolve links while retaining the P: address for paths on that drive."""
    path = Path(relocate_production_projects_path(path))
    resolved = path.resolve(strict=strict)
    if os.name == "nt" and path.is_relative_to(Path(PRODUCTION_PROJECTS_ROOT)):
        drive = Path(path.anchor)
        try:
            return drive / resolved.relative_to(drive.resolve(strict=True))
        except ValueError:
            # A link escaped the drive. Preserve the physical destination so
            # the caller can reject an out-of-bound path.
            return resolved
    return resolved


def local_original_preview_url(
    driver: Any, path: Path, details: stat_result, *, encode_path: bool = True,
) -> str:
    """Encode the native local download route without changing the file output."""
    from griptape_nodes.drivers.storage.local_storage_driver import LocalStorageDriver

    if not isinstance(driver, LocalStorageDriver):
        return ""
    base = urlsplit(driver.base_url)
    if (base.scheme not in {"http", "https"} or base.hostname not in {"localhost", "127.0.0.1", "::1"}
            or base.username or base.password or base.query or base.fragment):
        return ""
    absolute = Path(strip_windows_long_path_prefix(path))
    if not absolute.is_absolute() or ".." in absolute.parts:
        return ""
    if absolute.is_relative_to(Path(PRODUCTION_PROJECTS_ROOT)):
        # The SDK signs the resolved UNC spelling of a mapped drive. The
        # verified original and the local static route both support the drive
        # spelling, so reuse the SDK's stat-based cache version without a
        # second SMB resolve/stat or sending the physical UNC to the browser.
        display_path = f"{base.path.rsplit('/workspace', 1)[0]}/external/{absolute.as_posix()}"
        identity = f"{details.st_ino}:{details.st_size}:{details.st_mtime_ns}"
        version = blake2b(identity.encode("ascii"), digest_size=8).hexdigest()
        browser_path = quote(display_path, safe="/:") if encode_path else display_path
        return base._replace(path=browser_path, query=f"v={version}").geturl()
    workspace = Path(strip_windows_long_path_prefix(driver.workspace_directory)).resolve()
    try:
        display_path = f"{base.path}/{absolute.relative_to(workspace).as_posix()}"
    except ValueError:
        external = absolute.as_posix().removeprefix("/")
        display_path = f"{base.path.rsplit('/workspace', 1)[0]}/external/{external}"
    native_url = driver.create_signed_download_url(path)
    expected = base._replace(path=display_path).geturl()
    if not native_url.startswith(expected):
        return ""
    version = native_url[len(expected):]
    if re.fullmatch(r"\?v=[A-Za-z0-9_-]{1,128}", version) is None:
        return ""
    browser_path = quote(display_path, safe="/:") if encode_path else display_path
    return base._replace(path=browser_path, query=version[1:]).geturl()



DEFAULT_PROJECT_ID = "superwings12"
PROJECTS = {
    "dinoster5": {"project_id": "dinoster5", "project_name": "다이노스터", "project_folder": "Dinoster5"},
    "katuri8": {"project_id": "katuri8", "project_name": "까투리8", "project_folder": "Katuri8"},
    "superwings12": {"project_id": "superwings12", "project_name": "슈퍼윙즈12", "project_folder": "superwings12"},
}
_ALIASES = {
    "dinoster5": "dinoster5", "dinoster": "dinoster5", "다이노스터": "dinoster5", "다이노스터5": "dinoster5",
    "katuri8": "katuri8", "까투리8": "katuri8",
    "superwings12": "superwings12", "super wings 12": "superwings12",
    "슈퍼윙즈12": "superwings12", "슈퍼윙즈 12": "superwings12",
    "슈퍼윙스12": "superwings12", "슈퍼윙스 12": "superwings12",
}

# Case and season numbers match the project codes used by CGT. These are
# display names, independent of signed policy and broker project identities.
_CGT_PROJECT_NAMES = (
    "Dinoster4", "Katuri7", "Katuri8", "KaturiSP",
    "superwings10", "superwings11", "superwings12",
)
_PROJECT_DISPLAY_NAMES = {name.casefold(): name for name in _CGT_PROJECT_NAMES}
_PROJECT_DISPLAY_NAMES.update({key: project["project_folder"] for key, project in PROJECTS.items()})
_HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]")
_PROJECT_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def project_display_name(identifier: Any, name: Any = "") -> str:
    """Display a CGT project code while keeping original IDs and labels intact."""
    identifier = unicodedata.normalize("NFC", identifier).strip() if isinstance(identifier, str) else ""
    name = unicodedata.normalize("NFC", name).strip() if isinstance(name, str) else ""
    # Prefer a recognized code from either authoritative record field before
    # interpreting a legacy localized name that may omit a season number.
    for value in (identifier, name):
        canonical = _PROJECT_DISPLAY_NAMES.get(value.casefold())
        if canonical:
            return canonical
    legacy = _ALIASES.get(identifier.casefold())
    name_key = name.casefold()
    if not legacy and (not identifier or name_key not in {"dinoster", "다이노스터"}):
        legacy = _ALIASES.get(name_key)
    if legacy:
        return _PROJECT_DISPLAY_NAMES[legacy]
    if _HANGUL.search(name) and _PROJECT_CODE.fullmatch(identifier):
        return identifier
    return name or identifier


class ProjectPolicyPendingError(RuntimeError):
    """A selected known project has no separately supplied signed policy yet."""


def _identity(value: Any, *, path: bool = False) -> str:
    if not isinstance(value, str) or len(value) > 4096 or "\x00" in value:
        raise ValueError("project_identity_invalid")
    text = unicodedata.normalize("NFC", value).strip()
    if path:
        pieces = text.replace("\\", "/").rstrip("/").split("/")
        if any(part in {".", ".."} for part in pieces):
            raise ValueError("project_identity_invalid")
        text = pieces[-1]
        # A show's image collection may live directly inside its own folder:
        # projects/<show>/Ai_Ct_image. The catalog root itself is never a
        # project. Keep identity validation on the known immediate show name,
        # including all explicit-field mismatch checks below.
        regional_collection = (len(pieces) > 2 and pieces[-3].casefold() == "projects"
                               and re.fullmatch(r"ai_ct_image_[a-z0-9][a-z0-9_-]*", text, re.I))
        if len(pieces) > 1 and (text.casefold() == "ai_ct_image" or regional_collection):
            text = pieces[-2]
    elif "/" in text or "\\" in text or ":" in text:
        raise ValueError("project_identity_invalid")
    identity = _ALIASES.get(text.casefold())
    if identity is None:
        raise ValueError("project_unknown")
    return identity


def _resolve_candidates(candidates: list[str], default_legacy: bool) -> dict[str, str]:
    unique = set(candidates)
    if len(unique) > 1:
        raise ValueError("project_identity_mismatch")
    if not unique and not default_legacy:
        raise ValueError("project_required")
    return dict(PROJECTS[next(iter(unique), DEFAULT_PROJECT_ID)])


def resolve_project(value: Any = None, *, default_legacy: bool = True) -> dict[str, str]:
    """Compatibility entry point embedded in previously exported Scene builders."""
    try:
        return resolve_routing_project(value, default_legacy=default_legacy)
    except ValueError:
        if default_legacy or not (value is None or isinstance(value, str)):
            raise
        try:
            from griptape_nodes.retained_mode.managers.workflow.loading import is_loading_workflow
        except ImportError:
            is_loading_workflow = lambda: False
        if not is_loading_workflow():
            raise
        # Old exporters ask for a routing record just to populate ImageAsset.
        # Preserve the original label; an unresolved label confers no folder
        # or render destination. The Generator keeps its verbatim Only value.
        return {"project_id": "", "project_name": value or "", "project_folder": ""}


def resolve_routing_project(value: Any = None, *, default_legacy: bool = True) -> dict[str, str]:
    """Resolve a canonical ID, approved display name, or explicit record."""
    if value is None or value == "":
        return _resolve_candidates([], default_legacy)
    if isinstance(value, dict):
        return project_from_asset_payload(value, default_legacy=default_legacy)
    return dict(PROJECTS[_identity(value)])


def project_from_asset_payload(value: Any, *, default_legacy: bool = True) -> dict[str, str]:
    """Read project fields from ImageAsset state/payload, without reading files.

    Image arrays/catalog choices are intentionally excluded: the selected
    library project determines routing even when it contains imported images.
    """
    if value is None or value == "":
        return _resolve_candidates([], default_legacy)
    if isinstance(value, str):
        if len(value) > 1024 * 1024:
            raise ValueError("project_payload_too_large")
        try:
            value = json.loads(value)
        except (ValueError, TypeError) as exc:
            raise ValueError("project_payload_invalid") from exc
    if not isinstance(value, dict):
        raise ValueError("project_payload_invalid")
    candidates: list[str] = []
    visited: set[int] = set()

    def visit(record: dict[str, Any], depth: int) -> None:
        if depth > 4 or id(record) in visited:
            raise ValueError("project_payload_invalid")
        visited.add(id(record))
        for key in ("project_id", "project_name", "project_folder", "project_root"):
            raw = record.get(key)
            if raw is None or raw == "":
                continue
            candidates.append(_identity(raw, path=key == "project_root"))
        for key in ("project", "library", "image_asset", "asset_payload"):
            nested = record.get(key)
            if isinstance(nested, dict):
                visit(nested, depth + 1)
            elif key == "project" and nested not in (None, ""):
                candidates.append(_identity(nested))

    visit(value, 0)
    return _resolve_candidates(candidates, default_legacy)
