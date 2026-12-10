// Exercise the official editor's WidgetLoader with registered HMB files and SDK values.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {nativeTestBrowserPath, nativeTestPlaywright} from './_hmb_native_editor_fixture.mjs';

const library = process.env.HMB_INDEPENDENT_LIBRARY;
const root = path.dirname(process.env.HMB_STOCK_EDITOR_0130_SOURCE);
const manifest = JSON.parse(fs.readFileSync(path.join(library, 'griptape-nodes-library.json'), 'utf8'));
const sdk = JSON.parse(fs.readFileSync(process.env.HMB_INDEPENDENT_SDK_DATA, 'utf8'));
const widgets = new Map(manifest.widgets.map(row => [row.name, path.resolve(library, row.path)]));
const hash = value => createHash('sha256').update(value).digest('hex');
assert.equal(widgets.size, 14);
assert.deepEqual(new Set(sdk.widgets.map(row => row.name)), new Set(widgets.keys()));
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
};
const profile = profiles[hash(stock)];
assert.ok(profile, 'Select a reviewed stock WidgetLoader');
const reactStart = stock.indexOf('var '+profile.scheduler+'=n((e=>{');
const reactEnd = stock.indexOf(','+profile.afterReact+'=/^(?:', reactStart);
const loaderStart = stock.indexOf('var '+profile.helpers+'=[`ControlParameterInput`');
const loaderEnd = stock.indexOf('},'+profile.afterLoader+'(', loaderStart);
assert.ok(reactStart > 0 && reactEnd > reactStart && loaderStart > 0 && loaderEnd > loaderStart);
const runtime = `
import {a as e,t as n} from "./rolldown-runtime-DSDNlrLa.js";
import {t as ${profile.react}} from "./react-Cwox1F5v.js";
import {${profile.imports}} from "./${profile.context}";
${stock.slice(reactStart, reactEnd)};
const Z=${profile.jsx}(),fstore={liveValues:new Map,synced:new Map,clearNode(node){this.synced.delete(node)},
  registerSynced(node,keys){this.synced.set(node,keys);return ()=>this.synced.delete(node)}};
const rows=${JSON.stringify(sdk.widgets)}, nodeLookup = new Map();
const nextValues = rows.map(row=>{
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
${stock.slice(loaderStart, loaderEnd + 1)};
window.mounted=[];window.changes=[];window.updated=[];window.cleaned=[];
function App(){
  const [broken,setBroken]=Y.useState(false);window.failOne=()=>setBroken(true);
  const [revision,setRevision]=Y.useState(0);window.refreshAll=()=>setRevision(1);
  const [promptFixture,setPromptFixture]=Y.useState(null);window.setPromptFixture=setPromptFixture;
  return Z.jsx("main",{className:"react-flow",children:rows.map((row,i)=>{
    const url=broken&&row.name==="HMBSeedanceGenerationWidget"?"/broken.js":"/observe/"+row.name;
    const value=row.name==="HMBPromptLibraryScopedBindingWidget"&&promptFixture ? promptFixture : revision?nextValues[i]:row.value;
    return Z.jsx("section",{className:"react-flow__node","data-id":row.node,"data-widget":row.name,children:
      Z.jsx(${profile.component},{nodeName:row.node,parameterName:row.parameter,ui_options:row.options,value,
        label:undefined,probeRevision:revision,
        onChange:v=>{window.changes.push(row.name);if(row.name==="HMBPromptLibraryScopedBindingWidget")window.promptOutput=v;},
        widgetUrl:url,widgetName:row.name,FallbackComponent:()=>null},url)},i)
  })})
}
const appRoot=${profile.dom}.createRoot(document.querySelector("#app"));appRoot.render(Z.jsx(App,{}));window.unmountAll=()=>appRoot.unmount();`;

