"""A slow original must not delay the native Loader creation event."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import threading
from time import perf_counter
from unittest.mock import patch

from hmb_host_workflow import scoped_fixture_workflow

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


async def wait_for(predicate):
    async with asyncio.timeout(8):
        while not predicate():
            await asyncio.sleep(0.005)


async def test_canvas_load(root: Path):
    from griptape.artifacts import ImageUrlArtifact
    from griptape_nodes.exe_types.core_types import ParameterMode
    from griptape_nodes.exe_types.node_types import DataNode
    from griptape_nodes.exe_types.param_types.parameter_image import ParameterImage
    from griptape_nodes.exe_types.param_types.parameter_string import ParameterString
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.engine import engine_scope
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest, DeleteNodeRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    from PIL import Image

    import HMBImageAssetLibrary as image
    from HMBImageLoader import HMBImageLoader, IMAGE_LOADER_SOURCE
    from _hmb_fixture_sdk import register_fixture_node

    mapped = os.environ.get("HMB_TEST_CANVAS_P_ORIGINAL", "")
    if mapped:
        catalog = Path("P:/projects")
        photo = Path(mapped)
        assert photo.drive.upper() == "P:" and photo.is_relative_to(catalog) and photo.is_file(), photo
        project = next(folder for folder in photo.parents if folder.name.casefold() == "ai_ct_image")
    else:
        catalog = root / "projects"
        project = catalog / "TestShow" / "Ai_Ct_image"
        folder = project / "Concept"
        folder.mkdir(parents=True)
        photo = folder / "Pilot.png"
        Image.new("RGB", (16, 9), "blue").save(photo)
    project_id = project.parent.name.casefold()
    relative_photo = photo.relative_to(project).as_posix()
    missing = photo.with_name("hmb_async_canvas_missing_fixture.png")
    assert not missing.exists()
    paths = {"ready": relative_photo, "deleted": relative_photo, "missing": missing.relative_to(project).as_posix()}
    original_sha256 = hashlib.sha256(photo.read_bytes()).hexdigest()

    with engine_scope() as engine, scoped_fixture_workflow(engine, "Async Loader Fixture"):
        runtime = engine.current_workflow()
        engine.event_manager.initialize_queue()
        schema = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_bytes())
        library = LibraryRegistry.generate_new_library(schema)
        for cls in (image.HMBImageAssetLibrary, HMBImageLoader):
            row = next(row for row in schema.nodes if row.class_name == cls.__name__)
            library.register_lazy_node_type(cls.__name__, row.metadata, lambda node_cls=cls: node_cls)

        def send(request):
            result = runtime.handle_request(request)
            assert result.succeeded(), result.result_details
            return result

        with patch.object(image._hmb_shot_routing, "schedule_post_registration_reconcile"):
            created = send(CreateNodeRequest(node_type=image.HMBImageAssetLibrary.__name__,
                specific_library_name=schema.name, create_error_proxy_on_failure=False, broadcast_result=False))
        asset_node = runtime.objects.get(created.node_name)
        rows = [{"asset_library_id": image._asset_library_id(project_id, rel), "relative_path": rel,
                 "source_uid": f"project:{image._asset_library_id(project_id, rel)}", "source_kind": "project",
                 "asset_id": Path(rel).stem, "image_name": Path(rel).stem,
                 "path": (project / rel).as_posix(), "registered": True,
                 "media_signature": "2" * 64} for rel in set(paths.values())]
        state = json.loads(asset_node._hmb_last_accepted_widget_state)
        state.update(project_root=project.as_posix(), project_id=project_id, catalog_root=catalog.as_posix(),
                     assets=rows)
        asset_node._accept_normalized_widget_state_baseline(image._normalize_state(state))
        untouched = asset_node._hmb_last_accepted_widget_state

        driver = engine.static_files_manager.storage_driver
        thumbnail = Path(driver.workspace_directory) / ("1" * 64 + ".webp")
        Image.new("RGB", (8, 4), "blue").save(thumbnail)
        preview_url = driver.create_signed_download_url(thumbnail)
        image._remember_thumbnail_url("2" * 64, preview_url)

        regular_resolve = image.resolve_image_asset_canvas_original
        report = []
        with patch.object(image, "PRODUCTION_PROJECTS_ROOT", catalog.as_posix()):
            for index, (case, relative) in enumerate(paths.items(), start=1):
                entered = threading.Event()
                release = threading.Event()

                def slow_during_drop(*reference):
                    entered.set()
                    assert release.wait(5), "Network verification ran before the Loader was visible"
                    return regular_resolve(*reference)

                ticket = f"hmb-image-canvas-drop-{index:032x}"
                command = {"schema": image.IMAGE_ASSET_CANVAS_LOAD_SCHEMA,
                    image.WIDGET_RUNTIME_LEASE_KEY: asset_node._hmb_widget_runtime_lease,
                    "asset_library_id": image._asset_library_id(project_id, relative),
                    "x": 90 + index, "y": 150, "drop_selection": ticket}
                request = SetParameterValueRequest(node_name=asset_node.name,
                    parameter_name=image.THUMBNAIL_PATCH_PARAMETER, value=json.dumps(command), broadcast_result=False)
                before = set(runtime.nodes.name_to_parent_flow_name)
                with patch.object(image, "resolve_image_asset_canvas_original", side_effect=slow_during_drop):
                    started = perf_counter()
                    send(request)
                    elapsed = (perf_counter() - started) * 1000
                    name, = set(runtime.nodes.name_to_parent_flow_name) - before
                    loader = runtime.objects.get(name)
                    try:
                        assert json.loads(loader.get_parameter_value("HMB_IMAGE_LOADER_UI"))["url"] == preview_url
                        assert json.loads(loader.get_parameter_value("HMB_IMAGE_LOADER_UI"))["state"] == "loading"
                        assert loader.get_parameter_value("IMAGE_OUT") is None
                        assert loader.get_parameter_value("path") is None
                        events = []
                        while not engine.event_manager.event_queue.empty():
                            events.append(engine.event_manager.event_queue.get_nowait())
                        opened, = [ev for ev in events if hasattr(ev, "get_request")
                                   and getattr(ev.get_request(), "request_id", None) == ticket]
                        assert opened.wrapped_event.open_workflow_id == runtime.workflow_id
                        assert opened.wrapped_event.result.node_name == name
                        await wait_for(entered.is_set)
                        if case == "ready":
                            saved = send(SerializeFlowToCommandsRequest(
                                flow_name=runtime.context.get_current_flow().name, include_create_flow_command=True))
                            pending_source = loader.get_parameter_value(IMAGE_LOADER_SOURCE)
                            assert pending_source.startswith("hmb-catalog-image-v1:")
                            assert pending_source in str(saved.serialized_flow_commands)
                            sink = DataNode(name="Pending Loader Sink")
                            sink.add_parameter(ParameterImage(name="image", allowed_modes={ParameterMode.INPUT}))
                            sink.add_parameter(ParameterString(name="path", allowed_modes={ParameterMode.INPUT}))
                            register_fixture_node(engine, runtime.context.get_current_flow(), sink)
                            for output, target in (("IMAGE_OUT", "image"), ("path", "path")):
                                send(CreateConnectionRequest(source_node_name=name, source_parameter_name=output,
                                    target_node_name=sink.name, target_parameter_name=target, broadcast_result=False))
                            assert not sink.get_parameter_value("image") and not sink.get_parameter_value("path")
                        elif case == "deleted":
                            send(DeleteNodeRequest(node_name=name, broadcast_result=False))
                    finally:
                        release.set()

                    if case == "deleted":
                        await asyncio.sleep(0.1)
                        assert runtime.objects.get(name) is None
                    else:
                        await wait_for(lambda: json.loads(loader.get_parameter_value("HMB_IMAGE_LOADER_UI"))["state"] != "loading")
                        if case == "ready":
                            assert loader.get_parameter_value(IMAGE_LOADER_SOURCE) == pending_source
                            assert Path(loader.get_parameter_value("path")).samefile(photo)
                            output = loader.get_parameter_value("IMAGE_OUT")
                            assert isinstance(output, ImageUrlArtifact) and Path(output.value).samefile(photo)
                            downstream = sink.get_parameter_value("image")
                            assert isinstance(downstream, ImageUrlArtifact) and Path(downstream.value).samefile(photo)
                            assert Path(sink.get_parameter_value("path")).samefile(photo)
                            replay = send(CreateNodeRequest(node_type=HMBImageLoader.__name__,
                                specific_library_name=schema.name, create_error_proxy_on_failure=False, broadcast_result=False))
                            send(SetParameterValueRequest(node_name=replay.node_name, parameter_name=IMAGE_LOADER_SOURCE,
                                value=pending_source, broadcast_result=False))
                            assert Path(runtime.objects.get(replay.node_name).get_parameter_value("path")).samefile(photo)
                        else:
                            assert json.loads(loader.get_parameter_value("HMB_IMAGE_LOADER_UI"))["state"] == "missing"
                            assert loader.get_parameter_value("IMAGE_OUT") is None
                    assert asset_node._hmb_last_accepted_widget_state == untouched
                    report.append({"case": case, "native_create_ms": round(elapsed, 2)})

            # The native workflow replays saved plain paths too. Keep the first
            # original suspended while a second drop and its outputs complete.
            reopened = send(CreateNodeRequest(node_type=HMBImageLoader.__name__,
                specific_library_name=schema.name, create_error_proxy_on_failure=False, broadcast_result=False))
            restored = runtime.objects.get(reopened.node_name)
            restore_entered, finish_restore = threading.Event(), threading.Event()
            regular_read = HMBImageLoader._read_original
            restored_reads = []

            def slow_saved_original(node, source):
                if node is restored and source == str(photo):
                    restored_reads.append(source)
                    restore_entered.set()
                    assert finish_restore.wait(5), "Saved image blocked the engine's request loop"
                return regular_read(node, source)

            restored_sink = DataNode(name="Restored Loader Sink")
            restored_sink.add_parameter(ParameterString(name="path", allowed_modes={ParameterMode.INPUT}))
            register_fixture_node(engine, runtime.context.get_current_flow(), restored_sink)
            send(CreateConnectionRequest(source_node_name=restored.name, source_parameter_name="path",
                target_node_name=restored_sink.name, target_parameter_name="path", broadcast_result=False))
            with patch.object(HMBImageLoader, "_read_original", slow_saved_original):
                try:
                    started = perf_counter()
                    send(SetParameterValueRequest(node_name=restored.name, parameter_name=IMAGE_LOADER_SOURCE,
                        value=str(photo), initial_setup=True, broadcast_result=False))
                    replay_ms = (perf_counter() - started) * 1000
                    await wait_for(restore_entered.is_set)
                    assert json.loads(restored.get_parameter_value("HMB_IMAGE_LOADER_UI"))["state"] == "loading"
                    assert not restored_sink.get_parameter_value("path")
                    generation, loading = restored.canvas_source_state()
                    assert loading == "loading"
                    canceled_wait = asyncio.create_task(restored.wait_for_canvas_source(generation))
                    run_while_loading = asyncio.create_task(restored.aprocess())
                    await asyncio.sleep(0)
                    canceled_wait.cancel()
                    try:
                        await canceled_wait
                    except asyncio.CancelledError:
                        pass
                    before = set(runtime.nodes.name_to_parent_flow_name)
                    command = {"schema": image.IMAGE_ASSET_CANVAS_LOAD_SCHEMA,
                        image.WIDGET_RUNTIME_LEASE_KEY: asset_node._hmb_widget_runtime_lease,
                        "asset_library_id": image._asset_library_id(project_id, relative_photo),
                        "x": 250, "y": 200, "drop_selection": "hmb-image-canvas-drop-" + "d" * 32}
                    started = perf_counter()
                    send(SetParameterValueRequest(node_name=asset_node.name,
                        parameter_name=image.THUMBNAIL_PATCH_PARAMETER, value=json.dumps(command),
                        broadcast_result=False))
                    drop_ms = (perf_counter() - started) * 1000
                    name, = set(runtime.nodes.name_to_parent_flow_name) - before
                    newest = runtime.objects.get(name)
                    assert json.loads(newest.get_parameter_value("HMB_IMAGE_LOADER_UI"))["state"] == "loading"
                    await wait_for(lambda: newest.get_parameter_value("path") is not None)
                    assert Path(newest.get_parameter_value("path")).samefile(photo)
                    assert not restored_sink.get_parameter_value("path")
                finally:
                    finish_restore.set()
                await asyncio.wait_for(run_while_loading, timeout=5)
                await wait_for(lambda: bool(restored_sink.get_parameter_value("path")))
                assert Path(restored_sink.get_parameter_value("path")).samefile(photo)
                assert restored.get_parameter_value(IMAGE_LOADER_SOURCE) == str(photo)
                assert restored.canvas_source_state() == (generation, "ready")
                assert restored_reads == [str(photo)]
                report.append({"case": "new_drop_during_saved_read", "native_create_ms": round(drop_ms, 2),
                    "saved_assignment_ms": round(replay_ms, 2)})
        assert hashlib.sha256(photo.read_bytes()).hexdigest() == original_sha256
        print(json.dumps({"ready": True, "native_create_before_file_read": True, "cases": report,
                          "original_sha256": original_sha256, "mapped_drive": bool(mapped)}))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="hmb-image-drop-async-") as workspace:
        root = Path(workspace)
        for key in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME",
                    "GTN_ENGINE_CONFIG_DIR", "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR", "GTN_CONFIG_WORKSPACE_DIRECTORY"):
            directory = root / key
            directory.mkdir()
            os.environ[key] = str(directory)
        try:
            asyncio.run(test_canvas_load(root))
        finally:
            # Release the SDK's log handle before removing this test profile on Windows.
            logging.shutdown()
