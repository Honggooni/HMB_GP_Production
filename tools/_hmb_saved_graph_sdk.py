"""Isolated child of audit_hmb_saved_graphs.py. Never run on a live profile."""
from __future__ import annotations

import asyncio
import collections
from contextlib import ExitStack, nullcontext
import importlib
from importlib.metadata import version
import json
import ntpath
import os
from pathlib import Path
import re
import shutil
import socket
import sys
import time
import traceback
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_hmb_saved_graphs import BASE, REQUESTS, STANDARD, ast_plan, check, digest, write_json
from hmb_review_upstream import REVIEWED_DESKTOP_COMPONENTS

WORK = Path(os.environ["HMB_RUN_TEMP"]).resolve(strict=True)
ROOT = Path(os.environ["HMB_MODE_TEST_LIBRARY_ROOT"]).resolve(strict=True)
STD = Path(os.environ["HMB_STANDARD_LIBRARY_ROOT"]).resolve(strict=True)
PHASE, MODE, *SAMPLES = sys.argv[1:]
check(WORK.parent.name.startswith("hmb-qa-") and WORK == Path.cwd() and WORK.name == PHASE
      and PHASE in ("open", "reopen") and sys.flags.isolated and sys.dont_write_bytecode, "private_profile")
check(all(Path(os.environ[k]).is_relative_to(WORK) for k in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
                                                             "GTN_CONFIG_WORKSPACE_DIRECTORY")), "live_profile")
check(ROOT in (BASE, STD.parent / "HMB_GP_Production"), "unexpected_library")
check(REVIEWED_DESKTOP_COMPONENTS.get(os.environ["HMB_AUDIT_DESKTOP"]) == tuple(
    version(name) for name in ("griptape_nodes", "griptape_nodes_engine", "griptape_nodes_editor_dist")),
    "unexpected_sdk")
sys.path.insert(0, str(BASE / "resources/tests"))
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / ".venv/Lib/site-packages"))
state = dict(phase=PHASE, cases={}, passed=False, denials=[], offline_path_checks=0)
PICKER_AB = MODE in ("picker", "picker_ab")
picker_methods = []
now = time.perf_counter
started = now()


def ms(t):
    return round((now() - t) * 1000, 2)


def fail(code):
    state["denials"].append(code)
    state.setdefault("stacks", []).append([(Path(f.filename).name, f.lineno, f.name)
                                           for f in traceback.extract_stack(limit=6)[:-2]])
    raise RuntimeError("blocked")


# The SDK lives on the system drive. The reviewed checkout may live on
# another local drive after relocation. Do not admit siblings or project shares.
_CHECKOUT = os.path.normcase(str(BASE))


def local_checkout(path):
    return path == _CHECKOUT or path.startswith(_CHECKOUT + os.sep)


def offline_path(p, write=False):
    if p is None or isinstance(p, int):
        return
    raw = os.fsdecode(p)
    if raw.lower() in {"nul", r"\\.\nul"}:
        return
    path = os.path.normcase(os.path.abspath(raw)).removeprefix("\\\\?\\")
    if write and not path.startswith(os.path.normcase(str(WORK.parent)) + os.sep):
        fail("write_outside_temp")
    if (not path.startswith("c:\\") and not local_checkout(path) or
            path.startswith(os.path.normcase(str(STD.parent.parent)) + os.sep)
            and not any(path == d or path.startswith(d + os.sep) for d in (str(ROOT).lower(), str(STD).lower()))):
        state["offline_path_checks"] += 1
        raise FileNotFoundError("offline")


