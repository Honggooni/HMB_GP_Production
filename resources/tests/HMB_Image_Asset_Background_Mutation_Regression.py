from __future__ import annotations

from copy import deepcopy
import importlib.util
import inspect
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hmb_image_asset_detached_fixture import initialize_detached_image_asset

ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "HMBImageAssetLibrary.py"
spec = importlib.util.spec_from_file_location(
    "hmb_image_asset_background_mutation_regression",
    MODULE_PATH,
)
assert spec is not None and spec.loader is not None
asset_library = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = asset_library
spec.loader.exec_module(asset_library)


def asset_row(*, registered: bool = False) -> dict:
    return {
        "asset_library_id": "library:slow-registration",
        "source_uid": "project:library:slow-registration",
        "source_kind": "project",
        "relative_path": "Character/Hero.png",
        "path": "C:/catalog/ProjectA/Character/Hero.png",
        "extension": ".png",
        "asset_id": "Hero",
        "image_name": "Hero",
        "registered": registered,
        "selected": False,
        "selection_order": 0,
        "source_type": "Character Appearance" if registered else "",
        "custom_source_type": "",
        "scope_candidate": "Full body / full appearance" if registered else "",
        "color_pick_candidates": [],
        "width": 1,
        "height": 1,
    }


def registration_state() -> tuple[dict, dict]:
    state = asset_library._default_state()
    state.update(
        {
            "catalog_root": "C:/catalog",
            "projects": [
                {
                    "project_id": "ProjectA",
                    "project_uid": "project-a-uid",
                    "name": "ProjectA",
                    "label": "ProjectA",
                    "path": "C:/catalog/ProjectA",
                }
            ],
            "project_root": "C:/catalog/ProjectA",
            "project_id": "ProjectA",
            "project_uid": "project-a-uid",
            "assets": [asset_row()],
        }
    )
    request = {
        "request_id": "slow-registration-request",
        "project_uid": "project-a-uid",
        "asset_library_id": "library:slow-registration",
        "source_kind": "project",
        "source_uid": "project:library:slow-registration",
        "relative_path": "Character/Hero.png",
        "target_folder": "",
        "image_name": "Hero",
        "asset_id": "Hero",
        "source_type": "Character Appearance",
        "custom_source_type": "",
        "scope_candidate": "Full body / full appearance",
    }
    state["asset_registration_request"] = request
    return asset_library._normalize_state(state), request


def fake_node(initial_state: dict):
    node = object.__new__(asset_library.HMBImageAssetLibrary)
    node.name = "ImageAssetBackgroundFixture"
    live = {"state": initialize_detached_image_asset(node, asset_library, state=initial_state)}
    published = []
    node._hmb_manifest_poll_received = False
    node._hmb_manifest_poll_pending = False
    node._hmb_refresh_revision = live["state"]["refresh_revision"]
    node._hmb_import_media_by_uid = {}
    node._hmb_import_revision = 0
    node._scan_owner_is_current = lambda: True
    node._replace_import_media = lambda _media: None
    node.get_parameter_value = lambda _name: []
    node._current_state = lambda: live["state"]

    def publish(value):
        normalized = asset_library._normalize_state(value)
        node._accept_normalized_widget_state_baseline(normalized)
        live["state"] = normalized
        published.append(normalized)
        return normalized

    node._publish_state = publish
    return node, live, published


def finish_worker(node, live) -> dict:
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        thread = getattr(node, "_hmb_scan_thread", None)
        if thread is not None:
            thread.join(timeout=0.1)
        if node._consume_pending_catalog_scan_result():
            return live["state"]
        if not getattr(node, "_hmb_scan_pending_key", ""):
            return live["state"]
        time.sleep(0.01)
    raise AssertionError("Background mutation did not finish in five seconds.")


