"""Collect offline UI evidence for the installed Local library. Run via run_hmb_task.py."""
from __future__ import annotations

import argparse
import ast
import asyncio
from contextlib import ExitStack
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import importlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(os.environ["HMB_RUN_TEMP"]).resolve(strict=True)
TESTS = ROOT / "resources/tests"
LIBRARY = Path(os.environ.get("HMB_BUTTON_LIBRARY", str(Path.home() / "Documents/GriptapeNodes/libraries/HMB_GP_Production"))).resolve(strict=True)
MANIFEST = LIBRARY / "griptape-nodes-library.json"
DESC = json.loads(MANIFEST.read_bytes())
SDK = TMP / "bindings.json"
VERSION = DESC["metadata"]["library_version"]
INSTALL_RECEIPT = LIBRARY / ".hmb-install-receipt.json"
CANDIDATE = os.environ.get("HMB_BUTTON_CANDIDATE") == "1"
if CANDIDATE:
    # Never attribute a staged source test to the actual installed Local build.
    if INSTALL_RECEIPT.exists() or not os.environ.get("HMB_BUTTON_REPORT_DIR"):
        raise ValueError("A candidate needs its own source tree and evidence directory")
    release = LIBRARY / "release-manifest.json"
    fingerprint = sha256(release.read_bytes()).hexdigest()
    if fingerprint != os.environ.get("HMB_BUTTON_CANDIDATE_SHA256"):
        raise ValueError("The staged release changed")
    candidate = json.loads(release.read_bytes())
    INSTALLED = {"source_manifest_sha256": fingerprint, "runtime_files": candidate["files"],
                 "release_version": candidate["release_version"]}
else:
    INSTALLED = json.loads(INSTALL_RECEIPT.read_bytes())
REPORT = Path(os.environ.get("HMB_BUTTON_REPORT_DIR") or
              ROOT / "reports/regression-checks" / f"buttons-{VERSION}-{INSTALLED['source_manifest_sha256'][:12]}")
REVIEWED_EDITORS = {
    "0.34.0": ("index-z_ZCd69v.js", "0.110.0"),
    "0.35.0": ("index-ClPzKR-f.js", "0.111.0"),
}


def verify_installed_widgets():
    if not re.fullmatch(r"[0-9a-f]{64}", INSTALLED["source_manifest_sha256"]):
        raise ValueError("Invalid installed manifest fingerprint")
    files = {item["path"]: item["sha256"] for item in INSTALLED["runtime_files"]}
    for path in [MANIFEST, *(LIBRARY / widget["path"] for widget in DESC["widgets"])]:
        if digest(path) != files[path.relative_to(LIBRARY).as_posix()]:
            raise ValueError(f"Installed widget or descriptor differs from the receipt: {path.name}")


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def identity():
    assert INSTALLED["release_version"]==VERSION
    return {"source_manifest_sha256":INSTALLED["source_manifest_sha256"],"descriptor_sha256":digest(MANIFEST),
            **({"scope_kind":"staged"} if CANDIDATE else {}),
            "install_receipt_sha256":None if CANDIDATE else digest(INSTALL_RECEIPT)}


def write_result(name, payload):
    result = {"schema": "hmb-button-evidence-v1", "time": datetime.now(timezone.utc).isoformat(),
              "version": VERSION, **identity(), **payload}
    REPORT.mkdir(parents=True, exist_ok=True)
    target = REPORT / f"buttons-{name}.json"
    target.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(target.name, target.stat().st_size, digest(target), flush=True)


def exercise_native_button(node, parameter):
    kind=type(node).__name__
    name=parameter.name
    trait = parameter._get_button_trait()
    assert callable(parameter.on_click_callback)
    dispatch = lambda: trait.on_message_received("on_click", None)
    if kind=="HMBImageGeneration":
        expected={"generate_image":"run","generation_refresh":"retrieve","broker_connect_refresh":"connect"}[name]
        with patch.object(node,"_schedule",return_value=None) as schedule:
            result=dispatch()
            assert result.success and schedule.call_count==1 and schedule.call_args.args[0]==expected
            return "scheduled_to_mock:"+expected
    if kind=="HMBSeedanceGeneration":
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        with patch.object(node,"_runtime_node_is_live",return_value=True), patch.object(node,"_get_broker_bridge",side_effect=AssertionError("forbidden")) as broker, patch.object(node,"_refresh_async",side_effect=AssertionError("forbidden")) as refresh:
            previous=node._generation_refresh_running
            previous_state=parameter.state
            try:
                node._generation_refresh_running=True
                result=dispatch()
                assert result.success and not broker.called and not refresh.called and not node._broker_action_running
                if name=="generation_refresh":
                    assert "busy" in str(result.details)
                node._generation_refresh_running=False
                with patch.object(GriptapeNodes,"EventManager",return_value=None), patch.object(node,"_generation_recovery_state",return_value={}), patch.object(node,"_sync_render_edit_lock"), patch.object(threading.Thread,"start",autospec=True) as dispatch_worker:
                    first=dispatch()
                    second=dispatch()
                    assert first.success and second.success and dispatch_worker.call_count==1
                    suffix="-refresh" if name=="generation_refresh" else "-broker-connect"
                    assert dispatch_worker.call_args.args[0].name.endswith(suffix) and not broker.called and not refresh.called
                    return "busy_rejected_then_ready_and_double_click_one_mock_worker"+suffix
            finally:
                node._generation_refresh_running=previous
                node._broker_action_running=False
                parameter.state=previous_state
    if kind=="HMBPromptLibrary":
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        import _hmb_flow_window
        with patch.object(_hmb_flow_window,"open_prompt_view") as viewer,patch.object(GriptapeNodes,"get_instance",return_value=object()):
            result=dispatch()
            assert result.success and viewer.call_count==1 and viewer.call_args.args[1] is node
            return "flow_window_requested_once_mock"
    if kind=="HMBSoundLibrary":
        from griptape_nodes.retained_mode.managers import event_manager
        with patch.object(node,"_hmb_sound_ui_read_snapshot",return_value={}) as snapshot:
            result=dispatch()
            assert not result.success and "expired" in str(result.details) and not snapshot.called
            token=event_manager._active_request_id.set("fixture-read")
            try:
                read=dispatch()
                assert read.success and snapshot.call_count==1 and read.response.data["open_modal"]["read_id"]=="fixture-read"
                return "expired_rejected_and_current_read_received"
            finally:
                event_manager._active_request_id.reset(token)
    raise AssertionError((kind,name))


