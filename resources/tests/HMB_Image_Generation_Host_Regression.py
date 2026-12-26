"""Personal image workspace in the actual SDK, with synthetic Broker results.

Only private fixture configuration/media are written. The SDK CreateNode,
parameter types, output publication and serialize/delete/reopen are real.
No provider, live engine, Broker, user workflow or installed library is changed.
"""
from __future__ import annotations

import asyncio
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import socket
import sys
import tempfile
from threading import Event, Lock
from types import SimpleNamespace
from unittest import mock

TESTS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", TESTS.parents[1])).resolve()
STANDARD = Path(os.environ.get("HMB_STANDARD_LIBRARY_ROOT",
    Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard")).resolve()
sys.path[:0] = [str(ROOT), str(TESTS)]
sys.dont_write_bytecode = True
from hmb_host_workflow import run_in_fixture_workflow

ATTEMPTS = []
BILLING = dict(project_id="superwings12", project_name="슈퍼윙즈12", episode="e201")


def deny(*_args, **_kwargs):
    ATTEMPTS.append("unexpected_network")
    raise AssertionError("Personal image fixture attempted a live request")


def send(engine, request):
    request.broadcast_result = False
    result = engine.handle_request(request)
    assert result.succeeded(), str(result.result_details)
    return result


def identity(path):
    stat = path.stat()
    return hashlib.sha256(path.read_bytes()).hexdigest(), stat.st_size, stat.st_mtime_ns


async def exercise(engine, directory):
    from PIL import Image
    import HMBImageGeneration as target
    from HMBImageLoader import HMBImageLoader
    import _hmb_image_generation as protocol
    from griptape_nodes.exe_types.param_types.parameter_image import ParameterImage
    from griptape_nodes.exe_types.param_types.parameter_button import ParameterButton
    from griptape_nodes.exe_types.core_types import ParameterMode
    from griptape_nodes.exe_types.node_types import SuccessFailureNode
    from griptape_nodes.files.file import File
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest, ListConnectionsForNodeRequest
    from griptape_nodes.retained_mode.events.flow_events import (
        DeleteFlowRequest, DeserializeFlowFromCommandsRequest, SerializeFlowToCommandsRequest,
    )
    from griptape_nodes.retained_mode.events.node_events import (
        CreateNodeRequest, GetAllNodeInfoRequest, SendNodeMessageRequest,
    )
    from griptape_nodes.retained_mode.events.object_events import RenameObjectRequest
    from griptape_nodes.retained_mode.events.parameter_events import GetNodeElementDetailsRequest, SetParameterValueRequest
    sys.path.insert(0, str(STANDARD))
    from griptape_nodes_library.image.load_image import LoadImage

    def fixture_image(color):
        buffer = io.BytesIO()
        Image.new("RGB", (17, 9), color).save(buffer, "PNG")
        return protocol.validate_image_bytes(buffer.getvalue())

    original_image = fixture_image((40, 110, 180))
    additional_images = (fixture_image((190, 70, 30)), fixture_image((20, 150, 92)))
    nano_id, seedream_id = protocol.NANO_BANANA_3_ID, "doubao-seedream-5-5-261028"
    nano_key, seedream_key = f"google/{nano_id}", f"volcengine_ark/{seedream_id}"
    common_profile = {"enabled": True, "credential_ready": True, "tasks": ["text-to-image", "image-to-image"],
        "output_formats": ["png"], "max_reference_images": 4, "max_reference_bytes": 1048576}
    nano = dict(common_profile, provider="google", model_id=nano_id, display_name="nano banana3",
        image_sizes=["1K", "2K", "4K"], aspect_ratios=["1:1", "16:9", "4:3"],
        provider_request_contract=protocol.GOOGLE_NATIVE_CONTRACT,
        native_contract={"output_formats": ["native"],
            "defaults": {"task": "text-to-image", "ratio": "1:1", "image_size": "1K", "output_format": "native"},
            "option_schema": {"schema": protocol.OPTION_SCHEMA, "revision": "nano3-host-v1", "properties": {
                "use_google_search": {"type": "boolean", "default": False},
                "use_google_image_search": {"type": "boolean", "default": False},
            }},
            "max_reference_image_bytes": 1048576, "max_reference_bytes": 1048576, "max_result_images": 32})
    seedream = dict(common_profile, provider="volcengine_ark", model_id=seedream_id, display_name="Seedream 5.5",
        image_sizes=["1K", "1.5K", "2K"], aspect_ratios=["1:1", "16:9", "9:16"],
        defaults={"task": "text-to-image", "ratio": "16:9", "image_size": "2K", "output_format": "png"},
        option_schema={"schema": protocol.OPTION_SCHEMA, "revision": "seedream-host-v1", "properties": {
            "watermark": {"type": "boolean", "default": True},
        }})
    caps = protocol.parse_capabilities({"schema": protocol.CAPABILITIES_SCHEMA, "version": 1, "enabled": True,
        "project_episode_accounting": True,
        "persistence_scope": "personal_local", "client_request_lookup": True,
        "models": [seedream], "additional_models": [nano]})
    records, creates, refreshes, downloads = {}, [], [], []
    images_by_job = {}
    create_started, release_create = Event(), Event()
    next_create_started, release_next_create = Event(), Event()
    parallel_prompts = [f"별도 생성 요청 {index}" for index in range(1, 7)]
    parallel_barriers = {prompt: (Event(), Event()) for prompt in parallel_prompts}
    create_lock = Lock()
    generation_button_elements = {}

    class FixtureBroker:
        def __init__(self, node, *, server_url):
            self.node, self.server_url = node, server_url

        def capabilities(self):
            return caps

        def account_snapshot(self, **_kwargs):
            return SimpleNamespace(connected=True)

        def create(self, invocation, *, is_alive):
            assert is_alive()
            payload = invocation.payload()
            prompt = payload["prompt"]
            barrier = parallel_barriers.get(prompt)
            if barrier is None and not creates:
                create_started.set()
                assert release_create.wait(10), "Timed out waiting for the in-flight button check"
            elif barrier is None and len(creates) == 5:
                next_create_started.set()
                assert release_next_create.wait(10), "Timed out waiting for the in-flight history check"
            recoveries = self.node.get_parameter_value("image_recovery_tasks") or {}
            checkpoint = recoveries.get(invocation.client_request_id) or self.node._checkpoint()
            assert checkpoint["client_request_id"] == invocation.client_request_id
            assert checkpoint["status"] == "submitting", "Request identity must be saved before create"
            assert payload["persistence_scope"] == "personal_local"
            assert payload["publish_to_reviews"] is False
            assert {k: payload[k] for k in BILLING} == BILLING
            assert not {"shot", "shot_id", "shot_name", "shot_uuid"}.intersection(payload)
            with create_lock:
                creates.append(deepcopy(payload))
                number = len(creates)
            if barrier is not None:
                entered, release = barrier
                entered.set()
                assert release.wait(10), f"Timed out holding {prompt!r}"
            images = additional_images if number == 6 else (original_image,)
            results = [{"url": self.server_url + "/api/assets/" + letter * 43,
                        "mime_type": "image/png", "sha256": image.sha256}
                       for letter, image in zip("AB", images)]
            job = {"schema": protocol.JOB_SCHEMA, "version": 1, "status": "succeeded",
                   "job_id": "job-image-fixture-" + str(number), "provider": invocation.provider,
                   "model": invocation.model_id, "client_request_id": invocation.client_request_id,
                   "persistence_scope": "personal_local", "publish_to_reviews": False,
                   "result": results[0], "results": results, **BILLING}
            if "provider_request_contract" in payload:
                job["provider_request_contract"] = payload["provider_request_contract"]
            records[job["job_id"]] = deepcopy(job)
            images_by_job[job["job_id"]] = images
            return deepcopy(job)

        def refresh(self, task_id, **_kwargs):
            refreshes.append(task_id)
            return deepcopy(records[task_id])

        def save_result(self, job, output_path, *, is_alive, result_index=0):
            assert is_alive()
            downloads.append(job["job_id"])
            image = images_by_job[job["job_id"]][result_index]
            return protocol.save_image_atomic(image, output_path, is_alive=is_alive)

    schema = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_text(encoding="utf-8-sig"))
    library = LibraryRegistry.generate_new_library(schema)
    definition = next(row for row in schema.nodes if row.class_name == "HMBImageGeneration")
    library.register_lazy_node_type(definition.class_name, definition.metadata, lambda: target.HMBImageGeneration)
    loader_definition = next(row for row in schema.nodes if row.class_name == "HMBImageLoader")
    library.register_lazy_node_type(loader_definition.class_name, loader_definition.metadata, lambda: HMBImageLoader)
    class FixtureImageSink(SuccessFailureNode):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.add_parameter(ParameterImage(name="image", allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY}))
        async def aprocess(self):
            pass
    library.register_lazy_node_type("FixtureImageSink", definition.metadata, lambda: FixtureImageSink)
    standard_schema = LibrarySchema.model_validate_json((STANDARD / "griptape_nodes_library.json").read_bytes())
    stock_library = LibraryRegistry.generate_new_library(standard_schema)
    stock_definition = next(row for row in standard_schema.nodes if row.class_name == "LoadImage")
    stock_library.register_lazy_node_type("LoadImage", stock_definition.metadata, lambda: LoadImage)
    engine.event_manager.initialize_queue()
    expected = {}
    preserved_edges = []

    def assert_preserved_edges():
        for source, source_port, sink in preserved_edges:
            result = send(engine, ListConnectionsForNodeRequest(node_name=source))
            assert any(row.source_parameter_name == source_port and row.target_node_name == sink
                       and row.target_parameter_name == "image" for row in result.outgoing_connections), (source, source_port, sink)

    def attach(node):
        node._broker_factory = lambda **kwargs: FixtureBroker(node, **kwargs)

    async def billing_selection(node, *, restored):
        import _hmb_shot_basket as basket

        async def catalog(_engine, project, *, refresh, ensure_current):
            ensure_current()
            return dict(projects=[dict(id="superwings12")], project_id=project, available=True,
                        tasks=[dict(episode="e201"), dict(episode="e202")] if project else [])

        async def select(action, **fields):
            message = dict(schema="hmb-image-gallery-action-v1", action=action,
                           gallery_runtime_id=node._gallery_runtime_id, billing_revision=node._billing_revision,
                           **fields)
            send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=target._IMAGE_GALLERY,
                                                   value=json.dumps(message)))
            async with asyncio.timeout(4):
                while node._billing_loading or node._button_futures:
                    await asyncio.sleep(.01)

        assert not node._billing_view()["ready"], "Check the current catalogue before using a saved selection"
        with mock.patch.object(basket, "read_only_shot_catalog", catalog):
            await select("billing_refresh")
            if not restored:
                await select("billing", project_id="superwings12", episode="")
                assert not node._billing_view()["ready"]
                await select("billing", project_id="superwings12", episode="e201")
        assert node._billing_for_run() == BILLING

    def check_generate_button(node, stage):
        button = node.get_parameter_by_name("generate_image")
        assert isinstance(button, ParameterButton) and not button.serializable
        doc = send(engine, GetNodeElementDetailsRequest(node_name=node.name)).element_details
        children = doc["children"]
        names = [item.get("name") for item in children]
        assert names.count("generate_image") == 1
        assert names.index("generate_image") == names.index("prompt") + 1
        actual = children[names.index("generate_image")]
        assert actual["element_id"] == button.element_id and actual["type"] == "button"
        assert actual["mode_allowed_property"] and actual["settable"]
        opts = actual["ui_options"]
        assert opts["button_label"] == "이미지 생성" and opts["state"] == "normal"
        assert not opts.get("hide") and not opts.get("hide_property")
        generation_button_elements[stage] = actual

    def click_generate(node):
        result = send(engine, SendNodeMessageRequest(node_name=node.name,
            optional_element_name="generate_image", message_type="on_click", message=None))
        assert result.response.label == "이미지 생성"
        return str(result.result_details)

    async def settle_click(node):
        handles = tuple(node._button_futures)
        assert len(handles) == 1, "The SDK must schedule only one background action"
        await asyncio.wait_for(asyncio.wrap_future(handles[0]), timeout=12)

    def option(node, key, value=None, *, write=False):
        name = node._active_option_parameters[key]
        if write:
            node.set_parameter_value(name, value)
        return node.get_parameter_value(name)

    def assert_output(node, path, task_id, image=original_image, *, selected=None):
        assert isinstance(node.get_parameter_by_name("image_url"), ParameterImage)
        assert isinstance(node.get_parameter_by_name("IMAGE_OUT"), ParameterImage)
        expected_outputs = {"image_url": (path, image), "IMAGE_OUT": selected or (path, image)}
        for key, (artifact_path, artifact_image) in expected_outputs.items():
            artifact = node.parameter_output_values[key]
            assert artifact.value == str(artifact_path)
            assert File(artifact.value).read().content == artifact_image.data
        assert node.parameter_output_values["generation_id"] == task_id
        assert node.parameter_output_values.get("was_successful") is True, {
            "native_status_value": node.get_parameter_value("was_successful"),
            "output_status_value": node.parameter_output_values.get("was_successful"),
            "execution_succeeded": node._execution_succeeded,
            "result_details": node.get_parameter_value("result_details"),
        }
        details = send(engine, GetNodeElementDetailsRequest(node_name=node.name))
        snapshot = send(engine, GetAllNodeInfoRequest(node_name=node.name))
        for key, (artifact_path, _) in expected_outputs.items():
            element_id = node.get_parameter_by_name(key).element_id
            displayed = details.element_details["element_id_to_value"][element_id]
            assert displayed.value.startswith(("http://127.0.0.1:", "http://localhost:"))
            assert Path(File(displayed.value).resolve()).resolve() == Path(artifact_path).resolve()
            assert snapshot.element_id_to_value[element_id].value == displayed.value
            assert snapshot.element_id_to_value[element_id].id == displayed.id
        return identity(path)

    def gallery_snapshot(node, *, busy):
        details = send(engine, GetNodeElementDetailsRequest(node_name=node.name)).element_details
        snapshot = send(engine, GetAllNodeInfoRequest(node_name=node.name))
        values = details["element_id_to_value"]
        header = node.get_parameter_by_name("HMB_IMAGE_GENERATION_UI")
        gallery_param = node.get_parameter_by_name("HMB_IMAGE_GENERATION_GALLERY")
        assert header.ui_options["widget"] == gallery_param.ui_options["widget"] == "HMBImageGenerationWidget"
        header_id, gallery_id = header.element_id, gallery_param.element_id
        assert snapshot.element_id_to_value[header_id] == values[header_id]
        assert snapshot.element_id_to_value[gallery_id] == values[gallery_id]
        assert json.loads(values[header_id])["busy"] is busy
        gallery = json.loads(values[gallery_id])
        assert gallery["kind"] == "gallery"
        assert gallery["busy"] is busy
        return gallery

    def assert_gallery(node, *, busy, paths, selected_id=None):
        gallery = gallery_snapshot(node, busy=busy)
        if selected_id is not None:
            assert gallery["selected_image_id"] == selected_id
        images = gallery["images"]
        assert len({item["id"] for item in images}) == len(paths)
        shown = {}
        for item in images:
            assert item["url"].startswith(("http://127.0.0.1:", "http://localhost:"))
            path = Path(File(item["url"]).resolve()).resolve()
            shown[path] = item["id"]
            assert item["name"] == path.name
        assert list(shown) == [Path(path).resolve() for path in paths]
        return shown

    def gallery_action(node, image_id, action="select", **fields):
        request = SetParameterValueRequest(node_name=node.name, parameter_name="HMB_IMAGE_GENERATION_GALLERY",
            value=json.dumps({"schema": "hmb-image-gallery-action-v1", "action": action, "image_id": image_id, **fields}))
        request.broadcast_result = False
        return engine.handle_request(request)

    def assert_gallery_loader(loader, image_path, image_data, *, position):
        assert isinstance(loader, HMBImageLoader)
        assert loader.metadata["position"] == position
        path = Path(File(loader.get_parameter_value("path")).resolve())
        source = loader.get_parameter_value("IMAGE_OUT")
        assert path.samefile(image_path) and Path(File(source.value).resolve()).samefile(image_path)
        assert File(source.value).read().content == image_data
        preview = json.loads(loader.get_parameter_value("HMB_IMAGE_LOADER_UI"))
        assert preview["state"] == "ready" and preview["name"] == path.name
        assert Path(File(preview["url"]).resolve()).samefile(image_path)
        assert loader.get_parameter_by_name("HMB_IMAGE_LOADER_SOURCE").hide
        assert loader.get_parameter_by_name("IMAGE_OUT").hide_property

    async def wait_for_loader(loader):
        async with asyncio.timeout(5):
            while json.loads(loader.get_parameter_value("HMB_IMAGE_LOADER_UI"))["state"] == "loading":
                await asyncio.sleep(0.01)


    try:
        ensured = send(engine, EnsureWorkflowAndFlowRequest(flow_name="PersonalImageFixture"))
        for slot in range(1, 6):
            created = send(engine, CreateNodeRequest(node_type="HMBImageGeneration",
                node_name=f"Personal Image {slot}", specific_library_name=schema.name, initial_setup=True))
            node = engine.node_manager.get_node_by_name(created.node_name)
            if slot == 1:
                check_generate_button(node, "new_blank")
                assert node.get_parameter_value("image_model") == "nano banana3"
                saved_port = "model_option__ef0464c2349976ded3615dc4"
                assert all(parameter.name != saved_port for parameter in node.parameters)
                send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=saved_port,
                                                     value=True, initial_setup=True))
                assert node.get_parameter_value(saved_port) is True
                assert node._model_views["google/gemini-3.1-flash-image"]["options"]["use_google_image_search"] is True
                assert not creates and not downloads, "Construction performed an image operation"
            assert not any("shot" in name.lower() or "project" in name.lower() or name == "episode"
                           for name in node.parameter_values)
            attach(node)
            await billing_selection(node, restored=False)
            if slot == 1:
                click_generate(node)
                await settle_click(node)
                assert not creates and not downloads and not node._checkpoint()
            await node._execute("connect")
            node.set_parameter_value("prompt", f"개별 이미지 입력 {slot}", initial_setup=True)
            node.set_parameter_value("output_file", str(directory / f"personal-{slot}.png"), initial_setup=True)
            node.set_parameter_value("image_size", "4K")
            node.set_parameter_value("ratio", "4:3")
            option(node, "use_google_search", True, write=True)
            option(node, "use_google_image_search", slot % 2 == 0, write=True)
            node.set_parameter_value("model_id", seedream_key)
            node.set_parameter_value("image_size", "1.5K")
            node.set_parameter_value("ratio", "9:16")
            node.set_parameter_value("auto_image_resize", False)
            option(node, "watermark", slot % 2 == 0, write=True)
            if slot % 2:
                node.set_parameter_value("model_id", nano_key)
            if slot == 1:
                check_generate_button(node, "new_ready")
                click_generate(node)
                try:
                    assert await asyncio.to_thread(create_started.wait, 6), "The ready click did not reach the synthetic Broker"
                finally:
                    release_create.set()
                await settle_click(node)
            else:
                await node.aprocess()
            assert len(creates) == slot, node.parameter_output_values.get("result_details")
            assert creates[-1]["model"] == (nano_id if slot % 2 else seedream_id)
            checkpoint = node._checkpoint()
            path = Path(checkpoint["saved_path"])
            task_id = checkpoint["task_id"]
            before = assert_output(node, path, task_id)
            assert_gallery(node, busy=False, paths=[path])
            await node._execute("retrieve")
            assert len(creates) == slot and len(downloads) == slot, "Same Task retrieve duplicated create/save"
            assert assert_output(node, path, task_id) == before
            expected[node.name] = (str(path), task_id, deepcopy(checkpoint), before, node.get_parameter_value("prompt"),
                deepcopy(node.get_parameter_value("image_model_settings")),
                sorted(parameter.name for parameter in node.parameters if parameter.name.startswith("model_option__")),
                node.get_parameter_value("model_id"), slot)

        # The former visible image_url port is now hidden but remains a valid
        # saved-workflow connection. The canonical output retains its socket.
        first_name = next(iter(expected))
        first_node = engine.node_manager.get_node_by_name(first_name)
        assert first_node.get_parameter_by_name("image_url").hide
        output = first_node.get_parameter_by_name("IMAGE_OUT")
        assert not output.hide and output.hide_property and not output.ui_options.get("hide_handles")
        assert ParameterMode.OUTPUT in output.allowed_modes and output.type == "ImageUrlArtifact"
        for port, sink_name in (("image_url", "Legacy image alias consumer"), ("IMAGE_OUT", "Canonical image consumer")):
            created = send(engine, CreateNodeRequest(node_type="FixtureImageSink", node_name=sink_name,
                specific_library_name=schema.name, initial_setup=True))
            send(engine, CreateConnectionRequest(source_node_name=first_name, source_parameter_name=port,
                target_node_name=created.node_name, target_parameter_name="image", initial_setup=True))
            preserved_edges.append((first_name, port, created.node_name))
        assert_preserved_edges()

        assert len({row[1] for row in expected.values()}) == 5
        assert len({item["client_request_id"] for item in creates}) == 5
        assert len(set(item["prompt"] for item in creates)) == 5
        serialized = send(engine, SerializeFlowToCommandsRequest(flow_name=ensured.flow_name))
        commands = serialized.serialized_flow_commands
        assert "generate_image" not in repr(commands), "The button must hydrate from the constructor"
        # Emulate a pre-gallery save using the real SDK replay with only this
        # node's new history field removed, leaving its saved task and files.
        first_uuid = next(row.node_uuid for row in commands.serialized_node_commands
                          if row.create_node_command.node_name == first_name)
        values = commands.set_parameter_value_commands[first_uuid]
        legacy_values = [row for row in values if row.set_parameter_value_command.parameter_name != "HMB_IMAGE_GENERATION_HISTORY"]
        assert len(values) == len(legacy_values) + 1
        commands.set_parameter_value_commands[first_uuid] = legacy_values
        send(engine, DeleteFlowRequest(flow_name=None))
        before_counts = len(creates), len(refreshes), len(downloads)
        restored = send(engine, DeserializeFlowFromCommandsRequest(serialized_flow_commands=commands))
        assert before_counts == (len(creates), len(refreshes), len(downloads)), "Reopen invoked a Broker operation"
        flow = engine.flow_manager.get_flow_by_name(restored.flow_name)
        assert_preserved_edges()
        for name, (path, task_id, checkpoint, original, prompt, model_settings, parameter_names, model_id, slot) in expected.items():
            node = flow.nodes[name]
            header = node.get_parameter_by_name(target._IMAGE_UI)
            gallery = node.get_parameter_by_name(target._IMAGE_GALLERY)
            old_header, = header.find_elements_by_type(target.Widget)
            old_gallery, = gallery.find_elements_by_type(target.Widget)
            header.remove_trait(old_header)
            gallery.add_trait(target.Widget(name="StaleGallery", library="obsolete"))
            node._hmb_post_hydration_state_restore()
            fixed_header, = header.find_elements_by_type(target.Widget)
            assert header.ui_options["library"] == gallery.ui_options["library"] == "HMB_GP_Production"
            node._hmb_post_hydration_state_restore()
            assert list(header.find_elements_by_type(target.Widget)) == [fixed_header]
            assert list(gallery.find_elements_by_type(target.Widget)) == [old_gallery]
            attach(node)
            await billing_selection(node, restored=True)
            assert node._checkpoint() == checkpoint
            assert node.get_parameter_value("prompt") == prompt
            assert node.get_parameter_value("image_model_settings") == model_settings
            restored_names = sorted(parameter.name for parameter in node.parameters
                                    if parameter.name.startswith("model_option__"))
            assert restored_names == parameter_names, {
                "condition": "Flow hydration changed dynamic parameter definitions", "node": name,
                "added": sorted(set(restored_names) - set(parameter_names)),
                "missing": sorted(set(parameter_names) - set(restored_names)),
                "before_count": len(parameter_names), "after_count": len(restored_names),
            }
            assert node.get_parameter_value("model_id") == model_id
            # Check the original completed task immediately after hydration.
            # Later authoring/model edits legitimately invalidate SDK status.
            assert assert_output(node, Path(path), task_id) == original
            assert_gallery(node, busy=False, paths=[path])
            node.set_parameter_value("model_id", nano_key)
            assert node.get_parameter_value("image_size") == "4K"
            assert node.get_parameter_value("ratio") == "4:3"
            assert option(node, "use_google_search") is True
            assert option(node, "use_google_image_search") is (slot % 2 == 0)
            node.set_parameter_value("model_id", seedream_key)
            assert node.get_parameter_value("image_size") == "1.5K"
            assert node.get_parameter_value("ratio") == "9:16"
            assert option(node, "watermark") is (slot % 2 == 0)
            assert node.get_parameter_value("auto_image_resize") is False
            node.set_parameter_value("model_id", model_id)
            assert node.get_parameter_value("image_model_settings") == model_settings
            await node._execute("retrieve")
            assert assert_output(node, Path(path), task_id) == original
        assert len(creates) == len(downloads) == 5
        # A locked or deleted node must not perform a create, lookup or save.
        node = flow.nodes[first_name]
        check_generate_button(node, "reopened")
        original_path, original_task, _checkpoint, original_file, *_ = expected[first_name]
        before_counts = len(creates), len(refreshes), len(downloads)
        node.lock = True
        click_generate(node)
        assert not node._button_futures
        assert before_counts == (len(creates), len(refreshes), len(downloads))
        node.lock = False
        history_before = assert_gallery(node, busy=False, paths=[original_path])
        click_generate(node)
        try:
            assert await asyncio.to_thread(next_create_started.wait, 6), "The second click did not reach the synthetic Broker"
            assert assert_gallery(node, busy=True, paths=[original_path]) == history_before
            assert identity(Path(original_path)) == original_file
        finally:
            release_next_create.set()
        await settle_click(node)
        assert len(creates) == 6 and len(downloads) == 7
        checkpoint = node._checkpoint()
        assert checkpoint["task_id"] != original_task
        batch_paths = [Path(item["path"]) for item in checkpoint["saved_images"]]
        assert batch_paths[0] != Path(original_path) and batch_paths[0].parent == Path(original_path).parent
        assert_output(node, batch_paths[0], checkpoint["task_id"], additional_images[0])
        assert [Path(item.value) for item in node.parameter_output_values["all_images"]] == batch_paths
        assert [path.read_bytes() for path in batch_paths] == [image.data for image in additional_images]
        assert identity(Path(original_path)) == original_file
        all_paths = [*batch_paths, original_path]
        history = assert_gallery(node, busy=False, paths=all_paths)
        assert history[Path(original_path).resolve()] == history_before[Path(original_path).resolve()]
        old_image_id = history[Path(original_path).resolve()]
        before_selection = len(creates), len(refreshes), len(downloads)
        connected_sink_name = next(sink for _, port, sink in preserved_edges if port == "IMAGE_OUT")
        connected_sink = engine.node_manager.get_node_by_name(connected_sink_name)
        assert gallery_action(node, history[batch_paths[1].resolve()]).succeeded()
        assert_output(node, batch_paths[0], checkpoint["task_id"], additional_images[0],
                      selected=(batch_paths[1], additional_images[1]))
        assert Path(connected_sink.get_parameter_value("image").value) == batch_paths[1]
        assert gallery_action(node, old_image_id).succeeded()
        assert_gallery(node, busy=False, paths=all_paths, selected_id=old_image_id)
        assert_output(node, batch_paths[0], checkpoint["task_id"], additional_images[0],
                      selected=(Path(original_path), original_image))
        assert Path(connected_sink.get_parameter_value("image").value) == Path(original_path)
        assert not gallery_action(node, "0" * 64).succeeded()
        assert_gallery(node, busy=False, paths=all_paths, selected_id=old_image_id)
        assert_output(node, batch_paths[0], checkpoint["task_id"], additional_images[0],
                      selected=(Path(original_path), original_image))
        assert node.get_parameter_value("HMB_IMAGE_GENERATION_HISTORY")["selected_id"] == old_image_id
        assert before_selection == (len(creates), len(refreshes), len(downloads))
        assert node._checkpoint() == checkpoint
        assert identity(Path(original_path)) == original_file
        assert [Path(item.value) for item in node.parameter_output_values["all_images"]] == batch_paths
        assert_preserved_edges()

        dropped_path = batch_paths[1]
        dropped_image_id = history[dropped_path.resolve()]
        drop_position = {"x": 380, "y": -165}
        flow_before_drop = engine.flow_manager.get_flow_by_name(restored.flow_name)
        nodes_before_drop = set(flow_before_drop.nodes)
        assert not gallery_action(node, "0" * 64, "load", **drop_position).succeeded()
        assert not gallery_action(node, dropped_image_id, "load", x=float("inf"), y=165).succeeded()
        assert set(flow_before_drop.nodes) == nodes_before_drop
        dropped = gallery_action(node, dropped_image_id, "load", **drop_position)
        assert dropped.succeeded(), dropped.result_details
        loader_name, = set(flow_before_drop.nodes) - nodes_before_drop
        assert loader_name == "HMB Image Loader"
        assert_gallery_loader(flow_before_drop.nodes[loader_name], dropped_path, additional_images[1].data, position=drop_position)
        renamed = send(engine, RenameObjectRequest(object_name=loader_name, requested_name="해안 원본"))
        loader_name = renamed.final_name
        assert loader_name == "해안 원본"
        loader_sink = send(engine, CreateNodeRequest(node_type="FixtureImageSink", node_name="Loader image consumer",
            specific_library_name=schema.name)).node_name
        send(engine, CreateConnectionRequest(source_node_name=loader_name, source_parameter_name="IMAGE_OUT",
            target_node_name=loader_sink, target_parameter_name="image"))
        preserved_edges.append((loader_name, "IMAGE_OUT", loader_sink))
        sink_image = flow_before_drop.nodes[loader_sink].get_parameter_value("image")
        assert sink_image is not None and Path(sink_image.value).samefile(dropped_path)
        standard = send(engine, CreateNodeRequest(node_type="LoadImage", specific_library_name=standard_schema.name))
        standard_node = flow_before_drop.nodes[standard.node_name]
        assert isinstance(standard_node, LoadImage)
        assert standard_node.get_parameter_by_name("HMB_IMAGE_LOADER_UI") is None
        assert assert_gallery(node, busy=False, paths=all_paths, selected_id=old_image_id) == history
        assert Path(connected_sink.get_parameter_value("image").value) == Path(original_path)
        assert before_selection == (len(creates), len(refreshes), len(downloads))
        await node._execute("retrieve")
        assert len(creates) == 6 and len(downloads) == 7
        assert assert_gallery(node, busy=False, paths=all_paths, selected_id=old_image_id) == history
        assert_output(node, batch_paths[0], checkpoint["task_id"], additional_images[0],
                      selected=(Path(original_path), original_image))

        serialized = send(engine, SerializeFlowToCommandsRequest(flow_name=restored.flow_name))
        before_counts = len(creates), len(refreshes), len(downloads)
        latest_checkpoint = node._checkpoint()
        current_entries = node._merge_gallery_checkpoint()
        current_files = {Path(item["path"]): Path(item["path"]).read_bytes() for item in current_entries}
        latest_card = node._checkpoint_images(latest_checkpoint)[0]
        assert gallery_action(node, latest_card["id"]).succeeded()
        selected_output = node.parameter_output_values["IMAGE_OUT"].value
        batch_output = [item.value for item in node.parameter_output_values["all_images"]]
        assert gallery_action(node, latest_card["id"], "remove").succeeded()
        assert gallery_action(node, latest_card["id"], "remove").succeeded()
        kept = [item for item in current_entries if item["id"] != latest_card["id"]]
        assert_gallery(node, busy=False, paths=[item["path"] for item in kept], selected_id="")
        assert node.parameter_output_values["IMAGE_OUT"].value == selected_output
        assert [item.value for item in node.parameter_output_values["all_images"]] == batch_output
        assert node._checkpoint() == latest_checkpoint
        assert not gallery_action(node, latest_card["id"]).succeeded()
        node._remember_checkpoint_images(latest_checkpoint)
        node._publish_gallery(refresh=True, persist=True)
        assert_gallery(node, busy=False, paths=[item["path"] for item in kept], selected_id="")
        for item in kept:
            assert gallery_action(node, item["id"], "remove").succeeded()
        assert_gallery(node, busy=False, paths=[], selected_id="")
        with_removals = send(engine, SerializeFlowToCommandsRequest(flow_name=restored.flow_name))
        send(engine, DeleteFlowRequest(flow_name=None))
        restored = send(engine, DeserializeFlowFromCommandsRequest(serialized_flow_commands=with_removals.serialized_flow_commands))
        node = engine.flow_manager.get_flow_by_name(restored.flow_name).nodes[first_name]
        assert_gallery(node, busy=False, paths=[], selected_id="")
        assert node.parameter_output_values["IMAGE_OUT"].value == selected_output
        assert [item.value for item in node.parameter_output_values["all_images"]] == batch_output
        assert node._checkpoint() == latest_checkpoint
        assert all(path.read_bytes() == content for path, content in current_files.items())
        assert_preserved_edges()
        assert before_counts == (len(creates), len(refreshes), len(downloads))

        # Re-save before switching models. On the next reopen the SDK can
        # replay inactive controls' UI details before their model profiles.
        edits = (
            (first_name, "use_google_search", seedream_key, "watermark", False),
            ("Personal Image 2", "watermark", nano_key, "use_google_search", True),
        )
        flow = engine.flow_manager.get_flow_by_name(restored.flow_name)
        for name, active, *_ in edits:
            assert option(flow.nodes[name], active) is True
            option(flow.nodes[name], active, False, write=True)
        resaved = send(engine, SerializeFlowToCommandsRequest(flow_name=restored.flow_name))
        send(engine, DeleteFlowRequest(flow_name=None))
        restored = send(engine, DeserializeFlowFromCommandsRequest(serialized_flow_commands=resaved.serialized_flow_commands))
        flow = engine.flow_manager.get_flow_by_name(restored.flow_name)
        for name, active, other_model, inactive, original in edits:
            assert option(flow.nodes[name], active) is False
            flow.nodes[name].set_parameter_value("model_id", other_model)
            assert option(flow.nodes[name], inactive) is original
        assert_preserved_edges()
        assert before_counts == (len(creates), len(refreshes), len(downloads))

        assert "HMB_IMAGE_GENERATION_HISTORY" in repr(serialized.serialized_flow_commands)
        assert "HMB_IMAGE_GENERATION_GALLERY" not in repr(serialized.serialized_flow_commands)
        send(engine, DeleteFlowRequest(flow_name=None))
        before_counts = len(creates), len(refreshes), len(downloads)
        restored = send(engine, DeserializeFlowFromCommandsRequest(serialized_flow_commands=serialized.serialized_flow_commands))
        assert before_counts == (len(creates), len(refreshes), len(downloads)), "Gallery reopen invoked a Broker operation"
        node = engine.flow_manager.get_flow_by_name(restored.flow_name).nodes[first_name]
        attach(node)
        await billing_selection(node, restored=True)
        assert assert_gallery(node, busy=False, paths=all_paths, selected_id=old_image_id) == history
        assert_output(node, batch_paths[0], checkpoint["task_id"], additional_images[0],
                      selected=(Path(original_path), original_image))
        assert_preserved_edges()
        loader = engine.flow_manager.get_flow_by_name(restored.flow_name).nodes[loader_name]
        assert loader.name == "해안 원본"
        await wait_for_loader(loader)
        assert_gallery_loader(loader, dropped_path, additional_images[1].data, position=drop_position)
        reopened_sink = engine.flow_manager.get_flow_by_name(restored.flow_name).nodes[loader_sink]
        assert Path(reopened_sink.get_parameter_value("image").value).samefile(dropped_path)
        assert isinstance(engine.flow_manager.get_flow_by_name(restored.flow_name).nodes[standard.node_name], LoadImage)
        node.set_parameter_value("prompt", "", initial_setup=True)
        click_generate(node)
        await settle_click(node)
        assert before_counts == (len(creates), len(refreshes), len(downloads)), "Invalid input invoked the Broker"
        assert assert_gallery(node, busy=False, paths=all_paths, selected_id=old_image_id) == history

        parallel_path = directory / "parallel.png"
        node.set_parameter_value("output_file", str(parallel_path), initial_setup=True)

        async def wait_for(predicate):
            async with asyncio.timeout(8):
                while not predicate():
                    await asyncio.sleep(0.01)

        try:
            for prompt in parallel_prompts:
                node.set_parameter_value("prompt", prompt, initial_setup=True)
                click_generate(node)
            await wait_for(lambda: all(entered.is_set() for entered, _ in parallel_barriers.values()))
            assert len(creates) == 6 + len(parallel_prompts) and len(downloads) == 7
            assert assert_gallery(node, busy=True, paths=all_paths, selected_id=old_image_id) == history
            concurrent = {payload["prompt"]: payload["client_request_id"] for payload in creates[-len(parallel_prompts):]}
            assert set(concurrent) == set(parallel_prompts) and len(set(concurrent.values())) == len(parallel_prompts)
            cards = gallery_snapshot(node, busy=True)["jobs"]
            assert {row["id"] for row in cards if row["state"] == "generating"} == set(concurrent.values())
            assert not any(row["state"] == "queued" for row in cards)
            node.set_parameter_value("prompt", "버튼을 누른 뒤 입력한 프롬프트", initial_setup=True)
            node.set_parameter_value("output_file", str(directory / "not-submitted.png"), initial_setup=True)
            parallel_barriers[parallel_prompts[-1]][1].set()
            await wait_for(lambda: len(json.loads(node.get_parameter_value("HMB_IMAGE_GENERATION_GALLERY"))["images"]) == len(all_paths) + 1)
            assert parallel_path.read_bytes() == original_image.data
            assert_gallery(node, busy=True, paths=[parallel_path, *all_paths], selected_id=old_image_id)
            cards = gallery_snapshot(node, busy=True)["jobs"]
            assert {row["id"] for row in cards if row["state"] == "generating"} == {concurrent[prompt] for prompt in parallel_prompts[:-1]}
        finally:
            for _, release in parallel_barriers.values():
                release.set()
        while node._button_futures:
            await asyncio.wait_for(asyncio.gather(*(asyncio.wrap_future(future)
                for future in tuple(node._button_futures))), 12)
        assert len(creates) == 6 + len(parallel_prompts) and len(downloads) == 7 + len(parallel_prompts)
        completed = gallery_snapshot(node, busy=False)
        assert not any(row["state"] in {"generating", "queued"} for row in completed["jobs"])
        assert completed["selected_image_id"] == old_image_id
        distinct_outputs = {Path(File(row["url"]).resolve()) for row in completed["images"]} - set(history)
        assert len(distinct_outputs) == len(parallel_prompts) and parallel_path in distinct_outputs
        assert all(path.read_bytes() == original_image.data for path in distinct_outputs)
        assert Path(node.parameter_output_values["IMAGE_OUT"].value).samefile(original_path)
        assert not (directory / "not-submitted.png").exists()

        before_counts = len(creates), len(refreshes), len(downloads)
        node.after_node_deleted()
        click_generate(node)
        assert not node._button_futures
        assert before_counts == (len(creates), len(refreshes), len(downloads))
        assert not ATTEMPTS
        if evidence_path := os.environ.get("HMB_IMAGE_GENERATION_BUTTON_EVIDENCE"):
            Path(evidence_path).write_text(json.dumps(generation_button_elements, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"status": "PASS", "native_image_nodes": 5,
            "synthetic_creates": len(creates), "native_serialize_reopen": True,
            "same_task_retrievals": len(refreshes), "local_saves": len(downloads),
            "image_output_edges_restored": len(preserved_edges),
            "per_model_options_resolution_and_native_structure_restored": True,
            "active_and_inactive_options_after_resave": True,
            "generation_feedback_and_gallery": {"old_image_visible_in_flight": True,
                "images_after_second_render": len(history), "serialized_and_reopened": True,
                "same_path_original_preserved": True, "same_task_retrieval_no_duplicate": True,
                "history_preserved_after_invalid_request": True, "pre_gallery_save_restored": True,
                "native_selected_image_output": True, "existing_connected_sink_updated": True,
                "selection_persisted_after_retrieval_and_reopen": True, "unknown_selection_preserves_output": True,
                "drag_creates_hmb_image_loader_with_original_bytes_after_reopen": True,
                "removed_cards_stay_removed_after_recovery_and_reopen_with_originals_and_outputs_preserved": True,
                "renamed_loader_output_remains_connected": True},
            "generate_button": {"native_element": True, "below_prompt": True, "empty_prompt_creates": 0,
                "ready_and_reopened_creates": 2, "overlapping_clicks": len(parallel_prompts), "visible_per_request_spinners": True,
                "per_click_inputs_preserved": True, "shared_output_name_yields_distinct_originals": True,
                "locked_or_deleted": 0},
            "network_requests": 0, "paid_generation": False, "user_workflow_changes": 0}, sort_keys=True))
    finally:
        LibraryRegistry.unregister_library(standard_schema.name, event_manager=engine.event_manager)
        LibraryRegistry.unregister_library(schema.name, event_manager=engine.event_manager)


