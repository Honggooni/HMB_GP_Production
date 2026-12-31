// Exercise the official editor's WidgetLoader with registered HMB files and SDK values.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {inlineReact136, nativeTestBrowserPath, nativeTestPlaywright} from './_hmb_native_editor_fixture.mjs';

const library = process.env.HMB_INDEPENDENT_LIBRARY;
const root = path.dirname(process.env.HMB_STOCK_EDITOR_0130_SOURCE);
const manifest = JSON.parse(fs.readFileSync(path.join(library, 'griptape-nodes-library.json'), 'utf8'));
const sdk = JSON.parse(fs.readFileSync(process.env.HMB_INDEPENDENT_SDK_DATA, 'utf8'));
// Optional combined run. The SDK fixture may be populated with saved UI values
// inside HMB_RUN_TEMP. No workflow code is imported and all traffic is intercepted.
const includeGrid = process.env.HMB_MULTI_NODE_CHECK === "1";
const latency = process.env.HMB_WIDGET_LATENCY==='1' ? await import('../../tools/audit_hmb_widget_latency.mjs') : null;
const widgets = new Map(manifest.widgets.map(row => [row.name, path.resolve(library, row.path)]));
const hash = value => createHash('sha256').update(value).digest('hex');
assert.equal(widgets.size, 14);
const bindingKeys = rows => rows.map(row => JSON.stringify([row.node,row.parameter,row.name])).sort();
for (const rows of [sdk.widgets, sdk.reopened_widgets]) {
  assert.equal(rows?.length, 27, 'Expected 26 native widget fields and one legacy Picker bridge');
  assert.equal(new Set(rows.map(row=>JSON.stringify([row.node,row.parameter]))).size, 27);
  assert.deepEqual(new Set(rows.map(row=>row.node)), new Set(manifest.nodes.map(row=>row.class_name)));
  assert.deepEqual(new Set(rows.map(row=>row.name)), new Set(widgets.keys()));
  for (const row of rows) {
    assert.equal(row.options.widget,row.name,row.parameter);
    assert.equal(row.options.library,manifest.name,row.parameter);
    assert.deepEqual(row.options.synced_parameters || [],Object.keys(row.synced || {}),row.parameter);
  }
}
assert.deepEqual(bindingKeys(sdk.reopened_widgets),bindingKeys(sdk.widgets));
const stock = fs.readFileSync(process.env.HMB_STOCK_EDITOR_0130_SOURCE, 'utf8');
// The code between the anchors is copied verbatim from the hash-checked stock
// bundle, including React DOM, SDK value projection, mount, update and cleanup.
// Supply the stores normally provided by a workflow tab in the application.
const profiles = {
  '547cd4cc14430531d96b865d2d45f1263f32b260f0108300acd0f6ed4cd4a1b4': {
    scheduler:'Xa', afterReact:'$a', react:'wr', dom:'Qa', jsx:'kt', imports:'di as kt,gi as Ut,hi as Jt',
    context:'EngineContext-D-bkzERZ.js', helpers:'yPt', afterLoader:'fX=Rt', component:'NPt',
    engine:'pn', liveStore:'rP', edges:'dh', nodes:'uh', shallow:'nh', live:'vXe',
  },
  'c06b426316c86a235f8e5408f7383422b1c87bc0c6fefb987c530a01917c93a9': {
    scheduler:'to', afterReact:'ao', react:'jr', dom:'io', jsx:'lr', imports:'Ci as g,Si as Pe,vi as lr',
    context:'EngineContext-CgeTbYd4.js', helpers:'QFt', afterLoader:'HY=Cr', component:'fIt',
    engine:'Kt', liveStore:'$N', edges:'eh', nodes:'$m', shallow:'Gm', live:'DZe',
  },
  '0d0dd0eb02ca48cc097a401338fabd6f9308e97342c298aacae1d808593a012a': {
    scheduler:'no', afterReact:'oo', react:'Mr', dom:'ao', jsx:'wr', imports:'Ci as g,wi as mr,yi as wr',
    context:'EngineContext-11UKcWTI.js', helpers:'GFt', afterLoader:'YZ=Ct', component:'aIt',
    engine:'pt', liveStore:'LP', edges:'th', nodes:'eh', shallow:'Km', live:'zQe',
  },
  '4aea7c639833fbaa7ce14447ae9b94ac8ace6f585b59416a969332971f950ab3': {
    inline:true, helpers:'ASe', component:'Gen', dom:'C', jsx:'Sd',
    engine:'V4', liveStore:'FO', edges:'Bd', nodes:'zd', shallow:'Od', live:'tmt',
  },
};
const profile = profiles[hash(stock)];
assert.ok(profile, 'Select a reviewed stock WidgetLoader');
const reactStart = stock.indexOf('var '+profile.scheduler+'=n((e=>{');
const reactEnd = stock.indexOf(','+profile.afterReact+'=/^(?:', reactStart);
const loaderStart = stock.indexOf('var '+profile.helpers+'=[`ControlParameterInput`');
const loaderEnd = stock.indexOf(profile.inline ? '},Ken=bd(' : '},'+profile.afterLoader+'(', loaderStart);
assert.ok(loaderStart > 0 && loaderEnd > loaderStart);
let loader = stock.slice(loaderStart, loaderEnd + 1);
if (profile.inline) {
  // The native element lookup and loader now live in separate sections.
  // Supply only the surrounding drawer controls, which this fixture never opens.
  const lookupEnd = stock.indexOf('var G3=', loaderStart);
  const componentStart = stock.indexOf('var Nen=', lookupEnd);
  assert.ok(lookupEnd > loaderStart && componentStart > lookupEnd && componentStart < loaderEnd);
  loader = `${stock.slice(loaderStart, lookupEnd)}
    const Z='button',N_=()=>null,jen=()=>null;
    ${stock.slice(componentStart, loaderEnd + 1)}`;
} else {
  assert.ok(reactStart > 0 && reactEnd > reactStart);
  // Earlier loaders use Z internally for the JSX runtime.
  loader = 'const Z = jsxRuntime;\n' + loader;
}
const reactRuntime = profile.inline ? inlineReact136(stock) : `
import {a as e,t as n} from "./rolldown-runtime-DSDNlrLa.js";
import {t as ${profile.react}} from "./react-Cwox1F5v.js";
import {${profile.imports}} from "./${profile.context}";
${stock.slice(reactStart, reactEnd)};`;
const runtime = (bindings,combined,acknowledge) => `
${reactRuntime}
const reactHooks=${profile.inline?'x':'Y'},jsxRuntime=${profile.jsx}(),fstore={liveValues:new Map,synced:new Map,clearNode(node){this.synced.delete(node)},
  registerSynced(node,keys){this.synced.set(node,keys);return ()=>this.synced.delete(node)}};
const rows=${JSON.stringify(bindings)}, nodeLookup = new Map();
const nextValues = rows.map(row=>{
  // Beauty is editable only after a live shot binding. Deliver the same
  // catalog and selection the host would send after opening a shot.
  if(row.name==="HMBFinishLookLibraryWidget"){
    const channel_uuid="20000000-0000-4000-8000-000000000002";
    const shot={channel_uuid,shot_uuid:"30000000-0000-4000-8000-000000000003",number:1,name:"Shot 1",revision:1};
    const initial=typeof row.value==="string"?JSON.parse(row.value):row.value;
    const clock=initial.ui_transport;
    return JSON.stringify({...initial,language:"en",shot_manager:false,shot,revision:1,shot_catalog_live:true,
      ui_transport:clock&&{...clock,revision:clock.revision+1,shot_catalog_live:true},
      shot_catalog:{schema:"hmb-shot-routing-catalog",version:1,publisher_instance_uuid:"10000000-0000-4000-8000-000000000001",
        channel_uuid,generation:1,metadata_sha256:"a".repeat(64),shots:[shot]}});
  }
  if (row.value && typeof row.value === "object") return structuredClone(row.value);
  if (typeof row.value === "boolean") return !row.value;
  if (typeof row.value === "string") return row.parameter==="output_language" ? (row.value==="en"?"ko":"en") : row.value+" ";
  return "";
});
for(const row of rows){
  if(!nodeLookup.has(row.node))nodeLookup.set(row.node,{data:{elements:[]}});
  const entries = Object.entries(row.synced || {});
  nodeLookup.get(row.node).data.elements.push(...entries.map(([name,value])=>({name,value,element_type:"Parameter"})));
}
const session={getState:()=>fstore},${profile.engine}=()=>({store:()=>session}),${profile.liveStore}={},
  ${profile.edges}=f=>f({edges:[]}),${profile.nodes}=f=>f({nodeLookup}),${profile.shallow}=f=>f,${profile.live}=f=>f(fstore);
${loader};
window.mounted=[];window.changes=[];window.updated=[];window.cleaned=[];
const combined=${combined};
const nodeNames=[...nodeLookup.keys()].filter(id=>id!=="HMBImageBash").concat("HMBImageBash");
function App(){
  const [broken,setBroken]=reactHooks.useState(false);window.failOne=()=>setBroken(true);
  const [limit,setLimit]=reactHooks.useState(11);window.setLimit=setLimit;
  const [revision,setRevision]=reactHooks.useState(0);window.refreshAll=()=>setRevision(n=>n+1);
  const [promptFixture,setPromptFixture]=reactHooks.useState(null);window.setPromptFixture=setPromptFixture;
  ${acknowledge ? 'const [response,setResponse]=reactHooks.useState({}),acknowledge='+acknowledge+';' : ''}
  const renderRow=(row,i)=>{
    const url=broken&&row.name==="HMBSeedanceGenerationWidget"?"/broken.js":"/observe/"+row.name;
    const value=${acknowledge ? 'i in response ? response[i] :' : ''}combined ? structuredClone(row.value) :
      row.name==="HMBPromptLibraryScopedBindingWidget"&&promptFixture ? promptFixture : revision?nextValues[i]:row.value;
    return jsxRuntime.jsx("section",{className:combined?undefined:"react-flow__node","data-id":row.node,"data-widget":row.name,
      "data-field":row.parameter,children:
      jsxRuntime.jsx(${profile.component},{nodeName:row.node,parameterName:row.parameter,ui_options:row.options,value,
        label:undefined,probeRevision:revision,
        onChange:v=>{window.changes.push(row.name);
          ${acknowledge ? 'const next=acknowledge(row,v);if(next!==undefined)setResponse(old=>({...old,[i]:next}));' : ''}
          if(row.name==="HMBPromptLibraryScopedBindingWidget")window.promptOutput=v;},
        widgetUrl:url,widgetName:row.name,FallbackComponent:()=>null},url)},i)
  };
  const children=combined ? nodeNames.slice(0,limit).map(node=>
    jsxRuntime.jsx("article",{className:"react-flow__node","data-id":node,
      children:rows.map((row,i)=>row.node===node?renderRow(row,i):null)},node)) : rows.map(renderRow);
  return jsxRuntime.jsx("main",{className:"react-flow",children});
}
const appRoot=${profile.dom}.createRoot(document.querySelector("#app"));appRoot.render(jsxRuntime.jsx(App,{}));window.unmountAll=()=>appRoot.unmount();`;

