"""Actual SDK five-shot DAG with hierarchy names; all model/render calls mocked.

Synthetic private graph only. Reuses the existing native lifecycle fixture so
the Prompt, Standard Agent adapter and Generator boundaries stay identical.
"""
from __future__ import annotations
import asyncio
from contextlib import ExitStack
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from unittest import mock
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import HMB_Multishot_Manager_Host_Regression as native
import _hmb_shot_routing as routing

members = []
is_cgt_fixture = os.environ.get('HMB_HIERARCHY_TEST_CGT') == '1'
cgt_account, cgt_project, cgt_pipeline = (str(uuid4()).upper() for _ in range(3))
for i, shot in enumerate(native.SHOTS, 1):
    identity = str(uuid4())
    # Two splits of the same s001 remain two independently owned execution rows.
    name = ('e201s001c002__' if i == 2 else f'e201s{i:03d}c001__')
    members.append(dict(member_id='manual:' + identity, origin='manual', manual_uuid=identity,
        source_name=('e201/' + name if i == 1 else name), canonical_name=name,
        gp_shot_uuid=shot['shot_uuid'], parent_id=None, selection_order=i,
        cgt_task_id=None, artist=None, status=None))
    if is_cgt_fixture:
        task_id = str(uuid4()).upper()
        members[-1].update(member_id='cgt:' + task_id.lower(), origin='cgt', cgt_task_id=task_id,
            artist='Synthetic Artist', status='Work',
            cgt_identity=dict(entity_id=str(uuid4()).upper(), task_id=task_id, pipeline_id=cgt_pipeline))
# A legacy save can have more than one level. Its historical receipts and
# restored native slots must not change when the editor starts enforcing one.
members[1]['parent_id'] = members[0]['member_id']
members[2]['parent_id'] = members[1]['member_id']
members[3]['parent_id'] = members[2]['member_id']
names = routing.hierarchy_derived_names({'members':members})
assert names[members[1]['gp_shot_uuid']] == 'e201_s001c002-s003c001__'
assert names[members[2]['gp_shot_uuid']] == 'e201_s003c001-s004c001__'
for row in native.SHOTS:
    row['name'] = names[row['shot_uuid']]

exercise_native = native.exercise
binding_id = str(uuid4())

