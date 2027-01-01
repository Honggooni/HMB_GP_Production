"""One native editor, durable per-shot settings and independent render owners.

The editor's ordinary parameters remain authoritative for the visible row.
The hidden property contains inactive rows only. Commands, source attachments,
broker credentials, UI objects and projected Agent text never enter this store.
"""
from __future__ import annotations

import asyncio
from copy import copy, deepcopy
import json
import logging
import re
import threading
from uuid import uuid4

import _hmb_shot_routing as routing

STORE = "HMB_GENERATOR_SHOT_STATES"
ACTION = "hmb-generator-row-action"
GEOMETRY = "hmb_generator_rows_height"
START_WIDTH = 980
BINDING_HEIGHT = 1304
# Only keeps the prompt and three reference groups above the same player.
ONLY_HEIGHT = BINDING_HEIGHT + 232
MODE = "hmb_seedance_execution_mode"
RECOVERY = "HMB_SEEDANCE_RECOVERY"
OWNER = "HMB_SEEDANCE_DRAFT_OWNER"
HISTORY = "HMB_VIDEO_GENERATION_HISTORY"
HEADER = "HMB_SEEDANCE_SHOT_UI"
ONLY = "only"
SETTINGS = (
    "model_id", "task", "input_mode", "mode", "resolution", "draft_action", "ratio", "duration",
    "generate_audio", "watermark", "output_format", "return_last_frame", "priority",
    "execution_expires_after", "draft_final_return_last_frame", "poll_interval_seconds",
    "generation_timeout_seconds", "kling_audio_source", "kling_audio", "kling_dynamic_range",
    "byteplus_final_resolution", "auto_publish_local_videos", "local_video_upload_service",
    "output_file", "kling_output_file", "last_frame_file",
)
RECORDS = (
    "draft_job_id", "resume_generation_id", "kling_resume_generation_id",
    "byteplus_draft_task_id", "byteplus_draft_task_id_output",
    "HMB_LOCAL_KLING_4_CHECKPOINT", "HMB_SEEDANCE_BYTEPLUS_CHECKPOINT",
    "HMB_SEEDANCE_DRAFT_SOURCE", "HMB_SEEDANCE_DRAFT_SOURCES", "HMB_SEEDANCE_COMPLETED_INPUTS",
    "HMB_GENERATION_SOUND_STATES", "HMB_GENERATED_VIDEO_SOURCE", HISTORY, RECOVERY, OWNER,
)
FIELDS = SETTINGS + RECORDS
RUNTIME = (
    "_hmb_generation_preview_state", "_hmb_generation_started_monotonic", "_hmb_generation_started_at_ms",
    "_hmb_generation_media_revision", "_hmb_last_success_video", "_hmb_last_success_last_frame_url",
    "_hmb_generated_video_source", "_hmb_generated_video_source_published", "_hmb_generation_run_origin",
    "_hmb_saved_broker_task", "_hmb_last_saved_recovery_revision", "_hmb_generation_recovery_restore_fingerprint",
    "_hmb_draft_pending_source", "_hmb_draft_final_status_cache", "_hmb_draft_final_error",
    "_hmb_active_draft_action", "_submission_outcome_unknown",
)
RESULTS = ("video_url", "last_frame_url", "VIDEO_OUT", "generation_id", "generation_status", "provider_response",
           "was_successful", "result_details")
_LOG = logging.getLogger(__name__)


def key(identity):
    channel, shot = identity.get("channel_uuid"), identity.get("shot_uuid")
    return f"{channel}:{shot}" if channel and shot else ONLY


def identity(catalog, row):
    return {"channel_uuid": catalog["channel_uuid"], "shot_uuid": row["shot_uuid"],
            "shot_number": row["number"], "shot_name": row["name"]}


def active(node):
    # The catalogue can disappear between a frame being displayed and an
    # explicit switch to Only. The visible form still belongs to the pending
    # UUID pair. This identity owns its settings only, never a right to run.
    return key(node._hmb_seedance_requested_shot_identity())


def running(node):
    return bool(getattr(node, "_hmb_row_runs", None)) and active(node) in node._hmb_row_runs


def owns_record(node, field, identifier, *, inactive_only=False):
    """An SDK default encountered before hydration is not a durable claim.

    Only the current native values and selectable pages own records. An
    archived source on an Only node is deliberately not a second claimant.
    """
    if not identifier:
        return False
    def matches(record):
        if not isinstance(record, dict):
            return False
        value = record.get(field)
        if field == RECOVERY:
            return isinstance(value, dict) and value.get("journal_id") == identifier
        return value == identifier

    if not hasattr(node, "_hmb_row_defaults"):
        return not inactive_only
    if not inactive_only and matches({field: node.get_parameter_value(field)}):
        return True
    return any(matches(record) for record in state(node)["pages"].values())


