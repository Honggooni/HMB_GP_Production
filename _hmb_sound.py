"""Project-confined sound catalog and immutable Shot sound snapshots.

This module does not invoke a model, move source files, or create project folders.
The caller proves the retained publisher/edge. A snapshot is data, not a signed
authorization; execution additionally verifies each selected original's bytes.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import logging
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess
import tempfile
import threading
import wave
import weakref
from collections import OrderedDict
from typing import Any, Callable
from uuid import NAMESPACE_URL, UUID, uuid5

from _hmb_project import PRODUCTION_PROJECTS_ROOT, production_project_path_identity, relocate_production_projects_path, resolve_project_drive_path

SCHEMA = "hmb-sound-library-snapshot"
VERSION = 1
ROLES = ("Dialogue", "SFX", "Ambience", "Music")
DEFAULT_ROLE = "Dialogue"
PURPOSES = ("reference", "mix", "both")
EXTENSIONS = frozenset({".wav", ".mp3", ".flac", ".m4a", ".aac", ".aif", ".aiff", ".ogg"})
REFERENCE_EXTENSIONS = frozenset({".wav", ".mp3"})
MAX_TRACKS = 64
MAX_SPEAKER_BINDINGS = 64
MAX_CATALOG_FILES = 20000
MAX_SOURCE_BYTES = 1024 * 1024 * 1024
DEFAULT_PROJECTS_ROOT = PRODUCTION_PROJECTS_ROOT
_CATALOG_LOCK = threading.RLock()
_CATALOG_FLIGHTS: dict[tuple[str, str], dict] = {}
_SESSION_CATALOGS: dict[tuple[str, str], SoundCatalog] = {}
_SESSION_FAILURES: dict[tuple[str, str], str] = {}
_DISCOVERED_PROJECTS: dict[str, list[dict]] = {}
_PROJECT_ALIASES: dict[str, str] = {}
_SITE_PREFIX = re.compile(r"^site:(site-[0-9a-f]{32})/")
_PROBE_LOCK = threading.RLock()
_PREPARED_INFO: OrderedDict[tuple, dict] = OrderedDict()
_PROBE_FLIGHTS: dict[tuple, dict] = {}


class SoundError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class SoundPreparingError(SoundError):
    hmb_sound_preparing = True

    def __init__(self):
        super().__init__("SOUND_PREPARING", "선택한 사운드 원본을 준비 중입니다. 준비가 끝난 뒤 실행합니다.")


class SoundCatalog(list):
    """List-compatible media inventory with the directories seen in that scan."""
    folders: list[str]
    needs_refresh = False


def _text(value: Any, maximum: int = 4096, *, literal: bool = False) -> str:
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > maximum or "\x00" in value:
        raise SoundError("SOUND_INVALID_DATA", "사운드 입력 형식이나 길이를 확인하세요.")
    return value if literal else value.strip()


def _number(value: Any, default: float = 0, *, low: float = 0, high: float = 86400) -> float:
    if value is None:
        value = default
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not low <= value <= high:
        raise SoundError("SOUND_INVALID_TIMING", "사운드의 시작·사용 구간·볼륨 값을 확인하세요.")
    return float(value)


def _boolean(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if type(value) is not bool:
        raise SoundError("SOUND_INVALID_DATA", "사운드 사용 설정이 올바르지 않습니다.")
    return value


def project_uid(root: Path) -> str:
    identity = str(production_project_path_identity(absolute_path(root))).replace("\\", "/").casefold()
    return str(uuid5(NAMESPACE_URL, "hmb-sound-project:" + identity))


def absolute_path(value: str | Path) -> Path:
    """Normalize authored absolute spelling without opening an SMB path."""
    return Path(os.path.abspath(os.path.normpath(os.fspath(value))))


def sound_project_path(value: str | Path) -> Path:
    """Read old headquarters spellings on the current mapped project drive."""
    return absolute_path(relocate_production_projects_path(value))


def _resolve_sound_project_path(path: Path) -> Path:
    resolved = resolve_project_drive_path(path)
    if path.is_relative_to(Path(DEFAULT_PROJECTS_ROOT)) and resolved != path:
        raise SoundError("SOUND_SOURCE_OUTSIDE_PROJECT", "P: 프로젝트의 실제 사운드 폴더를 확인하세요.")
    return resolved


def source_uid(root: Path, relative_path: str) -> str:
    return "sound:" + hashlib.sha256((project_uid(root) + "\n" + relative_path.casefold()).encode("utf-8")).hexdigest()


def _reject_reparse_path(path: Path) -> None:
    """Inspect authored components before resolve can hide a link/junction."""
    current = path.absolute()
    while current.name:
        try:
            info = current.lstat()
        except OSError:
            # A saved offline project remains authoring data. Actual execution
            # separately requires a readable file and its exact selected hash.
            pass
        else:
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
                raise SoundError("SOUND_SOURCE_OUTSIDE_PROJECT", "링크·정션 대신 프로젝트 안의 실제 음원 폴더를 선택하세요.")
        current = current.parent


def _audio_location(root: Path, relative: str, profile: dict | None = None) -> tuple[Path, str]:
    root = sound_project_path(root)
    match = _SITE_PREFIX.match(relative) if isinstance(relative, str) else None
    if not match:
        return root, relative
    if profile is None:
        from _hmb_image_asset_sites import get_site_settings
        profile = get_site_settings(root, "sound")
    link = next((item for item in profile["links"] if item["id"] == match[1]), None)
    if link is None:
        raise SoundError("SOUND_FOLDER_DISCONNECTED", "이 음원의 등록 폴더를 다시 연결하세요.")
    return Path(relocate_production_projects_path(link["root"])), relative[match.end():]


def _join_audio_path(root: Path, relative: str) -> Path:
    """Pure lexical join for already cataloged presentation; no file reads."""
    if not isinstance(relative, str):
        raise SoundError("SOUND_SOURCE_OUTSIDE_PROJECT", "프로젝트 사운드 폴더 안의 음원을 선택하세요.")
    relative = relative.replace("\\", "/")
    if not relative or relative.startswith("/") or ":" in relative or any(p in {"", ".", ".."} for p in relative.split("/")):
        raise SoundError("SOUND_SOURCE_OUTSIDE_PROJECT", "프로젝트 사운드 폴더 안의 음원을 선택하세요.")
    path = root.joinpath(*relative.split("/"))
    if path.suffix.casefold() not in EXTENSIONS:
        raise SoundError("SOUND_SOURCE_OUTSIDE_PROJECT", "프로젝트 사운드 폴더 안의 지원 음원을 선택하세요.")
    return path


def relative_audio_path(root: Path, relative: str, profile: dict | None = None) -> Path:
    return _join_audio_path(*_audio_location(root, relative, profile))


def _source_path(root: Path, relative: str) -> Path:
    project = sound_project_path(root)
    site = _SITE_PREFIX.match(relative) if isinstance(relative, str) else None
    root, relative = _audio_location(project, relative)
    if site:
        from _hmb_image_asset_sites import verify_folder_identity
        verify_folder_identity(root, project, site[1])
    path = _join_audio_path(root, relative)
    _reject_reparse_path(path)
    resolved, boundary = _resolve_sound_project_path(path), _resolve_sound_project_path(root)
    if not resolved.is_relative_to(boundary) or resolved.suffix.casefold() not in EXTENSIONS:
        raise SoundError("SOUND_SOURCE_OUTSIDE_PROJECT", "프로젝트 사운드 폴더 안의 지원 음원을 선택하세요.")
    return resolved


def media_signature(path: Path) -> str:
    try:
        before = path.stat()
        if not path.is_file() or not 0 < before.st_size <= MAX_SOURCE_BYTES:
            raise OSError()
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            for part in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(part)
            finished = os.fstat(stream.fileno())
        after = path.stat()
        facts = lambda item: (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns)
        if not facts(before) == facts(opened) == facts(finished) == facts(after):
            raise OSError()
        return digest.hexdigest()
    except OSError:
        raise SoundError("SOUND_SOURCE_UNAVAILABLE", "선택한 음원을 읽을 수 없거나 읽는 동안 변경되었습니다. 사운드 목록을 새로고침하세요.") from None


def probe_sound(path: Path) -> dict[str, Any]:
    try:
        if path.suffix.casefold() == ".wav":
            try:
                wav = wave.open(str(path), "rb")
            except (wave.Error, EOFError):
                # The installed FFmpeg supports additional WAV encodings.
                pass
            else:
                with wav:
                    frames, rate, channels = wav.getnframes(), wav.getframerate(), wav.getnchannels()
                    if frames < 1 or rate < 1 or channels < 1:
                        raise ValueError("Invalid PCM format")
                    wav.setpos(frames - 1)
                    if len(wav.readframes(1)) != channels * wav.getsampwidth():
                        raise ValueError("Incomplete PCM data")
                    return {"duration_seconds": _number(frames / rate, low=0.000001),
                            "sample_rate": rate, "channels": channels}
        from _hmb_video_tools import _find_ffmpeg, _find_ffprobe
        ffmpeg = _find_ffmpeg()
        try:
            probe = _find_ffprobe(ffmpeg)
        except (OSError, ValueError):
            probe = None
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if probe:
            completed = subprocess.run([str(probe), "-v", "error", "-protocol_whitelist", "file,pipe", "-show_format", "-show_streams", "-of", "json", str(path)],
                capture_output=True, timeout=20, check=True, creationflags=flags)
            data = json.loads(completed.stdout)
            audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
            if not audio:
                raise ValueError()
            duration = float(audio.get("duration") or data.get("format", {}).get("duration") or 0)
            return {"duration_seconds": _number(duration, low=0.000001), "sample_rate": int(audio.get("sample_rate") or 0), "channels": int(audio.get("channels") or 0)}
        completed = subprocess.run([str(ffmpeg), "-nostdin", "-hide_banner", "-protocol_whitelist", "file,pipe", "-i", str(path)],
            capture_output=True, timeout=20, creationflags=flags)
        log = completed.stderr.decode("utf-8", "replace")
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", log)
        if "Audio:" not in log or not match:
            raise ValueError()
        hours, minutes, seconds = map(float, match.groups())
        return {"duration_seconds": _number(hours * 3600 + minutes * 60 + seconds, low=0.000001), "sample_rate": 0, "channels": 0}
    except SoundError:
        raise
    except Exception:
        raise SoundError("SOUND_DECODE_UNAVAILABLE", "음원 길이·오디오 스트림을 확인하지 못했습니다. 파일 형식과 로컬 FFmpeg를 확인하세요.") from None


def known_sound_projects(projects_root: str | Path) -> list[dict]:
    with _CATALOG_LOCK:
        return copy.deepcopy(_DISCOVERED_PROJECTS.get(str(sound_project_path(projects_root)).casefold(), []))


def discover_sound_projects(projects_root: str | Path = DEFAULT_PROJECTS_ROOT, *, refresh: bool = False) -> list[dict[str, str]]:
    requested = sound_project_path(projects_root)
    key = str(requested).casefold()
    with _CATALOG_LOCK:
        if not refresh and key in _DISCOVERED_PROJECTS:
            return copy.deepcopy(_DISCOVERED_PROJECTS[key])
    _reject_reparse_path(requested)
    try:
        root = _resolve_sound_project_path(requested)
        result = [{"project_id": child.name, "project_root": str(child / "Ai_Ct_audio").replace("\\", "/"),
                   "project_uid": project_uid(child / "Ai_Ct_audio")}
            for child in sorted(root.iterdir(), key=lambda p: p.name.casefold())
            if child.is_dir() and not child.is_symlink() and (child / "Ai_Ct_audio").is_dir()
            and resolve_project_drive_path(child / "Ai_Ct_audio").is_relative_to(root)]
        with _CATALOG_LOCK:
            _DISCOVERED_PROJECTS[key] = _DISCOVERED_PROJECTS[str(root).casefold()] = result
            for item in result:
                authored = requested / item["project_id"] / "Ai_Ct_audio"
                _PROJECT_ALIASES[str(authored).casefold()] = str(absolute_path(item["project_root"])).casefold()
        return copy.deepcopy(result)
    except OSError:
        raise SoundError("SOUND_PROJECT_ROOT_UNAVAILABLE", "프로젝트 공유 경로에 연결할 수 없습니다. 사운드 폴더와 네트워크 연결을 확인하세요.") from None


def _sound_folder_view(catalog: SoundCatalog, relative: str, include_assets: bool) -> tuple:
    """Compare only entries actually enumerated by a one-directory browse."""
    prefix = relative + "/" if relative else ""
    children = frozenset(name for name in catalog.folders
                         if name.startswith(prefix) and "/" not in name[len(prefix):])
    files = None
    if include_assets:
        files = frozenset((row["relative_path"], row["size"], row["mtime_ns"]) for row in catalog
                          if row["relative_path"].rpartition("/")[0] == relative)
    return (not relative or relative in catalog.folders), children, files


def _observe_sound_folder(root: Path, canonical: Path, site_id: str, relative: str, rows: SoundCatalog,
                          *, include_assets: bool) -> None:
    # The caller has verified the directory itself. A partial browse cannot
    # replace a recursive inventory or certify recovery of unrelated folders.
    _, children, files = _sound_folder_view(rows, relative, include_assets)
    observation = (True, children, files)
    # A failed or unfinished full scan may only have the authored key.
    keys = {(str(absolute_path(root)).casefold(), site_id), (str(canonical).casefold(), site_id)}
    with _CATALOG_LOCK:
        for key in keys:
            previous = _SESSION_CATALOGS.get(key)
            failure = _SESSION_FAILURES.pop(key, None)
            if previous is not None and (failure is not None
                                         or _sound_folder_view(previous, relative, include_assets) != observation):
                # Keep the last complete linked-site inventory for the existing
                # warning fallback if a subsequent recursive read fails.
                previous.needs_refresh = True
            job = _CATALOG_FLIGHTS.get(key)
            if job is not None:
                job["observations"][relative] = observation


def _read_sound_folder(root: Path, previous_assets: list[dict], refresh: bool,
                       project: Path | None = None, site_id: str = "") -> SoundCatalog:
    key = (str(absolute_path(root)).casefold(), site_id)
    with _CATALOG_LOCK:
        if not site_id:
            key = (_PROJECT_ALIASES.get(key[0], key[0]), "")
        if not refresh and key in _SESSION_FAILURES:
            raise SoundError("SOUND_SCAN_INCOMPLETE", _SESSION_FAILURES[key])
        if not refresh and key in _SESSION_CATALOGS and not _SESSION_CATALOGS[key].needs_refresh:
            return _SESSION_CATALOGS[key]
        job = _CATALOG_FLIGHTS.get(key)
        owner = job is None
        if owner:
            job = {"done": threading.Event(), "result": None, "error": None, "observations": {}}
            _CATALOG_FLIGHTS[key] = job
    if not owner:
        if not job["done"].wait(30):
            raise SoundError("SOUND_SCAN_INCOMPLETE", "사운드 목록 확인이 지연되고 있습니다. 기존 목록을 보존했습니다.")
        if job["error"] is not None:
            raise job["error"]
        return job["result"]

    def read() -> SoundCatalog:
        _reject_reparse_path(root)
        if site_id:
            from _hmb_image_asset_sites import verify_folder_identity
            verify_folder_identity(root, project, site_id)
        canonical = _resolve_sound_project_path(root)
        if not canonical.is_dir():
            raise SoundError("SOUND_PROJECT_ROOT_UNAVAILABLE", "선택한 사운드 폴더와 연결을 확인하세요.")
        result = _scan_sound_inventory(canonical, previous_assets)
        result.warnings = []
        result.canonical_root = canonical
        return result

    try:
        for attempt in range(2):
            failure = None
            try:
                result = read()
            except (SoundError, OSError, ValueError) as exc:
                failure = exc
            with _CATALOG_LOCK:
                # A newer folder browse may have finished after the recursive
                # worker already passed that directory. Retry only on conflict;
                # all concurrent All Sounds readers stay on this same flight.
                observed = job["observations"]
                if observed and (failure is not None or any(
                        _sound_folder_view(result, name, view[2] is not None) != view
                        for name, view in observed.items())):
                    observed.clear()
                    if not attempt:
                        continue
                    _CATALOG_FLIGHTS.pop(key, None)
                    raise SoundError("SOUND_SCAN_INCOMPLETE", "사운드 목록이 확인 중 변경되었습니다. 다시 확인하세요.")
                if failure is not None:
                    _SESSION_FAILURES[key] = str(failure)
                    _CATALOG_FLIGHTS.pop(key, None)
                    raise failure
                canonical_key = (str(result.canonical_root).casefold(), site_id)
                _SESSION_CATALOGS[key] = _SESSION_CATALOGS[canonical_key] = result
                _SESSION_FAILURES.pop(key, None)
                _SESSION_FAILURES.pop(canonical_key, None)
                job["result"] = result
                _CATALOG_FLIGHTS.pop(key, None)
                return result
    except BaseException as exc:
        job["error"] = exc
        raise
    finally:
        with _CATALOG_LOCK:
            if _CATALOG_FLIGHTS.get(key) is job:
                _CATALOG_FLIGHTS.pop(key)
            job["done"].set()


def scan_sound_project(project_root: str | Path, *, previous_assets: list[dict] | None = None,
                       refresh: bool = True, profile: dict | None = None) -> SoundCatalog:
    root = sound_project_path(project_root)
    if root.name.casefold() != "ai_ct_audio":
        raise SoundError("SOUND_PROJECT_ROOT_UNAVAILABLE", "선택한 프로젝트의 Ai_Ct_audio 폴더를 확인하세요.")
    base = _read_sound_folder(root, previous_assets or [], refresh)
    result = SoundCatalog(dict(row) for row in base)
    result.canonical_root = base.canonical_root
    result.folders = list(base.folders)
    result.warnings = list(base.warnings)
    for site in (profile or {}).get("links", []):
        prefix = "site:" + site["id"]
        folder = Path(relocate_production_projects_path(site["root"]))
        try:
            inventory = _read_sound_folder(folder, [], refresh, root, site["id"])
        except (SoundError, OSError, ValueError) as exc:
            result.warnings.append(f"{site['label']} · {exc}")
            with _CATALOG_LOCK:
                inventory = _SESSION_CATALOGS.get((str(absolute_path(folder)).casefold(), site["id"]))
            if inventory is None:
                continue
        if len(result) + len(inventory) > MAX_CATALOG_FILES:
            raise SoundError("SOUND_CATALOG_LIMIT", "연결된 사운드 목록의 파일 수가 한도를 초과했습니다.")
        result.warnings.extend(f"{site['label']} · {warning}" for warning in inventory.warnings)
        result.folders.append(prefix)
        result.folders.extend(prefix + "/" + item for item in inventory.folders)
        uid = project_uid(base.canonical_root)
        for row in inventory:
            relative = prefix + "/" + row["relative_path"]
            identity = hashlib.sha256((uid + "\n" + relative.casefold()).encode()).hexdigest()
            result.append({**row, "relative_path": relative, "source_uid": "sound:" + identity})
    return result


def start_sound_catalog_warmup(stop: threading.Event, projects_root: str | Path = DEFAULT_PROJECTS_ROOT):
    def prepare():
        if stop.is_set():
            return
        try:
            discover_sound_projects(projects_root)
        except SoundError as exc:
            logging.getLogger(__name__).warning("Sound catalog discovery: %s", exc)

    worker = threading.Thread(target=prepare, name="HMBSoundCatalogWarmup", daemon=True)
    worker.start()
    return worker


def browse_sound_folder(project_root: str | Path, folder: str | None, *, profile: dict, refresh: bool) -> SoundCatalog:
    """Discover top-level folders or read the files and subfolders in one selection."""
    if folder == "":  # The user explicitly requested All Sounds.
        return scan_sound_project(project_root, profile=profile, refresh=refresh)
    root = sound_project_path(project_root)
    if root.name.casefold() != "ai_ct_audio":
        raise SoundError("SOUND_PROJECT_ROOT_UNAVAILABLE", "선택한 프로젝트의 Ai_Ct_audio 폴더를 확인하세요.")
    _reject_reparse_path(root)
    canonical = _resolve_sound_project_path(root)
    source, relative = _audio_location(canonical, folder + "/", profile) if folder is not None else (canonical, "")
    site = _SITE_PREFIX.match(folder + "/") if folder is not None else None
    catalog_root = source if site is not None else root
    parts = relative.rstrip("/").split("/") if relative else []
    if any(part in {"", ".", ".."} or part.casefold() == ".json" or any(c in part for c in ":\\\x00") for part in parts):
        raise SoundError("SOUND_SOURCE_OUTSIDE_PROJECT", "프로젝트 사운드 폴더를 선택하세요.")
    if site is not None:
        from _hmb_image_asset_sites import verify_folder_identity
        _reject_reparse_path(source)
        verify_folder_identity(source, root, site[1])
        source = _resolve_sound_project_path(source)
    directory = source.joinpath(*parts)
    _reject_reparse_path(directory)
    result = _scan_sound_inventory(source, [], directory=directory, recursive=False, include_assets=folder is not None)
    _observe_sound_folder(catalog_root, source, site[1] if site else "", "/".join(parts), result,
                          include_assets=folder is not None)
    result.canonical_root = canonical
    result.warnings = []
    if folder is None:
        result.folders.extend("site:" + site["id"] for site in profile["links"])
    elif site is not None:
        prefix = "site:" + site[1] + "/"
        result.folders = [prefix + name for name in result.folders]
        for row in result:
            row["relative_path"] = prefix + row["relative_path"]
            row["source_uid"] = source_uid(canonical, row["relative_path"])
    return result


def _scan_sound_inventory(root: Path, previous_assets: list[dict], *,
                          directory: Path | None = None, recursive: bool = True, include_assets: bool = True) -> SoundCatalog:
    """Presentation inventory only; execution still validates every original.

    Reuse the saved catalog rows while collecting each directory entry once.
    Never turn an inaccessible subtree into a successful partial catalog.
    """
    prior = {row.get("relative_path"): row for row in previous_assets if isinstance(row, dict)}
    assets, pending, folders = [], [root if directory is None else directory], []
    uid = project_uid(root)
    try:
        while pending:
            directory = pending.pop()
            before = directory.lstat()
            if stat.S_ISLNK(before.st_mode) or getattr(before, "st_file_attributes", 0) & 0x400:
                raise SoundError("SOUND_SOURCE_OUTSIDE_PROJECT", "사운드 폴더가 링크·정션으로 변경되었습니다.")
            children = []
            with os.scandir(directory) as entries:
                for entry in sorted(entries, key=lambda value: value.name.casefold()):
                    path = Path(entry.path)
                    if not entry.is_dir(follow_symlinks=False) and (not include_assets or path.suffix.casefold() not in EXTENSIONS):
                        continue
                    facts = entry.stat(follow_symlinks=False)
                    if stat.S_ISLNK(facts.st_mode) or getattr(facts, "st_file_attributes", 0) & 0x400:
                        continue
                    if stat.S_ISDIR(facts.st_mode):
                        if entry.name.casefold() == ".json":
                            continue
                        children.append(path)
                        folders.append(path.relative_to(root).as_posix())
                        continue
                    if not include_assets or not stat.S_ISREG(facts.st_mode) or path.suffix.casefold() not in EXTENSIONS:
                        continue
                    relative = path.relative_to(root).as_posix()
                    role = next((r for r in ROLES if r.casefold() in [p.casefold() for p in Path(relative).parts[:-1]]), "SFX")
                    row = {"source_uid": "sound:" + hashlib.sha256((uid + "\n" + relative.casefold()).encode()).hexdigest(),
                           "relative_path": relative, "name": path.stem, "role": role,
                           "extension": path.suffix.casefold(), "size": facts.st_size, "mtime_ns": facts.st_mtime_ns}
                    assets.append(dict(prior[relative]) if prior.get(relative) == row else row)
                    if len(assets) > MAX_CATALOG_FILES:
                        raise SoundError("SOUND_CATALOG_LIMIT", "사운드 파일이 너무 많습니다. 프로젝트 폴더를 나누세요.")
            after = directory.lstat()
            if (before.st_dev, before.st_ino, before.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_mtime_ns):
                raise OSError("Sound directory changed during discovery")
            if recursive:
                pending.extend(reversed(children))
    except OSError:
        raise SoundError("SOUND_SCAN_INCOMPLETE", "사운드 폴더 확인이 끝나지 않았습니다. 연결을 확인하고 새로고침하세요.") from None
    catalog = SoundCatalog(assets)
    catalog.folders = sorted(folders, key=str.casefold)
    return catalog


def _prepared_sound_info(path: Path, identity: str) -> dict[str, Any]:
    # A current full-content hash is mandatory before every cache lookup.
    # No path/mtime-only cache can authorize media or cross shot boundaries.
    key = (str(path).casefold(), identity, id(probe_sound))
    with _PROBE_LOCK:
        if key in _PREPARED_INFO:
            _PREPARED_INFO.move_to_end(key)
            return dict(_PREPARED_INFO[key])
        job = _PROBE_FLIGHTS.get(key)
        owner = job is None
        if owner:
            job = {"done": threading.Event(), "result": None, "error": None}
            _PROBE_FLIGHTS[key] = job
    if not owner:
        if not job["done"].wait(25):
            raise SoundError("SOUND_DECODE_UNAVAILABLE", "음원 정보 준비가 지연되고 있습니다. 다시 확인하세요.")
        if job["error"] is not None:
            raise job["error"]
        return dict(job["result"])
    try:
        info = probe_sound(path)
        # Publish only a result whose original is still exactly the same.
        if media_signature(path) != identity:
            raise SoundError("SOUND_SOURCE_CHANGED", "음원이 준비 중 변경되었습니다. 다시 선택하세요.")
        with _PROBE_LOCK:
            _PREPARED_INFO[key] = dict(info)
            _PREPARED_INFO.move_to_end(key)
            while len(_PREPARED_INFO) > 256:
                _PREPARED_INFO.popitem(last=False)
        job["result"] = info
        return dict(info)
    except BaseException as exc:
        job["error"] = exc
        raise
    finally:
        with _PROBE_LOCK:
            _PROBE_FLIGHTS.pop(key, None)
            job["done"].set()


def make_sound_track(root: str | Path, relative: str, *, channel_uuid: str = "", shot_uuid: str = "") -> dict[str, Any]:
    root = sound_project_path(root)
    _reject_reparse_path(root)
    root = _resolve_sound_project_path(root)
    path = _source_path(root, relative)
    identity = media_signature(path)
    info = _prepared_sound_info(path, identity)
    return _track_from_audio(root, relative, path, identity, info, channel_uuid, shot_uuid)


def _track_from_audio(root: Path, relative: str, path: Path, identity: str, info: dict,
                      channel_uuid: str, shot_uuid: str) -> dict[str, Any]:
    return {"instance_id": str(uuid5(NAMESPACE_URL, source_uid(root, relative) + "\n" + channel_uuid + "\n" + shot_uuid)),
        "source_uid": source_uid(root, relative), "relative_path": relative, "path": str(path), "media_signature": identity,
        "name": path.stem, "role": DEFAULT_ROLE, "purpose": "both" if path.suffix.casefold() in REFERENCE_EXTENSIONS else "mix",
        "transcript": "", "target": "", "in_seconds": 0.0, "out_seconds": None, "start_seconds": 0.0,
        "gain_db": 0.0, "enabled": True, "loop": False, "lipsync": False, **info,
        "channel_uuid": channel_uuid, "shot_uuid": shot_uuid}


_SOUND_RANGE_TIMES = ("start_seconds", "in_seconds", "out_seconds")


def normalize_sound_speaker_binding(value: Any) -> dict[str, str] | None:
    if not isinstance(value, dict) or value.get("kind") not in ("image", "video"):
        return None
    kind = value["kind"]
    source = value.get("source_id")
    source = source.strip() if isinstance(source, str) else ""
    if not source or len(source) > 512:
        return None
    color = value.get("color")
    return {"kind": kind, "source_id": source,
            "color": color.strip()[:64] if kind == "video" and isinstance(color, str) else ""}


def normalize_sound_speaker_bindings(value: Any) -> list[dict[str, str] | None]:
    """Keep each authored target once per scope, preserving order and explicit blanks."""
    bindings = []
    seen = set()
    for raw in (value if isinstance(value, list) else [])[:MAX_SPEAKER_BINDINGS]:
        binding = normalize_sound_speaker_binding(raw)
        if binding:
            key = (binding["kind"], binding["source_id"], binding["color"])
            if key in seen:
                continue
            seen.add(key)
        bindings.append(binding)
    return bindings


def normalize_sound_ranges(value: Any, duration: float = 86400) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not 1 <= len(value) <= 64:
        raise SoundError("SOUND_INVALID_TIMING", "음원 한 개에 1~64개 구간을 지정하세요.")
    result = []
    for item in value:
        if not isinstance(item, dict) or any(key not in item or item[key] is None for key in _SOUND_RANGE_TIMES):
            raise SoundError("SOUND_INVALID_TIMING", "샷 시작과 원본 시작·끝을 입력하세요.")
        clip = {key: _number(item[key]) for key in _SOUND_RANGE_TIMES}
        if not clip["in_seconds"] < clip["out_seconds"] <= duration + 1e-6:
            raise SoundError("SOUND_INVALID_TIMING", "음원 구간의 시작과 끝이 원본 길이 안에 있어야 합니다.")
        # Keep authored range targets, including an explicit empty selection.
        # A missing target belongs to this range and stays unassigned.
        if "speaker_bindings" in item:
            clip["speaker_bindings"] = normalize_sound_speaker_bindings(item["speaker_bindings"])
        elif "speaker_binding" in item:
            clip["speaker_binding"] = normalize_sound_speaker_binding(item["speaker_binding"])
        if isinstance(item.get("prompt"), str):
            clip["prompt"] = _text(item["prompt"], 20000, literal=True)
        result.append(clip)
    return result


def public_sound_ranges(clips: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Project timing and order without exposing saved visual source identifiers."""
    return [{"range_number": i, **{key: clip[key] for key in _SOUND_RANGE_TIMES}}
            for i, clip in enumerate(clips, 1)]


