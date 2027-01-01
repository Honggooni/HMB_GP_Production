from __future__ import annotations

from _hmb_deletion_guard import hmb_binding_mutation

"""Same-flow Shot routing for the HMB production nodes.

The public UI presents this as a cable-free Shot selector.  The retained-mode
engine still needs real data edges so upstream execution, save/load, and
invalidation remain deterministic.  This module discovers only nodes in the
caller's parent flow and creates those dependency edges behind hidden media
parameters. The exact Agent.output -> Seedance.prompt edge stays public so the
host owns normal connected-port state; its visual cable is hidden by the
Seedance widget. Media and prompt payloads never enter a process-global
registry.
"""

from dataclasses import dataclass, replace
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
import asyncio
import logging
import json
import copy
import re
import threading
from typing import Any, Iterable, Iterator, Mapping
import weakref
from uuid import UUID


SUBSCRIPTION_SCHEMA = "hmb-shot-channel-subscription"
SUBSCRIPTION_VERSION = 1
SHOT_ROUTING_PROTOCOL_VERSION = "2026-08-20.shot-routing.v1"
MAX_SHOTS = 5
_HMB_SOURCE_PREPARE_TIMEOUT_SECONDS = 30.0
_HMB_SOURCE_PREPARE_RETRY_SECONDS = 0.1
_HMB_SOURCE_FAILURE_MESSAGES = {
    "SOURCE_ANALYSIS_REFRESH_FAILED": "이 샷의 분석 결과를 적용하지 못했습니다. 분석 노드의 원본과 실행 상태를 확인하세요.",
    "SOURCE_PREPARATION_TIMEOUT": "소스 준비 확인 시간이 초과되었습니다. 이미지·영상·사운드 소스의 준비 상태를 확인한 뒤 다시 실행하세요.",
    "SOURCE_MEDIA_UNAVAILABLE": "선택한 이미지·영상·사운드 소스를 읽을 수 없습니다. 해당 PC의 파일 경로와 접근 권한을 확인하세요.",
    "SOURCE_SHOT_IDENTITY_MISMATCH": "샷 또는 소스 식별자가 변경되었습니다. 현재 샷과 원본 연결을 확인하세요.",
    "SOURCE_PROMPT_OWNER_UNAVAILABLE": "원래 연결된 Prompt 또는 소스 노드를 확인할 수 없습니다. 현재 연결을 확인하세요.",
    "SOURCE_CONNECTION_UNAVAILABLE": "현재 샷의 연결 확인을 완료하지 못했습니다. 연결 상태를 확인하세요.",
    "SOURCE_VALIDATION_FAILED": "샷 입력 검증을 완료하지 못했습니다. 소스와 샷 설정을 확인하세요.",
}


class _HMBSourcePreparationError(RuntimeError):
    """A bounded source-stage error, with no paths or payloads in its message."""

    def __init__(self, code):
        self.code = code if code in _HMB_SOURCE_FAILURE_MESSAGES else "SOURCE_VALIDATION_FAILED"
        super().__init__(f"[HMB SOURCE CHECK FAILED] Reason: {self.code}. {_HMB_SOURCE_FAILURE_MESSAGES[self.code]}")


def _hmb_source_is_preparing(exc):
    return isinstance(exc, ValueError) and (
        getattr(exc, "hmb_image_asset_selection_preparing", False) is True
        or getattr(exc, "hmb_picker_media_preparing", False) is True
        or getattr(exc, "hmb_sound_preparing", False) is True
    )




class ShotImageUnavailable(ValueError):
    """The exact Shot exists, but some of its selected image files do not."""

    def __init__(self, source_paths: Mapping[str, str], *, dashboard_selection: dict | None = None):
        self.source_paths = dict(source_paths)
        # Optional metadata from the exact same read, exclusively for the
        # Prompt dashboard. This exception never supplies an execution snapshot.
        self.dashboard_selection = dashboard_selection
        super().__init__("ImageAsset exact Shot selected image media is unavailable: " + ", ".join(source_paths))

# Management data lives beside the native, fixed-shape Shot identity.  It must
# never enter Agent prompts/rules, media identity rows, or CGT status writes.
SHOT_HIERARCHY_SCHEMA = "hmb-shot-hierarchy"
SHOT_HIERARCHY_REQUEST_SCHEMA = "hmb-shot-hierarchy-edit"


