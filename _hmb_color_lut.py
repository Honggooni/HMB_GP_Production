from __future__ import annotations

"""Bounded SDR display-domain grading and original-source video export.

The grading domain is full-range sRGB, with Rec.709/sRGB primaries. The source
matrix, range and supported SDR transfer are converted before the LUT. HEVC and
ProRes outputs convert back to limited-range BT.709; FFV1 stores full-range
16-bit RGB sRGB. FFV1 is lossless *at the encoder input*, not with respect to the
original compressed source or the preceding color conversion/quantization.
"""

import json
import hashlib
import math
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
from functools import lru_cache
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from _hmb_project import relocate_production_projects_path, resolve_project_drive_path
from _hmb_video_tools import VideoMediaService, VideoToolError, _find_ffmpeg, _find_ffprobe


ColorLUTError = VideoToolError


class UnsupportedGrade(ColorLUTError):
    """The file is readable and can be uploaded unchanged."""

    def __init__(self, message, media):
        super().__init__(message)
        self.media = {**media, "grade_unavailable": message}
STEP_KEYS = ("exposure", "temperature", "contrast", "saturation", "shadows", "highlights")
SETTINGS_PRECISION_VERSION = 2
STEP_SUBDIVISIONS = 4
CUBE_SIZE = 33
CODEC_EXTENSIONS = {"hevc10": ".mov", "prores": ".mov", "ffv1": ".mkv"}
_REVIEW_ENCODER_SLOT = threading.BoundedSemaphore(1)
_REVIEW_PREVIEW_BYTES = 256 * 1024 * 1024
_REVIEW_POSTER_BYTES = 256 * 1024
_UNKNOWN = {"", "unknown", "unspecified", "reserved", "N/A"}
_SDR_TRANSFERS = {"bt709", "smpte170m", "smpte240m", "bt470bg", "bt470m", "iec61966-2-1"}
_SDR_PRIMARIES = {"bt709", "bt470bg", "smpte170m", "smpte240m", "bt470m"}
_SDR_MATRICES = {"bt709", "bt470bg", "smpte170m", "smpte240m", "fcc", "gbr"}


def default_settings() -> dict[str, Any]:
    return {"enabled": False, "precision_version": SETTINGS_PRECISION_VERSION, **dict.fromkeys(STEP_KEYS, 0)}


def normalize_settings(value: Any) -> dict[str, Any]:
    result = default_settings()
    if not isinstance(value, Mapping):
        return result
    result["enabled"] = value.get("enabled") is True
    for key in STEP_KEYS:
        try:
            number = float(value.get(key, 0))
            if math.isfinite(number):
                # Keep the original grading-strength domain so saved looks and
                # endpoints do not shift. New UI steps map to 0.25 strength each.
                # Unversioned presets retain their original integer semantics.
                if value.get("precision_version") == SETTINGS_PRECISION_VERSION:
                    bounded = max(-3, min(3, number))
                    # Match browser Math.round, including negative half steps.
                    strength = math.floor(bounded * STEP_SUBDIVISIONS + 0.5) / STEP_SUBDIVISIONS
                else:
                    strength = int(number)
                result[key] = max(-3, min(3, strength))
        except (TypeError, ValueError, OverflowError):
            pass
    return result


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _cube_component(value: float) -> float:
    # Same half-up quantization as the preview. Python formatting alone uses
    # ties-to-even, which differs from JavaScript on exact half-grid values.
    return math.floor(value * 1_000_000_000 + 0.5) / 1_000_000_000


def _transform(r: float, g: float, b: float, settings: Mapping[str, Any]) -> tuple[float, float, float]:
    if not settings["enabled"]:
        return r, g, b
    exposure = 2.0 ** (0.22 * settings["exposure"])
    r, g, b = r * exposure, g * exposure, b * exposure
    temperature = (7.0 / 255.0) * settings["temperature"]
    r, b = r + temperature, b - temperature
    luma = _clamp(0.2126 * r + 0.7152 * g + 0.0722 * b)
    offset = 0.04 * settings["shadows"] * (1.0 - luma) ** 2 + 0.04 * settings["highlights"] * luma**2
    contrast = 1.0 + 0.13 * settings["contrast"]
    r, g, b = ((channel + offset - 0.5) * contrast + 0.5 for channel in (r, g, b))
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    saturation = 1.0 + 0.16 * settings["saturation"]
    return tuple(_clamp(luma + (channel - luma) * saturation) for channel in (r, g, b))


def transform_rgb(r: float, g: float, b: float, settings: Any) -> tuple[float, float, float]:
    """Evaluate the shared grading math on one finite, normalized RGB sample."""
    channels = tuple(float(channel) for channel in (r, g, b))
    if any(not math.isfinite(channel) or not 0.0 <= channel <= 1.0 for channel in channels):
        raise ColorLUTError("Color LUT samples must be finite RGB values between 0 and 1.")
    return _transform(*channels, normalize_settings(settings))


def _publish_exclusive(staging: Path, destination: Path) -> None:
    """Publish a completed file atomically without a check/replace collision race."""
    try:
        if os.name == "nt":
            # Unlike os.replace, Windows rename refuses an existing destination.
            os.rename(staging, destination)
        else:
            os.link(staging, destination)
            staging.unlink()
    except FileExistsError as exc:
        raise ColorLUTError("Output already exists; choose a new path. No file was overwritten.") from exc


def _cube_rows(size: int, settings: Mapping[str, Any]):
    levels = [index / (size - 1) for index in range(size)]
    for blue in levels:
        for green in levels:
            for red in levels:
                rgb = _transform(red, green, blue, settings)
                yield " ".join(f"{_cube_component(channel):.9f}" for channel in rgb) + "\n"


@lru_cache(maxsize=4)
def _export_cube_rows(look: tuple) -> str:
    # ~1.23 MiB per default grid. Keep only numeric settings and deterministic
    # samples, never source files or edit state. Larger custom grids stream once.
    settings = dict(zip(("enabled", *STEP_KEYS), look))
    return "".join(_cube_rows(CUBE_SIZE, settings))


def write_cube(path: str | Path, settings: Any, size: int = CUBE_SIZE) -> dict[str, Any]:
    """Write a deterministic .cube (red fastest), refusing existing destinations."""
    if isinstance(size, bool) or not isinstance(size, int) or not 2 <= size <= 65:
        raise ColorLUTError("LUT grid size must be an integer between 2 and 65.")
    destination = resolve_project_drive_path(Path(relocate_production_projects_path(path)).expanduser())
    if destination.suffix.lower() != ".cube":
        raise ColorLUTError("LUT output must use the .cube extension.")
    if not destination.parent.is_dir():
        raise ColorLUTError("LUT output directory does not exist.")
    if destination.exists():
        raise ColorLUTError("Output already exists; choose a new path.")
    normalized = normalize_settings(settings)
    staging = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.part")
    try:
        with staging.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write('# HMB Color LUT: sRGB display-domain RGB; trilinear interpolation\n')
            stream.write('# Settings: ' + json.dumps(normalized, sort_keys=True, separators=(",", ":")) + '\n')
            stream.write(f'TITLE "HMB Color LUT"\nLUT_3D_SIZE {size}\nDOMAIN_MIN 0.0 0.0 0.0\nDOMAIN_MAX 1.0 1.0 1.0\n')
            if size == CUBE_SIZE:
                look = tuple(normalized[key] for key in ("enabled", *STEP_KEYS)) if normalized["enabled"] else (False,)
                stream.write(_export_cube_rows(look))
            else:
                stream.writelines(_cube_rows(size, normalized))
        _publish_exclusive(staging, destination)
        return {"path": str(destination), "size": size, "sample_count": size**3, "settings": normalized,
                "working_space": "sRGB", "interpolation": "trilinear"}
    finally:
        staging.unlink(missing_ok=True)


