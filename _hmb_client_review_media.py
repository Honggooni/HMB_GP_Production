"""Publish poster/preview media for an existing completed Broker task from this workstation."""
from __future__ import annotations

import asyncio
from concurrent.futures import CancelledError, Future, wait
from contextlib import contextmanager, suppress
import errno
import hashlib
import http.client
import io
import json
import logging
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request
from uuid import UUID, uuid4
from weakref import WeakSet, WeakValueDictionary

from _hmb_broker_config import join_broker_url, normalize_broker_base_url
from _hmb_color_lut import ColorLUTError, make_review_media

_LOG = logging.getLogger(__name__)
_SHA = re.compile(r"[a-f0-9]{64}\Z")
PUBLIC_GALLERY_MODELS = ("Kling", "Seedance", "Seedance 2.6", "BytePlus", "Local")
_TASK = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,255}\Z")
_CHUNK = 1024 * 1024
_MAX_SOURCE_BYTES = 16 * 1024**3
_SOURCE_EXTENSIONS = (".mov", ".mp4", ".m4v", ".webm")
_HEARTBEAT = 8
_WORK_SLOTS = threading.BoundedSemaphore(3)
# A disconnected node can abandon a promise without cancelling it. Release its claim
# without performing a competing download while its disposition remains unknown.
_SOURCE_WAIT_SECONDS = 30 * 60
_LOCK = threading.RLock()
_ACTIVE = {}
_PENDING_PATH = "/api/v1/reviews/color-lut/manual/workstation-pending"
_DISCOVERY_TASK = re.compile(r"job-(?:mybox-)?[a-f0-9]{32}\Z")
_DISCOVERY_INTERVAL = 5
_DISCOVERY_BRIDGES = {}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _task_path(task):
    _require(isinstance(task, str) and _TASK.fullmatch(task), "Invalid Broker task identity")
    return "/api/v1/reviews/tasks/" + quote(task, safe="") + "/workstation-media"


def _url(origin, route, task):
    # The server can return the API path or that path behind its mount. On a
    # gateway mounted at /api the leading /api in /api/v1 belongs to the API.
    mount = urlsplit(origin).path
    if isinstance(route, str) and mount and route.startswith(mount + "/api/v1/"):
        route = route[len(mount):]
    url = join_broker_url(origin, route)
    path = urlsplit(url[len(origin):]).path
    _require(path.startswith("/api/v1/") and quote(task, safe="") in path.split("/"),
             "Broker media route is not bound to the completed task")
    return url


class _Session:
    def __init__(self, bridge):
        self.origin = normalize_broker_base_url(bridge.server_url)
        self.opener = bridge._opener
        self.token = bridge._load_access_token()
        _require(isinstance(self.token, str) and self.token, "Broker login required")

    def open(self, url, *, data=None, headers=None, timeout=20):
        request = Request(url, data=data, headers={"Authorization": "Bearer " + self.token, **(headers or {})},
                          method="POST" if data is not None else "GET")
        response = self.opener.open(request, timeout=timeout)
        if response.geturl() != url:
            response.close()
            raise ValueError("Broker media response changed its URL")
        return response

    def get_json(self, url, *, headers=None, timeout=20):
        with self.open(url, headers={"Accept": "application/json", **(headers or {})}, timeout=timeout) as response:
            _require(response.status == 200, "Unexpected Broker metadata status")
            return _read_json(response)


def _read_json(response):
    data = response.read(65537)
    _require(len(data) <= 65536, "Oversized Broker metadata")
    obj = json.loads(data)
    _require(isinstance(obj, dict), "Invalid Broker media response")
    return obj


class _WorkstationHandoff(Exception):
    """A confirmed broker ownership change ends local work."""


class _WorkstationLease:
    def __init__(self, session, endpoint, task, sha, key, cancel_event):
        self.session, self.endpoint = session, endpoint
        self.task, self.sha = task, sha
        self.headers = {"X-HMB-Source-SHA256": sha, "Idempotency-Key": key, "Content-Length": "0"}
        self.state = "waiting"
        self.cancel_event = cancel_event if cancel_event is not None else threading.Event()
        self._sending = threading.Lock()

    def confirm(self):
        """Renew ownership now, returning the confirmed state before a sidecar upload."""
        with self._sending:
            if self.state != "waiting":
                return self.state
            with self.session.open(self.endpoint, data=b"", headers=self.headers, timeout=4) as response:
                if response.status == 204:
                    return self.state
                _require(response.status == 200, "Heartbeat declined")
                result = _read_json(response)
            _require(result.get("task_id") == self.task and result.get("state") in ("waiting", "ready", "fallback")
                     and result.get("source_sha256", self.sha) == self.sha, "Invalid workstation heartbeat receipt")
            self.state = result["state"]
            if self.state != "waiting":
                self.cancel_event.set()
            return self.state

    def check(self):
        if self.state != "waiting":
            raise _WorkstationHandoff(self.state)
        if self.cancel_event.is_set():
            raise CancelledError()


@contextmanager
def workstation_media_heartbeat(bridge, *, heartbeat_url, task_id, source_sha256, idempotency_key, cancel_event=None):
    """Maintain the broker claim until local media publishing ends; never refresh credentials."""
    session = bridge if isinstance(bridge, _Session) else _Session(bridge)
    endpoint = _url(session.origin, heartbeat_url, task_id)
    _require(endpoint == join_broker_url(session.origin, _task_path(task_id) + "/heartbeat")
             and isinstance(source_sha256, str) and _SHA.fullmatch(source_sha256) and _valid_key(idempotency_key),
             "Invalid workstation heartbeat identity")
    stop = threading.Event()
    lease = _WorkstationLease(session, endpoint, task_id, source_sha256, idempotency_key, cancel_event)

    def renew():
        try:
            lease.confirm()
        except HTTPError as exc:
            exc.close()
        except (OSError, ValueError, http.client.HTTPException):
            pass

    def beat():
        due = first_beat + _HEARTBEAT
        while lease.state == "waiting" and not stop.wait(max(0, due - time.monotonic())):
            due = time.monotonic() + _HEARTBEAT
            renew()

    first_beat = time.monotonic()
    lease.confirm()
    thread = threading.Thread(target=beat, name="HMBReviewHeartbeat", daemon=True)
    thread.start()
    try:
        yield lease
    finally:
        stop.set()
        thread.join()


def _valid_key(key):
    return isinstance(key, str) and bool(_SHA.fullmatch(key))


def _state(session, task):
    # An unprepared source can take up to 30 seconds to fingerprint on the Broker.
    state = session.get_json(join_broker_url(session.origin, _task_path(task)), timeout=35)
    _require(state.get("task_id") == task and state.get("state") in ("waiting", "ready", "fallback") and
             isinstance(state.get("source_sha256"), str) and _SHA.fullmatch(state["source_sha256"]),
             "Invalid Broker workstation media state")
    if state["state"] == "waiting":
        _require(type(state.get("source_bytes")) is int and 0 < state["source_bytes"] <= _MAX_SOURCE_BYTES and
                 _valid_key(state.get("idempotency_key")), "Invalid Broker original identity")
        base = _task_path(task)
        normal_original = base.removesuffix("/workstation-media") + "/download"
        private_original = "/api/v1/only/my-box/items/" + quote(task, safe="") + "/media?download=1"
        expected = {"heartbeat_url": (base + "/heartbeat",),
                    "original_url": (private_original if task.startswith("job-mybox-") else normal_original,),
                    "upload_url": (base, base.removesuffix("workstation-media") + "color-lut/media")}
        for field, routes in expected.items():
            actual = _url(session.origin, state[field], task)
            _require(any(actual == join_broker_url(session.origin, route) for route in routes), "Unexpected " + field)
    return state


def get_workstation_media_state(bridge, task_id):
    """Authenticated read for an already negotiated pc-v1 task, without download or submission."""
    return _state(_Session(bridge), task_id)


def _cache_directory(session, task, state):
    me = session.get_json(join_broker_url(session.origin, "/api/me"))
    principal = me.get("id", me.get("user_id"))
    if type(principal) is not int or principal <= 0:
        principal = me.get("username")
        _require(isinstance(principal, str) and 0 < len(principal) <= 256, "Missing authenticated account identity")
    key = hashlib.sha256(json.dumps([session.origin, principal, task], ensure_ascii=True).encode()).hexdigest()
    root = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".cache"))
    return root / "HMB_GP_Production" / "ReviewMedia" / key / state["source_sha256"]


