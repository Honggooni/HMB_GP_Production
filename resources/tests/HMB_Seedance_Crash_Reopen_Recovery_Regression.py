"""Crash/reopen recovery contract for the Seedance preview action.

An accepted (or ambiguously submitted) Broker job must survive the local
Griptape process going away.  Hydration recreates only the central
``refresh_existing`` action for the authoritative saved task ID; it never
contacts the Broker automatically and never submits a replacement render.
"""

from __future__ import annotations

import asyncio
import atexit
import importlib.util
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _hmb_seedance_clean_ci_stubs import install_clean_ci_griptape_stubs


install_clean_ci_griptape_stubs()


def load_target():
    module_path = ROOT / "HMBSeedanceGeneration.py"
    spec = importlib.util.spec_from_file_location(
        "hmb_seedance_crash_reopen_recovery_regression_target",
        module_path,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the Seedance recovery target.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


target = load_target()
_journal_directory = tempfile.TemporaryDirectory(prefix="hmb-crash-recovery-")
atexit.register(_journal_directory.cleanup)
target._seedance_recovery_journal_path = lambda key: Path(_journal_directory.name) / f"{key}.json"


def artifact(path: Path):
    return target.VideoUrlArtifact(value=str(path), name=path.name)


def reopened_node(
    *,
    job_id: str,
    status: str,
    video: object | None = None,
    provider_response: dict | None = None,
):
    """Simulate host output hydration followed by every real load hook."""

    node = target.HMBSeedanceGeneration(
        name=f"Seedance Reopened {status or 'Idle'}"
    )
    node.parameter_output_values.update(
        {
            "generation_id": job_id,
            "generation_status": status,
            "provider_response": provider_response,
            "video_url": video,
            "VIDEO_OUT": video,
        }
    )
    # Prove load merely exposes the action.  Network retrieval is user-driven.
    schedules: list[str] = []
    node._schedule_existing_generation_refresh = lambda: schedules.append(
        "unexpected-auto-refresh"
    )
    for hook_name in ("after_deserialize", "after_load", "on_loaded"):
        getattr(node, hook_name)()
    assert schedules == [], "Reopening must not contact the Broker automatically."
    return node, target._seedance_generation_preview_value(
        node._hmb_generation_preview_state
    )


# Accepted and recoverable jobs recreate the central same-job button after a
# process crash. Repeated lifecycle callbacks must remain idempotent.
for persisted_status in (
    "queued",
    "running",
    "cancelled_locally",
    "timed_out",
    "submission_unknown",
):
    persisted_id = f"reopen-{persisted_status}-job"
    node, preview = reopened_node(
        job_id=persisted_id,
        status=persisted_status,
        provider_response={
            "transport": "fn_ai_broker",
            "id": persisted_id,
            "status": persisted_status,
        },
    )
    assert preview["job_id"] == persisted_id
    assert preview["action"] == "refresh_existing"
    assert node.parameter_output_values["generation_id"] == persisted_id


# Griptape Nodes 0.95.1 does not invoke custom deserialize/load hooks.  The
# real desktop recovery point is HMB's deferred post-registration callback,
# after host output commands have replayed.  Keep this production path covered
# separately from the compatibility hooks above.
post_registration_id = "reopen-post-registration-running"
post_registration = target.HMBSeedanceGeneration(
    name="Seedance Reopened Post Registration"
)
# Remote Shot routing hides its managed inputs and prompt cable, never the
# public rendered-video output used to chain a result into Video Editing or
# Video Extension.  The preview-only ``video_url`` property remains separate.
video_out = post_registration.get_parameter_by_name("VIDEO_OUT")
assert video_out.allowed_modes == {target.ParameterMode.OUTPUT}
assert video_out.hide is False
assert video_out.hide_property is True
assert video_out.hide_label is False
assert video_out.ui_options["grid_item"] is True
assert video_out.ui_options["hide"] is False
assert video_out.ui_options["hide_property"] is True
assert video_out.ui_options["hide_label"] is False
assert video_out.ui_options["hide_handles"] is False
post_registration.parameter_output_values.update(
    {
        "generation_id": post_registration_id,
        "generation_status": "running",
        "provider_response": {
            "transport": "fn_ai_broker",
            "id": post_registration_id,
            "status": "running",
        },
    }
)
post_registration._reconcile_shared_shot_routing = lambda: None
post_registration_schedules: list[str] = []
post_registration._schedule_existing_generation_refresh = (
    lambda: post_registration_schedules.append("unexpected-auto-refresh")
)
post_registration._hmb_post_registration_shot_discovery()
post_registration_preview = target._seedance_generation_preview_value(
    post_registration._hmb_generation_preview_state
)
assert post_registration_preview["job_id"] == post_registration_id
assert post_registration_preview["action"] == "refresh_existing"
assert post_registration_schedules == []


def verify_shot_edit_lock_recovery():
    # The same durable channel/Shot UUIDs can appear in two open copies of a
    # workflow. Only actual members of the submitting retained flow are locked.
    channel = "11111111-1111-4111-8111-111111111111"
    shot = "22222222-2222-4222-8222-222222222222"
    origin = {"channel_uuid": channel, "shot_uuid": shot, "number": 2, "name": "Shot 2",
              "source_node_instance_id": "33333333-3333-4333-8333-333333333333"}
    identity = {"channel_uuid": channel, "shot_uuid": shot}
    owner = target.HMBSeedanceGeneration(name="Edit lock recovery")
    listener, other = SimpleNamespace(name="same flow"), SimpleNamespace(name="other workflow")
    routing = target._shot_routing
    transitions = []
    listener._hmb_shot_edit_locks_changed = lambda: transitions.append(routing.shot_edit_locks(listener))
    owner._hmb_shot_edit_locks_changed = lambda: None
    scope = lambda node: ("other", [other]) if node is other else ("original", [owner, listener])

    def verify_second_open(checkpoint):
        # Two open versions of a save may still have the same journal ID.
        # The second gets its own journal, not a new live render lease.
        second = target.HMBSeedanceGeneration(name="Second workflow")
        second_scope = lambda node: ("copy", [second]) if node is second else scope(node)
        with mock.patch.object(owner, "_runtime_node_is_live", return_value=True), \
                mock.patch.object(routing, "_same_flow_nodes", second_scope):
            second.set_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER, deepcopy(checkpoint),
                                       initial_setup=True, emit_change=False)
            second._restore_generation_recovery_preview()
            restored = second._generation_recovery_state()
            assert restored["journal_id"] and restored["journal_id"] != checkpoint["journal_id"]
            assert dict(restored, journal_id=checkpoint["journal_id"]) == checkpoint
            assert not routing.shot_edit_locks(second, prompt_document=True)
            assert routing.shot_edit_locks(second) == routing.shot_edit_locks(owner)
            assert second._generation_recovery_blocks_new_submission()
            routing.set_shot_edit_lock(second, None)

    current = target._seedance_recovery_value({
        "task_id": "hmb-synthetic-client", "task_identity": "client_request", "stage": "pre_submit",
        "status": "submitting", "generation_origin": origin,
    })
    with mock.patch.object(routing, "_same_flow_nodes", scope):
        owner.set_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER, current, initial_setup=True, emit_change=False)
        owner._restore_generation_recovery_preview()
        assert not routing.shot_edit_locks(listener)
        assert owner._generation_recovery_blocks_new_submission()
        owner._generation_run_active.set()
        for status in ("submission_unknown", "running", "timed_out", "cancelled_locally"):
            current.update(status=status, stage="submission_unknown" if status == "submission_unknown" else "accepted")
            owner._sync_render_edit_lock(current)
            assert routing.shot_edit_locks(listener) == [identity]
            assert routing.shot_edit_locks(other) == []
        assert transitions == [[identity]]
        owner._sync_render_edit_lock({**current, "status": "failed", "terminal": True, "stage": "terminal"})
        assert transitions == [[identity], []]
        owner._sync_render_edit_lock(current)
        owner._sync_render_edit_lock({**current, "status": "succeeded", "stage": "local_succeeded"})
        assert transitions == [[identity], [], [identity], []]
        owner._sync_render_edit_lock({**current, "generation_origin": {}})
        assert routing.shot_edit_locks(listener) == []
        owner._generation_run_active.clear()

        # A saved 1.0.77 Draft whose POST returned an ambiguous HTTP 502
        # should protect the request ID without disabling any editing surface.
        saved = dict(current, status="submission_unknown", stage="submission_unknown")
        owner._sync_render_edit_lock(saved)
        assert not routing.shot_edit_locks(listener, prompt_document=True)
        owner.set_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER, saved, initial_setup=True, emit_change=False)
        owner._restore_generation_recovery_preview()
        checkpoint = deepcopy(owner._generation_recovery_state())
        assert routing.shot_edit_locks(listener, prompt_document=True) == []
        assert not routing.shot_edit_locks(listener)
        assert owner._shot_edit_widget_fields(identity) == {"shot_edit_locks": [], "shot_edit_fields": []}
        assert owner._hmb_video_gallery.activity.get("saved_wait")
        routing.assert_shot_editable(listener, channel, shot)
        assert owner._model_reset_job_unresolved() and owner._generation_recovery_blocks_new_submission()
        assert owner._retry_uses_existing_generation(checkpoint)
        verify_second_open(checkpoint)
        for changed in ({"task_id": "hmb-other-request"}, {"task_identity": "broker_task"},
                        {"stage": "pre_submit", "status": "submitting"}):
            owner._sync_render_edit_lock({**saved, **changed})
            assert not routing.shot_edit_locks(listener, prompt_document=True)
            assert not routing.shot_edit_locks(listener)
        owner._sync_render_edit_lock(saved)
        for flag, active in (("_generation_run_active", SimpleNamespace(is_set=lambda: True)),
                             ("_generation_refresh_running", True), ("_hmb_draft_finalize_pending", True)):
            with mock.patch.object(owner, flag, active):
                owner._sync_render_edit_lock(saved)
                assert routing.shot_edit_locks(listener, prompt_document=True) == [identity]
                assert routing.shot_edit_locks(listener) == [identity]
            owner._sync_render_edit_lock(saved)
            assert routing.shot_edit_locks(listener, prompt_document=True) == []
            assert not routing.shot_edit_locks(listener)
        assert owner._generation_recovery_state() == checkpoint
        routing.set_shot_edit_lock(owner, None)

        # A saved queue observation can be retried from either Run or Refresh.
        # An offline lookup must not leave a new lease behind after it finishes.
        queued = dict(saved, task_id="hmb-saved-queue", task_identity="broker_task",
                      status="queued", stage="refresh")
        owner.set_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER, queued, initial_setup=True, emit_change=False)
        owner._restore_generation_recovery_preview()
        checkpoint = deepcopy(owner._generation_recovery_state())
        verify_second_open(checkpoint)
        owner._runtime_node_is_live = lambda **kwargs: True
        observed = []

        async def offline(**kwargs):
            observed.append((owner._authoritative_existing_generation_id(), routing.shot_edit_locks(listener),
                             routing.shot_edit_locks(listener, prompt_document=True)))
            raise RuntimeError("offline")

        async def exercise_lookup():
            manager = SimpleNamespace(event_loop=asyncio.get_running_loop())
            with mock.patch.object(target.GriptapeNodes, "EventManager", return_value=manager):
                await owner.aprocess()
                assert not owner._generation_run_active.is_set()
                assert not routing.shot_edit_locks(listener)
                assert owner._generation_recovery_blocks_new_submission()
                owner._on_refresh_clicked(None, None)
                assert owner._generation_refresh_running
                owner._on_refresh_clicked(None, None)  # no second lookup
                while owner._generation_refresh_running:
                    await asyncio.sleep(0.001)
                assert not routing.shot_edit_locks(listener)
                assert owner._generation_recovery_blocks_new_submission()

        with mock.patch.object(owner, "_ensure_broker_connected", new=offline), \
                mock.patch.object(owner, "_set_status_results", create=True), \
                mock.patch.object(target._hmb_runtime, "require_griptape_adapter"):
            asyncio.run(asyncio.wait_for(exercise_lookup(), timeout=5))
        assert observed == [(queued["task_id"], [identity], [identity])] * 2
        assert owner._generation_recovery_state() == checkpoint
        with mock.patch.object(owner, "_hmb_draft_finalize_pending", True):
            assert not owner._saved_broker_wait(checkpoint)

        # A refresh may rewrite a checkpoint and clear the hydration marker.
        # The retained server status must not re-acquire a lease after exit.
        active = dict(checkpoint, status="running")
        owner._generation_refresh_running = True
        owner.set_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER, active, emit_change=False)
        owner._sync_render_edit_lock(active)
        assert routing.shot_edit_locks(listener, prompt_document=True) == [identity]
        owner._generation_refresh_running = False
        owner._sync_render_edit_lock(active)
        assert not routing.shot_edit_locks(listener)
        assert owner._generation_recovery_blocks_new_submission()
        routing.set_shot_edit_lock(owner, None)


