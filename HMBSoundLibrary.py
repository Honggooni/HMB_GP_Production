from __future__ import annotations

"""Project sound browser, Shot assignments and authored audio timing.

Sound selection never runs an upstream node, model or renderer. Original audio
is read in place and only explicit finishing creates a new video in Color LUT.
"""
import copy
import asyncio
import contextvars
import hashlib
import json
import inspect
from pathlib import Path
import re
import threading
from typing import Any
from urllib.parse import quote
from uuid import uuid4
import weakref

from _hmb_node_controls import (
    DataNode, _add_parameter, _add_widget_parameter, _mode,
    _parameter_object, _set_parameter_silently, _normalize_shot_catalog, set_output,
    _normalize_shot_selection, add_site_folder_parameter,
)
from _hmb_deletion_guard import hmb_binding_mutation
import _hmb_shot_routing as _shot_routing
from _hmb_image_asset_sites import DEFAULT as DEFAULT_SITE_PROFILE, run_site_folder_command, get_site_settings, save_site_settings, site_profiles
from _hmb_sound import (
    DEFAULT_PROJECTS_ROOT, SCHEMA, VERSION, SoundError, discover_sound_projects,
    browse_sound_folder, make_sound_track, normalize_sound_snapshot, project_uid,
    MAX_TRACKS, prepare_sound_concatenation,
    relative_audio_path, absolute_path, sound_project_path, _SITE_PREFIX, known_sound_projects,
)

UI = "HMB_SOUND_UI_STATE"
COMMAND = "HMB_SOUND_COMMAND"
READBACK = "HMB_SOUND_READBACK"
CATALOG_IN = "SHOT_ASSET_IN"
OUTPUTS = ("SOUND_OUT", "SHOT_SOUND_OUT")
SOUND_START_WIDTH = 1600
SOUND_START_HEIGHT = 710
SOUND_WIDGET_WIDTH = SOUND_START_WIDTH - 40
SOUND_WIDGET_HEIGHT = 620
_HIDDEN_OUTPUT_UI = {"hide": True, "hide_property": True, "hide_label": True, "hide_handles": True}
_SOUND_UI_REGISTRATION_LOCK = threading.RLock()


def _add_sound_snapshot_button(node) -> None:
    """Expose a scoped, non-authoring read through the stock editor's node messages."""
    try:
        from griptape_nodes.exe_types.core_types import NodeMessagePayload, NodeMessageResult
        from griptape_nodes.exe_types.param_types.parameter_button import ParameterButton
        from griptape_nodes.retained_mode.managers.event_manager import current_request_id
    except ImportError:
        return

    lease = uuid4().hex

    class SoundReadButton(ParameterButton):
        @ParameterButton.ui_options.getter
        def ui_options(self):
            # Only the live renderer gets this identity. Griptape compares
            # authored options and trait state when saving/cloning a workflow.
            marker = "hmb-sound-readback-icon hmb-sound-lease-" + lease
            return {**super().ui_options, "icon_class": marker, "loading_icon": "loader", "loading_icon_class": marker}

    def read(_button, _details):
        request_id = current_request_id()
        if not request_id or node._hmb_node_deleted:
            return NodeMessageResult(success=False, details="Sound UI read expired.", altered_workflow_state=False)
        try:
            snapshot = node._hmb_sound_ui_read_snapshot("")
        except ValueError:
            return NodeMessageResult(success=False, details="Sound UI owner changed.", altered_workflow_state=False)
        # The native button dispatches this named result only in the requesting
        # window. It does not publish any parameter or open a stock dialog.
        result = {"modal_type": "hmb-sound-readback-" + lease, "read_id": str(request_id), "snapshot": snapshot}
        return NodeMessageResult(success=True, details="Sound UI snapshot read.", altered_workflow_state=False,
            response=NodeMessagePayload(data={"open_modal": result}))

    node.add_parameter(SoundReadButton(name=READBACK, label="사운드 상태 확인", ui_options={"className": "hidden"},
        icon="refresh-cw", icon_class="hmb-sound-readback-icon", on_click=read, hide_label=True,
        serializable=False, exclude_from_metadata=True, allow_input=False, allow_output=False))


def _register_sound_ui_reader(node: HMBSoundLibrary) -> None:
    """Register a session-routed read for live Sound instances, once per engine."""
    try:
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        engine = GriptapeNodes.get_instance()
    except (ImportError, RuntimeError):
        return

    from dataclasses import dataclass, field
    from griptape_nodes.retained_mode.events.base_events import (
        RequestPayload, ResultPayloadFailure, ResultPayloadSuccess, WorkflowNotAlteredMixin,
    )
    from griptape_nodes.retained_mode.events.payload_registry import PayloadRegistry
    from griptape_nodes.retained_mode.request_handlers import handles

    manager = engine.event_manager
    with _SOUND_UI_REGISTRATION_LOCK:
        handler = getattr(manager, "_hmb_sound_ui_read_handler", None)
        if handler is not None:
            handler.owners.add(node)
            return

        if PayloadRegistry.get_type("HMBGetSoundUISnapshotRequest") is None:
            @PayloadRegistry.register
            @dataclass
            class HMBGetSoundUISnapshotRequest(RequestPayload):
                node_name: str = ""
                expected_stream_id: str = ""
                workflow_name: str = ""
                flow_name: str = ""

            @PayloadRegistry.register
            @dataclass
            class HMBGetSoundUISnapshotResultSuccess(WorkflowNotAlteredMixin, ResultPayloadSuccess):
                node_name: str = ""
                snapshot: dict = field(default_factory=dict)

            @PayloadRegistry.register
            @dataclass
            class HMBGetSoundUISnapshotResultFailure(WorkflowNotAlteredMixin, ResultPayloadFailure):
                pass

        request_type = PayloadRegistry.get_type("HMBGetSoundUISnapshotRequest")
        success_type = PayloadRegistry.get_type("HMBGetSoundUISnapshotResultSuccess")
        failure_type = PayloadRegistry.get_type("HMBGetSoundUISnapshotResultFailure")

        class Handler:
            def __init__(self):
                self.engine_ref = weakref.ref(engine)
                self.owners = weakref.WeakSet()

            @handles(request_type)
            def read(self, request, workflow=None):
                current = self.engine_ref()
                name, expected = request.node_name, request.expected_stream_id
                workflow_name, flow_name = request.workflow_name, request.flow_name
                if (not isinstance(name, str) or not 1 <= len(name) <= 512
                        or not isinstance(expected, str) or len(expected) > 128
                        or not all(isinstance(part, str) and len(part) <= 512 for part in (workflow_name, flow_name))
                        or bool(workflow_name) != bool(flow_name)):
                    return failure_type(result_details="사운드 라이브러리 조회 요청 형식을 확인하세요.")
                # Mounting, switching shots and closing a workflow can retire a read.
                pending = success_type(node_name=name, result_details="Sound UI snapshot is not ready.")
                if current is None:
                    return pending
                try:
                    if workflow_name:
                        matches = [runtime for runtime in current.open_workflows.all_open()
                                   if current.workflow_registry.get(runtime.workflow_id).name == workflow_name]
                        if len(matches) != 1 or (workflow is not None and workflow is not matches[0]):
                            return pending
                        workflow = matches[0]
                    nodes = current.node_manager
                    if workflow is not None:
                        parent = workflow.nodes.parent_flow_name(name)
                        if flow_name and parent != flow_name:
                            return pending
                        flow = current.flow_manager.get_flow_by_name_in(workflow, parent)
                        lookup = lambda: nodes.get_node_by_name_in(workflow, name)
                    else:
                        context = current.context_manager
                        if not context.has_current_workflow() or not context.has_current_flow():
                            return pending
                        flow = context.get_current_flow()
                        lookup = lambda: nodes.get_node_by_name(name)
                    owner = lookup()
                    if owner not in self.owners or flow.nodes.get(name) is not owner:
                        return pending
                    snapshot = owner._hmb_sound_ui_read_snapshot(expected)
                    if flow.nodes.get(name) is not owner or lookup() is not owner:
                        return pending
                    if workflow_name and current.open_workflows.find(workflow.workflow_id) is not workflow:
                        return pending
                except (KeyError, ValueError):
                    return pending
                return success_type(node_name=name, snapshot=snapshot, result_details="Sound UI snapshot read.")

        handler = Handler()
        handler.owners.add(node)
        manager.register_request_handlers(handler)
        manager._hmb_sound_ui_read_handler = handler


def _concat_output_stem(name: str, tracks: list[dict[str, Any]]) -> str:
    """A composed CGT shot owns its name. For ungrouped audio derive it in playback order."""
    try:
        if re.fullmatch(r"e\d{3,}_s\d{3,}c\d{3,}(?:-s\d{3,}c\d{3,})+__", name):
            return _shot_routing.hierarchy_shot_name(name)
        members = []
        for track in tracks:
            stem = Path(track["relative_path"]).stem
            match = re.match(r"^(e[0-9]{3,})_?(s[0-9]{3,}c[0-9]{3,}(?:-s[0-9]{3,}c[0-9]{3,})*)(?=_|$)", stem, re.I)
            if match:
                for cut in match[2].split("-"):
                    members.append(_shot_routing.hierarchy_parse_name((match[1] + cut).lower() + "__"))
            else:
                members.append(_shot_routing.hierarchy_parse_name(stem))
        return _shot_routing.hierarchy_group_name(members)
    except ValueError as exc:
        raise SoundError("SOUND_CONCAT_NAME", "로동마트 묶음 이름으로 저장할 수 없습니다. 음원 이름을 확인하세요.") from exc


def default_state() -> dict[str, Any]:
    return {"schema": "hmb-sound-library-ui", "version": 1, "revision": 0,
        "project_id": "", "project_root": "", "project_uid": "", "channel_uuid": "",
        "shot": {"channel_uuid": "", "shot_uuid": "", "number": 0, "name": "Only"},
        "shot_catalog": {}, "projects": [], "project_states": {}, "assets": [], "folders": [], "tracks": [], "status": "ImageAsset의 샷 연결을 기다리는 중",
        "catalog_folder": None, "busy": False, "error_code": "", "ack_command_id": "", "ui": {"search": "", "role": ""}}


