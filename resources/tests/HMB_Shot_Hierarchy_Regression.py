"""Independent execution slots, atomic hierarchy edits and immutable receipts.

All names/media/account IDs are synthetic. No CGT/Broker/provider calls.
"""
from __future__ import annotations
import copy
from itertools import combinations, permutations
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest import mock
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hmb_image_asset_detached_fixture import initialize_detached_image_asset
import _hmb_shot_routing as routing
import HMBImageAssetLibrary as image

checks = 0
def rejects(action):
    global checks
    try:
        action()
    except ValueError:
        checks += 1
        return
    raise AssertionError('Invalid hierarchy was accepted')

base = image._default_state()
base.update(project_root='C:/fixture/project/Ai_Ct_image/project', project_id='fixture', project_uid='fixture-project')
slot = base['shot_routing']['shots'][0]['shot_uuid']
base['shot_routing']['shots'][0]['selected_source_uids'] = ['fixture-source']
base['historical_unknown_task'] = {'task_id': 'fixture-retained-task', 'result': 'unchanged'}

def member(i, target=None, name=None):
    identity = str(uuid4())
    parsed = routing.hierarchy_parse_name(name or f'e201s{i:03d}c001__')
    return dict(member_id='manual:' + identity, origin='manual', manual_uuid=identity,
                source_name=parsed['source_name'], canonical_name=parsed['canonical_name'],
                gp_shot_uuid=target or str(uuid4()), parent_id=None, selection_order=i,
                cgt_task_id=None, artist=None, status=None)

def request(state, members, prior=None):
    prior = prior if prior is not None else state.get('shot_hierarchy', {})
    return dict(schema=routing.SHOT_HIERARCHY_REQUEST_SCHEMA, version=1,
                expected_generation=state['shot_routing']['generation'], expected_binding_revision=prior.get('revision', 0),
                removed_member_ids=[row['member_id'] for row in prior.get('members', []) if not any(item['member_id'] == row['member_id'] for item in members)],
                binding=dict(schema=routing.SHOT_HIERARCHY_SCHEMA, version=1,
                    binding_id=prior.get('binding_id', str(uuid4())), revision=prior.get('revision', 0) + 1,
                    project_identity=routing.hierarchy_project_key(state), channel_uuid=state['shot_routing']['channel_uuid'],
                    cgt_account_id=None, members=copy.deepcopy(members)))

members = [member(i, slot if i == 1 else None) for i in range(1, 6)]
members[1]['parent_id'] = members[0]['member_id']
members[3]['parent_id'] = members[2]['member_id']
original = copy.deepcopy(base)
command = request(base, members)
updated = routing.apply_shot_hierarchy_edit(base, command)
assert base == original, 'Pure preparation mutated the live graph'
assert len(updated['shot_routing']['shots']) == 5
assert len({row['shot_uuid'] for row in updated['shot_routing']['shots']}) == 5
assert updated['shot_routing']['shots'][0]['selected_source_uids'] == ['fixture-source']
assert updated['historical_unknown_task'] == base['historical_unknown_task']
expected = ['e201_s001c001-s002c001__', 'e201s002c001__', 'e201_s003c001-s004c001__', 'e201s004c001__', 'e201s005c001__']
assert [row['name'] for row in updated['shot_routing']['shots']] == expected
checks += 6

# Every root count and executable count; an empty default is not silently reused.
for count in range(6):
    rows = [member(i, slot if i == 1 else None) for i in range(1, count + 1)]
    result = routing.apply_shot_hierarchy_edit(base, request(base, rows))
    assert len(result['shot_routing']['shots']) == max(1, count)
    checks += 1
rejects(lambda: routing.apply_shot_hierarchy_edit(base, request(base, [member(i) for i in range(1, 6)])))
rejects(lambda: routing.apply_shot_hierarchy_edit(base, request(base, [member(i) for i in range(1, 7)])))
again = routing.apply_shot_hierarchy_edit(updated, request(updated, members))
assert again == updated
checks += 1