async def get_bindings(engine, stack):
    from griptape_nodes.exe_types.core_types import Parameter
    from griptape_nodes.exe_types.param_types.parameter_button import ParameterButton
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.traits.widget import Widget
    import _hmb_library_bootstrap as bootstrap
    import _hmb_project
    project_dir = TMP / "empty-projects"
    project_dir.mkdir(exist_ok=True)
    stack.enter_context(patch.object(_hmb_project, "PRODUCTION_PROJECTS_ROOT", project_dir.as_posix()))
    schema = LibrarySchema.model_validate_json(MANIFEST.read_bytes())
    library = LibraryRegistry.generate_new_library(schema)
    classes = {}
    for row in schema.nodes:
        module = importlib.import_module(Path(row.file_path).stem)
        assert Path(module.__file__).resolve() == (LIBRARY / row.file_path).resolve()
        cls = getattr(module, row.class_name)
        library.register_lazy_node_type(row.class_name, row.metadata, lambda cls=cls: cls)
        classes[row.class_name] = cls
    stack.enter_context(patch.object(bootstrap._Registration, "start_web_worker", return_value=None))
    stack.enter_context(patch.object(bootstrap, "_hmb_coordinate_native_editor_update", return_value=None))
    stack.enter_context(patch.object(bootstrap, "_hmb_coordinate_environment_repair", return_value={}))
    owner = bootstrap.HMBProductionLibrary()
    owner.before_library_nodes_loaded(schema, library)
    engine.event_manager.initialize_queue()
    stack.callback(owner.before_library_unregistered, schema, library)

    async def send(request, workflow=None):
        request.broadcast_result = False
        return await engine.ahandle_request(request, result_context={"open_workflow_id": workflow} if workflow else {})

    opened = await send(EnsureWorkflowAndFlowRequest(flow_name="Button fixture"))
    assert opened.succeeded(), opened.result_details
    runtime = engine.open_workflows.get(opened.workflow_id)
    widgets, native = [], []
    with engine.bind_workflow(runtime):
        for name, cls in classes.items():
            created = await send(CreateNodeRequest(node_type=name, node_name=name, specific_library_name=schema.name,
                create_error_proxy_on_failure=False), runtime.workflow_id)
            assert created.succeeded(), (name, created.result_details)
            node = engine.node_manager.get_node_by_name_in(runtime, created.node_name)
            assert type(node) is cls
            for parameter in node.parameters:
                if not isinstance(parameter, Parameter):
                    continue
                if isinstance(parameter, ParameterButton):
                    ui = parameter.ui_options
                    native.append({"node": name, "name": parameter.name, "type": type(parameter).__name__,
                        "hide": bool(getattr(parameter, "hide", False)), "hide_property": bool(getattr(parameter, "hide_property", False)),
                        "label": str(parameter.label or ui.get("button_label") or ui.get("display_name") or parameter.name),
                        "css_hidden":"hidden" in str(ui.get("className","")).split(),
                        "disabled": parameter.state == "disabled" or bool(ui.get("disabled", False))})
                    if os.environ.get("HMB_BUTTON_NATIVE_PROBE")=="1":
                        native[-1]["native_callback"]=exercise_native_button(node,parameter)
                for trait in parameter.find_elements_by_type(Widget, find_recursively=True):
                    if trait.library != schema.name:
                        continue
                    widgets.append({"name": trait.name, "node": name, "parameter": parameter.name,
                        "options": trait.ui_options_for_trait(), "value": node.get_parameter_value(parameter.name),
                        "synced": {key: node.get_parameter_value(key) for key in (trait.synced_parameters or [])},
                        "binding": "native"})
        bridge = "HMBVideoPickerCommandBridgeWidget"
        assert {w["name"] for w in widgets} == {row.name for row in schema.widgets} - {bridge}
        picker = engine.node_manager.get_node_by_name_in(runtime, "HMBVideoPickerLibrary")
        command = picker.get_parameter_by_name("HMB_PICKER_COMMAND")
        widgets.append({"name": bridge, "node": picker.name, "parameter": command.name, "synced": {},
            "options": {"widget": bridge, "library": schema.name}, "value": picker.get_parameter_value(command.name),
            "binding": "legacy"})
    return {"widgets": widgets, "native": native}


def collect_sdk():
    sys.path[:0] = [str(LIBRARY), str(TESTS), str(ROOT / "tools")]
    from verify_hmb_local_independence import AbsentStandard
    blocked = []
    own = threading.local()
    pair, bind = socket.socketpair, socket.socket.bind

    def paired(*args, **kwargs):
        previous = getattr(own, "hosts", None)
        own.hosts = set()
        try:
            return pair(*args, **kwargs)
        finally:
            own.hosts = previous

    def local_bind(sock, address):
        if getattr(own, "hosts", None) is None or address[0] not in ("::1", "127.0.0.1") or address[1] != 0:
            raise PermissionError("Only socketpair can bind an in-memory fixture socket")
        result = bind(sock, address)
        own.hosts.add(tuple(sock.getsockname()[:2]))
        return result

    def audit(event, args):
        if event == "socket.connect" and tuple(args[1][:2]) not in (getattr(own, "hosts", None) or ()):
            blocked.append(event)
            raise PermissionError("No external sockets")
        if event in {"socket.getaddrinfo", "os.system", "subprocess.Popen", "os.startfile"}:
            blocked.append(event)
            raise PermissionError("Offline only " + event)

    sys.addaudithook(audit)
    with ExitStack() as stack:
        stack.callback(logging.shutdown)
        stack.enter_context(patch.object(socket, "socketpair", paired))
        stack.enter_context(patch.object(socket.socket, "bind", local_bind))
        guard = AbsentStandard()
        stack.enter_context(patch.object(sys, "meta_path", [guard, *sys.meta_path]))
        stack.enter_context(patch.object(socket, "create_connection", side_effect=AssertionError("Network forbidden")))
        from griptape_nodes.retained_mode.engine import engine_scope
        with engine_scope() as engine:
            bindings = asyncio.run(get_bindings(engine, stack))
        assert not guard.attempts
    bindings["guards"] = blocked
    SDK.write_text(json.dumps(bindings, ensure_ascii=False), encoding="utf-8")


def static_inventory():
    rows = {}
    pattern = re.compile(r"""(?P<tag><button\b)|(?P<factory>createElement\(\s*["'`"]button["'`"])|(?P<role><(?!button)[\w-]+\b[^<>\n]*?\brole\s*=\s*["'](?:button|tab|menuitem)["'])|(?P<input><input\b[^<>\n]*?\btype\s*=\s*["'](?:submit|button|reset|image)["'])""", re.I)
    extra = [f for f in (LIBRARY / "resources/editor").glob("*") if f.suffix in {".html", ".js"}]
    for file in [LIBRARY / entry["path"] for entry in DESC["widgets"]] + extra:
        src = file.read_text(encoding="utf-8")
        sites = []
        for number, line in enumerate(src.splitlines(), 1):
            for match in pattern.finditer(line):
                sites.append([number, match.start()+1, match.lastgroup])
        rows[file.name] = {"sha256": digest(file), "count": len(sites), "sites": sites}
    py = {}
    for file in LIBRARY.glob("*.py"):
        sites = []
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Call) and ast.unparse(node.func) in {"ParameterButton", "SoundReadButton", "tk.Button", "ttk.Button", "QPushButton"}:
                sites.append([node.lineno, ast.unparse(node.func), next((ast.unparse(k.value) for k in node.keywords if k.arg == "name"), "")])
        if sites:
            py[file.name] = {"sha256": digest(file), "sites": sites}
    return rows, py


