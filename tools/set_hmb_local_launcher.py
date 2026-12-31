"""Launch an approved Local library on a verified Desktop through a stable shortcut."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import secrets
import socket
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory, mkdtemp
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

PRODUCT = "HMB_GP_Production"
REVIEWED_LOCAL_DESKTOPS = ("0.34.0", "0.35.0")
RECEIPT = ".hmb-install-receipt.json"
STABLE = "Start-HMB.cmd"
SILENT = "Start-HMB.lnk"
RESET_UPDATE = "Reset-Desktop-Download.cmd"
MARKER = b"@rem HMB approved Local release launcher\r\n"
RUNNER = "verify_and_start.py"
SPEC = "release.json"
APPROVALS = "launcher-releases"
REGISTRATION_HELPER = "hmb_library_registration.py"
MANIFEST = f"{PRODUCT}/release-manifest.json"
SHA256 = re.compile(r"[0-9a-f]{64}")
RELEASE_VERSION = re.compile(r"\d+\.\d+\.\d+")
STABLE_DOWNLOAD = re.compile(
    r"ai\.griptape\.nodes\.desktop-(\d+\.\d+\.\d+)-win-x64-stable-(?:full|delta)\.nupkg(?:\.partial)?"
)
RECEIPT_INVENTORIES = ("runtime_files", "editor_support_files")
DESKTOP_EXE = "griptape-nodes-desktop.exe"
ENGINE = "resources/engine-bundle"
EDITOR = f"{ENGINE}/python/Lib/site-packages/griptape_nodes_editor_dist/editor"
PYTHON = f"{ENGINE}/python/python.exe"
GUI_PYTHON = f"{ENGINE}/python/pythonw.exe"
VELOPACK_ADDON = "resources/app.asar.unpacked/.webpack/main/native_modules/lib/native/velopack_nodeffi_win_x64_msvc.node"
CANONICAL_FILES = (
    DESKTOP_EXE, "resources/app.asar", PYTHON, f"{EDITOR}/index-editor.html",
    *(f"{ENGINE}/{name}" for name in (".distributions", ".engine-version", ".editor-version", ".version")),
)


class DesktopUpgradeRequired(ValueError):
    """Desktop must be checked with its HMB editor before it can be started."""


class LocalDesktopReviewRequired(DesktopUpgradeRequired):
    """Preserve the new Local Desktop for compatibility review."""


class LibraryRegistrationError(ValueError):
    """The verified HMB library could not be registered or confirmed by the engine."""


class _DesktopClosedDuringStartup(Exception):
    """The monitored Desktop quit normally before registration could be checked."""


def _check_startup_process(desktop):
    if desktop is None:
        return
    code = desktop.poll()
    if code == 0:
        raise _DesktopClosedDuringStartup
    if code is not None:
        raise LibraryRegistrationError(f"HMB 등록 확인 중 Griptape Desktop이 비정상 종료됐습니다 (종료 코드 {code}).")


def desktop_version(current):
    try:
        raw = (current / "sq.version").read_bytes()
        if len(raw) <= 64 * 1024:
            for value in ElementTree.fromstring(raw).iter():
                if value.tag.rsplit("}", 1)[-1] == "version" and value.text and RELEASE_VERSION.fullmatch(value.text):
                    return value.text
    except (OSError, ElementTree.ParseError):
        pass
    return "확인 필요"


def notify_desktop_upgrade(detail):
    if os.name != "nt":
        return False
    from ctypes import windll

    vendor_current = Path(os.environ["LOCALAPPDATA"]) / "ai.griptape.nodes.desktop/current"
    active = desktop_version(vendor_current)
    message = (f"현재 Griptape Desktop 버전: {active}\n\n"
               "Griptape 버전 또는 설치 파일의 변경을 감지했습니다. "
               "확인을 누르면 현재 설치를 백업하고 검증된 HMB UI와 로동마트를 복구한 뒤 "
               "Griptape를 다시 엽니다.\n\n"
               f"{detail}")
    return windll.user32.MessageBoxW(None, message, "HMB · Griptape 업데이트 복구 필요", 0x00010031) == 1


def notify_repair_failure(detail):
    if os.name == "nt":
        from ctypes import windll

        windll.user32.MessageBoxW(None, f"HMB 복구를 완료하지 못했습니다.\n\n{detail}",
                                  "HMB · Griptape 복구 오류", 0x00010010)


def notify_local_desktop_review(detail):
    if os.name != "nt":
        return False
    from ctypes import windll

    _, selection, _, _, _ = reviewed_selection()
    binding = selection["canonical_host"]
    message = "현재 Griptape에서 로동마트와 HMB 화면을 확인할 수 없어 작업을 열지 않았습니다."
    title = "HMB · Desktop 호환성 확인"
    if not selection.get("private_editor") or not binding.get("recovery_files"):
        windll.user32.MessageBoxW(None, message + "\n\n" + detail, title, 0x00010030)
        return False
    version = binding["desktop_version"]
    message += (f"\n\n현재 설치와 대기 업데이트를 백업하고 검증된 Desktop {version} 및 "
                "HMB 화면으로 복구한 뒤 실행할까요?\n아니오를 선택하면 설치와 다운로드를 그대로 둡니다.")
    return windll.user32.MessageBoxW(None, message + "\n\n" + detail, title, 0x00010134) == 6


def confirm_library_registration(_config):
    if os.name != "nt":
        return False
    from ctypes import windll

    return windll.user32.MessageBoxW(None,
        "Griptape 설정에서 설치된 HMB 라이브러리 등록이 빠졌습니다.\n\n"
        "확인을 누르면 검증된 HMB 등록 항목만 복원한 뒤 Desktop을 엽니다.\n"
        "취소하면 다음 실행 때 다시 묻습니다.",
        "HMB · 라이브러리 등록 복구", 0x00010031) == 1


def notify_library_registration_error(detail):
    if os.name == "nt":
        from ctypes import windll

        windll.user32.MessageBoxW(None, f"{detail}\n\n"
                                  "오류 노드가 열려 있다면 저장하지 말고, HMB 라이브러리가 목록에 나타난 뒤 기존 파일을 다시 여세요.",
                                  "HMB · 라이브러리 확인 필요", 0x00010030)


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


def private_editor_binding(gold, record):
    binding = canonical_host_binding(gold, record)
    entry = f"{EDITOR}/index-editor.html"
    roots = (gold / EDITOR, (gold / EDITOR).parent / "local-parent")
    assets = {}
    for root in roots:
        if not root.is_dir() or root.resolve() != root:
            raise ValueError("The reviewed editor distribution is missing or redirected.")
        for path in sorted(root.rglob("*")):
            if path.resolve() != path:
                raise ValueError(f"The reviewed editor path is redirected: {path}")
            if path.is_file():
                assets[path.relative_to(gold).as_posix()] = digest(path)
    if assets.get(entry) != binding["files"][f"current/{entry}"]:
        raise ValueError("The reviewed editor entry differs from its Desktop receipt.")
    binding["editor_files"] = assets
    if recovery := record.get("recovery_files"):
        approved = {"hmb-recovery-inventory.json", "hmb-recovery-stock-entry.html", "hmb_desktop_recovery.py"}
        if set(recovery) != approved:
            raise ValueError("The reviewed desktop has an invalid recovery inventory.")
        binding["recovery_files"] = recovery
        binding["desktop_version"] = record["desktop"]
    binding["vendor_files"] = {
        name: expected
        for name, expected in binding["files"].items() if name.startswith("current/")
        and not name.startswith(f"current/{EDITOR}/")
    }
    return binding


def verify_private_editor(binding, receipt, gold, *, vendor_required=True):
    vendor = Path(os.environ["LOCALAPPDATA"]).absolute() / "ai.griptape.nodes.desktop"
    patch_sha = (receipt.get("native_editor_patch") or {}).get("candidate_sha256")
    if patch_sha and patch_sha != binding["overlay_sha256"]:
        # Only a candidate separately approved against this exact Local receipt
        # may use a different editor. The installed vendor patch is untouched.
        approved = binding.get("transition_approval", {})
        if (approved.get("installed_overlay") != patch_sha or approved.get("tested_overlay") != binding["overlay_sha256"]
                or approved.get("manifest") != receipt["source_manifest_sha256"]
                or not SHA256.fullmatch(approved.get("preflight", ""))
                or not SHA256.fullmatch(approved.get("desktop_evidence", ""))):
            raise ValueError("The installed Local library requires a different editor overlay.")
    verified_gold = {**binding["editor_files"], **binding.get("recovery_files", {})}
    for root, records in ((gold, verified_gold), (vendor, binding["vendor_files"])):
        if root == vendor and not vendor_required:
            continue
        if root.resolve() != root:
            raise ValueError(f"The approved HMB Desktop path is redirected: {root}")
        for name, expected in records.items():
            path = root / name
            if path.resolve() != path or not path.is_file() or digest(path) != expected:
                if root == vendor:
                    raise DesktopUpgradeRequired(f"Griptape Desktop was updated. Verify the new engine and editor before starting HMB: {name}")
                raise ValueError(f"The approved HMB Desktop file is missing or changed: {name}")
    return vendor / "current", (gold / EDITOR).parent


def _isolated_files(gold, binding, receipt):
    """Read only the approved recovery source. Never copy a running Desktop's user data."""
    _, editor = verify_private_editor(binding, receipt, gold, vendor_required=False)
    recovery = binding["recovery_files"]
    helper = gold / "hmb_desktop_recovery.py"
    if digest(helper) != recovery[helper.name]:
        raise ValueError("The HMB recovery helper changed.")
    tools = runpy.run_path(str(helper))
    expected = {**binding["vendor_files"], **recovery, "hmb_start_desktop.py": binding["helper_sha256"]}
    files, entry, version, _ = tools["_approved_source"](gold, expected)
    if (version != binding["desktop_version"] or version not in REVIEWED_LOCAL_DESKTOPS
            or files.get(GUI_PYTHON) != binding["gui_python_sha256"]):
        raise ValueError("The retained Desktop version or GUI interpreter differs from the reviewed host.")
    return files, entry, editor, tools


def _local_updates(selection):
    # A Team record can never opt in, even if it also carries a Local flag.
    return "team" not in selection and selection.get("local_updates") is True


def _can_prepare_tray(selection):
    # The Team runtime is still verified by reviewed_selection before launch.
    return (selection.get("mode") == "all" and selection.get("isolated") is True
            and (_local_updates(selection) or isinstance(selection.get("team"), dict)))


def _isolated_root(gold, binding, *, for_reset=False):
    identity = binding["recovery_files"]["hmb-recovery-inventory.json"][:16]
    base = gold.parent.parent / "isolated"
    if not binding.get("local_update_runtime"):
        return base / identity / "ai.griptape.nodes.desktop"

    # Never let Local Velopack replace the Team tree or the retained source.
    # Keep a newer install/download intact for compatibility testing. On next
    # launch use a fresh verified copy until the reviewed host is selected.
    helper = gold / "hmb_start_desktop.py"
    if helper.resolve() != helper or digest(helper) != binding["helper_sha256"]:
        raise ValueError("The Local Desktop helper changed.")
    pending = runpy.run_path(str(helper))["pending_desktop_updates"]
    approved = tuple(map(int, binding["desktop_version"].split(".")))
    index = 0
    while True:
        slot = f"L{identity}-{index}"
        root = base / slot / "ai.griptape.nodes.desktop"
        current = root / "current"
        if root.resolve() != root or current.resolve() != current:
            raise ValueError("The Local Desktop slot is redirected.")
        if not root.exists():
            return root
        if (current / "sq.version").resolve() != current / "sq.version":
            raise ValueError("The Local Desktop version file is redirected.")
        version = desktop_version(current)
        if not RELEASE_VERSION.fullmatch(version):
            raise ValueError("Invalid Local Desktop version.")
        if tuple(map(int, version.split("."))) <= approved and (for_reset or not pending(current)):
            return root
        index += 1


