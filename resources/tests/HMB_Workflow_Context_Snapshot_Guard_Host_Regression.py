"""Private installed SDK: refuse racing snapshots, then save/reopen/add nodes.

No original workflow, desktop, Provider, Broker or render is touched. The native
load/serialization handlers remain real; barriers only expose the proven race.
"""
from __future__ import annotations
import argparse
import asyncio
import base64
from contextlib import ExitStack
import contextvars
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import traceback
from unittest import mock
import weakref

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"resources/tests")]
import HMB_Seedance_Execution_Mode_Host_Regression as harness


def snapshot(engine):
    context=engine.context_manager
    workflow = engine.current_workflow_or_none() if hasattr(engine, "current_workflow_or_none") else None
    stack = workflow.context if workflow is not None else (context._workflow_stack[-1] if context.has_current_workflow() else None)
    parents = workflow.nodes.name_to_parent_flow_name if workflow is not None else getattr(engine.node_manager, "_name_to_parent_flow_name", {})
    return {"workflow":context.get_current_workflow_name() if context.has_current_workflow() else None,
        "flow":context.get_current_flow().name if context.has_current_flow() else None,
        "flows": (int(context.has_current_flow()) if workflow is not None
                  else len(stack._flow_stack) if stack is not None else 0),
        "nodes":tuple(sorted(parents))}


async def settle():
    # SDK post hooks are detached; give release notifications their own turns.
    for _ in range(8):await asyncio.sleep(.01)


