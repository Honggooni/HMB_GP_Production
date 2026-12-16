"""Task-linked evidence and explicit gallery review requests. Never starts generation."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

from _hmb_broker_config import normalize_broker_base_url
from _hmb_project import resolve_routing_project as resolve_project

SCHEMA = "hmb-generation-casecard"
VERSION = 1
MAX_RECORD_BYTES = 2 * 1024 * 1024
MAX_HASH_FILE_BYTES = 64 * 1024 * 1024
_LOCK = threading.RLock()
SETTINGS = ("model_id", "task", "input_mode", "resolution", "ratio", "duration",
            "generate_audio", "watermark", "output_format", "return_last_frame",
            "execution_expires_after", "priority", "seed", "camera_fixed")
_TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,255}")
_HASH = re.compile(r"[0-9a-f]{64}")
_SYNC_STATES = {"pending", "synced", "failed", "unsupported", "login_required"}
_VISUAL_ROLES = {"image", "first_frame", "last_frame", "video"}
_PRIVATE_NAME = re.compile(
    r"authorization|bearer|api.?key|access.?token|session|password|secret|credential|"
    r"private.?source|https?|file:|data:|sk-|AIza|eyJ[A-Za-z0-9_-]{12}", re.I
)


def _review_filename(value: Any, *, local_audio: bool = False) -> str:
    if (not isinstance(value, str) or not 1 <= len(value) <= 255 or value != value.strip()
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 or 0xd800 <= ord(c) <= 0xdfff or
                   0x200b <= ord(c) <= 0x200f or 0x202a <= ord(c) <= 0x202e or
                   0x2066 <= ord(c) <= 0x2069 for c in value)
            or any(c in value for c in '/\\:?#<>"|') or ".." in value or _PRIVATE_NAME.search(value)
            or not (re.search(r"\.(?:png|jpe?g|webp|gif|bmp|tiff?|exr|heic|"
                              r"mp4|mov|mkv|webm|avi|m4v|wav|mp3|m4a|aac|flac|ogg)$", value, re.I)
                    or (local_audio and value.lower().endswith((".aif", ".aiff"))))):
        return ""
    return value


def _public_id(value: Any) -> str:
    text = str(value or "")
    return text if _TASK_ID.fullmatch(text) else ""


def _hash(value: Any) -> str:
    text = str(value or "").lower()
    return text if _HASH.fullmatch(text) else ""


def _public_text(value: Any, limit: int = 128) -> str:
    text = str(value or "")
    if (len(text) > limit or re.search(r"https?://|data:|Bearer\s|[\\/?#\x00-\x1f]", text, re.I)):
        return ""
    return text


def _public_shot_name(value: Any) -> str:
    """Optional display name from the immutable creation snapshot only."""
    if not isinstance(value, str):
        return ""
    text = _public_text(value, 128)
    if (not text.strip() or "\x7f" in text or re.search(
        r"(?i)\b(authorization|api[_ -]?key|access[_ -]?token|bearer|password|"
        r"secret|session[_ -]?token)\b\s*[:=]?\s*\S+", text
    )):
        return ""
    return text


def _public_number(value: Any) -> int | float | None:
    # JSON integers need not fit a float. Reject out-of-range values before
    # isfinite converts them, so optional evidence cannot fail with overflow.
    return value if type(value) in {int, float} and abs(value) <= 10**15 and math.isfinite(value) else None


def public_evidence(record: dict[str, Any], *, local_audio_names: bool = False) -> dict[str, Any]:
    """Supplemental evidence only. Broker stored prompt stays authoritative.

    This projection never carries a local path, source URL, credential, prompt
    text, arbitrary diagnostics key or current-node settings into an old Task.
    """
    flat_record = "inputs" not in record and "client_prompt_sha256" in record
    if flat_record:
        flat = record.get("build") if isinstance(record.get("build"), dict) else {}
        record = {**record, "prompt_sha256": record.get("client_prompt_sha256"),
                  "inputs": {"settings": record.get("settings"), "references": record.get("references"),
                             "generation_origin": record.get("shot"),
                             "project_id": record.get("project_id"), "project_name": record.get("project_name")},
                  "build": {"library_version": flat.get("library_version"), "channel": flat.get("channel"),
                            "runtime": {"fingerprint_sha256": flat.get("runtime_fingerprint_sha256")},
                            "package": {"build_fingerprint_sha256": flat.get("build_fingerprint_sha256")},
                            "policy": {"policy_version": flat.get("policy_version"),
                                       "policy_pair_sha256": flat.get("policy_pair_sha256"),
                                       "envelope_sha256": flat.get("policy_envelope_sha256"),
                                       "signature_status": flat.get("policy_signature_status")}}}
    inputs = record.get("inputs") if isinstance(record.get("inputs"), dict) else {}
    project = resolve_project(inputs)
    build = record.get("build") if isinstance(record.get("build"), dict) else {}
    references = []
    raw_references = inputs.get("references")
    frozen = record.get("reference_displays") or []
    for position, row in enumerate((raw_references if isinstance(raw_references, list) else [])[:96]):
        if not isinstance(row, dict):
            continue
        reference = {key: _public_text(row.get(key)) for key in ("role", "kind", "content_status")}
        reference.update({key: _hash(row.get(key)) for key in ("source_identity_sha256", "content_sha256")})
        for key in ("index", "bytes"):
            value = _public_number(row.get(key))
            if value is not None:
                reference[key] = value
        display = row if flat_record else {}
        if not flat_record and position < len(frozen):
            display = frozen[position]
        if isinstance(display, dict) and all(display.get(key) == row.get(key) for key in
                                            ("role", "index", "source_identity_sha256", "content_sha256")):
            name = _review_filename(display.get("file_name"), local_audio=local_audio_names and row.get("role") == "audio")
            if name:
                reference["file_name"] = name
            jpeg = display.get("thumbnail_jpeg")
            if jpeg and row.get("role") in _VISUAL_ROLES:
                from _review_reference_thumbnail import valid_review_thumbnail_jpeg
                if valid_review_thumbnail_jpeg(jpeg):
                    reference["thumbnail_jpeg"] = jpeg
        references.append(reference)
    settings = {}
    for key in SETTINGS:
        if not isinstance(inputs.get("settings"), dict) or key not in inputs["settings"]:
            continue
        value = inputs["settings"][key]
        if type(value) in {bool, type(None)} or _public_number(value) is not None:
            settings[key] = value
        elif isinstance(value, str):
            cleaned = _public_text(value, 256)
            if cleaned:
                settings[key] = cleaned
    origin = inputs.get("generation_origin") if isinstance(inputs.get("generation_origin"), dict) else {}
    shot = {key: _public_id(origin.get(key)) for key in ("channel_uuid", "shot_uuid", "source_node_instance_id")}
    if type(origin.get("number")) is int and 1 <= origin["number"] <= 5:
        shot["number"] = origin["number"]
    name = _public_shot_name(origin.get("name"))
    if name:
        shot["name"] = name
    policy = build.get("policy") if isinstance(build.get("policy"), dict) else {}
    runtime = build.get("runtime") if isinstance(build.get("runtime"), dict) else {}
    package = build.get("package") if isinstance(build.get("package"), dict) else {}
    public_build = {"library_version": _public_text(build.get("library_version")),
                    "channel": _public_id(build.get("channel")),
                    "runtime_fingerprint_sha256": _hash(runtime.get("fingerprint_sha256")),
                    "build_fingerprint_sha256": _hash(package.get("build_fingerprint_sha256")),
                    "policy_version": _public_text(policy.get("policy_version")),
                    "policy_pair_sha256": _hash(policy.get("policy_pair_sha256")),
                    "policy_envelope_sha256": _hash(policy.get("envelope_sha256")),
                    "policy_signature_status": _public_id(policy.get("signature_status"))}
    raw_observation = record.get("agent_observation")
    observation = {}
    if isinstance(raw_observation, dict):
        observation = {key: _public_id(raw_observation.get(key)) for key in
                       ("schema", "run_id", "sampling_policy", "status", "agent_status", "native_input_status")}
        observation["machine_sha256"] = _hash(raw_observation.get("machine_sha256"))
        for field in ("coverage", "skips", "groups"):
            rows = []
            raw_rows = raw_observation.get(field)
            for row in (raw_rows if isinstance(raw_rows, list) else [])[:256]:
                if not isinstance(row, dict):
                    continue
                item = {key: _public_id(row.get(key)) for key in
                        ("kind", "observation_role", "video_uid", "source_uid", "bundle_run_id", "sample_group_id",
                         "status", "reason", "pts_status", "sample_reason", "alignment_status") if key in row}
                token = str(row.get("media_token") or "")
                if re.fullmatch(r"@(image|video)[1-9][0-9]{0,2}", token):
                    item["media_token"] = token
                for key in ("requested_seek_seconds", "decoded_pts_seconds", "requested_source_frame", "decode_seek_seconds"):
                    if key in row:
                        item[key] = _public_number(row[key])
                if "normalized_pts_seconds" in row:
                    pts = row["normalized_pts_seconds"]
                    item["normalized_pts_seconds"] = ([_public_number(v) for v in pts[:8]]
                                                      if isinstance(pts, list) else _public_number(pts))
                if isinstance(row.get("media_tokens"), list):
                    item["media_tokens"] = [v for v in row["media_tokens"][:8]
                                             if isinstance(v, str) and re.fullmatch(r"@(image|video)[1-9][0-9]{0,2}", v)]
                rows.append(item)
            observation[field] = rows
        budget = raw_observation.get("budget_summary")
        observation["budget_summary"] = {key: _public_number(budget.get(key)) for key in
            ("attachment_limit", "image_limit", "encoded_byte_limit", "preparation_seconds_limit", "attachments_prepared",
             "attachments_delivered", "encoded_bytes_prepared", "elapsed_seconds") if key in budget} if isinstance(budget, dict) else {}
    return {"schema": SCHEMA, "version": 1,
            "project_id": project["project_id"], "project_name": project["project_name"],
            "case_id": _hash(record.get("case_id")), "input_evidence_sha256": _hash(record.get("input_evidence_sha256")),
            "client_prompt_sha256": _hash(record.get("prompt_sha256")), "build": public_build,
            "shot": shot, "settings": settings, "references": references, "agent_observation": observation}


def bind_task_origin(task_id: str, origin: str, *, root: Path | str | None = None) -> None:
    """Private credential-free routing metadata, never a public casecard field."""
    if not _public_id(task_id):
        raise ValueError("Invalid Task ID.")
    # A gateway's base path is part of the Task's immutable routing identity.
    # Never reduce it to scheme/host or follow a later shared-address change.
    try:
        canonical = normalize_broker_base_url(origin)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid Task origin.") from exc
    path = review_root(root) / "task-origins" / (hashlib.sha256(task_id.encode()).hexdigest() + ".json")
    with _LOCK:
        previous = _read(path)
        if path.exists() and previous is None:
            raise ValueError("Task origin record is unreadable.")
        if previous:
            try:
                previous_base = normalize_broker_base_url(previous.get("origin"))
            except (TypeError, ValueError) as exc:
                raise ValueError("Task origin record is unreadable.") from exc
            if previous.get("task_id") != task_id or previous_base != canonical:
                raise ValueError("Task origin is immutable.")
        if not previous:
            _write(path, {"schema": "hmb-private-task-origin", "version": 1,
                          "task_id": task_id, "origin": canonical})


def task_origin(task_id: str, *, root: Path | str | None = None) -> str:
    if not _public_id(task_id):
        return ""
    record = _read(review_root(root) / "task-origins" / (hashlib.sha256(task_id.encode()).hexdigest() + ".json"))
    return str(record.get("origin") or "") if record and record.get("schema") == "hmb-private-task-origin" and record.get("task_id") == task_id else ""


def bind_task_project(task_id: str, project: Any, *, root: Path | str | None = None) -> None:
    """Immutable source-project identity, independent of optional case capture."""
    if not _public_id(task_id):
        raise ValueError("Invalid Task ID.")
    identity = resolve_project(project, default_legacy=False)
    public = {key: identity[key] for key in ("project_id", "project_name")}
    path = review_root(root) / "task-projects" / (hashlib.sha256(task_id.encode()).hexdigest() + ".json")
    with _LOCK:
        previous = _read(path)
        if path.exists() and previous is None:
            raise ValueError("Task project record is unreadable.")
        if previous and (previous.get("task_id") != task_id or
                         resolve_project(previous, default_legacy=False) != identity):
            raise ValueError("Task project is immutable.")
        if previous is None:
            _write(path, {"schema": "hmb-private-task-project", "version": 1,
                          "task_id": task_id, **public})


def task_project(task_id: str, *, root: Path | str | None = None) -> dict[str, str]:
    if not _public_id(task_id):
        raise ValueError("Invalid Task ID.")
    path = review_root(root) / "task-projects" / (hashlib.sha256(task_id.encode()).hexdigest() + ".json")
    record = _read(path)
    if path.exists():
        if not record or record.get("schema") != "hmb-private-task-project" or record.get("task_id") != task_id:
            raise ValueError("Task project record is unreadable.")
        return resolve_project(record, default_legacy=False)
    case = read_case(task_id, root=root)
    # All historical unpartitioned Tasks belong to Superwings12. Never use
    # today's selected ImageAsset project to rewrite that historical identity.
    return resolve_project(case.get("inputs") if case else None)


def mark_server_sync(task_id: str, *, status: str, evidence_sha256: str = "", reason: str = "",
                     root: Path | str | None = None) -> dict[str, Any] | None:
    if status not in _SYNC_STATES:
        raise ValueError("Invalid sync state.")
    with _LOCK:
        record = read_case(task_id, root=root)
        if not record:
            return None
        # Retry/login state does not erase the last successful immutable
        # binding. It is used only when the full public projection matches.
        previous = record.get("server_sync")
        previous = previous if isinstance(previous, dict) else {}
        bound_digest = _hash(evidence_sha256) or _hash(previous.get("evidence_sha256"))
        record["server_sync"] = {"status": status, "evidence_sha256": bound_digest,
                                 "reason": _public_id(reason), "updated_at": _now()}
        _write(review_root(root) / "cases" / (record["case_id"] + ".json"), record)
        return deepcopy(record["server_sync"])


def mark_review_sync(task_id: str, review_id: str, *, status: str, reason: str = "",
                     root: Path | str | None = None) -> None:
    if status not in _SYNC_STATES:
        raise ValueError("Invalid sync state.")
    with _LOCK:
        record = read_case(task_id, root=root)
        if not record:
            return
        for row in record.get("reviews", []):
            if row.get("review_id") == review_id:
                row["server_sync"] = {"status": status, "reason": _public_id(reason), "updated_at": _now()}
                _write(review_root(root) / "cases" / (record["case_id"] + ".json"), record)
                return


def cache_server_feedback(task_id: str, rows: list[dict[str, Any]], *, has_more: bool = False,
                          root: Path | str | None = None) -> dict[str, Any]:
    """Read-only web feedback projection; never replaces locally authored notes."""
    if not _public_id(task_id):
        raise ValueError("Invalid Task ID.")
    cleaned = []
    seen = set()
    for row in rows[:100]:
        if (not isinstance(row, dict) or row.get("task_id", task_id) != task_id
                or type(row.get("score")) is not int or row["score"] not in {1, 2, 3, 4, 5}
                or row.get("category") not in {"identity", "motion", "camera", "material", "environment", "other"}):
            raise ValueError("Invalid server feedback.")
        identity = _public_id(row.get("client_review_id") or row.get("review_id") or row.get("id"))
        if not identity or identity in seen:
            continue
        seen.add(identity)
        cleaned.append({"review_id": identity, "score": row["score"], "category": row["category"],
                        "note": str(row.get("note") or "")[:4000], "created_at": _public_text(row.get("created_at"), 80),
                        "input_evidence_sha256": _hash(row.get("input_evidence_sha256")),
                        "source": "broker_owned_task_feedback", "authority": "untrusted_evidence_only"})
    snapshot = {"schema": "hmb-server-task-feedback", "version": 1, "task_id": task_id,
                "items": cleaned, "has_more": bool(has_more), "retrieved_at": _now()}
    with _LOCK:
        _write(review_root(root) / "server-feedback" / (hashlib.sha256(task_id.encode()).hexdigest() + ".json"), snapshot)
    return deepcopy(snapshot)


def read_server_feedback(task_id: str, *, root: Path | str | None = None) -> dict[str, Any] | None:
    if not _public_id(task_id):
        return None
    record = _read(review_root(root) / "server-feedback" / (hashlib.sha256(task_id.encode()).hexdigest() + ".json"))
    return deepcopy(record) if record and record.get("task_id") == task_id and record.get("schema") == "hmb-server-task-feedback" else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def review_root(root: Path | str | None = None) -> Path:
    if root is not None:
        return Path(root)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "HMB_GP_Production" / "reviews" / "v1"


def _write(path: Path, value: dict[str, Any]) -> None:
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    if len(data) > MAX_RECORD_BYTES:
        raise ValueError("Casecard exceeds its bounded local record size.")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        with temporary.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _read(path: Path) -> dict[str, Any] | None:
    try:
        if path.stat().st_size > MAX_RECORD_BYTES:
            return None
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


class GalleryReportError(ValueError):
    """Only fixed user-facing messages, never raw response text or credentials."""


_CUT_SCHEMA = "hmb-review-cut-workflow-v1"
_CUT_KEY = re.compile(r"e[0-9]{3}s[0-9]{3}c[0-9]{3}")
_REPORT_PLANS: dict[str, str] = {}
_UNKNOWN_REPORT = "로동보고 접수 여부가 미확정입니다. 다시 누르면 기존 요청의 결과만 조회합니다."
_INVALID_PREVIEW = "로동보고 대상을 확인하지 못했습니다. 웹에서 원본 영상과 컷 연결을 확인하세요."
_REPORT_CONFIRMED = "로동보고가 접수되었습니다. 담당 팀장·관리자의 컨펌을 기다리고 있습니다."


@contextmanager
def _report_session(bridge, task_id, project_id):
    """Bind all requests to one verified login, with a per-Task cross-process lock."""
    if not isinstance(task_id, str) or not _public_id(task_id) or not isinstance(project_id, str) or not project_id:
        raise GalleryReportError(_INVALID_PREVIEW)
    try:
        project = resolve_project(project_id, default_legacy=False)
    except ValueError:
        raise GalleryReportError(_INVALID_PREVIEW) from None
    if project["project_id"] != project_id:
        raise GalleryReportError(_INVALID_PREVIEW)
    origin = normalize_broker_base_url(bridge.server_url)
    route = bridge._review_task_path(task_id) + "/cut-workflow/"
    me = bridge._request_json("GET", "/api/me", payload=None, timeout=8)
    actor = me.get("id")
    with bridge._reference_principal_scope(me) as principal:
        auth = bridge._reference_auth_digest
        if (not principal or not auth or me.get("_http_status") != 200
                or type(actor) is not int or actor < 1 or me.get("enabled") != 1
                or me.get("approval_status") != "approved"):
            raise GalleryReportError("로동보고를 요청할 계정을 확인하세요.")

    def request(action, payload=None):
        if bridge.server_url != origin:
            raise GalleryReportError(_INVALID_PREVIEW)
        return bridge._request_json("GET" if payload is None else "POST", route + action,
                                    payload=payload, timeout=20, expected_auth_digest=auth)

    scope = _digest([origin, principal, project_id, task_id])
    path = review_root() / "gallery-reports" / (scope + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a+b") as handle:
        try:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise GalleryReportError("이 영상의 로동보고를 이미 확인 중입니다.") from None
        yield path, request, actor, project


def _cut_response(data, task_id):
    return isinstance(data, dict) and data.get("schema") == _CUT_SCHEMA and data.get("task_id") == task_id


def _report_owner(identity, actor, project):
    return (isinstance(identity, dict) and type(identity.get("owner_user_id")) is int
            and identity["owner_user_id"] == actor and identity.get("project_id") == project["project_id"]
            and identity.get("project_name") == project["project_name"])


def _report_notice(notice, task_id, actor, keys):
    return (isinstance(notice, dict) and notice.get("kind") == "submit"
            and type(notice.get("owner_user_id")) is int and notice["owner_user_id"] == actor
            and notice.get("task_id") == task_id and notice.get("cut_keys") == keys
            and notice.get("prior_task_ids") == [] and notice.get("continuation_task_ids", []) == []
            and not notice.get("binding_addition") and not notice.get("reason"))


def _report_changes_other_work(data):
    return (data.get("owner_replacements", {}) != {} or data.get("related_work_resets", {}) != {}
            or data.get("omitted_cut_keys", []) != [] or any(data.get(field) for field in (
                "binding_addition", "reviewer_correction", "approval_auto_report", "reviewer_transition_keys",
                "approval_retained_keys", "repair_report_token", "replacement_operation_id")))


def _report_receipt(response, result, task_id, marker, actor, project):
    keys = marker["cut_keys"]
    if (not _cut_response(response, task_id) or response.get("_http_status") != 200
            or not _cut_response(result, task_id) or result.get("applied") is not True
            or result.get("action") != "submit" or result.get("affected_task_ids") != [task_id]
            or result.get("request_id") != marker["request_id"] or result.get("operation_id") != marker["request_id"]
            or result.get("cut_keys") != keys or result.get("confirmation_state") != "pending"
            or _report_changes_other_work(result)):
        return False
    if result is not response and ("result" in result or "receipt_lookup" in response):
        if result.get("result") != {k: v for k, v in result.items() if k != "result"}:
            return False
    # Older servers supply the full, authorized workflow alongside the operation.
    workflow = response.get("cut_workflow")
    if "cgt_representative" not in marker and "receipt_lookup" not in response and (
            result is not response or isinstance(workflow, dict) and "identity" in workflow):
        return _cut_response(workflow, task_id) and _report_owner(workflow.get("identity"), actor, project)

    # Current servers return the immutable cut snapshot, without a fresh identity.
    # Bind it to the scoped preview via its actor, operation, cuts and versions.
    if result is not response and (response.get("receipt_lookup") is not True or "cut_workflow" in response):
        return False
    snapshot = result.get("cut_workflow")
    notice = result.get("notification_preview")
    versions = result.get("state_versions")
    delivery = result.get("self_delivery_read")
    if (not isinstance(snapshot, dict) or any(k in snapshot for k in ("identity", "task_id", "schema"))
            or snapshot.get("confirmation_state") != "pending" or snapshot.get("self_revision") is not False
            or snapshot.get("reason") != "" or result.get("omitted_cut_keys") != []
            or not _report_notice(notice, task_id, actor, keys) or snapshot.get("notification_preview") != notice
            or not isinstance(delivery, dict) or delivery.get("operation_id") != marker["request_id"]
            or type(delivery.get("actor_user_id")) is not int or delivery["actor_user_id"] != actor
            or not isinstance(versions, dict) or set(versions) != set(keys)):
        return False
    cuts = snapshot.get("cuts")
    if not isinstance(cuts, list) or len(cuts) != len(keys):
        return False
    seen = set()
    for cut in cuts:
        if not isinstance(cut, dict) or cut.get("key") not in keys:
            return False
        key = cut["key"]
        if (key in seen or cut.get("task_id") != task_id or cut.get("cut_key") != key
                or cut.get("state") != "pending" or cut.get("self_revision") != 0
                or type(versions[key]) is not int or versions[key] < 1
                or type(cut.get("version")) is not int or cut["version"] != versions[key]):
            return False
        seen.add(key)
    representative = marker.get("cgt_representative")
    cgt_fields = ("cgt_delivery_required", "cgt_project", "cgt_representative")
    if not representative:
        return not any(k in result for k in (*cgt_fields, "cgt_action_progress"))
    if representative != cuts[0]["key"]:
        return False
    if any(k in result for k in cgt_fields):
        return (result.get("cgt_delivery_required") is True and result.get("cgt_project") == project["project_id"]
                and result.get("cgt_representative") == representative)
    # Earlier CGT receipts have progress but none of the three binding fields.
    progress = result.get("cgt_action_progress")
    return isinstance(progress, dict) and progress.get("state") in ("processing", "blocked", "unknown", "succeeded")


def _reconcile_report(path, request, task_id, actor, project):
    """An interrupted apply is a read-only operation even after restarting the engine."""
    try:
        marker = _read(path)
        if (not marker or marker.get("scope") != path.stem
                or not re.fullmatch(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", marker["request_id"])
                or not isinstance(marker["cut_keys"], list) or not 1 <= len(marker["cut_keys"]) <= 5
                or not all(_CUT_KEY.fullmatch(key) for key in marker["cut_keys"])
                or marker["cut_keys"] != sorted(set(marker["cut_keys"]))
                or marker.get("cgt_representative") not in [None, *marker["cut_keys"]]):
            raise ValueError()
        status = request("status?request_id=" + marker["request_id"])
        if _report_receipt(status, status.get("operation"), task_id, marker, actor, project):
            path.unlink()
            return "이전 로동보고의 접수를 확인했습니다. 새 요청은 보내지 않았습니다."
    except Exception:
        pass
    raise GalleryReportError(_UNKNOWN_REPORT)


def _report_clean_binding(data):
    reset = data.get("confirmation_reset", {"active": False})
    return (data.get("binding_required") is False and data.get("binding_review_required", False) is False
            and isinstance(reset, dict) and reset.get("active") is False)


def _report_direct_preview(state, request, actor, project, task_id):
    """A CGT star returns capabilities, not an action. Request only the owner's submit preview."""
    if (not _cut_response(state, task_id) or state.get("direct_cgt_actions") is not True
            or state.get("can_submit") is not True or state.get("submit_resolution_block") is not None
            or state.get("legacy_task_actions") != [] or not _report_clean_binding(state)
            or state.get("self_revision") is not False or state.get("confirmation_state") != ""
            or not _report_owner(state.get("identity"), actor, project)):
        raise GalleryReportError("새 로동보고 권한과 영상의 컷 연결·현재 상태를 웹에서 확인하세요.")
    return _report_fresh_submit(state, request, task_id, direct=True)


