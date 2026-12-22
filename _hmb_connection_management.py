"""Local, durable and reversible connection management for every HMB node.

Only official retained connection/metadata requests mutate the graph. A short
transaction holds node callbacks so disconnecting never becomes a destructive
source-clear operation. Durable per-relation fences stop automatic rebinding.
No provider, renderer or account operation is used. Refresh may schedule the
existing local source check for an exact connected Image Bash workspace.
"""
from __future__ import annotations

from _hmb_deletion_guard import hmb_binding_management, request_workflow_scope

from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
import hashlib
import json
import threading
from typing import Any, Callable
from uuid import UUID, uuid4
import weakref

LIBRARY = "HMB_GP_Production"
IDENTITY = "hmb_connection_identity_v1"
STATE = "hmb_connection_management_v1"
FENCES = "hmb_connection_fences_v1"
_INTERNAL = ContextVar("hmb_connection_management_internal", default=False)
_LOCK = threading.RLock()
_HANDLERS = globals().get("_HANDLERS", weakref.WeakKeyDictionary())

# Display projections only. Never replay a command, credential, saved state
# input or output through a setter when repairing a mounted editor.
_WIDGET_DISPLAYS = {
    "HMBImageAssetLibrary": ("HMB_IMAGE_ASSET_STATE",),
    "HMBVideoPickerLibrary": ("HMB_PICKER_STATE",),
    "HMBSoundLibrary": ("HMB_SOUND_UI_STATE",),
    "HMBPromptLibrary": ("HMB_UI_STATE",),
    "HMBAgentLibrary": ("HMB_AGENT_UI", *(f"HMB_AGENT_SHOT_ROW_{i}" for i in range(1, 6))),
    "HMBAnalysisAgent": ("HMB_ANALYSIS_UI_STATE",),
    "HMBSeedanceGeneration": ("HMB_SEEDANCE_SHOT_UI", "HMB_SEEDANCE_ONLY_SHOT_UI", "HMB_SEEDANCE_GALLERY"),
    "HMBFinishLookLibrary": ("HMB_FINISH_LOOK_UI_STATE",),
    "HMBColorLUTLibrary": ("HMB_COLOR_LUT_UI_STATE",),
    "HMBImageBash": ("HMB_IMAGE_BASH_UI",),
    "HMBImageGeneration": ("HMB_IMAGE_GENERATION_UI", "HMB_IMAGE_GENERATION_GALLERY"),
    "HMBImageLoader": ("HMB_IMAGE_LOADER_UI",),
}


def _metadata(node: Any) -> dict:
    value = getattr(node, "metadata", None)
    return value if isinstance(value, dict) else {}


def _id(node: Any) -> str:
    value = _metadata(node).get(IDENTITY)
    try:
        return str(UUID(value)) if isinstance(value, str) else ""
    except ValueError:
        return ""


def _state(node: Any) -> dict:
    value = _metadata(node).get(STATE)
    return value if isinstance(value, dict) and value.get("version") == 1 else {}


def is_detached(node: Any) -> bool:
    return _state(node).get("detached") is True


def validate_worker_shot(node: Any, parameter: str, errors: list[Exception] | None) -> list[Exception] | None:
    """A transient SDK worker receives fields but no live shot graph.

    Inspect only the transported input. A disconnected graph in the editor
    can be mid-restore, so absence of connections is never a worker signal.
    """
    engine = getattr(getattr(node, "workflow", None), "engine", None)
    if getattr(getattr(engine, "library_manager", None), "is_worker", None) is not True:
        return errors
    if is_detached(node) or getattr(node, "_hmb_explicit_only", False) is True:
        return errors
    raw = getattr(node, "parameter_values", {}).get(parameter)
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return errors  # Existing input validation owns malformed values.
    if not isinstance(raw, dict) or raw.get("execution_mode") == "only":
        return errors
    for notice in (raw.get("manual_rebind"), getattr(node, "_hmb_manual_rebind", None)):
        if isinstance(notice, dict) and notice.get("required") is True:
            return errors
    shot = raw.get("shot")
    if not isinstance(shot, dict) or not all(isinstance(shot.get(k), str) and shot[k].strip()
                                             for k in ("channel_uuid", "shot_uuid")):
        return errors
    return [*(errors or ()), RuntimeError(
        "격리 워커에서는 샷 연결을 확인할 수 없어 실행을 중단했습니다. "
        "그룹 또는 루프의 격리 실행을 끄고 원래 워크플로에서 이 샷을 다시 실행하세요."
    )]


def uses_native_controls(node: Any) -> bool:
    if is_detached(node):
        return True
    try:
        from griptape_nodes.retained_mode import engine as sdk_engine
    except ImportError:
        return False

    has_current_engine = getattr(sdk_engine, "has_current_engine", None)
    if not callable(has_current_engine) or not has_current_engine():
        return False
    return getattr(sdk_engine.current_engine(), "_hmb_basic_editor", False) is True


def _kind(node: Any) -> str:
    from _hmb_shot_routing import _subscription_for
    sub = _subscription_for(node)
    return sub.kind if sub is not None else str(_metadata(node).get("node_type") or type(node).__name__)


def _fences(node: Any) -> tuple[dict, ...]:
    raw = _metadata(node).get(FENCES)
    return tuple(value for value in raw if isinstance(value, dict)) if isinstance(raw, list) else ()


def target_has_suspended_role(node: Any, source_kind: str = "") -> bool:
    identity = _id(node)
    return is_detached(node) or any(
        row.get("target_id") == identity and (not source_kind or row.get("source_kind") == source_kind)
        for row in _fences(node))


def relationship_suspended(source: Any, target: Any, *, source_parameter: str = "", target_parameter: str = "") -> bool:
    if _INTERNAL.get():
        return False
    if is_detached(source) or is_detached(target):
        return True
    identity = _id(target)
    if not identity:
        return False
    for row in _fences(target):
        if row.get("target_id") != identity:
            continue
        port = row.get("target_parameter_name")
        if target_parameter and port:
            if port == target_parameter:
                return True  # Do not route around the original source lease.
            continue
        if row.get("source_id") == _id(source) or row.get("source_kind") == _kind(source):
            return True
    return False


def transaction_active() -> bool:
    return _INTERNAL.get()


@contextmanager
def execution_reservation():
    """Serialize short execution reservations with connection changes.

    Acquire before a node's own execution lock; release before any await,
    provider call or media work. This does not bypass connection fences.
    """
    with _LOCK:
        yield


def _inventory(engine: Any) -> tuple[dict[str, Any], dict[str, str]]:
    from _hmb_deletion_guard import _retained_nodes, _parent
    nodes = _retained_nodes(engine)
    return nodes, {name: _parent(engine, node) for name, node in nodes.items()}


def _context(engine: Any) -> tuple[str, str]:
    manager = engine.context_manager
    if not manager.has_current_workflow() or not manager.has_current_flow():
        raise ValueError("현재 워크플로와 flow를 먼저 여세요.")
    return manager.get_current_workflow_name(), manager.get_current_flow().name


