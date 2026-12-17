"""Apply reviewed Team Git and Windows Desktop updates under the machine hold."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import file_digest, sha256
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory, mkdtemp
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile

import hmb_desktop_recovery as recovery
import hmb_team_git_offer as git_offer
from hmb_griptape_update_preflight import inspect_candidate, standard_identity
from hmb_library_registration import ensure_hmb_registration
from hmb_team_desktop_compatibility import CHANNEL, PACKAGE_ID, VERSION, load_team_compatibility
from package_runtime_release import CANONICAL_CRLF_SOURCE_FILES, CANONICAL_LF_SOURCE_FILES, canonical_release_source_data
import prepare_hmb_local_host as host
from restore_rodong_local_editor import restore as restore_editor


AUDIT_URL = "https://api.github.com/repos/Honggooni/HMB_GP_Production/actions/workflows/release-audit.yml/runs"
STABLE_URL = "https://downloads.griptapenodes.com/stable/"
MAX_DESKTOP_PACKAGE_BYTES = 2 * 1024 * 1024 * 1024
DESKTOP_EXIT_WAIT_SECONDS = 15 * 60


def _require_machine_hold(program_data: Path) -> None:
    policy = program_data / "GriptapeNodes/policy.json"
    info = recovery._path_info(policy, missing=True)
    try:
        settings = (json.loads(policy.read_text(encoding="utf-8"), object_pairs_hook=recovery._unique_pairs)
                    if info is not None and info.st_size <= 1024 * 1024 else None)
    except (UnicodeError, ValueError) as error:
        raise ValueError("The administrator Griptape policy is not valid UTF-8 JSON. Reapply the Team hold.") from error
    if not isinstance(settings, dict) or settings.get("disableUpdates") is not True:
        raise ValueError("Apply the administrator Griptape Desktop update hold before using Team managed update.")


def _profile_at(current: Path, profiles: dict, *, require_overlay: bool = False) -> dict:
    metadata = current / "sq.version"
    recovery._path_info(metadata)
    version = recovery._stock_version(metadata)
    profile = next((item for item in profiles.values() if item["desktop_version"] == version), None)
    if profile is None or recovery._digest(metadata) != profile["desktop_metadata_sha256"]:
        raise ValueError("The current Windows Desktop is outside the Local-approved Team pair.")
    for name, expected in profile["application_sha256"].items():
        target = current / name
        recovery._path_info(target)
        if recovery._digest(target) != expected:
            raise ValueError(f"The installed Desktop differs from the approved Team profile: {name}")
    actual = inspect_candidate(current)
    keys = ("sdk", "sdk_source_sha256", "engine", "editor", "editor_fixture_sha256")
    if (any(actual[key] != profile[key] for key in keys)
            or actual["compiled_overlay_sha256"] != profile["overlay_sha256"]):
        raise ValueError("The installed SDK and Editor differ from the approved Team profile.")
    if require_overlay and actual.get("editor_overlay") is not True:
        raise ValueError("The approved HMB Editor overlay is not active on disk.")
    return profile


def _git_command(library: Path, *args: str) -> list[str]:
    return ["git", "-C", str(library), "-c", f"core.hooksPath={os.devnull}",
            "-c", "protocol.allow=never", "-c", "submodule.recurse=false", "-c", "maintenance.auto=false", *args]


def _git(library: Path, *args: str) -> bytes:
    return subprocess.check_output(_git_command(library, *args), env=_git_environment())


def _git_environment() -> dict[str, str]:
    return {name: value for name, value in os.environ.items() if not name.upper().startswith("GIT_")}


def _clean_git_head(library: Path) -> str:
    checkout = Path(os.fsdecode(_git(library, "rev-parse", "--show-toplevel").rstrip())).resolve(strict=True)
    if checkout != library or _git(library, "status", "--porcelain", "--untracked-files=no").strip():
        raise ValueError("Team update requires the installed Git checkout with no tracked edits.")
    for ref in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply", "rebase-merge"):
        location = Path(os.fsdecode(_git(library, "rev-parse", "--git-path", ref).rstrip()))
        if (library / location).exists():
            raise ValueError("Finish the Git operation in the Team library before updating.")
    return _git(library, "rev-parse", "HEAD").decode("ascii").strip()


def _runtime_inventory(path: Path, release: dict) -> dict:
    if recovery._path_info(path).st_size > 1024 * 1024:
        raise ValueError("Team release manifest exceeds the approved size limit.")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != release["team_manifest_sha256"]:
        raise ValueError("The Team release manifest differs from the Local approval.")
    manifest = json.loads(raw, object_pairs_hook=recovery._unique_pairs)
    if (manifest.get("schema") != "hmb-release-closure" or manifest.get("version") != 1
            or manifest.get("library") != "HMB_GP_Production"
            or manifest.get("release_version") != release["team_version"]
            or manifest.get("runtime_fingerprint_sha256") != release["team_runtime_fingerprint_sha256"]):
        raise ValueError("The Team release identity differs from the Local approval.")
    rows = [dict(path=row["path"], bytes=row["bytes"], sha256=row["sha256"])
            for row in manifest["files"] if row.get("install") is True]
    rows.sort(key=lambda row: row["path"])
    identity = sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    inventory = {}
    for row in rows:
        name = row["path"]
        recovery._member(name)
        if (type(row["bytes"]) is not int or not 0 <= row["bytes"] <= 512 * 1024 * 1024
                or not recovery.SHA256.fullmatch(row["sha256"]) or name.casefold() in inventory):
            raise ValueError(f"Invalid Team runtime record: {name}")
        inventory[name.casefold()] = row
    if (len(rows) != manifest["install_file_count"] or identity != release["team_runtime_fingerprint_sha256"]
            or "griptape-nodes-library.json" not in inventory):
        raise ValueError("The Team runtime inventory differs from the Local approval.")
    return {row["path"]: row for row in rows}


def _verify_runtime_file(name: str, stream, row: dict) -> None:
    member = PurePosixPath(name)
    expected_size = row["bytes"]
    if member in CANONICAL_CRLF_SOURCE_FILES or member in CANONICAL_LF_SOURCE_FILES:
        data = canonical_release_source_data(member, stream.read(2 * expected_size + 1))
        size, digest = len(data), sha256(data).hexdigest()
    else:
        size, digest = None, file_digest(stream, "sha256").hexdigest()
    if ((size is not None and size != expected_size) or digest != row["sha256"] or stream.read(1)):
        raise ValueError(f"Team runtime content differs from the Local approval: {name}")


def _restore_registration(library: Path, manifest_record: dict):
    name = manifest_record["path"]
    manifest = library / name
    recovery._path_info(manifest)
    # Git's Windows checkout can use CRLF while the release hashes canonical LF.
    # Pin the exact on-disk bytes only after this same read matches the approval.
    with manifest.open("rb") as stream:
        raw = stream.read(2 * manifest_record["bytes"] + 1)
    _verify_runtime_file(name, BytesIO(raw), manifest_record)
    return ensure_hmb_registration(library, sha256(raw).hexdigest())


def _verify_git_runtime(library: Path, commit: str, inventory: dict) -> None:
    if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", commit):
        raise ValueError("Team approval must identify an exact Git commit.")
    seen = set()
    with subprocess.Popen(_git_command(library, "archive", "--format=tar", commit, "--", *inventory),
                          env=_git_environment(), stdout=subprocess.PIPE) as proc:
        try:
            with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
                for member in archive:
                    if member.isdir():
                        continue
                    if not member.isfile() or member.name not in inventory or member.name in seen:
                        raise ValueError(f"Unexpected file in the approved Team commit: {member.name}")
                    with archive.extractfile(member) as stream:
                        _verify_runtime_file(member.name, stream, inventory[member.name])
                    seen.add(member.name)
            # Git tar can leave zero padding after the logical archive end.
            proc.stdout.read()
        except BaseException:
            proc.stdout.close()
            raise
        if proc.wait() or seen != set(inventory):
            raise ValueError("The approved Team commit is absent or incomplete in the local Git objects.")


def _verify_installed_runtime(library: Path, inventory: dict) -> None:
    for name, row in inventory.items():
        path = library / name
        recovery._path_info(path)
        with path.open("rb") as file:
            _verify_runtime_file(name, file, row)


@contextmanager
def _switch_hmb(library: Path, old: str, commit: str, inventory: dict):
    if _clean_git_head(library) != old:
        raise ValueError("The Team checkout changed while the update was being staged.")
    switched = False
    try:
        if old != commit:
            _git(library, "merge", "--ff-only", "--no-overwrite-ignore", "--no-autostash", commit)
            switched = True
        if _clean_git_head(library) != commit:
            raise ValueError("Git did not select the approved Team commit.")
        _verify_installed_runtime(library, inventory)
        yield
    except BaseException:
        if switched:
            if _clean_git_head(library) != commit:
                raise RuntimeError(f"Team checkout changed during update. Original commit is {old}.")
            _git(library, "reset", "--keep", old)
            if _clean_git_head(library) != old:
                raise RuntimeError(f"Team checkout rollback did not return to {old}.")
        raise


@contextmanager
def _hold_pending(current: Path, pending: tuple[Path, ...], backup: Path):
    if host.pending_desktop_updates(current) != pending:
        raise ValueError("The cached Desktop updates changed during staging.")
    moved = []
    try:
        for package in pending:
            recovery._path_info(package)
            destination = backup / package.name
            package.rename(destination)
            moved.append((package, destination))
        if host.pending_desktop_updates(current):
            raise ValueError("A new Desktop update appeared during the managed Team update.")
        yield
    except BaseException:
        for package, destination in reversed(moved):
            destination.rename(package)
        raise


def quarantine_pending_desktop(current: Path, program_data: Path) -> dict:
    """Keep a previously downloaded update from applying before the Team's first held launch."""
    _require_machine_hold(program_data)
    with recovery._exclusive_recovery(current.parent):
        host.ensure_desktop_closed()
        _require_machine_hold(program_data)
        pending = host.pending_desktop_updates(current)
        proof = {"status": "team_desktop_hold_ready", "held_packages": [item.name for item in pending]}
        if not pending:
            return proof
        backup = Path(mkdtemp(prefix=".hmb-team-update-hold-", dir=current.parent))
        with _hold_pending(current, pending, backup):
            proof["backup"] = str(backup)
            recovery._receipt(backup / "receipt.json", proof, proof["status"])
        return proof