@contextmanager
def _file_lock(directory, lease=None):
    """OS locks release on process exit, including exit during a large original download."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "work.lock").open("a+b") as lock:
        lock.seek(0)
        waited = False
        while True:
            if lease is not None:
                lease.check()
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                waited = True
                time.sleep(.15)
        # Closing the descriptor releases the lock on both platforms.
        yield waited


def _valid_file(path, length, sha, lease=None):
    if not path.is_file() or path.stat().st_size != length:
        return False
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        while block := stream.read(_CHUNK):
            if lease is not None:
                lease.check()
            digest.update(block)
    return digest.hexdigest() == sha


def _verified_local_path(path, length, sha, lease=None):
    try:
        resolved = path.resolve(strict=True)
        if resolved.suffix.lower() in _SOURCE_EXTENSIONS and _valid_file(resolved, length, sha, lease):
            return resolved
    except (OSError, RuntimeError, ValueError):
        # A node's result or a recorded location can disappear between callbacks.
        pass
    return None


def _save_stream(stream, directory, length, sha, lease=None):
    digest, size = hashlib.sha256(), 0
    temporary = directory / "source.part"
    try:
        with temporary.open("wb") as out:
            while True:
                if lease is not None:
                    lease.check()
                block = stream.read(min(_CHUNK, length - size + 1))
                if not block:
                    break
                size += len(block)
                _require(size <= length, "Original exceeds the authorized size")
                digest.update(block)
                out.write(block)
            if size < length:
                raise EOFError("Original ended before its authorized length")
            _require(digest.hexdigest() == sha, "Original SHA-256 mismatch")
            out.flush()
            os.fsync(out.fileno())
        with temporary.open("rb") as verified:
            head = verified.read(16)
        suffix = ".mov"
        if head.startswith(b"\x1a\x45\xdf\xa3"):
            suffix = ".webm"
        elif head.startswith(b"\x00\x00\x01") or head[4:11] == b"ftypM4V":
            suffix = ".m4v"
        elif head[4:8] == b"ftyp" and head[8:12] != b"qt  ":
            suffix = ".mp4"
        dest = directory / ("source" + suffix)
        if lease is not None:
            lease.check()
        os.replace(temporary, dest)
        return dest
    finally:
        temporary.unlink(missing_ok=True)


def _original(session, task, state, directory, local_source, lease=None):
    length, sha = state["source_bytes"], state["source_sha256"]
    pointer = directory / "local-source.json"
    if local_source is not None and not isinstance(local_source, bytes):
        path = _verified_local_path(Path(local_source), length, sha, lease)
        if path is not None:
            temporary = pointer.with_suffix(".tmp")
            try:
                temporary.write_text(json.dumps({"path": str(path)}, ensure_ascii=True), encoding="utf-8")
                os.replace(temporary, pointer)
            finally:
                temporary.unlink(missing_ok=True)
            return path
    for suffix in _SOURCE_EXTENSIONS:
        cached = directory / ("source" + suffix)
        if _valid_file(cached, length, sha, lease):
            return cached
    if isinstance(local_source, bytes):
        with io.BytesIO(local_source) as stream:
            return _save_stream(stream, directory, length, sha, lease)
    if pointer.is_file():
        try:
            with pointer.open("rb") as record:
                path = Path(json.loads(record.read(16384))["path"])
            if path.is_absolute() and path != local_source:
                path = _verified_local_path(path, length, sha, lease)
                if path is not None:
                    return path
        except (OSError, KeyError, ValueError, TypeError):
            pass
    url = _url(session.origin, state["original_url"], task)
    for attempt in range(2):
        if lease is not None:
            lease.check()
        try:
            with session.open(url, headers={"Accept": "video/quicktime, video/mp4, video/webm, video/x-m4v",
                                            "Accept-Encoding": "identity"},
                              timeout=120) as response:
                _require(response.status == 200 and not response.headers.get("Content-Range") and
                         response.headers.get("Content-Encoding", "identity").lower() == "identity",
                         "Invalid original media response")
                advertised = response.headers.get("Content-Length")
                _require(advertised is None or advertised == str(length), "Broker original Content-Length mismatch")
                return _save_stream(response, directory, length, sha, lease)
        except (HTTPError, URLError, ConnectionError, TimeoutError, EOFError, http.client.IncompleteRead) as exc:
            if isinstance(exc, HTTPError):
                exc.close()
                if exc.code not in (408, 429, 502, 503, 504):
                    raise
            if attempt:
                raise
            time.sleep(.25)


def _attach(session, task, state, poster, preview, lease):
    url = _url(session.origin, state["upload_url"], task)
    def body():
        for path in (poster, preview):
            with path.open("rb") as stream:
                while block := stream.read(_CHUNK):
                    lease.check()
                    yield block
    poster_bytes = poster.stat().st_size
    lease.check()
    with session.open(url, data=body(), timeout=180, headers={"Content-Type": "application/octet-stream",
            "X-HMB-Source-SHA256": state["source_sha256"], "Idempotency-Key": state["idempotency_key"],
            "X-HMB-Poster-Bytes": str(poster_bytes), "Content-Length": str(poster_bytes + preview.stat().st_size)}) as resp:
        _require(resp.status in (200, 201), "Unexpected media upload response")
        result = _read_json(resp)
    _require(result.get("derived_task_id") == task and result.get("state") == "ready" and
             result.get("source_sha256") == state["source_sha256"], "Unconfirmed workstation media receipt")


def _work(session, task, local_source):
    try:
        caps = session.get_json(join_broker_url(session.origin, "/api/v1/reviews/capabilities"))
        if caps.get("workstation_review_media") != "pc-v1" or caps.get("workstation_fallback_seconds") != 30:
            return {"state": "unsupported"}
        state = _state(session, task)
    except HTTPError as exc:
        if exc.code not in (404, 405, 501):
            raise
        exc.close()
        return {"state": "unsupported"}
    sha = state["source_sha256"]
    receipt = {"state": "ready", "derived_task_id": task, "source_sha256": sha}
    if state["state"] != "waiting":
        return {**receipt, "state": state["state"]}
    _require(_url(session.origin, state["upload_url"], task) == join_broker_url(session.origin, _task_path(task)),
             "This task requires the existing LUT-specific publishing operation")
    with workstation_media_heartbeat(session, heartbeat_url=state["heartbeat_url"], task_id=task,
            source_sha256=sha, idempotency_key=state["idempotency_key"]) as lease:
        try:
            lease.check()
            claimed_at = time.monotonic()
            directory = _cache_directory(session, task, state)
            if isinstance(local_source, Future):
                deadline = time.monotonic() + _SOURCE_WAIT_SECONDS
                while not local_source.done():
                    lease.check()
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError("The original source did not finish")
                    wait((local_source,), timeout=min(.25, remaining))
                lease.check()
                local_source = local_source.result()
            with _file_lock(directory, lease) as waited:
                while not _WORK_SLOTS.acquire(timeout=.25):
                    lease.check()
                try:
                    lease.check()
                    recheck = waited or time.monotonic() - claimed_at >= _HEARTBEAT
                    return _publish_locked(session, task, state, receipt, directory, local_source, recheck, lease)
                finally:
                    _WORK_SLOTS.release()
        except _WorkstationHandoff as handoff:
            return {**receipt, "state": handoff.args[0]}
        except (OSError, http.client.HTTPException, ColorLUTError):
            if lease.state != "waiting":
                return {**receipt, "state": lease.state}
            raise


def _publish_locked(session, task, state, receipt, directory, local_source, waited, lease):
    sha = state["source_sha256"]
    completed = directory / "receipt.json"
    if waited or completed.exists():
        current = _state(session, task)
        _require(current["source_sha256"] == sha, "The workstation source changed while waiting")
        if current["state"] != "waiting":
            return {**receipt, "state": current["state"]}
        _require(current["idempotency_key"] == state["idempotency_key"], "The workstation upload key changed")
        state = current
    lease.check()
    original = _original(session, task, state, directory, local_source, lease)
    with tempfile.TemporaryDirectory(prefix="encode-", dir=directory) as work:
        lease.check()
        try:
            poster, preview = make_review_media(original, Path(work), lease.cancel_event, expected_sha256=sha)
        except (ColorLUTError, OSError):
            lease.check()
            if original.parent == directory or _verified_local_path(original, state["source_bytes"], sha, lease) is not None:
                raise
            # An external result can move or change after verification, even mid-encode.
            # Retry once from the same task's verified cache or authenticated original.
            original = _original(session, task, state, directory, None, lease)
            lease.check()
            poster, preview = make_review_media(original, Path(work), lease.cancel_event, expected_sha256=sha)
        lease.confirm()
        lease.check()
        try:
            _attach(session, task, state, poster, preview, lease)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            if isinstance(exc, HTTPError):
                exc.close()
            # Acceptance and the network response can happen on opposite sides of a disconnect.
            current = _state(session, task)
            if current["source_sha256"] != sha or current["state"] == "waiting":
                raise
            if current["state"] == "fallback":
                return {**receipt, "state": "fallback"}
    temporary = completed.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
        os.replace(temporary, completed)
    except OSError as exc:
        # A verified Broker receipt remains valid even when this PC cannot cache it.
        _LOG.warning("Confirmed review media receipt could not be cached (%s).", type(exc).__name__)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
    return receipt


def schedule_completed_review_media(bridge, task_id, *, local_source=None, private=False) -> Future:
    """Schedule independent media work, optionally sharing the node's pending original Future."""
    try:
        _task_path(task_id)
        _require(bool(private) == task_id.startswith("job-mybox-"), "Private task scope mismatch")
        origin = normalize_broker_base_url(bridge.server_url)
        # Regular generation has already authenticated this bridge. For an injected
        # origin-scoped session, share only that exact bridge until GET /api/me.
        fingerprint = getattr(bridge, "_reference_auth_digest", "")
        identity = fingerprint or id(bridge)
        key = (origin, identity, task_id)
        with _LOCK:
            active = _ACTIVE.get(key)
            if active is not None and not active.done():
                return active
            job = Future()
            _ACTIVE[key] = job
            def run():
                try:
                    if job.set_running_or_notify_cancel():
                        # A missing credential can invoke legacy migration I/O. Keep
                        # all authentication and network work off the caller's thread.
                        session = _Session(bridge)
                        _require(session.origin == origin and (not fingerprint or
                                 hashlib.sha256(session.token.encode()).hexdigest() == fingerprint),
                                 "Broker account changed before media preparation")
                        job.set_result(_work(session, task_id, local_source))
                except Exception as exc:
                    if not isinstance(exc, CancelledError):
                        _LOG.warning("Review media preparation deferred (%s).", type(exc).__name__)
                    job.set_exception(exc)
                finally:
                    with _LOCK:
                        if _ACTIVE.get(key) is job:
                            del _ACTIVE[key]
            # A queue of large downloads must not delay the start of another task's
            # 30-second Broker claim. Only transfer and encoding occupy the heavy slots.
            try:
                threading.Thread(target=run, name="HMBReviewMedia", daemon=True).start()
            except RuntimeError:
                del _ACTIVE[key]
                raise
            return job
    except Exception as exc:
        job = Future()
        job.set_exception(exc)
        return job