def _busy(node: Any, *, allow_retired: bool = False) -> bool:
    state = getattr(node, "state", None)
    if (bool(getattr(node, "lock", False)) or (not allow_retired and bool(getattr(node, "_hmb_node_deleted", False)))
            or str(getattr(state, "value", state)).casefold() == "resolving"
            or str(getattr(state, "name", "")).casefold() == "resolving"):
        return True
    if any(getattr(node, key, False) is True for key in (
            "_busy", "_hmb_run_in_progress", "_hmb_execution_pending", "_hmb_process_running",
            "_broker_action_running", "_generation_refresh_running", "_hmb_draft_finalize_pending")):
        return True
    if getattr(node, "_hmb_active_operation", None) is not None or getattr(node, "_hmb_pending_operation_id", ""):
        return True
    if _metadata(node).get("node_type") == "HMBAnalysisAgent" and getattr(node, "_job", None) is not None:
        return True
    # Web rerenders run in an isolated facade while the retained Generator can
    # remain RESOLVED. Its owner event/claim still protects the live sources.
    generation_active = getattr(node, "_generation_run_active", None)
    if (callable(getattr(generation_active, "is_set", None)) and generation_active.is_set()
            or getattr(node, "_hmb_web_rerender_active_claim", None) is not None):
        return True
    locks = getattr(node, "_hmb_shot_execution_locks", {})
    locks = list(locks.values()) if isinstance(locks, dict) else []
    locks.append(getattr(node, "_hmb_process_lock", None))
    if any(callable(getattr(lock, "locked", None)) and lock.locked() for lock in locks):
        return True
    if getattr(node, "_hmb_shot_workers", {}) or getattr(node, "_hmb_row_runs", {}):
        return True
    callback = getattr(node, "_hmb_web_rerender_busy", None)
    if callable(callback) and callback() is True:
        return True
    for key in ("_worker", "_web_upload_worker"):
        worker = getattr(node, key, None)
        if callable(getattr(worker, "is_alive", None)) and worker.is_alive():
            return True
    # A saved Draft starts a passive Final-status observer on reopen. That GET
    # watch can remain pending while the Draft is merely available or offline;
    # it does not own topology or submit a render. Actual Final dispatch and
    # generation/refresh ownership above must still prevent disconnection.
    future = getattr(node, "_hmb_draft_finalize_future", None)
    if callable(getattr(future, "done", None)) and not future.done():
        return True
    return getattr(getattr(node, "_hmb_my_box_controller_instance", None), "_busy", False) is True


def _wire_rows(engine: Any, node: Any) -> list[dict]:
    from griptape_nodes.retained_mode.events.connection_events import ListConnectionsForNodeRequest
    result = engine.handle_request(ListConnectionsForNodeRequest(node_name=node.name, include_internal=True, broadcast_result=False))
    if not result.succeeded():
        raise ValueError("선 연결 상태를 확인하지 못했습니다.")
    retained_edges = tuple(engine.flow_manager.get_connections().connections.values())
    rows = {}
    for incoming, edges in ((True, result.incoming_connections), (False, result.outgoing_connections)):
        for edge in edges:
            value = {"source_node_name": str(edge.source_node_name) if incoming else node.name,
                     "target_node_name": node.name if incoming else str(edge.target_node_name),
                     "source_parameter_name": str(edge.source_parameter_name),
                     "target_parameter_name": str(edge.target_parameter_name)}
            # Public Incoming/OutgoingConnection DTOs omit the internal flag.
            # Preserve it from the current retained edge, without mutating it.
            value["is_node_group_internal"] = any(
                getattr(current, "is_node_group_internal", False)
                for current in retained_edges
                if current.source_node.name == value["source_node_name"]
                and current.target_node.name == value["target_node_name"]
                and current.source_parameter.name == value["source_parameter_name"]
                and current.target_parameter.name == value["target_parameter_name"])
            rows[tuple(value.values())] = value
    return list(rows.values())


def _shots(source: Any, target: Any) -> list[dict]:
    from _hmb_shot_routing import _subscription_for, _manager_shot_subscriptions, _is_shot_manager
    declared = getattr(target, "_hmb_connection_dependency_shots", None)
    if callable(declared):
        return declared(source)
    sub = _subscription_for(target)
    if sub is None:
        return []
    rows = _manager_shot_subscriptions(target, sub.kind) if _is_shot_manager(target) else (sub,)
    return [dict(channel_uuid=row.channel_uuid, shot_uuid=row.shot_uuid, number=row.shot_number, name=row.shot_name)
            for row in rows if row.enabled and row.channel_uuid and row.shot_uuid]


def _relations(engine: Any, node: Any, nodes: dict, parents: dict) -> list[dict]:
    from _hmb_deletion_guard import _remote_pairs, _remote_catalog, _remote_document
    from _hmb_shot_routing import _subscription_for
    flow = parents[node.name]
    scope = {name: value for name, value in nodes.items() if parents[name] == flow}
    authorities = {}
    for value in scope.values():
        sub = _subscription_for(value)
        if sub is not None and sub.kind == "image_asset" and sub.enabled:
            catalog = _remote_catalog(sub, _remote_document(value, "HMB_IMAGE_ASSET_STATE"))
            authorities.setdefault(sub.channel_uuid, []).append((value, catalog))
    result = [dict(kind="wire", **row) for row in _wire_rows(engine, node)]
    for source, target in sorted(_remote_pairs(scope, parents)):
        if node.name in (source, target):
            result.append(dict(kind="remote", source_node_name=source, target_node_name=target,
                               source_parameter_name="", target_parameter_name="",
                               shots=_shots(nodes[source], nodes[target])))
    for row in result:
        row["peer_name"] = row["target_node_name"] if row["source_node_name"] == node.name else row["source_node_name"]
        row.setdefault("shots", _shots(nodes.get(row["source_node_name"]), nodes.get(row["target_node_name"])))
        channels = {shot.get("channel_uuid") for shot in row["shots"]}
        if len(channels) == 1:
            candidates = authorities.get(next(iter(channels)), [])
            if len(candidates) == 1:
                publisher, catalog = candidates[0]
                row["authority"] = dict(node_name=publisher.name, node_id=_id(publisher),
                                        publisher_instance_uuid=catalog.get("publisher_instance_uuid", ""))
        source, target = nodes.get(row["source_node_name"]), nodes.get(row["target_node_name"])
        if _kind(source) == "seedance" and _kind(target) == "color_lut":
            from _hmb_deletion_guard import _remote_completed_source
            origin = _remote_completed_source(source)
            if origin:
                row["origin"] = {key: origin[key] for key in ("channel_uuid", "shot_uuid", "source_node_instance_id",
                    "task_id", "generation_id", "result_revision", "path")}
        if _kind(source) == "image_asset" and _metadata(target).get("node_type") == "HMBImageBash":
            from _hmb_deletion_guard import _remote_document
            context = _remote_document(target, "image_bash_context")
            if context.get("workspace_id"):
                row["workspace_id"] = context["workspace_id"]
    return result