def source_crosswalk(inventory,keys):
    """Conservative leads for manual inspection, independent of click totals."""
    counts=Counter()
    lookup=defaultdict(set)
    ownership={(r["node"],r["parameter"]):r["name"] for r in inventory["bindings"]}
    separate=defaultdict(set)
    for file in REPORT.glob("buttons-??-*.json"):
        result=json.loads(file.read_bytes())
        name=result.get("installed_file")
        if not result.get("passed") or not name or not result.get("observed_controls"):
            continue
        if name not in inventory["source_markers"]:
            continue
        assert result["sha256"]==inventory["source_markers"][name]["sha256"],name
        for record in result["observed_controls"]:
            if not record["trusted"]:
                continue
            for attr in record["name"].split(":"):
                if attr.startswith("data-"):
                    separate[name,attr[5:]].add(file.stem.removeprefix("buttons-"))
    for (node,param,signature),observed in keys.items():
        stem=signature.partition(":")[2].rpartition("|")[0]
        for item in stem.split(":"):
            lookup[(ownership[node,param],item)].update(observed)
    perwidget={}
    separate_hits=[]
    unmatched=[]
    for widget in DESC["widgets"]:
        file=LIBRARY/widget["path"]
        lines=file.read_text(encoding="utf-8").splitlines()
        traces=[]
        for line,col,kind in inventory["source_markers"][file.name]["sites"]:
            src=lines[line-1][col-1:].partition(">")[0]
            token=""
            if kind!="factory":
                data=re.search(r"""\bdata-([\w-]+)(?:\s*=\s*["']([^"']*)["'])?""",src)
                dom_id=re.search(r"""\bid=["']([\w-]+)["']""",src)
                if data and "$" not in data[0]:
                    token=data[1]+("="+data[2] if data[2] else "")
                elif not data and dom_id:
                    token=dom_id[1]
            traces.append((line,col,kind,token))
        repeated=Counter(r[3] for r in traces)
        categories=Counter()
        pending=[]
        for line,col,kind,token in traces:
            seen=lookup.get((widget["name"],token),set())
            if kind=="factory":
                outcome="element_factory"
            elif not token:
                outcome="dynamic_or_no_literal"
            elif repeated[token]>1:
                outcome="shared_literal"
            elif "trusted" in seen:
                outcome="literal_click_match"
            elif seen:
                outcome="literal_seen_only"
            else:
                outcome="literal_unmatched"
            if outcome!="literal_click_match":
                pending.append([line,col,outcome,token])
            if outcome in ("literal_seen_only","literal_unmatched"):
                other=sorted(separate[file.name,token])
                if other:
                    separate_hits.append([file.name,line,col,token,other])
                else:
                    unmatched.append([file.name,line,col,token])
            categories[outcome]+=1
        counts.update(categories)
        perwidget[widget["name"]]={"totals":categories,"review":pending}
    return {"scope":"Lexical markers in 14 installed widget modules. Exact literal first data attribute or element id in the same widget only. This is a triage aid, not execution proof or an independent button count. Factories, shared and generated markup require manual interpretation.",
            "marker_count":sum(counts.values()),"counts":counts,"widgets":perwidget,
            "distinct_literal_review":{"sweep_match":counts["literal_click_match"],
                "separate_trusted_matching_attribute":len(separate_hits),"no_trusted_match":len(unmatched)},
            "separate_matching_attribute":separate_hits,"no_trusted_match":unmatched,
            "limits":["A separate trusted event shares a data attribute in the same installed module. It does not prove the same state or label.",
                "Color LUT's wipe-handle is a slider rendered using a button element. It is excluded from the main button sweep.",
                "Color LUT's browse_video is inline display:none. The Image Asset folder dialog emits pf-done only in the Sound variant."]}


