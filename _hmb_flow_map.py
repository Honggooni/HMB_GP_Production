"""Read the active retained graph for the user-opened HMB connection map."""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from uuid import uuid4
from weakref import ref

from _hmb_shot_routing import _manager_shot_subscriptions, _subscription_for, shot_edit_locks


_KINDS = {
    "HMBImageAssetLibrary": "image", "HMBVideoPickerLibrary": "picker", "HMBSoundLibrary": "sound",
    "HMBPromptLibrary": "prompt", "HMBAgentLibrary": "agent", "HMBSeedanceGeneration": "generator",
    "HMBImageBash": "bash", "HMBFinishLookLibrary": "finish", "HMBColorLUTLibrary": "lut",
    "HMBImageGeneration": "igen",
}
_MANAGERS = {"prompt": "prompt", "agent": "agent", "finish": "finish_look"}
_CHANNEL_WIDE = {"image", "picker", "sound"}
_SHOT_PORTS = {("SHOT_ASSET_OUT", "SHOT_ASSET_IN"), ("SHOT_PICKER_OUT", "SHOT_PICKER_IN"),
               ("SHOT_SOUND_OUT", "SHOT_SOUND_IN"), ("SHOT_FINISH_LOOK_OUT", "SHOT_FINISH_LOOK_IN")}
_MEDIA_PORTS = {
    "SHOT_ASSET_IN": ("image", "SHOT_ASSET_OUT", "reference_images"),
    "SHOT_PICKER_IN": ("picker", "SHOT_PICKER_OUT", "video_references"),
    "SHOT_SOUND_IN": ("sound", "SHOT_SOUND_OUT", "reference_audio"),
}


def _kind(node):
    name = type(node).__name__
    if name == "HMBAnalysisAgent":
        return "pre" if getattr(node, "_role", None) == "before" else "post"
    return _KINDS.get(name)


def _confirmed(source, target, channel, shot):
    scope = (channel, shot)
    link = getattr(source, "_hmb_shot_receiver_links", {}).get(id(target))
    if not link or not link.active or link.receiver() is not target:
        return False
    key = link.receipts.get(scope)
    return bool(key and getattr(source, "_hmb_source_checks", {}).get(scope) == key)


def _media_key(source, kind, channel, shot):
    """Use only already published shot state. This code must never resolve a media file."""
    if kind == "image":
        snapshot = getattr(source, "_hmb_shot_routing_cache", None) or {}
        if snapshot.get("channel_uuid") != channel:
            return None
        row = next((r for r in snapshot.get("shots", ()) if r.get("shot_uuid") == shot), {})
        order = row.get("selected_source_uids") or ()
        media = snapshot.get("media_by_source_uid") or {}
        if not order or not all(media.get(uid) for uid in order):
            return None
        return source._hmb_render_shot_media_digest(
            source.parameter_output_values.get("SHOT_ASSET_OUT"), channel_uuid=channel, shot_uuid=shot) or None
    if kind == "picker":
        state = getattr(source, "_hmb_latest_widget_state", None) or {}
        catalog = source.parameter_output_values.get("SHOT_PICKER_OUT") or {}
        if not isinstance(catalog, dict) or catalog.get("channel_uuid") != channel or not catalog.get("generation"):
            return None
        if getattr(source, "_hmb_shot_readiness_waiting", False) and not source._has_verified_shot_media(
            getattr(source, "_hmb_verified_media", None) or (), state, channel, shot
        ):
            return None
        key = source._hmb_source_shot_key(state, channel, shot)
        return key if key and key[1] else None
    state = getattr(source, "_state_sound", None) or {}
    pending_scope = getattr(source, "_sound_pending_scope", None)
    pending = pending_scope in (None, (channel, shot)) and (
        getattr(source, "_sound_preparing", False) or getattr(source, "_sound_preparation_error", ""))
    if (pending or state.get("channel_uuid") != channel) or not any(
        t.get("enabled") and t.get("path") and t.get("purpose") in {"reference", "both"}
        and (t.get("channel_uuid"), t.get("shot_uuid")) == (channel, shot) for t in state.get("tracks", ())
    ):
        return None
    return source._hmb_source_shot_key(state, channel, shot)


