// Actual Asset/bridge modules; synthetic CGT replies; no SDK, account or live graph calls.
import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';


import { nativeTestBrowserPath, nativeTestPlaywright } from './_hmb_native_editor_fixture.mjs';

const root=new URL('../../',import.meta.url);
const playwright=nativeTestPlaywright();
const sources={
 '/asset.js':fs.readFileSync(new URL('widgets/HMBImageAssetLibraryWidget.js',root),'utf8'),
 '/bridge.js':fs.readFileSync(new URL('widgets/HMBImageAssetThumbnailPatchBridgeWidget.js',root),'utf8'),
};
const html=`<!doctype html><meta charset="utf-8"><style>body{background:#101420}.react-flow__node{width:1300px;position:relative}#measure{position:absolute;visibility:hidden;top:0}#footer{position:absolute;opacity:0;top:0}</style>
<article class="react-flow__node" data-id="Synthetic Asset"><section id="visible"><div id="asset"></div><div data-parameter-name="HMB_IMAGE_ASSET_THUMBNAIL_PATCH"><div id="a"></div></div></section><section id="measure"><div id="b"></div></section><section id="footer"><div id="c"></div></section></article>
<script type="module">
import asset,* as api from '/asset.js';import bridge,{hmbImageAssetThumbnailPatchBridgeRegistry as registry} from '/bridge.js';
window.registry=registry;window.handles={};window.requests=[];window.host=api.hmbNormalizeImageAssetState({});window.runtime=host.shot_routing.publisher_instance_uuid;
window.value=id=>({schema:'hmb-image-asset-thumbnail-bridge',version:1,runtime_instance_id:id||runtime,catalog_page_version:1});
const catalog={schema:'hmb-cgt-own-tasks',version:1,status:'ready',projects:[{id:'11111111-1111-4111-8111-111111111111',entity:'katuri8',name:'까투리8',display_name:'Katuri8',database:'proj_fixture',status:'Active'}],project:null,tasks:[],can_bind:false};
window.callback=owner=>request=>{requests.push({owner,operation:request.operation,runtime:request.runtime_instance_id});if(request.operation==='cgt_catalog'){
 handles[owner.startsWith('visible')?'a':owner==='measurement'?'b':'c']?.update({value:{...request,phase:'result',state:catalog,outcome:'ready'},onChange:callback(owner)});
}};
window.mountBridge=(id,owner,runtimeId)=>{handles[id]=bridge(document.getElementById(id),{value:value(runtimeId),onChange:callback(owner)});return handles[id];};
window.assetHandle=asset(document.getElementById('asset'),{value:JSON.stringify(host),onChange(){throw Error('Unexpected authored Asset edit');}});
mountBridge('a','visible');mountBridge('b','measurement');mountBridge('c','footer');
window.send=id=>registry().get(id||runtime).dispatch({schema:'hmb-image-asset-thumbnail-bridge',operation:'cgt_cancel',phase:'request',runtime_instance_id:id||runtime,request_id:crypto.randomUUID(),session_id:crypto.randomUUID(),project_identity:''});
window.ready=true;
</script>`;
const workflowHtml=`<!doctype html><meta charset="utf-8">
<nav>
 <button role="tab" data-workflow-id="original" aria-selected="true">Original workflow</button>
 <button role="tab" data-workflow-id="blank" aria-selected="false">Blank workflow</button>
 <button role="tab" data-workflow-id="sibling" aria-selected="false">Sibling workflow</button>
</nav>
<article class="react-flow__node" data-id="Same Asset" id="original"><div id="original-bridge"></div></article>
<article class="react-flow__node" data-id="Same Asset" id="sibling"><div id="sibling-bridge"></div></article>
<script type="module">
import bridge,{hmbImageAssetThumbnailPatchBridgeRegistry as registry} from '/bridge.js';
const native = new URLSearchParams(location.search).has('native');
const runtimeId = crypto.randomUUID();
const requests = [];
const tabs = [...document.querySelectorAll('[role="tab"]')];
let activeWorkflow = 'original';
if (native) window.__hmbImageAssetActiveWorkflow0130 = () => activeWorkflow;

const mount = workflowId => bridge(document.getElementById(workflowId + '-bridge'), {
 value: {schema:'hmb-image-asset-thumbnail-bridge',version:1,runtime_instance_id:runtimeId},
 ...(native ? {hmbWorkflowId:workflowId,hmbIsWorkflowCurrent:() => activeWorkflow === workflowId} : {}),
 onChange: request => requests.push({owner:workflowId,operation:request.operation}),
});
const owner = workflowId => registry().get(runtimeId)?.forNode('Same Asset',document.getElementById(workflowId));
const select = workflowId => {
 activeWorkflow = workflowId;
 // A native switch can change its store before the tab DOM updates.
 if (!native) for (const tab of tabs) tab.setAttribute('aria-selected',String(tab.dataset.workflowId === workflowId));
};
const hydrate = transport => transport.dispatch({
 operation:'hydrate',runtime_instance_id:runtimeId,request_id:crypto.randomUUID(),
 project_uid:'fixture-project',manifest_signature:'fixture-revision',asset_library_ids:['fixture-asset'],
});
const original = mount('original');
window.workflowOwner = {mount,owner,select,hydrate,original,requests};
</script>`;

