"""Optional, bounded local reference pixels for the existing native Agent call.

Only the verified Prompt snapshot supplies sources. This module has no network
client, model invocation, arbitrary-path tool, or persistent media cache.
"""
from __future__ import annotations

from collections import OrderedDict
import copy
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable

from _hmb_project import relocate_production_projects_path

MAX_ATTACHMENTS = 8
MAX_IMAGE_ATTACHMENTS = 4
# The Prompt admits up to 50 image rows. Generator applies its model's
# independent input limit before submission.
MAX_PROJECT_IMAGE_ATTACHMENTS = 50
MAX_EDGE = 768
MAX_INPUT_IMAGE_BYTES = 32 * 1024 * 1024
MAX_ENCODED_BYTES = 3 * 1024 * 1024
PREPARATION_SECONDS = 12.0
PER_DECODE_SECONDS = 2.0
_REFERENCE_PIXELS_LABEL = "HMB REFERENCE PIXELS (SOURCE DATA): "
_CACHE_BYTES_LIMIT = 24 * 1024 * 1024
_CACHE: OrderedDict[tuple, tuple[bytes, int, int, float | None]] = OrderedDict()
_PROBE_CACHE: OrderedDict[tuple, dict] = OrderedDict()
_CACHE_LOCK = threading.Lock()
_RUNTIME_WARM_LOCK = threading.Lock()
_RUNTIME_WARMED = False
_PILLOW_DECODER = """
import io, sys
from PIL import Image, ImageOps
data = sys.stdin.buffer.read(33554433) if sys.argv[1] == '-' else open(sys.argv[1], 'rb').read(33554433)
if len(data) > 33554432: raise ValueError('input limit')
with Image.open(io.BytesIO(data)) as original:
    if original.width * original.height > 32000000: raise ValueError('pixel limit')
    image = ImageOps.exif_transpose(original)
    image.thumbnail((768, 768))
    image.convert('RGBA' if 'A' in image.getbands() else 'RGB').save(sys.stdout.buffer, format='PNG')
"""
_PNG_BUDGET_DECODER = """
import io, sys
from PIL import Image
blob = sys.stdin.buffer.read(3145729)
limit = int(sys.argv[1])
with Image.open(io.BytesIO(blob)) as original:
    image = original.copy()
    while True:
        output = io.BytesIO()
        image.save(output, format='PNG', optimize=True)
        encoded = output.getvalue()
        if len(encoded) <= limit:
            sys.stdout.buffer.write(encoded)
            break
        if min(image.size) <= 32: raise ValueError('encoded byte limit')
        image = image.resize((max(1, int(image.width * .8)), max(1, int(image.height * .8))), Image.Resampling.LANCZOS)
"""


def _uses_native_user_content(agent: Any) -> bool:
    """Recognize the installed Standard Agent's current native state type."""
    # Don't spend the attachment deadline loading the native SDK for a legacy
    # Agent. A matching name alone never grants native transport.
    if type(agent).__name__ != "AgentState":
        return False
    try:
        from _hmb_native_agent.llm.agent_state import AgentState

        return type(agent) is AgentState
    except (ImportError, AttributeError):
        return False


def driver_accepts_images(agent: Any) -> bool:
    """Use installed metadata, never a separate model-name allowlist."""
    try:
        from griptape_nodes.drivers.cloud_models import VISION_MODEL_CHOICES

        if _uses_native_user_content(agent):
            from _hmb_native_agent.llm.model_config import ModelProvider

            config = agent.model
            return (config is not None and config.provider == ModelProvider.GRIPTAPE_CLOUD
                    and not config.base_url and config.model in VISION_MODEL_CHOICES)
        from griptape.drivers.prompt.griptape_cloud_prompt_driver import GriptapeCloudPromptDriver

        driver = agent.tasks[0].prompt_driver
        # An OpenAI-compatible/custom endpoint can share a model name without
        # sharing its modalities. Unknown endpoints keep the native text path.
        return type(driver) is GriptapeCloudPromptDriver and driver.model in VISION_MODEL_CHOICES
    except Exception:
        return False


def driver_accepts_audio(agent: Any) -> bool:
    """Use only the curated Cloud models exercised by native audio analysis."""
    if not _uses_native_user_content(agent) or not driver_accepts_images(agent):
        return False
    try:
        from _hmb_reference_analysis import ARGON_MODEL_ID
        return agent.model.model in (
            "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro", ARGON_MODEL_ID,
        )
    except Exception:
        return False


def _binaries() -> tuple[Path | None, Path | None]:
    candidates: list[Path] = []
    if os.environ.get("FFMPEG_PATH"):
        candidates.append(Path(os.environ["FFMPEG_PATH"]))
    try:
        import imageio_ffmpeg
        candidates.append(Path(imageio_ffmpeg.get_ffmpeg_exe()))
    except Exception:
        pass
    try:
        import static_ffmpeg
        root = Path(static_ffmpeg.__file__).resolve().parent
        for folder in ("win32", "win64", "linux", "darwin"):
            for name in ("ffmpeg.exe", "ffmpeg"):
                candidates.append(root / "bin" / folder / name)
    except Exception:
        pass
    if os.name == "nt":
        # Conventional explicit system install, not executable search via PATH.
        candidates.append(Path(os.environ.get("SystemDrive", "C:") + "/") / "ffmpeg/bin/ffmpeg.exe")
    def first_file(paths: list[Path]) -> Path | None:
        for candidate in paths:
            try:
                if candidate.is_absolute() and candidate.is_file():
                    return candidate
            except OSError:
                pass
        return None

    ffmpeg = first_file(candidates)
    # imageio commonly ships FFmpeg alone. Search probe independently so a
    # usable decoder does not hide the installed system/package FFprobe.
    probe_candidates: list[Path] = []
    if os.environ.get("FFPROBE_PATH"):
        probe_candidates.append(Path(os.environ["FFPROBE_PATH"]))
    probe_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"
    if ffmpeg is not None:
        probe_candidates.append(ffmpeg.with_name(probe_name))
    probe_candidates.extend(candidate.with_name(probe_name) for candidate in candidates)
    return ffmpeg, first_file(probe_candidates)