for mutate in [
    lambda rows: rows[0].update(parent_id=rows[0]['member_id']),
    lambda rows: rows[0].update(parent_id=rows[1]['member_id']),
    lambda rows: rows[4].update(parent_id='missing'),
    lambda rows: rows[4].update(gp_shot_uuid=rows[0]['gp_shot_uuid']),
    lambda rows: rows[4].update(member_id=rows[0]['member_id']),
    lambda rows: rows[4].update(canonical_name=rows[0]['canonical_name'], source_name=rows[0]['source_name']),
    lambda rows: rows[4].update(origin='cgt', cgt_task_id='unverified-task'),
    lambda rows: rows[4].update(source_name='e202s005c001__', canonical_name='e202s005c001__'),
]:
    invalid = copy.deepcopy(members); mutate(invalid)
    before = copy.deepcopy(updated)
    rejects(lambda: routing.apply_shot_hierarchy_edit(updated, request(updated, invalid)))
    assert updated == before

# No child can own a group, even if the prospective parent comes later in
# selection order. Unchanged legacy saves can still be read and corrected.
nested_members = copy.deepcopy(members)
nested_members[2]['parent_id'] = nested_members[1]['member_id']
nested_request = request(updated, nested_members)
rejects(lambda: routing.apply_shot_hierarchy_edit(updated, nested_request))
rejects(lambda: routing.rebase_shot_hierarchy_edit(updated, dict(nested_request,
    expected_structure=routing.shot_hierarchy_edit_structure(updated))))
backwards = copy.deepcopy(members)
backwards[0]['parent_id'] = backwards[3]['member_id']
rejects(lambda: routing.apply_shot_hierarchy_edit(updated, request(updated, backwards)))
nested = copy.deepcopy(updated)
nested['shot_hierarchy'] = nested_request['binding']
legacy_names = [
    'e201_s001c001-s002c001__', 'e201_s002c001-s003c001__',
    'e201_s003c001-s004c001__', 'e201s004c001__', 'e201s005c001__']
for row, name in zip(nested['shot_routing']['shots'], legacy_names):
    row['name'] = name
restored_legacy = image._normalize_state(json.dumps(nested))
assert [row['name'] for row in restored_legacy['shot_routing']['shots']] == legacy_names
assert nested['shot_hierarchy']['members'][1]['parent_id'] == members[0]['member_id']
assert [row['shot_uuid'] for row in nested['shot_routing']['shots']] == [row['shot_uuid'] for row in updated['shot_routing']['shots']]
assert nested['shot_routing']['shots'][0]['selected_source_uids'] == ['fixture-source']
assert nested['historical_unknown_task'] == updated['historical_unknown_task']
assert restored_legacy['shot_hierarchy'] == nested['shot_hierarchy']
rejects(lambda: routing.apply_shot_hierarchy_edit(nested, request(nested, nested_members)))
siblings = copy.deepcopy(nested_members)
for item in siblings[1:]:
    item['parent_id'] = siblings[0]['member_id']
corrected = routing.apply_shot_hierarchy_edit(nested, dict(request(nested, siblings),
    expected_structure=routing.shot_hierarchy_edit_structure(nested)))
assert corrected['shot_hierarchy']['members'] == siblings
assert [row['name'] for row in corrected['shot_routing']['shots']] == [
    'e201_s001c001-s002c001-s003c001-s004c001-s005c001__', *[row['canonical_name'] for row in siblings[1:]]]
assert corrected['shot_routing']['shots'][0]['selected_source_uids'] == ['fixture-source']
assert nested['shot_hierarchy']['members'] == nested_members
for child_index, parent_index in [(0, 3), (1, 2), (2, 3), (3, 3)]:
    invalid = copy.deepcopy(nested_members)
    invalid[child_index]['parent_id'] = invalid[parent_index]['member_id']
    rejects(lambda: routing.apply_shot_hierarchy_edit(nested, request(nested, invalid)))
assert routing.apply_shot_hierarchy_edit(nested, request(nested, members))['shot_hierarchy']['members'] == members
checks += 11

