from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import io
import json
import os
import re
import tempfile
import tomllib
import zipfile
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
RELEASE_LABEL = "v1.0.95"
RELEASE_VERSION = "1.0.95"
ARCHIVE_NAME = f"HMB_GP_Production_{RELEASE_LABEL}_Runtime.zip"
ARCHIVE_PATH = DIST / ARCHIVE_NAME
ARCHIVE_ROOT = "HMB_GP_Production"
POLICY_DELIVERY = "bundled-signed-dat"
SHOT_ROUTING_PROTOCOL_VERSION = "2026-08-20.shot-routing.v1"
RELEASE_MANIFEST_PATH = "release-manifest.json"
SHA256SUMS_PATH = "SHA256SUMS"
REPRODUCIBLE_ZIP_MODE = 0o100644
RELEASE_PARITY_PROOF_SCHEMA = "hmb-release-pair-parity"
RELEASE_PARITY_PROOF_VERSION = 1
MAX_NESTED_ARCHIVE_DEPTH = 3
MAX_NESTED_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 128 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 4096
STRICT_SEMVER_PATTERN = re.compile(
    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
)

WIDGET_FILES = {
    "HMBAgentLibraryWidget": "widgets/HMBAgentLibraryWidget.js",
    "HMBAnalysisAgentWidget": "widgets/HMBAnalysisAgentWidget.js",
    "HMBColorLUTLibraryWidget": "widgets/HMBColorLUTLibraryWidget.js",
    "HMBFinishLookLibraryWidget": "widgets/HMBFinishLookLibraryWidget.js",
    "HMBImageAssetLibraryWidget": "widgets/HMBImageAssetLibraryWidget.js",
    "HMBImageAssetThumbnailPatchBridgeWidget": "widgets/HMBImageAssetThumbnailPatchBridgeWidget.js",
    "HMBImageGenerationWidget": "widgets/HMBImageGenerationWidget.js",
    "HMBImageLoaderWidget": "widgets/HMBImageLoaderWidget.js",
    "HMBImageBashWidget": "widgets/HMBImageBashWidget.js",
    "HMBPromptLibraryScopedBindingWidget": "widgets/HMBPromptLibraryScopedBindingWidget.js",
    "HMBSoundLibraryWidget": "widgets/HMBSoundLibraryWidget.js",
    "HMBSeedanceGenerationWidget": "widgets/HMBSeedanceGenerationWidget.js",
    "HMBVideoPickerCommandBridgeWidget": "widgets/HMBVideoPickerCommandBridgeWidget_v032.js",
    "HMBVideoPickerLibraryWidget": "widgets/HMBVideoPickerLibraryWidget_v032.js",
}