const browser = await nativeTestPlaywright().chromium.launch({executablePath:nativeTestBrowserPath(),headless:true,
  args:["--mute-audio","--disable-background-networking"]});
try {
  await runWidgets("created",sdk.widgets,false);
  await runWidgets("reopened",sdk.reopened_widgets,false);
  if (includeGrid) await runWidgets("reopened",sdk.reopened_widgets,true);
  if (latency) {
    const runs = [];
    for (let i=0;i<5;i++) {
      runs.push(await runWidgets('latency',latency.withSampleImages(sdk.reopened_widgets),false));
    }
    latency.reportLatency(runs);
  }
} finally {
  await browser.close();
}

async function runWidgets(phase,bindings,combined) {
  const page = await browser.newPage({viewport:{width:1500,height:1000},serviceWorkers:"block"});
  const errors = [], foreign = [];
  const acknowledge = phase==='latency' && latency.acknowledge;
  page.on('pageerror', e => errors.push(e.message));
  await page.routeWebSocket('**/*', socket => socket.close());
  await page.route('**/*', route => {
    const u = new URL(route.request().url());
    if (u.origin !== 'http://127.0.0.1') { foreign.push(u.hostname); return route.abort(); }
    const name = u.pathname.slice(1);
    if (phase==='latency' && name==='images/latency.png') {
      return route.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=','base64')});
    }
    const js = body => route.fulfill({contentType:'application/javascript',body});
    if (!name) {
      const layout = combined
        ? "body{margin:0;background:#151515}main{width:max-content;display:grid;grid-template-columns:repeat(4,max-content);gap:16px;transform:scale(.22);transform-origin:top left}article{position:relative;width:1080px;height:1080px;overflow:auto}section[data-widget]{position:relative}"
        : "section{width:900px;position:relative}";
      return route.fulfill({contentType:'text/html',body:'<style>'+layout+'.widget-container{width:100%}</style><div id="app"></div><script type="module" src="/test.js"></script>'});
    }
    if (name === 'test.js') return js(runtime(bindings,combined,acknowledge));
    if (name === 'broken.js') return js('export default function(){throw Error("fixture: sibling mount failed")}');
    const [kind, id] = name.split('/');
    if (kind === 'observe' && widgets.has(id)) return js(`import mount from "/widget/${id}";
      const name=${JSON.stringify(id)};export default function(container,props){
        const handle=mount(container,props);
        if(typeof handle?.update!=="function"||typeof handle?.cleanup!=="function")throw Error("Missing lifecycle handle: "+name);
        const key=[props.nodeName,props.parameterName,name];window.mounted.push(key);
        return {update(next){handle.update(next);window.updated.push([key,next.probeRevision]);},
          cleanup(){handle.cleanup();window.cleaned.push(key);}};
      }`);
    if (kind === 'widget' && widgets.has(id)) return js(fs.readFileSync(widgets.get(id)));
    if (!name.includes('/') && name.endsWith('.js') && fs.existsSync(path.join(root,name))) return js(fs.readFileSync(path.join(root,name)));
    return route.fulfill({status:404});
  });
  await page.goto('http://127.0.0.1');
  const result = combined ? await checkCombined(page,errors,bindings)
    : await checkIndividual(page,errors,foreign,bindings,phase);
  await page.close();
  return result;
}

