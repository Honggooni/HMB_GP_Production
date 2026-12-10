"""Open the existing Rodong Mart UI without changing the Griptape editor."""
from __future__ import annotations

import argparse
import base64
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
import webbrowser

from hmb_rodong_mart_bridge import MartConnectionError, MartWorkspace


HTML = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HMB 로동마트</title>
<style>body{background:#0a0e16;color:#e9edf5;font:14px/1.5 system-ui,sans-serif}
#handoff{padding:16px;max-width:480px;margin:24px auto}#handoff:empty{display:none}</style>
<script defer src="/mart.js"></script></head>
<body><main><p id="handoff" role="status"></p><div id="basket"></div><div id="startup"></div></main></body></html>
"""

ADAPTER = """
(() => {
  const token = location.hash.slice(1);
  history.replaceState(null, "", location.pathname);
  const hint = document.getElementById("handoff");
  if (!/^[A-Za-z0-9_-]{32,64}$/.test(token)) {
    hint.textContent = "HMB 로동마트 실행 아이콘에서 다시 여세요.";
    return;
  }
  async function rpc(route, value) {
    let response, data;
    try {
      response = await fetch(route, {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-HMB-Mart-Token": token},
        body: JSON.stringify(value),
      });
      data = await response.json();
    } catch {
      throw new Error("로동마트 실행 아이콘에서 다시 여세요.");
    }
    if (!response.ok) throw new Error(data.message || "로동마트 연결을 확인하세요.");
    return data;
  }
  let workspace;
  const controller = window.__hmbMountShotBasket({
    host: document.getElementById("basket"),
    request: (action, payload) => rpc("/basket", {action, ...payload}),
    describeHandoff() {
      hint.textContent = "Griptape의 " + workspace.tabName + " 탭을 선택한 뒤 ImageAsset에서 CGT 샷 선택을 여세요.";
      return hint.textContent;
    },
  });
  const close = window.__hmbMountRodongMartStartup({
    host: document.getElementById("startup"),
    onDismiss() {
      close();
      hint.textContent = "Griptape에서 작업을 계속하세요.";
    },
    async onEnter() {
      workspace = await rpc("/workspace", {});
      controller.setContext({ready:true, empty:true, ...workspace});
      if (!controller.open([], true)) return false;
      close();
      hint.textContent = "Griptape에 " + workspace.tabName + " 탭을 열었습니다.";
      return true;
    },
  });
})();
"""


class _MartServer(ThreadingHTTPServer):
    def __init__(self, port, workspace, script, idle_seconds=900):
        super().__init__(("127.0.0.1", port), _MartHandler)
        self.workspace = workspace
        self.script = script.encode("utf-8")
        self.token = token_urlsafe(32)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"
        self.expires = monotonic() + idle_seconds
        self.idle_seconds = idle_seconds
        self.lock = Lock()
        self.timeout = 1

    def run(self):
        while monotonic() < self.expires:
            self.handle_request()


class _MartHandler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, _format, *_args):
        pass

    def _send(self, status, payload, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
                         "img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        try:
            self.wfile.write(payload)
        except OSError:
            pass

    def _json(self, status, data):
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            self._json(403, {"message": "로동마트 실행 주소를 확인하세요."})
        elif self.path == "/":
            self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/mart.js":
            self._send(200, self.server.script, "text/javascript; charset=utf-8")
        else:
            self._json(404, {"message": "로동마트 화면을 다시 여세요."})

    def do_POST(self):
        server = self.server
        if (
            self.headers.get("Host") != server.host
            or self.headers.get("Origin") != server.origin
            or not compare_digest(self.headers.get("X-HMB-Mart-Token", "").encode("utf-8"),
                                  server.token.encode("ascii"))
            or monotonic() >= server.expires
        ):
            self._json(403, {"message": "로동마트 실행 아이콘에서 다시 여세요."})
            return
        length = self.headers.get("Content-Length", "")
        if (self.headers.get("Content-Type") != "application/json"
                or not length.isascii() or not length.isdecimal()
                or len(length) > 4 or not 0 < int(length) <= 4096
                or self.headers.get("Transfer-Encoding")):
            self._json(400, {"message": "로동마트 요청 형식을 확인하세요."})
            return
        try:
            body = json.loads(self.rfile.read(int(length)))
            if not isinstance(body, dict):
                raise ValueError
            with server.lock:
                server.expires = monotonic() + server.idle_seconds
                if self.path == "/workspace" and not body:
                    result = server.workspace.open()
                elif self.path == "/basket" and set(body) in (
                    {"action", "flow_name"}, {"action", "flow_name", "project_id", "cgt_setup"},
                ):
                    if type(body.get("action")) is not str or not isinstance(body.get("flow_name"), str):
                        raise ValueError
                    if "cgt_setup" in body and (body["cgt_setup"] is not True or body["action"] != "create"):
                        raise ValueError
                    result = server.workspace.basket(body["action"], flow_name=body["flow_name"],
                                                     project_id=body.get("project_id"))
                else:
                    raise ValueError
        except (ValueError, OSError):
            self._json(400, {"message": "로동마트 요청 형식을 확인하세요."})
        except MartConnectionError as error:
            self._json(409, {"message": str(error)})
        else:
            self._json(200, result)


def _load_script():
    from hmb_rodong_editor_0130 import EDITOR, continue_artwork, replace_once

    # Both hosts use the same artwork, launch dialog and basket renderer.
    basket = (EDITOR / "hmb-shot-basket.js").read_text(encoding="utf-8")
    for placeholder, filename in (
        ("ARTWORK", "launcher"), ("EXTRA_ARTWORK", "launcher-extra"), ("HEADER_ARTWORK", "header"),
    ):
        artwork = (EDITOR / f"hmb-rodong-mart-{filename}.webp").read_bytes()
        basket = replace_once(basket, f"__HMB_RODONG_MART_{placeholder}__",
                              "data:image/webp;base64," + base64.b64encode(artwork).decode("ascii"))
    basket = replace_once(basket, 'close.textContent = "로동 작업 계속";',
                          'close.textContent = "로동 작업 계속"; window.__hmbDecorateContinueWork(close);')
    basket = replace_once(basket,
        "      try { if (await onEnter()) return; } catch { /* Retry on the same startup card. */ }",
        "      let problem;\n      try { if (await onEnter()) return; } catch (error) { problem = error; }")
    basket = replace_once(basket,
        'status.textContent = "작업공간을 열 수 없습니다. 다시 시도하거나 닫아 주세요.";',
        'status.textContent = problem?.message || "작업공간을 열 수 없습니다. 다시 시도하거나 닫아 주세요.";')
    basket = replace_once(basket,
        "function mount({ host, request, context: initialContext = {} }) {",
        "function mount({ host, request, describeHandoff, context: initialContext = {} }) {")
    basket = replace_once(basket,
        '''    const openCgt = button("CGT 샷 선택", () => {
      imagePickerRetries = 0;
      if (!openImageShotPicker()) setText(cgtNotice, "ImageAsset의 샷 선택을 준비 중입니다. 잠시 뒤 다시 눌러 주세요.");
    }, { class: "hmb-basket-primary" });
''', "")
    basket = replace_once(basket,
        '''        if (visibleView !== "cgt") setText(cgtNotice, "ImageAsset에서 본인에게 배정된 CGT 에피소드와 컷을 선택하세요.");
        openCgt.disabled = !!pending;
        showView("cgt", [cgtNotice, openCgt]);
        if (!pending) tryImageShotPicker();''',
        '''        if (visibleView !== "cgt") setText(cgtNotice, describeHandoff());
        showView("cgt", [cgtNotice]);''')
    return "\n".join((continue_artwork(), basket, ADAPTER))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop-port", type=int, default=18125)
    options = parser.parse_args()
    with _MartServer(0, MartWorkspace(options.desktop_port), _load_script()) as server:
        if not webbrowser.open(f"{server.origin}/#{server.token}"):
            raise MartConnectionError("브라우저를 열지 못했습니다. 기본 브라우저 설정을 확인하세요.")
        server.run()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, MartConnectionError) as error:
        if os.name != "nt":
            raise
        from ctypes import windll

        message = (str(error) if isinstance(error, MartConnectionError)
                   else "로동마트 화면을 열 수 없습니다. HMB 라이브러리 설치를 확인하세요.")
        windll.user32.MessageBoxW(None, message, "HMB 로동마트", 0x10)
        raise SystemExit(1) from error
