"""Compact edits cannot replace catalog authority or roll back Shot ownership."""
from __future__ import annotations
import copy
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hmb_image_asset_detached_fixture import initialize_detached_image_asset
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import HMBImageAssetLibrary as image

state = image._default_state()
state.update(project_uid='project-uid', project_cache_uid='cache-uid',
             manifest_signature='manifest-one', folder_signature='folder-one', scan_revision=7)
state['assets'] = [dict(asset_library_id=f'library-{i}', asset_id=f'asset-{i}', source_uid=f'source-{i}',
                        source_kind='project', registered=True, path=f'C:/fixture/{i}.png',
                        image_name=f'Asset {i}', selected=i == 0, selection_order=1 if i == 0 else 0)
                   for i in range(1000)]
state = image._normalize_state(state)
node = image.HMBImageAssetLibrary.__new__(image.HMBImageAssetLibrary)
node.name = 'ImageAssetCompactEditFixture'
state = initialize_detached_image_asset(node, image, state=state)
node._accept_widget_state_baseline(state)
state = json.loads(node._hmb_last_accepted_widget_state)
source0, source1 = [asset['source_uid'] for asset in state['assets'][:2]]
routing = copy.deepcopy(state['shot_routing'])
routing['shots'][0]['selected_source_uids'] = [source1, source0]
routing['shots'][0]['revision'] += 1
routing['generation'] += 1
edit = dict(schema=image.IMAGE_ASSET_EDIT_SCHEMA, version=1, scan_revision=7, ui_edit_revision=1,
            widget_runtime_lease=node._hmb_widget_runtime_lease,
            catalog_identity={field:state[field] for field in ('catalog_root', 'project_root', 'project_uid',
                'project_cache_uid', 'manifest_signature', 'folder_signature', 'scan_revision')},
            selected_source_uids=[source1, source0], edits=dict(search='hero', shot_routing=routing))
merged = node._expand_widget_edit(edit)
assert len(merged['assets']) == 1000
assert merged['assets'][0]['path'] == state['assets'][0]['path']
assert merged['assets'][1]['selection_order'] == 1 and merged['assets'][0]['selection_order'] == 2
assert merged['shot_routing']['shots'][0]['shot_uuid'] == state['shot_routing']['shots'][0]['shot_uuid']
assert merged['search'] == 'hero'
assert len(json.dumps(edit)) < len(json.dumps(state)) / 20

def rejected(payload):
    prior = node._hmb_last_accepted_widget_state
    try:
        node._expand_widget_edit(payload)
    except ValueError:
        assert node._hmb_last_accepted_widget_state == prior
        return
    raise AssertionError('Invalid compact edit accepted')

for field in ('project_uid', 'project_cache_uid', 'manifest_signature', 'folder_signature', 'scan_revision'):
    stale = copy.deepcopy(edit)
    stale['catalog_identity'][field] = 6 if field == 'scan_revision' else 'other-owner'
    rejected(stale)
unknown = copy.deepcopy(edit); unknown['selected_source_uids'].append('missing-source'); rejected(unknown)
for field in ('assets', 'projects', 'project_root'):
    forged = copy.deepcopy(edit); forged['edits'][field] = []; rejected(forged)
wrong = copy.deepcopy(edit); wrong['edits']['shot_routing']['channel_uuid'] = 'different-channel'; rejected(wrong)
same_row = copy.deepcopy(edit)
same_row['edits']['shot_routing']['shots'][0]['revision'] = state['shot_routing']['shots'][0]['revision']
rejected(same_row)
node._accept_widget_state_baseline(merged)
older = copy.deepcopy(edit); older['ui_edit_revision'] = 0; rejected(older)
old_row = copy.deepcopy(edit); old_row['ui_edit_revision'] = 2
old_row['edits']['shot_routing']['shots'][0]['revision'] -= 1; rejected(old_row)

