from __future__ import annotations

import base64
from contextlib import nullcontext
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import tomllib
import zipfile
import zlib
from unittest import mock
from datetime import datetime
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[2]
RELEASE_VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
assert re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", RELEASE_VERSION)
RELEASE_PARTS = tuple(int(part) for part in RELEASE_VERSION.split("."))
RELEASE_LABEL = f"v{RELEASE_PARTS[0]}.{RELEASE_PARTS[1]}.{RELEASE_PARTS[2]:02d}"
EXPECTED_RUNTIME_INSTALL_FILES = (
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
    "__init__.py",
    "griptape-nodes-library.json",
    "HMBAgentLibrary.py",
    "HMBAnalysisAgent.py",
    "HMBColorLUTLibrary.py",
    "HMBFinishLookLibrary.py",
    "HMBImageAssetLibrary.py",
    "HMBImageBash.py",
    "HMBImageGeneration.py",
    "HMBImageLoader.py",
    "HMBPromptLibrary.py",
    "HMBSoundLibrary.py",
    "HMBSeedanceGeneration.py",
    "HMBVideoPickerLibrary.py",
    "_hmb_agent_media.py",
    "_hmb_analysis_delivery.py",
    "_hmb_file_dialog.py",
    "_hmb_reference_analysis.py",
    "_hmb_analysis_broker.py",
    "_hmb_sound.py",
    "_hmb_agent_session.py",
    "_hmb_broker_config.py",
    "_hmb_broker_transport.py",
    "_hmb_managed_tos.py",
    "_hmb_seedance_managed.py",
    "_hmb_kling_generation.py",
    "_hmb_kling_native.py",
    "_hmb_native_video_transport.py",
    "_hmb_local_render_report.py",
    "_hmb_kling_publication_media.py",
    "_hmb_video_delivery.py",
    "_hmb_seedance_stock_request.py",
    "_hmb_build_diagnostics.py",
    "_hmb_library_bootstrap.py",
    "_hmb_deletion_guard.py",
    "_hmb_connection_management.py",
    "_hmb_workflow_migration.py",
    "_hmb_legacy_shared_media.py",
    "_hmb_workflow_serialization_compat.py",
    "_hmb_image_limits.py",
    "_hmb_image_asset_sites.py",
    "_hmb_image_bash_compat.py",
    "_hmb_image_bash_render.py",
    "_hmb_image_bash_state.py",
    "_hmb_image_generation.py",
    "_hmb_my_box.py",
    "_hmb_my_box_node.py",
    "_hmb_reference_leases.py",
    "_hmb_queue_admission.py",
    "_hmb_project.py",
    "_hmb_review.py",
    "_review_reference_thumbnail.py",
    "_hmb_web_rerender.py",
    "_hmb_shot_routing.py",
    "_hmb_generator_rows.py",
    "_hmb_shot_basket.py",
    "_hmb_flow_map.py",
    "_hmb_flow_window.py",
    "resources/editor/hmb-flow-map.html",
    "resources/editor/flow-window/HmbFlowWindow.cs",
    "resources/editor/flow-window/Start-HmbFlowWindow.ps1",
    "resources/editor/flow-window/Microsoft.Web.WebView2.Core.dll",
    "resources/editor/flow-window/Microsoft.Web.WebView2.WinForms.dll",
    "resources/editor/flow-window/WebView2Loader.dll",
    "resources/editor/flow-window/LICENSE.txt",
    "_hmb_cgt.py",
    "_hmb_mp4_verify.py",
    "_hmb_common.py",
    "_hmb_node_controls.py",
    "_hmb_color_lut.py",
    "_hmb_client_review_media.py",
    "_hmb_color_lut_usage.py",
    "_hmb_screen_space.py",
    "_hmb_video_tools.py",
    "widgets/HMBAgentLibraryWidget.js",
    "widgets/HMBAnalysisAgentWidget.js",
    "widgets/HMBColorLUTLibraryWidget.js",
    "widgets/HMBFinishLookLibraryWidget.js",
    "widgets/HMBImageAssetLibraryWidget.js",
    "widgets/HMBImageAssetThumbnailPatchBridgeWidget.js",
    "widgets/HMBImageGenerationWidget.js",
    "widgets/HMBImageLoaderWidget.js",
    "widgets/HMBImageBashWidget.js",
    "widgets/HMBPromptLibraryScopedBindingWidget.js",
    "widgets/HMBSoundLibraryWidget.js",
    "widgets/HMBSeedanceGenerationWidget.js",
    "widgets/HMBVideoPickerCommandBridgeWidget_v032.js",
    "widgets/HMBVideoPickerLibraryWidget_v032.js",
    "resources/maya/HMB_Maya_Background_Preview.py",
    "resources/blender/HMB_Blender_Background_Preview.py",
    "resources/picker/HMB_Marker_Catalog.json",
    "resources/fonts/HMBHangulUI/HMBHangulUI.woff2",
    "resources/fonts/HMBHangulUI/OFL.txt",
    "resources/media-tools/win64/ffmpeg.exe",
    "resources/media-tools/win64/ffprobe.exe",
    "resources/media-tools/source/ffmpeg-7.1.5.tar.xz",
    "resources/media-tools/source/x264-31e19f92f00c7003fa115047ce50978bc98c3a0d.tar.gz",
    "resources/media-tools/COPYING.GPLv2",
    "resources/media-tools/MINGW-RUNTIME.txt",
    "resources/media-tools/README.txt",
    "resources/media-tools/rebuild-review-tools.sh",
    "resources/cgt/server-trust.json",
    "resources/image_bash/compatibility.json",
    "resources/agent/superwings12/hmb_agent_core.dat",
    "resources/agent/Katuri8/hmb_agent_core.dat",
    "resources/agent/Dinoster5/project.json",
    "resources/agent/Katuri8/project.json",
    "resources/agent/superwings12/project.json",
)
EXPECTED_DISTRIBUTION_ONLY_FILES = (
    "Install_HMB_GP_Production.ps1",
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    "SBOM.spdx.json",
    "tools/hmb_color_lut_native_header_patch.py",
    "tools/hmb_native_semantic_adapter.py",
    "resources/editor/hmb-color-lut-native-header.js",
    "resources/editor/hmb-shot-basket.js",
    "resources/editor/hmb-rodong-mart-launcher.webp",
    "resources/editor/hmb-rodong-mart-launcher-extra.webp",
    "resources/editor/hmb-rodong-mart-miners.webp",
    "resources/editor/hmb-rodong-mart-dinoster.webp",
    "resources/editor/hmb-rodong-mart-header.webp",
    "resources/editor/native-editor-patch.json",
    "tools/hmb_editor_0130_header.py",
    "tools/restore_rodong_local_editor.py",
    "tools/hmb_rodong_editor_0130.py",
    "tools/hmb_editor_0130_override.py",
    "resources/editor/hmb-header-0130.js",
    "resources/editor/hmb-rodong-editor-0130.js",
    "resources/editor/hmb-continue-work-art.js",
    "resources/editor/hmb-continue-work-01-10.webp",
    "resources/editor/hmb-continue-work-11-20.webp",
    "resources/editor/hmb-continue-work-21-30.webp",
)
EXPECTED_SOURCE_FILES = (
    *EXPECTED_RUNTIME_INSTALL_FILES,
    *EXPECTED_DISTRIBUTION_ONLY_FILES,
)
EXPECTED_SECRET_NAMES = {
    "GT_CLOUD_API_KEY",
    "GT_CLOUD_BUCKET_ID",
}
FORBIDDEN_SUFFIXES = {
    ".dat",
    ".env",
    ".jwk",
    ".key",
    ".p12",
    ".pem",
    ".pfx",
    ".secret",
    ".token",
}
PRIVATE_KEY_HEADER = re.compile(
    rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
)
COMMON_TOKEN_PATTERNS = (
    re.compile(rb"AKIA[0-9A-Z]{16}"),
    re.compile(rb"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(rb"gh[opsu]_[A-Za-z0-9]{30,}"),
    re.compile(rb"sk-[A-Za-z0-9_-]{20,}"),
)
FORBIDDEN_PACKAGE_POLICY_MARKERS = (
    b"resources/policy/HMB_GP_Production_Rule",
)
RETIRED_USAGE_MARKERS = (
    b"00" + bytes((46,)) + b"CompSource",
    b"USAGE_LEDGER_ROOT",
    b"USAGE_LOCAL_QUEUE_ROOT",
    b"USAGE_PRICE_CNY_PER_MILLION",
    b"_prepare_usage_tracking",
    b"_record_usage_task",
    b"_record_current_usage_status",
    b"_build_usage_event",
    b"_flush_usage_queue",
)
RETIRED_DIRECT_PROVIDER_MARKERS = (
    b"ARK_API_KEY_SECRET",
    b"ARK_BASE_URL",
    b"CREATE_TASK_PATH",
    b"POST_REQUEST_TIMEOUT_SECONDS",
    b"VolcengineAPIError",
    b"_build_payload",
    b"_get_api_key",
    b"_provider_error_detail",
    b"_network_error_phase",
    b"_submission_diagnostic",
    b"_refresh_direct_async",
    b"_process_direct_generation_impl",
    b"ark.cn-beijing.volces.com/api/v3/contents/generations/tasks",
)


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def zip_bytes(members: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return output.getvalue()


def assert_forbidden_archive(encoded: bytes) -> None:
    try:
        builder.validate_no_policy_artifacts_in_zip(encoded)
    except RuntimeError:
        return
    raise AssertionError("A policy artifact or policy document entered a release ZIP.")


builder = load_module(
    "_hmb_public_release_in_memory_builder",
    ROOT / "tools" / "package_runtime_release.py",
)
common = load_module(
    "_hmb_public_release_policy_verifier",
    ROOT / "_hmb_common.py",
)

assert tuple(builder.RUNTIME_INSTALL_FILES) == EXPECTED_RUNTIME_INSTALL_FILES
assert tuple(builder.DISTRIBUTION_ONLY_FILES) == EXPECTED_DISTRIBUTION_ONLY_FILES
assert tuple(builder.SOURCE_FILES) == EXPECTED_SOURCE_FILES
assert len(EXPECTED_SOURCE_FILES) == (
    len(EXPECTED_RUNTIME_INSTALL_FILES) + len(EXPECTED_DISTRIBUTION_ONLY_FILES)
)
assert builder.RELEASE_LABEL == RELEASE_LABEL
assert builder.RELEASE_VERSION == RELEASE_VERSION
assert builder.release_version_parts(RELEASE_VERSION) == tuple(int(part) for part in RELEASE_VERSION.split("."))
assert builder.release_label_for_version(RELEASE_VERSION) == RELEASE_LABEL
builder.validate_release_identity(RELEASE_LABEL, RELEASE_VERSION)
for invalid_version in (
    "0.7.01",
    "0.8.01",
    "0.8.02",
    "0.07.1",
    "00.7.1",
    "0.7.1-alpha",
    "0.7",
):
    try:
        builder.validate_release_identity(RELEASE_LABEL, invalid_version)
    except RuntimeError:
        pass
    else:
        raise AssertionError(f"Invalid technical SemVer was accepted: {invalid_version}")
for mismatched_label in (f"v0{RELEASE_VERSION}", f"{RELEASE_LABEL}-wrong", RELEASE_VERSION):
    try:
        builder.validate_release_identity(mismatched_label, RELEASE_VERSION)
    except RuntimeError:
        pass
    else:
        raise AssertionError(f"Mismatched public release label was accepted: {mismatched_label}")
assert builder.ARCHIVE_NAME == f"HMB_GP_Production_{RELEASE_LABEL}_Runtime.zip"
for technical_version, public_label in (
    ("0.8.0", "v0.8.00"),
    ("0.8.1", "v0.8.01"),
    ("0.8.2", "v0.8.02"),
):
    assert builder.release_label_for_version(technical_version) == public_label
    builder.validate_release_identity(public_label, technical_version)
assert builder.POLICY_DELIVERY == "bundled-signed-dat"
for retired_name in (
    "POLICY_RELATIVE",
    "POLICY_SHA256",
    "POLICY_SIGNING_KEY_ID",
    "POLICY_VERSION",
    "POLICY_CONTRACT_SHA256",
    "assert_release_policy_candidate_is_active",
):
    assert not hasattr(builder, retired_name)
for retired_name in ("_AGENT_POLICY_VERSION", "_AGENT_POLICY_CONTRACT_SHA256"):
    assert not hasattr(common, retired_name)

manifest = json.loads(
    (ROOT / "griptape-nodes-library.json").read_text(encoding="utf-8")
)
sbom = json.loads((ROOT / "SBOM.spdx.json").read_text(encoding="utf-8"))
security_policy = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
registered_secrets = manifest["settings"][0]["contents"]["secrets_to_register"]
assert set(registered_secrets) == EXPECTED_SECRET_NAMES
assert all(value == "" for value in registered_secrets.values())
delivery = manifest["metadata"]["agent_policy_delivery"]
assert delivery["archive_source_count"] == len(EXPECTED_SOURCE_FILES)
assert delivery["mode"] == "bundled_signed_dat"
assert delivery["runtime_path"] == "resources/agent/superwings12/hmb_agent_core.dat"
assert delivery["verification"] == "rsa3072_sha256_v3_contract_once_per_process"
assert "launcher_path" not in delivery
assert "bootstrap_marker" not in delivery

# The public runtime trusts the signed bundled envelope. Exercise the stable
# signature boundary and the two document digests independently of wording.
policy_document = "Behavior server revision\n1. SERVER_AUTHORED_POLICY"
binding_document = "Behavior server binding\n1. SERVER_AUTHORED_BINDING"
signed_policy_payload = {
    "schema": common._AGENT_POLICY_SCHEMA,
    "policy": policy_document,
    "policy_sha256": hashlib.sha256(policy_document.encode("utf-8")).hexdigest(),
    "binding": binding_document,
    "binding_sha256": hashlib.sha256(binding_document.encode("utf-8")).hexdigest(),
    "final_policy_version": "server-controlled-revision",
}
validated_policy_payload = common._validate_agent_policy_payload(
    signed_policy_payload
)
assert validated_policy_payload["final_policy_version"] == "server-controlled-revision"
assert validated_policy_payload["policy_sha256"] == signed_policy_payload["policy_sha256"]
assert validated_policy_payload["binding_sha256"] == signed_policy_payload["binding_sha256"]
assert validated_policy_payload["policy_pair_sha256"] == hashlib.sha256(
    policy_document.encode("utf-8") + b"\0" + binding_document.encode("utf-8")
).hexdigest()
for document_field in ("policy", "binding"):
    tampered_payload = dict(signed_policy_payload)
    tampered_payload[document_field] += "\nTAMPERED"
    try:
        common._validate_agent_policy_payload(tampered_payload)
    except RuntimeError:
        pass
    else:
        raise AssertionError(f"Tampered {document_field} document digest was accepted.")

compressed_payload = zlib.compress(common._canonical_json_bytes(signed_policy_payload))
trusted_signature = b"trusted-public-release-regression-signature"
signed_envelope = {
    "schema": common._AGENT_POLICY_ENVELOPE_SCHEMA,
    "algorithm": common._AGENT_POLICY_SIGNATURE_ALGORITHM,
    "key_id": common._AGENT_POLICY_SIGNING_KEY_ID,
    "payload_sha256": hashlib.sha256(compressed_payload).hexdigest(),
    "payload": base64.b64encode(compressed_payload).decode("ascii"),
    "signature": base64.b64encode(trusted_signature).decode("ascii"),
}
real_signature_verifier = common._verify_agent_policy_signature
try:
    common._verify_agent_policy_signature = lambda payload, signature: (
        payload == compressed_payload and signature == trusted_signature
    )
    assert common._decode_signed_agent_policy_envelope(
        common._canonical_json_bytes(signed_envelope)
    ) == signed_policy_payload
    for envelope_field, tampered_value in (
        ("signature", base64.b64encode(b"untrusted-signature").decode("ascii")),
        ("payload_sha256", "0" * 64),
    ):
        tampered_envelope = dict(signed_envelope)
        tampered_envelope[envelope_field] = tampered_value
        try:
            common._decode_signed_agent_policy_envelope(
                common._canonical_json_bytes(tampered_envelope)
            )
        except RuntimeError:
            pass
        else:
            raise AssertionError(
                f"Tampered policy envelope {envelope_field} was accepted."
            )
finally:
    common._verify_agent_policy_signature = real_signature_verifier

agent_model_ids = builder.node_model_usage_ids(manifest, "HMBAgentLibrary")
assert agent_model_ids
assert len(agent_model_ids) == len(set(agent_model_ids))
catalog_model_ids = builder.library_model_catalog_ids(manifest)
argon_catalog_id = "gtc_gemini_4_argon"
kling_catalog_id = "gtc_kling_4_0"
assert builder.node_model_usage_ids(manifest, "HMBAnalysisAgent") == (argon_catalog_id,)
assert builder.node_model_usage_ids(manifest, "HMBSeedanceGeneration") == (kling_catalog_id,)
assert set(agent_model_ids) == set(catalog_model_ids) - {argon_catalog_id, kling_catalog_id}
assert (
    builder.library_model_catalog_contract_sha256(manifest, exclude_model_ids=(argon_catalog_id, kling_catalog_id))
    == builder.STANDARD_AGENT_MODEL_CATALOG_SHA256
)
saved_standard_root = os.environ.get(builder.STANDARD_AGENT_LIBRARY_ENV)
synthetic_standard_root = ROOT / "_not_materialized_standard_library"
try:
    configured_manifest_shapes = (
        (synthetic_standard_root, synthetic_standard_root / builder.STANDARD_AGENT_MANIFEST_NAME),
        (
            synthetic_standard_root / "griptape_nodes_library",
            synthetic_standard_root / builder.STANDARD_AGENT_MANIFEST_NAME,
        ),
        (
            synthetic_standard_root / "griptape_nodes_library" / "agents" / "agent.py",
            synthetic_standard_root / builder.STANDARD_AGENT_MANIFEST_NAME,
        ),
        (
            synthetic_standard_root / builder.STANDARD_AGENT_MANIFEST_NAME,
            synthetic_standard_root / builder.STANDARD_AGENT_MANIFEST_NAME,
        ),
    )
    for configured_path, expected_manifest in configured_manifest_shapes:
        os.environ[builder.STANDARD_AGENT_LIBRARY_ENV] = str(configured_path)
        assert builder.standard_agent_manifest_candidates()[0] == expected_manifest
finally:
    if saved_standard_root is None:
        os.environ.pop(builder.STANDARD_AGENT_LIBRARY_ENV, None)
    else:
        os.environ[builder.STANDARD_AGENT_LIBRARY_ENV] = saved_standard_root
with mock.patch.object(builder, "standard_agent_manifest_candidates", side_effect=AssertionError):
    assert builder.validate_standard_agent_model_parity(manifest) is None
# The wired legacy SDK fixture uses an older catalog. Compare the release
# with the Standard checkout used by the supported Desktop versions.
review_checkout = (os.environ.get("HMB_REVIEWED_STANDARD_LIBRARY_ROOT")
                   or os.environ.get("HMB_STANDARD_LIBRARY_ROOT") or saved_standard_root)
review_environment = {builder.STANDARD_AGENT_LIBRARY_ENV: review_checkout} if review_checkout else {}
with mock.patch.dict(os.environ, review_environment):
    standard_manifest_path = builder.validate_standard_agent_model_parity(manifest, compare_upstream=True)
if review_checkout:
    assert standard_manifest_path is not None, "The configured Standard catalog review fixture is missing."
if standard_manifest_path is not None:
    standard_manifest = json.loads(standard_manifest_path.read_text(encoding="utf-8"))
    # Read the installed declaration independently of the package helper; the
    # reviewed upstream fixture supplies an independent comparison.
    standard_agent_node = next(
        node for node in standard_manifest["nodes"] if node["class_name"] == "Agent"
    )
    standard_agent_ids = next(
        declaration["model_ids"]
        for declaration in standard_agent_node["metadata"]["declarations"]
        if declaration["type"] == "model_usage"
    )
    assert list(agent_model_ids) == standard_agent_ids
    assert set(catalog_model_ids) - set(standard_agent_ids) == {argon_catalog_id, kling_catalog_id}
    standard_providers = next(
        declaration["providers"]
        for declaration in standard_manifest["metadata"]["declarations"]
        if declaration["type"] == "model_catalog"
    )
    for provider_id, provider in builder.library_model_catalog_providers(manifest).items():
        standard_provider = standard_providers[provider_id]
        assert {key: value for key, value in provider.items() if key != "models"} == {
            key: value for key, value in standard_provider.items() if key != "models"
        }
        assert {key: value for key, value in provider["models"].items()
                if key != argon_catalog_id} == {
            model_id: metadata
            for model_id, metadata in standard_provider["models"].items()
            if model_id in {*standard_agent_ids, kling_catalog_id}
        }
assert sbom["name"] == f"HMB_GP_Production-{RELEASE_VERSION}"
assert sbom["documentNamespace"].endswith(f"/{RELEASE_VERSION}")
assert next(
    item for item in sbom["packages"]
    if item["SPDXID"] == "SPDXRef-HMB-GP-Production"
)["versionInfo"] == RELEASE_VERSION
assert "http://192.168.203.245:8080" in security_policy
assert "Seedance 생성 Broker 내부망 예외" in security_policy
assert "로컬 DAT의 서명을 검증해 읽습니다" in security_policy
assert "Broker를 통한 정책 다운로드는 사용하지 않습니다" in security_policy
assert "승인 DAT를 런타임 패키지에 함께 포함합니다" in security_policy
assert "비밀 정보의 암호화를 의미하지 않습니다" in security_policy
assert "임의의 외부 HTTP 주소" in security_policy
workflow_text = (ROOT / ".github" / "workflows" / "release-audit.yml").read_text(
    encoding="utf-8"
)
assert RELEASE_LABEL not in workflow_text
assert re.search(r"HMB_GP_Production_v\d+\.\d+\.\d+", workflow_text) is None
assert re.search(r"HMB GP Production v\d+\.\d+\.\d+", workflow_text) is None
assert "id: release_metadata" in workflow_text
assert "tomllib.load(open('pyproject.toml','rb'))" in workflow_text
assert "from tools.package_runtime_release import RELEASE_LABEL" in workflow_text
assert "Unsafe or unsupported package version" in workflow_text
assert "HMB_RELEASE_LABEL=$releaseLabel" in workflow_text
assert 'HMB_GP_Production_${releaseLabel}_Runtime.zip' in workflow_text
assert "Verify Team tag matches the audited version" in workflow_text
assert "$env:GITHUB_REF_NAME -cne $releaseLabel" in workflow_text
assert "HMB_RUNTIME_ARCHIVE=$archiveName" in workflow_text
assert "contents: write" not in workflow_text
assert "gh release " not in workflow_text
upload_steps = re.findall(
    r"uses: actions/upload-artifact@[^\n]+\n(.*?)(?=^      - |\Z)",
    workflow_text, re.MULTILINE | re.DOTALL,
)
assert len(upload_steps) == 1 and "hmb-coverage/" in upload_steps[0]
assert "HMB_RUNTIME_ARCHIVE" not in upload_steps[0] and ".zip" not in upload_steps[0]
assert re.search(
    r"Even(?: technical)? patch version v?\$version is local-test-only",
    workflow_text,
)
assert re.search(
    r"Team releases require an odd(?: technical)? patch version",
    workflow_text,
)
assert "Require tested even-to-odd runtime parity" in workflow_text
assert (
    "python tools/verify_source_release.py --proof "
    ".github/hmb-release-parity.json"
) in workflow_text

# Execute the CI's actual PowerShell gate against disposable path inventories.
# Package member checks do not prove that git ls-files accepts only that boundary.
tracked_gate_match = re.search(
    r"(?m)^      - name: Reject private or generated tracked content\r?\n"
    r"        shell: pwsh\r?\n        run: \|\r?\n"
    r"(?P<body>(?:          [^\r\n]*(?:\r?\n|$))+)",
    workflow_text,
)
assert tracked_gate_match is not None, "CI tracked-content gate is missing."
tracked_gate = textwrap.dedent(tracked_gate_match.group("body"))
approved_agent_members = [
    "resources/agent/superwings12/hmb_agent_core.dat",
    "resources/agent/Katuri8/hmb_agent_core.dat",
    "resources/agent/Dinoster5/project.json",
    "resources/agent/Katuri8/project.json",
    "resources/agent/superwings12/project.json",
]
assert set(approved_agent_members) == {
    *(member.as_posix() for member in builder.BUNDLED_PROJECT_POLICIES),
    *(member.as_posix() for member in builder.PROJECT_METADATA),
}
forbidden_tracked_members = [
    "resources/agent/hmb_agent_core.dat",
    "resources/agent/Dinoster5/hmb_agent_core.dat",
    "resources/agent/superwings12/backup/hmb_agent_core.dat",
    "resources/agent/superwings12/HMB_AGENT_CORE.DAT",
    "resources/agent/dinoster5/project.json",
    "resources/agent/unregistered/project.json",
    "resources/agent/superwings12/project.json.bak",
    "resources/agent/superwings12/policy.txt",
    "resources/policy/HMB_GP_Production_Rule.txt",
    "policies/HMB_Agent_Policies_8_EN.txt",
    "HMB_Agent_Policies_8_EN.txt",
    "Agent_policy_ko.md",
    "extra/hmb_agent_core.dat",
    "extra/hmb_agent_core.DAT",
    "extra/policy.pem",
    "extra/private.key",
    "extra/credentials.json",
    "extra/secrets-prod.json",
    "extra/.env.production",
    ".venv/Lib/site-packages/local.py",
    "backups/runtime.py",
    "dist/release.zip",
]
pwsh = shutil.which("pwsh") or shutil.which("powershell")
assert pwsh is not None, "Actual PowerShell CI security coverage is required."
fixture_json = json.dumps(
    {"allowed": [*approved_agent_members, "HMBAgentLibrary.py"],
     "forbidden": forbidden_tracked_members},
    ensure_ascii=False,
).encode("utf-8")
encoded_fixture = base64.b64encode(fixture_json).decode("ascii")
gate_script = (
    "$ErrorActionPreference = 'Stop'\n"
    "function Test-HmbTrackedReleaseMembers {\n"
    "  param([string[]]$FixtureMembers)\n"
    "  function git {\n"
    "    if ($args.Count -ne 1 -or $args[0] -cne 'ls-files') { throw 'Unexpected Git operation.' }\n"
    "    return $FixtureMembers\n"
    "  }\n"
    + tracked_gate
    + "}\n"
    + "$fixture = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"
    + encoded_fixture
    + "')) | ConvertFrom-Json\n"
    + "Test-HmbTrackedReleaseMembers -FixtureMembers @($fixture.allowed)\n"
    + "foreach ($member in $fixture.forbidden) {\n"
    + "  $rejected = $false\n"
    + "  try { Test-HmbTrackedReleaseMembers -FixtureMembers @($member) }\n"
    + "  catch {\n"
    + "    if ($_.Exception.Message -notlike 'Forbidden private/generated tracked paths:*') { throw }\n"
    + "    $rejected = $true\n"
    + "  }\n"
    + "  if (-not $rejected) { throw ('CI tracked-content gate accepted: ' + $member) }\n"
    + "}\n"
    + "Write-Output ('HMB_CI_TRACKED_GATE_PASS allowed=' + $fixture.allowed.Count + ' rejected=' + $fixture.forbidden.Count)\n"
)
with tempfile.TemporaryDirectory(prefix="hmb-ci-tracked-content-") as temporary:
    gate_path = Path(temporary) / "gate.ps1"
    gate_path.write_text(gate_script, encoding="utf-8-sig")
    gate_result = subprocess.run(
        [pwsh, "-NoProfile", "-NonInteractive", "-File", str(gate_path)],
        cwd=temporary, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=60,
    )
assert gate_result.returncode == 0, gate_result.stdout + gate_result.stderr
assert f"HMB_CI_TRACKED_GATE_PASS allowed={len(approved_agent_members)+1} rejected={len(forbidden_tracked_members)}" in gate_result.stdout

# The editor adapter is distribution-only, but still belongs to the signed-off
# release surface. No upstream editor bundle or private prototype receipt is
# needed to validate the packaged descriptor and its exact tool/helper hashes.
native_descriptor = builder.validate_native_editor_patch_sources()
with tempfile.TemporaryDirectory(prefix="hmb-native-release-boundary-") as native_tmp:
    native_root = Path(native_tmp)
    descriptor_relative = "resources/editor/native-editor-patch.json"
    editor_assets = [path for path in EXPECTED_DISTRIBUTION_ONLY_FILES if path.startswith(("resources/editor/", "tools/"))]
    for relative in editor_assets:
        destination = native_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((ROOT / relative).read_bytes())
    descriptor_file = native_root / descriptor_relative
    with mock.patch.object(builder, "ROOT", native_root):
        assert builder.validate_native_editor_patch_sources() == native_descriptor
        # All reviewed history pairs and the previously shipped suffix schemas
        # must bind the corresponding exact patcher constants.
        history = native_descriptor["previous_candidates"]
        assert len(history) == 16
        for start in range(len(history) - 1):
            previous_schema = dict(native_descriptor, previous_candidates=history[start:])
            descriptor_file.write_text(json.dumps(previous_schema), encoding="utf-8")
            assert builder.validate_native_editor_patch_sources() == previous_schema
        descriptor_file.write_text(json.dumps(native_descriptor), encoding="utf-8")
        patcher_file = native_root / native_descriptor["patcher_path"]
        original_patcher = patcher_file.read_bytes()
        for profile, entry in zip(("PRE_ARTWORK_FILTER", "PRE_BASKET_FOCUS", "PRE_HANDOFF", "PRE_BASKET", "FLOW_WINDOW", "FLOW_ENTRY"),
                                  history[:6], strict=True):
            for field, key in (("CANDIDATE", "bundle_sha256"), ("HELPER", "helper_sha256")):
                old_constant = f'SUPPORTED_{profile}_{field}_SHA256 = "{entry[key]}"'
                changed_patcher = original_patcher.replace(old_constant.encode(),
                    f'SUPPORTED_{profile}_{field}_SHA256 = "{"0" * 64}"'.encode(), 1)
                assert changed_patcher != original_patcher
                patcher_file.write_bytes(changed_patcher)
                # Even a descriptor that truthfully hashes the altered tool may
                # not broaden the independent reviewed previous-pair whitelist.
                tampered = dict(native_descriptor, patcher_sha256=builder.digest(changed_patcher))
                descriptor_file.write_text(json.dumps(tampered), encoding="utf-8")
                try:
                    builder.validate_native_editor_patch_sources()
                except RuntimeError as error:
                    assert "patcher and previous candidates differ" in str(error)
                else:
                    raise AssertionError("Native editor accepted changed previous Flow entry constants.")
                patcher_file.write_bytes(original_patcher)
        descriptor_file.write_text(json.dumps(native_descriptor), encoding="utf-8")
        # Reviewed profiles must bind exact packaged bytes. Unknown structural
        # fallback stays disabled even when a reviewed renderer is enrolled.
        for reviewed in native_descriptor.get("additional_profiles", []):
            assert reviewed["structural_fallback"] is False
            assert reviewed["adapter_sha256"] == builder.digest(
                (native_root / reviewed["adapter_path"]).read_bytes())
        adapter = native_root / "tools/hmb_native_semantic_adapter.py"
        profile = {
            "source_sha256": "a" * 64, "candidate_sha256": "b" * 64,
            "adapter_path": "tools/hmb_native_semantic_adapter.py",
            "adapter_sha256": builder.digest(adapter.read_bytes()), "structural_fallback": False,
        }
        profiled = dict(native_descriptor, additional_profiles=[profile])
        descriptor_file.write_text(json.dumps(profiled), encoding="utf-8")
        assert builder.validate_native_editor_patch_sources() == profiled
        for bad_profiles in (None, {}, [profile] * 2,
                             [{**profile, "adapter_path": "../adapter.py"}],
                             [{**profile, "adapter_sha256": "0" * 64}],
                             [{**profile, "structural_fallback": True}],
                             [{**profile, "source_sha256": native_descriptor["source_sha256"]}],
                             [{**profile, "candidate_sha256": profile["source_sha256"]}]):
            descriptor_file.write_text(json.dumps(dict(native_descriptor, additional_profiles=bad_profiles)), encoding="utf-8")
            try:
                builder.validate_native_editor_patch_sources()
            except RuntimeError:
                pass
            else:
                raise AssertionError("Native editor accepted an invalid adapter profile.")
        descriptor_file.write_text(json.dumps(profiled), encoding="utf-8")
        original_adapter = adapter.read_bytes()
        adapter.write_bytes(original_adapter + b"\n# mutated\n")
        try:
            builder.validate_native_editor_patch_sources()
        except RuntimeError:
            pass
        else:
            raise AssertionError("Native editor accepted a changed adapter.")
        adapter.write_bytes(original_adapter)
        basket_ui = native_root / "resources/editor/hmb-shot-basket.js"
        original_basket_ui = basket_ui.read_bytes()
        basket_ui.write_bytes(original_basket_ui + b"\n// mutated\n")
        try:
            builder.validate_native_editor_patch_sources()
        except RuntimeError:
            pass
        else:
            raise AssertionError("Native editor accepted a changed Shot Basket UI.")
        basket_ui.write_bytes(original_basket_ui)
        for sheet in ("launcher", "launcher-extra", "miners", "dinoster", "header"):
            artwork = basket_ui.with_name(f"hmb-rodong-mart-{sheet}.webp")
            original_artwork = artwork.read_bytes()
            artwork.write_bytes(original_artwork + b"changed")
            try:
                builder.validate_native_editor_patch_sources()
            except RuntimeError as exc:
                assert "launcher artwork" in str(exc)
            else:
                raise AssertionError(f"Native editor accepted a changed Rodong Mart {sheet} sheet.")
            artwork.write_bytes(original_artwork)
        legacy_previous = {
            "bundle_sha256": "7bad6f6517c781c54e6d2e0cf170f0b2ed3bdef28b3cca57be79cce54bdd11bf",
            "helper_sha256": "39e5901cc8aa37d1d11850a255bcc209ab4724afe488817fc3f684a72ab01b63",
        }
        for field, invalid in (
            ("version", True), ("editor_version", "0.128.2"),
            ("bundle_name", "other.js"), ("helper_path", "../other.js"),
            ("patcher_sha256", "0" * 64), ("helper_sha256", "0" * 64),
            ("candidate_sha256", native_descriptor["source_sha256"]),
            ("candidate_sha256", "not-a-digest"),
            ("previous_candidate", None),
            ("previous_candidate", []),
            ("previous_candidate", {"bundle_sha256": "0" * 64, "helper_sha256": "0" * 64}),
            ("previous_candidate", {**legacy_previous, "helper_sha256": "0" * 64}),
            ("previous_candidate", {**legacy_previous, "extra": "unreviewed"}),
            ("previous_candidates", None),
            ("previous_candidates", {}),
            ("previous_candidates", []),
            ("previous_candidates", list(reversed(native_descriptor["previous_candidates"]))),
            ("previous_candidates", [*native_descriptor["previous_candidates"], legacy_previous]),
            ("previous_candidates", [legacy_previous, legacy_previous]),
            ("previous_candidates", [
                {**native_descriptor["previous_candidates"][0], "helper_sha256": "0" * 64},
                legacy_previous,
            ]),
        ):
            mutated = dict(native_descriptor, **{field: invalid})
            descriptor_file.write_text(json.dumps(mutated), encoding="utf-8")
            try:
                builder.validate_native_editor_patch_sources()
            except RuntimeError:
                pass
            else:
                raise AssertionError("Native editor descriptor accepted mutation: " + field)
        # The older single-previous descriptor remains a supported format,
        # but mixing formats or adding an unreviewed helper never does.
        legacy_descriptor = {key: value for key, value in native_descriptor.items() if key != "previous_candidates"}
        legacy_descriptor["previous_candidate"] = legacy_previous
        descriptor_file.write_text(json.dumps(legacy_descriptor), encoding="utf-8")
        assert builder.validate_native_editor_patch_sources() == legacy_descriptor
        for invalid in (None, [], {**legacy_previous, "helper_sha256": "0" * 64},
                        {**legacy_previous, "extra": "unreviewed"}):
            descriptor_file.write_text(json.dumps(dict(legacy_descriptor, previous_candidate=invalid)), encoding="utf-8")
            try:
                builder.validate_native_editor_patch_sources()
            except RuntimeError:
                pass
            else:
                raise AssertionError("Native editor accepted an unreviewed legacy helper.")
        descriptor_file.write_text(json.dumps(native_descriptor), encoding="utf-8")
        (native_root / native_descriptor["helper_path"]).unlink()
        try:
            builder.validate_native_editor_patch_sources()
        except RuntimeError:
            pass
        else:
            raise AssertionError("Native editor descriptor accepted a missing UI helper.")

release_version, records = builder.validate_sources()
assert len(builder.REVIEW_MEDIA_SHA256) == 4
for relative in builder.REVIEW_MEDIA_SHA256:
    assert_forbidden_archive(zip_bytes({f"{builder.ARCHIVE_ROOT}/{relative}": b"tampered media component"}))
assert set(builder.UI_FONT_SHA256) == {"resources/fonts/HMBHangulUI/HMBHangulUI.woff2", "resources/fonts/HMBHangulUI/OFL.txt"}
for relative in builder.UI_FONT_SHA256:
    assert_forbidden_archive(zip_bytes({f"{builder.ARCHIVE_ROOT}/{relative}": b"tampered UI font component"}))
record_paths = tuple(str(record["path"]) for record in records)
assert record_paths == EXPECTED_SOURCE_FILES
assert len(records) == len(EXPECTED_SOURCE_FILES)
assert release_version == manifest["metadata"]["library_version"]
assert release_version == RELEASE_VERSION
record_by_path = {str(record["path"]): record for record in records}
assert set(record_by_path) == set(EXPECTED_SOURCE_FILES)
assert all(
    record_by_path[path]["install"] is True
    for path in EXPECTED_RUNTIME_INSTALL_FILES
)
assert all(
    record_by_path[path]["install"] is False
    for path in EXPECTED_DISTRIBUTION_ONLY_FILES
)

release_records = builder.make_release_records(release_version, records)
builder.validate_release_inventory(release_version, release_records)
release_record_by_path = {
    str(record["path"]): record for record in release_records
}
closure_manifest = json.loads(
    release_record_by_path[builder.RELEASE_MANIFEST_PATH]["data"].decode("utf-8")
)
assert closure_manifest["release_label"] == RELEASE_LABEL
assert closure_manifest["release_version"] == RELEASE_VERSION
assert closure_manifest["file_count"] == len(EXPECTED_SOURCE_FILES)
assert closure_manifest["install_file_count"] == len(EXPECTED_RUNTIME_INSTALL_FILES)
assert closure_manifest["distribution_file_count"] == len(EXPECTED_DISTRIBUTION_ONLY_FILES)
closure_by_path = {
    str(record["path"]): record for record in closure_manifest["files"]
}
assert all(
    closure_by_path[path]["install"] is True
    for path in EXPECTED_RUNTIME_INSTALL_FILES
)
assert all(
    closure_by_path[path]["install"] is False
    for path in EXPECTED_DISTRIBUTION_ONLY_FILES
)

# A vertical tab also splits lines in Python, but it changes the published checksum file.
checksum_records = [dict(record) for record in release_records]
checksum_record = next(r for r in checksum_records if r["path"] == builder.SHA256SUMS_PATH)
assert checksum_record["data"].endswith(b"\n")
changed_checksums = checksum_record["data"][:-1] + b"\x0b"
checksum_record.update(data=changed_checksums, sha256=builder.digest(changed_checksums))
for check in (
    lambda: builder.validate_release_inventory(release_version, checksum_records),
    lambda: builder.read_validated_release_archive(builder.make_archive(checksum_records)),
):
    try:
        check()
    except RuntimeError as error:
        assert "checksum inventory" in str(error)
    else:
        raise AssertionError("A noncanonical checksum separator was accepted.")

# Keep every other closure field and checksum internally consistent so this
# mutation is rejected specifically because the public label is not approved.
tampered_release_records = [dict(record) for record in release_records]
tampered_manifest_record = next(
    record
    for record in tampered_release_records
    if record["path"] == builder.RELEASE_MANIFEST_PATH
)
tampered_manifest = json.loads(tampered_manifest_record["data"].decode("utf-8"))
tampered_manifest["release_label"] = "v0.7.99"
tampered_manifest_data = (
    json.dumps(tampered_manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
).encode("utf-8")
tampered_manifest_record.update(
    bytes=len(tampered_manifest_data),
    data=tampered_manifest_data,
    sha256=builder.digest(tampered_manifest_data),
)
tampered_checksum_record = next(
    record
    for record in tampered_release_records
    if record["path"] == builder.SHA256SUMS_PATH
)
tampered_checksum_data = (
    "\n".join(
        f'{record["sha256"]}  {record["path"]}'
        for record in tampered_release_records
        if record["path"] != builder.SHA256SUMS_PATH
    )
    + "\n"
).encode("utf-8")
tampered_checksum_record.update(
    bytes=len(tampered_checksum_data),
    data=tampered_checksum_data,
    sha256=builder.digest(tampered_checksum_data),
)
try:
    builder.validate_release_inventory(release_version, tampered_release_records)
except RuntimeError:
    pass
else:
    raise AssertionError("A mismatched release-manifest label was accepted.")

assert set(release_record_by_path) == {
    *EXPECTED_SOURCE_FILES,
    builder.RELEASE_MANIFEST_PATH,
    builder.SHA256SUMS_PATH,
}
archive_date_time = builder.current_zip_date_time()
assert abs((datetime.now() - datetime(*archive_date_time)).total_seconds()) < 5
first_archive = builder.make_archive(release_records, archive_date_time)
second_archive = builder.make_archive(release_records, archive_date_time)
assert first_archive == second_archive
builder.validate_archive(first_archive, release_records, archive_date_time)
for canonical_crlf_member in builder.CANONICAL_CRLF_SOURCE_FILES:
    canonical_record = next(
        record
        for record in records
        if record["path"] == canonical_crlf_member.as_posix()
    )
    canonical_data = canonical_record["data"]
    assert b"\r\n" in canonical_data
    assert b"\n" not in canonical_data.replace(b"\r\n", b"")
    assert builder.canonical_release_source_data(
        canonical_crlf_member,
        canonical_data.replace(b"\r\n", b"\n"),
    ) == canonical_data


# Git and working checkouts must produce one package, including checksum and
# closure metadata, even when source text has LF, CRLF, or mixed line endings.
expected_lf_members = {
    PurePosixPath(relative)
    for relative in EXPECTED_SOURCE_FILES
    if PurePosixPath(relative).suffix in {".py", ".js", ".json", ".md", ".txt", ".sh", ".cs"}
    or relative in {"LICENSE", "resources/media-tools/COPYING.GPLv2"}
}
expected_text_members = expected_lf_members | builder.CANONICAL_CRLF_SOURCE_FILES
checkout_source_records = {}
reference_fingerprint = builder.canonical_source_fingerprint(records)
for form in ("lf", "crlf", "mixed"):
    raw_sources, canonical_sources = [], []
    for record in records:
        member = PurePosixPath(str(record["path"]))
        data = bytes(record["data"])
        if member in expected_text_members:
            lf_data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            if form == "lf":
                data = lf_data
            elif form == "crlf":
                data = lf_data.replace(b"\n", b"\r\n")
            else:
                parts = lf_data.split(b"\n")
                data = b"".join(
                    part + (b"\r\n" if index % 2 else b"\n")
                    for index, part in enumerate(parts[:-1])
                ) + parts[-1]
        raw_sources.append(dict(record, data=data, bytes=len(data), sha256=builder.digest(data)))
        canonical = builder.canonical_release_source_data(member, data)
        canonical_sources.append(dict(
            record, data=canonical, bytes=len(canonical), sha256=builder.digest(canonical),
        ))
    assert builder.canonical_source_fingerprint(raw_sources) == reference_fingerprint, (
        f"{form} checkout changed the release parity fingerprint."
    )
    canonical_release = builder.make_release_records(release_version, canonical_sources)
    builder.validate_release_inventory(release_version, canonical_release)
    checkout_archive = builder.make_archive(canonical_release, archive_date_time)
    builder.validate_archive(checkout_archive, canonical_release, archive_date_time)
    assert checkout_archive == first_archive, f"{form} checkout changed the release ZIP."
    checkout_source_records[form] = raw_sources
assert builder.CANONICAL_LF_SOURCE_FILES == expected_lf_members
assert not builder.CANONICAL_LF_SOURCE_FILES & builder.CANONICAL_CRLF_SOURCE_FILES
for member in expected_lf_members:
    assert b"\r" not in record_by_path[member.as_posix()]["data"]
# A file suffix alone gives no authority to rewrite binary or unlisted bytes.
binary_probe = b"\x00\xffA\r\nB\rC\n"
for member in (
    builder.BUNDLED_AGENT_POLICY_MEMBER,
    PurePosixPath("unlisted.py"),
    PurePosixPath("resources/unknown.bin"),
):
    assert builder.canonical_release_source_data(member, binary_probe) == binary_probe
assert record_by_path[builder.BUNDLED_AGENT_POLICY_MEMBER.as_posix()]["data"] == (
    ROOT / Path(builder.BUNDLED_AGENT_POLICY_MEMBER)
).read_bytes()

def sources_at_version(source_records, version):
    versioned = []
    for record in source_records:
        updated = dict(record)
        data = bytes(record["data"])
        if record["path"] == "griptape-nodes-library.json":
            payload = json.loads(data.decode("utf-8"))
            payload["metadata"]["library_version"] = version
            data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        elif record["path"] == "SBOM.spdx.json":
            payload = json.loads(data.decode("utf-8"))
            payload["name"] = f"HMB_GP_Production-{version}"
            payload["documentNamespace"] = f"https://hmb.local/spdx/HMB_GP_Production/{version}"
            next(item for item in payload["packages"]
                 if item["SPDXID"] == "SPDXRef-HMB-GP-Production")["versionInfo"] = version
            data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        updated.update(bytes=len(data), data=data, sha256=builder.digest(data))
        versioned.append(updated)
    return versioned


previous_version_parts = builder.release_version_parts(RELEASE_VERSION)
# Patch zero has no preceding technical patch. Exercise its real 0 -> 1 pair
# with complete, version-stamped archives rather than inventing patch -1 or
# allowing a cross-minor predecessor.
zero_patch = previous_version_parts[2] == 0
previous_version = (RELEASE_VERSION if zero_patch else
    f"{previous_version_parts[0]}.{previous_version_parts[1]}.{previous_version_parts[2] - 1}")
pair_current_version = (f"{previous_version_parts[0]}.{previous_version_parts[1]}.1"
                        if zero_patch else RELEASE_VERSION)
pair_current_records = sources_at_version(records, pair_current_version) if zero_patch else records
previous_source_records = sources_at_version(records, previous_version)
previous_release_records = builder.make_release_records(
    previous_version, previous_source_records
)
builder.validate_release_inventory(previous_version, previous_release_records)
previous_archive = builder.make_archive(previous_release_records, archive_date_time)
parity_result = builder.validate_release_pair_parity(
    previous_archive,
    pair_current_version,
    pair_current_records,
)
assert parity_result["reference_version"] == previous_version
assert parity_result["current_version"] == pair_current_version
assert parity_result["functional_file_count"] == len(EXPECTED_SOURCE_FILES)
for invalid_current in (
    f"{previous_version_parts[0]}.{previous_version_parts[1]}.{builder.release_version_parts(previous_version)[2] + 2}",
    f"{previous_version_parts[0]}.{previous_version_parts[1] + 1}.1",
):
    try:
        builder.validate_release_pair_parity(previous_archive, invalid_current,
                                             sources_at_version(records, invalid_current))
    except RuntimeError:
        pass
    else:
        raise AssertionError("Release parity accepted a skipped patch or cross-minor pair.")

lf_previous_sources = [dict(record) for record in previous_source_records]
for lf_record in lf_previous_sources:
    member = PurePosixPath(str(lf_record["path"]))
    if member not in builder.CANONICAL_CRLF_SOURCE_FILES:
        continue
    lf_data = bytes(lf_record["data"]).replace(b"\r\n", b"\n")
    lf_record.update(
        bytes=len(lf_data),
        data=lf_data,
        sha256=builder.digest(lf_data),
    )
lf_previous_archive = builder.make_archive(
    builder.make_release_records(previous_version, lf_previous_sources),
    archive_date_time,
)
builder.validate_release_pair_parity(
    lf_previous_archive,
    pair_current_version,
    pair_current_records,
)

tampered_previous_sources = [dict(record) for record in previous_source_records]
tampered_python_record = next(
    record
    for record in tampered_previous_sources
    if record["path"] == "HMBVideoPickerLibrary.py"
)
tampered_python_data = bytes(tampered_python_record["data"]).replace(
    b"MAX_SELECTED_VIDEOS = 10", b"MAX_SELECTED_VIDEOS = 9", 1,
)
assert tampered_python_data != tampered_python_record["data"]
tampered_python_record.update(
    bytes=len(tampered_python_data),
    data=tampered_python_data,
    sha256=builder.digest(tampered_python_data),
)
tampered_previous_archive = builder.make_archive(
    builder.make_release_records(previous_version, tampered_previous_sources),
    archive_date_time,
)
try:
    builder.validate_release_pair_parity(
        tampered_previous_archive,
        pair_current_version,
        pair_current_records,
    )
except RuntimeError:
    pass
else:
    raise AssertionError("Release parity accepted a Python behavior change.")
with tempfile.TemporaryDirectory(prefix="hmb-release-parity-") as temporary_root:
    temporary_path = Path(temporary_root)
    previous_archive_path = (
        temporary_path
        / f"HMB_GP_Production_{builder.release_label_for_version(previous_version)}"
        "_Runtime.zip"
    )
    previous_archive_path.write_bytes(previous_archive)
    # The zero-patch fixture's next odd source tree differs only by the two
    # version fields. All ZIP, hash, signature and parity checks remain real.
    validation_context = (mock.patch.object(builder, "validate_sources",
        return_value=(pair_current_version, pair_current_records)) if zero_patch else nullcontext())
    label_context = (mock.patch.object(builder, "RELEASE_LABEL",
        builder.release_label_for_version(pair_current_version)) if zero_patch else nullcontext())
    with validation_context, label_context:
        checked_pair = builder.check_parity(previous_archive_path, builder.digest(previous_archive))
        assert checked_pair["parity"] is True
        assert checked_pair["current_release_version"] == pair_current_version
        assert checked_pair["current_release_label"] == builder.release_label_for_version(pair_current_version)
        try:
            builder.check_parity(previous_archive_path, "0" * 64)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Release parity accepted the wrong trusted ZIP SHA256.")
    current_parts = builder.release_version_parts(RELEASE_VERSION)
    if current_parts[2] % 2 == 0:
        current_archive_path = temporary_path / builder.ARCHIVE_NAME
        current_archive_path.write_bytes(first_archive)
        proof_path = temporary_path / "hmb-release-parity.json"
        written_proof = builder.write_parity_proof(
            proof_path,
            current_archive_path,
        )
        assert written_proof["tested_even_version"] == RELEASE_VERSION
        target_odd_version = written_proof["target_odd_version"]
        proof_payload = json.loads(proof_path.read_text(encoding="utf-8"))
        local_proof = builder.check_local_parity_proof(proof_path, current_archive_path)
        assert local_proof["local_candidate_only"] is True
        assert local_proof["team_release_authorized"] is False
        assert local_proof["local_version"] == RELEASE_VERSION
        assert local_proof["tested_even_archive_sha256"] == builder.digest(first_archive)
        checked_archive = builder.check_output(current_archive_path)
        with mock.patch.object(builder, "check_output", return_value=dict(checked_archive, archive_sha256="0" * 64)):
            try:
                builder.check_local_parity_proof(proof_path, current_archive_path)
            except RuntimeError as error:
                assert "changed during" in str(error)
            else:
                raise AssertionError("Local proof accepted an archive changed after package validation.")
            try:
                builder.write_parity_proof(temporary_path / "changed-archive-proof.json", current_archive_path)
            except RuntimeError as error:
                assert "changed during" in str(error)
            else:
                raise AssertionError("Parity proof was written for an archive changed after validation.")
        wrong_archive_proof = dict(proof_payload, tested_even_archive_sha256="0" * 64)
        proof_path.write_text(json.dumps(wrong_archive_proof), encoding="utf-8")
        try:
            builder.check_local_parity_proof(proof_path, current_archive_path)
        except RuntimeError as error:
            assert "does not identify" in str(error)
        else:
            raise AssertionError("Local proof accepted a different archive identity.")
        proof_path.write_text(json.dumps(proof_payload), encoding="utf-8")
        # The local-only command must not silently turn an even candidate into
        # an approved team release, and the original odd-only gate stays strict.
        try:
            builder.check_parity_proof(proof_path)
        except RuntimeError as error:
            assert "odd team version" in str(error)
        else:
            raise AssertionError("Team proof gate accepted a local even release.")
    else:
        tested_even_version = (
            f"{current_parts[0]}.{current_parts[1]}.{current_parts[2] - 1}"
        )
        target_odd_version = RELEASE_VERSION
        proof_payload = {
            "canonical_source_sha256": builder.canonical_source_fingerprint(records),
            "schema": builder.RELEASE_PARITY_PROOF_SCHEMA,
            "target_odd_release_label": builder.release_label_for_version(
                target_odd_version
            ),
            "target_odd_version": target_odd_version,
            "tested_even_archive_sha256": builder.digest(first_archive),
            "tested_even_release_label": builder.release_label_for_version(
                tested_even_version
            ),
            "tested_even_version": tested_even_version,
            "version": builder.RELEASE_PARITY_PROOF_VERSION,
        }
    validated_proof = builder.validate_parity_proof_payload(
        proof_payload,
        target_odd_version,
        records,
    )
    assert validated_proof["parity"] is True
    for form, checkout_sources in checkout_source_records.items():
        assert builder.validate_parity_proof_payload(
            proof_payload, target_odd_version, checkout_sources,
        )["parity"] is True, f"{form} checkout rejected a truthful release proof."
    mutated_proof_sources = [dict(record) for record in records]
    mutated_proof_record = next(
        record
        for record in mutated_proof_sources
        if record["path"] == "HMBVideoPickerLibrary.py"
    )
    mutated_proof_record["data"] = bytes(mutated_proof_record["data"]).replace(
        b"MAX_SELECTED_VIDEOS = 10", b"MAX_SELECTED_VIDEOS = 9", 1,
    )
    assert mutated_proof_record["data"] != record_by_path["HMBVideoPickerLibrary.py"]["data"]
    try:
        builder.validate_parity_proof_payload(
            proof_payload,
            target_odd_version,
            mutated_proof_sources,
        )
    except RuntimeError:
        pass
    else:
        raise AssertionError("Parity proof accepted a behavior-surface mutation.")
check_result = builder.check()
assert check_result["validated"] is True
assert check_result["file_count"] == len(EXPECTED_SOURCE_FILES) + 2
assert check_result["source_file_count"] == len(EXPECTED_SOURCE_FILES)
assert check_result["install_file_count"] == len(EXPECTED_RUNTIME_INSTALL_FILES)
assert check_result["distribution_file_count"] == len(EXPECTED_DISTRIBUTION_ONLY_FILES)
assert check_result["policy_delivery"] == "bundled-signed-dat"
assert "policy_version" not in check_result
assert "policy_contract_sha256" not in check_result
assert check_result["release_label"] == RELEASE_LABEL
assert check_result["release_version"] == RELEASE_VERSION

configured_secret_values = tuple(
    value.encode("utf-8")
    for name in EXPECTED_SECRET_NAMES
    if len(value := os.environ.get(name, "")) >= 8
)

with zipfile.ZipFile(io.BytesIO(first_archive), "r") as archive:
    infos = archive.infolist()
    assert len(infos) == len(release_records)
    assert archive.testzip() is None
    expected_names = [
        f"{builder.ARCHIVE_ROOT}/{record['path']}" for record in release_records
    ]
    assert [info.filename for info in infos] == expected_names
    assert {info.date_time for info in infos} == {archive_date_time}
    dat_members = [
        info for info in infos
        if PurePosixPath(info.filename).suffix.casefold() == ".dat"
    ]
    assert len(dat_members) == len(builder.BUNDLED_PROJECT_POLICIES)
    assert {PurePosixPath(*PurePosixPath(info.filename).parts[-4:]) for info in dat_members} == set(builder.BUNDLED_PROJECT_POLICIES)

    for info in infos:
        member = PurePosixPath(info.filename)
        lowered = info.filename.casefold()
        relative = member.relative_to(builder.ARCHIVE_ROOT).as_posix()
        # The signed Agent DAT is the sole permitted policy artifact. Private
        # keys, PEM files, other DAT files and review/source documents remain
        # forbidden, including look-alike paths.
        if PurePosixPath(relative) in builder.BUNDLED_PROJECT_POLICIES:
            assert member.suffix.casefold() == ".dat"
            builder.verify_signed_agent_policy_bytes(archive.read(info), builder.BUNDLED_PROJECT_POLICIES[PurePosixPath(relative)])
        else:
            assert member.suffix.casefold() not in FORBIDDEN_SUFFIXES
        if "/resources/agent/" in f"/{lowered}":
            assert (PurePosixPath(relative) in builder.BUNDLED_PROJECT_POLICIES
                    or PurePosixPath(relative) in builder.PROJECT_METADATA)
        assert "/resources/policy/" not in f"/{lowered}"
        assert "/policies/" not in f"/{lowered}"
        assert not re.search(
            r"(^|/)(?:credentials|secrets)[^/]*\.json$",
            lowered,
        )
        assert not re.search(r"(^|/)(?:id_rsa|id_ed25519)[^/]*$", lowered)
        content = archive.read(info)
        assert content == release_record_by_path[relative]["data"]
        assert PRIVATE_KEY_HEADER.search(content) is None
        assert not any(pattern.search(content) for pattern in COMMON_TOKEN_PATTERNS)
        assert not any(secret in content for secret in configured_secret_values)
        assert not any(marker in content for marker in FORBIDDEN_PACKAGE_POLICY_MARKERS)
        assert not any(marker in content for marker in RETIRED_USAGE_MARKERS)
        if relative == "_hmb_seedance_stock_request.py":
            assert not any(name in content for name in (b"griptape_nodes_library", b"_submit_generation", b"_process_generation", b"httpx", b"urllib.request"))
        assert not any(marker in content for marker in RETIRED_DIRECT_PROVIDER_MARKERS), relative

# The exact signed runtime DAT is allowed, while all other DAT and policy
# documents remain forbidden. Inspect nested ZIPs because installers may wrap
# the library ZIP in another ZIP.
safe_nested = zip_bytes({"docs/readme.txt": b"safe"})
builder.validate_no_policy_artifacts_in_zip(
    zip_bytes({"package/safe.zip": safe_nested})
)
assert_forbidden_archive(zip_bytes({"package/hmb_agent_core.dat": b"sealed"}))
signed_dat = (ROOT / "resources" / "agent" / "superwings12" / "hmb_agent_core.dat").read_bytes()
builder.verify_signed_agent_policy_bytes(signed_dat)
for member, project_id in builder.BUNDLED_PROJECT_POLICIES.items():
    encoded = (ROOT / Path(member)).read_bytes()
    builder.verify_signed_agent_policy_bytes(encoded, project_id)
    builder.validate_no_policy_artifacts_in_zip(zip_bytes({str(member): encoded}))
    for other, other_id in builder.BUNDLED_PROJECT_POLICIES.items():
        if other_id != project_id:
            assert_forbidden_archive(zip_bytes({str(other): encoded}))
for member, expected in builder.PROJECT_METADATA.items():
    descriptor = (ROOT / Path(member)).read_bytes()
    assert json.loads(descriptor) == expected
    builder.validate_no_policy_artifacts_in_zip(zip_bytes({f"HMB_GP_Production/{member}": descriptor}))
    for invalid in (
        {**expected, "policy": "must never embed plaintext policy"},
        {**expected, "runtime_path": "../../outside.dat"},
        {**expected, "project_id": "unregistered"},
        {**expected, "status": "ready" if expected["status"] == "pending" else "pending"},
    ):
        malicious = zip_bytes({f"HMB_GP_Production/{member}": json.dumps(invalid).encode()})
        assert_forbidden_archive(zip_bytes({"package/library.zip": malicious}))
    duplicate = descriptor.rstrip().rstrip(b"}") + b', "status": "pending"}'
    assert_forbidden_archive(zip_bytes({str(member): duplicate}))
for forbidden in (
    "resources/agent/hmb_agent_core.dat",
    "resources/agent/Dinoster5/hmb_agent_core.dat",
    "resources/agent/Katuri8/hmb_agent_core.dat",
    "resources/agent/unregistered/project.json",
    "resources/agent/superwings12/policy.txt",
):
    assert_forbidden_archive(zip_bytes({forbidden: signed_dat}))
builder.make_archive(
    [{"path": "resources/agent/superwings12/hmb_agent_core.dat", "data": signed_dat}],
    archive_date_time,
)
builder.validate_no_policy_artifacts_in_zip(
    zip_bytes(
        {
            "package/library.zip": zip_bytes(
                {"HMB_GP_Production/resources/agent/superwings12/hmb_agent_core.dat": signed_dat}
            )
        }
    )
)
assert_forbidden_archive(
    zip_bytes(
        {
            "package/library.zip": zip_bytes(
                {"policies/HMB_Agent_Policies_8_KO.txt": b"review"}
            )
        }
    )
)
assert_forbidden_archive(
    zip_bytes({"resources/policy/canonical/HMB_Agent_Policies_8_EN.txt": b"source"})
)
assert_forbidden_archive(zip_bytes({"package/policy/canonical.txt": b"source"}))
assert_forbidden_archive(zip_bytes({"HMB_Agent_Policies_8_EN.txt": b"source"}))
assert_forbidden_archive(zip_bytes({"HMB_Agent_Policy.txt": b"source"}))
assert_forbidden_archive(
    zip_bytes(
        {
            "package/library.zip": zip_bytes(
                {"HMB_Agent_Policies_8_EN.txt": b"source"}
            )
        }
    )
)

gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
assert "resources/policy/" in gitignore
assert "policies/" in gitignore
assert "**/hmb_agent_core.dat" in gitignore
assert "!resources/agent/superwings12/hmb_agent_core.dat" in gitignore

print("HMB bundled signed-DAT release/credential boundary regression: PASS")
