"""Isolated installed-SDK personal image lifecycle; transport/model always mocked.

Exercises native node parameters, output artifacts and saved command hydration.
It does not operate an open workflow or call a provider or production Broker.
"""
from __future__ import annotations

import asyncio
import base64
from copy import deepcopy
from dataclasses import replace
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock
import urllib.request

TESTS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", TESTS.parents[1])).resolve()
sys.path[:0] = [str(ROOT), str(TESTS)]
sys.dont_write_bytecode = True

import HMBImageGeneration as target
import _hmb_image_generation as protocol
from _hmb_broker_transport import _BrokerError
from PIL import Image
from griptape.artifacts import ImageUrlArtifact
from griptape_nodes.exe_types.core_types import ParameterMode
from griptape_nodes.exe_types.param_types.parameter_image import ParameterImage
from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
from griptape_nodes.retained_mode.engine import engine_scope
from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
from griptape_nodes.retained_mode.events.node_events import (
    CreateNodeRequest, DeleteNodeRequest, DeserializeNodeFromCommandsRequest, SendNodeMessageRequest,
    SerializeNodeToCommandsRequest,
)
from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
from griptape_nodes.serialization.values import decode_value

buffer = io.BytesIO()
Image.new("RGB", (19, 11), (34, 67, 120)).save(buffer, "PNG")
PNG = buffer.getvalue()
NANO_ID = protocol.NANO_BANANA_3_ID
NANO_KEY = f"google/{NANO_ID}"
NANO_LABEL = "nano banana3"
SEEDREAM_ID = "doubao-seedream-5-5-261028"
SEEDREAM_PROVIDER = "volcengine_ark"
SEEDREAM_KEY = f"{SEEDREAM_PROVIDER}/{SEEDREAM_ID}"
SEEDREAM_LABEL = "Seedream 5.5"
BILLING = dict(project_id="superwings12", project_name="슈퍼윙즈12", episode="e201")
LEGACY_RAW_CAPABILITIES = {
    "schema": protocol.CAPABILITIES_SCHEMA, "version": 1, "enabled": True,
    "project_episode_accounting": True,
    "persistence_scope": "personal_local", "client_request_lookup": True,
    "models": [dict(provider=provider, model_id=model, display_name=label,
                    enabled=True, credential_ready=True, tasks=["text-to-image", "image-to-image"],
                    aspect_ratios=["1:1", "16:9"], image_sizes=["1K", "2K"], output_formats=["png"],
                    max_reference_images=3, max_reference_bytes=1024 * 1024)
               for provider, model, label in (("google", NANO_ID, NANO_LABEL),
                    ("future-provider", "future-model", "Independent future model"))]}
def native_contract(raw):
    raw = deepcopy(raw)
    for model in raw['models']:
        if model['provider'] != 'google':
            continue
        model['provider_request_contract'] = protocol.GOOGLE_NATIVE_CONTRACT
        model['native_contract'] = {
            'output_formats': ['native'],
            'defaults': {**model.get('defaults', {}), 'output_format': 'native'},
            'option_schema': deepcopy(model.get('option_schema') or protocol.serialize_option_schema(
                'native-fixture-v1', protocol.BUILTIN_IMAGE_MODEL_PROFILES[0].options)),
            'max_reference_image_bytes': 7 * 1024 * 1024,
            'max_reference_bytes': model['max_reference_bytes'], 'max_result_images': 32}
    return raw

CAPABILITIES = protocol.parse_capabilities(native_contract(LEGACY_RAW_CAPABILITIES))


def option_capabilities(*, custom_seedream_options=False):
    """Synthetic advertised profiles, independent of bundled provider defaults."""
    properties = {
        "temperature": {"type": "number", "label": "Temperature", "default": 1.0,
                        "minimum": 0, "maximum": 2, "step": 0.1},
        "top_p": {"type": "number", "label": "Top P", "default": 0.95,
                  "minimum": 0, "maximum": 1, "step": 0.05},
        "use_google_search": {"type": "boolean", "label": "Google Search", "default": False},
        "mode": {"type": "string", "label": "Mode", "default": "fast", "enum": ["fast", "quality"]},
        "seed": {"type": "integer", "label": "Seed", "default": 0, "minimum": 0, "maximum": 100, "step": 1},
        "label": {"type": "string", "label": "Label", "default": "", "max_length": 64},
    }
    nano = deepcopy(LEGACY_RAW_CAPABILITIES["models"][0])
    nano.update(image_sizes=["1K", "2K", "4K"], aspect_ratios=["1:1", "16:9", "4:3"],
        defaults={"task": "text-to-image", "ratio": "1:1", "image_size": "1K", "output_format": "png"},
        option_schema={"schema": "hmb-image-model-options-v1", "revision": "nano-fixture-v1", "properties": properties})
    seedream = dict(nano, provider=SEEDREAM_PROVIDER, model_id=SEEDREAM_ID, display_name=SEEDREAM_LABEL,
        image_sizes=["1K", "1.5K", "2K"], aspect_ratios=["1:1", "16:9", "9:16"],
        defaults={"task": "text-to-image", "ratio": "16:9", "image_size": "2K", "output_format": "png"},
        option_schema={"schema": protocol.OPTION_SCHEMA, "revision": "seedream-fixture-v1", "properties": {
            "watermark": {"type": "boolean", "label": "Watermark", "default": True},
            "background": {"type": "string", "label": "Background", "default": "opaque",
                           "enum": ["opaque", "transparent"]},
        }})
    raw = deepcopy(LEGACY_RAW_CAPABILITIES)
    raw["models"] = [nano, seedream]
    if custom_seedream_options:
        seedream["option_schema"] = {"schema": protocol.OPTION_SCHEMA, "revision": "custom-seedream-fixture-v1", "properties": {
            "custom_mode": {"type": "string", "label": "Custom Enum", "default": "draft", "enum": ["draft", "quality"]},
            "custom_budget": {"type": "integer", "label": "Custom Integer", "default": 0, "minimum": 0, "maximum": 8},
            "custom_weight": {"type": "number", "label": "Custom Number", "default": 1.0, "minimum": 0, "maximum": 2},
            "custom_enabled": {"type": "boolean", "label": "Custom Boolean", "default": True},
            "custom_label": {"type": "string", "label": "Custom String", "default": "base", "max_length": 64},
        }}
    return protocol.parse_capabilities(native_contract(raw))


def forbidden(*_args, **_kwargs):
    raise AssertionError("Real network, provider generation or SDK File upload is forbidden in this test")


original_connect = socket.socket.connect
def local_connect(sock, address):
    # asyncio's native Windows event loop creates its own local socket pair.
    if isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1", "localhost"}:
        return original_connect(sock, address)
    return forbidden()


class Backend:
    def __init__(self):
        self.created = []
        self.capabilities = CAPABILITIES
        self.refreshed = []
        self.saved = []
        self.capability_calls = 0
        self.account_calls = 0
        self.error = None
        self.refresh_error = None
        self.capability_error = None
        self.account_error = None
        self.status = "succeeded"
        self.job_fields = {}
        self.save_error = None
        self.after_save = None
        self.result_bytes = {}
        self.failed_result_indices = set()
        self.block_capabilities = False
        self.capabilities_started = threading.Event()
        self.capabilities_release = threading.Event()
        self.block_create = False
        self.started = threading.Event()
        self.release = threading.Event()
        self.create_barriers = {}
        self.create_errors = {}
        self.outputs_by_prompt = {}

    def record(self, invocation, status="succeeded"):
        number = self.created.index(invocation) + 1
        output = self.outputs_by_prompt.get(invocation.payload()["prompt"], PNG)
        record = dict(schema=protocol.JOB_SCHEMA, version=1, status=status, job_id=f"job-personal-{number}",
            provider=invocation.provider, model=invocation.model_id, client_request_id=invocation.client_request_id,
            persistence_scope="personal_local", publish_to_reviews=False, **BILLING,
            result=dict(url="https://broker.invalid/api/assets/" + "a" * 43, mime_type="image/png",
                        sha256=hashlib.sha256(output).hexdigest()))
        if invocation.payload().get('provider_request_contract'):
            record['provider_request_contract'] = invocation.payload()['provider_request_contract']
        record.update(deepcopy(self.job_fields))
        return record

    def factory(self, *, server_url):
        backend = self
        class FakeBroker:
            def __init__(self):
                self.server_url = server_url
            def account_snapshot(self, *, connect=False):
                backend.account_calls += 1
                if backend.account_error:
                    raise backend.account_error
                return SimpleNamespace(connected=True, state="connected", account="offline-personal-user")
            def capabilities(self):
                backend.capability_calls += 1
                if backend.capability_error:
                    raise backend.capability_error
                backend.capabilities_started.set()
                if backend.block_capabilities and not backend.capabilities_release.wait(8):
                    raise AssertionError("Fixture did not release the blocked catalogue request")
                return backend.capabilities
            def create(self, invocation, *, is_alive=None, **kwargs):
                backend.created.append(invocation)
                backend.started.set()
                prompt = invocation.payload()["prompt"]
                if prompt in backend.create_barriers:
                    entered, release = backend.create_barriers[prompt]
                    entered.set()
                    if not release.wait(8):
                        raise AssertionError(f"Fixture did not release {prompt!r}")
                if prompt in backend.create_errors:
                    raise backend.create_errors[prompt]
                if backend.block_create:
                    if not backend.release.wait(8):
                        raise AssertionError("Fixture did not release the blocked image request")
                if backend.error:
                    raise backend.error
                return backend.record(invocation, backend.status)
            def refresh(self, job_id, *, client_request_id="", **kwargs):
                backend.refreshed.append((job_id, client_request_id))
                if backend.refresh_error:
                    raise backend.refresh_error
                invocation = next(value for value in backend.created if value.client_request_id == client_request_id)
                return backend.record(invocation, backend.status)
            def save_result(self, job, output_path, *, is_alive=None, result_index=0):
                backend.saved.append(job["job_id"])
                if backend.save_error:
                    raise backend.save_error
                if result_index in backend.failed_result_indices:
                    raise protocol.ImageGenerationError("Synthetic failed image download")
                invocation = next(item for item in backend.created if item.client_request_id == job["client_request_id"])
                default = backend.outputs_by_prompt.get(invocation.payload()["prompt"], PNG)
                saved = protocol.save_image_atomic(protocol.validate_image_bytes(backend.result_bytes.get(result_index, default)),
                    output_path, is_alive=is_alive)
                if backend.after_save:
                    backend.after_save()
                return saved
        return FakeBroker()