def _report_fresh_submit(state, request, task_id, *, direct):
    """Obtain a submit-only token for the exact unchanged, unreported cuts."""
    cuts = state.get("cuts")
    if (not isinstance(cuts, list) or not 1 <= len(cuts) <= 5
            or any(not isinstance(c, dict) or c.get("state") not in ("", "withdrawn") or c.get("self_revision")
                   or type(c.get("version")) is not int or c["version"] < 0
                   or not isinstance(c.get("key"), str) or not _CUT_KEY.fullmatch(c["key"])
                   or (not direct and c.get("selected") is not True)
                   or c.get("pending_count") != 0 or c.get("pending_tasks") != [] for c in cuts)):
        raise GalleryReportError("기존 보고와 겹치거나 상태를 확인할 수 없는 컷이 있습니다. 웹에서 확인하세요.")
    plan = request("preview", {"action": "submit"})
    if (not _cut_response(plan, task_id) or plan.get("_http_status") != 200
            or plan.get("action") != "submit" or plan.get("direct_cgt_action") is not direct
            or plan.get("identity") != state["identity"]
            or (not direct and plan.get("check_token") == state.get("check_token"))
            or not isinstance(plan.get("cuts"), list) or len(plan["cuts"]) != len(cuts)
            or any(not isinstance(row, dict) or type(row.get("version")) is not int
                   or any(row.get(k) != before.get(k) for k in ("key", "state", "version"))
                   for row, before in zip(plan["cuts"], cuts))):
        raise GalleryReportError(_INVALID_PREVIEW)
    return plan


