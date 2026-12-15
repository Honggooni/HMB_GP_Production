"""Prepare Kling review media and optional evidence without resubmitting work."""
from __future__ import annotations

from contextlib import contextmanager, suppress
from dataclasses import dataclass
from fractions import Fraction
from functools import partial
from hashlib import file_digest, sha256
from io import BytesIO
import base64
import json
import os
from pathlib import Path
import re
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


# Only immutable references to the exact in-flight request, never persisted.
# Retention limits do not impose any limits on the stock renderer.
_MAX_REFERENCE = 32 << 20
_MAX_CAPTURE = 64 << 20
_VIDEO_TYPES = {"feature_video", "base_video"}


@dataclass(frozen=True, slots=True, repr=False)
class _KlingInputs:
    project: str
    prompt: str
    settings: tuple
    references: tuple
    references_complete: bool


class _VideoUploads:
    """Opaque and request-local. Never expose signed URLs or bytes via repr."""
    __slots__ = ("owner", "entries")

    def __init__(self, native):
        self.owner = native
        self.entries = {}


@contextmanager
def observe_kling_uploads(native):
    """Observe only this throwaway Standard node. Restore helpers even on cancellation.

    Standard resolves local video inputs via upload_file, then sends only URLs.
    Neither an arbitrary path nor a URL is read. Unknown helper shapes just omit
    that video. The observed bytes are the upload's original immutable bytes.
    """
    observed, undo = _VideoUploads(native), []
    uploads = observed.entries

    def attach(helper, name, replacement):
        current = vars(helper)
        if name in current or getattr(helper, "_node", None) is not native:
            return
        current[name] = replacement
        undo.append((current, name, replacement))

    def watch(helper, index):
        original = helper._run_off_loop

        async def completed(*args, **kwargs):
            result = await original(*args, **kwargs)
            with suppress(Exception):
                call = args[0] if args else kwargs.get("call")
                if (observed.owner is native and isinstance(call, partial)
                        and getattr(call.func, "__name__", "") == "upload_file"
                        and type(result) is str and result.startswith("https://") and len(result) <= 16384):
                    data, path = call.keywords.get("file_content"), call.keywords.get("path")
                    if (type(data) is bytes and 0 < len(data) <= _MAX_REFERENCE
                            and isinstance(path, Path) and path == helper.gtc_file_path
                            and sum(len(row[1]) for row in uploads.values()) + len(data) <= _MAX_CAPTURE):
                        uploads[index] = (result, data, path.name)
            return result
        attach(helper, "_run_off_loop", completed)

    with suppress(Exception):
        first = native._public_video_url_parameter
        resolve = first._get_url_to_publish
        # The extra helpers are created by Standard just before it resolves the
        # first input. No global patches, driver substitution or shared hooks.
        def resolve_first(*args, **kwargs):
            value = resolve(*args, **kwargs)
            with suppress(Exception):
                for index, helper in enumerate(native._additional_video_helpers[:4], 1):
                    watch(helper, index)
            return value
        watch(first, 0)
        attach(first, "_get_url_to_publish", resolve_first)
    try:
        yield observed
    finally:
        observed.owner = None
        for current, name, replacement in reversed(undo):
            if current.get(name) is replacement:
                del current[name]
        uploads.clear()


def _leaf(value):
    if type(value) is dict:
        value = value.get("value")
    elif not isinstance(value, (str, Path)) and value is not None:
        with suppress(TypeError):
            value = vars(value).get("value")
    if isinstance(value, Path):
        value = str(value)
    if (type(value) is not str or len(value) > 4096 or "://" in value
            or value.lower().startswith(("data:", "file:", "blob:"))):
        return ""
    return value.replace("\\", "/").rsplit("/", 1)[-1]


