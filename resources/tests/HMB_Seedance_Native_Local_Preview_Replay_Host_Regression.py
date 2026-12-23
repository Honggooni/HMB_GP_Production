"""Actual SDK output replay and browser snapshots project a local original.

No manual restore callback is allowed: is_output=True must work immediately
through the supported display hook, including native serialize/delete/reopen.
Only temporary fixture nodes/media/config are used. No render/network/usersave.
"""
from __future__ import annotations
import asyncio
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import inspect
import io
import logging
import os
from pathlib import Path
import socket
import sys
import tempfile
from unittest import mock
from hmb_host_workflow import run_in_fixture_workflow

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
ATTEMPTS = []

def deny(*args, **kwargs):
    ATTEMPTS.append('unexpected_network_or_generation')
    raise AssertionError('Read-only native preview replay attempted a prohibited operation')

def send(engine, request):
    request.broadcast_result = False
    result = engine.handle_request(request)
    assert result.succeeded(), str(result.result_details)
    return result

def identity(path):
    stat = path.stat()
    return hashlib.sha256(path.read_bytes()).hexdigest(), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns

async def exercise(engine, temporary):
    import HMBSeedanceGeneration as target
    import httpx
    from PIL import Image
    from griptape_nodes_app.servers.static import _create_app
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest, GetAllNodeInfoRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest, GetNodeElementDetailsRequest, GetParameterValueRequest
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest, DeserializeFlowFromCommandsRequest, DeleteFlowRequest
    schema = LibrarySchema.model_validate_json((ROOT / 'griptape-nodes-library.json').read_text(encoding='utf-8-sig'))
    library = LibraryRegistry.generate_new_library(schema)
    definition = next(row for row in schema.nodes if row.class_name == 'HMBSeedanceGeneration')
    library.register_lazy_node_type(definition.class_name, definition.metadata, lambda: target.HMBSeedanceGeneration)
    engine.event_manager.initialize_queue()
    try:
        ensured = send(engine, EnsureWorkflowAndFlowRequest(flow_name='SyntheticNativePreviewHydration'))
        flow_name = ensured.flow_name
        saved = {}
        for slot in range(1, 6):
            created = send(engine, CreateNodeRequest(node_type='HMBSeedanceGeneration',
                node_name=f'Synthetic Native Preview {slot}', specific_library_name=schema.name,
                initial_setup=True, create_error_proxy_on_failure=False))
            node = engine.node_manager.get_node_by_name(created.node_name)
            assert_widget_bindings(node, target)
            path = temporary / f'slot {slot} # 75%-original.mov'
            path.write_bytes(b'synthetic immutable original movie fixture ' + bytes([slot]))
            original = target.VideoUrlArtifact(value=str(path), name=path.name, meta={'slot': slot})
            originals = identity(path)
            driver = engine.static_files_manager.storage_driver
            workspace = Path(driver.workspace_directory).resolve()
            assert workspace.is_relative_to(temporary.resolve())
            directory = workspace if slot % 2 else temporary
            frame_path = directory / f'Last frame {slot} # 75%.png'
            with Image.new('RGB', (8, 6), (slot, 44, 199)) as frame:
                frame.save(frame_path)
            original_frame = target.ImageUrlArtifact(value=str(frame_path), name=frame_path.name, meta={'slot': slot})
            # Native saved outputs bypass the node setter and after-value hook.
            # Exercise both recorded output orders. Never call a restore method.
            keys = ('video_url', 'VIDEO_OUT') if slot % 2 else ('VIDEO_OUT', 'video_url')
            for name in keys:
                send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=name,
                    value=original, initial_setup=True, is_output=True))
            send(engine, SetParameterValueRequest(node_name=node.name, parameter_name='generation_id',
                value=f'job-saved-slot-{slot}', initial_setup=True, is_output=True))
            send(engine, SetParameterValueRequest(node_name=node.name, parameter_name='last_frame_url',
                value=original_frame, initial_setup=True, is_output=True))
            node.set_parameter_value('resolution', '480p', initial_setup=True)
            native = assert_snapshot(engine, node, original)
            native_frame = assert_last_frame_snapshot(engine, node, original_frame)
            assert ('/workspace/' if slot % 2 else '/external/') in native_frame.value
            # Desktop 0.35 requires the server binding even for the in-process ASGI transport.
            binding = {'bound_host': '127.0.0.1'} if 'bound_host' in inspect.signature(_create_app).parameters else {}
            app = _create_app(driver.base_url, **binding)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as browser:
                response = await browser.get(native_frame.value)
            assert response.status_code == 200 and response.headers['content-type'] == 'image/png'
            assert response.content == frame_path.read_bytes()
            with Image.open(io.BytesIO(response.content)) as frame:
                assert frame.getpixel((0, 0)) == (slot, 44, 199)
            for _ in range(10):
                assert_snapshot(engine, node, original, expected_id=native.id)
                assert_last_frame_snapshot(engine, node, original_frame, expected_id=native_frame.id)
            assert identity(path) == originals
            assert node.get_parameter_value('resolution') == '480p'
            saved[node.name] = original.value, originals, f'job-saved-slot-{slot}', original_frame.value
        serialized = send(engine, SerializeFlowToCommandsRequest(flow_name=flow_name))
        send(engine, DeleteFlowRequest(flow_name=None))
        restored = send(engine, DeserializeFlowFromCommandsRequest(serialized_flow_commands=serialized.serialized_flow_commands))
        flow = engine.flow_manager.get_flow_by_name(restored.flow_name)
        for name, (path, originals, task_id, frame_path) in saved.items():
            node = flow.nodes[name]
            assert_widget_bindings(node, target)
            canonical = node.parameter_output_values['VIDEO_OUT']
            assert canonical.value == path
            assert node.parameter_output_values['video_url'].value == path
            assert node.parameter_output_values['generation_id'] == task_id
            native = assert_snapshot(engine, node, canonical)
            canonical_frame = node.parameter_output_values['last_frame_url']
            assert canonical_frame.value == frame_path
            native_frame = assert_last_frame_snapshot(engine, node, canonical_frame)
            for _ in range(10):
                assert_snapshot(engine, node, canonical, expected_id=native.id)
                assert_last_frame_snapshot(engine, node, canonical_frame, expected_id=native_frame.id)
            assert node.get_parameter_value('resolution') == '480p'
            assert identity(Path(path)) == originals
        # After checking native replay unassisted, simulate a stale editor
        # snapshot on one node only. Other shots still own their own widgets.
        assert_widget_repair(node, target)
        assert node.parameter_output_values['VIDEO_OUT'].value == path
        assert node.parameter_output_values['generation_id'] == task_id
        for name in saved:
            assert_widget_bindings(flow.nodes[name], target)
        assert not ATTEMPTS
        print('HMB_NATIVE_PREVIEW_REPLAY_HOST=PASS (5 nodes; native snapshots and serialize/delete/reopen; browser local routes return exact PNGs; canonical MOV/PNG/Task unchanged; render/network/user-save0)')
    finally:
        LibraryRegistry.unregister_library(schema.name, event_manager=engine.event_manager)

