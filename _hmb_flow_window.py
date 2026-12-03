"""Session-owned read-only Windows Flow viewer. The SDK remains the graph authority."""
from __future__ import annotations

import json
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
        self._touched = monotonic()
        Thread(target=self._run, name="HMB-Flow-window", daemon=True).start()

    def state(self):
        with self._condition:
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

    def close(self):
        with self._condition:
            self._state = "closed"
            self._pending = None
            self._condition.notify_all()

    def _read(self, child):
        try:
            acknowledgment = json.loads(child.stdout.readline(1024))
            with self._condition:
                if self._state == "starting" and acknowledgment.get("ready") is True:
                    self._state = "ready"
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
                    if monotonic() - self._touched > 180:
                        self._state = "closed"
                        break
                    graph, self._pending = self._pending, None
                    show, self._show_requested = self._show_requested, False
                    if graph is None and not show:
                        self._condition.wait(timeout=2)
                        continue
                # A slow or minimized WebView never holds the SDK's session lock.
                if show:
                    child.stdin.write(b'{"show":true}\n')
                if graph is not None:
                    child.stdin.write(json.dumps({"snapshot": graph}, ensure_ascii=False,
                                                 separators=(",", ":")).encode("utf8") + b"\n")
                child.stdin.flush()
        except (OSError, ValueError, KeyError):
            with self._condition:
                if self._state != "closed":
                    self._state = "unavailable"
        finally:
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


def native_view_response(flow, session, request, key, scope):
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
    if window is None or window.key != key or window.scope != scope:
        return response
    state = window.state()
    if state == "ready":
        result = flow_map_response(flow, session, {"revision": window.revision})
        if "snapshot" in result:
            window.offer(result["snapshot"], result["revision"])
    elif state != "starting":
        session.flow_window = None
    response["native_view"] = state
    return response
