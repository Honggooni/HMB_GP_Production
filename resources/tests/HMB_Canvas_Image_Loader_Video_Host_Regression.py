"""Native SDK canvas drop to HMB video-reference preparation without a generation."""

from __future__ import annotations

import asyncio
import base64
from contextlib import ExitStack
import hashlib
import json
import logging
import os
from pathlib import Path
import socket
import sys
from tempfile import mkdtemp
from unittest.mock import patch


REPO = Path(__file__).resolve().parents[2]
RUNTIME = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", REPO)).resolve(strict=True)
STANDARD = Path(os.environ.get("HMB_GRIPTAPE_STANDARD_LIBRARY_PATH",
                            Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard"))
sys.path[:0] = [str(RUNTIME), str(REPO / "resources" / "tests"), str(STANDARD)]
PROFILE = Path(mkdtemp(prefix="hmb-video-canvas-loader-"))
for key in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
            "GTN_ENGINE_CONFIG_DIR", "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR", "GTN_CONFIG_WORKSPACE_DIRECTORY"):
    folder = PROFILE / key
    folder.mkdir()
    os.environ[key] = str(folder)


async def exercise(engine):
    import HMBImageAssetLibrary as assets
    import HMBImageLoader as loader_module
    import HMBSeedanceGeneration as video
    from HMB_Seedance_Execution_Mode_Host_Regression import register, select, send
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.parameter_events import AddParameterToNodeRequest, SetParameterValueRequest
    from PIL import Image

    assert Path(video.__file__).resolve().parent == RUNTIME
    schema = register(engine, {"HMBImageAssetLibrary": assets, "HMBImageLoader": loader_module,
                               "HMBSeedanceGeneration": video})
    kling_available = hasattr(video.HMBSeedanceGeneration, "_local_kling_stock_values")
    if kling_available:
        from griptape_nodes_library.video.kling_omni_video_generation import KlingOmniVideoGeneration

        standard = LibrarySchema.model_validate_json((STANDARD / "griptape_nodes_library.json").read_bytes())
        native_library = LibraryRegistry.generate_new_library(standard)
        definition = next(item for item in standard.nodes if item.class_name == "KlingOmniVideoGeneration")
        native_library.register_lazy_node_type(definition.class_name, definition.metadata, lambda: KlingOmniVideoGeneration)
    engine.event_manager.initialize_queue()
    opened = send(engine, EnsureWorkflowAndFlowRequest(flow_name="Private Canvas Video"))
    workflow = engine.open_workflows.get(opened.workflow_id)
    projects = PROFILE / "projects"
    catalog = projects / "superwings12" / "Ai_Ct_image"
    catalog.mkdir(parents=True)
    originals = {}
    for name, color in (("Primary.png", "red"), ("Dropped.png", "green"), ("Unregistered.png", "blue")):
        file = catalog / name
        Image.new("RGB", (320, 320), color).save(file)
        originals[name] = file
        if name != "Unregistered.png":
            assets._write_asset_manifest_record(catalog, {"path": name, "asset_id": file.stem,
                "image_name": file.stem, "image_main_type": "Character", "image_sub_type": "Full Appearance"})

    def create(kind, name):
        created = send(engine, CreateNodeRequest(node_type=kind, specific_library_name=schema.name,
                                                  node_name=name, create_error_proxy_on_failure=False))
        return workflow.objects.get(created.node_name)

    def edge(source, port, target, slot):
        send(engine, CreateConnectionRequest(source_node_name=source.name, source_parameter_name=port,
                                              target_node_name=target.name, target_parameter_name=slot))

    def wire_loader(loader, port, target):
        slot = send(engine, AddParameterToNodeRequest(node_name=target.name,
                    parent_container_name="reference_images")).parameter_name
        edge(loader, port, target, slot)
        return slot

    def model(slot, name):
        node = create("HMBSeedanceGeneration", name)
        for key, value in {"task": video.TASK_REFERENCE_TO_VIDEO, "prompt": "Use the selected originals.",
                           "duration": 4, "ratio": "16:9", "resolution": "480p",
                           video.ONLY_PROJECT_PARAMETER: "superwings12"}.items():
            node.set_parameter_value(key, value, initial_setup=True)
        if slot:
            select(engine, video, node)
        return node

    with (engine.bind_workflow(workflow), patch.multiple(assets, DEFAULT_PROJECTS_ROOT=projects,
          PRODUCTION_PROJECTS_ROOT=projects.as_posix()),
          patch.object(assets.HMBImageAssetLibrary, "_schedule_catalog_scan", return_value=False)):
        source = create("HMBImageAssetLibrary", "Private registered catalog")
        state = assets._load_project_catalog(projects, {})
        if not state["project_root"]:
            state = assets._select_catalog_project(state, state["projects"][0]["path"])
        index = {Path(row["relative_path"]).name: row["asset_library_id"] for row in state["assets"]}
        assert set(index) == set(originals), index
        shot_route = state["shot_routing"]
        shot = shot_route["shots"][0]
        shot["selected_source_uids"] = [f"project:{index['Primary.png']}"]
        for item in state["assets"]:
            item["selected"] = item["asset_id"] == "Primary"
            item["selection_order"] = 1 if item["selected"] else 0
        normalized = assets._normalize_state(state)
        source._hmb_initial_catalog_scan_pending = False
        source._hmb_hydration_adopted = True
        source._sync_output(normalized, force=True)
        source._publish_state(normalized)
        source._accept_normalized_widget_state_baseline(normalized)

        async def drop(name):
            before = set(workflow.nodes.name_to_parent_flow_name)
            command = {"schema": assets.IMAGE_ASSET_CANVAS_LOAD_SCHEMA,
                       assets.WIDGET_RUNTIME_LEASE_KEY: source._hmb_widget_runtime_lease,
                       "asset_library_id": index[name], "x": 120, "y": 230}
            send(engine, SetParameterValueRequest(node_name=source.name, parameter_name=assets.THUMBNAIL_PATCH_PARAMETER,
                                                  value=json.dumps(command)))
            loader_name, = set(workflow.nodes.name_to_parent_flow_name) - before
            loader = workflow.objects.get(loader_name)
            async with asyncio.timeout(8):
                while loader.canvas_source_state()[1] == "loading":
                    await asyncio.sleep(.01)
            assert loader.canvas_source_state()[1] in {"ready", "preview_unavailable"}
            assert Path(loader.parameter_output_values["path"]) == originals[name]
            assert Path(loader.parameter_output_values["IMAGE_OUT"].value) == originals[name]
            return loader

        dropped = await drop("Dropped.png")
        unauthorized = await drop("Unregistered.png")
        personal = PROFILE / "Generated.png"
        Image.new("RGB", (320, 320), "yellow").save(personal)
        personal_loader = create("HMBImageLoader", "Personal generated image")
        personal_loader.set_parameter_value(loader_module.IMAGE_LOADER_SOURCE, str(personal))
        hashes = {key: hashlib.sha256(path.read_bytes()).hexdigest() for key, path in originals.items()}
        for port in ("IMAGE_OUT", "path"):
            only = model(True, f"Only {port}")
            slot = wire_loader(dropped, port, only)
            await only._await_connected_hmb_image_loaders()
            if port == "path":
                # A real HMB path must not trigger lazy loading the unrelated
                # Standard LoadImage when replaying an Only-mode workflow.
                with patch.object(LibraryRegistry, "get_library", wraps=LibraryRegistry.get_library) as lookup:
                    assert only._only_native_path_loader(slot, "LoadImage") is None
                    native_binding = only._only_reference_image_loader(
                        {"_hmb_generation_mode": "only", video.TASK_PARAMETER: video.TASK_REFERENCE_TO_VIDEO},
                        1, str(originals["Dropped.png"]), ports=("path",))
                    assert native_binding is None
                    assert all(call.args != ("Griptape Nodes Library",) for call in lookup.call_args_list)
            resolved = only._resolve_exact_shot_generation_inputs(only._get_parameters())
            admitted = only._registered_image_inputs(resolved)
            assert admitted["reference_images"] == [str(originals["Dropped.png"])]

            shot_node = model(False, f"Shot {port}")
            edge(source, "SHOT_ASSET_OUT", shot_node, video.SHOT_ASSET_INPUT_PARAMETER)
            current_catalog = source._hmb_shot_routing_catalog()
            shot_node._hmb_reconcile_shot_routing(current_catalog)
            select(engine, video, shot_node, current_catalog["shots"][0]["shot_uuid"],
                   channel=current_catalog["channel_uuid"])
            assert shot_node._hmb_seedance_execution_mode() == "shot"
            wire_loader(dropped, port, shot_node)
            wire_loader(personal_loader, port, shot_node)
            resolved = shot_node._resolve_exact_shot_generation_inputs(shot_node._get_parameters())
            prepared = [Path(path) for path in resolved["reference_images"]]
            assert prepared == [originals["Primary.png"], originals["Dropped.png"]], prepared
            assert [hashlib.sha256(path.read_bytes()).hexdigest() for path in prepared] == [
                hashes["Primary.png"], hashes["Dropped.png"]]
            ready = shot_node._registered_image_inputs(resolved)
            ready["local_video_upload_service"] = video.LOCAL_VIDEO_UPLOAD_GRIPTAPE
            with patch.object(shot_node, "_upload_cloud_reference_bytes", side_effect=[
                    "https://offline.invalid/primary.png", "https://offline.invalid/dropped.png"]) as upload:
                shot_node._prepare_video_references_for_run(ready, cloud_driver=object())
            assert [(call.args[1], call.args[2]) for call in upload.call_args_list] == [
                (path.read_bytes(), path.name) for path in prepared]

            if kling_available:
                from _hmb_kling_native import stock_node
                from griptape_nodes.exe_types.param_components.artifact_url import public_artifact_url_parameter

                shot_node.set_parameter_value("model_id", "Kling 4.0")
                shot_node.set_parameter_value("resolution", "720p")
                kling_resolved = shot_node._resolve_exact_shot_generation_inputs(shot_node._get_parameters())
                settings = shot_node._local_kling_stock_values(kling_resolved)
                with patch.object(public_artifact_url_parameter, "resolve_cloud_credential", return_value="fixture-token"):
                    native = stock_node(shot_node, settings)
                payload = await native._build_payload()
                references = [row for row in payload["contents"] if row["type"] == "refer_image"]
                assert [row["id"] for row in references] == ["image_1", "image_2"]
                assert [base64.b64decode(row["url"]) for row in references] == [path.read_bytes() for path in prepared]
                await verify_kling_stock_request(native, payload)

            wire_loader(unauthorized, port, shot_node)
            try:
                shot_node._resolve_exact_shot_generation_inputs(shot_node._get_parameters())
            except ValueError as error:
                assert "원본" in str(error), str(error)
            else:
                raise AssertionError("An unregistered catalog card must not authorize a video reference")
            select(engine, video, shot_node)
    print(json.dumps({"image_and_path_ports": True, "only_and_shot": True, "original_bytes": True,
                      "seedance_upload_original_bytes": True, "kling_native_original_bytes": kling_available,
                      "kling_stock_post_bytes_equal": kling_available, "kling_413_is_not_resubmitted": kling_available,
                      "unregistered_rejected": True, "personal_loader_exclusion_unchanged": True, "real_generations": 0}))


def deny(*args, **kwargs):
    raise AssertionError("External access is forbidden for the SDK reference fixture")


async def verify_kling_stock_request(native, payload):
    import httpx
    import _hmb_kling_native as kling
    from griptape_nodes_library.media import public_urls
    from griptape_nodes_library.proxy import griptape_proxy_node as proxy

    posts = []
    generation_id = "58fdd25b-9202-4d22-9e49-cd03111c87c2"
    model = native._get_api_model_id()
    client_type = httpx.AsyncClient

    def transport(request):
        assert request.method == "POST"
        posts.append((request.url.path, request.content, request.headers["Authorization"]))
        if len(posts) == 3:
            return httpx.Response(413, json={"detail": "Request too large"})
        return httpx.Response(200, json={"generation_id": generation_id})

    def client():
        return client_type(transport=httpx.MockTransport(transport), trust_env=False)

    async def submit_once():
        return await native._submit_generation(payload, {"Authorization": "Bearer offline"}, model)

    async def no_reupload(*args, **kwargs):
        raise AssertionError("HMB must leave stock reference encoding in the POST body")

    marks = []
    with (patch.object(proxy.httpx, "AsyncClient", side_effect=client),
          # Exercise the obsolete oversize trigger without allocating a 100MB fixture.
          patch.object(kling, "_KLING_REQUEST_LIMIT", 1, create=True),
          patch.object(public_urls.PublicListItemUrl, "aget_public_url_for_parameter", new=no_reupload),
          patch.object(native, "aprocess", new=submit_once)):
        assert await submit_once() == generation_id
        await kling.run_stock(native, lambda state, job: marks.append((state, job)), progress=lambda *_: None)
        try:
            await kling.run_stock(native, lambda state, job: marks.append((state, job)), progress=lambda *_: None)
        except proxy.GenerationSubmitError as error:
            assert error.__cause__.response.status_code == 413
        else:
            raise AssertionError("An explicit Kling HTTP 413 must reach the caller")
    assert len(posts) == 3 and posts[0] == posts[1] == posts[2]
    assert posts[0][0].endswith("/models/" + model) and json.loads(posts[0][1]) == payload
    assert marks == [("submitting", ""), ("queued", generation_id), ("submitting", ""), ("failed", "")], marks


if __name__ == "__main__":
    from griptape_nodes.retained_mode.engine import engine_scope

    logging.disable(logging.CRITICAL)
    original_connect = socket.socket.connect

    def socketpair_only(sock, address):
        caller = sys._getframe(1)
        if caller.f_code.co_name == "_fallback_socketpair" and address[0] in {"127.0.0.1", "::1"}:
            return original_connect(sock, address)
        return deny(sock, address)

    with ExitStack() as guards:
        guards.enter_context(patch.object(socket.socket, "connect", socketpair_only))
        guards.enter_context(patch.object(socket.socket, "connect_ex", deny))
        guards.enter_context(patch.object(socket, "create_connection", deny))
        guards.enter_context(patch.object(socket, "getaddrinfo", deny))
        with engine_scope() as engine:
            asyncio.run(exercise(engine))