# Constructor/registration callbacks must never perform the first catalog walk
# or lazily construct Griptape's Engine merely to find an event loop.
constructor_source = inspect.getsource(asset_library.HMBImageAssetLibrary.__init__)
scan_scheduler_source = inspect.getsource(
    asset_library.HMBImageAssetLibrary._schedule_catalog_scan
)
assert "self._load_catalog(" not in constructor_source
assert "has_current_engine()" in scan_scheduler_source
assert scan_scheduler_source.index("has_current_engine()") < scan_scheduler_source.index(
    "GriptapeNodes.EventManager()"
)


# Exact post-registration starts one generation from a detached normalized
# snapshot. It must retain the currently visible asset order until that worker
# publishes, and a duplicate callback must not schedule another scan.
initial_base, _ = registration_state()
initial_node, initial_live, _ = fake_node(initial_base)
initial_node._hmb_initial_catalog_scan_pending = True
initial_node._hmb_hydration_adopted = False
initial_node._hmb_initial_catalog_root = "C:/fallback"
initial_node._ensure_scan_runtime_state()
initial_calls = []


def capture_initial_scan(request_key, candidate, scan, **kwargs):
    initial_calls.append((request_key, deepcopy(candidate), scan, kwargs))
    return candidate


initial_node._schedule_catalog_scan = capture_initial_scan
initial_visible_before = deepcopy(initial_live["state"])
initial_node._hmb_post_registration_shot_discovery()
initial_node._hmb_post_registration_shot_discovery()
assert len(initial_calls) == 1
assert initial_calls[0][0] == "initial:c:/catalog"
assert initial_calls[0][1]["assets"] == initial_visible_before["assets"]
assert initial_live["state"] == initial_visible_before
assert initial_node._hmb_initial_catalog_scan_pending is False
assert initial_node._hmb_fresh_registration_scan_key == "initial:c:/catalog"

# Root/saved-state discovery runs outside the scan lock. If a newer explicit
# scan generation starts and finishes in that interval, its pending key can be
# empty again; generation must still prevent the late constructor scan from
# overwriting the newer catalog.
race_base, _ = registration_state()
race_node, race_live, _ = fake_node(race_base)
race_node._hmb_initial_catalog_scan_pending = True
race_node._hmb_initial_catalog_root = "C:/fallback"
race_node._ensure_scan_runtime_state()
race_calls = []
race_state_reads = 0


def current_state_with_newer_generation():
    global race_state_reads
    race_state_reads += 1
    if race_state_reads == 1:
        with race_node._hmb_scan_lock:
            race_node._hmb_scan_generation += 1
    return race_live["state"]


race_node._current_state = current_state_with_newer_generation
race_node._schedule_catalog_scan = lambda *args, **kwargs: race_calls.append(
    (args, kwargs)
)
race_node._hmb_post_registration_shot_discovery()
assert race_calls == []
assert race_node._hmb_scan_generation == 1
assert getattr(race_node, "_hmb_fresh_registration_scan_key", "") == ""

# Only the exact fresh-registration completion adopts constructor state. The
# adoption key is one-shot, so a duplicate/stale completion cannot advertise.
initial_node._publish_completed_catalog_scan(
    initial_visible_before,
    "initial:c:/catalog",
)
assert initial_node._hmb_hydration_adopted is True
assert initial_node._hmb_fresh_registration_scan_key == ""
initial_node._hmb_hydration_adopted = False
initial_node._publish_completed_catalog_scan(
    initial_visible_before,
    "initial:c:/catalog",
)
assert initial_node._hmb_hydration_adopted is False