invalid = request(updated, members); invalid['expected_generation'] -= 1
rejects(lambda: routing.apply_shot_hierarchy_edit(updated, invalid))
invalid = request(updated, members); invalid['binding']['project_identity'] = 'different-project'
rejects(lambda: routing.apply_shot_hierarchy_edit(updated, invalid))
rejects(lambda: routing.apply_shot_hierarchy_edit(updated, request(updated, members[1:])))
unacknowledged = request(updated, [])
unacknowledged['removed_member_ids'] = []
rejects(lambda: routing.apply_shot_hierarchy_edit(updated, unacknowledged))
all_released = routing.apply_shot_hierarchy_edit(updated, request(updated, []))
assert len(all_released['shot_routing']['shots']) == 5
other_project = dict(updated, project_root='C:/fixture/other-project')
rejects(lambda: routing.apply_shot_hierarchy_edit(other_project, request(other_project, members)))
other_cleared = routing.apply_shot_hierarchy_edit(other_project, request(other_project, []))
assert other_cleared['shot_hierarchy']['members'] == []
checks += 2

# Detach/move and root removal preserve the five native media/execution slots.
moved = copy.deepcopy(members); moved[1]['parent_id'] = members[2]['member_id']
detached = routing.apply_shot_hierarchy_edit(updated, request(updated, moved))
assert detached['shot_routing']['shots'][0]['name'] == members[0]['canonical_name']
assert detached['shot_routing']['shots'][2]['name'] == 'e201_s003c001-s002c001-s004c001__'
remaining = copy.deepcopy(moved); remaining[1]['parent_id'] = None; remaining[3]['parent_id'] = None
unparented = routing.apply_shot_hierarchy_edit(detached, request(detached, remaining))
released = routing.apply_shot_hierarchy_edit(unparented, request(unparented, []))
assert len(released['shot_routing']['shots']) == 5
assert released['shot_hierarchy']['members'] == []
assert [row['name'] for row in released['shot_routing']['shots']] == [row['canonical_name'] for row in members]
checks += 5

# A v2 manager command identifies the execution slots separately from the
# members. Old workflows can have unbound slots with images of their own.
def manager_request(state, remove=(), additions=()):
    prior = state['shot_hierarchy']
    shots = state['shot_routing']['shots']
    removed = [shots[number - 1] for number in remove]
    revisions = {row['shot_uuid']: row['revision'] for row in removed}
    remaining = [row for row in prior['members'] if row['gp_shot_uuid'] not in revisions]
    chosen = [dict(row, selection_order=i) for i, row in enumerate([*remaining, *additions], 1)]
    edit = request(state, chosen)
    if prior['version'] == 2:
        scope = prior['cgt_scope'] if any(row['origin'] == 'cgt' for row in chosen) else None
        edit['binding'].update(version=2, cgt_scope=copy.deepcopy(scope),
                               cgt_account_id=scope['account_id'] if scope else None)
    return dict(edit, version=2, expected_structure=routing.shot_hierarchy_edit_structure(state),
                removed_shot_uuids=list(revisions), removed_shot_revisions=revisions)


def manager_fixture():
    state = copy.deepcopy(unparented)
    scope = dict(origin='https://fixture.invalid', project_id=str(uuid4()), project_db='fixture',
                 module='shot', module_type='task', pipeline_id=str(uuid4()), account_id=str(uuid4()))
    state['shot_hierarchy'].update(version=2, cgt_scope=scope, cgt_account_id=scope['account_id'])
    for i, row in enumerate(state['shot_hierarchy']['members'], 1):
        row['cgt_identity'] = None
        if i in (2, 4):
            task = str(uuid4())
            row.update(origin='cgt', member_id='cgt:' + task, cgt_task_id=task, artist='Fixture', status='Wait',
                       cgt_identity=dict(task_id=task, pipeline_id=scope['pipeline_id'], entity_id=str(uuid4())))
    for i, row in enumerate(state['shot_routing']['shots'], 1):
        selected = [f'own-{i}']
        if i in (3, 5):
            selected.insert(0, 'shared')
        if i == 3:
            selected.append('bash')
        row.update(revision=i, selected_source_uids=selected, media_count=len(selected),
                   metadata_sha256=str(i) * 64, media_sha256=str(9 - i) * 64,
                   dismissed_image_link_uids=[f'dismissed-{i}'], image_link_notices=[{'uid': f'notice-{i}'}])
    # Selection order intentionally differs from asset storage and shot order.
    ordered = ['own-5', 'bash', 'own-2', 'shared', 'own-3', 'own-1', 'own-4', 'unrelated']
    state['assets'] = list(reversed([dict(source_uid=uid, selected=True, selection_order=i)
                                     for i, uid in enumerate(ordered, 1)]))
    state['status'] = dict(selected_count=len(ordered))
    state['image_bash_workspace'] = dict(workspace_id=str(uuid4()), revision=2,
        instances=[dict(instance_id=str(uuid4()), source_uid='bash')])
    return state


