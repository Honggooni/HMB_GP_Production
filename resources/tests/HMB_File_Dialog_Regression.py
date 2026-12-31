"""Shared HMB chooser. No foreground windows, network shares, or original media."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import time
from unittest.mock import patch

library = Path(os.environ.get("HMB_TEST_LIBRARY", Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(library))
import _hmb_file_dialog as dialog
assert Path(dialog.__file__).resolve() == (library / "_hmb_file_dialog.py").resolve()


def ipc():
    selected = [r"\\server\share\한글 경로\나의 '영상'.mp4", "하나.mov"]
    response = subprocess.CompletedProcess([], 0, stdout=json.dumps(selected).encode())
    with patch.object(subprocess, "run", return_value=response) as run:
        assert dialog.choose_paths(title="영상", multiple=True) == selected
        assert dialog.choose_paths(title="영상") == selected[:1]
        assert dialog.choose_paths(title="한글", initialdir=selected[0], directory=True, multiple=True) == selected[:1]
        args, kwargs = run.call_args
        assert args[0][-1] == "--choose" and selected[0] not in args[0]
        payload = json.loads(kwargs["input"])
        assert payload["initialdir"] == selected[0] and not payload["multiple"] and payload["directory"]
        response.stdout = b"[]"
        assert not dialog.choose_paths(title="취소")
    assert dialog._accepts("안녕.MP4", "*.mov;*.mp4")
    assert not dialog._accepts("fake.mov.txt", "*.mov *.mp4")
    assert dialog._geometry((-1920, 0, 1920, 1040, 1))[:4] == (900, 620, -1410, 210)
    width, height, x, y, scale = dialog._geometry((1920, -400, 3840, 2080, 2))
    assert (width, height, x, y, scale) == (1800, 1240, 2940, 20, 2)


def layout_settings(path):
    defaults = (900, 620, .28)
    assert dialog._read_layout() == defaults
    for payload in (b"{", b"[]", b"null", b"not JSON", b"\xff"):
        path.write_bytes(payload)
        assert dialog._read_layout() == defaults
    for width, height, ratio in [(999999, 690, .36), (900, 1, .36), (900, 620, float("nan")),
                                 (900, 620, 0), (900, 620, 1), (900, 620, "0.35")]:
        path.write_text(json.dumps(dict(width=width, height=height, ratio=ratio)))
        assert dialog._read_layout() == defaults
    dialog._write_layout(1024, 690, .36)
    assert dialog._read_layout() == (1024, 690, .36)
    with patch.object(dialog.os, "replace", side_effect=PermissionError):
        dialog._write_layout(920, 700, .44)
    assert not list(path.parent.glob(".dialog-*"))
    assert dialog._read_layout() == (1024, 690, .36)


def drive_labels():
    import ctypes
    with patch.object(ctypes, "WinDLL") as dll:
        win = dll.return_value
        win.GetDriveTypeW.return_value = 3
        win.GetVolumeInformationW.side_effect = lambda path, buf, *_: setattr(buf, "value", "자료") or 1
        assert dialog._drive_label("D") == "자료 (D:)"
        win.GetVolumeInformationW.side_effect = lambda *_: 0
        assert dialog._drive_label("C") == "로컬 디스크 (C:)"
        win.GetDriveTypeW.return_value = 4
        win.WNetGetConnectionW.side_effect = lambda drive, buf, _: setattr(buf, "value", r"\\server\Team") or 0
        assert dialog._drive_label("T") == r"Team (\\server) (T:)"
        win.WNetGetConnectionW.side_effect = lambda *_: 1
        assert dialog._drive_label("P") == "네트워크 드라이브 (P:)"


def hidden_split(folder):
    """Exercise real Tk sash bindings without a visible or active window."""
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *event: errors.append(event)
    request = dict(title="영상 불러오기", initialdir=str(folder), initialfile="", directory=False,
                   owner=0, multiple=True, filetypes=[("영상", "*.mp4 *.mov")],
                   matches=[str(folder / "영상.MP4"), str(folder / "영상 2.mov")], maximum=2)

    def open_window():
        # Withdrawn widgets cannot receive synthetic drag events.
        window = tk.Toplevel(root, takefocus=False)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-alpha", 0, "-toolwindow", True, "-disabled", True)
        with patch.object(dialog, "_work_area", return_value=(-30000, -30000, 1800, 1200, 1)):
            browser = dialog._Browser(window, request)
        window.deiconify()
        root.update()
        assert window.winfo_x() < -27000 and window.attributes("-alpha") == 0
        assert not errors, errors
        return browser

    def ratio(panes):
        return panes.sash_coord(0)[0] / panes.winfo_width()

    try:
        first = open_window()
        panes = first.panes
        assert abs(ratio(panes) - .36) < .02
        letter = os.environ["SystemDrive"][0].upper()
        iid = "drive-" + letter
        places = first.shortcuts
        assert places.item(places.parent(iid), "text") == "내 PC"
        until = time.monotonic() + 2
        while places.item(iid, "text") != f"디스크 ({letter}:)" and time.monotonic() < until:
            root.update()
            time.sleep(.005)
        assert places.item(iid, "text") == f"디스크 ({letter}:)"
        assert places.item(iid, "image")
        first.tree.selection_set(first.tree.get_children())
        root.update()
        x, _ = panes.sash_coord(0)
        for event, delta in [("<ButtonPress-1>", 0), ("<B1-Motion>", 94), ("<ButtonRelease-1>", 94)]:
            panes.event_generate(event, x=x + 2 + delta, y=25)
            root.update()
        assert abs(panes.sash_coord(0)[0] - x - 94) <= 2
        target = ratio(panes)
        assert abs(dialog._read_layout()[2] - target) < .02
        first.root.geometry("1200x760")
        root.update()
        assert abs(ratio(panes) - target) < .02
        first.confirm()
        assert first.result == request["matches"] and not errors, errors
        first.root.destroy()
        assert abs(dialog._read_layout()[2] - target) < .02
        second = open_window()
        assert abs(ratio(second.panes) - target) < .02
        assert (second.root.winfo_width(), second.root.winfo_height()) == (1200, 760)
        with patch.object(second, "visit") as visit:
            second.shortcuts.selection_set(iid)
            root.update()
            visit.assert_called_once_with(letter + ":/")
        second.cancel()
        assert not errors, errors
    finally:
        root.destroy()


def hidden_tk(folder):
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *event: errors.append(event)
    request = dict(title="영상 불러오기", initialdir=str(folder), initialfile="", directory=False, owner=0,
                   multiple=True, filetypes=[("영상", "*.mp4 *.mov"), ("장면", "*.mb *.ma *.blend")],
                   matches=[], maximum=2)

    def wait():
        until = time.monotonic() + 5
        while browser.loading and time.monotonic() < until:
            root.update()
            time.sleep(0.005)
        root.update()
        assert not browser.loading and not errors, errors
        assert root.state() == "withdrawn"

    def select(*names):
        items = [key for key, (p, _) in browser.rows.items() if Path(p).name in names]
        assert len(items) == len(names)
        browser.tree.selection_set(items)
        root.update()

    try:
        browser = dialog._Browser(root, request)
        wait()
        assert {Path(p).name for p, _ in browser.rows.values()} == {"하위", "영상.MP4", "영상 2.mov", "🎬.mov"}
        select("영상.MP4", "영상 2.mov", "🎬.mov")
        browser.confirm()
        assert not browser.result and "최대 2" in browser.note.get()
        select("영상.MP4", "영상 2.mov")
        browser.confirm()
        assert set(browser.result) == {str(folder / "영상.MP4"), str(folder / "영상 2.mov")}
        browser.cancel()
        assert not browser.result
        select("하위")
        browser.activate()
        wait()
        assert browser.current == str(folder / "하위") and not browser.result
        browser.up()
        wait()
        browser.name.set("파일.mb")
        browser.confirm()
        wait()
        assert not browser.result
        browser.change_filter(request["filetypes"][1])
        wait()
        select("파일.mb")
        browser.activate()
        assert browser.result == [str(folder / "파일.mb")]
        browser.cancel()
        browser.address.set(str(folder / "파일.mb"))
        browser.go()
        wait()
        assert browser.result == [str(folder / "파일.mb")]
        browser.cancel()
        browser.address.set(str(folder / "없는 폴더"))
        browser.go()
        wait()
        assert not browser.result and "접근 권한" in browser.note.get()
        entered, release, done = Event(), Event(), Event()
        read_folder = dialog._read_folder

        def delayed(path, pattern, directory):
            if path == str(folder / "하위"):
                entered.set()
                release.wait(2)
                done.set()
            return read_folder(path, pattern, directory)

        with patch.object(dialog, "_read_folder", side_effect=delayed):
            browser.visit(str(folder / "하위"))
            assert entered.wait(1)
            browser.refresh()
            wait()
            release.set()
            assert done.wait(1)
            time.sleep(0.04)
            root.update()
            assert browser.current == str(folder)
        browser.directory = True
        browser.refresh()
        wait()
        assert len(browser.rows) == 1
        browser.confirm()
        assert browser.result == [str(folder)]
        select("하위")
        browser.confirm()
        assert browser.result == [str(folder / "하위")]
        browser.cancel()
        assert not browser.result and not errors
    finally:
        root.destroy()


def hidden_process(folder):
    """Exercise isolated interpreter startup and the real JSON pipe while keeping Tk withdrawn."""
    original = subprocess.run

    def launch(command, **kwargs):
        assert command[1:3] == ["-I", "-B"] and command[-1] == "--choose"
        expected = dialog._read_layout()
        assert expected[:2] == (1200, 760)
        return original(command[:3] + ["-c", """
