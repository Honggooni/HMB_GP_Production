"""Restore the approved local HMB manifest in Desktop's engine user config."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile


PRODUCT = "HMB_GP_Production"
MANIFEST = "griptape-nodes-library.json"
CONFIG = "griptape_nodes_config.json"
CONFIG_LIMIT = 8 * 1024 * 1024
REGISTER_ENV = "GTN_CONFIG_APP_EVENTS__ON_APP_INITIALIZATION_COMPLETE__LIBRARIES_TO_REGISTER"
ENV_LIBRARY_PATHS = "GTN_LIBRARY_PATHS"


def desktop_config_path(environ: Mapping[str, str] | None = None) -> Path:
    # The reviewed Windows Desktop 0.31 and 0.32 builds set XDG_CONFIG_HOME
    # from their Electron userData. The engine uses an inherited absolute
    # GTN_ENGINE_CONFIG_DIR first, and it does not append griptape_nodes to it.
    env = os.environ if environ is None else environ
    override = Path(env.get("GTN_ENGINE_CONFIG_DIR", ""))
    if override.is_absolute():
        return override / CONFIG
    appdata = Path(env.get("APPDATA", ""))
    if not appdata.is_absolute():
        raise ValueError("The Griptape Desktop user profile could not be located.")
    return appdata / "Griptape Nodes" / "xdg_config_home" / "griptape_nodes" / CONFIG


def _unique_fields(items):
    result = {}
    for name, value in items:
        if name in result:
            raise ValueError("Repeated JSON field.")
        result[name] = value
    return result


def _invalid_constant(_):
    raise ValueError("Invalid JSON constant.")


def _json(raw):
    return json.loads(raw, object_pairs_hook=_unique_fields, parse_constant=_invalid_constant)


def _read_plain(path: Path, *, optional=False) -> bytes | None:
    if not path.is_absolute() or path.anchor.startswith("\\\\") or path.resolve() != path:
        raise ValueError(f"The HMB registration source is redirected or outside the local profile: {path}")
    try:
        info = path.lstat()
    except FileNotFoundError:
        if optional:
            return None
        raise
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & reparse:
        raise ValueError(f"The HMB registration source is not a plain file: {path}")
    with path.open("rb") as stream:
        raw = stream.read(CONFIG_LIMIT + 1)
    if len(raw) > CONFIG_LIMIT:
        raise ValueError(f"The HMB registration source exceeds the size limit: {path}")
    return raw


def _approved_manifest(library: Path, expected_digest: str) -> Path:
    manifest = library / MANIFEST
    if not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
        raise ValueError("The HMB registration needs the approved library manifest hash.")
    raw = _read_plain(manifest)
    if sha256(raw).hexdigest() != expected_digest:
        raise ValueError("The approved HMB library manifest changed before registration.")
    data = _json(raw)
    if not isinstance(data, dict) or data.get("name") != PRODUCT:
        raise ValueError("The approved registration source is not the HMB library manifest.")
    return manifest


def _read_config(raw):
    if raw is None:
        return {}
    try:
        values = _json(raw)
    except (UnicodeError, ValueError) as error:
        raise ValueError("The Griptape user config is malformed. Its original bytes were preserved.") from error
    if not isinstance(values, dict):
        raise ValueError("The Griptape user config does not contain a JSON object.")
    return values


def _registrations(values):
    section = values
    for name in ("app_events", "on_app_initialization_complete"):
        section = section.setdefault(name, {})
        if not isinstance(section, dict):
            raise ValueError(f"The Griptape config entry '{name}' must be a JSON object.")
    entries = section.setdefault("libraries_to_register", [])
    if not isinstance(entries, list):
        raise ValueError("The Griptape 'libraries_to_register' setting must be a JSON list.")
    return entries


def _workspace(values, env):
    raw = env.get("GTN_CONFIG_WORKSPACE_DIRECTORY") or values.get("workspace_directory")
    if isinstance(raw, str) and Path(raw).is_absolute():
        return Path(raw)
    return None


def _registered_manifest(raw_path, workspace):
    if not isinstance(raw_path, str) or not raw_path:
        return None
    try:
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            if workspace is None:
                return None
            candidate = workspace / candidate
        candidate = candidate.resolve()
        if candidate.is_dir():
            for filename in (MANIFEST, "griptape_nodes_library.json"):
                if (candidate / filename).is_file():
                    return (candidate / filename).resolve()
            return None
        return candidate if candidate.suffix.casefold() == ".json" else None
    except (OSError, RuntimeError, ValueError):
        return None  # Preserve unrelated entries the engine may itself report as unavailable.


def _has_hmb_name(path):
    if path is None:
        return False
    try:
        raw = _read_plain(path, optional=True)
        return bool(raw is not None and isinstance(data := _json(raw), dict) and data.get("name") == PRODUCT)
    except (OSError, RuntimeError, ValueError):
        return False


def _configured_hmb(entries, manifest, workspace):
    registered = False
    for entry in entries:
        candidate = _registered_manifest(entry.get("path") if isinstance(entry, dict) else entry, workspace)
        if candidate == manifest:
            if isinstance(entry, dict) and entry.get("enabled", True) is not True:
                raise ValueError("The approved HMB library is disabled in Griptape settings. Its setting was preserved.")
            registered = True
        elif _has_hmb_name(candidate):
            raise ValueError("A different HMB library is already configured. Its setting was preserved.")
    return registered


def _plan(library, manifest_sha256, environ):
    env = os.environ if environ is None else environ
    manifest = _approved_manifest(library, manifest_sha256)
    config = desktop_config_path(env)
    original = _read_plain(config, optional=True)
    values = _read_config(original)
    entries = _registrations(values)
    workspace = _workspace(values, env)
    registered = _configured_hmb(entries, manifest, workspace)
    # The SDK reads environment-provided manifests before persisted entries.
    # Preserve the operator's existing environment and refuse a foreign HMB.
    provisioned = _configured_hmb(env.get(ENV_LIBRARY_PATHS, "").split(os.pathsep), manifest, workspace)
    override = env.get(REGISTER_ENV, "").strip()
    if override:
        try:
            configured = _json(override)
        except (ValueError, UnicodeError) as error:
            raise ValueError("The Griptape startup library override is malformed.") from error
        if not isinstance(configured, list):
            raise ValueError("The Griptape startup library override must be a JSON list.")
        registered = _configured_hmb(configured, manifest, workspace)
        if not registered and not provisioned:
            raise ValueError("The Griptape startup library override excludes HMB and was preserved.")
    provider = values.get("library", {})
    provisioner = env.get("GTN_CONFIG_LIBRARY__PROVISIONED_BY")
    if not provisioner and isinstance(provider, dict):
        provisioner = provider.get("provisioned_by")
    if not provisioned and provisioner not in (None, "engine", ""):
        raise ValueError("Griptape is configured to load only environment-provided libraries; those settings were preserved.")
    result = {"status": "already_registered" if registered or provisioned else "missing",
              "config": str(config), "manifest": str(manifest)}
    if result["status"] != "missing":
        return result, original, None
    entries.append(str(manifest))
    updated = (json.dumps(values, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    return result, original, updated


def get_hmb_registration_status(library, manifest_sha256, *, environ=None):
    """Inspect the startup user registration without modifying profile files."""
    return _plan(library, manifest_sha256, environ)[0]


def _replace_if_current(path, expected, content):
    if _read_plain(path, optional=True) != expected:
        raise ValueError("Griptape settings changed during HMB registration. The newer settings were preserved.")
    if content is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".hmb-registration-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if _read_plain(path, optional=True) != expected:
            raise ValueError("Griptape settings changed during HMB registration. The newer settings were preserved.")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@contextmanager
def ensure_hmb_registration(library: Path, manifest_sha256: str, *,
                            confirm: Callable[[Path], bool] | None = None,
                            environ: Mapping[str, str] | None = None):
    """Restore a missing approved entry while Desktop is closed; undo on caller failure."""
    result, original, updated = _plan(library, manifest_sha256, environ)
    if updated is None:
        yield result
        return
    config = Path(result["config"])
    if confirm is not None and not confirm(config):
        yield {**result, "status": "cancelled"}
        return
    _approved_manifest(library, manifest_sha256)
    _replace_if_current(config, original, updated)
    try:
        if get_hmb_registration_status(library, manifest_sha256, environ=environ)["status"] != "already_registered":
            raise ValueError("The Griptape startup configuration still excludes HMB.")
        yield {**result, "status": "restored"}
    except BaseException:
        _replace_if_current(config, updated, original)
        raise