def state(node):
    raw = node.parameter_values.get(STORE)
    if not raw:
        return {"version": 1, "pages": {}}
    if not isinstance(raw, dict) or raw.get("version") != 1 or not isinstance(raw.get("pages"), dict):
        raise ValueError("저장된 제네레이터 샷 구성을 확인하세요.")
    return raw


def persist(node, **changes):
    # Replace, never edit a dictionary retained by a save operation in place.
    node.parameter_values[STORE] = {**state(node), **changes}


def capture(node):
    values = {k: node.get_parameter_value(k) for k in FIELDS if node.get_parameter_by_name(k) is not None}
    source = node.parameter_output_values.get("HMB_GENERATED_VIDEO_SOURCE")
    if isinstance(source, dict) and source and not values.get("HMB_GENERATED_VIDEO_SOURCE"):
        values["HMB_GENERATED_VIDEO_SOURCE"] = source
    # The same serialization contract as the durable SDK property.
    json.dumps(values, allow_nan=False)
    return deepcopy(values)


_KLING_SHOT_DEFAULTS = {n: f"kling_omni_video_shot_{n:02d}.mov" for n in range(1, routing.MAX_SHOTS + 1)}


def kling_shot_output(node, value, number):
    """Renumber only bare defaults minted by fresh(), never a path or a wired output."""
    if not number or not isinstance(value, str) or value not in _KLING_SHOT_DEFAULTS.values():
        return value
    current = _KLING_SHOT_DEFAULTS[number]
    if value == current or node._has_incoming_parameter_connection("kling_output_file"):
        return value
    return current


def fresh(node, shot_number=0):
    values = deepcopy(node._hmb_row_defaults)
    values[RECOVERY] = {**values[RECOVERY], "journal_id": str(uuid4())}
    values[OWNER] = str(uuid4())
    if shot_number:
        values["output_file"] = node._default_output_filename(values["output_format"], shot_number)
        values["last_frame_file"] = node._default_last_frame_filename(shot_number)
        values["kling_output_file"] = _KLING_SHOT_DEFAULTS[shot_number]
    return values


def values_for(node, target):
    k = key(target)
    if k == active(node):
        return capture(node)
    saved = state(node)["pages"].get(k)
    if saved is None:
        return fresh(node, target.get("shot_number", 0))
    if not isinstance(saved, dict) or not isinstance(saved.get(OWNER), str) or not saved[OWNER]:
        raise ValueError("샷별 저장 상태가 올바르지 않습니다.")
    number = target.get("shot_number", 0)
    values = {**fresh(node, number), **deepcopy({a: saved[a] for a in FIELDS if a in saved})}
    node._normalize_shot_output(values, number)
    if "kling_output_file" in values:
        values["kling_output_file"] = kling_shot_output(node, values["kling_output_file"], number)
    return values


def settings_view(node, shot):
    """Expose one exact manager row without leaking provider details to Prompt."""
    catalog = node._hmb_available_seedance_shot_catalog(node._hmb_shot_catalog_snapshot)
    row = node._hmb_seedance_catalog_shot(catalog, shot["channel_uuid"], shot["shot_uuid"])
    if not row or row["number"] != shot["number"] or row["name"] != shot["name"]:
        return None
    target = identity(catalog, row)
    return node._hmb_row_runs.get(key(target)) or read_page(node, target)


def saved_shots(node, channel):
    """Authorized inactive rows, in catalog order. Never open or mint a row."""
    if (not channel or not isinstance(getattr(node, "_hmb_row_runs", None), dict)
            or getattr(node, "_hmb_node_deleted", False) or node._hmb_seedance_routing_mode() != "shot"):
        return {}
    current = node._shot_identity()
    if current.get("channel_uuid") != channel or not current.get("shot_uuid"):
        return {}
    pages = state(node)["pages"]
    if not pages:
        return {}
    catalog = node._hmb_available_seedance_shot_catalog(node._hmb_shot_catalog_snapshot)
    result = {}
    for row in catalog.get("shots", ()):
        uid = row.get("shot_uuid")
        if uid == current["shot_uuid"] or not node._hmb_seedance_catalog_shot(catalog, channel, uid):
            continue
        target = identity(catalog, row)
        stored = pages.get(key(target))
        if isinstance(stored, dict) and isinstance(stored.get(OWNER), str) and stored[OWNER]:
            result[uid] = target, stored
    return result


def completed_shot(node, target, stored):
    """Read an exact saved completion with the Generator's normal privacy checks."""
    source = stored.get("HMB_GENERATED_VIDEO_SOURCE")
    if (not isinstance(source, dict) or source.get("completed") is not True
            or str(source.get("generation_id", "")).startswith("job-mybox-")
            or key(source) != key(target)):
        return None, {}
    page = read_page(node, target)
    page._hmb_my_box_controller_instance = None
    page._hmb_generated_video_source = deepcopy(source)
    snapshot = page._hmb_generated_video_source_snapshot()
    if not snapshot or key(snapshot) != key(target):
        return None, {}
    return page, snapshot


