"""Publish completed local video bundles without submitting another generation."""

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import stat
import threading
import time
import unicodedata
from urllib.error import HTTPError
from urllib.request import Request
from uuid import UUID, uuid4

from _hmb_broker_config import join_broker_url, normalize_broker_base_url
from _hmb_broker_transport import (
    _HMBAIBrokerBridge, _broker_read_json, _broker_require_exact_response_url,
)


_LOGGER = logging.getLogger(__name__)
_EVENT_PATH = "/api/v1/reviews/local-generation-events"
_ROUTES = {"kling-4.0": "griptape_cloud"}
_MIME_TYPES = {"mp4": "video/mp4", "mov": "video/quicktime"}
_MAX_BYTES = 512 * 1024 * 1024
_PARTS = (
    ("original", "file"),
    ("preview", "preview"),
    ("thumbnail", "thumbnail"),
)
_DERIVATIVES = {"preview": ("preview.mp4", "video/mp4"), "thumbnail": ("thumbnail.jpg", "image/jpeg")}
_HASH = re.compile(r"[a-f0-9]{64}\Z")
_GENERATION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}\Z")
_PROJECT = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z")
_WORK_STAGES = frozenset({"thumbnail", "preview", "uploading"})
_worker_lock = threading.Lock()
_wake = threading.Event()
_worker = None
_status_lock = threading.RLock()
_status_subscribers = {}


class _ReportFailure(RuntimeError):
    def __init__(self, reason, *, retry=False):
        super().__init__(reason)
        self.retry = retry


def _outbox():
    base = Path(os.environ["LOCALAPPDATA"]) if os.environ.get("LOCALAPPDATA") else Path.home() / ".local" / "share"
    return base / "HMB_GP_Production" / "local-render-reports"


def _uuid(value):
    return str(UUID(value))


def _event_key(model, generation_id):
    return hashlib.sha256(f"hmb-local-generation-v1\n{_ROUTES[model]}\n{model}\n{generation_id}".encode()).hexdigest()


def event_key_for_generation(generator, generation_id):
    """Return the publication key for exactly one supported saved generation."""
    if (not isinstance(generator, str) or generator not in _ROUTES
            or not isinstance(generation_id, str) or not _GENERATION.fullmatch(generation_id)):
        return ""
    return _event_key(generator, generation_id)


def _identity(value):
    return [value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns]


def _verified_broker(broker_url, actor=None):
    bridge = _HMBAIBrokerBridge(server_url=broker_url)
    reply = bridge._request_json("GET", "/api/me", payload=None, timeout=8)
    with bridge._reference_auth_lock:
        bearer = bridge._load_access_token()
        with bridge._reference_principal_scope(reply) as principal:
            if not _HASH.fullmatch(principal or "") or (actor is not None and actor != principal):
                raise _ReportFailure("report_account_changed", retry=True)
    return bridge, bearer, principal


def capture_report_actor(broker_url):
    """Freeze the authenticated report recipient before paying for a native generation."""
    return _verified_broker(normalize_broker_base_url(broker_url))[2]


