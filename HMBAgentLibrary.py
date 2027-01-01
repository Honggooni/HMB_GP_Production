from __future__ import annotations

from pathlib import Path
from collections import deque
from contextlib import contextmanager
import asyncio
import copy
import hashlib
import hmac
import importlib.util
import json
import math
import ntpath
import os
import re
import secrets
import sys
import threading
import tempfile
import time
from typing import Any
from functools import cached_property


_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from _hmb_deletion_guard import hmb_binding_mutation
from _hmb_shot_routing import (
    _HMB_SOURCE_PREPARE_RETRY_SECONDS, _HMB_SOURCE_PREPARE_TIMEOUT_SECONDS,
    _HMBSourcePreparationError, _hmb_source_is_preparing, _registered_row_parent,
)


def _load_hmb_common():
    module_path = _THIS_DIR / "_hmb_common.py"
    module_name = "_hmb_gp_production_common"
    existing = sys.modules.get(module_name)
    if existing is not None and Path(getattr(existing, "__file__", "")).resolve() == module_path.resolve():
        return existing
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load HMB common module: {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_hmb = _load_hmb_common()
from _hmb_project import ProjectPolicyPendingError, project_from_asset_payload, resolve_routing_project as resolve_project
DataNode = _hmb.DataNode
Parameter = _hmb.Parameter
ParameterMode = _hmb.ParameterMode

try:
    from griptape_nodes.traits.widget import Widget  # type: ignore
except Exception:
    Widget = None  # type: ignore

try:
    from griptape_nodes.exe_types.core_types import ParameterMessage  # type: ignore
except Exception:
    ParameterMessage = None  # type: ignore

try:
    from _hmb_native_agent.agents.agent import Agent as _BuiltinAgent
except ImportError as exc:
    _BuiltinAgent = None
    _AGENT_RUNTIME_IMPORT_ERROR = exc
_BaseAgent = _BuiltinAgent or DataNode

_HMB_LIBRARY_NAME = "HMB_GP_Production"
_HMB_PROMPT_NODE_TYPE = "HMBPromptLibrary"
_HMB_PROMPT_OUTPUT_PARAMETER = "PROMPT_OUT"
_AGENT_PROMPT_INPUT_PARAMETER = "prompt"
_AGENT_SHOT_PROMPT_INPUT_PARAMETER = "SHOT_PROMPT_IN"
_AGENT_WIDGET_NAME = "HMBAgentLibraryWidget"
_AGENT_WIDGET_LIBRARY_NAME = "HMB_GP_Production"
_AGENT_WIDGET_PARAMETER = "HMB_AGENT_UI"
_AGENT_WIDGET_HEIGHT = 64
_AGENT_INITIAL_NODE_WIDTH = 720
_AGENT_INITIAL_NODE_HEIGHT = 1100
_AGENT_DEFAULT_CLOUD_MODEL = "claude-sonnet-5-5"
_AGENT_SHOT_CONTEXT_SCHEMA = "hmb-agent-shot-context"
_AGENT_SHOT_CONTEXT_VERSION = 1
_AGENT_STATE_WARNING_NAME = "HMB_AGENT_STATE_DISPLAY_WARNING"
_HMB_POLICY_WARNING_NAME = "HMB_AGENT_POLICY_REQUIRED_WARNING"
_HMB_TOPOLOGY_WARNING_NAME = "HMB_AGENT_CONNECTION_CHECK_WARNING"
_AGENT_EXECUTION_RESULT_PARAMETER = "HMB_AGENT_EXECUTION_RESULT"
_AGENT_SHOT_STORE_PARAMETER = "HMB_AGENT_SHOT_STATES"
_AGENT_SHOT_STORE_SCHEMA = "hmb-agent-shot-states"
_AGENT_SHOT_ROW_PREFIX = "HMB_AGENT_SHOT_ROW_"
_AGENT_OUTPUT_LANGUAGE = "output_language"
_AGENT_OUTPUT_LANGUAGE_HEIGHT = 38
_AGENT_OUTPUT_LANGUAGE_RULESET = "HMB final prose output language"
_AGENT_OUTPUT_LANGUAGES = {"ko": "Korean", "en": "English"}
_AGENT_V93_LANGUAGE_CONTRACTS = (
    "5bda7bac135cfd795a8e1bfd0dffbea3e825f065900509691382b56175b7144a",
    "2d28c4b7adfc5243f661ae65fee12b907c0d054945c74ba5c9095646a6fe437f",
    "1939f0f69ad26ff6a66e7b6e6f43c0f6a09c985cba903aa482ddf9361d6773f8",
    "ecf55143213e8577c08ba8e059a0d50fac9bb26aff293540615bc1a3fb8fd8fa",
    "6148c834e6c5f087dc93aefc3adf1758b9100cab281e1424a8c77a6cb9264d11",
    "7bdd5e5a761773d94d4029e27b5c8b69654c7e541020ccff7d48e361480ad209",
)
# Exact signed lines and the zero-based language mentions that direct final prose.
# Other mentions describe authored Korean source material and must stay intact.
_AGENT_V93_OUTPUT_LANGUAGE_LINES = {
    "3c04dd08d6ae6f47b8449a4a04410261f8da6dc6f6156c1d2379caf9ff07c20f": {0},
    "46a42493dcd9741bb29af6066eff649725bb1289e4eb27447b37b865446df500": {0, 1, 3},
    "849d4d14a9407e212376a9f9cf31b5496e6e6aa45ef953192369e390d1e2bc88": {0},
}
_AGENT_NATIVE_SETTING_KEYS = ("model_provider", "model", "agent", "include_details", "output_schema",
                             "additional_context", "agent_memory", "prompt", _AGENT_OUTPUT_LANGUAGE)
_AGENT_EXECUTION_FAILED_WARNING = "HMB_AGENT_EXECUTION_FAILED_WARNING"
_AGENT_CREATED_WARNING = "HMB_AGENT_CREATED_WARNING"
_AGENT_PROJECT_POLICY_ABSENT_WARNING = "HMB_AGENT_PROJECT_POLICY_ABSENT_WARNING"
_AGENT_PUBLICATION_WARNING = "HMB_AGENT_PUBLICATION_WARNING"
_AGENT_PROJECT_POLICY_ABSENT_MESSAGE = (
    "선택한 프로젝트의 정책이 없습니다. 프로젝트 정책을 적용하지 않고 원본 샷 입력으로 계속 실행합니다. "
    "다른 프로젝트의 정책은 대신 적용하지 않습니다."
)
_AGENT_CREATED_MESSAGE = (
    "Agent 객체만 생성되었습니다. 모델 추론과 HMB 프로젝트 정책 적용은 실행되지 않았습니다. "
    "HMB 샷 작업은 해당 샷의 Prompt 연결과 프로젝트 정책 준비 상태를 확인하세요."
)
_FINAL_TEXT_DISPLAY_NAME = "FINAL TEXT · GENERATOR"
_AGENT_STATE_DISPLAY_NAME = "AGENT STATE · CHAIN ONLY"
_HMB_POLICY_UNAVAILABLE_MESSAGE = (
    "[HMB LOCAL POLICY REQUIRED] The signed local Agent policy is unavailable "
    "or invalid. Reinstall or update HMB_GP_Production from the approved "
    "package, then restart the official Griptape Desktop application."
)
_HMB_PROJECT_POLICY_PENDING_MESSAGE = (
    "[HMB PROJECT POLICY PENDING] 선택한 프로젝트의 정책이 준비 중입니다. "
    "다이노스터·까투리8 정책을 해당 프로젝트 폴더에 설치한 후 다시 실행하세요."
)
_HMB_SOURCE_CONTRACT_INVALID_MESSAGE = (
    "[HMB SOURCE CONTRACT INVALID] 구조화된 HMB 소스 데이터의 형식 또는 주소가 "
    "일치하지 않아 실행을 중단했습니다. Frame Range OFF/미설정, 선택 역할 미지정 "
    "및 emitter 미지정은 정상적인 선택 상태이며 이 오류의 원인이 아닙니다. "
    "HMBPromptLibrary와 HMBVideoPickerLibrary의 구조화 데이터 연결 상태를 확인하십시오."
)
_RUNTIME_FX_SCOPE_HEADER = "HMB VERIFIED FX/TIMING RUNTIME SCOPE (JSON):"
_AGENT_ENGLISH_OUTPUT_CONTRACT = (
    "HMB FINAL OUTPUT LANGUAGE CONTRACT:\n"
    "Write the complete final generator instruction in English, regardless of "
    "the language used in the source fields. Translate the source meaning "
    "faithfully without adding, omitting, weakening, or reinterpreting it. "
    "Preserve source addresses such as @imageN and @videoN, identifiers, proper "
    "nouns, numeric values, and exact quoted dialogue, lyrics, chants, or "
    "on-screen text when the source explicitly requires those words verbatim."
)
_PAIRED_PROMPT_SNAPSHOT_SCHEMA = "hmb-prompt-paired-snapshot"
_PAIRED_PROMPT_SNAPSHOT_VERSION = 1
_PAIRED_PROMPT_SNAPSHOT_KEYS = frozenset({
    "schema",
    "version",
    "generation",
    "visible_sha256",
    "machine_sha256",
    "machine_prompt",
})
_VERIFIED_PROMPT_SOURCE_ATTRIBUTE = "_hmb_verified_prompt_source_node"
_REGISTERED_PROMPT_OWNER_ATTRIBUTE = "_hmb_registered_prompt_source_node"
_FROZEN_PROMPT_SHOT_ATTRIBUTE = "_hmb_frozen_prompt_shot_source"

_WEB_AUTHORITY_SEAL = object()
_EXECUTION_GATE_GUARD = threading.Lock()
_HMB_EXECUTION_STAGES = frozenset({
    "source_wait", "policy_verify", "policy_bootstrap", "prompt_prepare",
    "native_prepare", "media_prepare", "inference", "finalize", "complete",
})


def _hmb_native_values_equal(left, right):
    """Compare authored native values without conflating False, zero or None.

    Unknown SDK objects deliberately compare by identity only. Their equality
    may be stateful or array-valued, so a redundant native setter is safer than
    silently losing an actual model/tool/schema change.
    """
    if left is right:
        return True
    if type(left) is not type(right):
        return False
    if type(left) in (str, int, float, bool, bytes, type(None)):
        return left == right
    if type(left) in (list, tuple):
        return len(left) == len(right) and all(
            _hmb_native_values_equal(a, b) for a, b in zip(left, right))
    if type(left) is dict:
        if len(left) != len(right):
            return False
        key_types = (str, int, float, bool, bytes, type(None))
        if any(type(key) not in key_types for key in (*left, *right)):
            return False
        typed_right = {(type(key), key): value for key, value in right.items()}
        return all((type(key), key) in typed_right
                   and _hmb_native_values_equal(value, typed_right[(type(key), key)])
                   for key, value in left.items())
    return False


class _HMBWebRerenderAuthority:
    """An engine-issued, process-local, single-use permission, never JSON input."""

    __slots__ = ("_seal", "agent", "generator", "request_id", "owner_key", "_claimed", "_lock")

    def __init__(self, seal, agent, generator, request_id, owner_key):
        if seal is not _WEB_AUTHORITY_SEAL:
            raise TypeError("Web rerender authority must be issued by the engine.")
        self._seal = seal
        self.agent = agent
        self.generator = generator
        self.request_id = request_id
        self.owner_key = owner_key
        self._claimed = False
        self._lock = threading.Lock()

    def _claim(self, agent):
        with self._lock:
            if self._seal is not _WEB_AUTHORITY_SEAL or self.agent is not agent or self._claimed:
                raise RuntimeError("Web rerender authority is unavailable or already used.")
            self._claimed = True

    def __reduce__(self):
        raise TypeError("Web rerender authority cannot be serialized.")


def _issue_hmb_web_rerender_authority(agent, *, request_id, generator, owner_key):
    """Called only by the authenticated engine worker after target validation.

    This is an in-process capability boundary, not a remotely exposed request or
    a marker accepted from a parameter. The worker owns authentication, target
    registration, Generator reservation and durable request deduplication.
    """
    if not isinstance(agent, HMBAgentLibrary) or generator is None:
        raise TypeError("Web rerender requires an HMB Agent and a reserved Generator.")
    if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,191}", request_id):
        raise ValueError("Web rerender request identity is invalid.")
    if not isinstance(owner_key, str) or not owner_key or len(owner_key) > 512:
        raise ValueError("Web rerender owner identity is invalid.")
    return _HMBWebRerenderAuthority(_WEB_AUTHORITY_SEAL, agent, generator, request_id, owner_key)


def _agent_execution_gate(node):
    with _EXECUTION_GATE_GUARD:
        gate = getattr(node, "_hmb_execution_gate", None)
        if gate is None:
            gate = threading.Lock()
            node._hmb_execution_gate = gate
        return gate


async def _acquire_agent_execution_gate(node):
    gate = _agent_execution_gate(node)
    # A cancellable wait must never leave a to_thread(lock.acquire) pending;
    # that worker could acquire the lock after its cancelled waiter has gone.
    while not gate.acquire(blocking=False):
        await asyncio.sleep(0.05)
    return gate


async def _run_web_rerender_worker(execution, callback):
    """Keep native model I/O off the loop and drain before facade cleanup."""
    pending = asyncio.create_task(asyncio.to_thread(callback))
    try:
        return await asyncio.shield(pending)
    except asyncio.CancelledError:
        execution._hmb_web_cancelled = True
        # A native stream must not outlive its reservation and write into a
        # cleared facade. Repeated cancellation remains safe.
        while not pending.done():
            try:
                await asyncio.shield(pending)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if pending.done() and not pending.cancelled():
            pending.exception()
        raise


_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE = (
    "[HMB CONNECTION CHECK FAILED] Prompt 연결 상태를 안전하게 확인할 수 없어 "
    "Agent 실행을 중단했습니다. 연결 상태를 확인한 뒤 재시도하십시오."
)
_HMB_AGENT_SHOT_REQUIRED_MESSAGE = "ImageAsset 샷이 연결된 HMBPrompt를 선택하세요."


class _HMBLocalShotCancellation(RuntimeError):
    """An artist stopped one Shot without cancelling the Griptape Flow."""

    def __init__(self):
        super().__init__("Agent preparation was cancelled for this Shot. No new render was submitted.")


class _HMBSourcePreparation:
    """Cancelable reservation, never a native Agent or a saved input value."""

    _hmb_source_preparing = True

    def __init__(self):
        self._hmb_shot_cancelled = False


def _hmb_source_failure(exc):
    if isinstance(exc, _HMBSourcePreparationError):
        return exc
    sound_code = getattr(exc, "code", None)
    sound_code = sound_code if isinstance(sound_code, str) else ""
    if sound_code.startswith("ANALYSIS_"):
        return _HMBSourcePreparationError("SOURCE_ANALYSIS_REFRESH_FAILED")
    if sound_code in {"SOUND_SOURCE_UNAVAILABLE", "SOUND_SOURCE_CHANGED", "SOUND_SOURCE_OUTSIDE_PROJECT", "SOUND_PREPARATION_FAILED"}:
        return _HMBSourcePreparationError("SOURCE_MEDIA_UNAVAILABLE")
    if sound_code in {"SOUND_SHOT_MISMATCH", "SOUND_PROJECT_MISMATCH", "SOUND_SOURCE_IDENTITY_INVALID"}:
        return _HMBSourcePreparationError("SOURCE_SHOT_IDENTITY_MISMATCH")
    if sound_code == "SOUND_OWNER_UNAVAILABLE":
        return _HMBSourcePreparationError("SOURCE_PROMPT_OWNER_UNAVAILABLE")
    if sound_code == "SOUND_CONNECTION_INVALID":
        return _HMBSourcePreparationError("SOURCE_CONNECTION_UNAVAILABLE")
    # Read only to classify. Never retain or publish the original payload.
    text = str(exc).casefold()
    if isinstance(exc, (FileNotFoundError, PermissionError)) or any(part in text for part in (
        "media is unavailable", "unavailable selected image", "media unavailable", "missing media",
    )):
        code = "SOURCE_MEDIA_UNAVAILABLE"
    elif any(part in text for part in (
        "different shot", "wrong shot", "shot identity", "shot is no longer", "channel mismatch",
        "channel or identity", "not in the current imageasset catalog", "identities do not match",
    )):
        code = "SOURCE_SHOT_IDENTITY_MISMATCH"
    elif any(part in text for part in (
        "owner", "deleted", "no exact imageasset publisher", "source node is unavailable",
    )):
        code = "SOURCE_PROMPT_OWNER_UNAVAILABLE"
    elif "routing" in text or "connection" in text or str(exc) == _HMB_TOPOLOGY_UNAVAILABLE_MESSAGE:
        code = "SOURCE_CONNECTION_UNAVAILABLE"
    else:
        code = "SOURCE_VALIDATION_FAILED"
    return _HMBSourcePreparationError(code)


_PUBLIC_OUTPUT_BLOCKED = (
    "[HMB OUTPUT BLOCKED] Internal Agent state was detected. "
    "Use FINAL TEXT · GENERATOR for display."
)
_HMB_EXECUTION_FAILED_MESSAGE = (
    "[HMB EXECUTION FAILED] The protected execution ended without a publishable result."
)

_HMB_NATIVE_FAILURE_CODES = frozenset({
    "MODEL_SELECTION_REQUIRED",
    "MODEL_CREDENTIAL",
    "MODEL_ACCESS",
    "MODEL_RATE_LIMIT",
    "MODEL_TIMEOUT",
    "MODEL_NETWORK",
    "MODEL_PROVIDER",
    "MODEL_OR_ENDPOINT_NOT_FOUND",
    "MODEL_REQUEST_INVALID",
    "ANALYSIS_AUDIO_UNSUPPORTED",
    "ANALYSIS_ORIGINAL_UNAVAILABLE",
    "SHOT_IMAGE_UNAVAILABLE",
    "SHOT_IMAGE_MODEL_UNSUPPORTED",
    "HOST_ADAPTER",
    "EMPTY_OUTPUT",
})


class _HMBModelSelectionRequired(RuntimeError):
    """A saved model must never be replaced by a different paid model."""


class _HMBAnalysisOriginalError(RuntimeError):
    """A selected analysis original could not be prepared for the native call."""


_HMB_NATIVE_FAILURE_STAGES = frozenset({
    "build_agent", "invoke_model", "capture_output", "node_finalize", "native_step", "native_process",
})


def _hmb_execution_failure_message(code: str, *, stage: str = "") -> str:
    """Describe an existing native failure without publishing provider payloads."""

    guidance = {
        "MODEL_SELECTION_REQUIRED": (
            "The saved model/provider selection is preserved but is no longer supported. "
            "Choose a supported model explicitly before running the Agent. "
            "No replacement model was invoked."
        ),
        "MODEL_TIMEOUT": (
            "The Agent model response timed out. This is not a local policy DAT "
            "error. Retry the Agent or check the selected model/provider. "
            "For generators with an existing task ID, retrieve that result before "
            "starting another render."
        ),
        "MODEL_CREDENTIAL": "Check the credentials for the selected Agent model provider.",
        "MODEL_ACCESS": "Check access to the selected Agent model with its provider.",
        "MODEL_RATE_LIMIT": "The Agent model provider reported a rate or quota limit.",
        "MODEL_NETWORK": "The Agent model connection failed. Check the provider connection.",
        "MODEL_PROVIDER": "The Agent model provider reported an execution failure.",
        "MODEL_OR_ENDPOINT_NOT_FOUND": (
            "The Agent service returned HTTP 404. Check the selected model registration "
            "and provider service path; this response alone does not identify which is missing."
        ),
        "MODEL_REQUEST_INVALID": (
            "The Agent provider rejected the request with HTTP 400/422. Check the selected "
            "model's supported inputs and request settings. No replacement model was invoked."
        ),
        "ANALYSIS_AUDIO_UNSUPPORTED": (
            "선택한 Agent 모델은 분석 원본 음원 입력을 지원하지 않습니다. "
            "음원 입력을 지원하는 Gemini 모델을 선택하거나 원본 사용을 해제하세요."
        ),
        "ANALYSIS_ORIGINAL_UNAVAILABLE": (
            "분석 원본을 Agent에 첨부하지 못했습니다. 파일 접근, Prompt 연결, 모델의 입력 지원을 확인하세요."
        ),
        "SHOT_IMAGE_UNAVAILABLE": (
            "선택한 샷의 이미지를 모두 첨부하지 못했습니다. 참조 이미지 확인 결과에서 해당 이미지의 경로와 읽기 상태를 확인하세요."
        ),
        "SHOT_IMAGE_MODEL_UNSUPPORTED": (
            "등록 이미지를 전달하려면 이미지 입력을 지원하는 Griptape Cloud 모델을 선택하세요."
        ),
        "HOST_ADAPTER": "The native Agent or model adapter could not complete execution.",
        "EMPTY_OUTPUT": "The Agent model returned no final text.",
    }
    normalized = str(code or "").strip().upper()
    detail = guidance.get(normalized)
    if detail is None:
        return _HMB_EXECUTION_FAILED_MESSAGE
    safe_stage = str(stage or "").strip().casefold()
    suffix = f" Stage: {safe_stage}." if safe_stage in _HMB_NATIVE_FAILURE_STAGES else ""
    return f"{_HMB_EXECUTION_FAILED_MESSAGE} Reason: {normalized}. {detail}{suffix}"


def _hmb_native_failure_code(exc: BaseException) -> str:
    """Reduce a native/Cloud exception to a policy-free operational code."""

    if isinstance(exc, _HMBModelSelectionRequired):
        return "MODEL_SELECTION_REQUIRED"
    if isinstance(exc, _HMBAnalysisOriginalError):
        return str(exc)
    status = None
    current, seen = exc, set()
    # SDK wrappers may retain the actual HTTP failure only as their cause.
    # Inspect a bounded chain without retaining or publishing any payload text.
    for _ in range(6):
        if not isinstance(current, BaseException) or id(current) in seen:
            break
        seen.add(id(current))
        for candidate in (getattr(current, "status_code", None),
                          getattr(getattr(current, "response", None), "status_code", None),
                          getattr(current, "code", None)):
            try:
                parsed = int(candidate)
            except (TypeError, ValueError, OverflowError):
                continue
            if 400 <= parsed <= 599:
                status = parsed
                break
        if status is not None:
            break
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    if status == 401:
        return "MODEL_CREDENTIAL"
    if status == 403:
        return "MODEL_ACCESS"
    if status == 404:
        return "MODEL_OR_ENDPOINT_NOT_FOUND"
    if status in {400, 422}:
        return "MODEL_REQUEST_INVALID"
    if status == 429:
        return "MODEL_RATE_LIMIT"
    if status in {408, 504}:
        return "MODEL_TIMEOUT"
    if isinstance(status, int) and status >= 500:
        return "MODEL_PROVIDER"

    # The message is inspected only in memory and is never logged or exposed.
    # Provider SDKs do not consistently surface an HTTP status attribute.
    folded = " ".join((
        exc.__class__.__name__,
        str(exc or ""),
    )).casefold()
    if any(token in folded for token in (
        "api key", "apikey", "credential", "unauthorized", "401",
    )):
        return "MODEL_CREDENTIAL"
    if any(token in folded for token in (
        "forbidden", "permission", "entitlement", "model access", "403",
    )):
        return "MODEL_ACCESS"
    if any(token in folded for token in (
        "rate limit", "too many requests", "quota", "429",
    )):
        return "MODEL_RATE_LIMIT"
    if any(token in folded for token in (
        "timeout", "timed out", "deadline exceeded",
    )):
        return "MODEL_TIMEOUT"
    if any(token in folded for token in (
        "connection", "network", "dns", "socket", "tls", "ssl",
    )):
        return "MODEL_NETWORK"
    if isinstance(exc, (AttributeError, KeyError, TypeError, StopIteration)):
        return "HOST_ADAPTER"
    return "MODEL_PROVIDER"


_LEGACY_HMB_ELEMENTS = {
    "PROJECT",
    "projects_root",
    "project",
    "episode",
    "shot",
    "project_load_path",
    "Task",
}
_LEGACY_HMB_SAVED_PROPERTIES = frozenset({
    "projects_root", "project", "episode", "shot", "project_load_path",
})
_PUBLIC_OUTPUT_STATE_KEYS = frozenset(
    {
        "agent_memory",
        "memory",
        "conversation_memory",
        "messages",
        "internal_policy",
        "policy_injection",
        "policy_vault",
        "rulesets",
        "instructions",
        "system",
        "system_prompt",
        "tool",
        "tools",
        "tool_call",
        "tool_calls",
        "tool_result",
        "tool_results",
        "trace",
        "traces",
        "runtime_scope",
        "shared_windows",
        "allowed_segments",
    }
)
# These names are either sealed-policy containers or HMB-derived runtime
# addresses. Their presence is independently sufficient evidence of private
# state. The remaining names are common in legitimate generator documents and
# require a compound Agent-wrapper shape before they are blocked.
_HMB_UNIQUE_RUNTIME_STATE_KEYS = frozenset(
    {
        "internal_policy",
        "policy_injection",
        "policy_vault",
        "rulesets",
        "runtime_scope",
        "shared_windows",
        "allowed_segments",
    }
)
_GENERIC_AGENT_STATE_KEYS = _PUBLIC_OUTPUT_STATE_KEYS - _HMB_UNIQUE_RUNTIME_STATE_KEYS
_SEALED_POLICY_STATE_KEYS = frozenset(
    {
        "internal_policy",
        "policy_injection",
        "policy_vault",
        "rulesets",
        "instructions",
        "system",
        "system_prompt",
    }
)
_SANITIZER_MAX_DEPTH = 64
_SANITIZER_MAX_NODES = 10_000


def _safe_parameter_name(name: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_]", "_", str(name or "")).strip("_")
    return value or "parameter"


def _parameter_exists(node: Any, name: str) -> bool:
    return _parameter_by_name(node, name) is not None


def _parameter_by_name(node: Any, name: str) -> Any:
    try:
        getter = getattr(node, "get_parameter_by_name", None)
        if callable(getter):
            parameter = getter(name)
            if parameter is not None:
                return parameter
    except Exception:
        pass
    parameters = getattr(node, "parameters", {})
    if isinstance(parameters, dict):
        return parameters.get(name)
    try:
        return next(
            (
                parameter
                for parameter in parameters
                if getattr(parameter, "name", "") == name
            ),
            None,
        )
    except Exception:
        return None


def _ensure_agent_output_language(node: Any) -> None:
    if Widget is None:
        return
    existing = _parameter_by_name(node, _AGENT_OUTPUT_LANGUAGE)
    if existing is not None:
        _hmb.ensure_parameter_widget(existing, Widget, name=_AGENT_WIDGET_NAME, library=_AGENT_WIDGET_LIBRARY_NAME)
        return
    height = _AGENT_OUTPUT_LANGUAGE_HEIGHT
    parameter = Parameter(
        name=_AGENT_OUTPUT_LANGUAGE,
        type="str",
        default_value="",
        allowed_modes={ParameterMode.PROPERTY},
        tooltip="최종 출력 본문의 언어를 선택합니다.",
        ui_options={"is_full_width": True, "hide_label": True, "hide_handles": True,
                    "height": height, "min_height": height, "max_height": height,
                    "widget_height": height, "default_height": height,
                    "preferred_height": height, "initial_height": height,
                    "expandable": False, "resizable": False, "compact": True},
    )
    # SDK 0.111 checks all descendants during registration, including the
    # shared widget name. Bind each local trait to its own registered parameter.
    node.add_parameter(parameter)
    _hmb.ensure_parameter_widget(parameter, Widget, name=_AGENT_WIDGET_NAME, library=_AGENT_WIDGET_LIBRARY_NAME)
    if callable(getattr(node, "move_element_to_position", None)):
        for schema_name in ("output_schema", "schema", "output"):
            try:
                index = node.get_element_index(schema_name)
            except ValueError:
                continue
            node.move_element_to_position(_AGENT_OUTPUT_LANGUAGE, index)
            break


def _configure_native_output_ports(node: Any) -> None:
    """Clarify the two native outputs without changing their wire names or types."""
    port_options = {
        "output": (
            _FINAL_TEXT_DISPLAY_NAME,
            "Model final response for Display Text or a downstream generator.",
        ),
        "agent": (
            _AGENT_STATE_DISPLAY_NAME,
            "Native Agent wrapper for Agent-to-Agent chaining only. Do not connect to Display Text.",
        ),
    }
    for name, (display_name, tooltip) in port_options.items():
        try:
            parameter = node.get_parameter_by_name(name)
        except Exception:
            parameter = None
        if parameter is None:
            continue
        try:
            options = dict(getattr(parameter, "ui_options", {}) or {})
            options.update(
                {
                    "display_name": display_name,
                    "tooltip": tooltip,
                }
            )
            parameter.ui_options = options
        except Exception:
            pass
        try:
            parameter.tooltip = tooltip
        except Exception:
            pass
        updater = getattr(parameter, "update_ui_options_key", None)
        if callable(updater):
            for key, value in (
                ("display_name", display_name),
                ("tooltip", tooltip),
            ):
                try:
                    updater(key, value)
                except Exception:
                    pass


def _ensure_agent_state_warning(node: Any) -> None:
    """Install one hidden advisory without changing or deleting graph edges."""
    if ParameterMessage is None:
        return
    try:
        root = getattr(node, "root_ui_element", None)
        children = getattr(root, "children", None) if root is not None else None
        if children is None and root is not None:
            children = getattr(root, "_children", None)
        if isinstance(children, list) and any(
            getattr(child, "name", "") == _AGENT_STATE_WARNING_NAME
            for child in children
        ):
            return
        node.add_node_element(
            ParameterMessage(
                name=_AGENT_STATE_WARNING_NAME,
                title="Agent State is chain-only",
                variant="warning",
                value=(
                    "This connection carries private Agent continuation state. "
                    "Connect FINAL TEXT · GENERATOR to Display Text or a generator."
                ),
                hide=True,
            )
        )
    except Exception:
        # Older engines and lightweight regression stubs may not expose
        # ParameterMessage. Port labels and final-output validation remain active.
        return


def _ensure_hmb_policy_warning(node: Any) -> None:
    """Install one hidden fail-closed policy diagnostic for HMB Prompt runs."""
    if ParameterMessage is None:
        return
    try:
        root = getattr(node, "root_ui_element", None)
        children = getattr(root, "children", None) if root is not None else None
        if children is None and root is not None:
            children = getattr(root, "_children", None)
        if isinstance(children, list) and any(
            getattr(child, "name", "") == _HMB_POLICY_WARNING_NAME
            for child in children
        ):
            return
        node.add_node_element(
            ParameterMessage(
                name=_HMB_POLICY_WARNING_NAME,
                title="HMB Agent policy required",
                variant="warning",
                value=_HMB_POLICY_UNAVAILABLE_MESSAGE,
                hide=True,
            )
        )
    except Exception:
        # RuntimeError and FINAL TEXT still carry the diagnostic on older hosts.
        return


def _ensure_hmb_topology_warning(node: Any) -> None:
    """Install one hidden fail-closed graph-topology diagnostic."""
    if ParameterMessage is None:
        return
    try:
        root = getattr(node, "root_ui_element", None)
        children = getattr(root, "children", None) if root is not None else None
        if children is None and root is not None:
            children = getattr(root, "_children", None)
        if isinstance(children, list) and any(
            getattr(child, "name", "") == _HMB_TOPOLOGY_WARNING_NAME
            for child in children
        ):
            return
        node.add_node_element(
            ParameterMessage(
                name=_HMB_TOPOLOGY_WARNING_NAME,
                title="HMB Agent connection check failed",
                variant="warning",
                value=_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE,
                hide=True,
            )
        )
    except Exception:
        # RuntimeError and FINAL TEXT still carry the diagnostic on older hosts.
        return


def _target_accepts_agent_state(target_parameter: Any) -> bool:
    try:
        input_types = list(getattr(target_parameter, "input_types", None) or [])
    except Exception:
        input_types = []
    return any(str(item or "").strip().casefold() == "agent" for item in input_types)


def _agent_widget_shot_catalog(value: Any) -> dict[str, Any]:
    """Normalize the bounded catalog already accepted by same-flow Python routing."""

    required = {
        "schema",
        "version",
        "publisher_instance_uuid",
        "channel_uuid",
        "generation",
        "metadata_sha256",
        "shots",
    }
    if not isinstance(value, dict) or set(value) != required:
        return {}
    if value.get("schema") != "hmb-shot-routing-catalog" or value.get("version") != 1:
        return {}
    publisher = str(value.get("publisher_instance_uuid") or "").strip()
    channel = str(value.get("channel_uuid") or "").strip()
    metadata_sha256 = str(value.get("metadata_sha256") or "").strip().casefold()
    generation = value.get("generation")
    raw_shots = value.get("shots")
    if (
        not publisher
        or len(publisher) > 128
        or not channel
        or len(channel) > 128
        or not isinstance(generation, int)
        or isinstance(generation, bool)
        or not 1 <= generation <= (1 << 53) - 1
        or re.fullmatch(r"[0-9a-f]{64}", metadata_sha256) is None
        or not isinstance(raw_shots, list)
        or not 1 <= len(raw_shots) <= 5
    ):
        return {}
    shots: list[dict[str, Any]] = []
    shot_ids: set[str] = set()
    shot_numbers: set[int] = set()
    for raw in raw_shots:
        if not isinstance(raw, dict) or set(raw) != {
            "shot_uuid",
            "number",
            "name",
            "revision",
        }:
            return {}
        shot_uuid = str(raw.get("shot_uuid") or "").strip()
        name = " ".join(str(raw.get("name") or "").split())
        number = raw.get("number")
        revision = raw.get("revision")
        if (
            not shot_uuid
            or len(shot_uuid) > 128
            or shot_uuid in shot_ids
            or not name
            or len(name) > 128
            or not isinstance(number, int)
            or isinstance(number, bool)
            or not 1 <= number <= 5
            or number in shot_numbers
            or not isinstance(revision, int)
            or isinstance(revision, bool)
            or not 0 <= revision <= (1 << 53) - 1
        ):
            return {}
        shot_ids.add(shot_uuid)
        shot_numbers.add(number)
        shots.append(
            {
                "shot_uuid": shot_uuid,
                "number": number,
                "name": name,
                "revision": revision,
            }
        )
    shots.sort(key=lambda item: (item["number"], item["shot_uuid"]))
    return {
        "schema": "hmb-shot-routing-catalog",
        "version": 1,
        "publisher_instance_uuid": publisher,
        "channel_uuid": channel,
        "generation": generation,
        "metadata_sha256": metadata_sha256,
        "shots": shots,
    }


def _strict_agent_shot_catalog(value: Any) -> dict[str, Any]:
    """Validate one router-owned catalog or fail closed before state mutation."""

    normalized = _agent_widget_shot_catalog(value)
    if not normalized:
        raise RuntimeError("HMB Agent Shot catalog is invalid.")
    raw_shots = value.get("shots") if isinstance(value, dict) else None
    if not isinstance(raw_shots, list) or any(
        not isinstance(raw, dict)
        or raw.get("shot_uuid") != normalized_shot["shot_uuid"]
        or raw.get("number") != normalized_shot["number"]
        or raw.get("name") != normalized_shot["name"]
        or raw.get("revision") != normalized_shot["revision"]
        for raw, normalized_shot in zip(raw_shots, normalized["shots"])
    ):
        raise RuntimeError("HMB Agent Shot catalog is non-canonical.")
    numbers = [int(item["number"]) for item in normalized["shots"]]
    if numbers != list(range(1, len(numbers) + 1)):
        raise RuntimeError("HMB Agent Shot catalog numbering is invalid.")
    metadata_document = {
        "channel_uuid": normalized["channel_uuid"],
        "generation": normalized["generation"],
        "shots": normalized["shots"],
    }
    expected_hash = hashlib.sha256(
        json.dumps(
            metadata_document,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    if not hmac.compare_digest(normalized["metadata_sha256"], expected_hash):
        raise RuntimeError("HMB Agent Shot catalog metadata hash does not match.")
    return normalized


def _agent_widget_value(
    shot: dict[str, Any] | None = None,
    shot_catalog: Any = None,
    execution_phase: Any = "",
    shot_manager: bool = True,
) -> dict[str, Any]:
    """Return display-only state. Internal policy text must never enter widget data."""
    shot_value = shot if isinstance(shot, dict) else {}
    shot_uuid = str(shot_value.get("shot_uuid") or "").strip()[:128]
    channel_uuid = str(shot_value.get("channel_uuid") or "").strip()[:128]
    bound = bool(shot_uuid and channel_uuid)
    try:
        shot_number = (
            max(1, min(5, int(shot_value.get("number") or 1)))
            if bound
            else 1
        )
    except (TypeError, ValueError, OverflowError):
        shot_number = 1
    catalog = _agent_widget_shot_catalog(shot_catalog)
    if catalog and bound and catalog["channel_uuid"] != channel_uuid:
        catalog = {}
    phase = str(execution_phase or "").strip().casefold()
    if phase not in {"", "authorizing", "preparing", "running"}:
        phase = ""
    return {
        "schema": "hmb-agent-ui",
        "schema_version": 2,
        "native_agent": True,
        "policy_vault": "sealed",
        "policy_injection": "runtime_only",
        "output_sanitizer": True,
        "execution_phase": phase,
        "shot_manager": bool(shot_manager),
        "shot_editor_expanded": True,
        # Selector options are supplied only by the backend same-flow
        # reconciler. Browser-global discovery events never become authority.
        "shot_catalog": catalog,
        "shot": {
            "channel_uuid": channel_uuid if bound else "",
            "shot_uuid": shot_uuid if bound else "",
            "number": shot_number,
            "name": (
                " ".join(
                    str(
                        shot_value.get("name") or f"Shot {shot_number}"
                    ).split()
                )[:128]
                or f"Shot {shot_number}"
                if bound
                else "샷 선택"
            ),
        },
    }


def _configure_agent_widget_parameter(parameter: Any) -> None:
    if parameter is None:
        return
    height = _AGENT_WIDGET_HEIGHT
    try:
        current = None
        try:
            current = node_value = getattr(parameter, "value", None)
            if not isinstance(node_value, dict):
                current = getattr(parameter, "default_value", None)
        except Exception:
            current = getattr(parameter, "default_value", None)
        current_shot = current.get("shot") if isinstance(current, dict) else None
        current_catalog = (
            current.get("shot_catalog") if isinstance(current, dict) else None
        )
        parameter.default_value = _agent_widget_value(current_shot, current_catalog, shot_manager=bool(current.get("shot_manager")) if isinstance(current, dict) else False)
    except Exception:
        pass
    try:
        options = dict(getattr(parameter, "ui_options", {}) or {})
        options.update(
            {
                "display_name": "HMBAgentLibrary",
                "is_full_width": True,
                "height": height,
                "min_height": height,
                "max_height": height,
                "widget_height": height,
                "default_height": height,
                "preferred_height": height,
                "initial_height": height,
                # Griptape classifies every custom widget as an expandable row
                # unless this is explicitly false. An expandable row consumes
                # the node's remaining height even when the widget itself is
                # only 64 px tall, leaving a large black gap above provider.
                "expandable": False,
                "resizable": False,
                "compact": True,
            }
        )
        parameter.ui_options = options
        updater = getattr(parameter, "update_ui_options_key", None)
        if callable(updater):
            for key in (
                "height",
                "min_height",
                "max_height",
                "widget_height",
                "default_height",
                "preferred_height",
                "initial_height",
                "expandable",
                "resizable",
                "compact",
            ):
                try:
                    updater(key, options[key])
                except Exception:
                    pass
    except Exception:
        pass
    _hmb.ensure_parameter_widget(parameter, Widget, name=_AGENT_WIDGET_NAME, library=_AGENT_WIDGET_LIBRARY_NAME)


def _move_agent_widget_below_ports(node: Any) -> None:
    """Place the branded header after native flow/Agent ports and before controls."""
    try:
        root = getattr(node, "root_ui_element", None)
        children = getattr(root, "children", None) if root is not None else None
        if children is None and root is not None:
            children = getattr(root, "_children", None)
        if not isinstance(children, list):
            return
        widget = next(
            (child for child in children if getattr(child, "name", "") == _AGENT_WIDGET_PARAMETER),
            None,
        )
        if widget is None:
            return
        children.remove(widget)
        agent_index = next(
            (index for index, child in enumerate(children) if getattr(child, "name", "") == "agent"),
            1,
        )
        children.insert(min(len(children), agent_index + 1), widget)
    except Exception:
        pass


def _ensure_agent_widget(node: Any) -> None:
    if _parameter_exists(node, _AGENT_WIDGET_PARAMETER):
        parameter = _parameter_by_name(node, _AGENT_WIDGET_PARAMETER)
        _configure_agent_widget_parameter(parameter)
        _move_agent_widget_below_ports(node)
        return

    kwargs: dict[str, Any] = {
        "name": _AGENT_WIDGET_PARAMETER,
        "default_value": _agent_widget_value(),
        "type": "dict",
        "input_types": ["dict"],
        "tooltip": "Protected HMB Agent runtime status. Native Agent controls remain authoritative.",
        "ui_options": {
            "display_name": "HMBAgentLibrary",
            "is_full_width": True,
            "height": _AGENT_WIDGET_HEIGHT,
            "min_height": _AGENT_WIDGET_HEIGHT,
            "max_height": _AGENT_WIDGET_HEIGHT,
            "widget_height": _AGENT_WIDGET_HEIGHT,
            "default_height": _AGENT_WIDGET_HEIGHT,
            "preferred_height": _AGENT_WIDGET_HEIGHT,
            "initial_height": _AGENT_WIDGET_HEIGHT,
            "expandable": False,
            "resizable": False,
            "compact": True,
        },
    }
    if ParameterMode is not None:
        try:
            kwargs["allowed_modes"] = {ParameterMode.PROPERTY}
        except Exception:
            pass
    else:
        kwargs.update(
            {
                "allow_input": False,
                "allow_output": False,
                "allow_property": True,
            }
        )
    # The same configuration path attaches the header widget on creation
    # and on restore, even when other rows already use this widget.
    parameter = Parameter(**kwargs)
    node.add_parameter(parameter)
    _configure_agent_widget_parameter(parameter)
    _move_agent_widget_below_ports(node)


def _is_direct_hmb_prompt_library_connection(
    node: Any,
    *,
    connection_lookup: Any = None,
    node_lookup: Any = None,
    expected_class_lookup: Any = None,
) -> bool:
    """Verify the one canonical Prompt -> Agent edge from host graph data.

    Payload text alone is not provenance: Asset, Picker, a native Prompt, or an
    unrelated node may all produce readable strings.  HMB automation belongs to
    HMBPromptLibrary, so it activates only for the direct registered edge
    ``HMBPromptLibrary.PROMPT_OUT -> HMBAgentLibrary.SHOT_PROMPT_IN``. Upstream nodes
    remain unrestricted because HMBPromptLibrary is responsible for accepting
    and composing them before this boundary.

    Host lookup failures raise instead of being mistaken for a verified absence
    of the HMB Prompt edge. The caller blocks execution with a visible error.
    Optional lookup callables make this graph contract independently testable.
    """

    try:
        # Never let a source retained by an earlier verification survive a
        # missing, foreign, or malformed edge on the next execution.
        setattr(node, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
        node_name = str(getattr(node, "name", "") or "").strip()
        if not node_name:
            raise RuntimeError("Agent node identity is unavailable.")

        if (
            connection_lookup is None
            or node_lookup is None
            or expected_class_lookup is None
        ):
            from griptape_nodes.retained_mode.retained_mode import RetainedMode  # type: ignore
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore
            from griptape_nodes.node_library.library_registry import LibraryRegistry  # type: ignore

            if connection_lookup is None:
                connection_lookup = RetainedMode.get_connections_for_parameter
            if node_lookup is None:
                node_lookup = GriptapeNodes.NodeManager().get_node_by_name
            if expected_class_lookup is None:
                expected_class_lookup = lambda: LibraryRegistry.get_library(
                    _HMB_LIBRARY_NAME
                ).get_node_class(_HMB_PROMPT_NODE_TYPE)

        result = connection_lookup(_AGENT_SHOT_PROMPT_INPUT_PARAMETER, node_name)
        incoming = getattr(result, "incoming_connections", None)
        if incoming is None:
            raise RuntimeError("Prompt connection lookup result is unavailable.")
        if not isinstance(incoming, (list, tuple)):
            raise RuntimeError("Prompt connection lookup returned malformed data.")

        prompt_connections = [
            connection
            for connection in incoming
            if str(getattr(connection, "target_parameter_name", "") or "")
            == _AGENT_SHOT_PROMPT_INPUT_PARAMETER
        ]
        if not prompt_connections:
            return False
        if len(prompt_connections) > 1:
            raise RuntimeError("Prompt connection topology is ambiguous.")

        connection = prompt_connections[0]
        if (
            str(getattr(connection, "source_parameter_name", "") or "")
            != _HMB_PROMPT_OUTPUT_PARAMETER
        ):
            return False
        source_node_name = str(
            getattr(connection, "source_node_name", "") or ""
        ).strip()
        if not source_node_name:
            raise RuntimeError("Prompt connection source identity is missing.")

        source_node = node_lookup(source_node_name)
        if source_node is None:
            raise RuntimeError("Prompt connection source node is unavailable.")
        expected_class = expected_class_lookup()
        if not isinstance(expected_class, type):
            raise RuntimeError("Registered HMB Prompt class is unavailable.")
        if type(source_node) is not expected_class:
            return False
        metadata = getattr(source_node, "metadata", None)
        if not isinstance(metadata, dict):
            return False
        verified = (
            str(metadata.get("library") or "") == _HMB_LIBRARY_NAME
            and str(metadata.get("node_type") or "") == _HMB_PROMPT_NODE_TYPE
        )
        if not verified:
            return False
        # The exact registered source instance is the private paired-data
        # transport. PROMPT_OUT itself remains an ordinary human-readable str.
        setattr(node, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, source_node)
        return True
    except Exception as exc:
        raise RuntimeError(
            "HMBAgentLibrary Prompt connection topology could not be verified."
        ) from exc


class _FrozenHMBPromptShotSource:
    """Read-only paired data from one verified registered Prompt manager."""
    def __init__(self, owner, document, agent_subscription):
        if not isinstance(document, dict) or document.get("schema") != "hmb-prompt-shot-document" or document.get("version") != 1:
            raise RuntimeError("HMB Prompt Shot document is invalid.")
        self._owner = owner
        self._document = copy.deepcopy(document)
        self._subscription = {**agent_subscription, "participant_kind": "prompt"}
        supplied = self._document.get("subscription")
        if not isinstance(supplied, dict) or any(supplied.get(key) != self._subscription.get(key) for key in ("schema", "version", "participant_kind", "enabled", "channel_uuid", "shot_uuid", "shot_number", "shot_name")):
            raise RuntimeError("HMB Prompt Shot document identity is invalid.")
        self.visible_prompt = self._document.get("visible_prompt")
        self.machine_prompt = self._document.get("machine_prompt")
        if not isinstance(self.visible_prompt, str) or not self.visible_prompt or not isinstance(self.machine_prompt, str) or not self.machine_prompt:
            raise RuntimeError("HMB Prompt Shot document is empty.")
        self._hmb_shot_route_status = {"ok": True, "code": "ready"}
    def _hmb_shot_channel_subscription(self):
        return copy.deepcopy(self._subscription)
    def _hmb_agent_prompt_snapshot(self, visible_prompt):
        if visible_prompt != self.visible_prompt:
            raise RuntimeError("HMB Prompt visible snapshot changed.")
        paired = copy.deepcopy(self._document.get("paired_snapshot"))
        if not isinstance(paired, dict) or paired.get("machine_prompt") != self.machine_prompt:
            raise RuntimeError("HMB Prompt paired snapshot is invalid.")
        return paired
    def _hmb_agent_shot_context(self, visible_prompt):
        if visible_prompt != self.visible_prompt:
            raise RuntimeError("HMB Prompt Shot context changed.")
        return copy.deepcopy(self._document.get("shot_context") or self._document.get("context") or {})
    def _hmb_agent_reference_media(self, machine_prompt):
        if machine_prompt != self.machine_prompt:
            raise RuntimeError("HMB Prompt media snapshot changed.")
        return copy.deepcopy(self._document.get("reference_media") or {})
    def _hmb_agent_generation_context(self, machine_prompt):
        if machine_prompt != self.machine_prompt:
            raise RuntimeError("HMB Prompt generation snapshot changed.")
        return copy.deepcopy(self._document.get("generation_context") or {})

    def _hmb_agent_generation_context_for_media(self, machine_prompt, originals, sound_snapshot):
        from _hmb_sound import generation_context_with_analysis_audio
        return generation_context_with_analysis_audio(self._hmb_agent_generation_context(machine_prompt),
            self._document.get("analysis_audio_generators"), originals)
    def _hmb_project_identity(self):
        return resolve_project(self._document.get("project_identity"), default_legacy=False)

    def _hmb_agent_sound_snapshot(self, machine):
        if machine != self.machine_prompt:
            raise RuntimeError("Prompt Shot sound snapshot changed.")
        return copy.deepcopy(self._document.get("audio_sources") or {})


def _is_prompt_shot_manager(source):
    enabled = getattr(source, "_hmb_shot_manager_enabled", None)
    return callable(enabled) and enabled() is True


def _prompt_transport_text(prompt_value: Any) -> str:
    value = getattr(prompt_value, "value", prompt_value)
    return str(value or "")


def _hmb_analysis_public_source_preview(value: str, originals: list[dict]) -> str:
    """Project only display names from verified analysis sources."""
    additions = {"image": [], "video": [], "audio": []}
    for row in originals:
        kind = row.get("kind") if isinstance(row, dict) else None
        if kind not in additions:
            continue
        token = str(row.get("shot_reference") or "")
        if not re.fullmatch(r"@(?:image|video|audio)[1-9][0-9]{0,2}|@analysis_original(?:_(?:image|video|audio)_?[1-9][0-9]{0,2})?", token):
            token = "@analysis_original"
        name = str(row.get("name") or "")
        path = str(row.get("path") or "")
        label = ntpath.basename(name) if not name.startswith("data:") and "://" not in name else ""
        if not label and not path.startswith("data:") and "://" not in path:
            label = ntpath.basename(path)
        label = "".join(char if char.isprintable() else " " for char in label).strip()[:128]
        additions[kind].append(f"{token} = {label or kind} / Analysis source")
    if not value or not any(additions.values()):
        return value
    lines = value.splitlines()
    for kind, title, placeholder in (
            ("image", "IMAGE SOURCE:", "No image source assigned in HMBPromptLibrary."),
            ("video", "VIDEO SOURCE:", "No video source assigned in HMBPromptLibrary."),
            ("audio", "SOUND SOURCE:", "")):
        extra = additions[kind]
        if not extra:
            continue
        if title not in lines:
            lines.extend([title, *extra, ""])
            continue
        start = lines.index(title) + 1
        end = next((index for index in range(start, len(lines)) if not lines[index]), len(lines))
        lines[start:end] = [line for line in lines[start:end] if line != placeholder] + extra
    return "\n".join(lines).rstrip() + "\n"


def _prompt_text_sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _agent_output_language(value: Any) -> str:
    return value if isinstance(value, str) and value in _AGENT_OUTPUT_LANGUAGES else ""


def _agent_output_language_instruction(value: Any) -> str:
    language = _AGENT_OUTPUT_LANGUAGES.get(_agent_output_language(value))
    if not language:
        return ""
    return (f"Write ordinary final-response prose in {language}. Keep the requested content and format, "
            "including schema keys, reference tokens, identifiers, dialogue, and literal screen text.")


def _agent_v93_english_rules(project: list[str], shot: list[str]) -> tuple[list[str], list[str]]:
    """Adapt only the final prose language when projecting signed Korean-default rules."""
    remaining = dict(_AGENT_V93_OUTPUT_LANGUAGE_LINES)

    def translate(rule: str) -> str:
        lines = rule.splitlines(keepends=True)
        for i, line in enumerate(lines):
            mentions = remaining.pop(_prompt_text_sha256(line.strip()), None)
            if mentions is None:
                continue
            first, *parts = line.split("Korean")
            lines[i] = first + "".join(("English" if n in mentions else "Korean") + part
                                        for n, part in enumerate(parts))
        return "".join(lines)

    rules = ([translate(rule) for rule in project], [translate(rule) for rule in shot])
    if remaining:
        raise RuntimeError("서명된 정책의 영문 출력 규칙을 확인할 수 없습니다.")
    return rules


def _agent_output_language_state(agent: Any, language: str, *, signed: bool = False) -> Any:
    """Supply a per-invocation language choice without changing the chained Agent state."""
    language = _agent_output_language(language)
    if not language and not signed:
        return agent
    rulesets = getattr(agent, "rulesets", None)
    if not isinstance(rulesets, (list, tuple)):
        if not language:
            return agent
        raise RuntimeError("The native Agent cannot receive the selected output language.")
    retained = []
    for ruleset in rulesets:
        name = ruleset.get("name") if isinstance(ruleset, dict) else getattr(ruleset, "name", None)
        if str(name or "").strip().casefold() != _AGENT_OUTPUT_LANGUAGE_RULESET.casefold():
            retained.append(ruleset)
    if not language and len(retained) == len(rulesets):
        return agent
    if language:
        rule = _AGENT_OUTPUT_LANGUAGES[language] if signed else _agent_output_language_instruction(language)
        retained.append({"name": _AGENT_OUTPUT_LANGUAGE_RULESET, "rules": [rule]})
    invocation = copy.copy(agent)
    invocation.rulesets = retained
    return invocation


def _with_english_agent_output_contract(final_prompt: Any) -> str:
    """Append one private output-language rule to the model-bound prompt."""

    prompt_text = str(getattr(final_prompt, "value", final_prompt) or "")
    if prompt_text.strip():
        return prompt_text.rstrip() + "\n\n" + _AGENT_ENGLISH_OUTPUT_CONTRACT
    return _AGENT_ENGLISH_OUTPUT_CONTRACT


_SW_RENDER_DIRECTION = (
    "Write the requested shot directly, at the requested detail. State each direction once; "
    "retain distinct action, timing, silhouette, occlusion and effect-lighting instructions. "
    "A reference named in prose expresses the artist's direction. Attribute selected analysis "
    "to its report, and reserve claims of inspection for samples actually available to you. "
    "Keep dialogue, screen text and other requested literals exact."
)
_SW_TEXT_ONLY_DIRECTION = (
    "This shot's reference list is empty. Carry the described subject, acting and camera as "
    "directed by the artist; use that attribution throughout when referring to the named source."
)
_SW_STAND_IN_DIRECTION = (
    "Keep the original acting beats and timing, including any specified holds and the targets and timing of contacts. "
    "Carry over whole-body travel and facing where supported. Do not infer matching limb poses "
    "or joint paths from the artist's mention of a playblast. Give the original camera framing, "
    "movement and timing their own direction."
)
_SW_WRAP_DIRECTION = (
    "If the wrap passes behind the subject and other foreground objects, reveal it as it clears "
    "the current occluder in the camera view."
)
_SW_WRAP_EFFECT_EN = r"(?:vortex|whirlwind|(?:ribbon|band)(?: of light)?|light (?:ribbon|band)|smoke)"
_SW_WRAP_EFFECT_KO = r"(?:회오리|소용돌이|(?:빛(?:의)?\s*)?(?:리본|띠)|연기)"


_SW_REPLACE_ACTION = re.compile(
    r"(?:(?:플레이블라스트의 )?(?:사람형|인간형|휴머노이드) (?:대역|프록시)(?:을|를) "
    r"(?:(?:승인(?:된)? )?시트에 지정된 )?날개(?:가)? 달린 (?:비행 )?(?:로봇|기체)(?:으)?로 (?:교체|대체)(?:한다|합니다|하세요|해)"
    r"|(?:please )?replace (?:the |a )?human(?:oid|[- ](?:form|shaped))? (?:stand[- ]in|proxy) with "
    r"(?:the |a |an )?(?:approved |designated |specified )?winged (?:flying )?(?:robot|aircraft))"
)
_SW_KEEP_ACTION = re.compile(
    r"(?:원래|원본|기존) (?:연기|퍼포먼스)(?:와|과|,) 카메라(?:를|는)? 유지(?:한다|합니다|하세요|해)"
    r"|(?:keep|preserve|retain) (?:the )?(?:original|source) (?:acting|performance) and (?:the )?camera"
)
_SW_SELECT_TARGET = re.compile(
    r"마스크는 (?:그 |해당 |교체할 )?(?:기체|로봇|대상)(?:을|를) (?:가리킨다|지목한다|선택한다)"
    r"|the mask (?:identifies|selects) (?:the|that) (?:aircraft|robot)"
)
_SW_WRAP_TARGET_KO = r"(?:기체|비행기|캐릭터|로봇|날개)"
_SW_WRAP_TARGET_EN = r"(?:the |that )?(?:aircraft|airframe|character|robot|wing)"
_SW_WRAP_ACTION = re.compile(
    r"(?:(?:(?:기체|비행기|로봇)(?:가|이) )?착지한 (?:뒤|후)(?:에만|에)?[, ]+)?"
    rf"(?:{_SW_WRAP_TARGET_KO} (?:주위|주변)(?:를|을)? {_SW_WRAP_EFFECT_KO}(?:이|가)"
    rf"|{_SW_WRAP_EFFECT_KO}(?:이|가) {_SW_WRAP_TARGET_KO}(?:를|을| (?:주위|주변)(?:를|을)?)) "
    r"감(?:싼다|쌉니다|싸세요|싸라)"
    r"|(?:(?:only )?after (?:the (?:aircraft|robot) lands|landing),? )?"
    rf"(?:wrap (?:the |a |an |some )?{_SW_WRAP_EFFECT_EN} (?:around|round) {_SW_WRAP_TARGET_EN}"
    rf"|(?:the |a |an )?{_SW_WRAP_EFFECT_EN} (?:wraps? (?:around|round)|encircles?|surrounds?) {_SW_WRAP_TARGET_EN})"
)
_SW_EXISTING_LIGHT = re.compile(
    r"(?:격납고의 )?(?:기존|원래) (?:조명|라이팅)(?:을|를) 유지(?:한다|합니다|하세요|해)"
    r"|(?:keep|retain|preserve|maintain) (?:the )?(?:existing|original) (?:hangar )?lighting"
)
_SW_FX_ONLY_CANCELLATION = re.compile(
    rf"(?:(?:파란|붉은|흰) )?{_SW_WRAP_EFFECT_KO} (?:이펙트|효과)의 추가만 취소(?:한다)?"
    rf"|cancel only the (?:{_SW_WRAP_EFFECT_EN}) effect"
)
_SW_REPLACE_ONLY_CANCELLATION = re.compile(
    r"(?:날개 (?:달린 )?로봇|기체) 교체(?:안)?(?:은|는|를)? 취소(?:한다)?"
    r"|cancel (?:only )?the (?:aircraft|robot) replacement"
)


def _sw_retarget_and_wrap(fields: dict) -> tuple[bool, bool]:
    """Add optional model/output advice only for complete, unambiguous authored actions.

    Other wording, including an edited direction, goes to the model verbatim.
    A partial match inside a longer instruction cannot authorize a rewrite.
    """
    if fields.get("PRESERVED_TEXT") or fields.get("EMOTION_INTENT"):
        return False, False

    def clauses(key):
        return [" ".join(part.casefold().split()) for part in re.split(r"[.!。\n]+", fields.get(key, ""))
                if part.strip()]

    style = clauses("PROJECT_STYLE_LOOK")
    if any(not _SW_EXISTING_LIGHT.fullmatch(line) for line in style):
        return False, False
    scene = clauses("SCENE_CONTEXT")
    fx = clauses("VIDEO_VFX")
    # A second subject, qualification or unclassified sentence can change scope.
    roles = []
    for line in scene:
        for role, pattern in (("replace", _SW_REPLACE_ACTION), ("keep", _SW_KEEP_ACTION), ("select", _SW_SELECT_TARGET)):
            if pattern.fullmatch(line):
                roles.append(role)
                break
    retarget = (len(roles) == len(scene)
                and sorted(roles) in (["keep", "replace"], ["keep", "replace", "select"]))
    if scene and not retarget and not (len(scene) == 1 and _SW_REPLACE_ONLY_CANCELLATION.fullmatch(scene[0])):
        return False, False
    wrap = len(fx) == 1 and bool(_SW_WRAP_ACTION.fullmatch(fx[0]))
    if fx and not wrap:
        confirmed = ("기체 교체는 예정대로 진행한다", "proceed with the aircraft replacement as planned")
        isolated_cancel = (_SW_FX_ONLY_CANCELLATION.fullmatch(fx[0]) and
                           (len(fx) == 1 or (len(fx) == 2 and fx[1] in confirmed)))
        if not isolated_cancel:
            return False, False
    return retarget, wrap


def _paired_prompt_directions(machine: str) -> tuple[dict, dict]:
    """Read job and authored text sections from a host-verified Prompt envelope."""
    # JSON may contain literal Unicode line separators inside quoted screen text.
    lines = [line.removesuffix("\r") for line in machine.split("\n")]
    job_header, field_header = "HMB JOB DATA (JSON):", "USER DESCRIPTION DATA (JSON):"
    if lines.count(job_header) != 1 or lines.count(field_header) != 1:
        return {}, {}
    try:
        job = json.loads(lines[lines.index(job_header) + 1])
        fields = json.loads(lines[lines.index(field_header) + 1])
    except (IndexError, ValueError, RecursionError):
        return {}, {}
    if not isinstance(job, dict) or job.get("schema") != "hmb-public-job-data" or not isinstance(fields, dict):
        return {}, {}
    return job, fields


def _shot_surface_2d_selections(machine: str) -> list[dict]:
    """Keep the user's per-image selection on the same ticket as the native result."""
    if not isinstance(machine, str) or '"surface_2d"' not in machine:
        return []
    job, _ = _paired_prompt_directions(machine)
    selections = []
    for row in job.get("images") or ():
        if (not isinstance(row, dict) or row.get("surface_2d") is not True
                or row.get("image_main_type") != "Character" or row.get("image_sub_type") == "Analysis"):
            continue
        image = row.get("image")
        if not isinstance(image, str) or not re.fullmatch(r"@image[1-9][0-9]*", image):
            continue
        identity = row.get("identity")
        # Only transport source addresses. Free-form instructions and the full
        # paired document do not belong in a saved Generator receipt.
        ranges = [
            {k: binding.get(k) for k in ("video", "marker_color", "segments")}
            for binding in job.get("frame_ranges") or ()
            if isinstance(binding, dict) and binding.get("image") == image and binding.get("enabled") is True
        ]
        # One sheet may have timed and full-length bindings at once. A
        # video-wide or matching range must not be widened by its own label.
        for binding in row.get("bindings") or ():
            if not isinstance(binding, dict) or not binding.get("marker_color"):
                continue
            video, marker = binding.get("video"), binding["marker_color"]
            if any(r["video"] == video and (r["marker_color"] in ("", None, "Video-wide", marker)
                                            or marker == "Video-wide") for r in ranges):
                continue
            ranges.append({"video": video, "marker_color": marker, "segments": []})
        selections.append({"image": image, "source_uid": identity.get("source_uid", "") if isinstance(identity, dict) else "",
                           "ranges": ranges})
    return selections


def _agent_generator_model(settings: dict, generator: Any) -> str:
    model = settings.get("common", {}).get("model_id", "")
    name = getattr(generator, "name", None)
    if name:
        model = next((row["model_id"] for row in settings.get("sources", [])
                      if row.get("generator") == name and row.get("model_id")), model)
    return model


def _shot_boundary_references(job: dict) -> list[str]:
    """Index explicit boundary roles in this shot only, never look up another shot."""
    videos = job.get("videos")
    if not isinstance(videos, list):
        return []
    roles = {
        "앞컷끝": "previous exit",
        "앞샷끝": "previous exit",
        "이전컷끝": "previous exit",
        "이전샷끝": "previous exit",
        "다음컷시작": "following entry",
        "다음샷시작": "following entry",
        "뒤컷시작": "following entry",
        "previousshotexit": "previous exit",
        "nextshotentry": "following entry",
    }
    slots = [v.get("video") for v in videos if isinstance(v, dict)]
    result = []
    for video in videos:
        if not isinstance(video, dict) or (
            video.get("video_main_type"), video.get("video_sub_type"), video.get("control_role")
        ) != ("Custom / Context", "Custom", "Custom Role"):
            continue
        token, label = video.get("video"), video.get("custom_control_role")
        if (not isinstance(token, str) or not re.fullmatch(r"@video[1-9][0-9]*", token)
                or slots.count(token) != 1 or not isinstance(label, str)):
            continue
        # A role label may stand alone or precede a delimited scope note. Leave
        # free prose (including negated instructions) to the authored text.
        head = re.split(r"[:：.\n|]", label, maxsplit=1)[0]
        key = re.sub(r"\s+", "", head).casefold().removesuffix("상태")
        if key in roles:
            result.append(f"{token} = {roles[key]}")
    return result


def _shot_primary_previews(job: dict) -> list[str]:
    """A saved role alone is not a source in a connected Shot."""
    links = job.get("connections")
    videos = job.get("videos")
    if not isinstance(links, dict) or links.get("picker") is not True or not isinstance(videos, list):
        return []
    slots = [row.get("video") for row in videos if isinstance(row, dict)]
    result = []
    for row in videos:
        if not isinstance(row, dict):
            continue
        if row.get("picker_selection_pending") is True:
            continue
        identity = row.get("identity")
        if not isinstance(identity, dict):
            continue
        uid = identity.get("video_uid") or identity.get("source_uid")
        if not isinstance(uid, str) or not uid.strip():
            continue
        token = row.get("video")
        if (isinstance(token, str) and re.fullmatch(r"@video[1-9][0-9]*", token)
                and slots.count(token) == 1
                and row.get("video_main_type") in ("Maya Preview / Playblast", "Blender Preview / Render")
                and row.get("video_sub_type") == "Original Preview"
                and row.get("control_role") == "Primary Unified Shot Control"
                and row.get("source_type") == "Unified Shot-Control Video"):
            result.append(token)
    return result


def _with_shot_field_sources(prompt: str, machine: str, *, generator_model: str = "") -> str:
    """Describe the five source choices for this verified shot without editing its paired data."""
    job, fields = _paired_prompt_directions(machine)
    if not job:
        return prompt
    lines = [
        "Write concise production directions in the selected output language and the Generator's existing format. "
        "Cover the five areas below in natural prose. An authored change applies to its named subject, property and "
        "shot interval. Inherit other details from their assigned sources. Distinguish what the artist asked for, "
        "what a selected analysis reports and what is visible in supplied media. Do not describe unseen details."
    ]
    areas = (
        ("PROJECT_STYLE_LOOK", "Colour and look", "Describe the project's applicable rendering qualities. Match assigned appearance sheets and keep the approved lighting of this shot for unspecified details, including natural responses to movement and contact."),
        ("SCENE_CONTEXT", "Staging and camera", "Preserve the original blocking, framing, camera movement and timing wherever the shot gives those cues."),
        ("EMOTION_INTENT", "Acting and emotion", "Carry the original performance and expression through the remaining beats without inventing a new emotion."),
        ("VIDEO_VFX", "Effects", "Keep established effects and execute effects assigned in any field or selected visual reference, within their specified timing. Sound-effect playback alone adds no visual effect."),
        ("PRESERVED_TEXT", "Dialogue and on-screen text", "Keep supplied dialogue, transcripts and screen text verbatim. Do not guess untranscribed words or invent lines or lettering."),
    )
    field_sources = job.get("analysis_field_sources")
    for key, area, inherited in areas:
        value = fields.get(key)
        authored = f"Apply the artist's {key} direction. " if isinstance(value, str) and value.strip() else ""
        source = field_sources.get(key) if isinstance(field_sources, dict) else None
        if isinstance(source, dict) and source.get("source") == "analysis":
            authored = f"The {key} text is a selected analysis observation. "
        elif isinstance(source, dict) and source.get("source") == "artist_then_analysis":
            count = source.get("analysis_suffix_lines")
            if type(count) is int and count > 0:
                suffix = "line" if count == 1 else "lines"
                authored = (f"Apply the artist's opening {key} text to its specified scope. "
                            f"Read the final {count} {suffix} of that field as selected analysis. ")
        lines.append(f"{area} — {authored}{inherited}")
    tracks = job.get("audios")
    if isinstance(tracks, list) and tracks:
        from _hmb_sound import effective_sound_lipsync

        spoken = [str(index) for index, row in enumerate(tracks, 1) if isinstance(row, dict) and effective_sound_lipsync(row)]
        if spoken:
            lines[-1] += (f" For dialogue entries {', '.join(spoken)}, preserve each assigned utterance, its named "
                          "speaker and overlapping shot intervals by default, including when the transcript is blank "
                          "or a legacy lip-sync checkbox is unset or false. An authored no-speech or no-mouth-motion "
                          "direction applies only to the named speaker, requested action and specified interval. "
                          "Keep concurrent speakers and speech outside that restriction. Use supplied dialogue "
                          "as a transcript for words and pronunciation. Never dub the line a second time. "
                          "Keep source in/out distinct from shot placement. Do not assign an unspecified speaker.")
            if generator_model == "kling-4.0":
                lines[-1] += (" Describe the assigned mouth performance and timing in prose only. This generator "
                              "does not receive these separate recordings. Do not emit audio-slot tokens.")
            else:
                lines[-1] += (" Where the original recording is delivered as a generation reference, synchronize "
                              "the speaker's mouth with its actual speech, timing, pauses and breaths. Otherwise use "
                              "only the supplied speaker and timing in prose and omit unsupported audio-slot tokens "
                              "and claims of hearing the track.")
        lines[-1] += " Delivery-mix-only audio, music and sound effects do not direct mouth animation."
    if any(isinstance(value, str) and _SW_DESELECTED_ADDRESS.search(value)
           for key, value in fields.items() if key != "PRESERVED_TEXT"):
        lines.append(
            "A deselected source label is an editor-only locator. Rephrase the usable direction without the "
            "obsolete address. Keep other assignments and exact literal content. Never reuse the old number."
        )
    previews = _shot_primary_previews(job)
    if previews:
        lines.append(
            "Original Preview assignments in this Shot: " + ", ".join(previews)
            + ". For each primary actually delivered, open the generation direction by asking the Generator "
            "to look at the corresponding frames of that video by token and finish the same moving shot. "
            "Keep unchanged acting and camera matched independently frame by frame, with the original edit. "
            "Apply assigned designs to the moving subjects at those moments. Respect explicit changes, "
            "supported anatomy, assigned spans and source priority. Do not invent details, resolve a tie by "
            "list order or treat pending or withheld clips as attached."
        )
    elif isinstance(job.get("videos"), list) and any(
        isinstance(row, dict) and row.get("video_sub_type") == "Original Preview"
        for row in job["videos"]
    ):
        lines.append(
            "The saved Original Preview role has no confirmed primary binding here. Keep the artist's "
            "directions, but omit unbound video addresses and claims of a supplied moving original."
        )
    boundaries = _shot_boundary_references(job)
    if boundaries:
        lines.append("Boundary roles in this job only: " + ", ".join(boundaries)
                     + ". Use each custom_control_role only within its stated scope. "
                     "These labels do not establish delivery, inspection, timing or shot order.")
    return str(prompt) + "\n\n" + "\n".join(lines)


_SW_DESELECTED_ADDRESS = re.compile(r"\[deselected (?:image|video) source #[1-9][0-9]*\]")
_SW_PROTECTED_LINE = re.compile(
    r"^[ \t]*\[(?:Proper Noun|Dialogue|Lip-sync (?:Transcript|Speech)|Lyrics|Chant|On-screen Text)\][^\r\n]*"
    r"|\{\{[^{}\r\n]*\}\}|\x60[^\x60\r\n]*\x60", re.IGNORECASE | re.MULTILINE,
)


def _sw_omit_editor_addresses(output: str, machine: str) -> str:
    """Remove only editor addresses traceable to this Shot, without reusing a slot."""
    if "[deselected " not in output or not isinstance(machine, str):
        return output
    job, fields = _paired_prompt_directions(machine)
    if not job:
        return output
    markers = set()
    protected = set()
    for key, text in fields.items():
        if not isinstance(text, str):
            continue
        if key == "PRESERVED_TEXT":
            protected.update(_SW_DESELECTED_ADDRESS.findall(text))
        elif key in ("PROJECT_STYLE_LOOK", "SCENE_CONTEXT", "EMOTION_INTENT", "VIDEO_VFX"):
            for index, part in enumerate(_hmb._PROMPT_LITERAL_SPANS.split(text)):
                if index % 2:
                    protected.update(_SW_DESELECTED_ADDRESS.findall(part))
                else:
                    for literal in _SW_PROTECTED_LINE.finditer(part):
                        protected.update(_SW_DESELECTED_ADDRESS.findall(literal.group()))
                    markers.update(_SW_DESELECTED_ADDRESS.findall(part))
    markers.difference_update(protected)
    if not markers:
        return output
    spans = [m.span() for regex in (_hmb._PROMPT_LITERAL_SPANS, _SW_PROTECTED_LINE)
             for m in regex.finditer(output)]
    def omit(match):
        if match.group() not in markers or any(a <= match.start() < b for a, b in spans):
            return match.group()
        return ""
    cleaned = _SW_DESELECTED_ADDRESS.sub(omit, output)
    return cleaned if cleaned.strip() else output


def _sw_text_only_fields(machine: str, media: dict) -> dict:
    """Recognize a complete paired text-only job. Unknown or declared sources stay untouched."""
    if media.get("images") != [] or media.get("videos") != [] or media.get("audios"):
        return {}
    job, fields = _paired_prompt_directions(machine)
    if (job.get("images") != [] or job.get("videos") != []
            or any(job.get(key) for key in ("audios", "sound_direction", "sound_prompt", "control_only_bindings", "frame_ranges"))
            or not all(isinstance(v, str) for v in fields.values())):
        return {}
    return fields


_SW_LITERAL_MARKS = re.compile(r"""["“”‘「」『』`{}]|(?<!\w)['’](?=\w)""")
_SW_REPLACE_REFERENCE = re.compile(
    r"(?P<subject>Replace (?:the|a|an) [\w'’ -]{1,120}?) "
    r"(?:seen|shown|depicted|visible) in the (?P<source>playblast|animatic|storyboard)(?= with )",
    re.IGNORECASE,
)
_SW_PRESERVE_REFERENCE = re.compile(
    r"(?P<action>(?:Preserve|Keep|Retain) (?:the )?(?:original |source )?"
    r"(?:acting|camera|performance|framing|timing)(?: and (?:the )?(?:original )?"
    r"(?:acting|camera|performance|framing|timing))?) (?P<precision>exactly )?"
    r"as (?:established|seen|shown|depicted) in the (?P<source>playblast|animatic|storyboard)(?=[:.,;]|$)",
    re.IGNORECASE,
)


def _sw_finish_text_only_direction(output: str, fields: dict) -> str:
    """Correct a few unambiguous generated prose constructions, leaving authored literals intact."""
    if not fields or fields.get("PRESERVED_TEXT") or _SW_LITERAL_MARKS.search(output):
        return output
    authored = "\n".join(fields.values()).casefold()
    if (_SW_LITERAL_MARKS.search(authored) or re.search(
        r"\b(?:report(?:s|ed)?|according to|saw|observed|dialogue|screenplay|verbatim|caption|subtitle)\b"
        r"|(?:보였다|보인다|목격|관찰|보고서|자막|대사|화면\s*문구|그대로\s*(?:표시|인용))",
        authored, re.IGNORECASE,
    )):
        return output
    source_names = {"playblast": "플레이블라스트", "animatic": "애니매틱", "storyboard": "스토리보드"}
    retarget, wrap = _sw_retarget_and_wrap(fields)
    if not (retarget or wrap):
        return output

    def correct(sentence):
        # This is only plain renderer-facing instruction prose. Leave a copied line,
        # a screenplay, qualifications, and third-party observations in their own voice.
        if (not sentence or sentence.strip().casefold() in authored or "\n" in sentence.strip()
                or re.search(r"\b(?:according to|report(?:s|ed)?|if|unless|dialogue|subtitle|reads?|says?)\b",
                             sentence, re.IGNORECASE)):
            return sentence
        for pattern, replacement in (
            (_SW_REPLACE_REFERENCE, lambda m: m["subject"] + " described in the brief"),
            (_SW_PRESERVE_REFERENCE, lambda m: m["action"] + " " + (m["precision"] or "")
             + "as directed by the artist for the " + m["source"]),
        ):
            match = pattern.match(sentence)
            if retarget and match:
                name = match["source"].casefold()
                if (match.group().casefold() not in authored
                        and not re.search(r"\b(?:seen|shown|depicted|visible|established) in (?:the|a|an) "
                                          + re.escape(name) + r"\b", authored)
                        and (name in authored or source_names[name] in authored)):
                    return replacement(match) + sentence[match.end():]
        if retarget:
            mixed = re.fullmatch(
                r"(?:Preserve|Keep|Retain) the (?:original|source) (?:performance|acting) and (?:the )?camera"
                r"(?: exactly as (?:directed|requested))?[,;:] (?:keeping|keep|maintaining|maintain) the same "
                r"(?P<items>[a-z, ]+?)(?: unchanged)?(?: throughout)?\.", sentence, re.IGNORECASE)
            if mixed:
                items = set(re.split(r",\s*(?:and )?|\s+and\s+", mixed["items"].casefold()))
                if ({"poses", "timing", "framing"} <= items
                        and items <= {"poses", "timing", "framing", "movement", "contact", "contacts"}):
                    camera = "framing, movement and timing" if "movement" in items else "framing and timing"
                    return ("Keep the original acting beats and timing, including any specified holds and the targets and timing of contacts. "
                            "Carry over whole-body travel and facing where supported. Keep the original camera " + camera + ".")
        if wrap and re.match(rf"Where (?:(?:the|its) path|the {_SW_WRAP_EFFECT_EN}['’]s path)\b", sentence, re.IGNORECASE):
            # A nearer object may extend beyond the subject's projected contour.
            sentence = re.sub(
                r"(\bbehind the [\w’' -]+? or (?:any |other )?foreground geometry,[^.!?;\n]+?, )"
                r"revealing it again at the [\w’' -]+? projected contour once it is no longer occluded(?=\.$)",
                r"\1revealing it again as it clears the current occluder", sentence, flags=re.IGNORECASE)
        # Edit only explicit tautologies. Keep qualifiers and downstream consequences
        # (including unrestricted silhouette, occluders and the FX's response to light).
        if (retarget and re.match(r"The mask\b", sentence, re.IGNORECASE)
                and not re.search(r"use it (?:solely|only) to identify", authored)):
            sentence = re.sub(
                r"(\b(?:locates|identifies) [\w'’ -]{1,80} only); "
                r"use it (?:solely|only) to identify which (?:figure|subject|instance) is being replaced(?=[,.])",
                r"\1", sentence, flags=re.IGNORECASE,
            )
        if (re.match(r"(?:Maintain|Preserve|Keep)\b", sentence, re.IGNORECASE)
                and "unchanged from the original scene lighting" not in authored
                and "existing established lighting" not in authored
                and re.search(r"\bexisting (?:established )?lighting (?:setup|balance)\b", sentence, re.IGNORECASE)):
            sentence = re.sub(r", unchanged from the original scene lighting(?=\.$)", "", sentence, flags=re.IGNORECASE)
            sentence = sentence.replace("existing established lighting", "existing lighting")
        if ((retarget or wrap)
                and re.match(r"(?:Keep|Preserve|Maintain) .{0,70}\bexisting lighting setup(?: and balance)? unchanged (?:across|throughout)\b",
                     sentence, re.IGNORECASE)
                and not re.search(r"\b(?:except|until|unless|during|before|after|temporarily|only)\b", sentence, re.IGNORECASE)
                and "without introducing a new lighting setup" not in authored):
            sentence = re.sub(r", without introducing a new lighting setup(?=\.$)", "", sentence, flags=re.IGNORECASE)
        return sentence

    parts = re.split(r"((?<=[.!?])\s+)", output)
    parts[::2] = [correct(part) for part in parts[::2]]
    return "".join(parts)


def _run_native_with_literal_hmb_input(native_processor: Any, agent: Any, prompt: Any, *native_args: Any) -> Any:
    """Keep the exact verified request literal at the native Task boundary.

    Standard PromptTask renders every TextArtifact as Jinja, including text
    inside multimodal lists. The HMB envelope and reference labels are data,
    so only this request object bypasses that second interpretation. Other
    native inputs/templates keep the original processor, and the instance
    hook is restored when that native run finishes. A cancelled streaming UI
    may return before its native worker; the worker's own finish event retains
    protection through its final input/memory reads without delaying cancel.
    """

    task = None
    try:
        from griptape.artifacts import BaseArtifact, TextArtifact
        from griptape.events import EventListener, FinishStructureRunEvent, StartStructureRunEvent
        from griptape.tasks import PromptTask

        candidate = agent.tasks[0]
        if isinstance(candidate, PromptTask):
            original = candidate._process_task_input
            previous_instance_hook = candidate.__dict__.get("_process_task_input")

            def literal_input(value: Any) -> Any:
                if value is prompt:
                    return value if isinstance(value, BaseArtifact) else TextArtifact(value)
                return original(value)

            candidate._process_task_input = literal_input
            task = candidate
    except (ImportError, AttributeError, IndexError, TypeError):
        pass
    if task is None:
        return native_processor(agent, prompt, *native_args)
    run_started = False
    run_finished = False

    def restore_input() -> None:
        try:
            if task.__dict__.get("_process_task_input") is literal_input:
                if previous_instance_hook is None:
                    del task._process_task_input
                else:
                    task._process_task_input = previous_instance_hook
        except (AttributeError, TypeError):
            pass

    def observe_run(event: Any) -> Any:
        nonlocal run_started, run_finished
        if getattr(event, "structure_id", None) == agent.id:
            if isinstance(event, StartStructureRunEvent):
                run_started = True
            elif isinstance(event, FinishStructureRunEvent):
                run_finished = True
                restore_input()
                listener.__exit__(None, None, None)
        return event

    listener = EventListener(observe_run, event_types=[StartStructureRunEvent, FinishStructureRunEvent])
    listener.__enter__()
    try:
        return native_processor(agent, prompt, *native_args)
    finally:
        # EventBus uses context-local listener lists. Removing this listener
        # from the UI context leaves the native worker's copied context intact
        # until its matching finish event restores the hook after cancellation.
        listener.__exit__(None, None, None)
        if not run_started or run_finished:
            restore_input()


def _paired_machine_prompt(node: Any, prompt_value: Any) -> str:
    """Return the machine envelope paired with one visible ``PROMPT_OUT``.

    A verified live HMB Prompt source must provide an exact, hashed paired
    snapshot. Content markers are not provenance and never activate a fallback
    transport path.
    """

    visible_prompt = _prompt_transport_text(prompt_value)
    source_node = getattr(node, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
    if source_node is None:
        raise RuntimeError("HMB Prompt paired snapshot source is unavailable.")

    snapshot_getter = getattr(source_node, "_hmb_agent_prompt_snapshot", None)
    if not callable(snapshot_getter):
        raise RuntimeError("HMB Prompt paired snapshot is unavailable.")
    return _validated_paired_machine_prompt(visible_prompt, snapshot_getter(visible_prompt))


def _validated_paired_machine_prompt(visible_prompt: str, snapshot: Any) -> str:
    if (
        not isinstance(snapshot, dict)
        or set(snapshot) != _PAIRED_PROMPT_SNAPSHOT_KEYS
        or snapshot.get("schema") != _PAIRED_PROMPT_SNAPSHOT_SCHEMA
        or snapshot.get("version") != _PAIRED_PROMPT_SNAPSHOT_VERSION
        or not isinstance(snapshot.get("generation"), int)
        or isinstance(snapshot.get("generation"), bool)
        or snapshot.get("generation") < 1
    ):
        raise RuntimeError("HMB Prompt paired snapshot shape is invalid.")

    visible_sha256 = snapshot.get("visible_sha256")
    machine_sha256 = snapshot.get("machine_sha256")
    machine_prompt = snapshot.get("machine_prompt")
    if (
        not visible_prompt
        or not isinstance(visible_sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", visible_sha256) is None
        or not isinstance(machine_sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", machine_sha256) is None
        or not isinstance(machine_prompt, str)
        or not machine_prompt
    ):
        raise RuntimeError("HMB Prompt paired snapshot fields are invalid.")
    if not hmac.compare_digest(
        visible_sha256,
        _prompt_text_sha256(visible_prompt),
    ):
        raise RuntimeError("HMB Prompt visible snapshot identity is invalid.")
    if not hmac.compare_digest(
        machine_sha256,
        _prompt_text_sha256(machine_prompt),
    ):
        raise RuntimeError("HMB Prompt machine snapshot identity is invalid.")
    return machine_prompt


def _split_behavior_rules(value: str, expected_count: int = 4) -> list[str]:
    """Split one Behavior document into the exact native rule-list entries."""
    text = str(value or "").lstrip("\ufeff").strip()
    if not text:
        raise RuntimeError("HMB Behavior data is empty.")
    lines = text.splitlines()
    if lines and re.fullmatch(r"Behavior\s+\d+", lines[0].strip(), re.IGNORECASE):
        text = "\n".join(lines[1:]).strip()
    pattern = re.compile(r"(?m)^\s*(\d+)\.\s+([A-Z][A-Z0-9_]+)\s*$")
    matches = list(pattern.finditer(text))
    numbers = [int(match.group(1)) for match in matches]
    if len(matches) != expected_count or numbers != list(range(1, expected_count + 1)):
        raise RuntimeError(
            f"Each HMB Behavior must contain exactly {expected_count} numbered rules in order."
        )
    rules: list[str] = []
    for index, match in enumerate(matches):
        section_end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end():section_end].strip()
        rule = match.group(2) if not body else f"{match.group(2)}\n\n{body}"
        rules.append(rule.strip())
    return rules




def _mapping_contains_agent_state(value: Any) -> bool:
    """Return whether a directly supplied structure resembles native Agent state.

    This lightweight boundary does not inspect prose or decode serialized,
    encoded, compressed, split, or otherwise transformed text.
    """
    stack: list[tuple[Any, int]] = [(value, 0)]
    visited: set[int] = set()
    inspected = 0
    while stack:
        item, depth = stack.pop()
        inspected += 1
        if inspected > _SANITIZER_MAX_NODES or depth > _SANITIZER_MAX_DEPTH:
            return True
        if isinstance(item, dict):
            item_id = id(item)
            if item_id in visited:
                continue
            visited.add(item_id)
            try:
                normalized_items = [
                    (str(key or "").strip().casefold(), nested)
                    for key, nested in item.items()
                ]
            except Exception:
                return True
            keys = {key for key, _nested in normalized_items}
            if keys & _HMB_UNIQUE_RUNTIME_STATE_KEYS:
                return True
            if len(keys & _GENERIC_AGENT_STATE_KEYS) >= 2:
                return True
            if "agent" in keys:
                agent_value = next(
                    (nested for key, nested in normalized_items if key == "agent"),
                    None,
                )
                if isinstance(agent_value, (dict, list, tuple)):
                    return True
                if "griptapenodesagent" in str(agent_value or "").casefold():
                    return True
            stack.extend(
                (nested, depth + 1)
                for _key, nested in normalized_items
            )
            continue
        if isinstance(item, (list, tuple)):
            item_id = id(item)
            if item_id in visited:
                continue
            visited.add(item_id)
            stack.extend(
                (nested, depth + 1) for nested in item
            )
    return False


def _contains_public_output_state_leak(value: Any) -> bool:
    """Detect only directly supplied native Agent/runtime structures."""
    if isinstance(value, (dict, list, tuple)):
        return _mapping_contains_agent_state(value)
    return False


def _exact_policy_fragments(*documents: Any) -> tuple[str, ...]:
    """Return exact long server-policy strings for the no-exposure boundary.

    This is deliberately not a semantic, encoded, translated, or fuzzy output
    check.  It blocks only verbatim policy documents/rules and long verbatim
    policy lines that are present in memory for the current protected call.
    """

    fragments: set[str] = set()
    for document in documents:
        values = document if isinstance(document, (list, tuple)) else [document]
        for value in values:
            text = str(value or "").replace("\r\n", "\n").strip()
            if len(text) >= 32:
                fragments.add(text)
            for line in text.splitlines():
                exact_line = line.strip()
                if len(exact_line) >= 80:
                    fragments.add(exact_line)
    return tuple(sorted(fragments, key=len, reverse=True))


def _sw_policy_sentences(documents: tuple[str, ...]) -> frozenset[str]:
    """Collect long complete sentences verbatim from private policy text."""
    sentences = set()
    for document in documents:
        for line in document.splitlines():
            start = 0
            for end in re.finditer(r"""[.!?]["”’')\]]*(?=\s+["“‘'(\[]*[A-Z0-9]|$)""", line):
                sentence = line[start:end.end()].strip()
                start = end.end()
                if len(sentence) >= 72 and len(sentence.split()) >= 10:
                    sentences.add(sentence)
    return frozenset(sentences)


def _paired_screen_text_lines(machine_prompt: str) -> set[str]:
    """Read only explicitly preserved literal lines in the verified Prompt snapshot."""
    _, marker, user_data = machine_prompt.rpartition("\nUSER DESCRIPTION DATA (JSON):\n")
    if not marker:
        return set()
    try:
        data = json.loads(user_data)
    except (ValueError, RecursionError):
        return set()
    preserved = data.get("PRESERVED_TEXT") if isinstance(data, dict) else None
    return {line.strip() for line in preserved.splitlines()} if isinstance(preserved, str) else set()


def _has_paired_authored_direction(machine_prompt: str) -> bool:
    job, fields = _paired_prompt_directions(machine_prompt)

    def has_text(values):
        return any(isinstance(value, str) and value.strip() for value in values)

    if has_text((*fields.values(), job.get("sound_direction"), job.get("sound_prompt"))):
        return True
    for group, names in (
        ("images", ("custom_look_instruction", "custom_source_type")),
        ("videos", ("custom_source_type", "custom_control_role", "keep_out")),
        ("audios", ("prompt", "transcript")),
    ):
        rows = job.get(group)
        if isinstance(rows, list) and any(
            isinstance(row, dict) and has_text(row.get(name) for name in names) for row in rows
        ):
            return True
    audios = job.get("audios")
    if not isinstance(audios, list):
        return False
    for row in audios:
        if not isinstance(row, dict) or not isinstance(row.get("ranges"), list):
            continue
        for clip in row["ranges"]:
            if not isinstance(clip, dict):
                continue
            if has_text((clip.get("prompt"),)):
                return True
            timed = clip.get("timed_directions")
            if isinstance(timed, list) and has_text(timed):
                return True
    return False


def _contains_exact_policy_text(
    value: Any,
    fragments: tuple[str, ...],
) -> bool:
    """Detect direct verbatim policy disclosure in a bounded output object."""

    if not fragments:
        return False
    stack: list[tuple[Any, int]] = [(value, 0)]
    visited: set[int] = set()
    inspected = 0
    while stack:
        item, depth = stack.pop()
        inspected += 1
        if inspected > _SANITIZER_MAX_NODES or depth > _SANITIZER_MAX_DEPTH:
            return True
        if isinstance(item, str):
            candidate = item.replace("\r\n", "\n")
            if any(fragment in candidate for fragment in fragments):
                return True
            continue
        if isinstance(item, dict):
            item_id = id(item)
            if item_id in visited:
                continue
            visited.add(item_id)
            stack.extend((nested, depth + 1) for nested in item.values())
            continue
        if isinstance(item, (list, tuple)):
            item_id = id(item)
            if item_id in visited:
                continue
            visited.add(item_id)
            stack.extend((nested, depth + 1) for nested in item)
    return False


def _strip_sealed_state_from_agent_wrapper(value: Any) -> Any:
    """Remove private native state fields without inspecting policy text."""

    visited: set[int] = set()
    stack: list[tuple[Any, int]] = [(value, 0)]
    inspected = 0
    while stack:
        current, depth = stack.pop()
        inspected += 1
        if inspected > _SANITIZER_MAX_NODES or depth > _SANITIZER_MAX_DEPTH:
            raise RuntimeError("Agent state sanitization budget exceeded.")
        if isinstance(current, dict):
            current_id = id(current)
            if current_id in visited:
                continue
            visited.add(current_id)
            for key, nested in list(current.items()):
                normalized_key = str(key or "").strip().casefold()
                if normalized_key in _SEALED_POLICY_STATE_KEYS:
                    current[key] = (
                        []
                        if normalized_key == "rulesets"
                        else _PUBLIC_OUTPUT_BLOCKED
                    )
                else:
                    stack.append((nested, depth + 1))
        elif isinstance(current, (list, tuple)):
            current_id = id(current)
            if current_id in visited:
                continue
            visited.add(current_id)
            stack.extend((item, depth + 1) for item in current)
    return value


def _strip_runtime_scope_from_agent_wrapper(value: Any) -> Any:
    """Remove transient derived scope while retaining public Prompt memory."""

    visited: set[int] = set()
    budget = [0]

    def scrub(item: Any, depth: int) -> Any:
        budget[0] += 1
        if budget[0] > _SANITIZER_MAX_NODES or depth > _SANITIZER_MAX_DEPTH:
            return _PUBLIC_OUTPUT_BLOCKED
        if isinstance(item, str):
            if _RUNTIME_FX_SCOPE_HEADER not in item:
                return item
            return item.split(_RUNTIME_FX_SCOPE_HEADER, 1)[0].rstrip()
        if isinstance(item, list):
            item_id = id(item)
            if item_id in visited:
                return _PUBLIC_OUTPUT_BLOCKED
            visited.add(item_id)
            for index, nested in enumerate(list(item)):
                item[index] = scrub(nested, depth + 1)
            return item
        if isinstance(item, tuple):
            item_id = id(item)
            if item_id in visited:
                return _PUBLIC_OUTPUT_BLOCKED
            visited.add(item_id)
            return tuple(scrub(nested, depth + 1) for nested in item)
        if isinstance(item, dict):
            item_id = id(item)
            if item_id in visited:
                return _PUBLIC_OUTPUT_BLOCKED
            visited.add(item_id)
            for key, nested in list(item.items()):
                item[key] = scrub(nested, depth + 1)
            return item
        return item

    return scrub(value, 0)


class _AgentEdit:
    """One live editor's pending operations. A saved workflow never replays them."""

    def __init__(self):
        self.accepted_slot = "__hmb_only__"
        self.pending_slot = None
        self.last_bound_slot = ""
        self.running_result = None
        self.pending_action = None
        self.persist = self.layout = self.preview = False
        self.waiting_for_catalog = False

    def take_updates(self):
        updates = self.persist, self.layout, self.preview
        self.persist = self.layout = self.preview = False
        return updates


class _AgentPromptMirror:
    """Current live Prompt edge and its reversible, public presentation.

    The resolver clears and rechecks the live source at the execution boundary.
    Do not use the visible text as the private prompt or as an ownership proof.
    """

    def __init__(self):
        self.source = None
        self.has_manager = False
        self.active = self.hydrating = False
        self.visible = self.previous = ""


class HMBAgentLibrary(_BaseAgent):
    """Native Griptape Agent with temporary HMB Behavior 1 / Behavior 2 injection.

    Standalone text and direct Image/Video requests remain stock native Agent
    executions with no sealed-policy read or injection. When the prompt input is
    directly connected to the exact registered HMBPromptLibrary PROMPT_OUT, the
    full internal Behaviors are represented by exactly four native rules each
    for that one execution. Prompt-only, Prompt+Asset, Prompt+Picker, and
    Prompt+Asset+Picker are equally valid; the Agent neither identifies nor
    requires those upstream sources itself. The model, schema, output handling,
    and Agent wire format come from the native implementation pinned by HMB. Canonical
    HMB execution swaps in the exact authenticated Prompt bytes, lets the native
    Agent merge caller context, appends one private English-output contract to
    the final model-bound prompt, and appends the two sealed Behaviors; caller
    context, memory, rulesets, tools, schema, and native execution settings
    otherwise remain unchanged. Once the canonical HMB
    Prompt edge is present, a missing or
    invalid policy blocks execution and reports the configuration error instead
    of silently falling back to a stock native execution.
    """

    @cached_property
    def _hmb_edit(self):
        return _AgentEdit()

    @cached_property
    def _hmb_mirror(self):
        return _AgentPromptMirror()

    @property
    def _hmb_active_slot_key(self):
        # The native form still belongs to the old slot while the SDK is
        # replacing HMB_AGENT_UI. Publish the new key only after projecting
        # the form. Outside a switch the durable slot store is authoritative.
        pending = self._hmb_edit.pending_slot
        if pending is not None:
            return pending
        # An invalid replacement must not split the last accepted slot key
        # from the last accepted settings. Both are hydrated in one pass.
        return self._hmb_edit.accepted_slot

    @_hmb_active_slot_key.setter
    def _hmb_active_slot_key(self, key):
        self._hmb_edit.pending_slot = key

    @property
    def _hmb_execution_result(self):
        # The SDK clears outputs at run start. This non-settable property is
        # serialized and survives that clear as well as initial_setup replay.
        result = self._hmb_edit.running_result
        if not result:
            result = getattr(self, "parameter_values", {}).get(_AGENT_EXECUTION_RESULT_PARAMETER)
        return result if isinstance(result, dict) else {}

    @_hmb_execution_result.setter
    def _hmb_execution_result(self, result):
        # A transient execution facade can supply a run id without editing
        # the retained result. Dropping that override must not erase failure.
        self._hmb_edit.running_result = result or None

    def _project_execution_result(self, result):
        self.parameter_values[_AGENT_EXECUTION_RESULT_PARAMETER] = result
        self._hmb_edit.running_result = None
        self.parameter_output_values[_AGENT_EXECUTION_RESULT_PARAMETER] = copy.deepcopy(result)

    @property
    def _hmb_verified_prompt_source_node(self):
        return self._hmb_mirror.source

    @_hmb_verified_prompt_source_node.setter
    def _hmb_verified_prompt_source_node(self, value):
        self._hmb_mirror.source = value

    @property
    def _hmb_prompt_preview_active(self):
        return self._hmb_mirror.active

    @_hmb_prompt_preview_active.setter
    def _hmb_prompt_preview_active(self, value):
        self._hmb_mirror.active = value

    @property
    def _hmb_prompt_preview_value(self):
        return self._hmb_mirror.visible

    @_hmb_prompt_preview_value.setter
    def _hmb_prompt_preview_value(self, value):
        self._hmb_mirror.visible = value

    @property
    def _hmb_prompt_before_preview(self):
        return self._hmb_mirror.previous

    @_hmb_prompt_before_preview.setter
    def _hmb_prompt_before_preview(self, value):
        self._hmb_mirror.previous = value

    @property
    def _hmb_prompt_preview_hydration_pending(self):
        return self._hmb_mirror.hydrating

    @_hmb_prompt_preview_hydration_pending.setter
    def _hmb_prompt_preview_hydration_pending(self, value):
        self._hmb_mirror.hydrating = value

    def add_parameter(self, parameter):
        """Seed the new HMB model and normalize generated Behavior labels.

        Some Griptape restores reject spaces in dynamically generated ParameterList
        child names. This changes the internal key only and keeps the visible label.
        """
        # Set the creation default before native ModelAccessComponent checks
        # permissions. It can still pick a permitted fallback. Saved values and
        # per-Shot settings are restored later and never pass through this gate.
        if getattr(parameter, "name", "") == "model" and not getattr(self, "_hmb_model_identity_ready", True):
            from _hmb_native_agent.agents.agent import MODEL_CHOICES

            if _AGENT_DEFAULT_CLOUD_MODEL in MODEL_CHOICES:
                parameter.default_value = _AGENT_DEFAULT_CLOUD_MODEL
        try:
            original = getattr(parameter, "name", "")
            if isinstance(original, str) and original.startswith("Behavior "):
                ui = getattr(parameter, "ui_options", None) or {}
                if isinstance(ui, dict):
                    ui = dict(ui)
                    ui.setdefault("display_name", original)
                    parameter.ui_options = ui
                parameter.name = _safe_parameter_name(original)
        except Exception:
            pass
        return super().add_parameter(parameter)

    def __init__(self, **kwargs):
        if _BuiltinAgent is None:
            raise RuntimeError(
                "The bundled HMB Agent runtime could not be loaded. Check the installed HMB "
                "library and its Python dependencies."
            ) from _AGENT_RUNTIME_IMPORT_ERROR
        # Base Agent construction dispatches lifecycle callbacks through this
        # subclass. Initialize every field those callbacks can inspect before
        # calling ``super().__init__`` so the real Griptape host can instantiate
        # the node (the lightweight regression double does not expose this
        # ordering constraint).
        self._hmb_node_deleted = False
        self._hmb_edit = _AgentEdit()
        self._hmb_mirror = _AgentPromptMirror()
        self._hmb_lifecycle_generation = 1
        self._hmb_delete_parent_called = False
        self._hmb_rules_active = False
        self._hmb_policy = ""
        self._hmb_binding = ""
        self._hmb_policy_rules: list[str] = []
        self._hmb_binding_rules: list[str] = []
        self._hmb_ruleset_names: tuple[str, str] = ("", "")
        self._hmb_policy_identity: dict[str, str] = {}
        self._hmb_runtime_prompt = ""
        # The public prompt getter must never expose the private machine
        # envelope to host serialization/UI refreshes. It is readable only
        # while the native Agent generator is synchronously consuming inputs.
        self._hmb_native_prompt_read_active = False
        self._hmb_registered_prompt_source_node = None
        self._hmb_frozen_prompt_shot_source = None
        self._hmb_native_calls_this_process = 0
        self._hmb_native_inference_started = False
        self._hmb_native_run_completed = False
        self._hmb_run_hmb_source = False
        self._hmb_run_policy_applied = False
        self._hmb_policy_omitted = False
        self._hmb_run_policy_omitted = False
        self._hmb_run_project_identity: dict[str, str] = {}
        self._hmb_last_sanitizer_status = "clean"
        self._hmb_suppress_visible_publication = False
        self._hmb_capture_publications = False
        self._hmb_publication_buffer: dict[str, str] = {
            "output": "",
            "logs": "",
        }
        self._hmb_scheduler_step_failed = False
        self._hmb_native_failure_stage = ""
        self._hmb_native_failure_code = ""
        self._hmb_reference_observation: dict[str, Any] = {}
        self._hmb_reference_observation_run_id = ""
        self._hmb_shot_manager_mode = True
        self._hmb_shot_editor_expanded = True
        self._hmb_native_editor_elements = []
        self._hmb_native_editor_visibility = {}
        self._hmb_native_editor_collapsed = False
        self._hmb_row_syncing = False
        self._hmb_layout_syncing = False
        self._hmb_editor_update_depth = 0
        self._hmb_row_action_rejections = {}
        self._hmb_agent_migration_archives = {}
        self._hmb_shot_slots: dict[str, Any] = {}
        self._hmb_slot_switching = False
        self._hmb_shot_store_syncing = False
        self._hmb_shot_execution_locks: dict[str, Any] = {}
        self._hmb_shot_results: dict[str, Any] = {}
        self._hmb_verified_receipt_owner = ""
        self._hmb_verified_shot_inputs: dict[str, Any] = {}
        self._hmb_shot_request_records: dict[str, Any] = {}
        self._hmb_shot_result_lock = threading.RLock()
        self._hmb_shot_run_status = {}
        self._hmb_stage_revisions = {}
        self._hmb_completed_stage_revisions = {}
        self._hmb_generator_binding_tokens = {}
        self._hmb_stage_receivers = {}
        self._hmb_accepted_prompt_owner = None
        self._hmb_shot_workers = {}
        # Evict only the oldest ID. Clearing the whole history on overflow
        # lets a late duplicate reset or cancel act on a newer result or worker.
        self._hmb_shot_action_ids = deque(maxlen=256)
        self._hmb_shot_local_tasks = set()
        self._hmb_shot_context: dict[str, Any] = {}
        self._hmb_shot_catalog_snapshot: dict[str, Any] = {}
        self._hmb_manual_rebind: dict[str, Any] = {}
        self._hmb_manual_rebind_lock = threading.RLock()
        self._hmb_manual_rebind_hydration_pending = False
        # Instance-local execution authority.  Display widget writes and
        # same-flow route callbacks may interleave while several Agents run,
        # but they must not change the exact Shot being consumed by this run.
        self._hmb_execution_shot_binding: dict[str, Any] = {}
        self._hmb_shot_route_status: dict[str, Any] = {}
        self._hmb_shot_clear_syncing = False
        self._hmb_shot_catalog_syncing = False
        self._hmb_initial_shot_autoclaim_pending = False
        self._hmb_initial_shot_preferred_uuid = ""
        # The router-owned SHOT_PROMPT_IN remains the only authoritative HMB
        # execution input.  These fields only mirror its public, user-readable
        # document into the native Agent prompt editor while a Shot is active.
        self._hmb_prompt_preview_syncing = False
        self._hmb_model_identity_ready = False
        self._hmb_explicit_provider_change = False
        super().__init__(**kwargs)
        self._hmb_model_identity_ready = True
        # Give newly created nodes room for the compact header, five Shot rows
        # and the stock editor. The official SDK setter preserves saved sizes;
        # this is a creation default, never a resize/hydration correction.
        initial_size_setter = getattr(self, "set_initial_node_size", None)
        if callable(initial_size_setter):
            initial_size_setter(width=_AGENT_INITIAL_NODE_WIDTH, height=_AGENT_INITIAL_NODE_HEIGHT)
        self.category = "HMB_GP_Production"
        self.description = "HMBAgentLibrary"
        self._prepare_hmb_node_surface()
        try:
            from _hmb_shot_routing import schedule_post_registration_reconcile

            schedule_post_registration_reconcile(self)
        except Exception:
            pass

    def _prepare_hmb_node_surface(self) -> None:
        """Register or restore the idempotent node surface for this lifecycle."""

        # Saved workflows may restore stale native labels and custom-widget UI
        # options after construction. Every deserialize must therefore run the
        # idempotent surface normalizers again instead of being skipped by a
        # construction-only guard.
        for name in ("model_provider", "model"):
            self._hmb_preserve_native_model_value(name, self._native_parameter_value(name, None))
        self._ensure_hmb_shot_prompt_input()
        self._remove_legacy_hmb_elements()
        _configure_native_output_ports(self)
        _ensure_agent_state_warning(self)
        _ensure_hmb_policy_warning(self)
        _ensure_hmb_topology_warning(self)
        _ensure_agent_widget(self)
        _ensure_agent_output_language(self)
        self._ensure_hmb_execution_result()
        self._ensure_hmb_shot_store()
        self._ensure_agent_shot_rows()

    def _hmb_preserve_native_model_value(self, name, value):
        """Keep this node's authored tokens; do not expand supported models."""
        if not getattr(self, "_hmb_model_identity_ready", False) or name not in {"model", "model_provider"}:
            return
        access = getattr(self, "_model_access", None)
        migrations = getattr(access, "_deprecated_values", None)
        if isinstance(migrations, dict):
            # The native component owns a per-instance copy. Its converter and
            # refresh continue to run, but cannot retire an authored paid model
            # into another model. Preserved tokens are not model_choices.
            if any(key != target for key, target in migrations.items()):
                access._deprecated_values = {key: key for key in migrations}
            if name == "model" and isinstance(value, str) and value not in access.model_choices:
                access._deprecated_values.setdefault(value, value)
        if not isinstance(value, str):
            return
        parameter = _parameter_by_name(self, name)
        if parameter is None:
            return
        try:
            from griptape_nodes.traits.options import Options
        except ImportError:
            return
        for trait in parameter.find_elements_by_type(Options):
            if value not in trait.choices:
                trait.choices = [*trait.choices, value]

    def _update_option_choices(self, param, choices, default):
        if (getattr(self, "_hmb_model_identity_ready", False)
                and param in {"model", "model_provider"}
                and not (param == "model" and getattr(self, "_hmb_explicit_provider_change", False)
                         and not getattr(self, "_hmb_slot_switching", False))):
            current = self._native_parameter_value(param, None)
            if isinstance(current, str):
                self._hmb_preserve_native_model_value(param, current)
                choices = [*choices] if current in choices else [*choices, current]
                default = current
        return super()._update_option_choices(param, choices, default)

    def _resolve_model_config(self, model_input, provider_name):
        # Connected configs are parsed by native code, and connected Agent state
        # bypasses this method. Its own model remains the execution authority.
        access = getattr(self, "_model_access", None)
        if (isinstance(model_input, str) and provider_name == "griptape_cloud"
                and access is not None and model_input not in access.model_choices):
            raise _HMBModelSelectionRequired(
                f"Saved model {model_input!r} is unavailable for {provider_name!r}; "
                "select a supported model explicitly. No replacement model was invoked.")
        result = super()._resolve_model_config(model_input, provider_name)
        if isinstance(model_input, str) and getattr(result, "model", None) != model_input:
            raise _HMBModelSelectionRequired(
                f"Native model resolution would replace {model_input!r}; "
                "select a supported model explicitly. No replacement model was invoked.")
        return result

    def _hmb_assert_rebind_execution_ready(self):
        blocked = bool(getattr(self, "_hmb_manual_rebind", {}).get("required"))
        if not blocked:
            try:
                from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
                from _hmb_workflow_migration import flow_migration_blocked
                engine = GriptapeNodes.get_instance()
                if engine.node_manager.get_node_by_name(self.name) is self:
                    flow_name = engine.node_manager.get_node_parent_flow_by_name(self.name)
                    blocked = bool(flow_migration_blocked(engine, flow_name))
            except Exception:
                pass
        if blocked:
            raise RuntimeError("[HMB REBIND REQUIRED] 기존 샷 연결을 직접 확인한 뒤 다시 선택하세요. 원본 출력은 보존되어 있으며 새 렌더는 시작되지 않았습니다.")

    def _hmb_manual_rebind_authoring_digest(self):
        slot = self._hmb_native_slot_snapshot()
        return self._hmb_authoring_digest({"values": slot.get("values", {}), "children": slot.get("children", {})})

    def _hmb_publish_manual_rebind(self):
        raw = self._native_parameter_value(_AGENT_WIDGET_PARAMETER, {})
        selected = raw.get("shot", {}) if isinstance(raw, dict) else {}
        value = self._hmb_widget_value(selected, getattr(self, "_hmb_shot_catalog_snapshot", {}))
        self.set_parameter_value(_AGENT_WIDGET_PARAMETER, value)

    @hmb_binding_mutation
    def _hmb_prepare_manual_rebind(self, catalog, info):
        """Offer an explicit recovery choice after the migration backup exists."""
        if (getattr(self, "_hmb_node_deleted", False) or not isinstance(info, dict)
                or info.get("required") is not True
                or not re.fullmatch(r"[0-9a-f]{64}", str(info.get("expected_source_digest") or ""))):
            return False
        normalized = _agent_widget_shot_catalog(catalog)
        if not normalized or not normalized.get("shots") or getattr(self, "_hmb_shot_workers", {}):
            return False
        current = getattr(self, "_hmb_manual_rebind", {})
        if current.get("required") and current.get("expected_source_digest") == info["expected_source_digest"]:
            return True
        original = self._hmb_native_slot_snapshot()
        exported = self._hmb_export_agent_authoring_state()
        self._hmb_manual_rebind = {key: copy.deepcopy(info[key]) for key in (
            "required", "reason", "backup_path", "source_node_name", "publisher_node_name", "expected_source_digest") if key in info}
        self._hmb_manual_rebind.update(status="required", error="", request_id="",
            source_slot=copy.deepcopy(original), source_authoring_digest=self._hmb_manual_rebind_authoring_digest(),
            original_slots=copy.deepcopy(self._hmb_shot_slots), original_results=copy.deepcopy(self._hmb_shot_results),
            source_active_slot_key=str(exported.get("active_slot_key") or ""),
            source_subscription=copy.deepcopy(exported.get("active_subscription") or {}),
            original_request_records=[copy.deepcopy(ticket.get("record", {})) for ticket in self._hmb_shot_request_records.values()],
            original_legacy_widget=copy.deepcopy(getattr(self, "_hmb_legacy_saved_widget_value", None)))
        self._hmb_shot_catalog_snapshot = copy.deepcopy(normalized)
        self._hmb_persist_shot_store(emit_change=False)
        try:
            self._hmb_publish_manual_rebind()
        except Exception:
            # The durable source and root-issued recovery lease already exist.
            # A disconnected notification transport cannot revoke that lease.
            print("[HMB_PRODUCTION][WARN] Manual Agent rebind notice is awaiting editor refresh.")
        return True

    def _hmb_clear_manual_rebind(self, reason=""):
        previous = getattr(self, "_hmb_manual_rebind", {})
        self._hmb_manual_rebind = ({key: copy.deepcopy(previous[key]) for key in (
            "expected_source_digest", "source_node_name", "backup_path", "request_id") if key in previous}
            if previous.get("expected_source_digest") else {})
        if self._hmb_manual_rebind:
            self._hmb_manual_rebind.update(required=False, status="cleared", error="")
        self._hmb_persist_shot_store(emit_change=False)
        try:
            self._hmb_publish_manual_rebind()
        except Exception:
            print("[HMB_PRODUCTION][WARN] Cleared Agent rebind notice is awaiting editor refresh.")
        return True

    def _hmb_apply_manual_rebind(self, action):
        with self._hmb_manual_rebind_lock:
            self._hmb_manual_rebind_inflight = True
            try:
                return self._hmb_apply_manual_rebind_locked(action)
            finally:
                self._hmb_manual_rebind_inflight = False

    def _hmb_apply_manual_rebind_locked(self, action):
        """Copy authored inputs only after an exact human choice and two CAS gates."""
        manual = getattr(self, "_hmb_manual_rebind", {})
        request_id = str(action.get("request_id") or "")
        before = None
        try:
            if (manual.get("required") is not True or not re.fullmatch(r"[0-9a-f]{32}", request_id)
                    or action.get("expected_source_digest") != manual.get("expected_source_digest")):
                raise RuntimeError("재연결 요청이 오래되었습니다. 현재 안내에서 샷을 다시 선택하세요.")
            channel, shot_uuid = str(action.get("channel_uuid") or ""), str(action.get("shot_uuid") or "")
            catalog = getattr(self, "_hmb_shot_catalog_snapshot", {})
            matches = [row for row in catalog.get("shots", []) if row.get("shot_uuid") == shot_uuid]
            if channel != catalog.get("channel_uuid") or len(matches) != 1:
                raise RuntimeError("현재 ImageAsset에 있는 샷을 선택하세요.")
            from _hmb_workflow_migration import validate_manual_rebind, confirm_manual_rebind
            validated = validate_manual_rebind(self, manual["expected_source_digest"], channel_uuid=channel, shot_uuid=shot_uuid)
            if not isinstance(validated, dict) or validated.get("ok") is not True:
                raise RuntimeError("현재 워크플로의 재연결 승인을 확인할 수 없습니다.")
            if self._hmb_manual_rebind_authoring_digest() != manual.get("source_authoring_digest"):
                raise RuntimeError("원본 Agent 입력이 변경되었습니다. 저장 후 다시 열어 현재 입력을 먼저 보존하세요.")
            key = self._hmb_slot_key(channel, shot_uuid)
            target = self._hmb_shot_slots.get(key)
            neutral = self._hmb_shot_slots.get("__hmb_default_settings__")
            own_target = key == manual.get("source_active_slot_key") and isinstance(target, dict) and all(
                _hmb_native_values_equal(target.get(field, {}), manual["source_slot"].get(field, {}))
                for field in ("values", "children"))
            if target and not own_target and (not isinstance(neutral, dict) or not _hmb_native_values_equal(target, neutral)):
                raise RuntimeError("선택한 샷에는 이미 Agent 입력이 있습니다. 기존 값을 덮어쓰지 않았습니다.")
            if not own_target and (self._hmb_shot_results.get(key) or any(ticket.get("key") == key for ticket in self._hmb_shot_request_records.values())):
                raise RuntimeError("선택한 샷에는 기존 실행 기록이 있습니다. 다른 빈 샷을 선택하세요.")
            before = {"slots": copy.deepcopy(self._hmb_shot_slots), "results": copy.deepcopy(self._hmb_shot_results),
                "archives": copy.deepcopy(getattr(self, "_hmb_agent_migration_archives", {})),
                "values": copy.deepcopy(dict(self.parameter_values)), "outputs": copy.deepcopy(dict(self.parameter_output_values)),
                "manual": copy.deepcopy(manual), "active": self._hmb_active_slot_key,
                "tickets": dict(self._hmb_shot_request_records),
                "legacy": copy.deepcopy(getattr(self, "_hmb_legacy_saved_widget_value", None)),
                "loaded": bool(getattr(self, "_hmb_loaded_durable_shot_store", False)),
                "execution_result": copy.deepcopy(self._hmb_execution_result),
                "preview_active": bool(getattr(self, "_hmb_prompt_preview_active", False)),
                "prompt_before_preview": getattr(self, "_hmb_prompt_before_preview", "")}
            source = manual["source_slot"]
            slot = {"values": copy.deepcopy(source.get("values", {})), "children": copy.deepcopy(source.get("children", {})),
                    "outputs": {"output": "", "logs": "", "agent": None}, "result": {}}
            self._hmb_shot_slots[key] = slot
            archive_key = "manual-rebind:" + manual["expected_source_digest"]
            archives = copy.deepcopy(getattr(self, "_hmb_agent_migration_archives", {}))
            archives[archive_key] = {"source_node_name": manual.get("source_node_name", self.name),
                "source_digest": manual["expected_source_digest"], "native_slot": copy.deepcopy(source),
                "original_slots": copy.deepcopy(manual.get("original_slots", {})),
                "original_results": copy.deepcopy(manual.get("original_results", {})),
                "original_request_records": copy.deepcopy(manual.get("original_request_records", [])),
                "legacy_widget": copy.deepcopy(manual.get("original_legacy_widget")), "backup_path": manual.get("backup_path", "")}
            self._hmb_agent_migration_archives = archives
            self._hmb_manual_rebind = {**manual, "required": False, "status": "confirmed", "error": "",
                "request_id": request_id, "target_key": key}
            self._hmb_legacy_saved_widget_value = None
            self._hmb_loaded_durable_shot_store = True
            self._hmb_active_slot_key = key
            self._hmb_shot_results.pop(key, None)
            self._hmb_shot_request_records = {ticket_id: ticket for ticket_id, ticket in self._hmb_shot_request_records.items()
                if ticket.get("key") != key}
            row = matches[0]
            header = self._hmb_widget_value({"channel_uuid": channel, **row}, catalog)
            self.parameter_values[_AGENT_WIDGET_PARAMETER] = copy.deepcopy(header)
            for name in ("output", "logs"):
                self.parameter_values[name] = ""
                self.parameter_output_values[name] = ""
            self.parameter_output_values["agent"] = None
            self._project_execution_result({})
            self._hmb_prompt_preview_active = False
            self._hmb_prompt_before_preview = str(slot["values"].get("prompt") or "")
            # Commit all authoritative local state before the shared ledger.
            # Transport notifications cannot undo a recorded confirmation.
            self._hmb_persist_shot_store(emit_change=False)
            confirmed = confirm_manual_rebind(self, manual["expected_source_digest"])
            if not isinstance(confirmed, dict) or confirmed.get("ok") is not True:
                raise RuntimeError("워크플로 재연결 확인에 실패했습니다. 원본 입력을 그대로 유지했습니다.")
            self._hmb_manual_rebind_committing = True
            self._hmb_slot_switching = True
            try:
                for publish in (
                    lambda: super(HMBAgentLibrary, self).set_parameter_value("output", ""),
                    lambda: super(HMBAgentLibrary, self).set_parameter_value("logs", ""),
                    self._hmb_persist_shot_store,
                    # Force one canonical header ACK after the staged dictionary.
                    lambda: super(HMBAgentLibrary, self).set_parameter_value(_AGENT_WIDGET_PARAMETER, header),
                    self._hmb_layout_shot_editor,
                ):
                    try:
                        publish()
                    except Exception:
                        print("[HMB_PRODUCTION][WARN] Confirmed Agent rebind is awaiting editor refresh.")
            finally:
                self._hmb_slot_switching = False
                self._hmb_manual_rebind_committing = False
            return confirmed
        except Exception:
            if before is not None:
                self._hmb_shot_slots, self._hmb_shot_results = before["slots"], before["results"]
                self._hmb_shot_request_records = before["tickets"]
                self._hmb_agent_migration_archives = before["archives"]
                self.parameter_values.clear(); self.parameter_values.update(before["values"])
                self.parameter_output_values.clear(); self.parameter_output_values.update(before["outputs"])
                self._hmb_manual_rebind = before["manual"]
                self._hmb_active_slot_key = before["active"]
                self._hmb_legacy_saved_widget_value = before["legacy"]
                self._hmb_loaded_durable_shot_store = before["loaded"]
                self._hmb_execution_result = before["execution_result"]
                self._hmb_prompt_preview_active = before["preview_active"]
                self._hmb_prompt_before_preview = before["prompt_before_preview"]
            if getattr(self, "_hmb_manual_rebind", {}).get("required"):
                self._hmb_manual_rebind.update(status="rejected", request_id=request_id,
                    error="재연결하지 않았습니다. 원본 입력 변경 여부와 빈 샷을 확인하세요.")
                self._hmb_persist_shot_store(emit_change=False)
                try:
                    self._hmb_publish_manual_rebind()
                except Exception:
                    print("[HMB_PRODUCTION][WARN] Rejected Agent rebind notice is awaiting editor refresh.")
            raise

    def _hmb_widget_value(self, shot=None, shot_catalog=None, execution_phase="", shot_manager=None):
        value = _agent_widget_value(shot, shot_catalog, execution_phase,
                                   getattr(self, "_hmb_shot_manager_mode", False) if shot_manager is None else shot_manager)
        value["execution_mode"] = "only" if getattr(self, "_hmb_explicit_only", False) else "shot"
        stage = str(getattr(self, "_hmb_execution_stage", ""))
        selected = shot if isinstance(shot, dict) else {}
        worker = getattr(self, "_hmb_shot_workers", {}).get(self._hmb_slot_key(selected.get("channel_uuid"), selected.get("shot_uuid")))
        if worker is not None:
            stage = str(getattr(worker, "_hmb_execution_stage", stage))
            if stage in _HMB_EXECUTION_STAGES and stage != "complete":
                execution_phase = "running"
                value["execution_phase"] = execution_phase
            elif stage == "complete":
                execution_phase = ""
                value["execution_phase"] = ""
        if execution_phase and stage in _HMB_EXECUTION_STAGES:
            value["execution_stage"] = stage
            timer = getattr(worker, "_hmb_timing_snapshot", None)
            value["execution_elapsed_seconds"] = (timer() if callable(timer) else self._hmb_timing_snapshot()).get("total_seconds", 0.0)
        value["shot_states"] = {
            key.split("\x1f", 1)[-1]: str(status)
            for key, status in getattr(self, "_hmb_shot_run_status", {}).items()
            if status in {"preparing", "running", "succeeded", "failed", "cancelled"}
        }
        manual = getattr(self, "_hmb_manual_rebind", {})
        if isinstance(manual, dict) and manual:
            value["manual_rebind"] = {key: copy.deepcopy(manual[key]) for key in (
                "required", "reason", "backup_path", "source_node_name", "publisher_node_name",
                "expected_source_digest", "status", "request_id", "error") if key in manual}
        return value

    def _hmb_shot_edit_locks_changed(self):
        # Row publication updates the shared native settings editor's lock
        # without changing its selected Shot, inputs, output or native badge.
        self._hmb_request_editor_layout()

    @hmb_binding_mutation
    def _hmb_reset_selected_shot(self, *, target=None) -> bool:
        """Rearm the addressed row without opening it or changing the mounted editor."""
        from _hmb_shot_routing import assert_shot_editable

        if not self._hmb_lifecycle_is_live():
            raise ValueError("삭제된 Agent는 초기화할 수 없습니다.")
        if not self._hmb_shot_manager_enabled():
            return False
        try:
            self._hmb_assert_rebind_execution_ready()
        except RuntimeError as exc:
            raise ValueError(str(exc)) from exc
        selected = self._hmb_shot_channel_subscription()
        channel = selected.get("channel_uuid")
        mounted = self._hmb_slot_key(channel, selected.get("shot_uuid"))
        shot = selected.get("shot_uuid") if target is None else target["shot_uuid"]
        key = self._hmb_slot_key(channel, shot)
        catalog = getattr(self, "_hmb_shot_catalog_snapshot", {})
        matches = [row for row in catalog.get("shots", []) if isinstance(row, dict) and row.get("shot_uuid") == shot]
        if (not selected.get("enabled") or not channel or not shot or catalog.get("channel_uuid") != channel
                or len(matches) != 1 or (target is not None and matches[0] != target)
                or not any(row.get("shot_uuid") == selected.get("shot_uuid")
                           and row.get("number") == selected.get("shot_number") for row in catalog["shots"])
                or getattr(self, "lock", False) or getattr(self, "is_frozen", False)
                or self._hmb_active_slot_key != mounted or getattr(self, "_hmb_execution_shot_binding", None)
                or self._hmb_edit.pending_slot is not None or self._hmb_edit.waiting_for_catalog
                or self._hmb_edit.pending_action is not None or getattr(self, "_hmb_slot_switching", False)
                or getattr(self, "_hmb_shot_catalog_syncing", False) or getattr(self, "_hmb_shot_store_syncing", False)
                or getattr(self, "_hmb_editor_update_depth", 0) or getattr(self, "_hmb_manual_rebind_hydration_pending", False)):
            raise ValueError("Agent의 샷 선택을 확인한 뒤 다시 초기화하세요.")
        busy = "이 샷의 작업이 끝난 뒤 초기화하세요."
        gate = self._hmb_shot_execution_locks.setdefault(key, threading.Lock())
        if not gate.acquire(blocking=False):
            raise ValueError(busy)
        try:
            assert_shot_editable(self, channel, shot)
            with self._hmb_shot_result_lock:
                if (not self._hmb_lifecycle_is_live() or self._hmb_active_slot_key != mounted
                        or self._hmb_shot_catalog_snapshot != catalog
                        or self._hmb_shot_channel_subscription() != selected):
                    raise ValueError("Agent의 샷 선택을 확인한 뒤 다시 초기화하세요.")
                if (key in self._hmb_shot_workers or self._hmb_shot_run_status.get(key) in {"preparing", "running"}
                        or any(ticket["key"] == key for ticket in self._hmb_shot_request_records.values())):
                    raise ValueError(busy)
                # A saved proof requires its exact result. Remove that result only
                # from the addressed row, leaving old saves and their proofs intact.
                outputs = {"output": "", "logs": "", "agent": {}}
                slot = self._hmb_shot_slots.get(key)
                record = self._hmb_shot_results.pop(key, None)
                if slot is not None:
                    cleared = {**slot, "result": {}, "outputs": outputs}
                    cleared.pop("publication_warnings", None)
                    self._hmb_shot_slots[key] = cleared
                if slot is not None or record is not None:
                    try:
                        self._hmb_persist_shot_store(emit_change=False, preserve_warnings=True)
                    except BaseException:
                        if slot is not None:
                            self._hmb_shot_slots[key] = slot
                        if record is not None:
                            self._hmb_shot_results[key] = record
                        raise
                self._hmb_verified_shot_inputs.pop(key, None)
                self._hmb_shot_run_status.pop(key, None)
                self._hmb_stage_revisions[key] = self._hmb_stage_revisions.get(key, 0) + 1
                self._hmb_completed_stage_revisions.pop(key, None)
                self._hmb_stage_receivers.pop(key, None)
            if key == mounted:
                self._hmb_project_shot_outputs(key, outputs, {})
            self._hmb_notify_shot_preview(channel_uuid=channel, shot_uuid=shot)
            if target is None:
                self._hmb_restore_current_ui()
            return True
        finally:
            gate.release()

    def _hmb_invalidate_shot_stage(self, channel_uuid, shot_uuid):
        key = self._hmb_slot_key(channel_uuid, shot_uuid)
        revisions = getattr(self, "_hmb_stage_revisions", {})
        if key in revisions:
            with self._hmb_shot_result_lock:
                revisions[key] += 1
                getattr(self, "_hmb_stage_receivers", {}).pop(key, None)
                was_acknowledged = self._hmb_completed_stage_revisions.pop(key, None) is not None
            if was_acknowledged:
                self._hmb_request_editor_layout()

    @staticmethod
    def _hmb_slot_key(channel_uuid="", shot_uuid=""):
        return f"{channel_uuid}\x1f{shot_uuid}" if channel_uuid and shot_uuid else "__hmb_only__"

    def _hmb_assert_shots_retirable(self, channel_uuid, shot_uuids):
        keys = {self._hmb_slot_key(channel_uuid, uid) for uid in shot_uuids}
        with self._hmb_shot_result_lock:
            if (any(key in self._hmb_shot_workers or self._hmb_shot_run_status.get(key) in {"preparing", "running"}
                    or key in self._hmb_shot_execution_locks and self._hmb_shot_execution_locks[key].locked()
                    for key in keys)
                    or any(ticket["key"] in keys for ticket in self._hmb_shot_request_records.values())):
                raise ValueError("Agent가 샷을 처리 중입니다. 작업이 끝난 뒤 샷을 변경하세요.")

    def _hmb_retire_shots(self, channel_uuid, shot_uuids):
        """Archive native results without leaving a callable slot for a deleted Shot."""
        keys = {self._hmb_slot_key(channel_uuid, uid) for uid in shot_uuids}
        with self._hmb_shot_result_lock:
            changed = False
            if self._hmb_edit.last_bound_slot in keys:
                self._hmb_edit.last_bound_slot = ""
                changed = True
            for key in keys:
                if key in self._hmb_shot_slots or key in self._hmb_shot_results:
                    self._hmb_agent_migration_archives["retired:" + key] = {
                        "native_slot": self._hmb_shot_slots.pop(key, {}),
                        "result": self._hmb_shot_results.pop(key, {}),
                    }
                    changed = True
                for cache in (self._hmb_shot_run_status, self._hmb_verified_shot_inputs, self._hmb_stage_revisions,
                              self._hmb_completed_stage_revisions, self._hmb_stage_receivers):
                    cache.pop(key, None)
        if changed:
            self._hmb_persist_shot_store(emit_change=False, preserve_warnings=True)

    def _hmb_binding_page(self, catalog):
        """Resolve a dormant page by identity against the current catalog only."""
        channel = catalog.get("channel_uuid")
        rows = catalog.get("shots") or []
        if not channel or not rows:
            return {}
        last = self._hmb_edit.last_bound_slot
        row = next((item for item in rows if self._hmb_slot_key(channel, item["shot_uuid"]) == last), rows[0])
        return {"channel_uuid": channel, "shot_uuid": row["shot_uuid"],
                "number": row["number"], "name": row["name"]}

    def _ensure_hmb_shot_store(self):
        if not _parameter_exists(self, _AGENT_SHOT_STORE_PARAMETER):
            self.add_parameter(Parameter(
                name=_AGENT_SHOT_STORE_PARAMETER, type="dict", default_value={},
                allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_property=True,
                hide_label=True, ui_options={"hide": True, "hide_property": True, "hide_handles": True},
            ))
        self._hmb_restore_shot_store()

    def _hmb_restore_shot_store(self):
        if getattr(self, "_hmb_shot_store_syncing", False):
            return
        raw = self._native_parameter_value(_AGENT_SHOT_STORE_PARAMETER, {})
        if not isinstance(raw, dict) or raw.get("schema") != _AGENT_SHOT_STORE_SCHEMA or raw.get("version") != 1:
            return
        slots = raw.get("slots")
        if not isinstance(slots, dict):
            return
        self._hmb_shot_slots = copy.deepcopy(slots)
        self._hmb_shot_manager_mode = True
        # Legacy stores persisted an all-closed accordion. Restoring settings
        # and results must never close the selected page a second time.
        self._hmb_agent_migration_archives = copy.deepcopy(raw.get("migration_archives") or {})
        self._hmb_edit.accepted_slot = str(raw.get("active") or "__hmb_only__")
        self._hmb_edit.pending_slot = None
        last = raw.get("last_bound_slot")
        self._hmb_edit.last_bound_slot = last if isinstance(last, str) and last in slots and last.count("\x1f") == 1 else ""
        self._hmb_shot_results = copy.deepcopy(raw.get("results") or {})
        owner = raw.get("verified_receipt_owner")
        self._hmb_verified_receipt_owner = owner if isinstance(owner, str) and re.fullmatch(r"[0-9a-f]{32}", owner) else ""
        self._hmb_manual_rebind = copy.deepcopy(raw.get("manual_rebind") or {})
        self._hmb_manual_rebind_hydration_pending = False

    @contextmanager
    def _hmb_editor_update(self, *, page_only=False):
        """Commit one native selection, durable snapshot and canonical row ACK."""
        self._hmb_editor_update_depth = getattr(self, "_hmb_editor_update_depth", 0) + 1
        if page_only:
            self._hmb_editor_page_only_depth = getattr(self, "_hmb_editor_page_only_depth", 0) + 1
        try:
            yield
        finally:
            self._hmb_editor_update_depth -= 1
            try:
                if not self._hmb_editor_update_depth:
                    store, layout, preview = self._hmb_edit.take_updates()
                    if store:
                        if getattr(self, "_hmb_editor_page_only_depth", 0):
                            # This hidden, backend-owned document is still
                            # durable and serialized by Save. The canonical
                            # native fields/header/row ACK already update the
                            # editor; sending all five large stored results on
                            # every page change only triggers another UI pass.
                            self._hmb_persist_shot_store(emit_change=False)
                        else:
                            self._hmb_persist_shot_store()
                    if layout:
                        self._hmb_layout_shot_editor()
                    if preview:
                        self._hmb_notify_shot_preview()
            finally:
                if page_only:
                    self._hmb_editor_page_only_depth -= 1

    def _hmb_request_shot_store_persist(self):
        if getattr(self, "_hmb_editor_update_depth", 0):
            self._hmb_edit.persist = True
        else:
            self._hmb_persist_shot_store()

    def _hmb_request_editor_layout(self):
        if getattr(self, "_hmb_editor_update_depth", 0):
            self._hmb_edit.layout = True
        else:
            self._hmb_layout_shot_editor()

    def _hmb_persist_shot_store(self, *, emit_change=True, preserve_warnings=False):
        if getattr(self, "_hmb_shot_store_syncing", False) or getattr(self, "_hmb_node_deleted", False):
            return
        if getattr(self, "_hmb_editor_update_depth", 0):
            self._hmb_edit.persist = True
            return
        self._hmb_shot_store_syncing = True
        # A later ordinary edit/save may retry an earlier native store event.
        # Clear only the resolved store warning in the document being saved;
        # retain it if this attempt fails as well.
        store_warnings = []
        try:
            for slot in (() if preserve_warnings else self._hmb_shot_slots.values()):
                warnings = slot.get("publication_warnings") if isinstance(slot, dict) else None
                if isinstance(warnings, dict) and "store" in warnings:
                    store_warnings.append((warnings, warnings.pop("store")))
            value = {"schema": _AGENT_SHOT_STORE_SCHEMA, "version": 1,
                     "manager": True,
                     "editor_expanded": True,
                     "migration_archives": getattr(self, "_hmb_agent_migration_archives", {}),
                     "active": self._hmb_active_slot_key,
                     "slots": self._hmb_shot_slots,
                     "results": self._hmb_shot_results}
            if value["active"] == "__hmb_only__" and self._hmb_edit.last_bound_slot in self._hmb_shot_slots:
                value["last_bound_slot"] = self._hmb_edit.last_bound_slot
            if getattr(self, "_hmb_verified_receipt_owner", ""):
                value["verified_receipt_owner"] = self._hmb_verified_receipt_owner
            if getattr(self, "_hmb_manual_rebind", None):
                value["manual_rebind"] = self._hmb_manual_rebind
            current = self._native_parameter_value(_AGENT_SHOT_STORE_PARAMETER, {})
            if not _hmb_native_values_equal(current, value):
                # Copy only the final changed document. Native setters and
                # preview refreshes can request persistence during one switch.
                super().set_parameter_value(_AGENT_SHOT_STORE_PARAMETER, copy.deepcopy(value),
                    **({} if emit_change else {"emit_change": False}))
            # A nested setter may already have opened another slot. A failed
            # store keeps the pending key for the next ordinary save.
            stored = self.parameter_values.get(_AGENT_SHOT_STORE_PARAMETER)
            if isinstance(stored, dict) and stored.get("active") == value["active"]:
                self._hmb_edit.accepted_slot = value["active"]
            if self._hmb_edit.accepted_slot == self._hmb_edit.pending_slot:
                self._hmb_edit.pending_slot = None
        except BaseException:
            for warnings, previous in store_warnings:
                warnings["store"] = previous
            raise
        finally:
            self._hmb_shot_store_syncing = False

    def _hmb_slot_list_children(self, name):
        parameter = _parameter_by_name(self, name)
        children = list(getattr(parameter, "children", []) or [])
        slots = getattr(self, "_hmb_shot_slots", {})
        known = set().union(*(set(slot.get("children", {})) for slot in slots.values() if isinstance(slot, dict))) if slots else set()
        active = slots.get(getattr(self, "_hmb_active_slot_key", "__hmb_only__"), {})
        active_names = set(active.get("children", {}))
        return [child for child in children if str(getattr(child, "name", "")) in active_names or str(getattr(child, "name", "")) not in known]

    def _hmb_slot_native_list_value(self, name):
        parameter = _parameter_by_name(self, name)
        connected = getattr(self, "_has_connected_whole_list_value", None)
        if parameter is not None and callable(connected) and connected(parameter):
            getter = getattr(super(), "get_parameter_list_value", None)
            return getter(name) if callable(getter) else []
        children = self._hmb_slot_list_children(name)
        all_children = list(getattr(parameter, "children", []) or [])
        if all_children:
            values = []
            for child in children:
                value = self._native_parameter_value(str(child.name), None)
                values.extend(value if isinstance(value, (list, tuple)) else [] if value is None else [value])
            return values
        getter = getattr(super(), "get_parameter_list_value", None)
        return getter(name) if callable(getter) else []

    def _hmb_native_slot_snapshot(self):
        values = {}
        for key in _AGENT_NATIVE_SETTING_KEYS:
            values[key] = copy.deepcopy(self._native_parameter_value(key, None))
        for key in ("tools", "rulesets"):
            values[key] = copy.deepcopy(self._hmb_slot_native_list_value(key))
        children = {}
        for key in ("tools", "rulesets"):
            parameter = _parameter_by_name(self, key)
            for child in self._hmb_slot_list_children(key):
                name = str(getattr(child, "name", "") or "")
                if name:
                    children[name] = copy.deepcopy(self._native_parameter_value(name, None))
        outputs = copy.deepcopy({key: getattr(self, "parameter_output_values", {}).get(key,
                    self._native_parameter_value(key, "")) for key in ("output", "logs", "agent")})
        return {"values": values, "children": children, "outputs": outputs,
                "result": copy.deepcopy(self._hmb_execution_result_snapshot())}

    def _hmb_capture_active_slot(self):
        if (getattr(self, "_hmb_slot_switching", False) or getattr(self, "_hmb_node_deleted", False)
                or getattr(self, "_hmb_manual_rebind", {}).get("required")
                or not _parameter_exists(self, _AGENT_SHOT_STORE_PARAMETER)):
            return
        key = self._hmb_active_slot_key
        snapshot = self._hmb_native_slot_snapshot()
        if key == "__hmb_only__" and snapshot["result"].get("message") == _HMB_AGENT_SHOT_REQUIRED_MESSAGE:
            previous = self._hmb_shot_slots.get(key, {})
            # Waiting is transient; retain the previously saved result.
            snapshot["outputs"] = copy.deepcopy(previous.get("outputs", {}))
            snapshot["result"] = copy.deepcopy(previous.get("result", {}))
        self._hmb_shot_slots[key] = snapshot
        self._hmb_request_shot_store_persist()

    def _hmb_switch_native_slot(self, channel_uuid="", shot_uuid=""):
        if getattr(self, "_hmb_manual_rebind", {}).get("required"):
            return
        with self._hmb_editor_update():
            self._hmb_restore_native_slot(channel_uuid, shot_uuid)

    def _hmb_default_native_slot(self):
        """Use the same neutral initial settings for unopened and viewed Shots.

        Older workflow stores may not have the manager template yet. Native
        conversation/memory and list children belong to their authored Shot,
        so the visible editor can supply common model settings only.
        """
        template = self._hmb_shot_slots.get("__hmb_default_settings__")
        if not isinstance(template, dict):
            captured = self._hmb_shot_slots.get(self._hmb_active_slot_key)
            template = copy.deepcopy(captured) if isinstance(captured, dict) else self._hmb_native_slot_snapshot()
            template.setdefault("values", {}).update(prompt="", agent=None, agent_memory={}, tools=[], rulesets=[])
            template["values"].pop(_AGENT_OUTPUT_LANGUAGE, None)
            template["children"] = {}
            template["outputs"] = {"output": "", "logs": "", "agent": None}
            template["result"] = {}
            self._hmb_shot_slots["__hmb_default_settings__"] = copy.deepcopy(template)
        return copy.deepcopy(template)

    def _hmb_restore_native_slot(self, channel_uuid="", shot_uuid=""):
        target = self._hmb_slot_key(channel_uuid, shot_uuid)
        if not _parameter_exists(self, _AGENT_SHOT_STORE_PARAMETER):
            self._hmb_active_slot_key = target
            return
        if target == getattr(self, "_hmb_active_slot_key", "__hmb_only__") or getattr(self, "_hmb_slot_switching", False):
            return
        self._hmb_capture_active_slot()
        template = self._hmb_default_native_slot()
        slot = copy.deepcopy(self._hmb_shot_slots.get(target, template))
        self._hmb_slot_switching = True
        try:
            for key in _AGENT_NATIVE_SETTING_KEYS:
                # Read after the preceding setter: a real provider change can
                # replace model defaults which the desired Shot must restore.
                values = slot.get("values", {})
                if key not in values and key != _AGENT_OUTPUT_LANGUAGE:
                    continue
                value = _agent_output_language(values.get(key)) if key == _AGENT_OUTPUT_LANGUAGE else values[key]
                current = self._native_parameter_value(key, None)
                if key == _AGENT_OUTPUT_LANGUAGE:
                    current = _agent_output_language(current)
                if not _hmb_native_values_equal(current, value):
                    self._hmb_preserve_native_model_value(key, value)
                    super().set_parameter_value(key, copy.deepcopy(value))
            for key in ("tools", "rulesets"):
                parameter = _parameter_by_name(self, key)
                desired = slot.get("values", {}).get(key, [])
                # Native list children carry wire identities shared by the
                # retained editor. A page change selects those children below;
                # replacing the list would delete other Shots' connections.
                if list(getattr(parameter, "children", []) or []):
                    continue
                if parameter is not None and not _hmb_native_values_equal(self._hmb_slot_native_list_value(key), desired):
                    setter = getattr(self, "set_parameter_list_value", None)
                    if callable(setter):
                        setter(key, copy.deepcopy(desired))
                    else:
                        super().set_parameter_value(key, copy.deepcopy(desired))
            for parent_name in ("tools", "rulesets"):
                parameter = _parameter_by_name(self, parent_name)
                for child in list(getattr(parameter, "children", []) or []):
                    active_child = str(getattr(child, "name", "")) in slot.get("children", {})
                    try:
                        if bool(getattr(child, "hide", False)) == active_child:
                            child.hide = not active_child
                        if bool(getattr(child, "hide_property", False)) == active_child:
                            child.hide_property = not active_child
                    except Exception:
                        pass
            for key, value in slot.get("children", {}).items():
                if _parameter_exists(self, key) and not _hmb_native_values_equal(self._native_parameter_value(key, None), value):
                    super().set_parameter_value(key, copy.deepcopy(value))
            for key, value in slot.get("outputs", {}).items():
                if key != "agent" and not _hmb_native_values_equal(self._native_parameter_value(key, None), value):
                    super().set_parameter_value(key, copy.deepcopy(value))
                self.parameter_output_values[key] = copy.deepcopy(value)
            self._project_execution_result(copy.deepcopy(slot.get("result") or {}))
            if target == "__hmb_only__":
                self._hmb_edit.last_bound_slot = self._hmb_active_slot_key
            self._hmb_active_slot_key = target
            self._hmb_prompt_preview_active = False
            self._hmb_prompt_preview_value = ""
            self._hmb_prompt_before_preview = str(slot.get("values", {}).get("prompt") or "")
            self._refresh_hmb_execution_result_messages()
        finally:
            self._hmb_slot_switching = False
        self._hmb_request_shot_store_persist()
        # Changing the open native page does not change any Shot's result.
        # Completion/failure and source updates publish exact Shot projections
        # separately. A page switch must not re-query every Generator preview.

    def _hmb_shot_manager_enabled(self):
        return not self._hmb_native_only_enabled() and bool(getattr(self, "_hmb_shot_manager_mode", False))

    def _hmb_native_only_enabled(self):
        return getattr(self, "_hmb_explicit_only", False) is True

    def _hmb_uses_native_execution(self):
        from _hmb_connection_management import is_detached, uses_native_controls

        if self._hmb_native_only_enabled() or is_detached(self):
            return True
        if not uses_native_controls(self):
            return False
        # Shot identity and the selected output language belong to the node.
        # Keep unresolved saved bindings on the managed validation path.
        return not (self._hmb_shot_channel_subscription().get("enabled")
                    or getattr(self, "_hmb_manual_rebind", {}).get("required")
                    or getattr(self, "_hmb_active_slot_key", "__hmb_only__") != "__hmb_only__")

    def _hmb_shot_manager_paused_for(self, *, channel_uuid, shot_uuid):
        return bool(getattr(self, "_hmb_manual_rebind", {}).get("required"))

    def _hmb_agent_shot_subscriptions(self):
        if not self._hmb_shot_manager_enabled():
            value = self._hmb_shot_channel_subscription()
            return [value] if value.get("enabled") else []
        catalog = getattr(self, "_hmb_shot_catalog_snapshot", {})
        channel = str(catalog.get("channel_uuid") or "")
        return [{"schema": "hmb-shot-channel-subscription", "version": 1,
                 "participant_kind": "agent", "enabled": True,
                 "channel_uuid": channel, "shot_uuid": item["shot_uuid"],
                 "shot_number": item["number"], "shot_name": item["name"]}
                for item in catalog.get("shots", [])] if channel else []

    def _hmb_manager_prompt_owner(self, *, channel_uuid, shot_uuid):
        from _hmb_shot_routing import resolve_shot_prompt_owner
        candidate = resolve_shot_prompt_owner(self, channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        if not _is_direct_hmb_prompt_library_connection(self):
            raise RuntimeError("Connect the registered HMB Prompt manager before running this Shot.")
        if getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None) is not candidate:
            raise RuntimeError("The exact Shot Prompt owner does not match the managed input.")
        return candidate

    def _hmb_sound_snapshot_for(self, *, channel_uuid="", shot_uuid=""):
        """Read sound only through the exact retained Prompt owner, never UI JSON."""
        if self._hmb_shot_manager_enabled():
            owner = self._hmb_manager_prompt_owner(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
            return owner._hmb_sound_snapshot_for(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        if not _is_direct_hmb_prompt_library_connection(self):
            return {}
        source = getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
        subscription = self._hmb_shot_channel_subscription()
        if subscription.get("channel_uuid", "") != channel_uuid or subscription.get("shot_uuid", "") != shot_uuid:
            raise RuntimeError("Agent sound source belongs to another Shot.")
        getter = getattr(source, "_hmb_sound_snapshot_for", None)
        if callable(getter):
            return copy.deepcopy(getter(channel_uuid=channel_uuid, shot_uuid=shot_uuid))
        return {}

    def _hmb_reference_analysis_owner(self, *, channel_uuid, shot_uuid):
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        if self._hmb_shot_manager_enabled():
            return self._hmb_manager_prompt_owner(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        if _is_direct_hmb_prompt_library_connection(self):
            subscription = self._hmb_shot_channel_subscription()
            if (subscription.get("channel_uuid"), subscription.get("shot_uuid")) == (channel_uuid, shot_uuid):
                return getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
        return None

    def _hmb_refresh_analysis_model(self):
        from _hmb_analysis_delivery import schedule_analysis_refresh

        schedule_analysis_refresh(self)

    def _hmb_reference_analysis_for(self, *, channel_uuid, shot_uuid, destination):
        """Read analysis only through the registered Prompt owner of this Shot."""
        from _hmb_analysis_delivery import analysis_delivery_context

        owner = self._hmb_reference_analysis_owner(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        return analysis_delivery_context(owner, channel_uuid=channel_uuid, shot_uuid=shot_uuid,
                                         destination=destination)

    def _hmb_reference_analysis_original_for(self, *, channel_uuid, shot_uuid):
        """Read the opted-in original only through the same verified Prompt owner."""
        from _hmb_analysis_delivery import analysis_original_for_agent

        owner = self._hmb_reference_analysis_owner(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        return analysis_original_for_agent(owner, channel_uuid=channel_uuid, shot_uuid=shot_uuid)

    def _hmb_reference_analysis_originals_for(self, *, channel_uuid, shot_uuid):
        """Expose all opted originals to the exact same-Shot Generator caller."""
        from _hmb_analysis_delivery import analysis_originals

        owner = self._hmb_reference_analysis_owner(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        return analysis_originals(owner, channel_uuid=channel_uuid, shot_uuid=shot_uuid)

    def _hmb_reference_analysis_results_only_for(self, *, channel_uuid, shot_uuid):
        """Read the exact registered Analysis delivery mode for Generator routing."""
        from _hmb_analysis_delivery import analysis_results_only

        owner = self._hmb_reference_analysis_owner(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        return analysis_results_only(owner, channel_uuid=channel_uuid, shot_uuid=shot_uuid)

    def _hmb_agent_shot_result(self, *, channel_uuid, shot_uuid, run_id=None, generator=None):
        if getattr(self, "_hmb_manual_rebind", {}).get("required"):
            return {}
        key = self._hmb_slot_key(channel_uuid, shot_uuid)
        with self._hmb_shot_result_lock:
            if run_id is not None:
                ticket = getattr(self, "_hmb_shot_request_records", {}).get(str(run_id))
                if (not isinstance(ticket, dict) or generator is None or ticket.get("generator") is not generator
                        or ticket.get("key") != key):
                    return {}
                return copy.deepcopy(ticket["record"])
            return copy.deepcopy(self._hmb_shot_results.get(key) or {})

    def _hmb_ack_generator_shot_result(self, *, generator, channel_uuid, shot_uuid, run_id, record):
        """A physical Generator received this still-current shot execution ticket."""
        if (not channel_uuid or not shot_uuid or not isinstance(run_id, str) or not run_id or not isinstance(record, dict)
                or getattr(self, "_hmb_node_deleted", False) or getattr(self, "_hmb_manual_rebind", {}).get("required")
                or getattr(generator, "_hmb_node_deleted", False) or getattr(generator, "is_cancellation_requested", False)):
            return False
        try:
            subscription = generator._hmb_shot_channel_subscription()
            if (not subscription.get("enabled") or subscription.get("channel_uuid") != channel_uuid
                    or subscription.get("shot_uuid") != shot_uuid or generator._manual_agent_prompt_source() is not self):
                return False
        except (AttributeError, RuntimeError, TypeError):
            return False
        key = self._hmb_slot_key(channel_uuid, shot_uuid)
        with self._hmb_shot_result_lock:
            ticket = getattr(self, "_hmb_shot_request_records", {}).get(run_id)
            current_record = self._hmb_shot_results.get(key, {})
            current = current_record.get("result", {})
            result = record.get("result", {})
            revision = self._hmb_stage_revisions.get(key)
            receiver = _registered_row_parent(generator)
            bound = getattr(self, "_hmb_generator_binding_tokens", {}).get(id(receiver))
            if (not ticket or ticket["generator"] is not generator or ticket["key"] != key
                    or bound is None or bound[0] is not receiver or ticket.get("binding") is not bound[1]
                    or revision is None or ticket.get("stage_revision") != revision or record != ticket["record"]
                    or result.get("run_id") != run_id or result.get("status") != "succeeded"
                    or current.get("status") != "succeeded" or ticket.get("superseded_by_same_generator")):
                return False
            if ((result.get("reused_from_run_id") or run_id) != current.get("run_id")
                    or ticket.get("newer_delivery")):
                # Each Generator owns its frozen execution result. Receiving an
                # independent ticket for the same inputs is valid, but only
                # the current delivery can light the visible Shot row.
                proof = getattr(self, "_hmb_verified_shot_inputs", {}).get(key, {})
                return (ticket.get("input_digest") == proof.get("digest")
                        and record.get("upstream_intent_sha256") == current_record.get("upstream_intent_sha256"))
            vars(self).setdefault("_hmb_stage_receivers", {}).setdefault(key, set()).add(ticket["binding"])
            if self._hmb_completed_stage_revisions.get(key) == revision:
                return True
            self._hmb_completed_stage_revisions[key] = revision
        self._hmb_shot_publication_step(key, "receipt", self._hmb_request_editor_layout)
        return True

    def _hmb_release_generator_receipts(self, generator):
        if id(generator) not in getattr(self, "_hmb_generator_binding_tokens", {}):
            return
        changed = False
        with self._hmb_shot_result_lock:
            bound = self._hmb_generator_binding_tokens.pop(id(generator), None)
            if bound is None or bound[0] is not generator:
                return
            binding = bound[1]
            receipts = getattr(self, "_hmb_stage_receivers", {})
            for key, receivers in list(receipts.items()):
                if binding not in receivers:
                    continue
                receivers.remove(binding)
                if not receivers:
                    receipts.pop(key)
                    self._hmb_completed_stage_revisions.pop(key, None)
                    changed = True
        if changed:
            self._hmb_request_editor_layout()

    def _hmb_store_generator_shot_ticket(self, run_id, ticket):
        # Called under _hmb_shot_result_lock. Track only outstanding consumers.
        tickets = vars(self).setdefault("_hmb_shot_request_records", {})
        for previous in tickets.values():
            if previous["key"] == ticket["key"]:
                previous["newer_delivery"] = True
                if previous["generator"] is ticket["generator"]:
                    previous["superseded_by_same_generator"] = True
        tickets[run_id] = ticket

    def _hmb_agent_shot_preview(self, *, channel_uuid, shot_uuid):
        """Return only this exact catalog Shot's public final text for display.

        This is not execution authority. Typed result/ticket validation remains
        in ``_hmb_agent_shot_result``. In particular the currently open native
        editor and default/other Shot slots can never supply this preview.
        """
        if getattr(self, "_hmb_node_deleted", False) or not self._hmb_shot_manager_enabled():
            return None
        if getattr(self, "_hmb_manual_rebind", {}).get("required"):
            return None
        catalog = getattr(self, "_hmb_shot_catalog_snapshot", {})
        if not channel_uuid or catalog.get("channel_uuid") != channel_uuid or not shot_uuid:
            return None
        matches = [item for item in catalog.get("shots", [])
                   if isinstance(item, dict) and item.get("shot_uuid") == shot_uuid]
        if len(matches) != 1:
            return None
        shot = matches[0]
        key = self._hmb_slot_key(channel_uuid, shot_uuid)
        record = getattr(self, "_hmb_shot_results", {}).get(key)
        slot = getattr(self, "_hmb_shot_slots", {}).get(key)
        record_shot = record.get("shot") if isinstance(record, dict) else None
        if (isinstance(record_shot, dict) and record_shot.get("channel_uuid") == channel_uuid
                and record_shot.get("shot_uuid") == shot_uuid and isinstance(record.get("text"), str)):
            text = record["text"]
        elif isinstance(slot, dict):
            outputs = slot.get("outputs", {})
            output = outputs.get("output") if isinstance(outputs, dict) else None
            text = output if isinstance(output, str) else ""
        else:
            return None
        return {"text": text, "shot": {"channel_uuid": channel_uuid, "shot_uuid": shot_uuid,
                "shot_number": shot.get("number"), "shot_name": shot.get("name")}}

    def _hmb_render_input_preview(self, *, channel_uuid, shot_uuid):
        """Cheap control-state projection. Actual Run independently verifies the files."""
        from _hmb_analysis_delivery import analysis_render_input_preview

        owner = self._hmb_prompt_display_owner()
        if owner is None:
            return {}
        scope = dict(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        view = owner._hmb_prompt_shot_view(**scope)
        if not view or view.get("subscription") != scope:
            return {}
        slot = self._hmb_shot_slots.get(self._hmb_slot_key(channel_uuid, shot_uuid), {})
        return {"prompt": view.get("fingerprint") or view["visible_prompt"],
                "native": self._hmb_authored_model_settings(slot),
                "analysis": analysis_render_input_preview(owner, **scope)}

    @staticmethod
    def _hmb_managed_prompt_input_digest(prompt_owner, *, channel_uuid, shot_uuid, analysis_preview=None):
        """Witness the current exact Shot at Agent admission and Generator submission."""
        from _hmb_analysis_delivery import analysis_render_input_preview

        read = getattr(prompt_owner, "_hmb_prompt_shot_view", None)
        if not callable(read):
            return None  # Legacy Prompt managers have no retained authoring view.
        scope = dict(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        sources_current = getattr(prompt_owner, "_hmb_agent_execution_source_reads_current", None)
        if callable(sources_current) and not sources_current(**scope):
            return ""
        view = read(**scope)
        fingerprint = view.get("fingerprint") if view and view.get("subscription") == scope else ""
        if not fingerprint:
            return ""
        if analysis_preview is None:
            analysis_preview = analysis_render_input_preview(prompt_owner, **scope)
        return _prompt_text_sha256(json.dumps([fingerprint, analysis_preview], sort_keys=True, ensure_ascii=False))

    @staticmethod
    def _hmb_authored_model_settings(slot):
        # Managed execution replaces the native prompt with the verified Shot document.
        values = {k: v for k, v in slot.get("values", {}).items() if k not in {"prompt", _AGENT_OUTPUT_LANGUAGE}}
        language = _agent_output_language(slot.get("values", {}).get(_AGENT_OUTPUT_LANGUAGE))
        if language:
            values[_AGENT_OUTPUT_LANGUAGE] = language
        return {"values": values, "children": slot.get("children", {})}

    def _hmb_selected_output_language(self) -> str:
        return _agent_output_language(self._native_parameter_value(_AGENT_OUTPUT_LANGUAGE, ""))

    def _hmb_notify_shot_preview(self, *, channel_uuid="", shot_uuid=""):
        """Refresh connected Generator presentations through the output index.

        No graph discovery/reconciliation, input rerouting or model execution
        occurs. Each receiver independently verifies the physical edge and its
        own Shot identity; one failed/deleted target cannot block other Shots.
        """
        if getattr(self, "_hmb_node_deleted", False):
            return
        try:
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
            connections = GriptapeNodes.FlowManager().get_connections()
            parameter = _parameter_by_name(self, "output")
            edges = connections.get_outgoing_connections_from_parameter(self, parameter) if parameter is not None else []
        except Exception:
            return
        notified = set()
        for edge in edges:
            if (getattr(edge, "source_node", None) is not self
                    or getattr(getattr(edge, "source_parameter", None), "name", "") != "output"
                    or getattr(getattr(edge, "target_parameter", None), "name", "") != "prompt"):
                continue
            target = getattr(edge, "target_node", None)
            refresh = getattr(target, "_hmb_refresh_managed_prompt_projection", None)
            if id(target) in notified or not callable(refresh):
                continue
            notified.add(id(target))
            try:
                refresh(source_node=self, channel_uuid=channel_uuid, shot_uuid=shot_uuid, force=False)
            except Exception:
                continue

    def _hmb_release_agent_shot_result(self, *, channel_uuid, shot_uuid, run_id, generator):
        key = self._hmb_slot_key(channel_uuid, shot_uuid)
        with self._hmb_shot_result_lock:
            tickets = getattr(self, "_hmb_shot_request_records", {})
            ticket = tickets.get(str(run_id))
            if isinstance(ticket, dict) and ticket.get("generator") is generator and ticket.get("key") == key:
                tickets.pop(str(run_id), None)
                return True
            return False

    def _hmb_publish_shot_status(self):
        if getattr(self, "_hmb_node_deleted", False):
            return
        raw = self._native_parameter_value(_AGENT_WIDGET_PARAMETER, {})
        if not isinstance(raw, dict):
            return
        value = self._hmb_widget_value(raw.get("shot"), raw.get("shot_catalog"), raw.get("execution_phase", ""))
        if value != raw:
            self._hmb_execution_phase_syncing = True
            try:
                self.set_parameter_value(_AGENT_WIDGET_PARAMETER, value)
            finally:
                self._hmb_execution_phase_syncing = False

    def _hmb_shot_publication_step(self, key, stage, callback):
        """Keep optional host events separate from verified model admission.

        Only bounded stage/type diagnostics are retained: exception text can
        contain private provider, policy or source data. A failed display or
        save event never authorizes another model call or changes result facts.
        """
        try:
            callback()
            if not getattr(self, "_hmb_node_deleted", False):
                slot = self._hmb_shot_slots.get(key)
                warnings = slot.get("publication_warnings") if isinstance(slot, dict) else None
                if isinstance(warnings, dict) and stage in warnings:
                    warnings.pop(stage)
                    if not warnings:
                        slot.pop("publication_warnings", None)
            return True
        except Exception as exc:
            # Successful publication must be a diagnostics no-op. A late
            # worker cannot add even an empty sidecar to a deleted manager.
            if not getattr(self, "_hmb_node_deleted", False):
                slot = self._hmb_shot_slots.get(key)
                if isinstance(slot, dict):
                    warnings = slot.get("publication_warnings")
                    if not isinstance(warnings, dict):
                        warnings = slot["publication_warnings"] = {}
                    warnings[stage] = type(exc).__name__
            try:
                print(f"[HMB_PRODUCTION][WARN] Agent Shot publication deferred: stage={stage} type={type(exc).__name__}")
            except Exception:
                pass
            return False

    def _hmb_project_shot_outputs(self, key, outputs, result):
        if self._hmb_active_slot_key != key or self._hmb_node_deleted:
            return
        self._hmb_slot_switching = True
        try:
            # Backend facts are retained even when the native setter emits a
            # failing UI event. Subsequent page selection can project them.
            for name, value in outputs.items():
                self.parameter_output_values[name] = copy.deepcopy(value)
            self._project_execution_result(copy.deepcopy(result))
            for name, value in outputs.items():
                if name != "agent":
                    self._hmb_shot_publication_step(key, "display_" + name,
                        lambda name=name, value=value: super(HMBAgentLibrary, self).set_parameter_value(name, copy.deepcopy(value)))
            self._hmb_shot_publication_step(key, "result_messages", self._refresh_hmb_execution_result_messages)
        finally:
            self._hmb_slot_switching = False

    def _hmb_publish_shot_failure(self, key, execution, *, cancelled=False, source_unavailable=False, failure=None):
        getter = getattr(execution, "_hmb_execution_result_snapshot", None)
        try:
            previous = getter() if callable(getter) else {}
        except Exception:
            previous = {}
        if not isinstance(previous, dict):
            previous = {}
        if not cancelled and isinstance(failure, BaseException) and not previous.get("message"):
            if execution is None or isinstance(failure, _HMBSourcePreparationError):
                diagnostic = _hmb_source_failure(failure)
                previous = {**previous, "code": diagnostic.code, "message": str(diagnostic)}
                print(f"[HMB_PRODUCTION][ERROR] AGENT_EXECUTION_STAGE=source_preparation CODE={diagnostic.code}")
            else:
                code = _hmb_native_failure_code(failure)
                previous = {**previous, "code": code, "message": _hmb_execution_failure_message(code, stage="native_process")}
            source_unavailable = False
        code = "CANCELLED" if cancelled else "SOURCE_UNAVAILABLE" if source_unavailable else str(previous.get("code") or "SOURCE_UNAVAILABLE")
        message = ("[HMB EXECUTION CANCELLED] This Shot Agent was cancelled. No new render was submitted."
                   if cancelled else _HMB_TOPOLOGY_UNAVAILABLE_MESSAGE if source_unavailable
                   else str(previous.get("message") or _HMB_TOPOLOGY_UNAVAILABLE_MESSAGE))
        result = {**previous, "status": "failed", "code": code, "message": message,
                  "run_id": str(previous.get("run_id") or secrets.token_hex(16)),
                  "output_sha256": _prompt_text_sha256(message)}
        slot = self._hmb_shot_slots.get(key)
        if not isinstance(slot, dict):
            # A cancelled first run can precede the first opening of this
            # Shot. Keep the same native settings its worker was created with.
            slot = self._hmb_default_native_slot()
        slot["result"] = copy.deepcopy(result)
        slot["outputs"] = {"output": message, "logs": "", "agent": {}}
        self._hmb_shot_slots[key] = slot
        self._hmb_shot_publication_step(key, "projection",
            lambda: self._hmb_project_shot_outputs(key, slot["outputs"], result))
        self._hmb_shot_publication_step(key, "store", self._hmb_persist_shot_store)
        channel, separator, shot_uuid = key.partition("\x1f")
        if separator:
            self._hmb_shot_publication_step(key, "notify",
                lambda: self._hmb_notify_shot_preview(channel_uuid=channel, shot_uuid=shot_uuid))

    def _hmb_current_run_subscription(self, *, channel_uuid, shot_uuid, prompt_owner,
                                     lifecycle_generation, generator=None):
        """Revalidate immutable ownership around waits, never the open editor.

        A queued run may outlive a rename, deletion, disconnect or replacement.
        Mutable row metadata is taken from the current catalog after its UUID
        lock is acquired. A completed worker keeps its frozen inputs, but may
        publish only while that exact UUID and registered Prompt owner remain.
        """
        if not self._hmb_lifecycle_is_live(lifecycle_generation):
            raise asyncio.CancelledError()
        self._hmb_assert_rebind_execution_ready()
        if generator is not None and (bool(getattr(generator, "_hmb_node_deleted", False))
                or bool(getattr(generator, "is_cancellation_requested", False))):
            raise asyncio.CancelledError()
        if not self._hmb_shot_manager_enabled():
            raise RuntimeError(_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE)
        subscriptions = self._hmb_agent_shot_subscriptions()
        matches = [item for item in subscriptions if item["channel_uuid"] == channel_uuid and item["shot_uuid"] == shot_uuid]
        if len(matches) != 1:
            raise RuntimeError(_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE)
        try:
            owner = self._hmb_manager_prompt_owner(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        except Exception:
            raise RuntimeError(_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE) from None
        if owner is not prompt_owner or bool(getattr(prompt_owner, "_hmb_node_deleted", False)):
            raise RuntimeError(_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE)
        return copy.deepcopy(matches[0])

    def _hmb_project_verified_shot_prompt(self, prompt_owner, selected, document, *, acknowledge):
        visible = document["visible_prompt"]
        preview = self._hmb_analysis_preview_text(visible, prompt_owner, selected)
        self._hmb_prompt_preview_hydration_pending = False
        if self._native_parameter_value(_AGENT_SHOT_PROMPT_INPUT_PARAMETER, None) != visible:
            super().set_parameter_value(_AGENT_SHOT_PROMPT_INPUT_PARAMETER, visible, initial_setup=True)
        self._set_native_prompt_preview(preview, enabled=True)
        key = self._hmb_slot_key(selected["channel_uuid"], selected["shot_uuid"])
        received = self._native_parameter_value(_AGENT_SHOT_PROMPT_INPUT_PARAMETER, None)
        if (acknowledge and self._hmb_active_slot_key == key and received == visible and getattr(self, "_hmb_prompt_preview_active", False)
                and self._hmb_prompt_mirror_matches(self._native_parameter_value("prompt", None),
                                                    preview, _parameter_by_name(self, "prompt"))):
            from _hmb_analysis_delivery import analysis_render_input_preview
            if not analysis_render_input_preview(prompt_owner, channel_uuid=selected["channel_uuid"],
                                                 shot_uuid=selected["shot_uuid"]).get("after"):
                self._hmb_ack_received_prompt_document(prompt_owner, selected, document, received_prompt=received)

    def _hmb_ack_received_prompt_document(self, owner, selected, document, *, received_prompt):
        acknowledge = getattr(owner, "_hmb_ack_agent_shot_document", None)
        if not callable(acknowledge):
            return  # Saved workflows can include an older Prompt receiver contract.
        source = document.get("subscription") or {}
        paired = document.get("paired_snapshot")
        if (document.get("schema") != "hmb-prompt-shot-document" or document.get("version") != 1
                or any(source.get(field) != selected.get(field)
                       for field in ("channel_uuid", "shot_uuid", "shot_number", "shot_name"))
                or received_prompt != document.get("visible_prompt")
                or _validated_paired_machine_prompt(received_prompt, paired) != document.get("machine_prompt")
                or paired["generation"] != document.get("generation")):
            raise RuntimeError("Prompt Shot document does not match the selected Agent input.")
        if not acknowledge(agent=self, channel_uuid=selected["channel_uuid"], shot_uuid=selected["shot_uuid"],
                           document=document):
            raise RuntimeError("Prompt Shot document changed before the Agent received it.")
        self._hmb_accepted_prompt_owner = owner

    def _hmb_release_prompt_receipts(self, owner):
        release = getattr(owner, "_hmb_release_agent_receipts", None)
        if callable(release):
            release(self)
        if owner is None or getattr(self, "_hmb_accepted_prompt_owner", None) is not owner:
            return
        self._hmb_accepted_prompt_owner = None
        with self._hmb_shot_result_lock:
            for key in getattr(self, "_hmb_stage_revisions", {}):
                self._hmb_stage_revisions[key] += 1
            completed = getattr(self, "_hmb_completed_stage_revisions", {})
            changed = bool(completed)
            completed.clear()
            getattr(self, "_hmb_stage_receivers", {}).clear()
        if changed and not getattr(self, "_hmb_node_deleted", False):
            self._hmb_request_editor_layout()

    async def _hmb_prepare_shot_document(self, *, channel_uuid, shot_uuid, prompt_owner,
                                       lifecycle_generation, generator=None, preparation=None):
        """Wait only for typed source preparation, before any model submission.

        Every attempt verifies the same live owner and exact Shot. Never rerun
        inference, adopt another source, or interpret ordinary failures as waits.
        """
        deadline = time.monotonic() + _HMB_SOURCE_PREPARE_TIMEOUT_SECONDS
        identity = dict(channel_uuid=channel_uuid, shot_uuid=shot_uuid, prompt_owner=prompt_owner,
                        lifecycle_generation=lifecycle_generation, generator=generator)
        def check_live():
            if preparation is not None and preparation._hmb_shot_cancelled:
                raise asyncio.CancelledError()
            self._hmb_current_run_subscription(**identity)

        while True:
            if preparation is not None and preparation._hmb_shot_cancelled:
                raise asyncio.CancelledError()
            try:
                self._hmb_current_run_subscription(**identity)
                self._refresh_agent_shot_route(strict=True)
                check_live()
                prepare_analysis = getattr(prompt_owner, "_hmb_prepare_shot_analysis", None)
                if callable(prepare_analysis):
                    await prepare_analysis(channel_uuid=channel_uuid, shot_uuid=shot_uuid,
                                           for_agent=True, check_live=check_live)
                    check_live()
                read = getattr(prompt_owner, "_hmb_prompt_document_for_agent_run", prompt_owner._hmb_prompt_shot_document)
                document = read(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
                selected = self._hmb_current_run_subscription(**identity)
                if preparation is not None and preparation._hmb_shot_cancelled:
                    raise asyncio.CancelledError()
                key = self._hmb_slot_key(channel_uuid, shot_uuid)
                if self._hmb_active_slot_key == key:
                    self._hmb_shot_publication_step(key, "source_preview",
                        lambda: self._hmb_project_verified_shot_prompt(prompt_owner, selected, document,
                            acknowledge=generator is None and preparation is None))
                return document
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if not _hmb_source_is_preparing(exc):
                    raise _hmb_source_failure(exc) from None
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    # The source callback can cancel this shot while reporting
                    # preparation. Preserve that outcome at the deadline too.
                    try:
                        check_live()
                    except Exception as changed:
                        raise _hmb_source_failure(changed) from None
                    raise _HMBSourcePreparationError("SOURCE_PREPARATION_TIMEOUT") from None
                await asyncio.sleep(min(_HMB_SOURCE_PREPARE_RETRY_SECONDS, remaining))

    def _hmb_model_input_digest(self, document, slot, analysis, originals, manual_analysis_runs=None):
        """Identify the shot text, active policy, model and authored settings."""
        if document.get("schema") != "hmb-prompt-shot-document" or not document.get("paired_snapshot"):
            return None
        try:
            audio = document.get("audio_sources") or {}
            project = document.get("project_identity") or {}
            policy = self._hmb_web_rerender_policy_status(project.get("project_id"))
            if not policy.get("ready"):
                return None
            # Audio output affects the native Agent instruction. Other renderer controls
            # retain their separate Generator request identity.
            payload = {k: document.get(k) for k in ("subscription", "visible_prompt", "machine_prompt",
                "project_identity")}
            payload.update(native=self._hmb_authored_model_settings(slot), policy=policy,
                           sound={k: v for k, v in audio.items() if k != "revision"}, analysis=analysis)
            from _hmb_sound import generation_context_with_analysis_audio
            settings = generation_context_with_analysis_audio(document.get("generation_context") or {},
                document.get("analysis_audio_generators"), originals)
            audio_outputs = {row["generator"]: row["generate_audio"] for row in settings.get("sources", [])
                             if type(row.get("generate_audio")) is bool}
            if audio_outputs:
                payload["generator_audio_outputs"] = audio_outputs
            if manual_analysis_runs:
                payload["manual_analysis_runs"] = manual_analysis_runs
            return _prompt_text_sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False))
        except (ValueError, OSError, TypeError, KeyError, RuntimeError, AttributeError):
            # Unsupported or temporarily unreadable inputs cannot authorize reuse.
            return None

    def _hmb_local_shot_proof(self, owner, key, digest, record, prompt_owner, *, generator_model="", write=False):
        """The saved workflow supplies the record; only a real successful run writes its local proof."""
        if not owner or not re.fullmatch(r"[0-9a-f]{32}", owner) or not digest or not isinstance(record, dict):
            return False
        try:
            local_cache = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME")
            root = Path(local_cache) if local_cache else Path.home() / ".cache"
            if not root.is_absolute():
                return False
            path = root / "HMB_GP_Production" / "agent-shot-proofs" / (_prompt_text_sha256(owner + key) + ".sha256")
            result = record["result"]
            shot = record["shot"]
            if (result["status"] != "succeeded" or not result["run_id"] or not record["text"]
                    or result["output_sha256"] != _prompt_text_sha256(record["text"])
                    or key != self._hmb_slot_key(shot["channel_uuid"], shot["shot_uuid"])):
                return False
            fields = [1, owner, self.name, getattr(prompt_owner, "name", ""), key, digest, record]
            if generator_model:
                fields[0] = 2
                fields.append(generator_model)
            content = json.dumps(fields, ensure_ascii=False, sort_keys=True, allow_nan=False)
            expected = _prompt_text_sha256(content).encode("ascii")
            if not write:
                with path.open("rb") as stream:
                    return hmac.compare_digest(stream.read(65), expected)
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(expected)
                os.replace(temporary, path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            return True
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
            return False

    async def _hmb_run_agent_shot(self, *, channel_uuid, shot_uuid, prompt_owner, generator=None):
        queued_at = time.monotonic()
        lifecycle_generation = int(getattr(self, "_hmb_lifecycle_generation", 0) or 0)
        run_identity = dict(channel_uuid=channel_uuid, shot_uuid=shot_uuid, prompt_owner=prompt_owner,
            lifecycle_generation=lifecycle_generation, generator=generator)
        # Reject an unowned/unhydrated Run before admitting or publishing any
        # result. A stale row must not overwrite an existing saved preview.
        self._hmb_current_run_subscription(**run_identity)
        key = self._hmb_slot_key(channel_uuid, shot_uuid)
        binding = None
        if generator is not None:
            with self._hmb_shot_result_lock:
                # The receipt belongs to the physical edge. The per-run ticket
                # below still authenticates its exact worker until release.
                receiver = _registered_row_parent(generator)
                bindings = vars(self).setdefault("_hmb_generator_binding_tokens", {})
                if id(receiver) not in bindings:
                    bindings[id(receiver)] = (receiver, object())
                binding = bindings[id(receiver)][1]
        lock = self._hmb_shot_execution_locks.setdefault(key, threading.Lock())
        while not lock.acquire(blocking=False):
            if (not self._hmb_lifecycle_is_live(lifecycle_generation)
                    or (generator is not None and bool(getattr(generator, "is_cancellation_requested", False)))):
                raise asyncio.CancelledError()
            await asyncio.sleep(0.05)
        execution = preparation = None
        admitted_result = False
        admitted_run_id = ""
        try:
            subscription = self._hmb_current_run_subscription(**run_identity)
            if self._hmb_active_slot_key == key:
                self._hmb_capture_active_slot()
            preparation = _HMBSourcePreparation()
            self._hmb_shot_run_status[key] = "preparing"
            self._hmb_shot_workers[key] = preparation
            self._hmb_shot_publication_step(key, "preparing_status", self._hmb_publish_shot_status)
            source_started = time.monotonic()
            document = await self._hmb_prepare_shot_document(**run_identity, preparation=preparation)
            # Preparation may wait while this Shot's future settings are edited.
            # Capture current authored values only after exact sources are ready.
            subscription = self._hmb_current_run_subscription(**run_identity)
            saved_slot = self._hmb_shot_slots.get(key)
            if (saved_slot and saved_slot.get("values") == {} and saved_slot.get("children") == {}
                    and saved_slot.get("result", {}).get("status") == "failed"):
                # Older failed/cancelled unopened Shots stored only a diagnostic.
                # Restore the missing defaults without changing authored choices.
                fallback = self._hmb_default_native_slot()
                saved_slot["values"] = fallback["values"]
                saved_slot["children"] = fallback["children"]
            slot = copy.deepcopy(saved_slot or self._hmb_default_native_slot())
            stage_revision = vars(self).setdefault("_hmb_stage_revisions", {}).setdefault(key, 0)
            completed_stages = vars(self).setdefault("_hmb_completed_stage_revisions", {})
            execution = _HMBAgentShotExecution._from_owner(self, prompt_owner, document, subscription, slot, generator)
            digest = None
            generator_model = _agent_generator_model(document.get("generation_context") or {}, generator)
            scope = dict(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
            from _hmb_analysis_delivery import analysis_render_input_preview
            analysis_preview = analysis_render_input_preview(prompt_owner, **scope)
            intent = self._hmb_managed_prompt_input_digest(
                prompt_owner, **scope, analysis_preview=analysis_preview) if generator is not None else None
            if intent == "":
                raise RuntimeError("The selected Shot Prompt is unavailable. No render was submitted.")
            if isinstance(getattr(execution, "_hmb_shot_source", None), _HMBAgentShotSource):
                received = execution.parameter_values[_AGENT_SHOT_PROMPT_INPUT_PARAMETER]
                if received != execution.parameter_values.get("prompt"):
                    raise RuntimeError("The Agent input changed while receiving its selected Prompt Shot.")
                from _hmb_analysis_delivery import acknowledge_analysis_for_agent, read_analysis_for_agent
                analysis, originals, analysis_receipt = read_analysis_for_agent(prompt_owner, **scope)
                execution._hmb_shot_source.analysis_delivery = (analysis, originals)
                manual_runs = {role: row["manual_run_id"] for role, row in analysis_preview.items()
                               if row.get("manual_run_id")}
                digest = await asyncio.to_thread(self._hmb_model_input_digest, document, slot, analysis, originals, manual_runs)
                self._hmb_current_run_subscription(**run_identity)
                if preparation._hmb_shot_cancelled:
                    raise asyncio.CancelledError()
                received_analysis, received_originals = execution._hmb_shot_source.analysis_delivery
                if not acknowledge_analysis_for_agent(prompt_owner, agent=self, **scope, analysis=received_analysis,
                                                      originals=received_originals, receipt=analysis_receipt):
                    raise RuntimeError("The selected Shot analysis changed while the Agent received it.")
                self._hmb_ack_received_prompt_document(prompt_owner, subscription, document, received_prompt=received)
            surfaces = _shot_surface_2d_selections(document.get("machine_prompt"))
            if generator is not None and digest:
                owner = getattr(self, "_hmb_verified_receipt_owner", "")
                saved = self._hmb_shot_results.get(key)
                if owner and saved and key not in self._hmb_verified_shot_inputs:
                    candidate = copy.deepcopy(saved)
                    verified = await asyncio.to_thread(self._hmb_local_shot_proof, owner, key, digest, candidate,
                                                       prompt_owner, generator_model=generator_model)
                    self._hmb_current_run_subscription(**run_identity)
                    if preparation._hmb_shot_cancelled:
                        raise asyncio.CancelledError()
                    with self._hmb_shot_result_lock:
                        if verified and self._hmb_verified_receipt_owner == owner and self._hmb_shot_results.get(key) == candidate:
                            self._hmb_verified_shot_inputs[key] = {"owner": prompt_owner, "digest": digest,
                                "generator_model": generator_model, "record": candidate}
                with self._hmb_shot_result_lock:
                    proof = getattr(self, "_hmb_verified_shot_inputs", {}).get(key)
                    if (proof and proof["owner"] is prompt_owner and proof["digest"] == digest
                            and proof.get("generator_model", "") == generator_model
                            and self._hmb_shot_results.get(key) == proof["record"]
                            and proof["record"].get("surface_2d", []) == surfaces):
                        record = copy.deepcopy(proof["record"])
                        result = record["result"]
                        result["reused_from_run_id"] = result["run_id"]
                        admitted_run_id = result["run_id"] = secrets.token_hex(16)
                        if intent:
                            record["upstream_intent_sha256"] = intent
                        self._hmb_store_generator_shot_ticket(admitted_run_id, {
                            "key": key, "generator": generator, "stage_revision": stage_revision,
                            "input_digest": digest, "binding": binding, "record": copy.deepcopy(record)})
                        self._hmb_shot_run_status[key] = "succeeded"
                        admitted_result = True
                        return record
            execution._hmb_source_preparation_seconds = max(0.0, time.monotonic() - source_started)
            execution._hmb_queue_seconds = max(0.0, source_started - queued_at)
            execution._hmb_timing_origin = queued_at
            self._hmb_shot_run_status[key] = "running"
            self._hmb_shot_workers[key] = execution
            self._hmb_shot_publication_step(key, "running_status", self._hmb_publish_shot_status)
            # Reuse the complete canonical policy, model, media and sanitization
            # pipeline; only frozen native input getters differ from the editor.
            await execution._hmb_aprocess_locked()
            if not self._hmb_lifecycle_is_live(lifecycle_generation):
                # A replacement node can reuse the same visible name. A late
                # worker belongs to its old instance and must not publish a
                # result/ticket or a cancellation banner into that lifecycle.
                raise asyncio.CancelledError()
            # The model can finish after a Shot was removed or its registered
            # source was replaced. Such a result must never become an admission
            # record/ticket, even while this manager's own lifecycle is live.
            subscription = self._hmb_current_run_subscription(**run_identity)
            result = execution._hmb_execution_result_snapshot()
            text = execution.parameter_output_values.get("output")
            record = {"text": str(text or ""), "result": copy.deepcopy(result),
                      "audio_sources": copy.deepcopy(document.get("audio_sources") or {}),
                      "observation": execution._hmb_agent_reference_observation_snapshot(),
                      "policy_identity": copy.deepcopy(execution._hmb_shot_policy_identity),
                      "shot": copy.deepcopy(subscription)}
            if surfaces:
                record["surface_2d"] = surfaces
                record["surface_2d_language"] = _agent_output_language(slot.get("values", {}).get(_AGENT_OUTPUT_LANGUAGE))
            if getattr(execution, "_hmb_run_audio_outputs", None) is not None:
                record["generator_audio_outputs"] = dict(execution._hmb_run_audio_outputs)
            if result.get("status") != "succeeded":
                raise RuntimeError(str(result.get("message") or "Agent Shot execution failed."))
            if result.get("output_sha256") != _prompt_text_sha256(record["text"]):
                raise RuntimeError("Agent Shot result identity is invalid.")
            if not isinstance(result.get("run_id"), str) or not result["run_id"].strip():
                raise RuntimeError("Agent Shot result identity is invalid.")
            # Editing another Shot or changing this Shot's future settings
            # must not be overwritten by the completed input snapshot.
            slot = copy.deepcopy(self._hmb_shot_slots.get(key) or slot)
            slot["outputs"] = {name: copy.deepcopy(execution.parameter_output_values.get(name)) for name in ("output", "logs", "agent")}
            slot["result"] = copy.deepcopy(result)
            # Prepare every fallible result copy before changing admission.
            if intent:
                record["upstream_intent_sha256"] = intent
            admitted = copy.deepcopy(record)
            ticket = {"key": key, "generator": generator, "stage_revision": stage_revision, "input_digest": digest, "binding": binding,
                      "record": copy.deepcopy(record)} if generator is not None else None
            with self._hmb_shot_result_lock:
                self._hmb_shot_results[key] = admitted
                if digest:
                    if not getattr(self, "_hmb_verified_receipt_owner", ""):
                        self._hmb_verified_receipt_owner = secrets.token_hex(16)
                    receipt_owner = self._hmb_verified_receipt_owner
                    # Renderer changes need fresh text. Keep the upstream digest
                    # shared so another Generator's outstanding ticket stays valid.
                    self._hmb_verified_shot_inputs[key] = {
                        "owner": prompt_owner, "digest": digest, "generator_model": generator_model,
                        "record": copy.deepcopy(admitted)}
                else:
                    getattr(self, "_hmb_verified_shot_inputs", {}).pop(key, None)
                self._hmb_shot_slots[key] = slot
                self._hmb_shot_run_status[key] = "succeeded"
                was_acknowledged = completed_stages.pop(key, None) is not None
                getattr(self, "_hmb_stage_receivers", {}).pop(key, None)
                if ticket is not None:
                    self._hmb_store_generator_shot_ticket(result["run_id"], ticket)
                admitted_run_id = result["run_id"]
                admitted_result = True
            if was_acknowledged:
                self._hmb_shot_publication_step(key, "receipt", self._hmb_request_editor_layout)
            self._hmb_shot_publication_step(key, "projection",
                lambda: self._hmb_project_shot_outputs(key, slot["outputs"], result))
            self._hmb_shot_publication_step(key, "store", self._hmb_persist_shot_store)
            self._hmb_shot_publication_step(key, "notify",
                lambda: self._hmb_notify_shot_preview(channel_uuid=channel_uuid, shot_uuid=shot_uuid))
            if digest:
                await asyncio.to_thread(self._hmb_local_shot_proof, receipt_owner, key, digest, admitted,
                                        prompt_owner, generator_model=generator_model, write=True)
                if not self._hmb_lifecycle_is_live(lifecycle_generation):
                    raise asyncio.CancelledError()
            return copy.deepcopy(record)
        except asyncio.CancelledError:
            if admitted_result:
                # A host callback can raise cancellation after the immutable
                # model result was committed. Preserve that verified result,
                # but an abandoned Generator await must retain no run ticket.
                if generator is not None:
                    self._hmb_release_agent_shot_result(channel_uuid=channel_uuid, shot_uuid=shot_uuid,
                        run_id=admitted_run_id, generator=generator)
            elif self._hmb_lifecycle_is_live(lifecycle_generation):
                self._hmb_shot_run_status[key] = "cancelled"
                with self._hmb_shot_result_lock:
                    self._hmb_shot_results.pop(key, None)
                    getattr(self, "_hmb_verified_shot_inputs", {}).pop(key, None)
                self._hmb_shot_publication_step(key, "failure_publication",
                    lambda: self._hmb_publish_shot_failure(key, execution, cancelled=True))
                task = asyncio.current_task()
                if (generator is not None and task is not None and not task.cancelling()
                        and not generator.is_cancellation_requested
                        and any(getattr(worker, "_hmb_shot_cancelled", False) for worker in (preparation, execution))):
                    # In the SDK DAG a cancelled await tears down the entire
                    # Flow. A row's local stop must stay with its Generator.
                    raise _HMBLocalShotCancellation() from None
            raise
        except Exception as exc:
            if not self._hmb_lifecycle_is_live(lifecycle_generation):
                raise asyncio.CancelledError() from None
            self._hmb_shot_run_status[key] = "failed"
            # A failed new run must not leave the previous successful text as
            # an admissible result for this new Generator execution.
            with self._hmb_shot_result_lock:
                self._hmb_shot_results.pop(key, None)
                getattr(self, "_hmb_verified_shot_inputs", {}).pop(key, None)
            self._hmb_shot_publication_step(key, "failure_publication",
                lambda: self._hmb_publish_shot_failure(key, execution,
                    source_unavailable=str(exc) == _HMB_TOPOLOGY_UNAVAILABLE_MESSAGE, failure=exc))
            raise
        finally:
            # Nothing in cleanup or host publication may strand a per-Shot
            # lock. Even BaseException from one cleanup must allow the other
            # transient buffers and worker registration to be released.
            cleanup_abort = None
            try:
                steps = []
                if execution is not None:
                    steps.extend((
                        ("cancel_cleanup", lambda: setattr(execution, "_hmb_shot_cancelled", True)),
                        ("policy_cleanup", lambda: execution._clear_hmb_runtime_policy()),
                        ("input_cleanup", lambda: execution.parameter_values.clear()),
                        ("output_cleanup", lambda: execution.parameter_output_values.clear())))
                steps.append(("worker_cleanup", lambda: self._hmb_shot_workers.pop(key, None)))
                for stage, callback in steps:
                    try:
                        self._hmb_shot_publication_step(key, stage, callback)
                    except BaseException as exc:
                        if cleanup_abort is None:
                            cleanup_abort = exc
                terminal_steps = []
                slot = self._hmb_shot_slots.get(key)
                if isinstance(slot, dict) and "store" in slot.get("publication_warnings", {}):
                    # One bounded retry, never another model invocation.
                    terminal_steps.append(("store", lambda: self._hmb_persist_shot_store()))
                terminal_steps.extend((
                    ("terminal_status", lambda: self._hmb_publish_shot_status()),
                    ("result_messages", lambda: self._refresh_hmb_execution_result_messages())))
                for stage, callback in terminal_steps:
                    try:
                        self._hmb_shot_publication_step(key, stage, callback)
                    except BaseException as exc:
                        if cleanup_abort is None:
                            cleanup_abort = exc
                if (admitted_result and generator is not None
                        and (cleanup_abort is not None or sys.exc_info()[0] is not None)):
                    # No caller can consume a ticket when terminal cleanup
                    # aborts its await. Keep the verified Shot result, but
                    # release this exact Generator request before unlocking.
                    self._hmb_release_agent_shot_result(channel_uuid=channel_uuid, shot_uuid=shot_uuid,
                        run_id=admitted_run_id, generator=generator)
            finally:
                lock.release()
            # Do not replace the original model/source/cancellation exception
            # with a secondary cleanup abort while it is already propagating.
            if cleanup_abort is not None and sys.exc_info()[0] is None:
                raise cleanup_abort

    def _hmb_run_only_node(self, request_id):
        """Submit the same single-node request as the stock editor in this workflow."""
        if not self._hmb_native_only_enabled() or not re.fullmatch(r"[0-9a-f]{32}", request_id):
            return
        pending = getattr(self, "_hmb_only_run_task", None)
        if (request_id in self._hmb_shot_action_ids or (pending and not pending.done())
                or _agent_execution_gate(self).locked()):
            return
        workflow = self.workflow
        loop = workflow.engine.event_manager.event_loop
        if loop is None or not loop.is_running():
            raise RuntimeError("Griptape 엔진에 연결된 뒤 Agent를 실행하세요.")
        from griptape_nodes.retained_mode.events.execution_events import ResolveNodeRequest

        async def resolve():
            try:
                with workflow.engine.bind_workflow(workflow):
                    if (not self._hmb_native_only_enabled() or getattr(self, "_hmb_node_deleted", False)
                            or workflow.engine.node_manager.get_node_by_name(self.name) is not self):
                        return
                    result = await workflow.ahandle_request(ResolveNodeRequest(node_name=self.name))
                    if not result.succeeded():
                        self._set_hmb_execution_result("failed", code="ONLY_RESOLVE_FAILED",
                                                       message="Agent 실행에 실패했습니다. 노드 로그를 확인하세요.")
            except Exception:
                self._set_hmb_execution_result("failed", code="ONLY_RESOLVE_FAILED",
                                               message="Agent 실행에 실패했습니다. 노드 로그를 확인하세요.")

        self._hmb_shot_action_ids.append(request_id)
        future = asyncio.run_coroutine_threadsafe(resolve(), loop)
        self._hmb_only_run_task = future
        self._hmb_shot_local_tasks.add(future)
        future.add_done_callback(self._hmb_shot_local_tasks.discard)

    def _hmb_handle_shot_action(self, action, *, selected=None):
        if not isinstance(action, dict) or not self._hmb_shot_manager_enabled():
            return
        request_id = str(action.get("request_id") or "")
        if not re.fullmatch(r"[0-9a-f]{32}", request_id) or request_id in self._hmb_shot_action_ids:
            return
        if action.get("kind") == "manual_rebind":
            return self._hmb_apply_manual_rebind(action)
        if action.get("kind") in {"run_selected", "cancel_selected"}:
            self._hmb_assert_rebind_execution_ready()
        self._hmb_shot_action_ids.append(request_id)
        if selected is None:
            selected = self._hmb_shot_channel_subscription()
        channel, shot = selected.get("channel_uuid"), selected.get("shot_uuid")
        if not channel or not shot:
            return
        key = self._hmb_slot_key(channel, shot)
        if action.get("kind") in {"run_selected", "cancel_selected"}:
            from _hmb_shot_routing import assert_shot_editable
            assert_shot_editable(self, channel, shot)
        if action.get("kind") == "cancel_selected":
            worker = self._hmb_shot_workers.get(key)
            if worker is not None:
                worker._hmb_shot_cancelled = True
            return
        if action.get("kind") != "run_selected" or key in self._hmb_shot_workers:
            return
        owner = self._hmb_manager_prompt_owner(channel_uuid=channel, shot_uuid=shot)
        try:
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
            from griptape_nodes.retained_mode.engine import engine_scope
            engine = GriptapeNodes.get_instance()
            loop = engine.event_manager.event_loop
            if loop is None or loop.is_closed() or not loop.is_running():
                raise RuntimeError("engine_loop_unavailable")
        except Exception:
            self._hmb_shot_run_status[key] = "failed"
            self._set_hmb_execution_result("failed", code="ENGINE_LOOP_UNAVAILABLE",
                message="The Griptape execution loop is unavailable. Reopen this node in the running engine before Run Shot.")
            self._hmb_publish_shot_status()
            return
        async def run():
            with engine_scope(engine):
                try:
                    if engine.node_manager.get_node_by_name(self.name) is not self:
                        return
                    await self._hmb_run_agent_shot(channel_uuid=channel, shot_uuid=shot, prompt_owner=owner)
                except (Exception, asyncio.CancelledError):
                    pass  # Bounded per-Shot failure state is already published.
        future = asyncio.run_coroutine_threadsafe(run(), loop)
        self._hmb_shot_local_tasks.add(future)
        future.add_done_callback(self._hmb_shot_local_tasks.discard)

    def _ensure_agent_shot_rows(self):
        root = getattr(self, "root_ui_element", None)
        children = list(getattr(root, "children", []) or [])
        if not getattr(self, "_hmb_native_editor_elements", None):
            header_index = next((index for index, item in enumerate(children) if getattr(item, "name", "") == _AGENT_WIDGET_PARAMETER), len(children))
            self._hmb_native_editor_elements = [item for item in children[header_index + 1:]
                if getattr(item, "name", "") not in _LEGACY_HMB_SAVED_PROPERTIES
                and (not str(getattr(item, "name", "")).startswith(("HMB_", "SHOT_"))
                    or getattr(item, "name", "") in {_AGENT_EXECUTION_FAILED_WARNING, _AGENT_CREATED_WARNING,
                        _AGENT_PROJECT_POLICY_ABSENT_WARNING, _HMB_POLICY_WARNING_NAME, _HMB_TOPOLOGY_WARNING_NAME})]
        for number in range(1, 6):
            name = _AGENT_SHOT_ROW_PREFIX + str(number)
            parameter = _parameter_by_name(self, name)
            if parameter is None:
                options = {"is_full_width": True, "height": 42, "min_height": 42, "max_height": 42,
                    "widget_height": 42, "default_height": 42, "preferred_height": 42, "initial_height": 42,
                    "expandable": False, "resizable": False, "compact": True, "hide_handles": True}
                kwargs = {"name": name, "type": "dict", "default_value": {}, "allowed_modes": {ParameterMode.PROPERTY},
                    "hide": True, "hide_property": True, "hide_label": True, "ui_options": options}
                parameter = Parameter(**kwargs)
                self.add_parameter(parameter)
            # A restored row may have retained its value but lost its widget.
            # Only the public preview fields belong on this parameter.
            _hmb.ensure_parameter_widget(
                parameter, Widget, name=_AGENT_WIDGET_NAME, library=_AGENT_WIDGET_LIBRARY_NAME,
                synced_parameters=["prompt", "additional_context", "output"],
            )
        self._hmb_layout_shot_editor()

    def _hmb_layout_shot_editor(self, *, restored_catalog=None):
        if getattr(self, "_hmb_layout_syncing", False) or getattr(self, "_hmb_node_deleted", False):
            return
        root = getattr(self, "root_ui_element", None)
        if root is None or not getattr(self, "_hmb_native_editor_elements", None):
            return
        self._hmb_layout_syncing = True
        try:
            raw = self._native_parameter_value(_AGENT_WIDGET_PARAMETER, {})
            selected = raw.get("shot", {}) if isinstance(raw, dict) else {}
            catalog = getattr(self, "_hmb_shot_catalog_snapshot", {})
            routing_pending = False
            if not catalog and restored_catalog is not None:
                self._hmb_restored_shot_row_catalog = {}
                # Initial-setup values can arrive after the registered hydration
                # callback, before live Source discovery. Saved rows may place
                # the one SDK-owned body, but never become routing authority.
                saved = _agent_widget_shot_catalog(restored_catalog)
                if (saved and saved.get("channel_uuid") == selected.get("channel_uuid")
                        and any(item["shot_uuid"] == selected.get("shot_uuid")
                                for item in saved["shots"])):
                    self._hmb_restored_shot_row_catalog = copy.deepcopy(saved)
            if not catalog:
                saved = getattr(self, "_hmb_restored_shot_row_catalog", {})
                if (saved and saved.get("channel_uuid") == selected.get("channel_uuid")
                        and any(item["shot_uuid"] == selected.get("shot_uuid")
                                for item in saved.get("shots", []))):
                    # Preserve the restored rows throughout source hydration,
                    # including an early rejected request's layout refresh.
                    # This presentation cache never enters routing/Run APIs.
                    catalog = saved
                    routing_pending = True
            only = self._hmb_native_only_enabled()
            if only:
                catalog = {}
            rows = {int(item["number"]): item for item in catalog.get("shots", []) if isinstance(item, dict)}
            from _hmb_shot_routing import shot_edit_locks
            render_locks = shot_edit_locks(self) if rows else []
            selected_uuid = str(selected.get("shot_uuid") or "")
            manual_pending = bool(getattr(self, "_hmb_manual_rebind", {}).get("required"))
            header_parameter = _parameter_by_name(self, _AGENT_WIDGET_PARAMETER)
            header_height = 144 if manual_pending else _AGENT_WIDGET_HEIGHT
            if header_parameter is not None:
                for option in ("height", "min_height", "max_height", "widget_height", "default_height", "preferred_height", "initial_height"):
                    if (getattr(header_parameter, "ui_options", {}) or {}).get(option) != header_height:
                        header_parameter.update_ui_options_key(option, header_height)
            # One native body follows the selected UUID. No page is exposed
            # while an unbound manager is still waiting for its first shot.
            expanded = only or manual_pending or bool(selected_uuid)
            language_supported = only
            if expanded and not only and not manual_pending:
                try:
                    language_supported = self._hmb_selected_project()["project_id"] == "superwings12"
                except (AttributeError, KeyError, TypeError, ValueError):
                    pass
            body = list(self._hmb_native_editor_elements)
            if not expanded and not self._hmb_native_editor_collapsed:
                self._hmb_native_editor_visibility = {str(item.name): bool((getattr(item, "ui_options", {}) or {}).get("hide", getattr(item, "hide", False))) for item in body}
            for item in body:
                options = dict(getattr(item, "ui_options", {}) or {})
                hidden = True if not expanded else self._hmb_native_editor_visibility.get(str(item.name), options.get("hide", False))
                if item.name == _AGENT_OUTPUT_LANGUAGE:
                    hidden = not expanded or not language_supported
                if bool(options.get("hide", False)) != bool(hidden):
                    updater = getattr(item, "update_ui_options_key", None)
                    if callable(updater):
                        updater("hide", bool(hidden))
                    else:
                        item.ui_options = {**options, "hide": bool(hidden)}
            self._hmb_native_editor_collapsed = not expanded
            self._hmb_shot_editor_expanded = expanded
            # Each row is a tiny SDK widget. Native controls stay one SDK-owned
            # set, immediately after the expanded row, with their original IDs.
            current = list(getattr(root, "children", []) or [])
            row_elements = []
            initial_selected = None
            display_owner = None
            if rows and not routing_pending and not manual_pending:
                try:
                    display_owner = self._hmb_prompt_display_owner()
                except RuntimeError:
                    pass  # Unconnected native Agent is still a valid editor.
            for number in range(1, 6):
                parameter = _parameter_by_name(self, _AGENT_SHOT_ROW_PREFIX + str(number))
                if parameter is None:
                    continue
                shot = rows.get(number)
                visible = shot is not None and not manual_pending
                if bool((getattr(parameter, "ui_options", {}) or {}).get("hide", False)) == visible:
                    parameter.update_ui_options_key("hide", not visible)
                if getattr(parameter, "hide_property", False) == visible:
                    parameter.hide_property = not visible
                value = ({"schema": "hmb-agent-shot-row", "version": 1,
                    "shot": {"channel_uuid": catalog.get("channel_uuid", ""), **shot},
                    "selected": selected_uuid == shot["shot_uuid"],
                    "expanded": bool(expanded and selected_uuid == shot["shot_uuid"]),
                    "request_id": getattr(self, "_hmb_row_action_ack", {}).get(self._hmb_slot_key(catalog.get("channel_uuid"), shot["shot_uuid"]), ""),
                    "status": self._hmb_shot_run_status.get(self._hmb_slot_key(catalog.get("channel_uuid"), shot["shot_uuid"]), "")}
                    if shot else {"schema": "hmb-agent-shot-row", "version": 1, "shot": {}, "selected": False, "expanded": False, "status": ""})
                if shot:
                    key = self._hmb_slot_key(catalog.get("channel_uuid"), shot["shot_uuid"])
                    value["shot_edit_locks"] = render_locks
                    value["stage_completed"] = (value["status"] == "succeeded"
                        and key in self._hmb_completed_stage_revisions
                        and self._hmb_completed_stage_revisions[key] == self._hmb_stage_revisions.get(key))
                    # Prepare the five small public pages while publishing the
                    # catalog, so a click need not wait for a transport round trip.
                    # Execution still resolves the exact owner independently.
                    page = self._hmb_prompt_manager_view(display_owner, subscription={
                        "schema": "hmb-shot-channel-subscription", "version": 1,
                        "participant_kind": "agent", "enabled": True,
                        "channel_uuid": catalog.get("channel_uuid", ""), "shot_uuid": shot["shot_uuid"],
                        "shot_number": shot["number"], "shot_name": shot["name"]}) if display_owner else None
                    if page is not None:
                        saved = getattr(self, "_hmb_shot_slots", {}).get(
                            self._hmb_slot_key(catalog.get("channel_uuid"), shot["shot_uuid"]), {})
                        native = saved.get("values", getattr(self, "_hmb_shot_slots", {}).get(
                            "__hmb_default_settings__", {}).get("values", {}))
                        output = saved.get("outputs", {})
                        value["display_page"] = {"prompt": page["visible_prompt"],
                            "additional_context": native.get("additional_context", ""),
                            "output": output.get("output", "")}
                    worker = getattr(self, "_hmb_shot_workers", {}).get(self._hmb_slot_key(catalog.get("channel_uuid"), shot["shot_uuid"]))
                    stage = str(getattr(worker, "_hmb_execution_stage", ""))
                    if stage in _HMB_EXECUTION_STAGES:
                        value["execution_stage"] = stage
                        timer = getattr(worker, "_hmb_timing_snapshot", None)
                        if callable(timer):
                            value["execution_elapsed_seconds"] = timer().get("total_seconds", 0.0)
                if shot and routing_pending:
                    value["routing_pending"] = True
                rejection = getattr(self, "_hmb_row_action_rejections", {}).get(parameter.name)
                if isinstance(rejection, dict):
                    value.update(rejection)
                prior = self._native_parameter_value(parameter.name, {})
                if prior != value:
                    # Restore selectable siblings first. The open shot already
                    # has its native form. Its first read-only preview should
                    # not delay the last collapsed tab in the SDK event queue.
                    # Never postpone a selection receipt or a lock change.
                    if (value.get("selected") and value.get("display_page") is not None
                            and not value.get("request_id") and not value.get("rejected_request_id")
                            and isinstance(prior, dict) and prior.get("display_page") is None
                            and not value.get("shot_edit_locks") and not prior.get("shot_edit_locks")
                            and value.get("status") not in ("preparing", "running")
                            and prior.get("status") not in ("preparing", "running")
                            and (not prior.get("shot") or prior.get("selected"))):
                        initial_selected = (parameter.name, value)
                    else:
                        self._hmb_publish_shot_row(parameter.name, value)
                row_elements.append(parameter)
            if initial_selected:
                self._hmb_publish_shot_row(*initial_selected)
            header = _parameter_by_name(self, _AGENT_WIDGET_PARAMETER)
            excluded = {id(item) for item in body + row_elements + ([header] if header else [])}
            before_header = current[:current.index(header)] if header in current else []
            prefix = [item for item in before_header if id(item) not in excluded]
            trailing = [item for item in current if id(item) not in excluded and item not in prefix]
            ordered = prefix + ([header] if header else [])
            inserted = False
            for row in row_elements:
                ordered.append(row)
                row_value = self._native_parameter_value(row.name, {})
                if row_value.get("selected"):
                    ordered.extend(body)
                    inserted = True
            if not inserted:
                ordered.extend(body)
            ordered.extend(trailing)
            if manual_pending:
                # Recovery keeps the original stock form directly beneath its
                # header. Ordinary Shot tabs are dormant until explicit rebind.
                ordered = prefix + ([header] if header else []) + body + row_elements + trailing
            if [id(item) for item in ordered] != [id(item) for item in current]:
                self._hmb_publish_editor_element_order(ordered)
        finally:
            self._hmb_layout_syncing = False

    def _hmb_publish_shot_row(self, name, value):
        self._hmb_row_syncing = True
        try:
            self.set_parameter_value(name, value)
        finally:
            self._hmb_row_syncing = False

    def _hmb_editor_structure(self, elements):
        """Describe root identity/order only; leave native descendants intact."""
        result = []
        for element in elements:
            value = {"element_id": element.element_id, "name": element.name,
                     "parent_group_name": getattr(element, "parent_group_name", None),
                     "parent_container_name": getattr(element, "parent_container_name", None)}
            modes = getattr(element, "allowed_modes", None)
            if modes is not None:
                value.update(mode_allowed_input=ParameterMode.INPUT in modes,
                             mode_allowed_property=ParameterMode.PROPERTY in modes,
                             mode_allowed_output=ParameterMode.OUTPUT in modes)
            result.append(value)
        return result

    def _hmb_publish_editor_element_order(self, ordered):
        """Publish one final root order without native remove/add lifecycles.

        The installed SDK exposes ``children`` as its mutable ordered list and
        ``track_change``/``emit_parameter_changes`` as its batched UI interface.
        Reordering that same list retains each element's parent, UID, native
        editor and connections. Older hosts without that interface retain the
        ordinary SDK reorder path. No broadcasts or concurrent output events
        are suppressed, and the structural message carries no mutable values.
        """
        if getattr(self, "_hmb_node_deleted", False):
            return False
        root = getattr(self, "root_ui_element", None)
        children = getattr(root, "children", None)
        current = list(children or [])
        ordered = list(ordered)
        current_ids = [id(item) for item in current]
        ordered_ids = [id(item) for item in ordered]
        element_ids = [str(getattr(item, "element_id", "") or "") for item in current]
        if (len(ordered) != len(current) or len(set(ordered_ids)) != len(ordered_ids)
                or set(ordered_ids) != set(current_ids)):
            raise RuntimeError("Agent editor membership changed before layout publication.")
        if current_ids == ordered_ids:
            return False
        track = getattr(root, "track_change", None)
        flush = getattr(self, "emit_parameter_changes", None)
        if not isinstance(children, list) or not callable(track) or not callable(flush):
            reorder = getattr(self, "reorder_elements", None)
            if callable(reorder):
                reorder([item.name for item in ordered])
                return True
            raise RuntimeError("Agent editor order publication is unavailable.")
        if not all(element_ids) or len(set(element_ids)) != len(element_ids):
            raise RuntimeError("Agent editor element identity is unavailable.")
        structure = self._hmb_editor_structure(ordered)
        previous_structure = self._hmb_editor_structure(current)
        children[:] = ordered
        try:
            track("children", structure)
            flush()
        except Exception:
            # A failed publication is not a successful switch. Restore the
            # authoritative tree and retain a rollback snapshot for recovery.
            children[:] = current
            track("children", previous_structure)
            raise
        return True

    def _set_parameter_visibility(self, names, *, visible):
        collapsed = bool(getattr(self, "_hmb_native_editor_collapsed", False))
        values = [names] if isinstance(names, str) else list(names)
        body_names = {str(item.name) for item in getattr(self, "_hmb_native_editor_elements", [])}
        parent = getattr(super(), "_set_parameter_visibility", None)
        for name in values:
            if collapsed and name in body_names:
                self._hmb_native_editor_visibility[name] = not visible
                if callable(parent):
                    parent(name, visible=False)
            elif callable(parent):
                parent(name, visible=visible)

    def _set_message_visibility(self, names, *, visible):
        collapsed = bool(getattr(self, "_hmb_native_editor_collapsed", False))
        values = [names] if isinstance(names, str) else list(names)
        body_names = {str(item.name) for item in getattr(self, "_hmb_native_editor_elements", [])}
        parent = getattr(super(), "_set_message_visibility", None)
        for name in values:
            if collapsed and name in body_names:
                self._hmb_native_editor_visibility[name] = not visible
                if callable(parent):
                    parent(name, visible=False)
            elif callable(parent):
                parent(name, visible=visible)

    def _hmb_handle_row_action(self, parameter, value):
        if getattr(self, "_hmb_row_syncing", False) or not isinstance(value, dict):
            return
        action = value.get("action")
        if not isinstance(action, dict) or action.get("kind") not in {"select", "run_selected", "cancel_selected", "refresh", "reset"}:
            return
        if getattr(self, "_hmb_manual_rebind", {}).get("required") and action.get("kind") != "refresh":
            raise RuntimeError("기존 Agent는 상단의 재연결 안내에서 먼저 샷을 선택하세요.")
        request_id = str(action.get("request_id") or "")
        if not re.fullmatch(r"[0-9a-f]{32}", request_id):
            return
        # A replayed Run/Cancel must not switch the editor before the worker
        # deduplication check. Refresh remains a read-only acknowledgement.
        if action["kind"] != "refresh" and request_id in self._hmb_shot_action_ids:
            self._hmb_layout_shot_editor()
            return
        catalog = getattr(self, "_hmb_shot_catalog_snapshot", {})
        requested = value.get("shot")
        requested = requested if isinstance(requested, dict) else {}
        exact = [item for item in catalog.get("shots", []) if item.get("shot_uuid") == requested.get("shot_uuid")
            and _AGENT_SHOT_ROW_PREFIX + str(item.get("number")) == parameter.name]
        reset = action["kind"] == "reset"
        if (len(exact) != 1 or requested.get("channel_uuid") != catalog.get("channel_uuid")
                or reset and (requested.get("number") != exact[0]["number"]
                              or requested.get("revision", 0) != exact[0].get("revision", 0))):
            # This validation precedes every mutation/Run. Only this definite
            # rejection may release the matching frontend request lease.
            if not hasattr(self, "_hmb_row_action_rejections"):
                self._hmb_row_action_rejections = {}
            if parameter.name in {_AGENT_SHOT_ROW_PREFIX + str(number) for number in range(1, 6)}:
                self._hmb_row_action_rejections[parameter.name] = {
                    "rejected_request_id": request_id, "error_code": "SHOT_IDENTITY_UNAVAILABLE"}
                self._hmb_request_editor_layout()
            raise RuntimeError("Agent Shot row identity is unavailable.")
        if action["kind"] in {"run_selected", "cancel_selected"}:
            from _hmb_shot_routing import assert_shot_editable
            assert_shot_editable(self, catalog["channel_uuid"], requested["shot_uuid"])
        if reset:
            self._hmb_shot_action_ids.append(request_id)
            try:
                if not self._hmb_reset_selected_shot(target=exact[0]):
                    raise ValueError("샷 연결을 확인한 후 다시 초기화하세요.")
            except (RuntimeError, ValueError):
                self._hmb_row_action_rejections[parameter.name] = {
                    "rejected_request_id": request_id, "error_code": "SHOT_RESET_BLOCKED"}
                self._hmb_request_editor_layout()
                raise
        if reset or action["kind"] == "refresh":
            # ACK only the addressed row. No slot selection or Run is replayed.
            if not hasattr(self, "_hmb_row_action_ack"):
                self._hmb_row_action_ack = {}
            self._hmb_row_action_ack[self._hmb_slot_key(catalog["channel_uuid"], exact[0]["shot_uuid"])] = request_id
            getattr(self, "_hmb_row_action_rejections", {}).pop(parameter.name, None)
            self._hmb_request_editor_layout()
            return
        if action["kind"] == "select":
            self._hmb_shot_action_ids.append(request_id)
            self._hmb_legacy_saved_widget_value = None
        shot = exact[0]
        action_kind = action["kind"]
        direct_run = action_kind in {"run_selected", "cancel_selected"} and not self._hmb_shot_editor_expanded
        with self._hmb_editor_update(page_only=action_kind == "select" or direct_run):
            if direct_run:
                # The collapsed row already carries the exact validated shot.
                # Running it must not switch the editor or persist an unchanged page.
                self._hmb_handle_shot_action({"kind": action_kind, "request_id": request_id}, selected={
                    "channel_uuid": catalog["channel_uuid"], "shot_uuid": shot["shot_uuid"],
                })
            else:
                next_value = self._hmb_widget_value({"channel_uuid": catalog["channel_uuid"], **shot}, catalog)
                if action_kind != "select":
                    next_value["action"] = {"kind": action_kind, "request_id": request_id}
                self.set_parameter_value(_AGENT_WIDGET_PARAMETER, next_value)
            # A transport promise is not proof that the native editor switched.
            # Commit the canonical row once, after all exact native settings.
            if not hasattr(self, "_hmb_row_action_ack"):
                self._hmb_row_action_ack = {}
            self._hmb_row_action_ack[self._hmb_slot_key(catalog["channel_uuid"], shot["shot_uuid"])] = request_id
            getattr(self, "_hmb_row_action_rejections", {}).pop(parameter.name, None)
            self._hmb_request_editor_layout()

    @staticmethod
    def _hmb_authoring_digest(value):
        try:
            encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise RuntimeError("Agent migration contains unsupported live values; the original node must be kept.") from exc
        return hashlib.sha256(encoded).hexdigest()

    def _hmb_capture_saved_parameter_value(self, name, value, *, is_output=False):
        """Record raw saved identity before SDK value normalization; no UI work."""
        if is_output:
            return
        normalized_name = self._publication_parameter_name(name)
        if normalized_name == _AGENT_SHOT_PROMPT_INPUT_PARAMETER.casefold():
            if isinstance(getattr(value, "value", value), str):
                # A first save of an older Agent can add the hidden port's
                # empty constructor default. It is not an authored deletion.
                # Keep the saved native body until an exact live Shot document
                # is ready; that document may legitimately contain empty text.
                self._hmb_prompt_preview_hydration_pending = True
            return
        if not isinstance(value, dict):
            return
        manual = value.get("manual_rebind") if normalized_name == _AGENT_WIDGET_PARAMETER.casefold() else None
        if (isinstance(manual, dict) and manual.get("required") is True
                and re.fullmatch(r"[0-9a-f]{64}", str(manual.get("expected_source_digest") or ""))):
            # Header values replay before the durable store. An empty hidden
            # Prompt input in between must not erase the saved native text.
            self._hmb_manual_rebind_hydration_pending = True
        if normalized_name == _AGENT_SHOT_STORE_PARAMETER.casefold() and value.get("schema") == _AGENT_SHOT_STORE_SCHEMA and value.get("version") == 1 and isinstance(value.get("slots"), dict):
            self._hmb_loaded_durable_shot_store = True
        elif normalized_name == _AGENT_WIDGET_PARAMETER.casefold() and value.get("shot_manager") is not True and value.get("execution_mode") != "only":
            self._hmb_legacy_saved_widget_value = copy.deepcopy(value)

    def _hmb_export_agent_authoring_state(self):
        slot = self._hmb_native_slot_snapshot()
        slots = copy.deepcopy(getattr(self, "_hmb_shot_slots", {}))
        subscription = copy.deepcopy(self._hmb_shot_channel_subscription())
        manual = getattr(self, "_hmb_manual_rebind", {})
        legacy_widget = getattr(self, "_hmb_legacy_saved_widget_value", None)
        if manual.get("required") and isinstance(manual.get("source_subscription"), dict):
            # A recovery header presents the new publisher's choices. Saving
            # and reopening that presentation must never turn an unconfirmed
            # original into a binding to the first visible candidate.
            subscription = copy.deepcopy(manual["source_subscription"])
            legacy_widget = copy.deepcopy(manual.get("original_legacy_widget"))
        if isinstance(legacy_widget, dict):
            legacy_shot = legacy_widget.get("shot") or {}
            channel = str(legacy_shot.get("channel_uuid") or "")
            shot_uuid = str(legacy_shot.get("shot_uuid") or "")
            subscription.update(enabled=bool(channel and shot_uuid), channel_uuid=channel,
                shot_uuid=shot_uuid, shot_number=int(legacy_shot.get("number") or 1),
                shot_name=str(legacy_shot.get("name") or ""))
            if not getattr(self, "_hmb_loaded_durable_shot_store", False):
                # Pre-manager files had one native authoring body. Any slots
                # created while loading their new editor are presentation
                # defaults, not additional authored Shots.
                slots = {}
        active = self._hmb_slot_key(subscription.get("channel_uuid"), subscription.get("shot_uuid"))
        slots[active] = copy.deepcopy(slot)
        manual_target = manual.get("target_key") if manual.get("status") == "confirmed" else None
        if manual_target and manual_target == active and manual_target in self._hmb_shot_slots:
            # Archived old UUIDs remain in the durable original/vault, but are
            # not routing claims during this explicit recovery transaction.
            slot = copy.deepcopy(self._hmb_shot_slots[manual_target])
            slots = {manual_target: copy.deepcopy(slot)}
        children = {}
        for parent_name in ("tools", "rulesets"):
            parent = _parameter_by_name(self, parent_name)
            children[parent_name] = [{"name": str(child.name),
                "ui_options": copy.deepcopy(getattr(child, "ui_options", {}) or {}),
                "input_types": list(getattr(child, "input_types", []) or []),
                "type": getattr(child, "type", None),
                "allowed_modes": [str(getattr(mode, "value", mode)) for mode in (getattr(child, "allowed_modes", []) or [])],
                "default_value": copy.deepcopy(getattr(child, "default_value", None))}
                for child in list(getattr(parent, "children", []) or [])]
        data = {"schema": "hmb-agent-authoring-export", "version": 1, "source_node": str(self.name),
            "active_subscription": subscription, "active_slot_key": active, "native_slot": copy.deepcopy(slot),
            "slots": slots, "results": ({} if manual_target or isinstance(legacy_widget, dict) and not getattr(self, "_hmb_loaded_durable_shot_store", False)
                else copy.deepcopy(getattr(self, "_hmb_shot_results", {}))),
            "child_parameters": children,
            "archives": copy.deepcopy(getattr(self, "_hmb_agent_migration_archives", {})),
            "legacy_widget": copy.deepcopy(legacy_widget),
            "loaded_durable_shot_store": bool(getattr(self, "_hmb_loaded_durable_shot_store", False)),
            "private_cache": {
                "slots": copy.deepcopy(getattr(self, "_hmb_shot_slots", {})),
                "results": copy.deepcopy(getattr(self, "_hmb_shot_results", {})),
                "archives": copy.deepcopy(getattr(self, "_hmb_agent_migration_archives", {})),
                "active_slot_key": str(getattr(self, "_hmb_active_slot_key", "__hmb_only__")),
                "legacy_widget": copy.deepcopy(legacy_widget),
                "loaded_durable_shot_store": bool(getattr(self, "_hmb_loaded_durable_shot_store", False))},
            "request_records": [copy.deepcopy(ticket["record"]) for ticket in getattr(self, "_hmb_shot_request_records", {}).values()]}
        data["digest"] = self._hmb_authoring_digest(data)
        return data

    def _hmb_restore_agent_authoring_state(self, exported):
        """Restore migration rollback caches after SDK restores native state."""
        if not isinstance(exported, dict) or exported.get("schema") != "hmb-agent-authoring-export" or exported.get("version") != 1:
            raise RuntimeError("Agent rollback document is invalid.")
        document = copy.deepcopy(exported)
        digest = str(document.pop("digest", ""))
        if not hmac.compare_digest(digest, self._hmb_authoring_digest(document)):
            raise RuntimeError("Agent rollback document digest does not match.")
        cache = document.get("private_cache")
        if not isinstance(cache, dict) or any(not isinstance(cache.get(key), dict) for key in ("slots", "results", "archives")):
            raise RuntimeError("Agent rollback private state is invalid.")
        self._hmb_shot_slots = cache["slots"]
        self._hmb_shot_results = cache["results"]
        self._hmb_agent_migration_archives = cache["archives"]
        self._hmb_active_slot_key = str(cache.get("active_slot_key") or "__hmb_only__")
        self._hmb_legacy_saved_widget_value = cache.get("legacy_widget")
        self._hmb_loaded_durable_shot_store = cache.get("loaded_durable_shot_store") is True
        return True

    def _hmb_import_agent_authoring_state(self, exported, *, source_alias=None):
        if not isinstance(exported, dict) or exported.get("schema") != "hmb-agent-authoring-export" or exported.get("version") != 1:
            raise RuntimeError("Agent migration document is invalid.")
        document = copy.deepcopy(exported)
        digest = str(document.pop("digest", ""))
        if not hmac.compare_digest(digest, self._hmb_authoring_digest(document)):
            raise RuntimeError("Agent migration document digest does not match.")
        source = str(source_alias or document.get("source_node") or "").strip()
        if not source or not isinstance(document.get("slots"), dict) or not isinstance(document.get("results"), dict):
            raise RuntimeError("Agent migration source identity is invalid.")
        slots = copy.deepcopy(getattr(self, "_hmb_shot_slots", {}))
        results = copy.deepcopy(getattr(self, "_hmb_shot_results", {}))
        archives = copy.deepcopy(getattr(self, "_hmb_agent_migration_archives", {}))
        aliases = {}
        planned_children = []
        for parent_name, specifications in document.get("child_parameters", {}).items():
            if parent_name not in {"tools", "rulesets"} or not isinstance(specifications, list):
                raise RuntimeError("Agent migration native child definition is invalid.")
            parent = _parameter_by_name(self, parent_name)
            if parent is None:
                raise RuntimeError("Agent migration native list is unavailable.")
            for specification in specifications:
                name = str(specification.get("name") or "")
                if not name or any(char.isspace() for char in name):
                    raise RuntimeError("Agent migration native child name is invalid.")
                existing = _parameter_by_name(self, name)
                target = name
                if existing is not None:
                    if str(getattr(existing, "parent_container_name", "")) == parent_name and source == self.name:
                        aliases[name] = name
                        continue
                    target = parent_name + "_HMBMigration_" + hashlib.sha256((source + "\x1f" + name).encode("utf-8")).hexdigest()[:20]
                    existing = _parameter_by_name(self, target)
                    if existing is not None:
                        if str(getattr(existing, "parent_container_name", "")) != parent_name:
                            raise RuntimeError("Agent migration native child identity conflicts.")
                        aliases[name] = target
                        continue
                aliases[name] = target
                planned_children.append((parent, target, specification))
        def remap_slot(slot):
            if not isinstance(slot, dict):
                raise RuntimeError("Agent migration Shot settings are invalid.")
            result = copy.deepcopy(slot)
            result["children"] = {aliases.get(name, name): value for name, value in (result.get("children") or {}).items()}
            return result
        for key, value in document["slots"].items():
            if "\x1f" not in str(key):
                continue
            incoming = remap_slot(value)
            if key in slots and slots[key] != incoming:
                raise RuntimeError("Two Agents contain different settings for the same Shot; both originals must be kept.")
            slots[key] = incoming
        for key, value in document["results"].items():
            if key in results and results[key] != value:
                raise RuntimeError("Two Agents contain different results for the same Shot; both originals must be kept.")
            results[key] = copy.deepcopy(value)
        # Unbound/old independent content is preserved without executing it.
        archive = {"native_slot": remap_slot(document["native_slot"]),
            "unbound_slots": {key: remap_slot(value) for key, value in document["slots"].items() if "\x1f" not in str(key)},
            "source_archives": copy.deepcopy(document.get("archives") or {}),
            "request_records": copy.deepcopy(document.get("request_records") or []),
            "legacy_widget": copy.deepcopy(document.get("legacy_widget")), "source_digest": digest}
        if source in archives and archives[source] != archive:
            raise RuntimeError("Agent migration archive already contains different original data.")
        archives[source] = archive
        before = (self._hmb_shot_slots, self._hmb_shot_results, self._hmb_agent_migration_archives,
            copy.deepcopy(dict(self.parameter_values)), copy.deepcopy(dict(self.parameter_output_values)))
        added = []
        self._hmb_slot_switching = True
        try:
            for parent, name, specification in planned_children:
                child = parent.add_child_parameter()
                added.append((parent, child))
                child.name = name
                child.default_value = copy.deepcopy(specification.get("default_value"))
                child.ui_options = {**dict(specification.get("ui_options") or {}), "hide": True}
            self._hmb_shot_slots = slots
            self._hmb_shot_results = results
            self._hmb_agent_migration_archives = archives
            self._hmb_persist_shot_store()
            if self._hmb_shot_slots != slots or self._hmb_shot_results != results or self._hmb_agent_migration_archives.get(source) != archive:
                raise RuntimeError("Agent migration verification failed.")
        except Exception:
            for parent, child in reversed(added):
                parent.remove_child(child)
            self._hmb_shot_slots, self._hmb_shot_results, self._hmb_agent_migration_archives = before[:3]
            self.parameter_values.clear(); self.parameter_values.update(before[3])
            self.parameter_output_values.clear(); self.parameter_output_values.update(before[4])
            raise
        finally:
            self._hmb_slot_switching = False
        return {"schema": "hmb-agent-authoring-import", "version": 1, "source_node": source,
            "source_digest": digest, "parameter_aliases": aliases, "slot_keys": sorted(slots),
            "state_digest": self._hmb_authoring_digest({"slots": slots, "results": results, "archives": archives})}

    def _ensure_hmb_execution_result(self) -> None:
        """Persist handled failure separately from text and private Agent state."""
        if not _parameter_exists(self, _AGENT_EXECUTION_RESULT_PARAMETER):
            self.add_parameter(Parameter(
                name=_AGENT_EXECUTION_RESULT_PARAMETER,
                type="dict", default_value={},
                allowed_modes={ParameterMode.PROPERTY, ParameterMode.OUTPUT},
                settable=False, hide=True, hide_property=True, hide_label=True,
                ui_options={"hide": True, "hide_property": True, "hide_handles": True},
            ))
        if ParameterMessage is not None:
            root = getattr(self, "root_ui_element", None)
            children = getattr(root, "children", None) or getattr(root, "_children", [])
            if not any(getattr(child, "name", "") == _AGENT_EXECUTION_FAILED_WARNING
                       for child in children):
                self.add_node_element(ParameterMessage(
                    name=_AGENT_EXECUTION_FAILED_WARNING,
                    title="Agent failed · other shots continue",
                    variant="error", hide=True,
                    value="This Agent failed. Its new render is skipped; independent shots continue. See FINAL TEXT for the reason.",
                ))
            if not any(getattr(child, "name", "") == _AGENT_CREATED_WARNING for child in children):
                self.add_node_element(ParameterMessage(
                    name=_AGENT_CREATED_WARNING,
                    title="Agent 객체 생성 · 모델 추론 없음",
                    variant="warning", hide=True, value=_AGENT_CREATED_MESSAGE,
                ))
            if not any(getattr(child, "name", "") == _AGENT_PROJECT_POLICY_ABSENT_WARNING for child in children):
                self.add_node_element(ParameterMessage(
                    name=_AGENT_PROJECT_POLICY_ABSENT_WARNING,
                    title="프로젝트 정책 없음 · 계속 실행",
                    variant="info", hide=True, value=_AGENT_PROJECT_POLICY_ABSENT_MESSAGE,
                ))
            if not any(getattr(child, "name", "") == _AGENT_PUBLICATION_WARNING for child in children):
                self.add_node_element(ParameterMessage(
                    name=_AGENT_PUBLICATION_WARNING,
                    title="Agent 결과 보존 · 저장/표시 재확인",
                    variant="warning", hide=True,
                    value="Agent 실행 결과는 보존되었습니다. 저장 또는 화면 갱신에 문제가 있어 재확인이 필요합니다. Agent를 다시 실행할 필요는 없습니다.",
                ))
        self._refresh_hmb_execution_result_messages()

    def _hmb_execution_result_snapshot(self) -> dict[str, Any]:
        return copy.deepcopy(self._hmb_execution_result)

    def _hmb_native_only_execution_result_snapshot(self) -> dict[str, Any]:
        """Expose only fresh native execution state for the connected Generator."""
        if not self._hmb_native_only_enabled():
            return {}
        result = self._hmb_execution_result_snapshot()
        if result.get("execution_mode") == "only" and result.get("status") in {"created", "failed", "running"}:
            return result
        return {}

    def _refresh_hmb_execution_result_messages(self) -> None:
        """Restore result advisories from saved facts, never displayed output."""
        result = self._hmb_execution_result_snapshot()
        created = (result.get("status") == "created" and result.get("code") == "AGENT_CREATED"
                   and result.get("inference_started") is False and result.get("policy_applied") is False)
        slot = getattr(self, "_hmb_shot_slots", {}).get(getattr(self, "_hmb_active_slot_key", ""))
        publication_warning = bool(slot.get("publication_warnings")) if isinstance(slot, dict) else False
        failed = result.get("status") == "failed" and result.get("message") != _HMB_AGENT_SHOT_REQUIRED_MESSAGE
        for name, visible in ((_AGENT_EXECUTION_FAILED_WARNING, failed),
                              (_AGENT_CREATED_WARNING, created),
                              (_AGENT_PUBLICATION_WARNING, publication_warning),
                              (_AGENT_PROJECT_POLICY_ABSENT_WARNING, result.get("policy_status") == "absent")):
            try:
                if visible:
                    self.show_message_by_name(name)
                else:
                    self.hide_message_by_name(name)
            except Exception:
                pass

    def _hmb_agent_reference_observation_snapshot(self) -> dict[str, Any]:
        """Read-only observations for the current Agent run, never source access."""
        report = getattr(self, "_hmb_reference_observation", {})
        return copy.deepcopy(report) if isinstance(report, dict) else {}

    def _begin_hmb_reference_observation(self, machine: str) -> str:
        result = self._hmb_execution_result_snapshot()
        run_id = str(result.get("run_id") or "") if result.get("status") == "running" else secrets.token_hex(16)
        self._hmb_reference_observation_run_id = run_id
        self._hmb_reference_observation = {
            "schema": "hmb-agent-reference-observation", "version": 1, "run_id": run_id,
            "machine_sha256": _prompt_text_sha256(machine), "status": "unobserved",
            "coverage": [], "skips": [], "groups": [], "budget_summary": {},
        }
        return run_id

    def _store_hmb_reference_observation(self, report: dict[str, Any], run_id: str,
                                         generation: int, machine_hash: str) -> None:
        if (not self._hmb_lifecycle_is_live(generation)
                or (bool(getattr(self, "is_cancellation_requested", False))
                    and (not isinstance(report, dict) or report.get("status") != "cancelled" or report.get("coverage")))
                or str(getattr(self, "_hmb_reference_observation_run_id", "")) != run_id
                or _prompt_text_sha256(str(getattr(self, "_hmb_runtime_prompt", "") or "")) != machine_hash
                or not isinstance(report, dict) or report.get("machine_sha256") != machine_hash
                or report.get("schema") != "hmb-agent-reference-observation" or report.get("version") != 1):
            return
        self._hmb_reference_observation = copy.deepcopy(report)
        self._hmb_reference_observation["run_id"] = run_id

    def _mark_hmb_reference_observation_submission(self, run_id: str, submitted: bool) -> None:
        report = getattr(self, "_hmb_reference_observation", {})
        if not run_id or not isinstance(report, dict) or report.get("run_id") != run_id:
            return
        if submitted:
            report["native_input_status"] = "passed_to_native_processor"
        else:
            report["native_input_status"] = "not_submitted"
            report["status"] = "cancelled"
            for row in report.get("coverage", []):
                report.setdefault("skips", []).append({**row, "reason": "cancelled_before_native_submission"})
            report["coverage"] = []
            report["groups"] = []
            report.setdefault("budget_summary", {})["attachments_delivered"] = 0

    def _set_hmb_execution_result(self, status: str, *, code: str = "", message: str = "") -> None:
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        output = str(getattr(self, "parameter_output_values", {}).get("output") or "").strip()
        previous = self._hmb_execution_result_snapshot()
        if status == "running":
            self._hmb_reference_observation = {}
            self._hmb_reference_observation_run_id = ""
        result = {
            "schema": "hmb-agent-execution-result", "version": 1,
            "status": status, "code": code, "message": message,
            "run_id": secrets.token_hex(16) if status == "running" else str(previous.get("run_id") or ""),
            "output_sha256": hashlib.sha256(output.encode("utf-8")).hexdigest() if status == "succeeded" else "",
            "inference_started": bool(getattr(self, "_hmb_native_inference_started", False)),
            "policy_applied": bool(getattr(self, "_hmb_run_policy_applied", False)),
            "policy_status": ("absent" if getattr(self, "_hmb_run_policy_omitted", False)
                              else "applied" if getattr(self, "_hmb_run_policy_applied", False) else "not_applied"),
        }
        if self._hmb_native_only_enabled():
            result["execution_mode"] = "only"
        timings = self._hmb_timing_snapshot()
        if timings:
            result["timing"] = timings
        project = getattr(self, "_hmb_run_project_identity", {})
        if isinstance(project, dict) and project.get("project_id"):
            result.update(project_id=project["project_id"], project_name=project.get("project_name", ""))
        observation = self._hmb_agent_reference_observation_snapshot()
        if observation and observation.get("run_id") == result["run_id"]:
            observation["agent_status"] = status
            self._hmb_reference_observation = copy.deepcopy(observation)
            result["reference_observation"] = observation
        # The host clears output values before scheduling a new run. Preserve
        # the handled result in the non-settable, serializable property.
        self._project_execution_result(result)
        self._refresh_hmb_execution_result_messages()

    def _hmb_assert_web_rerender_connections(self, generator):
        from _hmb_connection_management import target_has_suspended_role
        if target_has_suspended_role(self) or target_has_suspended_role(generator):
            raise RuntimeError("[HMB_CONNECTION_DETACHED] Restore the Agent and Generator connections before requesting a web rerender.")

    def _hmb_issue_web_rerender_authority(self, *, request_id, generator, owner_key):
        self._hmb_assert_web_rerender_connections(generator)
        return _issue_hmb_web_rerender_authority(
            self, request_id=request_id, generator=generator, owner_key=owner_key
        )

    def _hmb_web_rerender_busy(self, *, generator=None) -> bool:
        if self._hmb_shot_manager_enabled():
            if generator is None:
                return any(lock.locked() for lock in self._hmb_shot_execution_locks.values())
            getter = getattr(generator, "_hmb_shot_channel_subscription", None)
            subscription = getter() if callable(getter) else {}
            if not isinstance(subscription, dict) or not subscription.get("enabled"):
                return True
            key = self._hmb_slot_key(subscription.get("channel_uuid"), subscription.get("shot_uuid"))
            lock = self._hmb_shot_execution_locks.get(key)
            return bool(lock is not None and lock.locked())
        return _agent_execution_gate(self).locked()

    def _hmb_selected_project(self) -> dict[str, str]:
        """Resolve only the verified Prompt's connected ImageAsset identity."""
        source = getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
        project_getter = getattr(source, "_hmb_project_identity", None)
        if callable(project_getter):
            return resolve_project(project_getter(), default_legacy=False)
        sources = getattr(source, "_hmb_connected_source_nodes", {})
        selected = []
        if isinstance(sources, dict):
            for key in ("SHOT_ASSET_IN", "IMAGE_ASSET_IN"):
                asset = sources.get(key)
                if asset is not None and not any(asset is other for other in selected):
                    selected.append(asset)
        if len(selected) > 1:
            raise ValueError("project_source_ambiguous")
        if selected:
            asset = selected[0]
            identity = getattr(asset, "_hmb_project_identity", None)
            if callable(identity):
                return resolve_project(identity(), default_legacy=False)
            getter = getattr(asset, "get_parameter_value", None)
            if not callable(getter):
                raise ValueError("project_source_unavailable")
            return project_from_asset_payload(getter("HMB_IMAGE_ASSET_STATE"), default_legacy=False)
        # Old Prompt-only workflows have no asset project. A legacy rich
        # ImageAsset input may still carry one; do not infer from user prose.
        getter = getattr(source, "get_parameter_value", None)
        projects = []
        if callable(getter):
            for key in ("SHOT_ASSET_IN", "IMAGE_ASSET_IN"):
                try:
                    value = getter(key)
                except Exception:
                    continue
                if value is None or value == "":
                    continue
                # Legacy IMAGE_ASSET_IN is a wildcard and may contain ordinary
                # media values/data URIs/lists, with no library identity at
                # all. Only object-shaped project payloads participate here;
                # malformed JSON objects still fail instead of becoming SW.
                if isinstance(value, str) and not value.lstrip().startswith("{"):
                    continue
                if isinstance(value, (list, tuple)):
                    project_fields = {"project_id", "project_name", "project_folder", "project_root", "project"}
                    if any(isinstance(item, dict) and project_fields.intersection(item) for item in value):
                        raise ValueError("project_payload_invalid")
                    continue
                if not isinstance(value, (dict, str)):
                    continue
                try:
                    projects.append(project_from_asset_payload(value, default_legacy=False))
                except ValueError as exc:
                    if str(exc) != "project_required":
                        raise
        if projects and any(item["project_id"] != projects[0]["project_id"] for item in projects):
            raise ValueError("project_identity_mismatch")
        return projects[0] if projects else resolve_project()

    def _hmb_web_rerender_policy_status(self, project_id=None) -> dict[str, Any]:
        """Read-only runtime usability and policy evidence; no session claim.

        The worker may call this in to_thread for heartbeat publication. This
        verifies any present artifact. Missing project rules are optional;
        web revision never reinjects them into the recorded parent prompt.
        """
        try:
            project = resolve_project(project_id) if project_id is not None else self._hmb_selected_project()
            state = _hmb._agent_policy_session_state(project["project_id"])
            if str(state).casefold() in {"failed", "closed"}:
                return {"ready": False, "version": "", "sha256": "", "reason": "policy_session_unavailable",
                        "policy_verified": False, "policy_status": "unavailable"}
            payload = _hmb._load_verified_agent_rule_payload(project["project_id"])
            return {
                "ready": True,
                "version": str(payload.get("final_policy_version") or ""),
                "sha256": str(payload.get("envelope_sha256") or ""),
                "reason": "",
                "policy_verified": True,
                "policy_status": "available",
            }
        except ProjectPolicyPendingError:
            return {"ready": True, "version": "", "sha256": "", "reason": "project_policy_pending",
                    "policy_verified": False, "policy_status": "absent"}
        except Exception:
            return {"ready": False, "version": "", "sha256": "", "reason": "policy_unavailable",
                    "policy_verified": False, "policy_status": "unavailable"}

    async def _hmb_run_web_rerender(
        self, prompt, media_snapshot, generation_settings, request_identity
    ) -> dict[str, Any]:
        """Run one authenticated web prompt without publishing or editing nodes.

        The engine worker reserves and verifies the exact Generator first. A
        local capability, never request JSON, authorizes revision of the
        already-policy-applied parent prompt. No HMB policy is loaded or
        reinjected. Original Prompt text and paired snapshots are intentionally
        not consulted. Ordinary editor execution retains its canonical edge gate.
        """
        if type(request_identity) is not _HMBWebRerenderAuthority:
            raise TypeError("Web rerender requires engine-issued authority.")
        request_identity._claim(self)
        self._hmb_assert_web_rerender_connections(request_identity.generator)
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 54000:
            raise ValueError("Web rerender prompt must contain 1 to 54000 characters.")
        media, settings = _web_rerender_snapshots(media_snapshot, generation_settings, prompt)
        native_settings = None
        gate = None
        gate_owned = False
        execution = None
        try:
            if self._hmb_shot_manager_enabled():
                getter = getattr(request_identity.generator, "_hmb_shot_channel_subscription", None)
                subscription = getter() if callable(getter) else {}
                matches = [item for item in self._hmb_agent_shot_subscriptions() if isinstance(subscription, dict)
                           and all(item.get(key) == subscription.get(key) for key in ("channel_uuid", "shot_uuid", "shot_number", "shot_name"))]
                if len(matches) != 1:
                    raise RuntimeError("Web rerender Agent Shot identity is unavailable.")
                key = self._hmb_slot_key(subscription["channel_uuid"], subscription["shot_uuid"])
                gate = self._hmb_shot_execution_locks.setdefault(key, threading.Lock())
                while not gate.acquire(blocking=False):
                    await asyncio.sleep(0.05)
                gate_owned = True
                if self._hmb_active_slot_key == key:
                    self._hmb_capture_active_slot()
                slot = self._hmb_shot_slots.get(key) or self._hmb_shot_slots.get("__hmb_default_settings__") or self._hmb_native_slot_snapshot()
                native_settings = copy.deepcopy(slot.get("values") or {})
            else:
                gate = await _acquire_agent_execution_gate(self)
                gate_owned = True
            # A queued web request may outlive an explicit remote detach.
            self._hmb_assert_web_rerender_connections(request_identity.generator)
            cancel_source = self if native_settings is None else request_identity.generator
            if not self._hmb_lifecycle_is_live() or bool(getattr(cancel_source, "is_cancellation_requested", False)):
                raise RuntimeError("Web rerender Agent is unavailable.")
            if bool(getattr(request_identity.generator, "_hmb_node_deleted", False)):
                raise RuntimeError("Web rerender Generator is unavailable.")
            execution = (_HMBWebRerenderExecution._from_owner(self, prompt, media, settings)
                         if native_settings is None else
                         _HMBWebRerenderExecution._from_owner(self, prompt, media, settings, native_settings=native_settings))
            if native_settings is not None:
                execution._hmb_web_cancel_source = request_identity.generator
            policy_identity = {"mode": "preserved_parent", "reinjected": False}
            run_id = secrets.token_hex(16)
            execution._hmb_execution_result = {"status": "running", "run_id": run_id}
            iterator = execution._run_native_agent_once()
            try:
                try:
                    step = next(iterator)
                    while True:
                        value = await _run_web_rerender_worker(execution, step)
                        step = iterator.send(value)
                except StopIteration:
                    pass
            finally:
                iterator.close()
            if not execution._hmb_lifecycle_is_live() or execution.is_cancellation_requested:
                raise asyncio.CancelledError()
            execution._secure_hmb_outputs()
            text = execution.parameter_output_values.get("output")
            if execution._hmb_last_sanitizer_status != "clean":
                raise RuntimeError(_HMB_EXECUTION_FAILED_MESSAGE)
            text = _web_rerender_instruction(text, prompt)
            return {
                "text": text,
                "run_id": run_id,
                "output_sha256": _prompt_text_sha256(text),
                "policy_identity": policy_identity,
                "observation": execution._hmb_agent_reference_observation_snapshot(),
            }
        except asyncio.CancelledError:
            raise
        except _HMBWebRerenderOutputContractError:
            raise _HMBWebRerenderOutputContractError(
                "WEB_RERENDER_OUTPUT_CONTRACT: The Agent did not return a valid final "
                "Generator instruction. No video generation was submitted."
            ) from None
        except Exception as exc:
            if str(exc) == _HMB_POLICY_UNAVAILABLE_MESSAGE or str(exc).startswith("[HMB_CONNECTION_DETACHED]"):
                raise
            code = str(getattr(execution, "_hmb_native_failure_code", "") or _hmb_native_failure_code(exc))
            raise RuntimeError(_hmb_execution_failure_message(
                code, stage=getattr(execution, "_hmb_native_failure_stage", ""))) from None
        finally:
            if execution is not None:
                execution._hmb_web_cancelled = True
                execution._clear_hmb_runtime_policy()
                execution.parameter_values.clear()
                execution.parameter_output_values.clear()
                execution._hmb_verified_prompt_source_node = None
            if gate_owned:
                gate.release()

    def validate_in_execution_environment(self) -> list[Exception] | None:
        from _hmb_connection_management import validate_worker_shot

        validate = getattr(super(), "validate_in_execution_environment", None)
        return validate_worker_shot(self, _AGENT_WIDGET_PARAMETER, validate() if callable(validate) else None)

    async def aprocess(self) -> None:
        if self._hmb_uses_native_execution():
            gate = await _acquire_agent_execution_gate(self)
            try:
                await self._hmb_aprocess_native_only()
            finally:
                gate.release()
            return
        if self._hmb_shot_manager_enabled():
            self._hmb_capture_active_slot()
            self._refresh_agent_shot_route(strict=True)
            selected = self._hmb_shot_channel_subscription()
            if not selected.get("enabled"):
                self._hmb_wait_for_shot_connection()
                return
            scope = {name: selected[name] for name in ("channel_uuid", "shot_uuid")}
            owner = self._hmb_manager_prompt_owner(**scope)
            await self._hmb_prepare_shot_document(**scope, prompt_owner=owner,
                lifecycle_generation=self._hmb_lifecycle_generation)
            return
        gate = await _acquire_agent_execution_gate(self)
        try:
            if not self._hmb_shot_channel_subscription().get("enabled"):
                self._refresh_agent_shot_route(strict=True)
                if not self._hmb_shot_channel_subscription().get("enabled"):
                    self._hmb_wait_for_shot_connection()
                    return
            await self._hmb_aprocess_locked()
            self._hmb_capture_active_slot()
        finally:
            gate.release()

    async def _hmb_aprocess_native_only(self) -> None:
        """Keep Standard execution while handling errors at this node's boundary."""
        if self._hmb_node_deleted:
            return
        self._hmb_native_inference_started = False
        self._hmb_timing_started = time.monotonic()
        self._hmb_timing_finished = None
        self._hmb_execution_stage = ""
        self._hmb_stage_durations = {}
        self._hmb_first_native_chunk_seconds = None
        self._hmb_inference_started_at = None
        self._hmb_run_policy_applied = self._hmb_run_policy_omitted = False
        self._hmb_run_project_identity = {}
        self._set_hmb_execution_result("running")
        try:
            await super().aprocess()
            if self.is_cancellation_requested:
                raise asyncio.CancelledError()
        except asyncio.CancelledError:
            self._hmb_finish_native_only_failure(
                "CANCELLED", "[HMB EXECUTION CANCELLED] Agent execution was cancelled. No new render was submitted.")
            raise
        except Exception as error:
            code = _hmb_native_failure_code(error)
            self._hmb_finish_native_only_failure(
                code, _hmb_execution_failure_message(code, stage=self._hmb_execution_stage))
            return
        self._set_hmb_execution_stage("complete")
        if self._hmb_native_inference_started:
            self._set_hmb_execution_result("succeeded")
        else:
            self._set_hmb_execution_result("created", code="AGENT_CREATED", message=_AGENT_CREATED_MESSAGE)

    def _hmb_finish_native_only_failure(self, code: str, message: str) -> None:
        if self._hmb_node_deleted:
            return
        self._set_hmb_execution_stage("complete")
        self.parameter_output_values["agent"] = {}
        self._set_visible_output(message)
        self._set_hmb_execution_result("failed", code=code, message=message)

    def _hmb_wait_for_shot_connection(self) -> None:
        self._hmb_capture_active_slot()
        self._publish_hmb_execution_block("")
        self._hmb_native_inference_started = False
        self._hmb_run_policy_applied = self._hmb_run_policy_omitted = False
        self._hmb_run_project_identity = {}
        self._hmb_reference_observation = {}
        self._set_hmb_execution_result("failed", code="SOURCE_UNAVAILABLE", message=_HMB_AGENT_SHOT_REQUIRED_MESSAGE)

    async def _hmb_aprocess_locked(self) -> None:
        """Handle this Agent's failure without canceling independent host tasks.

        The synchronous process keeps its strict error contract. Only the host
        execution boundary handles it, publishes an explicit failure, and lets
        downstream generation skip the failed data dependency before a new submission.
        """
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        self._hmb_timing_started = None
        self._hmb_timing_finished = None
        self._hmb_execution_stage = ""
        self._hmb_stage_durations = {}
        self._hmb_first_native_chunk_seconds = None
        self._hmb_native_inference_started = False
        self._hmb_native_run_completed = False
        self._hmb_native_failure_code = ""
        self._hmb_native_failure_stage = ""
        self._hmb_run_hmb_source = False
        self._hmb_run_policy_applied = False
        self._hmb_policy_omitted = False
        self._hmb_run_policy_omitted = False
        self._hmb_run_project_identity = {}
        self._set_hmb_execution_result("running")
        self._set_visible_output("")
        self.parameter_output_values["agent"] = {}
        self._last_raw_output = None
        try:
            await super().aprocess()
            if isinstance(self, _HMBAgentShotExecution) and self.is_cancellation_requested:
                raise asyncio.CancelledError()
        except asyncio.CancelledError:
            self._set_hmb_execution_stage("complete")
            if not bool(getattr(self, "_hmb_node_deleted", False)):
                message = "[HMB EXECUTION CANCELLED] Agent execution was cancelled. No new render was submitted."
                self._publish_hmb_execution_block(message)
                self._set_hmb_execution_result("failed", code="CANCELLED", message=message)
            raise  # Explicit user/host cancellation must still stop work.
        except Exception as exc:
            self._set_hmb_execution_stage("complete")
            code = str(getattr(self, "_hmb_native_failure_code", "") or _hmb_native_failure_code(exc))
            known = {
                _HMB_POLICY_UNAVAILABLE_MESSAGE: "POLICY_UNAVAILABLE",
                _HMB_PROJECT_POLICY_PENDING_MESSAGE: "PROJECT_POLICY_PENDING",
                _HMB_TOPOLOGY_UNAVAILABLE_MESSAGE: "SOURCE_UNAVAILABLE",
                _HMB_SOURCE_CONTRACT_INVALID_MESSAGE: "SOURCE_UNAVAILABLE",
            }
            if str(exc) in known:
                message, code = str(exc), known[str(exc)]
            else:
                message = _hmb_execution_failure_message(
                    code, stage=getattr(self, "_hmb_native_failure_stage", ""))
            self._publish_hmb_execution_block(message)
            self._set_hmb_execution_result("failed", code=code, message=message)
            return
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        if self._hmb_execution_result.get("status") == "failed":
            return
        if (getattr(self, "_hmb_native_run_completed", False)
                and not getattr(self, "_hmb_native_inference_started", False)):
            # Standard Agent completes its empty-prompt branch by constructing
            # an Agent object. Completion is observed at the native iterator;
            # final text never decides whether model inference actually ran.
            if not getattr(self, "_hmb_run_hmb_source", False):
                self._set_hmb_execution_result("created", code="AGENT_CREATED", message=_AGENT_CREATED_MESSAGE)
                return
            message = _hmb_execution_failure_message("EMPTY_OUTPUT")
            self._publish_hmb_execution_block(message)
            self._set_hmb_execution_result("failed", code="EMPTY_OUTPUT", message=message)
            return
        output = self.parameter_output_values.get("output")
        if not isinstance(output, str) or not output.strip() or output == _PUBLIC_OUTPUT_BLOCKED:
            code = "EMPTY_OUTPUT" if not output else "OUTPUT_UNAVAILABLE"
            message = _hmb_execution_failure_message(code) if code == "EMPTY_OUTPUT" else _PUBLIC_OUTPUT_BLOCKED
            self._publish_hmb_execution_block(message)
            self._set_hmb_execution_result("failed", code=code, message=message)
            return
        self._set_hmb_execution_result(
            "succeeded", code="NO_PROJECT_POLICY" if self._hmb_run_policy_omitted else "",
            message=_AGENT_PROJECT_POLICY_ABSENT_MESSAGE if self._hmb_run_policy_omitted else "",
        )

    def _ensure_hmb_shot_prompt_input(self) -> None:
        """Register the private, router-owned Prompt dependency port.

        The public ``prompt`` field preserves saved authoring. Values on this
        execution port are never serialized; hydration recreates the graph
        edge from the authoritative Shot identity.
        """

        try:
            existing = self.get_parameter_by_name(_AGENT_SHOT_PROMPT_INPUT_PARAMETER)
        except Exception:
            existing = None
        hidden_ui = {
            "display_name": "",
            "hide": True,
            "hide_property": True,
            "hide_label": True,
            "hide_handles": True,
            "height": 1,
            "min_height": 0,
            "max_height": 1,
            "is_full_width": True,
        }
        if existing is not None:
            try:
                existing.ui_options = {
                    **dict(getattr(existing, "ui_options", {}) or {}),
                    **hidden_ui,
                }
            except Exception:
                pass
            return
        kwargs: dict[str, Any] = {
            "name": _AGENT_SHOT_PROMPT_INPUT_PARAMETER,
            "type": "str",
            "input_types": ["str"],
            "default_value": "",
            "tooltip": "Hidden Prompt dependency for the selected production Shot.",
            "hide": True,
            "hide_property": True,
            "hide_label": True,
            "serializable": False,
            "ui_options": hidden_ui,
        }
        if ParameterMode is not None:
            kwargs["allowed_modes"] = {ParameterMode.INPUT}
        else:
            kwargs.update({
                "allow_input": True,
                "allow_property": False,
                "allow_output": False,
            })
        self.add_parameter(Parameter(**kwargs))

    @staticmethod
    def _normalize_shot_context(value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}
        required = {
            "schema",
            "version",
            "channel_uuid",
            "shot_uuid",
            "shot_number",
            "shot_name",
            "prompt_generation",
            "visible_prompt_sha256",
            "image_media_sha256",
            "video_media_sha256",
        }
        if set(value) != required:
            return {}
        if (
            value.get("schema") != _AGENT_SHOT_CONTEXT_SCHEMA
            or value.get("version") != _AGENT_SHOT_CONTEXT_VERSION
        ):
            return {}
        hashes = (
            value.get("visible_prompt_sha256"),
            value.get("image_media_sha256"),
            value.get("video_media_sha256"),
        )
        if any(not isinstance(item, str) or re.fullmatch(r"[0-9a-f]{64}", item) is None for item in hashes):
            return {}
        channel_uuid = str(value.get("channel_uuid") or "").strip()
        shot_uuid = str(value.get("shot_uuid") or "").strip()
        if not channel_uuid or not shot_uuid:
            return {}
        try:
            raw_shot_number = value.get("shot_number")
            if isinstance(raw_shot_number, bool):
                return {}
            shot_number = int(raw_shot_number)
            generation = int(value.get("prompt_generation"))
        except (TypeError, ValueError, OverflowError):
            return {}
        if not (1 <= shot_number <= 5 and generation >= 1):
            return {}
        return {
            "schema": _AGENT_SHOT_CONTEXT_SCHEMA,
            "version": _AGENT_SHOT_CONTEXT_VERSION,
            "channel_uuid": channel_uuid[:128],
            "shot_uuid": shot_uuid[:128],
            "shot_number": shot_number,
            "shot_name": " ".join(str(value.get("shot_name") or f"Shot {shot_number}").split())[:128],
            "prompt_generation": generation,
            "visible_prompt_sha256": str(hashes[0]),
            "image_media_sha256": str(hashes[1]),
            "video_media_sha256": str(hashes[2]),
        }

    @staticmethod
    def _normalize_execution_shot_binding(value: Any) -> dict[str, Any]:
        """Return one strict, instance-owned Agent subscription or no binding."""

        required = {
            "schema",
            "version",
            "participant_kind",
            "enabled",
            "channel_uuid",
            "shot_uuid",
            "shot_number",
            "shot_name",
        }
        if (
            not isinstance(value, dict)
            or set(value) != required
            or value.get("schema") != "hmb-shot-channel-subscription"
            or value.get("version") != 1
            or value.get("participant_kind") != "agent"
            or value.get("enabled") is not True
        ):
            return {}
        channel_uuid = str(value.get("channel_uuid") or "").strip()[:128]
        shot_uuid = str(value.get("shot_uuid") or "").strip()[:128]
        if not channel_uuid or not shot_uuid:
            return {}
        try:
            shot_number = int(value.get("shot_number"))
        except (TypeError, ValueError, OverflowError):
            return {}
        if not 1 <= shot_number <= 5:
            return {}
        shot_name = " ".join(
            str(value.get("shot_name") or f"Shot {shot_number}").split()
        )[:128] or f"Shot {shot_number}"
        return {
            "schema": "hmb-shot-channel-subscription",
            "version": 1,
            "participant_kind": "agent",
            "enabled": True,
            "channel_uuid": channel_uuid,
            "shot_uuid": shot_uuid,
            "shot_number": shot_number,
            "shot_name": shot_name,
        }

    def _capture_execution_shot_binding(
        self,
        verified_subscription: Any = None,
    ) -> dict[str, Any]:
        """Freeze the strict Shot selected when protected execution starts."""

        self._hmb_execution_shot_binding = {}
        binding = self._normalize_execution_shot_binding(
            self._hmb_shot_channel_subscription()
            if verified_subscription is None
            else verified_subscription
        )
        if not binding:
            raise RuntimeError("HMB Agent execution Shot identity is unavailable.")
        self._hmb_execution_shot_binding = dict(binding)
        return dict(binding)

    def _clear_execution_shot_binding(self) -> None:
        self._hmb_execution_shot_binding = {}

    def _adopt_verified_execution_shot_binding(
        self,
        verified_subscription: Any,
    ) -> dict[str, Any]:
        """Adopt a verified Shot, while preserving canonical HMB Prompt Only."""

        if verified_subscription == {}:
            self._clear_execution_shot_binding()
            return {}
        return self._capture_execution_shot_binding(verified_subscription)

    def _hmb_shot_channel_subscription(self) -> dict[str, Any]:
        if self._hmb_native_only_enabled() or bool(getattr(self, "_hmb_node_deleted", False)):
            return {
                "schema": "hmb-shot-channel-subscription",
                "version": 1,
                "participant_kind": "agent",
                "enabled": False,
                "channel_uuid": "",
                "shot_uuid": "",
                "shot_number": 1,
                "shot_name": "",
            }
        execution_binding = self._normalize_execution_shot_binding(
            getattr(self, "_hmb_execution_shot_binding", {})
        )
        if execution_binding:
            return execution_binding
        context = getattr(self, "_hmb_shot_context", {})
        if not isinstance(context, dict):
            context = {}
        shot = {}
        widget_authoritative = False
        try:
            parameter = _parameter_by_name(self, _AGENT_WIDGET_PARAMETER)
            if parameter is None:
                raise LookupError(_AGENT_WIDGET_PARAMETER)
            try:
                raw = super().get_parameter_value(_AGENT_WIDGET_PARAMETER)
            except Exception:
                raw = getattr(parameter, "default_value", None)
            if isinstance(raw, dict) and isinstance(raw.get("shot"), dict):
                shot = raw["shot"]
                widget_authoritative = True
        except Exception:
            pass
        channel_uuid = str(
            (
                shot.get("channel_uuid")
                if widget_authoritative
                else context.get("channel_uuid")
            )
            or ""
        )[:128]
        shot_uuid = str(
            (
                shot.get("shot_uuid")
                if widget_authoritative
                else context.get("shot_uuid")
            )
            or ""
        )[:128]
        bound = bool(channel_uuid and shot_uuid)
        try:
            number = max(
                1,
                min(
                    5,
                    int(
                        (shot.get("number") if widget_authoritative else context.get("shot_number"))
                        or 1
                    ),
                ),
            )
        except (TypeError, ValueError, OverflowError):
            number = 1
        name = (
            " ".join(
                str(
                    (shot.get("name") if widget_authoritative else context.get("shot_name"))
                    or f"Shot {number}"
                ).split()
            )[:128]
            if bound
            else ""
        )
        return {
            "schema": "hmb-shot-channel-subscription",
            "version": 1,
            "participant_kind": "agent",
            "enabled": bound,
            "channel_uuid": channel_uuid if bound else "",
            "shot_uuid": shot_uuid if bound else "",
            "shot_number": number if bound else 1,
            "shot_name": name,
        }

    @hmb_binding_mutation
    def _hmb_clear_shot_routing_catalog(
        self, reason: str = "publisher_unavailable"
    ) -> dict[str, Any]:
        """Wait for a registered Shot while preserving saved Agent results."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return self._hmb_shot_channel_subscription()

        self._hmb_shot_catalog_snapshot = {}
        self._hmb_restored_shot_row_catalog = {}
        self._hmb_shot_context = {}
        self._clear_execution_shot_binding()
        self._hmb_shot_route_status = {
            "ok": False,
            "code": str(reason or "publisher_unavailable")[:128],
        }
        try:
            parameter = _parameter_by_name(self, _AGENT_WIDGET_PARAMETER)
            if parameter is None:
                raise LookupError(_AGENT_WIDGET_PARAMETER)
            try:
                current_ui = super().get_parameter_value(
                    _AGENT_WIDGET_PARAMETER
                )
            except Exception:
                current_ui = getattr(parameter, "default_value", None)
            next_ui = self._hmb_widget_value()
            if current_ui != next_ui:
                self._hmb_shot_clear_syncing = True
                try:
                    self.set_parameter_value(_AGENT_WIDGET_PARAMETER, next_ui)
                    parameter.default_value = next_ui
                finally:
                    self._hmb_shot_clear_syncing = False
        except Exception:
            self._hmb_shot_clear_syncing = False
        self._set_native_prompt_preview("", enabled=False)
        return self._hmb_shot_channel_subscription()

    def _hmb_initialize_start_mode(self):
        if getattr(self, "_hmb_start_mode_decided", False) or getattr(self, "_hmb_node_deleted", False):
            return
        from _hmb_shot_routing import KIND_AGENT, KIND_IMAGE_ASSET, _same_flow_nodes, _subscription_for
        flow, nodes = _same_flow_nodes(self)
        if not flow or self not in nodes:
            return
        self._hmb_start_mode_decided = True
        current = self._native_parameter_value(_AGENT_WIDGET_PARAMETER, {}) or {}
        if self._hmb_native_only_enabled():
            return
        # Registration may run after a first catalog broadcast. Only the
        # first new Agent in this exact flow may follow that broadcast.
        # Saved modes are decided independently by the initial_setup replay.
        for node in nodes:
            if node is self:
                break
            subscription = _subscription_for(node)
            if subscription and subscription.kind == KIND_AGENT:
                self._hmb_edit.waiting_for_catalog = False
                self.set_parameter_value(_AGENT_WIDGET_PARAMETER, {**current, "execution_mode": "only", "shot": {}})
                return
        if (current.get("shot") or {}).get("shot_uuid"):
            return
        for node in nodes:
            if node is not self:
                subscription = _subscription_for(node)
                if subscription and subscription.kind == KIND_IMAGE_ASSET:
                    return
        self.set_parameter_value(_AGENT_WIDGET_PARAMETER, {**current, "execution_mode": "only", "shot": {}})
        self._hmb_edit.waiting_for_catalog = True

    def _hmb_post_registration_shot_discovery(self) -> None:
        """Discover an already-running Prompt Shot for a newly added Agent."""

        self._hmb_initialize_start_mode()
        # Unified managers discover the existing same-flow catalog even when
        # legacy independent-Agent autoclaim is intentionally disabled.
        if (
            bool(getattr(self, "_hmb_node_deleted", False))
            or (not self._hmb_shot_manager_enabled() and not bool(
                getattr(self, "_hmb_initial_shot_autoclaim_pending", False)
            ))
        ):
            return
        self._refresh_agent_shot_route()
        self._refresh_routed_prompt_preview()
        self._hmb_post_hydration_state_restore()

    def _hmb_post_hydration_state_restore(self) -> None:
        """Normalize saved root order on the existing registered next-turn seam.

        SDK initial_setup restores native values and root element order without
        calling after_value_set. A byte-identical catalog ACK need not rewrite
        the header, but the selected row must already own the one native body.
        """
        self._hmb_initialize_start_mode()
        if (not bool(getattr(self, "_hmb_node_deleted", False))
                and bool(getattr(self, "_hmb_shot_catalog_snapshot", {}).get("shots"))):
            self._hmb_layout_shot_editor()
            self._hmb_refresh_analysis_model()

    def _hmb_restore_current_ui(self) -> None:
        """Replay the existing header and row views without switching slots or running the Agent."""
        if getattr(self, "_hmb_node_deleted", False):
            return
        from _hmb_shot_routing import publish_source_widget_view

        raw = self._native_parameter_value(_AGENT_WIDGET_PARAMETER, {})
        if not isinstance(raw, dict):
            return
        self._hmb_layout_shot_editor()
        header = self._hmb_widget_value(raw.get("shot"), raw.get("shot_catalog"),
                                        raw.get("execution_phase", ""), self._hmb_shot_manager_enabled())
        publish_source_widget_view(self, _AGENT_WIDGET_PARAMETER, header)
        for number in range(1, 6):
            name = _AGENT_SHOT_ROW_PREFIX + str(number)
            publish_source_widget_view(self, name, self._native_parameter_value(name, {}))
        self.emit_parameter_changes()

    def _hmb_prepare_initial_shot_selection(self, shot_uuid: Any = "") -> None:
        """Capture one unambiguous existing Prompt UUID before catalog adoption."""

        if not bool(
            getattr(self, "_hmb_initial_shot_autoclaim_pending", False)
        ):
            return
        current = self._hmb_shot_channel_subscription()
        if current.get("enabled"):
            self._hmb_initial_shot_autoclaim_pending = False
            self._hmb_initial_shot_preferred_uuid = ""
            return
        self._hmb_initial_shot_preferred_uuid = str(shot_uuid or "").strip()[:128]

    def _hmb_available_agent_shot_catalog(
        self,
        snapshot: Any,
        current_shot: Any = None,
    ) -> dict[str, Any]:
        """Expose only Prompt-owned Shots not claimed by another Agent.

        ImageAsset owns the signed five-Shot catalog, but Agent can execute a
        remote Shot only when one exact Prompt node owns that UUID.  Projecting
        the catalog through the live same-flow Prompt subscriptions keeps the
        selector useful and prevents options that would immediately fail with
        ``prompt_unavailable``.  This Agent's current Shot stays visible while
        another Agent cannot claim it.
        """

        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("shots"), list):
            return {}
        if self._hmb_shot_manager_enabled():
            return _agent_widget_shot_catalog(snapshot)
        channel_uuid = str(snapshot.get("channel_uuid") or "")
        current = (
            current_shot
            if isinstance(current_shot, dict)
            else self._hmb_shot_channel_subscription()
        )
        claimed: set[str] = set()
        prompt_owned: set[str] = set()
        try:
            from _hmb_shot_routing import _same_flow_nodes

            _flow_name, nodes = _same_flow_nodes(self)
        except Exception:
            nodes = []
        for candidate in nodes:
            if candidate is self or bool(getattr(candidate, "_hmb_node_deleted", False)):
                continue
            getter = getattr(candidate, "_hmb_shot_channel_subscription", None)
            if not callable(getter):
                continue
            try:
                subscription = getter()
            except Exception:
                continue
            if not isinstance(subscription, dict):
                continue
            participant_kind = str(
                subscription.get("participant_kind") or ""
            )
            subscription_uuid = str(subscription.get("shot_uuid") or "")
            if (
                subscription.get("enabled")
                and subscription.get("channel_uuid") == channel_uuid
                and subscription_uuid
            ):
                if participant_kind == "prompt":
                    prompt_owned.add(subscription_uuid)
                elif participant_kind == "agent":
                    claimed.add(subscription_uuid)
        # One real Prompt manager owns a document for each declared Shot, even
        # while its single visible editor is displaying a different UUID. The
        # resolver retains registered same-flow identity and ambiguity checks;
        # ordinary individual Prompt/Agent ownership remains unchanged.
        try:
            from _hmb_shot_routing import resolve_shot_prompt_owner
            for item in snapshot["shots"]:
                shot_uuid = str(item.get("shot_uuid") or "")
                owner = resolve_shot_prompt_owner(self, channel_uuid=channel_uuid, shot_uuid=shot_uuid)
                if _is_prompt_shot_manager(owner):
                    prompt_owned.add(shot_uuid)
        except Exception:
            pass
        current_uuid = (
            str(current.get("shot_uuid") or "")
            if current.get("channel_uuid") == channel_uuid
            else ""
        )
        shots = [
            dict(item)
            for item in snapshot["shots"]
            if isinstance(item, dict)
            and str(item.get("shot_uuid") or "") in prompt_owned
            and (
                str(item.get("shot_uuid") or "") not in claimed
                or str(item.get("shot_uuid") or "") == current_uuid
            )
        ]
        return {**snapshot, "shots": shots} if shots else {}

    def _hmb_reject_duplicate_shot_selection(
        self, reason: str = "duplicate_agent_shot"
    ) -> dict[str, Any]:
        """Return this Agent to Only while retaining its validated Shot list."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return self._hmb_shot_channel_subscription()
        self._hmb_shot_context = {}
        self._clear_execution_shot_binding()
        self._hmb_initial_shot_autoclaim_pending = False
        self._hmb_initial_shot_preferred_uuid = ""
        self._hmb_shot_route_status = {
            "ok": False,
            "code": str(reason or "duplicate_agent_shot")[:128],
        }
        try:
            parameter = _parameter_by_name(self, _AGENT_WIDGET_PARAMETER)
            if parameter is None:
                raise LookupError(_AGENT_WIDGET_PARAMETER)
            catalog = self._hmb_available_agent_shot_catalog(
                self._hmb_shot_catalog_snapshot,
                {},
            )
            next_ui = self._hmb_widget_value({}, catalog)
            self._hmb_shot_clear_syncing = True
            try:
                self.set_parameter_value(_AGENT_WIDGET_PARAMETER, next_ui)
                parameter.default_value = next_ui
            finally:
                self._hmb_shot_clear_syncing = False
        except Exception:
            self._hmb_shot_clear_syncing = False
        self._set_native_prompt_preview("", enabled=False)
        return self._hmb_shot_channel_subscription()

    @hmb_binding_mutation
    def _hmb_reconcile_shot_routing(self, snapshot: Any) -> None:
        """Adopt only the compact active-shot identity from an ImageAsset catalog."""
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        # Router delivery is a trust boundary.  Returning silently on malformed
        # input made the central reconciler report success while this Agent kept
        # a stale selector and hidden edge.  Validate before touching any local
        # state and raise so the router can mark this participant
        # ``catalog_rejected`` and clear its managed dependencies.
        snapshot = _strict_agent_shot_catalog(snapshot)
        if (
            not isinstance(snapshot, dict)
            or set(snapshot) != {
                "schema",
                "version",
                "publisher_instance_uuid",
                "channel_uuid",
                "generation",
                "metadata_sha256",
                "shots",
            }
            or snapshot.get("schema") != "hmb-shot-routing-catalog"
            or snapshot.get("version") != 1
        ):
            return
        publisher_uuid = str(snapshot.get("publisher_instance_uuid") or "")
        channel_uuid = str(snapshot.get("channel_uuid") or "")
        shots = snapshot.get("shots")
        if (
            not publisher_uuid
            or len(publisher_uuid) > 128
            or publisher_uuid != publisher_uuid.strip()
            or not channel_uuid
            or len(channel_uuid) > 128
            or channel_uuid != channel_uuid.strip()
            or not isinstance(snapshot.get("generation"), int)
            or isinstance(snapshot.get("generation"), bool)
            or not 1 <= snapshot["generation"] <= (1 << 53) - 1
            or not isinstance(shots, list)
            or not 1 <= len(shots) <= 5
            or any(
                not isinstance(item, dict)
                or set(item) != {"shot_uuid", "number", "name", "revision"}
                or not isinstance(item.get("shot_uuid"), str)
                or not item["shot_uuid"]
                or len(item["shot_uuid"]) > 128
                or item["shot_uuid"] != item["shot_uuid"].strip()
                or not isinstance(item.get("number"), int)
                or isinstance(item.get("number"), bool)
                or not 1 <= item["number"] <= 5
                or not isinstance(item.get("revision"), int)
                or isinstance(item.get("revision"), bool)
                or not 0 <= item["revision"] <= (1 << 53) - 1
                or not isinstance(item.get("name"), str)
                or not item["name"]
                or len(item["name"]) > 128
                or item["name"] != " ".join(item["name"].split())
                for item in shots
            )
            or len({str(item["shot_uuid"]) for item in shots}) != len(shots)
            or len({int(item["number"]) for item in shots}) != len(shots)
            or sorted(int(item["number"]) for item in shots)
            != list(range(1, len(shots) + 1))
        ):
            return
        catalog_document = {
            "channel_uuid": channel_uuid,
            "generation": snapshot["generation"],
            "shots": shots,
        }
        canonical = json.dumps(
            catalog_document,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        if not hmac.compare_digest(
            str(snapshot.get("metadata_sha256") or "").casefold(),
            hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        ):
            return
        previous = getattr(self, "_hmb_shot_catalog_snapshot", None)
        if isinstance(previous, dict) and previous.get("channel_uuid") == channel_uuid:
            previous_generation = int(previous.get("generation") or 0)
            if snapshot["generation"] < previous_generation:
                return
            if (
                snapshot["generation"] == previous_generation
                and snapshot["metadata_sha256"]
                != previous.get("metadata_sha256")
            ):
                return
        self._hmb_shot_catalog_snapshot = {
            "schema": snapshot["schema"],
            "version": snapshot["version"],
            "publisher_instance_uuid": publisher_uuid,
            "channel_uuid": channel_uuid,
            "generation": snapshot["generation"],
            "metadata_sha256": snapshot["metadata_sha256"],
            "shots": [dict(item) for item in shots],
        }
        self._hmb_restored_shot_row_catalog = {}
        if self._hmb_edit.waiting_for_catalog:
            self._hmb_edit.waiting_for_catalog = False
            if not any(self._native_parameter_value(key, "") for key in ("prompt", "output", "additional_context")):
                current_ui = self._native_parameter_value(_AGENT_WIDGET_PARAMETER, {}) or {}
                self.set_parameter_value(_AGENT_WIDGET_PARAMETER, {**current_ui, "execution_mode": "shot"})
        current = self._hmb_shot_channel_subscription()
        selected = next(
            (item for item in shots if isinstance(item, dict) and str(item.get("shot_uuid") or "") == current["shot_uuid"]),
            None,
        )
        initial_autoclaim = bool(
            selected is None
            and not current.get("channel_uuid")
            and not current.get("shot_uuid")
            and getattr(self, "_hmb_initial_shot_autoclaim_pending", False)
            and getattr(self, "_hmb_initial_shot_preferred_uuid", "")
        )
        if initial_autoclaim:
            preferred_uuid = str(
                getattr(self, "_hmb_initial_shot_preferred_uuid", "") or ""
            )
            selected = next(
                (
                    item
                    for item in shots
                    if isinstance(item, dict)
                    and str(item.get("shot_uuid") or "") == preferred_uuid
                ),
                None,
            )
        if self._hmb_shot_manager_enabled() and selected is None and shots:
            selected = self._hmb_binding_page(self._hmb_shot_catalog_snapshot)
        if isinstance(selected, dict):
            try:
                number = max(1, min(5, int(selected.get("number") or 1)))
            except (TypeError, ValueError, OverflowError):
                return
            shot = {
                "channel_uuid": channel_uuid,
                "shot_uuid": str(selected.get("shot_uuid") or "")[:128],
                "number": number,
                "name": " ".join(
                    str(selected.get("name") or f"Shot {number}").split()
                )[:128],
            }
            if not shot["shot_uuid"]:
                return
            if initial_autoclaim:
                self._hmb_initial_shot_autoclaim_pending = False
                self._hmb_initial_shot_preferred_uuid = ""
        else:
            # Leave the recipient unbound while showing the remaining choices.
            shot = {
                "channel_uuid": "",
                "shot_uuid": "",
                "number": 1,
                "name": "",
            }
        try:
            parameter = _parameter_by_name(self, _AGENT_WIDGET_PARAMETER)
            if parameter is None:
                raise LookupError(_AGENT_WIDGET_PARAMETER)
            try:
                current_ui = super().get_parameter_value(_AGENT_WIDGET_PARAMETER)
            except Exception:
                current_ui = getattr(parameter, "default_value", None)
            next_ui = self._hmb_widget_value(
                shot,
                self._hmb_available_agent_shot_catalog(
                    self._hmb_shot_catalog_snapshot
                ),
            )
            if current_ui != next_ui:
                self._hmb_shot_catalog_syncing = True
                try:
                    # Separate the five-row catalog from the native editor's
                    # active identity. A sibling rename/renumber or watermark
                    # ACK must not republish the whole header/native form.
                    # Keep the saved backend catalog current; the layout below
                    # emits only the row parameters whose values changed.
                    header_changed = not isinstance(current_ui, dict) or any(
                        current_ui.get(key) != next_ui.get(key)
                        for key in ("shot", "execution_phase", "shot_editor_expanded", "shot_manager")
                    )
                    self.set_parameter_value(_AGENT_WIDGET_PARAMETER, next_ui, emit_change=header_changed)
                    parameter.default_value = next_ui
                finally:
                    self._hmb_shot_catalog_syncing = False
            else:
                # The SDK may restore the header before a live catalog exists.
                # Its first identical canonical ACK still completes layout;
                # later ACKs retain every native element in the same place.
                self._hmb_layout_shot_editor()
        except Exception:
            self._hmb_shot_catalog_syncing = False
            pass

    def _hmb_shot_routing_status(self, value: Any) -> None:
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        if isinstance(value, dict):
            self._hmb_shot_route_status = dict(value)

    def _refresh_agent_shot_route(self, *, strict: bool = False) -> dict[str, Any]:
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return {"ok": False, "code": "deleted", "changed": 0}
        try:
            enabled = bool(self._hmb_shot_channel_subscription().get("enabled"))
        except Exception:
            enabled = False
        try:
            from _hmb_shot_routing import reconcile_shot_routing

            result = reconcile_shot_routing(self)
        except Exception:
            if strict and enabled:
                raise RuntimeError("HMB Agent Shot routing is unavailable.") from None
            return {"ok": False, "code": "unavailable", "changed": 0}
        if strict and enabled:
            if not isinstance(result, dict):
                raise RuntimeError("HMB Agent Shot routing is incomplete.")
            prefix = str(getattr(self, "name", "") or "") + ":"
            failures = result.get("failures")
            own_failures = [
                str(item)
                for item in (
                    failures if isinstance(failures, (list, tuple)) else ()
                )
                if str(item).startswith(prefix)
            ]
            if own_failures:
                raise RuntimeError("HMB Agent Shot routing is incomplete.")
        return result if isinstance(result, dict) else {
            "ok": False,
            "code": "invalid_result",
            "changed": 0,
        }

    def _hmb_prompt_manager_document(self, source, *, subscription=None):
        if not _is_prompt_shot_manager(source):
            raise RuntimeError("HMB Prompt manager is unavailable.")
        selected = self._normalize_execution_shot_binding(subscription or self._hmb_shot_channel_subscription())
        if not selected:
            raise RuntimeError("HMB Agent Shot identity is unavailable.")
        previous_source = getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
        try:
            if not _is_direct_hmb_prompt_library_connection(self) or getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None) is not source:
                raise RuntimeError("HMB Prompt manager connection is invalid.")
            from _hmb_shot_routing import resolve_shot_prompt_owner
            if resolve_shot_prompt_owner(self, channel_uuid=selected["channel_uuid"], shot_uuid=selected["shot_uuid"]) is not source:
                raise RuntimeError("HMB Prompt manager Shot owner is invalid.")
            read = getattr(source, "_hmb_prompt_document_for_agent_run", source._hmb_prompt_shot_document)
            document = read(channel_uuid=selected["channel_uuid"], shot_uuid=selected["shot_uuid"])
            view = _FrozenHMBPromptShotSource(source, document, selected)
            setattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, view)
            _paired_machine_prompt(self, view.visible_prompt)
            view._hmb_project_identity()
            self._hmb_ack_received_prompt_document(source, selected, document, received_prompt=view.visible_prompt)
            return view
        finally:
            setattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, previous_source)

    def _hmb_prompt_manager_view(self, source, *, subscription=None):
        """Read a prepared public page without building an execution document.

        The Prompt owns invalidation/preparation when authored inputs change.
        A page miss is deliberately not a reason to compile on the Agent's
        selection callback. Execution continues to use the independently
        verified document/snapshot path above, never this display cache.
        """
        if not _is_prompt_shot_manager(source) or bool(getattr(source, "_hmb_node_deleted", False)):
            return None
        selected = self._normalize_execution_shot_binding(subscription or self._hmb_shot_channel_subscription())
        getter = getattr(source, "_hmb_prompt_shot_view", None)
        if not selected or not callable(getter):
            return None
        try:
            value = getter(channel_uuid=selected["channel_uuid"], shot_uuid=selected["shot_uuid"])
        except Exception:
            # A temporarily unavailable display cache must not erase the
            # selected Shot's already preserved native form.
            return None
        if not isinstance(value, dict) or not isinstance(value.get("visible_prompt"), str):
            return None
        identity = value.get("subscription")
        if (not isinstance(identity, dict) or any(identity.get(key) != selected[key]
                for key in ("channel_uuid", "shot_uuid"))):
            return None
        return value

    def _hmb_fill_missing_display_pages(self, source, *, added=None):
        """Publish only ready presentation rows, even when the active page is pending."""
        pages = getattr(source, "_hmb_prompt_shot_views", None)
        if (not pages or getattr(self, "lock", False) or getattr(self, "_hmb_node_deleted", False)
                or getattr(self, "_hmb_layout_syncing", False) or not self._hmb_shot_manager_enabled()
                or getattr(self, "_hmb_manual_rebind", {}).get("required")):
            return
        selected = self._hmb_shot_channel_subscription()
        channel = selected.get("channel_uuid")
        catalog = getattr(self, "_hmb_shot_catalog_snapshot", {}) or {}
        if not (selected.get("enabled") and channel and channel == catalog.get("channel_uuid")
                and any(item["shot_uuid"] == selected.get("shot_uuid") for item in catalog.get("shots", ()))):
            return
        for item in catalog["shots"]:
            shot = item["shot_uuid"]
            key = f"{channel}/{shot}"
            if key not in pages or (added is not None and key not in added):
                continue
            row = self._native_parameter_value(_AGENT_SHOT_ROW_PREFIX + str(item["number"]), {})
            identity = row.get("shot", {})
            if (row.get("routing_pending") or row.get("display_page") is not None
                    or identity.get("channel_uuid") != channel or identity.get("shot_uuid") != shot):
                continue
            if self._hmb_prompt_display_owner() is not source:
                return
            page = self._hmb_prompt_manager_view(source, subscription={
                **selected, "shot_uuid": shot, "shot_number": item["number"], "shot_name": item["name"]})
            if page is not None:
                # The editor diffs all five rows in one pass. Do not replay
                # SHOT_PROMPT_IN, select a slot, or touch any execution state.
                self._hmb_request_editor_layout()
                return

    def _hmb_prompt_display_owner(self):
        """Get the direct registered Prompt for presentation, without a DAG scan.

        Run retains the full same-flow ownership resolver. A display read only
        needs the current canonical edge and a prepared exact-UUID public view;
        enumerating all Prompt subscriptions here would parse all five pages.
        """
        if not _is_direct_hmb_prompt_library_connection(self):
            return None
        source = getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
        return source if (_is_prompt_shot_manager(source)
            and not bool(getattr(source, "_hmb_node_deleted", False))) else None


    def _hmb_revalidate_prompt_manager_owner(self):
        view = getattr(self, _FROZEN_PROMPT_SHOT_ATTRIBUTE, None)
        if view is None:
            return
        owner = getattr(self, _REGISTERED_PROMPT_OWNER_ATTRIBUTE, None)
        try:
            if owner is None or bool(getattr(owner, "_hmb_node_deleted", False)):
                raise RuntimeError("HMB Prompt manager was removed.")
            if not _is_direct_hmb_prompt_library_connection(self) or getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None) is not owner:
                raise RuntimeError("HMB Prompt manager connection changed.")
            from _hmb_shot_routing import resolve_shot_prompt_owner
            shot = view._hmb_shot_channel_subscription()
            if resolve_shot_prompt_owner(self, channel_uuid=shot["channel_uuid"], shot_uuid=shot["shot_uuid"]) is not owner:
                raise RuntimeError("HMB Prompt manager Shot owner changed.")
        finally:
            setattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, view)


    def _assert_exact_prompt_shot_route(self) -> dict[str, Any]:
        """Return the Agent identity only after its exact Prompt route is verified."""

        subscription = self._hmb_shot_channel_subscription()
        source_node = getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
        if _is_prompt_shot_manager(source_node):
            verified = self._normalize_execution_shot_binding(subscription)
            if not verified:
                raise RuntimeError("HMB Agent Shot identity is invalid.")
            for participant in (self, source_node):
                status = getattr(participant, "_hmb_shot_route_status", None)
                if not isinstance(status, dict) or status.get("ok") is not True or status.get("code") != "ready":
                    raise RuntimeError("HMB Prompt manager Shot routing is not ready.")
            view = self._hmb_prompt_manager_document(source_node, subscription=verified)
            setattr(self, _REGISTERED_PROMPT_OWNER_ATTRIBUTE, source_node)
            setattr(self, _FROZEN_PROMPT_SHOT_ATTRIBUTE, view)
            setattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, view)
            return verified
        getter = getattr(source_node, "_hmb_shot_channel_subscription", None)
        try:
            source_subscription = getter() if callable(getter) else None
        except Exception as exc:
            raise RuntimeError("HMB Prompt Shot identity is unavailable.") from exc
        exact_fields = (
            "channel_uuid",
            "shot_uuid",
            "shot_number",
            "shot_name",
        )
        if not isinstance(source_subscription, dict):
            raise RuntimeError("HMB Prompt Shot identity is unavailable.")
        if source_subscription.get("participant_kind") != "prompt":
            raise RuntimeError("HMB Prompt Shot identity is invalid.")
        source_enabled = bool(source_subscription.get("enabled"))
        agent_enabled = bool(subscription.get("enabled"))
        if source_enabled != agent_enabled:
            raise RuntimeError("HMB Prompt and Agent Shot identities do not match.")
        if not agent_enabled:
            raise RuntimeError("HMB Agent requires an ImageAsset-managed Shot.")
        verified_subscription = HMBAgentLibrary._normalize_execution_shot_binding(
            subscription
        )
        if not verified_subscription:
            raise RuntimeError("HMB Agent Shot identity is invalid.")
        status = getattr(self, "_hmb_shot_route_status", None)
        if (
            not isinstance(status, dict)
            or not status.get("ok")
            or str(status.get("code") or "") != "ready"
            or any(
                source_subscription.get(key) != subscription.get(key)
                for key in exact_fields
            )
        ):
            raise RuntimeError("HMB Agent Shot routing is not ready.")
        source_status = getattr(source_node, "_hmb_shot_route_status", None)
        if (
            not isinstance(source_status, dict)
            or not source_status.get("ok")
            or str(source_status.get("code") or "") != "ready"
        ):
            raise RuntimeError("HMB Prompt Shot routing is not ready.")
        routed_prompt = self._native_parameter_value(
            _AGENT_SHOT_PROMPT_INPUT_PARAMETER,
            "",
        )
        if not str(getattr(routed_prompt, "value", routed_prompt) or ""):
            raise RuntimeError("HMB Prompt Shot value is unavailable.")
        return verified_subscription

    def _native_parameter_value(self, name: str, default: Any = "") -> Any:
        """Read a native value without the protected-runtime prompt override."""

        try:
            return super().get_parameter_value(name)
        except Exception:
            parameter = _parameter_by_name(self, name)
            return getattr(parameter, "default_value", default) if parameter else default

    def _matches_active_private_runtime_prompt(self, value: Any) -> bool:
        """Match only this execution's exact private prompt bytes.

        Content markers alone are not sufficient: an Only-mode user is free to
        author text that happens to resemble the HMB machine envelope.
        """

        runtime_prompt = str(getattr(self, "_hmb_runtime_prompt", "") or "")
        candidate = str(getattr(value, "value", value) or "")
        return bool(
            runtime_prompt
            and candidate
            # compare_digest only accepts ASCII strings. Compare exact bytes
            # so restoring a Korean prompt cannot interrupt widget hydration.
            and hmac.compare_digest(candidate.encode("utf-8"), runtime_prompt.encode("utf-8"))
        )

    def _set_native_prompt_preview(self, value: Any, *, enabled: bool) -> None:
        """Show the routed Prompt document without changing HMB execution input.

        The hidden SHOT_PROMPT_IN edge remains the authority used by process().
        The public prompt field is a reversible display mirror: entering Shot
        mode saves the user's Only-mode prompt, and leaving restores it unless
        the user deliberately edited the public field while the mirror was up.
        """

        if bool(getattr(self, "_hmb_node_deleted", False)) or bool(
            getattr(self, "_hmb_prompt_preview_syncing", False)
        ):
            return
        preview = str(value or "") if enabled else ""
        current = str(
            self._native_parameter_value(_AGENT_PROMPT_INPUT_PARAMETER, "") or ""
        )
        active = bool(getattr(self, "_hmb_prompt_preview_active", False))
        previous_preview = str(
            getattr(self, "_hmb_prompt_preview_value", "") or ""
        )
        current_is_private = self._matches_active_private_runtime_prompt(current)
        target = current
        if preview:
            if not active:
                # A restored workflow can already contain the last mirrored
                # value.  Do not mistake that value for the user's manual
                # Only-mode prompt.
                self._hmb_prompt_before_preview = (
                    "" if current == preview or current_is_private else current
                )
            elif not self._hmb_prompt_mirror_matches(current, previous_preview,
                    _parameter_by_name(self, _AGENT_PROMPT_INPUT_PARAMETER)) and not current_is_private:
                # Preserve a deliberate edit made while the Shot was active.
                self._hmb_prompt_before_preview = current
            target = preview
            self._hmb_prompt_preview_active = True
            self._hmb_prompt_preview_value = preview
        else:
            if active and (current == previous_preview or current_is_private):
                target = str(
                    getattr(self, "_hmb_prompt_before_preview", "") or ""
                )
            elif current_is_private:
                target = ""
            self._hmb_prompt_preview_active = False
            self._hmb_prompt_preview_value = ""
            self._hmb_prompt_before_preview = ""

        if target == current or _parameter_by_name(
            self, _AGENT_PROMPT_INPUT_PARAMETER
        ) is None:
            return
        self._hmb_prompt_preview_syncing = True
        try:
            self.set_parameter_value(_AGENT_PROMPT_INPUT_PARAMETER, target)
        finally:
            self._hmb_prompt_preview_syncing = False

    def _hmb_prompt_mirror_matches(self, current: Any, previous: str, parameter: Any) -> bool:
        if current == previous:
            return True
        # Standard Agent stores the converter's value (which trims text).
        convert = getattr(super(), "_convert_value", None)
        return parameter is not None and callable(convert) and current == convert(parameter, previous)

    def _hmb_refresh_retained_prompt_binding(self, source_node: Any) -> bool:
        """Refresh the exact retained Prompt while preserving a native draft."""
        if not _is_direct_hmb_prompt_library_connection(self) or source_node is not getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None):
            return False
        current = self._native_parameter_value(_AGENT_PROMPT_INPUT_PARAMETER, "")
        if current:
            previous = getattr(self, "_hmb_prompt_preview_value", "")
            parameter = _parameter_by_name(self, _AGENT_PROMPT_INPUT_PARAMETER)
            if not previous or not self._hmb_prompt_mirror_matches(current, previous, parameter):
                return True  # The exact connection is valid; retain the authored editor.
        return self._hmb_hydrate_shot_prompt_from_source(source_node, _HMB_PROMPT_OUTPUT_PARAMETER)

    @staticmethod
    def _hmb_analysis_preview_text(value: str, owner: Any, selected: dict) -> str:
        if not value or owner is None or not selected.get("enabled"):
            return value
        from _hmb_analysis_delivery import analysis_originals

        try:
            originals = analysis_originals(owner, channel_uuid=selected["channel_uuid"],
                                           shot_uuid=selected["shot_uuid"], preview=True)
        except (RuntimeError, ValueError, TypeError, KeyError):
            return value
        return _hmb_analysis_public_source_preview(value, originals)

    def _hmb_refresh_analysis_source_preview(self, source_node: Any, *, channel_uuid: str, shot_uuid: str) -> bool:
        """Update the owned public mirror through one native parameter event."""
        if (source_node is not None and source_node is getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
                and not getattr(self, "lock", False)):
            self._hmb_notify_shot_preview(channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        if (getattr(self, "_hmb_node_deleted", False) or getattr(self, "lock", False)
                or not getattr(self, "_hmb_prompt_preview_active", False)
                or getattr(self, "_hmb_prompt_preview_syncing", False)
                or getattr(self, "_hmb_prompt_preview_hydration_pending", False)
                or getattr(self, "_hmb_slot_switching", False)
                or getattr(self, "_hmb_manual_rebind", {}).get("required")
                or getattr(self, "_hmb_manual_rebind_hydration_pending", False)
                or getattr(self, "_hmb_manual_rebind_committing", False)
                or getattr(self, "_hmb_manual_rebind_inflight", False)
                or source_node is not getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)):
            return False
        selected = self._hmb_shot_channel_subscription()
        scope = {"channel_uuid": channel_uuid, "shot_uuid": shot_uuid}
        if (not selected.get("enabled") or any(selected.get(key) != value for key, value in scope.items())
                or self._hmb_slot_key(**scope) != getattr(self, "_hmb_active_slot_key", None)):
            return False
        previous = getattr(self, "_hmb_prompt_preview_value", "")
        current = self._native_parameter_value(_AGENT_PROMPT_INPUT_PARAMETER, "")
        parameter = _parameter_by_name(self, _AGENT_PROMPT_INPUT_PARAMETER)
        if not previous or parameter is None or not self._hmb_prompt_mirror_matches(current, previous, parameter):
            return False
        read_cache = getattr(source_node, "_hmb_analysis_preview_view", None)
        view = read_cache(**scope) if callable(read_cache) else {}
        identity = view.get("subscription") if isinstance(view, dict) else None
        if not isinstance(identity, dict) or any(identity.get(key) != value for key, value in scope.items()):
            return False
        visible = view.get("visible_prompt")
        if not isinstance(visible, str) or not visible:
            return False
        preview = self._hmb_analysis_preview_text(visible, source_node, selected)
        emit = getattr(self, "_emit_parameter_lifecycle_event", None)
        if preview == previous or not callable(emit):
            return False
        if self._native_parameter_value(_AGENT_PROMPT_INPUT_PARAMETER, "") != current:
            return False
        self._hmb_prompt_preview_syncing = True
        try:
            # Initial setup skips native edit callbacks and Shot slot capture.
            # Keep the existing element ID and publish only its display value.
            super().set_parameter_value(_AGENT_PROMPT_INPUT_PARAMETER, preview, initial_setup=True, emit_change=False)
            self._hmb_prompt_preview_value = preview
            emit(parameter)
        finally:
            self._hmb_prompt_preview_syncing = False
        return True

    def _public_prompt_value_after_private_echo(self, value: Any) -> Any:
        """Replace a host echo of the private runtime envelope with safe UI text."""

        if not self._matches_active_private_runtime_prompt(value):
            return value
        candidates = (
            getattr(self, "_hmb_prompt_preview_value", ""),
            self._native_parameter_value(_AGENT_SHOT_PROMPT_INPUT_PARAMETER, ""),
            getattr(self, "_hmb_prompt_before_preview", ""),
            self._native_parameter_value(_AGENT_PROMPT_INPUT_PARAMETER, ""),
        )
        for candidate in candidates:
            candidate_value = getattr(candidate, "value", candidate)
            if candidate_value and not self._matches_active_private_runtime_prompt(
                candidate_value
            ):
                return candidate_value
        return ""

    def _refresh_routed_prompt_preview(self) -> None:
        """Project the selected Shot's visible Prompt into the native editor."""
        if self._hmb_native_only_enabled():
            return

        if (getattr(self, "_hmb_manual_rebind", {}).get("required")
                or getattr(self, "_hmb_manual_rebind_hydration_pending", False)
                or getattr(self, "_hmb_manual_rebind_committing", False)):
            return
        try:
            enabled = bool(
                self._hmb_shot_channel_subscription().get("enabled")
            )
        except Exception:
            enabled = False
        if self._hmb_shot_manager_enabled():
            value = ""
            projection_ready = False
            projection_pending = False
            if enabled:
                try:
                    selected = self._hmb_shot_channel_subscription()
                    owner = self._hmb_prompt_display_owner()
                    if owner is None:
                        raise RuntimeError("HMB Prompt display connection is unavailable.")
                    view = self._hmb_prompt_manager_view(owner, subscription=selected)
                    if view is not None:
                        value = self._hmb_analysis_preview_text(view["visible_prompt"], owner, selected)
                        projection_ready = True
                    else:
                        projection_pending = True
                except Exception:
                    value = ""
            if not projection_ready and (projection_pending or bool(
                    getattr(self, "_hmb_prompt_preview_hydration_pending", False))):
                # The selected native slot already contains that Shot's saved
                # prompt/settings. Keep it while the Prompt's input-change
                # preparation finishes; never substitute another visible page
                # or synchronously build all execution/media documents here.
                if projection_pending:
                    self._hmb_prompt_preview_hydration_pending = True
                return
            if projection_ready:
                self._hmb_prompt_preview_hydration_pending = False
            if (value and bool(getattr(self, "_hmb_prompt_preview_active", False))
                    and value == str(getattr(self, "_hmb_prompt_preview_value", "") or "")
                    and not self._matches_active_private_runtime_prompt(
                        self._native_parameter_value(_AGENT_PROMPT_INPUT_PARAMETER, ""))):
                # Repeated source/catalog ACKs must not overwrite an in-progress
                # native text edit. Real selected-document text changes still
                # pass through the normal reversible preview projection.
                return
            self._set_native_prompt_preview(value, enabled=enabled)
            if not value and self._native_parameter_value(_AGENT_PROMPT_INPUT_PARAMETER, ""):
                self._hmb_prompt_preview_syncing = True
                try:
                    self.set_parameter_value(_AGENT_PROMPT_INPUT_PARAMETER, "")
                finally:
                    self._hmb_prompt_preview_syncing = False
            return
        value = self._native_parameter_value(
            _AGENT_SHOT_PROMPT_INPUT_PARAMETER, ""
        )
        view = getattr(self, _FROZEN_PROMPT_SHOT_ATTRIBUTE, None)
        if view is not None:
            value = view.visible_prompt
        elif enabled:
            try:
                selected = self._hmb_shot_channel_subscription()
                owner = self._hmb_prompt_display_owner()
                if _is_prompt_shot_manager(owner):
                    view = self._hmb_prompt_manager_view(owner, subscription=selected)
                    if view is None:
                        self._hmb_prompt_preview_hydration_pending = True
                        return
                    value = view["visible_prompt"]
            except Exception:
                if self._hmb_mirror.has_manager:
                    value = ""
        if enabled and value:
            try:
                selected = self._hmb_shot_channel_subscription()
                owner = self._hmb_prompt_display_owner()
                value = self._hmb_analysis_preview_text(value, owner, selected)
            except (RuntimeError, ValueError, AttributeError):
                pass
        self._set_native_prompt_preview(value, enabled=enabled)

    def _hmb_hydrate_shot_prompt_from_source(
        self,
        source_node: Any,
        source_parameter_name: str = _HMB_PROMPT_OUTPUT_PARAMETER,
    ) -> bool:
        """Copy one exact Prompt output into the non-serializable routed input.

        Connection creation normally invokes ``after_incoming_connection``.
        Deserialization of an already-existing managed edge does not, so the
        central router also calls this idempotent method after proving the exact
        same-Shot source.
        """

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return False
        if self._hmb_native_only_enabled():
            return False
        source_name = str(source_parameter_name or "").strip()
        if source_name != _HMB_PROMPT_OUTPUT_PARAMETER or source_node is None:
            return False
        sentinel = object()
        value: Any = sentinel
        if _is_prompt_shot_manager(source_node):
            try:
                selected = self._hmb_shot_channel_subscription()
                owner = self._hmb_prompt_display_owner()
                if owner is not source_node:
                    return False
                self._hmb_mirror.has_manager = True
                view = self._hmb_prompt_manager_view(source_node, subscription=selected)
                if view is None:
                    self._hmb_prompt_preview_hydration_pending = True
                    # Restored edges can precede the active source. Any other
                    # already verified pages are useful on the very first click.
                    self._hmb_fill_missing_display_pages(source_node)
                    return False
                value = view["visible_prompt"]
            except Exception:
                return False
        outputs = getattr(source_node, "parameter_output_values", {})
        if value is sentinel and isinstance(outputs, dict) and source_name in outputs:
            value = outputs[source_name]
        if value is sentinel:
            values = getattr(source_node, "parameter_values", {})
            if isinstance(values, dict) and source_name in values:
                value = values[source_name]
        if value is sentinel:
            getter = getattr(source_node, "get_parameter_value", None)
            if callable(getter):
                try:
                    value = getter(source_name)
                except Exception:
                    value = sentinel
        if value is sentinel:
            return False
        self.set_parameter_value(_AGENT_SHOT_PROMPT_INPUT_PARAMETER, value)
        self._refresh_routed_prompt_preview()
        self._hmb_request_editor_layout()
        return True

    def _hmb_resolve_widget_mode(self, value, requested_shot, catalog):
        """Normalize both SDK setter hooks against the same mode and page."""
        only = isinstance(value, dict) and value.get("execution_mode") == "only"
        changing = only != self._hmb_native_only_enabled()
        if changing and (
                _agent_execution_gate(self).locked() or (getattr(self, "_hmb_only_run_task", None) and not self._hmb_only_run_task.done())
                or any(lock.locked() for lock in getattr(self, "_hmb_shot_execution_locks", {}).values())):
            raise RuntimeError("Agent 실행이 끝난 뒤 모드를 변경하세요.")
        if only:
            requested_shot = {}
        elif changing and not getattr(self, "_hmb_restore_widget_write", False):
            # A header echo may carry a saved or incomplete catalog. It is
            # never authority to reopen a slot before live routing is ready.
            catalog = _agent_widget_shot_catalog(getattr(self, "_hmb_shot_catalog_snapshot", None))
            requested_shot = self._hmb_binding_page(catalog)
        elif not (requested_shot or {}).get("shot_uuid") and catalog.get("shots"):
            requested_shot = self._hmb_binding_page(catalog)
        normalized = self._hmb_widget_value(
            requested_shot, catalog, value.get("execution_phase", "") if isinstance(value, dict) else "",
            shot_manager=not only,
        )
        normalized["execution_mode"] = "only" if only else "shot"
        return normalized

    def before_value_set(self, parameter, value):
        """Keep the backend-accepted Shot catalog authoritative over widget echoes."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return value
        normalized = value
        parameter_name = str(getattr(parameter, "name", "") or "")
        if parameter_name == _AGENT_PROMPT_INPUT_PARAMETER:
            normalized = self._public_prompt_value_after_private_echo(value)
        elif parameter_name == _AGENT_WIDGET_PARAMETER:
            self._hmb_edit.pending_action = None
            action = value.get("action") if isinstance(value, dict) else None
            if isinstance(action, dict) and action.get("kind") == "run_only":
                if not getattr(self, "_hmb_restore_widget_write", False):
                    self._hmb_run_only_node(str(action.get("request_id") or ""))
                return self._native_parameter_value(_AGENT_WIDGET_PARAMETER, {})
            saved_manual = value.get("manual_rebind") if isinstance(value, dict) else None
            if (not getattr(self, "_hmb_manual_rebind", {}) and isinstance(saved_manual, dict)
                    and saved_manual.get("required") is True
                    and re.fullmatch(r"[0-9a-f]{64}", str(saved_manual.get("expected_source_digest") or ""))):
                self._hmb_manual_rebind_hydration_pending = True
            authoritative_catalog = getattr(self, "_hmb_shot_catalog_snapshot", None)
            if not authoritative_catalog and isinstance(value, dict):
                authoritative_catalog = value.get("shot_catalog")
            available_catalog = _agent_widget_shot_catalog(authoritative_catalog)
            requested_shot = (
                value.get("shot") if isinstance(value, dict) else None
            )
            execution_binding = self._normalize_execution_shot_binding(
                getattr(self, "_hmb_execution_shot_binding", {})
            )
            if execution_binding:
                # The selector is disabled during execution, but retained-mode
                # echoes and route callbacks can still write its display dict.
                # Preserve the exact per-node binding captured at process start.
                requested_shot = {
                    "channel_uuid": execution_binding["channel_uuid"],
                    "shot_uuid": execution_binding["shot_uuid"],
                    "number": execution_binding["shot_number"],
                    "name": execution_binding["shot_name"],
                }
            requested_uuid = str(
                requested_shot.get("shot_uuid")
                if isinstance(requested_shot, dict)
                else ""
            )
            available_uuids = {
                str(item.get("shot_uuid") or "")
                for item in available_catalog.get("shots", [])
            }
            if requested_uuid and requested_uuid not in available_uuids:
                current = self._hmb_shot_channel_subscription()
                requested_shot = {
                    "channel_uuid": current.get("channel_uuid", ""),
                    "shot_uuid": current.get("shot_uuid", ""),
                    "number": current.get("shot_number", 1),
                    "name": current.get("shot_name", ""),
                }
            normalized = self._hmb_resolve_widget_mode(value, requested_shot, available_catalog)
        if parameter_name == _AGENT_WIDGET_PARAMETER and isinstance(value, dict):
            current_ui = self._native_parameter_value(_AGENT_WIDGET_PARAMETER, {})
            old_shot = current_ui.get("shot", {}) if isinstance(current_ui, dict) else {}
            new_shot = normalized.get("shot", {})
            # A catalog watermark covers every Shot. It does not establish a
            # change to this editor's Prompt document. The exact Prompt edge
            # separately notifies real content/media changes.
            self._hmb_ui_preview_required = any(
                old_shot.get(key) != new_shot.get(key)
                for key in ("channel_uuid", "shot_uuid")
            )
        if parameter_name == _AGENT_WIDGET_PARAMETER and isinstance(value, dict) and isinstance(value.get("action"), dict):
            if not getattr(self, "_hmb_restore_widget_write", False):
                self._hmb_edit.pending_action = copy.deepcopy(value["action"])
        parent = getattr(super(), "before_value_set", None)
        if callable(parent):
            parent_value = parent(parameter, normalized)
            if parent_value is not None:
                normalized = parent_value
        return normalized

    @hmb_binding_mutation
    def after_value_set(self, parameter, value):
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        parent = getattr(super(), "after_value_set", None)
        result = parent(parameter, value) if callable(parent) else None
        if str(getattr(parameter, "name", "") or "").startswith(_AGENT_SHOT_ROW_PREFIX):
            self._hmb_handle_row_action(parameter, value)
            return result
        if str(getattr(parameter, "name", "") or "") == _AGENT_WIDGET_PARAMETER:
            authoritative_catalog = getattr(self, "_hmb_shot_catalog_snapshot", None)
            if not authoritative_catalog and isinstance(value, dict):
                authoritative_catalog = value.get("shot_catalog")
            available_catalog = _agent_widget_shot_catalog(authoritative_catalog)
            requested_shot = (
                value.get("shot") if isinstance(value, dict) else None
            )
            requested_uuid = str(
                requested_shot.get("shot_uuid")
                if isinstance(requested_shot, dict)
                else ""
            )
            available_uuids = {
                str(item.get("shot_uuid") or "")
                for item in available_catalog.get("shots", [])
            }
            if requested_uuid and requested_uuid not in available_uuids:
                current = self._hmb_shot_channel_subscription()
                requested_shot = {
                    "channel_uuid": current.get("channel_uuid", ""),
                    "shot_uuid": current.get("shot_uuid", ""),
                    "number": current.get("shot_number", 1),
                    "name": current.get("shot_name", ""),
                }
            normalized = self._hmb_resolve_widget_mode(value, requested_shot, available_catalog)
            requested_manager = normalized["execution_mode"] == "shot"
            entering_manager = requested_manager and self._hmb_native_only_enabled()
            self._hmb_explicit_only = not requested_manager
            self._hmb_shot_manager_mode = requested_manager
            selected_slot = normalized.get("shot", {})
            if getattr(self, "_hmb_restore_widget_write", False):
                self._hmb_active_slot_key = self._hmb_slot_key(selected_slot.get("channel_uuid", ""), selected_slot.get("shot_uuid", ""))
            elif not getattr(self, "_hmb_slot_switching", False):
                self._hmb_switch_native_slot(selected_slot.get("channel_uuid", ""), selected_slot.get("shot_uuid", ""))
            try:
                if getattr(parameter, "default_value", None) != normalized:
                    parameter.default_value = normalized
                height = 144 if getattr(self, "_hmb_manual_rebind", {}).get("required") else _AGENT_WIDGET_HEIGHT
                for option in ("height", "min_height", "max_height", "widget_height", "default_height", "preferred_height", "initial_height"):
                    updater = getattr(parameter, "update_ui_options_key", None)
                    if callable(updater) and (getattr(parameter, "ui_options", {}) or {}).get(option) != height:
                        updater(option, height)
            except Exception:
                pass
            execution_binding = self._normalize_execution_shot_binding(
                getattr(self, "_hmb_execution_shot_binding", {})
            )
            selected = normalized.get("shot", {})
            previous = getattr(self, "_hmb_shot_context", {})
            if (
                not execution_binding
                and isinstance(previous, dict)
                and previous.get("channel_uuid")
                and any(
                    previous.get(key) != selected.get(selected_key)
                    for key, selected_key in (
                        ("channel_uuid", "channel_uuid"),
                        ("shot_uuid", "shot_uuid"),
                        ("shot_number", "number"),
                        ("shot_name", "name"),
                    )
                )
            ):
                # A real Only/Shot change clears only the former route context;
                # FINAL TEXT remains an ordinary public Agent result.
                self._hmb_shot_context = {}
                setattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
            if (
                not getattr(self, "_hmb_shot_clear_syncing", False)
                and not getattr(self, "_hmb_execution_phase_syncing", False)
            ):
                if not getattr(self, "_hmb_shot_catalog_syncing", False):
                    self._hmb_initial_shot_autoclaim_pending = False
                    self._hmb_initial_shot_preferred_uuid = ""
                if not self._hmb_shot_manager_enabled() or entering_manager:
                    self._refresh_agent_shot_route()
            if getattr(self, "_hmb_ui_preview_required", True):
                self._refresh_routed_prompt_preview()
            action, self._hmb_edit.pending_action = self._hmb_edit.pending_action, None
            if action is not None:
                self._hmb_handle_shot_action(action)
            self._hmb_request_editor_layout()
            self._hmb_request_shot_store_persist()
        elif str(getattr(parameter, "name", "") or "") == _AGENT_SHOT_PROMPT_INPUT_PARAMETER:
            self._refresh_routed_prompt_preview()
        elif str(getattr(parameter, "name", "") or "") == _AGENT_SHOT_STORE_PARAMETER:
            self._hmb_restore_shot_store()
        elif not getattr(self, "_hmb_slot_switching", False) and not getattr(self, "_hmb_shot_store_syncing", False):
            name = str(getattr(parameter, "name", "") or "")
            if name in _AGENT_NATIVE_SETTING_KEYS or name in {"tools", "rulesets"} or name.startswith(("Behavior", "tools_", "rulesets_")):
                self._hmb_capture_active_slot()
                if name != "prompt" and self._hmb_shot_manager_enabled() and not getattr(self, "_hmb_prompt_preview_syncing", False):
                    key = self._hmb_active_slot_key.split("\x1f")
                    if len(key) == 2:
                        self._hmb_notify_shot_preview(channel_uuid=key[0], shot_uuid=key[1])
            if name in {"model", "model_provider", "agent"}:
                self._hmb_refresh_analysis_model()
        return result

    @staticmethod
    def _publication_parameter_name(value: Any) -> str:
        return str(getattr(value, "name", value) or "").strip().casefold()

    @hmb_binding_mutation
    def set_parameter_value(self, name, value, *args, **kwargs):
        """Buffer protected output/log writes until final sanitization."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        normalized_name = self._publication_parameter_name(name)
        if normalized_name == _AGENT_OUTPUT_LANGUAGE:
            value = _agent_output_language(value)
        if normalized_name == _AGENT_WIDGET_PARAMETER.casefold() and isinstance(value, dict):
            if (self._hmb_edit.waiting_for_catalog
                    and (kwargs.get("initial_setup") or not any(getattr(self, flag, False) for flag in (
                        "_hmb_shot_catalog_syncing", "_hmb_shot_clear_syncing", "_hmb_execution_phase_syncing")))
                    and value.get("execution_mode") in {"only", "shot"}):
                self._hmb_edit.waiting_for_catalog = False
            action = value.get("action")
            if isinstance(action, dict) and action.get("kind") == "run_only":
                if not kwargs.get("initial_setup"):
                    return self._hmb_run_only_node(str(action.get("request_id") or ""))
                value = {key: item for key, item in value.items() if key != "action"}
            if kwargs.get("initial_setup") and (value.get("execution_mode") in {"shot", "only"}
                    or (value.get("shot") or {}).get("shot_uuid")):
                self._hmb_start_mode_decided = True
        setting_shot = None
        if (not kwargs.get("initial_setup") and not getattr(self, "_hmb_slot_switching", False)
                and not getattr(self, "_hmb_prompt_preview_syncing", False)
                and (normalized_name in _AGENT_NATIVE_SETTING_KEYS or normalized_name in {"tools", "rulesets"}
                     or normalized_name.startswith(("behavior", "tools_", "rulesets_")))):
            parts = getattr(self, "_hmb_active_slot_key", "").split("\x1f")
            if len(parts) == 2 and not _hmb_native_values_equal(self._native_parameter_value(str(name), None), value):
                from _hmb_shot_routing import assert_shot_editable
                assert_shot_editable(self, *parts)
                setting_shot = parts
        self._hmb_preserve_native_model_value(normalized_name, value)
        if (getattr(self, "_hmb_manual_rebind_inflight", False)
                and (normalized_name in set(_AGENT_NATIVE_SETTING_KEYS) | {"tools", "rulesets"}
                     or normalized_name.startswith(("tools_", "rulesets_", "behavior")))):
            raise RuntimeError("Agent 재연결을 확인하는 동안 입력을 변경할 수 없습니다.")
        if kwargs.get("initial_setup"):
            self._hmb_capture_saved_parameter_value(name, value)
            if (normalized_name.startswith(_AGENT_SHOT_ROW_PREFIX.casefold())
                    and getattr(self, "_hmb_native_editor_elements", None)
                    and (getattr(self, "_hmb_restored_shot_row_catalog", None)
                         or getattr(self, "_hmb_shot_catalog_snapshot", None))):
                # Rows are derived views. Never install an old selection,
                # unlocked state or ACK between two canonical layout passes.
                self._hmb_layout_shot_editor()
                return None
        # Keep legacy source identity intact above. Normalize the presentation
        # before SDK initial replay (which skips hooks) and UI echo comparison.
        if (normalized_name == _AGENT_WIDGET_PARAMETER.casefold() and isinstance(value, dict)
                and value.get("shot_editor_expanded") is False):
            value = {**value, "shot_editor_expanded": True}
        if (normalized_name == _AGENT_SHOT_PROMPT_INPUT_PARAMETER.casefold()
                and self._hmb_shot_manager_enabled() and not kwargs.get("initial_setup")):
            # This shared dependency can publish another visible Prompt Shot.
            # Only the exact selected document may update the native editor;
            # the hidden shared string itself needs no whole-node UI event.
            if self._native_parameter_value(str(name), None) == value:
                if not getattr(self, "_hmb_prompt_preview_syncing", False):
                    self._refresh_routed_prompt_preview()
                    self._hmb_notify_shot_preview()
                return None
            kwargs["emit_change"] = False
        if (normalized_name == _AGENT_WIDGET_PARAMETER.casefold() or normalized_name.startswith(_AGENT_SHOT_ROW_PREFIX.casefold())) and not kwargs.get("initial_setup") and isinstance(value, dict) and "action" not in value:
            current = self._native_parameter_value(str(name), None)
            if current == value:
                return None
        if normalized_name == _AGENT_PROMPT_INPUT_PARAMETER.casefold():
            value = self._public_prompt_value_after_private_echo(value)
        if getattr(self, "_hmb_capture_publications", False) and normalized_name in {
            "output",
            "logs",
        }:
            self._hmb_publication_buffer[normalized_name] = str(value or "")
            return None
        self._hmb_restore_widget_write = bool(kwargs.get("initial_setup", False)) if normalized_name == _AGENT_WIDGET_PARAMETER.casefold() else getattr(self, "_hmb_restore_widget_write", False)
        provider_scope = normalized_name == "model_provider" and bool(getattr(self, "_hmb_model_identity_ready", False))
        previous_provider_change = getattr(self, "_hmb_explicit_provider_change", False)
        if provider_scope:
            self._hmb_explicit_provider_change = (not kwargs.get("initial_setup")
                and not getattr(self, "_hmb_slot_switching", False)
                and self._native_parameter_value("model_provider", None) != value)
        try:
            if normalized_name == _AGENT_WIDGET_PARAMETER.casefold() and not kwargs.get("initial_setup"):
                with self._hmb_editor_update():
                    result = super().set_parameter_value(name, value, *args, **kwargs)
            else:
                result = super().set_parameter_value(name, value, *args, **kwargs)
        finally:
            if provider_scope:
                self._hmb_explicit_provider_change = previous_provider_change
            if normalized_name == _AGENT_WIDGET_PARAMETER.casefold():
                self._hmb_restore_widget_write = False
        if setting_shot:
            self._hmb_invalidate_shot_stage(*setting_shot)
        if (
            normalized_name == _AGENT_SHOT_STORE_PARAMETER.casefold()
            and bool(kwargs.get("initial_setup", False))
        ):
            # The SDK initial-setup setter deliberately skips after_value_set.
            # Restore the durable store now, before a later live source/native
            # callback can persist the constructor's empty/Only slot cache over
            # the saved multi-Shot document. This is a pure cache restore.
            self._hmb_restore_shot_store()
        if (bool(kwargs.get("initial_setup", False)) and normalized_name in {
                _AGENT_WIDGET_PARAMETER.casefold(), _AGENT_SHOT_STORE_PARAMETER.casefold()}):
            # SDK command replay restores these values after root element order
            # and skips after_value_set. Normalize only presentation here; a
            # later identical catalog ACK must not be the first body reattach.
            restored_ui = self._native_parameter_value(_AGENT_WIDGET_PARAMETER, {})
            if normalized_name == _AGENT_WIDGET_PARAMETER.casefold() and isinstance(restored_ui, dict):
                self._hmb_explicit_only = restored_ui.get("execution_mode") == "only"
                self._hmb_restored_shot_row_catalog = {}
            self._hmb_layout_shot_editor(restored_catalog=(
                restored_ui.get("shot_catalog") if isinstance(restored_ui, dict) else None))
        if (
            normalized_name == _AGENT_SHOT_PROMPT_INPUT_PARAMETER.casefold()
            and not bool(getattr(self, "_hmb_prompt_preview_syncing", False))
            and not bool(kwargs.get("initial_setup", False))
        ):
            # Initial replay restores values, not a live source publication.
            # The router refreshes the exact selected document after hydration.
            if not self._hmb_shot_manager_enabled():
                self._refresh_routed_prompt_preview()
            self._hmb_notify_shot_preview()
        if (
            normalized_name == _AGENT_WIDGET_PARAMETER.casefold()
            and bool(kwargs.get("initial_setup", False))
        ):
            self._hmb_initial_shot_autoclaim_pending = False
            self._hmb_initial_shot_preferred_uuid = ""
            try:
                from _hmb_shot_routing import schedule_post_hydration_reconcile

                schedule_post_hydration_reconcile(self)
            except Exception:
                pass
        return result

    def append_value_to_parameter(self, name, value=None, *args, **kwargs):
        """Keep native stream chunks private during a protected execution."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        normalized_name = self._publication_parameter_name(name)
        if getattr(self, "_hmb_capture_publications", False) and normalized_name in {
            "output",
            "logs",
        }:
            if normalized_name == "output" and value and getattr(self, "_hmb_first_native_chunk_seconds", None) is None:
                started = getattr(self, "_hmb_timing_started", None)
                if isinstance(started, (int, float)):
                    self._hmb_first_native_chunk_seconds = max(0.0, time.monotonic() - started)
            self._hmb_publication_buffer[normalized_name] = (
                self._hmb_publication_buffer.get(normalized_name, "")
                + str(value or "")
            )
            return None
        return super().append_value_to_parameter(name, value, *args, **kwargs)

    def _remove_parameter(self, name: str) -> None:
        parameter = None
        try:
            parameter = self.get_parameter_by_name(name)
        except Exception:
            parameters = getattr(self, "parameters", None)
            if isinstance(parameters, dict):
                parameter = parameters.get(name)
        if parameter is None:
            return
        for method_name in ("remove_parameter", "delete_parameter", "remove_parameter_by_name"):
            method = getattr(self, method_name, None)
            if not callable(method):
                continue
            try:
                try:
                    method(name)
                except TypeError:
                    method(parameter)
                return
            except Exception:
                continue
        parameters = getattr(self, "parameters", None)
        if isinstance(parameters, dict):
            parameters.pop(name, None)

    def _remove_legacy_hmb_elements(self) -> None:
        """Retain old saved literals without restoring project UI or authority."""
        for name in sorted(_LEGACY_HMB_SAVED_PROPERTIES):
            parameter = _parameter_by_name(self, name)
            if parameter is None:
                parameter = Parameter(
                    name=name, type="str", default_value="",
                    allowed_modes={ParameterMode.PROPERTY},
                    hide=True, hide_property=True, hide_label=True,
                    ui_options={"hide": True, "hide_property": True, "hide_handles": True},
                    allow_variable_substitution=False,
                )
                self.add_parameter(parameter)
            # These inert values are not routing inputs, native Agent settings,
            # paths to inspect, or UI controls. Normalization is idempotent and
            # deliberately never writes an existing saved value.
            parameter.allowed_modes = {ParameterMode.PROPERTY}
            parameter.serializable = True
            parameter.allow_variable_substitution = False
            parameter.ui_options = {**dict(getattr(parameter, "ui_options", {}) or {}),
                "hide": True, "hide_property": True, "hide_label": True, "hide_handles": True}
        removed_elements = _LEGACY_HMB_ELEMENTS - _LEGACY_HMB_SAVED_PROPERTIES
        for name in sorted(removed_elements - {"PROJECT"}):
            self._remove_parameter(name)
        try:
            root = getattr(self, "root_ui_element", None)
            children = getattr(root, "children", None) if root is not None else None
            if children is None and root is not None:
                children = getattr(root, "_children", None)
            if isinstance(children, list):
                children[:] = [
                    child
                    for child in children
                    if getattr(child, "name", None) not in removed_elements
                ]
        except Exception:
            pass

    def after_deserialize(self, *args, **kwargs):
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        parent = getattr(super(), "after_deserialize", None)
        result = parent(*args, **kwargs) if callable(parent) else None
        self._prepare_hmb_node_surface()
        try:
            from _hmb_shot_routing import schedule_post_hydration_reconcile

            schedule_post_hydration_reconcile(self)
        except Exception:
            pass
        self._refresh_agent_shot_route()
        self._refresh_routed_prompt_preview()
        return result

    def after_incoming_connection(
        self,
        source_node: Any,
        source_parameter: Any,
        target_parameter: Any,
    ) -> Any:
        """Immediately hydrate the routed Prompt and its visible mirror."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        self._hmb_edit.waiting_for_catalog = False
        parent = getattr(super(), "after_incoming_connection", None)
        try:
            result = (
                parent(source_node, source_parameter, target_parameter)
                if callable(parent)
                else None
            )
        except Exception:
            result = None
        if str(getattr(target_parameter, "name", "") or "") != (
            _AGENT_SHOT_PROMPT_INPUT_PARAMETER
        ):
            return result

        previous = getattr(self, "_hmb_accepted_prompt_owner", None)
        if previous is not None and previous is not source_node and getattr(source_parameter, "name", "") == _HMB_PROMPT_OUTPUT_PARAMETER:
            self._hmb_release_prompt_receipts(previous)

        try:
            self._hmb_hydrate_shot_prompt_from_source(
                source_node,
                str(getattr(source_parameter, "name", "") or ""),
            )
        except Exception:
            # The strict execution pass revalidates the exact source and blocks
            # if a host callback supplied an unreadable value.
            self._refresh_routed_prompt_preview()
        self._hmb_refresh_analysis_model()
        return result

    def after_incoming_connection_removed(
        self,
        source_node: Any,
        source_parameter: Any,
        target_parameter: Any,
    ) -> Any:
        """Clear a disconnected Shot document and restore the manual prompt."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        parent = getattr(super(), "after_incoming_connection_removed", None)
        try:
            result = (
                parent(source_node, source_parameter, target_parameter)
                if callable(parent)
                else None
            )
        except Exception:
            result = None
        if str(getattr(target_parameter, "name", "") or "") == (
            _AGENT_SHOT_PROMPT_INPUT_PARAMETER
        ):
            self._hmb_refresh_analysis_model()
            # SDK removal callbacks are reentrant: the old source's outgoing
            # callback can already have connected a replacement Prompt before
            # this old incoming-removal callback runs. Read the canonical live
            # edge rather than letting the old callback erase its replacement.
            try:
                replacement = (getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
                    if _is_direct_hmb_prompt_library_connection(self) else None)
            except Exception:
                replacement = None
            if replacement is not source_node and getattr(source_parameter, "name", "") == _HMB_PROMPT_OUTPUT_PARAMETER:
                self._hmb_release_prompt_receipts(source_node)
            if replacement is not None and not bool(getattr(replacement, "_hmb_node_deleted", False)):
                try:
                    self._hmb_hydrate_shot_prompt_from_source(replacement, _HMB_PROMPT_OUTPUT_PARAMETER)
                except Exception:
                    pass
                return result
            self._hmb_shot_context = {}
            setattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
            self._hmb_prompt_preview_hydration_pending = False
            try:
                self.set_parameter_value(_AGENT_SHOT_PROMPT_INPUT_PARAMETER, "")
            except Exception:
                pass
            self._set_native_prompt_preview("", enabled=False)
        return result

    def after_outgoing_connection(
        self,
        source_parameter,
        target_node,
        target_parameter,
    ):
        """Warn about Agent-state display without rewriting saved graph topology."""
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        self._hmb_edit.waiting_for_catalog = False
        parent = getattr(super(), "after_outgoing_connection", None)
        result = (
            parent(source_parameter, target_node, target_parameter)
            if callable(parent)
            else None
        )
        if (
            getattr(source_parameter, "name", "") == "agent"
            and not _target_accepts_agent_state(target_parameter)
        ):
            try:
                self.show_message_by_name(_AGENT_STATE_WARNING_NAME)
            except Exception:
                pass
        return result

    def after_outgoing_connection_removed(
        self,
        source_parameter,
        target_node,
        target_parameter,
    ):
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        if getattr(source_parameter, "name", "") == "output" and getattr(target_parameter, "name", "") == "prompt":
            self._hmb_release_generator_receipts(target_node)
        parent = getattr(super(), "after_outgoing_connection_removed", None)
        result = (
            parent(source_parameter, target_node, target_parameter)
            if callable(parent)
            else None
        )
        if (
            getattr(source_parameter, "name", "") == "agent"
            and not _target_accepts_agent_state(target_parameter)
        ):
            try:
                self.hide_message_by_name(_AGENT_STATE_WARNING_NAME)
            except Exception:
                pass
        return result

    def _hmb_lifecycle_is_live(self, generation: int | None = None) -> bool:
        """Return whether callbacks still belong to this retained node instance."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return False
        if generation is None:
            return True
        try:
            return int(generation) == int(
                getattr(self, "_hmb_lifecycle_generation", 0) or 0
            )
        except (TypeError, ValueError, OverflowError):
            return False

    def after_node_deleted(self, *args: Any, **kwargs: Any) -> Any:
        """Invalidate deferred routing/model work without blocking host deletion."""

        if not bool(getattr(self, "_hmb_node_deleted", False)):
            self._hmb_node_deleted = True
            owner = getattr(self, "_hmb_accepted_prompt_owner", None) or getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
            self._hmb_release_prompt_receipts(owner)
            getattr(self, "_hmb_generator_binding_tokens", {}).clear()
            getattr(self, "_hmb_stage_receivers", {}).clear()
            self._hmb_lifecycle_generation = (
                int(getattr(self, "_hmb_lifecycle_generation", 0) or 0) + 1
            )
            # These are private, instance-owned caches only.  User-authored
            # prompt text and already-published native outputs are intentionally
            # left untouched while a late scheduler callback loses ownership.
            self._clear_hmb_runtime_policy()
            if hasattr(self, "_hmb_shot_request_records"):
                self._hmb_shot_request_records.clear()
            getattr(self, "_hmb_verified_shot_inputs", {}).clear()
            self._hmb_shot_catalog_snapshot = {}
            self._hmb_shot_context = {}
            self._clear_execution_shot_binding()
            self._hmb_shot_route_status = {
                "ok": False,
                "code": "deleted",
            }
            self._hmb_shot_clear_syncing = False
            self._hmb_native_calls_this_process = 0
            try:
                from _hmb_shot_routing import schedule_post_deletion_reconcile

                schedule_post_deletion_reconcile(self)
            except Exception:
                pass
        if bool(getattr(self, "_hmb_delete_parent_called", False)):
            return None
        self._hmb_delete_parent_called = True
        parent = getattr(super(), "after_node_deleted", None)
        return parent(*args, **kwargs) if callable(parent) else None

    def get_parameter_list_value(self, name: str):
        """Add sealed policy rules without changing Standard Agent inputs."""
        normalized_name = str(name or "").strip().casefold()
        parent_getter = getattr(super(), "get_parameter_list_value", None)
        if normalized_name in {"tools", "rulesets"} and len(getattr(self, "_hmb_shot_slots", {})) > 1:
            parent_getter = lambda key: self._hmb_slot_native_list_value(key)
        caller_rulesets = parent_getter(name) if callable(parent_getter) else []
        if normalized_name != "rulesets" or not self._hmb_rules_active:
            return caller_rulesets
        return self._hmb_runtime_rulesets(caller_rulesets)

    def _hmb_runtime_rulesets(self, caller_rulesets: Any) -> Any:
        if getattr(self, "_hmb_policy_omitted", False):
            if not _has_paired_authored_direction(self._hmb_runtime_prompt):
                return caller_rulesets
            added_rulesets = [{
                "name": "Prompt creative priority",
                "rules": [
                    "Follow the current Prompt's explicitly authored creative direction, including its sound direction. "
                    "For the same subject, property and interval, it takes precedence over conflicting earlier or inferred "
                    "creative guidance. Keep compatible directions and source bindings. Preserve exact quotations and "
                    "the text explicitly marked for literal use as content.",
                ],
            }]
        else:
            project_name, shot_name = self._hmb_ruleset_names
            if not project_name or not shot_name or project_name == shot_name:
                raise RuntimeError("HMBAgentLibrary sealed rule scope is unavailable.")
            project, shot = self._hmb_execution_policy_rules()
            added_rulesets = [
                {"name": project_name, "rules": project},
                {"name": shot_name, "rules": shot},
            ]
        if caller_rulesets in (None, ""):
            merged_rulesets = []
        elif isinstance(caller_rulesets, (list, tuple)):
            merged_rulesets = list(caller_rulesets)
        else:
            merged_rulesets = [caller_rulesets]
        merged_rulesets.extend(added_rulesets)
        return merged_rulesets

    def _hmb_has_v93_language_policy(self) -> bool:
        return (getattr(self, "_hmb_execution_project_id", "") == "superwings12"
                and getattr(self, "_hmb_policy_identity", {}).get("contract_sha256") in _AGENT_V93_LANGUAGE_CONTRACTS)

    def _hmb_execution_policy_rules(self) -> tuple[list[str], list[str]]:
        project = list(getattr(self, "_hmb_policy_rules", ()))
        shot = list(getattr(self, "_hmb_binding_rules", ()))
        if getattr(self, "_hmb_runtime_output_language", "") == "en" and self._hmb_has_v93_language_policy():
            return _agent_v93_english_rules(project, shot)
        return project, shot

    def get_parameter_value(self, name: str):
        """Swap only the authenticated prompt; preserve Standard Agent values."""

        normalized_name = str(name or "").strip().casefold()
        view = getattr(self, _FROZEN_PROMPT_SHOT_ATTRIBUTE, None)
        if normalized_name == _AGENT_SHOT_PROMPT_INPUT_PARAMETER.casefold() and view is not None:
            return view.visible_prompt
        if self._hmb_rules_active:
            if normalized_name == _AGENT_PROMPT_INPUT_PARAMETER.casefold():
                runtime_prompt = str(
                    getattr(self, "_hmb_runtime_prompt", "") or ""
                )
                if runtime_prompt and bool(
                    getattr(self, "_hmb_native_prompt_read_active", False)
                ):
                    return runtime_prompt
        return super().get_parameter_value(name)

    def _load_hmb_rules(self) -> tuple[str, str, list[str], list[str]]:
        # The signed policy session supplies the bundled DAT. Decoded
        # rule text exists only for this native call and is cleared immediately
        # afterward; no plaintext policy is persisted on the node.
        project_id = getattr(self, "_hmb_execution_project_id", "") or "superwings12"
        payload = _hmb._load_agent_rule_payload() if project_id == "superwings12" else _hmb._load_agent_rule_payload(project_id)
        policy = str(payload.get("policy") or "").strip()
        binding = str(payload.get("binding") or "").strip()
        if not policy or not binding:
            raise RuntimeError("HMBAgentLibrary internal Behavior 1 / Behavior 2 data is incomplete.")
        policy_rules = _split_behavior_rules(policy, 4)
        binding_rules = _split_behavior_rules(binding, 4)
        self._hmb_policy_identity = {
            "project_id": project_id,
            "version": str(payload.get("final_policy_version") or ""),
            "contract_sha256": str(
                payload.get("policy_pair_sha256") or ""
            ),
            "envelope_sha256": str(payload.get("envelope_sha256") or ""),
        }
        return policy, binding, policy_rules, binding_rules

    def _set_visible_output(self, value: str) -> None:
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        try:
            self.set_parameter_value("output", value)
        except Exception:
            pass
        outputs = getattr(self, "parameter_output_values", None)
        if isinstance(outputs, dict):
            outputs["output"] = value

    def _clear_hmb_runtime_policy(self) -> None:
        """Discard all expanded policy text immediately after one native call."""
        self._hmb_capture_publications = False
        self._hmb_rules_active = False
        self._hmb_policy_omitted = False
        self._hmb_policy = ""
        self._hmb_binding = ""
        self._hmb_policy_rules = []
        self._hmb_binding_rules = []
        self._hmb_ruleset_names = ("", "")
        self._hmb_policy_identity = {}
        self._hmb_execution_project_id = ""
        self._hmb_runtime_output_language = ""
        self._hmb_text_only_fields = {}
        self._hmb_runtime_prompt = ""
        self._hmb_native_prompt_read_active = False
        self._hmb_verified_prompt_source_node = None
        self._hmb_registered_prompt_source_node = None
        self._hmb_frozen_prompt_shot_source = None
        self._hmb_publication_buffer = {"output": "", "logs": ""}
        self._hmb_scheduler_step_failed = False
        self._hmb_last_sanitizer_status = "clean"
        self._hmb_suppress_visible_publication = False

    def _begin_hmb_publication_capture(self) -> None:
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        self._hmb_publication_buffer = {"output": "", "logs": ""}
        self._hmb_scheduler_step_failed = False
        outputs = getattr(self, "parameter_output_values", None)
        if isinstance(outputs, dict):
            outputs["output"] = ""
            if "logs" in outputs:
                outputs["logs"] = ""

    def _stage_hmb_publications_for_sanitization(self) -> None:
        """Move private native text into the sanitizer without UI callbacks."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        outputs = getattr(self, "parameter_output_values", None)
        if not isinstance(outputs, dict):
            return
        outputs["output"] = self._hmb_publication_buffer.get("output", "")
        if "logs" in outputs or self._hmb_publication_buffer.get("logs"):
            outputs["logs"] = self._hmb_publication_buffer.get("logs", "")

    def _hide_hmb_policy_warning(self) -> None:
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        for warning_name in (
            _HMB_POLICY_WARNING_NAME,
            _HMB_TOPOLOGY_WARNING_NAME,
        ):
            try:
                self.hide_message_by_name(warning_name)
            except Exception:
                pass

    def _publish_hmb_execution_block(self, message: str) -> None:
        """Publish only a safe diagnostic; no policy text or path may escape."""
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        self._set_agent_execution_phase("")
        self._clear_execution_shot_binding()
        self._clear_hmb_runtime_policy()
        outputs = getattr(self, "parameter_output_values", None)
        if isinstance(outputs, dict):
            outputs["agent"] = {}
        self._set_visible_output(message)
        self._hide_hmb_policy_warning()
        # These static banners describe only their exact failures. Native model
        # and source-contract failures already publish their own output/error;
        # showing the DAT banner for them falsely claims the policy is invalid.
        warning_name = {
            _HMB_TOPOLOGY_UNAVAILABLE_MESSAGE: _HMB_TOPOLOGY_WARNING_NAME,
            _HMB_POLICY_UNAVAILABLE_MESSAGE: _HMB_POLICY_WARNING_NAME,
        }.get(message)
        if warning_name is not None:
            try:
                self.show_message_by_name(warning_name)
            except Exception:
                pass
        if message:
            try:
                print(f"[HMB_PRODUCTION][ERROR] {message}")
            except Exception:
                pass
        try:
            self._refresh_agent_shot_route()
        except Exception:
            pass

    def _set_agent_execution_phase(self, phase: str) -> None:
        """Publish one bounded, policy-free progress phase to the small widget."""

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return
        normalized_phase = str(phase or "").strip().casefold()
        if normalized_phase not in {"", "authorizing", "preparing", "running"}:
            normalized_phase = ""
        try:
            parameter = _parameter_by_name(self, _AGENT_WIDGET_PARAMETER)
            if parameter is None:
                return
            try:
                current = super().get_parameter_value(_AGENT_WIDGET_PARAMETER)
            except Exception:
                current = getattr(parameter, "default_value", None)
            current = current if isinstance(current, dict) else {}
            execution_binding = self._normalize_execution_shot_binding(
                getattr(self, "_hmb_execution_shot_binding", {})
            )
            shot = current.get("shot")
            if execution_binding:
                shot = {
                    "channel_uuid": execution_binding["channel_uuid"],
                    "shot_uuid": execution_binding["shot_uuid"],
                    "number": execution_binding["shot_number"],
                    "name": execution_binding["shot_name"],
                }
            next_ui = self._hmb_widget_value(
                shot,
                current.get("shot_catalog"),
                normalized_phase,
            )
            if current == next_ui:
                return
            self._hmb_execution_phase_syncing = True
            try:
                self.set_parameter_value(_AGENT_WIDGET_PARAMETER, next_ui)
                parameter.default_value = next_ui
            finally:
                self._hmb_execution_phase_syncing = False
        except Exception:
            self._hmb_execution_phase_syncing = False

    def _hmb_timing_snapshot(self) -> dict[str, Any]:
        """Return bounded numeric diagnostics; source/policy content stays private."""
        started = getattr(self, "_hmb_timing_started", None)
        if not isinstance(started, (int, float)):
            return {}
        now = getattr(self, "_hmb_timing_finished", None) or time.monotonic()
        durations = dict(getattr(self, "_hmb_stage_durations", {}))
        stage = str(getattr(self, "_hmb_execution_stage", ""))
        if stage in _HMB_EXECUTION_STAGES and stage != "complete":
            durations[stage] = durations.get(stage, 0.0) + max(0.0, now - getattr(self, "_hmb_stage_started", now))
        result = {"total_seconds": round(max(0.0, now - started), 6),
                  "stages_seconds": {key: round(max(0.0, float(value)), 6)
                                     for key, value in durations.items() if key in _HMB_EXECUTION_STAGES}}
        for attribute, key in (("_hmb_source_preparation_seconds", "source_preparation_seconds"),
                               ("_hmb_queue_seconds", "queue_seconds")):
            value = getattr(self, attribute, None)
            if isinstance(value, (int, float)):
                result[key] = round(max(0.0, value), 6)
        warmup = getattr(self, "_hmb_local_prewarm", None)
        if isinstance(warmup, dict) and warmup.get("status") in {"not_needed", "cancelled", "already_ready", "ready", "optional_preparation_failed"}:
            result["local_preparation"] = {"status": warmup["status"]}
            elapsed = warmup.get("elapsed_seconds")
            if isinstance(elapsed, (int, float)) and math.isfinite(elapsed):
                result["local_preparation"]["elapsed_seconds"] = round(max(0.0, elapsed), 6)
        first = getattr(self, "_hmb_first_native_chunk_seconds", None)
        if isinstance(first, (int, float)):
            result["first_native_chunk_seconds"] = round(max(0.0, first), 6)
        inference = getattr(self, "_hmb_inference_started_at", None)
        if isinstance(inference, (int, float)):
            result["native_inference_start_seconds"] = round(max(0.0, inference - started), 6)
            if isinstance(first, (int, float)):
                result["first_native_chunk_after_inference_seconds"] = round(max(0.0, first - (inference - started)), 6)
        return result

    def _set_hmb_execution_stage(self, stage: str) -> None:
        if stage not in _HMB_EXECUTION_STAGES:
            return
        now = time.monotonic()
        if not isinstance(getattr(self, "_hmb_timing_started", None), (int, float)):
            self._hmb_timing_started = now
            self._hmb_stage_durations = {}
        previous = str(getattr(self, "_hmb_execution_stage", ""))
        durations = getattr(self, "_hmb_stage_durations", {})
        if previous in _HMB_EXECUTION_STAGES and previous != "complete":
            durations[previous] = durations.get(previous, 0.0) + max(0.0, now - getattr(self, "_hmb_stage_started", now))
        self._hmb_stage_durations = durations
        self._hmb_execution_stage = stage
        self._hmb_stage_started = now
        if stage == "inference":
            self._hmb_inference_started_at = now
        if stage == "complete":
            self._hmb_timing_finished = now
        owner = getattr(self, "_hmb_shot_owner", None)
        if owner is not None and owner._hmb_lifecycle_is_live(getattr(self, "_hmb_shot_owner_generation", None)):
            owner._hmb_shot_publication_step(owner._hmb_slot_key(
                self._hmb_shot_subscription.get("channel_uuid"), self._hmb_shot_subscription.get("shot_uuid")),
                "execution_stage", owner._hmb_publish_shot_status)
            owner._hmb_shot_publication_step(owner._hmb_slot_key(
                self._hmb_shot_subscription.get("channel_uuid"), self._hmb_shot_subscription.get("shot_uuid")),
                "execution_stage_layout", owner._hmb_request_editor_layout)
        else:
            self._set_agent_execution_phase("running" if stage in {"native_prepare", "media_prepare", "inference", "finalize"}
                                            else "authorizing" if stage in {"policy_verify", "policy_bootstrap"}
                                            else "preparing" if stage in {"source_wait", "prompt_prepare"} else "")

    def _record_hmb_native_failure(
        self,
        stage: str,
        exc: BaseException | None = None,
        *,
        code: str = "",
    ) -> None:
        """Retain only bounded diagnostics; never retain provider payload text."""

        normalized_stage = str(stage or "native_process").strip().casefold()
        if normalized_stage not in _HMB_NATIVE_FAILURE_STAGES:
            normalized_stage = "native_process"
        normalized_code = str(code or "").strip().upper()
        if normalized_code not in _HMB_NATIVE_FAILURE_CODES:
            normalized_code = (
                _hmb_native_failure_code(exc)
                if isinstance(exc, BaseException)
                else "MODEL_PROVIDER"
            )
        self._hmb_native_failure_stage = normalized_stage
        self._hmb_native_failure_code = normalized_code
        try:
            print(
                "[HMB_PRODUCTION][ERROR] "
                f"AGENT_EXECUTION_STAGE={normalized_stage} "
                f"CODE={normalized_code}"
            )
        except Exception:
            pass

    def _handle_additional_context(self, prompt: str, additional_context: Any) -> str:
        """Keep verified HMB machine data literal; preserve ordinary Agent templates."""

        if (self._hmb_rules_active or isinstance(self, _HMBWebRerenderExecution)) and isinstance(additional_context, dict):
            # process() enables this flag only after validating the canonical
            # Prompt's paired snapshot. That machine envelope contains user data,
            # not a Jinja template: rendering it would consume literal {{...}}
            # or {%...%} text before the model ever receives the approved data.
            context_json = json.dumps(
                additional_context,
                ensure_ascii=False,
                separators=(",", ":"),
                default=str,
            )
            return (
                prompt
                + "\n\nHMB ADDITIONAL CONTEXT DATA (JSON):\n"
                + context_json
                + "\nEND HMB ADDITIONAL CONTEXT DATA"
            )
        return super()._handle_additional_context(prompt, additional_context)

    def _process(self, agent: Any, prompt: Any, *native_args: Any) -> Any:
        """Use the Standard processor; constrain only canonical HMB output prose."""

        web_revision = isinstance(self, _HMBWebRerenderExecution)
        hmb_request = bool(self._hmb_rules_active) or web_revision
        native_processor = getattr(super(), "_process", None)
        if not callable(native_processor):
            # Import-only/test fallback. Official Griptape always supplies the
            # native processor; never emulate a second, HMB-specific model path.
            return agent
        language = getattr(self, "_hmb_runtime_output_language", "")
        if hmb_request and getattr(self, "_hmb_execution_project_id", "") == "superwings12":
            language_policy = any(_AGENT_OUTPUT_LANGUAGE_RULESET in text
                                  for text in getattr(self, "_hmb_binding_rules", ()))
            if language_policy:
                agent = _agent_output_language_state(agent, language, signed=True)
            elif language == "en":
                if not self._hmb_has_v93_language_policy():
                    raise RuntimeError("이 프로젝트의 서명된 정책에서 영문 출력 선택을 지원하지 않습니다.")
                agent = _agent_output_language_state(agent, language)
        elif not hmb_request and language:
            agent = _agent_output_language_state(agent, language)
        if hmb_request:
            self._set_hmb_execution_stage("media_prepare")
            if not web_revision:
                self._hmb_revalidate_prompt_manager_owner()
            # Standard Agent has already merged any typed additional_context at
            # this point. Canonical HMB dictionaries are delimited literal data;
            # numeric/string context and non-HMB templates retain native behavior.
            lifecycle_generation = int(getattr(self, "_hmb_lifecycle_generation", 0) or 0)
            if (
                not self._hmb_lifecycle_is_live(lifecycle_generation)
                or bool(getattr(self, "is_cancellation_requested", False))
            ):
                return agent
            source = getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
            machine = str(getattr(self, "_hmb_runtime_prompt", "") or "")
            settings = {}
            if isinstance(source, _HMBAgentShotSource):
                settings = source._hmb_agent_generation_context(machine) or {}
            observation_begin = getattr(self, "_begin_hmb_reference_observation", None)
            observation_run = observation_begin(machine) if callable(observation_begin) else ""
            opted_originals = []
            analysis = {}
            analysis_receipt = None
            if not web_revision:
                from _hmb_analysis_delivery import acknowledge_analysis_for_agent, read_analysis_for_agent, with_analysis_context

                scope = self._hmb_shot_channel_subscription()
                if scope.get("enabled"):
                    if (getattr(self, "_hmb_execution_project_id", "") == "superwings12"
                            and getattr(self, "_hmb_policy_identity", {}).get("project_id") == "superwings12"):
                        if isinstance(source, _FrozenHMBPromptShotSource):
                            settings = source._hmb_agent_generation_context(machine) or {}
                        model = _agent_generator_model(settings, getattr(self, "_hmb_shot_generator", None))
                        prompt = _with_shot_field_sources(prompt, machine, generator_model=model)
                    owner = source
                    if isinstance(source, _FrozenHMBPromptShotSource):
                        owner = source._owner
                    elif isinstance(source, _HMBAgentShotSource):
                        owner = source.owner
                    if isinstance(source, _HMBAgentShotSource) and hasattr(source, "analysis_delivery"):
                        analysis, opted_originals = source.analysis_delivery
                    else:
                        analysis, opted_originals, analysis_receipt = read_analysis_for_agent(
                            owner, channel_uuid=scope["channel_uuid"], shot_uuid=scope["shot_uuid"])
                    prompt = with_analysis_context(prompt, analysis)
            # Preserve the Generator's receipt for the authored audio-output setting.
            if isinstance(source, _HMBAgentShotSource):
                self._hmb_run_audio_outputs = {row["generator"]: row["generate_audio"]
                    for row in settings.get("sources", []) if type(row.get("generate_audio")) is bool}
        if hmb_request:
            if (
                not self._hmb_lifecycle_is_live(lifecycle_generation)
                or bool(getattr(self, "is_cancellation_requested", False))
            ):
                marker = getattr(self, "_mark_hmb_reference_observation_submission", None)
                if callable(marker):
                    marker(observation_run, False)
                return agent
            if analysis_receipt is not None:
                try:
                    if not acknowledge_analysis_for_agent(owner, agent=self, channel_uuid=scope["channel_uuid"],
                            shot_uuid=scope["shot_uuid"], analysis=analysis, originals=opted_originals, receipt=analysis_receipt):
                        raise RuntimeError("The selected Shot analysis changed before native Agent execution.")
                finally:
                    if isinstance(source, _FrozenHMBPromptShotSource):
                        setattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, source)
            marker = getattr(self, "_mark_hmb_reference_observation_submission", None)
            if callable(marker):
                marker(observation_run, True)
            self._hmb_native_inference_started = True
            self._hmb_run_policy_applied = bool(self._hmb_rules_active) and not bool(getattr(self, "_hmb_policy_omitted", False))
            self._set_hmb_execution_stage("inference")
            return _run_native_with_literal_hmb_input(native_processor, agent, prompt, *native_args)
        self._hmb_native_inference_started = True
        self._set_hmb_execution_stage("inference")
        return native_processor(agent, prompt, *native_args)

    def _run_native_agent_once(self, lifecycle_generation: int | None = None):
        if lifecycle_generation is None:
            lifecycle_generation = int(
                getattr(self, "_hmb_lifecycle_generation", 1) or 1
            )
        if not self._hmb_lifecycle_is_live(lifecycle_generation):
            return None
        call_index = int(self._hmb_native_calls_this_process or 0)
        if call_index >= 1:
            raise RuntimeError(
                "HMBAgentLibrary blocked an additional native Agent execution."
            )
        self._hmb_native_calls_this_process += 1
        native_iterator = super().process()
        if not self._hmb_rules_active and not isinstance(self, _HMBWebRerenderExecution):
            send_value: Any = None
            first_step = True
            try:
                while self._hmb_lifecycle_is_live(lifecycle_generation):
                    try:
                        if first_step:
                            pending = next(native_iterator)
                            first_step = False
                        else:
                            pending = native_iterator.send(send_value)
                    except StopIteration as stop:
                        self._hmb_native_run_completed = True
                        return stop.value
                    if callable(pending):

                        def owned_step(
                            callable_step=pending,
                            generation=lifecycle_generation,
                        ):
                            if not self._hmb_lifecycle_is_live(generation):
                                return None
                            return callable_step()

                        send_value = yield owned_step
                    else:
                        send_value = yield pending
                return None
            finally:
                if not self._hmb_lifecycle_is_live(lifecycle_generation):
                    close = getattr(native_iterator, "close", None)
                    if callable(close):
                        try:
                            close()
                        except Exception:
                            pass

        # The Griptape scheduler requires each yielded value to be a callable and
        # sends that callable's return value back into the node generator. Keep
        # this contract intact, but execute each native step behind publication
        # capture so streamed text/log chunks cannot escape before sanitization.
        self._begin_hmb_publication_capture()
        try:
            send_value: Any = None
            first_step = True
            while self._hmb_lifecycle_is_live(lifecycle_generation):
                try:
                    self._hmb_capture_publications = True
                    self._hmb_native_prompt_read_active = True
                    if first_step:
                        pending = next(native_iterator)
                        first_step = False
                    else:
                        pending = native_iterator.send(send_value)
                except StopIteration as stop:
                    self._hmb_native_run_completed = True
                    return stop.value
                finally:
                    self._hmb_native_prompt_read_active = False
                    self._hmb_capture_publications = False

                if not callable(pending):
                    self._hmb_scheduler_step_failed = True

                    def protected_step():
                        return None
                else:

                    def protected_step(
                        callable_step=pending,
                        generation=lifecycle_generation,
                    ):
                        if not self._hmb_lifecycle_is_live(generation):
                            return None
                        self._hmb_capture_publications = True
                        try:
                            return callable_step()
                        except Exception as exc:
                            # The host scheduler would otherwise publish an
                            # exception containing provider/model data before
                            # this node's fixed-message failure path can run.
                            self._hmb_scheduler_step_failed = True
                            self._record_hmb_native_failure(
                                str(
                                    getattr(
                                        self,
                                        "_hmb_native_failure_stage",
                                        "native_step",
                                    )
                                    or "native_step"
                                ),
                                exc,
                            )
                            return None
                        finally:
                            self._hmb_capture_publications = False

                send_value = yield protected_step
                if not self._hmb_lifecycle_is_live(lifecycle_generation):
                    return None
                if self._hmb_scheduler_step_failed:
                    raise RuntimeError("Protected native Agent scheduler step failed.")
        finally:
            self._hmb_native_prompt_read_active = False
            self._hmb_capture_publications = False
            if self._hmb_lifecycle_is_live(lifecycle_generation):
                self._stage_hmb_publications_for_sanitization()
            close = getattr(native_iterator, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass

    def _has_canonical_hmb_prompt_connection(self) -> bool:
        """Return whether the host graph has the one registered Prompt edge."""

        return _is_direct_hmb_prompt_library_connection(self)

    def _secure_hmb_outputs(self) -> bool:
        """Remove private native state without judging final-text language or meaning.

        The boolean return value remains for compatibility with older host/test
        adapters and is always ``False`` now that client-side language blocking
        has been removed.
        """

        if bool(getattr(self, "_hmb_node_deleted", False)):
            return False
        outputs = getattr(self, "parameter_output_values", None)
        if not isinstance(outputs, dict):
            return False

        blocked = _PUBLIC_OUTPUT_BLOCKED
        policy_fragments = _exact_policy_fragments(
            getattr(self, "_hmb_policy", ""),
            getattr(self, "_hmb_binding", ""),
            getattr(self, "_hmb_policy_rules", []),
            getattr(self, "_hmb_binding_rules", []),
        )
        self._hmb_last_sanitizer_status = "sanitizer_error"
        try:
            documents = (getattr(self, "_hmb_policy", ""), getattr(self, "_hmb_binding", ""))
            if getattr(self, "_hmb_runtime_output_language", "") == "en" and self._hmb_has_v93_language_policy():
                project_rules, shot_rules = self._hmb_execution_policy_rules()
                policy_fragments += _exact_policy_fragments("", "", project_rules, shot_rules)
                documents += (*project_rules, *shot_rules)
            public_fragments = policy_fragments
            linked_machine = ""
            if (getattr(self, "_hmb_execution_project_id", "") == "superwings12"
                    and getattr(self, "_hmb_policy_identity", {}).get("project_id") == "superwings12"):
                if getattr(self, "_hmb_shot_context", None):
                    linked_machine = getattr(self, "_hmb_runtime_prompt", "")
                sentences = _sw_policy_sentences(documents)
                authored = _paired_screen_text_lines(getattr(self, "_hmb_runtime_prompt", ""))
                public_fragments += tuple(sentences.difference(authored))
                policy_fragments += tuple(sentences)
            for key, current in list(outputs.items()):
                if key == "agent" and isinstance(current, dict):
                    _strip_sealed_state_from_agent_wrapper(current)
                    _strip_runtime_scope_from_agent_wrapper(current)
                sanitized = current
                leak_detected = key != "agent" and (
                    _contains_public_output_state_leak(sanitized)
                )
                policy_leak_detected = _contains_exact_policy_text(
                    sanitized,
                    public_fragments if key == "output" and isinstance(sanitized, str) else policy_fragments,
                )
                if key == "output" and linked_machine and isinstance(current, str) and "[deselected " in current:
                    sanitized = _sw_omit_editor_addresses(current, linked_machine)
                    if sanitized != current:
                        leak_detected |= _contains_public_output_state_leak(sanitized)
                        policy_leak_detected |= _contains_exact_policy_text(sanitized, public_fragments)
                if key == "output":
                    # Authenticated policy instructions may be rendered in any
                    # natural language or wording. Only direct native state and
                    # verbatim server-policy disclosure are private here; no
                    # semantic/translated/encoded phrase matching is performed.
                    self._hmb_last_sanitizer_status = (
                        "policy"
                        if policy_leak_detected
                        else "state"
                        if leak_detected
                        else "clean"
                    )
                if leak_detected or policy_leak_detected:
                    sanitized = {} if key == "agent" else blocked
                outputs[key] = sanitized
            visible_output = outputs.get("output")
            if (
                isinstance(visible_output, str)
                and not bool(
                    getattr(self, "_hmb_suppress_visible_publication", False)
                )
            ):
                # Only now may the native result cross the public parameter
                # callback boundary; streaming writes were privately buffered.
                self._set_visible_output(visible_output)
            return False
        except Exception:
            # A broken detector cannot establish that FINAL TEXT is free of
            # native Agent/runtime state. Fail closed.
            outputs["agent"] = {}
            outputs["output"] = blocked
            if "logs" in outputs:
                outputs["logs"] = ""
            self._hmb_last_sanitizer_status = "sanitizer_error"
            if not bool(
                getattr(self, "_hmb_suppress_visible_publication", False)
            ):
                self._set_visible_output(blocked)
            try:
                print("[HMB_PRODUCTION][WARN] Agent output sanitizer failed closed.")
            except Exception:
                pass
            return False

    def process(self):
        """Run the native Agent for a verified, registered Prompt Shot."""
        if bool(getattr(self, "_hmb_node_deleted", False)):
            return None
        if self._hmb_uses_native_execution():
            from _hmb_connection_management import is_detached

            self._hmb_runtime_output_language = "" if is_detached(self) else self._hmb_selected_output_language()
            try:
                return (yield from super().process())
            finally:
                self._hmb_runtime_output_language = ""
        origin = getattr(self, "_hmb_timing_origin", None)
        self._hmb_timing_started = origin if isinstance(origin, (int, float)) else time.monotonic()
        self._hmb_timing_finished = None
        self._hmb_execution_stage = ""
        self._hmb_stage_durations = {}
        self._hmb_first_native_chunk_seconds = None
        self._hmb_inference_started_at = None
        self._set_hmb_execution_stage("source_wait")
        lifecycle_generation = int(
            getattr(self, "_hmb_lifecycle_generation", 0) or 0
        )
        self._hmb_native_calls_this_process = 0
        self._hmb_native_inference_started = False
        self._hmb_native_run_completed = False
        self._hmb_run_hmb_source = False
        self._hmb_run_policy_applied = False
        self._hmb_text_only_fields = {}
        self._hmb_policy_omitted = False
        self._hmb_run_policy_omitted = False
        self._hmb_run_project_identity = {}
        self._hmb_last_sanitizer_status = "clean"
        self._hmb_reference_observation = {}
        self._hmb_reference_observation_run_id = ""
        self._hmb_suppress_visible_publication = False
        self._hmb_native_failure_stage = ""
        self._hmb_native_failure_code = ""
        self._clear_execution_shot_binding()
        setattr(self, _FROZEN_PROMPT_SHOT_ATTRIBUTE, None)
        setattr(self, _REGISTERED_PROMPT_OWNER_ATTRIBUTE, None)
        # The selector is cable-free in the editor, but the router establishes
        # the same-flow hidden Prompt edge before topology validation so the
        # native scheduler still observes the real dependency.
        try:
            self._refresh_agent_shot_route(strict=True)
            if not self._hmb_lifecycle_is_live(lifecycle_generation):
                return None
            if not self._hmb_shot_channel_subscription().get("enabled"):
                self._hmb_wait_for_shot_connection()
                return None
            if not self._has_canonical_hmb_prompt_connection():
                raise RuntimeError(_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE)
            self._hmb_run_hmb_source = True
        except Exception:
            self._publish_hmb_execution_block(_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE)
            raise RuntimeError(_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE) from None

        if not self._hmb_lifecycle_is_live(lifecycle_generation):
            return None
        try:
            verified_subscription = self._assert_exact_prompt_shot_route()
            self._adopt_verified_execution_shot_binding(verified_subscription)
        except Exception:
            self._publish_hmb_execution_block(_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE)
            raise RuntimeError(_HMB_TOPOLOGY_UNAVAILABLE_MESSAGE) from None
        try:
            # Read and verify the bundled signed policy exactly once for this
            # packaged Griptape engine process. Only a canonical HMB Prompt ->
            # Agent execution can initialize the protected in-memory session.
            self._set_agent_execution_phase("authorizing")
            self._set_hmb_execution_stage("policy_verify")
            selected_project = self._hmb_selected_project()
            self._hmb_execution_project_id = selected_project["project_id"]
            self._hmb_runtime_output_language = (
                self._hmb_selected_output_language() if self._hmb_execution_project_id == "superwings12" else ""
            )
            self._hmb_run_project_identity = {key: selected_project[key] for key in ("project_id", "project_name")}
            # Detect genuine absence before claiming any project's session.
            # A present invalid DAT or failed/closed authorization stays blocked,
            # including when an earlier valid policy was cached in this process.
            readiness = self._hmb_web_rerender_policy_status(self._hmb_execution_project_id)
            if readiness.get("reason") == "project_policy_pending":
                raise ProjectPolicyPendingError("Selected project policy has not been supplied.")
            if readiness.get("ready") is not True:
                raise RuntimeError("Selected project policy verification is unavailable.")
            if self._hmb_execution_project_id == "superwings12":
                self._set_hmb_execution_stage("policy_bootstrap")
                _hmb._bootstrap_agent_policy_session()
            else:
                self._set_hmb_execution_stage("policy_bootstrap")
                _hmb._bootstrap_agent_policy_session(self._hmb_execution_project_id)
        except ProjectPolicyPendingError:
            # A missing project DAT is informational. Continue with the same
            # verified source snapshot and host processing, without substituting
            # any other project's rules or consuming its authorization session.
            self._hmb_policy_omitted = True
            self._hmb_run_policy_omitted = True
            self._hmb_policy = self._hmb_binding = ""
            self._hmb_policy_rules = []
            self._hmb_binding_rules = []
            self._hmb_policy_identity = {}
            self._hmb_ruleset_names = ("", "")
            try:
                self.show_message_by_name(_AGENT_PROJECT_POLICY_ABSENT_WARNING)
            except Exception:
                pass
            print(f"[HMB_PRODUCTION][INFO] PROJECT_POLICY_ABSENT project_id={self._hmb_execution_project_id}")
        except Exception:
            self._publish_hmb_execution_block(_HMB_POLICY_UNAVAILABLE_MESSAGE)
            raise RuntimeError(_HMB_POLICY_UNAVAILABLE_MESSAGE) from None

        if not self._hmb_lifecycle_is_live(lifecycle_generation):
            self._set_agent_execution_phase("")
            self._clear_execution_shot_binding()
            return None
        self._set_agent_execution_phase("preparing")
        self._set_hmb_execution_stage("prompt_prepare")
        if not self._hmb_policy_omitted:
            try:
                (
                    self._hmb_policy,
                    self._hmb_binding,
                    self._hmb_policy_rules,
                    self._hmb_binding_rules,
                ) = self._load_hmb_rules()
                self._hmb_ruleset_names = (secrets.token_hex(16), secrets.token_hex(16))
            except Exception:
                self._publish_hmb_execution_block(_HMB_POLICY_UNAVAILABLE_MESSAGE)
                raise RuntimeError(_HMB_POLICY_UNAVAILABLE_MESSAGE) from None

        if not self._hmb_lifecycle_is_live(lifecycle_generation):
            self._clear_hmb_runtime_policy()
            self._set_agent_execution_phase("")
            self._clear_execution_shot_binding()
            return None
        source_contract_stage = "paired_snapshot"
        try:
            prompt_value = self.get_parameter_value(
                _AGENT_SHOT_PROMPT_INPUT_PARAMETER
            )
            machine_prompt = _paired_machine_prompt(self, prompt_value)
            if self._hmb_selected_project()["project_id"] != self._hmb_execution_project_id:
                raise RuntimeError("HMB selected project changed while preparing the Agent.")
            source_node = getattr(self, _VERIFIED_PROMPT_SOURCE_ATTRIBUTE, None)
            context_getter = getattr(source_node, "_hmb_agent_shot_context", None)
            if callable(context_getter):
                try:
                    raw_shot_context = context_getter(prompt_value)
                except RuntimeError:
                    raw_shot_context = {}
                self._hmb_shot_context = self._normalize_shot_context(
                    raw_shot_context
                )
                prompt_subscription_getter = getattr(
                    source_node, "_hmb_shot_channel_subscription", None
                )
                prompt_shot_enabled = False
                if callable(prompt_subscription_getter):
                    prompt_subscription = prompt_subscription_getter()
                    prompt_shot_enabled = bool(
                        isinstance(prompt_subscription, dict)
                        and prompt_subscription.get("enabled")
                    )
                if prompt_shot_enabled and not self._hmb_shot_context:
                    raise RuntimeError("HMB Prompt Shot context is invalid.")
            elif self._hmb_shot_channel_subscription().get("enabled"):
                raise RuntimeError("HMB Prompt Shot context is unavailable.")
            else:
                self._hmb_shot_context = {}
            # Treat the verified Prompt snapshot as opaque source data. Prompt
            # owns taxonomy and shot authoring; Generator owns model/media
            # limits. Agent adds the authenticated hidden policy and must not
            # reject, clip, renumber, reinterpret, or delete image/video/FX
            # selections before the model sees them. A private model-bound
            # instruction selects the final generator document language;
            # it does not translate or mutate the paired source snapshot itself.
            source_contract_stage = "opaque_prompt"
            self._hmb_runtime_prompt = str(machine_prompt)
        except Exception:
            # Do not echo parser details, runtime derivations, or job payload
            # fragments. The public message is fixed and policy-free; the
            # bounded stage code is safe operational evidence for future bugs.
            print(
                "[HMB_PRODUCTION][ERROR] "
                f"SOURCE_CONTRACT_STAGE={source_contract_stage}"
            )
            self._publish_hmb_execution_block(_HMB_SOURCE_CONTRACT_INVALID_MESSAGE)
            raise RuntimeError(_HMB_SOURCE_CONTRACT_INVALID_MESSAGE) from None
        self._hide_hmb_policy_warning()
        self._hmb_rules_active = True
        self._set_agent_execution_phase("running")
        self._set_hmb_execution_stage("native_prepare")

        result = None
        native_failed = False
        sanitizer_ran = False
        self._hmb_suppress_visible_publication = True
        try:
            try:
                result = yield from self._run_native_agent_once()
            except Exception as exc:
                # Native exceptions can contain model, memory, or tool payloads.
                # The canonical HMB edge therefore exposes only one fixed message.
                native_failed = True
                if not str(getattr(self, "_hmb_native_failure_code", "") or ""):
                    self._record_hmb_native_failure(
                        "native_process",
                        exc,
                    )

            if not native_failed and self._hmb_lifecycle_is_live(
                lifecycle_generation
            ):
                self._set_hmb_execution_stage("finalize")
                try:
                    self._secure_hmb_outputs()
                    sanitizer_ran = True
                except Exception:
                    # A future/replaced sanitizer must not leak its exception
                    # details through the scheduler. Publish the fixed blocked
                    # result and let native failures keep their own fixed error.
                    sanitizer_ran = True
                    outputs = getattr(self, "parameter_output_values", None)
                    if isinstance(outputs, dict):
                        outputs["agent"] = {}
                        outputs["output"] = _PUBLIC_OUTPUT_BLOCKED
                        if "logs" in outputs:
                            outputs["logs"] = ""
                    self._hmb_last_sanitizer_status = "sanitizer_error"
        finally:
            self._hmb_rules_active = False
            # The native Agent may publish a partial wrapper or tool trace before
            # raising. Always remove and scrub the temporary HMB rules in the same
            # finally path so an exceptional execution cannot bypass protection.
            try:
                if not self._hmb_lifecycle_is_live(lifecycle_generation):
                    return None
                if not sanitizer_ran:
                    self._secure_hmb_outputs()
                outputs = getattr(self, "parameter_output_values", None)
                final_text = outputs.get("output") if isinstance(outputs, dict) else ""
                sanitizer_status = str(
                    getattr(self, "_hmb_last_sanitizer_status", "") or ""
                )
                if (
                    not native_failed
                    and sanitizer_status == "clean"
                    and (
                        not isinstance(final_text, str)
                        or not final_text.strip()
                    )
                ):
                    # Empty/non-text native results are execution failures, not
                    # semantic-policy failures.
                    native_failed = True
                    self._record_hmb_native_failure(
                        "capture_output",
                        code="EMPTY_OUTPUT",
                    )
                    final_text = _HMB_EXECUTION_FAILED_MESSAGE
                    if isinstance(outputs, dict):
                        outputs["agent"] = {}
                        outputs["output"] = final_text
                        if "logs" in outputs:
                            outputs["logs"] = ""
                self._hmb_suppress_visible_publication = False
                if isinstance(final_text, str):
                    self._set_visible_output(final_text)
            except Exception:
                # A replaced/future sanitizer can still raise outside its own
                # guard. Without a completed state check, fail closed.
                try:
                    self._set_visible_output(_PUBLIC_OUTPUT_BLOCKED)
                    outputs = getattr(self, "parameter_output_values", None)
                    if isinstance(outputs, dict):
                        outputs["agent"] = {}
                        if "logs" in outputs:
                            outputs["logs"] = ""
                    print(
                        "[HMB_PRODUCTION][WARN] Agent output sanitizer failed closed."
                    )
                except Exception:
                    pass
            finally:
                self._hmb_suppress_visible_publication = False
                self._clear_hmb_runtime_policy()
                self._set_agent_execution_phase("")
                self._clear_execution_shot_binding()
                self._set_hmb_execution_stage("complete")
        try:
            self._refresh_agent_shot_route()
        except Exception:
            pass
        if native_failed:
            failure_message = _hmb_execution_failure_message(
                getattr(self, "_hmb_native_failure_code", ""),
                stage=getattr(self, "_hmb_native_failure_stage", ""),
            )
            self._publish_hmb_execution_block(failure_message)
            raise RuntimeError(failure_message) from None
        return result


_WEB_RERENDER_OUTPUT_CONTRACT = "hmb-web-rerender-instruction-v1"
_WEB_RERENDER_OUTPUT_RULESET = "hmb-web-rerender-output-contract-v1"


class _HMBWebRerenderOutputContractError(RuntimeError):
    """A request-local output failed validation before the Generator can run."""
    _hmb_web_output_contract_failed = True
    _hmb_web_output_contract_code = "web_rerender_output_contract_invalid"


def _web_rerender_output_schema(prompt):
    """Use the installed Standard Agent's structured-output implementation."""
    return {
        "type": "object",
        "properties": {
            "contract": {"type": "string", "enum": [_WEB_RERENDER_OUTPUT_CONTRACT]},
            "source_sha256": {"type": "string", "enum": [_prompt_text_sha256(prompt)]},
            "instruction": {"type": "string", "minLength": 1, "maxLength": 50000,
                "description": "The complete revised final video Generator instruction, with no analysis or commentary."},
        },
        "required": ["contract", "source_sha256", "instruction"],
        "additionalProperties": False,
    }


def _web_rerender_output_rules(prompt):
    # This is a transport/output contract, not project policy. The recorded
    # parent already contains its approved policy; never reload or restate it.
    return {"name": _WEB_RERENDER_OUTPUT_RULESET, "rules": [
        "Revise the recorded final video Generator instruction using its appended Review. "
        "Return the complete revised Generator instruction ready for immediate video generation. "
        "Apply the review as an edit to that instruction; do not answer the reviewer, assess the "
        "feedback, explain your reasoning, or provide a recommendation or settings report. "
        "Preserve the parent instruction's established project treatment and every unaffected "
        "requirement. Use the connected reference media and the read-only recorded parent Generator settings; "
        "do not invent or change sources, settings, durations, or OFF/false/0 values. "
        "Preserve literal user text, names, Korean text, reference tokens and template-like text. "
        "If the review cannot justify a change, return the complete parent instruction unchanged. "
        "The required JSON envelope is an output protocol only. Return exactly contract, "
        "source_sha256, and instruction, with no surrounding prose or Markdown fence. "
        "Only instruction will be sent to the video Generator. Set contract to "
        + _WEB_RERENDER_OUTPUT_CONTRACT + " and copy the host-provided source_sha256 "
        + _prompt_text_sha256(prompt) + " exactly; do not calculate a hash yourself."
    ]}


def _web_rerender_instruction(value, prompt):
    """Fail closed on a prose answer or a malformed/mismatched envelope.

    No heading/language heuristic can establish that prose is a usable render
    instruction. Require the native structured contract instead, then publish
    only its instruction string without normalization or template expansion.
    """
    def unique_object(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise _HMBWebRerenderOutputContractError()
            result[key] = item
        return result

    # A non-BMP character can occupy twelve ASCII JSON characters as a
    # surrogate-pair escape, while still being one instruction character.
    if not isinstance(value, str) or not value.strip() or len(value) > 610000:
        raise _HMBWebRerenderOutputContractError()
    try:
        parsed = json.loads(value, object_pairs_hook=unique_object)
    except (ValueError, TypeError, RecursionError) as exc:
        raise _HMBWebRerenderOutputContractError() from exc
    if (not isinstance(parsed, dict)
            or set(parsed) != {"contract", "source_sha256", "instruction"}
            or parsed["contract"] != _WEB_RERENDER_OUTPUT_CONTRACT
            or parsed["source_sha256"] != _prompt_text_sha256(prompt)
            or not isinstance(parsed["instruction"], str)
            or not parsed["instruction"].strip()
            or len(parsed["instruction"]) > 50000):
        raise _HMBWebRerenderOutputContractError()
    return parsed["instruction"]


def _web_rerender_snapshots(media_snapshot, generation_settings, prompt):
    if not isinstance(generation_settings, dict):
        raise ValueError("Web rerender settings must be a mapping.")
    media = {}
    allowed = {
        "model", "model_id", "task", "input_mode", "quality", "omni_reference_task_type",
        "duration", "duration_seconds", "duration_mode", "execution_expires_after", "priority",
        "aspect_ratio", "ratio", "resolution", "output_format", "seed",
        "return_last_frame", "generate_audio", "camera_fixed", "watermark",
        "draft_action",
    }
    settings = {}
    boolean_fields = {"return_last_frame", "generate_audio", "camera_fixed", "watermark"}
    numeric_fields = {"duration", "duration_seconds", "execution_expires_after", "priority", "seed"}
    for key, value in generation_settings.items():
        if key not in allowed:
            continue
        if key in boolean_fields:
            valid = type(value) is bool
        elif key in numeric_fields:
            valid = type(value) in {int, float} and abs(value) <= 10**15 and math.isfinite(value)
        else:
            valid = isinstance(value, str) and 0 < len(value) <= 256
        if not valid:
            raise ValueError("Web rerender generation settings must contain bounded scalar values.")
        settings[key] = value
    # These snapshots cross no policy/auth boundary and contain data only. Do
    # not carry a client instance, credential or executable object to the LLM.
    json.dumps(media, ensure_ascii=False, allow_nan=False)
    json.dumps(settings, ensure_ascii=False, allow_nan=False)
    return media, settings


class _HMBWebRerenderSource:
    def __init__(self, prompt, media, settings):
        self.prompt = prompt
        self.media = media
        self.settings = settings

    def _hmb_agent_reference_media(self, expected_machine):
        if expected_machine != self.prompt:
            raise RuntimeError("Web rerender source snapshot changed.")
        return copy.deepcopy(self.media)

    def _hmb_agent_generation_context(self, expected_machine):
        if expected_machine != self.prompt:
            raise RuntimeError("Web rerender source snapshot changed.")
        return copy.deepcopy(self.settings)


class _HMBWebRerenderExecution(HMBAgentLibrary):
    """Unregistered execution facade; native setters never reach the editor."""

    @classmethod
    def _from_owner(cls, owner, prompt, media, settings, native_settings=None):
        node = object.__new__(cls)
        node.__dict__.update(owner.__dict__)
        # Execution copies do not inherit UI callbacks or another Shot's owner.
        node._hmb_edit = _AgentEdit()
        node._hmb_mirror = _AgentPromptMirror()
        for name in (
            "get_parameter_value", "get_parameter_list_value", "set_parameter_value",
            "append_value_to_parameter", "_set_visible_output", "show_message_by_name",
            "hide_message_by_name", "_hmb_lifecycle_is_live",
        ):
            node.__dict__.pop(name, None)
        node._hmb_web_owner = owner
        node._hmb_web_owner_generation = int(getattr(owner, "_hmb_lifecycle_generation", 0) or 0)
        node._hmb_web_cancelled = False
        node._hmb_web_cancel_source = None
        node.parameter_values = {}
        node.parameter_output_values = {}
        node.metadata = copy.deepcopy(getattr(owner, "metadata", {}))
        # Copy effective native settings, including connected values, without
        # ever reading Prompt/SHOT_PROMPT_IN or any previous Agent output.
        for key in (
            "model", "model_provider", "agent", "include_details", "output_schema",
            "additional_context", "agent_memory",
        ):
            node.parameter_values[key] = copy.deepcopy(native_settings.get(key) if isinstance(native_settings, dict) else owner.get_parameter_value(key))
        for key in ("tools", "rulesets"):
            node.parameter_values[key] = copy.deepcopy(native_settings.get(key) or [] if isinstance(native_settings, dict) else owner.get_parameter_list_value(key))
        # A stale owner execution may still expose its ephemeral HMB rule
        # scopes through the getter. Preserve caller rules, never carry these
        # runtime additions into revision of an already processed prompt.
        runtime_scopes = {name for name in getattr(owner, "_hmb_ruleset_names", ()) if name}
        if runtime_scopes:
            def caller_rules(values):
                return [value for value in values if (
                    value.get("name") if isinstance(value, dict) else getattr(value, "name", None)
                ) not in runtime_scopes]

            node.parameter_values["rulesets"] = caller_rules(node.parameter_values["rulesets"] or [])
            incoming_agent = node.parameter_values.get("agent")
            if isinstance(incoming_agent, dict) and isinstance(incoming_agent.get("rulesets"), list):
                incoming_agent["rulesets"] = caller_rules(incoming_agent["rulesets"])
        # The facade owns this output protocol. Preserve the retained node's
        # schema and rules while requiring a complete render instruction from
        # this background revision, rather than an unconstrained chat answer.
        node.parameter_values["output_schema"] = _web_rerender_output_schema(prompt)
        node.parameter_values["rulesets"] = list(node.parameter_values["rulesets"] or []) + [
            _web_rerender_output_rules(prompt)
        ]
        for key in ("_model_access", "_provider"):
            component = getattr(owner, key, None)
            if component is not None:
                component = copy.copy(component)
                if hasattr(component, "_node"):
                    component._node = node
                setattr(node, key, component)
        if getattr(node, "_provider", None) is not None and hasattr(node._provider, "_model_access"):
            node._provider._model_access = node._model_access
        node._clear_hmb_runtime_policy()
        node._hmb_runtime_prompt = prompt
        node._hmb_verified_prompt_source_node = _HMBWebRerenderSource(prompt, media, settings)
        node._hmb_native_calls_this_process = 0
        node._hmb_reference_observation = {}
        node._hmb_reference_observation_run_id = ""
        node._hmb_execution_shot_binding = {}
        node._hmb_shot_context = {}
        node._hmb_native_failure_stage = ""
        node._hmb_native_failure_code = ""
        node._last_raw_output = None
        node._hmb_suppress_visible_publication = True
        return node

    @property
    def is_cancellation_requested(self):
        source = getattr(self, "_hmb_web_cancel_source", None) or self._hmb_web_owner
        return self._hmb_web_cancelled or bool(getattr(source, "is_cancellation_requested", False))

    def _hmb_lifecycle_is_live(self, generation=None):
        return (
            not self._hmb_web_cancelled
            and self._hmb_web_owner._hmb_lifecycle_is_live(self._hmb_web_owner_generation)
            and (generation is None or generation == self._hmb_lifecycle_generation)
        )

    def get_parameter_value(self, name):
        if str(name).casefold() == "prompt":
            return self._hmb_runtime_prompt
        return self.parameter_values.get(name)

    def get_parameter_list_value(self, name):
        return list(self.parameter_values.get(name) or [])

    def _load_hmb_rules(self):
        raise RuntimeError("Web revision preserves parent policy; policy reload is unavailable.")

    @hmb_binding_mutation
    def set_parameter_value(self, name, value, *args, **kwargs):
        key = self._publication_parameter_name(name)
        if self._hmb_capture_publications and key in {"output", "logs"}:
            self._hmb_publication_buffer[key] = str(value or "")
        else:
            self.parameter_values[str(name)] = value
            self.parameter_output_values[str(name)] = value

    def append_value_to_parameter(self, name, value=None, *args, **kwargs):
        key = self._publication_parameter_name(name)
        if self._hmb_capture_publications and key in {"output", "logs"}:
            self._hmb_publication_buffer[key] += str(value or "")
        else:
            self.set_parameter_value(name, str(self.parameter_output_values.get(str(name), "")) + str(value or ""))

    def _set_visible_output(self, value):
        self.parameter_output_values["output"] = value

    def show_message_by_name(self, *args, **kwargs):
        return None

    def hide_message_by_name(self, *args, **kwargs):
        return None


class _HMBAgentShotSource:
    """Frozen paired-data view whose registered owner was verified at creation."""

    def __init__(self, owner, document, subscription):
        if not isinstance(document, dict) or document.get("schema") != "hmb-prompt-shot-document" or document.get("version") != 1:
            raise RuntimeError("Prompt Shot document is invalid.")
        self.owner = owner
        self.document = copy.deepcopy(document)
        self.subscription = {**subscription, "participant_kind": "prompt"}
        supplied = self.document.get("subscription")
        for key in ("channel_uuid", "shot_uuid", "shot_number", "shot_name"):
            if not isinstance(supplied, dict) or supplied.get(key) != self.subscription.get(key):
                raise RuntimeError("Prompt Shot document identity does not match its registered owner.")
        self.visible = self.document.get("visible_prompt")
        self.machine = self.document.get("machine_prompt")
        self._hmb_shot_route_status = {"ok": True, "code": "ready"}
        self._hmb_agent_prompt_snapshot(self.visible)

    def _hmb_shot_channel_subscription(self):
        return copy.deepcopy(self.subscription)

    def _hmb_agent_prompt_snapshot(self, visible):
        if visible != self.visible:
            raise RuntimeError("Prompt Shot visible snapshot changed.")
        paired = copy.deepcopy(self.document.get("paired_snapshot"))
        if not isinstance(paired, dict) or paired.get("machine_prompt") != self.machine:
            raise RuntimeError("Prompt Shot paired snapshot is invalid.")
        return paired

    def _hmb_agent_reference_media(self, machine):
        if machine != self.machine:
            raise RuntimeError("Prompt Shot machine snapshot changed.")
        return copy.deepcopy(self.document.get("reference_media") or {})

    def _hmb_agent_sound_snapshot(self, machine):
        if machine != self.machine:
            raise RuntimeError("Prompt Shot sound snapshot changed.")
        return copy.deepcopy(self.document.get("audio_sources") or {})

    def _hmb_agent_generation_context(self, machine):
        if machine != self.machine:
            raise RuntimeError("Prompt Shot settings snapshot changed.")
        return copy.deepcopy(self.document.get("generation_context") or {})

    def _hmb_agent_generation_context_for_media(self, machine, originals, sound_snapshot):
        from _hmb_sound import generation_context_with_analysis_audio
        return generation_context_with_analysis_audio(self._hmb_agent_generation_context(machine),
            self.document.get("analysis_audio_generators"), originals)

    def _hmb_agent_shot_context(self, visible):
        if visible != self.visible:
            raise RuntimeError("Prompt Shot context snapshot changed.")
        return copy.deepcopy(self.document.get("shot_context") or self.document.get("context") or {})

    def _hmb_project_identity(self):
        return resolve_project(self.document.get("project_identity"), default_legacy=False)


class _HMBAgentShotExecution(HMBAgentLibrary):
    """Unregistered per-Shot native execution with the normal policy boundary.

    The constructor is used only after the retained Agent verified the exact
    registered same-flow Prompt owner.  This is separate from web revision,
    which intentionally preserves already-applied parent policy.
    """

    @classmethod
    def _from_owner(cls, owner, prompt_owner, document, subscription, slot, generator):
        node = object.__new__(cls)
        node.__dict__.update(owner.__dict__)
        # Execution copies do not inherit UI callbacks or another Shot's owner.
        node._hmb_edit = _AgentEdit()
        node._hmb_mirror = _AgentPromptMirror()
        for name in ("get_parameter_value", "get_parameter_list_value", "set_parameter_value",
                     "append_value_to_parameter", "_set_visible_output", "show_message_by_name",
                     "hide_message_by_name", "_hmb_lifecycle_is_live"):
            node.__dict__.pop(name, None)
        node._hmb_shot_owner = owner
        node._hmb_shot_prompt_owner = prompt_owner
        node._hmb_shot_owner_generation = int(owner._hmb_lifecycle_generation)
        node._hmb_shot_generator = generator
        node._hmb_shot_cancelled = False
        node._hmb_shot_manager_mode = False
        node._hmb_shot_source = _HMBAgentShotSource(prompt_owner, document, subscription)
        node._hmb_run_audio_outputs = None
        node._hmb_shot_subscription = copy.deepcopy(subscription)
        node._hmb_shot_route_status = {"ok": True, "code": "ready"}
        node.parameter_values = copy.deepcopy(slot.get("values") or {})
        node.parameter_output_values = {}
        node.parameter_values[_AGENT_SHOT_PROMPT_INPUT_PARAMETER] = document["visible_prompt"]
        node.parameter_values["prompt"] = document["visible_prompt"]
        node._hmb_execution_result = {}
        node._hmb_reference_observation = {}
        node._hmb_reference_observation_run_id = ""
        node._hmb_execution_shot_binding = {}
        node._hmb_shot_context = {}
        node._hmb_shot_policy_identity = {}
        node._hmb_native_failure_stage = ""
        node._hmb_native_failure_code = ""
        node._hmb_native_calls_this_process = 0
        node._last_raw_output = None
        node._hmb_execution_gate = threading.Lock()
        node.metadata = copy.deepcopy(getattr(owner, "metadata", {}))
        for key in ("_model_access", "_provider"):
            component = getattr(owner, key, None)
            if component is not None:
                component = copy.copy(component)
                if hasattr(component, "_node"):
                    component._node = node
                setattr(node, key, component)
        if getattr(node, "_provider", None) is not None and hasattr(node._provider, "_model_access"):
            node._provider._model_access = node._model_access
        node._clear_hmb_runtime_policy()
        return node

    @property
    def is_cancellation_requested(self):
        generator = self._hmb_shot_generator
        return (self._hmb_shot_cancelled or bool(getattr(self._hmb_shot_owner, "_hmb_node_deleted", False))
                or (generator is not None and (bool(getattr(generator, "_hmb_node_deleted", False))
                    or bool(getattr(generator, "is_cancellation_requested", False)))))

    def _hmb_lifecycle_is_live(self, generation=None):
        return (not self.is_cancellation_requested
                and self._hmb_shot_owner._hmb_lifecycle_is_live(self._hmb_shot_owner_generation)
                and not bool(getattr(self._hmb_shot_prompt_owner, "_hmb_node_deleted", False))
                and (generation is None or generation == self._hmb_lifecycle_generation))

    def _refresh_agent_shot_route(self, *, strict=False):
        return {"ok": True, "code": "ready"}

    def _has_canonical_hmb_prompt_connection(self):
        self._hmb_verified_prompt_source_node = self._hmb_shot_source
        return True

    def _hmb_shot_channel_subscription(self):
        return copy.deepcopy(self._hmb_shot_subscription)

    def _assert_exact_prompt_shot_route(self):
        _paired_machine_prompt(self, self.parameter_values[_AGENT_SHOT_PROMPT_INPUT_PARAMETER])
        return copy.deepcopy(self._hmb_shot_subscription)

    def _native_parameter_value(self, name, default=""):
        return self.parameter_values.get(name, default)

    def get_parameter_value(self, name):
        if str(name).casefold() == "prompt" and self._hmb_rules_active and self._hmb_native_prompt_read_active:
            return self._hmb_runtime_prompt
        return self.parameter_values.get(name)

    def get_parameter_list_value(self, name):
        values = copy.deepcopy(self.parameter_values.get(name) or [])
        if str(name).casefold() == "rulesets" and self._hmb_rules_active:
            return self._hmb_runtime_rulesets(values)
        return values

    def _load_hmb_rules(self):
        value = super()._load_hmb_rules()
        self._hmb_shot_policy_identity = copy.deepcopy(self._hmb_policy_identity)
        return value

    @hmb_binding_mutation
    def set_parameter_value(self, name, value, *args, **kwargs):
        key = self._publication_parameter_name(name)
        if self._hmb_capture_publications and key in {"output", "logs"}:
            self._hmb_publication_buffer[key] = str(value or "")
        else:
            self.parameter_values[str(name)] = value
            self.parameter_output_values[str(name)] = value

    def append_value_to_parameter(self, name, value=None, *args, **kwargs):
        key = self._publication_parameter_name(name)
        if self._hmb_capture_publications and key in {"output", "logs"}:
            self._hmb_publication_buffer[key] += str(value or "")
        else:
            self.set_parameter_value(name, str(self.parameter_output_values.get(str(name), "")) + str(value or ""))

    def _set_visible_output(self, value):
        self.parameter_output_values["output"] = value
        self.parameter_values["output"] = value

    def _set_agent_execution_phase(self, phase):
        return None

    def publish_update_to_parameter(self, *args, **kwargs):
        return None

    def show_message_by_name(self, *args, **kwargs):
        return None

    def hide_message_by_name(self, *args, **kwargs):
        return None


def _same_shot_analysis_model_config(prompt_owner, *, channel_uuid, shot_uuid):
    """Read the same native settings used by the exact Shot Agent."""
    from _hmb_reference_analysis import AnalysisError
    try:
        from _hmb_native_agent.llm.agent_state import connected_agent_state
        from _hmb_analysis_delivery import _registered_node_class, _same_flow_nodes
    except ImportError:
        raise AnalysisError("ANALYSIS_AGENT_UNAVAILABLE", "Griptape Agent 분석 모델 연결을 확인하세요.") from None

    flow, nodes = _same_flow_nodes(prompt_owner)
    if not flow or prompt_owner not in nodes or not channel_uuid or not shot_uuid:
        raise AnalysisError("ANALYSIS_AGENT_UNAVAILABLE", "현재 샷의 Prompt와 Agent 연결을 확인하세요.")
    registered_agent = _registered_node_class("HMBAgentLibrary")
    agents = []
    for node in nodes:
        if type(node) is not registered_agent or getattr(node, "_hmb_node_deleted", False):
            continue
        try:
            if node._hmb_reference_analysis_owner(channel_uuid=channel_uuid, shot_uuid=shot_uuid) is prompt_owner:
                agents.append(node)
        except (RuntimeError, ValueError, AttributeError):
            continue
    if len(agents) != 1:
        raise AnalysisError("ANALYSIS_AGENT_UNAVAILABLE", "현재 샷에 연결된 HMB Agent가 하나인지 확인하세요.")
    agent = agents[0]
    key = agent._hmb_slot_key(channel_uuid, shot_uuid)
    try:
        if agent._hmb_shot_manager_enabled() and agent._hmb_active_slot_key != key:
            saved = agent._hmb_shot_slots.get(key) or agent._hmb_shot_slots.get("__hmb_default_settings__")
            values = saved.get("values") if isinstance(saved, dict) else {
                name: agent._native_parameter_value(name, None)
                for name in ("agent", "model", "model_provider")}
        else:
            values = {name: agent._native_parameter_value(name, None)
                      for name in ("agent", "model", "model_provider")}
        if not isinstance(values, dict):
            raise ValueError("No exact native settings")
        connected = connected_agent_state(values.get("agent"))
        config = (connected.model if connected is not None else
                  agent._resolve_model_config(values.get("model"), values.get("model_provider") or "griptape_cloud"))
        if config is None:
            raise ValueError("No selected model")
        config = config.model_copy(deep=True)
    except (RuntimeError, ValueError, TypeError, AttributeError) as exc:
        raise AnalysisError("ANALYSIS_AGENT_MODEL_UNAVAILABLE",
                            "현재 샷 Agent의 모델 설정을 확인하세요. 모델을 자동으로 바꾸지 않았습니다.") from exc
    return agent, config


def get_same_shot_analysis_model_label(prompt_owner, *, channel_uuid, shot_uuid):
    agent, config = _same_shot_analysis_model_config(
        prompt_owner, channel_uuid=channel_uuid, shot_uuid=shot_uuid)
    if config.provider == "griptape_cloud" and not config.base_url:
        from griptape_nodes.node_library.library_registry import get_declared_models

        for entry in get_declared_models(agent):
            if entry.model.provider_model_id == config.model:
                return entry.model.display_name
    return config.model


def get_same_shot_analysis_model(prompt_owner, *, channel_uuid, shot_uuid, kind):
    """Verify the exact Shot Agent model supports the requested media."""
    from _hmb_native_agent.llm.agent_state import AgentState
    from _hmb_agent_media import driver_accepts_audio, driver_accepts_images
    from _hmb_reference_analysis import AnalysisError

    _, config = _same_shot_analysis_model_config(
        prompt_owner, channel_uuid=channel_uuid, shot_uuid=shot_uuid)
    state = AgentState(model=config)
    supports = driver_accepts_audio(state) if kind == "audio" else driver_accepts_images(state) if kind in {"image", "video"} else False
    if not supports:
        model_name = str(getattr(config, "model", "") or "미선택")
        raise AnalysisError("ANALYSIS_AGENT_MODEL_UNSUPPORTED",
                            f"현재 샷 Agent 모델 '{model_name}'은 {kind} 참고 분석을 지원하지 않습니다. "
                            "Analysis Agent에서 지원 모델을 직접 선택하세요.")
    return config