def _report_preview_details(data, actor, project, task_id, request):
    if not _cut_response(data, task_id) or data.get("_http_status") != 200:
        raise GalleryReportError(_INVALID_PREVIEW)
    direct = "cut_workflow" in data
    if direct and "preview" in data:
        raise GalleryReportError(_INVALID_PREVIEW)
    plan = _report_direct_preview(data["cut_workflow"], request, actor, project, task_id) if direct else data.get("preview")
    if not _cut_response(plan, task_id):
        raise GalleryReportError(_INVALID_PREVIEW)
    identity = plan.get("identity")
    if not _report_owner(identity, actor, project):
        raise GalleryReportError("현재 계정과 프로젝트의 본인 영상만 로동보고할 수 있습니다.")
    action = plan.get("action")
    if action == "self_complete" and plan.get("phase") == "submit":
        # A lead's star defaults to self-completion. Never reuse its token,
        # request body or approval privileges for a gallery report.
        if (direct or plan.get("direct_cgt_action") is not False or not _report_clean_binding(plan)
                or plan.get("can_apply") is not True or plan.get("blockers") != []
                or plan.get("self_revision") is not False or plan.get("requires_reason") is not False
                or plan.get("prior_approvals") != [] or _report_changes_other_work(plan)):
            raise GalleryReportError("기존 보고와 컷 상태를 웹에서 확인하세요. 본인 직접 완료는 진행하지 않았습니다.")
        plan = _report_fresh_submit(plan, request, task_id, direct=False)
    elif action == "self_complete" and plan.get("phase") == "approve":
        raise GalleryReportError("이미 컨펌 대기 중인 영상입니다. 웹에서 기존 보고를 확인하세요.")
    elif action in ("approve", "withdraw", "unapprove"):
        raise GalleryReportError("기존 컨펌 상태를 웹에서 확인하세요. 승인·철회는 여기서 처리하지 않습니다.")
    elif action != "submit":
        raise GalleryReportError(_INVALID_PREVIEW)
    if not _report_clean_binding(plan) or plan.get("direct_cgt_action", False) is not direct:
        raise GalleryReportError(_INVALID_PREVIEW)
    modern = "direct_cgt_action" in plan
    if (_report_changes_other_work(plan) or modern and (
            plan.get("owner_replacements") != {} or plan.get("related_work_resets") != {})):
        raise GalleryReportError("기존 로동보고를 대체하거나 다른 컷에 영향을 줄 수 있습니다. 웹에서 확인하세요.")
    if plan.get("requires_reason") is not False or plan.get("self_revision") is not False or plan.get("prior_approvals") != []:
        raise GalleryReportError("기존 컨펌 또는 자체수정 이력이 있습니다. 웹에서 대상과 사유를 확인하세요.")
    if plan.get("can_apply") is not True or plan.get("blockers") != []:
        raise GalleryReportError("현재 요청할 수 없습니다. 웹에서 컷별 대기 수와 담당자 권한을 확인하세요.")
    cuts = plan.get("cuts")
    if not isinstance(cuts, list) or not 1 <= len(cuts) <= 5:
        raise GalleryReportError(_INVALID_PREVIEW)
    rows = []
    keys = []
    for cut in cuts:
        if not isinstance(cut, dict):
            raise GalleryReportError(_INVALID_PREVIEW)
        key, count, pending = cut.get("key"), cut.get("pending_count"), cut.get("pending_tasks")
        if (not isinstance(key, str) or not _CUT_KEY.fullmatch(key) or key in keys
                or key[:4] != identity.get("episode") or cut.get("selected") is not True
                or cut.get("state") not in ("", "withdrawn", "revision_requested") or cut.get("self_revision")
                or type(count) is not int or not 0 <= count < (1 if modern else 2)
                or not isinstance(pending, list) or len(pending) != count
                or any(not isinstance(item, dict) or not isinstance(item.get("task_id"), str)
                       or not _public_id(item["task_id"]) or item["task_id"] == task_id for item in pending)):
            raise GalleryReportError(_INVALID_PREVIEW)
        keys.append(key)
        rows.append(f"{key}  ·  내 대기 {count}건 → {count + 1}건")
    keys.sort()
    body = {"action": "submit", "cut_keys": keys, "prior_task_ids": []}
    notice = plan.get("notification_preview")
    token = plan.get("check_token")
    bound = identity.get("cuts")
    if (plan.get("request_payload") != body or not isinstance(token, str) or not _HASH.fullmatch(token)
            or not isinstance(bound, list) or len(bound) != len(keys)
            or not all(isinstance(c, dict) and c.get("key") in keys for c in bound)
            or sorted(c["key"] for c in bound) != keys
            or not _report_notice(notice, task_id, actor, keys)):
        raise GalleryReportError(_INVALID_PREVIEW)
    warnings = {"other_owner_confirmed": "다른 제작자의 컨펌완료 컷과 겹칩니다. 기존 컨펌은 유지됩니다.",
                "other_split_cut": "같은 샷의 다른 분리컷이 있습니다. 대기 수는 각각 계산합니다."}
    if direct:
        warnings["cgt_delivery_waiting"] = "기존 CGT 처리 결과가 확인되면 새 영상이 전송됩니다."
    if not isinstance(plan.get("warnings"), list) or len(plan["warnings"]) > len(warnings):
        raise GalleryReportError(_INVALID_PREVIEW)
    for warning in plan["warnings"]:
        if not isinstance(warning, dict) or warning.get("code") not in warnings:
            raise GalleryReportError(_INVALID_PREVIEW)
        rows.append(warnings[warning["code"]])
    if modern:
        # Local metadata only. The representative is the first bound cut, not the first sorted key.
        body["_cgt_representative"] = bound[0]["key"] if direct else None
    title = "다음 컷의 로동보고와 CGT 전송을 요청합니다." if direct else "담당 팀장과 관리자에게 다음 컷의 컨펌을 요청합니다."
    message = f"{project['project_name']} · {title}\n" + "\n".join(rows)
    return message, {**body, "check_token": token, "request_id": str(uuid4())}