def _pending_review_tasks(session):
    result = session.get_json(
        join_broker_url(session.origin, _PENDING_PATH), headers={"X-HMB-Workstation-MyBox": "1"},
    )
    tasks = result.get("tasks")
    _require(
        result.get("protocol") == "pc-v1" and isinstance(tasks, list)
        and len(tasks) <= 4
        and all(isinstance(task, str) and _DISCOVERY_TASK.fullmatch(task) for task in tasks),
        "Invalid Broker workstation pending response",
    )
    return tuple(dict.fromkeys(tasks))


def start_pending_review_media(bridge):
    """Discover eligible completions while a verified desktop account is active."""
    origin = normalize_broker_base_url(bridge.server_url)
    fingerprint = bridge._reference_auth_digest
    if not fingerprint:
        return
    key = origin, fingerprint
    with _LOCK:
        active = _DISCOVERY_BRIDGES.get(key)
        if active is not None:
            active.add(bridge)
            return
        bridges = WeakSet((bridge,))
        _DISCOVERY_BRIDGES[key] = bridges

    def run():
        try:
            while True:
                with _LOCK:
                    current = next((item for item in bridges if item.server_url == origin
                                    and item._reference_auth_digest == fingerprint), None)
                    if current is None:
                        del _DISCOVERY_BRIDGES[key]
                        return
                try:
                    session = _Session(current)
                    if session.origin == origin and hashlib.sha256(session.token.encode()).hexdigest() == fingerprint:
                        for task in _pending_review_tasks(session):
                            if current._reference_auth_digest != fingerprint:
                                break
                            schedule_completed_review_media(current, task, private=task.startswith("job-mybox-"))
                except HTTPError as error:
                    error.close()
                    if error.code in (401, 403, 404, 405):
                        return
                except (OSError, ValueError, RuntimeError, http.client.HTTPException) as error:
                    _LOG.debug("Workstation media discovery deferred (%s).", type(error).__name__)
                finally:
                    del current
                time.sleep(_DISCOVERY_INTERVAL)
        finally:
            with _LOCK:
                if _DISCOVERY_BRIDGES.get(key) is bridges:
                    del _DISCOVERY_BRIDGES[key]

    try:
        threading.Thread(target=run, name="HMBReviewDiscovery", daemon=True).start()
    except RuntimeError:
        with _LOCK:
            del _DISCOVERY_BRIDGES[key]
        raise


# Local history is independent of both the active render and review uploads.
# Saved graphs contain only opaque identifiers. Never open a path or act on a
# broker task supplied by the browser, a pasted workflow or the current Shot.
VIDEO_GALLERY = "HMB_SEEDANCE_GALLERY"
VIDEO_HISTORY = "HMB_VIDEO_GENERATION_HISTORY"
_CARD_ID = re.compile(r"[0-9a-f]{32}\Z")
_GALLERY_SLOTS = threading.BoundedSemaphore(2)
_GALLERY_CACHE_LOCKS = WeakValueDictionary()
_GALLERY_LIMIT = 64
_GALLERY_INDEX_LOCK = threading.RLock()


def _gallery_root():
    from _hmb_review import review_root
    return review_root() / "video-gallery"


def _gallery_scope(origin):
    """Same stable identity as shot routing. Never key on the model, label or slot number."""
    if not isinstance(origin, dict):
        return ""
    try:
        identity = [UUID(str(origin[name])) for name in ("channel_uuid", "shot_uuid")]
    except (KeyError, ValueError):
        return ""
    if not all(part.int for part in identity):
        return ""
    return hashlib.sha256(b"".join(part.bytes for part in identity)).hexdigest()


def _card_ids(values):
    if not isinstance(values, list):
        return []
    return list(dict.fromkeys(k for k in values[:_GALLERY_LIMIT] if isinstance(k, str) and _CARD_ID.fullmatch(k)))


def _history_refs(value):
    history = dict(version=1, ids=_card_ids(value.get("ids")), removed=_card_ids(value.get("removed")))
    # No scope denotes a legacy save. An explicit empty scope denotes Only.
    if "scope" in value:
        history["scope"] = value["scope"]
        waiting = _card_ids(value.get("pending_ids"))[:_GALLERY_LIMIT - len(history["ids"])]
        if waiting:
            history["pending_ids"] = waiting
    return history


def _gallery_index(scope, *, add=(), remove=(), restore=()):
    """Merge opaque IDs on this PC. A stale save must not undo a user's list removal."""
    import _hmb_review as review
    path = _gallery_root() / "shots" / (scope + ".json")
    with _GALLERY_INDEX_LOCK:
        previous = review._read(path) or {}
        removed = list(dict.fromkeys([*remove, *_card_ids(previous.get("removed"))]))[:_GALLERY_LIMIT]
        order = dict.fromkeys([*add, *_card_ids(previous.get("ids")), *restore])
        ids = [key for key in order if key not in removed][:_GALLERY_LIMIT]
        data = {"version": 1, "ids": ids, "removed": removed}
        if (add or remove or restore) and data != previous:
            review._write(path, data)
        return data


def _gallery_record_id(record):
    scope = [record[k] for k in ("model", "generation_id", "sha256", "path")]
    return hashlib.sha256(json.dumps(scope).encode()).hexdigest()[:32]


def _public_gallery_record(key, record, scope, *, require_scope):
    # My Box cards are published only by their account's controller. A saved
    # identifier or a matching filename is never authority to recover one.
    return (record and _gallery_record_id(record) == key and _SHA.fullmatch(record["sha256"])
            and record.get("scope", None if require_scope else scope) == scope
            and record.get("private") is False and not str(record.get("generation_id", "")).startswith("job-mybox-")
            and record["model"] in PUBLIC_GALLERY_MODELS)


def _gallery_saved_at(record):
    value = record.get("saved_at")
    return value if type(value) is int and 0 < value < 2**53 else 0


def _gallery_order(records, indexed=(), *, latest=""):
    # Only verified local sidecars supply save times. Stable sorting retains
    # the Shot index order for ties and originals predating saved_at.
    keys = dict.fromkeys([*(key for key in indexed if key in records), *records])
    return sorted(keys, key=lambda key: (key == latest, _gallery_saved_at(records[key])),
                  reverse=True)[:_GALLERY_LIMIT]


