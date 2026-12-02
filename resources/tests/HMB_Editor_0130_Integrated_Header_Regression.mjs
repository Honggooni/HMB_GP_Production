import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {nativeTestBrowserPath, nativeTestPlaywright} from './_hmb_native_editor_fixture.mjs';

const sha = value => createHash('sha256').update(value).digest('hex');
const candidateBytes = fs.readFileSync(process.env.HMB_HEADER_0130_CANDIDATE);
const stockPath = process.env.HMB_STOCK_EDITOR_0130_SOURCE;
const stockBytes = fs.readFileSync(stockPath);
const editorSourceHash = sha(stockBytes);
const patch2 = editorSourceHash === '8433f4e108e2416707c6877354234607aaa2cb8b4e15fe080856fdd656771d17';
const patch3 = editorSourceHash === 'b0c4f9d4c8d78243b5f1d505187d1c5e49119854912a2e516be03170590fc4fc';
const editor132 = editorSourceHash === '547cd4cc14430531d96b865d2d45f1263f32b260f0108300acd0f6ed4cd4a1b4';
assert.ok(editor132 || patch3 || patch2 || editorSourceHash === '841b879c94cd6bb18601f5b360daf094508bdfbfa0ec88b830a1caaf0df5871e');
const candidate = candidateBytes.toString('utf8');
const basketStart = candidate.indexOf('(() => {\n  // Full approved card bounds');
const basketEnd = candidate.indexOf('\n})();',basketStart);
assert.ok(basketStart>=0&&basketEnd>basketStart,'Missing bundled HMB Flow controller');
const basketSource = candidate.slice(basketStart,basketEnd+'\n})();'.length);
if (editor132) {
  assert.ok(stockBytes.toString('utf8').includes('T.showNodeDocsButton!==!1&&(0,Z.jsx)(yOe,'));
  assert.ok(!candidate.includes('(0,Z.jsx)(yOe,'), 'Node header still mounts Open docs');
  assert.ok(candidate.includes('children:[hmb130ConnectionIcon(e,hmbLibrary),ge.map(e=>ve(e)),ne?'),
    'An empty slot was left between the header actions and the status');
}
// Run the bundled click handler with the same outer node and inner action
// scopes as the native toolbar. Using the fixture's node directly hides shadowing.
const headerScope = candidate.match(/hmbLibrary\}\)=>\{const ([^;]*?)hmbHeaderHost=Y\.useRef/);
const resetBranch = candidate.match(/(\w+)===`reset`&&m\?[^;]*?onClick:((?:hmbEvent|event)=>\{[^}]+\})/);
assert.ok(headerScope && resetBranch, 'Missing production header or reset handler');
const resetFactory = `function bundledClick(e,hmbLibrary,m,action){
  ${headerScope[1] ? 'const '+headerScope[1].replace(/,$/,'')+';' : ''}
  return (${resetBranch[1]}=>${resetBranch[1]}==='reset' ? (${resetBranch[2]}) : undefined)(action);
}`;
assert.ok(candidate.includes('return hmb130IntegratedHeader(hmbHeaderSlots,(0,Z.jsxs)'));
assert.ok(candidate.includes(editor132 ? 'hmb130ConnectionIcon(e,hmbLibrary),ge.map' : patch3 ? 'hmb130ConnectionIcon(e,hmbLibrary),me.map' : 'hmb130ConnectionIcon(e,hmbLibrary),he.map'));
if (editor132) {
  assert.ok(candidate.includes('const created=await v2(t,e,i);if(typeof hmbBeforeOpen===`function`)hmbBeforeOpen(created.workflowName)'));
} else {
  assert.equal((candidate.match(/await hmb130PrepareNewWorkflow\(\);/g)||[]).length,3, 'File New, Workflows New and Mart startup use checked transition');
  assert.ok(!candidate.includes('await kt();'));
  const transition = candidate.match(/async function hmb130PrepareNewWorkflow\(\)\{(.*?)\}function (?:hFn|CFn|EFn)/)[1];
  for (const workflowName of ['', 'saved-fixture']) {
    const calls=[];
    await new Function(patch3 ? 'rD' : patch2 ? 'NE' : 'fO','hmb130ConnectionRequest','kt',`return (async()=>{${transition};})()`)(
      {getState:()=>({workflowName})}, async (...args)=>calls.push(args),async()=>calls.push(['empty-stock-clear']));
    assert.deepEqual(calls, workflowName ? [['HMBPrepareWorkflowTransitionRequest',{}]] : [['empty-stock-clear']]);
  }
}
const helperStart = candidate.indexOf('function hmbNativeOpenFlowMap(');
const helperEnd = candidate.indexOf(editor132 ? 'function DBn(){' : patch3 ? 'function EFn(){' : patch2 ? 'function CFn(){' : 'function hFn(){', helperStart);
assert.ok(helperStart > 0 && helperEnd > helperStart);
const engineFile = editor132 ? 'EngineContext-D-bkzERZ.js' : patch3 ? 'EngineContext-Dn3QR2Uz.js' : 'EngineContext-B0JaCG1N.js';
const dependencies = new Map(Object.entries({
  'react-Cwox1F5v.js':editor132 ? 'b634f2b5dcdeed26c869f67f077f88051df6da9ce5de3a32a96f0820ec01ae3f' : patch3 ? 'fda3fe1ed97f70bc23018eac1c326c8a9f77ebaba073d2202928751b92d76d16' : patch2 ? 'aae8144f8b0ba979cc255ad06f3b408c81bab69bf96667fedeeb15f81ace14af' : '0922625a90900001152ac5899de0daf62230d0c18bc54979e9cccb50dad13750',
  'rolldown-runtime-DSDNlrLa.js':'9642411c8411b70e62cea3e38c4093f5fcd4419ec151356d87dc835062db7b69',
  [engineFile]:editor132 ? '9397d0eb000091df7cff271b54a5c306dc3924dbdfaa36be32d3f88842ed2f71' : patch3 ? '23363c57131e015d00833ea9f86f2c1995cc714f56994fb899ceacdb57899a17' : patch2 ? '6ea1e20cb6cb2c728f44bf8bb50253bd55e5f99a68ea5b805b2b474d9b647d06' : '0eac023d9df0796c79a038ea8c37415fc7c97afb979bc7aa58bc730d1672e5e6',
}).map(([name,hash])=>{
  const bytes=fs.readFileSync(path.join(path.dirname(stockPath),name));
  assert.equal(sha(bytes),hash,`Unexpected Editor dependency: ${name}`);
  return [name,bytes];
}));
const stock = stockBytes.toString('utf8');
const reactStart=stock.indexOf(editor132 ? 'var Xa=n((e=>{' : patch3 ? 'var Ha=i((e=>{' : 'var Fa=i((e=>{'), reactEnd=stock.indexOf(editor132 ? ',$a=/^(?:' : patch3 ? ',Ka=/^(?:' : ',za=/^(?:',reactStart);
assert.ok(reactStart>=0&&reactEnd>reactStart,'Missing Editor React renderer');
const runtime = editor132 ? [
  'import {a as e,t as n} from "./rolldown-runtime-DSDNlrLa.js";',
  'import {t as wr} from "./react-Cwox1F5v.js";',
  `import {di as kt,gi as Ut,hi as Jt} from "./${engineFile}";`,
  stock.slice(reactStart,reactEnd) + ';const Z=kt(),th=e(Jt(),1),w=Qa;',
].join('\n') : [
  'import {a as e,t as i} from "./rolldown-runtime-DSDNlrLa.js";',
  'import {t as a} from "./react-Cwox1F5v.js";',
  `import {${patch3 ? 'di as jt,fi as Bt,pi as Mn' : 'oi as wn,si as Hn,ci as Et'}} from "./${engineFile}";`,
  stock.slice(reactStart,reactEnd) + (patch3 ? '; const Z=jt(),Tm=e(Bt()),w=Ga;' : '; const Z=wn(),Cm=e(Hn()),Pm=Cm,w=Ra;'),
].join('\n');
const fixture = `
${resetFactory}
let hmbNativeStudioFlowEpoch=0;
window.requests=[]; const nodes=new Map();
window.flowRequests=[]; window.flowReady=false; window.closedFixtureView=null;
window.soundSession='fixture-session'; window.soundReads=[]; window.soundScope=null;
function hmb130SessionId(){return window.soundSession;}
function hmb130SoundScope(){return window.soundScope;}
const fO={getState:()=>({setIsSaved(){}})}, NE=fO, rD=fO, z={success(){},error(){}}, Rn=z;
const nO={setState(){}}, hmb132Toast=z;
function hmb130ConnectionError(error){return error.message;}
async function hmb130ConnectionRequest(type, payload){
  requests.push({type,payload});
  const node=nodes.get(payload.node_name)??{token:0,detached:false};
  nodes.set(payload.node_name,node);
  if(type==='HMBGetSoundUISnapshotRequest'){
    return new Promise(resolve=>soundReads.push(pending=>resolve({node_name:payload.node_name,
      altered_workflow_state:false,snapshot:pending?{}:{__hmb_sound_transport:{stream_id:'sound-fixture-stream'}}})));
  }
  if(type==='HMBManageNodeConnectionsRequest'){
    if(payload.expected_state_token!=='t'+node.token)throw Error('Unexpected token');
    node.token+=1;
    if(payload.operation==='disconnect') node.detached=true;
    if(payload.operation==='reconnect') node.detached=false;
  }else if(type!=='HMBGetNodeConnectionsRequest')throw Error('Unexpected request');
  const {detached,token}=node;
  return {node_name:payload.node_name,state_token:'t'+token,detached,can_disconnect:!detached,can_reconnect:detached,
    can_refresh:!detached,refresh_confirmed:payload.operation==='refresh',details:'',
    connections:[{kind:'wire',peer_name:'Fixture video',source_node_name:'Fixture video',target_node_name:payload.node_name,
      source_parameter_name:'out',target_parameter_name:'in',shots:[]}]};
}
const types=['HMBAgentLibrary','HMBAnalysisAgent','HMBColorLUTLibrary','HMBFinishLookLibrary','HMBImageAssetLibrary',
  'HMBImageBash','HMBImageGeneration','HMBPromptLibrary','HMBSeedanceGeneration','HMBSoundLibrary','HMBVideoPickerLibrary'];
const h=Y.createElement;
function Widget({type,kind}){
  const ref=Y.useRef(null);
  Y.useLayoutEffect(()=>{
    const element=ref.current;
    const state=event=>{element.dataset.mode=event.detail.active?'integrated':'fallback'};
    element.addEventListener('hmb-color-lut-header-state',state);
    document.dispatchEvent(new CustomEvent('hmb-color-lut-header-ready',{detail:{container:element}}));
    return ()=>{document.dispatchEvent(new CustomEvent('hmb-color-lut-header-retire',{detail:{container:element}}));
      element.removeEventListener('hmb-color-lut-header-state',state);};
  },[]);
  return h('div',{ref,'data-hmb-color-lut-widget':'','data-hmb-native-node-type':type,'data-kind':kind,
    style:kind==='measurement'?{opacity:0}:{}},
    h('header',null,h('span',{'data-hmb-native-identity':''}),h('span',{'data-hmb-native-actions':''}),
      h('span',{'data-widget-tools':''},'Source controls')));
}
function Header({type,name=type,library,collapsed}){
  const ref=Y.useRef(null), slots=hmbUse130IntegratedHeader(ref,name,type,library,collapsed);
  return hmb130IntegratedHeader(slots,h('div',{ref,'data-stock-header':''},
    h('b',null,type),h('div',null,hmb130ConnectionIcon(name,library),...hmb130HeaderItems(type,library,['reset']).map(action=>
      h('button',{key:action,onClick:bundledClick(name,library,()=>window.stockResets++,action)},action)))));
}
function App(){
  const [folded,setFolded]=Y.useState(false),[generation,setGeneration]=Y.useState(0);
  const basketHost=Y.useRef(null);
  Y.useLayoutEffect(()=>{
    const context={ready:true,empty:false,flowName:'fixture-flow',workflowName:'fixture-workflow',epoch:1};
    let activeContext=context;
    const controller=window.__hmbMountShotBasket({host:basketHost.current,context,request:async (action,payload)=>{
      const response=payload.native_view==='poll'&&payload.view_id===closedFixtureView?'closed':flowReady?'ready':'starting';
      const {flowName,workflowName}=activeContext;
      flowRequests.push({action,payload,flowName,workflowName,response});
      return {native_view:response};
    }});
    window.setFixtureFlow=value=>{
      controller.setContext(activeContext={...context,...value});
    };
    window.destroyFixtureFlow=()=>controller.destroy();
    return window.destroyFixtureFlow;
  },[]);
  window.setFolded=setFolded;window.remount=()=>setGeneration(value=>value+1);
  return h(Y.Fragment,null,h('div',{ref:basketHost}),...types.map(type=>
    h('div',{key:type,className:'react-flow__node','data-id':type==='HMBImageBash'?'reset':type},h(Header,{type,name:type==='HMBImageBash'?'reset':type,library:'HMB_GP_Production',collapsed:folded}),
      h(Widget,{type,kind:'measurement'}),!folded&&h('div',{key:generation,'data-visible-wrapper':'',
        style:type==='HMBPromptLibrary'&&generation===0?{opacity:0}:{}},h(Widget,{type,kind:'visible'})))),
    h('div',{className:'react-flow__node','data-id':'Standard'},h(Header,{type:'Standard',library:'Elsewhere'})));
}
w.createRoot(document.querySelector('#app')).render(h(App));
`;