verify_shot_edit_lock_recovery()


async def verify_pending_route_switch():
    # The selector is editable. Run, status and the gallery must all agree
    # about the outstanding task instead of polling the new model's history.
    node, original = reopened_node(job_id="hmb-route-original", status="submission_unknown")
    node._runtime_node_is_live = lambda **_: True
    checkpoint = deepcopy(node._generation_recovery_state())
    node.parameter_values[target.KLING_4_CHECKPOINT] = {"generation_id": "old-kling", "status": "succeeded"}
    node.set_parameter_value("model_id", target.MODEL_NAME_KLING_4)
    assert node._uses_local_kling() and not node._hmb_model_reset_request
    assert node._generation_recovery_state() == checkpoint
    assert not node._authoritative_existing_generation_id()
    node._sync_seedance_shot_widget()
    preview = node.get_parameter_value(target.SEEDANCE_SHOT_WIDGET_PARAMETER)["generation"]
    assert preview["action"] == "none" and not preview["job_id"]
    assert "Seedance 2.5" in preview["guidance"]
    assert node._hmb_video_gallery.activity["model"] == "Seedance"
    with mock.patch.object(node, "_set_status_results", create=True) as status, \
            mock.patch.object(node, "_ensure_broker_connected", side_effect=RuntimeError("offline")) as connect, \
            mock.patch.object(node, "_process_local_kling") as kling, \
            mock.patch.object(node, "_process_generation") as create, \
            mock.patch.object(target._hmb_runtime, "require_griptape_adapter"):
        await node.aprocess()
        await node._refresh_async()
        assert status.call_count == 2
        assert all("Seedance 2.5" in entry.kwargs["result_details"] for entry in status.call_args_list)
        connect.assert_not_called()
        kling.assert_not_called()
        create.assert_not_called()
        assert node._generation_recovery_state() == checkpoint
        node.set_parameter_value("model_id", target.MODEL_NAME_SEEDANCE_2_5)
        node.set_parameter_value("resume_generation_id", "job-unrelated")
        assert node._authoritative_existing_generation_id() == original["job_id"]
        assert node._generation_preview_for_widget()["action"] == "refresh_existing"
        await node.aprocess()
        connect.assert_awaited_once()
        assert node._generation_recovery_state() == checkpoint
        create.assert_not_called()

    other = target.HMBSeedanceGeneration(name="Existing Kling job")
    other._runtime_node_is_live = lambda **_: True
    other.parameter_values[target.KLING_4_CHECKPOINT] = {"generation_id": "existing-kling", "status": "running"}
    other.parameter_values[target.KLING_4_RESUME] = "another-kling"
    other.parameter_values["resume_generation_id"] = "job-unrelated"
    with mock.patch.object(other, "_set_status_results", create=True) as status, \
            mock.patch.object(other, "_ensure_broker_connected") as connect, \
            mock.patch.object(other, "_process_local_kling") as kling:
        await other._aprocess_impl()
        await other._refresh_async()
        assert status.call_count == 2 and all("Kling 4.0" in call.kwargs["result_details"] for call in status.call_args_list)
        kling.assert_not_called()
        connect.assert_not_called()
        other.set_parameter_value("model_id", target.MODEL_NAME_KLING_4)
        assert other._authoritative_existing_generation_id() == "existing-kling"
        await other._aprocess_impl()
        kling.assert_awaited_once_with(refresh=True)

    # A change while the original GET is in progress must neither install
    # that late result on Kling nor strand the broker action on return.
    late, _ = reopened_node(job_id="hmb-route-late", status="submission_unknown")
    late._runtime_node_is_live = lambda **_: True
    before = deepcopy(late._generation_recovery_state())
    late.parameter_output_values["generation_id"] = "job-mybox-stale"
    assert late._authoritative_existing_generation_id() == before["task_id"]
    bridge = mock.Mock()

    async def reply_after_switch(function, job_id, **kwargs):
        assert function is bridge.refresh_job and job_id == before["task_id"]
        late.set_parameter_value("model_id", target.MODEL_NAME_KLING_4)
        return {"id": job_id, "status": "succeeded"}

    with mock.patch.object(late, "_ensure_broker_connected", return_value=bridge), \
            mock.patch.object(asyncio, "to_thread", side_effect=reply_after_switch) as lookup, \
            mock.patch.object(late, "_normalize_broker_task") as consume:
        await late._refresh_async()
        lookup.assert_awaited_once()
        consume.assert_not_called()
        assert late._generation_recovery_state() == before
        assert "Seedance 2.5" in late._generation_preview_for_widget()["guidance"]
        late.set_parameter_value("model_id", target.MODEL_NAME_SEEDANCE_2_5)
        restored = late._generation_preview_for_widget()
        assert restored["job_id"] == before["task_id"] and restored["action"] == "refresh_existing"

    for owner, parameter, value in (
        ("My Box", target._my_box_node.CHECKPOINT_PARAMETER, {"job_id": "job-mybox-test", "stage": "accepted"}),
        ("BytePlus", target._managed_seedance.CHECKPOINT, {"generation_id": "native-pending", "status": "queued"}),
    ):
        source = target.HMBSeedanceGeneration(name=owner)
        source._runtime_node_is_live = lambda **_: True
        source.parameter_values[parameter] = deepcopy(value)
        source.set_parameter_value("model_id", target.MODEL_NAME_KLING_4)
        assert source._uses_local_kling() and not source._authoritative_existing_generation_id()
        with mock.patch.object(source, "_set_status_results", create=True) as status, \
                mock.patch.object(source, "_process_generation") as create, \
                mock.patch.object(source, "_process_local_kling") as kling:
            await source._aprocess_impl()
            await source._refresh_async()
            assert status.call_count == 2 and all(owner in call.kwargs["result_details"] for call in status.call_args_list)
            assert source.get_parameter_value(parameter) == value
            create.assert_not_called()
            kling.assert_not_called()


