from __future__ import annotations

import copy
import importlib.util
import os
import stat
from pathlib import Path, PureWindowsPath
import sys
import tempfile
import threading
from types import ModuleType, SimpleNamespace
from urllib.parse import unquote, urlparse
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "HMBVideoPickerLibrary.py"
SPEC = importlib.util.spec_from_file_location(
    "hmb_video_picker_server_media_reload_regression",
    TARGET,
)
assert SPEC is not None and SPEC.loader is not None
picker = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = picker
SPEC.loader.exec_module(picker)


class FakeReadablePath:
    """Filesystem-free path double for a readable UNC video."""

    def __init__(self, value: str, mtime_ns: int = 1787558400000000000):
        self.value = value
        self.mtime_ns = mtime_ns

    def __str__(self) -> str:
        return self.value

    def resolve(self):
        return self

    def is_file(self) -> bool:
        return True

    def stat(self):
        return SimpleNamespace(st_mtime_ns=self.mtime_ns, st_mode=stat.S_IFREG)


class FakeStaticFilesManager:
    static_server_base_url = "http://127.0.0.1:9777"


class FakeGriptapeNodes:
    @staticmethod
    def StaticFilesManager():
        return FakeStaticFilesManager()


module_names = (
    "griptape_nodes",
    "griptape_nodes.retained_mode",
    "griptape_nodes.retained_mode.griptape_nodes",
)
baseline_modules = {name: sys.modules.get(name) for name in module_names}
original_external_media_url = picker._external_media_url


def external_media_url_with_fake_server(path, *, already_resolved=False) -> str:
    """Inject only the static manager for the duration of one URL build."""

    saved_modules = {name: sys.modules.get(name) for name in module_names}
    package = ModuleType(module_names[0])
    package.__path__ = []
    retained = ModuleType(module_names[1])
    retained.__path__ = []
    leaf = ModuleType(module_names[2])
    leaf.GriptapeNodes = FakeGriptapeNodes
    previous_os_name = picker.os.name
    try:
        sys.modules[module_names[0]] = package
        sys.modules[module_names[1]] = retained
        sys.modules[module_names[2]] = leaf
        # Exercise the Windows-only UNC branch even in portable CI. The path
        # double prevents pathlib from touching a network or local filesystem.
        picker.os.name = "nt"
        return original_external_media_url(path, already_resolved=already_resolved)
    finally:
        picker.os.name = previous_os_name
        for name, saved in saved_modules.items():
            if saved is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = saved


def external_route_parameter(url: str) -> str:
    path = urlparse(url).path
    assert "/external/" in path
    return unquote(path.split("/external/", 1)[1])


with (
    patch.object(picker, "Path", PureWindowsPath),
    patch.object(picker.os, "name", "nt"),
    patch.object(picker, "_resolve_picker_read_path", side_effect=lambda path: path),
):
    for reference, expected in (
        ("file://fixture-host/Animation/Take%20%231.mov", r"\\fixture-host\Animation\Take #1.mov"),
        ("file://192.168.200.19/v/projects/Show/Take%20%231.mov", r"\\192.168.200.19\v\projects\Show\Take #1.mov"),
        ("file:///P:/projects/Show/Take%20%231.mov", r"P:\projects\Show\Take #1.mov"),
        ("file://localhost/C:/Video/Take%20%231.mov", r"C:\Video\Take #1.mov"),
    ):
        authored = picker._norm_path(reference)
        assert authored.is_absolute() and authored == PureWindowsPath(expected)


with patch.object(Path, "resolve", side_effect=AssertionError("Retained state must normalize without file I/O")):
    restored = picker._normalize_video_items([{
        "video_uid": "mapped-video",
        "video_path": r"\\192.168.200.19\v\projects\Show\Take #1.mov",
        "project_video_path": "file://192.168.200.19/v/projects/Show/Take%20%231.mov",
        "import_source_path": "P:/projects/Show/Original.mov",
        "video_url": "https://fixture.invalid/video.mov",
    }, {
        "video_uid": "external-video",
        "video_path": r"\\fixture-host\Animation\Take #1.mov",
        "project_video_path": "{project_dir}/staticfiles/Take #1.mov",
    }], 2)
assert restored[0]["video_uid"] == restored[0]["source_uid"] == "mapped-video"
assert restored[0]["video_path"] == restored[0]["project_video_path"] == "P:/projects/Show/Take #1.mov"
assert restored[0]["import_source_path"] == "P:/projects/Show/Original.mov"
assert restored[0]["video_url"] == "https://fixture.invalid/video.mov"
assert restored[1]["video_path"] == r"\\fixture-host\Animation\Take #1.mov"
assert restored[1]["project_video_path"] == "{project_dir}/staticfiles/Take #1.mov"
assert "import_source_path" not in restored[1]

