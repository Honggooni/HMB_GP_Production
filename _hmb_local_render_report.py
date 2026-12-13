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

from _hmb_broker_config import join_broker_url, normalize_broker_base_url, load_broker_base_url
from _hmb_broker_transport import (
    AI_BROKER_INTERNAL_ORIGIN, _HMBAIBrokerBridge, _broker_load_token, _broker_token_path,
    _broker_read_json, _broker_require_exact_response_url,
)
from _hmb_common import _agent_policy_token_paths, _read_agent_policy_token_blob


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
# Only a random lookup ID may enter a checkpoint. Never persist login data
# or credential digests. A lost proof cannot be replaced by a newer login.
_session_lock = threading.Lock()
_sessions = {}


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


def _sealed_session(origin):
    # Same bounded, read-only credential source as the transport. Do not
    # run legacy migration, unlock DPAPI or visit a remote profile here.
    paths = (_agent_policy_token_paths() if origin == AI_BROKER_INTERNAL_ORIGIN
             else (_broker_token_path(server_url=origin),))
    if any(not p.is_absolute() or p.as_posix().startswith("//") for p in paths):
        raise _ReportFailure("report_account_unverified")
    return hashlib.sha256(_read_agent_policy_token_blob(paths)).digest()


def capture_report_session(broker_url, bridge=None):
    """Pin protected local session evidence only, without contacting the Broker."""
    origin = normalize_broker_base_url(broker_url)
    actor = expected = ""
    if bridge is not None:
        if bridge.server_url != origin or not bridge._reference_auth_lock.acquire(blocking=False):
            return None
        try:
            with bridge._reference_principal_scope() as principal:
                if principal:
                    actor, expected = principal, bridge._reference_auth_digest
                    if not _HASH.fullmatch(actor) or not _HASH.fullmatch(expected):
                        return None
        finally:
            bridge._reference_auth_lock.release()
    sealed = _sealed_session(origin)
    session = uuid4().hex
    if not _session_lock.acquire(blocking=False):
        return None
    try:
        if len(_sessions) >= 256:
            _sessions.pop(next(iter(_sessions)))
        _sessions[session] = (origin, actor, expected, sealed)
    finally:
        _session_lock.release()
    return {"broker_url": origin, "actor_fingerprint": actor, "report_session": session}


def _verified_broker(broker_url, actor, *, report_session=None):
    origin = normalize_broker_base_url(broker_url)
    if report_session is None and (not isinstance(actor, str) or not _HASH.fullmatch(actor)):
        raise _ReportFailure("report_account_unverified")
    if load_broker_base_url() != origin:
        raise _ReportFailure("report_account_changed", retry=True)
    expected = ""
    if report_session is not None:
        with _session_lock:
            proof = _sessions.get(report_session)
        if not proof or proof[:2] != (origin, actor):
            raise _ReportFailure("report_account_unverified")
        if _sealed_session(origin) != proof[3]:
            raise _ReportFailure("report_account_changed", retry=True)
        expected = hashlib.sha256(_broker_load_token(server_url=origin).encode("utf-8")).hexdigest()
        if (proof[2] and proof[2] != expected) or _sealed_session(origin) != proof[3]:
            raise _ReportFailure("report_account_changed", retry=True)
    bridge = _HMBAIBrokerBridge(server_url=origin)
    reply = bridge._request_json("GET", "/api/me", payload=None, timeout=8, expected_auth_digest=expected)
    with bridge._reference_auth_lock:
        bearer = bridge._load_access_token()
        with bridge._reference_principal_scope(reply) as principal:
            if not _HASH.fullmatch(principal or ""):
                raise _ReportFailure("report_account_unverified", retry=True)
            if actor and actor != principal:
                raise _ReportFailure("report_account_changed", retry=True)
    return bridge, bearer, principal


# On Windows a concurrent reader can prevent os.replace. Keep only
# filesystem access serialized. No network, image work or JSON parsing
# runs while this lock is held.
_journal_access = threading.RLock()


def _read_journal(path):
    with _journal_access:
        raw = path.read_bytes()
    return json.loads(raw)


