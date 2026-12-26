"""Prepare a private, versioned Windows host from the locally cached official package."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

EXECUTABLE = "griptape-nodes-desktop.exe"
VENDOR = "ai.griptape.nodes.desktop"
EDITOR = Path("resources/engine-bundle/python/Lib/site-packages/griptape_nodes_editor_dist/editor")
RECEIPT = "hmb-host.json"
LAUNCHER = "Start-HMB.cmd"
LAUNCH_HELPER = "hmb_start_desktop.py"

# These settings are inherited by this process tree only. Desktop uses a
# single-instance lock. Sending the user to an already running stock editor
# would defeat the private host selection.
LAUNCH = """@echo off
setlocal
"%~dp0resources\\engine-bundle\\python\\python.exe" -I -B "%~dp0hmb_start_desktop.py"
if not errorlevel 1 (
  exit /b 0
)
pause
exit /b 1
"""
LAUNCH_BYTES = LAUNCH.replace("\n", "\r\n").encode("ascii")
BUNDLE = Path("resources/engine-bundle")
HOST_FILES = (Path(LAUNCHER), Path(LAUNCH_HELPER), Path(EXECUTABLE), Path("resources/app.asar"),
              EDITOR / "index-editor.html", BUNDLE / "python/python.exe", BUNDLE / ".distributions",
              BUNDLE / ".engine-version", BUNDLE / ".editor-version", BUNDLE / ".version")
RECOVERY_INVENTORY = "hmb-recovery-inventory.json"
RECOVERY_STOCK_ENTRY = "hmb-recovery-stock-entry.html"
RECOVERY_HELPER = "hmb_desktop_recovery.py"
_VERSION_COMPONENT = r"(?:0|[1-9][0-9]{0,19})"
_PRERELEASE_ID = rf"(?:{_VERSION_COMPONENT}|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
_SEMVER = re.compile(
    rf"(?P<core>{_VERSION_COMPONENT}\.{_VERSION_COMPONENT}\.{_VERSION_COMPONENT})"
    rf"(?P<prerelease>-{_PRERELEASE_ID}(?:\.{_PRERELEASE_ID})*)?"
    r"(?P<build>\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
_MANIFEST_BYTES = 1024 * 1024


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified_host(target, record):
    # The copied hmb_start_desktop.py runs isolated, without the source tree.
    # Check actual package metadata even when a historical host receipt exists.
    manifest = target / "sq.version"
    if manifest.resolve() != manifest:
        raise ValueError("The private Desktop manifest is redirected.")
    with manifest.open("rb") as stream:
        metadata = _desktop_update_metadata(stream)
    version = metadata.findtext("{*}version", "")
    if (metadata.findtext("{*}id") != VENDOR or version not in ("0.34.0", "0.35.0")
            or version != record.get("desktop")):
        raise ValueError("The private host is not a supported Desktop release.")
    overlay = record["overlay_sha256"]
    if not re.fullmatch("[0-9a-f]{64}", overlay):
        raise ValueError("Invalid editor identity")
    assets = EDITOR / "assets" / f"index-hmb-rodong-{overlay[:16]}.js"
    if (set(record["files"]) != {str(file) for file in HOST_FILES}
            or (target / RECEIPT).resolve() != target / RECEIPT
            or json.loads((target / RECEIPT).read_bytes()) != record):
        raise ValueError(f"Unexpected Desktop identity: {target}")
    expected_files = {**record["files"], str(assets): overlay}
    recovery_files = record.get("recovery_files", {})
    if recovery_files and set(recovery_files) != {RECOVERY_INVENTORY, RECOVERY_STOCK_ENTRY, RECOVERY_HELPER}:
        raise ValueError("Unexpected Desktop recovery files")
    expected_files.update(recovery_files)
    for file, expected in expected_files.items():
        path = target / file
        if path.resolve() != path or digest(path) != expected:
            raise ValueError(f"Reviewed Desktop file changed: {path}")


def stage_runtime(gold, desktop):
    """A real sibling makes Desktop resolve its original top-level protocol executable."""
    if gold.resolve() != gold or desktop.resolve() != desktop or not re.fullmatch(
            r"desktop-\d+\.\d+\.\d+-[0-9a-f]{8}-[0-9a-f]{8}", gold.name):
        raise ValueError("Unrecognized private host location")
    if desktop.name != VENDOR or not (desktop / EXECUTABLE).is_file():
        raise ValueError("The installed Griptape Desktop launcher is missing")
    record = json.loads((gold / RECEIPT).read_bytes())
    target = desktop / ("HMB-pinned-" + gold.name)
    if not target.exists():
        verified_host(gold, record)
        with TemporaryDirectory(dir=desktop, prefix=".hmb-prepare-") as tmp:
            pending = Path(tmp) / "host"
            shutil.copytree(gold, pending)
            verified_host(pending, record)
            try:
                pending.rename(target)
            except FileExistsError:
                pass  # A concurrent launcher finished its own identical copy.
    verified_host(target, record)
    return target


def verify_protocol(desktop):
    """Verify the Windows association points at the official desktop launcher."""
    import winreg

    stub = desktop / EXECUTABLE
    if not stub.is_file() or stub.resolve() != stub:
        raise ValueError("The original Griptape protocol launcher is unavailable")
    for root, scheme, access in (
            (winreg.HKEY_CURRENT_USER, r"Software\Classes\gtn", winreg.KEY_ALL_ACCESS),
            (winreg.HKEY_CLASSES_ROOT, "gtn", winreg.KEY_READ)):
        # Electron 43 opens both existing HKCU keys with KEY_ALL_ACCESS even for its query.
        # Opening an existing key does not write or create it.
        with winreg.OpenKey(root, scheme, access=access) as key:
            winreg.QueryValueEx(key, "URL Protocol")
        with winreg.OpenKey(root, scheme + r"\shell\open\command", access=access) as key:
            registered = winreg.QueryValueEx(key, "")[0]
            command = re.fullmatch(r'"([^"]+)" "%1"', registered) if isinstance(registered, str) else None
            # The official installer can store different capitalization for the same Windows path.
            if (command is None or os.path.normcase(command[1]) != os.path.normcase(str(stub))
                    or not Path(command[1]).samefile(stub)):
                raise ValueError("The gtn: default is different. Use the existing Desktop shortcut.")
    choice = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\gtn\UserChoice"
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, choice)
    except FileNotFoundError:
        return
    with key:
        if winreg.QueryValueEx(key, "ProgId")[0].lower() != "gtn":
            raise ValueError("A different default app is selected for gtn: links.")


def ensure_desktop_closed():
    tasklist = Path(os.environ["SystemRoot"]) / "System32/tasklist.exe"
    tasks = subprocess.check_output([str(tasklist), "/fi", f"IMAGENAME eq {EXECUTABLE}", "/fo", "csv", "/nh"],
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if f'"{EXECUTABLE}"'.encode("ascii") in tasks.lower():
        raise RuntimeError("Save your work and close the running Griptape Desktop before starting HMB.")


def _desktop_update_metadata(stream):
    raw = stream.read(_MANIFEST_BYTES + 1)
    if len(raw) > _MANIFEST_BYTES:
        raise ValueError("A Desktop update manifest exceeds the size limit.")
    try:
        metadata = ElementTree.fromstring(raw).find("{*}metadata")
    except ElementTree.ParseError as exc:
        raise ValueError("A Desktop update manifest could not be read.") from exc
    if metadata is None:
        raise ValueError("A Desktop update manifest is missing package metadata.")
    return metadata


def pending_desktop_updates(current: Path, *, approved_version: str | None = None) -> tuple[Path, ...]:
    """Read the full cached packages Velopack could apply at startup."""
    if (current.name != "current" or current.parent.name != VENDOR
            or not current.parent.is_dir() or current.resolve() != current):
        raise ValueError("The Desktop update check requires the canonical installation path.")
    installed = ""
    if current.exists() or approved_version is None:
        manifest = current / "sq.version"
        if manifest.resolve() != manifest:
            raise ValueError("The installed Desktop update manifest is redirected.")
        with manifest.open("rb") as stream:
            metadata = _desktop_update_metadata(stream)
        installed = metadata.findtext("{*}version", "")
        if (metadata.findtext("{*}id") != VENDOR or metadata.findtext("{*}rid") != "win-x64"
                or metadata.findtext("{*}mainExe") != EXECUTABLE or not _SEMVER.fullmatch(installed)):
            raise ValueError("The installed Desktop update manifest differs from the reviewed Windows host.")
    # Recovery can compare against its verified version before switching back.
    # An equal-to-current cached package could otherwise immediately reapply.
    baseline = installed if approved_version is None else approved_version
    baseline_version = _SEMVER.fullmatch(baseline)
    if not baseline_version or baseline_version.group("prerelease") or baseline_version.group("build"):
        raise ValueError("The approved Desktop version must be an unqualified Stable release.")
    installed_core = tuple(map(int, baseline_version.group("core").split(".")))
    packages = current.parent / "packages"
    if packages.resolve() != packages:
        raise ValueError("The Desktop update cache is redirected.")
    try:
        cached = sorted(packages.iterdir())
    except FileNotFoundError:
        return ()
    pending = []
    for package in cached:
        # Velopack selects by the ZIP's manifest version, not the package's
        # filename or channel. Its startup scan considers every full package.
        if not package.name.endswith("-full.nupkg") or package.is_dir():
            continue
        if package.resolve() != package:
            raise ValueError("A cached Desktop update package is redirected.")
        try:
            with ZipFile(package) as archive:
                manifest = next((item for item in archive.infolist() if item.filename.endswith(".nuspec")), None)
                if manifest is None:
                    continue
                with archive.open(manifest) as stream:
                    metadata = _desktop_update_metadata(stream)
        except BadZipFile:
            continue
        version = metadata.findtext("{*}version", "")
        candidate = _SEMVER.fullmatch(version)
        if not candidate or not metadata.findtext("{*}id") or not metadata.findtext("{*}mainExe"):
            continue
        core = tuple(map(int, candidate.group("core").split(".")))
        if max(core) >= 2**64:
            continue
        # The approved installed hosts are unqualified Stable releases. An
        # equal-version prerelease is older; Rust semver also orders build metadata.
        if core > installed_core or (core == installed_core and not candidate.group("prerelease")
                                     and candidate.group("build")):
            pending.append(package)
    return tuple(pending)


def ensure_no_pending_desktop_update(current: Path) -> None:
    pending = pending_desktop_updates(current)
    if pending:
        names = ", ".join(package.name for package in pending)
        raise ValueError(f"Desktop has pending updates that would apply on startup: {names}")


def launch():
    local = Path(os.environ["LOCALAPPDATA"]).resolve()
    desktop = local / VENDOR
    gold = Path(__file__).resolve().parent
    if gold.parent != local / "HMB_GP_Production" / "hosts":
        raise ValueError("Run Start-HMB.cmd from the HMB installation in your local profile.")
    settings = Path(os.environ["APPDATA"]) / "Griptape Nodes/settings.json"
    if settings.exists() and json.loads(settings.read_bytes()).get("localEnginePath"):
        raise ValueError("Desktop is configured for a custom engine. Use the existing Desktop shortcut.")
    ensure_desktop_closed()
    verify_protocol(desktop)
    target = stage_runtime(gold, desktop)
    # Copying a missing runtime can take time. Recheck directly before launch.
    ensure_desktop_closed()
    verify_protocol(desktop)
    child_env = {**os.environ, "GTN_DESKTOP_DISABLE_UPDATES": "1",
                 "GRIPTAPE_NODES_EDITOR_DIST": str((target / EDITOR).parent)}
    subprocess.Popen([str(target / EXECUTABLE)], cwd=target, env=child_env)


def reviewed_package(package):
    from hmb_review_upstream import REVIEWED_DESKTOP_COMPONENTS, REVIEWED_DESKTOP_SHA256
    from restore_rodong_local_editor import EDITOR_1350, EDITOR_1360

    fingerprint = digest(package)
    for desktop, expected in REVIEWED_DESKTOP_SHA256.items():
        if fingerprint == expected:
            sdk, engine, editor = REVIEWED_DESKTOP_COMPONENTS[desktop]
            profile = {"0.135.0": EDITOR_1350, "0.136.0": EDITOR_1360}[editor]
            return desktop, sdk, engine, editor, fingerprint, profile
    raise ValueError("Desktop package differs from the reviewed official Windows release.")


def stage_stock_recovery(directory, stock_entry):
    # Velopack places these two installers one level above the active runtime.
    root_installers = {"Squirrel.exe", "griptape-nodes-desktop_ExecutionStub.exe"}
    files = {path.relative_to(directory).as_posix(): digest(path) for path in sorted(directory.rglob("*"))
             if path.is_file() and path.relative_to(directory).as_posix() not in root_installers}
    stock = directory / RECOVERY_STOCK_ENTRY
    stock.write_bytes(stock_entry)
    inventory = directory / RECOVERY_INVENTORY
    manifest = {"schema": "hmb-desktop-recovery-inventory", "version": 1, "files": files,
                "stock_entry": {"file": RECOVERY_STOCK_ENTRY, "target": (EDITOR / "index-editor.html").as_posix()}}
    inventory.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    helper = directory / RECOVERY_HELPER
    shutil.copyfile(Path(__file__).with_name(RECOVERY_HELPER), helper)
    return {path.name: digest(path) for path in (inventory, stock, helper)}


def prepare(package: Path, parent: Path) -> Path:
    from hmb_rodong_editor_0130 import build
    from restore_rodong_local_editor import entry_for_overlay

    desktop, sdk, engine, editor_version, package_sha, profile = reviewed_package(package)
    parent = parent.resolve()
    parent.mkdir(parents=True, exist_ok=True)
    recovery_helper = Path(__file__).with_name(RECOVERY_HELPER).read_bytes()
    launcher_version = hashlib.sha256(Path(__file__).read_bytes() + LAUNCH_BYTES + recovery_helper).hexdigest()[:8]
    target = parent / f"desktop-{desktop}-{profile.overlay_digest[:8]}-{launcher_version}"
    if target.exists():
        record = json.loads((target / RECEIPT).read_bytes())
        if (record["package_sha256"] != package_sha or record["overlay_sha256"] != profile.overlay_digest
                or (target / LAUNCHER).read_bytes() != LAUNCH_BYTES
                or (target / LAUNCH_HELPER).read_bytes() != Path(__file__).read_bytes()):
            raise ValueError(f"Installed private host differs from its receipt: {target}")
        verified_host(target, record)
        return target
    with TemporaryDirectory(dir=parent, prefix=".prepare-") as directory:
        pending = Path(directory) / "host"
        pending.mkdir()
        with ZipFile(package) as archive:
            for entry in archive.infolist():
                member = PurePosixPath(entry.filename)
                if member.parts[:2] != ("lib", "app") or entry.is_dir():
                    continue
                path = pending.joinpath(*member.parts[2:])
                if not path.resolve().is_relative_to(pending) or path == pending:
                    raise ValueError(f"Invalid package member: {member}")
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as source, path.open("xb") as destination:
                    shutil.copyfileobj(source, destination)
        editor = pending / EDITOR
        stock = editor / "assets" / profile.bundle
        html = editor / "index-editor.html"
        if digest(html) != profile.entry_digest or digest(stock) != profile.stock_digest:
            raise ValueError("Stock editor does not match the reviewed profile.")
        if ((pending / BUNDLE / ".version").read_text().strip() != sdk
                or (pending / BUNDLE / ".engine-version").read_text().strip() != engine
                or (pending / BUNDLE / ".editor-version").read_text().strip() != editor_version):
            raise ValueError("Bundled SDK, engine or editor version differs from the reviewed package.")
        overlay = build(stock.read_bytes())
        if hashlib.sha256(overlay).hexdigest() != profile.overlay_digest:
            raise ValueError("HMB editor overlay differs from the reviewed build.")
        stock_entry = html.read_bytes()
        recovery_files = stage_stock_recovery(pending, stock_entry)
        (editor / "assets" / profile.overlay).write_bytes(overlay)
        html.write_bytes(entry_for_overlay(stock_entry, profile.overlay))
        (pending / LAUNCHER).write_bytes(LAUNCH_BYTES)
        shutil.copyfile(__file__, pending / LAUNCH_HELPER)
        identity = {str(file): digest(pending / file) for file in HOST_FILES}
        receipt = {"desktop": desktop, "sdk": sdk, "engine": engine, "editor": editor_version,
                   "package_sha256": package_sha, "overlay_sha256": profile.overlay_digest,
                   "files": identity}
        if recovery_files:
            receipt["recovery_files"] = recovery_files
        (pending / RECEIPT).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        pending.rename(target)
    return target


def main():
    from hmb_review_upstream import DESKTOP

    local = Path(os.environ["LOCALAPPDATA"])
    parser = argparse.ArgumentParser(description=__doc__)
    archive = f"ai.griptape.nodes.desktop-{DESKTOP}-win-x64-stable-full.nupkg"
    parser.add_argument("--package", type=Path, default=local / VENDOR / "packages" / archive)
    parser.add_argument("--hosts", type=Path, default=local / "HMB_GP_Production/hosts")
    parser.add_argument("--desktop-root", type=Path, help="Prestage the pinned sibling alongside the installed Desktop")
    args = parser.parse_args()
    gold = prepare(args.package, args.hosts)
    if args.desktop_root:
        print(stage_runtime(gold, args.desktop_root.absolute()))
    print(gold)


if __name__ == "__main__":
    if Path(__file__).name == LAUNCH_HELPER:
        try:
            launch()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            sys.exit(f"HMB Desktop was not started: {error}")
    else:
        main()