asyncio.run(verify_pending_route_switch())


# The client request ID is checkpointed before the billable create call.  If
# the app dies while its status is still ``submitting``, acceptance is unknown:
# reopen may only retrieve this same idempotent request, never submit again.
submitting_id = "hmb-client-request-before-crash"
submitting_node, submitting_preview = reopened_node(
    job_id=submitting_id,
    status="submitting",
    provider_response={
        "transport": "fn_ai_broker",
        "id": submitting_id,
        "status": "submitting",
    },
)
assert submitting_preview["job_id"] == submitting_id
assert submitting_preview["phase"] == "submission_unknown"
assert submitting_preview["action"] == "refresh_existing"
assert submitting_node.parameter_output_values["generation_id"] == submitting_id


# No authoritative ID means there is nothing safe to retrieve.  A stale
# in-memory preview must not manufacture a button or a task identity.
idle = target.HMBSeedanceGeneration(name="Seedance Reopened Without ID")
idle._hmb_generation_preview_state = target._seedance_generation_preview_value(
    {
        "phase": "running",
        "job_id": "stale-runtime-only-job",
        "action": "refresh_existing",
    }
)
idle.parameter_output_values.update(
    {"generation_id": "", "generation_status": "running"}
)
idle_schedules: list[str] = []
idle._schedule_existing_generation_refresh = lambda: idle_schedules.append(
    "unexpected-auto-refresh"
)
idle.after_deserialize()
idle_preview = target._seedance_generation_preview_value(
    idle._hmb_generation_preview_state
)
assert idle_preview["job_id"] == ""
assert idle_preview["action"] == "none"
assert idle_schedules == []


