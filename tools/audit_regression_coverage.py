"""Explicit regression inventory and honest CI coverage results.

Discovery only verifies registration; it never opts new scripts into execution.
Native SDK/DCC checks need an explicit entry and are never inferred from a mock
test passing. Required browser checks cannot silently exit zero after SKIP.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ".github/hmb-regression-coverage.json"
COVERAGE_TYPES = {"python_contract", "javascript_contract", "host_browser", "installed_sdk", "native_maya", "native_blender"}
REVIEWED_DESKTOP_VERSIONS = ("0.34.0", "0.35.0")
# A status occupies a complete result line (or the final browser clause).
# Narrative checks such as "required browser skip fails" are passing-test
# descriptions, not runtime availability outcomes.
_SKIP = re.compile(
    r"(?mi)(?:^\s*(?:[^\r\n:=]+[:=]\s*)?(?:SKIP|NOT[ _]RUN)(?:\s+(?:browser|host|native))?"
    r"\s*(?:\([^\r\n]*\)|[:-]\s*[^\r\n]*)?\s*$"
    r"|(?:^|;)\s*browser\s+SKIP\s*(?:\([^\r\n]*\)|[:-]\s*[^\r\n]*)?\s*$)"
)


def _configure_console() -> None:
    # A UTF-8 child can legally emit a replacement character or emoji that a
    # Windows cp949 parent cannot print. This is a runner transport concern,
    # never a reason to hide a test's actual failure or skip.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def validate_registry(root: Path = ROOT, registry: str = REGISTRY) -> list[dict[str, Any]]:
    payload = json.loads((root / registry).read_text(encoding="utf-8"))
    if payload.get("schema") != "hmb-regression-coverage" or payload.get("version") != 1:
        raise ValueError("Unsupported regression coverage registry")
    rows = payload.get("tests")
    if not isinstance(rows, list):
        raise ValueError("Coverage tests must be an explicit list")
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid coverage entry")
        name = row.get("name")
        if (not isinstance(name, str) or not re.fullmatch(r"HMB_[A-Za-z0-9_]+\.(?:py|mjs|cjs)", name)
                or name in seen or row.get("coverage") not in COVERAGE_TYPES
                or row.get("mode") not in {"ci", "manual"} or type(row.get("required")) is not bool):
            raise ValueError(f"Invalid or duplicate coverage entry: {name}")
        if "sdk" in row and (row["sdk"] != "reviewed_desktop" or row["coverage"] != "installed_sdk"
                or row["mode"] != "ci" or not row["required"] or not name.endswith(".py")):
            raise ValueError(f"Invalid SDK selection: {name}")
        if row["mode"] == "manual" and not str(row.get("reason") or "").strip():
            raise ValueError(f"Manual coverage needs a reason: {name}")
        extensions = row.get("manual_extensions", [])
        if not isinstance(extensions, list):
            raise ValueError(f"Invalid native extensions: {name}")
        for extension in extensions:
            if (not isinstance(extension, dict) or extension.get("coverage") not in {"native_maya", "native_blender", "installed_sdk"}
                    or not isinstance(extension.get("args"), list) or not extension["args"]
                    or not all(isinstance(arg, str) and arg.startswith("--") for arg in extension["args"])
                    or not str(extension.get("reason") or "").strip()):
                raise ValueError(f"Invalid manual native extension: {name}")
        seen.add(name)
    discovered = {path.name for path in (root / "resources/tests").iterdir()
                  if path.is_file() and path.name.startswith("HMB_") and path.suffix in {".py", ".mjs", ".cjs"}}
    missing, stale = sorted(discovered - seen), sorted(seen - discovered)
    if missing or stale:
        raise ValueError(f"Regression registration mismatch: unregistered={missing}; missing_files={stale}")
    return rows


def classify_result(row: dict[str, Any], returncode: int, output: str) -> tuple[str, str]:
    if returncode:
        return "failed", "nonzero_exit"
    if re.search(r"^Exception in thread [^\r\n]+:\r?\nTraceback \(most recent call last\):", output, re.MULTILINE):
        return "failed", "unhandled_thread_exception"
    if _SKIP.search(output):
        return ("failed", "required_coverage_skipped") if row["required"] else ("not_run", "optional_runtime_unavailable")
    return "passed", "exit_zero_without_skip"


# Older checks have dedicated output variables and otherwise write to fixed
# checkout paths. Keep explicit evidence destinations outside our ownership.
_LEGACY_OUTPUTS = (
    "HMB_AUTHORITY_TIMEOUT_REPORT_DIR", "HMB_BASH_COLD_GAP_REPORT_DIR",
    "HMB_BASH_COLD_WRAPPER_REPORT_DIR", "HMB_CONTINUE_ART_REPORT",
    "HMB_BASH_APPLY_READINESS_REPORT_DIR", "HMB_BASH_APPLY_WORKER_REPORT_DIR",
    "HMB_BASH_COLD_ADMISSION_REPORT_DIR", "HMB_BASH_COLD_RESTORE_REPORT_DIR",
    "HMB_QUEUE_HOST_REPORT_DIR", "HMB_WORKSPACE_INTENT_REPORT_DIR",
    "HMB_INSTANCE_EDIT_REPORT_DIR", "HMB_LIFECYCLE_REPORT_DIR",
    "HMB_POPUP_REPORT_DIR", "HMB_PREFLIGHT_REPORT_DIR", "HMB_PROMPT_ACK_REPORT_DIR",
    "HMB_QUEUE_REPORT_DIR", "HMB_RETRY_REPORT_DIR", "HMB_RUNTIME_LEASE_REPORT_DIR",
    "HMB_SESSION_BINDING_REPORT_DIR", "HMB_SESSION_EDIT_REPORT_DIR",
)


def redirect_test_outputs(env: dict[str, str], folder: Path) -> None:
    # Desktop preflight builds a fresh environment for each isolated test.
    env.setdefault("HMB_RUN_TEMP", str(folder))
    inherited = env.get("HMB_TEST_REPORT_DIR")
    env["HMB_TEST_REPORT_DIR"] = str(folder)
    for name in _LEGACY_OUTPUTS:
        if not env.get(name) or env[name] == inherited:
            env[name] = str(folder)


def _cleanup_maya_workspace(work: Path, *, timeout: float = 60.0) -> None:
    # Autodesk helpers can retain a file handle after mayabatch exits. Python
    # 3.11 TemporaryDirectory can recursively retry a locked file until it hits
    # RecursionError. Retry the dedicated tree with an explicit deadline instead.
    deadline = time.monotonic() + timeout
    while True:
        try:
            shutil.rmtree(work)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (5, 32, 33, 145) or time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


@contextmanager
def _maya_workspace() -> Iterator[str]:
    work = Path(mkdtemp(prefix="hmb-qa-maya-")).absolute()
    try:
        yield str(work)
    finally:
        if work.exists():
            if work.resolve(strict=True) != work or not work.name.startswith("hmb-qa-maya-"):
                raise RuntimeError(f"Unexpected Maya QA directory: {work}")
            _cleanup_maya_workspace(work)


def _sdk_profile(work: Path, env: dict[str, str], *, maya: bool = False) -> None:
    # Native Maya requires the launching account's USERPROFILE on Windows.
    # Isolate Maya preferences, SDK data and caches, never copy vendor credentials.
    keys = ("APPDATA", "LOCALAPPDATA", "GTN_ENGINE_CONFIG_DIR", "GTN_ENGINE_DATA_DIR",
            "GTN_ENGINE_STATE_DIR", "GTN_CONFIG_WORKSPACE_DIRECTORY", "XDG_CONFIG_HOME", "XDG_CACHE_HOME")
    if maya:
        keys += ("MAYA_APP_DIR", "HOME", "XDG_DATA_HOME", "XDG_STATE_HOME")
        env.update(MAYA_SKIP_USERSETUP_PY="1", MAYA_DISABLE_CIP="1", MAYA_DISABLE_CER="1", MAYA_DISABLE_ADP="1")
    else:
        keys += ("USERPROFILE",)
    for key in keys:
        directory = work / key.lower()
        directory.mkdir()
        env[key] = str(directory)


@contextmanager
def run_workspace(*, maya_sdk: bool = False) -> Iterator[tuple[Path, dict[str, str]]]:
    """Own one fresh run. Native Maya is opt-in and preserves vendor profile discovery."""
    manager = _maya_workspace() if maya_sdk else TemporaryDirectory(prefix="hmb-qa-")
    with manager as name:
        work = Path(name).resolve(strict=True)
        reports = work / "reports"
        reports.mkdir()
        env = dict(os.environ, HMB_RUN_TEMP=str(work), TMPDIR=str(work),
                   TEMP=str(work), TMP=str(work), PYTHONDONTWRITEBYTECODE="1")
        redirect_test_outputs(env, reports)
        if maya_sdk:
            _sdk_profile(work, env, maya=True)
        yield work, env


def run_registered(root: Path, rows: list[dict[str, Any]], language: str,
                   report: Path, *, node: str = "node") -> int:
    _configure_console()
    suffixes = (".py",) if language == "python" else (".mjs", ".cjs")
    selected = [row for row in rows if row["name"].endswith(suffixes)]
    desktop_root = os.environ.get("HMB_REVIEWED_DESKTOP_ROOT")
    reviewed_standard_root = os.environ.get("HMB_REVIEWED_STANDARD_LIBRARY_ROOT")
    results = []
    runs = [
        (row, desktop)
        for row in selected
        for desktop in (REVIEWED_DESKTOP_VERSIONS if row.get("sdk") == "reviewed_desktop" else (None,))
    ]
    for row, desktop in runs:
        result = {"name": row["name"], "coverage": row["coverage"], "status": "not_run",
                  "reason": row.get("reason", "not_started"), "required": row["required"]}
        results.append(result)
        if row["mode"] == "manual":
            continue
        python = os.environ.get("HMB_RELEASE_SDK_PYTHON", sys.executable) if row["coverage"] == "installed_sdk" else sys.executable
        if desktop is not None:
            result["desktop_version"] = desktop
            desktop_python = Path(desktop_root) / desktop / "python/python.exe" if desktop_root else None
            if desktop_python is None or not desktop_python.is_file():
                result.update(status="failed", reason="reviewed_desktop_sdk_unavailable")
                print(f"HMB_COVERAGE {row['coverage']} failed {row['name']} Desktop {desktop}: SDK not prepared", flush=True)
                continue
            if not reviewed_standard_root or not Path(reviewed_standard_root).is_dir():
                result.update(status="failed", reason="reviewed_standard_library_unavailable")
                print(f"HMB_COVERAGE {row['coverage']} failed {row['name']} Desktop {desktop}: Standard Library not prepared", flush=True)
                continue
            python = str(desktop_python)
        command = [python if language == "python" else node, str(root / "resources/tests" / row["name"])]
        start = time.monotonic()
        try:
            # Browser-to-Python fixtures also run on CI without a repository
            # .venv; their worker must use the interpreter selected here.
            with run_workspace() as (profile, child_env):
                child_env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
                                 HMB_REGRESSION_PYTHON=python, HMB_TEST_PYTHON=python)
                if row["name"] == "HMB_Connected_Deletion_Guard_Host_Regression.py":
                    command += ["--out", str(profile / "evidence")]
                if desktop is not None:
                    _sdk_profile(profile, child_env)
                    child_env["HMB_STANDARD_LIBRARY_ROOT"] = reviewed_standard_root
                    child_env["HMB_GRIPTAPE_STANDARD_LIBRARY_PATH"] = reviewed_standard_root
                    if "HMB_REVIEWED_STANDARD_DEPENDENCIES" in child_env:
                        child_env["PYTHONPATH"] = child_env["HMB_REVIEWED_STANDARD_DEPENDENCIES"]
                completed = subprocess.run(command, cwd=root, text=True, encoding="utf-8", errors="replace",
                                           capture_output=True, timeout=900, env=child_env)
            output = completed.stdout + completed.stderr
            # Existing scripts remain the source of detailed failure output.
            # The machine-readable receipt contains only bounded status data.
            print(output, end="" if output.endswith("\n") else "\n", flush=True)
            status, reason = classify_result(row, completed.returncode, output)
            result["unittest_skipped"] = sum(int(n) for n in re.findall(r"(?m)^OK \(skipped=(\d+)\)\s*$", output))
            code = completed.returncode
        except (OSError, subprocess.TimeoutExpired) as error:
            status, reason, code = "failed", type(error).__name__, -1
        result.update(status=status, reason=reason, exit_code=code, elapsed_seconds=round(time.monotonic() - start, 3))
        desktop_label = f" Desktop {desktop}" if desktop is not None else ""
        print(f"HMB_COVERAGE {row['coverage']} {status} {row['name']}{desktop_label}", flush=True)
    for row in selected:
        for extension in row.get("manual_extensions", []):
            results.append({"name": row["name"], "coverage": extension["coverage"], "status": "not_run",
                            "reason": extension["reason"], "args": extension["args"], "required": False})
    summary = {status: sum(item["status"] == status for item in results) for status in ("passed", "failed", "not_run")}
    payload = {"schema": "hmb-regression-results", "version": 1, "language": language,
               "registered_file_count": len(selected), "summary": summary, "results": results}
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(f"HMB_COVERAGE_SUMMARY {language} {json.dumps(summary, sort_keys=True)}", flush=True)
    return int(summary["failed"] > 0)


def main() -> int:
    _configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--run", choices=("python", "javascript"))
    parser.add_argument("--report", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--registry", default=REGISTRY)
    args = parser.parse_args()
    rows = validate_registry(args.root, args.registry)
    print(f"HMB_REGRESSION_INVENTORY_OK files={len(rows)}")
    if args.run:
        if args.report is None:
            parser.error("--run requires --report")
        return run_registered(args.root, rows, args.run, args.report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