# A pending acknowledgement is a UI-only publication.  It must not resolve
# media, read manifests through output synchronization, or reconcile the graph.
pending_publish_node = object.__new__(asset_library.HMBImageAssetLibrary)
pending_publish_node.name = "ImageAssetPendingPublishFixture"
initialize_detached_image_asset(pending_publish_node, asset_library)
pending_publish_node._hmb_root_syncing = False
pending_publish_node._hmb_state_syncing = False
pending_publish_node._hmb_refresh_revision = 0
pending_publish_node.get_parameter_value = lambda _name: ""
pending_publish_node._accept_widget_state_baseline = lambda _state: None
pending_publish_node._cache_shot_routing_snapshot = lambda _state: (_ for _ in ()).throw(
    AssertionError("busy publish resolved Shot media")
)
pending_publish_node._sync_output = lambda _state: (_ for _ in ()).throw(
    AssertionError("busy publish rebuilt outputs")
)
pending_publish_node._reconcile_hmb_shot_routing = lambda *_args: (_ for _ in ()).throw(
    AssertionError("busy publish scanned the graph")
)
# The hidden thumbnail bridge has its own compact transport contract and is
# exercised by the staged-loading/performance regressions.  This deliberately
# uninitialized pending-only fixture owns no host UI element, so keep that
# unrelated identity publication inert in both fallback and real-host test
# environments.
pending_publish_node._sync_thumbnail_bridge_identity = lambda _state: None
original_parameter_setter = asset_library._set_parameter_value
asset_library._set_parameter_value = lambda *_args, **_kwargs: None
try:
    pending_publication = pending_publish_node._publish_state(
        {**asset_library._default_state(), "scan_busy": True}
    )
finally:
    asset_library._set_parameter_value = original_parameter_setter
assert pending_publication["scan_busy"] is True


base, request = registration_state()
node, live, published = fake_node(base)
base[asset_library.WIDGET_RUNTIME_LEASE_KEY] = node._hmb_widget_runtime_lease
started = threading.Event()
release = threading.Event()
original_registration = asset_library._apply_asset_registration


def slow_durable_registration(state, request_value, _media):
    assert request_value["request_id"] == request["request_id"]
    started.set()
    if not release.wait(timeout=2.0):
        raise RuntimeError("test worker was executed synchronously")
    result = asset_library._normalize_state(state)
    result["assets"] = [asset_row(registered=True)]
    result["asset_registration_result"] = {
        "request_id": request["request_id"],
        "ok": True,
        "asset_library_id": "library:slow-registration",
        "message": "durable manifest committed",
    }
    return asset_library._normalize_state(result)


asset_library._apply_asset_registration = slow_durable_registration
try:
    before = time.monotonic()
    pending = node._apply_widget_state(base)
    elapsed = time.monotonic() - before
    assert elapsed < 0.5, "Registration callback waited for filesystem work."
    assert started.wait(timeout=1.0)
    assert pending["scan_busy"] is True
    assert pending["asset_registration_request"] == {}
    assert pending["assets"][0]["registered"] is False
    assert pending["asset_registration_result"] == {}
    assert published and published[0]["scan_busy"] is True

    release.set()
    completed = finish_worker(node, live)
    assert completed["scan_busy"] is False
    assert completed["assets"][0]["registered"] is True
    assert completed["asset_registration_result"]["ok"] is True
finally:
    release.set()
    asset_library._apply_asset_registration = original_registration


# Failure acknowledges only the failed intent.  The usable catalog, selection,
# and verification state must remain byte-for-byte equivalent after normalize.
failed_base, _ = registration_state()
failed_base["search"] = "keep this filter"
failed_base = asset_library._normalize_state(failed_base)
failure_snapshot = deepcopy(failed_base)
failure_snapshot["asset_registration_request"] = {}
failure_snapshot = asset_library._normalize_state(failure_snapshot)
failed_node, failed_live, _ = fake_node(failed_base)
failed_base[asset_library.WIDGET_RUNTIME_LEASE_KEY] = failed_node._hmb_widget_runtime_lease


def failed_registration(*_args, **_kwargs):
    raise RuntimeError("simulated durable-write rejection")


