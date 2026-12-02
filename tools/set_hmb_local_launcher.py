"""Launch an approved Local library on a verified Desktop through a stable shortcut."""
from __future__ import annotations

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZipFile

PRODUCT = "HMB_GP_Production"
RECEIPT = ".hmb-install-receipt.json"
STABLE = "Start-HMB.cmd"
MARKER = b"@rem HMB approved Local release launcher\r\n"
RUNNER = "verify_and_start.py"
SPEC = "release.json"
APPROVALS = "launcher-releases"
MANIFEST = f"{PRODUCT}/release-manifest.json"
SHA256 = re.compile(r"[0-9a-f]{64}")
RELEASE_VERSION = re.compile(r"\d+\.\d+\.\d+")
RECEIPT_INVENTORIES = ("runtime_files", "editor_support_files")
DESKTOP_EXE = "griptape-nodes-desktop.exe"
ENGINE = "resources/engine-bundle"
EDITOR = f"{ENGINE}/python/Lib/site-packages/griptape_nodes_editor_dist/editor"
PYTHON = f"{ENGINE}/python/python.exe"
VELOPACK_ADDON = "resources/app.asar.unpacked/.webpack/main/native_modules/lib/native/velopack_nodeffi_win_x64_msvc.node"
CANONICAL_FILES = (
    DESKTOP_EXE, "resources/app.asar", PYTHON, f"{EDITOR}/index-editor.html",
    *(f"{ENGINE}/{name}" for name in (".distributions", ".engine-version", ".editor-version", ".version")),
)


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read_receipt(library):
    path = library / RECEIPT
    if library.resolve() != library or path.resolve() != path:
        raise ValueError("The installed Local receipt path is redirected.")
    receipt = json.loads(path.read_bytes())
    if receipt.get("schema") != "hmb-install-receipt":
        raise ValueError("The Local install receipt format is unrecognized.")
    return receipt


def check_library(selection, receipt=None):
    library = Path(selection["library"])
    if receipt is None:
        receipt = read_receipt(library)
    for key in ("release_version", "source_manifest_sha256"):
        if receipt.get(key) != selection[key]:
            raise ValueError(f"The Local install receipt changed ({key}).")
    # The official installer pins the ZIP manifest in its receipt. Older
    # staged installs also recorded the hash of the entire ZIP.
    archive_key = "stage_local_archive_sha256"
    if archive_key in receipt and archive_key in selection and receipt[archive_key] != selection[archive_key]:
        raise ValueError("The Local install receipt changed (stage_local_archive_sha256).")
    for row in selection["files"]:
        file = library / row["path"]
        if (file.resolve() != file or not file.is_relative_to(library)
                or file.stat().st_size != row["bytes"] or digest(file) != row["sha256"]):
            raise ValueError(f"The approved HMB file changed: {row['path']}")


def inventory(rows):
    result = {}
    seen = set()
    for row in rows:
        name = row["path"]
        path = PurePosixPath(name)
        size, sha = row["bytes"], row["sha256"]
        if (not path.parts or path.is_absolute() or path.as_posix() != name or ".." in path.parts
                or "\\" in name or ":" in name or name.casefold() in seen
                or type(size) is not int or size < 0 or not isinstance(sha, str) or not SHA256.fullmatch(sha)):
            raise ValueError(f"Invalid approved HMB inventory member: {name}")
        result[name] = (size, sha)
        seen.add(name.casefold())
    if not result:
        raise ValueError("The approved HMB file inventory is empty.")
    return result


def manifest_selection(raw, library):
    manifest = json.loads(raw)
    version = manifest["release_version"]
    if (manifest["library"] != PRODUCT or not RELEASE_VERSION.fullmatch(version)
            or manifest.get("schema") != "hmb-release-closure" or manifest.get("version") != 1):
        raise ValueError("Unrecognized release manifest.")
    records = manifest["files"]
    if any(type(row.get("install")) is not bool for row in records):
        raise ValueError("The Local release manifest has an invalid installer inventory.")
    files = [row for row in records if row["install"] or row["path"].startswith(("tools/", "resources/editor/"))]
    return {"library": str(library), "release_version": version, "files": files,
            "source_manifest_sha256": sha256(raw).hexdigest()}


def check_manifest_install(selection, receipt):
    rows = (row for key in RECEIPT_INVENTORIES for row in receipt[key])
    if inventory(rows) != inventory(selection["files"]):
        raise ValueError("The approved manifest and owned installed files differ.")
    check_library(selection, receipt)


def approved_manifest_path(approvals, manifest_sha):
    if not isinstance(manifest_sha, str) or not SHA256.fullmatch(manifest_sha):
        raise ValueError("The Local receipt has an invalid manifest digest.")
    path = approvals / f"{manifest_sha}.json"
    if path.resolve() != path:
        raise ValueError("The Local launcher approval path is redirected.")
    return path