def resolve_source(reference: Any, *, remote: bool = False) -> Path:
    """Resolve an already-authorized local reference using the shared media rules."""
    if isinstance(reference, os.PathLike):
        reference = os.fspath(reference)
    return VideoMediaService._resolve_input(reference, remote=remote)


# The temporary filename may be source.mov even when the broker sends WebM.
# Probe the content while excluding playlist and external-resource demuxers.
# The MOV demuxer's external data references and absolute paths default to off.
_REVIEW_INPUT_FORMATS = ("-format_whitelist", "mov,m4v,matroska,webm")


def _color_details(source: Path, *, review_tools: tuple[str, str] | None = None) -> dict[str, Any]:
    if review_tools is None:
        ffmpeg = _find_ffmpeg()
        ffprobe = _find_ffprobe(ffmpeg)
    else:
        ffmpeg, ffprobe = review_tools
    options = _REVIEW_INPUT_FORMATS if review_tools is not None else ()
    if ffprobe:
        try:
            result = subprocess.run([ffprobe, "-v", "error", "-protocol_whitelist", "file,pipe", *options, "-show_streams", "-show_format", "-of", "json", str(source)],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30, check=True)
            payload = json.loads(result.stdout)
            videos = [item for item in payload.get("streams", []) if item.get("codec_type") == "video"]
            video = next((item for item in videos if not item.get("disposition", {}).get("attached_pic")), None)
            if video is None:
                raise ColorLUTError("Color LUT requires a video stream, not only a cover image.")
            return {**video, "audio_streams": [item for item in payload.get("streams", []) if item.get("codec_type") == "audio"],
                    "format_start_time": payload.get("format", {}).get("start_time", "0"),
                    "format_duration": payload.get("format", {}).get("duration", "0"), "probe_backend": "ffprobe"}
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise ColorLUTError(f"Could not verify source color metadata: {exc}") from exc
    # Bundled imageio FFmpeg may not ship ffprobe. Its stream header still reports
    # matrix/primaries/transfer and HDR side data; retain those instead of relabeling.
    result = subprocess.run([ffmpeg, "-hide_banner", "-protocol_whitelist", "file,pipe", *options, "-i", str(source)], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30)
    log = result.stderr or result.stdout
    line = next((line for line in log.splitlines() if "Video:" in line
                 and "attached pic" not in line.lower()), "")
    if not line:
        raise ColorLUTError("Could not verify source color metadata.")
    match = re.search(r"\b(?:yuv\w+|gbr\w+|rgb\w+|bgr\w+|gray\w*)\(([^)]*)\)", line)
    details: dict[str, Any] = {"audio_streams": [], "raw_color_log": log[-32000:], "probe_backend": "ffmpeg"}
    # Stream IDs ([0x1]) and codec tags (0x31637661) precede the picture
    # dimensions. Only the comma-delimited positive geometry field is a size.
    dimensions = re.search(r",\s*([1-9]\d*)x([1-9]\d*)(?=\s|,|$)", line)
    if dimensions is None:
        raise ColorLUTError("Could not verify positive video dimensions from FFmpeg stream metadata.")
    details.update(width=int(dimensions.group(1)), height=int(dimensions.group(2)))
    pixel_format = re.search(r"\b(yuv\w+|gbr\w+|rgb\w+|bgr\w+|gray\w*)", line)
    details["pix_fmt"] = pixel_format.group(1) if pixel_format else ""
    codec_match = re.search(r"Video:\s*([^,\s]+)", line)
    details["codec_name"] = codec_match.group(1) if codec_match else ""
    fps_match = re.search(r"(\d+(?:\.\d+)?)\s+fps", line)
    details["avg_frame_rate"] = fps_match.group(1) if fps_match else "0"
    index_match = re.search(r"Stream #0:(\d+)", line)
    details["index"] = int(index_match.group(1)) if index_match else 0
    duration_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", log)
    if duration_match:
        details["duration"] = int(duration_match.group(1)) * 3600 + int(duration_match.group(2)) * 60 + float(duration_match.group(3))
    rotation_match = re.search(r"rotation of\s+(-?[\d.]+)\s+degrees", log)
    if rotation_match:
        details["side_data_list"] = [{"rotation": float(rotation_match.group(1))}]
    if match:
        fields = [field.strip() for field in match.group(1).split(",")]
        details["color_range"] = fields[0] if fields[0] in {"tv", "pc"} else ""
        color = next((field for field in fields if "/" in field or field in _SDR_MATRICES or field == "bt2020nc"), "")
        if "/" in color:
            parts = color.split("/")
            if len(parts) == 3:
                details.update(zip(("color_space", "color_primaries", "color_transfer"), parts))
        elif color:
            details.update({"color_space": color, "color_primaries": color, "color_transfer": color})
    for audio_line in (entry for entry in log.splitlines() if "Audio:" in entry):
        match_audio = re.search(r"Audio:\s*([^,\s]+)", audio_line)
        details["audio_streams"].append({"codec_name": match_audio.group(1) if match_audio else ""})
    return details


def _stream_duration(details: Mapping[str, Any]) -> float:
    try:
        duration = float(details.get("duration") or 0)
    except (ValueError, TypeError, OverflowError):
        duration = 0
    if math.isfinite(duration) and duration > 0:
        return duration
    # Matroska's DURATION tag is an end timestamp, including a nonzero
    # stream start. Container duration may instead include AAC encoder padding.
    tags = details.get("tags") if isinstance(details.get("tags"), Mapping) else {}
    match = re.fullmatch(r"(\d+):(\d+):(\d+(?:\.\d+)?)", str(tags.get("DURATION") or tags.get("duration") or ""))
    if match:
        return max(0.0, int(match[1]) * 3600 + int(match[2]) * 60 + float(match[3]) - float(details.get("start_time") or 0))
    return float(details.get("format_duration") or 0)


def _basic_probe(source: Path, details: Mapping[str, Any]) -> dict[str, Any]:
    """UTF-8-safe counterpart to the shared probe's public geometry/audio shape."""
    try:
        width, height = int(details.get("width") or 0), int(details.get("height") or 0)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ColorLUTError("Could not verify positive video dimensions.") from exc
    if width <= 0 or height <= 0:
        raise ColorLUTError("Could not verify positive video dimensions.")
    rate = str(details.get("avg_frame_rate") or details.get("r_frame_rate") or "0")
    try:
        if "/" in rate:
            numerator, denominator = rate.split("/", 1)
            frame_rate = float(numerator) / float(denominator)
        else:
            frame_rate = float(rate)
    except (ValueError, ZeroDivisionError):
        frame_rate = 0.0
    audio = (details.get("audio_streams") or [{}])[0]
    return {"path": str(source), "probe_backend": details.get("probe_backend"),
            "width": width, "height": height,
            "frame_rate": frame_rate, "duration": _stream_duration(details),
            "has_audio": bool(details.get("audio_streams")), "video_codec": str(details.get("codec_name") or ""),
            "pixel_format": str(details.get("pix_fmt") or ""), "video_profile": str(details.get("profile") or ""),
            "video_time_base": str(details.get("time_base") or ""), "audio_codec": str(audio.get("codec_name") or ""),
            "audio_sample_rate": int(audio.get("sample_rate") or 0), "audio_channels": int(audio.get("channels") or 0),
            "audio_channel_layout": str(audio.get("channel_layout") or "")}


