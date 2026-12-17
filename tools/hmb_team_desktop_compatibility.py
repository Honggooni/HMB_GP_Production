"""Approve the exact same HMB release on the two reviewed Windows Stable hosts."""
from __future__ import annotations

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from zipfile import BadZipFile, ZipFile

from hmb_griptape_update_preflight import (
    BROWSER_CHECKS, CHECKS, PYTHON_ROOT, REVIEWED_HOSTS, SOURCE_TREE_IGNORED_DIRECTORIES, SOURCE_TREE_SUFFIXES,
    WORKFLOW_SCOPED_BROWSER_CHECKS,
    WORKFLOW_SCOPED_CHECKS, WORKFLOW_SCOPED_EDITOR_VERSIONS, desktop_distribution, desktop_evidence_scope,
    inspect_candidate, product_digest, runtime_source_digest, source_inventory_digest, standard_identity,
    validate_desktop_evidence,
)
from hmb_review_upstream import REVIEWED_DESKTOP_COMPONENTS
from package_runtime_release import RELEASE_MANIFEST_PATH, SOURCE_FILES, make_release_records, validate_sources
from verify_source_release import source_pair, verify_local_install

SCHEMA = "hmb-team-desktop-compatibility/v1"
CHANNEL = "win-x64-stable"
PACKAGE_ID = "ai.griptape.nodes.desktop"
ROLES = ("previous_stable", "candidate_latest")
CORE = {"griptape-nodes-desktop.exe", "resources/app.asar", (PYTHON_ROOT / "python.exe").as_posix()}
SHA256 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def _version(value) -> tuple[int, int, int]:
    if not isinstance(value, str) or VERSION.fullmatch(value) is None:
        raise ValueError("An explicit Stable desktop or HMB version is required.")
    return tuple(map(int, value.split(".")))


def _digest(value) -> str:
    if not isinstance(value, str) or SHA256.fullmatch(value) is None:
        raise ValueError("An exact lowercase SHA-256 is required.")
    return value


def _digest_map(value, expected_keys) -> None:
    if not isinstance(value, dict) or value.keys() != expected_keys:
        raise ValueError("Approved desktop file inventory differs.")
    for digest in value.values():
        _digest(digest)


def load_team_compatibility(path: Path, expected_sha256: str) -> dict:
    """Read an administrator-pinned approval. A self-declared digest is not approval."""
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != _digest(expected_sha256):
        raise ValueError("Team compatibility approval differs from the administrator's pin.")
    return _validate_approval(json.loads(raw))


def _validate_approval(data) -> dict:
    if not isinstance(data, dict) or data.get("schema") != SCHEMA or data.get("channel") != CHANNEL:
        raise ValueError("Unrecognized Team desktop compatibility approval.")
    release, profiles, standard = (data.get(key) for key in ("release", "profiles", "standard"))
    if not isinstance(release, dict) or not isinstance(profiles, dict) or profiles.keys() != set(ROLES):
        raise ValueError("Approval requires both previous Stable and candidate desktop profiles.")
    if not isinstance(standard, dict) or standard.keys() != {"manifest_sha256", "source_sha256", "version"}:
        raise ValueError("Approval requires the exact tested Standard Library.")
    if not isinstance(standard["version"], str) or not standard["version"]:
        raise ValueError("Approval requires the exact tested Standard Library version.")
    for key in ("manifest_sha256", "source_sha256"):
        _digest(standard[key])
    if not isinstance(release.get("team_commit"), str) or COMMIT.fullmatch(release["team_commit"]) is None:
        raise ValueError("Approval requires an exact Team Git commit.")
    team = _version(release.get("team_version"))
    local = _version(release.get("local_version"))
    if team[2] % 2 != 1 or local != (team[0], team[1], team[2] + 1):
        raise ValueError("Approval requires the adjacent Team and Local versions.")
    for key in ("team_manifest_sha256", "team_runtime_fingerprint_sha256", "local_manifest_sha256",
                "local_runtime_fingerprint_sha256", "runtime_source_sha256"):
        _digest(release.get(key))
    for profile in profiles.values():
        if not isinstance(profile, dict):
            raise ValueError("Unrecognized approved Desktop profile.")
        _version(profile.get("desktop_version"))
        for key in ("sdk", "engine", "editor"):
            _version(profile.get(key))
        reviewed = REVIEWED_HOSTS.get((profile["sdk"], profile["editor"]))
        if (REVIEWED_DESKTOP_COMPONENTS.get(profile["desktop_version"]) !=
                (profile["sdk"], profile["engine"], profile["editor"])
                or reviewed is None or profile.get("editor_fixture_sha256") != reviewed[1]):
            raise ValueError("Approved Desktop SDK, engine, or Editor differs from reviewed bytes.")
        _digest_map(profile.get("application_sha256"), CORE)
        for key in ("desktop_metadata_sha256", "desktop_package_sha256", "overlay_sha256", "sdk_source_sha256",
                    "preflight_sha256", "desktop_evidence_sha256"):
            _digest(profile.get(key))
    previous, candidate = (profiles[role] for role in ROLES)
    if (_version(previous["desktop_version"]) >= _version(candidate["desktop_version"])
            or data.get("max_team_desktop_version") != candidate["desktop_version"]
            or previous["desktop_package_sha256"] == candidate["desktop_package_sha256"]
            or previous["preflight_sha256"] == candidate["preflight_sha256"]
            or previous["desktop_evidence_sha256"] == candidate["desktop_evidence_sha256"]):
        raise ValueError("The two approvals must cover distinct Stable profiles within the Local desktop cap.")
    return data