import json, os, runpy, sys, tkinter as tk
def check(root):
    assert root.state() == "withdrawn"
    root.update_idletasks()
    assert root.winfo_children()
tk.Tk.deiconify = tk.Tk.lift = tk.Tk.mainloop = check
sys.argv = sys.argv[1:]
chooser = runpy.run_path(sys.argv[0])
assert chooser["_read_layout"]() == tuple(json.loads(os.environ["HMB_EXPECTED_LAYOUT"]))
chooser["_main"].__globals__["_drive_label"] = lambda letter: f"Disk ({letter}:)"
chooser["_main"]()
"""] + command[3:], env=dict(os.environ, HMB_EXPECTED_LAYOUT=json.dumps(expected)), **kwargs)

    with patch.object(dialog.subprocess, "run", side_effect=launch):
        assert dialog.choose_paths(title="한글 영상 불러오기", initialdir=folder, multiple=True) == []


if __name__ == "__main__":
    ipc()
    with tempfile.TemporaryDirectory(dir=os.environ.get("HMB_RUN_TEMP")) as temporary:
        folder = Path(temporary) / "fixtures"
        (folder / "하위").mkdir(parents=True)
        for name in ("파일.mb", "영상.MP4", "영상 2.mov", "🎬.mov", "권한.txt"):
            (folder / name).touch()
        assert dialog._read_folder(folder, "*", True) == [(str(folder / "하위"), True)]
        if os.name == "nt":
            drive_labels()
        with patch.dict(os.environ, LOCALAPPDATA=temporary), \
                patch.object(dialog, "_drive_label", side_effect=lambda letter: f"디스크 ({letter}:)"):
            layout = dialog._layout_path()
            assert layout.resolve().is_relative_to(Path(temporary).resolve())
            layout.parent.mkdir(parents=True, exist_ok=True)
            layout_settings(layout)
            if os.name == "nt":
                hidden_split(folder)
                hidden_process(folder)
                hidden_tk(folder)
                print("HMB_FILE_DIALOG_HIDDEN_TK=PASS")
    print("HMB_FILE_DIALOG=PASS")