# The normal pre-set path emits a full canonical retained state, never an
# envelope in saved workflows. Legacy full payload hydration stays compatible.
node._hmb_state_syncing = False; node._hmb_restoring_widget_state = False
node._consume_pending_catalog_scan_result = lambda: None
node._consume_pending_thumbnail_result = lambda: None
node._consume_pending_catalog_probe_result = lambda: None
next_edit = copy.deepcopy(edit); next_edit['ui_edit_revision'] = 2
canonical = node.before_value_set(SimpleNamespace(name=image.WIDGET_STATE_PARAMETER), json.dumps(next_edit))
assert json.loads(canonical)['schema'] == image.STATE_SCHEMA
assert len(json.loads(canonical)['assets']) == 1000
assert node._expand_widget_edit(state)['assets'] == state['assets']

# A ready background probe can advance the accepted catalog inside the native
# before-set callback. Keep the clicked selection and the refreshed catalog.
accepted = json.loads(node._hmb_last_accepted_widget_state)
race_edit = copy.deepcopy(next_edit)
race_edit['ui_edit_revision'] += 1
race_row = race_edit['edits']['shot_routing']['shots'][0]
race_row['revision'] += 1
race_row['selected_source_uids'] = [source1]
race_edit['selected_source_uids'] = [source1]
refreshed = copy.deepcopy(accepted)
refreshed.update(scan_revision=8, folder_signature='now-ready')
refreshed['assets'][1]['image_name'] = 'From refreshed catalog'
node._consume_pending_catalog_probe_result = lambda: node._accept_widget_state_baseline(refreshed)
canonical = json.loads(node.before_value_set(SimpleNamespace(name=image.WIDGET_STATE_PARAMETER), race_edit))
assert canonical['scan_revision'] == 8 and canonical['folder_signature'] == 'now-ready'
assert canonical['assets'][1]['image_name'] == 'From refreshed catalog'
assert canonical['shot_routing']['shots'][0]['selected_source_uids'] == [source1]
assert canonical['ui_edit_revision'] == 3

rebase_compact = image.HMBImageAssetLibrary._rebase_compact_edit_after_catalog_completion
invalid_edits = [copy.deepcopy(race_edit) for _ in range(4)]
invalid_edits[0]['catalog_identity']['folder_signature'] = 'already-stale'
invalid_edits[1]['catalog_identity']['scan_revision'] = True
invalid_edits[2]['edits']['asset_cleanup_request'] = {'request_id': 'explicit-command'}
invalid_edits[3]['selected_source_uids'] = ['unknown-at-click']
for invalid in invalid_edits:
    assert rebase_compact(invalid, accepted, refreshed) == invalid
for key, changed in [('project_uid', 'different-project'), ('ui_edit_revision', 3), ('shot_routing', {})]:
    assert rebase_compact(race_edit, accepted, dict(refreshed, **{key: changed})) == race_edit

# A worker can publish before the native setter is entered, so no scan is
# drained by the setter. Only the exact prior catalog can carry this edit.
project_root = image.PRODUCTION_PROJECTS_ROOT + '/superwings12/Ai_Ct_image'
before_publication = dict(accepted, project_root=project_root, project_id='superwings12')
after_publication = dict(refreshed, project_root=project_root, project_id='superwings12')
queued_edit = copy.deepcopy(race_edit)
queued_edit['catalog_identity'] = {field: before_publication[field] for field in image.IMAGE_ASSET_EDIT_CATALOG_FIELDS}
node._ensure_scan_runtime_state()
node._current_state = lambda: json.loads(node._hmb_last_accepted_widget_state)
node._consume_pending_catalog_probe_result = lambda: None


def publish_catalog_first(snapshot, *, reset=True, preview=False):
    if reset:
        node._accept_widget_state_baseline(copy.deepcopy(before_publication))
        node._hmb_catalog_publication_history = ()
    original = node._hmb_last_accepted_widget_state

    def remember_publication(incoming, *, normalized=False, preserve_outputs=False):
        assert normalized
        assert preserve_outputs == preview
        node._accept_normalized_widget_state_baseline(incoming)
        return incoming

    with (patch.object(node, '_publish_state', remember_publication),
          patch.object(image, '_store_shared_catalog_snapshot', return_value=None)):
        if preview:
            node._publish_scanned_catalog_state(copy.deepcopy(snapshot), preserve_outputs=True)
        else:
            node._publish_completed_catalog_scan(copy.deepcopy(snapshot), 'refresh:catalog-first')
    assert node._hmb_catalog_publication_history[-1][0] == original