def aggregate():
    # Normalize the descriptor field of this run's early receipts. Older
    # receipts used "manifest" to mean griptape-nodes-library.json.
    for path in REPORT.glob("buttons-*.json"):
        result=json.loads(path.read_bytes())
        if result.get("schema")=="hmb-button-evidence-v1" and "manifest_sha256" in result:
            assert result["manifest_sha256"]==digest(MANIFEST) and result["version"]==VERSION
            del result["manifest_sha256"]
            result.update(identity())
            path.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    def load(stem):
        data=json.loads((REPORT/("buttons-"+stem+".json")).read_bytes())
        assert all(data[k]==v for k,v in identity().items()) and data["version"]==VERSION,stem
        return data
    families={}
    node_totals=defaultdict(Counter)
    keys=defaultdict(set)
    notes=[]
    totals=Counter()
    extra=[n for n in ("24-more","24-edges","24-modal","24-media","24-selection","24-tree","24-compact") if (REPORT/("buttons-"+n+".json")).exists()]
    no_targets=[]
    for n in [*range(15,25),*extra]:
        data=load(str(n))
        for name,expected in data["widget_sha256"].items():
            widget=next(w for w in DESC["widgets"] if w["name"]==name)
            assert digest(LIBRARY/widget["path"])==expected
        counts=Counter(data["summary"])
        counts["active"]=counts["active_unconfirmed"]+counts["trusted"]
        counts["disabled_unconfirmed"]=counts["disabled"]-counts["suppressed"]
        pernode=defaultdict(Counter)
        for case in data["cases"]:
            node=case["node"]
            counter=pernode[node]
            counter["scenarios"]+=1
            if case.get("target_filter") and not case["targets"]:
                no_targets.append([n,node,case["scenario"],case["target_filter"]])
            if case.get("failure") or case.get("errors") or case.get("inventory_limit"):
                notes.append([n,case["parameter"],case["scenario"],case.get("failure"),case.get("errors"),bool(case.get("inventory_limit"))])
            for button in case["targets"]:
                uid=(node,case["parameter"],button["id"])
                state=button["state"]
                counter[state]+=1
                outcome=state
                if button.get("trusted"):
                    outcome="trusted"
                elif button.get("suppressed"):
                    outcome="suppressed"
                if outcome!=state:
                    counter[outcome]+=1
                if button.get("calls"):
                    counter["callback_observed"]+=1
                if button.get("dynamic"):
                    counter["dynamic"]+=1
                if outcome in {"active","disabled"}:
                    notes.append([n,*uid,case["scenario"],outcome,button.get("reason") or button.get("blocked") or button.get("unavailable") or "inconclusive"])
                keys[uid].add(outcome)
        families[n]={"summary":counts,"nodes":pernode}
        for node,counters in pernode.items():
            node_totals[node].update(counters)
        totals.update(counts)
    not_clicked=defaultdict(list)
    for uid,observed in keys.items():
        node_totals[uid[0]]["unique_keys"]+=1
        if "trusted" in observed:
            node_totals[uid[0]]["keys_with_trusted_click"]+=1
            continue
        key=("active_unconfirmed" if "active" in observed else "disabled_unconfirmed" if "disabled" in observed
            else "disabled_without_enabled_click" if "suppressed" in observed else "hidden_only")
        not_clicked[key].append(uid)
        node_totals[uid[0]][key]+=1
    unique={"observed":len(keys),"trusted":sum("trusted" in obs for obs in keys.values()),
            **{k:len(v) for k,v in not_clicked.items()}}
    direct_by_selector={(*uid[:2],uid[2].rsplit("|",1)[0]) for uid,seen in keys.items() if "trusted" in seen}
    alternate_labels=Counter()
    inaccessible=defaultdict(Counter)
    for status,entries in not_clicked.items():
        for uid in entries:
            selector=uid[2].rsplit("|",1)[0]
            if (*uid[:2],selector) in direct_by_selector and not selector.endswith(":_"):
                alternate_labels[status]+=1
            else:
                inaccessible[uid[0]][status]+=1
    inventory=load("13-inventory")
    header=load("14-header")
    native=load("24-native")
    dialog=load("24-tk")
    crosswalk=source_crosswalk(inventory,keys)
    write_result("source-crosswalk",crosswalk)
    auxiliary={}
    separate_attributes=defaultdict(set)
    ownership={(r["node"],r["parameter"]):r["name"] for r in inventory["bindings"]}
    widget_files={w["name"]:Path(w["path"]).name for w in DESC["widgets"]}
    for f in REPORT.glob("buttons-??-*.json"):
        name=f.stem.removeprefix("buttons-")
        if name in {"13-inventory","14-header","24-native","24-more"}:
            continue
        item=load(name)
        if "test" in item:
            auxiliary[name]={"test":item["test"],"passed":item["passed"]}
            if "cases" in item["evidence"]:
                auxiliary[name]["cases"]=len(item["evidence"]["cases"])
            if item.get("observed_controls"):
                auxiliary[name]["trusted_event_instances"]=sum(r["trusted"] for r in item["observed_controls"])
                auxiliary[name]["scripted_event_instances"]=sum(r["scripted"] for r in item["observed_controls"])
                for control in item["observed_controls"]:
                    if not control["trusted"]:
                        continue
                    for part in control["name"].split(":"):
                        if part.startswith("data-"):
                            separate_attributes[item["installed_file"],part[5:]].add(name)
    reasons=defaultdict(Counter)
    residual=defaultdict(lambda:defaultdict(list))
    coverage=Counter()
    for status,entries in not_clicked.items():
        for position,(node,param,key) in enumerate(entries):
            prefix=key.rpartition("|")[0]
            part=prefix.partition(":")[2].partition(":")[0]
            file=widget_files[ownership[node,param]]
            direct_or_separate=True
            if (node,param,prefix) in direct_by_selector and not prefix.endswith(":_"):
                coverage["same_selector_other_label"]+=1
            elif (file,part) in separate_attributes:
                coverage["matching_attribute_in_separate_regression"]+=1
            else:
                coverage["neither_match"]+=1
                direct_or_separate=False
            if node=="HMBVideoPickerLibrary":
                reason=("reference_shot_excluded" if ":source-slot" in key else
                    "busy" if "작업 중" in key or "처리 중" in key else
                    "read_prerequisite" if "읽기 필요" in key or "먼저 샷을 읽어" in key or part=="read-scene" else
                    "tree_leaf" if "toggle-path=" in key else
                    "empty_color_or_missing_target" if "clear-color-path=" in key or part=="copy-apply" else
                    "host_disabled")
            elif node=="HMBAgentLibrary":
                reason="empty_row" if status=="hidden_only" else "pending_or_current_row"
            elif node=="HMBSeedanceGeneration":
                reason="gallery_not_ready_or_hidden" if part.startswith("gallery-") else "shot_already_selected"
            elif node=="HMBColorLUTLibrary":
                reason="inline_browse_hidden" if part=="action=browse_video" else "media_or_destination_state"
            elif node=="HMBImageAssetLibrary":
                # The inactive compact button drops the extra data-shot-add
                # attribute. Check the visible alias independently and keep
                # the hidden signature in the list of unclicked controls.
                if prefix=="button:compact-shot-add" and status=="hidden_only":
                    assert (node,param,prefix+":shot-add") in direct_by_selector
                    reason="compact_shot_alias"
                else:
                    reason="folder_not_chosen_or_menu_closed"
            elif node=="HMBPromptLibrary":
                reason="color_pick_minimum"
            elif node=="HMBImageGeneration":
                reason="empty_viewer_caption"
            else:
                reason="host_disabled"
            reasons[node][reason]+=1
            if not direct_or_separate:
                residual[status][reason].append(position)
    assert totals["states"]==totals["active"]+totals["disabled"]+totals["hidden"]
    assert all(c["passed"] for c in auxiliary.values())
    assert sum(coverage.values())==len(keys)-unique["trusted"]
    source_only={}
    for f in REPORT.glob("buttons-source-agent-*.json"):
        data=json.loads(f.read_bytes())
        source_only[f.name]={"source_sha256":data["source_sha256"],"passed":data["passed"],"cases":len(data["cases"])}
    # Manual review of the remaining conditional signatures. This records the
    # installed guard and independent enabled controls, not clicks on the guard.
    reviews={
        "compact_shot_alias":["HMBImageAssetLibraryWidget.js",[],"Inactive compact summary drops the shared shot trigger.","15-cgt","Visible compact Shot button and gallery handoff"],
        "empty_row":["HMBAgentLibraryWidget.js",[],"Empty shot UUID hides the row and disables its commands.","21","Assigned shot rows with non-empty UUIDs"],
        "inline_browse_hidden":["HMBColorLUTLibraryWidget.js",[],"Inline display:none on the legacy browse button.","23-cuts","Visible data-cut-load invokes options.browse, with host commands intercepted"],
        "tree_leaf":["HMBVideoPickerLibraryWidget_v032.js",[],"No children to expand.","24-tree","Parent expansion, collapse and mesh controls"],
        "reference_shot_excluded":["HMBVideoPickerLibraryWidget_v032.js",[],"The source shot cannot be its own destination.","16","Available non-source destinations"],
        "busy":["HMBVideoPickerLibraryWidget_v032.js",[],"Targets are unavailable while busy.","16","Idle destinations"],
        "empty_color_or_missing_target":["HMBVideoPickerLibraryWidget_v032.js",[],"No assigned or selected color to remove.","16","Clear buttons with assigned color"],
        "read_prerequisite":["HMBVideoPickerLibraryWidget_v032.js",[],"Target needs a usable scene read.","24-media","Ready destination and mock copy command"],
        "color_pick_minimum":["HMBPromptLibraryScopedBindingWidget.js",[],"Removal requires more than one pick.","20","Add then remove a pick"],
        "shot_already_selected":["HMBSeedanceGenerationWidget.js",[],"Selected CGT rows cannot be added twice.","24-selection","Add and release in the mock catalog"],
    }

    # Locate guards in the exact widgets under review. Fixed line numbers
    # silently pointed to unrelated controls after the widgets changed.
    guard_text = {
        "compact_shot_alias": ('toggleAttribute?.("data-shot-add", active)', 'closest?.("[data-shot-add],[data-compact-shot-add]")'),
        "empty_row": ("|| !shot.shot_uuid,runDisabled", 'visibility=shot.shot_uuid ? "" : "hidden"'),
        "inline_browse_hidden": ('data-action="browse_video" type="button" style="display:none"', "options.browse();"),
        "tree_leaf": ("const hasChildren = Number(node.child_count", "data-toggle-path="),
        "reference_shot_excluded": ("const excluded =", 'excluded ? "data-source-slot"'),
        "busy": ("const enabled = !busy && source.value && !excluded",),
        "empty_color_or_missing_target": ("const canClearColor = !!assignedColor", "clearButton.disabled = locked || !canClearColor"),
        "read_prerequisite": ("!excluded && hmbMaskCopyScene(live, row)",),
        "color_pick_minimum": ("canRemove: pickCount > 1", "removePick.disabled = !pickerActions.canRemove"),
        "shot_already_selected": ('setElementFlag(entry.add, "disabled", busy || selected',),
    }
    for reason, row in reviews.items():
        lines = (LIBRARY / "widgets" / row[0]).read_text(encoding="utf8").splitlines()
        for text in guard_text[reason]:
            matches = [index for index, line in enumerate(lines, 1) if text in line]
            if not matches:
                raise AssertionError((reason, row[0], text))
            row[1].extend(matches)
    for context,groups in residual.items():
        for reason in groups:
            assert reason in reviews,(context,reason)
    receipt={
        "scope":f"Installed v{VERSION} widgets with synthetic host and SDK parameter snapshots. No Desktop launch, live generation or upload. Active evidence is trusted browser interaction, not provider success.",
        "counting":"One state per scenario, SDK parameter, normalized role, data or class, label, visibility or disabled mode. Duplicate rows collapse. Runtime-generated ids are normalized. Distinct labels may describe one control. This is not an exhaustive list of source branches.",
        "registered":{"nodes":len(inventory["nodes"]),"widgets":len(inventory["widgets"]),"bindings":len(inventory["bindings"]),
            "native_callbacks":len(native["native_buttons"]),"flow_headers":len(header["independently_clicked_libraries"]),
            "tk_invocations":sum(len(row["invoked"])+row["filter_choices"] for row in dialog["scenarios"])},
        "source_marker_triage":crosswalk["counts"],"distinct_literal_review":crosswalk["distinct_literal_review"],
        "current_tool_sha256":{file.name:digest(file) for file in (ROOT/"tools").glob("audit_hmb_button*") if file.is_file()},
        "totals":totals,"families":families,"by_node":node_totals,"unique_rendered_keys":unique,"not_clicked":not_clicked,
        "not_clicked_with_related_selector":alternate_labels,
        "not_clicked_without_related_selector":inaccessible,
        "not_clicked_contexts_by_node":reasons,"not_clicked_indirect_evidence":coverage,
        "neither_match_zero_based_indices_in_not_clicked":residual,
        "manual_residual_review":{"columns":["installed_widget","lines","condition","separate_receipt","related_enabled_operation"],"rows":reviews},
        "source_only_excluded":source_only,
        "triage":notes,"targeted_separate":auxiliary,"unobserved_scenarios":no_targets,
        "limits":["Unrendered dynamic branches and unobserved account or provider combinations have no denominator.",
            "A disabled-only or hidden-only signature may have a different enabled label. Dedicated regressions use independent assertions and are not counted as direct sweep clicks.",
            "Related selector means the same node and parameter had a trusted click on the same selector prefix with a different label. These entries remain unclicked.",
            "For each unclicked key the indirect counts prioritize a matching sweep selector, then a first data attribute in a separate trusted click within the same widget. Never counted as a direct click.",
            "Context counts describe synthetic fixture states. Hidden placeholders and disabled states were never force-enabled.",
            "No actual billing, remote credentials, external file transfer, DCC action, production save mutation, or live editor result is claimed."],
        "receipt_sha256":{p.name:digest(p) for p in REPORT.glob("buttons-*.json") if p.name!="buttons-ledger.json"}}
    print("totals",dict(totals),"unique",unique,"unconfirmed",len(notes),"auxiliary",len(auxiliary))
    for n,entry in families.items():
        print(n,entry["summary"])
    print("issues",notes[:6])
    write_result("ledger",receipt)


