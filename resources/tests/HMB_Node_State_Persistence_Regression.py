from __future__ import annotations

import atexit
import copy
import importlib.util
import json
from pathlib import Path
import sys
import threading
import time
import types


ROOT = Path(__file__).resolve().parents[2]


def load(name: str):
    path = ROOT / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


picker = load("HMBVideoPickerLibrary")
prompt = load("HMBPromptLibrary")

# The bundled BaseNode emits construction lifecycle events through the global
# retained engine. These are intentionally unregistered serialization fixtures,
# so replace only that out-of-scope event sink instead of loading the user's
# config, MCP services, and active Flow.
try:
    from griptape_nodes.retained_mode.griptape_nodes import (  # type: ignore
        GriptapeNodes as _RuntimeGriptapeNodes,
    )
except Exception:
    _RuntimeGriptapeNodes = None


class _SilentConstructionEventManager:
    class _StoppedEventLoop:
        @staticmethod
        def is_running():
            return False

        @staticmethod
        def is_closed():
            return False

        @staticmethod
        def call_soon_threadsafe(_callback, *_args):
            return None

        @staticmethod
        def call_later(_delay, _callback, *_args):
            return None

    event_loop = _StoppedEventLoop()

    @staticmethod
    def put_event(_event):
        return None


if _RuntimeGriptapeNodes is not None:
    _original_event_manager_descriptor = _RuntimeGriptapeNodes.__dict__.get(
        "EventManager"
    )
    _RuntimeGriptapeNodes.EventManager = staticmethod(
        lambda: _SilentConstructionEventManager()
    )
    if _original_event_manager_descriptor is not None:
        atexit.register(
            setattr,
            _RuntimeGriptapeNodes,
            "EventManager",
            _original_event_manager_descriptor,
        )

# This regression validates serialization, not filesystem availability. Treat
# its synthetic Windows references as readable so runtime media preflight does
# not replace the state-persistence assertion with a missing-file failure.
picker._resolve_readable_video_reference = (
    lambda reference, **_kwargs: Path(str(reference))
)
# `_write_state` stages the complete serialized snapshot before asking the
# retained NodeManager to broadcast it. Model that successful publication for
# the whole isolated fixture so delayed command callbacks cannot fail merely
# because these nodes intentionally have no Flow registration.
picker._request_parameter_value = lambda *_args, **_kwargs: True


# Simulate Griptape's load order: construct a fresh node, then assign the
# serialized property value from the saved workflow.
picker_node = picker.HMBVideoPickerLibrary(name="picker_state_restore")
assert picker_node.width == 1600
assert picker_node.height == picker.PICKER_COMPACT_NATIVE_HEIGHT == 360
assert picker_node.metadata["size"] == {"width": 1600, "height": 360}
assert picker_node.metadata[picker.PICKER_EXPANDED_SIZE_METADATA_KEY] == {
    "width": 1600,
    "height": 1200,
}
assert picker_node.metadata["hmb_picker_native_size_version"] == 7