publish_catalog_first(after_publication)
canonical = json.loads(node.before_value_set(SimpleNamespace(name=image.WIDGET_STATE_PARAMETER), queued_edit))
assert canonical['scan_revision'] == 8 and canonical['folder_signature'] == 'now-ready'
assert canonical['project_root'] == project_root and canonical['catalog_root'] == image.PRODUCTION_PROJECTS_ROOT
assert canonical['assets'][1]['image_name'] == 'From refreshed catalog'
assert canonical['shot_routing']['shots'][0]['selected_source_uids'] == [source1]

publish_catalog_first(dict(after_publication, project_root=image.PRODUCTION_PROJECTS_ROOT + '/Katuri8/Ai_Ct_image',
                           project_id='katuri8', project_uid='another-project'))
rejected(queued_edit)
node._accept_widget_state_baseline(before_publication)
node._hmb_catalog_publication_history = ()
node._accept_widget_state_baseline(dict(after_publication, scan_revision=before_publication['scan_revision']))
rejected(queued_edit)
publish_catalog_first(after_publication)
for field, command in [('asset_registration_request', {'request_id': 'old-register'}),
                       ('site_settings_request', {'request_id': 'old-site', 'action': 'confirm'})]:
    old_command = copy.deepcopy(queued_edit)
    old_command['edits'][field] = command
    rejected(old_command)
removed_source = state['assets'][2]['source_uid']
publish_catalog_first(dict(after_publication, assets=[asset for asset in after_publication['assets']
                                                    if asset['source_uid'] != removed_source]))
old_source_edit = copy.deepcopy(queued_edit)
old_source_edit['selected_source_uids'].append(removed_source)
old_source_edit['edits']['shot_routing']['shots'][0]['selected_source_uids'].append(removed_source)
rejected(old_source_edit)

# A worker can finish a catalog refresh and publish fresh dependency hashes
# before the user-authored compact write reaches the retained node. The
# authoritative route still has the same owner, order, membership and revisions.
facts_publication = copy.deepcopy(after_publication)
facts_route = facts_publication['shot_routing']
image._apply_shot_routing_state_facts(facts_publication, dict(
    generation=facts_route['generation'] + 1,
    channel_uuid=facts_route['channel_uuid'], shots=copy.deepcopy(facts_route['shots']),
    ordered_assets=facts_publication['assets'],
))
publish_catalog_first(facts_publication)
canonical = json.loads(node.before_value_set(SimpleNamespace(name=image.WIDGET_STATE_PARAMETER), queued_edit))
assert canonical['scan_revision'] == 8
assert canonical['shot_routing']['shots'][0]['selected_source_uids'] == [source1]
assert canonical['shot_routing']['generation'] >= facts_route['generation']

unchanged_shot_edit = copy.deepcopy(queued_edit)
unchanged_shot_edit['selected_source_uids'] = [source1, source0]
unchanged_shot_edit['edits']['shot_routing'] = copy.deepcopy(before_publication['shot_routing'])
publish_catalog_first(facts_publication)
canonical = json.loads(node.before_value_set(SimpleNamespace(name=image.WIDGET_STATE_PARAMETER), unchanged_shot_edit))
assert canonical['shot_routing'] == facts_route

retargeted = copy.deepcopy(facts_publication)
retargeted['assets'][1]['path'] = 'C:/fixture/a-different-original.png'
publish_catalog_first(retargeted)
rejected(queued_edit)

renamed = copy.deepcopy(facts_publication)
renamed['shot_routing']['shots'][0].update(name='Actual externally authored rename', name_is_custom=True)
publish_catalog_first(renamed)
rejected(queued_edit)

second_publication = dict(facts_publication, scan_revision=9, folder_signature='second-ready')
publish_catalog_first(facts_publication)
publish_catalog_first(second_publication, reset=False)
canonical = json.loads(node.before_value_set(SimpleNamespace(name=image.WIDGET_STATE_PARAMETER), queued_edit))
assert canonical['scan_revision'] == 9 and canonical['folder_signature'] == 'second-ready'
assert canonical['shot_routing']['shots'][0]['selected_source_uids'] == [source1]

