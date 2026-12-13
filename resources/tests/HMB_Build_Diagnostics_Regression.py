"""Real filesystem observations, tampering and unsigned receipt boundaries."""
from __future__ import annotations
import hashlib
import importlib.util
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import _hmb_build_diagnostics as diag

packager_spec = importlib.util.spec_from_file_location(
    "_hmb_build_diag_packager", ROOT / "tools" / "package_runtime_release.py"
)
assert packager_spec is not None and packager_spec.loader is not None
packager = importlib.util.module_from_spec(packager_spec)
packager_spec.loader.exec_module(packager)
# The receipt fixture follows the shipped closure, independently of the reader.
# Building it from diag.RUNTIME_FILE_PATHS concealed an omitted runtime member.
runtime_paths = tuple(packager.RUNTIME_INSTALL_FILES)
assert set(runtime_paths) == set(diag.RUNTIME_FILE_PATHS)
pre_ui_font_paths = tuple(name for name in runtime_paths if not name.startswith("resources/fonts/"))
pre_reference_preview_paths = tuple(name for name in pre_ui_font_paths if name != "_review_reference_thumbnail.py")
pre_flow_window_paths = tuple(
    name for name in pre_reference_preview_paths
    if name not in {"_hmb_flow_map.py", "_hmb_flow_window.py", "resources/editor/hmb-flow-map.html"}
    and not name.startswith("resources/editor/flow-window/")
)