def _runtime(node):
    return ({k: getattr(node, k, None) for k in RUNTIME},
            {k: node.parameter_output_values[k] for k in RESULTS if k in node.parameter_output_values})


def _restore_runtime(node, saved):
    attrs, outputs = saved
    for k in RUNTIME:
        setattr(node, k, attrs.get(k))
    for name in RESULTS:
        if name not in outputs:
            node.parameter_output_values.pop(name, None)
    node.parameter_output_values.update(outputs)
    for name in ("was_successful", "result_details"):
        node.parameter_values[name] = outputs.get(name, False if name == "was_successful" else "")


def _merged_history(current, incoming):
    """Keep the most recent removals even if an older worker delivers a video."""
    from _hmb_client_review_media import _card_ids, _GALLERY_LIMIT

    if not isinstance(incoming, dict) or not incoming.get("scope"):
        return current
    if not isinstance(current, dict) or current.get("scope") != incoming["scope"]:
        return deepcopy(incoming)
    def combine(field):
        return list(dict.fromkeys(_card_ids(current.get(field)) + _card_ids(incoming.get(field))))
    removed = combine("removed")[:_GALLERY_LIMIT]
    previous = _card_ids(current.get("ids"))
    new = [k for k in _card_ids(incoming.get("ids")) if k not in previous]
    ids = [k for k in new + previous if k not in removed][:_GALLERY_LIMIT]
    merged = {**current, "ids": ids, "removed": removed}
    waiting = [k for k in combine("pending_ids") if k not in removed and k not in ids]
    merged.pop("pending_ids", None)
    if waiting and len(ids) < _GALLERY_LIMIT:
        merged["pending_ids"] = waiting[:_GALLERY_LIMIT - len(ids)]
    return merged


def _project(node, values, runtime=None, *, previous=None):
    """Project an already authored page without invoking model-reset callbacks."""
    # Only settings are compared for native UI updates. Keep record hydration
    # out of this second pass over the page that was just captured.
    if previous is None:
        previous = {name: node.get_parameter_value(name) for name in values if name in SETTINGS}
    node.parameter_values.update(values)
    _restore_runtime(node, runtime or (deepcopy(node._hmb_row_initial_runtime), {}))
    if runtime is None:
        node._hmb_generated_video_source = deepcopy(values.get("HMB_GENERATED_VIDEO_SOURCE") or {})
    node.parameter_output_values["HMB_GENERATED_VIDEO_SOURCE"] = deepcopy(values.get("HMB_GENERATED_VIDEO_SOURCE") or {})
    node.parameter_output_values["draft_job_id"] = values.get("draft_job_id", "")
    if node._runtime_node_is_live(require_registered=True):
        for name in SETTINGS:
            if name in values and previous.get(name) != values[name]:
                routing.publish_source_widget_view(node, name, values[name])


def change_page(node, target):
    """Swap native controls only after checking the new identity and its saved page."""
    source, dest = active(node), key(target)
    if source == dest:
        return
    values = values_for(node, target)
    pages = dict(state(node)["pages"])
    _cancel_preview(node)
    pages[source] = capture(node)
    pages.pop(dest, None)
    node._hmb_row_runtime[source] = _runtime(node)
    previous = source if source != ONLY else state(node).get("last", "")
    persist(node, pages=pages, last=dest if dest != ONLY else previous, expanded=True)
    _project(node, values, node._hmb_row_runtime.pop(dest, None), previous=pages[source])
    node._hmb_row_changed = True


def after_change(node):
    if not getattr(node, "_hmb_row_changed", False):
        return
    node._hmb_row_changed = False
    selected = active(node)
    if selected not in node._hmb_row_runs:
        node._claim_generation_recovery_journal(node.get_parameter_value(RECOVERY))
    if getattr(node, "_hmb_row_opening", False):
        # Row selection only changes the view. Physical wires belong to the
        # manager and are revalidated on topology changes, Reset and Run.
        node._hmb_remote_prompt_route = node._current_remote_prompt_route()
        node._hmb_refresh_managed_prompt_projection()
    node._update_parameter_visibility(preserve_saved_auto=True)
    gallery = node._hmb_video_gallery
    history = node.get_parameter_value(HISTORY)
    if isinstance(history, dict) and history.get("version") == 1:
        gallery.stage_history(history)
    node._bind_video_history()
    gallery.restore(node)
    if selected not in node._hmb_row_runs:
        node._restore_generation_recovery_preview()
    node.emit_parameter_changes()


def initialize(node):
    node._hmb_row_runs = {}
    node._hmb_row_runtime = {}
    node._hmb_row_request = ""
    node._hmb_row_error = ""
    node._hmb_row_checks = {}
    node._hmb_row_commands = set()
    node._hmb_row_defaults = capture(node)
    node._hmb_row_initial_runtime = deepcopy(_runtime(node)[0])


def extra_node(node):
    """Flow insertion order, not the node's display name, decides the initial manager."""
    _, nodes = routing._same_flow_nodes(node)
    for other in nodes:
        if other is node:
            break
        if (not getattr(other, "_hmb_node_deleted", False)
                and hasattr(other, "_hmb_row_defaults")):
            return True
    return False


