"""No-network regression for ambiguous create and same-request recovery."""
from __future__ import annotations

import asyncio
import importlib.util
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hmb_seedance_clean_ci_stubs import install_clean_ci_griptape_stubs

install_clean_ci_griptape_stubs()
spec = importlib.util.spec_from_file_location("seedance_gateway_recovery", ROOT / "HMBSeedanceGeneration.py")
assert spec and spec.loader
target = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = target
spec.loader.exec_module(target)


class HTTPFailure:
    def __init__(self, code, payload):
        self.code, self.payload = code, payload

    def open(self, request, timeout):
        raise target.urllib.error.HTTPError(
            request.full_url, self.code, "synthetic error", {},
            io.BytesIO(json.dumps(self.payload).encode()),
        )


def request(code, payload, *, create=False):
    bridge = target._HMBAIBrokerBridge(opener=HTTPFailure(code, payload))
    with mock.patch.object(target._broker_transport, "_broker_load_token", return_value="test-token"), mock.patch.object(
        target._broker_transport, "_broker_validated_server_url", return_value="https://broker.invalid"
    ):
        return bridge._request_json(
            "POST", "/api/v1/generate/video" if create else "/api/v1/jobs/hmb-client-key/refresh",
            payload={} if create else None, timeout=1, submission=create,
        )


# A 502 create remains uncertain even if its error body mentions a failed job.
for body in ({}, {"status": "failed", "job_id": "job-canonical"}):
    try:
        request(502, body, create=True)
    except target._BrokerError as exc:
        assert exc.submission_outcome_unknown is True
        assert exc.definitive_submission_rejection is False
    else:
        raise AssertionError("An HTTP 502 create was treated as accepted/rejected")

# Only a same-task lookup may consume an explicit terminal record in 5xx/410.
for code, status in ((502, "failed"), (503, "cancelled"), (410, "expired")):
    result = request(code, {"status": status, "job_id": "job-canonical"})
    assert result["status"] == status and result["_http_status"] == code
for body in ({}, {"error": "gateway"}, {"status": "failed"}, {"status": "running", "job_id": "job-canonical"}):
    try:
        request(502, body)
    except target._BrokerError:
        pass
    else:
        raise AssertionError("An unproven gateway response became a terminal task")


def node_with_checkpoint(task_id="hmb-client-key", identity="client_request"):
    node = target.HMBSeedanceGeneration(name="Gateway Recovery")
    if not hasattr(node, "is_cancellation_requested"):
        node.is_cancellation_requested = False  # Host-independent CI stub.
    node._runtime_node_is_live = lambda **_kwargs: True
    node._force_save_generation_recovery_checkpoint = mock.AsyncMock(return_value=True)
    node._set_status_results = mock.Mock()
    node.status_component = SimpleNamespace(clear_execution_status=lambda **_kwargs: None)
    if task_id:
        node._set_generation_recovery_checkpoint(
            stage="submission_unknown" if identity == "client_request" else "accepted",
            task_id=task_id, task_identity=identity,
            status="submission_unknown" if identity == "client_request" else "running",
        )
        node._restore_generation_recovery_preview()
    return node


class ResponseBridge:
    def __init__(self, response):
        self.response = response
        self.lookups = []
        self.create_count = 0

    def refresh_job(self, job_id, **_kwargs):
        self.lookups.append(job_id)
        return self.response

    def generate_seedance(self, *_args, **_kwargs):
        self.create_count += 1
        raise AssertionError("Recovery must not submit a render")


class SavedLookupFailureBridge(ResponseBridge):
    def refresh_job(self, job_id, **_kwargs):
        self.lookups.append(job_id)
        raise self.response


class TimedOutCreateBridge(ResponseBridge):
    def __init__(self, *responses):
        super().__init__(None)
        self.responses = iter(responses)
        self.create_key = ""

    def require_seedance_features(self, *, output_format, **_kwargs):
        return output_format

    def generate_seedance(self, payload, **_kwargs):
        self.create_count += 1
        self.create_key = payload["client_request_id"]
        raise target._BrokerError("HTTP 504", status_code=504, submission_outcome_unknown=True)

    def refresh_job(self, job_id, **_kwargs):
        self.lookups.append(job_id)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


