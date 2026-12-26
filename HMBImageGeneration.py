"""Personal, provider-neutral image generation through the shared HMB Broker.

No provider key, project binding, web review publication, model invocation or
network discovery happens while constructing, opening or editing this node.
"""
from __future__ import annotations

import asyncio
from bisect import bisect_left
from collections import deque
from contextlib import suppress
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import logging
import math
from pathlib import Path
import re
import stat
import threading
from typing import Any
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import _hmb_common as _hmb_runtime

_HAS_GRIPTAPE = _hmb_runtime.griptape_nodes_installed()
if _HAS_GRIPTAPE:
    from griptape.artifacts import ImageUrlArtifact
    from griptape_nodes.exe_types.core_types import Parameter, ParameterGroup, ParameterList, ParameterMode
    try:
        from griptape_nodes.exe_types.core_types import NodeMessageResult
    except ImportError:  # Older supported hosts predate the native button result.
        @dataclass
        class NodeMessageResult:
            success: bool
            details: str
            response: Any = None
            altered_workflow_state: bool = True
    from griptape_nodes.exe_types.node_types import SuccessFailureNode
    from griptape_nodes.exe_types.param_components.project_file_parameter import ProjectFileParameter
    from griptape_nodes.exe_types.param_components.execution_status_component import ExecutionStatusComponent
    from griptape_nodes.exe_types.param_types.parameter_button import ParameterButton
    from griptape_nodes.exe_types.param_types.parameter_dict import ParameterDict
    from griptape_nodes.exe_types.param_types.parameter_bool import ParameterBool
    from griptape_nodes.exe_types.param_types.parameter_float import ParameterFloat
    from griptape_nodes.exe_types.param_types.parameter_int import ParameterInt
    from griptape_nodes.exe_types.param_types.parameter_image import ParameterImage
    from griptape_nodes.exe_types.param_types.parameter_string import ParameterString
    from griptape_nodes.files.file import File
    from griptape_nodes.files.path_utils import strip_windows_long_path_prefix
    from griptape_nodes.traits.options import Options
    try:
        from griptape_nodes.traits.widget import Widget
    except ImportError:
        Widget = None
    from _hmb_node_controls import create_image_canvas_loader
    from _hmb_image_generation import ImageGenerationBroker
    _PARAM_MODES = {ParameterMode.INPUT, ParameterMode.PROPERTY}
else:
    SuccessFailureNode = _hmb_runtime.GriptapeNodeUnavailable

import _hmb_broker_config as broker_config
from _hmb_image_generation import (
    ImageGenerationError, JOB_FAILURE_STATUSES, image_accounting,
    JOB_PENDING_STATUSES, prepare_invocation, validate_saved_result,
    BUILTIN_IMAGE_MODEL_PROFILES, CAPABILITIES_SCHEMA, model_defaults, parse_capabilities,
    serialize_option_schema, serialize_option_spec,
    GOOGLE_NATIVE_CONTRACT, NANO_BANANA_21_ID, NANO_BANANA_3_ID, image_job_failure_message,
)
from _hmb_project import PROJECTS, local_original_preview_url, relocate_production_projects_path, resolve_project_drive_path

