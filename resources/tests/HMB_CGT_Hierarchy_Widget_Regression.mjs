// Actual product widgets with a synthetic CGT read/confirmation boundary.
import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import {randomUUID} from 'node:crypto';
import * as w from '../../widgets/HMBImageAssetLibraryWidget.js';
import {nativeTestPlaywright,nativeTestBrowserPath} from './_hmb_native_editor_fixture.mjs';

const playwright=nativeTestPlaywright();
const browserPath=nativeTestBrowserPath();
const report=process.env.HMB_CGT_REPORT_DIR;
if(report)fs.mkdirSync(report,{recursive:true});
// Preserve the 1000 x 682 composition at a single, viewport-safe scale.
const emptyDialogGeometryBaseline=[
 {width:1250,height:1000,zoom:1,scale:.55,rect:{x:125,y:159,width:1000,height:682}},
 {width:900,height:720,zoom:.8,scale:.7,rect:{x:27,y:71.514,width:846,height:576.972}},
 {width:600,height:850,zoom:1,scale:.55,rect:{x:18,y:232.676,width:564,height:384.648}},
 {width:1250,height:1000,zoom:1.25,scale:1.1,rect:{x:125,y:159,width:1000,height:682}},
];
if(report)fs.writeFileSync(path.join(report,'cgt-dialog-empty-geometry-baseline.json'),JSON.stringify({
 scope:'Actual product widget in synthetic offline Chrome fixture',fixedComposition:true,
 test:'HMB_CGT_Hierarchy_Widget_Regression.mjs',cases:emptyDialogGeometryBaseline,
},null,2));
const initial=w.hmbNormalizeImageAssetState({project_root:'C:/fixture/superwings12',project_id:'superwings12',project_uid:'fixture-project'});
const account=randomUUID().toUpperCase(),pipeline=randomUUID().toUpperCase(),projectId=randomUUID().toUpperCase();
const tasks=Array.from({length:6},(_,i)=>{
 const id=randomUUID().toUpperCase();return {task_id:id,identity:{entity_id:randomUUID().toUpperCase(),task_id:id,pipeline_id:pipeline},
  source_name:`e201s${String(i+69).padStart(3,'0')}c001__`,episode:'e201',pipeline_id:pipeline,artist:'Synthetic Artist',status:'Work'};
});
for(const [sourceName,episode] of [['e201s080c001__','CGT Special Episode'],['e202s001c001__',undefined],['CGT Unassigned Shot',undefined]]){
 const id=randomUUID().toUpperCase();tasks.push({task_id:id,identity:{entity_id:randomUUID().toUpperCase(),task_id:id,pipeline_id:pipeline},
  source_name:sourceName,...(episode===undefined?{}:{episode}),pipeline_id:pipeline,artist:'Synthetic Artist',status:'Work'});
}
const expectedNames=['e201s069c001__','e201_s070c001-s071c001-s072c001__','e201s071c001__','e201s072c001__','e201s073c001__'];
const expectedPreview=[0,1,4].map(i=>expectedNames[i]);
const taskKey=i=>'cgt:'+tasks[i].task_id.toLowerCase();
const snapshot={schema:'hmb-cgt-own-tasks',version:1,status:'ready',origin:'https://192.168.200.18:8383',
 account_id:account,account:'fixture-login',account_name:'Synthetic Artist',project:{id:projectId,entity:'superwings12',name:'Synthetic SW12',database:'proj_fixture_sw12',status:'Active'},tasks,
 projects:[{id:projectId,entity:'superwings12',name:'Synthetic SW12',database:'proj_fixture_sw12',status:'Active'},
  {id:randomUUID().toUpperCase(),entity:'Katuri8',name:'Synthetic Katuri8',database:'proj_fixture_katuri8',status:'Active'}],
 can_bind:true,tls_verified:true,hostname_verified:true};
const html=`<!doctype html><html><body style="background:#101420;margin:0"><article class="react-flow__node" data-id="CGT Fixture"><div id="widget"></div><div data-parameter-name="HMB_IMAGE_ASSET_THUMBNAIL_PATCH"><div id="bridge"></div></div></article><script type="module">
import mount,* as w from '/widget.js';import bridgeMount from '/bridge.js';
window.w=w;window.host=w.hmbNormalizeImageAssetState(${JSON.stringify(initial)});window.catalog=${JSON.stringify(snapshot)};
window.requests=[];window.commits=[];window.localWrites=[];window.pending=null;window.rejected=false;window.syncEcho=false;window.authorityReplies=[];
window.graphEpoch=0;window.targetProjects={};
window.bridgeProps=value=>({value,nodeName:'CGT Fixture',parameterName:'HMB_IMAGE_ASSET_THUMBNAIL_PATCH',
 ui_options:{widget:'HMBImageAssetThumbnailPatchBridgeWidget',library:'HMB_GP_Production'},disabled:false,onChange:window.dispatch});
window.finish=()=>{const req=window.pending;if(!req)return;window.pending=null;let state=structuredClone(window.catalog),outcome='ready';
 if(req.operation==='cgt_catalog'&&state.status==='ready'){
   if(req.cgt_project_id){const selected=state.projects.find(item=>item.id===req.cgt_project_id);
    if(selected){
     const mapped=window.targetProjects[selected.id];
     state.project=selected;state.can_bind=mapped?.can_bind??(Boolean(req.project_identity)&&selected.entity==='superwings12');
     if(mapped)state.target_project_identity=mapped.root.toLowerCase();
     if(selected.entity!=='superwings12')state.tasks=[{...state.tasks[0],source_name:'e301s001c001__'}].filter(item=>item.task_id);}}
  else if(!req.project_identity){state.project=null;state.tasks=[];state.can_bind=false;}}
 if(req.operation==='cgt_confirm'){
  if(window.rejected){state={status:window.rejected};outcome='rejected';}
  else{
   let base=window.host,edit=req.hierarchy_request;
   const mapped=window.targetProjects[req.cgt_project_id];
   if(mapped){
    if(!mapped.can_bind||edit.binding.project_identity!==mapped.root.toLowerCase()||
       req.project_identity!==w.hmbShotHierarchyEditStructure(base).project_identity)throw new Error('Unexpected CGT project switch');
    // The synthetic host checks the original edit base before projecting the validated target.
    edit=w.hmbRebaseShotHierarchyEdit(base,edit);
    delete edit.expected_structure;
    base=w.hmbNormalizeImageAssetState({...base,project_root:mapped.root,project_id:mapped.entity,project_uid:mapped.uid});
   }
   window.host=w.hmbNormalizeImageAssetState(w.hmbApplyShotHierarchyEdit(base,edit));
   window.commits.push(structuredClone(req.hierarchy_request));outcome='committed';state={status:'committed'};window.controller.update(window.props());}}
 window.bridgeController.update(window.bridgeProps({...req,phase:'result',state,outcome}));};
window.dispatch=req=>{window.requests.push(structuredClone(req));
 if(req.operation==='widget_authority'){
  const epoch=window.graphEpoch;
  queueMicrotask(()=>{if(epoch!==window.graphEpoch)return;
   window.controller.update(window.props());
   const reply={...req,phase:'result',widget_runtime_lease:window.host.widget_runtime_lease,
    canonical_node_name:'CGT Fixture',canonical_scope:w.hmbImageAssetAuthorityScope(window.host),catalog_page_version:1};
   window.authorityReplies.push(structuredClone(reply));
   window.bridgeController.update(window.bridgeProps(reply));});
  return;
 }
 if(req.operation==='cgt_cancel')window.pending=null;else window.pending=req;};
window.props=()=>({value:JSON.stringify(window.host),nodeName:'CGT Fixture',parameterName:'HMB_IMAGE_ASSET_STATE',
 ui_options:{widget:'HMBImageAssetLibraryWidget',library:'HMB_GP_Production'},disabled:false,onChange:value=>{
 const raw=JSON.parse(value);if(raw.__hmb_manifest_poll_nonce)return;
 const edit=raw.edits||raw,req=edit.shot_hierarchy_request;
 if(req?.schema){
  const cgtRows=binding=>(binding?.members||[]).filter(row=>row.origin==='cgt');
  if(JSON.stringify(cgtRows(req.binding))!==JSON.stringify(cgtRows(window.host.shot_hierarchy)))throw new Error('CGT confirmation bypassed server validation');
  window.host=w.hmbNormalizeImageAssetState(w.hmbApplyShotHierarchyEdit(window.host,req));
 }else window.host=w.hmbNormalizeImageAssetState({...window.host,...edit});
 window.host.ui_edit_revision=raw.ui_edit_revision;window.localWrites.push(structuredClone(edit));
 if(window.syncEcho){window.host.scan_revision+=17;window.host.manifest_signature='canonical-sync-scan';window.controller.update(window.props());}
 else queueMicrotask(()=>window.controller.update(window.props()));
}});
window.openGraph=value=>{window.controller?.cleanup();window.bridgeController?.cleanup();window.graphEpoch++;
 window.host=w.hmbNormalizeImageAssetState({...value,widget_runtime_lease:value.widget_runtime_lease||crypto.randomUUID()});
 window.controller=mount(document.getElementById('widget'),window.props());
 window.bridgeController=bridgeMount(document.getElementById('bridge'),window.bridgeProps({schema:'hmb-image-asset-thumbnail-bridge',version:1,
  runtime_instance_id:window.host.shot_routing.publisher_instance_uuid,widget_runtime_lease:window.host.widget_runtime_lease,catalog_page_version:1}));};window.ready=true;
</script></body></html>`;
const library=process.env.HMB_TEST_LIBRARY_ROOT||new URL('../../',import.meta.url);
const readLibrary=file=>fs.readFileSync(typeof library==='string'?path.join(library,file):new URL(file,library));
const source=readLibrary('widgets/HMBImageAssetLibraryWidget.js').toString('utf8');
const bridge=readLibrary('widgets/HMBImageAssetThumbnailPatchBridgeWidget.js').toString('utf8');
const fontScript=readLibrary('resources/editor/hmb-header-0130.js').toString('utf8').split('// CSS pixels,')[0]
 .replace('__HMB_UI_FONT_WOFF2__',readLibrary('resources/fonts/HMBHangulUI/HMBHangulUI.woff2').toString('base64'));