def _endpoint(nodes: dict, parents: dict, identity: str, flow: str) -> Any:
    matches = [node for name, node in nodes.items() if _id(node) == identity]
    if len(matches) != 1 or parents[matches[0].name] != flow or bool(getattr(matches[0], "_hmb_node_deleted", False)):
        raise ValueError("원본 연결 상대가 없거나 복제·다른 flow로 변경되었습니다. 기존 결과는 유지됩니다.")
    return matches[0]


def _record_key(row: dict) -> tuple:
    return tuple(row.get(key, "") for key in ("owner_id", "kind", "source_id", "target_id",
                 "source_parameter_name", "target_parameter_name"))


def _missing_records(node: Any, nodes: dict, parents: dict, flow: str) -> tuple[list[dict], str]:
    records = list(_fences(node)) + list(_state(node).get("recipe", {}).get("relations", []))
    unique = {_record_key(row): row for row in records if isinstance(row, dict)}
    missing, invalid = [], ""
    for row in unique.values():
        absent = False
        for identity in {row.get("owner_id"), row.get("source_id"), row.get("target_id")}:
            if not identity:
                invalid = "연결 기록의 원본 식별자를 확인하지 못했습니다."
                break
            matches = [value for value in nodes.values() if _id(value) == identity]
            if len(matches) > 1 or matches and parents[matches[0].name] != flow:
                invalid = "복제된 식별자 또는 다른 flow의 상대는 삭제된 연결로 정리할 수 없습니다."
                break
            absent |= not matches
        else:
            if absent:
                missing.append(row)
    return missing, invalid


def _restore_metadata(engine: Any, node: Any, old: dict) -> None:
    # Native metadata is merge-only. Broadcast explicit invalid values first,
    # so a stale editor cannot re-save a failed transaction's new fence keys.
    removed = set(_metadata(node)) - set(old)
    neutral = {IDENTITY: "", STATE: {}, FENCES: []}
    _persist(engine, node, {**old, **{key: deepcopy(neutral.get(key)) for key in removed}})


def _forget_missing(engine: Any, node: Any) -> dict:
    nodes, parents = _inventory(engine)
    context = _context(engine)
    missing, invalid = _missing_records(node, nodes, parents, context[1])
    if invalid or not missing:
        raise ValueError(invalid or "삭제된 상대의 연결 기록이 없습니다. 살아 있는 원본 기록은 정리하지 않습니다.")
    keys = {_record_key(row) for row in missing}
    affected = {name: value for name, value in nodes.items() if parents[name] == context[1] and (
        value is node or any(_record_key(row) in keys for row in _fences(value))
        or any(_record_key(row) in keys for row in _state(value).get("recipe", {}).get("relations", [])))}
    if any(_busy(value) for value in affected.values()):
        raise ValueError("연결된 툴의 실행을 마치고 편집 잠금을 해제하세요.")
    old_metadata = {name: deepcopy(value.metadata) for name, value in affected.items()}
    def verify():
        if _context(engine) != context or any(engine.node_manager.get_node_by_name(name) is not value for name, value in affected.items()):
            raise ValueError("연결 기록 정리 중 현재 워크플로 또는 노드가 바뀌었습니다.")
    try:
        with _hold_callbacks(list(affected.values()), engine):
            for value in affected.values():
                verify()
                metadata = {FENCES: [row for row in _fences(value) if _record_key(row) not in keys]}
                state = _state(value)
                if state.get("detached") is True:
                    recipe = deepcopy(state.get("recipe", {}))
                    recipe["relations"] = [row for row in recipe.get("relations", []) if _record_key(row) not in keys]
                    metadata[STATE] = ({**state, "recipe": recipe} if recipe["relations"] else {"version": 1, "detached": False})
                _persist(engine, value, metadata)
                verify()
    except Exception:
        verify()
        with _hold_callbacks(list(affected.values()), engine):
            for name, value in affected.items():
                _restore_metadata(engine, value, old_metadata[name])
        raise
    # Deliberately no reconcile, source hydration, file access or execution.
    return describe(engine, node.name)


def _held_membership_is_live(node: Any, expected: set, row: dict) -> bool:
    """Validate held intent against the current exact publisher, not saved UI."""
    if not (is_detached(node) or target_has_suspended_role(node)) or not expected:
        return False
    if getattr(node, "_hmb_manual_rebind", {}).get("required"):
        return False
    from _hmb_shot_routing import _same_flow_nodes, _subscription_for, _is_shot_manager
    from _hmb_deletion_guard import _remote_catalog, _remote_document
    if not _is_shot_manager(node):
        return False
    flow, nodes = _same_flow_nodes(node)
    if not flow or len({channel for channel, _shot in expected}) != 1:
        return False
    channel = next(iter(expected))[0]
    sources = [value for value in nodes if (sub := _subscription_for(value)) is not None
               and sub.enabled and sub.kind == "image_asset" and sub.channel_uuid == channel]
    if len(sources) != 1:
        return False
    source = sources[0]
    catalog = _remote_catalog(_subscription_for(source), _remote_document(source, "HMB_IMAGE_ASSET_STATE"))
    proof = row.get("authority", {})
    if (not proof.get("node_id") or _id(source) != proof["node_id"]
            or proof.get("publisher_instance_uuid") != catalog.get("publisher_instance_uuid")):
        return False
    actual = {(channel, value.get("shot_uuid")) for value in catalog.get("shots", []) if isinstance(value, dict)}
    return expected <= actual