with tempfile.TemporaryDirectory(prefix="hmb-seedance-reopen-") as temporary:
    temporary_root = Path(temporary)
    present_path = temporary_root / "completed.mp4"
    present_path.write_bytes(b"\x00\x00\x00\x18ftypmp42recovery")

    # A completed job with its local output intact needs no recovery button.
    present_id = "reopen-completed-local-media"
    _present_node, present_preview = reopened_node(
        job_id=present_id,
        status="succeeded",
        video=artifact(present_path),
        provider_response={
            "transport": "fn_ai_broker",
            "id": present_id,
            "status": "succeeded",
        },
    )
    assert present_preview["phase"] == "succeeded"
    assert present_preview["has_existing_video"] is True
    assert present_preview["action"] == "none"

    # Griptape Nodes 0.95.1 emits and awaits saved SetParameterValueRequest
    # commands in node-parameter order. The recovery property is therefore an
    # intentional final hydration sentinel: video/status outputs must already
    # exist when it decides whether the completed job still needs retrieval.
    source = (ROOT / "HMBSeedanceGeneration.py").read_text(encoding="utf-8")
    class_offset = source.index("class HMBSeedanceGeneration")
    recovery_offset = source.index(
        "name=SEEDANCE_RECOVERY_PARAMETER",
        class_offset,
    )
    for earlier_parameter in (
        'name="provider_response"',
        'name="video_url"',
        'name="VIDEO_OUT"',
        'name="last_frame_url"',
        'name="generation_id"',
        'name="generation_status"',
        'name="broker_notice"',
    ):
        assert source.index(earlier_parameter, class_offset) < recovery_offset

    ordered_id = "reopen-ordered-local-success"
    ordered_node = target.HMBSeedanceGeneration(
        name="Seedance Ordered Hydration Success"
    )
    ordered_artifact = artifact(present_path)
    # Mirror the host replay: output commands first, final recovery property
    # last. The hidden property is read-only to the browser but remains writable
    # by this node and by the host's initial_setup path.
    ordered_node.parameter_output_values.update(
        {
            "video_url": ordered_artifact,
            "VIDEO_OUT": ordered_artifact,
            "provider_response": {
                "transport": "fn_ai_broker",
                "id": ordered_id,
                "status": "succeeded",
            },
            "generation_id": ordered_id,
            "generation_status": "succeeded",
        }
    )
    ordered_node.set_parameter_value(
        target.SEEDANCE_RECOVERY_PARAMETER,
        {
            "schema": target.SEEDANCE_RECOVERY_SCHEMA,
            "version": target.SEEDANCE_RECOVERY_VERSION,
            "revision": 7,
            "stage": "local_succeeded",
            "task_id": ordered_id,
            "task_identity": "broker_task",
            "status": "succeeded",
            "terminal": False,
            "updated_at_ms": 1,
            "model_id": target.SEEDANCE_2_5_MODEL_ID,
            "output_format": "mp4",
            "return_last_frame": False,
            "output_file": str(present_path),
        },
        initial_setup=True,
        emit_change=False,
    )
    ordered_node._hmb_post_hydration_state_restore()
    ordered_preview = target._seedance_generation_preview_value(
        ordered_node._hmb_generation_preview_state
    )
    recovery_parameter = ordered_node.get_parameter_by_name(
        target.SEEDANCE_RECOVERY_PARAMETER
    )
    assert getattr(recovery_parameter, "settable") is False
    assert getattr(recovery_parameter, "serializable") is True
    assert ordered_preview["job_id"] == ordered_id
    assert ordered_preview["phase"] == "succeeded"
    assert ordered_preview["has_existing_video"] is True
    assert ordered_preview["action"] == "none"

    # Host workflow saves do not reliably serialize video_url/VIDEO_OUT.  The
    # durable local_succeeded checkpoint itself proves that publication and
    # verification completed, so the same node must permit one new explicit
    # render without forcing a duplicate retrieval of the old task.
    completed_without_outputs_id = "reopen-local-success-no-video-output"
    completed_without_outputs = target.HMBSeedanceGeneration(
        name="Seedance Local Success Without Serialized Artifact"
    )
    completed_without_outputs.parameter_output_values.update(
        {
            "video_url": None,
            "VIDEO_OUT": None,
            "provider_response": {
                "transport": "fn_ai_broker",
                "id": completed_without_outputs_id,
                "status": "succeeded",
            },
            "generation_id": completed_without_outputs_id,
            "generation_status": "succeeded",
        }
    )
    completed_without_outputs.set_parameter_value(
        target.SEEDANCE_RECOVERY_PARAMETER,
        {
            "schema": target.SEEDANCE_RECOVERY_SCHEMA,
            "version": target.SEEDANCE_RECOVERY_VERSION,
            "revision": 8,
            "stage": "local_succeeded",
            "task_id": completed_without_outputs_id,
            "task_identity": "broker_task",
            "status": "succeeded",
            "terminal": False,
            "updated_at_ms": 2,
            "model_id": target.SEEDANCE_2_5_MODEL_ID,
            "output_format": "mp4",
            "return_last_frame": False,
            "output_file": str(present_path),
        },
        initial_setup=True,
        emit_change=False,
    )
    assert (
        completed_without_outputs._generation_recovery_blocks_new_submission()
        is False
    )
    completed_without_outputs._assert_new_submission_is_safe()
    assert (
        completed_without_outputs.parameter_output_values["generation_id"]
        == completed_without_outputs_id
    ), "Completed task identity remains available as non-blocking history."

    # A submission_unknown recovery starts with an idempotent client_request
    # identity.  If Refresh later downloads, verifies, and publishes that
    # exact result, ``local_succeeded`` is the durable consumed-result proof;
    # the provisional identity must not keep blocking every later explicit
    # Run.  This is the saved-state shape produced by the 2026-08-28 field
    # failure (hmb-* ID, successful local artifact, client_request identity).
    recovered_client_success_id = "hmb-reopen-client-local-success"
    recovered_client_success = target.HMBSeedanceGeneration(
        name="Seedance Recovered Client Request Local Success"
    )
    recovered_client_success.parameter_output_values.update(
        {
            "video_url": None,
            "VIDEO_OUT": None,
            "provider_response": {
                "transport": "fn_ai_broker",
                "id": recovered_client_success_id,
                "status": "succeeded",
                "provider_task_registered": True,
            },
            "generation_id": recovered_client_success_id,
            "generation_status": "succeeded",
        }
    )
    recovered_client_success.set_parameter_value(
        target.SEEDANCE_RECOVERY_PARAMETER,
        {
            "schema": target.SEEDANCE_RECOVERY_SCHEMA,
            "version": target.SEEDANCE_RECOVERY_VERSION,
            "revision": 9,
            "stage": "local_succeeded",
            "task_id": recovered_client_success_id,
            "task_identity": "client_request",
            "status": "succeeded",
            "terminal": False,
            "updated_at_ms": 3,
            "model_id": target.SEEDANCE_2_5_MODEL_ID,
            "output_format": "mp4",
            "return_last_frame": False,
            "output_file": str(present_path),
        },
        initial_setup=True,
        emit_change=False,
    )
    assert (
        recovered_client_success._generation_recovery_blocks_new_submission()
        is False
    )
    recovered_client_success._assert_new_submission_is_safe()

    # StartFlow may hydrate this durable property before provider_response and
    # video_url.  The node must therefore accept the completed checkpoint even
    # when those output caches are not available yet.  ``local_succeeded`` is
    # backend-authored only after verified atomic publication.
    early_hydrated_client_success_id = "hmb-reopen-early-hydrated-local-success"
    early_hydrated_client_success = target.HMBSeedanceGeneration(
        name="Seedance Early Hydrated Client Request Local Success"
    )
    early_hydrated_client_success.parameter_output_values.update(
        {
            "video_url": None,
            "VIDEO_OUT": None,
            "provider_response": None,
            "generation_id": early_hydrated_client_success_id,
            "generation_status": "succeeded",
        }
    )
    early_hydrated_client_success.set_parameter_value(
        target.SEEDANCE_RECOVERY_PARAMETER,
        {
            "schema": target.SEEDANCE_RECOVERY_SCHEMA,
            "version": target.SEEDANCE_RECOVERY_VERSION,
            "revision": 10,
            "stage": "local_succeeded",
            "task_id": early_hydrated_client_success_id,
            "task_identity": "client_request",
            "status": "succeeded",
            "terminal": False,
            "updated_at_ms": 4,
            "model_id": target.SEEDANCE_2_5_MODEL_ID,
            "output_format": "mp4",
            "return_last_frame": False,
            "output_file": str(temporary_root / "unproven-missing.mp4"),
        },
        initial_setup=True,
        emit_change=False,
    )
    assert (
        early_hydrated_client_success._generation_recovery_blocks_new_submission()
        is False
    )
    early_hydrated_client_success._assert_new_submission_is_safe()

    # Conversely, remote_succeeded means the paid result has not completed
    # local publication.  A stale video from an earlier render must never make
    # that different task look consumed.
    remote_success_id = "reopen-remote-success-with-stale-video"
    remote_success = target.HMBSeedanceGeneration(
        name="Seedance Remote Success With Stale Local Artifact"
    )
    stale_artifact = artifact(present_path)
    remote_success.parameter_output_values.update(
        {
            "video_url": stale_artifact,
            "VIDEO_OUT": stale_artifact,
            "provider_response": {
                "transport": "fn_ai_broker",
                "id": remote_success_id,
                "status": "succeeded",
            },
            "generation_id": remote_success_id,
            "generation_status": "succeeded",
        }
    )
    remote_success.set_parameter_value(
        target.SEEDANCE_RECOVERY_PARAMETER,
        {
            "schema": target.SEEDANCE_RECOVERY_SCHEMA,
            "version": target.SEEDANCE_RECOVERY_VERSION,
            "revision": 9,
            "stage": "remote_succeeded",
            "task_id": remote_success_id,
            "task_identity": "broker_task",
            "status": "succeeded",
            "terminal": False,
            "updated_at_ms": 3,
            "model_id": target.SEEDANCE_2_5_MODEL_ID,
            "output_format": "mp4",
            "return_last_frame": False,
            "output_file": str(present_path),
        },
        initial_setup=True,
        emit_change=False,
    )
    assert remote_success._generation_recovery_blocks_new_submission() is True
    try:
        remote_success._assert_new_submission_is_safe()
    except RuntimeError as exc:
        assert remote_success_id in str(exc)
    else:
        raise AssertionError(
            "A remote-only success was released by an earlier local video."
        )

    # Saved project outputs may use a Griptape macro. Availability must be
    # tested on File(...).resolve(), not on the literal macro string.
    class MacroResolvingFile:
        def __init__(self, value: object) -> None:
            self.value = str(value)

        def resolve(self) -> str:
            assert self.value == "{workspace_dir}/completed.mp4"
            return str(present_path)

    macro_id = "reopen-completed-macro-media"
    macro_artifact = target.VideoUrlArtifact(
        value="{workspace_dir}/completed.mp4",
        name="completed.mp4",
    )
    with mock.patch.object(target, "File", MacroResolvingFile):
        _macro_node, macro_preview = reopened_node(
            job_id=macro_id,
            status="succeeded",
            video=macro_artifact,
            provider_response={
                "transport": "fn_ai_broker",
                "id": macro_id,
                "status": "succeeded",
            },
        )
    assert macro_preview["phase"] == "succeeded"
    assert macro_preview["has_existing_video"] is True
    assert macro_preview["action"] == "none"

    # The output reference may deserialize even though the file was deleted or
    # never finished publishing.  The paid remote result remains retrievable.
    missing_path = temporary_root / "missing-after-crash.mp4"
    missing_id = "reopen-completed-missing-media"
    missing_node, missing_preview = reopened_node(
        job_id=missing_id,
        status="succeeded",
        video=artifact(missing_path),
        provider_response={
            "transport": "fn_ai_broker",
            "id": missing_id,
            "status": "succeeded",
        },
    )
    assert not missing_path.exists()
    assert missing_preview["job_id"] == missing_id
    assert missing_preview["has_existing_video"] is False
    assert missing_preview["action"] == "refresh_existing"
    assert missing_node.parameter_output_values["generation_id"] == missing_id


