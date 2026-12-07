"""Prepare Kling MOV masters and review media on the user's PC."""
from __future__ import annotations

from fractions import Fraction
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from typing import Callable

from PIL import Image

from _hmb_color_lut import _publish_exclusive, _review_media_tools, make_review_media
from _hmb_project import resolve_project_drive_path
from _hmb_video_tools import _find_ffmpeg


_FORMATS = ("-format_whitelist", "mov", "-protocol_whitelist", "file,pipe")
_COLOR_FLAGS = {
    "color_primaries": "-color_primaries",
    "color_transfer": "-color_trc",
    "color_space": "-colorspace",
    "color_range": "-color_range",
}
_MOV_AUDIO_COPY_CODECS = {"aac", "alac", "pcm_s16le", "pcm_s24le", "pcm_s32le", "mp3", "ac3", "eac3"}
_UNKNOWN = {None, "", "unknown", "unspecified", "reserved"}


def _run(command: list[str], timeout: int) -> str:
    completed = subprocess.run(
        command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
    )
    if completed.returncode:
        raise ValueError(f"{Path(command[0]).name} failed to prepare or verify Kling media. "
                         f"{completed.stderr.strip()[-1000:]}")
    return completed.stdout


def _read_local_video(source: Path) -> Path:
    path = resolve_project_drive_path(Path(source), strict=True)
    if path.suffix.lower() not in {".mov", ".mp4"} or not path.is_file():
        raise ValueError("Kling media requires a local MP4 or MOV video.")
    return path


def _source_stamp(path: Path) -> tuple[int, int, int, int, int]:
    current = path.stat()
    return current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_ctime_ns


def _probe_movie(ffprobe: str, path: Path) -> tuple[dict, list[dict], dict]:
    detail = json.loads(_run([ffprobe, "-v", "error", *_FORMATS, "-show_streams", "-show_format",
                             "-of", "json", str(path)], 30))
    streams = detail["streams"]
    video = next((track for track in streams if track.get("codec_type") == "video"
                  and not track.get("disposition", {}).get("attached_pic")), None)
    if not video:
        raise ValueError("Kling media does not contain a playable video track.")
    return video, [track for track in streams if track.get("codec_type") == "audio"], detail["format"]


def _number(value: str | int | None) -> Fraction:
    try:
        return Fraction(str(value))
    except (ValueError, ZeroDivisionError):
        return Fraction(0)


def _video_duration(video: dict, container: dict) -> Fraction:
    return _number(video.get("duration")) or _number(container.get("duration"))


