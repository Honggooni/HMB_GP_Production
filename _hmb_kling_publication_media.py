"""Prepare HMB video delivery MOVs and Kling review media on the user's PC."""
from __future__ import annotations

from fractions import Fraction
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from typing import Any, Callable, Mapping, Sequence

from PIL import Image

from _hmb_color_lut import (
    _mix_audio_filter,
    _prepare_sound_tracks,
    _publish_exclusive,
    _review_media_tools,
    make_review_media,
)
from _hmb_project import resolve_project_drive_path
from _hmb_video_tools import _find_ffmpeg


_FORMATS = ("-format_whitelist", "mov", "-protocol_whitelist", "file,pipe")
_COLOR_FLAGS = {
    "color_primaries": "-color_primaries",
    "color_transfer": "-color_trc",
    "color_space": "-colorspace",
    "color_range": "-color_range",
}
_REC709 = {"color_primaries": "bt709", "color_transfer": "bt709", "color_space": "bt709", "color_range": "tv"}
_HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}
_HDR_VIDEO_FIELDS = (*_COLOR_FLAGS, "codec_name", "codec_tag_string", "profile", "pix_fmt", "width", "height",
                     "field_order", "chroma_location", "sample_aspect_ratio", "extradata_hash")
_AUDIO_FIELDS = ("codec_name", "profile", "sample_rate", "channels", "channel_layout", "extradata_hash")
_MOV_AUDIO_COPY_CODECS = {"aac", "alac", "pcm_s16le", "pcm_s24le", "pcm_s32le", "mp3", "ac3", "eac3"}
_UNKNOWN = {None, "", "unknown", "unspecified", "reserved"}


def _run(command: list[str], timeout: int) -> str:
    completed = subprocess.run(
        command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
    )
    if completed.returncode:
        raise ValueError(f"{Path(command[0]).name} failed to prepare or verify video media. "
                         f"{completed.stderr.strip()[-1000:]}")
    return completed.stdout


def _read_local_video(source: Path) -> Path:
    path = resolve_project_drive_path(Path(source), strict=True)
    if path.suffix.lower() not in {".mov", ".mp4"} or not path.is_file():
        raise ValueError("Video delivery requires a local MP4 or MOV video.")
    return path


def _source_stamp(path: Path) -> tuple[int, int, int, int, int]:
    current = path.stat()
    return current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_ctime_ns


def _probe_movie(ffprobe: str, path: Path) -> tuple[dict, list[dict], dict]:
    detail = json.loads(_run([ffprobe, "-v", "error", *_FORMATS, "-show_streams", "-show_format", "-show_data_hash", "sha256",
                             "-of", "json", str(path)], 30))
    streams = detail["streams"]
    video = next((track for track in streams if track.get("codec_type") == "video"
                  and not track.get("disposition", {}).get("attached_pic")), None)
    if not video:
        raise ValueError("The source does not contain a playable video track.")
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
        review_filter = (_rec709_filter(original_video) + ",setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709"
                         if original_video.get("color_transfer") in _HDR_TRANSFERS else "")
        poster, preview = make_review_media(source, bundle, Event(), expected_sha256=expected_sha256,
                                           on_stage=on_stage, video_filter=review_filter)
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


def _is_main10(video: dict) -> bool:
    return (video.get("codec_name") == "hevc" and video.get("profile") == "Main 10"
            and video.get("pix_fmt") == "yuv420p10le")


def is_delivery_mov(video: dict, container: dict) -> bool:
    return (_is_main10(video) and video.get("codec_tag_string") == "hvc1"
            and container.get("tags", {}).get("major_brand", "").strip() == "qt"
            and all(video.get(key) == value for key, value in _REC709.items()))


def _container_extension(container: dict) -> str:
    return "mov" if container.get("tags", {}).get("major_brand", "").strip() == "qt" else "mp4"


def is_native_hdr(video: dict) -> bool:
    return _is_main10(video) and video.get("color_transfer") in _HDR_TRANSFERS