def _stage_official_package(package: Path, gold: Path, target: dict) -> dict[str, str]:
    """Prepare the pinned official package using the existing stock recovery format."""
    with package.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != target["desktop_package_sha256"]:
            raise ValueError("The supplied official package differs from the exact Local-released Desktop.")
        source.seek(0)
        with ZipFile(source) as archive:
            names = set()
            for info in archive.infolist():
                member = PurePosixPath(info.filename)
                if member.parts[:2] != ("lib", "app") or info.is_dir():
                    continue
                relative = info.filename.removeprefix("lib/app/")
                if relative.casefold() in recovery.EXCLUDED:
                    continue
                recovery._member(relative)
                if relative.casefold() in names:
                    raise ValueError("The approved Desktop archive contains a repeated Windows path.")
                names.add(relative.casefold())
                destination = gold / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as data, destination.open("xb") as output:
                    shutil.copyfileobj(data, output)
    if _profile_at(gold, {"target": target}) != target:
        raise ValueError("The staged official Desktop differs from the Local approval.")
    expected = host.stage_stock_recovery(gold, (gold / recovery.STOCK_TARGET).read_bytes())
    shutil.copyfile(host.__file__, gold / recovery.HELPER)
    expected[recovery.HELPER] = recovery._digest(gold / recovery.HELPER)
    return {**expected, **{f"current/{name}": digest for name, digest in target["application_sha256"].items()}}