def _color_contract(probe: Mapping[str, Any], details: Mapping[str, Any]) -> dict[str, Any]:
    transfer = str(details.get("color_transfer") or "")
    primaries = str(details.get("color_primaries") or "")
    matrix = str(details.get("color_space") or "")
    source_range = str(details.get("color_range") or "")
    evidence = json.dumps(details.get("side_data_list", [])) + str(details.get("raw_color_log", ""))
    if transfer in {"smpte2084", "arib-std-b67"} or any(marker in evidence.lower() for marker in (
        "mastering display", "content light level", "dovi", "dolby vision", "smpte2084", "arib-std-b67",
    )):
        raise ColorLUTError("HDR_UNSUPPORTED: PQ, HLG and Dolby Vision require an explicit HDR workflow; Color LUT v1 accepts SDR only.")
    pixel_format = str(probe.get("pixel_format") or "")
    is_rgb = pixel_format.startswith(("rgb", "bgr", "gbr"))
    assumptions = []
    if transfer in _UNKNOWN:
        transfer = "iec61966-2-1" if is_rgb else "bt709"
        assumptions.append(f"Untagged transfer interpreted as {transfer}.")
    if primaries in _UNKNOWN:
        primaries = "bt709"
        assumptions.append("Untagged primaries interpreted as BT.709/sRGB.")
    if matrix in _UNKNOWN:
        matrix = "gbr" if is_rgb else "bt709"
        assumptions.append(f"Untagged matrix interpreted as {matrix}.")
    if source_range in _UNKNOWN:
        source_range = "pc" if is_rgb or pixel_format.startswith("yuvj") else "tv"
        assumptions.append(f"Untagged range interpreted as {'full' if source_range == 'pc' else 'limited'}.")
    if transfer not in _SDR_TRANSFERS or primaries not in _SDR_PRIMARIES or matrix not in _SDR_MATRICES:
        raise ColorLUTError(f"COLORSPACE_UNSUPPORTED: Color LUT v1 supports SDR Rec.709/sRGB and common BT.601 sources; got {matrix}/{primaries}/{transfer}.")
    if source_range not in {"tv", "pc"}:
        raise ColorLUTError("COLOR_RANGE_UNSUPPORTED: source range must be limited or full.")
    if any(marker in pixel_format for marker in ("yuva", "gbrap", "rgba", "bgra", "argb", "abgr")):
        raise ColorLUTError("ALPHA_UNSUPPORTED: Color LUT v1 video exports do not preserve an alpha channel.")
    return {"color_space": matrix, "color_primaries": primaries, "color_transfer": transfer,
            "color_range": source_range, "working_space": "sRGB", "color_assumptions": assumptions}


def probe_source(reference: Any, *, remote: bool = False) -> dict[str, Any]:
    source = resolve_source(reference, remote=remote)
    details = _color_details(source)
    basic = _basic_probe(source, details)
    rotation = next((item.get("rotation", 0) for item in details.get("side_data_list", []) if "rotation" in item), 0)
    try:
        rotation = float(rotation or details.get("tags", {}).get("rotate") or 0)
    except (TypeError, ValueError):
        rotation = 0
    media = {**basic, "audio_streams": details.get("audio_streams", []),
            "video_stream_index": int(details.get("index", 0)), "start_time": details.get("start_time", "0"),
            "format_start_time": details.get("format_start_time", "0"),
            "sample_aspect_ratio": str(details.get("sample_aspect_ratio") or ""),
            "frame_count": int(details.get("nb_frames") or 0) if str(details.get("nb_frames") or "0").isdigit() else 0}
    try:
        contract = _color_contract(basic, details)
        if rotation % 360:
            raise ColorLUTError("ROTATED_VIDEO_UNSUPPORTED: normalize the source display rotation before Color LUT export.")
    except ColorLUTError as exc:
        raise UnsupportedGrade(str(exc), media) from exc
    return {**media, **contract}


def make_mov_preview(source: Path, info: Mapping[str, Any], directory: Path, cancel: threading.Event) -> Path:
    """Decode the selected stream to a local browser preview, never an upload artifact."""
    preview = directory / "preview.mp4"
    command = [_find_ffmpeg(), "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
               "-i", str(source), "-map", f"0:{int(info['video_stream_index'])}", "-map", "0:a:0?",
               "-vf", "scale=w='min(1280,iw)':h=-2:force_divisible_by=2,pad=ceil(iw/2)*2:ceil(ih/2)*2",
               "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac",
               "-movflags", "+faststart", "-map_metadata", "-1", "-f", "mp4", str(preview)]
    _run_export(command, directory, cancel, None, float(info.get("duration") or 0), 0)
    return preview


def _review_media_tools() -> tuple[str, str]:
    if os.name == "nt":
        directory = Path(__file__).resolve().parent / "resources" / "media-tools" / "win64"
        ffmpeg, ffprobe = directory / "ffmpeg.exe", directory / "ffprobe.exe"
        if not ffmpeg.is_file() or not ffprobe.is_file():
            raise ColorLUTError("Review media tools are missing. Reinstall the HMB library package.")
        return str(ffmpeg), str(ffprobe)
    ffmpeg = _find_ffmpeg()
    return ffmpeg, _find_ffprobe(ffmpeg)


def verify_mov_video(path: Path) -> None:
    """Require a QuickTime-branded video for the web master, independent of grade support."""
    # FFprobe's format_name is shared by MP4 and MOV. Check the major brand
    # itself, then require a real, non-cover video stream (including alpha).
    with path.open("rb") as stream:
        header = stream.read(12)
    if (path.suffix.lower() != ".mov" or header[4:12] != b"ftypqt  "
            or not 16 <= int.from_bytes(header[:4], "big") <= path.stat().st_size):
        raise ColorLUTError("웹 업로드에는 QuickTime MOV 영상이 필요합니다. HEVC 또는 ProRes로 다시 출력하세요.")
    details = _color_details(path, review_tools=_review_media_tools())
    if not details.get("codec_name") or not details.get("width") or not details.get("height"):
        raise ColorLUTError("MOV 영상의 비디오 트랙을 확인할 수 없습니다.")