def _packet_signatures(ffprobe: str, path: Path, streams: Sequence[dict]) -> list[list[tuple]]:
    """Compare media samples and exact timing independently of container timescales."""
    payload = json.loads(_run([ffprobe, "-v", "error", *_FORMATS, "-show_packets", "-show_data_hash", "sha256",
        "-show_entries", "packet=stream_index,pts,dts,duration,flags,data_hash:packet_side_data", "-of", "json", str(path)], 60))
    by_index = {stream["index"]: (_number(stream.get("time_base")), []) for stream in streams}
    for packet in payload["packets"]:
        entry = by_index.get(packet["stream_index"])
        if entry is None:
            continue
        ticks, signatures = entry
        timestamps = tuple(int(packet[key]) * ticks if str(packet.get(key, "")).lstrip("-").isdigit() else None
                           for key in ("pts", "dts", "duration"))
        signatures.append((packet["data_hash"], *timestamps, packet.get("flags"), packet.get("side_data_list")))
    return [by_index[stream["index"]][1] for stream in streams]


def _rec709_filter(video: dict) -> str:
    hdr = video.get("color_transfer") in _HDR_TRANSFERS
    if not any(video.get(key) not in _UNKNOWN and video.get(key) != value for key, value in _REC709.items()):
        return "format=yuv420p10le"

    def source_color(key: str, default: str) -> str:
        value = video.get(key)
        return default if value in _UNKNOWN else value

    primaries = source_color("color_primaries", "bt2020" if hdr else "bt709")
    transfer = source_color("color_transfer", "bt709")
    matrix = source_color("color_space", "bt2020nc" if hdr else "bt709")
    source_range = "full" if video.get("color_range") == "pc" else "limited"
    source = f"zscale=pin={primaries}:tin={transfer}:min={matrix}:rin={source_range}"
    target = "zscale=p=bt709:t=bt709:m=bt709:r=limited"
    strip_hdr = ",sidedata=mode=delete:type=MASTERING_DISPLAY_METADATA,sidedata=mode=delete:type=CONTENT_LIGHT_LEVEL"
    if transfer == "arib-std-b67":
        # Normalize the relative HLG signal at its 1000-nit reference peak.
        # A 100-nit input reference amplifies HLG before mapping to SDR.
        return (f"{source}:t=linear:npl=1000,format=gbrpf32le,zscale=p=bt709,"
                f"{target},format=yuv420p10le{strip_hdr}")
    if hdr:
        return (f"{source}:t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
                f"tonemap=tonemap=mobius,{target},format=yuv420p10le{strip_hdr}")
    return f"{source}:p=bt709:t=bt709:m=bt709:r=limited,format=yuv420p10le"


def _rotation(video: dict) -> int:
    return next((int(item["rotation"]) % 360 for item in video.get("side_data_list", [])
                 if "rotation" in item), 0)


def remux_private_video_to_mov(source: Path, destination: Path) -> None:
    """Repackage a private provider original without changing its video or audio."""
    ffmpeg, ffprobe = _review_media_tools()
    if not ffprobe:
        raise ValueError("FFprobe is required to verify the private delivery MOV.")
    video, audio, _ = _probe_movie(ffprobe, source)
    _run([ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-xerror", "-n", *_FORMATS,
          "-i", str(source), "-map", f"0:{video['index']}", "-map", "0:a?", "-c", "copy",
          "-movflags", "+faststart+write_colr", "-brand", "qt  ", "-f", "mov", str(destination)], 600)
    result, result_audio, container = _probe_movie(ffprobe, destination)
    video_fields = (*_COLOR_FLAGS, "codec_name", "profile", "pix_fmt", "width", "height", "nb_frames")
    if (_container_extension(container) != "mov"
            or any(video.get(key) != result.get(key) for key in video_fields)
            or _rotation(result) != _rotation(video)
            or [track.get("codec_name") for track in result_audio] != [track.get("codec_name") for track in audio]
            or (is_native_hdr(video) and _hdr_metadata(ffprobe, destination, result) != _hdr_metadata(ffprobe, source, video))):
        raise ValueError("The private delivery MOV did not preserve the provider's media properties.")


