"""Check the installed Windows Desktop host without opening a workflow or rendering."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from hmb_griptape_update_preflight import (
    DELETION_CHECK, DESKTOP_NAME, OUT_ARGUMENT_CHECKS, PYTHON_ROOT, ROOT, TESTS, WORKFLOW_SCOPED_EDITOR_VERSIONS, check_inventory,
    desktop_evidence_scope, digest, inspect_candidate, isolated_environment, product_digest, required_check_outcome,
    runtime_source_digest, standard_identity, validate_deletion_evidence, validate_desktop_evidence,
)
from prepare_hmb_local_host import RECEIPT as HOST_RECEIPT, verified_host
from restore_rodong_local_editor import editor_profile
from set_hmb_local_launcher import (
    APPROVALS, MARKER, RECEIPT, RUNNER, SPEC, STABLE, check_all_library, launcher_identity, read_receipt,
    GUI_PYTHON, _pending_transition, isolated_runtime, verify_current_desktop, verify_private_editor,
)


INSTALLED_CHECKS = (
    "HMB_Connected_Deletion_Guard_Host_Regression.py",
    "HMB_Prompt_Save_Roundtrip_Host_Regression.py",
)
WORKFLOW_SCOPED_INSTALLED_CHECKS = (
    "HMB_Desktop031_Workflow_Envelope_Host_Regression.py",
    "HMB_Seedance_Standalone_Host_Regression.py",
)


def verify_all_launcher(home: Path, desktop: Path, scope: dict, host: dict) -> dict:
    stable = home / STABLE
    batch = stable.read_bytes()
    lines = batch.splitlines()
    if (not batch.startswith(MARKER) or len(lines) != 7 or lines[1:3] != [b"@echo off", b"setlocal"]
            or lines[4:] != [b"if not errorlevel 1 exit /b 0", b"pause", b"exit /b 1"]):
        raise ValueError("The selected HMB Local shortcut does not match the reviewed launcher")
    match = re.fullmatch(
        rb'"%~dp0hosts\\(desktop-\d+\.\d+\.\d+-[a-f0-9]{8}-[a-f0-9]{8})'
        rb'\\resources\\engine-bundle\\python\\python.exe" -I -B '
        rb'"%~dp0launchers\\(all-[a-f0-9]{16})\\verify_and_start.py"',
        lines[3],
    )
    if match is None:
        raise ValueError("The selected HMB Local shortcut is not the reviewed ALL launcher")
    gold_name, runner_name = map(bytes.decode, match.groups())
    source = home / "launchers" / runner_name
    raw = (source / SPEC).read_bytes()
    selection = json.loads(raw)
    if (selection.get("mode") != "all" or selection.get("gold") != gold_name
            or runner_name != launcher_identity(selection, (source / RUNNER).read_bytes(), raw)):
        raise ValueError("The HMB Local selector differs from the active shortcut identity")
    gold = home / "hosts" / gold_name
    if gold.resolve() != gold or source.resolve() != source or stable.resolve() != stable:
        raise ValueError("The HMB Local shortcut paths are redirected")
    verified_host(gold, json.loads((gold / HOST_RECEIPT).read_bytes()))
    library = Path(selection["library"])
    version = check_all_library(library, home / APPROVALS)
    receipt = read_receipt(library)
    binding = selection.get("canonical_host")
    if selection.get("isolated"):
        gui = gold / GUI_PYTHON
        if gui.resolve() != gui or digest(gui) != binding["gui_python_sha256"]:
            raise ValueError("The protected Desktop GUI interpreter changed.")
        if next_host := _pending_transition(selection, receipt, source):
            candidate = home / "hosts" / next_host["gold"]
            if candidate.parent != home / "hosts" or candidate.resolve() != candidate:
                raise ValueError("The selected candidate is redirected.")
            verified_host(candidate, json.loads((candidate / HOST_RECEIPT).read_bytes()))
            gold, binding = candidate, next_host["binding"]
    gold_host = host if gold == desktop else inspect_candidate(gold)
    if desktop_evidence_scope(gold_host, scope["standard"], scope["hmb_source_sha256"],
                              scope["hmb_runtime_source_sha256"]) != scope:
        raise ValueError("The HMB Local shortcut selects a different Griptape host than the checked Desktop")
    runtime = runtime_source_digest(library)
    execution = {}
    if selection.get("private_editor"):
        if selection.get("isolated"):
            current, editor = isolated_runtime(gold, binding, receipt)
        else:
            current, editor = verify_private_editor(binding, receipt, gold)
        execution.update(execution_root=str(current), private_editor_root=str(editor))
    elif "canonical_host" in selection:
        current = verify_current_desktop(selection["canonical_host"], receipt)
        execution["execution_root"] = str(current)
    return {
        "status": "verified_before_launch", "mode": "all", "release_version": version,
        "library": str(library), "host": str(gold), **execution,
        "shortcut_sha256": digest(stable), "selector_sha256": digest(source / SPEC),
        "runner_sha256": digest(source / RUNNER), "install_receipt_sha256": digest(library / RECEIPT),
        "manifest_sha256": receipt["source_manifest_sha256"],
        "runtime_fingerprint_sha256": receipt["runtime_fingerprint_sha256"],
        "runtime_source_sha256": runtime, "checked_hmb_source_matches_installed": runtime == scope["hmb_runtime_source_sha256"],
    }


def run_installed_check(command: list[str], folder: Path, env: dict, *, timeout: int = 180) -> bool:
    log = folder / "test.log"
    with log.open("wb") as output:
        try:
            run = subprocess.run(command, cwd=folder, env=env, stdout=output,
                                 stderr=subprocess.STDOUT, timeout=timeout, check=False,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as error:
            output.write(str(error).encode("utf-8", errors="replace"))
            return False
    return required_check_outcome(run.returncode, log) == 0


def inspect_installed(desktop: Path, standard: Path, report_dir: Path, launcher_home: Path | None = None,
                      desktop_evidence: Path | None = None) -> dict:
    with TemporaryDirectory(prefix="qa-", dir=report_dir) as scratch:
        return _inspect_installed(desktop, standard, Path(scratch).resolve(), launcher_home, desktop_evidence)


def _inspect_installed(desktop: Path, standard: Path, report_dir: Path, launcher_home: Path | None,
                       desktop_evidence: Path | None) -> dict:
    report = {"status": "BLOCKED", "desktop_root": str(desktop), "sdk_checks": {}, "editor_bundle_reviewed": False,
              "stock_deletion_safety": False, "desktop_interaction_checked": False, "release_ready": False}
    try:
        python = desktop / PYTHON_ROOT / "python.exe"
        if python.resolve() != Path(sys.executable).resolve():
            raise ValueError("Run the checker with the requested Desktop's bundled Python")
        host = inspect_candidate(desktop)
        report.update(sdk=host["sdk"], engine=host["engine"], editor_version=host["editor"],
                      editor_bundle_reviewed=True, identity=host, standard=standard_identity(standard),
                      hmb_source_sha256=product_digest(), library_checks=check_inventory())
        scope = desktop_evidence_scope(host, report["standard"], report["hmb_source_sha256"], runtime_source_digest())
        report["desktop_evidence_scope"] = scope
        if launcher_home is not None:
            report["launcher"] = verify_all_launcher(launcher_home, desktop, scope, host)
        editor = python.parent / "Lib/site-packages/griptape_nodes_editor_dist/editor"
        stock = editor / "assets" / editor_profile((editor / "index-editor.html").read_bytes()).bundle
        tests = INSTALLED_CHECKS
        if host["editor"] in WORKFLOW_SCOPED_EDITOR_VERSIONS:
            tests += WORKFLOW_SCOPED_INSTALLED_CHECKS
        for script in tests:
            folder = report_dir / Path(script).stem
            folder.mkdir()
            command = [str(python), "-X", "utf8", "-B", str(TESTS / script)]
            if script in OUT_ARGUMENT_CHECKS:
                command += ["--out", str(folder / "evidence")]
            report["sdk_checks"][script] = run_installed_check(command, folder, isolated_environment(folder, standard, editor))

        folder = report_dir / Path(DELETION_CHECK).stem
        folder.mkdir()
        evidence = folder / "stock-editor-deletion.json"
        env = {**os.environ, "HMB_STOCK_EDITOR_0130_SOURCE": str(stock)}
        report["stock_deletion_safety"] = run_installed_check(
            ["node", str(TESTS / DELETION_CHECK), "--evidence-path", str(evidence)], folder, env, timeout=120,
        )
        if report["stock_deletion_safety"]:
            validate_deletion_evidence(evidence, host["editor_fixture_sha256"][stock.name])
        if (inspect_candidate(desktop) != host or standard_identity(standard) != report["standard"]
                or product_digest() != report["hmb_source_sha256"]
                or runtime_source_digest() != scope["hmb_runtime_source_sha256"]):
            raise ValueError("Desktop, Standard Library or HMB sources changed while checks ran")
        if launcher_home is not None:
            current = verify_all_launcher(launcher_home, desktop, scope, host)
            if current != report["launcher"]:
                raise ValueError("The HMB Local shortcut or installation changed while checks ran")
        if all(report["sdk_checks"].values()) and report["stock_deletion_safety"]:
            report["status"] = "INSTALLED_CHECKS_PASSED"
            if desktop_evidence is not None:
                if not report.get("launcher", {}).get("checked_hmb_source_matches_installed"):
                    raise ValueError("Desktop interaction requires the checked source to match the approved local installation")
                receipt, desktop_evidence_sha256 = validate_desktop_evidence(desktop_evidence, scope)
                if receipt["installation"]["manifest_sha256"] != report["launcher"]["manifest_sha256"]:
                    raise ValueError("Desktop evidence references a different installed HMB manifest")
                report.update(status="INSTALLED_AND_DESKTOP_CHECKS_PASSED", desktop_interaction_checked=True,
                              desktop_evidence_sha256=desktop_evidence_sha256)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        report.update(status="BLOCKED", error=str(error))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--desktop-root", type=Path,
                        help="Desktop directory containing the bundled interpreter running this command")
    parser.add_argument("--standard", type=Path, default=Path(os.environ.get(
        "HMB_GRIPTAPE_STANDARD_LIBRARY_PATH", Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard",
    )))
    parser.add_argument("--launcher-home", type=Path,
                        help="Validate the ALL shortcut, host, and currently approved HMB installation before launch")
    parser.add_argument("--desktop-evidence", type=Path, help="Documented visual Desktop checks for this exact host")
    args = parser.parse_args()
    desktop = args.desktop_root
    if desktop is None:
        executable = Path(sys.executable).resolve()
        if len(executable.parents) <= 3 or not (executable.parents[3] / DESKTOP_NAME).is_file():
            parser.error("Use Griptape Desktop's bundled Python or specify --desktop-root")
        desktop = executable.parents[3]
    report_dir = args.report_dir.resolve()
    desktop = desktop.resolve()
    if report_dir.is_relative_to(desktop):
        parser.error("Keep evidence outside the Desktop program files")
    report_dir.mkdir(parents=True, exist_ok=False)
    report = inspect_installed(desktop, args.standard.resolve(), report_dir,
                               args.launcher_home.resolve() if args.launcher_home else None, args.desktop_evidence)
    (report_dir / "upgrade-check.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{report['status']}: {report_dir / 'upgrade-check.json'}")
    return 0 if report["status"] in {"INSTALLED_CHECKS_PASSED", "INSTALLED_AND_DESKTOP_CHECKS_PASSED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
