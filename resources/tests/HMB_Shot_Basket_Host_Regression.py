"""Exercise the native HMB 로동마트 request with the real retained Desktop SDK.

Two fresh processes share only the fixture files and serialized workflow.
No StartFlow, provider, Broker, or render request is allowed.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import ExitStack
import hashlib
import importlib
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback
from unittest import mock
from uuid import UUID, uuid4
import wave

TESTS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("HMB_SHOT_BASKET_TEST_ROOT", str(TESTS.parents[1]))).resolve()
sys.path[:0] = [str(ROOT), str(TESTS)]
import HMB_Seedance_Execution_Mode_Host_Regression as harness


NODE_MODULES = {
    "image": "HMBImageAssetLibrary",
    "video": "HMBVideoPickerLibrary",
    "sound": "HMBSoundLibrary",
    "prompt": "HMBPromptLibrary",
    "agent": "HMBAgentLibrary",
    "generator": "HMBSeedanceGeneration",
}
PROJECT_ID = "katuri8"
SHOT_NAME = "로동마트 Offline Reference Shot"
CGT_SHOT_NAME = "e203s002c001__"
EARLY_IMAGE = "Before CGT"
LATE_IMAGE = "Basket Image"


async def confirm_new_cgt_shot(image, image_module, read_status):
    import _hmb_cgt
    import _hmb_shot_routing as routing

    def new_uuid():
        return str(uuid4())

    previous = image._current_state()
    shot_routing = previous["shot_routing"]
    original_shot = shot_routing["active_shot_uuid"]
    account, project, pipeline, task, entity, shot = (new_uuid() for _ in range(6))
    project_identity = routing.hierarchy_project_key(previous)
    origin = "https://fixture.invalid"
    scope = dict(origin=origin, project_id=project, project_db="fixture_db", module="shot",
                 module_type="task", pipeline_id=pipeline, account_id=account)
    identity = dict(task_id=task, entity_id=entity, pipeline_id=pipeline)
    member = dict(member_id=f"cgt:{task}", origin="cgt", manual_uuid=new_uuid(), source_name=CGT_SHOT_NAME,
                  canonical_name=CGT_SHOT_NAME, gp_shot_uuid=shot, parent_id=None, selection_order=1,
                  cgt_task_id=task, artist="Fixture", status="Work", cgt_identity=identity)
    binding = dict(schema=routing.SHOT_HIERARCHY_SCHEMA, version=2, binding_id=new_uuid(), revision=1,
                   project_identity=project_identity, channel_uuid=shot_routing["channel_uuid"],
                   cgt_account_id=account, cgt_scope=scope, members=[member])
    command = dict(schema=routing.SHOT_HIERARCHY_REQUEST_SCHEMA, version=1,
                   expected_generation=shot_routing["generation"], expected_binding_revision=0,
                   removed_member_ids=[], binding=binding)
    snapshot = dict(status="ready", account_id=account, origin=origin,
                    project=dict(id=project, database="fixture_db", entity=PROJECT_ID),
                    tasks=[dict(task_id=task, identity=identity, source_name=CGT_SHOT_NAME,
                                pipeline_id=pipeline, artist="Fixture", status="Work")])
    for number in range(3, 6):
        next_task = new_uuid()
        ref = dict(task_id=next_task, entity_id=new_uuid(), pipeline_id=pipeline)
        name = f"e203s{number:03d}c001__"
        binding["members"].append(dict(member, member_id=f"cgt:{next_task}", manual_uuid=new_uuid(),
            source_name=name, canonical_name=name, gp_shot_uuid=new_uuid(), selection_order=number - 1,
            cgt_task_id=next_task, cgt_identity=ref))
        snapshot["tasks"].append(dict(snapshot["tasks"][0], task_id=next_task, identity=ref, source_name=name))
    with mock.patch.object(_hmb_cgt, "catalog", return_value=snapshot) as verify:
        image._request_cgt_read(dict(schema=image_module.THUMBNAIL_BRIDGE_SCHEMA, version=1,
            operation="cgt_confirm", phase="request", request_id=new_uuid(), session_id=new_uuid(),
            runtime_instance_id=image._thumbnail_runtime_id(previous), project_identity=project_identity,
            hierarchy_request=command, bind_only=True))
        status = await wait_for(read_status, lambda data: data.get("cgt_bound") is True)
        verify.assert_called_once()
    assert status["shot_uuid"] == original_shot, status
    assert status["shots"] == [
        dict(shot_uuid=original_shot, name=shot_routing["shots"][0]["name"], number=1),
        *(dict(shot_uuid=m["gp_shot_uuid"], name=m["canonical_name"], number=i)
          for i, m in enumerate(binding["members"], 2)),
    ], status
    return status, shot


def media_files(out):
    from PIL import Image

    projects = out / "fixtures" / "projects"
    project = projects / PROJECT_ID
    images = project / "Ai_Ct_image" / "BG"
    audio = project / "Ai_Ct_audio" / "SFX"
    images.mkdir(parents=True, exist_ok=True)
    audio.mkdir(parents=True, exist_ok=True)
    registered_names = ("basket-cyan", "basket-magenta")
    for name, color in zip((*registered_names, "basket-unregistered"), ("cyan", "magenta", "black"), strict=True):
        path = images / f"{name}.png"
        if not path.exists():
            Image.new("RGB", (32, 24), color).save(path)
    manifest = images.parent / ".json" / "hmb_image_assets.json"
    if not manifest.exists():
        manifest.parent.mkdir()
        manifest.write_text(json.dumps({"schema": "hmb-image-assets", "version": 1, "assets": [
            {"relative_path": f"BG/{name}.png", "asset_id": name, "image_name": name} for name in registered_names]}), "utf-8")
    sound = audio / "basket-tick.wav"
    if not sound.exists():
        with wave.open(str(sound), "wb") as output:
            output.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            output.writeframes(b"\x00\x10\x00\xf0" * 1000)
    return projects


def project_available(data):
    return any(project["project_id"].casefold() == PROJECT_ID for project in data["projects"])


async def wait_for(read, ready, *, timeout=30):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        value = await read()
        if ready(value):
            return value
        assert loop.time() < deadline, value
        await asyncio.sleep(.05)


def media_id(data, name):
    ids = [item["source_uid"] for item in data["items"] if name in item["name"].casefold()]
    assert len(ids) == 1, (name, data["items"])
    return ids[0]


def retained_edges(engine):
    return sorted((edge.source_node.name, edge.source_parameter.name, edge.target_node.name, edge.target_parameter.name)
                  for edge in engine.flow_manager.get_connections().connections.values())


async def exercise(engine, phase, out):
    import _hmb_project

    projects = media_files(out).as_posix()
    with mock.patch.object(_hmb_project, "PRODUCTION_PROJECTS_ROOT", projects):
        modules = {kind: importlib.import_module(name) for kind, name in NODE_MODULES.items()}
        await exercise_basket(engine, phase, out, modules)


async def read_image_billing(node, ready):
    async def read_gallery_billing():
        gallery = json.loads(node.get_parameter_value("HMB_IMAGE_GENERATION_GALLERY"))
        return gallery.get("billing", {})

    return await wait_for(read_gallery_billing, ready, timeout=5)


async def check_image_billing(node, phase, *, previous_revision=None):
    """The first local slot is unnamed; only the four confirmed CGT rows identify e203."""
    # Read the published view before calling _billing_for_run(), which also
    # refreshes the source and could otherwise mask a missed confirmation.
    billing = await read_image_billing(node, lambda value: value.get("ready") is True)
    if previous_revision is not None:
        assert billing["revision"] > previous_revision
    expected = {"project_id": PROJECT_ID, "episode": "e203"}
    assert billing.get("mode") == "auto" and expected.items() <= billing.items(), billing
    captured = node._billing_for_run()
    assert isinstance(captured, dict) and expected.items() <= captured.items(), captured
    harness.record("image_billing_from_confirmed_cgt_" + phase, **expected)


async def check_prompt_flow_view(engine, prompt, shot_id, out):
    import _hmb_flow_map as projection
    import _hmb_flow_window as viewer
    from _hmb_shot_basket import _session, handle_workspace_request
    from griptape_nodes.retained_mode.events.context_events import OpenWorkflowRequest, CloseWorkflowRequest
    from griptape_nodes.retained_mode.events.execution_events import ParameterValueUpdateEvent
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest, SendNodeMessageRequest
    from griptape_nodes.retained_mode.events.object_events import RenameObjectRequest

    session = _session(engine)
    capture = out / "prompt-flow-snapshots.jsonl"
    program = ("import sys\nwith open(sys.argv[1],'wb') as out:\n"
               " print('{\"ready\":true}',flush=True)\n"
               " for line in sys.stdin.buffer:\n  out.write(line);out.flush()\n")

    def start():
        return subprocess.Popen([sys.executable, "-u", "-c", program, str(capture)],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def click():
        result = harness.send(engine, SendNodeMessageRequest(node_name=prompt.name,
            optional_element_name="hmb_prompt_flow_view", message_type="on_click", message=None))
        assert result.response.label == "HMB Flow" and result.altered_workflow_state is False

    async def snapshots():
        packets = capture.read_bytes().splitlines() if capture.is_file() else []
        return [packet["snapshot"] for line in packets if (packet := json.loads(line)).get("snapshot")]

    with mock.patch.object(viewer, "_start_viewer", side_effect=start) as launch, \
            mock.patch.object(projection, "flow_map_response", wraps=projection.flow_map_response) as reads:
        graph = engine.context_manager.get_current_flow()
        assert session.flow_window is None and reads.call_count == 0
        assert not prompt.get_parameter_by_name("hmb_prompt_flow_view").serializable
        before = (tuple(graph.nodes), retained_edges(engine), prompt.get_parameter_value("HMB_UI_STATE"))
        click()
        assert before == (tuple(graph.nodes), retained_edges(engine), prompt.get_parameter_value("HMB_UI_STATE"))
        window = session.flow_window
        try:
            projected = await wait_for(snapshots, bool)
            assert shot_id in {row["uuid"] for row in projected[0]["shots"]}
            assert prompt.name in {row["label"] for row in projected[0]["instances"]}
            click()
            assert window is session.flow_window and launch.call_count == 1
            assert len(await snapshots()) == 1
            observer = window.observer
            await asyncio.sleep(.2)
            initial = reads.call_count
            await asyncio.sleep(1.3)
            assert reads.call_count == initial and not observer.armed and observer.timer is None
            assert initial == 1
            # Repeated display-only updates do not project or transmit the graph.
            for index in range(20):
                event = ParameterValueUpdateEvent(node_name=prompt.name, parameter_name="HMB_UI_STATE",
                                                 data_type="str", value=str(index))
                engine.event_manager.put_event(prompt.execution_event(event))
            await asyncio.sleep(.18)
            assert reads.call_count == initial and len(await snapshots()) == 1

            # A real second open workflow can contain the same HMBPrompt name.
            other = await harness.asend(engine, OpenWorkflowRequest(display_name="Different Flow fixture", create_flow=True))
            other_id = other.open_workflow.workflow_id
            with engine.bind_workflow(engine.open_workflows.get(other_id)):
                harness.send(engine, CreateNodeRequest(node_type="HMBPromptLibrary", node_name=prompt.name,
                    specific_library_name="HMB_GP_Production", initial_setup=True, create_error_proxy_on_failure=False))
                harness.send(engine, RenameObjectRequest(object_name=prompt.name, requested_name="Other Flow only"))
            await harness.asend(engine, CloseWorkflowRequest(workflow_id=other_id))
            await asyncio.sleep(.2)
            assert reads.call_count == initial and window.state() == "ready"

            # Engine-side lock transitions are asynchronous HMB publications,
            # including when there is no browser SetParameterValue request.
            from _hmb_shot_routing import set_shot_edit_lock
            shot = next(item for item in projected[0]["shots"] if item["uuid"] == shot_id)
            generator = next(node for node in graph.nodes.values() if type(node).__name__ == "HMBSeedanceGeneration")
            def has_lock(frames, expected):
                return frames and any(s["uuid"] == shot_id and s["busy"] == expected for s in frames[-1]["shots"])
            set_shot_edit_lock(generator, {"channel_uuid": shot["channel"], "shot_uuid": shot_id})
            try:
                await wait_for(snapshots, lambda frames: has_lock(frames, True), timeout=5)
            finally:
                set_shot_edit_lock(generator, None)
            await wait_for(snapshots, lambda frames: has_lock(frames, False), timeout=5)
            before_edit = reads.call_count

            # A burst of actual SDK edits must appear in a single fresh projection.
            original = prompt.name
            renamed = original + " (Flow fixture)"
            intermediate = original + " (intermediate)"
            harness.send(engine, RenameObjectRequest(object_name=original, requested_name=intermediate))
            harness.send(engine, RenameObjectRequest(object_name=intermediate, requested_name=renamed))
            try:
                projected = await wait_for(snapshots, lambda frames: frames and
                    renamed in {row["label"] for row in frames[-1]["instances"]}, timeout=5)
                assert reads.call_count == before_edit + 1 and len(projected) == 4
            finally:
                harness.send(engine, RenameObjectRequest(object_name=renamed, requested_name=original))
        finally:
            window.close()
        count = reads.call_count
        await asyncio.sleep(1.1)
        assert reads.call_count == count and window.state() == "closed"
        assert not observer.active and not observer.listeners and not getattr(prompt.workflow, "_hmb_flow_observer", None)
        # Keep the managed icon's open/poll/close contract, including unchanged
        # heartbeats. Only its initial observed projection needs the full graph.
        capture = out / "managed-flow-snapshots.jsonl"
        info = dict(action="flow_map", workflow_name=engine.context_manager.get_current_workflow_name(),
                    flow_name=graph.name, view_id=str(uuid4()))
        managed = lambda op: handle_workspace_request(engine, {**info, "native_view": op})["native_view"]
        assert managed("open") in {"starting", "ready"}
        try:
            assert (await wait_for(snapshots, bool))[0]["shots"]
            managed_start = reads.call_count
            for _ in range(10):
                assert managed("poll") == "ready"
            assert reads.call_count == managed_start == count + 1
        finally:
            assert managed("close") == "closed"
        harness.record("read_only_sdk_prompt_flow_button", snapshot_count=len(projected), shot_id=shot_id,
                       open_projections=initial, idle_projections=0, unchanged_ui_projections=0,
                       other_workflow_projections=0, edit_burst_projections=1, closed_listeners=0,
                       managed_heartbeat_projections=0, lock_and_unlock_snapshots=2)


async def exercise_basket(engine, phase, out, modules):
    logging.disable(logging.NOTSET)
    basket_log = logging.getLogger("_hmb_shot_basket")
    basket_log.setLevel(logging.DEBUG)
    basket_log.addHandler(logging.StreamHandler())
    from _hmb_library_bootstrap import HMBProductionLibrary
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode import engine as sdk_engine
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    from griptape_nodes.retained_mode.events.payload_registry import PayloadRegistry
    from griptape_nodes.retained_mode.events.workflow_events import (
        RunWorkflowWithCurrentStateRequest, SaveWorkflowFileFromSerializedFlowRequest,
    )

    # Desktop worker threads use the process root and do not inherit ContextVars.
    # Point the isolated process root at the same real engine as the harness.
    assert sdk_engine._root_engine in (None, engine)
    sdk_engine._root_engine = engine
    descriptor = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_text("utf-8-sig"))
    advanced = HMBProductionLibrary()
    library = LibraryRegistry.generate_new_library(descriptor, advanced_library=advanced)
    classes = {name: getattr(modules[kind], name) for kind, name in NODE_MODULES.items()}
    cgt = bool(os.environ.get("HMB_SHOT_BASKET_TEST_CGT"))
    if cgt:
        import HMBImageGeneration as image_generation
        classes["HMBImageGeneration"] = image_generation.HMBImageGeneration
    for definition in descriptor.nodes:
        cls = classes.get(definition.class_name)
        if cls is not None:
            library.register_lazy_node_type(definition.class_name, definition.metadata, lambda cls=cls: cls)
    engine.event_manager.initialize_queue()
    advanced.before_library_nodes_loaded(descriptor, library)
    request_type = PayloadRegistry.get_type("HMBShotBasketRequest")
    assert request_type is not None, "HMB library bootstrap did not register the native basket event"

    async def request(action, *, flow_name="", success=True, expected_error=None, **payload):
        harness.REQUESTS += 1
        event = request_type(action=action, payload={"flow_name": flow_name, **payload}, broadcast_result=False)
        result = await engine.ahandle_request(event)
        data = getattr(result, "data", {})
        assert result.succeeded() is success, (result.result_details, data)
        if expected_error:
            assert expected_error in str(result.result_details), result.result_details
        return data

    async def catalog(flow_name, shot_id, kind, name):
        return await wait_for(lambda: request("catalog", flow_name=flow_name, shot_uuid=shot_id, kind=kind, query=name),
                              lambda data: any(name in item["name"].casefold() for item in data.get("items", [])))

    async def wait_for_sound_folder(node, folder):
        async def read():
            with node._lock:
                state = node._state_sound
                return {key: state[key] for key in ("busy", "catalog_folder", "folders", "assets", "error_code")}

        return await wait_for(read, lambda state: not state["busy"] and state["catalog_folder"] == folder
                              and "SFX" in state["folders"] and not state["error_code"])

    def active_nodes(*, image_names=()):
        flow = engine.context_manager.get_current_flow()
        by_type = {node.metadata.get("node_type"): node for node in flow.nodes.values()
                   if node.metadata.get("node_type") != "HMBImageGeneration"}
        images = {node.name: node for node in flow.nodes.values()
                  if node.metadata.get("node_type") == "HMBImageGeneration"}
        assert len(flow.nodes) == len(NODE_MODULES) + len(image_names)
        assert set(images) == set(image_names)
        return {**{kind: by_type[name] for kind, name in NODE_MODULES.items()}, **images}

    def add_image_generator(name):
        added = harness.send(engine, CreateNodeRequest(node_type="HMBImageGeneration",
            specific_library_name=descriptor.name, node_name=name, create_error_proxy_on_failure=False))
        assert added.node_name == name
        return engine.node_manager.get_node_by_name(name)

    def verify_routes(nodes, shot_id):
        image, video, sound, prompt, agent, generator = (nodes[kind] for kind in NODE_MODULES)
        channel_uuid = image._current_state()["shot_routing"]["channel_uuid"]
        if os.environ.get("HMB_SHOT_BASKET_TEST_CGT"):
            assert agent._hmb_manager_prompt_owner(channel_uuid=channel_uuid, shot_uuid=shot_id) is prompt
        else:
            for node in (video, prompt, agent):
                subscription = node._hmb_shot_channel_subscription()
                assert subscription["shot_uuid"] == shot_id and subscription["channel_uuid"] == channel_uuid, (node.name, subscription)
        assert generator._hmb_seedance_execution_mode() == "shot"
        assert generator._hmb_shot_channel_subscription()["shot_uuid"] == shot_id
        assert generator.get_parameter_by_name("prompt").hide
        route = generator._current_remote_prompt_route()
        assert route["connected"] and route["source_node_name"] == agent.name, route
        widget = generator.get_parameter_value(modules["generator"].SEEDANCE_SHOT_WIDGET_PARAMETER)
        assert widget["remote_prompt_route"]["connected"], widget
        assert sound._hmb_shot_channel_subscription()["channel_uuid"] == image._current_state()["shot_routing"]["channel_uuid"]
        edges = retained_edges(engine)
        expected = {
            (image.name, "SHOT_ASSET_OUT", prompt.name, "SHOT_ASSET_IN"),
            (video.name, "SHOT_PICKER_OUT", prompt.name, "SHOT_PICKER_IN"),
            (sound.name, "SHOT_SOUND_OUT", prompt.name, "SOUND_IN"),
            (prompt.name, "PROMPT_OUT", agent.name, "SHOT_PROMPT_IN"),
            (agent.name, "output", generator.name, "prompt"),
        }
        assert expected <= set(edges), (expected - set(edges), edges)
        assert len(edges) == 9, edges
        return edges

    async def verify_selection(nodes, flow_name, shot_id, selection):
        image_state = nodes["image"]._current_state()
        image_shot = next(row for row in image_state["shot_routing"]["shots"] if row["shot_uuid"] == shot_id)
        assert image_shot["selected_source_uids"] == selection["image"], image_shot
        for kind, ids in selection.items():
            await wait_for(lambda: request("catalog", flow_name=flow_name, shot_uuid=shot_id, kind=kind),
                           lambda data: data["status"] == "ready"
                           and {row["source_uid"] for row in data["items"] if row["selected"]} == set(ids))

    async def verify_delivery(nodes, shot_id, sound_uid):
        prompt = nodes["prompt"]
        channel_uuid = nodes["image"]._current_state()["shot_routing"]["channel_uuid"]

        async def document():
            try:
                return prompt._hmb_prompt_shot_document(channel_uuid=channel_uuid, shot_uuid=shot_id)
            except (modules["image"]._ImageAssetSelectionPreparing, modules["video"]._HMBPickerMediaPreparing) as preparing:
                return {"preparing": str(preparing)}
            except ValueError as preparing:
                if str(preparing) != "VideoPicker has no validated ImageAsset Shot catalog.":
                    raise
                return {"preparing": str(preparing)}

        selected = await wait_for(document, lambda doc: (len(doc.get("image_media", [])) == 2
                                                        and len(doc.get("video_media", [])) == 1
                                                        and len(doc.get("audio_sources", {}).get("tracks", [])) == 1))
        assert [row["source_uid"] for row in selected["audio_sources"]["tracks"]] == [sound_uid], selected["audio_sources"]
        machine_prompt = selected["machine_prompt"].casefold()
        assert machine_prompt.index("basket-magenta") < machine_prompt.index("basket-cyan")
        assert "basket-clip" in machine_prompt, machine_prompt
        node = nodes["generator"]
        generator = modules["generator"]
        params = node._get_parameters()
        params.update(model_id=generator.SEEDANCE_2_5_MODEL_ID, task=generator.TASK_REFERENCE_TO_VIDEO,
                      prompt="Use @image1, @image2, @video1 in their shot roles.", duration=5, resolution="480p")
        resolved = node._resolve_exact_shot_generation_inputs(params)
        assert resolved["_hmb_generation_mode"] == "shot", resolved["_hmb_generation_mode"]
        assert len(resolved["reference_images"]) == 2 and len(resolved["video_references"]) == 1
        assert [row["source_uid"] for row in resolved["_hmb_sound_tracks"]] == [sound_uid]

    saved = out / "basket-workflow.py"
    identity = out / "basket-expected.json"

    def deny(*args, **kwargs):
        traceback.print_stack(limit=10)
        return harness.deny(*args, **kwargs)

    with ExitStack() as guards:
        generator = modules["generator"]
        guards.enter_context(mock.patch.object(generator._HMBAIBrokerBridge, "_request_json", deny))
        guards.enter_context(mock.patch.object(generator.HMBSeedanceGeneration, "_process_generation", deny))
        guards.enter_context(mock.patch.object(modules["agent"]._BaseAgent, "_process", deny))
        if cgt:
            guards.enter_context(mock.patch.object(image_generation.ImageGenerationBroker, "create", deny))
        if phase == "reopen":
            expected = json.loads(identity.read_text("utf-8"))
            reopened = await harness.asend(engine, RunWorkflowWithCurrentStateRequest(file_path=str(saved)))
            assert reopened.status.name == "GOOD", reopened.status
            if hasattr(engine, "bind_workflow"):
                guards.enter_context(engine.bind_workflow(engine.open_workflows.get(reopened.workflow_id)))
            flow_name = engine.context_manager.get_current_flow().name
            status = await wait_for(lambda: request("status", flow_name=flow_name),
                                    lambda data: data["status"] == "ready" and data["shot_uuid"] == expected["active_shot_id"])
            assert status["shots"] == expected["shots"]
            nodes = active_nodes(image_names=(EARLY_IMAGE, LATE_IMAGE) if cgt else ())
            assert {kind: node.name for kind, node in nodes.items()} == expected["nodes"]
            if cgt:
                await check_image_billing(nodes[EARLY_IMAGE], "existing_" + phase)
                await check_image_billing(nodes[LATE_IMAGE], phase)
            await verify_selection(nodes, flow_name, expected["shot_id"],
                                   {kind: ids for kind, ids in expected["selection"].items() if kind != "sound"})
            sound_browser = await wait_for_sound_folder(nodes["sound"], None)
            assert not sound_browser["assets"], sound_browser
            await wait_for(lambda: request("status", flow_name=flow_name),
                           lambda _: nodes["generator"]._current_remote_prompt_route()["connected"])
            assert verify_routes(nodes, expected["shot_id"]) == [tuple(edge) for edge in expected["edges"]]
            await verify_delivery(nodes, expected["shot_id"], expected["selection"]["sound"][0])
            harness.record("cold_native_open_retains_shot_media_order_nodes_and_routes", shot_id=expected["shot_id"],
                           applied=expected["selection"], connections=len(expected["edges"]))
            return

        assert not engine.context_manager.has_current_flow()
        with mock.patch.object(modules["image"], "_discover_project_catalog", side_effect=PermissionError("fixture share offline")) as discover:
            unavailable = await wait_for(lambda: request("status"), lambda data: data["status"] == "unavailable")
            assert "읽기 권한" in unavailable["message"] and not unavailable["projects"]
            assert discover.call_count == 1 and not engine.context_manager.has_current_flow()
        # The next foreground status (the dialog's Retry button) must bypass the
        # negative cache, without waiting ten seconds or constructing any nodes.
        retry = await request("status")
        assert retry["status"] in {"discovering", "empty"}, retry
        before = await wait_for(lambda: request("status"), project_available)
        assert before["status"] == "empty" and not before["shot_uuid"] and not engine.context_manager.has_current_flow()
        project_id = next(row["project_id"] for row in before["projects"] if row["project_id"].casefold() == PROJECT_ID)
        ensured = await harness.asend(engine, EnsureWorkflowAndFlowRequest(display_name="Rodong Mart regression"))
        if hasattr(engine, "bind_workflow"):
            guards.enter_context(engine.bind_workflow(engine.open_workflows.get(ensured.workflow_id)))
        flow_name, workflow_name = ensured.flow_name, ensured.workflow_name
        prepared = await request("prepare", flow_name=flow_name, workflow_name=workflow_name)
        assert prepared["prepared"] and prepared["created"]
        nodes = active_nodes()
        generator = nodes["generator"]
        first = nodes["image"]._current_state()["shot_routing"]["shots"][0]["shot_uuid"]
        widget_name = modules["generator"].SEEDANCE_SHOT_WIDGET_PARAMETER
        def widget():
            return generator.get_parameter_value(widget_name)
        # No project selection, scan, manual routing or dropdown click.
        await wait_for(lambda: request("status", flow_name=flow_name),
                       lambda _: widget()["shot"]["shot_uuid"] == first, timeout=4)
        assert widget()["shot"]["number"] == 1 and widget()["execution_mode"] == "shot"
        assert generator.get_parameter_by_name("prompt").hide
        harness.record("prepared_generator_auto_selects_first_local_shot")
        created = await request("create", flow_name=flow_name, workflow_name=workflow_name,
                                project_id=project_id, shot_name="" if cgt else SHOT_NAME, cgt_setup=cgt)
        assert created["bound"] and created["flow_name"] == flow_name
        async def read_status():
            return await request("status", flow_name=flow_name)

        if cgt:
            await wait_for(read_status, lambda data: data["status"] == "ready" and data.get("cgt_bound") is False)
            nodes = active_nodes()
            generator = nodes["generator"]
            local = nodes["image"]._current_state()["shot_routing"]
            assert first == local["active_shot_uuid"]
            assert generator._hmb_shot_channel_subscription()["shot_uuid"] == first
            assert generator._hmb_seedance_execution_mode() == "shot"
            existing = add_image_generator(EARLY_IMAGE)
            pending = await read_image_billing(existing, lambda value: value.get("project_id") == PROJECT_ID)
            assert pending["ready"] is False and not pending["episode"] and pending["project_locked"], pending
            try:
                existing._billing_for_run()
            except image_generation.ImageGenerationError as exc:
                assert exc.code == "IMAGE_ACCOUNTING_REQUIRED"
            else:
                raise AssertionError("Missing episode permitted image generation")
            harness.record("image_billing_blocked_before_episode_confirmation")
            status, target = await confirm_new_cgt_shot(nodes["image"], modules["image"], read_status)
            await check_image_billing(existing, "existing_" + phase, previous_revision=pending["revision"])
            await wait_for(read_status, lambda _: len(widget()["shot_catalog"]["shots"]) == 5, timeout=5)
            assert [(s["number"], s["shot_uuid"]) for s in widget()["shot_catalog"]["shots"]] == [
                (s["number"], s["shot_uuid"]) for s in status["shots"]]
            assert generator._hmb_shot_channel_subscription()["shot_uuid"] == first
            for row in reversed(status["shots"]):
                harness.select(engine, modules["generator"], generator, row["shot_uuid"], channel=local["channel_uuid"])
                assert widget()["shot"]["shot_uuid"] == row["shot_uuid"]
                assert generator.get_parameter_by_name("prompt").hide
            harness.select(engine, modules["generator"], generator)
            assert widget()["execution_mode"] == "only" and not generator.get_parameter_by_name("prompt").hide
            harness.record("one_generator_five_real_slots_and_explicit_only")
            harness.select(engine, modules["generator"], generator, target, channel=local["channel_uuid"])
            await wait_for(read_status, lambda _: generator._current_remote_prompt_route()["connected"])
            harness.record("cgt_add_preserves_generator_until_explicit_second_shot_selection", shot_id=target)
        else:
            status = await wait_for(read_status, lambda data: data["status"] == "ready" and data["shot_uuid"])
            assert [row["name"] for row in status["shots"]] == [SHOT_NAME], status
            target = status["shot_uuid"]
        shot_id = str(UUID(target))
        assert status["project_id"].casefold() == PROJECT_ID
        nodes = active_nodes(image_names=(EARLY_IMAGE,) if cgt else ())
        harness.record("native_empty_launcher_discovers_project_and_creates_six_nodes", flow=flow_name, shot_id=shot_id)
        await check_prompt_flow_view(engine, nodes["prompt"], shot_id, out)
        if cgt:
            before = retained_edges(engine)
            added = add_image_generator(LATE_IMAGE)
            nodes = active_nodes(image_names=(EARLY_IMAGE, LATE_IMAGE))
            assert nodes[EARLY_IMAGE] is existing and nodes[LATE_IMAGE] is added
            await check_image_billing(added, phase)
            assert retained_edges(engine) == before

        first = media_id(await catalog(flow_name, shot_id, "image", "basket-cyan"), "basket-cyan")
        second = media_id(await catalog(flow_name, shot_id, "image", "basket-magenta"), "basket-magenta")
        unregistered = await request("catalog", flow_name=flow_name, shot_uuid=shot_id,
                                     kind="image", query="basket-unregistered")
        assert unregistered["status"] == "ready" and not unregistered["items"], unregistered
        sound_node = nodes["sound"]
        sound_browser = await wait_for_sound_folder(sound_node, None)
        assert not sound_browser["assets"], sound_browser
        with mock.patch.object(modules["sound"], "browse_sound_folder", wraps=modules["sound"].browse_sound_folder) as browse:
            command = {"id": str(uuid4()), "action": "browse", "folder": "SFX"}
            await harness.asend(engine, SetParameterValueRequest(node_name=sound_node.name,
                parameter_name=modules["sound"].UI, value={"__hmb_sound_command": command}))
            await wait_for_sound_folder(sound_node, "SFX")
            browse.assert_called_once()
            assert browse.call_args.args[1] == "SFX", browse.call_args
        sound = media_id(await catalog(flow_name, shot_id, "sound", "basket-tick"), "basket-tick")
        from _hmb_video_tools import _find_ffmpeg
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes

        GriptapeNodes.StaticFilesManager()._static_server_base_url = "http://127.0.0.1:43219"
        clip = out / "fixtures" / "basket-clip.mp4"
        subprocess.run([_find_ffmpeg(), "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=96x64:r=24",
                        "-t", "0.25", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], check=True)
        with mock.patch.object(modules["video"], "_choose_video_asset_files", return_value=[str(clip)]) as choose:
            video_target = {"flow_name": flow_name, "shot_uuid": shot_id, "kind": "video"}
            basket_module = importlib.import_module("_hmb_shot_basket")
            with mock.patch.object(basket_module, "_picker_shot", return_value=None):
                before_video_route = await request("catalog", **video_target)
                assert before_video_route["status"] == "preparing" and not before_video_route["items"]
                await request("browse", **video_target, request_id="native-browse", success=False,
                              expected_error="VideoPicker의 샷 연결을 준비 중입니다.")
                choose.assert_not_called()
            await wait_for(lambda: request("catalog", **video_target), lambda value: value["status"] == "ready")
            await request("browse", flow_name=flow_name, shot_uuid=shot_id, kind="video", request_id="native-browse")
            staged_rows = await catalog(flow_name, shot_id, "video", "basket-clip")
            choose.assert_called_once()
        harness.record("unready_video_route_rejects_without_opening_and_same_request_retries", shot_id=shot_id)
        staged = media_id(staged_rows, "basket-clip")
        assert staged_rows["items"][0].get("staged") is True and staged_rows["items"][0]["selected"] is False
        selection = {"image": [second, first], "video": [staged], "sound": [sound]}
        items = [{"kind": kind, "source_uid": uid, "selected": True}
                 for kind, ids in selection.items() for uid in ids]
        foreign_shot = "11111111-1111-4111-8111-111111111111"
        await request("apply", flow_name=flow_name, shot_uuid=foreign_shot, items=items, success=False)
        await request("apply", flow_name=flow_name, shot_uuid=shot_id, items=items + [items[0]], success=False)
        await verify_selection(nodes, flow_name, shot_id, {kind: [] for kind in selection})
        applied = await request("apply", flow_name=flow_name, shot_uuid=shot_id, request_id="first", items=items)
        first_statuses = [row["status"] for row in applied["items"]]
        assert first_statuses == ["applied", "applied", "pending", "pending"], (
            applied, nodes["image"]._current_state()["shot_routing"]["shots"])
        finished = await wait_for(lambda: request("apply", flow_name=flow_name, shot_uuid=shot_id,
                                                  request_id="first", items=items), lambda data: data["ok"])
        assert all(row["ok"] for row in finished["items"]), finished
        registered_rows = await catalog(flow_name, shot_id, "video", "basket-clip")
        video = media_id(registered_rows, "basket-clip")
        assert video != staged and not registered_rows["items"][0].get("staged")
        selection["video"] = [video]
        harness.record("native_picker_browse_then_apply_imports_real_local_mp4_to_exact_shot", source_uid=video)
        await verify_selection(nodes, flow_name, shot_id, selection)
        items = [{"kind": kind, "source_uid": uid, "selected": True}
                 for kind, ids in selection.items() for uid in ids]
        retry = await request("apply", flow_name=flow_name, shot_uuid=shot_id, request_id="retry", items=items)
        assert retry["ok"] and all(row["status"] == "unchanged" for row in retry["items"]), retry
        assert retry == await request("apply", flow_name=flow_name, shot_uuid=shot_id, request_id="retry", items=items)
        unselect_video = {"kind": "video", "source_uid": video, "selected": False}
        removed = await request("apply", flow_name=flow_name, shot_uuid=shot_id, request_id="drop-video", items=[unselect_video])
        assert removed["ok"] and removed["items"][0]["status"] == "applied", removed
        await verify_selection(nodes, flow_name, shot_id, {**selection, "video": []})
        restored = await request("apply", flow_name=flow_name, shot_uuid=shot_id, request_id="restore-video",
                                 items=[{**unselect_video, "selected": True}])
        assert restored["ok"] and restored["items"][0]["status"] == "applied", restored
        await verify_selection(nodes, flow_name, shot_id, selection)
        harness.record("native_apply_rejects_foreign_shot_preserves_order_and_is_idempotent", applied=selection)

        edges = verify_routes(nodes, shot_id)
        await verify_delivery(nodes, shot_id, sound)
        harness.record("selected_image_video_sound_reach_prompt_and_generator_preparation", shot_id=shot_id)
        serialized = harness.send(engine, SerializeFlowToCommandsRequest(flow_name=flow_name)).serialized_flow_commands
        await harness.asend(engine, SaveWorkflowFileFromSerializedFlowRequest(file_name=saved.stem,
            file_path=str(saved), display_name=SHOT_NAME, serialized_flow_commands=serialized))
        identity.write_text(json.dumps({"shot_id": shot_id, "active_shot_id": status["shot_uuid"],
            "shots": status["shots"], "selection": selection,
            "nodes": {kind: node.name for kind, node in nodes.items()}, "edges": edges}, ensure_ascii=False), "utf-8")
        harness.record("native_workflow_saved_without_executing_the_graph", workflow_sha256=hashlib.sha256(saved.read_bytes()).hexdigest())


def check_first_page_is_bounded():
    from _hmb_shot_basket import _catalog, _PAGE_SIZE

    def large_image_collection():
        for index in range(_PAGE_SIZE + 1):
            yield {"source_uid": f"image-{index}", "image_name": f"Plate {index}", "registered": True}
        raise AssertionError("The first page inspected the remaining image catalog.")

    state = {"assets": large_image_collection(), "shot_routing": {"channel_uuid": "fixture-channel"}}
    shot = {"shot_uuid": "fixture-shot", "selected_source_uids": ["image-0"]}
    page = _catalog({}, state, shot, "image", "", 0, {}, False)
    assert len(page["items"]) == page["next_offset"] == _PAGE_SIZE
    assert page["items"][0]["selected"]


def main():
    check_first_page_is_bounded()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("save", "reopen"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if args.phase:
        harness.ROOT = ROOT
        harness.exercise = exercise
        harness.PRODUCTS = (*[f"{name}.py" for name in NODE_MODULES.values()], "HMBImageGeneration.py",
                            "_hmb_shot_basket.py", "_hmb_shot_routing.py", "_hmb_library_bootstrap.py",
                            "_hmb_workflow_migration.py", "_hmb_flow_map.py", "_hmb_flow_window.py")
        expected = ("native_workflow_saved_without_executing_the_graph" if args.phase == "save"
                    else "cold_native_open_retains_shot_media_order_nodes_and_routes")
        harness.run_phase(args.phase, out, expected_cases=(expected,))
        return
    out.mkdir(parents=True, exist_ok=False)
    for phase in ("save", "reopen"):
        if phase == "reopen":
            # Retain the imported workspace media, while config, caches and the
            # engine itself all start fresh in the reopen process.
            for directory in ("inputs", ".griptape-nodes-metadata"):
                saved = out / "save-profile" / "workspace" / directory
                if directory == "inputs" or saved.is_dir():
                    shutil.copytree(saved, out / "reopen-profile" / "workspace" / directory)
        child = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", __file__, "--phase", phase, "--out", str(out)],
                               capture_output=True, timeout=120, check=False)
        (out / f"{phase}-stdout-stderr.txt").write_bytes(child.stdout + child.stderr)
        if child.returncode:
            sys.stdout.buffer.write(child.stdout + child.stderr)
            raise SystemExit(child.returncode)
        result = json.loads((out / f"{phase}-result.json").read_text("utf-8"))
        assert result["passed"] and not result["external_or_live_socket_attempts"], result
    print("HMB_SHOT_BASKET_HOST=PASS (fresh native save/reopen, no provider calls)")


if __name__ == "__main__":
    main()