# A definitively terminal failure is kept visible but cannot be restarted or
# resubmitted by the recovery UI.  The explicit terminal flag distinguishes it
# from a local/UI failure whose same remote job may still need retrieval.
terminal_id = "reopen-terminal-failure"
_terminal_node, terminal_preview = reopened_node(
    job_id=terminal_id,
    status="failed",
    provider_response={
        "transport": "fn_ai_broker",
        "id": terminal_id,
        "status": "failed",
        "terminal": True,
    },
)
assert terminal_preview["phase"] == "failed"
assert terminal_preview["job_id"] == terminal_id
assert terminal_preview["action"] == "none"


# Pressing the node's normal Run control after reopen cannot bypass the
# recovery action and create a replacement task. A confirmed terminal task is
# the only persisted failure state that releases this guard.
blocked_id = "reopen-new-create-guard"
blocked_node, _blocked_preview = reopened_node(
    job_id=blocked_id,
    status="running",
    provider_response={
        "transport": "fn_ai_broker",
        "id": blocked_id,
        "status": "running",
    },
)
try:
    blocked_node._assert_new_submission_is_safe()
except RuntimeError as exc:
    assert blocked_id in str(exc)
    assert "replacement render was not submitted" in str(exc)
else:
    raise AssertionError("An unresolved recovered task allowed a new create.")
assert terminal_preview["action"] == "none"
assert _terminal_node._generation_recovery_blocks_new_submission() is False

for failure in (PermissionError("share unavailable"), OSError("disconnected drive")):
    with mock.patch.object(Path, "is_file", side_effect=failure):
        assert not blocked_node._generation_artifact_is_locally_available("archived/clip.mov")
        assert blocked_node._generation_recovery_blocks_new_submission()
        assert _terminal_node._generation_artifact_is_locally_available("https://example.org/clip.mov")
assert not blocked_node._generation_artifact_is_locally_available("https://[invalid")

for unresolved_status in (
    "submission_unknown",
    "queued",
    "running",
    "cancelled_locally",
    "timed_out",
):
    unresolved_id = f"reopen-guard-{unresolved_status}"
    unresolved_node, unresolved_preview = reopened_node(
        job_id=unresolved_id,
        status=unresolved_status,
        provider_response={
            "transport": "fn_ai_broker",
            "id": unresolved_id,
            "status": unresolved_status,
        },
    )
    assert unresolved_preview["action"] == "refresh_existing"
    assert unresolved_node._generation_recovery_blocks_new_submission() is True
    try:
        unresolved_node._assert_new_submission_is_safe()
    except RuntimeError as exc:
        assert unresolved_id in str(exc)
    else:
        raise AssertionError(
            f"Unresolved {unresolved_status} task allowed a replacement render."
        )


class RecordingBridge:
    def __init__(self) -> None:
        self.refresh_calls: list[tuple[str, float]] = []
        self.create_calls: list[object] = []

    def refresh_job(self, job_id: str, *, timeout: float = 60):
        self.refresh_calls.append((job_id, timeout))
        return {"id": job_id, "status": "running"}

    def generate_seedance(self, payload, *, timeout: float = 60):
        self.create_calls.append((payload, timeout))
        raise AssertionError("Recovery must never call the create endpoint.")


# A saved checkpoint can hydrate before (or outlive) non-serializable output
# replay.  Both the final restore callback and Status Refresh must recover the
# same provisional request without requiring generation_id or Resume Task ID.
checkpoint_only_id = "hmb-checkpoint-only-refresh"
checkpoint_only = target.HMBSeedanceGeneration(
    name="Seedance Checkpoint Only Refresh"
)
checkpoint_only.set_parameter_value(
    target.SEEDANCE_RECOVERY_PARAMETER,
    {
        "schema": target.SEEDANCE_RECOVERY_SCHEMA,
        "version": target.SEEDANCE_RECOVERY_VERSION,
        "revision": 17,
        "stage": "pre_submit",
        "task_id": checkpoint_only_id,
        "task_identity": "client_request",
        "status": "submitting",
        "terminal": False,
        "updated_at_ms": 17,
        "model_id": target.SEEDANCE_2_5_MODEL_ID,
        "output_format": "mp4",
        "return_last_frame": False,
        "output_file": "checkpoint-only.mp4",
    },
    initial_setup=True,
    emit_change=False,
)
checkpoint_only._hmb_post_hydration_state_restore()
assert checkpoint_only.parameter_output_values["generation_id"] == checkpoint_only_id
checkpoint_only_preview = target._seedance_generation_preview_value(
    checkpoint_only._hmb_generation_preview_state
)
assert checkpoint_only_preview["job_id"] == checkpoint_only_id
assert checkpoint_only_preview["action"] == "refresh_existing"

# Reproduce the desktop race: the host replays empty output defaults after the
# first successful restore.  An identical recovery fingerprint must still
# repair the outputs rather than returning early.
checkpoint_only.parameter_output_values.update(
    {
        "generation_id": "",
        "generation_status": "",
        "provider_response": None,
    }
)
checkpoint_only._hmb_post_hydration_state_restore()
assert checkpoint_only.parameter_output_values["generation_id"] == checkpoint_only_id
assert checkpoint_only.parameter_output_values["generation_status"] == (
    "submission_unknown"
)

# Status Refresh is also independently safe during the small window before a
# deferred restore callback: clear the volatile outputs again and prove the
# durable checkpoint alone drives one GET and zero billable creates.
checkpoint_only.parameter_output_values.update(
    {
        "generation_id": "",
        "generation_status": "",
        "provider_response": None,
    }
)
assert (
    checkpoint_only._authoritative_existing_generation_id() == checkpoint_only_id
)

# A valid but stale output from an older render must not outrank the unresolved
# paid request in the durable checkpoint.
checkpoint_only.parameter_output_values.update(
    {
        "generation_id": "stale-output-job",
        "generation_status": "succeeded",
        "provider_response": {
            "transport": "fn_ai_broker",
            "id": "stale-output-job",
            "status": "succeeded",
        },
    }
)
checkpoint_only_bridge = RecordingBridge()
checkpoint_only._runtime_node_is_live = lambda *, require_registered=False: True
checkpoint_only.status_component = SimpleNamespace(
    clear_execution_status=lambda **_kwargs: None
)
with mock.patch.object(
    checkpoint_only,
    "_ensure_broker_connected",
    new=mock.AsyncMock(return_value=checkpoint_only_bridge),
), mock.patch.object(checkpoint_only, "_set_status_results", create=True):
    asyncio.run(checkpoint_only._refresh_async())

assert checkpoint_only_bridge.refresh_calls == [(checkpoint_only_id, 300)]
assert checkpoint_only_bridge.create_calls == []
assert checkpoint_only.parameter_output_values["generation_id"] == checkpoint_only_id


# Refreshing historical completed output may repopulate a missing viewport, but
# it must never downgrade the durable proof that this paid result was already
# downloaded, verified, and atomically published.
local_success_id = "reopen-local-success-refresh-monotonic"
local_success = target.HMBSeedanceGeneration(
    name="Seedance Local Success Refresh Monotonic"
)
local_success.set_parameter_value(
    target.SEEDANCE_RECOVERY_PARAMETER,
    {
        "schema": target.SEEDANCE_RECOVERY_SCHEMA,
        "version": target.SEEDANCE_RECOVERY_VERSION,
        "revision": 18,
        "stage": "local_succeeded",
        "task_id": local_success_id,
        "task_identity": "broker_task",
        "status": "succeeded",
        "terminal": False,
        "updated_at_ms": 18,
        "model_id": target.SEEDANCE_2_5_MODEL_ID,
        "output_format": "mp4",
        "return_last_frame": False,
        "output_file": "local-success.mp4",
    },
    initial_setup=True,
    emit_change=False,
)
local_success.parameter_output_values.update(
    {
        "generation_id": "",
        "generation_status": "",
        "provider_response": None,
    }
)
local_success_bridge = RecordingBridge()
local_success._runtime_node_is_live = lambda *, require_registered=False: True
local_success.status_component = SimpleNamespace(
    clear_execution_status=lambda **_kwargs: None
)
with mock.patch.object(
    local_success,
    "_ensure_broker_connected",
    new=mock.AsyncMock(return_value=local_success_bridge),
), mock.patch.object(local_success, "_set_status_results", create=True):
    asyncio.run(local_success._refresh_async())