if os.name == "nt":
    drive = Path("P:/")
    selected = drive / "projects/Show/Take #1.mov"
    unc = Path("//mapped-host/media")

    def resolve_mapped_video(path: Path, *, strict: bool = False) -> Path:
        if path == drive:
            assert strict
            return unc
        assert path == selected
        return unc / path.relative_to(drive)

    with (
        patch.object(Path, "resolve", resolve_mapped_video),
        patch.object(picker, "_picker_project_macro", side_effect=ImportError("Mock unavailable host mapping")),
    ):
        artifact, saved_path = picker._copy_video_to_griptape_project(SimpleNamespace(), selected, 1)
        assert Path(saved_path) == selected
        assert Path(str(getattr(artifact, "value", artifact))) == selected


server_scene = r"\\SERVER\Animation\show\shot_010\scene.ma"
server_color = r"\\SERVER\Animation\show\shot_010\scene\color.mp4"
server_original = r"\\SERVER\Animation\show\shot_010\scene\original.mp4"

try:
    # Maya LOAD accepts a lexical UNC scene without probing it in the retained
    # state parser. READ performs the later existence/permission check.
    assert picker._maya_scene_path_text(server_scene) == server_scene

    # Griptape 0.95.1 reconstructs the route parameter with Path(file_path).
    # The encoded value must therefore decode to a two-backslash UNC authority,
    # not a one-backslash current-drive rooted path.
    immediate_color_url = external_media_url_with_fake_server(
        FakeReadablePath(server_color)
    )
    decoded_color = external_route_parameter(immediate_color_url)
    assert decoded_color == server_color
    assert PureWindowsPath(decoded_color).is_absolute()
    assert PureWindowsPath(decoded_color).anchor == "\\\\SERVER\\Animation\\"
    assert "%5c%5cserver" in immediate_color_url.lower()

    with tempfile.TemporaryDirectory(prefix="hmb-picker-server-reload-") as temporary:
        project_copy = Path(temporary) / "project-color.mp4"
        project_copy.write_bytes(b"\x00\x00\x00\x18ftypmp42project-color")
        project_macro = "{inputs}/picker/project-color.mp4"

        state = picker._default_widget_state()
        state = picker._append_video_asset(
            state,
            {
                "video_uid": "server-color",
                "source_uid": "server-color",
                "label": "Server Color",
                "generation_role": "mask",
                "video_path": server_color,
                "project_video_path": project_macro,
                "video_url": "http://127.0.0.1:8124/external/stale-color.mp4",
            },
            # This fixture verifies saved URL hydration, not poster decoding.
            # Preserve the lexical UNC record without asking the thumbnail
            # resolver to stat a real share before the controlled resolver
            # below is installed. Poster recovery has separate regressions.
            defer_thumbnail=True,
        )
        state.update(
            {
                "original_video_path": server_original,
                "original_video_url": (
                    "http://127.0.0.1:8124/external/stale-original.mp4"
                ),
                "original_preview_enabled": True,
            }
        )

        probes: list[str] = []
        original_resolver = picker._resolve_readable_video_reference
        original_request = picker._request_parameter_value
        picker._external_media_url = external_media_url_with_fake_server

        def resolve_without_network(value, **_kwargs):
            reference = str(value)
            probes.append(reference)
            if reference == project_macro:
                return project_copy
            if reference == server_original:
                return FakeReadablePath(server_original, 1787558400000000001)
            raise AssertionError(
                "Saved reload ignored the readable project copy and probed "
                f"an unnecessary server reference: {reference}"
            )

        picker._resolve_readable_video_reference = resolve_without_network
        picker._request_parameter_value = lambda *_args, **_kwargs: True
        # Bypass host registration while retaining the real bundled DataNode
        # class and the production hydration implementation. Constructing an
        # unregistered Griptape node would boot the whole desktop Engine and
        # make this filesystem contract depend on the user's global config.
        restored = object.__new__(picker.HMBVideoPickerLibrary)
        restored.name = "server_media_reload"
        restored.parameter_values = {}
        restored.metadata = {}
        restored._hmb_node_deleted = False
        restored._hmb_lifecycle_generation = 1
        restored._hmb_runtime_instance_id = "server-media-reload-runtime"
        restored._hmb_picker_publisher_uuid = "server-media-reload-publisher"
        restored._hmb_serialized_maya_scene_path = ""
        restored._hmb_state_revision = 0
        restored._hmb_named_read_count = 0
        restored._hmb_read_queue_running = False
        restored._hmb_read_requests = {}
        restored._hmb_authoritative_state = None
        restored._hmb_latest_widget_state = None
        restored._hmb_state_write_lock = threading.RLock()
        restored._hmb_state_sync_local = threading.local()
        restored.get_parameter_value = (
            lambda name: restored.parameter_values.get(name)
        )
        restored._store_initial_parameter_value(
            picker.WIDGET_STATE_PARAMETER,
            copy.deepcopy(state),
        )
        restored._ensure_parameters = lambda: None
        restored._sync_outputs_from_state = lambda _state: None
        try:
            restored._restore_dynamic_state(adopt_serialized=True)
        finally:
            picker._resolve_readable_video_reference = original_resolver
            picker._request_parameter_value = original_request
            picker._external_media_url = original_external_media_url

        hydrated = restored._picker_state()
        hydrated_video = next(
            item
            for item in hydrated["videos"]
            if item.get("video_uid") == "server-color"
        )
        assert probes == [project_macro, server_original]
        # Generated catalog media retains the project macro as its durable
        # authority and refreshes playback from the verified project copy.
        assert hydrated_video["project_video_path"] == project_macro
        assert project_copy.name in hydrated_video["video_url"]
        assert "stale-color" not in hydrated_video["video_url"]
        stored = restored.parameter_values[picker.WIDGET_STATE_PARAMETER]
        assert stored["picker_read_busy"] is False
        stored_video = stored["videos"][0]
        assert stored_video["video_url"] == hydrated_video["video_url"]

        # Original Preview lives outside the card catalog until appended, so
        # its process-local URL must be refreshed independently on hydration.
        assert hydrated["original_preview_enabled"] is True
        assert "stale-original" not in hydrated["original_video_url"]
        decoded_original = external_route_parameter(
            hydrated["original_video_url"]
        )
        assert decoded_original == server_original
        assert PureWindowsPath(decoded_original).is_absolute()