def install_guard():
    # urllib3 probes ::1 at import when an IPv6 stack is advertised.
    socket.has_ipv6 = False
    real_which = shutil.which
    shutil.which = lambda cmd, *a, **kw: (None if cmd == "nvidia-smi" else real_which(cmd, *a, **kw))
    def audit(name, args):
        if name == "open":
            offline_path(args[0], (args[2] or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC))
        elif name in {"os.listdir", "os.scandir", "os.chdir"}:
            offline_path(args[0])
        elif name in {"os.remove", "os.mkdir", "os.rmdir", "os.chmod", "os.truncate", "shutil.rmtree"}:
            offline_path(args[0], True)
        elif name == "os.rename":
            offline_path(args[0], True)
            offline_path(args[1], True)
        elif name in {"os.link", "os.symlink", "os.system", "os.startfile", "os.exec", "os.spawn",
                      "os.posix_spawn", "webbrowser.open", "socket.sendto", "socket.gethostbyaddr"}:
            fail(name)
        elif name == "subprocess.Popen":
            f = sys._getframe(1)
            while f:
                if f.f_code.co_name == "_syscmd_ver" and Path(f.f_code.co_filename).name == "platform.py":
                    return
                f = f.f_back
            fail(name)
        elif name in {"socket.connect", "socket.bind"}:
            f = sys._getframe(1)
            while f:
                if f.f_code.co_name in ("socketpair", "_fallback_socketpair", "_has_ipv6", "has_dualstack_ipv6") and Path(f.f_code.co_filename).name == "socket.py":
                    return
                f = f.f_back
            fail(name)
        elif name in {"socket.getaddrinfo", "socket.gethostbyname"} and args[0] not in (None, "127.0.0.1", "::1"):
            fail(name)
        elif name == "exec" and (args[0].co_filename.endswith(".data") or
                                 args[0].co_filename.lower().startswith(str(WORK.parent).lower())):
            fail("workflow_code_execution")
    sys.addaudithook(audit)
    for call in ("stat", "lstat", "access"):
        orig = getattr(os, call)
        def guarded(p, *args, _orig=orig, **kwargs):
            if isinstance(p, (str, bytes, os.PathLike)):
                path = os.fsdecode(p)
                if path.startswith(("\\\\", "//")) or (path[1:2] == ":" and path[0].lower() != "c"):
                    offline_path(p)
            return _orig(p, *args, **kwargs)
        setattr(os, call, guarded)
    # CPython on Windows can call GetFinalPathNameByHandle and fast-path file
    # predicates without an open/stat audit event. Keep non-local paths lexical.
    for call in ("realpath", "exists", "lexists", "isfile", "isdir", "islink", "isjunction"):
        orig = getattr(ntpath, call, None)
        if orig is None:
            continue
        def local_only(p, *args, _orig=orig, _call=call, **kwargs):
            if isinstance(p, (str, bytes, os.PathLike)):
                raw = os.fsdecode(p).removeprefix("\\\\?\\")
                if raw.startswith(("//", "\\\\")) or (raw[1:2] == ":" and raw[0].lower() != "c"
                        and not local_checkout(ntpath.normcase(ntpath.abspath(raw)))):
                    state["offline_path_checks"] += 1
                    if _call == "realpath":
                        if kwargs.get("strict") and ntpath.dirname(raw) != raw:
                            raise FileNotFoundError("offline")
                        return ntpath.normpath(p)
                    return False
            return _orig(p, *args, **kwargs)
        setattr(ntpath, call, local_only)


def register(engine, host, guards):
    import _hmb_library_bootstrap as boot
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.managers.library.module_loading import LibraryModuleLoading
    schema = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_bytes())
    for method in ("_hmb_coordinate_environment_repair", "_hmb_coordinate_native_editor_update"):
        guards.enter_context(mock.patch.object(boot, method, return_value={"status": "test_guard"}))
    guards.enter_context(mock.patch.object(boot._Registration, "start_web_worker", lambda _self: None))
    advanced = boot.HMBProductionLibrary()
    library = LibraryRegistry.generate_new_library(schema, advanced_library=advanced)
    loader = LibraryModuleLoading(engine)
    modules = {}
    def lazy(definition, std=False):
        name = definition.class_name
        if name not in modules:
            if std:
                m = importlib.import_module(definition.file_path[:-3].replace("/", "."))
            else:
                m = loader.load_module_from_file(ROOT / definition.file_path, schema.name)
            cls = getattr(m, name)
            if name == "HMBVideoPickerLibrary" and PICKER_AB:
                import _hmb_saved_graph_picker_trial as picker_trial
                picker_methods.extend(picker_trial.setup(m, guards, state.setdefault("picker_candidate", {})))
            for fn in ("process", "aprocess"):
                guards.enter_context(mock.patch.object(cls, fn, host.deny, create=True))
            if name == "HMBImageAssetLibrary":
                guards.enter_context(mock.patch.object(cls, "_schedule_catalog_scan", return_value=False))
                if MODE in ("candidate", "picker_ab"):
                    from _hmb_saved_graph_asset_trial import load_trial
                    replacement = load_trial(m, state.setdefault("asset_candidate", {}))
                    guards.enter_context(mock.patch.object(m, "_normalize_asset", replacement))
            if name == "LoadImage":
                for fn in ("_extract_mask_if_possible", "_update_image_controls"):
                    guards.enter_context(mock.patch.object(cls, fn, return_value=None, create=True))
            modules[name] = cls
        return modules[name]
    for definition in schema.nodes:
        library.register_lazy_node_type(definition.class_name, definition.metadata, lambda d=definition: lazy(d))
    advanced.before_library_nodes_loaded(schema, library)
    guards.callback(advanced.before_library_unregistered, schema, library)
    std = LibrarySchema.model_validate_json((STD / "griptape_nodes_library.json").read_bytes())
    standard = LibraryRegistry.generate_new_library(std)
    for d in std.nodes:
        if d.class_name in STANDARD:
            standard.register_lazy_node_type(d.class_name, d.metadata, lambda definition=d: lazy(definition, True))
    return boot._migration_module()