async function checkWorkflowOwnership(browser, address, scope) {
 const page = await browser.newPage();
 const errors = [];
 page.on('pageerror',error => errors.push(error.message));
 const verify = (actual, expected, message) => assert.deepEqual(actual,expected,scope + ' · ' + message);
 try {
  await page.route('**/*',route => route.request().url().startsWith(address + '/') ? route.continue() : route.abort());
  await page.clock.install({time:new Date(0)});
  await page.goto(address + '/workflow-owner.html' + (scope === 'native' ? '?native' : ''));
  await page.waitForFunction(() => window.workflowOwner);
  const blank = await page.evaluate(async () => {
   const fixture = window.workflowOwner;
   const original = fixture.originalOwner = fixture.owner('original');
   fixture.hydrate(original);
   fixture.pendingRead = original.queryWidgetLease().then(() => 'resolved',() => 'rejected');
   fixture.select('blank');
   let hydrateBlocked = false;
   try { fixture.hydrate(original); } catch { hydrateBlocked = true; }
   const inactiveRead = original.queryWidgetLease().then(() => 'resolved',() => 'rejected');
   return {
    stillMounted:document.getElementById('original-bridge').isConnected,
    hydrateBlocked,
    inactiveRead:await inactiveRead,
    requests:fixture.requests.slice(),
   };
  });
  const originalRequests = [
   {owner:'original',operation:'hydrate'},
   {owner:'original',operation:'widget_authority'},
  ];
  verify(blank,{stillMounted:true,hydrateBlocked:true,inactiveRead:'rejected',requests:originalRequests},
   'a mounted bridge cannot send an operation while a blank workflow is active');
  await page.clock.runFor(10_100);
  verify(await page.evaluate(async () => ({
   pendingRead:await window.workflowOwner.pendingRead,requests:window.workflowOwner.requests,
  })),{pendingRead:'rejected',requests:originalRequests},'an in-flight authority read cannot retry after switching');

  const sibling = await page.evaluate(async () => {
   const fixture = window.workflowOwner;
   fixture.select('sibling');
   fixture.sibling = fixture.mount('sibling');
   let hydrateBlocked = false;
   try { fixture.hydrate(fixture.originalOwner); } catch { hydrateBlocked = true; }
   const inactiveRead = await fixture.originalOwner.queryWidgetLease().then(() => 'resolved',() => 'rejected');
   fixture.hydrate(fixture.owner('sibling'));
   return {hydrateBlocked,inactiveRead,requests:fixture.requests.slice()};
  });
  const siblingRequests = [...originalRequests,{owner:'sibling',operation:'hydrate'}];
  verify(sibling,{hydrateBlocked:true,inactiveRead:'rejected',requests:siblingRequests},
   'a same-name node with the same runtime receives only its own workflow requests');
  verify(await page.evaluate(() => {
   const fixture = window.workflowOwner;
   fixture.select('original');
   fixture.hydrate(fixture.owner('original'));
   fixture.sibling.cleanup();
   fixture.original.cleanup();
   return fixture.requests;
  }),[...siblingRequests,{owner:'original',operation:'hydrate'}],'switching back routes normally through the original mount');
  verify(errors,[],'the browser recorded no unexpected errors');
  return 5;
 } finally { await page.close(); }
}