async def redistribute(engine, source):
    """A real retained bridge with no downstream nodes and a synthetic CGT read."""
    import HMBImageAssetLibrary as image
    import _hmb_cgt as cgt
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    from griptape_nodes.retained_mode.events.node_events import SerializeNodeToCommandsRequest
    from griptape_nodes.serialization.values import decode_value

    state = source._with_verified_cgt_path(source._current_state())
    prior = state["shot_hierarchy"]
    shots = state["shot_routing"]["shots"]
    survivors = [dict(prior["members"][index], selection_order=i, parent_id=None)
                 for i, index in enumerate((0, 1, 3), 1)]
    deleted = {shots[i]["shot_uuid"]: shots[i]["revision"] for i in (2, 4)}
    command = dict(schema=routing.SHOT_HIERARCHY_REQUEST_SCHEMA, version=2,
        expected_generation=state["shot_routing"]["generation"],
        expected_binding_revision=prior["revision"], expected_structure=routing.shot_hierarchy_edit_structure(state),
        removed_shot_uuids=list(deleted), removed_shot_revisions=deleted,
        removed_member_ids=[prior["members"][i]["member_id"] for i in (2, 4)],
        binding=dict(prior, revision=prior["revision"] + 1, members=survivors))
    replies, observations = [], []
    respond, ack = source._set_thumbnail_bridge_value, source._hmb_shot_routing_reconcile_finished
    publish_view = source._publish_widget_authority_view
    def view(current):
        wire = publish_view(current)
        if len(current["shot_routing"]["shots"]) == 3:
            assert json.loads(wire)["shot_routing"]["shots"] == current["shot_routing"]["shots"]
            observations.append(("view", source._hmb_last_reconciled_shot_catalog_identity))
        return wire
    def bridge(value):
        if value.get("operation") == "cgt_confirm" and value.get("phase") == "result":
            replies.append(value)
            if value["outcome"] == "committed":
                observations.append(("committed", source._hmb_last_reconciled_shot_catalog_identity))
        return respond(value)
    def finished(value):
        if ((source._hmb_shot_retirement or source._hmb_redistribution_reply)
                and value.get("completed") and value["code"] == "ready"):
            if source._hmb_shot_retirement:
                assert source._hmb_shot_retirement == (native.CHANNEL, frozenset(deleted))
            observations.append(("ready", value["owner_token"]))
        return ack(value)
    async def send(edit):
        request = dict(schema=image.THUMBNAIL_BRIDGE_SCHEMA, version=image.THUMBNAIL_BRIDGE_VERSION,
            operation="cgt_confirm", phase="request", session_id=str(uuid4()), request_id=str(uuid4()),
            runtime_instance_id=source._thumbnail_runtime_id(state), project_identity=routing.hierarchy_project_key(state),
            widget_runtime_lease=source._hmb_widget_runtime_lease, hierarchy_request=edit)
        submitted = engine.handle_request(SetParameterValueRequest(node_name=source.name,
            parameter_name=image.THUMBNAIL_PATCH_PARAMETER, value=request))
        assert submitted.succeeded(), submitted.result_details
        for _ in range(300):
            matching = [reply for reply in replies if reply["request_id"] == request["request_id"]]
            if matching:
                assert len(matching) == 1
                return matching[0]
            await asyncio.sleep(.01)
        raise AssertionError(f"Shot bridge did not settle. Observations={observations!r}")
    def blocked(channel, affected):
        assert channel == native.CHANNEL and shots[3]["shot_uuid"] in affected
        raise ValueError("Shifted survivor is busy")
    with mock.patch.object(source, "_set_thumbnail_bridge_value", side_effect=bridge), \
         mock.patch.object(source, "_hmb_shot_routing_reconcile_finished", side_effect=finished), \
         mock.patch.object(source, "_publish_widget_authority_view", side_effect=view), \
         mock.patch.object(source, "_queue_cgt_work_start") as start:
        stale = deepcopy(command)
        stale["removed_shot_revisions"][shots[2]["shot_uuid"]] += 1
        assert (await send(stale))["state"]["status"] == "SHOT_STRUCTURE_CHANGED"
        legacy = dict(command, version=1)
        legacy.pop("removed_shot_uuids")
        legacy.pop("removed_shot_revisions")
        assert (await send(legacy))["state"]["status"] == "SHOT_STRUCTURE_CHANGED"
        with mock.patch.object(source, "_hmb_assert_shots_retirable", side_effect=blocked, create=True) as guard:
            assert (await send(command))["state"]["status"] == "EDIT_LOCKED"
            guard.assert_called_once()
        assert source._current_state()["shot_routing"]["shots"] == shots
        reply = await send(command)
        assert reply["outcome"] == "committed", (reply, observations)
        assert [kind for kind, _ in observations] == ["ready", "view", "committed"], observations
        assert len({token for _, token in observations}) == 1 and not source._hmb_shot_retirement
        assert (await send(command))["state"]["status"] == "SHOT_STRUCTURE_CHANGED"
        # Move 03 to 01, retaining the three independent media owners. A
        # pure order edit must work even when CGT cannot be contacted.
        previous = source._current_state()
        bound = previous["shot_hierarchy"]
        order = [shots[i]["shot_uuid"] for i in (3, 0, 1)]
        moved = [dict(bound["members"][index], selection_order=i) for i, index in enumerate((2, 0, 1), 1)]
        reorder = dict(command, expected_generation=previous["shot_routing"]["generation"],
            expected_structure=routing.shot_hierarchy_edit_structure(previous), expected_binding_revision=bound["revision"],
            ordered_shot_uuids=order, removed_shot_uuids=[], removed_shot_revisions={}, removed_member_ids=[],
            binding=dict(bound, revision=bound["revision"]+1, members=moved))
        with mock.patch.object(cgt, "catalog", side_effect=AssertionError("Reorder contacted CGT")) as read, \
             mock.patch.object(cgt, "verify_binding", side_effect=AssertionError("Reorder verified CGT")) as verify:
            malformed = dict(reorder, ordered_shot_uuids=order[:-1])
            assert (await send(malformed))["state"]["status"] == "SHOT_STRUCTURE_CHANGED"
            with mock.patch.object(source, "_hmb_assert_shots_retirable", create=True,
                                   side_effect=[None, ValueError("Shot acquired during confirmation")]) as guard:
                assert (await send(reorder))["state"]["status"] == "EDIT_LOCKED"
                assert guard.call_args_list == [mock.call(native.CHANNEL, frozenset(order))] * 2
            assert source._current_state()["shot_routing"] == previous["shot_routing"]
            observations.clear()
            reply = await send(reorder)
            assert reply["outcome"] == "committed", (reply, observations)
            assert [kind for kind, _ in observations] == ["ready", "view", "committed"], observations
            assert len({token for _, token in observations}) == 1
            assert not source._hmb_shot_retirement and not source._hmb_redistribution_reply
            assert source._current_state()["shot_routing"]["active_shot_uuid"] == previous["shot_routing"]["active_shot_uuid"]
            assert (await send(reorder))["state"]["status"] == "SHOT_STRUCTURE_CHANGED"
            read.assert_not_called()
            verify.assert_not_called()
        start.assert_not_called()
    pool = {}
    saved = engine.handle_request(SerializeNodeToCommandsRequest(node_name=source.name,
        unique_parameter_uuid_to_values=pool, serialize_all_parameter_values=True))
    assert saved.succeeded(), saved.result_details
    entry = next(item for item in saved.set_parameter_value_commands
                 if item.set_parameter_value_command.parameter_name == image.WIDGET_STATE_PARAMETER)
    restored = image._normalize_state(decode_value(deepcopy(pool[entry.unique_value_uuid])))
    expected = [(i, shots[index]["shot_uuid"], shots[index]["selected_source_uids"])
                for i, index in enumerate((3, 0, 1), 1)]
    assert [(r["number"], r["shot_uuid"], r["selected_source_uids"]) for r in restored["shot_routing"]["shots"]] == expected
    assert restored["shot_hierarchy"]["members"] == moved
    if not is_cgt_fixture:
        # If scheduling fails after a commit, the user receives a terminal
        # error. The next successful publication must still retire the owner.
        latest = source._current_state()
        last = latest["shot_routing"]["shots"][-1]
        bound = latest["shot_hierarchy"]
        remove_last = dict(command, expected_generation=latest["shot_routing"]["generation"],
            expected_structure=routing.shot_hierarchy_edit_structure(latest), expected_binding_revision=bound["revision"],
            removed_shot_uuids=[last["shot_uuid"]], removed_shot_revisions={last["shot_uuid"]:last["revision"]},
            removed_member_ids=[bound["members"][-1]["member_id"]],
            binding=dict(bound, revision=bound["revision"]+1, members=bound["members"][:-1]))
        with mock.patch.object(source, "_set_thumbnail_bridge_value", side_effect=bridge), \
             mock.patch.object(routing, "schedule_post_hydration_reconcile", return_value=False):
            failed = await send(remove_last)
            assert failed["outcome"] == "rejected" and failed["state"]["status"] == "REDISTRIBUTION_FAILED"
            assert source._hmb_shot_retirement == (native.CHANNEL, frozenset([last["shot_uuid"]]))
        source._reconcile_hmb_shot_routing()
        for _ in range(200):
            if not source._hmb_shot_retirement:
                break
            await asyncio.sleep(.01)
        assert not source._hmb_shot_retirement and not source._hmb_redistribution_reply
    print("PASS native manager 3+5 removal, 4→3→1 by UUID, stale replay and shifted lock rejected, ready + view before ACK, persisted selection, offline reorder, no CGT writes")