local_success_checkpoint = target._seedance_recovery_value(
    local_success.get_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER)
)
assert local_success_bridge.refresh_calls == [(local_success_id, 300)]
assert local_success_bridge.create_calls == []
assert local_success_checkpoint["stage"] == "local_succeeded"
assert local_success_checkpoint["task_id"] == local_success_id
assert local_success._generation_recovery_blocks_new_submission() is False


# Execute the backend operation reached by the restored button.  It performs
# one GET/refresh for the authoritative ID and zero billable creates.
refresh_id = "reopen-safe-refresh-only"
refresh_node, refresh_preview = reopened_node(
    job_id=refresh_id,
    status="running",
    provider_response={
        "transport": "fn_ai_broker",
        "id": refresh_id,
        "status": "running",
    },
)
assert refresh_preview["action"] == "refresh_existing"
bridge = RecordingBridge()
refresh_node._runtime_node_is_live = lambda *, require_registered=False: True
refresh_node.status_component = SimpleNamespace(
    clear_execution_status=lambda **_kwargs: None
)
with mock.patch.object(
    refresh_node,
    "_ensure_broker_connected",
    new=mock.AsyncMock(return_value=bridge),
), mock.patch.object(refresh_node, "_set_status_results", create=True):
    asyncio.run(refresh_node._refresh_async())

assert bridge.refresh_calls == [(refresh_id, 300)]
assert bridge.create_calls == []
assert refresh_node.parameter_output_values["generation_id"] == refresh_id
assert refresh_node.parameter_output_values["generation_status"] == "running"


class ResolvingClientRequestBridge:
    def __init__(self) -> None:
        self.refresh_calls: list[tuple[str, float]] = []

    def refresh_job(self, job_id: str, *, timeout: float = 60):
        self.refresh_calls.append((job_id, timeout))
        return {"id": "job-resolved-from-client-request", "status": "running"}


# A successful same-job lookup promotes the durable pre-submit identity to the
# Broker's authoritative task identity.  No create call is involved.
client_refresh_id = "hmb-reopen-client-request-refresh"
client_refresh = target.HMBSeedanceGeneration(
    name="Seedance Resolve Client Request Identity"
)
client_refresh._runtime_node_is_live = lambda *, require_registered=False: True
client_refresh.status_component = SimpleNamespace(
    clear_execution_status=lambda **_kwargs: None
)
client_refresh.parameter_output_values.update(
    {
        "generation_id": client_refresh_id,
        "generation_status": "submission_unknown",
        "provider_response": {
            "transport": "fn_ai_broker",
            "id": client_refresh_id,
            "status": "submission_unknown",
        },
    }
)
client_refresh._set_generation_recovery_checkpoint(
    stage="submission_unknown",
    task_id=client_refresh_id,
    task_identity="client_request",
    status="submission_unknown",
    params={
        "model_id": target.SEEDANCE_2_0_MODEL_ID,
        "output_format": "mp4",
        "return_last_frame": False,
    },
)
resolving_bridge = ResolvingClientRequestBridge()
client_refresh_saves: list[str] = []


async def record_client_refresh_save(*, required: bool, reason: str) -> bool:
    assert required is False
    client_refresh_saves.append(reason)
    return True


client_refresh._force_save_generation_recovery_checkpoint = (
    record_client_refresh_save
)
with mock.patch.object(
    client_refresh,
    "_ensure_broker_connected",
    new=mock.AsyncMock(return_value=resolving_bridge),
), mock.patch.object(client_refresh, "_set_status_results", create=True):
    asyncio.run(client_refresh._refresh_async())

resolved_checkpoint = target._seedance_recovery_value(
    client_refresh.get_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER)
)
assert resolving_bridge.refresh_calls == [(client_refresh_id, 300)]
assert resolved_checkpoint["task_id"] == "job-resolved-from-client-request"
assert resolved_checkpoint["task_identity"] == "broker_task"
assert resolved_checkpoint["stage"] == "refresh"
assert client_refresh.parameter_output_values["generation_id"] == (
    "job-resolved-from-client-request"
)
assert client_refresh_saves == ["manual_refresh"]


async def verify_five_node_save_coordinator() -> None:
    """Recovery writes are serialized; native workflow saves are never called."""
    import time
    import threading

    nodes = [target.HMBSeedanceGeneration(name=f"Checkpoint Generator {i}") for i in range(5)]
    for i, node in enumerate(nodes):
        node._set_generation_recovery_checkpoint(stage="pre_submit", task_id=f"hmb-five-save-{i}", task_identity="client_request", status="submitting")
    activity = {"active": 0, "maximum": 0}
    guard = threading.Lock()
    original_write = target._write_seedance_recovery_journal

    def record_write(checkpoint):
        with guard:
            activity["active"] += 1
            activity["maximum"] = max(activity["maximum"], activity["active"])
        try:
            time.sleep(0.01)
            original_write(checkpoint)
        finally:
            with guard:
                activity["active"] -= 1

    with tempfile.TemporaryDirectory() as folder, \
         mock.patch.object(target, "_seedance_recovery_journal_path", side_effect=lambda key: Path(folder) / f"{key}.json"), \
         mock.patch.object(target, "_write_seedance_recovery_journal", side_effect=record_write), \
         mock.patch.object(target.GriptapeNodes, "ahandle_request", new=mock.AsyncMock(side_effect=AssertionError("No HMB workflow saves")), create=True) as save:
        assert await asyncio.gather(*(n._force_save_generation_recovery_checkpoint(required=True, reason="pre_submit") for n in nodes)) == [True] * 5
        assert activity["maximum"] == 1
        assert len(list(Path(folder).glob("*.json"))) == 5
        save.assert_not_called()


asyncio.run(verify_five_node_save_coordinator())


class NoPostBridge:
    def __init__(self) -> None:
        self.create_calls = 0

    def generate_seedance(self, _payload, *, timeout: float = 60):
        del timeout
        self.create_calls += 1
        raise AssertionError("POST crossed a failed recovery-save boundary.")


def bind_recovery_fixture_project(node) -> None:
    """Keep recovery/Stop gates reachable without inventing a retained graph."""
    from _hmb_seedance_shot_code_fixture import set_test_shot_code
    set_test_shot_code(node, target)
    selection = {"schema": target.PROJECT_SELECTION_SCHEMA,
                 "project": {"project_id": "superwings12", "project_name": "슈퍼윙즈12"}}
    node._capture_imageasset_project_selection = lambda: deepcopy(selection)
    node._resolve_exact_shot_generation_inputs = lambda params: {
        **params, **selection["project"],
        "_hmb_imageasset_project_selection": deepcopy(selection)}


# The durable pre-submit save is a hard billing boundary. A host save failure
# clears the unsent provisional identity and reaches neither the Broker create
# method nor the submission wrapper, so a corrected retry is not blocked.
pre_submit = target.HMBSeedanceGeneration(name="Seedance Save Boundary")
# These synthetic nodes are not registered in the retained host. Model a
# manual prompt source so the real Agent connection guard does not mask the
# checkpoint/Stop boundary this fixture is intended to exercise.
pre_submit._manual_agent_prompt_source = lambda: None
pre_submit_bridge = NoPostBridge()
pre_submit._runtime_node_is_live = lambda *, require_registered=False: True
pre_submit._output_file = SimpleNamespace(build_file=lambda: object())
pre_submit._get_parameters = lambda: {
    "resume_generation_id": "",
    "model_id": target.SEEDANCE_2_5_MODEL_ID,
    target.TASK_PARAMETER: target.TASK_TEXT_ONLY,
    "output_format": "mp4",
    "return_last_frame": False,
    "reference_images": [],
    "generation_timeout_seconds": 600,
    "poll_interval_seconds": 5,
}
bind_recovery_fixture_project(pre_submit)
pre_submit._validate_parameters = lambda _params: None
pre_submit._preflight_output_destination = lambda *_args: None
pre_submit._ensure_broker_connected = mock.AsyncMock(
    return_value=pre_submit_bridge
)
pre_submit._prepare_video_references_for_run = lambda params: dict(params)
pre_submit._build_broker_payload = lambda _params: {}
submission_wrapper_calls: list[str] = []


async def forbidden_submission_wrapper(*_args, **_kwargs):
    submission_wrapper_calls.append("post")
    raise AssertionError("Submission wrapper crossed a failed save boundary.")