RUNTIME_INSTALL_FILES = (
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
    *WIDGET_FILES.values(),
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
EDITOR_0130_OVERLAY_FILES = (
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
DISTRIBUTION_ONLY_FILES = (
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
    *EDITOR_0130_OVERLAY_FILES,
)
SOURCE_FILES = (*RUNTIME_INSTALL_FILES, *DISTRIBUTION_ONLY_FILES)
CANONICAL_CRLF_SOURCE_FILES = {
    PurePosixPath("Install_HMB_GP_Production.ps1"),
    PurePosixPath("resources/editor/flow-window/Start-HmbFlowWindow.ps1"),
}
CANONICAL_LF_SOURCE_FILES = {
    PurePosixPath(relative)
    for relative in SOURCE_FILES
    if PurePosixPath(relative).suffix.casefold() in {".py", ".js", ".json", ".md", ".txt", ".sh", ".cs"}
    or relative in {"LICENSE", "resources/media-tools/COPYING.GPLv2"}
}
if len(RUNTIME_INSTALL_FILES) != 135 or len(DISTRIBUTION_ONLY_FILES) != 24:
    raise RuntimeError("Runtime/distribution release boundary count mismatch.")
if set(RUNTIME_INSTALL_FILES) & set(DISTRIBUTION_ONLY_FILES):
    raise RuntimeError("Runtime and distribution-only release files overlap.")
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
FORBIDDEN_RELEASE_CONTENT_MARKERS = (
    b"resources/policy/HMB_GP_Production_Rule",
)
# A policy source must be rejected by filename even when an adversarial nested
# archive omits the usual ``resources/policy`` or ``policies`` directory. This
# deliberately covers English canonical names as well as local Korean reviews.
POLICY_DOCUMENT_NAME = re.compile(r"(?i)polic(?:y|ies)")
PRIVATE_KEY_HEADER = re.compile(
    rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
)
BUNDLED_AGENT_POLICY_MEMBER = PurePosixPath("resources/agent/superwings12/hmb_agent_core.dat")
BUNDLED_PROJECT_POLICIES = {
    BUNDLED_AGENT_POLICY_MEMBER: "superwings12",
    PurePosixPath("resources/agent/Katuri8/hmb_agent_core.dat"): "katuri8",
}
PROJECT_METADATA = {
    PurePosixPath("resources/agent/Dinoster5/project.json"): {
        "project_id": "dinoster5", "project_name": "다이노스터", "status": "pending",
    },
    PurePosixPath("resources/agent/Katuri8/project.json"): {
        "project_id": "katuri8", "project_name": "까투리8", "status": "ready",
    },
    PurePosixPath("resources/agent/superwings12/project.json"): {
        "project_id": "superwings12", "project_name": "슈퍼윙즈12", "status": "ready",
    },
}
AGENT_POLICY_SOURCE_ENV = "HMB_AGENT_POLICY_SOURCE_PATH"
DEFAULT_AGENT_POLICY_SOURCE = Path(
    r"D:\AI\HMB_Agent_Core_Manager\build\hmb_agent_core.dat"
)
COMMON_TOKEN_PATTERNS = (
    re.compile(rb"AKIA[0-9A-Z]{16}"),
    re.compile(rb"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(rb"gh[opsu]_[A-Za-z0-9]{30,}"),
    re.compile(rb"sk-[A-Za-z0-9_-]{20,}"),
)
STANDARD_AGENT_LIBRARY_ENV = "HMB_GRIPTAPE_STANDARD_LIBRARY_PATH"
STANDARD_AGENT_MANIFEST_NAME = "griptape_nodes_library.json"
APPROVED_AGENT_MODEL_ORDER_SHA256 = "31e939bab344a34b23b18b32b99e4ac8c52c3a4475b880d37669e62b9333c498"
STANDARD_AGENT_MODEL_CATALOG_SHA256 = (
    "238491ff9acde52694ff8c7dedac83f2550ca6c4ea1011ee0c1edfb4127484db"
)
EXPECTED_EDITOR_DEPENDENCIES = frozenset((
    "httpx>=0.29,<1", "imageio-ffmpeg==0.6.0", "Pillow>=12.3.0,<14",
    "anthropic>=1.15,<3", "boto3>=1.42.63,<2", "cohere>=5.20.6,<8",
    "dateparser==1.4.1", "asteval==1.0.9", "ddgs==9.14.4", "exa-py==2.15.0", "trafilatura==2.1.0",
))
REVIEW_MEDIA_SHA256 = {
    "resources/media-tools/win64/ffmpeg.exe": "b3a2c9930af7512cc657972ab42775fb7b4c9eb99d5b5044ce440a4c87fd7619",
    "resources/media-tools/win64/ffprobe.exe": "c8b359e523b8b3073b1788bdfb597e8b35443cb87d2d126aced33ec9ba832c06",
    "resources/media-tools/source/ffmpeg-7.1.5.tar.xz": "de668509caf9e35e3cd162473441fdb29538c6d96ed080292b3cf9e6fc5d558f",
    "resources/media-tools/source/x264-31e19f92f00c7003fa115047ce50978bc98c3a0d.tar.gz":
        "d053c9d86988d6bc78237ca5205865c5ddf99c98ef4cd9927eec8f6d388f6dd9",
}
PILLOW_DECLARATION_COMMENT = (
    "Declared editor dependency: Pillow>=12.3.0,<14. No Pillow distribution "
    "is bundled; a compatible host-installed version is reused."
)
UI_FONT_SHA256 = {
    "resources/fonts/HMBHangulUI/HMBHangulUI.woff2": "04e741bd3991fa75264874044cea9c87a13053911a4914da6a852993bfdbea9c",
    "resources/fonts/HMBHangulUI/OFL.txt": "2b9fb9c5e75aba8a881032fab6d81ae19c93fd9a80cad75715c6c4850bec2f9c",
}
WEBVIEW2_SDK_SHA256 = {
    "resources/editor/flow-window/Microsoft.Web.WebView2.Core.dll": "88a3b62f45225a811cdb85df6dfd95c2bff9a0e43e3b04f813b125eaca56cc9f",
    "resources/editor/flow-window/Microsoft.Web.WebView2.WinForms.dll": "29fc954c3fde1749817d158f3dd5ebe9efd3b3ce9708d86092fb1e9f023a1cb0",
    "resources/editor/flow-window/WebView2Loader.dll": "462b36fd1be6ca9f7563466a89e57c41ef4a4def3e0a84fa885d203aea4a3aaf",
    "resources/editor/flow-window/LICENSE.txt": "0af8f1b807512aae39c2ac1aa4d0cae65cabecb6fd554b8439a5162a0d6eca55",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_review_media_component(relative: str, data: bytes) -> None:
    expected = REVIEW_MEDIA_SHA256.get(relative)
    if expected is not None and digest(data) != expected:
        raise RuntimeError(f"Review media component checksum mismatch: {relative}")


def validate_native_editor_patch_sources() -> dict[str, Any]:
    """Bind the installer adapter to the reviewed native editor transformation.

    The upstream editor bundle is never redistributed. Installers transform the
    user's exact supported bundle locally, replace the approved prior helper,
    or accept the exact candidate as an idempotent no-op. These distribution
    files are part of release parity.
    """
    descriptor_path = ROOT / "resources/editor/native-editor-patch.json"
    if not descriptor_path.is_file() or descriptor_path.is_symlink():
        raise RuntimeError("Native editor patch descriptor is missing or linked.")
    payload = json.loads(descriptor_path.read_text(encoding="utf-8"))
    expected_keys = {
        "schema", "version", "source_profile", "bundle_name", "source_sha256",
        "candidate_sha256", "helper_path", "helper_sha256", "patcher_path", "patcher_sha256",
    }
    valid_keys = (expected_keys, expected_keys | {"previous_candidate"},
                  expected_keys | {"previous_candidates"})
    if not isinstance(payload, dict) or not any(
        set(payload) in (keys, keys | {"additional_profiles"}) for keys in valid_keys
    ):
        raise RuntimeError("Native editor patch descriptor boundary is invalid.")
    if (
        payload["schema"] != "hmb-native-editor-patch-release"
        or type(payload["version"]) is not int or payload["version"] != 1
        or payload["source_profile"] != "reviewed-stock"
        or payload["bundle_name"] != "index-DEZU41rc.js"
        or payload["source_sha256"] != "1a0429b88c6b8dd1c7e6e053836d03f734a4d6453f8886e0693527c7498909e2"
        or payload["helper_path"] != "resources/editor/hmb-color-lut-native-header.js"
        or payload["patcher_path"] != "tools/hmb_color_lut_native_header_patch.py"
    ):
        raise RuntimeError("Native editor patch target is not the reviewed editor.")
    for field in ("source_sha256", "candidate_sha256", "helper_sha256", "patcher_sha256"):
        if not isinstance(payload[field], str) or re.fullmatch(r"[0-9a-f]{64}", payload[field]) is None:
            raise RuntimeError("Native editor patch digest is invalid: " + field)
    if payload["candidate_sha256"] == payload["source_sha256"]:
        raise RuntimeError("Native editor patch candidate must differ from its pristine source.")
    if "previous_candidate" in payload and payload["previous_candidate"] != {
        "bundle_sha256": "7bad6f6517c781c54e6d2e0cf170f0b2ed3bdef28b3cca57be79cce54bdd11bf",
        "helper_sha256": "39e5901cc8aa37d1d11850a255bcc209ab4724afe488817fc3f684a72ab01b63",
    }:
        raise RuntimeError("Native editor previous candidate is not the reviewed patch.")
    reviewed_previous = [
        {
            "bundle_sha256": "6975596d5250b2276630df590025960583cf9bddc5593a9db0e2a5219c1f0281",
            "helper_sha256": "6b9e525b2b0f9d3c92a9578758adc6169f4571fa5aed645545d8f50599ba7fd4",
        },
        {
            "bundle_sha256": "847a776b7025cce083ec51c09fd3fb1eb6a5e75d942fc7dacfccc1f85701ed2e",
            "helper_sha256": "6b9e525b2b0f9d3c92a9578758adc6169f4571fa5aed645545d8f50599ba7fd4",
        },
        {
            "bundle_sha256": "de0b15a277ab314906ec4e7e5884bd4f09ba373a28b4b8ed164b5bc1da8a7df3",
            "helper_sha256": "6b9e525b2b0f9d3c92a9578758adc6169f4571fa5aed645545d8f50599ba7fd4",
        },
        {
            "bundle_sha256": "e397894f30dd692011930648e7c2eea77fa9b99839c1320d3c9ac84711454dfb",
            "helper_sha256": "6b9e525b2b0f9d3c92a9578758adc6169f4571fa5aed645545d8f50599ba7fd4",
        },
        {
            "bundle_sha256": "4af45dc09e3dc8f118f8086db554aa7f6facf18273e7fa4de4fd6d7edacda1fa",
            "helper_sha256": "84583526c3d7e878ede9dcec11f8cc5277a869d7ec8a6c782a960adcb20bafbb",
        },
        {
            "bundle_sha256": "ce9d79b8b16c6f7027126de77ac0684d2620614b36438bed39d0beffa32a018a",
            "helper_sha256": "46f068af7ac050025bc3209e27029c6a08e3d820d9442a63421b9c80c2b005f1",
        },
        {
            "bundle_sha256": "4f380025a84f3f3420e071d3ba3537ea037a2b0412966dbeb81eefde11ef4703",
            "helper_sha256": "9137f61f823747d2bc8b3a9077e3f93129db6c85c761f8ba6f9c635d526a5253",
        },
        {
            "bundle_sha256": "945a0de8241f15fc134fe9d1686d7da8b544e5bcc2f93cb6099fabcf0c862188",
            "helper_sha256": "67612a63afe072a654c2b2ce7c0ae98ffdce10f580799595c5542560c1c942bf",
        },
        {
            "bundle_sha256": "dd88eb46ec485a38078eb7f14b06a0ca980f6b0335e230dba3ac9b8b1ba2985d",
            "helper_sha256": "7233a7233759051e381563d3c76ec5a1df9703934264897f9815b64314ae1bd1",
        },
        {
            "bundle_sha256": "44b61f6d65543a34bcf94a0ed702f84ae55045653b3036ec9c73c224840038bf",
            "helper_sha256": "fd8523a5bf575cb26fe275da97dde0481829ec024ba5a97820f5eecd897f90bb",
        },
        {
            "bundle_sha256": "984a974edb6b7218b2ff5deb35eaffcf2979fcf6d8ccd5d5c2ca5fbb1fc15552",
            "helper_sha256": "e5b515d5cbd1652c1bcb66f7ffa411e6cb86e173163f93f9abee2082a66e74fc",
        },
        {
            "bundle_sha256": "86ee3125de3fc8a89af95a9140dc1fc81d3a426f6f03bfdfbe673b561ff87a5a",
            "helper_sha256": "03137c19feb8f4fa4d5e371eb52bae3aaaccf4afb6a29f0098e815bccf65ee25",
        },
        {
            "bundle_sha256": "c7100b21f4cca2fa55a368b9ac2740c923b5545c3a526005835b3fe47c65e343",
            "helper_sha256": "9d67418745b5264ec892835370da1d19a0695d878cb03c80de696f00601f52b5",
        },
        {
            "bundle_sha256": "5e358586ae4b47fd698225c640fb65a4ed5b53dd27a398aa291b0606501e3131",
            "helper_sha256": "34657ae82e7862d3c5fa798184623369537d798fe0b4baa313188e33fb15cec6",
        },
        {
            "bundle_sha256": "93b497d21995e23ef6707f0d3a3d39dd897a76d0388f7d7c9677d5cd54ef57c1",
            "helper_sha256": "2ed5f48b1c454039e84d9cba7499e290111e1d9f1038b157c0391aae794903f8",
        },
        {
            "bundle_sha256": "7bad6f6517c781c54e6d2e0cf170f0b2ed3bdef28b3cca57be79cce54bdd11bf",
            "helper_sha256": "39e5901cc8aa37d1d11850a255bcc209ab4724afe488817fc3f684a72ab01b63",
        },
    ]
    if "previous_candidates" in payload and not any(
        payload["previous_candidates"] == reviewed_previous[start:] for start in range(len(reviewed_previous) - 1)
    ):
        raise RuntimeError("Native editor previous candidates are not the reviewed patches.")
    for kind in ("patcher", "helper"):
        relative = payload[kind + "_path"]
        path = ROOT / relative
        if not path.is_file() or path.is_symlink():
            raise RuntimeError("Native editor patch source is missing or linked: " + relative)
        encoded = canonical_release_source_data(PurePosixPath(relative), path.read_bytes())
        if digest(encoded) != payload[kind + "_sha256"]:
            raise RuntimeError("Native editor patch descriptor hash mismatch: " + relative)
    patcher = ROOT / payload["patcher_path"]
    overlay_pins = next((ast.literal_eval(node.value) for node in ast.parse(patcher.read_bytes()).body
                         if isinstance(node, ast.Assign) and any(
                             isinstance(target, ast.Name) and target.id == "EDITOR_0130_OVERLAY_INPUTS"
                             for target in node.targets)), None)
    if not isinstance(overlay_pins, dict) or set(overlay_pins) != set(EDITOR_0130_OVERLAY_FILES):
        raise RuntimeError("Editor 0.130 overlay inputs are incomplete.")
    for relative, expected in overlay_pins.items():
        path = ROOT / relative
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 1024 * 1024:
            raise RuntimeError("Editor 0.130 overlay input is missing or linked: " + relative)
        if digest(canonical_release_source_data(PurePosixPath(relative), path.read_bytes())) != expected:
            raise RuntimeError("Editor 0.130 overlay input hash mismatch: " + relative)
    for constant, key in (
        ("EXPECTED_SOURCE_SHA256", "source_sha256"),
        ("SOURCE_PROFILE", "source_profile"),
        ("EXPECTED_BUNDLE_NAME", "bundle_name"),
    ):
        if module_string_constant(patcher, constant) != payload[key]:
            raise RuntimeError("Native editor patcher and descriptor target differ.")
    if "previous_candidate" in payload:
        for constant, key in (
            ("SUPPORTED_PREVIOUS_CANDIDATE_SHA256", "bundle_sha256"),
            ("SUPPORTED_PREVIOUS_HELPER_SHA256", "helper_sha256"),
        ):
            if module_string_constant(patcher, constant) != payload["previous_candidate"][key]:
                raise RuntimeError("Native editor patcher and previous candidate differ.")
    if "previous_candidates" in payload:
        prefixes = ("SUPPORTED_PRE_ARTWORK_FILTER", "SUPPORTED_PRE_BASKET_FOCUS", "SUPPORTED_PRE_HANDOFF", "SUPPORTED_PRE_BASKET", "SUPPORTED_FLOW_WINDOW",
                    "SUPPORTED_FLOW_ENTRY", "SUPPORTED_LINK_MODAL", "SUPPORTED_PRE_CONFIRM", "SUPPORTED_SOUND_READ_PREVIOUS", "SUPPORTED_REBIND_PREVIOUS", "SUPPORTED_CONNECTION_PREVIOUS", "SUPPORTED_CAPSULE_PREVIOUS", "SUPPORTED_LATEST", "SUPPORTED_RECENT",
                    "SUPPORTED_CURRENT", "SUPPORTED_PREVIOUS")
        prefixes = prefixes[len(prefixes) - len(payload["previous_candidates"]):]
        for row, prefix in zip(payload["previous_candidates"], prefixes, strict=True):
            for suffix, key in (("_CANDIDATE_SHA256", "bundle_sha256"), ("_HELPER_SHA256", "helper_sha256")):
                if module_string_constant(patcher, prefix + suffix) != row[key]:
                    raise RuntimeError("Native editor patcher and previous candidates differ.")
    # A profile is an integrity-bound descriptor, not evidence that an adapter
    # is approved. Runtime independently requires explicit readiness evidence.
    profiles = payload.get("additional_profiles", [])
    if not isinstance(profiles, list) or len(profiles) > 16:
        raise RuntimeError("Native editor adapter profiles are invalid.")
    seen = {payload["source_sha256"], payload["candidate_sha256"]}
    seen.update(row["bundle_sha256"] for row in payload.get("previous_candidates", []))
    if "previous_candidate" in payload:
        seen.add(payload["previous_candidate"]["bundle_sha256"])
    for profile in profiles:
        required = {
            "source_sha256", "candidate_sha256", "adapter_path", "adapter_sha256", "structural_fallback"
        }
        if (not isinstance(profile, dict) or not required.issubset(profile)
            or set(profile) - required - {"previous_candidate_sha256"}
            or profile["adapter_path"] != "tools/hmb_native_semantic_adapter.py"
            or profile["structural_fallback"] is not False):
            raise RuntimeError("Native editor adapter profile is invalid.")
        for field in ("source_sha256", "candidate_sha256", "adapter_sha256"):
            if not isinstance(profile[field], str) or re.fullmatch(r"[0-9a-f]{64}", profile[field]) is None:
                raise RuntimeError("Native editor adapter profile hash is invalid: " + field)
        source_hash, candidate_hash = profile["source_sha256"], profile["candidate_sha256"]
        if source_hash in seen or candidate_hash in seen or source_hash == candidate_hash:
            raise RuntimeError("Native editor adapter profile hash is duplicated.")
        previous = profile.get("previous_candidate_sha256", [])
        if (not isinstance(previous, list) or len(previous) > 64
                or any(not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None for value in previous)
                or len(set(previous)) != len(previous)
                or any(value in seen or value in (source_hash, candidate_hash) for value in previous)):
            raise RuntimeError("Native editor previous adapter candidates are invalid.")
        adapter = ROOT / profile["adapter_path"]
        if not adapter.is_file() or adapter.is_symlink() or adapter.stat().st_size > 4 * 1024 * 1024:
            raise RuntimeError("Native editor adapter is missing, linked or oversized.")
        encoded = canonical_release_source_data(PurePosixPath(profile["adapter_path"]), adapter.read_bytes())
        if digest(encoded) != profile["adapter_sha256"]:
            raise RuntimeError("Native editor adapter profile hash mismatch.")
        basket_ui = ROOT / "resources/editor/hmb-shot-basket.js"
        if not basket_ui.is_file() or basket_ui.is_symlink() or basket_ui.stat().st_size > 256 * 1024:
            raise RuntimeError("HMB Shot Basket UI is missing, linked or oversized.")
        basket_digest = digest(canonical_release_source_data(PurePosixPath("resources/editor/hmb-shot-basket.js"), basket_ui.read_bytes()))
        if basket_digest != module_string_constant(adapter, "_SHOT_BASKET_UI_SHA256"):
            raise RuntimeError("HMB Shot Basket UI hash mismatch.")
        for name, constant in (
            ("hmb-rodong-mart-launcher.webp", "_SHOT_BASKET_ARTWORK_SHA256"),
            ("hmb-rodong-mart-launcher-extra.webp", "_SHOT_BASKET_EXTRA_ARTWORK_SHA256"),
            ("hmb-rodong-mart-miners.webp", "_SHOT_BASKET_MINERS_ARTWORK_SHA256"),
            ("hmb-rodong-mart-dinoster.webp", "_SHOT_BASKET_DINOSTER_ARTWORK_SHA256"),
            ("hmb-rodong-mart-header.webp", "_SHOT_BASKET_HEADER_ARTWORK_SHA256"),
        ):
            artwork = basket_ui.with_name(name)
            if (not artwork.is_file() or artwork.is_symlink() or artwork.stat().st_size > 512 * 1024
                    or digest(artwork.read_bytes()) != module_string_constant(adapter, constant)):
                raise RuntimeError("HMB Rodong Mart launcher artwork is missing or differs from the approved asset.")
        seen.update((source_hash, candidate_hash))
        seen.update(previous)
    return payload


def verify_signed_agent_policy_bytes(encoded: bytes, project_id: str = "superwings12") -> dict[str, str]:
    """Verify the bundled policy with the same production trust implementation."""

    module_path = ROOT / "_hmb_common.py"
    spec = importlib.util.spec_from_file_location(
        "_hmb_release_policy_verifier", module_path
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Production Agent policy verifier is unavailable.")
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    decoded = common._decode_signed_agent_policy_envelope(encoded)
    if project_id not in BUNDLED_PROJECT_POLICIES.values():
        raise RuntimeError("Unregistered bundled Agent policy project.")
    allowed = (None, "", "superwings12") if project_id == "superwings12" else (project_id,)
    if decoded.get("project_id") not in allowed:
        raise RuntimeError("Bundled Agent policy project identity mismatch.")
    payload = common._validate_agent_policy_payload(decoded)
    return {
        "envelope_sha256": digest(encoded),
        "final_policy_version": str(payload["final_policy_version"]),
        "policy_pair_sha256": str(payload["policy_pair_sha256"]),
    }


def synchronize_bundled_agent_policy() -> dict[str, str]:
    """Mirror the approved Manager build DAT into the runtime package.

    Developer builds use the canonical Manager output (or the explicit CI
    override). Public/isolated validation may use the already mirrored DAT
    when that external build tree is unavailable. In both cases the exact
    production RSA verifier runs before packaging.
    """

    override = os.environ.get(AGENT_POLICY_SOURCE_ENV, "").strip()
    source = Path(override) if override else DEFAULT_AGENT_POLICY_SOURCE
    destination = ROOT / Path(BUNDLED_AGENT_POLICY_MEMBER.as_posix())
    encoded: bytes
    if source.exists():
        if not source.is_file() or source.is_symlink():
            raise RuntimeError("Canonical Agent policy source is invalid.")
        encoded = source.read_bytes()
        if not encoded or len(encoded) > 128 * 1024:
            raise RuntimeError("Canonical Agent policy source has an invalid size.")
        verify_signed_agent_policy_bytes(encoded)
        destination.parent.mkdir(parents=True, exist_ok=True)
        current = destination.read_bytes() if destination.is_file() else None
        if current != encoded:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=destination.name + ".",
                suffix=".tmp",
                dir=destination.parent,
                delete=False,
            ) as stream:
                temporary = Path(stream.name)
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.replace(temporary, destination)
            finally:
                if temporary.exists():
                    temporary.unlink()
    else:
        if not destination.is_file() or destination.is_symlink():
            raise RuntimeError(
                "Canonical Agent policy source and bundled fallback are unavailable."
            )
        encoded = destination.read_bytes()
    if (
        not destination.is_file()
        or destination.is_symlink()
        or destination.read_bytes() != encoded
    ):
        raise RuntimeError("Bundled Agent policy mirror is invalid.")
    return verify_signed_agent_policy_bytes(encoded)


def canonical_release_source_data(member: PurePosixPath, data: bytes) -> bytes:
    """Canonicalize declared release text without altering signed/binary bytes."""

    if member in CANONICAL_CRLF_SOURCE_FILES:
        normalized = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        return normalized.replace(b"\n", b"\r\n")
    if member in CANONICAL_LF_SOURCE_FILES:
        return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return data


def release_version_parts(release_version: str) -> tuple[int, int, int]:
    """Parse the exact Griptape-compatible technical SemVer triplet."""

    match = STRICT_SEMVER_PATTERN.fullmatch(release_version)
    if match is None:
        raise RuntimeError(
            "Technical release version must be strict major.minor.patch SemVer "
            "without leading zeroes."
        )
    return tuple(int(part) for part in match.groups())


def release_label_for_version(release_version: str) -> str:
    """Return the public label, padding only a one-digit technical patch."""

    major, minor, patch = release_version_parts(release_version)
    return f"v{major}.{minor}.{patch:02d}"


def validate_release_identity(
    release_label: str = RELEASE_LABEL,
    release_version: str = RELEASE_VERSION,
) -> None:
    expected_label = release_label_for_version(release_version)
    if release_label != expected_label:
        raise RuntimeError(
            "Public release label does not match the approved technical SemVer: "
            f"expected {expected_label}, got {release_label}."
        )


def module_string_constant(path: Path, name: str) -> str:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    matches: list[str] = []
    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if not any(isinstance(target, ast.Name) and target.id == name for target in targets):
            continue
        value = node.value
        if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
            raise RuntimeError(f"{name} must be a string literal in {path.name}.")
        matches.append(value.value)
    if len(matches) != 1:
        raise RuntimeError(f"Expected one {name} assignment in {path.name}.")
    return matches[0]


def node_model_usage_ids(
    library_manifest: dict[str, Any],
    class_name: str,
) -> tuple[str, ...]:
    """Return one node's exact, unique model-usage declaration."""

    nodes = library_manifest.get("nodes")
    if not isinstance(nodes, list):
        raise RuntimeError("Library node declarations are missing or invalid.")
    matches = [
        node
        for node in nodes
        if isinstance(node, dict) and node.get("class_name") == class_name
    ]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one {class_name} node declaration.")
    metadata = matches[0].get("metadata")
    declarations = metadata.get("declarations") if isinstance(metadata, dict) else None
    usages = [
        item
        for item in declarations if isinstance(item, dict) and item.get("type") == "model_usage"
    ] if isinstance(declarations, list) else []
    if len(usages) != 1:
        raise RuntimeError(f"Expected one {class_name} model-usage declaration.")
    raw_ids = usages[0].get("model_ids")
    if (
        not isinstance(raw_ids, list)
        or not raw_ids
        or any(not isinstance(item, str) or not item.strip() for item in raw_ids)
        or len(raw_ids) != len(set(raw_ids))
    ):
        raise RuntimeError(f"{class_name} model-usage declaration is invalid.")
    return tuple(raw_ids)


def library_model_catalog_providers(
    library_manifest: dict[str, Any],
) -> dict[str, Any]:
    """Return the sole library model catalog's provider mapping."""

    metadata = library_manifest.get("metadata")
    declarations = metadata.get("declarations") if isinstance(metadata, dict) else None
    catalogs = [
        item
        for item in declarations if isinstance(item, dict) and item.get("type") == "model_catalog"
    ] if isinstance(declarations, list) else []
    if len(catalogs) != 1:
        raise RuntimeError("Expected one library model catalog declaration.")
    providers = catalogs[0].get("providers")
    if not isinstance(providers, dict) or not providers:
        raise RuntimeError("Library model catalog providers are missing or invalid.")
    return providers


def library_model_catalog_ids(
    library_manifest: dict[str, Any],
) -> tuple[str, ...]:
    """Return the exact unique model ids declared by this library's catalog."""

    providers = library_model_catalog_providers(library_manifest)
    ids: list[str] = []
    for provider in providers.values():
        models = provider.get("models") if isinstance(provider, dict) else None
        if not isinstance(models, dict) or not models:
            raise RuntimeError("Library model catalog provider is missing models.")
        ids.extend(str(model_id) for model_id in models)
    if any(not model_id.strip() for model_id in ids) or len(ids) != len(set(ids)):
        raise RuntimeError("Library model catalog contains invalid or duplicate ids.")
    return tuple(ids)


def library_model_catalog_contract_sha256(
    library_manifest: dict[str, Any],
    *,
    exclude_model_id: str | None = None,
    exclude_model_ids: tuple[str, ...] = (),
) -> str:
    """Hash every provider and model field in the pinned Agent catalog subset."""

    providers = library_model_catalog_providers(library_manifest)
    excluded = {*exclude_model_ids, exclude_model_id} - {None}
    if excluded:
        providers = {
            key: {**provider, "models": {
                model_id: model for model_id, model in provider["models"].items()
                if model_id not in excluded
            }}
            for key, provider in providers.items() if set(provider["models"]) - excluded
        }
    canonical = json.dumps(
        providers,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return digest(canonical)


def standard_agent_manifest_candidates() -> tuple[Path, ...]:
    """Return explicit and conventional installed Standard Agent manifests."""

    candidates: list[Path] = []
    configured = str(os.environ.get(STANDARD_AGENT_LIBRARY_ENV, "") or "").strip()
    if configured:
        configured_path = Path(configured).expanduser()
        if configured_path.suffix.casefold() == ".json":
            candidates.append(configured_path)
        elif configured_path.name.casefold() == "agent.py":
            candidates.append(configured_path.parents[2] / STANDARD_AGENT_MANIFEST_NAME)
        elif configured_path.name.casefold() == "griptape_nodes_library":
            candidates.append(configured_path.parent / STANDARD_AGENT_MANIFEST_NAME)
        else:
            candidates.append(configured_path / STANDARD_AGENT_MANIFEST_NAME)
    candidates.append(
        Path.home()
        / "Documents"
        / "GriptapeNodes"
        / "libraries"
        / "griptape-nodes-library-standard"
        / STANDARD_AGENT_MANIFEST_NAME
    )
    unique: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate.resolve(strict=False)).casefold()
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return tuple(unique)


def validate_standard_agent_model_parity(
    library_manifest: dict[str, Any],
    *,
    compare_upstream: bool = False,
) -> Path | None:
    """Validate HMB's approved catalog and optionally compare a Standard checkout."""

    hmb_ids = node_model_usage_ids(library_manifest, "HMBAgentLibrary")
    if digest("\n".join(hmb_ids).encode("utf-8")) != APPROVED_AGENT_MODEL_ORDER_SHA256:
        raise RuntimeError("The approved HMB Agent model-usage declaration changed.")
    catalog_ids = set(library_model_catalog_ids(library_manifest))
    providers = library_model_catalog_providers(library_manifest)
    analysis_id = "gtc_gemini_4_argon"
    if (node_model_usage_ids(library_manifest, "HMBAnalysisAgent") != (analysis_id,)
            or providers.get("google", {}).get("models", {}).get(analysis_id) != {
                "display_name": "Gemini 4 Argon", "family": "Gemini",
                "provider_model_id": "gemini-4-argon", "key_support": "REQUIRES_GRIPTAPE_KEY",
            } or analysis_id in hmb_ids):
        raise RuntimeError("HMBAnalysisAgent Argon catalog declaration is invalid.")
    kling_id = "gtc_kling_4_0"
    if (node_model_usage_ids(library_manifest, "HMBSeedanceGeneration") != (kling_id,)
            or providers.get("kling") != {"display_name": "Kling AI", "models": {kling_id: {
                "display_name": "Kling 4.0", "family": "Kling", "provider_model_id": "kling-4.0",
                "key_support": "SUPPORTS_CUSTOMER_KEY_OR_GRIPTAPE_KEY",
            }}} or kling_id in hmb_ids):
        raise RuntimeError("HMBSeedanceGeneration Kling catalog declaration is invalid.")
    catalog_ids.difference_update((analysis_id, kling_id))
    catalog_contract_sha256 = library_model_catalog_contract_sha256(
        library_manifest, exclude_model_ids=(analysis_id, kling_id))
    if catalog_contract_sha256 != STANDARD_AGENT_MODEL_CATALOG_SHA256:
        raise RuntimeError(
            "HMBAgentLibrary pinned Standard Agent model catalog contract changed "
            f"({catalog_contract_sha256})."
        )
    if set(hmb_ids) != set(catalog_ids):
        unresolved = sorted(set(hmb_ids) - set(catalog_ids))
        unused = sorted(set(catalog_ids) - set(hmb_ids))
        raise RuntimeError(
            "HMBAgentLibrary model usage does not resolve inside its own catalog "
            f"(unresolved={unresolved}, unused={unused})."
        )
    if not compare_upstream:
        return None
    candidates = standard_agent_manifest_candidates()
    if os.environ.get(STANDARD_AGENT_LIBRARY_ENV):
        candidates = candidates[:1]
    for candidate in candidates:
        if not candidate.is_file():
            continue
        try:
            standard_manifest = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                f"Installed Standard Agent manifest is invalid: {candidate}"
            ) from exc
        standard_ids = node_model_usage_ids(standard_manifest, "Agent")
        if hmb_ids != standard_ids:
            missing = sorted(set(standard_ids) - set(hmb_ids))
            extra = sorted(set(hmb_ids) - set(standard_ids))
            raise RuntimeError(
                "HMBAgentLibrary model declaration differs from the installed "
                f"Standard Agent (missing={missing}, extra={extra})."
            )
        hmb_providers = library_model_catalog_providers(library_manifest)
        standard_providers = library_model_catalog_providers(standard_manifest)
        for provider_id, hmb_provider in hmb_providers.items():
            standard_provider = standard_providers.get(provider_id)
            if not isinstance(hmb_provider, dict) or not isinstance(standard_provider, dict):
                raise RuntimeError(
                    f"Standard Agent model provider mismatch: {provider_id}."
                )
            hmb_provider_metadata = {
                key: value for key, value in hmb_provider.items() if key != "models"
            }
            standard_provider_metadata = {
                key: value for key, value in standard_provider.items() if key != "models"
            }
            if hmb_provider_metadata != standard_provider_metadata:
                raise RuntimeError(
                    f"Standard Agent model provider metadata mismatch: {provider_id}."
                )
            hmb_models = hmb_provider.get("models")
            standard_models = standard_provider.get("models")
            if not isinstance(hmb_models, dict) or not isinstance(standard_models, dict):
                raise RuntimeError(
                    f"Standard Agent model provider payload mismatch: {provider_id}."
                )
            for model_id, hmb_model in hmb_models.items():
                if model_id == analysis_id:
                    continue
                if standard_models.get(model_id) != hmb_model:
                    raise RuntimeError(
                        "Standard Agent model catalog field mismatch: "
                        f"{provider_id}/{model_id}."
                    )
        return candidate
    return None


def _agent_release_member(member: PurePosixPath) -> PurePosixPath | None:
    """Recognize only the exact project files within an optional archive wrapper."""
    suffix = PurePosixPath(*member.parts[-4:])
    return suffix if suffix in BUNDLED_PROJECT_POLICIES or suffix in PROJECT_METADATA else None


def verify_project_metadata_bytes(member: PurePosixPath, encoded: bytes) -> None:
    """Project descriptors carry identity/status only, never policy text or paths."""
    canonical = _agent_release_member(member)
    expected = PROJECT_METADATA.get(canonical)
    if expected is None or not encoded or len(encoded) > 1024:
        raise RuntimeError("Invalid project metadata member.")
    try:
        def unique_object(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate metadata key")
                result[key] = value
            return result
        value = json.loads(encoded.decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, UnicodeError) as exc:
        raise RuntimeError("Invalid project metadata document.") from exc
    if value != expected:
        raise RuntimeError("Project metadata identity/status mismatch.")


def assert_release_member_allowed(member: PurePosixPath) -> None:
    """Allow exact project-bound signed DATs and descriptive records only."""

    relative = member.as_posix()
    lowered_parts = tuple(part.casefold() for part in member.parts)
    lowered_pairs = set(zip(lowered_parts, lowered_parts[1:]))
    if member.is_absolute() or ".." in member.parts or "\\" in relative or ":" in relative:
        raise RuntimeError(f"Unsafe runtime release path: {relative}")
    agent_member = _agent_release_member(member)
    is_bundled_agent_policy = agent_member in BUNDLED_PROJECT_POLICIES
    if (
        member.suffix.casefold() in FORBIDDEN_SUFFIXES
        and not is_bundled_agent_policy
    ):
        raise RuntimeError(f"Forbidden runtime release member: {relative}")
    if (
        (("resources", "agent") in lowered_pairs and agent_member is None)
        or ("resources", "policy") in lowered_pairs
        or "policy" in lowered_parts
        or "policies" in lowered_parts
        or POLICY_DOCUMENT_NAME.search(member.name) is not None
    ):
        raise RuntimeError(f"Policy material must remain outside the release: {relative}")


def validate_no_policy_artifacts_in_zip(
    encoded: bytes,
    *,
    label: str = "release archive",
    depth: int = 0,
) -> None:
    """Allow the signed runtime DAT and reject every other policy artifact."""

    if not encoded or len(encoded) > MAX_NESTED_ARCHIVE_BYTES:
        raise RuntimeError(f"{label} has an invalid size.")
    try:
        with zipfile.ZipFile(io.BytesIO(encoded), "r") as archive:
            infos = archive.infolist()
            if (
                len(infos) > MAX_ARCHIVE_MEMBERS
                or sum(info.file_size for info in infos)
                > MAX_ARCHIVE_UNCOMPRESSED_BYTES
            ):
                raise RuntimeError(f"{label} member boundary mismatch.")
            for info in infos:
                member = PurePosixPath(info.filename)
                assert_release_member_allowed(member)
                if info.is_dir():
                    continue
                if info.file_size > MAX_NESTED_ARCHIVE_BYTES:
                    raise RuntimeError(f"{label} member is too large: {info.filename}")
                review_component = PurePosixPath(*member.parts[-4:]).as_posix()
                if review_component in REVIEW_MEDIA_SHA256:
                    verify_review_media_component(review_component, archive.read(info))
                    continue
                if review_component in UI_FONT_SHA256:
                    if digest(archive.read(info)) != UI_FONT_SHA256[review_component]:
                        raise RuntimeError(f"UI font resource checksum mismatch: {review_component}")
                    continue
                agent_member = _agent_release_member(member)
                is_bundled_agent_policy = agent_member in BUNDLED_PROJECT_POLICIES
                if is_bundled_agent_policy:
                    verify_signed_agent_policy_bytes(archive.read(info), BUNDLED_PROJECT_POLICIES[agent_member])
                    continue
                if agent_member in PROJECT_METADATA:
                    verify_project_metadata_bytes(member, archive.read(info))
                    continue
                if member.suffix.casefold() != ".zip":
                    continue
                if depth >= MAX_NESTED_ARCHIVE_DEPTH:
                    raise RuntimeError(f"Nested ZIP depth exceeded in {label}.")
                validate_no_policy_artifacts_in_zip(
                    archive.read(info),
                    label=f"{label}::{info.filename}",
                    depth=depth + 1,
                )
            if archive.testzip() is not None:
                raise RuntimeError(f"{label} member boundary mismatch.")
    except zipfile.BadZipFile as exc:
        raise RuntimeError(f"{label} is not a valid ZIP archive.") from exc


def validate_widget_declarations(library_manifest: dict[str, Any]) -> None:
    declared = library_manifest.get("widgets")
    if not isinstance(declared, list):
        raise RuntimeError("Library widget declarations must be a list.")
    names = set()
    for row in declared:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            raise RuntimeError("Invalid library widget declaration.")
        name = row["name"]
        if name in names:
            raise RuntimeError(f"Duplicate library widget declaration: {name}")
        if name not in WIDGET_FILES or row.get("path") != WIDGET_FILES[name]:
            raise RuntimeError(f"Unexpected library widget name/path: {name} / {row.get('path')}")
        names.add(name)
    missing = WIDGET_FILES.keys() - names
    if missing:
        raise RuntimeError(f"Missing library widget declarations: {', '.join(sorted(missing))}")


def validate_editor_dependency_contract(
    project: dict[str, Any], library_manifest: dict[str, Any], sbom: dict[str, Any],
) -> None:
    """Keep bounded host-compatible requirements and honest unbundled metadata."""
    declarations = (
        project.get("project", {}).get("dependencies"),
        library_manifest.get("metadata", {}).get("dependencies", {}).get("pip_dependencies"),
    )
    for values in declarations:
        if (not isinstance(values, list) or len(values) != len(EXPECTED_EDITOR_DEPENDENCIES)
                or not all(isinstance(value, str) for value in values)
                or set(values) != EXPECTED_EDITOR_DEPENDENCIES):
            raise RuntimeError("Editor dependency declarations differ from the bounded compatibility contract.")
    pillow = [item for item in sbom.get("packages", [])
              if isinstance(item, dict) and item.get("SPDXID") == "SPDXRef-Pillow"]
    if (len(pillow) != 1 or pillow[0].get("versionInfo") != "NOASSERTION"
            or pillow[0].get("downloadLocation") != "https://pypi.org/project/Pillow/"
            or pillow[0].get("comment") != PILLOW_DECLARATION_COMMENT):
        raise RuntimeError("Pillow SBOM must distinguish its declared range from a bundled version.")


def validate_sources() -> tuple[str, list[dict[str, Any]]]:
    # Package checks are read-only for the approved signed DAT. A Manager
    # mirror is an explicit authoring operation, not an incidental side effect
    # of validating or comparing a release from another chat.
    validate_native_editor_patch_sources()
    policy_path = ROOT / Path(BUNDLED_AGENT_POLICY_MEMBER.as_posix())
    if not policy_path.is_file() or policy_path.is_symlink():
        raise RuntimeError("Bundled signed Agent policy is unavailable.")
    policy_identity = verify_signed_agent_policy_bytes(policy_path.read_bytes())
    validate_release_identity()
    library_manifest = json.loads(
        (ROOT / "griptape-nodes-library.json").read_text(encoding="utf-8")
    )
    release_version = str(
        library_manifest.get("metadata", {}).get("library_version", "")
    ).strip()
    if not release_version:
        raise RuntimeError("Library release version is missing.")
    if release_version != RELEASE_VERSION:
        raise RuntimeError(
            "Library release version does not match the approved technical version."
        )
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    if str(project.get("project", {}).get("version", "")).strip() != release_version:
        raise RuntimeError("Manifest and package release versions differ.")
    sbom = json.loads((ROOT / "SBOM.spdx.json").read_text(encoding="utf-8"))
    validate_editor_dependency_contract(project, library_manifest, sbom)
    sbom_package = next(
        (
            item
            for item in sbom.get("packages", [])
            if item.get("SPDXID") == "SPDXRef-HMB-GP-Production"
        ),
        None,
    )
    expected_sbom_name = f"HMB_GP_Production-{release_version}"
    expected_sbom_namespace = (
        f"https://hmb.local/spdx/HMB_GP_Production/{release_version}"
    )
    if (
        sbom.get("name") != expected_sbom_name
        or sbom.get("documentNamespace") != expected_sbom_namespace
        or not isinstance(sbom_package, dict)
        or sbom_package.get("versionInfo") != release_version
    ):
        raise RuntimeError("SBOM and technical release versions differ.")
    if module_string_constant(
        ROOT / "_hmb_shot_routing.py", "SHOT_ROUTING_PROTOCOL_VERSION"
    ) != SHOT_ROUTING_PROTOCOL_VERSION:
        raise RuntimeError("Shot-routing protocol and release bundle identities differ.")
    registered_secrets = library_manifest["settings"][0]["contents"][
        "secrets_to_register"
    ]
    if set(registered_secrets) != EXPECTED_SECRET_NAMES or any(
        value != "" for value in registered_secrets.values()
    ):
        raise RuntimeError("Library secret registration boundary mismatch.")
    validate_standard_agent_model_parity(library_manifest)
    delivery = library_manifest.get("metadata", {}).get("agent_policy_delivery", {})
    expected_projects = [
        {**record, "folder": member.parent.name}
        for member, record in PROJECT_METADATA.items()
    ]
    if (
        not isinstance(delivery, dict)
        or delivery.get("archive_source_count") != len(SOURCE_FILES)
        or delivery.get("mode") != "bundled_signed_dat"
        or delivery.get("runtime_path") != BUNDLED_AGENT_POLICY_MEMBER.as_posix()
        or delivery.get("policy_version")
        != policy_identity["final_policy_version"]
        or delivery.get("envelope_sha256")
        != policy_identity["envelope_sha256"]
        or delivery.get("contract_sha256")
        != policy_identity["policy_pair_sha256"]
        or delivery.get("verification")
        != "rsa3072_sha256_v3_contract_once_per_process"
        or delivery.get("default_project_id") != "superwings12"
        or delivery.get("projects") != expected_projects
    ):
        raise RuntimeError("Bundled Agent policy delivery metadata mismatch.")

    validate_widget_declarations(library_manifest)

    records: list[dict[str, Any]] = []
    for relative in SOURCE_FILES:
        member = PurePosixPath(relative)
        assert_release_member_allowed(member)
        path = ROOT / Path(relative)
        if not path.is_file() or path.is_symlink():
            raise RuntimeError(f"Missing or linked runtime release member: {relative}")
        data = canonical_release_source_data(member, path.read_bytes())
        verify_review_media_component(relative, data)
        if relative in UI_FONT_SHA256 and digest(data) != UI_FONT_SHA256[relative]:
            raise RuntimeError(f"UI font resource checksum mismatch: {relative}")
        if relative in WEBVIEW2_SDK_SHA256 and digest(data) != WEBVIEW2_SDK_SHA256[relative]:
            raise RuntimeError(f"WebView2 SDK component checksum mismatch: {relative}")
        if member in BUNDLED_PROJECT_POLICIES:
            verified = verify_signed_agent_policy_bytes(data, BUNDLED_PROJECT_POLICIES[member])
            if member == BUNDLED_AGENT_POLICY_MEMBER and verified != policy_identity:
                raise RuntimeError("Bundled Agent policy identity mismatch.")
        if member in PROJECT_METADATA:
            verify_project_metadata_bytes(member, data)
        if PRIVATE_KEY_HEADER.search(data) is not None:
            raise RuntimeError(f"Private signing key material remains in {relative}")
        if any(pattern.search(data) for pattern in COMMON_TOKEN_PATTERNS):
            raise RuntimeError(f"Credential-like token remains in {relative}")
        if any(marker in data for marker in FORBIDDEN_RELEASE_CONTENT_MARKERS):
            raise RuntimeError(
                f"Package-local or private policy reference remains in {relative}"
            )
        if member.suffix.casefold() == ".zip":
            validate_no_policy_artifacts_in_zip(
                data,
                label=f"runtime source::{relative}",
            )
        records.append(
            {
                "bytes": len(data),
                "data": data,
                "install": relative in RUNTIME_INSTALL_FILES,
                "path": relative,
                "sha256": digest(data),
            }
        )
    return release_version, records


def _checksum_bytes(entries: Iterable[tuple[str, str]]) -> bytes:
    """The closure is byte-exact, including its final LF."""
    return "".join(f"{sha}  {path}\n" for sha, path in entries).encode("utf-8")


def make_release_records(
    release_version: str,
    source_records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Append a deterministic release manifest and checksum inventory."""

    release_label = release_label_for_version(release_version)

    source_inventory = [
        {
            "bytes": int(record["bytes"]),
            "install": record["install"],
            "path": str(record["path"]),
            "sha256": str(record["sha256"]),
        }
        for record in source_records
    ]
    manifest = {
        "bundle_id": f"hmb-gp-production/{release_version}",
        "distribution_file_count": len(DISTRIBUTION_ONLY_FILES),
        "file_count": len(source_inventory),
        "files": source_inventory,
        "install_file_count": len(RUNTIME_INSTALL_FILES),
        "library": "HMB_GP_Production",
        "release_label": release_label,
        "release_version": release_version,
        "schema": "hmb-release-closure",
        "shot_routing_protocol": SHOT_ROUTING_PROTOCOL_VERSION,
        "version": 1,
    }
    manifest.update(build_identity_fields(source_records))
    manifest_data = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    manifest_record = {
        "bytes": len(manifest_data),
        "data": manifest_data,
        "path": RELEASE_MANIFEST_PATH,
        "sha256": digest(manifest_data),
    }
    checksummed_records = [*source_records, manifest_record]
    checksum_data = _checksum_bytes((r["sha256"], r["path"]) for r in checksummed_records)
    checksum_record = {
        "bytes": len(checksum_data),
        "data": checksum_data,
        "path": SHA256SUMS_PATH,
        "sha256": digest(checksum_data),
    }
    return [*checksummed_records, checksum_record]


def build_identity_fields(source_records: list[dict[str, Any]]) -> dict[str, Any]:
    """Reproducible fingerprints, independent of Git availability or host paths."""
    def fingerprint(rows: list[dict[str, Any]]) -> str:
        inventory = sorted(
            ({"path": str(r["path"]), "bytes": int(r["bytes"]), "sha256": str(r["sha256"])}
             for r in rows), key=lambda row: row["path"],
        )
        return digest(json.dumps(inventory, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    installed = [row for row in source_records if row.get("install") is True]
    policy = next(row for row in source_records if row["path"] == BUNDLED_AGENT_POLICY_MEMBER.as_posix())
    return {"build_fingerprint_sha256": fingerprint(source_records),
            "runtime_fingerprint_sha256": fingerprint(installed),
            "policy_identity": verify_signed_agent_policy_bytes(policy["data"])}


def validate_release_inventory(
    release_version: str,
    records: list[dict[str, Any]],
) -> None:
    release_label = release_label_for_version(release_version)
    by_path = {str(record["path"]): record for record in records}
    if set((RELEASE_MANIFEST_PATH, SHA256SUMS_PATH)) - set(by_path):
        raise RuntimeError("Runtime release closure inventory is missing.")
    manifest = json.loads(by_path[RELEASE_MANIFEST_PATH]["data"].decode("utf-8"))
    source_paths = [str(path) for path in SOURCE_FILES]
    manifest_paths = [str(item.get("path") or "") for item in manifest.get("files", [])]
    manifest_install_flags = [item.get("install") for item in manifest.get("files", [])]
    expected_install_flags = [path in RUNTIME_INSTALL_FILES for path in SOURCE_FILES]
    if (
        manifest.get("schema") != "hmb-release-closure"
        or manifest.get("version") != 1
        or manifest.get("release_label") != release_label
        or manifest.get("release_version") != release_version
        or manifest.get("shot_routing_protocol") != SHOT_ROUTING_PROTOCOL_VERSION
        or manifest.get("file_count") != len(SOURCE_FILES)
        or manifest.get("install_file_count") != len(RUNTIME_INSTALL_FILES)
        or manifest.get("distribution_file_count") != len(DISTRIBUTION_ONLY_FILES)
        or manifest_paths != source_paths
        or manifest_install_flags != expected_install_flags
        or any(type(flag) is not bool for flag in manifest_install_flags)
    ):
        raise RuntimeError("Runtime release closure manifest is inconsistent.")
    if any(manifest.get(key) != value for key, value in build_identity_fields(
        [record for record in records if str(record["path"]) in SOURCE_FILES]
    ).items()):
        raise RuntimeError("Runtime release build or signed-policy fingerprint is inconsistent.")
    for item in manifest["files"]:
        record = by_path.get(str(item["path"]))
        if (
            not record
            or int(item.get("bytes", -1)) != int(record["bytes"])
            or item.get("install") is not record.get("install")
            or str(item.get("sha256") or "") != str(record["sha256"])
        ):
            raise RuntimeError(f'Runtime release manifest mismatch: {item["path"]}')
    expected_checksums = _checksum_bytes(
        (record["sha256"], record["path"])
        for record in records
        if str(record["path"]) != SHA256SUMS_PATH
    )
    if by_path[SHA256SUMS_PATH]["data"] != expected_checksums:
        raise RuntimeError("Runtime release checksum inventory is inconsistent.")


def parity_normalized_source_data(relative: str, data: bytes) -> bytes:
    """Normalize only the approved odd/even release-version metadata."""

    data = canonical_release_source_data(PurePosixPath(relative), data)
    if relative == "griptape-nodes-library.json":
        payload = json.loads(data.decode("utf-8"))
        metadata = payload.get("metadata")
        if not isinstance(metadata, dict) or not isinstance(
            metadata.get("library_version"), str
        ):
            raise RuntimeError("Parity manifest version field is missing.")
        metadata["library_version"] = "<VERSION>"
        return json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    if relative == "SBOM.spdx.json":
        payload = json.loads(data.decode("utf-8"))
        packages = payload.get("packages")
        if not isinstance(packages, list):
            raise RuntimeError("Parity SBOM package inventory is missing.")
        package = next(
            (
                item
                for item in packages
                if isinstance(item, dict)
                and item.get("SPDXID") == "SPDXRef-HMB-GP-Production"
            ),
            None,
        )
        if not isinstance(package, dict):
            raise RuntimeError("Parity SBOM HMB package is missing.")
        payload["name"] = "HMB_GP_Production-<VERSION>"
        payload["documentNamespace"] = (
            "https://hmb.local/spdx/HMB_GP_Production/<VERSION>"
        )
        package["versionInfo"] = "<VERSION>"
        return json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    return data


def canonical_source_fingerprint(source_records: list[dict[str, Any]]) -> str:
    """Hash the installed/distributed behavior surface with versions masked."""

    by_path = {
        str(record["path"]): bytes(record["data"])
        for record in source_records
    }
    expected_paths = [str(path) for path in SOURCE_FILES]
    if set(by_path) != set(expected_paths):
        raise RuntimeError("Release parity fingerprint source inventory differs.")
    state = hashlib.sha256()
    for relative in expected_paths:
        path_bytes = relative.encode("utf-8")
        data = parity_normalized_source_data(relative, by_path[relative])
        state.update(len(path_bytes).to_bytes(4, "big"))
        state.update(path_bytes)
        state.update(len(data).to_bytes(8, "big"))
        state.update(data)
    return state.hexdigest()


def read_validated_release_archive(encoded: bytes) -> tuple[str, dict[str, bytes]]:
    """Validate and read an audited release without assuming its version."""

    validate_no_policy_artifacts_in_zip(encoded, label="release parity reference")
    expected_paths = [
        *(str(path) for path in SOURCE_FILES),
        RELEASE_MANIFEST_PATH,
        SHA256SUMS_PATH,
    ]
    expected_members = {f"{ARCHIVE_ROOT}/{path}" for path in expected_paths}
    with zipfile.ZipFile(io.BytesIO(encoded), "r") as archive:
        infos = archive.infolist()
        if archive.testzip() is not None:
            raise RuntimeError("Release parity reference ZIP is corrupt.")
        member_names = [info.filename for info in infos]
        if len(member_names) != len(set(member_names)) or set(member_names) != expected_members:
            raise RuntimeError("Release parity reference member boundary mismatch.")
        date_times = {info.date_time for info in infos}
        if len(date_times) != 1:
            raise RuntimeError("Release parity reference timestamps are inconsistent.")
        contents = {
            PurePosixPath(*PurePosixPath(info.filename).parts[1:]).as_posix(): archive.read(info)
            for info in infos
        }

    manifest = json.loads(contents[RELEASE_MANIFEST_PATH].decode("utf-8"))
    reference_version = str(manifest.get("release_version") or "")
    reference_label = str(manifest.get("release_label") or "")
    validate_release_identity(reference_label, reference_version)
    source_paths = [str(path) for path in SOURCE_FILES]
    manifest_files = manifest.get("files")
    if not isinstance(manifest_files, list):
        raise RuntimeError("Release parity reference inventory is missing.")
    manifest_paths = [str(item.get("path") or "") for item in manifest_files]
    manifest_install_flags = [item.get("install") for item in manifest_files]
    expected_install_flags = [path in RUNTIME_INSTALL_FILES for path in SOURCE_FILES]
    if (
        manifest.get("schema") != "hmb-release-closure"
        or manifest.get("version") != 1
        or manifest.get("file_count") != len(SOURCE_FILES)
        or manifest.get("install_file_count") != len(RUNTIME_INSTALL_FILES)
        or manifest.get("distribution_file_count") != len(DISTRIBUTION_ONLY_FILES)
        or manifest.get("shot_routing_protocol") != SHOT_ROUTING_PROTOCOL_VERSION
        or manifest_paths != source_paths
        or manifest_install_flags != expected_install_flags
        or any(type(flag) is not bool for flag in manifest_install_flags)
    ):
        raise RuntimeError("Release parity reference manifest is inconsistent.")
    for item in manifest_files:
        relative = str(item["path"])
        data = contents.get(relative)
        if (
            data is None
            or int(item.get("bytes", -1)) != len(data)
            or str(item.get("sha256") or "") != digest(data)
        ):
            raise RuntimeError(f"Release parity reference hash mismatch: {relative}")
    expected_checksums = _checksum_bytes(
        (digest(contents[path]), path) for path in (*source_paths, RELEASE_MANIFEST_PATH)
    )
    if contents[SHA256SUMS_PATH] != expected_checksums:
        raise RuntimeError("Release parity reference checksum inventory is inconsistent.")

    library_manifest = json.loads(contents["griptape-nodes-library.json"].decode("utf-8"))
    if library_manifest.get("metadata", {}).get("library_version") != reference_version:
        raise RuntimeError("Release parity reference library version is inconsistent.")
    sbom = json.loads(contents["SBOM.spdx.json"].decode("utf-8"))
    sbom_package = next(
        (
            item
            for item in sbom.get("packages", [])
            if isinstance(item, dict)
            and item.get("SPDXID") == "SPDXRef-HMB-GP-Production"
        ),
        None,
    )
    if (
        sbom.get("name") != f"HMB_GP_Production-{reference_version}"
        or sbom.get("documentNamespace")
        != f"https://hmb.local/spdx/HMB_GP_Production/{reference_version}"
        or not isinstance(sbom_package, dict)
        or sbom_package.get("versionInfo") != reference_version
    ):
        raise RuntimeError("Release parity reference SBOM version is inconsistent.")
    return reference_version, {path: contents[path] for path in source_paths}


def validate_release_pair_parity(
    reference_encoded: bytes,
    current_release_version: str,
    current_source_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Require adjacent odd/even releases to differ only by version metadata."""

    reference_version, reference_sources = read_validated_release_archive(
        reference_encoded
    )
    reference_parts = release_version_parts(reference_version)
    current_parts = release_version_parts(current_release_version)
    if (
        current_parts[:2] != reference_parts[:2]
        or current_parts[2] != reference_parts[2] + 1
    ):
        raise RuntimeError(
            "Release parity requires the immediately preceding technical version."
        )
    current_sources = {
        str(record["path"]): bytes(record["data"])
        for record in current_source_records
    }
    if set(current_sources) != set(reference_sources):
        raise RuntimeError("Release parity source inventory differs.")
    mismatches = [
        relative
        for relative in SOURCE_FILES
        if parity_normalized_source_data(
            str(relative), reference_sources[str(relative)]
        )
        != parity_normalized_source_data(
            str(relative), current_sources[str(relative)]
        )
    ]
    if mismatches:
        raise RuntimeError(
            "Release pair contains non-version changes: " + ", ".join(mismatches)
        )
    return {
        "current_version": current_release_version,
        "functional_file_count": len(SOURCE_FILES),
        "reference_version": reference_version,
        "version_only_files": ["griptape-nodes-library.json", "SBOM.spdx.json"],
    }


def check_parity(
    reference_path: Path,
    expected_reference_sha256: str | None = None,
) -> dict[str, Any]:
    """Compare current sources with an independently validated prior ZIP."""

    release_version, source_records = validate_sources()
    release_records = make_release_records(release_version, source_records)
    validate_release_inventory(release_version, release_records)
    archive_date_time = current_zip_date_time()
    first = make_archive(release_records, archive_date_time)
    second = make_archive(release_records, archive_date_time)
    if first != second:
        raise RuntimeError("Runtime archive is not reproducible.")
    validate_archive(first, release_records, archive_date_time)
    reference = reference_path.resolve()
    if not reference.is_file():
        raise RuntimeError(f"Release parity reference is missing: {reference}")
    reference_encoded = reference.read_bytes()
    reference_sha256 = digest(reference_encoded)
    if expected_reference_sha256 is not None:
        expected_digest = expected_reference_sha256.strip().casefold()
        if re.fullmatch(r"[0-9a-f]{64}", expected_digest) is None:
            raise RuntimeError("Expected release parity SHA256 is invalid.")
        if reference_sha256 != expected_digest:
            raise RuntimeError("Release parity reference SHA256 differs.")
    result = validate_release_pair_parity(
        reference_encoded, release_version, source_records
    )
    expected_name = (
        f"HMB_GP_Production_{release_label_for_version(result['reference_version'])}"
        "_Runtime.zip"
    )
    if reference.name != expected_name:
        raise RuntimeError(
            f"Release parity reference filename mismatch; expected {expected_name}."
        )
    return {
        "current_release_label": RELEASE_LABEL,
        "current_release_version": release_version,
        "functional_file_count": result["functional_file_count"],
        "parity": True,
        "reference_archive": str(reference),
        "reference_release_version": result["reference_version"],
        "reference_sha256": reference_sha256,
        "version_only_files": result["version_only_files"],
    }


def write_parity_proof(proof_path: Path, tested_archive_path: Path) -> dict[str, Any]:
    """Bind an audited local even ZIP to its unchanged next odd team release."""

    release_version, source_records = validate_sources()
    major, minor, patch = release_version_parts(release_version)
    if patch % 2 != 0:
        raise RuntimeError("Parity proof creation requires an even local-test version.")
    archive_result = check_output(tested_archive_path)
    archive = tested_archive_path.resolve()
    tested_archive_sha256 = digest(archive.read_bytes())
    if tested_archive_sha256 != archive_result["archive_sha256"]:
        raise RuntimeError("Local archive changed during parity proof creation.")
    target_version = f"{major}.{minor}.{patch + 1}"
    payload = {
        "canonical_source_sha256": canonical_source_fingerprint(source_records),
        "schema": RELEASE_PARITY_PROOF_SCHEMA,
        "target_odd_release_label": release_label_for_version(target_version),
        "target_odd_version": target_version,
        "tested_even_archive_sha256": tested_archive_sha256,
        "tested_even_release_label": release_label_for_version(release_version),
        "tested_even_version": release_version,
        "version": RELEASE_PARITY_PROOF_VERSION,
    }
    proof = proof_path.resolve()
    proof.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode(
        "utf-8"
    )
    with tempfile.NamedTemporaryFile(
        mode="wb",
        prefix=proof.name + ".",
        suffix=".tmp",
        dir=proof.parent,
        delete=False,
    ) as stream:
        temporary = Path(stream.name)
        stream.write(encoded)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(temporary, proof)
    finally:
        if temporary.exists():
            temporary.unlink()
    return {
        **payload,
        "proof": str(proof),
        "tested_archive": archive_result["archive"],
    }


def validate_parity_proof_payload(
    payload: Any,
    release_version: str,
    source_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate one proof against a candidate odd release behavior surface."""

    major, minor, patch = release_version_parts(release_version)
    if patch % 2 != 1 or patch == 0:
        raise RuntimeError("Parity proof validation requires an odd team version.")
    expected_keys = {
        "canonical_source_sha256",
        "schema",
        "target_odd_release_label",
        "target_odd_version",
        "tested_even_archive_sha256",
        "tested_even_release_label",
        "tested_even_version",
        "version",
    }
    if not isinstance(payload, dict) or set(payload) != expected_keys:
        raise RuntimeError("Release parity proof boundary is invalid.")
    even_version = f"{major}.{minor}.{patch - 1}"
    if (
        payload.get("schema") != RELEASE_PARITY_PROOF_SCHEMA
        or payload.get("version") != RELEASE_PARITY_PROOF_VERSION
        or payload.get("tested_even_version") != even_version
        or payload.get("tested_even_release_label")
        != release_label_for_version(even_version)
        or payload.get("target_odd_version") != release_version
        or payload.get("target_odd_release_label")
        != release_label_for_version(release_version)
    ):
        raise RuntimeError("Release parity proof version pair is invalid.")
    tested_archive_sha256 = str(payload.get("tested_even_archive_sha256") or "")
    canonical_sha256 = str(payload.get("canonical_source_sha256") or "")
    if (
        re.fullmatch(r"[0-9a-f]{64}", tested_archive_sha256) is None
        or re.fullmatch(r"[0-9a-f]{64}", canonical_sha256) is None
    ):
        raise RuntimeError("Release parity proof digest is invalid.")
    actual_canonical_sha256 = canonical_source_fingerprint(source_records)
    if canonical_sha256 != actual_canonical_sha256:
        raise RuntimeError(
            "Team release differs from the tested even-version behavior surface."
        )
    return {
        "canonical_source_sha256": actual_canonical_sha256,
        "parity": True,
        "release_label": release_label_for_version(release_version),
        "release_version": release_version,
        "tested_even_archive_sha256": tested_archive_sha256,
        "tested_even_version": even_version,
    }


def check_parity_proof(proof_path: Path) -> dict[str, Any]:
    """Fail a team release unless it matches the tested local even build."""

    check()
    release_version, source_records = validate_sources()
    proof = proof_path.resolve()
    if not proof.is_file():
        raise RuntimeError(f"Release parity proof is missing: {proof}")
    payload = json.loads(proof.read_text(encoding="utf-8"))
    result = validate_parity_proof_payload(
        payload,
        release_version,
        source_records,
    )
    return {**result, "proof": str(proof)}


def check_local_parity_proof(proof_path: Path, tested_archive_path: Path) -> dict[str, Any]:
    """Verify the exact local candidate without granting an odd team release.

    Unlike the team gate this checks the referenced ZIP again. A source hash
    alone is not evidence that the on-disk local package is still the tested
    package. The odd release validator and its adjacency rule stay unchanged.
    """
    release_version, source_records = validate_sources()
    major, minor, patch = release_version_parts(release_version)
    if patch % 2 != 0:
        raise RuntimeError("Local parity verification requires an even local-test version.")
    proof = proof_path.resolve()
    if not proof.is_file():
        raise RuntimeError(f"Release parity proof is missing: {proof}")
    payload = json.loads(proof.read_text(encoding="utf-8"))
    validated = validate_parity_proof_payload(payload, f"{major}.{minor}.{patch + 1}", source_records)
    archive_result = check_output(tested_archive_path)
    actual_digest = digest(tested_archive_path.resolve().read_bytes())
    if actual_digest != archive_result["archive_sha256"]:
        raise RuntimeError("Local archive changed during parity verification.")
    if actual_digest != validated["tested_even_archive_sha256"]:
        raise RuntimeError("Local parity proof does not identify this tested archive.")
    return {
        "local_candidate_only": True,
        "team_release_authorized": False,
        "local_version": release_version,
        "canonical_source_sha256": validated["canonical_source_sha256"],
        "tested_even_archive_sha256": actual_digest,
        "archive": archive_result["archive"],
        "proof": str(proof),
        "verified": True,
    }


def current_zip_date_time() -> tuple[int, int, int, int, int, int]:
    """Return the actual local build time at ZIP's two-second resolution."""

    now = datetime.now()
    return (
        now.year,
        now.month,
        now.day,
        now.hour,
        now.minute,
        now.second - (now.second % 2),
    )


def format_zip_date_time(value: tuple[int, int, int, int, int, int]) -> str:
    return datetime(*value).isoformat(sep=" ")


def archive_zip_date_time(encoded: bytes) -> tuple[int, int, int, int, int, int]:
    with zipfile.ZipFile(io.BytesIO(encoded), "r") as archive:
        infos = archive.infolist()
        if not infos:
            raise RuntimeError("Runtime archive has no timestamped members.")
        return infos[0].date_time


def make_archive(
    records: list[dict[str, Any]],
    archive_date_time: tuple[int, int, int, int, int, int] | None = None,
) -> bytes:
    if archive_date_time is None:
        archive_date_time = current_zip_date_time()
    output = io.BytesIO()
    with zipfile.ZipFile(
        output,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
        strict_timestamps=True,
    ) as archive:
        for record in records:
            relative = str(record["path"])
            member = PurePosixPath(relative)
            assert_release_member_allowed(member)
            data = record["data"]
            if not isinstance(data, bytes):
                raise RuntimeError(f"Runtime release data must be bytes: {relative}")
            if any(marker in data for marker in FORBIDDEN_RELEASE_CONTENT_MARKERS):
                raise RuntimeError(
                    f"Package-local or private policy reference remains in {relative}"
                )
            if member in BUNDLED_PROJECT_POLICIES:
                verify_signed_agent_policy_bytes(data, BUNDLED_PROJECT_POLICIES[member])
            if member in PROJECT_METADATA:
                verify_project_metadata_bytes(member, data)
            if member.suffix.casefold() == ".zip":
                validate_no_policy_artifacts_in_zip(
                    data,
                    label=f"runtime record::{relative}",
                )
            info = zipfile.ZipInfo(
                f"{ARCHIVE_ROOT}/{relative}",
                archive_date_time,
            )
            # Upstream tarballs are already compressed. Preserve their exact bytes
            # without repeating a deflate pass in every release and parity check.
            if relative.startswith("resources/media-tools/source/"):
                info.compress_type = zipfile.ZIP_STORED
            else:
                info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = REPRODUCIBLE_ZIP_MODE << 16
            archive.writestr(
                info,
                data,
                compress_type=info.compress_type,
                compresslevel=9 if info.compress_type == zipfile.ZIP_DEFLATED else None,
            )
    return output.getvalue()


def validate_archive(
    encoded: bytes,
    records: list[dict[str, Any]],
    archive_date_time: tuple[int, int, int, int, int, int] | None = None,
) -> None:
    validate_no_policy_artifacts_in_zip(encoded, label="runtime archive")
    expected = {str(item["path"]): item for item in records}
    with zipfile.ZipFile(io.BytesIO(encoded), "r") as archive:
        infos = archive.infolist()
        if len(infos) != len(expected) or archive.testzip() is not None:
            raise RuntimeError("Runtime archive member boundary mismatch.")
        if archive_date_time is None:
            if not infos:
                raise RuntimeError("Runtime archive has no timestamped members.")
            archive_date_time = infos[0].date_time
        seen: set[str] = set()
        for info in infos:
            member = PurePosixPath(info.filename)
            if not member.parts or member.parts[0] != ARCHIVE_ROOT:
                raise RuntimeError(f"Runtime archive root mismatch: {info.filename}")
            relative = PurePosixPath(*member.parts[1:]).as_posix()
            if relative not in expected or relative in seen:
                raise RuntimeError(f"Unexpected runtime archive member: {relative}")
            if info.date_time != archive_date_time:
                raise RuntimeError(f"Runtime archive timestamp mismatch: {relative}")
            if (info.external_attr >> 16) != REPRODUCIBLE_ZIP_MODE:
                raise RuntimeError(f"Runtime archive mode mismatch: {relative}")
            content = archive.read(info)
            if content != expected[relative]["data"]:
                raise RuntimeError(f"Runtime archive source mismatch: {relative}")
            seen.add(relative)
        if seen != set(expected):
            raise RuntimeError("Runtime archive omitted an allowlisted member.")


def build(output_path: Path = ARCHIVE_PATH) -> dict[str, Any]:
    release_version, source_records = validate_sources()
    records = make_release_records(release_version, source_records)
    validate_release_inventory(release_version, records)
    archive_date_time = current_zip_date_time()
    first = make_archive(records, archive_date_time)
    second = make_archive(records, archive_date_time)
    if first != second:
        raise RuntimeError("Runtime archive is not reproducible.")
    validate_archive(first, records, archive_date_time)

    output = output_path.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="wb",
        prefix=output.name + ".",
        suffix=".tmp",
        dir=output.parent,
        delete=False,
    ) as stream:
        temporary = Path(stream.name)
        stream.write(first)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            temporary.unlink()

    return {
        "archive": str(output),
        "archive_built_at_local": format_zip_date_time(archive_date_time),
        "archive_sha256": digest(first),
        "distribution_file_count": len(DISTRIBUTION_ONLY_FILES),
        "file_count": len(records),
        "install_file_count": len(RUNTIME_INSTALL_FILES),
        "policy_delivery": POLICY_DELIVERY,
        "release_label": RELEASE_LABEL,
        "release_version": release_version,
        "shot_routing_protocol": SHOT_ROUTING_PROTOCOL_VERSION,
        "source_file_count": len(SOURCE_FILES),
    }


def check() -> dict[str, Any]:
    release_version, source_records = validate_sources()
    records = make_release_records(release_version, source_records)
    validate_release_inventory(release_version, records)
    archive_date_time = current_zip_date_time()
    first = make_archive(records, archive_date_time)
    second = make_archive(records, archive_date_time)
    if first != second:
        raise RuntimeError("Runtime archive is not reproducible.")
    validate_archive(first, records, archive_date_time)
    return {
        "file_count": len(records),
        "archive_built_at_local": format_zip_date_time(archive_date_time),
        "distribution_file_count": len(DISTRIBUTION_ONLY_FILES),
        "install_file_count": len(RUNTIME_INSTALL_FILES),
        "policy_delivery": POLICY_DELIVERY,
        "release_label": RELEASE_LABEL,
        "release_version": release_version,
        "shot_routing_protocol": SHOT_ROUTING_PROTOCOL_VERSION,
        "source_file_count": len(SOURCE_FILES),
        "validated": True,
    }


def check_output(output_path: Path = ARCHIVE_PATH) -> dict[str, Any]:
    """Verify existing timestamped artifact contents against current sources."""

    release_version, source_records = validate_sources()
    records = make_release_records(release_version, source_records)
    validate_release_inventory(release_version, records)
    output = output_path.resolve()
    if not output.is_file():
        raise RuntimeError(f"Runtime release artifact is missing: {output}")
    actual = output.read_bytes()
    archive_date_time = archive_zip_date_time(actual)
    validate_archive(actual, records, archive_date_time)
    expected = make_archive(records, archive_date_time)
    if actual != expected:
        raise RuntimeError("Runtime release artifact is stale or source-mismatched.")
    return {
        "archive": str(output),
        "archive_built_at_local": format_zip_date_time(archive_date_time),
        "archive_sha256": digest(actual),
        "distribution_file_count": len(DISTRIBUTION_ONLY_FILES),
        "file_count": len(records),
        "install_file_count": len(RUNTIME_INSTALL_FILES),
        "release_label": RELEASE_LABEL,
        "release_version": release_version,
        "shot_routing_protocol": SHOT_ROUTING_PROTOCOL_VERSION,
        "source_file_count": len(SOURCE_FILES),
        "validated": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build a verified runtime ZIP with the approved signed Agent DAT."
    )
    parser.add_argument(
        "--review-standard-catalog",
        action="store_true",
        help="Compare HMB's approved catalog to the configured Standard checkout without writing a ZIP.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate sources and the in-memory ZIP without writing an artifact.",
    )
    parser.add_argument(
        "--check-output",
        action="store_true",
        help="Verify that --output has current source contents and a uniform build time.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ARCHIVE_PATH,
        help="Runtime ZIP destination. The production release files are never modified.",
    )
    parser.add_argument(
        "--parity-with",
        type=Path,
        help=(
            "Validate that current sources differ from the immediately preceding "
            "audited ZIP only by approved release-version metadata."
        ),
    )
    parser.add_argument(
        "--reference-sha256",
        help="Require the --parity-with ZIP to match this trusted SHA256.",
    )
    parser.add_argument(
        "--write-parity-proof",
        type=Path,
        help=(
            "Write a CI proof binding the validated even --output ZIP to the "
            "next odd team release."
        ),
    )
    parser.add_argument(
        "--check-parity-proof",
        type=Path,
        help="Validate a tested even-to-odd parity proof for the current release.",
    )
    parser.add_argument(
        "--check-local-parity-proof",
        type=Path,
        help="Verify an even local candidate and exact --output ZIP without authorizing a team release.",
    )
    args = parser.parse_args()
    primary_modes = (
        args.review_standard_catalog,
        args.check,
        args.check_output,
        args.write_parity_proof,
        args.check_parity_proof,
        args.check_local_parity_proof,
    )
    if sum(bool(item) for item in primary_modes) > 1:
        parser.error(
            "Choose one catalog review, build check, or parity proof operation."
        )
    if args.reference_sha256 and not args.parity_with:
        parser.error("--reference-sha256 requires --parity-with")
    if args.parity_with and not args.reference_sha256:
        parser.error("--parity-with requires --reference-sha256")
    if args.parity_with and not (args.check or args.check_output):
        parser.error("--parity-with requires --check or --check-output")
    if args.parity_with and (args.write_parity_proof or args.check_parity_proof or args.check_local_parity_proof):
        parser.error("--parity-with cannot be combined with parity proof modes")
    if args.review_standard_catalog:
        manifest = json.loads((ROOT / "griptape-nodes-library.json").read_text(encoding="utf-8"))
        reviewed = validate_standard_agent_model_parity(manifest, compare_upstream=True)
        if reviewed is None:
            parser.error(f"No Standard manifest was found. Set {STANDARD_AGENT_LIBRARY_ENV} to select a checkout.")
        result = {"matched_standard_manifest": str(reviewed), "approved_catalog_sha256": STANDARD_AGENT_MODEL_CATALOG_SHA256}
    elif args.write_parity_proof:
        result = write_parity_proof(args.write_parity_proof, args.output)
    elif args.check_parity_proof:
        result = check_parity_proof(args.check_parity_proof)
    elif args.check_local_parity_proof:
        result = check_local_parity_proof(args.check_local_parity_proof, args.output)
    elif args.check_output:
        result = check_output(args.output)
    elif args.check:
        result = check()
    else:
        result = build(args.output)
    if args.parity_with:
        result["release_pair_parity"] = check_parity(
            args.parity_with,
            args.reference_sha256,
        )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