async def exercise(engine):
    import HMBImageAssetLibrary as image
    import HMBSeedanceGeneration as seedance
    import _hmb_review as review
    publish = image.HMBImageAssetLibrary._publish_state
    observations = []
    def fixture_publish(self, state, *args, **kwargs):
        state = deepcopy(state)
        if (state.get('shot_routing', {}).get('channel_uuid') == native.CHANNEL
                and len(state['shot_routing']['shots']) == 5):
            state['shot_hierarchy'] = dict(schema=routing.SHOT_HIERARCHY_SCHEMA, version=1,
                binding_id=binding_id, revision=1, project_identity=routing.hierarchy_project_key(state),
                channel_uuid=native.CHANNEL, cgt_account_id=None, members=deepcopy(members))
            if is_cgt_fixture:
                state['shot_hierarchy'].update(version=2, cgt_account_id=cgt_account,
                    cgt_scope=dict(origin='https://cgt.synthetic.invalid', project_id=cgt_project,
                        project_db='proj_fixture_sw12', module='shot', module_type='task',
                        pipeline_id=cgt_pipeline, account_id=cgt_account))
            normalized = image._normalize_state(json.dumps(state))
            assert normalized['shot_hierarchy'] == state['shot_hierarchy']
            assert normalized['shot_routing']['shots'][0]['name'] == 'e201_s001c001-s001c002__'
            observations.append(True)
        return publish(self, state, *args, **kwargs)
    resolve = seedance.HMBSeedanceGeneration._resolve_exact_shot_generation_inputs
    resolved = set()
    def resolve_saved(self, params):
        subscription = self._hmb_shot_channel_subscription()
        if subscription.get("enabled"):
            self.metadata[seedance.SEEDANCE_SETUP_PENDING] = True
            resolved.add(subscription["shot_uuid"])
        return resolve(self, params)
    with mock.patch.object(image, 'PRODUCTION_PROJECTS_ROOT', (Path.cwd() / 'synthetic-projects').as_posix()), \
            mock.patch.object(image.HMBImageAssetLibrary, '_publish_state', fixture_publish), \
            mock.patch.object(seedance.HMBSeedanceGeneration, '_resolve_exact_shot_generation_inputs', resolve_saved):
        await exercise_native(engine)
    assert observations
    assert resolved == {shot['shot_uuid'] for shot in native.SHOTS}
    source = engine.node_manager.get_node_by_name('offline_manager_image')
    from griptape_nodes.retained_mode.events.node_events import SerializeNodeToCommandsRequest
    from griptape_nodes.serialization.values import decode_value
    pool = {}
    save_request = SerializeNodeToCommandsRequest(node_name=source.name,
        unique_parameter_uuid_to_values=pool, serialize_all_parameter_values=True)
    save_request.broadcast_result = False
    serialized = engine.handle_request(save_request)
    assert serialized.succeeded(), serialized.result_details
    retained = {item.set_parameter_value_command.parameter_name: decode_value(deepcopy(pool[item.unique_value_uuid]))
                for item in serialized.set_parameter_value_commands}
    saved = retained[image.WIDGET_STATE_PARAMETER]
    reopened = image._normalize_state(saved)
    assert reopened['shot_hierarchy']['members'] == members
    receipts = []
    for i, shot in enumerate(native.SHOTS, 1):
        node = engine.node_manager.get_node_by_name(f'offline_managed_generator_{i}')
        origin = node._capture_generated_video_origin()
        assert origin['name'] == names[shot['shot_uuid']]
        snapshot = routing.capture_shot_hierarchy(node, native.CHANNEL, shot['shot_uuid'])
        assert snapshot['members'] == members
        checkpoint = seedance._seedance_recovery_value(dict(task_id='job-' + f'{i:032x}',
            task_identity='broker_task', stage='local_succeeded', status='succeeded',
            broker_server_url='https://broker.example', generation_origin=origin, shot_hierarchy=snapshot))
        assert checkpoint['shot_hierarchy']['members'] == members
        assert checkpoint['generation_origin'] == origin
        public = review.public_evidence({'inputs': {'project_id':'superwings12', 'generation_origin':origin}})
        assert public['shot']['name'] == names[shot['shot_uuid']]
        assert 'shot_hierarchy' not in public and 'members' not in public['shot']
        receipts.append(checkpoint)
    before = json.dumps(receipts, sort_keys=True)
    changed = deepcopy(members)
    changed[2]['parent_id'] = None  # Explicitly repair the legacy chain into two groups.
    changed[0].update(source_name='e201s101c001__', canonical_name='e201s101c001__')
    prior = reopened['shot_hierarchy']
    edit_command = dict(schema=routing.SHOT_HIERARCHY_REQUEST_SCHEMA, version=1,
        expected_generation=reopened['shot_routing']['generation'], expected_binding_revision=prior['revision'],
        removed_member_ids=[],
        binding=dict(prior, revision=prior['revision']+1, members=changed))
    if is_cgt_fixture:
        try:
            routing.apply_shot_hierarchy_edit(reopened, edit_command)
        except ValueError:
            pass
        else:
            raise AssertionError('Authenticated CGT name was directly renamed')
        edited = deepcopy(reopened)
        assert edited['shot_routing']['shots'][0]['name'] == 'e201_s001c001-s001c002__'
    else:
        edited = routing.apply_shot_hierarchy_edit(reopened, edit_command)
        assert edited['shot_routing']['shots'][0]['name'] == 'e201_s101c001-s001c002__'
        assert edited['shot_routing']['shots'][1]['name'] == 'e201s001c002__'
    assert json.dumps(receipts, sort_keys=True) == before
    assert image._normalize_state(json.dumps(edited))['shot_hierarchy']['members'] == (members if is_cgt_fixture else changed)
    # Recreate a fresh native node from the actual serialized creation/element
    # commands in an isolated second flow, then restore its saved parameter.
    from griptape_nodes.retained_mode.events.flow_events import CreateFlowRequest
    from griptape_nodes.retained_mode.events.node_events import DeserializeNodeFromCommandsRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    restored_flow = engine.handle_request(CreateFlowRequest(parent_flow_name=None,
        flow_name='HierarchyColdReopen', set_as_new_context=False))
    assert restored_flow.succeeded(), restored_flow.result_details
    with engine.context_manager.flow(restored_flow.flow_name):
        recreated = engine.handle_request(DeserializeNodeFromCommandsRequest(
            serialized_node_commands=deepcopy(serialized.serialized_node_commands)))
        assert recreated.succeeded(), recreated.result_details
        restored_node = engine.node_manager.get_node_by_name(recreated.node_name)
        expected = deepcopy(reopened)
        with ExitStack() as restore_fixtures:
            if is_cgt_fixture:
                import _hmb_cgt as cgt

                old_root = 'P:/projects/Ai_Ct_image/superwings12'
                new_root = 'P:/projects/superwings12/Ai_Ct_image'
                expected.update(project_id='superwings12', project_root=old_root)
                expected['shot_hierarchy']['project_identity'] = old_root.casefold()
                scope = expected['shot_hierarchy']['cgt_scope']
                read = restore_fixtures.enter_context(mock.patch.object(cgt, 'catalog', return_value={
                    'schema': cgt.SCHEMA, 'version': 1, 'status': 'ready', 'account_id': cgt_account,
                    'origin': scope['origin'], 'tls_verified': True, 'hostname_verified': True, 'can_bind': True,
                    'project': {'id': cgt_project, 'database': scope['project_db'], 'entity': 'superwings12'},
                    'tasks': [{'task_id': row['cgt_task_id'], 'identity': row['cgt_identity'],
                               'source_name': row['source_name'], 'artist': row['artist'],
                               'pipeline_id': cgt_pipeline, 'status': 'Wait'} for row in members],
                }))
                write = restore_fixtures.enter_context(mock.patch.object(cgt, 'start_own_wait_after_commit',
                    side_effect=AssertionError('Cold restore must never change a CGT task')))
            restored = engine.handle_request(SetParameterValueRequest(node_name=restored_node.name,
                parameter_name=image.WIDGET_STATE_PARAMETER, value=json.dumps(expected), initial_setup=True))
            assert restored.succeeded(), restored.result_details
            loaded = image._normalize_state(restored_node.get_parameter_value(image.WIDGET_STATE_PARAMETER))
            assert loaded['shot_hierarchy'] == expected['shot_hierarchy']
            assert [row['shot_uuid'] for row in loaded['shot_routing']['shots']] == [row['shot_uuid'] for row in native.SHOTS]
            assert loaded['shot_routing']['channel_uuid'] == native.CHANNEL
            if is_cgt_fixture:
                assert loaded['project_root'] == new_root
                assert not read.called
                assert restored_node._hmb_shot_hierarchy_snapshot(native.CHANNEL, native.SHOTS[0]['shot_uuid']) == {}
                projected = {**loaded['shot_hierarchy'], 'project_identity': new_root.casefold()}
                for _ in range(150):
                    if restored_node._hmb_shot_hierarchy_snapshot(native.CHANNEL, native.SHOTS[0]['shot_uuid']) == projected:
                        break
                    await asyncio.sleep(0.02)
                else:
                    raise AssertionError(f'Restored CGT binding did not become active; reads={read.call_count}')
                assert read.call_count == 1 and read.call_args.args == ('superwings12',)
                assert read.call_args.kwargs['binding'] == expected['shot_hierarchy']
                assert read.call_args.kwargs['restore_path'] is True
                write.assert_not_called()
                for shot in native.SHOTS:
                    assert restored_node._hmb_shot_hierarchy_snapshot(native.CHANNEL, shot['shot_uuid']) == projected
                after = restored_node._current_state()
                assert after['shot_hierarchy'] == expected['shot_hierarchy']
                assert after['shot_routing'] == loaded['shot_routing']
                assert after['cgt_work_start_notice'] == loaded['cgt_work_start_notice']
                assert restored_node._catalog_page_projection(after)['cgt_restored_project_identity'] == new_root.casefold()
                print('PASS native cold reopen asynchronously verifies the CGT path; five slots and stored status unchanged')
            await redistribute(engine, restored_node)
            if is_cgt_fixture:
                assert read.call_count == 2
                write.assert_not_called()
    assert json.dumps(receipts, sort_keys=True) == before
    # The same SDK property setter used by the desktop +Shot dialog must
    # admit another shot while the first Generator owns its render lock.
    first = deepcopy(reopened)
    first["shot_hierarchy"] = {}
    first["shot_routing"]["shots"] = first["shot_routing"]["shots"][:1]
    locked_shot = first["shot_routing"]["shots"][0]["shot_uuid"]
    first["shot_routing"]["active_shot_uuid"] = locked_shot
    source._publish_state(first)
    scope = dict(channel_uuid=native.CHANNEL, shot_uuid=locked_shot)
    owner = engine.node_manager.get_node_by_name('offline_managed_generator_1')
    with mock.patch.object(routing, 'publish_source_widget_view', wraps=routing.publish_source_widget_view) as events:
        routing.set_shot_edit_lock(owner, scope)
        packet = next(json.loads(call.args[2]) for call in events.call_args_list if call.args[0] is source)
        assert packet['document']['shot_edit_locks'] == [scope]
        assert packet['document']['shot_routing']['active_shot_uuid'] == locked_shot
        assert packet['shot_status_revision'] == packet['document']['shot_status_revision'] > 0
        assert source._catalog_page_projection(source._current_state())['shot_status_revision'] == packet['shot_status_revision']
    def submit(state, edits):
        wire = dict(schema=image.IMAGE_ASSET_EDIT_SCHEMA, version=1,
                    widget_runtime_lease=source._hmb_widget_runtime_lease,
                    scan_revision=state["scan_revision"],
                    ui_edit_revision=state[image.UI_EDIT_REVISION_KEY] + 1,
                    catalog_identity={key:state[key] for key in image.IMAGE_ASSET_EDIT_CATALOG_FIELDS},
                    selected_source_uids=[row['source_uid'] for row in state['assets'] if row['selected']],
                    edits=edits)
        return engine.handle_request(SetParameterValueRequest(node_name=source.name,
            parameter_name=image.WIDGET_STATE_PARAMETER, value=json.dumps(wire), data_type='str'))
    try:
        state=source._current_state()
        original=deepcopy(state['shot_routing']['shots'][0])
        new=deepcopy(members[2])
        uid=str(uuid4())
        new.update(member_id='manual:'+uid, origin='manual',manual_uuid=uid,parent_id=None,
                   selection_order=1, cgt_task_id=None,artist=None,status=None)
        new.pop('cgt_identity',None)
        binding=dict(schema=routing.SHOT_HIERARCHY_SCHEMA,version=1,binding_id=str(uuid4()),revision=1,
                     project_identity=routing.hierarchy_project_key(state),channel_uuid=native.CHANNEL,
                     cgt_account_id=None,members=[new])
        command=dict(schema=routing.SHOT_HIERARCHY_REQUEST_SCHEMA,version=1,
                     expected_generation=state['shot_routing']['generation'],expected_binding_revision=0,
                     removed_member_ids=[],binding=binding)
        added=submit(state,{'shot_hierarchy_request':command})
        assert added.succeeded(), added.result_details
        state=source._current_state()
        assert len(state['shot_routing']['shots']) == 2
        assert state['shot_routing']['shots'][0] == original
        routes=deepcopy(state['shot_routing'])
        routes['active_shot_uuid']=new['gp_shot_uuid']
        routes['shots'][1]['selected_source_uids']=list(original['selected_source_uids'])
        routes['shots'][1]['revision']+=1
        routes['generation']+=1
        changed=submit(state,{'shot_routing':routes})
        assert changed.succeeded(), changed.result_details
        state=source._current_state()
        assert state['shot_routing']['shots'][0] == original and state['shot_routing']['active_shot_uuid']==new['gp_shot_uuid']
        assert state['shot_routing']['shots'][1]['selected_source_uids'] == original['selected_source_uids']
        assert routing.shot_edit_locks(source)==[scope]
        routes=deepcopy(state['shot_routing'])
        routes['shots'][0]['name']='locked mutation'
        routes['generation']+=1
        rejected=submit(state,{'shot_routing':routes})
        assert not rejected.succeeded(), "The SDK accepted an authored edit of the rendering Shot"
        assert source._current_state()['shot_routing']['shots'][0]==original
    finally:
        routing.set_shot_edit_lock(owner,None)
    released = source._catalog_page_projection(source._current_state())
    assert released['shot_edit_locks'] == [] and released['shot_status_revision'] > packet['shot_status_revision']
    assert 'shot_status_revision' not in source._current_state(), 'Live clocks must not be stored in a save'
    assert source._catalog_page_projection(dict(source._current_state(), shot_status_revision=10**6))['shot_status_revision'] == released['shot_status_revision']
    print("PASS Desktop SDK +Shot creates/edits an independent Shot with Shot 1 locked; immutable source and recovery data")
    print('HMB_SHOT_HIERARCHY_HOST=PASS (five independent native Prompt/Agent/Generator executions; split identity; exact naming; save/reopen; immutable recovery and public title; no paid calls)')

native.exercise = exercise
if __name__ == '__main__':
    native.main()