# Startup publishes a local cache preview carrying the saved scan clock. A
# click from the saved view must survive the preview and terminal verification,
# even if the worker started before publication and carries the preview clock.
cached_preview = dict(facts_publication, scan_revision=7, folder_signature='cached-preview')
fresh_after_preview = dict(second_publication, scan_revision=8)
publish_catalog_first(cached_preview, preview=True)
assert node._current_state()['scan_revision'] == 8
publish_catalog_first(fresh_after_preview, reset=False)
canonical = json.loads(node.before_value_set(SimpleNamespace(name=image.WIDGET_STATE_PARAMETER), queued_edit))
assert canonical['scan_revision'] == 9 and canonical['folder_signature'] == 'second-ready'
assert canonical['shot_routing']['shots'][0]['selected_source_uids'] == [source1]

publish_catalog_first(dict(retargeted, scan_revision=7), preview=True)
publish_catalog_first(fresh_after_preview, reset=False)
rejected(queued_edit)

for barrier in (retargeted, renamed):
    publish_catalog_first(barrier)
    publish_catalog_first(second_publication, reset=False)
    rejected(queued_edit)

publish_catalog_first(facts_publication)
node._accept_widget_state_baseline(dict(facts_publication, manifest_signature='nonterminal-registration'))
publish_catalog_first(second_publication, reset=False)
rejected(queued_edit)

publish_catalog_first(facts_publication)
for scan in range(9, 12):
    publish_catalog_first(dict(facts_publication, scan_revision=scan, folder_signature=f'catalog-{scan}'), reset=False)
assert len(node._hmb_catalog_publication_history) == image.IMAGE_ASSET_EDIT_PUBLICATION_HISTORY
rejected(queued_edit)

# An older ready scan may advance the scan clock during the exact value-set
# that selects a project. Rebase only that fresh path, never the client's old
# catalog, Shot routing, identities or commands.
prior = image._normalize_state(state)
root = image.PRODUCTION_PROJECTS_ROOT
target = root + '/Dinoster5/Ai_Ct_image'
prior.update(catalog_root=root, project_root='', project_id='', project_uid='', project_cache_uid='',
             projects=[dict(path=target, project_id='Dinoster5', project_uid='server-project', name='Dinoster5')],
             scan_revision=7, ui_edit_revision=12)
latest = copy.deepcopy(prior); latest['scan_revision'] = 8
intent = copy.deepcopy(prior); intent.update(project_root=target, ui_edit_revision=13, assets=[])
intent['shot_routing'] = {'channel_uuid': 'forged-client-channel'}
intent['asset_cleanup_request'] = {'request_id': 'forged-client-command'}
rebase = image.HMBImageAssetLibrary._rebase_fresh_project_selection
rebased = rebase(intent, prior, latest)
assert rebased and rebased['project_root'] == target and rebased['scan_revision'] == 8
assert rebased['assets'] == latest['assets'] and rebased['shot_routing'] == latest['shot_routing']
assert rebased['asset_cleanup_request'] == latest['asset_cleanup_request']
assert all(rebased[field] == '' for field in ('project_id', 'project_uid', 'project_cache_uid'))
for field, value in [('ui_edit_revision', 12), ('scan_revision', 6), ('project_id', 'client-id'),
                     ('project_uid', 'client-uid'), ('project_cache_uid', 'client-cache'),
                     ('catalog_root', root + '/Other'), ('project_root', root + '/Missing')]:
    invalid = copy.deepcopy(intent); invalid[field] = value
    assert rebase(invalid, prior, latest) is None, field
for changed in [dict(latest, projects=[]), dict(latest, catalog_root=root + '/Other'),
                dict(latest, ui_edit_revision=13), dict(latest, scan_revision=7)]:
    assert rebase(intent, prior, changed) is None

