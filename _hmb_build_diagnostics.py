"""Read-only build identity; never reads credentials, policy source or media.

Hashes are observations of this directory, not proof of a GitHub publication.
The installer receipt is an unsigned local observation. Signed policy trust is
reported independently using the production verifier, never inferred from a hash.
"""
from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import hmac
import json
import re
import zlib
from pathlib import Path, PurePosixPath
from typing import Any

SCHEMA = "hmb-build-diagnostics"
RECEIPT_NAME = ".hmb-install-receipt.json"
_REVIEW_MEDIA_FILES = (
    "resources/media-tools/win64/ffmpeg.exe",
    "resources/media-tools/win64/ffprobe.exe",
    "resources/media-tools/source/ffmpeg-7.1.5.tar.xz",
    "resources/media-tools/source/x264-31e19f92f00c7003fa115047ce50978bc98c3a0d.tar.gz",
    "resources/media-tools/COPYING.GPLv2",
    "resources/media-tools/MINGW-RUNTIME.txt",
    "resources/media-tools/README.txt",
    "resources/media-tools/rebuild-review-tools.sh",
)
_UI_FONT_FILES = (
    "resources/fonts/HMBHangulUI/HMBHangulUI.woff2",
    "resources/fonts/HMBHangulUI/OFL.txt",
)
_FLOW_WINDOW_FILES = (
    "_hmb_flow_map.py", "_hmb_flow_window.py",
    "resources/editor/hmb-flow-map.html",
    "resources/editor/flow-window/HmbFlowWindow.cs",
    "resources/editor/flow-window/Start-HmbFlowWindow.ps1",
    "resources/editor/flow-window/Microsoft.Web.WebView2.Core.dll",
    "resources/editor/flow-window/Microsoft.Web.WebView2.WinForms.dll",
    "resources/editor/flow-window/WebView2Loader.dll",
    "resources/editor/flow-window/LICENSE.txt",
)
RUNTIME_FILE_PATHS = (
    "_hmb_native_agent/LICENSE",
    "_hmb_native_agent/UPSTREAM.json",
    "_hmb_native_agent/__init__.py",
    "_hmb_native_agent/agents/__init__.py",
    "_hmb_native_agent/agents/agent.py",
    "_hmb_native_agent/llm/__init__.py",
    "_hmb_native_agent/llm/agent_node_support.py",
    "_hmb_native_agent/llm/agent_state.py",
    "_hmb_native_agent/llm/budget.py",
    "_hmb_native_agent/llm/errors.py",
    "_hmb_native_agent/llm/history.py",
    "_hmb_native_agent/llm/model_config.py",
    "_hmb_native_agent/llm/models.py",
    "_hmb_native_agent/llm/rulesets.py",
    "_hmb_native_agent/llm/runner.py",
    "_hmb_native_agent/llm/tools.py",
    "_hmb_native_agent/llm/web.py",
    "_hmb_native_agent/utils/__init__.py",
    "_hmb_native_agent/utils/attribution.py",
    "_hmb_native_agent/utils/cloud_credential_utils.py",
    "_hmb_native_agent/utils/cloud_legacy_models.py",
    "_hmb_native_agent/utils/griptape_cloud_headers.py",
    "_hmb_native_agent/utils/model_invocation.py",
    "_hmb_native_agent/utils/node_error_utils.py",
    "_hmb_native_agent/utils/provider_selection_component.py",
    "_hmb_native_agent/utils/secret_utils.py",
    "_hmb_native_agent/utils/utilities.py",
    "__init__.py", "griptape-nodes-library.json", "HMBAgentLibrary.py", "HMBAnalysisAgent.py",
    "HMBColorLUTLibrary.py", "HMBFinishLookLibrary.py", "HMBImageAssetLibrary.py", "HMBImageBash.py", "HMBImageGeneration.py",
    "HMBImageLoader.py",
    "HMBPromptLibrary.py", "HMBSoundLibrary.py", "HMBSeedanceGeneration.py", "HMBVideoPickerLibrary.py",
    "_hmb_agent_media.py", "_hmb_analysis_delivery.py", "_hmb_reference_analysis.py", "_hmb_analysis_broker.py", "_hmb_sound.py", "_hmb_agent_session.py", "_hmb_broker_config.py", "_hmb_build_diagnostics.py", "_hmb_image_limits.py", "_hmb_image_generation.py",
    "_hmb_image_asset_sites.py", "_hmb_my_box.py", "_hmb_my_box_node.py", "_hmb_reference_leases.py", "_hmb_queue_admission.py",
    "_hmb_library_bootstrap.py", "_hmb_deletion_guard.py", "_hmb_connection_management.py", "_hmb_workflow_migration.py", "_hmb_legacy_shared_media.py", "_hmb_workflow_serialization_compat.py", "_hmb_project.py", "_hmb_review.py", "_hmb_web_rerender.py", "_hmb_shot_routing.py", "_hmb_mp4_verify.py", "_hmb_common.py",
    "_hmb_node_controls.py",
    "_hmb_file_dialog.py",
    "_hmb_generator_rows.py",
    "_hmb_broker_transport.py",
    "_hmb_managed_tos.py",
    "_hmb_seedance_managed.py",
    "_hmb_seedance_stock_request.py",
    "_hmb_kling_generation.py", "_hmb_kling_native.py", "_hmb_native_video_transport.py",
    "_hmb_kling_publication_media.py", "_hmb_local_render_report.py", "_hmb_video_delivery.py",
    "_hmb_color_lut.py", "_hmb_client_review_media.py", "_hmb_color_lut_usage.py", "_hmb_screen_space.py", "_hmb_video_tools.py",
    "_hmb_cgt.py", "_hmb_shot_basket.py",
    *_FLOW_WINDOW_FILES, "_review_reference_thumbnail.py",
    "_hmb_image_bash_compat.py", "_hmb_image_bash_render.py", "_hmb_image_bash_state.py",
    "widgets/HMBAgentLibraryWidget.js", "widgets/HMBAnalysisAgentWidget.js", "widgets/HMBColorLUTLibraryWidget.js",
    "widgets/HMBFinishLookLibraryWidget.js", "widgets/HMBImageAssetLibraryWidget.js",
    "widgets/HMBImageAssetThumbnailPatchBridgeWidget.js",
    "widgets/HMBImageGenerationWidget.js",
    "widgets/HMBImageLoaderWidget.js",
    "widgets/HMBImageBashWidget.js",
    "widgets/HMBPromptLibraryScopedBindingWidget.js", "widgets/HMBSoundLibraryWidget.js", "widgets/HMBSeedanceGenerationWidget.js",
    "widgets/HMBVideoPickerCommandBridgeWidget_v032.js",
    "widgets/HMBVideoPickerLibraryWidget_v032.js",
    "resources/maya/HMB_Maya_Background_Preview.py",
    "resources/blender/HMB_Blender_Background_Preview.py",
    "resources/picker/HMB_Marker_Catalog.json",
    *_UI_FONT_FILES,
    *_REVIEW_MEDIA_FILES,
    "resources/cgt/server-trust.json", "resources/image_bash/compatibility.json", "resources/agent/superwings12/hmb_agent_core.dat",
    "resources/agent/Dinoster5/project.json", "resources/agent/Katuri8/project.json", "resources/agent/Katuri8/hmb_agent_core.dat",
    "resources/agent/superwings12/project.json",
)
_MAX_FILE_BYTES = 16 * 1024 * 1024
_HEX = re.compile(r"[0-9a-f]{64}")
_PROJECTS = (
    ("dinoster5", "Dinoster5", "다이노스터"),
    ("katuri8", "Katuri8", "까투리8"),
    ("superwings12", "superwings12", "슈퍼윙즈12"),
)