def isolated_runtime(gold, binding, receipt, *, prepare=False):
    """Separate current/ and packages/ from Velopack's mutable vendor installation."""
    files, entry, editor, tools = _isolated_files(gold, binding, receipt)
    root = _isolated_root(gold, binding)
    if root.resolve() != root:
        raise ValueError("The HMB runtime directory is redirected.")
    installed = {"Update.exe": "Squirrel.exe", DESKTOP_EXE: "griptape-nodes-desktop_ExecutionStub.exe"}
    if prepare and not root.exists():
        import shutil

        root.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=root.parent, prefix=".stage-") as scratch:
            pending = Path(scratch) / "host"
            pending.mkdir()
            tools["_stage"](gold, entry, files, pending / "current")
            for name, source in installed.items():
                tools["_path_info"](gold / source)
                shutil.copyfile(gold / source, pending / name)
                if digest(pending / name) != binding["files"][name]:
                    raise ValueError(f"Desktop installer changed: {name}")
            try:
                pending.rename(root)
            except FileExistsError:
                pass
    tools["_path_info"](root, directory=True)
    current = root / "current"
    tools["_path_info"](current, directory=True)
    for name in installed:
        tools["_path_info"](root / name)
        if digest(root / name) != binding["files"][name]:
            raise ValueError(f"The retained Desktop installer changed: {name}")
    # Check the entire package, including Python, SDK, editor and native modules.
    _verify_runtime_tree(current, files)
    return current, editor