def _write(path, event):
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(event, stream, ensure_ascii=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        with _journal_access:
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
                             source_node_instance_id=None, only_shot_name=None, expected_original_sha256=None,
                             report_session=None, source_snapshot=None):
    """Queue only a completed local video; never submit a new generation."""
    if (generator not in _ROUTES or not _GENERATION.fullmatch(generation_id)
            or not (_HASH.fullmatch(actor_fingerprint) or (actor_fingerprint == "" and report_session is not None))
            or (report_session is not None and not re.fullmatch(r"[a-f0-9]{32}", report_session))
            or not _PROJECT.fullmatch(project_id)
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
    capture_id = None
    with _claim(path) as owned:
        if owned and not path.exists():
            if source_snapshot is not None:
                capture_id = uuid4().hex
            _write_status(path, {"schema": 1, "event_key": key, "broker_url": origin, "actor": actor_fingerprint,
                          **({"report_session": report_session} if report_session is not None else {}),
                          **({"source_capture_id": capture_id} if capture_id else {}),
                          "source_path": str(source), "source_identity": _identity(info),
                          "expected_original_sha256": expected_original_sha256,
                          "metadata": stream_metadata, "state": "pending", "attempts": 0, "next_attempt": 0})
        elif owned:
            previous = _read_journal(path)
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
    if capture_id:
        _wake_source_job(path, source_snapshot, capture_id)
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
    # Encoding can outlast a login. Never replace the verified bearer with
    # a newer one, or send the old one after the active account changed.
    if load_broker_base_url() != bridge.server_url or _broker_load_token(server_url=bridge.server_url) != bearer:
        raise _ReportFailure("report_account_changed", retry=True)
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
        event = _read_journal(path)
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
    if "report_session" in event:
        session = event["report_session"]
        if not isinstance(session, str) or not re.fullmatch(r"[a-f0-9]{32}", session):
            raise _ReportFailure("report_account_unverified")
        bridge, bearer, actor = _verified_broker(event["broker_url"], event["actor"], report_session=session)
        event["actor"] = actor
        event.pop("report_session")
        _write(path, event)
        with _session_lock:
            _sessions.pop(session, None)
    else:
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
            event = _read_journal(path)
            if event["schema"] != 1:
                return None
            if event["state"] == "held" and event.get("last_error") == "report_shot_not_assigned":
                # An earlier client held an otherwise scoped render based on CGT assignment.
                # Keep its captured project, shot, fingerprint and account on the retry.
                event.update(state="pending", next_attempt=0)
                event.pop("last_error", None)
                _write_status(path, event)
            if event["state"] != "pending":
                if event["state"] == "sent" and event.get("source_capture_id"):
                    _wake_source_job(path)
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
            if event.get("source_capture_id"):
                _wake_source_job(path)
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
        event = _read_journal(_outbox() / (event_key + ".json"))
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



# Supplemental, post-save evidence has its own journal. Never put it in the
# generation event, its receipt, provider request, session or workflow.
_CARD_LIMIT = 1 << 20


def _source_path(report):
    return report.with_name(report.stem + ".sources.json")


def _source_scope(report, event):
    m = event["metadata"]
    if (event["schema"] != 1 or m["version"] != 2 or m["model"] != "kling-4.0"
            or m["provider"] != _ROUTES["kling-4.0"]
            or not re.fullmatch("[a-f0-9]{32}", event["source_capture_id"])
            or not _HASH.fullmatch(event["expected_original_sha256"])
            or not _PROJECT.fullmatch(m["project_id"]) or not _HASH.fullmatch(report.stem)
            or report.stem != event["event_key"]
            or report.stem != event_key_for_generation(m["model"], m["generation_id"])
            or normalize_broker_base_url(event["broker_url"]) != event["broker_url"]):
        raise _ReportFailure("sources_invalid_scope")
    return [report.stem, event["broker_url"], event["source_capture_id"], event["expected_original_sha256"],
            m["project_id"], m["generation_id"], m["hmb_shot"]]


def _source_body(card, metadata, *, local_audio_names=False):
    import _hmb_review as review
    def encode(data):
        return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf8")
    body = encode(card)
    blank = review.public_evidence({"inputs": {"project_id": metadata["project_id"]}, "agent_observation": {}})
    if (len(body) > _CARD_LIMIT or not isinstance(card, dict) or card.get("version") != 1
            or card.get("schema") != review.SCHEMA or not _HASH.fullmatch(card.get("client_prompt_sha256", ""))
            or card.get("project_id") != metadata["project_id"]
            or card.get("case_id") != hashlib.sha256(metadata["generation_id"].encode()).hexdigest()
            or not _HASH.fullmatch(card.get("input_evidence_sha256", ""))
            or encode(review.public_evidence(card, local_audio_names=local_audio_names)) != body
            or card.get("agent_observation") != blank["agent_observation"] or card.get("build") != blank["build"]
            or card.get("settings", {}).get("model_id") != metadata["model"]
            or set(card["settings"]) - {"model_id", "resolution", "ratio", "duration"}):
        raise _ReportFailure("sources_invalid_card")
    shot = metadata["hmb_shot"]
    for field in ("shot_uuid", "channel_uuid", "source_node_instance_id", "number", "name"):
        if (card["shot"].get(field) or None) != shot.get(field):
            raise _ReportFailure("sources_shot_mismatch")
    seen = set()
    for row in card["references"]:
        tag = row["role"], row["index"]
        if (tag[0] not in {"first_frame", "last_frame", "image", "video", "audio"}
                or type(tag[1]) is not int or tag[1] < 0 or tag in seen or not _HASH.fullmatch(row["content_sha256"])
                or row["source_identity_sha256"] != row["content_sha256"] or row["content_status"] != "full_sha256"
                or row["kind"] not in {"inline", "local"}):
            raise _ReportFailure("sources_invalid_reference")
        seen.add(tag)
    return body


def _put_source_card(event, task_id, body):
    # This call has no render endpoint. Pin /me, the v2 receipt read and
    # this PUT to the same credential, even if the desktop account changes.
    bridge, bearer, actor = _verified_broker(event["broker_url"], event["actor"])
    if actor != event["actor"]:
        raise _ReportFailure("report_account_changed")
    key = event["event_key"]
    current = _request(bridge, bearer, f"{_EVENT_PATH}/{key}")
    if current is None or _receipt(current, event["metadata"])["task_id"] != task_id:
        raise _ReportFailure("sources_receipt_mismatch")
    if (not bearer or load_broker_base_url() != event["broker_url"]
            or bridge.server_url != event["broker_url"] or bridge._load_access_token() != bearer):
        raise _ReportFailure("report_account_changed")
    digest = hashlib.sha256(body).hexdigest()
    url = join_broker_url(bridge.server_url, f"/api/v1/reviews/tasks/{task_id}/casecard")
    req = Request(url, data=body, method="PUT", headers={
        "Authorization": "Bearer " + bearer, "Content-Type": "application/json",
        "Accept": "application/json", "Idempotency-Key": digest,
    })
    try:
        with bridge._opener.open(req, timeout=5) as response:
            _broker_require_exact_response_url(response, url)
            if response.status not in (200, 201):
                raise _ReportFailure("sources_response_status")
            reply = _broker_read_json(response, max_bytes=2 * _CARD_LIMIT)
    except HTTPError as error:
        code = error.code
        error.close()
        if code == 409:
            raise _ReportFailure("sources_conflict") from None
        raise _ReportFailure(f"sources_http_{code}", retry=code in {408, 429} or 500 <= code <= 599) from None
    if (not isinstance(reply, dict) or type(reply.get("created")) is not bool
            or reply.get("task_id", task_id) != task_id or "casecard" not in reply
            or _source_body(reply["casecard"], event["metadata"]) != body):
        raise _ReportFailure("sources_receipt_mismatch")


def _send_source_card(report):
    import _hmb_review as review
    path = _source_path(report)
    with _claim(path) as owned:
        if not owned or not path.is_file() or path.is_symlink() or path.stat().st_size > 2 * _CARD_LIMIT:
            return
        source = _read_journal(path)
        if source.get("schema") != 1 or source.get("state") != "pending":
            return
        event = _read_journal(report)
        if event["state"] != "sent":
            return
        try:
            scope = _source_scope(report, event)
            receipt = event["receipt"]
            task_id = receipt["task_id"]
            if (not _HASH.fullmatch(event["actor"]) or "report_session" in event
                    or source["scope"] != review._digest(scope) or not re.fullmatch(r"job-[a-f0-9]{32}", task_id)
                    or receipt.get("publication_status") != "published" or receipt.get("status") != "completed"
                    or event["metadata"]["export_sha256"] != event["expected_original_sha256"]
                    or source.get("task_id", task_id) != task_id):
                raise _ReportFailure("sources_unverified_recipient")
            card = source["evidence"]
            body = _source_body(card, event["metadata"], local_audio_names=True)
            if hashlib.sha256(body).hexdigest() != source["digest"]:
                raise _ReportFailure("sources_content_changed")
            # Casecard v1 rejects AIFF filenames. Keep the verified local name in
            # the pending journal, and send the audio role, index and hash as usual.
            if any(row.get("file_name", "").lower().endswith((".aif", ".aiff")) for row in card["references"]):
                body = _source_body(review.public_evidence(card), event["metadata"])
            source["task_id"] = task_id
            _put_source_card(event, task_id, body)
        except _ReportFailure as exc:
            reason, retry = str(exc), exc.retry and str(exc) != "report_account_changed"
        except (ValueError, TypeError, KeyError, AttributeError):
            reason, retry = "sources_invalid_card", False
        except Exception:
            reason, retry = "sources_transport_failed", True
        else:
            source.update(state="sent", reason="")
            source.pop("evidence", None)
            _write(path, source)
            return
        source.update(reason=reason, state="pending" if retry else "held")
        _write(path, source)


def _source_job(report, snapshot=None, expected=None):
    """Freeze only after save. If v2 is still running, its acknowledgement wakes delivery."""
    try:
        path = _source_path(report)
        if snapshot is not None:
            import _hmb_review as review
            from _hmb_kling_publication_media import capture_kling_evidence
            event = _read_journal(report)
            scope = _source_scope(report, event)
            if event["source_capture_id"] != expected:
                return
            meta = event["metadata"]
            origin = meta["hmb_shot"]
            source = {"schema": 1, "scope": review._digest(scope)}
            try:
                card = capture_kling_evidence(snapshot, generation_id=meta["generation_id"],
                                              project_id=meta["project_id"], origin=origin)
                if not card:
                    raise _ReportFailure("sources_unavailable")
                body = _source_body(card, meta, local_audio_names=True)
                source.update(state="pending", evidence=card, digest=hashlib.sha256(body).hexdigest())
            except Exception:
                source.update(state="held", reason="sources_unavailable")
            finally:
                snapshot = None
            with _claim(path) as owned:
                if not owned or path.exists():
                    return
                _write(path, source)
        _send_source_card(report)
    except Exception as error:
        _LOGGER.warning("Kling source record unavailable (%s).", type(error).__name__)


def _wake_source_job(report, snapshot=None, expected=None):
    # Independent of the v2 worker and its retry policy. No source retry
    # may ever resubmit a generation, upload a video or change its status.
    try:
        if snapshot is not None or source_report_status(report.stem).get("state") == "pending":
            threading.Thread(target=_source_job, args=(report, snapshot, expected),
                             name="HMB Kling source publication", daemon=True).start()
    except Exception as error:
        _LOGGER.warning("Kling source publication deferred (%s).", type(error).__name__)


def source_report_status(key):
    """Expose only state and a bounded reason. Empty means no captured source record."""
    if isinstance(key, str) and _HASH.fullmatch(key):
        try:
            path = _source_path(_outbox() / (key + ".json"))
            if path.is_symlink() or path.stat().st_size > 2 * _CARD_LIMIT:
                return {}
            source = _read_journal(path)
            reason = source.get("reason", "")
            if source["state"] in ("sent", "held", "pending") and re.fullmatch(r"[a-z0-9_]{0,64}", reason):
                return {"state": source["state"], "reason": reason}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    return {}