def inject_builder(expected, plan, row):
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
    from griptape_nodes.retained_mode.events.flow_events import CreateFlowRequest
    from griptape_nodes.retained_mode.events.library_events import RegisterLibraryFromFileRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest, SetLockNodeStateRequest
    from griptape_nodes.retained_mode.events.parameter_events import (AddParameterToNodeRequest,
        AlterParameterDetailsRequest, SetParameterValueRequest, AlterParameterGroupDetailsRequest)
    from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
    from griptape_nodes.serialization.values import decode_value
    kinds = {t.__name__: t for t in (CreateConnectionRequest, CreateFlowRequest, RegisterLibraryFromFileRequest,
             CreateNodeRequest, SetLockNodeStateRequest, AddParameterToNodeRequest,
             AlterParameterDetailsRequest, SetParameterValueRequest, AlterParameterGroupDetailsRequest)}
    check(kinds.keys() == REQUESTS, "allowlist")
    async def build():
        symbols = {}
        stack = []
        timing = collections.Counter()
        failed = collections.Counter()
        requests = 0
        try:
            for name, fields, out, attr in plan:
                if name == "begin":
                    manager = GriptapeNodes.ContextManager()
                    ctx = manager.flow(symbols[out]) if fields == "flow" else manager.node(symbols[out])
                    ctx.__enter__()
                    stack.append(ctx)
                elif name == "end":
                    stack.pop().__exit__(None, None, None)
                else:
                    t = now()
                    kwargs = {k: symbols[v] if mode == "var" else decode_value(v) if mode == "value" else v
                              for k, (mode, v) in fields.items()}
                    result = await GriptapeNodes.ahandle_request(kinds[name](**kwargs))
                    requests += 1
                    if not result.succeeded():
                        failed[name] += 1
                    if out:
                        symbols[out] = getattr(result, attr)
                    timing[name] += now() - t
        except Exception as exc:
            row["builder_error"] = [type(exc).__name__, name, requests]
            raise
        finally:
            for ctx in reversed(stack):
                ctx.__exit__(None, None, None)
            row.update(requests=requests, rejected=dict(failed),
                       request_ms={k: round(v * 1000, 2) for k, v in timing.items()})
    def intercept(content, namespace):
        check(content == expected and namespace["__name__"] == "__gtn_workflow__", "unexpected_workflow")
        namespace["build_workflow"] = build
        row["declarative_dispatch"] = True
    return intercept

