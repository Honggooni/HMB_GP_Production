"""Session-owned read-only Windows Flow viewer. The SDK remains the graph authority."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import subprocess
from threading import Condition, Thread
from time import monotonic


def _start_viewer():
    # Both paths belong to the installed host; the editor supplies no path or command.
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = Path(__file__).resolve().parent / "resources/editor/flow-window/Start-HmbFlowWindow.ps1"
    return subprocess.Popen(
        [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-File", str(script)],
        cwd=script.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


class FlowWindow:
    def __init__(self, key, scope):
        self.key = key
        self.scope = scope
        self.revision = ""
        self._condition = Condition()
        self._state = "starting"
        self._pending = None
        self._show_requested = False
        self.observer = None
        self._editor_lease = True
        self._touched = monotonic()
        Thread(target=self._run, name="HMB-Flow-window", daemon=True).start()

    def state(self, *, touch=True):
        with self._condition:
            if touch:
                self._touched = monotonic()
            return self._state

    def offer(self, graph, revision):
        with self._condition:
            if self._state in {"starting", "ready"}:
                self._pending = graph
                self.revision = revision
                self._condition.notify_all()

    def show(self):
        with self._condition:
            if self._state == "ready":
                self._show_requested = True
                self._condition.notify_all()

    def observe(self, observer, *, editor_lease):
        with self._condition:
            if self._state not in {"starting", "ready"}:
                return False
            self.observer = observer
            self._editor_lease = editor_lease
            if self._state == "ready":
                observer.changed()
            self._condition.notify_all()
            return True

    def close(self):
        with self._condition:
            self._state = "closed"
            self._pending = None
            self._condition.notify_all()
            observer, self.observer = self.observer, None
        if observer:
            observer.stop()

    def _read(self, child):
        try:
            acknowledgment = json.loads(child.stdout.readline(1024))
            with self._condition:
                if self._state == "starting" and acknowledgment.get("ready") is True:
                    self._state = "ready"
                    if self.observer:
                        self.observer.changed()
                self._condition.notify_all()
            if acknowledgment.get("ready") is True:
                child.wait()
        except (ValueError, AttributeError, OSError):
            pass
        finally:
            with self._condition:
                if self._state != "closed":
                    self._state = "closed" if self._state == "ready" and child.poll() == 0 else "unavailable"
                self._condition.notify_all()

    def _run(self):
        child = None
        try:
            child = _start_viewer()
            Thread(target=self._read, args=(child,), name="HMB-Flow-window-ready", daemon=True).start()
            launched = monotonic()
            while True:
                with self._condition:
                    if self._state not in {"starting", "ready"}:
                        break
                    if self._state == "starting" and monotonic() - launched > 25:
                        self._state = "unavailable"
                        break
                    lease_left = 180 - (monotonic() - self._touched) if self._editor_lease else None
                    if lease_left is not None and lease_left <= 0:
                        self._state = "closed"
                        break
                    graph, self._pending = self._pending, None
                    show, self._show_requested = self._show_requested, False
                    if graph is None and not show:
                        self._condition.wait(timeout=2 if self._state == "starting" else lease_left)
                        continue
                # A slow or minimized WebView never holds the SDK's session lock.
                if show:
                    child.stdin.write(b'{"show":true}\n')
                if graph is not None:
                    child.stdin.write(json.dumps({"snapshot": graph}, ensure_ascii=False,
                                                 separators=(",", ":")).encode("utf8") + b"\n")
                child.stdin.flush()
        except (OSError, ValueError, KeyError, RuntimeError):
            with self._condition:
                if self._state != "closed":
                    self._state = "unavailable"
        finally:
            with self._condition:
                observer, self.observer = self.observer, None
            if observer:
                observer.stop()
            if child is not None:
                try:
                    child.stdin.close()
                except (OSError, ValueError):
                    pass
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.terminate()
                    child.wait()
                child.stdout.close()


def native_view_response(flow, session, request, key, scope, *, project=None):
    from _hmb_flow_map import flow_map_response

    operation = request["native_view"]
    response = {"ok": True, "flow_name": scope[1], "native_view": "closed"}
    window = session.flow_window
    if operation == "close":
        if window and window.key == key:
            window.close()
            session.flow_window = None
        return response
    if os.name != "nt":
        return {**response, "native_view": "unavailable"}
    if operation == "open":
        if window and (window.key != key or window.scope != scope or window.state() in {"closed", "unavailable"}):
            window.close()
            window = None
        if window is None:
            window = session.flow_window = FlowWindow(key, scope)
        else:
            window.show()
        if project is None and window.observer is None and getattr(flow, "engine", None) is not None:
            engine = flow.engine
            workflow = engine.current_workflow_or_none()
            loop = engine.event_manager.event_loop
            if workflow is not None and loop is not None and loop.is_running():
                _observe_flow(engine, workflow, flow, window, session)
    if window is None or window.key != key or window.scope != scope:
        return response
    state = window.state(touch=project is not True)
    if state == "ready" and (project is True or project is None and window.observer is None):
        result = flow_map_response(flow, session, {"revision": window.revision})
        if "snapshot" in result:
            window.offer(result["snapshot"], result["revision"])
    elif state not in {"ready", "starting"}:
        session.flow_window = None
    response["native_view"] = state
    return response


class _FlowObserver:
    """Listen only while this exact workflow view is open. All graph reads run on the SDK loop."""

    def __init__(self, engine, workflow, flow, window, session, owns_view):
        self.engine, self.workflow, self.flow = engine, workflow, flow
        self.window, self.session, self.owns_view = window, session, owns_view
        self.loop = engine.event_manager.event_loop
        self.guard = Condition()
        self.active = True
        self.armed = self.force = False
        self.timer = None
        self.names = set()
        self.keys = {}
        self.shots = ()
        self.listeners = []

    def start(self):
        from griptape_nodes.retained_mode.events.app_events import WorkflowClosedEvent
        from griptape_nodes.retained_mode.events.execution_events import NodeResolvedEvent, ParameterValueUpdateEvent
        from griptape_nodes.retained_mode.events.payload_registry import PayloadRegistry

        events = self.engine.event_manager
        def watch(add, remove, kind, callback):
            add(kind, callback)
            self.listeners.append((remove, kind, callback))

        for name in ("CreateNodeRequest", "DeleteNodeRequest", "RenameObjectRequest", "MoveNodeToNewFlowRequest",
                     "CreateConnectionRequest", "DeleteConnectionRequest", "DuplicateSelectedNodesRequest",
                     "DeserializeNodeFromCommandsRequest", "DeserializeSelectedNodesFromCommandsRequest",
                     "DeserializeFlowFromCommandsRequest", "DeleteFlowRequest", "ClearAllObjectStateRequest",
                     "UndoRequest", "RedoRequest", "SetWorkflowContextRequest", "SetParameterValueRequest",
                     "SetNodeMetadataRequest", "BatchSetNodeMetadataRequest", "ResetNodeToDefaultsRequest",
                     "HMBManageNodeConnectionsRequest"):
            kind = PayloadRegistry.get_type(name)
            if kind is not None:
                watch(events.add_post_dispatch_hook, events.remove_post_dispatch_hook, kind, self.after_request)
        for kind in (ParameterValueUpdateEvent, NodeResolvedEvent):
            watch(events.add_listener_to_execution_event, events.remove_listener_for_execution_event, kind, self.execution)
        watch(events.add_listener_to_app_event, events.remove_listener_for_app_event, WorkflowClosedEvent, self.closed)
        self.workflow._hmb_flow_observer = self

    def stop(self):
        with self.guard:
            if not self.active:
                return
            self.active = False
            timer, self.timer = self.timer, None
            self.names.clear()
        for remove, kind, callback in self.listeners:
            remove(kind, callback)
        self.listeners.clear()
        if getattr(self.workflow, "_hmb_flow_observer", None) is self:
            del self.workflow._hmb_flow_observer
        if timer is not None and self.loop.is_running():
            self.loop.call_soon_threadsafe(timer.cancel)

    def closed(self, event):
        if event.workflow_id == self.workflow.workflow_id:
            self.window.close()

    def event_scope(self):
        from griptape_nodes.retained_mode.runtime.binding import WorkflowNotOpenError
        try:
            return self.engine.current_workflow_or_none()
        except WorkflowNotOpenError:
            return False  # Ignore callbacks already in flight when their workflow closed.

    async def after_request(self, request, result):
        if not self.active or self.event_scope() is not self.workflow or not result.succeeded():
            return
        if not self.owns_view():
            self.window.close()
            return
        name = type(request).__name__
        if name == "SetWorkflowContextRequest":
            return
        def target_node(target):
            if target is not None:
                return self.flow.nodes.get(target)
            return self.workflow.context.get_current_node() if self.workflow.context.has_current_node() else None

        if name in {"SetNodeMetadataRequest", "BatchSetNodeMetadataRequest"}:
            changes = request.node_metadata_updates if name == "BatchSetNodeMetadataRequest" else {request.node_name: request.metadata}
            for target, fields in changes.items():
                if any(str(field).startswith("hmb_") for field in (fields or {})):
                    node = target_node(target)
                    if node is not None:
                        self.changed_node(node)
            return
        if name in {"SetParameterValueRequest", "ResetNodeToDefaultsRequest"}:
            node = target_node(request.node_name)
            if node is not None and node.name in self.keys:
                self.changed_node(node)
            return
        from _hmb_flow_map import _kind
        named = {getattr(request, key, None) for key in ("node_name", "object_name", "source_node_name", "target_node_name")}
        named.add(getattr(result, "node_name", None))
        named.discard(None)
        if not named or named.intersection(self.keys) or any(_kind(self.flow.nodes.get(key)) for key in named):
            self.changed()

    def execution(self, event):
        if not self.active:
            return
        runtime = self.event_scope()
        if runtime is not None and runtime is not self.workflow:
            return
        # Worker events can omit the workflow envelope here. Match the name in
        # our own flow, then compare that exact node's view key on the SDK loop.
        name = event.node_name
        if name in self.keys:
            self.changed(name)

    def changed_node(self, node):
        if node.workflow is self.workflow and self.flow.nodes.get(node.name) is node:
            self.changed(node.name)

    def changed(self, name=None):
        with self.guard:
            if not self.active:
                return
            if name is None:
                self.force = True
            else:
                self.names.add(name)
            if not self.armed and self.loop.is_running():
                self.armed = True
                try:
                    self.loop.call_soon_threadsafe(self.arm)
                except RuntimeError:
                    self.armed = False  # The SDK loop is already closing.

    def arm(self):
        with self.guard:
            if self.active:
                self.timer = self.loop.call_later(.05, self.flush)

    def flush(self):
        from _hmb_flow_map import _kind, node_view_key

        with self.guard:
            names, force = self.names, self.force
            self.names, self.force, self.armed, self.timer = set(), False, False, None
            if not self.active:
                return
        try:
            if self.window.state(touch=False) != "ready":
                return  # Ready sends its own first-reading signal.
            if not self.owns_view():
                self.window.close()
                return
            with self.session.lock, self.engine.bind_workflow(self.workflow):
                if self.session.flow_window is not self.window:
                    return
                changed = force
                for name in names:
                    node = self.flow.nodes.get(name)
                    key = node_view_key(node, self.flow, self.shots) if node is not None else None
                    if key != self.keys.get(name):
                        self.keys[name] = key
                        changed = True
                if not changed:
                    return
                native_view_response(self.flow, self.session, {"native_view": "poll"}, self.window.key, self.window.scope, project=True)
                graph, _revision = self.session.flow_map_projection
                shots = tuple((row["channel"], row["uuid"]) for row in graph["shots"])
                if force or shots != self.shots:
                    self.shots = shots
                    self.keys = {node.name: node_view_key(node, self.flow, shots) for node in self.flow.nodes.values() if _kind(node)}
        except Exception:
            logging.getLogger(__name__).exception("HMB Flow stopped reading the Prompt's workflow")
            self.window.close()


def _owns_flow(engine, workflow, flow):
    return (not workflow.closed and engine.open_workflows.find(workflow.workflow_id) is workflow
            and workflow.context.has_current_flow() and workflow.context.get_current_flow() is flow)


def _observe_flow(engine, workflow, flow, window, session, node=None):
    from _hmb_shot_basket import BasketError

    def owns_view():
        return (_owns_flow(engine, workflow, flow) and (node is None or
                flow.nodes.get(node.name) is node and not getattr(node, "_hmb_node_deleted", False)))

    observer = _FlowObserver(engine, workflow, flow, window, session, owns_view)
    try:
        observer.start()
        if not window.observe(observer, editor_lease=node is None):
            raise BasketError("HMB Flow 창이 종료되었습니다. 다시 열어 주세요.")
    except Exception:
        observer.stop()
        window.close()
        raise


def open_prompt_view(engine, node):
    """Open the same read-only viewer from an SDK button in its owning workflow."""
    from _hmb_shot_basket import BasketError, _active_flow, _session

    workflow = engine.current_workflow_or_none()
    loop = engine.event_manager.event_loop
    if workflow is None or loop is None or not loop.is_running():
        raise BasketError("현재 워크플로를 연 뒤 HMB Flow를 다시 눌러 주세요.")
    flow = _active_flow(engine, "")

    if (flow is None or not _owns_flow(engine, workflow, flow) or flow.nodes.get(node.name) is not node
            or getattr(node, "_hmb_node_deleted", False)):
        raise BasketError("이 Prompt가 열린 워크플로에서 HMB Flow를 다시 눌러 주세요.")
    session = _session(engine)
    scope = (engine.context_manager.get_current_workflow_name(), flow.name)
    # Workflow and node identity also distinguish identical labels in two open tabs.
    key = (workflow.workflow_id, id(node))
    with session.lock:
        result = native_view_response(flow, session, {"native_view": "open"}, key, scope, project=False)
        window = session.flow_window
        if result["native_view"] not in {"starting", "ready"} or window is None:
            raise BasketError("HMB Flow 창을 열 수 없습니다. Windows 설치 상태를 확인하세요.")

        if window.observer is None:
            _observe_flow(engine, workflow, flow, window, session, node)
