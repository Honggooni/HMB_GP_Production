"""Offline SDK checks for a new, restored and manually resized video Generator."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack
from copy import deepcopy
import json
import logging
import os
from pathlib import Path
import socket
import sys
import tempfile
from unittest.mock import patch


ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve()
STANDARD = Path(os.environ.get("HMB_GRIPTAPE_STANDARD_LIBRARY_PATH",
    Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard"))
sys.path[:0] = [str(ROOT), str(STANDARD)]
START = {"width": 980, "height": 1536}


async def exercise(engine):
    import HMBSeedanceGeneration as video
    from HMB_Seedance_Execution_Mode_Host_Regression import register, send
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import (
        CreateNodeRequest, SerializeNodeToCommandsRequest, SetNodeMetadataRequest,
    )

    assert Path(video.__file__).resolve().parent == ROOT
    manifest = json.loads((ROOT / "griptape-nodes-library.json").read_text("utf-8-sig"))
    metadata = next(row["metadata"] for row in manifest["nodes"] if row["class_name"] == "HMBSeedanceGeneration")
    for options in (metadata, metadata["ui_options"]):
        for prefix in ("", "default_", "initial_"):
            assert {side: options[prefix + side] for side in START} == START
    for name in ("initial_size", "node_size"):
        assert metadata["ui_options"][name] == START

    schema = register(engine, {"HMBSeedanceGeneration": video})
    engine.event_manager.initialize_queue()
    opened = send(engine, EnsureWorkflowAndFlowRequest(flow_name="Synthetic video sizing"))
    workflow = engine.open_workflows.get(opened.workflow_id)

    def create(request):
        node = workflow.objects.get(send(engine, request).node_name)
        assert isinstance(node, video.HMBSeedanceGeneration)
        gallery = node.get_parameter_by_name(video.VIDEO_GALLERY)
        options = gallery.ui_options
        assert options["expandable"] is True and options["resizable"] is False
        assert options["height"] == options["widget_height"] == 540
        assert options["min_height"] == 216
        assert 0 <= options["height"] - 14 - (START["width"] - 24 - 22) * 9 / 16 < 1
        assert "max_height" not in options and not gallery.serializable
        return node

    def check_serialized_size(node, expected):
        result = send(engine, SerializeNodeToCommandsRequest(node_name=node.name))
        request = deepcopy(result.serialized_node_commands.create_node_command)
        assert request.initial_setup and request.metadata["size"] == expected
        request.node_name = node.name + " restored"
        request.create_error_proxy_on_failure = False
        restored = create(request)
        for key in ("size", "position", "fixture"):
            assert restored.metadata[key] == node.metadata[key]
        return restored

    with engine.bind_workflow(workflow):
        initial = {"position": {"x": -42.5, "y": 315}, "fixture": {"title": "크기 보존", "active": False}}
        def request(name, size=None):
            metadata = deepcopy(initial)
            if size is not None:
                metadata["size"] = deepcopy(size)
            return CreateNodeRequest(node_type="HMBSeedanceGeneration", node_name=name,
                specific_library_name=schema.name, metadata=metadata, initial_setup=size is not None,
                create_error_proxy_on_failure=False)

        new = create(request("New generator"))
        assert new.metadata["size"] == START
        restored_default = check_serialized_size(new, START)
        # Even a save at the exact default is now user-owned. Changes to
        # the number of bound shots may add their rows, never rebase it.
        def check_row_delta(node, expected):
            header = node.get_parameter_by_name(video.SEEDANCE_SHOT_WIDGET_PARAMETER)
            for count in (5, 5, 1, 0, 0):
                video._rows.layout(node, header, count)
                assert node.metadata["size"] == {
                    **expected, "height": expected["height"] + max(0, 42 * count - 38),
                }

        check_row_delta(restored_default, START)
        manual = create(request("Resized before binding"))
        taller = {"width": 980, "height": 1777}
        send(engine, SetNodeMetadataRequest(node_name=manual.name, metadata={"size": taller}))
        check_row_delta(manual, taller)
        previous = {"width": 750, "height": 1400}
        legacy = create(request("Saved at former default", previous))
        assert legacy.metadata["size"] == previous
        check_serialized_size(legacy, previous)
        for version, width, height in [("0.7.78", 635, 1770), ("1.0.50", 661, 1576),
                                        ("pre-route", 980, 1260), ("pre-gallery", 980, 1304)]:
            size = {"width": width, "height": height}
            old = create(request("Saved with " + version, size))
            check_serialized_size(old, size)
        custom = {"width": 1122.5, "height": 1680}
        saved = create(request("Custom generator", custom))
        assert saved.metadata["size"] == custom
        resized = {"width": 1370, "height": 2230}
        send(engine, SetNodeMetadataRequest(node_name=saved.name, metadata={"size": resized}))
        restored = check_serialized_size(saved, resized)
        await asyncio.sleep(0)
        assert restored.metadata["size"] == resized
        assert restored.metadata["position"] == initial["position"]
        assert restored.metadata["fixture"] == initial["fixture"]
        assert legacy.metadata["size"] == previous and new.metadata["size"] == START
        print("PASS SDK new 980x1536, prior 980x1304, 980x1260, 750x1400, 635x1770, 661x1576, native resize, seven serialized replays, 16:9 gallery")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory(prefix="hmb-video-size-") as temp, ExitStack() as guards:
        for key in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
                    "GTN_ENGINE_CONFIG_DIR", "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR", "GTN_CONFIG_WORKSPACE_DIRECTORY"):
            folder = Path(temp) / key
            folder.mkdir()
            os.environ[key] = str(folder)
        from griptape_nodes.retained_mode.engine import engine_scope
        loop = asyncio.new_event_loop()
        for obj, method in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection")):
            guards.enter_context(patch.object(obj, method, side_effect=AssertionError("Network prohibited")))
        try:
            with engine_scope() as engine:
                loop.run_until_complete(exercise(engine))
        finally:
            loop.close()
            logging.shutdown()
