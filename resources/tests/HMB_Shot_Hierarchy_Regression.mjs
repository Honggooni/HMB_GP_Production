// Product widget, synthetic offline graph. No CGT/provider/server requests.
import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { randomUUID } from 'node:crypto';
import * as w from '../../widgets/HMBImageAssetLibraryWidget.js';

const initial = w.hmbNormalizeImageAssetState({ project_root:'C:/fixture/Ai_Ct_image/project', project_id:'Synthetic project', project_uid:'fixture-project' });
const slot = initial.shot_routing.shots[0].shot_uuid;
const member = (i, target=undefined, name=`e201s${String(i).padStart(3,'0')}c001__`) => {
  const id=randomUUID(), parsed=w.hmbHierarchyParseName(name);
  return {member_id:`manual:${id}`,origin:'manual',manual_uuid:id,source_name:parsed.source_name,canonical_name:parsed.canonical_name,
    gp_shot_uuid:target||randomUUID(),parent_id:null,selection_order:i,cgt_task_id:null,artist:null,status:null};
};
const request = (state, members) => ({schema:'hmb-shot-hierarchy-edit',version:1,expected_generation:state.shot_routing.generation,
  expected_binding_revision:state.shot_hierarchy.revision||0,binding:{schema:'hmb-shot-hierarchy',version:1,binding_id:state.shot_hierarchy.binding_id||randomUUID(),
    revision:(state.shot_hierarchy.revision||0)+1,project_identity:state.project_root.toLowerCase(),channel_uuid:state.shot_routing.channel_uuid,cgt_account_id:null,members},
    removed_member_ids:(state.shot_hierarchy.members||[]).filter(row=>!members.some(item=>item.member_id===row.member_id)).map(row=>row.member_id)});
let checks=0;
for(let count=0;count<=5;count++) {
  const rows=Array.from({length:count},(_,i)=>member(i+1,i===0?slot:undefined));
  const before=JSON.stringify(initial),result=w.hmbApplyShotHierarchyEdit(initial,request(initial,rows));
  assert.equal(result.shot_routing.shots.length,Math.max(1,count));assert.equal(JSON.stringify(initial),before);checks+=2;
}
const rows=Array.from({length:5},(_,i)=>member(i+1,i===0?slot:undefined));
rows[1].parent_id=rows[0].member_id;rows[2].parent_id=rows[0].member_id;rows[4].parent_id=rows[3].member_id;
const result=w.hmbApplyShotHierarchyEdit(initial,request(initial,rows));
assert.deepEqual(result.shot_routing.shots.map(row=>row.name),['e201_s001c001-s002c001-s003c001__','e201s002c001__','e201s003c001__','e201_s004c001-s005c001__','e201s005c001__']);
assert.deepEqual(w.hmbApplyShotHierarchyEdit(result,request(result,rows)),result);
for(const change of [r=>r[0].parent_id=r[0].member_id,r=>r[0].parent_id=r[1].member_id,r=>r[0].parent_id=r[2].member_id,
  r=>r[2].parent_id=r[1].member_id,r=>r[0].parent_id=r[3].member_id,r=>r[4].parent_id=r[1].member_id,
  r=>r[4].parent_id='missing',r=>r[4].gp_shot_uuid=r[0].gp_shot_uuid,r=>r[4].origin='cgt',r=>r[4].artist='guessed account']) {
  const bad=structuredClone(rows);change(bad);assert.throws(()=>w.hmbApplyShotHierarchyEdit(result,request(result,bad)));checks++;
}
// An old multi-level save is readable as authored. Only an explicit correction may change it.
const legacy=structuredClone(result);
legacy.shot_hierarchy.members[2].parent_id=rows[1].member_id;
legacy.shot_routing.shots[0].name='e201_s001c001-s002c001__';
legacy.shot_routing.shots[1].name='e201_s002c001-s003c001__';
assert.deepEqual(w.hmbNormalizeImageAssetState(legacy).shot_hierarchy,legacy.shot_hierarchy);
assert.deepEqual(w.hmbApplyShotHierarchyEdit(legacy,request(legacy,rows)).shot_hierarchy.members,rows);checks+=2;
// Each historic pair fits the 128-character limit, but combining all three would lose a name.
const longLegacy=structuredClone(legacy);
const longMembers=longLegacy.shot_hierarchy.members.slice(0,3);
const longNames=['A','B','C'].map(letter=>letter.repeat(50));
longLegacy.shot_hierarchy.members=longMembers;
longMembers.forEach((row,i)=>Object.assign(row,{source_name:longNames[i],canonical_name:longNames[i]}));
longLegacy.shot_routing.shots=longLegacy.shot_routing.shots.slice(0,3);
longLegacy.shot_routing.shots.forEach((row,i)=>{row.name=longNames.slice(i,i+2).join('+');});
const longRepaired=structuredClone(longMembers);
longRepaired[2].parent_id=null;
assert.deepEqual(w.hmbNormalizeImageAssetState(longLegacy).shot_hierarchy,longLegacy.shot_hierarchy);
assert.throws(()=>w.hmbHierarchyDerivedNames({members:longMembers.map((row,i)=>i===2?{...row,parent_id:longMembers[0].member_id}:row)}));checks+=2;
assert.throws(()=>w.hmbApplyShotHierarchyEdit(initial,request(initial,Array.from({length:5},(_,i)=>member(i+1)))));
for(const name of ['', ' a','a ','a  b','a/b','../a','x'.repeat(129),'😀'.repeat(65),'a\nb','password abc']) {
  assert.throws(()=>w.hmbHierarchyParseName(name));checks++;
}
const own=[member(1,slot,'e201/e201s112c001__'),member(2,undefined,'e201s113c002__'),member(3,undefined,'e201s114c001__')];
own[1].parent_id=own[0].member_id;own[2].parent_id=own[0].member_id;
assert.equal(w.hmbHierarchyDerivedNames({members:own})[slot],'e201_s112c001-s113c002-s114c001__');
assert.equal(own[0].source_name,'e201/e201s112c001__');
assert.equal(w.hmbHierarchyDerivedNames({members:[own[0]]})[slot],'e201s112c001__');
assert.equal(w.hmbHierarchyParseName('e201s114c002__').shot,'s114');
assert.equal(w.hmbHierarchyParseName('e201s114c002__').split_cut,'c002');
assert.equal(w.hmbHierarchyParseName('미인식_수동__').shot,'');checks+=7;