# v7 starts compact and retains a serialized manual resize only for the
# explicit expanded transition.
saved_picker_metadata = {
    # A retained expanded resize must be at or above the fixed 1400x1200
    # authoring floor. Values below it are legacy/corrupt geometry rather than
    # a valid manual expansion.
    "size": {"width": 1680, "height": 1320},
    "hmb_picker_native_size_version": 2,
}
resized_picker_node = picker.HMBVideoPickerLibrary(
    name="picker_manual_size_restore",
    metadata=copy.deepcopy(saved_picker_metadata),
)
assert resized_picker_node.metadata["size"] == {"width": 1600, "height": 360}
assert (
    resized_picker_node.metadata[picker.PICKER_EXPANDED_SIZE_METADATA_KEY]
    == saved_picker_metadata["size"]
)
assert resized_picker_node.metadata["hmb_picker_native_size_version"] == 7
saved_picker_state = copy.deepcopy(picker_node._picker_state())
assert saved_picker_state["expanded_node_size"] == {
    "width": 1600,
    "height": 1200,
}
saved_picker_state.update({
    "runtime_instance_id": "saved-workflow-runtime",
    "state_writer": "python",
    "writer_runtime_instance_id": "saved-workflow-runtime",
    "state_revision": 41,
    "active_slot_count": 3,
    "selected_video_slot": 2,
    "selected_video_uid": "persist-video-2",
    "preview_video_uid": "persist-video-2",
    "workspace_view": "playblast",
    "lower_panel_ratio": 0.51,
    "main_split_ratio": 0.73,
    "right_split_ratio": 0.36,
    "node_width": 2175,
    "node_height": 1440,
    "outliner_panel_height": 690,
    "viewport_panel_height": 820,
    "right_section_heights": {"settings": 230, "color": 510, "log": 270},
    "ui_theme": "T",
    "outliner_search": "hero",
    "outliner_nodes": [
        {"name": "Hero_GRP", "full_path": "|SET|Hero_GRP", "maya_uuid": "hero-group"},
        {"name": "BackgroundA", "full_path": "|SET|BackgroundA", "maya_uuid": "background-a"},
        {"name": "BackgroundB", "full_path": "|SET|BackgroundB", "maya_uuid": "background-b"},
        {"name": "Hidden_GRP", "full_path": "|SET|Hidden_GRP", "maya_uuid": "hidden-group"},
    ],
    "selected_outliner_path": "|SET|Hero_GRP",
    "selected_outliner_name": "Hero_GRP",
    "selected_outliner_uuid": "hero-group",
    "selected_outliner_paths": ["|SET|Hero_GRP"],
    "outliner_selection_anchor": "|SET|Hero_GRP",
    "outliner_selection_scope": "|" + saved_picker_state["active_picker_shot_uuid"],
    "selected_color": "Red",
    "videos": [
        {
            "video_uid": "persist-video-1",
            "source_uid": "persist-video-1",
            "catalog_order": 1,
            "selected": True,
            "selection_order": 1,
            "video_slot": 1,
            "video_path": "C:/project/inputs/videos/shot_playblast_1.mp4",
            "camera": "|shotCam",
            "markers": [],
        },
        {
            "video_uid": "persist-video-2",
            "source_uid": "persist-video-2",
            "catalog_order": 2,
            "selected": True,
            "selection_order": 2,
            "video_slot": 2,
            "video_path": "C:/project/inputs/videos/shot_playblast_2.mp4",
            "camera": "|shotCam",
            "markers": [],
        },
        {
            "video_uid": "persist-video-3",
            "source_uid": "persist-video-3",
            "catalog_order": 3,
            "selected": True,
            "selection_order": 3,
            "video_slot": 3,
            "video_path": "C:/project/inputs/videos/shot_playblast_3.mp4",
            "camera": "|shotCam",
            "markers": [],
        },
    ],
    "slot_assignments": [
        # Mask/color authoring is the unified primary row, independent of the
        # selected preview video or the three ordered video catalog entries.
        {"video_slot": picker.PRIMARY_COLOR_VIDEO_SLOT, "bindings": [
            {
                "group_name": "BackgroundA",
                "full_dag_path": "|SET|BackgroundA",
                "maya_uuid": "background-a",
                "color": "Sky Blue",
                "enabled": True,
                "video_slot": picker.PRIMARY_COLOR_VIDEO_SLOT,
                "picker_order": 1,
            },
            {
                "group_name": "BackgroundB",
                "full_dag_path": "|SET|BackgroundB",
                "maya_uuid": "background-b",
                "color": "Sky Blue",
                "enabled": True,
                "video_slot": picker.PRIMARY_COLOR_VIDEO_SLOT,
                "picker_order": 2,
            },
        ]},
    ],
    "slot_visibility": [
        {"video_slot": picker.PRIMARY_COLOR_VIDEO_SLOT, "hidden_paths": ["|SET|Hidden_GRP"]},
    ],
})

# Selection restoration is scoped to actual scene rows. A persisted scalar
# path without a corresponding Outliner row is an orphan, not a valid saved
# selection. Cover its removal without weakening the valid restoration below.
orphan_node = picker.HMBVideoPickerLibrary(name="picker_orphan_selection_restore")
orphan_state = copy.deepcopy(saved_picker_state)
orphan_state["outliner_nodes"] = []
orphan_parameter = picker._get_parameter_obj(orphan_node, picker.WIDGET_STATE_PARAMETER)
orphan_node.set_parameter_value(
    picker.WIDGET_STATE_PARAMETER,
    orphan_node.before_value_set(orphan_parameter, orphan_state),
    initial_setup=True,
    skip_before_value_set=True,
)
restored_orphan = orphan_node._picker_state()
assert restored_orphan["selected_outliner_path"] == ""
assert restored_orphan["selected_outliner_name"] == ""
assert restored_orphan["selected_outliner_uuid"] == ""
assert restored_orphan["selected_outliner_paths"] == []
assert restored_orphan["outliner_selection_anchor"] == ""
expected_orphan_videos = picker._parse_state(saved_picker_state)["videos"]
for video in expected_orphan_videos:
    # Restoration derives a usable local preview URL without losing/changing
    # the durable catalog. The input fixture intentionally stores paths only.
    video["video_url"] = video["video_url"] or Path(video["video_path"]).as_uri()