def _expanded_records(scope, history):
    """Read one inactive row off the editor thread. Never restore or write its index on open."""
    import _hmb_review as review

    history = (_history_refs(history) if history.get("version") == 1 and history.get("scope") == scope else {})
    index = _gallery_index(scope)
    removed = set(index["removed"]) | set(history.get("removed", ()))
    indexed = set(index["ids"])
    records = {}
    for key in dict.fromkeys(index["ids"] + history.get("ids", []) + history.get("pending_ids", [])):
        if key in removed or len(records) >= _GALLERY_LIMIT:
            continue
        try:
            record = review._read(_gallery_root() / (key + ".json"))
            # Only a previously indexed card can predate explicit scope in
            # its sidecar. A saved ID alone requires the exact channel/Shot.
            if (_public_gallery_record(key, record, scope, require_scope=key not in indexed)
                    and isinstance(record["path"], str) and Path(record["path"]).is_absolute()
                    and Path(record["path"]).suffix.lower() in _SOURCE_EXTENSIONS):
                records[key] = record
        except (ValueError, TypeError, KeyError, OSError):
            continue
    return {key: records[key] for key in _gallery_order(records)}


def _gallery_reported(key, record, *, persist=False):
    """Merge a receipt shared by copies of this exact saved video, including late stamp writes."""
    import _hmb_review as review
    path = _gallery_root() / (key + ".json")
    with _GALLERY_INDEX_LOCK:
        if record.get("reported") is not True:
            stored = review._read(path)
            if (stored and stored.get("reported") is True and stored.get("private") is False
                    and all(stored.get(k) == record[k] for k in ("model", "generation_id", "sha256", "path"))):
                record["reported"] = True
        if persist:
            review._write(path, record)
        return record.get("reported") is True


def _gallery_stamp(path, *, details=None):
    info = details if details is not None else path.stat()
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]


def _legacy_gallery_original(source, workspace):
    """Read only an existing workspace or shot original. Never scan for a replacement."""
    from _hmb_project import PRODUCTION_PROJECTS_ROOT, relocate_production_projects_path, resolve_project_drive_path
    from _hmb_video_tools import probe_video

    path = Path(relocate_production_projects_path(source))
    if (not path.is_absolute() or path.drive.startswith("\\\\") or ".." in path.parts
            or path.suffix.lower() not in _SOURCE_EXTENSIONS):
        return None
    projects = Path(PRODUCTION_PROJECTS_ROOT)
    workspace = resolve_project_drive_path(Path(workspace), strict=True)
    if path.is_relative_to(projects):
        parts = path.relative_to(projects).parts
        if len(parts) < 6 or tuple(s.lower() for s in parts[1:4]) != ("pipelines", "shot", "ai_shot"):
            return None
    elif not path.is_relative_to(workspace) or path.is_relative_to(_gallery_root()):
        return None
    with _GALLERY_SLOTS:
        if resolve_project_drive_path(path, strict=True) != path or not path.is_file():
            return None
        stamp = _gallery_stamp(path)
        probe_video(path, allowed_formats="mov,mp4,m4a,3gp,3g2,mj2,matroska,webm")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if stamp[2] and stamp == _gallery_stamp(path):
            return str(path), digest, stamp
    return None


def _gallery_source(record, *, verify=False):
    from _hmb_project import resolve_project_drive_path
    source = Path(record["path"])
    if not source.is_absolute() or source.suffix.lower() not in _SOURCE_EXTENSIONS:
        raise ValueError("Invalid local output")
    source = resolve_project_drive_path(source, strict=True)
    details = source.stat()
    stamp = _gallery_stamp(source, details=details)
    if verify or stamp != record.get("stamp"):
        with source.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != record["sha256"] or _gallery_stamp(source) != stamp:
            raise ValueError("Video changed")
        record["stamp"] = stamp
    return source, details


def _gallery_stamped_preview(record, driver):
    """Reuse the verified original for one visible card, never hash or decode on row open."""
    from _hmb_project import local_original_preview_url, strip_windows_long_path_prefix
    from griptape_nodes.drivers.storage.local_storage_driver import LocalStorageDriver

    stamp = record.get("stamp")
    if (not isinstance(driver, LocalStorageDriver) or not isinstance(stamp, list) or len(stamp) != 4
            or not all(type(n) is int for n in stamp) or stamp[2] <= 0):
        return ""
    source = Path(record["path"])
    if source.suffix.lower() not in _SOURCE_EXTENSIONS:
        return ""
    # The local SDK also resolves the workspace when signing an external
    # path. Leave shares, mapped drives and links entirely to the worker.
    checked = set()
    for path in (source, Path(strip_windows_long_path_prefix(driver.workspace_directory))):
        if not path.is_absolute() or ".." in path.parts or str(path).startswith(("//", "\\\\")):
            return ""
        if os.name == "nt":
            import ctypes
            if (not re.fullmatch(r"[A-Za-z]:", path.drive) or ":" in str(path)[2:]
                    or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) != 3):  # DRIVE_FIXED
                return ""
        for part in (*reversed(path.parents), path):
            if part in checked:
                continue
            info = part.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return ""
            checked.add(part)
    details = source.stat()
    if not stat.S_ISREG(details.st_mode) or _gallery_stamp(source, details=details) != stamp:
        return ""
    url = local_original_preview_url(driver, source, details)
    return url if url and _gallery_stamp(source) == stamp else ""


def _gallery_frame(record, time_us, duration_us):
    """Decode the saved full-resolution video."""
    from _hmb_video_tools import _find_ffmpeg, extract_paused_video_frame
    with _GALLERY_SLOTS:
        source, _ = _gallery_source(record, verify=True)
        index, png = extract_paused_video_frame(source, time_us, duration_us, ffmpeg=_find_ffmpeg())
        if _gallery_stamp(source) != record["stamp"]:
            raise ValueError("Video changed during frame extraction")
        return source, index, png, hashlib.sha256(png).hexdigest()


def _gallery_frame_folder(source):
    # Use the *recorded* video's Shot, never the Generator's current selection.
    # A standalone video needs no catalog, broker or active project.
    from _hmb_project import PRODUCTION_PROJECTS_ROOT, resolve_project_drive_path
    root = Path(PRODUCTION_PROJECTS_ROOT)
    parent = source.parent
    if source.is_relative_to(root):
        parts = source.relative_to(root).parts
        if len(parts) >= 6 and tuple(s.casefold() for s in parts[1:4]) == ("pipelines", "shot", "ai_shot"):
            parent = root.joinpath(*parts[:5])
    folder = parent / "image"
    folder.mkdir(exist_ok=True)
    if folder.is_symlink() or getattr(folder.lstat(), "st_file_attributes", 0) & 0x400 or (
            resolve_project_drive_path(folder, strict=True) != folder):
        raise ValueError("Invalid image folder")
    return folder


async def _gallery_frame_to_loader(node, record, value, require_current):
    from _hmb_node_controls import create_image_canvas_loader
    from _hmb_video_tools import _publish_video_exclusive
    ticket = value.get("drop_selection")
    if (set(value) != {"schema", "runtime_id", "action", "id", "request_id", "time_us", "duration_us",
                       "paused", "x", "y", "drop_selection"}
            or node.lock or value["paused"] is not True or not isinstance(ticket, str)
            or not re.fullmatch(r"hmb-image-canvas-drop-[0-9a-f]{32}", ticket)
            or not all(type(v) in (int, float) and -1_000_000 <= v <= 1_000_000 for v in (value["x"], value["y"]))):
        raise ValueError("Invalid video frame drop")
    # No worker ever creates a file. Closing the graph or losing this card
    # while decoding leaves nothing behind and cannot create a new node.
    source, index, png, digest = await asyncio.to_thread(
        _gallery_frame, dict(record), value["time_us"], value["duration_us"])
    require_current()
    if node.lock:
        raise ValueError("Generator locked")
    folder = _gallery_frame_folder(source)
    target = folder / f"{source.stem[:72]}_frame_{index:06d}_{ticket[-12:]}.png"
    with tempfile.TemporaryDirectory(dir=folder, prefix=".hmb-frame-") as stage:
        temp = Path(stage) / "frame.tmp"
        temp.write_bytes(png)
        identity = temp.stat()
        if identity.st_size != len(png) or _gallery_stamp(source) != record["stamp"]:
            raise ValueError("Video frame export changed")
        _publish_video_exclusive(temp, target)
        try:
            create_image_canvas_loader(node, target, value["x"], value["y"],
                                       drop_selection=ticket, generated_sha256=digest)
        except Exception:
            with suppress(OSError):
                if (os.path.samestat(identity, target.lstat())
                        and hashlib.sha256(target.read_bytes()).hexdigest() == digest):
                    target.unlink()
            raise