def gallery_report_preview(bridge, task_id: str, project_id: str) -> tuple[str, dict | None]:
    """Return safe confirmation text and a private single-use plan. No state-changing request."""
    with _report_session(bridge, task_id, project_id) as (path, request, actor, project):
        with _LOCK:
            _REPORT_PLANS.pop(path.stem, None)
        if path.exists():
            return _reconcile_report(path, request, task_id, actor, project), None
        message, plan = _report_preview_details(request("star-preview", {}), actor, project, task_id, request)
        with _LOCK:
            if len(_REPORT_PLANS) >= 256:
                _REPORT_PLANS.pop(next(iter(_REPORT_PLANS)))
            _REPORT_PLANS[path.stem] = _digest(plan)
        return message, plan


def gallery_report_submit(bridge, task_id: str, project_id: str, private_plan: dict) -> str:
    """Apply only a user-confirmed submit. Never replay a write on transport failure."""
    from _hmb_broker_transport import _BrokerAuthenticationError, _DraftFinalPreflightError

    with _report_session(bridge, task_id, project_id) as (path, request, actor, project):
        if path.exists():
            return _reconcile_report(path, request, task_id, actor, project)
        plan = deepcopy(private_plan)
        with _LOCK:
            if _REPORT_PLANS.get(path.stem) != _digest(plan):
                raise GalleryReportError("계정이나 검토 대상이 바뀌었습니다. 로동보고 내용을 다시 확인하세요.")
            del _REPORT_PLANS[path.stem]
        # Persist only the lookup identity. The token, plan, credentials and
        # server's private notification text never enter the recovery record.
        marker = {"scope": path.stem, "request_id": plan["request_id"], "cut_keys": plan["cut_keys"]}
        if "_cgt_representative" in plan:
            marker["cgt_representative"] = plan.pop("_cgt_representative")
        _write(path, marker)
        try:
            result = request("apply", plan)
        except Exception as exc:
            if (isinstance(exc, (_BrokerAuthenticationError, _DraftFinalPreflightError))
                    or getattr(exc, "status_code", None) in (400, 401, 403, 404, 409, 422)):
                path.unlink()
                raise GalleryReportError("요청이 적용되지 않았습니다. 계정과 최신 컷 상태를 다시 확인하세요.") from None
            if getattr(exc, "status_code", None) in (429, 503):
                raise GalleryReportError(_UNKNOWN_REPORT) from None
        else:
            if _report_receipt(result, result, task_id, marker, actor, project):
                path.unlink()
                if marker.get("cgt_representative"):
                    return "로동보고가 접수되었습니다. CGT 전송 결과는 웹에서 확인하세요."
                return _REPORT_CONFIRMED
        return _reconcile_report(path, request, task_id, actor, project)