assert restored_orphan["videos"] == expected_orphan_videos

# Pre-multi-selection workflows only stored the scalar selection. That valid
# legacy selection must hydrate when its scene row is still present.
legacy_selection = copy.deepcopy(saved_picker_state)
for key in ("selected_outliner_paths", "outliner_selection_scope", "outliner_selection_anchor"):
    legacy_selection.pop(key, None)
legacy_selection = picker._parse_state(legacy_selection)
assert legacy_selection["selected_outliner_path"] == "|SET|Hero_GRP"
assert legacy_selection["selected_outliner_paths"] == ["|SET|Hero_GRP"]
assert picker._parse_state(legacy_selection)["selected_outliner_paths"] == ["|SET|Hero_GRP"]

picker_parameter = picker._get_parameter_obj(picker_node, picker.WIDGET_STATE_PARAMETER)
hydrated_picker_state = picker_node.before_value_set(picker_parameter, saved_picker_state)
picker_node.set_parameter_value(
    picker.WIDGET_STATE_PARAMETER,
    hydrated_picker_state,
    initial_setup=True,
    skip_before_value_set=True,
)

restored_picker_state = picker_node._picker_state()
for key in (
    "active_slot_count",
    "selected_video_slot",
    "workspace_view",
    "lower_panel_ratio",
    "main_split_ratio",
    "right_split_ratio",
    "node_width",
    "node_height",
    "outliner_panel_height",
    "viewport_panel_height",
    "right_section_heights",
    "ui_theme",
    "outliner_search",
    "selected_outliner_path",
    "selected_outliner_name",
    "selected_outliner_uuid",
    "selected_outliner_paths",
    "outliner_selection_anchor",
    "outliner_selection_scope",
    "selected_color",
):
    assert restored_picker_state[key] == saved_picker_state[key], key
assert restored_picker_state["videos"][1]["video_path"].endswith("shot_playblast_2.mp4")
assert [
    item["selection_order"] for item in restored_picker_state["videos"]
] == [1, 2, 3]
assert restored_picker_state["preview_video_uid"] == "persist-video-2"
assert [row["video_slot"] for row in restored_picker_state["slot_visibility"]] == [picker.PRIMARY_COLOR_VIDEO_SLOT]
assert restored_picker_state["slot_visibility"][0]["hidden_paths"] == ["|SET|Hidden_GRP"]
assert [row["video_slot"] for row in restored_picker_state["slot_assignments"]] == [picker.PRIMARY_COLOR_VIDEO_SLOT]
restored_background_bindings = restored_picker_state["slot_assignments"][0]["bindings"]
assert [item["color"] for item in restored_background_bindings] == ["Sky Blue", "Sky Blue"]
assert [item["full_dag_path"] for item in restored_background_bindings] == [
    "|SET|BackgroundA", "|SET|BackgroundB",
]
assert picker.parameter_exists(picker_node, picker.VIDEO_OUTPUT_PARAMETER)
assert not any(
    picker.parameter_exists(picker_node, f"VIDEO{slot}_OUT")
    for slot in range(1, picker.MAX_VIDEO_SLOTS + 1)
)
assert picker.parameter_exists(picker_node, picker.WIDGET_COMMAND_PARAMETER)
command_parameter = picker._get_parameter_obj(picker_node, picker.WIDGET_COMMAND_PARAMETER)
boot_command = picker._parse_picker_command(picker_node.get_parameter_value(picker.WIDGET_COMMAND_PARAMETER))
assert boot_command["runtime_instance_id"] == picker_node._hmb_runtime_instance_id
assert boot_command["action"] == ""