def layout(node, parameter, count):
    height = 64 + 42 * count
    for name in ("height", "min_height", "max_height", "widget_height", "default_height", "preferred_height", "initial_height"):
        if parameter.ui_options.get(name) != height:
            parameter.update_ui_options_key(name, height)
    # Preserve the user's width and resize. Subtract precisely what we added on
    # the previous layout, even after a save/reopen or repeated catalogue echoes.
    size = node.metadata.get("size")
    if not isinstance(size, dict) or type(size.get("height")) not in (float, int):
        return
    delta = max(0, 42 * count - 38)
    prior = node.metadata.get(GEOMETRY, 0)
    if type(prior) is not int or prior not in {0, 4, 46, 88, 130, 172}:
        prior = 0
    base = max(1, size["height"] - prior)
    auto = getattr(node, "_hmb_generator_start_height", None)
    if auto is not None:
        # A saved or manually resized rectangle belongs to the author. Only
        # untouched new nodes adapt their base when the catalog binds.
        if size.get("width") != START_WIDTH or base != auto:
            node._hmb_generator_start_height = None
        else:
            base = node._hmb_generator_start_height = BINDING_HEIGHT if count else ONLY_HEIGHT
    if prior != delta or base + delta != size["height"]:
        node.metadata = {**node.metadata, GEOMETRY: delta, "size": {
            **size, "height": base + delta}}


_DISPLAY_FIELDS = (
    "model_id", "mode", "task", "resolution", "ratio", "duration", "generate_audio",
    "return_last_frame", "local_video_upload_service", "output_format", "kling_audio_source",
    "kling_dynamic_range",
)


def _display_page(node, record, number):
    """A small, read-only equivalent of the visible fields of read_page.

    Do not hydrate an unopened page, mint a journal, read media or borrow a
    missing value from the current editor. Only the filename is shown.
    """
    defaults = node._hmb_row_defaults
    page = {}
    for name in _DISPLAY_FIELDS:
        value = record.get(name, defaults.get(name))
        if type(value) in (bool, int) or (isinstance(value, str) and len(value) <= 64 and value.isprintable()):
            page[name] = value
    if page.get("model_id") == "Kling 4.0":
        output = "kling_output_file"
        filename = kling_shot_output(node, record.get(output, _KLING_SHOT_DEFAULTS[number]), number)
    elif page.get("model_id") in ("Seedance 2.5", "Seedance 2.6"):
        output = "output_file"
        node._normalize_shot_output(page, number)
        filename = node._managed_shot_filename(
            output, record.get(output, defaults.get(output)), page.get("output_format"), number, model_id=page["model_id"])
    else:
        return {}
    if (isinstance(filename, str) and filename.isprintable() and len(filename) <= 4096
            and not re.search(r"://|[?#]|^(?:data|blob):", filename, re.I)):
        basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
        if basename and len(basename) <= 255:
            page[output] = basename
    return page


def _display_row(node, pages, target, current, gallery):
    from _hmb_client_review_media import _card_ids, _gallery_scope

    # A replacement shot can reuse the channel, slot and gallery runtime.
    # Identify it even if the native gallery has not finished rebinding.
    scope = _gallery_scope(target)
    if not scope:
        return {}
    k = key(target)
    run = node._hmb_row_runs.get(k)
    if run is not None:
        if getattr(run, "_hmb_run_key", None) != k:
            return {}
        record = run.parameter_values
    elif k == current:
        record = node.parameter_values
    elif k in pages:
        record = pages[k]
        if not isinstance(record, dict) or not isinstance(record.get(OWNER), str) or not record[OWNER]:
            return {}
    else:
        record = {}
    result = {"display_page": _display_page(node, record, target["shot_number"]), "gallery_scope": scope}
    if gallery is not None:
        result.update(gallery_channel=gallery.channel, gallery_runtime_id=gallery.runtime)
        # An ID can confirm a card the widget already holds. Never copy URLs,
        # pending/private cards or an unrelated page's unscoped history.
        history = record.get(HISTORY)
        if (run is None and isinstance(history, dict) and history.get("version") == 1
                and history.get("scope") == scope and not history.get("pending_ids")):
            ids = _card_ids(history.get("ids"))
            if (ids and ids[0] == history["ids"][0] and ids[0] not in _card_ids(history.get("removed"))
                    and (k != current or ids[0] in gallery.items)):
                result["gallery_latest_id"] = ids[0]
    return result