def _validate_shots(row: dict, source: Any, target: Any) -> None:
    if row.get("origin"):
        from _hmb_deletion_guard import _remote_completed_source
        current = _remote_completed_source(source)
        if any(current.get(key) != value for key, value in row["origin"].items()):
            raise ValueError("원본 완료 Task 또는 결과 origin이 변경되었습니다.")
    if row.get("workspace_id"):
        from _hmb_deletion_guard import _remote_document
        state = _remote_document(source, "HMB_IMAGE_ASSET_STATE")
        workspace = state.get("image_bash_workspace", {})
        context = _remote_document(target, "image_bash_context")
        if workspace.get("workspace_id") != row["workspace_id"] or context.get("workspace_id") != row["workspace_id"]:
            raise ValueError("원본 Image Bash 작업 공간이 변경되었습니다.")
    if row.get("kind") != "remote":
        # A detached shot-scoped wire may retain its endpoints after the
        # publisher removes the Shot. The endpoints alone cannot restore it.
        authority = row.get("authority") or {}
        if row.get("shots") and authority.get("node_id"):
            from _hmb_deletion_guard import _remote_catalog, _remote_document
            from _hmb_shot_routing import _same_flow_nodes, _subscription_for
            _, peers = _same_flow_nodes(source)
            publishers = [node for node in peers if _id(node) == authority["node_id"]]
            if len(publishers) != 1:
                raise ValueError("원래 샷 목록을 확인할 수 없습니다.")
            publisher = publishers[0]
            subscription = _subscription_for(publisher)
            if subscription is None or not subscription.enabled or subscription.kind != "image_asset":
                raise ValueError("원래 샷 목록을 확인할 수 없습니다.")
            catalog = _remote_catalog(subscription, _remote_document(publisher, "HMB_IMAGE_ASSET_STATE"))
            actual = {(subscription.channel_uuid, shot.get("shot_uuid")) for shot in catalog.get("shots", [])}
            expected = {(shot.get("channel_uuid"), shot.get("shot_uuid")) for shot in row["shots"]}
            if catalog.get("publisher_instance_uuid") != authority.get("publisher_instance_uuid") or not expected <= actual:
                raise ValueError("원본 목록에서 샷이 삭제·변경되어 다시 연결할 수 없습니다.")
        return
    from _hmb_shot_routing import _subscription_for, _manager_shot_subscriptions, _is_shot_manager
    from _hmb_deletion_guard import _remote_catalog, _remote_document
    expected = {(shot.get("channel_uuid"), shot.get("shot_uuid")) for shot in row.get("shots", [])
                if isinstance(shot, dict) and shot.get("channel_uuid") and shot.get("shot_uuid")}
    if not expected:
        return
    declared = getattr(target, "_hmb_connection_dependency_shots", None)
    if callable(declared):
        actual = {(item["channel_uuid"], item["shot_uuid"]) for item in declared(source, include_suspended=True)}
        if not expected <= actual:
            raise ValueError("원래 분석 샷 또는 Prompt 연결이 변경되었습니다.")
        return
    for node in (source, target):
        sub = _subscription_for(node)
        if sub is None or not sub.enabled:
            # Completed Generator -> LUT follows the accepted result origin,
            # independently of that Generator's current Only/page selector.
            if node is source and row.get("target_kind") == "color_lut" and row.get("source_kind") == "seedance":
                continue
            if _held_membership_is_live(node, expected, row):
                continue
            raise ValueError("원래 샷 바인딩이 해제되거나 변경되었습니다.")
        if sub.kind in {"image_asset", "video_picker"}:
            parameter = "HMB_IMAGE_ASSET_STATE" if sub.kind == "image_asset" else "HMB_PICKER_STATE"
            document = _remote_document(node, parameter)
            catalog = _remote_catalog(sub, document)
            declared = catalog.get("shots")
            if sub.kind == "video_picker" and not document.get("channel_uuid"):
                declared = [{"shot_uuid": item.get("workspace_uuid")} for item in document.get("picker_shots", [])]
            if isinstance(declared, list):
                actual = {(sub.channel_uuid, item.get("shot_uuid")) for item in declared if isinstance(item, dict)}
                if not expected <= actual:
                    raise ValueError("원본 목록에서 샷이 삭제·변경되어 다시 연결할 수 없습니다.")
        else:
            declared = _manager_shot_subscriptions(node, sub.kind) if _is_shot_manager(node) else (sub,)
            actual = {(item.channel_uuid, item.shot_uuid) for item in declared if item.enabled}
            if not expected <= actual:
                if _held_membership_is_live(node, expected, row):
                    continue
                raise ValueError("원래 샷 UUID가 현재 바인딩과 다릅니다.")


def _recovery_mode(node: Any) -> str:
    if is_detached(node) or getattr(node, "_hmb_explicit_only", False):
        return "only"
    if target_has_suspended_role(node) or getattr(node, "_hmb_manual_rebind", {}).get("required"):
        return "held"
    routing_mode = getattr(node, "_hmb_seedance_routing_mode", None)
    if callable(routing_mode):
        return routing_mode()
    from _hmb_shot_routing import SINGLETON_KINDS, _is_shot_manager, _subscription_for
    sub = _subscription_for(node)
    if sub is None:
        return "retained"
    if sub.enabled or _is_shot_manager(node) or sub.kind in SINGLETON_KINDS:
        return "shot"
    return "only"