def measure(operation, row, key):
    """Only profile the isolated SDK, never the source parser or network copies."""
    import contextlib
    import cProfile
    import pstats
    @contextlib.contextmanager
    def collect():
        if MODE == "persist" and operation in {"serialize", "save"}:
            from griptape_nodes.retained_mode.managers.workflow.codegen import WorkflowCodeGenerator
            with ExitStack() as hooks:
                spans = collections.Counter()
                calls = collections.Counter()
                def capture(owner, method, label):
                    original = getattr(owner, method)
                    def wrapped(*a, **kw):
                        t = now()
                        try:
                            return original(*a, **kw)
                        finally:
                            spans[label] += now() - t
                            calls[label] += 1
                    hooks.enter_context(mock.patch.object(owner, method, wrapped))
                capture(WorkflowCodeGenerator, "generate_workflow_file_content", "sdk_codegen")
                names = set()
                for m in tuple(sys.modules.values()):
                    if m is None:
                        continue
                    path = vars(m).get("__file__") if hasattr(m, "__dict__") else None
                    if not path or not isinstance(path, str) or not path.startswith(str(ROOT)):
                        continue
                    cls = vars(m).get(Path(path).stem)
                    if not isinstance(cls, type) or cls in names or cls.__name__ not in (
                            "HMBVideoPickerLibrary", "HMBImageAssetLibrary", "HMBAgentLibrary",
                            "HMBPromptLibrary", "HMBSeedanceGeneration", "HMBSoundLibrary", "HMBColorLUTLibrary"):
                        continue
                    names.add(cls)
                    capture(cls, "__init__", cls.__name__)
                    if cls.__name__ == "HMBVideoPickerLibrary":
                        for fn in ("_find_mayabatch", "_find_blender", "_resolve_readable_video_reference"):
                            capture(m, fn, fn)
                t = now()
                yield
                row.setdefault("costs", {})[operation] = {
                    "elapsed_ms": ms(t),
                    "calls": dict(calls),
                    "wall_ms": {label: round(s * 1000, 3) for label, s in spans.items()},
                }
            return
        if MODE != "profile":
            yield
            return
        with cProfile.Profile() as profile:
            yield
        data = []
        stats = pstats.Stats(profile).stats
        callers = []
        for (path, line, fn), (direct, calls, own, total, parents) in stats.items():
            leaf = Path(path).name
            if not (leaf.startswith(("HMB", "_hmb")) or leaf in {"copy.py", "values.py", "codegen.py",
                    "saving.py", "running.py", "commands.py", "encoder.py", "decoder.py", "parameter_manager.py"}):
                continue
            if leaf == Path(__file__).name or not re.fullmatch(r"[<>\w.-]+", fn):
                continue
            data.append([leaf, line, fn, calls, round(own * 1000, 1), round(total * 1000, 1)])
            if fn in {"_parse_mapping", "_normalize_state", "_json_text", "_current_state",
                      "_widget_assignment_digest", "_normalize_asset", "_hmb_shot_manager_export"}:
                for (caller, lineno, func), (_, count, _, elapsed) in parents.items():
                    if elapsed >= 0.01 and re.fullmatch(r"[<>\w.-]+", func):
                        callers.append([leaf, fn, Path(caller).name, lineno, func, count, round(elapsed*1000, 2)])
        row.setdefault("profiler", {})[operation] = dict(
            own=sorted(data, key=lambda x: -x[4])[:15], total=sorted(data, key=lambda x: -x[5])[:20],
            callers=sorted(callers, key=lambda x: -x[-1])[:30])
    return collect()


