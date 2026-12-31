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
import subprocess
import sys
from tempfile import mkdtemp
from unittest.mock import AsyncMock, patch
import wave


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
    import HMBImageGeneration as image_generation
    import HMBImageLoader as loader_module
    import HMBVideoPickerLibrary as picker
    import HMBSeedanceGeneration as video
    import HMBSoundLibrary as sound_library
    from HMB_Seedance_Execution_Mode_Host_Regression import (
        production_code_request, register, select, send, set_production_code,
    )
    from _hmb_node_controls import GENERATED_IMAGE_ORIGIN, PICKER_SNAPSHOT_ORIGIN
    from _hmb_video_tools import _find_ffmpeg
    from griptape.artifacts import VideoUrlArtifact
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.flow_events import CreateFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.parameter_events import AddParameterToNodeRequest, SetParameterValueRequest
    from PIL import Image

    assert Path(video.__file__).resolve().parent == RUNTIME
    assert Path(image_generation.__file__).resolve().parent == RUNTIME
    assert Path(sound_library.__file__).resolve().parent == RUNTIME
    schema = register(engine, {"HMBImageAssetLibrary": assets, "HMBImageGeneration": image_generation,
                               "HMBImageLoader": loader_module,
                               "HMBVideoPickerLibrary": picker,
                               "HMBSoundLibrary": sound_library,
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

    def create(kind, name, *, flow=None):
        created = send(engine, CreateNodeRequest(node_type=kind, specific_library_name=schema.name,
                                                  node_name=name, override_parent_flow_name=flow,
                                                  create_error_proxy_on_failure=False))
        return workflow.objects.get(created.node_name)

    def edge(source, port, target, slot):
        send(engine, CreateConnectionRequest(source_node_name=source.name, source_parameter_name=port,
                                              target_node_name=target.name, target_parameter_name=slot))

    def wire_loader(loader, port, target):
        slot = send(engine, AddParameterToNodeRequest(node_name=target.name,
                    parent_container_name="reference_images")).parameter_name
        edge(loader, port, target, slot)
        return slot

    def model(slot, name, *, flow=None):
        node = create("HMBSeedanceGeneration", name, flow=flow)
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
        # Keep the standalone Sound selection independent of the Shot catalog below.
        sound_flow = send(engine, CreateFlowRequest(parent_flow_name=opened.flow_name,
                          flow_name="Only audio inputs", set_as_new_context=False)).flow_name
        sounds = create("HMBSoundLibrary", "Direct sounds", flow=sound_flow)
        only = model(True, "Only audio receiver", flow=sound_flow)
        edge(sounds, "SHOT_SOUND_OUT", only, video.SHOT_SOUND_INPUT_PARAMETER)
        assert only._exact_incoming_source(video.SHOT_SOUND_INPUT_PARAMETER, "SHOT_SOUND_OUT") is sounds
        verify_only_sound_inputs(sounds, only, projects / "superwings12" / "Ai_Ct_audio")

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

        # Exercise the gallery's real load action, not a hand-built Loader with trusted metadata.
        generator = create("HMBImageGeneration", "Generated images")

        async def drop_generated(path, color):
            Image.new("RGB", (960, 540), color).save(path)
            data = path.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            generator._remember_checkpoint_images({"client_request_id": sha[:32], "saved_path": str(path)})
            before = set(workflow.nodes.name_to_parent_flow_name)
            action = {"schema": image_generation._GALLERY_ACTION_SCHEMA, "action": "load",
                      "image_id": generator._gallery_history()[0]["id"], "x": 220, "y": 285}
            send(engine, SetParameterValueRequest(node_name=generator.name, parameter_name=image_generation._IMAGE_GALLERY,
                                                  value=json.dumps(action)))
            loader_name, = set(workflow.nodes.name_to_parent_flow_name) - before
            loader = workflow.objects.get(loader_name)
            assert isinstance(loader, loader_module.HMBImageLoader)
            async with asyncio.timeout(8):
                while loader.canvas_source_state()[1] == "loading":
                    await asyncio.sleep(.01)
            assert loader.canvas_source_state()[1] in {"ready", "preview_unavailable"}
            assert Path(loader.parameter_output_values["path"]) == path
            assert Path(loader.parameter_output_values["IMAGE_OUT"].value) == path
            assert loader.metadata[GENERATED_IMAGE_ORIGIN] == {"file_name": path.name, "sha256": sha}
            return loader, data, sha

        jpeg = PROFILE / "Gallery.jpg"
        last_jpeg = PROFILE / "Last.jpeg"
        gallery_loader, pixels, digest = await drop_generated(jpeg, "#cf845c")
        last_loader, _, last_digest = await drop_generated(last_jpeg, "#047248")
        history = generator._gallery_history()
        metadata = gallery_loader.metadata
        generated = metadata[GENERATED_IMAGE_ORIGIN]
        unrelated = PROFILE / "unrelated" / jpeg.name
        unrelated.parent.mkdir()
        unrelated.write_bytes(pixels)
        # Even the same files in another Flow must not authorize a legacy Loader.
        foreign_flow = send(engine, CreateFlowRequest(parent_flow_name=opened.flow_name,
                            flow_name="Foreign gallery", set_as_new_context=False)).flow_name
        foreign = send(engine, CreateNodeRequest(node_type="HMBImageGeneration", specific_library_name=schema.name,
                       override_parent_flow_name=foreign_flow, node_name="Foreign images", create_error_proxy_on_failure=False))
        workflow.objects.get(foreign.node_name)._store_gallery_history(history, "", set())
        movie = PROFILE / "Edit.mp4"
        subprocess.run([_find_ffmpeg(), "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=navy:s=960x540:r=24:d=4", "-c:v", "libx264", "-preset", "ultrafast",
                        str(movie)], check=True)

        async def gallery_only(port, task, mode, resolution):
            node = model(True, f"Gallery {task} {mode} {port}")
            editing = task == video.TASK_VIDEO_EDITING
            frames = task == video.TASK_FIRST_LAST_FRAME
            for key, value in {"model_id": video.MODEL_NAME_SEEDANCE_2_5, "mode": mode, "task": task,
                               "resolution": resolution, "generate_audio": False}.items():
                node.set_parameter_value(key, value, initial_setup=True)
            if editing:
                code = production_code_request(video, node, "e202_s126c001-s127c001__")
                set_production_code(engine, video, node, code)
                node.set_parameter_value("ratio", "adaptive", initial_setup=True)
                node.set_parameter_value("duration", -1, initial_setup=True)
                node.set_parameter_value(video.VIDEO_REFERENCES_PARAMETER, [VideoUrlArtifact(str(movie))])
                await node._await_manual_reference_content()
                node._remember_completed_render({"render_input_sha256": node._render_authoring_digest()})
                assert node._matching_completed_render()
            if frames:
                edge(gallery_loader, port, node, "first_frame")
                edge(last_loader, port, node, "last_frame")
            else:
                wire_loader(gallery_loader, port, node)
            await node._await_manual_reference_content()
            if editing:
                assert not node._matching_completed_render()
                report = node._hmb_render_preflight_report()
                assert report["scope"] == "only" and report["ok"], report
            params = node._resolve_exact_shot_generation_inputs(node._get_parameters())
            assert params["_hmb_generation_mode"] == "only" and params["task"] == task
            assert params["model_id"] == video.SEEDANCE_2_5_MODEL_ID and params["resolution"] == resolution
            assert params["draft_action"] == video.STOCK_MODE_ACTIONS[mode]
            assert not node._hmb_only_image_source_issues(params)
            ready = node._registered_image_inputs(params)
            expected = {str(jpeg): digest}
            if frames:
                assert (ready["first_frame"], ready["last_frame"]) == (str(jpeg), str(last_jpeg))
                expected[str(last_jpeg)] = last_digest
            else:
                assert ready["reference_images"] == [str(jpeg)]
            assert ready["_hmb_only_restored_image_digests"] == expected
            if not editing:
                return

            def stage(bridge, *, entries, **kwargs):
                image, (slot, mime, clip) = entries
                assert image == ("image_urls", "image/jpeg", pixels)
                assert (slot, mime, clip.read_bytes()) == ("video_urls", "video/mp4", movie.read_bytes())
                return ["https://offline.invalid/edit.jpg", "https://offline.invalid/edit.mp4"]

            ready.update(_hmb_managed_tos_upload=True, _hmb_tos_reference_host="offline.invalid",
                         _hmb_cloud_reference_proof_v1=True)
            with patch("_hmb_managed_tos.stage_references", side_effect=stage) as staged:
                prepared = node._prepare_video_references_for_run(ready, managed_tos=(object(), "offline"))
                assert prepared["reference_images"] == ["https://offline.invalid/edit.jpg"]
                assert prepared["video_references"] == ["https://offline.invalid/edit.mp4"]
                try:
                    jpeg.write_bytes(pixels + b"changed")
                    assert node._hmb_only_image_source_issues(params)
                    try:
                        node._prepare_video_references_for_run(ready, managed_tos=(object(), "offline"))
                    except ValueError:
                        staged.assert_called_once()
                    else:
                        raise AssertionError("Generated image changed after admission")
                finally:
                    jpeg.write_bytes(pixels)

            # Missing legacy metadata can be recovered only by exact in-flow gallery history.
            # A malformed or mismatched marker must never fall through to that recovery.
            try:
                for bad in (None, dict(generated, file_name="other.jpg"), dict(generated, sha256="0" * 64)):
                    metadata[GENERATED_IMAGE_ORIGIN] = bad
                    assert node._hmb_only_image_source_issues(params)[0]["code"] == "only_image_source_unavailable"
                del metadata[GENERATED_IMAGE_ORIGIN]
                assert node._registered_image_inputs(params)["_hmb_only_restored_image_digests"] == {str(jpeg): digest}
                receipt = {"schema": image_generation._CHECKPOINT_SCHEMA, "client_request_id": digest[:32],
                           "task_id": "offline", "provider": "offline", "model_id": "fixture", "status": "succeeded",
                           "broker_url": "https://offline.invalid", "output_path": str(jpeg),
                           "saved_images": [{"index": 0, "path": str(jpeg), "sha256": "0" * 64}]}
                with patch.dict(generator.parameter_values, image_recovery=receipt):
                    assert node._hmb_only_image_source_issues(params)
                generator._store_gallery_history([dict(history[-1], path=str(unrelated))], "", set())
                assert node._hmb_only_image_source_issues(params)
                metadata[GENERATED_IMAGE_ORIGIN] = generated
                assert not node._hmb_only_image_source_issues(params)
            finally:
                metadata[GENERATED_IMAGE_ORIGIN] = generated
                generator._store_gallery_history(history, "", set())

        copy = projects / "superwings12/pipelines/shot/ai_shot/e201s003c002__/image/e201s003c002__snapshot_mask_f1_0123456789ab.png"
        copy.parent.mkdir(parents=True)
        Image.new("RGB", (320, 320), "green").save(copy)
        png = copy.read_bytes()
        snapshot = create("HMBImageLoader", "Picker mask copy")
        origin = {"project_id": "superwings12", "file_name": copy.name, "sha256": hashlib.sha256(png).hexdigest()}
        snapshot.metadata = {**(snapshot.metadata or {}), PICKER_SNAPSHOT_ORIGIN: origin}
        snapshot.set_parameter_value(loader_module.IMAGE_LOADER_SOURCE, str(copy))
        # Exercise the real Picker -> PNG -> native Loader -> Only path with
        # the same synthetic movie and a local Shot. No scene read or DCC.
        picker_node = create("HMBVideoPickerLibrary", "Paused movie")
        scene = copy.parent.parent / "source" / "test.mb"
        scene.parent.mkdir()
        scene.touch()
        signature = picker._video_thumbnail_signature(movie)
        preview_state = picker._append_video_asset({"scene_path": str(scene)}, {
            "video_uid": "edit", "video_path": str(movie), "video_url": movie.as_uri(),
            "thumbnail_source_signature": signature, "source_fps": 24,
            "decoded_frame_count": 96, "start_frame": 101, "end_frame": 196,
        }, defer_thumbnail=True)
        before = set(workflow.nodes.name_to_parent_flow_name)
        with (patch.object(picker, "PRODUCTION_PROJECTS_ROOT", projects.as_posix()),
              patch.object(picker, "_external_media_url", side_effect=lambda path: path.as_uri()),
              patch.object(picker_node, "_picker_state", return_value=preview_state),
              patch.dict(os.environ, FFMPEG_PATH=_find_ffmpeg())):
            picker_node._snapshot_to_loader({
                            "picker_shot_uuid": preview_state["active_picker_shot_uuid"],
                            "video_uid": "edit", "original": False, "channel_uuid": "", "bound_shot_uuid": "",
                            "paused": True, "time_us": 1250000, "duration_us": 4000000, "start_frame": 101,
                            "fps": 24, "source_signature": signature, "source_version": "", "x": 315, "y": 187,
                            "drop_selection": "hmb-image-canvas-drop-" + "a" * 32,
            }, preview_frame=True)
        preview_name, = set(workflow.nodes.name_to_parent_flow_name) - before
        preview = workflow.objects.get(preview_name)
        frame = copy.with_name("e201s003c002__snapshot_preview_f131_aaaaaaaaaaaa.png")
        assert isinstance(preview, loader_module.HMBImageLoader)
        assert Path(preview.parameter_output_values["path"]) == Path(preview.parameter_output_values["IMAGE_OUT"].value) == frame
        assert preview.metadata[PICKER_SNAPSHOT_ORIGIN] == {
            "project_id": "superwings12", "file_name": frame.name, "sha256": hashlib.sha256(frame.read_bytes()).hexdigest()}
        hashes = {key: hashlib.sha256(path.read_bytes()).hexdigest() for key, path in originals.items()}
        for port in ("IMAGE_OUT", "path"):
            await gallery_only(port, video.TASK_VIDEO_EDITING, "Normal", "4k")
            await gallery_only(port, video.TASK_REFERENCE_TO_VIDEO, "Normal", "1080p")
            await gallery_only(port, video.TASK_FIRST_LAST_FRAME, "Normal", "1080p")
            await gallery_only(port, video.TASK_REFERENCE_TO_VIDEO, "Draft", "480p")
            picked = model(True, f"Picker Only {port}")
            code = "e201_s003c002-s005c001__"
            paused = model(True, f"Paused Only {port}")
            set_production_code(engine, video, paused, production_code_request(video, paused, code))
            wire_loader(preview, port, paused)
            await paused._await_connected_hmb_image_loaders()
            paused_params = paused._resolve_exact_shot_generation_inputs(paused._get_parameters())
            assert paused._registered_image_inputs(paused_params)["reference_images"] == [str(frame)]
            with patch.dict(preview.metadata[PICKER_SNAPSHOT_ORIGIN], sha256="0" * 64):
                assert paused._hmb_only_image_source_issues(paused_params)
            set_production_code(engine, video, picked, production_code_request(video, picked, code))
            wire_loader(snapshot, port, picked)
            await picked._await_connected_hmb_image_loaders()
            params = picked._resolve_exact_shot_generation_inputs(picked._get_parameters())
            admitted = picked._registered_image_inputs(params)
            assert admitted["reference_images"] == [str(copy)]
            assert len(admitted["_hmb_only_restored_image_digests"]) == 1
            for bad in (None, dict(origin, project_id="other"), dict(origin, sha256="0" * 64)):
                snapshot.metadata[PICKER_SNAPSHOT_ORIGIN] = bad
                assert picked._hmb_only_image_source_issues(params)[0]["code"] == "only_image_source_unavailable"
            snapshot.metadata[PICKER_SNAPSHOT_ORIGIN] = origin
            copy.write_bytes(png + b"changed")
            assert picked._hmb_only_image_source_issues(params)
            copy.write_bytes(png)
            assert not picked._hmb_only_image_source_issues(params)
            picked._sync_seedance_shot_widget()
            other = "e201_s005c001-s003c002__"
            set_production_code(engine, video, picked, production_code_request(video, picked, other))
            assert picked._hmb_only_image_source_issues(params)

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
            wire_loader(gallery_loader, port, shot_node)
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
                await verify_kling_payload_limit(native, payload)
                # Cross the former request-size threshold at the mock transport boundary.
                # HMB must still pass the original Griptape payload through on the first call.
                large = {**payload, "contents": [dict(row) for row in payload["contents"]]}
                next(row for row in large["contents"] if row["type"] == "refer_image")["url"] = "A" * (100 * 1024**2 + 4)
                await verify_kling_payload_limit(native, large)

            wire_loader(unauthorized, port, shot_node)
            try:
                shot_node._resolve_exact_shot_generation_inputs(shot_node._get_parameters())
            except ValueError as error:
                assert "원본" in str(error), str(error)
            else:
                raise AssertionError("An unregistered catalog card must not authorize a video reference")
            select(engine, video, shot_node)
    print(json.dumps({"passed": True, "picker_snapshot_origin": True, "picker_representative_shot": True,
                       "paused_preview_loader_only_both_ports": True,
                      "only_direct_sound_order_and_digest": True,
                      "gallery_jpeg_only": True, "gallery_legacy_history": True, "gallery_shot_excluded": True,
                      "gallery_frames_and_draft": True, "gallery_4k_edit_after_success": True,
                      "image_and_path_ports": True, "only_and_shot": True, "original_bytes": True,
                      "kling_stock_post_bytes_equal": kling_available, "kling_413_is_not_resubmitted": kling_available,
                      "seedance_upload_original_bytes": True, "kling_native_original_bytes": kling_available,
                      "unregistered_rejected": True, "personal_loader_exclusion_unchanged": True, "real_generations": 0}))


def verify_only_sound_inputs(sounds, node, root):
    from _hmb_sound import SoundError, make_sound_track, project_uid

    root.mkdir(parents=True)

    def clip(name, amplitude):
        path = root / name
        with wave.open(str(path), "wb") as output:
            output.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            output.writeframes(amplitude.to_bytes(2, "little") * 24000)
        track = make_sound_track(root, name)
        assert track["media_signature"] == hashlib.sha256(path.read_bytes()).hexdigest()
        return track

    def publish(*tracks):
        state = sounds._state_sound
        state.update(project_root=str(root), project_uid=project_uid(root), project_id="superwings12",
                     channel_uuid="", tracks=list(tracks), revision=state["revision"] + 1)
        sounds._publish()

    def resolved(*tracks):
        params = node._resolve_exact_shot_generation_inputs(node._get_parameters())
        assert params["_hmb_generation_mode"] == "only"
        assert list(map(Path, params["reference_audio"])) == [Path(row["path"]) for row in tracks]
        assert [row["media_signature"] for row in params.get("_hmb_sound_tracks", [])] == [
            row["media_signature"] for row in tracks]

    def complete():
        digest = node._render_authoring_digest()
        assert digest
        node._remember_completed_render({"render_input_sha256": digest})
        assert node._matching_completed_render()

    first, second = clip("first.wav", 300), clip("second.wav", 500)
    publish()
    resolved()
    complete()
    publish(first, second)
    resolved(first, second)
    assert not node._matching_completed_render(), "A new Only sound selection reused the silent result"
    complete()
    publish(first, second)
    assert node._matching_completed_render(), "A revision-only publication changed the result"
    publish(second, first)
    resolved(second, first)
    assert not node._matching_completed_render(), "The Only sound order was ignored"
    complete()
    publish(second, dict(first, start_seconds=0.5))
    assert not node._matching_completed_render(), "The Only sound timing was ignored"
    publish(second, first)
    assert node._matching_completed_render()
    replaced = clip("first.wav", 800)
    assert replaced["media_signature"] != first["media_signature"]
    try:
        resolved(second, first)
    except SoundError as exc:
        assert exc.code == "SOUND_SOURCE_CHANGED", exc
    else:
        raise AssertionError("An overwritten source was accepted without reselecting it")
    publish(second, replaced)
    resolved(second, replaced)
    assert not node._matching_completed_render(), "Replacement bytes at the same path reused a prior result"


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


async def verify_kling_payload_limit(native, payload):
    import httpx
    import _hmb_kling_native as kling
    from copy import deepcopy
    expected = deepcopy(payload)
    response = httpx.Response(413, request=httpx.Request("POST", "https://fixture.invalid/video"))
    submit = AsyncMock(side_effect=httpx.HTTPStatusError("too large", request=response.request, response=response))

    async def submit_once():
        await native._submit_generation(payload, {}, native._get_catalog_model_id())

    marks = []
    with (patch.object(native, "aprocess", new=submit_once),
          patch.object(native, "_submit_generation", new=submit)):
        try:
            await kling.run_stock(native, lambda state, job: marks.append((state, job)), progress=lambda *_: None)
        except httpx.HTTPStatusError:
            pass
        else:
            raise AssertionError("An explicit Kling HTTP 413 must reach the caller")
    submit.assert_awaited_once()
    actual = submit.await_args.args[0]
    assert actual is payload and actual == expected
    assert marks == [("submitting", ""), ("failed", "")], marks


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