full = manager_fixture()
ids = [row['shot_uuid'] for row in full['shot_routing']['shots']]
assert routing.apply_shot_hierarchy_edit(full, manager_request(full)) == full
matrix_cases = 0
for count in range(1, 5):
    for removed in combinations(range(1, 6), count):
        kept = [i for i in range(1, 6) if i not in removed]
        command_v2 = manager_request(full, removed)
        for active in range(1, 6):
            state = copy.deepcopy(full)
            state['shot_routing']['active_shot_uuid'] = ids[active - 1]
            before = copy.deepcopy(state)
            after = routing.apply_shot_hierarchy_edit(state, command_v2)
            assert state == before, (removed, active, 'mutated source')
            target = next((i for i in kept if i >= active), kept[-1])
            result_route = after['shot_routing']
            assert result_route['active_shot_uuid'] == ids[target - 1], (removed, active)
            assert result_route['generation'] == before['shot_routing']['generation'] + 1
            assert after['shot_hierarchy'] == command_v2['binding']
            assert [m['gp_shot_uuid'] for m in after['shot_hierarchy']['members']] == [ids[i - 1] for i in kept]
            assert len(result_route['shots']) == len(kept)
            for new_number, old_number in enumerate(kept, 1):
                old = before['shot_routing']['shots'][old_number - 1]
                expected_row = dict(old)
                if new_number != old_number:
                    expected_row.update(number=new_number, revision=old['revision'] + 1,
                                        media_count=0, metadata_sha256='', media_sha256='')
                assert result_route['shots'][new_number - 1] == expected_row, (removed, active, old_number)
            deselected = {f'own-{i}' for i in removed}
            if {3, 5}.issubset(removed):
                deselected.add('shared')
            expected_order = [a['source_uid'] for a in reversed(before['assets']) if a['source_uid'] not in deselected]
            assert after['status']['selected_count'] == len(expected_order)
            assert [a['source_uid'] for a in after['assets']] == [a['source_uid'] for a in before['assets']]
            for asset in after['assets']:
                uid = asset['source_uid']
                assert asset['selected'] is (uid in expected_order)
                assert asset['selection_order'] == (expected_order.index(uid) + 1 if uid in expected_order else 0)
            assert after['image_bash_workspace'] == before['image_bash_workspace']
            assert after['historical_unknown_task'] == before['historical_unknown_task']
            matrix_cases += 1
assert matrix_cases == 150
checks += matrix_cases

# Every drag permutation retains the same execution, hierarchy and media
# owners. The one unchanged permutation must not advance any revision.
ordered_fixture = copy.deepcopy(full)
ordered_fixture['shot_routing']['active_shot_uuid'] = ids[2]
prior_members = {row['gp_shot_uuid']: row for row in ordered_fixture['shot_hierarchy']['members']}
order_cases = 0
for order in permutations(ids):
    edit = dict(manager_request(ordered_fixture), ordered_shot_uuids=list(order))
    before = copy.deepcopy(edit)
    reordered = routing.apply_shot_hierarchy_edit(ordered_fixture, edit)
    assert edit == before
    assert image._is_local_shot_confirmation(ordered_fixture['shot_hierarchy'], edit)
    assert reordered['shot_routing']['active_shot_uuid'] == ids[2]
    assert reordered['shot_routing']['generation'] == full['shot_routing']['generation'] + (list(order) != ids)
    assert reordered['shot_hierarchy']['revision'] == full['shot_hierarchy']['revision'] + (list(order) != ids)
    assert reordered['assets'] == full['assets'] and reordered['image_bash_workspace'] == full['image_bash_workspace']
    assert reordered['historical_unknown_task'] == full['historical_unknown_task']
    for number, uid in enumerate(order, 1):
        old = full['shot_routing']['shots'][ids.index(uid)]
        expected_row = old if number == old['number'] else dict(
            old, number=number, revision=old['revision'] + 1, metadata_sha256='', media_sha256='', media_count=0)
        assert reordered['shot_routing']['shots'][number - 1] == expected_row
        assert reordered['shot_hierarchy']['members'][number - 1] == dict(prior_members[uid], selection_order=number)
    order_cases += 1
