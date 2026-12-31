"""Guarded Override coordinator contracts without touching an installed runtime."""
from __future__ import annotations
import ast
from copy import deepcopy
import hashlib
import json
import logging
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import weakref
from unittest import mock
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / '_hmb_library_bootstrap.py'
TREE = ast.parse(SOURCE.read_text('utf-8'))
NAMES = {'_HMB_ENV_STATE_MODULE','_HMB_ENV_RESPONSE_LIMIT','_HMB_ENV_NODE_FILES','_HMB_TOS_ENVIRONMENT_REPAIR_SOURCE'}
NODES = [node for node in TREE.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and
         (node.name.startswith('_hmb_environment_') or node.name == '_hmb_coordinate_environment_repair') or
         isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in NAMES for target in node.targets)]
PROGRAM = compile(ast.Module(body=NODES, type_ignores=[]), str(SOURCE), 'exec')

class Coordinator(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='hmb-coordinator-')
        self.addCleanup(self.tmp.cleanup)
        # The coordinator canonicalizes owned paths before its module guard.
        self.root = Path(self.tmp.name).resolve()
        self.file = self.root / '_hmb_library_bootstrap.py'
        self.file.write_text('# exact fixture owner\n', encoding='utf-8')
        self.manifest = self.root / 'griptape-nodes-library.json'
        self.manifest.write_text(json.dumps({'name':'HMB_GP_Production','advanced_library_path':self.file.name}), encoding='utf-8')
        self.site = self.root / '.venv' / ('Lib/site-packages' if os.name=='nt' else 'lib/python3.12/site-packages')
        self.site.mkdir(parents=True)
        self.member = self.site / 'wrapt/__init__.py'
        self.member.parent.mkdir()
        self.member.write_text('raise AssertionError("must not import")\n', encoding='utf-8')
        self.ns = dict(Path=Path, Any=object, sys=sys, os=os, stat=stat, hashlib=hashlib, json=json, threading=threading,
            logging=logging, types=types, subprocess=subprocess, __file__=str(self.file), __name__='offline_coordinator', _LIBRARY_NAME='HMB_GP_Production')
        exec(PROGRAM, self.ns)
        self.ns['_HMB_ENV_STATE_MODULE'] += '_' + self.root.name.replace('-', '_')
        self.addCleanup(lambda: sys.modules.pop(self.ns['_HMB_ENV_STATE_MODULE'], None))
        manager = types.SimpleNamespace(is_worker=False, get_library_info_by_library_name=lambda name: types.SimpleNamespace(library_path=str(self.manifest)))
        self.ns['current_engine'] = lambda: types.SimpleNamespace(library_manager=manager)
        self.calls = []
        self.audit = dict(version=1, ok=True,status='clean',inspected_fingerprint='a'*64,removal_paths=[],needs_tos_runtime=False)
        self.repair = dict(version=1,ok=True,status='repaired',removed_versions={'wrapt':'1.16.0'})
        def child(python, source, request, *, timeout):
            self.calls.append(dict(request, timeout=timeout, site_quarantined=str(self.site) not in sys.path))
            return deepcopy(self.repair if request['operation']=='repair' else self.audit)
        self.ns['_hmb_environment_child'] = child
        self.ns['_hmb_environment_loaded'] = lambda root, paths=None: ''
        self.ns['_hmb_environment_mapped_dlls'] = lambda paths: False
        self.paths = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None),self.paths))
        sys.path.insert(0,str(self.site))
        self.before = self.member.read_bytes()
    def run_coordinator(self):
        return self.ns['_hmb_coordinate_environment_repair']()
    def needed(self):
        self.audit.update(status='needed',removal_paths=[str(self.member)])
    def test_registered_owner_required(self):
        self.ns['current_engine'] = lambda: types.SimpleNamespace(library_manager=types.SimpleNamespace(is_worker=False,get_library_info_by_library_name=lambda name:None))
        self.assertEqual(self.run_coordinator()['status'],'unavailable')
        self.assertEqual(self.calls,[])
        self.assertEqual(self.member.read_bytes(),self.before)
    def test_clean_refresh_cache_and_unrelated_path_preserved(self):
        child = self.ns['_hmb_environment_child']
        def append(*args,**kwargs):
            result=child(*args,**kwargs)
            sys.path.append('concurrent-unrelated-library')
            return result
        self.ns['_hmb_environment_child']=append
        self.assertEqual(self.run_coordinator()['status'],'clean')
        self.ns['_hmb_environment_loaded']=lambda *args:'HMB loaded normally'
        self.assertTrue(self.run_coordinator()['cached'])
        self.assertEqual(len(self.calls),1)
        self.assertTrue(self.calls[0]['site_quarantined'])
        self.assertIn(str(self.site),sys.path)
        self.assertIn('concurrent-unrelated-library',sys.path)
    def test_cold_start_only_records_the_cache_after_audit(self):
        stamp = mock.Mock(wraps=self.ns['_hmb_environment_stamp'])
        self.ns['_hmb_environment_stamp'] = stamp
        self.assertEqual(self.run_coordinator()['status'], 'clean')
        self.assertEqual(stamp.call_count, 1)
        self.assertTrue(self.run_coordinator()['cached'])
        self.assertEqual(stamp.call_count, 2)
    def test_optional_runtime_marker_invalidates_the_clean_cache(self):
        self.run_coordinator()
        (self.root / '.hmb-tos-runtime-needed.json').write_text('{}', encoding='utf-8')
        self.assertFalse(self.run_coordinator().get('cached', False))
        self.assertEqual([r['operation'] for r in self.calls], ['audit', 'audit'])
    def test_only_a_clean_cold_load_requests_backup_cleanup(self):
        self.audit.update(committed_backups=True)
        self.assertEqual(self.run_coordinator()['status'], 'clean')
        self.assertTrue(self.run_coordinator()['cached'])
        self.assertEqual([r['operation'] for r in self.calls], ['audit', 'prune'])
        self.assertEqual(self.calls[1]['expected_fingerprint'], self.audit['inspected_fingerprint'])
    def test_changed_dependency_invalidates_cached_clean_without_mutating_loaded(self):
        self.run_coordinator()
        self.member.write_text('changed by explicit external update\n',encoding='utf-8')
        self.needed()
        self.ns['_hmb_environment_loaded']=lambda *args:'already loaded'
        self.assertEqual(self.run_coordinator()['reason'],'loaded_dependency')
        self.assertEqual([r['operation'] for r in self.calls],['audit','audit'])
    def test_changed_code_loaded_defers_without_audit(self):
        self.run_coordinator()
        self.file.write_text('# updated Override code\n',encoding='utf-8')
        self.ns['_hmb_environment_loaded']=lambda *args:'already loaded'
        result=self.run_coordinator()
        self.assertEqual(result['reason'],'loaded_hmb_code')
        self.assertEqual(len(self.calls),1)
    def test_repair_once_then_verified_clean_refresh(self):
        self.needed()
        self.audit.update(committed_backups=True)
        original=self.ns['_hmb_environment_child']
        def child(*args,**kwargs):
            result=original(*args,**kwargs)
            if args[2]['operation']=='repair':
                self.audit.update(status='clean',removal_paths=[])
            return result
        self.ns['_hmb_environment_child']=child
        self.assertEqual(self.run_coordinator()['removed_distributions'],['wrapt'])
        self.ns['_hmb_environment_loaded']=lambda *args:'HMB loaded'
        self.assertTrue(self.run_coordinator()['cached'])
        self.assertEqual([r['operation'] for r in self.calls],['audit','repair','audit'])
        self.assertEqual(self.calls[1]['expected_fingerprint'],'a'*64)
    def test_exact_legacy_reexposure_cannot_reuse_success_or_repeat_cleanup(self):
        self.needed()
        original=self.ns['_hmb_environment_child']
        def child(*args,**kwargs):
            result=original(*args,**kwargs)
            if args[2]['operation']=='repair':self.audit.update(status='clean',removal_paths=[])
            return result
        self.ns['_hmb_environment_child']=child
        self.assertEqual(self.run_coordinator()['status'],'repaired')
        self.needed()
        self.member.write_text('legacy exact audit fingerprint reexposed\n',encoding='utf-8')
        self.ns['_hmb_environment_loaded']=lambda *args:'HMB loaded'
        for _ in range(2):
            self.assertEqual(self.run_coordinator()['reason'],'reexposed_environment')
        self.assertEqual([r['operation'] for r in self.calls].count('repair'),1)
    def test_loaded_dependency_file_and_spec_guard(self):
        real=self.ns['_hmb_environment_loaded']
        exec(compile(ast.Module([next(n for n in NODES if isinstance(n,ast.FunctionDef) and n.name=='_hmb_environment_loaded')],[]),str(SOURCE),'exec'),self.ns)
        module=types.ModuleType('hmb_affected_fixture')
        module.__spec__=types.SimpleNamespace(origin=str(self.member))
        with mock.patch.dict(sys.modules,{'hmb_affected_fixture':module}):
            self.assertIn('affected',self.ns['_hmb_environment_loaded'](self.root,[self.member]))
            module.__file__=str(self.member)
            self.assertIn('affected',self.ns['_hmb_environment_loaded'](self.root,[self.member]))
        self.ns['_hmb_environment_loaded']=real
    def test_mapped_dll_or_unverified_query_preserves_dependency(self):
        self.needed()
        for value in (True,RuntimeError('unverified')):
            def mapped(paths):
                if isinstance(value,Exception):raise value
                return value
            self.ns['_hmb_environment_mapped_dlls']=mapped
            self.ns['_hmb_environment_state']().attempts.clear()
            self.assertEqual(self.run_coordinator()['reason'],'loaded_dependency')
        self.assertTrue(all(r['operation']=='audit' for r in self.calls))
        self.assertEqual(self.member.read_bytes(),self.before)
    def test_verified_rollback_is_pending_and_never_retried(self):
        self.needed()
        self.repair=dict(version=1,ok=False,status='rolled_back',rollback_verified=True)
        for _ in range(2):self.assertEqual(self.run_coordinator()['reason'],'verified_rollback')
        self.assertEqual([r['operation'] for r in self.calls].count('repair'),1)
        self.assertEqual(self.member.read_bytes(),self.before)
    def test_unverified_integrity_fails_closed_and_restores_path(self):
        for stage in ('audit','repair'):
            self.calls.clear()
            self.audit.update(status='clean',ok=True)
            self.ns['_hmb_environment_state']().attempts.clear()
            if stage=='audit':self.audit.update(status='integrity_unknown',ok=False)
            else:
                self.needed()
                self.repair=dict(version=1,ok=False,status='rolled_back',rollback_verified=False)
            with self.assertRaisesRegex(RuntimeError,'recovery'):
                self.run_coordinator()
            self.assertIn(str(self.site),sys.path)
    def test_removal_path_cannot_escape_venv(self):
        self.needed()
        self.audit['removal_paths']=[str(self.file)]
        with self.assertRaisesRegex(RuntimeError,'escaped'):self.run_coordinator()
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.member.read_bytes(),self.before)
    def test_cloud_only_startup_skips_legacy_tos_preparation(self):
        self.audit['needs_tos_runtime'] = True
        with mock.patch.object(threading, 'Thread') as background_thread:
            self.assertEqual(self.run_coordinator()['status'], 'clean')
            self.assertTrue(self.run_coordinator()['cached'])
            background_thread.assert_not_called()
        self.assertEqual([call['operation'] for call in self.calls], ['audit'])
        self.assertEqual(self.member.read_bytes(), self.before)
    def test_actual_private_child_protocol_and_job(self):
        # Source is fixed fixture code; no SDK, uv, network or filesystem writes.
        node=next(n for n in NODES if isinstance(n,ast.FunctionDef) and n.name=='_hmb_environment_child')
        exec(compile(ast.Module([node],[]),str(SOURCE),'exec'),self.ns)
        source='import json,sys,os; r=json.load(sys.stdin); print(json.dumps(dict(version=1,ok=True,status="clean",isolated=sys.flags.isolated,bytecode=sys.dont_write_bytecode,secret="HMB_FAKE_TOKEN" in os.environ)))'
        with mock.patch.dict(os.environ,{'HMB_FAKE_TOKEN':'fixture-only'}):
            result=self.ns['_hmb_environment_child'](Path(sys.executable),source,{'version':1},timeout=5)
        self.assertEqual(result['isolated'],1)
        self.assertTrue(result['bytecode'])
        self.assertFalse(result['secret'])
        with self.assertRaises(subprocess.TimeoutExpired):
            self.ns['_hmb_environment_child'](Path(sys.executable),'import time; time.sleep(30)',{},timeout=.1)
    def test_actual_mapped_dll_query_and_descendant_timeout_cleanup(self):
        if sys.platform!='win32':
            node=next(n for n in NODES if isinstance(n,ast.FunctionDef) and n.name=='_hmb_environment_mapped_dlls')
            exec(compile(ast.Module([node],[]),str(SOURCE),'exec'),self.ns)
            self.assertFalse(self.ns['_hmb_environment_mapped_dlls']([self.site/'fixture.dll']))
            return
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        filename=kernel.GetModuleFileNameW
        filename.argtypes,filename.restype=[wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD],wintypes.DWORD
        name=ctypes.create_unicode_buffer(32768)
        self.assertTrue(filename(kernel._handle,name,len(name)))
        node=next(n for n in NODES if isinstance(n,ast.FunctionDef) and n.name=='_hmb_environment_mapped_dlls')
        exec(compile(ast.Module([node],[]),str(SOURCE),'exec'),self.ns)
        self.assertTrue(self.ns['_hmb_environment_mapped_dlls']([Path(name.value)]))
        node=next(n for n in NODES if isinstance(n,ast.FunctionDef) and n.name=='_hmb_environment_child')
        exec(compile(ast.Module([node],[]),str(SOURCE),'exec'),self.ns)
        pidfile=self.root/'owned-child.pid'
        program='import subprocess,sys,time; p=subprocess.Popen([sys.executable,"-I","-B","-c","import time; time.sleep(30)"]); open('+repr(str(pidfile))+',"w").write(str(p.pid)); time.sleep(30)'
        with self.assertRaises(subprocess.TimeoutExpired):
            self.ns['_hmb_environment_child'](Path(sys.executable),program,{},timeout=.5)
        self.assertTrue(pidfile.is_file())
        pid=int(pidfile.read_text())
        open_process=kernel.OpenProcess
        open_process.argtypes,open_process.restype=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD],wintypes.HANDLE
        handle=open_process(0x100000,False,pid)
        if handle:
            wait=kernel.WaitForSingleObject
            wait.argtypes,wait.restype=[wintypes.HANDLE,wintypes.DWORD],wintypes.DWORD
            self.assertEqual(wait(handle,2000),0,'Only the helper-owned descendant must be stopped on timeout')
            close=kernel.CloseHandle;close.argtypes=[wintypes.HANDLE];close(handle)