def _verify_runtime_tree(current, files):
    # Resolve the root once. Check each directory entry before descending;
    # resolving 20,000 deep paths separately dominates cold startup on Windows.
    import stat
    from concurrent.futures import ThreadPoolExecutor

    jobs = []
    pending = [(current, "")]
    unseen = set(files)
    while pending:
        parent, prefix = pending.pop()
        with os.scandir(parent) as entries:
            for row in entries:
                name = prefix + row.name
                info = row.stat(follow_symlinks=False)
                if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                        or stat.S_ISLNK(info.st_mode)):
                    raise ValueError(f"The retained Desktop path is redirected: {name}")
                if stat.S_ISDIR(info.st_mode):
                    pending.append((row.path, name + "/"))
                    continue
                if not stat.S_ISREG(info.st_mode) or name not in unseen:
                    raise ValueError(f"The retained Desktop file changed: {name}")
                unseen.remove(name)
                jobs.append((info.st_size, row.path, name))
    if unseen:
        raise ValueError(f"The retained Desktop file is missing: {min(unseen)}")

    # Read every byte on every launch. Batching avoids allocating a buffer
    # and a queued task for each of the embedded SDK's thousands of files.
    def verify(batch):
        buffer = bytearray(256 * 1024)
        view = memoryview(buffer)
        for size, path, name in batch:
            with open(path, "rb", buffering=0) as stream:
                if size < len(buffer):
                    if stream.readinto(buffer) != size:
                        raise ValueError(f"The retained Desktop file changed: {name}")
                    actual = sha256(view[:size])
                else:
                    actual = sha256()
                    while count := stream.readinto(buffer):
                        actual.update(view[:count])
                if actual.hexdigest() != files[name]:
                    raise ValueError(f"The retained Desktop file changed: {name}")

    if len(jobs) < 256:
        verify(jobs)
        return
    workers = min(6, os.cpu_count() or 1)
    jobs.sort(key=lambda item: item[0], reverse=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tasks = [pool.submit(verify, jobs[index::workers]) for index in range(workers)]
        for task in tasks:
            task.result()


def _verify_baseline(gold, binding, receipt):
    """A first selection still requires the original vendor comparison."""
    try:
        verify_private_editor(binding, receipt, gold)
        return
    except DesktopUpgradeRequired:
        # After a vendor update, allow the exact previously enrolled private
        # host to remain the fallback, never an arbitrary replacement.
        home = gold.parent.parent
        stable = home / STABLE
        if not stable.is_file() or stable.resolve() != stable:
            raise
        identities = re.findall(rb'%~dp0launchers\\(all-[a-f0-9]{16})\\verify_and_start\.py"', stable.read_bytes())
        if len(identities) != 1:
            raise
        selected = home / "launchers" / identities[0].decode("ascii")
        if any(path.resolve() != path for path in (selected, selected / RUNNER, selected / SPEC)):
            raise
        baseline = (selected / SPEC).read_bytes()
        previous = json.loads(baseline)
        if (previous.get("mode") != "all" or not previous.get("private_editor")
                or previous.get("gold") != gold.name
                or launcher_identity(previous, (selected / RUNNER).read_bytes(), baseline) != selected.name
                or any(previous["canonical_host"].get(key) != value for key, value in binding.items())):
            raise


def _bind_isolated(gold, binding, receipt):
    from hmb_desktop_recovery import INVENTORY
    from prepare_hmb_local_host import verified_host

    verified_host(gold, json.loads((gold / "hmb-host.json").read_bytes()))
    recovery = binding.get("recovery_files", {})
    if recovery.get("hmb_desktop_recovery.py") != digest(Path(__file__).with_name("hmb_desktop_recovery.py")):
        raise ValueError("A reviewed Desktop with the approved recovery helper is required.")
    if (gold / INVENTORY).resolve() != gold / INVENTORY or digest(gold / INVENTORY) != recovery[INVENTORY]:
        raise ValueError("The Desktop recovery inventory changed.")
    gui = gold / GUI_PYTHON
    binding["gui_python_sha256"] = json.loads((gold / INVENTORY).read_bytes())["files"][GUI_PYTHON]
    if gui.resolve() != gui or digest(gui) != binding["gui_python_sha256"]:
        raise ValueError("The reviewed GUI interpreter is missing or changed.")
    isolated_runtime(gold, binding, receipt, prepare=True)


def _approved_transition(gold, library, receipt, candidate, package, preflight, evidence, standard):
    """Admit only an exact package, editor, Local manifest and completed Desktop/SDK checks."""
    from hmb_griptape_update_preflight import (desktop_evidence_scope, inspect_candidate, product_digest,
                                                runtime_source_digest, standard_identity)
    from hmb_review_upstream import REVIEWED_DESKTOP_SHA256
    from hmb_team_desktop_compatibility import verified_profile

    candidate = candidate.absolute()
    if (candidate.parent != gold.parent or candidate.resolve() != candidate
            or not re.fullmatch(r"desktop-\d+\.\d+\.\d+-[0-9a-f]{8}-[0-9a-f]{8}", candidate.name)):
        raise ValueError("The next Desktop must be a prepared host under the same HMB installation.")
    version = desktop_version(candidate)
    if (version not in REVIEWED_DESKTOP_SHA256 or not candidate.name.startswith(f"desktop-{version}-")
            or tuple(map(int, version.split("."))) <= tuple(map(int, desktop_version(gold).split(".")))):
        raise ValueError("Only a newer reviewed Desktop can be queued for the next start.")
    manifest_sha = receipt["source_manifest_sha256"]
    runtime = runtime_source_digest(library)
    if runtime != runtime_source_digest():
        raise ValueError("The checked HMB source differs from the installed library.")
    source, standard_id = product_digest(), standard_identity(standard)
    profile = verified_profile(preflight, evidence, package, (version, REVIEWED_DESKTOP_SHA256[version]),
                               standard_id, source, runtime, manifest_sha)
    inspected = inspect_candidate(candidate)
    if (not inspected["editor_overlay"] or desktop_evidence_scope(inspected, standard_id, source, runtime)
            != json.loads(preflight.read_bytes())["desktop_evidence_scope"] or digest(preflight) != profile["preflight_sha256"]):
        raise ValueError("The staged Desktop differs from the tested HMB host.")
    record = json.loads((candidate / "hmb-host.json").read_bytes())
    binding = private_editor_binding(candidate, record)
    if (record["package_sha256"] != profile["desktop_package_sha256"]
            or binding["overlay_sha256"] != profile["overlay_sha256"]):
        raise ValueError("The candidate host differs from its package or editor approval.")
    binding["transition_approval"] = {
        "installed_overlay": (receipt.get("native_editor_patch") or {}).get("candidate_sha256"),
        "tested_overlay": profile["overlay_sha256"], "manifest": manifest_sha,
        "preflight": profile["preflight_sha256"], "desktop_evidence": profile["desktop_evidence_sha256"],
    }
    binding["local_update_runtime"] = True
    _bind_isolated(candidate, binding, receipt)
    return {"gold": candidate.name, "binding": binding, "manifest_sha256": manifest_sha,
            "desktop_evidence_sha256": profile["desktop_evidence_sha256"],
            "preflight_sha256": profile["preflight_sha256"]}


def verify_updated_local_stock(binding: dict) -> Path:
    """Use a newer Stable Desktop's own editor while its HMB overlay is reviewed."""
    vendor = Path(os.environ["LOCALAPPDATA"]).absolute() / "ai.griptape.nodes.desktop"
    current = vendor / "current"
    approved = binding.get("desktop_version", "")
    active = desktop_version(current)
    if (not RELEASE_VERSION.fullmatch(approved) or not RELEASE_VERSION.fullmatch(active)
            or tuple(map(int, active.split("."))) <= tuple(map(int, approved.split(".")))):
        raise ValueError("The installed Desktop is not a newer Stable version.")

    if active not in REVIEWED_LOCAL_DESKTOPS:
        raise ValueError(f"Desktop {active} needs HMB node creation, save/reopen and render checks.")
    package = vendor / "packages" / f"ai.griptape.nodes.desktop-{active}-win-x64-stable-full.nupkg"
    if package.resolve() != package or not package.is_file() or current.resolve() != current:
        raise ValueError("The newer Stable Desktop's local update package is unavailable.")
    with ZipFile(package) as archive:
        with archive.open(f"lib/app/{EDITOR}/index-editor.html") as stream:
            entry = stream.read(1024 * 1024 + 1)
        if len(entry) > 1024 * 1024:
            raise ValueError("The stock editor entry is larger than expected.")
        bundle = re.search(rb'\./assets/(index-[A-Za-z0-9_-]+\.js)', entry)
        if bundle is None:
            raise ValueError("The update package does not identify its stock editor bundle.")
        bundle_path = f"{EDITOR}/assets/{bundle.group(1).decode('ascii')}"
        for name in (*CANONICAL_FILES, "sq.version", VELOPACK_ADDON, bundle_path):
            installed = current / name
            if installed.resolve() != installed or not installed.is_file():
                raise ValueError(f"The updated Desktop file is unavailable: {name}")
            with archive.open(f"lib/app/{name}") as stock:
                if file_digest(stock, "sha256").hexdigest() != digest(installed):
                    raise ValueError(f"The installed Desktop differs from the Stable package: {name}")
    return current


def reset_local_update_downloads() -> dict:
    """Move only newer Stable downloads aside so Desktop can fetch them again."""
    _, selection, gold, interpreter, _ = reviewed_selection()
    if not _local_updates(selection):
        raise ValueError("Download reset is available on the Local update launcher.")
    helper = approved_helper(selection["canonical_host"], gold, interpreter)
    check_closed = runpy.run_path(str(helper))["ensure_desktop_closed"]
    check_closed()
    if selection.get("isolated"):
        binding = selection["canonical_host"]
        if not binding.get("local_update_runtime"):
            raise ValueError("An independent Local update slot is required.")
        current = _isolated_root(gold, binding, for_reset=True) / "current"
    else:
        current = Path(os.environ["LOCALAPPDATA"]).absolute() / "ai.griptape.nodes.desktop/current"
    packages = current.parent / "packages"
    active = desktop_version(current)
    if not RELEASE_VERSION.fullmatch(active) or packages.resolve() != packages or current.resolve() != current:
        raise ValueError("Cannot verify the installed Desktop and its download cache.")
    installed = tuple(map(int, active.split(".")))
    candidates = []
    for path in sorted(packages.iterdir()) if packages.is_dir() else ():
        match = STABLE_DOWNLOAD.fullmatch(path.name)
        if match and tuple(map(int, match[1].split("."))) > installed:
            if path.resolve() != path or not path.is_file():
                raise ValueError(f"The cached download is not a regular file: {path.name}")
            candidates.append(path)
    if not candidates:
        return {"installed_desktop": active, "reset_downloads": []}
    backups = gold.parent.parent / "desktop-update-downloads"
    if backups.resolve() != backups:
        raise ValueError("The download backup directory is redirected.")
    backups.mkdir(exist_ok=True)
    backup = Path(mkdtemp(dir=backups, prefix="reset-"))
    check_closed()
    moved = []
    try:
        for path in candidates:
            os.replace(path, backup / path.name)
            moved.append(path)
    except OSError:
        for path in reversed(moved):
            os.rename(backup / path.name, path)
        raise
    return {"installed_desktop": active, "reset_downloads": [path.name for path in moved], "backup": str(backup)}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_MCP_TOKEN = "GTN_ENGINE_ACCESS_TOKEN"


def _desktop_mcp_token(env, registration_tools):
    """Match Engine 0.119's configured source, or share one key with this child only."""
    if env.get("GTN_MCP_SERVER_HOST", "localhost").lower() not in ("localhost", "127.0.0.1"):
        return None
    token = env.get(_MCP_TOKEN)
    if token is None:
        try:
            config = registration_tools["desktop_config_path"](env)
            read = registration_tools["_read_plain"]
            values = registration_tools["_read_config"](read(config, optional=True))
            workspace = registration_tools["_workspace"](values, env)
            for folder in (workspace, config.parent):
                if folder is None:
                    continue
                source = read(folder / ".env", optional=True)
                if source is not None:
                    from dotenv.main import DotEnv
                    from io import StringIO

                    token = DotEnv(None, stream=StringIO(source.decode("utf-8-sig"))).get(_MCP_TOKEN)
                    if token is not None:
                        break
        except (ImportError, OSError, KeyError, ValueError):
            # An unreadable setting must not override existing clients' credentials.
            return None
    if token is None:
        env[_MCP_TOKEN] = token = secrets.token_urlsafe(32)
    token = token.strip()
    return token if token and token.isascii() and token.isprintable() else None


def _is_desktop_listener(desktop, current, port):
    """The engine may move to another port on collision. Never send a key to that port's prior owner."""
    if desktop.poll() is not None or os.name != "nt" or not 1 <= port <= 65535:
        return False
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # Query only this loopback listener. No application secrets or user input in the command.
    query = (
        "$ErrorActionPreference='Stop';"
        f"$tcp=@(Get-NetTCPConnection -State Listen -LocalAddress 127.0.0.1 -LocalPort {int(port)});"
        "if($tcp.Count -ne 1){exit 1};"
        "$p=Get-CimInstance Win32_Process -Filter ('ProcessId='+$tcp[0].OwningProcess);"
        f"if($p.ParentProcessId -ne {int(desktop.pid)}){{exit 1}};"
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8;[Console]::Write($p.ExecutablePath)"
    )
    try:
        result = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command", query],
                                env={k: v for k, v in os.environ.items() if k != _MCP_TOKEN},
                                capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
        return (result.returncode == 0 and desktop.poll() is None
                and Path(result.stdout.decode("utf-8-sig").strip()) == current / PYTHON)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return False


def _query_running_hmb_library(port, timeout, *, token=None):
    client = build_opener(ProxyHandler({}), _NoRedirect())
    endpoint = f"http://127.0.0.1:{port}/mcp/"
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    def call(method, params, request_id=None):
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        if request_id is not None:
            body["id"] = request_id
        with client.open(Request(endpoint, data=json.dumps(body).encode(), headers=headers), timeout=timeout) as response:
            if session := response.headers.get("mcp-session-id"):
                headers["mcp-session-id"] = session
            if request_id is None:
                return None
            raw = response.read(512 * 1024 + 1).decode()
        if len(raw) > 512 * 1024:
            raise ValueError("Unexpected engine response size.")
        line = next((part[5:].strip() for part in raw.splitlines() if part.startswith("data:")), raw)
        return json.loads(line)["result"]

    def lookup(name, request_id, **arguments):
        result = call("tools/call", {"name": name, "arguments": {"broadcast_result": False, **arguments}}, request_id)
        if result.get("isError"):
            raise ValueError("The engine did not process the library lookup.")
        return json.loads(result["content"][0]["text"])

    call("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                        "clientInfo": {"name": "HMB Local startup", "version": "1"}}, 1)
    call("notifications/initialized", {})
    registered = lookup("ListRegisteredLibrariesRequest", 2)
    if not registered.get("ok") or PRODUCT not in registered["libraries"]:
        raise LibraryRegistrationError("Griptape가 시작됐지만 HMB 라이브러리를 등록하지 못했습니다. 엔진의 라이브러리 로딩 오류를 확인하세요.")
    source = lookup("GetLibrarySourceInfoRequest", 3, library=PRODUCT)
    nodes = lookup("ListNodeTypesInLibraryRequest", 4, library=PRODUCT, include_metadata=False)
    if not source.get("ok") or not nodes.get("ok"):
        raise LibraryRegistrationError("등록된 HMB의 소스 경로와 노드 목록을 확인하지 못했습니다.")
    return Path(source["library_json_path"]), set(nodes["node_types"])


def _early_library_separator(lines, index, timestamp, manifest, row):
    """Desktop 0.34 can log the divider one record ahead of the final filename."""
    if not row or row[0] != "(GOOD)" or index < 1 or index + 2 >= len(lines):
        return False
    filename = "griptape-nodes-library.json"
    if os.path.normcase("".join(row[1:]) + filename) != os.path.normcase(manifest):
        return False
    prefix = timestamp + " | stdout | "
    previous, divider, tail, following = lines[index - 1:index + 3]
    if not all(line.startswith(prefix) for line in (previous, divider, tail, following)):
        return False
    if not re.fullmatch(r"│ ├─+┼─+┤ │", divider[len(prefix):].strip()):
        return False
    last_dir = previous[len(prefix):].strip().split("│")
    if len(last_dir) != 6 or last_dir[2].strip() != row[-1] or not row[-1].endswith(os.sep):
        return False
    if not re.fullmatch(r"│ │ +griptape-nodes-library\.json +│ +│ │", tail[len(prefix):].strip()):
        return False
    next_row = following[len(prefix):].strip().split("│")
    return (len(next_row) == 6 and not next_row[0] and not next_row[-1]
            and PRODUCT not in next_row[2]
            and re.fullmatch(r"(?:OK|!) - .+ v\d[\w.\-]*", next_row[2].strip()) is not None)


def _swapped_library_path_tail(lines, index, timestamp, manifest, row):
    """Desktop 0.34 sometimes writes the filename before the last directory fragment."""
    if (len(row) < 3 or row[0] != "(GOOD)" or row[-2] != "griptape-nodes-library.json"
            or not row[-1].endswith(os.sep) or index < len(row)):
        return False
    expected = "".join(row[1:-2]) + row[-1] + row[-2]
    if os.path.normcase(expected) != os.path.normcase(manifest):
        return False
    # Only accept adjacent records of this one row in the same stdout burst.
    prefix = timestamp + " | stdout | "
    for line, value in zip(lines[index - len(row):index], row):
        if not line.startswith(prefix) or not re.fullmatch(
                r"│ │ +" + re.escape(value) + r" +│ +│ │", line[len(prefix):].strip()):
            return False
    return True


def _early_library_path_head(lines, index, timestamp, manifest, version, row):
    """Desktop 0.34 can emit the first path cell immediately before the OK cell."""
    if (index < 6 or len(row) != 3 or row[0] != "(GOOD)" or not row[1].endswith(os.sep)
            or row[2] != "griptape-nodes-library.json"):
        return None
    # Do not search backwards for a plausible path. Only this complete,
    # contiguous, single-timestamp Rich row can supply the missing prefix.
    prefix = timestamp + " | stdout | "
    records = lines[index - 6:index + 1]
    if not all(line.startswith(prefix) for line in records):
        return None
    first, head, status, good, folder, filename, last = [line[len(prefix):].strip() for line in records]
    if first != last or not re.fullmatch(r"│ ├─+┼─+┤ │", first):
        return None
    match = re.fullmatch(r"│ │ +([^│]+?) +│ +│ │", head)
    if not match or not re.fullmatch(r"│ │ +" + re.escape(f"OK - {PRODUCT} v{version}")
                                     + r" +│ +No problems detected\. +│ │", status):
        return None
    for line, value in zip((good, folder, filename), row):
        if not re.fullmatch(r"│ │ +" + re.escape(value) + r" +│ +│ │", line):
            return None
    fragment = match[1]
    if os.path.normcase(fragment + row[1] + row[2]) == os.path.normcase(manifest):
        return fragment
    return None


def _batched_good_marker(lines, index, timestamp, manifest, version):
    """Desktop 0.35 can flush (GOOD) before its OK row or between path fragments."""
    prefix = timestamp + " | stdout | "
    status = f"OK - {PRODUCT} v{version}"
    divider = lines[index]
    # Accept only one complete, contiguous table record from the same flush.
    # Path order, version, success message and both dividers must still match.
    cells = []
    for i in range(index - 1, max(-1, index - 16), -1):
        line = lines[i]
        if line == divider:
            cells.reverse()
            if cells.count((status, "No problems detected.")) != 1 or cells.count(("(GOOD)", "")) != 1:
                return False
            cells.remove(("(GOOD)", ""))
            if cells.pop(0) != (status, "No problems detected."):
                return False
            return (bool(cells) and all(left and not right for left, right in cells)
                    and os.path.normcase("".join(left for left, _ in cells)) == os.path.normcase(manifest))
        if not line.startswith(prefix):
            break
        cell = re.fullmatch(r"│ │ +([^│]+?) +│ +([^│]*?) *│ │", line[len(prefix):].strip())
        if not cell:
            break
        cells.append((cell[1].strip(), cell[2].strip()))
    return False


def _ordered_desktop_registration(log, manifest, version, started_at, current):
    """Read Electron's ordered engine output when session.log interleaves table rows."""
    if current is None or log.resolve() != log:
        return None
    try:
        with log.open("rb") as stream:
            data = stream.read(4 * 1024 * 1024 + 1)
    except (FileNotFoundError, PermissionError):
        return None
    if len(data) > 4 * 1024 * 1024:
        return None
    # No other launch, a different interpreter, or a partial final record may
    # contribute any fields. Desktop timestamps use local wall time.
    command = f"EngineService: Command: {current / PYTHON} -m griptape_nodes_app"
    lower = started_at.astimezone().replace(tzinfo=None)
    upper = datetime.now()
    bound = False
    lines = []
    for line in data.rpartition(b"\n")[0].decode("utf-8", errors="replace").splitlines():
        match = re.fullmatch(r"\[(.{23})\] \[info\]  (.+)", line)
        if not match:
            continue
        try:
            stamp = datetime.fromisoformat(match[1])
        except ValueError:
            continue
        if stamp.tzinfo is not None or not lower <= stamp <= upper:
            continue
        message = match[2]
        if message.startswith(("__dirname:", "EngineService: Starting engine", "EngineService: Engine process stopped")):
            bound = False
            lines.clear()
        elif message.startswith("EngineService: Command:"):
            bound = os.path.normcase(message) == os.path.normcase(command)
            lines.clear()
        elif bound and message.startswith("[GTN-ENGINE] "):
            lines.append(f"{stamp.astimezone().isoformat()} | stdout | {message[13:]}")
    if not bound:
        return None
    return _registration_lines_ready(lines, manifest, version, started_at)


def _session_registration_ready(log, manifest, version, started_at):
    """Check the Rich library table and subsequent Engine Started banner from this launch."""
    if log.resolve() != log:
        raise LibraryRegistrationError("Griptape 세션 로그 경로가 변경되었습니다.")
    try:
        with log.open("rb") as stream:
            data = stream.read(4 * 1024 * 1024 + 1)
    except FileNotFoundError:
        return False
    if len(data) > 4 * 1024 * 1024:
        raise LibraryRegistrationError("Griptape 세션 로그가 확인 가능한 크기를 초과했습니다.")
    return _registration_lines_ready(data.decode("utf-8", errors="replace").splitlines(), manifest, version, started_at)


def _registration_lines_ready(lines, manifest, version, started_at):
    # Never carry a partial record across a session boundary or concatenate
    # path fragments from a different library in the next table row.
    now = datetime.now(timezone.utc)
    row = None
    confirmed = False
    for index, line in enumerate(lines):
        parts = line.split(" | ", 2)
        if len(parts) != 3 or parts[1] != "stdout":
            continue
        try:
            stamp = datetime.fromisoformat(parts[0])
        except ValueError:
            continue
        if stamp.tzinfo is None or not started_at <= stamp <= now:
            continue
        text = parts[2].strip()
        if text.startswith("• Loading Griptape"):
            row, confirmed = None, False
            continue
        cells = text.split("│")
        if len(cells) == 6 and not cells[0] and not cells[-1]:
            cell = cells[2].strip()
            if f" - {PRODUCT} v" in cell:
                if cell != f"OK - {PRODUCT} v{version}":
                    raise LibraryRegistrationError("Griptape 세션에서 설치한 HMB 버전의 등록 성공을 확인하지 못했습니다.")
                row = []
            elif row is not None:
                row.append(cell)
            continue
        banner = re.fullmatch(r"┌─+ Griptape Nodes Engine Started ─+┐", text)
        if row is not None and (banner or text.startswith(("│ ├─", "│ └─"))):
            if re.fullmatch(r"│ ├─+┼─+┤ │", text):
                if _early_library_separator(lines, index, parts[0], manifest, row):
                    row.append("griptape-nodes-library.json")
                elif _swapped_library_path_tail(lines, index, parts[0], manifest, row):
                    row[-2], row[-1] = row[-1], row[-2]
                elif head := _early_library_path_head(lines, index, parts[0], manifest, version, row):
                    row.insert(1, head)
                elif (not row or row[0] != "(GOOD)") and _batched_good_marker(lines, index, parts[0], manifest, version):
                    row, confirmed = None, True
                    continue
            if not row or row[0] != "(GOOD)" or os.path.normcase("".join(row[1:])) != os.path.normcase(manifest):
                raise LibraryRegistrationError("Griptape 세션에서 승인된 HMB 등록 경로를 확인하지 못했습니다.")
            row, confirmed = None, True
        if banner:
            if not confirmed:
                raise LibraryRegistrationError("이번 Griptape 실행에서 HMB 등록 성공 기록을 찾지 못했습니다.")
            return True
    return False


def verify_running_hmb_library(library, env, *, wait_seconds=90, started_at=None, desktop=None, current=None, token=None):
    started_at = started_at or datetime.now(timezone.utc)
    manifest = library / "griptape-nodes-library.json"
    installed = json.loads(manifest.read_bytes())
    expected = {node["class_name"] for node in installed["nodes"]}
    try:
        port = int(env.get("GTN_MCP_SERVER_PORT", "8125"))
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise LibraryRegistrationError("Griptape 로컬 엔진의 확인 포트가 올바르지 않습니다.")
    deadline = monotonic() + wait_seconds
    last_registration_error = None
    log = None
    log_reason = "MCP access denied."
    while (remaining := deadline - monotonic()) > 0:
        # Never wait for a later launch to take over this process's port or log.
        _check_startup_process(desktop)
        if log is not None:
            try:
                version = installed["metadata"]["library_version"]
                ordered = _ordered_desktop_registration(log.parent.parent / "main.log", manifest, version,
                                                        started_at, current) if desktop is not None else None
                if ordered or (ordered is None and _session_registration_ready(log, manifest, version, started_at)):
                    print(f"Verified HMB version, manifest path and Engine Started in this launch's {'session.log' if ordered is None else 'main.log'}. "
                          f"{log_reason} Node list not verified.")
                    return
            except OSError as error:
                raise LibraryRegistrationError("Griptape 세션 로그를 읽을 수 없습니다.") from error
            sleep(min(0.5, remaining))
            continue
        try:
            if desktop is not None:
                # Don't run the process query until the TCP listener is up.
                with socket.create_connection(("127.0.0.1", port), timeout=min(1, remaining)):
                    pass
                if not token or not _is_desktop_listener(desktop, current, port):
                    log_reason = "MCP ownership or credentials not verified."
                    appdata = Path(env.get("APPDATA", ""))
                    if not appdata.is_absolute():
                        raise LibraryRegistrationError("Griptape 세션 로그 경로를 확인할 수 없습니다.")
                    log = appdata / "Griptape Nodes/logs/engine/session.log"
                    continue
                actual, nodes = _query_running_hmb_library(port, min(remaining, 5), token=token)
            else:
                actual, nodes = _query_running_hmb_library(port, min(remaining, 5))
        except HTTPError as error:
            if error.fp is not None:
                error.close()
            if error.code in (401, 403):
                appdata = Path(env.get("APPDATA", ""))
                if not appdata.is_absolute():
                    raise LibraryRegistrationError("Griptape 세션 로그 경로를 확인할 수 없습니다.") from error
                log = appdata / "Griptape Nodes/logs/engine/session.log"
                deadline = min(deadline, monotonic() + 30)
                last_registration_error = LibraryRegistrationError("이번 실행의 HMB 등록과 엔진 시작 기록을 확인하지 못했습니다.")
                continue
        except LibraryRegistrationError as error:
            # MCP can start responding before the engine begins loading shape and library metadata.
            last_registration_error = error
        except (OSError, ValueError, IndexError, KeyError, TypeError):
            pass
        else:
            if actual.resolve() != manifest or nodes != expected:
                raise LibraryRegistrationError("Griptape가 승인된 HMB 경로와 노드 목록을 불러오지 않았습니다.")
            print(f"Verified running HMB library registration ({len(nodes)} node types).")
            return
        sleep(min(2, max(0, deadline - monotonic())))
    _check_startup_process(desktop)
    if last_registration_error is not None:
        raise last_registration_error
    raise LibraryRegistrationError("Griptape 로컬 엔진에서 HMB 등록을 아직 확인하지 못했습니다. Engine 상태와 Libraries 목록을 확인하세요.")


def _pending_transition(selection, receipt, directory):
    candidate = selection.get("next_host")
    if not candidate or candidate["manifest_sha256"] != receipt["source_manifest_sha256"]:
        return None
    # A terminated or failed first launch cannot loop. Re-enrolment after
    # review creates a new launcher identity when the tested pair changes.
    marker = directory / "next-host-failed"
    if marker.resolve() != marker or marker.exists():
        return None
    return candidate


def _checked_runtime(gold, binding, receipt, prepare_local=False):
    helper = approved_helper(binding, gold, gold / PYTHON)
    current, editor = isolated_runtime(gold, binding, receipt, prepare=prepare_local)
    return current, helper, editor


def _run_protected(selection, gold, receipt, registration, *, verify_only, login=False):
    if registration is None:
        raise LibraryRegistrationError("The protected HMB launcher requires verified registration.")
    directory = Path(__file__).resolve().parent
    local_updates = _local_updates(selection)
    release = receipt["source_manifest_sha256"]
    next_host = _pending_transition(selection, receipt, directory)
    if next_host:
        candidate = gold.parent / next_host["gold"]
        marker = directory / "next-host-failed"
        if not verify_only:
            with marker.open("xb") as output:
                output.write(next_host["preflight_sha256"].encode("ascii"))
        try:
            if candidate.parent != gold.parent or candidate.resolve() != candidate:
                raise ValueError("The selected candidate is redirected.")
            runtime = _checked_runtime(candidate, next_host["binding"], receipt, local_updates and not verify_only)
            if verify_only:
                return
            result = launch_current(*runtime, registration=registration, isolated=True,
                                    local_updates=local_updates, login=login, release=release)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
            if verify_only:
                raise
            # Never stop a potentially active Desktop or open a second copy.
            # If startup reached the UI, the original environment is selected
            # on the next launch after the user quits.
            try:
                _ensure_closed_hidden()
            except (RuntimeError, OSError, subprocess.SubprocessError):
                raise LibraryRegistrationError(
                    "새 HMB 환경 확인에 실패했습니다. 현재 작업을 종료한 뒤 다음 실행에서 이전 환경을 엽니다."
                ) from error
        else:
            if result == 0:
                marker.unlink()
            return result
    runtime = _checked_runtime(gold, selection["canonical_host"], receipt, local_updates and not verify_only)
    if not verify_only:
        return launch_current(*runtime, registration=registration, isolated=True,
                              local_updates=local_updates, login=login, release=release)


def _desktop_window(executables, pid=None):
    """Find exactly one approved editor, including a hidden tray window."""
    import ctypes as c
    from ctypes import wintypes as w

    user = c.WinDLL("user32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user.EnumWindows.argtypes = [callback, w.LPARAM]
    user.GetWindow.argtypes = [w.HWND, w.UINT]
    user.GetWindow.restype = w.HWND
    user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    user.GetClassNameW.argtypes = user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, c.c_int]
    user.IsWindowVisible.argtypes = [w.HWND]
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    kernel.OpenProcess.restype = w.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    matches = []

    @callback
    def visit(hwnd, _):
        if user.GetWindow(hwnd, 4):  # GW_OWNER
            return True
        owner = w.DWORD()
        if not user.GetWindowThreadProcessId(hwnd, c.byref(owner)) or (pid and owner.value != pid):
            return True
        text = c.create_unicode_buffer(512)
        user.GetClassNameW(hwnd, text, len(text))
        if text.value != "Chrome_WidgetWin_1":
            return True
        user.GetWindowTextW(hwnd, text, len(text))
        if "Griptape Nodes Desktop" not in text.value and not (pid and not text.value):
            return True
        handle = kernel.OpenProcess(0x1000, False, owner.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if handle:
            try:
                path = c.create_unicode_buffer(32768)
                capacity = w.DWORD(len(path))
                if (kernel.QueryFullProcessImageNameW(handle, 0, path, c.byref(capacity))
                        and Path(path.value) in executables):
                    matches.append((hwnd, owner.value))
            finally:
                kernel.CloseHandle(handle)
        return True

    if user.EnumWindows(visit, 0) and len(matches) == 1:
        return matches[0]
    return None


def _show_editor(match):
    import ctypes as c
    from ctypes import wintypes as w

    hwnd, pid = match
    window = w.HWND(hwnd)
    user = c.WinDLL("user32", use_last_error=True)
    owner = w.DWORD()
    user.GetWindowThreadProcessId(window, c.byref(owner))
    if pid != owner.value:
        return False
    if user.IsIconic(window):
        user.ShowWindowAsync(window, 9)  # SW_RESTORE
    elif not user.IsWindowVisible(window):
        user.ShowWindowAsync(window, 5)  # SW_SHOW preserves the restored window placement
    for _ in range(20):
        if user.IsWindowVisible(window) and not user.IsIconic(window):
            break
        sleep(.01)
    user.SetForegroundWindow(window)
    return True


def _session_window(match, manifest, *, mark=False, clear=False):
    # A window property dies with its HWND. A different release, launcher
    # or reboot can never inherit a successful registration from disk.
    import ctypes as c
    from ctypes import wintypes as w

    user = c.WinDLL("user32", use_last_error=True)
    hwnd = w.HWND(match[0])
    owner = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, c.byref(owner))
    if owner.value != match[1]:
        return False
    name = "HMB.ready." + Path(__file__).parent.name + "." + manifest
    if clear:
        return bool(user.RemovePropW(hwnd, name))
    if mark:
        return bool(user.SetPropW(hwnd, name, w.HANDLE(1)))
    return user.GetPropW(hwnd, name) == 1


def _resume_editor(selection, gold, receipt, *, login):
    if os.name != "nt" or Path(sys.executable).name.lower() != "pythonw.exe":
        return False
    # Only focus an existing window. Every new process still needs full validation.
    allowed = set()
    for host in (selection, selection.get("next_host")):
        if not host:
            continue
        source = gold.parent / host["gold"]
        binding = host["binding"] if host is not selection else host["canonical_host"]
        if source.parent != gold.parent or source.resolve() != source:
            return False
        base = source.parent.parent / "isolated"
        identity = binding["recovery_files"]["hmb-recovery-inventory.json"][:16]
        if not re.fullmatch("[0-9a-f]{16}", identity):
            return False
        # A running Local may have received a pending package. Its verified
        # window is still valid, even when the next launch needs another slot.
        if binding.get("local_update_runtime"):
            slots = [slot for slot in base.glob(f"L{identity}-*")
                     if re.fullmatch(f"L{identity}-[0-9]+", slot.name)]
        else:
            slots = [base / identity]
        for slot in slots:
            exe = slot / "ai.griptape.nodes.desktop" / "current" / DESKTOP_EXE
            if exe.resolve() == exe:
                allowed.add(exe)
    existing = _desktop_window(allowed)
    if not existing:
        return False
    if login:
        return True
    release = receipt["source_manifest_sha256"]
    if _session_window(existing, "loading." + release):
        # Queue an open, never expose a transient connection failure. Recheck
        # after posting so a simultaneous transition to ready cannot lose it.
        if _session_window(existing, "open." + release, mark=True) and _session_window(existing, "loading." + release):
            return True
    if _session_window(existing, release):
        return _show_editor(existing)
    return False


def _startup_status(log, current, started_at):
    """Read this Desktop's startup only. These hints control visibility, never trust."""
    try:
        with log.open("rb") as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - 512 * 1024))
            lines = stream.read().rpartition(b"\n")[0].decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    command = os.path.normcase(f"EngineService: Command: {current / PYTHON} -m griptape_nodes_app")
    lower = started_at.astimezone().replace(tzinfo=None).isoformat(" ", timespec="milliseconds")
    status = None
    for line in lines:
        if not line.startswith("[") or line[1:24] < lower:
            continue
        message = line.partition("]  ")[2]
        if message.startswith(("__dirname:", "EngineService: Starting engine")):
            status = None
        elif message.startswith("EngineService: Command:"):
            status = "starting" if os.path.normcase(message) == command else None
        elif status and message.startswith(("EngineService: Engine process stopped",
                                            "EngineService: Failed to start", "EngineService: Engine process exited")):
            status = "failed"
        elif status == "starting" and message.startswith("[GTN-ENGINE] ") and "Engine is ready to receive events" in message:
            status = "engine"
        elif (status == "engine" and message.startswith("[GTN-ENGINE] ")
              and re.search(r"payload_type=(?:GetAllInfoForLibrary|LoadMetadataForAllLibraries)ResultSuccess,", message)):
            # Media permission for the iframe is granted even when the parent
            # never establishes its session. Require actual editor requests.
            status = "editor"
    return status


