"""The local Griptape boundary for the independent Rodong Mart window."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import json
from time import monotonic
from uuid import uuid4

class MartConnectionError(RuntimeError):
    """A failure that can be shown to an artist."""


_UNAVAILABLE = "Griptape Desktop 연결을 확인하세요."
_STALE = "작업공간 연결이 바뀌었습니다. 로동마트 창을 다시 여세요."
_UNKNOWN_OPEN = "새 작업공간을 확인하지 못했습니다. Griptape 탭 목록을 확인하세요."


class _RequestSession:
    def __init__(self, socket):
        self.socket = socket
        self.topic = f"hmb-mart/reply/{uuid4().hex}"
        self.engine_id = None
        socket.send(json.dumps({"type": "subscribe", "topic": self.topic, "payload": {}}))

    def request(self, kind, fields=None, *, workflow_id=None):
        request_id = uuid4().hex
        payload = {
            "event_type": "EventRequest",
            "request_type": kind,
            "request_id": request_id,
            "response_topic": self.topic,
            "request": fields or {},
        }
        if workflow_id:
            payload["open_workflow_id"] = workflow_id
        self.socket.send(json.dumps({"type": "EventRequest", "payload": payload}))
        deadline = monotonic() + 12
        while (remaining := deadline - monotonic()) > 0:
            try:
                frame = json.loads(self.socket.recv(timeout=remaining))
            except ValueError as exc:
                raise MartConnectionError(_UNAVAILABLE) from exc
            if not isinstance(frame, dict) or frame.get("type") not in {"success_result", "failure_result"}:
                continue
            reply = frame.get("payload")
            if not isinstance(reply, dict) or reply.get("request_id") != request_id:
                continue
            engine_id = reply.get("engine_id")
            result = reply.get("result")
            if (
                reply.get("request_type") != kind
                or reply.get("open_workflow_id") != workflow_id
                or not isinstance(engine_id, str) or not engine_id
                or (self.engine_id and self.engine_id != engine_id)
                or not isinstance(result, dict)
            ):
                raise MartConnectionError(_STALE)
            self.engine_id = engine_id
            if frame["type"] == "failure_result":
                detail = result.get("result_details")
                if reply.get("result_type") == "HMBShotBasketResultFailure":
                    if isinstance(detail, dict):
                        items = detail.get("result_details")
                        detail = (items[0].get("message") if isinstance(items, list) and len(items) == 1
                                  and isinstance(items[0], dict) else None)
                    if isinstance(detail, str) and detail:
                        raise MartConnectionError(detail[:240])
                raise MartConnectionError(_STALE if workflow_id else _UNAVAILABLE)
            return result
        raise MartConnectionError(_UNAVAILABLE)


@dataclass(frozen=True)
class _Workspace:
    workflow_id: str
    name: str
    flow_name: str


class MartWorkspace:
    """Own exactly one newly opened workflow. The host serializes calls."""
    def __init__(self, port=18125):
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Invalid local Desktop port")
        self.url = f"ws://127.0.0.1:{port}/"
        self.label = f"로동마트 {uuid4().hex[:10]}"
        self._engine = None
        self._open_dispatched = False
        self._workspace = None

    @contextmanager
    def _connect(self):
        try:
            from websockets.exceptions import WebSocketException
            from websockets.sync.client import connect
        except ImportError as exc:
            raise MartConnectionError(_UNAVAILABLE) from exc
        try:
            with connect(self.url, open_timeout=3, close_timeout=1, max_size=2 * 1024 * 1024, proxy=None) as socket:
                yield _RequestSession(socket)
        except (OSError, WebSocketException) as exc:
            raise MartConnectionError(_UNAVAILABLE) from exc

    def _list(self, session):
        result = session.request("ListOpenWorkflowsRequest")
        run_id = result.get("engine_run_id")
        rows = result.get("open_workflows")
        if not isinstance(run_id, str) or not run_id or not isinstance(rows, list):
            raise MartConnectionError(_UNAVAILABLE)
        identity = (session.engine_id, run_id)
        if self._engine and self._engine != identity:
            raise MartConnectionError(_STALE)
        self._engine = identity
        return rows

    def _owned_row(self, rows):
        candidates = [
            row for row in rows
            if isinstance(row, dict)
            and row.get("display_name") == self.label
            and row.get("is_saved") is False
            and row.get("has_active_flow") is True
        ]
        if len(candidates) > 1:
            raise MartConnectionError(_STALE)
        return candidates[0] if candidates else None

    def open(self):
        with self._connect() as session:
            rows = self._list(session)
            if self._open_dispatched:
                # A lost response cannot authorize a second new tab.
                row = self._owned_row(rows)
                if row is None:
                    raise MartConnectionError(_UNKNOWN_OPEN)
            else:
                if self._owned_row(rows):
                    raise MartConnectionError(_STALE)
                libraries = session.request("ListRegisteredLibrariesRequest").get("libraries")
                if not isinstance(libraries, list) or "HMB_GP_Production" not in libraries:
                    raise MartConnectionError("Griptape Desktop에서 HMB 라이브러리를 먼저 여세요.")
                self._open_dispatched = True
                opened = session.request("OpenWorkflowRequest", {
                    "display_name": self.label, "create_flow": True,
                })
                row = self._owned_row([opened.get("open_workflow")])
                if row is None or opened.get("already_open") is not False:
                    raise MartConnectionError(_UNKNOWN_OPEN)
            workflow_id, name = row.get("workflow_id"), row.get("name")
            if not isinstance(workflow_id, str) or not workflow_id or not isinstance(name, str) or not name:
                raise MartConnectionError(_STALE)
            result = session.request("GetTopLevelFlowRequest", workflow_id=workflow_id)
            flow = result.get("flow_name")
            if not isinstance(flow, str) or not flow:
                raise MartConnectionError(_STALE)
            workspace = _Workspace(workflow_id, name, flow)
            if self._workspace and self._workspace != workspace:
                raise MartConnectionError(_STALE)
            self._workspace = workspace
        return {"workflowName": workspace.name, "flowName": workspace.flow_name, "tabName": self.label}

    def basket(self, action, *, flow_name, project_id=None):
        workspace = self._workspace
        if workspace is None or flow_name != workspace.flow_name:
            raise MartConnectionError(_STALE)
        payload = {"flow_name": workspace.flow_name, "workflow_name": workspace.name}
        if action == "create" and isinstance(project_id, str) and 0 < len(project_id) <= 128:
            payload.update(project_id=project_id, cgt_setup=True)
        elif action not in {"prepare", "status"} or project_id is not None:
            raise MartConnectionError("샷 바구니 요청을 확인하세요.")
        with self._connect() as session:
            row = self._owned_row(self._list(session))
            if (row is None or row.get("workflow_id") != workspace.workflow_id
                    or row.get("name") != workspace.name):
                raise MartConnectionError(_STALE)
            result = session.request("HMBShotBasketRequest", {"action": action, "payload": payload},
                                     workflow_id=workspace.workflow_id)
        data = result.get("data")
        if not isinstance(data, dict) or data.get("flow_name") != workspace.flow_name:
            raise MartConnectionError(_STALE)
        return data
