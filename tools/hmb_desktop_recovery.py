"""Restore the official Windows Desktop from the HMB launcher's verified host."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
from tempfile import mkdtemp
from xml.etree import ElementTree


VENDOR = "ai.griptape.nodes.desktop"
EXECUTABLE = "griptape-nodes-desktop.exe"
INVENTORY = "hmb-recovery-inventory.json"
STOCK_ENTRY = "hmb-recovery-stock-entry.html"
STOCK_TARGET = "resources/engine-bundle/python/Lib/site-packages/griptape_nodes_editor_dist/editor/index-editor.html"
HELPER = "hmb_start_desktop.py"
SHA256 = re.compile(r"[0-9a-f]{64}")
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,19})(?:\.(?:0|[1-9][0-9]{0,19})){2}")
RESERVED_WINDOWS_NAME = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?", re.I)
EXCLUDED = frozenset(name.casefold() for name in (
    INVENTORY, STOCK_ENTRY, HELPER, "Start-HMB.cmd", "hmb-host.json",
    "Squirrel.exe", "Update.exe", "griptape-nodes-desktop_ExecutionStub.exe",
))


def _path_info(path: Path, *, directory: bool = False, missing: bool = False):
    if not path.is_absolute() or path.resolve() != path:
        raise ValueError(f"Desktop recovery path is redirected: {path}")
    try:
        info = path.lstat()
    except FileNotFoundError:
        if missing:
            return None
        raise
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Desktop recovery path is not a plain {'directory' if directory else 'file'}: {path}")
    return info


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _unique_pairs(pairs):
    result = {}
    seen = set()
    for name, value in pairs:
        key = name.casefold()
        if key in seen:
            raise ValueError(f"Desktop recovery inventory contains a repeated name: {name}")
        seen.add(key)
        result[name] = value
    return result


def _member(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if (not path.parts or path.is_absolute() or path.as_posix() != name
            or any(part in {".", ".."} or part.endswith((".", " ")) or RESERVED_WINDOWS_NAME.fullmatch(part)
                   for part in path.parts)
            or any(char in '<>:"\\|?*' or ord(char) < 32 for char in name)
            or path.parts[0].casefold() in EXCLUDED
            or path.name.casefold().startswith("index-hmb-rodong-")):
        raise ValueError(f"Invalid stock Desktop member: {name}")
    return path


def _approved_source(gold: Path, expected: dict[str, str]) -> tuple[dict[str, str], Path, str, bytes]:
    if not all(isinstance(name, str) and isinstance(value, str) and SHA256.fullmatch(value)
               for name, value in expected.items()):
        raise ValueError("The Desktop recovery approval contains an invalid digest.")
    path = gold / INVENTORY
    info = _path_info(path)
    if info.st_size > 32 * 1024 * 1024:
        raise ValueError("Desktop recovery inventory exceeds the size limit.")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected.get(INVENTORY):
        raise ValueError("The approved Desktop recovery inventory changed.")
    record = json.loads(raw, object_pairs_hook=_unique_pairs)
    if (not isinstance(record, dict) or record.get("schema") != "hmb-desktop-recovery-inventory"
            or type(record.get("version")) is not int
            or record["version"] != 1 or record.get("stock_entry") != {"file": STOCK_ENTRY, "target": STOCK_TARGET}
            or not isinstance(record.get("files"), dict)):
        raise ValueError("Unrecognized Desktop recovery inventory.")
    files = record["files"]
    required = {EXECUTABLE, "sq.version", STOCK_TARGET, "resources/app.asar",
                "resources/engine-bundle/python/python.exe"}
    if not required <= files.keys():
        raise ValueError("The reviewed Desktop inventory is incomplete.")
    for name, digest in files.items():
        _member(name)
        if not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise ValueError(f"Invalid stock Desktop file digest: {name}")
    for name, digest in expected.items():
        if name.startswith("current/") and files.get(name.removeprefix("current/")) != digest:
            raise ValueError(f"The approved Desktop recovery core differs: {name}")
    stock = gold / STOCK_ENTRY
    helper = gold / HELPER
    _path_info(stock)
    if _digest(stock) != files[STOCK_TARGET]:
        raise ValueError("The approved stock Editor entry changed.")
    if _path_info(helper).st_size > 1024 * 1024:
        raise ValueError("The approved Desktop recovery helper exceeds the size limit.")
    helper_code = helper.read_bytes()
    if sha256(helper_code).hexdigest() != expected.get(HELPER):
        raise ValueError("The approved Desktop recovery helper changed.")
    if STOCK_ENTRY in expected and expected[STOCK_ENTRY] != files[STOCK_TARGET]:
        raise ValueError("The approved stock Editor entry differs from the inventory.")
    manifest = gold / "sq.version"
    _path_info(manifest)
    version = _stock_version(manifest)
    # This module also runs standalone from a private host. Older versions can
    # still be inspected and backed up, but must not be recovery targets.
    if version not in ("0.34.0", "0.35.0"):
        raise ValueError("The recovery target is not a supported Desktop release.")
    return files, stock, version, helper_code


def _stock_version(path: Path) -> str:
    with path.open("rb") as stream:
        raw = stream.read(64 * 1024 + 1)
    if len(raw) > 64 * 1024 or b"<!DOCTYPE" in raw.upper():
        raise ValueError("Invalid stock Desktop manifest document.")
    try:
        metadata = ElementTree.fromstring(raw).find("{*}metadata")
    except ElementTree.ParseError as exc:
        raise ValueError("Invalid stock Desktop manifest document.") from exc
    if (metadata is None or metadata.findtext("{*}id") != VENDOR
            or metadata.findtext("{*}rid") != "win-x64" or metadata.findtext("{*}channel") != "win-x64-stable"
            or metadata.findtext("{*}mainExe") != EXECUTABLE):
        raise ValueError("Only the reviewed Windows Stable Desktop is recoverable.")
    version = metadata.findtext("{*}version", "")
    if not VERSION.fullmatch(version):
        raise ValueError("The approved Desktop recovery version is invalid.")
    return version


def _stage(gold: Path, stock: Path, files: dict[str, str], staged: Path) -> None:
    staged.mkdir()
    for name, digest in files.items():
        source = stock if name == STOCK_TARGET else gold / name
        _path_info(source)
        target = staged / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        if _digest(target) != digest:
            raise ValueError(f"The approved Desktop recovery file changed: {name}")


def _token(info):
    return None if info is None else (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def _receipt(path: Path, proof: dict, status: str) -> None:
    detail = dict(proof, status=status)
    temporary = path.with_name("receipt.pending.json")
    with temporary.open("w", encoding="utf-8", newline="\n") as output:
        output.write(json.dumps(detail, indent=2) + "\n")
        output.flush()
        os.fsync(output.fileno())
    temporary.replace(path)


@contextmanager
def _exclusive_recovery(vendor: Path):
    path = vendor / ".hmb-recovery.lock"
    _path_info(path, missing=True)
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            lock = lambda: msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            lock = lambda: fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            lock()
        except OSError as exc:
            raise ValueError("Another Desktop recovery is already in progress.") from exc
        yield  # The operating system releases the lock when the handle closes.


def recover_desktop(gold: Path, current: Path, pending: tuple[Path, ...], expected_core: dict[str, str],
                    *, before_switch=None, after_switch=None) -> dict:
    """Apply an explicitly authorized recovery with a same-volume backup.

    The caller owns user consent and Windows protocol verification. This
    transaction never launches an app, changes protocol keys, or removes backups.
    Optional callbacks can check and verify a coordinated install before commit.
    """
    local = Path(os.environ["LOCALAPPDATA"]).absolute()
    vendor = local / VENDOR
    if current != vendor / "current" or gold.is_relative_to(vendor):
        raise ValueError("Desktop recovery requires the canonical Windows app directory and an independent HMB host.")
    _path_info(vendor, directory=True)
    _path_info(gold, directory=True)
    _path_info(vendor / EXECUTABLE)
    _path_info(vendor / "Update.exe")
    files, stock, version, helper_code = _approved_source(gold, expected_core)
    helper = str(gold / HELPER)
    flags = {"__name__": "_hmb_verified_host", "__file__": helper}
    exec(compile(helper_code, helper, "exec"), flags)
    with _exclusive_recovery(vendor):
        return _recover_locked(gold, current, pending, expected_core, files, stock, version, flags,
                               before_switch, after_switch)


def _recover_locked(gold, current, pending, expected_core, files, stock, version, flags, before_switch, after_switch):
    vendor = current.parent
    original = _token(_path_info(current, directory=True, missing=True))
    packages = vendor / "packages"
    _path_info(packages, directory=True, missing=True)
    for package in pending:
        if package.parent != packages or not package.name.endswith("-full.nupkg"):
            raise ValueError("A pending update is outside the canonical Desktop cache.")
        _path_info(package)
    if len(set(pending)) != len(pending):
        raise ValueError("The Desktop recovery package list contains a duplicate.")

    current_pending = flags["pending_desktop_updates"]
    if tuple(current_pending(current, approved_version=version)) != pending:
        raise ValueError("The pending Desktop update list changed after confirmation.")
    snapshots = {path: _token(_path_info(path)) for path in pending}
    backup = Path(mkdtemp(prefix=".hmb-recovery-", dir=vendor))
    staged = backup / "staged-current"
    previous = backup / "previous-current"
    held = backup / "pending-packages"
    proof_path = backup / "receipt.json"
    held.mkdir()
    proof = {
        "schema": "hmb-desktop-recovery-receipt", "version": 1,
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "approved_desktop": version, "inventory_sha256": expected_core[INVENTORY],
        "current": str(current), "previous_current": str(previous) if original else None,
        "staged_current": str(staged), "backup": str(backup), "receipt": str(proof_path),
        "files": len(files),
        "pending_packages": [
            {"original": str(path), "backup": str(held / path.name), "sha256": _digest(path)}
            for path in pending
        ],
    }
    moved_packages = []
    moved_original = moved_recovered = False
    try:
        _receipt(proof_path, proof, "staging")
        _stage(gold, stock, files, staged)
        staged_info = _token(_path_info(staged, directory=True))
        if _stock_version(staged / "sq.version") != version:
            raise ValueError("The staged Desktop version differs from the approval.")
        flags["ensure_desktop_closed"]()
        if before_switch:
            before_switch()
        if (_token(_path_info(current, directory=True, missing=True)) != original
                or tuple(current_pending(current, approved_version=version)) != pending
                or any(_token(_path_info(path)) != before for path, before in snapshots.items())):
            raise ValueError("Desktop or its cached updates changed while recovery was staged.")
        _receipt(proof_path, proof, "switching")
        for path in pending:
            target = held / path.name
            path.rename(target)
            moved_packages.append((path, target))
        if original:
            current.rename(previous)
            moved_original = True
        staged.rename(current)
        moved_recovered = True
        if (_token(_path_info(current, directory=True)) != staged_info
                or _stock_version(current / "sq.version") != version
                or current_pending(current, approved_version=version)):
            raise ValueError("The restored Desktop or its update cache differs from the verified staging.")
        with after_switch(proof) if after_switch else nullcontext():
            _receipt(proof_path, proof, "recovered")
        return {**proof, "status": "recovered"}
    except BaseException:
        try:
            if moved_recovered:
                current.rename(staged)
            if moved_original:
                previous.rename(current)
            for path, target in reversed(moved_packages):
                target.rename(path)
            _receipt(proof_path, proof, "rolled_back")
        except BaseException as rollback:
            raise RuntimeError(f"Desktop recovery rollback could not finish. Backup retained at {backup}") from rollback
        raise