assert order_cases == 120
checks += order_cases
rejects(lambda: routing.apply_shot_hierarchy_edit(reordered, edit))
rejects(lambda: routing.apply_shot_hierarchy_edit(updated, dict(request(updated, members), ordered_shot_uuids=ids)))
for invalid_order in (None, {}, [], ids[:-1], ids + [ids[0]], ids[:-1] + [ids[0]],
                      ids[:-1] + [str(uuid4())], ids[:-1] + [[]], ids[:-1] + [True]):
    rejects(lambda: routing.apply_shot_hierarchy_edit(full, dict(manager_request(full), ordered_shot_uuids=invalid_order)))
rejects(lambda: routing.apply_shot_hierarchy_edit(full, dict(manager_request(full, (3,)), ordered_shot_uuids=ids)))
for change in ({'artist': 'Another'}, {'manual_uuid': str(uuid4())}, {'parent_id': prior_members[ids[0]]['member_id']}):
    modified = copy.deepcopy(edit)
    modified['binding']['members'][1].update(change)
    assert not image._is_local_shot_confirmation(full['shot_hierarchy'], modified)
assert not image._is_local_shot_confirmation(dict(full['shot_hierarchy'], project_identity='other'), edit)
assert not image._is_local_shot_confirmation(full['shot_hierarchy'], manager_request(full))
checks += 5

# At capacity, removals make room in the same transaction. Adding the same
# CGT code again after confirmation must not restore the old slot's inputs.
fresh = [dict(member(i), cgt_identity=None) for i in (6, 7)]
refilled = routing.apply_shot_hierarchy_edit(full, manager_request(full, (5, 3), fresh))
kept_ids = [ids[0], ids[1], ids[3]]
assert [s['shot_uuid'] for s in refilled['shot_routing']['shots']] == kept_ids + [m['gp_shot_uuid'] for m in fresh]
assert all(not s['selected_source_uids'] and s['revision'] == 0 for s in refilled['shot_routing']['shots'][3:])
combined_order = [fresh[1]['gp_shot_uuid'], ids[3], ids[1], fresh[0]['gp_shot_uuid'], ids[0]]
combined = dict(manager_request(full, (3, 5), fresh), ordered_shot_uuids=combined_order)
assert not image._is_local_shot_confirmation(full['shot_hierarchy'], combined)
arranged = routing.apply_shot_hierarchy_edit(full, combined)
assert [s['shot_uuid'] for s in arranged['shot_routing']['shots']] == combined_order
assert [m['gp_shot_uuid'] for m in arranged['shot_hierarchy']['members']] == combined_order
assert [s['revision'] for s in arranged['shot_routing']['shots']] == [0, 5, 3, 0, 2]
assert arranged['shot_routing']['shots'][1]['selected_source_uids'] == ['own-4']
checks += 5
cut = manager_request(full, (4,))
reduced = routing.apply_shot_hierarchy_edit(full, cut)
returning = dict(full['shot_hierarchy']['members'][3], gp_shot_uuid=str(uuid4()), manual_uuid=str(uuid4()))
restored_cut = routing.apply_shot_hierarchy_edit(reduced, manager_request(reduced, additions=[returning]))
last = restored_cut['shot_routing']['shots'][-1]
assert last['shot_uuid'] == returning['gp_shot_uuid'] and last['shot_uuid'] not in ids
assert last['name'] == returning['canonical_name'] and not last['selected_source_uids']
assert restored_cut['shot_hierarchy']['members'][-1]['cgt_identity'] == returning['cgt_identity']
checks += 5

