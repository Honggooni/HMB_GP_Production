"""Prepare locally generated Kling preview and thumbnail files for review."""
from __future__ import annotations

from fractions import Fraction
from hashlib import file_digest
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from typing import Callable

from PIL import Image

from _hmb_color_lut import _review_media_tools, make_review_media
from _hmb_video_delivery import _HDR_TRANSFERS, _probe_movie, _read_local_video, _rec709_filter, _video_duration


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