with tempfile.TemporaryDirectory(prefix="hmb-build-diag-") as directory:
    root = Path(directory)
    for name in runtime_paths:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"synthetic runtime " + name.encode())
    (root / "griptape-nodes-library.json").write_text(json.dumps({"metadata": {"library_version": "0.7.82"}}), encoding="utf-8")
    files = [{"path": name, "bytes": (root/name).stat().st_size,
              "sha256": hashlib.sha256((root/name).read_bytes()).hexdigest()} for name in runtime_paths]
    expected = diag.inventory_fingerprint(files)
    receipt = {"schema": "hmb-install-receipt", "version": 1, "release_version": "0.7.82",
               "runtime_fingerprint_sha256": expected, "build_fingerprint_sha256": "a"*64,
               "source_manifest_sha256": "b"*64, "installed_at": "2026-10-09T00:00:00Z", "runtime_files": files}
    (root/diag.RECEIPT_NAME).write_text(json.dumps(receipt), encoding="utf-8")
    untouched = {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}
    with mock.patch.object(diag, "_verify_policy", side_effect=AssertionError("explicitly disabled")):
        result = diag.get_build_diagnostics(root, verify_policy=False)
    assert result["install"]["receipt_status"] == "matches_recorded_inventory"
    assert result["runtime"]["fingerprint_sha256"] == expected
    assert result["runtime"]["file_count"] == result["runtime"]["present_count"] == len(runtime_paths)
    assert "_hmb_image_limits.py" in result["runtime"]["file_sha256"]
    assert "_hmb_deletion_guard.py" in result["runtime"]["file_sha256"]
    assert "_hmb_workflow_serialization_compat.py" in result["runtime"]["file_sha256"]
    assert "_hmb_seedance_stock_request.py" in result["runtime"]["file_sha256"]
    assert "_review_reference_thumbnail.py" in result["runtime"]["file_sha256"]
    assert "resources/editor/flow-window/WebView2Loader.dll" in result["runtime"]["file_sha256"]
    assert result["channel"] == "local_even"
    assert result["policy"]["signature_status"] == "not_checked"
    assert result["policy"]["source_status"] == "not_inspected"
    assert untouched == {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}
    receipt_file = root / diag.RECEIPT_NAME
    receipt_file.write_text(json.dumps(dict(receipt, library_descriptor_sha256="0" * 64)), encoding="utf-8")
    stale_descriptor = diag.get_build_diagnostics(root, verify_policy=False)
    assert stale_descriptor["install"]["receipt_status"] == "mismatch"
    assert stale_descriptor["package"]["mismatch_paths"] == ["griptape-nodes-library.json"]
    receipt_file.write_bytes(untouched[receipt_file])
    # The image budget helper is part of the installed identity, including drift.
    limits_path = root / "_hmb_image_limits.py"
    limits_path.write_bytes(b"changed image budget fixture")
    limits_drift = diag.get_build_diagnostics(root, verify_policy=False)
    assert limits_drift["install"]["receipt_status"] == "mismatch"
    assert limits_drift["package"]["mismatch_paths"] == ["_hmb_image_limits.py"]
    limits_path.write_bytes(untouched[limits_path])
    guard_path = root / "_hmb_deletion_guard.py"
    guard_path.write_bytes(b"changed deletion guard fixture")
    guard_drift = diag.get_build_diagnostics(root, verify_policy=False)
    assert guard_drift["install"]["receipt_status"] == "mismatch"
    assert guard_drift["package"]["mismatch_paths"] == ["_hmb_deletion_guard.py"]
    guard_path.write_bytes(untouched[guard_path])
    basket_path = root / "_hmb_shot_basket.py"
    basket_path.write_bytes(b"changed basket fixture")
    basket_drift = diag.get_build_diagnostics(root, verify_policy=False)
    assert basket_drift["install"]["receipt_status"] == "mismatch"
    assert basket_drift["package"]["mismatch_paths"] == ["_hmb_shot_basket.py"]
    basket_path.write_bytes(untouched[basket_path])
    (root/"_hmb_common.py").write_bytes((ROOT/"_hmb_common.py").read_bytes())
    (root/"resources/agent/superwings12/hmb_agent_core.dat").write_bytes((ROOT/"resources/agent/superwings12/hmb_agent_core.dat").read_bytes())
    # Standalone signed verification must not initialize SDK/session modules or
    # produce bytecode in an otherwise empty diagnostic directory.
    paths_before = {str(path.relative_to(root)) for path in root.rglob("*")}
    standalone = diag.get_build_diagnostics(root)
    assert standalone["policy"]["signature_status"] == "verified"
    assert paths_before == {str(path.relative_to(root)) for path in root.rglob("*")}
    # A valid legacy SW signature cannot authorize either pending project.
    wrong_project = root / "resources/agent/Katuri8/hmb_agent_core.dat"
    wrong_project.write_bytes((ROOT/"resources/agent/superwings12/hmb_agent_core.dat").read_bytes())
    projects = {row["project_id"]: row for row in diag.get_build_diagnostics(root)["projects"]}
    assert projects["katuri8"]["signature_status"] == "invalid_or_verifier_unavailable"
    assert projects["katuri8"]["policy_version"] == ""
    wrong_project.write_bytes(untouched[wrong_project])
    (root/"_hmb_common.py").write_text("raise AssertionError('candidate trust code must never execute')", encoding="utf-8")
    assert diag.get_build_diagnostics(root)["policy"]["signature_status"] == "verified"
    for relative in ("_hmb_common.py", "resources/agent/superwings12/hmb_agent_core.dat"):
        (root/relative).write_bytes(untouched[root/relative])
    # Same version changed source bytes must be distinguishable and show only
    # a relative member identity, never source contents or machine paths.
    (root/"HMBSeedanceGeneration.py").write_bytes(b"secret fixture contents")
    tampered = diag.get_build_diagnostics(root, verify_policy=False)
    assert tampered["runtime"]["fingerprint_sha256"] != expected
    assert tampered["install"]["receipt_status"] == "mismatch"
    assert tampered["package"]["mismatch_paths"] == ["HMBSeedanceGeneration.py"]
    assert "secret fixture contents" not in json.dumps(tampered)
    assert str(root) not in json.dumps(tampered)
    (root/"HMBSeedanceGeneration.py").unlink()
    missing = diag.get_build_diagnostics(root, verify_policy=False)
    assert missing["runtime"]["fingerprint_sha256"] == ""
    assert missing["runtime"]["missing_paths"] == ["HMBSeedanceGeneration.py"]
    receipt["runtime_files"][0]["path"] = "../credential.json"
    (root/diag.RECEIPT_NAME).write_text(json.dumps(receipt), encoding="utf-8")
    assert diag.get_build_diagnostics(root, verify_policy=False)["install"]["receipt_status"] == "invalid"