class NativeEditorCoordinator(unittest.TestCase):
    """Only disposable Documents-like fixtures; no actual app bundle target."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='hmb-native-coordinator-')
        self.addCleanup(self.tmp.cleanup)
        self.documents=Path(self.tmp.name).resolve()/'Documents'
        local_environment = mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.documents.parent / "AppData/Local")})
        local_environment.start()
        self.addCleanup(local_environment.stop)
        self.root=self.documents/'GriptapeNodes/libraries/HMB_GP_Production'
        (self.root/'tools').mkdir(parents=True)
        (self.root/'resources/editor').mkdir(parents=True)
        self.file=self.root/'_hmb_library_bootstrap.py';self.file.write_text('# private source fixture\n','utf-8')
        self.manifest=self.root/'griptape-nodes-library.json'
        self.manifest.write_text(json.dumps(dict(name='HMB_GP_Production',advanced_library_path=self.file.name)),'utf-8')
        self.patcher=self.root/'tools/hmb_color_lut_native_header_patch.py';self.patcher.write_text('# fixed private CLI\n','utf-8')
        self.helper=self.root/'resources/editor/hmb-color-lut-native-header.js';self.helper.write_text('// private helper\n','utf-8')
        self.descriptor=self.root/'resources/editor/native-editor-patch.json'
        self.descriptor_value=dict(schema='hmb-native-editor-patch-release',version=1,source_profile='reviewed-stock',
            bundle_name='index-DEZU41rc.js',helper_path='resources/editor/hmb-color-lut-native-header.js',
            patcher_path='tools/hmb_color_lut_native_header_patch.py',candidate_sha256='a'*64)
        self.update_descriptor()
        constants={'_HMB_NATIVE_EDITOR_STATE_MODULE','_HMB_NATIVE_EDITOR_RESPONSE_LIMIT','_HMB_NATIVE_EDITOR_TIMEOUT_SECONDS',
            '_HMB_EDITOR_0130_OUTPUTS'}
        nodes=[n for n in TREE.body if isinstance(n,ast.FunctionDef) and
            (n.name.startswith('_hmb_native_editor_') or n.name in {'_hmb_coordinate_native_editor_update', '_hmb_private_desktop_resources'}) or
            isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in constants for t in n.targets)]
        self.ns=dict(Path=Path,Any=object,sys=sys,os=os,hashlib=hashlib,json=json,threading=threading,
            logging=logging,types=types,subprocess=subprocess,weakref=weakref,UUID=UUID,
            __file__=str(self.file),__name__='offline_native_coordinator',_LIBRARY_NAME='HMB_GP_Production')
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(SOURCE),'exec'),self.ns)
        self.ns['_HMB_NATIVE_EDITOR_STATE_MODULE']+='_'+self.root.parents[3].name.replace('-','_')
        self.addCleanup(lambda:sys.modules.pop(self.ns['_HMB_NATIVE_EDITOR_STATE_MODULE'],None))
        self.ns['_hmb_native_editor_documents_path']=lambda:self.documents
        if 'GRIPTAPE_NODES_EDITOR_DIST' in os.environ:
            previous_editor_dist = os.environ.pop('GRIPTAPE_NODES_EDITOR_DIST')
            self.addCleanup(os.environ.__setitem__, 'GRIPTAPE_NODES_EDITOR_DIST', previous_editor_dist)
        # Default worker identity models an already-matching editor. Individual
        # tests below exercise the real fingerprint reader and file races.
        self.runtime=('private/editor.js','e'*64,'a'*64)
        self.ns['_hmb_native_editor_runtime_fingerprint']=lambda:self.runtime
        self.ns['_hmb_environment_job']=lambda process:lambda:None
        class Owner:pass
        self.owner=Owner();self.engine=Owner()
        self.engine.library_manager=types.SimpleNamespace(is_worker=False,
            get_library_info_by_library_name=lambda name:types.SimpleNamespace(library_path=str(self.manifest)))
        self.data=types.SimpleNamespace(name='HMB_GP_Production')
        self.calls=[]
        self.response=self.reply('applied')
        def child(*args):
            self.calls.append(args)
            return deepcopy(self.response)
        self.ns['_hmb_native_editor_child']=child
        logging.disable(logging.CRITICAL)
        self.addCleanup(lambda:logging.disable(logging.NOTSET))
    def update_descriptor(self):
        for key,path in (('patcher',self.patcher),('helper',self.helper)):
            self.descriptor_value[key+'_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        self.descriptor.write_text(json.dumps(self.descriptor_value),'utf-8')
    def reply(self,status):
        success=status in {'current','applied'}
        return dict(schema='hmb-native-editor-git-override',version=1,status=status,reason='private_fixture',
            disk_ready=success,restart_required=True,renderer_verified=False,
            candidate_sha256='a'*64,source_profile='reviewed-stock')
    def run_coordinator(self,owner=None):
        return self.ns['_hmb_coordinate_native_editor_update'](owner or self.owner,self.engine,self.data)
    def settled(self,owner=None):
        owner=owner or self.owner
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            value=getattr(owner,'_hmb_native_editor_update_summary',{})
            if value.get('reason')!='native_update_check_running':return value
            time.sleep(.005)
        self.fail('Private native coordinator did not settle')
    def test_developer_checkout_never_spawns_or_opens_installed_support_sources(self):
        self.ns['__file__']=str(SOURCE)
        with mock.patch.object(Path,'read_bytes',side_effect=AssertionError('Support file must not be opened')):
            self.assertEqual(self.run_coordinator()['reason'],'not_installed_library')
        self.assertEqual(self.calls,[])
    def test_registered_owner_worker_and_library_identity_required(self):
        self.engine.library_manager.is_worker=True
        self.assertEqual(self.run_coordinator()['status'],'unsupported')
        self.engine.library_manager.is_worker=False
        self.engine.library_manager.get_library_info_by_library_name=lambda name:types.SimpleNamespace(library_path=str(self.root/'foreign.json'))
        self.assertEqual(self.run_coordinator()['reason'],'registered_library_path_changed')
        self.data.name='Foreign'
        self.assertEqual(self.run_coordinator()['reason'],'not_hmb_library')
        self.assertEqual(self.calls,[])
    def test_library_only_keeps_stock_widgets_without_scheduling_an_editor_write(self):
        (self.root / ".hmb-install-receipt.json").write_text(json.dumps({
            "schema": "hmb-install-receipt", "version": 1, "editor_integration": "LibraryOnly",
        }), encoding="utf-8")
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("Overlay should not be read")):
            result = self.run_coordinator()
        self.assertEqual(result["status"], "library_only")
        self.assertFalse(result["restart_required"])
        self.assertFalse(result["renderer_verified"])
        self.assertFalse(getattr(self.engine, "_hmb_basic_editor", False), "An install preference cannot classify a renderer")
        self.assertEqual(self.calls, [])
    def test_reviewed_adapter_is_integrity_checked_and_part_of_worker_identity(self):
        adapter=self.root/'tools/hmb_native_semantic_adapter.py'
        adapter.write_text('# private reviewed adapter\n','utf-8')
        self.descriptor_value['additional_profiles']=[dict(source_sha256='b'*64,candidate_sha256='c'*64,
            adapter_path='tools/hmb_native_semantic_adapter.py',adapter_sha256=hashlib.sha256(adapter.read_bytes()).hexdigest(),
            structural_fallback=False)]
        self.update_descriptor()
        value=self.run_coordinator();self.assertEqual(value['status'],'pending')
        self.assertEqual(self.settled()['status'],'applied')
        self.assertEqual(len(self.calls),1)
        self.assertIn('adapter:tools/hmb_native_semantic_adapter.py',dict(self.owner._hmb_native_editor_update_identity[1]))
        adapter.write_text('# changed untrusted adapter\n','utf-8')
        self.assertEqual(self.run_coordinator()['status'],'error')
        self.assertEqual(len(self.calls),1)
    def copy_release_support(self):
        adapter=self.root/'tools/hmb_native_semantic_adapter.py'
        for path in (self.patcher,self.helper,self.descriptor,self.file,self.manifest,adapter):
            path.write_bytes((ROOT/path.relative_to(self.root)).read_bytes())
        return json.loads(self.descriptor.read_bytes())
    def test_library_load_hook_launches_real_release_patcher_in_disposable_desktop(self):
        release=self.copy_release_support()
        self.assertEqual(len(release['additional_profiles'][0]['previous_candidate_sha256']),22)
        self.child_function()
        library=next(n for n in TREE.body if isinstance(n,ast.ClassDef) and n.name=='HMBProductionLibrary')
        hook=next(n for n in library.body if isinstance(n,ast.FunctionDef) and n.name=='before_library_nodes_loaded')
        exec(compile(ast.Module([hook],[]),str(SOURCE),'exec'),self.ns)
        self.engine.event_manager=object()
        # Stop at the separate deletion guard boundary after the actual update hook.
        self.ns.update(current_engine=lambda:self.engine,_REGISTRY_LOCK=threading.RLock(),
            _DeletionProtectionError=RuntimeError,
            _install_deletion_lifetime_gate=mock.Mock(side_effect=RuntimeError('fixture deletion guard')))
        with mock.patch.object(subprocess,'Popen',wraps=subprocess.Popen) as launch:
            with self.assertRaisesRegex(RuntimeError,'fixture deletion guard'):
                self.ns['before_library_nodes_loaded'](self.owner,self.data,object())
            result=self.settled()
        self.assertEqual(result['status'],'unsupported')
        self.assertEqual(result['reason_code'],'preflight_rejected')
        self.assertIn('entry HTML is missing',result['reason'])
        self.assertEqual(launch.call_args.args[0][-2:],[str(self.patcher),'--apply-git-override'])
        self.assertEqual(launch.call_args.kwargs['cwd'],str(self.root))
    def test_release_previous_candidate_count_uniqueness_and_integrity(self):
        release=self.copy_release_support()
        profile=release['additional_profiles'][0]
        original=profile['previous_candidate_sha256']
        oversized = original + [f'{index:064x}' for index in range(65-len(original))]
        for invalid in (oversized,original[:-1]+[original[0]],original[:-1]+['g'*64],
                original[:-1]+[profile['source_sha256']],original[:-1]+[profile['candidate_sha256']]):
            with self.subTest(rejected=invalid[-1],count=len(invalid)):
                self.descriptor.write_text(json.dumps(dict(release,additional_profiles=[
                    dict(profile,previous_candidate_sha256=invalid),*release['additional_profiles'][1:]])),'utf-8')
                with self.assertRaisesRegex(ValueError,'native_support_previous_profile_hash_invalid'):
                    self.ns['_hmb_native_editor_sources'](self.engine,self.data)
                self.assertEqual(self.run_coordinator()['status'],'error')
        self.descriptor.write_bytes((ROOT/'resources/editor/native-editor-patch.json').read_bytes())
        (self.root/'tools/hmb_native_semantic_adapter.py').write_bytes(b'# modified adapter')
        with self.assertRaisesRegex(ValueError,'native_support_adapter_hash_changed'):
            self.ns['_hmb_native_editor_sources'](self.engine,self.data)
        self.assertEqual(self.calls,[])
    def test_embedded_release_pairs_are_current_only_after_matching_cli_and_disk_readback(self):
        release=self.copy_release_support()
        adapter=runpy.run_path(str(ROOT/'tools/restore_rodong_local_editor.py'))
        prior_1330 = ('EDITOR_1330', '1e6bc81e2dc55e579f600918cec362b6368c3bc60c63680ab3b011615ea391bb',
                      '5467ff383d8e5b3ac4707c85f851b11aaafb5ce4f74b816dfc2a4bf1956b76eb')
        historical = (
            ('EDITOR_1300', '8932b633dd9f04902270c3f1e50c299907e4dd3be8700131a5d5822216272f82',
             'bc27031d06313630a55e9cc43bb8f1b0615c8b718e04a6bdde9c6a597d08bea1'),
            ('EDITOR_1302', 'ddcd0341857d505421a5581fc69245c79b2e2958213b9c6690fc621f45d80871',
             '9879cb6a0e3c066a98d3081ee341d1c5636f6c45af253fbdd65fea4cdcd89da7'),
            ('EDITOR_1303', '56a10f1ac1887a92d3bae05a4e2121fd6ea2c7ae85f2600bad53e63b642d1a46',
             '88a0815c6069a1b6a5632798c100344e7fd1fc9fd39e6a39ae56b333a6b366c5'),
            ('EDITOR_1320', 'b4dc654aa9752e0b0959fef3b0230ddd796154c36ba2062d4006d823e7f4ad17',
             '4b36014701d9992003a67fe3733ac73e63e970f0ac126bac27b6dd9b3eb59f5b'),
            ('EDITOR_1330', 'c084c496ea53bdb70698f3574efdc35da9eff5ae95def611336ae57dcccfa060',
             '4257346cc80ebb22fe5e574ba028e7265514e802c5926228ec902ffb6f081669'),
            ('EDITOR_1350', 'dd57be3215640ad416d9587bb8063b273b08c57b1fad93e77d01d017cd2d66b1',
             '05d9f4eb8b801bc5c6bd4de93005f56da818e795a8908da02788e72ef5053b6d'),
            ('EDITOR_1300', '0d5ca2be60e82e1bea1a59ad5a3b0db0a37e0a1aecb49cfb6a605d7a5683adfe',
             '6fc53a3572a3f725f1ca6cf07c91b3e134547f124bf1f4e3480962b0112045e0'),
            ('EDITOR_1300', '1668fea54a4b8ab31106f6ea87891e53c74784866f972696dd23a095a1486075',
             '8156d91830eb38ef53285727f964d4408a079c3d628671eeb769d76cfc6657a5'),
            ('EDITOR_1300', 'd9beceaf8dbc81c1fd34b86e5ac0d281d4e88904f1fcf1011a5e141c15f335f0',
             '36d5fbd500f0d4159b07eb588142165f8a6f5eb2fbad77e6b3d45909304c8220'),
            ('EDITOR_1302', '31935883f131412202fd6b2e191b2618883fd711ea503f28d6ba976e4dd0a0c5',
             '795b3b6d55b343b2b5a2af72bfda8e2a7e880757c12b3cfa552b9ddd0806bd10'),
            ('EDITOR_1302', '79f58dac94a054c8523bd37b0c83087e50181c2f9e6d60f5dcb0a4b3fd197d4e',
             'c0b1c5e7c6771e32f3a0c3f5fb6ec5ba5d0cefbfa47cd87f5046a97515ed617e'),
            ('EDITOR_1302', 'bcae081c61c81c1a2f733e54a16a54df3a15397e35a6982e457b7df130f65b08',
             '90d731f5af4dfdfbbee8059ff89569508ece7a871bb851167d8312a598d38f89'),
            ('EDITOR_1303', 'cdb27ab9adb86ef76a539c96a41f0d75c79e9b4193fa0d3ce499f6b4ee526476',
             'bd826fc10abcddb1390c297298f85d58b47b3ebe1aeddbde5b1393b064e8ab76'),
            ('EDITOR_1303', 'dc33d95cd85ecdcf017e694c08430c64c406cae32169b9878b7b5c3c647a5f7c',
             'aeced351c3963f0b1bd527366de30fc218eb5c87c3228f73cffa2537d83c508c'),
            ('EDITOR_1303', 'dffbbfe2b86b52d70a20e6b8be8cc22acf9507ec3430d7b2941e0e267a10c401',
             '61ddf32368d753bbaa2019fcf81ca9c9cd9e0c0b5b7c6d28536f17d81d4e454d'),
            ('EDITOR_1320', '93575f5f0fa36140bf3a12fed16abc9f93f7a0765e884404f24cf7ec9105bf0c',
             'c86b34d3815665e4d3c48a7ba84bf83eabaeaa5edcbc00a7bbf4067f1b74821f'),
            ('EDITOR_1320', '9f4711983caa6c89b0215d0523bcb78ef51521f9649be5c81bf9c8257dbd8d57',
             'c41e38d44f93eb3bc133a3f61b336d8de3c3f2764681b7a78f45644fa564e2a4'),
            ('EDITOR_1320', 'cf8746adc6098c5f1d3e8fe91754f4dadfdd3c6b9cc0e2259f6803004a6c3ef3',
             'd1576daa64a15a7e3574269c9d667237312d5c12fb4ac2e5f5ad2db4c58f5480'),
            ('EDITOR_1330', '2bbe2fb7d72ea7ef3b1fd56f9b91f565084399044701f7ef0072982aa670550c',
             '52005b1d42b28d2d2ff3012938a213393c8b1aa3a33919027be1c42e008cc158'),
            ('EDITOR_1330', '67d15ee4190f555fea1381acf758f79c4596b1577616765a729b449a7e87a2cf',
             '7376577159962a40c13d96f3017dd04ba9fa6f0734a0407c926daf5460243725'),
            ('EDITOR_1330', '8b1d00d15b67f9343f9e336edae478b020fbb8c6af431de43442226d43e599c0',
             '68c70c1f816fead9d091db861304f4222179c12c5366adfab0bcf016dd933d44'),
            ('EDITOR_1350', '068be9efab06169ff43e3a63917876154864dc94a02e0cbc76c7172b792f02fb',
             'e07450da8a0e046612d8970dc58f43f9bd10174ef1fa9723a102cd0d5337b3a8'),
            ('EDITOR_1350', '29f7616cea3e569116eb8724eed9d5ae8b1f946746292b57f15a0a1dda4bd291',
             'd67d688363d8f7b16e563882a0bbd8404e8604492118cfcffb5b01dd96019e9e'),
            ('EDITOR_1350', '90e6ce36b6beb80e9638b69395ce0a034df63e45871589dd017b54ff4b7f4a80',
             '38604c9412e17618460564f38996b97bd7ad3761e41fff01d5b4de1fe75c90a0'),
            ('EDITOR_1350', 'ba1797e10ad27249d6db4f59d318cb86ef703eccd5186ea3fadcefbaf062b4a0',
             'f1264c1d558e2f82db481f0ffbe4469839e1f469e0eaeb7bf51b1b39854c8f89'),
            ('EDITOR_1330', '00d3edcb6618a52077030ee29c60c0f7432ceeb1af4cd3ff4e58f23002eb0190',
             'e0f59be1748750f1ce09ce2ffe6ae4d3c6c30e7df49145335506daebd970c52e'),
            ('EDITOR_1350', '77ced54f4c63ea97f27268cca85e7b16b6f7e5f167c6cbbc1e494fe20855e7a6',
             '2e58a8a7cb3b3ccf145ef72b9674dbd07c8b66a3e5aec0ea6ab48aab9ffa6e36'),
            ('EDITOR_1300', '4d33e7af35a15d1ddf3e2a6a866a8a38dea35cd4e7e1ea288f70b41d1e97ece7',
             '264d321cc609569da6ee379bb5ec5421f8d477dee761ef00c7a5489058ef03ff'),
            ('EDITOR_1302', '40fa2980b40c1e33a8cc7c9cfbc1004604e67db16ba0a0672af1bc3759d3eaa3',
             '4eb3cefceb329fd00da278cc6f9129235a5904f912759ae03c5b27819c25b862'),
            ('EDITOR_1303', 'd56c71b816614e15afbc93f3b8a0adad728858c04020b270647dd0ddcf4c13ab',
             '70c5bbe168ef614eb5a048c3470236de3862f1541c69b7349ca2d5528bd5068f'),
            ('EDITOR_1320', 'bac213ed9a19d91cc5858e6c73ae6e99d4dbfdc7f20356dc894c59460ab6d92d',
             '6ac6fc46972d7868266589bd024db1794bc24d4e9997a515ba0372e2de09a954'),
            ('EDITOR_1320', '7e371d960aed78e9b3e48887cba91bed151020a26f944ad69e3dd452f30cbd7c',
             'efdecee94766f9f56cc0ba82ae0a59e863602cc91b15758b641ec7f4627ab60a'),
            prior_1330,
            ('EDITOR_1300', 'c4cf14d382c2e3a4aec68fc52c5de6663d18d0bd3c3d2134f88f5131c0ab07a9',
             'f33a4447356bc7dfd495075e2a18c062c56b8a3cbc3e94c440cb8b9cb4f1755a'),
            ('EDITOR_1302', '81ebe613efce50b66a90d7553ffbf9e2c3c42dbbfc0c3c7f263b0ab249980b03',
             '311be89fe9c504a54f121f212050280c94f1dbdabbf5f2756ebf6c29682b38e6'),
            ('EDITOR_1303', 'fc50ca36002a5a9236aa3d4895ab82c1efd0b1a2dcbb291ae996c1f3e1417299',
             '82077ecd496bcb4bb7fb49d5c4fb013819054a377dbf2463da2bd0545b91a3a5'),
            ('EDITOR_1320', '066816a83f936bc0c8945b63c90b931a873abaa3875c69bde49b08d4de1047f5',
             '8e2db249dd42a2428e77e8521390f435b5401cd8510ee61e8996066c647b0c4a'),
            ('EDITOR_1330', 'da9a8c9423bd49063f0c6fadd0dfc5483eedfd9d2ed2d8cbe8400017052365e7',
             '365b0f77090e8112d1696bfc66996162bb3a0ffc91bc7835f1f08de41869bae9'),
            ('EDITOR_1300', 'c71235a0557e28e9638dc560119026be038e9d1dadc433d2af2bd7d1efe09239',
             'ddc6acad08fc2f4284eaba8b41b95536f353100b8ef67e7f252d182f5f56ee4a'),
            ('EDITOR_1302', '4fabaaa5541ff52aa8596dbd76d796a1c08dbd133a1045d83130c9ac081dc986',
             '87f632fd83eeb2ac115fcd7aa605f267c6dca56306384b873915b644af1e2be0'),
            ('EDITOR_1303', 'b627d00959d56108167e155a40aea21b28aed6af115d48fbde7d2a07242eede1',
             '90ab5e1464e69c2bda2907c84846fb53dd2154fd7a632c29b44fddd6d7f21fc0'),
            ('EDITOR_1320', '79e53aa9d07cca95d01f9b072fa2e17c17d329014253a4c3a9d8095754071973',
             '7ce9b8f826bef9c1890048fd24ad4bcb2a4974300843b7cace9e0819512380b0'),
            ('EDITOR_1330', 'c76fc739e72da77f4efd968ad42aaf8d79b8384c11bc52cd541eb318d37e0614',
             '81c88f16114020ef76519c6f92b5fd9c5294619adb7db20516308c8736905666'),
            ('EDITOR_1350', 'a4bafb33be5b9b256a3e6460f5a8796a374b65b40249fbec06911eba7848a81e',
             'b33c9da4aa14ce435b8f263659fa58cbc1b381c3678c829fe1f58341fe6d596c'),
            ('EDITOR_1350', '9482bcc10c551ee09a55f28bb54bd03721a18cb4ae144bb0127fef88bc1979e2',
             '56e8a230c2499e3d6c6c7542f2708758bac5968afdae19c03180b21a95d30cf1'),
            ('EDITOR_1300', '1fa2403e5bee6cdac35d64e2347bc38f3e4979e86a0418414d2cb0fe3a930e0e',
             '4ad8b08cd96c1b702e81e5871f93baf8cc7f49714b110d13f2e626e1a41d99ac'),
            ('EDITOR_1302', 'e4eedab754ae860b8bf177eada4a97a3e770dce8263d1100d21f3243a935ae1f',
             'aaac7d8ac6bb5d26e43edea6be238f696c8ece0a48f0cb36d88d19e71652ff80'),
            ('EDITOR_1303', '22b80b8a314a7c9a62ce03526098b8cccc95bf27d965856f893a78683bd143a7',
             'b1337af85b2eba45e02ed4d9378ccf8b73323e059054236a76e8ea976e6d7793'),
            ('EDITOR_1320', '09e9182353e2d0ef0e32101841898e1d03b844dd15dc3a1a356884698694e90c',
             '37404f25fdd86dea9b54af4eb7cd4eb36927be187b3e8e4beb7503754f6795fe'),
            ('EDITOR_1330', '6f90cd517b6b7db936d1cd7ec09cfd2b52d927e3f2b25ced8ef1631262898646',
             '1eff7dce28489041fdfd995cbe1810cd3a361fa970c4c3f4318e4d5860db0ac5'),
            ('EDITOR_1350', 'e57a79e05a984699cb7bb8b170dcacb04a0fe8a272171f98bef01e9428002b74',
             '0d02268806589f550e867bf65659c8a0194db19b5b1474f97bd7cd16a4858e1a'),
            ('EDITOR_1350', '241b5a8e1625e3b06e7f6b1cb3d98d53dd2e07f286a4465386b66c846f558086',
             '8e90f9c0f221df8779b9b746751b24d40823637091c2ebdb0739685dd451dd47'),
            ('EDITOR_1350', 'c9ef58b33dfdd8b2da6cb1eea8cee88bf7be0aa385fca7be5813aa1b6a3c1082',
             'e052829d37a5275fa2752c736e6324e4bcd75a4763d1e9bc1ac0b7f9f5d739dc'),
            ('EDITOR_1350', 'dc5ca41d48ed861e34487b9d294658cdfb092ce183c57dd3822a5d63a3eb450c',
             '2a3dce07157ed8f534f9e6e1a6a988d5b3babd70df9284a4ff83b5b3237bdb7e'),
            ('EDITOR_1350', '9e22bd5692844729dd58ace07694e00c6e1e2c6f3b0abbb04d2679cd73d66c12',
             'b14bd4ebe92f533c976351582a64815077e957212301c5a4d912f4ce62efbcc4'),
            ('EDITOR_1360', '486b91c119fabfd56d700ed4865f521eba4c4d150267e1b7de123868a9230701',
             '07496ba13d0e8e6b0e6287542e4f8f366ef480d57ad3b9b6228b7cde23840730'),
            ('EDITOR_1360', '6be8485ae58a1a5e29f491b5fa06e286cac25891541724eb0dfa4abbdca3068f',
             '2d4b31551d82c0157d534470a663f1166bbbd756dfd67cffca9f9ff1ed663e3a'),
            ('EDITOR_1360', 'd5a435317c52f2eac0dfc1f080dbff7d7aa2d0eddf333c8b388d50243b77a6bd',
             'e8b066fa68b3103c891fc023def5c548c8dc208546b71446ca0a2ce159a9dcf0'),
            ('EDITOR_1360', '910d9eee0e57007eb4c35385ee4e87cc6cdb4f075f80bc2ae04fe930cb9edce1',
             'e9eea55f58f5e7fafd4a6a90a575c99487a55fe6404b9886ca3d0697e6620b45'),
            ('EDITOR_1360', 'ba597f222815ffce377f59a5072b4bbf0e539ccc9ee4799ac2a5720d75145676',
             'ce0c0778a2bef8af6a68faa66401ca352b390d3b06a8c6a21f0ed893eb577960'),
            ('EDITOR_1350', '37714038c6fa86bfda0c05896c1cd4af86742d6aa6790d8faa83bb75668e592e',
             '275eaeace74db9cea743f634d551f3d359d3d368ad397edbcd44996327ca7edc'),
            ('EDITOR_1360', '01ee374c6324867b6b126f41897e101c75e5b5da747544ffac4b54a385c17089',
             '1a3e0b3866eb53e6b57f603a0bedad09ad1e83481418b49f10f012a4faf93fac'),
            ('EDITOR_1350', 'ef3b6c2e44105724ee2888200350e86be54c4efa826b2d89be88edbfea01e17c',
             '3a858931ae824247f3edd7aa337ff645bbb23429aacc46315bce159545e53fd2'),
            ('EDITOR_1350', '832700757b3d34f42ee2f19ab8dd679d18e0a27cb78388bae056794f889fc665',
             '0c97d14ae0000595cc027216125fa68ec38bd5bd95f52a211a19ca87e5344baf'),
            ('EDITOR_1360', '82042edc8299fc2c35dd459a221e9f92dd24fe20dab22081019c981b3bcdeea3',
             'fc9df4be833cd9ebc61ded9d191b158a8312869689a8beb599591650005f1bbe'),
        )
        current_entry_sha256 = {
            'EDITOR_1360': '983400a3dea1093b133393409ad356c407bd59da5765b5a41881236588fb3314',
            'EDITOR_1350': 'b2e572b12e3d34632ce174db9d4bcea8ffab6c5997621c9bfe3c7b3fae23bdb5',
        }
        self.assertEqual(adapter['EDITOR_1360'].overlay_digest,
            '67226f0006e177ec2f32900efb981d214d1e9222f5d31628405cbf7efb9fff24')
        self.assertEqual(adapter['EDITOR_1350'].overlay_digest,
            'c44cc1d277fa93d4a7ce61f0d262db58e18d2f1468ed5fe7ba3d2799efcc0c79')
        expected = historical + tuple((name, entry, adapter[name].overlay_digest)
                                      for name, entry in current_entry_sha256.items())
        self.assertEqual(self.ns['_HMB_EDITOR_0130_OUTPUTS'],
            {(entry, overlay) for _, entry, overlay in expected})
        child=self.child_function()
        process=mock.Mock(returncode=0)
        process.poll.return_value=0
        assets=self.root/'griptape_nodes_editor_dist/editor/assets'
        with mock.patch.object(subprocess,'Popen',return_value=process):
            for name, entry, overlay in expected:
                profile=adapter[name]
                target=str(assets/f'index-hmb-rodong-{overlay[:16]}.js')
                disk=(target,entry,overlay)
                for status in ('applied','current'):
                    with self.subTest(profile=name,status=status):
                        self.ns['_hmb_native_editor_state']().jobs.clear()
                        self.runtime=(str(assets/profile.bundle),profile.entry_digest,profile.stock_digest) if status=='applied' else disk
                        reply=dict(self.reply(status),target=target,entry_candidate_sha256=entry,
                            candidate_sha256=overlay,source_profile='reviewed-adapter')
                        def receive(*,timeout):
                            self.runtime=disk
                            return json.dumps(reply).encode(),None
                        process.communicate.side_effect=receive
                        self.run_coordinator()
                        self.assertEqual(self.settled()['status'],status)
                self.ns['_hmb_native_editor_state']().jobs.clear()
                self.runtime=(target,'0'*64,overlay)
                process.communicate.side_effect=None
                process.communicate.return_value=json.dumps(reply).encode(),None
                self.run_coordinator()
                self.assertEqual(self.settled()['reason'],'native_editor_changed_during_update')
                with mock.patch.dict(self.ns,{'_hmb_private_desktop_resources':lambda:self.root}):
                    self.assertEqual(self.run_coordinator()['status'],'unsupported')
                    self.runtime=disk
                    self.assertEqual(self.run_coordinator()['status'],'current')
            old_pair=('2fa27383826cec99c81d4784643aa658d5ab797821cd7410ab84406540c7a586',
                '6520db2fe138c84b694edd0cc58d7c652b3080e614a6eed515dcef633b52732f')
            _, prior_entry, prior_overlay = prior_1330
            _, old_html, old_js = historical[5]
            self.assertEqual((entry,overlay),(current_entry_sha256['EDITOR_1350'],adapter['EDITOR_1350'].overlay_digest))
            for html,js in (old_pair,(old_pair[0],overlay),(entry,old_pair[1]),
                            (old_html,overlay),(entry,old_js),(entry,overlay[:-2]+'00'),
                            (prior_entry,overlay),(entry,prior_overlay)):
                self.runtime=(target,html,js)
                process.communicate.return_value=json.dumps(dict(reply,entry_candidate_sha256=html,candidate_sha256=js)).encode(),None
                with self.assertRaisesRegex(ValueError,'native_update_success_unverified'):
                    child(self.root,Path(sys.executable),release)
                with mock.patch.dict(self.ns,{'_hmb_private_desktop_resources':lambda:self.root}):
                    self.assertEqual(self.run_coordinator()['status'],'unsupported')
    def test_all_support_sources_required_and_integrity_checked(self):
        for path in (self.patcher,self.helper,self.descriptor):
            before=path.read_bytes();path.unlink()
            try:self.assertEqual(self.run_coordinator()['status'],'error')
            finally:path.write_bytes(before)
        for key,value in (('patcher_path','../foreign.py'),('helper_sha256','b'*64),('version',True),('candidate_sha256','invalid')):
            before=deepcopy(self.descriptor_value);self.descriptor_value[key]=value
            self.descriptor.write_text(json.dumps(self.descriptor_value),'utf-8')
            self.assertEqual(self.run_coordinator()['status'],'error')
            self.descriptor_value=before;self.update_descriptor()
        self.assertEqual(self.calls,[])
    def test_async_single_invocation_cached_result_and_engine_publication(self):
        entered=threading.Event();release=threading.Event()
        def child(*args):
            self.calls.append(args);entered.set();self.assertTrue(release.wait(2));return self.reply('applied')
        self.ns['_hmb_native_editor_child']=child
        initial=self.run_coordinator();self.assertEqual(initial['status'],'pending')
        self.assertTrue(entered.wait(1));self.assertTrue(self.run_coordinator()['cached'])
        self.assertEqual(len(self.calls),1);release.set()
        final=self.settled();self.assertEqual(final['status'],'applied')
        self.assertFalse(final['renderer_verified']);self.assertTrue(final['restart_required'])
        self.assertEqual(self.engine._hmb_native_editor_update_summary,final)
        self.assertTrue(self.run_coordinator()['cached']);self.assertEqual(len(self.calls),1)
    def test_each_typed_child_status_is_retained_without_claiming_renderer_ready(self):
        for status in ('current','applied','pending','unsupported','error'):
            self.ns['_hmb_native_editor_state']().jobs.clear();self.response=self.reply(status)
            self.run_coordinator();value=self.settled()
            self.assertEqual(value['status'],status);self.assertFalse(value['renderer_verified'])
    def test_current_at_cold_start_does_not_warn_or_require_a_restart_loop(self):
        self.response=self.reply('current');done=threading.Event()
        logger=types.SimpleNamespace(info=mock.Mock(side_effect=lambda *a:done.set()),warning=mock.Mock())
        with mock.patch.object(logging,'getLogger',return_value=logger):
            self.run_coordinator();self.assertTrue(done.wait(2))
        logger.warning.assert_not_called();self.assertEqual(logger.info.call_count,1)
        self.assertEqual(self.settled()['status'],'current')
    def test_timeout_or_start_failure_is_explicit_and_not_repeated(self):
        def timeout(*args):raise subprocess.TimeoutExpired('fixed updater',20)
        self.ns['_hmb_native_editor_child']=timeout
        self.run_coordinator();self.assertEqual(self.settled()['reason'],'native_update_timeout')
        self.assertTrue(self.run_coordinator()['cached'])
        self.ns['_hmb_native_editor_state']().jobs.clear()
        with mock.patch.object(threading.Thread,'start',side_effect=RuntimeError('private launch unavailable')):
            self.assertIn('native_update_start_failed',self.run_coordinator()['reason'])
    def test_invalidated_support_clears_previous_engine_disk_ready(self):
        self.run_coordinator();self.assertTrue(self.settled()['disk_ready'])
        self.helper.write_text('explicitly changed private source','utf-8')
        self.assertEqual(self.run_coordinator()['status'],'error')
        self.assertFalse(self.engine._hmb_native_editor_update_summary['disk_ready'])
        self.assertEqual(len(self.calls),1)
    def test_changed_active_editor_invalidates_success_and_starts_fresh_check(self):
        self.run_coordinator();self.assertTrue(self.settled()['disk_ready'])
        self.runtime=('private/new-editor.js','f'*64,'b'*64)
        self.response=self.reply('unsupported')
        self.run_coordinator();self.assertEqual(self.settled()['status'],'unsupported')
        self.assertFalse(self.engine._hmb_native_editor_update_summary['disk_ready'])
        self.assertEqual(len(self.calls),2)
    def test_editor_changed_during_child_cannot_publish_success(self):
        def child(*args):
            self.calls.append(args)
            self.runtime=('private/new-editor.js','f'*64,'b'*64)
            return self.reply('applied')
        self.ns['_hmb_native_editor_child']=child
        self.run_coordinator();value=self.settled()
        self.assertEqual(value['reason'],'native_editor_changed_during_update')
        self.assertFalse(value['disk_ready']);self.assertFalse(value['renderer_verified'])
    def test_applied_candidate_changes_only_bundle_hash_and_can_publish(self):
        self.runtime=('private/editor.js','e'*64,'b'*64)
        def child(*args):
            self.calls.append(args)
            self.runtime=('private/editor.js','e'*64,'a'*64)
            return self.reply('applied')
        self.ns['_hmb_native_editor_child']=child
        self.run_coordinator();self.assertEqual(self.settled()['status'],'applied')
        # The vendor restores the exact original bytes in the same process.
        # The previous successful application must not be reused for them.
        self.runtime=('private/editor.js','e'*64,'b'*64)
        self.run_coordinator();self.assertEqual(self.settled()['status'],'applied')
        self.assertEqual(len(self.calls),2)
    def test_runtime_fingerprint_uses_active_entry_and_rejects_ambiguous_or_changing_html(self):
        node=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='_hmb_native_editor_runtime_fingerprint')
        exec(compile(ast.Module([node],[]),str(SOURCE),'exec'),self.ns)
        root=self.root/'local/ai.griptape.nodes.desktop/current/resources/editor-bundle'
        assets=root/'assets';assets.mkdir(parents=True)
        first=assets/'index-first.js';second=assets/'index-second.js'
        first.write_text('first private bytes');second.write_text('second private bytes')
        html=root/'index-editor.html';html.write_text('<script src="./assets/index-first.js"></script>')
        with mock.patch.dict(os.environ,{'LOCALAPPDATA':str(self.root/'local')}):
            fingerprint=self.ns['_hmb_native_editor_runtime_fingerprint']()
            self.assertEqual(Path(fingerprint[0]),first)
            first.write_text('changed private bytes')
            self.assertNotEqual(fingerprint,self.ns['_hmb_native_editor_runtime_fingerprint']())
            html.write_text('<script src="./assets/index-second.js"></script>')
            self.assertEqual(Path(self.ns['_hmb_native_editor_runtime_fingerprint']()[0]),second)
            original_read=Path.read_bytes
            def change_entry_after_bundle(path):
                data=original_read(path)
                if path==second:html.write_text('<script src="./assets/index-first.js"></script>')
                return data
            with mock.patch.object(Path,'read_bytes',change_entry_after_bundle):
                with self.assertRaisesRegex(ValueError,'entry_changed'):
                    self.ns['_hmb_native_editor_runtime_fingerprint']()
            html.write_text('<script src="./assets/index-first.js"></script><script src="./assets/index-second.js"></script>')
            with self.assertRaisesRegex(ValueError,'ambiguous'):
                self.ns['_hmb_native_editor_runtime_fingerprint']()

    def test_stock_identity_matches_wheel_entry_and_bundle_on_new_desktop(self):
        import base64
        vendor = self.root / "official-desktop"
        packages = vendor / "resources/engine-bundle/python/Lib/site-packages"
        editor = packages / "griptape_nodes_editor_dist/editor"
        bundle = editor / "assets/index-new-build.js"
        entry = editor / "index-editor.html"
        bundle.parent.mkdir(parents=True)
        bundle.write_bytes(b"stock JS fixture")
        entry.write_bytes(b'<script src="./assets/index-new-build.js"></script>')
        record = packages / "griptape_nodes_editor_dist-9.9.9.dist-info/RECORD"
        record.parent.mkdir()
        def wheel_entry(path):
            data = path.read_bytes()
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
            return f"{path.relative_to(packages).as_posix()},sha256={digest},{len(data)}\n"
        rows = wheel_entry(entry) + wheel_entry(bundle)
        record.write_text(rows, encoding="utf-8")
        check = self.ns['_hmb_native_editor_is_packaged_stock']
        runtime = (str(bundle), *(hashlib.sha256(path.read_bytes()).hexdigest() for path in (entry, bundle)))
        self.assertTrue(check(runtime, vendor))
        self.assertFalse(check((str(bundle), "0"*64, runtime[2]), vendor))
        self.assertFalse(check((str(bundle), runtime[1], "0"*64), vendor))
        record.write_text(rows + wheel_entry(entry), encoding="utf-8")
        self.assertFalse(check(runtime, vendor))
        record.unlink()
        self.assertFalse(check(runtime, vendor))

    def test_new_host_python_identifies_stock_without_starting_an_overlay_update(self):
        local = self.documents.parent / "local"
        vendor = local / "ai.griptape.nodes.desktop/current"
        python = vendor / "resources/engine-bundle/python/python.exe"
        python.parent.mkdir(parents=True)
        python.touch()
        with (mock.patch.dict(os.environ, {"LOCALAPPDATA": str(local)}),
              mock.patch.object(sys, "executable", str(python)),
              mock.patch.object(sys, "version_info", (3, 13)),
              mock.patch.dict(self.ns, {"_hmb_native_editor_is_packaged_stock": lambda *args: True})):
            result = self.run_coordinator()
            self.assertTrue(self.engine._hmb_basic_editor)
            self.assertEqual(result["reason"], "native_editor_updater_requires_python_312")
            self.assertEqual(self.calls, [])
            with mock.patch.dict(self.ns, {"_hmb_native_editor_is_packaged_stock": lambda *args: False}):
                self.run_coordinator()
            self.assertTrue(self.engine._hmb_basic_editor, "An on-disk update cannot switch the running renderer")

            del self.engine._hmb_basic_editor
            self.ns["__file__"] = str(SOURCE)
            self.assertEqual(self.run_coordinator()["reason"], "not_installed_library")
            self.assertTrue(self.engine._hmb_basic_editor)
            self.assertEqual(self.calls, [])

    def test_external_editor_override_uses_its_own_hashes_and_never_patches_vendor(self):
        node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef)
                    and n.name == '_hmb_native_editor_runtime_fingerprint')
        exec(compile(ast.Module([node], []), str(SOURCE), 'exec'), self.ns)
        dist = self.root / 'approved-dist'
        editor = dist / 'editor'
        assets = editor / 'assets'
        assets.mkdir(parents=True)
        (dist / 'local-parent').mkdir()
        bundle = assets / 'index-reviewed.js'
        bundle.write_bytes(b'reviewed overlay fixture')
        entry = editor / 'index-editor.html'
        entry.write_bytes(b'<script src="./assets/index-reviewed.js"></script>')
        reviewed = tuple(hashlib.sha256(path.read_bytes()).hexdigest() for path in (entry, bundle))
        self.ns['_HMB_EDITOR_0130_OUTPUTS'] = {reviewed}
        with mock.patch.dict(os.environ, {'GRIPTAPE_NODES_EDITOR_DIST': str(dist)}):
            self.assertEqual(self.ns['_hmb_native_editor_runtime_fingerprint'](), (str(bundle), *reviewed))
            result = self.run_coordinator()
            self.assertEqual(result['reason'], 'reviewed_external_editor')
            self.assertTrue(result['disk_ready'])
            self.assertFalse(result['renderer_verified'])
            bundle.write_bytes(b'unknown external overlay fixture')
            result = self.run_coordinator()
            self.assertEqual(result['reason'], 'external_editor_requires_repair')
            self.assertFalse(result['disk_ready'])
            (dist / 'local-parent').rmdir()
            result = self.run_coordinator()
            self.assertEqual(result['reason'], 'external_editor_distribution_incomplete')
        self.assertFalse(self.calls)
    def test_late_old_generation_cannot_replace_new_engine_status(self):
        entered=threading.Event();release=threading.Event();old_owner=self.owner
        def child(*args):
            self.calls.append(args)
            if len(self.calls)==1:entered.set();self.assertTrue(release.wait(2));return self.reply('pending')
            return self.reply('applied')
        self.ns['_hmb_native_editor_child']=child
        self.run_coordinator();self.assertTrue(entered.wait(1))
        self.file.write_text('# new exact private generation\n','utf-8')
        self.owner=type(old_owner)();self.run_coordinator();self.assertEqual(self.settled()['status'],'applied')
        release.set();self.assertEqual(self.settled(old_owner)['status'],'pending')
        self.assertEqual(self.engine._hmb_native_editor_update_summary['status'],'applied')
        self.assertEqual(len(self.calls),2)
    def child_function(self):
        node=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='_hmb_native_editor_child')
        exec(compile(ast.Module([node],[]),str(SOURCE),'exec'),self.ns)
        return self.ns['_hmb_native_editor_child']
    def test_cli_command_isolated_environment_and_bounded_json_contract(self):
        calls=[];response=self.reply('applied');test=self
        class Process:
            returncode=0
            def communicate(self,*,timeout):test.assertEqual(timeout,20);return json.dumps(response).encode(),None
            def poll(self):return 0
        def popen(command,**kwargs):calls.append((command,kwargs));return Process()
        child=self.child_function()
        with mock.patch.object(subprocess,'Popen',side_effect=popen),mock.patch.dict(os.environ,{'API_KEY':'private-secret','HMB_FAKE_TOKEN':'fixture-secret'}):
            self.assertEqual(child(self.root,Path(sys.executable),self.descriptor_value),response)
        command,kwargs=calls[0]
        self.assertEqual(command,[str(Path(sys.executable)),'-I','-B',str(self.patcher),'--apply-git-override'])
        self.assertNotIn('API_KEY',kwargs['env']);self.assertNotIn('HMB_FAKE_TOKEN',kwargs['env'])
        self.assertIs(kwargs['close_fds'],True);self.assertEqual(kwargs['cwd'],str(self.root))
    def test_additional_reviewed_candidate_is_accepted_without_matching_editor_version(self):
        self.descriptor_value['additional_profiles']=[dict(source_sha256='b'*64,candidate_sha256='c'*64,
            adapter_path='tools/hmb_native_semantic_adapter.py',adapter_sha256='d'*64,structural_fallback=False)]
        response=self.reply('applied');response.update(candidate_sha256='c'*64,source_profile='reviewed-adapter')
        class Process:
            returncode=0
            def communicate(self,*,timeout):return json.dumps(response).encode(),None
            def poll(self):return 0
        with mock.patch.object(subprocess,'Popen',return_value=Process()):
            self.assertEqual(self.child_function()(self.root,Path(sys.executable),self.descriptor_value),response)
    def test_malformed_or_false_ready_child_replies_are_errors(self):
        child=self.child_function();payload=self.reply('applied');code=0
        class Process:
            @property
            def returncode(self):return code
            def communicate(self,*,timeout):return json.dumps(payload).encode(),None
            def poll(self):return code
        with mock.patch.object(subprocess,'Popen',return_value=Process()):
            for key,value in (('schema','foreign'),('version',True),('renderer_verified',True),('disk_ready','true'),
                    ('candidate_sha256','b'*64),('restart_required',False),('status','unknown')):
                payload=self.reply('applied');payload[key]=value
                with self.assertRaises(ValueError):child(self.root,Path(sys.executable),self.descriptor_value)
            payload=self.reply('current');code=1
            with self.assertRaises(ValueError):child(self.root,Path(sys.executable),self.descriptor_value)
            code=0;payload=self.reply('pending');payload['disk_ready']=True
            with self.assertRaises(ValueError):child(self.root,Path(sys.executable),self.descriptor_value)
    def test_real_isolated_child_cli_uses_private_fixture_only(self):
        self.patcher.write_text('import json,os,sys\nprint(json.dumps(dict(schema="hmb-native-editor-git-override",version=1,status="current",reason="private_fixture",disk_ready=True,restart_required=True,renderer_verified=False,source_profile="reviewed-stock",candidate_sha256="a"*64,isolated=sys.flags.isolated,bytecode=sys.dont_write_bytecode,secret="HMB_FAKE_TOKEN" in os.environ)))\n','utf-8')
        child=self.child_function()
        with mock.patch.dict(os.environ,{'HMB_FAKE_TOKEN':'fixture-only'}):
            result=child(self.root,Path(sys.executable),self.descriptor_value)
        self.assertEqual(result['isolated'],1);self.assertTrue(result['bytecode']);self.assertFalse(result['secret'])
        self.assertEqual(self.calls,[])
    def test_pending_same_pin_is_once_per_process_and_retries_after_cold_process_start(self):
        program=r'''
import ast,hashlib,json,logging,os,sys,threading,time,types,weakref
from pathlib import Path
from uuid import UUID
source,folder,documents=map(Path,sys.argv[1:])
tree=ast.parse(source.read_text('utf-8'))
names={'_HMB_NATIVE_EDITOR_STATE_MODULE','_HMB_NATIVE_EDITOR_RESPONSE_LIMIT','_HMB_NATIVE_EDITOR_TIMEOUT_SECONDS',
    '_HMB_EDITOR_0130_OUTPUTS'}
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and (n.name.startswith('_hmb_native_editor_') or n.name in {'_hmb_coordinate_native_editor_update', '_hmb_private_desktop_resources'}) or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets)]
scope=dict(Path=Path,Any=object,sys=sys,os=os,hashlib=hashlib,json=json,threading=threading,logging=logging,types=types,weakref=weakref,UUID=UUID,__file__=str(folder/'_hmb_library_bootstrap.py'),__name__='private_process_fixture',_LIBRARY_NAME='HMB_GP_Production')
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),'exec'),scope)
scope['_hmb_native_editor_documents_path']=lambda:documents
scope['_hmb_native_editor_runtime_fingerprint']=lambda:('private/editor.js','e'*64,'a'*64)
calls=[]
def child(*args):
    calls.append(True)
    return scope['_hmb_native_editor_summary']('pending','private_fixture_lock',restart_required=True)
scope['_hmb_native_editor_child']=child
class Owner:pass
owner,engine=Owner(),Owner()
engine.library_manager=types.SimpleNamespace(is_worker=False,get_library_info_by_library_name=lambda name:types.SimpleNamespace(library_path=str(folder/'griptape-nodes-library.json')))
logging.disable(logging.CRITICAL)
scope['_hmb_coordinate_native_editor_update'](owner,engine,types.SimpleNamespace(name='HMB_GP_Production'))
end=time.monotonic()+3
while time.monotonic()<end and owner._hmb_native_editor_update_summary['reason']=='native_update_check_running':time.sleep(.005)
again=scope['_hmb_coordinate_native_editor_update'](owner,engine,types.SimpleNamespace(name='HMB_GP_Production'))
assert again['cached'] and len(calls)==1 and again['reason']=='private_fixture_lock'
identity=next(iter(scope['_hmb_native_editor_state']().jobs))
print(json.dumps(dict(calls=len(calls),identity=repr(identity),status=again['status'])))
'''
        records=[]
        for _ in range(2):
            completed=subprocess.run([sys.executable,'-I','-B','-c',program,str(SOURCE),str(self.root),str(self.documents)],
                capture_output=True,text=True,timeout=10,check=True)
            records.append(json.loads(completed.stdout))
        self.assertEqual(records[0],records[1])
        self.assertEqual(records[0]['calls'],1)


if __name__=='__main__': unittest.main(verbosity=2)
