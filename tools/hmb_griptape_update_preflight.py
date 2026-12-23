"""Run HMB upgrade checks against a staged Windows Desktop distribution."""

from __future__ import annotations

import argparse
from email.parser import BytesParser
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from audit_regression_coverage import classify_result, redirect_test_outputs
from hmb_editor_0130_header import HEADER_SOURCE
from hmb_review_upstream import REVIEWED_DESKTOP_COMPONENTS
from hmb_rodong_editor_0130 import STOCK_SHA256, build
from package_runtime_release import RUNTIME_INSTALL_FILES, WIDGET_FILES, parity_normalized_source_data, validate_widget_declarations
from restore_rodong_local_editor import EDITOR_1302, EDITOR_1303, EDITOR_1320, EDITOR_1350, EDITOR_1360, editor_profile, entry_for_overlay, stock_entry_from_active


ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "resources/tests"
PYTHON_ROOT = Path("resources/engine-bundle/python")
DESKTOP_NAME = "griptape-nodes-desktop.exe"
DESKTOP_SMOKE_SCHEMA = "hmb-griptape-desktop-smoke/v1"
DESKTOP_SMOKE_CHECKS = (
    "desktop_started",
    "workflow_connections_restored",
    "workflow_saved_closed_reopened",
    "connected_node_deletion_protected",
    "same_launcher_after_rollback",
)
STOCK_EDITOR_ASSET = "index-B4peacnU.js"
EDITOR_0130_FIXTURES = {
    STOCK_EDITOR_ASSET: STOCK_SHA256,
    "EngineContext-B0JaCG1N.js": "0eac023d9df0796c79a038ea8c37415fc7c97afb979bc7aa58bc730d1672e5e6",
    "react-Cwox1F5v.js": "0922625a90900001152ac5899de0daf62230d0c18bc54979e9cccb50dad13750",
    "rolldown-runtime-DSDNlrLa.js": "9642411c8411b70e62cea3e38c4093f5fcd4419ec151356d87dc835062db7b69",
    "index-CU0rDeoz.css": "0b9f857574a87b404d107677bd21a5d5cd1fb28f130385d62300e3055017fda9",
}
EDITOR_1302_FIXTURES = {
    EDITOR_1302.bundle: EDITOR_1302.stock_digest,
    "EngineContext-B0JaCG1N.js": "6ea1e20cb6cb2c728f44bf8bb50253bd55e5f99a68ea5b805b2b474d9b647d06",
    "react-Cwox1F5v.js": "aae8144f8b0ba979cc255ad06f3b408c81bab69bf96667fedeeb15f81ace14af",
    "rolldown-runtime-DSDNlrLa.js": "9642411c8411b70e62cea3e38c4093f5fcd4419ec151356d87dc835062db7b69",
    "index-CAsWDvO5.css": "55da1d3d58b3e0cd274255adbe4981a82af11960de6cf441283f00dbb63aafac",
}
EDITOR_1303_FIXTURES = {
    EDITOR_1303.bundle: EDITOR_1303.stock_digest,
    "EngineContext-Dn3QR2Uz.js": "23363c57131e015d00833ea9f86f2c1995cc714f56994fb899ceacdb57899a17",
    "react-Cwox1F5v.js": "fda3fe1ed97f70bc23018eac1c326c8a9f77ebaba073d2202928751b92d76d16",
    "rolldown-runtime-DSDNlrLa.js": "9642411c8411b70e62cea3e38c4093f5fcd4419ec151356d87dc835062db7b69",
    "index-B032WlhJ.css": "bd05e77301d87bf2bc9c688bbc0f94a8db46675b4c94e275c06fe4faf9752444",
}
EDITOR_1320_FIXTURES = {
    EDITOR_1320.bundle: EDITOR_1320.stock_digest,
    "EngineContext-D-bkzERZ.js": "9397d0eb000091df7cff271b54a5c306dc3924dbdfaa36be32d3f88842ed2f71",
    "react-Cwox1F5v.js": "b634f2b5dcdeed26c869f67f077f88051df6da9ce5de3a32a96f0820ec01ae3f",
    "rolldown-runtime-DSDNlrLa.js": "9642411c8411b70e62cea3e38c4093f5fcd4419ec151356d87dc835062db7b69",
    "index-BQL8JrHF.css": "966abada52c3d0d45325367b32e1bafbff4181f501a90387684baa0c0eafad5c",
}
EDITOR_1350_FIXTURES = {
    EDITOR_1350.bundle: EDITOR_1350.stock_digest,
    "EngineContext-11UKcWTI.js": "a8c1f81a2c05a83beefa2b60bb52de591439f39180ed47a7470319cf1b49ccb4",
    "react-Cwox1F5v.js": "75be53fee0f1e0ebc02de27ba95f29533fa94716244aec8565e44c48535c2238",
    "rolldown-runtime-DSDNlrLa.js": "9642411c8411b70e62cea3e38c4093f5fcd4419ec151356d87dc835062db7b69",
    "index-D_cV-_CO.css": "bf8e99bc0fe2d5a956bef64526c003b6b59b01c60dcb5c6446f40fb40cda7869",
}
# Desktop 0.35 bundles React and the engine context into the main module.
EDITOR_1360_FIXTURES = {
    EDITOR_1360.bundle: EDITOR_1360.stock_digest,
    "index-BQiMChkS.css": "544714bf86e0478f6685cd0c347186491c92f14a118603a45dcd30e671c53b68",
}
# Historical editor wheels remain regression fixtures independently of Desktop support.
EDITOR_FIXTURES = {
    "0.130.0": EDITOR_0130_FIXTURES,
    "0.130.2": EDITOR_1302_FIXTURES,
    "0.130.3": EDITOR_1303_FIXTURES,
    "0.132.0": EDITOR_1320_FIXTURES,
    "0.135.0": EDITOR_1350_FIXTURES,
    "0.136.0": EDITOR_1360_FIXTURES,
}
REVIEWED_HOSTS = {
    (sdk, editor): (engine, EDITOR_FIXTURES[editor])
    for sdk, engine, editor in REVIEWED_DESKTOP_COMPONENTS.values()
}
HEADER_CHECK = "HMB_Editor_0130_Integrated_Header_Regression.mjs"
DELETION_CHECK = "HMB_Native_Stock_Deletion_Safety_Browser_Regression.mjs"
WHEEL_CHECK = "HMB_Widget_Selected_Wheel_Browser_Regression.mjs"
IMAGE_LOADER_CHECK = "HMB_Image_Loader_Widget_Regression.mjs"
WORKFLOW_SCOPED_EDITOR_VERSIONS = frozenset(("0.132.0", "0.135.0", "0.136.0"))
CHECKS = (
    ("HMB_Library_Lifecycle_Order_Host_Regression.py", {}),
    ("HMB_CGT_Own_Task_Regression.py", {}),
    ("HMB_CGT_Thumbnail_Bridge_Mount_Host_Regression.py", {}),
    ("HMB_Image_Generation_Protocol_Regression.py", {}),
    ("HMB_Image_Generation_Host_Regression.py", {}),
    ("HMB_CGT_Work_Start_Node_Regression.py", {}),
    ("HMB_Common_Connection_Management_Host_Regression.py", {}),
    ("HMB_Connected_Deletion_Guard_Host_Regression.py", {}),
    ("HMB_Prompt_Save_Roundtrip_Host_Regression.py", {}),
    ("HMB_Prompt_Scoped_Snapshot_Cold_Reload_Host_Regression.py", {}),
    ("HMB_Picker_Prompt_Agent_Live_Host_Regression.py", {}),
    ("HMB_Page_Only_Shot_Switch_Host_Regression.py", {}),
    ("HMB_Agent_Shot_Switch_Native_Host_Regression.py", {}),
    ("HMB_Analysis_Agent_Save_Reopen_Host_Regression.py", {}),
    ("HMB_Seedance_Execution_Mode_Host_Regression.py", {}),
    ("HMB_Sound_Automatic_Chain_Host_Regression.py", {}),
    ("HMB_Sound_Delta_Transport_Host_Regression.py", {}),
    ("HMB_Finish_Multishot_Consolidation_Host_Regression.py", {}),
    ("HMB_Image_Asset_Project_Root_Relocation_Regression.py", {}),
    ("HMB_ImageAsset_First_Paint_Regression.py", {}),
    ("HMB_Image_Asset_Staged_Loading_Regression.py", {}),
    ("HMB_Workflow_Context_Snapshot_Guard_Host_Regression.py", {}),
    ("HMB_Image_Bash_Host_Regression.py", {}),
    ("HMB_Image_Bash_Performance_Regression.py", {}),
    ("HMB_Image_Bash_Apply_Readiness_Host_Regression.py", {
        "HMB_BASH_APPLY_READINESS_REPORT_DIR": "bash", "HMB_BASH_APPLY_WORKER_REPORT_DIR": "bash-worker",
    }),
)
BROWSER_CHECKS = (
    HEADER_CHECK,
    DELETION_CHECK,
    WHEEL_CHECK,
    "HMB_Image_Asset_Authority_Lifecycle_Regression.mjs",
    IMAGE_LOADER_CHECK,
    "HMB_Image_Bash_Owned_Editor_Browser_Regression.mjs",
    "HMB_CGT_Hierarchy_Widget_Regression.mjs",
    "HMB_Analysis_Agent_Widget_Regression.mjs",
    "HMB_Agent_Immediate_Page_Widget_Regression.mjs",
    "HMB_Library_Prepared_Switch_Regression.mjs",
    "HMB_Other_Widget_Stale_Shot_Echo_Regression.mjs",
    "HMB_Color_LUT_Web_Upload_Widget_Regression.mjs",
    "HMB_Finish_Look_Widget_Regression.mjs",
    "HMB_Prompt_Asset_Selection_Lifecycle_Regression.mjs",
    "HMB_Seedance_Render_Preflight_Regression.mjs",
    "HMB_Seedance_Cold_Surface_Regression.mjs",
    "HMB_Sound_Library_Regression.mjs",
    "HMB_VideoPicker_View_Transition_Lifecycle_Regression.mjs",
    "HMB_Shot_Basket_Creation_Widget_Regression.mjs",
)