const browser = await nativeTestPlaywright().chromium.launch({executablePath:nativeTestBrowserPath(),headless:true});
try {
  const page = await browser.newPage({viewport:{width:1500,height:1000}});
  const errors = [], foreign = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/*', route => {
    const u = new URL(route.request().url());
    if (u.origin !== 'http://127.0.0.1') { foreign.push(u.hostname); return route.abort(); }
    const name = u.pathname.slice(1);
    const js = body => route.fulfill({contentType:'application/javascript',body});
    if (!name) return route.fulfill({contentType:'text/html',body:'<style>section{width:900px;position:relative}.widget-container{width:100%}</style><div id="app"></div><script type="module" src="/test.js"></script>'});
    if (name === 'test.js') return js(runtime);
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
  await page.waitForFunction(expected => new Set((window.mounted||[]).map(row=>JSON.stringify(row))).size===expected, sdk.widgets.length, {timeout:15000})
    .catch(async error=>{
      console.error({errors,missing:await page.evaluate(()=>Array.from(document.querySelectorAll('section[data-widget]'))
        .filter(el=>!window.mounted?.some(row=>row[2]===el.dataset.widget))
        .map(el=>[el.dataset.widget,el.innerText.slice(0,250)]))});
      throw error;
    });
  const rows = await page.locator('section[data-widget]').evaluateAll(sections=>sections.map(section=>({
    name:section.dataset.widget, mount:!!section.querySelector('.widget-container'),
    buttons:section.querySelectorAll('button, select, input, textarea').length,
    error:section.innerText.includes('Widget error'),
  })));
  assert.ok(rows.every(row=>row.mount && !row.error),JSON.stringify(rows));
  await page.evaluate(()=>window.refreshAll());
  await page.waitForFunction(count=>new Set(window.updated.filter(row=>row[1]===1).map(row=>JSON.stringify(row[0]))).size===count, sdk.widgets.length);
  const promptRow=sdk.widgets.find(row=>row.name==="HMBPromptLibraryScopedBindingWidget");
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
  await host.getByRole("textbox",{name:"Color Look", exact:true}).waitFor({state:"attached"});
  const dialogueHelp=await host.getByRole("textbox",{name:"Dialogue & Preserved Text",exact:true}).getAttribute("placeholder");
  assert.match(dialogueHelp,/assigned speaker and range.*box unchecked.*transcript.*original speaker, timing and pauses without doubling/);
  assert.match(dialogueHelp,/silence cue applies only to its named speaker and range.*Mix-only audio, music and sound effects do not drive lip-sync/);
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
  const language = page.locator('[data-widget=HMBFinishLookLibraryWidget] button[data-language-toggle]').first();
  const before = await language.innerText();
  await language.evaluate(el=>{window.healthyInstance=el.closest('.widget-container');});
  await page.evaluate(()=>window.failOne());
  await page.locator('[data-widget=HMBSeedanceGenerationWidget]',{hasText:'Widget error'}).first().waitFor();
  await language.click();
  assert.notEqual(await language.innerText(),before);
  assert.ok(await language.evaluate(el=>window.healthyInstance===el.closest('.widget-container')));
  assert.ok(await page.evaluate(()=>changes.includes('HMBFinishLookLibraryWidget')));
  await page.evaluate(()=>window.unmountAll());
  const expected = sdk.widgets.map(row=>[row.node,row.parameter,row.name]);
  const keys = list=>list.map(row=>JSON.stringify(row)).sort();
  assert.deepEqual(keys(await page.evaluate(()=>mounted)), keys(expected));
  assert.deepEqual(keys(await page.evaluate(()=>cleaned)), keys(expected));
  assert.deepEqual(errors,[]);
  const proof = {passed:true, editor_sha256:hash(stock), registered_widgets:widgets.size,
    bindings:rows, mounted:await page.evaluate(()=>mounted), widget_sha256:Object.fromEntries(
      [...widgets].map(([name,file])=>[name,hash(fs.readFileSync(file))])),
    updated:await page.evaluate(()=>Array.from(new Set(updated.filter(row=>row[1]===1).map(row=>JSON.stringify(row[0]))), key=>JSON.parse(key))),
    cleanup:await page.evaluate(()=>cleaned), sibling_failure_isolated:true, prompt_fields:{ labels, source_labels_verified:true,
      raw_text_preserved:true, other_project_and_only_checked:true }, uncaught_errors:errors, blocked_external_hosts:[...new Set(foreign)]};
  fs.writeFileSync(path.join(process.env.HMB_LIFECYCLE_REPORT_DIR,'widgets.json'),JSON.stringify(proof,null,2));
  console.log('14 registered HMB widget modules mounted in the native container; sibling failure isolation passed.');
} finally {
  await browser.close();
}
