"""HMB file and folder selection. Tk lives only in a private main-thread process."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys


def _foreground():
    if os.name != "nt":
        return 0
    import ctypes
    from ctypes import wintypes
    ui = ctypes.WinDLL("user32")
    ui.GetForegroundWindow.restype = wintypes.HWND
    return ui.GetForegroundWindow() or 0


def choose_paths(*, title, filetypes=(), initialdir="", initialfile="", multiple=False, directory=False,
                 matches=(), maximum=None) -> list[str]:
    """Return lexical paths, or [] for cancel. No media/UNC stat in the engine."""
    request = dict(title=title, filetypes=filetypes, initialdir=str(initialdir or ""),
                   initialfile=str(initialfile or ""), multiple=bool(multiple and not directory),
                   directory=bool(directory), matches=list(map(str, matches)), maximum=maximum,
                   owner=_foreground())
    # Never construct commands from filenames, or pass paths via the Windows code page.
    result = subprocess.run(
        [sys.executable, "-I", "-B", os.path.abspath(__file__), "--choose"],
        input=json.dumps(request).encode("ascii"), capture_output=True, text=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=600, check=False)
    if result.returncode:
        raise RuntimeError("파일 선택창을 열 수 없습니다. Desktop의 화면 환경을 확인하세요.")
    paths = json.loads(result.stdout)
    if not isinstance(paths, list) or any(not isinstance(p, str) or not p for p in paths):
        raise ValueError("선택한 파일 경로를 확인할 수 없습니다.")
    return paths[:maximum if request["multiple"] else 1]


def _accepts(name, pattern):
    from fnmatch import fnmatchcase
    return any(p in {"*", "*.*"} or fnmatchcase(name.casefold(), p.casefold())
               for p in pattern.replace(";", " ").split())


def _read_folder(path, pattern, directory):
    rows = []
    with os.scandir(path) as entries:
        for entry in entries:
            try:
                folder = entry.is_dir()
            except OSError:
                continue
            if folder or (not directory and _accepts(entry.name, pattern)):
                rows.append((entry.path, folder))
    rows.sort(key=lambda row: (not row[1], os.path.basename(row[0]).casefold()))
    return rows


def _work_area(root, owner):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class MonitorInfo(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("bounds", wintypes.RECT),
                        ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

        ui = ctypes.WinDLL("user32")
        ui.MonitorFromWindow.restype = wintypes.HANDLE
        monitor = wintypes.HANDLE(ui.MonitorFromWindow(wintypes.HWND(owner), 2))
        info = MonitorInfo(ctypes.sizeof(MonitorInfo))
        if monitor and ui.GetMonitorInfoW(monitor, ctypes.byref(info)):
            r = info.work
            try:
                dpi = wintypes.UINT()
                y = wintypes.UINT()
                ctypes.WinDLL("shcore").GetDpiForMonitor(monitor, 0, ctypes.byref(dpi), ctypes.byref(y))
                scale = (dpi.value or 96) / 96
            except (AttributeError, OSError):
                scale = 1
            return r.left, r.top, r.right - r.left, r.bottom - r.top, scale
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight(), 1


def _layout_path():
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config")
    return base / "HMB_GP_Production" / "file-dialog-layout.json"


def _read_layout():
    try:
        state = json.loads(_layout_path().read_bytes())
        w, h, ratio = state["width"], state["height"], state["ratio"]
        if (type(w) is int and type(h) is int and 660 <= w <= 32768 and 400 <= h <= 32768
                and type(ratio) in (int, float) and 0 < ratio < 1):
            return w, h, ratio
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return 900, 620, 0.28


def _write_layout(width, height, ratio):
    """Save only window dimensions and the divider, never the selected paths."""
    import tempfile
    path = _layout_path()
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".dialog-", delete=False) as tmp:
            tmp.write(json.dumps(dict(width=width, height=height, ratio=ratio)).encode())
        os.replace(tmp.name, path)
    except OSError:
        # A read-only profile must still allow file selection.
        if tmp is not None:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass


def _drive_label(letter):
    """Resolve drive metadata off the Tk thread without enumerating share contents."""
    import ctypes as c
    from ctypes import wintypes as w
    drive = letter + ":"
    kernel = c.WinDLL("kernel32")
    kind = kernel.GetDriveTypeW(drive + "\\")
    if kind == 4:
        remote = c.create_unicode_buffer(32768)
        size = w.DWORD(len(remote))
        if c.WinDLL("mpr").WNetGetConnectionW(drive, remote, c.byref(size)) == 0:
            host, _, share = remote.value.rstrip("\\").rpartition("\\")
            if host and share:
                return f"{share} ({host}) ({drive})"
    elif kind == 3:
        volume = c.create_unicode_buffer(261)
        if kernel.GetVolumeInformationW(drive + "\\", volume, len(volume), None, None, None, None, 0):
            return f"{volume.value or '로컬 디스크'} ({drive})"
    kind_name = {2: "이동식 디스크", 3: "로컬 디스크", 4: "네트워크 드라이브", 5: "광 디스크"}
    return f"{kind_name.get(kind, '드라이브')} ({drive})"


def _geometry(area, size=(900, 620)):
    x, y, w, h, scale = area
    scale = min(scale, w / 700, h / 490)
    width, height = min(round(size[0] * scale), w - 36), min(round(size[1] * scale), h - 76)
    return width, height, x + (w - width) // 2, y + (h - height) // 2, scale


def _font_family(root):
    from tkinter import font
    installed = {name.casefold(): name for name in font.families(root)}
    for name in ("HMB Hangul UI", "HMBHangulUI", "KCC간판체", "KCC-Ganpan", "KCC Ganpan", "KCCGanpan",
                 "맑은 고딕", "Malgun Gothic"):
        if name.casefold() in installed:
            return installed[name.casefold()]
    return font.nametofont("TkDefaultFont", root=root).actual("family")


def _dark_caption(root):
    """Color only the chooser's own non-client area when DWM supports it."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes
    try:
        user = ctypes.WinDLL("user32")
        user.GetAncestor.restype = wintypes.HWND
        window = wintypes.HWND(user.GetAncestor(wintypes.HWND(root.winfo_id()), 2))
        if not window:
            return
        apply = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
        enabled = wintypes.DWORD(1)
        if apply(window, 20, ctypes.byref(enabled), ctypes.sizeof(enabled)) != 0:
            apply(window, 19, ctypes.byref(enabled), ctypes.sizeof(enabled))
        caption = wintypes.DWORD(0x331C26)  # Windows 11 caption, COLORREF for #261c33
        apply(window, 35, ctypes.byref(caption), ctypes.sizeof(caption))
    except (AttributeError, OSError):
        pass  # Older systems still use the same dark client area.


