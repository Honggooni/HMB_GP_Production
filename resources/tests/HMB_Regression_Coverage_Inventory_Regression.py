"""Registration mutation, required browser skips and unexecuted native proof."""
from __future__ import annotations
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("hmb_coverage", ROOT/"tools/audit_regression_coverage.py")
assert spec and spec.loader
coverage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coverage)

# A shared editor still needs separate SDK runs for every reviewed Desktop.
upstream = runpy.run_path(str(ROOT / "tools/hmb_review_upstream.py"))
stable = runpy.run_path(str(ROOT / ".github/scripts/check_desktop_stable.py"))
assert stable["REVIEWED_SHA256"] == upstream["REVIEWED_DESKTOP_SHA256"]
assert coverage.REVIEWED_DESKTOP_VERSIONS == tuple(upstream["REVIEWED_DESKTOP_COMPONENTS"])
assert tuple(stable["REVIEWED_SHA256"]) == coverage.REVIEWED_DESKTOP_VERSIONS

with tempfile.TemporaryDirectory(prefix="hmb-coverage-inventory-") as directory:
    root = Path(directory)
    (root/"resources/tests").mkdir(parents=True)
    (root/".github").mkdir()
    test = root/"resources/tests/HMB_Example_Regression.py"
    test.write_text("import os, sys\nfrom pathlib import Path\nassert os.environ['PYTHONUTF8']=='1'\nassert os.environ['PYTHONIOENCODING']=='utf-8'\nassert Path(os.environ['HMB_REGRESSION_PYTHON']).resolve()==Path(sys.executable).resolve()\nprint('PASS 한글 😀 \\ufffd fixture')", encoding="utf-8")
    with test.open("a", encoding="utf-8") as script:
        script.write("""
import tempfile
work = Path(os.environ['HMB_RUN_TEMP'])
assert Path(tempfile.gettempdir()).samefile(work)
evidence = Path(os.environ['HMB_TEST_REPORT_DIR'])
assert evidence.parent.samefile(work)
if len(sys.argv) > 1:
    assert Path(os.environ['HMB_LIFECYCLE_REPORT_DIR']).samefile(evidence)
(work / 'shot.py').write_bytes(b'temporary save')
(evidence / 'capture.png').write_bytes(b'capture')
Path('scratch-path.txt').write_text(str(work), encoding='utf-8')
if len(sys.argv) > 1:
    sys.exit(int(sys.argv[1]))
""")
    row = {"name": test.name, "mode": "ci", "coverage": "python_contract", "required": True,
           "manual_extensions": [{"coverage": "native_maya", "args": ["--live-maya"], "reason": "Maya not part of hostless CI"}]}
    registry = root/coverage.REGISTRY
    registry.write_text(json.dumps({"schema": "hmb-regression-coverage", "version": 1, "tests": [row]}), encoding="utf-8")
    rows = coverage.validate_registry(root)
    report = root/"result.json"
    assert coverage.run_registered(root, rows, "python", report) == 0
    assert not Path((root/"scratch-path.txt").read_text("utf-8")).exists()
    result = json.loads(report.read_text())
    assert result["summary"] == {"passed": 1, "failed": 0, "not_run": 1}
    assert result["results"][1]["coverage"] == "native_maya"
    # A separate QA/install task may still be running when another finishes.
    for sibling in ("original", "install-rollback", "reports"):
        (root / sibling).mkdir()
        (root / sibling / "shot.py").write_bytes(sibling.encode())
    with coverage.run_workspace() as (active, active_env):
        (active / "shot.py").write_bytes(b"busy")
        active_env["HMB_LIFECYCLE_REPORT_DIR"] = active_env["HMB_TEST_REPORT_DIR"]
        for code in (0, 7):
            child = subprocess.run(
                [sys.executable, "-B", str(ROOT/"tools/run_hmb_task.py"),
                 sys.executable, "-B", str(test), str(code)],
                cwd=root, env=dict(active_env, PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
                                   HMB_REGRESSION_PYTHON=sys.executable), check=False)
            assert child.returncode == code
            assert not Path((root/"scratch-path.txt").read_text("utf-8")).exists()
            assert (active / "shot.py").read_bytes() == b"busy"
            for sibling in ("original", "install-rollback", "reports"):
                assert (root / sibling / "shot.py").read_bytes() == sibling.encode()
    assert not active.exists()
    # Neither profile redirection nor a retained Maya IPC handle may leak to
    # the next run. Test the retry deterministically without requiring Autodesk.
    with patch.dict(os.environ, {"USERPROFILE": str(root / "account")}):
        with coverage.run_workspace(maya_sdk=True) as (native, native_env):
            assert native_env["USERPROFILE"] == str(root / "account")
            for key in ("APPDATA", "LOCALAPPDATA", "MAYA_APP_DIR", "HOME", "GTN_ENGINE_CONFIG_DIR"):
                assert Path(native_env[key]).parent == native and Path(native_env[key]).is_dir()
            assert native_env["MAYA_SKIP_USERSETUP_PY"] == "1"
            assert os.environ["USERPROFILE"] == str(root / "account")
        assert not native.exists()
    busy = PermissionError("Autodesk helper still has a handle")
    busy.winerror = 32
    with patch.object(coverage.shutil, "rmtree", side_effect=[busy, None]) as remove, patch.object(coverage.time, "sleep"):
        coverage._cleanup_maya_workspace(native)
        assert remove.call_count == 2
    with patch.object(coverage.shutil, "rmtree", side_effect=busy):
        try:
            coverage._cleanup_maya_workspace(native, timeout=0)
        except PermissionError as exc:
            assert exc is busy
        else:
            raise AssertionError("A permanent native lock must not be silently ignored")
    unknown = root/"resources/tests/HMB_New_Regression.py"
    unknown.write_text("raise AssertionError('must not run automatically')", encoding="utf-8")
    try:
        coverage.validate_registry(root)
        raise AssertionError("Unregistered Python regression accepted")
    except ValueError as error:
        assert "unregistered" in str(error) and unknown.name in str(error)
    unknown.unlink()
    unknown_cjs = root/"resources/tests/HMB_Unknown_Regression.cjs"
    unknown_cjs.write_text("throw Error('unregistered must not run')", encoding="utf-8")
    try:
        coverage.validate_registry(root)
        raise AssertionError("Unregistered CommonJS regression accepted")
    except ValueError as error:
        assert "unregistered" in str(error) and unknown_cjs.name in str(error)
    unknown_cjs.unlink()
    test.unlink()
    try:
        coverage.validate_registry(root)
        raise AssertionError("Stale registration accepted")
    except ValueError as error:
        assert "missing_files" in str(error)