async def run_timed_out_create(bridge):
    node = node_with_checkpoint(task_id="")
    from _hmb_seedance_shot_code_fixture import set_test_shot_code
    set_test_shot_code(node, target)
    node._manual_agent_prompt_source = lambda: None  # Text-only fixture has no upstream Agent.
    node.set_parameter_value("model_id", target.MODEL_NAME_SEEDANCE_2_5)
    node.set_parameter_value("draft_action", target.DRAFT_ACTION_OFF)
    node.set_parameter_value(target.TASK_PARAMETER, target.TASK_TEXT_ONLY)
    node.set_parameter_value("prompt", "synthetic request")
    node.set_parameter_value("duration", 5)
    node.set_parameter_value("ratio", "adaptive")
    node.set_parameter_value("execution_expires_after", 172800)
    node.set_parameter_value("priority", 0)
    node.set_parameter_value("poll_interval_seconds", 1)
    node.set_parameter_value("generation_timeout_seconds", 30)
    selection = {"schema": target.PROJECT_SELECTION_SCHEMA,
                 "project": {"project_id": "superwings12", "project_name": "슈퍼윙즈12"}}
    node._resolve_exact_shot_generation_inputs = lambda params: dict(params, _hmb_imageasset_project_selection=selection)
    node._assert_imageasset_project_selection = mock.Mock()
    node._ensure_broker_connected = mock.AsyncMock(return_value=bridge)
    node._build_generation_output_destination = mock.Mock(return_value=object())
    node._preflight_output_destination = mock.Mock(return_value="test.mp4")
    node._start_review_case = mock.Mock()
    node._bind_temporary_reference_lease = mock.Mock(return_value="")
    node._sleep = mock.AsyncMock()
    with mock.patch.object(target, "_resolve_mp4_decode_verifier", return_value=SimpleNamespace(executable="test", backend="test")):
        try:
            await node._process_generation_impl()
        except RuntimeError as exc:
            return node, exc
    raise AssertionError("The synthetic render should end in a known failure or an unknown submission")