def apply(approval: dict, manifest: Path, library: Path, current: Path, program_data: Path, standard: Path,
          *, desktop_package: Path | None = None, repair_registration: bool = False,
          require_installed_team: bool = False) -> dict:
    if repair_registration and desktop_package is not None:
        raise ValueError("Registration repair cannot change the installed Desktop package.")
    release = approval["release"]
    profiles = approval["profiles"]
    target = profiles["candidate_latest"]
    if target["desktop_version"] != approval["max_team_desktop_version"]:
        raise ValueError("The target Desktop is not the exact Local-released Team upper bound.")
    recovery._path_info(library, directory=True)
    recovery._path_info(current, directory=True)
    if (library.name != "HMB_GP_Production" or library.is_relative_to(current.parent)
            or library.anchor.startswith("\\\\")):
        raise ValueError("Use the installed HMB Team library checkout outside the Desktop installation.")
    if current != Path(os.environ["LOCALAPPDATA"]).absolute() / recovery.VENDOR / "current":
        raise ValueError("Use the canonical Windows Desktop installation.")
    metadata = current / "sq.version"
    recovery._path_info(metadata)
    installed_version = recovery._stock_version(metadata)
    version_numbers = lambda version: tuple(map(int, version.split(".")))
    if version_numbers(installed_version) > version_numbers(target["desktop_version"]):
        return {"status": "compatibility_review_needed", "desktop": installed_version,
                "max_team_desktop_version": target["desktop_version"], "team_version": release["team_version"]}
    _require_machine_hold(program_data)
    host.ensure_desktop_closed()
    recovery._path_info(standard, directory=True)
    if standard_identity(standard) != approval["standard"]:
        raise ValueError("The installed Standard library differs from the Local-approved Team pair.")
    before = _profile_at(current, profiles)
    commit = release["team_commit"]
    inventory = _runtime_inventory(manifest, release)
    manifest_record = inventory["griptape-nodes-library.json"]
    if repair_registration:
        with recovery._exclusive_recovery(current.parent):
            host.ensure_desktop_closed()
            _require_machine_hold(program_data)
            if _profile_at(current, profiles) != before or standard_identity(standard) != approval["standard"]:
                raise ValueError("Desktop or Standard changed while Team registration repair was being staged.")
            _verify_installed_runtime(library, inventory)
            with _restore_registration(library, manifest_record) as registration:
                return {"status": "hmb_registration_checked", "hmb_registration": registration,
                        "desktop": installed_version, "max_team_desktop_version": target["desktop_version"],
                        "team_version": release["team_version"], "approved_git_commit": commit}
    old = _clean_git_head(library)
    if require_installed_team and old != commit:
        raise ValueError("The installed HMB Team commit changed while awaiting the Desktop upgrade.")
    _git(library, "merge-base", "--is-ancestor", old, commit)
    _verify_git_runtime(library, commit, inventory)
    change_desktop = desktop_package is not None and before != target
    if desktop_package is not None:
        recovery._path_info(desktop_package)
        if not change_desktop and recovery._digest(desktop_package) != target["desktop_package_sha256"]:
            raise ValueError("The supplied official package differs from the exact Local-released Desktop.")
    if change_desktop and Path(sys.executable).resolve().is_relative_to(current):
        raise ValueError("Run the managed update from Python outside the Desktop tree being replaced.")
    proof = {"schema": "hmb-team-managed-update-receipt/v1", "team_version": release["team_version"],
             "local_version": release["local_version"], "team_manifest_sha256": release["team_manifest_sha256"],
             "local_manifest_sha256": release["local_manifest_sha256"],
             "team_runtime_fingerprint_sha256": release["team_runtime_fingerprint_sha256"],
             "original_git_commit": old, "approved_git_commit": commit, "previous_desktop": before["desktop_version"],
             "desktop": target["desktop_version"] if change_desktop else before["desktop_version"],
             "max_team_desktop_version": target["desktop_version"]}
    if not change_desktop:
        with recovery._exclusive_recovery(current.parent):
            host.ensure_desktop_closed()
            _require_machine_hold(program_data)
            if _profile_at(current, profiles) != before:
                raise ValueError("Desktop changed while the Team update was being staged.")
            pending = host.pending_desktop_updates(current)
            backup = Path(mkdtemp(prefix=".hmb-team-update-", dir=current.parent))
            record = {**proof, "held_packages": [item.name for item in pending], "backup": str(backup)}
            with (_hold_pending(current, pending, backup),
                  _switch_hmb(library, old, commit, inventory),
                  _restore_registration(library, manifest_record) as registration):
                if host.pending_desktop_updates(current):
                    raise ValueError("A cached Desktop update appeared before Team verification.")
                record["hmb_registration"] = registration
                recovery._receipt(backup / "receipt.json", record, "hmb_updated")
            return {**record, "status": "hmb_updated"}

    def confirm_source():
        _require_machine_hold(program_data)
        if _profile_at(current, profiles) != before:
            raise ValueError("Desktop changed while the Team update was being staged.")

    @contextmanager
    def finish_pair(desktop_receipt: dict):
        _require_machine_hold(program_data)
        if _profile_at(current, profiles) != target:
            raise ValueError("The active official Desktop differs from the Local approval.")
        with (_switch_hmb(library, old, commit, inventory),
              _restore_registration(library, manifest_record) as registration):
            # Keep the recovery inventory stock. Activate the same reviewed
            # entry as Git Override only in the newly switched Desktop while
            # it is closed, within Desktop, Git and registration rollback.
            host.ensure_desktop_closed()
            restore_editor((current / recovery.STOCK_TARGET).parent)
            host.ensure_desktop_closed()
            if _profile_at(current, profiles, require_overlay=True) != target:
                raise ValueError("The Desktop changed during HMB Editor activation.")
            _require_machine_hold(program_data)
            if host.pending_desktop_updates(current):
                raise ValueError("A cached Desktop update appeared before Team verification.")
            proof["editor_overlay_sha256"] = target["overlay_sha256"]
            proof["hmb_registration"] = registration
            desktop_receipt["team_pair"] = proof
            yield

    pending = host.pending_desktop_updates(current, approved_version=target["desktop_version"])
    staging = current.parent.parent / "HMB_GP_Production/team-stage"
    recovery._path_info(staging, directory=True, missing=True)
    staging.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=staging, prefix="official-desktop-") as temporary:
        gold = Path(temporary)
        expected = _stage_official_package(desktop_package, gold, target)
        result = recovery.recover_desktop(gold, current, pending, expected, before_switch=confirm_source,
                                          after_switch=finish_pair)
    return {**proof, "status": "desktop_and_hmb_updated", "desktop_recovery": result}