def normalize_sound_snapshot(value: Any, *, for_execution: bool = False) -> dict[str, Any]:
    if value is None or value == {} or value == "":
        return {}
    if not isinstance(value, dict) or value.get("schema") != SCHEMA or type(value.get("version")) is not int or value["version"] != VERSION:
        raise SoundError("SOUND_SNAPSHOT_INVALID", "사운드 라이브러리 연결 데이터가 올바르지 않습니다.")
    root_text = _text(value.get("project_root"))
    if not root_text or not Path(root_text).is_absolute():
        raise SoundError("SOUND_PROJECT_INVALID", "사운드 프로젝트 경로가 올바르지 않습니다.")
    root = sound_project_path(root_text)
    pid = _text(value.get("project_id"), 256)
    if root.name.casefold() != "ai_ct_audio" or not pid or root.parent.name.casefold() != pid.casefold():
        raise SoundError("SOUND_PROJECT_INVALID", "사운드 프로젝트 식별자가 일치하지 않습니다.")
    uid = _text(value.get("project_uid"), 128)
    try:
        if str(UUID(uid)) != uid:
            raise ValueError()
    except (ValueError, AttributeError):
        raise SoundError("SOUND_PROJECT_INVALID", "사운드 프로젝트 식별자가 올바르지 않습니다.") from None
    channel = _text(value.get("channel_uuid"), 128)
    revision = value.get("revision", 0)
    if type(revision) is not int or revision < 0 or revision > (1 << 53) - 1:
        raise SoundError("SOUND_SNAPSHOT_INVALID", "사운드 갱신 번호가 올바르지 않습니다.")
    tracks = value.get("tracks", [])
    if not isinstance(tracks, list) or len(tracks) > MAX_TRACKS:
        raise SoundError("SOUND_TRACK_LIMIT", "선택한 사운드 트랙 수를 확인하세요.")
    output = []
    seen = set()
    site_profile = None
    for row in tracks:
        if not isinstance(row, dict):
            raise SoundError("SOUND_SNAPSHOT_INVALID", "사운드 트랙 형식이 올바르지 않습니다.")
        relative = _text(row.get("relative_path"))
        site = _SITE_PREFIX.match(relative)
        if site:
            # Detached links remain valid authoring data. Execution always
            # resolves the current workstation's approved folder and hash.
            _join_audio_path(root, relative[site.end():])
            if site_profile is None:
                from _hmb_image_asset_sites import get_site_settings
                try:
                    site_profile = get_site_settings(root, "sound")
                except (OSError, ValueError):
                    site_profile = {"links": []}
            try:
                path = relative_audio_path(root, relative, site_profile)
            except SoundError:
                path = ""
        else:
            path = relative_audio_path(root, relative)
        identity = "sound:" + hashlib.sha256((uid + "\n" + relative.casefold()).encode("utf-8")).hexdigest()
        signature = _text(row.get("media_signature"), 64)
        instance = _text(row.get("instance_id"), 128)
        row_channel, shot = _text(row.get("channel_uuid"), 128), _text(row.get("shot_uuid"), 128)
        if row.get("source_uid") != identity or not re.fullmatch(r"[a-f0-9]{64}", signature) or not instance or instance in seen:
            raise SoundError("SOUND_SOURCE_IDENTITY_INVALID", "사운드 원본·인스턴스 식별자가 올바르지 않습니다.")
        if (row_channel and row_channel != channel) or bool(row_channel) != bool(shot):
            raise SoundError("SOUND_SHOT_MISMATCH", "사운드의 프로젝트·샷 연결이 일치하지 않습니다.")
        if not site and _text(row.get("path")) and sound_project_path(row["path"]) != path:
            raise SoundError("SOUND_SOURCE_OUTSIDE_PROJECT", "사운드 원본 경로가 프로젝트와 일치하지 않습니다.")
        role, purpose = row.get("role", DEFAULT_ROLE), row.get("purpose", "both")
        if role not in ROLES or purpose not in PURPOSES:
            raise SoundError("SOUND_ROLE_INVALID", "사운드 역할·사용 용도를 확인하세요.")
        duration = _number(row.get("duration_seconds"), low=0.000001)
        start = _number(row.get("start_seconds"))
        begin = _number(row.get("in_seconds"))
        end = None if row.get("out_seconds") is None else _number(row.get("out_seconds"))
        if begin >= duration or (end is not None and (end <= begin or end > duration + 0.05)):
            raise SoundError("SOUND_INVALID_TIMING", "사운드 사용 구간이 원본 길이 범위를 벗어났습니다.")
        seen.add(instance)
        output.append({"instance_id": instance, "source_uid": identity, "relative_path": relative, "path": str(path), "media_signature": signature,
            "name": _text(row.get("name"), 512), "role": role, "purpose": purpose, "transcript": _text(row.get("transcript"), 20000, literal=True),
            "target": _text(row.get("target"), 512), "in_seconds": begin, "out_seconds": end, "start_seconds": start,
            "gain_db": _number(row.get("gain_db"), low=-60, high=12), "enabled": _boolean(row.get("enabled"), True),
            "loop": _boolean(row.get("loop"), False), "lipsync": _boolean(None if row.get("lipsync") == "" else row.get("lipsync"), False), "duration_seconds": duration,
            "channel_uuid": row_channel, "shot_uuid": shot})
        if for_execution:
            output[-1]["lipsync"] = effective_sound_lipsync(output[-1])
        if "prompt" in row:
            output[-1]["prompt"] = _text(row["prompt"], 20000, literal=True)
        if "ranges" in row:
            output[-1]["ranges"] = normalize_sound_ranges(row["ranges"], duration)
    preparation_error = value.get("preparation_error", "")
    if preparation_error not in ("", "SOUND_PREPARATION_FAILED"):
        raise SoundError("SOUND_SNAPSHOT_INVALID", "사운드 준비 상태가 올바르지 않습니다.")
    return {"schema": SCHEMA, "version": VERSION, "project_id": pid, "project_root": str(root), "project_uid": uid,
        "channel_uuid": channel, "revision": revision, "tracks": output,
        **({"preparing": True} if _boolean(value.get("preparing"), False) else {}),
        **({"preparation_error": preparation_error} if preparation_error else {})}