def make_review_media(source: Path, directory: Path, cancel_event: threading.Event, *,
                      expected_sha256: str, on_stage: Callable[[str], None] | None = None,
                      video_filter: str = "") -> tuple[Path, Path]:
    """Build the broker's poster and review MP4 in the caller's private temporary directory."""
    source = resolve_project_drive_path(Path(source), strict=True)
    if source.suffix.lower() not in {".mov", ".mp4", ".m4v", ".webm"} or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ColorLUTError("Review media requires a MOV, MP4, M4V or WebM and its upload SHA-256.")

    def check_cancelled() -> None:
        if cancel_event.is_set():
            raise ColorLUTError("Color LUT review media was cancelled.")

    def source_stamp() -> tuple[int, int, int, int, int]:
        info = source.stat()
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    before = source_stamp()
    pair_id = uuid.uuid4().hex
    directory = Path(directory).resolve()
    poster = directory / f"poster-{pair_id}.jpg"
    preview = directory / f"preview-{pair_id}.mp4"
    check_cancelled()
    while not _REVIEW_ENCODER_SLOT.acquire(timeout=0.1):
        check_cancelled()
    try:
        check_cancelled()
        review_tools = _review_media_tools()
        details = _color_details(source, review_tools=review_tools)
        check_cancelled()
        stream = f"0:{int(details['index'])}"
        encoder = _find_ffmpeg() if video_filter else review_tools[0]
        # Preserve VFR presentation timestamps, including the final sample's duration.
        # FFmpeg-only installations can still preserve the demuxer's time base.
        timing = ["-enc_time_base:v", "demux"]
        time_base = re.fullmatch(r"([1-9][0-9]*)/([1-9][0-9]*)", str(details.get("time_base", "")))
        ticks = str(details.get("duration_ts", ""))
        duration_ticks = int(ticks) if ticks.isdecimal() else 0
        if time_base and duration_ticks > 0:
            clock = int(time_base[2])
            span = duration_ticks * int(time_base[1])
            timing = ["-enc_time_base:v", f"1:{clock}", "-bsf:v",
                      rf"setts=duration=if(eq(NEXT_PTS\,NOPTS)\,max(1\,round(({span}/{clock})/TB)-(PTS-STARTPTS))\,DURATION)"]
        common = [
            encoder, "-hide_banner", "-nostdin", "-n", "-loglevel", "error",
            "-threads", "8", "-filter_threads", "6", "-protocol_whitelist", "file,pipe",
            *_REVIEW_INPUT_FORMATS, "-i", str(source),
        ]
        filter_prefix = video_filter + "," if video_filter else ""
        preview_options = [
            "-map", stream, "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1", "-sn", "-dn",
            "-vf", filter_prefix + "scale=w='min(iw,1280)':h='min(ih,720)':force_original_aspect_ratio=decrease:"
                   "force_divisible_by=2:flags=lanczos,format=yuv420p",
            "-fps_mode:v", "passthrough", "-bf:v", "0", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "18", "-pix_fmt", "yuv420p", "-threads", "4", "-c:a", "aac", "-b:a", "128k", "-ac", "2",
            *timing, "-movflags", "+faststart", "-fs", str(_REVIEW_PREVIEW_BYTES + 1024 * 1024), "-f", "mp4", str(preview),
        ]
        poster_options = [
            "-map", stream, "-frames:v", "1", "-an", "-sn", "-dn", "-threads", "1",
            "-vf", filter_prefix + "tpad=stop_mode=clone:stop=1,tpad=stop_mode=clone:stop_duration=0.2,trim=start=0.1,"
                   "scale=w='max(1,trunc(iw*sar*min(1,min(640/(iw*sar),360/ih))))':"
                   "h='max(1,trunc(ih*min(1,min(640/(iw*sar),360/ih))))':flags=lanczos,"
                   "setsar=1,pad=640:360:(ow-iw)/2:(oh-ih)/2:color=black",
            "-q:v", "4", "-f", "image2pipe", "-c:v", "mjpeg", str(poster),
        ]
        with tempfile.TemporaryDirectory(dir=directory) as work:
            # Review inputs and outputs are absolute. Windows rejects long paths
            # as a child process CWD even when its media files can be opened.
            def encode(options):
                _run_export([*common, *options], Path(work), cancel_event, None, _stream_duration(details), 0,
                            use_working_directory=False)

            if on_stage is None:
                encode([*preview_options, *poster_options])
            else:
                on_stage("thumbnail")
                encode(poster_options)
                check_cancelled()
                if not 16 <= poster.stat().st_size <= _REVIEW_POSTER_BYTES:
                    raise ColorLUTError("Encoded review thumbnail is outside the broker media size bounds.")
                on_stage("preview")
                encode(preview_options)
        check_cancelled()
        if not (16 <= poster.stat().st_size <= _REVIEW_POSTER_BYTES
                and 32 <= preview.stat().st_size <= _REVIEW_PREVIEW_BYTES):
            raise ColorLUTError("Encoded review media is outside the broker media size bounds.")
        digest = hashlib.sha256()
        with source.open("rb") as original:
            while block := original.read(1024 * 1024):
                check_cancelled()
                digest.update(block)
        check_cancelled()
        if before != source_stamp() or digest.hexdigest() != expected_sha256:
            raise ColorLUTError("The video changed while preparing its review media.")
        return poster, preview
    except BaseException:
        poster.unlink(missing_ok=True)
        preview.unlink(missing_ok=True)
        raise
    finally:
        _REVIEW_ENCODER_SLOT.release()


def build_color_filter(source_probe: Mapping[str, Any], codec: str, *, cube_name: str = "grade.cube") -> str:
    """Shared color conversion/LUT graph; cube_name is a controlled relative file."""
    if cube_name != "grade.cube":
        raise ColorLUTError("The internal LUT filename must be grade.cube.")
    return _grade_filter(source_probe, codec, cube_name)


def _grade_filter(source_probe: Mapping[str, Any], codec: str, cube_name: str) -> str:
    if codec not in CODEC_EXTENSIONS:
        raise ColorLUTError("Unknown Color LUT export codec.")
    matrix = source_probe["color_space"]
    primaries = source_probe["color_primaries"]
    transfer = source_probe["color_transfer"]
    source_range = source_probe["color_range"]
    filters = [f"zscale=matrixin={matrix}:primariesin={primaries}:transferin={transfer}:rangein={source_range}:"
               "matrix=gbr:primaries=bt709:transfer=iec61966-2-1:range=full:agamma=0",
               "format=gbrpf32le", f"lut3d=file={cube_name}:interp=trilinear"]
    if codec == "ffv1":
        filters += ["zscale=matrixin=gbr:primariesin=bt709:transferin=iec61966-2-1:rangein=full:"
                    "matrix=gbr:primaries=bt709:transfer=iec61966-2-1:range=full:dither=none", "format=gbrp16le"]
    else:
        filters += ["zscale=matrixin=gbr:primariesin=bt709:transferin=iec61966-2-1:rangein=full:"
                    "matrix=bt709:primaries=bt709:transfer=bt709:range=limited:agamma=0:dither=error_diffusion",
                    "format=yuv420p10le" if codec == "hevc10" else "format=yuv422p10le"]
    return ",".join(filters)


def _audio_options(probe: Mapping[str, Any], codec: str) -> tuple[list[str], str]:
    audio = probe.get("audio_streams") or []
    if not audio and not probe.get("has_audio"):
        return ["-an"], "none"
    options = ["-map", "0:a?"]
    names = {str(item.get("codec_name") or "") for item in audio}
    if codec == "ffv1":
        return [*options, "-c:a", "copy"], "copy"
    accepted = {"aac", "mp3", "ac3", "eac3", "alac"}
    if codec == "prores":
        accepted |= {"pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_s16be", "pcm_s24be", "pcm_s32be"}
    if names and names <= accepted:
        return [*options, "-c:a", "copy"], "copy"
    if codec == "prores":
        return [*options, "-c:a", "pcm_s24le"], "pcm_s24le"
    return [*options, "-c:a", "aac", "-b:a", "320k"], "aac_320k"


def normalize_audio_mix(value: Any) -> dict[str, Any]:
    raw = value if isinstance(value, Mapping) else {}
    return {"enabled": raw.get("enabled") is True,
            "original_audio": "mute" if raw.get("original_audio") == "mute" else "preserve",
            "source": "rendered" if raw.get("source") == "rendered" else "current"}


def _sound_duration(path: Path) -> float:
    """Probe local sound independently of its extension and catalog metadata."""
    ffmpeg = _find_ffmpeg()
    try:
        probe = _find_ffprobe(ffmpeg)
    except (OSError, ValueError):
        probe = None
    if probe:
        result = subprocess.run([probe, "-v", "error", "-protocol_whitelist", "file,pipe", "-select_streams", "a:0",
                                 "-show_entries", "stream=duration:format=duration", "-of", "json", str(path)],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30)
        try:
            data = json.loads(result.stdout)
            streams = data.get("streams", [])
            duration = float(streams[0].get("duration") or data.get("format", {}).get("duration") or 0) if streams else 0
        except (ValueError, TypeError, IndexError):
            duration = 0
        if result.returncode or not math.isfinite(duration) or duration <= 0:
            raise ColorLUTError("Could not verify the selected sound's audio stream and duration.")
        return duration
    result = subprocess.run([ffmpeg, "-hide_banner", "-protocol_whitelist", "file,pipe", "-i", str(path)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30)
    log = result.stderr or result.stdout
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", log)
    if "Audio:" not in log or not match:
        raise ColorLUTError("Could not verify the selected sound's audio stream and duration.")
    return int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3))