def view(node, catalog, fields):
    selected = node._hmb_seedance_requested_shot_identity()
    channel = (catalog or {}).get("channel_uuid", "")
    saved = state(node)
    last = saved.get("last", "")
    locks = {key(i) for i in fields.get("shot_edit_locks", [])}
    rows = []
    if fields.get("execution_mode") == "shot" and channel == selected.get("channel_uuid"):
        from _hmb_client_review_media import _gallery_scope

        current = key(selected)
        bound = current != ONLY and current == key(fields.get("shot", {}))
        gallery = getattr(node, "_hmb_video_gallery", None)
        if gallery is not None and (not gallery.scope or gallery.scope != _gallery_scope(selected)):
            gallery = None
        for shot in sorted(catalog["shots"], key=lambda item: item["number"]):
            target = identity(catalog, shot)
            k = key(target)
            running = k in node._hmb_row_runs
            check = node._hmb_row_checks.get(k, {})
            rows.append({"shot_uuid": shot["shot_uuid"], "number": shot["number"], "name": shot["name"],
                         "running": running, "locked": running or k in locks,
                         "status": "running" if running else check.get("status", ""),
                         "detail": check.get("detail", ""),
                         **(_display_row(node, saved["pages"], target, current, gallery) if bound else {})})
    value = {"rows": rows, "last_shot_uuid": last.split(":")[-1] if last.startswith(channel + ":") else "",
             # The selected page stays mounted, even for older folded saves.
             "expanded": True,
             "request_id": node._hmb_row_request, "error": node._hmb_row_error}
    if rows and node._hmb_row_request:
        # The SDK delivers visibility and header events independently. Tell
        # the widget which native output row belongs to the confirmed page.
        value["editor_output"] = "output_file" if node._selected_model_is_seedance() else "kling_output_file"
        # Native combobox text can arrive one paint after the layout change.
        value["editor_model"] = node.get_parameter_value("model_id")
    if getattr(node, "_hmb_row_view", None) != value:
        node._hmb_row_revision = getattr(node, "_hmb_row_revision", 0) + 1
        node._hmb_row_view = value
    return {**value, "revision": node._hmb_row_revision}


def checked(node, result):
    if result.get("phase") != "complete":
        return
    node._hmb_row_checks = {
        key(r): {"status": r.get("status", ""), "detail": " · ".join(
            str(issue.get("message", "")) for issue in r.get("issues", [])[:3])[:360]}
        for r in result.get("rows", []) if r.get("shot_uuid")
    }
    node._sync_seedance_shot_widget(emit_change=True)


def read_page(node, target):
    """Build a view with the native class' validators but no writable editor."""
    page = object.__new__(node._hmb_row_execution_type)
    page.__dict__.update(node.__dict__)
    page._hmb_row_parent = node
    page._hmb_run_key = key(target)
    page._hmb_row_runs = {}
    page._hmb_row_runtime = {}
    page._hmb_row_task = None
    page._hmb_run_status = {}
    page._hmb_render_edit_lock = None
    page._hmb_allow_prompt_edits = False
    page._hmb_shot_catalog_snapshot = deepcopy(node._hmb_shot_catalog_snapshot)
    page.metadata = {**node.metadata, MODE: {"schema": node._hmb_row_mode_schema, "version": 1,
                                          "mode": "shot", "revision": 1, **target}}
    page.parameter_values = dict(node.parameter_values)
    page.parameter_output_values = {}
    page.parameter_values.pop(STORE, None)
    values = values_for(node, target)
    # Apply automatic shot suffixes to the working copy, just as opening a
    # visible row does. Migration still verifies the exact archived values.
    for name in ("output_file", "last_frame_file"):
        if name in values:
            values[name] = node._managed_shot_filename(
                name, values[name], values["output_format"], target["shot_number"], model_id=values.get("model_id"))
    page.parameter_values.update(values)
    for name in ("channel_uuid", "shot_uuid", "shot_number", "shot_name"):
        page.parameter_values["shot_channel_uuid" if name == "channel_uuid" else name] = target[name]
    page.parameter_values["shot_selector"] = f"{target['shot_number']:02d} · {target['shot_name']}"
    runtime = _runtime(node) if page._hmb_run_key == active(node) else node._hmb_row_runtime.get(page._hmb_run_key)
    _restore_runtime(page, runtime or (deepcopy(node._hmb_row_initial_runtime), {}))
    return page


class _RowStatus:
    """SDK execution status for an isolated job, without touching the visible Status group."""

    def __init__(self, page):
        self.page = page

    def set_execution_result(self, *, was_successful, result_details):
        values = {"was_successful": bool(was_successful), "result_details": str(result_details or "")}
        self.page.parameter_values.update(values)
        self.page.parameter_output_values.update(values)

    def clear_execution_status(self, initial_message=None):
        self.set_execution_result(was_successful=False, result_details=initial_message)

    def append_to_result_details(self, additional_text, separator="\n"):
        current = self.page.parameter_output_values
        details = separator.join(filter(None, (current.get("result_details"), str(additional_text))))
        self.set_execution_result(was_successful=current.get("was_successful"), result_details=details)