pre_submit._await_submission_result = forbidden_submission_wrapper


async def fail_required_checkpoint(*, required: bool, reason: str) -> bool:
    assert required is True
    assert reason == "pre_submit"
    raise RuntimeError("synthetic workflow save failure")


pre_submit._force_save_generation_recovery_checkpoint = fail_required_checkpoint
with mock.patch.object(
    target,
    "_resolve_mp4_decode_verifier",
    return_value=SimpleNamespace(executable="test-verifier", backend="test"),
):
    try:
        asyncio.run(pre_submit._process_generation_impl())
    except RuntimeError as exc:
        assert "synthetic workflow save failure" in str(exc)
    else:
        raise AssertionError("Failed pre-submit workflow save did not stop execution.")

assert submission_wrapper_calls == []
assert pre_submit_bridge.create_calls == 0
pre_submit_checkpoint = target._seedance_recovery_value(
    pre_submit.get_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER)
)
assert pre_submit_checkpoint["task_id"] == ""
assert pre_submit_checkpoint["status"] == ""
assert pre_submit.parameter_output_values["generation_id"] == ""
assert pre_submit.parameter_output_values["generation_status"] == "failed"


# Once a task identity exists, later UI edits must not redirect its recovered
# result. The accepted-stage checkpoint preserves the original filename and
# the refresh path rebuilds a destination from that saved contract.
destination_node = target.HMBSeedanceGeneration(
    name="Seedance Recovery Output Contract"
)
destination_node.set_parameter_value("output_file", "submitted-target.mov")
destination_node._set_generation_recovery_checkpoint(
    stage="pre_submit",
    task_id="hmb-output-contract",
    task_identity="client_request",
    status="submitting",
    params={
        "model_id": target.SEEDANCE_2_5_MODEL_ID,
        "output_format": "mov",
        "return_last_frame": False,
    },
)
destination_node.set_parameter_value("output_file", "later-ui-edit.mov")
preserved_destination_checkpoint = destination_node._set_generation_recovery_checkpoint(
    stage="accepted",
    task_id="broker-output-contract",
    task_identity="broker_task",
    status="running",
    params={
        "model_id": target.SEEDANCE_2_5_MODEL_ID,
        "output_format": "mov",
        "return_last_frame": False,
    },
)
assert preserved_destination_checkpoint["output_file"] == "submitted-target.mov"
recovery_destination = object()
with mock.patch.object(
    target.ProjectFileDestination,
    "from_situation",
    return_value=recovery_destination,
) as destination_builder:
    assert (
        destination_node._build_recovery_output_destination(
            preserved_destination_checkpoint
        )
        is recovery_destination
    )
destination_builder.assert_called_once_with(
    "submitted-target.mov",
    target.ProjectFileParameter.DEFAULT_SITUATION,
    node_name=destination_node.name,
)

# A later new submission never inherits the prior task's destination. If the
# visible value is empty, capture ProjectFileParameter's current default.
new_destination_node = target.HMBSeedanceGeneration(
    name="Seedance New Output Contract"
)
new_destination_node.set_parameter_value("output_file", "previous-task.mov")
new_destination_node._set_generation_recovery_checkpoint(
    stage="terminal",
    task_id="broker-previous-output-contract",
    task_identity="broker_task",
    status="failed",
    params={
        "model_id": target.SEEDANCE_2_5_MODEL_ID,
        "output_format": "mov",
        "return_last_frame": False,
    },
    terminal=True,
)
new_destination_node.set_parameter_value("output_file", "")
new_destination_checkpoint = new_destination_node._set_generation_recovery_checkpoint(
    stage="pre_submit",
    task_id="hmb-new-output-contract",
    task_identity="client_request",
    status="submitting",
    params={
        "model_id": target.SEEDANCE_2_0_MODEL_ID,
        "output_format": "mp4",
        "return_last_frame": False,
    },
)
assert new_destination_checkpoint["output_file"] == (
    f"volcengine_seedance_video.{target.NEW_NODE_OUTPUT_FORMAT}"
)
assert new_destination_checkpoint["output_file"] != "previous-task.mov"


class MissingTaskBridge:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        self.refresh_calls: list[tuple[str, float]] = []
        self.generate_seedance = mock.Mock(side_effect=AssertionError("Recovery submitted a new render"))

    def refresh_job(self, job_id: str, *, timeout: float = 60):
        self.refresh_calls.append((job_id, timeout))
        raise target._BrokerError(
            "synthetic Broker lookup failure",
            status_code=self.status_code,
        )


async def verify_missing_client_request_is_not_proof_of_rejection() -> None:
    cases = (
        (404, "client_request"),
        (410, "client_request"),
        (404, "broker_task"),
        (503, "client_request"),
    )
    for status_code, identity in cases:
        task_id = f"hmb-lookup-{status_code}-{identity}"
        node = target.HMBSeedanceGeneration(
            name=f"Seedance Lookup {status_code} {identity}"
        )
        node._runtime_node_is_live = lambda *, require_registered=False: True
        node.status_component = SimpleNamespace(
            clear_execution_status=lambda **_kwargs: None
        )
        node.parameter_output_values.update(
            {
                "generation_id": task_id,
                "generation_status": "running",
                "provider_response": {
                    "transport": "fn_ai_broker",
                    "id": task_id,
                    "status": "running",
                },
            }
        )
        node._set_generation_recovery_checkpoint(
            stage="accepted" if identity == "broker_task" else "pre_submit",
            task_id=task_id,
            task_identity=identity,
            status="running" if identity == "broker_task" else "submitting",
            params={
                "model_id": target.SEEDANCE_2_0_MODEL_ID,
                "output_format": "mp4",
                "return_last_frame": False,
            },
        )
        bridge = MissingTaskBridge(status_code)
        saves: list[str] = []

        async def record_save(*, required: bool, reason: str) -> bool:
            assert required is False
            saves.append(reason)
            return True

        node._force_save_generation_recovery_checkpoint = record_save
        with mock.patch.object(
            node,
            "_ensure_broker_connected",
            new=mock.AsyncMock(return_value=bridge),
        ), mock.patch.object(node, "_set_status_results", create=True):
            await node._refresh_async()

        checkpoint = target._seedance_recovery_value(
            node.get_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER)
        )
        expected_lookups = [(task_id, 300)]
        if status_code == 503:
            # A transient unavailable reply permits one short lookup of the same task ID.
            expected_lookups.append((task_id, 6))
        assert bridge.refresh_calls == expected_lookups
        bridge.generate_seedance.assert_not_called()
        assert checkpoint["task_id"] == task_id
        assert node.parameter_output_values["generation_id"] == task_id
        assert node._generation_recovery_blocks_new_submission() is True
        assert saves == []


asyncio.run(verify_missing_client_request_is_not_proof_of_rejection())