def effective_sound_lipsync(track: dict[str, Any]) -> bool:
    """Reference dialogue follows its recording regardless of the old checkbox."""
    return (track.get("enabled", True) is True
            and track.get("audio_sub_type", "Apply") == "Apply"
            and track.get("role", DEFAULT_ROLE) == "Dialogue"
            and track.get("purpose", "both") in ("reference", "both")
            and not str(track.get("audio", "")).casefold().startswith("@mix"))


def resolve_sound_tracks(snapshot: Any, *, channel_uuid: str = "", shot_uuid: str = "", project_id: str = "") -> list[dict[str, Any]]:
    normalized = normalize_sound_snapshot(snapshot, for_execution=True)
    if not normalized:
        return []
    if normalized.get("preparing") is True:
        raise SoundPreparingError()
    if normalized.get("preparation_error"):
        raise SoundError("SOUND_PREPARATION_FAILED", "선택한 사운드 준비에 실패했습니다. 취소하거나 원본을 확인하고 다시 선택하세요.")
    if project_id and normalized["project_id"].casefold() != str(project_id).casefold():
        raise SoundError("SOUND_PROJECT_MISMATCH", "다른 프로젝트의 사운드를 현재 샷에 사용할 수 없습니다.")
    if channel_uuid and normalized["channel_uuid"] != channel_uuid:
        raise SoundError("SOUND_SHOT_MISMATCH", "사운드 라이브러리의 샷 연결을 확인하세요.")
    selected = [row for row in normalized["tracks"] if row["enabled"] and row["channel_uuid"] == channel_uuid and row["shot_uuid"] == shot_uuid]
    if not selected:
        return []
    declared_root = Path(normalized["project_root"])
    _reject_reparse_path(declared_root)
    root = _resolve_sound_project_path(declared_root)
    if not root.is_dir() or project_uid(root) != normalized["project_uid"]:
        raise SoundError("SOUND_PROJECT_INVALID", "사운드 프로젝트 경로·식별자가 현재 원본과 일치하지 않습니다.")
    for row in selected:
        path = _source_path(declared_root, row["relative_path"])
        if media_signature(path) != row["media_signature"]:
            raise SoundError("SOUND_SOURCE_CHANGED", "선택한 사운드 원본이 변경되었습니다. 사운드를 다시 선택하세요.")
        row["path"] = str(path)
    return copy.deepcopy(selected)