# A genuine file-only Override retains the previous installer observation.
# Its hashes cannot authenticate the new release, and the diagnostic must not
# rewrite it or mistake expected version advancement for same-version drift.
with tempfile.TemporaryDirectory(prefix="hmb-build-override-") as directory:
    root = Path(directory)
    for name in runtime_paths:
        path = root/name; path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"old runtime " + name.encode())
    manifest_path = root/"griptape-nodes-library.json"
    manifest_path.write_text(json.dumps({"metadata":{"library_version":"0.8.9"}}), encoding="utf-8")
    rows = [{"path":name,"bytes":(root/name).stat().st_size,
             "sha256":hashlib.sha256((root/name).read_bytes()).hexdigest()}
            for name in pre_flow_window_paths if name not in {
                "_hmb_shot_basket.py", "_hmb_client_review_media.py", "_hmb_seedance_stock_request.py",
            }
            and not name.startswith(("resources/media-tools/", "_hmb_native_agent/"))]
    old_receipt = {"schema":"hmb-install-receipt","version":1,"release_version":"0.8.9",
                   "runtime_files":rows,"runtime_fingerprint_sha256":diag.inventory_fingerprint(rows)}
    receipt_path = root/diag.RECEIPT_NAME
    receipt_path.write_text(json.dumps(old_receipt), encoding="utf-8")
    saved_receipt = receipt_path.read_bytes()
    manifest_path.write_text(json.dumps({"metadata":{"library_version":"0.8.11"}}), encoding="utf-8")
    (root/"HMBSeedanceGeneration.py").write_bytes(b"new release runtime")
    updated = diag.get_build_diagnostics(root, verify_policy=False)
    assert updated["library_version"] == "0.8.11"
    assert updated["install"]["receipt_status"] == "historical_record"
    assert updated["install"]["recorded_library_version"] == "0.8.9"
    assert updated["package"]["verification_status"] == "not_checked"
    assert receipt_path.read_bytes() == saved_receipt
    basket = root / "_hmb_shot_basket.py"
    previous_rows = rows + [{"path": basket.name, "bytes": basket.stat().st_size,
                             "sha256": hashlib.sha256(basket.read_bytes()).hexdigest()}]
    previous = dict(old_receipt, runtime_files=previous_rows,
                    runtime_fingerprint_sha256=diag.inventory_fingerprint(previous_rows))
    receipt_path.write_text(json.dumps(previous), encoding="utf-8")
    assert diag.get_build_diagnostics(root, verify_policy=False)["install"]["receipt_status"] == "historical_record"
    pre_stock_rows = [{"path": name, "bytes": (root / name).stat().st_size,
                       "sha256": hashlib.sha256((root / name).read_bytes()).hexdigest()}
                      for name in pre_flow_window_paths if name != "_hmb_seedance_stock_request.py"]
    pre_stock = dict(old_receipt, runtime_files=pre_stock_rows,
                     runtime_fingerprint_sha256=diag.inventory_fingerprint(pre_stock_rows))
    receipt_path.write_text(json.dumps(pre_stock), encoding="utf-8")
    assert diag.get_build_diagnostics(root, verify_policy=False)["install"]["receipt_status"] == "historical_record"
    old_receipt["release_version"] = "0.8.11"
    receipt_path.write_text(json.dumps(old_receipt), encoding="utf-8")
    assert diag.get_build_diagnostics(root, verify_policy=False)["install"]["receipt_status"] == "invalid"
    # An unobserved future version is not a historical update record.
    old_receipt["release_version"] = "0.8.13"
    receipt_path.write_text(json.dumps(old_receipt), encoding="utf-8")
    assert diag.get_build_diagnostics(root, verify_policy=False)["install"]["receipt_status"] == "invalid"
    manifest_path.write_text(json.dumps({"metadata":{"library_version":"1.0.25"}}), encoding="utf-8")
    for recorded_version, historical_paths in (("1.0.15", pre_flow_window_paths), ("1.0.24", pre_reference_preview_paths),
                                              ("1.0.24", pre_ui_font_paths)):
        historical_rows = [{"path":name,"bytes":(root / name).stat().st_size,
                            "sha256":hashlib.sha256((root / name).read_bytes()).hexdigest()}
                           for name in historical_paths]
        recent = dict(old_receipt, release_version=recorded_version, runtime_files=historical_rows,
                      runtime_fingerprint_sha256=diag.inventory_fingerprint(historical_rows))
        receipt_path.write_text(json.dumps(recent), encoding="utf-8")
        observed = diag.get_build_diagnostics(root, verify_policy=False)
        assert observed["install"]["receipt_status"] == "historical_record"
        assert observed["install"]["recorded_library_version"] == recorded_version
        recent["release_version"] = "1.0.25"
        receipt_path.write_text(json.dumps(recent), encoding="utf-8")
        assert diag.get_build_diagnostics(root, verify_policy=False)["install"]["receipt_status"] == "invalid"

