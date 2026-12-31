"""Update HMB on a reviewed Windows Desktop or install an explicitly supplied Desktop package."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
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
from hmb_griptape_update_preflight import inspect_candidate, standard_identity
from hmb_library_registration import ensure_hmb_registration
from hmb_team_desktop_compatibility import load_team_compatibility
from package_runtime_release import CANONICAL_CRLF_SOURCE_FILES, CANONICAL_LF_SOURCE_FILES, canonical_release_source_data
import prepare_hmb_local_host as host
from restore_rodong_local_editor import atomic_write, restore as restore_editor


AUDIT_URL = "https://api.github.com/repos/Honggooni/HMB_GP_Production/actions/workflows/release-audit.yml/runs"


def _profile_at(current: Path, profiles: dict, *, require_overlay: bool = False) -> tuple[dict, bool]:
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
    return profile, actual.get("editor_overlay") is True


def _git_command(library: Path, *args: str) -> list[str]:
    return ["git", "-C", str(library), "-c", f"core.hooksPath={os.devnull}",
            "-c", "protocol.allow=never", "-c", "submodule.recurse=false", "-c", "maintenance.auto=false", *args]


def _git(library: Path, *args: str) -> bytes:
    return subprocess.check_output(_git_command(library, *args), env=_git_environment(),
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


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
                          env=_git_environment(), stdout=subprocess.PIPE,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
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
def _ensure_editor(current: Path, profile: dict, active: bool, backup: Path):
    """Recover a stock Editor in-place, keeping its original files through receipt commit."""
    entry = current / recovery.STOCK_TARGET
    asset = entry.parent / "assets" / f"index-hmb-rodong-{profile['overlay_sha256'][:16]}.js"
    snapshots = {}
    if not active:
        host.ensure_desktop_closed()
        for path in (entry, asset):
            original = None
            if recovery._path_info(path, missing=path == asset) is not None:
                original = backup / path.name
                shutil.copyfile(path, original)
            snapshots[path] = original
    try:
        if not active:
            restore_editor(entry.parent)
        host.ensure_desktop_closed()
        _profile_at(current, {"installed": profile}, require_overlay=True)
        yield
    except BaseException:
        # restore_editor writes the asset before switching the entry. Undo
        # both, including a failed final receipt, without replacing Desktop.
        for path, original in snapshots.items():
            exists = recovery._path_info(path, missing=True) is not None
            if original is None:
                if exists and recovery._digest(path) == profile["overlay_sha256"]:
                    path.unlink()
            elif not exists or recovery._digest(path) != recovery._digest(original):
                atomic_write(path, original.read_bytes())
        raise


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
    if _profile_at(gold, {"target": target})[0] != target:
        raise ValueError("The staged official Desktop differs from the Local approval.")
    expected = host.stage_stock_recovery(gold, (gold / recovery.STOCK_TARGET).read_bytes())
    shutil.copyfile(host.__file__, gold / recovery.HELPER)
    expected[recovery.HELPER] = recovery._digest(gold / recovery.HELPER)
    return {**expected, **{f"current/{name}": digest for name, digest in target["application_sha256"].items()}}


def apply(approval: dict, manifest: Path, library: Path, current: Path, standard: Path,
          *, desktop_package: Path | None = None, repair_registration: bool = False) -> dict:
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
    host.ensure_desktop_closed()
    recovery._path_info(standard, directory=True)
    if standard_identity(standard) != approval["standard"]:
        raise ValueError("The installed Standard library differs from the Local-approved Team pair.")
    before, _ = _profile_at(current, profiles)
    commit = release["team_commit"]
    inventory = _runtime_inventory(manifest, release)
    manifest_record = inventory["griptape-nodes-library.json"]
    if repair_registration:
        with recovery._exclusive_recovery(current.parent):
            host.ensure_desktop_closed()
            if _profile_at(current, profiles)[0] != before or standard_identity(standard) != approval["standard"]:
                raise ValueError("Desktop or Standard changed while Team registration repair was being staged.")
            _verify_installed_runtime(library, inventory)
            with _restore_registration(library, manifest_record) as registration:
                return {"status": "hmb_registration_checked", "hmb_registration": registration,
                        "desktop": installed_version, "max_team_desktop_version": target["desktop_version"],
                        "team_version": release["team_version"], "approved_git_commit": commit}
    old = _clean_git_head(library)
    _git(library, "merge-base", "--is-ancestor", old, commit)
    _verify_git_runtime(library, commit, inventory)
    change_desktop = desktop_package is not None and before != target
    if desktop_package is not None:
        recovery._path_info(desktop_package)
        if recovery._digest(desktop_package) != target["desktop_package_sha256"]:
            raise ValueError("The supplied official package differs from the exact Local-released Desktop.")
    if change_desktop:
        if Path(sys.executable).resolve().is_relative_to(current):
            raise ValueError("Run the managed update from Python outside the Desktop tree being replaced.")
        _require_passed_audit(commit)
        if not _confirm_desktop_upgrade(release["team_version"], target["desktop_version"]):
            return {"status": "desktop_upgrade_declined", "desktop": installed_version}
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
            installed, overlay_active = _profile_at(current, profiles)
            if installed != before or standard_identity(standard) != approval["standard"]:
                raise ValueError("Desktop or Standard changed while the Team update was being staged.")
            backup = Path(mkdtemp(prefix=".hmb-team-update-", dir=current.parent))
            record = {**proof, "backup": str(backup), "editor_overlay_sha256": installed["overlay_sha256"]}
            with (_switch_hmb(library, old, commit, inventory),
                  _restore_registration(library, manifest_record) as registration,
                  _ensure_editor(current, installed, overlay_active, backup)):
                record["hmb_registration"] = registration
                recovery._receipt(backup / "receipt.json", record, "hmb_updated")
            return {**record, "status": "hmb_updated"}

    def confirm_source():
        if _profile_at(current, profiles)[0] != before or standard_identity(standard) != approval["standard"]:
            raise ValueError("Desktop or Standard changed while the Team update was being staged.")

    @contextmanager
    def finish_pair(desktop_receipt: dict):
        if _profile_at(current, profiles)[0] != target:
            raise ValueError("The active official Desktop differs from the Local approval.")
        with (_switch_hmb(library, old, commit, inventory),
              _restore_registration(library, manifest_record) as registration):
            # Keep the recovery inventory stock. Activate the same reviewed
            # entry as Git Override only in the newly switched Desktop while
            # it is closed, within Desktop, Git and registration rollback.
            host.ensure_desktop_closed()
            restore_editor((current / recovery.STOCK_TARGET).parent)
            host.ensure_desktop_closed()
            if _profile_at(current, profiles, require_overlay=True)[0] != target:
                raise ValueError("The Desktop changed during HMB Editor activation.")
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
        raise ValueError("The approved HMB Team commit has not passed its main release audit.")


def _confirm_desktop_upgrade(team_version: str, desktop_version: str) -> bool:
    from ctypes import windll

    return windll.user32.MessageBoxW(None,
        f"HMB Team v{team_version} 배포 검사를 확인했습니다.\n\n"
        f"지정한 공식 Griptape Desktop {desktop_version} 패키지와 HMB를 설치할까요?",
        "HMB · Griptape 업데이트", 0x00010124) == 6  # Yes/No, default No and foreground.


def protect_team_checkout(approval, manifest, library, standard, packages, *, login_start=False):
    """Opt in to retained runtimes after the approved Team checkout is in place."""
    from set_hmb_local_launcher import publish_team_launcher

    if len(packages) != 2 or library.name != "HMB_GP_Production" or library.resolve() != library:
        raise ValueError("Specify the installed Team checkout and its two reviewed packages.")
    release = approval["release"]
    commit = release["team_commit"]
    if _clean_git_head(library) != commit:
        raise ValueError("Update the Team checkout to the approved commit before registration.")
    files = _runtime_inventory(manifest, release)
    _verify_git_runtime(library, commit, files)
    if standard_identity(standard) != approval["standard"]:
        raise ValueError("The current Standard Library is outside the approved Team pair.")
    profiles = [approval["profiles"][name] for name in ("previous_stable", "candidate_latest")]
    for package, profile in zip(packages, profiles, strict=True):
        recovery._path_info(package)
        if recovery._digest(package) != profile["desktop_package_sha256"]:
            raise ValueError("The supplied packages must match both approved Team Desktop profiles.")
    _require_passed_audit(commit)
    home = Path(os.environ["LOCALAPPDATA"]).absolute() / "HMB_GP_Production"
    if home.resolve() != home or (home / "hosts").resolve() != home / "hosts":
        raise ValueError("The Team host path is redirected.")
    hosts = []
    for package, profile in zip(packages, profiles, strict=True):
        gold = host.prepare(package, home / "hosts")
        record = json.loads((gold / "hmb-host.json").read_bytes())
        if (record["desktop"] != profile["desktop_version"]
                or record["package_sha256"] != profile["desktop_package_sha256"]
                or record["overlay_sha256"] != profile["overlay_sha256"]
                or recovery._digest(gold / "sq.version") != profile["desktop_metadata_sha256"]
                or any(recovery._digest(gold / name) != expected
                       for name, expected in profile["application_sha256"].items())):
            raise ValueError("The prepared Desktop differs from the approved Team profile.")
        hosts.append(gold)
    # Git may translate newlines. Validate against the canonical approval and
    # bind these exact validated bytes for subsequent offline starts.
    rows = []
    for name, row in files.items():
        path = library / name
        recovery._path_info(path)
        with path.open("rb") as stream:
            _verify_runtime_file(name, stream, row)
            stream.seek(0)
            content = stream.read()
        rows.append({"path": name, "bytes": len(content), "sha256": sha256(content).hexdigest()})
    team = {"commit": commit, "release_version": release["team_version"], "runtime_files": rows,
            "source_manifest_sha256": release["team_manifest_sha256"]}
    if _clean_git_head(library) != commit or standard_identity(standard) != approval["standard"]:
        raise ValueError("The Team or Standard library changed during preparation.")
    link = publish_team_launcher(library, team, *hosts, profiles[1], login_start=login_start)
    return {"status": "team_launcher_ready", "shortcut": str(link), "approved_git_commit": commit,
            "team_version": release["team_version"], "next_desktop": profiles[1]["desktop_version"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approval", type=Path, required=True)
    parser.add_argument("--approval-sha256", required=True)
    parser.add_argument("--team-manifest", type=Path, required=True)
    parser.add_argument("--library", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--standard", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--protect-packages", nargs=2, type=Path, metavar=("PREVIOUS", "CANDIDATE"),
                      help="Register an independent Team launcher using both approved local packages.")
    mode.add_argument("--desktop-package", type=Path,
                      help="Install an approved official Desktop package with user confirmation.")
    mode.add_argument("--repair-registration", action="store_true",
                      help="Restore a missing startup entry for an already-approved HMB installation.")
    parser.add_argument("--login-start", action="store_true",
                        help="Prepare Team in the Windows notification area at sign-in with --protect-packages.")
    args = parser.parse_args()
    if args.login_start and not args.protect_packages:
        parser.error("--login-start requires --protect-packages")
    if os.name != "nt":
        parser.error("The managed Team updater supports Windows only.")
    current = Path(os.environ["LOCALAPPDATA"]).absolute() / recovery.VENDOR / "current"
    approval = load_team_compatibility(args.approval.absolute(), args.approval_sha256)
    library = args.library.absolute()
    standard = args.standard.absolute() if args.standard else library.with_name("griptape-nodes-library-standard")
    if args.protect_packages:
        result = protect_team_checkout(approval, args.team_manifest.absolute(), library, standard,
                                       [path.absolute() for path in args.protect_packages], login_start=args.login_start)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    result = apply(approval, args.team_manifest.absolute(), library, current, standard,
                   desktop_package=args.desktop_package.absolute() if args.desktop_package else None,
                   repair_registration=args.repair_registration)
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
