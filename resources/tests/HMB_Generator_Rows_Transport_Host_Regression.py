"""One native Generator, one Agent and five shots through offline model and Broker substitutes.

Use an isolated SDK workflow. Keep real source/project validation, exact-shot
Prompt reads, managed Agent tickets, the Standard Agent processor, render
preflight, submission, polling and completion logic. Model responses, account
state, policy availability and media publishing are fixtures. Recovery journals
are written through the normal path under a disposable SDK profile.
No Desktop instance or user workflow is opened.
"""
from __future__ import annotations

import asyncio
from contextlib import ExitStack
from copy import deepcopy
import importlib
import inspect
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve()
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
import HMB_Library_Lifecycle_Order_Host_Regression as fixture
import HMB_Seedance_Execution_Mode_Host_Regression as host
from hmb_host_workflow import run_in_fixture_workflow

FLOW = "OfflineManagedRows"
SERVER = "https://offline-broker.invalid"
MP4 = (b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"
       b"\x00\x00\x00\x10moov\x00\x00\x00\x08mvhd\x00\x00\x00\x10mdat12345678")


def offline_model(agents, stack):
    """Capture literal input at Standard's native runner, with no provider driver."""
    from _hmb_native_agent.llm import runner
    from pydantic_ai.models.test import TestModel

    base = agents._BaseAgent
    native = inspect.getmodule(base)
    process, run = base._process, native.run_agent
    local = threading.local()
    calls = []

    def process_row(worker, *args, **kwargs):
        local.uid = worker._hmb_shot_subscription["shot_uuid"]
        try:
            return process(worker, *args, **kwargs)
        finally:
            del local.uid

    def capture(agent, prompt, **kwargs):
        assert f"Shot {local.uid} {{literal}} OFF 0" in prompt
        calls.append(local.uid)
        return run(agent, prompt, **kwargs)

    def model(_config):
        return TestModel(custom_output_text="Exact generated " + local.uid, call_tools=[])

    stack.enter_context(patch.object(base, "_process", process_row))
    stack.enter_context(patch.object(runner, "build_model", model))
    stack.enter_context(patch.object(native, "run_agent", capture))
    stack.enter_context(patch.object(native, "resolve_cloud_api_key", return_value="offline-test-only"))
    stack.enter_context(patch.object(native, "require_model_invocation_sync", return_value=None))
    stack.enter_context(patch.object(agents.HMBAgentLibrary, "_hmb_web_rerender_policy_status",
                                     return_value=dict(ready=True, reason="project_policy_pending")))
    return calls