def stable_pair(feed: dict, previous: str, candidate: str) -> tuple[tuple[str, str], tuple[str, str]]:
    if _version(previous) >= _version(candidate):
        raise ValueError("The approved Local target must be newer than the explicit Team desktop baseline.")
    if not isinstance(feed, dict) or not isinstance(feed.get("Assets"), list):
        raise ValueError("Unrecognized Windows Stable package feed.")
    selected = {previous, candidate}
    if selected != REVIEWED_DESKTOP_COMPONENTS.keys():
        raise ValueError("Select the two supported Windows Stable Desktop versions.")
    packages = {}
    for package in feed["Assets"]:
        if not isinstance(package, dict):
            raise ValueError("Invalid Windows Stable package record.")
        version = package.get("Version")
        if (not isinstance(version, str) or VERSION.fullmatch(version) is None
                or version not in selected
                or package.get("Type") != "Full" or package.get("PackageId") != PACKAGE_ID
                or package.get("FileName") != f"{PACKAGE_ID}-{version}-{CHANNEL}-full.nupkg"):
            continue
        digest = _digest(str(package.get("SHA256", "")).lower())
        if packages.setdefault(version, digest) != digest:
            raise ValueError("Windows Stable lists conflicting packages for one Desktop version.")
    if packages.keys() != selected:
        raise ValueError("Windows Stable feed must contain both selected Desktop versions.")
    return (previous, packages[previous]), (candidate, packages[candidate])


def _verify_package(archive: Path, profile: dict) -> None:
    with archive.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != profile["desktop_package_sha256"]:
            raise ValueError("Desktop package bytes differ from the reviewed official Stable feed.")
        stream.seek(0)
        with ZipFile(stream) as package:
            editor = (PYTHON_ROOT / "Lib/site-packages/griptape_nodes_editor_dist/editor/assets").as_posix()
            sdk_prefix = f"lib/app/{PYTHON_ROOT.as_posix()}/Lib/site-packages/griptape_nodes/"
            expected = {**profile["application_sha256"], "sq.version": profile["desktop_metadata_sha256"]}
            expected.update({f"{editor}/{name}": digest for name, digest in profile["editor_fixture_sha256"].items()})
            indexed: dict[str, list] = {f"lib/app/{name}": [] for name in expected}
            sdk_inventory = []
            sdk_names = set()
            for item in package.infolist():
                if item.is_dir():
                    continue
                if item.filename in indexed:
                    indexed[item.filename].append(item)
                if item.filename.startswith(sdk_prefix):
                    relative = item.filename.removeprefix(sdk_prefix)
                    member = PurePosixPath(relative)
                    if (member.suffix not in SOURCE_TREE_SUFFIXES
                            or SOURCE_TREE_IGNORED_DIRECTORIES.intersection(member.parts[:-1])):
                        continue
                    key = relative.casefold()
                    if (member.is_absolute() or member.as_posix() != relative or ".." in member.parts
                            or "\\" in relative or ":" in relative or key in sdk_names):
                        raise ValueError(f"Invalid Desktop SDK package member: {relative}")
                    sdk_names.add(key)
                    with package.open(item) as source:
                        sdk_inventory.append((relative, file_digest(source, "sha256").hexdigest()))
            for name, digest in expected.items():
                matches = indexed[f"lib/app/{name}"]
                if len(matches) != 1:
                    raise ValueError(f"Desktop package is missing one reviewed member: {name}")
                with package.open(matches[0]) as source:
                    if file_digest(source, "sha256").hexdigest() != digest:
                        raise ValueError(f"Desktop evidence does not belong to the official package: {name}")
            if not sdk_inventory or source_inventory_digest(sdk_inventory) != profile["sdk_source_sha256"]:
                raise ValueError("Desktop SDK sources do not match the official package and tested SDK.")