def _gallery_media(record, driver, *, playback=False):
    """Produce a still thumbnail only. Playback always uses the verified original."""
    from _hmb_project import local_original_preview_url
    from _hmb_video_tools import _find_ffmpeg
    folder = _gallery_root() / "cache"
    if playback:
        # Older widgets can still request prepare_playback on a codec error.
        # Resolve the original again, never substitute a cached derivative.
        source, details = _gallery_source(record)
        return {"video_url": local_original_preview_url(driver, source, details)}
    output = folder / (record["sha256"] + ".jpg")
    # Concurrent graph restores can request the same derivative. Wait outside
    # the decoder slots and still verify each caller's own source and URL.
    with _GALLERY_INDEX_LOCK:
        cache_lock = _GALLERY_CACHE_LOCKS.setdefault(output, threading.Lock())
    with cache_lock, _GALLERY_SLOTS:
        source, details = _gallery_source(record)
        source_url = local_original_preview_url(driver, source, details)
        try:
            try:
                cached = output.stat()
            except FileNotFoundError:
                cached = None
            if not cached or not stat.S_ISREG(cached.st_mode) or not cached.st_size:
                folder.mkdir(exist_ok=True, parents=True)
                temp = output.with_name(uuid4().hex + output.suffix)
                try:
                    args = ["-frames:v", "1", "-an", "-vf", "scale=320:-2", "-q:v", "4"]
                    # Output -threads alone leaves the decoder reading ahead
                    # many full 4K frames to produce a single small poster.
                    decoder = ["-threads", "1", "-filter_threads", "1"]
                    subprocess.run([_find_ffmpeg(), "-nostdin", "-loglevel", "error", *decoder,
                                    "-protocol_whitelist", "file,pipe", "-i", str(source), "-map", "0:v:0",
                                    *args, "-threads", "2", str(temp)], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                   check=True, timeout=15)
                    if not temp.stat().st_size or _gallery_stamp(source) != record["stamp"]:
                        raise ValueError("Video changed")
                    os.replace(temp, output)
                finally:
                    temp.unlink(missing_ok=True)
                # Keep only regenerable derivatives in this bounded cache.
                with os.scandir(folder) as listing:
                    files = [(e.stat().st_mtime_ns, e.stat().st_size, e.name) for e in listing
                             if re.fullmatch(r"[a-f0-9]{64}\.(?:jpg|mp4)", e.name) and e.is_file(follow_symlinks=False)]
                total = sum(row[1] for row in files)
                for n, (_, size, name) in enumerate(sorted(files)):
                    if len(files) - n <= 512 and total <= 512 * 1024**2:
                        break
                    if name != output.name:
                        try:
                            (folder / name).unlink()
                            total -= size
                        except OSError:
                            pass
                cached = output.stat()
            url = local_original_preview_url(driver, output, cached)
        except (OSError, subprocess.SubprocessError, RuntimeError):
            url = ""
        if _gallery_stamp(source) != record["stamp"]:
            raise ValueError("Video changed")
        return {"video_url": source_url, "thumbnail_url": url}


def _gallery_report_target(record):
    from _hmb_review import GalleryReportError, task_origin, task_project
    if record["model"] == "Local":
        raise GalleryReportError("기존 로컬 영상은 생성 기록이 없어 보고할 수 없습니다.")
    _gallery_source(record, verify=True)
    generation = record["generation_id"]
    if record["model"] == "Kling":
        # Direct Kling IDs are never review task IDs. Only a completed,
        # verified export receipt can link the saved file to the FN review.
        import _hmb_local_render_report as publication
        key = publication.event_key_for_generation("kling-4.0", generation)
        try:
            event = publication._read_journal(publication._outbox() / (key + ".json")) if key else {}
        except FileNotFoundError:
            event = {}
        meta, receipt = event.get("metadata") or {}, event.get("receipt") or {}
        if (event.get("event_key") != key or event.get("state") != "sent"
                or receipt.get("publication_status") != "published" or receipt.get("status") != "completed"
                or meta.get("generation_id") != generation or meta.get("model") != "kling-4.0"
                or meta.get("export_sha256") != record["sha256"]
                or event.get("expected_original_sha256") != record["sha256"]
                or not re.fullmatch(r"job-[a-f0-9]{32}", str(receipt.get("task_id")))):
            raise GalleryReportError("Kling 영상의 게시 영수증을 아직 확인할 수 없습니다. 게시 후 다시 확인하세요.")
        return event["broker_url"], receipt["task_id"], meta["project_id"]
    if not task_origin(generation):
        raise GalleryReportError("저장 당시 서버 정보를 확인할 수 없습니다.")
    return task_origin(generation), generation, task_project(generation)["project_id"]


def _lut_media_key(path):
    from _hmb_project import relocate_production_projects_path, strip_windows_long_path_prefix
    return os.path.normcase(os.path.normpath(strip_windows_long_path_prefix(relocate_production_projects_path(path))))


def _lut_sources_in_flow(node):
    """Transient references only. Never read video bytes or use a client-provided lock."""
    from _hmb_shot_routing import _same_flow_nodes
    flow, peers = _same_flow_nodes(node)
    sources = {}
    if flow:
        for peer in peers:
            snapshot = getattr(peer, "_hmb_lut_edit_sources", None)
            if callable(snapshot) and not getattr(peer, "_hmb_node_deleted", False):
                for path, stamp in snapshot():
                    sources.setdefault(_lut_media_key(path), set()).add(stamp)
    return sources


def _used_in_lut(record, sources):
    if not sources or not record:
        return False
    stamps = sources.get(_lut_media_key(record.get("path")))
    if not stamps:
        return False
    # A restored card can still be waiting for its first local probe. Keep
    # the matching path protected until that probe identifies the revision.
    stamp = record.get("stamp")
    return (not isinstance(stamp, (tuple, list)) or len(stamp) != 4
            or f"{stamp[2]}:{stamp[3]}" in stamps)