def _append_sound_clip(ffmpeg: str, clip: dict, output: wave.Wave_write) -> None:
    """Decode each selected interval exactly once, without timeline gaps or looping."""
    interval = f"atrim=start={clip['in_seconds']:.9f}"
    if clip["out_seconds"] is not None:
        interval += f":end={clip['out_seconds']:.9f}"
    filters = f"{interval},asetpts=PTS-STARTPTS,volume={clip['gain_db']:.6f}dB"
    # Bound both the WAV and the local decoder scratch space. Separate decodes
    # avoid Windows command-length limits for 64 long network paths.
    remaining = MAX_SOURCE_BYTES - 44 - output.getnframes() * 4
    if remaining < 4:
        raise SoundError("SOUND_CONCAT_LIMIT", "연결한 WAV가 사운드 파일 용량 한도를 넘습니다.")
    with tempfile.TemporaryFile() as pcm:
        try:
            subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe",
                "-i", clip["path"], "-map", "0:a:0", "-af", filters, "-ar", "48000", "-ac", "2",
                "-c:a", "pcm_s16le", "-fs", str(remaining + 1), "-f", "s16le", "pipe:1"],
                stdout=pcm, stderr=subprocess.DEVNULL, timeout=180, check=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as exc:
            raise SoundError("SOUND_CONCAT_DECODE", f"음원을 변환하지 못했습니다. {Path(clip['path']).name}") from exc
        size = pcm.seek(0, os.SEEK_END)
        if size > remaining:
            raise SoundError("SOUND_CONCAT_LIMIT", "연결한 WAV가 사운드 파일 용량 한도를 넘습니다.")
        if not size or size % 4:
            raise SoundError("SOUND_CONCAT_DECODE", "선택한 구간에서 재생할 수 있는 오디오가 없습니다.")
        pcm.seek(0)
        while block := pcm.read(1024 * 1024):
            output.writeframesraw(block)