def _write(path, event):
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(event, stream, ensure_ascii=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _status(event):
    state = event.get("state")
    if state not in ("pending", "held", "sent"):
        return {}
    status = {"state": state, "reason": event.get("last_error"), "receipt": event.get("receipt")}
    if state == "pending":
        stage = event.get("stage")
        status["stage"] = stage if isinstance(stage, str) and stage in _WORK_STAGES else "waiting"
    elif state == "held":
        status["stage"] = "failed"
    return status


def _notify_status(event):
    with _status_lock:
        key = event["event_key"]
        callbacks = tuple(_status_subscribers.get(key, ()))
        if event.get("state") == "sent":
            _status_subscribers.pop(key, None)
        for callback in callbacks:
            try:
                callback(_status(event))
            except Exception as error:
                _LOGGER.debug("Local render status listener failed (%s).", type(error).__name__)


def _write_status(path, event):
    _write(path, event)
    _notify_status(event)


def _report_stage(path, event, stage):
    if stage in _WORK_STAGES and event.get("stage") != stage:
        event["stage"] = stage
        _write_status(path, event)


@contextmanager
def _claim(path):
    # Hold one fixed byte until this process finishes the event. The OS
    # releases it after a crash, including during an uncertain HTTP request.
    with path.with_suffix(".lock").open("a+b") as stream:
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                yield False
                return
            unlock = lambda: msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            unlock = lambda: fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        try:
            yield True
        finally:
            stream.seek(0)
            unlock()


def enqueue_completed_render(*, broker_url, actor_fingerprint, generator, generation_id, project_id,
                             local_path, shot_name=None, shot_number=None, shot_uuid=None, channel_uuid=None,
                             source_node_instance_id=None, only_shot_name=None, expected_original_sha256=None):
    """Queue only a completed local video; never submit a new generation."""
    if (generator not in _ROUTES or not _GENERATION.fullmatch(generation_id)
            or not _HASH.fullmatch(actor_fingerprint) or not _PROJECT.fullmatch(project_id)
            or (expected_original_sha256 is not None and not _HASH.fullmatch(expected_original_sha256))):
        raise ValueError("Invalid Local render report scope.")
    if only_shot_name is not None:
        if (any(value is not None for value in (shot_name, shot_number, shot_uuid, channel_uuid, source_node_instance_id))
                or not isinstance(only_shot_name, str) or not 1 <= len(only_shot_name) <= 128
                or any(character in '/\\<>:"|*?' or unicodedata.category(character) in {"Cc", "Cf", "Cs"}
                       for character in only_shot_name)):
            raise ValueError("Invalid Only shot scope.")
        shot = {"kind": "only", "name": only_shot_name}
    else:
        if (not isinstance(shot_name, str) or not 1 <= len(shot_name) <= 128
                or any(ord(character) < 32 or ord(character) == 127 for character in shot_name)
                or type(shot_number) is not int or not 1 <= shot_number <= 5):
            raise ValueError("Invalid bound shot scope.")
        shot = {"channel_uuid": _uuid(channel_uuid), "shot_uuid": _uuid(shot_uuid),
                "source_node_instance_id": _uuid(source_node_instance_id), "number": shot_number, "name": shot_name}
    source = Path(local_path).resolve(strict=True)
    info = source.stat()
    extension = source.suffix.lower().lstrip(".")
    if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= _MAX_BYTES or extension not in _MIME_TYPES:
        raise ValueError("The Local render report requires a saved MP4 or MOV.")
    origin = normalize_broker_base_url(broker_url)
    key = _event_key(generator, generation_id)
    stream_metadata = {
        "schema": "hmb-local-generation-event", "version": 2, "event": "generation.completed",
        "provider": _ROUTES[generator], "model": generator, "generation_id": generation_id, "project_id": project_id,
        "hmb_shot": shot,
        "export_bytes": info.st_size, "output_format": extension,
    }
    directory = _outbox()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (key + ".json")
    with _claim(path) as owned:
        if owned and not path.exists():
            _write_status(path, {"schema": 1, "event_key": key, "broker_url": origin, "actor": actor_fingerprint,
                          "source_path": str(source), "source_identity": _identity(info),
                          "expected_original_sha256": expected_original_sha256,
                          "metadata": stream_metadata, "state": "pending", "attempts": 0, "next_attempt": 0})
        elif owned:
            previous = json.loads(path.read_text("utf-8"))
            if (previous.get("state") == "held" and previous.get("last_error") == "report_media_preparation_failed"
                    and previous.get("event_key") == key and previous.get("actor") == actor_fingerprint
                    and previous.get("broker_url") == origin and previous.get("source_path") == str(source)
                    and previous.get("source_identity") == _identity(info)
                    and previous.get("expected_original_sha256") == expected_original_sha256
                    and all(previous["metadata"].get(field) == value for field, value in stream_metadata.items())):
                previous.update(state="pending", next_attempt=0)
                previous.pop("stage", None)
                _write_status(path, previous)
        if not owned and not path.exists():
            raise _ReportFailure("report_outbox_busy", retry=True)
    resume_pending_reports()
    return key


@dataclass(frozen=True)
class _MediaPart:
    header: bytes
    source: Path
    identity: list
    sha256: str

    def __iter__(self):
        with self.source.open("rb") as stream:
            if _identity(os.fstat(stream.fileno())) != self.identity:
                raise _ReportFailure("report_media_changed")
            digest = hashlib.sha256()
            remaining = self.identity[2]
            while remaining:
                block = stream.read(min(1024 * 1024, remaining))
                if not block:
                    raise _ReportFailure("report_media_changed")
                remaining -= len(block)
                digest.update(block)
                yield block
            if _identity(os.fstat(stream.fileno())) != self.identity or digest.hexdigest() != self.sha256:
                raise _ReportFailure("report_media_changed")


@dataclass(frozen=True)
class _MultipartPublication:
    metadata_part: bytes
    parts: tuple[_MediaPart, ...]
    suffix: bytes

    @property
    def length(self):
        return len(self.metadata_part) + sum(len(part.header) + part.identity[2] for part in self.parts) + len(self.suffix)

    def __iter__(self):
        yield self.metadata_part
        for part in self.parts:
            yield part.header
            yield from part
        yield self.suffix


def _request(bridge, bearer, path, *, body=None, boundary="", key=""):
    headers = {"Authorization": "Bearer " + bearer, "Accept": "application/json"}
    if body is not None:
        headers.update({
            "Content-Type": "multipart/form-data; boundary=" + boundary,
            "Content-Length": str(body.length),
            "Idempotency-Key": key,
        })
    request = Request(join_broker_url(bridge.server_url, path), data=body, headers=headers,
                      method="POST" if body is not None else "GET")
    try:
        with bridge._opener.open(request, timeout=180 if body is not None else 12) as response:
            _broker_require_exact_response_url(response, request.full_url)
            return _broker_read_json(response, max_bytes=65536)
    except HTTPError as error:
        code = error.code
        error.close()
        if code == 404 and body is None:
            return None
        raise _ReportFailure(f"report_http_{code}", retry=code in {401, 404, 408, 429} or 500 <= code <= 599) from None


def _receipt(value, metadata, *, legacy=False):
    if (not isinstance(value, dict) or value.get("schema") != "hmb-local-generation-event-result"
            or type(value.get("version")) is not int or value["version"] != 1 or value.get("status") != "completed"
            or value.get("settlement_eligible") is not False or value.get("generation_id") != metadata["generation_id"]
            or value.get("export_sha256") != metadata["export_sha256"]
            or not isinstance(value.get("task_id"), str) or not re.fullmatch(r"job-[a-f0-9]{32}", value["task_id"])
            or (not legacy and value.get("publication_status") != "published")
            or value.get("report_status") not in (None, "reported", "blocked")):
        raise _ReportFailure("report_receipt_mismatch", retry=True)
    return {field: value[field] for field in (
        "task_id", "status", "publication_status", "report_status", "report_error_code",
    ) if field in value}


def _read_identity_and_hash(source, expected=None, *, allow_device_change=False):
    try:
        with source.open("rb") as stream:
            facts = os.fstat(stream.fileno())
            identity = _identity(facts)
            if not stat.S_ISREG(facts.st_mode) or not 0 < facts.st_size <= _MAX_BYTES:
                raise _ReportFailure("report_media_changed")
            if (expected is not None and identity != expected
                    and (not allow_device_change or identity[1:] != expected[1:])):
                raise _ReportFailure("report_media_changed")
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if _identity(os.fstat(stream.fileno())) != identity:
                raise _ReportFailure("report_media_changed")
            return identity, digest
    except FileNotFoundError:
        raise _ReportFailure("report_media_missing") from None


def _bundle_paths(path, event):
    directory = path.with_suffix(".media")
    if directory.resolve() != directory.absolute():
        raise _ReportFailure("report_invalid_event")
    return directory, {"original": Path(event["source_path"]), **{
        role: directory / name for role, (name, _mime) in _DERIVATIVES.items()
    }}


def _refresh_windows_bundle_device_identity(event, paths):
    """Rebind only device numbers after verifying an unchanged complete bundle."""
    metadata = event["metadata"]
    properties = metadata.get("artifacts")
    previous = event.get("bundle_identity")
    source_identity = event.get("source_identity")
    original_hash = event.get("expected_original_sha256")
    roles = set(paths)
    if (os.name != "nt" or metadata.get("version") != 2 or not isinstance(original_hash, str)
            or not _HASH.fullmatch(original_hash) or metadata.get("export_sha256") != original_hash
            or not isinstance(properties, dict) or set(properties) != roles
            or not isinstance(previous, dict) or set(previous) != roles
            or not isinstance(source_identity, list) or len(source_identity) != 4
            or any(type(value) is not int for value in source_identity)
            or not paths["original"].is_absolute()):
        raise _ReportFailure("report_media_changed")

    refreshed = {}
    for role, source in paths.items():
        prior, saved = previous[role], properties[role]
        if (not isinstance(prior, list) or len(prior) != 4 or any(type(value) is not int for value in prior)
                or not isinstance(saved, dict) or type(saved.get("bytes")) is not int or saved["bytes"] != prior[2]
                or not isinstance(saved.get("sha256"), str) or not _HASH.fullmatch(saved["sha256"])
                or source.is_symlink()
                or (role == "original" and (saved["sha256"] != original_hash or source_identity[1:] != prior[1:]))):
            raise _ReportFailure("report_media_changed")
        identity, digest = _read_identity_and_hash(source, prior, allow_device_change=True)
        if digest != saved["sha256"]:
            raise _ReportFailure("report_media_changed")
        refreshed[role] = identity
    # Recheck the directory names after all descriptor reads. The multipart
    # stream still requires exact identity and hash before, during and after IO.
    if any(source.is_symlink() or _identity(source.stat()) != refreshed[role] for role, source in paths.items()):
        raise _ReportFailure("report_media_changed")
    changed = tuple(role for role in paths if previous[role][0] != refreshed[role][0])
    if not changed and source_identity[0] == refreshed["original"][0]:
        return ()
    event.update(source_identity=refreshed["original"], bundle_identity=refreshed)
    return changed or ("original",)


def recover_held_report_device_identity(event_key, *, expected_actor_fingerprint, expected_original_sha256,
                                        requeue=False):
    """Verify or requeue one held event without contacting the server."""
    if (not isinstance(event_key, str) or not _HASH.fullmatch(event_key)
            or not isinstance(expected_actor_fingerprint, str) or not _HASH.fullmatch(expected_actor_fingerprint)
            or not isinstance(expected_original_sha256, str) or not _HASH.fullmatch(expected_original_sha256)
            or type(requeue) is not bool):
        raise ValueError("Invalid Local render recovery identity.")
    path = _outbox() / (event_key + ".json")
    if not path.is_file() or path.is_symlink() or path.parent.resolve() != path.parent.absolute():
        raise _ReportFailure("report_invalid_event")
    with _claim(path) as owned:
        if not owned:
            raise _ReportFailure("report_outbox_busy", retry=True)
        event = json.loads(path.read_text("utf-8"))
        metadata = event["metadata"]
        if (event.get("schema") != 1 or event.get("event_key") != event_key or event.get("state") != "held"
                or event.get("last_error") != "report_media_changed" or event.get("actor") != expected_actor_fingerprint
                or event.get("expected_original_sha256") != expected_original_sha256
                or event_key != event_key_for_generation(metadata.get("model"), metadata.get("generation_id"))
                or metadata.get("provider") != _ROUTES.get(metadata.get("model"))):
            raise _ReportFailure("report_invalid_event")
        _, paths = _bundle_paths(path, event)
        changed = _refresh_windows_bundle_device_identity(event, paths)
        if not changed:
            raise _ReportFailure("report_media_changed")
        if requeue:
            event.update(state="pending", next_attempt=0)
            event.pop("last_error", None)
            event.pop("stage", None)
            _write_status(path, event)
        return {"event_key": event_key, "device_identity_refreshed": list(changed), "requeued": requeue}


def _release_derivatives(path):
    directory = path.with_suffix(".media")
    if directory.resolve() != directory.absolute():
        return
    try:
        for name, _mime in _DERIVATIVES.values():
            (directory / name).unlink(missing_ok=True)
        directory.rmdir()
    except OSError:
        # A staging file still in use can be left for local cleanup.
        pass


def _prepare_bundle(path, event, directory, paths):
    from _hmb_kling_publication_media import build_publication_media

    metadata = event["metadata"]
    original = paths["original"]
    identity, original_hash = _read_identity_and_hash(original, event["source_identity"])
    expected = event.get("expected_original_sha256")
    if expected is not None and original_hash != expected:
        raise _ReportFailure("report_media_changed")
    if not directory.exists():
        try:
            build_publication_media(original, directory, expected_sha256=original_hash,
                                    on_stage=lambda stage: _report_stage(path, event, stage))
        except ValueError as error:
            raise _ReportFailure("report_media_preparation_failed") from error
    found = {"original": (identity, original_hash)}
    for role in _DERIVATIVES:
        if paths[role].is_symlink():
            raise _ReportFailure("report_invalid_event")
        found[role] = _read_identity_and_hash(paths[role])
    if _identity(original.stat()) != identity:
        raise _ReportFailure("report_media_changed")
    metadata.update(version=2, export_sha256=original_hash, artifacts={
        role: {"sha256": digest, "bytes": media_identity[2]}
        for role, (media_identity, digest) in found.items()
    })
    event["bundle_identity"] = {role: media_identity for role, (media_identity, _) in found.items()}
    _write(path, event)


def _send(path, event):
    metadata = event["metadata"]
    key = event["event_key"]
    if (metadata.get("provider") != _ROUTES.get(metadata.get("model"))
            or key != _event_key(metadata["model"], metadata["generation_id"]) or path.stem != key
            or metadata.get("version") not in (1, 2)):
        raise _ReportFailure("report_invalid_event")
    bridge, bearer, _actor = _verified_broker(event["broker_url"], event["actor"])
    if "export_sha256" in metadata:
        existing = _request(bridge, bearer, f"{_EVENT_PATH}/{key}")
        if existing is not None:
            return _receipt(existing, metadata, legacy=metadata["version"] == 1)
    directory, paths = _bundle_paths(path, event)
    if "artifacts" not in metadata:
        _prepare_bundle(path, event, directory, paths)
    if set(metadata["artifacts"]) != {role for role, _field in _PARTS}:
        raise _ReportFailure("report_invalid_event")
    live_identities = {role: _identity(source.stat()) for role, source in paths.items()}
    if os.name == "nt" and any(live_identities[role] != event["bundle_identity"][role] for role in paths):
        if _refresh_windows_bundle_device_identity(event, paths):
            _write(path, event)
            live_identities = event["bundle_identity"]

    boundary = "hmb-local-generation-" + uuid4().hex
    extension = metadata["output_format"]
    metadata_part = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\nContent-Type: application/json\r\n\r\n'
        + json.dumps(metadata, ensure_ascii=False, separators=(",", ":"))
    ).encode("utf-8")
    formats = {"original": (f"generation.{extension}", _MIME_TYPES[extension]), **_DERIVATIVES}
    parts = []
    for role, field in _PARTS:
        identity = event["bundle_identity"][role]
        properties = metadata["artifacts"][role]
        if (live_identities[role] != identity or paths[role].is_symlink()
                or properties["bytes"] != identity[2] or not _HASH.fullmatch(properties["sha256"])):
            raise _ReportFailure("report_media_changed")
        filename, mime = formats[role]
        header = (f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"'
                  f'\r\nContent-Type: {mime}\r\n\r\n').encode("ascii")
        parts.append(_MediaPart(header, paths[role], identity, properties["sha256"]))
    body = _MultipartPublication(metadata_part, tuple(parts), f"\r\n--{boundary}--\r\n".encode())
    _report_stage(path, event, "uploading")
    return _receipt(_request(bridge, bearer, _EVENT_PATH, body=body, boundary=boundary, key=key), metadata)