class LocalVideoGallery:
    """One node's retained gallery. Playback never selects an output or runs a node."""

    def __init__(self):
        self.runtime = uuid4().hex
        self.revision = 0
        self.records = {}
        self.items = {}
        self.latest_id = ""
        self.activity = None
        self._activity_target = None
        self._settled_target = None
        self.removed = []
        self._pending_ids = []
        self.scope = ""
        self.slot = 0
        self.channel = ""
        self._only_history = {}
        self._opening_history = None
        self.result = {}
        self.plan = None
        self.requests = set()
        self.tasks = set()
        self.busy = False
        self._shots = {}
        self._opening_thread = None
        self._opening_dirty = False
        self._lut_in_use = frozenset()

    def value(self, *, default=False):
        return {"schema": "hmb-seedance-gallery-v1", "revision": self.revision,
                "slot": self.slot, "channel": self.channel,
                "scope": "" if default else self.scope,
                "runtime_id": "" if default else self.runtime,
                "items": [{**item, "lut_in_use": True} if key in self._lut_in_use else item
                          for key, item in self.items.items()],
                "latest_id": self.latest_id if not default and self.latest_id in self.items else "",
                "shots": [] if default else [shot.value() for shot in self._shots.values()],
                "activity": dict(self.activity) if self.activity and not default else None,
                "result": self.result}

    def begin_row_open(self):
        # Only the synchronous editor operation owns this batch. Background
        # receipts, child galleries and the next event-loop turn stay live.
        self._opening_thread = threading.get_ident()

    def end_row_open(self, node):
        self._opening_thread = None
        if self._opening_dirty:
            # An optional preview failure can bypass the final set_activity.
            self._opening_dirty = False
            self.publish(node)

    def set_activity(self, node, activity, generation=""):
        """A display-only slot. It has no card ID, history or command authority."""
        target = (activity["model"], generation) if activity and generation else None
        if target and (target == self._settled_target or any(
                (r.get("model"), r.get("generation_id")) == target for r in self.records.values())):
            target, activity = None, None
        self._activity_target = target
        # The final activity projection precedes the header acknowledgement.
        # Two idle shots still need one delivery of the new shot's history.
        if self.activity != activity or (self._opening_dirty and self._opening_thread == threading.get_ident()):
            self.activity = activity
            self.publish(node)

    def _prime_row_preview(self, node):
        # The widget chooses latest_id or the first card. Wait until bind
        # and saved-history reconciliation have both finished making that choice.
        if self.activity or not self.scope or not self.slot or not self.items:
            return
        key = self.latest_id if self.latest_id in self.items else next(iter(self.items))
        item = self.items[key]
        if item.get("video_url") or item.get("unavailable") or key in self.removed:
            return
        try:
            record = self.records.get(key)
            if not _public_gallery_record(key, record, self.scope, require_scope=True):
                return
            url = _gallery_stamped_preview(record, node.engine.static_files_manager.storage_driver)
            if url and self.records.get(key) is record and self.items.get(key) is item:
                # Poster, report eligibility and any changed file still require _prepare.
                self.items[key] = {**item, "video_url": url}
        except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError):
            _LOG.debug("Local row preview deferred to gallery worker.")

    def _refresh_lut_usage(self, node):
        shots = tuple(self._shots.values())
        if not self.records and not shots:
            self._lut_in_use = frozenset()
            return False
        sources = _lut_sources_in_flow(node)
        changed = False
        for gallery in (self, *shots):
            used = frozenset(key for key, record in gallery.records.items() if _used_in_lut(record, sources))
            if gallery._lut_in_use != used:
                gallery._lut_in_use = used
                changed = True
                if gallery is not self:
                    gallery.revision += 1
        return changed

    def publish(self, node, *, persist=False, lut_change_only=False):
        if getattr(node, "_hmb_node_deleted", False):
            return
        if persist:
            node.parameter_values[VIDEO_HISTORY] = self.history()
        if self._opening_thread == threading.get_ident():
            if getattr(node, "_hmb_row_opening", False):
                self._opening_dirty = True
                return
            if self._opening_dirty:
                self._opening_dirty = False
                self._prime_row_preview(node)
        if not self._refresh_lut_usage(node) and lut_change_only:
            return
        self.revision += 1
        state = self.value()
        node.parameter_values[VIDEO_GALLERY] = state
        publisher = getattr(node, "publish_update_to_parameter", None)
        if callable(publisher):
            try:
                publisher(VIDEO_GALLERY, state)
            except Exception:
                _LOG.debug("Video gallery UI is no longer mounted.")

    def schedule(self, node, work):
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = getattr(getattr(node.engine, "event_manager", None), "event_loop", None)
            if loop is not None and loop.is_running():
                loop.call_soon_threadsafe(self.schedule, node, work)
                return
            # No event manager in a standalone caller.
            asyncio.run(work)
            return
        task = loop.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def close(self):
        self._collapse()
        self.plan = None
        self.activity = self._activity_target = self._settled_target = None
        for task in tuple(self.tasks):
            task.cancel()

    def _add(self, card, record):
        if record.get("generation_id"):
            self._settled_target = record["model"], record["generation_id"]
            if self._activity_target == self._settled_target:
                self.activity = self._activity_target = None
        self.records[card] = record
        self.items[card] = dict(id=card, model=record["model"], label=Path(record["path"]).name, unavailable=False,
                                saved_at=_gallery_saved_at(record),
                                video_url="", thumbnail_url="", reported=bool(record.get("reported")),
                                can_report=False, reason="로컬 영상 확인 중입니다.")

    def history(self):
        history = {"version": 1, "ids": [key for key, row in self.records.items() if not row.get("private")],
                   "removed": self.removed[:_GALLERY_LIMIT], "scope": self.scope}
        # Other PCs can have different local card caches. Keep references out
        # of the playable/reportable index until a matching card is verified.
        waiting = [k for k in self._pending_ids if k not in self.records and k not in self.removed]
        self._pending_ids = waiting[:_GALLERY_LIMIT - len(history["ids"])]
        if self._pending_ids:
            history["pending_ids"] = self._pending_ids.copy()
        if self.scope and self._only_history:
            history["only"] = self._only_history
        return history

    def bind(self, node, origin):
        """Select a display history. Never touch execution, output ports or task receipts."""
        scope = _gallery_scope(origin)
        number = origin.get("shot_number", origin.get("number")) if scope else 0
        number = number if type(number) is int and 1 <= number <= 5 else 0
        if self._shots and (scope != self.scope or number != self.slot or not self._shots_current(node)):
            self._collapse()
            if scope == self.scope and number == self.slot:
                self.publish(node)
        if scope == self.scope:
            if number != self.slot:
                self.slot = number
                self.publish(node)
            return
        if not self.scope and (self.records or self.removed or self._pending_ids):
            self._only_history = self.history()
        self.scope = scope
        self.slot = number
        self.latest_id = ""
        self.channel = hashlib.sha256(UUID(str(origin["channel_uuid"])).bytes).hexdigest() if scope else ""
        self.records, self.items, self.removed, self._pending_ids = {}, {}, [], []
        self.plan, self.result, self._settled_target = None, {}, None
        self._load(node, _gallery_index(scope) if scope else self._only_history)
        self.publish(node, persist=True)

    def stage_history(self, value):
        """Keep only opaque IDs while saved parameters and the shot publisher hydrate."""
        self._opening_history = None
        if not isinstance(value, dict) or value.get("version") != 1:
            return
        history = _history_refs(value)
        only = value.get("only")
        if isinstance(only, dict) and only.get("version") == 1 and not only.get("scope"):
            history["only"] = _history_refs({**only, "scope": ""})
        self._opening_history = history

    def restore(self, node):
        # bind() can publish the new slot index before the deferred restore runs.
        history = self._opening_history or node.get_parameter_value(VIDEO_HISTORY) or {}
        self._opening_history = None
        if not isinstance(history, dict) or history.get("version") != 1:
            return
        # Saves predating shot indexes have no scope field. Use their retained
        # binding, never a slot number or a guessed shot from a filename.
        retained = getattr(node, "_retained_shot_identity", None)
        identity = retained() if callable(retained) else None
        scope = _gallery_scope(identity) if identity is not None else self.scope
        only = history.get("only")
        if isinstance(only, dict) and only.get("version") == 1 and not only.get("scope"):
            self._only_history = _history_refs({**only, "scope": ""})
        if history.get("scope", scope) != scope:
            if not history.get("scope"):
                self._only_history = _history_refs({**history, "scope": ""})
            return
        if scope != self.scope:
            self.bind(node, identity)
        self._load(node, history, saved=True)
        if scope:
            _gallery_index(scope, restore=self.history()["ids"], remove=self.removed)
        self.publish(node, persist=True)

    def _load(self, node, history, *, saved=False):
        import _hmb_review as review
        index = _gallery_index(self.scope) if saved and self.scope else {}
        indexed = _card_ids(index.get("ids"))
        if index:
            self.removed = list(dict.fromkeys(index["removed"] + self.removed))
        self.removed = list(dict.fromkeys(self.removed + _card_ids(history.get("removed"))))[:_GALLERY_LIMIT]
        for key in self.removed:
            self.records.pop(key, None)
            self.items.pop(key, None)
        pending = []
        scoped = history.get("scope") == self.scope
        waiting = dict.fromkeys(self._pending_ids)
        if scoped:
            waiting.update(dict.fromkeys(_card_ids(history.get("pending_ids"))))
        keys = dict.fromkeys(indexed + _card_ids(history.get("ids")) + list(waiting))
        # A worker may have filled the first slot of a full index while the
        # editor still holds all 64 older cards. Verify before evicting any.
        for key in keys:
            if (key in self.records or key in self.removed
                    or (len(self.records) >= _GALLERY_LIMIT and key not in indexed)):
                continue
            try:
                record = review._read(_gallery_root() / (key + ".json"))
                if record is None:
                    if scoped:
                        waiting[key] = None
                    continue
                retry = key in waiting
                waiting.pop(key, None)
                if _public_gallery_record(key, record, self.scope, require_scope=retry):
                    self._add(key, record)
                    pending.append(key)
            except (ValueError, TypeError, KeyError, OSError):
                continue
        if self.scope:
            head = next((k for k in indexed if k in self.records), "")
            priority = "" if head in pending else self.latest_id
            order = _gallery_order(self.records, indexed, latest=priority)
            self.records = {k: self.records[k] for k in order}
            self.items = {k: self.items[k] for k in order}
            if head in pending and order and order[0] == head:
                self.latest_id = head
            elif self.latest_id not in self.records:
                self.latest_id = ""
            pending = [k for k in pending if k in self.records]
        self._pending_ids = [k for k in waiting if k not in self.records and k not in self.removed][:_GALLERY_LIMIT]
        if pending:
            self.schedule(node, self._prepare(node, pending))

    def record(self, node, model, generation, path, sha, *, private=False, verified_stamp=None,
               origin=None, draft_parent="", restored=False):
        import _hmb_review as review
        if (not isinstance(sha, str) or not _SHA.fullmatch(sha) or (not generation and model != "Local")
                or not Path(path).is_absolute() or Path(path).suffix.lower() not in _SOURCE_EXTENSIONS):
            return
        scope = self.scope if origin is None else _gallery_scope(origin)
        if private and scope != self.scope:
            return
        record = dict(model=model, generation_id=generation, path=str(path), sha256=sha, private=private, scope=scope)
        if model == "Seedance" and re.fullmatch(r"job-[0-9a-f]{32}", draft_parent or "") and draft_parent != generation:
            record["draft_parent"] = draft_parent
        if model == "Local" and verified_stamp is not None:
            record["stamp"] = verified_stamp
        key = _gallery_record_id(record)
        if scope == self.scope and key in self.removed:
            return
        if scope == self.scope and key in self.records:
            if not self.items[key]["video_url"] and not self.tasks:
                self.schedule(node, self._prepare(node, [key]))
            return
        stored = _gallery_root() / (key + ".json")
        if not private:
            previous = review._read(stored) or {}
            if previous:
                if previous.get("scope", scope) != scope or previous.get("private", True):
                    return
                record = {**record, "reported": previous.get("reported") is True,
                          "saved_at": previous.get("saved_at", 0)}
            else:
                # A replayed receipt has no evidence of a new save today.
                record["saved_at"] = 0 if restored else time.time_ns() // 1_000_000
                review._write(stored, record)
        if not private:
            parent = record.get("draft_parent")
            def supersedes(row):
                return bool(not restored and row and not row.get("private", True) and row.get("model") == model
                            and ((generation and row.get("generation_id") == generation)
                                 or (parent and parent in (row.get("generation_id"), row.get("draft_parent")))))

            if scope != self.scope:
                with _GALLERY_INDEX_LOCK:
                    other = _gallery_index(scope) if scope else self._only_history
                    if key in other.get("ids", []) or key in other.get("removed", []):
                        return
                    replaced = [k for k in other.get("ids", []) if supersedes(review._read(_gallery_root() / (k + ".json")))]
                    if scope:
                        if restored:
                            _gallery_index(scope, restore=[key])
                        else:
                            _gallery_index(scope, add=[key], remove=replaced)
                    else:
                        ids = [k for k in other.get("ids", []) if k not in replaced]
                        ids.insert(len(ids) if restored else 0, key)
                        self._only_history = dict(self._only_history, version=1, scope="", ids=ids[:_GALLERY_LIMIT],
                                                  removed=(replaced + other.get("removed", []))[:_GALLERY_LIMIT])
                        self.publish(node, persist=True)
                if scope:
                    self.refresh_expanded(node, scope, key)
                return
            # Only a verified Final supersedes its own Draft. Ordinary retakes
            # and unrelated files (even with the same name) remain separate.
            replaced = [k for k, row in self.records.items() if supersedes(row)]
            if scope:
                index = (_gallery_index(scope, restore=[key]) if restored
                         else _gallery_index(scope, add=[key], remove=replaced))
                if key not in index["ids"]:
                    return
            for old in replaced:
                self.records.pop(old, None)
                self.items.pop(old, None)
            self.removed = (replaced + self.removed)[:_GALLERY_LIMIT]
        self._add(key, record)
        if generation and not restored:
            self.latest_id = key
        order = (_gallery_order(self.records, latest=self.latest_id) if restored and scope
                 else list(self.records)[:_GALLERY_LIMIT] if restored
                 else [key] + [item for item in self.records if item != key][:_GALLERY_LIMIT - 1])
        self.records = {k: self.records[k] for k in order}
        self.items = {k: self.items[k] for k in order}
        self.publish(node, persist=True)
        if key in self.records:
            self.schedule(node, self._prepare(node, [key]))

    def select_latest(self, node, key):
        """A row worker's completed card is already restored by its visible owner."""
        if not key or key not in self.items or key == self.latest_id:
            return
        self.latest_id = key
        self.records = {key: self.records[key], **self.records}
        self.items = {key: self.items[key], **self.items}
        self.publish(node, persist=True)

    def refresh_expanded(self, node, scope, key):
        """A delayed completion refreshes only an already open matching Shot."""
        for shot in self._shots.values():
            if key and shot.scope == scope and key not in shot.records:
                if shot.busy:
                    shot.refresh_pending = True
                else:
                    self.schedule(node, shot.load(node))
                return

    async def _prepare(self, node, keys):
        # Send the first playable card immediately. Each update includes every
        # card, so coalesce the rest, even when the next poster takes seconds.
        loop = asyncio.get_running_loop()
        timer = None
        dirty = 0
        first = True

        def flush():
            nonlocal dirty, first, timer
            if timer is not None:
                timer.cancel()
                timer = None
            if dirty:
                dirty = 0
                first = False
                self.publish(node)

        try:
            async for _ in self._prepared_cards(node, keys):
                dirty += 1
                if first or dirty >= 8:
                    flush()
                elif timer is None:
                    timer = loop.call_later(0.1, flush)
        finally:
            flush()

    async def _prepared_cards(self, node, keys):
        for key in keys:
            record = self.records.get(key)
            if not record or getattr(node, "_hmb_node_deleted", False):
                continue
            try:
                driver = node.engine.static_files_manager.storage_driver
                previous_stamp = record.get("stamp")
                fields = await asyncio.to_thread(_gallery_media, record, driver)
                if self.records.get(key) is not record or getattr(node, "_hmb_node_deleted", False):
                    continue
                if not record["private"] and previous_stamp != record.get("stamp"):
                    # Reopening a graph can use the prior verified local stamp
                    # without rereading every video. Reporting rehashes always.
                    try:
                        if isinstance(self, _ExpandedShotGallery):
                            await asyncio.to_thread(_gallery_reported, key, record, persist=True)
                        else:
                            _gallery_reported(key, record, persist=True)
                    except OSError:
                        _LOG.debug("Video gallery stamp unavailable.")
                    fields["reported"] = record.get("reported") is True
                reason = ("개인 보관함 영상입니다." if record["private"] else
                          "기존 로컬 영상은 생성 기록이 없어 보고할 수 없습니다." if record["model"] == "Local" else
                          "직접 생성한 영상은 보고할 수 없습니다." if record["model"] == "BytePlus" else "")
                fields.update(unavailable=not fields["video_url"],
                              can_report=bool(fields["video_url"] and not reason), reason=reason)
            except Exception:
                fields = dict(video_url="", thumbnail_url="", unavailable=True, can_report=False,
                              reason="저장한 영상을 찾을 수 없거나 원본이 변경됐습니다.")
            if self.records.get(key) is record and not getattr(node, "_hmb_node_deleted", False):
                self.items[key] = {**self.items[key], **fields}
                yield key

    def _binding_slots(self, node):
        """Derive ownership from this live Binding, never from a widget request."""
        import _hmb_generator_rows as rows

        if (not self.channel or not self.scope or not self.slot or getattr(node, "_hmb_node_deleted", False)
                or getattr(node, "_hmb_video_gallery", None) is not self
                or not isinstance(getattr(node, "_hmb_row_runs", None), dict)
                or getattr(node, "_hmb_row_parent", None) is not None
                or getattr(node, "_web_owner", None) is not None):
            return {}
        try:
            current = node._shot_identity()
            channel = current["channel_uuid"]
            if (_gallery_scope(current) != self.scope or node._hmb_seedance_routing_mode() != "shot"
                    or hashlib.sha256(UUID(channel).bytes).hexdigest() != self.channel):
                return {}
            catalog = node._hmb_available_seedance_shot_catalog(node._hmb_shot_catalog_snapshot)
            slots = {}
            for row in catalog.get("shots", ()):
                number, uid = row["number"], row["shot_uuid"]
                if (type(number) is not int or not 1 <= number <= 5 or number in slots
                        or not node._hmb_seedance_catalog_shot(catalog, channel, uid)):
                    return {}
                target = rows.identity(catalog, row)
                scope = _gallery_scope(target)
                if not scope or any(entry[0] == scope for entry in slots.values()):
                    return {}
                slots[number] = (scope, rows.key(target))
            if slots.pop(self.slot, None) != (self.scope, rows.key(current)):
                return {}
            return slots
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError):
            return {}

    def _shots_current(self, node):
        return self._binding_slots(node) == {s.slot: (s.scope, s.page) for s in self._shots.values()}

    def _collapse(self):
        previous, self._shots = self._shots, {}
        for shot in previous.values():
            shot.close()

    def _expand(self, node):
        slots = self._binding_slots(node)
        self._collapse()
        for number, (scope, page) in sorted(slots.items()):
            shot = _ExpandedShotGallery(self, number, scope, page)
            self._shots[shot.runtime] = shot
        self.publish(node)
        for shot in tuple(self._shots.values()):
            self.schedule(node, shot.load(node))

    def command(self, node, value):
        if (not isinstance(value, dict) or value.get("schema") != "hmb-seedance-gallery-action-v1"
                or getattr(node, "_hmb_node_deleted", False)):
            return
        action, key, request = value.get("action"), value.get("id"), value.get("request_id")
        runtime = value.get("runtime_id")
        if not isinstance(runtime, str) or not isinstance(request, str) or not _CARD_ID.fullmatch(request):
            return
        if runtime != self.runtime:
            shot = self._shots.get(runtime)
            if shot is not None and not self.busy and shot.owns(node, key):
                shot.command(node, value)
            return
        if action in ("expand", "collapse"):
            if (not self.slot or value.get("channel") != self.channel or type(value.get("slot")) is not int
                    or value["slot"] != self.slot or getattr(node, "_hmb_video_gallery", None) is not self
                    or request in self.requests or any(s.busy for s in self._shots.values())):
                return
            if len(self.requests) >= 512:
                self.requests.clear()
            self.requests.add(request)
            if action == "expand":
                self._expand(node)
            elif self._shots:
                self._collapse()
                self.publish(node)
            return
        if (action not in ("remove", "prepare_playback", "frame_to_loader", "preview_report", "submit_report")
                or not isinstance(key, str) or key not in self.items or request in self.requests or self.busy
                or (action != "remove" and self.items[key].get("unavailable"))):
            return
        if len(self.requests) >= 512:
            self.requests.clear()
        self.requests.add(request)
        self.result = dict(id=key, request_id=request, status="pending", message="")
        if action == "remove" and _used_in_lut(self.records[key], _lut_sources_in_flow(node)):
            self.result.update(status="error", message="Color LUT 편집에 사용 중인 영상입니다.")
            self.publish(node)
            return
        plan, self.plan = self.plan, None
        if action == "remove":
            if self.scope and not self.records[key].get("private"):
                try:
                    _gallery_index(self.scope, remove=[key])
                except (ValueError, OSError):
                    self.result.update(status="error", message="영상 목록을 저장할 수 없습니다. 쓰기 권한을 확인하세요.")
                    self.publish(node)
                    return
            self.items.pop(key)
            self.records.pop(key)
            if self.latest_id == key:
                self.latest_id = ""
            self.removed = ([key] + self.removed)[:_GALLERY_LIMIT]
            self.result.update(status="ok", message="목록에서만 삭제했습니다.")
            self.publish(node, persist=True)
            return
        self.busy = True
        self.publish(node)
        self.schedule(node, self._run(node, key, action, dict(value), plan))

    async def _run(self, node, key, action, value, plan):
        import _hmb_review as review
        try:
            record = self.records.get(key)

            def require_current():
                if (not record or self.records.get(key) is not record or key not in self.items
                        or getattr(node, "_hmb_node_deleted", False)
                        or isinstance(self, _ExpandedShotGallery) and not self.owns(node, key)):
                    raise review.GalleryReportError("목록에서 사라진 영상입니다.")

            require_current()
            if action == "frame_to_loader":
                if not self.items[key].get("video_url") or _gallery_record_id(record) != key:
                    raise ValueError("Video not ready")
                await _gallery_frame_to_loader(node, record, value, require_current)
                self.result.update(status="ok", message="현재 프레임을 HMB Image Loader에 담았습니다.")
                return
            if action == "prepare_playback":
                driver = node.engine.static_files_manager.storage_driver
                media = await asyncio.to_thread(_gallery_media, record, driver, playback=True)
                require_current()
                if not media.get("video_url"):
                    raise ValueError("Playback unavailable")
                self.items[key] = {**self.items[key], **media}
                self.result.update(status="ok", message="")
                return
            if record["private"] or not self.items[key]["can_report"]:
                raise review.GalleryReportError("이 영상은 로동보고할 수 없습니다.")
            # An older graph may still show an empty star after another
            # generator reported this video. Do not even start a new preview.
            if _gallery_reported(key, record):
                self.items[key] = {**self.items[key], "reported": True}
                self.result.update(status="ok", message="이미 로동보고가 접수된 영상입니다. 새 요청은 보내지 않았습니다.")
                return
            target = await asyncio.to_thread(_gallery_report_target, record)
            require_current()
            origin, task, project = target
            if not project or normalize_broker_base_url(node._selected_broker_server_url()) != origin:
                raise review.GalleryReportError("저장한 영상의 서버 연결을 확인하세요.")
            bridge = node._create_broker_bridge(server_url=origin)
            if action == "preview_report":
                message, private = await asyncio.to_thread(review.gallery_report_preview, bridge, task, project)
                if private is not None:
                    require_current()
                    confirm = uuid4().hex
                    self.plan = (key, confirm, target, time.monotonic() + 120, private)
                    self.result.update(status="confirm", confirmation_id=confirm, message=message)
                    return
            else:
                if (not plan or plan[:3] != (key, value.get("confirmation_id"), target) or time.monotonic() >= plan[3]):
                    raise review.GalleryReportError("보고 대상과 컷을 다시 확인하세요.")
                message = await asyncio.to_thread(review.gallery_report_submit, bridge, task, project, plan[4])
            self.result.update(status="ok", message=message)
            record["reported"] = True
            if self.records.get(key) is record:
                self.items[key] = {**self.items[key], "reported": True}
            try:
                _gallery_reported(key, record, persist=True)
            except OSError:
                _LOG.warning("Local report display status was not retained.")
        except review.GalleryReportError as exc:
            self.result.update(status="error", message=str(exc))
        except Exception:
            self.result.update(status="error", message=("원본 영상을 확인할 수 없습니다." if action == "prepare_playback"
                               else "프레임을 담지 못했습니다. 원본 영상과 저장 폴더를 확인하세요." if action == "frame_to_loader"
                               else "영상 원본과 게시 상태를 확인하세요. 자동으로 재전송하지 않습니다."))
        finally:
            self.busy = False
            self.publish(node)


