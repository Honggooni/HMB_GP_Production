"""Pure compile memoization and native-loop hydration coalescing contracts."""
from __future__ import annotations
import copy
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('_hmb_prompt_compile_hydration',ROOT/'HMBPromptLibrary.py')
target=importlib.util.module_from_spec(spec);sys.modules[spec.name]=target;spec.loader.exec_module(target)

class CompileCacheHydration(unittest.TestCase):
    def setUp(self):
        self.node=target.HMBPromptLibrary(name='Prompt compile fixture')
        self.state=target._normalize_state(target._default_widget_state())
        self.node._hmb_compiled_prompt_pairs={}
        self.visible=target._build_prompt_package;self.machine=target._build_data_only_prompt_package

    def expected(self,state):
        visible=self.visible(state);machine=self.machine(state)
        return visible,machine,target._prompt_semantic_fingerprint(state,public_prompt=visible,machine_prompt=machine)

    def test_merge_snapshot_materializes_without_copying_the_whole_input_twice(self):
        raw = copy.deepcopy(self.state)
        raw["multi_shot_enabled"] = False
        raw["shot_documents"] = {"another/shot": '{"name":"다른 샷"}'}
        original = copy.deepcopy(raw)
        normalized = target._normalize_state(raw)
        expected = copy.deepcopy(normalized)
        expected["multi_shot_enabled"] = True
        target._store_prompt_shot_document(expected)
        with mock.patch.object(target, "_get_parameter_raw", return_value=raw), \
                mock.patch.object(target, "_normalize_state", return_value=normalized), \
                mock.patch.object(target.copy, "deepcopy", wraps=copy.deepcopy) as clone:
            snapshot = self.node._hmb_prompt_merge_snapshot()
            self.assertFalse(any(c.args[0] is normalized for c in clone.call_args_list))
        self.assertEqual(snapshot["materialized_documents"], expected["shot_documents"])
        self.assertEqual(snapshot["state"]["shot_documents"], original["shot_documents"])
        self.assertFalse(snapshot["state"]["multi_shot_enabled"])
        snapshot["materialized_documents"].clear()
        snapshot["state"]["shot_documents"].clear()
        snapshot["raw_widget"]["shot_documents"].clear()
        self.assertEqual(normalized["shot_documents"], original["shot_documents"])
        self.assertEqual(raw, original)

    def test_output_connections_belong_to_the_prompts_own_open_workflow(self):
        connections = object()
        owner = types.SimpleNamespace(closed=False, flows=types.SimpleNamespace(connections=connections))
        with mock.patch.object(self.node, "_workflow", None, create=True):
            self.assertIsNone(self.node._hmb_prompt_connections())
            self.assertEqual(list(self.node._hmb_connected_shot_agents()), [])
            self.node._workflow = owner
            self.assertIs(self.node._hmb_prompt_connections(), connections)
            owner.closed = True
            self.assertIsNone(self.node._hmb_prompt_connections())

    def test_replayed_options_cannot_outlive_the_registered_render_owner(self):
        identity = {"channel_uuid": "channel-a", "shot_uuid": "shot-a"}
        element = target._get_parameter_obj(self.node, target.WIDGET_PARAMETER_NAME)
        raw = target._get_parameter_raw(self.node, target.WIDGET_PARAMETER_NAME)
        saved = {**element.ui_options, "shot_edit_locks": [], "completed_prompt_shots": [],
                 "shot_status_revision": 19}
        with mock.patch("_hmb_shot_routing.shot_edit_locks", return_value=[identity]) as locks:
            element.ui_options = saved
            self.node._hmb_post_hydration_state_restore()
            self.assertEqual(element.ui_options["shot_edit_locks"], [identity])
            self.assertEqual(element.ui_options["shot_status_revision"], 20)
            # The host replays saved options as the render finishes. Both lists
            # are already empty but the mounted widget still holds revision 20.
            locks.return_value = []
            element.ui_options = saved
            self.node._hmb_post_hydration_state_restore()
            self.node._hmb_post_hydration_state_restore()
            self.assertEqual(element.ui_options["shot_edit_locks"], [])
            self.assertEqual(element.ui_options["shot_status_revision"], 21)
            element.ui_options = {**saved, "shot_edit_locks": [identity], "shot_status_revision": 35}
            self.node._hmb_post_hydration_state_restore()
            self.assertEqual(element.ui_options["shot_edit_locks"], [])
            self.assertEqual(element.ui_options["shot_status_revision"], 36)
        self.assertEqual(target._get_parameter_raw(self.node, target.WIDGET_PARAMETER_NAME), raw)

    def test_saved_shot_lock_is_reconciled_before_deferred_graph_restore(self):
        # Old saves replay AlterParameterDetails (including runtime badges)
        # before SetParameterValue. A graph migration can defer reconciliation.
        name = target.WIDGET_PARAMETER_NAME
        element = target._get_parameter_obj(self.node, name)
        identity = {"channel_uuid": "channel-a", "shot_uuid": "shot-a"}
        self.state["shot"] = {**identity, "name": "e205s074c002__", "number": 1}
        self.state["text"][next(iter(target.TEXT_FIELD_DEFAULTS))] = "기존 지시 {keep}"
        raw = target._json_dumps(self.state)
        saved = {**element.ui_options, "shot_status_revision": 92, "shot_edit_locks": [identity],
                 "completed_prompt_shots": ["channel-a/shot-a"]}
        with mock.patch.dict(sys.modules, self.loop_modules()), \
                mock.patch.object(self.node, "_schedule_post_hydration_shot_reconcile", return_value=True), \
                mock.patch("_hmb_shot_routing.shot_edit_locks", return_value=[]) as locks:
            element.ui_options = saved
            self.node.set_parameter_value(name, raw, initial_setup=True)
            self.assertTrue(self.node._hmb_initial_source_hydration_pending)
            self.assertEqual(element.ui_options["shot_edit_locks"], [])
            self.assertEqual(element.ui_options["completed_prompt_shots"], [])
            self.assertEqual(element.ui_options["shot_status_revision"], 93)
            self.assertEqual(target._get_parameter_raw(self.node, name), raw)
            # A later legacy options replay must not unlock a live render.
            locks.return_value = [identity]
            self.node._hmb_completed_prompt_shots.add("channel-a/shot-a")
            element.ui_options = {"height": 1888, "shot_status_revision": 96, "shot_edit_locks": []}
            self.node._hmb_restore_current_ui()
            self.node._hmb_restore_current_ui()
            self.assertTrue(element.ui_options["is_full_width"])
            self.assertEqual(element.ui_options["height"], 1888)
            self.assertEqual(element.ui_options["shot_status_revision"], 97)
            self.assertEqual(element.ui_options["shot_edit_locks"], [identity])
            self.assertEqual(element.ui_options["completed_prompt_shots"], ["channel-a/shot-a"])
            self.assertEqual(target._get_parameter_raw(self.node, name), raw)

    def test_identical_active_input_compiles_once_and_preserves_pair(self):
        expected=self.expected(self.state)
        with mock.patch.object(target,'_build_prompt_package',wraps=self.visible) as visible,mock.patch.object(target,'_build_data_only_prompt_package',wraps=self.machine) as machine:
            for _ in range(10):self.assertEqual(self.node._compiled_prompt_pair_for_state(copy.deepcopy(self.state)),expected)
        self.assertEqual(visible.call_count,1);self.assertEqual(machine.call_count,1)

    def test_machine_only_literals_roles_targets_ranges_are_exact(self):
        first=next(iter(target.TEXT_FIELD_DEFAULTS))
        for number,text in enumerate(('literal {x} 0 OFF\n  exact words  ','','@image1 / @video1','USER DESCRIPTION: keep this 0')):
            state=copy.deepcopy(self.state);state['text'][first]=text;state[target.UI_EDIT_REVISION_KEY]=number
            state['images'][0].update(present=True,label='Hero',owner='Hero',image_main_type='Character',image_sub_type='Full Appearance',binding_video_slots=[1],binding_scopes=['Full body / full appearance'])
            state['videos'][0].update(present=True,label='Timing',video_main_type='Motion / Timing')
            state=target._normalize_state(state)
            self.assertEqual(self.node._compiled_prompt_pair_for_state(state),self.expected(state))

    def test_same_named_replacement_source_and_source_epoch_invalidate(self):
        source=types.SimpleNamespace(name='same publisher',_hmb_node_deleted=False)
        self.node._hmb_connected_source_nodes={'port':source}
        with mock.patch.object(target,'_build_prompt_package',wraps=self.visible) as built:
            self.node._compiled_prompt_pair_for_state(self.state)
            self.node._hmb_connected_source_nodes={'port':types.SimpleNamespace(name='same publisher',_hmb_node_deleted=False)}
            self.node._compiled_prompt_pair_for_state(self.state)
            self.node._hmb_document_source_epoch=1;self.node._compiled_prompt_pair_for_state(self.state)
        self.assertEqual(built.call_count,3)

    def test_ui_and_source_revision_each_invalidate(self):
        with mock.patch.object(target,'_build_prompt_package',wraps=self.visible) as built:
            self.node._compiled_prompt_pair_for_state(self.state)
            for key in (target.UI_EDIT_REVISION_KEY,target.SOURCE_SYNC_REVISION_KEY):
                self.state[key]+=1;self.node._compiled_prompt_pair_for_state(self.state)
        self.assertEqual(built.call_count,3)

    def test_dormant_document_change_does_not_recompile_active_document(self):
        with mock.patch.object(target,'_build_prompt_package',wraps=self.visible) as built:
            original=self.node._compiled_prompt_pair_for_state(self.state)
            self.state['shot_documents']['foreign/channel']='{"text":{"project_context":"dormant only"}}'
            self.assertEqual(self.node._compiled_prompt_pair_for_state(self.state),original)
        self.assertEqual(built.call_count,1)

    def test_per_shot_revisit_reuses_only_exact_old_input(self):
        first=copy.deepcopy(self.state);second=copy.deepcopy(self.state)
        first['shot']={'channel_uuid':'channel-a','shot_uuid':'shot-a','number':1,'name':'A'}
        second['shot']={'channel_uuid':'channel-a','shot_uuid':'shot-b','number':2,'name':'B'}
        with mock.patch.object(target,'_build_prompt_package',wraps=self.visible) as built:
            one=self.node._compiled_prompt_pair_for_state(first);self.node._compiled_prompt_pair_for_state(second)
            self.assertEqual(self.node._compiled_prompt_pair_for_state(first),one)
            first['text'][next(iter(target.TEXT_FIELD_DEFAULTS))]='new machine-only direction'
            self.assertEqual(self.node._compiled_prompt_pair_for_state(first),self.expected(first))
        self.assertEqual(built.call_count,3)

    def test_cache_is_instance_bound_and_bounded(self):
        for number in range(10):
            state=copy.deepcopy(self.state);state['shot']={'channel_uuid':'channel-a','shot_uuid':f'shot-{number}','number':1,'name':'A'}
            self.node._compiled_prompt_pair_for_state(state)
        self.assertEqual(len(self.node._hmb_compiled_prompt_pairs),target.MAX_SHOTS+1)
        other=target.HMBPromptLibrary(name=self.node.name)
        self.assertIsNot(self.node._hmb_compiled_prompt_pairs,other._hmb_compiled_prompt_pairs)

    def loop_modules(self,running=True):
        native=types.ModuleType('griptape_nodes.retained_mode.griptape_nodes')
        native.GriptapeNodes=types.SimpleNamespace(EventManager=lambda:types.SimpleNamespace(event_loop=types.SimpleNamespace(is_running=lambda:running)))
        return {native.__name__:native}

    def test_publisher_pass_only_covers_the_same_shot_and_physical_sources(self):
        node = self.node
        asset = types.SimpleNamespace(name="asset")
        picker = types.SimpleNamespace(name="picker")
        node._hmb_connected_source_nodes.update({
            target.SHOT_ASSET_INPUT_PARAMETER_NAME: asset,
            target.SHOT_PICKER_INPUT_PARAMETER_NAME: picker,
        })
        selected = dict(enabled=True, channel_uuid="channel", shot_uuid="shot")
        node._hmb_shot_routing_status(dict(ok=True, code="ready"))
        with mock.patch.object(node, "_hmb_shot_channel_subscription", return_value=selected):
            confirm = node._hmb_confirm_prompt_input_topology
            for channel, shot, image, video in (
                ("other", "shot", asset, picker),
                ("channel", "other", asset, picker),
                ("channel", "shot", copy.copy(asset), picker),
                ("channel", "shot", asset, copy.copy(picker)),
                ("channel", "shot", asset, None),
            ):
                confirm("channel", "shot", asset, picker)
                self.assertTrue(node._hmb_verified_prompt_inputs)
                confirm(channel, shot, image, video)
                self.assertFalse(node._hmb_verified_prompt_inputs)
            confirm("channel", "shot", asset, picker)
            node._hmb_shot_routing_status(dict(ok=True, code="source_preparing"))
            self.assertFalse(node._hmb_verified_prompt_inputs)
            confirm("channel", "shot", asset, picker)
            self.assertFalse(node._hmb_verified_prompt_inputs)
            node._hmb_shot_routing_status(dict(ok=True, code="ready"))
            picker._hmb_node_deleted = True
            confirm("channel", "shot", asset, picker)
            self.assertFalse(node._hmb_verified_prompt_inputs)

    def test_verified_pass_skips_only_the_recheck_and_still_reads_current_inputs(self):
        node = self.node
        asset = types.SimpleNamespace(name="same asset")
        node._hmb_connected_source_nodes[target.SHOT_ASSET_INPUT_PARAMETER_NAME] = asset
        node._hmb_shot_routing_status(dict(ok=True, code="ready"))
        selected = dict(enabled=True, channel_uuid="channel", shot_uuid="shot")
        with (mock.patch.object(node, "_hmb_shot_channel_subscription", return_value=selected),
              mock.patch.object(node, "_reconcile_shared_shot_edges") as reconcile,
              mock.patch.object(node, "_write_dashboard_state", return_value=self.state) as read,
              mock.patch.object(node, "_hmb_has_verified_execution_shot", return_value=False),
              mock.patch.object(node, "_hmb_clear_unbound_execution_outputs") as clear):
            node._hmb_confirm_prompt_input_topology("channel", "shot", asset, None)
            node._sync_prompt_output_from_state(allow_picker_hydration_pending=True)
            read.assert_called_once()
            clear.assert_called_once()
            reconcile.assert_not_called()
            selected["shot_uuid"] = "another"
            node._sync_prompt_output_from_state(allow_picker_hydration_pending=True)
            reconcile.assert_called_once()
            reconcile.reset_mock()
            selected["shot_uuid"] = "shot"
            node._hmb_shot_routing_status(dict(ok=False, code="route_incomplete"))
            node._sync_prompt_output_from_state(allow_picker_hydration_pending=True)
            reconcile.assert_called_once()
            self.assertEqual(read.call_count, 3)

    def test_whole_flow_success_cannot_override_a_pending_or_replaced_source(self):
        node = self.node
        asset = types.SimpleNamespace(name="asset")
        node._hmb_connected_source_nodes[target.SHOT_ASSET_INPUT_PARAMETER_NAME] = asset
        selected = dict(enabled=True, channel_uuid="channel", shot_uuid="shot")
        def reconcile(owner):
            self.assertIs(owner, node)
            owner._hmb_shot_routing_status(dict(ok=True, code=status))
            if status == "ready":
                owner._hmb_confirm_prompt_input_topology("channel", "shot", publisher, None)
            return dict(ok=True, code="ready")
        routing = types.SimpleNamespace(reconcile_shot_routing=reconcile)
        with (mock.patch.dict(sys.modules, {"_hmb_shot_routing": routing}),
              mock.patch.object(node, "_hmb_shot_channel_subscription", return_value=selected)):
            for status, publisher, expected in (
                ("ready", asset, True),
                ("source_preparing", asset, False),
                ("ready", asset, True),
                ("ready", copy.copy(asset), False),
            ):
                self.assertTrue(node._reconcile_shared_shot_edges()["ok"])
                self.assertIs(bool(node._hmb_verified_prompt_inputs), expected)

    def test_running_loop_hydration_retains_raw_inputs_then_commits_once(self):
        state=copy.deepcopy(self.state);state['text'][next(iter(target.TEXT_FIELD_DEFAULTS))]='saved literal 0 OFF {keep}'
        writes=[(target.WIDGET_PARAMETER_NAME,target._json_dumps(state)),(target.PICKER_INPUT_PARAMETER_NAME,'{}'),
            (target.IMAGE_ASSET_INPUT_PARAMETER_NAME,'{}'),(target.SHOT_ASSET_INPUT_PARAMETER_NAME,'{}'),(target.SHOT_PICKER_INPUT_PARAMETER_NAME,{})]
        with mock.patch.dict(sys.modules,self.loop_modules()),mock.patch.object(self.node,'_schedule_post_hydration_shot_reconcile',return_value=True),mock.patch.object(self.node,'_reconcile_connected_source_inputs_from_graph',return_value=True) as reconcile,mock.patch.object(self.node,'_sync_prompt_output_now') as sync:
            for name,value in writes:self.node.set_parameter_value(name,value,initial_setup=True)
            self.assertTrue(self.node._hmb_initial_source_hydration_pending)
            self.assertEqual(self.node._current_state()['text'],state['text'])
            for name,value in writes:self.assertEqual(target._get_parameter_raw(self.node,name),value)
            reconcile.assert_not_called();sync.assert_not_called()
            self.node._hmb_post_hydration_state_restore();self.node._hmb_post_hydration_state_restore()
            self.assertEqual(reconcile.call_count,1);self.assertEqual(sync.call_count,1)

    def test_explicit_sync_flushes_latest_hydration_before_run(self):
        state=copy.deepcopy(self.state);state['text'][next(iter(target.TEXT_FIELD_DEFAULTS))]='latest before Run 0 OFF'
        state['shot'] = {'channel_uuid': 'channel-a', 'shot_uuid': 'shot-a', 'number': 1, 'name': 'A'}
        state['multi_shot_enabled'] = True
        image_source = types.SimpleNamespace(_hmb_node_deleted=False)
        def reconcile_shot():
            self.node._hmb_connected_source_nodes[target.SHOT_ASSET_INPUT_PARAMETER_NAME] = image_source
            self.node._hmb_registered_image_shot_source = image_source
            self.node._hmb_validated_route_content = {'image_asset': (id(image_source),)}
            self.node._hmb_verified_image_execution_key = target._prompt_document_key(state['shot'])
        with mock.patch.dict(sys.modules,self.loop_modules()),mock.patch.object(self.node,'_schedule_post_hydration_shot_reconcile',return_value=True):
            self.node.set_parameter_value(target.WIDGET_PARAMETER_NAME,target._json_dumps(state),initial_setup=True)
        with (mock.patch.object(self.node, '_reconcile_connected_source_inputs_from_graph', return_value=True),
              mock.patch.object(self.node, '_reconcile_shared_shot_edges', side_effect=reconcile_shot),
              mock.patch.object(self.node, '_write_dashboard_state',
                                side_effect=lambda **_kwargs: target._normalize_state(self.node._current_state())),
              mock.patch.object(self.node, '_schedule_post_hydration_shot_reconcile', return_value=True),
              mock.patch.object(self.node, '_sync_prompt_output_from_state',
                                wraps=self.node._sync_prompt_output_from_state) as sync):
            self.node._sync_prompt_output_now()
            self.assertFalse(self.node._hmb_initial_source_hydration_pending)
            self.assertEqual(sync.call_count,1)
            self.assertEqual(self.node._hmb_last_machine_prompt_output,self.machine(target._normalize_state(state)))

    def test_saved_wire_is_read_once_per_initial_setter(self):
        # Retain the original serialized value and inspect dormant documents
        # even when the visible shot has no persisted route.
        state = copy.deepcopy(self.state)
        state["shot_documents"] = {"other/shot": target._json_dumps({"picker":{"shot_routing":{"generation":7}}})}
        raw = target._json_dumps(state)
        with (mock.patch.dict(sys.modules, self.loop_modules()),
              mock.patch.object(self.node, "_schedule_post_hydration_shot_reconcile", return_value=True),
              mock.patch.object(target, "_parse_state", wraps=target._parse_state) as parse):
            for attempt in (1, 2):
                self.node.set_parameter_value(target.WIDGET_PARAMETER_NAME, raw, initial_setup=True)
                self.assertEqual(sum(call.args[0] is raw for call in parse.call_args_list), attempt)
                self.assertTrue(self.node._hmb_routing_hydration_rebase_pending)
                self.assertEqual(self.node._hmb_last_accepted_widget_state, raw)

    def test_no_running_loop_preserves_synchronous_hydration(self):
        with mock.patch.dict(sys.modules,self.loop_modules(False)),mock.patch.object(self.node,'_schedule_post_hydration_shot_reconcile',return_value=False),mock.patch.object(self.node,'_reconcile_connected_source_inputs_from_graph',return_value=True) as reconcile,mock.patch.object(self.node,'_sync_prompt_output_now') as sync:
            self.node.set_parameter_value(target.WIDGET_PARAMETER_NAME,target._json_dumps(self.state),initial_setup=True)
            self.assertEqual(reconcile.call_count,1);self.assertEqual(sync.call_count,1)
            self.assertFalse(self.node._hmb_initial_source_hydration_pending)

    def test_running_loop_scheduler_false_falls_back_synchronously(self):
        state=copy.deepcopy(self.state);state['text'][next(iter(target.TEXT_FIELD_DEFAULTS))]='saved fallback literal 0 OFF'
        raw=target._json_dumps(state)
        with mock.patch.dict(sys.modules,self.loop_modules()),mock.patch.object(self.node,'_schedule_post_hydration_shot_reconcile',return_value=False) as schedule,mock.patch.object(self.node,'_reconcile_connected_source_inputs_from_graph',return_value=True) as reconcile,mock.patch.object(self.node,'_sync_prompt_output_now') as sync:
            self.node.set_parameter_value(target.WIDGET_PARAMETER_NAME,raw,initial_setup=True)
            self.assertEqual(target._get_parameter_raw(self.node,target.WIDGET_PARAMETER_NAME),raw)
            self.assertEqual(self.node._current_state()['text'],state['text'])
            self.assertEqual(reconcile.call_count,1);self.assertEqual(sync.call_count,1)
            self.assertFalse(self.node._hmb_initial_source_hydration_pending)
            schedule.assert_called_once_with()
            self.node._hmb_post_hydration_state_restore()
            self.assertEqual(reconcile.call_count,1);self.assertEqual(sync.call_count,1)

    def test_running_loop_scheduler_exception_falls_back_synchronously(self):
        state=copy.deepcopy(self.state);state['text'][next(iter(target.TEXT_FIELD_DEFAULTS))]='saved exception literal 0 OFF'
        raw=target._json_dumps(state)
        import _hmb_shot_routing as router
        with mock.patch.dict(sys.modules,self.loop_modules()),mock.patch.object(router,'schedule_post_hydration_reconcile',side_effect=RuntimeError('fixture scheduler unavailable')) as schedule,mock.patch.object(self.node,'_reconcile_connected_source_inputs_from_graph',return_value=True) as reconcile,mock.patch.object(self.node,'_sync_prompt_output_now') as sync:
            self.node.set_parameter_value(target.WIDGET_PARAMETER_NAME,raw,initial_setup=True)
            self.assertEqual(target._get_parameter_raw(self.node,target.WIDGET_PARAMETER_NAME),raw)
            self.assertEqual(self.node._current_state()['text'],state['text'])
            self.assertEqual(reconcile.call_count,1);self.assertEqual(sync.call_count,1)
            self.assertFalse(self.node._hmb_initial_source_hydration_pending)
            schedule.assert_called_once_with(self.node)
            self.node._hmb_post_hydration_state_restore()
            self.assertEqual(reconcile.call_count,1);self.assertEqual(sync.call_count,1)

    def test_exact_document_read_does_not_flush_or_publish_pending_hydration(self):
        self.node._hmb_initial_source_hydration_pending=True
        with mock.patch.object(self.node,'_flush_initial_prompt_hydration') as flush,mock.patch.object(self.node,'_sync_prompt_output_now') as publish:
            with self.assertRaisesRegex(RuntimeError,'not in the current ImageAsset catalog'):
                self.node._hmb_prompt_shot_document(channel_uuid='missing-channel',shot_uuid='missing-shot')
            flush.assert_not_called();publish.assert_not_called()
        self.assertTrue(self.node._hmb_initial_source_hydration_pending)

    def test_deleted_owner_cannot_flush_queued_hydration(self):
        self.node._hmb_initial_source_hydration_pending=True;self.node._hmb_node_deleted=True
        with mock.patch.object(self.node,'_reconcile_connected_source_inputs_from_graph') as reconcile:
            self.node._hmb_post_hydration_state_restore();reconcile.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)
