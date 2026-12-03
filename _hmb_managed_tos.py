"""Stage exact TOS references through the authenticated company Broker."""

from __future__ import annotations

import hashlib
import re
import tempfile
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import sleep
from typing import Any, BinaryIO
from urllib.parse import parse_qsl, urlsplit

import httpx

from _hmb_broker_transport import CLOUD_REFERENCE_PREFLIGHT_PATH


PREPARE_PATH = "/api/v1/references/tos/prepare"
CAPABILITY_FIELD = "tos_managed_upload_v1"
_MAX_ITEMS = 64
_PUT_TTL = 900
_GET_TTL = 172800
_MAX_URL_BYTES = 16384
_CHUNK_BYTES = 1024 * 1024
_PUT_RETRY_DELAYS = (1.0, 2.0)
_PUT_RETRY_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
_HOST = re.compile(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]\.tos-(?P<region>[a-z0-9]+(?:-[a-z0-9]+)+)\.volces\.com")
_OBJECT_KEY = re.compile(r"griptape-references/[0-9a-f]{32}\.(?P<extension>[a-z0-9]{1,12})")
_SIG_KEYS = frozenset({"X-Tos-Algorithm", "X-Tos-Credential", "X-Tos-Date", "X-Tos-Expires", "X-Tos-SignedHeaders", "X-Tos-Signature"})
_IMG_EXTENSIONS = {
    "image/jpeg": ("jpg", "jpeg"), "image/png": ("png",), "image/webp": ("webp",),
    "image/bmp": ("bmp",), "image/gif": ("gif",), "image/tiff": ("tif", "tiff"),
    "image/heic": ("heic",), "image/heif": ("heif",),
}
_FIELD_EXTENSIONS = {
    "first_frame": _IMG_EXTENSIONS, "last_frame": _IMG_EXTENSIONS, "image_urls": _IMG_EXTENSIONS,
    "video_urls": {"video/mp4": ("mp4",), "video/quicktime": ("mov",)},
    "audio_urls": {"audio/mpeg": ("mp3",), "audio/mp3": ("mp3",), "audio/wav": ("wav",)},
}


class _ManagedTOSProtocolError(RuntimeError):
    """Invalid storage evidence. The signed URL is intentionally omitted."""


class _TOSUploadTransportError(RuntimeError):
    """Retryable communication error while writing the same object."""


@dataclass(frozen=True)
class _ReferencePlan:
    object_key: str
    reference_url: str
    upload_url: str
    headers: dict[str, str]


def managed_upload_advertised(value: Any) -> bool:
    return (isinstance(value, dict) and value.get("path") == PREPARE_PATH
            and all(type(value.get(key)) is int and value[key] == expected
                    for key, expected in (("max_items", _MAX_ITEMS), ("put_expires_seconds", _PUT_TTL),
                                          ("get_expires_seconds", _GET_TTL))))


def _bad_plan() -> _ManagedTOSProtocolError:
    return _ManagedTOSProtocolError("회사 브로커의 TOS 전송 계획이 요청한 파일과 일치하지 않습니다.")


def _file_proof(stream: BinaryIO) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    for chunk in iter(lambda: stream.read(_CHUNK_BYTES), b""):
        digest.update(chunk)
        size += len(chunk)
    return digest.hexdigest(), size


def _description(field: str, content_type: str, source: bytes | Path) -> dict[str, Any]:
    if content_type not in _FIELD_EXTENSIONS.get(field, {}):
        raise ValueError("TOS 참조의 파일 형식이 슬롯과 맞지 않습니다.")
    if isinstance(source, Path):
        with source.open("rb") as stream:
            digest, size = _file_proof(stream)
    else:
        digest, size = hashlib.sha256(source).hexdigest(), len(source)
    if size <= 0:
        raise ValueError("TOS에 전송할 참조 파일이 비어 있습니다.")
    return {"field": field, "sha256": digest, "bytes": size, "content_type": content_type}