def describe(engine: Any, node_name: str, *, _recover_live: bool = False) -> dict:
    nodes, parents = _inventory(engine)
    context = _context(engine)
    node = nodes.get(node_name)
    if node is None or _metadata(node).get("library") != LIBRARY or parents[node_name] != context[1]:
        raise ValueError("현재 flow에 등록된 HMB 툴을 선택하세요.")
    state = _state(node)
    detached = is_detached(node)
    rows = deepcopy(state.get("recipe", {}).get("relations", [])) if detached else _relations(engine, node, nodes, parents)
    if not isinstance(rows, list):
        raise ValueError("보존된 연결 복구 정보가 올바르지 않습니다.")
    reason = ""
    missing, missing_reason = _missing_records(node, nodes, parents, context[1])
    if _recover_live and rows and missing and not missing_reason and not detached:
        # Old workflows can retain outbound fences owned by deleted consumers.
        # They are not live input leases. Refresh the actual graph only, never
        # pass the saved names to a callback or erase the deletion records.
        source_id = _id(node)
        present = {_id(peer) for peer in nodes.values()}
        if source_id and all(
            row.get("source_id") == source_id and row.get("target_id") == row.get("owner_id")
            and row.get("target_id") not in present for row in missing
        ):
            missing = []
    displayed = {_record_key(row) for row in rows}
    for row in missing:
        if _record_key(row) not in displayed:
            row = deepcopy(row)
            row["peer_name"] = row["target_node_name"] if row["source_node_name"] == node.name else row["source_node_name"]
            row.setdefault("shots", [])
            rows.append(row)
    if detached:
        for row in rows:
            try:
                source = _endpoint(nodes, parents, row["source_id"], context[1])
                target = _endpoint(nodes, parents, row["target_id"], context[1])
                row.update(source_node_name=source.name, target_node_name=target.name,
                           peer_name=target.name if source is node else source.name)
            except (KeyError, ValueError) as exc:
                reason = str(exc)
                break
    peers = {node_name}
    for row in rows:
        peers.update((row.get("source_node_name"), row.get("target_node_name")))
    if not reason and any(name not in nodes or parents[name] != context[1] for name in peers):
        reason = "연결 상대가 없거나 다른 flow에 있습니다."
    elif not reason and (busy_names := sorted(name for name in peers if _busy(nodes[name]))):
        reason = "연결된 툴의 실행을 마치고 편집 잠금을 해제하세요. (" + ", ".join(busy_names) + ")"
    elif not reason and any(_id(nodes[name]) and sum(_id(value) == _id(nodes[name]) for value in nodes.values()) != 1 for name in peers):
        reason = "복제된 노드 식별자가 있습니다. 원본 연결을 확인하세요."
    if detached and not reason:
        try:
            recipe = state.get("recipe", {})
            if recipe.get("flow_name") != context[1]:
                raise ValueError("원래 flow에서 다시 연결하세요.")
            for row in rows:
                source = _endpoint(nodes, parents, row["source_id"], context[1])
                target = _endpoint(nodes, parents, row["target_id"], context[1])
                if any(value is not node and is_detached(value) for value in (source, target)):
                    raise ValueError("연결 상대가 별도로 해제되어 있습니다. 상대의 연결 상태를 먼저 복구하세요.")
                _validate_shots(row, source, target)
        except (KeyError, ValueError) as exc:
            reason = str(exc)
    token = hashlib.sha256(json.dumps({
        "context": context, "node": (node.name, id(node), _id(node)), "state": state,
        "mode": _recovery_mode(node),
        "relations": rows, "peers": [(name, id(nodes.get(name)), _id(nodes[name]) if name in nodes else "")
                                          for name in sorted(name for name in peers if isinstance(name, str))],
    }, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()
    affected_missing = {name: value for name, value in nodes.items() if any(_id(value) in
        {row.get("owner_id"), row.get("source_id"), row.get("target_id")} for row in missing)}
    forget_reason = missing_reason or ("연결된 툴의 실행을 마치고 편집 잠금을 해제하세요."
        if _busy(node) or any(_busy(value) for value in affected_missing.values()) else "")
    return dict(node_name=node.name, detached=detached, state_token=token,
                can_disconnect=bool(rows) and not detached and not reason,
                can_reconnect=bool(rows) and detached and not reason,
                can_refresh=bool(rows) and not detached and not reason and not missing
                    and not target_has_suspended_role(node),
                can_forget_missing=bool(missing) and not forget_reason,
                missing_count=len(missing), forget_missing_reason=forget_reason or (
                    f"삭제된 상대의 연결 기록 {len(missing)}개를 정리할 수 있습니다." if missing else "삭제된 상대의 연결 기록이 없습니다."),
                connections=rows, details=reason or ("연결 해제됨 · 샷과 결과 보존" if detached
                    else "현재 연결 상태" if rows else "현재 연결된 소스가 없습니다."))


def _persist(engine: Any, node: Any, values: dict) -> None:
    from griptape_nodes.retained_mode.events.node_events import SetNodeMetadataRequest
    result = engine.handle_request(SetNodeMetadataRequest(node_name=node.name, metadata=values, broadcast_result=True))
    if not result.succeeded() or any(_metadata(node).get(key) != value for key, value in values.items()):
        raise ValueError("연결 관리 상태를 저장하지 못했습니다.")


@contextmanager
def _hold_callbacks(nodes: list[Any], engine: Any):
    # Supported native request handlers always invoke these callbacks, including
    # initial_setup=True. Hold exact instances only for this synchronous command.
    names = ("before_incoming_connection", "after_incoming_connection", "before_outgoing_connection",
             "after_outgoing_connection", "before_incoming_connection_removed", "after_incoming_connection_removed",
             "before_outgoing_connection_removed", "after_outgoing_connection_removed", "remove_parameter_value",
             "make_node_unresolved", "kill_parameter_children")
    saved = []
    sentinel = object()
    token = _INTERNAL.set(True)
    try:
        for node in nodes:
            for name in names:
                if callable(getattr(node, name, None)):
                    previous = vars(node).get(name, sentinel)
                    saved.append((node, name, previous))
                    original = getattr(node, name)
                    setattr(node, name, lambda *a, _original=original, **k: None if _INTERNAL.get() else _original(*a, **k))
        connections = engine.flow_manager.get_connections()
        previous_unresolve = vars(connections).get("unresolve_future_nodes", sentinel)
        original_unresolve = connections.unresolve_future_nodes
        connections.unresolve_future_nodes = lambda *a, **k: None if _INTERNAL.get() else original_unresolve(*a, **k)
        yield
    finally:
        if "connections" in locals():
            if previous_unresolve is sentinel:
                vars(connections).pop("unresolve_future_nodes", None)
            else:
                connections.unresolve_future_nodes = previous_unresolve
        for node, name, previous in reversed(saved):
            if previous is sentinel:
                vars(node).pop(name, None)
            else:
                setattr(node, name, previous)
        _INTERNAL.reset(token)


def _native(engine: Any, operation: str, row: dict) -> None:
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest, DeleteConnectionRequest
    values = {key: row[key] for key in ("source_node_name", "source_parameter_name", "target_node_name", "target_parameter_name")}
    request = (CreateConnectionRequest(**values, initial_setup=True,
                    is_node_group_internal=row.get("is_node_group_internal", False), broadcast_result=True)
               if operation == "create" else DeleteConnectionRequest(**values, broadcast_result=True))
    result = engine.handle_request(request)
    if not result.succeeded():
        raise ValueError(str(result.result_details))


def _refresh_retained_bindings(engine: Any, relations: list[dict], nodes: dict, verify: Any, *,
                               detached: bool = False, on_preparing: Callable[[], None] | None = None) -> bool:
    """Rehydrate approved live projections without replaying graph callbacks."""
    callbacks = {}
    shot_targets = {}
    connections = engine.flow_manager.get_connections()
    all_confirmed = True
    for row in relations:
        source, target = nodes[row["source_node_name"]], nodes[row["target_node_name"]]
        mode = getattr(target, "_hmb_seedance_routing_mode", None)
        if not detached and callable(mode) and (row.get("shots") or mode() == "waiting"):
            shot_targets[id(target)] = target
        if row.get("kind") == "remote":
            if not detached and relationship_suspended(source, target):
                all_confirmed = False
                continue
            callback = getattr(target, "_hmb_refresh_retained_analysis_binding", None)
            if callable(callback):
                callbacks[(id(target), id(source))] = (callback, (source,), {}, True)
            continue
        if detached or row.get("kind") != "wire":
            continue
        output, port = row["source_parameter_name"], row["target_parameter_name"]
        if target_has_suspended_role(target) or relationship_suspended(source, target, source_parameter=output, target_parameter=port):
            all_confirmed = False
            continue
        source_port, target_port = source.get_parameter_by_name(output), target.get_parameter_by_name(port)
        if (source_port is None or target_port is None or not any(
                edge.source_node is source and edge.source_parameter is source_port
                and edge.target_node is target and edge.target_parameter is target_port
                for edge in connections.get_incoming_connections_to_parameter(target, target_port))):
            all_confirmed = False
            continue
        if _metadata(target).get("library") != LIBRARY:
            continue
        kind = _metadata(target).get("node_type")
        method, args, kwargs, key, requires_true = "", (), {}, (id(target), port), False
        if kind == "HMBPromptLibrary" and port in {"IMAGE_ASSET_IN", "PICKER_IN", "SHOT_ASSET_IN", "SHOT_PICKER_IN", "SOUND_IN"}:
            method, kwargs, key = "_reconcile_initial_prompt_hydration", {"schedule_after": False}, id(target)
            if on_preparing is not None:
                kwargs["on_preparing"] = on_preparing
            requires_true = True
        elif kind == "HMBAgentLibrary" and (output, port) == ("PROMPT_OUT", "SHOT_PROMPT_IN"):
            method, args = "_hmb_refresh_retained_prompt_binding", (source,)
            requires_true = True
        elif kind == "HMBSeedanceGeneration" and port == "prompt":
            method, kwargs = "_hmb_refresh_managed_prompt_projection", {"source_node": source}
        elif kind == "HMBSeedanceGeneration" and port == "SHOT_SOUND_IN":
            method = "_hmb_refresh_prompt_sound_audio"
        elif kind == "HMBFinishLookLibrary" and port == "FINISH_LOOK_REMOTE_IN" and not getattr(target, "_remote_connected", False):
            # Native restore may recreate the link with the connection hooks
            # held. This hook reprojects the binding from the existing state.
            method, args = "after_incoming_connection", (source, source_port, target_port)
        elif (kind == "HMBImageBash" and (output, port) == ("IMAGE_BASH_CONTEXT_OUT", "image_bash_context")
                and row.get("workspace_id") and _metadata(source).get("node_type") == "HMBImageAssetLibrary"):
            callback = getattr(source, "_hmb_retry_image_bash_inputs", None)
            if callable(callback):
                callbacks[key] = (callback, (target, row["workspace_id"]), {}, True)
        callback = getattr(target, method, None) if method else None
        if callable(callback):
            callbacks[key] = (callback, args, kwargs, requires_true)
    for callback, args, kwargs, requires_true in callbacks.values():
        verify()
        try:
            status = callback(*args, **kwargs)
            if requires_true and status is not True and not (isinstance(status, dict) and status.get("ready") is True):
                all_confirmed = False
        except Exception:
            all_confirmed = False
    for target in shot_targets.values():
        verify()
        if target._hmb_seedance_routing_mode() != "shot":
            all_confirmed = False
    verify()
    return bool(relations) and all_confirmed


def _recover_node(engine: Any, node: Any, before: dict, nodes: dict, parents: dict, context: tuple) -> dict:
    """Recover display and eligible automatic bindings in place, without execution."""
    name = node.name
    mode = _recovery_mode(node)
    scope = {key: value for key, value in nodes.items() if parents[key] == context[1]}

    def verify():
        if (_context(engine) != context or any(engine.node_manager.get_node_by_name(key) is not value
                                               for key, value in scope.items())):
            raise ValueError("복구 중 워크플로 또는 노드가 변경되었습니다.")

    if _busy(node):
        raise ValueError("실행을 마치고 노드 잠금을 해제한 뒤 다시 시도하세요.")
    verify()
    preparing = False

    def on_preparing():
        nonlocal preparing
        preparing = True

    confirmed = mode != "held"
    details = "현재 설정과 작업을 유지하고 화면을 갱신했습니다."
    retained_removals = before["missing_count"] if mode not in ("only", "held") else 0
    _, invalid = _missing_records(node, nodes, parents, context[1]) if mode != "only" else ([], "")
    if retained_removals:
        before = describe(engine, name, _recover_live=True)
    if invalid:
        confirmed = False
        details = invalid
    elif mode == "held" or (mode != "only" and before["missing_count"]):
        confirmed = False
        details = "기존 작업과 연결 해제 상태를 유지했습니다. HMB Flow에서 원본 연결을 확인하세요."
    elif mode != "only":
        # Reconciliation may discover a source which is not in the previous
        # graph. Guard the actual same-flow participants before that pass.
        from _hmb_shot_routing import reconcile_shot_routing
        if ((before["connections"] and not before["can_refresh"])
                or (_id(node) and sum(_id(peer) == _id(node) for peer in nodes.values()) != 1)):
            raise ValueError(before["details"])
        if mode != "retained":
            if any(_busy(peer) for peer in scope.values()
                   if _metadata(peer).get("library") == LIBRARY and callable(getattr(peer, "_hmb_shot_channel_subscription", None))):
                raise ValueError("샷 연결을 사용하는 작업이 끝난 뒤 다시 시도하세요.")
            status = reconcile_shot_routing(node)
            verify()
            confirmed = status.get("ok") is True and status.get("code") == "ready"
        current = describe(engine, name, _recover_live=True)
        active = _recovery_mode(node)
        if active in {"waiting", "held", "only"}:
            confirmed = False
        elif confirmed and current["connections"]:
            confirmed = current["can_refresh"] and _refresh_retained_bindings(
                engine, current["connections"], scope, verify, on_preparing=on_preparing)
        if confirmed and _metadata(node).get("node_type") == "HMBSeedanceGeneration":
            confirmed = active == "shot"
            if confirmed:
                verify()
                node._hmb_recheck_bound_shots()
        if preparing:
            details = "현재 샷의 미디어를 확인 중입니다. 준비되면 프롬프트에 자동으로 반영합니다."
        elif not confirmed:
            details = "샷 또는 입력 연결을 확인하지 못했습니다. HMB Flow에서 원본 연결을 확인하세요."
        elif retained_removals:
            details = "현재 연결과 화면을 갱신했습니다. 삭제된 노드의 연결 기록은 유지했습니다."
        elif current["connections"]:
            details = "연결과 화면을 갱신했습니다."
    verify()
    # SDK publish_update_to_parameter also writes parameter_output_values.
    # Use the same display-only path as shot checks and edit locks.
    from _hmb_shot_routing import publish_source_widget_view
    node_type = _metadata(node).get("node_type")
    fields = _WIDGET_DISPLAYS.get(node_type, ())
    displayed = False
    # The Agent's SDK row layout, as well as its header, is dynamic. Other
    # restore hooks run workflow hydration and must not run during recovery.
    if node_type == "HMBAgentLibrary" and callable(getattr(node, "_hmb_restore_current_ui", None)):
        node._hmb_restore_current_ui()
        fields = ()
        displayed = True
    for field in fields:
        if node.get_parameter_by_name(field) is None:
            continue
        # Image Generation publishes its live busy/revision header only to
        # the output cache. The parameter itself retains the initial revision.
        if field == "HMB_IMAGE_GENERATION_UI" and field in node.parameter_output_values:
            value = node.parameter_output_values[field]
        else:
            value = node.get_parameter_value(field)
        if value is not None:
            verify()
            publish_source_widget_view(node, field, deepcopy(value))
            displayed = True
    if not displayed:
        confirmed = False
        details = "화면 정보를 확인하지 못했습니다. 기존 설정과 작업은 유지됩니다."
    verify()
    return {**describe(engine, name), "refresh_confirmed": confirmed, "details": details}


@hmb_binding_management
def manage(engine: Any, node_name: str, operation: str, expected_state_token: str) -> dict:
    if operation not in {"disconnect", "reconnect", "refresh", "recover", "forget_missing"} or not isinstance(expected_state_token, str) or not expected_state_token:
        raise ValueError("연결 관리 요청이 올바르지 않습니다.")
    with _LOCK:
        before = describe(engine, node_name)
        if before["state_token"] != expected_state_token:
            raise ValueError("연결 상태가 변경되었습니다. 다시 조회한 뒤 시도하세요.")
        if operation == "recover":
            nodes, parents = _inventory(engine)
            return _recover_node(engine, nodes[node_name], before, nodes, parents, _context(engine))
        if not before["can_" + operation]:
            raise ValueError((before.get("forget_missing_reason") if operation == "forget_missing" else before["details"])
                             or "이 연결 상태에서 실행할 수 없습니다.")
        if operation == "forget_missing":
            return _forget_missing(engine, engine.node_manager.get_node_by_name(node_name))
        nodes, parents = _inventory(engine)
        node, context = nodes[node_name], _context(engine)
        relations = deepcopy(before["connections"])
        participants = {node.name: node}
        for row in relations:
            participants.update({name: nodes[name] for name in (row["source_node_name"], row["target_node_name"])})
        original_metadata = {name: deepcopy(value.metadata) for name, value in participants.items()}
        changed = []
        def verify():
            if _context(engine) != context or any(engine.node_manager.get_node_by_name(name) is not value for name, value in participants.items()):
                raise ValueError("연결 관리 중 워크플로 또는 노드가 변경되었습니다.")
        if operation == "refresh":
            if any(_busy(value) for value in participants.values()):
                raise ValueError("연결 상대가 실행 중이거나 잠겨 있습니다.")
            mode = getattr(node, "_hmb_seedance_routing_mode", None)
            if callable(mode) and mode() == "waiting":
                node._reconcile_shared_shot_routing()
                verify()
                if mode() == "waiting":
                    return {**describe(engine, node_name), "refresh_confirmed": False,
                            "details": "샷 연결 대기 중입니다. HMB Flow에서 원본 샷 연결을 확인하세요."}
                relations = describe(engine, node_name)["connections"]
                nodes, _ = _inventory(engine)
            confirmed = _refresh_retained_bindings(engine, relations, nodes, verify)
            details = ("재 연결 완료" if confirmed
                       else "샷 연결 또는 일부 입력을 확인하지 못했습니다. 연결 상태를 확인한 뒤 다시 시도하세요.")
            return {**describe(engine, node_name), "refresh_confirmed": confirmed, "details": details}
        def persist(value, metadata):
            verify()
            _persist(engine, value, metadata)
            verify()
        def native(action, row):
            verify()
            _native(engine, action, row)
            verify()
        try:
            with _hold_callbacks(list(participants.values()), engine):
                for value in participants.values():
                    if not _id(value):
                        persist(value, {IDENTITY: str(uuid4())})
                owner_id = _id(node)
                if operation == "disconnect":
                    for row in relations:
                        source, target = nodes[row["source_node_name"]], nodes[row["target_node_name"]]
                        row.update(source_id=_id(source), target_id=_id(target),
                                   source_kind=_kind(source), target_kind=_kind(target), owner_id=owner_id)
                        authority = row.get("authority")
                        if isinstance(authority, dict) and authority.get("node_name") in participants:
                            authority["node_id"] = _id(participants[authority["node_name"]])
                    recipe = {"flow_name": context[1], "relations": relations}
                    for value in participants.values():
                        fences = list(_fences(value))
                        fences.extend(deepcopy(row) for row in relations if value.name in (row["source_node_name"], row["target_node_name"]))
                        persist(value, {FENCES: fences})
                    persist(node, {STATE: {"version": 1, "detached": True, "recipe": recipe}})
                    for row in relations:
                        if row["kind"] == "wire":
                            changed.append(row)
                            native("delete", row)
                else:
                    # Re-resolve persistent leases, never a same-name substitute.
                    for row in relations:
                        source = _endpoint(nodes, parents, row["source_id"], context[1])
                        target = _endpoint(nodes, parents, row["target_id"], context[1])
                        _validate_shots(row, source, target)
                        row.update(source_node_name=source.name, target_node_name=target.name)
                        if _busy(source) or _busy(target):
                            raise ValueError("연결 상대가 실행 중이거나 잠겨 있습니다.")
                        if any(value is not node and is_detached(value) for value in (source, target)):
                            raise ValueError("연결 상대가 별도로 해제되어 있습니다.")
                        if row["kind"] != "wire":
                            continue
                        if (source.get_parameter_by_name(row["source_parameter_name"]) is None
                                or target.get_parameter_by_name(row["target_parameter_name"]) is None):
                            raise ValueError("원래 연결 포트가 없습니다.")
                        incoming = [edge for edge in _wire_rows(engine, target)
                                    if edge["target_node_name"] == target.name and edge["target_parameter_name"] == row["target_parameter_name"]]
                        exact = lambda edge: all(edge[key] == row[key] for key in (
                            "source_node_name", "source_parameter_name", "target_node_name", "target_parameter_name"))
                        if any(not exact(edge) for edge in incoming):
                            raise ValueError("대상 입력을 다른 연결이 사용하고 있습니다. 기존 연결은 유지됩니다.")
                        existing = engine.flow_manager.get_connections().get_existing_connection_for_restricted_scenario(
                            source, source.get_parameter_by_name(row["source_parameter_name"]), is_source=True)
                        if existing is not None and (
                                existing.target_node is not target or existing.target_parameter.name != row["target_parameter_name"]):
                            raise ValueError("원본 control 출력을 다른 연결이 사용하고 있습니다.")
                    for row in relations:
                        if row["kind"] == "wire" and not any(all(edge[key] == row[key] for key in (
                                "source_node_name", "source_parameter_name", "target_node_name", "target_parameter_name"))
                                for edge in _wire_rows(engine, nodes[row["target_node_name"]])):
                            changed.append(row)
                            native("create", row)
                    for value in participants.values():
                        persist(value, {FENCES: [row for row in _fences(value) if row.get("owner_id") != owner_id]})
                    persist(node, {STATE: {"version": 1, "detached": False}})
                verify()
        except Exception:
            verify()  # Never replay old names into a replacement workflow.
            with _hold_callbacks(list(participants.values()), engine):
                errors = []
                for row in reversed(changed):
                    try:
                        exists = any(all(edge[key] == row[key] for key in (
                            "source_node_name", "source_parameter_name", "target_node_name", "target_parameter_name"))
                            for edge in _wire_rows(engine, nodes[row["target_node_name"]]))
                        if (operation == "disconnect" and not exists) or (operation == "reconnect" and exists):
                            native("create" if operation == "disconnect" else "delete", row)
                    except Exception as exc:
                        errors.append(str(exc))
                for name, value in participants.items():
                    old = original_metadata[name]
                    try:
                        verify()
                        _restore_metadata(engine, value, old)
                        verify()
                    except Exception as exc:
                        errors.append(str(exc))
                if errors:
                    raise RuntimeError("연결 관리 복구를 완료하지 못했습니다. 추가 작업을 멈추고 연결 상태를 확인하세요.")
            raise
        if operation == "reconnect":
            from _hmb_shot_routing import schedule_post_hydration_reconcile
            confirmed = _refresh_retained_bindings(engine, relations, nodes, verify)
            schedule_post_hydration_reconcile(node)
            return {**describe(engine, node_name), "refresh_confirmed": confirmed,
                    "details": "재 연결 완료" if confirmed else "연결을 복구했습니다. 샷 연결과 입력을 다시 확인하세요."}
        if operation == "disconnect":
            _refresh_retained_bindings(engine, relations, nodes, verify, detached=True)
        return describe(engine, node_name)


def guard_request(engine: Any, request: Any) -> Any:
    if _INTERNAL.get() or getattr(engine, "_hmb_basic_editor", False):
        return None
    kind = type(request).__name__
    if kind == "CreateConnectionRequest":
        source_name, target_name = request.source_node_name, request.target_node_name
        context = engine.context_manager
        if context.has_current_node():
            current_name = context.get_current_node().name
            source_name, target_name = source_name or current_name, target_name or current_name
        if not source_name or not target_name:
            return None
        try:
            source = engine.node_manager.get_node_by_name(source_name)
            target = engine.node_manager.get_node_by_name(target_name)
        except (KeyError, ValueError):
            return None
        manual_detached = not request.initial_setup and (is_detached(source) or is_detached(target))
        if not manual_detached and relationship_suspended(
            source, target, source_parameter=request.source_parameter_name,
            target_parameter=request.target_parameter_name,
        ):
            from griptape_nodes.retained_mode.events.connection_events import CreateConnectionResultFailure
            return CreateConnectionResultFailure(result_details="[HMB_CONNECTION_DETACHED] 연결 관리에서 원래 연결을 다시 연결하세요. 샷과 결과는 유지됩니다.")
    elif kind == "ResolveNodeRequest":
        try:
            node = engine.node_manager.get_node_by_name(request.node_name)
        except (KeyError, ValueError):
            return None
        if not is_detached(node) and target_has_suspended_role(node):
            from griptape_nodes.retained_mode.events.execution_events import ResolveNodeResultFailure
            error = ValueError("[HMB_CONNECTION_DETACHED] 연결이 해제되어 있습니다. 연결 관리에서 다시 연결한 뒤 실행하세요.")
            return ResolveNodeResultFailure(validation_exceptions=[error], result_details=str(error))
    return None


def _leased_port_removal(engine: Any, request: Any) -> bool:
    """Protect actual detached wire endpoints and their containers, not nodes."""
    if _INTERNAL.get() or getattr(engine, "_hmb_basic_editor", False) or type(request).__name__ != "RemoveParameterFromNodeRequest":
        return False
    name = request.node_name
    if not name:
        context = engine.context_manager
        if not context.has_current_node():
            return False
        name = context.get_current_node().name
    with _LOCK:
        nodes, parents = _inventory(engine)
        node = nodes.get(name)
        if node is None or not _id(node):
            return False
        requested = request.parameter_name
        for row in _fences(node):
            if row.get("kind") != "wire":
                continue
            owner_matches = [value for value in nodes.values() if _id(value) == row.get("owner_id")]
            if len(owner_matches) != 1:
                continue
            owner = owner_matches[0]
            if (parents.get(owner.name) != parents.get(name) or not is_detached(owner)
                    or _state(owner).get("recipe", {}).get("flow_name") != parents.get(name)
                    or not any(_record_key(item) == _record_key(row)
                               for item in _state(owner).get("recipe", {}).get("relations", []))):
                continue
            try:
                _endpoint(nodes, parents, row.get("source_id", ""), parents[name])
                _endpoint(nodes, parents, row.get("target_id", ""), parents[name])
            except ValueError:
                # An orphaned record cannot reserve a surviving node's ports.
                continue
            for side in ("source", "target"):
                if row.get(side + "_id") != _id(node):
                    continue
                port_name = row.get(side + "_parameter_name")
                port = node.get_parameter_by_name(port_name) if port_name else None
                seen = set()
                while port is not None and port.name not in seen:
                    seen.add(port.name)
                    if port.name == requested:
                        return True
                    parent = getattr(port, "parent_container_name", None)
                    port = node.get_parameter_by_name(parent) if parent else None
        return False


def install_request_handlers(engine: Any, registration: Any) -> Any:
    from dataclasses import dataclass, field
    from griptape_nodes.retained_mode.events.base_events import RequestPayload, ResultPayloadSuccess, ResultPayloadFailure
    from griptape_nodes.retained_mode.events.payload_registry import PayloadRegistry
    from griptape_nodes.retained_mode.request_handlers import handles
    previous = _HANDLERS.get(engine)
    if previous is not None:
        previous.owner_ref = weakref.ref(registration)
        engine.event_manager.add_pre_dispatch_hook(previous.protect_detached_ports)
        return previous
    if "HMBGetNodeConnectionsRequest" not in globals():
        @PayloadRegistry.register
        @dataclass
        class HMBGetNodeConnectionsRequest(RequestPayload):
            node_name: str = ""

        @PayloadRegistry.register
        @dataclass
        class HMBManageNodeConnectionsRequest(RequestPayload):
            node_name: str = ""
            operation: str = ""
            expected_state_token: str = ""

        @PayloadRegistry.register
        @dataclass
        class HMBNodeConnectionsResultSuccess(ResultPayloadSuccess):
            node_name: str = ""
            detached: bool = False
            state_token: str = ""
            can_disconnect: bool = False
            can_reconnect: bool = False
            can_refresh: bool = False
            refresh_confirmed: bool | None = None
            can_forget_missing: bool = False
            missing_count: int = 0
            forget_missing_reason: str = ""
            connections: list[dict] = field(default_factory=list)
            details: str = ""

        @PayloadRegistry.register
        @dataclass
        class HMBNodeConnectionsResultFailure(ResultPayloadFailure):
            pass
        for cls in (HMBGetNodeConnectionsRequest, HMBManageNodeConnectionsRequest,
                    HMBNodeConnectionsResultSuccess, HMBNodeConnectionsResultFailure):
            globals()[cls.__name__] = cls

    class Handlers:
        def __init__(self, owner_ref, engine_ref):
            self.owner_ref, self.engine_ref = owner_ref, engine_ref

        def protect_detached_ports(self, request, context):
            owner, current = self.owner_ref(), self.engine_ref()
            if (type(request).__name__ != "RemoveParameterFromNodeRequest"
                    or owner is None or not owner.active or current is None):
                return None
            with request_workflow_scope(current, request, context):
                if _leased_port_removal(current, request):
                    from griptape_nodes.retained_mode.events.parameter_events import RemoveParameterFromNodeResultFailure
                    return RemoveParameterFromNodeResultFailure(result_details=(
                        "[HMB_CONNECTION_PORT_RETAINED] 다시 연결할 원본 포트입니다. "
                        "연결을 복구하거나 연결 기록을 정리한 뒤 제거하세요."))
            return None

        def reply(self, request, mutation=False):
            owner, current = self.owner_ref(), self.engine_ref()
            try:
                if owner is None or not owner.active or current is None:
                    raise ValueError("HMB 라이브러리를 새로고침한 뒤 다시 시도하세요.")
                if not isinstance(request.node_name, str) or not request.node_name or len(request.node_name) > 512:
                    raise ValueError("HMB 툴 이름이 올바르지 않습니다.")
                value = (manage(current, request.node_name, request.operation, request.expected_state_token)
                         if mutation else describe(current, request.node_name))
                return globals()["HMBNodeConnectionsResultSuccess"](**value, result_details="HMB local connection management completed.")
            except Exception as exc:
                return globals()["HMBNodeConnectionsResultFailure"](result_details=str(exc))

        @handles(globals()["HMBGetNodeConnectionsRequest"])
        def get(self, request, workflow=None):
            return self.reply(request)

        @handles(globals()["HMBManageNodeConnectionsRequest"])
        def change(self, request, workflow=None):
            return self.reply(request, True)

    if callable(getattr(engine, "current_workflow_or_none", None)):
        import inspect

        for callback in (Handlers.get, Handlers.change):
            signature = inspect.signature(callback)
            callback.__signature__ = signature.replace(parameters=[
                parameter.replace(default=inspect.Parameter.empty)
                if parameter.name == "workflow" else parameter
                for parameter in signature.parameters.values()
            ])

    handler = Handlers(weakref.ref(registration), weakref.ref(engine))
    engine.event_manager.add_pre_dispatch_hook(handler.protect_detached_ports)
    engine.event_manager.register_request_handlers(handler)
    _HANDLERS[engine] = handler
    return handler
