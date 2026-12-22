"""Push a new Team tag only after that exact main commit passes the release audit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import tomllib

from hmb_team_desktop_compatibility import load_team_compatibility


ROOT = Path(__file__).resolve().parents[1]
WINDOWS_JOB = "windows-release-audit"
WIDGET_JOB = "windows-javascript-regressions"
PYTHON_JOB = "windows-python-regressions"
WIDGET_STEP = "JavaScript widget regressions with required browser coverage"
PYTHON_STEPS = (
    "Python release regressions with coverage receipts",
    "Runtime package static syntax audit",
    "Require tested even-to-odd runtime parity",
)
RECEIPT_STEP = "Require the selected suite's coverage receipt"


def run(*args: str) -> str:
    result = subprocess.run(
        args, cwd=ROOT, text=True, encoding="utf-8", capture_output=True, check=False,
    )
    if result.returncode:
        raise ValueError(f"{' '.join(args[:2])} failed with exit code {result.returncode}.")
    return result.stdout.strip()


def origin_repo() -> str:
    remote = run("git", "remote", "get-url", "--push", "origin")
    match = re.fullmatch(
        r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
        r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?",
        remote,
    )
    if not match:
        raise ValueError("Origin must have a GitHub push URL.")
    return match.group(1)


def remote_refs(*refs: str) -> dict[str, str]:
    destination = run("git", "remote", "get-url", "--push", "origin")
    rows = run("git", "ls-remote", "--refs", destination, *refs).splitlines()
    return {ref: commit for commit, ref in (row.split("\t") for row in rows)}


def require_windows_checks(jobs: list[dict]) -> None:
    """Require both suites on the current run, including pre-split releases."""
    required = {
        WIDGET_JOB: (WIDGET_STEP, RECEIPT_STEP),
        PYTHON_JOB: (*PYTHON_STEPS, RECEIPT_STEP),
        WINDOWS_JOB: ("Require both Windows regression suites",),
    }
    if not any(job["name"] in (WIDGET_JOB, PYTHON_JOB) for job in jobs):
        required = {WINDOWS_JOB: (WIDGET_STEP, *PYTHON_STEPS)}
    for name, steps in required.items():
        matches = [job for job in jobs if job["name"] == name]
        if len(matches) != 1 or matches[0].get("conclusion") != "success":
            raise ValueError(f"Expected exactly one successful Windows audit job named {name}.")
        passed = {step["name"] for step in matches[0].get("steps", []) if step["conclusion"] == "success"}
        missing = [step for step in steps if step not in passed]
        if missing:
            raise ValueError(f"Required checks did not pass in {name}. {'; '.join(missing)}")


def require_release_audit(repo: str, commit: str) -> str:
    runs = json.loads(run(
        "gh", "run", "list", "--repo", repo, "--workflow", "release-audit.yml",
        "--branch", "main", "--event", "push", "--commit", commit, "--limit", "1",
        "--json", "databaseId,headSha,headBranch,event,status,conclusion,url",
    ))
    if not runs:
        raise ValueError("This commit has no main release-audit run.")
    latest = runs[0]
    if (latest["headSha"], latest["headBranch"], latest["event"]) != (commit, "main", "push"):
        raise ValueError("GitHub returned a run for a different commit or branch.")
    if (latest["status"], latest["conclusion"]) != ("completed", "success"):
        raise ValueError(f"The main audit is {latest['conclusion'] or latest['status']}. {latest['url']}")
    details = json.loads(run(
        "gh", "run", "view", str(latest["databaseId"]), "--repo", repo,
        "--json", "headSha,status,conclusion,jobs",
    ))
    if (details["headSha"], details["status"], details["conclusion"]) != (commit, "completed", "success"):
        raise ValueError("The main audit changed before tag verification.")
    require_windows_checks(details["jobs"])
    return latest["url"]


def publish(version: str, *, push: bool, desktop_approval: Path | None = None,
            desktop_approval_sha256: str | None = None) -> dict[str, str]:
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version) or int(version.rsplit(".", 1)[1]) % 2 != 1:
        raise ValueError("Team release requires an explicit odd patch version.")
    major, minor, patch = version.split(".")
    tag = f"v{major}.{minor}.{int(patch):02d}"
    ref = f"refs/tags/{tag}"
    main_ref = "refs/heads/main"
    commit = run("git", "rev-parse", "HEAD")
    if push or desktop_approval is not None or desktop_approval_sha256 is not None:
        if desktop_approval is None or desktop_approval_sha256 is None:
            raise ValueError("Team publication requires the Local Desktop approval and its pinned SHA-256.")
        approved = load_team_compatibility(desktop_approval, desktop_approval_sha256)
        if (approved["release"]["team_commit"], approved["release"]["team_version"]) != (commit, version):
            raise ValueError("The Desktop approval belongs to a different Team Git commit or HMB version.")
    repo = origin_repo()
    configured = tomllib.loads(run("git", "show", f"{commit}:pyproject.toml"))["project"]["version"]
    if configured != version:
        raise ValueError(f"The commit declares version {configured}, but {version} was requested.")
    expected = {main_ref: commit}
    if remote_refs(main_ref, ref) != expected:
        raise ValueError("Origin main must match HEAD and the Team tag must be new.")
    audit = require_release_audit(repo, commit)
    if push:
        if remote_refs(main_ref, ref) != expected:
            raise ValueError("Origin main or the Team tag changed during verification.")
        run("git", "push", "origin", f"{commit}:{ref}")
        if remote_refs(ref) != {ref: commit}:
            raise ValueError("The remote tag does not point to the audited commit.")
    return {"tag": tag, "commit": commit, "audit": audit, "status": "pushed" if push else "verified"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="Team version, for example 0.9.61")
    parser.add_argument("--push", action="store_true", help="Push the verified new tag")
    parser.add_argument("--desktop-approval", type=Path, help="Local compatibility approval for both Desktop versions")
    parser.add_argument("--desktop-approval-sha256", help="Independently pinned SHA-256 of the approval")
    args = parser.parse_args()
    try:
        print(json.dumps(publish(**vars(args))))
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