def _hierarchy_uuid(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("샷 구성 ID가 올바르지 않습니다.")
    try:
        parsed = UUID(value)
    except (ValueError, AttributeError):
        raise ValueError("샷 구성 ID가 올바르지 않습니다.") from None
    if str(parsed) != value or parsed.version not in {1, 2, 3, 4, 5}:
        raise ValueError("샷 구성 ID가 올바르지 않습니다.")
    return value


def hierarchy_shot_name(value: Any) -> str:
    """Reject unsupported names; never silently shorten an authored token."""
    if (not isinstance(value, str) or not value or value != value.strip()
            or len(value.encode("utf-16-le")) // 2 > 128 or re.search(r"[\\/:?*\"<>|#\x00-\x1f\x7f]", value)
            or value in {".", ".."}
            or any(char.isspace() and char != " " for char in value)
            or "  " in value or re.search(r"https?://|data:|Bearer\s|(?:api[_-]?key|access[_-]?token)\s*[=:]", value, re.I)):
        raise ValueError("샷 이름은 공백·경로·제어문자 없이 1~128자로 입력하세요. 이름은 자동 축약하지 않습니다.")
    if re.search(r"\b(authorization|api[_ -]?key|access[_ -]?token|bearer|password|secret|session[_ -]?token)\b\s*[:=]?\s*\S+", value, re.I):
        raise ValueError("샷 이름에 인증정보 형식의 문구를 사용할 수 없습니다.")
    return value


def hierarchy_project_key(state: Mapping[str, Any]) -> str:
    # The catalog root is durable across scans; transient cache IDs are not.
    root = str(state.get("project_root") or "").replace("\\", "/").rstrip("/").lower()
    return root or str(state.get("project_uid") or "").strip()


def hierarchy_parse_name(value: Any) -> dict[str, str]:
    """Parse naming context only; this never establishes a CGT identity."""
    if not isinstance(value, str) or len(value) > 256:
        raise ValueError("샷 이름이 올바르지 않습니다.")
    match = re.fullmatch(r"(?:(e[0-9]{3,})/)?((e[0-9]{3,})(s[0-9]{3,})(c[0-9]{3,})__)", value)
    if match:
        context, canonical, episode, shot, split_cut = match.groups()
        if context and context != episode:
            raise ValueError("에피소드 접두 문맥과 샷 코드가 다릅니다.")
        return dict(source_name=value, canonical_name=hierarchy_shot_name(canonical),
                    context_episode=context or "", episode=episode, shot=shot, split_cut=split_cut)
    return dict(source_name=value, canonical_name=hierarchy_shot_name(value),
                context_episode="", episode="", shot="", split_cut="")


def picker_source_name(value: Any, *, typed: bool) -> str:
    """Resolve the representative Maya file name without changing the published label."""
    try:
        parsed = hierarchy_parse_name(value)
    except ValueError:
        return ""
    if parsed["episode"]:
        return parsed["canonical_name"]
    if typed:
        # Only typed names may omit the suffix or list the representative first.
        match = re.fullmatch(
            r"(e[0-9]{3,})(?:_?(s[0-9]{3,}c[0-9]{3,})|_(s[0-9]{3,}c[0-9]{3,})(?:-s[0-9]{3,}c[0-9]{3,}){1,4})(?:__)?",
            parsed["canonical_name"].lower(),
        )
        if match:
            return match[1] + (match[2] or match[3]) + "__"
    return ""


def _cgt_identity_id(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value):
        raise ValueError("CGT 원본 ID가 올바르지 않습니다.")
    return value


def normalize_shot_hierarchy(value: Any, *, for_edit: bool = False) -> dict[str, Any]:
    if value is None or value == {}:
        return {}
    fields = {"schema", "version", "binding_id", "revision", "project_identity", "channel_uuid", "cgt_account_id", "members"}
    version = value.get("version") if isinstance(value, dict) else None
    if version == 2:
        fields.add("cgt_scope")
    if (not isinstance(value, dict) or set(value) != fields
            or value.get("schema") != SHOT_HIERARCHY_SCHEMA or type(version) is not int or version not in {1, 2}
            or type(value.get("revision")) is not int or not 1 <= value["revision"] <= (1 << 53) - 1
            or (version == 1 and value.get("cgt_account_id") is not None)):
        raise ValueError("지원하지 않는 샷 구성입니다.")
    _hierarchy_uuid(value["binding_id"])
    _hierarchy_uuid(value["channel_uuid"])
    project = value["project_identity"]
    if not isinstance(project, str) or len(project) > 4096 or any(ord(c) < 32 for c in project):
        raise ValueError("샷 구성의 프로젝트가 올바르지 않습니다.")
    members = value["members"]
    if not isinstance(members, list) or len(members) > MAX_SHOTS:
        raise ValueError("대표와 하위를 합쳐 최대 5개 샷을 선택할 수 있습니다.")
    member_fields = {"member_id", "origin", "manual_uuid", "source_name", "canonical_name", "gp_shot_uuid", "parent_id", "selection_order", "cgt_task_id", "artist", "status"}
    scope = value.get("cgt_scope")
    cgt_members = [item for item in members if isinstance(item, dict) and item.get("origin") == "cgt"]
    # A local, manually authored Shot is useful before a catalog project has
    # been selected.  Its channel UUID remains the owner.  An authenticated CGT
    # selection always requires its real project and account scope.
    if cgt_members and not project:
        raise ValueError("CGT 샷을 연결하려면 라이브러리 프로젝트를 먼저 선택하세요.")
    if version == 2:
        member_fields.add("cgt_identity")
        if cgt_members:
            scope_fields = {"origin", "project_id", "project_db", "module", "module_type", "pipeline_id", "account_id"}
            if (not isinstance(scope, dict) or set(scope) != scope_fields
                    or scope["module"] != "shot" or scope["module_type"] != "task"
                    or not isinstance(scope["origin"], str)
                    or not re.fullmatch(r"https://[a-zA-Z0-9.\[\]:-]+", scope["origin"])
                    or not isinstance(scope["project_db"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", scope["project_db"])
                    or _cgt_identity_id(scope["account_id"]) != value["cgt_account_id"]):
                raise ValueError("CGT 계정·프로젝트·공정 범위가 올바르지 않습니다.")
            for key in ("project_id", "pipeline_id"):
                _cgt_identity_id(scope[key])
        elif scope is not None or value["cgt_account_id"] is not None:
            raise ValueError("CGT 항목이 없는 구성에 다른 계정 범위를 남길 수 없습니다.")
    identities: set[str] = set()
    slots: set[str] = set()
    names: set[str] = set()
    episodes: set[str] = set()
    for index, item in enumerate(members, 1):
        if (not isinstance(item, dict) or set(item) != member_fields or item.get("origin") not in ({"manual", "cgt"} if version == 2 else {"manual"})
                or type(item.get("selection_order")) is not int or item["selection_order"] != index):
            raise ValueError("샷 구성 항목이 올바르지 않습니다.")
        manual = _hierarchy_uuid(item["manual_uuid"])
        slot = _hierarchy_uuid(item["gp_shot_uuid"])
        if item["origin"] == "manual":
            if (item["member_id"] != "manual:" + manual or any(item.get(key) is not None for key in ("cgt_task_id", "artist", "status", "cgt_identity"))):
                raise ValueError("수동 항목은 CGT 계정·상태를 가질 수 없습니다.")
        else:
            identity = item["cgt_identity"]
            if (not isinstance(identity, dict) or set(identity) != {"entity_id", "task_id", "pipeline_id"}
                    or _cgt_identity_id(item["cgt_task_id"]) != identity["task_id"]
                    or _cgt_identity_id(identity["pipeline_id"]) != scope["pipeline_id"]
                    or item["member_id"] != "cgt:" + item["cgt_task_id"].lower()
                    or any(not isinstance(item[key], str) or len(item[key]) > 256 or any(ord(c) < 32 for c in item[key]) for key in ("artist", "status"))):
                raise ValueError("CGT 원본 작업 범위가 일치하지 않습니다.")
            _cgt_identity_id(identity["entity_id"])
        if item["member_id"] in identities or slot in slots:
            raise ValueError("같은 컷 또는 같은 샷 슬롯을 두 번 선택할 수 없습니다.")
        name = hierarchy_shot_name(item["canonical_name"])
        parsed_name = hierarchy_parse_name(item["source_name"])
        if parsed_name["episode"]:
            episodes.add(parsed_name["episode"])
        if parsed_name["canonical_name"] != name:
            raise ValueError("입력한 정식 샷 이름과 실행명이 다릅니다.")
        if name in names:
            raise ValueError("동일한 수동 샷 이름이 있습니다. 서로 다른 이름을 입력하세요.")
        identities.add(item["member_id"]); slots.add(slot); names.add(name)
    if len(episodes) > 1:
        raise ValueError("서로 다른 에피소드의 샷을 같은 구성에 연결할 수 없습니다.")
    by_id = {row["member_id"]: row for row in members}
    for item in members:
        parent = item["parent_id"]
        if parent is not None and (not isinstance(parent, str) or parent not in by_id):
            raise ValueError("선택한 대표 샷이 현재 구성에 없습니다.")
        if for_edit and parent is not None and by_id[parent]["parent_id"] is not None:
            raise ValueError("하위 샷은 대표로 선택할 수 없습니다. 독립 대표 샷을 선택하세요.")
    # Saved workflows and immutable receipts can predate the one-level rule.
    # Preserve their names and relationships until the user confirms an edit.
    for item in members:
        seen = {item["member_id"]}
        parent = item["parent_id"]
        while parent is not None:
            if parent in seen:
                raise ValueError("자기 자신이나 자신의 하위 샷을 대표로 지정할 수 없습니다.")
            seen.add(parent)
            parent = by_id[parent]["parent_id"]
    normalized = copy.deepcopy(value)
    hierarchy_derived_names(normalized)
    return normalized


def hierarchy_group_name(group: list[Mapping[str, Any]]) -> str:
    """Use the same cut order and canonical naming for the CGT preview and merged audio."""
    parts = [hierarchy_parse_name(item["source_name"]) for item in group]
    if len(group) > 1 and all(item["episode"] and item["episode"] == parts[0]["episode"] for item in parts):
        name = parts[0]["episode"] + "_" + "-".join(item["shot"] + item["split_cut"] for item in parts) + "__"
    else:
        name = "+".join(item["canonical_name"] for item in group)
    return hierarchy_shot_name(name)


def hierarchy_derived_names(binding: Mapping[str, Any]) -> dict[str, str]:
    rows = binding.get("members", [])
    result: dict[str, str] = {}
    for row in rows:
        group = [row] + [child for child in rows if child["parent_id"] == row["member_id"]]
        result[row["gp_shot_uuid"]] = hierarchy_group_name(group)
    return result


def validate_shot_hierarchy_routing(binding: Any, routing: Mapping[str, Any]) -> dict[str, Any]:
    binding = normalize_shot_hierarchy(binding)
    if not binding:
        return {}
    rows = {row["shot_uuid"]: row for row in routing.get("shots", [])}
    if binding["channel_uuid"] != routing.get("channel_uuid"):
        raise ValueError("다른 라이브러리의 샷 구성을 적용할 수 없습니다.")
    for slot, name in hierarchy_derived_names(binding).items():
        if slot not in rows or rows[slot].get("name") != name:
            raise ValueError("묶음에 연결된 샷은 ± Shot에서 수정·해제하세요.")
    return binding


def shot_hierarchy_edit_structure(state: Mapping[str, Any]) -> dict[str, Any]:
    """Optimistic edit base: authored structure, not a media/status cursor."""
    routing = state.get("shot_routing") or {}
    binding = validate_shot_hierarchy_routing(state.get("shot_hierarchy"), routing)
    binding.pop("revision", None)
    for member in binding.get("members", []):
        member.pop("status", None)
    return {"project_identity": hierarchy_project_key(state),
            "channel_uuid": routing.get("channel_uuid"),
            "publisher_instance_uuid": routing.get("publisher_instance_uuid"),
            "shots": [{key: row.get(key) for key in ("shot_uuid", "number", "name", "name_is_custom")}
                      for row in routing.get("shots", [])], "binding": binding}


def rebase_shot_hierarchy_edit(state: Mapping[str, Any], request: Any) -> dict[str, Any]:
    """Permit incidental refresh only when the complete edit base still matches.

    Legacy commands retain strict generation checks. Never overwrite a changed
    name, slot, group, project, publisher, account or source identity.
    """
    fields = {"schema", "version", "expected_generation", "expected_binding_revision", "removed_member_ids", "binding"}
    optional = "expected_structure"
    if isinstance(request, dict) and request.get("version") == 2:
        fields.update({"expected_structure", "removed_shot_uuids", "removed_shot_revisions"})
        optional = "ordered_shot_uuids"
    if (not isinstance(request, dict) or set(request) not in (fields, fields | {optional})
            or request.get("schema") != SHOT_HIERARCHY_REQUEST_SCHEMA
            or type(request.get("version")) is not int or request["version"] not in (1, 2)):
        raise ValueError("샷 구성 요청이 올바르지 않습니다.")
    if "expected_structure" not in request:
        return request
    if (type(request.get("expected_generation")) is not int
            or type(request.get("expected_binding_revision")) is not int
            or request["expected_generation"] < 0 or request["expected_binding_revision"] < 0
            or request["expected_structure"] != shot_hierarchy_edit_structure(state)):
        raise ValueError("샷 구성이 변경되었습니다. 현재 구성을 확인한 뒤 다시 선택하세요.")
    command = copy.deepcopy(request)
    binding = normalize_shot_hierarchy(command["binding"], for_edit=True)
    if binding.get("revision") != request["expected_binding_revision"] + 1:
        raise ValueError("샷 구성 요청의 수정 번호가 올바르지 않습니다.")
    prior = state.get("shot_hierarchy") or {}
    current_status = {row["member_id"]: row.get("status") for row in prior.get("members", [])}
    for row in binding.get("members", []):
        if row.get("origin") == "cgt" and row["member_id"] in current_status:
            row["status"] = current_status[row["member_id"]]
    command["expected_generation"] = state["shot_routing"]["generation"]
    command["expected_binding_revision"] = prior.get("revision", 0)
    binding["revision"] = command["expected_binding_revision"] + 1
    command["binding"] = binding
    return command


def _redistribute_shots(result, request, old_members, binding):
    """Retire only explicitly confirmed owners. Never infer deletion from absence."""
    routing = result["shot_routing"]
    original = routing["shots"]
    available = {shot["shot_uuid"]: shot for shot in original}
    removed = request["removed_shot_uuids"]
    revisions = request["removed_shot_revisions"]
    if (not isinstance(removed, list) or not all(isinstance(uid, str) for uid in removed)
            or len(set(removed)) != len(removed) or not isinstance(revisions, dict)
            or set(removed) != set(revisions) or not set(removed) <= available.keys()
            or any(type(revisions[uid]) is not int or revisions[uid] != available[uid].get("revision", 0)
                   for uid in removed)):
        raise ValueError("삭제할 샷이 변경되었습니다. 샷 구성을 다시 확인하세요.")
    deleted = set(removed)
    slots = {m["gp_shot_uuid"] for m in binding["members"]}
    detached = {old_members[key]["gp_shot_uuid"] for key in request["removed_member_ids"]}
    if not detached <= deleted or slots & deleted:
        raise ValueError("선택 해제한 샷과 삭제할 샷이 다릅니다.")
    rows = [shot for shot in original if shot["shot_uuid"] not in deleted]
    if not rows and not slots:
        raise ValueError("마지막 샷은 선택 해제할 수 없습니다.")
    active = routing.get("active_shot_uuid")
    if active in deleted:
        index = original.index(available[active])
        following = next((s for s in original[index + 1:] if s["shot_uuid"] not in deleted), None)
        routing["active_shot_uuid"] = ((following or rows[-1])["shot_uuid"] if rows
                                       else binding["members"][0]["gp_shot_uuid"])
    routing["shots"] = rows
    # Shared selections and Image Bash instances have independent owners.
    orphaned = {uid for key in deleted for uid in available[key].get("selected_source_uids", [])}
    orphaned.difference_update(uid for row in rows for uid in row.get("selected_source_uids", []))
    orphaned.difference_update(item["source_uid"] for item in (result.get("image_bash_workspace") or {}).get("instances", []))
    if orphaned:
        assets = result.get("assets", [])
        for asset in assets:
            if asset.get("source_uid") in orphaned:
                asset.update(selected=False, selection_order=0)
        selected = sorted((a for a in assets if a.get("selected")), key=lambda a: a.get("selection_order") or float("inf"))
        for order, asset in enumerate(selected, 1):
            asset["selection_order"] = order
        if isinstance(result.get("status"), dict):
            result["status"]["selected_count"] = len(selected)


def apply_shot_hierarchy_edit(state: Mapping[str, Any], request: Any) -> dict[str, Any]:
    """Legacy edits detach. A confirmed manager edit also compacts execution slots."""
    request = rebase_shot_hierarchy_edit(state, request)
    routing = state.get("shot_routing") or {}
    prior = validate_shot_hierarchy_routing(state.get("shot_hierarchy"), routing)
    if (type(request.get("expected_generation")) is not int or request["expected_generation"] != routing.get("generation")
            or type(request.get("expected_binding_revision")) is not int
            or request["expected_binding_revision"] != prior.get("revision", 0)):
        raise ValueError("샷이 변경되었습니다. 창을 닫고 다시 열어 주세요.")
    binding = normalize_shot_hierarchy(request["binding"], for_edit=True)
    if (not binding or binding["channel_uuid"] != routing.get("channel_uuid")
            or binding["project_identity"] != hierarchy_project_key(state)
            or binding["revision"] != prior.get("revision", 0) + 1
            or (prior and binding["binding_id"] != prior["binding_id"])):
        raise ValueError("현재 프로젝트·샷 구성의 소유권이 변경되었습니다.")
    old_members = {row["member_id"]: row for row in prior.get("members", [])}
    new_members = {row["member_id"]: row for row in binding["members"]}
    removed = request["removed_member_ids"]
    if (not isinstance(removed, list) or any(not isinstance(key, str) for key in removed)
            or len(set(removed)) != len(removed) or set(removed) != set(old_members) - set(new_members)):
        raise ValueError("연결 해제 목록이 일치하지 않아 샷을 변경하지 않았습니다. 구성을 다시 확인하세요.")
    if prior and prior["project_identity"] != binding["project_identity"] and set(old_members) & set(new_members):
        raise ValueError("이전 프로젝트의 연결을 먼저 모두 해제하세요. 수동 ID는 다른 프로젝트로 옮기지 않습니다.")
    for key, old in old_members.items():
        if key in new_members and old["gp_shot_uuid"] != new_members[key]["gp_shot_uuid"]:
            raise ValueError("기존 컷의 독립 샷 슬롯은 변경할 수 없습니다.")
        if key in new_members and old.get("origin") == "cgt":
            if (prior.get("cgt_scope") != binding.get("cgt_scope")
                    or old.get("cgt_identity") != new_members[key].get("cgt_identity")):
                raise ValueError("기존 CGT 작업의 계정·프로젝트·원본 ID는 변경할 수 없습니다. 먼저 명시적으로 해제하세요.")
            if any(old.get(field) != new_members[key].get(field)
                   for field in ("source_name", "canonical_name")):
                raise ValueError("CGT에서 선택한 샷 이름은 직접 수정할 수 없습니다. 기존 이름을 유지하세요.")
    result = copy.deepcopy(dict(state))
    redistribute = request["version"] == 2
    if redistribute:
        _redistribute_shots(result, request, old_members, binding)
    rows = result["shot_routing"]["shots"]
    by_slot = {row["shot_uuid"]: row for row in rows}
    positions = {}
    if "ordered_shot_uuids" in request:
        # Include unbound legacy slots and newly allocated members. Neither a
        # missing UUID nor a duplicate may implicitly remove an existing owner.
        ordered = request["ordered_shot_uuids"]
        expected = by_slot.keys() | {row["gp_shot_uuid"] for row in binding["members"]}
        if (not isinstance(ordered, list) or len(ordered) != len(expected)
                or not all(isinstance(uid, str) for uid in ordered) or set(ordered) != expected):
            raise ValueError("샷 순서는 변경 후 모든 샷을 한 번씩 포함해야 합니다.")
        positions = {uid: number for number, uid in enumerate(ordered, 1)}
        binding["members"].sort(key=lambda row: positions[row["gp_shot_uuid"]])
        for index, member in enumerate(binding["members"], 1):
            member["selection_order"] = index
        if not rows:
            result["shot_routing"]["active_shot_uuid"] = ordered[0]
    # Old v1 clients still retain any unlinked rows with their canonical names.
    names = {row["gp_shot_uuid"]: row["canonical_name"] for row in prior.get("members", [])}
    names.update(hierarchy_derived_names(binding))
    additions = [row for row in binding["members"] if row["gp_shot_uuid"] not in by_slot]
    if len(rows) + len(additions) > MAX_SHOTS:
        raise ValueError("기존 샷을 포함해 최대 5개입니다. 기존 샷 슬롯을 명시적으로 선택하세요.")
    for item in additions:
        row = {"shot_uuid": item["gp_shot_uuid"], "number": positions.get(item["gp_shot_uuid"], len(rows) + 1),
               "name": names[item["gp_shot_uuid"]], "name_is_custom": True, "revision": 0,
               "selected_source_uids": [], "media_count": 0, "metadata_sha256": "", "media_sha256": ""}
        rows.append(row); by_slot[row["shot_uuid"]] = row
    if positions:
        rows[:] = [by_slot[uid] for uid in request["ordered_shot_uuids"]]
    for number, row in enumerate(rows, 1):
        slot = row["shot_uuid"]
        moved = redistribute and row.get("number") != number
        renamed = slot in names and (row["name"] != names[slot] or not row.get("name_is_custom"))
        if moved:
            row.update(number=number, media_count=0, metadata_sha256="", media_sha256="")
            if not row.get("name_is_custom"):
                row["name"] = f"Shot {number}"
        if renamed:
            row.update(name=names[slot], name_is_custom=True)
        if moved or renamed:
            row["revision"] = int(row.get("revision", 0)) + 1
    # The hierarchy alone omits unbound legacy rows, which may also move.
    same = (prior and all(binding.get(key) == prior.get(key) for key in binding if key != "revision")
            and [row["shot_uuid"] for row in rows] == [row["shot_uuid"] for row in routing["shots"]])
    if same:
        return copy.deepcopy(dict(state))
    result["shot_routing"]["generation"] += 1
    result["shot_hierarchy"] = binding
    result.pop("shot_hierarchy_request", None)
    validate_shot_hierarchy_routing(binding, result["shot_routing"])
    return result


def capture_shot_hierarchy(node: Any, channel_uuid: str, shot_uuid: str) -> dict[str, Any]:
    """Snapshot one exact same-flow publisher; never consult a global catalog."""
    if _seedance_execution_mode(node) in {"only", "waiting"}:
        return {}
    flow, nodes = _same_flow_nodes(node)
    publishers = [candidate for candidate in nodes if (sub := _subscription_for(candidate)) is not None
                  and sub.kind == KIND_IMAGE_ASSET and sub.enabled and sub.channel_uuid == channel_uuid]
    if not flow or len(publishers) != 1:
        return {}
    getter = getattr(publishers[0], "_hmb_shot_hierarchy_snapshot", None)
    return copy.deepcopy(getter(channel_uuid, shot_uuid)) if callable(getter) else {}

KIND_IMAGE_ASSET = "image_asset"
KIND_VIDEO_PICKER = "video_picker"
KIND_SOUND = "sound"
KIND_PROMPT = "prompt"
KIND_AGENT = "agent"
KIND_SEEDANCE = "seedance"
KIND_FINISH_LOOK = "finish_look"
KIND_COLOR_LUT = "color_lut"
KNOWN_KINDS = frozenset(
    {
        KIND_IMAGE_ASSET,
        KIND_VIDEO_PICKER,
        KIND_PROMPT,
        KIND_AGENT,
        KIND_SEEDANCE,
        KIND_FINISH_LOOK,
        KIND_COLOR_LUT,
        KIND_SOUND,
    }
)
SINGLETON_KINDS = frozenset({KIND_IMAGE_ASSET, KIND_VIDEO_PICKER, KIND_SOUND})

_LOGGER = logging.getLogger("griptape_nodes")
_ROUTING_LOCK = threading.RLock()
_CONNECTION_MUTATION_LOCK = threading.Lock()
_ROUTING_FLOW_GATES: dict[str, "_RoutingFlowGate"] = {}
_ROUTING_PASS_LOCAL = threading.local()
_POST_REGISTRATION_MAX_ATTEMPTS = 6
_POST_REGISTRATION_RETRY_DELAYS_SECONDS = (0.025, 0.100, 0.250, 0.500, 1.000)


@dataclass(frozen=True)
class ShotSubscription:
    node: Any
    node_name: str
    kind: str
    enabled: bool
    channel_uuid: str
    shot_uuid: str
    shot_number: int
    shot_name: str


@dataclass(frozen=True)
class ShotEdge:
    source: Any
    source_parameter: str
    target: Any
    target_parameter: str


@dataclass(frozen=True)
class _CachedIncomingConnection:
    """Minimal retained-edge view created during one routing transaction."""

    source_node_name: str
    source_parameter_name: str
    target_node_name: str
    target_parameter_name: str


@dataclass(frozen=True)
class _PendingReconcile:
    generation: int
    phase: str
    fingerprint: tuple[str, bool, str, str] | None
    owner_token: str = ""


class _RoutingFlowGate:
    """One short-lived same-flow serialization gate.

    Different flows own different locks and therefore remain independent. A
    nested call from the thread already reconciling this flow is rejected, but
    another thread waits for the active pass and then performs a fresh pass so
    its newer state change cannot be lost.
    """

    __slots__ = ("lock", "owner_thread_id", "participants")

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.owner_thread_id: int | None = None
        self.participants = 0


_POST_REGISTRATION_PENDING: weakref.WeakKeyDictionary[Any, _PendingReconcile] = (
    weakref.WeakKeyDictionary()
)
_POST_RECONCILE_GENERATIONS: weakref.WeakKeyDictionary[Any, int] = (
    weakref.WeakKeyDictionary()
)
_AUTHORITATIVE_FINGERPRINTS: weakref.WeakKeyDictionary[
    Any, tuple[str, bool, str, str]
] = weakref.WeakKeyDictionary()
_SINGLETON_ADMISSIONS: weakref.WeakKeyDictionary[Any, tuple[str, str]] = (
    weakref.WeakKeyDictionary()
)
_SINGLETON_REGISTRATION_ORDERS: weakref.WeakKeyDictionary[Any, int] = (
    weakref.WeakKeyDictionary()
)
_SINGLETON_RESET_HANDOFFS: weakref.WeakKeyDictionary[
    Any, weakref.ReferenceType[Any]
] = weakref.WeakKeyDictionary()
_SINGLETON_REGISTRATION_GENERATION = 0


@contextmanager
def _claim_routing_flow(flow_name: str) -> Iterator[bool]:
    """Serialize only this flow while keeping the global registry lock short.

    The old reconciler held ``_ROUTING_LOCK`` while it called node callbacks and
    mutated retained-mode edges.  A slow callback in one canvas consequently
    stalled routing in every other canvas, and a callback waiting on another
    flow could form a cross-flow lock cycle. The process-wide lock now protects
    only the flow-gate registry. Same-thread nested re-entry remains fail-fast;
    a concurrent caller for the same flow waits and then runs its own fresh pass
    instead of silently dropping the newer state change.
    """

    thread_id = threading.get_ident()
    nested_reentry = False
    with _ROUTING_LOCK:
        gate = _ROUTING_FLOW_GATES.get(flow_name)
        if gate is None:
            gate = _RoutingFlowGate()
            _ROUTING_FLOW_GATES[flow_name] = gate
        if gate.owner_thread_id == thread_id:
            nested_reentry = True
        else:
            gate.participants += 1

    if nested_reentry:
        yield False
        return

    gate.lock.acquire()
    with _ROUTING_LOCK:
        gate.owner_thread_id = thread_id
    try:
        yield True
    finally:
        with _ROUTING_LOCK:
            gate.owner_thread_id = None
            gate.participants -= 1
        gate.lock.release()
        with _ROUTING_LOCK:
            if (
                gate.participants == 0
                and _ROUTING_FLOW_GATES.get(flow_name) is gate
            ):
                _ROUTING_FLOW_GATES.pop(flow_name, None)


class _ReconcileResult(dict[str, Any]):
    """Publicly dict-compatible result with private scheduler coverage."""

    __slots__ = ("_covered_node_ids", "_catalog_delivered")

    def __init__(self, *args: Any, covered_node_ids: Iterable[int] = (), catalog_delivered=False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._covered_node_ids = frozenset(covered_node_ids)
        self._catalog_delivered = catalog_delivered


def _accepted_redistribution(recipient: ShotSubscription, snapshot: dict[str, Any]) -> bool:
    """A callback can decline an older generation without raising."""
    target = recipient.node
    if recipient.kind == KIND_PROMPT:
        # Prompt stores a filtered choice list and the full publisher watermark.
        asset = target._hmb_prompt_selector_state().get("image_asset") or {}
        stamp = asset.get("shot_catalog_routing") or {}
        return all(stamp.get(key) == snapshot[key] for key in (
            "publisher_instance_uuid", "channel_uuid", "generation", "metadata_sha256"))
    if recipient.kind == KIND_SOUND:
        return target._state_sound.get("shot_catalog") == snapshot
    if recipient.kind == KIND_COLOR_LUT:
        return target._hmb_color_lut_state.get("shot_catalog") == snapshot
    return getattr(target, "_hmb_shot_catalog_snapshot", None) == snapshot


def _clean(value: Any, limit: int = 512) -> str:
    return " ".join(str(value or "").replace("\x00", " ").split())[:limit]


def _bounded_int(value: Any, minimum: int, maximum: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return max(minimum, min(maximum, number))


def _seedance_execution_mode(node: Any) -> str:
    """Keep unbound generators eligible for their first real Shot binding."""
    getter = getattr(node, "_hmb_seedance_routing_mode", None)
    if not callable(getter):
        getter = getattr(node, "_hmb_seedance_execution_mode", None)
    if not callable(getter):
        return ""
    try:
        mode = getter()
    except Exception:
        return "waiting"
    return mode if isinstance(mode, str) and mode in {"auto", "only", "shot", "waiting"} else "waiting"


def _seedance_requested_identity(node: Any) -> dict[str, Any]:
    getter = getattr(node, "_hmb_seedance_requested_shot_identity", None)
    try:
        identity = getter() if callable(getter) else None
    except Exception:
        identity = None
    return identity if isinstance(identity, dict) else {}


def _seedance_catalog_allowed(node: Any, snapshot: Any) -> bool:
    """Waiting may restore its exact UUID, never a replacement publisher/Shot.

    Only still receives choice metadata. Its node-owned callback is responsible
    for keeping those choices separate from the user's execution intent.
    """
    mode = _seedance_execution_mode(node)
    if mode not in {"shot", "waiting"}:
        return True
    requested = _seedance_requested_identity(node)
    channel = _clean(requested.get("channel_uuid"), 128)
    shot = _clean(requested.get("shot_uuid"), 128)
    if (not channel or not shot or not isinstance(snapshot, dict)
            or _clean(snapshot.get("channel_uuid"), 128) != channel):
        return False
    # A selected Shot must see a same-channel deletion so its node can enter
    # waiting. Once waiting, only the exact requested Shot can restore it.
    shots = snapshot.get("shots")
    return mode == "shot" or isinstance(shots, list) and any(
        isinstance(row, dict) and _clean(row.get("shot_uuid"), 128) == shot
        for row in shots
    )


def _subscription_for(node: Any) -> ShotSubscription | None:
    # The host calls ``after_node_deleted`` before removing the object from its
    # retained-mode flow.  Excluding that exact object here prevents one final
    # reconcile from treating a deleted Prompt as a live Shot claimant.
    if bool(getattr(node, "_hmb_node_deleted", False)):
        return None
    getter = getattr(node, "_hmb_shot_channel_subscription", None)
    if not callable(getter):
        return None
    try:
        raw = getter()
    except Exception:
        return None
    normalized = _normalize_subscription(node, raw)
    if normalized is not None and normalized.kind == KIND_SEEDANCE:
        mode = _seedance_execution_mode(node)
        if mode == "only":
            # Serialized quartet/callback order is never authority to undo an
            # explicit Only choice or to schedule a managed upstream Agent.
            normalized = replace(normalized, enabled=False, channel_uuid="", shot_uuid="")
        elif mode == "waiting":
            requested = _seedance_requested_identity(node)
            normalized = replace(
                normalized, enabled=False,
                channel_uuid=_clean(requested.get("channel_uuid"), 128),
                shot_uuid=_clean(requested.get("shot_uuid"), 128),
            )
    if (normalized is not None
            and normalized.kind in {KIND_PROMPT, KIND_AGENT, KIND_FINISH_LOOK}
            and _is_shot_manager(node)):
        rows = _manager_shot_subscriptions(node, normalized.kind)
        if rows:
            # Prompt can receive an added row before the routing pass. A lower
            # UUID must not displace a still-valid manager and block hydration.
            # Exact targets continue to resolve their own declared row below.
            try:
                with _ROUTING_LOCK:
                    previous = _AUTHORITATIVE_FINGERPRINTS.get(node)
            except TypeError:  # A non-weak-referenceable adapter cannot own a stored fingerprint.
                previous = None
            for row in rows:
                if previous == (row.kind, row.enabled, row.channel_uuid, row.shot_uuid):
                    return row
            return min(rows, key=lambda item: item.shot_uuid)
    return normalized


def _normalize_subscription(node: Any, raw: Any) -> ShotSubscription | None:
    """Validate a declared subscription without changing the node's selection."""
    if not isinstance(raw, dict):
        return None
    if set(raw) != {
        "schema",
        "version",
        "participant_kind",
        "enabled",
        "channel_uuid",
        "shot_uuid",
        "shot_number",
        "shot_name",
    }:
        return None
    if raw.get("schema") != SUBSCRIPTION_SCHEMA or raw.get("version") != SUBSCRIPTION_VERSION:
        return None
    kind = _clean(raw.get("participant_kind"), 32).casefold()
    if kind not in KNOWN_KINDS:
        return None
    node_name = _clean(getattr(node, "name", ""), 512)
    if not node_name:
        return None
    channel_uuid = _clean(raw.get("channel_uuid"), 128)
    shot_uuid = _clean(raw.get("shot_uuid"), 128)
    enabled = bool(raw.get("enabled")) and bool(channel_uuid)
    if kind not in {KIND_IMAGE_ASSET, KIND_VIDEO_PICKER, KIND_SOUND}:
        enabled = enabled and bool(shot_uuid)
    return ShotSubscription(
        node=node,
        node_name=node_name,
        kind=kind,
        enabled=enabled,
        channel_uuid=channel_uuid,
        shot_uuid=shot_uuid,
        shot_number=_bounded_int(raw.get("shot_number"), 1, MAX_SHOTS, 1),
        shot_name=_clean(raw.get("shot_name"), 128) or "Shot 1",
    )


def _is_shot_manager(node: Any) -> bool:
    """Only the explicit local opt-in enables multi-Shot ownership."""
    getter = getattr(node, "_hmb_shot_manager_enabled", None)
    try:
        return callable(getter) and getter() is True
    except Exception:
        return False


def _manager_shot_subscriptions(node: Any, kind: str) -> tuple[ShotSubscription, ...]:
    if kind not in {KIND_PROMPT, KIND_AGENT, KIND_FINISH_LOOK} or not _is_shot_manager(node):
        return ()
    if bool(getattr(node, "_hmb_node_deleted", False)):
        return ()
    method = {KIND_PROMPT: "_hmb_prompt_shot_subscriptions",
              KIND_AGENT: "_hmb_agent_shot_subscriptions",
              KIND_FINISH_LOOK: "_hmb_finish_look_shot_subscriptions"}[kind]
    getter = getattr(node, method, None)
    if not callable(getter) and kind == KIND_FINISH_LOOK:
        getter = getattr(node, "_hmb_shot_manager_subscriptions", None)
    try:
        raw = getter() if callable(getter) else None
    except Exception:
        return ()
    if not isinstance(raw, (list, tuple)) or not 1 <= len(raw) <= MAX_SHOTS:
        return ()
    result: list[ShotSubscription] = []
    identities: set[tuple[str, str]] = set()
    channels: set[str] = set()
    numbers: set[int] = set()
    for row in raw:
        subscription = _normalize_subscription(node, row)
        if (subscription is None or subscription.kind != kind or not subscription.enabled
                or row.get("enabled") is not True or type(row.get("version")) is not int
                or type(row.get("shot_number")) is not int
                or not 1 <= row["shot_number"] <= MAX_SHOTS
                or not isinstance(row.get("shot_name"), str) or not row["shot_name"].strip()
                or (subscription.channel_uuid, subscription.shot_uuid) in identities
                or subscription.shot_number in numbers):
            return ()
        identities.add((subscription.channel_uuid, subscription.shot_uuid))
        channels.add(subscription.channel_uuid)
        numbers.add(subscription.shot_number)
        result.append(subscription)
    return tuple(result) if len(channels) == 1 else ()


def resolve_shot_prompt_owner(node: Any, channel_uuid: str, shot_uuid: str) -> Any | None:
    """Resolve one same-flow Prompt owner; legacy exact ownership wins.

    The return value is a registered local object, never a payload-provided
    node name. Ambiguity fails closed and does not mutate authoring state.
    """
    return _resolve_shot_owner(node, KIND_PROMPT, channel_uuid, shot_uuid)


def resolve_shot_agent_owner(node: Any, channel_uuid: str, shot_uuid: str) -> Any | None:
    return _resolve_shot_owner(node, KIND_AGENT, channel_uuid, shot_uuid)


def _resolve_shot_owner(node: Any, kind: str, channel_uuid: str, shot_uuid: str) -> Any | None:
    if _seedance_execution_mode(node) in {"only", "waiting"}:
        return None
    flow_name, nodes = _same_flow_nodes(node)
    if not flow_name or not channel_uuid or not shot_uuid:
        return None
    subscriptions = [item for candidate in nodes
                     if (item := _subscription_for(candidate)) is not None]
    target = _subscription_for(node)
    if (kind == KIND_AGENT and target is not None and target.kind == KIND_SEEDANCE
            and target.enabled and target.channel_uuid == channel_uuid and target.shot_uuid == shot_uuid):
        selected, duplicate = _agent_for_target(target, subscriptions)
    else:
        selected, duplicate = _single(subscriptions, kind=kind,
                                      channel_uuid=channel_uuid, shot_uuid=shot_uuid)
    if selected is not None and not duplicate:
        from _hmb_connection_management import relationship_suspended
        if not relationship_suspended(selected.node, node):
            return selected.node
    return None


def _same_flow_nodes(node: Any) -> tuple[str, list[Any]]:
    """Resolve same-flow events against the owner's workflow, including worker callbacks."""
    node = _registered_row_parent(node)
    with _shot_edit_workflow(node):
        return _registered_flow_nodes(node)


def _registered_row_parent(node: Any) -> Any:
    """Only a live, identity-matching execution can use the registered editor."""
    parent = getattr(node, "_hmb_row_parent", None)
    if parent is not None and getattr(parent, "_hmb_row_runs", {}).get(getattr(node, "_hmb_run_key", None)) is node:
        return parent
    return node


def _registered_flow_nodes(node: Any) -> tuple[str, list[Any]]:
    """Return registered nodes from exactly the caller's retained-mode flow."""

    try:
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

        node_name = _clean(getattr(node, "name", ""), 512)
        if not node_name:
            return "", []
        manager = GriptapeNodes.NodeManager()
        # Constructors run before registration.  Refuse discovery until the
        # manager resolves this exact object, avoiding noisy list requests.
        if manager.get_node_by_name(node_name) is not node:
            return "", []
        flow_name = manager.get_node_parent_flow_by_name(node_name)
        flow = GriptapeNodes.FlowManager().get_flow_by_name(flow_name)
        nodes = list(getattr(flow, "nodes", {}).values())
        return _clean(flow_name, 512), nodes
    except Exception:
        return "", []


_SHOT_EDIT_OWNERS: weakref.WeakValueDictionary[int, Any] = weakref.WeakValueDictionary()
_SHOT_EDIT_GUARD = threading.RLock()


def _shot_edit_workflow(node: Any):
    workflow = getattr(node, "workflow", None)
    bind = getattr(getattr(workflow, "engine", None), "bind_workflow", None)
    return bind(workflow) if callable(bind) else nullcontext()


def shot_edit_locks(node: Any, *, prompt_document: bool = False) -> list[dict[str, str]]:
    """Return only the render-owned Shot identities in this registered flow."""
    with _SHOT_EDIT_GUARD:
        if not _SHOT_EDIT_OWNERS:
            return []
    with _shot_edit_workflow(node):
        _, nodes = _same_flow_nodes(node)
    with _SHOT_EDIT_GUARD:
        live = {id(item) for item in nodes}
        keys = {owner._hmb_render_edit_lock for owner in tuple(_SHOT_EDIT_OWNERS.values())
                if id(_registered_row_parent(owner)) in live
                and not (prompt_document and getattr(owner, "_hmb_allow_prompt_edits", False))}
    return [{"channel_uuid": channel, "shot_uuid": shot} for channel, shot in sorted(keys)]


def assert_shot_editable(node: Any, channel_uuid: str, shot_uuid: str) -> None:
    if channel_uuid and shot_uuid and {"channel_uuid": channel_uuid, "shot_uuid": shot_uuid} in shot_edit_locks(node):
        raise ValueError("이 샷은 Generator에서 작업 중입니다. 작업 결과가 확인되면 수정할 수 있습니다.")


def assert_shots_retirable(publisher: Any, channel_uuid: str, shot_uuids: frozenset[str]) -> None:
    """Preflight the complete affected set (including renumbered survivors)."""
    if not shot_uuids:
        return
    with _shot_edit_workflow(publisher):
        _, nodes = _same_flow_nodes(publisher)
        if any(item["channel_uuid"] == channel_uuid and item["shot_uuid"] in shot_uuids
               for item in shot_edit_locks(publisher)):
            raise ValueError("로동중... 수정불가")
        for node in nodes:
            check = getattr(node, "_hmb_assert_shots_retirable", None)
            if callable(check) and not getattr(node, "_hmb_node_deleted", False):
                check(channel_uuid, shot_uuids)


def set_shot_edit_lock(
    owner: Any, identity: Mapping[str, Any] | None, *, allow_prompt_edits: bool = False,
) -> None:
    """Publish only lock transitions. A detached/replaced node cannot lock another flow."""
    channel = (identity or {}).get("channel_uuid")
    shot = (identity or {}).get("shot_uuid")
    key = (channel, shot) if channel and shot else None
    allow_prompt_edits = bool(key and allow_prompt_edits)

    def unchanged() -> bool:
        return (getattr(owner, "_hmb_render_edit_lock", None) == key
                and getattr(owner, "_hmb_allow_prompt_edits", False) == allow_prompt_edits)

    with _SHOT_EDIT_GUARD:
        if unchanged():
            return
    with _shot_edit_workflow(owner):
        _, nodes = _same_flow_nodes(owner)
    if key and not any(candidate is _registered_row_parent(owner) for candidate in nodes):
        return  # A constructor or isolated Web operation is outside this graph.
    with _SHOT_EDIT_GUARD:
        if unchanged():
            return
        owner._hmb_render_edit_lock = key
        owner._hmb_allow_prompt_edits = allow_prompt_edits
        if key:
            _SHOT_EDIT_OWNERS[id(owner)] = owner
        else:
            _SHOT_EDIT_OWNERS.pop(id(owner), None)
    with _shot_edit_workflow(owner):
        for candidate in nodes:
            changed = getattr(candidate, "_hmb_shot_edit_locks_changed", None)
            if callable(changed) and not getattr(candidate, "_hmb_node_deleted", False):
                try:
                    changed()
                except Exception:
                    logging.getLogger(__name__).exception("Could not refresh Shot edit controls for %s.", candidate.name)


def _subscription_fingerprint(
    node: Any,
) -> tuple[str, bool, str, str] | None:
    subscription = _subscription_for(node)
    if subscription is None:
        return None
    return (
        subscription.kind,
        subscription.enabled,
        subscription.channel_uuid,
        subscription.shot_uuid,
    )


def _try_stage_singleton_reset_handoff(
    node: Any,
    owner: Any,
) -> bool:
    """Copy durable singleton content during Griptape's reset replacement.

    Griptape 0.95 resets a node by constructing ``<old-name>_temp`` first,
    deleting the old object, and finally renaming the replacement.  The old
    and new objects therefore overlap briefly even though the workflow still
    owns one logical singleton.  Transfer only through the nodes' explicit
    export/adopt hooks; routing itself never stores media or prompt payloads.
    """

    node_name = _clean(getattr(node, "name", ""), 512)
    if not node_name.endswith("_temp"):
        return False
    owner_name = node_name[: -len("_temp")]
    if not owner_name:
        return False
    if (
        owner is None
        or owner is node
        or bool(getattr(owner, "_hmb_node_deleted", False))
        or _clean(getattr(owner, "name", ""), 512) != owner_name
    ):
        return False
    # Exact same-flow identity is mandatory. Names are process-global in the
    # current host, but relying on that implementation detail could copy one
    # workflow's durable media into another workflow's manually named temp
    # node. Both objects must already be retained in the same flow.
    owner_flow_name, owner_flow_nodes = _same_flow_nodes(owner)
    node_flow_name, node_flow_nodes = _same_flow_nodes(node)
    if (
        not owner_flow_name
        or owner_flow_name != node_flow_name
        or owner not in owner_flow_nodes
        or node not in node_flow_nodes
    ):
        return False
    node_subscription = _subscription_for(node)
    owner_subscription = _subscription_for(owner)
    if (
        node_subscription is None
        or owner_subscription is None
        or node_subscription.kind not in SINGLETON_KINDS
        or node_subscription.kind != owner_subscription.kind
    ):
        return False
    with _ROUTING_LOCK:
        previous_owner = _SINGLETON_RESET_HANDOFFS.get(node)
        if previous_owner is not None and previous_owner() is owner:
            return True
    exporter = getattr(owner, "_hmb_export_reset_handoff", None)
    adopter = getattr(node, "_hmb_adopt_reset_handoff", None)
    if not callable(exporter) or not callable(adopter):
        return False
    try:
        payload = exporter()
        if not isinstance(payload, dict):
            return False
        adopted = adopter(payload)
        if adopted is False:
            return False
    except Exception as exc:
        _LOGGER.warning(
            "Unable to preserve singleton reset state from %s to %s: %s",
            owner_name,
            node_name,
            exc,
        )
        return False
    with _ROUTING_LOCK:
        _SINGLETON_RESET_HANDOFFS[node] = weakref.ref(owner)
    return True


def prepare_node_deletion(node: Any) -> bool:
    """Preserve a same-flow reset replacement before marking ``node`` deleted."""

    flow_name, nodes = _same_flow_nodes(node)
    owner_subscription = _subscription_for(node)
    owner_name = _clean(getattr(node, "name", ""), 512)
    if (
        not flow_name
        or owner_subscription is None
        or owner_subscription.kind not in SINGLETON_KINDS
        or not owner_name
    ):
        return False
    replacement_name = f"{owner_name}_temp"
    replacement = next(
        (
            candidate
            for candidate in nodes
            if candidate is not node
            and not bool(getattr(candidate, "_hmb_node_deleted", False))
            and _clean(getattr(candidate, "name", ""), 512) == replacement_name
            and (
                (candidate_subscription := _subscription_for(candidate))
                is not None
            )
            and candidate_subscription.kind == owner_subscription.kind
        ),
        None,
    )
    return bool(
        replacement is not None
        and _try_stage_singleton_reset_handoff(replacement, node)
    )


def release_node_lifecycle(node: Any) -> None:
    """Release every identity-bound routing lease for one deleted object."""

    with _ROUTING_LOCK:
        _POST_REGISTRATION_PENDING.pop(node, None)
        _POST_RECONCILE_GENERATIONS.pop(node, None)
        _AUTHORITATIVE_FINGERPRINTS.pop(node, None)
        _SINGLETON_ADMISSIONS.pop(node, None)
        _SINGLETON_REGISTRATION_ORDERS.pop(node, None)
        _SINGLETON_RESET_HANDOFFS.pop(node, None)
        for replacement, owner_ref in list(_SINGLETON_RESET_HANDOFFS.items()):
            if owner_ref() is node:
                _SINGLETON_RESET_HANDOFFS.pop(replacement, None)


def _enforce_singleton_admission(
    node: Any,
    *,
    defer_reset_staging: bool = False,
) -> bool | None:
    """Reject a newly registered duplicate flow authority immediately.

    Engine 0.93 has no per-flow library-palette availability callback, so a
    palette item cannot be greyed out based on canvas contents. The earliest
    supported enforcement point is the identity-proven post-registration
    callback: the original node stays untouched and only the later duplicate
    is removed through the retained-mode DeleteNodeRequest lifecycle.
    """

    flow_name, nodes = _same_flow_nodes(node)
    current = _subscription_for(node)
    if not flow_name or current is None or current.kind not in SINGLETON_KINDS:
        return True
    candidates = [
        candidate
        for candidate in nodes
        if (subscription := _subscription_for(candidate)) is not None
        and subscription.kind == current.kind
    ]
    if node not in candidates:
        candidates.append(node)
    with _ROUTING_LOCK:
        registration_orders = {
            id(candidate): _SINGLETON_REGISTRATION_ORDERS.get(candidate)
            for candidate in candidates
        }
        admissions = {
            id(candidate): _SINGLETON_ADMISSIONS.get(candidate)
            for candidate in candidates
        }
        authoritative_ids = {
            id(candidate)
            for candidate in candidates
            if candidate in _AUTHORITATIVE_FINGERPRINTS
        }

    def registration_rank(candidate: Any) -> tuple[int, str]:
        order = registration_orders.get(id(candidate))
        return (
            int(order) if isinstance(order, int) else 2**63 - 1,
            _clean(getattr(candidate, "name", ""), 512).casefold(),
        )
    admitted = [
        candidate
        for candidate in candidates
        if admissions.get(id(candidate)) == (flow_name, current.kind)
    ]
    authoritative = [
        candidate
        for candidate in candidates
        if id(candidate) in authoritative_ids
    ]
    owner_pool = admitted or authoritative or candidates
    owner = min(owner_pool, key=registration_rank) if owner_pool else None
    if owner is node:
        # Construction-time registration order is recorded before hydration
        # can replace the pending callback.  It is therefore stable even when
        # React Flow inserts a newer drag at the front of its node mapping.
        with _ROUTING_LOCK:
            _SINGLETON_ADMISSIONS[node] = (flow_name, current.kind)
        return True
    node_name = _clean(getattr(node, "name", ""), 512)
    owner_name = _clean(getattr(owner, "name", ""), 512)
    if (
        defer_reset_staging
        and owner is not None
        and node_name == f"{owner_name}_temp"
    ):
        # A reset replacement is not an ordinary palette duplicate. Preserve
        # its durable state while both identities exist, then let the bounded
        # registration callback retry after the host deletes/renames them.
        _try_stage_singleton_reset_handoff(node, owner)
        return None
    if not node_name:
        return False
    _notify_status(
        node,
        ok=False,
        code="singleton_already_exists",
        details=(
            f"{owner_name or 'This flow'} already owns this library node; "
            "the duplicate was not created."
        ),
    )
    try:
        from griptape_nodes.retained_mode.events.node_events import (  # type: ignore
            DeleteNodeRequest,
        )
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

        GriptapeNodes.handle_request(DeleteNodeRequest(node_name=node_name))
    except Exception as exc:
        _LOGGER.warning(
            "Unable to remove duplicate singleton node %s: %s",
            node_name,
            exc,
        )
        return False
    return False


def _mark_authoritative(node: Any) -> tuple[str, bool, str, str] | None:
    fingerprint = _subscription_fingerprint(node)
    if fingerprint is not None:
        with _ROUTING_LOCK:
            _AUTHORITATIVE_FINGERPRINTS[node] = fingerprint
    return fingerprint


def restored_shot_catalog_generation_floor(
    publisher: Any, *, publisher_instance_uuid: str, channel_uuid: str,
    current_generation: int,
) -> int:
    """Recover only a numeric cursor for a fresh, live ImageAsset publication.

    Older builds could save the source document before its live generation was
    advanced. Same-flow recipients then retained a higher accepted watermark.
    These numbers may prevent reuse of an old epoch, but never supply catalog
    rows, media, selection, hashes or source authority. The caller must rebuild
    its own current content and persist the resulting fresh generation.
    """
    maximum = (1 << 53) - 1
    def cursor(value: Any) -> int:
        return value if type(value) is int and 1 <= value <= maximum else 0

    floor = cursor(current_generation)
    flow_name, nodes = _same_flow_nodes(publisher)
    source = _subscription_for(publisher)
    if (not flow_name or source is None or source.kind != KIND_IMAGE_ASSET
            or not source.enabled or source.channel_uuid != channel_uuid
            or bool(getattr(publisher, "_hmb_node_deleted", False))):
        return floor
    try:
        # This check only needs the publisher and channel. ImageAsset can
        # lend its exact committed catalog or read live state when it changed.
        read_view = getattr(publisher, "_basket_status_state", None)
        state = read_view() if callable(read_view) else publisher._current_state()
        routing = state.get("shot_routing") if isinstance(state, Mapping) else None
    except Exception:
        return floor
    if (not isinstance(routing, Mapping)
            or routing.get("publisher_instance_uuid") != publisher_instance_uuid
            or routing.get("channel_uuid") != channel_uuid
            or not publisher_instance_uuid or not channel_uuid):
        return floor
    parameter_names = {
        KIND_VIDEO_PICKER: "HMB_PICKER_STATE", KIND_PROMPT: "HMB_UI_STATE",
        KIND_AGENT: "HMB_AGENT_UI", KIND_FINISH_LOOK: "HMB_FINISH_LOOK_UI_STATE",
    }
    for node in nodes:
        participant = _subscription_for(node)
        if (participant is None or not participant.enabled
                or participant.channel_uuid != channel_uuid
                or participant.kind not in parameter_names):
            continue
        try:
            value = node.get_parameter_value(parameter_names[participant.kind])
            if isinstance(value, str):
                value = json.loads(value)
        except Exception:
            continue
        if not isinstance(value, Mapping):
            continue
        if participant.kind == KIND_VIDEO_PICKER:
            watermarks = ({
                "publisher_instance_uuid": value.get("accepted_shot_catalog_publisher_instance_uuid"),
                "channel_uuid": value.get("accepted_shot_catalog_channel_uuid"),
                "generation": value.get("accepted_shot_catalog_generation"),
            },)
        elif participant.kind == KIND_PROMPT:
            image = value.get("image_asset")
            # Rich per-Shot media snapshots have an independent publication
            # generation. Only the compact source catalog cursor is comparable.
            watermarks = (image.get("shot_catalog_routing"),) if isinstance(image, Mapping) else ()
        else:
            watermarks = (value.get("shot_catalog"),)
        for watermark in watermarks:
            if (isinstance(watermark, Mapping)
                    and watermark.get("publisher_instance_uuid") == publisher_instance_uuid
                    and watermark.get("channel_uuid") == channel_uuid):
                floor = max(floor, cursor(watermark.get("generation")))
    return floor


def _flow_migration_is_pending(flow_name: str) -> bool:
    """Do not route a partially hydrated legacy graph during consolidation."""
    try:
        from griptape_nodes.retained_mode import engine as sdk_engine  # type: ignore
        from _hmb_workflow_migration import flow_migration_pending

        if hasattr(sdk_engine, "has_current_engine") and not sdk_engine.has_current_engine():
            return False
        engine = sdk_engine.current_engine()
        return bool(engine is not None and flow_migration_pending(engine, flow_name))
    except (ImportError, AttributeError):
        # Older SDKs and pure contract fixtures have no workflow coordinator.
        return False


def _flow_migration_blockage(flow_name: str) -> dict[str, Any] | None:
    """A failed consolidation suspends automatic cleanup, without a busy loop."""
    try:
        from griptape_nodes.retained_mode import engine as sdk_engine  # type: ignore
        from _hmb_workflow_migration import flow_migration_blocked

        if hasattr(sdk_engine, "has_current_engine") and not sdk_engine.has_current_engine():
            return None
        engine = sdk_engine.current_engine()
        value = flow_migration_blocked(engine, flow_name) if engine is not None else None
        return value if isinstance(value, dict) else None
    except (ImportError, AttributeError):
        return None


def _migration_blocked_result(value: dict[str, Any]) -> dict[str, Any]:
    return {"ok": False, "code": str(value.get("code") or "workflow_migration_failed"),
            "changed": 0, "details": str(value.get("reason") or "Original editors were retained."),
            "backup_path": value.get("backup_path")}


def _schedule_post_reconcile(node: Any, *, phase: str, after_load: bool = False) -> bool:
    """Queue one identity-bound registration or hydration generation.

    Constructor registration is deliberately non-destructive: the host may
    register every node before replaying any serialized values.  Only an
    explicit post-hydration generation may run the full reconciler.  A newer
    generation always supersedes an older callback for the same exact object.
    """

    global _SINGLETON_REGISTRATION_GENERATION

    if phase not in {"registration", "hydrated"}:
        return False
    if phase == "registration":
        with _ROUTING_LOCK:
            if node not in _SINGLETON_REGISTRATION_ORDERS:
                _SINGLETON_REGISTRATION_GENERATION += 1
                _SINGLETON_REGISTRATION_ORDERS[node] = (
                    _SINGLETON_REGISTRATION_GENERATION
                )
    try:
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

        loop = GriptapeNodes.EventManager().event_loop
        node_ref = weakref.ref(node)
        node_name = _clean(getattr(node, "name", ""), 512)
        is_closed = getattr(loop, "is_closed", lambda: False)
        if not node_name or loop is None or is_closed():
            return False
        with _ROUTING_LOCK:
            previous = _POST_REGISTRATION_PENDING.get(node)
            # A late compatibility registration request must never downgrade a
            # hydration generation that already owns the newest state.
            if phase == "registration" and previous is not None:
                return True
            fingerprint = (
                _mark_authoritative(node) if phase == "hydrated" else None
            )
            owner_token = (
                _clean(
                    getattr(
                        node,
                        "_hmb_reserved_shot_catalog_identity",
                        "",
                    ),
                    4096,
                )
                if phase == "hydrated"
                else ""
            )
            # Read the newest node state when the callback runs. Identical
            # hydration echoes need one queued owner, including Prompt/Agent
            # nodes without an ImageAsset catalog reservation token. A changed
            # token or subscription still supersedes the older callback.
            if (
                not after_load
                and previous is not None
                and previous.phase == "hydrated"
                and previous.fingerprint == fingerprint
                and previous.owner_token == owner_token
            ):
                return True
            generation = int(_POST_RECONCILE_GENERATIONS.get(node, 0)) + 1
            _POST_RECONCILE_GENERATIONS[node] = generation
            pending = _PendingReconcile(
                generation,
                phase,
                fingerprint,
                owner_token,
            )
            _POST_REGISTRATION_PENDING[node] = pending
    except Exception:
        return False

    def clear_pending(
        current: Any,
        *,
        completed: bool = False,
        code: str = "cancelled",
    ) -> None:
        owned = False
        with _ROUTING_LOCK:
            if _POST_REGISTRATION_PENDING.get(current) is pending:
                _POST_REGISTRATION_PENDING.pop(current, None)
                owned = True
        if (
            not owned
            or pending.phase != "hydrated"
            or not pending.owner_token
        ):
            return
        callback = getattr(
            current,
            "_hmb_shot_routing_reconcile_finished",
            None,
        )
        if not callable(callback):
            return
        try:
            callback({
                "schema": "hmb-shot-routing-reconcile-ack",
                "version": 1,
                "phase": pending.phase,
                "generation": pending.generation,
                "owner_token": pending.owner_token,
                "completed": bool(completed),
                "code": _clean(code, 128) or "cancelled",
            })
        except Exception as exc:
            _LOGGER.warning(
                "Shot routing completion callback failed for %s: %s",
                _clean(getattr(current, "name", ""), 512) or "<unnamed>",
                exc,
            )

    def queue_initial_attempt() -> bool:
        try:
            loop.call_soon_threadsafe(run_attempt, 0)
            return True
        except (RuntimeError, TypeError):
            current = node_ref()
            if current is not None:
                clear_pending(current)
            return False

    def queue_delayed_attempt(attempt: int) -> bool:
        if attempt >= _POST_REGISTRATION_MAX_ATTEMPTS:
            current = node_ref()
            if current is not None:
                clear_pending(current)
            return False
        delay_index = min(
            max(0, attempt - 1),
            len(_POST_REGISTRATION_RETRY_DELAYS_SECONDS) - 1,
        )
        try:
            loop.call_later(
                _POST_REGISTRATION_RETRY_DELAYS_SECONDS[delay_index],
                run_attempt,
                attempt,
            )
            return True
        except (AttributeError, RuntimeError, TypeError):
            current = node_ref()
            if current is not None:
                clear_pending(current)
            return False

    def run_attempt(attempt: int) -> None:
        current = node_ref()
        if current is None:
            return
        with _shot_edit_workflow(current):
            run_registered_attempt(current, attempt)

    def run_registered_attempt(current: Any, attempt: int) -> None:
        with _ROUTING_LOCK:
            if _POST_REGISTRATION_PENDING.get(current) is not pending:
                return
        if getattr(current, "_hmb_node_deleted", False):
            clear_pending(current)
            return
        # Reset replaces ``name_temp`` and then renames that same exact object
        # to ``name``. Resolve registration by current identity/name instead of
        # rejecting the legitimate rename against the constructor-time label.
        current_name = _clean(getattr(current, "name", ""), 512)
        if not current_name:
            clear_pending(current)
            return
        try:
            manager = GriptapeNodes.NodeManager()
            registered = manager.get_node_by_name(current_name)
        except Exception:
            manager = None
            registered = None
        if registered is not current:
            # Deletion and same-name recreation can briefly leave the previous
            # object in NodeManager while the replacement constructor has
            # already queued discovery. Treat that stale object exactly like a
            # missing registration for the bounded retry window; exact identity
            # still prevents either instance from mutating the other.
            if attempt + 1 < _POST_REGISTRATION_MAX_ATTEMPTS:
                queue_delayed_attempt(attempt + 1)
            else:
                clear_pending(current)
            return

        current_flow_name, _current_nodes = _same_flow_nodes(current)
        blockage = _flow_migration_blockage(current_flow_name) if current_flow_name else None
        if blockage is not None:
            clear_pending(current, code=str(blockage.get("code") or "workflow_migration_failed"))
            return
        if current_flow_name and _flow_migration_is_pending(current_flow_name):
            # The load coordinator schedules surviving nodes after migration.
            # Do not spin retries or discover temporary legacy owners here.
            clear_pending(current, code="workflow_migration_pending")
            return

        # Hydration can supersede the constructor's queued registration phase
        # before the event loop runs it. Singleton admission must therefore be
        # enforced for both phases once exact manager identity is proven. The
        # oldest registered ImageAsset/VideoPicker remains authoritative and a
        # rejected duplicate is retried until the host confirms its deletion.
        admitted = _enforce_singleton_admission(
            current,
            defer_reset_staging=(
                attempt + 1 < _POST_REGISTRATION_MAX_ATTEMPTS
            ),
        )
        if admitted is None:
            queue_delayed_attempt(attempt + 1)
            return
        if not admitted or bool(getattr(current, "_hmb_node_deleted", False)):
            try:
                current_name = _clean(getattr(current, "name", ""), 512)
                still_registered = bool(current_name) and (
                    manager.get_node_by_name(current_name) is current
                )
            except Exception:
                still_registered = False
            if still_registered and attempt + 1 < _POST_REGISTRATION_MAX_ATTEMPTS:
                queue_delayed_attempt(attempt + 1)
            else:
                clear_pending(current)
            return
        if pending.phase == "registration":
            if not bool(getattr(current, "_hmb_node_deleted", False)):
                discovery = getattr(
                    current,
                    "_hmb_post_registration_shot_discovery",
                    None,
                )
                if callable(discovery):
                    try:
                        result = discovery()
                        if isinstance(result, dict) and result.get("code") in {
                            "not_registered", "reentrant", "hydration_pending",
                        } and attempt + 1 < _POST_REGISTRATION_MAX_ATTEMPTS:
                            queue_delayed_attempt(attempt + 1)
                            return
                    except Exception:
                        pass
            clear_pending(current)
            return

        # The aggregate state changed after this hydration signal.  A later
        # authoritative setter must publish a new generation; this callback
        # cannot guess that partially replayed state is final.
        if _subscription_fingerprint(current) != pending.fingerprint:
            clear_pending(current)
            return
        # A hydrated generation supersedes the constructor registration
        # callback. Give nodes with non-routing durable UI state one exact,
        # registered, next-turn restore seam before routing reconciliation.
        # The callback must remain local-only; it may not perform network I/O.
        hydration_restore = getattr(
            current,
            "_hmb_post_hydration_state_restore",
            None,
        )
        if callable(hydration_restore):
            try:
                hydration_restore()
            except Exception:
                pass
        try:
            result = reconcile_shot_routing(current)
        except Exception:
            clear_pending(current)
            return
        result_code = result.get("code") if isinstance(result, dict) else ""
        if result_code in {
            "not_registered",
            "reentrant",
            "hydration_pending",
        }:
            if attempt + 1 < _POST_REGISTRATION_MAX_ATTEMPTS:
                queue_delayed_attempt(attempt + 1)
            else:
                clear_pending(current, code=f"{result_code}_retry_exhausted")
            return
        catalog_only = (pending.owner_token and result_code == "incomplete"
                        and isinstance(result, _ReconcileResult) and result._catalog_delivered)
        if not catalog_only and (
            not isinstance(result, dict)
            or not result.get("ok", False)
            or result_code != "ready"
        ):
            clear_pending(current, code=result_code or "invalid_result")
            return
        if (
            getattr(current, "_hmb_node_deleted", False)
        ):
            clear_pending(current)
            return
        try:
            current_name = _clean(getattr(current, "name", ""), 512)
            if (
                manager is None
                or not current_name
                or manager.get_node_by_name(current_name) is not current
            ):
                clear_pending(current)
                return
        except Exception:
            clear_pending(current)
            return
        if catalog_only:
            clear_pending(current, code="catalog_delivered")
        else:
            clear_pending(current, completed=True, code="ready")

    # Inside the completed load coordinator the graph belongs to the current
    # loop. Resolve its first projection before a UI replay or save can publish
    # a transient empty catalog. Keep the registered-object and retry checks.
    if after_load and phase == "hydrated":
        try:
            owning_loop = asyncio.get_running_loop() is loop
        except RuntimeError:
            owning_loop = False
        if owning_loop:
            run_attempt(0)
            return True
    return queue_initial_attempt()


def schedule_post_registration_reconcile(node: Any) -> bool:
    """Wait for exact registration without running destructive reconciliation."""

    return _schedule_post_reconcile(node, phase="registration")


def schedule_post_hydration_reconcile(node: Any, *, after_load: bool = False) -> bool:
    """Publish authoritative aggregate state and queue its newest generation."""

    return _schedule_post_reconcile(node, phase="hydrated", after_load=after_load)


def schedule_post_deletion_reconcile(node: Any) -> bool:
    """Let the host remove the node and its wires before rebuilding Shot routes."""

    try:
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

        manager = GriptapeNodes.NodeManager()
        node_name = _clean(getattr(node, "name", ""), 512)
        if not node_name or manager.get_node_by_name(node_name) is not node:
            return False
        flow_name = _clean(manager.get_node_parent_flow_by_name(node_name), 512)
        flow = GriptapeNodes.FlowManager().get_flow_by_name(flow_name)
        survivor = next(
            (
                candidate
                for candidate in list(getattr(flow, "nodes", {}).values())
                if candidate is not node
                and not bool(getattr(candidate, "_hmb_node_deleted", False))
                and _subscription_for(candidate) is not None
            ),
            None,
        )
        if survivor is None:
            return False
    except Exception:
        return False

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop is not None and loop is GriptapeNodes.EventManager().event_loop:
        # call_soon preserves this request's workflow context. Identity checks
        # keep the callback out of a closed, replaced or same-name flow.
        def after_removal() -> None:
            try:
                if GriptapeNodes.FlowManager().get_flow_by_name(flow_name) is not flow:
                    return
                if any(candidate is node for candidate in flow.nodes.values()):
                    return
                for candidate in tuple(flow.nodes.values()):
                    if (_subscription_for(candidate) is not None
                            and manager.get_node_by_name(candidate.name) is candidate
                            and manager.get_node_parent_flow_by_name(candidate.name) == flow_name):
                        reconcile_shot_routing(candidate, _allow_unready_cleanup=True)
                        return
            except Exception:
                _LOGGER.debug("Post-deletion Shot routing skipped", exc_info=True)

        loop.call_soon(after_removal)
        return True

    # A host without an owning event loop must stay on its dispatch thread.
    try:
        result = reconcile_shot_routing(node, _allow_unready_cleanup=True)
    except Exception:
        return False
    return isinstance(result, dict) and result.get("code") not in {
        "not_registered",
        "reentrant",
    }


def _has_parameter(node: Any, name: str) -> bool:
    try:
        return node.get_parameter_by_name(name) is not None
    except Exception:
        parameters = getattr(node, "parameters", None)
        return isinstance(parameters, dict) and name in parameters


def _incoming_connections(node: Any) -> list[Any]:
    cache = getattr(_ROUTING_PASS_LOCAL, "incoming_by_node", None)
    cache_key = id(node)
    if isinstance(cache, dict) and cache_key in cache:
        return list(cache[cache_key])
    try:
        from griptape_nodes.retained_mode.events.connection_events import (  # type: ignore
            ListConnectionsForNodeRequest,
            ListConnectionsForNodeResultSuccess,
        )
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

        result = GriptapeNodes.handle_request(
            ListConnectionsForNodeRequest(
                node_name=str(node.name),
                include_internal=True,
                broadcast_result=False,
                failure_log_level=logging.DEBUG,
            )
        )
        if isinstance(result, ListConnectionsForNodeResultSuccess):
            incoming = list(result.incoming_connections)
            if isinstance(cache, dict):
                cache[cache_key] = incoming
            return list(incoming)
    except Exception:
        pass
    if isinstance(cache, dict):
        cache[cache_key] = []
    return []


def _delete_connection(connection: Any, target: Any) -> bool:
    try:
        from griptape_nodes.retained_mode.events.connection_events import (  # type: ignore
            DeleteConnectionRequest,
        )
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

        # Griptape 0.95 stores retained connections in one process-global
        # collection. Keep only the actual mutation serialized; discovery and
        # node callbacks remain independent per flow.
        with _CONNECTION_MUTATION_LOCK:
            result = GriptapeNodes.handle_request(
                DeleteConnectionRequest(
                    source_node_name=str(connection.source_node_name),
                    source_parameter_name=str(connection.source_parameter_name),
                    target_node_name=str(target.name),
                    target_parameter_name=str(connection.target_parameter_name),
                    failure_log_level=logging.DEBUG,
                )
            )
        succeeded = bool(getattr(result, "succeeded", lambda: False)())
        if succeeded:
            cache = getattr(_ROUTING_PASS_LOCAL, "incoming_by_node", None)
            if isinstance(cache, dict):
                key = id(target)
                cached = cache.get(key)
                if isinstance(cached, list):
                    cache[key] = [
                        item
                        for item in cached
                        if item is not connection
                        and not (
                            str(getattr(item, "source_node_name", ""))
                            == str(getattr(connection, "source_node_name", ""))
                            and str(getattr(item, "source_parameter_name", ""))
                            == str(getattr(connection, "source_parameter_name", ""))
                            and str(getattr(item, "target_parameter_name", ""))
                            == str(getattr(connection, "target_parameter_name", ""))
                        )
                    ]
        return succeeded
    except Exception:
        return False


def _create_connection(edge: ShotEdge) -> bool:
    try:
        from griptape_nodes.retained_mode.events.connection_events import (  # type: ignore
            CreateConnectionRequest,
        )
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes  # type: ignore

        with _CONNECTION_MUTATION_LOCK:
            result = GriptapeNodes.handle_request(
                CreateConnectionRequest(
                    source_node_name=str(edge.source.name),
                    source_parameter_name=edge.source_parameter,
                    target_node_name=str(edge.target.name),
                    target_parameter_name=edge.target_parameter,
                    failure_log_level=logging.DEBUG,
                )
            )
        succeeded = bool(getattr(result, "succeeded", lambda: False)())
        if succeeded:
            cache = getattr(_ROUTING_PASS_LOCAL, "incoming_by_node", None)
            if isinstance(cache, dict):
                cache.setdefault(id(edge.target), []).append(
                    _CachedIncomingConnection(
                        source_node_name=str(edge.source.name),
                        source_parameter_name=edge.source_parameter,
                        target_node_name=str(edge.target.name),
                        target_parameter_name=edge.target_parameter,
                    )
                )
        return succeeded
    except Exception:
        return False


def _ensure_edge(edge: ShotEdge, subscriptions: dict[str, ShotSubscription],
                 *, only_sound: ShotSubscription | None = None) -> tuple[bool, str]:
    from _hmb_connection_management import relationship_suspended
    if relationship_suspended(edge.source, edge.target, source_parameter=edge.source_parameter,
                              target_parameter=edge.target_parameter):
        return False, "connection management detached this relation"
    mode = _seedance_execution_mode(edge.target)
    # Only the Sound reconciler can supply its single verified publisher.
    # This auxiliary input never conveys Shot ownership to a Kling Only node.
    if (mode in {"only", "waiting"} or only_sound is not None) and not (
        mode == "only" and only_sound is not None and only_sound.kind == KIND_SOUND
        and only_sound.node is edge.source and subscriptions.get(only_sound.node_name) is only_sound
        and edge.source_parameter == "SHOT_SOUND_OUT" and edge.target_parameter == "SHOT_SOUND_IN"
        and _verified_only_sound_pair(subscriptions.get(edge.target.name), only_sound, edge.target)
        and edge.target._uses_local_kling() is True and edge.target._hmb_uses_auto_sound_source() is True
    ):
        return False, "Seedance execution mode does not accept a managed Shot route"
    if not _has_parameter(edge.source, edge.source_parameter):
        return False, f"missing source parameter {edge.source_parameter}"
    if not _has_parameter(edge.target, edge.target_parameter):
        return False, f"missing target parameter {edge.target_parameter}"

    incoming = [
        item
        for item in _incoming_connections(edge.target)
        if str(getattr(item, "target_parameter_name", "")) == edge.target_parameter
    ]
    exact = [
        item
        for item in incoming
        if str(getattr(item, "source_node_name", "")) == str(edge.source.name)
        and str(getattr(item, "source_parameter_name", "")) == edge.source_parameter
    ]
    if exact:
        return True, "existing"
    if only_sound is not None and incoming:
        return False, "foreign connection conflict"

    # A foreign/non-HMB source, or an HMB source using a different output, is
    # user-owned.  Never silently replace it.  Automatic routes always use the
    # exact source parameter declared by ``edge``.
    for item in incoming:
        source_name = str(getattr(item, "source_node_name", ""))
        source_parameter = str(getattr(item, "source_parameter_name", ""))
        if source_name not in subscriptions or source_parameter != edge.source_parameter:
            return False, "foreign connection conflict"

    for item in incoming:
        if not _delete_connection(item, edge.target):
            return False, "unable to replace stale HMB route"
    if not _create_connection(edge):
        return False, "unable to create HMB route"
    return True, "created"


def _clear_hmb_route(
    target: Any,
    target_parameter: str,
    subscriptions: dict[str, ShotSubscription],
    *,
    source_parameter: str,
) -> tuple[int, str]:
    """Remove only an automatic HMB edge from one routing-owned input.

    Ambiguous or missing publishers must not leave a previously selected
    publisher connected: downstream topology checks could otherwise consume a
    stale Shot.  Connections from non-HMB nodes, and connections using any
    other source parameter, remain user-owned and are never touched.
    """

    from _hmb_connection_management import target_has_suspended_role
    if target_has_suspended_role(target):
        return 0, "connection management preserves detached inputs"
    removed = 0
    for item in _incoming_connections(target):
        if str(getattr(item, "target_parameter_name", "")) != target_parameter:
            continue
        source_name = str(getattr(item, "source_node_name", ""))
        item_source_parameter = str(getattr(item, "source_parameter_name", ""))
        if source_name not in subscriptions or item_source_parameter != source_parameter:
            continue
        if target_parameter == "prompt" and source_parameter == "output":
            # The public wire between two Only nodes belongs to the user.
            source = subscriptions[source_name]
            native_only = getattr(source.node, "_hmb_native_only_enabled", None)
            target_mode = getattr(target, "_hmb_seedance_execution_mode", None)
            if source.kind == KIND_AGENT and callable(native_only) and native_only() and callable(target_mode) and target_mode() == "only":
                continue
        if not _delete_connection(item, target):
            return removed, "unable to clear stale HMB route"
        removed += 1
    return removed, "cleared" if removed else "absent"


def _notify_status(node: Any, *, ok: bool, code: str, details: str = "") -> None:
    from _hmb_connection_management import target_has_suspended_role
    if target_has_suspended_role(node):
        return
    callback = getattr(node, "_hmb_shot_routing_status", None)
    if not callable(callback):
        return
    try:
        callback(
            {
                "schema": "hmb-shot-routing-status",
                "version": 1,
                "ok": bool(ok),
                "code": _clean(code, 64),
                "details": _clean(details, 256),
            }
        )
    except Exception:
        pass


def _color_lut_edge_would_cycle(
    source: Any, target: Any, nodes: list[Any],
) -> bool:
    # Include ordinary/manual intermediary nodes, not only HMB participants.
    # A LUT -> utility -> Generator path would also become a cycle.
    by_name = {str(node.name): node for node in nodes}
    pending = [str(source.name)]
    visited: set[str] = set()
    while pending:
        name = pending.pop()
        if name == str(target.name):
            return True
        if name in visited:
            continue
        visited.add(name)
        node = by_name.get(name)
        if node is not None:
            pending.extend(str(getattr(edge, "source_node_name", ""))
                           for edge in _incoming_connections(node))
    return False


def _verified_only_sound_pair(target: ShotSubscription | None, source: ShotSubscription, node: Any) -> bool:
    """Require the live SDK owners, not a saved name or a lookalike subscription."""
    from _hmb_connection_management import _busy, target_has_suspended_role
    if target is None or target.node is not node or target.kind != KIND_SEEDANCE:
        return False
    try:
        from griptape_nodes.node_library.library_registry import LibraryRegistry
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        library = LibraryRegistry.get_library("HMB_GP_Production")
        manager = GriptapeNodes.NodeManager()
        for item, kind in ((target, "HMBSeedanceGeneration"), (source, "HMBSoundLibrary")):
            if (type(item.node) is not library.get_node_class(kind)
                    or item.node.metadata.get("library") != "HMB_GP_Production"
                    or item.node.metadata.get("node_type") != kind
                    or manager.get_node_by_name(item.node_name) is not item.node
                    or not _subscription_is_authoritative(item) or _busy(item.node)):
                return False
        flow = manager.get_node_parent_flow_by_name(target.node_name)
        return bool(flow and flow == manager.get_node_parent_flow_by_name(source.node_name)
                    and not target_has_suspended_role(target.node))
    except Exception:
        return False


def _reconcile_sound_routes(values: list[ShotSubscription], subscriptions: dict[str, ShotSubscription], nodes: list[Any]) -> int:
    """Optional Sound is a third source; it never owns Shot identity or runs work."""
    from pathlib import Path
    from _hmb_connection_management import is_detached, relationship_suspended
    sources = []
    for node in nodes:
        metadata = getattr(node, "metadata", {}) or {}
        if (type(node).__name__ != "HMBSoundLibrary" or metadata.get("library") != "HMB_GP_Production"
                or metadata.get("node_type") != "HMBSoundLibrary" or is_detached(node)
                or getattr(node, "_hmb_node_deleted", False)):
            continue
        import inspect
        try:
            if Path(inspect.getfile(type(node))).resolve() != Path(__file__).with_name("HMBSoundLibrary.py").resolve():
                continue
        except (TypeError, OSError):
            continue
        sources.append(node)
    changed = 0
    # Disconnected Sound is optional. Ambiguous sources never overwrite a port.
    sound = sources[0] if len(sources) == 1 else None
    if sound is not None:
        image_sources = [item for item in values if item.kind == KIND_IMAGE_ASSET and item.enabled and not relationship_suspended(item.node, sound)]
        if len(image_sources) == 1:
            image = image_sources[0]
            sound_sub = _subscription_for(sound)
            if sound_sub is not None and sound_sub.channel_uuid == image.channel_uuid:
                ok, detail = _ensure_edge(ShotEdge(image.node, "SHOT_ASSET_OUT", sound, "SHOT_ASSET_IN"), subscriptions)
                changed += int(ok and detail == "created")
    for target in values:
        port = "SOUND_IN" if target.kind in {KIND_PROMPT, KIND_COLOR_LUT} else "SHOT_SOUND_IN" if target.kind == KIND_SEEDANCE else ""
        if not port or is_detached(target.node):
            continue
        getter = getattr(target.node, "get_parameter_by_name", None)
        try:
            if not callable(getter) or getter(port) is None:
                continue
        except Exception:
            continue
        mode = _seedance_execution_mode(target.node) if target.kind == KIND_SEEDANCE else ""
        if mode in {"only", "waiting"}:
            source = subscriptions.get(sound.name) if sound is not None else None
            if (source is None or source.kind != KIND_SOUND or source.node is not sound
                    or subscriptions.get(target.node_name) is not target
                    or relationship_suspended(sound, target.node, source_parameter="SHOT_SOUND_OUT",
                                              target_parameter=port)):
                continue
            kling = getattr(target.node, "_uses_local_kling", None)
            uses_sound = getattr(target.node, "_hmb_uses_auto_sound_source", None)
            if (mode == "waiting" or not callable(kling) or kling() is not True
                    or not callable(uses_sound) or uses_sound() is not True):
                # Retire just this publisher's hidden route on a tab/model change.
                if not _verified_only_sound_pair(target, source, target.node):
                    continue
                removed, _ = _clear_hmb_route(target.node, port, {source.node_name: source},
                                               source_parameter="SHOT_SOUND_OUT")
                changed += removed
                continue
            ok, detail = _ensure_edge(ShotEdge(sound, "SHOT_SOUND_OUT", target.node, port), subscriptions,
                                      only_sound=source)
        else:
            uses_sound = getattr(target.node, "_hmb_uses_auto_sound_source", None)
            eligible = (sound is not None and not relationship_suspended(sound, target.node)
                        and (not callable(uses_sound) or uses_sound()))
            sound_sub = _subscription_for(sound) if sound is not None else None
            if eligible and target.enabled and (sound_sub is None or not sound_sub.enabled or sound_sub.channel_uuid != target.channel_uuid):
                eligible = False
            if not eligible:
                removed, _detail = _clear_hmb_route(target.node, port, subscriptions, source_parameter="SHOT_SOUND_OUT")
                changed += removed
                continue
            ok, detail = _ensure_edge(ShotEdge(sound, "SHOT_SOUND_OUT", target.node, port), subscriptions)
        changed += int(ok and detail == "created")
        if ok:
            hydrate = getattr(target.node, "_hmb_hydrate_sound_source", None)
            if callable(hydrate):
                hydrate(sound)
            elif detail == "created":
                setter = getattr(target.node, "set_parameter_value", None)
                snapshot = getattr(sound, "_hmb_sound_snapshot_for", None)
                if callable(setter) and callable(snapshot):
                    setter(port, snapshot())
    return changed


def _lut_generator_for_shot(node: Any, channel: str, shot: str) -> tuple[Any, dict]:
    """Return the exact video and its owning settings without moving the editor."""
    getter = getattr(node, "_hmb_generated_video_source_snapshot", None)
    current = getter() if callable(getter) else None
    if (isinstance(current, dict) and current.get("channel_uuid") == channel
            and current.get("shot_uuid") == shot):
        return node, current
    if channel and shot and isinstance(getattr(node, "_hmb_row_runs", None), dict):
        from _hmb_generator_rows import completed_shot, saved_shots
        saved = saved_shots(node, channel).get(shot)
        if saved:
            return completed_shot(node, *saved)
    return None, {}


def _lut_generator_state(node: Any) -> tuple:
    """Include inactive completions in the routing cache without loading media."""
    other = ()
    if isinstance(getattr(node, "_hmb_row_runs", None), dict):
        from _hmb_generator_rows import state
        other = tuple((key, record.get("HMB_GENERATED_VIDEO_SOURCE"))
                      for key, record in state(node)["pages"].items() if isinstance(record, dict))
    return node._hmb_generated_video_source_snapshot(), other


def _reconcile_color_lut_routes(
    values: list[ShotSubscription], subscriptions: dict[str, ShotSubscription],
    nodes: list[Any],
) -> int:
    """Attach completed results by origin, independent of current source selection."""
    from _hmb_connection_management import is_detached, target_has_suspended_role
    _reconcile_color_lut_projects(nodes)
    sound_changed = _reconcile_sound_routes(values, subscriptions, nodes)
    completed: dict[tuple[str, str], list[ShotSubscription]] = {}
    eligible = {id(item.node) for item in values}
    generators = {name: item for name, item in subscriptions.items()
                  if item.kind == KIND_SEEDANCE}
    wanted = {(target.channel_uuid, target.shot_uuid) for target in subscriptions.values()
              if target.kind == KIND_COLOR_LUT and target.enabled and id(target.node) in eligible}
    inactive = set()
    for source in generators.values():
        if is_detached(source.node):
            continue
        for channel, shot in wanted:
            try:
                page, snapshot = _lut_generator_for_shot(source.node, channel, shot)
            except Exception:
                continue
            if (not channel or not shot or not isinstance(snapshot, dict)
                    or snapshot.get("schema") != "hmb-generated-video-source"
                    or snapshot.get("version") != 1 or snapshot.get("completed") is not True
                    or not snapshot.get("generation_id")
                    or snapshot.get("generation_id") != snapshot.get("task_id")
                    or type(snapshot.get("result_revision")) is not int
                    or snapshot["result_revision"] < 1
                    or not snapshot.get("path") or not snapshot.get("source_node_instance_id")):
                continue
            if page is not source.node:
                if not source.enabled or source.channel_uuid != channel:
                    continue
                inactive.add((id(source.node), channel, shot))
            completed.setdefault((channel, shot), []).append(source)

    changed = 0
    for target in subscriptions.values():
        if target.kind != KIND_COLOR_LUT:
            continue
        if target_has_suspended_role(target.node):
            continue
        candidates = completed.get((target.channel_uuid, target.shot_uuid), [])
        available = target.enabled and id(target.node) in eligible
        if not available or len(candidates) != 1:
            removed, detail = _clear_hmb_route(
                target.node, "COLOR_LUT_SOURCE_IN", generators,
                source_parameter="HMB_GENERATED_VIDEO_SOURCE",
            )
            changed += removed
            _notify_status(
                target.node, ok=not detail.startswith("unable"),
                code="only" if not target.enabled else "duplicate_generated_source"
                if len(candidates) > 1 else "waiting_for_completed_video",
            )
            continue
        source = candidates[0]
        if _color_lut_edge_would_cycle(source.node, target.node, nodes):
            removed, _detail = _clear_hmb_route(
                target.node, "COLOR_LUT_SOURCE_IN", generators,
                source_parameter="HMB_GENERATED_VIDEO_SOURCE",
            )
            changed += removed
            _notify_status(target.node, ok=False, code="cycle_prevented")
            continue
        ok, detail = _ensure_edge(ShotEdge(
            source.node, "HMB_GENERATED_VIDEO_SOURCE", target.node, "COLOR_LUT_SOURCE_IN",
        ), generators)
        changed += int(ok and detail == "created")
        if ok:
            hydrate = getattr(target.node, "_hmb_hydrate_color_lut_from_source", None)
            publish = getattr(source.node, "_hmb_publish_generated_video_source", None)
            try:
                if callable(hydrate) and hydrate(source.node, "HMB_GENERATED_VIDEO_SOURCE") is not True:
                    ok, detail = False, "completed source hydration failed"
                # The shared output is the visible page. Inactive Shots are
                # delivered directly to their own LUT by the exact reader above.
                if (ok and (id(source.node), target.channel_uuid, target.shot_uuid) not in inactive
                        and callable(publish) and publish(force=detail == "created") is not True):
                    ok, detail = False, "completed source publication failed"
            except Exception:
                ok, detail = False, "completed source publication failed"
        _notify_status(target.node, ok=ok, code="ready" if ok else "route_incomplete", details=detail)
    return changed + sound_changed


def _reconcile_color_lut_projects(nodes: list[Any], project_source: Any = None, project_state: Any = None) -> bool:
    from _hmb_connection_management import is_detached, target_has_suspended_role
    targets = [n for n in nodes if callable(getattr(n, "_hmb_follow_image_asset_project", None))
               and not target_has_suspended_role(n)]
    if not targets:
        return True
    project = {}
    for source in nodes:
        if is_detached(source):
            continue
        sub = _subscription_for(source)
        if sub is None or sub.kind != KIND_IMAGE_ASSET or getattr(source, "_hmb_node_deleted", False):
            continue
        try:
            raw = project_state if source is project_source else source.get_parameter_value("HMB_IMAGE_ASSET_STATE")
        except Exception:
            _LOGGER.exception("Could not read the ImageAsset project for Color LUT.")
            return False
        if isinstance(raw, str):
            # The Image publisher can prove the exact normalized wire. Older
            # publishers may omit the UID from their projection, so read the
            # original in that case to preserve UID-over-path precedence.
            try:
                reader = getattr(source, "_hmb_normalized_project_fields", None)
                fields = reader(raw) if callable(reader) else None
            except Exception:
                fields = None
            try:
                raw = fields if isinstance(fields, dict) and "project_uid" in fields else json.loads(raw)
            except ValueError:
                raw = {}
        if isinstance(raw, dict):
            root = _clean(raw.get("project_root"), 4096)
            identity = _clean(raw.get("project_uid") or root or raw.get("project_id"), 4096)
            if identity:
                project = {"id": identity, "name": _clean(raw.get("project_id"), 256) or root.replace("\\", "/").rstrip("/").split("/")[-1], "root": root}
        break
    complete = True
    for target in targets:
        try:
            target._hmb_follow_image_asset_project(project)
        except Exception:
            complete = False
            _LOGGER.exception("Could not update the project for Color LUT %s.", getattr(target, "name", ""))
    return complete


def notify_color_lut_project_change(source: Any, state: dict[str, Any]) -> None:
    identity = (state.get("project_id"), state.get("project_uid"), state.get("project_root"))
    if identity == getattr(source, "_hmb_color_lut_project_identity", None):
        return
    flow, nodes = _same_flow_nodes(source)
    if flow and _reconcile_color_lut_projects(nodes, source, state):
        source._hmb_color_lut_project_identity = identity


def reconcile_completed_video_routes(node: Any, *, completed: dict | None = None) -> dict[str, Any]:
    """Publish finishing routes without revisiting any generation dependencies."""
    if _registered_row_parent(node) is not node:
        # The worker is still building the receipt. Its owner publishes once
        # the source, gallery and captured sound have all reached the row.
        return {"ok": True, "code": "pending_row_commit", "changed": 0}
    flow_name, nodes = _same_flow_nodes(node)
    if not flow_name:
        return {"ok": True, "code": "not_registered", "changed": 0}

    blockage = _flow_migration_blockage(flow_name)
    if blockage is not None:
        return _migration_blocked_result(blockage)
    if _flow_migration_is_pending(flow_name):
        return {"ok": True, "code": "hydration_pending", "changed": 0}
    with _claim_routing_flow(flow_name) as claimed:
        if not claimed:
            return {"ok": True, "code": "reentrant", "changed": 0}
        current_flow, nodes = _same_flow_nodes(node)
        if current_flow != flow_name:
            return {"ok": True, "code": "flow_changed", "changed": 0}
        values = [item for value in nodes if (item := _subscription_for(value)) is not None]
        subscriptions = {item.node_name: item for item in values}
        # Deferred workflow hydration still owns initial Shot selection. Do not
        # connect or clear an unready LUT from a transient constructor quartet.
        subscriptions = {
            name: item for name, item in subscriptions.items()
            if item.kind != KIND_COLOR_LUT or _subscription_is_authoritative(item)
        }
        previous_cache = getattr(_ROUTING_PASS_LOCAL, "incoming_by_node", None)
        _ROUTING_PASS_LOCAL.incoming_by_node = {}
        try:
            changed = _reconcile_color_lut_routes(values, subscriptions, nodes)
        finally:
            _ROUTING_PASS_LOCAL.incoming_by_node = previous_cache
        # A sibling may finish after an open LUT has already loaded its own
        # video. Only ask for a gallery refresh; never replace its source.
        if completed and completed.get("completed") is True:
            from _hmb_connection_management import is_detached, target_has_suspended_role
            for target in subscriptions.values():
                if (target.kind == KIND_COLOR_LUT and target.enabled
                        and target.channel_uuid == completed.get("channel_uuid")
                        and target.shot_uuid != completed.get("shot_uuid")
                        and not is_detached(target.node) and not target_has_suspended_role(target.node)):
                    refresh = getattr(target.node, "_hmb_refresh_completed_clip", None)
                    if callable(refresh):
                        try:
                            refresh(completed.get("path"))
                        except Exception:
                            _LOGGER.debug("LUT gallery refresh deferred", exc_info=True)
        return {"ok": True, "code": "ready", "changed": changed}


def _catalog_is_empty(value: Any) -> bool:
    if value is None:
        return True
    return isinstance(value, Mapping) and (not value or (
        value.get("schema") == "hmb-shot-routing-catalog" and value.get("version") == 1
        and not value.get("channel_uuid") and value.get("shots") == []
    ))


def _already_local_catalog(subscription: ShotSubscription) -> bool:
    """Prove a known native dashboard has already discarded remote authority.

    This is a current-state check, not a cross-pass cache. Deletion can trigger
    another native connection-removal pass after the first pass has cleared the
    same dashboard. Replaying that clear needlessly rebuilds Prompt documents
    and republishes native editors. Stored Shot histories remain deliberately
    outside this check: only the active remote projection must be empty.
    Unknown/legacy dashboards retain the original callback path.
    """

    node = subscription.node
    if subscription.enabled or subscription.channel_uuid or subscription.shot_uuid:
        return False
    if bool(getattr(node, "_hmb_node_deleted", False)):
        return False
    with _ROUTING_LOCK:
        try:
            pending = node in _POST_REGISTRATION_PENDING
        except TypeError:
            return False
        if pending:
            return False
    # A same-name replacement cannot borrow the retired instance's proof.
    flow_name, _nodes = _same_flow_nodes(node)
    if not flow_name:
        return False
    parameter_name = {
        KIND_VIDEO_PICKER: "HMB_PICKER_STATE",
        KIND_PROMPT: "HMB_UI_STATE",
        KIND_AGENT: "HMB_AGENT_UI",
        KIND_FINISH_LOOK: "HMB_FINISH_LOOK_UI_STATE",
        KIND_SEEDANCE: "HMB_SEEDANCE_SHOT_UI",
        KIND_COLOR_LUT: "HMB_COLOR_LUT_UI_STATE",
    }.get(subscription.kind)
    reader = getattr(node, "get_parameter_value", None)
    if not parameter_name or not callable(reader):
        return False
    # Retain the native reader, including default/computed values, macros and
    # held-object handling. Raw parameter_values is not a readable-value API.
    try:
        state = reader(parameter_name)
    except Exception:
        return False
    if isinstance(state, str):
        try:
            state = json.loads(state)
        except (ValueError, TypeError):
            return False
    if not isinstance(state, Mapping):
        return False
    if subscription.kind == KIND_VIDEO_PICKER:
        return bool(
            "shot_selections" in state
            and not state.get("channel_uuid") and not state.get("shot_uuid")
            and not state.get("shot_publisher_instance_uuid") and not state.get("shot_selections")
            and _catalog_is_empty(getattr(node, "_hmb_shot_catalog_snapshot", None))
        )
    shot = state.get("shot")
    if not isinstance(shot, Mapping) or shot.get("channel_uuid") or shot.get("shot_uuid"):
        return False
    if subscription.kind == KIND_PROMPT:
        for name in ("image_asset", "picker"):
            projection = state.get(name)
            if (not isinstance(projection, Mapping) or projection.get("enabled") is not False
                    or projection.get("shot_catalog") or projection.get("shot_routing")
                    or projection.get("shot_catalog_routing")):
                return False
        return bool(
            getattr(node, "_hmb_last_prompt_output", None) is not None
            and getattr(node, "_hmb_last_machine_prompt_output", None) is not None
            and not getattr(node, "_hmb_current_shot_images", None)
            and not getattr(node, "_hmb_current_shot_videos", None)
            and not getattr(node, "_hmb_last_shot_context", None)
            and not getattr(node, "_hmb_last_agent_context_pair", None)
        )
    if "shot_catalog" not in state or not _catalog_is_empty(state["shot_catalog"]):
        return False
    if subscription.kind == KIND_COLOR_LUT:
        private = getattr(node, "_hmb_color_lut_state", None)
        return isinstance(private, Mapping) and _catalog_is_empty(private.get("shot_catalog"))
    if not _catalog_is_empty(getattr(node, "_hmb_shot_catalog_snapshot", None)):
        return False
    if subscription.kind == KIND_AGENT:
        return not getattr(node, "_hmb_shot_context", None) and not getattr(node, "_hmb_execution_shot_binding", None)
    if subscription.kind == KIND_SEEDANCE:
        return not getattr(node, "_hmb_shot_selector_map", None) and not getattr(node, "_hmb_shot_catalog_generation", 0)
    return bool(subscription.kind == KIND_FINISH_LOOK
        and not getattr(node, "_hmb_finish_route_ready", False)
        and getattr(node, "_hmb_finish_active_key", None) == "__standalone__")


def _clear_remote_catalog(node: Any, reason: str, *, subscription: ShotSubscription | None = None) -> None:
    """Return one participant to its local-only selector state.

    The callback is deliberately optional so older nodes remain compatible.
    It must clear only Shot-routing identity/catalog state; authored prompt,
    media history, provider settings, and legacy/manual inputs stay intact.
    """

    callback = getattr(node, "_hmb_clear_shot_routing_catalog", None)
    if not callable(callback):
        return
    # A channel replacement still has work to do even for an Only selector
    # (notably Seedance's suspended UUID), so only an absent publisher admits
    # this no-op. Immediate orphan/edge invalidation above remains unchanged.
    if (reason == "publisher_unavailable" and subscription is not None
            and _already_local_catalog(subscription)):
        _mark_authoritative(node)
        return
    try:
        callback(_clean(reason, 64) or "publisher_unavailable")
        _mark_authoritative(node)
    except Exception:
        pass


def _clear_remote_edges(
    subscription: ShotSubscription,
    subscriptions: dict[str, ShotSubscription],
) -> tuple[int, list[str]]:
    """Remove edges owned by an active remote Shot subscription.

    This runs before the participant clears its channel/Shot quartet, which
    lets us distinguish a remote-managed Agent prompt edge from a normal
    local-only/manual prompt connection.
    """

    if subscription.kind == KIND_AGENT:
        removed, detail = _clear_hmb_route(
            subscription.node,
            "SHOT_PROMPT_IN",
            subscriptions,
            source_parameter="PROMPT_OUT",
        )
        return removed, [detail] if detail.startswith("unable") else []

    routes: tuple[tuple[str, str], ...]
    if subscription.kind == KIND_PROMPT:
        routes = (
            ("SHOT_ASSET_IN", "SHOT_ASSET_OUT"),
            ("SHOT_PICKER_IN", "SHOT_PICKER_OUT"),
        )
    elif subscription.kind == KIND_SEEDANCE:
        routes = (
            # The public prompt edge is routing-owned only when its source is
            # an HMB participant's exact ``output`` port. Foreign/manual text
            # sources remain user-owned and are preserved by _clear_hmb_route.
            ("prompt", "output"),
            # Legacy hidden Agent/Prompt routes are removed during migration.
            ("SHOT_PROMPT_IN", "output"),
            ("SHOT_IMAGE_IN", "SHOT_IMAGE_OUT"),
            ("SHOT_VIDEO_IN", "SHOT_VIDEO_OUT"),
            # Current direct Shot-source routes.
            ("SHOT_ASSET_IN", "SHOT_ASSET_OUT"),
            ("SHOT_PICKER_IN", "SHOT_PICKER_OUT"),
            ("SHOT_FINISH_LOOK_IN", "SHOT_FINISH_LOOK_OUT"),
        )
    elif subscription.kind == KIND_FINISH_LOOK:
        # Migration cleanup only: Video Tools now lives inside VideoPicker.
        # Keep recognizing the retired HMB edge in saved workflows without
        # claiming a foreign/manual source on this former hidden input.
        routes = (("SHOT_PICKER_IN", "SHOT_PICKER_OUT"),)
        subscriptions = {
            name: item
            for name, item in subscriptions.items()
            if item.kind == KIND_VIDEO_PICKER
        }
    elif subscription.kind == KIND_COLOR_LUT:
        routes = (("COLOR_LUT_SOURCE_IN", "HMB_GENERATED_VIDEO_SOURCE"),)
        subscriptions = {
            name: item for name, item in subscriptions.items()
            if item.kind == KIND_SEEDANCE
        }
    else:
        routes = ()

    changed = 0
    failures: list[str] = []
    for target_parameter, source_parameter in routes:
        removed, detail = _clear_hmb_route(
            subscription.node,
            target_parameter,
            subscriptions,
            source_parameter=source_parameter,
        )
        changed += removed
        if detail.startswith("unable"):
            failures.append(detail)
    # The optional downstream finisher must not invalidate generation when a
    # stale finishing edge cannot be removed. Its own reconciliation reports
    # that failure on the LUT node and refuses source hydration.
    return changed, [] if subscription.kind == KIND_COLOR_LUT else failures


def _reject_duplicate_prompt_selection(node: Any) -> bool:
    """Ask a Prompt to return to Only while preserving its remote catalog.

    New Prompt implementations expose the narrow callback below.  Older nodes
    remain safe: their hidden managed edges are still removed and the duplicate
    group is excluded from route creation, but no broad catalog clear is used.
    """

    callback = getattr(node, "_hmb_reject_duplicate_shot_selection", None)
    if not callable(callback):
        return False
    try:
        callback("duplicate_prompt_shot")
        _mark_authoritative(node)
    except Exception:
        return False
    current = _subscription_for(node)
    return current is not None and not current.enabled


def _reject_duplicate_agent_selection(node: Any) -> bool:
    """Return a non-owner Agent to Only without discarding its Shot catalog."""

    callback = getattr(node, "_hmb_reject_duplicate_shot_selection", None)
    if not callable(callback):
        return False
    try:
        callback("duplicate_agent_shot")
        _mark_authoritative(node)
    except Exception:
        return False
    current = _subscription_for(node)
    return current is not None and not current.enabled


def _reject_duplicate_finish_look_selection(node: Any) -> bool:
    """Return a duplicate Finish Look claimant to Only."""

    callback = getattr(node, "_hmb_reject_duplicate_shot_selection", None)
    if not callable(callback):
        return False
    try:
        callback("duplicate_finish_look_shot")
        _mark_authoritative(node)
    except Exception:
        return False
    current = _subscription_for(node)
    return current is not None and not current.enabled


def _single(
    subscriptions: Iterable[ShotSubscription],
    *,
    kind: str,
    channel_uuid: str,
    shot_uuid: str = "",
) -> tuple[ShotSubscription | None, bool]:
    subscriptions = tuple(subscriptions)
    matches = [
        item
        for item in subscriptions
        if item.enabled
        and item.kind == kind
        and item.channel_uuid == channel_uuid
        and (not shot_uuid or item.shot_uuid == shot_uuid)
        and (kind not in {KIND_PROMPT, KIND_AGENT, KIND_FINISH_LOOK} or not _is_shot_manager(item.node))
    ]
    if matches or kind not in {KIND_PROMPT, KIND_AGENT, KIND_FINISH_LOOK} or not shot_uuid:
        return (matches[0] if len(matches) == 1 else None), len(matches) > 1
    # A manager is an explicit multi-Shot participant, not its UI's selected
    # legacy subscription. Never let a manager steal an established legacy
    # owner, or choose between two managers by name/registration order.
    seen: set[int] = set()
    for item in subscriptions:
        if item.kind != kind or id(item.node) in seen:
            continue
        seen.add(id(item.node))
        declared_rows = _manager_shot_subscriptions(item.node, kind)
        if (kind == KIND_FINISH_LOOK and _is_shot_manager(item.node)
                and item.enabled and item.channel_uuid == channel_uuid and not declared_rows):
            # An invalid connected manager is not an absent optional look.
            # Keep a visible routing error instead of silently rendering bare.
            return None, True
        for declared in declared_rows:
            if declared.channel_uuid == channel_uuid and declared.shot_uuid == shot_uuid:
                matches.append(declared)
    if kind == KIND_AGENT and matches:
        prompt, duplicate = _single(subscriptions, kind=KIND_PROMPT,
                                    channel_uuid=channel_uuid, shot_uuid=shot_uuid)
        # A single manager edge cannot aggregate several independent legacy
        # Prompts. Those existing chains remain entirely legacy-owned.
        if duplicate or prompt is None or not _is_shot_manager(prompt.node):
            return None, duplicate
    return (matches[0] if len(matches) == 1 else None), len(matches) > 1


def _manager_prompt_for_agent(
    agent: ShotSubscription, subscriptions: Iterable[ShotSubscription],
) -> tuple[ShotSubscription | None, bool]:
    """Find one canonical Prompt manager for the manager's shared dependency."""
    rows = _manager_shot_subscriptions(agent.node, KIND_AGENT)
    if not rows:
        return None, False
    candidates: dict[int, ShotSubscription] = {}
    subscriptions = tuple(subscriptions)
    for row in rows:
        prompt, duplicate = _single(subscriptions, kind=KIND_PROMPT,
                                    channel_uuid=row.channel_uuid, shot_uuid=row.shot_uuid)
        if duplicate:
            return None, True
        if prompt is None or not _is_shot_manager(prompt.node):
            continue
        if (prompt.shot_number, prompt.shot_name) != (row.shot_number, row.shot_name):
            return None, False
        candidates[id(prompt.node)] = prompt
    return (next(iter(candidates.values())) if len(candidates) == 1 else None), len(candidates) > 1


def _agent_for_target(
    target: ShotSubscription, subscriptions: Iterable[ShotSubscription],
) -> tuple[ShotSubscription | None, bool]:
    """Honor a Generator's exact established manager edge when several exist.

    Multiple Agent instances may be loaded and may manage the same catalog.
    A single proven output edge selects the established owner for this target;
    a new unbound target still requires an unambiguous owner. Legacy exact
    ownership and foreign/manual prompt connections retain their old rules.
    """
    subscriptions = tuple(subscriptions)
    selected, duplicate = _single(subscriptions, kind=KIND_AGENT,
                                  channel_uuid=target.channel_uuid, shot_uuid=target.shot_uuid)
    if not duplicate:
        return selected, False
    if any(item.kind == KIND_AGENT and item.enabled and not _is_shot_manager(item.node)
           and item.channel_uuid == target.channel_uuid and item.shot_uuid == target.shot_uuid
           for item in subscriptions):
        return None, True
    prompt, prompt_duplicate = _single(subscriptions, kind=KIND_PROMPT,
        channel_uuid=target.channel_uuid, shot_uuid=target.shot_uuid)
    if prompt_duplicate or prompt is None or not _is_shot_manager(prompt.node):
        return None, True
    incoming = [edge for edge in _incoming_connections(target.node)
                if str(getattr(edge, "target_parameter_name", "")) == "prompt"]
    if len(incoming) != 1 or str(getattr(incoming[0], "source_parameter_name", "")) != "output":
        return None, True
    name = str(getattr(incoming[0], "source_node_name", ""))
    for item in subscriptions:
        if item.kind != KIND_AGENT or item.node_name != name:
            continue
        for declared in _manager_shot_subscriptions(item.node, KIND_AGENT):
            if (declared.channel_uuid == target.channel_uuid and declared.shot_uuid == target.shot_uuid
                    and (declared.shot_number, declared.shot_name) == (target.shot_number, target.shot_name)):
                return declared, False
    return None, True


def _finish_route_has_invalid_owner(
    target: ShotSubscription, selected: ShotSubscription | None,
    subscriptions: Mapping[str, ShotSubscription], nodes: Iterable[Any], rejected: set[int],
) -> bool:
    """A connected Finish manager cannot become an absent optional look.

    Retain the exact edge on failure so a second Run cannot bypass the same
    error. Legacy explicit Only transitions keep their existing behavior.
    """
    incoming = [edge for edge in _incoming_connections(target.node)
                if str(getattr(edge, "target_parameter_name", "")) == "SHOT_FINISH_LOOK_IN"
                and str(getattr(edge, "source_parameter_name", "")) == "SHOT_FINISH_LOOK_OUT"]
    raw_by_name = {str(getattr(node, "name", "")): node for node in nodes}
    for edge in incoming:
        name = str(getattr(edge, "source_node_name", ""))
        source = raw_by_name.get(name)
        known = subscriptions.get(name)
        metadata = getattr(source, "metadata", {})
        unknown_manager = False
        try:
            manager_api = getattr(source, "_hmb_shot_manager_enabled", None)
            manager_flag = manager_api() if callable(manager_api) else False
            unknown_manager = type(manager_flag) is not bool
        except Exception:
            manager_flag, unknown_manager = False, True
        is_finish = (known is not None and known.kind == KIND_FINISH_LOOK
                     or isinstance(metadata, dict) and metadata.get("library") == "HMB_GP_Production"
                     and metadata.get("node_type") == "HMBFinishLookLibrary")
        protected = (source is not None and (manager_flag is True or unknown_manager
                     or id(source) in rejected or is_finish and known is None))
        if protected and (unknown_manager or len(incoming) != 1 or selected is None or selected.node is not source
                          or id(source) in rejected):
            return True
    return False


def _subscription_is_authoritative(subscription: ShotSubscription) -> bool:
    fingerprint = (
        subscription.kind,
        subscription.enabled,
        subscription.channel_uuid,
        subscription.shot_uuid,
    )
    with _ROUTING_LOCK:
        return _AUTHORITATIVE_FINGERPRINTS.get(subscription.node) == fingerprint


def _subscription_requires_authority(subscription: ShotSubscription) -> bool:
    # ImageAsset never has an Only mode, so even its constructor-default
    # channel can invalidate every downstream subscriber if treated as final.
    # Sound consumes the catalog. Its optional saved state must not block
    # ImageAsset -> VideoPicker -> Prompt catalog discovery.
    if subscription.kind == KIND_SOUND:
        return False
    # Disabled blank recipients are legitimate standalone/waiting nodes and do
    # not need to delay an unrelated Shot chain.
    return bool(
        subscription.kind == KIND_IMAGE_ASSET
        or subscription.enabled
        or subscription.channel_uuid
        or subscription.shot_uuid
    )


def _image_catalog_route_shape(source, snapshot, participants, nodes):
    """Identify an unchanged, registered graph for compact-catalog-only delivery."""
    from _hmb_connection_management import is_detached, target_has_suspended_role
    try:
        edges = source.workflow.flows.connections.connections
        if not isinstance(edges, dict) or any(is_detached(item) or target_has_suspended_role(item) for item in nodes):
            return None
        state = source._selected_routing_state()
        members = tuple((id(item), item.name) for item in nodes)
        wires = tuple((key, id(edge), id(edge.source_node), edge.source_parameter.name,
                       id(edge.target_node), edge.target_parameter.name) for key, edge in edges.items())
        bindings = tuple((id(part.node), part.kind, part.enabled, part.channel_uuid, part.shot_uuid,
                          part.shot_number, part.shot_name) for part in participants)
        slots = tuple((slot["shot_uuid"], slot["number"], slot["name"]) for slot in snapshot["shots"])
        # A completed result changes LUT eligibility even if the Shot selector
        # did not move. Consult the same source contract as full reconciliation.
        lut = any(part.kind == KIND_COLOR_LUT for part in participants)
        generator_state = tuple((_seedance_execution_mode(part.node),
            _lut_generator_state(part.node) if lut else None)
            for part in participants if part.kind == KIND_SEEDANCE)
        return (members, wires, bindings, slots, snapshot["publisher_instance_uuid"], snapshot["channel_uuid"],
                state.get("project_uid"), state.get("project_root"), state.get("catalog_root"),
                copy.deepcopy(state.get("shot_hierarchy")), generator_state)
    except Exception:
        # Runtime doubles and older engines continue through the normal full pass.
        return None


@hmb_binding_mutation
def reconcile_shot_routing(
    node: Any,
    *,
    _allow_unready_cleanup: bool = False,
) -> dict[str, Any]:
    """Reconcile all automatic Shot edges in ``node``'s current flow.

    The function is deliberately idempotent and re-entry guarded.  It performs
    no work for unregistered constructor instances or for old workflows whose
    nodes have not opted into Shot routing.
    """

    from _hmb_connection_management import transaction_active, relationship_suspended, target_has_suspended_role
    if transaction_active():
        return {"ok": True, "code": "connection_management", "changed": 0}
    flow_name, nodes = _same_flow_nodes(node)
    if not flow_name:
        return {"ok": True, "code": "not_registered", "changed": 0}

    blockage = _flow_migration_blockage(flow_name)
    if blockage is not None:
        return _migration_blocked_result(blockage)
    if _flow_migration_is_pending(flow_name):
        return {"ok": True, "code": "hydration_pending", "changed": 0}

    # Constructor-side helpers can call the reconciler before NodeManager owns
    # the object.  Only a registered caller may publish authoritative state.
    if not bool(getattr(node, "_hmb_node_deleted", False)):
        _mark_authoritative(node)

    with _claim_routing_flow(flow_name) as claimed:
        if not claimed:
            return {"ok": True, "code": "reentrant", "changed": 0}
        # A second thread may have waited for a pass that began before its
        # state mutation. Re-read the retained flow only after it owns the
        # same-flow gate so that its pass observes the newest nodes and values.
        current_flow_name, nodes = _same_flow_nodes(node)
        if not current_flow_name:
            return {"ok": True, "code": "not_registered", "changed": 0}
        if current_flow_name != flow_name:
            # Never mutate a newly moved flow while holding the old flow's
            # gate. Host move/registration hooks will reconcile the new owner.
            return {"ok": True, "code": "flow_changed", "changed": 0}
        previous_incoming_cache = getattr(
            _ROUTING_PASS_LOCAL, "incoming_by_node", None
        )
        _ROUTING_PASS_LOCAL.incoming_by_node = {}
        try:
            values = [item for item in (_subscription_for(value) for value in nodes) if item is not None]
            by_name = {item.node_name: item for item in values}
            changed = 0
            failures: list[str] = []
            catalog_rejected_node_ids: set[int] = set()
            missing_manager_prompts = 0
            duplicate_prompt_conflict = False

            # Workflow files create every node first and replay serialized
            # values later.  Never let one hydrated Prompt observe a temporary
            # Image channel and erase its saved Shot selection.  The last
            # authoritative participant generation performs the full pass.
            if not _allow_unready_cleanup:
                waiting = [
                    item.node_name
                    for item in values
                    if _subscription_requires_authority(item)
                    and not _subscription_is_authoritative(item)
                ]
                if waiting:
                    return _ReconcileResult(
                        {
                            "ok": True,
                            "code": "hydration_pending",
                            "changed": 0,
                            "waiting": tuple(waiting),
                        },
                        covered_node_ids=(id(value) for value in nodes),
                    )

            # Restored recipients may carry a later accepted numeric cursor
            # than an older source document persisted. Wait until every exact
            # participant has finished durable hydration before asking the live
            # publisher to rebuild its own content in a fresh output epoch.
            # Saved recipient catalogs never become source authority here.
            for item in values:
                if (_allow_unready_cleanup or item.kind != KIND_IMAGE_ASSET
                        or not bool(getattr(item.node, "_hmb_publication_cursor_restore_pending", False))):
                    continue
                restore_cursor = getattr(item.node, "_hmb_restore_publication_cursor", None)
                if callable(restore_cursor):
                    try:
                        restore_cursor()
                    except Exception as exc:
                        return _ReconcileResult(
                            {"ok": False, "code": "incomplete", "changed": 0,
                             "failures": (f"{item.node_name}: publication_cursor_restore: {exc}",)},
                            covered_node_ids=(id(value) for value in nodes),
                        )

            # Video Tools migrated into VideoPicker; Finish Look no longer
            # consumes Picker media. Retire the former automatic dependency
            # for enabled and Only nodes alike, after workflow hydration is
            # complete. Exact HMB Picker handles are owned by the router;
            # foreign inputs and every other Finish connection remain intact.
            picker_subscriptions = {
                name: item
                for name, item in by_name.items()
                if item.kind == KIND_VIDEO_PICKER
            }
            for recipient in values:
                if recipient.kind != KIND_FINISH_LOOK:
                    continue
                removed, detail = _clear_hmb_route(
                    recipient.node,
                    "SHOT_PICKER_IN",
                    picker_subscriptions,
                    source_parameter="SHOT_PICKER_OUT",
                )
                changed += removed
                if detail.startswith("unable"):
                    failures.append(f"{recipient.node_name}: {detail}")
                elif removed and not any(
                    str(getattr(edge, "target_parameter_name", ""))
                    == "SHOT_PICKER_IN"
                    for edge in _incoming_connections(recipient.node)
                ):
                    clear_projection = getattr(
                        recipient.node,
                        "_hmb_clear_picker_source_projection",
                        None,
                    )
                    if callable(clear_projection):
                        try:
                            clear_projection(
                                "video_tools_moved_to_picker",
                                "Video Tools is available in VideoPicker expanded mode.",
                            )
                        except Exception:
                            pass

            # Compact catalog reconciliation occurs before edge changes so the
            # participant UI can update names without storing media payloads.
            all_image_sources = [
                item for item in values if item.kind == KIND_IMAGE_ASSET
            ]
            image_sources = [item for item in all_image_sources if item.enabled]
            image_sources_by_channel: dict[str, list[ShotSubscription]] = {}
            for source in image_sources:
                image_sources_by_channel.setdefault(source.channel_uuid, []).append(source)
            known_image_channels = {
                item.channel_uuid for item in all_image_sources if item.channel_uuid
            }

            def standalone_picker_catalogs_for(
                subscriptions: Iterable[ShotSubscription],
            ) -> list[tuple[ShotSubscription, dict[str, Any]]]:
                catalogs: list[tuple[ShotSubscription, dict[str, Any]]] = []
                if image_sources:
                    return catalogs
                for candidate in subscriptions:
                    if candidate.kind != KIND_VIDEO_PICKER or not candidate.enabled:
                        continue
                    getter = getattr(
                        candidate.node,
                        "_hmb_standalone_shot_routing_catalog",
                        None,
                    )
                    if not callable(getter):
                        continue
                    try:
                        catalog = getter()
                    except Exception:
                        continue
                    if (
                        not isinstance(catalog, dict)
                        or catalog.get("schema") != "hmb-shot-routing-catalog"
                        or catalog.get("version") != 1
                        or _clean(catalog.get("channel_uuid"), 128)
                        != candidate.channel_uuid
                        or not isinstance(catalog.get("shots"), list)
                        or not catalog["shots"]
                    ):
                        continue
                    catalogs.append((candidate, catalog))
                return catalogs

            standalone_picker_catalogs = standalone_picker_catalogs_for(values)
            standalone_picker_channels = {
                source.channel_uuid for source, _catalog in standalone_picker_catalogs
            }

            # A removed/reloaded ImageAsset used to leave its former channel
            # UUID in every subscriber.  A newly created publisher then looked
            # foreign forever, while old hidden edges could keep invalidating
            # the graph.  Picker, Prompt and Agent may return to their explicit
            # ``Only`` state. Seedance also has a genuine prompt-only mode, and
            # may additionally use a standalone VideoPicker catalog when no
            # ImageAsset publisher exists.
            for recipient in tuple(values):
                if recipient.kind == KIND_IMAGE_ASSET:
                    continue
                if target_has_suspended_role(recipient.node, "image_asset"):
                    continue  # A detached authority is intent, not orphan loss.
                publisher_available = bool(
                    recipient.channel_uuid in known_image_channels
                    or (
                        recipient.kind in {KIND_VIDEO_PICKER, KIND_SEEDANCE, KIND_COLOR_LUT}
                        and recipient.channel_uuid in standalone_picker_channels
                    )
                )
                orphaned = bool(
                    recipient.enabled
                    and not publisher_available
                )
                stale_disabled_channel = bool(
                    not recipient.enabled
                    and recipient.channel_uuid
                    and recipient.channel_uuid not in known_image_channels
                )
                ambiguous_blank = bool(
                    not recipient.enabled and len(image_sources) != 1
                )
                if not orphaned and not stale_disabled_channel and not ambiguous_blank:
                    continue
                if orphaned or recipient.kind == KIND_SEEDANCE:
                    removed, clear_failures = _clear_remote_edges(
                        recipient, by_name
                    )
                    changed += removed
                    failures.extend(
                        f"{recipient.node_name}: {detail}"
                        for detail in clear_failures
                    )
                if recipient.kind == KIND_SEEDANCE:
                    # Seedance has a real prompt-only mode.  Removing managed
                    # edges without clearing its durable Shot quartet produced a
                    # false "Only" status while execution still tried the
                    # orphaned channel.  Clear the catalog first; the node-owned
                    # callback preserves the manual public prompt.
                    _clear_remote_catalog(
                        recipient.node,
                        "publisher_unavailable" if not image_sources else "channel_replaced",
                        subscription=recipient,
                    )
                    waiting_for_shot = _seedance_execution_mode(recipient.node) == "waiting"
                    _notify_status(
                        recipient.node,
                        ok=not waiting_for_shot,
                        code="remote_waiting" if waiting_for_shot else "only",
                        details=("The requested Shot publisher is unavailable; its exact identity is retained."
                                 if waiting_for_shot
                                 else "No media Shot publisher is active; prompt-only mode is available."),
                    )
                    continue
                if (
                    recipient.kind == KIND_VIDEO_PICKER
                    and orphaned
                    and len(image_sources) == 1
                ):
                    # Preserve the retired channel long enough for the narrow
                    # replacement callback to prove and atomically migrate the
                    # Picker's workspaces.  Clearing it here would erase the
                    # only evidence that distinguishes replacement from an
                    # ordinary new catalog and could delete owned media.
                    _notify_status(
                        recipient.node,
                        ok=False,
                        code="publisher_rebinding",
                        details="A sole ImageAsset replacement is being verified.",
                    )
                    continue
                _clear_remote_catalog(
                    recipient.node,
                    "publisher_unavailable" if not image_sources else "channel_replaced",
                    subscription=recipient,
                )
                _notify_status(
                    recipient.node,
                    ok=True,
                    code="only",
                    details="Remote Shot publisher is unavailable; local-only mode is active.",
                )

            # Catalog-clear callbacks can change the durable subscription.
            # Re-read before deciding which publisher may advertise options.
            values = [
                item
                for item in (_subscription_for(value) for value in nodes)
                if item is not None
            ]
            by_name = {item.node_name: item for item in values}
            image_sources = [
                item
                for item in values
                if item.kind == KIND_IMAGE_ASSET and item.enabled
            ]
            image_sources_by_channel = {}
            for source in image_sources:
                image_sources_by_channel.setdefault(source.channel_uuid, []).append(source)
            standalone_picker_catalogs = standalone_picker_catalogs_for(values)
            unique_image_sources = [
                group[0] for group in image_sources_by_channel.values() if len(group) == 1
            ]
            pre_catalog_values = tuple(values)
            pre_catalog_by_name = dict(by_name)
            media_publisher = unique_image_sources[0].node if len(image_sources) == len(unique_image_sources) == 1 else None
            media_catalog = None
            # A Prompt may synchronously resolve both exact publishers from
            # inside its compact-catalog callback.  Deliver the same ImageAsset
            # generation to VideoPicker first so a Shot add/rename/delete can
            # never make Prompt compare new ImageAsset metadata with an older
            # Picker snapshot merely because of arbitrary flow iteration
            # order.  UUID/name ordering keeps peers of the same kind stable.
            catalog_recipients = sorted(
                values,
                key=lambda item: (
                    {
                        KIND_VIDEO_PICKER: 0,
                        KIND_FINISH_LOOK: 1,
                        KIND_PROMPT: 2,
                        KIND_AGENT: 3,
                        KIND_SEEDANCE: 4,
                        KIND_IMAGE_ASSET: 5,
                    }.get(item.kind, 6),
                    item.node_name,
                ),
            )
            pending_catalogs = {
                id(owner) for owner in nodes if not getattr(owner, "_hmb_node_deleted", False)
                and (getattr(owner, "_hmb_shot_retirement", None)
                     or getattr(owner, "_hmb_redistribution_token", None) is not None)
            }
            redistributing = node is media_publisher and not _allow_unready_cleanup and id(node) in pending_catalogs
            for source in unique_image_sources:
                snapshot_getter = getattr(source.node, "_hmb_shot_routing_catalog", None)
                if not callable(snapshot_getter):
                    continue
                try:
                    snapshot = snapshot_getter()
                except Exception:
                    continue
                if (
                    not isinstance(snapshot, dict)
                    or _clean(snapshot.get("channel_uuid"), 128)
                    != source.channel_uuid
                ):
                    continue
                retirement = getattr(source.node, "_hmb_shot_retirement", None)
                verifying = id(source.node) in pending_catalogs
                if verifying and not source.node._hmb_redistribution_matches(snapshot):
                    failures.append("Shot redistribution received a stale ImageAsset catalog.")
                    continue
                retired = frozenset()
                if retirement:
                    # Never retire a live owner during an old or rolled-back publication.
                    shots = snapshot.get("shots")
                    if (retirement[0] != source.channel_uuid or not isinstance(shots, list) or not shots
                            or any(not isinstance(s, dict) or not s.get("shot_uuid")
                                   or s["shot_uuid"] in retirement[1] for s in shots)):
                        continue
                    retired = retirement[1]
                    # A rejected consumer can still own the old page on retry.
                    try:
                        assert_shots_retirable(source.node, source.channel_uuid, retired)
                    except Exception as exc:
                        failures.append(f"{source.node_name}: retirement_blocked: {_clean(exc, 256)}")
                        continue
                pending_catalogs.discard(id(source.node))
                if source.node is media_publisher:
                    media_catalog = snapshot
                for recipient in catalog_recipients:
                    if recipient.node is source.node:
                        continue
                    if relationship_suspended(source.node, recipient.node):
                        continue
                    retire = getattr(recipient.node, "_hmb_retire_shots", None) if retired else None
                    if callable(retire) and recipient.kind == KIND_SEEDANCE:
                        # A Generator waiting for an exact removed UUID would
                        # otherwise never accept a catalog without that UUID.
                        try:
                            retire(source.channel_uuid, retired, catalog=snapshot)
                        except Exception as exc:
                            catalog_rejected_node_ids.add(id(recipient.node))
                            failures.append(f"{recipient.node_name}: retirement_failed: {_clean(exc, 256)}")
                            continue
                    if (recipient.kind == KIND_SEEDANCE
                            and not _seedance_catalog_allowed(recipient.node, snapshot)):
                        continue
                    orphan_replacement = False
                    suspended = getattr(recipient.node, "_hmb_suspended_shot_identity", None)
                    if (recipient.kind == KIND_SEEDANCE and not recipient.enabled
                            and _seedance_execution_mode(recipient.node) != "only"
                            and isinstance(suspended, dict)
                            and suspended.get("channel_uuid") != source.channel_uuid
                            and len(image_sources) == 1):
                        orphan_replacement = True
                    if recipient.channel_uuid and recipient.channel_uuid != source.channel_uuid:
                        orphan_replacement = bool(
                            recipient.kind in {KIND_VIDEO_PICKER, KIND_SEEDANCE, KIND_COLOR_LUT}
                            and recipient.channel_uuid not in {
                                item.channel_uuid for item in image_sources
                            }
                            and len(image_sources) == 1
                        )
                        if not orphan_replacement:
                            continue
                    # An unconfigured subscriber may discover the available
                    # catalog only when the flow has one unambiguous
                    # ImageAsset publisher. A freshly registered Prompt may
                    # adopt the publisher's active Shot through its guarded
                    # one-shot hook; hydrated/saved Prompts keep their stored
                    # selection. Picker and Agent otherwise retain their own
                    # subscription. Seedance's node-owned callback separates
                    # explicit Only choices from fresh automatic discovery.
                    if not recipient.channel_uuid and len(image_sources) != 1:
                        continue
                    if recipient.kind == KIND_PROMPT and not recipient.channel_uuid:
                        prepare_initial = getattr(
                            recipient.node,
                            "_hmb_prepare_initial_shot_selection",
                            None,
                        )
                        if callable(prepare_initial):
                            try:
                                live_values = [
                                    item
                                    for item in (
                                        _subscription_for(value)
                                        for value in nodes
                                    )
                                    if item is not None
                                ]
                                claimed_prompt_shots = {
                                    item.shot_uuid
                                    for item in live_values
                                    if item.kind == KIND_PROMPT
                                    and item.node is not recipient.node
                                    and item.enabled
                                    and item.channel_uuid == source.channel_uuid
                                }
                                available_prompt_shots = [
                                    item
                                    for item in snapshot.get("shots", [])
                                    if isinstance(item, dict)
                                    and _clean(item.get("shot_uuid"), 128)
                                    not in claimed_prompt_shots
                                ]
                                preferred_prompt = next(
                                    (
                                        item
                                        for item in available_prompt_shots
                                        if _clean(item.get("shot_uuid"), 128)
                                        == source.shot_uuid
                                    ),
                                    available_prompt_shots[0]
                                    if available_prompt_shots
                                    else {},
                                )
                                prepare_initial(
                                    _clean(
                                        preferred_prompt.get("shot_uuid"),
                                        128,
                                    )
                                )
                            except Exception:
                                pass
                    if recipient.kind == KIND_COLOR_LUT and not recipient.channel_uuid:
                        prepare_initial = getattr(recipient.node, "_hmb_prepare_initial_shot_selection", None)
                        if callable(prepare_initial):
                            prepare_initial(source.shot_uuid)
                    if recipient.kind == KIND_FINISH_LOOK and not recipient.channel_uuid:
                        prepare_initial = getattr(
                            recipient.node,
                            "_hmb_prepare_initial_shot_selection",
                            None,
                        )
                        if callable(prepare_initial):
                            try:
                                live_values = [
                                    item
                                    for item in (
                                        _subscription_for(value)
                                        for value in nodes
                                    )
                                    if item is not None
                                ]
                                claimed_finish_shots = {
                                    item.shot_uuid
                                    for item in live_values
                                    if item.kind == KIND_FINISH_LOOK
                                    and item.node is not recipient.node
                                    and item.enabled
                                    and item.channel_uuid == source.channel_uuid
                                }
                                available_finish_shots = [
                                    item
                                    for item in snapshot.get("shots", [])
                                    if isinstance(item, dict)
                                    and _clean(item.get("shot_uuid"), 128)
                                    not in claimed_finish_shots
                                ]
                                preferred_finish = next(
                                    (
                                        item
                                        for item in available_finish_shots
                                        if _clean(item.get("shot_uuid"), 128)
                                        == source.shot_uuid
                                    ),
                                    available_finish_shots[0]
                                    if available_finish_shots
                                    else {},
                                )
                                prepare_initial(
                                    _clean(preferred_finish.get("shot_uuid"), 128)
                                )
                            except Exception:
                                pass
                    if (recipient.kind == KIND_AGENT and not recipient.channel_uuid
                            and not callable(getattr(recipient.node, "_hmb_shot_manager_enabled", None))):
                        # A newly added Agent follows one already-selected,
                        # unclaimed Prompt Shot immediately. Multiple possible
                        # Prompt targets remain explicit/ambiguous and keep the
                        # Agent in Only rather than guessing by node order.
                        live_values = [
                            item
                            for item in (
                                _subscription_for(value) for value in nodes
                            )
                            if item is not None
                        ]
                        claimed_agent_shots = {
                            item.shot_uuid
                            for item in live_values
                            if item.kind == KIND_AGENT
                            and item.node is not recipient.node
                            and item.enabled
                            and item.channel_uuid == source.channel_uuid
                        }
                        prompt_candidates = [
                            item
                            for item in live_values
                            if item.kind == KIND_PROMPT
                            and item.enabled
                            and item.channel_uuid == source.channel_uuid
                            and item.shot_uuid not in claimed_agent_shots
                        ]
                        if len(prompt_candidates) == 1:
                            prepare_initial = getattr(
                                recipient.node,
                                "_hmb_prepare_initial_shot_selection",
                                None,
                            )
                            if callable(prepare_initial):
                                try:
                                    prepare_initial(prompt_candidates[0].shot_uuid)
                                except Exception:
                                    pass
                    callback = getattr(
                        recipient.node,
                        (
                            "_hmb_reconcile_replacement_shot_routing"
                            if orphan_replacement
                            else "_hmb_reconcile_shot_routing"
                        ),
                        None,
                    )
                    if verifying and not callable(callback):
                        failures.append(f"{recipient.node_name}: catalog callback unavailable")
                        continue
                    if callable(callback):
                        try:
                            basket_callback = (
                                getattr(recipient.node, "_hmb_reconcile_basket_shot_routing", None)
                                if recipient.kind == KIND_SEEDANCE and not orphan_replacement else None
                            )
                            if not callable(basket_callback) or not basket_callback(source.node, snapshot):
                                callback(snapshot)
                            if verifying and not _accepted_redistribution(recipient, snapshot):
                                raise ValueError("Shot recipient did not accept the current catalog.")
                            if callable(retire) and recipient.kind != KIND_SEEDANCE:
                                retire(source.channel_uuid, retired)
                            _mark_authoritative(recipient.node)
                        except Exception as exc:
                            # Stale generations and same-generation hash
                            # conflicts are recipient contract failures, not a
                            # best-effort UI refresh. Keep that participant out
                            # of this pass so no old subscription can be marked
                            # ready or receive a newly managed edge.
                            detail = _clean(exc, 256) or exc.__class__.__name__
                            catalog_rejected_node_ids.add(id(recipient.node))
                            if recipient.kind != KIND_COLOR_LUT or verifying:
                                failures.append(
                                    f"{recipient.node_name}: catalog_rejected: {detail}"
                                )
                            _notify_status(
                                recipient.node,
                                ok=False,
                                code="catalog_rejected",
                                details=detail,
                            )

                # Analysis reads the catalog directly, without a routing subscription.
                if retired:
                    for node_owner in nodes:
                        if (not callable(getattr(node_owner, "_hmb_analysis_delivery_token", None))
                                or getattr(node_owner, "_hmb_node_deleted", False)
                                or relationship_suspended(source.node, node_owner)):
                            continue
                        retire = getattr(node_owner, "_hmb_retire_shots", None)
                        if callable(retire):
                            try:
                                retire(source.channel_uuid, retired)
                            except Exception as exc:
                                failures.append(f"Analysis: retirement_failed: {_clean(exc, 256)}")

            if pending_catalogs:
                failures.append("Shot redistribution did not receive the current ImageAsset catalog.")

            # With no ImageAsset, one standalone VideoPicker is a bounded Shot
            # publisher for Seedance only. Prompt/Agent continue to use
            # ImageAsset as their catalog authority.
            if not image_sources and len(standalone_picker_catalogs) == 1:
                source, snapshot = standalone_picker_catalogs[0]
                for recipient in catalog_recipients:
                    if recipient.kind not in {KIND_SEEDANCE, KIND_COLOR_LUT}:
                        continue
                    if relationship_suspended(source.node, recipient.node):
                        continue
                    if (recipient.kind == KIND_SEEDANCE
                            and not _seedance_catalog_allowed(recipient.node, snapshot)):
                        continue
                    suspended = getattr(recipient.node, "_hmb_suspended_shot_identity", None)
                    if (recipient.kind == KIND_SEEDANCE
                            and _seedance_execution_mode(recipient.node) != "only"
                            and isinstance(suspended, dict)
                            and suspended.get("channel_uuid") != source.channel_uuid):
                        continue
                    replacement = bool(
                        recipient.channel_uuid
                        and recipient.channel_uuid != source.channel_uuid
                    )
                    callback = getattr(
                        recipient.node,
                        (
                            "_hmb_reconcile_replacement_shot_routing"
                            if replacement
                            else "_hmb_reconcile_shot_routing"
                        ),
                        None,
                    )
                    if not callable(callback):
                        continue
                    try:
                        callback(snapshot)
                        _mark_authoritative(recipient.node)
                    except Exception as exc:
                        detail = _clean(exc, 256) or exc.__class__.__name__
                        catalog_rejected_node_ids.add(id(recipient.node))
                        if recipient.kind != KIND_COLOR_LUT:
                            failures.append(
                                f"{recipient.node_name}: catalog_rejected: {detail}"
                            )
                        _notify_status(
                            recipient.node,
                            ok=False,
                            code="catalog_rejected",
                            details=detail,
                        )

            # A catalog callback can invalidate a selected Shot after the
            # publisher deletes it.  Remove the old remote-owned edges while
            # the previous subscription still proves their ownership.  Blank
            # discovery callbacks must never remove a user's manual legacy
            # connection, so only an enabled -> disabled transition qualifies.
            values = [
                item
                for item in (_subscription_for(value) for value in nodes)
                if item is not None
            ]
            by_name = {item.node_name: item for item in values}
            post_catalog_by_name = {item.node_name: item for item in values}
            # All recipients have received the new generation through their usual
            # catalog callbacks. A media revision alone cannot change the wires
            # of an already verified graph. Compare physical identities again
            # after callbacks so a repaired or replaced binding takes a full pass.
            media_route = None
            if media_catalog is not None and not failures and not changed and not catalog_rejected_node_ids:
                media_route = _image_catalog_route_shape(media_publisher, media_catalog, values, nodes)
                previous = getattr(media_publisher, "_hmb_verified_media_catalog_route", None)
                generation = media_catalog.get("generation")
                if (node is media_publisher and not _allow_unready_cleanup and media_route is not None
                        and isinstance(previous, tuple) and isinstance(generation, int)
                        and generation > previous[0] and media_route == previous[1]):
                    media_publisher._hmb_verified_media_catalog_route = (generation, media_route)
                    return _ReconcileResult({"ok": True, "code": "ready", "changed": 0, "failures": ()},
                                            covered_node_ids=(id(value) for value in nodes))
            if media_publisher is not None:
                media_publisher._hmb_verified_media_catalog_route = None
            for rejected in tuple(values):
                if id(rejected.node) not in catalog_rejected_node_ids:
                    continue
                removed, clear_failures = _clear_remote_edges(
                    rejected, by_name
                )
                changed += removed
                failures.extend(
                    f"{rejected.node_name}: {detail}"
                    for detail in clear_failures
                )
            for previous in pre_catalog_values:
                if previous.kind == KIND_IMAGE_ASSET or not previous.enabled:
                    continue
                current = post_catalog_by_name.get(previous.node_name)
                if current is not None and current.enabled:
                    continue
                removed, clear_failures = _clear_remote_edges(
                    previous, pre_catalog_by_name
                )
                changed += removed
                failures.extend(
                    f"{previous.node_name}: {detail}"
                    for detail in clear_failures
                )

            # Explicitly choosing ``Only`` does not pass through a catalog
            # callback, so there is no enabled -> disabled snapshot above.
            # Prompt uses dedicated hidden remote inputs; clearing those exact
            # HMB edges is safe and prevents inactive upstream invalidations.
            # A disabled Seedance is Only or remote-waiting; its managed public
            # prompt and hidden media routes are likewise safe to clear.
            # Agent keeps public ``prompt`` exclusively for native Only mode;
            # only its dedicated hidden SHOT_PROMPT_IN route is managed here.
            for recipient in tuple(values):
                if recipient.enabled:
                    continue
                if recipient.kind not in {KIND_PROMPT, KIND_AGENT, KIND_SEEDANCE, KIND_COLOR_LUT}:
                    continue
                removed, clear_failures = _clear_remote_edges(
                    recipient, by_name
                )
                changed += removed
                failures.extend(
                    f"{recipient.node_name}: {detail}"
                    for detail in clear_failures
                )
                if recipient.kind == KIND_SEEDANCE:
                    # Publish the disconnected UI state only after retained
                    # mode has removed the real edge. Otherwise the widget
                    # would unhide a still-live cable during Shot -> Only.
                    waiting_for_shot = _seedance_execution_mode(recipient.node) == "waiting"
                    _notify_status(
                        recipient.node,
                        ok=not clear_failures and not waiting_for_shot,
                        code=("route_incomplete" if clear_failures else "remote_waiting"
                              if waiting_for_shot else "only"),
                        details=(
                            "The requested Shot is unavailable; Only has not been selected."
                            if not clear_failures and waiting_for_shot
                            else
                            "Only mode has no managed Agent prompt connection."
                            if not clear_failures
                            else "; ".join(clear_failures)
                        ),
                    )

            # One Prompt owns one Shot in one flow.  Never use node age/name as
            # an ownership guess.  A restored exact Prompt -> Agent edge may
            # prove one established owner; otherwise every duplicate claimant
            # returns to Only so the user can choose an available Shot again.
            prompt_groups: dict[tuple[str, str], list[ShotSubscription]] = {}
            for prompt in values:
                if (
                    prompt.kind == KIND_PROMPT
                    and prompt.enabled
                    and not _is_shot_manager(prompt.node)
                    and id(prompt.node) not in catalog_rejected_node_ids
                ):
                    prompt_groups.setdefault(
                        (prompt.channel_uuid, prompt.shot_uuid), []
                    ).append(prompt)
            for key, contenders in prompt_groups.items():
                if len(contenders) < 2:
                    continue
                contender_by_name = {
                    contender.node_name: contender for contender in contenders
                }
                established_names: set[str] = set()
                for agent in values:
                    if (
                        agent.kind != KIND_AGENT
                        or not agent.enabled
                        or (agent.channel_uuid, agent.shot_uuid) != key
                    ):
                        continue
                    established_names.update(
                        str(getattr(connection, "source_node_name", ""))
                        for connection in _incoming_connections(agent.node)
                        if str(getattr(connection, "target_parameter_name", ""))
                        == "SHOT_PROMPT_IN"
                        and str(getattr(connection, "source_parameter_name", ""))
                        == "PROMPT_OUT"
                        and str(getattr(connection, "source_node_name", ""))
                        in contender_by_name
                    )
                owner_name = (
                    next(iter(established_names))
                    if len(established_names) == 1
                    else ""
                )
                rejected_prompts = [
                    contender
                    for contender in contenders
                    if not owner_name or contender.node_name != owner_name
                ]
                for rejected_prompt in rejected_prompts:
                    removed, clear_failures = _clear_remote_edges(
                        rejected_prompt, by_name
                    )
                    changed += removed
                    failures.extend(
                        f"{rejected_prompt.node_name}: {detail}"
                        for detail in clear_failures
                    )
                    cleared_to_only = _reject_duplicate_prompt_selection(
                        rejected_prompt.node
                    )
                    detail = (
                        "duplicate Prompt Shot claim rejected; Only mode is active"
                        if cleared_to_only
                        else "duplicate Prompt Shot claim is ambiguous"
                    )
                    if not cleared_to_only or not owner_name:
                        duplicate_prompt_conflict = True
                        failures.append(
                            f"{rejected_prompt.node_name}: duplicate_prompt"
                        )
                    _notify_status(
                        rejected_prompt.node,
                        ok=bool(cleared_to_only and owner_name),
                        code=(
                            "only"
                            if cleared_to_only and owner_name
                            else "duplicate_prompt"
                        ),
                        details=detail,
                    )

            # Selection-rejection callbacks are deliberately non-recursive but
            # can change durable subscriptions.  Re-read before deciding which
            # Prompt inputs or downstream chain may be built.
            values = [
                item
                for item in (_subscription_for(value) for value in nodes)
                if item is not None
            ]
            by_name = {item.node_name: item for item in values}
            routable_values = [
                item
                for item in values
                if id(item.node) not in catalog_rejected_node_ids
            ]
            remaining_prompt_groups: dict[
                tuple[str, str], list[ShotSubscription]
            ] = {}
            for prompt in routable_values:
                if (prompt.kind == KIND_PROMPT and prompt.enabled
                        and not _is_shot_manager(prompt.node)):
                    remaining_prompt_groups.setdefault(
                        (prompt.channel_uuid, prompt.shot_uuid), []
                    ).append(prompt)
            unresolved_prompt_ids: set[int] = set()
            for contenders in remaining_prompt_groups.values():
                if len(contenders) < 2:
                    continue
                duplicate_prompt_conflict = True
                for contender in contenders:
                    unresolved_prompt_ids.add(id(contender.node))
                    removed, clear_failures = _clear_remote_edges(
                        contender, by_name
                    )
                    changed += removed
                    failures.extend(
                        f"{contender.node_name}: {detail}"
                        for detail in clear_failures
                    )
                    duplicate_failure = f"{contender.node_name}: duplicate_prompt"
                    if duplicate_failure not in failures:
                        failures.append(duplicate_failure)
                    _notify_status(
                        contender.node,
                        ok=False,
                        code="duplicate_prompt",
                        details=(
                            "Duplicate Prompt Shot ownership is ambiguous; "
                            "automatic routing is disabled."
                        ),
                    )

            # Agent ownership is also exactly 1:1 per Shot.  Never choose an
            # Agent merely because it was registered first.  A saved exact
            # Seedance.prompt <- Agent.output edge is the only admissible tie
            # breaker; it
            # preserves that established pair and returns additional claimants
            # to Only.  With no exact edge, every duplicate stays fail-closed.
            agent_groups: dict[tuple[str, str], list[ShotSubscription]] = {}
            for agent in routable_values:
                if (agent.kind == KIND_AGENT and agent.enabled
                        and not _is_shot_manager(agent.node)):
                    agent_groups.setdefault(
                        (agent.channel_uuid, agent.shot_uuid), []
                    ).append(agent)
            for key, contenders in agent_groups.items():
                if len(contenders) < 2:
                    continue
                contender_by_name = {
                    contender.node_name: contender for contender in contenders
                }
                established_names: set[str] = set()
                for seedance in routable_values:
                    if (
                        seedance.kind != KIND_SEEDANCE
                        or not seedance.enabled
                        or (seedance.channel_uuid, seedance.shot_uuid) != key
                    ):
                        continue
                    established_names.update(
                        str(getattr(connection, "source_node_name", ""))
                        for connection in _incoming_connections(seedance.node)
                        if str(getattr(connection, "target_parameter_name", ""))
                        in {"prompt", "SHOT_PROMPT_IN"}
                        and str(getattr(connection, "source_parameter_name", ""))
                        == "output"
                        and str(getattr(connection, "source_node_name", ""))
                        in contender_by_name
                    )
                if len(established_names) != 1:
                    continue
                owner_name = next(iter(established_names))
                for rejected_agent in contenders:
                    if rejected_agent.node_name == owner_name:
                        continue
                    removed, clear_failures = _clear_remote_edges(
                        rejected_agent, by_name
                    )
                    changed += removed
                    failures.extend(
                        f"{rejected_agent.node_name}: {detail}"
                        for detail in clear_failures
                    )
                    if _reject_duplicate_agent_selection(rejected_agent.node):
                        _notify_status(
                            rejected_agent.node,
                            ok=True,
                            code="only",
                            details=(
                                "Another Agent owns this Shot's exact "
                                "Seedance route; Only mode is active."
                            ),
                        )

            # The narrow callback can change Agent subscriptions. Re-read and
            # mark any unresolved duplicate group before building dependencies.
            values = [
                item
                for item in (_subscription_for(value) for value in nodes)
                if item is not None
            ]
            by_name = {item.node_name: item for item in values}
            routable_values = [
                item
                for item in values
                if id(item.node) not in catalog_rejected_node_ids
            ]
            unresolved_agent_ids: set[int] = set()
            remaining_agent_groups: dict[
                tuple[str, str], list[ShotSubscription]
            ] = {}
            for agent in routable_values:
                if (agent.kind == KIND_AGENT and agent.enabled
                        and not _is_shot_manager(agent.node)):
                    remaining_agent_groups.setdefault(
                        (agent.channel_uuid, agent.shot_uuid), []
                    ).append(agent)
            for contenders in remaining_agent_groups.values():
                if len(contenders) < 2:
                    continue
                for contender in contenders:
                    unresolved_agent_ids.add(id(contender.node))
                    removed, clear_failures = _clear_remote_edges(
                        contender, by_name
                    )
                    changed += removed
                    failures.extend(
                        f"{contender.node_name}: {detail}"
                        for detail in clear_failures
                    )
                    failure = f"{contender.node_name}: duplicate_agent"
                    if failure not in failures:
                        failures.append(failure)
                    _notify_status(
                        contender.node,
                        ok=False,
                        code="duplicate_agent",
                        details=(
                            "Duplicate Agent Shot ownership is ambiguous; "
                            "select a different available Shot."
                        ),
                    )

            # Prompt dependencies: one ImageAsset publisher per channel and one
            # optional VideoPicker publisher per channel.  Unresolved duplicate
            # groups stay fail-closed even if an older Prompt lacks the narrow
            # selection-rejection callback.
            prompts = [
                item
                for item in routable_values
                if item.kind == KIND_PROMPT
                and item.enabled
                and id(item.node) not in unresolved_prompt_ids
            ]
            verified_inputs = []
            for prompt in prompts:
                prompt_failures: list[str] = []
                image, image_duplicate = _single(
                    routable_values,
                    kind=KIND_IMAGE_ASSET,
                    channel_uuid=prompt.channel_uuid,
                )
                picker, picker_duplicate = _single(
                    routable_values,
                    kind=KIND_VIDEO_PICKER,
                    channel_uuid=prompt.channel_uuid,
                )
                if image_duplicate or image is None:
                    removed, detail = _clear_hmb_route(
                        prompt.node,
                        "SHOT_ASSET_IN",
                        by_name,
                        source_parameter="SHOT_ASSET_OUT",
                    )
                    changed += removed
                    if detail.startswith("unable"):
                        prompt_failures.append(detail)
                    prompt_failures.append(
                        "duplicate upstream publisher"
                        if image_duplicate
                        else "image publisher unavailable"
                    )
                else:
                    edge = ShotEdge(
                        image.node, "SHOT_ASSET_OUT", prompt.node, "SHOT_ASSET_IN"
                    )
                    ok, detail = _ensure_edge(edge, by_name)
                    changed += int(ok and detail == "created")
                    if not ok:
                        prompt_failures.append(detail)

                if picker_duplicate or picker is None:
                    removed, detail = _clear_hmb_route(
                        prompt.node,
                        "SHOT_PICKER_IN",
                        by_name,
                        source_parameter="SHOT_PICKER_OUT",
                    )
                    changed += removed
                    if detail.startswith("unable"):
                        prompt_failures.append(detail)
                    rejected_picker = any(
                        item.kind == KIND_VIDEO_PICKER
                        and item.channel_uuid == prompt.channel_uuid
                        and id(item.node) in catalog_rejected_node_ids
                        for item in values
                    )
                    if rejected_picker:
                        prompt_failures.append("video picker catalog rejected")
                    elif picker_duplicate:
                        prompt_failures.append("duplicate upstream publisher")
                else:
                    edge = ShotEdge(
                        picker.node, "SHOT_PICKER_OUT", prompt.node, "SHOT_PICKER_IN"
                    )
                    ok, detail = _ensure_edge(edge, by_name)
                    changed += int(ok and detail == "created")
                    if not ok:
                        prompt_failures.append(detail)

                failures.extend(
                    f"{prompt.node_name}: {detail}" for detail in prompt_failures
                )
                _notify_status(
                    prompt.node,
                    ok=not prompt_failures,
                    code="ready" if not prompt_failures else "route_incomplete",
                )
                if not prompt_failures:
                    finalize_initial = getattr(
                        prompt.node,
                        "_hmb_finalize_initial_shot_discovery",
                        None,
                    )
                    if callable(finalize_initial):
                        try:
                            finalize_initial()
                        except Exception as exc:
                            if _hmb_source_is_preparing(exc):
                                _notify_status(prompt.node, ok=True, code="source_preparing")
                                continue
                            detail = _clean(exc, 256) or exc.__class__.__name__
                            failures.append(
                                f"{prompt.node_name}: initial_sync_failed: {detail}"
                            )
                            _notify_status(
                                prompt.node,
                                ok=False,
                                code="initial_sync_failed",
                                details=detail,
                            )

                    if image is not None:
                        verified_inputs.append((prompt, image.node, picker.node if picker is not None else None))

            # Agent input is the exact Prompt selected for the same Shot.
            agents = [
                item
                for item in routable_values
                if item.kind == KIND_AGENT
                and item.enabled
                and id(item.node) not in unresolved_agent_ids
            ]
            for agent in agents:
                if _is_shot_manager(agent.node):
                    prompt, duplicate = _manager_prompt_for_agent(agent, routable_values)
                else:
                    prompt, duplicate = _single(
                        routable_values,
                        kind=KIND_PROMPT,
                        channel_uuid=agent.channel_uuid,
                        shot_uuid=agent.shot_uuid,
                    )
                if duplicate or prompt is None:
                    code = "duplicate_prompt" if duplicate else "prompt_unavailable"
                    if (redistributing and not duplicate and _is_shot_manager(agent.node)
                            and media_catalog and agent.channel_uuid == media_catalog["channel_uuid"]):
                        missing_manager_prompts += 1
                    failures.append(f"{agent.node_name}: {code}")
                    removed, detail = _clear_hmb_route(
                        agent.node,
                        "SHOT_PROMPT_IN",
                        by_name,
                        source_parameter="PROMPT_OUT",
                    )
                    changed += removed
                    if detail.startswith("unable"):
                        failures.append(f"{agent.node_name}: {detail}")
                    _notify_status(agent.node, ok=False, code=code)
                    continue
                if _is_shot_manager(agent.node) and any(
                    str(getattr(edge, "target_parameter_name", "")) == "SHOT_PROMPT_IN"
                    and str(getattr(edge, "source_parameter_name", "")) == "PROMPT_OUT"
                    and str(getattr(edge, "source_node_name", "")) != prompt.node_name
                    for edge in _incoming_connections(agent.node)
                ):
                    # Opting into a manager never merges/steals an existing
                    # legacy Prompt chain. The user must resolve that edge.
                    failures.append(f"{agent.node_name}: manager_prompt_conflict")
                    _notify_status(agent.node, ok=False, code="manager_prompt_conflict")
                    continue
                ok, detail = _ensure_edge(
                    ShotEdge(
                        prompt.node,
                        "PROMPT_OUT",
                        agent.node,
                        "SHOT_PROMPT_IN",
                    ),
                    by_name,
                )
                changed += int(ok and detail == "created")
                if ok:
                    # Restored workflows can already own the exact hidden edge.
                    # In that case the host does not fire
                    # ``after_incoming_connection`` again, so the Agent's
                    # non-serializable SHOT_PROMPT_IN value would remain empty
                    # until the user touched Prompt.  Hydrate from the exact
                    # proven source for both existing and newly-created edges;
                    # the callback is idempotent and does not compile Prompt.
                    hydrate = getattr(
                        agent.node,
                        "_hmb_hydrate_shot_prompt_from_source",
                        None,
                    )
                    if callable(hydrate) and not _is_shot_manager(agent.node):
                        try:
                            if hydrate(prompt.node, "PROMPT_OUT") is not True:
                                ok = False
                                detail = "unable to hydrate exact Prompt value"
                        except Exception:
                            ok = False
                            detail = "unable to hydrate exact Prompt value"
                if not ok:
                    failures.append(f"{agent.node_name}: {detail}")
                _notify_status(agent.node, ok=ok, code="ready" if ok else "route_incomplete")

            # Finish Look is optional for a Shot, but when present it has one
            # unambiguous owner. Duplicate claimants are returned to Only so a
            # stale or newly duplicated node can never inject two finishing
            # contracts into one billable generation request.
            finish_groups: dict[tuple[str, str], list[ShotSubscription]] = {}
            for finish in routable_values:
                if (finish.kind == KIND_FINISH_LOOK and finish.enabled
                        and not _is_shot_manager(finish.node)):
                    finish_groups.setdefault(
                        (finish.channel_uuid, finish.shot_uuid), []
                    ).append(finish)
            finish_claims_released = False
            unresolved_finish_ids: set[int] = set()
            for contenders in finish_groups.values():
                if len(contenders) < 2:
                    continue
                for contender in contenders:
                    if _reject_duplicate_finish_look_selection(contender.node):
                        finish_claims_released = True
                        _notify_status(
                            contender.node,
                            ok=True,
                            code="only",
                            details=(
                                "Duplicate Finish Look Shot ownership was rejected; "
                                "Only mode is active."
                            ),
                        )
                    else:
                        unresolved_finish_ids.add(id(contender.node))
                        failures.append(
                            f"{contender.node_name}: duplicate_finish_look_shot"
                        )
                        _notify_status(
                            contender.node,
                            ok=False,
                            code="duplicate_finish_look_shot",
                        )
            if finish_claims_released:
                values = [
                    item
                    for item in (_subscription_for(value) for value in nodes)
                    if item is not None
                ]
                by_name = {item.node_name: item for item in values}
                routable_values = [
                    item
                    for item in values
                    if id(item.node) not in catalog_rejected_node_ids
                ]
                for candidate in tuple(routable_values):
                    if candidate.kind != KIND_FINISH_LOOK:
                        continue
                    snapshot = getattr(
                        candidate.node,
                        "_hmb_shot_catalog_snapshot",
                        None,
                    )
                    callback = getattr(
                        candidate.node,
                        "_hmb_reconcile_shot_routing",
                        None,
                    )
                    if not isinstance(snapshot, dict) or not snapshot or not callable(callback):
                        continue
                    try:
                        callback(snapshot)
                        _mark_authoritative(candidate.node)
                    except Exception as exc:
                        detail = _clean(exc, 256) or exc.__class__.__name__
                        catalog_rejected_node_ids.add(id(candidate.node))
                        failures.append(
                            f"{candidate.node_name}: catalog_rejected: {detail}"
                        )
                values = [
                    item
                    for item in (_subscription_for(value) for value in nodes)
                    if item is not None
                ]
                by_name = {item.node_name: item for item in values}
                routable_values = [
                    item
                    for item in values
                    if id(item.node) not in catalog_rejected_node_ids
                ]

            # Seedance receives the exact Agent final text selected for the
            # same Shot through its public prompt input.  Keeping a real public
            # edge lets the host render both ports as connected; the Seedance
            # widget hides only that exact edge line. ImageAsset and
            # VideoPicker continue to use their dedicated hidden inputs.
            unresolved_seedance_ids: set[int] = set()
            seedance_groups: dict[
                tuple[str, str], list[ShotSubscription]
            ] = {}
            for target in routable_values:
                if target.kind == KIND_SEEDANCE and target.enabled:
                    seedance_groups.setdefault(
                        (target.channel_uuid, target.shot_uuid), []
                    ).append(target)
            duplicate_seedance_claims_released = False
            rejected_seedance_ids: set[int] = set()
            for contenders in seedance_groups.values():
                if len(contenders) < 2:
                    continue
                for contender in contenders:
                    removed, clear_failures = _clear_remote_edges(
                        contender, by_name
                    )
                    changed += removed
                    failures.extend(
                        f"{contender.node_name}: {detail}"
                        for detail in clear_failures
                    )
                    reject = getattr(
                        contender.node,
                        "_hmb_reject_duplicate_shot_selection",
                        None,
                    )
                    rejected = False
                    if callable(reject):
                        try:
                            subscription = reject("duplicate_seedance_shot")
                            rejected = bool(
                                isinstance(subscription, dict)
                                and not subscription.get("enabled")
                            )
                        except Exception:
                            rejected = False
                    if rejected:
                        duplicate_seedance_claims_released = True
                        rejected_seedance_ids.add(id(contender.node))
                        _notify_status(
                            contender.node,
                            ok=True,
                            code="only",
                            details=(
                                "Duplicate Seedance Shot ownership was rejected; "
                                "Only mode is active."
                            ),
                        )
                    else:
                        unresolved_seedance_ids.add(id(contender.node))
                        failures.append(
                            f"{contender.node_name}: duplicate_seedance_shot"
                        )
                        _notify_status(
                            contender.node,
                            ok=False,
                            code="duplicate_seedance_shot",
                            details=(
                                "Another Seedance generator already owns this Shot."
                            ),
                        )

            if duplicate_seedance_claims_released:
                # A failed host reset can leave ``name`` and ``name_temp``
                # hydrated with the same Shot. Rejection releases both claims,
                # but the first catalog delivery was computed while those
                # claims still existed. Re-deliver each node's already-
                # validated snapshot once so every surviving/fresh generator
                # immediately sees the newly available Shot choices. Rejected
                # contenders have auto-claim disabled and therefore stay Only.
                seedance_candidates: list[Any] = []
                for candidate in tuple(nodes):
                    candidate_subscription = _subscription_for(candidate)
                    if (
                        candidate_subscription is not None
                        and candidate_subscription.kind == KIND_SEEDANCE
                    ):
                        seedance_candidates.append(candidate)
                # Let surviving/fresh generators claim a released Shot before
                # the rejected stale contenders rebuild their Only catalogs.
                # This prevents a transient selectable Shot from reappearing on
                # a node that was just rejected for duplicate ownership.
                seedance_candidates.sort(
                    key=lambda candidate: (
                        id(candidate) in rejected_seedance_ids,
                        str(getattr(candidate, "name", "") or ""),
                    )
                )
                for candidate in seedance_candidates:
                    subscription = _subscription_for(candidate)
                    if (
                        subscription is None
                        or subscription.kind != KIND_SEEDANCE
                        or id(candidate) in catalog_rejected_node_ids
                    ):
                        continue
                    snapshot = getattr(
                        candidate,
                        "_hmb_shot_catalog_snapshot",
                        None,
                    )
                    callback = getattr(
                        candidate,
                        "_hmb_reconcile_shot_routing",
                        None,
                    )
                    if not isinstance(snapshot, dict) or not callable(callback):
                        continue
                    if not _seedance_catalog_allowed(candidate, snapshot):
                        continue
                    try:
                        callback(snapshot)
                        _mark_authoritative(candidate)
                    except Exception as exc:
                        detail = _clean(exc, 256) or exc.__class__.__name__
                        catalog_rejected_node_ids.add(id(candidate))
                        failures.append(
                            f"{subscription.node_name}: catalog_rejected: {detail}"
                        )
                        _notify_status(
                            candidate,
                            ok=False,
                            code="catalog_rejected",
                            details=detail,
                        )

            # Rejection callbacks change the durable quartet.  Re-read before
            # constructing media edges so a node returned to Only cannot retain
            # an edge from the just-rejected Shot.
            values = [
                item
                for item in (_subscription_for(value) for value in nodes)
                if item is not None
            ]
            by_name = {item.node_name: item for item in values}
            routable_values = [
                item
                for item in values
                if id(item.node) not in catalog_rejected_node_ids
            ]

            seedance_nodes = [
                item
                for item in routable_values
                if item.kind == KIND_SEEDANCE
                and item.enabled
                and _seedance_execution_mode(item.node) not in {"only", "waiting"}
                and id(item.node) not in unresolved_seedance_ids
            ]
            for target in seedance_nodes:
                if _seedance_execution_mode(target.node) in {"only", "waiting"}:
                    continue
                # Only is a real independent mode. A previously assigned
                # manager's exact physical edge remains its durable ownership
                # while paused; another available manager must not silently
                # acquire that Generator. Explicit rewiring still chooses a
                # different owner and ordinary never-managed Only stays native.
                prompt_edges = [edge for edge in _incoming_connections(target.node)
                                if str(getattr(edge, "target_parameter_name", "")) == "prompt"]
                paused_owner = False
                if len(prompt_edges) == 1 and str(getattr(prompt_edges[0], "source_parameter_name", "")) == "output":
                    previous = by_name.get(str(getattr(prompt_edges[0], "source_node_name", "")))
                    paused = getattr(previous.node, "_hmb_shot_manager_paused_for", None) if previous is not None and previous.kind == KIND_AGENT else None
                    if callable(paused):
                        try:
                            paused_owner = paused(channel_uuid=target.channel_uuid, shot_uuid=target.shot_uuid) is True
                        except Exception:
                            paused_owner = True  # Unknown ownership is never permission to transfer it.
                if paused_owner:
                    failures.append(f"{target.node_name}: agent_manager_paused")
                    _notify_status(target.node, ok=False, code="agent_manager_paused",
                                   details="The assigned Agent is in Only mode. Switch it back or explicitly connect another Agent.")
                    continue
                agent, agent_duplicate = _agent_for_target(
                    target,
                    (
                        item
                        for item in routable_values
                        if id(item.node) not in unresolved_agent_ids
                    ),
                )
                image, image_duplicate = _single(
                    routable_values,
                    kind=KIND_IMAGE_ASSET,
                    channel_uuid=target.channel_uuid,
                )
                picker, picker_duplicate = _single(
                    routable_values,
                    kind=KIND_VIDEO_PICKER,
                    channel_uuid=target.channel_uuid,
                )
                finish, finish_duplicate = _single(
                    (
                        item
                        for item in routable_values
                        if id(item.node) not in unresolved_finish_ids
                    ),
                    kind=KIND_FINISH_LOOK,
                    channel_uuid=target.channel_uuid,
                    shot_uuid=target.shot_uuid,
                )
                invalid_finish_owner = _finish_route_has_invalid_owner(
                    target, finish, by_name, nodes, catalog_rejected_node_ids)
                source_rejected = bool(
                    image is not None and id(image.node) in catalog_rejected_node_ids
                    or picker is not None and id(picker.node) in catalog_rejected_node_ids
                    or finish is not None and id(finish.node) in catalog_rejected_node_ids
                )
                agent_identity_mismatch = bool(
                    agent is not None
                    and (
                        agent.shot_number != target.shot_number
                        or agent.shot_name != target.shot_name
                    )
                )
                finish_identity_mismatch = bool(
                    finish is not None
                    and (
                        finish.shot_number != target.shot_number
                        or finish.shot_name != target.shot_name
                    )
                )
                unresolved_finish = any(
                    item.kind == KIND_FINISH_LOOK
                    and item.enabled
                    and item.channel_uuid == target.channel_uuid
                    and item.shot_uuid == target.shot_uuid
                    and id(item.node) in unresolved_finish_ids
                    for item in values
                )
                if (
                    agent_duplicate
                    or agent_identity_mismatch
                    or image_duplicate
                    or picker_duplicate
                    or finish_duplicate
                    or finish_identity_mismatch
                    or unresolved_finish
                    or invalid_finish_owner
                    or (image is None and picker is None)
                    or source_rejected
                ):
                    code = (
                        "duplicate_agent"
                        if agent_duplicate
                        else "shot_identity_mismatch"
                        if agent_identity_mismatch
                        else "duplicate_finish_look"
                        if (finish_duplicate or unresolved_finish)
                        else "finish_look_identity_mismatch"
                        if finish_identity_mismatch
                        else "finish_look_source_unavailable"
                        if invalid_finish_owner
                        else "duplicate_shot_source"
                        if (image_duplicate or picker_duplicate)
                        else "shot_source_unavailable"
                    )
                    failures.append(f"{target.node_name}: {code}")
                    for target_parameter, source_parameter in (
                        ("SHOT_ASSET_IN", "SHOT_ASSET_OUT"),
                        ("SHOT_PICKER_IN", "SHOT_PICKER_OUT"),
                        # Remove only HMB Agent.output prompt routes. A foreign
                        # or differently-typed manual prompt source is kept.
                        ("prompt", "output"),
                        ("SHOT_PROMPT_IN", "output"),
                        ("SHOT_IMAGE_IN", "SHOT_IMAGE_OUT"),
                        ("SHOT_VIDEO_IN", "SHOT_VIDEO_OUT"),
                        ("SHOT_FINISH_LOOK_IN", "SHOT_FINISH_LOOK_OUT"),
                    ):
                        if target_parameter == "SHOT_FINISH_LOOK_IN" and invalid_finish_owner:
                            continue
                        removed, detail = _clear_hmb_route(
                            target.node,
                            target_parameter,
                            by_name,
                            source_parameter=source_parameter,
                        )
                        changed += removed
                        if detail.startswith("unable"):
                            failures.append(f"{target.node_name}: {detail}")
                    _notify_status(target.node, ok=False, code=code)
                    continue
                # Always retire legacy hidden prompt/media connections before
                # creating the public Agent prompt and direct media sources.
                for target_parameter, source_parameter in (
                    ("SHOT_PROMPT_IN", "output"),
                    ("SHOT_IMAGE_IN", "SHOT_IMAGE_OUT"),
                    ("SHOT_VIDEO_IN", "SHOT_VIDEO_OUT"),
                ):
                    removed, detail = _clear_hmb_route(
                        target.node,
                        target_parameter,
                        by_name,
                        source_parameter=source_parameter,
                    )
                    changed += removed
                    if detail.startswith("unable"):
                        failures.append(f"{target.node_name}: {detail}")
                if agent is None:
                    removed, detail = _clear_hmb_route(
                        target.node,
                        "prompt",
                        by_name,
                        source_parameter="output",
                    )
                    changed += removed
                    if detail.startswith("unable"):
                        failures.append(f"{target.node_name}: {detail}")
                else:
                    prepare_prompt_route = getattr(
                        target.node,
                        "_hmb_prepare_remote_prompt_route",
                        None,
                    )
                    if callable(prepare_prompt_route):
                        try:
                            prepare_prompt_route(agent.node)
                        except Exception:
                            # Edge visibility metadata is presentation-only;
                            # retained-mode connection authority remains below.
                            pass
                    ok, detail = _ensure_edge(
                        ShotEdge(
                            agent.node,
                            "output",
                            target.node,
                            "prompt",
                        ),
                        by_name,
                    )
                    changed += int(ok and detail == "created")
                    if not ok:
                        failures.append(f"{target.node_name}: {detail}")
                for source, source_parameter, target_parameter in (
                    (image, "SHOT_ASSET_OUT", "SHOT_ASSET_IN"),
                    (picker, "SHOT_PICKER_OUT", "SHOT_PICKER_IN"),
                    (finish, "SHOT_FINISH_LOOK_OUT", "SHOT_FINISH_LOOK_IN"),
                ):
                    if source is None:
                        removed, detail = _clear_hmb_route(
                            target.node,
                            target_parameter,
                            by_name,
                            source_parameter=source_parameter,
                        )
                        changed += removed
                        if detail.startswith("unable"):
                            failures.append(f"{target.node_name}: {detail}")
                        continue
                    ok, detail = _ensure_edge(
                        ShotEdge(
                            source.node,
                            source_parameter,
                            target.node,
                            target_parameter,
                        ),
                        by_name,
                    )
                    changed += int(ok and detail == "created")
                    if ok and source.kind == KIND_FINISH_LOOK:
                        publish_finish = getattr(
                            source.node,
                            "_hmb_publish_routed_finish_snapshot",
                            None,
                        )
                        if callable(publish_finish):
                            try:
                                published = publish_finish(force=detail == "created")
                                if published is not True:
                                    ok = False
                                    detail = "unable to publish exact Finish Look snapshot"
                            except Exception:
                                ok = False
                                detail = "unable to publish exact Finish Look snapshot"
                    if not ok:
                        failures.append(f"{target.node_name}: {detail}")
                target_failed = any(item.startswith(target.node_name + ":") for item in failures)
                _notify_status(target.node, ok=not target_failed, code="ready" if not target_failed else "route_incomplete")

            # Post-generation finishing is optional and never invalidates the
            # existing generation routes when its own input is unavailable.
            changed += _reconcile_color_lut_routes(routable_values, by_name, nodes)

            # A publisher can complete the whole pass before the pending Prompt
            # refresh runs. Share only the verified input identities, never media
            # or compiled outputs. A changed binding still requires a fresh pass.
            if not failures and not _allow_unready_cleanup:
                for target, asset, video in verified_inputs:
                    confirm = getattr(target.node, "_hmb_confirm_prompt_input_topology", None)
                    if callable(confirm):
                        try:
                            confirm(target.channel_uuid, target.shot_uuid, asset, video)
                        except Exception:
                            _LOGGER.debug("Prompt input check deferred to refresh", exc_info=True)

            if media_route is not None and not changed and not failures and not _allow_unready_cleanup:
                media_publisher._hmb_verified_media_catalog_route = (media_catalog["generation"], media_route)
            return _ReconcileResult(
                {
                    "ok": not failures,
                    "code": (
                        "ready"
                        if not failures
                        else "duplicate_prompt"
                        if duplicate_prompt_conflict
                        else "incomplete"
                    ),
                    "changed": changed,
                    "failures": tuple(failures),
                },
                # The Agent must stay blocked until its Prompt is restored. A
                # verified catalog edit has already reached all participants.
                catalog_delivered=bool(missing_manager_prompts and len(failures) == missing_manager_prompts
                                       and not catalog_rejected_node_ids),
                covered_node_ids=(id(value) for value in nodes),
            )
        finally:
            if previous_incoming_cache is None:
                try:
                    delattr(_ROUTING_PASS_LOCAL, "incoming_by_node")
                except AttributeError:
                    pass
            else:
                _ROUTING_PASS_LOCAL.incoming_by_node = previous_incoming_cache


__all__ = [
    "reconcile_completed_video_routes",
    "KIND_AGENT",
    "KIND_COLOR_LUT",
    "KIND_FINISH_LOOK",
    "KIND_IMAGE_ASSET",
    "KIND_PROMPT",
    "KIND_SEEDANCE",
    "KIND_VIDEO_PICKER",
    "KIND_SOUND",
    "MAX_SHOTS",
    "SINGLETON_KINDS",
    "SHOT_ROUTING_PROTOCOL_VERSION",
    "SUBSCRIPTION_SCHEMA",
    "SUBSCRIPTION_VERSION",
    "prepare_node_deletion",
    "release_node_lifecycle",
    "restored_shot_catalog_generation_floor",
    "reconcile_shot_routing",
    "resolve_shot_prompt_owner",
    "resolve_shot_agent_owner",
    "schedule_post_deletion_reconcile",
    "schedule_post_hydration_reconcile",
    "schedule_post_registration_reconcile",
]


# Source-node checks are runtime observations, scoped to the same inputs that
# were read. UI cursors, source catalogs and native whole-node flags are separate.
def _notify_source_shot_status(node):
    try:
        node._hmb_shot_edit_locks_changed()
    except Exception:
        _LOGGER.debug("Could not publish source Shot status", exc_info=True)


_PROMPT_SOURCE_READS = ContextVar("hmb_prompt_source_reads", default=None)


class _ShotReceiverLink:
    def __init__(self, receiver, forgotten):
        self.active = True
        self.receipts = {}
        self.receiver = weakref.ref(receiver, forgotten)
        self.analysis_observers = weakref.WeakSet()


def shot_receiver_link(source, receiver):
    """Identity for one continuous source-to-receiver connection."""
    identity = id(receiver)
    with _SHOT_EDIT_GUARD:
        # SDK nodes hash their editable name. Key the physical instance so a
        # rename cannot strand a live receipt or hide it on disconnect.
        links = vars(source).setdefault("_hmb_shot_receiver_links", {})
        link = links.get(identity)
        if link is None:
            owner = weakref.ref(source)
            def forgotten(ref):
                node = owner()
                if node is not None:
                    _release_receiver_link(node, identity, ref)
            links[identity] = link = _ShotReceiverLink(receiver, forgotten)
        return link


def release_source_receiver(source, receiver):
    _release_receiver_link(source, id(receiver))


def _release_receiver_link(source, identity, ref=None):
    with _SHOT_EDIT_GUARD:
        links = getattr(source, "_hmb_shot_receiver_links", {})
        link = links.get(identity)
        if link is None or (ref is not None and link.receiver is not ref):
            return
        links.pop(identity)
        link.active = False
        checked = getattr(source, "_hmb_source_checks", {})
        remove = {scope for scope, key in link.receipts.items() if checked.get(scope) == key
                  and not any(other.receipts.get(scope) == key for other in links.values())}
        marked = {scope for scope, (_, receiver_link) in getattr(source, "_hmb_render_source_markers", {}).items()
                  if receiver_link is link}
        removed_render = _clear_render_source_markers(source, marked)
        if remove:
            source._hmb_source_checks = {scope: key for scope, key in checked.items() if scope not in remove}
    if remove or removed_render:
        _notify_source_shot_status(source)


@contextmanager
def collect_prompt_source_reads(receiver):
    """Keep exact input reads private to one synchronous Prompt compilation."""
    reads = {}
    token = _PROMPT_SOURCE_READS.set((receiver, reads))
    try:
        yield reads
    finally:
        _PROMPT_SOURCE_READS.reset(token)


def observe_prompt_source_read(node, state, channel, shot):
    collecting = _PROMPT_SOURCE_READS.get()
    if collecting is None:
        return
    receiver, reads = collecting
    scope = channel, shot, id(node)
    if scope not in reads:
        key = node._hmb_source_shot_key(state, channel, shot)
        if key is not None:
            reads[scope] = node, key, shot_receiver_link(node, receiver)


def current_prompt_sources(reads, channel, shot):
    for node, key, link in reads:
        receiver = link.receiver()
        if receiver is None or not link.active or node._hmb_current_source_shot_key(channel, shot) != key:
            return False
        ports = getattr(receiver, "_hmb_connected_source_nodes", None)
        if isinstance(ports, dict) and not any(source is node for source in ports.values()):
            return False
    return True


def accept_prompt_source_reads(reads, channel, shot):
    """Record current dependency receipts without authorizing render badges."""
    scoped = tuple(row for (ch, sh, _), row in reads.items() if (ch, sh) == (channel, shot))
    if not current_prompt_sources(scoped, channel, shot):
        return None
    return scoped if _publish_source_shot_checks(scoped, channel, shot) else None


def record_source_shot_check(node, state, channel, shot, *, receiver, link):
    """Finish Look retains its independent completed-read contract."""
    key = node._hmb_source_shot_key(state, channel, shot)
    if key is not None and getattr(node, "_hmb_shot_receiver_links", {}).get(id(receiver)) is link:
        return _publish_source_shot_checks(((node, key, link),), channel, shot)
    return False


def _publish_source_shot_checks(scoped, channel, shot):
    changed = []
    scope = channel, shot
    with _SHOT_EDIT_GUARD:
        if any(not link.active for _, _, link in scoped):
            return False
        for node, key, link in scoped:
            kept = [(k, v) for k, v in link.receipts.items() if k[0] == channel and k != scope]
            link.receipts = {**dict(kept[-(MAX_SHOTS - 1):]), scope: key}
            receipts = getattr(node, "_hmb_source_checks", {})
            if receipts.get(scope) != key:
                receipts = {owner: token for owner, token in receipts.items() if owner[0] == channel and owner != scope}
                node._hmb_source_checks = {**dict(list(receipts.items())[-(MAX_SHOTS - 1):]), scope: key}
                _clear_render_source_markers(node, {scope})
                changed.append(node)
    for node in changed:
        _notify_source_shot_status(node)
    return True


def _clear_render_source_markers(node, scopes):
    markers = getattr(node, "_hmb_render_source_markers", {})
    removed = any(scope in markers for scope in scopes)
    if removed:
        node._hmb_render_source_markers = {scope: key for scope, key in markers.items() if scope not in scopes}
    return removed


def reset_render_source_markers(generator, channel, shot):
    """Clear a single Shot's display badges when a new render is starting."""
    scope = channel, shot
    with _SHOT_EDIT_GUARD:
        if _SHOT_EDIT_OWNERS.get(id(generator)) is not generator or generator._hmb_render_edit_lock != scope:
            return
    with _shot_edit_workflow(generator):
        _, nodes = _same_flow_nodes(generator)
    with _SHOT_EDIT_GUARD:
        if _SHOT_EDIT_OWNERS.get(id(generator)) is not generator or generator._hmb_render_edit_lock != scope:
            return
        changed = [node for node in nodes if _clear_render_source_markers(node, {scope})]
    for node in changed:
        _notify_source_shot_status(node)


def confirm_render_prompt_source_reads(generator, sources, channel, shot):
    """Mark only physical Prompt reads confirmed for this Generator's live Shot."""
    scope = channel, shot
    if not current_prompt_sources(sources, channel, shot):
        return False
    changed = []
    with _SHOT_EDIT_GUARD:
        if (_SHOT_EDIT_OWNERS.get(id(generator)) is not generator
                or generator._hmb_render_edit_lock != scope
                or getattr(generator, "is_cancellation_requested", False) is True
                or any(not link.active or link.receipts.get(scope) != key
                       or getattr(node, "_hmb_source_checks", {}).get(scope) != key
                       for node, key, link in sources)):
            return False
        for node, key, link in sources:
            markers = getattr(node, "_hmb_render_source_markers", {})
            if markers.get(scope) != (key, link):
                keep = [(owner, token) for owner, token in markers.items()
                        if owner[0] == channel and owner != scope]
                node._hmb_render_source_markers = {**dict(keep[-(MAX_SHOTS - 1):]), scope: (key, link)}
                changed.append(node)
    for node in changed:
        _notify_source_shot_status(node)
    return True


def _revoke_source_receipts(node, outdated):
    """Notify the Prompt instances that actually accepted the superseded inputs."""
    if not outdated:
        return
    deliveries = []
    with _SHOT_EDIT_GUARD:
        checked = getattr(node, "_hmb_source_checks", {})
        revoked = {scope: token for scope, token in outdated.items() if checked.get(scope) == token}
        if not revoked:
            return
        node._hmb_source_checks = {scope: token for scope, token in checked.items() if scope not in revoked}
        _clear_render_source_markers(node, revoked)
        for link in list(getattr(node, "_hmb_shot_receiver_links", {}).values()):
            previous = {scope: link.receipts.pop(scope) for scope in revoked if scope in link.receipts}
            recipient = link.receiver()
            if recipient is not None and previous and link.active:
                deliveries.append((recipient, previous))
    for recipient, previous in deliveries:
        revoke = getattr(recipient, "_hmb_source_receipts_changed", None)
        if callable(revoke):
            revoke(node, previous)


def clear_source_shot_check(node, channel, shot):
    scope = channel, shot
    receipts = getattr(node, "_hmb_source_checks", {})
    if scope in receipts:
        _revoke_source_receipts(node, {scope: receipts[scope]})
        _notify_source_shot_status(node)


def invalidate_changed_source_receipts(node, state):
    receipts = getattr(node, "_hmb_source_checks", {})
    keys = _source_keys_for_receipts(node, state, receipts)
    _revoke_source_receipts(node, {scope: token for scope, token in receipts.items()
                                   if keys.get(scope) != token})


def _source_keys_for_receipts(node, state, receipts):
    if not receipts:
        return {}
    batch = getattr(node, "_hmb_source_shot_keys", None)
    if callable(batch) and len(receipts) > 1:
        return batch(state, receipts)
    return {scope: node._hmb_source_shot_key(state, *scope) for scope in receipts}


def source_shot_status_fields(node, state, *, committed=False, require_render=False):
    receipts = getattr(node, "_hmb_source_checks", {})
    markers = getattr(node, "_hmb_render_source_markers", {})
    checked = []
    outdated = {}
    keys = _source_keys_for_receipts(node, state, receipts)
    for (channel, shot), token in receipts.items():
        if keys.get((channel, shot)) == token:
            marker = markers.get((channel, shot))
            if not require_render or (marker is not None and marker[0] == token and marker[1].active):
                checked.append({"channel_uuid": channel, "shot_uuid": shot})
        elif committed:
            outdated[(channel, shot)] = token
    _revoke_source_receipts(node, outdated)
    return {"shot_edit_locks": shot_edit_locks(node), "verified_shots": checked}


def publish_source_widget_view(node, parameter_name, value):
    """A display-only event. A check or lock must never write the graph."""
    if not getattr(node, "workflow", None) or getattr(node, "_hmb_node_deleted", False):
        return
    from griptape_nodes.retained_mode.events.execution_events import ParameterValueUpdateEvent
    param = node.get_parameter_by_name(parameter_name)
    if param:
        event = ParameterValueUpdateEvent(node_name=node.name, parameter_name=parameter_name,
                                          data_type=param.type, value=value)
        node.engine.event_manager.put_event(node.execution_event(event))