def _require_passed_audit(commit: str) -> None:
    query = urlencode({"branch": "main", "event": "push", "head_sha": commit,
                      "status": "success", "per_page": 1})
    request = Request(f"{AUDIT_URL}?{query}", headers={"Accept": "application/vnd.github+json",
                                                      "User-Agent": "HMB-Team-Desktop-Update"})
    with urlopen(request, timeout=20) as response:
        raw = response.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError("The Team release audit response exceeds its size limit.")
    payload = json.loads(raw)
    runs = payload.get("workflow_runs") if isinstance(payload, dict) else None
    if not isinstance(runs, list) or not any(
            isinstance(run, dict) and (run.get("head_sha"), run.get("head_branch"), run.get("event"),
                                      run.get("status"), run.get("conclusion")) ==
            (commit, "main", "push", "completed", "success") for run in runs):
        raise ValueError("The installed HMB Team commit has not passed its main release audit.")


def _download_approved_desktop(target: dict, directory: Path) -> Path:
    version = target["desktop_version"]
    if not VERSION.fullmatch(version):
        raise ValueError("The reviewed Stable Desktop version is invalid.")
    package = directory / f"{PACKAGE_ID}-{version}-{CHANNEL}-full.nupkg"
    checksum = sha256()
    received = 0
    with urlopen(STABLE_URL + package.name, timeout=60) as response, package.open("xb") as output:
        while chunk := response.read(4 * 1024 * 1024):
            received += len(chunk)
            if received > MAX_DESKTOP_PACKAGE_BYTES:
                raise ValueError("The Desktop download exceeds its size limit.")
            checksum.update(chunk)
            output.write(chunk)
    if checksum.hexdigest() != target["desktop_package_sha256"]:
        raise ValueError("The official Desktop download does not match the approved package SHA-256.")
    return package


