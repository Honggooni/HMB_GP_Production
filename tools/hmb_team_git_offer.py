"""Windows Team enrollment and one-shot handoff from a successful HMB Git Update."""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess


REGISTRY_KEY = r"SOFTWARE\HMB_GP_Production\TeamDesktopOffer"


def machine_enrollment():
    """Only an administrator can opt in a Team PC and publish its current release pin."""
    if os.name != "nt":
        return None
    import winreg
    from ctypes import create_unicode_buffer, windll

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_KEY, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            python, python_type = winreg.QueryValueEx(key, "ExternalPython")
            pin, pin_type = winreg.QueryValueEx(key, "ApprovalSha256")
    except FileNotFoundError:
        return None
    if (python_type != winreg.REG_SZ or pin_type != winreg.REG_SZ
            or not re.fullmatch("[0-9a-f]{64}", pin)):
        raise ValueError("Invalid administrator Team Desktop enrollment.")
    python = Path(python)
    if (not python.is_absolute() or python.anchor.startswith("\\\\") or python.resolve(strict=True) != python
            or python.name.casefold() not in {"python.exe", "pythonw.exe"} or not python.is_file()):
        raise ValueError("The administrator must provision an external Windows Python executable.")
    folder = create_unicode_buffer(32768)
    if windll.shell32.SHGetFolderPathW(None, 0x23, None, 0, folder) != 0:  # CSIDL_COMMON_APPDATA
        raise OSError("Could not locate the machine policy directory.")
    return python, pin, Path(folder.value)


def enrollment_files(program_data: Path, pin: str):
    directory = program_data / "GriptapeNodes/HMB-Team" / pin
    return directory / "approval.json", directory / "team-manifest.json"


def _start_in_desktop_shell(python: Path, arguments: list[str], directory: Path) -> None:
    # Desktop may terminate its complete Engine process tree during normal Quit.
    # Ask the already-running interactive Explorer to start the unprivileged
    # updater. No task, service, persistent process, or Desktop child is needed.
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    dispatch = """
$ErrorActionPreference = 'Stop'
$hwnd = 0
$shell = New-Object -ComObject Shell.Application
$desktop = $shell.Windows().FindWindowSW(0, 0, 8, [ref]$hwnd, 1)
if (-not $desktop -or $desktop.FullName -ine (Join-Path $env:SystemRoot 'explorer.exe')) {
    throw 'The interactive Windows desktop is unavailable.'
}
$desktop.Document.Application.ShellExecute($env:HMB_OFFER_PYTHON, $env:HMB_OFFER_ARGUMENTS,
                                            $env:HMB_OFFER_DIRECTORY, 'open', 0)
"""
    subprocess.run([str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", dispatch],
                   env={**os.environ, "HMB_OFFER_PYTHON": str(python),
                        "HMB_OFFER_ARGUMENTS": subprocess.list2cmdline(arguments),
                        "HMB_OFFER_DIRECTORY": str(directory)},
                   stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)


def launch(library: Path) -> None:
    enrollment = machine_enrollment()
    if enrollment is None:
        return
    python, pin, program_data = enrollment
    approval, manifest = enrollment_files(program_data, pin)
    # The child verifies the exact approval, manifest, policy, checkout and Desktop
    # before showing anything. Missing IT staging has no UI or background process.
    if not all(path.is_file() for path in (approval, manifest, program_data / "GriptapeNodes/policy.json")):
        return
    local = Path(os.environ["LOCALAPPDATA"])
    if python.is_relative_to(library) or python.is_relative_to(local / "ai.griptape.nodes.desktop"):
        raise ValueError("The Team updater interpreter must be outside the checkout and Desktop installation.")
    script = library / "tools/hmb_team_managed_update.py"
    if script.resolve(strict=True) != script:
        raise ValueError("The Team updater script is redirected.")
    # -I excludes current-directory, user site and PYTHONPATH imports. Add only the
    # checkout's exact tools directory, as required by the existing managed CLI.
    runner = ("import pathlib,runpy,sys;sys.argv=sys.argv[1:];"
              "sys.path.insert(0,str(pathlib.Path(sys.argv[0]).parent));"
              "runpy.run_path(sys.argv[0],run_name='__main__')")
    _start_in_desktop_shell(python, ["-I", "-B", "-X", "utf8", "-c", runner, str(script),
                                    "--after-git-update", "--library", str(library)], library)