def inventory_fingerprint(records: list[dict[str, Any]]) -> str:
    """Hash a sorted path/size/hash inventory without timestamps or machine paths."""
    rows = sorted(
        ({"path": str(r["path"]), "bytes": int(r["bytes"]), "sha256": str(r["sha256"])}
         for r in records), key=lambda row: row["path"],
    )
    data = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _read(root: Path, relative: str, limit: int = _MAX_FILE_BYTES) -> bytes:
    path = root / relative
    # Refuse linked directories too: diagnostics must not follow an arbitrary
    # installed link into credentials or an unrelated library.
    for part in (path, *path.parents):
        if part == root.parent:
            break
        if part.is_symlink() or getattr(part.stat(), "st_file_attributes", 0) & 0x400:
            raise ValueError("linked_member")
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError("invalid_member")
    data = path.read_bytes()
    if len(data) > limit:
        raise ValueError("oversized_member")
    return data


def _json(root: Path, relative: str) -> dict[str, Any]:
    value = json.loads(_read(root, relative, 2 * 1024 * 1024).decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("invalid_document")
    return value


def _sha(value: Any) -> str:
    value = str(value or "").lower()
    return value if _HEX.fullmatch(value) else ""


def _expected_records(value: Any, *, historical: bool = False) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError("invalid_inventory")
    rows, seen = [], set()
    for row in value:
        if not isinstance(row, dict):
            raise ValueError("invalid_record")
        name = str(row.get("path") or "")
        member = PurePosixPath(name)
        if (name not in RUNTIME_FILE_PATHS or member.is_absolute() or ":" in name
                or "\\" in name or ".." in member.parts or name in seen
                or type(row.get("bytes")) is not int or row["bytes"] < 0
                or not _sha(row.get("sha256"))):
            raise ValueError("invalid_record")
        seen.add(name)
        rows.append({"path": name, "bytes": row["bytes"], "sha256": _sha(row["sha256"])})
    current_paths = set(RUNTIME_FILE_PATHS)
    before_ui_font = current_paths.difference(_UI_FONT_FILES)
    before_reference_preview = before_ui_font - {"_review_reference_thumbnail.py"}
    before_flow_window = before_reference_preview.difference(_FLOW_WINDOW_FILES)
    before_stock_request = before_flow_window - {"_hmb_seedance_stock_request.py"}
    before_private_agent = {name for name in before_stock_request if not name.startswith("_hmb_native_agent/")}
    before_review_media = before_private_agent.difference(_REVIEW_MEDIA_FILES, {"_hmb_client_review_media.py"})
    if seen != current_paths and not (
        historical and seen in (
            before_ui_font, before_reference_preview, before_flow_window,
            before_stock_request, before_private_agent, before_review_media,
            before_review_media - {"_hmb_shot_basket.py"},
        )
    ):
        raise ValueError("incomplete_inventory")
    return rows


def _verify_policy(root: Path, encoded: bytes, *, project_id: str = "superwings12") -> dict[str, str]:
    # Execute only the production pure trust functions, byte-for-byte as AST
    # definitions. Do not import SDK, create .pyc, initialize a policy session,
    # fetch a DAT or read the credential helpers in this shared module.
    names = {"_json_object_without_duplicates", "_reject_json_constant", "_strict_json_bytes",
             "_canonical_json_bytes", "_strict_base64", "_verify_rsa_pkcs1_v15_sha256",
             "_verify_agent_policy_signature", "_decode_signed_agent_policy_envelope",
             "_validate_agent_policy_payload"}
    # The optional diagnostic target is data, not executable trust code. Always
    # use the verifier shipped beside this helper, including when inspecting a
    # different installed directory or historical archive.
    trusted_root = Path(__file__).resolve().parent
    tree = ast.parse(_read(trusted_root, "_hmb_common.py").decode("utf-8-sig"))
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    if {node.name for node in functions} != names or len(functions) != len(names):
        raise RuntimeError("verifier_unavailable")
    definitions = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *functions], type_ignores=[])
    ast.fix_missing_locations(definitions)
    namespace: dict[str, Any] = {"base64": base64, "hashlib": hashlib, "hmac": hmac,
                                 "json": json, "re": re, "zlib": zlib, "Any": Any, "Dict": dict}
    exec(compile(definitions, "<production-policy-verifier>", "exec"), namespace)
    decoded = namespace["_decode_signed_agent_policy_envelope"](encoded)
    claimed_project = decoded.get("project_id")
    if claimed_project != project_id and not (project_id == "superwings12" and claimed_project in (None, "")):
        raise ValueError("policy_project_mismatch")
    payload = namespace["_validate_agent_policy_payload"](decoded)
    return {"policy_version": str(payload["final_policy_version"]),
            "policy_pair_sha256": str(payload["policy_pair_sha256"])}