INDEPENDENCE_CHECK = "verify_hmb_local_independence.py"
WORKFLOW_SCOPED_CHECKS = (
    ("HMB_Widget_Restore_Regression.py", {}),
    (INDEPENDENCE_CHECK, {}),
    ("HMB_Desktop031_Workflow_Envelope_Host_Regression.py", {}),
    ("HMB_Seedance_Standalone_Host_Regression.py", {}),
    ("HMB_Agent_Model_Identity_Host_Regression.py", {}),
    ("HMB_Real_Standard_Agent_Boundary_Regression.py", {}),
    ("HMB_Agent_Shot_Failure_Isolation_Host_Regression.py", {}),
    ("HMB_Shot_Routing_Five_Shot_Local_Failure_Host_Regression.py", {}),
    ("HMB_Sound_Wire_Chain_Host_Regression.py", {}),
    ("HMB_Shot_Basket_Host_Regression.py", {}),
)
WORKFLOW_SCOPED_BROWSER_CHECKS = ("HMB_Editor_0132_Rodong_Launch_Regression.mjs",)

# A release must cover every shipped library, including Local-only nodes.
LIBRARY_CHECKS = {
    "HMBImageAssetLibrary": "HMB_Image_Asset_Authority_Lifecycle_Regression.mjs",
    "HMBVideoPickerLibrary": "HMB_Picker_Prompt_Agent_Live_Host_Regression.py",
    "HMBPromptLibrary": "HMB_Prompt_Scoped_Snapshot_Cold_Reload_Host_Regression.py",
    "HMBAgentLibrary": "HMB_Agent_Immediate_Page_Widget_Regression.mjs",
    "HMBAnalysisAgent": "HMB_Analysis_Agent_Save_Reopen_Host_Regression.py",
    "HMBSeedanceGeneration": "HMB_Seedance_Execution_Mode_Host_Regression.py",
    "HMBImageGeneration": "HMB_Image_Generation_Protocol_Regression.py",
    "HMBSoundLibrary": "HMB_Sound_Automatic_Chain_Host_Regression.py",
    "HMBFinishLookLibrary": "HMB_Finish_Multishot_Consolidation_Host_Regression.py",
    "HMBColorLUTLibrary": "HMB_Color_LUT_Web_Upload_Widget_Regression.mjs",
    "HMBImageBash": "HMB_Image_Bash_Apply_Readiness_Host_Regression.py",
    "HMBImageLoader": IMAGE_LOADER_CHECK,
}
# The drop-only Loader has its own native port and preview checks. It has no
# public library header or selected-wheel viewport.
PUBLIC_LIBRARY_NODES = LIBRARY_CHECKS.keys() - {"HMBImageLoader"}
DESKTOP_WIDGETS = WIDGET_FILES.keys() - {
    "HMBImageAssetThumbnailPatchBridgeWidget", "HMBVideoPickerCommandBridgeWidget",
}
WHEEL_WIDGETS = DESKTOP_WIDGETS - {"HMBImageLoaderWidget"}
OUT_ARGUMENT_CHECKS = frozenset((
    "HMB_Workflow_Context_Snapshot_Guard_Host_Regression.py",
    "HMB_Connected_Deletion_Guard_Host_Regression.py", "HMB_Common_Connection_Management_Host_Regression.py",
    "HMB_Page_Only_Shot_Switch_Host_Regression.py", "HMB_Analysis_Agent_Save_Reopen_Host_Regression.py",
    "HMB_Seedance_Execution_Mode_Host_Regression.py",
    "HMB_Sound_Automatic_Chain_Host_Regression.py",
    "HMB_Shot_Routing_Five_Shot_Local_Failure_Host_Regression.py",
    "HMB_Sound_Wire_Chain_Host_Regression.py", "HMB_Shot_Basket_Host_Regression.py",
))