const require=createRequire(import.meta.url);
let playwright;
try { playwright=require('playwright'); }
catch { playwright=require(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')); }
const browserPath=process.env.HMB_IMAGE_ASSET_TEST_BROWSER||'C:/Program Files/Google/Chrome/Application/chrome.exe';
assert.ok(fs.existsSync(browserPath),'Actual Chrome required');
const source=fs.readFileSync(new URL('../../widgets/HMBImageAssetLibraryWidget.js',import.meta.url));
const bridge=fs.readFileSync(new URL('../../widgets/HMBImageAssetThumbnailPatchBridgeWidget.js',import.meta.url));
const html=`<!doctype html><meta charset="utf-8"><title>Synthetic offline HMB hierarchy product fixture</title><style>body{background:#090c16;color:white;font:12px system-ui;margin:0}#widget{width:1100px;height:800px}</style><p>Synthetic offline fixture · Product widget · CGT live list unavailable</p>
<div class="react-flow__node" data-id="Manual Fixture"><div id="widget"></div><div data-parameter-name="HMB_IMAGE_ASSET_THUMBNAIL_PATCH"><div id="bridge"></div></div></div>
<script type="module">
import bridgeMount from '/bridge.js';
import mount,*as w from '/widget.js';window.w=w;window.host=null;window.writes=[];window.fail=false;window.syncEcho=false;
window.confirms=[];window.pending=null;
const bridgeProps=value=>({value,nodeName:'Manual Fixture',parameterName:'HMB_IMAGE_ASSET_THUMBNAIL_PATCH',
 ui_options:{widget:'HMBImageAssetThumbnailPatchBridgeWidget',library:'HMB_GP_Production'},onChange:req=>{
  if(req.operation==='cgt_confirm'){
   window.confirms.push(structuredClone(req));window.pending=req;
  }else if(req.operation==='cgt_cancel'){
   window.pending=null;
  }else if(req.operation==='cgt_catalog'||req.operation==='widget_authority'){
   const lease=window.host.widget_runtime_lease;
   queueMicrotask(()=>{
    if(lease!==window.host.widget_runtime_lease)return;
    if(req.operation==='widget_authority')window.controller.update(window.props());
    const reply=req.operation==='cgt_catalog'?{state:{status:'SDK_UNAVAILABLE',tasks:[]}}:
     {widget_runtime_lease:window.host.widget_runtime_lease,canonical_node_name:'Manual Fixture',
      canonical_scope:w.hmbImageAssetAuthorityScope(window.host),catalog_page_version:1};
    window.bridgeController.update(bridgeProps({...req,phase:'result',...reply}));
   });
  }
 }});
// Dispatch and receipt both use the real per-node bridge. The synthetic
// authority holds confirmation until the test releases it, without CGT I/O.
window.finish=()=>{
 const req=window.pending,edit=req?.hierarchy_request;
 if(edit?.version!==2||edit.binding.cgt_scope||req.cgt_project_id||req.bind_only
     ||edit.binding.members.some(m=>m.origin!=='manual'))throw Error('Expected a local manual redistribution');
 window.pending=null;
 if(!window.fail){
  window.host=w.hmbNormalizeImageAssetState(w.hmbApplyShotHierarchyEdit(window.host,edit));
  window.host.ui_edit_revision++;
  window.writes.push(structuredClone(edit));window.controller.update(window.props());
 }
 window.bridgeController.update(bridgeProps({...req,phase:'result',outcome:window.fail?'rejected':'committed',
  state:{status:window.fail?'APPLY_FAILED':'committed'}}));
};
window.props=()=>({value:JSON.stringify(window.host),nodeName:'Manual Fixture',parameterName:'HMB_IMAGE_ASSET_STATE',
 ui_options:{widget:'HMBImageAssetLibraryWidget',library:'HMB_GP_Production'},onChange:value=>{
 const raw=JSON.parse(value);if(raw.__hmb_manifest_poll_nonce)return;
 const req=raw.shot_hierarchy_request||raw.edits?.shot_hierarchy_request;
 if(!req?.schema)return;
  if(req.version!==1)throw Error('Redistribution bypassed the host acknowledgement');
 window.writes.push(structuredClone(req));window.host=w.hmbNormalizeImageAssetState(w.hmbApplyShotHierarchyEdit(window.host,req));
 window.host.ui_edit_revision=raw.ui_edit_revision;
 if(window.syncEcho){window.host.scan_revision+=17;window.host.manifest_signature='canonical-sync-scan';window.controller.update(window.props());}
 else queueMicrotask(()=>window.controller.update(window.props()));
}});
window.openGraph=value=>{
 window.controller?.cleanup();window.bridgeController?.cleanup();
 window.host=w.hmbNormalizeImageAssetState({...value,widget_runtime_lease:value.widget_runtime_lease||crypto.randomUUID()});
 window.controller=mount(document.getElementById('widget'),window.props());
 window.bridgeController=bridgeMount(document.getElementById('bridge'),bridgeProps({schema:'hmb-image-asset-thumbnail-bridge',
  version:1,runtime_instance_id:window.host.shot_routing.publisher_instance_uuid,widget_runtime_lease:window.host.widget_runtime_lease,catalog_page_version:1}));
};window.ready=true;
</script>`;
const server=http.createServer((req,res)=>{res.setHeader('Content-Type',req.url.endsWith('.js')?'text/javascript; charset=utf-8':'text/html; charset=utf-8');res.end(req.url==='/widget.js'?source:req.url==='/bridge.js'?bridge:html);});
await listenBrowserSafeLoopback(server);
let browser;
try {
  browser=await playwright.chromium.launch({executablePath:browserPath,headless:true});
  const page=await browser.newPage({viewport:{width:1200,height:1000}}),errors=[];
  page.setDefaultTimeout(7000);page.on('pageerror',error=>errors.push(error.message));
  const origin=`http://127.0.0.1:${server.address().port}`;
  await page.route('**/*',route=>{
    if(new URL(route.request().url()).origin===origin)return route.continue();
    errors.push('Unexpected external request');return route.abort();
  });
  await page.goto(origin);await page.waitForFunction(()=>window.ready);
  await page.evaluate(value=>window.openGraph(value),initial);
  const openShots=()=>page.locator('[data-shot-add]').first();
  const modal=page.locator('[data-hier-redistribute]');
  const confirm=page.locator('[data-hier-confirm]');
  const showPreview=async()=>{
    const before=await page.evaluate(()=>[window.confirms.length,window.writes.length]);
    await confirm.click();await modal.waitFor();
    assert.deepEqual(await page.evaluate(()=>[window.confirms.length,window.writes.length]),before);
    assert.ok(await modal.locator('[data-redistribute-no]').evaluate(button=>button===document.activeElement));
    checks+=2;
  };
  const acceptPreview=async(doubleClick=false)=>{
    const before=await page.evaluate(()=>[window.confirms.length,window.writes.length]);
    const yes=modal.locator('[data-redistribute-yes]');
    if(doubleClick)await yes.evaluate(button=>{button.click();button.click();});
    else await yes.click();
    assert.deepEqual(await page.evaluate(()=>[window.confirms.length,window.writes.length]),[before[0]+1,before[1]]);
    assert.match(await modal.locator('[role=status]').innerText(),/재분배중/);
    assert.equal(await modal.locator('button').count(),0);
    if(doubleClick){
      await page.keyboard.press('Escape');
      assert.equal(await modal.count(),1,'Escape must not cancel a submitted change');
      assert.equal(await page.evaluate(()=>window.confirms.length),before[0]+1);
    }
    await page.evaluate(()=>window.finish());await modal.waitFor({state:'detached'});
    checks+=3;
  };
  await openShots().click();await page.locator('[data-shot-hierarchy-dialog]').waitFor();
  const initialDialogBox=await page.locator('[data-shot-hierarchy-dialog]').boundingBox();
  assert.ok(Math.abs(initialDialogBox.width-1000)<1&&Math.abs(initialDialogBox.height-682)<1,'Removing static guidance preserves the existing 1000x682 desktop opening size');
  const compactDialogText=await page.locator('[data-shot-hierarchy-dialog]').innerText();
  assert.ok(!/대표와 하위 모두 독립적으로 실행됩니다|수동 이름을 입력하고 연결할 샷 슬롯을 선택하세요|총 실행 슬롯은 기존 샷을 포함해/.test(compactDialogText));
  assert.doesNotMatch(compactDialogText,/기존 슬롯을 선택하면|연결할 슬롯/);checks+=3;
  assert.match(await page.locator('.hier-offline').innerText(),/CGT 앱과 설치된 Python SDK 연결/);
  assert.equal(await page.locator('.hier-table tbody tr').count(),0);
  await page.locator('[data-hier-manual-name]').fill('cancelled');await page.locator('[data-hier-add]').click();
  await page.keyboard.press('Escape');assert.equal(await page.evaluate(()=>window.writes.length),0);
  assert.equal(await page.evaluate(()=>window.host.shot_routing.shots.length),1);checks+=4;
  await openShots().click();
  for(const name of ['pending_parent','pending_child']) {
    await page.locator('[data-hier-manual-name]').fill(name);
    await page.locator('[data-hier-add]').click();
  }
  const pendingIds=await page.locator('[data-hier-member]').evaluateAll(nodes=>nodes.map(node=>node.getAttribute('data-hier-member')));
  await page.locator('[data-hier-manual-name]').fill('Unsubmitted manual shot');
  await page.locator('[data-hier-slot]').selectOption(slot);
  await page.locator(`[data-hier-parent="${pendingIds[1]}"]`).selectOption('manual:'+pendingIds[0]);
  assert.equal(await page.locator('[data-hier-manual-name]').inputValue(),'Unsubmitted manual shot','Changing another shot parent preserves the unsubmitted manual name');
  assert.equal(await page.locator('[data-hier-slot]').inputValue(),slot,'Changing another shot parent preserves the chosen existing slot');
  await page.locator(`[data-hier-remove="${pendingIds[1]}"]`).click();
  assert.equal(await page.locator('[data-hier-manual-name]').inputValue(),'Unsubmitted manual shot');
  assert.equal(await page.locator('[data-hier-slot]').inputValue(),slot,'Removing another row must not redirect the pending name into a new slot');
  await page.locator('[data-hier-add]').click();
  assert.equal(await page.locator('[data-hier-member]').count(),2);
  assert.equal(await page.locator('[data-hier-unbound]').count(),0);
  assert.equal(await page.locator('[data-hier-slot]').inputValue(),'new','The claimed slot is not reused for a second name');
  checks+=5;
  await page.keyboard.press('Escape');
  assert.equal(await page.evaluate(()=>window.writes.length),0,'Cancelling a parent edit with a pending manual draft leaves the host untouched');checks+=3;
  await openShots().click();
  for(let i=1;i<=5;i++) {
    await page.locator('[data-hier-manual-name]').fill(`e201s${String(i).padStart(3,'0')}c001__`);
    if(i===1)await page.locator('[data-hier-slot]').selectOption(slot);
    await page.locator('[data-hier-add]').click();
    assert.equal(await page.locator('[data-hier-member]').count(),i);
  }
  const ids=await page.locator('[data-hier-member]').evaluateAll(nodes=>nodes.map(node=>node.getAttribute('data-hier-member')));
  assert.equal(await page.locator('[data-hier-parent]').count(),5);
  // Build the real draft through the same selectors the user operates. No
  // programmatic parent_id injection may stand in for the missing UI path.
  const memberKey=index=>'manual:'+ids[index];
  await page.locator(`[data-hier-parent="${ids[1]}"]`).selectOption(memberKey(0));
  assert.equal(await page.locator(`[data-hier-parent] option[value="${memberKey(1)}"]`).count(),0);
  await page.locator(`[data-hier-parent="${ids[2]}"]`).selectOption(memberKey(0));
  await page.locator(`[data-hier-parent="${ids[4]}"]`).selectOption(memberKey(3));
  assert.equal(await page.locator('.hier-child').count(),3);
  assert.match(await page.locator('[data-shot-hierarchy-dialog] footer > span').innerText(),/2개 대표 · 3개 하위/);
  assert.equal(await page.locator('[data-hier-member]:visible').count(),5);
  for(const i of [0,3])assert.ok(await page.locator(`[data-hier-parent="${ids[i]}"]`).isDisabled(),'A parent must release its children first');
  for(const i of [1,2,4])assert.equal(await page.locator(`[data-hier-parent] option[value="${memberKey(i)}"]`).count(),0,'No child appears in any parent selector');
  const childOptions=await page.locator(`[data-hier-parent="${ids[1]}"] option`).evaluateAll(nodes=>nodes.map(node=>node.value));
  assert.deepEqual(childOptions,['',memberKey(0),memberKey(3)],'A child may be released or assigned directly to either root');
  assert.deepEqual(await page.locator('[data-hier-name-preview] .hier-output').allTextContents(),[0,3].map(i=>result.shot_routing.shots[i].name));
  checks+=13;
  assert.equal(await page.locator('[data-hier-member] .hier-output').count(),0);
  const report=process.env.HMB_HIERARCHY_REPORT_DIR;
  if(report){fs.mkdirSync(report,{recursive:true});await page.screenshot({path:path.join(report,'hierarchy-desktop-synthetic.png')});}
  await page.evaluate(()=>{window.syncEcho=true;});
  await page.locator('[data-hier-confirm]').click();
  assert.equal(await modal.count(),0,'The first setup does not reassign existing shots');
  await page.waitForFunction(()=>window.writes.length===1);
  assert.deepEqual(await page.evaluate(()=>{const latest=document.getElementById('widget').__hmbImageAssetLatestState;return {scan:latest.scan_revision,manifest:latest.manifest_signature,hostScan:window.host.scan_revision};}),
    {scan:17,manifest:'canonical-sync-scan',hostScan:17},'Synchronous host canonical metadata survives optimistic commit completion');
  await page.evaluate(()=>{window.syncEcho=false;});checks++;
  const saved=await page.evaluate(()=>JSON.stringify(window.host));
  const committed=JSON.parse(saved).shot_hierarchy.members;
  assert.deepEqual(committed.map(row=>row.parent_id),[null,memberKey(0),memberKey(0),null,memberKey(3)],'Sibling identities persist without nested groups');
  assert.equal(committed[0].gp_shot_uuid,slot,'Binding an existing first slot retains its UUID');
  assert.equal(new Set(committed.map(row=>row.gp_shot_uuid)).size,5,'Grouping keeps five independent slots');checks+=3;
  const names=JSON.parse(saved).shot_routing.shots.map(row=>row.name);
  assert.deepEqual(names,result.shot_routing.shots.map(row=>row.name));
  assert.equal(await page.locator('[data-shot-delete],[data-shot-rename],[data-shot-rename-input]').count(),0);
  assert.deepEqual(await page.locator('[data-shot-add]').allTextContents(),['± Shot']);
  await page.evaluate(value=>window.openGraph(JSON.parse(value)),saved);
  assert.deepEqual(await page.locator('[data-shot-name]').allTextContents(),names);
  // Grouped parents display A+B. The manager edits only the source A.
  await openShots().click();assert.equal(await page.locator('[data-hier-member]').count(),5);
  const writesBeforeBlur=await page.evaluate(()=>window.writes.length);
  const firstName=page.locator('[data-hier-name]').first();
  assert.equal(await firstName.inputValue(),'e201s001c001__');
  await firstName.focus();await firstName.blur();
  assert.equal(await page.evaluate(()=>window.writes.length),writesBeforeBlur);
  assert.deepEqual(await page.locator('[data-shot-name]').allTextContents(),names);checks+=3;
  assert.equal(await page.locator('.hier-child').count(),3,'Existing grouped save retains all child relationships');
  assert.equal(await page.locator(`[data-hier-parent="${ids[1]}"]`).inputValue(),memberKey(0));
  assert.equal(await page.locator(`[data-hier-parent="${ids[2]}"]`).inputValue(),memberKey(0));
  assert.equal(await page.locator(`[data-hier-remove="${ids[0]}"]`).isDisabled(),true,'A representative cannot be detached while its children remain');checks+=2;
  // A background catalog/selection revision preserves the same authored
  // hierarchy and permits unchanged confirmation without a redundant write.
  await page.evaluate(()=>{window.host.scan_revision++;window.controller.update(window.props());});
  assert.equal(await page.locator('[data-shot-hierarchy-dialog]').evaluate(node=>node.open),true);
  await page.evaluate(()=>{window.host.shot_routing.generation++;window.controller.update(window.props());});
  await page.locator('[data-hier-confirm]').click();
  assert.equal(await page.locator('[data-shot-hierarchy-dialog]').count(),0);
  assert.equal(await page.evaluate(()=>window.writes.length),1);
  // A real concurrent authored edit still refuses the stale dialog.
  await openShots().click();
  await page.evaluate(()=>{
    const binding=structuredClone(window.host.shot_hierarchy);binding.revision++;
    const parsed=window.w.hmbHierarchyParseName('e201s099c001__');
    Object.assign(binding.members[0],{source_name:parsed.source_name,canonical_name:parsed.canonical_name});
    window.host=window.w.hmbApplyShotHierarchyEdit(window.host,{schema:'hmb-shot-hierarchy-edit',version:1,
      expected_generation:window.host.shot_routing.generation,expected_binding_revision:window.host.shot_hierarchy.revision,
      binding,removed_member_ids:[]});
    window.controller.update(window.props());
  });
  await page.locator('[data-hier-confirm]').click();
  assert.match(await page.locator('[data-hier-message]').innerText(),/변경/);
  assert.equal(await page.evaluate(()=>window.writes.length),1);
  await page.keyboard.press('Escape');
  await page.evaluate(value=>window.openGraph(JSON.parse(value)),saved);
  // The original composition stays together at the narrow opening scale.
  await page.setViewportSize({width:600,height:850});await openShots().click();
  const bounds=await page.locator('[data-shot-hierarchy-dialog]').boundingBox();
  assert.ok(bounds.x>=0&&bounds.x+bounds.width<=601&&bounds.height<=850);
  assert.ok(Math.abs(bounds.width-564)<1&&Math.abs(bounds.height-384.648)<1,'Narrow modal preserves the 1000 x 682 aspect ratio');checks++;
  if(report)await page.screenshot({path:path.join(report,'hierarchy-narrow-synthetic.png')});
  await page.keyboard.press('Escape');
  // A rejected authority leaves the draft available and the saved slots intact.
  await page.evaluate(()=>{window.fail=true;});await openShots().click();
  assert.ok(await page.locator(`[data-hier-children="${ids[0]}"]`).evaluate(group=>group.open));
  await page.locator(`[data-hier-remove="${ids[2]}"]`).click();
  await showPreview();await acceptPreview();
  assert.match(await page.locator('[data-hier-message]').innerText(),/저장하지 못했습니다/);
  assert.equal(await page.locator('[data-hier-member]').count(),4);
  assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),saved);
  assert.deepEqual(await page.locator('[data-shot-name]').allTextContents(),names);
  assert.equal(await page.evaluate(()=>window.writes.length),1);
  const cancelButtons=page.locator('[data-shot-hierarchy-dialog] [data-hier-cancel]');
  const disabledCancels=()=>cancelButtons.evaluateAll(buttons=>buttons.map(button=>button.disabled));
  assert.deepEqual(await disabledCancels(),[false,false],'Rejection must release both the retained X and footer Cancel');
  // Retry the same draft, then expire just that submission without waiting 30 seconds.
  await showPreview();
  await modal.locator('[data-redistribute-yes]').evaluate(button=>{
    const schedule=window.setTimeout;
    window.setTimeout=(callback,delay,...args)=>{
      const timer=schedule(callback,delay,...args);
      if(delay===30000)window.expireSubmission=()=>{clearTimeout(timer);callback(...args);};
      return timer;
    };
    try{button.click();}finally{window.setTimeout=schedule;}
  });
  assert.deepEqual(await disabledCancels(),[true,true],'Both exit actions stay locked during submission');
  await page.evaluate(()=>{window.expireSubmission();delete window.expireSubmission;});
  await modal.waitFor({state:'detached'});
  assert.match(await page.locator('[data-hier-message]').innerText(),/재분배 완료 응답/);
  assert.deepEqual(await disabledCancels(),[false,false],'A timeout must unlock both exits');
  await cancelButtons.first().click();
  assert.equal(await page.locator('[data-shot-hierarchy-dialog]').count(),0);
  assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),saved);
  checks+=6;
  await page.evaluate(value=>{window.fail=false;window.openGraph(JSON.parse(value));},saved);
  await openShots().click();
  await page.locator('[data-hier-name]').first().fill('e201s001c002__');
  const countBeforeConfirm=await page.evaluate(()=>window.writes.length);
  await showPreview();await acceptPreview();
  await page.waitForFunction(count=>window.writes.length===count+1,countBeforeConfirm);
  assert.equal(await page.locator('[data-shot-hierarchy-dialog]').count(),0,'Acknowledgement closes the manager');
  assert.equal(await page.locator('[data-shot-name]').first().innerText(),'e201_s001c002-s002c001-s003c001__');
  const renamedSaved=await page.evaluate(()=>JSON.stringify(window.host));
  await page.evaluate(value=>window.openGraph(JSON.parse(value)),renamedSaved);
  assert.equal(await page.locator('[data-shot-name]').first().innerText(),'e201_s001c002-s002c001-s003c001__');
  for(const [original,repaired] of [[legacy,rows],[longLegacy,longRepaired]]){
    await page.evaluate(value=>window.openGraph(value),original);
    const beforeRepair=await page.evaluate(()=>JSON.stringify(window.host));
    const expected=w.hmbHierarchyDerivedNames({members:repaired});
    await openShots().click();
    assert.match(await page.locator('[data-hier-message]').innerText(),original===longLegacy?/이름.*독립 대표/:/최상위 대표/);
    assert.equal(await page.locator(`[data-hier-parent="${repaired[2].manual_uuid}"]`).inputValue(),repaired[2].parent_id||'');
    assert.deepEqual(await page.locator('[data-hier-name-preview] .hier-output').allTextContents(),
      repaired.filter(row=>!row.parent_id).map(row=>expected[row.gp_shot_uuid]),'The repair preview preserves every full name');
    assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),beforeRepair,'Opening does not persist a repair');
    await page.keyboard.press('Escape');
    assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),beforeRepair,'Cancelling preserves the exact old save');
    await openShots().click();
    await showPreview();await acceptPreview();
    await page.waitForFunction(id=>window.host.shot_hierarchy.members[2].parent_id===id,repaired[2].parent_id);
    assert.deepEqual(await page.evaluate(()=>window.host.shot_hierarchy.members),repaired,'Explicitly confirming repairs only the nested relations');
    assert.deepEqual(await page.evaluate(()=>window.host.shot_routing.shots.map(r=>r.name)),repaired.map(row=>expected[row.gp_shot_uuid]));checks+=7;
  }
  // A saved, full manager with five independent shots and distinct inputs.
  await page.setViewportSize({width:1200,height:1000});
  const independent=rows.map(row=>({...row,parent_id:null}));
  const five=w.hmbApplyShotHierarchyEdit(initial,request(initial,independent));
  const originals=five.shot_routing.shots;
  five.shot_routing.active_shot_uuid=originals[3].shot_uuid;
  five.assets=originals.map(row=>{
    const uid='image-'+row.number;
    row.selected_source_uids=[uid];row.revision+=row.number;
    return {source_uid:uid,asset_id:uid,asset_library_id:uid,image_name:uid,selected:true,selection_order:row.number};
  });
  const removeShot=number=>page.locator(`[data-hier-remove="${independent[number-1].manual_uuid}"]`).click();
  // Drag the number itself with real pointer capture. Target the boundary
  // between two rows, independent of the manager's viewport scale.
  const handles=page.locator('[data-hier-selected-scroll] b[data-hier-reorder]');
  const draftOrder=()=>handles.evaluateAll(nodes=>nodes.map(node=>node.dataset.hierReorder));
  const frameStyles=()=>handles.evaluateAll(nodes=>nodes.map(node=>({
    top:node.getBoundingClientRect().top,number:node.textContent.slice(0,2),
    ink:getComputedStyle(node).color,border:getComputedStyle(node.closest('article')).borderTopColor,
  })));
  const slotColors=['rgb(244, 114, 182)','rgb(59, 130, 246)','rgb(16, 185, 129)','rgb(139, 92, 246)','rgb(234, 179, 8)'];
  const checkColors=async()=>{
    const data=await frameStyles();
    assert.deepEqual(data.map(r=>r.ink),slotColors.slice(0,data.length));
    assert.deepEqual(data.map(r=>r.border),slotColors.slice(0,data.length));
    checks+=2;
  };
  const slotOrder=(...numbers)=>numbers.map(n=>originals[n-1].shot_uuid);
  const moveShot=async(number,between,abort='')=>{
    const initialFrames=await frameStyles();
    const source=await page.locator(`b[data-hier-reorder="${originals[number-1].shot_uuid}"]`).boundingBox();
    const cards=page.locator('[data-hier-member]');
    const above=await cards.nth(between-1).boundingBox(),below=await cards.nth(between).boundingBox();
    const x=source.x+source.width/2,y=(above.y+above.height+below.y)/2;
    await page.mouse.move(x,source.y+source.height/2);
    await page.mouse.down();
    try {
      await page.mouse.move(x,y,{steps:12});
      if(abort){
        const gap=page.locator('[data-hier-selected-scroll] .hier-drop-space');
        assert.ok(await gap.isVisible(),'Show a gap between 01 and 02 before releasing 04');
        await page.waitForFunction(top=>document.querySelectorAll('[data-hier-member] .hier-name-tools')[1].getBoundingClientRect().top>top+12,below.y);
        const lifted=await page.locator('.hier-lift .hier-name-tools').boundingBox();
        assert.ok(lifted.y>=below.y && lifted.y+lifted.height<=below.y+below.height,
          'The dragged controls sit within the gap, clear of adjacent names');
        checks++;
        assert.deepEqual(await draftOrder(),originalOrder,'Neighbour motion is a preview until pointer release');
      }
      assert.deepEqual(await frameStyles(),initialFrames,'Only controls move. Keep number, top, border and label colour fixed throughout drag.');
      checks++;
      if(abort==='outside')await page.mouse.move(8,8,{steps:5});
      if(abort==='escape')await page.keyboard.press('Escape');
    } finally {await page.mouse.up();}
    assert.equal(await page.locator('.hier-drop-space,.hier-lift,.hier-slide').count(),0);
    await checkColors();
  };
  await page.evaluate(value=>window.openGraph(value),five);
  const originalOrder=slotOrder(1,2,3,4,5),up=slotOrder(1,4,2,3,5);
  const beforeDrag=await page.evaluate(()=>[JSON.stringify(window.host),window.confirms.length,window.writes.length]);
  await openShots().click();
  assert.deepEqual(await draftOrder(),originalOrder);
  await checkColors();
  for(const abort of ['escape','outside']){
    await moveShot(4,1,abort);
    assert.deepEqual(await draftOrder(),originalOrder,'An aborted drag keeps the manager and its prior draft');
  }
  await moveShot(4,1);
  assert.deepEqual(await draftOrder(),up);
  assert.deepEqual(await handles.allTextContents(),[1,2,3,4,5].map(n=>'0'+n+' · 대표'));
  await moveShot(4,4);
  assert.deepEqual(await draftOrder(),originalOrder,'Moving down inserts after the target row');
  await moveShot(4,1);await showPreview();
  assert.match(await modal.locator('p').innerText(),/04 → 02/);
  await modal.locator('[data-redistribute-no]').click();
  assert.deepEqual(await draftOrder(),up,'Cancelling the warning preserves the reordered draft');
  await page.locator('footer [data-hier-cancel]').click();
  assert.deepEqual(await page.evaluate(()=>[JSON.stringify(window.host),window.confirms.length,window.writes.length]),beforeDrag);
  await openShots().click();
  assert.deepEqual(await draftOrder(),originalOrder,'Cancelling the manager restores the saved order');
  await moveShot(4,1);await showPreview();await acceptPreview();
  const dragged=await page.evaluate(()=>({host:window.host,edit:window.confirms.at(-1).hierarchy_request}));
  assert.deepEqual(dragged.edit.ordered_shot_uuids,up);
  assert.deepEqual(dragged.edit.removed_shot_uuids,[]);
  for(const invalid of [up.slice(1),[up[1],...up.slice(1)],[randomUUID(),...up.slice(1)]]){
    assert.throws(()=>w.hmbApplyShotHierarchyEdit(five,{...dragged.edit,ordered_shot_uuids:invalid}),/샷 순서/);
  }
  assert.throws(()=>w.hmbApplyShotHierarchyEdit(dragged.host,dragged.edit),/변경/,'An earlier order cannot replace a newer one');
  assert.deepEqual(dragged.host.shot_routing.shots.map(s=>s.shot_uuid),up);
  assert.equal(dragged.host.shot_routing.active_shot_uuid,originals[3].shot_uuid);
  assert.deepEqual(dragged.host.shot_routing.shots.map(s=>s.selected_source_uids),[1,4,2,3,5].map(n=>['image-'+n]));
  assert.deepEqual(await page.locator('[data-shot-name]').allTextContents(),[1,4,2,3,5].map(n=>originals[n-1].name));
  assert.deepEqual(await page.locator('[data-shot-panel]').evaluateAll(nodes=>nodes.map(n=>n.style.getPropertyValue('--shot-accent').trim().toUpperCase())),
    ['#F472B6','#3B82F6','#10B981','#8B5CF6','#EAB308']);
  checks++;
  await page.evaluate(value=>window.openGraph(value),dragged.host);
  await openShots().click();assert.deepEqual(await draftOrder(),up);
  await checkColors();
  // Delete 03, fill the free space and move 01 between 05 and the new row.
  await removeShot(3);
  await page.locator('[data-hier-manual-name]').fill('e201s006c001__');
  await page.locator('[data-hier-add]').click();
  const newId=(await draftOrder()).at(-1);
  assert.ok(newId&&!originalOrder.includes(newId));
  await moveShot(1,4);
  const combined=[...slotOrder(4,2,5,1),newId];
  assert.deepEqual(await draftOrder(),combined);
  await showPreview();await acceptPreview();
  const mixedOrder=await page.evaluate(()=>({shots:window.host.shot_routing.shots,edit:window.confirms.at(-1).hierarchy_request}));
  assert.deepEqual(mixedOrder.edit.removed_shot_uuids,slotOrder(3));
  assert.deepEqual(mixedOrder.edit.ordered_shot_uuids,combined);
  assert.deepEqual(mixedOrder.shots.map(s=>s.shot_uuid),combined);
  assert.deepEqual(mixedOrder.shots.map(s=>s.number),[1,2,3,4,5]);
  assert.deepEqual(mixedOrder.shots.at(-1).selected_source_uids,[]);
  checks+=28;
  for(const removed of [[3,5],[3]]){
    const survivors=originals.filter(row=>!removed.includes(row.number));
    await page.evaluate(value=>window.openGraph(value),five);
    const before=await page.evaluate(()=>JSON.stringify(window.host));
    const offered=await page.evaluate(()=>window.confirms.length);
    await openShots().click();
    for(const number of removed)await removeShot(number);
    await checkColors();
    assert.deepEqual(await page.locator('[data-hier-member] .hier-row-head b').allTextContents(),
      survivors.map((_,i)=>'0'+(i+1)+' · 대표'));
    assert.equal(await page.locator('[data-hier-slot]').inputValue(),'new','Removal immediately frees capacity');
    await showPreview();
    const details=await modal.locator('p').innerText();
    assert.match(details,/03 삭제/);assert.match(details,/04 → 03/);
    assert.match(details,removed.includes(5)?/05 삭제/:/05 → 04/);
    await modal.locator('[data-redistribute-no]').click();
    assert.equal(await page.locator('[data-hier-member]').count(),survivors.length);
    assert.equal(await page.evaluate(()=>JSON.stringify(window.host)),before);
    assert.equal(await page.evaluate(()=>window.confirms.length),offered);
    await showPreview();await acceptPreview(true);
    const edit=await page.evaluate(()=>window.confirms.at(-1).hierarchy_request);
    assert.deepEqual(edit.removed_shot_uuids,removed.map(n=>originals[n-1].shot_uuid));
    assert.deepEqual(edit.removed_shot_revisions,Object.fromEntries(removed.map(n=>[originals[n-1].shot_uuid,originals[n-1].revision])));
    const accepted=await page.evaluate(()=>window.host);
    const route=accepted.shot_routing;
    assert.deepEqual(route.shots.map(s=>s.number),survivors.map((_,i)=>i+1));
    assert.deepEqual(route.shots.map(s=>s.shot_uuid),survivors.map(s=>s.shot_uuid));
    assert.deepEqual(route.shots.map(s=>s.selected_source_uids),survivors.map(s=>s.selected_source_uids));
    assert.equal(route.active_shot_uuid,originals[3].shot_uuid);
    assert.deepEqual(await page.locator('[data-shot-name]').allTextContents(),survivors.map(s=>s.name));
    assert.equal(accepted.assets.length,5,'Removing a shot must not remove an image from the library');
    assert.deepEqual(accepted.assets.filter(asset=>asset.selected).map(a=>a.source_uid),survivors.flatMap(s=>s.selected_source_uids));
    // Restore the persisted result before adding the same names again. The
    // available slots through 05 are new owners, with no inherited media.
    await page.evaluate(value=>window.openGraph(value),accepted);
    await openShots().click();
    for(const number of removed){
      await page.locator('[data-hier-manual-name]').fill(originals[number-1].name);
      await page.locator('[data-hier-add]').click();
    }
    await confirm.click();
    await page.waitForFunction(()=>window.host.shot_routing.shots.length===5);
    const refilled=await page.evaluate(()=>window.host.shot_routing.shots);
    assert.deepEqual(refilled.slice(0,survivors.length),route.shots);
    assert.deepEqual(refilled.slice(survivors.length).map(s=>s.name),removed.map(n=>originals[n-1].name));
    for(const added of refilled.slice(survivors.length)){
      assert.ok(!originals.some(s=>s.shot_uuid===added.shot_uuid));
      assert.deepEqual(added.selected_source_uids,[]);
    }
    assert.equal(await page.evaluate(()=>window.confirms.length),offered+1,'Adding new slots alone keeps the v1 path');
    checks+=21;
  }
  // Saved 04 moved to 03. A delayed pre-edit page or wrapped status must
  // neither restore an obsolete lock nor release a newly started render.
  await page.evaluate(value=>{window.openGraph(value);window.beforeEdit=structuredClone(window.host);},five);
  await openShots().click();await removeShot(3);await showPreview();await acceptPreview();
  const deliver=async(kind,locked,revision,old=false)=>page.evaluate(({kind,locked,revision,old})=>{
    const base=old?window.beforeEdit:window.host;
    const channel_uuid=base.shot_routing.channel_uuid;
    const scope={channel_uuid,shot_uuid:window.beforeEdit.shot_routing.shots[3].shot_uuid};
    const fields={shot_edit_locks:locked?[scope]:[],verified_shots:locked?[]:[scope],shot_status_revision:revision};
    const snapshot={...base,...fields};
    const packet=kind==='page'?snapshot:{schema:'hmb-image-shot-status',widget_runtime_lease:base.widget_runtime_lease,
      channel_uuid,...fields,...(kind==='wrapped'?{document:snapshot}:{})};
    window.controller.update({...window.props(),value:JSON.stringify(packet)});
  },{kind,locked,revision,old});
  const expectStatus=async(locked,checked)=>{
    const panel=page.locator('[data-shot-panel]').nth(2);
    assert.equal(await panel.getAttribute('data-shot-uuid'),originals[3].shot_uuid);
    assert.equal(await panel.locator('[data-shot-lock]').count(),Number(locked));
    assert.equal(await panel.locator('[data-hmb-shot-check="true"]').count(),Number(checked));
    checks+=3;
  };
  for(const kind of ['page','wrapped']){
    await deliver(kind,true,undefined,true);await expectStatus(false,false);
  }
  await deliver('status',true);await expectStatus(true,false);
  await deliver('status',false);await expectStatus(false,true);
  await deliver('page',true,1);await expectStatus(true,false);
  await deliver('status',false,2);await expectStatus(false,true);
  for(const kind of ['page','wrapped','status']){
    await deliver(kind,true,1);await expectStatus(false,true);
  }
  // The render starts after the user has already opened the confirmation.
  await openShots().click();await removeShot(4);await showPreview();
  const sent=await page.evaluate(()=>window.confirms.length);
  await deliver('wrapped',true,3);await expectStatus(true,false);
  for(const kind of ['page','wrapped','status']){
    await deliver(kind,false,2);await expectStatus(true,false);
  }
  await modal.locator('[data-redistribute-yes]').click();
  assert.match(await page.locator('[data-hier-message]').innerText(),/수정불가/);
  assert.equal(await page.evaluate(()=>window.confirms.length),sent);
  checks+=2;
  await deliver('page',false,4);await expectStatus(false,true);
  await showPreview();
  await modal.locator('[data-redistribute-no]').click();await page.keyboard.press('Escape');
  // A reopened live node owns a fresh counter even with the same shot IDs.
  await page.evaluate(()=>window.openGraph({...window.host,widget_runtime_lease:crypto.randomUUID()}));
  await deliver('status',true,1);await expectStatus(true,false);
  await deliver('wrapped',false,7,true);await expectStatus(true,false);
  await deliver('status',false,2);await expectStatus(false,true);
  // A bound slot stays occupied even on release. An unbound slot follows
  // render changes immediately without dropping the current draft.
  await openShots().click();
  const slotUnavailable=()=>page.locator(`[data-hier-slot] option[value="${originals[3].shot_uuid}"]`).evaluate(option=>option.disabled);
  await deliver('status',true,3);await deliver('status',false,4);
  assert.equal(await slotUnavailable(),true);
  await page.keyboard.press('Escape');
  await page.evaluate(value=>window.openGraph({...value,shot_hierarchy:{}}),five);
  await deliver('status',true,1);await openShots().click();
  assert.equal(await slotUnavailable(),true);
  await deliver('status',false,2);assert.equal(await slotUnavailable(),false);
  await page.locator('[data-hier-slot]').selectOption(originals[3].shot_uuid);
  await page.locator('[data-hier-manual-name]').fill('Pending name');
  await deliver('status',true,3);assert.equal(await slotUnavailable(),true);
  await deliver('status',false,2);assert.equal(await slotUnavailable(),true);
  await deliver('status',false,4);assert.equal(await slotUnavailable(),false);
  assert.equal(await page.locator('[data-hier-slot]').inputValue(),originals[3].shot_uuid);
  assert.equal(await page.locator('[data-hier-manual-name]').inputValue(),'Pending name');
  await page.keyboard.press('Escape');checks+=8;
  // Protect the final owner even if a stale click bypasses the disabled UI.
  await page.evaluate(value=>window.openGraph(value),five);
  await openShots().click();
  for(const number of [1,2,3,5])await removeShot(number);
  const finalButton=page.locator('[data-hier-remove]');
  assert.ok(await finalButton.isDisabled());
  await finalButton.evaluate(button=>button.dispatchEvent(new MouseEvent('click',{bubbles:true})));
  assert.match(await page.locator('[data-hier-message]').innerText(),/마지막 샷/);
  assert.equal(await page.locator('[data-hier-member]').count(),1);
  await page.keyboard.press('Escape');
  assert.deepEqual(await page.evaluate(()=>window.host.shot_routing.shots),originals);
  checks+=4;
  // A pre-hierarchy save may have only native slots and no project yet.
  // Removing one must reach the same bridge even with no CGT binding.
  const unbound={...five,project_root:'',project_uid:'',project_id:'',shot_hierarchy:{}};
  await page.evaluate(value=>window.openGraph(value),unbound);
  await openShots().click();
  assert.equal(await page.locator('[data-hier-unbound]').count(),5);
  await page.locator(`[data-hier-unbound="${originals[2].shot_uuid}"] [data-hier-remove]`).click();
  await showPreview();await acceptPreview();
  const standalone=await page.evaluate(()=>({request:window.confirms.at(-1),shots:window.host.shot_routing.shots}));
  assert.equal(standalone.request.project_identity,'');
  assert.deepEqual(standalone.request.hierarchy_request.removed_member_ids,[]);
  assert.deepEqual(standalone.shots.map(row=>row.shot_uuid),originals.filter(row=>row.number!==3).map(row=>row.shot_uuid));
  checks+=4;
  for (const compact of [false,true]) {
    const locked=structuredClone(initial);
    const identity={channel_uuid:locked.shot_routing.channel_uuid,shot_uuid:slot};
    locked.shot_edit_locks=[identity]; locked.verified_shots=[identity];
    await page.evaluate(({locked,compact})=>{
      window.controller?.cleanup();window.bridgeController?.cleanup();
      window.host=window.w.hmbNormalizeImageAssetState(locked);
      const container=document.getElementById("widget");
      window.controller=window.w.default(container,{...window.props(),value:JSON.stringify({
        schema:"hmb-image-shot-status",widget_runtime_lease:locked.widget_runtime_lease,
        channel_uuid:locked.shot_routing.channel_uuid,shot_edit_locks:locked.shot_edit_locks,
        verified_shots:locked.verified_shots,document:window.host
      })});
      window.w.hmbSetImageAssetLibraryCompact(container,compact,{geometry:false});
    },{locked,compact});
    const add=page.locator(compact?'[data-compact-shot-add]':'[data-shot-add]');
    const row=page.locator(compact?'[data-compact-shot-row]':'[data-shot-panel]');
    assert.equal(await row.first().locator('[data-shot-lock]').count(),1);
    assert.equal(await row.first().locator('[data-hmb-shot-check="true"]').count(),1);
    for(let number=2;number<=5;number++){
      await add.click();
      assert.equal(await page.locator(`[data-hier-slot] option[value="${slot}"]`).evaluate(el=>el.disabled),true);
      await page.locator('[data-hier-manual-name]').fill('Parallel '+number);
      await page.locator('[data-hier-add]').click();
      await page.locator('[data-hier-confirm]').click();
      await page.waitForFunction(n=>window.host.shot_routing.shots.length===n,number);
      assert.deepEqual(await page.evaluate(()=>window.host.shot_routing.shots[0]),locked.shot_routing.shots[0]);
    }
    await add.click(); await page.locator('[data-hier-manual-name]').fill('Overflow');
    await page.locator('[data-hier-add]').click();assert.match(await page.locator('[data-hier-message]').innerText(),/5개/);
    await page.keyboard.press('Escape');
    const second=row.nth(1).locator(compact?'[data-compact-shot-tab]':'[data-shot-tab]');
    await second.click();
    const actual=await page.evaluate(()=>{const r=document.getElementById('widget').__hmbImageAssetLatestState.shot_routing;
      return [r.active_shot_uuid,r.shots[1].shot_uuid];});
    assert.equal(actual[0],actual[1],'Unlock Shot 2 selection while Shot 1 renders');
    checks+=12;
  }
  assert.deepEqual(errors,[]);checks+=21;
} finally {await browser?.close();await new Promise(resolve=>server.close(resolve));}
console.log(JSON.stringify({status:'PASS',checks,product_browser:true,independent_slots:5,cgt_requests:0,paid_requests:0}));
