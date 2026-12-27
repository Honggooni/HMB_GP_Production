"""Offline five-shot Desktop tab benchmark with synthetic data and no live transport.

python -B tools/benchmark_hmb_editor_tabs.py --host <installed-HMB-host> --compare --rounds 5
Both front ends receive identical synthetic responses from the checkout's SDK fixture.
No live workflow or server is involved. A frame is an rAF callback, not a display presentation.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def sdk_fixture() -> None:
    """Called only inside an isolated SDK child with a fresh configuration."""
    import asyncio
    import importlib
    import logging
    from statistics import median
    from time import perf_counter_ns

    blocked = []

    def offline(event, args):
        if event not in {"socket.connect", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo", "socket.gethostbyname"}:
            return
        # Windows asyncio builds a private socketpair for its own wakeups.
        if event == "socket.connect" and sys._getframe(1).f_code.co_name == "_fallback_socketpair" and args[1][0] in ("127.0.0.1", "::1"):
            return
        blocked.append(event)
        raise AssertionError("External transport forbidden in the offline benchmark")

    sys.addaudithook(offline)
    work = Path(os.environ["HMB_RUN_TEMP"]).resolve()
    assert work == Path.cwd().resolve() and work.name.startswith("hmb-qa-")
    sys.path.insert(0, str(ROOT / "resources/tests"))
    import HMB_Saved_Agent_Generator_Connection_Regression as fixture
    from griptape_nodes.retained_mode.engine import engine_scope
    from griptape_nodes.retained_mode.events import converters
    from griptape_nodes.retained_mode.events.base_events import EventResultSuccess
    from griptape_nodes.retained_mode.events.flow_events import GetTopLevelFlowRequest, ListNodesInFlowRequest
    from griptape_nodes.retained_mode.events.node_events import GetAllNodeInfoRequest, GetNodeMetadataRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest

    logging.disable(logging.CRITICAL)
    base = fixture.base
    modules = {kind: importlib.import_module(kind) for kind in base.KINDS}

    async def collect(schema):
        nodes = await fixture.common.setup(engine, modules, work, schema)
        await asyncio.sleep(0.5)
        authoring, edges = fixture.common.authoring(nodes), fixture.common.edges(engine)
        workflow = engine.current_workflow().workflow_id
        flow = base.send(engine, GetTopLevelFlowRequest()).flow_name
        names = base.send(engine, ListNodesInFlowRequest(flow_name=flow)).node_names
        assert len(names) == 10
        payload = {}
        for cls in (GetNodeMetadataRequest, GetAllNodeInfoRequest):
            samples = []
            responses = payload[cls.__name__] = {}
            for trial in range(10):
                handler = encode = size = 0
                for index, name in enumerate(names):
                    request = cls(node_name=name)
                    start = perf_counter_ns()
                    result = base.send(engine, request)
                    handled = perf_counter_ns()
                    event = EventResultSuccess(request=request, result=result, request_id="a" * 32, open_workflow_id=workflow)
                    wire = converters.client.dumps(event)
                    end = perf_counter_ns()
                    handler += handled - start
                    encode += end - handled
                    size += len(wire.encode("utf-8"))
                    if trial == 0:
                        data = json.loads(wire)["result"]
                        data["metadata"]["position"] = {"x": 1200 * (index % 5), "y": 1500 * (index // 5)}
                        responses[name] = data
                if trial:
                    samples.append((handler / 1e6, encode / 1e6, size))
            print(cls.__name__, dict(zip(("handler_ms", "event_json_ms", "bytes"),
                                          [round(median(column), 3) for column in zip(*samples)])), flush=True)
        # The hidden thumbnail bridge reads authority via the SDK setter.
        # An empty acknowledgment causes spurious retries on slower switches.
        asset = modules[base.KINDS[0]]
        node = nodes[base.KINDS[0]]
        read = dict(schema=asset.THUMBNAIL_BRIDGE_SCHEMA, version=1, operation="widget_authority",
                    phase="request", request_id="fixture-read")
        ack = base.send(engine, SetParameterValueRequest(node_name=node.name,
                        parameter_name=asset.THUMBNAIL_PATCH_PARAMETER, value=read)).finalized_value
        assert ack["canonical_node_name"] == node.name and ack["canonical_scope"]["widget_runtime_lease"] == ack["widget_runtime_lease"]
        payload["assetAuthority"] = ack
        assert fixture.common.authoring(nodes) == authoring and fixture.common.edges(engine) == edges
        (work / "responses.json").write_text(json.dumps(payload), encoding="utf-8")

    with engine_scope() as engine, asyncio.Runner() as runner:
        runner.run(fixture.registered_stage(engine, modules, collect))
    assert not (blocked or fixture.FORBIDDEN or fixture.common.ATTEMPTS or base.ATTEMPTS)


def run_hidden(command, **options):
    result = subprocess.run(command, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), text=True,
                            encoding="utf-8", errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            **options)
    print(result.stdout, end="", flush=True)
    result.check_returncode()


def main() -> None:
    from audit_regression_coverage import _sdk_profile, run_workspace
    from hmb_rodong_editor_0130 import build, editor_profile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=5)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--baseline", action="store_true", help="Read the installed editor overlay and installed widgets.")
    modes.add_argument("--candidate", action="store_true", help="Build the editor overlay and read widgets from this checkout.")
    modes.add_argument("--compare", action="store_true", help="Check both against the same SDK responses and compare settled UI.")
    parser.add_argument("--candidate-first", action="store_true", help="Reverse --compare order to check timing drift.")
    parser.add_argument("--trace-mounts", action="store_true", help="Time synchronous mount calls separately from the frame.")
    parser.add_argument("--installed-library", type=Path,
                        default=Path.home() / "Documents/GriptapeNodes/libraries/HMB_GP_Production")
    args = parser.parse_args()
    if args.candidate_first and not args.compare:
        parser.error("--candidate-first requires --compare")
    if not 1 <= args.rounds <= 50:
        parser.error("--rounds must be 1..50")
    host = args.host.resolve(strict=True)
    manifest = json.loads((host / "hmb-host.json").read_text(encoding="utf-8"))
    if (manifest["editor"], manifest["sdk"]) not in {("0.135.0", "0.110.0"), ("0.136.0", "0.111.0")}:
        parser.error("Requires the reviewed Desktop 0.34 or 0.35 host")
    sdk = host / "resources/engine-bundle/python"
    editor = sdk / "Lib/site-packages/griptape_nodes_editor_dist/editor"
    active = "index-hmb-rodong-" + manifest["overlay_sha256"][:16] + ".js"
    entry = (editor / "index-editor.html").read_bytes()
    overlay = (editor / "assets" / active).read_bytes()
    if active.encode() not in entry or sha256(overlay).hexdigest() != manifest["overlay_sha256"]:
        parser.error("Editor entry or installed overlay mismatch")
    standard = os.environ.get("HMB_STANDARD_LIBRARY_ROOT") or str(
        Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard")
    with run_workspace() as (work, env):
        _sdk_profile(work, env)
        env.update(HMB_STANDARD_LIBRARY_ROOT=standard, HMB_GRIPTAPE_STANDARD_LIBRARY_PATH=standard,
                   HMB_MODE_TEST_LIBRARY_ROOT=str(ROOT), HMB_IMAGE_PROJECTS_ROOT=str(work / "images"),
                   PYTHONNOUSERSITE="1", HOME=env["USERPROFILE"], XDG_STATE_HOME=str(work / "state"),
                   XDG_DATA_HOME=str(work / "data"), PYTHONUTF8="1")
        launch = "import sys; sys.path.insert(0,sys.argv[1]); from benchmark_hmb_editor_tabs import sdk_fixture; sdk_fixture()"
        run_hidden([sdk / "python.exe", "-B", "-X", "utf8", "-c", launch, Path(__file__).resolve().parent],
                   cwd=work, env=env, timeout=200)
        results = {}
        order = ["baseline", "candidate"] if args.compare else ["baseline" if args.baseline else "candidate"]
        if args.candidate_first:
            order.reverse()
        for mode in order:
            source = ROOT if mode == "candidate" else args.installed_library.resolve(strict=True)
            bundle = build((editor / "assets" / editor_profile(entry).bundle).read_bytes()) if mode == "candidate" else overlay
            (work / "overlay.js").write_bytes(bundle)
            print("Desktop", manifest["desktop"], mode, sha256(bundle).hexdigest(), "widgets", source / "widgets", flush=True)
            config = dict(root=str(ROOT), library=str(source), editor=str(editor), active=active,
                          rounds=args.rounds, trace=args.trace_mounts, candidate=mode == "candidate", sdk=manifest["sdk"])
            node_env = dict(os.environ, TEMP=str(work), TMP=str(work), TMPDIR=str(work), HMB_RUN_TEMP=str(work))
            run_hidden(["node", "--input-type=module", "-"], cwd=work, env=node_env,
                       input="const cfg=" + json.dumps(config) + ";\n" + PROBE, timeout=100 + 20 * args.rounds)
            results[mode] = json.loads((work / "settled.json").read_text(encoding="utf-8"))
        if args.compare:
            for iteration, (before, after) in enumerate(zip(results["baseline"], results["candidate"], strict=True)):
                for key in sorted(set(before) | set(after)):
                    if before.get(key) != after.get(key):
                        raise AssertionError(f"Switch {iteration} {key} mismatch: {before.get(key)!r} -> {after.get(key)!r}")
            print(f"Matched settled geometry and recovery state for {len(results['candidate'])} switches")
    assert not work.exists()
    print("workspaceRemoved", True)


PROBE = r"""
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