def assert_widget_bindings(node, target):
    # All six distinct fields must retain their widget after native replay.
    fields = (target.SEEDANCE_SHOT_WIDGET_PARAMETER, target.SEEDANCE_REFRESH_COMMAND_PARAMETER,
              target.BROKER_SERVER_URL_PARAMETER, target.SEEDANCE_ONLY_SHOT_PARAMETER,
              'kling_audio_source', target.VIDEO_GALLERY)
    widgets = []
    for field in fields:
        parameter = node.get_parameter_by_name(field)
        assert parameter.ui_options['widget'] == target.SEEDANCE_SHOT_WIDGET_NAME, field
        assert parameter.ui_options['library'] == target.SEEDANCE_SHOT_WIDGET_LIBRARY_NAME, field
        trait, = parameter.find_elements_by_type(target.Widget)
        widgets.append(trait)
    assert len({id(widget) for widget in widgets}) == len(fields)
    return widgets


def assert_widget_repair(node, target):
    widgets = assert_widget_bindings(node, target)
    audio = node.get_parameter_by_name('kling_audio_source')
    choices, = audio.find_elements_by_type(target.Options)
    audio.remove_trait(widgets[4])
    node.get_parameter_by_name(target.VIDEO_GALLERY).add_trait(
        target.Widget(name=target.SEEDANCE_SHOT_WIDGET_NAME, library=target.SEEDANCE_SHOT_WIDGET_LIBRARY_NAME))
    widgets[0].library = 'obsolete'
    widgets[1].name = 'ObsoleteWidget'
    # Exercise only the widget part of hydration. The replay safety guard
    # intentionally prohibits scheduling a media refresh in this fixture.
    node._ensure_generation_widgets()
    repaired = assert_widget_bindings(node, target)
    assert repaired[2] is widgets[2] and repaired[3] is widgets[3]
    node._ensure_generation_widgets()
    assert all(a is b for a, b in zip(repaired, assert_widget_bindings(node, target)))
    retained, = audio.find_elements_by_type(target.Options)
    assert retained is choices and list(retained.choices) == ['stock', 'sound_library']