def fingerprints(plan, fields_by_key=None):
    """Aggregate UUID bindings and persisted references without emitting their values."""
    groups = collections.defaultdict(set)
    node_names = {}
    owners = {}
    def include(group, item, family):
        groups[group].add(item)
        if fields_by_key is not None:
            field = param if re.fullmatch(r"(HMB|SHOT)_[A-Z_0-9]{1,60}", param) else "other"
            fields_by_key[(group, item)] = (field, family)
    for kind, fields, symbol, _ in plan:
        if kind == "CreateNodeRequest":
            who = node_names[symbol] = fields["node_name"][1]
            groups["nodes"].add((who, fields["node_type"][1]))
            if fields["node_type"][1] == "HMBSeedanceGeneration":
                owners[who] = {}
        if kind == "CreateConnectionRequest":
            groups["wires"].add(tuple(node_names[fields[k + "_node_name"][1]] + "\0" +
                                      fields[k + "_parameter_name"][1] for k in ("source", "target")))
        if kind != "SetParameterValueRequest":
            continue
        name = node_names.get(fields["node_name"][1], fields["node_name"][1])
        param = fields["parameter_name"][1]
        value = fields["value"][1]
        if param == "HMB_PICKER_STATE" and isinstance(value, str):
            value = json.loads(value)
            check(isinstance(value, dict), "picker snapshot type")
        if name in owners and not fields.get("is_output", ("raw", False))[1]:
            owners[name][param] = value
        def portable(path):
            path = str(path or "").replace("\\", "/").casefold()
            if path.startswith("//") and os.environ.get("HMB_AUDIT_SHARE_SHA256"):
                parts = path.split("/", 4)
                if len(parts) == 5 and digest("/".join(parts[:4]).encode("utf8")) == os.environ["HMB_AUDIT_SHARE_SHA256"]:
                    return "p:/" + parts[4]
            return path
        if param == "HMB_PICKER_STATE" and isinstance(value, dict):
            for ix, video in enumerate(value.get("videos", [])):
                uid = video.get("video_uid") or video.get("source_uid")
                groups["video_cards"].add((name, ix, uid, portable(video.get("video_path"))))
                if video.get("project_video_path"):
                    groups["card_project_paths"].add((name, uid, portable(video["project_video_path"])))
            for shot in value.get("shot_selections") or []:
                groups["selected_videos"].add((name, shot.get("shot_uuid"),
                                                tuple(shot.get("selected_source_uids", []))))
        if param == "HMB_SOUND_UI_STATE" and isinstance(value, dict):
            for track in value.get("tracks") or []:
                groups["audio_tracks"].add((name, track.get("instance_id"), portable(track.get("relative_path"))))
        if "DRAFT" in param and value and param != "HMB_SITE_FOLDER_DRAFT":
            groups["draft_fields"].add((name, param, json.dumps(value, sort_keys=True)))
        def visit(v, nested=()):
            if isinstance(v, str) and v.startswith(("{", "[")):
                try:
                    v = json.loads(v)
                except ValueError:
                    pass
            if isinstance(v, dict):
                for key, item in v.items():
                    if item and isinstance(item, str):
                        if key in ("shot_uuid", "bound_shot_uuid"):
                            include("shot_ids", (name, item), key)
                            groups["all_shots"].add(item)
                            if v.get("channel_uuid"):
                                include("routes", (name, v["channel_uuid"], item), key)
                                groups["all_routes"].add((v["channel_uuid"], item))
                        elif key in ("task_id", "job_id", "draft_job_id", "provider_job_id", "receipt_id"):
                            include("receipts", (name, key, item), key)
                            groups["all_receipts"].add((key, item))
                        elif key in ("video_path", "video_url", "media_path", "image_path", "audio_path",
                                     "relative_path", "source_path", "original_path", "output_path", "file_path"):
                            include("media", (name, key, item), key)
                            groups["all_media"].add(item)
                            preview = (param == "HMB_PICKER_STATE" and
                                       ((key == "video_url" and re.match(r"^https?://(localhost|127\.0\.0\.1)[:/]", item))
                                        or (key == "video_path" and not nested)))
                            browser = param == "HMB_SOUND_UI_STATE" and nested == ("assets",)
                            output = (param == "PICKER_OUT" and fields.get("is_output", ("raw", False))[1]
                                      and key == "video_path" and item.startswith("{inputs}"))
                            if output:
                                groups["published_cards"].add((name, v.get("video_uid") or v.get("source_uid"),
                                                               portable(v.get("project_video_path"))))
                            if not (preview or browser or output):
                                groups["authored_media"].add((key, portable(item)))
                    visit(item, (*nested, key))
            elif isinstance(v, list):
                for item in v:
                    visit(item, nested)
        visit(value)
    for active in owners.values():
        pages = (active.get("HMB_GENERATOR_SHOT_STATES") or {}).get("pages", {})
        for record in [active, *pages.values()]:
            owner = record.get("HMB_SEEDANCE_DRAFT_OWNER")
            if not owner:
                continue
            groups["draft_owners"].add(owner)
            recovery = record.get("HMB_SEEDANCE_RECOVERY") or {}
            if recovery.get("journal_id") or recovery.get("task_id"):
                groups["journal_owners"].add((owner, recovery.get("journal_id"), recovery.get("task_id")))
            for field in ("HMB_SEEDANCE_DRAFT_SOURCE", "HMB_SEEDANCE_DRAFT_SOURCES", "draft_job_id"):
                if record.get(field):
                    groups["draft_owned_fields"].add((owner, field, json.dumps(record[field], sort_keys=True)))
    return groups


def compare(a, b):
    return {k: [len(a[k]), len(b[k]), len(a[k] - b[k]), len(b[k] - a[k])] for k in sorted(set(a) | set(b))}


def difference_detail(a, b, locations):
    details = collections.Counter()
    for group in ("media", "receipts", "shot_ids", "routes"):
        for item in a[group] - b[group]:
            field, family = locations[(group, item)]
            value = item[-1]
            category = ("inline" if value.startswith("data:") else "address" if "://" in value
                        else "token" if value.startswith("{") else "file")
            details[(group, field, family, category, value in b["all_media"])] += 1
    return [[*keys, count] for keys, count in details.items()]


def live_structure(engine, flow):
    nodes = sorted((n.name, type(n).__name__, bool(getattr(n, "locked", False))) for n in flow.nodes.values())
    wires = sorted((c.source_node.name, c.source_parameter.name, c.target_node.name, c.target_parameter.name)
                   for c in engine.flow_manager.get_connections().connections.values())
    return dict(node_count=len(nodes), wire_count=len(wires), proxies=sum(n[1] == "ErrorProxyNode" for n in nodes),
                nodes=digest(json.dumps(nodes).encode()), wires=digest(json.dumps(wires).encode()))


