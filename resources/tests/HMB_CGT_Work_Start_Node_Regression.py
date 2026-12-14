"""Post-commit CGT lifecycle: mocked helpers, no CGT/network/subprocess writes."""
from __future__ import annotations
import copy, socket, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
from unittest import mock
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import HMBImageAssetLibrary as image
import _hmb_shot_routing as routing
import _hmb_cgt as cgt


def guid():return str(uuid4())

class CGTWorkNode(unittest.TestCase):
 def setUp(self):
  self.net=mock.patch.object(socket.socket,'connect',side_effect=AssertionError('network forbidden'));self.net.start();self.addCleanup(self.net.stop)
  self.net2=mock.patch.object(socket,'create_connection',side_effect=AssertionError('network forbidden'));self.net2.start();self.addCleanup(self.net2.stop)
  self.proc=mock.patch.object(subprocess,'run',side_effect=AssertionError('subprocess forbidden'));self.proc.start();self.addCleanup(self.proc.stop)
  self.proc2=mock.patch.object(subprocess,'Popen',side_effect=AssertionError('subprocess forbidden'));self.proc2.start();self.addCleanup(self.proc2.stop)
  self.account,self.project,self.pipeline=guid(),guid(),guid()
  self.state=image._default_state();self.state.update(project_root='C:/fixture/superwings12',project_id='superwings12',project_uid='fixture-project')
  self.state['assets']=[{'asset_library_id':'fixture-library','asset_id':'fixture-asset',
   'source_uid':'fixture-media','image_name':'fixture-image','path':'C:/fixture/media.png',
   'source_kind':'user','selected':True,'selection_order':1}]
  self.state['shot_routing']['shots'][0]['selected_source_uids']=['fixture-media']
  self.state=image._normalize_state(self.state)
  scope={'origin':'https://fixture.invalid','project_id':self.project,'project_db':'fixture_db','module':'shot','module_type':'task','pipeline_id':self.pipeline,'account_id':self.account}
  self.members=[];rows=[]
  for i,status in enumerate(('Wait','Work'),1):
   task,entity=guid(),guid();name=f'e201s{i:03d}c001__';parsed=routing.hierarchy_parse_name(name)
   identity={'task_id':task,'entity_id':entity,'pipeline_id':self.pipeline}
   row={'task_id':task,'identity':identity,'source_name':name,'episode':'e201','pipeline_id':self.pipeline,'artist':'Fixture','status':status}
   self.members.append({'member_id':'cgt:'+task.lower(),'origin':'cgt','manual_uuid':guid(),
    'source_name':parsed['source_name'],'canonical_name':parsed['canonical_name'],
    'gp_shot_uuid':self.state['shot_routing']['shots'][0]['shot_uuid'] if i==1 else guid(),
    'parent_id':None,'selection_order':i,'cgt_task_id':task,'artist':'Fixture','status':status,'cgt_identity':identity})
   rows.append(row)
  self.members[1]['parent_id']=self.members[0]['member_id']
  self.binding={'schema':routing.SHOT_HIERARCHY_SCHEMA,'version':2,'binding_id':guid(),'revision':1,
   'project_identity':routing.hierarchy_project_key(self.state),'channel_uuid':self.state['shot_routing']['channel_uuid'],
   'cgt_account_id':self.account,'cgt_scope':scope,'members':self.members}
  self.snapshot={'status':'ready','account_id':self.account,'origin':scope['origin'],
   'project':{'id':self.project,'database':'fixture_db','entity':'superwings12'},
   'can_bind':True,'truncated':False,'tls_verified':True,'hostname_verified':True,'tasks':rows}
  self.command={'schema':routing.SHOT_HIERARCHY_REQUEST_SCHEMA,'version':1,
   'expected_generation':self.state['shot_routing']['generation'],'expected_binding_revision':0,
   'removed_member_ids':[],'binding':copy.deepcopy(self.binding)}
  self.node=object.__new__(image.HMBImageAssetLibrary);self.node._hmb_node_deleted=False;self.node.lock=False
  self.holder={'state':copy.deepcopy(self.state),'published':[],'responses':[]}
  self.node._current_state=lambda:copy.deepcopy(self.holder['state'])
  self.node._scan_owner_is_current=lambda:True
  def publish(value,**kwargs):
   self.holder['state']=image._normalize_state(value);self.holder['published'].append(copy.deepcopy(self.holder['state']))
   return self.holder['state']
  self.node._publish_state=publish
  self.holder['views']=[]
  self.node._publish_widget_authority_view=lambda value:self.holder['views'].append(copy.deepcopy(value))
  self.node._set_thumbnail_bridge_value=lambda value:self.holder['responses'].append(copy.deepcopy(value))
  self.intent={'schema':image.THUMBNAIL_BRIDGE_SCHEMA,'version':1,'operation':'cgt_confirm','phase':'request',
   'request_id':guid(),'session_id':guid(),'runtime_instance_id':self.node._thumbnail_runtime_id(self.state),
   'project_identity':routing.hierarchy_project_key(self.state),'hierarchy_request':self.command}
  self.observed=[{**copy.deepcopy(row),'status':'Work'} for row in rows]
  self.result={'schema':'hmb-cgt-work-start-result-v1','status':'completed','updated_count':1,'observed_tasks':self.observed}
  self.catalog=mock.patch.object(cgt,'catalog',return_value=copy.deepcopy(self.snapshot));self.catalogmock=self.catalog.start();self.addCleanup(self.catalog.stop)
  self.start=mock.patch.object(cgt,'start_own_wait_after_commit',return_value=copy.deepcopy(self.result));self.startmock=self.start.start();self.addCleanup(self.start.stop)
  # Join this exact fixture node before its module mocks are removed.
  # A later setUp inside a subtest can replace self.node; retain ownership.
  self.addCleanup(self._join_fixture_workers,self.node)
 def _join_fixture_workers(self,node):
  for name in ('_hmb_cgt_thread','_hmb_cgt_work_thread'):
   worker=getattr(node,name,None)
   if worker is not None:
    worker.join(4);self.assertFalse(worker.is_alive(),'fixture worker leaked: '+name)
 def drain(self,which):
  worker=getattr(self.node,which,None)
  if worker is not None:worker.join(4);self.assertFalse(worker.is_alive())
 def commit(self):
  self.node._request_cgt_read(copy.deepcopy(self.intent));self.drain('_hmb_cgt_thread');self.node._consume_cgt_result()
 def consume(self):
  self.drain('_hmb_cgt_work_thread');self.node._consume_cgt_work_results()
 def project_choice(self, *, outgoing='', keep_media=False, duplicate=False, manual=False, stale_roster=False):
  directory=tempfile.TemporaryDirectory(prefix='hmb-cgt-project-');self.addCleanup(directory.cleanup)
  root=Path(directory.name).resolve()/'projects'
  destination=root/'superwings12'/'Ai_Ct_image';destination.mkdir(parents=True)
  self.enterContext(mock.patch.object(image,'PRODUCTION_PROJECTS_ROOT',root.as_posix()))
  catalog=image._discover_project_catalog(root)
  target=catalog['projects'][0]
  self.target=target;self.roster=catalog
  self.discovery=self.enterContext(mock.patch.object(image,'_discover_shared_image_projects',return_value=catalog))
  self.image_read=self.enterContext(mock.patch.object(image,'_read_verified_image_catalog',return_value={
   'project_root':target['path'],'project_id':target['project_id'],'project_uid':target['project_uid'],
   'assets':[],'folders':[],'manifest_signature':'fixture','folder_signature':'fixture'}))
  state=self.holder['state']
  state.update(catalog_root=root.as_posix(),projects=[],project_uid=outgoing,project_id=outgoing,
               project_root=(root/outgoing/'Ai_Ct_image').as_posix() if outgoing else '')
  if stale_roster:
   state['projects']=[dict(project_id=outgoing,project_uid=outgoing,name=outgoing,path=state['project_root'])]
   state['shot_hierarchy']=dict(schema=routing.SHOT_HIERARCHY_SCHEMA,version=1,binding_id=self.binding['binding_id'],
      revision=1,project_identity=routing.hierarchy_project_key(state),channel_uuid=self.binding['channel_uuid'],
      cgt_account_id=None,members=[])
   self.command['expected_binding_revision']=1
   self.command['binding']['revision']=2
  if keep_media:
   state['assets'][0]['import_index']=1
  else:
   state['assets']=[];state['shot_routing']['shots'][0]['selected_source_uids']=[]
  if duplicate:catalog['projects'].append(dict(target,path=(root/'other'/'Ai_Ct_image').as_posix()))
  if manual:
   slot=state['shot_routing']['shots'][0]
   slot.update(name='LocalShot',name_is_custom=True)
   local_id=guid()
   member=dict(member_id='manual:'+local_id,origin='manual',manual_uuid=local_id,source_name='LocalShot',
      canonical_name='LocalShot',gp_shot_uuid=slot['shot_uuid'],parent_id=None,selection_order=1,
      artist=None,status=None,cgt_task_id=None)
   state['shot_hierarchy']=dict(schema=routing.SHOT_HIERARCHY_SCHEMA,version=1,binding_id=self.binding['binding_id'],
      revision=1,project_identity='',channel_uuid=self.binding['channel_uuid'],cgt_account_id=None,members=[member])
   self.command['expected_binding_revision']=1
   binding=self.command['binding'];binding['revision']=2
   binding['members'][0]['gp_shot_uuid']=guid()
   binding['members'].insert(0,dict(member,cgt_identity=None))
   for index,row in enumerate(binding['members'],1):row['selection_order']=index
  identity=routing.hierarchy_project_key(state)
  self.intent.update(project_identity=identity,cgt_project_id=self.project)
  self.command['expected_structure']=routing.shot_hierarchy_edit_structure(state)
  self.command['binding']['project_identity']=image._cgt_project_identity(target)
  browse=dict(self.intent,operation='cgt_catalog',request_id=guid());browse.pop('hierarchy_request')
  self.catalogmock.return_value=dict(self.snapshot,can_bind=False)
  self.node._request_cgt_read(browse);self.drain('_hmb_cgt_thread');self.node._consume_cgt_result()
  self.assertEqual(self.catalogmock.call_args.args[0],outgoing)
  self.assertFalse(self.holder['published']);self.image_read.assert_not_called()
  self.catalogmock.return_value=copy.deepcopy(self.snapshot);self.catalogmock.reset_mock()
  self.before=copy.deepcopy(state)
  return self.holder['responses'][-1]['state']
 def test_project_adoption_preserves_manual_slot_and_import(self):
  catalog=self.project_choice(manual=True,keep_media=True)
  self.assertTrue(catalog['can_bind'])
  self.assertEqual(catalog['target_project_identity'],self.command['binding']['project_identity'])
  self.commit();self.drain('_hmb_cgt_work_thread')
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed',self.holder['responses'][-1])
  self.assertEqual(self.catalogmock.call_args.args[0],'superwings12')
  saved=self.holder['state']
  self.assertEqual(saved['project_root'],self.target['path'])
  self.assertEqual(saved['shot_hierarchy']['revision'],2)
  self.assertEqual(saved['shot_hierarchy']['members'],self.command['binding']['members'])
  self.assertEqual(saved['shot_routing']['shots'][0]['selected_source_uids'],['fixture-media'])
  self.assertEqual(saved['shot_routing']['shots'][0]['name'],'LocalShot')
  self.assertIsNone(self.node._hmb_cgt_session)
  self.assertIsNone(self.node._hmb_cgt_image_choice)
  self.assertEqual(self.startmock.call_count,1)
 def test_empty_other_project_switches_only_on_confirm(self):
  catalog=self.project_choice(outgoing='Katuri8',stale_roster=True)
  self.assertTrue(catalog['can_bind'])
  self.assertTrue(self.discovery.call_args.kwargs['refresh'])
  self.assertEqual(self.holder['state']['project_id'],'Katuri8')
  self.commit()
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed')
  self.assertEqual(self.holder['state']['project_id'],'superwings12')
  self.assertEqual(len(self.holder['state']['shot_routing']['shots']),2)
 def test_changed_project_never_relabels_existing_work(self):
  self.project_choice(outgoing='Katuri8',keep_media=True)
  self.commit()
  self.assertEqual(self.holder['responses'][-1]['state']['status'],'PROJECT_IN_USE')
  self.assertEqual(self.holder['state'],self.before);self.image_read.assert_not_called()
  self.catalogmock.assert_not_called();self.startmock.assert_not_called()
 def test_no_ambiguous_match_or_guessed_path(self):
  catalog=self.project_choice(duplicate=True)
  self.assertFalse(catalog['can_bind']);self.assertNotIn('target_project_identity',catalog)
  self.commit()
  self.assertEqual(self.holder['responses'][-1]['state']['status'],'PROJECT_UNAVAILABLE')
  self.assertEqual(self.holder['state'],self.before);self.image_read.assert_not_called()
  self.catalogmock.assert_not_called();self.startmock.assert_not_called()
 def test_missing_target_after_catalog_is_rejected(self):
  self.project_choice();self.roster['projects'].clear();self.commit()
  self.assertEqual(self.holder['responses'][-1]['state']['status'],'PROJECT_UNAVAILABLE')
  self.assertEqual(self.holder['state'],self.before);self.image_read.assert_not_called()
  self.catalogmock.assert_not_called();self.startmock.assert_not_called()
 def test_project_choice_cannot_be_replayed_or_retargeted(self):
  self.project_choice()
  original=copy.deepcopy(self.intent)
  for field in ('session_id','cgt_project_id'):
   self.intent=dict(original,**{field:guid()})
   self.commit()
   self.assertEqual(self.holder['responses'][-1]['outcome'],'rejected')
  self.intent=original
  self.intent['hierarchy_request']['binding']['project_identity']='c:/untrusted'
  self.commit()
  self.assertEqual(self.holder['responses'][-1]['state']['status'],'PROJECT_UNAVAILABLE')
  self.assertEqual(self.holder['state'],self.before)
  self.catalogmock.assert_not_called();self.startmock.assert_not_called();self.image_read.assert_not_called()
 def test_permissions_and_read_lock_are_checked_again_before_switch(self):
  self.project_choice()
  for delta in (dict(can_bind=False),dict(account_id=guid()),dict(tasks=[]),dict(tls_verified=False)):
   self.catalogmock.return_value=dict(self.snapshot,**delta)
   self.commit()
   self.assertEqual(self.holder['responses'][-1]['state']['status'],'SOURCE_CHANGED')
   self.assertEqual(self.holder['state'],self.before)
  self.catalogmock.return_value=copy.deepcopy(self.snapshot)
  with mock.patch.object(self.node,'_channel_picker_read_busy',side_effect=[False,True]):
   self.commit()
  self.assertEqual(self.holder['responses'][-1]['state']['status'],'PICKER_READ_BUSY')
  self.assertEqual(self.holder['state'],self.before);self.startmock.assert_not_called()
 def test_cancelling_project_confirm_after_scan_does_not_publish(self):
  self.project_choice()
  self.node._request_cgt_read(copy.deepcopy(self.intent));self.drain('_hmb_cgt_thread')
  self.node._request_cgt_read(dict(self.intent,operation='cgt_cancel'))
  self.node._consume_cgt_result()
  self.assertEqual(self.holder['state'],self.before);self.startmock.assert_not_called()
 def test_new_wait_only_after_successful_publish_and_duplicate_request_once(self):
  self.commit();self.drain('_hmb_cgt_work_thread')
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed');self.assertEqual(self.startmock.call_count,1)
  self.assertEqual(self.holder['state']['cgt_work_start_notice']['status'],'queued')
  self.node._queue_cgt_work_start(self.intent,self.state,self.holder['state']);self.drain('_hmb_cgt_work_thread');self.assertEqual(self.startmock.call_count,1)
  self.consume();self.assertEqual(self.holder['state']['cgt_work_start_notice']['status'],'completed')
 def test_confirmation_never_uses_display_preparation(self):
  with mock.patch('_hmb_shot_basket.prepared_cgt_reader',side_effect=AssertionError('display cache cannot authorize a commit')) as prepared:
   self.commit()
   prepared.assert_not_called()
   self.assertEqual(self.catalogmock.call_count,1)
   self.assertIsNotNone(self.catalogmock.call_args.kwargs['binding'])
   self.assertEqual(self.holder['responses'][-1]['outcome'],'committed')
 def test_cgt_commit_publishes_canonical_shots_before_terminal_ack(self):
  original=self.node._set_thumbnail_bridge_value
  def respond(value):
   if value.get('outcome')=='committed':
    self.assertEqual(len(self.holder['views']),1)
    self.assertEqual(self.holder['views'][0]['shot_routing'],self.holder['state']['shot_routing'])
    self.assertEqual(len(self.holder['views'][0]['shot_routing']['shots']),2)
   original(value)
  self.node._set_thumbnail_bridge_value=respond
  self.commit()
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed')
 def test_view_transport_failure_does_not_rollback_committed_binding(self):
  self.node._publish_widget_authority_view=mock.Mock(side_effect=RuntimeError('offline view fixture'))
  self.commit()
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed')
  self.assertEqual(len(self.holder['state']['shot_routing']['shots']),2)
 def test_failed_publish_never_calls_start_or_changes_committed_state(self):
  def fail(value,**kwargs):
   if value.get('shot_hierarchy',{}).get('members'):raise RuntimeError('fixture publish failure')
   self.holder['state']=image._normalize_state(value)
  self.node._publish_state=fail;self.commit();self.assertEqual(self.startmock.call_count,0)
  self.assertEqual(self.holder['responses'][-1]['outcome'],'rejected');self.assertFalse(self.holder['state']['shot_hierarchy'])
 def test_notice_publish_failure_preserves_successfully_committed_shots(self):
  original=self.node._publish_state
  def fail_queued(value,**kwargs):
   if value.get('cgt_work_start_notice',{}).get('status')=='queued':raise RuntimeError('fixture notice failure')
   return original(value,**kwargs)
  self.node._publish_state=fail_queued;self.commit()
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed')
  self.assertEqual(self.holder['state']['cgt_work_start_notice']['status'],'failed')
  self.assertEqual([x['member_id'] for x in self.holder['state']['shot_hierarchy']['members']],[x['member_id'] for x in self.members])
  self.assertFalse(self.startmock.called)
 def test_both_notice_publications_failing_still_keep_commit(self):
  original=self.node._publish_state
  def fail_notice(value,**kwargs):
   if value.get('cgt_work_start_notice',{}).get('status') in {'queued','failed'}:
    raise RuntimeError('fixture consecutive notice failures')
   return original(value,**kwargs)
  self.node._publish_state=fail_notice;self.commit()
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed')
  self.assertEqual([x['member_id'] for x in self.holder['state']['shot_hierarchy']['members']],[x['member_id'] for x in self.members])
  self.assertFalse(self.startmock.called)
 def test_explicit_reconfirm_of_existing_wait_starts_without_replacing_shots(self):
  committed=image._normalize_state(routing.apply_shot_hierarchy_edit(self.state,self.command))
  self.holder['state']=copy.deepcopy(committed)
  before=copy.deepcopy(committed);binding=copy.deepcopy(committed['shot_hierarchy']);binding['revision']+=1
  self.intent['hierarchy_request']={'schema':routing.SHOT_HIERARCHY_REQUEST_SCHEMA,'version':1,
   'expected_generation':committed['shot_routing']['generation'],'expected_binding_revision':committed['shot_hierarchy']['revision'],
   'removed_member_ids':[],'binding':binding}
  self.commit();self.drain('_hmb_cgt_work_thread')
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed')
  self.assertEqual(self.startmock.call_count,1);self.assertIs(self.startmock.call_args.kwargs.get('include_bound_wait'),True)
  self.assertEqual(self.startmock.call_args.kwargs['previous_binding'],before['shot_hierarchy'])
  self.assertEqual(self.holder['state']['shot_hierarchy'],before['shot_hierarchy'])
  self.assertEqual(self.holder['state']['shot_routing'],before['shot_routing'])
  self.assertEqual(self.holder['state']['assets'],before['assets'])
 def test_confirmed_work_only_never_starts(self):
  self.command['binding']['members'][0]['status']='Work';self.snapshot['tasks'][0]['status']='Work'
  self.catalogmock.return_value=copy.deepcopy(self.snapshot)
  self.commit();self.drain('_hmb_cgt_work_thread');self.assertEqual(self.holder['responses'][-1]['outcome'],'committed')
  self.assertFalse(self.startmock.called)
 def test_cancel_after_commit_does_not_cancel_work_start(self):
  entered=threading.Event();release=threading.Event()
  def start(*a,**k):
   entered.set();self.assertTrue(release.wait(3));return copy.deepcopy(self.result)
  self.startmock.side_effect=start
  try:
   self.commit();self.assertTrue(entered.wait(3));cancel={**self.intent,'operation':'cgt_cancel'}
   self.node._request_cgt_read(cancel);self.assertTrue(self.node._hmb_cgt_work_thread.is_alive())
  finally:release.set()
  self.consume();self.assertEqual(self.holder['state']['cgt_work_start_notice']['status'],'completed');self.assertEqual(self.startmock.call_count,1)
 def test_failed_worker_retains_commit(self):
  self.startmock.side_effect=RuntimeError('fixture failure');self.commit();self.consume()
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed');self.assertEqual(self.holder['state']['cgt_work_start_notice']['status'],'unknown')
  self.assertEqual([x['member_id'] for x in self.holder['state']['shot_hierarchy']['members']],[x['member_id'] for x in self.members])
 def test_saved_queued_notice_restores_unknown_without_a_call(self):
  for phase in ('queued','running'):
   with self.subTest(phase=phase):
    state=copy.deepcopy(self.state);state['cgt_work_start_notice']={'schema':'hmb-cgt-work-start-notice-v1','status':phase,'request_id':'fixture-id'}
    node=object.__new__(image.HMBImageAssetLibrary)
    with mock.patch.object(image,'_get_parameter_raw',return_value=state):
     restored=image.HMBImageAssetLibrary._current_state(node)
    self.assertEqual(restored['cgt_work_start_notice']['status'],'unknown');self.assertFalse(self.startmock.called)
 def test_late_results_are_discarded_for_new_project_or_deleted_node(self):
  for changed in ('project','deleted'):
   with self.subTest(changed=changed):
    self.setUp();self.commit();self.drain('_hmb_cgt_work_thread')
    if changed=='project':self.holder['state']['project_root']='C:/fixture/other-project'
    else:self.node._hmb_node_deleted=True
    before=copy.deepcopy(self.holder['state']);self.node._consume_cgt_work_results()
    self.assertEqual(self.holder['state'],before)
 def test_factual_status_rebase_preserves_names_uuids_and_parent(self):
  self.commit();self.drain('_hmb_cgt_work_thread');before=copy.deepcopy(self.holder['state']);self.node._consume_cgt_work_results();after=self.holder['state']
  self.assertEqual(after['shot_routing'],before['shot_routing'])
  self.assertEqual(after['assets'],before['assets'])
  self.assertEqual(after['shot_routing']['shots'][0]['selected_source_uids'],['fixture-media'])
  old,new=before['shot_hierarchy'],after['shot_hierarchy']
  self.assertEqual(new['revision'],old['revision']+1)
  for a,b in zip(old['members'],new['members']):
   aa,bb=copy.deepcopy(a),copy.deepcopy(b);aa.pop('status');bb.pop('status');self.assertEqual(aa,bb)
  self.assertEqual(new['members'][0]['status'],'Work');self.assertEqual(new['members'][1]['parent_id'],old['members'][1]['parent_id'])

 def test_open_dialog_survives_media_generation_and_factual_status_refresh(self):
  self.commit();self.drain('_hmb_cgt_work_thread')
  opened=copy.deepcopy(self.holder['state'])
  binding=copy.deepcopy(opened['shot_hierarchy']);binding['revision']+=1
  binding['members'][1]['parent_id']=None
  command={'schema':routing.SHOT_HIERARCHY_REQUEST_SCHEMA,'version':1,
   'expected_generation':opened['shot_routing']['generation'],
   'expected_binding_revision':opened['shot_hierarchy']['revision'],
   'expected_structure':routing.shot_hierarchy_edit_structure(opened),
   'removed_member_ids':[],'binding':binding}
  self.node._consume_cgt_work_results()
  self.holder['state']['shot_routing']['generation']+=3
  self.holder['state']['assets'][0].update(source_uid='latest-selection',selected=True)
  self.holder['state']['shot_routing']['shots'][0]['selected_source_uids']=['latest-selection']
  self.snapshot['tasks'][0]['status']='Work';self.catalogmock.return_value=copy.deepcopy(self.snapshot)
  self.intent['hierarchy_request']=command;self.intent['request_id']=guid()
  self.commit()
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed')
  saved=self.holder['state']
  self.assertIsNone(saved['shot_hierarchy']['members'][1]['parent_id'])
  self.assertEqual(saved['shot_hierarchy']['members'][0]['status'],'Work')
  self.assertEqual(saved['shot_routing']['shots'][0]['selected_source_uids'],['latest-selection'])
  self.assertEqual([r['shot_uuid'] for r in saved['shot_routing']['shots']],
   [r['shot_uuid'] for r in opened['shot_routing']['shots']])

 def test_authenticated_status_change_between_selection_and_confirm(self):
  self.catalogmock.return_value['tasks'][0]['status']='Work'
  self.commit()
  self.assertEqual(self.holder['responses'][-1]['outcome'],'committed')
  saved=self.holder['state']['shot_hierarchy']['members']
  self.assertEqual([m['gp_shot_uuid'] for m in saved],[m['gp_shot_uuid'] for m in self.members])
  self.assertEqual(saved[0]['status'],'Work')

 def test_stale_structural_confirm_returns_result_without_native_parameter_exception(self):
  self.command['expected_structure']=routing.shot_hierarchy_edit_structure(self.state)
  self.holder['state']['shot_routing']['generation']+=1
  self.holder['state']['shot_routing']['shots'][0]['name']='A concurrently renamed Shot'
  before=copy.deepcopy(self.holder['state'])
  self.commit()
  self.assertEqual(self.holder['responses'][-1]['outcome'],'rejected')
  self.assertEqual(self.holder['responses'][-1]['state']['status'],'SHOT_STRUCTURE_CHANGED')
  self.assertEqual(self.holder['state'],before)
  self.catalogmock.assert_not_called();self.startmock.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)