def _publication(source, kind, port):
    attr = {"image":"_hmb_shot_routing_cache", "picker":"_hmb_latest_widget_state", "sound":"_state_sound"}[kind]
    state = getattr(source, attr, None) or {}
    published = source.parameter_output_values.get(port)
    return (id(state), state.get("revision"), state.get("generation"), id(published),
            published.get("generation") if isinstance(published, dict) else None,
            bool(getattr(source, "_hmb_shot_readiness_waiting", False)),
            bool(getattr(source, "_sound_preparing", False) or getattr(source, "_sound_preparation_error", "")),
            getattr(source, "_sound_pending_scope", None))


def record_generator_media_read(target, identity, direct, effective):
    """Record positive reads of these physical sources during the actual Generator input check."""
    previous = getattr(target, "_hmb_flow_media_reads", None)
    _record_generator_media_read(target, identity, direct, effective)
    try:
        if (previous or {}) == target._hmb_flow_media_reads:
            return
        workflow = getattr(target, "workflow", None)
        if workflow is not None and not getattr(workflow, "closed", False):
            observer = getattr(workflow, "_hmb_flow_observer", None)
            if observer is not None:
                observer.changed_node(target)
    except Exception:
        # A closing viewer or stale SDK object cannot fail Generator preflight.
        logging.getLogger(__name__).debug("Could not notify the optional HMB Flow viewer", exc_info=True)


def _record_generator_media_read(target, identity, direct, effective):
    channel, shot = identity.get("channel_uuid"), identity.get("shot_uuid")
    records = {}
    target._hmb_flow_media_reads = records
    if not channel or not shot or not direct:
        return
    try:
        connections = target.workflow.flows.connections
        current = _subscription_for(target)
        if not current or not current.enabled or (current.channel_uuid, current.shot_uuid) != (channel, shot):
            return
        for inp, (owner, originals) in direct.items():
            kind, out, field = _MEDIA_PORTS[inp]
            active = effective.get(field) or ()
            if field == "reference_images" and not active:
                active = (effective.get("first_frame"), effective.get("last_frame"))
            if not any(isinstance(value, str) and value and value in active for value in originals):
                continue
            edge_ids = connections.incoming_index.get(target.name, {}).get(inp, ())
            if len(edge_ids) != 1:
                continue
            edge = connections.connections[edge_ids[0]]
            source = edge.source_node
            if (edge.target_node is not target or edge.source_parameter.name != out or _kind(source) != kind
                    or source is not owner):
                continue
            key = _media_key(source, kind, channel, shot)
            if key is not None:
                records[inp] = (ref(edge), channel, shot, key, _publication(source, kind, out))
    except (AttributeError, TypeError, KeyError, ValueError, RuntimeError):
        # The graph may close/rebind during inspection. Observation cannot interrupt generation.
        records.clear()


def _media_received(edge, kind, channel, shot):
    target, source = edge.target_node, edge.source_node
    inp, out = edge.target_parameter.name, edge.source_parameter.name
    records = getattr(target, "_hmb_flow_media_reads", {})
    receipt = records.get(inp)
    if not receipt or receipt[0]() is not edge or receipt[1:3] != (channel, shot):
        return False
    publication = _publication(source, kind, out)
    if publication != receipt[4]:
        if _media_key(source, kind, channel, shot) != receipt[3]:
            records.pop(inp, None)
            return False
        # Sibling Shot publication. Retain the confirmed row without rescanning on later polls.
        records[inp] = (*receipt[:4], publication)
    return True


def _physical_edges(flow, nodes):
    if not nodes:
        return
    connections = nodes[0].workflow.flows.connections
    for node in nodes:
        for connection_ids in connections.outgoing_index.get(node.name, {}).values():
            for connection_id in connection_ids:
                edge = connections.connections.get(connection_id)
                if (edge is not None and edge.source_node is node
                        and flow.nodes.get(edge.target_node.name) is edge.target_node):
                    yield edge


def _memberships(node, kind):
    parts = _manager_shot_subscriptions(node, _MANAGERS[kind]) if kind in _MANAGERS else ()
    if not parts and kind not in {"pre", "post", "bash", "igen"}:
        part = _subscription_for(node)
        parts = (part,) if part and part.enabled else ()
    return parts


