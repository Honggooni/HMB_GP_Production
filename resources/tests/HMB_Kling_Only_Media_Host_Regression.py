"""Isolated SDK wires and installed Kling payload, with no provider submission."""

import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import HMB_Seedance_Execution_Mode_Host_Regression as host


async def exercise(engine, phase, out):
    import HMBImageAssetLibrary as assets
    import HMBSeedanceGeneration as video
    from _hmb_video_tools import _find_ffmpeg
    from griptape.artifacts import ImageUrlArtifact, VideoUrlArtifact
    from griptape_nodes.exe_types.param_components.artifact_url import public_artifact_url_parameter as public
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes_library.image.load_image import LoadImage
    from griptape_nodes_library.video.kling_omni_video_generation import KlingOmniVideoGeneration
    from griptape_nodes_library.video.load_video import LoadVideo
    from PIL import Image

    schema = host.register(engine, {"HMBSeedanceGeneration": video})
    standard = LibrarySchema.model_validate_json((host.STANDARD / "griptape_nodes_library.json").read_bytes())
    library = LibraryRegistry.generate_new_library(standard)
    for cls in (LoadImage, LoadVideo, KlingOmniVideoGeneration):
        definition = next(row for row in standard.nodes if row.class_name == cls.__name__)
        library.register_lazy_node_type(cls.__name__, definition.metadata, lambda cls=cls: cls)
    engine.event_manager.initialize_queue()
    opened = host.send(engine, EnsureWorkflowAndFlowRequest(flow_name="Offline Kling Only"))
    workflow = engine.open_workflows.get(opened.workflow_id)

    def create(kind, name):
        result = host.send(engine, CreateNodeRequest(node_type=kind, node_name=name,
            specific_library_name=schema.name if kind == "HMBSeedanceGeneration" else standard.name,
            initial_setup=True, create_error_proxy_on_failure=False))
        return engine.node_manager.get_node_by_name(result.node_name)

    def wire(node, field, source, port, name):
        loader = create("LoadVideo" if source.endswith(".mp4") else "LoadImage", name)
        output, artifact = ("video", VideoUrlArtifact(source)) if source.endswith(".mp4") else ("image", ImageUrlArtifact(source))
        if field in ("reference_images", video.VIDEO_REFERENCES_PARAMETER):
            field = node.get_parameter_by_name(field).add_child_parameter().name
        host.send(engine, CreateConnectionRequest(source_node_name=loader.name, source_parameter_name=port,
            target_node_name=node.name, target_parameter_name=field, initial_setup=True))
        loader.set_parameter_value("path", source, initial_setup=True)
        loader.set_parameter_value(output, artifact, initial_setup=True)
        loader.parameter_output_values.update(path=source, **{output: artifact})
        node.set_parameter_value(field, loader.parameter_output_values[port], initial_setup=True)

    with (engine.bind_workflow(workflow),
          patch.object(assets, "DEFAULT_PROJECTS_ROOT", str(out / "empty-registry")),
          patch.object(public, "resolve_cloud_credential", return_value="offline-fixture")):
        prefix = "{project_dir}/staticfiles/"
        first = video._generation_reference_path(prefix + "first.png", workflow).resolve()
        assert first.is_relative_to(out), first
        first.parent.mkdir(parents=True, exist_ok=True)
        last = first.with_name("last.png")
        movie = first.with_name("base.mp4")
        Image.new("RGB", (960, 540), "#523111").save(first)
        Image.new("RGB", (960, 540), "#49bdda").save(last)
        subprocess.run([_find_ffmpeg(), "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=navy:s=960x540:r=24:d=4", "-c:v", "libx264", "-preset", "ultrafast", str(movie)],
                       check=True)
        for i, task in enumerate((video.TASK_VIDEO_EDITING, video.TASK_REFERENCE_TO_VIDEO, video.TASK_FIRST_LAST_FRAME)):
            node = create("HMBSeedanceGeneration", f"Kling Only {i}")
            frames = task == video.TASK_FIRST_LAST_FRAME
            for field, value in {"model_id": video.MODEL_NAME_KLING_4, "task": task, "resolution": "720p",
                    "duration": 5, "ratio": "16:9", "kling_output_file": "offline.mov",
                    "prompt": "From @first_frame to @last_frame" if frames else "Use @image1 and @image2 for @video1.",
                    video.ONLY_PROJECT_PARAMETER: "superwings12"}.items():
                node.set_parameter_value(field, value, initial_setup=True)
            assert node._hmb_seedance_execution_mode() == "only"
            host.set_production_code(engine, video, node, host.production_code_request(video, node, "e202s126c001__"))
            wire(node, "first_frame" if frames else "reference_images", prefix + first.name, "image", f"First {i}")
            wire(node, "last_frame" if frames else "reference_images", prefix + last.name, "path", f"Last {i}")
            if not frames:
                wire(node, video.VIDEO_REFERENCES_PARAMETER, prefix + movie.name, "path" if i else "video", f"Video {i}")
            await node._await_manual_reference_content()
            # A saved Seedance control must not switch a Kling run to a Draft or a Final.
            stale = video.DRAFT_ACTION_FINAL if frames else video.DRAFT_ACTION_PREVIEW
            node.set_parameter_value("draft_action", stale, initial_setup=True)
            if task == video.TASK_REFERENCE_TO_VIDEO:
                node.set_parameter_value("resume_generation_id", "job-" + "a" * 32, initial_setup=True)
            draft = node._draft_ui_state()
            assert not any(draft[key] for key in ("visible", "preview_available", "final_available"))
            assert not node._draft_final_requested()
            assert node._hmb_preflight_parameters(bound=False)["draft_action"] == video.DRAFT_ACTION_OFF
            report = node._hmb_render_preflight_report()
            params = node._resolve_exact_shot_generation_inputs(node._get_parameters())
            assert params["model_id"] == video.KLING_4_MODEL_ID
            assert params["draft_action"] == video.DRAFT_ACTION_OFF and params["resolution"] == "720p"
            assert node._require_local_kling_shot(params) == ("e202s126c001__", {})
            native = node._validate_local_kling_inputs(params)
            storage = Mock()
            storage.upload_file.return_value = "https://offline.invalid/base.mp4"
            with patch.object(native._public_video_url_parameter, "_aget_storage_driver", return_value=storage):
                payload = await native._build_payload()
            prompt, a, b, *videos = payload["contents"]
            assert [base64.b64decode(row["url"]) for row in (a, b)] == [first.read_bytes(), last.read_bytes()]
            if frames:
                assert [a["type"], b["type"]] == ["first_frame", "last_frame"] and not videos
                storage.upload_file.assert_not_called()
            else:
                assert [a["id"], b["id"]] == ["image_1", "image_2"]
                assert prompt["text"] == "Use @image_1 and @image_2 for @video_1."
                assert videos == [{"id": "video_1", "type": "feature_video" if i else "base_video",
                                   "url": "https://offline.invalid/base.mp4"}]
                storage.upload_file.assert_called_once()
                assert storage.upload_file.call_args.kwargs["file_content"] == movie.read_bytes()
            assert report["scope"] == "only" and report["ok"], report
            assert report["rows"][0]["media"] == {"images": 2, "videos": 0 if frames else 1, "audio": 0}
            host.record("only_" + task, image_bytes=True, video_bytes=not frames, draft_disabled=True)

        # Text Only ignores the frame wires retained across an in-place task change.
        node.set_parameter_value("task", video.TASK_TEXT_ONLY, initial_setup=True)
        node.set_parameter_value("prompt", "Dawn", initial_setup=True)
        text = node._resolve_exact_shot_generation_inputs(node._get_parameters())
        request = await node._validate_local_kling_inputs(text)._build_payload()
        assert request["contents"] == [{"type": "prompt", "text": "Dawn"}]
        assert node._hmb_render_preflight_report()["rows"][0]["media"] == {"images": 0, "videos": 0, "audio": 0}
        host.record("only_text_ignores_frame_wires")

        node.set_parameter_value("draft_action", video.DRAFT_ACTION_OFF, initial_setup=True)
        node.set_parameter_value(video.KLING_4_RESUME, "11111111-2222-4333-8444-555555555555", initial_setup=True)
        resumed = node._hmb_render_preflight_report()
        assert resumed["scope"] == "existing_task" and resumed["ok"], resumed
        assert any(issue["code"] == "sparse_existing_task" for issue in resumed["rows"][0]["issues"])
        host.record("only_kling_resume_uses_native_id")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="hmb-kling-only-") as directory:
        root = Path(directory).resolve()
        host.run_phase("kling", root, exercise_flow=exercise)
        result = json.loads((root / "kling-result.json").read_text(encoding="utf-8"))
        assert result["passed"] and len(result["cases"]) == 5
        print(json.dumps({"cases": result["cases"], "network": result["external_or_live_socket_attempts"],
                          "generations": result["provider_or_paid_calls"]}))