# A command retained in a serialized workflow must not replay in a new runtime.
stale_command = picker._default_picker_command("saved-workflow-runtime")
stale_command.update({
    "action": "set_language",
    "action_id": "stale-restored-command",
    "issued_at_ms": int(time.time() * 1000),
    "payload": {"language": "ko"},
})
final_stale_command = picker_node.before_value_set(command_parameter, stale_command)
picker_node.set_parameter_value(picker.WIDGET_COMMAND_PARAMETER, final_stale_command)
picker_node.after_value_set(command_parameter, final_stale_command)
time.sleep(0.05)
assert picker_node._picker_state()["backend_ack_action_id"] != "stale-restored-command"
assert picker_node._picker_state()["runtime_instance_id"] == picker_node._hmb_runtime_instance_id


# Node Run is output synchronization only. It must not invoke Maya/playblast and
# must not alter the remembered dashboard shape.
def forbidden_playblast(*_args, **_kwargs):
    raise AssertionError("process() attempted to generate a playblast")


picker_node._maya_mode = forbidden_playblast
before_run = copy.deepcopy(picker_node._picker_state())
run_result = picker_node.process()
after_run = picker_node._picker_state()
assert run_result is None
run_payload = json.loads(picker_node.parameter_output_values["PICKER_OUT"])
assert run_payload["active_slot_count"] == 3
assert after_run["selected_video_slot"] == 2
assert len(run_payload["videos"]) == 3
assert after_run["workspace_view"] == before_run["workspace_view"]
assert after_run["node_width"] == before_run["node_width"]
assert after_run["node_height"] == before_run["node_height"]
assert after_run["videos"] == before_run["videos"]


# Prompt state (rows, text, and manually resized UI groups/textareas) survives
# the same construct-then-assign workflow load sequence.
prompt_node = prompt.HMBPromptLibrary(name="prompt_state_restore")
saved_prompt_state = prompt._default_widget_state()
saved_prompt_state["images"][0].update({
    "present": True,
    "label": "Hero",
    "source_type": "Character Appearance",
    "owner": "Hero",
})
saved_prompt_state["videos"][0].update({
    "present": True,
    "label": "shot_playblast_1",
    "source_type": "Primary Shot / Unified Control",
})
saved_prompt_state["text"]["SCENE_CONTEXT"] = "Night exterior continuity."
saved_prompt_state["ui"] = {
    "group_heights": {
        "imageSources": 710,
        "imageText": 260,
        "videoSources": 530,
        "videoText": 220,
    },
    "textarea_heights": {"video:1:keep_out": 188},
    "resize_mode": prompt.UI_RESIZE_MODE,
    "language": "ko",
}
saved_prompt_state = prompt._normalize_state(saved_prompt_state)
saved_prompt_text = json.dumps(saved_prompt_state, ensure_ascii=False, separators=(",", ":"))
prompt_parameter = prompt._get_parameter_obj(prompt_node, prompt.WIDGET_PARAMETER_NAME)

# Model the retained-mode event loop and prove after_value_set only schedules
# work; it must not call set_parameter_value again inside the same transaction.
module_names = [
    "griptape_nodes",
    "griptape_nodes.retained_mode",
    "griptape_nodes.retained_mode.griptape_nodes",
]
saved_modules = {name: sys.modules.get(name) for name in module_names}
scheduled_callbacks = []

class _FakeEventLoop:
    @staticmethod
    def is_running():
        return True

    @staticmethod
    def call_soon_threadsafe(callback, *args):
        scheduled_callbacks.append(lambda: callback(*args))

    @staticmethod
    def call_later(_delay, callback, *args):
        scheduled_callbacks.append(lambda: callback(*args))

class _FakeEventManager:
    event_loop = _FakeEventLoop()

    @staticmethod
    def put_event(_event):
        return None

class _FakeGriptapeNodes:
    @staticmethod
    def EventManager():
        return _FakeEventManager()

for package_name in module_names[:2]:
    package = types.ModuleType(package_name)
    package.__path__ = []
    sys.modules[package_name] = package
engine_module = types.ModuleType(module_names[2])
engine_module.GriptapeNodes = _FakeGriptapeNodes
sys.modules[module_names[2]] = engine_module

raw_prompt_set = prompt_node.set_parameter_value
raw_prompt_get = prompt_node.get_parameter_value
nested_prompt_writes = []
prompt_widget_writes = []
prompt_widget_value = [saved_prompt_text]
in_after_value_set = False