def node_view_key(node, flow, shots):
    """Only the current node's contribution to the diagram, excluding editor/media payloads."""
    from _hmb_connection_management import FENCES, STATE

    kind = _kind(node)
    if not kind:
        return None
    memberships = tuple((part.channel_uuid, part.shot_uuid if kind not in _CHANNEL_WIDE else "")
                        for part in _memberships(node, kind) if part.enabled)
    roster = ()
    if kind == "image":
        catalog = getattr(node, "_hmb_shot_routing_cache", None) or {}
        roster = (catalog.get("channel_uuid"), tuple((s.get("shot_uuid"), s.get("name")) for s in catalog.get("shots", ())))
    elif kind == "picker":
        state = getattr(node, "_hmb_latest_widget_state", None) or {}
        if not state.get("channel_uuid"):
            roster = tuple((s.get("workspace_uuid"), s.get("number"), s.get("name")) for s in state.get("picker_shots", ()))
    links = getattr(node, "_hmb_shot_receiver_links", {})
    receipts = tuple((identifier, tuple(scope for scope in shots if link.receipts.get(scope)
                     and link.receipts[scope] == getattr(node, "_hmb_source_checks", {}).get(scope)))
                     for identifier, link in tuple(links.items()) if link.active)
    supplies = ()
    if kind in _CHANNEL_WIDE:
        supplies = tuple((id(edge), _media_received(edge, kind, channel, shot))
                         for edge in _physical_edges(flow, [node])
                         if (edge.target_parameter.name in _MEDIA_PORTS and _kind(edge.target_node) == "generator")
                         for channel, shot in shots)
    analysis = ()
    if kind in {"pre", "post"}:
        with node._lock:
            analysis = tuple((slot.get("origin"), slot.get("kind"), bool(slot.get("result") or slot.get("analysis_pending")),
                              bool(slot.get("send_agent")), bool(slot.get("results_only"))) for channel, shot in shots
                             for slot in [node._slots.get(channel + "\x1f" + shot) or {}])
    media = tuple(getattr(node, "_hmb_flow_media_reads", {}).items())
    metadata = getattr(node, "metadata", {}) or {}
    return (kind, memberships, roster, receipts, supplies, analysis, media, getattr(node, "_hmb_render_edit_lock", None),
            repr(metadata.get(STATE)), repr(metadata.get(FENCES)))


def _analysis_bindings(nodes, wires, selected, channel, uid):
    """Project only a retained same-shot analyzer binding, never a proposed route."""
    if not any(_kind(n) in {"pre", "post"} for n in nodes):
        return []
    from _hmb_analysis_delivery import active_analysis_routes

    prompts = [n for n in nodes if id(n) in selected and _kind(n) == "prompt"]
    if len(prompts) != 1:
        return []
    prompt = prompts[0]
    bindings = []
    for role, analyzer in active_analysis_routes(prompt, channel, uid).items():
        if not any(n is analyzer for n in nodes):
            continue
        with analyzer._lock:
            slot = analyzer._slots.get(channel + "\x1f" + uid) or {}
            origin, media_kind = slot.get("origin"), slot.get("kind")
        selected.add(id(analyzer))
        if role == "before":
            bindings.append((analyzer, prompt))
            expected = {"video": "picker", "image": "image", "audio": "sound"}.get(media_kind)
            sources = {id(src):src for src, _, dst, _ in wires if dst is prompt
                       and id(src) in selected and _kind(src) == expected}
            if origin == "prompt" and len(sources) == 1:
                bindings.append((next(iter(sources.values())), analyzer))
        else:
            if origin == "prompt":
                bindings.append((prompt, analyzer))
            for src, out, dst, inp in wires:
                if (src is prompt and out == "PROMPT_OUT" and inp == "SHOT_PROMPT_IN"
                        and id(dst) in selected and _kind(dst) == "agent"):
                    bindings.append((analyzer, dst))
    return bindings