def check_inventory() -> dict[str, str]:
    names = [name for name, _ in CHECKS + WORKFLOW_SCOPED_CHECKS] + list(BROWSER_CHECKS + WORKFLOW_SCOPED_BROWSER_CHECKS)
    if len(names) != len(set(names)) or set(LIBRARY_CHECKS.values()) - set(names):
        raise ValueError("Upgrade check coverage is duplicate or incomplete")
    for name in names:
        directory = ROOT / "tools" if name == INDEPENDENCE_CHECK else TESTS
        if not (directory / name).is_file():
            raise ValueError(f"Missing mandatory upgrade check: {name}")
    descriptor = json.loads((ROOT / "griptape-nodes-library.json").read_bytes())
    shipped = {item["class_name"] for item in descriptor["nodes"]}
    if shipped != set(LIBRARY_CHECKS):
        raise ValueError(f"Library check coverage differs from shipped nodes: {sorted(shipped ^ set(LIBRARY_CHECKS))}")
    validate_widget_declarations(descriptor)
    return dict(LIBRARY_CHECKS)


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def inspect_editor_fixtures(assets: Path, fixtures=None) -> dict[str, str]:
    fixtures = EDITOR_0130_FIXTURES if fixtures is None else fixtures
    for name, expected_sha in fixtures.items():
        if digest(assets / name) != expected_sha:
            raise ValueError(f"Editor asset does not match the reviewed distribution: {name}")
    return dict(fixtures)


