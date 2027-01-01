"""Use the P: catalog for legacy aliases without changing Shot/asset identity."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("image_root_relocation", ROOT / "HMBImageAssetLibrary.py")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
old = "//fin-rcomp1/Composite_Team/projects_AI"
previous = "//192.168.200.19/v/projects"
mapped = "P:/projects"
new = mapped
assert module.PRODUCTION_PROJECTS_ROOT == new
show = new + "/superwings12/Ai_Ct_image"
for prefix in (old, old.upper(), old.replace("/", "\\")):
    for suffix, expected in (("", new), ("/superwings12", show), ("/superwings12/캐릭터/Hero.png", show + "/캐릭터/Hero.png"),
                             ("/superwings12/Ai_Ct_image", show), ("/superwings12/ai_ct_image/CH/Hero.png", show + "/CH/Hero.png")):
        assert module._relocate_image_project_path(prefix + suffix) == expected
        assert module._project_root_text({"path": prefix + suffix}) == expected
for base in (previous, mapped):
    for suffix in ("", "/CH/Hero.png"):
        expected = new + "/superwings12/Ai_Ct_image" + suffix
        assert module._relocate_image_project_path(base + "/Ai_Ct_image/superwings12" + suffix) == expected
        assert module._relocate_image_project_path(base + "/superwings12/Ai_Ct_image/superwings12" + suffix) == expected
        assert module._relocate_image_project_path(expected) == expected
    assert module._relocate_image_project_path(base + "/Ai_Ct_image") == new
for path in (old + "_archive/Hero.png", "//artist-server/custom-projects", "//artist-server/v/projects/Ai_Ct_image/Other_Show", previous + "_archive/Other", r"D:\MyProject", "https://example.com/hero.png"):
    assert module._relocate_image_project_path(path) == path
# Repeated tab hydration shares only immutable, short P: path conversions.
module._mapped_image_path.cache_clear()
canonical = show + "/CH/hero.png"
for _ in range(3):
    assert module._relocate_image_project_path(canonical) == canonical
    for bypass in ("", canonical + "?url=123", canonical + "#123", canonical + "a" * 560,
                   "blob:test", "data:image/png;base64,test", "https://example.com/test"):
        assert module._relocate_image_project_path(bypass) == bypass
assert module._mapped_image_path.cache_info().hits == 2
assert module._mapped_image_path.cache_info().currsize == 1
assert module._relocate_image_project_path(canonical + "/../x") == canonical + "/../x"
assert module._project_root_text(Path(old + "/superwings12")) == show
assert module._project_root_text(json.dumps({"path": old})) == new
assert module._project_root_text("file://fin-rcomp1/Composite_Team/projects_AI/superwings12") == show

raw = {"catalog_root": old, "project_root": old + "/superwings12", "project_id": "superwings12",
       "project_uid": "project-uid", "project_cache_uid": "cache-uid",
       "projects": [{"path": old + "/superwings12", "project_id": "superwings12", "project_uid": "project-uid", "name": "superwings12"}],
       "assets": [{"asset_library_id": "hero", "asset_id": "Hero", "image_name": "Hero", "source_uid": "project:hero",
                   "source_kind": "project", "registered": True, "selected": True, "selection_order": 1,
                   "path": old + "/superwings12/Character/Hero.png", "relative_path": "Character/Hero.png"}],
       "selected_folder_path": "Character", "folders": ["Character"], "expanded_folders": ["$root", "Character"]}
raw["shot_routing"] = module._default_state()["shot_routing"]
original = copy.deepcopy(raw)
moved = module._normalize_state(json.dumps(raw))
assert moved["catalog_root"] == new
assert moved["project_root"] == moved["projects"][0]["path"] == show
assert moved["assets"][0]["path"] == show + "/Character/Hero.png"
for field in ("asset_library_id", "source_uid", "asset_id", "selection_order", "selected"):
    assert moved["assets"][0][field] == raw["assets"][0][field]
assert moved["project_uid"] == raw["project_uid"]
assert moved["project_cache_uid"] == raw["project_cache_uid"]
assert moved["selected_folder_path"] == raw["selected_folder_path"]
assert module._normalize_state(moved) == moved
assert raw == original
already_moved = json.loads(json.dumps(raw).replace(old + "/superwings12", show).replace(old, new))
assert module._normalize_state(already_moved) == moved
for label in ("Dinoster4", "Katuri7", "Katuri8", "KaturiSP", "superwings10", "superwings11", "superwings12"):
    raw_id = label.upper()
    row = module._normalize_project_catalog([{"project_id": raw_id, "name": "이전 이름",
        "path": f"P:/projects/{raw_id}/Ai_Ct_image", "project_uid": "unchanged"}])[0]
    assert row == {"project_id": raw_id, "name": label,
                   "path": f"{mapped}/{raw_id}/Ai_Ct_image", "project_uid": "unchanged"}

# Keep a saved CGT forest durable. Only a new own-task read can authorize its
# equivalent current project address for this native node instance.
import _hmb_cgt as cgt

routing = module._hmb_shot_routing
trusted_origin = json.loads((ROOT / "resources/cgt/server-trust.json").read_bytes())["origin"]


def cgt_fixture(root, project_id):
    state = module._normalize_state({**raw, "project_root": root, "project_id": project_id})
    account, pipeline = str(uuid4()), str(uuid4())
    members = []
    for index in range(1, 6):
        task = str(uuid4())
        name = f"e201s{index:03}c001__"
        members.append(dict(member_id="cgt:" + task, origin="cgt", manual_uuid=str(uuid4()),
            source_name=name, canonical_name=name,
            gp_shot_uuid=state["shot_routing"]["shots"][0]["shot_uuid"] if index == 1 else str(uuid4()),
            parent_id=None, selection_order=index, cgt_task_id=task, artist="Fixture Artist", status="InProgress",
            cgt_identity=dict(entity_id=str(uuid4()), task_id=task, pipeline_id=pipeline)))
    members[1]["parent_id"] = members[0]["member_id"]
    members[2]["parent_id"] = members[0]["member_id"]
    members[4]["parent_id"] = members[3]["member_id"]
    binding = dict(schema=routing.SHOT_HIERARCHY_SCHEMA, version=2, binding_id=str(uuid4()), revision=1,
        project_identity=routing.hierarchy_project_key(state), channel_uuid=state["shot_routing"]["channel_uuid"],
        cgt_account_id=account, cgt_scope=dict(origin=trusted_origin, project_id=str(uuid4()),
        project_db=f"fixture_{project_id}", module="shot", module_type="task", pipeline_id=pipeline, account_id=account), members=members)
    state = routing.apply_shot_hierarchy_edit(state, dict(schema=routing.SHOT_HIERARCHY_REQUEST_SCHEMA, version=1,
        expected_generation=state["shot_routing"]["generation"], expected_binding_revision=0, removed_member_ids=[], binding=binding))
    for shot in state["shot_routing"]["shots"]:
        shot["selected_source_uids"] = [state["assets"][0]["source_uid"]]
    return module._normalize_state(state)


def own_task_result(state):
    binding = state["shot_hierarchy"]
    scope = binding["cgt_scope"]
    tasks = [
        dict(task_id=row["cgt_task_id"], identity=copy.deepcopy(row["cgt_identity"]),
             source_name=row["source_name"], episode="e201", pipeline_id=scope["pipeline_id"],
             artist=row["artist"], status="Work")
        for row in binding["members"]
    ]
    return dict(schema=cgt.SCHEMA, version=1, status="ready", origin=scope["origin"],
        account_id=scope["account_id"], can_bind=True, tls_verified=True, hostname_verified=True,
        truncated=False, project=dict(id=scope["project_id"], database=scope["project_db"],
                                     entity=state["project_id"]), tasks=tasks)


def restore_owner(state):
    owner = object.__new__(module.HMBImageAssetLibrary)
    owner._current_state = lambda: state
    return owner


def hierarchy_snapshot(owner, state, slot=0):
    routes = state["shot_routing"]
    return owner._hmb_shot_hierarchy_snapshot(routes["channel_uuid"], routes["shots"][slot]["shot_uuid"])


legacy_roots = (
    (old + "/superwings12", "superwings12"),
    (previous + "/Ai_Ct_image/superwings12", "superwings12"),
    (mapped + "/Ai_Ct_image/superwings12", "superwings12"),
    (previous + "/superwings12/Ai_Ct_image/superwings12", "superwings12"),
    (previous + "/Ai_Ct_image/Katuri8", "katuri8"),
)
hierarchy_cases = 0
with ExitStack() as offline:
    for method in ("connect", "connect_ex"):
        offline.enter_context(patch.object(socket.socket, method, side_effect=AssertionError("CGT network forbidden")))
    for method in ("catalog", "start_own_wait_after_commit"):
        offline.enter_context(patch.object(cgt, method, side_effect=AssertionError("CGT transport forbidden")))
    offline.enter_context(patch.object(subprocess, "Popen", side_effect=AssertionError("CGT subprocess forbidden")))
    for legacy_root, project_id in legacy_roots:
        suffix = f"/{project_id}/Ai_Ct_image"
        for saved_root in (legacy_root, mapped + suffix, previous + suffix):
            saved = cgt_fixture(saved_root, project_id)
            projected = copy.deepcopy(saved["shot_hierarchy"])
            saved["project_root"] = saved_root
            saved["shot_hierarchy"]["project_identity"] = legacy_root.lower()
            untouched = copy.deepcopy(saved)
            with ExitStack() as no_storage:
                for method in ("stat", "lstat", "resolve", "iterdir", "open"):
                    no_storage.enter_context(patch.object(Path, method,
                        side_effect=AssertionError("Cold CGT normalization performed storage IO")))
                no_storage.enter_context(patch.object(os, "scandir", side_effect=AssertionError("CGT storage scan")))
                restored = module._normalize_state(json.dumps(saved))
                candidate = module._cgt_path_restore_candidate(restored)
            assert saved == untouched
            assert restored["shot_hierarchy"] == saved["shot_hierarchy"]
            assert restored["shot_routing"] == saved["shot_routing"]
            assert restored["assets"] == saved["assets"]
            assert restored["project_cache_uid"] == saved["project_cache_uid"]
            assert restored["project_uid"] == saved["project_uid"]
            assert candidate == (routing.hierarchy_project_key(restored), project_id, restored["shot_hierarchy"]), (
                legacy_root, saved_root)
            owner = restore_owner(restored)
            assert all(not hierarchy_snapshot(owner, restored, slot) for slot in range(5))
            result = own_task_result(restored)
            assert owner._accept_cgt_path_restore(restored, candidate, result)
            live = owner._with_verified_cgt_path(restored)
            assert live["shot_hierarchy"] == projected
            assert routing.shot_hierarchy_edit_structure(live)["binding"]["project_identity"] == candidate[0]
            for slot in range(5):
                assert hierarchy_snapshot(owner, restored, slot) == projected
            projected_copy = hierarchy_snapshot(owner, restored)
            projected_copy["members"].clear()
            assert hierarchy_snapshot(owner, restored) == projected
            assert restored["shot_hierarchy"] == untouched["shot_hierarchy"]
            assert all(row["status"] == "InProgress" for row in restored["shot_hierarchy"]["members"])
            reopened = module._normalize_state(json.dumps(restored))
            assert reopened == restored
            assert not hierarchy_snapshot(restore_owner(reopened), reopened)
            hierarchy_cases += 1

    same_show = cgt_fixture(new + "/superwings12/Ai_Ct_image", "superwings12")
    existing = copy.deepcopy(same_show)
    existing["shot_hierarchy"]["project_identity"] = (old + "/superwings12").lower()
    candidate = module._cgt_path_restore_candidate(existing)
    assert candidate is not None and module._cgt_path_restore_candidate(same_show) is None
    assert hierarchy_snapshot(restore_owner(same_show), same_show) == same_show["shot_hierarchy"]

    # An older widget could store the canonical binding key alongside an
    # unmoved project_root. Its saved display marker cannot authorize the move.
    pre_relabeled = copy.deepcopy(same_show)
    pre_relabeled["project_root"] = old + "/superwings12"
    pre_relabeled["cgt_restored_project_identity"] = routing.hierarchy_project_key(same_show)
    restored_prelabel = module._normalize_state(json.dumps(pre_relabeled))
    assert "cgt_restored_project_identity" not in restored_prelabel
    assert restored_prelabel["shot_hierarchy"] == existing["shot_hierarchy"]
    assert restored_prelabel["shot_routing"] == same_show["shot_routing"]
    assert restored_prelabel["assets"] == same_show["assets"]
    prelabel_candidate = module._cgt_path_restore_candidate(restored_prelabel)
    assert prelabel_candidate == candidate
    owner = restore_owner(restored_prelabel)
    assert all(not hierarchy_snapshot(owner, restored_prelabel, slot) for slot in range(5))
    foreign_account = own_task_result(restored_prelabel)
    foreign_account["account_id"] = str(uuid4())
    assert not owner._accept_cgt_path_restore(restored_prelabel, prelabel_candidate, foreign_account)
    assert not hierarchy_snapshot(owner, restored_prelabel)
    assert owner._accept_cgt_path_restore(restored_prelabel, prelabel_candidate, own_task_result(restored_prelabel))
    assert all(hierarchy_snapshot(owner, restored_prelabel, slot) == same_show["shot_hierarchy"] for slot in range(5))
    assert restored_prelabel["shot_hierarchy"] == existing["shot_hierarchy"]
    hierarchy_cases += 1

    manual = copy.deepcopy(same_show)
    manual_binding = manual["shot_hierarchy"]
    manual_binding.update(version=1, cgt_account_id=None)
    manual_binding.pop("cgt_scope")
    manual_ids = {row["member_id"]: f"manual:{row['manual_uuid']}" for row in manual_binding["members"]}
    for row in manual_binding["members"]:
        row.update(member_id=manual_ids[row["member_id"]], origin="manual",
                   parent_id=manual_ids.get(row["parent_id"]), cgt_task_id=None, artist=None, status=None)
        row.pop("cgt_identity")
    assert module._cgt_path_restore_candidate(manual) is None
    assert hierarchy_snapshot(restore_owner(manual), manual) == manual_binding
    assert manual["shot_routing"] == same_show["shot_routing"]
    hierarchy_cases += 1

    bad_snapshots = {
        "unexpected schema": lambda reply: reply.update(schema="other-fixture"),
        "unexpected version": lambda reply: reply.update(version=2),
        "status": lambda reply: reply.update(status="SOURCE_CHANGED"),
        "missing account": lambda reply: reply.pop("account_id"),
        "different account": lambda reply: reply.update(account_id=str(uuid4())),
        "different project UUID": lambda reply: reply["project"].update(id=str(uuid4())),
        "different project database": lambda reply: reply["project"].update(database="other_project"),
        "different named project": lambda reply: reply["project"].update(entity="katuri8"),
        "different origin": lambda reply: reply.update(origin="https://other.fixture.invalid"),
        "missing own-task flag": lambda reply: reply.pop("can_bind"),
        "missing TLS flag": lambda reply: reply.pop("tls_verified"),
        "unverified hostname": lambda reply: reply.update(hostname_verified=False),
        "missing task": lambda reply: reply["tasks"].pop(2),
        "no tasks": lambda reply: reply.update(tasks=[]),
        "mismatched task identity": lambda reply: reply["tasks"][2]["identity"].update(entity_id=str(uuid4())),
    }
    for case, mutate in bad_snapshots.items():
        owner = restore_owner(existing)
        reply = own_task_result(existing)
        mutate(reply)
        assert not owner._accept_cgt_path_restore(existing, candidate, reply), case
        assert all(not hierarchy_snapshot(owner, existing, slot) for slot in range(5)), case
        hierarchy_cases += 1

    for identity in (new + "/Ai_Ct_image/Katuri8", "D:/explicit/custom-project"):
        foreign = copy.deepcopy(existing)
        foreign["shot_hierarchy"]["project_identity"] = identity.lower()
        assert module._cgt_path_restore_candidate(foreign) is None
        assert not hierarchy_snapshot(restore_owner(foreign), foreign)
        assert module._normalize_state(foreign)["shot_hierarchy"] == foreign["shot_hierarchy"]
        hierarchy_cases += 1
    for changes in (dict(project_id=""), dict(project_id="katuri8"), dict(project_root=""), dict(shot_hierarchy={})):
        unrelated = {**copy.deepcopy(existing), **changes}
        assert module._cgt_path_restore_candidate(unrelated) is None, changes
        assert not hierarchy_snapshot(restore_owner(unrelated), unrelated)
        assert unrelated["shot_routing"] == existing["shot_routing"]
        hierarchy_cases += 1

    for mutate in (lambda binding: binding.pop("cgt_account_id"),
                   lambda binding: binding["cgt_scope"].pop("project_id"),
                   lambda binding: binding["cgt_scope"].update(account_id=str(uuid4()))):
        malformed = copy.deepcopy(existing)
        mutate(malformed["shot_hierarchy"])
        assert module._cgt_path_restore_candidate(malformed) is None
        hierarchy_cases += 1

    before_request = copy.deepcopy(existing)
    stale = module._cgt_path_restore_candidate(before_request)
    reply = own_task_result(before_request)
    changed = copy.deepcopy(before_request)
    changed["shot_hierarchy"]["revision"] += 1
    owner = restore_owner(changed)
    assert not owner._accept_cgt_path_restore(changed, stale, reply)
    assert not hierarchy_snapshot(owner, changed)
    assert changed["shot_hierarchy"]["revision"] == before_request["shot_hierarchy"]["revision"] + 1
    hierarchy_cases += 1

    owner = restore_owner(before_request)
    assert owner._accept_cgt_path_restore(before_request, stale, reply)
    assert hierarchy_snapshot(owner, before_request)
    owner._current_state = lambda: changed
    assert not hierarchy_snapshot(owner, changed)
    hierarchy_cases += 1
print(f"ImageAsset CGT v2 five-slot cold restore, exact live authority, and foreign scope: PASS ({hierarchy_cases} cases)")


def check_picker_read_intent():
    """Only a live naming edit or committed CGT selection can request a scene read."""
    confirmed = cgt_fixture(show, "superwings12")
    binding = confirmed["shot_hierarchy"]
    channel = binding["channel_uuid"]
    slots = [row["gp_shot_uuid"] for row in binding["members"]]
    initial = module._normalize_state(dict(confirmed, assets=[], projects=[], shot_hierarchy={}))
    routes = initial["shot_routing"]
    routes["shots"] = routes["shots"][:1]
    first = routes["shots"][0]
    first.update(name="Shot 1", name_is_custom=False, selected_source_uids=[])
    assert first["shot_uuid"] == slots[0]
    reads = []
    rebindings = []
    busy = {str(uuid4())}  # A different channel must not lock this one.

    def picker(name, *, deleted=False):
        def dispatch(channel_uuid, shot_uuids, *, rebind_shot_uuids=()):
            reads.append((name, channel_uuid, tuple(shot_uuids)))
            if rebind_shot_uuids:
                rebindings.append(tuple(rebind_shot_uuids))
        return SimpleNamespace(
            name=name, _hmb_node_deleted=deleted,
            _hmb_picker_read_busy=lambda current: deleted or current in busy,
            _hmb_auto_read_named_shots=dispatch,
        )

    def locked(action):
        previous = node._hmb_last_accepted_widget_state
        busy.add(channel)
        try:
            action()
        except module._PickerReadBusy:
            assert previous == node._hmb_last_accepted_widget_state
        else:
            raise AssertionError("Shot edit was admitted while the Picker was reading")
        finally:
            busy.remove(channel)

    def finish(token=None, code="ready"):
        identity = token or node._hmb_reserved_shot_catalog_identity
        assert identity
        node._hmb_shot_routing_reconcile_finished(dict(schema="hmb-shot-routing-reconcile-ack", version=1,
            phase="hydrated", owner_token=identity, completed=code == "ready", code=code))
        return identity

    def edit(**edits):
        state = node._current_state()
        packet = dict(schema=module.IMAGE_ASSET_EDIT_SCHEMA, version=1,
                      widget_runtime_lease=node._hmb_widget_runtime_lease,
                      scan_revision=state["scan_revision"], ui_edit_revision=state[module.UI_EDIT_REVISION_KEY] + 1,
                      catalog_identity={key: state[key] for key in module.IMAGE_ASSET_EDIT_CATALOG_FIELDS},
                      selected_source_uids=[], edits=edits)
        node.set_parameter_value(module.WIDGET_STATE_PARAMETER, json.dumps(packet))

    with ExitStack() as stack:
        stack.enter_context(patch.object(socket.socket, "connect", side_effect=AssertionError("network forbidden")))
        stack.enter_context(patch.object(cgt, "catalog", side_effect=AssertionError("CGT read forbidden")))
        stack.enter_context(patch("_hmb_analysis_delivery.schedule_analysis_refresh"))
        stack.enter_context(patch.object(module, "get_site_settings", return_value={}))
        stack.enter_context(patch.object(module, "site_profiles", return_value=[]))
        stack.enter_context(patch.object(routing, "schedule_post_hydration_reconcile", return_value=True))
        responses = []
        pickers = [picker("deleted", deleted=True), picker("picker")]
        stack.enter_context(patch.object(routing, "_same_flow_nodes",
            side_effect=lambda owner: ("flow", [owner, *pickers])))

        def reopen(snapshot):
            # Each cold reopen gets its own SDK object and runtime lease.
            # The synthetic Picker only records delivery and never reads a scene.
            fresh = module.HMBImageAssetLibrary(name="image_picker_read_intent")
            fresh._schedule_cgt_path_restore = lambda: None
            fresh._publish_widget_authority_view = lambda *_: None
            fresh._queue_cgt_work_start = lambda *_: None
            fresh._sync_output = lambda state, **_: state
            fresh._cache_shot_routing_snapshot = lambda *_args, **_kwargs: None
            fresh._set_thumbnail_bridge_value = responses.append
            wire = {**snapshot, module.WIDGET_RUNTIME_LEASE_KEY: fresh._hmb_widget_runtime_lease}
            fresh.set_parameter_value(module.WIDGET_STATE_PARAMETER, json.dumps(wire), initial_setup=True)
            return fresh

        node = reopen(initial)
        finish()
        command = dict(schema=routing.SHOT_HIERARCHY_REQUEST_SCHEMA, version=1,
            expected_generation=routes["generation"], expected_binding_revision=0, removed_member_ids=[], binding=binding)
        request = dict(schema=module.THUMBNAIL_BRIDGE_SCHEMA, version=1, operation="cgt_confirm", phase="request",
            request_id=str(uuid4()), session_id=str(uuid4()), runtime_instance_id=node._thumbnail_runtime_id(initial),
            project_identity=binding["project_identity"], hierarchy_request=command, _deadline=time.monotonic() + 30)
        # Inject a completed worker read, including a result cancelled before commit.
        node._hmb_cgt_lock = threading.RLock()
        node._hmb_cgt_generation = 1
        node._hmb_cgt_cancel = threading.Event()
        node._hmb_cgt_session = request["session_id"]
        reply = own_task_result(confirmed)
        node._hmb_cgt_ready = (1, request, "superwings12", reply)
        node._request_cgt_read(dict(request, operation="cgt_cancel"))
        node._consume_cgt_result()
        assert node._hmb_cgt_cancel.is_set() and not responses and not reads
        node._hmb_cgt_ready = (2, request, "superwings12", dict(reply, account_id=str(uuid4())))
        node._consume_cgt_result()
        assert responses[-1]["outcome"] == "rejected" and not node._current_state()["shot_hierarchy"]
        # A forged CGT request cannot designate a child as another shot's
        # representative, on initial submission or at the final commit.
        nested = copy.deepcopy(request)
        rows = nested["hierarchy_request"]["binding"]["members"]
        rows[2]["parent_id"] = rows[1]["member_id"]
        node._request_cgt_read(nested)
        assert responses[-1]["state"]["status"] == "SHOT_STRUCTURE_CHANGED"
        count = len(responses)
        node._hmb_cgt_ready = (node._hmb_cgt_generation, nested, "superwings12", reply)
        node._consume_cgt_result()
        assert len(responses) == count + 1 and responses[-1]["outcome"] == "rejected"
        assert not reads and not node._current_state()["shot_hierarchy"]
        # Block an initial confirmation and a previously started request whose
        # reply arrives after a READ has begun, without touching CGT.
        busy.add(channel)
        node._request_cgt_read(request)
        assert responses[-1]["state"]["status"] == "PICKER_READ_BUSY"
        node._hmb_cgt_ready = (node._hmb_cgt_generation, request, "superwings12", reply)
        count = len(responses)
        node._consume_cgt_result()
        assert len(responses) == count + 1 and responses[-1]["state"]["status"] == "PICKER_READ_BUSY"
        assert not reads and not node._current_state()["shot_hierarchy"]
        busy.remove(channel)
        node._hmb_cgt_ready = (node._hmb_cgt_generation, request, "superwings12", reply)
        node._consume_cgt_result()
        assert responses[-1]["outcome"] == "committed", responses[-1]
        finish("stale")
        assert not reads
        complete = finish()
        finish(complete)
        # Slots 2 and 3 are siblings under 1. Slot 5 belongs to 4.
        assert reads == [("picker", channel, (slots[0], slots[3]))], reads

        # Reopening an already named catalog or changing tabs must be silent.
        reads.clear()
        saved = node._current_state()
        if module.ParameterMode is not None:
            # A direct initial_setup flag cannot overwrite an authored live
            # hierarchy, even with a valid lease on the same SDK object.
            stale = {**initial, module.WIDGET_RUNTIME_LEASE_KEY: node._hmb_widget_runtime_lease}
            try:
                node.set_parameter_value(module.WIDGET_STATE_PARAMETER, json.dumps(stale), initial_setup=True)
            except ValueError:
                assert node._current_state()["shot_hierarchy"] == saved["shot_hierarchy"]
            else:
                raise AssertionError("SDK allowed a stale initial value to replace the confirmed catalog")
        node = reopen(saved)
        finish()
        assert node._current_state()["shot_hierarchy"] == saved["shot_hierarchy"]
        saved = node._current_state()
        switched = copy.deepcopy(saved["shot_routing"])
        switched["active_shot_uuid"] = slots[2]
        locked(lambda: edit(shot_routing=switched))
        switched_full = dict(saved, shot_routing=switched, picker_read_busy=False)
        locked(lambda: node.set_parameter_value(module.WIDGET_STATE_PARAMETER,
                                                json.dumps(switched_full), skip_before_value_set=True))
        before = node._hmb_last_accepted_widget_state
        views = []
        with patch.object(routing, "publish_source_widget_view", side_effect=lambda n, p, wire: views.append(json.loads(wire))):
            busy.add(channel)
            node._publish_source_status_if_changed(saved)
            node._publish_source_status_if_changed(saved)
            node._assert_picker_shots_preserved(saved, dict(saved, selected_folder_path="unrelated"))
            busy.remove(channel)
            node._publish_source_status_if_changed(saved)
        assert [v["picker_read_busy"] for v in views] == [True, False]
        assert views[1]["picker_read_revision"] > views[0]["picker_read_revision"]
        assert all(v["picker_read_busy"] == v["document"]["picker_read_busy"] for v in views)
        assert node._hmb_last_accepted_widget_state == before and "picker_read_busy" not in json.loads(before)
        edit(shot_routing=switched)
        finish()
        assert not reads
        node = reopen(initial)
        finish()
        renamed = node._current_state()["shot_routing"]
        renamed["shots"][0].update(name="e205s109c001__", name_is_custom=True,
                                   revision=renamed["shots"][0]["revision"] + 1)
        renamed["generation"] += 1
        locked(lambda: edit(shot_routing=renamed))
        edit(shot_routing=renamed)
        assert not reads
        finish()
        assert reads == [("picker", channel, (slots[0],))], reads
        assert not rebindings  # First naming preserves a preselected manual scene.

        for label, must_rebind in (("e205_s109c001", False), ("e206s004c001__", True),
                                   ("e206s005c001__", True), ("unassigned", True)):
            rebindings.clear()
            renamed["shots"][0]["name"] = label
            renamed["shots"][0]["revision"] += 1
            renamed["generation"] += 1
            edit(shot_routing=renamed)
            finish()
            assert rebindings == ([(slots[0],)] if must_rebind else []), (label, rebindings)
        rebindings.clear()

        # A workflow restored between a rename and the router callback must
        # not inherit a pending Auto READ, even if the saved names are identical.
        reads.clear()
        renamed["shots"][0]["name"] = "e205s110c002__"
        renamed["shots"][0]["revision"] += 1
        renamed["generation"] += 1
        edit(shot_routing=renamed)
        pending_state = node._current_state()
        assert node._hmb_pending_named_shots
        node = reopen(pending_state)
        finish()
        assert not reads

        # The manual hierarchy dialog also requests only top-level cuts.
        manual = copy.deepcopy(binding)
        manual.update(cgt_scope=None, cgt_account_id=None, members=manual["members"][:2])
        for member in manual["members"]:
            member.update(origin="manual", member_id="manual:" + member["manual_uuid"],
                          artist=None, status=None, cgt_task_id=None, cgt_identity=None)
        parent, child = manual["members"]
        child["parent_id"] = parent["member_id"]

        def commit_manual():
            state = node._current_state()
            revision = state["shot_hierarchy"].get("revision", 0)
            manual["revision"] = revision + 1
            edit(shot_hierarchy_request=dict(command, binding=manual, expected_binding_revision=revision,
                expected_generation=state["shot_routing"]["generation"]))

        locked(commit_manual)
        commit_manual()
        finish()
        assert reads == [("picker", channel, (slots[0],))], reads
        assert rebindings == [(slots[0],)]
        reads.clear()
        child.update(source_name="e201s012c004__", canonical_name="e201s012c004__")
        commit_manual()
        finish()
        assert not reads
        parent.update(source_name="e201s008c001__", canonical_name="e201s008c001__")
        commit_manual()
        finish(code="waiting")
        node._reconcile_hmb_shot_routing()
        finish()
        assert not reads

        # Reassign a manually named existing slot through CGT. Only the first
        # slot has a previous source, even though both roots can be read.
        retarget = copy.deepcopy(initial)
        retarget["shot_routing"]["shots"][0].update(name="e201s099c001__", name_is_custom=True)
        node = reopen(retarget)
        finish()
        rebindings.clear()
        live = node._current_state()
        node._hmb_cgt_lock = threading.RLock()
        node._hmb_cgt_generation = 1
        request.update(runtime_instance_id=node._thumbnail_runtime_id(live), _deadline=time.monotonic() + 30,
                       request_id=str(uuid4()), session_id=str(uuid4()),
                       hierarchy_request=dict(command, expected_generation=live["shot_routing"]["generation"]))
        node._hmb_cgt_session = request["session_id"]
        node._hmb_cgt_ready = (node._hmb_cgt_generation, request, "superwings12", reply)
        node._consume_cgt_result()
        assert responses[-1]["outcome"] == "committed"
        finish()
        assert reads == [("picker", channel, (slots[0], slots[3]))]
        assert rebindings == [(slots[0],)]


check_picker_read_intent()
print("ImageAsset CGT commits, live name edits and silent restoration: PASS")

# The process environment and both legacy shares are not catalog authorities.
for configured in (None, old, previous, "//artist-server/custom-projects", "D:/custom-projects"):
    env = dict(os.environ)
    env.pop("HMB_IMAGE_PROJECTS_ROOT", None)
    if configured is not None:
        env["HMB_IMAGE_PROJECTS_ROOT"] = configured
    code = "import HMBImageAssetLibrary as m; assert m._default_state()['catalog_root'].rstrip('/')==" + repr(new)
    subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, env=env, check=True)
print("ImageAsset P: catalog, retired share relocation, saved identity and environment isolation: PASS")

if os.name == "nt":
    from unittest.mock import patch
    drive = Path("P:/")
    asset = drive / "projects/Vendor/Ai_Ct_image"
    for target in (Path("//192.168.200.19/v"), Path("//external-artist/art")):
        def mapped_resolve(path, *, strict=False):
            if path == drive:
                return target
            if path == asset:
                return target / asset.relative_to(drive)
            raise AssertionError(path)
        with patch.object(Path, "resolve", mapped_resolve):
            assert module._resolve_image_path(asset) == asset
            key = module._asset_manifest_cache_root_key(asset)
            assert key == os.path.normcase(str(target / asset.relative_to(drive)))
            module._ASSET_PROJECT_CACHE_UIDS[(key, "sample-signature")] = "test"
            module._invalidate_project_cache_uid(asset)
            assert (key, "sample-signature") not in module._ASSET_PROJECT_CACHE_UIDS
        escaped = Path("//different-mount/private/hidden.png")
        with patch.object(Path, "resolve", lambda path, **kw: target if path == drive else escaped):
            assert module._resolve_image_path(asset / "redirect") == escaped
    attempted = []
    def unmapped(path, *, strict=False):
        attempted.append(path)
        raise FileNotFoundError(path)
    with patch.object(Path, "resolve", unmapped), patch.object(Path, "is_dir", return_value=False):
        for address in (mapped, previous, old):
            attempted.clear()
            try:
                module._discover_project_catalog(address)
            except ValueError as exc:
                assert str(Path(mapped)) in str(exc) and attempted == [Path(mapped)]
            else:
                raise AssertionError("An unavailable P: catalog was accepted")
    print("Mapped storage I/O, remap cache isolation, containment and unavailable drive: PASS")