def guarded_prompt_set(name, value):
    if in_after_value_set:
        nested_prompt_writes.append(name)
    if name == prompt.WIDGET_PARAMETER_NAME:
        prompt_widget_writes.append(value)
        prompt_widget_value[0] = value
        return None
    return raw_prompt_set(name, value)

def guarded_prompt_get(name):
    if name == prompt.WIDGET_PARAMETER_NAME:
        return prompt_widget_value[0]
    return raw_prompt_get(name)

prompt_node.set_parameter_value = guarded_prompt_set
prompt_node.get_parameter_value = guarded_prompt_get
# This block verifies only Prompt's deferred same-value UI write. Shot routing
# has its own registered-flow regressions; the isolated Prompt has no
# NodeManager identity and must not add a second scheduler callback here.
prompt_node._schedule_post_hydration_shot_reconcile = lambda: False
try:
    # Model the host's already-committed property value without emitting a
    # second retained-mode lifecycle event from this unregistered test node.
    in_after_value_set = True
    prompt_node.after_value_set(prompt_parameter, saved_prompt_text)
    in_after_value_set = False
    assert nested_prompt_writes == []
    assert scheduled_callbacks
    callback_count = 0
    while scheduled_callbacks:
        scheduled_callbacks.pop(0)()
        callback_count += 1
        assert callback_count <= 4, "deferred Prompt callbacks did not settle"
    assert len(prompt_widget_writes) == 0, (
        "An already-canonical widget edit must not be written back a second time; "
        "that duplicate host echo remounts the Prompt dashboard."
    )
finally:
    in_after_value_set = False
    for module_name, original_module in saved_modules.items():
        if original_module is None:
            sys.modules.pop(module_name, None)
        else:
            sys.modules[module_name] = original_module

restored_prompt_state = prompt_node._current_state()
assert restored_prompt_state["images"][0]["label"] == "Hero"
assert restored_prompt_state["videos"][0]["label"] == "shot_playblast_1"
assert restored_prompt_state["text"]["SCENE_CONTEXT"] == "Night exterior continuity."
assert restored_prompt_state["ui"]["group_heights"]["imageSources"] == 710
assert restored_prompt_state["ui"]["textarea_heights"]["video:1:keep_out"] == 188
assert restored_prompt_state["ui"]["language"] == "ko"
# This serialization fixture has no registered ImageAsset. Its restored
# authoring data remains compilable, but cannot publish a stale shot to Agent.
assert not prompt_node._hmb_has_verified_execution_shot(restored_prompt_state)
assert prompt_node.parameter_output_values["PROMPT_OUT"] == ""
restored_draft = prompt._build_prompt_package(restored_prompt_state)
assert restored_draft == prompt._build_prompt_package(saved_prompt_state)
assert "@image1 = Hero" in restored_draft
restored_machine = prompt._build_data_only_prompt_package(restored_prompt_state)
assert restored_machine == prompt._build_data_only_prompt_package(saved_prompt_state)
assert "Night exterior continuity." in restored_machine

prompt_before_run = copy.deepcopy(restored_prompt_state)
prompt_node.process()
prompt_after_run = prompt_node._current_state()
assert prompt_after_run["images"] == prompt_before_run["images"]
assert prompt_after_run["videos"] == prompt_before_run["videos"]
assert prompt_after_run["text"] == prompt_before_run["text"]
assert prompt_after_run["ui"] == prompt_before_run["ui"]
assert prompt_node.parameter_output_values["PROMPT_OUT"] == ""


# Griptape Reset Node replaces the node with a newly constructed instance.
# Fresh instances alone return to each library's minimum/default state.
reset_picker = picker.HMBVideoPickerLibrary(name="picker_reset_default")
reset_picker_state = reset_picker._picker_state()
assert reset_picker_state["active_slot_count"] == 1
assert reset_picker_state["selected_video_slot"] == 1
assert reset_picker_state["videos"] == []
assert reset_picker_state["workspace_view"] == "outliner"
assert reset_picker_state["node_width"] == 0
assert reset_picker_state["node_height"] == 0
assert reset_picker_state["expanded_node_size"] == {
    "width": 1600,
    "height": 1200,
}
assert reset_picker_state["outliner_panel_height"] == 0
assert reset_picker_state["viewport_panel_height"] == 0
assert reset_picker_state["right_section_heights"] == {"settings": 217, "color": 628, "log": 208}
assert reset_picker_state["ui_layout_version"] == 6
assert reset_picker_state["ui_theme"] == "P"