class RowExecution:
    """An execution owned by one UUID, never a second canvas node or a web request."""

    def _draft_owner_id(self):
        if routing._registered_row_parent(self) is self:
            return self.get_parameter_value(OWNER) or ""
        return super()._draft_owner_id()

    def _claim_generation_recovery_journal(self, checkpoint):
        if routing._registered_row_parent(self) is self:
            return checkpoint
        return super()._claim_generation_recovery_journal(checkpoint)

    def _runtime_node_is_live(self, *, require_registered=False):
        parent = self._hmb_row_parent
        return (not self._hmb_node_deleted and parent._hmb_row_runs.get(self._hmb_run_key) is self
                and parent._runtime_node_is_live(require_registered=True))

    @property
    def is_cancellation_requested(self):
        return not self._runtime_node_is_live() or bool(self._hmb_row_parent.is_cancellation_requested)

    def _capture_imageasset_project_selection(self):
        # The engine owns the actual edges. Only the presentation of the
        # selected shot may change between preparation and submission.
        result = self._hmb_row_parent._capture_imageasset_project_selection()
        if self._hmb_row_parent._hmb_seedance_routing_mode() != "shot":
            raise ValueError("제네레이터의 바인딩을 확인하세요.")
        source = self._hmb_row_parent._hmb_shot_catalog_snapshot
        target = self._shot_identity()
        if not self._hmb_seedance_catalog_shot(source, target["channel_uuid"], target["shot_uuid"]):
            raise ValueError("렌더 대상 샷이 변경됐습니다.")
        return {**result, "mode_guard": {"mode": "shot", "channel_uuid": target["channel_uuid"],
                                         "shot_uuid": target["shot_uuid"]}}

    def _has_incoming_parameter_connection(self, name):
        return self._hmb_row_parent._has_incoming_parameter_connection(name)

    def _reconcile_shared_shot_routing(self, *, strict=False):
        # A worker never changes the visible row or its wiring.
        if strict and not self._runtime_node_is_live():
            raise ValueError("더 이상 사용할 수 없는 제네레이터입니다.")
        return {"ok": True, "code": "row", "changed": 0}

    def set_parameter_value(self, param_name, value, **kwargs):
        # Native parameter traits target the visible controls. All worker
        # writes are internal outputs/checkpoints, never an authored UI edit.
        self.parameter_values[param_name] = value
        if param_name in RECORDS:
            self._hmb_publish_row()

    def publish_update_to_parameter(self, *args, **kwargs):
        pass

    def emit_parameter_changes(self):
        pass

    def _update_parameter_visibility(self, *args, **kwargs):
        pass

    def _schedule_draft_final_status_sync(self, *args, **kwargs):
        return False

    def _synchronize_model_resolution(self, *, preserve_saved_auto=False):
        return self._hmb_row_model_id()

    def _set_status_results(self, *, was_successful, result_details, **kwargs):
        self._execution_succeeded = was_successful
        self._hmb_run_status = {"status": "succeeded" if was_successful else "error",
                                "detail": str(result_details or "")[:360]}
        self.status_component.set_execution_result(was_successful=was_successful, result_details=result_details)
        self._hmb_publish_row()

    def _sync_seedance_shot_widget(self, *args, **kwargs):
        self._hmb_publish_row()

    def _hmb_publish_row(self, *, final=False):
        if not self._runtime_node_is_live():
            return
        owner = self._hmb_row_parent
        k = self._hmb_run_key
        if self._hmb_run_status:
            owner._hmb_row_checks[k] = dict(self._hmb_run_status)
        # Do not copy a draft/response from the currently visible row into
        # this run or overwrite another row's settings on a late completion.
        record = {name: deepcopy(self.get_parameter_value(name)) for name in RECORDS if name != HISTORY}
        if k == active(owner):
            owner.parameter_values.update(record)
            owner.parameter_output_values.update({name: record[name] for name in ("draft_job_id", "HMB_GENERATED_VIDEO_SOURCE")})
            _restore_runtime(owner, _runtime(self))
            if final:
                owner.parameter_values[HISTORY] = _merged_history(owner.parameter_values.get(HISTORY),
                                                                   self.parameter_values.get(HISTORY))
                for name in RESULTS:
                    if name in self.parameter_output_values:
                        owner.publish_update_to_parameter(name, self.parameter_output_values[name])
                owner._restore_local_video_gallery()
                owner._hmb_video_gallery.select_latest(owner, self._hmb_video_gallery.latest_id)
            owner._sync_seedance_shot_widget(emit_change=True)
        else:
            saved = state(owner)["pages"]
            previous = saved.get(k)
            if not previous:
                previous = capture(self)
            if final:
                record[HISTORY] = _merged_history(previous.get(HISTORY), self.parameter_values.get(HISTORY))
            if final or any(previous.get(n) != v for n, v in record.items()):
                persist(owner, pages={**saved, k: {**previous, **record}})
            owner._hmb_row_runtime[k] = _runtime(self)
            if final and self._hmb_video_gallery.latest_id:
                owner._hmb_video_gallery.refresh_expanded(owner, self._hmb_video_gallery.scope,
                                                          self._hmb_video_gallery.latest_id)