def _mandatory_checks(editor: str) -> set[str]:
    checks = {name for name, _ in CHECKS} | set(BROWSER_CHECKS)
    if editor in WORKFLOW_SCOPED_EDITOR_VERSIONS:
        checks.update(name for name, _ in WORKFLOW_SCOPED_CHECKS)
        checks.update(WORKFLOW_SCOPED_BROWSER_CHECKS)
    return checks


def verified_profile(report_path: Path, smoke_path: Path, archive: Path, official: tuple[str, str],
                     standard: dict, hmb_source: str, runtime: str, local_manifest: str) -> dict:
    raw = report_path.read_bytes()
    report = json.loads(raw)
    identity = report["identity"]
    scope = desktop_evidence_scope(identity, standard, hmb_source, runtime)
    desktop = scope["desktop"]
    checks = report.get("checks")
    required = _mandatory_checks(scope["editor"])
    if (report.get("status") != "DESKTOP_CHECKS_PASSED" or report.get("release_ready") is not True
            or report.get("desktop_interaction_checked") is not True or report.get("activation_approved") is not False
            or report.get("desktop_evidence_scope") != scope or report.get("standard") != standard
            or report.get("hmb_source_sha256") != hmb_source or report.get("hmb_runtime_source_sha256") != runtime
            or desktop["version"] != official[0] or desktop["channel"] != CHANNEL
            or REVIEWED_DESKTOP_COMPONENTS.get(official[0]) != (scope["sdk"], scope["engine"], scope["editor"])
            or not isinstance(checks, dict) or checks.keys() != required
            or any(type(outcome) is not int or outcome != 0 for outcome in checks.values())):
        raise ValueError(f"Desktop {official[0]} does not have complete approvals for this exact HMB runtime.")
    smoke, smoke_sha = validate_desktop_evidence(smoke_path, scope)
    if smoke["installation"]["manifest_sha256"] != local_manifest or report.get("desktop_evidence_sha256") != smoke_sha:
        raise ValueError(f"Desktop {official[0]} was not tried with the selected Local installation.")
    profile = {
        "desktop_version": desktop["version"], "desktop_metadata_sha256": desktop["metadata_sha256"],
        "desktop_package_sha256": official[1], "application_sha256": scope["application_sha256"],
        "sdk": scope["sdk"], "sdk_source_sha256": scope["sdk_source_sha256"],
        "engine": scope["engine"], "editor": scope["editor"],
        "editor_fixture_sha256": scope["editor_fixture_sha256"], "overlay_sha256": scope["compiled_overlay_sha256"],
        "preflight_sha256": sha256(raw).hexdigest(), "desktop_evidence_sha256": smoke_sha,
    }
    _verify_package(archive, profile)
    return profile


def _team_commit(root: Path) -> str:
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if COMMIT.fullmatch(commit) is None:
        raise ValueError("Exact Team Git commit is required.")
    files = ("pyproject.toml", *SOURCE_FILES)
    subprocess.check_output(["git", "ls-files", "--error-unmatch", "--", *files], cwd=root)
    status = subprocess.run(["git", "diff", "--quiet", commit, "--", *files],
                            cwd=root, check=False).returncode
    if status:
        raise ValueError("The proposed Team runtime differs from the committed source.")
    return commit