# Unbound legacy slots remain individually manageable. Only default display
# names follow their new position. Do not discard a custom name on compaction.
legacy = copy.deepcopy(released)
legacy['shot_routing']['shots'][3].update(name='Shot 4', name_is_custom=False)
trimmed = routing.apply_shot_hierarchy_edit(legacy, manager_request(legacy, (3,)))
assert [s['name'] for s in trimmed['shot_routing']['shots']][-2:] == ['Shot 3', 'e201s005c001__']
assert trimmed['shot_hierarchy']['members'] == []
unbound_moved = routing.apply_shot_hierarchy_edit(legacy, dict(manager_request(legacy),
    ordered_shot_uuids=[ids[3], ids[1], ids[2], ids[0], ids[4]]))
assert unbound_moved['shot_hierarchy']['members'] == []
assert unbound_moved['shot_routing']['shots'][0]['name'] == 'Shot 1'
assert unbound_moved['shot_routing']['shots'][3]['name'] == 'e201s001c001__'
assert unbound_moved['shot_routing']['generation'] == legacy['shot_routing']['generation'] + 1
# A representative may appear after its children. Keep parent IDs, and
# derive the group name from the newly selected child order.
reversed_group = routing.apply_shot_hierarchy_edit(corrected, dict(manager_request(corrected),
    ordered_shot_uuids=ids[::-1]))
assert reversed_group['shot_routing']['shots'][-1]['name'] == 'e201_s001c001-s005c001-s004c001-s003c001-s002c001__'
assert all(child['parent_id'] == members[0]['member_id'] for child in reversed_group['shot_hierarchy']['members'][:-1])
assert reversed_group['shot_routing']['shots'][-1]['revision'] == corrected['shot_routing']['shots'][0]['revision'] + 1
checks += 7
rejects(lambda: routing.apply_shot_hierarchy_edit(legacy, manager_request(legacy, additions=[member(6)])))

# Removing a parent requires an explicit reassignment. Renaming and moving
# the surviving representative together must increment its revision once.
regroup = manager_request(updated, (1,))
rejects(lambda: routing.apply_shot_hierarchy_edit(updated, regroup))
regroup['binding']['members'][0]['parent_id'] = members[2]['member_id']
grouped = routing.apply_shot_hierarchy_edit(updated, regroup)
representative = grouped['shot_routing']['shots'][1]
assert representative['shot_uuid'] == ids[2] and representative['name'] == 'e201_s003c001-s002c001-s004c001__'
assert representative['revision'] == updated['shot_routing']['shots'][2]['revision'] + 1
assert grouped['shot_hierarchy']['members'][0]['parent_id'] == members[2]['member_id']
checks += 5

# Confirmation is single-use. Reject stale deletions and conflicting intent
# without accepting a partial removal, even when the hierarchy was unchanged.
snapshot = copy.deepcopy(full)
rejects(lambda: routing.apply_shot_hierarchy_edit(reduced, cut))
changed = copy.deepcopy(full)
changed['shot_routing']['shots'][3]['revision'] += 1
rejects(lambda: routing.apply_shot_hierarchy_edit(changed, cut))
forged_owner = copy.deepcopy(cut)
forged_owner['binding']['members'][1]['cgt_identity']['entity_id'] = str(uuid4())
rejects(lambda: routing.apply_shot_hierarchy_edit(full, forged_owner))
forged_slot = copy.deepcopy(cut)
forged_slot['binding']['members'][0]['gp_shot_uuid'] = str(uuid4())
rejects(lambda: routing.apply_shot_hierarchy_edit(full, forged_slot))

# Status refreshes during an open dialog must be retained on surviving cuts.
refreshed = copy.deepcopy(full)
refreshed['shot_routing']['generation'] += 1
refreshed['shot_hierarchy']['revision'] += 1
refreshed['shot_hierarchy']['members'][1]['status'] = 'Work'
rebased = routing.apply_shot_hierarchy_edit(refreshed, cut)
assert rebased['shot_hierarchy']['members'][1]['status'] == 'Work'
assert rebased['shot_hierarchy']['revision'] == refreshed['shot_hierarchy']['revision'] + 1
assert rebased['shot_routing']['generation'] == refreshed['shot_routing']['generation'] + 1
assert cut['binding']['members'][1]['status'] == 'Wait'
checks += 4