logger = logging.getLogger(__name__)
_CHECKPOINT_SCHEMA = "hmb-personal-image-checkpoint-v1"
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}\Z")
_UNFINISHED = JOB_PENDING_STATUSES | {"submitting", "submission_unknown", "interrupted"}
_MODEL_SETTINGS_SCHEMA = "hmb-image-model-settings-v1"
_CORE_SETTINGS = ("task", "ratio", "image_size", "output_format")
_BUILTIN_PROFILES = {item.provider + "/" + item.model_id: item for item in BUILTIN_IMAGE_MODEL_PROFILES}
_NANO_BANANA_3_KEY = "google/" + NANO_BANANA_3_ID
_NANO_BANANA_3_LABEL = "nano banana3"
_SEEDREAM_55_KEY = "volcengine_ark/doubao-seedream-5-5-261028"
_SEEDREAM_55_LABEL = "Seedream 5.5"
_OFFLINE_IMAGE_MODEL_KEYS = (_NANO_BANANA_3_KEY, _SEEDREAM_55_KEY)
# Verified production choices for authoring when no live catalogue is loaded.
# Saved catalogues can predate 8K. Run still validates against the live Broker.
_OFFLINE_IMAGE_SETTINGS = {
    _NANO_BANANA_3_KEY: {
        "ratio": ("16:9", ("1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1", "4:3",
                          "4:5", "5:4", "8:1", "9:16", "16:9", "21:9")),
        "image_size": ("1K", ("1K", "2K", "4K", "8K")),
    },
    _SEEDREAM_55_KEY: {
        "ratio": ("16:9", ("1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "4:5", "5:4", "21:9")),
        "image_size": ("2K", ("1K", "1.5K", "2K")),
    },
}
_IMAGE_TASKS = {"Auto": None, "Text to Image": "text-to-image", "Image to Image": "image-to-image"}
_FIXED_MODEL_LABELS = {key: item.display_name for key, item in _BUILTIN_PROFILES.items()}
_FIXED_MODEL_LABELS[f"google/{NANO_BANANA_21_ID}"] = "Nano Banana 2.1"
_FIXED_MODEL_LABELS[_NANO_BANANA_3_KEY] = _NANO_BANANA_3_LABEL
_FIXED_MODEL_LABELS[_SEEDREAM_55_KEY] = _SEEDREAM_55_LABEL
_IMAGE_UI = "HMB_IMAGE_GENERATION_UI"
_IMAGE_GALLERY = "HMB_IMAGE_GENERATION_GALLERY"
_IMAGE_HISTORY = "HMB_IMAGE_GENERATION_HISTORY"
_IMAGE_RECOVERY_TASKS = "image_recovery_tasks"
_GALLERY_ACTION_SCHEMA = "hmb-image-gallery-action-v1"
_GALLERY_JOB_ID = re.compile(r"[a-f0-9]{32}\Z")
_BILLING_READ_TIMEOUT = 25
_IMAGE_BILLING = "hmb_image_billing_v1"


def _asset_billing(node: Any) -> tuple[str, str, str]:
    """Read the committed project and hierarchy in the owning flow, never the open picker."""
    import _hmb_shot_routing as routing
    from _hmb_connection_management import is_detached
    from _hmb_project import project_from_asset_payload

    _, nodes = routing._same_flow_nodes(node)
    sources = [item for item in nodes if callable(getattr(item, "_hmb_shot_hierarchy_snapshot", None))
               and callable(getattr(item, "_hmb_project_identity", None))
               and not getattr(item, "_hmb_node_deleted", False) and not is_detached(item)]
    if not sources:
        return "", "", ""
    if len(sources) != 1:
        return "", "", "이미지 어셋의 정산 프로젝트를 하나로 지정하세요."
    source = sources[0]
    state = source._current_state()
    hierarchy = state.get("shot_hierarchy") or {}
    if not any(state.get(key) for key in ("project_root", "project_id", "project_name")):
        if not hierarchy.get("project_identity"):
            return "", "", ""
        return "", "", "이미지 어셋의 프로젝트와 샷 연결을 확인하세요."
    project = project_from_asset_payload(state, default_legacy=False)["project_id"]
    members = hierarchy.get("members", [])
    if not members:
        return project, "", ""
    # The active slot may be an unassigned placeholder. Confirm that the
    # hierarchy still belongs to this exact project before reading its cuts.
    binding = source._hmb_shot_hierarchy_snapshot(
        state["shot_routing"]["channel_uuid"], members[0]["gp_shot_uuid"])
    if not binding:
        return project, "", "이미지 어셋의 프로젝트와 샷 연결을 확인하세요."
    episodes = set()
    for row in binding["members"]:
        name = row["source_name"]
        if row.get("origin") == "manual":
            name = routing.picker_source_name(name, typed=True) or name
        if episode := routing.hierarchy_parse_name(name)["episode"]:
            episodes.add(episode)
    if not episodes:
        return project, "", ""
    if len(episodes) != 1:
        return project, "", "정산할 에피소드가 여러 개입니다. 샷 구성을 확인하세요."
    episode = episodes.pop()
    image_accounting(project, episode)
    return project, episode, ""


@dataclass(frozen=True)
class _ImageOperation:
    id: str
    action: str
    token: threading.Event
    timeout: Any
    inputs: tuple[dict[str, Any], tuple[Any, ...], str] | None
    checkpoint: dict[str, Any] | None
    native: bool
    gallery_job_id: str | None = None

    @property
    def card_id(self) -> str:
        return self.gallery_job_id or self.id


@dataclass(frozen=True)
class _ImageReference:
    value: Any
    connected_original: bool = False
    stock_original: bool = False
    loader_source: str = ""
    catalog_reference: tuple[str, str, str, str] | None = None


class HMBImageGeneration(SuccessFailureNode):
    """One independent personal image workspace; models come from the Broker."""

    POLL_INTERVAL_SECONDS = 5
    POLL_TIMEOUT_SECONDS = 600

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._deleted = False
        self._operation_lock = threading.RLock()
        self._active_operations: dict[str, _ImageOperation] = {}
        self._native_operation: _ImageOperation | None = None
        self._status_request_id = ""
        self._button_futures: set[Any] = set()
        self._capabilities = None
        self._capability_origin = ""
        self._broker_factory = ImageGenerationBroker
        self._choices: dict[str, Options] = {}
        self._model_settings_ready = False
        self._restoring_model_settings = False
        self._selected_model = ""
        self._model_views: dict[str, dict[str, Any]] = {}
        self._cached_profiles: dict[str, Any] = {}
        self._active_option_parameters: dict[str, str] = {}
        self._option_bindings: dict[str, tuple[str, str]] = {}
        self._model_settings_error = ""
        self._model_label_keys: dict[str, str] = {}
        self._syncing_model_label = False
        self._generation_ui_revision = 0
        self._generation_ui_busy = False
        self._gallery_images: list[dict[str, str]] = []
        self._gallery_image_urls: dict[str, str] = {}
        self._gallery_image_ids: dict[str, str] = {}
        self._generation_cards: dict[str, dict[str, str]] = {}
        self._completed_gallery_jobs: deque[str] = deque(maxlen=64)
        self._inflight_gallery_jobs: set[str] = set()
        # Exact terminal receipts by widget stream, independent of the bounded
        # completion tail and visible error cards. Never serialized in a save.
        self._settled_gallery_jobs: dict[str, list[tuple[int, int]]] = {}
        self._recovery_gallery_cards: dict[str, str] = {}
        self._gallery_runtime_id = uuid4().hex
        self._gallery_revision = 0
        self._billing_revision = 0
        self._billing_source = ("", "", "")
        self._billing_projects: dict[str, list[str]] = {}
        self._billing_loading = False
        self._billing_notice = ""

        self.add_parameter(ParameterString(name=_IMAGE_UI, hide_label=True, default_value='{"busy":false,"revision":0}',
            settable=False, serializable=False, allowed_modes={ParameterMode.PROPERTY},
            ui_options={"display_name": "", "hide_label": True,
                "hide_handles": True, "is_full_width": True,
                "height": 64, "min_height": 64, "max_height": 64, "widget_height": 64,
                "expandable": False, "resizable": False, "compact": True}))
        self.add_parameter(ParameterInt(name="timeout", default_value=self.POLL_TIMEOUT_SECONDS,
            min_val=0, max_val=86400, allowed_modes=_PARAM_MODES,
            tooltip="Polling timeout in seconds. Set to 0 for no timeout."))
        # Native Options has no separate value/label mapping. Keep the original
        # serializable model_id for saved workflows, input edges and transport;
        # this property-only view displays names without changing that identity.
        self._add_choice("image_model", _NANO_BANANA_3_LABEL, [_FIXED_MODEL_LABELS[key] for key in _OFFLINE_IMAGE_MODEL_KEYS], "Image Model",
            allowed_modes={ParameterMode.PROPERTY}, serializable=False)
        self._add_choice("model_id", _NANO_BANANA_3_KEY, list(_OFFLINE_IMAGE_MODEL_KEYS), "Model ID",
            hide=True, hide_property=True)
        self._add_choice("task", "text-to-image", ["text-to-image", "image-to-image"], "Task",
            hide=True, hide_property=True)
        self._add_choice("image_task", "Auto", list(_IMAGE_TASKS), "Task",
            allowed_modes={ParameterMode.PROPERTY}, allow_custom=False)
        self.get_parameter_by_name("image_task").tooltip = (
            "Auto uses Image to Image when references are connected. "
            "Text to Image uses only the prompt. Image to Image requires a reference image.")
        self.add_parameter(ParameterString(name="prompt", default_value="", multiline=True,
            placeholder_text="Describe the image, or the changes to your reference images...",
            allowed_modes=_PARAM_MODES, ui_options={"display_name": "Prompt"}))
        self.add_parameter(ParameterButton(name="generate_image", label="이미지 생성",
            icon="image", serializable=False, on_click=self._on_generate))
        self.add_parameter(ParameterList(name="reference_images", type="ImageUrlArtifact",
            input_types=["ImageUrlArtifact", "ImageArtifact", "str", "list", "list[ImageArtifact]", "list[ImageUrlArtifact]"],
            default_value=[], allowed_modes={ParameterMode.INPUT},
            tooltip="이미지 출력 또는 원본 경로·URL을 연결합니다. 입력 순서대로 참조합니다.",
            ui_options={"display_name": "Input Images", "expander": True, "hide_property": True,
                "hmb_image_reference_ports": True}))
        self._add_choice("ratio", "", [], "Aspect Ratio")
        self._add_choice("image_size", "", [], "Resolution / 해상도")
        self._add_choice("output_format", "png", ["png"], "Output Format")
        self.get_parameter_by_name("image_size").tooltip = (
            "생성 해상도는 현재 선택한 모델의 Broker 지원 목록을 따릅니다.")
        self._generation_settings = ParameterGroup(name="Generation Settings", ui_options={"collapsed": True})
        self._generation_settings.add_child(ParameterBool(name="auto_image_resize", default_value=True,
            allowed_modes=_PARAM_MODES,
            tooltip="Reduce input references only when they exceed the model or request byte budget. "
                    "The original files and generated output resolution are unchanged.",
            ui_options={"display_name": "Auto Image Resize"}))
        self.add_node_element(self._generation_settings)
        # The gallery owns previews. The native Image Out and legacy alias
        # retain their original media type and connection identities.
        self.add_parameter(ParameterImage(name="image_url", default_value=None, settable=False,
            allowed_modes={ParameterMode.PROPERTY, ParameterMode.OUTPUT},
            hide=True, hide_property=True, hide_label=True,
            ui_options={"hide": True, "hide_property": True, "hide_handles": True}))
        self.add_parameter(ParameterImage(name="IMAGE_OUT", default_value=None, settable=False,
            allowed_modes={ParameterMode.PROPERTY, ParameterMode.OUTPUT},
            hide_property=True, ui_options={"display_name": "Image Out", "hide_property": True,
                "hide_handles": False, "hmb_blue_image_output": True},
            tooltip="Original image selected in the gallery."))
        if Widget is not None:
            self.add_parameter(ParameterString(name=_IMAGE_GALLERY, hide_label=True,
                # The SDK compares element defaults to a fresh node even when
                # the parameter value itself is excluded from serialization.
                default_value=self._gallery_value(active_job_count=0, include_runtime=False), serializable=False,
                allowed_modes={ParameterMode.PROPERTY},
                ui_options={"display_name": "", "hide_label": True, "hide_handles": True, "is_full_width": True,
                    "height": 200, "min_height": 200, "max_height": 200, "widget_height": 200,
                    "expandable": False, "resizable": False}))
        self._hmb_post_hydration_state_restore()
        self.add_parameter(ParameterDict(name=_IMAGE_HISTORY, default_value={}, settable=False,
            allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_property=True,
            ui_options={"hide": True, "hide_handles": True}))
        self.add_parameter(Parameter(name="all_images", output_type="list[ImageUrlArtifact]",
            type="list[ImageUrlArtifact]", default_value=[], settable=False,
            allowed_modes={ParameterMode.PROPERTY, ParameterMode.OUTPUT}, hide=True, hide_property=True,
            ui_options={"hide": True, "hide_handles": True}))
        self.add_parameter(ParameterString(name="text", default_value="", settable=False, multiline=True,
            allowed_modes={ParameterMode.PROPERTY, ParameterMode.OUTPUT}, hide=True, hide_property=True,
            ui_options={"hide": True, "hide_handles": True}))
        self._output_file = ProjectFileParameter(node=self, name="output_file", default_filename="hmb_image.jpeg",
            ui_options={"hide_handles": True})
        self._output_file.add_parameter()

        self.status_component = ExecutionStatusComponent(self,
            was_successful_modes={ParameterMode.PROPERTY}, result_details_modes={ParameterMode.PROPERTY},
            parameter_group_initially_collapsed=True, result_details_tooltip="개인 이미지 생성과 로컬 저장 상태입니다.")
        status = self.status_component.get_parameter_group()
        status.add_child(ParameterString(name="resume_task_id", default_value="", allowed_modes={ParameterMode.PROPERTY},
            tooltip="기존 작업 번호를 입력하면 새 이미지를 생성하지 않고 해당 작업만 조회합니다.",
            ui_options={"display_name": "조회할 작업 번호", "hide_handles": True}))
        for name, label, value in (
            ("generation_id", "작업 번호", ""), ("generation_status", "이미지 상태", "not_checked"),
            ("broker_status", "서버 연결", "서버의 이미지 생성 지원 여부를 확인하세요."),
        ):
            status.add_child(ParameterString(name=name, default_value=value, settable=False,
                allowed_modes={ParameterMode.PROPERTY}, ui_options={"display_name": label, "hide_handles": True}))
        status.add_child(ParameterButton(name="broker_connect_refresh", label="서버 연결 · 모델 새로고침",
            icon="refresh-cw", serializable=False, on_click=self._on_connect))
        status.add_child(ParameterButton(name="generation_refresh", label="기존 이미지 조회",
            icon="refresh-cw", serializable=False, on_click=self._on_retrieve))
        status.add_child(ParameterString(name="image_notice", default_value=(
            "이미지 비용은 선택한 프로젝트와 에피소드에 정산됩니다. 이미지는 로컬에 저장하고 웹에 게시하지 않습니다. "
            "서버 연결 · 모델 새로고침을 누르면 사용 가능한 모델을 확인합니다. API 키는 서버에서 관리합니다."),
            multiline=True, settable=False, serializable=False,
            allowed_modes={ParameterMode.PROPERTY},
            ui_options={"display_name": "안내", "hide_handles": True}))
        # Only stable recovery identity and the local path are kept here, never
        # a provider key, signed remote URL, image bytes or another user's record.
        self.add_parameter(ParameterDict(name="image_recovery", default_value={}, settable=False,
            allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_property=True,
            ui_options={"hide": True, "hide_handles": True}))
        self.add_parameter(ParameterDict(name=_IMAGE_RECOVERY_TASKS, default_value={}, settable=False,
            allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_property=True,
            ui_options={"hide": True, "hide_handles": True}))
        # Only UI profiles and authored scalar settings live here. Cached
        # profiles never authorize a model call; every new Run checks the Broker.
        self.add_parameter(ParameterDict(name="image_model_settings", default_value={}, settable=False,
            allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_property=True,
            ui_options={"hide": True, "hide_property": True, "hide_handles": True}))
        self._model_settings_ready = True
        initial_model = str(self.get_parameter_value("model_id"))
        self._model_views[initial_model] = {"core": {name: self.get_parameter_value(name) for name in _CORE_SETTINGS},
            "options": {}, "auto_image_resize": True}
        self._select_model_ui(initial_model, remember_current=False)
        from _hmb_shot_routing import schedule_post_registration_reconcile
        schedule_post_registration_reconcile(self)

    def _hmb_post_hydration_state_restore(self) -> None:
        if self._deleted or Widget is None:
            return
        for name in (_IMAGE_UI, _IMAGE_GALLERY):
            parameter = self.get_parameter_by_name(name)
            if parameter is not None:
                _hmb_runtime.ensure_parameter_widget(
                    parameter, Widget, name="HMBImageGenerationWidget", library="HMB_GP_Production",
                )

    def _billing_view(self, *, restore_choice: bool = True) -> dict[str, Any]:
        project, episode, problem = self._billing_source
        locked = bool(project)
        auto = bool(episode or problem)
        if not auto and restore_choice:
            choice = (self.metadata or {}).get(_IMAGE_BILLING)
            if (isinstance(choice, dict) and isinstance(choice.get("project_id"), str)
                    and choice["project_id"] in PROJECTS):
                project = project or choice["project_id"]
                if choice["project_id"] == project and choice.get("episode") in self._billing_projects.get(project, []):
                    episode = choice["episode"]
        return dict(mode="auto" if auto else "manual", project_id=project, episode=episode,
                    project_name=PROJECTS.get(project, {}).get("project_folder", ""),
                    project_locked=locked, revision=self._billing_revision, loading=self._billing_loading,
                    ready=bool(project and episode and not problem and not self._billing_loading),
                    message=problem or self._billing_notice,
                    projects=[dict(project_id=k, name=PROJECTS[k]["project_folder"], episodes=v)
                              for k, v in self._billing_projects.items()])

    def _sync_billing_source(self) -> bool:
        try:
            source = _asset_billing(self)
        except (KeyError, IndexError, ValueError, TypeError, RuntimeError, AttributeError):
            source = ("", "", "이미지 어셋의 프로젝트와 에피소드를 확인하세요.")
        if self._billing_source == source:
            return False
        # A different ImageAsset context must not revive a previous manual
        # episode when the original link disappears or is cleared.
        choice = (self.metadata or {}).get(_IMAGE_BILLING)
        if choice and (self._billing_source != ("", "", "") or source[1] or source[2]
                       or not isinstance(choice, dict) or choice.get("project_id") != source[0]):
            self.metadata = {k: v for k, v in self.metadata.items() if k != _IMAGE_BILLING}
        self._billing_source = source
        self._billing_revision += 1
        self._billing_loading = False
        self._billing_projects = {}
        self._billing_notice = ""
        return True

    def _hmb_post_registration_shot_discovery(self) -> None:
        self._hmb_follow_image_asset_project(None)

    def _hmb_follow_image_asset_project(self, _project: Any) -> None:
        with self._operation_lock:
            if not self._deleted and self._sync_billing_source():
                self._publish_gallery()

    def _billing_for_run(self) -> dict[str, str]:
        self._hmb_follow_image_asset_project(None)
        view = self._billing_view()
        if not view["ready"]:
            raise ImageGenerationError(view["message"] or "정산할 프로젝트와 에피소드를 선택하세요.",
                                       code="IMAGE_ACCOUNTING_REQUIRED")
        return image_accounting(view["project_id"], view["episode"])

    def _billing_action(self, action: dict[str, Any]) -> None:
        refresh = action["action"] == "billing_refresh"
        if self.lock or self._deleted:
            return
        self._sync_billing_source()
        view = self._billing_view()
        expected = {"schema", "action", "gallery_runtime_id", "billing_revision"}
        if not refresh:
            expected.update(("project_id", "episode"))
        first_read = refresh and action.get("gallery_runtime_id") == "" and action.get("billing_revision") == 0
        if (set(action) != expected or view["mode"] == "auto" or (self._billing_loading and not refresh)
                or not first_read and not self._billing_current(action)):
            self._publish_gallery()
            return
        project = action.get("project_id", view["project_id"])
        episode = action.get("episode", "")
        if not refresh:
            if (not isinstance(project, str) or not isinstance(episode, str)
                    or project and project not in self._billing_projects
                    or view["project_locked"] and project != view["project_id"]
                    or episode and (project != view["project_id"] or episode not in self._billing_projects.get(project, []))):
                self._publish_gallery()
                return
            self.metadata = {**(self.metadata or {}), _IMAGE_BILLING: dict(project_id=project, episode=episode)}
        self._billing_revision += 1
        self._billing_notice = ""
        if not refresh and (not project or episode or project == view["project_id"]):
            self._publish_gallery()
            return
        self._billing_loading = True
        self._publish_gallery()
        loop = getattr(getattr(self.engine, "event_manager", None), "event_loop", None)
        if not loop or not loop.is_running():
            self._billing_loading = False
            self._billing_notice = "작업을 연 뒤 정산 정보를 새로고침하세요."
            self._publish_gallery()
            return
        read = self._read_billing_catalog(project, self._billing_revision)
        try:
            future = asyncio.run_coroutine_threadsafe(read, loop)
        except RuntimeError:
            read.close()
            self._billing_loading = False
            self._billing_notice = "작업을 연 뒤 정산 정보를 새로고침하세요."
            self._publish_gallery()
            return
        self._button_futures.add(future)
        future.add_done_callback(self._button_futures.discard)

    def _billing_current(self, action: dict[str, Any]) -> bool:
        return (action.get("gallery_runtime_id") == self._gallery_runtime_id
                and type(action.get("billing_revision")) is int
                and action["billing_revision"] == self._billing_revision)

    async def _read_billing_catalog(self, project: str, revision: int) -> None:
        def ensure_current():
            if self._deleted or self._billing_revision != revision:
                raise asyncio.CancelledError

        try:
            from _hmb_shot_basket import read_only_shot_catalog
            response = await asyncio.wait_for(
                read_only_shot_catalog(self.engine, project, refresh=True, ensure_current=ensure_current),
                timeout=_BILLING_READ_TIMEOUT)
            ensure_current()
            projects = {r["id"].casefold(): [] for r in response["projects"] if r["id"].casefold() in PROJECTS}
            if project in projects and response["project_id"].casefold() == project and response["available"]:
                projects[project] = sorted({row["episode"] for row in response["tasks"]
                                            if re.fullmatch(r"e(?!000)[0-9]{3}", row.get("episode") or "")})
            notice = "CGT 배정 에피소드를 확인하고 새로고침하세요." if project and not projects.get(project) else ""
        except (asyncio.TimeoutError, asyncio.CancelledError):
            projects = {}
            notice = "정산 조회가 지연되거나 중단됐습니다. 새로고침하세요."
        except Exception:
            projects = {}
            notice = "정산 목록을 불러오지 못했습니다. 새로고침하세요."
        with self._operation_lock:
            ensure_current()
            self._billing_projects = projects
            self._billing_notice = notice
            self._billing_loading = False
            self._billing_revision += 1
            self._publish_gallery()

    def _add_choice(self, name: str, value: str, choices: list[str], label: str, *,
                    allow_custom: bool = True, **kwargs: Any) -> None:
        # Saved future model/options must survive an offline cold open. The
        # Broker capability validator, rather than a dropdown converter, is
        # the authority at submission time.
        trait = Options(choices=choices, allow_custom=allow_custom)
        self._choices[name] = trait
        modes = kwargs.pop("allowed_modes", _PARAM_MODES)
        self.add_parameter(ParameterString(name=name, default_value=value, allowed_modes=modes,
            traits={trait}, ui_options={"display_name": label, "hide_handles": True}, **kwargs))

    def _is_live(self, token: threading.Event | None = None) -> bool:
        # This predicate also runs in transport workers: no retained-engine
        # lookup or UI mutation is allowed here.
        return bool(not self._deleted and not self.lock and not self.is_cancellation_requested and
            (token is None or not token.is_set()))

    @property
    def _busy(self) -> bool:
        return bool(self._active_operations)

    def _publish(self, name: str, value: Any) -> None:
        try:
            self.parameter_output_values[name] = value
        except Exception:
            # Native tracked output dicts commit the value before emitting the
            # editor event. A disconnected editor must not undo that result.
            if self.parameter_output_values.get(name) is not value:
                raise
            logger.warning("%s image output retained; editor notification failed", self.name)
        with suppress(Exception):
            self.publish_update_to_parameter(name, value)
        if name in {"IMAGE_OUT", "image_url"}:
            self._propagate_image_output(name, value)

    def _propagate_image_output(self, name: str, value: ImageUrlArtifact) -> None:
        """Update existing native wires after a personal run or a gallery selection."""
        from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest

        with suppress(AttributeError, KeyError, RuntimeError):
            workflow = getattr(self, "workflow", None)
            if workflow is None:
                from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

                connections = GriptapeNodes.FlowManager().get_connections()
                send = self.engine.handle_request
            else:
                if workflow.closed or workflow.objects.get(self.name) is not self:
                    return
                connections = workflow.flows.connections
                send = workflow.handle_request
            for edge in connections.get_all_outgoing_connections(self):
                target = edge.target_node
                if edge.source_node is self and edge.source_parameter.name == name and not target.lock:
                    with suppress(Exception):
                        send(SetParameterValueRequest(node_name=target.name, parameter_name=edge.target_parameter.name,
                            value=value, data_type=edge.source_parameter.output_type,
                            incoming_connection_source_node_name=self.name, incoming_connection_source_parameter_name=name))

    def _local_image_display_artifact(self, artifact: Any) -> Any:
        """Read an existing original through the native local file server.

        This projection is display-only: stored outputs, downstream connections
        and recovery keep the original file identity. It performs no upload,
        copy, decode, provider request or file write.
        """
        if self._deleted or not isinstance(artifact, ImageUrlArtifact):
            return artifact
        source = artifact.value
        if (not isinstance(source, str) or not source or len(source) > 4096
                or re.search(r"[\x00-\x1f\x7f]", source)
                or (urlsplit(source).scheme and not re.match(r"^[A-Za-z]:[\\/]", source))):
            return artifact
        try:
            from griptape_nodes.drivers.storage.local_storage_driver import LocalStorageDriver
            driver = self.engine.static_files_manager.storage_driver
            if not isinstance(driver, LocalStorageDriver):
                return artifact  # Never publish personal media to a cloud driver.
            resolved = strip_windows_long_path_prefix(File(relocate_production_projects_path(source)).resolve())
            path = resolve_project_drive_path(Path(resolved), strict=True)
            details = path.stat()
            if not stat.S_ISREG(details.st_mode):
                return artifact
            identity = lambda stat: (stat.st_dev, stat.st_ino, stat.st_size,
                                     stat.st_mtime_ns, stat.st_ctime_ns)
            before = identity(details)
            url = local_original_preview_url(driver, path, details)
            if not url or before != identity(path.stat()) or self._deleted:
                return artifact
            key = (id(artifact), source, before, url)
            cache = getattr(self, "_local_image_display_cache", None)
            if not isinstance(cache, dict):
                cache = self._local_image_display_cache = {}
            if key in cache:
                return cache[key]
            projected = ImageUrlArtifact(value=url, name=artifact.name or path.name,
                meta=deepcopy(artifact.meta))
            # Saved legacy/canonical aliases may hydrate as distinct objects.
            # Keep both display identities stable across repeated snapshots.
            if len(cache) >= 2:
                cache.pop(next(iter(cache)))
            cache[key] = projected
            return projected
        except Exception:
            # An optional display failure cannot reverse a saved success.
            return artifact

    def get_display_value_for_output(self, parameter_name: str, output_value: Any) -> Any:
        # Native saved-output replay bypasses setters/after_value_set. The SDK
        # uses this hook for completion events and initial/reopened snapshots.
        if parameter_name in {"IMAGE_OUT", "image_url"}:
            projected = self._local_image_display_artifact(output_value)
            if projected is not output_value:
                return projected
        parent = getattr(super(), "get_display_value_for_output", None)
        return parent(parameter_name, output_value) if callable(parent) else output_value

    def _gallery_history(self) -> list[dict[str, str]]:
        value = self.get_parameter_value(_IMAGE_HISTORY)
        items = value.get("images", []) if isinstance(value, dict) else []
        entries = {}
        for entry in items if isinstance(items, list) else []:
            if not isinstance(entry, dict):
                continue
            ident, path = entry.get("id"), entry.get("path")
            if (isinstance(ident, str) and _IDENTIFIER.fullmatch(ident) and isinstance(path, str)
                    and 0 < len(path) <= 4096 and not re.search(r"[\x00-\x1f\x7f]", path)
                    and (file_path := Path(path)).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}):
                entries[ident] = {"id": ident, "path": path, "name": file_path.name}
        return list(entries.values())

    @staticmethod
    def _checkpoint_images(checkpoint: dict[str, Any]) -> list[dict[str, str]]:
        saved = checkpoint.get("saved_images", [])
        if not saved and checkpoint.get("saved_path"):
            saved = [{"index": checkpoint.get("saved_index", 0), "path": checkpoint["saved_path"]}]
        return [{"id": hashlib.sha256(f"{checkpoint['client_request_id']}:{entry['index']}".encode()).hexdigest(),
                 "path": entry["path"], "name": Path(entry["path"]).name} for entry in saved]

    def _remember_checkpoint_images(self, checkpoint: dict[str, Any]) -> None:
        removed = self._gallery_removed_ids()
        images = [entry for entry in self._checkpoint_images(checkpoint) if entry["id"] not in removed]
        image_ids = {entry["id"] for entry in images}
        history = self._gallery_history()
        self._store_gallery_history(images + [entry for entry in history if entry["id"] not in image_ids],
                                    self._gallery_selection(), removed)

    def _gallery_removed_ids(self) -> set[str]:
        state = self.get_parameter_value(_IMAGE_HISTORY)
        ids = state.get("removed_ids") if isinstance(state, dict) else None
        return {item for item in ids if isinstance(item, str) and _IDENTIFIER.fullmatch(item)} if isinstance(ids, list) else set()

    def _store_gallery_history(self, entries: list[dict[str, str]], selected: str, removed: set[str]) -> None:
        self.parameter_values[_IMAGE_HISTORY] = {"images": entries, "selected_id": selected, "removed_ids": sorted(removed)}

    def _gallery_selection(self) -> str:
        state = self.get_parameter_value(_IMAGE_HISTORY)
        selected = state.get("selected_id") if isinstance(state, dict) else None
        return selected if isinstance(selected, str) and _IDENTIFIER.fullmatch(selected) else ""

    def _merge_gallery_checkpoint(self, *, persist: bool = False) -> list[dict[str, str]]:
        removed = self._gallery_removed_ids()
        history = self._gallery_history()
        latest = []
        with suppress(ImageGenerationError):
            latest = self._checkpoint_images(self._checkpoint())
        if not (history or latest or removed):
            # Saves that predate task recovery can still have native image outputs.
            outputs = self.parameter_output_values
            batch = outputs.get("all_images") or self.get_parameter_value("all_images")
            artifacts = list(batch) if isinstance(batch, list) else []
            artifacts.extend(outputs.get(name) or self.get_parameter_value(name) for name in ("IMAGE_OUT", "image_url"))
            paths = dict.fromkeys(artifact.value for artifact in artifacts
                if isinstance(artifact, ImageUrlArtifact) and isinstance(artifact.value, str)
                and Path(artifact.value).is_absolute()
                and Path(artifact.value).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})
            latest = [{"id": hashlib.sha256(path.encode()).hexdigest(), "path": path, "name": Path(path).name}
                for path in paths]
        if not latest:
            return history
        history_ids = {entry["id"] for entry in history}
        merged = [entry for entry in latest if entry["id"] not in history_ids and entry["id"] not in removed] + history
        if persist and merged != history:
            self._store_gallery_history(merged, self._gallery_selection(), removed)
        return merged

    def _gallery_value(self, *, active_job_count: int, explicit_selection: str = "", include_runtime: bool = True,
                       recovery_invalid: bool = False) -> str:
        selected = explicit_selection
        if selected not in {entry["id"] for entry in self._gallery_images}:
            output = self.parameter_output_values.get("IMAGE_OUT") if include_runtime else None
            if isinstance(output, ImageUrlArtifact) and isinstance(output.value, str):
                selected = self._gallery_image_ids.get(output.value, "")
            else:
                selected = self._gallery_images[0]["id"] if self._gallery_images else ""
        return json.dumps({"kind": "gallery", "images": self._gallery_images,
            "billing": self._billing_view(restore_choice=include_runtime),
            "selected_image_id": selected, "selection_explicit": selected == explicit_selection and bool(selected),
            "jobs": list(self._generation_cards.values()), "completed_job_ids": list(self._completed_gallery_jobs),
            "settled_job_ranges": self._settled_gallery_jobs if include_runtime else {},
            "busy": self._generation_ui_busy, "generation_managed": True, "recovery_invalid": recovery_invalid,
            "active_job_count": active_job_count, "gallery_runtime_id": self._gallery_runtime_id if include_runtime else "",
            "gallery_revision": self._gallery_revision}, ensure_ascii=False)

    def _publish_gallery(self, *, refresh: bool = False, persist: bool = False) -> None:
        with self._operation_lock:
            entries = self._merge_gallery_checkpoint(persist=persist) if refresh else []
            if self.get_parameter_by_name(_IMAGE_GALLERY) is None:
                return
            if refresh:
                images = []
                urls = {}
                ids = {}
                for entry in entries:
                    path = entry["path"]
                    url = self._gallery_image_urls.get(path, "")
                    if not url:
                        artifact = ImageUrlArtifact(value=path, name=entry["name"])
                        projected = self._local_image_display_artifact(artifact)
                        url = projected.value if projected is not artifact else ""
                    urls[path] = url
                    ids.setdefault(path, entry["id"])
                    images.append({"id": entry["id"], "name": entry["name"], "url": url})
                self._gallery_image_urls = urls
                self._gallery_image_ids = ids
                self._gallery_images = images
            recovery_invalid = False
            try:
                records, _ = self._recovery_records()
                active_job_count = len(self._occupied_image_slots(records))
            except ImageGenerationError:
                # A malformed recovery never permits a new paid request.
                active_job_count = 0
                recovery_invalid = True
            self._gallery_revision += 1
            value = self._gallery_value(active_job_count=active_job_count, explicit_selection=self._gallery_selection(),
                                        recovery_invalid=recovery_invalid)
            self.parameter_values[_IMAGE_GALLERY] = value
            self._publish(_IMAGE_GALLERY, value)

    def _apply_gallery_action(self, value: Any) -> None:
        try:
            action = json.loads(value) if isinstance(value, str) and len(value) <= 1024 else None
        except ValueError:
            action = None
        if (self._deleted or not isinstance(action, dict)
                or action.get("schema") != _GALLERY_ACTION_SCHEMA):
            raise ValueError("현재 노드의 생성 이미지에서 선택하세요.")
        if action.get("action") in ("billing", "billing_refresh"):
            with self._operation_lock:
                self._billing_action(action)
            return
        if action.get("action") == "generate":
            job_id = action.get("job_id")
            if (set(action) != {"schema", "action", "job_id", "billing_revision", "gallery_runtime_id"}
                    or not isinstance(job_id, str) or not _GALLERY_JOB_ID.fullmatch(job_id)):
                raise ValueError("이미지 생성 요청 ID를 확인하세요.")
            if action.get("gallery_runtime_id") != self._gallery_runtime_id:
                # A delayed command from a retired node cannot reserve a new ID
                # or put a failure card into the replacement gallery.
                self._publish_gallery()
                return
            self._schedule("run", None, gallery_job_id=job_id, billing_action=action)
            return
        if self.lock:
            raise ValueError("현재 노드의 생성 이미지에서 선택하세요.")
        image_id = action.get("image_id")
        if not isinstance(image_id, str) or _IDENTIFIER.fullmatch(image_id) is None:
            raise ValueError("선택한 생성 이미지를 확인하세요.")
        with self._operation_lock:
            self._apply_gallery_image_action(action, image_id)

    def _apply_gallery_image_action(self, action: dict[str, Any], image_id: str) -> None:
        fields = {"schema", "action", "image_id"}
        removing = action.get("action") == "remove" and set(action) == fields
        removed = self._gallery_removed_ids()
        if removing and image_id in removed:
            self._publish_gallery()
            return
        entries = self._merge_gallery_checkpoint()
        image = next((entry for entry in entries if entry["id"] == image_id), None)
        if image is None:
            raise ValueError("선택한 생성 이미지를 찾을 수 없습니다.")
        if removing:
            removed.add(image_id)
            selected = self._gallery_selection()
            self._store_gallery_history([entry for entry in entries if entry["id"] != image_id],
                                        "" if selected == image_id else selected, removed)
            self._publish_gallery(refresh=True)
            return
        original = ImageUrlArtifact(value=image["path"], name=image["name"])
        if self._local_image_display_artifact(original) is original:
            raise ValueError("선택한 이미지 파일을 열 수 없습니다.")
        if action.get("action") == "load" and set(action) - {"drop_selection"} == fields | {"x", "y"}:
            path = Path(File(image["path"]).resolve())
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            create_image_canvas_loader(self, path, action["x"], action["y"],
                drop_selection=action.get("drop_selection"), generated_sha256=digest)
            return
        if action.get("action") != "select" or set(action) != fields:
            raise ValueError("지원하지 않는 이미지 갤러리 요청입니다.")
        self._store_gallery_history(entries, image_id, removed)
        self._publish("IMAGE_OUT", original)
        self._publish_gallery()

    def _set_generation_ui(self, busy: bool) -> None:
        self._generation_ui_busy = busy
        self._generation_ui_revision += 1
        self._publish(_IMAGE_UI, json.dumps({"busy": busy, "revision": self._generation_ui_revision}))
        self._publish_gallery()

    def _complete_success(self, details: str) -> None:
        # The validated file and immutable task have already been committed.
        # Status display is supplementary and cannot reverse that success.
        self._execution_succeeded = True
        self._publish("was_successful", True)
        self._publish("result_details", details)
        try:
            self._set_status_results(was_successful=True, result_details=details)
        except Exception:
            logger.warning("%s saved image succeeded; optional status notification failed", self.name)

    def _checkpoint(self) -> dict[str, Any]:
        raw = self.get_parameter_value("image_recovery")
        if not raw:
            return {}
        return self._validated_checkpoint(raw)

    @staticmethod
    def _validated_checkpoint(raw: Any) -> dict[str, Any]:
        if (not isinstance(raw, dict) or raw.get("schema") != _CHECKPOINT_SCHEMA
                or len(raw) > 20 or not all(isinstance(key, str) for key in raw)):
            raise ImageGenerationError("The saved image recovery record is invalid.")
        for name in ("client_request_id", "task_id", "provider", "model_id"):
            if not isinstance(raw.get(name), str) or _IDENTIFIER.fullmatch(raw[name]) is None:
                raise ImageGenerationError("The saved image task identity is invalid.")
        if (not isinstance(raw.get("status"), str)
                or raw["status"] not in _UNFINISHED | JOB_FAILURE_STATUSES | {"succeeded", "rejected"}):
            raise ImageGenerationError("The saved image task status is invalid.")
        broker_config.normalize_broker_base_url(raw.get("broker_url"))
        path = raw.get("output_path")
        if not isinstance(path, str) or not path or len(path) > 4096 or "\x00" in path:
            raise ImageGenerationError("The saved image output path is invalid.")
        if raw.get("provider_request_contract", "") not in {"", GOOGLE_NATIVE_CONTRACT}:
            raise ImageGenerationError("The saved image provider contract is invalid.")
        if raw.get("image_size", "") not in ("", "8K"):
            raise ImageGenerationError("The saved image resolution is invalid.")
        if "billing" in raw:
            billing = raw["billing"]
            if not isinstance(billing, dict) or image_accounting(billing.get("project_id"), billing.get("episode")) != billing:
                raise ImageGenerationError("저장된 이미지 정산 정보가 올바르지 않습니다.")
        if "result_count" in raw and (type(raw["result_count"]) is not int or not 1 <= raw["result_count"] <= 128):
            raise ImageGenerationError("The saved image result count is invalid.")
        entries = raw.get("saved_images", [])
        if (not isinstance(entries, list) or len(entries) > 128
                or any(not isinstance(entry, dict) or type(entry.get("index")) is not int
                    or not 0 <= entry["index"] < 128 or not isinstance(entry.get("path"), str)
                    or not entry["path"] or len(entry["path"]) > 4096 or "\x00" in entry["path"]
                    or not isinstance(entry.get("sha256"), str)
                    or re.fullmatch(r"[a-f0-9]{64}", entry["sha256"]) is None for entry in entries)
                or len({entry["index"] for entry in entries}) != len(entries)):
            raise ImageGenerationError("The saved image list is invalid.")
        return deepcopy(raw)

    def _recovery_tasks(self) -> dict[str, dict[str, Any]]:
        raw = self.get_parameter_value(_IMAGE_RECOVERY_TASKS) or {}
        if not isinstance(raw, dict):
            raise ImageGenerationError("The saved image task list is invalid.")
        records = {}
        for key, value in raw.items():
            checkpoint = self._validated_checkpoint(value)
            if key != checkpoint["client_request_id"]:
                raise ImageGenerationError("The saved image task identity is invalid.")
            records[key] = checkpoint
        return records

    def _owns_status(self, operation: _ImageOperation) -> bool:
        if self._native_operation is not None:
            return self._native_operation is operation
        return self._status_request_id == operation.id

    def _store_checkpoint(self, value: dict[str, Any], operation: _ImageOperation) -> None:
        with self._operation_lock:
            tasks = self.get_parameter_value(_IMAGE_RECOVERY_TASKS) or {}
            previous = self._checkpoint()
            next_tasks = dict(tasks)
            if self._checkpoint_needs_retrieval(previous):
                next_tasks.setdefault(previous["client_request_id"], previous)
            if self._checkpoint_needs_retrieval(value):
                next_tasks[value["client_request_id"]] = deepcopy(value)
            else:
                next_tasks.pop(value["client_request_id"], None)
            if next_tasks != tasks:
                self.parameter_values[_IMAGE_RECOVERY_TASKS] = next_tasks
            owns_status = self._owns_status(operation)
            # The visible status can already belong to a newer click whose
            # first checkpoint has not arrived. Keep the legacy recovery
            # record current until that newer checkpoint replaces it.
            if owns_status or previous.get("client_request_id") == value["client_request_id"]:
                self.parameter_values["image_recovery"] = deepcopy(value)
            if owns_status:
                self._publish("generation_id", "" if self._rejected_placeholder(value) else value["task_id"])
                self._publish("generation_status", value["status"])

    def _apply_capabilities(self, capabilities: Any, origin: str) -> None:
        self._capabilities, self._capability_origin = capabilities, origin
        for model in capabilities.models:
            self._cached_profiles[model.provider + "/" + model.model_id] = model
        self._update_model_choices()
        self._select_model_ui(str(self.get_parameter_value("model_id")))

    def _publish_selected_model_status(self, key: str) -> None:
        capabilities = self._capabilities
        queueing = capabilities is not None and capabilities._queue_admission is not None
        if key not in self._catalogue_model_keys():
            self._publish("broker_status",
                "기존 결과는 조회할 수 있습니다. 새 생성은 서버 연결 후 지원 모델을 선택하세요.")
            return
        active = self._advertised_model(capabilities, key)
        if (active is None or self._broker_output_format(key, active) is None
                or not queueing and (not capabilities.enabled or not active.enabled or not active.credential_ready)):
            self._publish("broker_status", f"{self._model_label(key)} · 서버 연결 · 모델 새로고침에서 모델 사용 가능 여부를 확인하세요.")
            return
        ready = {key for model in capabilities.models if model.enabled and model.credential_ready
                 if self._broker_output_format(key := f"{model.provider}/{model.model_id}", model) is not None}
        names = ", ".join(self._model_label(model_key) for model_key in self._catalogue_model_keys() if model_key in ready)
        self._publish("broker_status", f"사용 가능 · {names}" if capabilities.enabled and names else
            "점검 중에는 접수만 가능합니다. 점검 종료 후 생성 가능 여부를 다시 확인합니다."
            if queueing else
            "이미지 생성 준비 중입니다. 서버의 모델 설정과 API 키 등록 상태를 확인하세요.")

    def _catalogue_model_keys(self) -> list[str]:
        keys = list(_OFFLINE_IMAGE_MODEL_KEYS)
        if self._capabilities is not None:
            for model in self._capabilities.models:
                key = f"{model.provider}/{model.model_id}"
                if key not in keys and self._broker_output_format(key, model) is not None:
                    keys.append(key)
        return keys

    def _model_label(self, key: str) -> str:
        model = self._advertised_model(self._capabilities, key)
        return _FIXED_MODEL_LABELS.get(key, model.display_name if model else key)

    @staticmethod
    def _advertised_model(capabilities: Any, key: str) -> Any:
        return next((model for model in capabilities.models
                     if f"{model.provider}/{model.model_id}" == key), None) if capabilities is not None else None

    @staticmethod
    def _broker_output_format(key: str, model: Any) -> str | None:
        if model.provider_request_contract == GOOGLE_NATIVE_CONTRACT:
            return "native"
        if key == _NANO_BANANA_3_KEY or model.provider_request_contract:
            return None
        return model_defaults(model).get("output_format", model.output_formats[0])

    def _update_model_choices(self) -> None:
        self._set_choices("model_id", self._catalogue_model_keys())
        self._sync_model_label()

    def _sync_model_label(self) -> None:
        """A memory-only display view; labels never become model identities."""
        canonical = self.get_parameter_by_name("model_id")
        if not canonical.hide or not canonical.hide_property:
            # Legacy saved node-element metadata may restore its former visible
            # ID dropdown. Keep those input edges and values, show one selector.
            canonical.update_ui_options({"hide": True, "hide_property": True})
        selected = str(self.get_parameter_value("model_id"))
        labels = {}
        label = f"{self._model_label(selected)} (기존 결과 조회)"
        for key in self._catalogue_model_keys():
            name = self._model_label(key)
            if name in labels:
                name = f"{name} ({key})"
                while name in labels:
                    name += " ·"
            labels[name] = key
            if selected == key:
                label = name
        self._model_label_keys = labels
        self._set_choices("image_model", labels)
        self._syncing_model_label = True
        try:
            self._write_ui_value("image_model", label)
        finally:
            self._syncing_model_label = False
        parameter = self.get_parameter_by_name("image_model")
        parameter.tooltip = f"Actual model: {selected}"

    def _set_choices(self, name: str, values: Any) -> None:
        values = list(values)
        parameter = self.get_parameter_by_name(name)
        if self._choices[name].choices != values or parameter.ui_options.get("simple_dropdown") != values:
            # The setter updates the Options trait and compares the rendered
            # choices before and after. Pre-mutating the trait hides the change.
            parameter.update_ui_options({"simple_dropdown": values, "allow_custom": True})

    def _model_profile(self, key: str) -> Any:
        if self._capabilities is not None:
            actual = next((item for item in self._capabilities.models
                if item.provider + "/" + item.model_id == key), None)
            if actual is not None:
                return actual
        return self._cached_profiles.get(key) or _BUILTIN_PROFILES.get(key)

    @staticmethod
    def _profile_state(model: Any) -> dict[str, Any]:
        if model.provider_request_contract == GOOGLE_NATIVE_CONTRACT:
            result = json.loads(model._legacy_profile_json)
            result.update(enabled=False, credential_ready=False,
                provider_request_contract=model.provider_request_contract, native_contract=model.native_contract)
            return result
        result = {"provider": model.provider, "model_id": model.model_id, "display_name": model.display_name,
            "enabled": False, "credential_ready": False, "tasks": list(model.tasks),
            "aspect_ratios": list(model.aspect_ratios), "image_sizes": list(model.image_sizes),
            "output_formats": list(model.output_formats), "max_reference_images": model.max_reference_images,
            "max_reference_bytes": model.max_reference_bytes, "defaults": model_defaults(model)}
        if model.option_schema_revision:
            result["option_schema"] = serialize_option_schema(model.option_schema_revision, model.options)
        return result

    def _ui_option_specs(self, key: str, profile: Any) -> tuple[Any, ...]:
        if profile is not None and (profile.option_schema_revision
                                    or self._advertised_model(self._capabilities, key) is not None):
            return profile.options
        builtin = _BUILTIN_PROFILES.get(key)
        return builtin.options if builtin is not None else ()

    def _remember_model(self) -> None:
        if not self._selected_model or self._restoring_model_settings:
            return
        view = self._model_views.setdefault(self._selected_model, {"options": {}})
        view["core"] = {name: deepcopy(self.get_parameter_value(name)) for name in _CORE_SETTINGS}
        view["auto_image_resize"] = self.get_parameter_value("auto_image_resize")
        for key, name in self._active_option_parameters.items():
            view["options"][key] = deepcopy(self.get_parameter_value(name))

    def _store_model_settings(self) -> None:
        if not self._model_settings_ready or self._restoring_model_settings:
            return
        state = deepcopy(self._model_views)
        for key, view in state.items():
            profile = self._model_profile(key)
            if profile is not None:
                view["profile"] = self._profile_state(profile)
        snapshot = {"schema": _MODEL_SETTINGS_SCHEMA, "models": state}
        if self.get_parameter_value("image_model_settings") != snapshot:
            self.parameter_values["image_model_settings"] = snapshot

    def _write_ui_value(self, name: str, value: Any, *, preserve_scalar: bool = False) -> None:
        current = self.get_parameter_value(name)
        if type(current) is not type(value) or current != value:
            if preserve_scalar:
                # A server schema can change while an authored value is saved.
                # Do not let a numeric/boolean converter truncate that value.
                # Fresh authoritative model validation runs before submission.
                self.parameter_values[name] = deepcopy(value)
                self.publish_update_to_parameter(name, deepcopy(value))
            else:
                super().set_parameter_value(name, deepcopy(value), initial_setup=True, emit_change=False)
                if not getattr(self, "_hydrating_model_settings", False):
                    # Initial setup bypasses hooks and emits no value event.
                    # Queue the real value with the pending dropdown options.
                    self.get_parameter_by_name(name).track_change("value", self.get_parameter_value(name))

    @staticmethod
    def _option_parameter_name(model_key: str, spec: Any) -> str:
        descriptor = serialize_option_spec(spec)
        identity = json.dumps([model_key, spec.name, descriptor], sort_keys=True, separators=(",", ":"))
        return "model_option__" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]

    def get_parameter_by_name(self, param_name: str) -> Parameter | None:
        parameter = super().get_parameter_by_name(param_name)
        if (parameter is not None or not isinstance(param_name, str)
                or not param_name.startswith("model_option__")
                or not getattr(self, "_model_settings_ready", False)
                or self._restoring_model_settings or getattr(self, "_restoring_saved_port", False)):
            return parameter
        # The SDK resolves the port before dispatching a saved value or edge.
        # Recreate only exact descriptors belonging to a known model.
        for key, profile in (*self._cached_profiles.items(), *_BUILTIN_PROFILES.items()):
            for spec in self._ui_option_specs(key, profile):
                if param_name != self._option_parameter_name(key, spec):
                    continue
                self._restoring_saved_port = True
                try:
                    self._ensure_option_parameter(key, spec)
                    if param_name not in self._active_option_parameters.values():
                        self.hide_parameter_by_name(param_name)
                    return super().get_parameter_by_name(param_name)
                finally:
                    self._restoring_saved_port = False
        return None

    def get_element_by_name_and_type(self, elem_name: str, element_type=None):
        element = super().get_element_by_name_and_type(elem_name, element_type)
        if element is None and isinstance(elem_name, str) and elem_name.startswith("model_option__"):
            # Desktop replays saved UI details before setting values or edges.
            # Resolve the same exact model descriptor for both SDK lookup paths.
            port = self.get_parameter_by_name(elem_name)
            if element_type is None or isinstance(port, element_type):
                return port
        return element

    def _ensure_option_parameter(self, model_key: str, spec: Any) -> str:
        name = self._option_parameter_name(model_key, spec)
        cls = {"boolean": ParameterBool, "number": ParameterFloat, "integer": ParameterInt,
            "string": ParameterString}[spec.type]
        existing = self.get_parameter_by_name(name)
        # Native saved dynamic structure reopens as a generic Parameter. Rebuild
        # this unconnected property through public SDK APIs to restore typed
        # validation/traits; authored values are restored from the stable cache.
        if existing is not None and not isinstance(existing, cls) and not self._has_input_connection(existing):
            self.hide_parameter_by_name(name)
            self.remove_parameter_element(existing)
            existing = None
        if existing is None:
            # Persist these scalars normally. The SDK shares an identity-based
            # value pool: opting out True/False can otherwise also omit another
            # field containing that same interned scalar (including success).
            kwargs = {"name": name, "default_value": deepcopy(spec.default),
                "allowed_modes": _PARAM_MODES,
                "ui_options": {"display_name": spec.label},
                "tooltip": "Model option: " + spec.name}
            if spec.choices:
                kwargs["traits"] = {Options(choices=list(spec.choices), allow_custom=True)}
            if spec.type in {"number", "integer"}:
                slider = spec.minimum is not None and spec.maximum is not None
                # The SDK's step validator is anchored at zero. A model schema
                # may instead start at 0.05 with step 0.1. Show its step in the
                # native UI, and validate against its actual minimum at submit.
                if spec.step is not None:
                    kwargs["ui_options"]["step"] = spec.step
                kwargs.update(min_val=spec.minimum, max_val=spec.maximum, slider=slider, soft_limits=slider)
            existing = cls(**kwargs)
            existing.parent_element_name = self._generation_settings.name
            self.add_parameter(existing)
        self._option_bindings[name] = (model_key, spec.name)
        return name

    def _has_input_connection(self, parameter: Any) -> bool:
        # Hydration can restore a connected dynamic control as a generic
        # Parameter. Never replace it (or its edge) just to change its UI type.
        request_in_workflow = getattr(self, "_handle_request_in_workflow", None)
        if callable(request_in_workflow):
            from griptape_nodes.retained_mode.events.connection_events import ListConnectionsForNodeRequest

            result = request_in_workflow(ListConnectionsForNodeRequest(node_name=self.name, broadcast_result=False))
            # If the node is between workflows, keep the control until an
            # authoritative read confirms that it has no incoming edge.
            return not result.succeeded() or any(
                edge.target_parameter_name == parameter.name for edge in result.incoming_connections
            )
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        return bool(GriptapeNodes.FlowManager().get_connections()
            .get_incoming_connections_to_parameter(self, parameter))

    def _select_model_ui(self, key: str, *, remember_current: bool = True) -> None:
        if not self._model_settings_ready or self._restoring_model_settings:
            return
        if remember_current:
            self._remember_model()
        self._restoring_model_settings = True
        try:
            profile = self._model_profile(key)
            available = {}
            defaults = {}
            if profile is not None:
                available.update(task=profile.tasks, ratio=profile.aspect_ratios,
                                 image_size=profile.image_sizes, output_format=profile.output_formats)
                defaults.update(model_defaults(profile))
            if self._advertised_model(self._capabilities, key) is None:
                for name, (default, choices) in _OFFLINE_IMAGE_SETTINGS.get(key, {}).items():
                    available[name] = choices
                    defaults[name] = default
            fresh = key not in self._model_views
            view = self._model_views.setdefault(key, {"core": {}, "options": {}, "auto_image_resize": True})
            core = view["core"]
            if fresh:
                for name in _CORE_SETTINGS:
                    choices = available.get(name, ())
                    current = self.get_parameter_value(name)
                    core[name] = defaults.get(name, current if not choices or current in choices else choices[0])
                if profile is None and key in _OFFLINE_IMAGE_MODEL_KEYS:
                    core["output_format"] = "png"
            if profile is not None:
                self._set_choices("task", profile.tasks)
                self._set_choices("output_format", profile.output_formats)
            for name in ("ratio", "image_size"):
                choices = available.get(name, ())
                self._set_choices(name, choices)
                if choices and key in self._catalogue_model_keys() and core.get(name) not in choices:
                    core[name] = defaults.get(name, choices[0])
            if key == _SEEDREAM_55_KEY and profile is None:
                self._set_choices("output_format", ["png"])
                core["output_format"] = "png"
            elif profile is not None and core.get("output_format") not in profile.output_formats:
                core["output_format"] = defaults.get("output_format", profile.output_formats[0])
            for name, value in view.get("core", {}).items():
                self._write_ui_value(name, value)
            self._write_ui_value("auto_image_resize", view.get("auto_image_resize", True))
            active = {}
            for spec in self._ui_option_specs(key, profile):
                name = self._ensure_option_parameter(key, spec)
                active[spec.name] = name
                if spec.name not in view["options"]:
                    view["options"][spec.name] = deepcopy(spec.default)
                self._write_ui_value(name, view["options"][spec.name], preserve_scalar=True)
                self.show_parameter_by_name(name)
            for name in set(self._active_option_parameters.values()) - set(active.values()):
                self.hide_parameter_by_name(name)
            self._active_option_parameters = active
            self._selected_model = key
            self._sync_model_label()
            self._publish_selected_model_status(key)
            self.hide_parameter_by_name("task")
            fixed_format = profile is None or len(profile.output_formats) <= 1
            (self.hide_parameter_by_name if fixed_format else self.show_parameter_by_name)("output_format")
            # Reuse other models' controls, but discard superseded descriptors
            # of this model after hiding them. Schema refreshes stay bounded.
            for name, binding in tuple(self._option_bindings.items()):
                if binding[0] == key and name not in active.values():
                    self.hide_parameter_by_name(name)
                    if not self._has_input_connection(self.get_parameter_by_name(name)):
                        self.remove_parameter_element_by_name(name)
                        self._option_bindings.pop(name, None)
        finally:
            self._restoring_model_settings = False
        self._store_model_settings()

    def _restore_model_settings(self, raw: Any) -> None:
        try:
            if (not isinstance(raw, dict) or raw.get("schema") != _MODEL_SETTINGS_SCHEMA
                    or not isinstance(raw.get("models"), dict) or len(raw["models"]) > 128
                    or len(json.dumps(raw, ensure_ascii=False, allow_nan=False)) > 1024 * 1024):
                raise ValueError("Invalid saved model settings")
            views, profiles = {}, {}
            for key, value in raw["models"].items():
                if (not isinstance(key, str) or key.count("/") != 1
                        or not all(_IDENTIFIER.fullmatch(part) for part in key.split("/"))
                        or not isinstance(value, dict) or not isinstance(value.get("core"), dict)
                        or set(value["core"]) - set(_CORE_SETTINGS)
                        or any(not isinstance(item, str) or len(item) > 128 for item in value["core"].values())
                        or not isinstance(value.get("options"), dict) or len(value["options"]) > 32
                        or type(value.get("auto_image_resize")) is not bool):
                    raise ValueError("Invalid per-model saved settings")
                for name, item in value["options"].items():
                    if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", name)
                            or type(item) not in {str, bool, int, float}
                            or (type(item) is float and not math.isfinite(item))
                            or (isinstance(item, str) and (len(item) > 4096 or "\x00" in item))):
                        raise ValueError("Invalid saved option value")
                if "profile" in value:
                    profile = parse_capabilities({"schema": CAPABILITIES_SCHEMA, "version": 1,
                        "enabled": False, "persistence_scope": "personal_local", "models": [value["profile"]]}).models[0]
                    if profile.provider + "/" + profile.model_id != key:
                        raise ValueError("Saved model profile identity mismatch")
                    profiles[key] = profile
                views[key] = {name: deepcopy(value[name]) for name in ("core", "options", "auto_image_resize")}
            self._model_views, self._cached_profiles = views, profiles
            self._selected_model = ""
            for parameter in self.parameters:
                if parameter.name.startswith("model_option__"):
                    self.hide_parameter_by_name(parameter.name)
            self._active_option_parameters = {}
            self._model_settings_error = ""
            self._select_model_ui(str(self.get_parameter_value("model_id")), remember_current=False)
            # The constructor supplies the offline Pro controls. A saved Broker
            # profile may use different descriptors while another model is
            # selected. Remove those now-obsolete constructor controls as well.
            retained = {self._option_parameter_name(key, spec) for key in self._model_views
                for spec in self._ui_option_specs(key, self._model_profile(key))}
            # The SDK restores grouped options through group.add_child, bypassing
            # node.add_parameter. Keep restored ports in place (including wires),
            # but restore their origin so a second save emits Add before values.
            dynamic = getattr(self, "parameters_added_after_construction", None)
            for parameter in tuple(self.parameters):
                if parameter.name in retained:
                    if isinstance(dynamic, set) and (type(parameter) is Parameter or parameter.name not in self._option_bindings):
                        dynamic.add(parameter.name)
                elif parameter.name.startswith("model_option__"):
                    self.hide_parameter_by_name(parameter.name)
                    if not self._has_input_connection(parameter):
                        self.remove_parameter_element(parameter)
                        self._option_bindings.pop(parameter.name, None)
        except (ValueError, TypeError, ImageGenerationError) as exc:
            # Optional UI cache corruption must not turn an existing workflow
            # into an unloadable placeholder or start work with guessed inputs.
            self._model_settings_error = str(exc)
            logger.warning("%s has invalid saved image model settings", self.name)

    def set_parameter_value(self, param_name: str, value: Any, *, initial_setup: bool = False,
                            emit_change: bool = True, skip_before_value_set: bool = False) -> None:
        if param_name == _IMAGE_GALLERY:
            if not initial_setup:
                self._apply_gallery_action(value)
            return
        if initial_setup and param_name.startswith("model_option__") and self.get_parameter_by_name(param_name) is not None:
            # Replayed scalar values must keep their original type even when a
            # provider has since changed number -> integer (or boolean). They
            # are revalidated before a new create, never silently truncated.
            self.parameter_values[param_name] = deepcopy(value)
            binding = self._option_bindings.get(param_name)
            if binding:
                key, option = binding
                view = self._model_views.setdefault(key, {"core": {}, "options": {}, "auto_image_resize": True})
                view["options"][option] = deepcopy(value)
                self._store_model_settings()
            if emit_change:
                self.publish_update_to_parameter(param_name, deepcopy(value))
            return
        super().set_parameter_value(param_name, value, initial_setup=initial_setup,
            emit_change=emit_change, skip_before_value_set=skip_before_value_set)
        if initial_setup and param_name in {"image_recovery", "generation_id"}:
            # Legacy workflows may replay the old provisional ID in either order.
            with suppress(ImageGenerationError):
                saved = self._checkpoint()
                if self._rejected_placeholder(saved) and self.get_parameter_value("generation_id") == saved["task_id"]:
                    self._publish("generation_id", "")
        if initial_setup and param_name in {"image_recovery", _IMAGE_RECOVERY_TASKS}:
            with suppress(ImageGenerationError):
                records = self._recovery_tasks()
                primary = self._checkpoint()
                if self._checkpoint_needs_retrieval(primary):
                    records.setdefault(primary["client_request_id"], primary)
                for key, record in records.items():
                    if key not in self._active_operations:
                        self._update_generation_card(key, "interrupted", f"기존 작업 결과를 확인하세요. {record['task_id']}")
        if initial_setup and param_name in {_IMAGE_HISTORY, "image_recovery", _IMAGE_RECOVERY_TASKS, "all_images", "IMAGE_OUT", "image_url"} and value:
            self._publish_gallery(refresh=True)
        # SDK hydration suppresses value hooks. Element Add/Alter commands have
        # finished before values replay, so reuse them now without duplicate IDs.
        if initial_setup and getattr(self, "_model_settings_ready", False):
            self._hydrating_model_settings = True
            try:
                if param_name == "image_model_settings" and value:
                    self._restore_model_settings(value)
                elif param_name == "model_id" or param_name in _CORE_SETTINGS:
                    # Old workflows have no model-settings cache. Adopt their
                    # restored inputs instead of replacing them with defaults.
                    key = str(self.get_parameter_value("model_id"))
                    view = self._model_views.setdefault(key, {"options": {}, "auto_image_resize": True})
                    view["core"] = {name: deepcopy(self.get_parameter_value(name)) for name in _CORE_SETTINGS}
                    self._select_model_ui(key, remember_current=False)
            finally:
                self._hydrating_model_settings = False

    def after_value_set(self, parameter: Any, value: Any) -> None:
        super().after_value_set(parameter, value)
        if not getattr(self, "_model_settings_ready", False) or self._restoring_model_settings:
            return
        if parameter.name == "image_model":
            if not self._syncing_model_label:
                key = self._model_label_keys.get(str(value))
                if key is not None:
                    self.set_parameter_value("model_id", key)
                else:
                    self._sync_model_label()
        elif parameter.name == "model_id":
            self._model_settings_error = ""
            self._select_model_ui(str(value))  # Memory-only; no fetch or inference.
        elif parameter.name == "image_model_settings" and value:
            self._restore_model_settings(value)
        elif parameter.name in self._option_bindings:
            model, key = self._option_bindings[parameter.name]
            self._model_views.setdefault(model, {"options": {}})["options"][key] = deepcopy(value)
            self._store_model_settings()
        elif parameter.name in _CORE_SETTINGS or parameter.name == "auto_image_resize":
            self._remember_model()
            self._store_model_settings()

    def _gallery_job_settled(self, job_id: str) -> bool:
        ranges = self._settled_gallery_jobs.get(job_id[:24], ())
        sequence = int(job_id[24:], 16)
        index = bisect_left(ranges, sequence, key=lambda span: span[1])
        return index < len(ranges) and ranges[index][0] <= sequence

    def _settle_gallery_job(self, job_id: str | None) -> None:
        if job_id is None:  # Native button or workflow execution
            return
        self._inflight_gallery_jobs.discard(job_id)
        # A 96-bit random mount ID and an unsigned 32-bit sequence still fit
        # the existing 32-hex command and broker idempotency key. Merge only
        # adjacent receipts, never a missing or still-running request.
        ranges = self._settled_gallery_jobs.setdefault(job_id[:24], [])
        sequence = int(job_id[24:], 16)
        index = bisect_left(ranges, sequence, key=lambda span: span[1])
        if index < len(ranges) and ranges[index][0] <= sequence:
            return
        left = index - 1 if index and ranges[index - 1][1] == sequence - 1 else index
        right = index + 1 if index < len(ranges) and ranges[index][0] == sequence + 1 else index
        start = ranges[left][0] if left < index else sequence
        end = ranges[index][1] if right > index else sequence
        ranges[left:right] = [(start, end)]

    def _schedule(self, action: str, details: Any, *, gallery_job_id: str | None = None,
                  billing_action: dict[str, Any] | None = None) -> NodeMessageResult:
        with self._operation_lock:
            operation = None
            try:
                if gallery_job_id is not None and (gallery_job_id in self._generation_cards
                        or gallery_job_id in self._inflight_gallery_jobs or self._gallery_job_settled(gallery_job_id)):
                    self._publish_gallery()
                    return NodeMessageResult(success=True, details="Image request already acknowledged.",
                        response=details, altered_workflow_state=False)
                if gallery_job_id is not None:
                    self._inflight_gallery_jobs.add(gallery_job_id)
                if billing_action is not None and not self._billing_current(billing_action):
                    raise ImageGenerationError("정산 대상이 변경되었습니다. 다시 확인하세요.", code="IMAGE_ACCOUNTING_CHANGED")
                loop = self.engine.event_manager.event_loop
                if loop is None or not loop.is_running():
                    raise RuntimeError("Engine loop unavailable")
                operation = self._prepare_operation(action, gallery_job_id=gallery_job_id, billing_action=billing_action)
                if operation is None:
                    if gallery_job_id is not None:
                        raise ImageGenerationError("이미지 작업이 이미 진행 중이거나 노드가 잠겨 있습니다.")
                    return NodeMessageResult(success=True, details="Image action already running or node locked; no duplicate request.",
                        response=details, altered_workflow_state=False)
                self._schedule_action(operation, loop)
            except Exception as exc:
                message = str(exc) if isinstance(exc, ImageGenerationError) else "Engine is not ready. Retry after the workflow opens."
                if action == "run" and operation is None:
                    self._settle_gallery_job(gallery_job_id)
                    self._update_generation_card(gallery_job_id or "img-" + uuid4().hex, "failed", message)
                    self._publish_gallery()
                return NodeMessageResult(success=False, details=message,
                    response=details, altered_workflow_state=False)
        return NodeMessageResult(success=True, details="Image generation started in the background." if action == "run"
            else "Image action scheduled in the background.",
            response=details, altered_workflow_state=False)

    def _schedule_action(self, operation: _ImageOperation, loop: asyncio.AbstractEventLoop) -> None:
        coroutine = self._run_operation(operation)
        try:
            future = asyncio.run_coroutine_threadsafe(coroutine, loop)
        except Exception:
            coroutine.close()
            self._finish_operation(operation, "failed", "이미지 생성을 시작하지 못했습니다.")
            raise
        self._button_futures.add(future)

        def finished(done: Any) -> None:
            with self._operation_lock:
                self._button_futures.discard(done)
                if done.cancelled():
                    self._finish_operation(operation, "interrupted", "이미지 생성 확인이 중단되었습니다.")

        future.add_done_callback(finished)

    @staticmethod
    def _rejected_placeholder(checkpoint: dict[str, Any]) -> bool:
        return (checkpoint.get("status") == "rejected"
                and checkpoint["task_id"] == checkpoint["client_request_id"])

    @staticmethod
    def _checkpoint_needs_retrieval(checkpoint: dict[str, Any]) -> bool:
        result_count = checkpoint.get("result_count", 0)
        return checkpoint.get("status") in _UNFINISHED or (
            checkpoint.get("status") == "succeeded" and (not checkpoint.get("saved_path")
                or len(checkpoint.get("saved_images", [])) < result_count))

    def _recovery_records(self) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
        primary = self._checkpoint()
        records = self._recovery_tasks()
        if primary:
            records[primary["client_request_id"]] = primary
        return records, primary

    def _occupied_image_slots(self, records: dict[str, dict[str, Any]]) -> set[str]:
        return {item.id for item in self._active_operations.values() if item.action != "connect"} | {
            key for key, checkpoint in records.items() if checkpoint["status"] in _UNFINISHED
        }

    def _checkpoint_for_action(self, action: str, records: dict[str, dict[str, Any]], primary: dict[str, Any],
                               *, other_images_running: bool) -> dict[str, Any] | None:
        resume = str(self.get_parameter_value("resume_task_id") or "").strip()
        if action == "run" and other_images_running and not resume:
            return None
        if resume:
            for checkpoint in reversed(records.values()):
                if resume in {checkpoint["client_request_id"], checkpoint["task_id"]}:
                    return checkpoint
            raise ImageGenerationError("Use the saved Task ID of this image node to retrieve its result.")
        pending = [checkpoint for checkpoint in records.values() if self._checkpoint_needs_retrieval(checkpoint)]
        if pending:
            return next((checkpoint for checkpoint in reversed(pending)
                         if checkpoint["client_request_id"] not in self._active_operations), pending[-1])
        if action == "retrieve":
            if not primary:
                raise ImageGenerationError("Use the saved Task ID of this image node to retrieve its result.")
            return primary
        return None

    def _prepare_operation(self, action: str, *, native: bool = False,
                           gallery_job_id: str | None = None,
                           billing_action: dict[str, Any] | None = None) -> _ImageOperation | None:
        if not self._is_live() or (native and self._native_operation is not None):
            return None
        if action == "connect" and "connect" in self._active_operations:
            return None
        other_images_running = any(item.action != "connect" for item in self._active_operations.values())
        checkpoint = None
        request_id = "connect"
        if action != "connect":
            records, primary = self._recovery_records()
            checkpoint = self._checkpoint_for_action(action, records, primary, other_images_running=other_images_running)
            if checkpoint is not None:
                action = "retrieve"
                request_id = checkpoint["client_request_id"]
                if request_id in self._active_operations:
                    return None
            else:
                request_id = gallery_job_id or "img-" + uuid4().hex
                if request_id in records or request_id in self._active_operations:
                    return None
        inputs = self._capture_inputs() if action == "run" else None
        if inputs is not None:
            # Only a new job needs a billing selection. Recovery keeps the
            # original task even after changing projects or reopening old files.
            inputs[0]["billing"] = self._billing_for_run()
            if billing_action is not None and not self._billing_current(billing_action):
                raise ImageGenerationError("정산 대상이 변경되었습니다. 다시 확인하세요.", code="IMAGE_ACCOUNTING_CHANGED")
        operation = _ImageOperation(request_id, action, threading.Event(), self.get_parameter_value("timeout"),
            inputs, checkpoint, native, gallery_job_id)
        if action != "connect" and not other_images_running:
            # Archive an older single-task recovery result before replacing its visible checkpoint.
            self._publish_gallery(refresh=True, persist=True)
        self._active_operations[operation.id] = operation
        if native:
            self._native_operation = operation
        if action != "connect":
            self._status_request_id = operation.id
            if checkpoint is not None:
                previous_card = self._recovery_gallery_cards.pop(operation.id, operation.id)
                if previous_card != operation.card_id:
                    self._generation_cards.pop(previous_card, None)
                if operation.card_id != operation.id:
                    self._recovery_gallery_cards[operation.id] = operation.card_id
            self._update_generation_card(operation.card_id, "generating")
            self._set_generation_ui(True)
        return operation

    def _finish_operation(self, operation: _ImageOperation, state: str, message: str = "") -> None:
        if self._active_operations.get(operation.id) is not operation:
            return
        del self._active_operations[operation.id]
        operation.token.set()
        if self._native_operation is operation:
            self._native_operation = None
        if operation.action == "connect" or self._deleted:
            return
        self._settle_gallery_job(operation.gallery_job_id)
        if state == "succeeded":
            self._generation_cards.pop(operation.card_id, None)
            self._completed_gallery_jobs.append(operation.card_id)
            self._recovery_gallery_cards.pop(operation.id, None)
        else:
            self._update_generation_card(operation.card_id, state, message)
        self._set_generation_ui(any(item.action != "connect" for item in self._active_operations.values()))

    def _update_generation_card(self, image_id: str, state: str, message: str = "") -> None:
        self._generation_cards[image_id] = {"id": image_id, "state": state, "message": message}
        finished = [key for key, detail in self._generation_cards.items() if detail["state"] in {"failed", "interrupted"}]
        for key in finished[:-20]:
            del self._generation_cards[key]

    def _on_connect(self, _button: Any, details: Any) -> NodeMessageResult:
        return self._schedule("connect", details)

    def _on_generate(self, _button: Any, details: Any) -> NodeMessageResult:
        return self._schedule("run", details)

    def _on_retrieve(self, _button: Any, details: Any) -> NodeMessageResult:
        return self._schedule("retrieve", details)

    def _resolve_reference(self, item: Any) -> Any:
        if isinstance(item, dict) and "value" in item:
            item = item["value"]
        value = getattr(item, "value", item)
        if not isinstance(value, (str, bytes, Path)) and getattr(item, "base64", None):
            value = item.base64
        if isinstance(value, bytes):
            return value
        if not isinstance(value, (str, Path)):
            raise ImageGenerationError("Connect a supported input image artifact or file.")
        if not str(value).startswith("data:"):
            workflow = getattr(self, "workflow", None)
            source = relocate_production_projects_path(str(value))
            if source.startswith(("http://", "https://")):
                return self._local_reference_url_paths(source) or source
            file = File(source, workflow=workflow) if workflow is not None else File(source)
            resolved = relocate_production_projects_path(strip_windows_long_path_prefix(file.resolve()))
            if Path(resolved).is_absolute():
                return Path(resolved)
            return resolved
        return value

    def _local_reference_url_paths(self, url: str) -> tuple[Path, ...]:
        """Recognize only this engine's local static routes, with no HTTP request."""
        from griptape_nodes.drivers.storage.local_storage_driver import LocalStorageDriver

        driver = self.engine.static_files_manager.storage_driver
        if not isinstance(driver, LocalStorageDriver):
            return ()
        loopback = {"localhost", "127.0.0.1", "::1"}
        try:
            address, base = urlsplit(url, allow_fragments=False), urlsplit(driver.base_url)
            if (address.scheme != base.scheme or address.hostname not in loopback or base.hostname not in loopback
                    or address.port != base.port or address.username or address.password):
                return ()
        except ValueError:
            return ()
        workspace_route = base.path.rstrip("/") + "/"
        external_route = workspace_route.rsplit("/workspace/", 1)[0] + "/external/"
        paths = []
        for url_path in dict.fromkeys((address.path, unquote(address.path))):
            if url_path.startswith(workspace_route):
                relative = Path(url_path[len(workspace_route):])
                if relative.anchor:
                    continue
                path = driver.workspace_directory / relative
            elif url_path.startswith(external_route):
                target = url_path[len(external_route):]
                path = Path(target if re.match(r"^[A-Za-z]:/", target) else "/" + target)
            else:
                continue
            if path.is_absolute() and ".." not in path.parts and "\x00" not in str(path):
                paths.append(Path(relocate_production_projects_path(path)))
        return tuple(dict.fromkeys(paths))

    def _connected_reference_sources(self, parameter: ParameterList) -> tuple[dict[str, _ImageReference], bool]:
        """Capture the selected original from each supported native input edge."""
        from griptape_nodes.node_library.library_registry import LibraryRegistry
        from HMBImageLoader import IMAGE_LOADER_SOURCE

        workflow = getattr(self, "workflow", None)
        if workflow is None:
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

            connections = GriptapeNodes.FlowManager().get_connections()
        else:
            if workflow.closed or workflow.objects.get(self.name) is not self:
                return {}, False
            connections = workflow.flows.connections

        def registered(library: str, name: str) -> type | None:
            with suppress(AttributeError, KeyError, RuntimeError, ValueError):
                return LibraryRegistry.get_library(library).get_node_class(name)
            return None

        kinds = {"HMBImageLoader": "HMB_GP_Production", "HMBImageGeneration": "HMB_GP_Production",
            "LoadImage": "Griptape Nodes Library"}
        registered_types = {}
        sources = {}
        parent_connected = False
        for slot in (parameter, *parameter.get_child_parameters()):
            for edge in connections.get_incoming_connections_to_parameter(self, slot):
                node, port = edge.source_node, edge.source_parameter.name
                if edge.target_node is not self:
                    continue
                parent_connected |= slot is parameter
                if workflow is not None and workflow.objects.get(node.name) is not node:
                    continue
                kind = type(node).__name__
                if kind not in kinds:
                    continue
                if kind not in registered_types:
                    registered_types[kind] = registered(kinds[kind], kind)
                if type(node) is not registered_types[kind]:
                    continue
                if kind == "LoadImage" and port in {"path", "image"}:
                    # The native path property is already authored before its
                    # output and the target slot have replayed on cold open.
                    value = node.get_parameter_value("path")
                    selected = self._resolve_reference(value) if value else None
                    loaded = node.get_parameter_value("image")
                    if port == "image" and loaded:
                        original = self._resolve_reference(loaded)
                        if selected is None:
                            selected = original
                        elif original != selected:
                            paths = tuple(item for item in (original if isinstance(original, tuple) else (original,))
                                if item in (selected if isinstance(selected, tuple) else (selected,)))
                            if not paths:
                                raise ImageGenerationError("Load Image의 원본 경로와 연결된 이미지가 다릅니다. 이미지를 다시 선택하세요.",
                                    code="INVALID_REFERENCE")
                            selected = paths
                    if selected is None:
                        raise ImageGenerationError("연결한 Load Image에서 원본 이미지를 선택하세요.", code="INVALID_REFERENCE")
                    sources[slot.name] = _ImageReference(selected, stock_original=bool(value))
                elif (kind == "HMBImageLoader" and port in {"IMAGE_OUT", "path"}
                        or kind == "HMBImageGeneration" and port in {"IMAGE_OUT", "image_url"}):
                    output = node.parameter_output_values.get(port)
                    loader = kind == "HMBImageLoader"
                    if loader and node.canvas_source_state()[1] == "loading":
                        raise ImageGenerationError("연결한 이미지 로더가 원본을 불러오는 중입니다. 불러온 뒤 다시 시도하세요.",
                            code="INVALID_REFERENCE")
                    if not output or (loader and node.canvas_source_state()[1] not in {"ready", "preview_unavailable"}):
                        raise ImageGenerationError("연결한 노드의 원본 이미지를 불러온 뒤 다시 시도하세요.",
                            code="INVALID_REFERENCE")
                    value = self._resolve_reference(output)
                    catalog_reference = None
                    loader_source = ""
                    if loader:
                        original_path = node.parameter_output_values.get("path")
                        if not original_path or self._resolve_reference(original_path) != value:
                            raise ImageGenerationError("연결한 이미지 로더의 원본 경로를 확인해 주세요.", code="INVALID_REFERENCE")
                        catalog_reference = node.canvas_catalog_reference()
                        loader_source = node.get_parameter_value(IMAGE_LOADER_SOURCE) or ""
                    sources[slot.name] = _ImageReference(value, connected_original=True, loader_source=loader_source,
                        catalog_reference=catalog_reference)
        return sources, parent_connected

    async def _prepare_references(self, references: tuple[_ImageReference, ...]) -> tuple[Path, ...]:
        from HMBImageAssetLibrary import (PRODUCTION_PROJECTS_ROOT, _registered_source_paths, require_registered_shared_image,
            resolve_generator_catalog_canvas_original, resolve_legacy_image_asset_canvas_original)

        workspace = Path(self.engine.config_manager.workspace_path)
        shared = Path(PRODUCTION_PROJECTS_ROOT)

        def prepare_path(value: Any, reference: _ImageReference) -> Path:
            if reference.catalog_reference is not None:
                original = resolve_generator_catalog_canvas_original(*reference.catalog_reference)
                if original != value:
                    raise ValueError("연결한 이미지 로더의 원본이 변경되었습니다. ImageAsset에서 다시 선택하세요.")
                return original
            if isinstance(value, Path) and value.is_absolute() and not value.drive.startswith("\\\\"):
                in_workspace = value.is_relative_to(workspace)
                in_shared = value.is_relative_to(shared)
                if in_shared and reference.loader_source:
                    original = resolve_legacy_image_asset_canvas_original(reference.loader_source)
                    if original is not None and original == value:
                        return original
                if reference.stock_original or (not in_shared and (reference.connected_original or in_workspace)):
                    _, original = _registered_source_paths(value)
                    if not original.drive.startswith("\\\\") and original.is_relative_to(shared) == in_shared:
                        if reference.stock_original or reference.connected_original or original.is_relative_to(workspace.resolve(strict=True)):
                            return original
            return require_registered_shared_image(value)

        def prepare(reference: _ImageReference) -> Path:
            if not isinstance(reference.value, tuple):
                return prepare_path(reference.value, reference)
            originals = set()
            for candidate in reference.value:
                with suppress(ValueError):
                    originals.add(prepare_path(candidate, reference))
            if len(originals) != 1:
                raise ValueError("원본 주소가 없거나 여러 파일을 가리킵니다. 원본 이미지 경로를 다시 선택하세요.")
            return originals.pop()

        try:
            return await asyncio.to_thread(lambda: tuple(prepare(reference) for reference in references))
        except ValueError as exc:
            raise ImageGenerationError(str(exc), code="INVALID_REFERENCE") from exc

    def _capture_inputs(self) -> tuple[dict[str, Any], tuple[Any, ...], str]:
        if self._model_settings_error:
            raise ImageGenerationError("Saved image model settings are invalid. Select the model again before generating.")
        self._remember_model()
        self._store_model_settings()
        inputs = {key: deepcopy(self.get_parameter_value(key)) for key in (
            "model_id", "prompt", "ratio", "image_size", "output_format")}
        selected = inputs["model_id"]
        if not isinstance(selected, str) or selected.count("/") != 1:
            raise ImageGenerationError("Select an image model from the Broker catalogue.")
        # Saved model IDs may predate or outlive locally cached profiles.
        # Only this invocation's fresh Broker catalogue authorizes a submission.
        inputs["model_options"] = deepcopy(self._model_views.get(selected, {}).get("options", {}))
        inputs["auto_image_resize"] = self.get_parameter_value("auto_image_resize")
        inputs["provider"], inputs["model_id"] = selected.split("/", 1)
        selected_task = self.get_parameter_value("image_task")
        if selected_task not in _IMAGE_TASKS:
            raise ImageGenerationError("Task에서 Auto, Text to Image 또는 Image to Image를 선택하세요.")
        task = _IMAGE_TASKS[selected_task]
        refs = () if task == "text-to-image" else self._capture_reference_inputs()
        if task == "image-to-image" and not refs:
            raise ImageGenerationError("Image to Image에는 참조 이미지가 한 장 이상 필요합니다.", code="INVALID_REFERENCE")
        inputs["task"] = task or ("image-to-image" if refs else "text-to-image")
        output = str(self._output_file.build_file(_index=1).resolve())
        if urlsplit(output).scheme in {"http", "https", "file"}:
            raise ImageGenerationError("Select a local image output path.")
        return inputs, refs, output

    def _capture_reference_inputs(self) -> tuple[_ImageReference, ...]:
        reference_list = self.get_parameter_by_name("reference_images")
        connected, parent_connected = self._connected_reference_sources(reference_list)
        if connected:
            refs = [connected.get(reference_list.name, self.parameter_values.get(reference_list.name)) if parent_connected else None]
            refs.extend(connected.get(row.name, self.get_parameter_value(row.name)) for row in reference_list.get_child_parameters())
        else:
            refs = self.get_parameter_value(reference_list.name)
        def flatten(values: Any, depth: int = 0) -> list[Any]:
            if depth > 16:
                raise ImageGenerationError("Image reference nesting exceeds the supported depth.")
            if isinstance(values, (list, tuple)):
                return [item for value in values for item in flatten(value, depth + 1)]
            return [] if values is None or isinstance(values, str) and not values else [values]
        return tuple(item if isinstance(item, _ImageReference) else _ImageReference(self._resolve_reference(item))
            for item in deepcopy(flatten(refs)))

    @staticmethod
    def _options_for_capabilities(capabilities: Any, inputs: dict[str, Any]) -> dict[str, Any]:
        """Prepare using the exact live Broker profile, before reading references."""
        inputs = deepcopy(inputs)
        key = f"{inputs['provider']}/{inputs['model_id']}"
        label = _FIXED_MODEL_LABELS.get(key, key)
        model = HMBImageGeneration._advertised_model(capabilities, key)
        if model is None:
            raise ImageGenerationError(f"{label} 모델이 현재 Broker에 등록되지 않았습니다.", code="IMAGE_MODEL_REQUIRED")
        requires_readiness = capabilities._queue_admission is None
        if requires_readiness and (not capabilities.enabled or not model.enabled):
            raise ImageGenerationError(f"{label} 모델이 현재 Broker에서 비활성화되어 있습니다.", code="IMAGE_MODEL_DISABLED")
        if requires_readiness and not model.credential_ready:
            raise ImageGenerationError(f"{label} 모델의 Broker API 키가 준비되지 않았습니다.", code="IMAGE_CREDENTIAL_NOT_READY")
        output = HMBImageGeneration._broker_output_format(key, model)
        if output is None:
            raise ImageGenerationError(f"{label} 모델의 이미지 출력 계약이 준비되지 않았습니다.",
                code="IMAGE_NATIVE_CONTRACT_REQUIRED" if key == _NANO_BANANA_3_KEY else "IMAGE_OPTION_UNSUPPORTED")
        if output != "native":
            output = inputs["output_format"] or output
            if output not in model.output_formats:
                raise ImageGenerationError(f"{label}에서 선택한 출력 형식을 지원하지 않습니다.", code="IMAGE_OPTION_UNSUPPORTED")
        if inputs["task"] not in model.tasks:
            raise ImageGenerationError(f"{label}에서 선택한 Task를 지원하지 않습니다.", code="IMAGE_OPTION_UNSUPPORTED")
        defaults = model_defaults(model)
        inputs.update(output_format=output, ratio=inputs["ratio"] or defaults.get("ratio", model.aspect_ratios[0]),
            image_size=inputs["image_size"] or defaults.get("image_size", model.image_sizes[0]))
        if key == _NANO_BANANA_3_KEY and inputs["image_size"] == "8K" and "8K" not in model.image_sizes:
            raise ImageGenerationError("현재 브로커에서 nano banana3의 8K를 사용할 수 없습니다. "
                "해상도 목록에서 지원되는 값을 선택하세요.", code="IMAGE_OPTION_UNSUPPORTED")
        if output == "native":
            inputs["provider_request_contract"] = GOOGLE_NATIVE_CONTRACT
        return inputs

    @staticmethod
    def _cached_image(checkpoint: dict[str, Any], job: dict[str, Any], result_index: int = 0) -> tuple[Path, str] | None:
        entry = next((item for item in checkpoint.get("saved_images", [])
            if isinstance(item, dict) and item.get("index") == result_index), None)
        if entry is None and result_index == checkpoint.get("saved_index", 0):
            entry = {"path": checkpoint.get("saved_path"), "sha256": checkpoint.get("saved_sha256", "")}
        if entry is None:
            return None
        path = entry.get("path")
        if not isinstance(path, str) or not path or len(path) > 4096:
            return None
        try:
            saved = Path(path)
            digest = validate_saved_result(saved, job, result_index, sha256=entry.get("sha256", ""))
            return saved, digest
        except (OSError, ValueError, ImageGenerationError):
            return None

    @staticmethod
    def _verify_recovered_job(job: dict[str, Any], checkpoint: dict[str, Any]) -> None:
        for key, expected in (("provider", checkpoint["provider"]), ("model", checkpoint["model_id"]),
                              ("client_request_id", checkpoint["client_request_id"])):
            if job.get(key) != expected:
                raise ImageGenerationError("The retrieved image belongs to a different request.")
        if checkpoint["task_id"] != checkpoint["client_request_id"] and job.get("job_id") != checkpoint["task_id"]:
            raise ImageGenerationError("The retrieved image Task ID does not match.")
        if any(job.get(key) != expected for key, expected in checkpoint.get("billing", {}).items()):
            raise ImageGenerationError("기존 작업과 정산 정보가 일치하지 않습니다. 같은 작업 번호로 다시 조회하세요.",
                                       code="IMAGE_IDENTITY_MISMATCH")
        if (contract := checkpoint.get("provider_request_contract")) and job.get("provider_request_contract") != contract:
            raise ImageGenerationError("The retrieved image provider contract does not match.")
        if checkpoint.get("image_size") == "8K" and job.get("image_size") != "8K":
            raise ImageGenerationError("The retrieved image resolution does not match.")

    async def _save_completed_images(self, broker: Any, checkpoint: dict[str, Any],
                                     job: dict[str, Any], operation: _ImageOperation) -> None:
        token = operation.token
        results = job.get("results", [job["result"]])
        saved_images = []
        for index, result in enumerate(results):
            if not self._is_live(token):
                return
            existing = await asyncio.to_thread(self._cached_image, checkpoint, job, index)
            try:
                if existing is not None:
                    path, digest = existing
                else:
                    saved = await asyncio.to_thread(broker.save_result, job, Path(checkpoint["output_path"]),
                        is_alive=lambda: self._is_live(token), result_index=index)
                    path, digest = saved.path, saved.sha256
            except (ImageGenerationError, OSError):
                # Standard keeps all successfully downloaded results even if
                # another output fails. Retrieve retries missing outputs only.
                logger.warning("%s image output %s could not be saved; same Task retained", self.name, index + 1)
                continue
            if not self._is_live(token):
                return
            saved_images.append({"index": index, "path": str(path), "sha256": digest})
            checkpoint["saved_images"] = saved_images + [entry for entry in checkpoint.get("saved_images", [])
                if entry.get("index") not in {item["index"] for item in saved_images}]
            first = saved_images[0]
            checkpoint.update(saved_path=first["path"], saved_sha256=first["sha256"], saved_index=first["index"])
            with self._operation_lock:
                self._remember_checkpoint_images(checkpoint)
                self._store_checkpoint(checkpoint, operation)
        if not saved_images:
            raise ImageGenerationError("Image Task completed, but no image could be saved. "
                "Retrieve this same Task; no replacement was submitted.", code="IMAGE_DOWNLOAD_FAILED")
        checkpoint["saved_images"] = saved_images
        with self._operation_lock:
            self._store_checkpoint(checkpoint, operation)
            if self._native_operation is None or self._native_operation is operation:
                artifacts = [ImageUrlArtifact(value=entry["path"], name=Path(entry["path"]).name) for entry in saved_images]
                selected_id = self._gallery_selection()
                selected = next((entry for entry in self._gallery_history() if entry["id"] == selected_id), None)
                self._publish("IMAGE_OUT", ImageUrlArtifact(value=selected["path"], name=selected["name"]) if selected else artifacts[0])
                self._publish("image_url", artifacts[0])
                self._publish("all_images", artifacts)
                self._publish("text", job.get("text", ""))
            self._publish_gallery(refresh=True, persist=True)
            if self._owns_status(operation):
                details = f"SUCCESS: {job['job_id']}\n" + "\n".join("Saved image: " + entry["path"] for entry in saved_images)
                missing = len(results) - len(saved_images)
                if missing:
                    details += f"\n{missing} image(s) could not be saved. Retrieve this Task to retry those downloads."
                self._complete_success(details)

    async def aprocess(self) -> None:
        _hmb_runtime.require_griptape_adapter(_HAS_GRIPTAPE)
        await self._execute("run")

    async def _execute(self, action: str) -> None:
        with self._operation_lock:
            try:
                operation = self._prepare_operation(action, native=action != "connect")
            except Exception as exc:
                if self._is_live():
                    message = str(exc) if isinstance(exc, ImageGenerationError) else f"Image action failed ({type(exc).__name__})."
                    self._set_status_results(was_successful=False, result_details=message)
                return
        if operation is not None:
            await self._run_operation(operation)

    async def _run_operation(self, operation: _ImageOperation) -> None:
        action, token = operation.action, operation.token
        checkpoint: dict[str, Any] = operation.checkpoint or {}
        completed = False
        failure_message = ""
        try:
            if not self._is_live(token):
                return
            poll_timeout = operation.timeout
            if type(poll_timeout) is not int or not 0 <= poll_timeout <= 86400:
                raise ImageGenerationError("Polling timeout must be between 0 and 86400 seconds.")
            if action != "connect":
                with self._operation_lock:
                    if self._owns_status(operation):
                        self._clear_execution_status()
            if action == "retrieve" and self._rejected_placeholder(checkpoint):
                raise ImageGenerationError(
                    "서버 접수가 거절된 요청입니다. 이 임시 번호로 조회할 이미지 작업이 없습니다. 새 요청은 보내지 않았습니다.",
                    code="IMAGE_SUBMISSION_REJECTED")
            origin = broker_config.load_broker_base_url()
            if not origin:
                raise ImageGenerationError("Set the shared Broker address before connecting.")
            if action == "connect":
                broker = await asyncio.to_thread(self._broker_factory, server_url=origin)
                if not self._is_live(token):
                    return
                account = await asyncio.to_thread(broker.account_snapshot, connect=True)
                if not self._is_live(token):
                    return
                if not account.connected:
                    self._publish("broker_status", "서버 로그인 또는 사용 승인이 필요합니다.")
                    return
                caps = await asyncio.to_thread(broker.capabilities)
                if self._is_live(token):
                    self._apply_capabilities(caps, origin)
                return

            # The first authenticated transport lazily loads the existing
            # video module's login bridge. Keep that import off the UI loop.
            broker = await asyncio.to_thread(self._broker_factory, server_url=origin)
            if not self._is_live(token):
                return
            if action == "retrieve":
                if origin != checkpoint["broker_url"]:
                    raise ImageGenerationError("Restore this task's original shared Broker address before retrieval.")
                if checkpoint["task_id"] == checkpoint["client_request_id"]:
                    caps = await asyncio.to_thread(broker.capabilities)
                    if not self._is_live(token):
                        return
                    self._apply_capabilities(caps, origin)
                job = await asyncio.to_thread(broker.refresh, checkpoint["task_id"],
                    client_request_id=checkpoint["client_request_id"])
                self._verify_recovered_job(job, checkpoint)
            else:
                # Freeze authored inputs and destination before the first
                # asynchronous capability lookup; edits affect the next Run.
                assert operation.inputs is not None
                inputs, refs, output = operation.inputs
                caps = await asyncio.to_thread(broker.capabilities)
                if not self._is_live(token):
                    return
                self._apply_capabilities(caps, origin)
                frozen_inputs = self._options_for_capabilities(caps, inputs)
                if not caps.project_episode_accounting:
                    raise ImageGenerationError("서버에서 이미지 에피소드 정산을 지원하지 않아 생성 요청을 보내지 않았습니다.",
                                               code="IMAGE_ACCOUNTING_UNSUPPORTED")
                # Check native support before resolving any remote reference.
                if frozen_inputs.get("provider_request_contract") and not any(
                        model.provider == inputs["provider"] and model.model_id == inputs["model_id"]
                        and model.provider_request_contract == GOOGLE_NATIVE_CONTRACT for model in caps.models):
                    raise ImageGenerationError("Update the Broker native Google image adapter before generating. "
                        "No image was submitted.", code="IMAGE_NATIVE_CONTRACT_REQUIRED")
                refs = await self._prepare_references(refs)
                invocation = await asyncio.to_thread(prepare_invocation, caps, references=refs,
                    client_request_id=operation.id, **frozen_inputs)
                if not self._is_live(token):
                    return
                checkpoint = {"schema": _CHECKPOINT_SCHEMA, "broker_url": origin,
                    "provider": invocation.provider, "model_id": invocation.model_id,
                    "client_request_id": invocation.client_request_id, "task_id": invocation.client_request_id,
                    "status": "submitting", "output_path": output, "billing": dict(inputs["billing"])}
                if frozen_inputs.get("provider_request_contract"):
                    checkpoint["provider_request_contract"] = frozen_inputs["provider_request_contract"]
                if invocation.provider == "google" and invocation.model_id == NANO_BANANA_3_ID and frozen_inputs["image_size"] == "8K":
                    checkpoint["image_size"] = "8K"
                if getattr(caps, "_queue_admission", None) is not None:
                    checkpoint["queue_only_headers"] = json.loads(invocation._queue_headers_json)
                self._store_checkpoint(checkpoint, operation)
                try:
                    job = await asyncio.to_thread(broker.create, invocation, is_alive=lambda: self._is_live(token))
                except Exception as exc:
                    checkpoint["status"] = "submission_unknown" if getattr(exc, "submission_outcome_unknown", False) else "rejected"
                    if self._is_live(token):
                        self._store_checkpoint(checkpoint, operation)
                    raise

            deadline = asyncio.get_running_loop().time() + poll_timeout if poll_timeout else math.inf
            while self._is_live(token):
                self._verify_recovered_job(job, checkpoint)
                checkpoint.update(task_id=job["job_id"], status=job["status"])
                # A durable running Task can carry an explicit unknown provider
                # submission outcome. Polling cannot resolve that uncertainty
                # automatically and must never turn it into a replacement Run.
                error = job.get("error")
                if job["status"] in JOB_PENDING_STATUSES and (job.get("submission_outcome_unknown") is True
                        or isinstance(error, dict) and error.get("code") == "image_submission_unknown"):
                    checkpoint["status"] = "submission_unknown"
                    self._store_checkpoint(checkpoint, operation)
                    raise ImageGenerationError(
                        f"이미지 제출 결과가 미확정입니다. 작업 번호 {checkpoint['task_id']}를 보관했습니다. "
                        "자동 조회를 중단했습니다. 기존 이미지 조회로 같은 작업을 확인하세요. 새 요청은 보내지 않았습니다.",
                        code="IMAGE_SUBMISSION_UNKNOWN",
                        submission_outcome_unknown=True)
                if job["status"] == "succeeded":
                    results = job.get("results") or [job["result"]]
                    checkpoint["result_count"] = len(results)
                self._store_checkpoint(checkpoint, operation)
                if job["status"] == "succeeded":
                    await self._save_completed_images(broker, checkpoint, job, operation)
                    completed = self._is_live(token)
                    return
                if job["status"] in JOB_FAILURE_STATUSES:
                    reason = image_job_failure_message(job)
                    details = f"Image generation ended: {job['status']}. Task {job['job_id']} retained."
                    raise ImageGenerationError(details + (" " + reason if reason else ""))
                if asyncio.get_running_loop().time() >= deadline:
                    raise ImageGenerationError("Image polling timed out. Retrieve the same Task; no replacement was submitted.")
                pause_until = asyncio.get_running_loop().time() + self.POLL_INTERVAL_SECONDS
                while self._is_live(token) and asyncio.get_running_loop().time() < pause_until:
                    await asyncio.sleep(min(0.25, max(0, pause_until - asyncio.get_running_loop().time())))
                if self._is_live(token):
                    job = await asyncio.to_thread(broker.refresh, checkpoint["task_id"],
                        client_request_id=checkpoint["client_request_id"])
        except asyncio.CancelledError:
            if checkpoint and self._is_live(token):
                if checkpoint["status"] == "submitting":
                    checkpoint["status"] = "submission_unknown"
                self._store_checkpoint(checkpoint, operation)
                with self._operation_lock:
                    if self._owns_status(operation):
                        self._set_status_results(was_successful=False,
                            result_details="Local wait stopped. Retrieve this same image Task; the server may still finish it.")
            raise
        except Exception as exc:
            if self._is_live(token):
                # Never render raw provider bodies or tokens in workflow data.
                message = str(exc) if isinstance(exc, ImageGenerationError) else f"Image action failed ({type(exc).__name__})."
                failure_message = message
                if action == "connect":
                    self._publish("broker_status", message)
                else:
                    if self._checkpoint_needs_retrieval(checkpoint) and checkpoint["task_id"] not in message:
                        failure_message += f" Task {checkpoint['task_id']}"
                    with self._operation_lock:
                        if self._owns_status(operation):
                            self._set_status_results(was_successful=False, result_details=failure_message)
                logger.warning("%s personal image action failed: %s", self.name, type(exc).__name__)
        finally:
            stopped = not self._is_live(token) or asyncio.current_task().cancelling() > 0
            with self._operation_lock:
                if completed:
                    self._finish_operation(operation, "succeeded")
                elif stopped:
                    self._finish_operation(operation, "interrupted", "이미지 생성 확인이 중단되었습니다.")
                else:
                    self._finish_operation(operation, "failed", failure_message)

    def after_node_deleted(self, *args: Any, **kwargs: Any) -> Any:
        with self._operation_lock:
            self._deleted = True
            for operation in self._active_operations.values():
                operation.token.set()
            for future in tuple(self._button_futures):
                future.cancel()
        parent = getattr(super(), "after_node_deleted", None)
        return parent(*args, **kwargs) if callable(parent) else None