def check_all_library(library, approvals, receipt=None):
    if receipt is None:
        receipt = read_receipt(library)
    manifest_sha = receipt["source_manifest_sha256"]
    path = approved_manifest_path(approvals, manifest_sha)
    if not path.is_file():
        raise ValueError("The installed Local package has no launcher approval. Install it with the HMB installer or enroll its verified ZIP.")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != manifest_sha:
        raise ValueError("The Local launcher approval was modified.")
    selection = manifest_selection(raw, library)
    check_manifest_install(selection, receipt)
    return selection["release_version"]


def store_approval(approvals, manifest_sha, raw):
    path = approved_manifest_path(approvals, manifest_sha)
    approvals.mkdir(exist_ok=True)
    if not path.exists():
        with NamedTemporaryFile(dir=approvals, prefix=".approve-", delete=False) as output:
            temporary = Path(output.name)
            output.write(raw)
        try:
            os.link(temporary, path)
        except FileExistsError:
            pass
        finally:
            temporary.unlink(missing_ok=True)
    if path.read_bytes() != raw:
        raise ValueError("The existing Local launcher approval was modified.")


def canonical_host_binding(gold, record):
    # The immutable HMB host was prepared from the reviewed Velopack package.
    # Its extracted Windows Update.exe and root execution stub have package names.
    hashes = {name.replace("\\", "/"): value for name, value in record["files"].items()}
    overlay = record["overlay_sha256"]
    if not SHA256.fullmatch(overlay):
        raise ValueError("The approved editor overlay identity is invalid.")
    files = {f"current/{name}": hashes[name] for name in CANONICAL_FILES}
    files[f"current/{EDITOR}/assets/index-hmb-rodong-{overlay[:16]}.js"] = overlay
    for target, source in (("Update.exe", "Squirrel.exe"), (DESKTOP_EXE, "griptape-nodes-desktop_ExecutionStub.exe"),
                           ("current/sq.version", "sq.version"), (f"current/{VELOPACK_ADDON}", VELOPACK_ADDON)):
        path = gold / source
        if path.resolve() != path:
            raise ValueError(f"The reviewed Windows package path is redirected: {source}")
        files[target] = digest(path)
    return {"files": files, "overlay_sha256": overlay, "helper_sha256": hashes["hmb_start_desktop.py"]}


def verify_current_desktop(binding, receipt):
    desktop = Path(os.environ["LOCALAPPDATA"]).absolute() / "ai.griptape.nodes.desktop"
    for name, expected in binding["files"].items():
        path = desktop / name
        if path.resolve() != path or not path.is_file() or digest(path) != expected:
            raise ValueError(f"The installed Griptape Desktop differs from the approved Local host: {name}")
    patch = receipt.get("native_editor_patch") or {}
    if patch.get("candidate_sha256") and patch["candidate_sha256"] != binding["overlay_sha256"]:
        raise ValueError("The installed Local library requires a different editor overlay.")
    return desktop / "current"


def launch_current(current, helper):
    # Reuse the reviewed host helper's process and protocol checks. Velopack
    # requires the real executable inside its canonical current directory.
    checks = runpy.run_path(str(helper))
    settings = Path(os.environ["APPDATA"]) / "Griptape Nodes/settings.json"
    if settings.exists() and json.loads(settings.read_bytes()).get("localEnginePath"):
        raise ValueError("Desktop is configured for a custom engine. Use the existing Desktop shortcut.")
    checks["ensure_desktop_closed"]()
    checks["verify_protocol"](current.parent)
    env = {**os.environ, "GTN_DESKTOP_DISABLE_UPDATES": "1", "GRIPTAPE_NODES_EDITOR_DIST": str((current / EDITOR).parent)}
    subprocess.Popen([str(current / DESKTOP_EXE)], cwd=current, env=env)
    return 0