class _Browser:
    """One view for loading media, choosing a matching scene and registering folders."""
    def __init__(self, root, request):
        import tkinter as tk
        from tkinter import ttk

        self.root, self.request = root, request
        self.directory, self.multiple = request["directory"], request["multiple"]
        self.result, self.rows = [], {}
        self.current = os.path.abspath(request["initialdir"] or str(Path.home()))
        self.filters = request["filetypes"] or [("모든 파일", "*")]
        self.serial = 0
        self.loading = False
        self.loaded = False
        self.matches = request["matches"]
        self.showing_matches = len(self.matches) > 1
        self.selected_name = ""
        self.address = tk.StringVar(root, self.current)
        self.name = tk.StringVar(root)
        self.note = tk.StringVar(root)
        root.title(request["title"])
        root.protocol("WM_DELETE_WINDOW", self.cancel)
        root.bind("<Escape>", self.cancel)
        root.bind("<Alt-Up>", lambda _e: self.up())
        root.bind("<F5>", lambda _e: self.refresh())
        self.saved_layout = _read_layout()
        self.size, self.ratio = self.saved_layout[:2], self.saved_layout[2]
        width, height, x, y, scale = _geometry(_work_area(root, request["owner"]), self.size)
        self.scale = scale
        px = lambda n: max(1, round(n * scale))
        # Tk interprets "-N" as a distance from the far edge. "+-N" is absolute.
        root.geometry(f"{width}x{height}+{x}+{y}")
        root.minsize(min(width, px(660)), min(height, px(400)))
        bg, panel, inset = "#0b1020", "#111828", "#0a101d"
        fg, muted, border, pink = "#eef2fa", "#b7c5db", "#38445b", "#ff89bd"
        font = (_font_family(root), -px(14), "bold")
        root.configure(bg=bg)
        root.option_add("*Font", font)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("Treeview", background=panel, fieldbackground=panel, foreground=fg,
                        borderwidth=0, rowheight=px(34), font=font)
        style.map("Treeview", background=[("selected", "#433052")], foreground=[("selected", "#ffd6e8")])
        style.configure("Treeview.Heading", background="#1c263a", foreground=muted, font=font,
                        relief="flat", borderwidth=0, padding=px(7))
        style.map("Treeview.Heading", background=[("active", "#1c263a")])
        style.configure("Vertical.TScrollbar", background=border, troughcolor=bg, arrowcolor=fg,
                        borderwidth=0, arrowsize=px(14))
        style.map("Vertical.TScrollbar", background=[("active", "#536581")])

        def bar(parent, color=bg, **options):
            frame = tk.Frame(parent, bg=color)
            frame.pack(fill="x", **options)
            return frame

        def button(parent, text, command, primary=False, side="left"):
            b = tk.Button(parent, text=text, command=command, fg=fg, bg="#91385f" if primary else "#1a2437",
                          activebackground="#b04775" if primary else "#344463", activeforeground=fg,
                          highlightbackground=pink if primary else border, highlightcolor=pink,
                          relief="flat", bd=0, highlightthickness=1, padx=px(11), pady=px(5), cursor="hand2")
            b.pack(side=side, padx=px(3))
            return b

        def entry(parent, variable):
            field = tk.Entry(parent, textvariable=variable, bg=inset, fg=fg, insertbackground=fg,
                             selectbackground="#754064", relief="flat", bd=px(6), highlightthickness=1,
                             highlightbackground=border, highlightcolor=pink)
            field.pack(side="left", fill="x", expand=True, padx=px(4))
            return field

        header = bar(root, "#261c33")
        tk.Label(header, text=request["title"], bg=header["bg"], fg=fg, anchor="w",
                 font=(font[0], -px(18), "bold")).pack(side="left", padx=px(18), pady=px(12))
        button(header, "닫기", self.cancel, side="right")
        footer = bar(root, "#231b30", side="bottom")
        button(footer, "폴더 선택" if self.directory else "불러오기", self.confirm, True, "right")
        button(footer, "취소", self.cancel, side="right")
        tk.Label(footer, textvariable=self.note, bg=footer["bg"], fg="#ffc2db",
                 anchor="w", width=1).pack(fill="x", expand=True, padx=px(15), pady=px(15))
        body = tk.Frame(root, bg=bg)
        body.pack(fill="both", expand=True, padx=px(14), pady=px(12))
        nav = bar(body)
        button(nav, "상위", self.up)
        button(nav, "새로고침", self.refresh, side="right")
        button(nav, "이동", self.go, side="right")
        path = entry(nav, self.address)
        path.bind("<Return>", self.go)
        root.bind("<Control-l>", lambda _e: (path.focus_set(), path.selection_range(0, "end")))
        if not self.directory:
            fields = bar(body, side="bottom")
            if len(self.filters) > 1:
                menu = tk.Menubutton(fields, text=self.filters[0][0], bg=panel, fg=fg,
                                     activebackground=border, activeforeground=fg, padx=px(10), pady=px(6))
                choices = tk.Menu(menu, tearoff=False, bg=panel, fg=fg, activebackground=border, activeforeground=fg)
                menu.config(menu=choices)
                self.filter_menu = menu
                for item in self.filters:
                    choices.add_command(label=item[0], command=lambda item=item: self.change_filter(item))
                menu.pack(side="right")
            else:
                tk.Label(fields, text=self.filters[0][0], bg=bg, fg=muted).pack(side="right", padx=px(4))
            tk.Label(fields, text="파일 이름", bg=bg, fg=muted).pack(side="left", padx=px(4))
            entry(fields, self.name).bind("<Return>", self.confirm)
        self.pattern = self.filters[0][1]
        self.panes = tk.PanedWindow(body, orient="horizontal", bg=border, bd=0, relief="flat",
                                    sashwidth=px(6), sashrelief="flat", opaqueresize=True)
        self.panes.pack(fill="both", expand=True, pady=px(10))
        self.panes.bind("<Enter>", lambda _e: self.panes.configure(bg="#8ba2c6"))
        self.panes.bind("<Leave>", lambda _e: self.panes.configure(bg=border))
        side = tk.Frame(self.panes, bg=panel, padx=px(10), pady=px(8))
        view = tk.Frame(self.panes, bg=border, padx=1, pady=1)
        self.panes.add(side, minsize=px(138), width=round((width - px(34)) * self.ratio))
        self.panes.add(view, minsize=px(300))
        self.panes.bind("<Configure>", self._resize_panes)
        self.panes.bind("<ButtonRelease-1>", self._save_split)
        style.layout("Places.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.configure("Places.Treeview", background=panel, fieldbackground=panel, foreground=muted,
                        rowheight=px(23), indent=px(10), padding=0, borderwidth=0)
        style.map("Places.Treeview", background=[("selected", border)], foreground=[("selected", fg)])
        self.shortcuts = ttk.Treeview(side, show="tree", style="Places.Treeview", selectmode="browse",
                                      cursor="hand2", height=1)
        self.shortcuts.column("#0", width=px(100), minwidth=1)
        rail = ttk.Scrollbar(side, orient="vertical", command=self.shortcuts.yview)
        self.shortcuts.configure(yscrollcommand=rail.set)
        rail.pack(side="right", fill="y")
        self.shortcuts.pack(fill="both", expand=True)
        self._populate_places(tk, px, font)
        style.configure("Files.Treeview", bordercolor=panel, lightcolor=panel, darkcolor=panel,
                        padding=(px(14), px(2), px(10), px(2)))
        self.tree = ttk.Treeview(view, style="Files.Treeview", columns=("name", "type"), show="headings",
                                 selectmode="extended" if self.multiple else "browse")
        scroll = ttk.Scrollbar(view, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.heading("name", text="이름", anchor="w")
        self.tree.heading("type", text="종류", anchor="w")
        self.tree.column("type", width=px(100), stretch=False)
        self.tree.tag_configure("folder", foreground="#8dcaff")
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.selection_changed)
        self.tree.bind("<Double-Button-1>", lambda e: self.tree.identify_row(e.y) and self.activate())
        self.tree.bind("<Return>", self.activate)
        self.tree.bind("<BackSpace>", lambda _e: self.up())
        if self.showing_matches:
            self.present([(p, False) for p in self.matches])
            self.note.set("샷 원본을 선택하거나 이동을 눌러 직접 찾아보세요.")
        else:
            self.visit(self.current, initial=request["initialfile"])

    def _resize_panes(self, event):
        # Use the original ratio on every resize. A temporary minimum width
        # on a smaller monitor should not replace the user's preference.
        span = event.width - self.panes.winfo_pixels(self.panes["sashwidth"])
        if span > 0:
            self.panes.sash_place(0, round(span * self.ratio), 0)

    def _save_split(self, _event):
        span = self.panes.winfo_width() - self.panes.winfo_pixels(self.panes["sashwidth"])
        if span > 0:
            self.ratio = self.panes.sash_coord(0)[0] / span
            self._save_layout()

    def _save_layout(self):
        width, height = self.root.winfo_width(), self.root.winfo_height()
        if self.root.state() == "normal" and width > 1 and height > 1:
            self.size = max(660, round(width / self.scale)), max(400, round(height / self.scale))
        layout = (*self.size, self.ratio)
        if layout != self.saved_layout:
            _write_layout(*layout)
            self.saved_layout = layout

    def _populate_places(self, tk, px, font):
        import queue
        import threading
        from tkinter.font import Font
        tree = self.shortcuts
        places = {}
        for title, path in [("내 폴더", Path.home()), ("바탕 화면", Path.home() / "Desktop"),
                            ("문서", Path.home() / "Documents"), ("다운로드", Path.home() / "Downloads")]:
            places[tree.insert("", "end", text=title)] = str(path)

        def navigate(_event):
            selection = tree.selection()
            if selection and selection[0] in places:
                self.visit(places[selection[0]])

        tree.bind("<<TreeviewSelect>>", navigate)
        if os.name != "nt":
            places[tree.insert("", "end", text="최상위")] = "/"
            return

        import ctypes
        drives = ctypes.WinDLL("kernel32").GetLogicalDrives()
        group = tree.insert("", "end", text="내 PC", open=True)
        labels = {}
        measure = Font(root=self.root, font=font).measure
        self.disk = tk.PhotoImage(master=tree, width=px(19), height=px(14))
        self.disk.put("#9faec4", to=(0, px(3), px(15), px(11)))
        self.disk.put("#556784", to=(0, px(7), px(15), px(11)))
        self.disk.put("#5ee5b6", to=(px(10), px(8), px(14), px(10)))
        for i in range(26):
            if drives & (1 << i):
                letter = chr(65 + i)
                key = tree.insert(group, "end", iid="drive-" + letter, text=f"({letter}:)", image=self.disk)
                places[key] = letter + ":/"
                labels[letter] = f"({letter}:)"

        def display(_event=None):
            # Keep the drive letter visible even when the share name is long.
            available = tree.winfo_width() - px(35) - 22
            if available <= 0:
                return
            for letter, label in labels.items():
                text = label
                if measure(label) > available:
                    prefix = label.split(" (")[0]
                    text = f"{prefix} ({letter}:)"
                    if measure(text) > available:
                        suffix = f"… ({letter}:)"
                        lo, hi = 0, len(prefix)
                        while lo < hi:
                            mid = (lo + hi + 1) // 2
                            if measure(prefix[:mid] + suffix) <= available:
                                lo = mid
                            else:
                                hi = mid - 1
                        text = prefix[:lo] + suffix if lo else f"({letter}:)"
                tree.item("drive-" + letter, text=text)

        tree.bind("<Configure>", display)
        results = queue.SimpleQueue()

        def resolve():
            for letter in tuple(labels):
                try:
                    results.put((letter, _drive_label(letter)))
                except (OSError, AttributeError):
                    continue
            results.put(None)

        def receive():
            changed = False
            while True:
                try:
                    item = results.get_nowait()
                except queue.Empty:
                    self.root.after(60, receive)
                    break
                if item is None:
                    break
                labels[item[0]] = item[1]
                changed = True
            if changed:
                display()

        threading.Thread(target=resolve, daemon=True).start()
        self.root.after(1, receive)

    def change_filter(self, item):
        self.pattern = item[1]
        self.filter_menu.config(text=item[0])
        self.refresh()

    def refresh(self):
        self.visit(self.current)

    def up(self):
        self.visit(os.path.dirname(os.path.normpath(self.current)))

    def go(self, _event=None):
        self.visit(self.address.get(), typed=True)

    def visit(self, path, *, typed=False, initial=""):
        """Do not tie up Tk on network drives. A late response cannot replace a newer view."""
        import queue
        import threading
        if not path.strip():
            self.note.set("경로를 입력하세요.")
            return
        path = os.path.normpath(os.path.join(self.current, os.path.expanduser(path.strip().strip('"'))))
        self.serial += 1
        serial = self.serial
        self.loading = True
        self.note.set("폴더를 불러오는 중…")
        self.address.set(path)
        self.name.set("")
        self.selected_name = ""
        pattern, directory = self.pattern, self.directory
        results = queue.SimpleQueue()

        def scan():
            try:
                if typed and not directory and os.path.isfile(path):
                    results.put(None)
                else:
                    results.put(_read_folder(path, pattern, directory))
            except (OSError, ValueError) as exc:
                results.put(exc)

        def receive():
            if serial != self.serial:
                return
            try:
                rows = results.get_nowait()
            except queue.Empty:
                self.root.after(24, receive)
                return
            self.loading = False
            if isinstance(rows, Exception):
                self.note.set("폴더를 열 수 없습니다. 경로와 접근 권한을 확인하세요.")
                self.address.set(self.current)
            elif rows is None:
                self.finish([path])
            else:
                self.current, self.showing_matches = path, False
                self.present(rows, initial)

        threading.Thread(target=scan, daemon=True).start()
        self.root.after(1, receive)

    def present(self, rows, initial=""):
        self.loaded = True
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        self.selection_changed()
        serial = self.serial

        def append(start=0):
            if serial != self.serial:
                return
            for path, folder in rows[start:start + 200]:
                name = os.path.basename(path)
                label = f"{Path(path).parent.name}  /  {name}" if self.showing_matches else name
                kind = "폴더" if folder else (os.path.splitext(name)[1][1:].upper() or "파일")
                key = self.tree.insert("", "end", values=(label, kind), tags=("folder",) if folder else ())
                self.rows[key] = (path, folder)
                if initial and name == initial:
                    self.tree.selection_set(key)
                    self.tree.focus(key)
                    self.tree.see(key)
            if start + 200 < len(rows):
                self.root.after(1, append, start + 200)
        append()

    def selected(self):
        return [self.rows[k] for k in self.tree.selection() if k in self.rows]

    def selection_changed(self, _event=None):
        if self.loading:
            return
        chosen = self.selected()
        self.selected_name = ", ".join(os.path.basename(p) for p, folder in chosen if not folder)
        self.name.set(self.selected_name)
        if chosen:
            self.note.set(f"{len(chosen)}개 선택" if len(chosen) > 1 else os.path.basename(chosen[0][0]))
        elif self.directory:
            self.note.set("현재 폴더를 사용하거나 등록할 폴더를 선택하세요.")
        else:
            self.note.set("Ctrl 또는 Shift로 여러 파일을 선택할 수 있습니다." if self.multiple else "파일을 선택하세요.")

    def activate(self, _event=None):
        chosen = self.selected()
        if not self.loading and len(chosen) == 1 and chosen[0][1]:
            self.visit(chosen[0][0])
        else:
            self.confirm()

    def confirm(self, _event=None):
        if self.loading:
            return
        if self.address.get() != self.current:
            self.go()
            return
        if self.name.get() and self.name.get() != self.selected_name:
            self.visit(self.name.get(), typed=True)
            return
        if not self.loaded:
            self.refresh()
            return
        chosen = self.selected()
        if self.directory:
            self.finish([chosen[0][0] if chosen else self.current])
        elif len(chosen) == 1 and chosen[0][1]:
            self.visit(chosen[0][0])
        elif not chosen or any(folder for _, folder in chosen):
            self.note.set("파일만 선택하세요.")
        else:
            self.finish([p for p, _ in chosen])

    def finish(self, paths):
        limit = self.request["maximum"]
        if limit and len(paths) > limit:
            self.note.set(f"한 번에 최대 {limit}개까지 선택할 수 있습니다.")
            return
        if not self.directory and any(not _accepts(os.path.basename(p), self.pattern) for p in paths):
            self.note.set("선택한 파일 형식과 일치하지 않습니다.")
            self.address.set(self.current)
            return
        self.result = paths
        self._save_layout()
        self.root.quit()

    def cancel(self, _event=None):
        self.result = []
        self._save_layout()
        self.root.quit()


def _main():
    if os.name == "nt":
        import ctypes
        ui = ctypes.WinDLL("user32")
        try:
            ui.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except AttributeError:
            ui.SetProcessDPIAware()
    import tkinter as tk
    request = json.load(sys.stdin.buffer)
    root = tk.Tk()
    root.withdraw()
    try:
        browser = _Browser(root, request)
        root.update_idletasks()
        _dark_caption(root)
        root.deiconify()
        root.lift()
        browser.tree.focus_set()
        root.mainloop()
        sys.stdout.buffer.write(json.dumps(browser.result).encode("ascii"))
    finally:
        root.destroy()


if __name__ == "__main__" and sys.argv[1:] == ["--choose"]:
    _main()