def prewarm_local_runtime(snapshot: dict, *, is_live: Callable[[], bool] = lambda: True) -> dict:
    """Prepare local decoder imports once, only for a frozen selected-Shot source.

    No source is fetched/decoded, no model is built, and no policy session is
    claimed. Actual pixels still use the normal bounded worker and its cache.
    """
    global _RUNTIME_WARMED
    started = time.monotonic()
    result = {"status": "not_needed", "elapsed_seconds": 0.0}
    if (not isinstance(snapshot, dict) or snapshot.get("schema") != "hmb-agent-reference-media"
            or snapshot.get("version") != 1 or not is_live()
            or not any(snapshot.get(key) for key in ("images", "videos"))):
        return result
    with _RUNTIME_WARM_LOCK:
        if not is_live():
            result["status"] = "cancelled"
        elif _RUNTIME_WARMED:
            result["status"] = "already_ready"
        else:
            try:
                _binaries()
                _RUNTIME_WARMED = True
                result["status"] = "ready"
            except Exception:
                result["status"] = "optional_preparation_failed"
    result["elapsed_seconds"] = round(time.monotonic() - started, 6)
    return result


def _set_analysis_audio_timing(record: dict, original: dict) -> None:
    record["start"], record["end"] = original.get("start"), original.get("end")
    record.pop("time_ranges", None)
    if "time_ranges" in original:
        record["time_ranges"] = copy.deepcopy(original["time_ranges"])


def merge_analysis_original(snapshot: dict, original: dict) -> dict:
    """Add one verified, opted-in analysis source to the exact Prompt media pair.

    The original is selected by the registered Analysis Agent, never inferred
    from a text token or an arbitrary saved path. Preserve the Prompt snapshot
    and avoid attaching a source already selected through its normal route.
    """
    if not original:
        return snapshot
    if not isinstance(snapshot, dict) or snapshot.get("schema") != "hmb-agent-reference-media" or snapshot.get("version") != 1:
        return snapshot
    kind, path = original.get("kind"), original.get("path")
    if kind not in {"image", "video", "audio"} or not isinstance(path, str) or not path:
        return snapshot
    from _hmb_analysis_delivery import reference_identity

    key = kind + "s"
    rows = snapshot.get(key, [])
    if not isinstance(rows, list):
        return snapshot
    identity = reference_identity(path)
    for index, row in enumerate(rows):
        if isinstance(row, dict) and reference_identity(str(row.get("source") or "")) == identity:
            result = copy.deepcopy(snapshot)
            result[key][index]["_hmb_verified_analysis_original"] = True
            result[key][index]["reference_usage"] = "analysis_reference"
            if kind == "audio" and ("time_ranges" in original or "time_ranges" in row):
                _set_analysis_audio_timing(result[key][index], original)
            return result
    result = copy.deepcopy(snapshot)
    used = {str(row.get("token") or "") for row in rows if isinstance(row, dict)}
    canonical = str(original.get("shot_reference") or "")
    supplied_token = bool(re.fullmatch(r"@" + kind + r"[1-9][0-9]{0,2}", canonical)
                          or re.fullmatch(r"@analysis_original(?:_(?:image|video|audio)(?:_?[1-9][0-9]{0,2})?)?", canonical))
    token = canonical if supplied_token and canonical not in used else "@analysis_original"
    if token in used:
        token = next((f"@analysis_original_{kind}_{index}" for index in range(1, 1000)
                      if f"@analysis_original_{kind}_{index}" not in used), "")
    if not token:
        return snapshot
    record = {"source": path, "token": token, "source_type": "Analysis original",
              "reference_usage": "analysis_reference",
              "identity": {"source_uid": str(original.get("source_id") or "")},
              "_hmb_verified_analysis_original": True}
    if kind == "video":
        start, end = original.get("start"), original.get("end")
        if type(start) in {int, float} and type(end) in {int, float} and 0 <= start < end:
            record["analysis_range_seconds"] = {"start": start, "end": end}
    if kind == "audio":
        _set_analysis_audio_timing(record, original)
    result.setdefault(key, []).append(record)
    return result


def merge_analysis_originals(snapshot: dict, originals: list[dict]) -> dict:
    """Merge every exact-Shot opted original without changing the caller's snapshot."""
    result = snapshot
    for original in originals:
        if isinstance(original, dict):
            result = merge_analysis_original(result, original)
    return result


def _plain_local_file(text: str) -> bool:
    """Avoid starting an SDK workspace to resolve an already literal local path."""
    if os.name != "nt" or not re.fullmatch(r"[A-Za-z]:[\\/][^{}$%:~?*<>|\x00-\x1f]+", text):
        return False
    import ctypes
    import stat

    path = Path(text)
    if str(path) != text.replace("/", "\\") or ".." in path.parts:
        return False
    try:
        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) != 3:  # DRIVE_FIXED
            return False
        # Walk from the drive down so a junction can't cross into a share.
        for part in (*reversed(path.parents), path):
            if part.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return False
        return path.resolve(strict=True) == path and path.is_file()
    except (OSError, ValueError, RuntimeError):
        return False