const module = [runtime, basketSource, '(()=>{', candidate.slice(helperStart, helperEnd), fixture, '})();'].join('\n');
const browser = await nativeTestPlaywright().chromium.launch({headless:true, executablePath:nativeTestBrowserPath()});
try {
  const page = await browser.newPage({userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Electron/43.0.0'});
  const errors=[];
  page.on('pageerror', error=>{ errors.push(error.message); console.error(error.stack); });
  page.on('console', message=>{ if (message.type()==='error') console.error(message.text()); });
  page.on('requestfailed', request=>console.error(request.failure()?.errorText,request.url()));
  await page.route('**/*', route => {
    const url=new URL(route.request().url());
    if(url.origin!=='http://localhost') return route.abort();
    const dependency=dependencies.get(url.pathname.slice(1));
    if(dependency) return route.fulfill({contentType:'text/javascript',body:dependency});
    return url.pathname==='/fixture.js'
      ? route.fulfill({contentType:'text/javascript',body:module})
      : route.fulfill({contentType:'text/html',body:'<!doctype html><div id="app"></div><script type="module" src="/fixture.js"></script>'});
  });
  await page.goto('http://localhost/');
  await page.waitForFunction(()=>document.querySelectorAll('[data-hmb-0130-integrated-header]').length===10);
  const delayed = page.locator('[data-id="HMBPromptLibrary"]');
  assert.equal(await delayed.locator('[data-stock-header]:visible').count(),1);
  await delayed.locator('[data-visible-wrapper]').evaluate(wrapper=>{wrapper.style.opacity='1';});
  try {
    await page.waitForFunction(()=>document.querySelectorAll('[data-hmb-0130-integrated-header]').length===11, undefined, {timeout:5000});
  } catch (error) {
    console.error(await page.locator('#app').evaluate(node=>node.innerHTML.slice(0,3000)));
    throw error;
  }
  const flowIcons = '[data-hmb-flow-map-button]';
  assert.equal(await page.locator(`[data-kind="measurement"] ${flowIcons}`).count(),0);
  assert.equal(await page.locator('[data-stock-header]:visible').count(),1);
  // The Editor can recycle the slot elements in place. The header must
  // return to the native surface while the slot contract is incomplete.
  const promptIdentity=delayed.locator('[data-kind="visible"] [data-hmb-native-identity]');
  await promptIdentity.evaluate(slot=>slot.removeAttribute('data-hmb-native-identity'));
  await delayed.locator('[data-stock-header]:visible').waitFor({timeout:2500});
  await delayed.locator('[data-kind="visible"] header > span').first().evaluate(slot=>slot.setAttribute('data-hmb-native-identity',''));
  await delayed.locator('[data-kind="visible"]').locator(flowIcons).waitFor();
  assert.equal(await delayed.locator('[data-stock-header]:visible').count(),0);
  const agent=page.locator('[data-id="HMBAgentLibrary"]');
  const flowIcon = node => node.getByRole('button',{name:'HMB Flow 연결 지도 열기',exact:true});
  const opens = () => page.evaluate(()=>flowRequests.filter(row=>row.payload.native_view==='open'));
  const headerIcons=page.locator('[data-kind="visible"]').getByRole('button',{name:'HMB Flow 연결 지도 열기',exact:true});
  assert.equal(await headerIcons.count(),11);
  assert.equal(await page.getByRole('button',{name:'HMB Flow',exact:true}).count(),0);
  assert.equal(await page.locator('[data-id="Standard"]').locator(flowIcons).count(),0);
  assert.deepEqual(await page.evaluate(()=>flowRequests),[],'Headers do not poll the map before opening it');
  const icon=await flowIcon(agent).evaluate(button=>{
    const {width,height}=button.getBoundingClientRect();
    const paths=[...button.querySelectorAll('svg path')].map(path=>path.getAttribute('d'));
    return {width,height,paths};
  });
  assert.deepEqual({width:icon.width,height:icon.height},{width:24,height:24},'The previous compact header slot is reused');
  assert.deepEqual(icon.paths,[
    'M10 13a5 5 0 0 0 7.1 0l3-3a5 5 0 0 0-7.1-7.1l-1.7 1.7',
    'M14 11a5 5 0 0 0-7.1 0l-3 3a5 5 0 0 0 7.1 7.1l1.7-1.7',
  ],'The chain glyph keeps both original paths');
  await flowIcon(agent).click();
  await page.waitForFunction(()=>flowRequests.some(row=>row.payload.native_view==='open'));
  const [firstOpen] = await opens();
  assert.equal(firstOpen.action,'flow_map');
  assert.match(firstOpen.payload.view_id,/^[0-9a-f-]{36}$/i);
  await flowIcon(delayed).press('Enter');
  await page.waitForFunction(()=>flowRequests.some(row=>row.payload.native_view==='poll'));
  assert.equal((await opens()).length,1,'A second node reuses the active Flow');
  assert.equal(await page.locator('[data-hmb-connection-manager]').count(),0);
  assert.equal(await page.getByRole('button',{name:'연결 해제',exact:true}).count(),0);
  assert.equal(await page.getByRole('button',{name:'다시 연결',exact:true}).count(),0);
  assert.deepEqual(await page.evaluate(()=>requests),[],'The Flow icon only reads Flow state');
  await page.evaluate(()=>{flowReady=true;setFixtureFlow({flowName:'other-flow',ready:false,epoch:2});});
  await page.waitForFunction(id=>flowRequests.some(row=>row.payload.native_view==='close'&&row.payload.view_id===id),firstOpen.payload.view_id);
  await flowIcon(agent).click();
  assert.equal((await opens()).length,1,'An inactive workflow cannot open a viewer');
  await page.evaluate(()=>setFixtureFlow({flowName:'other-flow',epoch:2}));
  await flowIcon(agent).click();
  await page.waitForFunction(()=>flowRequests.filter(row=>row.payload.native_view==='open').length===2);
  const [, secondOpen] = await opens();
  assert.notEqual(secondOpen.payload.view_id,firstOpen.payload.view_id);
  const acknowledgeClosed = async id=>{
    await page.evaluate(viewId=>{closedFixtureView=viewId;},id);
    await page.waitForFunction(viewId=>flowRequests.some(row=>row.payload.view_id===viewId&&row.response==='closed'),id);
  };
  await acknowledgeClosed(secondOpen.payload.view_id);

  const nodeTypes=await headerIcons.evaluateAll(buttons=>buttons.map(button=>({
    type:button.closest('[data-hmb-native-node-type]').dataset.hmbNativeNodeType,
    nodeName:button.dataset.hmbFlowMapButton,
  })));
  const perLibrary=[];
  const openedViews=new Set([firstOpen.payload.view_id,secondOpen.payload.view_id]);
  for (const {type,nodeName} of nodeTypes) {
    const header=page.locator(`[data-kind="visible"][data-hmb-native-node-type="${type}"]`);
    const button=flowIcon(header);
    const label=await button.getAttribute('aria-label');
    assert.equal(label,'HMB Flow 연결 지도 열기');
    const before=(await opens()).length;
    await button.click();
    await page.waitForFunction(count=>flowRequests.filter(row=>row.payload.native_view==='open').length===count,before+1);
    const opened=(await opens()).at(-1);
    assert.equal(opened.action,'flow_map');
    assert.deepEqual([opened.workflowName,opened.flowName],['fixture-workflow','other-flow']);
    const view=opened.payload.view_id;
    assert.ok(!openedViews.has(view),'Independent click opens a new view after the previous one closes');
    openedViews.add(view);
    assert.equal(await page.locator('[data-hmb-connection-manager]').count(),0);
    assert.equal(await page.getByRole('button',{name:'연결 해제',exact:true}).count(),0);
    assert.equal(await page.getByRole('button',{name:'다시 연결',exact:true}).count(),0);
    await acknowledgeClosed(view);
    perLibrary.push({type,node_name:nodeName,accessible_label:label,workflow_name:opened.workflowName,
      flow_name:opened.flowName,request:opened.action,viewer_id:view,closed_before_next:true,legacy_modal:0});
  }
  assert.equal(new Set(perLibrary.map(row=>row.type)).size,11);
  assert.deepEqual(await page.evaluate(()=>requests),[],'Each icon opens a view without querying or changing the old link panel');
  await flowIcon(agent).click();
  const lastOpen=(await opens()).at(-1);
  assert.equal((await opens()).length,14);
  await page.evaluate(()=>destroyFixtureFlow());
  await page.waitForFunction(id=>flowRequests.some(row=>row.payload.native_view==='close'&&row.payload.view_id===id),lastOpen.payload.view_id);
  await flowIcon(agent).click();
  assert.equal((await opens()).length,14,'A destroyed canvas cannot open another viewer');
  await agent.getByRole('button',{name:'reset',exact:true}).click();
  await page.waitForFunction(()=>requests.some(row=>row.payload.operation==='refresh'));
  const ops=await page.evaluate(()=>requests.filter(row=>row.type==='HMBManageNodeConnectionsRequest').map(row=>row.payload.operation));
  assert.deepEqual(ops,['refresh']);
  assert.equal(await page.evaluate(()=>requests.find(row=>row.payload.operation==='refresh').payload.node_name),'HMBAgentLibrary');
  await page.evaluate(()=>{
    for(const id of ['HMBPromptLibrary','reset']){
      [...document.querySelectorAll('[data-id="'+id+'"] [data-kind="visible"] button')].find(button=>button.textContent==='reset').click();
    }
    window.stockResets=0;
  });
  await page.waitForFunction(()=>requests.filter(row=>row.payload.operation==='refresh').length===3);
  assert.deepEqual((await page.evaluate(()=>requests.filter(row=>row.payload.operation==='refresh').map(row=>row.payload.node_name))).sort(),
    ['HMBAgentLibrary','HMBPromptLibrary','reset']);
  const otherOwners=await page.evaluate(()=>{
    const owners=[];
    for(const node of document.querySelectorAll('.react-flow__node[data-id]')){
      if(['HMBAgentLibrary','HMBPromptLibrary','reset','Standard'].includes(node.dataset.id))continue;
      [...node.querySelectorAll('[data-kind="visible"] button')].find(button=>button.textContent==='reset').click();
      owners.push(node.dataset.id);
    }
    return owners;
  });
  assert.equal(otherOwners.length,8);
  await page.waitForFunction(()=>requests.filter(row=>row.payload.operation==='refresh').length===11);
  assert.deepEqual((await page.evaluate(()=>requests.filter(row=>row.payload.operation==='refresh').slice(3).map(row=>row.payload.node_name))).sort(),
    otherOwners.sort());
  await page.locator('[data-id="Standard"]').getByRole('button',{name:'reset',exact:true}).click();
  assert.equal(await page.evaluate(()=>stockResets),1);
  const sound=page.locator('[data-id="HMBSoundLibrary"] [data-kind="visible"]');
  const requestSound=()=>sound.evaluate(container=>{
    window.soundReplies??=0;
    container.dispatchEvent(new CustomEvent('hmb-sound-read-snapshot',{detail:{
      expectedStreamId:'sound-fixture-stream',receive:()=>window.soundReplies++,
    }}));
  });
  await requestSound();
  assert.equal(await page.evaluate(()=>soundReads.length),0,'No read before the editor canvas has a scope');
  const scope={workflow_name:'saved-fixture',flow_name:'fixture-flow'};
  await page.evaluate(value=>{soundScope=value;},scope);
  for(let attempt=0;attempt<2;attempt++){
    await requestSound();
    await page.evaluate(()=>soundReads.shift()(true));
  }
  assert.equal(await page.evaluate(()=>soundReplies),0,'Pending reads cannot replace the Sound UI');
  await requestSound();
  await page.evaluate(()=>soundReads.shift()());
  await page.waitForFunction(()=>soundReplies===1);
  assert.deepEqual(await page.evaluate(()=>requests.findLast(row=>row.type==='HMBGetSoundUISnapshotRequest').payload),
    {...scope,node_name:'HMBSoundLibrary',expected_stream_id:'sound-fixture-stream'});
  await requestSound();
  await page.evaluate(()=>{soundScope={...soundScope,flow_name:'another-flow'};soundReads.shift()();});
  assert.equal(await page.evaluate(()=>soundReplies),1,'Retired flow cannot restore Sound UI');
  await requestSound();
  await page.evaluate(()=>{soundSession='new-session';soundReads.shift()();});
  assert.equal(await page.evaluate(()=>soundReplies),1,'Retired session cannot restore Sound UI');
  assert.equal(await page.locator('[data-id="HMBImageAssetLibrary"]').getByRole('button',{name:'run',exact:true}).count(),0);
  await page.evaluate(()=>remount());
  await page.waitForFunction(selector=>document.querySelectorAll(`[data-kind="visible"][data-mode="integrated"] ${selector}`).length===11,flowIcons);
  await page.evaluate(()=>setFolded(true));
  await page.waitForFunction(()=>!document.querySelector('[data-hmb-0130-integrated-header]'));
  assert.equal(await page.locator('[data-stock-header]:visible').count(),12);
  await page.evaluate(()=>setFolded(false));
  await page.waitForFunction(()=>document.querySelectorAll('[data-hmb-0130-integrated-header]').length===11);
  assert.deepEqual(errors,[]);
  if (process.env.HMB_LIFECYCLE_REPORT_DIR) {
    fs.writeFileSync(path.join(process.env.HMB_LIFECYCLE_REPORT_DIR,'header-0130.json'), JSON.stringify({
      passed:true, editor_source_sha256:editorSourceHash, header_sha256:sha(candidateBytes),
      integrated_headers:await page.locator('[data-hmb-0130-integrated-header]').count(),flow_entry:'existing node-header chain icon',
      native_flow_open_requests:(await opens()).length,flow_icon:icon,
      independently_clicked_libraries:perLibrary,
    }, null, 2)+'\n');
  }
  console.log('11 HMB headers, delayed visibility, remount/fold, Flow icon, native-view lifecycle and safe refresh: PASS');
} finally { await browser.close(); }
