"""Exercise the installed Standard Seedance node through HMB with network denied."""

import asyncio
from contextlib import ExitStack
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch


ROOT = Path(__file__).resolve().parents[2]
STANDARD = Path(os.environ.get("HMB_STANDARD_LIBRARY_ROOT") or
                Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard")
sys.path[:0] = [str(ROOT), str(STANDARD)]
GENERATION_ID = "51f52de5-8e9f-4800-a088-0300dddf75a0"
DRAFT_ID = "cgt-20261201001300-fixture"


def deny(*args, **kwargs):
    raise AssertionError("This regression must never connect, upload, or call the company Broker")


def send(engine, request):
    request.broadcast_result = False
    result = engine.handle_request(request)
    assert result.succeeded(), result.result_details
    return result


async def verify_native_submission_boundary(native, payload):
    import httpx
    from _hmb_seedance_managed import run_stock

    response = httpx.Response(413, request=httpx.Request("POST", "https://fixture.invalid/video"))
    submit = AsyncMock(side_effect=httpx.HTTPStatusError("too large", request=response.request, response=response))

    async def submit_once():
        await native._submit_generation(payload, {}, native._get_catalog_model_id())

    marks = []
    with patch.object(native, "aprocess", new=submit_once), patch.object(native, "_submit_generation", new=submit):
        try:
            await run_stock(native, lambda state, job: marks.append((state, job)), progress=lambda *_: None)
        except httpx.HTTPStatusError:
            pass
        else:
            raise AssertionError("The native Seedance rejection must reach the caller")
    submit.assert_awaited_once()
    assert submit.await_args.args[0] is payload
    assert marks == [("submitting", ""), ("submission_unknown", "")], marks


async def exercise(engine):
    import httpx
    import HMBImageAssetLibrary as images
    import HMBSeedanceGeneration as hmb
    import _hmb_kling_native as kling_native
    from _hmb_seedance_managed import BYTEPLUS_USE_TOKEN, CHECKPOINT, DRAFT_INPUT, DRAFT_OUTPUT, stock_node
    from _hmb_video_delivery import _probe_movie, _review_media_tools, is_delivery_mov
    from _hmb_video_tools import _find_ffmpeg
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    from griptape_nodes_library.proxy import griptape_proxy_node as proxy
    from griptape_nodes_library.video import seedance_2_5_video_generation as standard

    for file, class_name, cls in (
        (ROOT / "griptape-nodes-library.json", "HMBSeedanceGeneration", hmb.HMBSeedanceGeneration),
        (STANDARD / "griptape_nodes_library.json", "Seedance25VideoGeneration", standard.Seedance25VideoGeneration),
    ):
        schema = LibrarySchema.model_validate_json(file.read_text(encoding="utf-8-sig"))
        library = LibraryRegistry.generate_new_library(schema)
        definition = next(row for row in schema.nodes if row.class_name == class_name)
        library.register_lazy_node_type(class_name, definition.metadata, lambda cls=cls: cls)
        if class_name == "HMBSeedanceGeneration":
            image_definition = next(row for row in schema.nodes if row.class_name == "HMBImageAssetLibrary")
            library.register_lazy_node_type("HMBImageAssetLibrary", image_definition.metadata,
                                            lambda: images.HMBImageAssetLibrary)

    engine.event_manager.initialize_queue()
    project = send(engine, EnsureWorkflowAndFlowRequest(flow_name="BytePlusOffline"))
    with engine.bind_workflow(engine.open_workflows.get(project.workflow_id)), ExitStack() as guards:
        for name in ("schedule_post_registration_reconcile", "schedule_post_hydration_reconcile"):
            guards.enter_context(patch.object(hmb._shot_routing, name, return_value=False))
        for name in ("_ensure_broker_connected", "_prepare_video_references_for_run", "_capture_imageasset_project_selection"):
            guards.enter_context(patch.object(hmb.HMBSeedanceGeneration, name, side_effect=deny))
        # A failure in the Kling adapter must leave Seedance submission and recovery usable.
        for name in ("stock_node", "run_stock", "proxy_id"):
            guards.enter_context(patch.object(kling_native, name, side_effect=deny))

        created = send(engine, CreateNodeRequest(node_type="HMBSeedanceGeneration", node_name="Generator",
            specific_library_name="HMB_GP_Production", initial_setup=True, create_error_proxy_on_failure=False))
        owner = engine.node_manager.get_node_by_name(created.node_name)
        route = "local_video_upload_service"
        assert owner.get_parameter_value("task") == hmb.TASK_REFERENCE_TO_VIDEO
        assert owner.get_parameter_value(route) == "Volcengine TOS"
        assert tuple(owner.get_parameter_by_name(route).ui_options["simple_dropdown"]) == (
            "Griptape Cloud", "Volcengine TOS", BYTEPLUS_USE_TOKEN,
        )
        owner.set_parameter_value(route, "Griptape Cloud", initial_setup=True)
        assert owner.get_parameter_value(route) == "Griptape Cloud"
        owner.set_parameter_value(route, BYTEPLUS_USE_TOKEN)
        owner._hmb_commit_seedance_mode("")
        from _hmb_seedance_shot_code_fixture import set_test_shot_code
        set_test_shot_code(owner, hmb)
        for name, value in (
            ("mode", "Draft"), ("task", "Reference to Video"), ("prompt", "Animate @image1 with @video1."),
            ("ratio", "16:9"), ("duration", 4), ("output_format", "mov"), ("return_last_frame", True),
            ("output_file", str(Path.cwd() / "fixture.mov")),
            ("reference_images", ["https://media.example.net/a.png", "https://media.example.net/b.png"]),
            (hmb.VIDEO_REFERENCES_PARAMETER, ["https://media.example.net/clip.mp4?k=example"]),
            ("reference_audio", ["https://media.example.net/sound.wav"]),
        ):
            owner.set_parameter_value(name, value, initial_setup=not isinstance(value, list))

        params = owner._get_parameters_for_start_validation()
        values = owner._managed_stock_values(params)
        native = stock_node(owner, values)
        await verify_native_submission_boundary(native, await native._build_payload())
        assert type(native) is standard.Seedance25VideoGeneration and not native._is_byok_enabled()
        assert native._get_parameters()["mode"] == "Draft"
        assert native._get_parameters()["return_last_frame"] is False
        owner.set_parameter_value("mode", "Normal")
        for resolution, expected in (("720p", False), ("1080p", True), ("4k", True)):
            owner.set_parameter_value("resolution", resolution)
            candidate = stock_node(owner, owner._managed_stock_values(owner._get_parameters_for_start_validation()))
            normal_wire = await candidate._build_payload()
            assert normal_wire["resolution"] == resolution and normal_wire["return_last_frame"] is expected
        owner.set_parameter_value("mode", "Draft")
        assert owner.get_parameter_value("return_last_frame") is True
        assert native._get_parameters()["reference_images"][1].value.endswith("/b.png")
        assert native._get_parameters()["reference_videos"] == ["https://media.example.net/clip.mp4?k=example"]
        assert native._get_parameters()["reference_audio"][0].value.endswith("/sound.wav")
        assert values["prompt"] == params["prompt"]
        override = "Keep the face matte during the reaction. Retain the sign text {{SIGN}}."
        finish = "Apply glow to the character's face."
        shot = {**params, "prompt": override, "_hmb_generation_mode": "shot", "_hmb_finish_look_out": finish}
        shot_values = owner._managed_stock_values(shot)
        shot_wire = await stock_node(owner, shot_values)._build_payload()
        assert shot_wire["content"][0]["text"] == shot_values["prompt"]
        assert shot_values["prompt"].count(override) == shot_values["prompt"].count(finish) == 1
        assert "follow that Prompt direction for the affected subject, property and interval" in shot_values["prompt"]
        for task, prompt, duration, roles, operation in (
            ("Text Only", "Animate a tree.", 4, [], None),
            ("First/Last Frame", "Animate a transition.", 4, ["first_frame", "last_frame"], None),
            ("Video Editing", "Replace the background in @video1.", -1, ["reference_video"], "edit"),
            ("Video Extension", "Extend @video1 forward.", 4, ["reference_video"], "extend"),
        ):
            task_params = {
                **params, "task": task, "prompt": prompt, "ratio": "adaptive", "duration": duration,
                "reference_images": [], "reference_audio": [],
                "video_references": values["reference_videos"] if operation else [],
                "first_frame": "https://media.example.net/start.png" if roles == ["first_frame", "last_frame"] else None,
                "last_frame": "https://media.example.net/end.png" if roles == ["first_frame", "last_frame"] else None,
            }
            task_node = stock_node(owner, owner._managed_stock_values(task_params))
            wire = await task_node._build_payload()
            assert wire["draft"] and wire["resolution"] == "480p"
            assert wire.get("omni_reference_task_type") == operation
            assert [item["role"] for item in wire["content"][1:]] == roles

        def response(status, body):
            return httpx.Response(status, json=body, request=httpx.Request("POST", "https://test.invalid"))

        client = AsyncMock()
        client.__aenter__.return_value = client
        client.post.return_value = response(200, {"generation_id": GENERATION_ID})
        guards.enter_context(patch.object(proxy.httpx, "AsyncClient", return_value=client))
        guards.enter_context(patch.object(proxy.GriptapeProxyNode, "_validate_api_key", return_value="synthetic-token"))
        headers = guards.enter_context(patch.object(proxy, "build_griptape_cloud_headers_async",
            new=AsyncMock(return_value={"Authorization": "Bearer synthetic-token"})))
        guards.enter_context(patch.object(proxy.GriptapeProxyNode, "_poll_generation_status", new=AsyncMock(return_value=True)))
        guards.enter_context(patch.object(proxy.GriptapeProxyNode, "_fetch_generation_result",
            new=AsyncMock(return_value={"id": DRAFT_ID, "draft": True})))
        status_read = guards.enter_context(patch.object(proxy.GriptapeProxyNode, "_fetch_status_for_refresh",
            new=AsyncMock(return_value={"status": "COMPLETED"})))

        source_fixture = Path.cwd() / "cloud-fixture.mp4"
        subprocess.run([_find_ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=0.25",
                        "-c:v", "libx264", str(source_fixture)], check=True)
        content = source_fixture.read_bytes()

        async def save(seedance, generation_id, output, artifact_factory, **kwargs):
            assert generation_id == GENERATION_ID
            saved = await seedance._output_file.build_file().awrite_bytes(content)
            seedance.parameter_output_values[output] = artifact_factory(saved.location, saved.name)
            seedance._set_status_results(was_successful=True, result_details="Retrieved fixture")
            return True

        guards.enter_context(patch.object(proxy.GriptapeProxyNode, "_save_generated_media", new=save))
        await owner.aprocess()
        assert client.post.await_count == 1, owner.parameter_output_values.get("result_details")
        args, kwargs = client.post.await_args
        payload = kwargs["json"]
        assert args[0].endswith("/models/" + standard.SEEDANCE_2_5_MODEL_ID)
        assert "X-GTC-PROXY-AUTH-INFO" not in kwargs["headers"]
        assert [call.kwargs for call in headers.await_args_list] == [{"attribution": True}, {"attribution": False}]
        assert payload["draft"] is True and payload["resolution"] == "480p" and payload["output_format"] == "mov"
        assert payload["return_last_frame"] is False
        assert [row.get("role", "text") for row in payload["content"]] == [
            "text", "reference_image", "reference_image", "reference_video", "reference_audio",
        ]
        assert payload["content"][0]["text"] == values["prompt"]
        delivery = owner._saved_video_path(owner.parameter_output_values["VIDEO_OUT"])
        assert delivery and delivery.suffix == ".mov" and delivery != source_fixture, owner.parameter_output_values.get("result_details")
        movie, _, container = _probe_movie(_review_media_tools()[1], delivery)
        assert is_delivery_mov(movie, container)
        assert owner.parameter_output_values[DRAFT_OUTPUT] == DRAFT_ID
        checkpoint = owner.get_parameter_value(CHECKPOINT)
        assert checkpoint["generation_id"] == GENERATION_ID and checkpoint["status"] == "succeeded"
        assert owner._generation_recovery_state()["task_id"] == ""

        owner.set_parameter_value(route, "Griptape Cloud")
        await owner._refresh_async()
        assert status_read.await_args.args[0] == GENERATION_ID
        assert client.post.await_count == 1

        owner.set_parameter_value(route, BYTEPLUS_USE_TOKEN)
        try:
            owner.set_parameter_value("mode", "Final")
        except ValueError as error:
            assert str(error) == hmb.ONLY_DRAFT_FINAL_DISABLED
        else:
            raise AssertionError("Only exposed BytePlus Final after completing a Draft")
        assert owner.get_parameter_value("mode") == "Draft"
        assert owner.parameter_output_values[DRAFT_OUTPUT] == DRAFT_ID
        assert client.post.await_count == 1

        from HMB_Seedance_Execution_Mode_Host_Regression import CHANNEL, PUBLISHER, SHOTS, catalog

        created_source = send(engine, CreateNodeRequest(node_type="HMBImageAssetLibrary",
            specific_library_name="HMB_GP_Production", node_name="Offline image publisher",
            initial_setup=True, create_error_proxy_on_failure=False))
        source = engine.node_manager.get_node_by_name(created_source.node_name)
        bound_shots = [dict(row, name=f"e001_s{row['number']:03d}") for row in SHOTS]
        image_state = images._default_state()
        image_state[images.WIDGET_RUNTIME_LEASE_KEY] = source._hmb_widget_runtime_lease
        image_state["shot_routing"].update(channel_uuid=CHANNEL, publisher_instance_uuid=PUBLISHER, generation=1,
            shots=[dict(row, selected_source_uids=[]) for row in bound_shots], active_shot_uuid=bound_shots[0]["shot_uuid"])
        send(engine, SetParameterValueRequest(node_name=source.name, parameter_name=images.WIDGET_STATE_PARAMETER,
            value=json.dumps(image_state), initial_setup=True))
        source._hmb_initial_catalog_scan_pending = False
        owner._hmb_reconcile_shot_routing(catalog(hmb, shots=bound_shots))
        shot_uuid = bound_shots[0]["shot_uuid"]
        with patch.object(owner, "_capture_imageasset_project_selection", return_value={
            "project": {"project_id": "superwings12"}
        }):
            owner._hmb_commit_seedance_mode(shot_uuid)
        owner._apply_seedance_shot_selection(shot_uuid, fallback_to_available=False)
        assert owner._hmb_seedance_execution_mode() == "shot"
        # A fresh bound page must not consume the Only page's personal
        # submission, checkpoint or upload settings. Configure its own Final.
        assert owner.get_parameter_value("task") == hmb.TASK_REFERENCE_TO_VIDEO
        assert owner.get_parameter_value(route) == "Volcengine TOS"
        assert not owner.get_parameter_value(CHECKPOINT).get("generation_id")
        assert not owner.get_parameter_value(DRAFT_INPUT)
        owner.set_parameter_value(route, BYTEPLUS_USE_TOKEN)
        owner.set_parameter_value("return_last_frame", True)
        set_test_shot_code(owner, hmb)
        # Before a connected Agent has run, the Standard node must accept
        # the task verb for validation only, even with stale previous text.
        submitted = client.post.await_count
        for task, duration, verb, operation in (
            (hmb.TASK_VIDEO_EDITING, -1, "Edit", "edit"),
            (hmb.TASK_VIDEO_EXTENSION, 4, "Extend", "extend"),
        ):
            bound = {
                **params, "_hmb_generation_mode": "shot", "task": task, "duration": duration,
                "input_mode": hmb.TASK_INPUT_MODES[task], "ratio": "adaptive",
                "reference_images": [], "reference_audio": [], "video_references": values["reference_videos"],
            }
            with patch.object(owner, "_get_parameters", return_value=bound), \
                    patch.object(owner, "_resolve_exact_shot_generation_inputs", side_effect=lambda p: p), \
                    patch.object(owner, "_has_incoming_parameter_connection", side_effect=lambda key: key == "prompt"), \
                    patch.object(owner, "_manual_agent_prompt_source", return_value=object()) as agent:
                for previous in ("", "An earlier scene."):
                    bound["prompt"] = previous
                    checked = owner._validate_local_render_preflight()
                    assert checked["prompt"] == f"{verb} the source video."
                    assert bound["prompt"] == previous
                agent.return_value = None
                assert owner._get_parameters_for_start_validation()["prompt"] == previous
                agent.return_value = object()
                bound[route] = "Volcengine TOS"
                assert owner._get_parameters_for_start_validation()["prompt"] == previous
            bound.update(prompt=f"{verb} @video1 in the garden.", local_video_upload_service=BYTEPLUS_USE_TOKEN)
            actual = stock_node(owner, owner._managed_stock_values(bound))
            actual._validate_parameters(actual._get_parameters())
            wire = await actual._build_payload()
            assert wire["omni_reference_task_type"] == operation
            assert bound["prompt"] in wire["content"][0]["text"]
            assert checked["prompt"] not in wire["content"][0]["text"]
        assert client.post.await_count == submitted
        owner.set_parameter_value("draft_action", hmb.DRAFT_ACTION_FINAL, initial_setup=True)
        assert owner.get_parameter_value("mode") == "Draft"
        assert owner.get_parameter_by_name("mode").ui_options["simple_dropdown"] == ["Normal", "Draft"]
        owner.set_parameter_value(DRAFT_INPUT, DRAFT_ID)
        final = stock_node(owner, owner._managed_stock_values(owner._get_parameters()))
        final_wire = await final._build_payload()
        assert final_wire["content"] == [{"type": "draft_task", "draft_task": {"id": DRAFT_ID}}]
        assert final_wire["return_last_frame"] is True
        owner.set_parameter_value(DRAFT_INPUT, "job-" + "a" * 32)
        try:
            owner._managed_stock_values(owner._get_parameters())
        except ValueError as error:
            assert "provider Draft Task ID" in str(error)
        else:
            raise AssertionError("A company Broker Draft ID must not reach BytePlus")

        owner.set_parameter_value(DRAFT_INPUT, DRAFT_ID)
        client.post.return_value = response(503, {})
        await owner.aprocess()
        assert client.post.await_count == 2, owner.parameter_output_values.get("result_details")
        assert owner.get_parameter_value(CHECKPOINT)["status"] == "submission_unknown"
        await owner.aprocess()
        assert client.post.await_count == 2
        print("BytePlus SDK selection, all five Draft tasks, Only block, bound Final, same-ID retrieval, and ambiguity guard passed")


if __name__ == "__main__":
    from griptape_nodes.retained_mode.engine import engine_scope

    with TemporaryDirectory(prefix="hmb-byteplus-offline-") as folder, ExitStack() as guards:
        local = Path(folder)
        env = {key: str(local / key) for key in (
            "LOCALAPPDATA", "APPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
            "GTN_ENGINE_CONFIG_DIR", "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR", "GTN_CONFIG_WORKSPACE_DIRECTORY",
            "HMB_IMAGE_PROJECTS_ROOT",
        )}
        for folder in env.values():
            Path(folder).mkdir()
        guards.enter_context(patch.dict(os.environ, env))
        os.chdir(local)
        logging.disable(logging.CRITICAL)
        try:
            with asyncio.Runner() as runner:
                runner.get_loop()
                guards.enter_context(patch.object(socket.socket, "connect", deny))
                guards.enter_context(patch.object(socket.socket, "connect_ex", deny))
                guards.enter_context(patch.object(socket, "create_connection", deny))
                with engine_scope() as engine:
                    runner.run(exercise(engine))
        finally:
            logging.shutdown()
            os.chdir(ROOT)