def _source(value: Any, kind: str, *, allow_verified_network: bool = False,
            require_shared_image: bool = False) -> tuple[Path | bytes, tuple]:
    """Resolve a selected local/project reference without fetching remote URLs."""
    text = str(value or "").strip()
    if not text or len(text) > MAX_INPUT_IMAGE_BYTES * 2:
        raise ValueError("unavailable")
    if kind == "image" and require_shared_image:
        from HMBImageAssetLibrary import require_registered_shared_image

        try:
            text = str(require_registered_shared_image(text))
        except ValueError as exc:
            raise ValueError("source_missing") from exc
        allow_verified_network = True
    if kind == "image" and text.startswith("data:image/"):
        header, payload = text.split(",", 1)
        if not header.endswith(";base64"):
            raise ValueError("unavailable")
        blob = base64.b64decode(payload, validate=True)
        if len(blob) > MAX_INPUT_IMAGE_BYTES:
            raise ValueError("input_limit")
        return blob, ("data", hashlib.sha256(blob).hexdigest())
    if re.match(r"^https?://", text, re.IGNORECASE):
        raise ValueError("nonlocal")
    if text.startswith(("\\\\", "//")) and not allow_verified_network:
        raise ValueError("nonlocal")
    if allow_verified_network:
        text = relocate_production_projects_path(text)
    if allow_verified_network or not _plain_local_file(text):
        try:
            from griptape_nodes.files.file import File
            text = str(File(text).resolve())
        except Exception:
            # Absolute local paths work even without a loaded host project. Never
            # reinterpret a project-relative path against the engine working dir.
            if not Path(text).is_absolute():
                raise ValueError("unavailable") from None
    if allow_verified_network:
        # The SDK may return the mapped drive's physical share spelling.
        text = relocate_production_projects_path(text)
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", text) or text.startswith(("data:", "asset:")) or (
            text.startswith(("\\\\", "//")) and not allow_verified_network):
        raise ValueError("nonlocal")
    path = Path(text)
    if os.name == "nt" and path.anchor:
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) == 4 and not allow_verified_network:
            raise ValueError("nonlocal")
    if not path.is_absolute() or not path.is_file():
        raise ValueError("unavailable")
    stat = path.stat()
    if stat.st_size <= 0 or (kind == "image" and stat.st_size > MAX_INPUT_IMAGE_BYTES) or (
            allow_verified_network and stat.st_size > 512 * 1024 * 1024):
        raise ValueError("input_limit")
    if allow_verified_network:
        # A verified SMB file is still untrusted media input. Reject playlists
        # and renamed manifests before the local FFmpeg/Pillow decoder sees it.
        from _hmb_reference_analysis import _validate_header
        try:
            _validate_header(path, kind)
        except Exception:
            raise ValueError("unavailable") from None
    return path, (str(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


def _run(args: list[str], deadline: float, data: bytes | None = None) -> subprocess.CompletedProcess:
    timeout = min(PER_DECODE_SECONDS, deadline - time.monotonic())
    if timeout <= 0:
        raise TimeoutError("budget")
    return subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=timeout, check=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _video_info(path: Path, probe: Path | None, deadline: float) -> dict:
    if probe is None:
        return {}
    try:
        result = _run([str(probe), "-v", "error", "-protocol_whitelist", "file,pipe",
                       "-show_entries", "format=duration,start_time:stream=codec_type,start_time,duration,duration_ts,time_base:stream_disposition=attached_pic",
                       "-of", "json", str(path)], deadline)
        data = json.loads(result.stdout)
        fmt = data.get("format", {})
        video = next((v for v in data.get("streams", []) if v.get("codec_type") == "video"
                      and not v.get("disposition", {}).get("attached_pic")), None)
        if video is None:
            return {}  # An album cover must not borrow the audio's duration.
        duration = _number(video.get("duration"))
        if duration is None:
            ticks = _number(video.get("duration_ts"))
            try:
                numerator, denominator = (float(v) for v in str(video.get("time_base", "")).split("/"))
                duration = ticks * numerator / denominator if ticks is not None and denominator else None
            except (ValueError, ZeroDivisionError):
                pass
        if duration is None:
            duration = _number(fmt.get("duration"))
        start = _number(video.get("start_time", fmt.get("start_time")))
        return {"duration": duration if duration is not None and duration > 0 else None,
                "start_pts": start}
    except Exception:
        return {}


def _decode(source: Path | bytes, identity: tuple, seek: float | None,
            ffmpeg: Path | None, deadline: float) -> tuple[bytes, int, int, float | None]:
    key = (*identity, seek, MAX_EDGE)
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
        if cached is not None:
            _CACHE.move_to_end(key)
            return cached
    actual_time = None
    if ffmpeg is not None:
        args = [str(ffmpeg), "-nostdin", "-hide_banner", "-loglevel", "info", "-threads", "1",
                "-protocol_whitelist", "file,pipe", "-copyts"]
        if seek is not None:
            args += ["-ss", f"{seek:.6f}"]
        args += ["-i", "pipe:0" if isinstance(source, bytes) else str(source)]
        if seek is not None:
            # Uppercase V excludes attached artwork/thumbnails. It matches
            # the first actual movie stream used by _video_info, including
            # decoder-only hosts where no FFprobe binary is available.
            args += ["-map", "0:V:0"]
        args += ["-frames:v", "1", "-an", "-sn", "-dn", "-vf",
                 f"scale='min({MAX_EDGE},iw)':'min({MAX_EDGE},ih)':force_original_aspect_ratio=decrease,showinfo",
                 "-threads", "1", "-c:v", "png", "-f", "image2pipe", "pipe:1"]
        result = _run(args, deadline, source if isinstance(source, bytes) else None)
        blob = result.stdout
        if seek is not None:
            match = re.search(rb"\bn:\s*0\s+pts:.*?pts_time:([-+0-9.eE]+)", result.stderr)
            if match:
                value = float(match.group(1))
                if math.isfinite(value):
                    actual_time = value
    elif seek is None:
        # Keep the installed Pillow fallback behind the same killable decode
        # timeout as FFmpeg, including malformed compressed image input.
        import sys
        result = _run([sys.executable, "-c", _PILLOW_DECODER,
                       "-" if isinstance(source, bytes) else str(source)],
                      deadline, source if isinstance(source, bytes) else None)
        blob = result.stdout
    else:
        raise ValueError("decoder_unavailable")
    if len(blob) > MAX_ENCODED_BYTES or blob[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("decode_unavailable")
    width, height = int.from_bytes(blob[16:20], "big"), int.from_bytes(blob[20:24], "big")
    if not (0 < width <= MAX_EDGE and 0 < height <= MAX_EDGE):
        raise ValueError("dimensions")
    value = (blob, width, height, actual_time)
    with _CACHE_LOCK:
        _CACHE[key] = value
        _CACHE.move_to_end(key)
        total = sum(len(entry[0]) for entry in _CACHE.values())
        while total > _CACHE_BYTES_LIMIT and _CACHE:
            _, evicted = _CACHE.popitem(last=False)
            total -= len(evicted[0])
    return value


def _label(record: dict, kind: str) -> dict:
    # Source paths, URL credentials and private filesystem details stay local.
    allowed = ("token", "image", "video", "source_type", "image_main_type", "image_sub_type",
               "video_main_type", "video_sub_type", "target_id", "owner", "bindings",
               "control_role", "control_bindings", "frame_domain", "reference_scope", "frame_ranges", "reference_usage")
    label = {key: record[key] for key in allowed if key in record}
    label["kind"] = kind
    return label


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _token(record: dict) -> str:
    value = str(record.get("token") or record.get("image") or record.get("video") or "")
    if (record.get("_hmb_verified_analysis_original") is True and
            re.fullmatch(r"@analysis_original(?:_(?:image|video|audio)(?:_?[1-9][0-9]{0,2})?)?", value)):
        return value
    return value if re.fullmatch(r"@(image|video|audio)[1-9][0-9]{0,2}", value) else ""


def _audit_id(value: Any) -> str:
    text = str(value or "")
    return text if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}", text) else ""


def _observation_row(record: dict, kind: str) -> dict:
    # Keep review records free of source URLs, paths, prose and credentials.
    identity = record.get("identity") if isinstance(record.get("identity"), dict) else {}
    metadata = record.get("frame_metadata") if isinstance(record.get("frame_metadata"), dict) else {}
    return {"media_token": _token(record), "kind": kind, "observation_role": _role(record, kind),
            "video_uid": _audit_id(identity.get("video_uid") or metadata.get("video_uid")),
            "source_uid": _audit_id(identity.get("source_uid") or metadata.get("source_uid")),
            "bundle_run_id": _bundle(record)}

def native_has_registered_images(prompt: Any, tokens: list[str], coverage: list[dict]) -> bool:
    """Confirm the ordered image blocks being passed to the native adapter."""
    if not tokens:
        return True
    try:
        from griptape.artifacts import ImageArtifact, ListArtifact, TextArtifact

        legacy = isinstance(prompt, ListArtifact)
        if not legacy:
            from pydantic_ai.messages import BinaryContent
        blocks = prompt.value if legacy else prompt
        if not isinstance(blocks, list):
            return False
        required = set(tokens)
        expected = [row for row in coverage if row["kind"] == "image" and row["media_token"] in required]
        if [row["media_token"] for row in expected] != tokens:
            return False
        attached = []
        for label, image in zip(blocks, blocks[1:]):
            text = label.value if isinstance(label, TextArtifact) else label
            if not isinstance(text, str) or not text.startswith(_REFERENCE_PIXELS_LABEL):
                continue
            metadata = json.loads(text[len(_REFERENCE_PIXELS_LABEL):])
            token = metadata.get("token")
            if metadata.get("kind") != "image" or token not in required:
                continue
            if legacy and isinstance(image, ImageArtifact) and image.format == "png":
                blob = image.to_bytes()
            elif not legacy and isinstance(image, BinaryContent) and image.media_type == "image/png":
                blob = image.data
            else:
                return False
            if not blob.startswith(b"\x89PNG\r\n\x1a\n"):
                return False
            attached.append((token, hashlib.sha256(blob).hexdigest()))
        return attached == [(row["media_token"], row["image_payload_sha256"]) for row in expected]
    except (AttributeError, ImportError, KeyError, TypeError, ValueError):
        return False


def _role(record: dict, kind: str) -> str:
    """Observation scheduling only; never change the record's source authority."""
    if kind == "audio":
        return "audio_original"
    if kind == "image":
        return "character" if record.get("image_main_type") == "Character" or record.get("source_type") in {
            "Character Appearance", "Partial Character Detail", "Character Sheet"} else "image"
    subtype = str(record.get("video_sub_type") or "").casefold()
    return {"original preview": "original", "mask": "mask", "depth": "depth",
            "motion guide": "motion_guide"}.get(subtype, "video")


def _clock(record: dict) -> tuple[float, int, int] | None:
    metadata = record.get("frame_metadata")
    if not isinstance(metadata, dict) or metadata.get("conflict") or metadata.get("valid") is False:
        return None
    fps = _number(metadata.get("fps"))
    start, end = _number(metadata.get("start_frame")), _number(metadata.get("end_frame"))
    count = _number(metadata.get("frame_count"))
    if (fps is None or fps <= 0 or start is None or end is None or start != int(start)
            or end != int(end) or end < start or count != end - start + 1):
        return None
    return fps, int(start), int(end)


def _bundle(record: dict) -> str:
    metadata = record.get("frame_metadata")
    if not isinstance(metadata, dict):
        return ""
    # These IDs come from the paired Prompt's selected Picker provenance. Equal
    # paths, names, durations or frame domains never establish a shared capture.
    return _audit_id(metadata.get("bundle_run_id") or metadata.get("pair_run_id"))


def _sample_plan(records: list[dict], duration: float | None) -> list[dict]:
    """Choose authored event frames, then Range midpoints and boundaries."""
    clock = _clock(records[0])
    analysis_range = records[0].get("analysis_range_seconds")
    if isinstance(analysis_range, dict):
        left, right = _number(analysis_range.get("start")), _number(analysis_range.get("end"))
        if left is not None and right is not None and 0 <= left < right:
            stop = min(right, duration) if duration is not None else right
            if left < stop:
                return [{"seek": round(value, 6), "reason": "analysis_selected_range",
                         "requested_source_frame": None}
                        for value in (left, (left + stop) / 2, max(left, stop - .1))]
    requests: list[dict] = []
    seen: set[float] = set()

    def add(seconds: float, reason: str, frame: float | None = None) -> None:
        if seconds < 0 or not math.isfinite(seconds) or (duration is not None and seconds >= duration):
            return
        key = round(seconds, 6)
        if key not in seen:
            seen.add(key)
            requests.append({"seek": key, "reason": reason, "requested_source_frame": frame})

    if clock:
        fps, start, end = clock
        segments: list[tuple[int, int]] = []
        for record in records:
            timing = record.get("timing") if isinstance(record.get("timing"), dict) else {}
            for cue in timing.get("authored_timing_cues", [])[:64]:
                if not isinstance(cue, dict):
                    continue
                frame = _number(cue.get("frame"))
                if frame is not None and frame == int(frame) and start <= frame <= end:
                    add((frame - start) / fps, "authored_event", int(frame))
            for binding in record.get("frame_ranges", [])[:64]:
                if not isinstance(binding, dict) or binding.get("enabled") is not True:
                    continue
                for segment in binding.get("segments", [])[:64]:
                    if not isinstance(segment, dict):
                        continue
                    left, right = _number(segment.get("start_frame")), _number(segment.get("end_frame"))
                    if (left is None or right is None or left != int(left) or right != int(right)
                            or left > right or right < start or left > end):
                        continue
                    pair = max(start, int(left)), min(end, int(right))
                    if pair not in segments:
                        segments.append(pair)
            # Older public timing envelopes already contain active range rows.
            for segment in timing.get("range_segments", [])[:64]:
                if not isinstance(segment, dict):
                    continue
                left, right = _number(segment.get("start_frame")), _number(segment.get("end_frame"))
                if (left is not None and right is not None and left == int(left) and right == int(right)
                        and left <= right and right >= start and left <= end):
                    pair = max(start, int(left)), min(end, int(right))
                    if pair not in segments:
                        segments.append(pair)
        for left, right in segments:
            frame = (left + right) // 2
            add((frame - start) / fps, "range_midpoint", frame)
        for left, right in segments:
            add((left - start) / fps, "range_start", left)
            add((right - start) / fps, "range_end", right)
        # Give active Ranges a slot even if a clip has many authored cues. The
        # first event and Range midpoints precede additional event/boundary
        # samples; no semantic importance is invented from source labels.
        events = [v for v in requests if v["reason"] == "authored_event"]
        midpoints = [v for v in requests if v["reason"] == "range_midpoint"]
        boundaries = [v for v in requests if v["reason"] in {"range_start", "range_end"}]
        requests = events[:1] + midpoints + events[1:] + boundaries
    if duration is None:
        add(0.0, "fallback_start", clock[1] if clock else None)
    else:
        for value, reason in [(0.0, "fallback_start"), (duration * .5, "fallback_middle"),
                              (max(0.0, duration - .1), "fallback_end")]:
            add(value, reason)
    return requests[:64]


def _view_distance(left: bytes, right: bytes) -> float:
    """Measure thumbnail color/layout change while discounting uniform exposure shifts."""
    if left == right:
        return 0.0
    differences = [a - b for a, b in zip(left, right)]
    offsets = [sum(differences[i:i + 3]) // 3 for i in range(0, len(left), 3)]
    exposure = sorted(offsets)[len(offsets) // 2]
    changed = 0
    for p, level in enumerate(offsets):
        r, g, b = differences[3*p:3*p + 3]
        changed += min(80, max(abs(level - exposure), abs(r - g), abs(b - g)))
    return changed / len(offsets)


def _different_layouts(first: bytes, second: bytes) -> bool:
    """Recognize displaced details while ignoring an exposure or color pulse over the same view."""
    fields = []
    for frame in (first, second):
        levels = [sum(frame[i:i + 3]) / 3 for i in range(0, len(frame), 3)]
        sorted_levels = sorted(levels)
        low, high = sorted_levels[len(levels) // 10], sorted_levels[-len(levels) // 10]
        if high - low < 26:
            return False
        fields.append([max(0, min(1, (y - low) / (high - low))) for y in levels])
    return sum(abs(a - b) > .42 for a, b in zip(*fields)) >= len(fields[0]) * .16


def _missing_preview_view(path: Path, ffmpeg: Path, duration: float, deadline: float) -> float | None:
    """Return a middle-slot seek when first/middle/end miss a sustained visual state."""
    if duration <= 0 or duration > 30 or time.monotonic() + 3 >= deadline:
        return None
    rate, stride = min(24, int(288 / duration)), 16 * 10 * 3
    expected = math.ceil(duration * rate)
    if expected < 6:
        return None
    # One short, time-limited decode. Raw output is bounded to at most 289 thumbnails.
    try:
        if path.stat().st_size > 64 * 1024 * 1024:
            return None
        decoded = _run([str(ffmpeg), "-nostdin", "-v", "error", "-threads", "1",
                        "-protocol_whitelist", "file,pipe", "-i", str(path), "-map", "0:V:0",
                        "-an", "-sn", "-dn", "-vf", f"setpts=PTS-STARTPTS,fps={rate},scale=16:10:flags=area",
                        "-frames:v", str(expected + 1), "-threads", "1", "-pix_fmt", "rgb24",
                        "-f", "rawvideo", "pipe:1"], min(deadline - 2, time.monotonic() + .8))
    except (OSError, ValueError, TimeoutError, subprocess.SubprocessError):
        return None
    raw = decoded.stdout
    if len(raw) % stride or abs(len(raw) // stride - expected) > 1:
        return None
    frames = [raw[i:i + stride] for i in range(0, len(raw), stride)]
    # Only two isolated changes can justify moving the middle sample. Longer or more
    # ambiguous sequences retain the existing camera and performance observations.
    steps = [_view_distance(a, b) for a, b in zip(frames, frames[1:])]
    jumps = [i + 1 for i, score in enumerate(steps) if score >= 19]
    if len(jumps) != 2:
        return None
    edges = [0, *jumps, len(frames)]
    if any(b - a < 3 for a, b in zip(edges, edges[1:])):
        return None
    if any(steps[n - 2] > 7 or steps[n] > 7 for n in jumps):
        return None
    middles = [(a + b - 1) // 2 for a, b in zip(edges, edges[1:])]
    left, middle, right = (frames[i] for i in middles)
    if min(_view_distance(left, middle), _view_distance(middle, right)) < 15:
        return None
    if _view_distance(left, right) < 15:
        # A return to the first angle requires sustained geometry change in both
        # comparisons. A bright flash/dim or uniform color overlay is insufficient.
        if ((jumps[1] - jumps[0]) / rate < .25 or not _different_layouts(left, middle)
                or not _different_layouts(middle, right)):
            return None
    if jumps[0] <= duration * rate / 2 < jumps[1] or max(0, duration - .1) * rate < jumps[1]:
        return None
    return middles[1] / rate


def _audio_excerpts(record: dict) -> list[tuple[int, int]]:
    """Allocate ten seconds of 16 kHz PCM fairly, keeping short intervals whole."""
    if "time_ranges" not in record:
        return []
    if record.get("_hmb_verified_analysis_original") is not True:
        raise ValueError("unavailable")
    from _hmb_reference_analysis import normalize_analysis_ranges

    spans = normalize_analysis_ranges(record["time_ranges"], kind="audio")
    starts = [math.ceil(row["start"] * 16000 - 1e-8) for row in spans]
    lengths = [math.floor(row["end"] * 16000 + 1e-8) - start for row, start in zip(spans, starts)]
    if min(lengths) < 1:
        raise ValueError("unavailable")
    remaining = 10 * 16000
    for index, i in enumerate(sorted(range(len(spans)), key=lengths.__getitem__)):
        lengths[i] = min(lengths[i], remaining // (len(spans) - index))
        remaining -= lengths[i]
    return [(start, start + count) for start, count in zip(starts, lengths)]


def _audio_clip(record: dict, ffmpeg: Path | None, deadline: float) -> bytes:
    """Bound one local audio original to a short, finalized PCM WAV clip."""
    source, _identity = _source(record.get("source"), "audio",
                                allow_verified_network=record.get("_hmb_verified_analysis_original") is True)
    if not isinstance(source, Path) or ffmpeg is None:
        raise ValueError("decoder_unavailable")
    start = _number(record.get("start"))
    end = _number(record.get("end"))
    start = start if start is not None and start >= 0 else 0.0
    duration = min(10.0, end - start) if end is not None and end > start else 10.0
    if duration <= 0:
        raise ValueError("unavailable")
    with tempfile.TemporaryDirectory(prefix="hmb-agent-audio-") as directory:
        output = Path(directory) / "reference.wav"
        command = [str(ffmpeg), "-nostdin", "-n", "-v", "error", "-threads", "1",
                   "-protocol_whitelist", "file,pipe"]
        excerpts = _audio_excerpts(record)
        if excerpts:
            # Decode once. Reset each selected interval's clock before joining.
            count = len(excerpts)
            filters = [f"[0:a:0]aresample=16000,asplit={count}" + "".join(f"[s{i}]" for i in range(count))]
            for i, (left, right) in enumerate(excerpts):
                filters.append(f"[s{i}]atrim=start_sample={left}:end_sample={right},asetpts=N/SR/TB[c{i}]")
            filters.append("".join(f"[c{i}]" for i in range(count)) + f"concat=n={count}:v=0:a=1[out]")
            command += ["-i", str(source), "-filter_complex_threads", "1",
                        "-filter_complex", ";".join(filters), "-map", "[out]", "-t", "10"]
        else:
            command += ["-ss", f"{start:.6f}", "-i", str(source), "-t", f"{duration:.6f}", "-map", "0:a:0"]
        command += ["-vn", "-sn", "-dn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-f", "wav", str(output)]
        remaining = min(8.0, deadline - time.monotonic())
        if remaining <= 0:
            raise TimeoutError("budget")
        subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=remaining, check=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        with output.open("rb") as file:
            blob = file.read(MAX_ENCODED_BYTES + 1)
    if len(blob) < 80 or len(blob) > MAX_ENCODED_BYTES or not blob.startswith(b"RIFF"):
        raise ValueError("input_limit")
    if excerpts:
        import io
        import wave

        with wave.open(io.BytesIO(blob)) as pcm:
            if pcm.getnframes() != sum(right - left for left, right in excerpts):
                raise ValueError("unavailable")
    return blob


def augment_prompt(prompt: str, snapshot: dict, agent: Any, *,
                   registered_project_images: dict[str, str] | None = None,
                   require_shared_images: bool = False,
                   is_live: Callable[[], bool] = lambda: True,
                   report_sink: Callable[[dict], None] | None = None) -> Any:
    """Return a native ListArtifact, or the original text after optional failure.

    This runs within the native scheduler's worker step, never in the Picker UI
    import callback. Every text source remains in the unchanged original prompt.
    Sampled stills do not constitute continuous motion or frame-complete review.
    """
    records = []
    report = {"schema": "hmb-agent-reference-observation", "version": 1,
              "machine_sha256": (snapshot.get("machine_sha256") if isinstance(snapshot, dict)
                  and re.fullmatch(r"[0-9a-f]{64}", str(snapshot.get("machine_sha256") or "")) else ""),
              "sampling_policy": "authored_event_range_aligned_roles_v2", "status": "unobserved",
              "coverage": [], "skips": [], "groups": [], "budget_summary": {}}
    started = time.monotonic()
    attachments: list[Any] = []
    encoded_bytes = 0
    count = 0
    image_count = 0
    image_limit, attachment_limit = MAX_IMAGE_ATTACHMENTS, MAX_ATTACHMENTS
    preparation_seconds = PREPARATION_SECONDS
    cache_summary = {"decoded_hits": 0, "decoded_misses": 0, "probe_hits": 0, "probe_misses": 0}

    def skip(record: dict, kind: str, reason: str, sample: dict | None = None) -> None:
        row = _observation_row(record, kind)
        row["reason"] = reason
        if sample:
            row.update({"requested_seek_seconds": sample["seek"], "sample_reason": sample["reason"],
                        "requested_source_frame": sample.get("requested_source_frame")})
        if len(report["skips"]) < 256:
            report["skips"].append(row)

    try:
        if not isinstance(snapshot, dict) or snapshot.get("schema") != "hmb-agent-reference-media" or snapshot.get("version") != 1:
            report["status"] = "invalid_snapshot"
            return prompt
        images = [v for v in snapshot.get("images", [])[:64] if isinstance(v, dict)]
        videos = [v for v in snapshot.get("videos", [])[:64] if isinstance(v, dict)]
        audios = [v for v in snapshot.get("audios", [])[:64] if isinstance(v, dict)]
        # Only a live, frozen Prompt Shot supplies this permission, separately
        # from the serialized media rows used by web replay and unbound nodes.
        project_images = registered_project_images or {}
        def is_registered_image(record: dict) -> bool:
            source = record.get("source")
            return bool(source) and project_images.get(_token(record)) == source

        if project_images and len(images) > image_limit:
            image_limit = min(MAX_PROJECT_IMAGE_ATTACHMENTS, len(images))
            # Keep the original/control paired samples in larger image selections.
            attachment_limit = max(attachment_limit, image_limit + min(2, len(videos)) * 3 + min(1, len(audios)))
            preparation_seconds += (attachment_limit - MAX_ATTACHMENTS) * PER_DECODE_SECONDS
        records = [(v, "image") for v in images] + [(v, "video") for v in videos] + [(v, "audio") for v in audios]
        if not is_live() or not driver_accepts_images(agent):
            reason = "cancelled" if not is_live() else "no_vision_driver"
            for record, kind in records:
                skip(record, kind, reason)
            report["status"] = reason
            return prompt
        native_user_content = _uses_native_user_content(agent)
        if native_user_content:
            from pydantic_ai.messages import BinaryContent
        else:
            from griptape.artifacts import ImageArtifact, ListArtifact, TextArtifact
        deadline = started + preparation_seconds
        ffmpeg, probe = _binaries()

        for record in audios:
            if not driver_accepts_audio(agent):
                skip(record, "audio", "unsupported_audio_model")
                continue
            if not is_live() or count >= attachment_limit or time.monotonic() >= deadline:
                skip(record, "audio", "cancelled" if not is_live() else "attachment_cap" if count >= attachment_limit else "deadline")
                continue
            try:
                blob = _audio_clip(record, ffmpeg, deadline)
                if encoded_bytes + len(blob) > MAX_ENCODED_BYTES:
                    raise ValueError("input_limit")
                offset = _number(record.get("start"))
                timing = f" at source offset {offset:.3f}s" if offset is not None and offset >= 0 else ""
                if excerpts := _audio_excerpts(record):
                    timing = " joins these source intervals in seconds, with gaps omitted (" + ", ".join(
                        f"{left / 16000:.7f}–{right / 16000:.7f}" for left, right in excerpts) + ")"
                attachments.extend([f"HMB opted-in analysis original audio clip {_token(record)}" + timing,
                    BinaryContent(data=blob, media_type="audio/wav")])
                encoded_bytes += len(blob)
                count += 1
                report["coverage"].append({**_observation_row(record, "audio"), "clip_seconds_limit": 10})
            except Exception as exc:
                skip(record, "audio", "deadline" if time.monotonic() >= deadline else
                     str(exc) if isinstance(exc, ValueError) and str(exc) in {"unavailable", "nonlocal", "input_limit", "decoder_unavailable"}
                     else "decode_unavailable")

        def unavailable_reason(exc: Exception) -> str:
            if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)):
                return "deadline" if time.monotonic() >= deadline else "decode_timeout"
            return str(exc) if isinstance(exc, ValueError) and str(exc) in {
                "nonlocal", "unavailable", "source_missing", "input_limit", "decoder_unavailable", "dimensions"} else "decode_unavailable"

        def append(record: dict, kind: str, sample: dict | None, group_id: str = "",
                   normalized_target: float | None = None) -> bool:
            nonlocal count, encoded_bytes, image_count
            reason = ("cancelled" if not is_live() else "deadline" if time.monotonic() >= deadline else
                      "attachment_cap" if count >= attachment_limit else
                      "image_cap" if kind == "image" and image_count >= image_limit else "")
            if reason:
                skip(record, kind, reason, sample)
                return False
            try:
                value = record.get("source")
                registered_image = kind == "image" and is_registered_image(record)
                source, identity = _source(
                    value, kind, allow_verified_network=(
                        registered_image or record.get("_hmb_verified_analysis_original") is True),
                    require_shared_image=require_shared_images,
                )
                seek = sample["seek"] if sample else None
                with _CACHE_LOCK:
                    hit = (*identity, seek, MAX_EDGE) in _CACHE
                cache_summary["decoded_hits" if hit else "decoded_misses"] += 1
                blob, width, height, actual = _decode(source, identity, seek, ffmpeg, deadline)
                info = infos.get(_token(record), {})
                start_pts = info.get("start_pts")
                normalized = round(actual - start_pts, 6) if actual is not None and start_pts is not None else None
                clock = _clock(record)
                retried = False
                if (normalized_target is not None and normalized is not None and clock
                        and abs(normalized - normalized_target) > .5 / clock[0] + 1e-6):
                    corrected = round(seek + normalized_target - normalized, 6)
                    duration = info.get("duration")
                    if corrected >= 0 and (duration is None or corrected < duration):
                        blob, width, height, actual = _decode(source, identity, corrected, ffmpeg, deadline)
                        normalized = round(actual - start_pts, 6) if actual is not None else None
                        seek, retried = corrected, True
                # Reserve encoded-byte capacity for each slot as well as
                # attachment slots. A noisy character sheet cannot exhaust the
                # entire budget before Original/Mask/Depth are observed.
                byte_limit = MAX_ENCODED_BYTES // attachment_limit
                if len(blob) > byte_limit:
                    import sys
                    blob = _run([sys.executable, "-c", _PNG_BUDGET_DECODER, str(byte_limit)], deadline, blob).stdout
                    width, height = int.from_bytes(blob[16:20], "big"), int.from_bytes(blob[20:24], "big")
                    if len(blob) > byte_limit or blob[:8] != b"\x89PNG\r\n\x1a\n":
                        raise ValueError("decode_unavailable")
                if encoded_bytes + len(blob) > MAX_ENCODED_BYTES:
                    skip(record, kind, "encoded_byte_cap", sample)
                    return False
                label = _label(record, kind)
                label.update({"pixels_attached": True, "image_size": [width, height],
                              "observation_role": _role(record, kind)})
                if sample:
                    label.update({"requested_seek_seconds": sample["seek"], "decoded_pts_seconds": actual,
                                  "pts_status": "observed" if actual is not None else "unknown",
                                  "sample_reason": sample["reason"],
                                  "requested_source_frame": sample.get("requested_source_frame"),
                                  "coverage": "one sampled frame; source frame number is unverified"})
                    label["normalized_pts_seconds"] = normalized
                    label["decode_seek_seconds"] = seek
                    label["alignment_retry"] = retried
                    if group_id:
                        label["sample_group_id"] = group_id
                label_text = (_REFERENCE_PIXELS_LABEL +
                    json.dumps(label, ensure_ascii=False, separators=(",", ":")))
                if native_user_content:
                    attachments.extend([label_text, BinaryContent(data=blob, media_type="image/png")])
                else:
                    attachments.extend([TextArtifact(label_text),
                        ImageArtifact(blob, format="png", width=width, height=height)])
                observed = _observation_row(record, kind)
                observed.update({key: label[key] for key in ("image_size", "requested_seek_seconds", "decoded_pts_seconds",
                    "pts_status", "sample_reason", "requested_source_frame", "normalized_pts_seconds",
                    "decode_seek_seconds", "alignment_retry", "sample_group_id") if key in label})
                observed["status"] = "pixels_attached"
                if registered_image:
                    observed["image_payload_sha256"] = hashlib.sha256(blob).hexdigest()
                report["coverage"].append(observed)
                count += 1
                image_count += int(kind == "image")
                encoded_bytes += len(blob)
                return True
            except Exception as exc:
                skip(record, kind, unavailable_reason(exc), sample)
                return False

        # Reserve a first observation for each selected role before any role
        # repeats. Character sheets cannot consume the Original/Mask/Depth slots.
        all_project_images_fit = bool(project_images) and len(images) <= image_limit
        if not all_project_images_fit:
            images.sort(key=lambda v: (0, 0, 0) if is_registered_image(v) else (
                                       1, 0 if v.get("_hmb_verified_analysis_original") is True else 1,
                                       0 if _role(v, "image") == "character" else 1))
        priorities = {"original": 0, "mask": 1, "depth": 2, "motion_guide": 3, "video": 4}
        videos.sort(key=lambda v: (0 if v.get("_hmb_verified_analysis_original") is True else 1,
                                   priorities[_role(v, "video")]))
        infos: dict[str, dict] = {}
        local_preview_paths: dict[str, Path] = {}
        sample_plans: dict[tuple, list[dict]] = {}
        preview_scan_used = False
        units: list[list[dict]] = []
        grouped: dict[tuple, list[dict]] = {}
        for record in videos:
            key = (_bundle(record), _clock(record))
            if key[0] and key[1]:
                grouped.setdefault(key, []).append(record)
            else:
                units.append([record])
        for members in grouped.values():
            if len({_role(v, "video") for v in members}) == len(members):
                units.append(members)
            else:
                for record in members:
                    skip(record, "video", "ambiguous_bundle_roles")
                    units.append([record])
        units.sort(key=lambda members: (0 if any(v.get("_hmb_verified_analysis_original") is True
                                            for v in members) else 1,
                                        min(priorities[_role(v, "video")] for v in members)))

        def observe_unit(members: list[dict], sample_index: int) -> None:
            nonlocal preview_scan_used
            if not is_live() or time.monotonic() >= deadline or count + len(members) > attachment_limit:
                for record in members:
                    skip(record, "video", "cancelled" if not is_live() else
                         "deadline" if time.monotonic() >= deadline else "attachment_cap")
                return
            for record in members:
                token = _token(record)
                if token not in infos:
                    try:
                        source, identity = _source(record.get("source"), "video",
                            allow_verified_network=record.get("_hmb_verified_analysis_original") is True)
                        if not isinstance(source, Path):
                            raise ValueError("nonlocal")
                        if _role(record, "video") == "original" and not record.get("_hmb_verified_analysis_original"):
                            local_preview_paths[token] = source
                        with _CACHE_LOCK:
                            info = _PROBE_CACHE.get(identity)
                        cache_summary["probe_hits" if info is not None else "probe_misses"] += 1
                        if info is None:
                            info = _video_info(source, probe, deadline)
                            if info:
                                with _CACHE_LOCK:
                                    _PROBE_CACHE[identity] = dict(info)
                                    while len(_PROBE_CACHE) > 64:
                                        _PROBE_CACHE.popitem(last=False)
                        infos[token] = dict(info or {})
                    except Exception as exc:
                        infos[token] = {"error": unavailable_reason(exc)}
            duration_values = [infos[_token(v)].get("duration") for v in members]
            durations = [v for v in duration_values if v is not None]
            clock = _clock(members[0])
            if clock:
                durations.append((clock[2] - clock[1] + 1) / clock[0])
            duration = min(durations) if durations else None
            key = tuple(_token(v) for v in members)
            if key not in sample_plans:
                plan = _sample_plan(members, duration)
                original = next((t for t in key if t in local_preview_paths), None)
                has_authored_timing = any(v.get("analysis_range_seconds")
                    or (isinstance(v.get("timing"), dict) and v["timing"].get("authored_timing_cues"))
                    or (isinstance(v.get("frame_ranges"), list)
                        and any(r.get("enabled") is True for r in v["frame_ranges"] if isinstance(r, dict)))
                    for v in members)
                if (original and not preview_scan_used and not has_authored_timing and ffmpeg and duration
                        and infos[original].get("duration") == duration and duration <= 30):
                    preview_scan_used = True
                    middle_seek = _missing_preview_view(local_preview_paths[original], ffmpeg, duration, deadline)
                    if middle_seek is not None and len(plan) == 3:
                        plan[1] = {"seek": round(middle_seek, 6), "reason": "preview_visual_coverage",
                                   "requested_source_frame": None}
                sample_plans[key] = plan
            plan = sample_plans[key]
            if sample_index >= len(plan):
                return
            sample = plan[sample_index]
            # A shared frame-domain and capture ID permit scheduling a shared
            # time; actual matching PTS is checked after decoding, not assumed.
            group_id = hashlib.sha256((str(snapshot.get("machine_sha256") or "") + "|" +
                "|".join(_token(v) for v in members) + "|" + str(sample["seek"])).encode()).hexdigest()[:24] if len(members) > 1 else ""
            first = len(report["coverage"])
            anchor = None
            for record in members:
                if infos[_token(record)].get("error"):
                    skip(record, "video", infos[_token(record)]["error"], sample)
                else:
                    if append(record, "video", sample, group_id, anchor):
                        observed_pts = report["coverage"][-1].get("normalized_pts_seconds")
                        if anchor is None and observed_pts is not None:
                            anchor = observed_pts
            if group_id:
                rows = report["coverage"][first:]
                pts = [v.get("normalized_pts_seconds") for v in rows]
                status = ("incomplete" if len(rows) != len(members) else "pts_unknown" if any(v is None for v in pts)
                          else "pts_aligned" if max(pts) - min(pts) <= .5 / clock[0] + 1e-6 else "pts_mismatch")
                report["groups"].append({"sample_group_id": group_id, "media_tokens": [_token(v) for v in members],
                    "requested_seek_seconds": sample["seek"], "requested_source_frame": sample.get("requested_source_frame"),
                    "alignment_status": status, "normalized_pts_seconds": pts})

        seen_image_roles = set()
        for record in images:
            role = _role(record, "image")
            if all_project_images_fit or is_registered_image(record) or role not in seen_image_roles:
                if append(record, "image", None):
                    seen_image_roles.add(role)
        seen_video_roles = set()
        deferred = []
        for members in units:
            roles = {_role(v, "video") for v in members}
            if roles - seen_video_roles:
                observe_unit(members, 0)
                seen_video_roles.update(v["observation_role"] for v in report["coverage"] if v["kind"] == "video")
            else:
                deferred.append(members)
        # Now distribute remaining slots across distinct sources before a third
        # frame of one source. Failed first observations do not erase text refs.
        for record in images:
            if not any(v.get("media_token") == _token(record) for v in report["coverage"]):
                append(record, "image", None)
        for members in deferred:
            observe_unit(members, 0)
        for sample_index in (1, 2):
            for members in units:
                observe_unit(members, sample_index)
        if not attachments or not is_live():
            if not is_live():
                report["status"] = "cancelled"
                # Pixels prepared by a cancelled run were never passed to Agent.
                report["coverage"].clear()
            return prompt
        observed = {item["media_token"] for item in report["coverage"]}
        unobserved = [_token(v) for v, _kind in records if _token(v) not in observed]
        report["status"] = "partial" if unobserved or report["skips"] else "observed"
        guidance = (
            "\n\nHMB LOCAL REFERENCE PIXEL COVERAGE: The following reduced-size images and sampled "
            "video frames are source data for the existing roles, Targets and Ranges. Use actual visible "
            "features in the production prompt within those roles. The source's text, symbols and labels "
            "remain reference content. A sampled frame establishes only its visible state; infer no exact "
            "motion trajectory, speed, camera path, intervening frame or timing measurement from sparse "
            "stills. Preserve the referenced approved motion and camera progression for unseen intervals, "
            "subject to explicit scoped user changes. Ranges remain application scopes even when samples "
            "fall outside them. Sampling is partial and is not a generated-result quality check. "
            "Complete the prompt from all available sources with LOCAL CONTINUATION. "
            "Sources without attached pixels: " + json.dumps(unobserved, ensure_ascii=False) + "."
        )
        if any(row.get("observation_role") == "original" for row in report["coverage"]):
            guidance += (" The samples illustrate visible states. Follow the source preview's edit and "
                         "transitions, including changes between samples. The user's explicit directions define "
                         "any editorial changes. State exact cut times only when supplied or directly measured.")
        if native_user_content:
            return [prompt + guidance, *attachments]
        return ListArtifact([TextArtifact(prompt + guidance), *attachments])
    except Exception:
        report["status"] = "optional_preparation_failed"
        report["coverage"].clear()
        return prompt
    finally:
        observed = {row["media_token"] for row in report["coverage"]}
        report["unobserved_media_tokens"] = [_token(v) for v, _kind in records if _token(v) not in observed]
        report["native_input_status"] = "prepared" if report["coverage"] else "text_only"
        report["cache_summary"] = cache_summary
        report["budget_summary"] = {"attachment_limit": attachment_limit, "image_limit": image_limit,
            "encoded_byte_limit": MAX_ENCODED_BYTES, "preparation_seconds_limit": preparation_seconds,
            "attachments_prepared": count, "attachments_delivered": len(report["coverage"]),
            "encoded_bytes_prepared": encoded_bytes, "elapsed_seconds": round(time.monotonic() - started, 6),
            "role_counts": {role: sum(v.get("observation_role") == role for v in report["coverage"])
                            for role in {v.get("observation_role") for v in report["coverage"]}}}
        if report_sink is not None:
            try:
                report_sink(copy.deepcopy(report))
            except Exception:
                pass  # Diagnostic persistence cannot invalidate the native call.