def flow_map_response(flow, session, request):
    from _hmb_shot_basket import BasketError

    result = {"ok": True, "flow_name": flow.name if flow else ""}
    if request.get("include_html") is True:
        source = Path(__file__).parent / "resources/editor/hmb-flow-map.html"
        try:
            result["html"] = source.read_text(encoding="utf-8")
        except OSError:
            raise BasketError("설치된 HMB Flow 화면 파일을 읽을 수 없습니다.") from None
    graph = {"shots": [], "instances": [], "slots": [], "edges": [], "sharedEdges": []}
    nodes = [n for n in (flow.nodes.values() if flow else ())
             if _kind(n) and not getattr(n, "_hmb_node_deleted", False)]
    identity = session.flow_map_ids
    for key, (owner, _) in tuple(identity.items()):
        if owner() is None:
            del identity[key]
    ids = {}
    rosters = {}
    for node in nodes:
        key = id(node)
        if key not in identity or identity[key][0]() is not node:
            identity[key] = (ref(node), uuid4().hex)
        identifier = ids[key] = identity[key][1]
        kind = _kind(node)
        graph["instances"].append({"id": identifier, "kind": kind, "label": node.name})
        if kind == "image":
            catalog = getattr(node, "_hmb_shot_routing_cache", None)
            if not isinstance(catalog, dict):
                catalog = node._hmb_shot_routing_catalog()
            channel = catalog.get("channel_uuid")
            if channel and catalog.get("shots"):
                if channel in rosters:
                    raise BasketError("같은 샷 채널의 ImageAsset이 여러 개입니다. 연결을 확인하세요.")
                rosters[channel] = catalog["shots"]
    if not rosters:
        for node in nodes:
            if _kind(node) == "picker":
                catalog = node._hmb_standalone_shot_routing_catalog() or {}
                if catalog.get("channel_uuid") and catalog.get("shots"):
                    rosters[catalog["channel_uuid"]] = catalog["shots"]
    locked = {(r["channel_uuid"], r["shot_uuid"]) for r in shot_edit_locks(nodes[0])} if nodes else set()
    channels = {}
    for channel, rows in rosters.items():
        for row in rows:
            uid = row.get("shot_uuid")
            if not uid or uid in channels or len(channels) >= 5:
                raise BasketError("이 플로우의 샷 채널을 구분할 수 없습니다. ImageAsset의 샷 바인딩을 확인하세요.")
            channels[uid] = channel
            graph["shots"].append({"uuid": uid, "channel": channel, "label": row.get("name") or "Shot",
                                   "busy": (channel, uid) in locked})
    members = {uid: set() for uid in channels}
    for node in nodes:
        kind = _kind(node)
        parts = _memberships(node, kind)
        for uid, channel in channels.items():
            if any(p.enabled and p.channel_uuid == channel and (kind in _CHANNEL_WIDE or p.shot_uuid == uid) for p in parts):
                members[uid].add(id(node))
    physical = [edge for edge in _physical_edges(flow, nodes) if id(edge.target_node) in ids]
    connections = [(e.source_node,e.source_parameter.name,e.target_node,e.target_parameter.name) for e in physical]
    endpoints = []
    for src, out, dst, inp in connections:
        a, b = ids[id(src)], ids[id(dst)]
        endpoints.append({"id": json.dumps([a, out, b, inp], separators=(",", ":")),
                          "from": a, "to": b, "sourcePort": out, "targetPort": inp})
    scoped = set()
    for uid, channel in channels.items():
        selected = members[uid]
        logical = _analysis_bindings(nodes, connections, selected, channel, uid)
        for node in nodes:
            if id(node) in selected:
                graph["slots"].append({"shot": uid, "instance": ids[id(node)]})
        for edge, (src, out, dst, inp), route in zip(physical, connections, endpoints):
            if id(src) not in selected or id(dst) not in selected:
                continue
            scoped.add(route["id"])
            media = _MEDIA_PORTS.get(inp)
            supply = bool(media and _kind(dst) == "generator" and (_kind(src), out) == media[:2])
            graph["edges"].append({**route, "shot": uid, "mediaSupply": supply,
                "observed": _media_received(edge, media[0], channel, uid) if supply else
                    (out, inp) in _SHOT_PORTS and _confirmed(src, dst, channel, uid)})
        for src, dst in logical:
            a, b = ids[id(src)], ids[id(dst)]
            graph["edges"].append({"id": "binding/" + a + "/" + b, "from": a, "to": b, "shot": uid,
                                   "sourcePort": "", "targetPort": "", "observed": False})
    # A physical connection alone proves neither shot ownership nor a read at its receiver.
    graph["sharedEdges"] = [edge for edge in endpoints if edge["id"] not in scoped]
    cached = getattr(session, "flow_map_projection", None)
    if cached is not None and cached[0] == graph:
        revision = cached[1]
    else:
        revision = hashlib.sha256(json.dumps(graph, separators=(",", ":"), sort_keys=True).encode()).hexdigest()
        session.flow_map_projection = graph, revision
    result["revision"] = revision
    if revision != request.get("revision"):
        result["snapshot"] = graph
    return result
