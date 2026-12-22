# Modified by HMB: use the private, release-pinned Agent namespace.
"""Nodes package."""

# The verified Local installer supplies optional provider/tool dependencies here.
# This directory contains only distributions missing from the approved engine.
# Prefer it to other libraries' edit environments without executing .pth files.
import json
import sys
from importlib import metadata, util
from importlib.machinery import SourceFileLoader
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
_local_dependencies = _root / ".hmb-agent-deps"
_tool_pins = {"dateparser": "1.4.1", "asteval": "1.0.9"}
if (_local_dependencies.is_dir() and _local_dependencies.resolve() == _local_dependencies
        and str(_local_dependencies) not in sys.path):
    ahead = next((index for index, path in enumerate(sys.path)
                  if ".venv" in Path(path).parts), len(sys.path))
    sys.path.insert(ahead, str(_local_dependencies))


def _prepared_tool_site():
    # The SDK owns edit-environment activation. Never add a checkout's .venv
    # to sys.path or undo the host's temporary quarantine during repair.
    if _local_dependencies.exists() or _local_dependencies.is_symlink():
        return _local_dependencies
    site = _root / ".venv/Lib/site-packages"
    if not any(isinstance(entry, str) and Path(entry) == site for entry in sys.path):
        raise ValueError("The SDK has not activated the HMB edit environment.")
    receipt = _root / ".hmb-install-receipt.json"
    config = _root / ".venv/pyvenv.cfg"
    if any(not file.is_file() or file.resolve() != file for file in (receipt, config)):
        raise ValueError("Missing HMB installation or environment.")
    data = json.loads(receipt.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("schema") != "hmb-install-receipt"
            or type(data.get("version")) is not int or data["version"] != 1
            or not isinstance(data.get("edit_environment"), dict) or data["edit_environment"].get("status") != "ready"):
        raise ValueError("The HMB edit environment is not ready.")
    return site


def _check_pinned_tool(name, version):
    try:
        site = _prepared_tool_site()
        package = site / name
        init = package / "__init__.py"
        info = site / f"{name}-{version}.dist-info" / "METADATA"
        if (not site.is_dir() or site.resolve() != site
                or any(not file.is_file() or file.resolve() != file for file in (init, info))):
            raise ValueError("Tool files are missing or redirected.")
        # importlib caches discovery by directory mtime. Two installs in one
        # Windows filesystem tick can leave a second version out of that cache.
        # Check just this tool without flushing the editor's global import caches.
        if any(entry != info.parent for entry in site.glob(f"{name}-*.dist-info", case_sensitive=False)):
            raise ValueError("Ambiguous tool installation.")
        candidates = list(metadata.Distribution.discover(name=name, path=[str(site)]))
        if len(candidates) != 1 or candidates[0].name != name or candidates[0].version != version:
            raise ValueError("Ambiguous or incompatible tool distribution.")
        # Validate the actual import, including an already loaded module. A
        # matching version in a different library is not our prepared copy.
        spec = util.find_spec(name)
        if (spec is None or spec.name != name or not isinstance(spec.loader, SourceFileLoader)
                or Path(spec.origin) != init or Path(spec.loader.path) != init
                or list(map(Path, spec.submodule_search_locations or [])) != [package]):
            raise ValueError("A different tool would be imported.")
        module = sys.modules.get(name)
        if module is not None and (
            Path(getattr(module, "__file__", "")) != init or getattr(module, "__version__", None) != version
            or getattr(module, "__loader__", None) is not spec.loader
            or list(map(Path, getattr(module, "__path__", []))) != [package]
        ):
            raise ValueError("An incompatible tool is already loaded.")
    except (AttributeError, ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        raise RuntimeError(f"HMB Agent requires {name} {version} in its prepared environment. "
                           "Check the HMB installation and restart the host.") from exc


def check_tool_dependency(module_name, distribution):
    """Keep the engine's live modules; reject an incompatible preloaded tool locally."""
    if module_name in _tool_pins or distribution in _tool_pins:
        if module_name != distribution:
            raise RuntimeError("Unexpected HMB tool distribution.")
        _check_pinned_tool(distribution, _tool_pins[distribution])
        return
    module = sys.modules.get(module_name)
    origin = getattr(module, "__file__", None)
    if not origin or not _local_dependencies.is_dir():
        return
    file = Path(origin).resolve()
    if file.is_relative_to(_local_dependencies):
        return
    candidates = list(metadata.Distribution.discover(name=distribution, path=[str(_local_dependencies)]))
    if not candidates:
        return
    site = next((p for p in file.parents if p.name.casefold() in ("site-packages", "dist-packages")), None)
    existing = list(metadata.Distribution.discover(name=distribution, path=[str(site)])) if site else []
    if len(existing) != 1 or existing[0].version != candidates[0].version:
        raise RuntimeError(f"HMB Agent requires {distribution} {candidates[0].version}. "
                           "A different copy is already loaded. Restart the HMB host before using this tool.")