def _discard_sound_stage(path: Path, original: os.stat_result) -> None:
    try:
        if os.path.samestat(path.lstat(), original):
            path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        logging.getLogger(__name__).warning("Could not remove the staged sound file", exc_info=True)


class PendingSoundConcatenation:
    """The node validates its candidate state before publishing this sibling file."""

    def __init__(self, stage: Path, facts: os.stat_result, root: Path, track: dict, clip_durations: tuple[float, ...]):
        self.track = track
        self.clip_durations = clip_durations
        self._stage, self._facts, self._root = stage, facts, root
        self._relative = track["relative_path"]
        self._destination = Path(track["path"])
        self.asset = {key: track[key] for key in ("source_uid", "relative_path", "name")}
        parts = self._relative.casefold().split("/")[:-1]
        self.asset.update(role=next((role for role in ROLES if role.casefold() in parts), "SFX"),
                          extension=".wav", size=facts.st_size, mtime_ns=facts.st_mtime_ns)
        self._cleanup = weakref.finalize(self, _discard_sound_stage, stage, facts)

    def discard(self) -> None:
        self._cleanup()

    def publish(self) -> None:
        try:
            current = self._stage.lstat()
            if (not self._cleanup.alive or not os.path.samestat(current, self._facts)
                    or (current.st_size, current.st_mtime_ns) != (self._facts.st_size, self._facts.st_mtime_ns)
                    or _source_path(self._root, self._relative) != self._destination):
                raise SoundError("SOUND_CONTEXT_CHANGED", "저장할 음원 또는 대상 폴더가 변경되었습니다.")
            # Same-directory publish, never replace a file created by another artist.
            if os.name == "nt":
                os.rename(self._stage, self._destination)
            else:
                os.link(self._stage, self._destination)
        except FileExistsError as exc:
            raise SoundError("SOUND_CONCAT_EXISTS", "같은 이름의 WAV가 이미 있습니다. 기존 파일을 보존했습니다.") from exc
        except OSError as exc:
            raise SoundError("SOUND_CONCAT_WRITE", "첫 음원 폴더의 연결과 쓰기 권한을 확인하세요.") from exc
        finally:
            self.discard()
        site = _SITE_PREFIX.match(self._relative)
        folder = self._destination.parents[self._relative[site.end():].count("/")] if site else self._root
        with _CATALOG_LOCK:
            _SESSION_CATALOGS.pop((str(folder).casefold(), site[1] if site else ""), None)