asset_library._apply_asset_registration = failed_registration
try:
    failed_pending = failed_node._apply_widget_state(failed_base)
    assert failed_pending["scan_busy"] is True
    failed = finish_worker(failed_node, failed_live)
finally:
    asset_library._apply_asset_registration = original_registration

assert failed["assets"] == failure_snapshot["assets"]
assert failed["project_root"] == failure_snapshot["project_root"]
assert failed["search"] == "keep this filter"
assert failed["asset_registration_result"] == {
    "request_id": request["request_id"],
    "ok": False,
    "asset_library_id": request["asset_library_id"],
    "message": "simulated durable-write rejection",
}
assert failed["error"].endswith("simulated durable-write rejection")


# A live loop can accept a callback and be replaced before executing it. The
# worker must retain the immutable catalog result before enqueueing so the next
# retained-mode callback can finish the exact request instead of leaving the
# node permanently busy.
class DroppingLoop:
    def is_running(self):
        return True

    def is_closed(self):
        return False

    def call_soon_threadsafe(self, *_args, **_kwargs):
        return None


dropped_base, _ = registration_state()
dropped_node, dropped_live, _ = fake_node(dropped_base)
dropped_result = deepcopy(dropped_base)
dropped_result["catalog_root"] = "C:/accepted-dropped"
dropped_loop = DroppingLoop()
original_get_running_loop = asset_library.asyncio.get_running_loop
asset_library.asyncio.get_running_loop = lambda: dropped_loop
try:
    dropped_node._schedule_catalog_scan(
        "dropped-loop-result",
        dropped_base,
        lambda: dropped_result,
        failure_state=dropped_base,
    )
    dropped_thread = dropped_node._hmb_scan_thread
    assert dropped_thread is not None
    dropped_thread.join(timeout=2.0)
    assert not dropped_thread.is_alive()
    assert dropped_node._hmb_scan_pending_result is not None
    assert dropped_node._hmb_scan_pending_key == "dropped-loop-result"
    assert dropped_node._consume_pending_catalog_scan_result() is True
finally:
    asset_library.asyncio.get_running_loop = original_get_running_loop

assert dropped_live["state"]["catalog_root"] == "C:/accepted-dropped"
assert dropped_live["state"]["scan_busy"] is False
assert dropped_node._hmb_scan_pending_result is None
assert dropped_node._hmb_scan_pending_key == ""


# The visible PROJECT_ROOT callback must schedule the generation-owned path,
# never call the synchronous catalog loader directly.
root_node, root_live, _ = fake_node(failure_snapshot)
root_node._hmb_state_syncing = False
root_node._hmb_thumbnail_bridge_syncing = False
root_node._hmb_restoring_widget_state = False
root_node._hmb_root_syncing = False
root_started = threading.Event()
root_release = threading.Event()
original_catalog_loader = asset_library._load_project_catalog


def slow_root_load(root_value, previous):
    root_started.set()
    if not root_release.wait(timeout=2.0):
        raise RuntimeError("root discovery ran synchronously")
    result = asset_library._normalize_state(previous)
    result["catalog_root"] = str(root_value).replace("\\", "/")
    result["projects"] = []
    result["project_root"] = ""
    result["project_id"] = ""
    result["project_uid"] = ""
    result["assets"] = []
    return asset_library._normalize_state(result)


asset_library._load_project_catalog = slow_root_load
try:
    before = time.monotonic()
    root_node.after_value_set(SimpleNamespace(name=asset_library.PROJECT_ROOT_PARAMETER), "C:/new-catalog")
    root_pending = root_live["state"]
    elapsed = time.monotonic() - before
    assert elapsed < 0.5, "PROJECT_ROOT callback waited for discovery."
    assert root_started.wait(timeout=1.0)
    assert root_pending["scan_busy"] is True
    assert root_pending["catalog_root"] == "C:/new-catalog"
    # Old verified rows remain visible but outputs are not restaged while busy.
    assert root_pending["assets"] == failure_snapshot["assets"]
    root_release.set()
    root_completed = finish_worker(root_node, root_live)
    assert root_completed["scan_busy"] is False
    assert root_completed["catalog_root"] == "C:/new-catalog"
    assert root_completed["assets"] == []