def verify_receipts():
    data=json.loads((REPORT/"buttons-ledger.json").read_bytes())
    assert data["version"] == VERSION and data["source_manifest_sha256"] == INSTALLED["source_manifest_sha256"]
    assert all(data[k]==v for k,v in identity().items())
    assert data["triage"]==data["unobserved_scenarios"]==[]
    assert not data["totals"]["errors"]
    for key in ("trusted","suppressed","hidden","scenarios","unique_keys","keys_with_trusted_click"):
        count=sum(n.get(key,0) for n in data["by_node"].values())
        if key in {"unique_keys","keys_with_trusted_click"}:
            assert count==data["unique_rendered_keys"]["observed" if key=="unique_keys" else "trusted"]
        else:
            assert count==data["totals"]["cases" if key=="scenarios" else key]
    for filename,expected in data["receipt_sha256"].items():
        assert digest(REPORT/filename)==expected,filename
    for filename,expected in data["current_tool_sha256"].items():
        assert digest(ROOT/"tools"/filename)==expected,filename
        if filename.endswith(".mjs"):
            subprocess.run(["node","--check",str(ROOT/"tools"/filename)],cwd=TMP,check=True)
    inventory=json.loads((REPORT/"buttons-13-inventory.json").read_bytes())
    for filename,entry in inventory["source_markers"].items():
        path=LIBRARY/("widgets" if filename.startswith("HMB") else "resources/editor")/filename
        assert digest(path)==entry["sha256"],filename
    for filename,entry in inventory["python_sites"].items():
        assert digest(LIBRARY/filename)==entry["sha256"],filename
    print("PASS",len(data["receipt_sha256"]),"receipts,",len(data["current_tool_sha256"]),"tools,",
          len(inventory["source_markers"]),"widget/editor files,",len(inventory["python_sites"]),"native files")
    print("ledger",digest(REPORT/"buttons-ledger.json"))
    print("temporary",TMP)