async function checkSurfaces(page, bindings, phase) {
  // Empty shot placeholders have controls but no shot text. The two event
  // bridges and the refresh dispatcher intentionally render no visual panel.
  const rows = await page.locator('section[data-widget]').evaluateAll(sections => {
    const visible = el => el?.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}) &&
      el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0;
    return sections.map(section => {
      const container = section.querySelector('.widget-container');
      const controls = [...(container?.querySelectorAll('button,select,input,textarea') || [])];
      const parameter = section.dataset.field;
      const bridge = ['HMB_IMAGE_ASSET_THUMBNAIL_PATCH','HMB_PICKER_COMMAND','HMB_SEEDANCE_REFRESH_COMMAND'].includes(parameter);
      const emptyRow = /^HMB_AGENT_SHOT_ROW_[1-5]$/.test(parameter);
      const content = visible(container) && controls.length > 0 &&
        (emptyRow ? !!container.querySelector('.hmb-agent-dashboard') :
          (controls.some(visible) || !!container.innerText.trim()));
      return {name:section.dataset.widget,node:section.dataset.id,parameter,mount:!!container,
        buttons:controls.length,bridge,content:!!content,error:section.innerText.includes('Widget error')};
    });
  });
  assert.deepEqual(bindingKeys(rows),bindingKeys(bindings),phase);
  const broken = rows.filter(row=>!row.mount || row.error || (!row.bridge && !row.content));
  assert.deepEqual(broken,[],phase+' missing or blank widget fields: '+JSON.stringify(broken));
  return rows;
}

