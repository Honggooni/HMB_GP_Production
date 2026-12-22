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
        return original(command[:3] + ["-c", """
import runpy, sys, tkinter as tk
def check(root):
    assert root.state() == "withdrawn"
    root.update_idletasks()
    assert root.winfo_children()
tk.Tk.deiconify = tk.Tk.lift = tk.Tk.mainloop = check
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""] + command[3:], **kwargs)

    with patch.object(dialog.subprocess, "run", side_effect=launch):
        assert dialog.choose_paths(title="한글 영상 불러오기", initialdir=folder, multiple=True) == []


if __name__ == "__main__":
    ipc()
    with tempfile.TemporaryDirectory(dir=os.environ.get("HMB_RUN_TEMP")) as temporary:
        folder = Path(temporary)
        (folder / "하위").mkdir()
        for name in ("파일.mb", "영상.MP4", "영상 2.mov", "🎬.mov", "권한.txt"):
            (folder / name).touch()
        assert dialog._read_folder(folder, "*", True) == [(str(folder / "하위"), True)]
        if os.name == "nt":
            hidden_tk(folder)
            hidden_process(folder)
            print("HMB_FILE_DIALOG_HIDDEN_TK=PASS")
    print("HMB_FILE_DIALOG=PASS")