def targeted(task, env):
    # Exercise the actual installed widget against the specific regression's
    # assertions. Never reuse source-only results as an installed result.
    source_only={
        "source-agent-accordion":("HMB_Agent_Accordion_Stable_Header_Regression.mjs","agent-stable-accordion-header.json"),
        "source-agent-pending":("HMB_Agent_Pending_Editor_Scope_Regression.mjs","agent-pending-editor-scope.json"),
    }
    if task in source_only:
        name,filename=source_only[task]
        script=TESTS/name
        source=ROOT/"widgets/HMBAgentLibraryWidget.js"
        expected=digest(source)
        env.update(HMB_TEST_REPORT_DIR=str(TMP),HMB_TEST_LIBRARY_ROOT=str(ROOT),HMB_OBSERVE_BUTTON_CLICKS="1")
        subprocess.run(["node","--import",(ROOT/"tools/audit_hmb_button_guard.mjs").as_uri(),str(script)],
                       cwd=TMP,env=env,timeout=125,check=True)
        result=json.loads((TMP/filename).read_bytes())
        assert result["passed"] and result["source_sha256"]==expected==digest(source)
        assert all(result[field]==0 for field in ("external_requests","model_calls","render_calls","live_editor_actions"))
        result.update(scope="Source only. Excluded from Local installed widget counts.",test=name,test_sha256=digest(script),
            time=datetime.now(timezone.utc).isoformat(),observed_controls=json.loads((TMP/"fixture-clicks.json").read_bytes()))
        report=REPORT/("buttons-"+task+".json")
        report.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
        print(report.name,expected,len(result["cases"]),len(result["observed_controls"]))
        return True
    checks={
        "14-flow":("audit_hmb_button_flow.mjs","resources/editor/hmb-flow-map.html","",[]),
        "15-loader":("HMB_Image_Loader_Widget_Regression.mjs","HMBImageLoaderWidget.js","",["--library-root",str(LIBRARY)]),
        "15-cgt":("HMB_CGT_Hierarchy_Widget_Regression.mjs","HMBImageAssetLibraryWidget.js","",[]),
        "15-paging":("HMB_CGT_Hierarchy_Widget_Regression.mjs","HMBImageAssetLibraryWidget.js","",[]),
        "15-basket":("HMB_Shot_Basket_Creation_Widget_Regression.mjs","resources/editor/hmb-shot-basket.js","",[]),
        "16-controls":("HMB_VideoPicker_Output_Controls_Regression.mjs","HMBVideoPickerLibraryWidget_v032.js","",[]),
        "16-snapshots":("HMB_VideoPicker_Snapshot_Wrap_Browser_Regression.mjs","HMBVideoPickerLibraryWidget_v032.js","",[]),
        "16-playback":("HMB_VideoPicker_Compact_Playback_Error_Browser_Regression.mjs","HMBVideoPickerLibraryWidget_v032.js","",[]),
        "17-tracks":("HMB_Sound_Library_Regression.mjs","HMBSoundLibraryWidget.js","",[]),
        "18-image":("HMB_Image_Generation_Header_Regression.mjs","HMBImageGenerationWidget.js","header-regression.json",["--library-root",str(LIBRARY),"--out",str(TMP)]),
        "18-bash":("HMB_Image_Bash_Owned_Editor_Browser_Regression.mjs","HMBImageBashWidget.js","",[]),
        "18-retry":("HMB_Image_Bash_Readiness_Widget_Regression.mjs","HMBImageBashWidget.js","",[]),
        "19-finish":("HMB_Finish_Look_Multishot_Widget_Regression.mjs","HMBFinishLookLibraryWidget.js","widget-regression.json",[]),
        "19-analysis":("HMB_Analysis_Agent_Widget_Regression.mjs","HMBAnalysisAgentWidget.js","",[]),
        "20-sound":("HMB_Prompt_Sound_Widget_Regression.mjs","HMBPromptLibraryScopedBindingWidget.js","",[]),
        "21-rebind":("HMB_Agent_Manual_Rebind_UI_Regression.mjs","HMBAgentLibraryWidget.js","manual-rebind-ui.json",[]),
        "21-agent":("HMB_Agent_Multishot_Widget_Regression.mjs","HMBAgentLibraryWidget.js","agent-widget-regression.json",[]),
        "22-draft":("HMB_Seedance_Widget_Draft_Regression.mjs","HMBSeedanceGenerationWidget.js","draft.json",["--library-root",str(LIBRARY),"--receipt-path",str(TMP/"draft.json")]),
        "22-mode":("HMB_Seedance_Execution_Mode_Widget_Regression.mjs","HMBSeedanceGenerationWidget.js","mode.json",["--library-root",str(LIBRARY),"--evidence-path",str(TMP/"mode.json")]),
        "22-gallery":("HMB_Seedance_Gallery_Browser_Regression.mjs","HMBSeedanceGenerationWidget.js","",[]),
        "22-settings":("HMB_Seedance_Broker_Settings_UI_Regression.mjs","HMBSeedanceGenerationWidget.js","modal-ownership-receipt.json",["--library-root",str(LIBRARY),"--evidence-dir",str(TMP)]),
        "22-rows":("HMB_Seedance_Render_Preflight_Regression.mjs","HMBSeedanceGenerationWidget.js","browser-receipt.json",[]),
        "23-cuts":("HMB_Color_LUT_Cut_Editor_Regression.mjs","HMBColorLUTLibraryWidget.js","",[]),
        "23-preview":("HMB_Color_LUT_Browser_Regression.mjs","HMBColorLUTLibraryWidget.js","",[]),
        "23-uploader":("HMB_Color_LUT_Web_Upload_Widget_Regression.mjs","HMBColorLUTLibraryWidget.js","",[]),
        "24-dialog":("HMB_File_Dialog_Regression.py","_hmb_file_dialog.py","",[]),
    }
    if task not in checks:
        return False
    name,source,filename,arguments=checks[task]
    env.update(HMB_TEST_REPORT_DIR=str(TMP), HMB_PREFLIGHT_REPORT_DIR=str(TMP), HMB_PICKER_TEST_ROOT=str(LIBRARY),
        HMB_OBSERVE_BUTTON_CLICKS="1",HMB_PICKER_REQUIRE_BROWSER="1",HMB_SEEDANCE_REQUIRE_BROWSER="1",
        HMB_PICKER_TEST_WIDGET=str(LIBRARY/"widgets/HMBVideoPickerLibraryWidget_v032.js"),
        HMB_SHOT_BASKET_UI_SOURCE=str(LIBRARY/"resources/editor/hmb-shot-basket.js"),
        HMB_PROMPT_SOUND_WIDGET_SOURCE=str(LIBRARY/"widgets/HMBPromptLibraryScopedBindingWidget.js"))
    binary=[sys.executable,"-B","-X","utf8"] if name.endswith(".py") else ["node","--import",(ROOT/"tools/audit_hmb_button_guard.mjs").as_uri()]
    file=LIBRARY/source if source.endswith(".py") or "/" in source else LIBRARY/"widgets"/source
    prior=digest(file)
    script=(ROOT/"tools" if task=="14-flow" else TESTS)/name
    if task in {"17-tracks","21-rebind","15-cgt","15-paging","18-retry","16-snapshots"}:
        # These fixtures use a fixed ../../widgets/ import. Preserve the test
        # bytes and point that relative import to a hash-identical temp file.
        staged=TMP/"fixture"
        script=staged/"resources/tests"/name
        script.parent.mkdir(parents=True)
        (staged/"widgets").mkdir()
        for src in [TESTS/name,TESTS/"_hmb_native_editor_fixture.mjs",TESTS/"_hmb_browser_loopback.mjs",TESTS/"_hmb_post_widget_startup.mjs"]:
            shutil.copyfile(src,script.parent/src.name)
        shutil.copyfile(file,staged/"widgets"/source)
        assert digest(script)==digest(TESTS/name) and digest(staged/"widgets"/source)==prior
        if task=="15-paging":
            prefix,cut,_=script.read_text(encoding="utf-8").partition(" const assertConciseDialog=")
            assert cut and "await page.goto(fixtureOrigin)" in prefix
            tail=ROOT/"tools/audit_hmb_button_paging.mjs"
            script=script.with_name(tail.name)
            script.write_text(prefix+f"""
 const {{auditPaging}}=await import("{tail.as_uri()}");
 await auditPaging(page,initial,errors,externalRequests);
}} finally {{
 if(browser)await browser.close();
 await new Promise(resolve=>server.close(resolve));
}}
""",encoding="utf-8")
    if task in {"22-gallery","23-cuts","23-preview"}:
        binaries=list((ROOT/".venv/Lib/site-packages/imageio_ffmpeg/binaries").glob("ffmpeg*.exe"))
        if binaries:
            env["HMB_PICKER_TEST_FFMPEG"]=str(binaries[0])
            env["HMB_COLOR_LUT_TEST_FFMPEG"]=str(binaries[0])
    process=subprocess.run([*binary,str(script),*arguments],env=env,cwd=TMP,capture_output=True,encoding="utf-8",errors="replace",timeout=240)
    assert digest(file)==prior
    if process.returncode or re.search(r"(?mi)^.{0,80}\b(?:not_run|SKIP)\b",process.stdout):
        print(process.stdout[-800:], process.stderr[-1600:])
        raise RuntimeError(name+" did not pass")
    if not process.stdout.strip() and not filename:
        raise RuntimeError("No evidence: "+name)
    print(name,process.stdout[-600:])
    receipt=json.loads((TMP/filename).read_bytes()) if filename else {}
    if "passed" in receipt:
        assert receipt["passed"]
    fields={"cases","external_requests","paid_calls","live_graph_calls","graph_calls","widget_commands","paid_api_calls","external_page_requests","live_editor_actions"}
    observed=TMP/"fixture-clicks.json"
    clicks=json.loads(observed.read_bytes()) if observed.exists() else []
    write_result(task,{"test":script.name,"test_sha256":digest(script),"installed_file":source,"sha256":prior,
                        **({"flow":json.loads(process.stdout.strip().splitlines()[-1])} if task=="14-flow" else {}),
                        **({"setup_fixture":name,"setup_fixture_sha256":digest(TESTS/name),"paging_sha256":digest(tail),"paging":json.loads(process.stdout.strip().splitlines()[-1])} if task=="15-paging" else {}),
                        "scope":"Isolated host fixture, synthetic inputs. No Desktop or provider.",
                        "observed_controls":clicks,
                        "passed":True,"evidence":{k:v for k,v in receipt.items() if k in fields},
                        "stdout":process.stdout.strip().replace(str(TMP).replace("\\","\\\\"),"<isolated>").replace(str(TMP),"<isolated>")[-500:]})
    return True