class _ExpandedShotGallery(LocalVideoGallery):
    """A temporary action owner. Never project another Shot onto the active node."""

    def __init__(self, parent, slot, scope, page):
        super().__init__()
        self.parent = parent
        self.slot, self.scope, self.page, self.channel = slot, scope, page, parent.channel
        self.refresh_pending = False
        self.read_version = 0

    def _current(self, node):
        return self.parent._shots.get(self.runtime) is self and self.parent._shots_current(node)

    def _saved(self, node):
        import _hmb_generator_rows as rows

        try:
            page = rows.state(node)["pages"].get(self.page)
        except ValueError:
            return {}
        if not isinstance(page, dict) or not isinstance(page.get(rows.OWNER), str) or not page[rows.OWNER]:
            return {}
        history = page.get(VIDEO_HISTORY)
        if isinstance(history, dict) and history.get("version") == 1 and history.get("scope") == self.scope:
            return _history_refs(history)
        return {}

    async def load(self, node):
        if not self._current(node):
            return
        self.refresh_pending = False
        self.read_version += 1
        version = self.read_version
        history = self._saved(node)
        records = await asyncio.to_thread(_expanded_records, self.scope, history)
        if version != self.read_version or not self._current(node):
            return
        previous, items = self.records, self.items
        self.records, self.items = {}, {}
        pending = []
        for key, record in records.items():
            if key in self.removed:
                continue
            if key in previous:
                self.records[key], self.items[key] = previous[key], items[key]
            else:
                self._add(key, record)
                pending.append(key)
        if records or previous:
            self.publish(node)
            await self._prepare(node, pending)

    def owns(self, node, key):
        if not isinstance(key, str) or key not in self.records or not self._current(node):
            return False
        history = self._saved(node)
        index = _gallery_index(self.scope)
        if key in index["removed"] or key in history.get("removed", ()):
            return False
        if key not in index["ids"] and key not in history.get("ids", ()) and key not in history.get("pending_ids", ()):
            return False
        import _hmb_review as review
        try:
            record = review._read(_gallery_root() / (key + ".json"))
            return bool(_public_gallery_record(key, record, self.scope, require_scope=key not in index["ids"]))
        except (ValueError, TypeError, KeyError, OSError):
            return False

    def publish(self, node, *, persist=False):
        if not self._current(node):
            return
        if persist and self.removed:
            # The shared index already contains this tombstone. Mirror only
            # the removal onto its exact saved page, retaining new deliveries.
            import _hmb_generator_rows as rows
            history = self._saved(node)
            if history:
                pages = rows.state(node)["pages"]
                saved = dict(pages[self.page])
                history["removed"] = list(dict.fromkeys(self.removed + history["removed"]))[:_GALLERY_LIMIT]
                for name in ("ids", "pending_ids"):
                    if name in history:
                        history[name] = [key for key in history[name] if key not in self.removed]
                saved[VIDEO_HISTORY] = {**saved[VIDEO_HISTORY], **history}
                rows.persist(node, pages={**pages, self.page: saved})
        self.revision += 1
        self.parent.publish(node)
        if self.refresh_pending and not self.busy:
            self.refresh_pending = False
            self.parent.schedule(node, self.load(node))

    def close(self):
        # Stop detached reads. A submitted report must finish merging its
        # receipt even after the visible row has changed.
        self.records.clear()
        self.items.clear()
        self.plan = None