const {nativeTestPlaywright, nativeTestBrowserPath} = await import(
  pathToFileURL(path.join(cfg.root, 'resources/tests/_hmb_native_editor_fixture.mjs')).href);
const readJson = file => JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
const origin = 'http://127.0.0.1:12732';
const fixture = readJson('responses.json');
const library = readJson(path.join(cfg.library, 'griptape-nodes-library.json'));
// Pin widget bytes before the first switch. Repeated mounts must never see a
// mixture of two builds when someone edits the checkout during a benchmark.
const files = new Map();
const widgetHash = createHash('sha256');
for(const {path:file} of library.widgets) {
  assert.match(file, /^widgets\/[\w.-]+\.js$/);
  const data = fs.readFileSync(path.join(cfg.library,file));
  files.set('/' + file,data);
  widgetHash.update(file).update(data);
}
console.log('widgetSetSha256', widgetHash.digest('hex'));
const lib = {
  library_metadata_details: {metadata: {}}, category_details: {categories: []},
  node_type_name_to_node_metadata_details: Object.fromEntries(library.nodes.map(n => [n.class_name, {metadata:n.metadata}])),
  widgets: library.widgets.map(w => ({name:w.name, bundle_url:origin + '/' + w.path, description:w.description})),
};

// Use the same Desktop handshake as the Rodong launch regression. Every request
// is answered in this document, including writes, which are acknowledged only.
function parentBridge(sdk, fixture, lib) {
  const origin = location.origin;
  window.calls = [];
  const workflows = [1,2].map(i => ({workflow_id:'00000000-0000-4000-8000-00000000013' + (i+1),
    name:'workflow_' + i, display_name:'workflow_' + i, is_saved:true}));
  // Use the same node names in every tab but distinguish lease owners.
  // A request sent *to* the right workflow can still originate in a retired
  // widget. Preserve the SDK's nested JSON strings as well as typed values.
  const owner = fixture.assetAuthority.runtime_instance_id;
  if (!owner || owner.length < 8) throw Error('Missing synthetic widget identity');
  const byTab = new Map(workflows.map(({workflow_id}, i) => [workflow_id,
    JSON.parse(JSON.stringify(fixture).replaceAll(owner,owner.slice(0,-2)+String(i).padStart(2,'0')))]));
  const results = {
    ListOpenWorkflowsRequest:{open_workflows:workflows},
    GetTopLevelFlowRequest:{flow_name:'main'}, GetWorkflowMetadataRequest:{metadata:{}},
    HMBShotBasketRequest:{data:{status:'empty', flow_name:'main', projects:[], shots:[]}},
    ListFlowsInWorkflowRequest:{flow_names:['main']}, ListFlowsInFlowRequest:{flow_names:[]},
    ListNodesInFlowRequest:{node_names:Object.keys(fixture.GetAllNodeInfoRequest)},
    ListConnectionsForFlowRequest:{connections:[]},
    ListRegisteredLibrariesRequest:{libraries:['HMB_GP_Production']}, GetAllInfoForLibraryRequest:lib,
    GetFlowStateRequest:{control_nodes:[], resolving_nodes:[], involved_nodes:[]}, ListRunsRequest:{runs:[]},
  };
  addEventListener('message', ({data, source, origin:sender}) => {
    if(sender !== origin || source !== document.querySelector('iframe')?.contentWindow || !data) return;
    const send = message => source.postMessage(message, origin);
    if(data.type === 'IFRAME_READY') {
      send({type:'IFRAME_READY_ACK', requestId:data.requestId, config:{parentOrigin:origin, apiBaseUrl:origin,
        wsUrl:'ws://127.0.0.1:12732/ws', sessionId:'fixture-session'}, user:{id:'fixture'}, isAuthenticated:true});
      send({type:'CONNECTION_STATE', isConnected:true});
      send({type:'SESSION_STATE', sessionId:'fixture-session', connectionState:'connected', isBeating:true,
        engineVersion:sdk, engineReady:true, engineGeneration:1, engineRunId:'fixture-run', engineOs:'windows',
        responseTopic:'fixture-response'});
      send({type:'ENGINE_STATE', engines:[]});
    } else if(data.type === 'API_REQUEST') {
      send({type:'API_RESPONSE', requestId:data.requestId, status:200, statusText:'OK',
        headers:{'content-type':'application/json'}, body:'{}'});
    } else if(data.type === 'WS_SEND') {
      const req = data.data?.payload;
      if(!req) return;
      const type = req.request_type, args = req.request ?? req.payload ?? {};
      calls.push({type, t:performance.now(), workflow:req.open_workflow_id, name:args.node_name, parameter:args.parameter_name});
      const graph = byTab.get(req.open_workflow_id) ?? fixture;
      let dataResult = graph[type]?.[args.node_name] ?? results[type] ?? {};
      if (type === 'SetParameterValueRequest' && args.parameter_name === 'HMB_IMAGE_ASSET_THUMBNAIL_PATCH' &&
          args.value?.operation === 'widget_authority') {
        const sender = workflows.find(tab =>
          byTab.get(tab.workflow_id).assetAuthority.runtime_instance_id === args.value.runtime_instance_id);
        if (args.node_name !== graph.assetAuthority.canonical_node_name || !sender)
          throw Error('Unexpected thumbnail authority owner');
        // This setter carries a read-only lease query. Track it separately
        // from writes so skipping an obsolete mount cannot hide an edit.
        calls.at(-1).authorityRead = true;
        calls.at(-1).sender = sender.workflow_id;
        dataResult = {finalized_value:{...graph.assetAuthority, request_id:args.value.request_id,
          request_runtime_instance_id:args.value.runtime_instance_id}};
      }
      send({type:'WS_EVENT', subscriptionId:req.request_id, eventType:'RequestSuccess',
        data:dataResult, request:req, resultType:'success',
        openWorkflowId:req.open_workflow_id});
    }
  });
}