race = image.HMBImageAssetLibrary.__new__(image.HMBImageAssetLibrary)
race.name = 'ImageAssetProjectIntentRaceFixture'
prior = initialize_detached_image_asset(race, image, state=prior)
latest[image.WIDGET_RUNTIME_LEASE_KEY] = race._hmb_widget_runtime_lease
intent[image.WIDGET_RUNTIME_LEASE_KEY] = race._hmb_widget_runtime_lease
race._hmb_state_syncing = race._hmb_restoring_widget_state = False
race._hmb_last_accepted_widget_state = image._json_text(prior)
race._hmb_last_accepted_widget_revisions = (7, 12)
race._hmb_last_accepted_thumbnail_revision = 0
race._hmb_scan_lock = threading.RLock(); race._hmb_scan_generation = 1
race._hmb_scan_pending_key = 'initial:ready'; race._hmb_fresh_registration_scan_key = 'initial:ready'
race._hmb_import_media_by_uid = {}; race._hmb_scan_thread = object()
payload = dict(state=latest, scan_base=prior, media_by_uid=None, result_merger=None, on_published=None)
race._hmb_scan_pending_result = (1, 'initial:ready', 'ready-id', payload)
race._scan_owner_is_current = lambda: True
race._current_state = lambda: copy.deepcopy(prior)
race._consume_pending_catalog_scan_result = lambda: None
race._consume_pending_thumbnail_result = race._consume_pending_catalog_probe_result = lambda: None
race._publish_state = lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError('old-root publication escaped'))
canonical = json.loads(race.before_value_set(SimpleNamespace(name=image.WIDGET_STATE_PARAMETER), intent))
assert canonical['project_root'] == target and canonical['scan_revision'] == 8
assert canonical['ui_edit_revision'] == 13 and canonical['assets'] == latest['assets']
assert canonical['shot_routing'] == latest['shot_routing']
assert race._hmb_scan_generation == 2 and race._hmb_scan_pending_result is None
assert race._hmb_fresh_registration_scan_key == '' and race._hmb_hydration_adopted is True

# A second completion can publish after the ready scan was taken. Its facts,
# target list and UI clock must be rechecked before committing the new root.
for variant in ('probe', 'thumbnail', 'removed-target', 'new-ui', 'new-catalog'):
    race._hmb_last_accepted_widget_state = image._json_text(prior)
    race._hmb_last_accepted_widget_revisions = (7, 12)
    race._hmb_scan_generation = 1; race._hmb_scan_pending_key = 'initial:ready'
    race._hmb_scan_pending_result = (1, 'initial:ready', 'id', dict(payload))
    newer = copy.deepcopy(latest if variant != 'thumbnail' else prior)
    newer['manifest_signature'] = 'latest-post-drain-facts'
    newer['assets'][0]['image_name'] = 'Latest server fact'
    if variant == 'removed-target': newer['projects'] = []
    if variant == 'new-ui': newer['ui_edit_revision'] = 13
    if variant == 'new-catalog': newer['catalog_root'] = root + '/Other'
    race._consume_pending_catalog_probe_result = lambda: race._accept_widget_state_baseline(newer)
    after = json.loads(race.before_value_set(SimpleNamespace(name=image.WIDGET_STATE_PARAMETER), intent))
    assert after['catalog_root'] == root
    if variant in ('removed-target', 'new-ui'):
        assert after['project_root'] == newer['project_root'], variant
    else:
        assert after['project_root'] == target and after['scan_revision'] == 8, variant
        assert after['manifest_signature'] == newer['manifest_signature'], variant
        assert after['assets'][0]['image_name'] == 'Latest server fact', variant
        assert after['shot_routing'] == newer['shot_routing'], variant
race._consume_pending_catalog_probe_result = lambda: None

# Callback/import handoffs, reentrancy, retired owners and outdated generations
# are not pure catalog publication and must keep normal consumption behavior.
for variant in ('callback', 'merger', 'imports', 'reentrant', 'owner', 'generation'):
    candidate_payload = dict(payload)
    race._hmb_scan_generation = 1; race._hmb_scan_pending_key = 'initial:ready'
    race._hmb_catalog_completion_active = variant == 'reentrant'
    race._scan_owner_is_current = lambda: variant != 'owner'
    if variant == 'callback': candidate_payload['on_published'] = lambda _state: None
    if variant == 'merger': candidate_payload['result_merger'] = lambda *_args: latest
    if variant == 'imports': candidate_payload['media_by_uid'] = {'source': 'image'}
    pending = (0 if variant == 'generation' else 1, 'initial:ready', 'id', candidate_payload)
    race._hmb_scan_pending_result = pending
    assert race._take_pending_project_selection(intent, prior) is None, variant
    assert race._hmb_scan_pending_result is pending
print('PASS: compact edits and fresh project intent survive pure pending scan; authority/stale/owner guards retained')