async def verify_retired_model_terminal_checkpoints_are_lookup_only() -> None:
    models = (target.SEEDANCE_2_0_MODEL_ID, target.SEEDANCE_2_0_FAST_MODEL_ID)
    variants = ((True, False), (False, False), (False, True))
    cases = [(model, saved, hydrate_first) for model in models for saved, hydrate_first in variants]
    for index, (old_model, has_checkpoint_model, hydrate_first) in enumerate(cases):
        task_id = f"job-retired-terminal-{index}"
        node = target.HMBSeedanceGeneration(name=f"Restored Retired Model {index}")
        if hydrate_first:
            node.set_parameter_value("model_id", old_model, initial_setup=True)
        node.set_parameter_value(
            target.SEEDANCE_RECOVERY_PARAMETER,
            {
                "schema": target.SEEDANCE_RECOVERY_SCHEMA,
                "version": target.SEEDANCE_RECOVERY_VERSION,
                "revision": 18,
                "stage": "terminal",
                "task_id": task_id,
                "task_identity": "broker_task",
                "status": "failed",
                "terminal": True,
                "updated_at_ms": 18,
                **({"model_id": old_model} if has_checkpoint_model else {}),
                "output_format": "mp4",
                "return_last_frame": False,
                "output_file": f"retired-{index}.mp4",
            },
            initial_setup=True,
            emit_change=False,
        )
        if not hydrate_first:
            node.set_parameter_value("model_id", old_model, initial_setup=True)
        if hydrate_first:
            with (mock.patch.object(node, "_restore_generation_recovery_preview"),
                  mock.patch.object(node, "_hmb_refresh_prompt_sound_audio")):
                node._hmb_post_hydration_state_restore()
            assert node.get_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER)["model_id"] == old_model
        node._runtime_node_is_live = lambda *, require_registered=False: True
        bridge = RecordingBridge()
        bridge.refresh_job = mock.Mock(return_value={"id": task_id, "status": "failed", "terminal": True})
        with (
            mock.patch.object(node, "_ensure_broker_connected", new=mock.AsyncMock(return_value=bridge)),
            mock.patch.object(node, "_set_status_results", create=True),
            mock.patch.object(node, "_await_local_render_preflight", new_callable=mock.AsyncMock) as preflight,
        ):
            await node._refresh_async()
            bridge.refresh_job.assert_called_once_with(task_id, timeout=300)
            await node._aprocess_impl()
            preflight.assert_not_awaited()
        assert bridge.refresh_job.call_args_list == [mock.call(task_id, timeout=300)] * 2
        assert bridge.create_calls == []
        checkpoint = node._generation_recovery_state()
        assert (checkpoint["task_id"], checkpoint["model_id"], checkpoint["status"]) == (task_id, old_model, "failed")
        assert checkpoint["output_file"] == f"retired-{index}.mp4"
        assert node.parameter_output_values["generation_id"] == task_id
        reopened = target.HMBSeedanceGeneration(name=f"Reopened Retired Model {index}")
        reopened.set_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER, deepcopy(checkpoint),
                                     initial_setup=True, emit_change=False)
        assert reopened._retired_model_recovery_only(reopened._generation_recovery_state())


asyncio.run(verify_retired_model_terminal_checkpoints_are_lookup_only())


async def verify_submission_liveness_gates() -> None:
    # The last gate is inside the paced worker, immediately before the create
    # callback. Deletion while waiting for the cadence slot wins without POST.
    paced_node = target.HMBSeedanceGeneration(name="Seedance Cadence Gate")
    create_calls: list[str] = []

    def delete_during_cadence() -> None:
        paced_node._hmb_node_deleted = True

    def forbidden_create() -> None:
        create_calls.append("post")

    with mock.patch.object(
        target,
        "_broker_wait_for_submission_slot",
        side_effect=delete_during_cadence,
    ):
        try:
            await paced_node._await_submission_result(forbidden_create)
        except target._SubmissionCancelledBeforeStart:
            pass
        else:
            raise AssertionError("Deleted node crossed the final submission gate.")
    assert create_calls == []

    # The engine-loop gate is repeated after the required save because five
    # generators can wait there. A deletion during that await also wins.
    saved_node = target.HMBSeedanceGeneration(name="Seedance Post Save Gate")
    saved_node._manual_agent_prompt_source = lambda: None
    saved_node._runtime_node_is_live = (
        lambda *, require_registered=False: not saved_node._hmb_node_deleted
    )
    saved_node._output_file = SimpleNamespace(build_file=lambda: object())
    saved_node._get_parameters = lambda: {
        "resume_generation_id": "",
        "model_id": target.SEEDANCE_2_5_MODEL_ID,
        target.TASK_PARAMETER: target.TASK_TEXT_ONLY,
        "output_format": "mp4",
        "return_last_frame": False,
        "reference_images": [],
        "generation_timeout_seconds": 600,
        "poll_interval_seconds": 5,
    }
    bind_recovery_fixture_project(saved_node)
    saved_node._validate_parameters = lambda _params: None
    saved_node._preflight_output_destination = lambda *_args: None
    saved_node._ensure_broker_connected = mock.AsyncMock(
        return_value=NoPostBridge()
    )
    saved_node._prepare_video_references_for_run = lambda params: dict(params)
    saved_node._build_broker_payload = lambda _params: {}
    submission_calls: list[str] = []

    async def delete_after_save(*, required: bool, reason: str) -> bool:
        assert required is True
        assert reason == "pre_submit"
        saved_node._hmb_node_deleted = True
        return True

    async def forbidden_after_save(*_args, **_kwargs):
        submission_calls.append("post")
        raise AssertionError("Deleted node crossed the post-save gate.")

    saved_node._force_save_generation_recovery_checkpoint = delete_after_save
    saved_node._await_submission_result = forbidden_after_save
    with mock.patch.object(
        target,
        "_resolve_mp4_decode_verifier",
        return_value=SimpleNamespace(executable="test-verifier", backend="test"),
    ):
        try:
            await saved_node._process_generation_impl()
        except asyncio.CancelledError:
            pass
        else:
            raise AssertionError("Post-save deletion did not cancel submission.")
    assert submission_calls == []

    # Stop keeps the node registered but must still win after the required
    # pre-submit save. Its provisional ID, status, and checkpoint are cleared
    # and persisted before cancellation reaches the outer execution handler.
    class StopGateNode(target.HMBSeedanceGeneration):
        def __init__(self, **kwargs) -> None:
            self._test_cancellation_requested = False
            super().__init__(**kwargs)

        @property
        def is_cancellation_requested(self) -> bool:
            return self._test_cancellation_requested

    stopped_node = StopGateNode(name="Seedance Post Save Stop Gate")
    stopped_node._manual_agent_prompt_source = lambda: None
    stopped_node._runtime_node_is_live = lambda *, require_registered=False: True
    stopped_node._output_file = SimpleNamespace(build_file=lambda: object())
    stopped_node._get_parameters = lambda: {
        "resume_generation_id": "",
        "model_id": target.SEEDANCE_2_5_MODEL_ID,
        target.TASK_PARAMETER: target.TASK_TEXT_ONLY,
        "output_format": "mp4",
        "return_last_frame": False,
        "reference_images": [],
        "generation_timeout_seconds": 600,
        "poll_interval_seconds": 5,
    }
    bind_recovery_fixture_project(stopped_node)
    stopped_node._validate_parameters = lambda _params: None
    stopped_node._preflight_output_destination = lambda *_args: None
    stopped_node._ensure_broker_connected = mock.AsyncMock(return_value=NoPostBridge())
    stopped_node._prepare_video_references_for_run = lambda params: dict(params)
    stopped_node._build_broker_payload = lambda _params: {}
    stop_save_reasons: list[str] = []
    stop_submission_calls: list[str] = []

    async def stop_after_required_save(*, required: bool, reason: str) -> bool:
        stop_save_reasons.append(reason)
        if required:
            assert reason == "pre_submit"
            stopped_node._test_cancellation_requested = True
        else:
            assert reason == "cancelled_after_pre_submit_save"
            checkpoint = target._seedance_recovery_value(
                stopped_node.get_parameter_value(target.SEEDANCE_RECOVERY_PARAMETER)
            )
            assert checkpoint["task_id"] == ""
            assert stopped_node.parameter_output_values["generation_id"] == ""
            assert stopped_node.parameter_output_values["generation_status"] == ""
        return True

    async def forbidden_after_stop(*_args, **_kwargs):
        stop_submission_calls.append("post")
        raise AssertionError("Stopped node crossed the post-save gate.")

    stopped_node._force_save_generation_recovery_checkpoint = stop_after_required_save
    stopped_node._await_submission_result = forbidden_after_stop
    with mock.patch.object(
        target,
        "_resolve_mp4_decode_verifier",
        return_value=SimpleNamespace(executable="test-verifier", backend="test"),
    ):
        try:
            await stopped_node._process_generation_impl()
        except asyncio.CancelledError:
            pass
        else:
            raise AssertionError("Post-save Stop did not cancel submission.")
    assert stop_submission_calls == []
    assert stop_save_reasons == [
        "pre_submit",
        "cancelled_after_pre_submit_save",
    ]


asyncio.run(verify_submission_liveness_gates())


print(
    "HMB Seedance crash/reopen recovery regression: PASS "
    "(persisted same-job action, submitting checkpoint, no-ID fail-closed, "
    "checkpoint-only refresh, stale-output priority, late-output repair, "
    "monotonic local success, missing-media recovery, "
    "terminal and retired-model no-restart, refresh-only backend path, "
    "five-node serialized save coordinator, pre-submit save billing boundary, "
    "missing client lookup retention, original output target, submission gates)"
)