def build_publication_media(
    source: Path, directory: Path, *, expected_sha256: str | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> dict[str, Path]:
    """Atomically publish a verified preview/thumbnail pair into a new job directory."""
    source = _read_local_video(source)
    directory = Path(directory).absolute()
    if os.path.lexists(directory):
        raise FileExistsError(directory)
    if expected_sha256 is None:
        with source.open("rb") as original:
            expected_sha256 = file_digest(original, "sha256").hexdigest()
    _, ffprobe = _review_media_tools()
    if not ffprobe:
        raise ValueError("FFprobe is required to verify review media.")
    original_video, original_audio, original_container = _probe_movie(ffprobe, source)
    with TemporaryDirectory(dir=directory.parent, prefix=".hmb-review-") as temporary:
        bundle = Path(temporary) / "bundle"
        bundle.mkdir()
        poster, preview = make_review_media(source, bundle, Event(), expected_sha256=expected_sha256, on_stage=on_stage)
        video, audio, container = _probe_movie(ffprobe, preview)
        width, height = video["width"], video["height"]
        duration = _video_duration(video, container)
        original_duration = _video_duration(original_video, original_container)
        if (video.get("codec_name") != "h264" or video.get("pix_fmt") != "yuv420p"
                or not 2 <= width <= 1280 or not 2 <= height <= 720 or width % 2 or height % 2
                or not duration or not original_duration or abs(duration - original_duration) > Fraction(1, 4)
                or len(audio) != int(bool(original_audio))
                or any(track.get("codec_name") != "aac" or track.get("channels") != 2 for track in audio)):
            raise ValueError("Kling preview failed the review codec, dimensions, duration or audio check.")
        with Image.open(poster) as thumbnail:
            if thumbnail.format != "JPEG" or thumbnail.size != (640, 360):
                raise ValueError("Kling thumbnail must be a 640×360 JPEG.")
            thumbnail.load()
        names = {"preview": "preview.mp4", "thumbnail": "thumbnail.jpg"}
        preview.rename(bundle / names["preview"])
        poster.rename(bundle / names["thumbnail"])
        if os.path.lexists(directory):
            raise FileExistsError(directory)
        bundle.rename(directory)
    return {key: directory / name for key, name in names.items()}


def _hdr_metadata(ffprobe: str, path: Path, video: dict) -> tuple[dict, dict]:
    payload = json.loads(_run([ffprobe, "-v", "error", *_FORMATS, "-select_streams", str(video["index"]),
        "-read_intervals", "%+#16", "-show_entries", "frame_side_data", "-of", "json", str(path)], 30))
    entries = list(video.get("side_data_list", []))
    for frame in payload.get("frames", []):
        entries.extend(frame.get("side_data_list", []))
    mastering = next((entry for entry in entries if entry.get("side_data_type") == "Mastering display metadata"), {})
    light = next((entry for entry in entries if entry.get("side_data_type") == "Content light level metadata"), {})
    return mastering, light


def _mastering_values(mastering: dict, light: dict) -> tuple[tuple[int, ...], tuple[int, ...]]:
    chromaticity = ("green_x", "green_y", "blue_x", "blue_y", "red_x", "red_y", "white_point_x", "white_point_y")
    display = (tuple(round(_number(mastering.get(key)) * 50_000) for key in chromaticity)
               + tuple(round(_number(mastering.get(key)) * 10_000) for key in ("max_luminance", "min_luminance"))
               if mastering else ())
    levels = tuple(int(light[key]) for key in ("max_content", "max_average")) if light else ()
    return display, levels


def _is_main10(video: dict) -> bool:
    return (video.get("codec_name") == "hevc" and video.get("profile") == "Main 10"
            and video.get("pix_fmt") == "yuv420p10le")


def _rotation(video: dict) -> int:
    return next((int(item["rotation"]) % 360 for item in video.get("side_data_list", [])
                 if "rotation" in item), 0)


def export_kling_mov(
    source: Path, destination: Path, *, include_audio: bool | None = None,
) -> Path:
    """Create an exclusive, verified Main 10 MOV. Keep the source for recovery."""
    source = _read_local_video(source)
    destination = Path(destination).absolute()
    if destination.suffix.lower() != ".mov":
        raise ValueError("Kling production output must have a .mov extension.")
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    source_stamp = _source_stamp(source)
    review_ffmpeg, ffprobe = _review_media_tools()
    if not ffprobe:
        raise ValueError("FFprobe is required to verify the Kling delivery MOV.")
    video, audio, source_container = _probe_movie(ffprobe, source)
    video_copy = _is_main10(video)
    if not video_copy and (video["width"] % 2 or video["height"] % 2):
        raise ValueError("HEVC Main 10 requires even source dimensions. The Kling original is kept.")
    if include_audio is False:
        audio = []
    sound = ["-an"]
    if audio:
        copy_audio = all(track.get("codec_name") in _MOV_AUDIO_COPY_CODECS for track in audio)
        sound = ["-map", "0:a?", "-c:a", "copy"] if copy_audio else ["-map", "0:a?", "-c:a", "aac", "-b:a", "256k"]
    color = [item for key, flag in _COLOR_FLAGS.items() if video.get(key) not in _UNKNOWN
             for item in (flag, video[key])]
    hdr = video.get("color_transfer") in {"smpte2084", "arib-std-b67"}
    display, levels = _mastering_values(*_hdr_metadata(ffprobe, source, video)) if hdr else ((), ())
    options = ["-c:v", "copy"] if video_copy else [
        "-c:v", "libx265", "-preset", "fast", "-crf", "16", "-profile:v", "main10",
        "-pix_fmt", "yuv420p10le", "-fps_mode:v", "passthrough", "-enc_time_base:v", "demux",
    ]
    if not video_copy:
        x265 = ["log-level=error", "pools=2", "frame-threads=2"]
        if video.get("color_transfer") == "smpte2084":
            x265.append("hdr10=1")
        if display:
            x265.append("master-display=G({},{})B({},{})R({},{})WP({},{})L({},{})".format(*display))
        if levels:
            x265.append("max-cll={},{}".format(*levels))
        options.extend(["-x265-params", ":".join(x265)])
    with TemporaryDirectory(dir=destination.parent, prefix=".hmb-kling-mov-") as temporary:
        staged = Path(temporary) / "master.mov"
        _run([review_ffmpeg if video_copy else _find_ffmpeg(), "-hide_banner", "-nostdin",
            "-v", "error", "-xerror", "-n", *_FORMATS, "-noautorotate", "-i", str(source),
            "-map", f"0:{video['index']}", *sound, "-map_metadata", "0", "-map_chapters", "0",
            *options, *color, "-tag:v", "hvc1", "-movflags", "+faststart+write_colr",
            "-brand", "qt  ", "-f", "mov", str(staged)], 600)
        result, result_audio, container = _probe_movie(ffprobe, staged)
        expected_size = video["width"], video["height"]
        source_rate, result_rate = (_number(track.get("avg_frame_rate")) for track in (video, result))
        source_duration, result_duration = _video_duration(video, source_container), _video_duration(result, container)
        source_frames, result_frames = (track.get("nb_frames") for track in (video, result))
        if (not _is_main10(result) or result.get("codec_tag_string") != "hvc1"
                or container.get("tags", {}).get("major_brand", "").strip() != "qt"
                or (result["width"], result["height"]) != expected_size or len(audio) != len(result_audio)
                or _rotation(result) != _rotation(video)
                or not result_duration or not source_duration or abs(result_duration - source_duration) > Fraction(1, 4)
                or (source_rate and abs(result_rate - source_rate) > max(Fraction(1, 100), source_rate / 1000))
                or (str(source_frames).isdigit() and str(result_frames).isdigit()
                    and source_frames != result_frames)
                or any(result.get(key) != video[key] for key in _COLOR_FLAGS if video.get(key) not in _UNKNOWN)
                or (hdr and _mastering_values(*_hdr_metadata(ffprobe, staged, result)) != (display, levels))):
            raise ValueError("Kling MOV failed verification of Main 10, source timing, or color metadata.")
        if _source_stamp(source) != source_stamp:
            raise ValueError("The Kling original changed while preparing the MOV.")
        _publish_exclusive(staged, destination)
    return destination