# Real production signed DAT verification is read-only and does not synchronize
# the external Manager. An invalid signature must never become "verified".
before = (ROOT/"resources/agent/superwings12/hmb_agent_core.dat").read_bytes()
actual = diag.get_build_diagnostics(ROOT)
assert actual["policy"]["signature_status"] == "verified", actual["policy"]
project_status = {row["project_id"]: row for row in actual["projects"]}
assert project_status["superwings12"]["signature_status"] == "verified"
assert project_status["katuri8"]["signature_status"] == "verified"
signed_katuri = packager.verify_signed_agent_policy_bytes(
    (ROOT / "resources/agent/katuri8/hmb_agent_core.dat").read_bytes(), "katuri8",
)
assert project_status["katuri8"]["policy_version"] == signed_katuri["final_policy_version"]
assert project_status["katuri8"]["envelope_sha256"] != project_status["superwings12"]["envelope_sha256"]
for project_id in ("dinoster5",):
    assert project_status[project_id]["status"] == "pending"
    assert project_status[project_id]["signature_status"] == "unavailable"
    assert project_status[project_id]["policy_version"] == ""
    assert project_status[project_id]["envelope_sha256"] == ""
assert before == (ROOT/"resources/agent/superwings12/hmb_agent_core.dat").read_bytes()
with mock.patch.object(diag, "_verify_policy", side_effect=ValueError("private decoded source")):
    invalid = diag.get_build_diagnostics(ROOT)
    assert invalid["policy"]["signature_status"] == "invalid_or_verifier_unavailable"
    assert "private decoded source" not in json.dumps(invalid)

# Execute only the installer fingerprint function, never the installer body or
# any install/move operation. Case/underscore ordering must match Python's
# ordinal ordering regardless of PowerShell culture.
if os.name == "nt":
    shell = shutil.which("pwsh") or shutil.which("powershell")
    assert shell, "Windows PowerShell parser required"
    rows = [{"path": "_hmb_review.py", "bytes": 1, "sha256": "a"*64},
            {"path": "HMBAgentLibrary.py", "bytes": 2, "sha256": "b"*64},
            {"path": "resources/agent/superwings12/hmb_agent_core.dat", "bytes": 3, "sha256": "c"*64}]
    command = r"""
$errors = $null; $tokens = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($args[0], [ref]$tokens, [ref]$errors)
if ($errors.Count -ne 0) { throw 'Installer parse errors' }
$definition = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Get-HmbInventoryFingerprint' }, $true)
Invoke-Expression $definition.Extent.Text
$rows = @([pscustomobject]@{path='_hmb_review.py';bytes=1;sha256=('a'*64)}, [pscustomobject]@{path='HMBAgentLibrary.py';bytes=2;sha256=('b'*64)}, [pscustomobject]@{path='resources/agent/superwings12/hmb_agent_core.dat';bytes=3;sha256=('c'*64)})
Get-HmbInventoryFingerprint -Items $rows
"""
    # Use environment for the fixed local file path, avoiding shell-built path
    # expressions and PowerShell -Command trailing argument interpretation.
    command = command.replace("$args[0]", "$env:HMB_INSTALLER_PARSE_PATH")
    env = dict(os.environ, HMB_INSTALLER_PARSE_PATH=str(ROOT/"Install_HMB_GP_Production.ps1"))
    completed = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", command],
                               env=env, text=True, encoding="utf-8", capture_output=True, check=True)
    assert completed.stdout.strip() == diag.inventory_fingerprint(rows), completed.stdout
print("HMB build diagnostics regression: PASS (observed bytes, same-version drift, unsigned receipt, signed policy, no writes)")
