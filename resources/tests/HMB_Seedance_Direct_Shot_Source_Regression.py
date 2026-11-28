from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import sys
import threading
import time
import types
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest import mock


def _install_clean_ci_griptape_stubs() -> None:
    """Provide only the import surface this host-independent regression needs."""

    def surface_missing(name: str) -> bool:
        try:
            return importlib.util.find_spec(name) is None
        except (AttributeError, ImportError, ModuleNotFoundError, ValueError):
            return True

    griptape_missing = surface_missing("griptape.artifacts.video_url_artifact")
    griptape_nodes_missing = any(
        surface_missing(name)
        for name in (
            "griptape_nodes.files.project_file",
            "griptape_nodes.exe_types.param_components.project_file_parameter",
            "griptape_nodes.retained_mode.griptape_nodes",
        )
    )
    if not griptape_missing and not griptape_nodes_missing:
        return

    def package(name: str) -> types.ModuleType:
        existing = sys.modules.get(name)
        if existing is not None:
            return existing
        module = types.ModuleType(name)
        module.__path__ = []  # type: ignore[attr-defined]
        sys.modules[name] = module
        if "." in name:
            parent_name, child_name = name.rsplit(".", 1)
            setattr(package(parent_name), child_name, module)
        return module

    def module(name: str, **attributes: Any) -> types.ModuleType:
        parent_name, child_name = name.rsplit(".", 1)
        parent = package(parent_name)
        installed = types.ModuleType(name)
        installed.__dict__.update(attributes)
        sys.modules[name] = installed
        setattr(parent, child_name, installed)
        return installed

    class StubValue:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.args = args
            self.__dict__.update(kwargs)

        def __enter__(self) -> "StubValue":
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

    class StubParameterMode:
        INPUT = "INPUT"
        OUTPUT = "OUTPUT"
        PROPERTY = "PROPERTY"

    class StubDataNode:
        pass

    class StubSuccessFailureNode(StubDataNode):
        pass

    class StubFileLoadError(Exception):
        pass

    class StubExistingFilePolicy:
        CREATE_NEW = object()
        FAIL = object()
        OVERWRITE = object()

    class StubProjectFileDestination(StubValue):
        @classmethod
        def from_situation(
            cls,
            filename: str,
            situation: str,
            **extra_vars: str | int,
        ) -> "StubProjectFileDestination":
            return cls(
                filename,
                filename=filename,
                situation=situation,
                extra_vars=dict(extra_vars),
            )

        def resolve(self) -> str:
            return str(getattr(self, "filename", ""))

    class StubGriptapeNodes:
        pass

    if griptape_missing:
        artifacts = package("griptape.artifacts")
        artifacts.ImageUrlArtifact = StubValue
        artifacts.VideoUrlArtifact = StubValue
        module(
            "griptape.artifacts.video_url_artifact",
            VideoUrlArtifact=StubValue,
        )

    if not griptape_nodes_missing:
        return

    module(
        "griptape_nodes.drivers.storage.griptape_cloud_storage_driver",
        GriptapeCloudStorageDriver=StubValue,
    )
    module(
        "griptape_nodes.exe_types.core_types",
        Parameter=StubValue,
        ParameterGroup=StubValue,
        ParameterList=StubValue,
        ParameterMode=StubParameterMode,
    )
    module(
        "griptape_nodes.exe_types.node_types",
        DataNode=StubDataNode,
        SuccessFailureNode=StubSuccessFailureNode,
    )
    module(
        "griptape_nodes.exe_types.param_components.project_file_parameter",
        ProjectFileParameter=StubValue,
    )
    for parameter_module, parameter_name in (
        ("parameter_bool", "ParameterBool"),
        ("parameter_button", "ParameterButton"),
        ("parameter_dict", "ParameterDict"),
        ("parameter_image", "ParameterImage"),
        ("parameter_int", "ParameterInt"),
        ("parameter_string", "ParameterString"),
        ("parameter_video", "ParameterVideo"),
    ):
        module(
            f"griptape_nodes.exe_types.param_types.{parameter_module}",
            **{parameter_name: StubValue},
        )
    module(
        "griptape_nodes.files.file",
        File=StubValue,
        FileLoadError=StubFileLoadError,
    )
    module(
        "griptape_nodes.files.project_file",
        ProjectFileDestination=StubProjectFileDestination,
    )
    module(
        "griptape_nodes.retained_mode.events.os_events",
        ExistingFilePolicy=StubExistingFilePolicy,
    )
    module(
        "griptape_nodes.retained_mode.events.project_events",
        MacroPath=StubValue,
    )
    module(
        "griptape_nodes.retained_mode.file_metadata.sidecar_metadata",
        write_sidecar=lambda *_args, **_kwargs: None,
    )
    module(
        "griptape_nodes.retained_mode.griptape_nodes",
        GriptapeNodes=StubGriptapeNodes,
    )
    module("griptape_nodes.traits.options", Options=StubValue)


_install_clean_ci_griptape_stubs()

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import HMBSeedanceGeneration as target
import HMBVideoPickerLibrary as picker_target
import HMBFinishLookLibrary as finish_target


CHANNEL = "11111111-1111-4111-8111-111111111111"
SHOT = "22222222-2222-4222-8222-222222222222"
TASK_TEXT_ONLY = "Text Only"
TASK_FIRST_LAST_FRAME = "First/Last Frame"
TASK_REFERENCE_TO_VIDEO = "Reference to Video"
TASK_VIDEO_EDITING = "Video Editing"
TASK_VIDEO_EXTENSION = "Video Extension"
TASK_STORAGE_CHOICES = (
    TASK_TEXT_ONLY,
    TASK_FIRST_LAST_FRAME,
    TASK_REFERENCE_TO_VIDEO,
    TASK_VIDEO_EDITING,
    TASK_VIDEO_EXTENSION,
)