finally:
    for name, saved in baseline_modules.items():
        if saved is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = saved


legacy_shot = "D:/projects/superwings12/pipelines/shot/ai_shot_D/e202s059c001__/source"
current_shot = "P:/projects/superwings12/pipelines/shot/ai_shot/e202s059c001__/source"
legacy_state = picker._default_widget_state()
names = ("e202s059c001__ID.mp4", "e202s059c001__.mp4")
for index, name in enumerate(names, 1):
    legacy_state = picker._append_video_asset(legacy_state, {
        "video_uid": f"saved-{index}",
        "label": name,
        "video_path": f"{legacy_shot}/{name}",
        "import_source_path": f"{legacy_shot}/{name}",
        "project_video_path": f"{{inputs}}/videos/{name}",
        "video_url": f"http://localhost:8124/external/C:/old-workstation/inputs/videos/{name}",
    }, defer_thumbnail=True)
for index, item in enumerate(legacy_state["videos"], 1):
    item.update(selected=True, selection_order=index)
before = picker._parse_state(legacy_state)

expected_sources = [f"{current_shot}/{name}" for name in names]


def resolve_project_original(value, **_kwargs):
    return Path(value) if value in expected_sources else None


with (
    patch.object(picker, "_resolve_readable_video_reference", side_effect=resolve_project_original),
    patch.object(picker, "_external_media_url", side_effect=lambda path, *, already_resolved=False: f"http://localhost:9777/external/{path.as_posix()}"),
):
    # The output accepted during hydration must be the same source as the player.
    payload, ready_media = picker._build_synchronized_video_outputs(before, enforce_media_availability=True)
    assert payload["media_ready"] and ready_media == expected_sources
    restored_state, changed = picker._refresh_saved_video_media_urls(before)
    assert changed and restored_state["saved_video_restore_count"] == 2
    for original, restored_item, source in zip(before["videos"], restored_state["videos"], expected_sources, strict=True):
        for field in ("video_uid", "picker_shot_uuid", "selected", "selection_order"):
            assert original.get(field) == restored_item.get(field)
        assert restored_item["video_path"] == restored_item["import_source_path"] == source
        assert restored_item["project_video_path"] == ""
        assert external_route_parameter(restored_item["video_url"]) == source
    payload, ready_media = picker._build_synchronized_video_outputs(restored_state, enforce_media_availability=True)
    assert payload["media_ready"] and ready_media == expected_sources

with patch.object(picker, "_resolve_readable_video_reference", return_value=None):
    unavailable_state, _changed = picker._refresh_saved_video_media_urls(before)
    assert unavailable_state["saved_video_restore_count"] == 0
    assert [item["video_uid"] for item in unavailable_state["videos"]] == ["saved-1", "saved-2"]
    assert all(not item["video_url"] for item in unavailable_state["videos"])
    assert all(item["video_path"].startswith("D:/") for item in unavailable_state["videos"])

other_drive = f"E:/{legacy_shot[3:].replace('ai_shot_D', 'ai_shot_E')}/same.mp4"
other_source = {"import_source_path": other_drive}
paths = picker._saved_shot_source_paths(other_source)
assert paths == (other_drive, f"{current_shot}/same.mp4")
with patch.object(picker, "_resolve_readable_video_reference", return_value=Path(other_drive)) as resolver:
    assert picker._read_saved_shot_source(paths) == (other_drive, Path(other_drive))
    resolver.assert_called_once_with(other_drive, probe_cache=None)
with patch.object(picker, "_resolve_readable_video_reference", return_value=None) as resolver:
    assert picker._read_saved_shot_source(paths) == ("", None)
    assert [call.args[0] for call in resolver.call_args_list] == list(paths)
assert picker._saved_shot_source_paths({"video_path": legacy_shot + "/../same.mp4"}) == ()


print("HMB VideoPicker server media URL + saved reload regression: PASS")