def _prepare_run(node, target):
    from _hmb_client_review_media import LocalVideoGallery

    page = read_page(node, target)
    page._generation_run_active = threading.Event()
    page._generation_refresh_lock = threading.Lock()
    page._generation_refresh_running = False
    page._broker_action_lock = threading.Lock()
    page._broker_action_running = False
    page._broker_bridge_instance = None
    page._hmb_video_gallery = LocalVideoGallery()
    page._hmb_my_box_controller_instance = None
    page._hmb_recovery_journal_owner_id = ""
    page._hmb_only_shot_catalog_task = None
    page._hmb_review_case_id = ""
    page._hmb_review_stage_seconds = {}
    page._hmb_review_sync_jobs = set()
    page._hmb_review_sync_lock = threading.Lock()
    page._hmb_draft_finalize_task = None
    page._hmb_draft_finalize_pending = False
    page._hmb_draft_final_context = None
    page._hmb_draft_final_status_future = None
    page._hmb_project_selection_guard = None
    page._hmb_model_reset_request = None
    page._hmb_managed_agent_request = None
    page._hmb_expected_agent_result = None
    page._hmb_before_resolve_images = None
    page._hmb_generation_run_origin = {}
    page._temporary_video_uploads = []
    page._temporary_tos_video_uploads = []
    page._detached_submission_tasks = set()
    page._hmb_reference_upload_lease_id = ""
    page._submission_outcome_unknown = False
    page.status_component = _RowStatus(page)
    for name in ("_output_file", "_kling_output_file", "_last_frame_file"):
        destination = copy(getattr(page, name))
        destination._node = page
        setattr(page, name, destination)
    return page


def _finish_run(node, page):
    k = page._hmb_run_key
    routing.set_shot_edit_lock(page, None)
    if node._hmb_row_runs.get(k) is not page:
        return
    try:
        page._hmb_publish_row(final=True)
    finally:
        node._hmb_row_runs.pop(k, None)
        if not node._hmb_node_deleted and node._runtime_node_is_live(require_registered=True):
            if active(node) == k:
                node._claim_generation_recovery_journal(node.get_parameter_value(RECOVERY))
            node._sync_seedance_shot_widget(emit_change=True)
            if page._hmb_run_status.get("status") == "succeeded":
                # The worker's early notification can precede its final commit.
                # Reconcile from the physical owner only once the row is durable.
                try:
                    snapshot = page._hmb_generated_video_source_snapshot()
                    routing.reconcile_completed_video_routes(node, completed=snapshot if key(snapshot) == k else None)
                except Exception:
                    _LOG.debug("Completed Shot routing deferred", exc_info=True)


async def _execute(node, page):
    try:
        if page._runtime_node_is_live():
            # A collapsed row can be run without first mounting its controls.
            # Apply the same completed-input rule as its visible Run button.
            draft = page._draft_ui_state()
            if draft.get("run_locked") or draft.get("render_completed"):
                page._hmb_run_status = {"status": "completed", "detail": "같은 입력의 렌더가 이미 완료되었습니다."}
                return
            page._bind_video_history()
            await page.aprocess()
    except asyncio.CancelledError:
        raise
    except Exception:
        _LOG.exception("Generator run failed on %s", page._hmb_run_key)
        page._hmb_run_status = {"status": "error", "detail": "샷 실행을 완료하지 못했습니다. 기존 작업을 확인하세요."}
    finally:
        _finish_run(node, page)


def start(node, target):
    loop = asyncio.get_running_loop()
    k = key(target)
    if k in node._hmb_row_runs:
        return
    if (k == active(node) and node._render_edit_operation_active()) or node._hmb_model_reset_request:
        raise ValueError("기존 작업을 먼저 확인하세요.")
    routing.assert_shot_editable(node, target["channel_uuid"], target["shot_uuid"])
    page = _prepare_run(node, target)
    # A run can be started directly on a row that has never been opened.
    # Materialize its identity before yielding so a simultaneous Open sees
    # the same Draft owner and recovery journal as the pending worker.
    if k != active(node) and k not in state(node)["pages"]:
        persist(node, pages={**state(node)["pages"], k: capture(page)})
    with node._generation_refresh_lock:
        if k in node._hmb_row_runs:
            return
        if k == active(node) and node._render_edit_operation_active():
            raise ValueError("현재 샷이 작업 중입니다.")
        node._hmb_row_runs[k] = page
    node._hmb_row_checks.pop(k, None)
    try:
        page._hmb_row_task = loop.create_task(_execute(node, page))
        # Cancellation before the coroutine starts must also release the row.
        page._hmb_row_task.add_done_callback(lambda task: _finish_run(node, page)
                                              if node._hmb_row_runs.get(k) is page else None)
    except BaseException:
        node._hmb_row_runs.pop(k, None)
        raise