async def exercise(engine, out, stack):
    from PIL import Image
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    import _hmb_generator_rows as rows
    import _hmb_library_bootstrap as bootstrap
    import _hmb_shot_routing as routing
    from _hmb_video_tools import local_video_recovery_root

    assert local_video_recovery_root().resolve().is_relative_to(out)

    modules = {name: importlib.import_module(name) for name in fixture.KINDS}
    images, _, prompts, agents, _, gen = modules.values()
    lutm = importlib.import_module("HMBColorLUTLibrary")
    _, schema = fixture.register(engine, {**modules, "HMBColorLUTLibrary": lutm})
    for name in ("_schedule_manual_projects", "_schedule_episodes", "_schedule_upload_probe"):
        stack.enter_context(patch.object(lutm.HMBColorLUTLibrary, name, return_value=None))

    def probe(path):
        assert Path(path).is_relative_to(out) and Path(path).is_file()
        return dict(path=str(path), width=96, height=64, duration=1, frame_rate=24,
                    video_codec="h264", pixel_format="yuv420p", audio_codec="")

    stack.enter_context(patch.object(lutm, "probe_source", probe))
    stack.enter_context(patch.object(lutm, "_media_url", lambda path: Path(path).as_uri()))
    stack.enter_context(patch.object(lutm, "_usage_bridge", return_value=None))
    cls = gen.HMBSeedanceGeneration
    native_calls = offline_model(agents, stack)
    stack.enter_context(patch.object(gen._HMBAIBrokerBridge, "_request_json", host.deny))
    stack.enter_context(patch.object(bootstrap._Registration, "start_web_worker", return_value=None))
    stack.enter_context(patch.object(images.HMBImageAssetLibrary, "_schedule_catalog_scan", return_value=None))
    state = fixture.create_project(images, out / "assets")
    root = Path(state["catalog_root"])
    stack.enter_context(patch.object(images, "PRODUCTION_PROJECTS_ROOT", str(root)))
    for index in range(1, 11):
        path = next(root.rglob(f"asset-{index}.png"))
        Image.new("RGB", (512, 512), (index * 20, 80, 160)).save(path)
    for shot in state["shot_routing"]["shots"]:
        shot["name"] = f"e202s{shot['number'] + 74:03d}c001__"

    send = host.send
    engine.event_manager.initialize_queue()
    send(engine, EnsureWorkflowAndFlowRequest(flow_name=FLOW))
    nodes = []
    for kind in fixture.KINDS:
        created = send(engine, CreateNodeRequest(node_type=kind, specific_library_name=schema.name,
            node_name="Offline " + kind, create_error_proxy_on_failure=False))
        node = engine.node_manager.get_node_by_name(created.node_name)
        if not nodes:
            node._hmb_initial_catalog_scan_pending = False
            node._resolution_cache_for_state(deepcopy(state))
            node._cache_shot_routing_snapshot(deepcopy(state), force=True)
            node._publish_state(deepcopy(state))
        nodes.append(node)
    source, _, prompt, manager, _, node = nodes
    stack.enter_context(patch.object(manager._model_access, "raise_if_selection_denied", return_value=None))
    catalog = source._hmb_shot_routing_catalog()
    shots = source._hmb_shot_routing_snapshot()["shots"]
    assert routing.reconcile_shot_routing(source, _allow_unready_cleanup=True)["ok"]
    await fixture.settle(lambda: node._manual_agent_prompt_source() is manager and manager._hmb_shot_manager_enabled())
    targets = [rows.identity(catalog, shot) for shot in shots]
    luts = {}
    for n in (1, 4):
        created = send(engine, CreateNodeRequest(node_type="HMBColorLUTLibrary", specific_library_name=schema.name,
            node_name=f"Offline LUT {n}", create_error_proxy_on_failure=False))
        lut = engine.node_manager.get_node_by_name(created.node_name)
        lut._hmb_reconcile_shot_routing(catalog)
        lut._switch({"channel_uuid": fixture.CHANNEL, **{k: shots[n-1][k] for k in ("shot_uuid", "number", "name")}})
        luts[n] = lut

    async def check_luts(expected):
        def idle():
            return all(not (worker and worker.is_alive()) for lut in luts.values()
                       for worker in (lut._source_worker, getattr(lut, "_cut_worker", None)))
        await fixture.settle(idle, seconds=5.0)
        for n, lut in luts.items():
            receipt = lut.get_parameter_value(lutm.SOURCE) or {}
            state = lut._hmb_color_lut_state
            if n in expected:
                assert receipt["generation_id"] == state["source"]["generation_id"] == f"offline-row-{n}"
                assert receipt["shot_uuid"] == targets[n-1]["shot_uuid"]
                assert {Path(row["path"]).name for row in state["gallery"]} == {f"clip-{i}.mov" for i in expected}
                assert [clip["id"] for clip in state["timeline"]] == [state["cut_primary"]]
            else:
                assert not receipt and not state["source"]
            assert [(Path(p).name, s["number"]) for p, s, *_ in lut._cut_candidates()] == [
                (f"clip-{i}.mov", i) for i in sorted(expected)]
            assert routing._lut_generator_for_shot(node, str(uuid4()), targets[n-1]["shot_uuid"]) == (None, {})

    numbers = {shot["shot_uuid"]: shot["number"] for shot in shots}
    assert sorted(numbers.values()) == list(range(1, 6))
    prompt_state = prompt._current_state()
    for shot in shots:
        prompt_state = prompts._select_prompt_shot_document(prompt_state, dict(shot, channel_uuid=fixture.CHANNEL))
        prompt_state = fixture.prompt_rows_from_state(prompt, prompt_state)[0]
        prompt_state["text"]["PRESERVED_TEXT"] = f"Shot {shot['shot_uuid']} {{literal}} OFF 0"
        prompt_state = prompts._store_prompt_shot_document(prompt_state)
    send(engine, SetParameterValueRequest(node_name=prompt.name, parameter_name=prompts.WIDGET_PARAMETER_NAME,
        value=prompts._json_dumps(prompt_state), initial_setup=True))
    prompt._sync_prompt_output_now()

    def select(target, action="open"):
        # Re-selecting the open row keeps the last acknowledgement intact.
        same_row = action in ("open", "close") and rows.active(node) == rows.key(target)
        previous = deepcopy(node.get_parameter_value(rows.HEADER)["shot_manager"])
        fields = node._hmb_seedance_mode_widget_fields()
        command = dict(schema=rows.ACTION, action=action, version=1, request_id=uuid4().hex,
            channel_uuid=target["channel_uuid"], shot_uuid=target["shot_uuid"],
            catalog_generation=catalog["generation"], expected_revision=fields["execution_mode_revision"],
            expected_instance=fields["execution_mode_instance"])
        send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=rows.HEADER,
                                              value=command, initial_setup=False))
        ack = node.get_parameter_value(rows.HEADER)["shot_manager"]
        if same_row:
            assert ack == previous and ack["expanded"] and not ack["error"], ack
        else:
            assert ack["request_id"] == command["request_id"] and not ack["error"], ack
        if action == "open":
            assert rows.active(node) == rows.key(target)

    for target in targets:
        select(target)
        n = target["shot_number"]
        for field, value in dict(model_id=gen.MODEL_NAME_SEEDANCE_2_5, task=gen.TASK_REFERENCE_TO_VIDEO,
                mode="Normal", resolution="1080p", duration=3+n, generate_audio=n % 2 == 0,
                local_video_upload_service=gen.LOCAL_VIDEO_UPLOAD_GRIPTAPE,
                output_format="mp4", output_file=str(out / f"clip-{n}.mov")).items():
            node.set_parameter_value(field, value)
    select(targets[0])
    calls, attempts, payloads, polls, saved = [], [], {}, {}, {}
    pending = {n: asyncio.Event() for n in numbers.values()}

    def check_settings(document, n):
        context = document["generation_context"]
        assert [r["generator"] for r in context["sources"]] == [node.name]
        assert context["common"]["duration_seconds"] == 3+n
        assert context["common"]["generate_audio"] == (n % 2 == 0)
        assert context["common"]["resolution"] == "1080p"

    # Read a closed row even when there is no running worker. No native
    # widget selection or durable draft/recovery state may be authored.
    before = deepcopy(rows.state(node))
    for target in targets:
        doc = prompt._hmb_prompt_shot_document(channel_uuid=fixture.CHANNEL, shot_uuid=target["shot_uuid"])
        check_settings(doc, target["shot_number"])
    assert rows.active(node) == rows.key(targets[0]) and rows.state(node) == before

    execute = agents._HMBAgentShotExecution._hmb_aprocess_locked

    async def gated_agent(worker):
        uid = worker._hmb_shot_subscription["shot_uuid"]
        n = numbers[uid]
        check_settings(worker._hmb_shot_source.document, n)
        assert f"Shot {uid} {{literal}} OFF 0" in worker._hmb_shot_source.machine
        assert f"@image1 = Native asset {n*2} " in worker.parameter_values["prompt"]
        calls.append(n)
        await pending[n].wait()
        await execute(worker)

    references = {}

    class MemoryStorage:
        def upload_file(self, *, path, file_content, **kwargs):
            url = f"https://offline-cdn.invalid/{path.as_posix()}"
            references[url] = bytes(file_content)
            return url

        def delete_file(self, *args, **kwargs):
            pass

    class OfflineBroker(gen._HMBAIBrokerBridge):
        def __init__(self, n):
            super().__init__(opener=SimpleNamespace(), server_url=SERVER)
            self.n = n

        def account_snapshot(self, *, connect):
            return gen._BrokerAccountSnapshot(state="connected", connected=True, account="offline")

        def queue_admission(self, **kwargs):
            return None

        def require_seedance_features(self, **kwargs):
            return "mp4"

        def _request_json(self, method, path, *, payload, submission=False, idempotency_key=None, **kwargs):
            n = self.n
            task = f"offline-row-{n}"
            if method == "GET" and path == gen.BROKER_SEEDANCE_CAPABILITIES_PATH:
                return {}
            assert method == "POST"
            if path == "/api/v1/generate/video":
                attempts.append(n)
                assert submission and idempotency_key and idempotency_key == payload["client_request_id"]
                assert n not in payloads
                payloads[n] = deepcopy(payload)
                if n == 4:
                    raise gen._BrokerError("Mock disconnect after submission", status_code=502,
                                           submission_outcome_unknown=True)
                return {"job_id": task, "status": "running"}
            polls.setdefault(n, []).append(path)
            refresh_id = payloads[n]["client_request_id"] if n == 4 else task
            assert path == f"/api/v1/jobs/{refresh_id}/refresh"
            return {"job_id": task, "status": "succeeded",
                    "content": {"video_url": f"{SERVER}/api/assets/" + str(n) * 43}}

        def download_trusted_result(self, url, **kwargs):
            assert url == f"{SERVER}/api/assets/" + str(self.n) * 43
            return MP4

    async def publish(cls, destination, content, *args, delivery_receipt, **kwargs):
        assert content == MP4
        path = Path(destination.resolve()).resolve()
        assert path.is_relative_to(out) and not path.exists(), path
        path.write_bytes(content)
        saved[path.name] = path
        delivery_receipt.update(path=str(path), sha256=cls._video_media_sha256(path))
        return SimpleNamespace(location=str(path), name=path.name)

    stack.enter_context(patch.object(agents._HMBAgentShotExecution, "_hmb_aprocess_locked", gated_agent))
    stack.enter_context(patch.object(gen._broker_config, "load_broker_base_url", return_value=SERVER))
    stack.enter_context(patch.object(cls, "_create_gt_cloud_storage_driver", return_value=MemoryStorage()))
    stack.enter_context(patch.object(cls, "_create_broker_bridge",
                                     lambda self, **kw: OfflineBroker(self._shot_identity()["shot_number"])))
    stack.enter_context(patch.object(cls, "_schedule_review_sync", return_value=False))
    stack.enter_context(patch.object(cls, "_atomic_publish_completed_video", classmethod(publish)))
    stack.enter_context(patch.object(cls, "_sleep", lambda self, seconds: asyncio.sleep(0)))
    stack.enter_context(patch.object(gen, "_resolve_mp4_decode_verifier",
                                     return_value=SimpleNamespace(executable="offline", backend="offline")))
    for name in ("bind_task_origin", "bind_task_project"):
        stack.enter_context(patch.object(gen._review, name))

    for target in targets:
        select(target, "run")
    pages = {i: node._hmb_row_runs[rows.key(t)] for i, t in enumerate(targets, 1)}
    tasks = {i: page._hmb_row_task for i, page in pages.items()}
    try:
        for _ in range(400):
            if len(calls) == 5 or any(t.done() for t in tasks.values()):
                break
            await asyncio.sleep(.02)
        assert sorted(calls) == [1, 2, 3, 4, 5], (calls, [p._hmb_run_status for p in pages.values()])
        select(targets[0], "run")
        assert len(node._hmb_row_runs) == 5
        select(targets[2])
        tasks[4].cancel()
        await asyncio.gather(tasks[4], return_exceptions=True)
        assert len(node._hmb_row_runs) == 4 and not payloads
        for n in (5, 1, 3, 2):
            pending[n].set()
        await asyncio.wait_for(asyncio.gather(*(t for n, t in tasks.items() if n != 4)), 60)
        assert not node._hmb_row_runs
        expected = {1, 2, 3, 5}
        await check_luts(expected)
        assert payloads.keys() == expected, (payloads.keys(), [p._hmb_run_status for p in pages.values()])
        assert sorted(numbers[uid] for uid in native_calls) == sorted(expected)
        assert not manager._hmb_shot_request_records
        assert manager._hmb_generator_binding_tokens.keys() == {id(node)}
        assert manager._hmb_generator_binding_tokens[id(node)][0] is node
        assert len(manager._hmb_completed_stage_revisions) == len(manager._hmb_stage_receivers) == 4
        assert len({v["client_request_id"] for v in payloads.values()}) == 4
        assert polls == {n: [f"/api/v1/jobs/offline-row-{n}/refresh"] for n in expected}
        history_ids, journal_ids = set(), set()
        for n, payload in payloads.items():
            uid = targets[n-1]["shot_uuid"]
            assert payload["prompt"] == "Exact generated " + uid
            assert payload["duration_seconds"] == 3 + n
            assert payload["generate_audio"] == (n % 2 == 0)
            assert len(payload["image_urls"]) == 2
            for ref, index in zip(payload["image_urls"], [n*2, n*2-1]):
                data = references[ref.split("#")[0]]
                with Image.open(BytesIO(data)) as image:
                    assert abs(image.convert("RGB").getpixel((0, 0))[0] - index*20) <= 2
            page = pages[n]
            assert page._hmb_run_status["status"] == "succeeded", page._hmb_run_status
            assert page.parameter_output_values["generation_id"] == f"offline-row-{n}"
            assert f"clip-{n}.mov" in saved, saved.keys()
            select(targets[n-1])
            assert node.parameter_output_values["generation_id"] == f"offline-row-{n}"
            assert node.parameter_output_values["HMB_GENERATED_VIDEO_SOURCE"]["shot_uuid"] == uid
            assert node._generation_recovery_state()["task_id"] == f"offline-row-{n}"
            journal_id = node._generation_recovery_state()["journal_id"]
            journal = json.loads(gen._seedance_recovery_journal_path(journal_id).read_text("utf-8"))
            assert journal["task_id"] == f"offline-row-{n}" and journal["status"] == "succeeded"
            assert journal["generation_origin"]["shot_uuid"] == uid
            journal_ids.add(journal_id)
            history_ids.update(node.get_parameter_value(rows.HISTORY)["ids"])
            assert node.get_parameter_value("duration") == 3+n
        assert len(history_ids) == len(journal_ids) == 4
        await check_luts(expected)

        async def rerun(n):
            target = targets[n-1]
            select(target, "run")
            page = node._hmb_row_runs[rows.key(target)]
            await asyncio.wait_for(page._hmb_row_task, 20)
            assert not node._hmb_row_runs
            return page

        # Neither switching rows nor another Shot's Agent output changes the
        # completed input. Exercise both closed rows and the currently open row.
        select(targets[4])
        for n in sorted(expected):
            repeated = await rerun(n)
            assert repeated._hmb_run_status["status"] == "completed", (n, repeated._hmb_run_status)
        assert sorted(attempts) == sorted(expected) and len(calls) == 5

        # Retry the cancelled row without opening it. Lose its acknowledgement
        # after create, then Run must query that request instead of resubmitting.
        pending[4].set()
        interrupted = await rerun(4)
        checkpoint = interrupted._generation_recovery_state()
        assert checkpoint["status"] == "submission_unknown", interrupted._hmb_run_status
        request_id = payloads[4]["client_request_id"]
        assert checkpoint["task_id"] == request_id and checkpoint["task_identity"] == "client_request"
        assert 4 not in polls and "clip-4.mov" not in saved
        assert len(calls) == 6 and calls[-1] == 4
        assert rows.active(node) == rows.key(targets[4])
        await check_luts(expected)
        recovered = await rerun(4)
        assert recovered._hmb_run_status["status"] == "succeeded", recovered._hmb_run_status
        assert recovered.parameter_output_values["generation_id"] == "offline-row-4"
        assert recovered.parameter_output_values["HMB_GENERATED_VIDEO_SOURCE"]["shot_uuid"] == targets[3]["shot_uuid"]
        assert recovered._generation_recovery_state()["journal_id"] == checkpoint["journal_id"]
        assert node.parameter_output_values["generation_id"] == "offline-row-5"
        await check_luts({1, 2, 3, 4, 5})
        assert (await rerun(4))._hmb_run_status["status"] == "completed"
        assert polls[4] == [f"/api/v1/jobs/{request_id}/refresh"]
        assert sorted(attempts) == [1, 2, 3, 4, 5] and len(saved) == 5
        assert len(calls) == 6 and len(native_calls) == 5
        assert len({v["client_request_id"] for v in payloads.values()}) == 5
        assert manager._hmb_generator_binding_tokens.keys() == {id(node)}
        assert not manager._hmb_shot_request_records

        # The guard must still admit a material change to this Shot.
        select(targets[0])
        assert node._draft_ui_state()["run_locked"]
        node.set_parameter_value("duration", 6)
        assert not node._draft_ui_state()["run_locked"]
        assert rows.read_page(node, targets[1])._draft_ui_state()["run_locked"]
        await check_luts({1, 2, 3, 4, 5})

        # Closed pages cannot authorize a foreign origin, a private completion
        # or a disabled manager. An older retained page cannot undo a removal.
        from _hmb_client_review_media import _gallery_index, _gallery_scope
        uid = targets[1]["shot_uuid"]
        target, stored = rows.saved_shots(node, fixture.CHANNEL)[uid]
        assert rows.completed_shot(node, targets[2], stored) == (None, {})
        private = deepcopy(stored)
        private["HMB_GENERATED_VIDEO_SOURCE"].update(generation_id="job-mybox-private", task_id="job-mybox-private")
        assert rows.completed_shot(node, target, private) == (None, {})
        with patch.object(node, "_hmb_seedance_routing_mode", return_value="only"):
            assert not rows.saved_shots(node, fixture.CHANNEL)
            assert routing._lut_generator_for_shot(node, fixture.CHANNEL, uid) == (None, {})
        _gallery_index(_gallery_scope(target), remove=stored[rows.HISTORY]["ids"])
        assert [shot["number"] for _, shot, *_ in luts[1]._cut_candidates()] == [1, 3, 4, 5]
        assert saved["clip-2.mov"].is_file()

        manager._hmb_release_generator_receipts(node)
        assert not manager._hmb_stage_receivers and not manager._hmb_completed_stage_revisions
        host.record("managed_rows", agent_workers=len(calls), cancelled=1, submissions=len(attempts),
                    recovered=1, completed_retries_blocked=5, lut_sources=2, gallery_clips=5, paid_calls=0)
    finally:
        for t in tasks.values():
            if not t.done():
                t.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)


async def scoped(engine, _phase, out):
    with ExitStack() as stack:
        await run_in_fixture_workflow(engine, FLOW, exercise, out, stack)


def main():
    with tempfile.TemporaryDirectory(prefix="offline-managed-rows-") as folder:
        out = Path(folder).resolve()
        host.PRODUCTS = ("HMBPromptLibrary.py", "HMBAgentLibrary.py", "HMBSeedanceGeneration.py",
                         "_hmb_generator_rows.py", "_hmb_shot_routing.py", "HMBColorLUTLibrary.py")
        host.run_phase("transport", out, exercise_flow=scoped, expected_cases=("managed_rows",))
        assert json.loads((out / "transport-result.json").read_text("utf-8"))["passed"]
        print("HMB_GENERATOR_ROWS_TRANSPORT_HOST=PASS (5 concurrent Shots, 1 cancellation, "
              "5 deliveries, 1 recovered request, 5 duplicate runs blocked, 2 LUTs, no network)")


if __name__ == "__main__":
    main()