async function checkCombined(page, errors, bindings) {
  // Compare a grid of 11 nodes with the full registration, including Image Bash.
  // One SDK node can own multiple independent WidgetLoader instances.
  for (const size of [11, 12]) {
    const active = bindings.filter(row => size === 12 || row.node !== "HMBImageBash");
    const expected = active.length;
    await page.evaluate(size => window.setLimit(size), size);
    await page.waitForFunction(n => window.mounted?.length === n, expected, {timeout:30000});
    await page.waitForTimeout(600);
    const result = await page.evaluate(async () => {
      const frame = () => new Promise(done => requestAnimationFrame(done));
      const cards = [...document.querySelectorAll("article.react-flow__node")];
      const boxes = cards.map(node => node.getBoundingClientRect());
      const visible = cards.filter((node, i) => {
        const box = boxes[i];
        return box.width > 0 && box.height > 0 && box.left >= 0 && box.top >= 0 &&
          box.right <= innerWidth && box.bottom <= innerHeight &&
          boxes.every((other, j) => i === j || box.right <= other.left || box.left >= other.right ||
            box.bottom <= other.top || box.top >= other.bottom);
      });
      const views = [...document.querySelectorAll("section[data-widget] .widget-container")];
      const refresh = async () => {
        const n = window.updated.length;
        window.refreshAll();
        const start = performance.now();
        do {
          await frame();
          if (performance.now() - start > 4000) throw new Error("Unresponsive combined widget update");
        } while (window.updated.length < n + views.length);
        return performance.now() - start;
      };
      await refresh();
      await frame();
      const writes = {}, delays = [];
      const observers = cards.map(card => {
        const id = card.dataset.id;
        const observer = new MutationObserver(records => {
          writes[id] = (writes[id] || 0) + records.length;
        });
        observer.observe(card, {subtree:true, attributes:true, characterData:true, childList:true});
        return observer;
      });
      const start = window.updated.length, commands = window.changes.length;
      for (let i = 0; i < 40; i++) delays.push(await refresh());
      await frame();
      observers.forEach(observer => observer.disconnect());
      delays.sort((a,b) => a-b);
      const controls = document.querySelectorAll("button,select,textarea,input");
      return {nodes:cards.length, visible:visible.length, views:views.length, controls:controls.length,
        offscreen:cards.filter(node=>!visible.includes(node)).map(node=>[node.dataset.id,node.getBoundingClientRect().toJSON()]),
        updates:window.updated.length-start, writes, callbacks:window.changes.slice(commands),
        framesP95Ms:Number(delays[37].toFixed(2)), maxMs:Number(delays.at(-1).toFixed(2)),
        retained:views.every(view => view.isConnected), errors:document.body.innerText.includes("Widget error")};
    });
    console.log("HMB_COMBINED", JSON.stringify(result));
    assert.equal(result.nodes, size);
    assert.equal(result.visible, size);
    assert.equal(result.views, expected);
    assert.equal(result.updates, expected * 40);
    assert.equal(result.errors, false);
    assert.ok(result.retained && result.controls > 0);
    await checkSurfaces(page, active, 'combined '+size);
    // Image Bash may publish its initial refresh after mounting. No steady
    // state control may send the same command once per host update.
    assert.ok(result.callbacks.length < 40, "A host echo loop sent duplicate commands");
    // Ignore occasional asynchronous readiness updates. A repeated paint on
    // every echo is deterministic, unlike wall-clock timing on a shared PC.
    for (const [node, count] of Object.entries(result.writes)) {
      assert.ok(count < 40, node+" repainted during identical host echoes: "+count);
    }
  }
  await page.evaluate(() => window.unmountAll());
  await page.waitForFunction(() => window.cleaned.length === window.mounted.length);
  assert.deepEqual(errors, []);
}

