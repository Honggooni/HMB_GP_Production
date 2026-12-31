"""Shot-local READ transport/queue contract; no DCC, network, or Desktop."""
from __future__ import annotations
import copy
from contextvars import ContextVar
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import HMBVideoPickerLibrary as picker

SHOTS = [f'11111111-1111-4111-8111-{index:012d}' for index in range(1, 6)]
BOUND = [f'22222222-2222-4222-8222-{index:012d}' for index in range(1, 6)]


class ReadQueueRegression(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='hmb-read-ack-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.scene = self.base / 'shared.mb'
        self.scene.write_bytes(b'private scene identity, never run')
        self.patches = patch.object(picker, '_request_parameter_value', return_value=False)
        self.patches.start()
        self.addCleanup(self.patches.stop)
        self.node = picker.HMBVideoPickerLibrary(name='Read ACK Fixture')
        self.node._schedule_missing_video_thumbnail_recovery = lambda: None
        self.node._sync_outputs_from_state = lambda *_a, **_k: None
        self.node._reconcile_shared_shot_routing = lambda: None
        no_dcc = patch.object(self.node, '_read_scene_mode', side_effect=RuntimeError('Private fixture has no DCC'))
        no_dcc.start()
        self.addCleanup(no_dcc.stop)
        diagnostics = patch.object(picker, '_picker_diagnostic_path', return_value=self.base / 'diagnostic.txt')
        diagnostics.start()
        self.addCleanup(diagnostics.stop)
        state = picker._default_widget_state()
        state['picker_shots'] = [picker._new_picker_workspace_row(index, workspace_uuid=shot, bound_shot_uuid=bound)
                                for index, (shot, bound) in enumerate(zip(SHOTS, BOUND), 1)]
        state['active_picker_shot_uuid'] = SHOTS[0]
        for index, shot in enumerate(SHOTS, 1):
            path = self.base / f'preserved-{index}.mp4'
            path.write_bytes(f'original-{index}'.encode())
            state = picker._append_video_asset(state, {'video_uid': f'old-{index}', 'source_uid': f'old-{index}',
                'video_path': str(path), 'generation_role': 'mask'}, picker_shot_uuid=shot, defer_thumbnail=True)
        self.node._write_state(state)

    def command(self, index, action_id=None):
        return {'schema':'hmb-picker-command', 'version':1, 'runtime_instance_id':self.node._hmb_runtime_instance_id,
                'action':'read_scene', 'action_id':action_id or f'read-{index}',
                'payload':{'picker_shot_uuid':SHOTS[index - 1], 'scene_path':str(self.scene)}}

    def receipts(self):
        return self.node._picker_state()['read_requests_by_shot']

    def media(self):
        state = self.node._picker_state()
        return {'videos': [(row['video_uid'], row['picker_shot_uuid'], row['video_path']) for row in state['videos']],
                'rows': [(row['workspace_uuid'],row['bound_shot_uuid'],row['video_asset_uids']) for row in state['picker_shots']]}

    def test_json_string_command_extracted_once_and_never_serialized(self):
        for stringify in (False, True):
            scheduled = []
            self.node._schedule_action_worker = lambda *args: scheduled.append(args)
            command = self.command(2, 'json-' + str(stringify))
            value = {**self.node._picker_state(), picker.WIDGET_STATE_EMBEDDED_COMMAND_FIELD:command}
            parameter = picker._get_parameter_obj(self.node, picker.WIDGET_STATE_PARAMETER)
            accepted = self.node.before_value_set(parameter, json.dumps(value) if stringify else value)
            self.assertNotIn(picker.WIDGET_STATE_EMBEDDED_COMMAND_FIELD, accepted)
            self.node._store_initial_parameter_value(picker.WIDGET_STATE_PARAMETER, accepted)
            self.node.after_value_set(parameter, accepted)
            self.assertEqual(len(scheduled), 1)
            self.assertEqual(scheduled[0][:2], ('read_scene', command['action_id']))
            self.assertEqual(self.node._hmb_embedded_command_queue, [])

    def test_filesystem_wait_does_not_block_other_shot_acks_and_queue_is_bounded(self):
        entered, release = threading.Event(), threading.Event()
        original_norm = picker._norm_path
        read_order = []
        before = self.media()
        def blocked(value):
            if not entered.is_set():
                entered.set()
                if not release.wait(5): raise RuntimeError('private fixture release missing')
            return original_norm(value)
        def fake_read(scene, context=None):
            read_order.append(context.picker_shot_uuid)
            state = self.node._picker_state_for_operation(context)
            state.update(status='OUTLINER_READY',scene_stage='OUTLINER_READY',native_read_ready=True,
                         message='Fixture read complete', selected_camera='camera-' + context.picker_shot_uuid,
                         start_frame=101, end_frame=105, current_frame=101, source_fps=24)
            self.node._write_state(state)
        with patch.object(picker, '_norm_path', side_effect=blocked), patch.object(self.node, '_read_scene_mode', side_effect=fake_read):
            worker=threading.Thread(target=self.node._handle_picker_command,args=(self.command(1),))
            worker.start()
            try:
                self.assertTrue(entered.wait(3))
                self.assertEqual(self.receipts()[SHOTS[0]]['status'], 'running')
                current = self.node._picker_state()
                self.assertTrue(current['picker_read_busy'])
                echo = {**current, 'picker_read_busy': False, 'active_picker_shot_uuid': SHOTS[1]}
                self.assertEqual(self.node._merge_render_guarded_widget_state(current, echo)['active_picker_shot_uuid'], SHOTS[0])
                rename = copy.deepcopy(current)
                rename['picker_shots'][0].update(name='late rename', revision=100)
                self.assertNotEqual(self.node._merge_render_guarded_widget_state(current, rename)['picker_shots'][0]['name'], 'late rename')
                self.assertEqual(self.node._picker_state()['backend_ack_action_id'], 'read-1')
                timings=[]
                for index in range(2,6):
                    started=time.perf_counter()
                    self.node._handle_picker_command(self.command(index))
                    timings.append(time.perf_counter()-started)
                    self.assertEqual(self.receipts()[SHOTS[index-1]]['status'],'queued')
                self.assertLess(max(timings), 0.5)
                self.assertEqual(len(self.node._hmb_read_queue),4)
                self.assertEqual(read_order,[])
                self.node._handle_picker_command(self.command(2,'duplicate-2'))
                self.assertEqual(len(self.node._hmb_read_queue),4)
                self.assertEqual(self.receipts()[SHOTS[1]]['action_id'],'duplicate-2')
                cancel = self.command(3,'cancel-3')
                cancel['action']='stop_read'
                self.node._handle_picker_command(cancel)
                self.assertEqual(self.receipts()[SHOTS[2]]['status'],'cancelled')
                cancel['action_id']='cancel-3-repeat'
                self.node._handle_picker_command(cancel)
                self.assertFalse(self.node._hmb_cancel_requested.is_set(), 'Repeated STOP must not cancel another Shot')
                stale_cancel=self.command(2,'stale-cancel-2')
                stale_cancel['action']='stop_read'
                stale_cancel['payload']['target_action_id']='retired-request'
                self.node._handle_picker_command(stale_cancel)
                self.assertEqual(self.receipts()[SHOTS[1]]['status'],'queued')
                state=self.node._picker_state()
                next(row for row in state['picker_shots'] if row['workspace_uuid']==SHOTS[3])['bound_shot_uuid']='33333333-3333-4333-8333-333333333333'
                self.node._write_state(state)
                self.assertEqual(next(row for row in self.node._picker_state()['picker_shots'] if row['workspace_uuid']==SHOTS[3])['bound_shot_uuid'],'33333333-3333-4333-8333-333333333333')
            finally:
                release.set()
                worker.join(8)
            self.assertFalse(worker.is_alive())
        self.assertEqual(read_order,[SHOTS[0],SHOTS[1],SHOTS[4]])
        current = self.node._picker_state()
        self.assertFalse(current['picker_read_busy'])
        echo = {**current, 'active_picker_shot_uuid': SHOTS[1]}
        self.assertEqual(self.node._merge_render_guarded_widget_state(current, echo)['active_picker_shot_uuid'], SHOTS[1])
        self.assertEqual([self.receipts()[shot]['status'] for shot in SHOTS],['complete','complete','cancelled','cancelled','complete'])
        self.assertFalse(self.node._hmb_read_queue_running)
        self.assertFalse(self.node._hmb_process_lock.locked())
        self.assertEqual(self.media()['videos'],before['videos'])
        self.assertEqual([row[2] for row in self.media()['rows']],[row[2] for row in before['rows']])
        for index in range(1,6):
            self.assertEqual((self.base/f'preserved-{index}.mp4').read_bytes(),f'original-{index}'.encode())

    def test_read_stop_only_cancels_the_scoped_live_reservation(self):
        def stop(number, target, key):
            command = self.command(number, key)
            command["action"] = "stop_read"
            command["payload"]["target_action_id"] = target
            self.node._handle_picker_command(command)
        held = object()
        observed = []
        def read(scene, context=None):
            self.node._hmb_active_process = held
            try:
                stop(2, "read-1", "wrong-owner")
                stop(1, "retired", "wrong-request")
                observed.append(self.node._hmb_cancel_requested.is_set())
                stop(1, "read-1", "stop-request")
                stop(1, "read-1", "stop-repeated")
                observed.append(self.node._hmb_cancel_requested.is_set())
            finally:
                self.node._hmb_active_process = None
            raise RuntimeError("cancelled fixture")
        before = self.media()
        with patch.object(picker, "_terminate_process") as terminate, patch.object(self.node, "_read_scene_mode", side_effect=read):
            self.node._handle_picker_command(self.command(1))
            self.assertEqual(observed, [False, True])
            terminate.assert_called_once_with(held)
            self.assertEqual(self.receipts()[SHOTS[0]]["status"], "cancelled")
            self.node._hmb_cancel_requested.clear()
            self.node._hmb_pending_operation_id = "another-reservation"
            stop(1, "read-1", "late-duplicate")
            self.assertFalse(self.node._hmb_cancel_requested.is_set())
            self.assertEqual(self.media(), before)

    def test_stop_after_dequeue_before_reservation(self):
        publish = self.node._publish_picker_read_receipt
        def before_reservation(job, status, message, **kwargs):
            publish(job, status, message, **kwargs)
            if status == "running":
                cancel = self.command(1, "stop-before-reserve")
                cancel["action"] = "cancel_pending"
                cancel["payload"]["target_action_id"] = "read-1"
                self.node._handle_picker_command(cancel)
        with patch.object(self.node, "_publish_picker_read_receipt", side_effect=before_reservation), patch.object(self.node, "_read_scene_mode") as read:
            self.node._handle_picker_command(self.command(1))
            self.assertEqual(self.receipts()[SHOTS[0]]["status"], "cancelled")
            read.assert_not_called()
            self.node._handle_picker_command(self.command(1, "next-read"))
            read.assert_called_once()

    def test_complete_receipt_follows_the_resolved_scene_for_mask_copy(self):
        # Simulate a mapped drive resolving to a different spelling without a share.
        resolved = (self.base / "resolved" / self.scene.name).as_posix()
        def read_resolved(scene, context=None):
            state = self.node._picker_state_for_operation(context)
            state.update(status='OUTLINER_READY', scene_stage='OUTLINER_READY', native_read_ready=True,
                         scene_path=resolved, scene_draft_path=resolved, scene_request_path=resolved,
                         native_metadata={'scene_path': resolved})
            self.node._write_state(state)
        with patch.object(self.node, '_read_scene_mode', side_effect=read_resolved):
            self.node._handle_picker_command(self.command(1))
        receipt = self.receipts()[SHOTS[0]]
        self.assertEqual(receipt['status'], 'complete')
        self.assertEqual(receipt['scene_path'], resolved)
        self.assertFalse(self.node._picker_state()['picker_read_busy'])

    def test_missing_scene_has_failed_receipt_and_next_read_is_not_locked(self):
        missing=self.command(1)
        missing['payload']['scene_path']=str(self.base/'absent.mb')
        self.node._handle_picker_command(missing)
        self.assertEqual(self.receipts()[SHOTS[0]]['status'],'failed')
        self.assertFalse(self.node._picker_state()['picker_read_busy'])
        self.assertFalse(self.node._hmb_read_queue_running)
        self.assertFalse(self.node._hmb_process_lock.locked())
        self.assertEqual(self.node._picker_state()['backend_ack_action_id'],'read-1')
        self.node._handle_picker_command(self.command(2))
        self.assertNotEqual(self.receipts()[SHOTS[1]]['status'],'queued')

    def test_saved_receipts_and_embedded_actions_are_not_replayed(self):
        state=self.node._picker_state()
        state['picker_read_busy']=True
        state['read_requests_by_shot']={SHOTS[0]:{'action_id':'retired','status':'queued'}}
        state[picker.WIDGET_STATE_EMBEDDED_COMMAND_FIELD]=self.command(1)
        recovered, changed=picker._recover_orphaned_runtime_state(state)
        self.assertTrue(changed)
        self.assertNotIn('picker_read_busy',recovered)
        self.assertNotIn('read_requests_by_shot',recovered)
        self.assertNotIn(picker.WIDGET_STATE_EMBEDDED_COMMAND_FIELD,recovered)

    def test_old_shot_cannot_restore_its_scene_from_a_late_generate_click(self):
        for new_path in ('', (self.base/'renamed.mb').as_posix()):
            state = self.node._picker_state()
            state.update(channel_uuid=BOUND[0], picker_scene_owner_uuid=SHOTS[0],
                         scene_path=new_path, scene_request_path=new_path, scene_draft_path=new_path,
                         native_read_ready=bool(new_path))
            self.node._write_state(state)
            with patch.object(self.node, '_start_ui_operation') as start:
                for action in ('run_video', 'render_snapshot', 'render_original_preview'):
                    cmd = self.command(1, action + str(bool(new_path)))
                    cmd['action'] = action
                    cmd['payload']['include_original'] = True
                    self.node._handle_picker_command(cmd)
                    start.assert_not_called()
                    self.assertEqual(self.node._picker_state()['scene_path'], new_path)
                    self.assertEqual(self.node._picker_state()['backend_ack_action_id'], cmd['action_id'])

    def test_native_worker_preserves_callers_contextvars(self):
        marker=ContextVar('picker-fixture-workflow', default='lost')
        completed=threading.Event()
        observed=[]
        token=marker.set('captured-workflow')
        try:
            self.node._schedule_action_worker('clear_log','context-fixture',lambda:(observed.append(marker.get()),completed.set()))
        finally:
            marker.reset(token)
        self.assertTrue(completed.wait(3))
        self.assertEqual(observed,['captured-workflow'])

    def test_receipt_publication_failure_releases_queue_without_starting_dcc(self):
        with patch.object(self.node, '_write_state', side_effect=RuntimeError('private publication failure')):
            with self.assertRaisesRegex(RuntimeError,'private publication failure'):
                self.node._handle_picker_command(self.command(1))
        self.assertFalse(self.node._hmb_read_queue_running)
        self.assertEqual(self.node._hmb_read_queue,[])
        self.assertEqual(self.node._hmb_read_requests[SHOTS[0]]['status'],'failed')
        self.assertFalse(self.node._hmb_process_lock.locked())


if __name__ == '__main__': unittest.main(verbosity=2)