def snapshot_kling_inputs(payload, *, native, project_id, uploads=None, sound_mix=()):
    """Call on successful stock submit. No I/O, hashing, decoding or mutable node retained.

    Never put the result into workflow state, a checkpoint, an outbox or a log.
    sound_mix must be the exact output of _kling_output_sound_tracks for this run.
    """
    try:
        if (type(payload) is not dict or native.get_parameter_value("model_name") != "kling-4.0"
                or type(project_id) is not str or not project_id or len(project_id) > 64):
            return None
        items, settings = payload.get("contents"), payload.get("settings")
        if (type(items) is not list or not 1 <= len(items) <= 64 or type(settings) is not dict
                or any(type(row) is not dict for row in items) or items[0].get("type") != "prompt"
                or any(row.get("type") == "prompt" for row in items[1:])):
            return None
        prompt = items[0].get("text")
        if type(prompt) is not str or not 0 < len(prompt) <= 32768:
            return None
        options = []
        if settings.get("resolution") in ("720p", "1080p", "4k"):
            options.append(("resolution", settings["resolution"]))
        if type(settings.get("duration")) is int and 3 <= settings["duration"] <= 30:
            options.append(("duration", settings["duration"]))
        if settings.get("aspect_ratio") in ("16:9", "9:16", "1:1", "21:9", "adaptive"):
            options.append(("ratio", settings["aspect_ratio"]))
        # Explicitly map native IDs. Never index into the larger shot catalog.
        names = {}
        with suppress(Exception):
            names["first_frame"] = _leaf(native.get_parameter_value("first_frame_image"))
            names["last_frame"] = _leaf(native.get_parameter_value("end_frame_image"))
            images = native._reference_image_inputs()
            if len(images) == sum(item.get("type") == "refer_image" for item in items):
                names.update((f"image_{i}", _leaf(v)) for i, v in enumerate(images[:10], 1))
        used, refs, total = set(), [], 0
        for row in items[1:]:
            kind, ref, data = row.get("type"), row.get("id"), row.get("url")
            if type(ref) is not str or len(ref) > 16 or type(data) is not str or not data:
                continue
            if ref in used:
                continue
            used.add(ref)
            name = names.get(ref, "")
            if kind in ("first_frame", "last_frame") and kind == ref:
                role, index = kind, 0
            elif kind == "refer_image" and re.fullmatch(r"image_([1-9]|10)", ref):
                role, index = "image", int(ref[6:]) - 1
            elif kind in _VIDEO_TYPES and re.fullmatch(r"video_[1-5]", ref):
                role, index = "video", int(ref[6:]) - 1
                uploaded = (uploads.entries.get(index)
                            if type(uploads) is _VideoUploads and uploads.owner is native else None)
                if (not uploaded or uploaded[0] != data or type(uploaded[1]) is not bytes
                        or not 0 < len(uploaded[1]) <= _MAX_REFERENCE):
                    continue
                data, name = uploaded[1], uploaded[2]
            else:
                continue
            if role != "video" and (len(data) > 4*((_MAX_REFERENCE+2)//3)
                                    or data[:12].lower().startswith(("http:", "https:", "file:", "data:", "blob:"))):
                continue
            if len(data) + total <= _MAX_CAPTURE:
                total += len(data)
                refs.append((role, index, name, data))
        # A partial card cannot be corrected later. Retain the exact text
        # independently, but never claim an unknown input was absent.
        complete = len(refs) == len(items) - 1
        if type(sound_mix) in (list, tuple) and len(sound_mix) <= 64:
            for i, track in enumerate(sound_mix):
                if type(track) is not dict:
                    complete = False
                    continue
                if track.get("enabled", True) is False or track.get("purpose") == "reference":
                    continue
                if (track.get("enabled", True) is True and track.get("purpose", "mix") in ("mix", "both")
                        and (leaf := _leaf(track.get("path")))
                        and type(track.get("media_signature")) is str
                        and re.fullmatch(r"[a-f0-9]{64}", track["media_signature"])):
                    refs.append(("audio", i, leaf, track["media_signature"]))
                else:
                    complete = False
        else:
            complete = False
        return _KlingInputs(project_id, prompt, tuple(options), tuple(refs), complete)
    except Exception:
        return None


def _review_image(data):
    """Re-encode pixels only; no EXIF, comments, source bytes or input filename."""
    from _review_reference_thumbnail import review_thumbnail_jpeg
    with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP", "BMP", "GIF")) as image:
        if image.width * image.height > 16_777_216 or getattr(image, "n_frames", 1) != 1:
            return None
        image.thumbnail((160, 160), Image.Resampling.LANCZOS)
        clean = Image.new("RGBA", image.size)
        clean.paste(image.convert("RGBA"))
        out = BytesIO()
        clean.save(out, "PNG")
    thumb = review_thumbnail_jpeg(out.getvalue())
    return thumb if thumb and base64.b64decode(thumb, validate=True) != data else ""


def _review_row(role, index, name, source):
    import _hmb_review as review
    row = {"role": role, "index": index, "kind": "local", "content_status": "full_sha256"}
    thumb = ""
    if role == "audio":
        # A successful new MOV has verified these mix hashes in _hmb_video_delivery.
        digest = source
        allowed = ("wav", "mp3", "m4a", "aac", "flac", "ogg", "aif", "aiff")
    elif role == "video":
        if not (source[4:8] == b"ftyp" or source[:4] == b"\x1aE\xdf\xa3"
                or source[:4] == b"RIFF" and source[8:12] == b"AVI "):
            return None
        digest, row["bytes"] = sha256(source).hexdigest(), len(source)
        allowed = ("mp4", "mov", "mkv", "webm", "avi", "m4v")
    else:
        data = base64.b64decode(source, validate=True)
        if not 0 < len(data) <= _MAX_REFERENCE or (thumb := _review_image(data)) is None:
            return None
        digest, row["bytes"] = sha256(data).hexdigest(), len(data)
        row["kind"] = "inline"
        allowed = ("jpg", "jpeg", "png", "webp", "gif", "bmp")
    row.update(source_identity_sha256=digest, content_sha256=digest)
    display = dict(row)
    safe = review._review_filename(name, local_audio=role == "audio")
    if (safe and safe.rsplit(".", 1)[-1].lower() in allowed
            and not re.search(r"(?i)token|cookie|key|passwd|auth|signature|[a-z0-9]{32,}|[%=@]", safe)):
        display["file_name"] = safe
    if thumb:
        display["thumbnail_jpeg"] = thumb
    return row, display


def capture_kling_evidence(snapshot, *, generation_id, project_id, origin=None):
    """After verified MOV save only. Background worker, not the render thread.

    Call only with the identical submitted generation and actual delivered mix.
    Return a bounded v1 casecard. A missing snapshot (e.g. a v2 retry) is fine.
    """
    try:
        import _hmb_review as review
        from uuid import UUID
        if (type(snapshot) is not _KlingInputs or snapshot.project != project_id or not snapshot.references_complete
                or type(generation_id) is not str or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,255}", generation_id)):
            return None
        origin = origin or {}
        if type(origin) is not dict or origin.get("project_id", project_id) != project_id:
            return None
        shot = {}
        if origin:
            name = review._public_shot_name(origin.get("name"))
            if not name or review._PRIVATE_NAME.search(name):
                return None
            shot["name"] = name
            if origin.get("kind") != "only":
                if type(origin.get("number")) is not int or not 1 <= origin["number"] <= 5:
                    return None
                shot["number"] = origin["number"]
                for field in ("channel_uuid", "shot_uuid", "source_node_instance_id"):
                    shot[field] = str(UUID(origin[field]))
        # Never pass source paths to capture_inputs. freeze_reference_displays needs
        # an existing Task on disk; supply matching in-memory displays instead.
        inputs = review.capture_inputs({"project_id": project_id, "model_id": "kling-4.0",
                                        "_hmb_generation_origin": shot, **dict(snapshot.settings)})
        if inputs["project_id"] != project_id:
            return None
        displays = inputs.pop("_review_displays")
        for ref in snapshot.references:
            row = _review_row(*ref)
            if not row:
                return None
            inputs["references"].append(row[0])
            displays.append(row[1])
        record = {"inputs": inputs, "prompt_sha256": sha256(snapshot.prompt.encode()).hexdigest(),
                  "build": {}, "agent_observation": {}}
        record.update(input_evidence_sha256=review._digest(record),
                      case_id=sha256(generation_id.encode()).hexdigest(), reference_displays=displays)
        card = review.public_evidence(record, local_audio_names=True)
        if (card["project_id"] == project_id and card["schema"] == review.SCHEMA and card["version"] == 1
                and len(card["references"]) == len(snapshot.references)
                and len(json.dumps(card, ensure_ascii=True).encode()) < 1024*1024):
            return card
    except Exception:
        pass
    return None