def version(site: Path, package: str) -> str:
    metadata, = site.glob(f"{package}-*.dist-info/METADATA")
    return BytesParser().parsebytes(metadata.read_bytes(), headersonly=True)["Version"]


SOURCE_TREE_IGNORED_DIRECTORIES = frozenset({".git", ".venv", "__pycache__", "node_modules", "reports"})
SOURCE_TREE_SUFFIXES = frozenset({".py", ".js", ".json", ".mjs"})


def source_inventory_digest(files: list[tuple[str, str]]) -> str:
    return sha256(json.dumps(sorted(files), separators=(",", ":")).encode()).hexdigest()


def source_tree_digest(root: Path) -> str:
    """Detect same-version SDK/Standard changes, without hashing caches or media."""
    files = []
    for directory, subdirs, names in os.walk(root):
        subdirs[:] = [name for name in subdirs if name not in SOURCE_TREE_IGNORED_DIRECTORIES]
        for name in names:
            path = Path(directory) / name
            if path.suffix in SOURCE_TREE_SUFFIXES:
                files.append((path.relative_to(root).as_posix(), digest(path)))
    if not files:
        raise ValueError(f"No runtime source files in {root}")
    return source_inventory_digest(files)


def desktop_distribution(candidate: Path) -> dict[str, str]:
    path = candidate / "sq.version"
    try:
        details = ElementTree.parse(path).find("{*}metadata")
    except ElementTree.ParseError as exc:
        raise ValueError("Invalid Desktop distribution metadata") from exc
    if details is None or details.findtext("{*}id") != "ai.griptape.nodes.desktop":
        raise ValueError("Desktop distribution metadata does not identify Griptape")
    release = details.findtext("{*}version", "").strip()
    channel = details.findtext("{*}channel", "").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", release) or not channel:
        raise ValueError("Desktop distribution metadata is missing its stable version or channel")
    return {"version": release, "channel": channel, "metadata_sha256": digest(path)}


def standard_identity(standard: Path) -> dict[str, str]:
    manifest = standard / "griptape_nodes_library.json"
    version = json.loads(manifest.read_bytes())["metadata"]["library_version"]
    if not isinstance(version, str) or not version.strip():
        raise ValueError("Standard Library manifest is missing its version")
    return {"version": version, "manifest_sha256": digest(manifest), "source_sha256": source_tree_digest(standard)}


def inspect_candidate(candidate: Path, *, header_source: Path = HEADER_SOURCE) -> dict:
    site = candidate / PYTHON_ROOT / "Lib/site-packages"
    sdk = version(site, "griptape_nodes")
    editor_version = version(site, "griptape_nodes_editor_dist")
    if (sdk, editor_version) not in REVIEWED_HOSTS:
        raise ValueError(f"Unreviewed SDK/Editor pair: {sdk}/{editor_version}")
    expected_engine, fixtures = REVIEWED_HOSTS[sdk, editor_version]
    engine = version(site, "griptape_nodes_engine")
    if engine != expected_engine:
        raise ValueError(f"Unreviewed Griptape Nodes engine: {engine}; expected {expected_engine}")
    desktop = desktop_distribution(candidate)
    if (desktop["channel"] != "win-x64-stable" or
            REVIEWED_DESKTOP_COMPONENTS.get(desktop["version"]) != (sdk, engine, editor_version)):
        raise ValueError(f"Unsupported Desktop or mismatched components: {desktop['version']} / {sdk} / {engine} / {editor_version}")
    editor = site / "griptape_nodes_editor_dist/editor"
    entry = editor / "index-editor.html"
    fixture_sha = inspect_editor_fixtures(editor / "assets", fixtures)
    stock = editor / "assets" / editor_profile((editor / "index-editor.html").read_bytes()).bundle
    patched_sha = sha256(build(stock.read_bytes(), header_source=header_source)).hexdigest()
    patched = stock.with_name(f"index-hmb-rodong-{patched_sha[:16]}.js")
    html = entry.read_bytes()
    stock_html = stock_entry_from_active(html, patched.name)
    if html == stock_html:
        active = stock
    elif html == entry_for_overlay(stock_html, patched.name):
        active = patched
        if digest(active) != patched_sha:
            raise ValueError("HMB Editor asset differs from the reviewed build")
    else:
        raise ValueError("Editor entry does not reference a reviewed asset")
    files = [candidate / DESKTOP_NAME, candidate / "resources/app.asar",
             candidate / PYTHON_ROOT / "python.exe", entry, active]
    return {"desktop": desktop, "sdk": sdk, "engine": engine,
            "editor": editor_version, "editor_overlay": active == patched,
            "editor_fixture_sha256": fixture_sha, "compiled_overlay_sha256": patched_sha,
            "sdk_source_sha256": source_tree_digest(site / "griptape_nodes"),
            "files_sha256": {path.relative_to(candidate).as_posix(): digest(path) for path in files}}