def _prepare_sound_tracks(tracks: Any, video_duration: float) -> list[dict[str, Any]]:
    if not isinstance(tracks, (list, tuple)) or len(tracks) > 64:
        raise ColorLUTError("Audio Mix accepts at most 64 selected sound tracks.")
    prepared = []
    for raw in tracks:
        if not isinstance(raw, Mapping):
            raise ColorLUTError("A selected sound track is invalid.")
        if raw.get("enabled", True) is False:
            continue
        source = resolve_source(raw.get("path"))
        before = source.stat()
        duration = _sound_duration(source)
        values = {}
        for key, default in (("in_seconds", 0), ("out_seconds", duration), ("start_seconds", 0), ("gain_db", 0)):
            value = raw.get(key, default)
            if key == "out_seconds" and value is None:
                value = duration
            if isinstance(value, bool):
                raise ColorLUTError("Audio Mix timing and gain must be finite numbers.")
            try:
                number = float(value)
            except (ValueError, TypeError, OverflowError) as exc:
                raise ColorLUTError("Audio Mix timing and gain must be finite numbers.") from exc
            if not math.isfinite(number):
                raise ColorLUTError("Audio Mix timing and gain must be finite numbers.")
            values[key] = number
        # Explicit ranges replace the single timeline position, which an older
        # save can retain from a longer shot. Validate every active clip below.
        if (values["in_seconds"] < 0 or values["out_seconds"] <= values["in_seconds"]
                or values["out_seconds"] > duration + .025 or values["start_seconds"] < 0
                or ("ranges" not in raw and values["start_seconds"] >= video_duration)
                or not -60 <= values["gain_db"] <= 24):
            raise ColorLUTError("Audio Mix requires a valid sound trim, a start inside the video, and gain between -60 and 24 dB.")
        if "loop" in raw and not isinstance(raw["loop"], bool):
            raise ColorLUTError("Audio Mix loop must be a boolean.")
        current = source.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ino, before.st_dev) != (current.st_size, current.st_mtime_ns, current.st_ino, current.st_dev):
            raise ColorLUTError("A sound source changed while preparing Audio Mix.")
        prepared.append({**raw, **values, "path": str(source), "loop": raw.get("loop") is True,
                         "out_seconds": min(values["out_seconds"], duration), "_stat": before})
        if "ranges" in raw:
            from _hmb_sound import normalize_sound_ranges, SoundError
            try:
                clips = normalize_sound_ranges(raw["ranges"], duration)
            except SoundError as exc:
                raise ColorLUTError(str(exc)) from exc
            if any(clip["start_seconds"] >= video_duration for clip in clips):
                raise ColorLUTError("음원 구간의 샷 시작 위치가 영상 길이를 벗어났습니다.")
            for clip in clips:
                clip.pop("prompt", None)
            prepared[-1]["ranges"] = clips
    return prepared


def _mix_audio_inputs(source: Path, source_options: Sequence[str], probe: Mapping[str, Any],
                      tracks: Sequence[Mapping[str, Any]], original_audio: str) -> list[str]:
    """Keep the video and its original audio on independent FFmpeg input queues."""
    inputs = []
    for track in tracks:
        inputs.extend(["-protocol_whitelist", "file,pipe", "-i", track["path"]])
    # With both video and audio on input 0, mixed audio can stall the demuxer
    # while the video encoder is waiting for more frames. Preserve the same
    # clock and input restrictions. Appending keeps all user clip indices stable.
    original_index = 0
    if tracks and original_audio == "preserve" and probe.get("audio_streams"):
        original_index = len(tracks) + 1
        inputs.extend([*source_options, "-noautorotate", "-i", str(source)])
    graph = _mix_audio_filter(probe, tracks, original_audio, original_index)
    return [*inputs, "-filter_complex", graph] if graph else []