const browser = await nativeTestPlaywright().chromium.launch({headless:true, executablePath:nativeTestBrowserPath(),
  args:['--disable-background-networking','--disable-extensions','--disable-component-update','--disable-sync',
        '--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND']});
try {
  const page = await browser.newPage({viewport:{width:1480,height:920}, serviceWorkers:'block', offline:true});
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.routeWebSocket('**/*', ws => ws.close());
  await page.route('**/*', route => {
    const u = new URL(route.request().url()), file = path.basename(u.pathname);
    if (u.origin !== origin) return route.abort();
    if (u.pathname === '/') {
      const args = JSON.stringify([cfg.sdk, fixture, lib]).replace(/</g, '\\u003c');
      return route.fulfill({contentType:'text/html', body:'<!doctype html><script>(' + parentBridge +
        ')(...' + args + ')</script><iframe style="width:100%;height:96vh;border:0" src="/index-editor.html"></iframe>'});
    }
    if (u.pathname === '/index-editor.html') return route.fulfill({path:path.join(cfg.editor,file)});
    if (files.has(u.pathname)) {
      if(cfg.trace && !u.search) return route.fulfill({contentType:'text/javascript', body:
        'import mount from ' + JSON.stringify(u.pathname + '?source') + ';' +
        'export default (el,props)=>{const start=performance.now();try{return mount(el,props)}finally{' +
        '(window.mounts??=[]).push([props.parameterName,performance.now()-start]);}}'});
      return route.fulfill({contentType:'text/javascript', body:files.get(u.pathname)});
    }
    if (u.pathname !== '/assets/' + file) return route.abort();
    const asset = file === cfg.active ? 'overlay.js' : path.join(cfg.editor,'assets',file);
    return fs.existsSync(asset) ? route.fulfill({path:asset}) : route.abort();
  });
  await page.goto(origin, {waitUntil:'load', timeout:20000});
  // Editor 0.135 has no agent-tour attribute. Both reviewed editors expose
  // the same Open workflows tablist and the actual workflow ID on its tabs.
  const workflowTab = '[role="tablist"][aria-label="Open workflows"] [role="tab"][data-workflow-id]';
  await page.waitForFunction(selector => {
    const doc = document.querySelector('iframe')?.contentDocument;
    return doc?.querySelectorAll(selector).length === 2 &&
      doc.querySelectorAll('.react-flow__node').length === 10 && doc.querySelector('[data-gallery-retrieve]') !== null;
  }, workflowTab, {timeout:20000});
  await page.waitForTimeout(800);
  const warm = [], snapshots = [];
  for(let round=0; round<=cfg.rounds; round++) {
    const expected = '00000000-0000-4000-8000-00000000013' + (3 - round%2);
    const outcome = await page.evaluate(async ({selector, expected}) => {
      const frame = document.querySelector('iframe').contentWindow, doc = frame.document;
      const target = doc.querySelector(selector + '[data-workflow-id="' + expected + '"]');
      const old = doc.querySelector('.react-flow__node');
      if (!old || !target || target.getAttribute('aria-selected')==='true') throw Error('Unexpected initial tab');
      calls.length = 0;
      frame.mounts = [];
      const start = performance.now(), times = {};
      const observer = new MutationObserver(() => {
        if (!times.dom && !old.isConnected && target.getAttribute('aria-selected')==='true' &&
            doc.querySelectorAll('.react-flow__node').length === 10) times.dom = performance.now() - start;
      });
      observer.observe(doc.body,{childList:true,subtree:true,attributes:true,attributeFilter:['aria-selected']});
      target.click();
      while(performance.now() - start < 15000) {
        await new Promise(resolve => frame.requestAnimationFrame(resolve));
        const t = performance.now() - start;
        if(times.dom && !times.firstRaf) times.firstRaf = t;
        else if(times.firstRaf && !times.secondRaf) times.secondRaf = t;
        const info = calls.filter(c => c.type==='GetAllNodeInfoRequest');
        // Empty React Flow wrappers alone do not mean the new tab is ready.
        // Wait for its own bridge and the visible saved recovery controls.
        if (!times.ready && times.secondRaf && info.length>=10 &&
            calls.some(c => c.authorityRead && c.sender === expected)) {
          const loaded = [...doc.querySelectorAll('.react-flow__node')].filter(node =>
            [...node.querySelectorAll('[data-gallery-retrieve]')].some(el =>
              !el.closest('.absolute.pointer-events-none') && el.getClientRects().length &&
              frame.getComputedStyle(el).visibility === 'visible'));
          if (loaded.length === 5) times.ready = performance.now() - start;
        }
        if (times.ready && t > Math.max(times.ready,info.at(-1).t-start)+160) break;
      }
      observer.disconnect();
      const info = calls.filter(c => c.type==='GetAllNodeInfoRequest');
      const mounts = {};
      for(const [name,ms] of frame.mounts) mounts[name] = (mounts[name] || 0) + ms;
      const events = {};
      for(const {type} of calls) events[type] = (events[type] || 0) + 1;
      if(!times.ready || new Set(info.map(c => c.name)).size!==10 || events.OpenWorkflowRequest ||
          doc.querySelectorAll('.react-flow__node').length!==10 || !doc.querySelector('[data-gallery-retrieve]'))
        throw Error('Incomplete warm tab or missing saved recovery action: '+JSON.stringify(events));
      return {dom:times.dom, ready:times.ready, firstRaf:times.firstRaf, secondRaf:times.secondRaf, lastInfo:info.at(-1).t-start,
        events, mounts:Object.entries(mounts).sort((a,b)=>b[1]-a[1]).slice(0,8)};
    }, {selector:workflowTab, expected});
    console.log(round ? 'warm' : 'coldTarget', round, JSON.stringify(outcome, (key,v) =>
      typeof v === 'number' ? Math.round(v*10)/10 : v));
    if(round) warm.push(outcome);
    await page.waitForTimeout(720);
    const settled = await page.evaluate(async ({selector, expected}) => {
      const frame = document.querySelector('iframe').contentWindow, doc = frame.document;
      await doc.fonts.ready;
      await new Promise(resolve => frame.requestAnimationFrame(() => frame.requestAnimationFrame(resolve)));
      const bounds = el => {
        const {x, y, width, height} = el.getBoundingClientRect();
        return [x, y, width, height].map(v => Math.round(v * 100) / 100);
      };
      const visible = el => !el.closest('.absolute.pointer-events-none') &&
        el.getClientRects().length && frame.getComputedStyle(el).visibility === 'visible';
      const result = {
        selected:doc.querySelector(selector + '[aria-selected="true"][data-workflow-id="' + expected + '"]')?.textContent,
        edges:doc.querySelectorAll('.react-flow__edge').length,
        requests:calls.filter(({type}) => ['GetNodeMetadataRequest','GetAllNodeInfoRequest'].includes(type))
          .map(({type,workflow,name}) => [type,workflow,name]).sort(),
        authorityReads:calls.filter(c => c.authorityRead).map(c => [c.workflow,c.sender]),
        writes:calls.filter(c => !c.authorityRead && !/^(Get|List)/.test(c.type))
          .map(({type,workflow,name,parameter}) => [type,workflow,name,parameter]).sort(),
      };
      for(const node of doc.querySelectorAll('.react-flow__node')) {
        const name = node.dataset.id;
        const parts = selector => [...node.querySelectorAll(selector)].filter(visible);
        const headers = parts('.hmb-mart-header-art').map(el => {
          const style = frame.getComputedStyle(el.parentNode);
          return [bounds(el.parentNode), style.position, style.isolation];
        });
        const geometry = ['.hmb-seedance-shot','.hmb-video-gallery','.widget-container']
          .map(selector => parts(selector).map(bounds));
        const recovery = parts('[data-gallery-retrieve],[data-activity-phase]')
          .map(el => [el.hasAttribute('data-gallery-retrieve'), bounds(el), el.textContent, !!el.disabled, el.getAttribute('aria-busy')]);
        // Compare the gallery's computed appearance too. Moving the same
        // stylesheet out of the measuring copy must not change the cascade.
        const appearance = parts('.hmb-video-gallery,.hmb-video-gallery *,.hmb-gallery-output-bar,.hmb-gallery-output-bar *')
          .filter(el => el.tagName !== 'STYLE').map(el => {
            const style = frame.getComputedStyle(el);
            const fields = ['display','font','border','color','backgroundColor','zIndex','position','padding',
              'pointerEvents','gap','margin','minHeight','flex','overflow','boxSizing','lineHeight','fontWeight',
              'alignItems','justifyContent','opacity','width','height','minWidth','maxWidth','maxHeight','visibility'];
            return [el.tagName, bounds(el), ...fields.map(key => style[key])];
          });
        result['node:' + name] = {bounds:bounds(node), headers, geometry, recovery, appearance};
      }
      return result;
    }, {selector:workflowTab, expected});
    assert.ok(settled.selected, 'Expected a selected workflow tab');
    assert.equal(settled.requests.length, 20);
    const {authorityReads} = settled;
    // The new tab owns one measuring and one visible bridge. Older installed
    // editors also mount the previous tab's pair with the same node name.
    assert.deepEqual(settled.writes, [], 'Switching tabs must not mutate the workflow');
    assert.ok(authorityReads.every(([id]) => id === expected), 'Authority query routed to wrong workflow');
    assert.equal(authorityReads.filter(([,sender]) => sender === expected).length, 2, 'Missing active lease query');
    assert.ok(authorityReads.length === 2 || (!cfg.candidate && authorityReads.length === 4),
      'Retired workflow issued a thumbnail authority query');
    console.log('authorityReads', round, authorityReads.length);
    delete settled.authorityReads;
    assert.ok(settled.requests.every(([,workflow]) => workflow === expected), 'Request belongs to another tab');
    assert.equal(Object.keys(settled).filter(key => key.startsWith('node:')).length, 10);
    const recoveryNodes = Object.values(settled).filter(entry => entry?.recovery?.some(([button]) => button)).length;
    assert.equal(recoveryNodes, 5, 'Every retained generator must show its recovery action');
    console.log('settled', round, 'recoveryNodes', recoveryNodes, 'sha256',
      createHash('sha256').update(JSON.stringify(settled)).digest('hex'));
    snapshots.push(settled);
  }
  assert.deepEqual(errors, []);
  fs.writeFileSync('settled.json', JSON.stringify(snapshots));
  const summary = {};
  for(const key of ['dom','firstRaf','secondRaf','lastInfo','ready']) {
    const v = warm.map(r => r[key]).sort((a,b)=>a-b);
    summary[key] = Math.round((v[(v.length-1)>>1] + v[v.length>>1])*5)/10;
  }
  console.log('warmMedianMs', JSON.stringify(summary));
} finally {
  await browser.close();
}
"""


if __name__ == "__main__":
    main()