def _signed_url(value: Any, host: str, region: str, key: str, *, fragment: str,
                signed_headers: str, max_ttl: int) -> str:
    if (not isinstance(value, str) or len(value) > _MAX_URL_BYTES or not value.isascii()
            or any(ord(character) <= 32 or ord(character) >= 127 for character in value)):
        raise _bad_plan()
    try:
        parts = urlsplit(value)
        items = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True, max_num_fields=len(_SIG_KEYS))
    except ValueError:
        raise _bad_plan() from None
    query = dict(items)
    if (not value.startswith("https://") or (not fragment and "#" in value)
            or parts.netloc != host or parts.path != f"/{key}"
            or parts.fragment != fragment or len(items) != len(_SIG_KEYS) or query.keys() != _SIG_KEYS):
        raise _bad_plan()
    date, expiry = query["X-Tos-Date"], query["X-Tos-Expires"]
    if (query["X-Tos-Algorithm"] != "TOS4-HMAC-SHA256" or query["X-Tos-SignedHeaders"] != signed_headers
            or not re.fullmatch(r"[0-9a-f]{64}", query["X-Tos-Signature"])
            or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", date) or not re.fullmatch(r"[1-9][0-9]{0,5}", expiry)
            or not re.fullmatch(rf"[A-Za-z0-9_-]{{1,128}}/{date[:8]}/{re.escape(region)}/tos/request",
                                query["X-Tos-Credential"])):
        raise _bad_plan()
    try:
        signed_at = datetime.strptime(date, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise _bad_plan() from None
    now = datetime.now(timezone.utc)
    if int(expiry) > max_ttl or signed_at > now + timedelta(minutes=5) or signed_at + timedelta(seconds=int(expiry)) <= now:
        raise _bad_plan()
    # The exact query octets are covered by the TOS signature.
    return value


def _validate_item(value: Any, expected: dict[str, Any], host: str, region: str) -> _ReferencePlan:
    if (not isinstance(value, dict) or type(value.get("bytes")) is not int
            or any(value.get(key) != item for key, item in expected.items()) or "upload" not in value):
        raise _bad_plan()
    key = value.get("object_key")
    key_match = _OBJECT_KEY.fullmatch(key) if isinstance(key, str) else None
    if not key_match or key_match["extension"] not in _FIELD_EXTENSIONS[expected["field"]][expected["content_type"]]:
        raise _bad_plan()
    digest, size = expected["sha256"], expected["bytes"]
    reference = _signed_url(value.get("reference_url"), host, region, key,
                            fragment=f"hmb-v1={digest}:{size}", signed_headers="host", max_ttl=_GET_TTL)
    upload = value["upload"]
    if upload is None:
        return _ReferencePlan(key, reference, "", {})
    if (not isinstance(upload, dict) or upload.get("method") != "PUT"
            or not isinstance(upload.get("headers"), dict)):
        raise _bad_plan()
    headers = upload["headers"]
    allowed_headers = {"content-type": expected["content_type"], "content-length": str(size),
                       "x-tos-forbid-overwrite": "true", "x-tos-meta-hmb-sha256": digest}
    if (len(headers) != len(allowed_headers) or not all(isinstance(name, str) for name in headers)
            or {name.lower(): item for name, item in headers.items()} != allowed_headers):
        raise _bad_plan()
    url = _signed_url(upload.get("url"), host, region, key, fragment="",
                      signed_headers=";".join(sorted({"host", *allowed_headers})), max_ttl=_PUT_TTL)
    return _ReferencePlan(key, reference, url, headers)


def _confirm_conflict(bridge: Any, plan: _ReferencePlan, expected: dict[str, Any], auth_digest: str) -> None:
    field, size, digest = expected["field"], expected["bytes"], expected["sha256"]
    try:
        response = bridge._request_json("POST", CLOUD_REFERENCE_PREFLIGHT_PATH, payload={field: [plan.reference_url]},
                                        timeout=90.0, expected_auth_digest=auth_digest)
    except Exception:
        raise _ManagedTOSProtocolError("이미 존재하는 TOS 객체의 파일 검증을 완료하지 못했습니다.") from None
    files = response.get("files") if isinstance(response, dict) else None
    if (isinstance(files, list) and len(files) == 1 and isinstance(files[0], dict)
            and response.get("_http_status") == 200 and response.get("provider_submitted") is False):
        row = files[0]
        attempts = row.get("attempts")
        if (row.get("field") == field and type(row.get("index")) is int and row["index"] == 0
                and row.get("expected_sha256") == digest and type(row.get("expected_bytes")) is int
                and row["expected_bytes"] == size and isinstance(attempts, list) and attempts
                and isinstance(checked := attempts[-1], dict)
                and checked.get("http") == 200 and checked.get("result") == "ok"
                and checked.get("sha256") == digest and type(checked.get("bytes")) is int and checked["bytes"] == size):
            return
    raise _ManagedTOSProtocolError("이미 존재하는 TOS 객체가 요청한 참조와 일치하지 않습니다.")


def _put(transport: httpx.BaseTransport, plan: _ReferencePlan, content: bytes | Iterator[bytes]) -> int:
    # Use the transport directly. There is no cookie jar, auth handler, redirect
    # handling or httpx.Client request logging for a signed destination.
    request = httpx.Request("PUT", plan.upload_url, content=content, headers=plan.headers,
                            extensions={"timeout": httpx.Timeout(120.0).as_dict()})
    try:
        response = transport.handle_request(request)
        try:
            return response.status_code
        finally:
            response.close()
    except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
        raise _TOSUploadTransportError("TOS 참조 파일 전송 중 통신 오류가 발생했습니다.") from None
    except (OSError, httpx.HTTPError, ValueError):
        raise RuntimeError("TOS 참조 파일 전송 중 통신 오류가 발생했습니다.") from None


def _put_reference(transport: httpx.BaseTransport, plan: _ReferencePlan, source: bytes | Path,
                   expected: dict[str, Any], check_live: Callable[[], None]) -> int:
    if isinstance(source, bytes):
        check_live()
        return _put(transport, plan, source)
    required_proof = (expected["sha256"], expected["bytes"])
    mismatch = "TOS 참조의 전송 준비 중 파일 내용이 변경되었습니다."
    # Shared-file originals can change after the Broker approves a digest.
    # Verify an isolated copy and stream that same private handle to TOS.
    with source.open("rb") as stream, tempfile.TemporaryFile(mode="w+b") as frozen:
        digest, copied = hashlib.sha256(), 0
        for chunk in iter(lambda: stream.read(_CHUNK_BYTES), b""):
            check_live()
            copied += len(chunk)
            if copied > required_proof[1]:
                raise ValueError(mismatch)
            frozen.write(chunk)
            digest.update(chunk)
        if (digest.hexdigest(), copied) != required_proof:
            raise ValueError(mismatch)
        frozen.seek(0)
        sent = 0

        def content() -> Iterator[bytes]:
            nonlocal sent
            for chunk in iter(lambda: frozen.read(_CHUNK_BYTES), b""):
                check_live()
                sent += len(chunk)
                yield chunk

        check_live()
        status = _put(transport, plan, content())
        if 200 <= status < 300 and sent != required_proof[1]:
            raise ValueError(mismatch)
        return status


def _put_with_transient_retry(transport: httpx.BaseTransport, plan: _ReferencePlan, source: bytes | Path,
                              expected: dict[str, Any], check_live: Callable[[], None]) -> int:
    # The signed request forbids overwrite. Repeat only that PUT;
    # a 409 after an uncertain write still requires Broker proof.
    for delay in _PUT_RETRY_DELAYS:
        check_live()
        try:
            status = _put_reference(transport, plan, source, expected, check_live)
        except _TOSUploadTransportError:
            pass
        else:
            if status not in _PUT_RETRY_STATUSES:
                return status
        check_live()
        sleep(delay)
    check_live()
    return _put_reference(transport, plan, source, expected, check_live)


def stage_references(bridge: Any, *, host: str, expected_auth_digest: str,
                     entries: Sequence[tuple[str, str, bytes | Path]], check_live: Callable[[], None]) -> list[str]:
    """Validate one entire Broker plan, then upload only objects needing bytes."""
    host_match = _HOST.fullmatch(host)
    if (not host_match or not re.fullmatch(r"[0-9a-f]{64}", expected_auth_digest)
            or not 1 <= len(entries) <= _MAX_ITEMS):
        raise _bad_plan()
    descriptions = []
    for entry in entries:
        check_live()
        descriptions.append(_description(*entry))
    check_live()
    response = bridge._request_json("POST", PREPARE_PATH, payload={"items": descriptions},
                                    timeout=90.0, expected_auth_digest=expected_auth_digest)
    check_live()
    items = response.get("items") if isinstance(response, dict) and response.get("_http_status") == 200 else None
    if not isinstance(items, list) or len(items) != len(entries):
        raise _bad_plan()
    plans = [_validate_item(item, expected, host, host_match["region"]) for item, expected in zip(items, descriptions, strict=True)]
    destinations = {}
    uploads = {}
    reused = set()
    for plan, expected, (_, _, source) in zip(plans, descriptions, entries, strict=True):
        proof = (expected["sha256"], expected["bytes"], expected["content_type"])
        if destinations.setdefault(plan.object_key, proof) != proof:
            raise _bad_plan()
        if plan.upload_url:
            uploads.setdefault(plan.object_key, (plan, expected, source))
        else:
            reused.add(plan.object_key)
    for key in reused:
        uploads.pop(key, None)
    if uploads:
        with httpx.HTTPTransport(trust_env=False, retries=0) as transport:
            for plan, expected, source in uploads.values():
                status = _put_with_transient_retry(transport, plan, source, expected, check_live)
                check_live()
                if status == 409:
                    _confirm_conflict(bridge, plan, expected, expected_auth_digest)
                    check_live()
                elif not 200 <= status < 300:
                    raise RuntimeError(f"TOS 참조 파일 전송을 완료하지 못했습니다 (HTTP {status}).")
    return [plan.reference_url for plan in plans]
