"""Actual isolated SDK: private Only lifecycle over mocked lowest Broker I/O.

Native node construction, parameter validation, immutable requests, atomic local
files and serialize/delete/reopen are real. Provider, auth and HTTP are fixture
boundaries; this script must never connect to an open editor or real Broker.
"""
from __future__ import annotations

import asyncio
from contextlib import ExitStack, nullcontext
from copy import deepcopy
from email.message import Message
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import HMBSeedanceGeneration as target
import _hmb_my_box as protocol
import _hmb_my_box_node as controller_module
from griptape.artifacts import VideoUrlArtifact
from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
from griptape_nodes.retained_mode.engine import engine_scope
from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
from griptape_nodes.retained_mode.events.node_events import (
    CreateNodeRequest, DeleteNodeRequest, DeserializeNodeFromCommandsRequest, SerializeNodeToCommandsRequest,
)
from griptape_nodes.serialization.values import decode_value
from _hmb_cloud_proof_fixtures import CloudInputFixture
from PIL import Image

BASE = 'https://broker.invalid/GripTapeServer'
WID = 'mbx_' + '1' * 32
SELECTION = dict(schema=protocol.SELECTION_SCHEMA, version=1, selection_source='only_my_box',
    scope=protocol.SCOPE, workspace_id=WID, explicit_selection=True)
WORKSPACE = dict(workspace_id=WID, scope=protocol.SCOPE, selection=SELECTION, created_at=1)
CAPABILITIES = dict(schema=protocol.CAPABILITIES_SCHEMA, version=1, implemented=True, enabled=True,
    generation_enabled=True, workspace_management_enabled=True, reason_code=None,
    budget_limits_supported=False, project_source_reuse_enabled=False,
    selection_schema=protocol.SELECTION_SCHEMA, selection_source='only_my_box', scope=protocol.SCOPE,
    publish_to_reviews=False, image_results_included=False, generation_modes=['only'],
    output_media_types=['video'], generation_endpoint='/api/v1/generate/video', workspace=WORKSPACE,
    automatic_deletion_enabled=False, management_deadline_disables_media=False, default_management_days=30)
FINAL_CONTRACT=dict(schema='hmb-only-my-box-draft-final-v1',version=1,detail_field='draft_final',
    projection_scope='preview_source_detail_only',final_child_detail_state='not_draft',eligibility_scope='source_only',
    requires_generation_enabled=True,existing_child_has_precedence=True,resubmit_allowed=False,
    expiry_basis='source_creation_provider_limit',source_ttl_seconds=7*86400,
    final_client_request_id_required=False,client_key_namespace_conflicts_rejected=True,
    states=['available','reserved','running','completed','expired','not_draft'],
    final_client_request_id_rule='mbx-final-v1-{source_task_hex32}')
# Container fixture only. Decoder seam is mocked explicitly; no claim of codec
# or visual quality is derived from these bytes. Atomic storage is unmocked.
MOV = (b'\x00\x00\x00\x18ftypqt  \x00\x00\x00\x00qt  isom'
       b'\x00\x00\x00\x10moov\x00\x00\x00\x08mvhd'
       + (len(b'original-my-box-bytes')+8).to_bytes(4,'big') + b'mdatoriginal-my-box-bytes')
assert target._video_container_matches_format(MOV,'mov'), 'The fixture must pass the real MOV container parser'
MP4=MOV.replace(b'qt  ',b'mp42')
assert target._video_container_matches_format(MP4,'mp4'), 'The fixture must pass the real MP4 container parser'
with io.BytesIO() as frame_stream:
    Image.new('RGB', (2, 2), '#457caa').save(frame_stream, format='PNG')
    FRAME = frame_stream.getvalue()
ARK_DRAFT_ID = 'cgt-20991129121112-fixture'
STOCK_CAPABILITY = dict(schema=protocol.STOCK_SCHEMA, scope=protocol.SCOPE, route='ark',
    cloud_host=protocol.STOCK_CLOUD_HOST, workspace_id=WID, draft_preview=True,
    normal_generation=True, return_last_frame=True)
FORBIDDEN_PROJECT_FIELDS = {'project_id','project_name','hmb_shot','episode','web_search','content_filter','user_id','owner_id',
    'project_selection','hmb_project_selection','shot_id','shot_name','generation_origin'}

def forbidden(*args, **kwargs):
    raise AssertionError('Live HTTP, provider, account secrets or public workflow side effects are forbidden')

original_connect = socket.socket.connect
def local_connect(sock, address):
    if isinstance(address, tuple) and address[0] in {'127.0.0.1','::1','localhost'}:
        return original_connect(sock, address)
    return forbidden()

class VideoResponse(io.BytesIO):
    def __init__(self, url, raw=MOV):
        super().__init__(raw); self.url=url; self.status=200; self.headers=Message()
        self.headers['Content-Type']='image/png' if raw==FRAME else 'video/quicktime' if raw==MOV else 'video/mp4'
        self.headers['Content-Length']=str(len(raw))
        self.headers['ETag']='"'+hashlib.sha256(raw).hexdigest()+'"'
    def geturl(self): return self.url

class Backend:
    def __init__(self):
        self.server_url=BASE; self.calls=[]; self.created=[]; self.downloads=[]; self.jobs={}
        self.capabilities=deepcopy(CAPABILITIES); self.workspace=deepcopy(WORKSPACE)
        self.create_error=None; self.capability_error=None; self.refresh_error=None; self.status='completed'
        self.cloud_proof_reply = {'_http_status': 200, 'provider_submitted': False, 'files': []}
        self.token = 'OFFLINE_FIXTURE_TOKEN'
        self.refresh_step = None
        self.block_stage=''; self.started=threading.Event(); self.release=threading.Event()
        self.after_download=None; self.before_create=None; self.features=[]
        self.bridge=self.Bridge(self)
    def wait(self, stage):
        if self.block_stage==stage:
            self.started.set()
            if not self.release.wait(8): raise AssertionError('Fixture blocked '+stage+' was not released')
    def job(self, payload, number):
        tid='job-mybox-'+f'{number:032x}'
        url=self.server_url+protocol.API+'/items/'+tid+'/media?download=1'
        options = payload.get(protocol.STOCK_FIELD, {}).get('payload', payload)
        job=dict(schema=protocol.JOB_SCHEMA,version=1,task_id=tid,job_id=tid,workspace_id=WID,
            scope=protocol.SCOPE,publish_to_reviews=False,generation_mode='only',resubmit_allowed=False,
            client_request_id=payload['client_request_id'],provider=payload['provider'],model=payload['model'],
            task=payload.get('hmb_generation_task',target.TASK_TEXT_ONLY),
            output_format=options.get('output_format','mov'),
            status=self.status,download_url=url if self.status=='completed' else None,
            video_url=url if self.status=='completed' else None,created_at=1)
        if self.capabilities.get('draft_final_detail_supported') and options.get('draft'):
            job['draft_final']=self.projection(tid)
            if protocol.STOCK_FIELD in payload:
                job['draft_final'].update(stock_request_required=True, stock_draft_source=dict(
                    broker_job_id=tid, provider_draft_id=ARK_DRAFT_ID, workspace_id=WID,
                    expires_at=job['draft_final']['expires_at'], route='ark'))
        if self.status=='completed' and options.get('return_last_frame'):
            job.update(last_frame_status='ready', last_frame_url=url.rsplit('/',1)[0]+'/last-frame')
        if payload.get('draft_job_id'):
            job['draft_parent_task_id']=payload['draft_job_id']
        return job
    def projection(self, source, state='available', child=None, child_status=None):
        return dict(schema='hmb-only-my-box-draft-final-v1',version=1,state=state,eligible=state=='available',
            source_task_id=source,child_task_id=child,child_status=child_status,
            expires_at=None if state=='not_draft' else 9999999999,expiry_basis='source_creation_provider_limit',
            workspace_id=WID,selection=deepcopy(SELECTION),final_client_request_id='mbx-final-v1-'+source.removeprefix('job-mybox-'),
            eligibility_scope='source_only',resubmit_allowed=False,reason_code=None if state=='available' else 'my_box_draft_final_'+state)
    def enable_final(self):
        self.capabilities.update(draft_final_detail_supported=True,draft_final_contract=deepcopy(FINAL_CONTRACT))
    def scoped_projection(self, source):
        projection = self.projection(source)
        slots = {}
        for quality in ('1080p', '4k'):
            key = 'mbx-final-v2-' + source.removeprefix('job-mybox-') + '-' + quality
            jobs = [job for job in self.jobs.values() if job['client_request_id'] == key]
            slot = self.projection(source, 'completed', jobs[0]['job_id'], 'completed') if jobs else self.projection(source)
            slots[quality] = dict(slot, final_client_request_id=key, eligibility_scope='source_resolution')
        projection['finals_by_resolution'] = slots
        return projection
    class Bridge:
        def __init__(self, backend): self.backend=backend; self.server_url=backend.server_url; self._opener=self
        def _load_access_token(self): return self.backend.token
        def require_seedance_features(self, **kwargs):
            self.backend.features.append(('normal',deepcopy(kwargs))); return kwargs['output_format']
        def require_seedance_draft_features(self, **kwargs):
            self.backend.features.append(('draft',deepcopy(kwargs))); return kwargs['output_format']
        def _request_json(self, method, path, **kwargs):
            b=self.backend
            digest = kwargs.get('expected_auth_digest')
            if digest and digest != hashlib.sha256(self._load_access_token().encode()).hexdigest():
                raise target._DraftFinalPreflightError('offline auth digest mismatch')
            b.calls.append((method,path,deepcopy(kwargs)))
            if path == '/api/v1/preflight/griptape-cloud':
                assert method == 'POST' and kwargs['payload'] == {}
                return deepcopy(b.cloud_proof_reply)
            if path.endswith('/capabilities'):
                b.wait('capabilities')
                if b.capability_error: raise b.capability_error
                reply = deepcopy(b.capabilities)
                if 'stock_request' in reply:
                    reply['workspace'] = deepcopy(b.workspace)
                    if b.workspace is None:
                        reply.pop('stock_request')
                return deepcopy(reply)
            if path.endswith('/workspace'):
                if method=='POST':
                    assert kwargs['payload']=={'explicit_selection':True}
                    b.workspace=deepcopy(WORKSPACE)
                return dict(schema=protocol.WORKSPACE_SCHEMA,version=1,workspace=deepcopy(b.workspace),created=method=='POST')
            if path=='/api/v1/generate/video':
                payload=deepcopy(kwargs['payload'])
                assert kwargs['submission'] is True and kwargs['idempotency_key']==payload['client_request_id']
                b.created.append(payload)
                job=b.job(payload,len(b.created)); b.jobs[job['task_id']]=job
                if b.before_create: b.before_create(payload)
                b.wait('create')
                if b.create_error: raise b.create_error
                return deepcopy(job)
            if path.endswith('/source-reference'):
                return dict(schema='hmb-only-my-box-source-reference-v1',version=1,scope=protocol.SCOPE,
                    target_client_request_id=kwargs['payload']['target_client_request_id'],expires_at=9999999999,
                    url=b.server_url+protocol.API+'/provider-source/'+'A'*43)
            identifier=path.removesuffix('/refresh').rsplit('/',1)[-1]
            if path.endswith('/refresh'):
                if b.refresh_error:
                    raise b.refresh_error
                if b.refresh_step is not None:
                    b.refresh_step(identifier)
            matches=[job for key,job in b.jobs.items() if key==identifier or job['client_request_id']==identifier]
            if len(matches)!=1: raise AssertionError('Unmatched private Task lookup: '+identifier)
            return deepcopy(matches[0])
        def open(self, request, timeout):
            b=self.backend; b.downloads.append(request.full_url); b.wait('download')
            if request.full_url.endswith('/last-frame'):
                assert any(job.get('last_frame_url') == request.full_url for job in b.jobs.values())
                return VideoResponse(request.full_url, FRAME)
            matched=[job for job in b.jobs.values() if job.get('download_url')==request.full_url]
            raw=MP4 if matched and matched[0].get('output_format')=='mp4' else MOV
            result=VideoResponse(request.full_url,raw)
            if b.after_download: b.after_download()
            return result
    def posts(self, suffix): return [row for row in self.calls if row[0]=='POST' and row[1].endswith(suffix)]

class MyBoxNodeTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='hmb-my-box-native-sdk-')
        self.addCleanup(self.temporary.cleanup); self.folder=Path(self.temporary.name); self.origin=BASE
        environment={name:str(self.folder/name) for name in ('APPDATA','LOCALAPPDATA','XDG_CONFIG_HOME',
            'XDG_DATA_HOME','XDG_STATE_HOME','XDG_CACHE_HOME')}
        self.media_schedule=mock.Mock()
        self.patches=[mock.patch.dict(os.environ,environment),
            mock.patch('_hmb_client_review_media.schedule_completed_review_media',self.media_schedule),
            mock.patch.object(socket,'create_connection',forbidden),
            mock.patch.object(socket.socket,'connect',local_connect),
            mock.patch.object(urllib.request,'urlopen',forbidden),
            mock.patch.object(urllib.request.OpenerDirector,'open',forbidden),
            mock.patch.object(target._broker_transport,'_broker_load_token',forbidden),
            mock.patch.object(target._broker_config,'load_broker_base_url',side_effect=lambda:self.origin),
            mock.patch('_hmb_video_delivery.remux_private_video_to_mov', side_effect=self.remux_fixture),
            mock.patch.object(target,'_validate_decodable_mp4_file',side_effect=self.verify_staged_bytes)]
        for patch in self.patches: patch.start(); self.addCleanup(patch.stop)
        logging.disable(logging.CRITICAL); self.addCleanup(logging.shutdown)
        scope=engine_scope(); self.engine=scope.__enter__(); self.addCleanup(scope.__exit__,None,None,None)
        self.engine.event_manager.initialize_queue()
        result=self.engine.handle_request(EnsureWorkflowAndFlowRequest(flow_name='PrivateOnlyOffline'))
        self.assertTrue(result.succeeded(),str(result.result_details))
        if getattr(result, 'open_workflow', None) is not None:
            self.enterContext(self.engine.bind_workflow(self.engine.open_workflows.get(result.open_workflow.workflow_id)))
        self.flow=self.engine.flow_manager.get_flow_by_name(result.flow_name)
        self.schema=LibrarySchema.model_validate_json((ROOT/'griptape-nodes-library.json').read_text('utf-8-sig'))
        self.library=LibraryRegistry.generate_new_library(self.schema)
        self.addCleanup(LibraryRegistry.unregister_library,self.schema.name,event_manager=self.engine.event_manager)
        definition=next(row for row in self.schema.nodes if row.class_name=='HMBSeedanceGeneration')
        self.library.register_lazy_node_type(definition.class_name,definition.metadata,lambda:target.HMBSeedanceGeneration)
        self.backend=Backend(); self.decode_checks=[]; self.node=self.create('Private Only')
    def verify_staged_bytes(self, path, verifier=None):
        raw=Path(path).read_bytes(); self.assertIn(raw,(MOV,MP4)); self.decode_checks.append(str(path))
    def remux_fixture(self, source, destination):
        self.assertEqual(Path(source).read_bytes(), MP4)
        self.assertEqual(Path(destination).suffix, '.mov')
        Path(destination).write_bytes(MOV)
    def send(self, request):
        request.broadcast_result=False; result=self.engine.handle_request(request)
        self.assertTrue(result.succeeded(),str(result.result_details)); return result
    def configure(self, node):
        node._ensure_broker_connected=mock.AsyncMock(return_value=self.backend.bridge)
        node._hmb_my_box_broker_factory=protocol.MyBoxBroker
        node._hmb_my_box_journal_root=self.folder/'private-journal'
        node._output_file.build_file=lambda:target._SeedanceDraftOutputDestination(str(self.folder/'original.mov'))
        node.publish_update_to_parameter=mock.Mock()
        for name in ('_prepare_managed_agent_shot','_process_generation','_capture_imageasset_project_selection'):
            setattr(node,name,mock.AsyncMock(side_effect=forbidden) if name.startswith('_prepare') or name=='_process_generation' else mock.Mock(side_effect=forbidden))
        return node
    def create(self, name, mode='only'):
        intent=dict(schema=target.SEEDANCE_EXECUTION_MODE_SCHEMA,version=1,mode=mode,revision=1)
        result=self.send(CreateNodeRequest(node_type='HMBSeedanceGeneration',specific_library_name=self.schema.name,
            node_name=name,metadata={target.SEEDANCE_EXECUTION_MODE_METADATA:intent},create_error_proxy_on_failure=False))
        node=self.configure(self.engine.node_manager.get_node_by_name(result.node_name))
        from _hmb_seedance_shot_code_fixture import set_test_shot_code
        set_test_shot_code(node, target)
        values=dict(model_id=target.MODEL_NAME_SEEDANCE_2_5,task=target.TASK_TEXT_ONLY,
            prompt='Private exact {literal} 0 OFF 한국어',resolution='480p',duration=4,output_format='mov',
            generate_audio=False,draft_action=target.DRAFT_ACTION_PREVIEW,only_project=protocol.MY_BOX_LABEL,
            local_video_upload_service=target.LOCAL_VIDEO_UPLOAD_GRIPTAPE,
            output_file=str(self.folder/'original.mov'))
        # Author through the real editor callback path. initial_setup=True
        # deliberately skips metadata refresh and cannot model a user opening
        # the Draft dropdown after changing constructor 1080p to 480p.
        for key,value in values.items(): node.set_parameter_value(key,value)
        return node
    def controller(self, node=None): return (node or self.node)._hmb_my_box_controller()
    def run_node(self, node=None, **kwargs): return asyncio.run(self.controller(node).run(**kwargs))
    def use_external_video_fixture(self, reference):
        cloud = CloudInputFixture(self.folder)
        async def download(url, *, destination, **kwargs):
            self.assertEqual(url, reference)
            self.assertEqual(kwargs['media_label'], 'Reference video')
            destination.write(cloud.video.read_bytes())
        self.enterContext(mock.patch.object(self.node, '_download_external_media', new=download))
        self.enterContext(mock.patch.object(self.node, '_create_gt_cloud_storage_driver', return_value=cloud))
        return cloud
    def assert_uploaded_video(self, cloud, payload, previous_count):
        self.assertEqual(len(cloud.uploads), previous_count + 1)
        content, signed_url = cloud.uploads[-1]
        self.assertEqual(content, cloud.video.read_bytes())
        self.assertEqual(payload['video_urls'], [signed_url])
    def checkpoint(self, node=None): return self.controller(node).checkpoint()
    def authored(self, node=None):
        node=node or self.node
        return {key:deepcopy(node.get_parameter_value(key)) for key in ('model_id','task','prompt','resolution',
            'duration','output_format','generate_audio','draft_action','only_project','output_file')}
    def assert_success(self, node=None, *, expected=MOV):
        node=node or self.node; artifact=node.parameter_output_values.get('VIDEO_OUT')
        self.assertIsInstance(artifact,VideoUrlArtifact,node.parameter_output_values.get('result_details'))
        self.assertEqual(Path(artifact.value).read_bytes(),expected)
        self.assertTrue(node._execution_succeeded,node.parameter_output_values.get('result_details'))
        self.assertTrue(node.parameter_output_values.get('video_url'))
        return Path(artifact.value)
    def reopen(self, node=None):
        node=node or self.node; pool={}
        serialized=self.send(SerializeNodeToCommandsRequest(node_name=node.name,
            unique_parameter_uuid_to_values=pool,serialize_all_parameter_values=True))
        name=node.name; self.send(DeleteNodeRequest(node_name=name))
        commands=deepcopy(serialized.serialized_node_commands); commands.create_node_command.node_name=name
        commands.create_node_command.override_parent_flow_name=self.flow.name
        result=self.send(DeserializeNodeFromCommandsRequest(serialized_node_commands=commands))
        reopened=self.configure(self.engine.node_manager.get_node_by_name(result.node_name))
        for indirect in serialized.set_parameter_value_commands:
            request=deepcopy(indirect.set_parameter_value_command); request.node_name=reopened.name
            request.value=decode_value(deepcopy(pool[indirect.unique_value_uuid])); request.initial_setup=True
            self.send(request)
        return reopened
    def test_constructor_and_selection_are_offline_and_scope_is_exact(self):
        self.assertTrue(controller_module.is_selected(self.node)); self.assertFalse(self.backend.calls)
        self.assertFalse(self.backend.created); self.node._ensure_broker_connected.assert_not_awaited()
        for selected in ('Select Project','슈퍼윙즈12','까투리8','my box'):
            self.node.set_parameter_value('only_project',selected,initial_setup=True)
            self.assertFalse(controller_module.is_selected(self.node),selected)
        self.node.set_parameter_value("only_project", " My Box ", initial_setup=True)
        self.assertEqual(self.node.get_parameter_value("only_project"), " My Box ")
        self.assertTrue(controller_module.is_selected(self.node))
        self.assertFalse(self.backend.calls)
    def test_preflight_has_no_auth_workspace_upload_or_post(self):
        before=self.authored(); self.controller().preflight()
        self.assertEqual(self.authored(),before); self.assertFalse(self.backend.calls)

    def test_reselect_manual_file_by_native_child_checks_bytes_and_survives_reopen(self):
        self.backend.enable_final()
        cloud = CloudInputFixture(self.folder)
        path = cloud.images[0]
        original = path.read_bytes()
        original_times = path.stat()
        self.node.set_parameter_value("task", target.TASK_REFERENCE_TO_VIDEO)
        self.node.set_parameter_value("reference_images", [str(path)])
        self.node._create_gt_cloud_storage_driver = mock.Mock(return_value=cloud)
        self.run_node()
        self.assert_success()
        saved = self.checkpoint()["render_input_sha256"]
        self.assertTrue(saved and self.controller().draft_ui_state()["final_available"])
        fields = {name: self.node.get_parameter_value(name) for name in target._RENDER_AUTHORING_FIELDS}
        before_manifest = self.node.get_parameter_value(target.ONLY_REFERENCE_DIGESTS_PARAMETER)
        self.node = self.reopen()
        self.assertEqual(before_manifest, self.node.get_parameter_value(target.ONLY_REFERENCE_DIGESTS_PARAMETER))
        restored_fields = {name: self.node.get_parameter_value(name) for name in fields}
        self.assertEqual({key: (value, restored_fields[key]) for key, value in fields.items()
                          if value != restored_fields[key]}, {})
        def reselect():
            child = self.node.get_parameter_by_name("reference_images").get_child_parameters()[0]
            self.send(SetParameterValueRequest(node_name=self.node.name, parameter_name=child.name, value=str(path)))
            asyncio.run(self.node._await_manual_reference_content())
        def replace(data):
            path.write_bytes(data)
            os.utime(path, ns=(original_times.st_atime_ns, original_times.st_mtime_ns))
        replace(bytes([original[0] ^ 1]) + original[1:])
        with mock.patch.object(self.node, "_read_manual_reference_hashes", side_effect=forbidden):
            self.assertTrue(self.controller().draft_ui_state()["run_locked"])
            self.assertEqual(self.node._render_authoring_digest(), saved)
        reselect()
        self.assertNotEqual(self.node._render_authoring_digest(), saved)
        ui = self.controller().draft_ui_state()
        self.assertFalse(ui["run_locked"] or ui["final_available"])
        replace(original)
        reselect()
        self.assertEqual(self.node._render_authoring_digest(), saved)
        self.assertTrue(self.controller().draft_ui_state()["run_locked"])
        self.node._create_gt_cloud_storage_driver = mock.Mock(return_value=cloud)
        self.run_node()
        self.assert_success()
        self.assertEqual(len(self.backend.created), 2)
        # A Project Only node uses the same stock control and shared verifier.
        self.node = self.create("Project Only manual references")
        self.node.set_parameter_value("only_project", "superwings12")
        self.node.set_parameter_value("task", target.TASK_REFERENCE_TO_VIDEO)
        self.node.set_parameter_value("reference_images", [str(path)])
        asyncio.run(self.node._await_manual_reference_content())
        self.node._remember_completed_render({"render_input_sha256": self.node._render_authoring_digest()})
        reselect()
        self.assertTrue(self.node._matching_completed_render())
        path.unlink()
        with self.assertRaisesRegex(ValueError, "select the file again|Select the file again"):
            reselect()
        self.assertTrue(self.node._draft_ui_state()["run_locked"])
        replace(original)
        reselect()
        self.assertTrue(self.node._matching_completed_render())
        self.node.set_parameter_value("reference_images", [path.as_uri()])
        asyncio.run(self.node._await_manual_reference_content())
        uri_key = next(iter(self.node._local_reference_paths(path.as_uri())))
        self.assertEqual(self.node.get_parameter_value(target.ONLY_REFERENCE_DIGESTS_PARAMETER)[uri_key],
                         hashlib.sha256(original).hexdigest())

    def test_missing_manual_image_identifies_only_its_slot_and_keeps_verified_siblings(self):
        self.node.set_parameter_value("task", target.TASK_REFERENCE_TO_VIDEO)
        valid = self.folder / "valid.png"
        missing = self.folder / "removed.png"
        valid.write_bytes(b"Local reference content")
        self.node.set_parameter_value("reference_images", [str(valid), str(missing)])
        with self.assertRaisesRegex(ValueError, r"reference_images\[2\].*removed\.png.*does not exist"):
            asyncio.run(self.node._await_manual_reference_content())
        saved = self.node.get_parameter_value(target.ONLY_REFERENCE_DIGESTS_PARAMETER)
        self.assertEqual(set(saved.values()), {hashlib.sha256(valid.read_bytes()).hexdigest()})
        self.assertEqual(set(self.node._hmb_manual_reference_errors), set(self.node._local_reference_paths(str(missing))))
        self.assertFalse(self.backend.calls)

    def test_rapid_native_reselection_discards_older_file_verification(self):
        node = self.node
        node.set_parameter_value("task", target.TASK_REFERENCE_TO_VIDEO)
        paths = [self.folder / name for name in ("first.png", "second.png")]
        for path in paths:
            path.write_bytes(path.name.encode())
        started, release = threading.Event(), threading.Event()
        original_hash = node._read_manual_reference_hashes
        def hash_files(selected):
            if str(paths[0]) in selected.values():
                started.set()
                self.assertTrue(release.wait(4))
            return original_hash(selected)
        async def rapid():
            node.set_parameter_value("reference_images", [str(paths[0])])
            self.assertTrue(await asyncio.to_thread(started.wait, 4))
            try:
                node.set_parameter_value("reference_images", [str(paths[1])])
                self.assertTrue(node._draft_ui_state()["run_locked"])
            finally:
                release.set()
            await node._await_manual_reference_content()
        with mock.patch.object(node, "_read_manual_reference_hashes", side_effect=hash_files):
            asyncio.run(rapid())
        evidence = node.get_parameter_value(target.ONLY_REFERENCE_DIGESTS_PARAMETER)
        self.assertEqual(set(evidence.values()), {hashlib.sha256(paths[1].read_bytes()).hexdigest()})
        self.assertFalse(self.backend.calls)

    def test_cloud_proof_private_submission_retrieve_download_and_final(self):
        self.backend.enable_final()
        proof_route = '/api/v1/preflight/griptape-cloud'
        probes = []
        ordinary_request = self.backend.bridge._request_json
        def dispatch(method, path, **kwargs):
            if path == proof_route:
                self.assertEqual((method, kwargs['payload']), ('POST', {}))
                probes.append(path)
                return {'_http_status': 200, 'provider_submitted': False, 'files': []}
            return ordinary_request(method, path, **kwargs)
        self.enterContext(mock.patch.object(self.backend.bridge, '_request_json', side_effect=dispatch))
        self.enterContext(mock.patch.dict(os.environ, {'HMB_CLOUD_PREFLIGHT_V1_BROKER_URL': self.origin}))
        for kind in ('references', 'frames', 'text'):
            with self.subTest(kind=kind):
                node = self.create('Cloud proof ' + kind)
                cloud = CloudInputFixture(self.folder)
                node._create_gt_cloud_storage_driver = mock.Mock(return_value=cloud)
                node._reference_video_upload_path = lambda path, model, *, editing=False, output_resolution=None: nullcontext((path, 4_000_000))
                if kind == 'frames':
                    node.set_parameter_value('task', target.TASK_FIRST_LAST_FRAME)
                    node.set_parameter_value('ratio', 'adaptive')
                    node.set_parameter_value('first_frame', str(cloud.images[1]))
                    node.set_parameter_value('last_frame', str(cloud.images[0]))
                elif kind == 'references':
                    node.set_parameter_value('task', target.TASK_REFERENCE_TO_VIDEO)
                    node.set_parameter_value('reference_images', [str(path) for path in (*cloud.images, cloud.images[0])])
                    node.set_parameter_value(target.VIDEO_REFERENCES_PARAMETER, [str(cloud.video)] * 2)
                    node.set_parameter_value('reference_audio', [str(cloud.audio)] * 2)
                before = len(probes)
                asyncio.run(node._aprocess_impl())
                file = self.assert_success(node)
                payload = self.backend.created[-1]
                self.assertFalse(FORBIDDEN_PROJECT_FIELDS & set(payload))
                if kind == 'text':
                    self.assertFalse(cloud.uploads)
                else:
                    cloud.assert_payload(self, payload, frames=kind == 'frames')
                self.assertEqual(len(probes) - before, int(kind != 'text'))
                if kind == 'references':
                    # Force an actual original download by removing just the test output.
                    source_id = self.checkpoint(node)['job_id']
                    cloud_count, probe_count = len(cloud.uploads), len(probes)
                    create_count, downloads = len(self.backend.created), len(self.backend.downloads)
                    file.unlink()
                    self.run_node(node, refresh=True)
                    self.assert_success(node)
                    self.assertEqual(len(self.backend.downloads), downloads + 1)
                    self.assertEqual(len(self.backend.created), create_count)
                    self.run_node(node, final=True)
                    self.assert_success(node)
                    self.run_node(node, final=True)
                    self.assertEqual(len(self.backend.created), create_count + 1)
                    self.assertEqual(self.backend.created[-1]['draft_job_id'], source_id)
                    self.assertEqual((len(cloud.uploads), len(probes)), (cloud_count, probe_count))
        ids = [row['client_request_id'] for row in self.backend.created]
        self.assertEqual(len(set(ids)), len(ids))
    def test_removed_source_field_stays_hidden_after_visibility_refresh(self):
        field=self.node.get_parameter_by_name(controller_module.SOURCE_PARAMETER)
        self.assertTrue(field.hide); self.assertTrue(field.hide_property)
        self.assertFalse(self.node.get_parameter_by_name(controller_module.TITLE_PARAMETER).hide)
        field.update_ui_options({'hide':False,'hide_property':False})
        self.node._update_parameter_visibility()
        self.assertTrue(field.hide); self.assertTrue(field.hide_property)
        self.assertFalse(self.backend.calls)
    def test_legacy_source_is_preserved_on_reopen_but_never_used_for_new_submission(self):
        legacy='old hidden source value which is no longer a render input'
        self.node.set_parameter_value(controller_module.SOURCE_PARAMETER,legacy)
        self.node=self.reopen()
        field=self.node.get_parameter_by_name(controller_module.SOURCE_PARAMETER)
        self.assertTrue(field.hide); self.assertTrue(field.hide_property)
        self.assertEqual(self.node.get_parameter_value(controller_module.SOURCE_PARAMETER),legacy)
        self.node._ensure_broker_connected.assert_not_awaited()
        self.controller().preflight(); self.run_node(); self.assert_success()
        self.assertEqual(len(self.backend.created),1)
        self.assertFalse(self.backend.created[-1].get('video_urls'))
        self.assertFalse(self.backend.posts('/source-reference'))
        saved=self.checkpoint()['job_id']; creates=len(self.backend.created)
        self.node=self.reopen(); self.run_node(refresh=True); self.assert_success()
        self.assertEqual(self.checkpoint()['job_id'],saved); self.assertEqual(len(self.backend.created),creates)
        self.assertFalse(self.backend.posts('/source-reference'))
    def test_native_run_dispatches_private_only_without_agent_or_public_renderer(self):
        asyncio.run(self.node._aprocess_impl()); self.assert_success()
        self.node._prepare_managed_agent_shot.assert_not_awaited()
        self.node._process_generation.assert_not_awaited()
        self.node._capture_imageasset_project_selection.assert_not_called()
    def test_waiting_shot_or_regular_project_never_enters_private_controller(self):
        controller=self.controller()
        for mode, selected in [('waiting',protocol.MY_BOX_LABEL),('shot',protocol.MY_BOX_LABEL),('only','까투리8')]:
            with self.subTest(mode=mode,selected=selected):
                self.node.set_parameter_value('only_project',selected,initial_setup=True)
                with mock.patch.object(self.node,'_hmb_seedance_execution_mode',return_value=mode):
                    self.assertFalse(controller_module.is_selected(self.node))
                    asyncio.run(controller.run())
                    self.assertFalse(self.backend.calls); self.assertFalse(self.backend.created)
        self.node.set_parameter_value('only_project', protocol.MY_BOX_LABEL, initial_setup=True)
        with mock.patch.object(self.node, '_hmb_seedance_routing_mode', return_value='waiting'):
            self.assertEqual(self.node._hmb_seedance_execution_mode(), 'only')
            self.assertFalse(controller_module.is_selected(self.node))
            asyncio.run(controller.run())
            self.assertFalse(self.backend.calls)
            self.assertFalse(self.backend.created)
    def test_regular_project_native_dispatch_still_uses_existing_public_path(self):
        self.node.set_parameter_value('only_project','까투리8',initial_setup=True)
        private=mock.AsyncMock(side_effect=AssertionError('Public project entered My Box'))
        with mock.patch.object(self.controller(),'run',private), \
             mock.patch.object(self.node,'_validate_local_render_preflight'), \
             mock.patch.object(self.node,'_prepare_managed_agent_shot',new_callable=mock.AsyncMock) as prepare, \
             mock.patch.object(self.node,'_assert_agent_result_available'), \
             mock.patch.object(self.node,'_process_generation',new_callable=mock.AsyncMock) as process:
            asyncio.run(self.node._aprocess_impl())
        private.assert_not_awaited(); prepare.assert_awaited_once(); process.assert_awaited_once()
        self.assertFalse(self.backend.calls)
    def test_seedance26_private_reopen_and_refresh_keep_account_model_and_one_submission(self):
        self.node.set_parameter_value('model_id', target.MODEL_NAME_SEEDANCE_2_6)
        self.node.set_parameter_value('output_format', 'mov')
        self.assertEqual(self.controller().preflight()['resolution'], '720p')
        ui = self.controller().draft_ui_state()
        self.assertFalse(ui['visible'] or ui['preview_available'] or ui['final_available'])
        self.backend.create_error = protocol.MyBoxError('Synthetic response loss', submission_outcome_unknown=True)
        self.run_node()
        sent, = self.backend.created
        self.assertEqual(sent['my_box_selection'], SELECTION)
        self.assertFalse(set(sent) & (FORBIDDEN_PROJECT_FIELDS | {'draft', 'draft_job_id', protocol.STOCK_FIELD}))
        self.assertEqual((sent['model'], sent['resolution']), (target.SEEDANCE_2_6_MODEL_ID, '720p'))
        self.assertEqual(len(self.backend.features), 2)
        kind, options = self.backend.features[-1]
        self.assertEqual((kind, options['model_id'], options['resolution']), ('normal', sent['model'], '720p'))
        self.assertIs(options['refresh'], True)
        self.assertIs(options['allow_output_fallback'], False)
        self.assertEqual(self.checkpoint()['client_request_id'], sent['client_request_id'])
        self.node = self.reopen()
        self.backend.create_error = None
        self.run_node(refresh=True)
        path = self.assert_success()
        cp = self.checkpoint()
        self.assertEqual(cp['model_id'], target.SEEDANCE_2_6_MODEL_ID)
        self.assertFalse(cp['draft_preview'] or cp['draft_source_task_id'])
        self.assertEqual(self.backend.posts('/refresh')[-1][1].split('/')[-2], sent['client_request_id'])
        self.backend.jobs[cp['job_id']]['model'] = target.SEEDANCE_2_5_MODEL_ID
        with mock.patch.object(self.controller(), '_reuse_local', new_callable=mock.AsyncMock) as reuse:
            self.run_node(refresh=True)
            reuse.assert_not_awaited()
        self.run_node(final=True)
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.checkpoint()['job_id'], cp['job_id'])
        self.assertEqual(path.read_bytes(), MOV)
        self.media_schedule.assert_not_called()

    def test_seedance26_private_identity_and_profile_change_after_upload_prevent_submission(self):
        prepare = controller_module.MyBoxController._payload
        for change in ('token', 'workspace', 'model', 'features', 'stock'):
            with self.subTest(change=change):
                node = self.create('Private 26 '+change)
                node.set_parameter_value('model_id', target.MODEL_NAME_SEEDANCE_2_6)
                self.backend.capabilities = deepcopy(CAPABILITIES)
                self.backend.capabilities.update(stock_request=STOCK_CAPABILITY, stock_models=[target.SEEDANCE_2_6_MODEL_ID])
                self.backend.workspace = deepcopy(WORKSPACE)
                checks = []
                def verify(**kwargs):
                    checks.append(kwargs['model_id'])
                    if change == 'features' and len(checks) == 2:
                        raise ValueError('2.6 no longer available')
                    return kwargs['output_format']
                async def after_media(controller, *args, **kwargs):
                    payload = await prepare(controller, *args, **kwargs)
                    if change == 'token':
                        self.backend.token += '-other'
                    if change == 'workspace':
                        other = 'mbx_'+'f'*32
                        self.backend.workspace = dict(WORKSPACE, workspace_id=other, selection=dict(SELECTION,workspace_id=other))
                        self.backend.capabilities['stock_request'] = dict(STOCK_CAPABILITY, workspace_id=other)
                    if change == 'model':
                        node.parameter_values['model_id'] = target.MODEL_NAME_SEEDANCE_2_5
                    if change == 'stock':
                        self.backend.capabilities['stock_models'] = [target.SEEDANCE_2_5_MODEL_ID]
                    return payload
                with mock.patch.object(controller_module.MyBoxController, '_payload', after_media), \
                     mock.patch.object(self.backend.bridge, 'require_seedance_features', side_effect=verify):
                    self.run_node(node)
                self.assertEqual(checks, [target.SEEDANCE_2_6_MODEL_ID] * (2 if change == 'features' else 1))
                self.assertFalse(self.backend.created)
                self.assertEqual(self.checkpoint(node)['stage'], 'not_submitted')

    def test_seedance26_private_720p_frame_requires_workspace_and_model_support(self):
        self.node.set_parameter_value('model_id', target.MODEL_NAME_SEEDANCE_2_6)
        self.assertEqual(self.node.get_parameter_value('resolution'), '720p')
        self.assertIs(self.node.get_parameter_value('return_last_frame'), False)
        self.assertFalse(self.node.get_parameter_by_name('return_last_frame').hide)
        self.node.set_parameter_value('return_last_frame', True)
        self.backend.capabilities['stock_models'] = [target.SEEDANCE_2_6_MODEL_ID]
        for capability in (None, dict(STOCK_CAPABILITY, return_last_frame=False)):
            if capability is not None:
                self.backend.capabilities['stock_request'] = capability
            self.run_node()
            self.assertFalse(self.backend.features or self.backend.created)
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        with mock.patch.object(self.backend.bridge, 'require_seedance_features',
                               side_effect=ValueError('2.6 last frame unavailable')):
            self.run_node()
        self.assertFalse(self.backend.created)
        self.run_node()
        self.assert_success()
        sent, = self.backend.created
        body = sent[protocol.STOCK_FIELD]['payload']
        self.assertEqual(body['resolution'], '720p')
        self.assertIs(body['return_last_frame'], True)
        self.assertEqual(self.checkpoint()['saved_frame']['workspace_id'], WID)
        self.assertTrue(Path(self.node.parameter_output_values['last_frame_url'].value).is_file())

    def test_seedance26_private_flat_audio_only_and_auto_duration(self):
        self.backend.capabilities.update(stock_request=STOCK_CAPABILITY, stock_models=[target.SEEDANCE_2_5_MODEL_ID])
        self.node.set_parameter_value('model_id', target.MODEL_NAME_SEEDANCE_2_6)
        self.node.set_parameter_value('resolution', '1080p')
        self.node.set_parameter_value('task', target.TASK_REFERENCE_TO_VIDEO)
        self.node.set_parameter_value('duration', -1)
        cloud = CloudInputFixture(self.folder)
        self.node._create_gt_cloud_storage_driver = mock.Mock(return_value=cloud)
        self.node.set_parameter_value('reference_audio', [str(cloud.audio)])
        self.assertEqual(self.controller().preflight()['duration'], -1)
        self.run_node()
        self.assert_success()
        sent, = self.backend.created
        self.assertFalse(set(sent) & (FORBIDDEN_PROJECT_FIELDS | {
            'draft', 'draft_job_id', 'image_urls', 'video_urls', protocol.STOCK_FIELD}))
        self.assertEqual((sent['model'], sent['resolution']), (target.SEEDANCE_2_6_MODEL_ID, '1080p'))
        self.assertEqual(sent['duration_seconds'], -1)
        self.assertEqual(sent['my_box_selection'], SELECTION)
        (wav, url), = cloud.uploads
        self.assertEqual(wav, cloud.audio.read_bytes())
        self.assertEqual(sent['audio_urls'], [url])

    def test_seedance26_private_stock_uses_only_its_own_profile_and_never_reuses_a_25_draft(self):
        self.backend.enable_final()
        self.run_node()
        original = self.assert_success()
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        self.node.set_parameter_value('model_id', target.MODEL_NAME_SEEDANCE_2_6)
        pending = self.node._hmb_model_reset_request
        self.assertEqual(pending['from_model'], target.MODEL_NAME_SEEDANCE_2_5)
        self.node.set_parameter_value(target.SEEDANCE_SHOT_WIDGET_PARAMETER, {
            'schema': target.MODEL_RESET_ACTION_SCHEMA, 'token': pending['token'], 'confirm': True})
        self.assertEqual(self.node.get_parameter_value('model_id'), target.MODEL_NAME_SEEDANCE_2_6)
        self.assertFalse(self.checkpoint())
        self.node.set_parameter_value('task', target.TASK_TEXT_ONLY)
        self.node.set_parameter_value('resolution', '4k')
        self.node.set_parameter_value('return_last_frame', True)
        self.run_node(final=True)
        self.assertEqual(len(self.backend.created), 1)
        self.backend.capabilities['stock_models'] = [target.SEEDANCE_2_5_MODEL_ID]
        self.run_node()
        self.assertEqual(len(self.backend.created), 1)
        self.backend.capabilities['stock_models'] = [target.SEEDANCE_2_5_MODEL_ID, target.SEEDANCE_2_6_MODEL_ID]
        with mock.patch.object(self.backend.bridge, 'require_seedance_features',
                               side_effect=ValueError('Missing selected model profile')):
            self.run_node()
        self.assertEqual(len(self.backend.created), 1)
        with mock.patch.object(self.node, '_record_local_gallery_video') as record:
            self.run_node()
        self.assertEqual(record.call_args.args[0], target.MODEL_NAME_SEEDANCE_2_6)
        self.assertIs(record.call_args.kwargs['private'], True)
        self.assert_success()
        self.assertEqual(len(self.backend.created), 2)
        sent = self.backend.created[-1]
        body = sent[protocol.STOCK_FIELD]['payload']
        self.assertEqual(sent['my_box_selection'], SELECTION)
        self.assertFalse(set(sent) & (FORBIDDEN_PROJECT_FIELDS | {'draft', 'draft_job_id'}))
        self.assertEqual(sent['model'], target.SEEDANCE_2_6_MODEL_ID)
        self.assertEqual((body['model'], body['resolution']), ('dreamina-seedance-2-6-261215', '4k'))
        self.assertNotIn('draft', body)
        self.assertTrue(body['return_last_frame'])
        self.assertTrue(self.checkpoint()['saved_frame'])
        self.assertEqual(original.read_bytes(), MOV)
        self.media_schedule.assert_not_called()

    def test_explicit_workspace_creation_and_private_frozen_request(self):
        self.backend.workspace=None; self.backend.capabilities['workspace']=None
        before=self.authored(); self.run_node(); self.assert_success()
        self.assertEqual(self.authored(),before); self.assertEqual(len(self.backend.created),1)
        creates=self.backend.posts('/workspace'); self.assertEqual(len(creates),1)
        self.assertEqual(creates[0][2]['payload'],{'explicit_selection':True})
        methods=[m for m,p,k in self.backend.calls if p.endswith('/workspace')]
        self.assertEqual(methods,['GET','POST'])
        payload=self.backend.created[0]; self.assertEqual(payload['hmb_generation_mode'],'only')
        self.assertEqual(payload['my_box_selection'],SELECTION)
        self.assertFalse(FORBIDDEN_PROJECT_FIELDS & set(payload)); self.assertNotIn('title',payload)
        self.assertEqual(payload['prompt'],before['prompt']); self.assertIs(payload['generate_audio'],False)
        self.node._prepare_managed_agent_shot.assert_not_awaited(); self.node._process_generation.assert_not_awaited()
        self.node._capture_imageasset_project_selection.assert_not_called()
    def test_existing_workspace_is_read_only_get(self):
        self.run_node(); self.assert_success()
        self.assertFalse(self.backend.posts('/workspace'))
        self.assertTrue(any(m=='GET' and p.endswith('/workspace') for m,p,k in self.backend.calls))
    def test_unsupported_capability_cannot_create_or_make_workspace(self):
        self.backend.capability_error=protocol.MyBoxError('fixture unsupported',code='MY_BOX_UNSUPPORTED',status_code=404)
        self.run_node(); self.assertFalse(self.backend.created); self.assertFalse(self.backend.posts('/workspace'))
        self.assertFalse(self.node._execution_succeeded)
    def test_unapproved_or_disconnected_account_cannot_create(self):
        self.node._ensure_broker_connected.side_effect=PermissionError('offline auth fixture denied')
        self.run_node(); self.assertFalse(self.backend.calls); self.assertFalse(self.backend.created)
        self.assertFalse(self.node._execution_succeeded)
    def test_budget_not_supported_reason_cannot_be_bypassed(self):
        self.backend.capabilities.update(generation_enabled=False,reason_code='my_box_budget_limits_unsupported')
        self.run_node(); self.assertFalse(self.backend.created); self.assertFalse(self.node._execution_succeeded)
    def test_edited_480_runs_keep_each_authored_setting_and_old_files(self):
        paths=[]
        for i in range(4):
            self.node.set_parameter_value('prompt', f'Private Draft version {i}')
            before=self.authored()
            self.run_node(); paths.append(self.assert_success()); self.assertEqual(self.authored(),before)
            self.run_node(); paths.append(self.assert_success())
            self.assertEqual(len(self.backend.created), (i + 1) * 2)
        self.assertEqual(len({p.resolve() for p in paths}),8)
        self.assertEqual(len({p['client_request_id'] for p in self.backend.created}),8)
        self.assertTrue(all(p.read_bytes()==MOV for p in paths))
        self.assertTrue(all(row['resolution']=='480p' and row['draft'] is True for row in self.backend.created))
    def test_native_output_component_preserves_named_folder_and_basename_mov_mp4(self):
        for output_format in ('mov', 'mp4'):
            with self.subTest(output_format=output_format):
                node=self.create('Named local output '+output_format)
                # Restore the actual installed SDK component instead of the
                # generic build_file fixture used by the other lifecycle tests.
                del node._output_file.build_file
                base=self.folder/'사용자 이름'/'기존 영상 위치'/('원본 작업.'+output_format)
                node.set_parameter_value('output_file',str(base))
                node.set_parameter_value('output_format',output_format)
                resolved=Path(node._build_generation_output_destination(draft=True).resolve())
                self.assertEqual(resolved,base)
                with mock.patch.object(node._output_file,'build_file',wraps=node._output_file.build_file) as build:
                    self.run_node(node)
                saved=self.assert_success(node)
                self.assertEqual(saved.parent,base.parent)
                cp=self.checkpoint(node)
                self.assertEqual(cp['output_format'], output_format)
                self.assertEqual(saved.name,base.stem+'-mybox-'+cp['client_request_id']+'.mov')
                build.assert_called_once_with(_index=1)
                self.assertEqual(node.get_parameter_value('output_file'),str(base))
    def test_native_output_component_reuses_situation_and_node_name(self):
        from griptape_nodes.files.project_file import ProjectFileDestination
        node=self.node; del node._output_file.build_file
        node.set_parameter_value('output_file','사용자 기본 이름.mov')
        base=self.folder/'기존 이름별 저장'/node.name/'사용자 기본 이름.mov'
        # Only project-template resolution is a fixture; the SDK component's
        # filename, situation, node_name and _index propagation are real.
        with mock.patch.object(ProjectFileDestination,'from_situation_in_workflow',
                return_value=target._SeedanceDraftOutputDestination(str(base))) as situation:
            self.run_node(node)
        saved=self.assert_success()
        self.assertEqual(saved.parent,base.parent)
        situation.assert_called_once()
        args, kwargs = situation.call_args
        self.assertEqual(args[-2:], ('사용자 기본 이름.mov', node._output_file._situation_name))
        self.assertEqual(kwargs['node_name'], node.name)
        self.assertEqual(kwargs['_index'], 1)
        self.assertEqual(node._output_file._situation_name,'save_node_output')
    def test_native_upstream_output_path_wins_without_overwriting_existing_file(self):
        node=self.node; del node._output_file.build_file
        base=self.folder/'연결된 출력 설정'/'기존 이름.mov'
        base.parent.mkdir(parents=True); base.write_bytes(b'existing-user-video')
        upstream=target._SeedanceDraftOutputDestination(str(base))
        # The connected provider boundary is synthetic, while the SDK's
        # upstream precedence and actual atomic no-overwrite storage are real.
        with mock.patch.object(node._output_file,'_get_upstream_destination',return_value=upstream) as provider:
            self.assertIs(node._build_generation_output_destination(draft=True),upstream)
            self.run_node()
        saved=self.assert_success()
        self.assertTrue(provider.called)
        self.assertEqual(saved.parent,base.parent)
        self.assertTrue(saved.stem.startswith(base.stem+'-mybox-'))
        self.assertEqual(base.read_bytes(),b'existing-user-video')
    def test_named_folder_draft_final_rerender_and_reopen_keep_frozen_paths(self):
        node=self.node; del node._output_file.build_file
        base=self.folder/'사용자 기존 위치'/'작업 이름.mov'
        node.set_parameter_value('output_file',str(base)); self.backend.enable_final()
        self.run_node(); draft=self.assert_success()
        self.run_node(final=True); final=self.assert_success()
        node.set_parameter_value('prompt', 'Edited prompt for the same named output folder')
        self.run_node(); rerender=self.assert_success()
        self.assertEqual(len({draft,final,rerender}),3)
        self.assertTrue(all(path.parent==base.parent and path.stem.startswith(base.stem+'-mybox-') for path in (draft,final,rerender)))
        self.assertTrue(all(path.read_bytes()==MOV for path in (draft,final,rerender)))
        saved_checkpoint=deepcopy(self.checkpoint()); count=len(self.backend.created)
        node.set_parameter_value('output_file',str(self.folder/'다음 작업 위치'/'다음 작업.mov'))
        reopened=self.reopen()
        self.run_node(reopened,refresh=True)
        self.assertEqual(self.assert_success(reopened),rerender)
        self.assertEqual(self.checkpoint(reopened)['output_file'],saved_checkpoint['output_file'])
        self.assertEqual(self.checkpoint(reopened)['job_id'],saved_checkpoint['job_id'])
        self.assertEqual(len(self.backend.created),count)
        self.assertFalse((self.folder/'다음 작업 위치').exists())
    def test_unknown_create_uses_same_request_refresh_without_repost(self):
        self.backend.create_error=protocol.MyBoxError('offline lost create response',submission_outcome_unknown=True)
        self.run_node(); checkpoint=self.checkpoint(); self.assertEqual(len(self.backend.created),1)
        request=self.backend.created[0]['client_request_id']
        self.assertIn(request,json.dumps(checkpoint)); self.assertFalse(self.node._execution_succeeded)
        reopened = self.reopen()
        reopened.set_parameter_value("prompt", "Edited while the private submission was uncertain")
        self.backend.create_error=None; self.run_node(reopened); self.assert_success(reopened)
        self.assertEqual(len(self.backend.created),1)
        self.assertTrue(any(p=='/api/v1/jobs/'+request+'/refresh' for m,p,k in self.backend.calls))
    def test_refresh_retrieves_original_failure_then_explicit_run_starts_new_work(self):
        self.backend.status = "failed"
        self.run_node()
        first = self.checkpoint()
        self.assertEqual(first["stage"], "failed")
        legacy = dict(first)
        legacy.pop("render_input_sha256", None)
        asyncio.run(self.controller()._persist(legacy))
        reopened = self.reopen()
        self.run_node(reopened, refresh=True)
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.checkpoint(reopened)["job_id"], first["job_id"])
        self.run_node(reopened)
        self.assertEqual(len(self.backend.created), 2)
        self.assertNotEqual(first["client_request_id"], self.checkpoint(reopened)["client_request_id"])
    def test_unknown_request_lookup_failures_never_authorize_a_new_create_or_key(self):
        for failure in ('404','503','timeout'):
            with self.subTest(failure=failure):
                node=self.create('Unknown lookup '+failure); count=len(self.backend.created)
                self.backend.create_error=protocol.MyBoxError('offline response lost',submission_outcome_unknown=True)
                self.run_node(node); self.assertEqual(len(self.backend.created),count+1)
                request=self.backend.created[-1]['client_request_id']; self.backend.create_error=None
                if failure=='timeout':error=TimeoutError('offline lookup timeout')
                else:
                    error=RuntimeError('offline lookup rejected'); error.status_code=int(failure)
                self.backend.refresh_error=error
                for _ in range(2):
                    self.run_node(node)
                    self.assertEqual(len(self.backend.created),count+1)
                    checkpoint=self.checkpoint(node)
                    self.assertEqual(checkpoint['client_request_id'],request)
                    self.assertNotEqual(checkpoint['stage'],'not_submitted')
                    self.assertTrue(any(p=='/api/v1/jobs/'+request+'/refresh' for m,p,k in self.backend.calls))
                self.backend.refresh_error=None; self.run_node(node); self.assert_success(node)
                self.assertEqual(len(self.backend.created),count+1)
                self.assertEqual(self.checkpoint(node)['client_request_id'],request)
    def test_required_durable_journal_failure_blocks_billable_submission(self):
        with mock.patch.object(controller_module,'_write_journal',side_effect=OSError('offline unavailable journal')):
            self.run_node()
        self.assertFalse(self.backend.created); self.assertFalse(self.node._execution_succeeded)
        self.assertNotIn('VIDEO_OUT',self.node.parameter_output_values)

    def enable_queue(self):
        import _hmb_queue_admission as queue
        raw=json.loads((ROOT/'resources/tests/HMB_Maintenance_Queue_Fixture.json').read_text('utf-8'))
        raw['only_syntax']=deepcopy(self.backend.capabilities)
        raw['only_syntax'].update(enabled=False,generation_enabled=False,reason_code='maintenance_queue_only')
        raw['workspace_intent']=None
        admission=queue.parse(raw)
        self.backend.bridge.queue_admission=lambda **kwargs:admission
        def bound(candidate,operation):
            self.assertIs(candidate,admission); candidate.require(operation); return candidate.headers
        self.backend.bridge._queue_admission_headers=bound
        return admission

    def test_seedance26_maintenance_never_converts_or_submits_private_requests(self):
        import _hmb_queue_admission as queue
        self.node.set_parameter_value('model_id', target.MODEL_NAME_SEEDANCE_2_6)
        self.backend.capabilities.update(stock_request=STOCK_CAPABILITY, stock_models=[target.SEEDANCE_2_6_MODEL_ID])
        admission = self.enable_queue()
        before = self.authored()
        with mock.patch.object(self.controller(), '_payload', new_callable=mock.AsyncMock) as prepare:
            self.run_node()
            prepare.assert_not_awaited()
        self.assertIn('점검 종료 후', self.node.parameter_output_values['result_details'])
        self.assertFalse(self.backend.created or self.backend.features or self.checkpoint())
        self.assertFalse(self.backend.posts('/workspace'))
        self.assertEqual(self.authored(), before)
        with self.assertRaisesRegex(queue.QueueAdmissionError, '점검 종료 후'):
            protocol.prepare_invocation({'provider':'volcengine_ark', 'model':target.SEEDANCE_2_6_MODEL_ID,
                'resolution':'720p', 'hmb_generation_task':target.TASK_TEXT_ONLY, 'prompt':'fixture'},
                selection=SELECTION, title='fixture', client_request_id='private-26-fixture', queue_admission=admission)

    def test_seedance26_maintenance_after_media_rejects_stock_without_flat_retry(self):
        self.node.set_parameter_value('model_id', target.MODEL_NAME_SEEDANCE_2_6)
        self.backend.capabilities.update(stock_request=STOCK_CAPABILITY, stock_models=[target.SEEDANCE_2_6_MODEL_ID])
        prepare = self.controller()._payload
        async def during_media(*args, **kwargs):
            self.assertTrue(kwargs['stock'])
            result = await prepare(*args, **kwargs)
            self.enable_queue()
            return result
        with mock.patch.object(self.controller(), '_payload', side_effect=during_media) as media:
            self.run_node()
            media.assert_awaited_once()
        self.assertIn('점검 종료 후', self.node.parameter_output_values['result_details'])
        self.assertFalse(self.backend.created)
        self.assertEqual(self.checkpoint()['stage'], 'not_submitted')
        self.assertEqual(self.checkpoint()['model_id'], target.SEEDANCE_2_6_MODEL_ID)

    def test_seedance26_maintenance_recovers_only_previously_accepted_key(self):
        self.node.set_parameter_value('model_id', target.MODEL_NAME_SEEDANCE_2_6)
        self.backend.create_error = protocol.MyBoxError('Synthetic response loss', submission_outcome_unknown=True)
        self.run_node()
        key = self.backend.created[0]['client_request_id']
        self.assertEqual(self.checkpoint()['status'], 'submission_unknown')
        self.node = self.reopen()
        self.backend.create_error = None
        self.enable_queue()
        prior_calls = len(self.backend.calls)
        with mock.patch.object(self.backend.bridge, 'queue_admission', side_effect=forbidden), \
                mock.patch.object(self.backend.bridge, 'require_seedance_features', side_effect=forbidden):
            self.run_node()
        self.assert_success()
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.checkpoint()['client_request_id'], key)
        self.assertEqual([(method, path) for method, path, _ in self.backend.calls[prior_calls:]],
                         [('POST', '/api/v1/jobs/' + key + '/refresh')])

    def test_queue_only_pending_reopen_keeps_headers_and_same_task_without_create(self):
        admission=self.enable_queue()
        self.backend.create_error=protocol.MyBoxError('Synthetic accepted response loss',submission_outcome_unknown=True)
        self.run_node(); cp=self.checkpoint()
        self.assertEqual(len(self.backend.created),1)
        self.assertEqual(cp['queue_only_headers'],admission.headers)
        self.node=self.reopen(); self.assertEqual(self.checkpoint()['queue_only_headers'],admission.headers)
        self.backend.create_error=None
        self.run_node(refresh=True); self.assert_success()
        self.assertEqual(len(self.backend.created),1)
        self.assertEqual(self.checkpoint()['queue_only_headers'],admission.headers)
        self.assertFalse(self.backend.posts('/workspace'))

    def test_queue_private_editing_uses_explicit_video_not_legacy_source_field(self):
        self.run_node(); source=self.checkpoint()['job_id']
        previous_calls=len(self.backend.calls)
        admission=self.enable_queue()
        self.node.set_parameter_value('task',target.TASK_VIDEO_EDITING)
        self.node.set_parameter_value(controller_module.SOURCE_PARAMETER,source)
        reference='https://93.184.216.34/synthetic-fixture-only/explicit-source.mp4'
        cloud = self.use_external_video_fixture(reference)
        self.node.set_parameter_value(target.VIDEO_REFERENCES_PARAMETER,[VideoUrlArtifact(value=reference)])
        self.node.set_parameter_value('draft_action',target.DRAFT_ACTION_OFF)
        self.run_node(); self.assert_success()
        self.assertEqual(len(self.backend.created),2,self.node.parameter_output_values.get('result_details'))
        self.assert_uploaded_video(cloud, self.backend.created[-1], 0)
        self.assertEqual(self.backend.created[-1].get('omni_reference_task_type'),'edit')
        self.assertEqual(self.backend.created[-1]['duration_seconds'],-1)
        self.assertEqual(self.backend.created[-1]['aspect_ratio'],'adaptive')
        self.assertFalse(self.backend.posts('/source-reference'))
        self.assertFalse(any(m=='GET' and p==protocol.API+'/items/'+source
            for m,p,k in self.backend.calls[previous_calls:]))
        self.assertEqual(self.checkpoint()['queue_only_headers'],admission.headers)

    def test_queue_private_final_preserves_authored480_and_fresh_source(self):
        self.backend.enable_final(); self.run_node(); source=self.checkpoint()['job_id']
        admission=self.enable_queue(); original=self.authored()
        self.run_node(final=True); self.assert_success()
        self.assertEqual(len(self.backend.created),2,self.node.parameter_output_values.get('result_details'))
        self.assertEqual(self.backend.created[-1]['draft_job_id'],source)
        self.assertEqual(self.backend.created[-1]['resolution'],'1080p')
        self.assertEqual(self.authored(),original)
        self.assertEqual(self.checkpoint()['queue_only_headers'],admission.headers)

    def test_local_queue_rejection_is_not_unknown_and_never_submits(self):
        import _hmb_queue_admission as queue
        self.enable_queue()
        with mock.patch.object(protocol.MyBoxBroker,'create',side_effect=queue.QueueAdmissionError('Synthetic stale local admission')):
            self.run_node()
        self.assertFalse(self.backend.created)
        self.assertEqual(self.checkpoint()['stage'],'not_submitted')
        self.assertEqual(self.checkpoint()['status'],'not_submitted')

    def test_private_payload_keeps_native_subtask_for_all_seedance_tasks(self):
        before=self.authored()
        reference = 'https://93.184.216.34/synthetic-fixture-only/source.mp4'
        cloud = self.use_external_video_fixture(reference)
        model = target.SEEDANCE_2_5_MODEL_ID
        for task in target.MODEL_TASK_CHOICES[model]:
            with self.subTest(task=task):
                params=self.node._get_parameters()
                params.update(model_id=model,task=task,output_format='mov',
                    _private_source_id='',video_reference_slots=[],video_references=[reference]
                        if task in (target.TASK_REFERENCE_TO_VIDEO,target.TASK_VIDEO_EDITING,target.TASK_VIDEO_EXTENSION) else [],
                    reference_images=[],reference_audio=[],first_frame=None,last_frame=None)
                frozen=deepcopy(params)
                previous_count = len(cloud.uploads)
                controller=self.controller()
                payload=asyncio.run(controller._payload(params,protocol.MyBoxBroker(self.backend.bridge),SELECTION,
                    'synthetic-task-map',epoch=controller._epoch,origin=BASE))
                self.assertEqual(payload.get('omni_reference_task_type'),target.TASK_OMNI_REFERENCE_TYPES.get(task))
                self.assertEqual(payload['hmb_generation_task'],task)
                self.assertEqual(params,frozen)
                if params['video_references']:
                    self.assert_uploaded_video(cloud, payload, previous_count)
                else:
                    self.assertEqual(len(cloud.uploads), previous_count)
        self.assertEqual(self.authored(),before)
    def test_save_failure_recovers_accepted_task_without_another_create(self):
        with mock.patch.object(self.node,'_atomic_publish_completed_video',new_callable=mock.AsyncMock,
                side_effect=OSError('offline output folder unavailable')):
            self.run_node()
        self.assertEqual(len(self.backend.created),1); cp=self.checkpoint()
        self.assertTrue(cp.get('job_id')); self.assertFalse(self.node._execution_succeeded)
        self.media_schedule.assert_not_called()
        self.run_node(); self.assert_success(); self.assertEqual(len(self.backend.created),1)
        self.assertEqual(self.checkpoint()['job_id'],cp['job_id'])
    def test_original_mov_bytes_publish_atomically_and_preview_keeps_original(self):
        self.run_node(); path=self.assert_success()
        self.assertEqual(path.suffix,'.mov'); self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),hashlib.sha256(MOV).hexdigest())
        self.assertTrue(self.decode_checks); self.assertEqual(len(self.backend.downloads),1)
        preview=self.node.parameter_output_values['video_url']
        self.assertIsInstance(preview,VideoUrlArtifact)
        self.assertNotIn('/api/v1/only/my-box/',str(preview.value))
    def test_local_completion_and_same_task_restore_clear_download_preview(self):
        self.backend.block_stage='download'
        async def exercise():
            running=asyncio.create_task(self.controller().run())
            try:
                self.assertTrue(await asyncio.to_thread(self.backend.started.wait,3))
                self.media_schedule.assert_not_called()
                self.assertEqual(self.node._hmb_generation_preview_state['phase'],'downloading')
                self.assertNotEqual(self.checkpoint()['stage'],'local_succeeded')
            finally:self.backend.release.set()
            await running
        asyncio.run(exercise()); path=self.assert_success()
        self.media_schedule.assert_not_called()
        self.assertEqual(self.node._hmb_generation_preview_state['phase'],'succeeded')
        self.assertEqual(self.node._hmb_generation_preview_state['media_revision'],self.node._hmb_generation_media_revision)
        task=self.checkpoint()['job_id']; before=self.authored()
        self.run_node(refresh=True)
        self.media_schedule.assert_not_called()
        self.assertEqual(self.assert_success(),path)
        self.assertEqual(self.node._hmb_generation_preview_state['phase'],'succeeded')
        reopened=self.reopen()
        self.run_node(reopened,refresh=True)
        self.assertEqual(self.assert_success(reopened),path)
        self.assertEqual(reopened._hmb_generation_preview_state['phase'],'succeeded')
        self.assertEqual(self.checkpoint(reopened)['job_id'],task)
        self.assertEqual(self.authored(reopened),before)
        self.assertEqual(len(self.backend.created),1)
        self.assertEqual(len(self.backend.downloads),1)

    def test_remote_success_is_not_local_preview_success(self):
        controller=self.controller()
        controller._status('succeeded','job-mybox-'+'a'*32)
        self.assertEqual(self.node._hmb_generation_preview_state['phase'],'downloading')
        controller._status('verifying','job-mybox-'+'a'*32)
        self.assertEqual(self.node._hmb_generation_preview_state['phase'],'verifying')
    def test_private_video_is_never_observable_with_stale_production_provenance(self):
        parameter=target.GENERATED_VIDEO_SOURCE_PARAMETER
        old=dict(schema='legacy-production-fixture',project_id='superwings12',shot_name='Old production Shot')
        self.node._hmb_generated_video_source=deepcopy(old)
        self.node.parameter_values[parameter]=deepcopy(old)
        self.node.parameter_output_values[parameter]=deepcopy(old)
        node=self.node; observations=[]
        class ObservedOutputs(dict):
            def __setitem__(self,key,value):
                if key=='VIDEO_OUT':
                    observations.append(dict(
                        internal=deepcopy(node._hmb_generated_video_source),
                        native_value=deepcopy(node.parameter_values.get(parameter)),
                        native_output=deepcopy(self.get(parameter))))
                return super().__setitem__(key,value)
        node.parameter_output_values=ObservedOutputs(node.parameter_output_values)
        self.run_node(); self.assert_success()
        self.assertTrue(observations,'The actual native VIDEO_OUT publication was not observed')
        self.assertTrue(all(row==dict(internal={},native_value={},native_output={}) for row in observations),observations)
    def test_private_output_cannot_be_reclassified_by_old_public_recovery_even_after_mode_switch(self):
        old_file=self.folder/'old-production.mov'; old_file.write_bytes(MOV)
        origin=dict(channel_uuid='11111111-1111-4111-8111-111111111111',
            shot_uuid='22222222-2222-4222-8222-222222222222',number=1,name='Preserved old production Shot',
            source_node_instance_id='33333333-3333-4333-8333-333333333333')
        old=target._seedance_recovery_value(dict(stage='local_succeeded',status='succeeded',terminal=True,
            task_id='job-'+'a'*32,task_identity='broker_task',generation_origin=origin,
            output_file=str(old_file),model_id=target.SEEDANCE_2_5_MODEL_ID,output_format='mov'))
        self.assertEqual(old['generation_origin'],origin)
        self.node.parameter_values[target.SEEDANCE_RECOVERY_PARAMETER]=deepcopy(old)
        self.run_node(); private=self.assert_success()
        self.assertEqual(self.node._hmb_generated_video_source_snapshot(),{})
        with mock.patch.object(self.node,'_hmb_seedance_execution_mode',return_value='shot'):
            self.assertEqual(self.node._hmb_generated_video_source_snapshot(),{})
            self.assertEqual(self.node._restore_completed_video_source_for_lut(),{})
            public=self.folder/'new-production.mov'; public.write_bytes(MOV)
            public_id='job-'+'b'*32
            public_artifact=VideoUrlArtifact(value=str(public),name=public.name)
            self.node.parameter_output_values['VIDEO_OUT']=public_artifact
            self.node.parameter_output_values['video_url']=self.node._native_local_video_preview_artifact(public_artifact)
            self.node.parameter_output_values['generation_id']=public_id
            self.assertTrue(self.node._record_completed_video_source(origin,public_id,target.File(str(public))))
            source=self.node._hmb_generated_video_source_snapshot()
            self.assertEqual(source['task_id'],public_id); self.assertEqual(Path(source['path']),public)
        self.assertEqual(private.read_bytes(),MOV); self.assertEqual(old_file.read_bytes(),MOV)
    def test_alias_only_private_hydration_never_restores_old_public_lut_authority(self):
        origin=dict(channel_uuid='11111111-1111-4111-8111-111111111111',
            shot_uuid='22222222-2222-4222-8222-222222222222',number=1,name='Old production',
            source_node_instance_id='33333333-3333-4333-8333-333333333333')
        self.node.parameter_values[target.SEEDANCE_RECOVERY_PARAMETER]=target._seedance_recovery_value(
            dict(stage='local_succeeded',status='succeeded',task_id='job-'+'a'*32,
                 task_identity='broker_task',generation_origin=origin))
        self.run_node(); private=self.assert_success()
        original=VideoUrlArtifact(value=str(private),name=private.name)
        native_alias=self.node._native_local_video_preview_artifact(original)
        self.node.parameter_output_values.pop('VIDEO_OUT',None)
        self.node.parameter_output_values['generation_id']=''
        for alias in (original,native_alias):
            with self.subTest(alias=str(alias.value)),mock.patch.object(self.node,'_hmb_seedance_execution_mode',return_value='shot'):
                self.node.parameter_output_values['video_url']=alias
                self.assertEqual(self.node._hmb_generated_video_source_snapshot(),{})
                self.assertEqual(self.node._restore_completed_video_source_for_lut(),{})
                self.assertEqual(self.node.parameter_values.get(target.GENERATED_VIDEO_SOURCE_PARAMETER),{})
    def test_native_output_hook_failure_cannot_reverse_committed_local_success(self):
        with mock.patch.object(self.controller(),'_publish_local',side_effect=RuntimeError('offline native UI unavailable')):
            self.run_node()
        cp=self.checkpoint(); self.assertEqual(cp['stage'],'local_succeeded')
        path=Path(cp['output_file']); self.assertEqual(path.read_bytes(),MOV)
        self.assertEqual(cp['saved_file_sha256'],hashlib.sha256(MOV).hexdigest())
        self.assertTrue(self.node._execution_succeeded,self.node.parameter_output_values.get('result_details'))
        self.run_node(refresh=True); self.assertEqual(self.assert_success(),path)
        self.assertEqual(len(self.backend.created),1); self.assertEqual(len(self.backend.downloads),1)
    def test_optional_success_status_hook_failure_cannot_relabel_saved_video_failed(self):
        setter=self.node._set_status_results
        def fail_after_commit(**kwargs):
            if self.checkpoint().get('stage')=='local_succeeded':
                raise RuntimeError('offline status UI unavailable')
            return setter(**kwargs)
        with mock.patch.object(self.node,'_set_status_results',side_effect=fail_after_commit):
            self.run_node()
        cp=self.checkpoint(); self.assertEqual(cp['stage'],'local_succeeded')
        self.assertTrue(self.node._execution_succeeded,self.node.parameter_output_values.get('result_details'))
        self.assertIs(self.node.parameter_output_values.get('was_successful'),True)
        self.assertEqual(self.node.parameter_output_values.get('generation_status'),'succeeded')
        self.run_node(refresh=True); self.assert_success()
        self.assertEqual(len(self.backend.created),1); self.assertEqual(len(self.backend.downloads),1)
    def test_tracked_status_transport_exception_cannot_leave_committed_video_unsuccessful(self):
        node=self.node; armed=[]
        class FlakyOutputs(dict):
            def __setitem__(self,key,value):
                result=super().__setitem__(key,value)
                if key=='generation_id' and node.get_parameter_value(controller_module.CHECKPOINT_PARAMETER).get('stage')=='local_succeeded':
                    armed.append(key)
                    raise ConnectionResetError('offline status event transport reset after commit')
                return result
        node.parameter_output_values=FlakyOutputs(node.parameter_output_values)
        self.run_node(); cp=self.checkpoint()
        self.assertTrue(armed,'The post-commit tracked-output event failure was not exercised')
        self.assertEqual(cp['stage'],'local_succeeded'); self.assertEqual(Path(cp['output_file']).read_bytes(),MOV)
        self.assertTrue(node._execution_succeeded,node.parameter_output_values.get('result_details'))
        self.assertIs(node.parameter_output_values.get('was_successful'),True)
        self.assertEqual(len(self.backend.created),1)
    def test_native_save_reopen_keeps_checkpoint_original_output_and_same_task(self):
        self.run_node(); path=self.assert_success(); checkpoint=self.checkpoint(); before=self.authored()
        reopened=self.reopen(); self.assertEqual(self.authored(reopened),before)
        self.assertEqual(self.checkpoint(reopened),checkpoint)
        restored=reopened.parameter_output_values.get('VIDEO_OUT')
        self.assertIsInstance(restored,VideoUrlArtifact,'Native output did not survive command hydration')
        self.assertEqual(Path(restored.value),path)
        self.assertTrue(reopened.parameter_output_values.get('video_url'))
        self.assertEqual(path.read_bytes(),MOV)
        self.run_node(reopened,refresh=True); self.assertEqual(self.assert_success(reopened),path)
        self.assertEqual(len(self.backend.created),1); self.assertEqual(len(self.backend.downloads),1)
    def test_inputs_frozen_before_first_capability_wait(self):
        self.backend.block_stage='capabilities'; before=self.authored()
        async def exercise():
            task=asyncio.create_task(self.controller().run())
            try:
                self.assertTrue(await asyncio.to_thread(self.backend.started.wait,3))
                self.node.set_parameter_value('prompt','Next Run prompt')
                self.node.set_parameter_value('resolution','720p')
            finally:self.backend.release.set()
            await task
        asyncio.run(exercise()); self.assert_success()
        self.assertEqual(self.backend.created[0]['prompt'],before['prompt'])
        self.assertEqual(self.backend.created[0]['resolution'],before['resolution'])
        self.assertEqual(self.node.get_parameter_value('prompt'),'Next Run prompt')
    def blocked_stale(self, action, stage='create'):
        self.backend.block_stage=stage
        async def exercise():
            task=asyncio.create_task(self.controller().run())
            try:
                self.assertTrue(await asyncio.to_thread(self.backend.started.wait,3))
                action(task)
            finally:self.backend.release.set()
            try:await task
            except asyncio.CancelledError:pass
        asyncio.run(exercise())
        self.assertNotIn('VIDEO_OUT',self.node.parameter_output_values)
        self.assertFalse(self.node._execution_succeeded)
    def test_cancellation_during_create_preserves_identity_without_stale_publication(self):
        self.blocked_stale(lambda task:task.cancel())
        self.assertEqual(len(self.backend.created),1)
    def test_deleted_node_cannot_publish_accepted_result(self):
        self.blocked_stale(lambda task:self.send(DeleteNodeRequest(node_name=self.node.name)))
        self.assertEqual(len(self.backend.created),1)
    def test_broker_switch_during_create_cannot_publish_to_new_broker_context(self):
        self.blocked_stale(lambda task:setattr(self,'origin','https://other-broker.invalid'))
        self.assertEqual(len(self.backend.created),1)
    def test_mode_or_project_switch_before_create_stops_private_submission(self):
        self.blocked_stale(lambda task:self.node.set_parameter_value('only_project','까투리8'),stage='capabilities')
        self.assertFalse(self.backend.created)
    def cleanup_spies(self):
        return mock.patch.object(self.node,'_cleanup_temporary_video_uploads'), \
            mock.patch.object(self.node,'_defer_temporary_video_upload_cleanup')
    def test_pending_task_cancellation_defers_remote_reference_cleanup(self):
        self.backend.status='pending'
        immediate_patch,defer_patch=self.cleanup_spies()
        with immediate_patch as immediate,defer_patch as deferred:
            async def exercise():
                task=asyncio.create_task(self.controller().run())
                deadline=asyncio.get_running_loop().time()+3
                while not self.checkpoint().get('job_id'):
                    self.assertLess(asyncio.get_running_loop().time(),deadline)
                    await asyncio.sleep(0.01)
                task.cancel()
                try:await task
                except asyncio.CancelledError:pass
            asyncio.run(exercise())
        self.assertEqual(len(self.backend.created),1); self.assertTrue(self.checkpoint().get('job_id'))
        immediate.assert_not_called(); self.assertTrue(deferred.called,'Accepted remote Task references were not retained')
    def test_pending_task_timeout_defers_remote_reference_cleanup(self):
        self.backend.status='pending'; clock=iter([1,100000])
        private_clock=SimpleNamespace(monotonic=lambda:next(clock,100000),time=time.time)
        immediate_patch,defer_patch=self.cleanup_spies()
        with immediate_patch as immediate,defer_patch as deferred,mock.patch.object(controller_module,'time',private_clock):
            self.run_node()
        self.assertTrue(self.checkpoint().get('job_id')); self.assertFalse(self.node._execution_succeeded)
        immediate.assert_not_called(); self.assertTrue(deferred.called,'Timed-out remote Task references were not retained')
    def test_pending_refresh_transport_failure_defers_remote_reference_cleanup(self):
        self.backend.status='pending'; self.backend.refresh_error=TimeoutError('offline refresh unavailable')
        immediate_patch,defer_patch=self.cleanup_spies()
        original_asyncio=controller_module.asyncio
        # Replace only this module's sleep facade; native asyncio/network guard
        # and event-loop scheduling remain unchanged in the interpreter.
        fast_asyncio=SimpleNamespace(**{key:getattr(original_asyncio,key) for key in dir(original_asyncio) if not key.startswith('__')})
        fast_asyncio.sleep=mock.AsyncMock(return_value=None)
        with immediate_patch as immediate,defer_patch as deferred,mock.patch.object(controller_module,'asyncio',fast_asyncio):
            self.run_node()
        self.assertTrue(self.checkpoint().get('job_id')); self.assertFalse(self.node._execution_succeeded)
        immediate.assert_not_called(); self.assertTrue(deferred.called,'Unconfirmed remote Task references were not retained')
        self.assertEqual(len(self.backend.posts('/refresh')), 3)

    def test_existing_manual_refresh_recovers_429_and_503_with_same_authenticated_task(self):
        self.run_node(); video = self.assert_success()
        checkpoint = self.checkpoint()
        failures = iter((429, 503))

        def step(identifier):
            self.assertEqual(identifier, checkpoint['job_id'])
            if (status := next(failures, None)) is not None:
                raise target._BrokerError('transient private lookup', status_code=status)

        self.backend.refresh_step = step
        with mock.patch.object(self.node, '_sleep', new_callable=mock.AsyncMock) as sleep:
            self.run_node(refresh=True)
        self.assertEqual(sleep.await_count, 2)
        self.assertEqual(self.assert_success(), video)
        refreshes = self.backend.posts('/refresh')
        self.assertEqual(len(refreshes), 3)
        self.assertEqual({path for _, path, _ in refreshes}, {'/api/v1/jobs/' + checkpoint['job_id'] + '/refresh'})
        digest = hashlib.sha256(self.backend.token.encode()).hexdigest()
        self.assertTrue(all(options['expected_auth_digest'] == digest and options['submission'] is False for _, _, options in refreshes))
        self.assertEqual(len(self.backend.created), 1)

    def test_auto_poll_recovers_504_and_wrapped_read_timeout_without_create_replay(self):
        self.backend.status = 'pending'
        cycle = iter(('504', 'timeout', 'completed'))

        def step(identifier):
            action = next(cycle)
            if action == '504':
                raise target._BrokerError('transient gateway timeout', status_code=504)
            if action == 'timeout':
                raise target._BrokerUnavailableError('transient read timeout') from urllib.error.URLError(TimeoutError('read timed out'))
            self.backend.status = 'completed'
            self.backend.jobs[identifier] = self.backend.job(self.backend.created[0], 1)

        self.backend.refresh_step = step
        with mock.patch.object(self.node, '_sleep', new_callable=mock.AsyncMock) as sleep:
            self.run_node()
        self.assert_success()
        self.assertEqual(sleep.await_count, 3)
        self.assertEqual(len(self.backend.created), 1)
        expected = '/api/v1/jobs/' + self.checkpoint()['job_id'] + '/refresh'
        self.assertEqual([path for _, path, _ in self.backend.posts('/refresh')], [expected] * 3)

    def test_rate_limit_exhaustion_after_accept_preserves_pending_reference_lease(self):
        self.backend.status = 'pending'
        self.backend.refresh_error = target._BrokerError('read rate-limited', status_code=429)
        immediate_patch, defer_patch = self.cleanup_spies()
        with immediate_patch as immediate, defer_patch as deferred, \
                mock.patch.object(self.node, '_sleep', new_callable=mock.AsyncMock), \
                mock.patch.object(self.node, '_reject_unsubmitted_reference_lease') as rejected:
            self.run_node()
        rejected.assert_not_called()
        immediate.assert_not_called()
        deferred.assert_called_once()
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(len(self.backend.posts('/refresh')), 3)
        self.assertTrue(self.checkpoint()['job_id'])
        self.assertEqual(self.checkpoint()['status'], 'pending')

    def test_existing_task_retrieval_stops_on_auth_and_wrong_response_identity(self):
        self.run_node(); saved = self.assert_success()
        checkpoint = self.checkpoint()
        for status in (401, 403):
            with self.subTest(status=status):
                self.backend.refresh_error = target._BrokerError('read denied', status_code=status)
                count = len(self.backend.posts('/refresh'))
                with mock.patch.object(self.node, '_sleep', new_callable=mock.AsyncMock) as sleep:
                    self.run_node(refresh=True)
                sleep.assert_not_awaited()
                self.assertEqual(len(self.backend.posts('/refresh')), count + 1)
        self.backend.refresh_error = None
        original = deepcopy(self.backend.jobs[checkpoint['job_id']])
        for modifications in (
                {'workspace_id': 'mbx_' + 'a' * 32},
                {'job_id': 'job-mybox-' + 'f' * 32, 'task_id': 'job-mybox-' + 'f' * 32},
        ):
            with self.subTest(response=modifications):
                self.backend.jobs[checkpoint['job_id']] = {**original, **modifications}
                count = len(self.backend.posts('/refresh'))
                with mock.patch.object(self.node, '_sleep', new_callable=mock.AsyncMock) as sleep:
                    self.run_node(refresh=True)
                sleep.assert_not_awaited()
                self.assertEqual(len(self.backend.posts('/refresh')), count + 1)
                self.assertEqual(self.checkpoint()['job_id'], checkpoint['job_id'])
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(saved.read_bytes(), MOV)

    def test_existing_task_stops_when_broker_token_changes_before_or_during_lookup(self):
        self.run_node(); self.assert_success()
        checkpoint = self.checkpoint()
        self.backend.refresh_error = target._BrokerError('transient private lookup', status_code=503)

        async def switch_account(_delay):
            self.backend.token = 'OFFLINE_OTHER_ACCOUNT'

        with mock.patch.object(self.node, '_sleep', side_effect=switch_account):
            self.run_node(refresh=True)
        self.assertEqual(len(self.backend.posts('/refresh')), 1)
        self.assertIn('account changed', self.node.parameter_output_values['result_details'])

        self.backend.refresh_error = None
        self.backend.token = 'OFFLINE_FIXTURE_TOKEN'

        def change_on_response(_identifier):
            self.backend.token = 'OFFLINE_OTHER_ACCOUNT'

        self.backend.refresh_step = change_on_response
        before = len(self.backend.downloads)
        self.run_node(refresh=True)
        self.assertEqual(len(self.backend.posts('/refresh')), 2)
        self.assertEqual(len(self.backend.downloads), before)
        self.assertEqual(self.checkpoint()['job_id'], checkpoint['job_id'])
        self.assertEqual(len(self.backend.created), 1)
    def test_editing_and_extension_use_explicit_video_after_source_field_removal(self):
        reference = 'https://93.184.216.34/synthetic-fixture-only/explicit-source.mp4'
        cloud = self.use_external_video_fixture(reference)
        source='job-mybox-'+'a'*32
        source_payload=dict(provider='volcengine_ark',model=target.SEEDANCE_2_5_MODEL_ID,
            client_request_id='source-request',hmb_generation_task=target.TASK_TEXT_ONLY)
        self.backend.jobs[source]=dict(self.backend.job(source_payload,10),task_id=source,job_id=source)
        for task in (target.TASK_VIDEO_EDITING,target.TASK_VIDEO_EXTENSION):
            with self.subTest(task=task):
                self.node.set_parameter_value('task',task)
                self.node.set_parameter_value('draft_action',target.DRAFT_ACTION_OFF)
                self.node.set_parameter_value('resolution','720p')
                self.node.set_parameter_value(controller_module.SOURCE_PARAMETER,source)
                previous_count = len(cloud.uploads)
                self.node.set_parameter_value(target.VIDEO_REFERENCES_PARAMETER,[VideoUrlArtifact(value=reference)])
                self.run_node(); self.assert_success()
                payload=self.backend.created[-1]
                self.assertEqual(payload.get('omni_reference_task_type'),target.TASK_OMNI_REFERENCE_TYPES[task])
                self.assertFalse(self.backend.posts('/source-reference'))
                self.assert_uploaded_video(cloud, payload, previous_count)
                self.assertFalse(FORBIDDEN_PROJECT_FIELDS & set(payload))
    def test_legacy_foreign_source_is_not_a_hidden_input_for_new_render(self):
        source='job-mybox-'+'b'*32
        source_payload=dict(provider='volcengine_ark',model=target.SEEDANCE_2_5_MODEL_ID,
            client_request_id='source-request',hmb_generation_task=target.TASK_TEXT_ONLY)
        self.backend.jobs[source]=dict(self.backend.job(source_payload,11),task_id=source,job_id=source,
            workspace_id='mbx_'+'b'*32)
        self.node.set_parameter_value('task',target.TASK_TEXT_ONLY)
        self.node.set_parameter_value(controller_module.SOURCE_PARAMETER,source)
        self.run_node(); self.assert_success(); self.assertEqual(len(self.backend.created),1)
        self.assertFalse(self.backend.posts('/source-reference'))
        self.assertFalse(any(m=='GET' and p==protocol.API+'/items/'+source for m,p,k in self.backend.calls))
    def test_unsupported_final_projection_cannot_enable_or_submit_final(self):
        self.run_node(); self.assert_success(); before=self.authored()
        self.assertFalse(self.controller().draft_ui_state()['final_available'])
        self.run_node(final=True); self.assertEqual(len(self.backend.created),1)
        self.assertEqual(self.authored(),before)
    def test_available_final_submits_once_at_1080_preserving_480_settings_and_source(self):
        self.backend.enable_final(); before=self.authored(); self.run_node(); original=self.assert_success()
        source=self.checkpoint()['job_id']; self.assertTrue(self.controller().draft_ui_state()['final_available'])
        self.run_node(final=True); final=self.assert_success()
        self.assertNotEqual(final,original); self.assertEqual(original.read_bytes(),MOV)
        self.assertEqual(self.authored(),before); self.assertEqual(len(self.backend.created),2)
        payload=self.backend.created[1]; self.assertEqual(payload['draft_job_id'],source)
        self.assertEqual(payload['client_request_id'],'mbx-final-v1-'+source.removeprefix('job-mybox-'))
        self.assertEqual(payload['resolution'],'1080p'); self.assertNotIn('draft',payload)
        self.assertFalse(FORBIDDEN_PROJECT_FIELDS & set(payload))
        self.run_node(final=True); self.assertEqual(len(self.backend.created),2)
        self.run_node(); self.assertEqual(len(self.backend.created),3)
        self.node.set_parameter_value('prompt', 'Edited prompt for the next Draft')
        before=self.authored()
        self.run_node(); self.assert_success(); self.assertEqual(len(self.backend.created),4)
        self.assertEqual(self.backend.created[3]['resolution'],'480p'); self.assertEqual(self.authored(),before)

    def test_native_resolution_edit_releases_private_draft_and_revert_restores_its_button(self):
        self.backend.enable_final()
        self.run_node()
        self.assert_success()
        cp=self.checkpoint()
        self.assertTrue(self.controller().draft_ui_state()['run_locked'])
        self.node.set_parameter_value('resolution', '1080p')
        ui=self.controller().draft_ui_state()
        self.assertFalse(ui['run_locked'])
        self.assertFalse(ui['final_available'])
        self.run_node(final=True)
        self.assertEqual(len(self.backend.created), 1)
        self.node.set_parameter_value('resolution', '480p')
        self.assertEqual(self.node.get_parameter_value('draft_action'), target.DRAFT_ACTION_PREVIEW)
        self.assertEqual(self.checkpoint()['job_id'], cp['job_id'])
        self.assertTrue(self.controller().draft_ui_state()['run_locked'])
        self.assertTrue(self.controller().draft_ui_state()['final_available'])
    def test_missing_shot_code_blocks_new_private_upload_and_create(self):
        self.node.metadata.pop(target.PRODUCTION_SHOT_CODES_METADATA)
        with mock.patch.object(self.node, "_await_manual_reference_content", side_effect=forbidden):
            self.run_node()
        self.node._ensure_broker_connected.assert_not_awaited()
        self.assertEqual(self.backend.created, [])
        self.assertIn("프로젝트 · 샷 선택을 눌러 CGT 샷을 선택하세요.", self.node.parameter_output_values["result_details"])

    def test_existing_completed_final_child_is_adopted_even_when_new_generation_is_blocked(self):
        self.backend.enable_final(); self.run_node(); original=self.assert_success(); source=self.checkpoint()['job_id']
        self.node.metadata.pop(target.PRODUCTION_SHOT_CODES_METADATA)
        self.run_node(final=True)
        self.assertIn("프로젝트 · 샷 선택을 눌러 CGT 샷을 선택하세요.", self.node.parameter_output_values["result_details"])
        self.assertEqual(len(self.backend.created), 1)
        child='job-mybox-'+'f'*32; key='mbx-final-v1-'+source.removeprefix('job-mybox-')
        payload=dict(provider='volcengine_ark',model=target.SEEDANCE_2_5_MODEL_ID,client_request_id=key,hmb_generation_task=target.TASK_TEXT_ONLY)
        self.backend.jobs[child]=dict(self.backend.job(payload,15),task_id=child,job_id=child,
            download_url=BASE+protocol.API+'/items/'+child+'/media?download=1',draft_parent_task_id=source)
        self.backend.jobs[source]['draft_final']=dict(self.backend.projection(source,'completed',child,'completed'), expires_at=1)
        self.backend.capabilities.update(generation_enabled=False,reason_code='my_box_budget_limits_unsupported')
        before=self.authored(); self.run_node(final=True); self.assert_success()
        self.assertEqual(self.checkpoint()['job_id'],child); self.assertEqual(len(self.backend.created),1)
        self.assertEqual(self.authored(),before); self.assertEqual(original.read_bytes(),MOV)
        ui = self.controller().draft_ui_state()
        self.assertEqual((ui['source_completed'], ui['job_id'], ui['final_task_id'], ui['final_state']), (True, source, child, 'completed'))
        self.assertNotIn('final_resolution', ui)  # This client retrieved an external child's result.
    def test_4k_final_checks_capability_and_preserves_source_and_draft_settings(self):
        self.backend.enable_final()
        before = self.authored()
        self.run_node()
        preview = self.assert_success()
        source = self.checkpoint()['job_id']
        self.run_node(final=True, final_resolution='4k')
        final = self.assert_success()
        self.assertNotEqual(preview, final)
        self.assertEqual(preview.read_bytes(), MOV)
        self.assertEqual(self.authored(), before)
        payload = self.backend.created[1]
        self.assertEqual((payload['draft_job_id'], payload['quality'], payload['resolution']), (source, '4k', '4k'))
        self.assertEqual(self.backend.features[-1][1]['final_resolution'], '4k')
        child = self.checkpoint()['job_id']
        for view in (self.controller(), self.controller(self.reopen())):
            ui = view.draft_ui_state()
            self.assertTrue(ui['source_completed'])
            self.assertFalse(ui['final_available'])
            self.assertEqual((ui['job_id'], ui['final_task_id'], ui['final_resolution'], ui['final_state']), (source, child, '4k', 'completed'))
        self.assertEqual(payload['client_request_id'], 'mbx-final-v1-' + source.removeprefix('job-mybox-'))
        self.run_node(final=True, final_resolution='1080p')
        self.assertEqual(len(self.backend.created), 2)

    def test_preview_with_id_is_not_a_completed_source_while_pending_or_failed(self):
        self.backend.enable_final()
        self.run_node()
        cp = self.checkpoint()
        self.assertTrue(self.controller().draft_ui_state()['source_completed'])
        for stage, status in [('polling', 'running'), ('failed', 'failed')]:
            with self.subTest(stage=stage), mock.patch.object(self.controller(), 'checkpoint', return_value={**cp, 'stage':stage, 'status':status}):
                ui = self.controller().draft_ui_state()
                self.assertFalse(ui['source_completed'])
                self.assertFalse(ui['final_visible'])
                self.assertFalse(ui['final_available'])

    def test_4k_final_rejected_before_create_keeps_available_draft(self):
        self.backend.enable_final()
        self.run_node()
        preview = self.assert_success()
        source = self.checkpoint()['job_id']
        with mock.patch.object(self.backend.Bridge, 'require_seedance_draft_features',
                               side_effect=ValueError('4K Draft Final unavailable')):
            self.run_node(final=True, final_resolution='4k')
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.checkpoint()['job_id'], source)
        self.assertEqual(preview.read_bytes(), MOV)

    def check_both_private_finals(self, first, second):
        self.backend.enable_final()
        self.run_node()
        preview = self.assert_success()
        source = self.checkpoint()['job_id']
        self.backend.jobs[source]['draft_final'] = self.backend.scoped_projection(source)
        def publish_slots(payload):
            self.assertEqual(payload['draft_job_id'], source)
            self.backend.jobs[source]['draft_final'] = self.backend.scoped_projection(source)
        self.backend.before_create = publish_slots
        self.run_node(refresh=True)
        self.run_node(final=True, expected_source_task_id=source, final_resolution=first)
        first_file = self.assert_success()
        ui = self.controller().draft_ui_state()
        self.assertEqual(ui['job_id'], source)
        self.assertTrue(ui['final_available'])
        self.assertEqual(ui['finals_by_resolution'], {first: 'completed', second: 'available'})
        calls_before_reopen = len(self.backend.calls)
        reopened = self.reopen()
        self.assertTrue(self.controller(reopened).draft_ui_state()['final_available'])
        self.assertEqual(len(self.backend.calls), calls_before_reopen)
        self.run_node(reopened, final=True, expected_source_task_id=source, final_resolution=first)
        self.assertEqual(len(self.backend.created), 2)
        self.run_node(reopened, final=True, expected_source_task_id=source, final_resolution=second)
        second_file = self.assert_success(reopened)
        self.assertEqual(len(self.backend.created), 3)
        self.assertEqual(len({preview, first_file, second_file}), 3)
        cp = self.checkpoint(reopened)
        self.assertEqual(set(cp['draft_outputs']), {'480p', first, second})
        for quality, path in [('480p', preview), (first, first_file), (second, second_file)]:
            receipt = cp['draft_outputs'][quality]
            self.assertEqual(Path(receipt['output_file']), path)
            self.assertEqual(receipt['saved_file_sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        ids = [row['client_request_id'] for row in self.backend.created[1:]]
        self.assertEqual(ids, ['mbx-final-v2-'+source.removeprefix('job-mybox-')+'-'+q for q in (first,second)])
        self.assertFalse(self.controller(reopened).draft_ui_state()['final_available'])
        self.run_node(reopened, final=True, expected_source_task_id=source, final_resolution=second)
        self.assertEqual(len(self.backend.created), 3)

    def test_private_draft_1080p_then_4k_persists_outputs_after_reopen(self):
        self.check_both_private_finals('1080p', '4k')

    def test_private_draft_4k_then_1080p_persists_outputs_after_reopen(self):
        self.check_both_private_finals('4k', '1080p')

    def test_private_source_deadlines_across_reopen_and_final_preflight(self):
        self.backend.enable_final()
        self.backend.capabilities['draft_final_contract']['reuse_window_seconds'] = 13 * 86400
        self.run_node()
        source = self.checkpoint()['job_id']
        detail = self.backend.jobs[source]
        now = int(time.time())
        detail['created_at'] = now - 9 * 86400
        expiry = detail['created_at'] + 13 * 86400
        projection = self.backend.scoped_projection(source)
        for row in [projection, *projection['finals_by_resolution'].values()]:
            row['expires_at'] = expiry
        detail['draft_final'] = projection
        self.run_node(refresh=True)
        self.assertEqual(self.checkpoint()['draft_final']['expires_at'], expiry)
        reopened = self.reopen()
        with mock.patch.object(time, 'time', return_value=expiry-1):
            self.assertTrue(self.controller(reopened).draft_ui_state()['final_available'])
        with mock.patch.object(time, 'time', return_value=expiry):
            ui = self.controller(reopened).draft_ui_state()
            self.assertFalse(ui['final_available'])
            self.assertFalse(ui['final_visible'])
            self.assertEqual(ui['finals_by_resolution'], {'1080p':'expired', '4k':'expired'})
            self.run_node(reopened, final=True, expected_source_task_id=source)
            self.assertEqual(len(self.backend.created), 1)
        # An advertised window cannot supply a missing or contradictory owner deadline.
        for row in [projection, projection['finals_by_resolution']['4k']]:
            for bad in ('missing', None, expiry + 60):
                if bad == 'missing':
                    del row['expires_at']
                else:
                    row['expires_at'] = bad
                self.run_node(reopened, final=True, expected_source_task_id=source)
                self.assertEqual(len(self.backend.created), 1)
                row['expires_at'] = expiry
        # The task-specific deadline wins on both new and legacy Brokers.
        for row in [projection, *projection['finals_by_resolution'].values()]:
            row['expires_at'] = detail['created_at'] + 7 * 86400
        self.run_node(reopened, final=True, expected_source_task_id=source)
        self.assertEqual(len(self.backend.created), 1)
        del self.backend.capabilities['draft_final_contract']['reuse_window_seconds']
        self.run_node(reopened, final=True, expected_source_task_id=source)
        self.assertEqual(len(self.backend.created), 1)
        self.backend.capabilities['draft_final_contract']['reuse_window_seconds'] = 13 * 86400
        for row in [projection, *projection['finals_by_resolution'].values()]:
            row['expires_at'] = expiry
        self.run_node(reopened, final=True, expected_source_task_id=source)
        self.assertEqual(len(self.backend.created), 2)
        self.assert_success(reopened)

    def test_final_post_rechecks_owner_deadline_after_local_preparation(self):
        self.backend.enable_final()
        self.backend.capabilities['draft_final_contract']['reuse_window_seconds'] = 13 * 86400
        self.run_node()
        source = self.checkpoint()['job_id']
        detail = self.backend.jobs[source]
        detail['created_at'] = int(time.time())
        first_check = self.backend.bridge.require_seedance_draft_features
        def drop_deadline(**kwargs):
            del detail['draft_final']['expires_at']
            return first_check(**kwargs)
        with mock.patch.object(self.backend.bridge, 'require_seedance_draft_features', side_effect=drop_deadline):
            self.run_node(final=True, expected_source_task_id=source)
        self.assertNotIn('expires_at', detail['draft_final'])
        self.assertEqual(len(self.backend.created), 1)

    def test_private_scoped_slot_cannot_use_foreign_key_or_unresolved_peer(self):
        self.backend.enable_final()
        self.run_node()
        source = self.checkpoint()['job_id']
        for invalid in ('wrong_key', 'running', 'missing'):
            with self.subTest(invalid=invalid):
                state = self.backend.scoped_projection(source)
                slots = state['finals_by_resolution']
                if invalid == 'wrong_key':
                    slots['4k']['final_client_request_id'] = slots['1080p']['final_client_request_id']
                elif invalid == 'missing':
                    del slots['1080p']
                else:
                    slots['1080p'].update(state='running', eligible=False, child_status='running', child_task_id='job-mybox-'+'c'*32,
                        reason_code='my_box_draft_final_running')
                self.backend.jobs[source]['draft_final'] = state
                self.run_node(final=True, expected_source_task_id=source, final_resolution='4k')
                self.assertEqual(len(self.backend.created), 1)

    def test_scoped_private_final_lost_response_recovers_prior_task_before_other_target(self):
        self.backend.enable_final()
        self.run_node()
        source = self.checkpoint()['job_id']
        self.backend.jobs[source]['draft_final'] = self.backend.scoped_projection(source)
        def update_projection(payload):
            self.backend.jobs[source]['draft_final'] = self.backend.scoped_projection(source)
        self.backend.before_create = update_projection
        self.backend.create_error = protocol.MyBoxError('Synthetic lost create', submission_outcome_unknown=True)
        self.run_node(final=True, expected_source_task_id=source, final_resolution='1080p')
        pending_key = self.checkpoint()['client_request_id']
        self.assertEqual(self.checkpoint()['status'], 'submission_unknown')
        self.assertFalse(self.controller().draft_ui_state()['final_available'])
        self.backend.create_error = None
        reopened = self.reopen()
        original_prompt = reopened.get_parameter_value("prompt")
        reopened.set_parameter_value("prompt", "Edited while the Final acceptance is unknown")
        self.run_node(reopened, final=True, expected_source_task_id=source, final_resolution='4k')
        self.assert_success(reopened)
        self.assertEqual(self.checkpoint(reopened)['client_request_id'], pending_key)
        self.assertEqual(len(self.backend.created), 2)  # Restored the first Final; a new click is required.
        reopened.set_parameter_value("prompt", original_prompt)
        self.backend.jobs[source]['draft_final']['finals_by_resolution']['1080p'] = self.backend.scoped_projection(source)['finals_by_resolution']['4k'].copy()
        self.backend.jobs[source]['draft_final']['finals_by_resolution']['1080p']['final_client_request_id'] = pending_key
        self.run_node(reopened, final=True, expected_source_task_id=source, final_resolution='4k')
        self.assertEqual(len(self.backend.created), 2)  # Fresh source detail lost a durably confirmed child.
        self.assertIn('1080p', self.checkpoint(reopened)['draft_outputs'])
    def test_expired_or_reserved_failed_child_cannot_submit_replacement_final(self):
        self.backend.enable_final(); self.run_node(); self.assert_success(); source=self.checkpoint()['job_id']
        self.backend.jobs[source]['draft_final']=self.backend.projection(source,'expired')
        self.run_node(final=True); self.assertEqual(len(self.backend.created),1)
        child='job-mybox-'+'e'*32; key='mbx-final-v1-'+source.removeprefix('job-mybox-')
        payload=dict(provider='volcengine_ark',model=target.SEEDANCE_2_5_MODEL_ID,client_request_id=key,hmb_generation_task=target.TASK_TEXT_ONLY)
        self.backend.jobs[child]=dict(self.backend.job(payload,14),task_id=child,job_id=child,status='failed',download_url=None,video_url=None,draft_parent_task_id=source)
        self.backend.jobs[source]['draft_final']=dict(self.backend.projection(source,'reserved',child,'failed'), expires_at=1)
        self.run_node(final=True); self.assertEqual(len(self.backend.created),1)
        self.assertEqual(self.checkpoint()['job_id'],child); self.assertFalse(self.node._execution_succeeded)
    def test_final_child_requires_exact_original_source_parent(self):
        self.backend.enable_final(); self.run_node(); original=self.assert_success(); source=self.checkpoint()['job_id']
        child='job-mybox-'+'c'*32; key='mbx-final-v1-'+source.removeprefix('job-mybox-')
        payload=dict(provider='volcengine_ark',model=target.SEEDANCE_2_5_MODEL_ID,client_request_id=key,hmb_generation_task=target.TASK_TEXT_ONLY)
        job=dict(self.backend.job(payload,12),task_id=child,job_id=child,
            download_url=BASE+protocol.API+'/items/'+child+'/media?download=1')
        self.backend.jobs[source]['draft_final']=self.backend.projection(source,'completed',child,'completed')
        for parent in (None,'job-mybox-'+'d'*32):
            with self.subTest(parent=parent):
                self.backend.jobs[child]=dict(job)
                if parent is not None:self.backend.jobs[child]['draft_parent_task_id']=parent
                self.run_node(final=True)
                self.assertEqual(len(self.backend.created),1)
                self.assertEqual(self.checkpoint()['job_id'],source)
                self.assertEqual(Path(self.node.parameter_output_values['VIDEO_OUT'].value),original)
                self.assertEqual(original.read_bytes(),MOV)
    def test_retired_model_hydration_keeps_hidden_draft_actions_dormant_during_new_runs(self):
        for model in (target.MODEL_NAME_SEEDANCE_2_0,target.MODEL_NAME_SEEDANCE_2_0_FAST):
            for hidden in (target.DRAFT_ACTION_PREVIEW,target.DRAFT_ACTION_FINAL):
                with self.subTest(model=model,hidden=hidden):
                    node=self.create('Dormant '+model+' '+hidden)
                    for key, value in (('model_id', model), ('resolution', '720p'),
                                       ('output_format', 'mp4'), ('draft_action', hidden)):
                        node.set_parameter_value(key, value, initial_setup=True)
                    self.assertEqual(node.get_parameter_value('model_id'), target.MODEL_NAME_SEEDANCE_2_5)
                    self.assertEqual(node._get_parameters()['draft_action'], target.DRAFT_ACTION_OFF)
                    before=self.authored(node); count=len(self.backend.created); feature_count=len(self.backend.features)
                    asyncio.run(node._aprocess_impl()); self.assertEqual(self.assert_success(node).suffix, '.mov')
                    self.assertEqual(len(self.backend.created),count+1)
                    payload=self.backend.created[-1]
                    self.assertEqual(payload['model'],target.SEEDANCE_2_5_MODEL_ID)
                    self.assertNotIn('draft',payload); self.assertNotIn('draft_job_id',payload)
                    self.assertEqual(payload['quality'],'720p'); self.assertEqual(self.authored(node),before)
                    self.assertTrue(all(kind=='normal' for kind,kwargs in self.backend.features[feature_count:]))

    def test_old_25_draft_checkpoint_does_not_turn_migrated_model_run_into_final(self):
        self.backend.enable_final(); self.run_node(); original=self.assert_success()
        source=self.checkpoint()['job_id']
        for key, value in (('draft_action', target.DRAFT_ACTION_FINAL), ('resolution', '720p'),
                           ('output_format', 'mp4'), ('model_id', target.MODEL_NAME_SEEDANCE_2_0)):
            self.node.set_parameter_value(key, value, initial_setup=True)
        self.assertEqual(self.node._get_parameters()['draft_action'], target.DRAFT_ACTION_OFF)
        before=self.authored(); asyncio.run(self.node._aprocess_impl()); self.assertEqual(self.assert_success().suffix, '.mov')
        self.assertEqual(len(self.backend.created),2); self.assertNotIn('draft_job_id',self.backend.created[-1])
        self.assertEqual(self.authored(),before); self.assertEqual(original.read_bytes(),MOV)
        self.assertEqual(self.backend.created[-1]['model'], target.SEEDANCE_2_5_MODEL_ID)
        self.assertNotEqual(self.checkpoint()['job_id'],source)
    def test_final_scheduler_respects_other_running_flow_and_inactive_node(self):
        self.backend.enable_final(); self.run_node(); self.assert_success(); source=self.checkpoint()['job_id']
        count=len(self.backend.calls)
        manager = self.engine.flow_manager
        running_check = ('check_for_existing_running_flow_in' if hasattr(manager, 'check_for_existing_running_flow_in')
                         else 'check_for_existing_running_flow')
        with mock.patch.object(manager,running_check,return_value=True), \
             mock.patch.object(controller_module.asyncio,'run_coroutine_threadsafe',side_effect=forbidden) as schedule:
            result=self.controller().schedule_final({},source)
        self.assertFalse(result.success); schedule.assert_not_called()
        self.assertFalse(self.node._hmb_draft_finalize_pending); self.assertEqual(len(self.backend.calls),count)
        with mock.patch.object(self.node,'_runtime_node_is_live',return_value=False), \
             mock.patch.object(controller_module.asyncio,'run_coroutine_threadsafe',side_effect=forbidden) as schedule:
            result=self.controller().schedule_final({},source)
        self.assertFalse(result.success); schedule.assert_not_called(); self.assertEqual(len(self.backend.calls),count)
        self.send(DeleteNodeRequest(node_name=self.node.name))
        result=self.controller().schedule_final({},source)
        self.assertFalse(result.success); self.assertEqual(len(self.backend.created),1)
    def test_final_scheduler_setup_failures_release_only_unsubmitted_reservation(self):
        self.backend.enable_final(); self.run_node(); self.assert_success(); source=self.checkpoint()['job_id']
        before=self.authored(); checkpoint=deepcopy(self.checkpoint()); calls=len(self.backend.calls)
        loop=SimpleNamespace(is_running=lambda:True)
        for stage in ('clear_cancellation','broker_origin','closed_loop'):
            with self.subTest(stage=stage):
                coroutines=[]
                def refused(coroutine,event_loop):
                    coroutines.append(coroutine)
                    raise RuntimeError('Synthetic closed event loop')
                try:
                    with mock.patch.object(target.GriptapeNodes,'EventManager',return_value=SimpleNamespace(event_loop=loop)), \
                         mock.patch.object(controller_module.asyncio,'run_coroutine_threadsafe',side_effect=refused):
                        with ExitStack() as failures:
                            if stage=='clear_cancellation':
                                failures.enter_context(mock.patch.object(self.node,'clear_cancellation',side_effect=RuntimeError('Synthetic cancellation setup failure')))
                            elif stage=='broker_origin':
                                failures.enter_context(mock.patch.object(self.node,'_selected_broker_server_url',side_effect=ValueError('Synthetic origin setup failure')))
                            result=self.controller().schedule_final({},source)
                    self.assertFalse(result.success)
                    self.assertFalse(self.node._hmb_draft_finalize_pending)
                    self.assertFalse(self.controller()._busy)
                    self.assertEqual(self.authored(),before); self.assertEqual(self.checkpoint(),checkpoint)
                    self.assertEqual(len(self.backend.calls),calls)
                    self.assertTrue(all(coroutine.cr_frame is None for coroutine in coroutines))
                finally:
                    for coroutine in coroutines:coroutine.close()
                    self.node._hmb_draft_finalize_pending=False
    def test_cancelled_Final_cleanup_cannot_release_a_newer_dispatch(self):
        self.backend.enable_final(); self.run_node(); self.assert_success(); source=self.checkpoint()['job_id']
        before=self.authored(); checkpoint=deepcopy(self.checkpoint()); calls=len(self.backend.calls)
        async def scenario():
            controller=self.controller(); first_started=asyncio.Event(); first_cleanup=asyncio.Event()
            finish_old_cleanup=asyncio.Event(); second_started=asyncio.Event(); finish_second=asyncio.Event()
            order=[]
            async def dispatch(**kwargs):
                number=len(order); order.append(number); controller._busy=True
                if number==0:
                    try:
                        first_started.set(); await asyncio.Event().wait()
                    finally:
                        # The real run releases its busy flag/lock before its
                        # awaited local-reference cleanup finishes.
                        controller._busy=False; first_cleanup.set()
                        await finish_old_cleanup.wait()
                else:
                    try:
                        second_started.set(); await finish_second.wait()
                    finally:controller._busy=False
            second=None
            with mock.patch.object(target.GriptapeNodes,'EventManager',return_value=SimpleNamespace(event_loop=asyncio.get_running_loop())), \
                 mock.patch.object(controller,'run',side_effect=dispatch):
                try:
                    self.assertTrue(controller.schedule_final({},source).success)
                    first=self.node._hmb_draft_finalize_future
                    await asyncio.wait_for(first_started.wait(),2)
                    first.cancel(); await asyncio.wait_for(first_cleanup.wait(),2)
                    self.assertTrue(self.node._hmb_draft_finalize_pending)
                    self.assertTrue(controller.schedule_final({},source).success)
                    self.assertIs(self.node._hmb_draft_finalize_future,first)
                    self.assertEqual(len(order),1)
                    finish_old_cleanup.set()
                    for _ in range(4):await asyncio.sleep(0)
                    self.assertFalse(self.node._hmb_draft_finalize_pending)
                    self.assertTrue(controller.schedule_final({},source).success)
                    second=self.node._hmb_draft_finalize_future
                    await asyncio.wait_for(second_started.wait(),2)
                    self.assertTrue(self.node._hmb_draft_finalize_pending)
                    for _ in range(4):await asyncio.sleep(0)
                    self.assertTrue(self.node._hmb_draft_finalize_pending)
                finally:
                    finish_old_cleanup.set(); finish_second.set()
                    if second is not None:await asyncio.wrap_future(second)
            self.assertFalse(self.node._hmb_draft_finalize_pending)
        asyncio.run(scenario())
        self.assertEqual(self.authored(),before); self.assertEqual(self.checkpoint(),checkpoint)
        self.assertEqual(len(self.backend.calls),calls)
    def test_unstarted_cancelled_Final_cannot_run_after_a_new_dispatch(self):
        self.backend.enable_final(); self.run_node(); self.assert_success(); source=self.checkpoint()['job_id']
        before=self.authored(); checkpoint=deepcopy(self.checkpoint()); calls=len(self.backend.calls)
        async def scenario():
            controller=self.controller()
            with mock.patch.object(target.GriptapeNodes,'EventManager',return_value=SimpleNamespace(event_loop=asyncio.get_running_loop())), \
                 mock.patch.object(controller,'run',new_callable=mock.AsyncMock) as run:
                self.assertTrue(controller.schedule_final({},source).success)
                first=self.node._hmb_draft_finalize_future
                first.cancel()
                self.assertFalse(self.node._hmb_draft_finalize_pending)
                self.assertTrue(controller.schedule_final({},source).success)
                second=self.node._hmb_draft_finalize_future
                self.assertIsNot(second,first)
                await asyncio.wrap_future(second)
                for _ in range(4):await asyncio.sleep(0)
                run.assert_awaited_once_with(final=True,expected_source_task_id=source,final_resolution='1080p')
                self.assertFalse(self.node._hmb_draft_finalize_pending)
        asyncio.run(scenario())
        self.assertEqual(self.authored(),before); self.assertEqual(self.checkpoint(),checkpoint)
        self.assertEqual(len(self.backend.calls),calls)
    def test_stale_scheduled_final_cannot_finalize_a_newer_draft_source(self):
        self.backend.enable_final(); self.run_node(); self.assert_success(); old=self.checkpoint()['job_id']
        self.node.set_parameter_value('prompt', 'Another Draft source')
        self.run_node(); self.assert_success(); newest=self.checkpoint()['job_id']
        self.assertNotEqual(newest,old); count=len(self.backend.created)
        self.run_node(final=True,expected_source_task_id=old)
        self.assertEqual(len(self.backend.created),count)
        self.assertEqual(self.checkpoint()['job_id'],newest)

    def test_private_stock_normal_first_workspace_keeps_original_and_optional_frame(self):
        self.backend.workspace = None
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        self.node.set_parameter_value('draft_action', target.DRAFT_ACTION_OFF)
        self.node.set_parameter_value('return_last_frame', True)
        self.run_node(); self.assert_success()
        sent, = self.backend.created
        self.assertEqual(sent['my_box_selection'], SELECTION)
        self.assertFalse(set(sent) & FORBIDDEN_PROJECT_FIELDS)
        self.assertIs(sent[protocol.STOCK_FIELD]['payload']['return_last_frame'], True)
        self.assertEqual(len([x for x in self.backend.calls if x[1].endswith('/capabilities')]), 2)
        current = self.checkpoint()
        self.assertEqual(current['stage'], 'local_succeeded')
        self.assertTrue(self.backend.downloads[-1].endswith('/'+current['job_id']+'/last-frame'))
        video_path = Path(current['output_file'])
        frame_path = video_path.with_name(video_path.stem + '-last.png')
        self.assertEqual(frame_path.read_bytes(), FRAME)
        self.run_node(refresh=True)
        self.assertEqual(len(self.backend.created), 1)

    def test_private_stock_final_is_bound_to_owned_private_parent(self):
        self.backend.enable_final()
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        for key, value in (('output_format', 'mp4'), ('watermark', True), ('return_last_frame', True)):
            self.node.set_parameter_value(key, value)

        def preview_keeps_legacy_mov(**kwargs):
            return 'mov' if kwargs['final_resolution'] is None else kwargs['output_format']

        with mock.patch.object(self.backend.bridge, 'require_seedance_draft_features', side_effect=preview_keeps_legacy_mov) as features:
            self.run_node(); original = self.assert_success()
            preview = self.checkpoint()['job_id']
            self.assertTrue(self.checkpoint()['draft_final']['stock_request_required'])
            self.run_node(final=True, expected_source_task_id=preview)
        result = self.assert_success()
        self.assertEqual(result.suffix, '.mov')
        self.assertEqual(self.checkpoint()['saved_file_sha256'], hashlib.sha256(MOV).hexdigest())
        self.assertEqual(original.read_bytes(), MOV)
        self.assertEqual(features.call_args_list[-1].kwargs, dict(output_format='mp4', allow_output_fallback=False,
            final_resolution='1080p', stock_output=True))
        draft, final = self.backend.created
        self.assertTrue(draft[protocol.STOCK_FIELD]['payload']['draft'])
        self.assertEqual(final['draft_job_id'], preview)
        self.assertEqual(final[protocol.STOCK_FIELD]['payload'], dict(model='dreamina-seedance-2-5-260628',
            resolution='1080p', content=[{'type':'draft_task','draft_task':{'id': ARK_DRAFT_ID}}],
            output_format='mp4', watermark=True, return_last_frame=True))
        self.assertEqual(final['my_box_selection'], SELECTION)
        self.assertFalse(set(final) & FORBIDDEN_PROJECT_FIELDS)
        self.assertEqual(result.with_name(result.stem + '-last.png').read_bytes(), FRAME)
        final_id = self.checkpoint()['job_id']
        self.run_node(refresh=True)
        self.assertEqual(self.checkpoint()['job_id'], final_id)
        self.assertEqual(len(self.backend.created), 2)

    def test_private_stock_final_rejects_unadvertised_output_and_changed_draft(self):
        self.backend.enable_final()
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        self.node.set_parameter_value('return_last_frame', True)
        self.run_node(); original = self.assert_success()
        preview = self.checkpoint()['job_id']
        self.node.set_parameter_value('watermark', True)
        self.assertFalse(self.controller().draft_ui_state()['final_available'])
        self.run_node(final=True, expected_source_task_id=preview)
        self.assertEqual(len(self.backend.created), 1)
        self.node.set_parameter_value('watermark', False)
        self.backend.capabilities['stock_request'] = dict(STOCK_CAPABILITY, return_last_frame=False)
        self.run_node(final=True, expected_source_task_id=preview)
        self.assertEqual(len(self.backend.created), 1)
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        with mock.patch.object(self.backend.bridge, 'require_seedance_draft_features', return_value='mp4'):
            self.run_node(final=True, expected_source_task_id=preview)
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(self.checkpoint()['job_id'], preview)
        self.assertEqual(original.read_bytes(), MOV)

    def test_private_existing_stock_final_recovers_owned_child_format(self):
        self.backend.enable_final()
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        self.run_node(); original = self.assert_success()
        preview = self.checkpoint()['job_id']
        key = 'mbx-final-v1-' + preview.removeprefix('job-mybox-')
        child = self.backend.job(dict(provider='volcengine_ark', model=target.SEEDANCE_2_5_MODEL_ID,
            client_request_id=key, hmb_generation_task=target.TASK_TEXT_ONLY, draft_job_id=preview,
            output_format='mp4'), 2)
        child_id = child['job_id']
        self.backend.jobs[child_id] = dict(child, status='pending', download_url=None, video_url=None)
        self.backend.jobs[preview]['draft_final'] = self.backend.projection(preview, 'running', child_id, 'pending')
        ordinary = self.backend.bridge._request_json

        def stock_child_wire(method, path, **kwargs):
            reply = ordinary(method, path, **kwargs)
            if reply.get('job_id') == child_id:
                reply.pop('output_format', None)  # Only the media endpoint publishes the original container.
            return reply

        def complete_child(identifier):
            self.assertEqual(identifier, child_id)
            self.backend.jobs[child_id] = child

        self.backend.refresh_step = complete_child
        with mock.patch.object(self.backend.bridge, '_request_json', side_effect=stock_child_wire), \
                mock.patch.object(self.node, '_sleep', new_callable=mock.AsyncMock):
            self.run_node(final=True, expected_source_task_id=preview)
        self.assertEqual(self.assert_success().suffix, '.mov')
        self.assertEqual(self.checkpoint()['job_id'], child_id)
        self.assertEqual(original.read_bytes(), MOV)
        self.assertEqual(len(self.backend.created), 1)

    def test_private_stock_draft_frame_publishes_after_detail_and_restores_offline(self):
        self.backend.enable_final()
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        self.node.set_parameter_value('return_last_frame', True)
        controller = self.controller()
        actual_publish = controller._publish_frame
        observed = []

        async def inspect_publish(cp, *args, **kwargs):
            observed.append(cp.get('draft_final', {}).get('stock_draft_source'))
            return await actual_publish(cp, *args, **kwargs)

        with mock.patch.object(controller, '_publish_frame', side_effect=inspect_publish):
            self.run_node()
        video = self.assert_success()
        frame = video.with_name(video.stem + '-last.png')
        checkpoint = self.checkpoint()
        self.assertEqual(observed, [checkpoint['draft_final']['stock_draft_source']])
        self.assertIsNotNone(observed[0])
        self.assertEqual(checkpoint['saved_frame'], dict(journal_id=checkpoint['journal_id'],
            workspace_id=WID, job_id=checkpoint['job_id'], sha256=hashlib.sha256(FRAME).hexdigest()))
        self.assertEqual(Path(self.node.parameter_output_values['last_frame_url'].value), frame)

        calls = len(self.backend.calls)
        downloads = len(self.backend.downloads)
        reopened = self.reopen()
        controller = self.controller(reopened)
        reopen_checkpoint = self.checkpoint(reopened)

        def offline_restore():
            return asyncio.run(controller._reuse_local(reopen_checkpoint, epoch=controller._epoch, origin=self.origin))

        self.assertTrue(offline_restore())
        self.assertEqual(Path(reopened.parameter_output_values['last_frame_url'].value), frame)
        self.assertEqual(self.assert_success(reopened), video)
        frame.write_bytes(b'corrupted PNG')
        self.assertTrue(offline_restore())
        self.assertIsNone(reopened.parameter_output_values.get('last_frame_url'))
        self.assertIsNone(reopened._hmb_last_success_last_frame_url)
        self.assertEqual(self.assert_success(reopened), video)
        self.assertEqual((len(self.backend.calls), len(self.backend.downloads)), (calls, downloads))
        self.assertEqual(len(self.backend.created), 1)

    def test_private_stock_saved_frame_rejects_foreign_owner_workspace_and_task(self):
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        self.node.set_parameter_value('return_last_frame', True)
        self.run_node()
        checkpoint = self.checkpoint()
        for field, value in (('journal_id', '2' * 32), ('workspace_id', 'mbx_' + '2' * 32),
                             ('job_id', 'job-mybox-' + '2' * 32)):
            with self.subTest(field=field):
                modified = deepcopy(checkpoint)
                modified['saved_frame'][field] = value
                with self.assertRaises(ValueError):
                    controller_module.normalize_checkpoint(modified)
        self.controller().invalidate()
        self.assertIsNone(self.node.parameter_output_values.get('last_frame_url'))
        self.assertIsNone(self.node._hmb_last_success_last_frame_url)
        self.run_node(refresh=True)
        self.assertIsNotNone(self.node.parameter_output_values.get('last_frame_url'))
        self.backend.refresh_error = protocol.MyBoxError('private owner denied', code='my_box_not_found', status_code=404)
        self.run_node(refresh=True)
        self.assertIsNone(self.node.parameter_output_values.get('last_frame_url'))
        self.assertNotIn('saved_frame', self.checkpoint())
        self.assertEqual(len(self.backend.created), 1)

    def use_stock_cloud_fixture(self, node, *, upload_host=None):
        cloud = CloudInputFixture(self.folder)

        def upload_file(*, path, file_content, timeout):
            url = f'https://{protocol.STOCK_CLOUD_HOST}/fixture/{len(cloud.uploads)}?sv=fixture&sig=a%2Fb'
            cloud.uploads.append((bytes(file_content), url))
            return url

        cloud.upload_file = upload_file
        node._create_gt_cloud_storage_driver = mock.Mock(return_value=cloud)
        if upload_host is not None:
            downloads = {}

            def signed_download(path):
                return f'https://{protocol.STOCK_CLOUD_HOST}/{path.as_posix()}?sv=fixture&sig=read%2Fonly'

            def signed_upload(path):
                url = f'https://{upload_host}/{path.as_posix()}?sv=fixture&sig=write%2Fonly'
                downloads[url] = signed_download(path)
                return {'method': 'PUT', 'url': url, 'headers': {}}

            def confirmed_put(client, method, url, *, content, **kwargs):
                self.assertFalse(client.trust_env)
                self.assertEqual(method, 'PUT')
                self.assertFalse(kwargs['follow_redirects'])
                self.assertIsInstance(content, bytes)
                cloud.uploads.append((content, downloads[url]))
                return SimpleNamespace(raise_for_status=lambda: None)

            cloud.create_signed_upload_url = mock.Mock(side_effect=signed_upload)
            cloud.create_signed_download_url = mock.Mock(side_effect=signed_download)
            cloud.cloud_put = mock.Mock(side_effect=confirmed_put)

            def mock_client_request(client, method, url, **kwargs):
                return cloud.cloud_put(client, method, url, **kwargs)

            self.enterContext(mock.patch.object(target.httpx.Client, 'request', new=mock_client_request))
        return cloud

    def test_private_stock_reference_proofs_follow_actual_media_order(self):
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        self.node.set_parameter_value('draft_action', target.DRAFT_ACTION_OFF)
        self.node.set_parameter_value('task', target.TASK_REFERENCE_TO_VIDEO)
        cloud = self.use_stock_cloud_fixture(self.node)
        self.node._reference_video_upload_path = lambda path, model, *, editing=False, output_resolution=None: nullcontext((path, 4_000_000))
        sources = [cloud.images[1], cloud.images[0], cloud.images[1], cloud.video, cloud.audio]
        self.node.set_parameter_value('reference_images', [str(path) for path in sources[:3]])
        self.node.set_parameter_value(target.VIDEO_REFERENCES_PARAMETER, [str(cloud.video)])
        self.node.set_parameter_value('reference_audio', [str(cloud.audio)])
        self.run_node(); self.assert_success()
        sent, = self.backend.created
        envelope = sent[protocol.STOCK_FIELD]
        items = envelope['payload']['content']
        self.assertEqual([item['role'] for item in items[1:]], ['reference_image'] * 3 + ['reference_video', 'reference_audio'])
        for index, (item, proof, source) in enumerate(zip(items[1:], envelope['cloud_proofs'], sources, strict=True), start=1):
            url, _proof = cloud.expected(source).split('#', 1)
            raw = source.read_bytes()
            self.assertEqual(item[item['type']]['url'], url)
            self.assertEqual(proof, dict(content_index=index, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
        self.assertEqual(len(cloud.uploads), 4)
        self.assertFalse(any(p == '/api/v1/preflight/griptape-cloud' for _, p, _ in self.backend.calls))

    def test_private_stock_auto_wav_only_normal_then_draft(self):
        self.backend.workspace = None
        self.backend.enable_final()
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        for is_draft in (False, True):
            with self.subTest(draft=is_draft):
                node = self.create('Private WAV Draft') if is_draft else self.node
                node.set_parameter_value('draft_action', target.DRAFT_ACTION_PREVIEW if is_draft else target.DRAFT_ACTION_OFF)
                node.set_parameter_value('task', target.TASK_REFERENCE_TO_VIDEO)
                node.set_parameter_value('duration', -1)
                cloud = self.use_stock_cloud_fixture(node, upload_host=protocol.STOCK_CLOUD_HOST)
                node.set_parameter_value('reference_audio', [str(cloud.audio)])
                calls = len(self.backend.calls)
                self.assertEqual(self.controller(node).preflight()['duration'], -1)
                self.assertEqual(len(self.backend.calls), calls)
                self.run_node(node); self.assert_success(node)
                self.assertEqual(len(self.backend.created), 2 if is_draft else 1)
                envelope = self.backend.created[-1][protocol.STOCK_FIELD]
                stock = envelope['payload']
                self.assertIs(stock.get('draft', False), is_draft)
                self.assertEqual(stock['duration'], -1)
                self.assertEqual(len(cloud.uploads), 1)
                body, url = cloud.uploads[0]
                self.assertEqual(body, cloud.audio.read_bytes())
                self.assertEqual(stock['content'][1:], [dict(type='audio_url', audio_url={'url': url}, role='reference_audio')])
                self.assertEqual(envelope['cloud_proofs'], [dict(content_index=1, bytes=len(body), sha256=hashlib.sha256(body).hexdigest())])
                operations = [(method, path) for method, path, _ in self.backend.calls[calls:]]
                self.assertLess(operations.index(('POST', '/api/v1/preflight/griptape-cloud')),
                                operations.index(('POST', '/api/v1/generate/video')))
                if not is_draft:
                    self.assertEqual(len([p for _, p, _ in self.backend.calls[calls:] if p.endswith('/capabilities')]), 2)

    def test_private_without_scoped_stock_refuses_new_only_settings_before_upload(self):
        for index, (action, mode) in enumerate((
                (target.DRAFT_ACTION_OFF, None), (target.DRAFT_ACTION_PREVIEW, None),
                (target.DRAFT_ACTION_OFF, {**STOCK_CAPABILITY, 'normal_generation': False}),
                (target.DRAFT_ACTION_PREVIEW, {**STOCK_CAPABILITY, 'cloud_host': 'unapproved-storage.example'}),
        )):
            for option in ('auto_duration', 'wav_only'):
                with self.subTest(action=action, condition=index, option=option):
                    node = self.create(f'Unapproved {index} {option}')
                    node.set_parameter_value('draft_action', action)
                    if mode is None:
                        self.backend.capabilities.pop('stock_request', None)
                    else:
                        self.backend.capabilities['stock_request'] = mode
                    cloud = self.use_stock_cloud_fixture(node)
                    if option == 'auto_duration':
                        node.set_parameter_value('duration', -1)
                    else:
                        node.set_parameter_value('task', target.TASK_REFERENCE_TO_VIDEO)
                        node.set_parameter_value('reference_audio', [str(cloud.audio)])
                    calls = len(self.backend.calls)
                    self.controller(node).preflight()
                    self.assertEqual(len(self.backend.calls), calls)
                    self.run_node(node)
                    self.assertFalse(node._execution_succeeded)
                    self.assertFalse(cloud.uploads)
                    self.assertFalse(self.backend.created)
                    node._create_gt_cloud_storage_driver.assert_not_called()
                    self.assertFalse(any(path == '/api/v1/preflight/griptape-cloud' for _, path, _ in self.backend.calls[calls:]))

    def test_private_advanced_options_require_cloud_proof_before_storage(self):
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        for index, response in enumerate((
                {'_http_status': 404, 'error': 'API를 찾을 수 없습니다'},
                {'_http_status': 200, 'files': [], 'provider_submitted': True},
                {'_http_status': 200, 'files': [{}], 'provider_submitted': False},
        )):
            with self.subTest(response=response):
                node = self.create(f'My Box invalid Cloud proof {index}')
                node.set_parameter_value('task', target.TASK_REFERENCE_TO_VIDEO)
                node.set_parameter_value('local_video_upload_service', target.LOCAL_VIDEO_UPLOAD_TOS)
                cloud = self.use_stock_cloud_fixture(node)
                node.set_parameter_value('reference_audio', [str(cloud.audio)])
                node._create_tos_storage_context = mock.Mock(side_effect=forbidden)
                self.backend.cloud_proof_reply = response
                calls = len(self.backend.calls)
                self.run_node(node)
                self.assertFalse(node._execution_succeeded)
                self.assertFalse(cloud.uploads)
                self.assertFalse(self.backend.created)
                node._create_gt_cloud_storage_driver.assert_not_called()
                node._create_tos_storage_context.assert_not_called()
                scopes = [(method, path) for method, path, _ in self.backend.calls[calls:]]
                self.assertIn(('POST', '/api/v1/preflight/griptape-cloud'), scopes)

    def test_private_advanced_auto_does_not_use_tos_when_cloud_is_unavailable(self):
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        node = self.node
        node.set_parameter_value('draft_action', target.DRAFT_ACTION_OFF)
        node.set_parameter_value('task', target.TASK_REFERENCE_TO_VIDEO)
        node.set_parameter_value('duration', -1)
        node.set_parameter_value('local_video_upload_service', target.LOCAL_VIDEO_UPLOAD_TOS)
        cloud = self.use_stock_cloud_fixture(node)
        node.set_parameter_value(target.VIDEO_REFERENCES_PARAMETER, [str(cloud.video)])
        node._create_gt_cloud_storage_driver.side_effect = RuntimeError('No approved Cloud storage driver')
        node._reference_video_upload_path = lambda path, model, *, editing=False, output_resolution=None: nullcontext((path, 4_000_000))
        node._create_tos_storage_context = mock.Mock(side_effect=forbidden)
        self.run_node(node)
        self.assertFalse(node._execution_succeeded)
        self.assertFalse(cloud.uploads)
        self.assertFalse(self.backend.created)
        self.assertEqual(node.get_parameter_value('local_video_upload_service'), target.LOCAL_VIDEO_UPLOAD_TOS)
        node._create_gt_cloud_storage_driver.assert_called_once()
        node._create_tos_storage_context.assert_not_called()

    def test_private_advanced_rejects_wrong_signed_upload_host_before_bytes(self):
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        node = self.node
        node.set_parameter_value('task', target.TASK_REFERENCE_TO_VIDEO)
        cloud = self.use_stock_cloud_fixture(node, upload_host='wrong-storage.example')
        node.set_parameter_value('reference_audio', [str(cloud.audio)])
        self.run_node(node)
        self.assertFalse(node._execution_succeeded)
        cloud.create_signed_upload_url.assert_called_once()
        cloud.cloud_put.assert_not_called()
        self.assertFalse(cloud.uploads)
        self.assertFalse(self.backend.created)

    def test_private_stock_final_refuses_changed_provider_id_at_submission(self):
        self.backend.enable_final()
        self.backend.capabilities['stock_request'] = STOCK_CAPABILITY
        self.run_node(); original = self.assert_success()
        draft = self.checkpoint()['job_id']
        ordinary = self.backend.bridge._request_json
        reads = 0

        def detail_changed(method, path, **kwargs):
            nonlocal reads
            reply = ordinary(method, path, **kwargs)
            if method == 'GET' and path == protocol.API + '/items/' + draft:
                reads += 1
                if reads == 2:
                    reply['draft_final']['stock_draft_source']['provider_draft_id'] = 'cgt-20991129121112-changed'
            return reply

        with mock.patch.object(self.backend.bridge, '_request_json', side_effect=detail_changed):
            self.run_node(final=True, expected_source_task_id=draft)
        self.assertEqual(reads, 2)
        self.assertEqual(len(self.backend.created), 1)
        self.assertEqual(original.read_bytes(), MOV)

if __name__=='__main__':
    if '--inspect-draft' in sys.argv:
        probe=MyBoxNodeTests('test_preflight_has_no_auth_workspace_upload_or_post')
        try:
            probe.setUp()
            print(json.dumps({'authored_after_hydration':probe.authored(),
                'preview_constant':target.DRAFT_ACTION_PREVIEW,'selected':controller_module.is_selected(probe.node)},ensure_ascii=True))
            probe.node.set_parameter_value('draft_action',target.DRAFT_ACTION_PREVIEW,initial_setup=True)
            print(json.dumps({'authored_after_explicit_preview':probe.authored()},ensure_ascii=True))
            probe.node.set_parameter_value('resolution','480p')
            probe.node.set_parameter_value('draft_action',target.DRAFT_ACTION_PREVIEW)
            print(json.dumps({'authored_after_normal_editor_values':probe.authored(),
                'ui_options':probe.node.get_parameter_by_name('draft_action').ui_options},ensure_ascii=True))
        finally:probe.doCleanups()
        raise SystemExit(0)
    selected_case=sys.argv[sys.argv.index('--case')+1] if '--case' in sys.argv else ''
    suite=unittest.TestSuite([MyBoxNodeTests(selected_case)]) if selected_case else unittest.defaultTestLoader.loadTestsFromTestCase(MyBoxNodeTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    print(json.dumps({'status':'PASS' if result.wasSuccessful() else 'FAIL','tests':result.testsRun,
        'transport':'mock-only','native_sdk':True,'paid_generation':False,'user_workflow_changes':0}))
    raise SystemExit(0 if result.wasSuccessful() else 1)