async def visit_tabs(engine, tabs):
    """Replay the editor's graph reads. Measure SDK and wire format, excluding painting."""
    from griptape_nodes.retained_mode.events import converters
    from griptape_nodes.retained_mode.events.base_events import EventResultSuccess
    from griptape_nodes.retained_mode.events.flow_events import (
        GetTopLevelFlowRequest, ListFlowsInFlowRequest, ListNodesInFlowRequest)
    from griptape_nodes.retained_mode.events.node_events import GetAllNodeInfoRequest, GetNodeMetadataRequest

    for turn in range(6):
        for key, owner, expected in tabs:
            state["context"] = [PHASE, key, "switch"]
            reading = state["cases"][key].setdefault("visits", [])
            totals = collections.defaultdict(float)
            by_type = collections.Counter()

            async def read(req, cls=None):
                req.broadcast_result = False
                t = now()
                result = await engine.ahandle_request(req)
                totals["sdk_ms"] += (now() - t) * 1000
                check(result.succeeded(), "tab_read")
                t = now()
                msg = EventResultSuccess(request=req, result=result, request_id="a"*32,
                                         open_workflow_id=owner.workflow_id)
                payload = converters.client.dumps(msg)
                totals["json_ms"] += (now() - t) * 1000
                size = len(payload.encode("utf8"))
                totals["bytes"] += size
                if cls and re.fullmatch(r"HMB[A-Za-z0-9_]{1,65}", cls):
                    by_type[cls] += size
                return result

            with engine.bind_workflow(owner):
                flow = engine.context_manager.get_current_flow()
                check(flow is expected, "wrong_flow")
                nodes = {n.name: type(n).__name__ for n in flow.nodes.values()}
                started_read = now()
                top = await read(GetTopLevelFlowRequest())
                check(top.flow_name == flow.name, "wrong_tab")
                listing = await read(ListNodesInFlowRequest(flow_name=flow.name))
                await read(ListFlowsInFlowRequest(parent_flow_name=flow.name))
                check(set(listing.node_names) == set(nodes), "tab_nodes")
                for request in (GetNodeMetadataRequest, GetAllNodeInfoRequest):
                    for name in listing.node_names:
                        await read(request(node_name=name), nodes[name])
                totals["total_ms"] = ms(started_read)
                check(live_structure(engine, flow) == state["cases"][key]["attempts"][0]["live"], "graph_changed")
                reading.append(dict(round=turn, counts=dict(by_type), **{k: round(v, 2) for k, v in totals.items()}))
                await asyncio.sleep(0)


async def close_checked(engine, owner, row):
    from griptape_nodes.retained_mode.events.context_events import CloseWorkflowRequest
    req = CloseWorkflowRequest(workflow_id=owner.workflow_id)
    req.broadcast_result = False
    result = await engine.ahandle_request(req)
    if not result.succeeded():
        text = str(result.result_details).lower()
        row["close_error"] = [word for word in ("saving", "busy", "running", "workflow", "pending",
            "modified", "unsaved", "dirty", "timeout", "locked", "invalid", "connected", "active",
            "migration", "blocked", "missing", "execution", "not found", "already", "protected",
            "cannot close", "in progress", "waiting", "permission", "error", "cancel", "hmb") if word in text]
        row["close_type"] = type(result).__name__
        check(False, "close_failed")