def _attempt(path):
    with _claim(path) as owned:
        if not owned:
            return time.time() + 10
        try:
            event = json.loads(path.read_text("utf-8"))
            if event["schema"] != 1:
                return None
            if event["state"] == "held" and event.get("last_error") == "report_shot_not_assigned":
                # An earlier client held an otherwise scoped render based on CGT assignment.
                # Keep its captured project, shot, fingerprint and account on the retry.
                event.update(state="pending", next_attempt=0)
                event.pop("last_error", None)
                _write_status(path, event)
            if event["state"] != "pending":
                return None
            if event["next_attempt"] > time.time():
                return event["next_attempt"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if event.pop("stage", None) is not None:
            _write_status(path, event)
        try:
            receipt = _send(path, event)
        except _ReportFailure as error:
            reason, retry = str(error), error.retry
        except (KeyError, TypeError, ValueError):
            reason, retry = "report_invalid_event", False
        except Exception as error:
            reason, retry = type(error).__name__, True
        else:
            event.update(state="sent", receipt=receipt)
            event.pop("last_error", None)
            event.pop("stage", None)
            _write_status(path, event)
            _release_derivatives(path)
            return None
        event["last_error"] = reason
        event["attempts"] += 1
        event["state"] = "pending" if retry else "held"
        event["next_attempt"] = time.time() + min(120, 5 * 2 ** min(event["attempts"] - 1, 5))
        event.pop("stage", None)
        _write_status(path, event)
        return event["next_attempt"] if retry else None


def _drain():
    global _worker
    try:
        while True:
            _wake.clear()
            retry_times = []
            for path in sorted(_outbox().glob("*.json")):
                if _HASH.fullmatch(path.stem):
                    retry_at = _attempt(path)
                    if retry_at is not None:
                        retry_times.append(retry_at)
            with _worker_lock:
                if not retry_times and not _wake.is_set():
                    _worker = None
                    return
            _wake.wait(max(0.1, min(retry_times) - time.time()) if retry_times else 0)
    except Exception as error:
        _LOGGER.warning("Local render report outbox paused (%s).", type(error).__name__)
    finally:
        with _worker_lock:
            if _worker is threading.current_thread():
                _worker = None


def resume_pending_reports():
    """Resume the user's existing reports without making any generation requests."""
    global _worker
    if not _outbox().is_dir():
        return
    with _worker_lock:
        _wake.set()
        if _worker is None:
            _worker = threading.Thread(target=_drain, name="HMB Local render reports", daemon=True)
            _worker.start()


def report_status(event_key):
    """Return a public-safe delivery status for an existing Local report."""
    if not isinstance(event_key, str) or not _HASH.fullmatch(event_key):
        return {}
    try:
        event = json.loads((_outbox() / (event_key + ".json")).read_text("utf-8"))
        if event.get("schema") != 1 or event.get("event_key") != event_key:
            return {}
        return _status(event)
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def subscribe_report_status(event_key, callback):
    """Observe one job's durable status and future updates, including short encoder stages."""
    if not isinstance(event_key, str) or not _HASH.fullmatch(event_key) or not callable(callback):
        raise ValueError("Invalid Local render status subscription.")
    with _status_lock:
        initial = report_status(event_key)
        if initial.get("state") != "sent":
            _status_subscribers.setdefault(event_key, set()).add(callback)
        if initial:
            try:
                callback(initial)
            except Exception as error:
                _LOGGER.debug("Local render status listener failed (%s).", type(error).__name__)

    def unsubscribe():
        with _status_lock:
            observers = _status_subscribers.get(event_key)
            if observers is not None:
                observers.discard(callback)
                if not observers:
                    _status_subscribers.pop(event_key, None)

    return unsubscribe