def select(gold, library, archive, archive_sha256, *, all_versions=False):
    gold, library = gold.absolute(), library.absolute()
    if (not re.fullmatch(r"desktop-\d+\.\d+\.\d+-[0-9a-f]{8}-[0-9a-f]{8}", gold.name)
            or gold.resolve() != gold or gold.parent.name != "hosts"
            or gold.parent.parent.name != PRODUCT or library.resolve() != library):
        raise ValueError("The installation path is not a regular HMB installation.")
    if digest(archive) != archive_sha256:
        raise ValueError("Local release ZIP differs from the approved SHA-256.")
    record = json.loads((gold / "hmb-host.json").read_bytes())
    for name in ("hmb_start_desktop.py", "resources\\engine-bundle\\python\\python.exe"):
        if digest(gold / name) != record["files"][name]:
            raise ValueError(f"Private Desktop launcher changed: {name}")
    with ZipFile(archive) as release:
        raw = release.read(MANIFEST)
    selection = manifest_selection(raw, library)
    selection.update(gold=gold.name, stage_local_archive_sha256=archive_sha256)
    receipt = read_receipt(library)
    check_manifest_install(selection, receipt)
    home = gold.parent.parent
    launchers = home / "launchers"
    stable = home / STABLE
    if stable.exists() and not stable.read_bytes().startswith(MARKER):
        raise ValueError("The existing Start-HMB.cmd is not owned by the HMB launcher.")
    if launchers.resolve() != launchers or stable.resolve() != stable:
        raise ValueError("The launcher path is redirected.")
    if all_versions:
        binding = canonical_host_binding(gold, record)
        verify_current_desktop(binding, receipt)
        store_approval(home / APPROVALS, selection["source_manifest_sha256"], raw)
        selection = {"library": str(library), "gold": gold.name, "mode": "all", "canonical_host": binding}
    encoded = (json.dumps(selection, indent=2, ensure_ascii=False) + "\n").encode()
    implementation = Path(__file__).read_bytes()
    target = launchers / launcher_identity(selection, implementation, encoded)
    launchers.mkdir(exist_ok=True)
    if not target.exists():
        with TemporaryDirectory(dir=launchers) as temp:
            candidate = Path(temp) / "selected"
            candidate.mkdir()
            (candidate / RUNNER).write_bytes(implementation)
            (candidate / SPEC).write_bytes(encoded)
            try:
                candidate.rename(target)
            except FileExistsError:
                pass
    if target.resolve() != target or (target / RUNNER).read_bytes() != implementation or (target / SPEC).read_bytes() != encoded:
        raise ValueError("The selected private launcher differs from its receipt.")
    batch = MARKER + (
        '@echo off\r\nsetlocal\r\n'
        f'"%~dp0hosts\\{gold.name}\\resources\\engine-bundle\\python\\python.exe" -I -B '
        f'"%~dp0launchers\\{target.name}\\{RUNNER}"\r\n'
        'if not errorlevel 1 exit /b 0\r\npause\r\nexit /b 1\r\n'
    ).encode("ascii")
    with NamedTemporaryFile(dir=home, prefix=".select-", delete=False) as output:
        temporary = Path(output.name)
        output.write(batch)
    try:
        os.replace(temporary, stable)
    finally:
        temporary.unlink(missing_ok=True)
    return stable


def launcher_identity(selection, implementation, baseline):
    label = "all" if selection.get("mode") == "all" else f"v{selection['release_version']}"
    return f"{label}-{sha256(implementation + baseline).hexdigest()[:16]}"


def run_selected(*, verify_only=False):
    selected = Path(__file__).resolve().parent
    baseline = (selected / SPEC).read_bytes()
    selection = json.loads(baseline)
    if selected.name != launcher_identity(selection, Path(__file__).read_bytes(), baseline):
        raise ValueError("The selected launcher's release record changed.")
    if selection.get("mode") == "all":
        library = Path(selection["library"])
        receipt = read_receipt(library)
        version = check_all_library(library, selected.parents[1] / APPROVALS, receipt)
    else:
        check_library(selection)
        version = selection["release_version"]
    gold = selected.parents[1] / "hosts" / selection["gold"]
    interpreter = gold / "resources/engine-bundle/python/python.exe"
    if interpreter.resolve() != Path(sys.executable).resolve():
        raise ValueError("The selected Desktop Python changed.")
    if selection.get("mode") == "all":
        binding = selection["canonical_host"]
        helper = gold / "hmb_start_desktop.py"
        if (helper.resolve() != helper or digest(helper) != binding["helper_sha256"]
                or interpreter.resolve() != interpreter or digest(interpreter) != binding["files"][f"current/{PYTHON}"]):
            raise ValueError("The selected HMB launch helper or interpreter changed.")
        current = verify_current_desktop(binding, receipt)
        if not verify_only:
            return launch_current(current, helper)
    if verify_only:
        print(f"Verified HMB Local {version}, launcher mode {selection.get('mode', 'pinned')}.")
        return 0
    return subprocess.run([str(interpreter), "-I", "-B", str(gold / "hmb_start_desktop.py")], check=False).returncode


if __name__ == "__main__":
    if Path(__file__).name == RUNNER:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--verify-only", action="store_true")
        try:
            sys.exit(run_selected(**vars(parser.parse_args())))
        except (KeyError, OSError, TypeError, ValueError) as error:
            sys.exit(f"HMB was not started. {error}\nRestore the approved Local ZIP using the HMB installer.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--archive-sha256", required=True)
    parser.add_argument("--all-versions", action="store_true")
    print(select(**vars(parser.parse_args())))