const server=http.createServer((req,res)=>{res.setHeader('Content-Type',req.url.endsWith('.js')?'text/javascript; charset=utf-8':'text/html; charset=utf-8');res.end(req.url==='/widget.js'?source:req.url==='/bridge.js'?bridge:html);});
await listenBrowserSafeLoopback(server);let browser,checks=0,authorityReplyCount=0;
const fixtureOrigin=`http://127.0.0.1:${server.address().port}`,externalRequests=[];
try{
 browser=await playwright.chromium.launch({executablePath:browserPath,headless:true});
 const page=await browser.newPage({viewport:{width:1250,height:1000}}),errors=[];page.setDefaultTimeout(5000);page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>{const url=new URL(route.request().url());
  if(url.origin===fixtureOrigin)return route.continue();
  externalRequests.push(url.origin);return route.abort();});
 await page.goto(fixtureOrigin);await page.waitForFunction(()=>window.ready);
 await page.addScriptTag({content:fontScript});
 assert.ok(await page.evaluate(async()=> (await document.fonts.load('400 16px "HMB Hangul UI"','대표 e201s070c001__')).length>0));
 const assertConciseDialog=async label=>{
  const text=await page.locator('[data-shot-hierarchy-dialog]').innerText();
  for(const removed of ['대표와 하위 모두 독립적으로 실행됩니다.','확정 전에는 기존 샷이 바뀌지 않습니다.',
   '수동 이름을 입력하고 연결할 샷 슬롯을 선택하세요.','연결을 해제해도 기존 샷·입력·결과는 보존됩니다.',
   '수동 입력은 연결 상태와 관계없이 사용할 수 있습니다.','CGT 배정·작업 상태는 변경하지 않습니다.',
   '총 실행 슬롯은 기존 샷을 포함해 최대 5개입니다.','같은 s의 c 항목도 개별 ID·실행 슬롯을 유지합니다.',
   '단일 이름은 그대로 유지합니다.','묶음은 e201_s112c001-s113c002__ 형식이며','128자를 넘으면 확정할 수 없습니다.']){
   assert.ok(!text.includes(removed),`${label}: removed static guidance does not reappear: ${removed}`);
  }
  assert.equal(await page.locator('.hier-body > p').evaluateAll(nodes=>nodes.some(node=>node.textContent.trim().startsWith('프로젝트:'))),false,`${label}: duplicate GP project banner is removed`);
  assert.equal(await page.locator('[data-hier-drag-handle] h2').innerText(),'CGT 샷 선택 · 묶음 구성');
  assert.equal(await page.locator('[data-hier-name-preview] h3').innerText(),'예상 네이밍');
  assert.doesNotMatch(await page.locator('.hier-manual').innerText(),/기존 슬롯을 선택하면|샷 이름|연결할 슬롯/);
  assert.equal(await page.locator('[data-hier-manual-name]').getAttribute('aria-label'),'샷 이름');
  assert.equal(await page.locator('[data-hier-slot]').getAttribute('aria-label'),'연결할 슬롯');
  assert.match(await page.locator('[data-shot-hierarchy-dialog] footer > span').innerText(),/\d개 대표 · \d개 하위/);
  assert.equal(await page.locator('[data-hier-confirm]').count(),1);assert.equal(await page.locator('[data-hier-cancel]').count(),2);
  assert.equal(await page.locator('[data-hier-cgt-query],.hier-query').count(),0,`${label}: removed search UI cannot hide task rows`);
  const cardDetails=await page.locator('[data-hier-member]').evaluateAll(nodes=>nodes.map(node=>Array.from(node.children).filter(child=>child.tagName==='SMALL').map(child=>child.textContent)));
  assert.ok(cardDetails.every(details=>!details.length),`${label}: no duplicate metadata rows`);
  assert.doesNotMatch(await page.locator('[data-hier-selected-scroll]').innerText(),/정식 이름|분리컷/);
  checks+=20;
 };
 const noProject=await page.evaluate(()=>window.w.hmbNormalizeImageAssetState({}));
 await page.evaluate(value=>window.openGraph(value),noProject);
 const noProjectSlot=noProject.shot_routing.shots[0].shot_uuid;
 await page.locator('[data-shot-add]').click();
 await page.locator('[data-shot-hierarchy-dialog]').waitFor();
 await assertConciseDialog('Empty manual draft');
 const emptySpacing=await page.locator('[data-shot-hierarchy-dialog]').evaluate(dialog=>{
  const list=dialog.querySelector('[data-hier-selected-scroll]'),preview=dialog.querySelector('[data-hier-name-preview]'),manual=dialog.querySelector('.hier-manual'),status=dialog.querySelector('[data-hier-cgt-status]');
  return {listTop:list.getBoundingClientRect().top-preview.getBoundingClientRect().bottom,
   manualBottom:manual.closest('.hier-body').getBoundingClientRect().bottom-manual.getBoundingClientRect().bottom,
   statusPaddingTop:parseFloat(getComputedStyle(status).paddingTop),statusPaddingBottom:parseFloat(getComputedStyle(status).paddingBottom),
   manualTitleMargin:getComputedStyle(manual.querySelector('h3')).marginBottom};
 });
 assert.ok(emptySpacing.listTop>=0&&emptySpacing.listTop<=10,'Empty selection keeps its position under the preview');
 assert.ok(emptySpacing.manualBottom>=0&&emptySpacing.manualBottom<=24,'Manual controls remain at the foot of the panel, even when empty');
 assert.ok(emptySpacing.statusPaddingTop<=6&&emptySpacing.statusPaddingBottom<=6,'CGT status keeps its message with compact vertical padding');
 assert.equal(emptySpacing.manualTitleMargin,'0px');checks+=4;
 if(report)await page.screenshot({path:path.join(report,'cgt-compact-empty-dialog-synthetic.png')});
 assert.equal(await page.locator('[data-hier-message]').innerText(),'');
 assert.equal(await page.evaluate(()=>window.requests.filter(req=>req.operation==='cgt_catalog').length),1,'CGT project discovery does not require a GP project');
 assert.equal(await page.locator('[data-hier-cgt-refresh]').isDisabled(),true,'A pending catalog request cannot be duplicated');
 await page.evaluate(()=>window.finish());
 assert.match(await page.locator('[data-hier-cgt-status]').innerText(),/프로젝트.*선택|선택.*프로젝트/);
 assert.equal(await page.locator('[data-hier-cgt-project]').isEnabled(),true);
 const actualProjectLabels=await page.locator('[data-hier-cgt-project] option').allTextContents();
 assert.ok(actualProjectLabels.includes('superwings12')&&actualProjectLabels.includes('Katuri8'),'Exact CGT project codes populate the selector');
 assert.ok(!actualProjectLabels.some(label=>label.includes('Synthetic ')),'Descriptive fixture aliases do not replace CGT project codes');
 await page.locator('[data-hier-cgt-project]').selectOption(snapshot.projects[1].id);
 await page.waitForFunction(id=>window.pending?.cgt_project_id===id,snapshot.projects[1].id);
 assert.equal(await page.locator('[data-hier-cgt-refresh]').isDisabled(),true);
 await page.evaluate(()=>window.finish());
 await page.locator('[data-hier-cgt-episode]').selectOption('e201');
 assert.equal(await page.locator('[data-hier-cgt-add]').count(),1);
 assert.ok(await page.locator('[data-hier-cgt-add]').isEnabled(),'An unverified project can still be drafted');
 assert.doesNotMatch(await page.locator('[data-shot-hierarchy-dialog]').innerText(),/조회만 할 수 있습니다|작업 조회만 가능|본인 배정 작업만 표시/);
 await page.locator('[data-hier-cgt-add]').click();
 assert.equal(await page.locator('[data-hier-member]').count(),1,await page.locator('[data-hier-message]').innerText());
 await page.locator('[data-hier-confirm]').click();
 assert.match(await page.locator('[data-hier-message]').innerText(),/프로젝트/);
 assert.equal(await page.evaluate(()=>window.pending),null);
 assert.equal(await page.evaluate(()=>window.requests.filter(r=>r.operation==='cgt_confirm').length),0,'An unverified project cannot commit');
 await page.locator('[data-hier-member] [data-hier-remove]').click();checks+=5;
 await page.locator('[data-hier-manual-name]').fill('Manual only');
 await page.locator('[data-hier-slot]').selectOption(noProjectSlot);
 await page.locator('[data-hier-add]').click();
 assert.equal(await page.locator('[data-hier-member]').count(),1);
 assert.equal(await page.locator('[data-hier-name]').inputValue(),'Manual only');
 assert.equal(await page.locator('[data-hier-confirm]').isEnabled(),true);
 const pickerRead=(revision,busy)=>page.evaluate(({revision,busy})=>{
   const {widget_runtime_lease,shot_routing:{channel_uuid}}=window.host;
   window.controller.update({...window.props(),value:JSON.stringify({schema:'hmb-image-shot-status',widget_runtime_lease,
     channel_uuid,shot_edit_locks:[],verified_shots:[],picker_read_busy:busy,picker_read_revision:revision})});
 },{revision,busy});
 const readNotice=page.locator('.hmb-image-assets > .top [data-picker-read-status]');
 assert.equal(await readNotice.count(),1);
 assert.ok(await readNotice.isHidden());
 await pickerRead(1,true);
 await pickerRead(0,false);
 assert.ok(await readNotice.isVisible(),'A stale release cannot hide the active Picker read');
 assert.match(await readNotice.innerText(),/피커.*읽는 중/);
 assert.match(await readNotice.getAttribute('title'),/샷을 변경/);
 for(const target of ['[data-shot-add]','[data-shot-tab]','[data-hier-name]','[data-hier-confirm]']){
   assert.ok(await page.locator(target).first().isDisabled(),target+' locked during read');
 }
 assert.ok(await page.locator('[data-hier-cancel]').first().isEnabled());
 assert.match(await page.locator('[data-hier-message]').innerText(),/읽기/);
 await page.locator('[data-hier-confirm]').dispatchEvent('click');
 assert.equal(await page.evaluate(()=>window.localWrites.length),0);
 await pickerRead(2,false);
 await pickerRead(1,true);
 assert.ok(await readNotice.isHidden(),'The notice clears on completion, even if old busy packets arrive later');
 assert.ok(await page.locator('[data-hier-confirm]').isEnabled());
 assert.equal(await page.locator('[data-hier-name]').inputValue(),'Manual only');
 checks+=9;
 if(report)await page.screenshot({path:path.join(report,'cgt-no-project-manual-synthetic.png')});
 // Editing an existing row commits on the first Confirm click. Blur/change
 // must not replace the button before that click reaches its handler.
 await page.locator('[data-hier-name]').fill('Manual confirm once');
 await page.evaluate(()=>{window.syncEcho=true;});
 await page.locator('[data-hier-confirm]').click();
 await page.waitForFunction(()=>window.localWrites.length===1);
 assert.equal(await page.locator('[data-shot-hierarchy-dialog]').count(),0);
 assert.equal(await page.locator('[data-shot-name]').first().innerText(),'Manual confirm once');
 assert.deepEqual(await page.evaluate(()=>{const latest=document.getElementById('widget').__hmbImageAssetLatestState;return {scan:latest.scan_revision,manifest:latest.manifest_signature,hostScan:window.host.scan_revision};}),
  {scan:17,manifest:'canonical-sync-scan',hostScan:17},'Synchronous canonical host scan is never overwritten by optimistic UI state');
 await page.evaluate(()=>{window.syncEcho=false;});
 checks+=2;
 // Both READ protection and editing now use the sole manager button.
 assert.equal(await page.locator('[data-shot-rename],[data-shot-delete]').count(),0);
 assert.equal(await page.locator('[data-shot-add]').innerText(),'± Shot');
 await pickerRead(3,true);
 assert.ok(await readNotice.isVisible());
 assert.ok(await page.locator('[data-project-select]').first().isEnabled(),'Picker READ should not disable the project controls');
 assert.equal(await page.evaluate(()=>window.localWrites.length),1);
 assert.ok(await page.locator('[data-shot-add]').isDisabled());
 await page.evaluate(()=>window.controller.update(window.props()));
 assert.ok(await page.locator('[data-shot-add]').isDisabled(),'A stale full page cannot release a newer READ lock');
 assert.ok(await readNotice.isVisible());
 await pickerRead(4,false);
 assert.ok(await page.locator('[data-shot-add]').isEnabled());
 assert.ok(await readNotice.isHidden());
 checks+=14;
 await page.locator('[data-shot-add]').click();await page.evaluate(()=>window.finish());
 assert.ok(await page.locator('[data-hier-remove]').isDisabled());
 await page.locator('[data-hier-name]').fill('Manual renamed');
 await page.locator('[data-hier-confirm]').click();
 await page.locator('[data-redistribute-yes]').click();
 assert.equal(await page.evaluate(()=>window.pending.hierarchy_request.version),2);
 await page.evaluate(()=>{window.finish();window.commits=[];});
 await page.waitForFunction(()=>window.host.shot_routing.shots[0].name==='Manual renamed');
 assert.equal(await page.locator('[data-shot-name]').first().innerText(),'Manual renamed');
 const manualSaved=await page.evaluate(()=>JSON.stringify(window.host));
 await page.evaluate(value=>window.openGraph(JSON.parse(value)),manualSaved);
 assert.equal(await page.locator('[data-shot-name]').first().innerText(),'Manual renamed');
 assert.equal(await page.locator('[data-shot-rename],[data-shot-delete]').count(),0);
 checks+=20;
 // The actual product dialog is a viewport portal. A panned/scaled node and
 // browser CSS zoom cannot anchor it to the node's top-left corner.
 const assertDialogCentered=async label=>{
  const box=await page.locator('[data-shot-hierarchy-dialog]').boundingBox();
  const view=await page.evaluate(()=>({width:innerWidth,height:innerHeight,
   directRect:document.querySelector('[data-shot-hierarchy-dialog]').getBoundingClientRect().toJSON(),visualWidth:visualViewport.width,visualHeight:visualViewport.height}));
  const geometry=JSON.stringify({box,view});
  assert.ok(Math.abs(box.x+box.width/2-view.width/2)<=2,`${label}: horizontal viewport center ${geometry}`);
  assert.ok(Math.abs(box.y+box.height/2-view.height/2)<=2,`${label}: vertical viewport center ${geometry}`);
  assert.ok(box.x>=-1&&box.y>=-1&&box.x+box.width<=view.width+1&&box.y+box.height<=view.height+1,`${label}: full dialog remains in viewport`);
  const footer=await page.locator('[data-hier-confirm]').boundingBox();
  assert.ok(footer.y>=0&&footer.y+footer.height<=view.height+1,`${label}: confirmation remains visible without scrolling the entire page`);
  return box;
 };
 // A CSS family can be correct while individual glyphs use a fallback. Chromium
 // paints an input's value inside its user-agent shadow tree.
 const assertRenderedShotFonts=async()=>{
  await page.evaluate(async()=>{await document.fonts.ready;});
  const session=await page.context().newCDPSession(page);
  try{
   await session.send('DOM.enable');
   await session.send('CSS.enable');
   const {root}=await session.send('DOM.getDocument',{depth:-1,pierce:true});
   const selector='[data-hier-name-preview] h3,[data-hier-confirm],[data-hier-name],[data-hier-name-values]';
   const {nodeIds}=await session.send('DOM.querySelectorAll',{nodeId:root.nodeId,selector});
   assert.equal(nodeIds.length,8);
   const rendered=[];
   const inspect=async node=>{
    if(node.nodeType!==1&&node.nodeType!==11)return;
    if(node.nodeType===1){
     const {fonts}=await session.send('CSS.getPlatformFontsForNode',{nodeId:node.nodeId});
     if(fonts.length){rendered.push(fonts);return;}
    }
    for(const child of [...(node.shadowRoots||[]),...(node.children||[])])await inspect(child);
   };
   for(const nodeId of nodeIds){
    const {node}=await session.send('DOM.describeNode',{nodeId,depth:-1,pierce:true});
    const count=rendered.length;
    await inspect(node);
    assert.ok(rendered.length>count,'Expected rendered text in '+node.nodeName);
   }
   for(const font of rendered.flat()){
    assert.ok(font.isCustomFont&&font.familyName==='HMB Hangul UI'&&font.glyphCount>0,
     'CGT 글꼴 확인 실패 '+JSON.stringify(font));
   }
   if(report)fs.writeFileSync(path.join(report,'hmb-rendered-fonts.json'),JSON.stringify(rendered,null,2));
  }finally{await session.detach();}
 };
 const assertCompactSelectedRows=async label=>{
  await assertConciseDialog(label);
  const accountHeading=await page.locator('.hier-cgt-heading').evaluate(node=>{
   const title=node.querySelector('span').getBoundingClientRect(),account=node.querySelector('[data-hier-cgt-account]'),box=account.getBoundingClientRect(),heading=node.getBoundingClientRect();
   return {title:{right:title.right,center:title.y+title.height/2},account:{left:box.left,right:box.right,center:box.y+box.height/2,width:box.width},heading:{right:heading.right},hidden:account.hidden,titleText:account.title};
  });
  assert.equal(accountHeading.hidden,false,`${label}: account summary is visible in the heading`);
  assert.match(accountHeading.titleText,/fixture-login.*Synthetic Artist.*AI_Shot/);
  assert.ok(Math.abs(accountHeading.title.center-accountHeading.account.center)<2&&accountHeading.title.right<=accountHeading.account.left&&Math.abs(accountHeading.account.right-accountHeading.heading.right)<2&&accountHeading.account.width>10,`${label}: account summary aligns right on the heading line without overlap`);
  assert.equal(await page.locator('[data-hier-parent]').count(),5,`${label}: each selected task retains its own grouping controls`);
  assert.ok(await page.locator('[data-hier-name]').evaluateAll(inputs=>inputs.every(input=>{
   const css=getComputedStyle(input);
   return css.fontFamily.startsWith('"HMB Hangul UI"')&&css.fontSize==='16px'&&input.scrollWidth<=input.clientWidth+1;
  })),label+': five complete shot codes use the enlarged HMB font');
  if(report) {
   await page.screenshot({path:path.join(report,'hmb-shot-panel.png')});
   const sizes=await page.locator('[data-hier-name]').evaluateAll(inputs=>inputs.map(input=>{
    const css=getComputedStyle(input),row=input.closest('article'),button=row.querySelector('[data-hier-remove]');
    return {font:css.fontFamily,size:css.fontSize,height:input.offsetHeight,width:input.clientWidth,content:input.scrollWidth,
      buttonHeight:button.offsetHeight,rowHeight:row.offsetHeight};
   }));
   const scope=label.startsWith('Narrow')?'narrow':label.startsWith('Saved')?'reopened':'fresh';
   fs.writeFileSync(path.join(report,'hmb-shot-font-'+scope+'.json'),JSON.stringify(sizes,null,2));
  }
  assert.equal(await page.locator('details[data-hier-children]:not([open])').count(),0,'Children are visible by default');
  const fit=await page.locator('[data-hier-selected-scroll]').evaluate(list=>{
   const body=list.closest('.hier-body');
   body.scrollTop=0;
   const box=body.getBoundingClientRect();
   const visible=[...list.querySelectorAll('[data-hier-member]')].filter(row=>{
    const r=row.getBoundingClientRect();
    return r.height>0&&r.top>=box.top-1&&r.bottom<=box.bottom+1;
   }).length;
   return {visible,overflow:list.scrollHeight>list.clientHeight+1||list.scrollWidth>list.clientWidth+1};
  });
  assert.deepEqual(fit,{visible:5,overflow:false},label);
  const roleHeaders=await page.locator('[data-hier-member]').evaluateAll(nodes=>nodes.map(node=>{
   const title=node.querySelector('b').getBoundingClientRect(),select=node.querySelector('[data-hier-parent]').getBoundingClientRect(),row=node.getBoundingClientRect();
   return {title:{left:title.left,right:title.right,center:title.y+title.height/2},select:{left:select.left,right:select.right,center:select.y+select.height/2,width:select.width},row:{left:row.left,right:row.right}};
  }));
  assert.ok(roleHeaders.every(row=>Math.abs(row.title.center-row.select.center)<3&&row.title.right<=row.select.left+1&&row.select.right<=row.row.right+1&&row.select.width>=30),`${label}: role selector shares the compact card-title line without overlap`);
  const catalogControls=await page.locator('.hier-project-tools').evaluate(node=>{
   const items=['[data-hier-cgt-project]','[data-hier-cgt-episode]','[data-hier-cgt-refresh]'].map(selector=>node.querySelector(selector).getBoundingClientRect());
   const box=node.getBoundingClientRect();return {items:items.map(item=>({left:item.left,right:item.right,top:item.top,width:item.width})),box:{left:box.left,right:box.right}};
  });
  assert.ok(catalogControls.items.every((item,index)=>Math.abs(item.top-catalogControls.items[0].top)<2&&item.width>=30&&item.left>=catalogControls.box.left-1&&item.right<=catalogControls.box.right+1&&(index===0||catalogControls.items[index-1].right<=item.left)),`${label}: project, episode and refresh remain aligned and non-overlapping`);
  assert.equal(await page.locator('[data-hier-member] .hier-output').count(),0,`${label}: duplicate per-row execution names remain removed`);
  const rows=await page.locator('[data-hier-name-tools]').evaluateAll(nodes=>nodes.map(node=>{
   const input=node.querySelector('[data-hier-name]').getBoundingClientRect(),button=node.querySelector('[data-hier-remove]').getBoundingClientRect();
   return {input:{left:input.left,right:input.right,top:input.top,bottom:input.bottom,width:input.width},button:{left:button.left,right:button.right,top:button.top,bottom:button.bottom}};
  }));
  assert.equal(rows.length,5,`${label}: all five rows retain their name and detach controls`);
  assert.ok(rows.every(row=>Math.abs(row.input.bottom-row.button.bottom)<2&&row.input.right<=row.button.left&&row.input.width>=30),`${label}: name input and detach button share one non-overlapping line`);
  const preview=await page.locator('[data-hier-name-preview]').evaluate(node=>{
   const title=node.querySelector('h3').getBoundingClientRect(),values=node.querySelector('[data-hier-name-values]'),box=values.getBoundingClientRect();
   return {titleY:title.y+title.height/2,valuesY:box.y+box.height/2,overflow:getComputedStyle(values).overflowX,
    nowrap:getComputedStyle(values).flexWrap,clientHeight:values.clientHeight,scrollHeight:values.scrollHeight,
    items:[...values.querySelectorAll('.hier-output')].map(item=>({text:item.textContent,title:item.title,y:item.getBoundingClientRect().y+item.getBoundingClientRect().height/2}))};
  });
  assert.deepEqual(preview.items.map(item=>item.text),expectedPreview,`${label}: only representatives appear in the preview`);
  assert.ok(Math.abs(preview.titleY-preview.valuesY)<4&&preview.nowrap==='wrap'&&preview.scrollHeight<=preview.clientHeight+1,`${label}: expected names fit the available width`);
  assert.ok(preview.items.every(item=>item.title===item.text&&item.title.length>0),`${label}: complete execution names remain available by tooltip`);
  assert.ok(await page.locator('[data-hier-name-values]').evaluate(node=>node.scrollWidth<=node.clientWidth+1),'All representative names visible without scrolling');
  checks+=14;
 };
 const zoomBy=async dy=>{
  const start=await page.locator('[data-hier-drag-handle] h2').boundingBox(),x=start.x+15,y=start.y+8;
  await page.mouse.move(x,y);await page.mouse.down({button:'middle'});
  await page.mouse.move(x,y+dy,{steps:6});await page.mouse.up({button:'middle'});
  return page.locator('[data-shot-hierarchy-dialog]').boundingBox();
 };
 const assertZoomFloor=async initialBox=>{
  const minimum=await zoomBy(90);
  for(const key of ['x','y','width','height']){
   assert.ok(Math.abs(minimum[key]-initialBox[key])<.05,'No size or position change below the opening scale: '+key);
  }
  const expanded=await zoomBy(-45);
  assert.ok(expanded.width>initialBox.width+5&&Math.abs(expanded.height/expanded.width-.682)<.001);
  const restored=await zoomBy(150);
  assert.ok(Math.abs(restored.width-initialBox.width)<.05&&Math.abs(restored.height-initialBox.height)<.05);
  checks+=6;
 };
 for(const size of emptyDialogGeometryBaseline){
  await page.setViewportSize({width:size.width,height:size.height});
  await page.evaluate(value=>{document.body.style.zoom=String(value.zoom);const widget=document.getElementById('widget');
   widget.style.transform='translate(280px,130px) scale('+value.scale+')';widget.style.transformOrigin='top left';
   window.openGraph(window.w.hmbNormalizeImageAssetState({}));document.querySelector('[data-shot-add]').click();},size);
  const box=await assertDialogCentered(`viewport ${size.width}x${size.height}, zoom ${size.zoom}, node scale ${size.scale}`);
  assert.ok(Object.keys(size.rect).every(key=>Math.abs(box[key]-size.rect[key])<1),`Static text removal preserves the recorded outer geometry ${JSON.stringify({expected:size.rect,actual:box})}`);
  assert.equal(await page.locator('[data-shot-hierarchy-dialog]').evaluate(node=>node.parentNode===document.body),true,'Dialog belongs to the viewport, not the scaled widget');
  const sourceBox=await page.locator('[data-hier-source-pane]').boundingBox(),selectedBox=await page.locator('[data-hier-selected-pane]').boundingBox();
  assert.ok(Math.abs(sourceBox.y-selectedBox.y)<2&&sourceBox.x+sourceBox.width<=selectedBox.x+1,'Both columns stay side by side at every scale');
  await page.evaluate(()=>window.finish());
  const handle=await page.locator('[data-hier-drag-handle]').boundingBox();
  await page.evaluate(()=>{window.lastDragPointer=null;document.addEventListener('pointerdown',event=>{
   window.lastDragPointer={x:event.clientX,y:event.clientY,target:event.target.outerHTML?.slice(0,180),handle:Boolean(event.target.closest?.('[data-hier-drag-handle]'))};
  },{once:true,capture:true});});
  await page.mouse.move(handle.x+60,handle.y+20);await page.mouse.down();
  await page.mouse.move(handle.x+105,handle.y+35,{steps:5});await page.mouse.up();
  const dragged=await page.locator('[data-shot-hierarchy-dialog]').boundingBox();
  const dragPointer=await page.evaluate(()=>window.lastDragPointer);
  assert.ok(Math.abs(dragged.x-box.x)>5||Math.abs(dragged.y-box.y)>5,`Header drag still works after viewport centering and zoom ${JSON.stringify({size,box,handle,dragged,dragPointer})}`);
  await page.evaluate(()=>{window.host.scan_revision++;window.controller.update(window.props());});
  const retained=await page.locator('[data-shot-hierarchy-dialog]').boundingBox();
  assert.ok(Math.abs(retained.x-dragged.x)<1&&Math.abs(retained.y-dragged.y)<1,'A background host remount retains the dragged position');
  if(size.width===1250&&size.zoom===1){
   await page.setViewportSize({width:640,height:720});
   await page.waitForFunction(()=>{const r=document.querySelector('[data-shot-hierarchy-dialog]').getBoundingClientRect();
    return r.left>=-1&&r.top>=-1&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1;});
   const resizedFooter=await page.locator('[data-hier-confirm]').boundingBox();
   assert.ok(resizedFooter.y>=0&&resizedFooter.y+resizedFooter.height<=721,'Viewport resize clamps a previously dragged dialog and keeps confirmation reachable');
   await page.setViewportSize({width:size.width,height:size.height});checks+=2;
  }
  await page.keyboard.press('Escape');await page.evaluate(()=>document.querySelector('[data-shot-add]').click());
  const reopened=await assertDialogCentered('Fresh reopen resets to viewport center');
  assert.ok(Object.keys(size.rect).every(key=>Math.abs(reopened[key]-size.rect[key])<1),'Reopening preserves the same recorded empty-dialog geometry');
  if(size.width===1250&&size.zoom===1){
   const header=page.locator('[data-hier-drag-handle] h2');
   await header.click({button:'middle',position:{x:15,y:8}});
   const centered=await page.locator('[data-shot-hierarchy-dialog]').boundingBox();
   assert.ok(centered.x>reopened.x+5&&centered.y>reopened.y+5,'Short middle click moves the selected point toward the viewport center');
   assert.equal(centered.width,reopened.width);
   await assertZoomFloor(centered);
   const confirm=await page.locator('[data-hier-confirm]').boundingBox();
   assert.ok(confirm.y>=0&&confirm.y+confirm.height<=size.height,'Zoom keeps confirm on screen');
   checks+=3;
  }else await assertZoomFloor(reopened);
  await page.keyboard.press('Escape');checks+=13;
 }
 await page.evaluate(()=>{document.body.style.zoom='';const widget=document.getElementById('widget');widget.style.transform='';widget.style.transformOrigin='';});
 await page.setViewportSize({width:1250,height:1000});
 await page.evaluate(value=>window.openGraph(value),initial);
 const openShots=()=>page.locator('[data-shot-add]').first().click();
 await openShots();await page.waitForFunction(()=>window.pending?.operation==='cgt_catalog');
 await page.locator('[data-hier-manual-name]').fill('Preserved typing');
 const dialog=page.locator('[data-shot-hierarchy-dialog]');
 const beforeDrag=await dialog.boundingBox(),handle=await page.locator('[data-hier-drag-handle]').boundingBox();
 const dx=beforeDrag.x>90?-70:70,dy=beforeDrag.y>70?-45:45;
 await page.mouse.move(handle.x+Math.min(70,handle.width/3),handle.y+Math.min(20,handle.height/2));
 await page.mouse.down();await page.mouse.move(handle.x+Math.min(70,handle.width/3)+dx,handle.y+Math.min(20,handle.height/2)+dy,{steps:8});await page.mouse.up();
 const afterDrag=await dialog.boundingBox();
 assert.ok(Math.abs(afterDrag.x-beforeDrag.x)>20||Math.abs(afterDrag.y-beforeDrag.y)>20,'Dialog header drag moves the window');
 assert.ok(afterDrag.x>=-1&&afterDrag.y>=-1&&afterDrag.x+afterDrag.width<=1251&&afterDrag.y+afterDrag.height<=1001,'Dragged dialog remains on screen');
 await page.locator('[data-hier-manual-name]').click();
 const afterInputClick=await dialog.boundingBox();
 assert.ok(Math.abs(afterInputClick.x-afterDrag.x)<1&&Math.abs(afterInputClick.y-afterDrag.y)<1,'Input click never drags the dialog');
 await page.evaluate(()=>window.finish());
 checks+=3;
 assert.equal(await page.locator('[data-hier-manual-name]').inputValue(),'Preserved typing');
 assert.match(await page.locator('[data-hier-cgt-account]').innerText(),/fixture-login/);
 assert.equal(await page.locator('[data-hier-cgt-project]').inputValue(),projectId);
 assert.equal(await page.locator('[data-hier-cgt-project] option:checked').innerText(),'superwings12','The selector shows the authoritative CGT project code');
 const projectBox=await page.locator('[data-hier-cgt-project]').boundingBox(),episodeBox=await page.locator('[data-hier-cgt-episode]').boundingBox(),refreshBox=await page.locator('[data-hier-cgt-refresh]').boundingBox();
 assert.ok(Math.abs(projectBox.y-refreshBox.y)<2&&Math.abs(projectBox.y-episodeBox.y)<2,'Project, episode and refresh controls align on one row');
 assert.ok(projectBox.x+projectBox.width<=episodeBox.x&&episodeBox.x+episodeBox.width<=refreshBox.x,'Episode selection fits beside the narrower project selector without overlap');
 assert.equal(await page.locator('[data-hier-cgt-add]').count(),0,'No tasks appear before selecting an episode');checks+=4;
 const episodeOptions=await page.locator('[data-hier-cgt-episode] option').evaluateAll(nodes=>nodes.map(node=>({value:node.value,text:node.textContent})));
 for(const value of ['', 'e201', 'CGT Special Episode', 'e202', '__unassigned__'])assert.ok(episodeOptions.some(option=>option.value===value),`Episode option is retained: ${value}`);
 assert.ok(episodeOptions.some(option=>option.value==='__unassigned__'&&option.text.includes('에피소드 미지정')));
 const beforeEpisodeRequests=await page.evaluate(()=>window.requests.length);
 for(const [value,taskIndex] of [['CGT Special Episode',6],['e202',7],['__unassigned__',8]]){
  await page.locator('[data-hier-cgt-episode]').selectOption(value);
  assert.equal(await page.locator('[data-hier-cgt-add]').count(),1);
  assert.equal(await page.locator(`[data-hier-cgt-add="${tasks[taskIndex].task_id}"]`).count(),1,'CGT episode is authoritative; missing values fall back to parsed names or unassigned');
 }
 await page.locator('[data-hier-cgt-episode]').selectOption('e201');
 assert.equal(await page.locator('[data-hier-cgt-add]').count(),6,'Named CGT episode excludes a differently named CGT episode even when the shot code starts with e201');
 assert.equal(await page.evaluate(()=>window.requests.length),beforeEpisodeRequests,'Changing episode only filters the current authenticated catalog');
 assert.equal(await page.locator('[data-hier-manual-name]').inputValue(),'Preserved typing');checks+=15;
 await page.locator('[data-hier-cgt-project]').selectOption(snapshot.projects[1].id);
 assert.equal(await page.locator('[data-hier-cgt-refresh]').isDisabled(),true);
 await page.evaluate(()=>window.finish());
 assert.equal(await page.locator('[data-hier-cgt-episode]').inputValue(),'','Changing CGT project resets only the episode filter');
 await page.locator('[data-hier-cgt-episode]').selectOption('e201');
 assert.equal(await page.locator('[data-hier-cgt-add]').count(),1);
 assert.ok(await page.locator('[data-hier-cgt-add]').isEnabled());
 await page.locator('[data-hier-cgt-add]').click();
 assert.equal(await page.locator('[data-hier-member]').count(),1);
 await page.locator('[data-hier-confirm]').click();
 assert.match(await page.locator('[data-hier-message]').innerText(),/프로젝트/);
 assert.equal(await page.evaluate(()=>window.pending),null);
 await page.locator('[data-hier-member] [data-hier-remove]').click();
 assert.equal(await page.locator('[data-hier-member]').count(),0);
 await page.locator('[data-hier-manual-name]').fill('Preserved typing');
 await page.locator('[data-hier-cgt-project]').selectOption(projectId);await page.evaluate(()=>window.finish());
 assert.equal(await page.locator('[data-hier-cgt-add]').count(),0,'No tasks appear before selecting an episode');
 assert.equal(await page.locator('[data-hier-manual-name]').inputValue(),'Preserved typing','Project browse and refresh retain the separate manual draft');checks+=6;
 await page.locator('[data-hier-cgt-episode]').selectOption('e201');
 const beforeSlotRequests=await page.evaluate(()=>window.requests.length);
 await page.locator('[data-hier-slot]').selectOption('image_bash');
 assert.equal(await page.locator('[data-image-bash-add]').count(),0,'Image Bash uses the shared slot selector and add action');
 assert.equal(await page.locator('[data-hier-manual-name-field]').isVisible(),false);
 assert.equal(await page.locator('[data-hier-manual-name]').isDisabled(),true);
 assert.equal(await page.locator('[data-hier-add]').isVisible(),false,'Bash uses the shared selection confirmation');
 assert.equal(await page.locator('[data-hier-cgt-add]').evaluateAll(buttons=>buttons.every(button=>button.disabled)),true,'CGT tasks cannot bind to the Image Bash workspace sentinel');
 assert.equal(await page.evaluate(()=>window.requests.length),beforeSlotRequests,'Changing the add target is local and does not refetch CGT');
 if(report)await page.screenshot({path:path.join(report,'cgt-image-bash-slot-synthetic.png')});
 await page.locator('[data-hier-cgt-add]').first().dispatchEvent('click');
 assert.equal(await page.locator('[data-hier-member]').count(),0,'The command handler also rejects a forged CGT click while Image Bash is selected');
 assert.match(await page.locator('[data-hier-message]').innerText(),/HMBImageBash/);checks+=2;
 await page.locator('[data-hier-slot]').selectOption('new');
 assert.equal(await page.locator('[data-hier-manual-name]').isVisible(),true);
 assert.equal(await page.locator('[data-hier-manual-name]').inputValue(),'Preserved typing');
 assert.equal(await page.locator('[data-hier-cgt-add]').evaluateAll(buttons=>buttons.every(button=>!button.disabled)),true,'Returning to a shot target restores actual task-selection eligibility');checks+=9;
 await page.locator('[data-hier-cgt-episode]').selectOption('e201');
 const taskButton=i=>page.locator(`[data-hier-cgt-add="${tasks[i].task_id}"]`);
 const parentSelector=id=>page.locator(`[data-hier-parent="${id}"]`);
 const childrenOf=id=>page.locator(`details[data-hier-children="${id}"]`);
 for(let i=0;i<5;i++){
  if(i===1 || i===2){
   const refreshOrigin=async origin=>{
    await page.evaluate(value=>{window.catalog.origin=value;},origin);
    await page.locator('[data-hier-cgt-refresh]').click();
    await page.evaluate(()=>window.finish());
    await page.locator('[data-hier-cgt-episode]').selectOption('e201');
   };
   if(i===1){
    await refreshOrigin('https://cgteamwork.funnyflux.kr:8787');
    await page.locator(`[data-hier-cgt-add="${tasks[i].task_id}"]`).click();
    assert.equal(await page.locator('[data-hier-member]').count(),1,'A different HTTPS port is not an alias');checks++;
   }
   await refreshOrigin(i===1?'https://cgteamwork.funnyflux.kr:443':snapshot.origin);
  }
  if(i===0)await page.locator('[data-hier-slot]').selectOption(initial.shot_routing.shots[0].shot_uuid);
  await page.locator(`[data-hier-cgt-add="${tasks[i].task_id}"]`).click();
  assert.equal(await page.locator('[data-hier-member]').count(),i+1);
  assert.equal(await page.locator(`[data-hier-cgt-add="${tasks[i].task_id}"]`).isDisabled(),true);
  if(i===1){
   const first=await page.locator('[data-hier-member]').first().getAttribute('data-hier-member');
   const second=await page.locator('[data-hier-member]').nth(1).getAttribute('data-hier-member');
   await parentSelector(second).selectOption(taskKey(0));
   assert.match(await page.locator('[data-shot-hierarchy-dialog] footer > span').innerText(),/1개 대표 · 1개 하위/);
   assert.deepEqual(await page.locator('[data-hier-name-preview] .hier-output').allTextContents(),['e201_s069c001-s070c001__']);
   assert.equal(await taskButton(1).count(),0,'A child leaves the selectable CGT task list');
   assert.equal(await parentSelector(second).isVisible(),true);
   assert.ok(await parentSelector(first).isDisabled());
   await childrenOf(first).locator('summary').click();
   assert.equal(await parentSelector(second).isVisible(),false);
   await childrenOf(first).locator('summary').click();
   await parentSelector(second).selectOption('');
   assert.ok(await taskButton(1).isDisabled(),'An independent shot reappears as selected');
   assert.ok(await parentSelector(first).isEnabled(),'The last child was released');
   assert.equal(await parentSelector(first).locator(`option[value="${taskKey(1)}"]`).count(),1);checks+=7;
  }
  if(i===2||i===3){
   const child=await page.locator('[data-hier-member]').nth(i).getAttribute('data-hier-member');
   if(i===3)assert.equal(await parentSelector(child).locator(`option[value="${taskKey(2)}"]`).count(),0,'03 cannot be the parent of 04');
   await parentSelector(child).selectOption(taskKey(1));
   assert.equal(await taskButton(i).count(),0);
   assert.equal(await page.locator('[data-hier-member]:visible').count(),i+1);checks+=2;
  }
 }
 const keys=await page.locator('[data-hier-member]').evaluateAll(rows=>rows.map(row=>row.dataset.hierMember));
 assert.equal(await page.locator('[data-hier-name]').first().getAttribute('readonly'),'');
 await page.locator(`[data-hier-cgt-add="${tasks[5].task_id}"]`).click();
 assert.match(await page.locator('[data-hier-message]').innerText(),/5개/);assert.equal(await page.locator('[data-hier-member]').count(),5);
 assert.equal(await page.locator('[data-hier-member]:visible').count(),5,'Both representatives and children are immediately visible');
 assert.equal(await page.locator('[data-hier-selected-scroll] > [data-hier-member]').count(),3,'The top-level list contains only independent representatives');
 assert.ok(await parentSelector(keys[0]).isEnabled());
 assert.ok(await parentSelector(keys[1]).isDisabled(),'02 has children and cannot become a child');
 assert.match(await page.locator('[data-shot-hierarchy-dialog] footer > span').innerText(),/3개 대표 · 2개 하위/);
 assert.deepEqual(await childrenOf(keys[1]).locator('[data-hier-member]').evaluateAll(nodes=>nodes.map(n=>n.dataset.hierMember)),keys.slice(2,4));
 for(const i of [2,3]){
  assert.equal(await page.locator(`[data-hier-parent] option[value="${taskKey(i)}"]`).count(),0);
  assert.equal(await taskButton(i).count(),0);
 }
 assert.deepEqual(await parentSelector(keys[0]).locator('option').evaluateAll(nodes=>nodes.map(n=>n.value)),['',taskKey(1),taskKey(4)]);
 assert.equal(await page.locator('[data-hier-member] .hier-output').count(),0,'Per-row execution-name repetition is removed');checks+=15;
 await assertCompactSelectedRows('Five newly selected CGT shots');
 const previewNames=await page.locator('[data-hier-name-preview]').innerText();
 assert.ok(expectedPreview.every(name=>previewNames.includes(name)),'Only the three representatives appear before confirmation');
 const retainedDraft=await page.locator('[data-hier-manual-name]').inputValue(),beforeFiltered=await page.evaluate(()=>window.requests.length);
 await page.locator('[data-hier-cgt-episode]').selectOption('e202');
 assert.equal(await page.locator('[data-hier-cgt-add]').count(),1);
 assert.equal(await page.locator('[data-hier-member]').count(),5);
 assert.equal(await page.locator('[data-hier-name-preview]').innerText(),previewNames);
 assert.equal(await page.locator('[data-hier-manual-name]').inputValue(),retainedDraft);
 assert.equal(await page.evaluate(()=>window.requests.length),beforeFiltered);checks+=10;
 await page.locator('[data-hier-cgt-project]').selectOption(snapshot.projects[1].id);await page.evaluate(()=>window.finish());
 assert.equal(await page.locator('[data-hier-member]').count(),5,'Browsing a second project never discards selected identities');
 if(report)await page.screenshot({path:path.join(report,'cgt-five-shots-synthetic.png')});
 await page.locator('[data-hier-confirm]').click();
 assert.equal(await page.evaluate(()=>window.pending),null,'A mismatched project cannot confirm the original draft');
 assert.match(await page.locator('[data-hier-message]').innerText(),/프로젝트/);
 await page.locator('[data-hier-cgt-project]').selectOption(projectId);await page.evaluate(()=>window.finish());
 assert.equal(await page.locator('[data-hier-member]').count(),5);checks+=3;
 await page.locator('[data-hier-confirm]').click();
 assert.equal(await page.locator('[data-hier-cancel]').first().isDisabled(),true);
 assert.equal(await page.evaluate(()=>window.host.shot_routing.shots.length),1);
 assert.equal(await page.evaluate(()=>window.pending.operation),'cgt_confirm');
 const beforeForgedConfirm=await page.evaluate(()=>({requests:window.requests.length,writes:window.localWrites.length}));
 await page.evaluate(()=>{const dialog=document.querySelector('[data-shot-hierarchy-dialog]');
  dialog.querySelector('[data-hier-slot]').value='image_bash';
  dialog.querySelector('[data-hier-confirm]').dispatchEvent(new MouseEvent('click',{bubbles:true}));});
 assert.deepEqual(await page.evaluate(()=>({requests:window.requests.length,writes:window.localWrites.length})),beforeForgedConfirm,
  'A forged Bash confirmation cannot bypass a pending CGT commit');
 assert.equal(await page.evaluate(()=>window.pending.cgt_project_id),projectId,'Confirmation uses the selected binding project, never the currently browsed project');
 const sentMembers=await page.evaluate(()=>structuredClone(window.pending.hierarchy_request.binding.members));
 const parentValues=[null,null,taskKey(1),taskKey(1),null];
 assert.deepEqual(sentMembers.map(row=>row.parent_id),parentValues,'03 and 04 are direct children of 02');
 assert.deepEqual(sentMembers.map(row=>row.cgt_identity),tasks.slice(0,5).map(row=>row.identity),'Grouping preserves authenticated CGT IDs');
 assert.deepEqual(sentMembers.map(row=>row.source_name),tasks.slice(0,5).map(row=>row.source_name),'Grouping never edits CGT source names');
 const timedOutRequest=await page.evaluate(()=>{
  const request=window.pending;window.pending=null;
  window.bridgeController.update(window.bridgeProps({...request,phase:'result',outcome:'rejected',state:{status:'TIMEOUT'}}));
  return request.request_id;
 });
 assert.match(await page.locator('[data-hier-message]').innerText(),/샷 선택을 유지/);
 assert.equal(await page.locator('[data-hier-member]').count(),5);
 assert.equal(await page.locator('[data-hier-confirm]').isEnabled(),true);
 assert.equal(await page.evaluate(()=>window.commits.length),0);
 await page.locator('[data-hier-confirm]').click();
 assert.notEqual(await page.evaluate(()=>window.pending.request_id),timedOutRequest);
 await page.evaluate(()=>window.finish());await page.waitForFunction(()=>window.commits.length===1);
 assert.equal(await page.locator('[data-shot-hierarchy-dialog]').count(),0);
 // Persist the real user-driven confirmation, then remount it. A synthetic
 // parent_id injection is deliberately not used to create the tested tree.
 const saved=await page.evaluate(()=>JSON.stringify(window.host));
 const confirmed=JSON.parse(saved);
 assert.deepEqual(confirmed.shot_hierarchy.members,sentMembers);
 assert.equal(confirmed.shot_routing.shots.length,5);
 assert.equal(confirmed.shot_hierarchy.members[0].gp_shot_uuid,initial.shot_routing.shots[0].shot_uuid);
 assert.equal(new Set(confirmed.shot_hierarchy.members.map(row=>row.gp_shot_uuid)).size,5);
 await page.evaluate(value=>window.openGraph(JSON.parse(value)),saved);
 assert.deepEqual(await page.evaluate(()=>window.host.shot_hierarchy.members),sentMembers,'Cold widget remount retains every task, slot and parent identity');checks+=8;
 const confirmsBeforeReview=await page.evaluate(()=>window.requests.filter(request=>request.operation==='cgt_confirm').length);
 await openShots();await page.waitForFunction(()=>window.pending?.operation==='cgt_catalog');
 await page.locator('[data-hier-confirm]').click();
 await page.locator('[data-shot-hierarchy-dialog]').waitFor({state:'detached',timeout:1000});
 assert.equal(await page.evaluate(()=>window.requests.filter(request=>request.operation==='cgt_confirm').length),confirmsBeforeReview,
  'Confirming an unchanged saved group closes immediately even with an outstanding catalog read');
 assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),saved,'Review does not rewrite the saved group or shot UUIDs');
 checks+=3;
 await openShots();await page.evaluate(()=>window.finish());
 assert.equal(await page.locator('[data-hier-cgt-episode]').inputValue(),'e201','Reopening a saved group restores its episode');
 checks++;
 assert.equal(await page.locator('.hier-child').count(),2);
 assert.equal(await page.locator('.hier-child:visible').count(),2,'Saved children start visible');
 assert.equal(await page.locator(`[data-hier-remove="${keys[0]}"]`).isEnabled(),true);
 assert.equal(await page.locator(`[data-hier-remove="${keys[1]}"]`).isDisabled(),true,'A representative with children cannot be detached');
 assert.equal(await page.locator(`[data-hier-remove="${keys[2]}"]`).isEnabled(),true,'A leaf child remains explicitly detachable');
 for(const i of [2,3]){
  assert.equal(await parentSelector(keys[i]).inputValue(),parentValues[i]);
  assert.equal(await taskButton(i).count(),0,'Reopening still excludes children');
  assert.equal(await page.locator(`[data-hier-slot] option[value="${sentMembers[i].gp_shot_uuid}"]`).count(),0,'A child slot cannot be reused from the manual slot menu');
 }
 assert.doesNotMatch(await page.locator('[data-hier-selected-pane]').textContent(),/하위 · 대표/);checks++;
 const groupedNames=await page.locator('[data-hier-name-preview]').innerText();
 assert.ok(expectedPreview.every(name=>groupedNames.includes(name)),'Saved groups display their representative execution names');
 await assertCompactSelectedRows('Saved CGT parent/child hierarchy');
 await assertRenderedShotFonts();
 if(report)await page.screenshot({path:path.join(report,'cgt-group-reopened-synthetic.png')});
 await page.setViewportSize({width:600,height:850});
 await assertCompactSelectedRows('Narrow saved CGT hierarchy');
 if(report)await page.screenshot({path:path.join(report,'cgt-group-reopened-narrow-synthetic.png')});
 await page.setViewportSize({width:1250,height:1000});
 await page.locator('[data-hier-manual-name]').fill('Pending Bash target name');
 await page.locator('[data-hier-slot]').selectOption('image_bash');
 await page.locator(`[data-hier-parent="${keys[0]}"]`).selectOption('cgt:'+tasks[4].task_id.toLowerCase());
 assert.equal(await page.locator('[data-hier-slot]').inputValue(),'image_bash','A parent edit preserves the pending Image Bash target');
 assert.equal(await page.locator('[data-hier-manual-name]').inputValue(),'Pending Bash target name','A hidden pending name survives parent redraw');
 assert.equal(await page.locator('[data-hier-manual-name-field]').isVisible(),false,'Restored Image Bash target retains its matching visibility');
 assert.equal(await page.locator('[data-hier-manual-name]').isDisabled(),true);
 assert.equal(await page.locator('[data-hier-add]').isVisible(),false);checks+=5;
 assert.match(await page.locator('[data-shot-hierarchy-dialog] footer > span').innerText(),/2개 대표 · 3개 하위/,'An independent shot may become a child of another representative');
 assert.equal(await page.evaluate(()=>window.commits.length),1,'Changing the draft parent does not commit or contact CGT');
 await page.keyboard.press('Escape');
 assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),saved,'Viewing and cancelling a grouped save does not rewrite its parent relationships');checks+=5;
 assert.equal(JSON.parse(saved).shot_hierarchy.version,2);
 assert.equal(await page.locator('[data-shot-rename],[data-shot-delete]').count(),0,'No individual editing routes for CGT shots');
 assert.equal(await page.locator('[data-shot-add]').isEnabled(),true,'Full slot list still opens shot management');
 if(report)await page.locator('[data-shot-stack]').screenshot({path:path.join(report,'cgt-locked-names-header-synthetic.png')});
 const controls=await page.locator('[data-shot-panel]').first().locator('[data-shot-tab],[data-shot-rename],[data-shot-delete],[data-shot-add]').evaluateAll(nodes=>nodes.map(node=>{const r=node.getBoundingClientRect();return {left:r.left,top:r.top,right:r.right,bottom:r.bottom};}));
 for(let a=0;a<controls.length;a++)for(let b=a+1;b<controls.length;b++){
  const x=Math.min(controls[a].right,controls[b].right)-Math.max(controls[a].left,controls[b].left);
  const y=Math.min(controls[a].bottom,controls[b].bottom)-Math.max(controls[a].top,controls[b].top);
  assert.ok(x<=0.5||y<=0.5,'Shot selector and manager hit regions never overlap');
 }
 for(const width of [650,900]){
  await page.locator('#widget').evaluate((node,value)=>{node.style.width=value+'px';},width);
  const layout=await page.locator('[data-shot-panel]').first().evaluate(panel=>{
   const header=panel.querySelector('.shot-panel-head').getBoundingClientRect();
   const toggle=panel.querySelector('[data-shot-tab]'),box=toggle.getBoundingClientRect();
   return {header:{left:header.left,right:header.right},controls:[...panel.querySelectorAll('[data-shot-tab],[data-shot-rename],[data-shot-delete],[data-shot-add]')].map(node=>{const r=node.getBoundingClientRect();return {left:r.left,right:r.right};}),
    contents:[...toggle.children].map(node=>{const r=node.getBoundingClientRect();return {left:r.left,right:r.right};}),toggle:{left:box.left,right:box.right}};
  });
  assert.ok(layout.controls.every(r=>r.left>=layout.header.left-1&&r.right<=layout.header.right+1),'Every shot control remains inside its header');
  assert.ok(layout.contents.every(r=>r.left>=layout.toggle.left-1&&r.right<=layout.toggle.right+1),'Shot title/status never spill over the manager');
 }
 await page.locator('#widget').evaluate(node=>{node.style.width='';});
 checks+=12;
 assert.deepEqual(JSON.parse(saved).shot_routing.shots.map(row=>row.name),expectedNames);checks+=6;
 // Cold reopen retains each task/slot identity; CGT is read afresh, never from
 // saved catalog presentation. A new account does not relabel old tasks.
 await page.evaluate(value=>window.openGraph(JSON.parse(value)),saved);
 await openShots();await page.evaluate(()=>{window.catalog.account_id='00000000-0000-4000-8000-000000000001';window.finish();});
 assert.match(await page.locator('[data-hier-cgt-status]').innerText(),/로그인 계정/);
 assert.equal(await page.locator('[data-hier-member]').count(),5);
 await page.keyboard.press('Escape');
 assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),saved);checks+=3;
 await page.evaluate(value=>{window.catalog.account_id=value;window.rejected='SHOT_STRUCTURE_CHANGED';},account);
 await openShots();await page.evaluate(()=>window.finish());
 assert.equal(await childrenOf(keys[1]).evaluate(node=>node.open),true);
 await page.locator(`[data-hier-remove="${keys[2]}"]`).click();
 assert.ok(await taskButton(2).isEnabled(),'Removing a child returns it to the available CGT list');
 assert.equal(await taskButton(3).count(),0,'Removing a sibling leaves the other child assigned');
 await page.locator('[data-hier-confirm]').click();
 const redistribute=page.locator('[data-hier-redistribute]');
 assert.equal(await redistribute.count(),1);
 assert.match(await redistribute.innerText(),/03 삭제/);
 assert.match(await redistribute.innerText(),/04 → 03/);
 assert.match(await redistribute.innerText(),/05 → 04/);
 await redistribute.locator('[data-redistribute-no]').click();
 assert.equal(await page.locator('[data-hier-member]').count(),4);
 assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),saved);
 await page.locator('[data-hier-confirm]').click();
 await redistribute.locator('[data-redistribute-yes]').click();
 assert.match(await redistribute.innerText(),/재분배중\.\.\./);
 await page.keyboard.press('Escape');
 assert.equal(await redistribute.count(),1);
 assert.equal(await page.evaluate(()=>window.pending.hierarchy_request.version),2);
 assert.deepEqual(await page.evaluate(()=>window.pending.hierarchy_request.removed_shot_uuids),[sentMembers[2].gp_shot_uuid]);
 await page.evaluate(()=>window.finish());assert.match(await page.locator('[data-hier-message]').innerText(),/샷 구성이 변경/);
 assert.equal(await redistribute.count(),0);checks+=11;
 assert.ok(await page.locator('[data-hier-cgt-project]').inputValue());
 assert.equal(await page.locator('[data-hier-member]').count(),4);
 assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),saved);
 // The Picker may finish before the rejection for an overlapping edit arrives.
 await page.evaluate(()=>{window.rejected='PICKER_READ_BUSY';});
 await page.locator('[data-hier-confirm]').click();
 await redistribute.locator('[data-redistribute-yes]').click();
 await pickerRead(5,true);
 await pickerRead(6,false);
 await page.evaluate(()=>window.finish());
 assert.match(await page.locator('[data-hier-message]').innerText(),/다시 확인/);
 assert.ok(await readNotice.isHidden());
 assert.ok(await page.locator('[data-hier-confirm]').isEnabled());
 assert.equal(await page.locator('[data-hier-member]').count(),4);
 assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),saved);
 checks+=5;
 assert.equal(await page.evaluate(()=>window.commits.length),1);await page.keyboard.press('Escape');checks+=3;
 // Real dialog and bridge, five independent CGT lines. Re-selecting before
 // confirmation preserves the original task/UUID, unlike a subsequent addition.
 const five=await page.evaluate(value=>{
  const base=JSON.parse(value),binding=structuredClone(base.shot_hierarchy);
  binding.revision++;
  for(const m of binding.members)m.parent_id=null;
  return window.w.hmbApplyShotHierarchyEdit(base,{schema:'hmb-shot-hierarchy-edit',version:1,
   expected_generation:base.shot_routing.generation,expected_binding_revision:base.shot_hierarchy.revision,binding,removed_member_ids:[]});
 },saved);
 await page.evaluate(value=>{window.rejected=false;window.openGraph(value);},five);
 await openShots();await page.evaluate(()=>window.finish());
 await page.locator(`[data-hier-remove="${keys[2]}"]`).click();
 await taskButton(2).click();
 assert.equal(await page.locator(`[data-hier-member="${keys[2]}"] .hier-row-head b`).innerText(),'03 · 대표');
 assert.deepEqual(await page.locator('[data-hier-name-values] .hier-output').allTextContents(),
  five.shot_routing.shots.map(row=>row.name),'Reselecting a line restores the original naming order');
 checks++;
 for(const index of [2,4])await page.locator(`[data-hier-remove="${keys[index]}"]`).click();
 assert.deepEqual(await page.locator('[data-hier-member] .hier-row-head b').allTextContents(),['01 · 대표','02 · 대표','03 · 대표']);
 await page.locator('[data-hier-confirm]').click();
 assert.equal(await page.evaluate(()=>window.pending),null);
 assert.match(await redistribute.innerText(),/05 삭제/);
 await redistribute.locator('[data-redistribute-yes]').click();
 assert.equal(await page.locator('[data-shot-hierarchy-dialog]').count(),1);
 assert.deepEqual(await page.evaluate(()=>window.pending.hierarchy_request.removed_shot_uuids),[2,4].map(i=>sentMembers[i].gp_shot_uuid));
 assert.equal(await page.locator('[data-shot-panel]').count(),5);
 await page.evaluate(()=>window.finish());
 assert.equal(await redistribute.count(),0);
 assert.equal(await page.locator('[data-shot-hierarchy-dialog]').count(),0);
 const packed=await page.evaluate(()=>structuredClone(window.host));
 assert.deepEqual(packed.shot_routing.shots.map(row=>row.shot_uuid),[0,1,3].map(i=>sentMembers[i].gp_shot_uuid));
 assert.deepEqual(packed.shot_hierarchy.members.map(row=>row.cgt_task_id),[0,1,3].map(i=>sentMembers[i].cgt_task_id));
 await page.evaluate(value=>window.openGraph(value),packed);
 assert.equal(await page.locator('[data-shot-panel]').count(),3);
 await openShots();await page.evaluate(()=>window.finish());
 await taskButton(2).click();await taskButton(4).click();
 await page.locator('[data-hier-confirm]').click();
 await page.evaluate(()=>window.finish());
 const added=await page.evaluate(()=>window.host.shot_routing.shots);
 assert.deepEqual(added.slice(0,3).map(row=>row.shot_uuid),packed.shot_routing.shots.map(row=>row.shot_uuid));
 assert.equal(added.length,5);
 for(const row of added.slice(3)){
  assert.ok(!five.shot_routing.shots.some(old=>old.shot_uuid===row.shot_uuid));
  assert.deepEqual(row.selected_source_uids,[]);
 }
 // Pointer drags must retain the assigned task, account, parent and source
 // identity even when entire groups move. Indexes refer to the original rows.
 const uuidOrder=(...indices)=>indices.map(i=>sentMembers[i].gp_shot_uuid);
 const draftOrder=()=>page.locator('[data-hier-selected-scroll] b[data-hier-reorder]')
  .evaluateAll(nodes=>nodes.map(n=>n.dataset.hierReorder));
 const dragNumber=async(index,target,after=null)=>{
  const handle=page.locator(`b[data-hier-reorder="${sentMembers[index].gp_shot_uuid}"]`);
  const box=i=>page.locator(`[data-hier-member="${keys[i]}"]`).boundingBox();
  const start=await handle.boundingBox(),end=await box(target);
  const prior=after===null?null:await box(after);
  const y=prior?(prior.y+prior.height+end.y)/2:end.y+end.height*.2;
  await page.mouse.move(start.x+start.width/2,start.y+start.height/2);
  await page.mouse.down();
  try{await page.mouse.move(end.x+end.width*.12,y,{steps:12});}
  finally{await page.mouse.up();}
 };
 const commitOrder=async desired=>{
  const before=await page.evaluate(()=>JSON.stringify(window.host));
  assert.deepEqual(await draftOrder(),desired);
  await page.locator('[data-hier-confirm]').click();
  assert.equal(await page.evaluate(()=>window.pending),null);
  await redistribute.locator('[data-redistribute-yes]').click();
  const request=await page.evaluate(()=>window.pending);
  assert.equal(request.operation,'cgt_confirm');
  assert.equal(request.hierarchy_request.version,2);
  assert.deepEqual(request.hierarchy_request.ordered_shot_uuids,desired);
  assert.deepEqual(request.hierarchy_request.removed_shot_uuids,[]);
  assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),before);
  await page.evaluate(()=>window.finish());
  const accepted=await page.evaluate(()=>window.host);
  assert.deepEqual(accepted.shot_routing.shots.map(row=>row.shot_uuid),desired);
  assert.deepEqual(accepted.shot_hierarchy.cgt_scope,confirmed.shot_hierarchy.cgt_scope);
  for(const m of accepted.shot_hierarchy.members){
   const original=sentMembers.find(item=>item.gp_shot_uuid===m.gp_shot_uuid);
   assert.deepEqual(m.cgt_identity,original.cgt_identity);
   assert.equal(m.source_name,original.source_name);
  }
  await page.evaluate(value=>window.openGraph(value),accepted);
  await openShots();await page.evaluate(()=>window.finish());
  assert.deepEqual(await draftOrder(),desired);
  await page.keyboard.press('Escape');
  checks+=20;
  return accepted;
 };
 await page.evaluate(value=>window.openGraph(value),five);
 await openShots();
 await page.evaluate(()=>{
  const previous=window.catalog;
  window.catalog={status:'SDK_UNAVAILABLE',tasks:[]};
  window.finish();window.catalog=previous;
 });
 assert.match(await page.locator('[data-hier-cgt-status]').innerText(),/SDK/);
 await dragNumber(3,1,0);
 await commitOrder(uuidOrder(0,3,1,2,4));
 await page.evaluate(value=>window.openGraph(JSON.parse(value)),saved);
 await openShots();await page.evaluate(()=>window.finish());
 // Give the other representative a child and try to move 03 into that group.
 await parentSelector(keys[4]).selectOption(taskKey(0));
 const paired=await draftOrder();
 await dragNumber(2,4);
 assert.deepEqual(await draftOrder(),paired,'Dropping a child into another group must not change draft order');
 assert.equal(await parentSelector(keys[2]).inputValue(),taskKey(1));
 assert.equal(await parentSelector(keys[4]).inputValue(),taskKey(0));
 await page.keyboard.press('Escape');
 assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),saved);
 await openShots();await page.evaluate(()=>window.finish());
 // A folded group still owns its hidden children. Reopening the disclosure
 // after a move must reveal the original identities and sibling order.
 const fold=page.locator(`details[data-hier-children="${keys[1]}"]`);
 await fold.locator('summary').click();
 await dragNumber(1,0);
 assert.deepEqual(await draftOrder(),uuidOrder(1,2,3,0,4));
 assert.equal(await fold.evaluate(node=>node.open),false);
 await fold.locator('summary').click();
 assert.deepEqual(await fold.locator('[data-hier-reorder]').allTextContents(),['02 · 하위','03 · 하위']);
 await page.locator(`[data-hier-reorder="${sentMembers[1].gp_shot_uuid}"]`).press('ArrowDown');
 assert.deepEqual(await draftOrder(),uuidOrder(0,1,2,3,4));
 checks+=4;
 await dragNumber(3,2);
 assert.deepEqual(await draftOrder(),uuidOrder(0,1,3,2,4),'A child can move before its sibling');
 await dragNumber(1,0);
 const regrouped=await commitOrder(uuidOrder(1,3,2,0,4));
 assert.equal(regrouped.shot_routing.shots[0].name,'e201_s070c001-s072c001-s071c001__');
 assert.deepEqual(regrouped.shot_hierarchy.members.filter(m=>m.parent_id===taskKey(1)).map(m=>m.gp_shot_uuid),uuidOrder(3,2));
 checks+=7;
 await page.evaluate(value=>window.openGraph(JSON.parse(value)),saved);checks+=18;
 // Real empty list is visible as empty; TLS/auth failure cannot preserve a
 // different account's selectable rows. Closing retires the pending request.
 await openShots();await page.evaluate(()=>{window.catalog.tasks=[];window.finish();});
 assert.match(await page.locator('[data-hier-cgt-status]').innerText(),/배정된 AI_Shot 작업이 없습니다/);
 assert.equal(await page.locator('[data-hier-cgt-add]').count(),0);
 await page.locator('[data-hier-cgt-refresh]').click();const stale=await page.evaluate(()=>structuredClone(window.pending));
 await page.keyboard.press('Escape');assert.equal(await page.evaluate(()=>window.pending),null);
 await openShots();await page.evaluate(value=>window.bridgeController.update({value:{...value,phase:'result',outcome:'ready',state:window.catalog},onChange:window.dispatch}),stale);
 assert.match(await page.locator('[data-hier-cgt-status]').innerText(),/조회 중/);
 await page.evaluate(()=>{window.catalog={status:'TLS_REJECTED',tasks:[]};window.finish();});
 assert.match(await page.locator('[data-hier-cgt-status]').innerText(),/인증서 검증/);checks+=5;
 for(const [status,expected] of [['TRUST_CHANGED',/신뢰 인증서/],['INVALID_ORIGIN',/서버 주소/],
  ['READ_SCOPE_REJECTED',/조회 범위/],['SOURCE_SCHEMA',/데이터 형식/],
  ['OWNERSHIP_CHANGED',/담당자/],['INVALID_BINDING',/연결 정보/],
  ['ACCESS_DENIED',/접근을 거부/],['RATE_LIMITED',/요청이 제한/],['SERVER_UNAVAILABLE',/서버가 조회 요청/],
  ['CONNECTION_FAILED',/연결할 수 없습니다/],['REQUEST_REJECTED',/조회 요청을 거부/]]){
  await page.locator('[data-hier-cgt-refresh]').click();
  await page.evaluate(value=>{window.catalog={status:value,tasks:[]};window.finish();},status);
  assert.match(await page.locator('[data-hier-cgt-status]').innerText(),expected);checks++;
 }
 await page.evaluate(value=>{window.catalog={...value,tasks:Array.from({length:120},(_,i)=>({...value.tasks[0],task_id:crypto.randomUUID(),source_name:`e201s${String(i+1).padStart(3,'0')}c001__`}))};},snapshot);
 await page.locator('[data-hier-cgt-refresh]').click();await page.evaluate(()=>window.finish());
 await page.locator('[data-hier-cgt-episode]').selectOption('e201');
 assert.equal(await page.locator('[data-hier-cgt-add]').count(),50);
 assert.equal(await page.locator('[data-hier-cgt-scroll]').evaluate(node=>['auto','scroll'].includes(getComputedStyle(node).overflowY)&&node.scrollHeight>node.clientHeight),true,'Task list has its own bounded scroll viewport');
 const requestsBefore=await page.evaluate(()=>window.requests.length);
 await page.locator('[data-hier-cgt-next]').click();assert.equal(await page.locator('[data-hier-cgt-add]').count(),50);
 await page.locator('[data-hier-cgt-next]').click();assert.equal(await page.locator('[data-hier-cgt-add]').count(),20);
 assert.equal(await page.locator('[data-hier-cgt-query]').count(),0);
 assert.equal(await page.locator('[data-hier-cgt-add]').count(),20,'Removing search leaves every row on the final page visible');
 assert.equal(await page.evaluate(()=>window.requests.length),requestsBefore);checks+=5;
 // Compare the live product DOM with the exact former presentation fragments
 // restored in this synthetic fixture only. No task, parent or authoring state
 // is edited. This is an isolated Chromium comparison, not a desktop capture.
 const layoutComparisons=[];
 const comparisonRequests=await page.evaluate(()=>window.requests.length);
 for(const view of [{width:1250,height:1000,zoom:1},{width:900,height:720,zoom:.8},
   {width:600,height:850,zoom:1},{width:1250,height:1000,zoom:1.25}]){
  await page.setViewportSize({width:view.width,height:view.height});
  const comparison=await page.evaluate(view=>{
   document.body.style.zoom=String(view.zoom);
   const dialog=document.querySelector('[data-shot-hierarchy-dialog]'),body=dialog.querySelector('.hier-body');
   const source=dialog.querySelector('[data-hier-source-pane]'),selected=dialog.querySelector('[data-hier-selected-pane]');
   const tasks=dialog.querySelector('[data-hier-cgt-scroll]'),cards=dialog.querySelector('[data-hier-selected-scroll]');
   const heading=dialog.querySelector('.hier-cgt-heading'),account=heading.querySelector('[data-hier-cgt-account]');
   const rect=element=>{const r=element.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height,top:r.top,bottom:r.bottom};};
   const measure=()=>{
    body.scrollTop=0;tasks.scrollTop=0;cards.scrollTop=0;
    const root=rect(dialog),b=rect(body),t=rect(tasks),clip={top:Math.max(b.top,t.top),bottom:Math.min(b.bottom,t.bottom)};
    const visibleRows=[...tasks.querySelectorAll('tbody tr')].filter(row=>{const r=rect(row);return r.top>=clip.top-.5&&r.bottom<=clip.bottom+.5;}).length;
    const taskButtons=[...tasks.querySelectorAll('[data-hier-cgt-add]')].map(button=>({height:button.getBoundingClientRect().height/view.zoom,lines:button.scrollHeight>button.clientHeight+1,whiteSpace:getComputedStyle(button).whiteSpace}));
    const c=rect(cards),viewport=rect(body),third=cards.querySelectorAll('[data-hier-member]:not(.hier-child)')[2],thirdRect=rect(third);
    const result={root,task_client_height:tasks.clientHeight,task_visible_height:Math.max(0,clip.bottom-clip.top),fully_visible_task_rows:visibleRows,
     third_card_height:third.offsetHeight,third_card_fully_visible:thirdRect.top>=Math.max(c.top,viewport.top)-1&&thirdRect.bottom<=Math.min(c.bottom,viewport.bottom)+1,
     task_buttons:taskButtons};
    body.scrollTop=0;return result;
   };
   const current=measure();
   const formerStyle=document.createElement('style');
   formerStyle.textContent='.shot-hierarchy-dialog .hier-split{height:auto;grid-template-rows:none}.shot-hierarchy-dialog [data-hier-source-pane]{height:auto;display:block}.shot-hierarchy-dialog [data-hier-cgt]{display:block;flex:initial}.shot-hierarchy-dialog [data-hier-source-pane] .hier-cgt-scroll{flex:initial;min-height:auto;max-height:min(46vh,420px)}.shot-hierarchy-dialog .hier-query{display:grid;gap:4px;margin:8px 0}.shot-hierarchy-dialog .hier-query input{width:100%}.shot-hierarchy-dialog .hier-table td:last-child{white-space:normal}.shot-hierarchy-dialog [data-hier-cgt-add]{min-width:0;white-space:normal}';
   dialog.append(formerStyle);
   const tools=source.querySelector('.hier-project-tools');tools.after(account);
   const query=document.createElement('label');query.className='hier-query';query.textContent='샷 · 상태 검색';
   const input=document.createElement('input');query.append(input);account.after(query);
   const oldMetadata=[];
   for(const card of cards.querySelectorAll('[data-hier-member]')){
    const text=document.createElement('small');text.textContent='CGT · Synthetic Artist · Work';
    card.querySelector('.hier-row-head').after(text);oldMetadata.push(text);
   }
   const before=measure();
   formerStyle.remove();query.remove();heading.append(account);oldMetadata.forEach(node=>node.remove());
   const restored=measure();
   return {view,baseline_scope:'former UI-only DOM fragments restored in synthetic fixture',before,after:current,restored};
  },view);
  assert.deepEqual(comparison.restored,comparison.after,'Comparison restored the product DOM exactly');
  for(const key of ['x','y','width','height'])assert.ok(Math.abs(comparison.before.root[key]-comparison.after.root[key])<1,'Outer dialog changed during internal cleanup');
  assert.equal(comparison.after.third_card_height,comparison.before.third_card_height,'Row height stays fixed even with extra metadata');
  assert.ok(comparison.after.task_buttons.every(button=>button.whiteSpace==='nowrap'&&!button.lines),'Task Add buttons remain one line');
  assert.ok(comparison.after.task_client_height>100,'The task list keeps its own viewport at every scale');
  assert.ok(comparison.after.fully_visible_task_rows>=comparison.before.fully_visible_task_rows,'The table must receive reclaimed visible height');
  layoutComparisons.push(comparison);
  if(report)await page.screenshot({path:path.join(report,'cgt-layout-current-'+view.width+'-'+view.height+'-zoom-'+view.zoom+'-synthetic.png')});
  checks+=5;
 }
 assert.equal(await page.evaluate(()=>window.requests.length),comparisonRequests,'Layout inspection made no CGT request');
 if(report)fs.writeFileSync(path.join(report,'cgt-layout-before-after-synthetic.json'),JSON.stringify({scope:'Isolated Chromium; product current vs former presentation fragments restored in the fixture',cases:layoutComparisons,cgt_writes:0,paid_requests:0},null,2));
 await page.setViewportSize({width:1250,height:1000});await page.evaluate(()=>{document.body.style.zoom='1';});
 // A manually authored slot remains editable even when other slots retain
 // authenticated CGT assignments. All CGT identities and results are untouched.
 const mixed=await page.evaluate(value=>{
  const base=JSON.parse(value),prior=base.shot_hierarchy,old=prior.members[4],id=crypto.randomUUID();
  const manual={...old,member_id:'manual:'+id,manual_uuid:id,origin:'manual',source_name:'Manual mixed',canonical_name:'Manual mixed',cgt_task_id:null,cgt_identity:null,artist:null,status:null};
  return window.w.hmbApplyShotHierarchyEdit(base,{schema:'hmb-shot-hierarchy-edit',version:1,expected_generation:base.shot_routing.generation,expected_binding_revision:prior.revision,
   removed_member_ids:[old.member_id],binding:{...prior,revision:prior.revision+1,members:[...prior.members.slice(0,4),manual]}});
 },saved);
 const manualSlot=mixed.shot_hierarchy.members[4].gp_shot_uuid;
 const retainedCgt=JSON.stringify(mixed.shot_hierarchy.members.slice(0,4));
 await page.evaluate(value=>{window.catalog=value;window.rejected=false;},snapshot);
 await page.evaluate(value=>window.openGraph(value),mixed);
 assert.equal(await page.locator('[data-shot-rename],[data-shot-delete]').count(),0);
 await openShots();await page.evaluate(()=>window.finish());
 assert.equal(await page.locator('[data-hier-name][readonly]').count(),4);
 await page.locator('[data-hier-name]:not([readonly])').fill('Manual mixed renamed');
 await page.locator('[data-hier-confirm]').click();
 await page.locator('[data-redistribute-yes]').click();
 await page.evaluate(()=>{if(window.pending?.operation==='cgt_confirm')window.finish();});
 await page.waitForFunction(slot=>window.host.shot_routing.shots.find(row=>row.shot_uuid===slot)?.name==='Manual mixed renamed',manualSlot);
 assert.equal(await page.evaluate(()=>JSON.stringify(window.host.shot_hierarchy.members.slice(0,4))),retainedCgt);
 const mixedSaved=await page.evaluate(()=>JSON.stringify(window.host));
 await page.evaluate(value=>window.openGraph(JSON.parse(value)),mixedSaved);
 assert.equal(await page.locator('[data-shot-name]').last().innerText(),'Manual mixed renamed');
 assert.equal(await page.locator('[data-shot-rename],[data-shot-delete]').count(),0);checks+=6;
 // A dialog keeps its edit base while source/status notifications advance.
 const rebased = await page.evaluate(value => {
  const base=window.w.hmbNormalizeImageAssetState(value), binding=structuredClone(base.shot_hierarchy);
  binding.revision++;
  const request={schema:'hmb-shot-hierarchy-edit',version:1,expected_generation:base.shot_routing.generation,
   expected_binding_revision:base.shot_hierarchy.revision,expected_structure:window.w.hmbShotHierarchyEditStructure(base),
   removed_member_ids:[],binding};
  const live=structuredClone(base);live.shot_routing.generation+=4;live.shot_hierarchy.revision++;
  live.shot_hierarchy.members.forEach(row=>row.status='Work');
  const result=window.w.hmbApplyShotHierarchyEdit(live,request);
  const conflict=structuredClone(live);conflict.shot_routing.shots[0].name='Changed elsewhere';
  let rejected=false;try{window.w.hmbApplyShotHierarchyEdit(conflict,request);}catch{rejected=true;}
  const legacy={...request};delete legacy.expected_structure;
  let legacyRejected=false;try{window.w.hmbApplyShotHierarchyEdit(live,legacy);}catch{legacyRejected=true;}
  return {ids:result.shot_routing.shots.map(row=>row.shot_uuid),expected:base.shot_routing.shots.map(row=>row.shot_uuid),
   status:result.shot_hierarchy.members.map(row=>row.status),rejected,legacyRejected};
 },saved);
 assert.deepEqual(rebased.ids,rebased.expected);assert(rebased.status.every(value=>value==='Work'));
 assert(rebased.rejected);assert(rebased.legacyRejected);checks+=4;
 // Confirm project changes only through the CGT authority. A pending dialog
 // owns the original scope until the entire host transaction succeeds.
 const beginAssignment=async(start,target)=>{
  const mapping={entity:target.entity,root:'P:/projects/'+target.entity,uid:randomUUID(),can_bind:true};
  await page.evaluate(({start,target,mapping,catalog})=>{
   window.openGraph(start);window.catalog=catalog;window.targetProjects={[target.id]:mapping};window.rejected=false;
  },{start,target,mapping,catalog:snapshot});
  const before=await page.evaluate(()=>({host:structuredClone(window.host),structure:window.w.hmbShotHierarchyEditStructure(window.host),
   commits:window.commits.length,writes:window.localWrites.length}));
  await openShots();await page.evaluate(()=>window.finish());
  await page.locator('[data-hier-cgt-project]').selectOption(target.id);
  const discovery=await page.evaluate(()=>structuredClone(window.pending));
  assert.equal(discovery.cgt_project_id,target.id);
  assert.equal(discovery.project_identity,before.structure.project_identity);
  await page.evaluate(()=>window.finish());
  await page.locator('[data-hier-cgt-episode]').selectOption('e201');
  assert.doesNotMatch(await dialog.innerText(),/조회만 할 수 있습니다|작업 조회만 가능|본인 배정 작업만 표시/);
  assert.ok(await page.locator('[data-hier-cgt-status]').isHidden(),'The populated assignment list reserves no footer for static instructions');
  await page.locator('[data-hier-slot]').selectOption(start.shot_routing.shots[0].shot_uuid);
  await page.locator('[data-hier-cgt-add]').first().click();
  assert.equal(await page.locator('[data-hier-member]').count(),1);
  assert.deepEqual(await page.evaluate(()=>window.host),before.host,'A draft cannot change the live project or slots');
  checks+=6;
  return {before,mapping,discovery};
 };
 const confirmAssignment=async({before,mapping,discovery})=>{
  await page.locator('[data-hier-confirm]').click();
  const req=await page.evaluate(()=>structuredClone(window.pending));
  assert.equal(req?.operation,'cgt_confirm',await page.locator('[data-hier-message]').innerText());
  assert.equal(req.project_identity,before.structure.project_identity);
  assert.deepEqual(req.hierarchy_request.expected_structure,before.structure);
  assert.equal(req.hierarchy_request.binding.project_identity,mapping.root.toLowerCase());
  assert.equal(req.cgt_project_id,discovery.cgt_project_id);
  assert.equal(req.hierarchy_request.binding.cgt_scope.project_id,req.cgt_project_id);
  assert.equal(req.hierarchy_request.binding.members[0].gp_shot_uuid,before.host.shot_routing.shots[0].shot_uuid);
  assert.deepEqual(await page.evaluate(()=>window.host),before.host,'No optimistic project change before the host confirms');
  assert.equal(await page.evaluate(()=>window.localWrites.length),before.writes);
  checks+=9;
 };
 const cancelled=await beginAssignment(noProject,snapshot.project);
 await page.keyboard.press('Escape');
 assert.deepEqual(await page.evaluate(()=>window.host),cancelled.before.host);
 assert.equal(await page.evaluate(()=>window.commits.length),cancelled.before.commits);checks+=2;
 const changedMapping=await beginAssignment(noProject,snapshot.project);
 const beforeRefresh=await page.evaluate(()=>window.requests.filter(r=>r.operation==='cgt_confirm').length);
 await page.locator('[data-hier-cgt-refresh]').click();
 await page.evaluate(id=>{
  window.targetProjects[id].root='P:/projects/sw_moved';
  window.finish();
 },projectId);
 await page.locator('[data-hier-confirm]').click();
 assert.equal(await page.evaluate(()=>window.requests.filter(r=>r.operation==='cgt_confirm').length),beforeRefresh,
   'A refreshed target cannot silently claim a draft created for another project path');
 assert.match(await page.locator('[data-hier-message]').innerText(),/프로젝트/);
 assert.deepEqual(await page.evaluate(()=>window.host),changedMapping.before.host);
 await page.locator('[data-hier-cgt-add]:enabled').first().click();
 assert.equal(await page.locator('[data-hier-member]').count(),2);
 await page.locator('[data-hier-confirm]').click();
 assert.equal(await page.evaluate(()=>window.requests.filter(r=>r.operation==='cgt_confirm').length),beforeRefresh,
   'Adding another shot after refresh cannot change the first choice of project path');
 assert.deepEqual(await page.evaluate(()=>window.host),changedMapping.before.host);
 await page.keyboard.press('Escape');checks+=6;
 for(const [start,target] of [[noProject,snapshot.project],[initial,snapshot.projects[1]]]){
  const assignment=await beginAssignment(start,target);
  const {before,mapping}=assignment;
  await page.evaluate(({expired,catalog})=>{
   window.bridgeController.update(window.bridgeProps({...expired,phase:'result',outcome:'ready',
    state:{...catalog,can_bind:true,target_project_identity:'p:/projects/old'}}));
  },{expired:cancelled.discovery,catalog:snapshot});
  if(start===initial){
   await confirmAssignment(assignment);
   await page.evaluate(()=>{window.rejected='PROJECT_IN_USE';window.finish();window.rejected=false;});
   assert.match(await page.locator('[data-hier-message]').innerText(),/프로젝트/);
   assert.deepEqual(await page.evaluate(()=>window.host),before.host,'A rejected switch keeps the original project and bindings');
   assert.equal(await page.evaluate(()=>window.commits.length),before.commits);
   assert.equal(await page.locator('[data-hier-member]').count(),1);checks+=4;
  }
  await confirmAssignment(assignment);
  await page.evaluate(()=>window.finish());
  await dialog.waitFor({state:'detached'});
  assert.equal(await page.evaluate(()=>window.commits.length),before.commits+1);
  assert.equal(await page.evaluate(()=>window.localWrites.length),before.writes);
  const mounted=await page.evaluate(()=>document.querySelector('#widget').__hmbImageAssetLatestState);
  assert.equal(mounted.project_root.toLowerCase(),mapping.root.toLowerCase());
  assert.equal(mounted.project_id,mapping.entity);
  assert.equal(mounted.shot_hierarchy.project_identity,mapping.root.toLowerCase());
  assert.equal(mounted.shot_hierarchy.cgt_scope.project_id,target.id);
  assert.equal(mounted.shot_routing.shots[0].shot_uuid,before.host.shot_routing.shots[0].shot_uuid);checks+=7;
 }
 await page.evaluate(()=>{window.targetProjects={};});
 // Old English saves must show the Korean failure and empty states.
 const englishState=await page.evaluate(()=>({...window.host,language:'en'}));
 await page.evaluate(value=>{window.openGraph(value);window.catalog={status:'SOURCE_SCHEMA',tasks:[]};},englishState);
 await openShots();await page.evaluate(()=>window.finish());
 assert.match(await page.locator('[data-hier-cgt-status]').innerText(),/데이터 형식을 확인할 수 없습니다/);
 await page.locator('[data-hier-cgt-refresh]').click();
 await page.evaluate(value=>{window.catalog={...value,tasks:[]};window.finish();},snapshot);
 assert.match(await page.locator('[data-hier-cgt-status]').innerText(),/본인에게 배정된 AI_Shot 작업이 없습니다/);
 const englishDiagnostics=await page.evaluate(()=>['TRUST_CHANGED','INVALID_ORIGIN','READ_SCOPE_REJECTED','OWNERSHIP_CHANGED','INVALID_BINDING',
  'ACCESS_DENIED','RATE_LIMITED','SERVER_UNAVAILABLE','CONNECTION_FAILED','REQUEST_REJECTED','PICKER_READ_BUSY']
  .map(status=>window.w.hmbCgtStatusMessage(status,'en')));
 assert(englishDiagnostics.every(value=>value.length>12&&!value.includes('could not be checked')));
 assert(!await page.evaluate(()=>window.w.hmbCgtStatusMessage('secret-provider-body','en').includes('secret-provider-body')));checks+=13;
 // Exercise the actual basket entry point. The CGT and manual actions must
 // coexist without moving the name fields or the footer.
 await page.keyboard.press('Escape');
 await page.evaluate(({initial,snapshot})=>{
  window.openGraph(initial);window.catalog=snapshot;window.targetProjects={};window.rejected=false;
 },{initial,snapshot});
 await page.addScriptTag({content:readLibrary('resources/editor/hmb-shot-basket.js').toString('utf8')});
 await page.evaluate(()=>{
  const host=document.body.appendChild(document.createElement('div'));
  const project_id=window.host.project_id;
  const context={ready:true,empty:false,flowName:'main',workflowName:'fixture'};
  window.basketRequests=[];
  window.basket=window.__hmbMountShotBasket({host,context,async request(action){
   window.basketRequests.push(action);
   const shots=window.host.shot_hierarchy?.members||[];
   return {ok:true,status:'ready',flow_name:'main',project_id,projects:[{project_id}],shots,
    cgt_required:true,cgt_bound:shots.some(row=>row.origin==='cgt'),nodes:{image:'CGT Fixture'}};
  }});
  window.basket.open();
 });
 const returnBasket=page.getByRole('dialog',{name:'샷 바구니'});
 const chooseCgt=returnBasket.getByRole('button',{name:'CGT 샷 선택',exact:true});
 await chooseCgt.click();
 await dialog.waitFor();
 assert.equal(await page.locator('dialog[open]').count(),1);
 await page.keyboard.press('Escape');
 await returnBasket.waitFor();
 assert.equal(await page.locator('dialog[open]').count(),1);
 // The expanded subtree is detached while compact. Retained updates may
 // replace summary controls without reinstalling the widget's event handlers.
 const compactBasket=async enabled=>page.evaluate(enabled=>{
  const owner=document.getElementById('widget');
  if(!window.w.hmbSetImageAssetLibraryCompact(owner,enabled,{geometry:false}))throw Error('Failed to toggle ImageAsset');
  if(enabled)window.w.hmbPatchCompactImageAssetState(owner,owner.__hmbImageAssetLatestState);
  const triggers=owner.querySelectorAll('[data-shot-add]');
  return [triggers.length,triggers[0]?.hasAttribute('data-compact-shot-add')];
 },enabled);
 assert.deepEqual(await compactBasket(true),[1,true]);
 await pickerRead(100,true);
 await chooseCgt.click();
 assert.equal(await dialog.count(),0,'The basket cannot bypass a Picker read lock');
 await pickerRead(101,false);
 assert.equal(await page.locator('[data-compact-shot-add]').evaluate(button=>button.dispatchEvent(new CustomEvent(
  'hmb-basket-open-shot-hierarchy',{cancelable:true,detail:{projectId:'other-project'}}))),true);
 assert.equal(await dialog.count(),0,'A different project cannot claim this compact Shot');
 await chooseCgt.click();
 await dialog.waitFor();
 assert.equal(await page.locator('dialog[open]').count(),1);
 assert.equal(await returnBasket.isVisible(),false);
 await page.keyboard.press('Escape');
 await returnBasket.waitFor();
 assert.deepEqual(await compactBasket(false),[1,false]);
 checks+=7;
 await chooseCgt.click();
 await dialog.waitFor();
 assert.equal(await returnBasket.isVisible(),false);
 assert.equal(await dialog.evaluate(el=>document.activeElement===el.querySelector('h2')),true);
 await page.keyboard.press('Enter');
 assert.equal(await dialog.isVisible(),true,'A trailing Enter must not dismiss the CGT dialog');
 await page.waitForFunction(()=>window.pending?.operation==='cgt_catalog');
 await page.evaluate(()=>window.finish());
 await page.locator('[data-hier-cgt-episode]').selectOption('e201');
 const measurePane=()=>dialog.evaluate(box=>{
  const dimensions=selector=>{
   const el=box.querySelector(selector);
   return [el.offsetLeft,el.offsetTop,el.offsetWidth,el.offsetHeight];
  };
  return ['[data-hier-name-preview]','[data-hier-selected-scroll]','[data-hier-manual-name]',
   '[data-hier-slot]','[data-hier-add]','footer'].map(dimensions);
 });
 const fixedPane=await measurePane();
 assert.ok(fixedPane.every(([, ,w,h])=>w>0&&h>0));
 const assertFixedPane=async()=>{
  assert.deepEqual(await measurePane(),fixedPane);
  assert.ok(await dialog.evaluate(d=>{
   const preview=d.querySelector('[data-hier-name-values]');
   const body=d.querySelector('.hier-body');
   return preview.clientHeight===2*parseFloat(getComputedStyle(preview).lineHeight)
    &&preview.scrollHeight<=preview.clientHeight+1&&body.scrollHeight<=body.clientHeight+1
    &&[...d.querySelectorAll('[data-hier-member]')].filter(row=>row.offsetHeight).every(row=>{
     const input=row.querySelector('[data-hier-name]');
     return row.offsetHeight===54&&input.offsetHeight===44&&getComputedStyle(input).fontSize==='16px'
      &&input.scrollWidth<=input.clientWidth+1;
    });
  }),'The two-line preview and each shot remain at their approved dimensions');
  checks+=2;
 };
 for(let i=0;i<5;i++){await taskButton(i).click();await assertFixedPane();}
 const basketIds=await page.locator('[data-hier-member]').evaluateAll(rows=>rows.map(row=>row.dataset.hierMember));
 for(const i of [2,3]){await parentSelector(basketIds[i]).selectOption(taskKey(1));await assertFixedPane();}
 const groupToggle=childrenOf(basketIds[1]).locator('summary');
 await groupToggle.click();await assertFixedPane();
 await groupToggle.click();await assertFixedPane();
 await taskButton(5).click();await assertFixedPane();
 assert.match(await page.locator('[data-hier-message]').innerText(),/5개/);
 if(report)await dialog.screenshot({path:path.join(report,'cgt-fixed-basket.png')});
 await assertZoomFloor(await dialog.boundingBox());
 await assertFixedPane();
 await page.locator('[data-hier-remove]').last().click();await assertFixedPane();
 await page.locator('[data-hier-manual-name]').fill('e201s095c001__');
 await page.locator('[data-hier-add]').click();await assertFixedPane();
 assert.equal(await page.locator('[data-hier-name]').last().inputValue(),'e201s095c001__');
 await page.locator('[data-hier-confirm]').click();
 const basketCommit=await page.evaluate(()=>window.pending);
 assert.equal(basketCommit.operation,'cgt_confirm');assert.equal(basketCommit.bind_only,true);
 assert.deepEqual(basketCommit.hierarchy_request.binding.members.map(m=>m.origin),['cgt','cgt','cgt','cgt','manual']);
 await page.evaluate(()=>window.finish());await dialog.waitFor({state:'detached'});
 assert.equal(await page.evaluate(()=>window.host.shot_hierarchy.members.at(-1).origin),'manual');
 assert.deepEqual(await page.evaluate(()=>window.basketRequests),['status','status','status','status']);
 assert.equal(await page.locator('dialog[open]').count(),0);
 // A late picker callback belongs to the original workflow only.
 await page.evaluate(value=>{window.openGraph(value);window.basket.open();},initial);
 await chooseCgt.click();
 await dialog.waitFor();
 await page.evaluate(()=>window.basket.setContext({ready:true,empty:true,flowName:'main',workflowName:'other'}));
 await dialog.waitFor({state:'detached'});
 assert.equal(await page.locator('dialog[open]').count(),0);
 assert.equal(await page.locator('.hmb-shot-basket-launcher:visible').count(),1);
 assert.deepEqual(await page.evaluate(()=>window.basketRequests),['status','status','status','status','status']);
 await page.evaluate(()=>window.basket.destroy());
 checks+=16;
 const authorityReplies=await page.evaluate(()=>window.authorityReplies);
 assert(authorityReplies.length>0,'CGT fixture receives correlated read-only native authority before editable writes');
 assert(authorityReplies.every(reply=>reply.request_id&&reply.canonical_node_name==='CGT Fixture'
  &&reply.canonical_scope.widget_runtime_lease===reply.widget_runtime_lease
  &&reply.canonical_scope.publisher_instance_uuid===reply.runtime_instance_id),'Every authority response owns its exact current node, runtime and lease');
 authorityReplyCount=authorityReplies.length;assert.deepEqual(externalRequests,[],'Only the private fixture origin can receive browser requests');checks+=3;
 assert.deepEqual(errors,[]);
}finally{await browser?.close();await new Promise(resolve=>server.close(resolve));}
console.log(JSON.stringify({status:'PASS',checks,synthetic_cgt_tasks:tasks.length,independent_slots:5,user_driven_single_level_grouping:true,episode_filter:true,real_product_widgets:true,readonly_authority_replies:authorityReplyCount,external_requests:externalRequests.length,live_cgt_requests:0,cgt_writes:0,paid_requests:0}));