def canonical(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def snapshot(
    *,
    kind: str,
    selected: list[str],
    media: dict[str, str],
) -> dict[str, Any]:
    picker = kind == "video_picker"
    shot: dict[str, Any] = {
        "shot_uuid": SHOT,
        "number": 2,
        "name": "Second Shot",
        "revision": 7,
        "selected_source_uids": list(selected),
    }
    if picker:
        shot["picker_payload"] = {"media_ready": bool(selected)}
    records_key = "ordered_videos" if picker else "ordered_assets"
    records = [
        {"source_uid": uid, "metadata": {"label": uid}}
        for uid in media
    ]
    metadata = {
        "channel_uuid": CHANNEL,
        "generation": 9 if picker else 8,
        "shots": [shot],
        records_key: records,
    }
    descriptors = [
        {
            "source_uid": uid,
            "media_value_sha256": hashlib.sha256(value.encode("utf-8")).hexdigest(),
        }
        for uid, value in media.items()
    ]
    return {
        "schema": (
            "hmb-picker-shot-routing-snapshot"
            if picker
            else "hmb-shot-routing-snapshot"
        ),
        "version": 1,
        "publisher_instance_uuid": (
            "33333333-3333-4333-8333-333333333333"
            if picker
            else "44444444-4444-4444-8444-444444444444"
        ),
        **metadata,
        "metadata_sha256": canonical(metadata),
        "media_sha256": canonical({"media_descriptors": descriptors}),
        "media_by_source_uid": dict(media),
    }


class Source:
    def __init__(self, kind: str, value: dict[str, Any]) -> None:
        self.kind = kind
        self.value = value

    def _hmb_project_identity(self) -> dict[str, str]:
        return {"project_id": "superwings12", "project_name": "슈퍼윙즈12"}

    def _hmb_shot_channel_subscription(self) -> dict[str, Any]:
        return {
            "participant_kind": self.kind,
            "enabled": True,
            "channel_uuid": CHANNEL,
            "shot_uuid": SHOT,
            "shot_number": 2,
            "shot_name": "Second Shot",
        }

    def _hmb_shot_routing_snapshot(self, expected_channel_uuid: str = "") -> dict[str, Any]:
        assert expected_channel_uuid in {"", CHANNEL}
        return deepcopy(self.value)


class FinishSource:
    def __init__(self, value: dict[str, Any]) -> None:
        self.kind = "finish_look"
        self.value = value

    def _hmb_shot_channel_subscription(self) -> dict[str, Any]:
        return {
            "participant_kind": self.kind,
            "enabled": True,
            "channel_uuid": CHANNEL,
            "shot_uuid": SHOT,
            "shot_number": 2,
            "shot_name": "Second Shot",
        }

    def _hmb_finish_look_shot_snapshot(
        self,
        expected_output: Any = None,
    ) -> dict[str, Any]:
        if expected_output is not None:
            assert expected_output == self.value
        return deepcopy(self.value)


def finish_snapshot(
    instruction: str | None = None,
    *,
    state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if state is None:
        state = finish_target.default_finish_look_state()
        state["beauty"]["enabled"] = True
    if instruction is None:
        instruction = finish_target.compile_finish_look_prompt(state)
    return {
        "schema": target.FINISH_LOOK_SHOT_SNAPSHOT_SCHEMA,
        "version": target.FINISH_LOOK_SHOT_SNAPSHOT_VERSION,
        "channel_uuid": CHANNEL,
        "shot_uuid": SHOT,
        "shot_number": 2,
        "shot_name": "Second Shot",
        "generation": 4,
        "finish_look_sha256": hashlib.sha256(instruction.encode("utf-8")).hexdigest(),
        "state_sha256": canonical(state),
        "finish_look_out": instruction,
        "finish_look_state": deepcopy(state),
    }


def generator(
    image: Source | None,
    picker: Source | None,
    agent_source: Any | None = None,
    *,
    finish: FinishSource | None = None,
) -> target.HMBSeedanceGeneration:
    node = object.__new__(target.HMBSeedanceGeneration)
    # Isolate Shot media/Finish Look contracts from the selected-project graph;
    # the dedicated Project_Source_Routing suite validates that authority.
    node._capture_imageasset_project_selection = lambda: {
        "schema": target.PROJECT_SELECTION_SCHEMA,
        "project": {"project_id": "superwings12", "project_name": "슈퍼윙즈12"},
    }
    node._reconcile_shared_shot_routing = lambda strict=False: {  # type: ignore[method-assign]
        "ok": True,
        "code": "ready",
    }
    node._hmb_shot_channel_subscription = lambda: {  # type: ignore[method-assign]
        "enabled": True,
        "channel_uuid": CHANNEL,
        "shot_uuid": SHOT,
        "shot_number": 2,
        "shot_name": "Second Shot",
    }
    sources = {}
    if image is not None:
        sources[target.SHOT_ASSET_INPUT_PARAMETER] = image
    if picker is not None:
        sources[target.SHOT_PICKER_INPUT_PARAMETER] = picker
    if finish is not None:
        sources[target.SHOT_FINISH_LOOK_INPUT_PARAMETER] = finish

    def exact(
        target_name: str,
        source_name: str,
        *,
        required: bool = True,
    ) -> Any | None:
        expected = {
            target.SHOT_ASSET_INPUT_PARAMETER: "SHOT_ASSET_OUT",
            target.SHOT_PICKER_INPUT_PARAMETER: "SHOT_PICKER_OUT",
            target.SHOT_FINISH_LOOK_INPUT_PARAMETER: "SHOT_FINISH_LOOK_OUT",
        }
        assert source_name == expected[target_name]
        if target_name not in sources:
            if required:
                raise RuntimeError("required source missing")
            return None
        return sources[target_name]

    node._exact_incoming_source = exact  # type: ignore[method-assign]
    node._manual_agent_prompt_source = lambda: agent_source  # type: ignore[method-assign]
    node.get_parameter_value = lambda name: deepcopy(  # type: ignore[method-assign]
        sources[name].value if name in sources else None
    )
    return node


image = Source(
    "image_asset",
    snapshot(
        kind="image_asset",
        selected=["image-b", "image-a"],
        media={"image-a": "@image1", "image-b": "@image2"},
    ),
)
picker = Source(
    "video_picker",
    snapshot(
        kind="video_picker",
        selected=["video-a"],
        media={"video-a": "@video1"},
    ),
)
node = generator(image, picker)

# No Agent or Prompt node participates. Prompt text remains exactly the public
# direct/manual input, while media order comes from the two exact Shot sources.
resolved = node._resolve_exact_shot_generation_inputs(
    {
        "prompt": "manual Agent text",
        "model_id": target.SEEDANCE_2_5_MODEL_ID,
        "task": TASK_VIDEO_EDITING,
        "duration": -1,
        "first_frame": "manual-first-frame-must-not-leak",
        "last_frame": "manual-last-frame-must-not-leak",
        "reference_images": ["manual-image-must-not-leak"],
        "video_references": ["manual-video-must-not-leak"],
        "video_reference_slots": ["manual-slot-must-not-leak"],
        "reference_audio": ["manual-audio-must-not-leak"],
    }
)
assert resolved["prompt"] == "manual Agent text"
assert resolved["task"] == TASK_REFERENCE_TO_VIDEO
assert resolved["_hmb_generation_mode"] == "shot"
assert resolved["duration"] == 5
assert resolved["first_frame"] is None
assert resolved["last_frame"] is None
assert resolved["reference_images"] == ["@image2", "@image1"]
assert resolved["video_references"] == ["@video1"]
assert resolved["video_reference_slots"] == []
assert resolved["reference_audio"] == []
assert resolved["input_mode"] == target.INPUT_MODE_MULTIMODAL_REFERENCES
assert resolved["_hmb_finish_look_out"] == ""


def valid_params(*, prompt: str = "") -> dict[str, Any]:
    return {
        "resume_generation_id": "",
        "model_id": target.SEEDANCE_2_0_MODEL_ID,
        "task": TASK_TEXT_ONLY,
        "input_mode": target.INPUT_MODE_TEXT_ONLY,
        "prompt": prompt,
        "first_frame": None,
        "last_frame": None,
        "reference_images": [],
        "video_reference_slots": [],
        "video_references": [],
        "reference_audio": [],
        "resolution": "1080p",
        "ratio": "adaptive",
        "duration": 5,
        "generate_audio": True,
        "watermark": False,
        "return_last_frame": False,
        "execution_expires_after": 86400,
        "priority": 0,
        "poll_interval_seconds": 5,
        "generation_timeout_seconds": 60,
        "auto_publish_local_videos": True,
        "local_video_upload_service": target.LOCAL_VIDEO_UPLOAD_GRIPTAPE,
        "tos_region": target.DEFAULT_TOS_REGION,
        "tos_endpoint": target.DEFAULT_TOS_ENDPOINT,
        "tos_url_validity_seconds": target.DEFAULT_TOS_URL_VALIDITY_SECONDS,
    }


# Finish Look is an optional sixth same-Shot sidecar. Resolution keeps the
# Agent/user prompt opaque and carries canonical Beauty bytes separately. The
# Broker payload alone wraps them after the resolved Shot instruction and
# before one fixed final-render guard, so no Agent/LLM can rewrite the finish.
finish_value = finish_snapshot()
finish_instruction = finish_value["finish_look_out"]
finish = FinishSource(finish_value)
finish_node = generator(image, picker, finish=finish)
authored_prompt = "  Exact Agent instruction\nKeep authored Kodak 2383 film grain. 새벽의 차가운 응답.\n "
finish_resolved = finish_node._resolve_exact_shot_generation_inputs(
    valid_params(prompt=authored_prompt)
)
assert finish_resolved["prompt"] == authored_prompt
assert finish_resolved["_hmb_finish_look_out"] == finish_instruction
finish_payload_params = deepcopy(finish_resolved)
finish_payload_params["reference_images"] = [
    "https://media.example/image-2.png",
    "https://media.example/image-1.png",
]
finish_payload_params["video_references"] = [
    "https://media.example/motion.mp4",
]
finish_payload = finish_node._build_broker_payload(finish_payload_params)
assert finish_payload["hmb_generation_mode"] == "shot"
assert finish_payload["hmb_generation_task"] == TASK_REFERENCE_TO_VIDEO
submitted_prompt = finish_payload["prompt"]
assert submitted_prompt.count(finish_instruction) == 1
assert submitted_prompt.index(authored_prompt) < submitted_prompt.index(
    finish_instruction
)
assert submitted_prompt.index(finish_instruction) < submitted_prompt.index(
    "HMB FINAL RENDER RULES"
)
assert "HMB FINISH LOOK — APPLY AFTER THE RESOLVED GLOBAL LOOK (VERBATIM)" in submitted_prompt
assert submitted_prompt.startswith("HMB RESOLVED SHOT INSTRUCTION\n" + authored_prompt + "\n\n")
assert submitted_prompt.count(authored_prompt) == 1
assert "Apply Character Beauty exclusively to character-owned surfaces" in submitted_prompt
assert "never apply it to the background, environment" in submitted_prompt
for retired_filter_effect in (
    "Filter Application",
    "film-stock color and tonal response",
    "vignette",
    "Do not introduce or simulate film grain.",
):
    assert retired_filter_effect not in submitted_prompt
assert "Keep authored Kodak 2383 film grain." in submitted_prompt

# A correctly hashed old prose block must not become authority. Only verified
# canonical state is compiled, so restored/connected stale Filter text vanishes.
retired_instruction = finish_instruction + "\nApply Filter Application: Kodak 5245, vignette, film grain."
stale_finish_value = finish_snapshot(retired_instruction)
stale_resolved = generator(
    image, picker, finish=FinishSource(stale_finish_value)
)._resolve_exact_shot_generation_inputs(valid_params(prompt=authored_prompt))
assert stale_resolved["_hmb_finish_look_out"] == finish_instruction
assert stale_resolved["prompt"] == authored_prompt
assert stale_finish_value["finish_look_out"] == retired_instruction

# New default Beauty is OFF; valid historical prose cannot override that state.
disabled_finish_state = finish_target.default_finish_look_state()
assert disabled_finish_state["beauty"]["enabled"] is False
disabled_resolved = generator(
    image,
    picker,
    finish=FinishSource(finish_snapshot(retired_instruction, state=disabled_finish_state)),
)._resolve_exact_shot_generation_inputs(valid_params(prompt=authored_prompt))
assert disabled_resolved["_hmb_finish_look_out"] == ""
assert finish_node._compose_finish_look_prompt(authored_prompt, "") == authored_prompt

# Without a Finish node, both direct resolution and Broker submission preserve
# the pre-existing prompt behavior byte-for-byte.
without_finish = generator(image, picker)._resolve_exact_shot_generation_inputs(
    valid_params(prompt="No finish sidecar")
)
assert without_finish["_hmb_finish_look_out"] == ""
without_finish_payload_params = deepcopy(without_finish)
without_finish_payload_params["reference_images"] = [
    "https://media.example/image-2.png",
    "https://media.example/image-1.png",
]
without_finish_payload_params["video_references"] = [
    "https://media.example/motion.mp4",
]
assert generator(image, picker)._build_broker_payload(without_finish_payload_params)["prompt"] == (
    "No finish sidecar"
)

tampered_finish_value = finish_snapshot(finish_instruction)
tampered_finish_value["finish_look_out"] += " altered"
try:
    generator(
        image,
        picker,
        finish=FinishSource(tampered_finish_value),
    )._resolve_exact_shot_generation_inputs(valid_params(prompt="reject tamper"))
except RuntimeError as exc:
    assert "integrity" in str(exc)
else:
    raise AssertionError("A tampered Finish Look sidecar reached Seedance")

tampered_finish_state = finish_snapshot()
tampered_finish_state["finish_look_state"]["beauty"]["enabled"] = False
try:
    generator(
        image, picker, finish=FinishSource(tampered_finish_state)
    )._resolve_exact_shot_generation_inputs(valid_params(prompt="reject state tamper"))
except RuntimeError as exc:
    assert "state integrity" in str(exc)
else:
    raise AssertionError("A tampered Finish Look state reached Seedance")

# v1 has no state to verify/recompile. Demand current-node republication rather
# than accidentally executing its retired film text or guessing a text split.
legacy_finish_value = finish_snapshot(retired_instruction)
legacy_finish_value["version"] = 1
legacy_finish_value.pop("finish_look_state")
try:
    generator(
        image, picker, finish=FinishSource(legacy_finish_value)
    )._resolve_exact_shot_generation_inputs(valid_params(prompt="reject stale snapshot"))
except RuntimeError as exc:
    assert "Character Beauty refresh" in str(exc)
    assert "Retired filter instructions were not applied" in str(exc)
else:
    raise AssertionError("A retired state-less Finish Look snapshot reached Seedance")

# Even with matching hashes, v2 must contain canonical Beauty-only state.
legacy_state_in_v2 = finish_snapshot(retired_instruction)
legacy_state_in_v2["finish_look_state"]["film"] = {"enabled": True, "negative_film": "Kodak 5245"}
legacy_state_in_v2["state_sha256"] = canonical(legacy_state_in_v2["finish_look_state"])
try:
    generator(
        image, picker, finish=FinishSource(legacy_state_in_v2)
    )._resolve_exact_shot_generation_inputs(valid_params(prompt="reject noncanonical state"))
except RuntimeError as exc:
    assert "Character Beauty refresh" in str(exc)
else:
    raise AssertionError("A noncanonical Finish Look state reached Seedance")

wrong_shot_finish_value = finish_snapshot(finish_instruction)
wrong_shot_finish_value["shot_uuid"] = "another-shot"
try:
    generator(
        image,
        picker,
        finish=FinishSource(wrong_shot_finish_value),
    )._resolve_exact_shot_generation_inputs(valid_params(prompt="reject wrong Shot"))
except RuntimeError as exc:
    assert "selected Shot" in str(exc)
else:
    raise AssertionError("A cross-Shot Finish Look sidecar reached Seedance")


# One Finish manager may display a different Shot while this Generator reads
# its own immutable Beauty. The shared hidden transport is deliberately wrong
# for this target; neither that transport nor the visible row is authority.
class ManagedFinishSource(FinishSource):
    def __init__(self):
        super().__init__(finish_snapshot())
        self.value.update(shot_uuid="visible-other-shot", shot_number=5, shot_name="Visible fifth")
        self.exact_value = finish_snapshot()
        self.calls = []
        self.rows = [dict(schema="hmb-shot-channel-subscription", version=1,
            participant_kind="finish_look", enabled=True, channel_uuid=CHANNEL,
            shot_uuid=SHOT if number == 2 else f"managed-{number}", shot_number=number,
            shot_name="Second Shot" if number == 2 else f"Asset {number}") for number in range(1, 6)]

    def _hmb_shot_manager_enabled(self):
        return True

    def _hmb_finish_look_shot_subscriptions(self):
        return deepcopy(self.rows)

    def _hmb_shot_channel_subscription(self):
        return deepcopy(self.rows[4])

    def _hmb_finish_look_shot_snapshot(self, *_args, **_kwargs):
        raise AssertionError("Manager resolution used the selected-row legacy snapshot")

    def _hmb_finish_look_shot_snapshot_for(self, *, channel_uuid, shot_uuid, expected_output=None):
        assert (channel_uuid, shot_uuid) == (CHANNEL, SHOT) and expected_output is None
        self.calls.append((channel_uuid, shot_uuid))
        return deepcopy(self.exact_value)


managed_finish = ManagedFinishSource()
managed_generator = generator(image, picker, finish=managed_finish)
old_read = managed_generator.get_parameter_value
def read_without_shared_finish(name):
    assert name != target.SHOT_FINISH_LOOK_INPUT_PARAMETER, "Execution read another row's shared transport"
    return old_read(name)
managed_generator.get_parameter_value = read_without_shared_finish
visible_before = deepcopy(managed_finish.value)
managed_resolved = managed_generator._resolve_exact_shot_generation_inputs(valid_params(prompt=authored_prompt))
assert managed_resolved["prompt"] == authored_prompt
assert managed_resolved["_hmb_finish_look_out"] == finish_instruction
assert managed_finish.value == visible_before and managed_finish.calls == [(CHANNEL, SHOT)]
managed_finish.exact_value = finish_snapshot(state=disabled_finish_state)
assert managed_generator._resolve_exact_shot_generation_inputs(valid_params(prompt=authored_prompt))["_hmb_finish_look_out"] == ""
valid_manager_rows = deepcopy(managed_finish.rows)
for broken_rows in (
    valid_manager_rows + [deepcopy(valid_manager_rows[1])],
    [dict(row, shot_number=2) for row in valid_manager_rows],
    [dict(row, participant_kind="agent") for row in valid_manager_rows],
    [dict(row, channel_uuid="another-channel") for row in valid_manager_rows],
    [dict(row, shot_name="Stale renamed asset") for row in valid_manager_rows],
):
    managed_finish.rows = broken_rows
    try:
        managed_generator._resolve_exact_shot_generation_inputs(valid_params(prompt=authored_prompt))
    except RuntimeError as exc:
        assert "selected Shot" in str(exc)
    else:
        raise AssertionError("Invalid manager subscription reached Seedance")
managed_finish.rows = valid_manager_rows
for invalid_mode in (None, 1, "true"):
    managed_finish._hmb_shot_manager_enabled = lambda invalid_mode=invalid_mode: invalid_mode
    try:
        managed_generator._resolve_exact_shot_generation_inputs(valid_params(prompt=authored_prompt))
    except RuntimeError as exc:
        assert "selected Shot" in str(exc)
    else:
        raise AssertionError("Unknown manager mode was treated as a legacy source")
managed_finish._hmb_shot_manager_enabled = lambda: True
managed_finish.exact_value = finish_snapshot()
managed_finish.exact_value["finish_look_state"]["beauty"]["brightness"] = 8
try:
    managed_generator._resolve_exact_shot_generation_inputs(valid_params(prompt=authored_prompt))
except RuntimeError as exc:
    assert "integrity" in str(exc)
else:
    raise AssertionError("Manager API bypassed canonical Beauty integrity checks")


# Exercise real Finish Look hydration/publication and the real atomic API, not
# merely FinishSource's transport fixture. Only host storage/edge publication
# are local adapters; no flow registry, user state, or model is accessed.
legacy_saved_state = {
    "schema_version": 1,
    "beauty": deepcopy(finish_value["finish_look_state"]["beauty"]),
    "film": {"enabled": True, "negative_film": "Kodak 5245", "print_film": "Kodak 2383"},
}
legacy_saved_widget = finish_target.default_widget_state()
catalog_metadata = {
    "channel_uuid": CHANNEL,
    "generation": 1,
    "shots": [
        {"shot_uuid": "first-shot", "number": 1, "name": "First Shot", "revision": 1},
        {"shot_uuid": SHOT, "number": 2, "name": "Second Shot", "revision": 1},
    ],
}
legacy_saved_widget["shot_catalog"] = {
    "schema": finish_target.SHOT_ROUTING_CATALOG_SCHEMA,
    "version": 1,
    "publisher_instance_uuid": "offline-image-publisher",
    **catalog_metadata,
    "metadata_sha256": canonical(catalog_metadata),
}
legacy_saved_widget["shot"] = {
    "channel_uuid": CHANNEL, "shot_uuid": SHOT, "number": 2, "name": "Second Shot",
}
legacy_saved_widget["finish_look"] = legacy_saved_state
hydrated_finish = object.__new__(finish_target.HMBFinishLookLibrary)
hydrated_finish.name = "Offline Hydrated Finish Look"
hydrated_finish_parameters = {
    finish_target.WIDGET_PARAMETER_NAME: types.SimpleNamespace(
        name=finish_target.WIDGET_PARAMETER_NAME, default_value=deepcopy(legacy_saved_widget)
    ),
}
# The SDK exposes parameters as a read-only UI-tree view. This isolated
# hydration fixture supplies its host storage through the supported lookup
# method, while real migration/publication and snapshot validation stay intact.
hydrated_finish.get_parameter_by_name = lambda name: hydrated_finish_parameters.get(name)
hydrated_finish.parameter_output_values = {}
hydrated_finish._state_lock = threading.RLock()
hydrated_finish._last_valid_state = finish_target.default_finish_look_state()
hydrated_finish._widget_state = finish_target.default_widget_state()
hydrated_finish._remote_revision = 0
hydrated_finish._remote_connected = False
hydrated_finish._remote_status = deepcopy(finish_target.DEFAULT_REMOTE_STATUS)
hydrated_finish._seen_remote_requests = []
hydrated_finish._seen_widget_actions = []
hydrated_finish._hmb_node_deleted = False
hydrated_finish._node_deleted = False
hydrated_finish._hmb_shot_catalog_snapshot = {}
hydrated_finish._hmb_shot_catalog_syncing = False
hydrated_finish._hmb_finish_snapshot_generation = 0
hydrated_finish._hmb_finish_snapshot_fingerprint = ""
hydrated_finish._hmb_finish_snapshot_live_fingerprint = ""
hydrated_finish._hmb_finish_route_ready = False
hydrated_finish._hmb_finish_snapshot = {}
hydrated_finish._repair_ui_contract = lambda: None
hydrated_finish.get_parameter_value = lambda name: deepcopy(
    hydrated_finish_parameters[name].default_value
    if name in hydrated_finish_parameters else hydrated_finish.parameter_output_values.get(name)
)
hydrated_finish._hmb_available_finish_shot_catalog = lambda *_args: deepcopy(legacy_saved_widget["shot_catalog"])
hydration_publications = []
finish_wire = {"value": None}


def publish_hydrated_finish(name, value, *, live, stage_output=True):
    assert live is True
    hydration_publications.append((name, deepcopy(value)))
    if name == finish_target.SHOT_FINISH_LOOK_OUTPUT_PARAMETER_NAME:
        finish_wire["value"] = deepcopy(value)
    return True


hydrated_finish._publish_parameter = publish_hydrated_finish
def reconcile_hydrated_finish():
    # Model the retained router delivering the ImageAsset-managed catalog.
    hydrated_finish._hmb_shot_catalog_snapshot = deepcopy(legacy_saved_widget["shot_catalog"])
    return hydrated_finish._hmb_publish_routed_finish_snapshot(force=True)


hydrated_finish._reconcile_shared_shot_routing = reconcile_hydrated_finish
with mock.patch.object(target._shot_routing, "schedule_post_hydration_reconcile", return_value=False):
    hydrated_finish.after_deserialize()
assert hydrated_finish._hmb_finish_live_publication_owner > 0
assert isinstance(hydrated_finish._hmb_finish_live_values, dict)
assert hydrated_finish._last_valid_state == finish_value["finish_look_state"]
assert hydrated_finish._widget_state["finish_look"]["schema_version"] == 2
assert "film" not in hydrated_finish._widget_state["finish_look"]
assert legacy_saved_widget["finish_look"]["schema_version"] == 1
assert finish_wire["value"]["version"] == 2
assert finish_wire["value"]["finish_look_state"] == finish_value["finish_look_state"]
assert finish_wire["value"]["finish_look_out"] == finish_instruction
assert hydrated_finish._hmb_finish_look_shot_snapshot(finish_wire["value"]) == finish_wire["value"]

# Late native restoration of an old connected v1 value must self-republish from
# this migrated live source, never apply old film prose and never require Reset.
finish_wire["value"] = deepcopy(legacy_finish_value)
real_finish_generator = generator(image, picker, finish=hydrated_finish)
original_finish_getter = real_finish_generator.get_parameter_value
real_finish_generator.get_parameter_value = lambda name: deepcopy(finish_wire["value"]) if (
    name == target.SHOT_FINISH_LOOK_INPUT_PARAMETER
) else original_finish_getter(name)
real_finish_resolved = real_finish_generator._resolve_exact_shot_generation_inputs(
    valid_params(prompt=authored_prompt)
)
assert real_finish_resolved["_hmb_finish_look_out"] == finish_instruction
assert real_finish_resolved["prompt"] == authored_prompt
assert finish_wire["value"]["version"] == 2
assert finish_wire["value"]["finish_look_state"]["schema_version"] == 2

for changed_key, changed_value in (
    ("shot_uuid", "wrong-shot"),
    ("channel_uuid", "wrong-channel"),
    ("finish_look_out", retired_instruction + " tampered"),
):
    invalid_legacy_wire = deepcopy(legacy_finish_value)
    invalid_legacy_wire[changed_key] = changed_value
    before_publications = len(hydration_publications)
    try:
        hydrated_finish._hmb_finish_look_shot_snapshot(invalid_legacy_wire)
    except RuntimeError as exc:
        assert "hidden output" in str(exc)
    else:
        raise AssertionError("Invalid legacy Finish Look wire was accepted during hydration")
    assert len(hydration_publications) == before_publications


# Seedance 2.5 is a separate active Broker contract.  Persisted BytePlus model
# values canonicalize to the China-route Doubao ID, while the provider alias is
# never submitted directly to the Broker.  Existing retired Mini workflows keep
# their one-way migration to full 2.0; adding 2.5 must not silently retarget them.
SEEDANCE_2_5_MODEL_ID = "doubao-seedance-2-5-260628"
SEEDANCE_2_5_BYTEPLUS_ALIAS = "dreamina-seedance-2-5-260628"
assert target.MODEL_NAME_SEEDANCE_2_5 == "Seedance 2.5"
assert target.SEEDANCE_2_5_MODEL_ID == SEEDANCE_2_5_MODEL_ID
assert target.MODEL_ID_ALIASES[target.MODEL_NAME_SEEDANCE_2_5] == (
    SEEDANCE_2_5_MODEL_ID
)
assert target.MODEL_ID_ALIASES[SEEDANCE_2_5_BYTEPLUS_ALIAS] == (
    SEEDANCE_2_5_MODEL_ID
)
assert target.MODEL_ID_ALIASES[SEEDANCE_2_5_MODEL_ID] == SEEDANCE_2_5_MODEL_ID
assert target.MODEL_DISPLAY_NAME_BY_ID[SEEDANCE_2_5_MODEL_ID] == (
    target.MODEL_NAME_SEEDANCE_2_5
)
assert target.MODEL_RESOLUTIONS[SEEDANCE_2_5_MODEL_ID] == (
    "480p",
    "720p",
    "1080p",
    "4k",
)
assert target.MODEL_DEFAULT_RESOLUTIONS[SEEDANCE_2_5_MODEL_ID] == "480p"
assert target.DURATION_STORAGE_CHOICES == (-1, *range(4, 31))
assert SEEDANCE_2_5_MODEL_ID in target.BROKER_SUPPORTED_MODEL_IDS
assert SEEDANCE_2_5_BYTEPLUS_ALIAS not in target.BROKER_SUPPORTED_MODEL_IDS
assert SEEDANCE_2_5_MODEL_ID in target._HMBAIBrokerBridge._MODEL_GENERATION_FIELDS
assert target.TASK_PARAMETER == "task"
assert target.TASK_TEXT_ONLY == TASK_TEXT_ONLY
assert target.TASK_FIRST_LAST_FRAME == TASK_FIRST_LAST_FRAME
assert target.TASK_REFERENCE_TO_VIDEO == TASK_REFERENCE_TO_VIDEO
assert target.TASK_VIDEO_EDITING == TASK_VIDEO_EDITING
assert target.TASK_VIDEO_EXTENSION == TASK_VIDEO_EXTENSION
assert target.TASK_STORAGE_CHOICES == TASK_STORAGE_CHOICES
assert target.MODEL_TASK_CHOICES == {
    target.SEEDANCE_2_0_MODEL_ID: TASK_STORAGE_CHOICES[:3],
    target.SEEDANCE_2_0_FAST_MODEL_ID: TASK_STORAGE_CHOICES[:3],
    target.SEEDANCE_2_5_MODEL_ID: TASK_STORAGE_CHOICES,
}
assert "task" in target._HMBAIBrokerBridge._ALLOWED_GENERATION_FIELDS
assert "omni_reference_task_type" in target._HMBAIBrokerBridge._MODEL_GENERATION_FIELDS[
    target.SEEDANCE_2_5_MODEL_ID
]
assert "task" not in target._HMBAIBrokerBridge._MODEL_GENERATION_FIELDS[
    target.SEEDANCE_2_5_MODEL_ID
]
for broker_model_id in (
    target.SEEDANCE_2_0_MODEL_ID,
    target.SEEDANCE_2_0_FAST_MODEL_ID,
):
    assert "task" not in target._HMBAIBrokerBridge._MODEL_GENERATION_FIELDS[
        broker_model_id
    ]
for retired_model in target.RETIRED_SEEDANCE_MODEL_VALUES:
    assert target.MODEL_ID_ALIASES[retired_model] == target.SEEDANCE_2_0_MODEL_ID


# Exercise serialized hydration through the real HMB override while replacing
# only SuccessFailureNode.set_parameter_value with Griptape's relevant Options
# behavior: a value outside ``simple_dropdown`` is coerced to its first choice.
# Both host replay orders must preserve a saved 2.5 duration of 30 seconds, and
# the post-load pass must narrow an incompatible 2.0 workflow back to 4..15.
def hydration_probe() -> tuple[
    target.HMBSeedanceGeneration,
    dict[str, Any],
    dict[str, types.SimpleNamespace],
]:
    state: dict[str, Any] = {
        "model_id": target.MODEL_NAME_SEEDANCE_2_0,
        "resolution": "4k",
        "duration": 5,
        "task": TASK_REFERENCE_TO_VIDEO,
    }
    parameters = {
        "model_id": types.SimpleNamespace(
            ui_options={
                "simple_dropdown": [
                    target.MODEL_NAME_SEEDANCE_2_0,
                    target.MODEL_NAME_SEEDANCE_2_0_FAST,
                    target.MODEL_NAME_SEEDANCE_2_5,
                ]
            }
        ),
        "resolution": types.SimpleNamespace(
            ui_options={"simple_dropdown": ["4k", "1080p", "720p", "480p"]}
        ),
        "duration": types.SimpleNamespace(
            ui_options={"simple_dropdown": [-1, *range(4, 16)]}
        ),
        "task": types.SimpleNamespace(
            ui_options={"simple_dropdown": list(TASK_STORAGE_CHOICES)}
        ),
    }
    probe = object.__new__(target.HMBSeedanceGeneration)
    probe._hmb_hydration_values = state
    probe._hmb_retired_model_migration_pending = False
    probe._hmb_model_migration_active = False
    probe._hmb_node_deleted = False
    probe.get_parameter_value = (  # type: ignore[method-assign]
        lambda name: state.get(name)
    )
    probe.get_parameter_by_name = (  # type: ignore[method-assign]
        lambda name: parameters.get(name)
    )
    probe._reconcile_shared_shot_routing = (  # type: ignore[method-assign]
        lambda strict=False: {"ok": True, "strict": strict}
    )
    probe._sync_seedance_shot_widget = lambda: None  # type: ignore[method-assign]
    return probe, state, parameters


seedance_base = target.SuccessFailureNode
base_had_set_parameter_value = hasattr(seedance_base, "set_parameter_value")
base_set_parameter_value = getattr(seedance_base, "set_parameter_value", None)


def options_coercing_base_set(
    self: target.HMBSeedanceGeneration,
    param_name: str,
    value: Any,
    **_kwargs: Any,
) -> None:
    parameter = self.get_parameter_by_name(param_name)
    choices = (
        list(parameter.ui_options.get("simple_dropdown") or [])
        if parameter is not None
        else []
    )
    stored = value if not choices or value in choices else choices[0]
    self._hmb_hydration_values[param_name] = stored


original_post_hydration_schedule = (
    target._shot_routing.schedule_post_hydration_reconcile
)
setattr(seedance_base, "set_parameter_value", options_coercing_base_set)
target._shot_routing.schedule_post_hydration_reconcile = lambda _node: False
try:
    duration_2_5_choices = [*range(4, 31)]
    for hydration_order in (
        (("model_id", SEEDANCE_2_5_BYTEPLUS_ALIAS), ("duration", 30)),
        (("duration", 30), ("model_id", SEEDANCE_2_5_BYTEPLUS_ALIAS)),
    ):
        saved_model_probe, saved_model_state, saved_parameters = hydration_probe()
        for parameter_name, saved_value in hydration_order:
            saved_model_probe.set_parameter_value(
                parameter_name,
                saved_value,
                initial_setup=True,
            )
        assert saved_model_state["model_id"] == target.MODEL_NAME_SEEDANCE_2_5
        assert saved_model_state["duration"] == 30
        assert saved_model_probe._synchronize_model_resolution() == (
            SEEDANCE_2_5_MODEL_ID
        )
        assert saved_model_state["model_id"] == target.MODEL_NAME_SEEDANCE_2_5
        # The saved non-default 4K choice is now valid on both models.
        assert saved_model_state["resolution"] == "4k"
        assert saved_model_state["duration"] == 30
        assert saved_parameters["duration"].ui_options["simple_dropdown"] == (
            duration_2_5_choices
        )

    # A newly selected/restored 2.5 model inherits 480p when no serialized
    # resolution was supplied. An explicitly serialized 1080p selection must
    # still survive when it arrives before the model field.
    default_resolution_probe, default_resolution_state, _ = hydration_probe()
    default_resolution_state["resolution"] = "1080p"
    default_resolution_probe.set_parameter_value(
        "model_id",
        SEEDANCE_2_5_BYTEPLUS_ALIAS,
        initial_setup=True,
    )
    assert default_resolution_state["resolution"] == "480p"

    explicit_resolution_probe, explicit_resolution_state, _ = hydration_probe()
    explicit_resolution_state["resolution"] = "720p"
    explicit_resolution_probe.set_parameter_value(
        "resolution",
        "1080p",
        initial_setup=True,
    )
    explicit_resolution_probe.set_parameter_value(
        "model_id",
        SEEDANCE_2_5_BYTEPLUS_ALIAS,
        initial_setup=True,
    )
    assert explicit_resolution_state["resolution"] == "1080p"

    # Connected inputs use ordinary setters and their delivery order is host-
    # dependent. The Options converter must not coerce a valid 2.5 duration
    # before the paired model value arrives.
    for runtime_order in (
        (("model_id", SEEDANCE_2_5_BYTEPLUS_ALIAS), ("duration", 30)),
        (("duration", 30), ("model_id", SEEDANCE_2_5_BYTEPLUS_ALIAS)),
    ):
        runtime_probe, runtime_state, runtime_parameters = hydration_probe()
        for parameter_name, runtime_value in runtime_order:
            runtime_probe.set_parameter_value(
                parameter_name,
                runtime_value,
                initial_setup=False,
            )
            if parameter_name == "model_id":
                # The clean-CI base stub does not dispatch after_value_set;
                # mirror the real model callback's dependent-control sync.
                runtime_probe._synchronize_model_resolution()
        assert runtime_state["model_id"] == target.MODEL_NAME_SEEDANCE_2_5
        assert runtime_state["duration"] == 30
        assert runtime_parameters["duration"].ui_options["simple_dropdown"] == (
            duration_2_5_choices
        )

    saved_2_0_probe, saved_2_0_state, saved_2_0_parameters = hydration_probe()
    saved_2_0_probe.set_parameter_value(
        "model_id",
        target.MODEL_NAME_SEEDANCE_2_0,
        initial_setup=True,
    )
    saved_2_0_probe.set_parameter_value("duration", 30, initial_setup=True)
    assert saved_2_0_state["model_id"] == target.MODEL_NAME_SEEDANCE_2_0
    assert saved_2_0_state["duration"] == 5
    assert saved_2_0_parameters["duration"].ui_options["simple_dropdown"] == [
        -1,
        *range(4, 16),
    ]

    # The 2.5 converter expansion must never retire 2.0's smart duration.
    for smart_order in (
        (("model_id", target.MODEL_NAME_SEEDANCE_2_0), ("duration", -1)),
        (("duration", -1), ("model_id", target.MODEL_NAME_SEEDANCE_2_0)),
    ):
        smart_probe, smart_state, smart_parameters = hydration_probe()
        for parameter_name, smart_value in smart_order:
            smart_probe.set_parameter_value(
                parameter_name,
                smart_value,
                initial_setup=True,
            )
        assert smart_state["model_id"] == target.MODEL_NAME_SEEDANCE_2_0
        assert smart_state["duration"] == -1
        assert smart_parameters["duration"].ui_options["simple_dropdown"] == [
            -1,
            *range(4, 16),
        ]

    # Task and model values are independent serialized/connected inputs, so
    # neither replay order may lose a 2.5-only task before the model arrives.
    # The visible dropdown is narrowed only after both values are available.
    for task_hydration_order in (
        (
            ("model_id", SEEDANCE_2_5_BYTEPLUS_ALIAS),
            ("task", TASK_VIDEO_EDITING),
        ),
        (
            ("task", TASK_VIDEO_EDITING),
            ("model_id", SEEDANCE_2_5_BYTEPLUS_ALIAS),
        ),
    ):
        task_probe, task_state, task_parameters = hydration_probe()
        for parameter_name, saved_value in task_hydration_order:
            task_probe.set_parameter_value(
                parameter_name,
                saved_value,
                initial_setup=True,
            )
        task_probe._synchronize_model_resolution()
        assert task_state["model_id"] == target.MODEL_NAME_SEEDANCE_2_5
        assert task_state["task"] == TASK_VIDEO_EDITING
        assert task_parameters["task"].ui_options["simple_dropdown"] == list(
            TASK_STORAGE_CHOICES
        )

    # A stale 2.5-only task cannot survive hydration under either 2.0 model.
    # Fall back to Reference to Video, which preserves the former Multimodal
    # References meaning and is valid for both legacy models.
    for legacy_model_name in (
        target.MODEL_NAME_SEEDANCE_2_0,
        target.MODEL_NAME_SEEDANCE_2_0_FAST,
    ):
        for task_hydration_order in (
            (
                ("model_id", legacy_model_name),
                ("task", TASK_VIDEO_EXTENSION),
            ),
            (
                ("task", TASK_VIDEO_EXTENSION),
                ("model_id", legacy_model_name),
            ),
        ):
            task_probe, task_state, task_parameters = hydration_probe()
            for parameter_name, saved_value in task_hydration_order:
                task_probe.set_parameter_value(
                    parameter_name,
                    saved_value,
                    initial_setup=True,
                )
            task_probe._synchronize_model_resolution()
            assert task_state["model_id"] == legacy_model_name
            assert task_state["task"] == TASK_REFERENCE_TO_VIDEO
            assert task_parameters["task"].ui_options["simple_dropdown"] == list(
                TASK_STORAGE_CHOICES[:3]
            )

    # A live model switch carries an explicit non-default quality forward, but
    # replaces the previous model's untouched default and invalid duration.
    switch_probe, switch_state, switch_parameters = hydration_probe()
    switch_state.update(
        {
            "model_id": target.MODEL_NAME_SEEDANCE_2_5,
            "resolution": "1080p",
            "duration": 30,
        }
    )
    switch_probe._hmb_model_switch_previous_id = target.SEEDANCE_2_0_MODEL_ID
    assert switch_probe._synchronize_model_resolution() == SEEDANCE_2_5_MODEL_ID
    assert switch_state["resolution"] == "480p"
    assert switch_state["duration"] == 30
    switch_state["model_id"] = target.MODEL_NAME_SEEDANCE_2_0
    switch_probe._hmb_model_switch_previous_id = SEEDANCE_2_5_MODEL_ID
    assert switch_probe._synchronize_model_resolution() == (
        target.SEEDANCE_2_0_MODEL_ID
    )
    assert switch_state["resolution"] == "1080p"
    assert switch_state["duration"] == 5
    assert switch_parameters["duration"].ui_options["simple_dropdown"] == [
        -1,
        *range(4, 16),
    ]
finally:
    target._shot_routing.schedule_post_hydration_reconcile = (
        original_post_hydration_schedule
    )
    if base_had_set_parameter_value:
        setattr(seedance_base, "set_parameter_value", base_set_parameter_value)
    else:
        delattr(seedance_base, "set_parameter_value")


def assert_invalid_seedance_params(
    params: dict[str, Any],
    *,
    description: str,
) -> None:
    probe = object.__new__(target.HMBSeedanceGeneration)
    try:
        probe._validate_parameters(params)
    except ValueError:
        return
    raise AssertionError(f"Seedance accepted invalid {description} parameters.")


# Model-specific limits must expand only 2.5.  Full/Fast 2.0 retain their
# existing 4..15 second and 9-image/3-video/3-audio bounds.
seedance_2_5_audio_visual = valid_params(prompt="2.5 visual and audio reference capacity")
seedance_2_5_audio_visual.update(
    {
        "model_id": SEEDANCE_2_5_MODEL_ID,
        "task": TASK_REFERENCE_TO_VIDEO,
        "input_mode": target.INPUT_MODE_MULTIMODAL_REFERENCES,
        "duration": 30,
        "reference_images": ["https://media.example/audio-visual-image.png"],
        "reference_audio": [
            f"https://media.example/audio-{index:02d}.wav"
            for index in range(1, 11)
        ],
    }
)
validation_probe = object.__new__(target.HMBSeedanceGeneration)
validation_probe._validate_parameters(seedance_2_5_audio_visual)
for model_id in (target.SEEDANCE_2_0_MODEL_ID, target.SEEDANCE_2_0_FAST_MODEL_ID, SEEDANCE_2_5_MODEL_ID):
    unsupported_audio_only = deepcopy(seedance_2_5_audio_visual)
    unsupported_audio_only.update(model_id=model_id, duration=4,
                                  reference_images=[], video_references=[],
                                  reference_audio=["https://media.example/audio-only.wav"])
    assert_invalid_seedance_params(unsupported_audio_only,
                                  description=f"audio without visual source for {model_id}")


def task_params(model_id: str, task_name: str) -> dict[str, Any]:
    if task_name == TASK_VIDEO_EDITING:
        prompt = f"edit the source video for {model_id}"
    elif task_name == TASK_VIDEO_EXTENSION:
        prompt = f"extend the source video for {model_id}"
    else:
        prompt = f"{model_id} {task_name}"
    params = valid_params(prompt=prompt)
    params["model_id"] = model_id
    params["resolution"] = target.MODEL_DEFAULT_RESOLUTIONS[model_id]
    params["task"] = task_name
    if task_name == TASK_TEXT_ONLY:
        params["input_mode"] = target.INPUT_MODE_TEXT_ONLY
    elif task_name == TASK_FIRST_LAST_FRAME:
        params["input_mode"] = target.INPUT_MODE_FIRST_LAST_FRAME
        params["first_frame"] = "https://media.example/task-first.png"
    else:
        params["input_mode"] = target.INPUT_MODE_MULTIMODAL_REFERENCES
        if task_name == TASK_REFERENCE_TO_VIDEO:
            params["reference_images"] = [
                "https://media.example/task-reference.png"
            ]
        else:
            params["video_references"] = [
                "https://media.example/task-source.mp4"
            ]
            if task_name in {TASK_VIDEO_EDITING, TASK_VIDEO_EXTENSION}:
                params["duration"] = -1
    return params


# Only mode exposes exactly three tasks on both 2.0 models and all five tasks
# on 2.5. Validation, not dropdown coercion, remains the final fail-closed
# boundary for a stale or programmatically supplied unsupported task.
for model_id, allowed_tasks in (
    (target.SEEDANCE_2_0_MODEL_ID, TASK_STORAGE_CHOICES[:3]),
    (target.SEEDANCE_2_0_FAST_MODEL_ID, TASK_STORAGE_CHOICES[:3]),
    (SEEDANCE_2_5_MODEL_ID, TASK_STORAGE_CHOICES),
):
    assert target.MODEL_TASK_CHOICES[model_id] == allowed_tasks
    for task_name in allowed_tasks:
        allowed_params = task_params(model_id, task_name)
        validation_probe._validate_parameters(allowed_params)
        assert validation_probe._build_broker_payload(allowed_params)["task"] == (
            task_name
        )

# Provider task constraints remain, but the client must not infer intent from
# English keywords. Authored non-English edit/extension instructions pass
# through unchanged to the Broker/model.
for task_name, authored_prompt in (
    (TASK_VIDEO_EDITING, "원본 영상의 캐릭터 동작을 더 부드럽게 수정"),
    (TASK_VIDEO_EXTENSION, "이 장면 다음 동작을 자연스럽게 이어서 생성"),
):
    localized = task_params(SEEDANCE_2_5_MODEL_ID, task_name)
    localized["prompt"] = authored_prompt
    validation_probe._validate_parameters(localized)
    assert validation_probe._build_broker_payload(localized)["prompt"] == (
        authored_prompt
    )

sparse_legacy_slots = task_params(
    target.SEEDANCE_2_0_MODEL_ID,
    TASK_REFERENCE_TO_VIDEO,
)
sparse_legacy_slots["video_reference_slots"] = [
    None,
    "https://media.example/video-slot-2.mp4",
    None,
]
sparse_legacy_slots["video_references"] = [
    "https://media.example/video-slot-2.mp4"
]
validation_probe._validate_parameters(sparse_legacy_slots)

# Stock 2.0 Multimodal References remains a valid prompt-only selection, while
# 2.5 Reference-to-Video is a declared provider subtask and needs a reference.
seedance_2_0_empty_multimodal = task_params(
    target.SEEDANCE_2_0_MODEL_ID,
    TASK_REFERENCE_TO_VIDEO,
)
seedance_2_0_empty_multimodal["reference_images"] = []
seedance_2_0_empty_multimodal["video_references"] = []
seedance_2_0_empty_multimodal["reference_audio"] = []
validation_probe._validate_parameters(seedance_2_0_empty_multimodal)
empty_multimodal_payload = validation_probe._build_broker_payload(
    seedance_2_0_empty_multimodal
)
assert empty_multimodal_payload["input_mode"] == (
    target.INPUT_MODE_MULTIMODAL_REFERENCES
)
assert "image_urls" not in empty_multimodal_payload
assert "video_urls" not in empty_multimodal_payload
assert "audio_urls" not in empty_multimodal_payload

seedance_2_5_empty_reference = task_params(
    SEEDANCE_2_5_MODEL_ID,
    TASK_REFERENCE_TO_VIDEO,
)
seedance_2_5_empty_reference["reference_images"] = []
try:
    validation_probe._validate_parameters(seedance_2_5_empty_reference)
except ValueError as exc:
    assert "Reference to Video requires" in str(exc)
else:
    raise AssertionError("Seedance 2.5 accepted empty Reference-to-Video input.")

for model_id in (
    target.SEEDANCE_2_0_MODEL_ID,
    target.SEEDANCE_2_0_FAST_MODEL_ID,
):
    for unsupported_task in (TASK_VIDEO_EDITING, TASK_VIDEO_EXTENSION):
        try:
            validation_probe._validate_parameters(
                task_params(model_id, unsupported_task)
            )
        except ValueError as exc:
            assert "task" in str(exc).casefold()
        else:
            raise AssertionError(
                f"{model_id} accepted unsupported Only task {unsupported_task!r}."
            )

unknown_task = task_params(SEEDANCE_2_5_MODEL_ID, TASK_REFERENCE_TO_VIDEO)
unknown_task["task"] = "Browser Supplied Unknown Task"
try:
    validation_probe._validate_parameters(unknown_task)
except ValueError as exc:
    assert "task" in str(exc).casefold()
else:
    raise AssertionError("Seedance accepted an unknown Task value.")

# Manual audio is an Only-mode input. An active Shot with no exact ImageAsset or
# VideoPicker source must fail instead of silently treating hidden audio as Shot
# authority.
try:
    generator(None, None)._resolve_exact_shot_generation_inputs(
        seedance_2_5_audio_visual,
    )
except RuntimeError as exc:
    assert "direct media source" in str(exc)
else:
    raise AssertionError("Shot mode accepted hidden Only-mode reference audio.")

# Visual-plus-audio remains valid in 2.5 Only mode and reaches the ordinary
# reference payload without any Shot identity.
seedance_2_5_audio_routed = deepcopy(seedance_2_5_audio_visual)
audio_visual_payload = validation_probe._build_broker_payload(
    seedance_2_5_audio_routed
)
assert audio_visual_payload["audio_urls"] == seedance_2_5_audio_visual[
    "reference_audio"
]

seedance_2_5_unrouted_probe = generator(None, None)
seedance_2_5_unrouted_probe._hmb_shot_channel_subscription = lambda: {  # type: ignore[method-assign]
    "enabled": False,
}
seedance_2_5_audio_unrouted = (
    seedance_2_5_unrouted_probe._resolve_exact_shot_generation_inputs(
        seedance_2_5_audio_visual,
    )
)
assert seedance_2_5_audio_unrouted["input_mode"] == (
    target.INPUT_MODE_MULTIMODAL_REFERENCES
)
assert seedance_2_5_audio_unrouted["reference_audio"] == (
    seedance_2_5_audio_visual["reference_audio"]
)
validation_probe._validate_parameters(seedance_2_5_audio_unrouted)

seedance_2_5_smart_duration = deepcopy(seedance_2_5_audio_visual)
seedance_2_5_smart_duration["duration"] = -1
try:
    validation_probe._validate_parameters(seedance_2_5_smart_duration)
except ValueError:
    pass
else:
    raise AssertionError("Seedance 2.5 must reject smart duration (-1).")

for invalid_duration in (3, 31):
    invalid = deepcopy(seedance_2_5_audio_visual)
    invalid["duration"] = invalid_duration
    assert_invalid_seedance_params(
        invalid,
        description=f"2.5 duration {invalid_duration}",
    )

seedance_2_5_nonadaptive_frames = valid_params(prompt="2.5 frame contract")
seedance_2_5_nonadaptive_frames.update(
    {
        "model_id": SEEDANCE_2_5_MODEL_ID,
        "task": TASK_FIRST_LAST_FRAME,
        "input_mode": target.INPUT_MODE_FIRST_LAST_FRAME,
        "first_frame": "https://media.example/first.png",
        "ratio": "16:9",
    }
)
assert_invalid_seedance_params(
    seedance_2_5_nonadaptive_frames,
    description="2.5 non-adaptive First/Last Frame",
)

seedance_2_5_priority = deepcopy(seedance_2_5_audio_visual)
seedance_2_5_priority["priority"] = 1
assert_invalid_seedance_params(
    seedance_2_5_priority,
    description="2.5 task priority",
)

for field, values in (
    (
        "reference_images",
        [f"https://media.example/image-{index:02d}.png" for index in range(31)],
    ),
    (
        "video_references",
        [f"https://media.example/video-{index:02d}.mp4" for index in range(11)],
    ),
    (
        "reference_audio",
        [f"https://media.example/audio-{index:02d}.wav" for index in range(11)],
    ),
):
    invalid = deepcopy(seedance_2_5_audio_visual)
    invalid[field] = values
    assert_invalid_seedance_params(
        invalid,
        description=f"2.5 {field} overflow",
    )

seedance_2_0_duration_overflow = valid_params(prompt="2.0 duration bound")
seedance_2_0_duration_overflow["duration"] = 16
assert_invalid_seedance_params(
    seedance_2_0_duration_overflow,
    description="2.0 duration 16",
)
for field, values in (
    (
        "reference_images",
        [f"https://media.example/legacy-image-{index:02d}.png" for index in range(10)],
    ),
    (
        "video_references",
        [f"https://media.example/legacy-video-{index:02d}.mp4" for index in range(4)],
    ),
    (
        "reference_audio",
        [f"https://media.example/legacy-audio-{index:02d}.wav" for index in range(4)],
    ),
):
    invalid = valid_params(prompt="2.0 reference bound")
    invalid["task"] = TASK_REFERENCE_TO_VIDEO
    invalid["input_mode"] = target.INPUT_MODE_MULTIMODAL_REFERENCES
    invalid[field] = values
    if field == "reference_audio":
        invalid["reference_images"] = ["https://media.example/anchor.png"]
    assert_invalid_seedance_params(
        invalid,
        description=f"2.0 {field} overflow",
    )


# Direct Shot routing remains model-agnostic: 2.5 receives the exact ordered
# Loader media and does not weaken Shot ownership/provenance while using its
# larger documented reference limits.
seedance_2_5_image_media = {
    f"image-{index:02d}": f"@image{index}"
    for index in range(1, 31)
}
seedance_2_5_video_media = {
    f"video-{index:02d}": f"@video{index}"
    for index in range(1, 11)
}
seedance_2_5_image_order = list(reversed(seedance_2_5_image_media))
seedance_2_5_video_order = list(reversed(seedance_2_5_video_media))
seedance_2_5_image_source = Source(
    "image_asset",
    snapshot(
        kind="image_asset",
        selected=seedance_2_5_image_order,
        media=seedance_2_5_image_media,
    ),
)
seedance_2_5_video_source = Source(
    "video_picker",
    snapshot(
        kind="video_picker",
        selected=seedance_2_5_video_order,
        media=seedance_2_5_video_media,
    ),
)
seedance_2_5_direct_params = valid_params(prompt="exact 2.5 Shot references")
seedance_2_5_direct_params["model_id"] = SEEDANCE_2_5_MODEL_ID
seedance_2_5_direct = generator(
    seedance_2_5_image_source,
    seedance_2_5_video_source,
)._resolve_exact_shot_generation_inputs(seedance_2_5_direct_params)
assert seedance_2_5_direct["model_id"] == SEEDANCE_2_5_MODEL_ID
assert seedance_2_5_direct["reference_images"] == [
    seedance_2_5_image_media[uid] for uid in seedance_2_5_image_order
]
assert seedance_2_5_direct["video_references"] == [
    seedance_2_5_video_media[uid] for uid in seedance_2_5_video_order
]
validation_probe._validate_parameters(seedance_2_5_direct)


# The billable payload and the bridge both use only HMB's canonical China-route
# ID.  Priority remains absent until the Broker explicitly grants it to
# 2.5; an arbitrary similarly named model must still fail closed.
seedance_2_5_payload_params = valid_params(
    prompt="edit the source in the canonical 2.5 Broker payload"
)
seedance_2_5_payload_params.update(
    {
        "model_id": SEEDANCE_2_5_MODEL_ID,
        "task": TASK_VIDEO_EDITING,
        "input_mode": target.INPUT_MODE_MULTIMODAL_REFERENCES,
        "video_references": ["https://media.example/edit-source.mp4"],
        "duration": -1,
        "resolution": target.MODEL_DEFAULT_RESOLUTIONS[SEEDANCE_2_5_MODEL_ID],
    }
)
seedance_2_5_payload = validation_probe._build_broker_payload(
    seedance_2_5_payload_params
)
assert seedance_2_5_payload["model"] == SEEDANCE_2_5_MODEL_ID
assert seedance_2_5_payload["task"] == TASK_VIDEO_EDITING
assert seedance_2_5_payload["duration_seconds"] == -1
assert seedance_2_5_payload["quality"] == "480p"
assert seedance_2_5_payload["resolution"] == "480p"
assert "priority" not in seedance_2_5_payload

# Exercise the final client-side bridge boundary, not just its field map.  The
# bridge must remove a zero-valued legacy priority, preserve the canonical
# model/provider, and fail before network I/O for forbidden values or fields.
bridge_calls: list[dict[str, Any]] = []
seedance_2_5_bridge = target._HMBAIBrokerBridge(opener=object())
# Transport is synthetic below. Bind admission's initial authentication read
# to this fixture as well, so a clean runner never consults a user's login.
seedance_2_5_bridge._load_access_token = lambda: "isolated-direct-shot-source-fixture"  # type: ignore[method-assign]


def capture_bridge_request(
    method: str,
    path: str,
    *,
    payload: dict[str, Any] | None,
    timeout: float,
    submission: bool = False,
    idempotency_key: str = "",
) -> dict[str, Any]:
    if method == "GET":
        if path == "/api/v1/maintenance-intake/capabilities":
            raise target._BrokerError("Synthetic native-only Broker", status_code=404)
        assert path == target.BROKER_SEEDANCE_CAPABILITIES_PATH
        assert payload is None
        return {
            "schema": target.BROKER_SEEDANCE_CAPABILITIES_SCHEMA,
            "version": target.BROKER_SEEDANCE_CAPABILITIES_VERSION,
            "models": {
                SEEDANCE_2_5_MODEL_ID: {
                    "tasks": list(target.TASK_BROKER_SLUGS.values()),
                    "output_formats": ["mp4", "mov"],
                    "return_last_frame": True,
                }
            },
        }
    bridge_calls.append(
        {
            "method": method,
            "path": path,
            "payload": deepcopy(payload),
            "timeout": timeout,
            "submission": submission,
            "idempotency_key": idempotency_key,
        }
    )
    return {"id": "seedance-2-5-contract-probe"}


seedance_2_5_bridge._request_json = capture_bridge_request  # type: ignore[method-assign]
bridge_probe_payload = {**seedance_2_5_payload, "priority": 0}
assert seedance_2_5_bridge.generate_seedance(
    bridge_probe_payload,
    timeout=17.0,
) == {"id": "seedance-2-5-contract-probe"}
assert len(bridge_calls) == 1
assert bridge_calls[0]["method"] == "POST"
assert bridge_calls[0]["path"] == "/api/v1/generate/video"
assert bridge_calls[0]["submission"] is True
assert bridge_calls[0]["payload"]["provider"] == "volcengine_ark"
assert bridge_calls[0]["payload"]["model"] == SEEDANCE_2_5_MODEL_ID
assert "task" not in bridge_calls[0]["payload"]
assert bridge_calls[0]["payload"]["omni_reference_task_type"] == "edit"
assert "priority" not in bridge_calls[0]["payload"]

reference_bridge_payload = validation_probe._build_broker_payload(
    task_params(SEEDANCE_2_5_MODEL_ID, TASK_REFERENCE_TO_VIDEO)
)
assert seedance_2_5_bridge.generate_seedance(
    reference_bridge_payload,
    timeout=17.0,
) == {"id": "seedance-2-5-contract-probe"}
assert len(bridge_calls) == 2
assert bridge_calls[1]["payload"]["omni_reference_task_type"] == "reference"
assert bridge_calls[1]["payload"]["output_format"] == "mp4"
assert bridge_calls[1]["payload"]["return_last_frame"] is False
assert "task" not in bridge_calls[1]["payload"]

for forbidden_payload in (
    {**seedance_2_5_payload, "priority": 1},
    {**seedance_2_5_payload, "unapproved_field": True},
):
    calls_before = len(bridge_calls)
    try:
        seedance_2_5_bridge.generate_seedance(forbidden_payload, timeout=17.0)
    except target._BrokerProtocolError:
        pass
    else:
        raise AssertionError("Seedance 2.5 bridge accepted a forbidden payload.")
    assert len(bridge_calls) == calls_before

# The expanded 2.5 list capacity must not create new serialized scalar ports.
# Saved workflows retain exactly reference_video_1..3; larger ordered input is
# carried only by VIDEO_REFERENCES.
assert target.LEGACY_VIDEO_REFERENCE_SLOTS == 3
seedance_source = (ROOT / "HMBSeedanceGeneration.py").read_text(encoding="utf-8")
assert "for index in range(1, LEGACY_VIDEO_REFERENCE_SLOTS + 1):" in seedance_source
assert 'name=f"reference_video_{index}"' in seedance_source
assert "reference_video_4" not in seedance_source
for unsupported_model in (
    SEEDANCE_2_5_BYTEPLUS_ALIAS,
    "doubao-seedance-2-5-latest",
    "Seedance 2.5 beta",
):
    try:
        target.HMBSeedanceGeneration._validate_broker_model(unsupported_model)
    except ValueError:
        pass
    else:
        raise AssertionError(
            f"Broker accepted non-canonical Seedance model {unsupported_model!r}."
        )


# StartFlow used to validate only the empty public parameter lists and reject a
# valid hidden Shot before process() could resolve its ImageAsset/VideoPicker
# snapshot. Preflight must resolve that snapshot without weakening runtime Agent
# provenance checks.
preflight_image = generator(image, None)
preflight_image._get_parameters = lambda: valid_params()  # type: ignore[method-assign]
preflight_image._has_incoming_parameter_connection = (  # type: ignore[method-assign]
    lambda _name: False
)
preflight_image_params = preflight_image._get_parameters_for_start_validation()
assert preflight_image_params["reference_images"] == ["@image2", "@image1"]
assert preflight_image_params["input_mode"] == target.INPUT_MODE_MULTIMODAL_REFERENCES
preflight_image._validate_parameters(preflight_image_params)

# A connected upstream Prompt/Agent has not produced text when whole-flow
# validation runs. A validation-only sentinel permits scheduling; it never
# mutates the real parameter value and runtime still rejects an empty result.
preflight_only = object.__new__(target.HMBSeedanceGeneration)
preflight_only.metadata = {}
preflight_only_values = {
    target.SHOT_CHANNEL_UUID_PARAMETER: "",
    target.SHOT_UUID_PARAMETER: "",
    target.SHOT_NUMBER_PARAMETER: 1,
    target.SHOT_NAME_PARAMETER: target.SHOT_ONLY_LABEL,
    target.SHOT_AUTOCLAIM_ENABLED_PARAMETER: False,
}
preflight_only.get_parameter_value = lambda name: preflight_only_values.get(name)
# This fixture models an ordinary connected prompt, not a shared Shot manager.
preflight_only._manual_agent_prompt_source = lambda: None
assert preflight_only._hmb_seedance_execution_mode() == "only"
preflight_only_base = valid_params()
preflight_only._get_parameters = (  # type: ignore[method-assign]
    lambda: deepcopy(preflight_only_base)
)


def resolve_only_preflight(
    params: dict[str, Any],
) -> dict[str, Any]:
    return dict(params)


preflight_only._resolve_exact_shot_generation_inputs = (  # type: ignore[method-assign]
    resolve_only_preflight
)
preflight_only._has_incoming_parameter_connection = (  # type: ignore[method-assign]
    lambda name: name == "prompt"
)
preflight_only_params = preflight_only._get_parameters_for_start_validation()
assert preflight_only_params["prompt"] == "HMB connected prompt pending execution"
assert preflight_only_base["prompt"] == ""
preflight_only._validate_parameters(preflight_only_params)
try:
    preflight_only._validate_parameters(preflight_only_base)
except ValueError as exc:
    assert "Provide a prompt" in str(exc)
else:
    raise AssertionError("Runtime accepted an empty connected prompt result.")


async def assert_blocking_stage_is_background_and_cleanup_safe() -> None:
    stage_node = object.__new__(target.HMBSeedanceGeneration)
    completed: list[str] = []

    def slow_stage(label: str) -> str:
        time.sleep(0.08)
        completed.append(label)
        return label

    running = asyncio.create_task(
        stage_node._run_blocking_generation_stage(slow_stage, "background")
    )
    await asyncio.sleep(0.01)
    assert not running.done(), "Blocking stage unexpectedly ran on the event loop."
    assert await running == "background"

    cancelled = asyncio.create_task(
        stage_node._run_blocking_generation_stage(slow_stage, "cancelled")
    )
    await asyncio.sleep(0.01)
    cancelled.cancel()
    try:
        await cancelled
    except asyncio.CancelledError:
        pass
    else:
        raise AssertionError("Cancellation was not propagated after worker completion.")
    # The helper must not return cancellation while an upload can still append
    # temporary objects after the caller's finally-cleanup has run.
    assert completed == ["background", "cancelled"]

    started = threading.Event()
    release = threading.Event()
    def latched_upload() -> None:
        started.set()
        assert release.wait(3), "Repeated-cancel fixture was not released."
        completed.append("uploaded-after-cancel")
    repeated = asyncio.create_task(stage_node._run_blocking_generation_stage(latched_upload))
    try:
        while not started.is_set():
            await asyncio.sleep(0.005)
        repeated.cancel()
        await asyncio.sleep(0.01)
        repeated.cancel()
        await asyncio.sleep(0.01)
        assert not repeated.done(), "Repeated cancel let cleanup run before the upload thread finished."
    finally:
        release.set()
        try:
            await repeated
        except asyncio.CancelledError:
            pass
    assert completed[-1] == "uploaded-after-cancel"


asyncio.run(assert_blocking_stage_is_background_and_cleanup_safe())


# Prompt text is opaque user/Agent output. Generator proves the directly
# connected Shot media and provider limits, but it no longer imposes a second
# Agent snapshot, taxonomy, media-hash, or Prompt-revision semantic contract.
for authored_prompt in (
    "Agent FINAL TEXT",
    "Prompt changed after the previous result",
    "Use a deliberately different creative interpretation",
):
    resolved_prompt = generator(image, picker, object())._resolve_exact_shot_generation_inputs(
        {"prompt": authored_prompt}
    )
    assert resolved_prompt["prompt"] == authored_prompt
    assert resolved_prompt["reference_images"] == ["@image2", "@image1"]
    assert resolved_prompt["video_references"] == ["@video1"]

# ImageAsset alone is sufficient for image + prompt generation.
image_only = generator(image, None)._resolve_exact_shot_generation_inputs(
    {"prompt": "image-only prompt"}
)
assert image_only["reference_images"] == ["@image2", "@image1"]
assert image_only["video_references"] == []
assert image_only["input_mode"] == target.INPUT_MODE_MULTIMODAL_REFERENCES

# VideoPicker alone is sufficient for video + prompt generation.
video_only = generator(None, picker)._resolve_exact_shot_generation_inputs(
    {"prompt": "video-only prompt"}
)
assert video_only["reference_images"] == []
assert video_only["video_references"] == ["@video1"]
assert video_only["input_mode"] == target.INPUT_MODE_MULTIMODAL_REFERENCES

# Empty media on one connected source remains authoritative.
empty_picker = Source(
    "video_picker",
    snapshot(kind="video_picker", selected=[], media={}),
)
empty_result = generator(image, empty_picker)._resolve_exact_shot_generation_inputs(
    {"prompt": "image-only prompt"}
)
assert empty_result["video_references"] == []
assert empty_result["reference_images"] == ["@image2", "@image1"]

# Only owns its manual media. The same authored dict can move through
# Only -> Shot -> Only without mutation: Shot uses only exact source snapshots
# and fixes its effective Task to Reference to Video, while returning to Only
# restores the authored Task and every manual reference in its original order.
transition = generator(image, picker)
transition_mode = {"shot": False}


def transition_subscription() -> dict[str, Any]:
    if transition_mode["shot"]:
        return {
            "enabled": True,
            "channel_uuid": CHANNEL,
            "shot_uuid": SHOT,
            "shot_number": 2,
            "shot_name": "Second Shot",
        }
    return {
        "enabled": False,
        "channel_uuid": "",
        "shot_uuid": "",
        "shot_number": 1,
        "shot_name": "Only",
    }


transition._hmb_shot_channel_subscription = transition_subscription  # type: ignore[method-assign]
authored_only = {
    "prompt": "manual edit survives mode changes",
    "task": TASK_VIDEO_EDITING,
    "input_mode": target.INPUT_MODE_TEXT_ONLY,
    "first_frame": None,
    "last_frame": None,
    "reference_images": ["manual-image-2", "manual-image-1"],
    "video_references": ["manual-video-2", "manual-video-1"],
    "video_reference_slots": ["manual-legacy-video"],
    "reference_audio": ["manual-audio-2", "manual-audio-1"],
}
authored_snapshot = deepcopy(authored_only)

only_before = transition._resolve_exact_shot_generation_inputs(authored_only)
assert only_before["prompt"] == authored_only["prompt"]
assert only_before["task"] == TASK_VIDEO_EDITING
assert only_before["reference_images"] == authored_only["reference_images"]
assert only_before["video_references"] == authored_only["video_references"]
assert only_before["video_reference_slots"] == authored_only["video_reference_slots"]
assert only_before["reference_audio"] == authored_only["reference_audio"]
assert only_before["input_mode"] == target.INPUT_MODE_MULTIMODAL_REFERENCES
assert authored_only == authored_snapshot

transition_mode["shot"] = True
shot_middle = transition._resolve_exact_shot_generation_inputs(authored_only)
assert shot_middle["task"] == TASK_REFERENCE_TO_VIDEO
assert shot_middle["first_frame"] is None
assert shot_middle["last_frame"] is None
assert shot_middle["reference_images"] == ["@image2", "@image1"]
assert shot_middle["video_references"] == ["@video1"]
assert shot_middle["video_reference_slots"] == []
assert shot_middle["reference_audio"] == []
assert shot_middle["input_mode"] == target.INPUT_MODE_MULTIMODAL_REFERENCES
assert authored_only == authored_snapshot

transition_mode["shot"] = False
only_after = transition._resolve_exact_shot_generation_inputs(authored_only)
assert only_after == only_before
assert authored_only == authored_snapshot

# Switching away from a bound Shot cannot retain its transient finishing text,
# including an old Filter block. Manual user film instructions remain opaque.
stale_only_params = {
    **authored_only,
    "prompt": authored_prompt,
    "_hmb_finish_look_out": retired_instruction,
}
stale_only = transition._resolve_exact_shot_generation_inputs(stale_only_params)
assert stale_only["_hmb_finish_look_out"] == ""
assert stale_only["prompt"] == authored_prompt
assert stale_only_params["_hmb_finish_look_out"] == retired_instruction

# Exact UUID/name/number matching is fail-closed.
bad_picker_snapshot = snapshot(
    kind="video_picker",
    selected=["video-a"],
    media={"video-a": "@video1"},
)
bad_picker_snapshot["shots"][0]["name"] = "Wrong Shot"
metadata = {
    "channel_uuid": bad_picker_snapshot["channel_uuid"],
    "generation": bad_picker_snapshot["generation"],
    "shots": bad_picker_snapshot["shots"],
    "ordered_videos": bad_picker_snapshot["ordered_videos"],
}
bad_picker_snapshot["metadata_sha256"] = canonical(metadata)
try:
    generator(image, Source("video_picker", bad_picker_snapshot))._resolve_exact_shot_generation_inputs(
        {"prompt": "must fail"}
    )
except RuntimeError as exc:
    assert "identity" in str(exc)
else:
    raise AssertionError("Mismatched direct Shot identity was accepted.")

source = (ROOT / "_hmb_shot_routing.py").read_text(encoding="utf-8")
assert '(image, "SHOT_ASSET_OUT", "SHOT_ASSET_IN")' in source
assert '(picker, "SHOT_PICKER_OUT", "SHOT_PICKER_IN")' in source
assert 'or (image is None and picker is None)' in source
assert '("prompt", "output")' in source
assert (
    'agent.node,\n                            "output",\n'
    '                            target.node,\n                            "prompt",'
) in source
assert 'ShotEdge(agent.node, "output", target.node, "SHOT_PROMPT_IN")' not in source

# The UI cable-hiding descriptor is derived only from a real public connection
# whose Agent subscription matches the same channel, Shot UUID, number, and
# name. It carries endpoint names, never prompt text.
route_probe = object.__new__(target.HMBSeedanceGeneration)
route_probe.name = "HMB Seedance Generation_3"
route_identity = {
    "channel_uuid": CHANNEL,
    "shot_uuid": SHOT,
    "shot_number": 3,
    "shot_name": "Shot 3",
}
agent_route_identity = dict(route_identity)
route_probe._shot_identity = lambda: dict(route_identity)  # type: ignore[method-assign]


class RouteAgent:
    name = "HMBAgentLibrary_3"

    @staticmethod
    def _hmb_shot_channel_subscription() -> dict[str, Any]:
        return {
            "participant_kind": "agent",
            "enabled": True,
            **agent_route_identity,
        }


route_agent = RouteAgent()
route_probe._manual_agent_prompt_source = lambda: route_agent  # type: ignore[method-assign]
route_descriptor = route_probe._current_remote_prompt_route()
assert route_descriptor["connected"] is True
assert route_descriptor["source_node_name"] == route_agent.name
assert route_descriptor["target_node_name"] == route_probe.name
assert route_descriptor["previous_source_node_name"] == ""
assert route_descriptor["previous_target_node_name"] == ""
assert "prompt" not in route_descriptor

assert target._seedance_remote_prompt_route_value(
    {
        **route_descriptor,
        "previous_target_node_name": "x" * 513,
    }
)["connected"] is False

agent_route_identity["shot_number"] = 4
assert route_probe._current_remote_prompt_route()["connected"] is False
agent_route_identity["shot_number"] = 3

# A consolidated Agent manages five Shots while its editor displays one. The
# other four Generators must retain their own proven cable descriptor, without
# changing the manager's visible selection or trusting a duplicate claim.
route_agent._hmb_shot_manager_enabled = lambda: True
managed_declaration = {"participant_kind": "agent", "enabled": True, **route_identity}
route_agent._hmb_agent_shot_subscriptions = lambda: [dict(managed_declaration)]
agent_route_identity["shot_uuid"] = "40000000-0000-4000-8000-000000000004"
assert route_probe._current_remote_prompt_route()["connected"] is True
assert agent_route_identity["shot_uuid"] != route_identity["shot_uuid"]
route_agent._hmb_agent_shot_subscriptions = lambda: [dict(managed_declaration), dict(managed_declaration)]
assert route_probe._current_remote_prompt_route()["connected"] is False
route_agent._hmb_agent_shot_subscriptions = lambda: [{**managed_declaration, "shot_name": "Stale name"}]
assert route_probe._current_remote_prompt_route()["connected"] is False
del route_agent._hmb_shot_manager_enabled
del route_agent._hmb_agent_shot_subscriptions
agent_route_identity["shot_uuid"] = route_identity["shot_uuid"]

route_probe._hmb_remote_prompt_route = target._seedance_remote_prompt_route_value(
    {
        "connected": True,
        "source_node_name": "HMBAgentLibrary_2",
        "target_node_name": route_probe.name,
    }
)
route_syncs: list[bool] = []
route_probe._sync_seedance_shot_widget = (  # type: ignore[method-assign]
    lambda *, emit_change=False: route_syncs.append(bool(emit_change))
)
assert route_probe._hmb_prepare_remote_prompt_route(route_agent) is True
assert route_probe._hmb_remote_prompt_route["source_node_name"] == route_agent.name
assert (
    route_probe._hmb_remote_prompt_route["previous_source_node_name"]
    == "HMBAgentLibrary_2"
)
assert route_syncs == [True]

# Griptape Reset Node constructs an Agent under a temporary name and then
# renames the same object back. Preserve both proven names so the React Flow
# edge id and aria label may transition independently without exposing a cable.
route_agent.name = "HMBAgentLibrary_3_temp"
assert route_probe._hmb_prepare_remote_prompt_route(route_agent) is True
assert route_probe._hmb_remote_prompt_route["source_node_name"] == route_agent.name
assert (
    route_probe._hmb_remote_prompt_route["previous_source_node_name"]
    == "HMBAgentLibrary_3"
)
route_probe.get_parameter_value = lambda _name: False  # type: ignore[method-assign]
route_probe._hmb_shot_routing_status({
    "schema": "hmb-shot-routing-status",
    "version": 1,
    "ok": True,
    "code": "ready",
    "details": "",
})
assert route_probe._hmb_remote_prompt_route["source_node_name"] == route_agent.name
assert (
    route_probe._hmb_remote_prompt_route["previous_source_node_name"]
    == "HMBAgentLibrary_3"
)
route_agent.name = "HMBAgentLibrary_3"
route_probe._hmb_shot_routing_status({
    "schema": "hmb-shot-routing-status",
    "version": 1,
    "ok": True,
    "code": "ready",
    "details": "",
})
assert route_probe._hmb_remote_prompt_route["source_node_name"] == route_agent.name
assert (
    route_probe._hmb_remote_prompt_route["previous_source_node_name"]
    == "HMBAgentLibrary_3_temp"
)

# Resetting the Seedance target uses the same old -> temp -> final rename
# sequence. Preserve the independently proven target names without weakening
# the exact public Agent.output -> Seedance.prompt authority contract.
final_target_name = route_probe.name
route_probe.name = f"{final_target_name}_temp"
assert route_probe._hmb_prepare_remote_prompt_route(route_agent) is True
assert route_probe._hmb_remote_prompt_route["target_node_name"] == route_probe.name
assert (
    route_probe._hmb_remote_prompt_route["previous_target_node_name"]
    == final_target_name
)
route_probe.name = final_target_name
route_probe._hmb_shot_routing_status({
    "schema": "hmb-shot-routing-status",
    "version": 1,
    "ok": True,
    "code": "ready",
    "details": "",
})
assert route_probe._hmb_remote_prompt_route["target_node_name"] == final_target_name
assert (
    route_probe._hmb_remote_prompt_route["previous_target_node_name"]
    == f"{final_target_name}_temp"
)

# A momentary lookup gap during the ready reset transition keeps the pre-armed
# alias descriptor; a failure/Only status remains free to clear it.
route_probe._manual_agent_prompt_source = (  # type: ignore[method-assign]
    lambda: (_ for _ in ()).throw(RuntimeError("reset transition"))
)
before_lookup_gap = dict(route_probe._hmb_remote_prompt_route)
route_probe._hmb_shot_routing_status({
    "schema": "hmb-shot-routing-status",
    "version": 1,
    "ok": True,
    "code": "ready",
    "details": "",
})
assert route_probe._hmb_remote_prompt_route == before_lookup_gap

# A standalone VideoPicker publishes its local Shot 1 through a private,
# media-free catalog and a matching atomic snapshot.  This is the authority used
# by the video + prompt mode when no ImageAsset node exists.
standalone_picker = object.__new__(picker_target.HMBVideoPickerLibrary)
standalone_state = picker_target._default_widget_state()
standalone_picker._picker_state = lambda: deepcopy(standalone_state)  # type: ignore[method-assign]
standalone_picker._hmb_picker_publisher_uuid = "55555555-5555-4555-8555-555555555555"
standalone_picker._hmb_shot_route_status = {}
standalone_picker._hmb_shot_snapshot_identity = ""
standalone_picker._hmb_shot_snapshot_generation = 0
picker_subscription = standalone_picker._hmb_shot_channel_subscription()
assert picker_subscription["enabled"] is True
assert picker_subscription["participant_kind"] == "video_picker"
assert picker_subscription["shot_number"] == 1
standalone_catalog = standalone_picker._hmb_standalone_shot_routing_catalog()
assert standalone_catalog["channel_uuid"] == picker_subscription["channel_uuid"]
assert [item["number"] for item in standalone_catalog["shots"]] == [1]
standalone_snapshot = standalone_picker._hmb_shot_routing_snapshot(
    picker_subscription["channel_uuid"]
)
assert standalone_snapshot["channel_uuid"] == picker_subscription["channel_uuid"]
assert standalone_snapshot["shots"][0]["shot_uuid"] == picker_subscription["shot_uuid"]
assert standalone_snapshot["shots"][0]["selected_source_uids"] == []


class Participant:
    def __init__(self, kind: str) -> None:
        self.kind = kind
        self._hmb_node_deleted = False

    def _hmb_shot_channel_subscription(self) -> dict[str, Any]:
        return {
            "participant_kind": self.kind,
            "enabled": True,
            "channel_uuid": CHANNEL,
            "shot_uuid": SHOT,
            "shot_number": 2,
            "shot_name": "Second Shot",
        }


catalog_probe = object.__new__(target.HMBSeedanceGeneration)
catalog_probe._hmb_other_seedance_shot_claims = lambda _channel: set()  # type: ignore[method-assign]
catalog_probe._shot_identity = lambda: {  # type: ignore[method-assign]
    "channel_uuid": "",
    "shot_uuid": "",
}
catalog_value = {
    "channel_uuid": CHANNEL,
    "shots": [{"shot_uuid": SHOT, "number": 2, "name": "Second Shot"}],
}
original_same_flow = target._shot_routing._same_flow_nodes
try:
    for kinds in (
        ("image_asset",),
        ("video_picker",),
        ("image_asset", "video_picker"),
    ):
        target._shot_routing._same_flow_nodes = lambda _node, kinds=kinds: (
            "flow",
            [Participant(kind) for kind in kinds],
        )
        assert catalog_probe._hmb_available_seedance_shot_catalog(catalog_value)
    target._shot_routing._same_flow_nodes = lambda _node: (
        "flow",
        [Participant("image_asset"), Participant("image_asset")],
    )
    assert catalog_probe._hmb_available_seedance_shot_catalog(catalog_value) == {}
finally:
    target._shot_routing._same_flow_nodes = original_same_flow

analysis = {"source_kind": "video", "items": [
    {"category": "effect_timing", "observation": "Synthetic pulse at source 0.25 seconds"},
]}
analysis_lookups = []


def get_analysis(**scope):
    analysis_lookups.append(scope)
    return deepcopy(analysis)


analysis_agent = type("AnalysisAgentFixture", (), {})()
analysis_agent._hmb_reference_analysis_for = get_analysis
analysis_node = generator(image, picker, agent_source=analysis_agent)
analysis_node._hmb_preflight_kind = lambda node: "HMBAgentLibrary" if node is analysis_agent else ""
analysis_input = analysis_node._resolve_exact_shot_generation_inputs({
    **valid_params(prompt="Keep original directions"), "_hmb_reference_analysis": analysis})
assert analysis_lookups == []
assert analysis_input["prompt"] == "Keep original directions"
assert "_hmb_reference_analysis" not in analysis_input
analysis_input["reference_images"] = ["https://media.example/image-2.png", "https://media.example/image-1.png"]
analysis_input["video_references"] = ["https://media.example/motion.mp4"]
stale_analysis = {**analysis_input, "_hmb_reference_analysis": analysis}
assert (analysis_node._managed_agent_input_fingerprint(analysis_input)
        == analysis_node._managed_agent_input_fingerprint(stale_analysis))
assert "Synthetic pulse" not in analysis_node._build_broker_payload(stale_analysis)["prompt"]

analysis_image = "https://media.example/image-2.png"
analysis_image_source = Source("image_asset", snapshot(kind="image_asset", selected=["image-b", "image-a"],
    media={"image-a": "https://media.example/image-1.png", "image-b": analysis_image}))
analysis_node = generator(analysis_image_source, None, agent_source=analysis_agent)
analysis_node._hmb_preflight_kind = lambda node: "HMBAgentLibrary" if node is analysis_agent else ""
analysis_agent._hmb_reference_analysis_owner = lambda **scope: types.SimpleNamespace(
    _hmb_analysis_excluded_media_for=lambda **exact: {
        "images": [analysis_image], "videos": []} if exact == scope else {})
analysis_agent._hmb_reference_analysis_originals_for = lambda **_scope: []
filtered = analysis_node._resolve_exact_shot_generation_inputs(valid_params(prompt="Keep @image2"))
assert filtered["reference_images"] == ["https://media.example/image-1.png"]
assert filtered["_hmb_analysis_media_bindings"] == [
    {"shot_reference": "@image1", "provider_reference": None},
    {"shot_reference": "@image2", "provider_reference": "@image1"},
]
assert "Keep @image2" in analysis_node._build_broker_payload(filtered)["prompt"]
analysis_agent._hmb_reference_analysis_originals_for = lambda **_scope: [{
    "kind": "image", "path": analysis_image, "shot_reference": "@image1"}]
with_original = analysis_node._resolve_exact_shot_generation_inputs(filtered)
assert with_original["reference_images"] == [analysis_image, "https://media.example/image-1.png"]
assert "_hmb_analysis_media_bindings" not in with_original
assert "_hmb_reference_analysis" not in with_original
analysis_agent._hmb_reference_analysis_originals_for = lambda **_scope: [{
    "kind": "image", "path": "https://media.example/direct.png", "shot_reference": "@analysis_original"}]
with_direct = analysis_node._resolve_exact_shot_generation_inputs(filtered)
assert with_direct["reference_images"] == ["https://media.example/image-1.png", "https://media.example/direct.png"]
assert {"shot_reference": "@analysis_original", "provider_reference": "@image2"} in with_direct["_hmb_analysis_media_bindings"]
analysis_agent._hmb_reference_analysis_originals_for = lambda **_scope: []
analysis_agent._hmb_reference_analysis_owner = lambda **_scope: types.SimpleNamespace(
    _hmb_analysis_excluded_media_for=lambda **_exact: {"images": [analysis_image, "https://media.example/image-1.png"]})
text_only = analysis_node._resolve_exact_shot_generation_inputs(valid_params(prompt="Text direction"))
assert text_only["task"] == TASK_TEXT_ONLY and text_only["reference_images"] == []

# Results Only withholds every Analysis-typed original. By default all of
# them can accompany the exact Shot, with ordinary sound positions preserved.
analysis_video = "https://media.example/analysis.mp4"
ordinary_video = "https://media.example/ordinary.mp4"
analysis_video_source = Source("video_picker", snapshot(kind="video_picker",
    selected=["analysis-video", "ordinary-video"], media={"analysis-video": analysis_video, "ordinary-video": ordinary_video}))
mixed_analysis_node = generator(analysis_image_source, analysis_video_source, agent_source=analysis_agent)
mixed_analysis_node._hmb_preflight_kind = analysis_node._hmb_preflight_kind
analysis_agent._hmb_reference_analysis_owner = lambda **scope: types.SimpleNamespace(
    _hmb_analysis_excluded_media_for=lambda **exact: {"images": [analysis_image], "videos": [analysis_video]}
    if exact == scope else {})
ordinary_audio = "https://media.example/ordinary.wav"
analysis_audio = ["https://media.example/analysis-a.wav", "https://media.example/analysis-b.mp3"]
ordinary_sound_tracks = [{"path": ordinary_audio, "purpose": "both"},
    {"path": "https://media.example/mix-only.wav", "purpose": "mix"}]
mixed_analysis_node._resolve_exact_shot_sound = lambda _scope, _params: (
    {"captured": True}, deepcopy(ordinary_sound_tracks), {"kind": "exact_prompt_document"})
originals = [
    {"kind": "image", "path": analysis_image, "shot_reference": "@image1"},
    {"kind": "video", "path": analysis_video, "shot_reference": "@video1"},
    *[{"kind": "audio", "path": path, "shot_reference": f"@analysis_original_audio_{index}"}
      for index, path in enumerate([ordinary_audio, *analysis_audio, analysis_audio[0]], 1)],
]
original_lookups = []


def read_originals(**scope):
    original_lookups.append(scope)
    return deepcopy(originals)


analysis_agent._hmb_reference_analysis_originals_for = read_originals
mixed_params = valid_params(prompt="Keep @image2, @video2 and the recorded audio direction")
all_media = mixed_analysis_node._resolve_exact_shot_generation_inputs(mixed_params)
assert original_lookups == [{"channel_uuid": CHANNEL, "shot_uuid": SHOT}]
assert all_media["reference_images"] == [analysis_image, "https://media.example/image-1.png"]
assert all_media["video_references"] == [analysis_video, ordinary_video]
assert all_media["reference_audio"] == [ordinary_audio, *analysis_audio]
assert all_media["_hmb_sound_tracks"] == ordinary_sound_tracks
assert all_media["_hmb_analysis_media_bindings"] == [
    {"shot_reference": f"@analysis_original_audio_{index}", "provider_reference": f"@audio{slot}"}
    for index, slot in enumerate((1, 2, 3, 2), 1)
]
mixed_payload = mixed_analysis_node._build_broker_payload(all_media)
assert mixed_payload["audio_urls"] == [ordinary_audio, *analysis_audio]
assert mixed_payload["video_urls"] == [analysis_video, ordinary_video]
assert all_media["_hmb_analysis_video_references"] == [
    {"shot_reference": "@video1", "provider_reference": "@video1", "usage": "analysis_reference"}]
assert "HMB ANALYSIS VIDEO REFERENCES" in mixed_payload["prompt"]
assert '"usage":"analysis_reference"' in mixed_payload["prompt"]
assert mixed_payload["prompt"].startswith(mixed_params["prompt"])
assert "@analysis_original_audio_4" in mixed_payload["prompt"]

originals.append({"kind": "audio", "path": "https://media.example/over-limit.wav",
    "shot_reference": "@analysis_original_audio_5"})
try:
    mixed_analysis_node._resolve_exact_shot_generation_inputs(mixed_params)
    raise AssertionError("all Analysis originals must be counted against the model's audio limit")
except ValueError as exc:
    assert "4 reference audio tracks" in str(exc) and "at most 3" in str(exc)

def forbidden_original_read(**_scope):
    raise AssertionError("Results Only should not load analysis originals")


analysis_agent._hmb_reference_analysis_originals_for = forbidden_original_read
analysis_agent._hmb_reference_analysis_results_only_for = lambda **scope: scope == {
    "channel_uuid": CHANNEL, "shot_uuid": SHOT}
results_only = mixed_analysis_node._resolve_exact_shot_generation_inputs(mixed_params)
assert "_hmb_analysis_video_references" not in results_only
assert results_only["reference_images"] == ["https://media.example/image-1.png"]
assert results_only["video_references"] == [ordinary_video]
assert results_only["reference_audio"] == [ordinary_audio]
assert results_only["_hmb_sound_tracks"] == ordinary_sound_tracks
assert all(row["provider_reference"] is None or row["shot_reference"] in {"@image2", "@video2"}
    for row in results_only["_hmb_analysis_media_bindings"])
assert mixed_analysis_node._managed_agent_input_fingerprint(results_only) != mixed_analysis_node._managed_agent_input_fingerprint(all_media)

# An explicitly omitted Analysis-only audio source allows text-only input.
# An ordinary empty 2.5 reference task still requires reference media.
empty_image_source = Source("image_asset", snapshot(kind="image_asset", selected=[], media={}))
audio_results_node = generator(empty_image_source, None, agent_source=analysis_agent)
audio_results_node._hmb_preflight_kind = mixed_analysis_node._hmb_preflight_kind
analysis_agent._hmb_reference_analysis_owner = lambda **scope: types.SimpleNamespace(
    _hmb_analysis_excluded_media_for=lambda **exact: {"audio": analysis_audio} if exact == scope else {})
audio_results_params = {**valid_params(prompt="Describe the observed audio timing"),
    "model_id": target.SEEDANCE_2_5_MODEL_ID, "output_format": "mov"}
audio_results = audio_results_node._resolve_exact_shot_generation_inputs(audio_results_params)
assert audio_results["task"] == TASK_TEXT_ONLY and audio_results["reference_audio"] == []
audio_results_node._validate_parameters(audio_results)
analysis_agent._hmb_reference_analysis_owner = lambda **_scope: types.SimpleNamespace(
    _hmb_analysis_excluded_media_for=lambda **_exact: {"audio": []})
empty_ordinary = audio_results_node._resolve_exact_shot_generation_inputs(audio_results_params)
assert empty_ordinary["task"] == TASK_REFERENCE_TO_VIDEO
try:
    audio_results_node._validate_parameters(empty_ordinary)
    raise AssertionError("Results Only must not authorize unrelated empty reference tasks")
except ValueError as exc:
    assert "requires at least one reference" in str(exc)

print(
    "HMB Seedance direct Shot source regression: PASS "
    "(Only, image-only, video-only, combined, exact direct Shot media)"
)