def _mix_audio_filter(probe: Mapping[str, Any], tracks: Sequence[Mapping[str, Any]], original_audio: str,
                      original_index: int = 0) -> str:
    """A finite stereo mix on the video's clock; it never controls video EOF."""
    duration = float(probe["duration"])
    start = float(probe.get("start_time") or 0)
    samples = max(1, math.ceil(duration * 48000))
    graph, labels = [], []
    if original_audio == "preserve":
        for index, stream in enumerate(probe.get("audio_streams") or []):
            label = f"original{index}"
            graph.append(f"[{original_index}:a:{index}]aresample=48000:async=1:first_pts={round(start * 48000)},"
                         f"asetpts=N/SR/TB,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                         f"apad=whole_len={samples},atrim=duration={duration:.9f}[{label}]")
            labels.append(f"[{label}]")
    for index, track in enumerate(tracks, 1):
        label = f"sound{index}"
        clips = track.get("ranges") or [track]
        origin = min(clip["start_seconds"] for clip in clips)
        clip_labels = []
        trim_duration = 0.0
        for number, clip in enumerate(clips, 1):
            offset = clip["start_seconds"] - origin
            trim_duration = max(trim_duration, offset + clip["out_seconds"] - clip["in_seconds"])
            clip_label = f"clip{index}_{number}"
            graph.append(f"[{index}:a:0]asetpts=N/SR/TB,atrim=start={clip['in_seconds']:.9f}:end={clip['out_seconds']:.9f},"
                         f"asetpts=N/SR/TB,aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                         f"adelay={round(offset * 48000)}S:all=1[{clip_label}]")
            clip_labels.append(f"[{clip_label}]")
        filters = [f"amix=inputs={len(clips)}:duration=longest:dropout_transition=0:normalize=0"] if len(clips) > 1 else []
        if track["loop"]:
            filters.append(f"aloop=loop=-1:size={max(1, round(trim_duration * 48000))}")
        filters += ["asetpts=N/SR/TB", f"atrim=duration={duration - origin:.9f}", f"volume={track['gain_db']:.6f}dB",
                    f"adelay={round(origin * 48000)}S:all=1", "asetpts=N/SR/TB", f"apad=whole_len={samples}",
                    f"atrim=duration={duration:.9f}"]
        graph.append("".join(clip_labels) + ",".join(filters) + f"[{label}]")
        labels.append(f"[{label}]")
    if not labels:
        return ""
    graph.append("".join(labels) + f"amix=inputs={len(labels)}:duration=longest:dropout_transition=0:normalize=0,"
                 f"atrim=duration={duration:.9f},asetpts=N/SR/TB+({start:.9f})/TB[mixed_audio]")
    return ";".join(graph)


def _notify(progress: Callable[[float], None] | None, value: float) -> None:
    if progress is not None:
        try:
            progress(max(0.0, min(1.0, value)))
        except Exception:
            pass  # UI observers must not corrupt a completed media operation.


def _run_export(command: list[str], cwd: Path, cancel_event: threading.Event | None,
                progress: Callable[[float], None] | None, duration: float, start_time: float, *,
                use_working_directory: bool = True) -> str:
    if cancel_event is not None and cancel_event.is_set():
        raise ColorLUTError("Color LUT export was cancelled.")
    with (cwd / "ffmpeg.log").open("w+", encoding="utf-8") as error_log:
        process = subprocess.Popen(command, cwd=str(cwd) if use_working_directory else None,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=error_log, text=True, encoding="utf-8", errors="replace",
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        latest = [0.0]

        def consume() -> None:
            assert process.stdout is not None
            for line in process.stdout:
                if line.startswith("out_time_us="):
                    try:
                        latest[0] = min(0.97, max(0.0, (float(line.split("=", 1)[1]) / 1_000_000 - start_time) / max(duration, 0.001)))
                    except ValueError:
                        pass

        reader = threading.Thread(target=consume, daemon=True)
        reader.start()
        deadline = time.monotonic() + max(600.0, duration * 120.0)
        last = -1.0
        try:
            while process.poll() is None:
                if cancel_event is not None and cancel_event.is_set():
                    raise ColorLUTError("Color LUT export was cancelled.")
                if time.monotonic() >= deadline:
                    raise ColorLUTError("Color LUT export exceeded its processing timeout.")
                if latest[0] != last:
                    last = latest[0]
                    _notify(progress, last)
                # Return as soon as FFmpeg exits. Keep cancellation bounded during a long encode.
                try:
                    process.wait(timeout=0.08)
                except subprocess.TimeoutExpired:
                    pass
            reader.join(timeout=3)
            if process.returncode:
                error_log.flush()
                error_log.seek(0, os.SEEK_END)
                error_log.seek(max(0, error_log.tell() - 32000))
                raise ColorLUTError(f"Color LUT FFmpeg export failed: {error_log.read().strip()}")
            return ""
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
            reader.join(timeout=3)
            if process.stdout is not None:
                process.stdout.close()


def _verify_encoded_depth(codec: str, result: Mapping[str, Any]) -> None:
    expected = {"hevc10": "yuv420p10le", "prores": "yuv422p10le"}.get(codec)
    if expected and result.get("pixel_format") != expected:
        raise ColorLUTError("The encoded MOV does not match the selected 10-bit pixel format.")


def _encoder_options(codec: str) -> list[str]:
    if codec == "hevc10":
        options = ["-c:v", "libx265", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1",
                   "-x265-params", "log-level=error"]
    elif codec == "prores":
        options = ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le"]
    else:
        options = ["-c:v", "ffv1", "-level", "3", "-coder", "1", "-context", "1", "-slicecrc", "1", "-pix_fmt", "gbrp16le"]
    return [*options, "-color_primaries", "bt709", "-color_trc", "iec61966-2-1" if codec == "ffv1" else "bt709",
            "-colorspace", "rgb" if codec == "ffv1" else "bt709", "-color_range", "pc" if codec == "ffv1" else "tv"]


def _check_sound_inputs(tracks: Sequence[Mapping[str, Any]], cancel_event: threading.Event | None) -> None:
    for track in tracks:
        current, captured = Path(track["path"]).stat(), track["_stat"]
        if (current.st_size, current.st_mtime_ns, current.st_ino, current.st_dev) != (captured.st_size, captured.st_mtime_ns, captured.st_ino, captured.st_dev):
            raise ColorLUTError("A sound source changed during export; the result was not published.")
        if track.get("media_signature"):
            digest = hashlib.sha256()
            with Path(track["path"]).open("rb") as audio_file:
                for chunk in iter(lambda: audio_file.read(1024 * 1024), b""):
                    if cancel_event is not None and cancel_event.is_set():
                        raise ColorLUTError("Color LUT export was cancelled.")
                    digest.update(chunk)
            if digest.hexdigest() != track["media_signature"]:
                raise ColorLUTError("A sound source no longer matches its selected bytes; the result was not published.")


def _sound_metadata(tracks: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    fields = ("source_uid", "instance_id", "media_signature", "path", "role", "purpose", "transcript",
              "in_seconds", "out_seconds", "start_seconds", "gain_db", "loop")
    return [{**{k: track.get(k) for k in fields}, **({"ranges": track["ranges"]} if "ranges" in track else {})}
            for track in tracks]


def export_video(source_path: Any, output_path: str | Path, settings: Any, codec: str = "hevc10",
                 cancel_event: threading.Event | None = None, progress: Callable[[float], None] | None = None,
                 *, sound_tracks: Sequence[Mapping[str, Any]] = (), original_audio: str = "preserve") -> dict[str, Any]:
    """Grade the original video in one encode, verify, then publish without overwrite."""
    if codec not in CODEC_EXTENSIONS:
        raise ColorLUTError("Export codec must be hevc10, prores or ffv1.")
    if cancel_event is not None and cancel_event.is_set():
        raise ColorLUTError("Color LUT export was cancelled.")
    source = resolve_source(source_path)
    output = resolve_project_drive_path(Path(relocate_production_projects_path(output_path)).expanduser())
    if output == source or output.exists():
        raise ColorLUTError("Output already exists or matches the source; choose a new path.")
    if output.suffix.lower() != CODEC_EXTENSIONS[codec]:
        raise ColorLUTError(f"{codec} export requires {CODEC_EXTENSIONS[codec]}.")
    if not output.parent.is_dir():
        raise ColorLUTError("Output directory does not exist.")
    source_probe = probe_source(source)
    if original_audio not in {"preserve", "mute"}:
        raise ColorLUTError("Original audio must be preserve or mute.")
    mixing = bool(sound_tracks) or original_audio == "mute"
    if mixing and (not math.isfinite(source_probe["duration"]) or source_probe["duration"] <= 0):
        raise ColorLUTError("Audio Mix requires a verified positive video duration.")
    tracks = _prepare_sound_tracks(sound_tracks, source_probe["duration"]) if mixing else []
    normalized = normalize_settings(settings)
    video_copy = bool(mixing and not normalized["enabled"] and codec != "ffv1" and source_probe["video_codec"] in {
        "h264", "hevc", "prores", "mpeg4", "mjpeg", "dnxhd", "qtrle", "png"})
    width, height = int(source_probe["width"]), int(source_probe["height"])
    if not video_copy and ((codec == "hevc10" and (width % 2 or height % 2)) or (codec == "prores" and width % 2)):
        requirement = "HEVC10 (4:2:0) requires even width and height" if codec == "hevc10" else "ProRes (4:2:2) requires an even width"
        raise ColorLUTError(f"Source dimensions are {width}x{height}; {requirement}. "
                            "FFV1 is already available and preserves the original dimensions; no resizing or padding was applied.")
    staging = output.with_name(f".{output.stem}.{uuid.uuid4().hex}.part{output.suffix}")
    source_stat = source.stat()
    _notify(progress, 0.0)
    try:
        with tempfile.TemporaryDirectory(prefix="hmb_color_lut_") as temp_dir:
            work = Path(temp_dir)
            if not video_copy:
                write_cube(work / "grade.cube", normalized)
            audio, audio_mode = _audio_options(source_probe, codec) if not mixing else (["-an"], "none")
            source_options = ("-protocol_whitelist", "file,pipe")
            command = [_find_ffmpeg(), "-hide_banner", "-v", "error", "-xerror", "-nostdin", "-nostats", "-n", "-copyts",
                       *source_options, "-noautorotate", "-i", str(source)]
            if mixing:
                mix_inputs = _mix_audio_inputs(source, source_options, source_probe, tracks, original_audio)
                if mix_inputs:
                    command += mix_inputs
                    audio, audio_mode = ["-map", "[mixed_audio]", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2"], "mix_aac_320k"
            command += ["-map", f"0:{source_probe['video_stream_index']}", *audio, "-map_metadata", "0", "-map_chapters", "0",
                        "-fps_mode", "passthrough", "-avoid_negative_ts", "disabled"]
            if video_copy:
                command += ["-c:v", "copy"]
            else:
                command += ["-vf", build_color_filter(source_probe, codec), "-enc_time_base", "filter"]
                command += _encoder_options(codec)
            if codec != "ffv1":
                command += ["-movflags", "+faststart", "-f", "mov"]
            command += ["-progress", "pipe:1", str(staging)]
            _run_export(command, work, cancel_event, progress, float(source_probe.get("duration") or 0),
                        float(source_probe.get("format_start_time") or 0))
        if cancel_event is not None and cancel_event.is_set():
            raise ColorLUTError("Color LUT export was cancelled.")
        if not staging.is_file() or staging.stat().st_size <= 0:
            raise ColorLUTError("Color LUT export produced no video.")
        result_details = _color_details(staging)
        result_probe = _basic_probe(staging, result_details)
        if not video_copy:
            _verify_encoded_depth(codec, result_probe)
        if (result_probe["width"], result_probe["height"]) != (width, height):
            raise ColorLUTError("Color LUT output resolution changed unexpectedly.")
        expected_audio_count = int(bool(tracks or (original_audio == "preserve" and source_probe["has_audio"]))) if mixing else len(source_probe.get("audio_streams", []))
        if result_probe["has_audio"] != bool(expected_audio_count):
            raise ColorLUTError("Color LUT output did not preserve the source audio presence.")
        if len(result_details.get("audio_streams", [])) != expected_audio_count:
            raise ColorLUTError("Color LUT output did not preserve all source audio streams.")
        result_count = str(result_details.get("nb_frames") or "")
        if source_probe["frame_count"] and result_count.isdigit() and int(result_count) != source_probe["frame_count"]:
            raise ColorLUTError("Color LUT output frame count changed unexpectedly.")
        if mixing:
            tolerance = max(.01, 1 / max(float(source_probe["frame_rate"]), 1))
            if abs(result_probe["duration"] - source_probe["duration"]) > tolerance:
                raise ColorLUTError("Audio Mix changed the source video duration.")
            if expected_audio_count:
                stream = result_details["audio_streams"][0]
                if stream.get("codec_name") != "aac":
                    raise ColorLUTError("Audio Mix did not produce MOV-compatible AAC audio.")
                if result_details.get("probe_backend") == "ffprobe":
                    audio_duration = _stream_duration(stream)
                    if not math.isfinite(audio_duration) or abs(audio_duration - source_probe["duration"]) > .05:
                        raise ColorLUTError("Audio Mix did not cover the complete video duration.")
        expected_codec = source_probe["video_codec"] if video_copy else {"hevc10": "hevc", "prores": "prores", "ffv1": "ffv1"}[codec]
        if result_probe.get("video_codec") != expected_codec:
            raise ColorLUTError("Color LUT output codec does not match the selected export mode.")
        current_stat = source.stat()
        if (current_stat.st_size, current_stat.st_mtime_ns) != (source_stat.st_size, source_stat.st_mtime_ns):
            raise ColorLUTError("The source changed during export; the result was not published.")
        _check_sound_inputs(tracks, cancel_event)
        if cancel_event is not None and cancel_event.is_set():
            raise ColorLUTError("Color LUT export was cancelled.")
        _publish_exclusive(staging, output)
        _notify(progress, 1.0)
        return {**result_probe, "path": str(output), "source_path": str(source),
                "operation": "audio_mix" if video_copy else "color_lut_audio_mix" if mixing else "color_lut", "codec": codec,
                "settings": normalized, "cube_size": CUBE_SIZE, "interpolation": "trilinear", "audio_mode": audio_mode,
                "encoding_lossless": video_copy or codec == "ffv1", "working_space": "source" if video_copy else "sRGB", "color_assumptions": source_probe["color_assumptions"],
                **({"video_mode": "copy" if video_copy else "encode", "original_audio": original_audio,
                    "sound_tracks": _sound_metadata(tracks)} if mixing else {}),
                "quality_note": "Original video stream copied without re-encoding; supplied audio mixed to AAC." if video_copy else
                    "Lossless encoding of graded 16-bit RGB pixels; source decoding and color conversion are not reversible."
                    if codec == "ffv1" else "High-quality 10-bit export with lossy video compression.",
                "timestamp_policy": "Original timestamps passed through; container time-base precision may differ."}
    finally:
        staging.unlink(missing_ok=True)


def _timeline_sound(index: int, source: int, probe: Mapping[str, Any], clip: Mapping[str, Any], samples: int) -> list[str]:
    """Rebase original audio to the video clock and give even a silent cut its exact span."""
    if clip["mute"] or not probe["audio_streams"]:
        return [f"anullsrc=r=48000:cl=stereo,atrim=end_sample={samples}[a{index}]"]
    base = round(float(probe["start_time"] or 0) * 48000)
    start = round((clip["b"] - 1) * 48000 / probe["frame_rate"])
    end = round(clip["e"] * 48000 / probe["frame_rate"])
    parts, labels = [], []
    for stream in range(len(probe["audio_streams"])):
        label = f"[a{index}_{stream}]"
        parts.append(f"[{source}:a:{stream}]aresample=48000:async=1:first_pts={base},"
                     "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                     f"apad=whole_len={end},atrim=start_sample={start}:end_sample={end},"
                     f"apad=whole_len={samples},atrim=end_sample={samples},asetpts=N/SR/TB{label}")
        labels.append(label)
    parts.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0:dropout_transition=0[a{index}]")
    return parts


def _timeline_video(index: int, source: int, probe: Mapping[str, Any], clip: Mapping[str, Any],
                    width: int, height: int, fps: Fraction, codec: str, cube: str) -> str:
    filters = [f"trim=start_frame={clip['b'] - 1}:end_frame={clip['e']}", "setpts=PTS-STARTPTS"]
    if not math.isclose(probe["frame_rate"], float(fps)):
        # Convert only after taking the requested source frames. Hold the last
        # frame for fractional rounding and single-frame high-rate clips.
        extra = math.ceil(probe["frame_rate"] / fps) + 1
        filters.extend(["settb=AVTB", f"setpts=N/{probe['frame_rate']:.12f}/TB",
                        f"tpad=stop_mode=clone:stop={extra}", f"fps={fps}", f"trim=end_frame={clip['frames']}"])
    if (probe["width"], probe["height"]) != (width, height):
        filters.extend([f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos",
                        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"])
    filters.extend(["setsar=1", _grade_filter(probe, codec, cube)])
    return f"[{source}:{probe['video_stream_index']}]" + ",".join(filters) + f"[v{index}]"


def export_timeline(clips: Sequence[Mapping[str, Any]], output_path: str | Path, codec: str = "hevc10", *,
                    cancel_event: threading.Event | None = None, progress: Callable[[float], None] | None = None,
                    sound_tracks: Sequence[Mapping[str, Any]] = (), original_audio: str = "preserve") -> dict[str, Any]:
    """One video encode from the ordered original clips. b/e are inclusive, one-based source frames."""
    if codec not in CODEC_EXTENSIONS or original_audio not in {"preserve", "mute"}:
        raise ColorLUTError("Invalid timeline codec or original audio mode.")
    if not isinstance(clips, (list, tuple)) or not clips:
        raise ColorLUTError("Add at least one video to the timeline.")
    output = resolve_project_drive_path(Path(relocate_production_projects_path(output_path)).expanduser())
    if output.suffix.lower() != CODEC_EXTENSIONS[codec] or not output.parent.is_dir() or output.exists():
        raise ColorLUTError(f"Choose a new {CODEC_EXTENSIONS[codec]} output in an existing folder.")

    def check_cancelled() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise ColorLUTError("Color LUT export was cancelled.")

    _notify(progress, 0.0)
    sources: dict[str, dict[str, Any]] = {}
    signatures, timeline = {}, []
    for raw in clips:
        check_cancelled()
        if not isinstance(raw, Mapping) or type(raw.get("mute", False)) is not bool:
            raise ColorLUTError("Invalid timeline clip.")
        source = resolve_source(raw.get("path"))
        key = str(source)
        if key not in sources:
            signatures[source] = source.stat()
            sources[key] = probe_source(source)
        info = sources[key]
        rate = info["frame_rate"]
        if not math.isfinite(rate) or rate <= 0 or not math.isfinite(info["duration"]) or info["duration"] <= 0:
            raise ColorLUTError("A timeline source has no usable video clock.")
        if not timeline:
            width, height = info["width"], info["height"]
            if (codec == "hevc10" and (width % 2 or height % 2)) or (codec == "prores" and width % 2):
                raise ColorLUTError("First clip dimensions are incompatible with the selected codec.")
            fps = Fraction(rate).limit_denominator(1_000_000)
        first, last = raw.get("b"), raw.get("e")
        count = info["frame_count"] or max(1, round(rate * info["duration"]))
        if type(first) is not int or type(last) is not int or not 1 <= first <= last <= count:
            raise ColorLUTError(f"Cut {len(timeline) + 1} must be within source frames 1–{count}.")
        timeline.append({"path": key, "b": first, "e": last, "mute": raw.get("mute", False),
                         "g": normalize_settings(raw.get("g")),
                         "frames": max(1, math.floor((last - first + 1) * float(fps) / rate + .5))})

    frames = sum(c["frames"] for c in timeline)
    duration = float(frames / fps)
    tracks = _prepare_sound_tracks(sound_tracks, duration)
    keep_audio = original_audio == "preserve" and any(
        not c["mute"] and sources[c["path"]]["has_audio"] for c in timeline)
    staging = output.with_name(f".{output.stem}.{uuid.uuid4().hex}.part{output.suffix}")
    try:
        with tempfile.TemporaryDirectory(prefix="hmb_lut_timeline_") as temp_dir:
            work = Path(temp_dir)
            command = [_find_ffmpeg(), "-hide_banner", "-v", "error", "-xerror", "-nostdin", "-nostats", "-n",
                       "-copyts", "-filter_complex_threads", "2"]
            # Keep the existing Sound Library graph's input numbers (1..N).
            cubes, graph = {}, []
            cursor = 0
            for i, clip in enumerate(timeline):
                check_cancelled()
                command += ["-protocol_whitelist", "file,pipe", "-threads", "1", "-noautorotate", "-i", clip["path"]]
                if i == 0:
                    for track in tracks:
                        command += ["-protocol_whitelist", "file,pipe", "-i", track["path"]]
                source_index = i + len(tracks) if i else 0
                probe = sources[clip["path"]]
                grade = clip["g"]
                look = tuple(grade[k] for k in STEP_KEYS) if grade["enabled"] else ()
                if look not in cubes:
                    cubes[look] = f"grade{len(cubes)}.cube"
                    write_cube(work / cubes[look], grade)
                graph.append(_timeline_video(i, source_index, probe, clip, width, height, fps, codec, cubes[look]))
                if keep_audio:
                    # Round absolute boundaries so NTSC fractional samples do not accumulate drift.
                    samples = round((cursor + clip["frames"]) * 48000 / fps) - round(cursor * 48000 / fps)
                    graph.extend(_timeline_sound(i, source_index, probe, clip, samples))
                cursor += clip["frames"]
            n = len(timeline)
            graph.append("".join(f"[v{i}]" for i in range(n))
                         + f"concat=n={n}:v=1:a=0,settb={fps.denominator}/{fps.numerator},setpts=N[video]")
            if keep_audio:
                graph.append("".join(f"[a{i}]" for i in range(n))
                             + f"concat=n={n}:v=0:a=1,asetpts=N/SR/TB[original]")
            if tracks:
                graph.append(_mix_audio_filter({"duration": duration}, tracks, "mute"))
            audio = ["-an"]
            audio_mode = "none"
            if keep_audio or tracks:
                label = "[original]" if keep_audio else "[mixed_audio]"
                if keep_audio and tracks:
                    label = "[timeline_audio]"
                    graph.append("[original][mixed_audio]amix=inputs=2:duration=first:normalize=0[timeline_audio]")
                audio_mode = "pcm_s24le" if codec == "ffv1" else "aac"
                audio = ["-map", label, "-c:a", audio_mode, "-ar", "48000", "-ac", "2"]
                if audio_mode == "aac":
                    audio += ["-b:a", "320k"]
            # Keep the filter graph out of Windows' command line length budget.
            (work / "timeline.ffgraph").write_text(";\n".join(graph), encoding="utf-8")
            command += ["-filter_complex_script", "timeline.ffgraph", "-map", "[video]", *audio,
                        "-map_metadata", "-1", "-map_chapters", "-1", "-r:v", str(fps), "-fps_mode", "cfr",
                        "-enc_time_base:v", "filter", *_encoder_options(codec)]
            if codec != "ffv1":
                command += ["-movflags", "+faststart", "-f", "mov"]
            command += ["-progress", "pipe:1", str(staging)]
            _run_export(command, work, cancel_event, progress, duration, 0)
        check_cancelled()
        details = _color_details(staging)
        result = _basic_probe(staging, details)
        _verify_encoded_depth(codec, result)
        if ((result["width"], result["height"]) != (width, height)
                or result["video_codec"] != {"hevc10": "hevc", "prores": "prores", "ffv1": "ffv1"}[codec]
                or abs(result["frame_rate"] - float(fps)) > .01
                or abs(result["duration"] - duration) > .025
                or (str(details.get("nb_frames", "")).isdigit() and int(details["nb_frames"]) != frames)):
            raise ColorLUTError("Timeline output does not match the requested frames, resolution or codec.")
        if len(details["audio_streams"]) != int(bool(keep_audio or tracks)):
            raise ColorLUTError("Timeline output audio is missing or unexpected.")
        if details["audio_streams"] and details["probe_backend"] == "ffprobe":
            if abs(_stream_duration(details["audio_streams"][0]) - duration) > .05:
                raise ColorLUTError("Timeline output audio is out of sync.")
        for source, old in signatures.items():
            current = source.stat()
            if (current.st_size, current.st_mtime_ns, current.st_ino, current.st_dev) != (old.st_size, old.st_mtime_ns, old.st_ino, old.st_dev):
                raise ColorLUTError("A timeline source changed during export.")
        _check_sound_inputs(tracks, cancel_event)
        check_cancelled()
        _publish_exclusive(staging, output)
        _notify(progress, 1.0)
        return {**result, "path": str(output), "source_path": timeline[0]["path"], "operation": "color_lut_timeline",
                "timeline": timeline, "frame_count": frames, "codec": codec, "settings": timeline[0]["g"],
                "cube_size": CUBE_SIZE, "interpolation": "trilinear", "audio_mode": audio_mode,
                "original_audio": original_audio, "sound_tracks": _sound_metadata(tracks),
                "video_mode": "encode", "encoding_lossless": codec == "ffv1",
                "working_space": "sRGB", "color_assumptions": sorted({v for p in sources.values() for v in p["color_assumptions"]}),
                "quality_note": "Single video encode from original clips with per-cut grading.",
                "timestamp_policy": "Contiguous cuts at the first clip's frame rate."}
    finally:
        staging.unlink(missing_ok=True)
