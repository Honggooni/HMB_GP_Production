"""Exact image ownership: missing own media fails, foreign media stays local.

Uses only opaque .invalid URL strings and detached state. No engine, workflow,
filesystem media, provider, network or paid request is used.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
import json
from pathlib import Path
import sys
import time
import threading
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
from _hmb_image_asset_detached_fixture import initialize_detached_image_asset
import HMBImageAssetLibrary as images
import HMBPromptLibrary as prompts


def asset(label, order, path=""):
    return dict(asset_library_id=f"import:{label}", source_uid=f"import:{label}",
        source_kind="user", asset_id=label, image_name=label, path=path,
        selected=True, selection_order=order, import_index=order,
        connected=True, registered=False, media_ref_kind="url" if path else "bytes")


state = images._default_state()
state["assets"] = [asset("a",1,"https://media.invalid/a.png"), asset("missing",2),
    asset("c",3,"https://media.invalid/c.png"), asset("d",4,"https://media.invalid/d.png"),
    asset("e",5,"https://media.invalid/e.png")]
channel = "11111111-1111-4111-8111-111111111111"
members = [["import:c","import:a"], ["import:missing"], [], ["import:d"], ["import:e"]]
shots = [dict(shot_uuid=f"22222222-2222-4222-8222-{number:012d}", number=number,
    name=f"Exact {number}", name_is_custom=True, revision=1, selected_source_uids=uids)
    for number, uids in enumerate(members,1)]
state["shot_routing"].update(channel_uuid=channel, publisher_instance_uuid="33333333-3333-4333-8333-333333333333",
    generation=10, active_shot_uuid=shots[0]["shot_uuid"], shots=shots)
state = images._normalize_state(state)
node = images.HMBImageAssetLibrary.__new__(images.HMBImageAssetLibrary)
node._current_state = lambda: deepcopy(state)
node._hmb_import_media_by_uid = {}
node._hmb_resolution_cache = OrderedDict()
baseline = json.dumps(state,sort_keys=True)


def exact(number, *, cached_only=False):
    result = node._hmb_shot_routing_snapshot_for(channel_uuid=channel,
        shot_uuid=shots[number-1]["shot_uuid"], cached_only=cached_only)
    prompts._validate_shot_routing_snapshot(result, expected_channel_uuid=channel)
    assert result["shots"][0]["selected_source_uids"] == members[number-1]
    assert [row["source_uid"] for row in result["ordered_assets"]] == members[number-1]
    assert list(result["media_by_source_uid"]) == members[number-1]
    return result


with mock.patch.object(images,"_resolved_media_value", wraps=images._resolved_media_value) as resolve:
    first = exact(1)
    assert [call.args[0] for call in resolve.call_args_list] == ["https://media.invalid/c.png", "https://media.invalid/a.png"]
    resolve.reset_mock()
    cached = exact(1,cached_only=True)
    assert cached == first
    resolve.assert_not_called()
    empty = exact(3,cached_only=True)
    assert empty["ordered_assets"] == [] and empty["media_by_source_uid"] == {}
    resolve.assert_not_called()
    try:
        exact(2,cached_only=True)
    except images._ImageAssetSelectionPreparing:
        pass
    else:
        raise AssertionError("Unknown selected media was accepted by a cache-only read")
    resolve.assert_not_called()
    try:
        exact(2)
    except ValueError as exc:
        assert "import:missing" in str(exc)
        assert not getattr(exc,"hmb_image_asset_selection_preparing",False)
    else:
        raise AssertionError("Missing owned image became an empty/partial successful snapshot")
    # A known negative cache is a concrete failure, never another preparation
    # cycle or a successful empty image list.
    try:
        exact(2,cached_only=True)
    except ValueError as exc:
        assert "import:missing" in str(exc)
    else:
        raise AssertionError("Known missing image was accepted by cached read")
    exact(4);exact(5)

assert json.dumps(state,sort_keys=True) == baseline
scope = {"channel_uuid":channel, "shot_uuid":shots[0]["shot_uuid"]}
view = images._hmb_shot_routing.source_shot_status_fields
assert scope not in view(node,state)["verified_shots"]
with images._hmb_shot_routing.collect_prompt_source_reads(node) as reads:
    exact(1, cached_only=True)
assert scope not in view(node,state)["verified_shots"]
assert images._hmb_shot_routing.accept_prompt_source_reads(reads, channel, scope["shot_uuid"])
assert scope in view(node,state)["verified_shots"]
assert view(node,state,require_render=True)["verified_shots"] == []
router = images._hmb_shot_routing
render_owner = mock.Mock(workflow=None, _hmb_render_edit_lock=(channel, scope["shot_uuid"]))
accepted = router.accept_prompt_source_reads(reads, channel, scope["shot_uuid"])
assert not router.confirm_render_prompt_source_reads(render_owner, accepted, channel, scope["shot_uuid"])
with mock.patch.dict(router._SHOT_EDIT_OWNERS, {id(render_owner): render_owner}):
    assert not router.confirm_render_prompt_source_reads(render_owner, accepted, channel, shots[1]["shot_uuid"])
    assert router.confirm_render_prompt_source_reads(render_owner, accepted, channel, scope["shot_uuid"])
    assert view(node,state,require_render=True)["verified_shots"] == [scope]
    with mock.patch.object(router, "_same_flow_nodes", return_value=("fixture", [node])):
        router.reset_render_source_markers(render_owner, channel, scope["shot_uuid"])
    assert view(node,state,require_render=True)["verified_shots"] == []
    assert scope in view(node,state)["verified_shots"], "Resetting the display must preserve dependency receipts."
    assert router.confirm_render_prompt_source_reads(render_owner, accepted, channel, scope["shot_uuid"])
other_reader = mock.Mock()
with images._hmb_shot_routing.collect_prompt_source_reads(other_reader) as independent_read:
    exact(1, cached_only=True)
assert images._hmb_shot_routing.accept_prompt_source_reads(independent_read, channel, scope["shot_uuid"])
images._hmb_shot_routing.release_source_receiver(node, node)
assert view(node,state,require_render=True)["verified_shots"] == []
assert scope in view(node,state)["verified_shots"]
assert images._hmb_shot_routing.accept_prompt_source_reads(reads, channel, scope["shot_uuid"]) is None
images._hmb_shot_routing.release_source_receiver(node, other_reader)
assert scope not in view(node,state)["verified_shots"]
with images._hmb_shot_routing.collect_prompt_source_reads(node) as replacement_read:
    exact(1, cached_only=True)
assert images._hmb_shot_routing.accept_prompt_source_reads(independent_read, channel, scope["shot_uuid"]) is None
assert images._hmb_shot_routing.accept_prompt_source_reads(replacement_read, channel, scope["shot_uuid"])
assert dict(scope, shot_uuid=shots[1]["shot_uuid"]) not in view(node,state)["verified_shots"]
switched = deepcopy(state)
switched["shot_routing"]["active_shot_uuid"] = shots[3]["shot_uuid"]
assert scope in view(node,switched)["verified_shots"]
switched["shot_routing"]["shots"][0]["selected_source_uids"].reverse()
assert scope not in view(node,switched)["verified_shots"]
with images._hmb_shot_routing.collect_prompt_source_reads(other_reader) as fresh_read:
    exact(1, cached_only=True)
assert images._hmb_shot_routing.accept_prompt_source_reads(fresh_read, channel, scope["shot_uuid"])
other_reader._hmb_source_receipts_changed.assert_not_called()
assert scope not in view(node, switched, committed=True)["verified_shots"]
receiver_source, revoked = other_reader._hmb_source_receipts_changed.call_args.args
assert receiver_source is node and set(revoked) == {(channel, scope["shot_uuid"])}
assert scope not in view(node,state)["verified_shots"]
view(node, switched, committed=True)
other_reader._hmb_source_receipts_changed.assert_called_once()
with mock.patch.object(images._hmb_shot_routing,"shot_edit_locks",return_value=[scope]):
    try:
        node._hmb_dismiss_unavailable_prompt_images(scope["channel_uuid"],scope["shot_uuid"],{"import:c"})
    except ValueError:
        pass
    else:
        raise AssertionError("Locked source allowed a Prompt selection change")
catalog = node._hmb_shot_routing_catalog()
assert len(catalog["shots"]) == 5
catalog_before = deepcopy(catalog)
full = node._hmb_shot_routing_snapshot(channel)
first = exact(1)
assert first["generation"] > full["generation"]
assert exact(1) == first
fourth = exact(4)
assert fourth["generation"] > first["generation"]
again = exact(1)
assert again["generation"] > fourth["generation"]
full_again = node._hmb_shot_routing_snapshot(channel,cached_only=True)
assert full_again["generation"] > again["generation"]
assert full_again["metadata_sha256"] != full["metadata_sha256"]
assert node._hmb_shot_routing_catalog() == catalog_before

# First scoped read on an upgraded saved source must also be newer than that
# source's persisted full-generation floor, even without an in-process full
# read to initialize the private view clock.
fresh = images.HMBImageAssetLibrary.__new__(images.HMBImageAssetLibrary)
fresh._current_state = lambda:deepcopy(state)
fresh._hmb_import_media_by_uid = {}
fresh._hmb_shot_routing_generation = 30
upgraded = fresh._hmb_shot_routing_snapshot_for(channel_uuid=channel,shot_uuid=shots[0]["shot_uuid"])
assert upgraded["generation"] > 30

for bad_channel,bad_shot in [("99999999-9999-4999-8999-999999999999",shots[0]["shot_uuid"]),
        (channel,"99999999-9999-4999-8999-999999999999")]:
    try:
        node._hmb_shot_routing_snapshot_for(channel_uuid=bad_channel,shot_uuid=bad_shot)
    except ValueError:
        pass
    else:
        raise AssertionError("Foreign or deleted exact Shot was accepted")

# Routing reads a scalar quartet. A large accepted image catalog must not be
# normalized again for every subscriber, while an in-flight/native raw value
# that differs from the accepted baseline still takes the original path.
large = deepcopy(state)
large["assets"].extend(asset(f"unused-{index}",0) for index in range(995))
for row in large["assets"][5:]:
    row["selected"] = False
large = images._normalize_state(large)
assert len(large["assets"]) == 1000
hot = images.HMBImageAssetLibrary.__new__(images.HMBImageAssetLibrary)
large = initialize_detached_image_asset(hot, images, state=large, name="ImageAssetExactShotHotFixture")
assert large[images.WIDGET_RUNTIME_LEASE_KEY] == hot._hmb_widget_runtime_lease
native = {"value": hot._hmb_last_accepted_widget_state}
with mock.patch.object(images,"_get_parameter_raw",side_effect=lambda _node,_name:native["value"]):
    hot._hmb_normalized_widget_json = native["value"]
    with mock.patch.object(hot, "_current_state", side_effect=AssertionError("unnecessary full read")):
        assert images._catalog_read_view(hot) is hot._hmb_catalog_search_authority
        assert hot._thumbnail_runtime_id(images._catalog_read_view(hot)) == large["shot_routing"]["publisher_instance_uuid"]
    with mock.patch.object(images.json, "loads", side_effect=AssertionError("unnecessary decode")):
        assert hot._preserve_newer_thumbnail_baseline(large) == large
        before = deepcopy(hot._hmb_catalog_search_authority["shot_routing"])
        first = hot._hmb_shot_routing_catalog()
        first["shots"][0]["name"] = "caller mutation"
        assert hot._hmb_shot_routing_catalog()["shots"][0]["name"] == before["shots"][0]["name"]
        assert hot._hmb_catalog_search_authority["shot_routing"] == before
    # A peer gets a detached selection, while every changed native value
    # (including same-count replacement selections) invalidates that view.
    with mock.patch.object(hot, "_current_state", side_effect=AssertionError("decoded browse rows")):
        view = hot._selected_routing_state()
        completion = (images._resolution_cache_state_identity(large), 4, {})
        work = {"lock": threading.RLock(), "epoch": 4, "ready": completion}
        with (mock.patch.object(hot, "_hmb_selection_resolution_work", work, create=True),
              mock.patch.object(hot, "_scan_owner_is_current", return_value=True)):
            assert hot._consume_selection_resolution()
            assert work["ready"] is completion
            with (mock.patch.object(hot, "_sync_output") as sync,
                  mock.patch.object(hot, "_reconcile_hmb_shot_routing") as reconcile):
                assert hot._consume_selection_resolution(publish=True)
                assert work["ready"] is None
                assert not hot._consume_selection_resolution(publish=True)
                sync.assert_called_once()
                assert sync.call_args.kwargs == {"normalized": True, "selection_ready": True}
                posted = sync.call_args.args[0]
                assert len(posted["assets"]) == 5
                assert images._build_synchronized_outputs(posted, {}, normalized=True) == (
                    images._build_synchronized_outputs(large, {}, normalized=True))
                assert images._build_shot_routing_snapshot(posted, {}, normalized=True) == (
                    images._build_shot_routing_snapshot(large, {}, normalized=True))
                reconcile.assert_called_once_with(images._shot_routing_catalog_identity(large, normalized=True))
                posted["assets"][0]["color_pick_candidates"].clear()
                posted["shot_routing"]["shots"].clear()
                assert hot._hmb_catalog_search_authority == large
                assert hot._selected_routing_state() == view
            work["ready"] = completion
            work["epoch"] = 5
            assert not hot._consume_selection_resolution()
        generation = large["shot_routing"]["generation"]
        with mock.patch.object(images._hmb_shot_routing, "restored_shot_catalog_generation_floor",
                               return_value=generation):
            hot._hmb_restore_publication_cursor()
            assert not hot._hmb_publication_cursor_restore_pending
        with (mock.patch.object(images._hmb_shot_routing, "restored_shot_catalog_generation_floor",
                                return_value=generation + 10),
              mock.patch.object(hot, "_publish_state") as publish):
            hot._hmb_restore_publication_cursor()
            repaired = publish.call_args.args[0]
            assert repaired["shot_routing"]["generation"] == generation + 11
            assert repaired["shot_routing"] is not hot._hmb_catalog_search_authority["shot_routing"]
            assert hot._hmb_catalog_search_authority["shot_routing"]["generation"] == generation
    # Bash can reference a browse row that is not selected. Its last
    # output can also need clearing as the workspace is retired.
    with mock.patch.object(hot, "_hmb_last_image_bash_pair", ("old", []), create=True):
        assert len(hot._selected_routing_state(for_publication=True)["assets"]) == 1000
    expected_uids = [row["source_uid"] for row in large["assets"] if row["selected"]]
    assert [row["source_uid"] for row in view["assets"]] == expected_uids
    view["assets"].clear()
    view["shot_routing"]["shots"].clear()
    with mock.patch.object(images, "_normalize_state", side_effect=AssertionError("redundant catalog read")):
        cached = hot._selected_routing_state()
        assert len(cached["shot_routing"]["shots"]) == 5
        assert [row["source_uid"] for row in cached["assets"]] == expected_uids
    with mock.patch.object(images,"_normalize_state",wraps=images._normalize_state) as normalize:
        started = time.perf_counter()
        for _ in range(100):
            value = hot._hmb_shot_channel_subscription()
            assert value["shot_uuid"] == shots[0]["shot_uuid"]
        hot_ms = (time.perf_counter()-started)*1000
        normalize.assert_not_called()
    value["shot_uuid"] = "caller-mutation"
    assert hot._hmb_shot_channel_subscription()["shot_uuid"] == shots[0]["shot_uuid"]
    changed = deepcopy(large)
    changed["shot_routing"]["active_shot_uuid"] = shots[3]["shot_uuid"]
    native["value"] = images._json_text(changed)
    assert images._catalog_read_view(hot)["shot_routing"]["active_shot_uuid"] == shots[3]["shot_uuid"]
    assert hot._selected_routing_state()["shot_routing"]["active_shot_uuid"] == shots[3]["shot_uuid"]
    changed_publication = hot._selected_routing_state(for_publication=True)
    assert len(changed_publication["assets"]) == 1000
    assert changed_publication["shot_routing"]["active_shot_uuid"] == shots[3]["shot_uuid"]
    with mock.patch.object(images,"_normalize_state",wraps=images._normalize_state) as normalize:
        assert hot._hmb_shot_channel_subscription()["shot_uuid"] == shots[3]["shot_uuid"]
        assert normalize.call_count == 1
    # New baseline reserved before a host setter commits cannot leak to the
    # still-current older raw value.
    hot._accept_normalized_widget_state_baseline(changed)
    native["value"] = images._json_text(large)
    assert hot._hmb_shot_channel_subscription()["shot_uuid"] == shots[0]["shot_uuid"]

# The producer's own JSON has just received its live lease. External
# serialized values still have independent clocks and cannot impose a lease.
with mock.patch.object(images, "_get_parameter_raw", side_effect=lambda *_: native["value"]):
    queued = deepcopy(large)
    queued["thumbnail_revision"] = 11
    queued["image_bash_workspace"] = {"workspace_id": channel, "revision": 0, "instances": []}
    with mock.patch.object(images.json, "loads", side_effect=AssertionError("decoded fresh widget JSON")):
        fresh = hot._accept_normalized_widget_state_baseline(queued, publish_if_changed=True)
        assert fresh == images._json_text(queued)
        native["value"] = hot._hmb_normalized_widget_json = fresh
        assert hot._accept_normalized_widget_state_baseline(queued, publish_if_changed=True) is None
        assert hot._hmb_catalog_read_baseline[2] == 11
    assert len(hot._selected_routing_state(for_publication=True)["assets"]) == 1000
    supplied = dict(queued, thumbnail_revision=42)
    hot._accept_normalized_widget_state_baseline(queued, images._json_text(supplied))
    assert hot._hmb_catalog_read_baseline[2] == 42
    supplied[images.WIDGET_RUNTIME_LEASE_KEY] = "foreign"
    hot._accept_normalized_widget_state_baseline(queued, images._json_text(supplied))
    assert hot._hmb_last_accepted_widget_state == fresh and hot._hmb_catalog_read_baseline[2] == 11

print("IMAGEASSET_SCALAR_SUBSCRIPTION "+json.dumps(dict(catalog_rows=1000,reads=100,
    accepted_baseline_normalizations=0,read_total_ms=round(hot_ms,3),partial_native_fallback=True)))

# Exercise both sides of a host read completing during a catalog change.
# The re-entrant status callback still sees the old native value. The outer
# getter returns after the new native value has become authoritative.
def catalog_read_during_commit():
    owner = images.HMBImageAssetLibrary.__new__(images.HMBImageAssetLibrary)
    initial = initialize_detached_image_asset(owner, images, state=state)
    owner._hmb_normalized_widget_json = owner._hmb_last_accepted_widget_state
    updated = deepcopy(initial)
    updated["shot_routing"]["active_shot_uuid"] = shots[3]["shot_uuid"]
    owner._hmb_last_shot_status = {"ready": True}
    observed = {}
    pending = True

    def read_native(node, name):
        nonlocal pending
        assert node is owner and name == images.WIDGET_STATE_PARAMETER
        if pending:
            pending = False
            owner._accept_normalized_widget_state_baseline(updated)
            owner._hmb_normalized_widget_json = owner._hmb_last_accepted_widget_state
        return owner._hmb_normalized_widget_json

    def read_status(*_args, **_kwargs):
        observed["during_publish"] = images._catalog_read_view(owner)

    with mock.patch.object(images, "_get_parameter_raw", side_effect=read_native), \
            mock.patch.object(owner, "_publish_source_status_if_changed", side_effect=read_status):
        observed["after_getter"] = images._catalog_read_view(owner)
    active = {phase: value["shot_routing"]["active_shot_uuid"] for phase, value in observed.items()}
    assert active == {"during_publish": shots[0]["shot_uuid"], "after_getter": shots[3]["shot_uuid"]}, active
    for phase, expected in (("during_publish", initial), ("after_getter", updated)):
        assert images._shot_routing_catalog_identity(observed[phase], normalized=True) == (
            images._shot_routing_catalog_identity(expected, normalized=True))


catalog_read_during_commit()


class CountedCatalog(list):
    visits = 0

    def __iter__(self):
        for value in super().__iter__():
            self.visits += 1
            yield value


def check_catalog_projection():
    owner = images.HMBImageAssetLibrary.__new__(images.HMBImageAssetLibrary)
    initialize_detached_image_asset(owner, images)
    snapshot = owner._cache_shot_routing_snapshot

    def publish(source):
        live = deepcopy(source)
        live["assets"] = CountedCatalog(live["assets"])
        owner._hmb_normalized_widget_json = owner._accept_normalized_widget_state_baseline(live)
        return live

    def full_check(*args, **kwargs):
        kwargs.pop("catalog_only", None)
        return snapshot(*args, **kwargs)

    def compare(live, expected_visits):
        rows = live["assets"]
        rows.visits = 0
        with mock.patch.object(owner, "_cache_shot_routing_snapshot", full_check):
            expected = owner._hmb_shot_routing_catalog()
        assert rows.visits == 1000, rows.visits
        rows.visits = 0
        result = owner._hmb_shot_routing_catalog()
        assert result == expected and rows.visits == expected_visits, rows.visits
        result["shots"][0]["name"] = "changed by caller"
        assert owner._hmb_shot_routing_catalog() == expected
        return expected

    with mock.patch.object(images, "_get_parameter_raw", lambda *_: owner._hmb_normalized_widget_json):
        live = publish(large)
        compare(live, 0)
        rich = snapshot(deepcopy(live), normalized=True)
        original = deepcopy(rich)
        current = compare(live, 0)
        # An identical roster cannot confer authority on changed media.
        edited = deepcopy(large)
        edited["assets"][0]["color_pick_candidates"].append("different")
        changed = publish(edited)
        assert compare(changed, 0) == current
        try:
            snapshot(changed, normalized=True, cached_only=True)
        except images._ImageAssetSelectionPreparing:
            pass
        else:
            raise AssertionError("roster-only read certified changed media")
        assert rich == original
        replacement = deepcopy(large)
        replacement["shot_routing"]["shots"][0]["name"] = "renamed"
        assert compare(publish(replacement), 1000)["shots"][0]["name"] == "renamed"
        with mock.patch.object(images, "_get_parameter_raw", lambda *_: images._json_text(large)):
            assert owner._hmb_shot_routing_catalog() == current
        # An advanced saved clock can differ from the cached generation
        # even when the media identity matches. Preserve both outcomes.
        newer = deepcopy(large)
        newer["shot_routing"]["generation"] = rich["generation"] + 3
        assert compare(publish(newer), 1000) == current
        newer["shot_routing"]["shots"][0]["name"] = "same-count replacement"
        revised = compare(publish(newer), 1000)
        assert revised["generation"] == rich["generation"] + 3
        assert revised["shots"][0]["name"] == "same-count replacement"
        assert rich == original
    print("IMAGEASSET_ROSTER visits per read: full=1000 cold=0 ready=0 media_change=0 clock_or_roster_change=1000")


check_catalog_projection()


batch = deepcopy(large)
batch["assets"] = CountedCatalog(batch["assets"])
scopes = [(channel, row["shot_uuid"]) for row in batch["shot_routing"]["shots"]]
hot._hmb_source_checks = {scope: hot._hmb_source_shot_key(batch, *scope) for scope in scopes}
mutated = batch["shot_routing"]["shots"][0]
mutated["name"] += " revised"
batch["assets"].visits = 0
flags = router.source_shot_status_fields(hot, batch, committed=True)
assert batch["assets"].visits == 1000
assert [(row["channel_uuid"], row["shot_uuid"]) for row in flags["verified_shots"]] == scopes[1:]

print("HMB_IMAGEASSET_EXACT_SHOT_MEDIA=PASS (five UUIDs, explicit empty, own failure, foreign isolation, cache-only and monotonic full/scoped hashes)")