def reset_inactive(node, target):
    """Use an isolated projection, never swap the visible native controls for a reset."""
    k = key(target)
    saved = state(node)["pages"]
    if k not in saved:
        return  # A never-opened, never-run page already has its initial state.
    page = read_page(node, target)
    page._generation_run_active = threading.Event()
    page.status_component = _RowStatus(page)
    page._rearm_shot_page(k, mounted=False)
    # Copy back only the reset records. read_page may have calculated display
    # names and defaults that should not replace the user's authored settings.
    records = {name: deepcopy(page.get_parameter_value(name)) for name in RECORDS
               if name not in (HISTORY, "HMB_GENERATED_VIDEO_SOURCE")}
    if active(node) == k or k in node._hmb_row_runs or state(node)["pages"].get(k) is not saved[k]:
        raise ValueError("샷의 상태가 변경됐습니다. 목록에서 다시 선택하세요.")
    persist(node, pages={**state(node)["pages"], k: {**saved[k], **records}})
    node._hmb_row_runtime[k] = _runtime(page)


def _cancel_preview(node):
    pending = getattr(node, "_hmb_row_preview_task", None)
    if pending is not None:
        node._hmb_row_preview_task = None
        if not pending.done():
            pending.get_loop().call_soon_threadsafe(pending.cancel)


def retire(node):
    _cancel_preview(node)
    for page in tuple(getattr(node, "_hmb_row_runs", {}).values()):
        page._hmb_node_deleted = True
        routing.set_shot_edit_lock(page, None)
        page._hmb_video_gallery.close()
        if page._hmb_row_task is not None:
            page._hmb_row_task.cancel()
    getattr(node, "_hmb_row_runs", {}).clear()


def handle(node, command):
    """Commands are ephemeral. Never turn an editor echo or saved value into Run."""
    if not node._runtime_node_is_live(require_registered=True):
        return
    nonce = command.get("request_id")
    if not isinstance(nonce, str) or not re.fullmatch(r"[\w-]{1,128}", nonce):
        return
    if nonce in node._hmb_row_commands:
        return
    fields = node._hmb_seedance_mode_widget_fields()
    publish = True
    opening_gallery = None
    try:
        if (command.get("version") != 1 or command.get("expected_instance") != fields["execution_mode_instance"]
                or type(command.get("expected_revision")) is not int
                or command["expected_revision"] != fields["execution_mode_revision"]
                or fields["execution_mode"] != "shot"):
            raise ValueError("샷 연결이 변경됐습니다. 현재 목록에서 다시 선택하세요.")
        catalog = node._hmb_available_seedance_shot_catalog(node._hmb_shot_catalog_snapshot)
        row = node._hmb_seedance_catalog_shot(catalog, command.get("channel_uuid"), command.get("shot_uuid"))
        if not row or command.get("catalog_generation", catalog.get("generation")) != catalog.get("generation"):
            raise ValueError("사용 가능한 샷 목록이 바뀌었습니다.")
        target = identity(catalog, row)
        action = command.get("action")
        node._hmb_row_commands.add(nonce)
        if action in ("open", "close") and key(target) == active(node):
            # Ignore re-selection and legacy collapse events. Do not replace
            # the last acknowledgement, save the page, or refresh the widget.
            publish = False
            return
        node._hmb_row_request = nonce
        node._hmb_row_error = ""
        if action == "run":
            start(node, target)
        elif action == "reset":
            if not node._hmb_reset_selected_shot(target):
                raise ValueError("초기화할 샷을 다시 선택하세요.")
            # The active preview already published the command acknowledgement.
            publish = key(target) != active(node)
        elif action == "open":
            if node._hmb_model_reset_request or node._render_edit_operation_active():
                raise ValueError("현재 작업 확인 후 이동하세요.")
            opening_gallery = node._hmb_video_gallery
            opening_gallery.begin_row_open()
            node._hmb_row_opening = True
            try:
                previous = node._hmb_seedance_mode_intent()
                node._hmb_commit_seedance_mode(target["shot_uuid"], available_catalog=catalog)
                node._hmb_carry_only_prompt_stamp(previous)
                node._apply_seedance_shot_selection(target["shot_uuid"], fallback_to_available=False,
                                                    available_catalog=catalog)
                # No graph pass runs on a view switch. Commit the validated
                # subscription too, or the next upstream edit waits for
                # hydration of the previously displayed shot indefinitely.
                if key(node._shot_identity()) == key(target):
                    routing._mark_authoritative(node)
            finally:
                node._hmb_row_opening = False
        else:
            raise ValueError("선택한 샷을 확인하세요.")
    except ValueError as exc:
        node._hmb_row_error = str(exc)[:160]
    except Exception:
        _LOG.exception("Could not handle Generator row action")
        node._hmb_row_error = "샷 상태를 확인하지 못했습니다. 다시 연결하세요."
    finally:
        try:
            if publish:
                node._hmb_row_request = nonce
                node._sync_seedance_shot_widget(emit_change=True)
        finally:
            node._hmb_row_ready_draft = None
            if opening_gallery is not None:
                opening_gallery.end_row_open(node)
