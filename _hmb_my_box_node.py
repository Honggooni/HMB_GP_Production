"""Only-mode private video controller. No production project/review side effects."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from copy import deepcopy
import hashlib
import json
import ntpath
import os
from pathlib import Path
import re
import sys
import threading
import time
from typing import Any
from uuid import uuid4

import _hmb_broker_config as broker_config
import _hmb_my_box as protocol
import _hmb_reference_leases as reference_leases
import _hmb_queue_admission as queue

TITLE_PARAMETER = "my_box_title"
SOURCE_PARAMETER = "my_box_source_task_id"
CHECKPOINT_PARAMETER = "HMB_MY_BOX_CHECKPOINT"
CHECKPOINT_SCHEMA = "hmb-only-my-box-local-checkpoint-v1"
_JOURNAL_ID = re.compile(r"[a-f0-9]{32}\Z")
_SHA = re.compile(r"[a-f0-9]{64}\Z")
_STAGES = frozenset(("prepared", "submitting", "polling", "remote_completed", "local_succeeded", "failed", "not_submitted", "interrupted"))
_STATUSES = protocol.JOB_ACTIVE_STATUSES | protocol.JOB_SUCCESS_STATUSES | protocol.JOB_FAILURE_STATUSES | {"not_submitted", "cancelled_locally", "timed_out"}
_REFRESH_RETRY_STATUSES = frozenset((429, 503, 504))
_REFRESH_TIMEOUTS = (300.0, 6.0, 30.0)
_REFRESH_RETRY_DELAY = 2.0
_REFRESH_WINDOW = sum(_REFRESH_TIMEOUTS) + _REFRESH_RETRY_DELAY * (len(_REFRESH_TIMEOUTS) - 1)
_FIELDS = frozenset(("schema", "version", "journal_id", "revision", "selection", "broker_server_url", "client_request_id", "job_id", "stage", "status", "model_id", "task", "output_format", "output_file", "saved_file_sha256", "saved_frame", "request_fingerprint", "render_input_sha256", "updated_at_ms", "draft_preview", "draft_source_task_id", "draft_source", "draft_final", "draft_final_resolution", "draft_outputs", "reference_lease_id", "queue_only_headers"))


def _preview_task_id(cp: dict[str, Any]) -> str:
    return cp.get("job_id", "") if cp.get("draft_preview") else cp.get("draft_source_task_id", "")


def _has_stock_draft_source(projection: dict[str, Any]) -> bool:
    return any(slot.get("stock_request_required") is True
        for slot in (projection, *projection.get("finals_by_resolution", {}).values()))


def _host(node: Any) -> Any:
    # Imported lazily after the node module finishes defining its native class.
    for cls in type(node).__mro__:
        module = sys.modules.get(cls.__module__)
        if module is not None and hasattr(module, "_SeedanceDraftOutputDestination"):
            return module
    import HMBSeedanceGeneration
    return HMBSeedanceGeneration


def is_selected(node: Any) -> bool:
    """Pure selection predicate: an unavailable Shot is never an Only fallback."""
    try:
        project = node.get_parameter_value("only_project")
        if not isinstance(project, str) or project.strip() != protocol.MY_BOX_LABEL:
            return False
        routing_mode = getattr(node, "_hmb_seedance_routing_mode", None)
        return (node._hmb_seedance_execution_mode() == "only"
                and (not callable(routing_mode) or routing_mode() != "waiting"))
    except (AttributeError, KeyError, TypeError, ValueError):
        return False  # Partial native construction is never private authority.


def install_parameters(node: Any) -> None:
    m = _host(node)
    for name, label, default, tooltip in (
        (TITLE_PARAMETER, "My Box Title", "Only video", "Private video title. This does not create a production Shot."),
        (SOURCE_PARAMETER, "My Box Source Task ID", "", "Legacy saved value; new renders use Reference Videos."),
    ):
        node.add_parameter(m.ParameterString(name=name, default_value=default, allowed_modes={m.ParameterMode.PROPERTY},
            tooltip=tooltip, hide=True, hide_property=(name == SOURCE_PARAMETER),
            ui_options={"display_name": label, "hide_handles": True, "hide": True,
                        "hide_property": name == SOURCE_PARAMETER}))
    node.add_parameter(m.ParameterDict(name=CHECKPOINT_PARAMETER, default_value={}, allowed_modes={m.ParameterMode.PROPERTY},
        settable=False, serializable=True, hide=True, hide_property=True, hide_label=True,
        ui_options={"hide": True, "hide_property": True, "hide_label": True, "hide_handles": True}))


def normalize_checkpoint(raw: Any) -> dict[str, Any]:
    if not raw:
        return {}
    if not isinstance(raw, dict) or set(raw) - _FIELDS or raw.get("schema") != CHECKPOINT_SCHEMA or type(raw.get("version")) is not int or raw["version"] != 1:
        raise ValueError("The private My Box recovery record is invalid. No request was submitted.")
    if (not isinstance(raw.get("journal_id"), str) or not _JOURNAL_ID.fullmatch(raw["journal_id"])
            or raw.get("stage") not in _STAGES or raw.get("status") not in _STATUSES
            or type(raw.get("revision")) is not int or not 0 <= raw["revision"] <= 2_147_483_647
            or type(raw.get("updated_at_ms")) is not int or raw["updated_at_ms"] < 0):
        raise ValueError("The private My Box recovery identity is invalid.")
    protocol.normalize_selection(raw.get("selection"))
    if "queue_only_headers" in raw:
        queue.identity(raw["queue_only_headers"])
    broker_config.normalize_broker_base_url(raw.get("broker_server_url"))
    for field, limit in (("client_request_id", 256), ("model_id", 256), ("task", 128), ("output_file", 4096)):
        value = raw.get(field)
        if not isinstance(value, str) or not value or len(value) > limit or re.search(r"[\x00-\x1f\x7f]", value):
            raise ValueError("The private My Box recovery field is invalid.")
    if protocol.IDENTIFIER.fullmatch(raw["client_request_id"]) is None or raw["client_request_id"].startswith("job-mybox-"):
        raise ValueError("The private My Box client request ID is invalid.")
    for field in ("job_id", "draft_source_task_id"):
        if raw.get(field) and (not isinstance(raw[field], str) or protocol.TASK_ID.fullmatch(raw[field]) is None):
            raise ValueError("The private My Box Task identity is invalid.")
    if raw.get("output_format") not in {"mp4", "mov"} or raw["output_file"].startswith(("http:", "https:", "data:")):
        raise ValueError("The private My Box local destination is invalid.")
    for field in ("saved_file_sha256", "request_fingerprint", "render_input_sha256"):
        if raw.get(field) and (not isinstance(raw[field], str) or _SHA.fullmatch(raw[field]) is None):
            raise ValueError("The private My Box recovery checksum is invalid.")
    if "saved_frame" in raw:
        frame = raw["saved_frame"]
        if (not isinstance(frame, dict) or set(frame) != {"journal_id", "workspace_id", "job_id", "sha256"}
                or raw["stage"] != "local_succeeded" or not raw.get("job_id") or not raw.get("saved_file_sha256")
                or frame["journal_id"] != raw["journal_id"] or frame["workspace_id"] != raw["selection"]["workspace_id"]
                or frame["job_id"] != raw["job_id"]
                or not isinstance(frame["sha256"], str) or not _SHA.fullmatch(frame["sha256"])):
            raise ValueError("The private My Box last-frame receipt is invalid.")
    # Final metadata is a bounded, validated protocol projection, never raw detail.
    for field in ("draft_final", "draft_source"):
        if field in raw and not isinstance(raw[field], dict):
            raise ValueError("The private My Box Draft recovery record is invalid.")
        value = raw.get(field, {})
        allowed = {"schema", "version", "state", "eligible", "source_task_id", "child_task_id", "child_status", "expires_at", "expiry_basis", "workspace_id", "selection", "final_client_request_id", "eligibility_scope", "resubmit_allowed", "reason_code", "stock_request_required", "stock_draft_source"}
        if set(value) - allowed - {"finals_by_resolution"} or any(isinstance(v, (dict, list)) for k, v in value.items() if k not in {"selection", "finals_by_resolution", "stock_draft_source"}):
            raise ValueError("The private My Box recovery record contains unsupported Draft data.")
        if value:
            if value.get("workspace_id") != raw["selection"]["workspace_id"] or protocol.normalize_selection(value.get("selection")) != raw["selection"]:
                raise ValueError("The private Draft workspace changed.")
            if any(key in value for key in ("finals_by_resolution", "stock_request_required", "stock_draft_source")):
                normalized = protocol.normalize_draft_final_projection(value, source_task_id=_preview_task_id(raw), workspace_id=raw["selection"]["workspace_id"])
                if normalized != value:
                    raise ValueError("The private Draft checkpoint contains unexpected target fields.")
    if type(raw.get("draft_preview")) is not bool:
        raise ValueError("The private Draft flag is invalid.")
    if "draft_final_resolution" in raw and (raw["draft_final_resolution"] not in ("1080p", "4k")
            or raw["draft_preview"] or not raw.get("draft_source_task_id")):
        raise ValueError("The private Draft Final resolution is invalid.")
    outputs = raw.get("draft_outputs", {})
    if not isinstance(outputs, dict) or set(outputs) - {"480p", "1080p", "4k"}:
        raise ValueError("The private Draft output history is invalid.")
    for quality, output in outputs.items():
        if (not isinstance(output, dict) or set(output) != {"job_id", "client_request_id", "output_file", "saved_file_sha256"}
                or not isinstance(output["job_id"], str) or not protocol.TASK_ID.fullmatch(output["job_id"])
                or (quality == "480p") != (output["job_id"] == _preview_task_id(raw))
                or not isinstance(output["client_request_id"], str) or not protocol.IDENTIFIER.fullmatch(output["client_request_id"])
                or not isinstance(output["output_file"], str) or not output["output_file"] or len(output["output_file"]) > 4096
                or not isinstance(output["saved_file_sha256"], str) or not _SHA.fullmatch(output["saved_file_sha256"])):
            raise ValueError("The private Draft output identity is invalid.")
    if len({output["job_id"] for output in outputs.values()}) != len(outputs):
        raise ValueError("The private Draft has conflicting output identities.")
    if raw.get("reference_lease_id") and reference_leases.lease_id(raw["reference_lease_id"]) != raw["reference_lease_id"]:
        raise ValueError("The private reference lease identity is invalid.")
    encoded = json.dumps(raw, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > 32768:
        raise ValueError("The private My Box recovery record is too large.")
    return json.loads(encoded)


def _write_journal(root: Path, value: dict[str, Any]) -> None:
    value = normalize_checkpoint(value)
    root.mkdir(parents=True, exist_ok=True)
    target = root / (value["journal_id"] + ".json")
    temporary = root / ("." + value["journal_id"] + "." + uuid4().hex + ".partial")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        with suppress(OSError):
            temporary.unlink()


class MyBoxController:
    def __init__(self, node: Any, *, broker_factory: Any = None, journal_root: Path | str | None = None) -> None:
        self.node = node
        self.broker_factory = broker_factory or protocol.MyBoxBroker
        self.journal_root = Path(journal_root) if journal_root is not None else Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "HMB_GP_Production" / "my-box-recovery"
        self._epoch = 0
        self._deleted = False
        self._lock = threading.Lock()
        self._busy = False
        self._post_started = False
        self._capabilities = None
        self._pending: set[asyncio.Task[Any]] = set()
        self._active_final_resolution = ""
        self._owner_journal_id = ""
        self._projection_checked_at = 0.0
        self._restore_future = None
        self._final_dispatch = None
        self._published_frame = None
        self._run_epoch = 0
        self._run_origin = ""

    def invalidate(self, *, deleted: bool = False) -> None:
        self._epoch += 1
        self._deleted = self._deleted or deleted
        self._capabilities = None
        self._projection_checked_at = 0.0
        if (not deleted and self._published_frame is not None
                and getattr(self.node, "_hmb_last_success_last_frame_url", None) is self._published_frame):
            with suppress(Exception):
                self._set_frame_output(None)

    def checkpoint(self) -> dict[str, Any]:
        return normalize_checkpoint(self.node.get_parameter_value(CHECKPOINT_PARAMETER))

    def handles_existing(self) -> bool:
        identifier = str(self.node.parameter_output_values.get("generation_id") or "")
        if protocol.TASK_ID.fullmatch(identifier):
            return True
        with suppress(ValueError):
            cp = self.checkpoint()
            return bool(cp and identifier == cp["client_request_id"])
        return False

    def current_output_is_private(self) -> bool:
        if str(self.node.parameter_output_values.get("generation_id") or "").startswith("job-mybox-"):
            return True
        with suppress(ValueError):
            cp = self.checkpoint()
            def normalized(path: str) -> str:
                return ntpath.normcase(ntpath.normpath(path)) if re.match(r"^[A-Za-z]:[\\/]", path) or "\\" in path else os.path.normcase(os.path.normpath(path))
            for name in ("VIDEO_OUT", "video_url"):
                artifact = self.node.parameter_output_values.get(name)
                path = str(getattr(artifact, "value", artifact) or "")
                if cp and path and normalized(path) == normalized(cp.get("output_file", "")):
                    return True
                cached = getattr(self.node, "_hmb_native_local_video_preview", None)
                if (cp and isinstance(cached, tuple) and len(cached) == 2 and isinstance(cached[0], tuple)
                        and len(cached[0]) == 3 and path == cached[0][2] and normalized(cached[0][1]) == normalized(cp["output_file"])):
                    return True
            # During native replay an alias read URL can arrive before its raw
            # output and Task ID. Do not borrow old production provenance for
            # that temporarily ambiguous artifact. A subsequently restored
            # public Task/raw original removes this conservative guard.
            alias = self.node.parameter_output_values.get("video_url")
            alias_value = str(getattr(alias, "value", alias) or "")
            if (cp and cp.get("stage") == "local_succeeded" and not self.node.parameter_output_values.get("VIDEO_OUT")
                    and not self.node.parameter_output_values.get("generation_id") and alias_value.startswith(("http://", "https://"))):
                return True
        return False

    def _alive(self, epoch: int, origin: str, *, selection: bool = True, allow_cancelled: bool = False) -> bool:
        node = self.node
        return bool(not self._deleted and not getattr(node, "_hmb_node_deleted", False)
            and node._runtime_node_is_live(require_registered=True)
            and epoch == self._epoch and (allow_cancelled or not bool(getattr(node, "is_cancellation_requested", False)))
            and (not selection or (is_selected(node) and node._selected_broker_server_url() == origin)))

    def _guard(self, epoch: int, origin: str) -> None:
        if not self._alive(epoch, origin):
            raise protocol.MyBoxError("My Box selection changed or this action was stopped. No replacement was submitted.", code="MY_BOX_CANCELLED")

    def _snapshot(self) -> dict[str, Any]:
        node, m = self.node, _host(self.node)
        get = node.get_parameter_value
        raw_model = str(get("model_id") or m.MODEL_NAME_SEEDANCE_2_5)
        model = m.MODEL_ID_ALIASES.get(raw_model, raw_model)
        videos = list(node._get_list_input(m.VIDEO_REFERENCES_PARAMETER))
        if not videos and not node._list_input_is_authoritative(m.VIDEO_REFERENCES_PARAMETER):
            videos = [get(f"reference_video_{i}") for i in range(1, m.LEGACY_VIDEO_REFERENCE_SLOTS + 1) if node._has_reference_value(get(f"reference_video_{i}"))]
        params = {"model_id": model, "prompt": str(get("prompt") or ""), "task": str(get("task") or m.TASK_REFERENCE_TO_VIDEO),
            "input_mode": get("input_mode") or m.INPUT_MODE_MULTIMODAL_REFERENCES,
            "reference_images": list(node._get_list_input("reference_images")), "video_references": videos,
            "video_reference_slots": [], "reference_audio": list(node._get_list_input("reference_audio")),
            "first_frame": get("first_frame"), "last_frame": get("last_frame"),
            "resolution": str(get("resolution") or m.MODEL_DEFAULT_RESOLUTIONS.get(model, "720p")), "ratio": str(get("ratio") or "adaptive"),
            "duration": get("duration"), "generate_audio": bool(get("generate_audio")), "watermark": bool(get("watermark")),
            "output_format": str(get("output_format") or m.NEW_NODE_OUTPUT_FORMAT).lower(),
            "return_last_frame": bool(get("return_last_frame")), "execution_expires_after": get("execution_expires_after"),
            "priority": 0,
            "poll_interval_seconds": get("poll_interval_seconds"), "generation_timeout_seconds": get("generation_timeout_seconds"),
            "auto_publish_local_videos": bool(get("auto_publish_local_videos")),
            "local_video_upload_service": get("local_video_upload_service") or m.LOCAL_VIDEO_UPLOAD_GRIPTAPE,
            "tos_region": get("tos_region") or m.DEFAULT_TOS_REGION, "tos_endpoint": get("tos_endpoint") or m.DEFAULT_TOS_ENDPOINT,
            "tos_url_validity_seconds": get("tos_url_validity_seconds"), "resume_generation_id": "", "draft_action": m.DRAFT_ACTION_OFF}
        return params

    def preflight(self) -> dict[str, Any]:
        if not is_selected(self.node):
            raise ValueError("Select Only and My Box explicitly before private generation.")
        self.node._assert_only_mode_inputs()
        params = self._snapshot()
        # Start validation is local. Check the authored shape here; run()
        # still needs the fresh workspace's capability before preparing media.
        self._validate_snapshot(params, self.node.get_parameter_value(TITLE_PARAMETER), "")
        return params

    def _validate_snapshot(self, params: dict[str, Any], title: Any, source: Any) -> None:
        if not isinstance(title, str) or not title.strip() or len(title) > 128 or re.search(r"[\x00-\x1f\x7f]", title):
            raise ValueError("Enter a valid My Box Title (1–128 characters).")
        if not isinstance(source, str) or (source and protocol.TASK_ID.fullmatch(source) is None):
            raise ValueError("My Box Source must be an owned job-mybox-... Task ID.")
        # The owned-source grant is resolved only at execution, not UI selection.
        validation = deepcopy(params)
        validation["_hmb_private_stock_options"] = True
        if source:
            validation["video_references"] = ["https://owned-source.invalid/private-video", *validation["video_references"]]
        self.node._validate_parameters(validation)
        self.node._validate_broker_model(params["model_id"])
        params["output_format"] = validation["output_format"]
        params["return_last_frame"] = validation["return_last_frame"]

    def validate_start(self) -> None:
        cp = self.checkpoint()
        if cp and (str(self.node.get_parameter_value("resume_generation_id") or "").strip()
                or cp["stage"] not in {"local_succeeded", "failed", "not_submitted"}
                or self.node.get_parameter_value("draft_action") == _host(self.node).DRAFT_ACTION_FINAL):
            return
        self.preflight()

    def _journal_owner(self) -> str:
        value = str(self.node._draft_owner_id() or "").replace("-", "")
        if _JOURNAL_ID.fullmatch(value) is None:
            raise ValueError("Save this Generator's stable owner identity before using My Box.")
        self._owner_journal_id = value
        return value

    async def _recover_checkpoint(self, cp: dict[str, Any]) -> dict[str, Any]:
        owner = self._journal_owner()
        def read() -> dict[str, Any]:
            path = self.journal_root / (owner + ".json")
            if not path.exists():
                return {}
            if path.stat().st_size > 32768:
                raise ValueError("Private recovery JSON is too large; no new request was submitted.")
            record = normalize_checkpoint(json.loads(path.read_text(encoding="utf-8")))
            if record.get("journal_id") != owner:
                raise ValueError("Private recovery owner does not match this Generator.")
            return record
        durable = await asyncio.to_thread(read)
        if durable and (not cp or durable["revision"] > cp["revision"]):
            if self._deleted or getattr(self.node, "_hmb_node_deleted", False):
                raise ValueError("The private Generator was deleted.")
            self.node.set_parameter_value(CHECKPOINT_PARAMETER, deepcopy(durable), emit_change=False)
            return durable
        return cp

    async def _broker(self, origin: str) -> Any:
        bridge = await self.node._ensure_broker_connected(server_url=origin)
        return self.broker_factory(bridge)

    async def _refresh_owned_task(self, broker: Any, cp: dict[str, Any], *, epoch: int, origin: str,
                                  auth_digest: str, deadline: float) -> dict[str, Any]:
        from _hmb_broker_transport import _BrokerUnavailableError

        known_job = cp.get("job_id")
        identifier = known_job or cp["client_request_id"]
        timeouts = _REFRESH_TIMEOUTS if known_job else _REFRESH_TIMEOUTS[:1]
        for attempt, timeout in enumerate(timeouts, start=1):
            self._guard(epoch, origin)
            current = self.checkpoint()
            if any(current.get(key) != cp.get(key) for key in (
                    "journal_id", "broker_server_url", "selection", "client_request_id", "job_id", "model_id", "task")):
                raise protocol.MyBoxError("The saved My Box task changed during retrieval.", code="MY_BOX_IDENTITY_MISMATCH")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("My Box retrieval time limit reached. Retrieve this same Task; it can continue remotely.")
            try:
                job = await asyncio.to_thread(broker.refresh, identifier, selection=cp["selection"],
                    client_request_id=cp["client_request_id"], timeout=min(timeout, remaining),
                    expected_auth_digest=auth_digest)
                # A completed local copy can be reused without passing through _adopt.
                self._check_job_identity(cp, job)
                return job
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                cause = exc.__cause__
                read_timeout = (isinstance(exc, TimeoutError) or isinstance(exc, _BrokerUnavailableError)
                                and isinstance(getattr(cause, "reason", cause), TimeoutError))
                if attempt == len(timeouts) or (status not in _REFRESH_RETRY_STATUSES and not (status is None and read_timeout)):
                    raise
                self._guard(epoch, origin)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise
                await self.node._sleep(min(_REFRESH_RETRY_DELAY, remaining))
        raise AssertionError("My Box retrieval retry budget is empty.")

    async def _persist(self, value: dict[str, Any], *, required: bool = True) -> dict[str, Any]:
        current = self.checkpoint()
        value = normalize_checkpoint({**value, "journal_id": self._owner_journal_id or self._journal_owner(),
            "revision": min(2_147_483_647, max(int(value.get("revision", 0)), int(current.get("revision", 0))) + 1), "updated_at_ms": int(time.time() * 1000)})
        if self._deleted or getattr(self.node, "_hmb_node_deleted", False):
            raise protocol.MyBoxError("The private Generator was deleted.", code="MY_BOX_CANCELLED")
        try:
            await asyncio.to_thread(_write_journal, self.journal_root, value)
        except Exception:
            if required:
                raise RuntimeError("My Box recovery JSON could not be saved. No new render was submitted.") from None
        if self._deleted or getattr(self.node, "_hmb_node_deleted", False):
            # The paid intent remains on disk, but a retired node owns no UI.
            return value
        self.node.set_parameter_value(CHECKPOINT_PARAMETER, deepcopy(value), emit_change=False)
        return value

    def _status(self, status: str, identifier: str = "", *, details: str = "", successful: bool | None = None) -> None:
        if self._deleted or getattr(self.node, "_hmb_node_deleted", False):
            return
        node = self.node
        if successful is not None:
            # Commit the result before optional host status/UI callbacks.
            node._execution_succeeded = successful
            for name, value in (("was_successful", successful), ("result_details", details)):
                self._output(name, value)
        if identifier:
            self._output("generation_id", identifier)
        self._output("generation_status", status)
        self._output("provider_response", {"transport": "fn_ai_broker", "scope": protocol.SCOPE,
            "id": identifier, "status": status, "resubmit_allowed": False})
        with suppress(Exception):
            # The public status mapper treats remote "succeeded" as the start
            # of download. A verified, locally committed private result has
            # already passed that boundary; keep its final preview terminal.
            phase = ("succeeded" if status == "succeeded" and successful is True else
                status if status in {"downloading", "verifying"} else
                node._generation_preview_phase_for_status(status))
            node._publish_generation_preview(phase, generation_id=identifier,
                action="refresh_existing" if identifier and status not in {"succeeded", "failed"} else "none")
        if successful is not None:
            try:
                node._set_status_results(was_successful=successful, result_details=details)
            except Exception:
                if node.parameter_output_values.get("was_successful") is not successful:
                    raise

    def _output(self, name: str, value: Any) -> None:
        try:
            self.node.parameter_output_values[name] = value
        except Exception:
            current = self.node.parameter_output_values.get(name)
            if current is not value and current != value:
                raise

    async def _payload(self, params: dict[str, Any], broker: Any, selection: dict[str, Any], client_id: str,
                       *, epoch: int, origin: str, final_source: dict[str, Any] | None = None,
                       stock: bool = False) -> dict[str, Any]:
        node, m = self.node, _host(self.node)
        if final_source:
            flags = ({"watermark": params["watermark"], "return_last_frame": params["return_last_frame"]} if stock
                     else {"return_last_frame": True} if params["return_last_frame"] else {})
            return {"provider": "volcengine_ark", "model": params["model_id"], "hmb_generation_task": final_source["task"],
                "draft_job_id": final_source["job_id"], "quality": params["resolution"], "resolution": params["resolution"], "output_format": params["output_format"],
                **flags}
        source_id = params.get("_private_source_id", "")
        deferred_source = ""
        if source_id:
            grant = await asyncio.to_thread(broker.source_reference, source_id, client_id, params["task"], selection=selection)
            self._guard(epoch, origin)
            if grant.get("queue_only") is True:
                admission = getattr(getattr(broker, "_capabilities", None), "_queue_admission", None)
                queue.require_bound(broker._bridge, admission, "only")
                deferred_source = queue.source_marker(source_id)
                if grant["url"] != deferred_source:
                    raise ValueError("Private queue source identity changed.")
            else:
                params = dict(params, video_references=[grant["url"], *params["video_references"]])
        require_proof = params.get("_hmb_stock_settings_required") is True
        if require_proof:
            # Advanced Stock inputs use the negotiated Cloud host. Preserve the
            # saved upload preference, but this request may not fall back to TOS.
            params = dict(params, local_video_upload_service=m.LOCAL_VIDEO_UPLOAD_GRIPTAPE)
        proof = (not stock or require_proof) and await m._negotiate_cloud_reference_proof(
            getattr(broker, "_bridge", None), origin, params)
        if stock or proof:
            params = dict(params, _hmb_cloud_reference_proof_v1=True)
        params = await node._run_blocking_generation_stage(node._prepare_video_references_for_run, params)
        self._guard(epoch, origin)
        input_mode = m.TASK_INPUT_MODES[params["task"]]
        payload = {"provider": "volcengine_ark", "model": params["model_id"], "hmb_generation_task": params["task"],
            "task": params["task"], "input_mode": input_mode, "prompt": params["prompt"], "duration_seconds": params["duration"],
            "quality": params["resolution"], "resolution": params["resolution"],
            "aspect_ratio": params["ratio"], "generate_audio": params["generate_audio"], "watermark": params["watermark"],
            "execution_expires_after": params["execution_expires_after"], "output_format": params["output_format"],
            "return_last_frame": params["return_last_frame"]}
        omni_task = m.TASK_OMNI_REFERENCE_TYPES.get(params["task"])
        if omni_task:
            payload["omni_reference_task_type"] = omni_task
        if params.get("_private_draft_preview"):
            payload["draft"] = True
        fields = []
        if input_mode == m.INPUT_MODE_FIRST_LAST_FRAME:
            fields = [("first_frame", "image", [params["first_frame"]] if params["first_frame"] else []),
                      ("last_frame", "image", [params["last_frame"]] if params["last_frame"] else [])]
        elif input_mode == m.INPUT_MODE_MULTIMODAL_REFERENCES:
            fields = [("image_urls", "image", params["reference_images"]), ("video_urls", "video", params["video_references"]), ("audio_urls", "audio", params["reference_audio"])]
        await asyncio.to_thread(node._preflight_broker_media_size, payload, tuple(fields))
        for field, kind, values in fields:
            if values:
                payload[field] = await asyncio.to_thread(lambda: [node._prepare_media_reference(kind, value) for value in values])
        if deferred_source:
            if input_mode != m.INPUT_MODE_MULTIMODAL_REFERENCES:
                raise ValueError("Private queue sources are permitted only in video_urls.")
            payload["video_urls"] = [deferred_source, *payload.get("video_urls", [])]
            if len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > protocol.MAX_REQUEST_BYTES:
                raise ValueError("Private queue request exceeds the Broker size limit.")
        return payload

    async def _create(self, broker: Any, invocation: Any, *, epoch: int, origin: str, auth_digest: str) -> dict[str, Any]:
        cancelled = threading.Event()
        m = _host(self.node)
        recheck = invocation.model == m.SEEDANCE_2_6_MODEL_ID
        def permitted() -> bool:
            return (not cancelled.is_set() and self._alive(epoch, origin)
                    and (not recheck or m.MODEL_ID_ALIASES.get(self.node.get_parameter_value("model_id")) == invocation.model))
        def guard() -> None:
            if not permitted():
                raise protocol.MyBoxError("The queued private submission was stopped before HTTP.", code="MY_BOX_CANCELLED")
        def invoke() -> dict[str, Any]:
            guard()
            context = _host(self.node)._BROKER_NATIVE_SUBMISSION_CONTEXT
            previous = getattr(context, "callbacks", None)
            def started() -> None:
                guard()
                self._post_started = True
            def rejected() -> None:
                self._post_started = False
            context.callbacks = (guard, rejected, started)
            try:
                # Mark conservatively for injected transports which do not expose
                # native before-HTTP callbacks; known rejection flags undo it.
                self._post_started = not recheck
                options = ({"expected_auth_digest": auth_digest,
                            "on_submission_prepared": lambda _: started()} if recheck else {})
                try:
                    job = broker.create(invocation, is_alive=permitted, timeout=300, **options)
                except m._DraftFinalPreflightError:
                    self._post_started = False
                    raise
                self.node._observe_reference_lease(job, bridge=broker._bridge, origin=origin,
                    requested_id=invocation.client_request_id, identifier=reference_lease, private_scope=True)
                return job
            finally:
                context.callbacks = previous
        reference_lease = self.checkpoint().get("reference_lease_id", "")
        pending = asyncio.create_task(asyncio.to_thread(invoke))
        self._pending.add(pending)
        def consume(task: asyncio.Task[Any]) -> None:
            self._pending.discard(task)
            if not task.cancelled():
                with suppress(Exception):
                    task.exception()
        pending.add_done_callback(consume)
        try:
            return await asyncio.shield(pending)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    @staticmethod
    def _check_job_identity(cp: dict[str, Any], job: dict[str, Any]) -> None:
        if job["model"] != cp["model_id"] or job.get("task") != cp["task"]:
            raise protocol.MyBoxError("My Box result changed the submitted model or task.", code="MY_BOX_IDENTITY_MISMATCH")
        source = cp.get("draft_source", {})
        if ((source.get("finals_by_resolution") or _has_stock_draft_source(source)) and cp.get("draft_source_task_id")
                and job.get("draft_parent_task_id") != cp["draft_source_task_id"]):
            raise protocol.MyBoxError("Private Final belongs to a different Draft.", code="MY_BOX_IDENTITY_MISMATCH")

    async def _adopt(self, cp: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
        self._check_job_identity(cp, job)
        await self.node._run_blocking_generation_stage(self._observe_reference_job, cp, job)
        cp = {**cp, "job_id": job["job_id"], "status": job["status"],
              "stage": "remote_completed" if job["status"] == "completed" else "failed" if job["status"] == "failed" else "polling"}
        cp.pop("saved_frame", None)
        cp = await self._persist(cp, required=False)
        self._status("succeeded" if job["status"] == "completed" else job["status"], job["job_id"])
        return cp

    def _observe_reference_job(self, cp: dict[str, Any], job: dict[str, Any]) -> None:
        bridge = getattr(self.node, "_broker_bridge_instance", None)
        self.node._observe_reference_lease(job, bridge=bridge, origin=cp["broker_server_url"],
            requested_id=cp.get("job_id") or cp["client_request_id"],
            identifier=cp.get("reference_lease_id", ""), private_scope=True)

    async def _complete(self, cp: dict[str, Any], broker: Any, job: dict[str, Any], *, epoch: int, origin: str) -> dict[str, Any]:
        node, m = self.node, _host(self.node)
        self._guard(epoch, origin)
        self._status("downloading", job["job_id"])
        def is_alive() -> bool:
            return self._alive(epoch, origin)
        if (cp.get("draft_source_task_id") and not cp.get("request_fingerprint")
                and _has_stock_draft_source(cp.get("draft_source", {}))):
            # An adopted child has no local request snapshot. Its authenticated
            # original determines the transport format, including during recovery.
            data, output_format = await asyncio.to_thread(broker.download_stock_final_result,
                job, is_alive=is_alive, timeout=300)
            if not m._video_container_matches_format(data, output_format):
                raise ValueError("The existing private Stock Final container does not match its original format.")
            cp = {**cp, "output_format": output_format}
        else:
            data = await asyncio.to_thread(broker.download_result, job, is_alive=is_alive, timeout=300)
        self._guard(epoch, origin)
        self._status("verifying", job["job_id"])
        output_path = Path(cp["output_file"]).with_suffix("." + m.DELIVERY_MOV_FORMAT)
        destination = m._SeedanceDraftOutputDestination(str(output_path))
        def same_file() -> bool:
            if cp["output_format"] != m.DELIVERY_MOV_FORMAT or not output_path.is_file():
                return False
            with output_path.open("rb") as saved_video:
                return hashlib.file_digest(saved_video, "sha256").digest() == hashlib.sha256(data).digest()
        if await asyncio.to_thread(same_file):
            saved = m.File(str(output_path))
        else:
            publication = asyncio.create_task(node._atomic_publish_completed_video(
                destination, data, cp["output_format"], preserve_private_original=True,
            ))
            while True:
                try:
                    saved = await asyncio.shield(publication)
                    break
                except asyncio.CancelledError:
                    # A filesystem commit can have won the cancellation race.
                    # Observe its outcome before deciding whether this paid Task
                    # still requires publication; never report saved bytes lost.
                    if publication.done() and publication.cancelled():
                        raise
        path = str(saved.location)
        def saved_digest() -> str:
            with Path(path).open("rb") as saved_video:
                return hashlib.file_digest(saved_video, "sha256").hexdigest()
        digest = await asyncio.to_thread(saved_digest)
        cp = {**cp, "stage": "local_succeeded", "status": "completed", "output_file": path, "saved_file_sha256": digest}
        quality = "480p" if cp.get("draft_preview") else cp.get("draft_final_resolution")
        if quality:
            receipt = {key: cp[key] for key in ("job_id", "client_request_id", "output_file", "saved_file_sha256")}
            cp["draft_outputs"] = {**cp.get("draft_outputs", {}), quality: receipt}
        # Persist local success before optional UI hooks. A UI notification cannot
        # erase a completed paid render or cause another create on a fresh Run.
        cp = await self._persist(cp, required=False)
        if not self._alive(epoch, origin):
            return cp
        with suppress(Exception):
            self._publish_local(cp)
        if cp.get("draft_preview") or cp.get("draft_source", {}).get("finals_by_resolution"):
            with suppress(Exception):
                cp, _ = await self._final_source(broker, cp)
        self._guard(epoch, origin)
        with suppress(Exception):
            self._status("succeeded", cp["job_id"], successful=True,
                details=f"SUCCESS: My Box task {cp['job_id']} completed.\nSaved MOV: {path}")
        return await self._publish_frame(cp, broker, job, epoch=epoch, origin=origin)

    def _publish_local(self, cp: dict[str, Any]) -> None:
        node, m = self.node, _host(self.node)
        artifact = m.VideoUrlArtifact(value=cp["output_file"], name=Path(cp["output_file"]).name)
        self._set_frame_output(None)
        # Clear production provenance BEFORE any new artifact event can travel
        # to a downstream LUT; a private result must never borrow an old Shot.
        node._hmb_generated_video_source = {}
        node.parameter_values[m.GENERATED_VIDEO_SOURCE_PARAMETER] = {}
        self._output(m.GENERATED_VIDEO_SOURCE_PARAMETER, {})
        self._output("VIDEO_OUT", artifact)
        node._hmb_last_success_video = artifact
        self._output("video_url", node._native_local_video_preview_artifact(artifact))
        node._hmb_generation_media_revision += 1
        node._record_local_gallery_video(m._seedance_gallery_label(cp["model_id"]), cp["job_id"], cp["output_file"],
                                         cp.get("saved_file_sha256"), private=True, origin={})

    def _set_frame_output(self, path: Path | None) -> None:
        artifact = _host(self.node).ImageUrlArtifact(value=str(path), name=path.name) if path is not None else None
        self._published_frame = artifact
        self.node._hmb_last_success_last_frame_url = artifact
        self._output("last_frame_url", artifact)

    @staticmethod
    def _frame_path(cp: dict[str, Any]) -> Path:
        video = Path(cp["output_file"])
        return video.with_name(video.stem + "-last.png")

    def _same_saved_output(self, cp: dict[str, Any]) -> bool:
        current = self.checkpoint()
        return (current.get("stage") == "local_succeeded" and cp["journal_id"] == self._journal_owner()
                and all(current.get(field) == cp.get(field) for field in
                        ("journal_id", "selection", "job_id", "model_id", "task", "broker_server_url",
                         "output_file", "saved_file_sha256", "saved_frame")))

    async def _forget_frame(self, cp: dict[str, Any]) -> dict[str, Any]:
        self._set_frame_output(None)
        if cp.get("saved_frame") and self._same_saved_output(cp):
            cp = dict(cp)
            cp.pop("saved_frame")
            return await self._persist(cp, required=False)
        return cp

    async def _publish_frame(self, cp: dict[str, Any], broker: Any, job: dict[str, Any], *, epoch: int, origin: str) -> dict[str, Any]:
        if job.get("job_id") != cp["job_id"]:
            return cp
        if job.get("last_frame_status") != "ready":
            if job.get("last_frame_status") == "unavailable" and self._alive(epoch, origin) and self._same_saved_output(cp):
                return await self._forget_frame(cp)
            return cp
        node, m = self.node, _host(self.node)
        # A missing optional frame cannot undo a verified and saved original video.
        with suppress(Exception):
            self._guard(epoch, origin)
            if not self._same_saved_output(cp):
                return cp
            data = await asyncio.to_thread(broker.download_last_frame, job, selection=cp["selection"],
                is_alive=lambda: self._alive(epoch, origin))
            png = await asyncio.to_thread(m._normalize_returned_last_frame, data)
            self._guard(epoch, origin)
            target = self._frame_path(cp)
            if not await asyncio.to_thread(lambda: target.is_file() and not target.is_symlink()
                                            and target.stat().st_size == len(png) and target.read_bytes() == png):
                await node._atomic_publish_completed_png(m._SeedanceDraftOutputDestination(str(target)), png)
            self._guard(epoch, origin)
            if not self._same_saved_output(cp):
                return cp
            receipt = {"journal_id": cp["journal_id"], "workspace_id": cp["selection"]["workspace_id"],
                       "job_id": cp["job_id"], "sha256": hashlib.sha256(png).hexdigest()}
            if cp.get("saved_frame") != receipt:
                cp = await self._persist({**cp, "saved_frame": receipt}, required=False)
            self._guard(epoch, origin)
            if self._same_saved_output(cp):
                self._set_frame_output(target)
        return cp

    async def _reuse_local(self, cp: dict[str, Any], *, epoch: int, origin: str, restore_frame: bool = True) -> bool:
        if cp.get("stage") != "local_succeeded" or not cp.get("saved_file_sha256"):
            return False
        def verify() -> tuple[bool, Path | None]:
            video = Path(cp["output_file"])
            if not video.is_file() or hashlib.sha256(video.read_bytes()).hexdigest() != cp["saved_file_sha256"]:
                return False, None
            if restore_frame and (receipt := cp.get("saved_frame")):
                frame = self._frame_path(cp)
                with suppress(OSError):
                    if frame.is_file() and not frame.is_symlink() and 0 < frame.stat().st_size <= protocol.MAX_FRAME_BYTES:
                        with frame.open("rb") as source:
                            content = source.read(protocol.MAX_FRAME_BYTES + 1)
                        if len(content) <= protocol.MAX_FRAME_BYTES and hashlib.sha256(content).hexdigest() == receipt["sha256"]:
                            return True, frame
            return True, None
        video_ok, frame = await asyncio.to_thread(verify)
        self._guard(epoch, origin)
        if not self._same_saved_output(cp):
            return False
        if not video_ok:
            self._set_frame_output(None)
            return False
        with suppress(Exception):
            self._publish_local(cp)
        with suppress(Exception):
            self._status("succeeded", cp["job_id"], successful=True, details="SUCCESS: Existing private My Box original restored locally. " + cp["job_id"])
        if frame is not None and self._same_saved_output(cp):
            self._set_frame_output(frame)
        return True

    async def _final_source(self, broker: Any, cp: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        parent = _preview_task_id(cp)
        if not parent:
            raise ValueError("Complete this My Box 480p Draft before finalizing.")
        self._projection_checked_at = 0.0
        detail = await asyncio.to_thread(broker.detail, parent, selection=cp["selection"])
        self._guard(self._run_epoch, self._run_origin)
        projection = protocol.parse_draft_final_state(detail)
        if not getattr(self._capabilities, "draft_final_detail_supported", False) or projection is None:
            raise ValueError("This Broker has not advertised private Draft Final state. No Final was submitted.")
        if detail.get("status") != "completed" or detail.get("model") != cp["model_id"] or detail.get("task") != cp["task"]:
            raise ValueError("Wait for this private Draft to complete before finalizing.")
        if slots := projection.get("finals_by_resolution"):
            known = {quality: receipt["job_id"] for quality, receipt in cp.get("draft_outputs", {}).items() if quality in slots}
            for quality, old in cp.get("draft_final", {}).get("finals_by_resolution", {}).items():
                if old.get("child_task_id"):
                    known.setdefault(quality, old["child_task_id"])
            if cp.get("draft_final_resolution") and cp.get("job_id"):
                known[cp["draft_final_resolution"]] = cp["job_id"]
            if any(slots[quality].get("child_task_id") != job_id for quality, job_id in known.items()):
                raise ValueError("The private Draft Final reservation changed. Retrieve the same Task.")
            scoped_children = {slot.get("child_task_id") for slot in slots.values()}
            prior_child = cp.get("draft_final", {}).get("child_task_id")
            if ((prior_child and prior_child not in scoped_children) or (
                    not cp.get("draft_preview") and not cp.get("draft_final_resolution") and cp.get("job_id") not in scoped_children)):
                raise ValueError("The prior private Final resolution is unconfirmed. Refresh this Draft first.")
        cp = await self._persist({**cp, "draft_final": projection}, required=False)
        self._projection_checked_at = time.monotonic()
        return cp, projection

    def schedule_local_restore(self) -> None:
        """Hydration schedules only local file work; selection never contacts HTTP."""
        if self._busy or self._deleted or self._restore_future is not None and not self._restore_future.done():
            return
        with suppress(Exception):
            cp = self.checkpoint()
            if cp.get("stage") != "local_succeeded":
                return
            origin, epoch = cp["broker_server_url"], self._epoch
            loop = getattr(_host(self.node).GriptapeNodes.EventManager(), "event_loop", None)
            if loop is not None and loop.is_running():
                self._restore_future = asyncio.run_coroutine_threadsafe(self._reuse_local(cp, epoch=epoch, origin=origin), loop)
                self._restore_future.add_done_callback(lambda f: f.exception() if not f.cancelled() else None)

    def schedule_final(self, details: Any, expected_task_id: str, *, final_resolution: str = "1080p") -> Any:
        m, node = _host(self.node), self.node
        reserved_here = False
        dispatched = False
        dispatch = {"started": False, "resolution": final_resolution}
        def release() -> None:
            with node._generation_refresh_lock:
                if self._final_dispatch is dispatch:
                    self._final_dispatch = None
                    node._hmb_draft_finalize_pending = False
        try:
            if final_resolution not in m.DRAFT_FINAL_RESOLUTIONS:
                raise ValueError("Choose a supported private Draft Final resolution.")
            if not node._runtime_node_is_live(require_registered=True):
                raise ValueError("The private Generator is inactive.")
            node._assert_draft_final_flow_idle()
            cp = self.checkpoint()
            ui = self.draft_ui_state()
            if (not is_selected(node) or _preview_task_id(cp) != expected_task_id or not ui["final_available"]
                    or ui.get("finals_by_resolution", {}).get(final_resolution, "available") != "available"):
                raise ValueError("Refresh this private Draft before finalizing; its identity or availability changed.")
            loop = getattr(m.GriptapeNodes.EventManager(), "event_loop", None)
            if loop is None or not loop.is_running():
                raise ValueError("The engine event loop is unavailable; no private Final was submitted.")
            with node._generation_refresh_lock:
                if self._busy or node._generation_run_active.is_set() or node._generation_refresh_running or node._hmb_draft_finalize_pending:
                    return m.NodeMessageResult(success=True, details="Generator is busy; no duplicate private Final scheduled.", response=details, altered_workflow_state=False)
                node._hmb_draft_finalize_pending = True
                self._final_dispatch = dispatch
                reserved_here = True
            clear = getattr(node, "clear_cancellation", None)
            if callable(clear):
                clear()
            expected_epoch, expected_origin = self._epoch, node._selected_broker_server_url()
            async def execute() -> None:
                with node._generation_refresh_lock:
                    # Cancellation before the first instruction may already
                    # have released this exact reservation. Never start late.
                    if self._final_dispatch is not dispatch:
                        return
                    dispatch["started"] = True
                try:
                    self._guard(expected_epoch, expected_origin)
                    if _preview_task_id(self.checkpoint()) != expected_task_id:
                        raise ValueError("The private Draft changed before Final began; no video was submitted.")
                    await self.run(final=True, expected_source_task_id=expected_task_id, final_resolution=final_resolution)
                finally:
                    release()
                    with suppress(Exception):
                        node._sync_seedance_shot_widget(emit_change=True)
            coroutine = execute()
            try:
                future = asyncio.run_coroutine_threadsafe(coroutine, loop)
            except Exception:
                coroutine.close()  # A closed loop never owns this coroutine.
                raise
            dispatched = True
            node._hmb_draft_finalize_future = future
            def finished(f: Any) -> None:
                if f.cancelled():
                    # Active cancellation retains ownership until run's local
                    # cleanup finishes; unstarted cancellation owns no work.
                    with node._generation_refresh_lock:
                        if self._final_dispatch is dispatch and not dispatch["started"]:
                            self._final_dispatch = None
                            node._hmb_draft_finalize_pending = False
                else:
                    with suppress(Exception):
                        f.exception()
            future.add_done_callback(finished)
            return m.NodeMessageResult(success=True, details="Private Draft final scheduled. Saved 480p settings are unchanged.", response=details, altered_workflow_state=False)
        except Exception as exc:
            if reserved_here and not dispatched:
                release()
            return m.NodeMessageResult(success=False, details=str(exc), response=details, altered_workflow_state=False)

    def draft_ui_state(self) -> dict[str, Any]:
        node, m = self.node, _host(self.node)
        with suppress(ValueError):
            cp = self.checkpoint()
            projection = cp.get("draft_final", {}) if cp else {}
            caps = self._capabilities
            selected_final = self._active_final_resolution or (self._final_dispatch or {}).get("resolution")
            supported = str(node.get_parameter_value("model_id")) in {m.SEEDANCE_2_5_MODEL_ID, m.MODEL_NAME_SEEDANCE_2_5}
            parent_id = cp.get("draft_source_task_id", "")
            child_of_draft = bool(parent_id and not cp.get("draft_preview") and cp.get("draft_source", {}).get("source_task_id") == parent_id)
            preview_completed = bool(cp.get("draft_preview") and cp.get("job_id") and cp.get("status") == "completed"
                and cp.get("stage") in {"remote_completed", "local_succeeded"})
            source_completed = bool(supported and cp.get("model_id") == m.SEEDANCE_2_5_MODEL_ID and (preview_completed or child_of_draft)
                and cp.get("broker_server_url") == node._selected_broker_server_url())
            digest = cp.get("render_input_sha256")
            matches = bool(digest and node._matches_render_digest(digest))
            verifying = node._manual_reference_unverified()
            if verifying or (digest and not matches and not selected_final):
                source_completed = False
            state = projection.get("state", "unavailable")
            child_id = projection.get("child_task_id", "")
            slots = projection.get("finals_by_resolution", {})
            deadline = projection.get("expires_at")
            within_window = type(deadline) is int and time.time() < deadline
            if state == "available" and not within_window:
                state = "expired"
            states = {quality: "expired" if slot["state"] == "available" and not within_window else slot["state"]
                      for quality, slot in slots.items()}
            for quality in states.keys() & cp.get("draft_outputs", {}).keys():
                states[quality] = "completed"
            if child_of_draft:
                child_id = cp.get("job_id", "")
                state = {"completed": "completed", "submitting": "reserved", "pending": "running", "running": "running",
                         "downloading": "running", "failed": "consumed"}.get(cp.get("status"), "unknown")
                quality = cp.get("draft_final_resolution")
                if quality in states and cp.get("stage") != "not_submitted":
                    states[quality] = state
            if slots:
                can_select = ("available" in states.values()
                    and not any(value in {"reserved", "running", "unknown", "consumed"} for value in states.values())
                    and projection["state"] not in {"expired", "not_draft", "running", "reserved"}
                    and (preview_completed or child_of_draft and cp.get("stage") == "local_succeeded"))
            else:
                can_select = preview_completed and projection.get("eligible") is True and state == "available" and not child_id
            checked_this_session = (self._projection_checked_at > 0 and (slots or time.monotonic() - self._projection_checked_at <= 30))
            workspace = getattr(caps, "workspace", None)
            known_admission = (checked_this_session and getattr(caps, "implemented", False)
                and (workspace is None or workspace["workspace_id"] == cp.get("selection", {}).get("workspace_id"))
                and ((caps.enabled and caps.generation_enabled and not caps.reason_code)
                    or "draft_final" in getattr(getattr(caps, "_queue_admission", None), "operations", ()))
                and caps.draft_final_detail_supported)
            # Saved slots enable an explicit recheck on reopen. run() fetches
            # credentials, workspace, detail, and target eligibility again before POST.
            can_recheck_saved = slots and caps is None and cp.get("stage") == "local_succeeded"
            available = bool(source_completed and can_select and within_window and (known_admission or can_recheck_saved) and not self._busy)
            hidden = {"completed", "consumed", "expired", "not_draft"}
            final_visible = any(value not in hidden for value in states.values()) if slots else state not in hidden
            return m._seedance_draft_ui_value({"visible": supported
                and (node.get_parameter_value("resolution") == "480p" or bool(cp.get("draft_preview")) or source_completed),
                "action": node.get_parameter_value("draft_action") if supported else m.DRAFT_ACTION_OFF,
                "preview_available": supported and not self._busy and node.get_parameter_value("resolution") == "480p",
                "final_available": available, "job_id": parent_id if child_of_draft else cp.get("job_id", "") if cp.get("draft_preview") else "",
                "source_completed": source_completed, "final_resolution": selected_final or cp.get("draft_final_resolution"),
                "run_locked": (cp.get("stage") == "local_succeeded" and matches or verifying and
                    (not cp or cp.get("stage") in {"local_succeeded", "not_submitted"}))
                    and not node.get_parameter_value("resume_generation_id") and not self._busy,
                "active_action": m.DRAFT_ACTION_FINAL if selected_final else "",
                "effective_resolution": selected_final or node.get_parameter_value("resolution"),
                "busy": self._busy or bool(selected_final), "final_busy": bool(selected_final), "cancel_available": False,
                "final_state": state, "final_visible": source_completed and final_visible,
                **({"finals_by_resolution": states} if slots else {}),
                "final_task_id": child_id, "reason": "" if available else "Refresh this My Box Task to check private Draft Final availability."})
        return m._seedance_draft_ui_value()

    async def run(self, *, refresh: bool = False, final: bool = False, expected_source_task_id: str = "", final_resolution: str = "1080p") -> None:
        if not self._lock.acquire(blocking=False):
            return
        self._busy, self._post_started = True, False
        epoch = self._epoch
        cp: dict[str, Any] = {}
        origin = ""
        refreshing = False
        historical_unresolved = False
        submitted_this_run = False
        completion_attempted = False
        try:
            if final and final_resolution not in _host(self.node).DRAFT_FINAL_RESOLUTIONS:
                raise ValueError("Choose a supported private Draft Final resolution.")
            if not is_selected(self.node):
                raise ValueError("Select Only and My Box to retrieve this private Task; no production request was sent.")
            cp = self.checkpoint()
            historical_unresolved = bool(cp and cp["stage"] not in {"local_succeeded", "failed", "not_submitted"})
            if historical_unresolved:
                # An existing-task click remains retrieval even if its journal settles during lookup.
                refresh = True
            resume = str(self.node.get_parameter_value("resume_generation_id") or "").strip()
            shot_code_error = None
            if not refresh and not resume:
                try:
                    self.node._require_production_shot_code(from_play=True)
                except ValueError as exc:
                    # The journal or Final projection may still identify an existing job.
                    shot_code_error = exc
            prepare_new = not refresh and not resume and shot_code_error is None
            # Capture every authored input before the first network/disk await.
            # Capability/queue waits must not turn a click into a later edit.
            frozen_params = deepcopy(self._snapshot())
            frozen_title = self.node.get_parameter_value(TITLE_PARAMETER)
            # Preserve old serialized fields for a lossless reopen, but a
            # removed editor control must never be a hidden render input.
            # Recovery uses the durable checkpoint/Task, not this legacy value.
            frozen_source = ""
            frozen_action = self.node.get_parameter_value("draft_action")
            frozen_digest = self.node._render_authoring_digest() if prepare_new else ""
            manual_paths = self.node._selected_manual_reference_paths() if prepare_new else {}
            manual_revision = getattr(self.node, "_hmb_manual_reference_revision", 0)
            if manual_paths:
                frozen_authoring = self.node._read_render_authoring_digest(draft_action=None)
            if frozen_params["model_id"] != _host(self.node).SEEDANCE_2_5_MODEL_ID:
                frozen_action = _host(self.node).DRAFT_ACTION_OFF
            frozen_destination = None
            destination_error = None
            if prepare_new:
                try:
                    frozen_destination = self.node._build_generation_output_destination(draft=True).resolve()
                except Exception as exc:
                    destination_error = exc
            cp = await self._recover_checkpoint(cp)
            if not final and self.node._retired_model_recovery_only(cp):
                refresh = True
            may_create = not refresh and not resume and (not cp or cp.get("stage") in {"local_succeeded", "not_submitted", "failed"})
            if may_create and not final and shot_code_error is not None:
                raise shot_code_error
            if may_create and final and (frozen_params["model_id"] != _host(self.node).SEEDANCE_2_5_MODEL_ID
                    or cp.get("model_id") != _host(self.node).SEEDANCE_2_5_MODEL_ID):
                raise ValueError("Private Draft final requires Seedance 2.5.")
            if (manual_paths and may_create and
                    (self.node._manual_reference_unverified() or (not final and cp.get("render_input_sha256") != frozen_digest))):
                if manual_revision != getattr(self.node, "_hmb_manual_reference_revision", 0):
                    raise ValueError("The selected references changed during verification. Run with the current selection.")
                await self.node._await_manual_reference_content()
                frozen_digest = self.node._include_manual_reference_content(frozen_authoring, manual_paths)
            if may_create and prepare_new and cp.get("render_input_sha256"):
                if final and frozen_digest != cp["render_input_sha256"]:
                    raise ValueError("Restore the completed private Draft's original inputs and settings before finalizing.")
            if expected_source_task_id and (not final or _preview_task_id(cp) != expected_source_task_id):
                raise ValueError("The private Draft source changed; no Final was submitted.")
            if resume and (not cp or resume not in {cp.get("job_id"), cp.get("client_request_id")}):
                raise ValueError("Resume Task ID does not match this Generator's private My Box checkpoint. No render was submitted.")
            if refresh and not cp:
                raise ValueError("There is no saved My Box Task to retrieve.")
            unresolved = bool(cp and cp["stage"] not in {"local_succeeded", "failed", "not_submitted"})
            historical_unresolved = unresolved
            refreshing = bool(refresh or resume or unresolved)
            self._capabilities = None
            self._projection_checked_at = 0.0
            origin = cp["broker_server_url"] if refreshing or final else self.node._selected_broker_server_url()
            self._run_epoch, self._run_origin = epoch, origin
            if origin != self.node._selected_broker_server_url():
                raise ValueError("Restore the original Broker address to retrieve this My Box Task.")
            broker = await self._broker(origin)
            self._guard(epoch, origin)
            token = await asyncio.to_thread(broker._bridge._load_access_token)
            auth_digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
            del token
            self._capabilities = None
            self._projection_checked_at = 0.0
            # An accepted 2.6 key remains retrievable even when the maintenance
            # adapter has no model catalogue. The authenticated refresh checks
            # its original request, account workspace, model and task.
            if refreshing and cp.get("model_id") == _host(self.node).SEEDANCE_2_6_MODEL_ID:
                current_workspace = None
            else:
                self._capabilities = await asyncio.to_thread(broker.capabilities)
                self._guard(epoch, origin)
                current_workspace = self._capabilities.workspace
            if cp and (refreshing or final) and current_workspace is not None and current_workspace["workspace_id"] != cp["selection"]["workspace_id"]:
                cp = await self._forget_frame(cp)
                raise ValueError("Restore the original account workspace to retrieve this private My Box Task.")
            if refreshing:
                # Existing task lookup is the authorization authority, including
                # when the current account no longer has a workspace projection.
                job = await self._refresh_owned_task(broker, cp, epoch=epoch, origin=origin,
                    auth_digest=auth_digest, deadline=time.monotonic() + _REFRESH_WINDOW)
                self._guard(epoch, origin)
                if job["status"] in protocol.JOB_FAILURE_STATUSES and not cp.get("render_input_sha256"):
                    with suppress(ValueError, RuntimeError, TypeError, KeyError, AttributeError):
                        cp = {**cp, "render_input_sha256": frozen_digest or self.node._render_authoring_digest()}
                await self.node._run_blocking_generation_stage(self._observe_reference_job, cp, job)
                if job["status"] == "completed" and await self._reuse_local(cp, epoch=epoch, origin=origin, restore_frame=False):
                    if _preview_task_id(cp):
                        with suppress(Exception):
                            cp, _ = await self._final_source(broker, cp)
                    await self._publish_frame(cp, broker, job, epoch=epoch, origin=origin)
                    return
                cp = await self._adopt(cp, job)
                params = {"generation_timeout_seconds": int(self.node.get_parameter_value("generation_timeout_seconds") or 3600),
                          "poll_interval_seconds": int(self.node.get_parameter_value("poll_interval_seconds") or 30)}
            else:
                projection = None
                if final:
                    saved_projection = cp.get("draft_final", {})
                    cp, source_projection = await self._final_source(broker, cp)
                    self._guard(epoch, origin)
                    parent_id = _preview_task_id(cp)
                    if not cp.get("draft_preview"):
                        if not source_projection.get("finals_by_resolution") or cp["stage"] != "local_succeeded":
                            raise ValueError("This private Broker has no available independent Final for this Draft.")
                    if final_resolution in cp.get("draft_outputs", {}) or (
                        not cp.get("draft_preview") and cp.get("draft_final_resolution") == final_resolution
                    ):
                        raise ValueError("This private Draft already has a saved Final at this resolution.")
                    projection = protocol.draft_final_target(source_projection, final_resolution)
                    child = projection.get("child_task_id")
                    if child:
                        job = await asyncio.to_thread(broker.detail, child, selection=cp["selection"])
                        self._guard(epoch, origin)
                        if job.get("draft_parent_task_id") != parent_id or (
                                source_projection.get("finals_by_resolution") and job["client_request_id"] != projection["final_client_request_id"]):
                            raise ValueError("The private Final child does not match this source Draft. No new render was submitted.")
                        stock_projection = next((source for source in (source_projection, saved_projection)
                            if _has_stock_draft_source(source)), None)
                        cp = {**cp, "job_id": child, "client_request_id": job["client_request_id"], "draft_preview": False,
                            "draft_source_task_id": parent_id, "draft_source": stock_projection or source_projection, "draft_final": source_projection,
                            "output_file": str(Path(cp["output_file"]).with_name(Path(cp["output_file"]).stem + "-final-" + child + "." + cp["output_format"]))}
                        if stock_projection:
                            cp["request_fingerprint"] = ""
                        if source_projection.get("finals_by_resolution"):
                            cp["draft_final_resolution"] = final_resolution
                        cp = await self._adopt(cp, job)
                        params = {"generation_timeout_seconds": int(self.node.get_parameter_value("generation_timeout_seconds") or 3600), "poll_interval_seconds": int(self.node.get_parameter_value("poll_interval_seconds") or 30)}
                    elif (not projection.get("eligible") or projection.get("state") != "available"
                          or type(projection.get("expires_at")) is not int or time.time() >= projection["expires_at"]):
                        raise ValueError("This private Draft Final is unavailable, expired or already reserved.")
                if not final or not projection.get("child_task_id"):
                    if shot_code_error is not None:
                        raise shot_code_error
                    self._capabilities.require_submission("draft_final" if final else "only", model=frozen_params["model_id"])
                    params = frozen_params
                    if destination_error is not None:
                        raise destination_error
                    params["_private_source_id"] = frozen_source
                    if not final:
                        # Validate the frozen snapshot, not controls edited while
                        # authentication/capabilities were in flight.
                        self._validate_snapshot(params, frozen_title, frozen_source)
                    source_cp = {**cp, "job_id": parent_id} if final else None
                    stock_required = bool(final and projection.get("stock_request_required") is True)
                    if final:
                        self._active_final_resolution = final_resolution
                        params.update(model_id=source_cp["model_id"], resolution=final_resolution, task=source_cp["task"])
                        if not stock_required:
                            params["output_format"] = source_cp["output_format"]
                        client_id = projection.get("final_client_request_id") or "mbx-final-v1-" + source_cp["job_id"].removeprefix("job-mybox-")
                        selection = source_cp["selection"]
                    else:
                        client_id = "hmb-mybox-" + uuid4().hex
                        workspace = await asyncio.to_thread(broker.workspace, create=True, explicit_selection=True)
                        self._guard(epoch, origin)
                        selection = workspace["selection"]
                        raw_draft = frozen_action
                        if raw_draft == _host(self.node).DRAFT_ACTION_FINAL:
                            raise ValueError("Use Draft final for the completed private Draft; a new Run does not reuse a Final action.")
                        if raw_draft == _host(self.node).DRAFT_ACTION_PREVIEW:
                            params.update(resolution="480p", _private_draft_preview=True)
                        if current_workspace is None and self._capabilities._queue_admission is None:
                            # Creating a workspace can make its private Stock capability visible.
                            self._capabilities = await asyncio.to_thread(broker.capabilities)
                            self._guard(epoch, origin)
                            self._capabilities.require_submission("only", model=params["model_id"])
                    capability = self._capabilities.stock_for_model(params["model_id"])
                    stock = (capability if self._capabilities._queue_admission is None and capability
                             and capability["workspace_id"] == selection["workspace_id"] else None)
                    stock_source = projection.get("stock_draft_source") if final else None
                    stock_enabled = (stock_required if final else bool(stock and stock.get(
                        "draft_preview" if params.get("_private_draft_preview") else "normal_generation") is True))
                    if not final and params["model_id"] == _host(self.node).SEEDANCE_2_5_MODEL_ID:
                        m = _host(self.node)
                        if m._requires_stock_seedance_settings(params["task"], params["duration"], audio=params["reference_audio"],
                                visual=params["reference_images"] or params["video_references"] or frozen_source):
                            if not stock_enabled:
                                raise ValueError("Automatic duration and audio-only references require this My Box workspace's Stock capability.")
                            params["_hmb_stock_settings_required"] = True
                    if stock_required and (not stock or stock.get("draft_preview") is not True or not stock_source):
                        raise ValueError("This My Box workspace cannot finalize its Stock Draft. Retrieve the same source.")
                    if params["return_last_frame"] and not (stock_enabled and stock and stock.get("return_last_frame") is True):
                        if final and not stock_required:
                            # The legacy Final call has no independent last-frame option.
                            params["return_last_frame"] = False
                        else:
                            raise ValueError("This My Box workspace cannot return a separate last-frame image.")
                    # Capability checks are read-only; never call production create.
                    bridge = broker._bridge
                    if params.get("_private_draft_preview") or final:
                        output_format = await asyncio.to_thread(bridge.require_seedance_draft_features,
                            output_format=params["output_format"], allow_output_fallback=not stock_required,
                            final_resolution=final_resolution if final else None, **({"stock_output": True} if stock_required else {}))
                        if stock_required and output_format != params["output_format"]:
                            raise ValueError("This My Box workspace cannot use the selected Stock Final output format.")
                        params["output_format"] = output_format
                    else:
                        profile = ({"resolution": params["resolution"], "refresh": True}
                                   if params["model_id"] == _host(self.node).SEEDANCE_2_6_MODEL_ID else {})
                        params["output_format"] = await asyncio.to_thread(bridge.require_seedance_features,
                            model_id=params["model_id"], task=params["task"], output_format=params["output_format"],
                            return_last_frame=params["return_last_frame"], allow_output_fallback=True, **profile)
                    self._guard(epoch, origin)
                    base = await self._payload(params, broker, selection, client_id, epoch=epoch, origin=origin,
                        final_source=source_cp, stock=stock_enabled)
                    wire = base
                    if stock_enabled:
                        from _hmb_seedance_stock_request import build_stock_request

                        wire = await build_stock_request({**base, "hmb_generation_mode": "only", "my_box_selection": selection},
                            cloud_host=protocol.STOCK_CLOUD_HOST, private=True,
                            provider_draft_id=stock_source["provider_draft_id"] if stock_source else "")
                        self._guard(epoch, origin)
                    invocation = protocol.prepare_invocation(wire, selection=selection, title=frozen_title, client_request_id=client_id,
                        queue_admission=self._capabilities._queue_admission)
                    if frozen_destination is None:
                        frozen_destination = self.node._build_generation_output_destination(draft=True).resolve()
                    host = _host(self.node)
                    base_path = self.node._normalized_video_output_path(frozen_destination, host.DELIVERY_MOV_FORMAT)
                    path = str(base_path.with_name(base_path.stem + "-mybox-" + client_id + base_path.suffix))
                    self.node._preflight_output_destination(host._SeedanceDraftOutputDestination(path), host.DELIVERY_MOV_FORMAT)
                    cp = {"schema": CHECKPOINT_SCHEMA, "version": 1, "journal_id": self._owner_journal_id, "revision": cp.get("revision", 0), "selection": selection,
                        "broker_server_url": origin, "client_request_id": client_id, "job_id": "", "stage": "prepared", "status": "submitting",
                        "model_id": params["model_id"], "task": params["task"], "output_format": params["output_format"], "output_file": path,
                        "saved_file_sha256": "", "request_fingerprint": hashlib.sha256(invocation._payload_json.encode()).hexdigest(), "updated_at_ms": int(time.time() * 1000),
                        "render_input_sha256": (source_cp.get("render_input_sha256", "") if final else frozen_digest),
                        "draft_preview": bool(params.get("_private_draft_preview")), "draft_source_task_id": source_cp["job_id"] if source_cp else "", "draft_source": source_projection if final else {}, "draft_final": source_projection if final else {}}
                    if final:
                        cp["draft_final_resolution"] = params["resolution"]
                        cp["draft_outputs"] = deepcopy(source_cp.get("draft_outputs", {}))
                    if self._capabilities._queue_admission is not None:
                        cp["queue_only_headers"] = json.loads(invocation._queue_headers_json)
                    cp["reference_lease_id"] = await self.node._run_blocking_generation_stage(
                        lambda: self.node._bind_temporary_reference_lease(
                            broker._bridge, origin, client_id, scope="my_box", wire_payload=base))
                    cp = await self._persist(cp)
                    self._guard(epoch, origin)
                    self._status("submitting", client_id)
                    submitted_this_run = True
                    job = await self._create(broker, invocation, epoch=epoch, origin=origin, auth_digest=auth_digest)
                    self._guard(epoch, origin)
                    cp = await self._adopt(cp, job)
            deadline = time.monotonic() + params["generation_timeout_seconds"]
            while job["status"] in protocol.JOB_ACTIVE_STATUSES:
                self._guard(epoch, origin)
                if job["status"] == "submission_unknown":
                    raise protocol.MyBoxError("My Box acceptance is unconfirmed. Retrieve this same Task; no automatic resubmission was performed.", code="MY_BOX_SUBMISSION_UNKNOWN", submission_outcome_unknown=True)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("My Box polling time limit reached. Retrieve this same Task; it can continue remotely.")
                await self.node._sleep(min(params["poll_interval_seconds"], remaining))
                self._guard(epoch, origin)
                job = await self._refresh_owned_task(broker, cp, epoch=epoch, origin=origin,
                    auth_digest=auth_digest, deadline=deadline)
                self._guard(epoch, origin)
                cp = await self._adopt(cp, job)
            if job["status"] == "completed":
                completion_attempted = True
                cp = await self._complete(cp, broker, job, epoch=epoch, origin=origin)
            else:
                self._set_frame_output(None)
                self._status("failed", cp.get("job_id", ""), successful=False, details="FAILURE: My Box Task failed. The saved Task and previous local video are retained.")
        except (Exception, asyncio.CancelledError) as exc:
            if not self._deleted and not getattr(self.node, "_hmb_node_deleted", False):
                with suppress(Exception):
                    current = self.checkpoint()
                    if current and current.get("client_request_id") == cp.get("client_request_id") and current.get("stage") == "local_succeeded":
                        cp = current
                rejection = bool(submitted_this_run and not cp.get("job_id") and (getattr(exc, "definitive_submission_rejection", False) or
                    (getattr(exc, "status_code", None) in {400, 401, 403, 404, 409, 413, 422, 429}
                     and not getattr(exc, "submission_outcome_unknown", False))
                    or getattr(exc, "code", "") == "MY_BOX_CANCELLED" and not self._post_started))
                if rejection and getattr(exc, "status_code", None) not in {404, 500, 502, 503, 504}:
                    await self.node._run_blocking_generation_stage(self.node._reject_unsubmitted_reference_lease)
                ambiguous = bool(not cp.get("job_id") and ((self._post_started and not rejection)
                    or (historical_unresolved and not submitted_this_run)))
                if cp.get("stage") == "local_succeeded" and completion_attempted:
                    if self._alive(epoch, origin, allow_cancelled=True):
                        with suppress(Exception):
                            self._status("succeeded", cp["job_id"], successful=True, details="SUCCESS: My Box original was saved. Refresh can restore its player.")
                    return
                if cp and cp.get("stage") not in {"local_succeeded", "failed"}:
                    status = "submission_unknown" if ambiguous else cp["status"] if cp.get("job_id") or historical_unresolved and not rejection else "not_submitted"
                    cp = await self._persist({**cp, "status": status, "stage": "interrupted" if ambiguous or cp.get("job_id") else "not_submitted"}, required=False)
                identifier = cp.get("job_id") or cp.get("client_request_id", "")
                message = "Local My Box wait stopped; an accepted Task can continue remotely. Retrieve the same Task." if isinstance(exc, asyncio.CancelledError) else self.node._safe_exception_message(exc)
                if not origin or self._alive(epoch, origin, allow_cancelled=True):
                    if (getattr(exc, "code", "") == "MY_BOX_IDENTITY_MISMATCH"
                            or ((refreshing or final) and getattr(exc, "status_code", None) in {401, 403, 404})):
                        with suppress(Exception):
                            cp = await self._forget_frame(cp)
                    self._status("submission_unknown" if ambiguous else "cancelled_locally" if isinstance(exc, asyncio.CancelledError) else "failed", identifier,
                        successful=False, details="FAILURE: " + message + ("\nExisting My Box request: " + identifier if identifier else ""))
            if isinstance(exc, asyncio.CancelledError):
                raise
        finally:
            self._active_final_resolution = ""
            self._busy = False
            self._lock.release()
            with suppress(Exception):
                self.node._update_parameter_visibility()
                self.node._sync_seedance_shot_widget(emit_change=True)
            # Submitted references have left these lists for their exact
            # process-owned lease. A failed/blocked My Box status alone has no
            # native terminal proof and never releases that lease.
            with suppress(Exception):
                if cp and cp.get("status") not in {"completed", "failed", "not_submitted"}:
                    self.node._defer_temporary_video_upload_cleanup()
                else:
                    await self.node._run_blocking_generation_stage(self.node._cleanup_temporary_video_uploads)