def prepare_sound_concatenation(snapshot: Any, *, output_stem: str, channel_uuid: str = "",
                                shot_uuid: str = "", check_current: Callable[[], None] | None = None
                                ) -> PendingSoundConcatenation:
    """Prepare a 48 kHz stereo WAV beside the first enabled track of one shot."""
    from _hmb_shot_routing import hierarchy_shot_name
    from _hmb_video_tools import _find_ffmpeg

    try:
        hierarchy_shot_name(output_stem)
        if output_stem.endswith(".") or PureWindowsPath(output_stem + ".wav").is_reserved():
            raise ValueError()
    except ValueError as exc:
        raise SoundError("SOUND_CONCAT_NAME", "샷 이름을 WAV 파일 이름으로 사용할 수 없습니다.") from exc
    tracks = resolve_sound_tracks(snapshot, channel_uuid=channel_uuid, shot_uuid=shot_uuid)
    if len(tracks) < 2:
        raise SoundError("SOUND_CONCAT_COUNT", "같은 샷에서 사용할 음원을 두 개 이상 선택하세요.")
    root = sound_project_path(snapshot["project_root"])
    first = tracks[0]
    # Execution derives lip sync from role; authoring must preserve the saved switch.
    authored = {row["instance_id"]: row.get("lipsync") or False for row in snapshot["tracks"]}
    common = {key: first[key] for key in ("role", "purpose", "target")}
    lipsync = authored[first["instance_id"]]
    for row in tracks:
        if row["loop"] or row["start_seconds"]:
            raise SoundError("SOUND_CONCAT_TIMING", "순서대로 연결하려면 반복을 끄고 샷 시작을 0으로 맞추세요.")
        if any(row[key] != value for key, value in common.items()) or authored[row["instance_id"]] != lipsync:
            raise SoundError("SOUND_CONCAT_SETTINGS", "음원의 역할·용도·대상·립싱크 설정을 동일하게 맞추세요.")
    transcript = "\n".join(row["transcript"] for row in tracks if row["transcript"])
    if len(transcript) > 20000:
        raise SoundError("SOUND_CONCAT_LIMIT", "연결할 음원의 전체 대사가 20,000자를 넘습니다.")
    folder, sep, _ = first["relative_path"].replace("\\", "/").rpartition("/")
    relative = folder + sep + output_stem + ".wav"
    destination = _source_path(root, relative)
    if destination.parent != Path(first["path"]).parent:
        raise SoundError("SOUND_CONTEXT_CHANGED", "첫 음원의 폴더가 변경되었습니다.")
    if destination.exists():
        raise SoundError("SOUND_CONCAT_EXISTS", "같은 이름의 WAV가 이미 있습니다. 기존 파일을 보존했습니다.")
    try:
        ffmpeg = _find_ffmpeg()
    except (OSError, ValueError) as exc:
        raise SoundError("SOUND_DECODE_UNAVAILABLE", "음원을 연결하려면 로컬 FFmpeg가 필요합니다.") from exc
    original = pending = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".hmb-sound-", suffix=".tmp",
                                         delete=False) as staging:
            stage = Path(staging.name)
            original = os.fstat(staging.fileno())
            with wave.open(staging, "wb") as output:
                output.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
                durations = []
                for track in tracks:
                    if check_current:
                        check_current()
                    before = output.getnframes()
                    _append_sound_clip(ffmpeg, track, output)
                    durations.append((output.getnframes() - before) / 48000)
                frames = output.getnframes()
        if check_current:
            check_current()
        # Do not commit a partial or mixed-revision result after a source edit.
        for track in tracks:
            if media_signature(Path(track["path"])) != track["media_signature"]:
                raise SoundError("SOUND_SOURCE_CHANGED", "연결 도중 원본 음원이 변경되었습니다. 다시 선택하세요.")
        facts = stage.lstat()
        if not os.path.samestat(facts, original) or facts.st_size != 44 + frames * 4:
            raise SoundError("SOUND_CONCAT_WRITE", "연결한 WAV를 온전히 저장하지 못했습니다.")
        info = {"duration_seconds": frames / 48000, "channels": 2, "sample_rate": 48000}
        track = _track_from_audio(root, relative, destination, media_signature(stage), info, channel_uuid, shot_uuid)
        track.update(**common, lipsync=lipsync, transcript=transcript)
        pending = PendingSoundConcatenation(stage, facts, root, track, tuple(durations))
        return pending
    except OSError as exc:
        raise SoundError("SOUND_CONCAT_WRITE", "첫 음원 폴더의 쓰기 권한과 남은 저장 공간을 확인하세요.") from exc
    finally:
        if original is not None and pending is None:
            _discard_sound_stage(stage, original)