async def exercise(engine, phase, out):
    import HMB_Seedance_Execution_Mode_Host_Regression as host
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest
    from griptape_nodes.retained_mode.events.workflow_events import (
        RunWorkflowWithCurrentStateRequest, SaveWorkflowFileFromSerializedFlowRequest)
    from griptape_nodes.retained_mode.managers.workflow import running
    engine.event_manager.initialize_queue()
    with ExitStack() as guards:
        if MODE == "tabs":
            # -B suppresses writes but still consumes .pyc files. Give both
            # checkouts a cold module cache for the library and lazy nodes.
            sys.pycache_prefix = str(WORK / "empty-pyc")
            state["cold_module_cache"] = True
        migration = register(engine, host, guards)
        state["sdk_start_ms"] = ms(started)
        if MODE == "assets":
            import HMBImageAssetLibrary as assets
            from _hmb_saved_graph_asset_trial import load_trial, trial
            report = state.setdefault("asset_trial", {})
            replacement = load_trial(assets, report)
            rows = {}
            for key in SAMPLES:
                ops = ast_plan((WORK.parent / "input" / (key + ".data")).read_bytes())
                values = [fields["value"][1] for kind, fields, _, _ in ops
                          if kind == "SetParameterValueRequest" and fields["parameter_name"][1] == "HMB_IMAGE_ASSET_STATE"]
                check(len(values) == 1, "asset_state_count")
                rows[key] = json.loads(values[0])
            trial(rows, assets, replacement, report)
            for key in SAMPLES:
                state["cases"][key] = dict(status=True)
                host.record(key)
            return
        previous = json.loads((WORK.parent / "open/status.json").read_bytes()) if phase == "reopen" else None
        tabs = []
        for index, key in enumerate(SAMPLES):
            state["context"] = [phase, key, "setup"]
            case = state["cases"][key] = dict(attempts=[], cold_sdk=index == 0)
            original = (WORK.parent / "input" / (key + ".data")).read_bytes()
            home = Path(os.environ["GTN_CONFIG_WORKSPACE_DIRECTORY"])
            dest = home / ("input_" + key + ".py")
            new = home / ("saved_" + key + ".py")
            if previous:
                data = (WORK.parent / "open/native-profile/workspace" / new.name).read_bytes()
                check(previous["cases"][key]["saved_sha256"] == digest(data), "changed_saved_bytes")
            else:
                data = original
            dest.write_bytes(data)
            cycles = (4 if MODE in ("timing", "candidate") else 2) if phase == "open" and MODE != "tabs" else 1
            for cycle in range(cycles):
                if MODE in ("timing", "candidate", "persist") or PICKER_AB:
                    second = time.time() % 60
                    if second < 15:
                        await asyncio.sleep(15 - second)
                row = {}
                case["attempts"].append(row)
                state["context"] = [phase, key, "parse"]
                t = now()
                plan = ast_plan(data)
                row["parse_ms"] = ms(t)
                intercept = inject_builder(data.decode("utf8").replace("\r\n", "\n"), plan, row)
                state["context"] = [phase, key, "load"]
                row["wall_start"] = time.time()
                t = now()
                with measure("load", row, key), mock.patch.object(running, "exec", intercept, create=True):
                    result = await engine.ahandle_request(RunWorkflowWithCurrentStateRequest(
                        file_path=str(dest), broadcast_result=False))
                row["open_ms"] = ms(t)
                row["status"] = str(getattr(getattr(result, "status", None), "name", type(result).__name__))
                if not result.succeeded():
                    msg = str(result.result_details)
                    row["reason"] = [s for s in ("HMB_", "복원", "저장", "중입니다", "pending", "busy", "closed", "blocked") if s in msg]
                    row["tags"] = re.findall(r"\[HMB_[A-Z0-9_]{1,45}\]", msg)
                check(result.succeeded() and row.get("declarative_dispatch"), "load_dispatch")
                owner = engine.open_workflows.get(result.workflow_id)
                with engine.bind_workflow(owner):
                    flow = engine.context_manager.get_current_flow()
                    with measure("restore", row, key):
                        await asyncio.sleep(.02)
                        # A save may include nested flows. The SDK protects global load,
                        # save and close while any of them are still being restored.
                        deadline = now() + 45
                        while (migration.pending_flow_names(engine) or migration.flow_migration_inflight(engine)):
                            check(now() < deadline, "migration_timeout")
                            await asyncio.sleep(0.025)
                    row["ready_ms"] = ms(t)
                    row["wall_ready"] = time.time()
                    await asyncio.sleep(.12)
                    row["flows_restoring"] = len(migration.pending_flow_names(engine))
                    row["migration_blocked"] = bool(migration.flow_migration_pending(engine, flow.name)
                                                    or migration.flow_migration_blocked(engine, flow.name))
                    migration_result = migration.last_migration_result(engine, flow.name) or {}
                    row["migration"] = {k: migration_result[k] for k in ("code", "ok", "generator_rows", "executed_nodes")
                                        if k in migration_result and (isinstance(migration_result[k], (int, bool))
                                        or k == "code" and re.fullmatch(r"[a-z_]{1,50}", str(migration_result[k])))}
                    transfer = migration_result.get("generator_rows") or {}
                    if transfer:
                        row["migration"].update(imported_rows=len(transfer["keys"]),
                                                detached_to_only=len(transfer["only_nodes"]))
                    row["live"] = live_structure(engine, flow)
                    if MODE == "tabs":
                        tabs.append((key, owner, flow))
                        continue
                    if phase == "open" and cycle == cycles - 1:
                        state["context"] = [phase, key, "serialize"]
                        t = now()
                        comparison = nullcontext()
                        if PICKER_AB:
                            import _hmb_saved_graph_picker_trial as picker_trial
                            before, commands = await picker_trial.pair(engine, flow, picker_methods, row,
                                                                       rounds=6 if MODE == "picker_ab" else 2)
                            comparison = picker_trial.compare_generation(before, row)
                        else:
                            with measure("serialize", row, key):
                                commands = await engine.ahandle_request(SerializeFlowToCommandsRequest(
                                    flow_name=flow.name, broadcast_result=False))
                        if not commands.succeeded():
                            msg = str(commands.result_details)
                            row["reason"] = [s for s in ("HMB_", "복원", "저장", "중입니다", "pending", "busy", "closed", "blocked") if s in msg]
                            row["tags"] = re.findall(r"\[HMB_[A-Z0-9_]{1,45}\]", msg)
                        check(commands.succeeded(), "serialization")
                        row["serialize_ms"] = ms(t)
                        state["context"] = [phase, key, "save"]
                        t = now()
                        with comparison, measure("save", row, key):
                            await host.asend(engine, SaveWorkflowFileFromSerializedFlowRequest(
                                serialized_flow_commands=commands.serialized_flow_commands, file_name=new.stem,
                                file_path=str(new), display_name="Local QA " + key))
                        row["save_ms"] = ms(t)
                        row["wall_saved"] = time.time()
                        saved = new.read_bytes()
                        case.update(saved_sha256=digest(saved), saved_bytes=len(saved))
                        state["context"] = [phase, key, "verify"]
                        sources, targets = {}, {}
                        a = fingerprints(plan, sources)
                        b = fingerprints(ast_plan(saved), targets)
                        case["preservation"] = compare(a, b)
                        case["published_without_card"] = len(a["published_cards"] - b["card_project_paths"])
                        case["missing"] = difference_detail(a, b, sources)
                        case["added"] = difference_detail(b, a, targets)
                    state["context"] = [phase, key, "close"]
                    row["check_window_overlap"] = any(
                        start + 11 <= row.get("wall_saved", row["wall_ready"]) and start + 15 >= row["wall_start"]
                        for start in range(int(row["wall_start"]) // 60 * 60, int(time.time()) + 1, 60))
                    await asyncio.sleep(.10)
                    await close_checked(engine, owner, row)
                await asyncio.sleep(.10)
                check(engine.open_workflows.find(owner.workflow_id) is None and dest.read_bytes() == data, "close")
            baseline = previous["cases"][key]["attempts"][0]["live"] if previous else case["attempts"][0]["live"]
            strict = {"all_receipts", "all_shots", "all_routes", "nodes", "video_cards", "selected_videos",
                      "audio_tracks", "authored_media", "card_project_paths",
                      "draft_owners", "journal_owners", "draft_owned_fields"}
            case["status"] = (all(a["live"] == baseline and not a["live"]["proxies"] and a["status"] == "GOOD"
                                  and not a["migration_blocked"] and not a["rejected"] for a in case["attempts"])
                              and (not PICKER_AB or phase == "reopen" or (case["attempts"][-1].get("commands_equal")
                                   and case["attempts"][-1].get("byte_equal")))
                              and not case.get("published_without_card")
                              and all(not counts[2] for k, counts in case.get("preservation", {}).items() if k in strict))
            print(key, phase, case["status"], flush=True)
            host.record(key)
        if MODE == "tabs":
            check(len(tabs) == len(SAMPLES), "tab_count")
            await visit_tabs(engine, tabs)
            for key, owner, _ in reversed(tabs):
                state["context"] = [phase, key, "close"]
                with engine.bind_workflow(owner):
                    await close_checked(engine, owner, state["cases"][key]["attempts"][0])
                check(engine.open_workflows.find(owner.workflow_id) is None, "close")
    state["context"] = [phase, "done"]


def main():
    install_guard()
    try:
        import HMB_Seedance_Execution_Mode_Host_Regression as host
        host.run_phase("native", WORK, exercise_flow=lambda engine, _, out: exercise(engine, PHASE, out),
                       use_standard=True, expected_cases=SAMPLES)
        output = json.loads((WORK / "native-result.json").read_bytes())
        state.update({k: output[k] for k in ("forbidden_execution_attempts", "external_or_live_socket_attempts",
                                             "provider_or_paid_calls", "live_graph_actions")})
        state["passed"] = (output["passed"] and not state["denials"] and
                           all(v["status"] for v in state["cases"].values()))
    except BaseException as exc:
        state["error"] = [type(exc).__name__, [(Path(fr.filename).name, fr.lineno, fr.name)
                                              for fr in traceback.extract_tb(exc.__traceback__)[-6:]]]
        if isinstance(exc, ValueError) and re.fullmatch(r"[a-z_]{2,40}", str(exc)):
            state["error"].append(str(exc))
        raise
    finally:
        write_json(WORK / "status.json", state)


if __name__ == "__main__":
    main()