def _startup_decision(status, elapsed, verified_for):
    # A real failure or a sign-in prompt must remain reachable.
    if status == "failed" or elapsed >= 90:
        return "expose"
    if verified_for is not None:
        if status == "editor":
            return "ready"
        if verified_for >= 2.5 and status != "starting":
            return "inspect"
    if status is None and elapsed >= 12 and verified_for is None:
        return "expose"
    return "wait"


def _check_editor_connection(match, *, ready_engine=None):
    """One retry on the verified startup window. Never restart a stopped engine."""
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    query = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$element = [System.Windows.Automation.AutomationElement]
$scope = [System.Windows.Automation.TreeScope]::Descendants
$window = $element::FromHandle([IntPtr]([long]$env:HMB_BOOT_HWND))
$owner = [int]$env:HMB_BOOT_PID
$retrySent = $false
for ($i=0; $i -lt 20; $i++) {
    if ($window.Current.ProcessId -ne $owner -or $window.Current.ClassName -ne 'Chrome_WidgetWin_1') {exit 1}
    $buttons = @()
    $failure = $false
    $startupTitle = $false
    $startupDetail = $false
    $logs = $false
    $manage = $false
    $items = $window.FindAll($scope,[System.Windows.Automation.Condition]::TrueCondition)
    foreach ($item in $items) {
        $type = $item.Current.ControlType.ProgrammaticName
        $name = $item.Current.Name
        if ($type -eq 'ControlType.Document' -and $name -eq 'Griptape Nodes Editor') {exit 0}
        if ($type -eq 'ControlType.Text' -and $name -eq "Can't reach your engine") {$failure=$true}
        if ($type -eq 'ControlType.Text' -and $name -ceq 'Engine failed to start') {$startupTitle=$true}
        if ($type -eq 'ControlType.Text' -and $name -ceq 'Something went wrong bringing the engine up. Check the logs for details.') {$startupDetail=$true}
        if ($type -ne 'ControlType.Button') {continue}
        if ($name -eq 'View logs') {$logs=$true}
        if ($name -eq 'Manage engines') {$manage=$true}
        if ($name -eq 'Try again' -and $item.Current.IsEnabled) {$buttons+=$item}
    }
    if (!$retrySent -and $logs -and $manage -and $buttons.Count -eq 1 -and ($failure -or $startupTitle)) {
        if ($startupTitle) {
            # Desktop can show a stale startup error while its own engine is
            # already serving HMB. This button can also mean Start, so require
            # our fresh ready log, verified registration and exact live child.
            if ($failure -or !$startupDetail -or !$env:HMB_BOOT_ENGINE) {exit 1}
            $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$owner AND Name='python.exe'" |
                Where-Object { $_.ExecutablePath -eq $env:HMB_BOOT_ENGINE -and $_.CommandLine -match '\s-m\s+griptape_nodes_app(?:\s|$)' })
            if ($children.Count -ne 1) {exit 1}
        }
        if ($window.Current.ProcessId -ne $owner -or $buttons[0].Current.Name -ne 'Try again') {exit 1}
        $retrySent=$true
        $buttons[0].GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    }
    Start-Sleep -Milliseconds 350
}
exit 1
"""
    try:
        env = {key: value for key, value in os.environ.items() if key != _MCP_TOKEN}
        env.update(HMB_BOOT_HWND=str(match[0]), HMB_BOOT_PID=str(match[1]),
                   HMB_BOOT_ENGINE=str(ready_engine) if ready_engine is not None else "")
        result = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command", query],
                                env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class _WindowsTray:
    """One notification-area icon owned by this GUI launcher, never by the engine."""
    def __init__(self, executable, login):
        import ctypes as c
        from ctypes import wintypes as w

        class Icon(c.Structure):
            _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT), ("uFlags", w.UINT),
                        ("uCallbackMessage", w.UINT), ("hIcon", w.HICON), ("szTip", w.WCHAR * 128),
                        ("dwState", w.DWORD), ("dwStateMask", w.DWORD), ("szInfo", w.WCHAR * 256),
                        ("uTimeout", w.UINT), ("szInfoTitle", w.WCHAR * 64), ("dwInfoFlags", w.DWORD),
                        ("guidItem", c.c_byte * 16), ("hBalloonIcon", w.HICON)]

        self.user = user = c.WinDLL("user32", use_last_error=True)
        self.shell = shell = c.WinDLL("shell32", use_last_error=True)
        proc = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        user.CreateWindowExW.restype = w.HWND
        user.SetWindowLongPtrW.argtypes = [w.HWND, c.c_int, c.c_void_p]
        user.SetWindowLongPtrW.restype = c.c_void_p
        user.CallWindowProcW.argtypes = [c.c_void_p, w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        user.CallWindowProcW.restype = c.c_ssize_t
        user.DestroyWindow.argtypes = [w.HWND]
        user.DestroyIcon.argtypes = [w.HICON]
        user.SetForegroundWindow.argtypes = [w.HWND]
        user.CreatePopupMenu.restype = w.HMENU
        user.AppendMenuW.argtypes = [w.HMENU, w.UINT, w.WPARAM, w.LPCWSTR]
        user.TrackPopupMenu.argtypes = [w.HMENU, w.UINT, c.c_int, c.c_int, c.c_int, w.HWND, c.c_void_p]
        user.DestroyMenu.argtypes = [w.HMENU]
        shell.Shell_NotifyIconW.argtypes = [w.DWORD, c.POINTER(Icon)]
        self.restart = user.RegisterWindowMessageW("TaskbarCreated")
        self.rejoin = False
        self.action = None
        self.callback = proc(self._message)
        self.item = item = Icon()
        item.cbSize = c.sizeof(item)
        item.uID, item.uCallbackMessage = 1, 0x8001
        # A non-activating, never shown top-level window also receives Explorer restarts.
        item.hWnd = user.CreateWindowExW(0x08000080, "STATIC", "HMB Griptape Tray", 0x80000000,
                                        0, 0, 0, 0, None, None, None, None)
        if not item.hWnd:
            raise c.WinError()
        try:
            self.previous = user.SetWindowLongPtrW(item.hWnd, -4, self.callback)
            small = w.HICON()
            if not self.previous or not shell.ExtractIconExW(str(executable), 0, None, c.byref(small), 1) or not small:
                raise OSError("Desktop tray icon unavailable")
            item.hIcon = small.value
            item.szTip = "HMB Griptape · 엔진 준비 중"
            if not self._register_icon(login=login):
                raise OSError("Windows notification area unavailable")
            if not login:
                self.notice("작업 환경을 준비하고 있습니다. 준비되면 편집기가 열립니다.")
        except Exception:
            self.close()
            raise

    def _register_icon(self, *, login=False):
        # Explorer can start after the login shortcut. Never hide Desktop
        # without an icon. A healthy shell completes on the very first call.
        for attempt in range(41 if login else 6):
            if attempt:
                sleep(.2)
            if self.notify(0):
                return True
        return False

    def notify(self, operation, flags=7):
        self.item.uFlags = flags  # NIF_MESSAGE | NIF_ICON | NIF_TIP
        return self.shell.Shell_NotifyIconW(operation, self.item)

    def notice(self, text):
        self.item.szInfoTitle = "HMB Griptape"
        self.item.szInfo = text
        self.item.dwInfoFlags = 1 | 0x10  # NIIF_INFO | NIIF_NOSOUND
        self.notify(1, 0x10)

    def _message(self, hwnd, message, wp, lp):
        import ctypes as c
        from ctypes import wintypes as w
        user = self.user
        if self.restart and message == self.restart:
            # TaskbarCreated also fires on DPI changes. Avoid blocking the
            # shell broadcast or trying to add a duplicate icon.
            self.rejoin = True
            return 0
        if message == self.item.uCallbackMessage and wp == self.item.uID:
            if lp in (0x202, 0x405):  # left button up / balloon click
                self.action = "open"
            elif lp == 0x205:
                point = w.POINT()
                menu = user.CreatePopupMenu()
                try:
                    user.GetCursorPos(c.byref(point))
                    user.AppendMenuW(menu, 0, 1, "Griptape 열기")
                    user.AppendMenuW(menu, 0, 2, "시작 상태 보기")
                    user.AppendMenuW(menu, 0x800, 0, None)
                    user.AppendMenuW(menu, 0, 3, "종료…")
                    user.SetForegroundWindow(hwnd)
                    selected = user.TrackPopupMenu(menu, 0x102, point.x, point.y, 0, hwnd, None)
                    self.action = {1: "open", 2: "expose", 3: "quit"}.get(selected)
                finally:
                    user.DestroyMenu(menu)
            return 0
        return user.CallWindowProcW(self.previous, hwnd, message, wp, lp)

    def pump(self, ms):
        import ctypes as c
        from ctypes import wintypes as w
        msg = w.MSG()
        self.user.MsgWaitForMultipleObjects(0, None, False, ms, 0x4ff)
        while self.user.PeekMessageW(c.byref(msg), None, 0, 0, 1):
            self.user.TranslateMessage(c.byref(msg))
            self.user.DispatchMessageW(c.byref(msg))
        action, self.action = self.action, None
        if self.rejoin:
            self.rejoin = False
            if not self.notify(1) and not self._register_icon() and action != "quit":
                return "no-tray"
        return action

    def close(self):
        self.notify(2)
        if self.item.hIcon:
            self.user.DestroyIcon(self.item.hIcon)
        if getattr(self, "previous", None):
            self.user.SetWindowLongPtrW(self.item.hWnd, -4, self.previous)
        self.user.DestroyWindow(self.item.hWnd)


class _LaunchPresentation:
    """Keep the native Desktop reachable while the editor is actually connecting."""
    def __init__(self, current, release, login):
        import threading
        self.current, self.release, self.login = current, release, login
        self.process = self.started_at = None
        self.verified = threading.Event()
        self.failed = threading.Event()
        self.initialized = threading.Event()
        self.available = False
        # Let the caller release the install/recovery locks as soon as startup
        # finishes. The tray owner lives only as long as its own Desktop.
        threading.Thread(target=self._run, name="HMB Desktop tray", daemon=False).start()
        if not self.initialized.wait(10 if login else 3):
            self.failed.set()
            self.available = False

    def _run(self):
        tray = match = None
        reveal_on_exit = False
        try:
            tray = _WindowsTray(self.current / DESKTOP_EXE, self.login)
            if self.failed.is_set():
                return
            self.available = True
            self.initialized.set()
            while self.process is None:
                if self.failed.wait(.02):
                    return
            reveal_on_exit = True
            pending = None
            while self.process.poll() is None:
                match = _desktop_window({self.current / DESKTOP_EXE}, self.process.pid)
                if match:
                    break
                pending = tray.pump(80) or pending
            if not match or not _session_window(match, "loading." + self.release, mark=True):
                return
            self._present(tray, match, pending)
            reveal_on_exit = False
        except (OSError, AttributeError, ValueError):
            # Shell unavailable, Explorer restarting, or an unsupported Desktop:
            # never leave a hidden window without a way to restore it.
            pass
        finally:
            self.initialized.set()
            if reveal_on_exit and self.process.poll() is None and match:
                _show_editor(match)
            if tray:
                tray.close()

    def _present(self, tray, match, action=None):
        import ctypes as c
        from ctypes import wintypes as w
        user = tray.user
        hwnd = w.HWND(match[0])
        requested = not self.login
        log = Path(os.environ["APPDATA"]) / "Griptape Nodes/logs/main.log"
        start = next_check = monotonic()
        verified_at = status = probe = None
        ready = False
        try:
            while self.process.poll() is None:
                owner = w.DWORD()
                user.GetWindowThreadProcessId(hwnd, c.byref(owner))
                if owner.value != match[1]:
                    return
                if self.failed.is_set() or action == "no-tray":
                    _show_editor(match)
                    return
                if action in ("quit", "expose"):
                    ready = True
                    _session_window(match, "loading." + self.release, clear=True)
                    tray.item.szTip = "HMB Griptape"
                    tray.notify(1)
                    _show_editor(match)
                    if action == "quit":
                        # Only from an explicit tray menu click. Desktop owns
                        # the unsaved-work prompt and graceful engine shutdown.
                        user.PostMessageW(hwnd, 0x0010, 0, 0)
                if ready:
                    if action == "open":
                        _show_editor(match)
                    action = tray.pump(750)
                    continue
                if action == "open" or _session_window(match, "open." + self.release):
                    requested = True
                    if action == "open":
                        tray.notice("엔진과 연결되면 열립니다. 시작 상태는 우클릭으로 볼 수 있습니다.")
                if user.IsWindowVisible(hwnd):
                    user.ShowWindowAsync(hwnd, 0)  # SW_HIDE, never minimize to the taskbar
                now = monotonic()
                if self.verified.is_set() and verified_at is None:
                    verified_at = now
                    next_check = now
                if now >= next_check:
                    hint = _startup_status(log, self.current, self.started_at)
                    # Rotation or a busy 512 KiB tail may remove our command.
                    # Never retain stale "starting" or "editor" across a gap.
                    # Wait for registration, then inspect this PID's window.
                    status = "untracked" if hint is None and status is not None else hint
                    next_check = now + (.2 if verified_at is not None else .75)
                decision = _startup_decision(status, now - start, None if verified_at is None else now - verified_at)
                if decision == "inspect":
                    if probe is None:
                        import threading
                        probe = []

                        def inspect():
                            if self.verified.is_set() and _startup_status(log, self.current, self.started_at) == "engine":
                                probe.append(_check_editor_connection(match, ready_engine=self.current / PYTHON))
                            else:
                                probe.append(_check_editor_connection(match))

                        threading.Thread(target=inspect, name="HMB editor check", daemon=True).start()
                    if probe:
                        decision = "ready" if probe[0] else "expose"
                if decision == "expose":
                    _show_editor(match)
                    return
                if decision == "ready":
                    ready = True
                    tray.item.szTip = "HMB Griptape · 준비 완료"
                    if not tray.notify(1):
                        _show_editor(match)
                        return
                    _session_window(match, "loading." + self.release, clear=True)
                    if requested or _session_window(match, "open." + self.release):
                        _show_editor(match)
                    _session_window(match, "open." + self.release, clear=True)
                action = tray.pump(80)
        finally:
            _session_window(match, "loading." + self.release, clear=True)
            _session_window(match, "open." + self.release, clear=True)


def _engine_running():
    """Catch a child engine that is still shutting down after the last window."""
    if os.name != "nt":
        return False
    import ctypes as c
    from ctypes import wintypes as w

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = w.HANDLE
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]
    pids = (w.DWORD * 8192)()
    used = w.DWORD()
    if not kernel.K32EnumProcesses(pids, c.sizeof(pids), c.byref(used)) or used.value >= c.sizeof(pids):
        raise RuntimeError("Cannot check for a running Griptape engine.")
    path = c.create_unicode_buffer(32768)
    for pid in pids[:used.value // c.sizeof(w.DWORD)]:
        if not pid or pid == os.getpid():
            continue
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            continue
        try:
            length = w.DWORD(len(path))
            if kernel.QueryFullProcessImageNameW(handle, 0, path, c.byref(length)):
                if path.value.lower().endswith((
                    r"\ai.griptape.nodes.desktop\current\resources\engine-bundle\python\python.exe",
                    r"\ai.griptape.nodes.desktop\current\resources\engine-bundle\python\pythonw.exe",
                )):
                    return True
        finally:
            kernel.CloseHandle(handle)
    return False


def _ensure_closed_hidden():
    # The signed-off helper inside a retained older host may predate
    # CREATE_NO_WINDOW. Keep its same process-level guard without opening cmd.
    tasks = subprocess.check_output([str(Path(os.environ["SystemRoot"]) / "System32/tasklist.exe"),
                                     "/fi", f"IMAGENAME eq {DESKTOP_EXE}", "/fo", "csv", "/nh"],
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=10)
    if f'"{DESKTOP_EXE}"'.encode("ascii") in tasks.lower() or _engine_running():
        raise RuntimeError("Save your work and close the running Griptape Desktop before starting HMB.")


def _official_link_command(vendor):
    """Keep the exact, already verified user association for this launch only."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _LINK_COMMAND, access=winreg.KEY_READ) as key:
        value, kind = winreg.QueryValueEx(key, "")
    if kind != winreg.REG_SZ or os.path.normcase(value) != os.path.normcase(f'"{vendor / DESKTOP_EXE}" "%1"'):
        raise ValueError("The gtn: handler changed before launch.")
    return value