def main():
    previous = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="hmb-image-host-sdk-") as folder:
        directory = Path(folder)
        env = {key: str(directory / key) for key in (
            "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
            "XDG_STATE_HOME", "GTN_ENGINE_CONFIG_DIR", "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR",
            "GTN_CONFIG_WORKSPACE_DIRECTORY", "HMB_IMAGE_PROJECTS_ROOT")}
        for path in env.values():
            Path(path).mkdir()
        with mock.patch.dict(os.environ, env), ExitStack() as guard:
            os.chdir(directory)
            try:
                import _hmb_broker_config as broker_config
                import HMBImageGeneration as target
                guard.enter_context(mock.patch.object(broker_config, "load_broker_base_url", return_value="https://image-fixture.invalid/GripTapeServer"))
                for key in ("create_connection", "getaddrinfo"):
                    guard.enter_context(mock.patch.object(socket, key, deny))
                native_connect = socket.socket.connect

                def connect(sock, address):
                    caller = sys._getframe(1)
                    if caller.f_code.co_name == "_fallback_socketpair" and Path(caller.f_code.co_filename).name == "socket.py":
                        assert address[0] in {"127.0.0.1", "::1"}
                        return native_connect(sock, address)
                    return deny(sock, address)

                logging.disable(logging.CRITICAL)
                from griptape_nodes.retained_mode.engine import engine_scope
                with asyncio.Runner() as runner:
                    runner.get_loop()
                    with mock.patch.object(socket.socket, "connect", connect), mock.patch.object(socket.socket, "connect_ex", deny):
                        with engine_scope() as engine:
                            runner.run(run_in_fixture_workflow(engine, "PersonalImageFixture", exercise, directory))
            finally:
                logging.shutdown()
                os.chdir(previous)


if __name__ == "__main__":
    main()