legacy_picker_state = picker._default_widget_state()
legacy_picker_state.pop("ui_layout_version", None)
legacy_picker_state["viewport_panel_height"] = 900
legacy_picker_state["right_section_heights"] = {"settings": 190, "color": 412, "log": 208}
migrated_picker_state = picker._parse_state(legacy_picker_state)
assert migrated_picker_state["ui_layout_version"] == 6
assert migrated_picker_state["viewport_panel_height"] == 684
assert migrated_picker_state["right_section_heights"]["color"] == 628

reset_prompt = prompt.HMBPromptLibrary(name="prompt_reset_default")
reset_prompt_state = reset_prompt._current_state()
assert not any(item.get("label") for item in reset_prompt_state["images"])
assert not any(item.get("label") for item in reset_prompt_state["videos"])
assert not any(str(value or "").strip() for value in reset_prompt_state["text"].values())
assert reset_prompt_state["ui"]["group_heights"] == {}
assert reset_prompt_state["ui"]["textarea_heights"] == {}

# The idempotent local-echo guard must not suppress an authoritative external
# Picker payload. A changed PICKER_IN value still rewrites the dashboard once.
external_prompt = prompt.HMBPromptLibrary(name="prompt_external_picker_update")
external_prompt_parameter_writes = []
external_prompt_raw_set = external_prompt.set_parameter_value

def track_external_prompt_set(name, value):
    if name == prompt.WIDGET_PARAMETER_NAME:
        external_prompt_parameter_writes.append(value)
    return external_prompt_raw_set(name, value)

external_prompt.set_parameter_value = track_external_prompt_set
external_prompt._hmb_picker_connected = True
external_picker_value = json.dumps(
    {
        "mode": "maya",
        "run_id": "external-picker-regression",
        "active_slot_count": 1,
        "videos": [
            {
                "video_slot": 1,
                "video_path": "P:/show/shot/external_picker_regression.mp4",
                "camera": "|shotCam",
            }
        ],
    },
    ensure_ascii=False,
    separators=(",", ":"),
)
# BaseNode stores are host-owned and an unregistered bundled node may reject
# the synthetic input write. Keep this unit oracle's source read deterministic
# without weakening the product's exact NodeManager identity requirement.
external_prompt_raw_get = external_prompt.get_parameter_value
external_prompt.get_parameter_value = lambda name: (
    external_picker_value
    if name == prompt.PICKER_INPUT_PARAMETER_NAME
    else external_prompt_raw_get(name)
)
# The isolated node has no retained graph callback to close the hidden Shot
# route hydration window. This case tests the public PICKER_IN application
# itself, so model that completed host lifecycle explicitly.
external_prompt._hmb_picker_route_hydration_pending = False
external_state = external_prompt._write_dashboard_state()
assert len(external_prompt_parameter_writes) == 1
assert external_state["picker"]["run_id"] == "external-picker-regression"
assert external_state["videos"][0]["label"] == "external_picker_regression"

# Legacy/custom runtimes may restore a canonical dict even though the widget
# transport is string-typed. A permissive runtime must publish one string
# migration; a strict host may coerce the dict to a string immediately, in which
# case the idempotent writer correctly emits no duplicate update.
dict_prompt = prompt.HMBPromptLibrary(name="prompt_dict_transport_migration")
dict_prompt_state = prompt._normalize_state(dict_prompt._current_state())
dict_prompt.set_parameter_value(prompt.WIDGET_PARAMETER_NAME, dict_prompt_state)
dict_prompt_raw_set = dict_prompt.set_parameter_value
dict_prompt_writes = []

def track_dict_prompt_set(name, value):
    if name == prompt.WIDGET_PARAMETER_NAME:
        dict_prompt_writes.append(value)
    return dict_prompt_raw_set(name, value)

dict_prompt.set_parameter_value = track_dict_prompt_set
dict_prompt._write_dashboard_state()
assert len(dict_prompt_writes) <= 1
if dict_prompt_writes:
    assert isinstance(dict_prompt_writes[0], str)
else:
    assert isinstance(
        prompt._get_parameter_raw(dict_prompt, prompt.WIDGET_PARAMETER_NAME),
        str,
    )

print("HMB Picker/Prompt run and persistent UI-state regression: PASS")