_LINK_COMMAND = r"Software\Classes\gtn\shell\open\command"


def _restore_official_link(verify, vendor, retained, original):
    """Undo only Electron's own substitution of our retained stub for the official one.

    Do not create keys, change UserChoice, write machine settings or replace a
    third-party handler. The original command is kept only in this process.
    """
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _LINK_COMMAND, access=winreg.KEY_READ) as key:
        observed = winreg.QueryValueEx(key, "")
    if observed == (original, winreg.REG_SZ):
        return
    expected = f'"{retained / DESKTOP_EXE}" "%1"'
    if observed[1] != winreg.REG_SZ or os.path.normcase(observed[0]) != os.path.normcase(expected):
        raise ValueError("The gtn: handler changed independently. It has been preserved.")
    verify(retained)
    stub = vendor / DESKTOP_EXE
    if (not stub.is_file() or stub.resolve() != stub or
            os.path.normcase(original) != os.path.normcase(f'"{stub}" "%1"')):
        raise ValueError("The original Desktop protocol launcher is unavailable.")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _LINK_COMMAND,
                        access=winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        if winreg.QueryValueEx(key, "") != observed:
            raise ValueError("The gtn: handler changed during startup. It has been preserved.")
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, original)
    verify(vendor)


def launch_current(current, helper, editor_dist=None, *, local_updates=False, registration=None,
                   isolated=False, login=False, release=None):
    # Reuse the reviewed host helper's process and protocol checks. Velopack
    # requires the real executable inside its canonical current directory.
    checks = runpy.run_path(str(helper))
    settings = Path(os.environ["APPDATA"]) / "Griptape Nodes/settings.json"
    if settings.exists() and json.loads(settings.read_bytes()).get("localEnginePath"):
        raise ValueError("Desktop is configured for a custom engine. Use the existing Desktop shortcut.")
    if isolated:
        _ensure_closed_hidden()
        vendor = Path(os.environ["LOCALAPPDATA"]).absolute() / "ai.griptape.nodes.desktop"
        checks["verify_protocol"](vendor)
    else:
        checks["ensure_desktop_closed"]()
        checks["verify_protocol"](current.parent)
    if editor_dist is not None:
        try:
            if local_updates:
                # Velopack can replace the engine before the editor loads.
                # Never silently open production saves without the HMB UI.
                if checks["pending_desktop_updates"](current):
                    if isolated:
                        # A download arrived between verification and launch.
                        raise LibraryRegistrationError("Local 업데이트가 감지됐습니다. HMB를 다시 실행해 주세요.")
                    raise LocalDesktopReviewRequired("시작 시 자동 적용될 Desktop 업데이트가 있습니다.")
            else:
                checks["ensure_no_pending_desktop_update"](current)
        except (LocalDesktopReviewRequired, LibraryRegistrationError):
            raise
        except (OSError, ValueError, RuntimeError) as error:
            if isolated:
                raise ValueError("The retained HMB host has an unapproved pending update.") from error
            raise DesktopUpgradeRequired(str(error)) from error
    env = dict(os.environ)
    env.pop("HMB_TRAY_PREPARE_UNTIL", None)
    if isolated:
        env["PYTHONDONTWRITEBYTECODE"] = "1"
    if local_updates:
        env.pop("GTN_DESKTOP_DISABLE_UPDATES", None)
        env.pop("GRIPTAPE_NODES_EDITOR_DIST", None)
        if editor_dist is not None:
            env["GRIPTAPE_NODES_EDITOR_DIST"] = str(editor_dist)
    else:
        env["GTN_DESKTOP_DISABLE_UPDATES"] = "1"
        env["GRIPTAPE_NODES_EDITOR_DIST"] = str(editor_dist or (current / EDITOR).parent)
    # In Local, inherited working directories must stay outside the directory Velopack replaces.
    working_dir = current.parent if local_updates else current
    presentation = None

    def start_desktop():
        options = {}
        if isolated and os.name == "nt":
            # Electron forwards engine output. Keep it off the parent console
            # without hiding the editor window or suppressing the file log.
            options.update(creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if presentation and presentation.available:
                startup = subprocess.STARTUPINFO()
                startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startup.wShowWindow = 0  # SW_HIDE only after the notification icon is registered
                options["startupinfo"] = startup
                if login:
                    # Child-only, time-bounded hint. An engine restarted later
                    # by this Electron process should use normal lazy imports.
                    env["HMB_TRAY_PREPARE_UNTIL"] = str(monotonic() + 60)
        return subprocess.Popen([str(current / DESKTOP_EXE)], cwd=working_dir, env=env, **options)

    if registration is None:
        start_desktop()
        return 0
    library, manifest_sha, tools = registration
    link_command = None
    try:
        auth = {}
        try:
            with tools["ensure_hmb_registration"](library, manifest_sha, confirm=confirm_library_registration) as status:
                if status["status"] == "cancelled":
                    return 0
                use_auth = (local_updates or isolated) and desktop_version(current) in REVIEWED_LOCAL_DESKTOPS
                if use_auth:
                    token = _desktop_mcp_token(env, tools)
                if isolated:
                    link_command = _official_link_command(vendor)
                if isolated and release and os.name == "nt" and Path(sys.executable).name.lower() == "pythonw.exe":
                    presentation = _LaunchPresentation(current, release, login)
                started_at = datetime.now(timezone.utc)
                process = start_desktop()
                if presentation:
                    presentation.started_at = started_at
                    presentation.process = process
                if use_auth:
                    auth = dict(desktop=process, current=current, token=token)
        except (OSError, ValueError, RuntimeError) as error:
            raise LibraryRegistrationError(f"HMB 라이브러리 등록을 복구하지 못했습니다.\n{error}") from error
        if editor_dist is not None or local_updates:
            try:
                verify_running_hmb_library(library, env, started_at=started_at, **auth)
                if isolated and release and os.name == "nt":
                    match = _desktop_window({current / DESKTOP_EXE}, process.pid)
                    if match:
                        _session_window(match, release, mark=True)
                if presentation:
                    presentation.verified.set()
            except _DesktopClosedDuringStartup:
                print("HMB registration check cancelled. Desktop was closed during startup.")
        return 0
    finally:
        if presentation and not presentation.verified.is_set():
            presentation.failed.set()
        if link_command is not None:
            _restore_official_link(checks["verify_protocol"], vendor, current.parent, link_command)


def _shortcut_bytes(destination, home, gold, target, *, team=False, login=False):
    """Create a real GUI shortcut. Retain Start-HMB.cmd for command-line audits only."""
    if destination.resolve() != destination or not destination.parent.is_dir():
        raise ValueError("The HMB shortcut location is missing or redirected.")
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = r"""
$ErrorActionPreference='Stop'
$shell=New-Object -ComObject WScript.Shell
if (Test-Path -LiteralPath $env:HMB_DEST) {
    $old=$shell.CreateShortcut($env:HMB_DEST)
    if (($env:HMB_TEAM -eq '1' -or $old.TargetPath -ne $env:HMB_BATCH) -and
        !($old.Description -eq $env:HMB_LINK_DESCRIPTION -and
          $old.TargetPath.StartsWith($env:HMB_HOSTS,[StringComparison]::OrdinalIgnoreCase))) {
        throw 'The existing Windows shortcut does not belong to HMB.'
    }
}
$link=$shell.CreateShortcut($env:HMB_TEMP)
$link.TargetPath=$env:HMB_GUI
$link.Arguments='-I -B "'+$env:HMB_RUNNER+'"'
if ($env:HMB_LOGIN -eq '1') {
    $link.Arguments+=' --prepare-tray'
    $link.WindowStyle=1
}
$link.Description=$env:HMB_LINK_DESCRIPTION
$link.WorkingDirectory=$env:HMB_HOME
$link.IconLocation=$env:HMB_ICON+',0'
$link.Save()
$check=$shell.CreateShortcut($env:HMB_TEMP)
if ($check.TargetPath -ne $env:HMB_GUI -or $check.Arguments -ne $link.Arguments) {
    throw 'The HMB Desktop shortcut failed validation.'
}
"""
    with TemporaryDirectory(dir=destination.parent, prefix=".hmb-link-") as scratch:
        pending = Path(scratch) / SILENT
        env = dict(os.environ, HMB_DEST=str(destination), HMB_TEMP=str(pending), HMB_BATCH=str(home / STABLE),
                   HMB_LOGIN="1" if login else "0", HMB_TEAM="1" if team else "0", HMB_LINK_DESCRIPTION="HMB verified Team launcher" if team else "HMB verified Local launcher",
                   HMB_GUI=str(gold / GUI_PYTHON), HMB_RUNNER=str(target / RUNNER), HMB_HOME=str(home),
                   HMB_HOSTS=str(home / "hosts") + os.sep, HMB_ICON=str(gold / DESKTOP_EXE))
        subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", script], env=env,
                       check=True, timeout=20, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return pending.read_bytes()


def _legacy_local_shortcuts(home, programs):
    """Only migrate exact HMB-owned links. Never redirect the vendor or Team shortcut."""
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    check = r"""
$ErrorActionPreference='Stop'
$w=New-Object -ComObject WScript.Shell
$desktop=[Environment]::GetFolderPath('Desktop')
$taskbar=Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'
$legacy=Join-Path $env:LOCALAPPDATA 'HMB\GriptapeLocal\Start-GriptapeLocal.cmd'
$cmd=Join-Path $env:SystemRoot 'System32\cmd.exe'
$hosts=Join-Path $env:HMB_HOME 'hosts\'
$runner=Join-Path $env:HMB_HOME 'launchers\'
$allowed=@('/d /c ""'+(Join-Path $env:HMB_HOME 'Start-HMB.cmd')+'""')
if ((Test-Path -LiteralPath $legacy -PathType Leaf) -and
    (Get-Content -LiteralPath $legacy -TotalCount 1) -eq '@rem HMB legacy Windows shortcut points to the approved Local launcher') {
    $allowed+='/d /c ""'+$legacy+'""'
}
foreach ($folder in @($desktop,$env:HMB_PROGRAMS,$taskbar)) {
    if (!$folder) {continue}
    $file=Join-Path $folder 'Griptape Nodes.lnk'
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) {continue}
    $link=$w.CreateShortcut($file)
    if (($link.TargetPath -eq $cmd -and $allowed -contains $link.Arguments) -or
        ($link.Description -ceq 'HMB verified Local launcher' -and
         $link.TargetPath.StartsWith($hosts,[StringComparison]::OrdinalIgnoreCase) -and
         $link.Arguments.StartsWith('-I -B "'+$runner,[StringComparison]::OrdinalIgnoreCase))) {
        [Console]::WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($file)))
    }
}
"""
    import base64
    output = subprocess.check_output([str(shell), "-NoProfile", "-NonInteractive", "-Command", check],
                                     env=dict(os.environ, HMB_HOME=str(home), HMB_PROGRAMS=str(programs)),
                                     timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    return [Path(base64.b64decode(line, validate=True).decode()) for line in output.splitlines() if line]


def _publish_launchers(contents):
    """Validate all destinations before publishing. Restore only our own writes on failure."""
    previous = {}
    for path in contents:
        if path.resolve() != path or path.exists() and (not path.is_file() or path.stat().st_size > 1024 * 1024):
            raise ValueError("An HMB shortcut is not a regular file.")
        previous[path] = path.read_bytes() if path.exists() else None
        if path.suffix == ".cmd" and previous[path] is not None and not previous[path].startswith(MARKER):
            raise ValueError("The existing command is not owned by HMB.")

    def replace(path, data, expected):
        with NamedTemporaryFile(dir=path.parent, prefix=".select-", delete=False) as output:
            temporary = Path(output.name)
            output.write(data)
        try:
            if path.resolve() != path or (path.read_bytes() if path.exists() else None) != expected:
                raise ValueError("A shortcut changed during HMB enrollment.")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    published = []
    try:
        for path, data in contents.items():
            replace(path, data, previous[path])
            published.append(path)
    except BaseException:
        for path in reversed(published):
            if path.resolve() == path and path.is_file() and path.read_bytes() == contents[path]:
                if previous[path] is None:
                    path.unlink()
                else:
                    replace(path, previous[path], contents[path])
        raise


def _stage_private_launcher(launchers, selection, registration_helper):
    if launchers.resolve() != launchers:
        raise ValueError("The launcher directory is redirected.")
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
            if registration_helper is not None:
                (candidate / REGISTRATION_HELPER).write_bytes(registration_helper)
            try:
                candidate.rename(target)
            except FileExistsError:
                pass
    if target.resolve() != target or (target / RUNNER).read_bytes() != implementation or (target / SPEC).read_bytes() != encoded:
        raise ValueError("The selected private launcher differs from its receipt.")
    if registration_helper is not None:
        checked_registration_helper(target, selection["library_registration_sha256"])
    return target


def _team_runtime(selection):
    """Pin the approved checkout bytes without creating a Local installer receipt."""
    library = Path(selection["library"])
    team = selection["team"]
    if (library.resolve() != library or (library / RECEIPT).exists()
            or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", team["commit"])
            or not SHA256.fullmatch(team["source_manifest_sha256"])
            or not RELEASE_VERSION.fullmatch(team["release_version"])
            or int(team["release_version"].split(".")[-1]) % 2 != 1):
        raise ValueError("The approved Team Git installation is required.")
    files = inventory(team["runtime_files"])
    for name, (size, expected) in files.items():
        path = library / name
        if path.resolve() != path or path.stat().st_size != size or digest(path) != expected:
            raise ValueError(f"Team library changed. Verify and register the updated release: {name}")
    manifest = "griptape-nodes-library.json"
    if manifest not in files or json.loads((library / manifest).read_bytes())["metadata"]["library_version"] != team["release_version"]:
        raise ValueError("The Team library version differs from the approved profile.")
    return team


def _login_shortcut(programs, *, team, requested):
    channel, other = ("Team", "Local") if team else ("Local", "Team")
    startup = programs / "Startup"
    link = startup / f"HMB Griptape {channel}.lnk"
    if not requested and not link.exists():
        return None
    # Both channels use the same Desktop session. Never replace the other shortcut.
    if (startup / f"HMB Griptape {other}.lnk").exists():
        raise ValueError(f"HMB Griptape {other} is already registered for sign-in.")
    return link


def publish_team_launcher(library, team, previous, candidate, approved, *, login_start=False):
    """Use the two already verified Team profiles. Never replace Local shortcuts."""
    home = previous.parent.parent
    if (previous.parent != candidate.parent or previous == candidate
            or previous.parent.name != "hosts" or home.name != PRODUCT
            or home.resolve() != home):
        raise ValueError("The approved pair must use distinct retained HMB hosts.")
    helper = Path(__file__).with_name(REGISTRATION_HELPER).read_bytes()
    selection = {"library": str(library), "team": team, "gold": previous.name, "mode": "all",
                 "private_editor": True, "isolated": True,
                 "library_registration_sha256": sha256(helper).hexdigest()}
    _team_runtime(selection)

    def bind(gold):
        record = json.loads((gold / "hmb-host.json").read_bytes())
        binding = private_editor_binding(gold, record)
        _bind_isolated(gold, binding, team)
        return binding

    selection["canonical_host"] = bind(previous)
    selection["next_host"] = {"gold": candidate.name, "binding": bind(candidate),
                              "manifest_sha256": team["source_manifest_sha256"],
                              "desktop_evidence_sha256": approved["desktop_evidence_sha256"],
                              "preflight_sha256": approved["preflight_sha256"]}
    directory = _stage_private_launcher(home / "launchers", selection, helper)
    programs = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
    startup = _login_shortcut(programs, team=True, requested=login_start)
    paths = (home / "Start-HMB-Team.lnk", programs / "HMB Griptape Team.lnk")
    contents = {link: _shortcut_bytes(link, home, previous, directory, team=True) for link in paths}
    if startup is not None:
        contents[startup] = _shortcut_bytes(startup, home, previous, directory, team=True, login=True)
    _team_runtime(selection)
    _publish_launchers(contents)
    return paths[0]


def select(gold, library, archive=None, archive_sha256=None, *, all_versions=False, manifest=None,
           private_editor=False, local_updates=False, start_menu=False, next_gold=None, next_package=None,
           next_preflight=None, next_desktop_evidence=None, standard=None, login_start=False):
    from hmb_review_upstream import REVIEWED_DESKTOP_COMPONENTS, REVIEWED_DESKTOP_SHA256

    gold, library = gold.absolute(), library.absolute()
    if (not re.fullmatch(r"desktop-\d+\.\d+\.\d+-[0-9a-f]{8}-[0-9a-f]{8}", gold.name)
            or gold.resolve() != gold or gold.parent.name != "hosts"
            or gold.parent.parent.name != PRODUCT or library.resolve() != library):
        raise ValueError("The installation path is not a regular HMB installation.")
    if private_editor and not all_versions:
        raise ValueError("A private editor requires the all-versions Local launcher.")
    if local_updates and not (private_editor and all_versions):
        raise ValueError("Local updates require the verified private-editor launcher.")
    transition = (next_gold, next_package, next_preflight, next_desktop_evidence, standard)
    if any(transition) and (not all(transition) or not local_updates):
        raise ValueError("A protected next host requires the package, completed checks, Desktop evidence and Standard Library.")
    if login_start and not start_menu:
        raise ValueError("Local sign-in preparation requires the protected Local Start menu entry.")
    if start_menu and (not local_updates or os.name != "nt"):
        raise ValueError("The Windows Start menu shortcut requires a protected Local launcher.")
    if manifest is None:
        if archive is None or digest(archive) != archive_sha256:
            raise ValueError("Local release ZIP differs from the approved SHA-256.")
        with ZipFile(archive) as release:
            raw = release.read(MANIFEST)
    else:
        if archive is not None or archive_sha256 is not None or not all_versions:
            raise ValueError("Use a loose approved manifest with the all-versions Local launcher.")
        raw = manifest.read_bytes()
    record = json.loads((gold / "hmb-host.json").read_bytes())
    desktop = desktop_version(gold)
    if (desktop not in REVIEWED_DESKTOP_COMPONENTS or desktop != record.get("desktop")
            or not gold.name.startswith(f"desktop-{desktop}-")
            or record.get("package_sha256") != REVIEWED_DESKTOP_SHA256[desktop]
            or tuple(record.get(k) for k in ("sdk", "engine", "editor")) != REVIEWED_DESKTOP_COMPONENTS[desktop]):
        raise ValueError("Only reviewed Desktop hosts and their matching components may be selected.")
    for name in ("hmb_start_desktop.py", "resources\\engine-bundle\\python\\python.exe"):
        if digest(gold / name) != record["files"][name]:
            raise ValueError(f"Private Desktop launcher changed: {name}")
    selection = manifest_selection(raw, library)
    selection["gold"] = gold.name
    if archive_sha256 is not None:
        selection["stage_local_archive_sha256"] = archive_sha256
    receipt = read_receipt(library)
    check_manifest_install(selection, receipt)
    home = gold.parent.parent
    launchers = home / "launchers"
    stable = home / STABLE
    if stable.exists() and not stable.read_bytes().startswith(MARKER):
        raise ValueError("The existing Start-HMB.cmd is not owned by the HMB launcher.")
    if launchers.resolve() != launchers or stable.resolve() != stable:
        raise ValueError("The launcher path is redirected.")
    registration_helper = None
    if all_versions:
        if private_editor:
            binding = private_editor_binding(gold, record)
            if local_updates:
                _verify_baseline(gold, binding, receipt)
                binding["local_update_runtime"] = True
                _bind_isolated(gold, binding, receipt)
            else:
                verify_private_editor(binding, receipt, gold)
        else:
            binding = canonical_host_binding(gold, record)
            verify_current_desktop(binding, receipt)
        store_approval(home / APPROVALS, selection["source_manifest_sha256"], raw)
        selection = {"library": str(library), "gold": gold.name, "mode": "all", "canonical_host": binding}
        if private_editor:
            selection["private_editor"] = True
            registration_helper = Path(__file__).with_name(REGISTRATION_HELPER).read_bytes()
            selection["library_registration_sha256"] = sha256(registration_helper).hexdigest()
        if local_updates:
            selection["local_updates"] = True
            selection["isolated"] = True
            if next_gold:
                selection["next_host"] = _approved_transition(gold, library, receipt, *transition)
    target = _stage_private_launcher(launchers, selection, registration_helper)
    command = (
        f'"%~dp0hosts\\{gold.name}\\resources\\engine-bundle\\python\\python.exe" -I -B '
        f'"%~dp0launchers\\{target.name}\\{RUNNER}"'
    )
    batch = MARKER + f"@echo off\r\nsetlocal\r\n{command}\r\nif not errorlevel 1 exit /b 0\r\npause\r\nexit /b 1\r\n".encode("ascii")
    contents = {stable: batch}
    if local_updates:
        contents[home / RESET_UPDATE] = MARKER + (
            f"@echo off\r\nsetlocal\r\n{command} --reset-update-download\r\npause\r\n").encode("ascii")
        if os.name == "nt":
            contents[home / SILENT] = _shortcut_bytes(home / SILENT, home, gold, target)
            if start_menu:
                programs = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
                link = programs / "HMB Griptape Local.lnk"
                contents[link] = _shortcut_bytes(link, home, gold, target)
                startup = _login_shortcut(programs, team=False, requested=login_start)
                if startup is not None:
                    contents[startup] = _shortcut_bytes(startup, home, gold, target, login=True)
                for legacy in _legacy_local_shortcuts(home, programs):
                    contents[legacy] = contents[home / SILENT]
    _publish_launchers(contents)
    return stable


def launcher_identity(selection, implementation, baseline):
    label = "all" if selection.get("mode") == "all" else f"v{selection['release_version']}"
    return f"{label}-{sha256(implementation + baseline).hexdigest()[:16]}"


def _launcher_selection():
    selected = Path(__file__).resolve().parent
    baseline = (selected / SPEC).read_bytes()
    selection = json.loads(baseline)
    if selected.name != launcher_identity(selection, Path(__file__).read_bytes(), baseline):
        raise ValueError("The selected launcher's release record changed.")
    return selected, selection


def reviewed_selection():
    selected, selection = _launcher_selection()
    if selection.get("mode") == "all":
        library = Path(selection["library"])
        try:
            if "team" in selection:
                receipt = _team_runtime(selection)
                version = receipt["release_version"]
            else:
                receipt = read_receipt(library)
                version = check_all_library(library, selected.parents[1] / APPROVALS, receipt)
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise LibraryRegistrationError(f"승인된 HMB 설치 파일을 확인하지 못했습니다. 검증된 설치본을 확인하세요.\n{error}") from error
    else:
        check_library(selection)
        version = selection["release_version"]
    gold = selected.parents[1] / "hosts" / selection["gold"]
    interpreter = gold / "resources/engine-bundle/python/python.exe"
    if interpreter.resolve() != Path(sys.executable).resolve():
        gui = gold / GUI_PYTHON
        if (selection.get("isolated") is not True or gui.resolve() != gui
                or gui != Path(sys.executable).resolve()
                or digest(gui) != selection["canonical_host"].get("gui_python_sha256")):
            raise ValueError("The selected Desktop Python changed.")
    return version, selection, gold, interpreter, receipt if selection.get("mode") == "all" else None


def approved_helper(binding, gold, interpreter):
    helper = gold / "hmb_start_desktop.py"
    if (helper.resolve() != helper or digest(helper) != binding["helper_sha256"]
            or interpreter.resolve() != interpreter or digest(interpreter) != binding["files"][f"current/{PYTHON}"]):
        raise ValueError("The selected HMB launch helper or interpreter changed.")
    return helper


def checked_registration_helper(directory, expected):
    helper = directory / REGISTRATION_HELPER
    if helper.resolve() != helper or not helper.is_file() or digest(helper) != expected:
        raise LibraryRegistrationError("승인된 HMB 라이브러리 복구 도구를 확인하지 못했습니다.")
    return helper


def approved_registration(selection, receipt):
    expected = selection.get("library_registration_sha256")
    if expected is None:
        return None
    library = Path(selection["library"])
    manifest_sha = inventory(receipt["runtime_files"])["griptape-nodes-library.json"][1]
    helper = checked_registration_helper(Path(__file__).resolve().parent, expected)
    return library, manifest_sha, runpy.run_path(str(helper))


def recover_selected_desktop():
    _, selection, gold, interpreter, receipt = reviewed_selection()
    binding = selection["canonical_host"]
    if not selection.get("private_editor") or not binding.get("recovery_files"):
        raise ValueError("No verified Griptape recovery source is installed.")
    helper = approved_helper(binding, gold, interpreter)
    checks = runpy.run_path(str(helper))
    current = Path(os.environ["LOCALAPPDATA"]).absolute() / "ai.griptape.nodes.desktop/current"
    checks["ensure_desktop_closed"]()
    checks["verify_protocol"](current.parent)
    pending = checks["pending_desktop_updates"](current, approved_version=binding["desktop_version"])
    recovery = binding["recovery_files"]
    for name, expected in recovery.items():
        path = gold / name
        if path.resolve() != path or digest(path) != expected:
            raise ValueError(f"The approved Griptape recovery file changed: {name}")
    expected_core = {**binding["vendor_files"], **recovery, helper.name: binding["helper_sha256"]}
    action = runpy.run_path(str(gold / "hmb_desktop_recovery.py"))["recover_desktop"]
    result = action(gold, current, pending, expected_core)
    verify_private_editor(binding, receipt, gold)
    checks["ensure_no_pending_desktop_update"](current)
    print(json.dumps(result, ensure_ascii=True))


def _login_start():
    """Yield to the official installer's per-library transaction on sign-in."""
    import ctypes as c
    from ctypes import wintypes as w

    _, selection = _launcher_selection()
    if not _can_prepare_tray(selection):
        raise ValueError("Sign-in preparation requires a protected HMB launcher.")
    key = sha256(selection["library"].lower().encode("utf-8")).hexdigest().upper()
    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = w.HANDLE
    kernel.CloseHandle.argtypes = kernel.ReleaseMutex.argtypes = [w.HANDLE]
    handle = kernel.CreateMutexW(None, True, r"Local\HMB_GP_Production.Install." + key)
    already_owned = c.get_last_error() == 183  # ERROR_ALREADY_EXISTS
    if not handle:
        raise c.WinError()
    try:
        if already_owned:
            return 0
        try:
            _ensure_closed_hidden()
        except RuntimeError:
            # Windows restored an application or an update is still exiting.
            return 0
        return run_selected(login=True)
    finally:
        if not already_owned:
            kernel.ReleaseMutex(handle)
        kernel.CloseHandle(handle)


def run_selected(*, verify_only=False, login=False, restart=False):
    version, selection, gold, interpreter, receipt = reviewed_selection()
    if login and (not _can_prepare_tray(selection) or verify_only):
        raise ValueError("Sign-in preparation requires a protected HMB launcher.")
    if selection.get("mode") == "all":
        binding = selection["canonical_host"]
        helper = approved_helper(binding, gold, interpreter)
        local_updates = _local_updates(selection)
        registration = approved_registration(selection, receipt)
        if selection.get("isolated"):
            if not verify_only:
                if not restart and _resume_editor(selection, gold, receipt, login=login):
                    return 0
                _ensure_closed_hidden()
                # A second invocation must not mistake a live first-launch
                # marker for a crash and start the previous environment.
                guard = gold / "hmb_desktop_recovery.py"
                if guard.resolve() != guard or digest(guard) != binding["recovery_files"][guard.name]:
                    raise ValueError("The protected launcher lock helper changed.")
                with runpy.run_path(str(guard))["_exclusive_recovery"](gold.parent.parent):
                    _ensure_closed_hidden()
                    return _run_protected(selection, gold, receipt, registration, verify_only=False, login=login)
            _run_protected(selection, gold, receipt, registration, verify_only=True)
        else:
            try:
                if selection.get("private_editor"):
                    current, editor_dist = verify_private_editor(binding, receipt, gold)
                else:
                    current, editor_dist = verify_current_desktop(binding, receipt), None
            except DesktopUpgradeRequired as error:
                if not local_updates:
                    raise
                try:
                    current = verify_updated_local_stock(binding)
                except (BadZipFile, OSError, ValueError, KeyError) as stock_error:
                    raise LocalDesktopReviewRequired(f"{error}\n{stock_error}") from stock_error
                raise LocalDesktopReviewRequired(
                    f"Desktop {desktop_version(current)}의 공식 편집기만 확인되었습니다. "
                    "해당 버전용 HMB 편집기 등록이 필요합니다."
                ) from error
            if not verify_only:
                return launch_current(current, helper, editor_dist, local_updates=local_updates, registration=registration)
        if registration is not None:
            library, manifest_sha, tools = registration
            try:
                status = tools["get_hmb_registration_status"](library, manifest_sha)
            except (OSError, ValueError, RuntimeError) as error:
                raise LibraryRegistrationError(str(error)) from error
            print(f"HMB library registration: {status['status']}.")
    if verify_only:
        channel = "Team" if "team" in selection else "Local"
        print(f"Verified HMB {channel} {version}, launcher mode {selection.get('mode', 'pinned')}.")
        return 0
    return subprocess.run([str(interpreter), "-I", "-B", str(gold / "hmb_start_desktop.py")], check=False).returncode


def run_interactive(*, verify_only=False):
    try:
        return run_selected(verify_only=verify_only)
    except LibraryRegistrationError as error:
        if verify_only:
            raise
        notify_library_registration_error(str(error))
        return 1
    except LocalDesktopReviewRequired as error:
        if verify_only:
            raise
        if notify_local_desktop_review(str(error)) is not True:
            return 0
    except DesktopUpgradeRequired as error:
        if verify_only:
            raise
        if not notify_desktop_upgrade(str(error)):
            return 0
    try:
        recover_selected_desktop()
        return run_selected()
    except LibraryRegistrationError as error:
        notify_library_registration_error(str(error))
        return 1
    except (KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
        notify_repair_failure(str(error))
        raise


if __name__ == "__main__":
    if Path(__file__).name == RUNNER:
        parser = argparse.ArgumentParser(description=__doc__)
        actions = parser.add_mutually_exclusive_group()
        actions.add_argument("--verify-only", action="store_true")
        actions.add_argument("--prepare-tray", action="store_true")
        actions.add_argument("--restart-after-quit", action="store_true")
        actions.add_argument("--restore-approved", action="store_true")
        actions.add_argument("--reset-update-download", action="store_true")
        args = parser.parse_args()
        try:
            if args.prepare_tray:
                sys.exit(_login_start())
            if args.restart_after_quit:
                sys.exit(run_selected(restart=True))
            if args.reset_update_download:
                print(json.dumps(reset_local_update_downloads(), ensure_ascii=False))
                sys.exit(0)
            if args.restore_approved:
                recover_selected_desktop()
            sys.exit(run_interactive(verify_only=args.verify_only))
        except (KeyError, OSError, RuntimeError, TypeError, ValueError, subprocess.SubprocessError) as error:
            if Path(sys.executable).name.lower() == "pythonw.exe" and not args.verify_only:
                notify_library_registration_error(f"HMB 시작 전 설치 및 실행 상태를 확인하세요.\n{error}")
            sys.exit(f"HMB was not started. {error}\nVerify the approved HMB Local installation.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--archive-sha256")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--all-versions", action="store_true")
    parser.add_argument("--private-editor", action="store_true")
    parser.add_argument("--local-updates", action="store_true")
    parser.add_argument("--start-menu", action="store_true", help="Update the owned HMB Griptape Local GUI shortcut")
    parser.add_argument("--login-start", action="store_true", help="Prepare Local in the Windows notification area at sign-in")
    parser.add_argument("--next-gold", type=Path, help="Reviewed newer HMB host for the next launch")
    parser.add_argument("--next-package", type=Path)
    parser.add_argument("--next-preflight", type=Path)
    parser.add_argument("--next-desktop-evidence", type=Path)
    parser.add_argument("--standard", type=Path)
    print(select(**vars(parser.parse_args())))