async def exercise(engine,_phase,out):
    t=importlib.import_module("HMBSeedanceGeneration")
    images=importlib.import_module("HMBImageAssetLibrary")
    finishes=importlib.import_module("HMBFinishLookLibrary")
    luts=importlib.import_module("HMBColorLUTLibrary")
    routing=importlib.import_module("_hmb_shot_routing")
    bootstrap=importlib.import_module("_hmb_library_bootstrap")
    migration=importlib.import_module("_hmb_workflow_migration")
    from griptape_nodes.node_library.library_registry import LibraryRegistry
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.workflow_events import RunWorkflowWithCurrentStateRequest,SaveWorkflowFileFromSerializedFlowRequest
    schema=harness.register(engine,{"HMBSeedanceGeneration":t,"HMBImageAssetLibrary":images,
        "HMBFinishLookLibrary":finishes,"HMBColorLUTLibrary":luts,
        "HMBVideoPickerLibrary":importlib.import_module("HMBVideoPickerLibrary")})
    library=LibraryRegistry.get_library_for_node_type(node_type="HMBSeedanceGeneration",specific_library_name=schema.name)
    engine.event_manager.initialize_queue()
    registration=bootstrap._Registration(engine,engine.event_manager)
    class Owner:pass
    owner=Owner();registration.owners[owner]=weakref.ref(library)
    manager=engine.event_manager
    gate, deletion = bootstrap._install_deletion_lifetime_gate(engine, manager)
    deletion.install_reentrant_barrier(engine)
    deletion.install_handler_barrier(engine)
    registration.deletion_protection = gate
    registration.deletion_handlers = deletion.install_request_handlers(engine, registration)
    gate.callback = deletion.guard_request
    gate.ready = True
    manager.add_pre_dispatch_hook(registration.hook)
    for kind in bootstrap._LOAD_TYPES:
        manager.add_post_dispatch_hook(kind,registration.load_post_hook);registration.load_post_types.append(kind)
    for kind in bootstrap._SERIALIZE_TYPES:
        manager.add_post_dispatch_hook(kind,registration.snapshot_post_hook);registration.snapshot_post_types.append(kind)
    try:
        with ExitStack() as guards:
            guards.enter_context(mock.patch.object(registration,"start_web_worker",lambda:None))
            guards.enter_context(mock.patch.object(migration,"schedule_loaded_flow_migrations",lambda *a:None))
            for name in ("schedule_post_registration_reconcile","schedule_post_hydration_reconcile"):
                guards.enter_context(mock.patch.object(routing,name,lambda *a,**k:False))
            guards.enter_context(mock.patch.object(t._HMBAIBrokerBridge,"_request_json",harness.deny))
            guards.enter_context(mock.patch.object(t.HMBSeedanceGeneration,"_process_generation",harness.deny))
            private_root = Path(guards.enter_context(tempfile.TemporaryDirectory(dir=out))).resolve()
            project_root = private_root / "projects"
            guards.enter_context(mock.patch.object(images, "DEFAULT_PROJECTS_ROOT", project_root))
            guards.enter_context(mock.patch.object(images, "_ASSET_CATALOG_INDEX_ROOT", private_root / "index"))
            project = project_root / "WorkflowCatalog" / "Ai_Ct_image"
            metadata = project / ".json"
            metadata.mkdir(parents=True, exist_ok=True)
            (project / "Hero.png").write_bytes(base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4////fwAJ+wP9KobjigAAAABJRU5ErkJggg=="))
            manifest = metadata / "hmb_image_assets.json"
            registry = {"schema": "hmb-image-assets", "version": 1, "project_cache_uid": "hmbpc1:" + "7" * 32,
                        "assets": [{"path": "Hero.png", "asset_id": "Hero", "image_name": "Before save"}]}
            manifest.write_text(json.dumps(registry), encoding="utf-8")
            key = "HMB_TRAY_PREPARE_UNTIL"
            baseline = snapshot(engine)
            sound = importlib.import_module("_hmb_sound")
            for hint in ("", "bad", "inf", "nan", "99", "161", "160"):
                probe_owner = object.__new__(bootstrap.HMBProductionLibrary)
                probe_library = mock.Mock()

                def resolve(name):
                    if name == "HMBAgentLibrary":
                        raise ImportError("unavailable")
                    return mock.Mock()

                probe_library.get_node_class.side_effect = resolve
                with (mock.patch.dict(bootstrap.os.environ, {key: hint}),
                      mock.patch.object(bootstrap, "monotonic", return_value=100),
                      mock.patch.object(sound, "start_sound_catalog_warmup"),
                      mock.patch("griptape.artifacts.TextArtifact.get_schema") as schema_loader):
                    probe_owner.after_library_nodes_loaded(schema, probe_library)
                    probe_owner.after_library_nodes_loaded(schema, probe_library)
                    assert key not in bootstrap.os.environ
                    assert schema_loader.call_count == int(hint == "160")
                    calls = [call.args[0] for call in probe_library.get_node_class.call_args_list]
                    assert calls.count("HMBImageAssetLibrary") == 1
                    if hint == "160":
                        assert len(calls) == len(set(calls)) == 8
                        assert {"HMBPromptLibrary", "HMBVideoPickerLibrary", "HMBAgentLibrary", "HMBAnalysisAgent"} <= set(calls)
                    else:
                        assert calls == ["HMBImageAssetLibrary"]
                    assert snapshot(engine) == baseline
            harness.record("tray_prepares_registered_classes_once_without_creating_nodes_or_changing_workflow")
            lifecycle = object.__new__(bootstrap.HMBProductionLibrary)
            lifecycle.after_library_nodes_loaded(schema, library)
            for _ in range(500):
                with images._SHARED_CATALOG_CACHE_LOCK:
                    warm_paths = [Path(item["path"]) for item in images._WARM_PROJECT_LIST.get("projects", [])]
                if project in warm_paths:
                    break
                await asyncio.sleep(.01)
            assert project in warm_paths and not images._catalog_index_path(project).is_file()
            harness.record("registered_desktop_sdk_discovers_projects_without_scanning_assets_before_first_node")
            ensured = harness.send(engine, EnsureWorkflowAndFlowRequest(flow_name="SnapshotGuardSDK"))
            if getattr(ensured, "open_workflow", None) is not None:
                guards.enter_context(engine.bind_workflow(engine.open_workflows.get(ensured.workflow_id)))
            flow_name = ensured.flow_name
            created=harness.send(engine,CreateNodeRequest(node_type="HMBImageAssetLibrary",specific_library_name=schema.name,
                node_name="Context Source",initial_setup=True,create_error_proxy_on_failure=False))
            source=engine.node_manager.get_node_by_name(created.node_name)
            source._hmb_initial_catalog_scan_pending=False
            authored = images._load_project_catalog(images.DEFAULT_PROJECTS_ROOT, source._current_state())
            authored = images._select_catalog_project(authored, project)
            authored["assets"][0].update(selected=True, selection_order=1)
            authored["shot_routing"]["shots"][0]["selected_source_uids"] = [authored["assets"][0]["source_uid"]]
            saved_shot = authored["shot_routing"]["shots"][0]["shot_uuid"]
            source._publish_state(authored, preserve_outputs=True)
            assert source._current_state()["shot_routing"]["shots"][0]["selected_source_uids"] == [authored["assets"][0]["source_uid"]]
            original=out/"synthetic-context-workflow.py"
            serialized=harness.send(engine,SerializeFlowToCommandsRequest(flow_name=flow_name)).serialized_flow_commands
            await harness.asend(engine,SaveWorkflowFileFromSerializedFlowRequest(serialized_flow_commands=serialized,
                file_name=original.stem,file_path=str(original),display_name="Private snapshot guard fixture"))
            await settle()
            assert not registration.snapshot_requests
            registry["assets"][0]["image_name"] = "New registration after saving"
            manifest.write_text(json.dumps(registry), encoding="utf-8")
            if hasattr(engine, "close_workflow"):
                from griptape_nodes.retained_mode.engine import NO_WORKFLOW
                from griptape_nodes.retained_mode.events.context_events import CloseWorkflowRequest
                await harness.asend(engine, CloseWorkflowRequest(workflow_id=engine.current_workflow().workflow_id))
                guards.enter_context(engine.bind_workflow(NO_WORKFLOW))
            else:
                await harness.asend(engine, deletion.HMBPrepareWorkflowTransitionRequest())

            # Reproduce the saved-file Node scope where an external snapshot
            # previously could enter and steal the loader's shared Flow scope.
            entered=threading.Event();finished=threading.Event();results=[]
            loader_thread=threading.get_ident();captured=contextvars.copy_context()
            node_hook = "node" if hasattr(engine, "bind_workflow") else "push_node"
            original_push_node = getattr(engine.context_manager, node_hook)
            fired = False
            loading_workflow = None
            worker_errors = []
            def push_node(node):
                nonlocal fired, loading_workflow
                result=original_push_node(node)
                file_scope=any(frame.filename=="<string>" for frame in traceback.extract_stack())
                if not fired and threading.get_ident()==loader_thread and file_scope:
                    if hasattr(engine, "bind_workflow"):
                        loading_workflow = engine.current_workflow()
                    fired=True;entered.set();assert finished.wait(15),"External snapshot did not finish"
                return result
            never_written=out/"must-not-write-while-loading.py"
            def check_conflict():
                before = snapshot(engine)
                result = engine.handle_request(SerializeFlowToCommandsRequest(flow_name=flow_name, broadcast_result=False))
                save_result = engine.handle_request(SaveWorkflowFileFromSerializedFlowRequest(
                    serialized_flow_commands=serialized, file_name=never_written.stem,
                    file_path=str(never_written), display_name="Must refuse", broadcast_result=False))
                results.append((result.succeeded(), save_result.succeeded(), before == snapshot(engine)))
                assert not result.succeeded() and not save_result.succeeded()
                assert "not queued" in str(result.result_details), result.result_details
            def external_snapshot():
                try:
                    assert entered.wait(15)
                    with ExitStack() as caller:
                        if loading_workflow is not None:
                            caller.enter_context(engine.bind_workflow(loading_workflow))
                        check_conflict()
                except BaseException as error:
                    worker_errors.append(error)
                finally:finished.set()
            worker=threading.Thread(target=captured.run,args=(external_snapshot,))
            worker.start()
            with mock.patch.object(engine.context_manager, node_hook, push_node):
                loaded=await engine.ahandle_request(RunWorkflowWithCurrentStateRequest(file_path=str(original),broadcast_result=False))
            worker.join(20);assert not worker.is_alive()
            if worker_errors:
                raise worker_errors[0]
            assert loaded.succeeded(),str(loaded.result_details)
            if getattr(loaded, "open_workflow", None) is not None:
                guards.enter_context(engine.bind_workflow(engine.open_workflows.get(loaded.workflow_id)))
            await settle()
            assert results==[(False,False,True)] and not never_written.exists()
            assert snapshot(engine)["flows"]==1 and not registration.load_requests
            harness.record("load_then_external_serialize_and_save_refused_without_scope_or_file_change")

            source=engine.node_manager.get_node_by_name("Context Source")
            source._hmb_initial_catalog_scan_pending=False
            for _ in range(500):
                source._consume_pending_catalog_scan_result()
                restored = source._current_state()
                if restored["assets"] and not restored.get("scan_busy"):
                    break
                await asyncio.sleep(.01)
            assert restored["assets"] and restored["assets"][0]["image_name"] == "Before save", restored.get("error")
            assert restored["shot_routing"]["shots"][0]["shot_uuid"] == saved_shot
            assert restored["shot_routing"]["shots"][0]["selected_source_uids"] == [authored["assets"][0]["source_uid"]]
            harness.record("native_workflow_file_open_keeps_session_catalog_preserving_shot_and_membership")
            refreshed = images._load_project_catalog(project_root, restored, use_shared_cache=False)
            assert refreshed["assets"][0]["image_name"] == "New registration after saving"
            assert refreshed["shot_routing"]["shots"][0]["shot_uuid"] == saved_shot
            assert refreshed["shot_routing"]["shots"][0]["selected_source_uids"] == [authored["assets"][0]["source_uid"]]
            harness.record("explicit_refresh_adopts_registry_edit_preserving_shot_and_membership")
            ready=threading.Event();release=threading.Event();first_results=[]
            original_getter=source._get_raw_parameter_value;paused=False
            def pause_serializer(name):
                nonlocal paused
                if not paused and threading.get_ident()!=loader_thread:
                    paused=True;ready.set();assert release.wait(20)
                return original_getter(name)
            captured=contextvars.copy_context()
            def first_serialize():
                first_results.append(engine.handle_request(SerializeFlowToCommandsRequest(flow_name=flow_name,broadcast_result=False)))
            active=threading.Thread(target=captured.run,args=(first_serialize,))
            before=snapshot(engine);original_digest=hashlib.sha256(original.read_bytes()).hexdigest()
            with mock.patch.object(source,"_get_raw_parameter_value",pause_serializer):
                active.start()
                assert await asyncio.to_thread(ready.wait,15)
                # Different async owner: serialization is refused immediately.
                second=engine.handle_request(SerializeFlowToCommandsRequest(flow_name=flow_name,broadcast_result=False))
                reverse=await engine.ahandle_request(RunWorkflowWithCurrentStateRequest(file_path=str(original),broadcast_result=False))
                assert not second.succeeded() and not reverse.succeeded()
                assert "not queued" in str(second.result_details)
                release.set()
                await asyncio.to_thread(active.join,20)
            assert not active.is_alive() and first_results[0].succeeded()
            await settle()
            assert snapshot(engine)==before and not registration.snapshot_requests
            assert not registration.snapshot_refused_loads
            assert hashlib.sha256(original.read_bytes()).hexdigest()==original_digest
            harness.record("concurrent_serialize_and_reverse_load_refused_first_serializer_completes_context_preserved")

            # A busy refusal is temporary. Normal native save and cold graph
            # restore remain available after the exact request posts release.
            # Exercise full-file serialization AND the SDK's own file loader.
            # A manual setter replay could miss host-side parameter conversion.
            picker_name="Large picker"
            created=harness.send(engine,CreateNodeRequest(node_type="HMBVideoPickerLibrary",
                specific_library_name=schema.name,node_name=picker_name,initial_setup=True,
                create_error_proxy_on_failure=False))
            picker=engine.node_manager.get_node_by_name(created.node_name)
            field="HMB_PICKER_STATE"
            original_value=picker.parameter_values[field]
            expected=[{"name":f"그룹 {i}", "path":f"|root|마야 {i}",
                       "tags":[True,None,-1,i/4,"{inputs}/a\\b.mov"]} for i in range(1500)]
            original_value["outliner_nodes"]=expected
            expected=json.loads(json.dumps(expected))
            new_saved=out/"after-busy-native-save.py"
            final_commands=harness.send(engine,SerializeFlowToCommandsRequest(flow_name=flow_name)).serialized_flow_commands
            assert picker.parameter_values[field] is original_value
            assert original_value["outliner_nodes"] == expected
            await harness.asend(engine,SaveWorkflowFileFromSerializedFlowRequest(serialized_flow_commands=final_commands,
                file_name=new_saved.stem,file_path=str(new_saved),display_name="Save after refusal"))
            await settle()
            if hasattr(engine, "close_workflow"):
                await harness.asend(engine, CloseWorkflowRequest(workflow_id=engine.current_workflow().workflow_id))
                guards.enter_context(engine.bind_workflow(NO_WORKFLOW))
            else:
                await harness.asend(engine, deletion.HMBPrepareWorkflowTransitionRequest())
            reopened=await engine.ahandle_request(RunWorkflowWithCurrentStateRequest(file_path=str(new_saved),broadcast_result=False))
            assert reopened.succeeded(),str(reopened.result_details)
            if getattr(reopened, "open_workflow", None) is not None:
                guards.enter_context(engine.bind_workflow(engine.open_workflows.get(reopened.workflow_id)))
            await settle()
            assert snapshot(engine)["flows"]==1
            restored=engine.node_manager.get_node_by_name(picker_name).parameter_values[field]
            assert type(restored) is dict and restored["outliner_nodes"] == expected
            if hasattr(bootstrap.node_events.SerializeNodeToCommandsRequest(), "parameter_value_overrides"):
                import ast
                literals = (n.value for n in ast.walk(ast.parse(new_saved.read_bytes()))
                            if isinstance(n, ast.Constant) and type(n.value) is str)
                assert any(item.startswith("{") and len(item)>65536 and '"outliner_nodes":' in item
                           and json.loads(item)["outliner_nodes"] == expected for item in literals)
            harness.record("large_picker_rehydrates_as_dict_with_all_authored_objects")
            harness.record("native_save_and_file_reopen_after_busy_releases_remain_normal")
            for node_type,name in (("HMBSeedanceGeneration","Generator after reopen"),
                                  ("HMBFinishLookLibrary","Finish after reopen"),
                                  ("HMBColorLUTLibrary","LUT after reopen")):
                created=harness.send(engine,CreateNodeRequest(node_type=node_type,specific_library_name=schema.name,
                    node_name=name,create_error_proxy_on_failure=False))
                assert engine.node_manager.get_node_by_name(created.node_name) is not None
            harness.record("public_create_generator_finish_and_lut_after_reopen_has_valid_current_flow",added_nodes=3)
    finally:
        registration.active=False
        manager.remove_pre_dispatch_hook(registration.hook)
        for kind in registration.load_post_types:manager.remove_post_dispatch_hook(kind,registration.load_post_hook)
        for kind in registration.snapshot_post_types:manager.remove_post_dispatch_hook(kind,registration.snapshot_post_hook)


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path,default=(Path(os.environ["HMB_RUN_TEMP"]) / "guard-native-sdk" if os.environ.get("HMB_RUN_TEMP")
            else ROOT/"reports/generator-create-context-20261020/guard-native-sdk"))
    out=parser.parse_args().out.resolve();out.mkdir(parents=True,exist_ok=True)
    harness.PRODUCTS=("_hmb_library_bootstrap.py", "HMBImageAssetLibrary.py")
    harness.exercise=exercise
    harness.run_phase("snapshot-guard", out, expected_cases=("public_create_generator_finish_and_lut_after_reopen_has_valid_current_flow",))
    result=json.loads((out/"snapshot-guard-result.json").read_text("utf-8"))
    print(json.dumps({"passed":result["passed"],"cases":len(result["cases"]),"paid_calls":0}))
    assert result["passed"]


if __name__=="__main__":main()