with tempfile.TemporaryDirectory(prefix="hmb-coverage-javascript-") as directory:
    root = Path(directory)
    (root/"resources/tests").mkdir(parents=True)
    (root/".github").mkdir()
    node = os.environ.get("HMB_REGRESSION_NODE") or shutil.which("node")
    assert node, "Node is required to verify CommonJS/ESM execution, not only registration"
    scripts = {
        "HMB_CommonJS_Regression.cjs": "const a=require('node:assert/strict');a.ok(process.env.HMB_TEST_PYTHON);a.equal(process.env.HMB_TEST_PYTHON,process.env.HMB_REGRESSION_PYTHON);console.log('PASS CommonJS fixture');",
        "HMB_ESM_Regression.mjs": "import a from 'node:assert/strict';a.ok(process.env.HMB_TEST_PYTHON);a.equal(process.env.HMB_TEST_PYTHON,process.env.HMB_REGRESSION_PYTHON);console.log('PASS ESM fixture');",
    }
    rows = [{"name": name, "mode": "ci", "coverage": "javascript_contract", "required": True}
            for name in scripts]
    for name, content in scripts.items():
        (root/"resources/tests"/name).write_text(content, encoding="utf-8")
    registry = root/coverage.REGISTRY
    registry.write_text(json.dumps({"schema": "hmb-regression-coverage", "version": 1, "tests": rows}), encoding="utf-8")
    assert coverage.validate_registry(root) == rows
    report = root/"javascript.json"
    assert coverage.run_registered(root, rows, "javascript", report, node=node) == 0
    result = json.loads(report.read_text("utf-8"))
    assert result["registered_file_count"] == 2
    assert result["summary"] == {"passed": 2, "failed": 0, "not_run": 0}
    assert {r["name"] for r in result["results"]} == set(scripts)
    (root/"resources/tests"/rows[0]["name"]).write_text("process.exitCode=7;", encoding="utf-8")
    expected_failure = StringIO()
    with redirect_stdout(expected_failure):
        assert coverage.run_registered(root, rows, "javascript", report, node=node) == 1
    assert "HMB_COVERAGE javascript_contract failed HMB_CommonJS_Regression.cjs" in expected_failure.getvalue()
    result = json.loads(report.read_text("utf-8"))
    assert result["summary"] == {"passed": 1, "failed": 1, "not_run": 0}
    assert result["results"][0]["exit_code"] == 7
    assert result["results"][1]["status"] == "passed"
    rows[0].update(mode="manual", required=False, reason="Deliberate nonexecuted fixture")
    assert coverage.run_registered(root, rows, "javascript", report, node=node) == 0
    result = json.loads(report.read_text("utf-8"))
    assert result["summary"] == {"passed": 1, "failed": 0, "not_run": 1}
    assert result["results"][0]["reason"] == "Deliberate nonexecuted fixture"

browser = {"required": True}
assert coverage.classify_result(browser, 0, "PASS snapshot state; browser SKIP (unavailable)") == ("failed", "required_coverage_skipped")
assert coverage.classify_result(browser, 0, "Widget: SKIP (browser unavailable)") == ("failed", "required_coverage_skipped")
assert coverage.classify_result(browser, 0, "Picker: SKIP browser (draft checks passed)") == ("failed", "required_coverage_skipped")
assert coverage.classify_result(browser, 0, "SKIP") == ("failed", "required_coverage_skipped")
assert coverage.classify_result(browser, 0, "ImageAsset full mount Chrome: NOT RUN (browser unavailable)") == ("failed", "required_coverage_skipped")
assert coverage.classify_result({"required": False}, 0, "HOST=NOT_RUN (SDK absent)") == ("not_run", "optional_runtime_unavailable")
assert coverage.classify_result({"required": False}, 0, "HOST=SKIP (SDK absent)") == ("not_run", "optional_runtime_unavailable")
assert coverage.classify_result(browser, 0, "PASS legitimate skipped-input behavior") == ("passed", "exit_zero_without_skip")
assert coverage.classify_result(browser, 0, "HMB regression coverage inventory: PASS (missing/stale registration fails; required browser skip fails; native is not_run)") == ("passed", "exit_zero_without_skip")
assert coverage.classify_result(browser, 0, "PASS: SKIP detection rejects missing runtimes") == ("passed", "exit_zero_without_skip")
assert coverage.classify_result(browser, 0, "PASS: NOT RUN detection rejects missing runtimes") == ("passed", "exit_zero_without_skip")
assert coverage.classify_result(browser, 1, "PASS earlier checks") == ("failed", "nonzero_exit")
coverage.validate_registry(ROOT)
print("HMB regression coverage inventory: PASS (missing/stale registration fails; required browser skip fails; native is not_run)")