finally:
    root_release.set()
    asset_library._load_project_catalog = original_catalog_loader


# Publishing a verified catalog rewrites the displayed legacy alias, even
# though both spellings are already the same effective project location.
root_field = asset_library.PROJECT_ROOT_PARAMETER
widget_field = asset_library.WIDGET_STATE_PARAMETER
picker_node = object.__new__(asset_library.HMBImageAssetLibrary)
initialize_detached_image_asset(picker_node, asset_library, state=asset_library._default_state())
picker_node.parameter_values = {root_field: r"\\192.168.200.19\v\projects"}
picker_node.get_parameter_value = lambda name: picker_node.parameter_values.get(name)
picker_node.set_parameter_value = lambda name, value: picker_node.parameter_values.__setitem__(name, value)
picker_node._sync_thumbnail_bridge_identity = lambda _state: None
with patch.object(asset_library, "_PRODUCTION_PROJECTS_ADDRESS", "P:/projects"):
    picker_node._publish_state({**asset_library._default_state(), "catalog_root": "P:/projects"},
                               preserve_outputs=True, reconcile_graph=False)
    assert picker_node.parameter_values[root_field] == "P:/projects"
    picker_node.parameter_values[root_field] = "D:/chosen-projects"
    assert asset_library._restored_catalog_root(picker_node, "P:/projects") == "D:/chosen-projects"
    picker_node.parameter_values.pop(root_field)
    assert asset_library._restored_catalog_root(picker_node, "P:/projects") == "P:/projects"
    assert widget_field in picker_node.parameter_values


regional_root = "P:/projects/superwings12/Ai_Ct_image_Gwangju"
with patch.object(asset_library, "_PRODUCTION_PROJECTS_ADDRESS", asset_library._PREVIOUS_PROJECTS_ROOT):
    # At the regional office P: can be mapped to a different server. A native
    # picker selection should keep that drive through failure and refresh.
    assert asset_library._project_root_text(regional_root) == regional_root
    root_node.get_parameter_value = lambda name: regional_root if name == root_field else []
    attempts = []

    def regional_load(root, previous):
        attempts.append(root)
        if len(attempts) == 1:
            raise OSError("simulated regional mount delay")
        return {**previous, "catalog_root": root, "error": ""}

    with patch.object(asset_library, "_load_project_catalog", regional_load):
        root_node._schedule_catalog_root_change(regional_root)
        failed = finish_worker(root_node, root_live)
        assert failed["catalog_root"] == regional_root
        assert "regional mount delay" in failed["error"]
        # The widget can still send the previous root with the refresh event.
        stale = {**failed, "catalog_root": asset_library._PREVIOUS_PROJECTS_ROOT,
                 "refresh_revision": root_node._hmb_refresh_revision + 1}
        with patch.object(root_node, "_expand_widget_edit", return_value=stale):
            root_node._apply_widget_state(stale)
        recovered = finish_worker(root_node, root_live)
        assert recovered["catalog_root"] == regional_root and not recovered["error"]
        assert attempts == [regional_root, regional_root]

with TemporaryDirectory(prefix="hmb-regional-project-root-") as directory:
    site = Path(directory) / "projects" / "superwings12" / "Ai_Ct_image_Gwangju"
    (site / "BG").mkdir(parents=True)
    catalog = asset_library._discover_project_catalog(site)
    # Windows runners can expose their temporary root through a short alias.
    assert [(row["project_id"], Path(row["path"])) for row in catalog["projects"]] == [
        ("superwings12", site.resolve(strict=True))
    ]


print(
    "HMB image asset background registration/root mutation + pending/rollback "
    "regression: PASS"
)