def assert_snapshot(engine, node, canonical, *, expected_id=None):
    from griptape_nodes.retained_mode.events.node_events import GetAllNodeInfoRequest
    from griptape_nodes.retained_mode.events.parameter_events import GetNodeElementDetailsRequest, GetParameterValueRequest
    key = node.get_parameter_by_name('video_url').element_id
    details = send(engine, GetNodeElementDetailsRequest(node_name=node.name))
    native = details.element_details['element_id_to_value'][key]
    assert native is not canonical and native.value.startswith(('http://127.0.0.1:', 'http://localhost:'))
    assert "%23" in native.value and "%25" in native.value
    assert native.value == node._local_original_generation_preview()['url']
    assert native.name == canonical.name and native.meta == canonical.meta
    if expected_id is not None: assert native.id == expected_id
    snapshot = send(engine, GetAllNodeInfoRequest(node_name=node.name))
    assert snapshot.element_id_to_value[key].value == native.value
    assert snapshot.element_id_to_value[key].id == native.id
    raw = send(engine, GetParameterValueRequest(node_name=node.name, parameter_name='video_url'))
    assert raw.value.value == canonical.value
    assert node.parameter_output_values['VIDEO_OUT'] is canonical
    # All unrelated output parameters retain the parent SDK's display rules.
    task = node.parameter_output_values.get('generation_id')
    assert node.get_display_value_for_output('generation_id', task) == task
    return native


def assert_last_frame_snapshot(engine, node, canonical, *, expected_id=None):
    from griptape_nodes.retained_mode.events.node_events import GetAllNodeInfoRequest
    from griptape_nodes.retained_mode.events.parameter_events import GetNodeElementDetailsRequest, GetParameterValueRequest

    key = node.get_parameter_by_name('last_frame_url').element_id
    details = send(engine, GetNodeElementDetailsRequest(node_name=node.name))
    native = details.element_details['element_id_to_value'][key]
    assert native.value.startswith(('http://127.0.0.1:', 'http://localhost:'))
    assert '%23' in native.value and '%25' in native.value
    assert native.name == canonical.name and native.meta == canonical.meta
    if expected_id is not None:
        assert native.id == expected_id
    snapshot = send(engine, GetAllNodeInfoRequest(node_name=node.name))
    assert snapshot.element_id_to_value[key].value == native.value
    assert snapshot.element_id_to_value[key].id == native.id
    raw = send(engine, GetParameterValueRequest(node_name=node.name, parameter_name='last_frame_url'))
    assert raw.value.value == canonical.value
    assert node.parameter_output_values['last_frame_url'] is canonical
    return native

def main():
    previous = Path.cwd()
    with tempfile.TemporaryDirectory(prefix='hmb-native-output-replay-sdk-') as temporary:
        base = Path(temporary)
        env = {key: str(base / leaf) for key, leaf in (('XDG_CONFIG_HOME', 'config'),
            ('XDG_DATA_HOME', 'data'), ('XDG_CACHE_HOME', 'cache'), ('XDG_STATE_HOME', 'state'),
            ('LOCALAPPDATA', 'local'), ('APPDATA', 'app'), ('GTN_ENGINE_CONFIG_DIR', 'engine-config'),
            ('GTN_ENGINE_DATA_DIR', 'engine-data'), ('GTN_ENGINE_STATE_DIR', 'engine-state'),
            ('GTN_CONFIG_WORKSPACE_DIRECTORY', 'workspace'))}
        for directory in env.values(): Path(directory).mkdir(parents=True, exist_ok=True)
        with mock.patch.dict(os.environ, env), ExitStack() as guard:
            os.chdir(base)
            try:
                import HMBSeedanceGeneration as target
                import _hmb_shot_routing as routing
                for name in ('schedule_post_registration_reconcile', 'schedule_post_hydration_reconcile'):
                    guard.enter_context(mock.patch.object(routing, name, lambda *a, **k: False))
                guard.enter_context(mock.patch.object(target.HMBSeedanceGeneration, '_restore_generation_recovery_preview', deny))
                guard.enter_context(mock.patch.object(target.HMBSeedanceGeneration, '_process_generation', deny))
                guard.enter_context(mock.patch.object(target._HMBAIBrokerBridge, '_request_json', deny))
                guard.enter_context(mock.patch.object(socket, 'create_connection', deny))
                native_connect = socket.socket.connect
                def guarded_connect(sock, address):
                    caller = sys._getframe(1)
                    if caller.f_code.co_name == '_fallback_socketpair' and Path(caller.f_code.co_filename).name == 'socket.py':
                        assert address[0] in {'127.0.0.1', '::1'}
                        return native_connect(sock, address)
                    return deny(sock, address)
                logging.disable(logging.CRITICAL)
                from griptape_nodes.retained_mode.engine import engine_scope
                with asyncio.Runner() as runner:
                    runner.get_loop()
                    with mock.patch.object(socket.socket, 'connect', guarded_connect), mock.patch.object(socket.socket, 'connect_ex', deny):
                        with engine_scope() as engine:
                            runner.run(run_in_fixture_workflow(engine, "SyntheticNativePreviewHydration", exercise, base))
            finally:
                logging.shutdown()
                os.chdir(previous)

if __name__ == '__main__': main()