class PersonalImageNodeTests(unittest.TestCase):
    def test_queue_headers_survive_native_reopen_and_same_request_recovery(self):
        import _hmb_queue_admission as queue
        raw=json.loads((TESTS/'HMB_Maintenance_Queue_Fixture.json').read_text('utf-8'))
        raw["image_syntax"]["project_episode_accounting"] = True
        raw["image_syntax"]["models"][0].update(model_id=NANO_ID, display_name=NANO_LABEL)
        admission=queue.parse(raw)
        self.authored()
        self.backend.capabilities=replace(protocol.parse_capabilities(native_contract(raw['image_syntax'])),_queue_admission=admission)
        self.backend.error=protocol.ImageGenerationError('Synthetic response loss',submission_outcome_unknown=True)
        self.run_node()
        cp=self.node._checkpoint()
        self.assertEqual(cp['queue_only_headers'],admission.headers)
        self.assertEqual(len(self.backend.created),1)
        self.node=self.reopen_options_node(self.node)
        self.assertEqual(self.node._checkpoint()['queue_only_headers'],admission.headers)
        self.backend.error=None
        self.run_node()
        self.assertEqual(len(self.backend.created),1)
        self.assertEqual(self.node._checkpoint()['queue_only_headers'],admission.headers)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="hmb-personal-image-sdk-")
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        environment = {name: str(self.folder / name) for name in (
            "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "LOCALAPPDATA", "APPDATA")}
        self.patches = [mock.patch.dict(os.environ, environment),
            mock.patch.object(socket, "create_connection", forbidden),
            mock.patch.object(socket.socket, "connect", local_connect),
            mock.patch.object(urllib.request, "urlopen", forbidden),
            mock.patch.object(urllib.request.OpenerDirector, "open", forbidden),
            mock.patch.object(target.broker_config, "load_broker_base_url", return_value="https://broker.invalid")]
        if not self._testMethodName.startswith("test_billing_"):
            self.patches.append(mock.patch.object(target.HMBImageGeneration, "_billing_for_run", return_value=BILLING.copy()))
        for patch in self.patches:
            patch.start()
            self.addCleanup(patch.stop)
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.shutdown)
        scope = engine_scope()
        self.engine = scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)
        self.engine.event_manager.initialize_queue()
        result = self.engine.handle_request(EnsureWorkflowAndFlowRequest(flow_name="PersonalImageOffline"))
        self.assertTrue(result.succeeded(), str(result.result_details))
        if hasattr(self.engine, "bind_workflow"):
            self.enterContext(self.engine.bind_workflow(self.engine.open_workflows.get(result.workflow_id)))
        self.flow = self.engine.flow_manager.get_flow_by_name(result.flow_name)
        self.schema = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_text("utf-8-sig"))
        self.library = LibraryRegistry.generate_new_library(self.schema)
        self.addCleanup(LibraryRegistry.unregister_library, self.schema.name, event_manager=self.engine.event_manager)
        definition = next(item for item in self.schema.nodes if item.class_name == "HMBImageGeneration")
        self.library.register_lazy_node_type(definition.class_name, definition.metadata, lambda: target.HMBImageGeneration)
        self.backend = Backend()
        self.node = self.create("Personal image")

    def send(self, request):
        request.broadcast_result = False
        result = self.engine.handle_request(request)
        self.assertTrue(result.succeeded(), str(result.result_details))
        return result

    def configure(self, node):
        node._broker_factory = self.backend.factory
        node._output_file.build_file = lambda **kwargs: SimpleNamespace(resolve=lambda: str(self.folder / "image.png"))
        node.publish_update_to_parameter = mock.Mock()
        return node

    def create(self, name):
        result = self.send(CreateNodeRequest(node_type="HMBImageGeneration", specific_library_name=self.schema.name,
            node_name=name, create_error_proxy_on_failure=False))
        return self.configure(self.engine.node_manager.get_node_by_name(result.node_name))

    def run_node(self, node=None, action="run"):
        asyncio.run((node or self.node)._execute(action))

    def authored(self):
        self.node.set_parameter_value("prompt", "Keep the exact authored image prompt {literal} 0 OFF")

    def references(self, values):
        parameter = self.node.get_parameter_by_name("reference_images")
        parameter.ensure_length(len(values))
        for child, value in zip(parameter.get_child_parameters(), values, strict=True):
            self.node.set_parameter_value(child.name, value)

    def option_parameter(self, key, node=None):
        node = node or self.node
        name = node._active_option_parameters[key]
        parameter = node.get_parameter_by_name(name)
        self.assertIsNotNone(parameter, key)
        return parameter

    def set_option(self, key, value, node=None):
        node = node or self.node
        node.set_parameter_value(self.option_parameter(key, node).name, value)

    def option_value(self, key, node=None):
        node = node or self.node
        return node.get_parameter_value(self.option_parameter(key, node).name)

    def model_settings(self, node=None):
        value = deepcopy((node or self.node).get_parameter_value("image_model_settings"))
        self.assertEqual(value["schema"], "hmb-image-model-settings-v1")
        self.assertIsInstance(value["models"], dict)
        return value

    def reopen_options_node(self, node):
        pool = {}
        serialized = self.send(SerializeNodeToCommandsRequest(node_name=node.name,
            unique_parameter_uuid_to_values=pool, serialize_all_parameter_values=True))
        name = node.name
        self.send(DeleteNodeRequest(node_name=name))
        commands = deepcopy(serialized.serialized_node_commands)
        commands.create_node_command.node_name = name
        commands.create_node_command.override_parent_flow_name = self.flow.name
        result = self.send(DeserializeNodeFromCommandsRequest(serialized_node_commands=commands))
        reopened = self.configure(self.engine.node_manager.get_node_by_name(result.node_name))
        for indirect in serialized.set_parameter_value_commands:
            request = deepcopy(indirect.set_parameter_value_command)
            request.node_name = reopened.name
            request.value = decode_value(deepcopy(pool[indirect.unique_value_uuid]))
            request.initial_setup = True
            self.send(request)
        return reopened

    def assert_success(self, node=None):
        node = node or self.node
        self.assertTrue(node._execution_succeeded, node.parameter_output_values.get("result_details"))
        self.assertEqual(node.get_parameter_value("image_recovery")["status"], "succeeded")
        artifact = node.parameter_output_values["IMAGE_OUT"]
        self.assertIsInstance(artifact, ImageUrlArtifact)
        self.assertEqual(Path(artifact.value).read_bytes(), PNG)
        self.assertEqual(node.parameter_output_values["image_url"].value, artifact.value)
        self.assertFalse(node._busy)
        return artifact

    def test_stalled_billing_recovers_without_submission(self):
        import _hmb_shot_basket as basket
        node = self.node

        async def stall(*args, **kwargs):
            await asyncio.Event().wait()

        async def scenario():
            with mock.patch.object(target, "_BILLING_READ_TIMEOUT", .02), \
                    mock.patch.object(basket, "read_only_shot_catalog", stall):
                node._billing_loading = True
                await asyncio.wait_for(node._read_billing_catalog("", node._billing_revision), 1)
            self.assertFalse(node._billing_loading)
            self.assertIn("새로고침", node._billing_notice)
            self.assertFalse(node._billing_view()["ready"])
            with mock.patch.object(basket, "read_only_shot_catalog",
                    return_value=dict(projects=[dict(id="superwings12")], available=True,
                                      project_id="superwings12", tasks=[dict(episode="e201")])):
                await node._read_billing_catalog("superwings12", node._billing_revision)
            self.assertEqual(node._billing_projects, {"superwings12":["e201"]})
            self.assertFalse(node._billing_notice)
        with mock.patch.object(target, "_asset_billing", return_value=("", "", "")):
            node._sync_billing_source()
            asyncio.run(scenario())
        self.assertFalse(self.backend.created)

    def test_billing_manual_choices_freeze_and_recovery(self):
        import _hmb_shot_basket as basket
        node = self.node
        self.authored()
        self.run_node()
        self.assertEqual(self.backend.capability_calls, 0)
        self.assertFalse(self.backend.created)

        async def read(engine, project, *, refresh, ensure_current):
            ensure_current()
            return dict(available=True, project_id=project, projects=[dict(id=k) for k in
                ("Katuri8", "superwings12", "unknown")], tasks=[dict(episode=e) for e in
                (["e201", "e201", "e000", "e202", "blank"] if project == "superwings12" else ["e003"])])

        async def scenario():
            async def command(action, **fields):
                payload = dict(schema=target._GALLERY_ACTION_SCHEMA, action=action,
                               gallery_runtime_id=node._gallery_runtime_id, billing_revision=node._billing_revision)
                payload.update(fields)
                self.send(SetParameterValueRequest(node_name=node.name, parameter_name=target._IMAGE_GALLERY,
                                                    value=json.dumps(payload)))
                async with asyncio.timeout(4):
                    while node._billing_loading:
                        await asyncio.sleep(.01)
                return json.loads(node.get_parameter_value(target._IMAGE_GALLERY))["billing"]

            with mock.patch.object(self.engine.event_manager, "_event_loop", asyncio.get_running_loop()), \
                 mock.patch.object(basket, "read_only_shot_catalog", read):
                initial = await command("billing_refresh", gallery_runtime_id="", billing_revision=0)
                self.assertFalse(initial["ready"])
                self.assertEqual([p["project_id"] for p in initial["projects"]], ["katuri8","superwings12"])
                self.assertFalse((await command("billing", project_id="", episode="e201"))["ready"])
                first = await command("billing", project_id="superwings12", episode="")
                self.assertFalse(first["ready"])
                self.assertEqual(first["projects"][1]["episodes"], ["e201","e202"])
                rejected = await command("billing", project_id="superwings12", episode="e999")
                self.assertFalse(rejected["ready"])
                self.assertFalse((await command("billing", project_id="superwings12", episode="e201",
                                               billing_revision=0))["ready"])
                ready = await command("billing", project_id="superwings12", episode="e201")
                self.assertTrue(ready["ready"])
                self.assertEqual(node._billing_for_run(), BILLING)
                self.backend.block_capabilities = True
                running = asyncio.create_task(node._execute("run"))
                self.assertTrue(await asyncio.to_thread(self.backend.capabilities_started.wait, 4))
                try:
                    cleared = await command("billing", project_id="katuri8", episode="")
                    self.assertFalse(cleared["ready"])
                    self.assertEqual(cleared["episode"], "")
                    self.assertTrue((await command("billing", project_id="katuri8", episode="e003"))["ready"])
                finally:
                    self.backend.capabilities_release.set()
                await running
                self.assert_success()
                self.assertEqual(node._checkpoint()["billing"], BILLING)
                self.assertEqual(self.backend.created[0].payload()["episode"], "e201")
                self.assertEqual(node._billing_for_run()["episode"], "e003")
                await command("generate", job_id="b"*32, billing_revision=ready["revision"])
                self.assertEqual(len(self.backend.created), 1)
                await command("billing", project_id="", episode="")
                await node._execute("retrieve")
                self.assert_success()
                self.assertEqual(len(self.backend.created), 1)
                self.assertEqual(node._checkpoint()["billing"], BILLING)
        asyncio.run(scenario())

    def test_billing_manual_cut_and_mixed_episode_guard(self):
        import _hmb_shot_routing as routing
        members = [dict(gp_shot_uuid="slot", origin="manual", source_name="e202_s075c001-s076c003__")]
        state = dict(project_id="superwings12", shot_routing=dict(channel_uuid="channel"),
                     shot_hierarchy=dict(members=members))
        asset = SimpleNamespace(metadata={}, _current_state=lambda: state, _hmb_project_identity=lambda: None,
                                _hmb_shot_hierarchy_snapshot=lambda *_: state["shot_hierarchy"])
        with mock.patch.object(routing, "_same_flow_nodes", return_value=("fixture", [asset])):
            self.assertEqual(self.node._billing_for_run()["episode"], "e202")
            members.append(dict(gp_shot_uuid="other", origin="manual", source_name="e206s005c001"))
            with self.assertRaises(protocol.ImageGenerationError):
                self.node._billing_for_run()
            members.pop(0)
            self.assertEqual(self.node._billing_for_run()["episode"], "e206")
            members.clear()
            with self.assertRaises(protocol.ImageGenerationError):
                self.node._billing_for_run()
            self.assertFalse(self.backend.created)

    def test_billing_switch_during_input_capture_never_charges_another_episode(self):
        self.authored()
        node = self.node
        with mock.patch.object(target, "_asset_billing", return_value=("superwings12", "e201", "")):
            self.assertEqual(node._billing_for_run(), BILLING)
        identity = dict(gallery_runtime_id=node._gallery_runtime_id, billing_revision=node._billing_revision)
        with mock.patch.object(target, "_asset_billing", return_value=("superwings12", "e202", "")):
            with self.assertRaises(protocol.ImageGenerationError) as failure:
                node._prepare_operation("run", billing_action=identity)
            self.assertEqual(failure.exception.code, "IMAGE_ACCOUNTING_CHANGED")
            self.assertFalse(node._active_operations)
            self.assertFalse(self.backend.created)
            self.assertEqual(self.backend.capability_calls, 0)
            self.assertEqual(node._billing_view()["episode"], "e202")

    def test_billing_unsupported_server_and_stale_catalog(self):
        self.authored()
        self.backend.capabilities = replace(self.backend.capabilities, project_episode_accounting=False)
        with mock.patch.object(target, "_asset_billing", return_value=("superwings12", "e201", "")):
            self.run_node()
            self.assertFalse(self.backend.created)
            self.assertEqual(self.backend.capability_calls, 1)
            self.assertEqual(self.node._billing_for_run(), BILLING)
        with mock.patch.object(target, "_asset_billing", return_value=("katuri8", "", "")):
            with self.assertRaises(protocol.ImageGenerationError):
                self.node._billing_for_run()
            self.assertTrue(self.node._billing_view()["project_locked"])
        with mock.patch.object(target, "_asset_billing", return_value=("", "", "확인 필요")):
            self.run_node()
            self.assertFalse(self.backend.created)
            self.assertEqual(self.backend.capability_calls, 1)

    def test_construct_edit_and_model_change_are_offline_personal(self):
        names = {parameter.name for parameter in self.node.parameters}
        # The billing picker must not expose wire fields as raw, connectable inputs.
        self.assertFalse({"provider", "project_id", "project_name", "episode", "shot", "shot_id",
                          "shot_name", "agent", "api_key"} & names)
        self.assertFalse(self.backend.created)
        self.assertEqual(self.backend.capability_calls, 0)
        resolution = self.node.get_parameter_by_name("image_size")
        ratio = self.node.get_parameter_by_name("ratio")
        self.assertEqual(resolution.ui_options.get("simple_dropdown"), ["1K", "2K", "4K", "8K"])
        self.assertIn("1:8", ratio.ui_options.get("simple_dropdown"))
        self.assertEqual(self.node.get_parameter_value("ratio"), "16:9")
        self.assertEqual(self.node.get_parameter_value("image_size"), "1K")
        self.node.set_parameter_value("image_size", "8K")
        self.node.set_parameter_value("ratio", "1:1")
        self.node.set_parameter_value("image_model", SEEDREAM_LABEL)
        self.assertEqual(resolution.ui_options.get("simple_dropdown"), ["1K", "1.5K", "2K"])
        self.assertIn("21:9", ratio.ui_options.get("simple_dropdown"))
        self.assertNotIn("1:8", ratio.ui_options.get("simple_dropdown"))
        self.assertEqual(self.node.get_parameter_value("ratio"), "16:9")
        self.assertEqual(self.node.get_parameter_value("image_size"), "2K")
        self.node.set_parameter_value("image_size", "1.5K")
        self.node.set_parameter_value("image_model", NANO_LABEL)
        self.assertEqual(self.node.get_parameter_value("image_size"), "8K")
        self.assertEqual(self.node.get_parameter_value("ratio"), "1:1")
        self.assertEqual(self.backend.capability_calls, 0)
        self.node.set_parameter_value("image_size", "2K")
        self.authored()
        self.run_node(action="connect")
        self.assertEqual(self.backend.account_calls, 1)
        self.assertEqual(self.backend.capability_calls, 1)
        self.node.set_parameter_value("model_id", "future-provider/future-model")
        self.assertEqual(self.backend.capability_calls, 1, "Selecting a cached model repeated network discovery")
        self.assertEqual(self.node._choices["model_id"].choices, [NANO_KEY, SEEDREAM_KEY, "future-provider/future-model"])
        self.assertEqual(self.node.get_parameter_value("image_model"), "Independent future model")
        self.run_node()
        self.assert_success()
        self.assertEqual(self.backend.created[-1].payload()["model"], "future-model")
        self.node.set_parameter_value("model_id", "future-provider/not-advertised")
        self.run_node()
        self.assertEqual(len(self.backend.created), 1, "An unadvertised model cannot create a new task")
        self.node.set_parameter_value("image_model", NANO_LABEL)
        self.run_node()
        self.assert_success()
        payload = self.backend.created[-1].payload()
        self.assertEqual(payload["model"], NANO_ID)
        self.assertEqual(payload["provider"], "google")
        self.assertEqual({k: payload[k] for k in BILLING}, BILLING)
        self.assertIs(payload["publish_to_reviews"], False)
        self.assertEqual(payload["persistence_scope"], "personal_local")

    def test_extra_model_collision_option_and_saved_task_require_current_contract(self):
        self.authored()
        raw = native_contract(LEGACY_RAW_CAPABILITIES)
        extra = raw["models"].pop()
        extra.update(display_name=NANO_LABEL, output_formats=["png", "jpeg", "webp"],
                     defaults={"output_format":"jpeg"}, option_schema={"schema":protocol.OPTION_SCHEMA,
                     "revision":"added-v1", "properties":{"scale":{"type":"integer", "default":0}}})
        raw["additional_models"] = [{"provider":"broken"}, extra]
        self.backend.capabilities = protocol.parse_capabilities(raw)
        self.run_node(action="connect")
        label = NANO_LABEL + " (future-provider/future-model)"
        self.assertIn(label, self.node._choices["image_model"].choices)
        self.node.set_parameter_value("image_model", label)
        self.assertEqual(self.node.get_parameter_value("model_id"), "future-provider/future-model")
        self.assertEqual(self.node.get_parameter_value("output_format"), "jpeg")
        self.node.set_parameter_value("output_format", "png")
        self.node = self.reopen_options_node(self.node)
        self.assertEqual(self.node.get_parameter_value("model_id"), "future-provider/future-model")
        self.run_node()
        self.assert_success()
        payload = self.backend.created[0].payload()
        self.assertEqual((payload["provider"], payload["model"], payload["task"], payload["output_format"]),
                         ("future-provider", "future-model", "text-to-image", "png"))
        self.assertEqual(payload["model_options"], {"scale":0})
        raw["additional_models"] = []
        self.backend.capabilities = protocol.parse_capabilities(raw)
        self.run_node()
        self.assertEqual(len(self.backend.created), 1)
        self.assertIn("등록되지 않았습니다", self.node.get_parameter_value("result_details"))

    def test_compact_native_ui_uses_gallery_and_one_image_socket_with_collapsed_status(self):
        header = self.node.get_parameter_by_name("HMB_IMAGE_GENERATION_UI")
        self.assertIsNotNone(header)
        self.assertFalse(header.serializable)
        self.assertEqual(header.allowed_modes, {ParameterMode.PROPERTY})
        self.assertIs(header.ui_options.get("expandable"), False,
            "A widget without expandable=False becomes a weighted grow row in the editor")
        self.assertIs(header.ui_options.get("resizable"), False)
        for key in ("height", "min_height", "max_height", "widget_height"):
            self.assertEqual(header.ui_options.get(key), 64, key)
        status = self.node.status_component.get_parameter_group()
        self.assertEqual(status.name, "Status")
        self.assertIs(status.ui_options.get("collapsed"), True)
        status_names = {child.name for child in status.children}
        self.assertTrue({"was_successful", "result_details", "resume_task_id", "generation_id",
            "generation_status", "broker_status", "broker_connect_refresh", "generation_refresh", "image_notice"} <= status_names)
        for name in ("resume_task_id", "generation_id", "generation_status", "broker_status", "was_successful", "result_details"):
            parameter = self.node.get_parameter_by_name(name)
            self.assertEqual(parameter.allowed_modes, {ParameterMode.PROPERTY}, name)
        previews = [parameter.name for parameter in self.node.parameters if isinstance(parameter, ParameterImage)
            and ParameterMode.OUTPUT in parameter.allowed_modes and not parameter.hide and not parameter.hide_property]
        self.assertEqual(previews, [])
        gallery = self.node.get_parameter_by_name("HMB_IMAGE_GENERATION_GALLERY")
        self.assertEqual(gallery.allowed_modes, {ParameterMode.PROPERTY})
        canonical = self.node.get_parameter_by_name("IMAGE_OUT")
        alias = self.node.get_parameter_by_name("image_url")
        self.assertEqual(canonical.allowed_modes, {ParameterMode.PROPERTY, ParameterMode.OUTPUT})
        self.assertFalse(canonical.hide)
        self.assertTrue(canonical.hide_property)
        self.assertFalse(canonical.ui_options.get("hide_handles"))
        self.assertEqual(alias.allowed_modes, {ParameterMode.PROPERTY, ParameterMode.OUTPUT})
        self.assertTrue(alias.hide)
        self.assertTrue(alias.ui_options.get("hide_handles"))
        for name in ("model_id", "task", "ratio", "image_size", "output_format"):
            parameter = self.node.get_parameter_by_name(name)
            self.assertIn(ParameterMode.INPUT, parameter.allowed_modes)
            self.assertTrue(parameter.ui_options.get("hide_handles"), name)
        self.assertIn(ParameterMode.INPUT, self.node.get_parameter_by_name("prompt").allowed_modes)
        self.assertIn(ParameterMode.INPUT, self.node.get_parameter_by_name("reference_images").allowed_modes)
        self.assertFalse(self.backend.created)
        self.assertEqual(self.backend.capability_calls, 0)

    def test_model_display_names_keep_exact_saved_and_wire_ids(self):
        self.assertEqual(self.node.get_parameter_value("image_model"), NANO_LABEL)
        self.assertEqual(self.node._choices["image_model"].choices, [NANO_LABEL, SEEDREAM_LABEL])
        canonical = self.node.get_parameter_by_name("model_id")
        self.assertTrue(canonical.hide)
        self.assertTrue(canonical.hide_property)
        self.assertTrue(canonical.serializable)
        display = self.node.get_parameter_by_name("image_model")
        self.assertFalse(display.serializable)
        self.assertEqual(display.allowed_modes, {ParameterMode.PROPERTY})
        self.backend.capabilities = option_capabilities()
        self.run_node(action="connect")
        self.authored()
        calls = self.backend.capability_calls
        for label, provider, model in ((NANO_LABEL, "google", NANO_ID), (SEEDREAM_LABEL, SEEDREAM_PROVIDER, SEEDREAM_ID)):
            self.node.set_parameter_value("image_model", label)
            self.assertEqual(self.node.get_parameter_value("model_id"), provider + "/" + model)
            self.assertEqual(self.node._choices["image_task"].choices, ["Auto", "Text to Image", "Image to Image"])
            self.assertEqual(self.node.get_parameter_value("image_task"), "Auto")
            self.assertTrue(self.node.get_parameter_by_name("task").hide)
            self.assertEqual(self.backend.capability_calls, calls)
            self.assertIn(provider + "/" + model, self.node.get_parameter_by_name("image_model").tooltip)
            self.run_node()
            self.assert_success()
            self.assertEqual(self.backend.created[-1].payload()["model"], model)
            self.assertEqual(self.backend.created[-1].payload()["provider"], provider)
            calls = self.backend.capability_calls

    def test_nano_banana_3_retains_exact_choice_and_requires_live_readiness(self):
        model_id = NANO_ID
        label = NANO_LABEL
        self.node.set_parameter_value("image_model", label)
        self.authored()
        self.assertEqual(self.node.get_parameter_value("model_id"), "google/" + model_id)
        self.assertEqual(self.backend.capability_calls, 0)
        self.node = self.reopen_options_node(self.node)
        self.assertEqual(self.node.get_parameter_value("image_model"), label)
        self.assertEqual(self.node.get_parameter_value("model_id"), "google/" + model_id)
        self.assertIn(f"{label} · 서버 연결 · 모델 새로고침에서 모델 사용 가능 여부를 확인하세요.",
            self.node.parameter_output_values["broker_status"])

        raw = deepcopy(LEGACY_RAW_CAPABILITIES)
        model = dict(raw["models"][0], model_id=model_id, display_name="Broker-provided model name")
        raw["models"].pop(0)
        for candidate, expected in ((None, "등록되지 않았습니다"), (dict(model, enabled=False), "비활성화"),
                (dict(model, credential_ready=False), "API 키가 준비되지 않았습니다")):
            with self.subTest(candidate=candidate):
                self.backend.capabilities = protocol.parse_capabilities(raw if candidate is None else
                    dict(raw, models=[*raw["models"], candidate]))
                with mock.patch.object(self.node, "_prepare_references", side_effect=AssertionError("Model is unavailable")) as prepare:
                    self.run_node()
                    prepare.assert_not_called()
                self.assertFalse(self.backend.created)
                details = self.node.get_parameter_value("result_details")
                self.assertIn(expected, details)
                self.assertIn(label, details)
                self.assertNotIn(model["display_name"], details)
                self.assertIn(label, self.node._choices["image_model"].choices)
                self.assertEqual(self.node.get_parameter_value("model_id"), "google/" + model_id)

        advertised = dict(raw, models=[dict(model, option_schema={"schema": protocol.OPTION_SCHEMA,
            "revision": "fixture-nano-banana-3", "properties": {}})])
        self.backend.capabilities = protocol.parse_capabilities(native_contract(advertised))
        self.run_node(action="connect")
        self.assertEqual(self.node.get_parameter_value("image_model"), label)
        self.assertEqual(self.node.parameter_output_values["broker_status"], f"사용 가능 · {label}")
        self.assertNotIn(model["display_name"], self.node._choices["image_model"].choices)
        self.run_node()
        self.assert_success()
        payload = self.backend.created[-1].payload()
        self.assertEqual((payload["provider"], payload["model"]), ("google", model_id))
        self.assertEqual(payload["provider_request_contract"], protocol.GOOGLE_NATIVE_CONTRACT)
        self.assertEqual(payload["output_format"], "native")
        self.assertEqual(len(self.backend.created), 1)

    def test_model_labels_preserve_per_model_options_and_saved_reopen(self):
        self.backend.capabilities = option_capabilities()
        self.run_node(action="connect")
        self.node.set_parameter_value("image_model", NANO_LABEL)
        self.node.set_parameter_value("image_size", "4K")
        self.set_option("temperature", 0.0)
        self.node.set_parameter_value("image_model", SEEDREAM_LABEL)
        self.node.set_parameter_value("image_size", "1.5K")
        self.set_option("watermark", False)
        self.node.set_parameter_value("image_task", "Image to Image")
        before = self.model_settings()
        reopened = self.reopen_options_node(self.node)
        self.assertEqual(reopened.get_parameter_value("image_model"), SEEDREAM_LABEL)
        self.assertEqual(reopened.get_parameter_value("model_id"), SEEDREAM_KEY)
        self.assertEqual(reopened.get_parameter_value("image_size"), "1.5K")
        self.assertIs(self.option_value("watermark", reopened), False)
        self.assertEqual(reopened.get_parameter_value("image_task"), "Image to Image")
        reopened.set_parameter_value("image_model", NANO_LABEL)
        self.assertEqual(reopened.get_parameter_value("image_size"), "4K")
        self.assertEqual(self.option_value("temperature", reopened), 0.0)
        self.assertEqual(self.model_settings(reopened), before)
        self.assertFalse(self.backend.created)

    def test_legacy_canonical_model_hydration_updates_display_without_network(self):
        canonical = self.node.get_parameter_by_name("model_id")
        canonical.update_ui_options({"hide": False, "hide_property": False})
        self.node.set_parameter_value("model_id", "google/gemini-3.1-flash-image", initial_setup=True)
        self.assertTrue(canonical.hide)
        self.assertTrue(canonical.hide_property)
        self.assertEqual(self.node.get_parameter_value("image_model"), "Nano Banana 2 (기존 결과 조회)")
        self.node.set_parameter_value("model_id", "google/gemini-3-pro-image", initial_setup=True)
        self.assertEqual(self.node.get_parameter_value("image_model"), "Nano Banana Pro (기존 결과 조회)")
        self.node.set_parameter_value("model_id", "google/gemini-nano-banana-2.1", initial_setup=True)
        self.assertEqual(self.node.get_parameter_value("image_model"), "Nano Banana 2.1 (기존 결과 조회)")
        self.assertEqual(self.node.get_parameter_value("model_id"), "google/gemini-nano-banana-2.1")
        self.node.set_parameter_value("model_id", "future-provider/not-advertised", initial_setup=True)
        self.assertEqual(self.node.get_parameter_value("image_model"), "future-provider/not-advertised (기존 결과 조회)")
        self.assertFalse(self.backend.created)
        self.assertEqual(self.backend.capability_calls, 0)

    def test_nano_banana_3_display_rename_preserves_a_saved_model(self):
        previous_label = "나노바나나 3.0"
        with (mock.patch.object(target, "_NANO_BANANA_3_LABEL", previous_label),
              mock.patch.dict(target._FIXED_MODEL_LABELS, {NANO_KEY: previous_label})):
            saved = self.create("Before display rename")
            self.assertEqual(saved.get_parameter_value("image_model"), previous_label)
            saved.set_parameter_value("image_task", "Image to Image")
        reopened = self.reopen_options_node(saved)
        self.assertEqual(reopened.get_parameter_value("model_id"), NANO_KEY)
        self.assertEqual(reopened.get_parameter_value("image_task"), "Image to Image")
        self.assertEqual(reopened.get_parameter_value("image_model"), NANO_LABEL)
        self.assertEqual(reopened._choices["image_model"].choices, [NANO_LABEL, SEEDREAM_LABEL])
        caps = option_capabilities()
        self.backend.capabilities = replace(caps, models=(replace(caps.models[0], display_name=previous_label), caps.models[1]))
        self.run_node(reopened, "connect")
        self.assertEqual(reopened.get_parameter_value("image_model"), NANO_LABEL)
        self.assertFalse(self.backend.created)

    def test_duplicate_or_stale_model_label_never_changes_model_identity(self):
        caps = option_capabilities()
        duplicate = replace(caps.models[-1], display_name=NANO_LABEL)
        self.backend.capabilities = replace(caps, models=(*caps.models[:-1], duplicate))
        self.run_node(action="connect")
        self.assertEqual(self.node._choices["image_model"].choices, [NANO_LABEL, SEEDREAM_LABEL])
        self.node.set_parameter_value("image_model", SEEDREAM_LABEL)
        self.assertEqual(self.node.get_parameter_value("model_id"), SEEDREAM_KEY)
        self.node.set_parameter_value("image_model", "stale catalogue entry")
        self.assertEqual(self.node.get_parameter_value("image_model"), SEEDREAM_LABEL)
        self.assertEqual(self.node.get_parameter_value("model_id"), SEEDREAM_KEY)
        self.assertFalse(self.backend.created)

    def test_status_buttons_keep_the_original_native_callback_dispatch(self):
        details = SimpleNamespace(label="fixture")
        sentinel = object()
        for name, action in (("broker_connect_refresh", "connect"), ("generation_refresh", "retrieve")):
            with self.subTest(name=name), mock.patch.object(self.node, "_schedule", return_value=sentinel) as schedule:
                button = self.node.get_parameter_by_name(name)
                self.assertTrue(callable(button.on_click_callback))
                self.assertIs(button.on_click_callback(button, details), sentinel)
                schedule.assert_called_once_with(action, details)
                self.assertFalse(button.serializable)
        self.assertFalse(self.backend.created)

    def test_new_run_preserves_original_and_creates_new_request(self):
        self.authored()
        self.run_node()
        first = self.assert_success()
        original = Path(first.value).read_bytes()
        self.run_node()
        second = self.assert_success()
        self.assertNotEqual(first.value, second.value)
        self.assertEqual(Path(first.value).read_bytes(), original)
        self.assertEqual(len(self.backend.created), 2)
        self.assertNotEqual(self.backend.created[0].client_request_id, self.backend.created[1].client_request_id)

    def test_retrieve_existing_image_does_not_resubmit_or_copy(self):
        self.authored()
        self.run_node()
        first = self.assert_success()
        checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
        self.run_node(action="retrieve")
        self.assertEqual(self.assert_success().value, first.value)
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.saved), 1)
        self.assertEqual(self.node.get_parameter_value("image_recovery"), checkpoint)

    def test_model_refresh_success_or_failure_preserves_completed_image_and_status(self):
        self.authored()
        self.run_node()
        self.assert_success()
        checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
        preserved = {name: self.node.parameter_output_values.get(name) for name in (
            "IMAGE_OUT", "image_url", "generation_id", "generation_status", "was_successful", "result_details")}
        for failure in (None, "capabilities", "account"):
            with self.subTest(failure=failure):
                self.backend.capability_error = protocol.ImageGenerationError("Test catalogue temporarily unavailable") if failure == "capabilities" else None
                self.backend.account_error = protocol.ImageGenerationError("Test account login unavailable") if failure == "account" else None
                self.run_node(action="connect")
                self.assertTrue(self.node._execution_succeeded)
                self.assertEqual(self.node.get_parameter_value("image_recovery"), checkpoint)
                self.assertEqual({name: self.node.parameter_output_values.get(name) for name in preserved}, preserved)
                self.assertFalse(self.node._busy)
                self.assertEqual(len(self.backend.created), 1)
                self.assertEqual(len(self.backend.saved), 1)
                expected = ("사용 가능 ·" if failure is None else
                    "Test catalogue" if failure == "capabilities" else "Test account")
                self.assertIn(expected, self.node.parameter_output_values.get("broker_status", ""))

    def test_save_failure_retries_the_accepted_task_without_another_create(self):
        self.authored()
        self.backend.save_error = protocol.ImageGenerationError("simulated filesystem unavailable", code="IMAGE_SAVE_FAILED")
        self.run_node()
        checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
        self.assertEqual(checkpoint["status"], "succeeded")
        self.assertNotIn("saved_path", checkpoint)
        self.assertFalse(self.node._execution_succeeded)
        self.backend.save_error = None
        self.run_node()
        self.assert_success()
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.backend.refreshed[-1], (checkpoint["task_id"], checkpoint["client_request_id"]))

    def test_live_edits_during_discovery_change_only_the_next_run(self):
        self.backend.capabilities = option_capabilities()
        self.authored()
        self.node.set_parameter_value("ratio", "1:1")
        self.backend.block_capabilities = True
        async def scenario():
            running = asyncio.create_task(self.node.aprocess())
            self.assertTrue(await asyncio.to_thread(self.backend.capabilities_started.wait, 5))
            self.node.set_parameter_value("prompt", "A different later prompt")
            self.node.set_parameter_value("model_id", SEEDREAM_KEY)
            self.node.set_parameter_value("ratio", "16:9")
            self.backend.capabilities_release.set()
            await running
        asyncio.run(scenario())
        self.assert_success()
        first = self.backend.created[0].payload()
        self.assertEqual(first["prompt"], "Keep the exact authored image prompt {literal} 0 OFF")
        self.assertEqual(first["model"], NANO_ID)
        self.assertEqual(first["ratio"], "1:1")
        self.run_node()
        second = self.backend.created[1].payload()
        self.assertEqual(second["prompt"], "A different later prompt")
        self.assertEqual(second["model"], SEEDREAM_ID)
        self.assertEqual(second["ratio"], "16:9")

    def _submit_gallery_http_error(self, status):
        # Keep the real image Broker's create/refresh classification and job validation.
        bridge = mock.Mock(server_url="https://broker.invalid")
        bridge._request_json.side_effect = _BrokerError(
            "raw-body-must-not-leak", status_code=status, submission_outcome_unknown=status >= 500)
        broker = protocol.ImageGenerationBroker(bridge=bridge)
        broker._capabilities = CAPABILITIES
        broker.capabilities = mock.Mock(return_value=CAPABILITIES)
        self.node._broker_factory = mock.Mock(return_value=broker)
        self.authored()
        request_id = "f" * 32
        operation = self.node._prepare_operation("run", gallery_job_id=request_id)
        asyncio.run(self.node._run_operation(operation))
        bridge._request_json.assert_called_once()
        call = bridge._request_json.call_args
        self.assertEqual(call.args, ("POST", "/api/v1/generate/image"))
        self.assertEqual(call.kwargs["idempotency_key"], request_id)
        self.assertEqual({k: call.kwargs["payload"][k] for k in BILLING}, BILLING)
        checkpoint = self.node._checkpoint()
        self.assertEqual(checkpoint["client_request_id"], request_id)
        self.assertEqual(checkpoint["task_id"], request_id)
        self.assertNotIn("raw-body-must-not-leak", self.node.get_parameter_value("result_details"))
        self.assertFalse(self.node._busy)
        return bridge, checkpoint

    def test_rejected_429_never_refreshes_provisional_id_even_after_reopen(self):
        bridge, checkpoint = self._submit_gallery_http_error(429)
        self.assertEqual(checkpoint["status"], "rejected")
        self.assertEqual(self.node.parameter_output_values["generation_id"], "")
        details = self.node.get_parameter_value("result_details")
        self.assertIn("429", details)
        self.assertIn("거절", details)
        factory = self.node._broker_factory
        for action in ("retrieve", "run"):
            if action == "run":
                self.node = self.reopen_options_node(self.node)
                self.node._broker_factory = factory
                self.node.set_parameter_value("resume_task_id", checkpoint["client_request_id"])
            self.run_node(action=action)
            self.assertIn("거절", self.node.get_parameter_value("result_details"))
            self.assertEqual(self.node._checkpoint(), checkpoint)
            self.assertFalse(self.node._busy)
            bridge._request_json.assert_called_once()

    def test_conflict_without_response_body_retains_only_original_id(self):
        bridge, checkpoint = self._submit_gallery_http_error(409)
        self.assertEqual(checkpoint["status"], "submission_unknown")
        bridge._request_json.side_effect = _BrokerError("not_found", status_code=404)
        self.run_node()
        self.assertEqual(self.node._checkpoint(), checkpoint)
        self.assertEqual(bridge._request_json.call_args.args, ("POST", f"/api/v1/jobs/{checkpoint['client_request_id']}/refresh"))
        self.assertEqual(bridge._request_json.call_count, 2)

    def test_ambiguous_502_recovers_original_image_after_missing_lookup_without_resubmission(self):
        bridge, checkpoint = self._submit_gallery_http_error(502)
        self.assertEqual(checkpoint["status"], "submission_unknown")
        request_id = checkpoint["client_request_id"]
        self.assertEqual(self.node.parameter_output_values["generation_id"], request_id)
        bridge._request_json.side_effect = _BrokerError("not_found", status_code=404)
        self.run_node(action="retrieve")
        self.assertIn("404", self.node.get_parameter_value("result_details"))
        self.assertEqual(self.node._checkpoint(), checkpoint)
        url = bridge.server_url + "/api/assets/" + "a" * 43
        bridge._request_json.side_effect = None
        bridge._request_json.return_value = dict(schema=protocol.JOB_SCHEMA, version=1, status="succeeded",
            job_id="job-image-recovered", client_request_id=request_id, provider=checkpoint["provider"],
            model=checkpoint["model_id"], provider_request_contract=checkpoint.get("provider_request_contract"),
            persistence_scope="personal_local", publish_to_reviews=False, **BILLING,
            result=dict(url=url, mime_type="image/png", sha256=hashlib.sha256(PNG).hexdigest()))
        response = io.BytesIO(PNG)
        response.geturl = lambda: url
        bridge._load_access_token.return_value = "offline"
        bridge._opener.open.return_value = response
        self.run_node()
        self.assert_success()
        self.assertEqual(self.node._checkpoint()["task_id"], "job-image-recovered")
        self.assertEqual([call.args for call in bridge._request_json.call_args_list[1:]],
                         [("POST", f"/api/v1/jobs/{request_id}/refresh")] * 2)
        bridge._opener.open.assert_called_once()

    def test_unknown_create_is_retrieved_by_the_original_identity(self):
        self.authored()
        self.backend.error = protocol.ImageGenerationError("simulated accepted timeout", submission_outcome_unknown=True)
        self.run_node()
        checkpoint = self.node.get_parameter_value("image_recovery")
        self.assertEqual(checkpoint["status"], "submission_unknown")
        self.assertEqual(checkpoint["task_id"], self.backend.created[0].client_request_id)
        self.backend.error = None
        self.run_node()
        self.assert_success()
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.backend.refreshed[0], (checkpoint["task_id"], checkpoint["client_request_id"]))

    def test_login_failure_preserves_unknown_task_for_same_task_recovery(self):
        self.authored()
        self.backend.error = protocol.ImageGenerationError("simulated accepted timeout", submission_outcome_unknown=True)
        self.run_node()
        checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
        self.backend.error = None
        self.backend.refresh_error = protocol.ImageGenerationError(
            f"Broker login required. Task {checkpoint['task_id']} retained; reconnect and retrieve the same Task.",
            code="IMAGE_BROKER_LOGIN_REQUIRED")
        self.run_node(action="retrieve")
        self.assertEqual(self.node.get_parameter_value("image_recovery"), checkpoint)
        self.assertIn(checkpoint["task_id"], self.node.get_parameter_value("result_details"))
        self.assertIn("reconnect", self.node.get_parameter_value("result_details"))
        self.assertEqual(len(self.backend.created), 1)
        self.backend.refresh_error = None
        self.run_node(action="retrieve")
        self.assert_success()
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.backend.refreshed, [(checkpoint["task_id"], checkpoint["client_request_id"])] * 2)

    def test_terminal_error_uses_safe_fixed_message_only(self):
        self.authored()
        self.backend.status = "failed"
        self.backend.job_fields = {"error": {"code": "image_credentials_not_ready", "message": "provider-secret-must-not-leak"}}
        self.run_node()
        details = self.node.get_parameter_value("result_details")
        self.assertIn("credential", details.lower())
        self.assertNotIn("provider-secret", details)
        self.assertEqual(self.node.get_parameter_value("image_recovery")["status"], "failed")
        self.assertEqual(len(self.backend.created), 1)

    def test_running_unknown_create_stops_without_polling_or_replacement(self):
        self.authored()
        self.backend.status = "running"
        self.backend.job_fields = {"submission_outcome_unknown": True,
            "error": {"code": "image_submission_unknown", "message": "provider-raw-body-must-not-be-shown"}}
        with mock.patch.object(target.asyncio, "sleep", side_effect=AssertionError("Unknown submission must not poll")):
            self.run_node()
        checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
        self.assertEqual(checkpoint["status"], "submission_unknown")
        self.assertEqual(checkpoint["task_id"], "job-personal-1")
        self.assertEqual(checkpoint["client_request_id"], self.backend.created[0].client_request_id)
        self.assertEqual(checkpoint["output_path"], str(self.folder / "image.png"))
        self.assertFalse(self.node._execution_succeeded)
        self.assertEqual(self.node.parameter_output_values["generation_status"], "submission_unknown")
        details = self.node.get_parameter_value("result_details")
        self.assertIn("제출 결과가 미확정", details)
        self.assertIn("자동 조회를 중단", details)
        self.assertNotIn("provider-raw-body", details)
        self.assertFalse(self.backend.refreshed)
        self.assertFalse(self.backend.saved)
        self.assertFalse(self.node._busy)
        self.run_node()  # An explicit Run while unknown still retrieves the same Task.
        self.run_node(action="retrieve")
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.backend.refreshed, [(checkpoint["task_id"], checkpoint["client_request_id"])] * 2)
        self.assertEqual(self.node.get_parameter_value("image_recovery"), checkpoint)

    def test_refresh_unknown_code_stops_after_one_poll_and_keeps_the_original_task(self):
        self.authored()
        self.backend.status = "queued"
        original_record = self.backend.record
        def record(invocation, status="succeeded"):
            result = original_record(invocation, status)
            if self.backend.refreshed:
                result.update(status="running", error={"code": "image_submission_unknown"})
            return result
        async def scenario():
            with mock.patch.object(self.node, "POLL_INTERVAL_SECONDS", 0), mock.patch.object(self.backend, "record", side_effect=record):
                await asyncio.wait_for(self.node.aprocess(), timeout=2)
        asyncio.run(scenario())
        checkpoint = self.node.get_parameter_value("image_recovery")
        self.assertEqual(checkpoint["status"], "submission_unknown")
        self.assertEqual(checkpoint["task_id"], "job-personal-1")
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.backend.refreshed, [(checkpoint["task_id"], checkpoint["client_request_id"])])
        self.assertFalse(self.backend.saved)
        self.assertFalse(self.node._busy)

    def test_unknown_task_survives_native_save_reopen_and_recovers_same_result(self):
        self.authored()
        self.backend.status = "running"
        self.backend.job_fields = {"error": {"code": "image_submission_unknown"}}
        self.run_node()
        checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
        reopened = self.reopen_options_node(self.node)
        self.assertEqual(reopened.get_parameter_value("image_recovery"), checkpoint)
        self.assertEqual(reopened.get_parameter_value("prompt"), "Keep the exact authored image prompt {literal} 0 OFF")
        self.run_node(reopened, "retrieve")
        self.assertEqual(reopened.get_parameter_value("image_recovery"), checkpoint)
        self.assertEqual(len(self.backend.created), 1)
        self.backend.status = "succeeded"
        self.backend.job_fields = {}
        self.run_node(reopened, "retrieve")
        self.assert_success(reopened)
        self.assertEqual(reopened.get_parameter_value("image_recovery")["task_id"], checkpoint["task_id"])
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.saved), 1)
        payload = self.backend.created[0].payload()
        self.assertEqual(payload["persistence_scope"], "personal_local")
        self.assertIs(payload["publish_to_reviews"], False)
        self.assertEqual({k: payload[k] for k in BILLING}, BILLING)
        self.assertFalse({"shot", "shot_id", "shot_name", "shot_uuid"} & payload.keys())

    def test_verified_success_is_not_hidden_by_a_stale_unknown_marker(self):
        self.authored()
        self.backend.job_fields = {"submission_outcome_unknown": True,
            "error": {"code": "image_submission_unknown"}}
        self.run_node()
        self.assert_success()
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.saved), 1)

    def test_false_unknown_marker_keeps_normal_pending_poll_and_success(self):
        self.authored()
        original_record = self.backend.record
        def record(invocation, status="succeeded"):
            result = original_record(invocation, status)
            if not self.backend.refreshed:
                result.update(status="running", submission_outcome_unknown=False)
            return result
        async def scenario():
            with mock.patch.object(self.node, "POLL_INTERVAL_SECONDS", 0), mock.patch.object(self.backend, "record", side_effect=record):
                await asyncio.wait_for(self.node.aprocess(), timeout=2)
        asyncio.run(scenario())
        self.assert_success()
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.refreshed), 1)

    def test_unknown_late_response_after_delete_or_native_stop_cannot_publish(self):
        for action in ("delete", "stop"):
            with self.subTest(action=action):
                self.backend = Backend()
                self.backend.status = "running"
                self.backend.job_fields = {"submission_outcome_unknown": True}
                self.backend.block_create = True
                node = self.create("Unknown late " + action)
                node.set_parameter_value("prompt", "A personal test image")
                async def scenario():
                    running = asyncio.create_task(node.aprocess())
                    self.assertTrue(await asyncio.to_thread(self.backend.started.wait, 5))
                    if action == "delete":
                        node.after_node_deleted()
                    else:
                        node.request_cancellation()
                    before = deepcopy(dict(node.parameter_output_values))
                    self.backend.release.set()
                    await running
                    after = dict(node.parameter_output_values)
                    if action == "delete":
                        self.assertEqual(after, before)
                    else:
                        self.assert_only_generation_indicator_stopped(before, after)
                asyncio.run(scenario())
                checkpoint = node.get_parameter_value("image_recovery")
                self.assertEqual(checkpoint["client_request_id"], self.backend.created[0].client_request_id)
                self.assertEqual(checkpoint["status"], "submitting")
                self.assertEqual(len(self.backend.created), 1)
                self.assertFalse(self.backend.refreshed)
                self.assertFalse(self.backend.saved)
                self.assertFalse(node._busy)

    def test_double_run_is_admitted_only_once(self):
        self.authored()
        self.backend.block_create = True
        async def scenario():
            running = asyncio.create_task(self.node.aprocess())
            self.assertTrue(await asyncio.to_thread(self.backend.started.wait, 5))
            await self.node.aprocess()
            self.assertEqual(len(self.backend.created), 1)
            self.backend.release.set()
            await running
        asyncio.run(scenario())
        self.assert_success()

    def test_generate_button_starts_independent_overlapping_images(self):
        self.authored()
        self.run_node()
        selected_original = Path(self.assert_success().value)
        gallery_name = "HMB_IMAGE_GENERATION_GALLERY"

        def gallery():
            return json.loads(self.node.get_parameter_value(gallery_name))

        def request(name):
            return self.send(SendNodeMessageRequest(node_name=self.node.name,
                optional_element_name=name, message_type="on_click", message=None))

        original_card = gallery()["images"][0]["id"]
        self.send(SetParameterValueRequest(node_name=self.node.name, parameter_name=gallery_name, value=json.dumps({
            "schema": "hmb-image-gallery-action-v1", "action": "select", "image_id": original_card,
        })))
        original_gallery = gallery()["images"]
        self.assertTrue(gallery()["selection_explicit"])
        source, shared = self._registered_image("reference-original.png")
        self.references([ImageUrlArtifact(value=str(source))])
        labels = ("First independent image", "Second independent image", "Third independent image")
        destinations = [self.folder / f"edit-{index}.png" for index in range(3)]
        colors = ((102, 35, 12), (22, 183, 63), (115, 85, 203))
        for label, color in zip(labels, colors, strict=True):
            self.backend.create_barriers[label] = (threading.Event(), threading.Event())
            with io.BytesIO() as output, Image.new("RGB", (19, 11), color) as image:
                image.save(output, "PNG")
                self.backend.outputs_by_prompt[label] = output.getvalue()
        self.backend.create_errors[labels[1]] = protocol.ImageGenerationError(
            "Synthetic transport response lost", submission_outcome_unknown=True,
        )

        def active_ids():
            return {card["id"] for card in gallery()["jobs"] if card["state"] == "generating"}

        async def wait_for(condition):
            async with asyncio.timeout(6):
                while not condition():
                    await asyncio.sleep(0.01)

        async def scenario():
            with mock.patch.object(self.engine.event_manager, "_event_loop", asyncio.get_running_loop()):
                try:
                    for label, destination in zip(labels, destinations, strict=True):
                        self.node.set_parameter_value("prompt", label)
                        self.node._output_file.build_file = lambda destination=destination, **kwargs: SimpleNamespace(
                            resolve=lambda: str(destination))
                        request("generate_image")
                    self.assertTrue(gallery()["busy"])
                    self.assertEqual(len(active_ids()), 3, gallery()["jobs"])
                    self.assertNotIn("queued", {card["state"] for card in gallery()["jobs"]})
                    self.assertEqual(gallery()["images"], original_gallery)
                    self.assertEqual(gallery()["selected_image_id"], original_card)

                    entered = [self.backend.create_barriers[label][0] for label in labels]
                    await wait_for(lambda: all(event.is_set() for event in entered))
                    invocations = {item.payload()["prompt"]: item for item in self.backend.created[1:]}
                    self.assertEqual(set(invocations), set(labels))
                    ids = {label: item.client_request_id for label, item in invocations.items()}
                    self.assertEqual(active_ids(), set(ids.values()))
                    self.assertEqual(len(set(ids.values())), 3)
                    saved_values = {}
                    serialized = self.send(SerializeNodeToCommandsRequest(node_name=self.node.name,
                        unique_parameter_uuid_to_values=saved_values, serialize_all_parameter_values=True))
                    records = {row.set_parameter_value_command.parameter_name: decode_value(saved_values[row.unique_value_uuid])
                               for row in serialized.set_parameter_value_commands}
                    pending = records["image_recovery_tasks"]
                    self.assertEqual(set(ids.values()) - set(pending), set())
                    self.assertEqual({pending[request_id]["status"] for request_id in ids.values()}, {"submitting"})
                    for item in invocations.values():
                        self.assertEqual([base64.b64decode(uri.split(",", 1)[1])
                            for uri in item.payload()["reference_images"]], [PNG])

                    # Make the last request finish first, and the middle ticket
                    # fail while the oldest is still in the transport.
                    self.backend.create_barriers[labels[2]][1].set()
                    await wait_for(lambda: len(gallery()["images"]) == 2)
                    self.assertEqual(active_ids(), {ids[labels[0]], ids[labels[1]]})
                    self.assertTrue(gallery()["busy"])
                    self.assertEqual(destinations[2].read_bytes(), self.backend.outputs_by_prompt[labels[2]])
                    self.assertEqual(gallery()["selected_image_id"], original_card)

                    self.backend.create_barriers[labels[1]][1].set()
                    await wait_for(lambda: active_ids() == {ids[labels[0]]})
                    self.assertTrue(gallery()["busy"])
                    self.assertFalse(destinations[1].exists())
                    self.assertIn(ids[labels[1]], {row["id"] for row in gallery()["jobs"] if row["state"] == "failed"})
                    self.backend.create_barriers[labels[0]][1].set()
                    await wait_for(lambda: not gallery()["busy"])
                finally:
                    for _, release in self.backend.create_barriers.values():
                        release.set()
                    futures = [asyncio.wrap_future(future) for future in tuple(self.node._button_futures)]
                    if futures:
                        await asyncio.wait_for(asyncio.gather(*futures), 8)
                self.assertEqual(len(self.backend.created), 4)
                self.assertFalse(active_ids())
                self.assertEqual(len(gallery()["images"]), 3)
                self.assertEqual(gallery()["selected_image_id"], original_card)
                self.assertEqual(Path(self.node.parameter_output_values["IMAGE_OUT"].value), selected_original)
                self.assertEqual(selected_original.read_bytes(), PNG)
                self.assertEqual(destinations[0].read_bytes(), self.backend.outputs_by_prompt[labels[0]])
                self.assertEqual(source.read_bytes(), PNG)
                return ids[labels[1]]

        with shared:
            unknown_id = asyncio.run(scenario())
        self.node = self.reopen_options_node(self.node)
        self.assertFalse(gallery()["busy"])
        self.assertEqual(gallery()["selected_image_id"], original_card)
        self.assertEqual(len(gallery()["images"]), 3)
        self.node.set_parameter_value("resume_task_id", unknown_id)
        self.run_node(action="retrieve")
        self.assertEqual(len(self.backend.created), 4)
        self.assertEqual(self.backend.refreshed[-1], (unknown_id, unknown_id))
        self.assertEqual(destinations[1].read_bytes(), self.backend.outputs_by_prompt[labels[1]])
        self.assertEqual(len(gallery()["images"]), 4)
        self.assertEqual(gallery()["selected_image_id"], original_card)
        self.assertEqual(Path(self.node.parameter_output_values["IMAGE_OUT"].value).read_bytes(), PNG)

    def test_gallery_admission_submits_beyond_five_with_native_requests_and_recovery(self):
        gallery_name = "HMB_IMAGE_GENERATION_GALLERY"
        labels = [f"Overlapping image {index}" for index in range(7)]
        ids = [f"{index + 1:032x}" for index in range(9)]
        for label in labels:
            self.backend.create_barriers[label] = (threading.Event(), threading.Event())
        self.backend.create_errors[labels[0]] = protocol.ImageGenerationError(
            "Mock response lost after submit", submission_outcome_unknown=True)

        def gallery():
            return json.loads(self.node.get_parameter_value(gallery_name))

        def generate(job_id):
            return self.send(SetParameterValueRequest(node_name=self.node.name, parameter_name=gallery_name,
                value=json.dumps({"schema": "hmb-image-gallery-action-v1", "action": "generate", "job_id": job_id,
                                  "gallery_runtime_id": self.node._gallery_runtime_id,
                                  "billing_revision": self.node._billing_revision})))

        def button(name):
            return SendNodeMessageRequest(node_name=self.node.name, optional_element_name=name,
                message_type="on_click", message=None, broadcast_result=False)

        def card(job_id):
            return next((item for item in gallery()["jobs"] if item["id"] == job_id), {})

        async def until(predicate):
            async with asyncio.timeout(8):
                while not predicate():
                    await asyncio.sleep(0.01)

        async def run_burst():
            with mock.patch.object(self.engine.event_manager, "_event_loop", asyncio.get_running_loop()):
                try:
                    initial = gallery()
                    self.assertTrue(initial["generation_managed"])
                    self.assertNotIn("generation_limit", initial)
                    self.assertEqual(initial["active_job_count"], 0)
                    self.assertEqual(initial["gallery_runtime_id"], "")
                    for index, label in enumerate(labels[:5]):
                        self.node.set_parameter_value("prompt", label)
                        if index == 4:
                            self.send(button("generate_image"))
                        else:
                            generate(ids[index])
                            self.assertEqual(card(ids[index])["state"], "generating")
                    full = gallery()
                    self.assertEqual(full["active_job_count"], 5)
                    self.assertRegex(full["gallery_runtime_id"], r"^[a-f0-9]{32}$")
                    self.assertGreater(full["gallery_revision"], initial["gallery_revision"])
                    await until(lambda: all(self.backend.create_barriers[label][0].is_set() for label in labels[:5]))
                    generate(ids[0])  # duplicate acknowledgement while all five are parked
                    self.node.set_parameter_value("prompt", labels[5])
                    generate(ids[5])
                    await until(self.backend.create_barriers[labels[5]][0].is_set)
                    self.assertEqual(card(ids[5])["state"], "generating")
                    self.assertEqual(gallery()["active_job_count"], 6)
                    self.assertEqual(len(self.backend.created), 6)

                    self.backend.create_barriers[labels[0]][1].set()
                    await until(lambda: card(ids[0]).get("state") == "failed")
                    self.assertEqual(gallery()["active_job_count"], 6)
                    self.node.set_parameter_value("prompt", labels[6])
                    self.send(button("generate_image"))
                    await until(self.backend.create_barriers[labels[6]][0].is_set)
                    self.assertEqual(gallery()["active_job_count"], 7)
                    self.assertEqual(len({job.client_request_id for job in self.backend.created}), 7)
                    self.backend.create_barriers[labels[1]][1].set()
                    await until(lambda: ids[1] in gallery()["completed_job_ids"])
                    self.assertEqual(gallery()["active_job_count"], 6)
                    generate(ids[1])  # duplicate after completion
                    self.assertEqual(len(self.backend.created), 7)
                finally:
                    for _, release in self.backend.create_barriers.values():
                        release.set()
                    futures = [asyncio.wrap_future(future) for future in tuple(self.node._button_futures)]
                    if futures:
                        await asyncio.wait_for(asyncio.gather(*futures), 8)

        asyncio.run(run_burst())
        self.assertEqual(gallery()["active_job_count"], 1)
        old_runtime_id = gallery()["gallery_runtime_id"]
        self.node = self.reopen_options_node(self.node)
        self.assertNotEqual(gallery()["gallery_runtime_id"], old_runtime_id)
        self.assertEqual(json.loads(self.node.get_parameter_by_name(gallery_name).default_value)["gallery_runtime_id"], "")
        self.assertEqual(gallery()["active_job_count"], 1)
        self.assertEqual(card(ids[0])["state"], "interrupted")

        async def recover():
            with mock.patch.object(self.engine.event_manager, "_event_loop", asyncio.get_running_loop()):
                generate(ids[8])
                self.assertEqual(card(ids[8])["state"], "generating")
                self.assertFalse(card(ids[0]))
                self.assertEqual(gallery()["active_job_count"], 1)
                await until(lambda: ids[8] in gallery()["completed_job_ids"])

        asyncio.run(recover())
        self.assertEqual(gallery()["active_job_count"], 0)
        self.assertEqual(self.backend.refreshed[-1], (ids[0], ids[0]))
        self.assertEqual(len(self.backend.created), 7)
        self.assertEqual(len(gallery()["images"]), 7)

    def test_gallery_final_snapshot_covers_101_jobs_without_forgetting_holes_or_duplicates(self):
        node = self.node
        self.authored()
        prefix = "c" * 24
        ids = [prefix + f"{seq:08x}" for seq in range(1, 102)]
        started = {}

        def gallery():
            return json.loads(node.get_parameter_value(target._IMAGE_GALLERY))

        def generate(job_id, runtime=node._gallery_runtime_id):
            self.send(SetParameterValueRequest(node_name=node.name, parameter_name=target._IMAGE_GALLERY,
                value=json.dumps(dict(schema=target._GALLERY_ACTION_SCHEMA, action="generate", job_id=job_id,
                    gallery_runtime_id=runtime, billing_revision=node._billing_revision))))

        async def scenario():
            # Hold only the transport. Exercise real SDK dispatch, admission and terminal publication.
            with mock.patch.object(self.engine.event_manager, "_event_loop", asyncio.get_running_loop()), \
                 mock.patch.object(node, "_schedule_action", side_effect=lambda op, loop: started.update({op.id: op})) as submit:
                for job_id in ids:
                    generate(job_id)
                self.assertEqual(len(started), 101)
                self.assertEqual(len(gallery()["jobs"]), 101)
                for job_id in ids[::2] + ids[1::2]:
                    node._finish_operation(started[job_id], "succeeded")
                final = gallery()
                self.assertFalse(final["busy"])
                self.assertFalse(final["jobs"])
                self.assertEqual(len(final["completed_job_ids"]), 64)
                self.assertNotIn(ids[0], final["completed_job_ids"])
                self.assertEqual(final["settled_job_ranges"], {prefix: [[1, 101]]})
                generate(ids[0])  # aged out of the compatibility list
                generate(ids[-1])
                self.assertEqual(submit.call_count, 101)

                # Requests can be delivered and finish out of order across widget instances.
                next_id = prefix + "00000067"
                other = "d" * 24 + "00000067"
                for job_id in (next_id, other):
                    generate(job_id)
                    node._finish_operation(started[job_id], "failed", "확인 필요")
                self.assertEqual(gallery()["settled_job_ranges"],
                    {prefix: [[1, 101], [103, 103]], other[:24]: [[103, 103]]})
                missing = prefix + "00000066"
                generate(missing, runtime="retired")
                self.assertEqual(submit.call_count, 103)
                self.assertNotIn(missing, {job["id"] for job in gallery()["jobs"]})
                generate(missing)
                generate(missing)
                self.assertEqual(submit.call_count, 104)
                node._finish_operation(started[missing], "interrupted")
                self.assertEqual(gallery()["settled_job_ranges"][prefix], [[1, 103]])

                # Rejections with no operation must also survive the 20-card display limit.
                with mock.patch.object(node, "_prepare_operation", return_value=None):
                    for seq in range(104, 129):
                        generate(prefix + f"{seq:08x}")
                self.assertEqual(len(gallery()["jobs"]), 20)
                self.assertEqual(gallery()["settled_job_ranges"][prefix], [[1, 128]])
                generate(prefix + "00000068")
                self.assertEqual(submit.call_count, 104)
                self.assertFalse(node._active_operations)
                self.assertFalse(self.backend.created)

        asyncio.run(scenario())

    def test_completed_request_cannot_return_to_recovery_while_next_click_prepares(self):
        first_prompt = "Finish before the next submission"
        second_prompt = "Wait in capability lookup"
        next_prompt = "Generate a fresh image after reopening"
        first_entered, finish_first = threading.Event(), threading.Event()
        second_entered, finish_second = threading.Event(), threading.Event()
        self.backend.create_barriers = {
            first_prompt: (first_entered, finish_first),
            second_prompt: (second_entered, finish_second),
        }

        def click(prompt):
            self.node.set_parameter_value("prompt", prompt)
            prior = set(self.node._button_futures)
            self.send(SendNodeMessageRequest(node_name=self.node.name, optional_element_name="generate_image",
                message_type="on_click", message=None))
            future, = self.node._button_futures - prior
            return asyncio.wrap_future(future)

        async def wait_for(event):
            self.assertTrue(await asyncio.to_thread(event.wait, 5))

        async def scenario():
            first = second = None
            with mock.patch.object(self.engine.event_manager, "_event_loop", asyncio.get_running_loop()):
                try:
                    first = click(first_prompt)
                    await wait_for(first_entered)
                    first_id = self.backend.created[0].client_request_id
                    self.assertEqual(self.node.get_parameter_value("image_recovery")["client_request_id"], first_id)
                    self.assertEqual(self.node.get_parameter_value("image_recovery")["status"], "submitting")

                    self.backend.capabilities_started.clear()
                    self.backend.block_capabilities = True
                    second = click(second_prompt)
                    await wait_for(self.backend.capabilities_started)
                    self.assertEqual(len(self.backend.created), 1)
                    finish_first.set()
                    await asyncio.wait_for(asyncio.shield(first), 5)
                    self.assertEqual(self.backend.saved, ["job-personal-1"])
                    self.assertNotIn(first_id, self.node.get_parameter_value("image_recovery_tasks"))

                    self.backend.capabilities_release.set()
                    await wait_for(second_entered)
                    second_id = self.backend.created[1].client_request_id
                    self.assertNotEqual(second_id, first_id)
                    pending = self.node.get_parameter_value("image_recovery_tasks")
                    self.assertEqual(set(pending), {second_id})
                    self.assertEqual(pending[second_id]["status"], "submitting")
                finally:
                    finish_first.set()
                    self.backend.capabilities_release.set()
                    finish_second.set()
                    for future in (first, second):
                        if future is not None:
                            await asyncio.wait_for(future, 8)

        asyncio.run(scenario())
        self.assertEqual(self.node.get_parameter_value("image_recovery_tasks"), {})
        self.assertEqual(self.backend.saved, ["job-personal-1", "job-personal-2"])
        self.node = self.reopen_options_node(self.node)
        self.assertEqual(self.node.get_parameter_value("image_recovery_tasks"), {})
        self.node.set_parameter_value("prompt", next_prompt)
        self.run_node()
        self.assertEqual([item.payload()["prompt"] for item in self.backend.created],
            [first_prompt, second_prompt, next_prompt])
        self.assertEqual(self.backend.saved, ["job-personal-1", "job-personal-2", "job-personal-3"])
        self.assertEqual(self.backend.refreshed, [])
        self.assertEqual(len(list(self.folder.glob("image*.png"))), 3)

    def test_deleted_late_completion_does_not_publish(self):
        self.authored()
        self.backend.block_create = True
        async def scenario():
            running = asyncio.create_task(self.node.aprocess())
            self.assertTrue(await asyncio.to_thread(self.backend.started.wait, 5))
            self.node.after_node_deleted()
            before = deepcopy(dict(self.node.parameter_output_values))
            self.backend.release.set()
            await running
            self.assertEqual(dict(self.node.parameter_output_values), before)
        asyncio.run(scenario())
        self.assertFalse(self.backend.saved)
        self.assertFalse(self.node._busy)

    def test_native_stop_during_catalogue_lookup_prevents_create(self):
        self.authored()
        self.backend.block_capabilities = True
        async def scenario():
            running = asyncio.create_task(self.node.aprocess())
            self.assertTrue(await asyncio.to_thread(self.backend.capabilities_started.wait, 5))
            self.node.request_cancellation()
            self.backend.capabilities_release.set()
            await running
        asyncio.run(scenario())
        self.assertFalse(self.backend.created)
        self.assertFalse(self.backend.saved)
        self.assertEqual(self.node.get_parameter_value("image_recovery"), {})
        self.assertFalse(self.node._busy)

    def test_native_stop_after_create_preserves_identity_and_suppresses_late_output(self):
        self.authored()
        self.backend.block_create = True
        async def scenario():
            running = asyncio.create_task(self.node.aprocess())
            self.assertTrue(await asyncio.to_thread(self.backend.started.wait, 5))
            self.node.request_cancellation()
            before = deepcopy(dict(self.node.parameter_output_values))
            self.backend.release.set()
            await running
            self.assert_only_generation_indicator_stopped(before, dict(self.node.parameter_output_values))
        asyncio.run(scenario())
        self.assertFalse(self.backend.saved)
        checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
        self.assertEqual(checkpoint["client_request_id"], self.backend.created[0].client_request_id)
        self.assertEqual(checkpoint["task_id"], checkpoint["client_request_id"])
        self.assertEqual(checkpoint["status"], "submitting")
        self.node.clear_cancellation()
        self.run_node(action="retrieve")
        self.assert_success()
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.backend.refreshed[-1], (checkpoint["task_id"], checkpoint["client_request_id"]))

    def assert_only_generation_indicator_stopped(self, before, after):
        header = "HMB_IMAGE_GENERATION_UI"
        gallery = "HMB_IMAGE_GENERATION_GALLERY"
        previous_header = json.loads(before.pop(header))
        previous_gallery = json.loads(before.pop(gallery))
        self.assertIs(previous_header["busy"], True)
        self.assertIs(previous_gallery["busy"], True)
        self.assertEqual(json.loads(after.pop(header)), {
            **previous_header, "busy": False, "revision": previous_header["revision"] + 1,
        })
        stopped_gallery = json.loads(after.pop(gallery))
        previous_jobs = {job["id"]: job for job in previous_gallery.pop("jobs")}
        stopped_jobs = {job["id"]: job for job in stopped_gallery.pop("jobs")}
        self.assertEqual(stopped_gallery, {
            **previous_gallery, "busy": False, "gallery_revision": previous_gallery["gallery_revision"] + 1,
        })
        self.assertEqual(set(stopped_jobs), set(previous_jobs))
        for job_id, job in previous_jobs.items():
            if job["state"] == "generating":
                self.assertEqual(stopped_jobs[job_id]["state"], "interrupted")
            else:
                self.assertEqual(stopped_jobs[job_id], job)
        self.assertEqual(after, before)

    def test_native_stop_interrupts_poll_wait_without_another_lookup(self):
        self.authored()
        self.backend.status = "queued"
        self.assertEqual(self.node.POLL_INTERVAL_SECONDS, 5)
        async def scenario():
            running = asyncio.create_task(self.node.aprocess())
            self.assertTrue(await asyncio.to_thread(self.backend.started.wait, 5))
            for _ in range(100):
                if self.node.get_parameter_value("image_recovery").get("status") == "queued":
                    break
                await asyncio.sleep(0.01)
            self.assertEqual(self.node.get_parameter_value("image_recovery")["status"], "queued")
            self.node.request_cancellation()
            await asyncio.wait_for(running, timeout=1.5)
        asyncio.run(scenario())
        self.assertFalse(self.backend.refreshed)
        self.assertFalse(self.backend.saved)
        self.assertEqual(len(self.backend.created), 1)
        self.assertFalse(self.node._busy)

    def test_lock_prevents_run_and_model_call(self):
        self.authored()
        self.node.lock = True
        before = deepcopy(dict(self.node.parameter_output_values))
        self.run_node()
        self.assertFalse(self.backend.created)
        self.assertEqual(self.backend.capability_calls, 0)
        self.assertEqual(dict(self.node.parameter_output_values), before)

    def test_failed_run_preserves_previous_original_output(self):
        self.authored()
        self.run_node()
        first = self.assert_success()
        self.node.set_parameter_value("prompt", "")
        self.run_node()
        self.assertFalse(self.node._execution_succeeded)
        self.assertEqual(self.node.parameter_output_values["IMAGE_OUT"].value, first.value)
        self.assertEqual(Path(first.value).read_bytes(), PNG)
        self.assertEqual(len(self.backend.created), 1)

    def test_optional_success_status_hook_failure_cannot_reverse_saved_success(self):
        self.authored()
        original = self.node._set_status_results
        calls = []
        def status(*, was_successful, result_details):
            calls.append(was_successful)
            if was_successful:
                raise ConnectionResetError("test disconnected optional status hook")
            return original(was_successful=was_successful, result_details=result_details)
        with mock.patch.object(self.node, "_set_status_results", side_effect=status):
            self.run_node()
            first = self.assert_success()
            checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
            self.assertIs(self.node.parameter_output_values["was_successful"], True)
            self.run_node(action="retrieve")
            self.assertEqual(self.assert_success().value, first.value)
        self.assertEqual(calls, [True, True], "A completed image was followed by false failure status")
        self.assertEqual(self.node.get_parameter_value("image_recovery"), checkpoint)
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.saved), 1)

    def test_native_output_event_failure_keeps_committed_image_task_and_success(self):
        self.authored()
        outputs = self.node.parameter_output_values
        original = type(outputs)._emit_parameter_change_event
        armed = [False]
        failed_names = []
        self.backend.after_save = lambda: armed.__setitem__(0, True)
        def emit(owner, parameter_name, value, *, deleted=False):
            if owner is outputs and armed[0]:
                failed_names.append(parameter_name)
                raise OSError("test editor event transport unavailable after save")
            return original(owner, parameter_name, value, deleted=deleted)
        with mock.patch.object(type(outputs), "_emit_parameter_change_event", autospec=True, side_effect=emit):
            self.run_node()
            first = self.assert_success()
            checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
            self.assertIs(self.node.parameter_output_values["was_successful"], True)
            self.assertIn("IMAGE_OUT", failed_names)
            self.assertIn("result_details", failed_names)
            self.assertEqual(len(list(self.folder.glob("image*.png"))), 1)
            armed[0] = False  # Native beginning-execution clear remains normal.
            self.run_node(action="retrieve")
            self.assertEqual(self.assert_success().value, first.value)
        self.assertEqual(self.node.get_parameter_value("image_recovery"), checkpoint)
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.saved), 1)

    def test_unreadable_external_reference_is_rejected_before_create(self):
        self.authored()
        self.node.set_parameter_value("task", "image-to-image")
        self.references(["https://outside.invalid/private.png"])
        with mock.patch.object(target.File, "aread_data_uri", mock.AsyncMock(side_effect=OSError("Synthetic missing source"))) as loader:
            self.run_node()
        loader.assert_not_awaited()
        self.assertFalse(self.node._execution_succeeded)
        self.assertFalse(self.backend.created)
        self.assertFalse(self.node._busy)

    def _registered_image(self, name):
        import HMBImageAssetLibrary as assets

        share = self.folder / "shared"
        project = share / "superwings12" / "Ai_Ct_image"
        project.mkdir(parents=True, exist_ok=True)
        path = project / name
        path.write_bytes(PNG)
        assets._write_asset_manifest_record(project, {"path": name, "asset_id": name, "image_name": name})
        return path, mock.patch.object(assets, "PRODUCTION_PROJECTS_ROOT", share.as_posix())

    def test_native_nested_registered_references_are_read_in_order(self):
        import base64
        self.authored()
        self.node.set_parameter_value("task", "text-to-image")  # Hidden legacy value is not authoritative.
        uri = "data:image/png;base64," + base64.b64encode(PNG).decode()
        first, shared = self._registered_image("one.png")
        second, _ = self._registered_image("two.png")
        self.references([[ImageUrlArtifact(value=str(first)), [str(second)]]])
        reader = mock.AsyncMock(return_value=uri)
        with shared, mock.patch.object(target.File, "aread_data_uri", reader):
            self.run_node()
        self.assert_success()
        reader.assert_not_awaited()
        payload = self.backend.created[0].payload()
        self.assertEqual(payload["task"], "image-to-image")
        self.assertEqual(payload["reference_images"], [uri, uri])
        self.assertEqual(payload["output_format"], "native")
        self.assertEqual(payload["provider_request_contract"], protocol.GOOGLE_NATIVE_CONTRACT)
        self.assertEqual(self.node.get_parameter_value("task"), "text-to-image")

    def configure_multiple_results(self):
        results = []
        for index, (fmt, mime) in enumerate((("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp"))):
            buffer = io.BytesIO()
            Image.new("RGB", (19, 11), (34, 67, 120)).save(buffer, fmt)
            raw = self.backend.result_bytes[index] = buffer.getvalue()
            results.append({"url": "https://broker.invalid/api/assets/" + chr(97 + index) * 43,
                "mime_type": mime, "sha256": hashlib.sha256(raw).hexdigest()})
        self.backend.job_fields.update(result=results[0], results=results, text="literal model text <not HTML>")

    def test_all_native_images_and_text_save_and_reopen_without_duplicate_downloads(self):
        self.authored()
        self.configure_multiple_results()
        self.run_node()
        self.assert_success()
        artifacts = self.node.parameter_output_values["all_images"]
        self.assertEqual(len(artifacts), 3)
        self.assertEqual([Path(item.value).suffix for item in artifacts], [".png", ".jpg", ".webp"])
        for index, artifact in enumerate(artifacts):
            self.assertEqual(Path(artifact.value).read_bytes(), self.backend.result_bytes[index])
        self.assertEqual(self.node.parameter_output_values["text"], "literal model text <not HTML>")
        self.node = self.reopen_options_node(self.node)
        self.run_node(action="retrieve")
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.saved), 3)
        self.assertEqual([item.value for item in self.node.parameter_output_values["all_images"]],
            [item.value for item in artifacts])

    def test_partial_native_download_retains_successes_and_retries_only_missing_image(self):
        self.authored()
        self.configure_multiple_results()
        self.backend.failed_result_indices.add(0)
        self.run_node()
        self.assertTrue(self.node._execution_succeeded)
        self.assertEqual(len(self.node.parameter_output_values["all_images"]), 2)
        self.assertEqual(self.node._checkpoint()["saved_index"], 1)
        self.assertIn("1 image(s)", self.node.parameter_output_values["result_details"])
        previous = [item.value for item in self.node.parameter_output_values["all_images"]]
        self.node = self.reopen_options_node(self.node)
        self.backend.failed_result_indices.clear()
        self.run_node(action="retrieve")
        self.assert_success()
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.saved), 4)
        self.assertEqual([item.value for item in self.node.parameter_output_values["all_images"]][1:], previous)

    def test_poll_timeout_native_defaults_and_invalid_value_before_submission(self):
        self.assertEqual(self.node.get_parameter_value("timeout"), 600)
        self.assertEqual(self.node.POLL_INTERVAL_SECONDS, 5)
        self.assertEqual(self.node.get_parameter_by_name("timeout").allowed_modes,
            {ParameterMode.INPUT, ParameterMode.PROPERTY})
        self.authored()
        self.node.parameter_values["timeout"] = -1
        self.run_node()
        self.assertFalse(self.backend.created)
        self.node.parameter_values["timeout"] = 0
        self.run_node()
        self.assert_success()
        self.assertNotIn("timeout", self.backend.created[0].payload())

    def test_connected_native_setting_survives_generic_hydration_model_switch_and_flow_reopen(self):
        from griptape_nodes.exe_types.core_types import Parameter
        from griptape_nodes.exe_types.node_types import SuccessFailureNode
        from griptape_nodes.exe_types.param_types.parameter_float import ParameterFloat
        from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest, ListConnectionsForNodeRequest
        from griptape_nodes.retained_mode.events.flow_events import (
            SerializeFlowToCommandsRequest, DeleteFlowRequest, DeserializeFlowFromCommandsRequest)
        class ScalarSource(SuccessFailureNode):
            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.add_parameter(ParameterFloat(name="value", default_value=0.4,
                    allowed_modes={ParameterMode.PROPERTY, ParameterMode.OUTPUT}))
            async def aprocess(self):
                pass
        definition = next(item for item in self.schema.nodes if item.class_name == "HMBImageGeneration")
        self.library.register_lazy_node_type("NativeScalarFixture", definition.metadata, lambda: ScalarSource)
        self.backend.capabilities = option_capabilities()
        self.run_node(action="connect")
        original = self.option_parameter("temperature")
        name = original.name
        self.node.remove_parameter_element(original)
        generic = Parameter(name=name, type="float", input_types=["float"], default_value=0.4,
            allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY})
        generic.parent_element_name = self.node._generation_settings.name
        self.node.add_parameter(generic)
        source = self.send(CreateNodeRequest(node_type="NativeScalarFixture", specific_library_name=self.schema.name,
            node_name="Native input source", create_error_proxy_on_failure=False))
        self.send(CreateConnectionRequest(source_node_name=source.node_name, source_parameter_name="value",
            target_node_name=self.node.name, target_parameter_name=name))
        self.run_node(action="connect")
        self.assertIs(self.node.get_parameter_by_name(name), generic)
        self.node.set_parameter_value("model_id", SEEDREAM_KEY)
        self.node.set_parameter_value("model_id", NANO_KEY)
        self.assertIs(self.node.get_parameter_by_name(name), generic)
        saved_name = self.node.name
        saved = self.send(SerializeFlowToCommandsRequest(flow_name=self.flow.name))
        self.send(DeleteFlowRequest(flow_name=None))
        self.send(DeserializeFlowFromCommandsRequest(serialized_flow_commands=saved.serialized_flow_commands))
        edges = self.send(ListConnectionsForNodeRequest(node_name=saved_name))
        self.assertTrue(any(edge.source_node_name == source.node_name and edge.target_parameter_name == name
            for edge in edges.incoming_connections))
        self.assertFalse(self.backend.created)

    def test_image_edit_submits_original_reference_bytes(self):
        self.authored()
        reference, shared = self._registered_image("source.png")
        self.node.set_parameter_value("task", "image-to-image")
        self.references([ImageUrlArtifact(value=str(reference))])
        with shared:
            self.run_node()
        self.assert_success()
        references = self.backend.created[0].payload()["reference_images"]
        import base64
        self.assertEqual(base64.b64decode(references[0].split(",", 1)[1]), PNG)

    def test_native_loader_and_gallery_outputs_submit_ordered_personal_originals(self):
        import base64
        from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
        from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
        from HMBImageLoader import HMBImageLoader, IMAGE_LOADER_SOURCE

        loader_definition = next(item for item in self.schema.nodes if item.class_name == "HMBImageLoader")
        self.library.register_lazy_node_type("HMBImageLoader", loader_definition.metadata, lambda: HMBImageLoader)
        generator = self.create("Image already generated")
        generator.set_parameter_value("prompt", "Fixture generated source")
        generator._output_file.build_file = lambda **kwargs: SimpleNamespace(resolve=lambda: str(self.folder / "source-generated.png"))
        self.run_node(generator)
        self.assertTrue(generator._execution_succeeded)
        source_path = Path(generator.parameter_output_values["IMAGE_OUT"].value)
        files_before_display = set(self.folder.iterdir())
        projected = generator.get_display_value_for_output("IMAGE_OUT", generator.parameter_output_values["IMAGE_OUT"])
        self.assertTrue(projected.value.startswith(("http://127.0.0.1:", "http://localhost:")))
        self.assertEqual(set(self.folder.iterdir()), files_before_display)

        manual_path = self.folder / "source-loader.png"
        with Image.new("RGB", (19, 11), (155, 28, 62)) as image:
            image.save(manual_path)
        created = self.send(CreateNodeRequest(node_type="HMBImageLoader", specific_library_name=self.schema.name,
            node_name="Image dragged out", create_error_proxy_on_failure=False))
        loader = self.engine.node_manager.get_node_by_name(created.node_name)
        self.send(SetParameterValueRequest(node_name=loader.name, parameter_name=IMAGE_LOADER_SOURCE,
            value=str(manual_path)))

        self.authored()
        parent = self.node.get_parameter_by_name("reference_images")
        self.assertIs(parent.ui_options["hmb_image_reference_ports"], True)
        parent.ensure_length(2)
        for producer, slot in zip((loader, generator), parent.get_child_parameters(), strict=True):
            self.send(CreateConnectionRequest(source_node_name=producer.name, source_parameter_name="IMAGE_OUT",
                target_node_name=self.node.name, target_parameter_name=slot.name))
        self.run_node()
        self.assert_success()
        payload = self.backend.created[-1].payload()
        self.assertEqual(payload["task"], "image-to-image")
        self.assertEqual([base64.b64decode(ref.split(",", 1)[1]) for ref in payload["reference_images"]],
            [manual_path.read_bytes(), source_path.read_bytes()])
        with io.BytesIO() as buffer, Image.new("RGB", (19, 11), (7, 161, 201)) as image:
            image.save(buffer, "PNG")
            self.backend.result_bytes[0] = buffer.getvalue()
        self.run_node(generator)
        newest = generator.parameter_output_values["IMAGE_OUT"]
        self.assertNotEqual(newest.value, str(source_path))
        self.assertEqual(self.node.get_parameter_value(parent.get_child_parameters()[1].name).value, newest.value)

    def test_workspace_reference_resolves_engine_url_but_unregistered_share_is_rejected(self):
        import base64
        from _hmb_project import local_original_preview_url
        import HMBImageAssetLibrary as assets

        workspace = self.folder / "workspace"
        project = workspace / "staticfiles"
        project.mkdir(parents=True)
        original = project / "selected file.png"
        original.write_bytes(PNG)
        driver = self.engine.static_files_manager.storage_driver
        with mock.patch.object(type(self.engine.config_manager), "workspace_path", new_callable=mock.PropertyMock,
                return_value=workspace):
            url = local_original_preview_url(driver, original, original.stat())
            self.assertTrue(url.startswith(("http://127.0.0.1:", "http://localhost:")))
            self.authored()
            self.references([ImageUrlArtifact(value=url)])
            self.run_node()
            self.assert_success()
            reference = self.backend.created[0].payload()["reference_images"][0]
            self.assertEqual(base64.b64decode(reference.split(",", 1)[1]), PNG)

            other_node = self.create("Unapproved shared source")
            other_node.set_parameter_value("prompt", "Fixture source must stay registered")
            shared = workspace / "projects"
            unregistered = shared / "superwings12" / "Ai_Ct_image" / "unregistered.png"
            unregistered.parent.mkdir(parents=True)
            unregistered.write_bytes(PNG)
            parent = other_node.get_parameter_by_name("reference_images")
            parent.ensure_length(1)
            child = parent.get_child_parameters()[0]
            other_node.set_parameter_value(child.name, ImageUrlArtifact(value=str(unregistered)))
            with mock.patch.object(assets, "PRODUCTION_PROJECTS_ROOT", shared.as_posix()):
                self.run_node(other_node)
            self.assertFalse(other_node._execution_succeeded)
            self.assertEqual(len(self.backend.created), 1)

    def test_catalog_loader_and_standalone_legacy_loader_submit_verified_originals(self):
        import base64
        from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
        from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
        import HMBImageAssetLibrary as assets
        from HMBImageLoader import HMBImageLoader, IMAGE_LOADER_SOURCE, catalog_canvas_source

        definition = next(item for item in self.schema.nodes if item.class_name == "HMBImageLoader")
        self.library.register_lazy_node_type("HMBImageLoader", definition.metadata, lambda: HMBImageLoader)
        shared = self.folder / "projects"
        project = shared / "superwings12" / "Ai_Ct_image"
        project.mkdir(parents=True)
        original = project / "original.png"
        original.write_bytes(PNG)
        legacy = project / "previous.png"
        with Image.new("RGB", (19, 11), (204, 72, 39)) as image:
            image.save(legacy)
        catalog = (str(project), "superwings12", original.name, assets._asset_library_id("superwings12", original.name))

        def attach(generator, name, port, source=None):
            made = self.send(CreateNodeRequest(node_type="HMBImageLoader", specific_library_name=self.schema.name,
                node_name=name, create_error_proxy_on_failure=False))
            loader = self.engine.node_manager.get_node_by_name(made.node_name)
            if source:
                self.send(SetParameterValueRequest(node_name=loader.name, parameter_name=IMAGE_LOADER_SOURCE, value=source))
            row = generator.get_parameter_by_name("reference_images").add_child_parameter()
            self.send(CreateConnectionRequest(source_node_name=loader.name, source_parameter_name=port,
                target_node_name=generator.name, target_parameter_name=row.name))
            return loader

        with mock.patch.object(assets, "PRODUCTION_PROJECTS_ROOT", shared.as_posix()):
            self.authored()
            current = attach(self.node, "Catalog drag source", "IMAGE_OUT")
            source = current.set_pending_catalog_source(catalog, "")
            self.run_node()
            self.assertFalse(self.node._execution_succeeded)
            self.assertFalse(self.backend.created)
            self.assertIn("불러오는 중", self.node.get_parameter_value("result_details"))
            self.send(SetParameterValueRequest(node_name=current.name, parameter_name=IMAGE_LOADER_SOURCE, value=source))
            self.assertEqual(current.get_parameter_value(IMAGE_LOADER_SOURCE), source)
            self.assertEqual(Path(current.parameter_output_values["IMAGE_OUT"].value), original)
            attach(self.node, "Old standalone loader", "path", str(legacy))
            self.run_node()
            self.assert_success()
            refs = self.backend.created[-1].payload()["reference_images"]
            self.assertEqual([base64.b64decode(value.split(",", 1)[1]) for value in refs], [PNG, legacy.read_bytes()])

            outside = shared / "outside.png"
            outside.write_bytes(PNG)
            forged = self.create("Unapproved catalog root")
            forged.set_parameter_value("prompt", "Synthetic forbidden source")
            forged_descriptor = catalog_canvas_source((str(shared), "projects", outside.name,
                assets._asset_library_id("projects", outside.name)))
            attach(forged, "Motivated descriptor outside catalog", "IMAGE_OUT", forged_descriptor)
            self.run_node(forged)
            self.assertFalse(forged._execution_succeeded)
            self.assertEqual(len(self.backend.created), 1)
            self.assertIn("카탈로그에 속하지 않습니다", forged.get_parameter_value("result_details"))

    def test_stock_load_image_uses_actual_selected_source_on_both_native_ports(self):
        import base64
        from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
        from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
        import HMBImageAssetLibrary as assets

        standard = Path(os.environ.get("HMB_GRIPTAPE_STANDARD_LIBRARY_PATH") or
            Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard")
        self.assertTrue((standard / "griptape_nodes_library.json").is_file(), "Set HMB_GRIPTAPE_STANDARD_LIBRARY_PATH.")
        with mock.patch.object(sys, "path", [str(standard), *sys.path]):
            from griptape_nodes_library.image.load_image import LoadImage
        schema = LibrarySchema.model_validate_json((standard / "griptape_nodes_library.json").read_bytes())
        library = LibraryRegistry.generate_new_library(schema)
        self.addCleanup(LibraryRegistry.unregister_library, schema.name, event_manager=self.engine.event_manager)
        definition = next(item for item in schema.nodes if item.class_name == "LoadImage")
        library.register_lazy_node_type("LoadImage", definition.metadata, lambda: LoadImage)
        made = self.send(CreateNodeRequest(node_type="LoadImage", specific_library_name=schema.name,
            node_name="Stock Image", create_error_proxy_on_failure=False))
        loader = self.engine.node_manager.get_node_by_name(made.node_name)
        self.authored()
        parent = self.node.get_parameter_by_name("reference_images")
        parent.ensure_length(2)
        for port, child in zip(("path", "image"), parent.get_child_parameters(), strict=True):
            self.send(CreateConnectionRequest(source_node_name=loader.name, source_parameter_name=port,
                target_node_name=self.node.name, target_parameter_name=child.name))
        self.run_node()
        self.assertFalse(self.backend.created, "An empty explicit loader must not run a text-only generation")

        shared = self.folder / "projects"
        unregistered = shared / "superwings12" / "Ai_Ct_image" / "selected.png"
        unregistered.parent.mkdir(parents=True)
        unregistered.write_bytes(PNG)
        self.send(SetParameterValueRequest(node_name=loader.name, parameter_name="path", value=str(unregistered)))
        with mock.patch.object(assets, "PRODUCTION_PROJECTS_ROOT", shared.as_posix()):
            self.run_node()
        self.assert_success()
        refs = self.backend.created[-1].payload()["reference_images"]
        self.assertEqual([base64.b64decode(value.split(",", 1)[1]) for value in refs], [PNG, PNG])

    def test_custom_saved_model_is_not_replaced_before_server_refresh(self):
        self.node.set_parameter_value("model_id", "new-provider/model-not-yet-advertised", initial_setup=True)
        self.assertEqual(self.node.get_parameter_value("model_id"), "new-provider/model-not-yet-advertised")
        self.authored()
        self.run_node()
        self.assertFalse(self.node._execution_succeeded)
        self.assertFalse(self.backend.created)
        self.assertEqual(self.node.get_parameter_value("model_id"), "new-provider/model-not-yet-advertised")

    def test_unregistered_server_key_blocks_before_create(self):
        self.authored()
        unavailable = replace(CAPABILITIES.models[0], credential_ready=False)
        self.backend.capabilities = replace(CAPABILITIES, models=(unavailable,))
        self.run_node()
        self.assertFalse(self.node._execution_succeeded)
        self.assertFalse(self.backend.created)
        self.assertFalse(self.backend.saved)
        self.assertEqual(self.node.get_parameter_value("image_recovery"), {})
        self.assertIn("API 키", self.node.get_parameter_value("result_details") or "")

    def test_model_specific_resolution_ratio_and_authored_options_survive_switches(self):
        self.backend.capabilities = option_capabilities()
        self.run_node(action="connect")
        self.assertEqual(self.node.get_parameter_by_name("image_size").ui_options.get("display_name"), "Resolution / 해상도")
        self.assertEqual(self.node._choices["image_size"].choices, ["1K", "2K", "4K"])
        self.assertEqual(self.node._choices["ratio"].choices, ["1:1", "16:9", "4:3"])
        for key, value in (("image_size", "4K"), ("ratio", "4:3")):
            self.node.set_parameter_value(key, value)
        self.set_option("temperature", 0.4)
        self.set_option("mode", "quality")
        pro_names = dict(self.node._active_option_parameters)
        self.node.set_parameter_value("model_id", SEEDREAM_KEY)
        self.assertEqual(self.node._choices["image_size"].choices, ["1K", "1.5K", "2K"])
        self.assertEqual(self.node._choices["ratio"].choices, ["1:1", "16:9", "9:16"])
        self.assertEqual(self.node.get_parameter_value("image_size"), "2K")
        self.node.set_parameter_value("ratio", "9:16")
        self.set_option("background", "transparent")
        self.set_option("watermark", False)
        nb2_names = dict(self.node._active_option_parameters)
        calls = self.backend.capability_calls
        for _ in range(5):
            self.node.set_parameter_value("model_id", NANO_KEY)
            self.assertEqual(self.node.get_parameter_value("image_size"), "4K")
            self.assertEqual(self.node.get_parameter_value("ratio"), "4:3")
            self.assertEqual(self.option_value("temperature"), 0.4)
            self.assertEqual(self.option_value("mode"), "quality")
            self.assertEqual(self.node._active_option_parameters, pro_names)
            self.assertNotIn("watermark", self.node._active_option_parameters)
            self.node.set_parameter_value("model_id", SEEDREAM_KEY)
            self.assertEqual(self.node.get_parameter_value("image_size"), "2K")
            self.assertEqual(self.node.get_parameter_value("ratio"), "9:16")
            self.assertEqual(self.option_value("background"), "transparent")
            self.assertIs(self.option_value("watermark"), False)
            self.assertEqual(self.node._active_option_parameters, nb2_names)
        self.assertEqual(self.backend.capability_calls, calls, "Page/model switching repeated capability discovery")
        self.assertFalse(self.backend.created)

    def test_model_switch_publishes_resolution_choices_and_value_to_the_editor(self):
        resolution = self.node.get_parameter_by_name("image_size")
        self.node.set_parameter_value("image_size", "8K")
        with mock.patch.object(resolution, "track_change", wraps=resolution.track_change) as track:
            self.send(SetParameterValueRequest(node_name=self.node.name, parameter_name="image_model", value=SEEDREAM_LABEL))
            updates = [call.args[1]["simple_dropdown"] for call in track.call_args_list if call.args[0] == "ui_options"]
            self.assertEqual(updates, [["1K", "1.5K", "2K"]])
            self.assertIn(mock.call("value", "2K"), track.call_args_list)
            track.reset_mock()
            self.send(SetParameterValueRequest(node_name=self.node.name, parameter_name="image_model", value=NANO_LABEL))
            updates = [call.args[1]["simple_dropdown"] for call in track.call_args_list if call.args[0] == "ui_options"]
            self.assertEqual(updates, [["1K", "2K", "4K", "8K"]])
            self.assertIn(mock.call("value", "8K"), track.call_args_list)

    def test_reopen_old_catalogue_repairs_resolutions_and_uses_live_broker_on_run(self):
        self.backend.capabilities = option_capabilities()
        self.run_node(action="connect")
        self.node.set_parameter_value("image_size", "4K")
        self.node.set_parameter_value("image_model", SEEDREAM_LABEL)
        self.node.set_parameter_value("image_size", "4K")
        self.node.set_parameter_value("ratio", "1:8")
        reopened = self.reopen_options_node(self.node)
        self.assertEqual(reopened._choices["image_size"].choices, ["1K", "1.5K", "2K"])
        self.assertEqual(reopened.get_parameter_value("image_size"), "2K")
        self.assertEqual(reopened.get_parameter_value("ratio"), "16:9")
        reopened.set_parameter_value("image_model", NANO_LABEL)
        self.assertEqual(reopened._choices["image_size"].choices, ["1K", "2K", "4K", "8K"])
        self.assertEqual(reopened.get_parameter_value("image_size"), "4K")
        self.assertEqual(self.backend.capability_calls, 1)
        reopened.set_parameter_value("prompt", "Verify the resolution preflight.")
        reopened.set_parameter_value("image_size", "8K")
        self.run_node(reopened)
        self.assertFalse(self.backend.created)
        self.assertIn("8K", reopened.get_parameter_value("result_details") or "")

    def test_legacy_hydration_without_new_cache_preserves_authored_model_core(self):
        # A workflow saved before image_model_settings existed replays only its
        # old native fields. Constructor defaults must not masquerade as saved
        # per-model authoring and overwrite the restored core on Connect.
        self.backend.capabilities = option_capabilities()
        self.node.set_parameter_value("model_id", NANO_KEY, initial_setup=True)
        self.node.set_parameter_value("image_size", "4K", initial_setup=True)
        self.node.set_parameter_value("ratio", "16:9", initial_setup=True)
        self.authored()
        self.run_node(action="connect")
        self.assertEqual(self.node.get_parameter_value("model_id"), NANO_KEY)
        self.assertEqual(self.node.get_parameter_value("image_size"), "4K")
        self.assertEqual(self.node.get_parameter_value("ratio"), "16:9")
        self.node.set_parameter_value("model_id", SEEDREAM_KEY)
        self.node.set_parameter_value("model_id", NANO_KEY)
        self.assertEqual(self.node.get_parameter_value("image_size"), "4K")
        self.assertEqual(self.node.get_parameter_value("ratio"), "16:9")
        self.run_node()
        self.assert_success()
        payload = self.backend.created[-1].payload()
        self.assertEqual((payload["model"], payload["image_size"], payload["ratio"]),
                         (NANO_ID, "4K", "16:9"))

    def test_advertised_native_types_preserve_zero_false_and_original_strings(self):
        from griptape_nodes.exe_types.param_types.parameter_bool import ParameterBool
        from griptape_nodes.exe_types.param_types.parameter_float import ParameterFloat
        from griptape_nodes.exe_types.param_types.parameter_int import ParameterInt
        from griptape_nodes.exe_types.param_types.parameter_string import ParameterString
        self.backend.capabilities = option_capabilities(custom_seedream_options=True)
        self.run_node(action="connect")
        self.node.set_parameter_value("model_id", SEEDREAM_KEY)
        self.authored()
        overrides = {"custom_mode": "quality", "custom_budget": 0, "custom_weight": 0.0,
                     "custom_enabled": False, "custom_label": "  exact {literal} 0 OFF  "}
        types = {"custom_mode": ParameterString, "custom_budget": ParameterInt, "custom_weight": ParameterFloat,
                 "custom_enabled": ParameterBool, "custom_label": ParameterString}
        for key, value in overrides.items():
            parameter = self.option_parameter(key)
            self.assertIsInstance(parameter, types[key])
            self.assertEqual(parameter.allowed_modes, {ParameterMode.INPUT, ParameterMode.PROPERTY})
            self.assertTrue(parameter.serializable, "Native scalar options must not poison the SDK shared value tracker")
            self.assertFalse(parameter.ui_options.get("hide_handles"))
            self.set_option(key, value)
        self.run_node()
        self.assert_success()
        payload = self.backend.created[-1].payload()
        self.assertEqual(payload["model_options"], overrides)
        self.assertEqual(payload["model_options_schema_revision"], "custom-seedream-fixture-v1")
        self.assertIs(payload["model_options"]["custom_enabled"], False)
        self.assertIs(type(payload["model_options"]["custom_budget"]), int)
        self.assertNotIn("auto_image_resize", payload)

    def test_core_options_and_client_resize_snapshot_are_frozen_before_discovery(self):
        self.backend.capabilities = option_capabilities()
        self.run_node(action="connect")
        self.authored()
        self.node.set_parameter_value("image_size", "4K")
        self.node.set_parameter_value("ratio", "4:3")
        self.node.set_parameter_value("auto_image_resize", True)
        self.set_option("temperature", 0.0)
        self.set_option("top_p", 0.0)
        self.set_option("use_google_search", False)
        self.set_option("seed", 0)
        self.set_option("label", "before discovery")
        self.backend.capabilities_started.clear()
        self.backend.block_capabilities = True

        async def scenario():
            running = asyncio.create_task(self.node.aprocess())
            self.assertTrue(await asyncio.to_thread(self.backend.capabilities_started.wait, 5))
            self.node.set_parameter_value("image_size", "1K")
            self.node.set_parameter_value("ratio", "16:9")
            self.node.set_parameter_value("auto_image_resize", False)
            self.set_option("temperature", 1.2)
            self.set_option("use_google_search", True)
            self.set_option("label", "next run")
            self.backend.capabilities_release.set()
            await running

        with mock.patch.object(target, "prepare_invocation", wraps=protocol.prepare_invocation) as prepare:
            asyncio.run(scenario())
        self.assert_success()
        payload = self.backend.created[-1].payload()
        self.assertEqual((payload["image_size"], payload["ratio"]), ("4K", "4:3"))
        self.assertEqual(payload["model_options"]["temperature"], 0.0)
        self.assertEqual(payload["model_options"]["top_p"], 0.0)
        self.assertIs(payload["model_options"]["use_google_search"], False)
        self.assertEqual(payload["model_options"]["seed"], 0)
        self.assertEqual(payload["model_options"]["label"], "before discovery")
        self.assertIs(prepare.call_args.kwargs["auto_image_resize"], True)
        self.assertEqual(self.node.get_parameter_value("image_size"), "1K")
        self.assertEqual(self.option_value("label"), "next run")
        self.assertNotIn("auto_image_resize", payload)

    def test_per_model_settings_and_advertised_controls_survive_native_cold_reopen(self):
        self.backend.capabilities = option_capabilities(custom_seedream_options=True)
        self.run_node(action="connect")
        self.authored()
        self.node.set_parameter_value("image_size", "4K")
        self.set_option("temperature", 0.2)
        self.node.set_parameter_value("model_id", SEEDREAM_KEY)
        self.node.set_parameter_value("image_size", "1.5K")
        self.node.set_parameter_value("auto_image_resize", False)
        self.set_option("custom_budget", 0)
        self.set_option("custom_enabled", False)
        self.set_option("custom_label", "cold saved authoring")
        before = self.model_settings()
        names_before = sorted(parameter.name for parameter in self.node.parameters
                              if parameter.name.startswith("model_option__"))
        calls_before = self.backend.capability_calls, len(self.backend.created), len(self.backend.saved)
        reopened = self.reopen_options_node(self.node)
        self.assertEqual(self.model_settings(reopened), before)
        self.assertEqual(sorted(parameter.name for parameter in reopened.parameters
                                if parameter.name.startswith("model_option__")), names_before,
                         "Native parameter hydration duplicated dynamic controls or generated _1 names")
        self.assertEqual(reopened.get_parameter_value("model_id"), SEEDREAM_KEY)
        self.assertEqual(self.option_value("custom_label", reopened), "cold saved authoring")
        self.assertIs(self.option_value("custom_enabled", reopened), False)
        self.assertEqual(self.option_value("custom_budget", reopened), 0)
        reopened.set_parameter_value("model_id", NANO_KEY)
        self.assertEqual(reopened.get_parameter_value("image_size"), "4K")
        self.assertEqual(self.option_value("temperature", reopened), 0.2)
        reopened.set_parameter_value("model_id", SEEDREAM_KEY)
        self.assertEqual(reopened.get_parameter_value("image_size"), "1.5K")
        self.assertIs(reopened.get_parameter_value("auto_image_resize"), False)
        self.assertEqual(calls_before, (self.backend.capability_calls, len(self.backend.created), len(self.backend.saved)),
                         "Cold reopen or cached model switching made a request")

    def test_nano_banana_3_requires_the_native_broker_contract(self):
        self.authored()
        self.backend.capabilities = protocol.parse_capabilities(LEGACY_RAW_CAPABILITIES)
        self.run_node()
        self.assertFalse(self.node._execution_succeeded)
        self.assertFalse(self.backend.created)
        self.assertIn("이미지 출력 계약", self.node.get_parameter_value("result_details"))

    def test_nano_banana_3_uses_broker_resolutions_and_search_options_for_both_tasks(self):
        raw = deepcopy(LEGACY_RAW_CAPABILITIES)
        model = raw["models"][0]
        model.update(image_sizes=["1K", "2K", "4K"], aspect_ratios=[
            "1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1", "4:3", "4:5", "5:4", "8:1", "9:16", "16:9", "21:9"],
            defaults={"ratio": "16:9", "image_size": "1K"},
            option_schema={"schema": protocol.OPTION_SCHEMA, "revision": "google-gemini-nano-banana-3-options-v1",
                           "properties": {key: {"type": "boolean", "default": False}
                                          for key in ("use_google_search", "use_google_image_search")}})
        advertised = native_contract(raw)
        advertised["additional_models"] = [advertised["models"].pop(0)]
        self.backend.capabilities = protocol.parse_capabilities(advertised)
        self.authored()
        self.assertEqual(self.node._choices["image_size"].choices, ["1K", "2K", "4K", "8K"])
        self.run_node(action="connect")
        self.assertEqual(self.node._choices["image_size"].choices, ["1K", "2K", "4K"])
        self.assertEqual(self.node._choices["ratio"].choices, model["aspect_ratios"])
        self.assertEqual(self.node.get_parameter_value("ratio"), "16:9")
        self.assertEqual(set(self.node._active_option_parameters), {"use_google_search", "use_google_image_search"})
        self.node.set_parameter_value("image_task", "Text to Image")
        self.set_option("use_google_search", True)
        self.run_node()
        self.assert_success()
        reference, shared = self._registered_image("nb3-edit.png")
        self.references([ImageUrlArtifact(value=str(reference))])
        self.node.set_parameter_value("image_task", "Image to Image")
        self.node.set_parameter_value("image_size", "4K")
        with shared:
            self.run_node()
        self.assert_success()
        text, edit = [invocation.payload() for invocation in self.backend.created]
        self.assertEqual((text["task"], text["image_size"], text["reference_images"]), ("text-to-image", "1K", []))
        self.assertEqual((edit["task"], edit["image_size"], len(edit["reference_images"])), ("image-to-image", "4K", 1))
        for payload in (text, edit):
            self.assertEqual(payload["model"], NANO_ID)
            self.assertEqual(payload["model_options"], {"use_google_search": True, "use_google_image_search": False})

    def test_retired_nano_21_job_reopens_and_retrieves_without_creating(self):
        old_id = protocol.NANO_BANANA_21_ID
        raw = deepcopy(LEGACY_RAW_CAPABILITIES)
        raw["models"][0].update(model_id=old_id, display_name="Nano Banana 2.1")
        old = protocol.parse_capabilities(native_contract(raw))
        invocation = protocol.prepare_invocation(old, model_id=old_id, provider="google", task="text-to-image",
            prompt="Already submitted", ratio="16:9", image_size="1K", output_format="native",
            client_request_id="img-old-nano-21", provider_request_contract=protocol.GOOGLE_NATIVE_CONTRACT)
        self.backend.created.append(invocation)
        self.node.set_parameter_value("model_id", f"google/{old_id}", initial_setup=True)
        self.node.set_parameter_value("image_recovery", {
            "schema": target._CHECKPOINT_SCHEMA, "broker_url": "https://broker.invalid", "provider": "google",
            "model_id": old_id, "client_request_id": invocation.client_request_id, "task_id": "job-personal-1",
            "status": "running", "output_path": str(self.folder / "old.png"),
            "provider_request_contract": protocol.GOOGLE_NATIVE_CONTRACT,
        }, initial_setup=True)
        reopened = self.reopen_options_node(self.node)
        self.assertEqual(reopened.get_parameter_value("image_model"), "Nano Banana 2.1 (기존 결과 조회)")
        self.run_node(reopened, "retrieve")
        self.assert_success(reopened)
        self.assertEqual(reopened.get_parameter_value("image_recovery")["task_id"], "job-personal-1")
        self.assertEqual(self.backend.refreshed, [("job-personal-1", invocation.client_request_id)])
        reopened.set_parameter_value("prompt", "A new prompt")
        self.run_node(reopened)
        self.assertEqual(len(self.backend.created), 1)

    def test_removed_advertised_custom_option_is_preserved_and_rejected_before_create(self):
        self.backend.capabilities = option_capabilities()
        self.run_node(action="connect")
        self.authored()
        self.set_option("mode", "quality")
        original_model = self.backend.capabilities.models[0]
        changed = replace(original_model, option_schema_revision="pro-fixture-v2",
                          options=tuple(option for option in original_model.options if option.name != "mode"))
        self.backend.capabilities = replace(self.backend.capabilities, models=(changed, self.backend.capabilities.models[1]))
        self.run_node()
        self.assertFalse(self.node._execution_succeeded)
        self.assertFalse(self.backend.created, "A disappeared authored option was silently dropped")
        state = self.model_settings()["models"][NANO_KEY]
        self.assertEqual(state["options"]["mode"], "quality")

    def test_unbounded_advertised_number_builds_native_control_and_submits(self):
        caps = option_capabilities(custom_seedream_options=True)
        future = caps.models[-1]
        spec = protocol.parse_option_spec("custom_weight", {"type": "number", "default": 0.5})
        future = replace(future, options=tuple(spec if item.name == spec.name else item for item in future.options))
        self.backend.capabilities = replace(caps, models=(*caps.models[:-1], future))
        self.run_node(action="connect")
        self.node.set_parameter_value("model_id", SEEDREAM_KEY)
        self.authored()
        self.set_option("custom_weight", 0.75)
        self.run_node()
        self.assert_success()
        self.assertEqual(self.backend.created[-1].payload()["model_options"]["custom_weight"], 0.75)

    def test_offset_step_number_uses_advertised_origin_without_native_rejection(self):
        caps = option_capabilities(custom_seedream_options=True)
        future = caps.models[-1]
        spec = protocol.parse_option_spec("custom_weight", {
            "type": "number", "default": 0.05, "minimum": 0.05, "maximum": 1.05, "step": 0.1})
        future = replace(future, options=tuple(spec if item.name == spec.name else item for item in future.options))
        self.backend.capabilities = replace(caps, models=(*caps.models[:-1], future))
        self.run_node(action="connect")
        self.node.set_parameter_value("model_id", SEEDREAM_KEY)
        self.authored()
        self.set_option("custom_weight", 0.15)
        self.assertEqual(self.option_value("custom_weight"), 0.15)
        self.run_node()
        self.assert_success()
        self.assertEqual(self.backend.created[-1].payload()["model_options"]["custom_weight"], 0.15)

    def test_number_to_integer_schema_change_preserves_fraction_and_rejects_before_create(self):
        caps = option_capabilities(custom_seedream_options=True)
        self.backend.capabilities = caps
        self.run_node(action="connect")
        self.node.set_parameter_value("model_id", SEEDREAM_KEY)
        self.authored()
        self.set_option("custom_weight", 0.5)
        future = caps.models[-1]
        spec = protocol.parse_option_spec("custom_weight", {"type": "integer", "default": 0, "minimum": 0, "maximum": 8})
        future = replace(future, option_schema_revision="future-integer-v2",
            options=tuple(spec if item.name == spec.name else item for item in future.options))
        self.backend.capabilities = replace(caps, models=(*caps.models[:-1], future))
        self.run_node(action="connect")
        self.assertEqual(self.option_value("custom_weight"), 0.5, "New integer converter truncated an authored fraction")
        state = self.model_settings()["models"][SEEDREAM_KEY]
        self.assertEqual(state["options"]["custom_weight"], 0.5)
        self.run_node()
        self.assertFalse(self.node._execution_succeeded)
        self.assertFalse(self.backend.created)
        self.assertEqual(self.option_value("custom_weight"), 0.5)
        reopened = self.reopen_options_node(self.node)
        self.assertEqual(self.option_value("custom_weight", reopened), 0.5,
                         "Cold hydrate truncated the original invalid-for-integer fraction")
        restored_state = self.model_settings(reopened)["models"][SEEDREAM_KEY]
        self.assertEqual(restored_state["options"]["custom_weight"], 0.5)
        self.run_node(reopened)
        self.assertFalse(reopened._execution_succeeded)
        self.assertFalse(self.backend.created)
        self.assertEqual(self.option_value("custom_weight", reopened), 0.5)

    def test_schema_label_revision_refresh_keeps_native_structure_bounded(self):
        caps = option_capabilities(custom_seedream_options=True)
        self.backend.capabilities = caps
        self.run_node(action="connect")
        self.node.set_parameter_value("model_id", SEEDREAM_KEY)
        self.set_option("custom_label", "preserved authored label")
        count = len([parameter for parameter in self.node.parameters if parameter.name.startswith("model_option__")])
        for index in range(12):
            previous = self.backend.capabilities.models[-1]
            future = replace(previous, option_schema_revision=f"future-label-v{index}", options=tuple(
                replace(spec, label=f"Label revision {index}") if spec.name == "custom_label" else spec
                for spec in previous.options))
            self.backend.capabilities = replace(caps, models=(*caps.models[:-1], future))
            self.run_node(action="connect")
            self.assertEqual(len([parameter for parameter in self.node.parameters
                                  if parameter.name.startswith("model_option__")]), count,
                             "Schema labels/revisions leaked stale native controls")
            self.assertEqual(self.option_value("custom_label"), "preserved authored label")
        self.assertFalse(self.backend.created)

    def test_shared_boolean_value_tracker_preserves_completed_status_during_native_reopen(self):
        # The SDK tracker caches serializability by id(value). An opt-out True
        # control before Status poisoned the same singleton used by successful
        # completion. Both scalar controls and completion must serialize.
        self.backend.capabilities = option_capabilities()
        self.run_node(action="connect")
        self.authored()
        self.node.set_parameter_value("auto_image_resize", True)
        self.set_option("use_google_search", True)
        self.assertTrue(self.node.get_parameter_by_name("auto_image_resize").serializable)
        for name in self.node._active_option_parameters.values():
            self.assertTrue(self.node.get_parameter_by_name(name).serializable)
        self.run_node()
        original = self.assert_success()
        checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
        reopened = self.reopen_options_node(self.node)
        self.assertIs(reopened.get_parameter_value("was_successful"), True)
        self.assertIs(reopened.parameter_output_values.get("was_successful"), True)
        self.assertEqual(reopened.get_parameter_value("image_recovery"), checkpoint)
        self.assertEqual(Path(reopened.parameter_output_values["IMAGE_OUT"].value).read_bytes(), PNG)
        self.assertEqual(reopened.parameter_output_values["IMAGE_OUT"].value, original.value)
        self.assertIs(reopened.get_parameter_value("auto_image_resize"), True)
        self.assertIs(self.option_value("use_google_search", reopened), True)
        self.assertEqual(len(self.backend.created), 1)

    def test_native_save_restore_keeps_original_checkpoint_and_retrieves(self):
        self.authored()
        # Model an existing workflow made before the fixed header contract.
        legacy_header = self.node.get_parameter_by_name("HMB_IMAGE_GENERATION_UI")
        for key in ("expandable", "resizable", "max_height", "widget_height", "compact"):
            legacy_header.ui_options.pop(key, None)
        legacy_header.ui_options.update(height=72, min_height=72)
        self.run_node()
        first = self.assert_success()
        checkpoint = deepcopy(self.node.get_parameter_value("image_recovery"))
        pool = {}
        serialized = self.send(SerializeNodeToCommandsRequest(node_name=self.node.name,
            unique_parameter_uuid_to_values=pool, serialize_all_parameter_values=True))
        old_name = self.node.name
        self.send(DeleteNodeRequest(node_name=old_name))
        commands = deepcopy(serialized.serialized_node_commands)
        commands.create_node_command.node_name = old_name
        commands.create_node_command.override_parent_flow_name = self.flow.name
        result = self.send(DeserializeNodeFromCommandsRequest(serialized_node_commands=commands))
        reopened = self.configure(self.engine.node_manager.get_node_by_name(result.node_name))
        for indirect in serialized.set_parameter_value_commands:
            request = deepcopy(indirect.set_parameter_value_command)
            request.node_name = reopened.name
            request.value = decode_value(deepcopy(pool[indirect.unique_value_uuid]))
            request.initial_setup = True
            self.send(request)
        self.assertEqual(reopened.get_parameter_value("image_recovery"), checkpoint)
        self.assertEqual(reopened.get_parameter_value("prompt"), "Keep the exact authored image prompt {literal} 0 OFF")
        self.assertIs(reopened.status_component.get_parameter_group().ui_options.get("collapsed"), True)
        header = reopened.get_parameter_by_name("HMB_IMAGE_GENERATION_UI")
        self.assertIs(header.ui_options.get("expandable"), False)
        self.assertEqual(header.ui_options.get("height"), 64)
        self.assertTrue(callable(reopened.get_parameter_by_name("broker_connect_refresh").on_click_callback))
        self.assertTrue(callable(reopened.get_parameter_by_name("generation_refresh").on_click_callback))
        self.run_node(reopened, "retrieve")
        self.assertEqual(self.assert_success(reopened).value, first.value)
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.saved), 1)


    def assert_local_display(self, node=None):
        from urllib.parse import urlsplit, unquote
        from griptape_nodes.retained_mode.events.node_events import GetAllNodeInfoRequest
        from griptape_nodes.retained_mode.events.parameter_events import GetNodeElementDetailsRequest, GetParameterValueRequest
        node = node or self.node
        stored = node.parameter_output_values["IMAGE_OUT"]
        details = self.send(GetNodeElementDetailsRequest(node_name=node.name))
        snapshot = self.send(GetAllNodeInfoRequest(node_name=node.name))
        for name in ("IMAGE_OUT", "image_url"):
            element = node.get_parameter_by_name(name).element_id
            display = details.element_details["element_id_to_value"][element]
            self.assertIsNot(display, stored)
            self.assertTrue(display.value.startswith(("http://localhost:", "http://127.0.0.1:")))
            driver = node.engine.static_files_manager.storage_driver
            served = unquote(urlsplit(display.value).path)
            base_path = urlsplit(driver.base_url).path
            if served.startswith(base_path + "/"):
                resolved = Path(driver.workspace_directory) / served[len(base_path) + 1:]
            else:
                external = base_path.rsplit("/workspace", 1)[0] + "/external/"
                self.assertTrue(served.startswith(external))
                resolved = Path(served[len(external):])
            self.assertEqual(resolved.resolve(), Path(stored.value).resolve())
            self.assertEqual(display.name, stored.name)
            self.assertEqual(display.meta, stored.meta)
            self.assertEqual(snapshot.element_id_to_value[element].value, display.value)
            self.assertEqual(snapshot.element_id_to_value[element].id, display.id)
            raw = self.send(GetParameterValueRequest(node_name=node.name, parameter_name=name)).value
            self.assertEqual(raw.value, stored.value)
        return display

    def test_preview_snapshots_keep_original_files_task_and_outputs(self):
        self.authored(); self.run_node()
        stored = self.assert_success()
        checkpoint = self.node._checkpoint()
        before = Path(stored.value).stat()
        display = self.assert_local_display()
        self.assertIs(self.node.parameter_output_values["IMAGE_OUT"], stored)
        self.assertEqual(self.node._checkpoint(), checkpoint)
        self.assertEqual(Path(stored.value).stat(), before)
        self.assertEqual(self.assert_local_display().id, display.id)
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.saved), 1)

    def test_preview_native_save_reopen_remints_current_port_without_retrieve(self):
        self.authored(); self.run_node()
        original = self.assert_success()
        checkpoint = self.node._checkpoint()
        self.assert_local_display()
        reopened = self.reopen_options_node(self.node)
        driver = reopened.engine.static_files_manager.storage_driver
        with mock.patch.object(driver, "base_url", "http://127.0.0.1:9918/workspace"):
            display = self.assert_local_display(reopened)
            self.assertTrue(display.value.startswith("http://127.0.0.1:9918/"))
        self.assertEqual(reopened._checkpoint(), checkpoint)
        self.assertEqual(reopened.parameter_output_values["IMAGE_OUT"].value, original.value)
        self.assertEqual(reopened.parameter_output_values["generation_id"], checkpoint["task_id"])
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.saved), 1)

    def test_preview_literal_unicode_space_hash_and_percent_filename(self):
        from urllib.parse import urlsplit, unquote
        path = self.folder / "개인 #100% result.png"
        path.write_bytes(PNG)
        artifact = ImageUrlArtifact(value=str(path), name=path.name)
        self.node.parameter_output_values["IMAGE_OUT"] = artifact
        self.node.parameter_output_values["image_url"] = artifact
        display = self.assert_local_display()
        self.assertEqual(urlsplit(display.value).fragment, "")
        self.assertIn("%23", display.value)
        self.assertIn("%25", display.value)
        self.assertTrue(unquote(urlsplit(display.value).path).endswith(path.name))
        self.assertEqual(path.read_bytes(), PNG)
        self.assertFalse(self.backend.created)

    def test_preview_does_not_use_cloud_or_custom_storage_driver(self):
        self.authored(); self.run_node()
        stored = self.assert_success()
        driver = SimpleNamespace(create_signed_download_url=mock.Mock(side_effect=forbidden))
        with mock.patch.object(type(self.node.engine.static_files_manager), "storage_driver",
                               new_callable=mock.PropertyMock, create=True, return_value=driver):
            self.assertIs(self.node.get_display_value_for_output("IMAGE_OUT", stored), stored)
            driver.create_signed_download_url.assert_not_called()
        self.assert_success()

    def test_preview_rejects_unrelated_or_remote_read_url(self):
        self.authored(); self.run_node()
        stored = self.assert_success()
        driver = self.node.engine.static_files_manager.storage_driver
        for url in ("https://broker.invalid/image.png?v=1", "http://localhost:8124/workspace/wrong.png?v=1"):
            with mock.patch.object(driver, "create_signed_download_url", return_value=url):
                self.assertIs(self.node.get_display_value_for_output("IMAGE_OUT", stored), stored)
        with mock.patch.object(driver, "base_url", "https://remote.invalid/workspace"):
            self.assertIs(self.node.get_display_value_for_output("IMAGE_OUT", stored), stored)
        self.assert_success()

    def test_preview_missing_file_or_mint_error_does_not_reverse_success(self):
        self.authored(); self.run_node()
        stored = self.assert_success(); checkpoint = self.node._checkpoint()
        driver = self.node.engine.static_files_manager.storage_driver
        with mock.patch.object(driver, "create_signed_download_url", side_effect=RuntimeError("fixture display unavailable")):
            self.assertIs(self.node.get_display_value_for_output("IMAGE_OUT", stored), stored)
        Path(stored.value).unlink()
        self.assertIs(self.node.get_display_value_for_output("IMAGE_OUT", stored), stored)
        self.assertEqual(self.node._checkpoint(), checkpoint)
        self.assertTrue(self.node._execution_succeeded)

    def test_preview_replacement_or_deletion_during_mint_is_not_published(self):
        self.authored(); self.run_node()
        stored = self.assert_success(); path = Path(stored.value)
        driver = self.node.engine.static_files_manager.storage_driver
        mint = driver.create_signed_download_url
        def replaced(p):
            url = mint(p)
            path.write_bytes(PNG + b"fixture replacement")
            return url
        with mock.patch.object(driver, "create_signed_download_url", side_effect=replaced):
            self.assertIs(self.node.get_display_value_for_output("IMAGE_OUT", stored), stored)
        path.write_bytes(PNG)
        def deleted(p):
            url = mint(p); self.node._deleted = True; return url
        with mock.patch.object(driver, "create_signed_download_url", side_effect=deleted):
            self.assertIs(self.node.get_display_value_for_output("IMAGE_OUT", stored), stored)
        self.assertTrue(self.node._execution_succeeded)

    def test_preview_remote_artifact_and_unrelated_outputs_keep_native_values(self):
        image = ImageUrlArtifact(value="https://example.invalid/existing.png", name="existing.png")
        self.assertIs(self.node.get_display_value_for_output("IMAGE_OUT", image), image)
        self.assertIsNone(self.node.get_display_value_for_output("IMAGE_OUT", None))
        self.assertEqual(self.node.get_display_value_for_output("generation_id", "saved-task"), "saved-task")
        self.assertEqual(self.node.get_display_value_for_output("text", "literal result"), "literal result")
        self.assertFalse(self.backend.created)


if __name__ == "__main__":
    result = unittest.main(exit=False)
    print(json.dumps(dict(status="PASS" if result.result.wasSuccessful() else "FAIL",
        tests=result.result.testsRun, transport="mock-only", paid_generation=False)))
    sys.exit(0 if result.result.wasSuccessful() else 1)