const server=http.createServer((req,res)=>{
 const pathname = new URL(req.url,'http://127.0.0.1').pathname;
 res.setHeader('Content-Type',sources[pathname]?'text/javascript':'text/html');
 res.end(sources[pathname] || (pathname === '/workflow-owner.html' ? workflowHtml : html));
});
await listenBrowserSafeLoopback(server);let browser,checks=0;
try{
 browser=await playwright.chromium.launch({executablePath:nativeTestBrowserPath(),headless:true});
 const page=await browser.newPage({viewport:{width:1500,height:1100}}),errors=[];page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>route.request().url().startsWith('http://127.0.0.1:')?route.continue():route.abort());
 await page.goto('http://127.0.0.1:'+server.address().port);await page.waitForFunction(()=>window.ready);
 const single=await page.evaluate(async()=>{
   const {default:bridge}=await import('/bridge.js');
   const node=document.createElement('article'),row=document.createElement('div'),host=document.createElement('div');
   node.className='react-flow__node';node.dataset.id='Single';row.dataset.parameterName='HMB_IMAGE_ASSET_THUMBNAIL_PATCH';
   node.append(row);row.append(host);document.body.append(node);
   const id=crypto.randomUUID(),payload=value(id),calls=[];
   const props=i=>({value:payload,onChange:()=>calls.push(i)});
   const handle=bridge(host,props(0)),entry=()=>registry().get(id);
   const observer=new MutationObserver(()=>{});
   observer.observe(host,{attributes:true,attributeFilter:['aria-hidden']});
   const computed=window.getComputedStyle;
   let styleReads=0;
   window.getComputedStyle=function(element,...args){
     if(element===row||element===node)styleReads++;
     return computed.call(this,element,...args);
   };
   try{
     for(let i=1;i<=40;i++)handle.update(props(i));
   }finally{window.getComputedStyle=computed;}
   const hiddenWrites=observer.takeRecords().length;
   const transport=entry().forNode('Single',node);
   const request={operation:'hydrate',runtime_instance_id:id,request_id:crypto.randomUUID(),
     project_uid:'fixture',manifest_signature:'fixture',asset_library_ids:['card']};
   transport.dispatch(request);
   const wrongScope=!entry().forNode('Other',node)&&!entry().forNode('Single',document.querySelector('[data-id="Synthetic Asset"]'));
   const blocked=op=>{try{op();return false;}catch{return true;}};
   const wrongLease=blocked(()=>transport.dispatch({...request,widget_runtime_lease:crypto.randomUUID()}));
   node.remove();
   const detached=!entry().forNode('')&&blocked(()=>entry().dispatch(request));
   document.body.append(node);
   node.dataset.id='Updated';
   const moved=blocked(()=>transport.dispatch(request))&&!!entry().forNode('Updated',node);
   host.setAttribute('aria-hidden','false');
   observer.takeRecords();
   handle.update(props(41));
   const restored=observer.takeRecords().length===1&&host.getAttribute('aria-hidden')==='true';
   observer.disconnect();
   entry().forNode('Updated',node).dispatch(request);
   handle.cleanup();node.remove();
   return {styleReads,hiddenWrites,calls,wrongScope,wrongLease,detached,moved,restored,retired:!entry()};
 });
 console.log('Single bridge owner, 40 echoes',single);
 assert.deepEqual(single,{styleReads:0,hiddenWrites:0,calls:[40,41],wrongScope:true,wrongLease:true,detached:true,
   moved:true,restored:true,retired:true});checks++;
 assert.deepEqual(await page.evaluate(()=>['a','b','c'].map(id=>document.getElementById(id).getBoundingClientRect().height)),[0,0,0],'Transport mounts without a visible widget height');checks++;
 assert.equal(await page.evaluate(()=>['a','b','c'].some(id=>document.getElementById(id).querySelector('button,input,select,textarea,.react-flow__handle'))),false,'Transport exposes no authoring controls or connection handles');checks++;
 assert.equal(await page.evaluate(()=>registry().get(runtime).bridgeOwners.size),3);checks++;
 await page.locator('[data-shot-add]').click();await page.waitForFunction(()=>document.querySelector('[data-hier-cgt-project] option')?.textContent==='프로젝트 선택 필요');
 await page.waitForFunction(()=>document.querySelector('[data-hier-cgt-project]')?.textContent.includes('Katuri8'));
 assert.equal(await page.locator('[data-hier-cgt-project] option').last().getAttribute('value'),'11111111-1111-4111-8111-111111111111');checks++;
 assert.equal(await page.evaluate(()=>requests.filter(row=>row.operation==='cgt_catalog').at(-1).owner),'visible');checks++;
 const beforeCleanup=await page.evaluate(()=>requests.length);
 await page.evaluate(()=>{handles.c.cleanup();handles.b.cleanup();});
 assert.equal(await page.evaluate(()=>requests.length),beforeCleanup,'Owner cleanup restores transport without scheduling new host work');checks++;
 assert.equal(await page.evaluate(()=>typeof registry().get(runtime)?.dispatch),'function');checks++;
 assert.equal(await page.evaluate(()=>registry().get(runtime).bridgeOwners.size),1);checks++;
 await page.locator('[data-hier-cgt-refresh]').click();await page.waitForFunction(()=>requests.filter(row=>row.operation==='cgt_catalog').length===2);
 assert.equal(await page.evaluate(()=>requests.at(-1).owner),'visible');checks++;
 assert.equal(await page.locator('[data-hier-cgt-status]').innerText(),'CGT 프로젝트를 선택하세요.');checks++;
 await page.evaluate(()=>{handles.a.update({value:value(),onChange:callback('visible-latest')});});
 await page.locator('[data-hier-cgt-refresh]').click();await page.waitForFunction(()=>requests.filter(row=>row.operation==='cgt_catalog').length===3);
 assert.equal(await page.evaluate(()=>requests.at(-1).owner),'visible-latest');checks++;
 await page.evaluate(()=>{mountBridge('b','measurement');document.getElementById('visible').style.opacity='0';document.getElementById('measure').style.visibility='visible';send();});
 assert.equal(await page.evaluate(()=>requests.at(-1).owner),'measurement','Dispatch rechecks current visibility without an observer/timer or stale owner callback');checks++;
 await page.evaluate(()=>{document.getElementById('visible').style.opacity='1';document.getElementById('measure').style.visibility='hidden';send();});
 assert.equal(await page.evaluate(()=>requests.at(-1).owner),'visible-latest');checks++;
 await page.evaluate(()=>{window.retired=registry().get(runtime).dispatch;handles.a.cleanup();send();});
 assert.equal(await page.evaluate(()=>requests.at(-1).owner),'measurement','A hidden surviving SDK carrier remains usable after visible teardown');checks++;
 const stale=await page.evaluate(()=>{handles.b.cleanup();try{retired({});return false;}catch{return true;}});
 assert.equal(stale,true);checks++;
 const remount=await page.evaluate(()=>{mountBridge('a','visible');try{retired({});return false;}catch{return true;}});
 assert.equal(remount,true,'A retired group cannot route commands into a replacement group');checks++;
 const moved=await page.evaluate(()=>{window.old=registry().get(runtime).dispatch;handles.a.update({value:{...value('SYNTHETIC-NEW-RUNTIME'),phase:'idle'},onChange:callback('visible-latest')});let blocked=false;try{old({});}catch{blocked=true;}return {blocked,oldDispatch:typeof registry().get(runtime)?.dispatch,newDispatch:typeof registry().get('SYNTHETIC-NEW-RUNTIME')?.dispatch};});
 assert.deepEqual(moved,{blocked:true,oldDispatch:'undefined',newDispatch:'function'});checks+=3;
 const mismatch=await page.evaluate(()=>{const before=requests.length;try{send(runtime);}catch{};const wrong={operation:'cgt_catalog',runtime_instance_id:runtime,request_id:crypto.randomUUID(),session_id:crypto.randomUUID()};let blocked=false;try{registry().get('SYNTHETIC-NEW-RUNTIME').dispatch(wrong);}catch{blocked=true;}return {blocked,noCallback:requests.length===before};});
 assert.deepEqual(mismatch,{blocked:true,noCallback:true});checks+=2;
 await page.evaluate(()=>{handles.a.cleanup();assetHandle.cleanup();});
 assert.equal(await page.evaluate(()=>Array.from(registry().values()).some(entry=>entry.dispatch)),false);checks++;
 assert.deepEqual(errors,[]);checks++;
 const address = 'http://127.0.0.1:' + server.address().port;
 for (const scope of ['native','stock']) checks += await checkWorkflowOwnership(browser,address,scope);
 console.log(JSON.stringify({test:'HMB_Image_Asset_Thumbnail_Bridge_Owner_Regression',status:'PASS',checks,scope:'Actual Asset CGT dialog and bridge modules in isolated Chrome; no SDK/app/account/server calls',external_calls:0,paid_calls:0}));
}finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));}