invalid_v2 = manager_request(full, (1,))
unknown = str(uuid4())
for bad in (
    {k: v for k, v in invalid_v2.items() if k != 'expected_structure'},
    dict(invalid_v2, removed_member_ids=[]),
    dict(invalid_v2, removed_shot_uuids=[], removed_shot_revisions={}),
    dict(invalid_v2, removed_shot_uuids=[ids[0], ids[0]]),
    dict(invalid_v2, removed_shot_uuids=[unknown], removed_shot_revisions={unknown: 1}),
    dict(invalid_v2, removed_shot_revisions={ids[0]: True}),
    dict(invalid_v2, removed_shot_revisions={ids[0]: 1, ids[1]: 2}),
    dict(invalid_v2, removed_shot_uuids=ids[:2], removed_shot_revisions={ids[0]: 1, ids[1]: 2}),
    dict(invalid_v2, unexpected_field=str(uuid4())),
):
    rejects(lambda: routing.apply_shot_hierarchy_edit(full, bad))

# Neither bulk removal nor a direct request for the sole survivor may
# silently replace the final shot or discard its inputs.
rejects(lambda: routing.apply_shot_hierarchy_edit(full, manager_request(full, range(1, 6))))
assert full == snapshot
sole = routing.apply_shot_hierarchy_edit(full, manager_request(full, (1, 2, 3, 5)))
sole_before = copy.deepcopy(sole)
rejects(lambda: routing.apply_shot_hierarchy_edit(sole, manager_request(sole, (1,))))
assert sole == sole_before and sole['shot_routing']['active_shot_uuid'] == ids[3]
checks += 2

# Exact source context is distinct from the execution name; s identifies a
# shot, c identifies its split. Parsing a name never manufactures a CGT Task.
for text in ['e201/e201s001c001__', 'e201s001c002__', '수동_이름__']:
    parsed = routing.hierarchy_parse_name(text)
    assert parsed['source_name'] == text
    assert '/' not in parsed['canonical_name']
    checks += 1
assert routing.hierarchy_parse_name('e201s001c002__')['shot'] == 's001'
assert routing.hierarchy_parse_name('e201s001c002__')['split_cut'] == 'c002'
for text in ['', ' x', 'x ', 'x\nname', 'a/b', '../a', 'x' * 129, '😀' * 65, 'a  b', 'e202/e201s001c001__']:
    rejects(lambda: routing.hierarchy_parse_name(text))
long = [member(1, slot, 'x' * 70), member(2, name='y' * 70)]
long[1]['parent_id'] = long[0]['member_id']
rejects(lambda: routing.apply_shot_hierarchy_edit(base, request(base, long)))

# Real ImageAsset serializer, reset, compact host command and legacy restore.
wire_state = copy.deepcopy(updated)
wire_state['assets'] = []
wire_state['shot_routing']['shots'][0]['selected_source_uids'] = []
wire_state = image._normalize_state(wire_state)
saved = json.dumps(wire_state, ensure_ascii=False)
restored = image._normalize_state(saved)
assert restored['shot_hierarchy'] == wire_state['shot_hierarchy']
assert [row['name'] for row in restored['shot_routing']['shots']] == expected
reset = image._reset_image_asset_state_preserving_shot_media(restored)
assert reset['shot_hierarchy'] == restored['shot_hierarchy']
assert not image._normalize_state({})['shot_hierarchy']
host = image.HMBImageAssetLibrary.__new__(image.HMBImageAssetLibrary)
initialize_detached_image_asset(host, image, state=base, name='ShotHierarchyHostFixture')
edit = dict(schema=image.IMAGE_ASSET_EDIT_SCHEMA, version=1, ui_edit_revision=1, scan_revision=0,
            widget_runtime_lease=host._hmb_widget_runtime_lease,
            catalog_identity={field: image._normalize_state(base)[field] for field in ('catalog_root', 'project_root', 'project_uid', 'project_cache_uid', 'manifest_signature', 'folder_signature', 'scan_revision')},
            selected_source_uids=[], edits={'shot_hierarchy_request': command})