def dialog_buttons():
    import tkinter as tk
    sys.path.insert(0,str(LIBRARY))
    import _hmb_file_dialog as dialog
    assert Path(dialog.__file__).resolve()==LIBRARY/"_hmb_file_dialog.py"
    area=TMP/"ui"
    leaf=area/"하위"
    leaf.mkdir(parents=True)
    source=leaf/(("실험용 한글 이름_"*10)+"마지막🎬.mp4")
    source.touch()
    other=leaf/"fixture.mb"
    other.touch()
    results=[]
    for directory in [False,True]:
        root=tk.Tk()
        root.withdraw()
        faults=[]
        root.report_callback_exception=lambda *args:faults.append(args)
        def children(w):
            for child in w.winfo_children():
                yield child
                yield from children(child)
        def idle():
            end=time.monotonic()+5
            while window.loading and time.monotonic()<end:
                root.update()
                time.sleep(.01)
            root.update()
            assert root.state()=="withdrawn" and not window.loading and not faults
        try:
            window=dialog._Browser(root,dict(title="Synthetic",initialdir=str(leaf),initialfile="",owner=0,
                multiple=False,directory=directory,filetypes=[("영상","*.mp4"),("장면","*.mb")],matches=[],maximum=1))
            idle()
            buttons={w.cget("text"):w for w in children(root) if isinstance(w,tk.Button)}
            tested=[]
            def invoke(label):
                buttons[label].invoke()
                idle()
                tested.append(label)
            invoke("상위")
            assert Path(window.current)==area
            window.address.set(str(leaf))
            invoke("이동")
            assert Path(window.current)==leaf
            serial=window.serial
            invoke("새로고침")
            assert window.serial>serial
            if directory:
                invoke("폴더 선택")
                assert window.result==[str(leaf)]
            else:
                menu=next(w for w in children(root) if isinstance(w,tk.Menu))
                for n,target in [(1,other),(0,source)]:
                    menu.invoke(n)
                    idle()
                    assert [Path(row[0]) for row in window.rows.values()]==[target]
                window.name.set(source.name)
                invoke("불러오기")
                assert window.result==[str(source)]
            invoke("취소")
            assert not window.result
            invoke("닫기")
            assert not window.result and set(tested)==set(buttons)
            results.append({"directory":directory,"invoked":tested,"filter_choices":0 if directory else 2})
        finally:
            root.destroy()
    print("TK hidden controls",results)
    write_result("24-tk",{"scope":"Hidden Tk Button.invoke() and Menu.invoke() using synthetic files only. No visible window or OS pointer.",
        "passed":True,"file_dialog_sha256":digest(LIBRARY/"_hmb_file_dialog.py"),"scenarios":results,
        "unicode_filename_characters":len(source.name),"path_roundtrip":True})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task")
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--scenario", default="")
    args = parser.parse_args()
    if VERSION != INSTALLED["release_version"]:
        raise ValueError("Installed descriptor/receipt mismatch")
    verify_installed_widgets()
    if args.task == "sdk-worker":
        collect_sdk()
        return
    if args.task == "ledger":
        aggregate()
        return
    if args.task == "verify":
        verify_receipts()
        return
    if args.task == "tk":
        dialog_buttons()
        return
    launcher = Path(os.environ["LOCALAPPDATA"]) / "HMB_GP_Production/Start-HMB.cmd"
    match = re.search(r"hosts[\\/](desktop-(0\.3[45]\.0)-[0-9a-f-]+)", launcher.read_text(encoding="utf-8"))
    if not match or match[2] not in REVIEWED_EDITORS:
        raise ValueError("No reviewed Desktop in the installed HMB launcher")
    host = match[1]
    bundle, sdk = REVIEWED_EDITORS[match[2]]
    home = launcher.parent / "hosts" / host
    host_receipt = json.loads((home / "hmb-host.json").read_bytes())
    if (host_receipt["desktop"], host_receipt["sdk"]) != (match[2], sdk):
        raise ValueError("Desktop SDK mismatch")
    python = home / "resources/engine-bundle/python/python.exe"
    env = {k: v for k, v in os.environ.items() if not re.search(r"TOKEN|CREDENTIAL|PASSWORD|BROKER|^AWS_|API_KEY|SECRET|^GTN_", k, re.I)}
    env.update(HMB_BUTTON_LIBRARY=str(LIBRARY), HMB_MODE_TEST_LIBRARY_ROOT=str(LIBRARY), HMB_TEST_LIBRARY=str(LIBRARY),
               HMB_TEST_LIBRARY_ROOT=str(LIBRARY),
               HMB_GRIPTAPE_STANDARD_LIBRARY_PATH=str(TMP / "no-standard"), HMB_IMAGE_BASH_STANDARD_LIBRARY_PATH=str(TMP / "no-standard"))
    if targeted(args.task,env):
        return
    if args.task == "14" and not args.inspect:
        assets = python.parent / "Lib/site-packages/griptape_nodes_editor_dist/editor/assets"
        stock = assets / bundle
        overlay = next(assets.glob("index-hmb-rodong-" + host.split("-")[2] + "*.js"))
        if digest(overlay) != host_receipt["overlay_sha256"] or not digest(overlay).startswith(overlay.stem.split("-")[-1]):
            raise ValueError("Editor overlay differs from the reviewed Desktop")
        env["HMB_REVIEWED_STOCK_ENTRY"] = str(home / "hmb-recovery-stock-entry.html")
        env["HMB_REVIEWED_SDK_VERSION"] = sdk
        env.update(HMB_HEADER_0130_CANDIDATE=str(overlay), HMB_STOCK_EDITOR_0130_SOURCE=str(stock), HMB_LIFECYCLE_REPORT_DIR=str(TMP))
        subprocess.run(["node", str(TESTS / "HMB_Editor_0130_Integrated_Header_Regression.mjs")], env=env, cwd=TMP, check=True, timeout=170)
        result = json.loads((TMP / "header-0130.json").read_bytes())
        print(json.dumps(result, ensure_ascii=False))
        write_result("14-header", {"scope": f"Installed {match[2]} editor overlay in an isolated fixture. In-memory callbacks only.", **result})
        return
    sdk_env = env.copy()
    for key in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                "XDG_STATE_HOME", "XDG_CACHE_HOME", "GTN_CONFIG_WORKSPACE_DIRECTORY", "GTN_ENGINE_CONFIG_DIR",
                "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR"):
        (TMP / key).mkdir(exist_ok=True)
        sdk_env[key] = str(TMP / key)
    if args.task=="native":
        sdk_env["HMB_BUTTON_NATIVE_PROBE"]="1"
    subprocess.run([str(python), "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), "sdk-worker"],
                   env=sdk_env, cwd=TMP, check=True, timeout=120)
    data = json.loads(SDK.read_bytes())
    if args.task=="native":
        assert len(data["native"])==7
        print(json.dumps(data["native"], ensure_ascii=False))
        write_result("24-native",{"host":host,"scope":"SDK on_click trait dispatch with mocked side effects. No native GUI click claim.",
          "guards":data["guards"],"native_buttons":data["native"]})
        return
    if args.task == "13":
        rows, py = static_inventory()
        summary = {"scope": "Source markers are discovery leads, not unique controls or behavioral assertions. SDK bindings use the isolated installed Python.",
                   "host": host, "sdk_guards": data["guards"], "nodes": [r["class_name"] for r in DESC["nodes"]],
                   "widgets": [r["name"] for r in DESC["widgets"]], "source_markers": rows, "python_sites": py,
                   "bindings": [{k: row[k] for k in ("name", "node", "parameter", "binding")} for row in data["widgets"]],
                   "sdk_parameter_buttons": data["native"]}
        print({k: r["count"] for k, r in rows.items()})
        print(json.dumps(data["native"], ensure_ascii=False))
        print({k: r["sites"] for k, r in py.items()})
        print("guards", data["guards"])
        print("widget bindings", [(r["node"], r["parameter"]) for r in data["widgets"]])
        write_result("13-inventory", summary)
        return
    if args.inspect:
        env["HMB_BUTTON_INSPECT"] = "1"
    if args.task=="24-media":
        ffmpeg=next((ROOT/".venv/Lib/site-packages/imageio_ffmpeg/binaries").glob("ffmpeg*.exe"))
        subprocess.run([str(ffmpeg),"-nostdin","-loglevel","error","-f","lavfi","-i","color=c=navy:s=96x64:d=2:r=24",
            "-c:v","libx264","-threads","1","-pix_fmt","yuv420p","-movflags","+faststart",str(TMP/"color.mp4")],
            cwd=TMP,env=env,check=True,timeout=12)
    env["HMB_BUTTON_SCENARIO"] = args.scenario
    subprocess.run(["node", str(ROOT / "tools/audit_hmb_button_surfaces.mjs"), args.task],
                   env=env, cwd=TMP, check=True, timeout=2700)
    if not args.inspect:
        write_result(args.task, json.loads((TMP / "result.json").read_bytes()))


if __name__ == "__main__":
    main()