def isolated_environment(folder: Path, standard: Path, editor: Path) -> dict[str, str]:
    env = {key: os.environ[key] for key in ("SystemRoot", "SystemDrive", "WINDIR", "COMSPEC", "PATH", "PATHEXT")
           if key in os.environ}
    for key in ("APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME",
                "XDG_CACHE_HOME", "GTN_ENGINE_CONFIG_DIR", "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR",
                "GTN_CONFIG_WORKSPACE_DIRECTORY"):
        path = folder / key.lower()
        path.mkdir()
        env[key] = str(path)
    home = folder / "home"
    home.mkdir()
    env.update(USERPROFILE=str(home), HOME=str(home), PYTHONUTF8="1",
               PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1",
               HMB_GRIPTAPE_STANDARD_LIBRARY_PATH=str(standard), HMB_IMAGE_BASH_STANDARD_LIBRARY_PATH=str(standard),
               HMB_STANDARD_LIBRARY_ROOT=str(standard),
               HMB_IMAGE_BASH_EDITOR_BUNDLE_PATH=str(editor))
    env["TMPDIR"] = env["TEMP"]
    redirect_test_outputs(env, folder)
    return env


def product_digest() -> str:
    manifest = ROOT / "griptape-nodes-library.json"
    entries = json.loads(manifest.read_bytes())
    files = {manifest, *ROOT.glob("*.py"), *Path(__file__).parent.glob("*.py")}
    files.update(path for path in (ROOT / "_hmb_native_agent").rglob("*")
                 if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc")
    files.update(ROOT / item["path"] for item in entries.get("widgets", []))
    # Host-specific checks also import fixtures from other regression scripts.
    files.update(path for path in TESTS.iterdir() if path.suffix in {".py", ".mjs", ".cjs"})
    files.update(path for path in (ROOT / "resources/editor").iterdir() if path.is_file())
    inventory = {path.relative_to(ROOT).as_posix(): digest(path) for path in sorted(files)}
    return sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()


def runtime_source_digest(root: Path = ROOT) -> str:
    inventory = {
        name: sha256(parity_normalized_source_data(name, (root / name).read_bytes())).hexdigest()
        for name in RUNTIME_INSTALL_FILES
    }
    return sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()


def validate_deletion_evidence(proof: Path, stock_sha: str = STOCK_SHA256) -> None:
    report = json.loads(proof.read_bytes())
    if (not isinstance(report, dict)
            or report.get("schema") != "hmb-native-stock-deletion-safety/v1"
            or report.get("passed") is not True
            or report.get("editor_source_sha256") != stock_sha
            or not isinstance(report.get("cases"), list)
            or "editor_0130_link_identity_and_checked_deletion" not in report["cases"]
            or report.get("paid_calls") != 0
            or report.get("live_app_calls") != 0
            or report.get("external_requests") != 0):
        raise ValueError("Editor 0.130 deletion safety evidence is incomplete")


def validate_header_evidence(proof: Path, header_sha: str, stock_sha: str = STOCK_SHA256) -> None:
    report = json.loads(proof.read_bytes())
    if (not isinstance(report, dict)
            or report.get("passed") is not True
            or report.get("editor_source_sha256") != stock_sha
            or report.get("header_sha256") != header_sha
            or report.get("integrated_headers") != len(PUBLIC_LIBRARY_NODES)):
        raise ValueError("Editor 0.130 integrated header evidence is incomplete")


def validate_wheel_evidence(proof: Path, stock_sha: str) -> None:
    report = json.loads(proof.read_bytes())
    expected_hashes = {WIDGET_FILES[name]: digest(ROOT / WIDGET_FILES[name]) for name in WHEEL_WIDGETS}
    if (not isinstance(report, dict) or report.get("passed") is not True
            or report.get("editor_sha256") != stock_sha or report.get("widget_sha256") != expected_hashes
            or report.get("paid_calls") != 0 or report.get("external_requests") != 0
            or report.get("errors") != []):
        raise ValueError("Wheel evidence differs from the tested Editor or widgets")
    cases = report.get("cases")
    required = {"only_selected", "middle_pan", "selected_viewport_outline_without_reflow",
                "unmount_releases_outline", "four_edges_visible_in_pixels"}
    if (not isinstance(cases, dict) or cases.keys() != WHEEL_WIDGETS
            or any(not isinstance(checks, dict) or not required.issubset(checks)
                   or any(passed is not True for passed in checks.values()) for checks in cases.values())):
        raise ValueError("Wheel evidence is missing a passing visible-widget interaction")
    if (cases["HMBImageAssetLibraryWidget"].get("refresh_keeps_same_grid_only") is not True
            or cases["HMBPromptLibraryScopedBindingWidget"].get("prompt_wheel_over_select_scrolls_table_with_value_preserved") is not True):
        raise ValueError("Wheel evidence is missing the catalog refresh or Prompt selection check")


def desktop_evidence_scope(host: dict, standard: dict, hmb_source_sha256: str, hmb_runtime_sha256: str) -> dict:
    # The stock and HMB-patched copies can have different HTML entries. Their
    # actual exe and app content, SDK, reviewed assets and built overlay must match.
    return {
        "desktop": host["desktop"],
        "application_sha256": {name: host["files_sha256"][name]
                               for name in (DESKTOP_NAME, "resources/app.asar", (PYTHON_ROOT / "python.exe").as_posix())},
        "sdk": host["sdk"],
        "sdk_source_sha256": host["sdk_source_sha256"],
        "engine": host["engine"],
        "editor": host["editor"],
        "editor_fixture_sha256": host["editor_fixture_sha256"],
        "compiled_overlay_sha256": host["compiled_overlay_sha256"],
        "standard": standard,
        "hmb_source_sha256": hmb_source_sha256,
        "hmb_runtime_source_sha256": hmb_runtime_sha256,
    }


def validate_desktop_evidence(proof: Path, scope: dict) -> tuple[dict, str]:
    raw = proof.read_bytes()
    receipt = json.loads(raw)
    if (not isinstance(receipt, dict) or receipt.get("schema") != DESKTOP_SMOKE_SCHEMA
            or receipt.get("scope") != scope):
        raise ValueError("Desktop smoke evidence differs from the tested release or host")
    steps = receipt.get("checks")
    nodes = receipt.get("registered_node_types")
    widgets = receipt.get("tested_widgets")
    installation = receipt.get("installation")
    if (not isinstance(steps, dict) or any(steps.get(name) is not True for name in DESKTOP_SMOKE_CHECKS)
            or not isinstance(nodes, list) or any(not isinstance(name, str) for name in nodes)
            or sorted(nodes) != sorted(LIBRARY_CHECKS)
            or not isinstance(widgets, list) or any(not isinstance(name, str) for name in widgets)
            or sorted(widgets) != sorted(DESKTOP_WIDGETS)
            or not isinstance(installation, dict) or installation.get("mode") != "all"
            or installation.get("runtime_source_sha256") != scope["hmb_runtime_source_sha256"]
            or not isinstance(installation.get("manifest_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", installation["manifest_sha256"])
            or type(receipt.get("paid_calls")) is not int or receipt["paid_calls"] != 0):
        raise ValueError("Desktop smoke evidence is missing required no-render interactions")
    return receipt, sha256(raw).hexdigest()


def required_check_outcome(code: int, log: Path) -> int | str:
    if code:
        return code
    output = log.read_text(encoding="utf-8", errors="replace")
    status, reason = classify_result({"required": True}, code, output)
    return 0 if status == "passed" else reason


def run(candidate: Path, standard: Path, output: Path, node: str, legacy_editor_fixture: Path | None = None,
        *, header_source: Path = HEADER_SOURCE, desktop_evidence: Path | None = None) -> int:
    # The caller owns output. Only our fresh child contains disposable profiles,
    # workflow copies, compiled bundles and screenshots.
    with TemporaryDirectory(prefix="qa-", dir=output) as scratch:
        return _run_checks(candidate, standard, Path(scratch).resolve(), output, node,
                           legacy_editor_fixture, header_source, desktop_evidence)


def _run_checks(candidate: Path, standard: Path, output: Path, receipts: Path, node: str,
                legacy_editor_fixture: Path | None, header_source: Path, desktop_evidence: Path | None) -> int:
    expected = {name for name, _ in CHECKS} | set(BROWSER_CHECKS)
    result = {"candidate": str(candidate), "status": "BLOCKED", "checks": {}, "desktop_interaction_checked": False,
              "activation_approved": False, "release_ready": False, "mandatory_checks": sorted(expected)}
    try:
        result["library_checks"] = check_inventory()
        result["header_source"] = str(header_source)
        result["header_source_sha256"] = digest(header_source)
        result["identity"] = inspect_candidate(candidate, header_source=header_source)
        host_checks = CHECKS
        browser_checks = BROWSER_CHECKS
        if result["identity"]["editor"] in WORKFLOW_SCOPED_EDITOR_VERSIONS:
            host_checks += WORKFLOW_SCOPED_CHECKS
            browser_checks += WORKFLOW_SCOPED_BROWSER_CHECKS
            expected = {name for name, _ in host_checks} | set(browser_checks)
            result["mandatory_checks"] = sorted(expected)
        result["hmb_source_sha256"] = product_digest()
        result["hmb_runtime_source_sha256"] = runtime_source_digest()
        result["standard"] = standard_identity(standard)
        result["standard_manifest_sha256"] = result["standard"]["manifest_sha256"]
        result["standard_source_sha256"] = result["standard"]["source_sha256"]
        result["desktop_evidence_scope"] = desktop_evidence_scope(
            result["identity"], result["standard"], result["hmb_source_sha256"], result["hmb_runtime_source_sha256"],
        )
        python = candidate / PYTHON_ROOT / "python.exe"
        editor = python.parent / "Lib/site-packages/griptape_nodes_editor_dist/editor"
        # Compile into evidence only. Never modify a staged or active Desktop to run a test.
        reviewed_header = output / "reviewed-header.js"
        editor_entry = (editor / "index-editor.html").read_bytes()
        stock = editor / "assets" / editor_profile(editor_entry).bundle
        reviewed_header.write_bytes(build(stock.read_bytes(), header_source=header_source))
        result["tested_header_sha256"] = digest(reviewed_header)
        if result["tested_header_sha256"] != result["identity"]["compiled_overlay_sha256"]:
            raise ValueError("Compiled Editor overlay differs from the inspected candidate")
        overlay_name = f"index-hmb-rodong-{result['tested_header_sha256'][:16]}.js"
        reviewed_stock_entry = output / "reviewed-stock-entry.html"
        reviewed_stock_entry.write_bytes(stock_entry_from_active(editor_entry, overlay_name))
        result["reviewed_stock_entry_sha256"] = digest(reviewed_stock_entry)
        if legacy_editor_fixture is not None:
            result["legacy_fixture_sha256"] = digest(legacy_editor_fixture)
        bundled_node_modules = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"
        for script, reports in host_checks:
            folder = output / Path(script).stem
            folder.mkdir()
            env = isolated_environment(folder, standard, editor)
            env.update({key: str(folder / name) for key, name in reports.items()})
            with (folder / "test.log").open("wb") as log:
                try:
                    command = [str(python), "-B", str(TESTS / script)]
                    if script == INDEPENDENCE_CHECK:
                        # Use the candidate SDK and isolated homes. Reopen every
                        # node before testing the actual restored widget controls.
                        env.update({key: os.environ[key] for key in ("USERPROFILE", "LOCALAPPDATA", "APPDATA")})
                        env.update(NODE_PATH=os.environ.get("NODE_PATH", str(bundled_node_modules)),
                                   HMB_REVIEWED_SDK_VERSION=result["identity"]["sdk"])
                        command = [str(python), "-I", "-B", "-X", "utf8", str(ROOT / "tools" / script),
                                   "--desktop", str(candidate), "--library", str(ROOT), "--out", str(folder),
                                   "--stage-overlay", str(reviewed_header), "--widgets-only", "--node", node]
                    if script in OUT_ARGUMENT_CHECKS:
                        command += ["--out", str(folder / "evidence")]
                    check = subprocess.run(command, cwd=folder, env=env,
                                           stdout=log, stderr=subprocess.STDOUT, timeout=150, check=False)
                    result["checks"][script] = required_check_outcome(check.returncode, folder / "test.log")
                except subprocess.TimeoutExpired:
                    result["checks"][script] = "timeout"
        for script in browser_checks:
            folder = output / Path(script).stem
            folder.mkdir()
            # Chromium adds long GPU-cache names under TEMP on Windows.
            # Keep its isolated profile short even when evidence paths are long.
            with TemporaryDirectory(prefix="hmbp-", ignore_cleanup_errors=True) as scratch:
                env = isolated_environment(Path(scratch), standard, editor)
                env["HMB_TEST_REPORT_DIR"] = str(folder)
                # Chrome needs the Windows shell's real profile variables to
                # recognize Playwright's separately supplied user-data-dir.
                env.update({key: os.environ[key] for key in ("USERPROFILE", "LOCALAPPDATA", "APPDATA")})
                env.update(NODE_PATH=os.environ.get("NODE_PATH", str(bundled_node_modules)),
                           HMB_REVIEWED_SDK_VERSION=result["identity"]["sdk"],
                           HMB_LIFECYCLE_REPORT_DIR=str(folder), HMB_REGRESSION_PYTHON=str(python),
                           HMB_HEADER_0130_CANDIDATE=str(reviewed_header),
                           HMB_REVIEWED_STOCK_ENTRY=str(reviewed_stock_entry),
                           HMB_STOCK_EDITOR_0130_SOURCE=str(stock))
                if legacy_editor_fixture is not None:
                    env["HMB_NATIVE_HEADER_EDITOR_SOURCE"] = str(legacy_editor_fixture)
                command = [node, str(TESTS / script)]
                if script == DELETION_CHECK:
                    command += ["--evidence-path", str(folder / "native-safety.json")]
                elif script == WHEEL_CHECK:
                    command += ["--evidence-path", str(folder / "wheel.json")]
                with (folder / "test.log").open("wb") as log:
                    try:
                        check = subprocess.run(command, cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT,
                                               timeout=60, check=False)
                        result["checks"][script] = required_check_outcome(check.returncode, folder / "test.log")
                    except subprocess.TimeoutExpired:
                        result["checks"][script] = "timeout"
        if (inspect_candidate(candidate, header_source=header_source) != result["identity"]
                or digest(header_source) != result["header_source_sha256"]
                or product_digest() != result["hmb_source_sha256"]
                or runtime_source_digest() != result["hmb_runtime_source_sha256"]
                or digest(reviewed_header) != result["tested_header_sha256"]
                or digest(reviewed_stock_entry) != result["reviewed_stock_entry_sha256"]
                or standard_identity(standard) != result["standard"]
                or (legacy_editor_fixture is not None and digest(legacy_editor_fixture) != result["legacy_fixture_sha256"])):
            raise ValueError("Candidate or source identity changed while checks ran")
        proof = output / "HMB_Image_Bash_Apply_Readiness_Host_Regression/bash/APPLY-REOPEN-HOST-RESULT.json"
        if set(result["checks"]) == expected and all(code == 0 for code in result["checks"].values()):
            report = json.loads(proof.read_bytes())
            if (not isinstance(report, dict) or not report.get("two_sources")
                    or not report.get("native_sdk_save_reopen_preserves_owned_scene_and_two_wires")
                    or report.get("paid_calls") != 0):
                raise ValueError("Bash readiness evidence is incomplete")
            header_proof = output / Path(HEADER_CHECK).stem / "header-0130.json"
            stock_sha = result["identity"]["editor_fixture_sha256"][stock.name]
            validate_header_evidence(header_proof, result["tested_header_sha256"], stock_sha)
            deletion_proof = output / Path(DELETION_CHECK).stem / "native-safety.json"
            validate_deletion_evidence(deletion_proof, stock_sha)
            wheel_proof = output / Path(WHEEL_CHECK).stem / "wheel.json"
            validate_wheel_evidence(wheel_proof, stock_sha)
            # Keep the exact four proofs referenced by the signed-off check.
            evidence = {}
            for path in (proof, header_proof, deletion_proof, wheel_proof):
                relative = path.relative_to(output)
                destination = receipts / relative
                (receipts / relative.parts[0]).mkdir()
                destination.parent.mkdir(parents=True, exist_ok=True)
                data = path.read_bytes()
                with destination.open("xb") as saved:
                    saved.write(data)
                evidence[relative.as_posix()] = sha256(data).hexdigest()
            result["evidence_sha256"] = evidence
            if desktop_evidence is None:
                result["status"] = "AUTOMATED_CHECKS_PASSED"
            else:
                _, desktop_evidence_sha256 = validate_desktop_evidence(desktop_evidence, result["desktop_evidence_scope"])
                result.update(status="DESKTOP_CHECKS_PASSED", desktop_interaction_checked=True, release_ready=True,
                              desktop_evidence_sha256=desktop_evidence_sha256)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        result["error"] = str(exc)
    passed = sum(code == 0 for code in result["checks"].values())
    result["check_counts"] = {
        "required": len(expected), "passed": passed, "failed": len(result["checks"]) - passed,
        "not_run": len(expected - result["checks"].keys()),
    }
    (receipts / "upgrade-check.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{result['status']}: {receipts / 'upgrade-check.json'}")
    return 0 if result["status"] in {"AUTOMATED_CHECKS_PASSED", "DESKTOP_CHECKS_PASSED"} else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--standard", type=Path, default=Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard")
    parser.add_argument("--node", default=shutil.which("node"), help="Node.js executable for the isolated browser check")
    parser.add_argument("--legacy-editor-fixture", type=Path,
                        help="Hash-checked original editor fixture used for the existing native React test harness")
    parser.add_argument("--header-source", type=Path, default=HEADER_SOURCE,
                        help="Local Editor header source to compile and test in the staged candidate")
    parser.add_argument("--desktop-evidence", type=Path,
                        help="No-render interaction evidence from this exact Desktop and HMB candidate")
    parser.add_argument("--output", type=Path, required=True, help="New directory for isolated profiles and evidence")
    args = parser.parse_args()
    if not args.node:
        parser.error("Node.js is required for the editor check")
    candidate = args.candidate.resolve(strict=True)
    local = Path(os.environ["LOCALAPPDATA"]) / "ai.griptape.nodes.desktop"
    if candidate.is_relative_to(local.resolve()):
        parser.error("Use a staged Desktop distribution outside the live installation")
    standard = args.standard.resolve(strict=True)
    output = args.output.resolve()
    if output.is_relative_to(candidate) or output.is_relative_to(local.resolve()):
        parser.error("Keep evidence outside the Desktop program files")
    output.mkdir(parents=True, exist_ok=False)
    return run(candidate, standard, output, args.node, args.legacy_editor_fixture,
               header_source=args.header_source.resolve(), desktop_evidence=args.desktop_evidence)


if __name__ == "__main__":
    sys.exit(main())