def prepare_approval(args) -> dict:
    root = Path(__file__).resolve().parents[1]
    head = _team_commit(root)
    pair, local_records, local_manifest = source_pair()
    verify_local_install(args.local_source.absolute(), args.installed_library.absolute(), pair, local_records, local_manifest)
    team_version, rows = validate_sources()
    team = next(row for row in make_release_records(team_version, rows) if row["path"] == RELEASE_MANIFEST_PATH)
    standard = standard_identity(args.standard.resolve(strict=True))
    hmb_source = product_digest()
    runtime = runtime_source_digest()
    # A newer official package outside Local's released compatibility cap
    # has no effect on the approved pair.
    local_desktop = Path(os.environ["LOCALAPPDATA"]) / PACKAGE_ID / "current"
    previous, candidate = stable_pair(json.loads(args.desktop_feed.read_bytes()), args.previous_desktop_version,
                                      desktop_distribution(local_desktop)["version"])
    profiles = {
        "previous_stable": verified_profile(args.previous_preflight, args.previous_smoke, args.previous_package,
                                            previous, standard, hmb_source, runtime, pair["local_manifest_sha256"]),
        "candidate_latest": verified_profile(args.candidate_preflight, args.candidate_smoke, args.candidate_package,
                                             candidate, standard, hmb_source, runtime, pair["local_manifest_sha256"]),
    }
    # The cap comes from Local's actual Desktop, not just the newest feed row.
    local = desktop_evidence_scope(inspect_candidate(local_desktop), standard, hmb_source, runtime)
    expected = profiles["candidate_latest"]
    if (local["desktop"] != {"version": expected["desktop_version"], "channel": CHANNEL,
                            "metadata_sha256": expected["desktop_metadata_sha256"]}
            or local["application_sha256"] != expected["application_sha256"]
            or local["sdk_source_sha256"] != expected["sdk_source_sha256"]
            or local["compiled_overlay_sha256"] != expected["overlay_sha256"]
            or (local["sdk"], local["engine"], local["editor"]) != (expected["sdk"], expected["engine"], expected["editor"])
            or local["editor_fixture_sha256"] != expected["editor_fixture_sha256"]):
        raise ValueError("Local has not released the tested candidate Desktop identity.")
    if _team_commit(root) != head or product_digest() != hmb_source or runtime_source_digest() != runtime:
        raise ValueError("Compatibility sources changed while the approval was being checked.")
    if standard_identity(args.standard.resolve(strict=True)) != standard:
        raise ValueError("The tested Standard Library changed while the approval was being checked.")
    return _validate_approval({
        "schema": SCHEMA, "channel": CHANNEL, "max_team_desktop_version": local["desktop"]["version"],
        "release": {
            "team_commit": head, "team_version": team_version,
            "team_manifest_sha256": team["sha256"],
            "team_runtime_fingerprint_sha256": json.loads(team["data"])["runtime_fingerprint_sha256"],
            "local_version": pair["local_version"], "local_manifest_sha256": pair["local_manifest_sha256"],
            "local_runtime_fingerprint_sha256": pair["local_runtime_fingerprint_sha256"],
            "runtime_source_sha256": runtime,
        },
        "standard": standard, "profiles": profiles,
    })


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-desktop-version", required=True, help="Explicit previously supported Team Desktop")
    for name in ("desktop-feed", "standard", "local-source", "installed-library", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    for role in ("previous", "candidate"):
        for kind in ("preflight", "smoke", "package"):
            parser.add_argument(f"--{role}-{kind}", type=Path, required=True)
    args = parser.parse_args()
    try:
        approval = prepare_approval(args)
        raw = (json.dumps(approval, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
        with args.output.open("xb") as stream:
            stream.write(raw)
        print(sha256(raw).hexdigest())
        return 0
    except (BadZipFile, KeyError, OSError, ValueError, RuntimeError, TypeError, subprocess.SubprocessError) as error:
        print(f"Team desktop update stays pending: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