foreign_edit = copy.deepcopy(edit)
foreign_edit[image.WIDGET_RUNTIME_LEASE_KEY] = str(uuid4())
rejects(lambda: host._expand_widget_edit(foreign_edit))
forged = dict(nested, widget_runtime_lease=host._hmb_widget_runtime_lease)
rejects(lambda: host._expand_widget_edit(forged))
rejects(lambda: host._expand_widget_edit(dict(edit, edits={'shot_hierarchy_request':request(base, nested_members)})))
prepared = image._normalize_state(host._expand_widget_edit(edit))
assert prepared['shot_hierarchy']['members'] == members
assert [row['name'] for row in prepared['shot_routing']['shots']] == expected
assert 'shot_hierarchy_request' not in prepared
checks += 7

# Manual Shot management is available before project discovery or CGT login.
# Its existing native slot owns the edit, and first project selection adopts
# only the previously empty manual scope without replacing that slot.
unselected = image._normalize_state({})
manual_slot = unselected['shot_routing']['shots'][0]['shot_uuid']
manual_rows = [member(1, manual_slot, 'local_shot')]
local = routing.apply_shot_hierarchy_edit(unselected, request(unselected, manual_rows))
assert local['shot_hierarchy']['project_identity'] == ''
assert local['shot_routing']['shots'][0]['shot_uuid'] == manual_slot
assert image._normalize_state(json.dumps(local))['shot_hierarchy'] == local['shot_hierarchy']
renamed_rows = copy.deepcopy(manual_rows)
renamed_rows[0].update(source_name='renamed_local_shot', canonical_name='renamed_local_shot')
renamed = routing.apply_shot_hierarchy_edit(local, request(local, renamed_rows))
assert renamed['shot_routing']['shots'][0]['name'] == 'renamed_local_shot'
assert renamed['shot_routing']['shots'][0]['shot_uuid'] == manual_slot
assert renamed['shot_routing']['shots'][0]['selected_source_uids'] == local['shot_routing']['shots'][0]['selected_source_uids']
with tempfile.TemporaryDirectory(prefix='hmb-shot-hierarchy-') as directory:
    projects = Path(directory).resolve()
    project_root = projects / 'superwings12' / 'Ai_Ct_image'
    project_root.mkdir(parents=True)
    unselected_catalog = dict(renamed, catalog_root=projects.as_posix(), projects=[dict(
        project_id='superwings12', project_uid='fixture-project', name='superwings12', path=project_root.as_posix())])
    synthetic_scan = dict(project_root=project_root.as_posix(), project_id='superwings12',
        project_uid='fixture-project', project_cache_uid='', manifest_signature='', folder_signature='',
        folders=[], assets=[], warnings=[])
    with (mock.patch.object(image, 'PRODUCTION_PROJECTS_ROOT', projects.as_posix()),
          mock.patch.object(image, '_adopt_shared_catalog_snapshot', return_value=None),
          mock.patch.object(image, '_scan_project_assets', return_value=synthetic_scan)):
        selected_project = image._select_catalog_project(unselected_catalog, synthetic_scan['project_root'])
assert selected_project['shot_hierarchy']['project_identity'] == routing.hierarchy_project_key(selected_project)
assert selected_project['shot_hierarchy']['members'] == renamed['shot_hierarchy']['members']
assert selected_project['shot_routing']['shots'] == renamed['shot_routing']['shots']
assert image._normalize_state(json.dumps(selected_project))['shot_hierarchy'] == selected_project['shot_hierarchy']
changed_again = copy.deepcopy(renamed_rows)
changed_again[0].update(source_name='second_local_name', canonical_name='second_local_name')
after_selection = routing.apply_shot_hierarchy_edit(selected_project, request(selected_project, changed_again))
assert after_selection['shot_routing']['shots'][0]['name'] == 'second_local_name'
assert renamed['shot_hierarchy']['project_identity'] == '', 'Project adoption mutated the prior saved state'
checks += 13
print(json.dumps({'status':'PASS', 'checks': checks, 'independent_slots':5,
                  'manager_removal_cases':matrix_cases, 'manager_order_cases':order_cases,
                  'paid_requests':0, 'cgt_writes':0}))