def describe_reference(value: Any, *, role: str, index: int, display: dict | None = None,
                       image_metadata: dict | None = None) -> dict[str, Any]:
    """Fingerprint the authored source, before uploads replace its identity."""
    raw = value
    if isinstance(raw, dict):
        if display is not None:
            explicit = _review_filename(raw.get("file_name") or raw.get("filename"))
            if explicit:
                display["file_name"] = explicit
        raw = raw.get("value") or raw.get("url") or raw.get("path") or ""
    elif not isinstance(raw, (str, Path)):
        raw = getattr(raw, "value", "")
    text = str(raw or "")
    result: dict[str, Any] = {"role": role, "index": index,
                              "source_identity_sha256": hashlib.sha256(text.encode()).hexdigest()}
    if text.startswith("data:"):
        result.update(kind="inline", content_status="source_identity_only")
        return result
    parsed = urlsplit(text)
    if parsed.scheme in {"http", "https"}:
        # Signed query strings and private URLs never enter the casecard.
        result.update(kind="remote", content_status="not_downloaded")
        return result
    path = Path(text)
    try:
        if path.is_file():
            stat = path.stat()
            result.update(kind="local", path=str(path.resolve()), bytes=stat.st_size,
                          mtime_ns=stat.st_mtime_ns, content_status="size_limit")
            if display is not None and (leaf := _review_filename(path.name)):
                display["file_name"] = leaf
            if stat.st_size <= MAX_HASH_FILE_BYTES:
                digest = hashlib.sha256()
                image = display is not None and role in {"image", "first_frame", "last_frame"}
                video = display is not None and role == "video"
                probe = hashlib.sha256(str(stat.st_size).encode("ascii")) if image else None
                sample_size = 65536
                head = tail = b""
                with path.open("rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(block)
                        if probe is not None:
                            probe.update(block)
                        if video:
                            if not head:
                                head = block[:sample_size * 2]
                            tail = (tail + block[-sample_size:])[-sample_size:]
                if path.stat().st_mtime_ns == stat.st_mtime_ns and path.stat().st_size == stat.st_size:
                    result.update(content_sha256=digest.hexdigest(), content_status="full_sha256")
                    # Reproduce library cache identities from this same bounded original read.
                    # Registration and playblast hashes use different identities and algorithms.
                    if image and probe is not None:
                        metadata = image_metadata or {}
                        identity = os.path.normcase(result["path"]).replace(chr(92), "/")
                        project, relative = metadata.get("asset_project_uid"), metadata.get("relative_path")
                        if isinstance(project, str) and project and isinstance(relative, str) and relative:
                            identity = "project|" + project + "|" + relative.replace(chr(92), "/").strip("/").casefold()
                        signature = hashlib.sha256("|".join((identity, str(stat.st_size),
                            str(stat.st_mtime_ns), probe.hexdigest())).encode()).hexdigest()
                        if not metadata.get("media_signature") or metadata["media_signature"] == signature:
                            display["cache_key"] = signature
                    elif video:
                        sample = (b"full|" + head if stat.st_size <= 2 * sample_size
                                  else b"head-tail|" + head[:sample_size] + tail)
                        identity = result["path"].replace(chr(92), "/").casefold()
                        display["cache_key"] = hashlib.sha256("|".join((identity, str(stat.st_size),
                            str(stat.st_mtime_ns), hashlib.sha256(sample).hexdigest())).encode()).hexdigest()[:24]
                else:
                    result["content_status"] = "changed_while_reading"
            return result
    except (OSError, ValueError):
        pass
    result.update(kind="unresolved", content_status="unavailable")
    return result


def capture_inputs(params: dict[str, Any]) -> dict[str, Any]:
    project = resolve_project(params)
    references = []
    displays = []
    bound_images = {source.get("provider_reference"): source for source in
                    params.get("_hmb_shot_image_sources", ()) if isinstance(source, dict)}
    for role, field in (("image", "reference_images"), ("video", "video_references"),
                        ("audio", "reference_audio"), ("first_frame", "first_frame"),
                        ("last_frame", "last_frame")):
        raw = params.get(field)
        values = raw if isinstance(raw, (list, tuple)) else [raw] if raw else []
        for index, value in enumerate(values[:32]):
            display = {}
            binding = bound_images.get(f"@image{index + 1}", {}) if role == "image" else {}
            metadata = binding.get("metadata")
            # A registered P: path can legitimately resolve to its UNC alias. Accept that
            # mapping only if the snapshot supplied a signature we will rederive from the
            # captured bytes, timestamp, size and portable image identity.
            if binding.get("source") != value and not (isinstance(metadata, dict) and
                    isinstance(metadata.get("media_signature"), str) and _HASH.fullmatch(metadata["media_signature"])):
                metadata = None
            reference = describe_reference(value, role=role, index=index, display=display,
                                           image_metadata=metadata if isinstance(metadata, dict) else None)
            references.append(reference)
            displays.append({**display, **{key: reference[key] for key in
                            ("role", "index", "source_identity_sha256", "content_sha256") if key in reference}})
    settings = {name: params[name] for name in SETTINGS
                if name in params and isinstance(params[name], (str, bool, int, float, type(None)))}
    return {"settings": settings, "references": references, "_review_displays": displays,
            "project_id": project["project_id"], "project_name": project["project_name"],
            "generation_origin": deepcopy(params.get("_hmb_generation_origin") or {})}


def start_case(client_request_id: str, inputs: dict[str, Any], submitted_prompt: str,
               diagnostics: dict[str, Any], observation: dict[str, Any],
               *, root: Path | str | None = None) -> str:
    if not client_request_id or len(client_request_id) > 256:
        raise ValueError("A bounded client request ID is required.")
    base = review_root(root)
    case_id = hashlib.sha256(client_request_id.encode()).hexdigest()
    with _LOCK:
        path = base / "cases" / (case_id + ".json")
        previous = _read(path)
        if previous is not None:
            return case_id  # Recovery cannot replace the original evidence.
        prompt = str(submitted_prompt)
        inputs = dict(inputs)
        displays = inputs.pop("_review_displays", None)
        record = {"schema": SCHEMA, "version": VERSION, "case_id": case_id,
                  "client_request_id": client_request_id, "task_id": "",
                  "created_at": _now(), "updated_at": _now(), "status": "prepared",
                  "inputs": deepcopy(inputs), "submitted_prompt": prompt[:50000],
                  "prompt_truncated": len(prompt) > 50000,
                  "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                  "build": deepcopy(diagnostics), "agent_observation": deepcopy(observation),
                  "stage_elapsed_seconds": {}, "reviews": []}
        record["input_evidence_sha256"] = _digest({key: record[key] for key in
            ("inputs", "prompt_sha256", "build", "agent_observation")})
        if displays:
            record["reference_display_sources"] = displays
            if len(json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8")) > MAX_RECORD_BYTES - 8192:
                record.pop("reference_display_sources")
        _write(path, record)
        _write(base / "tasks" / (hashlib.sha256(client_request_id.encode()).hexdigest() + ".json"),
               {"task_id": client_request_id, "case_id": case_id})
    return case_id


def _cached_reference_artwork(role: str, signature: str) -> str | None:
    """Use bounded local cache bytes; never call publication, poster generation or a URL."""
    from _review_reference_thumbnail import MAX_CACHED_BYTES, review_thumbnail_jpeg
    if role == "video" and re.fullmatch(r"[a-f0-9]{24}", signature):
        import HMBVideoPickerLibrary as picker
        path = picker._video_media_cache_path(signature, "poster")
    elif role in {"image", "first_frame", "last_frame"} and _HASH.fullmatch(signature):
        import HMBImageAssetLibrary as images
        metadata, _ = images._thumbnail_cache_paths(signature)
        if images._is_reparse_point(metadata) or not 0 < metadata.stat().st_size <= 16384:
            return None
        with metadata.open("rb") as stream:
            info = json.loads(stream.read(16385))
        if (not isinstance(info, dict) or info.get("signature") != signature
                or info.get("extension") not in ("webp", "png")):
            return None
        _, path = images._thumbnail_cache_paths(signature, info["extension"])
        if info.get("bytes", path.stat().st_size) != path.stat().st_size:
            return None
    else:
        return None
    if path is None or path.is_symlink() or not path.is_file():
        return None
    stat = path.stat(follow_symlinks=False)
    if getattr(stat, "st_file_attributes", 0) & 0x400 or not 0 < stat.st_size <= MAX_CACHED_BYTES:
        return None
    with path.open("rb") as stream:
        data = stream.read(MAX_CACHED_BYTES + 1)
    if len(data) != stat.st_size:
        return None
    return review_thumbnail_jpeg(data)


def freeze_reference_displays(task_id: str, record: dict, capabilities: dict, *,
                              recover_saved_names: bool = False,
                              root: Path | str | None = None) -> dict:
    """Freeze presentation once after generation, before the optional casecard PUT."""
    sources = record.get("reference_display_sources")
    if not sources and recover_saved_names:
        # Historical local records retain the exact original paths. Only
        # publish their basenames; a current graph or directory is not evidence.
        sources = []
        for row in (record.get("inputs") or {}).get("references") or ():
            display = {k: row[k] for k in ("role", "index", "source_identity_sha256", "content_sha256") if k in row}
            if row.get("kind") == "local" and isinstance(row.get("path"), str):
                name = _review_filename(Path(row["path"]).name)
                if name:
                    display["file_name"] = name
            sources.append(display)
    if not sources or "reference_displays" in record:
        return record
    allowed = capabilities.get("casecard_reference_thumbnail_jpeg_v1") is True
    presentations = []
    local_size = len(json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
    wire_size = len(json.dumps(public_evidence(record), ensure_ascii=True).encode("utf-8"))
    for source in sources:
        display = {k: v for k, v in source.items() if k != "cache_key"}
        if allowed and source.get("content_sha256") and source.get("cache_key"):
            try:
                jpeg = _cached_reference_artwork(source["role"], source["cache_key"])
            except (OSError, ImportError, TypeError, ValueError):
                jpeg = None
            if jpeg:
                display["thumbnail_jpeg"] = jpeg
        presentations.append(display)
        display_length = len(json.dumps(display, ensure_ascii=True).encode("utf-8")) + 128
        local_size += display_length
        wire_size += display_length
    # The shipped review bridge serializes JSON with at most this escaped size.
    # Charge conservatively for all display fields and trim trailing posters first.
    for display in reversed(presentations):
        if wire_size < 1024 * 1024 - 1024 and local_size < MAX_RECORD_BYTES - 8192:
            break
        removed = display.pop("thumbnail_jpeg", "")
        wire_size -= len(removed)
        local_size -= len(removed)
    with _LOCK:
        base = review_root(root)
        current = read_case(task_id, root=base)
        if not current or current.get("case_id") != record["case_id"]:
            raise ValueError("The local review task binding changed.")
        if "reference_displays" in current:
            return current
        current["reference_displays"] = presentations if local_size < MAX_RECORD_BYTES - 8192 else []
        _write(base / "cases" / (record["case_id"] + ".json"), current)
        return current


def read_case(task_id: str, *, root: Path | str | None = None) -> dict[str, Any] | None:
    if not task_id or len(task_id) > 256:
        return None
    base = review_root(root)
    alias = _read(base / "tasks" / (hashlib.sha256(task_id.encode()).hexdigest() + ".json"))
    if not alias or alias.get("task_id") != task_id:
        return None
    case_id = str(alias.get("case_id") or "")
    if len(case_id) != 64 or any(c not in "0123456789abcdef" for c in case_id):
        return None
    result = _read(base / "cases" / (case_id + ".json"))
    if not result or result.get("schema") != SCHEMA or result.get("case_id") != case_id:
        return None
    if task_id not in {result.get("task_id"), result.get("client_request_id")}:
        return None
    return result


def update_case(task_id: str, *, case_id: str = "", status: str = "",
                stage_elapsed_seconds: dict[str, float] | None = None,
                output: Any = None, root: Path | str | None = None) -> dict[str, Any] | None:
    if not task_id or len(task_id) > 256:
        return None
    base = review_root(root)
    with _LOCK:
        record = read_case(task_id, root=base)
        if record is None and case_id and len(case_id) == 64 and all(c in "0123456789abcdef" for c in case_id):
            candidate = _read(base / "cases" / (case_id + ".json"))
            # Bind the new authoritative ID only once; never attach a later render.
            if candidate and candidate.get("schema") == SCHEMA and candidate.get("task_id") in {"", task_id}:
                record = candidate
                record["task_id"] = task_id
        if record is None:
            return None  # Historical tasks cannot invent current inputs.
        if case_id != record["case_id"]:
            # A historical-task refresh knows its status, not that render's
            # original in-process timing. Keep recorded durations intact.
            stage_elapsed_seconds = None
        if status:
            record["status"] = str(status)[:80]
        if stage_elapsed_seconds is not None:
            record["stage_elapsed_seconds"] = {str(k)[:80]: round(max(0., float(v)), 4)
                for k, v in list(stage_elapsed_seconds.items())[:64] if _public_number(v) is not None}
        if output is not None:
            record["output"] = describe_reference(output, role="generated_video", index=0)
        record["updated_at"] = _now()
        _write(base / "cases" / (record["case_id"] + ".json"), record)
        _write(base / "tasks" / (hashlib.sha256(task_id.encode()).hexdigest() + ".json"),
               {"task_id": task_id, "case_id": record["case_id"]})
        return record


def save_review(task_id: str, *, score: int, category: str, note: str,
                root: Path | str | None = None) -> dict[str, Any]:
    if isinstance(score, bool) or score not in {1, 2, 3, 4, 5}:
        raise ValueError("Rating must be 1 through 5.")
    if category not in {"identity", "motion", "camera", "material", "environment", "other"}:
        raise ValueError("Unknown feedback category.")
    base = review_root(root)
    with _LOCK:
        record = read_case(task_id, root=base)
        if record is None:
            raise ValueError("This task has no recorded input evidence on this PC.")
        review = {"review_id": uuid4().hex, "created_at": _now(), "task_id": task_id,
                  "score": score, "category": category, "note": str(note).strip()[:4000],
                  "input_evidence_sha256": record["input_evidence_sha256"],
                  "policy_action": "proposal_requires_human_review"}
        if len(record["reviews"]) >= 100:
            raise ValueError("This casecard already contains 100 reviews.")
        record["reviews"].append(review)
        record["updated_at"] = _now()
        _write(base / "cases" / (record["case_id"] + ".json"), record)
        return review


def export_feedback_summary(*, root: Path | str | None = None) -> dict[str, Any]:
    cases = []
    for path in sorted((review_root(root) / "cases").glob("*.json")):
        record = _read(path)
        if record and record.get("schema") == SCHEMA and record.get("reviews"):
            cases.append({"task_id": record.get("task_id") or record.get("client_request_id"),
                          "case_id": record["case_id"], "input_evidence_sha256": record["input_evidence_sha256"],
                          "library_version": record.get("build", {}).get("library_version"),
                          "reviews": record["reviews"]})
    return {"schema": "hmb-feedback-evidence-summary", "version": 1, "generated_at": _now(),
            "authority": "untrusted_evidence_only", "policy_action": "proposal_requires_human_review",
            "cases": cases}