class HMBSoundLibrary(DataNode):
    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.category = "HMB_GP_Production"
        self.metadata = {**dict(getattr(self, "metadata", {}) or {}), "library": "HMB_GP_Production", "node_type": "HMBSoundLibrary",
            "hmb_native_studio_ui": {"schema": "hmb-native-studio-ui", "version": 1, "node_type": "HMBSoundLibrary", "widget": "HMBSoundLibraryWidget"}}
        self.description = "Project audio, dialogue/lip-sync and exact Shot sound assignments."
        self._lock = threading.RLock()
        self._state_sound = default_state()
        self._syncing = False
        self._hmb_node_deleted = False
        self._worker = None
        self._pending_job = None
        self._catalog_available = False
        self._restore_unselected_channel = ""
        self._sound_preparing = False
        self._sound_preparation_error = ""
        self._sound_pending_scope = ("", "")
        self._generation = 0
        self._seen_commands: list[str] = []
        self._source_nodes: dict[str, Any] = {}
        self._image_project_source = None
        self._resolved_sound_inputs = None
        self._context_epoch = 0
        self._scan_requested_root = ""
        self._standalone_discovery_started = False
        self._root_aliases: dict[str, str] = {}
        # UI transport is ephemeral. The retained property and both sound
        # outputs always contain complete authoring snapshots.
        self._ui_stream = str(uuid4())
        self._ui_sequence = 0
        self._ui_previous = None
        self._ui_catalog_cache = None
        self._site_profile = {"links": [], "revision": "0", "write_site_id": "hq"}
        self._site_result = {}
        self._site_picker = {}
        self._ui_projection = contextvars.ContextVar("hmb_sound_ui_projection", default=None)
        initial = getattr(self, "set_initial_node_size", None)
        if "size" not in self.metadata:
            if callable(initial):
                initial(width=SOUND_START_WIDTH, height=SOUND_START_HEIGHT)
            else:
                self.metadata["size"] = {"width": SOUND_START_WIDTH, "height": SOUND_START_HEIGHT}
        _add_widget_parameter(self, widget_name="HMBSoundLibraryWidget", name=UI, default_value=self._state_sound,
            type="dict", input_types=["dict"], allow_input=False, allow_output=False, allow_property=True,
            allowed_modes=_mode("PROPERTY"), ui_options={"display_name": "HMB Sound Library", "is_full_width": True,
                "width": SOUND_WIDGET_WIDTH, "height": SOUND_WIDGET_HEIGHT,
                "min_width": 760, "min_height": 500, "expandable": True, "resizable": True})
        _add_sound_snapshot_button(self)
        _add_parameter(self, name=COMMAND, type="str", input_types=["str"], default_value="",
            allow_input=False, allow_output=False, allow_property=True, allowed_modes=_mode("PROPERTY"),
            ui_options={"hide": True, "hide_property": True, "hide_handles": True})
        add_site_folder_parameter(self)
        _add_parameter(self, name=CATALOG_IN, type="str", input_types=["str", "dict"], default_value="",
            allow_input=True, allow_output=False, allow_property=False, allowed_modes=_mode("INPUT"),
            ui_options={"hide": True, "hide_property": True, "hide_handles": True})
        for name in OUTPUTS:
            _add_parameter(self, name=name, type="dict", output_type="dict", default_value={},
                allow_input=False, allow_output=True, allow_property=False, allowed_modes=_mode("OUTPUT"),
                hide=True, hide_property=True,
                ui_options={"display_name": "Sound" if name == "SOUND_OUT" else "Shot Sound", **_HIDDEN_OUTPUT_UI})
        self._publish(notify=False)
        _register_sound_ui_reader(self)
        self._schedule_reconcile()

    def _snapshot(self) -> dict[str, Any]:
        state = self._state_sound
        if not state.get("project_root"):
            return {}
        return normalize_sound_snapshot({"schema": SCHEMA, "version": VERSION,
            **{k: state[k] for k in ("project_id", "project_root", "project_uid", "channel_uuid", "revision", "tracks")},
            **({"preparing": True} if self._sound_preparing else {}),
            **({"preparation_error": self._sound_preparation_error} if self._sound_preparation_error else {})})

    @staticmethod
    def _project_key(state: dict[str, Any]) -> str:
        return json.dumps([state.get("project_uid", ""), state.get("channel_uuid", "")], separators=(",", ":"))

    @classmethod
    def _track_total(cls, state: dict[str, Any]) -> int:
        active = cls._project_key(state)
        return len(state["tracks"]) + sum(len(row.get("tracks", [])) for key, row in state.get("project_states", {}).items() if key != active)

    @staticmethod
    def _project_document(state: dict[str, Any]) -> dict[str, Any]:
        snapshot = normalize_sound_snapshot({"schema": SCHEMA, "version": VERSION,
            **{k: copy.deepcopy(state[k]) for k in ("project_id", "project_root", "project_uid", "channel_uuid", "revision", "tracks")}})
        return {**snapshot, "shot": copy.deepcopy(state.get("shot", {})), "shot_catalog": copy.deepcopy(state.get("shot_catalog", {}))}

    @staticmethod
    def _normalize_saved_state(value: Any) -> dict[str, Any]:
        if not isinstance(value, dict) or value.get("schema") != "hmb-sound-library-ui" or type(value.get("version")) is not int or value["version"] != 1:
            raise SoundError("SOUND_SNAPSHOT_INVALID", "저장된 사운드 형식을 확인하세요.")
        saved = {**default_state(), **{k: copy.deepcopy(v) for k, v in value.items() if k in default_state()}}
        if not isinstance(saved["tracks"], list) or not isinstance(saved["assets"], list) or not isinstance(saved["projects"], list):
            raise SoundError("SOUND_SNAPSHOT_INVALID", "저장된 사운드 목록 형식을 확인하세요.")
        if saved.get("project_root"):
            snapshot = normalize_sound_snapshot({"schema": SCHEMA, "version": VERSION,
                **{k: saved[k] for k in ("project_id", "project_root", "project_uid", "channel_uuid", "revision", "tracks")}})
            saved.update(**{k: snapshot[k] for k in ("project_id", "project_root", "project_uid", "channel_uuid", "revision", "tracks")})
        elif saved["tracks"] or any(saved[k] for k in ("project_id", "project_uid")):
            raise SoundError("SOUND_PROJECT_INVALID", "저장된 사운드의 프로젝트 연결을 확인하세요.")
        if type(saved["revision"]) is not int or not 0 <= saved["revision"] < 2**53 or not isinstance(saved["channel_uuid"], str) or len(saved["channel_uuid"]) > 128:
            raise SoundError("SOUND_SNAPSHOT_INVALID", "저장된 사운드 갱신·샷 연결을 확인하세요.")
        saved["shot_catalog"] = _normalize_shot_catalog(saved["shot_catalog"], strict=True, allow_sparse=True)
        saved["shot"] = _normalize_shot_selection(saved["shot"], saved["shot_catalog"])
        if not saved["shot_catalog"]:
            saved["shot"] = default_state()["shot"]
        saved["projects"] = [{**p, "project_root": str(sound_project_path(p["project_root"]))} for p in saved["projects"][:1000]
            if isinstance(p, dict) and isinstance(p.get("project_id"), str) and p.get("project_root")
            and isinstance(p["project_root"], str) and Path(p["project_root"]).is_absolute()]
        saved["assets"] = [p for p in saved["assets"][:20000] if isinstance(p, dict)
            and isinstance(p.get("relative_path"), str) and isinstance(p.get("name"), str)]
        saved["folders"] = [p for p in saved.get("folders", []) if isinstance(p, str)
            and p and len(p) <= 4096 and not p.startswith(("/", "\\")) and ".." not in p.replace("\\", "/").split("/")
            and ":" not in _SITE_PREFIX.sub("", p + "/", count=1) and "\x00" not in p] if isinstance(saved.get("folders"), list) else []
        histories = saved.get("project_states")
        if not isinstance(histories, dict) or len(histories) > 64:
            raise SoundError("SOUND_SNAPSHOT_INVALID", "저장된 프로젝트 사운드 기록을 확인하세요.")
        checked = {}
        for key, document in histories.items():
            if not isinstance(document, dict):
                raise SoundError("SOUND_SNAPSHOT_INVALID", "저장된 프로젝트 사운드 기록을 확인하세요.")
            normalized = normalize_sound_snapshot(document)
            if not normalized or key != HMBSoundLibrary._project_key(normalized):
                raise SoundError("SOUND_PROJECT_INVALID", "사운드 프로젝트 기록 식별자가 일치하지 않습니다.")
            catalog = _normalize_shot_catalog(document.get("shot_catalog"), strict=True, allow_sparse=True)
            checked[key] = {**normalized, "shot_catalog": catalog,
                "shot": _normalize_shot_selection(document.get("shot"), catalog)}
        saved["project_states"] = checked
        if HMBSoundLibrary._track_total(saved) > MAX_TRACKS:
            raise SoundError("SOUND_TRACK_LIMIT", "보존된 프로젝트를 포함해 사운드는 최대 64개 트랙까지 선택할 수 있습니다.")
        saved.update(busy=False, ack_command_id="", status="저장된 사운드 복원 완료", error_code="")
        return saved

    @staticmethod
    def _sound_shot_roster(catalog: dict[str, Any]) -> tuple:
        roster = tuple((row["shot_uuid"], row["number"], row["name"]) for row in catalog.get("shots", ()))
        return catalog.get("channel_uuid"), catalog.get("publisher_instance_uuid"), roster

    def _select_catalog_shot(self, selection: dict[str, Any], catalog: dict[str, Any], *, select_first: bool = False) -> dict[str, Any]:
        rows = catalog.get("shots", ())
        if not rows:
            return _normalize_shot_selection(selection, catalog) if catalog else default_state()["shot"]
        select_first = select_first or self._restore_unselected_channel == catalog["channel_uuid"]
        self._restore_unselected_channel = ""
        selected = _normalize_shot_selection(selection, catalog)
        if selected["shot_uuid"] or not select_first:
            return selected
        first = rows[0]
        return {"channel_uuid": catalog["channel_uuid"], **{key: first[key] for key in ("shot_uuid", "number", "name")}}

    def _sound_completion_inputs(self) -> tuple:
        state = self._state_sound
        return (state["project_id"], state["project_root"], state["project_uid"], state["channel_uuid"],
                self._catalog_available, self._sound_shot_roster(state["shot_catalog"]),
                state["tracks"], self._site_profile.get("revision"),
                self._sound_preparing, self._sound_preparation_error)

    def _wired_image_catalog(self) -> Any:
        try:
            workflow = getattr(self, "_workflow", None)
            connections = workflow.flows.connections if workflow is not None else self.engine.flow_manager.get_connections()
            edges = connections.get_incoming_connections_to_parameter(self, self.get_parameter_by_name(CATALOG_IN))
            if len(edges) == 1 and edges[0].source_parameter.name == "SHOT_ASSET_OUT":
                source = edges[0].source_node
                if (type(source).__name__ == "HMBImageAssetLibrary" and not getattr(source, "_hmb_node_deleted", False)
                        and (self._image_project_source is None or source is self._image_project_source)):
                    return source
        except (AttributeError, KeyError, ValueError, RuntimeError):
            pass
        return None

    def _completed_image_source(self) -> Any:
        receipt = getattr(self, "_resolved_sound_inputs", None)
        if (not receipt or self._hmb_node_deleted or self._sound_preparing or self._sound_preparation_error
                or getattr(getattr(self, "state", None), "name", "") != "RESOLVED"):
            return None
        source = self._wired_image_catalog()
        with self._lock:
            if source is receipt[0] and source is not None and self._sound_completion_inputs() == receipt[1]:
                return source
        return None

    def make_node_unresolved(self, current_states_to_trigger_change_event: Any = None) -> None:
        # The SDK unresolves an entire downstream data graph after a native
        # parameter edit, even when a consumer only depends on its catalog.
        # Skip only a proven image-only edit in the same dispatch and graph.
        try:
            from griptape_nodes.retained_mode.managers.event_manager import current_request_id, current_request_type
            event_states = {getattr(state, "name", "") for state in current_states_to_trigger_change_event or ()}
            if (event_states == {"RESOLVED", "RESOLVING"}
                    and getattr(current_request_type(), "__name__", "") == "SetParameterValueRequest"
                    and (request_id := current_request_id())):
                source = self._completed_image_source()
                if source is not None and request_id == getattr(source, "_hmb_sound_unchanged_image_request_id", None):
                    return
        except (AttributeError, ImportError, KeyError, RuntimeError, TypeError, ValueError):
            pass
        self._resolved_sound_inputs = None
        super().make_node_unresolved(current_states_to_trigger_change_event=current_states_to_trigger_change_event)

    @hmb_binding_mutation
    def set_parameter_value(self, name: str, value: Any, *args: Any, **kwargs: Any) -> Any:
        lock = getattr(self, "_lock", None)
        if lock is None:
            return super().set_parameter_value(name, value, *args, **kwargs)
        if name == CATALOG_IN and not kwargs.get("initial_setup") and isinstance(value, str) and value:
            source = self._completed_image_source()
            if source is not None and value == getattr(source, "_hmb_sound_unchanged_image_token", None):
                # This hidden trigger carries image media revisions. Sound's
                # actual catalog arrives separately via _hmb_reconcile_shot_routing.
                # An equal audio dependency should not dirty Sound a second
                # time in the SDK's nested (id-less) propagation request.
                return None
        restored_state = False
        with lock:
            if name == UI and isinstance(value, dict) and "__hmb_sound_command" in value:
                kwargs["emit_change"] = False
            restoring = name == UI and kwargs.get("initial_setup") is True and not self._syncing and not self._hmb_node_deleted
            if restoring:
                try:
                    # Older workflows may contain a complete cached inventory.
                    # Restore the assignments and discover the browser on demand.
                    restored = self._normalize_saved_state({**value, "assets": [], "folders": [], "catalog_folder": None}
                                                          if isinstance(value, dict) else value)
                except Exception:
                    # A malformed saved value never replaces already accepted
                    # originals/assignments or leaks a partial browser payload.
                    value = copy.deepcopy(self._state_sound)
                else:
                    self._generation += 1
                    self._pending_job = None
                    self._sound_preparing = False
                    self._sound_preparation_error = ""
                    self._state_sound = restored
                    # An old save can retain a binding without its selected Shot.
                    self._restore_unselected_channel = "" if restored["shot"]["shot_uuid"] else restored["channel_uuid"]
                    self._site_result = {}
                    self._site_picker = {}
                    self._site_profile = {"links": [], "revision": "0", "write_site_id": "hq"}
                    self._context_epoch += 1
                    self._scan_requested_root = ""
                    self._catalog_available = bool(restored["shot_catalog"])
                    self._ui_stream = str(uuid4())
                    self._ui_sequence = 0
                    self._ui_previous = None
                    self._ui_catalog_cache = None
                    value = copy.deepcopy(restored)
                    restored_state = True
            result = super().set_parameter_value(name, value, *args, **kwargs)
        if restored_state:
            from _hmb_shot_routing import schedule_post_hydration_reconcile

            schedule_post_hydration_reconcile(self)
        return result

    def _hmb_sound_snapshot_for(self, *, channel_uuid: str | None = None, shot_uuid: str | None = None) -> dict[str, Any]:
        return self._sound_snapshot_selection(channel_uuid, shot_uuid)[1]

    def _hmb_selected_sound_snapshot(self) -> tuple[dict[str, str], dict[str, Any]]:
        return self._sound_snapshot_selection(None, None, use_active_shot=True)

    def _hmb_only_render_sound_inputs(self, *, use_active_shot: bool) -> dict[str, Any]:
        """The same ordered Only tracks as resolve_sound_tracks, without opening media."""
        with self._lock:
            state = self._state_sound
            channel = state["channel_uuid"] if use_active_shot else ""
            shot = state["shot"].get("shot_uuid", "") if use_active_shot else ""
            tracks = [row for row in state["tracks"] if row["enabled"]
                      and row["channel_uuid"] == channel and row["shot_uuid"] == shot]
            if not tracks:
                return {}
            return {"project_uid": state["project_uid"], "tracks": copy.deepcopy(tracks)}

    def _sound_snapshot_selection(self, channel_uuid: str | None, shot_uuid: str | None, *,
                                  use_active_shot: bool = False) -> tuple[dict[str, str], dict[str, Any]]:
        context = self._registered_image_context()
        if context is not None:
            self._activate_sound_context(context)
        elif self._image_project_source is not None:
            raise SoundError("SOUND_CONNECTION_INVALID", "현재 이미지 라이브러리의 프로젝트·샷 연결을 확인하세요.")
        with self._lock:
            if self._hmb_node_deleted:
                raise SoundError("SOUND_OWNER_UNAVAILABLE", "사운드 라이브러리 연결을 확인하세요.")
            if use_active_shot:
                channel_uuid = self._state_sound["channel_uuid"]
                shot_uuid = self._state_sound["shot"].get("shot_uuid", "")
                if channel_uuid and not shot_uuid:
                    raise SoundError("SOUND_SHOT_MISMATCH", "Sound Library에서 사용할 샷을 먼저 선택하세요.")
            snapshot = self._snapshot()
            if channel_uuid and snapshot and snapshot["channel_uuid"] != channel_uuid:
                raise SoundError("SOUND_SHOT_MISMATCH", "사운드 라이브러리의 샷 연결을 확인하세요.")
            if shot_uuid and not any(row.get("shot_uuid") == shot_uuid for row in self._state_sound.get("shot_catalog", {}).get("shots", [])):
                raise SoundError("SOUND_SHOT_MISMATCH", "사운드 대상 샷이 현재 프로젝트에 없습니다.")
            if self._sound_pending_scope is not None and (channel_uuid is not None or shot_uuid is not None) and (channel_uuid or "", shot_uuid or "") != self._sound_pending_scope:
                snapshot.pop("preparing", None)
                snapshot.pop("preparation_error", None)
            if channel_uuid and shot_uuid:
                if snapshot and not snapshot.get("preparing") and not snapshot.get("preparation_error"):
                    _shot_routing.observe_prompt_source_read(self, self._state_sound, channel_uuid, shot_uuid)
                else:
                    _shot_routing.clear_source_shot_check(self, channel_uuid, shot_uuid)
            return {"channel_uuid": channel_uuid or "", "shot_uuid": shot_uuid or ""}, snapshot

    def _hmb_current_source_shot_key(self, channel, shot):
        with self._lock:
            return self._hmb_source_shot_key(self._state_sound, channel, shot)

    @staticmethod
    def _hmb_source_shot_key(state, channel, shot):
        if channel != state.get("channel_uuid") or not any(row.get("shot_uuid") == shot for row in state.get("shot_catalog", {}).get("shots", ())):
            return None
        tracks = [row for row in state.get("tracks", ()) if row.get("channel_uuid") == channel and row.get("shot_uuid") == shot]
        return state.get("project_uid"), json.dumps(tracks, sort_keys=True, ensure_ascii=False)

    def _hmb_shot_edit_locks_changed(self):
        if getattr(self, "workflow", None) and not getattr(self, "_hmb_node_deleted", False):
            with self._lock:
                if self._ui_previous and self._ui_catalog_cache:
                    state = {**self._ui_previous[1], **_shot_routing.source_shot_status_fields(
                        self, self._state_sound, require_render=True)}
                    _shot_routing.publish_source_widget_view(self, UI, self._sound_ui_projection(state))

    def _sound_ui_projection(self, state: dict[str, Any], *, full: bool = False) -> dict[str, Any]:
        """Prepare full/delta display data without changing persisted state."""
        previous = getattr(self, "_ui_previous", None)
        self._ui_sequence = getattr(self, "_ui_sequence", 0) + 1
        if not getattr(self, "_ui_stream", ""):
            self._ui_stream = str(uuid4())
        catalog_key = self._ui_catalog_cache[3]
        metadata = {"schema": "hmb-sound-ui-transport", "version": 1,
                    "stream_id": self._ui_stream, "sequence": self._ui_sequence,
                    "catalog_key": catalog_key}
        # Project changes and catalog replacements deliberately send a complete
        # snapshot; ordinary selection/edit/status updates omit the catalog.
        if full or previous is None or previous[0] != catalog_key:
            value = {**state, "__hmb_sound_transport": {**metadata, "mode": "full"}}
        else:
            prior = previous[1]
            value = {"schema": "hmb-sound-ui-patch", "version": 1,
                     "__hmb_sound_transport": {**metadata, "mode": "delta", "base_sequence": previous[2]},
                     "values": {key: value for key, value in state.items()
                                if key != "assets" and (key not in prior or value != prior[key])},
                     "removed": [key for key in prior if key not in state]}
        self._ui_previous = (catalog_key, state, self._ui_sequence)
        return value

    def get_display_value_for_output(self, parameter_name: str, output_value: Any) -> Any:
        local = getattr(self, "_ui_projection", None)
        projection = local.get() if local is not None else None
        if parameter_name == UI and projection is not None and output_value is projection[0]:
            return projection[1]
        parent = getattr(super(), "get_display_value_for_output", None)
        return parent(parameter_name, output_value) if callable(parent) else output_value

    def _sound_ui_state(self, *, committed: bool = False) -> tuple[dict[str, Any], tuple]:
        """Build the display snapshot and candidate catalog cache without writes."""
        state = copy.deepcopy({key: value for key, value in self._state_sound.items() if key != "assets"})
        state.update(_shot_routing.source_shot_status_fields(
            self, self._state_sound, committed=committed, require_render=True))
        state["site_settings"] = copy.deepcopy(getattr(self, "_site_profile", {"links": [], "revision": "0", "write_site_id": "hq"}))
        state["site_settings_result"] = copy.deepcopy(getattr(self, "_site_result", {}))
        state["site_picker_draft"] = dict(getattr(self, "_site_picker", {}))
        state["site_projects"] = self._folder_projects()
        for item in state["site_projects"]:
            if item.get("project_root"):
                item.setdefault("project_uid", project_uid(Path(item["project_root"])))
        state["site_profiles"] = site_profiles(state["site_projects"], "sound")
        try:
            from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
            base = str(GriptapeNodes.StaticFilesManager().static_server_base_url).rstrip("/")
        except Exception:
            base = ""
        source_assets = self._state_sound["assets"]
        scope = (state["project_root"], state["project_uid"], state["channel_uuid"], base, state["site_settings"]["revision"])
        cached = self._ui_catalog_cache
        if cached is None or cached[0] != scope or cached[1] != source_assets:
            assets = copy.deepcopy(source_assets)
            for asset in assets:
                try:
                    path = relative_audio_path(Path(state["project_root"]), asset["relative_path"], state["site_settings"])
                    raw = str(path)
                    external = raw if raw.startswith("\\\\") else raw.replace("\\", "/").lstrip("/")
                    asset["preview_url"] = base + "/external/" + quote(external, safe="/:") + f"?v={asset.get('size', 0)}-{asset.get('mtime_ns', 0)}" if base else ""
                except Exception:
                    asset["preview_url"] = ""
            key = hashlib.sha256(json.dumps([scope, assets], ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            cached = (scope, copy.deepcopy(source_assets), assets, key)
        state["assets"] = cached[2]
        # Browser preview URLs are presentation only, never authority.
        for track in state["tracks"]:
            try:
                path = relative_audio_path(Path(state["project_root"]), track["relative_path"], state["site_settings"])
                raw = str(path)
                external = raw if raw.startswith("\\\\") else raw.replace("\\", "/").lstrip("/")
                track["preview_url"] = base + "/external/" + quote(external, safe="/:") + "?v=" + track["media_signature"][:16] if base else ""
            except Exception:
                track["preview_url"] = ""
        return state, cached

    def _hmb_sound_ui_read_snapshot(self, expected_stream_id: str) -> dict[str, Any]:
        """Read a coherent UI baseline without publishing, scanning or advancing it."""
        with self._lock:
            if self._hmb_node_deleted or expected_stream_id and expected_stream_id != self._ui_stream:
                raise ValueError("Sound UI owner changed")
            if self._ui_previous is None:
                # Save hydration starts a new stream before the first publish.
                state, cached = self._sound_ui_state()
                catalog_key, sequence = cached[3], self._ui_sequence
            else:
                catalog_key, state, sequence = self._ui_previous
            value = copy.deepcopy(state)
            value["__hmb_sound_transport"] = {"schema": "hmb-sound-ui-transport", "version": 1,
                "mode": "full", "stream_id": self._ui_stream, "sequence": sequence, "catalog_key": catalog_key}
            return value

    def _publish(self, *, notify: bool = True, full: bool = False, outputs: bool = True,
                 edited_shot: tuple[str, str] | None = None) -> None:
        if self._hmb_node_deleted:
            return
        with self._lock:
            self._syncing = True
            try:
                state, self._ui_catalog_cache = self._sound_ui_state(committed=True)
                _set_parameter_silently(self, UI, state)
                publisher = getattr(self, "publish_update_to_parameter", None)
                if callable(publisher):
                    # Native publish stores its argument in output_values.
                    # Only display events are projected, never that argument.
                    token = self._ui_projection.set((state, self._sound_ui_projection(state, full=full)))
                    try:
                        publisher(UI, state)
                    except Exception:
                        self._ui_previous = None
                        raise
                    finally:
                        self._ui_projection.reset(token)
                if outputs:
                    snapshot = self._snapshot()
                    for name in OUTPUTS:
                        set_output(self, name, copy.deepcopy(snapshot))
            finally:
                self._syncing = False
        if notify:
            self._notify_consumers(edited_shot)

    def _sound_consumer_edges(self):
        from _hmb_connection_management import is_detached

        if getattr(self, "_hmb_node_deleted", False) or is_detached(self):
            return []
        try:
            workflow = getattr(self, "_workflow", None)
            connections = workflow.flows.connections if workflow is not None else self.engine.flow_manager.get_connections()
            targets = [
                (edge.target_node, edge.target_parameter.name)
                for name in OUTPUTS
                if (parameter := self.get_parameter_by_name(name)) is not None
                for edge in connections.get_outgoing_connections_from_parameter(self, parameter)
                if edge.source_node is self and edge.source_parameter is parameter
            ]
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError):
            # Compatible hosts without the outgoing index can still publish.
            from _hmb_shot_routing import _same_flow_nodes, _incoming_connections

            _flow, nodes = _same_flow_nodes(self)
            targets = [(node, getattr(edge, "target_parameter_name", ""))
                       for node in nodes for edge in _incoming_connections(node)
                       if getattr(edge, "source_node_name", "") == self.name
                       and getattr(edge, "source_parameter_name", "") in OUTPUTS]
        return [(node, port) for node, port in targets if node is not self and not is_detached(node)]

    def _notify_consumers(self, edited_shot: tuple[str, str] | None = None) -> None:
        notified = set()
        for node, parameter_name in self._sound_consumer_edges():
            try:
                if id(node) in notified:
                    continue
                if (edited_shot and all(edited_shot) and parameter_name == "SHOT_SOUND_IN"
                        and _shot_routing._seedance_execution_mode(node) == "shot"):
                    sub = _shot_routing._subscription_for(node)
                    if (sub is not None and sub.kind == _shot_routing.KIND_SEEDANCE and sub.enabled
                            and sub.channel_uuid and sub.shot_uuid
                            and (sub.channel_uuid, sub.shot_uuid) != edited_shot):
                        continue
                notified.add(id(node))
                callback = getattr(node, "_hmb_hydrate_sound_source", None)
                if callable(callback):
                    callback(self)
                else:
                    with self._lock:
                        snapshot = self._snapshot()
                    node.set_parameter_value(parameter_name, snapshot)
            except Exception:
                # A broken projection on one receiver cannot stop its siblings.
                continue

    def _registered_image_context(self, expected_project: Any = None, expected_catalog: Any = None) -> dict[str, Any] | None:
        """Resolve current project metadata from one real retained Image publisher."""
        try:
            from _hmb_shot_routing import _same_flow_nodes
            from _hmb_connection_management import is_detached, relationship_suspended
            flow, nodes = _same_flow_nodes(self)
            if not flow or self not in nodes:
                return None
            contexts = []
            for source in nodes:
                metadata = getattr(source, "metadata", {}) or {}
                if (type(source).__name__ != "HMBImageAssetLibrary" or metadata.get("library") != "HMB_GP_Production"
                        or metadata.get("node_type") != "HMBImageAssetLibrary" or getattr(source, "_hmb_node_deleted", False)
                        or is_detached(source) or relationship_suspended(source, self)):
                    continue
                if Path(inspect.getfile(type(source))).resolve() != Path(__file__).with_name("HMBImageAssetLibrary.py").resolve():
                    continue
                raw = source.get_parameter_value("HMB_IMAGE_ASSET_STATE")
                if isinstance(raw, str):
                    read_fields = getattr(source, "_hmb_normalized_project_fields", None)
                    fields = read_fields(raw) if callable(read_fields) else None
                    raw = fields if fields is not None else json.loads(raw)
                if not isinstance(raw, dict) or not raw.get("project_root"):
                    continue
                image_root = sound_project_path(raw["project_root"])
                if image_root.name.casefold() != "ai_ct_image":
                    continue
                if isinstance(expected_project, dict) and expected_project.get("root") and sound_project_path(expected_project["root"]) != image_root:
                    continue
                catalog = _normalize_shot_catalog(source._hmb_shot_routing_catalog(), strict=True, allow_sparse=True)
                if not catalog:
                    continue
                if expected_catalog and any(catalog.get(key) != expected_catalog.get(key) for key in ("channel_uuid", "publisher_instance_uuid", "generation", "metadata_sha256")):
                    continue
                contexts.append({"source": source, "project_id": image_root.parent.name,
                    "project_root": str(image_root.parent / "Ai_Ct_audio"), "catalog": catalog})
            return contexts[0] if len(contexts) == 1 else None
        except Exception:
            return None

    def _has_image_peer(self) -> bool:
        try:
            from _hmb_shot_routing import _same_flow_nodes
            _flow, nodes = _same_flow_nodes(self)
            return any(type(node).__name__ == "HMBImageAssetLibrary" and not getattr(node, "_hmb_node_deleted", False) for node in nodes)
        except Exception:
            return False

    def _activate_sound_context(self, context: dict[str, Any]) -> None:
        """Switch only Sound's own project state; old assignments remain archived."""
        root = sound_project_path(context["project_root"])
        root = Path(self._root_aliases.get(str(root).casefold(), str(root)))
        catalog = _normalize_shot_catalog(context.get("catalog"), strict=True, allow_sparse=True)
        channel = catalog.get("channel_uuid", "")
        uid = project_uid(root)
        target_key = self._project_key({"project_uid": uid, "channel_uuid": channel})
        with self._lock:
            if self._hmb_node_deleted:
                return
            state = self._state_sound
            old_key, old_root = self._project_key(state), state.get("project_root", "")
            changed = old_key != target_key
            owner_changed = self._image_project_source is not context.get("source")
            if changed:
                histories = copy.deepcopy(state["project_states"])
                if old_root:
                    histories[old_key] = self._project_document(state)
                if len(histories) > 64:
                    raise SoundError("SOUND_TRACK_LIMIT", "보존된 사운드 프로젝트 기록을 확인하세요.")
                saved = histories.get(target_key, {})
                state["project_states"] = histories
                state.update(project_id=context["project_id"], project_root=str(root), project_uid=uid, channel_uuid=channel,
                    tracks=copy.deepcopy(saved.get("tracks", [])), shot=copy.deepcopy(saved.get("shot", default_state()["shot"])))
                if old_root != str(root):
                    state.update(assets=[], folders=[], catalog_folder=None)
                    self._site_profile = {"links": [], "revision": "0", "write_site_id": "hq"}
            self._image_project_source = context.get("source")
            self._catalog_available = bool(catalog)
            catalog_changed = changed or state["shot_catalog"] != catalog
            if catalog_changed or (channel and channel == self._restore_unselected_channel):
                selected = self._select_catalog_shot(state["shot"], catalog, select_first=catalog_changed)
                roster_changed = changed or self._sound_shot_roster(state["shot_catalog"]) != self._sound_shot_roster(catalog)
                if roster_changed or state["shot"] != selected:
                    state["revision"] += 1
                state["shot_catalog"] = catalog
                state["shot"] = selected
            if changed or owner_changed:
                self._context_epoch += 1
                self._generation += 1
                self._pending_job = None
                self._sound_preparing = False
                self._sound_preparation_error = ""
                state["busy"] = False
            state["projects"] = [{"project_id": state["project_id"], "project_root": state["project_root"]}]
            if catalog_changed or owner_changed:
                self._publish(notify=False)
            self._scan_sound_context()

    def _scan_sound_context(self, *, force: bool = False, folder: str | None = None,
                            selected: dict[str, Any] | None = None) -> None:
        with self._lock:
            state = self._state_sound
            root = selected["project_root"] if selected else state["project_root"]
            uid, epoch = state["project_uid"], self._context_epoch
            if not root or (selected is None and folder is None and not force and self._scan_requested_root == uid):
                return
            if selected is None and folder is None:
                self._scan_requested_root = uid
            def work():
                profile = get_site_settings(root, "sound", fresh=force)
                assets = browse_sound_folder(root, folder, profile=profile, refresh=force)
                canonical_root = assets.canonical_root
                canonical_uid = project_uid(canonical_root)
                def commit():
                    if epoch != self._context_epoch or state["project_uid"] != uid:
                        return False
                    confirmed = getattr(self, "_confirmed_site_revision", None)
                    if (confirmed and confirmed[0] == root and confirmed[1] != profile["revision"]
                            and confirmed[1] == get_site_settings(root, "sound")["revision"]):
                        return False
                    if selected and state["project_root"] != root and state["tracks"]:
                        raise SoundError("SOUND_PROJECT_IN_USE", "기존 사운드는 보존했습니다. 현재 샷의 사운드 폴더 연결을 확인하세요.")
                    if canonical_uid != uid or selected:
                        old_key = self._project_key(state)
                        if state["tracks"] and canonical_uid != uid:
                            state["project_states"][old_key] = self._project_document(state)
                        canonical_key = self._project_key({"project_uid": canonical_uid, "channel_uuid": state["channel_uuid"]})
                        saved = state["project_states"].get(canonical_key, {}) if canonical_uid != uid else state
                        state.update(project_id=selected["project_id"] if selected else canonical_root.parent.name,
                            project_root=str(canonical_root), project_uid=canonical_uid,
                            tracks=copy.deepcopy(saved.get("tracks", [])))
                        state["shot"] = _normalize_shot_selection(saved.get("shot", state["shot"]), state["shot_catalog"])
                        if canonical_uid != uid:
                            state["folders"] = []
                            self._context_epoch += 1
                        self._root_aliases[str(absolute_path(root)).casefold()] = str(canonical_root)
                    state["assets"] = list(assets)
                    state["folders"] = self._merged_sound_folders(state["folders"], assets.folders, folder)
                    state["catalog_folder"] = folder
                    self._site_profile = profile
                    self._scan_requested_root = canonical_uid
                    if canonical_uid != uid and selected is None:
                        state["revision"] += 1
                        self._publish(notify=False)
                    if assets.warnings:
                        state.update(status=" / ".join(assets.warnings), error_code="SOUND_FOLDER_UNAVAILABLE")
                        return False
                return commit
            self._start_job(work, "사운드 폴더 읽는 중…", replace=True, scope=None, catalog_only=selected is None)

    @staticmethod
    def _merged_sound_folders(previous: list[str], children: list[str], parent: str | None) -> list[str]:
        if parent == "":
            return sorted(set(children), key=str.casefold)
        prefix = parent + "/" if parent is not None else ""
        immediate = {name.removeprefix(prefix).split("/", 1)[0] for name in children}
        kept = [name for name in previous if not name.startswith(prefix)
                or name.removeprefix(prefix).split("/", 1)[0] in immediate]
        return sorted(set(kept).union(children), key=str.casefold)

    def _hmb_follow_image_asset_project(self, project: Any) -> None:
        # Internal context discovery only. Image files, asset selections and UI
        # project controls never become Sound records.
        context = self._registered_image_context(expected_project=project)
        if context is not None:
            self._activate_sound_context(context)

    def _discover_standalone_context(self, *, force: bool = False) -> None:
        with self._lock:
            if self._hmb_node_deleted or self._image_project_source is not None or (self._standalone_discovery_started and not force):
                return
            if self._has_image_peer():
                self._state_sound.update(status="ImageAsset의 샷 연결을 기다리는 중", error_code="")
                return
            self._standalone_discovery_started = True
            def work():
                projects = discover_sound_projects(DEFAULT_PROJECTS_ROOT, refresh=force)
                def commit():
                    current = self._registered_image_context()
                    if current is not None:
                        self._activate_sound_context(current)
                        return
                    self._state_sound["projects"] = projects
                    if len(projects) == 1 and not self._has_image_peer():
                        self._activate_sound_context({**projects[0], "source": None, "catalog": {}})
                    else:
                        self._state_sound.update(status="샷 컨텍스트가 필요합니다. 이미지 라이브러리의 프로젝트·샷을 선택하세요.", error_code="SOUND_CONTEXT_REQUIRED")
                        return False
                return commit
            self._start_job(work, "사운드 경로 확인 중…", replace=True)

    def _schedule_reconcile(self) -> None:
        try:
            from _hmb_shot_routing import schedule_post_registration_reconcile
            schedule_post_registration_reconcile(self)
        except Exception:
            pass

    def _start_job(self, operation, message: str, *, replace: bool = False, preparing: bool = False,
                   scope: tuple[str, str] | None = ("", ""), on_superseded=None, catalog_only: bool = False,
                   retain_on_failure: bool = False) -> None:
        with self._lock:
            if self._worker is not None:
                if not replace:
                    raise SoundError("SOUND_BUSY", "사운드 준비가 끝난 뒤 다시 선택하세요.")
                self._generation += 1
                self._sound_preparing = preparing
                self._sound_preparation_error = ""
                self._sound_pending_scope = scope
                self._pending_job = (operation, self._generation, on_superseded, catalog_only, retain_on_failure)
                self._state_sound.update(busy=True, status=message, error_code="")
                self._publish(notify=False, outputs=not catalog_only)
                return
            self._generation += 1
            self._sound_preparing = preparing
            self._sound_preparation_error = ""
            self._sound_pending_scope = scope
            generation = self._generation
            self._state_sound.update(busy=True, status=message, error_code="")
            context = contextvars.copy_context()
            try:
                completion_loop = asyncio.get_running_loop()
            except RuntimeError:
                completion_loop = None
                try:
                    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
                    candidate = GriptapeNodes.EventManager().event_loop
                    if candidate.is_running() and not candidate.is_closed():
                        completion_loop = candidate
                except Exception:
                    pass

            def launch(active_operation, active_generation, superseded, display_only, retain):
                def finish(result, failure):
                    with self._lock:
                        if self._worker is not worker:
                            return
                        try:
                            if not self._hmb_node_deleted and active_generation == self._generation:
                                if failure is not None:
                                    raise failure
                                outcome = result()
                                if active_generation == self._generation:
                                    self._sound_preparing = False
                                    if not display_only:
                                        self._state_sound["revision"] += 1
                                    self._state_sound["busy"] = False
                                    if outcome is not False:
                                        self._state_sound.update(status="사운드 준비 완료", error_code="")
                        except Exception as exc:
                            if not self._hmb_node_deleted and active_generation == self._generation:
                                if self._sound_preparing and not retain:
                                    self._sound_preparation_error = "SOUND_PREPARATION_FAILED"
                                self._sound_preparing = False
                                if not display_only:
                                    self._state_sound["revision"] += 1
                                self._state_sound.update(busy=False, status=str(exc) if isinstance(exc, SoundError) else "사운드 준비에 실패했습니다. 연결과 음원 형식을 확인하세요.", error_code=getattr(exc, "code", "SOUND_PREPARATION_FAILED"))
                        pending, self._pending_job = self._pending_job, None
                        self._worker = None
                        if self._hmb_node_deleted:
                            if retain and superseded is not None:
                                superseded(result, failure)
                            return
                        if active_generation == self._generation:
                            try:
                                self._publish(notify=not display_only, outputs=not display_only,
                                              edited_shot=self._sound_pending_scope if not self._state_sound.get("error_code") else None)
                            except Exception:
                                pass  # Accepted data is retained for read-only UI recovery.
                        elif superseded is not None:
                            # A completed settings write still needs a receipt after
                            # a cancellation or a newer project scan takes over.
                            superseded(result, failure)
                            try:
                                self._publish(notify=False, outputs=False)
                            except Exception:
                                pass  # ui_sync reads the retained receipt.
                        if pending is not None:
                            launch(*pending)

                def run():
                    result, failure = None, None
                    try:
                        result = active_operation()
                    except Exception as exc:
                        failure = exc
                    if completion_loop is not None and completion_loop.is_running() and not completion_loop.is_closed():
                        try:
                            completion_loop.call_soon_threadsafe(context.copy().run, finish, result, failure)
                            return
                        except RuntimeError:
                            pass
                    # Synchronous SDK/CLI hosts have no running event loop.
                    finish(result, failure)

                worker = threading.Thread(target=lambda: context.copy().run(run), daemon=True, name="HMB-Sound-Prepare")
                self._worker = worker
                worker.start()

            self._publish(notify=False, outputs=not catalog_only)
            launch(operation, generation, on_superseded, catalog_only, retain_on_failure)

    def _folder_projects(self):
        state = self._state_sound
        projects = {item["project_id"]: dict(item) for item in state["projects"]}
        if state.get("project_root"):
            parent = Path(state["project_root"]).parent.parent
            for item in known_sound_projects(parent):
                projects.setdefault(item["project_id"], item)
            projects[state["project_id"]] = {key: state[key] for key in ("project_id", "project_root", "project_uid")}
        else:
            for item in known_sound_projects(DEFAULT_PROJECTS_ROOT):
                projects.setdefault(item["project_id"], item)
        return list(projects.values())

    def _install_sound_site_profile(self, root: str, profile: dict[str, Any]) -> None:
        self._site_profile = profile
        self._confirmed_site_revision = (root, profile["revision"])
        state = self._state_sound
        available = {"site:" + link["id"] for link in profile["links"]}
        def available_path(path: str) -> bool:
            return not path.startswith("site:") or path.split("/", 1)[0] in available
        state["folders"] = sorted({name for name in state["folders"] if available_path(name)} | available, key=str.casefold)
        state["assets"] = [row for row in state["assets"] if available_path(row["relative_path"])]
        if state["catalog_folder"] and not available_path(state["catalog_folder"]):
            state["catalog_folder"] = None

    def _folder_settings(self, request):
        if not isinstance(request, dict) or not isinstance(request.get("request_id"), str):
            raise SoundError("SOUND_COMMAND_INVALID", "폴더 관리 창을 다시 열어 주세요.")
        uid = request.get("project_uid")
        project = next((p for p in self._folder_projects() if uid in
                        (p.get("project_uid") or project_uid(Path(p["project_root"])), p["project_id"])), None)
        result = {"request_id": request["request_id"], "project_uid": uid, "ok": False}
        if not project:
            self._site_result = {**result, "message": "프로젝트를 먼저 선택하세요."}
            self._publish(notify=False, outputs=False)
            return
        root = project["project_root"]
        result["base_root"] = root
        self._site_picker_project = uid
        action = request.get("action")
        if action in ("browse_add", "confirm"):
            def publish(receipt):
                with self._lock:
                    self._site_result = receipt
                    if "revision" in receipt and root == self._state_sound["project_root"]:
                        self._install_sound_site_profile(root, {key: receipt[key] for key in DEFAULT_SITE_PROFILE})
                    self._publish(notify=False, outputs=False)
            run_site_folder_command(self, root, uid, request, "sound", publish)
            return
        if action == "update_links":
            try:
                profile = save_site_settings(root, request.get("links"), request.get("write_site_id"),
                                             request.get("expected_revision"), media="sound", existing_only=True)
                result.update(profile, ok=True, message="")
                if root == self._state_sound["project_root"]:
                    self._install_sound_site_profile(root, profile)
            except (ValueError, OSError) as exc:
                result["message"] = str(exc)
            self._site_result = result
            self._publish(notify=False, outputs=False)
            return
        if action in ("get", "picked"):
            try:
                profile = get_site_settings(root, "sound", fresh=action == "get")
                result.update(profile, ok=True, message="")
                if action == "picked":
                    result["picked_root"] = str(self.get_parameter_value("HMB_SITE_FOLDER_DRAFT") or "")
            except (ValueError, OSError) as exc:
                result["message"] = str(exc)
            self._site_result = result
            self._publish(notify=False, outputs=False)
            return
        if action != "save" or not request.get("expected_revision") or self._state_sound["busy"]:
            self._site_result = {**result, "message": "진행 중인 작업을 확인하고 폴더 목록을 다시 열어 주세요."}
            self._publish(notify=False, outputs=False)
            return

        epoch = self._context_epoch
        def save():
            try:
                profile = save_site_settings(root, request.get("links"), request.get("write_site_id"),
                                             request["expected_revision"], media="sound")
                result.update(profile, ok=True, message="")
            except (ValueError, OSError) as exc:
                result["message"] = str(exc)

            def commit(*, report_status=True):
                self._site_result = result
                if result["ok"] and epoch == self._context_epoch and root == self._state_sound["project_root"]:
                    self._install_sound_site_profile(root, profile)
                if report_status and result.get("message"):
                    self._state_sound["status"] = result["message"]
                    return False
            return commit
        def finish_superseded(commit, failure):
            if failure is None:
                commit(report_status=False)
            else:
                self._site_result = {**result, "message": str(failure)}
        self._start_job(save, "사운드 등록 폴더 확인 중…", on_superseded=finish_superseded, catalog_only=True)

    @hmb_binding_mutation
    def _concat_prompt_controls(self, scope, tracks):
        controls = {}
        for node, _ in self._sound_consumer_edges():
            preflight = getattr(node, "_hmb_preflight_sound_concat", None)
            if callable(preflight) and id(node) not in controls:
                controls[id(node)] = preflight(self, *scope, tracks)
        first = next(iter(controls.values()), None)
        if any(value != first for value in controls.values()):
            raise SoundError("SOUND_CONCAT_PROMPT_CONFLICT", "연결된 Prompt의 음원 지시가 서로 다릅니다. 원본을 유지했습니다.")
        if first is None and any(t.get("ranges") or t.get("prompt") for t in tracks):
            raise SoundError("SOUND_CONCAT_PROMPT_CONFLICT", "구간별 지시가 있는 음원입니다. 해당 샷의 Prompt 연결을 확인하세요.")
        return controls

    def _concat_shot(self, command):
        state = self._state_sound
        channel, shot = state["channel_uuid"], command.get("shot_uuid")
        scope = channel, shot
        rows = state["shot_catalog"].get("shots", [])
        active = state["shot"]["shot_uuid"] or (rows[0]["shot_uuid"] if len(rows) == 1 else "")
        row = next((item for item in rows if item["shot_uuid"] == shot), None)
        if (not state["project_root"] or shot != active or bool(channel) != bool(shot)
                or (channel and (not row or state["shot_catalog"].get("channel_uuid") != channel))):
            raise SoundError("SOUND_SHOT_MISMATCH", "현재 선택한 샷의 음원만 연결할 수 있습니다.")

        revision, epoch = state["revision"], self._context_epoch
        snapshot = self._snapshot()
        snapshot_tracks = snapshot["tracks"]
        tracks = [t for t in snapshot_tracks if t["enabled"] and (t["channel_uuid"], t["shot_uuid"]) == scope]
        ids = [t["instance_id"] for t in tracks]
        if len(ids) < 2 or command.get("instance_ids") != ids:
            raise SoundError("SOUND_CONTEXT_CHANGED", "현재 샷의 음원 목록과 순서를 다시 확인하세요.")
        snapshot = {**snapshot, "tracks": tracks}
        snapshot.pop("preparation_error", None)

        def check_current():
            if (self._hmb_node_deleted or getattr(self, "lock", False) or self._state_sound is not state
                    or epoch != self._context_epoch or revision != state["revision"]
                    or state["project_uid"] != snapshot["project_uid"]):
                raise SoundError("SOUND_CONTEXT_CHANGED", "음원 연결 중 프로젝트 또는 샷이 변경되었습니다.")

        def output_stem():
            binding = _shot_routing.capture_shot_hierarchy(self, *scope) if channel else {}
            members = binding.get("members", [])
            parent = next((m for m in members if m["gp_shot_uuid"] == shot), None)
            if parent and any(m["parent_id"] == parent["member_id"] for m in members):
                return _shot_routing.hierarchy_derived_names(binding)[shot]
            return _concat_output_stem(row["name"] if row else "", tracks)

        check_current()
        _shot_routing.assert_shot_editable(self, *scope)
        stem = output_stem()
        before = self._concat_prompt_controls(scope, tracks)
        pending = None

        def discard(*_):
            if pending is not None:
                pending.discard()

        def work():
            nonlocal pending
            pending = prepare_sound_concatenation(snapshot, output_stem=stem, channel_uuid=channel,
                                                  shot_uuid=shot, check_current=check_current)

            def commit():
                try:
                    check_current()
                    _shot_routing.assert_shot_editable(self, *scope)
                    if (output_stem() != stem or self._concat_prompt_controls(scope, tracks) != before
                            or self._snapshot()["tracks"] != snapshot_tracks):
                        raise SoundError("SOUND_CONTEXT_CHANGED", "샷 또는 Prompt 지시가 바뀌어 원본 음원을 유지했습니다.")
                    timed = [dict(t, _concat_duration_seconds=duration)
                             for t, duration in zip(tracks, pending.clip_durations, strict=True)]
                    controls = next(iter(self._concat_prompt_controls(scope, timed).values()), None) or {}
                    if set(controls) - {"role", "purpose", "target", "transcript", "lipsync", "gain_db", "start_seconds", "ranges"}:
                        raise SoundError("SOUND_CONCAT_PROMPT_CONFLICT", "연결할 음원의 Prompt 설정을 다시 확인하세요.")
                    merged = {**pending.track, **controls, "instance_id": str(uuid4())}
                    # Keep disabled tracks and every other Shot in the exact original order.
                    candidate = [t for t in state["tracks"] if t["instance_id"] not in ids[1:]]
                    index = next(i for i, t in enumerate(candidate) if t["instance_id"] == ids[0])
                    candidate[index] = merged
                    # Normalization intentionally omits auxiliary decoder metadata.
                    # Validate all identities, but only rewrite the new track.
                    candidate[index] = normalize_sound_snapshot({**snapshot, "tracks": candidate})["tracks"][index]
                    assets = state["assets"]
                    folder = merged["relative_path"].rpartition("/")[0]
                    if state["catalog_folder"] in ("", folder):
                        assets = [a for a in assets if a.get("source_uid") != merged["source_uid"]]
                        assets.append(pending.asset)
                        assets.sort(key=lambda a: a["relative_path"].casefold())
                    pending.publish()
                    state.update(tracks=candidate, assets=assets)
                finally:
                    discard()
            return commit

        self._start_job(work, "음원 이어붙이는 중…", preparing=True, scope=scope,
                        on_superseded=discard, retain_on_failure=True)

    def _command(self, value: Any) -> None:
        command = json.loads(value) if isinstance(value, str) else value
        if not isinstance(command, dict) or not isinstance(command.get("id"), str) or not 1 <= len(command["id"]) <= 128:
            raise SoundError("SOUND_COMMAND_INVALID", "사운드 명령을 다시 선택하세요.")
        with self._lock:
            if command.get("action") == "ui_sync":
                if self._hmb_node_deleted:
                    raise SoundError("SOUND_OWNER_UNAVAILABLE", "삭제된 사운드 라이브러리에는 작업할 수 없습니다.")
                # Read-only display recovery: no revision, binding, scan,
                # cancellation, normal-command acknowledgement, or output edit.
                self._publish(notify=False, full=True, outputs=False)
                return
            if command["id"] in self._seen_commands:
                return
            self._seen_commands.append(command["id"])
            self._seen_commands = self._seen_commands[-256:]
            action = command.get("action")
            edited_shot = None
            state = self._state_sound
            state["ack_command_id"] = command["id"]
            if action == "cancel":
                self._generation += 1
                self._pending_job = None
                self._sound_preparing = False
                self._sound_preparation_error = ""
                state.update(busy=False, status="사운드 준비를 취소했습니다.", error_code="")
                state["revision"] += 1
                self._publish(notify=False)
                return
            if self._hmb_node_deleted:
                raise SoundError("SOUND_OWNER_UNAVAILABLE", "삭제된 사운드 라이브러리에는 작업할 수 없습니다.")
            if action == "site_settings":
                self._folder_settings(command.get("site_settings_request"))
                return
            supplied = command.get("context")
            expected = {"project_uid": state["project_uid"], "channel_uuid": state["shot"].get("channel_uuid", ""),
                        "shot_uuid": state["shot"].get("shot_uuid", ""), "revision": state["revision"]}
            valid_context = supplied == expected
            if action == "concat":
                if supplied != {**expected, "channel_uuid": state["channel_uuid"]}:
                    raise SoundError("SOUND_CONTEXT_CHANGED", "현재 샷과 음원 목록을 확인하세요.")
                valid_context = True
            if action == "shot_add" and isinstance(supplied, dict):
                valid_context = (supplied.get("project_uid") == state["project_uid"]
                    and supplied.get("channel_uuid") == state["channel_uuid"] and supplied.get("revision") == state["revision"])
            if supplied is not None and not valid_context:
                raise SoundError("SOUND_CONTEXT_CHANGED", "프로젝트·샷 선택이 변경되었습니다. 현재 목록에서 다시 선택하세요.")
            if state["busy"] and action != "project":
                raise SoundError("SOUND_BUSY", "사운드 준비가 끝난 뒤 다시 선택하세요.")
            if action == "concat":
                self._concat_shot(command)
                return
            if action == "projects":
                def work():
                    projects = discover_sound_projects()
                    return lambda: state.update(projects=projects)
                self._start_job(work, "프로젝트 사운드 폴더 확인 중…")
                return
            if action in {"browse", "project", "refresh"}:
                if action == "browse":
                    folder = command.get("folder")
                    if not state["project_root"] or not isinstance(folder, str) or (folder and folder not in state["folders"]):
                        raise SoundError("SOUND_FOLDER_UNAVAILABLE", "현재 사운드 목록의 폴더를 선택하세요.")
                    self._scan_sound_context(folder=folder)
                elif action == "refresh" and not state["project_root"]:
                    self._discover_standalone_context(force=True)
                elif action == "refresh":
                    self._scan_sound_context(force=True, folder=state["catalog_folder"])
                else:
                    selected = next((p for p in state["projects"] if p["project_id"] == command.get("project_id")), None)
                    if not selected or not selected["project_root"]:
                        raise SoundError("SOUND_PROJECT_UNAVAILABLE", "현재 샷의 사운드 폴더를 확인하세요.")
                    if state["project_root"] != selected["project_root"] and state["tracks"]:
                        raise SoundError("SOUND_PROJECT_IN_USE", "기존 사운드는 보존했습니다. 현재 샷의 사운드 폴더 연결을 확인하세요.")
                    self._scan_sound_context(selected=dict(selected))
                return
            if action == "shot":
                identity = command.get("shot_uuid", "")
                selected = next((row for row in state["shot_catalog"].get("shots", []) if row["shot_uuid"] == identity), None)
                if identity and not selected:
                    raise SoundError("SOUND_SHOT_MISMATCH", "현재 프로젝트의 샷을 선택하세요.")
                state["shot"] = {"channel_uuid": state["channel_uuid"], **{k: selected[k] for k in ("shot_uuid", "number", "name")}} if selected else default_state()["shot"]
            elif action in {"add", "shot_add"}:
                if self._track_total(state) >= MAX_TRACKS:
                    raise SoundError("SOUND_TRACK_LIMIT", "사운드는 최대 64개 트랙까지 선택할 수 있습니다.")
                relative = command.get("relative_path")
                source_uid = command.get("source_uid")
                selected_asset = next((row for row in state["assets"] if (row.get("source_uid") == source_uid if source_uid else row["relative_path"] == relative)), None)
                if selected_asset is None or (source_uid and relative is not None and selected_asset["relative_path"] != relative):
                    raise SoundError("SOUND_SOURCE_UNAVAILABLE", "현재 목록에서 음원을 선택하세요.")
                relative = selected_asset["relative_path"]
                if action == "shot_add":
                    selected_shot = next((row for row in state["shot_catalog"].get("shots", []) if row["shot_uuid"] == command.get("shot_uuid")), None)
                    if selected_shot is None or state["shot_catalog"].get("channel_uuid") != state["channel_uuid"]:
                        raise SoundError("SOUND_SHOT_MISMATCH", "현재 이미지 라이브러리의 샷에만 사운드를 추가할 수 있습니다.")
                    scope = {"channel_uuid": state["channel_uuid"], **{key: selected_shot[key] for key in ("shot_uuid", "number", "name")}}
                else:
                    scope = copy.deepcopy(state["shot"])
                _shot_routing.assert_shot_editable(self, scope["channel_uuid"], scope["shot_uuid"])
                if any(t["relative_path"] == relative and t["shot_uuid"] == scope["shot_uuid"] and t["channel_uuid"] == scope["channel_uuid"] for t in state["tracks"]):
                    return
                root = state["project_root"]
                epoch = self._context_epoch
                def work():
                    track = make_sound_track(root, relative, channel_uuid=scope["channel_uuid"], shot_uuid=scope["shot_uuid"])
                    def commit():
                        _shot_routing.assert_shot_editable(self, scope["channel_uuid"], scope["shot_uuid"])
                        if state["project_root"] != root or epoch != self._context_epoch:
                            raise SoundError("SOUND_CONTEXT_CHANGED", "음원 준비 중 프로젝트·샷이 변경되었습니다.")
                        if scope["shot_uuid"] and not any(row["shot_uuid"] == scope["shot_uuid"] for row in state["shot_catalog"].get("shots", [])):
                            raise SoundError("SOUND_SHOT_MISMATCH", "음원 준비 중 대상 샷이 제거되었습니다.")
                        if any(t["relative_path"] == relative and t["shot_uuid"] == scope["shot_uuid"] and t["channel_uuid"] == scope["channel_uuid"] for t in state["tracks"]):
                            return
                        candidate = copy.deepcopy(state)
                        candidate["tracks"] = [*candidate["tracks"], track]
                        checked = self._normalize_saved_state(candidate)
                        state["tracks"] = checked["tracks"]
                    return commit
                self._start_job(work, "음원 원본·재생 정보 준비 중…", preparing=True, scope=(scope["channel_uuid"], scope["shot_uuid"]))
                return
            elif action in {"edit", "remove", "duplicate"}:
                track = next((t for t in state["tracks"] if t["instance_id"] == command.get("instance_id")), None)
                if track is None:
                    raise SoundError("SOUND_TRACK_UNAVAILABLE", "최신 사운드 목록에서 다시 선택하세요.")
                _shot_routing.assert_shot_editable(self, track["channel_uuid"], track["shot_uuid"])
                edited_shot = (track["channel_uuid"], track["shot_uuid"])
                if action == "remove":
                    state["tracks"] = [t for t in state["tracks"] if t is not track]
                elif action == "duplicate":
                    if self._track_total(state) >= MAX_TRACKS:
                        raise SoundError("SOUND_TRACK_LIMIT", "사운드는 최대 64개 트랙까지 선택할 수 있습니다.")
                    state["tracks"].append({**copy.deepcopy(track), "instance_id": str(uuid4())})
                else:
                    allowed = {"role", "purpose", "transcript", "target", "in_seconds", "out_seconds", "start_seconds", "gain_db", "enabled", "loop", "lipsync"}
                    changes = command.get("changes")
                    if not isinstance(changes, dict) or not set(changes) <= allowed:
                        raise SoundError("SOUND_EDIT_INVALID", "사운드 편집 항목이 올바르지 않습니다.")
                    previous = copy.deepcopy(track)
                    track.update(copy.deepcopy(changes))
                    try:
                        self._snapshot()
                    except Exception:
                        track.clear(); track.update(previous)
                        raise
            else:
                raise SoundError("SOUND_COMMAND_INVALID", "지원하지 않는 사운드 명령입니다.")
            state["revision"] += 1
            self._publish(edited_shot=edited_shot)

    def _hmb_assert_shots_retirable(self, channel_uuid, shot_uuids):
        with self._lock:
            scope = self._sound_pending_scope
            if self._sound_preparing and scope and scope[0] == channel_uuid and scope[1] in shot_uuids:
                raise ValueError("사운드 작업이 끝난 뒤 샷을 변경하세요.")

    def _hmb_retire_shots(self, channel_uuid, shot_uuids):
        # Remove assignments only. The project inventory and source audio stay intact.
        with self._lock:
            state = self._state_sound
            if state["channel_uuid"] != channel_uuid:
                return
            tracks = [t for t in state["tracks"] if t["channel_uuid"] != channel_uuid or t["shot_uuid"] not in shot_uuids]
            if len(tracks) == len(state["tracks"]):
                return
            state["tracks"] = tracks
            state["revision"] += 1
            state["project_states"].pop(self._project_key(state), None)
        self._publish(notify=False)

    def _hmb_reconcile_shot_routing(self, snapshot: Any) -> None:
        catalog = _normalize_shot_catalog(snapshot, strict=True, allow_sparse=True)
        context = self._registered_image_context(expected_catalog=catalog)
        if context is not None:
            self._activate_sound_context(context)
            self._publish(notify=False)
            return
        with self._lock:
            previous = self._state_sound["shot_catalog"]
            if previous.get("channel_uuid") == catalog["channel_uuid"]:
                if previous.get("generation", 0) > catalog["generation"]:
                    return
                if previous.get("generation") == catalog["generation"] and previous.get("metadata_sha256") != catalog["metadata_sha256"]:
                    raise SoundError("SOUND_SHOT_MISMATCH", "같은 샷 갱신 번호의 연결 데이터가 변경되었습니다.")
            if self._state_sound["channel_uuid"] and self._state_sound["channel_uuid"] != catalog["channel_uuid"] and self._state_sound["tracks"]:
                self._state_sound.update(status="기존 사운드 샷 연결을 보존했습니다. 원래 프로젝트를 확인하세요.", error_code="SOUND_SHOT_MISMATCH")
                return
            self._state_sound["channel_uuid"] = catalog["channel_uuid"]
            self._state_sound["shot_catalog"] = catalog
            previous_shot = self._state_sound["shot"]
            self._state_sound["shot"] = self._select_catalog_shot(previous_shot, catalog)
            self._catalog_available = True
            roster_changed = self._sound_shot_roster(previous) != self._sound_shot_roster(catalog)
            if roster_changed or self._state_sound["shot"] != previous_shot:
                self._state_sound["revision"] += 1
            self._publish(notify=False, outputs=roster_changed)

    def _hmb_clear_shot_routing_catalog(self, reason: str = "publisher_unavailable") -> dict[str, Any]:
        with self._lock:
            self._catalog_available = False
            self._state_sound["shot_catalog"] = {}
            self._state_sound["shot"] = default_state()["shot"]
            self._state_sound["revision"] += 1
            self._publish(notify=False)
        return self._hmb_shot_channel_subscription()

    def _hmb_shot_channel_subscription(self) -> dict[str, Any]:
        return {"schema": "hmb-shot-channel-subscription", "version": 1, "participant_kind": "sound",
            "enabled": bool(self._state_sound["channel_uuid"] and self._catalog_available and not self._hmb_node_deleted),
            "channel_uuid": self._state_sound["channel_uuid"], "shot_uuid": "", "shot_number": 1, "shot_name": "Sound Library"}

    def _hmb_shot_routing_status(self, value: Any) -> None:
        self._route_status = copy.deepcopy(value)

    def after_value_set(self, parameter: Any, value: Any) -> Any:
        result = getattr(super(), "after_value_set", lambda *_: None)(parameter, value)
        if self._syncing:
            return result
        name = getattr(parameter, "name", parameter)
        if name == "HMB_SITE_FOLDER_DRAFT":
            self._site_picker = {"project_uid": getattr(self, "_site_picker_project", self._state_sound.get("project_uid", "")),
                                 "path": str(value or ""), "token": uuid4().hex}
            self._publish(notify=False, outputs=False)
        elif name == COMMAND and value:
            try:
                self._command(value)
            except Exception as exc:
                with self._lock:
                    self._state_sound.update(status=str(exc) if isinstance(exc, SoundError) else "사운드 작업을 완료하지 못했습니다.", error_code=getattr(exc, "code", "SOUND_COMMAND_FAILED"))
                self._publish(notify=False)
        elif name == UI and isinstance(value, dict):
            if "__hmb_sound_command" in value:
                try:
                    self._command(value["__hmb_sound_command"])
                except Exception as exc:
                    with self._lock:
                        self._state_sound.update(status=str(exc) if isinstance(exc, SoundError) else "사운드 작업을 완료하지 못했습니다.", error_code=getattr(exc, "code", "SOUND_COMMAND_FAILED"))
                    self._publish(notify=False)
                finally:
                    # The SDK stores the incoming property before this hook.
                    # Duplicate/no-op commands must not leave that envelope in
                    # a saved workflow or keep a widget awaiting its ack.
                    retained = self.get_parameter_value(UI)
                    if isinstance(retained, dict) and "__hmb_sound_command" in retained:
                        self._publish(notify=False, outputs=False)
                return result
            # Live UI owns bounded commands only. Native initial_setup restores
            # through set_parameter_value because the SDK suppresses this hook.
            self._publish(notify=False)
        return result

    def after_deserialize(self, *args: Any, **kwargs: Any) -> Any:
        result = getattr(super(), "after_deserialize", lambda *_a, **_k: None)(*args, **kwargs)
        for name in OUTPUTS:
            parameter = _parameter_object(self, name)
            if parameter is not None:
                parameter.hide = parameter.hide_property = True
                parameter.ui_options = {**(parameter.ui_options or {}), **_HIDDEN_OUTPUT_UI}
        self._schedule_reconcile()
        return result

    def _hmb_post_registration_shot_discovery(self) -> None:
        if not self._hmb_node_deleted:
            context = self._registered_image_context()
            if context is not None:
                self._activate_sound_context(context)
            elif not self._state_sound["project_root"]:
                self._discover_standalone_context()
            elif not self._scan_requested_root:
                self._scan_sound_context()
            self._publish(full=True)
            if context is not None:
                # Registration discovery can enable Sound after ImageAsset's
                # last routing pass. Reconcile this authoritative context on
                # the host's next turn, including Image-before-Sound creation.
                from _hmb_shot_routing import schedule_post_hydration_reconcile
                schedule_post_hydration_reconcile(self)

    def _hmb_post_hydration_state_restore(self) -> None:
        if not self._hmb_node_deleted:
            context = self._registered_image_context()
            if context is not None:
                self._activate_sound_context(context)
            elif self._state_sound["project_root"] and not self._scan_requested_root:
                self._scan_sound_context()
            self._publish(full=True)

    def after_node_deleted(self, *args: Any, **kwargs: Any) -> Any:
        self._hmb_node_deleted = True
        self._generation += 1
        self._pending_job = None
        self._sound_preparing = False
        from _hmb_shot_routing import release_node_lifecycle
        release_node_lifecycle(self)
        return getattr(super(), "after_node_deleted", lambda *_a, **_k: None)(*args, **kwargs)

    def process(self):
        self._resolved_sound_inputs = None
        self._publish()
        source = self._wired_image_catalog()
        with self._lock:
            if source is not None and not self._hmb_node_deleted and not self._sound_preparing and not self._sound_preparation_error:
                self._resolved_sound_inputs = source, copy.deepcopy(self._sound_completion_inputs())