def get_build_diagnostics(root: str | Path | None = None, *, verify_policy: bool = True) -> dict[str, Any]:
    """Return bounded JSON diagnostics without writes or external requests."""
    directory = Path(root) if root is not None else Path(__file__).resolve().parent
    directory = directory.absolute()
    records, missing, unreadable, hashes = [], [], [], {}
    for relative in RUNTIME_FILE_PATHS:
        try:
            data = _read(directory, relative)
        except FileNotFoundError:
            missing.append(relative)
            continue
        except (OSError, ValueError):
            unreadable.append(relative)
            continue
        digest = hashlib.sha256(data).hexdigest()
        hashes[relative] = digest
        records.append({"path": relative, "bytes": len(data), "sha256": digest})
    fingerprint = inventory_fingerprint(records) if not missing and not unreadable else ""
    try:
        metadata = _json(directory, "griptape-nodes-library.json").get("metadata", {})
    except (OSError, ValueError, UnicodeError):
        metadata = {}
    if not isinstance(metadata, dict):
        metadata = {}
    version = str(metadata.get("library_version") or "")[:80]
    match = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version)
    channel = ("local_even" if int(match[3]) % 2 == 0 else "team_odd") if match else "unknown"
    delivery = metadata.get("agent_policy_delivery", {})
    if not isinstance(delivery, dict):
        delivery = {}
    policy = {"envelope_sha256": hashes.get("resources/agent/superwings12/hmb_agent_core.dat", ""),
              "signature_status": "not_checked", "policy_version": "", "policy_pair_sha256": "",
              "declared_version": str(delivery.get("policy_version") or "")[:120],
              "declared_contract_sha256": _sha(delivery.get("contract_sha256")),
              "status": "not_checked", "source_status": "not_inspected",
              "verification_basis": "diagnostic_bundle_production_trust_anchor"}
    if verify_policy:
        try:
            encoded = _read(directory, "resources/agent/superwings12/hmb_agent_core.dat", 128 * 1024)
            policy.update(_verify_policy(directory, encoded))
            policy["signature_status"] = "verified"
            policy["status"] = ("verified" if policy["policy_version"] == policy["declared_version"]
                                and policy["policy_pair_sha256"] == policy["declared_contract_sha256"]
                                and policy["envelope_sha256"] == _sha(delivery.get("envelope_sha256"))
                                else "metadata_mismatch")
        except FileNotFoundError:
            policy["signature_status"] = policy["status"] = "unavailable"
        except Exception:
            # Error text can contain decoded policy. Return a stable code only.
            policy["signature_status"] = policy["status"] = "invalid_or_verifier_unavailable"
    projects = []
    for project_id, folder, name in _PROJECTS:
        relative = f"resources/agent/{folder}/hmb_agent_core.dat"
        entry = {"project_id": project_id, "project_name": name, "project_folder": folder,
                 "runtime_path": relative, "status": "pending", "signature_status": "unavailable",
                 "envelope_sha256": "", "policy_version": "", "policy_pair_sha256": ""}
        if project_id == "superwings12":
            entry.update({key: policy[key] for key in ("status", "signature_status", "envelope_sha256",
                                                       "policy_version", "policy_pair_sha256")})
        else:
            try:
                encoded = _read(directory, relative, 128 * 1024)
                entry["envelope_sha256"] = hashlib.sha256(encoded).hexdigest()
                entry["status"] = entry["signature_status"] = "not_checked"
                if verify_policy:
                    entry.update(_verify_policy(directory, encoded, project_id=project_id))
                    entry["status"] = entry["signature_status"] = "verified"
            except FileNotFoundError:
                pass
            except Exception:
                entry["status"] = entry["signature_status"] = "invalid_or_verifier_unavailable"
        projects.append(entry)
    package = {"manifest_status": "not_available", "verification_status": "not_checked",
               "declared_fingerprint_sha256": "", "build_fingerprint_sha256": "", "mismatch_paths": []}
    install = {"receipt_status": "not_available", "installed_at": "", "source_manifest_sha256": ""}
    observations = [("release-manifest.json", "manifest"), (RECEIPT_NAME, "receipt")]
    for name, kind in observations:
        try:
            document = _json(directory, name)
        except FileNotFoundError:
            continue
        except (OSError, ValueError, UnicodeError):
            if kind == "receipt":
                install["receipt_status"] = "invalid"
            else:
                package["manifest_status"] = "invalid"
            continue
        try:
            recorded_version = str(document.get("release_version") or "")
            semver = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
            historical = (
                re.fullmatch(semver, recorded_version) is not None
                and re.fullmatch(semver, version) is not None
                and tuple(map(int, recorded_version.split("."))) < tuple(map(int, version.split(".")))
            )
            if kind == "receipt":
                if document.get("schema") != "hmb-install-receipt" or document.get("version") != 1:
                    raise ValueError("invalid_receipt")
                rows = _expected_records(document.get("runtime_files"), historical=historical)
                install.update(receipt_status="observed", installed_at=str(document.get("installed_at") or "")[:80],
                               source_manifest_sha256=_sha(document.get("source_manifest_sha256")))
            else:
                if document.get("schema") != "hmb-release-closure" or document.get("version") != 1:
                    raise ValueError("invalid_manifest")
                rows = _expected_records(
                    [r for r in document.get("files", []) if isinstance(r, dict) and r.get("install") is True],
                    historical=historical,
                )
                package["manifest_status"] = "observed"
            declared = _sha(document.get("runtime_fingerprint_sha256"))
            if declared != inventory_fingerprint(rows):
                raise ValueError("identity_mismatch")
            if recorded_version != version:
                # A Git Override preserves the prior installer observation.
                # Keep that historical file intact without presenting it as
                # verification of the newly observed runtime. Same-version
                # drift and malformed/future identities still fail below.
                if historical:
                    if kind == "receipt":
                        install.update(receipt_status="historical_record", recorded_library_version=recorded_version)
                    else:
                        package["manifest_status"] = "historical_record"
                    continue
                raise ValueError("identity_mismatch")
            differences = sorted(r["path"] for r in rows if hashes.get(r["path"]) != r["sha256"])
            descriptor_path = "griptape-nodes-library.json"
            if (kind == "receipt" and "library_descriptor_sha256" in document
                    and _sha(document["library_descriptor_sha256"]) != hashes.get(descriptor_path)
                    and descriptor_path not in differences):
                differences = sorted([*differences, descriptor_path])
            package.update(declared_fingerprint_sha256=declared,
                           build_fingerprint_sha256=_sha(document.get("build_fingerprint_sha256")),
                           mismatch_paths=differences,
                           verification_status="matches_recorded_inventory" if not differences else "mismatch")
            if kind == "receipt":
                install["receipt_status"] = "matches_recorded_inventory" if not differences else "mismatch"
            # A package manifest has the same authority as a local receipt:
            # both are unsigned. Do not label either verified publisher trust.
        except (ValueError, TypeError, KeyError):
            if kind == "receipt":
                install["receipt_status"] = "invalid"
            else:
                package["manifest_status"] = "invalid"
    return {"schema": SCHEMA, "version": 1, "library_version": version, "channel": channel,
            "runtime": {"fingerprint_sha256": fingerprint, "file_count": len(RUNTIME_FILE_PATHS),
                        "present_count": len(records), "file_sha256": hashes,
                        "missing_paths": missing, "unreadable_paths": unreadable},
            "policy": policy, "projects": projects, "package": package, "install": install}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Read-only HMB build and signed-policy diagnostics")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--skip-policy-verification", action="store_true")
    args = parser.parse_args()
    print(json.dumps(get_build_diagnostics(args.root, verify_policy=not args.skip_policy_verification), ensure_ascii=False, sort_keys=True, indent=2))