async def verify_recovery():
    # The fake POST returns 504 after reservation. The client adopts that job by
    # the original request key, then tolerates a gateway timeout in normal polling.
    running = {"status": "running", "job_id": "job-already-created"}
    failed = {"status": "failed", "job_id": "job-already-created"}
    gateway_timeout = target._BrokerError("HTTP 504", status_code=504)
    service_unavailable = target._BrokerError("HTTP 503", status_code=503)
    for gateway_error in (gateway_timeout, service_unavailable):
        bridge = TimedOutCreateBridge(running, gateway_error, failed)
        node, exc = await run_timed_out_create(bridge)
        assert "ended with status failed" in str(exc), str(exc)
        assert bridge.create_count == 1, str(exc)
        assert bridge.lookups == [bridge.create_key, "job-already-created", "job-already-created"]
        assert node._generation_recovery_state()["task_id"] == "job-already-created"
        assert node._generation_recovery_state()["terminal"] is True

    # The client misses the first refresh while the Broker is still polling.
    # A delayed 202 must reconnect to the one already-running provider task.
    for early in (target._BrokerUnavailableError("read timed out"), gateway_timeout,
                  target._BrokerError("not yet visible", status_code=404)):
        bridge = TimedOutCreateBridge(early, dict(running, _http_status=202), failed)
        node, exc = await run_timed_out_create(bridge)
        assert "ended with status failed" in str(exc)
        assert bridge.lookups == [bridge.create_key, bridge.create_key, "job-already-created"]
        assert bridge.create_count == 1 and node._generation_recovery_state()["terminal"]

    # An absent, malformed or unreachable lookup cannot erase the original
    # request key or authorize another create.
    for responses in (({"status": "running"},), (target._BrokerError("HTTP 401", status_code=401),),
                      (target._BrokerError("HTTP 404", status_code=404), gateway_timeout),
                      (gateway_timeout, gateway_timeout)):
        bridge = TimedOutCreateBridge(*responses)
        node, exc = await run_timed_out_create(bridge)
        assert str(exc) == "HTTP 504", str(exc)
        assert bridge.create_count == 1 and bridge.lookups == [bridge.create_key] * len(responses)
        recovery = node._generation_recovery_state()
        assert recovery["task_id"] == bridge.create_key
        assert recovery["task_identity"] == "client_request" and not recovery["terminal"]

    # Manual refresh retries only its recorded task after a temporary gateway error.
    for gateway_error in (gateway_timeout, service_unavailable):
        bridge = TimedOutCreateBridge(gateway_error, failed)
        node = node_with_checkpoint("job-already-created", "broker_task")
        node._ensure_broker_connected = mock.AsyncMock(return_value=bridge)
        node._sleep = mock.AsyncMock()
        await node._refresh_async()
        assert bridge.create_count == 0 and bridge.lookups == ["job-already-created"] * 2
        assert node._generation_recovery_state()["terminal"]

    # A server response during Refresh is separate from the saved job failure.
    terminal_id = "job-known-terminal"
    original_error = "Reference video processing timed out"
    for code, expected in (
        (404, "The Broker could not return this saved job (HTTP 404)."),
        (403, "The Broker denied access to this saved job (HTTP 403)."),
        (None, "Refresh could not contact the Broker."),
    ):
        node = node_with_checkpoint(terminal_id, "broker_task")
        node._set_generation_recovery_checkpoint(
            stage="terminal", task_id=terminal_id, task_identity="broker_task",
            status="failed", terminal=True,
        )
        node._restore_generation_recovery_preview()
        node.parameter_output_values.update(
            generation_id=terminal_id, generation_status="failed",
            provider_response={"id": terminal_id, "status": "failed", "terminal": True, "error_details": original_error},
        )
        bridge = SavedLookupFailureBridge(target._BrokerError("test lookup failure", status_code=code))
        node._ensure_broker_connected = mock.AsyncMock(return_value=bridge)
        await node._refresh_async()
        details = node._set_status_results.call_args.kwargs["result_details"]
        assert expected in details and original_error in details and terminal_id in details
        assert details.index(expected) < details.index("Saved result:") < details.index(original_error)
        assert bridge.create_count == 0 and set(bridge.lookups) == {terminal_id}
        checkpoint = node._generation_recovery_state()
        assert checkpoint["terminal"] is True and checkpoint["task_id"] == terminal_id

    # The render failure must survive reopening even when the original Broker
    # response is gone and a subsequent lookup returns an ownership-safe 404.
    node = node_with_checkpoint(terminal_id, "broker_task")
    confirmed = ResponseBridge({"job_id": terminal_id, "status": "failed", "error": original_error})
    node._ensure_broker_connected = mock.AsyncMock(return_value=confirmed)
    await node._refresh_async()
    checkpoint = json.loads(json.dumps(node._generation_recovery_state()))
    assert original_error in checkpoint["terminal_diagnostic"]["error_details"]
    node._set_generation_recovery_checkpoint(stage="terminal", task_id=terminal_id, task_identity="broker_task",
                                            status="failed", terminal=True, terminal_task={"status": "failed"})
    checkpoint = json.loads(json.dumps(node._generation_recovery_state()))
    assert original_error in checkpoint["terminal_diagnostic"]["error_details"]
    reopened = node_with_checkpoint(task_id="")
    reopened.set_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER, checkpoint)
    reopened._restore_generation_recovery_preview()
    assert original_error in reopened.parameter_output_values["provider_response"]["error_details"]
    restored_checkpoint = reopened._generation_recovery_state()
    missing = SavedLookupFailureBridge(target._BrokerError("조회 가능한 영상 작업이 없습니다.", status_code=404))
    reopened._ensure_broker_connected = mock.AsyncMock(return_value=missing)
    await reopened._refresh_async()
    details = reopened._set_status_results.call_args.kwargs["result_details"]
    assert "HTTP 404" in details and "project access" in details and original_error in details
    assert missing.lookups == [terminal_id] and missing.create_count == 0
    assert reopened._generation_recovery_state() == restored_checkpoint

    # A new canonical task is never assigned the preceding job's diagnostics.
    reopened._set_generation_recovery_checkpoint(stage="terminal", task_id="job-other", task_identity="broker_task",
                                                status="failed", terminal=True)
    assert "terminal_diagnostic" not in reopened._generation_recovery_state()

    active = node_with_checkpoint("job-unconfirmed", "broker_task")
    missing = SavedLookupFailureBridge(target._BrokerError("missing", status_code=404))
    active._ensure_broker_connected = mock.AsyncMock(return_value=missing)
    await active._refresh_async()
    details = active._set_status_results.call_args.kwargs["result_details"]
    assert "HTTP 404" in details and "render status is unconfirmed" in details
    assert active._generation_recovery_state()["status"] == "running"
    assert missing.lookups == ["job-unconfirmed"] and missing.create_count == 0

    # The canonical failed job recovered after an unknown POST unlocks Run,
    # while keeping the ID as terminal history. Refresh never creates a job.
    node = node_with_checkpoint()
    node.set_parameter_value("resume_generation_id", "hmb-client-key")
    bridge = ResponseBridge(request(502, {"status": "failed", "job_id": "job-canonical"}))
    node._ensure_broker_connected = mock.AsyncMock(return_value=bridge)
    await node._refresh_async()
    checkpoint = node._generation_recovery_state()
    assert checkpoint["task_id"] == "job-canonical"
    assert checkpoint["task_identity"] == "broker_task"
    assert checkpoint["terminal"] is True
    assert node._generation_recovery_blocks_new_submission() is False
    assert not node.get_parameter_value("resume_generation_id")
    node._assert_new_submission_is_safe()
    assert bridge.lookups == ["hmb-client-key"] and bridge.create_count == 0

    # The server giving up confirmation is not a confirmed failed provider job.
    for code in ("submission_unknown", "provider_overdue"):
        node = node_with_checkpoint()
        bridge = ResponseBridge({"status": "failed", "job_id": "job-unresolved", "terminal": True,
                                 "error_code": code, "resubmit_allowed": False, "recovery_action": "contact_admin"})
        node._ensure_broker_connected = mock.AsyncMock(return_value=bridge)
        await node._refresh_async()
        checkpoint = node._generation_recovery_state()
        assert checkpoint["status"] == "submission_unknown" and checkpoint["terminal"] is False
        assert checkpoint["task_id"] == "job-unresolved"
        assert node._generation_recovery_blocks_new_submission() is True
        assert node._hmb_generation_preview_state["action"] == "refresh_existing"
        reopened = node_with_checkpoint(task_id="")
        reopened.set_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER, json.loads(json.dumps(checkpoint)))
        reopened._restore_generation_recovery_preview()
        assert reopened._generation_recovery_blocks_new_submission() is True
        assert reopened._hmb_generation_preview_state["job_id"] == "job-unresolved"
        assert bridge.create_count == 0

    # A different explicit Resume must not discard an unresolved paid task.
    guarded = node_with_checkpoint()
    guarded.set_parameter_value("resume_generation_id", "job-unrelated")
    bridge = ResponseBridge({"status": "running", "job_id": "hmb-client-key"})
    guarded._ensure_broker_connected = mock.AsyncMock(return_value=bridge)
    await guarded._process_generation_impl()
    assert bridge.lookups == ["hmb-client-key"] and bridge.create_count == 0
    assert guarded._generation_recovery_state()["task_id"] == "hmb-client-key"

    # Explicit same-key Resume promotes to canonical ID; a normal independent
    # manual Resume remains available when no unresolved checkpoint exists.
    for existing, resume, response_id in (("hmb-client-key", "hmb-client-key", "job-canonical"), ("", "job-manual", "job-manual")):
        node = node_with_checkpoint(existing)
        node.set_parameter_value("resume_generation_id", resume)
        node.set_parameter_value("prompt", "test resume")
        node.set_parameter_value("poll_interval_seconds", 1)
        node.set_parameter_value("generation_timeout_seconds", 30)
        bridge = ResponseBridge({"status": "failed", "job_id": response_id})
        node._ensure_broker_connected = mock.AsyncMock(return_value=bridge)
        node._preflight_output_destination = mock.Mock()
        node._output_file = SimpleNamespace(build_file=lambda: object(), _default_filename="output.mp4")
        try:
            await node._process_generation_impl()
        except RuntimeError as exc:
            assert "ended with status failed" in str(exc), str(exc)
        else:
            raise AssertionError("Synthetic failed Resume should report failure")
        assert bridge.lookups == [resume] and bridge.create_count == 0
        assert node._generation_recovery_state()["task_id"] == response_id
        assert node._generation_recovery_blocks_new_submission() is False
        assert not node.get_parameter_value("resume_generation_id")


asyncio.run(verify_recovery())
print("HMB Seedance gateway recovery: PASS (unknown create, exact terminal lookup, missing-ID safety, canonical Resume, unresolved-provider retention, no create replay)")