def _confirm_desktop_upgrade(team_version: str, desktop_version: str, *, download: bool, after_git: bool = False) -> bool:
    from ctypes import windll

    action = "다운로드하고 설치할까요?" if download else "설치할까요?"
    quit_notice = ("\n\n예를 선택한 뒤 작업을 저장하고 15분 안에 Desktop에서 Quit해 주세요. "
                   "정상 종료를 확인하면 설치를 시작합니다." if after_git else "")
    return windll.user32.MessageBoxW(None,
        f"HMB Team v{team_version} 설치와 배포 검사를 확인했습니다.\n\n"
        f"승인된 공식 Griptape Desktop {desktop_version}을 {action}{quit_notice}",
        "HMB · Griptape 업데이트", 0x00010124) == 6  # Yes/No, default No and foreground.


def _wait_for_open_desktop(current: Path) -> None:
    """Wait for this user's existing Desktop to quit, without closing it or polling."""
    try:
        host.ensure_desktop_closed()
        return
    except RuntimeError:
        pass
    if Path(sys.executable).resolve().is_relative_to(current):
        raise ValueError("Start the Team update from Python outside the running Desktop.")
    print("작업을 저장하고 Griptape Desktop에서 Quit하면 Team 업데이트 검사를 계속합니다. "
          "15분이 지나면 이번 대기를 종료합니다.", file=sys.stderr, flush=True)
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = """
$ErrorActionPreference = 'Stop'
$deadline = [Diagnostics.Stopwatch]::StartNew()
$session = [Diagnostics.Process]::GetCurrentProcess().SessionId
$expected = $env:HMB_TEAM_WAIT_EXECUTABLE
$name = [IO.Path]::GetFileNameWithoutExtension($expected)
foreach ($desktop in [Diagnostics.Process]::GetProcessesByName($name)) {
    try {
        if ($desktop.SessionId -ne $session -or $desktop.HasExited) { continue }
        if ($desktop.MainModule.FileName -ine $expected) { exit 2 }
        $remaining = [int]([int]$env:HMB_TEAM_WAIT_MILLISECONDS - $deadline.ElapsedMilliseconds)
        if ($remaining -le 0 -or -not $desktop.WaitForExit($remaining)) { exit 3 }
    } catch [System.InvalidOperationException] {
        if (-not $desktop.HasExited) { throw }
    } finally { $desktop.Dispose() }
}
"""
    result = subprocess.run(
        [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
        env={**os.environ, "HMB_TEAM_WAIT_EXECUTABLE": str(current / recovery.EXECUTABLE),
             "HMB_TEAM_WAIT_MILLISECONDS": str(DESKTOP_EXIT_WAIT_SECONDS * 1000)},
        stdin=subprocess.DEVNULL, timeout=DESKTOP_EXIT_WAIT_SECONDS + 15,
    )
    if result.returncode == 3:
        raise TimeoutError("Griptape Desktop is still open. The Team update wait expired.")
    if result.returncode:
        raise RuntimeError("The running Desktop did not match the current user's approved installation.")
    # A different instance or session may have started during the wait.
    host.ensure_desktop_closed()


def offer_desktop_upgrade(approval: dict, manifest: Path, library: Path, current: Path,
                          program_data: Path, standard: Path, *, desktop_package: Path | None = None,
                          git_offer_receipt: Path | None = None, check_enrollment=None) -> dict:
    """Offer only the reviewed Desktop for an already installed and audited Team release."""
    _require_machine_hold(program_data)
    if git_offer_receipt is None:
        host.ensure_desktop_closed()
    release = approval["release"]
    profiles = approval["profiles"]
    target = profiles["candidate_latest"]
    commit = release["team_commit"]
    if _clean_git_head(library) != commit:
        raise ValueError(f"Install HMB Team v{release['team_version']} at the approved commit first.")
    _verify_installed_runtime(library, _runtime_inventory(manifest, release))
    if standard_identity(standard) != approval["standard"]:
        raise ValueError("The installed Standard library differs from the Local-approved Team pair.")
    before = _profile_at(current, profiles)
    version = target["desktop_version"]
    if before == target:
        return {"status": "desktop_already_current", "desktop": version}
    if Path(sys.executable).resolve().is_relative_to(current):
        raise ValueError("Run the managed update from Python outside the Desktop tree being replaced.")
    _require_passed_audit(commit)
    prompt_options = {"download": desktop_package is None}
    if git_offer_receipt is not None:
        check_enrollment()
        with git_offer_receipt.open("x", encoding="utf-8") as receipt:
            json.dump({"team_commit": commit, "desktop": version}, receipt)
        prompt_options["after_git"] = True
    if not _confirm_desktop_upgrade(release["team_version"], version, **prompt_options):
        return {"status": "desktop_upgrade_declined", "desktop": before["desktop_version"]}
    try:
        if git_offer_receipt is not None:
            _wait_for_open_desktop(current)
            check_enrollment()
            _require_machine_hold(program_data)
            if _clean_git_head(library) != commit:
                raise ValueError("The installed HMB Team commit changed while awaiting normal Quit.")
        if desktop_package is not None:
            return apply(approval, manifest, library, current, program_data, standard,
                         desktop_package=desktop_package, require_installed_team=True)
        with TemporaryDirectory(prefix="hmb-team-desktop-download-") as temporary:
            package = _download_approved_desktop(target, Path(temporary))
            if check_enrollment is not None:
                check_enrollment()
            return apply(approval, manifest, library, current, program_data, standard,
                         desktop_package=package, require_installed_team=True)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        if git_offer_receipt is not None:
            _report_git_offer_error(error)
        raise


def _report_git_offer_error(error: Exception) -> None:
    from ctypes import windll

    message = ("15분 동안 Desktop 종료를 확인하지 못해 이번 설치 대기를 끝냈습니다."
               if isinstance(error, TimeoutError) else
               f"승인된 Desktop 업데이트를 마치지 못했습니다.\n{error}")
    windll.user32.MessageBoxW(None, message, "HMB · Griptape 업데이트", 0x00010030)


def _report_git_offer_ready(result: dict) -> None:
    from ctypes import windll

    message = (f"Griptape Desktop {result['desktop']}와 HMB Team v{result['team_version']}을 준비했습니다.\n"
               "이제 Griptape Desktop을 다시 실행하세요.")
    windll.user32.MessageBoxW(None, message, "HMB · Griptape 업데이트 완료", 0x00010040)


def offer_after_git_update(library: Path, current: Path) -> dict:
    enrollment = git_offer.machine_enrollment()
    if enrollment is None:
        return {"status": "team_not_enrolled"}
    python, pin, program_data = enrollment
    if Path(sys.executable).resolve() != python:
        raise ValueError("Use the external interpreter provisioned by the Team administrator.")
    approval_file, manifest = git_offer.enrollment_files(program_data, pin)
    _require_machine_hold(program_data)
    info = recovery._path_info(approval_file)
    if info.st_size > 1024 * 1024:
        raise ValueError("The Team approval exceeds its size limit.")
    approval = load_team_compatibility(approval_file, pin)
    release = approval["release"]
    version = approval["max_team_desktop_version"]
    receipts = Path(os.environ["LOCALAPPDATA"]) / "HMB_GP_Production/team-desktop-offers"
    receipts.mkdir(parents=True, exist_ok=True)
    recovery._path_info(receipts, directory=True)
    receipt = receipts / f"{release['team_commit']}-{version}.json"

    def check_enrollment():
        if (git_offer.machine_enrollment() != enrollment
                or load_team_compatibility(approval_file, pin) != approval):
            raise ValueError("The administrator's Team approval changed. Check the current release.")

    # Separate from the Desktop installation lock. The OS releases this lock if
    # the child exits. A per-release receipt also suppresses subsequent offers.
    with recovery._exclusive_recovery(receipts):
        if recovery._path_info(receipt, missing=True) is not None:
            return {"status": "desktop_already_offered", "desktop": version}
        return offer_desktop_upgrade(approval, manifest, library, current, program_data,
                                     library.with_name("griptape-nodes-library-standard"),
                                     git_offer_receipt=receipt, check_enrollment=check_enrollment)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--approval-sha256")
    parser.add_argument("--team-manifest", type=Path)
    parser.add_argument("--library", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--standard", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--after-git-update", action="store_true",
                      help="Use the administrator's enrollment after the native HMB Git Update success event.")
    mode.add_argument("--desktop-package", type=Path,
                      help="Offer the approved Desktop with an existing copy of the exact official package.")
    mode.add_argument("--repair-registration", action="store_true",
                      help="Restore a missing startup entry for an already-approved HMB installation.")
    mode.add_argument("--quarantine-pending-desktop", action="store_true",
                      help="Preserve pre-existing pending Desktop updates outside the startup cache.")
    mode.add_argument("--offer-desktop-upgrade", action="store_true",
                      help="Offer the approved Desktop only after confirming the installed Team release and main audit.")
    mode.add_argument("--offer-after-hmb-update", action="store_true",
                      help="Apply the approved HMB update and then offer the approved Desktop (default).")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("The managed Team updater supports Windows only.")
    current = Path(os.environ["LOCALAPPDATA"]).absolute() / recovery.VENDOR / "current"
    if args.after_git_update:
        log_dir = current.parents[1] / "HMB_GP_Production/team-desktop-offers"
        log_dir.mkdir(parents=True, exist_ok=True)
        recovery._path_info(log_dir, directory=True)
        log_file = log_dir / "managed-update.log"
        recovery._path_info(log_file, missing=True)
        with log_file.open("a", encoding="utf-8") as log:
            stamp = datetime.now(timezone.utc).isoformat()
            try:
                result = offer_after_git_update(args.library.absolute(), current)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                print(json.dumps({"at": stamp, "status": "desktop_offer_unavailable", "reason": str(error)},
                                 ensure_ascii=False), file=log)
                raise
            print(json.dumps({"at": stamp, **result}, ensure_ascii=False), file=log)
        if result["status"] == "desktop_and_hmb_updated":
            _report_git_offer_ready(result)
        return
    program_data = Path(os.environ["ProgramData"]).absolute()
    if args.quarantine_pending_desktop:
        print(json.dumps(quarantine_pending_desktop(current, program_data), ensure_ascii=False, indent=2))
        return
    if not (args.approval and args.approval_sha256 and args.team_manifest):
        parser.error("--approval, --approval-sha256 and --team-manifest are required for Team release operations.")
    approval = load_team_compatibility(args.approval.absolute(), args.approval_sha256)
    library = args.library.absolute()
    standard = args.standard.absolute() if args.standard else library.with_name("griptape-nodes-library-standard")
    paths = (args.team_manifest.absolute(), library, current, program_data, standard)
    if not args.repair_registration:
        _require_machine_hold(program_data)
        _runtime_inventory(paths[0], approval["release"])
        _wait_for_open_desktop(current)
    if args.offer_desktop_upgrade or args.desktop_package:
        result = offer_desktop_upgrade(approval, *paths,
                                       desktop_package=args.desktop_package.absolute() if args.desktop_package else None)
    else:
        result = apply(approval, *paths, repair_registration=args.repair_registration)
        if result["status"] == "hmb_updated":
            try:
                result["desktop_offer"] = offer_desktop_upgrade(approval, *paths)
            except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
                print(json.dumps({**result, "desktop_offer": {"status": "desktop_upgrade_unavailable",
                                                               "reason": str(error)}}, ensure_ascii=False, indent=2))
                raise SystemExit(1) from error
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["status"] == "compatibility_review_needed":
        from ctypes import windll

        current_version = result["desktop"]
        approved_version = result["max_team_desktop_version"]
        windll.user32.MessageBoxW(None,
            f"현재 Griptape {current_version}의 HMB 호환성 검증이 필요합니다.\n\n"
            f"팀에서 검증한 Griptape 버전은 {approved_version}입니다. 현재 Desktop과 HMB 설치를 유지합니다.\n"
            "Local에서 이 조합을 검증하고 승인한 뒤 HMB를 갱신해 주세요.",
            "HMB · Griptape 호환성 검토 필요", 0x00010040)


if __name__ == "__main__":
    main()