def public_sound_directions(snapshot: Any, *, channel_uuid: str = "", shot_uuid: str = "") -> list[dict[str, Any]]:
    """Public authored intent only: never expose local paths, hashes or policy."""
    normalized = normalize_sound_snapshot(snapshot, for_execution=True)
    result, reference_index, mix_index = [], 0, 0
    for row in normalized.get("tracks", []):
        if not row["enabled"] or row["channel_uuid"] != channel_uuid or row["shot_uuid"] != shot_uuid:
            continue
        if row["purpose"] in {"reference", "both"}:
            reference_index += 1
            token = ("@audio" if channel_uuid and shot_uuid else "@sound") + str(reference_index)
        else:
            mix_index += 1
            token = "@mix" + str(mix_index)
        result.append({"audio": token, **{key: row[key] for key in ("name", "role", "purpose", "transcript", "target", "in_seconds", "out_seconds", "start_seconds", "gain_db", "loop", "lipsync")}})
        if "prompt" in row:
            result[-1]["prompt"] = row["prompt"]
        if "ranges" in row:
            result[-1]["ranges"] = public_sound_ranges(row["ranges"])
    return result


def generation_context_with_analysis_audio(settings, generators, originals):
    """Complete the exact Generator flags using the originals already accepted by this Agent run."""
    if not generators or not settings:
        return settings
    matches = [index for index, row in enumerate(settings.get("sources", ()))
               if row.get("generator") in generators and row.get("generate_audio") is False]
    if not matches or not any(row.get("kind") == "audio" and
            Path(row.get("path") or "").suffix.casefold() in REFERENCE_EXTENSIONS for row in originals):
        return settings
    result = copy.deepcopy(settings)
    sources = result["sources"]
    for index in matches:
        sources[index]["generate_audio"] = True
    common = result["common"]
    if all(row.get("generate_audio") is True for row in sources):
        common["generate_audio"] = True
        result["conflicting_fields"] = [key for key in result["conflicting_fields"] if key != "generate_audio"]
    else:
        common.pop("generate_audio", None)
        if "generate_audio" not in result["conflicting_fields"]:
            result["conflicting_fields"].append("generate_audio")
    encoded = json.dumps({"sources": sources}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    result["settings_sha256"] = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return result