async function checkIndividual(page, errors, foreign, bindings, phase) {
  await page.waitForFunction(expected => new Set((window.mounted||[]).map(row=>JSON.stringify(row))).size===expected, bindings.length, {timeout:15000})
    .catch(async error=>{
      console.error({errors,missing:await page.evaluate(()=>Array.from(document.querySelectorAll('section[data-widget]'))
        .filter(el=>!window.mounted?.some(row=>row[0]===el.dataset.id && row[1]===el.dataset.field && row[2]===el.dataset.widget))
        .map(el=>[el.dataset.widget,el.dataset.field]))});
      throw error;
    });
  await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
  const rows = await checkSurfaces(page, bindings, phase);
  await page.evaluate(()=>window.refreshAll());
  await page.waitForFunction(count=>new Set(window.updated.filter(row=>row[1]===1).map(row=>JSON.stringify(row[0]))).size===count, bindings.length);
  await checkSurfaces(page, bindings, phase+' update');
  if (phase==='latency') {
    const result = await latency.auditWidgetLatency(page,bindings);
    await page.evaluate(()=>window.unmountAll());
    await page.waitForFunction(()=>window.cleaned.length===window.mounted.length);
    assert.deepEqual(errors,[]);
    assert.deepEqual(foreign,[]);
    return result;
  }
  const promptRow=bindings.find(row=>row.name==="HMBPromptLibraryScopedBindingWidget");
  const promptValue=JSON.parse(promptRow.value);
  const channel="10000000-0000-4000-8000-000000000001";
  const shot={channel_uuid:channel,shot_uuid:"10000000-0000-4000-8000-000000000002",name:"Field test",number:1,selected_source_uids:[]};
  const blank={PROJECT_STYLE_LOOK:"", SCENE_CONTEXT:"", EMOTION_INTENT:"", PRESERVED_TEXT:"", VIDEO_VFX:""};
  const literal="  원문  {0}\n그대로  ";
  const auto="원본에서 읽은 연기";
  const input={...promptValue,shot, multi_shot_enabled:false,
    ui:{...promptValue.ui, language:"ko"}, text:{...blank,EMOTION_INTENT:auto,SCENE_CONTEXT:"사용자 지시\n\n"+auto,PRESERVED_TEXT:literal},
    analysis_generated_text:{EMOTION_INTENT:auto,SCENE_CONTEXT:auto},
    image_asset:{...promptValue.image_asset,enabled:true,project_id:"superwings12",shot_catalog:[shot],
      shot_catalog_routing:{publisher_instance_uuid:channel,channel_uuid:channel,generation:1,metadata_sha256:"a".repeat(64)}}};
  const host=page.locator('[data-widget=HMBPromptLibraryScopedBindingWidget]');
  let promptRevision=Number(input.source_sync_revision)||0;
  const writePrompt=async updates=>{
    await page.evaluate(v=>window.setPromptFixture(JSON.stringify(v)),{...input,...updates,
      source_sync_revision:++promptRevision,ui_edit_revision:promptRevision * 100});
  };
  await writePrompt({});
  await host.getByRole("textbox",{name:"컬러 룩", exact:true}).waitFor({state:"attached"});
  const promptFields=host.locator('textarea[data-text-key]');
  const labels=await promptFields.evaluateAll(fields=>fields.map(f=>f.getAttribute('aria-label')));
  assert.deepEqual(labels,["컬러 룩","장면 연출","캐릭터 연기·감정","대사·보존 문구","VFX"]);
  const fields=await promptFields.evaluateAll(fields=>fields.map(f=>({value:f.value,
    origin:f.closest('.text-field').querySelector('[data-prompt-field-source]').textContent,help:f.placeholder})));
  assert.deepEqual(fields.map(f=>f.origin),["","사용자 입력 뒤에 자동 분석","자동 분석","사용자 입력",""]);
  assert.deepEqual(fields.map(f=>f.value),["","사용자 지시\n\n"+auto,auto,literal,""]);
  assert.match(fields[3].help,/생성 참고 대사 음원.*체크 없이도 지정한 화자·구간에 립싱크/);
  assert.match(fields[3].help,/단어·발음만 보정.*화자·타이밍·쉼.*한 번만 들립니다/);
  assert.match(fields[3].help,/무발화 지시는 해당 화자·구간에만 적용.*믹스 전용 음원·음악·효과음은 입동작에서 제외/);
  assert.match(fields[4].help,/다른 칸·참조.*효과음/);
  const emotion=host.locator('[data-text-key=EMOTION_INTENT]');
  await emotion.fill("수정한 연기");
  assert.equal(await emotion.locator('..').locator('[data-prompt-field-source]').textContent(),"사용자 입력");
  await emotion.fill("");
  assert.equal(await emotion.locator('..').locator('[data-prompt-field-source]').textContent(),"");
  assert.equal(await emotion.inputValue(),"");
  await emotion.blur();
  await page.waitForFunction(expected=>{if(typeof window.promptOutput!=="string")return false;
    const state=JSON.parse(window.promptOutput);return state.text?.EMOTION_INTENT===""&&state.text?.PRESERVED_TEXT===expected;},literal);
  const saved=await page.evaluate(()=>JSON.parse(window.promptOutput));
  assert.deepEqual(saved.text,{...input.text,EMOTION_INTENT:""});
  assert.ok(!Object.hasOwn(saved,"field_sources"),"Field help and source labels must stay in the widget.");
  await writePrompt({text:saved.text});
  assert.equal(await emotion.inputValue(),"");
  await writePrompt({ui:{...input.ui,language:"en"}});
  await host.getByRole("textbox",{name:"컬러 룩", exact:true}).waitFor({state:"attached"});
  const dialogueHelp=await host.getByRole("textbox",{name:"대사·보존 문구",exact:true}).getAttribute("placeholder");
  assert.equal(dialogueHelp,fields[3].help,"English save values must not change the Korean dialogue guidance.");
  assert.equal(await host.locator('[data-language-toggle]').count(),0);
  for(const overrides of [{image_asset:{...input.image_asset,project_id:"another-project"}},
    {shot:{name:"Only",number:1,channel_uuid:"",shot_uuid:""}}]){
    await writePrompt({});
    await host.getByRole("textbox",{name:"컬러 룩",exact:true}).waitFor({state:"attached"});
    await writePrompt(overrides);
    await host.getByRole("textbox",{name:"프로젝트 / 시퀀스 시각 방향",exact:true}).waitFor({state:"attached"});
    assert.equal(await host.locator('[data-prompt-field-source]').count(),0);
    assert.equal(await host.locator('[data-text-key=PROJECT_STYLE_LOOK]').inputValue(),"");
    assert.equal(await host.locator('[data-text-key=PRESERVED_TEXT]').inputValue(),literal);
  }
  const beauty = page.locator('[data-widget=HMBFinishLookLibraryWidget] [data-enable="beauty"]').first();
  assert.ok(await beauty.isEnabled(),"Finish Look should accept edits on the bound shot");
  assert.equal(await page.locator('[data-language-toggle],#language-toggle').count(),0);
  const before = await beauty.isChecked();
  await beauty.evaluate(el=>{window.healthyInstance=el.closest('.widget-container');});
  await page.evaluate(()=>window.failOne());
  await page.locator('[data-widget=HMBSeedanceGenerationWidget]',{hasText:'Widget error'}).first().waitFor();
  await beauty.evaluate(el=>el.click());
  assert.notEqual(await beauty.isChecked(),before);
  assert.ok(await beauty.evaluate(el=>window.healthyInstance===el.closest('.widget-container')));
  await page.waitForFunction(()=>changes.includes('HMBFinishLookLibraryWidget'),null,{timeout:3000});
  await page.evaluate(()=>window.unmountAll());
  const expected = bindings.map(row=>[row.node,row.parameter,row.name]);
  const keys = list=>list.map(row=>JSON.stringify(row)).sort();
  assert.deepEqual(keys(await page.evaluate(()=>mounted)), keys(expected));
  assert.deepEqual(keys(await page.evaluate(()=>cleaned)), keys(expected));
  assert.deepEqual(errors,[]);
  const proof = {passed:true, phase, editor_sha256:hash(stock), registered_widgets:widgets.size,
    bindings:rows, mounted:await page.evaluate(()=>mounted), widget_sha256:Object.fromEntries(
      [...widgets].map(([name,file])=>[name,hash(fs.readFileSync(file))])),
    updated:await page.evaluate(()=>Array.from(new Set(updated.filter(row=>row[1]===1).map(row=>JSON.stringify(row[0]))), key=>JSON.parse(key))),
    cleanup:await page.evaluate(()=>cleaned), sibling_failure_isolated:true, prompt_fields:{ labels, source_labels_verified:true,
      raw_text_preserved:true, other_project_and_only_checked:true }, uncaught_errors:errors, blocked_external_hosts:[...new Set(foreign)]};
  const file = phase==='created' ? 'widgets.json' : 'widgets-reopened.json';
  fs.writeFileSync(path.join(process.env.HMB_LIFECYCLE_REPORT_DIR,file),JSON.stringify(proof,null,2));
  console.log(phase+': 27 HMB bindings and 14 modules mounted, sibling failure isolation passed.');
}