def export_delivery_mov(
    source: Path, destination: Path, *, include_audio: bool | None = None,
    sound_tracks: Sequence[Mapping[str, Any]] = (),
    preserve_hdr: bool = False,
) -> Path:
    """Save a MOV with Rec.709 SDR or with the provider's unmodified HDR video stream."""
    source = _read_local_video(source)
    destination = Path(destination).absolute()
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    source_stamp = _source_stamp(source)
    review_ffmpeg, ffprobe = _review_media_tools()
    if not ffprobe:
        raise ValueError("FFprobe is required to verify the delivery MOV.")
    video, audio, source_container = _probe_movie(ffprobe, source)
    if destination.suffix.lower() != ".mov":
        raise ValueError("Video delivery output must have a .mov extension.")
    if preserve_hdr and not is_native_hdr(video):
        raise ValueError("Kling returned no native 10-bit HDR stream for this generation.")
    video_copy = preserve_hdr or (_is_main10(video) and all(video.get(key) == value for key, value in _REC709.items()))
    if not video_copy and (video["width"] % 2 or video["height"] % 2):
        raise ValueError("HEVC Main 10 requires even source dimensions.")
    source_duration = _video_duration(video, source_container)
    if sound_tracks and source_duration <= 0:
        raise ValueError("Kling Audio Mix requires a verified positive video duration.")
    tracks = _prepare_sound_tracks(sound_tracks, float(source_duration)) if sound_tracks else []
    keep_original_audio = not tracks and (include_audio is not False or not audio)
    copy_original = preserve_hdr and _container_extension(source_container) == "mov" and keep_original_audio
    if preserve_hdr and not copy_original and source_container.get("nb_streams") != 1 + len(audio):
        raise ValueError("The HDR source has extra tracks that cannot be verified in this MOV delivery.")
    if include_audio is False:
        audio = []
    sound = ["-an"]
    sound_inputs = []
    timestamps = ["-copyts", "-avoid_negative_ts", "disabled"] if preserve_hdr else []
    if tracks:
        for track in tracks:
            sound_inputs.extend(["-protocol_whitelist", "file,pipe", "-i", track["path"]])
        # Keep source PTS through the filter. Only the mixed samples are encoded
        # when the video is already suitable for a frame-preserving remux.
        start = _number(video.get("start_time", source_container.get("start_time")))
        graph = _mix_audio_filter({"duration": float(source_duration), "start_time": float(start),
                                   "audio_streams": audio}, tracks, "preserve" if audio else "mute")
        sound_inputs.extend(["-filter_complex", graph])
        timestamps = ["-copyts", "-avoid_negative_ts", "disabled", "-movie_timescale", "48000"]
        sound = ["-map", "[mixed_audio]", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2"]
    elif audio:
        copy_audio = preserve_hdr or all(track.get("codec_name") in _MOV_AUDIO_COPY_CODECS for track in audio)
        sound = ["-map", "0:a?", "-c:a", "copy"] if copy_audio else ["-map", "0:a?", "-c:a", "aac", "-b:a", "256k"]
    color = [] if preserve_hdr else [item for key, flag in _COLOR_FLAGS.items() for item in (flag, _REC709[key])]
    hdr = video.get("color_transfer") in _HDR_TRANSFERS
    mux = ["-movflags", "+faststart+write_colr", "-brand", "qt  "]
    if preserve_hdr:
        mux.extend(["-tag:v", video["codec_tag_string"], "-video_track_timescale",
                    str(_number(video.get("time_base")).denominator)])
    else:
        mux.extend(["-tag:v", "hvc1"])
    options = ["-c:v", "copy"] if video_copy else [
        "-c:v", "libx265", "-preset", "fast", "-crf", "16", "-profile:v", "main10",
        "-pix_fmt", "yuv420p10le", "-fps_mode:v", "passthrough", "-enc_time_base:v", "demux",
        "-vf", _rec709_filter(video), "-x265-params",
        "log-level=error:pools=2:frame-threads=2:colorprim=bt709:transfer=bt709:colormatrix=bt709:range=limited",
    ]
    with TemporaryDirectory(dir=destination.parent, prefix=".hmb-kling-media-") as temporary:
        staged = Path(temporary) / "master.mov"
        if copy_original:
            shutil.copyfile(source, staged)
        else:
            ffmpeg = review_ffmpeg if video_copy and not tracks else _find_ffmpeg()
            _run([ffmpeg, "-hide_banner", "-nostdin",
                "-v", "error", "-xerror", "-n", *_FORMATS, "-noautorotate", "-i", str(source), *sound_inputs,
                "-map", f"0:{video['index']}", *sound, *timestamps, "-map_metadata", "0", "-map_chapters", "0",
                *options, *color, *mux, "-f", "mov", str(staged)], 600)
        result, result_audio, container = _probe_movie(ffprobe, staged)
        expected_size = video["width"], video["height"]
        source_rate, result_rate = (_number(track.get("avg_frame_rate")) for track in (video, result))
        result_duration = _video_duration(result, container)
        source_frames, result_frames = (track.get("nb_frames") for track in (video, result))
        if preserve_hdr:
            compatible = (is_native_hdr(result) and _container_extension(container) == "mov"
                          and all(result.get(key) == video.get(key) for key in _HDR_VIDEO_FIELDS)
                          and result.get("side_data_list") == video.get("side_data_list")
                          and _hdr_metadata(ffprobe, staged, result) == _hdr_metadata(ffprobe, source, video))
            if compatible and not copy_original:
                kept_audio = audio if keep_original_audio else []
                checked_audio = result_audio if keep_original_audio else []
                compatible = ([[track.get(key) for key in _AUDIO_FIELDS] for track in kept_audio]
                              == [[track.get(key) for key in _AUDIO_FIELDS] for track in checked_audio]
                              and _packet_signatures(ffprobe, source, [video, *kept_audio])
                              == _packet_signatures(ffprobe, staged, [result, *checked_audio]))
        else:
            compatible = is_delivery_mov(result, container) and not (hdr and any(_hdr_metadata(ffprobe, staged, result)))
        if (not compatible
                or (result["width"], result["height"]) != expected_size
                or len(result_audio) != (1 if tracks else len(audio))
                or _rotation(result) != _rotation(video)
                or not result_duration or not source_duration or abs(result_duration - source_duration) > Fraction(1, 4)
                or (source_rate and abs(result_rate - source_rate) > max(Fraction(1, 100), source_rate / 1000))
                or (str(source_frames).isdigit() and str(result_frames).isdigit()
                    and source_frames != result_frames)):
            raise ValueError("Delivery video failed verification of Main 10, color metadata, or source timing.")
        if tracks:
            mixed = result_audio[0]
            if (mixed.get("codec_name") != "aac" or mixed.get("channels") != 2 or mixed.get("sample_rate") != "48000"
                    or abs(_number(mixed.get("duration")) - source_duration) > Fraction(1, 20)
                    or abs(_number(mixed.get("start_time")) - _number(result.get("start_time"))) > Fraction(1, 20)):
                raise ValueError("Kling Audio Mix did not cover the entire video with synchronized stereo AAC.")
        for track in tracks:
            audio_path, captured = Path(track["path"]), track["_stat"]
            expected = captured.st_dev, captured.st_ino, captured.st_size, captured.st_mtime_ns, captured.st_ctime_ns
            if signature := track.get("media_signature"):
                with audio_path.open("rb") as original:
                    if file_digest(original, "sha256").hexdigest() != signature:
                        raise ValueError("A Kling sound source no longer matches its selected bytes.")
            if _source_stamp(audio_path) != expected:
                raise ValueError("A Kling sound source changed while preparing the MOV.")
        if _source_stamp(source) != source_stamp:
            raise ValueError("The source video changed while preparing the MOV.")
        _publish_exclusive(staged, destination)
    return destination


export_kling_mov = export_delivery_mov
