import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import {createRequire} from "node:module";
const require=createRequire(import.meta.url);
let playwright;try{playwright=require("playwright");}catch{playwright=require(path.join(os.homedir(),".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright"));}
const source=fs.readFileSync(process.env.HMB_MODE_TEST_LIBRARY_ROOT
 ? path.join(process.env.HMB_MODE_TEST_LIBRARY_ROOT,"widgets","HMBPromptLibraryScopedBindingWidget.js")
 : new URL("../../widgets/HMBPromptLibraryScopedBindingWidget.js",import.meta.url),"utf8");
const channel="11111111-1111-4111-8111-111111111111";
const shots=Array.from({length:5},(_,i)=>({channel_uuid:channel,shot_uuid:`22222222-2222-4222-8222-${String(i+1).padStart(12,"0")}`,number:i+1,name:`asset_${i+1}`,selected_source_uids:[]}));
const row=(uid,label,main="Character",sub="Full Appearance")=>({slot:1,present:true,label,asset_source_uid:uid,asset_library_id:uid,asset_source_kind:"project",asset_managed:true,asset_verified:true,image_main_type:main,image_sub_type:sub,owner:label,color_picks:[uid.includes("background")?"Green":"Red"],binding_video_slots:[1]});
const fixture={multi_shot_enabled:true,shot:shots[0],images:[row("project:hero","Hero")],videos:[{slot:1,label:"Mask",present:true,manual:true}],source_sync_revision:1,ui_edit_revision:0,
 image_asset:{enabled:true,project_id:"superwings12",selected_assets:1,order_managed:true,ordered_source_uids:["project:hero"],shot_catalog:shots,shot_catalog_routing:{publisher_instance_uuid:channel,channel_uuid:channel,generation:1,metadata_sha256:"a".repeat(64)}}};
const html=`<!doctype html><meta charset="utf-8"><main class="react-flow"><div class="react-flow__node" data-id="Asset"><div id="asset-widget"></div></div><div class="react-flow__edge" aria-label="Edge from Asset to Prompt" data-id="xy-edge__AssetSHOT_ASSET_OUT-PromptSHOT_ASSET_IN"></div><div id="shell" class="react-flow__node" data-id="Prompt" style="width:980px;height:620px"><div style="height:96px">Native header</div><div id="host"></div></div></main><script type="module">
import mount,* as widget from '/widget.js';window.widget=widget;window.latest=widget.normalizeState(${JSON.stringify(fixture)});window.writes=0;
if(location.search==='?empty'){
 window.latest.images=[{}];
 Object.assign(window.latest.image_asset,{selected_assets:0,verified_assets:0,ordered_source_uids:[]});
 window.latest=widget.normalizeState(window.latest);
}
window.props=value=>({value:JSON.stringify(value),disabled:false,onChange(next){
 const request=JSON.parse(next);
 window.writes++;
 if(request.schema==="hmb-prompt-image-link-dismiss-v1"){
   window.lastNoticeDismissal=request;
   const state=structuredClone(window.latest);
   state.source_sync_revision++;
   state.image_link_notices=(state.image_link_notices||[]).filter(item=>item.uid!==request.uid);
   window.accept(state);
   return;
 }
 window.latest=request;window.controller.update(window.props(window.latest));
}});
window.controller=mount(document.getElementById('host'),window.props(window.latest));window.ready=true;
window.accept=raw=>{window.latest=widget.normalizeState(raw);window.controller.update(window.props(window.latest));};
window.preview=(revision,rows,cancelled=false,source_generation)=>{
 const detail={schema:'hmb-shot-media-selection-preview-v1',kind:'image_asset',scope:'shot',
   publisher_instance_uuid:window.latest.shot.channel_uuid,channel_uuid:window.latest.shot.channel_uuid,
   shot_uuid:window.latest.shot.shot_uuid,revision,rows,cancelled,source_generation};
 document.getElementById('asset-widget').dispatchEvent(new CustomEvent(detail.schema,{detail,bubbles:true,composed:true}));
};
window.sourceUpdate=(images,advance=1)=>{
 const state=structuredClone(window.latest);
 state.source_sync_revision+=advance;
 state.image_asset.shot_catalog_routing.generation+=advance;
 state.image_asset.shot_catalog_routing.metadata_sha256=String(state.source_sync_revision).padStart(64,'a');
 state.images=images;
 Object.assign(state.image_asset,{enabled:true,order_managed:true,selected_assets:images.length,verified_assets:images.length,
   ordered_source_uids:images.map(item=>item.asset_source_uid)});
 state.shot.selected_source_uids=[...state.image_asset.ordered_source_uids];
 return state;
};
</script>`;
const server=http.createServer((req,res)=>{res.setHeader("Content-Type",req.url==="/widget.js"?"text/javascript; charset=utf-8":"text/html; charset=utf-8");res.end(req.url==="/widget.js"?source:html);});
await listenBrowserSafeLoopback(server);
const browser=await playwright.chromium.launch({executablePath:process.env.HMB_PROMPT_TEST_BROWSER||"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",headless:true});
let external=0;const failures=[];
try{
 const page=await browser.newPage({viewport:{width:1900,height:1700},hasTouch:true});page.setDefaultTimeout(5000);
 await page.route("**/*",route=>{if(new URL(route.request().url()).hostname!=="127.0.0.1"){external++;return route.abort();}return route.continue();});
 // CI browser/document startup has a separate budget; UI actions stay at 5s.
 page.on('pageerror',error=>failures.push(error.message));await page.goto(`http://127.0.0.1:${server.address().port}`,{timeout:30000});await page.waitForFunction(()=>window.ready,null,{timeout:30000});
 const labels=()=>page.locator('.source-row.image .source-label-input').evaluateAll(inputs=>inputs.map(input=>input.value));
 const waitForLabels=async(expected)=>{
  await page.waitForFunction(names=>{
   const inputs=document.querySelectorAll('.source-row.image .source-label-input');
   return !document.getElementById('host').__hmbPromptLibrarySourcePropsApply
     && !document.querySelector('[data-hmb-image-selection-pending]') && inputs.length===names.length && names.every((name,i)=>inputs[i].value===name);
  },expected);
 };
 const accepted=async(images,{deferDelivery=false}={})=>{
  await page.evaluate(({images,deferDelivery})=>{
   const next=window.sourceUpdate(images);
   if (!deferDelivery) { window.accept(next); return; }
   // Model a busy host delivering its authoritative envelope after several paints.
   let remaining=4;
   const deliver=()=>{ if (--remaining>0) requestAnimationFrame(deliver); else window.accept(next); };
   requestAnimationFrame(deliver);
  },{images,deferDelivery});
  await waitForLabels(images.map(image=>image.label));
 };
 assert.deepEqual(await labels(),['Hero']);
 // Keep the current UUID/editor while real source rows are added, deselected,
 // reordered and changed. The original bug discarded staged group sections.
 const editor=await page.evaluate(()=>{window.originalEditor=document.querySelector('.center');return true;});assert.equal(editor,true);
 const expected=[row('project:hero','Hero'),row('project:background','Background','Environment / Background','Main Background')];
 await accepted(expected);
 assert.deepEqual(await labels(),['Hero','Background'],'New selected assets must repaint the existing manager body.');
 const visibleLabels=()=>page.locator('.source-row.image .source-label-input:visible').evaluateAll(inputs=>inputs.map(input=>input.value));
 const heading=page.locator('.image-card h3 b');
 const pending=page.locator('[data-hmb-image-selection-pending]');
 const writesBeforePreview=await page.evaluate(()=>window.writes);
 await page.evaluate(()=>window.preview(1,[{source_uid:'project:hero',label:'Hero'}]));
 assert.deepEqual(await visibleLabels(),['Hero']);
 assert.equal(await heading.textContent(),'1 / 50');
 await page.evaluate(()=>window.preview(2,[{source_uid:'project:hero',label:'Hero'},{source_uid:'project:titan',label:'Titan'}]));
 assert.equal(await pending.locator('[data-field="label"]').inputValue(),'Titan');
 assert.equal(await pending.locator('[data-field="image_sub_type"]:visible').count(),1);
 assert.equal(await heading.textContent(),'2 / 50');
 await page.evaluate(()=>{window.preview(3,[]);window.preview(2,[{source_uid:'project:titan',label:'Titan'}]);});
 assert.deepEqual(await visibleLabels(),[]);
 assert.equal(await pending.count(),0);
 assert.equal(await heading.textContent(),'0 / 50');
 assert.equal(await page.evaluate(()=>window.writes),writesBeforePreview,'Immediate display must not submit a Prompt edit.');
 await page.evaluate(()=>window.preview(4,[],true));
 assert.deepEqual(await visibleLabels(),['Hero','Background']);
 const crossed=await page.evaluate(async images=>{
  const host=document.getElementById('host');
  const schedule=host.__hmbPromptLibraryScheduleFrame;
  const frames=[];
  const prior=window.latest;
  const writes=window.writes;
  const late=window.sourceUpdate([images[0]]);
  const newest=window.sourceUpdate([...images].reverse(),2);
  window.widget.hmbScheduleImmediateStateCommit(host,window.props(prior),prior,{reconcileOnly:true});
  // Hold the next paint beyond the passive acknowledgement deadline.
  host.__hmbPromptLibraryScheduleFrame=callback=>frames.push(callback);
  try {
   window.accept(newest);
   window.controller.update(window.props(late));
   await new Promise(done=>setTimeout(done,320));
   return {staleWrites:window.writes-writes,keys:newest.images.map(item=>window.widget.hmbPromptSourceIdentity(item,'image'))};
  } finally {
   host.__hmbPromptLibraryScheduleFrame=schedule;
   while(frames.length) frames.shift()();
  }
 },expected);
 assert.equal(crossed.staleWrites,0,'A pending paint for the newer catalog must suppress the former catalog’s passive publication.');
 await waitForLabels(['Background','Hero']);
 assert.deepEqual(await labels(),['Background','Hero'],'A late older delivery in the same frame must not undo the new order.');
 assert.deepEqual(await page.locator('.source-row.image[data-source-key]').evaluateAll(rows=>rows.map(row=>row.dataset.sourceKey)),crossed.keys);
 assert.equal(await page.evaluate(()=>window.latest.shot.shot_uuid),shots[0].shot_uuid);
 assert.equal(await page.evaluate(()=>window.originalEditor===document.querySelector('.center')),true);
 await accepted([expected[1]],{deferDelivery:true});assert.deepEqual(await labels(),['Background'],'Deselection removes the old row from this UUID.');
 await accepted([expected[1],expected[0]]);assert.deepEqual(await labels(),['Background','Hero'],'Upstream image order controls row order.');
 assert.deepEqual(await page.locator('.image-main-type-cell select').evaluateAll(inputs=>inputs.map(input=>input.value)),['Environment / Background','Character']);
 const canonicalRows=()=>page.evaluate(()=>({uids:[...document.querySelectorAll('.source-row.image[data-source-key]')].map(row=>row.getAttribute('data-source-key')),
  expectedUids:window.latest.images.map(item=>window.widget.hmbPromptSourceIdentity(item,'image')),
  subtype:[...document.querySelectorAll('.source-row.image [data-field="image_sub_type"]')].map(input=>input.value),
  expectedSubtype:window.latest.images.map(item=>item.image_sub_type),
  targets:[...document.querySelectorAll('.source-row.image [data-field="owner"]')].map(input=>input.value),
  expectedTargets:window.latest.images.map(item=>item.owner),
  colors:[...document.querySelectorAll('.source-row.image [data-field="color_picks"]')].map(input=>input.value),
  expectedColors:window.latest.images.flatMap(item=>item.color_picks)}));
 let rendered=await canonicalRows();assert.deepEqual(rendered.uids,rendered.expectedUids);assert.deepEqual(rendered.subtype,rendered.expectedSubtype);assert.deepEqual(rendered.colors,rendered.expectedColors);
 assert.deepEqual(rendered.colors,['Green','Red']);assert.deepEqual(rendered.targets,['Background','Hero']);
 await page.locator('.source-row.image [data-field="owner"]').last().focus();
 await page.evaluate(()=>{window.focusedAssetTarget=document.activeElement;window.focusedAssetKey=document.activeElement.closest('.source-row').getAttribute('data-source-key');});
 await accepted([expected[0],expected[1]]);
 assert.deepEqual(await labels(),['Hero','Background']);
 assert.deepEqual(await page.evaluate(()=>({same:document.activeElement===window.focusedAssetTarget,key:document.activeElement.closest('.source-row').getAttribute('data-source-key'),expected:window.focusedAssetKey,index:document.activeElement.closest('.source-row').getAttribute('data-index')})),
  {same:true,key:await page.evaluate(()=>window.focusedAssetKey),expected:await page.evaluate(()=>window.focusedAssetKey),index:'0'},'Image-target focus follows the source UID, never its old row index.');
 rendered=await canonicalRows();assert.deepEqual(rendered.colors,['Red','Green']);assert.deepEqual(rendered.targets,['Hero','Background']);
 await accepted([expected[1],expected[0]]);
 const choose=async(index)=>{await page.locator(`[data-prompt-shot="${shots[index].shot_uuid}"]`).tap();await page.waitForFunction(uuid=>window.latest.shot.shot_uuid===uuid,shots[index].shot_uuid);await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));};
 const perShot=new Map([[0,['Background','Hero']]]);
 for(let index=1;index<5;index++){
  await choose(index);const selected=[row('project:actor-'+index,'Selected actor '+index),row('project:scene-'+index,'Selected scene '+index,'Environment / Background','Main Background')];
  await accepted(selected);perShot.set(index,selected.map(item=>item.label));assert.deepEqual(await labels(),perShot.get(index));
  rendered=await canonicalRows();assert.deepEqual(rendered.uids,rendered.expectedUids);assert.deepEqual(rendered.subtype,rendered.expectedSubtype);
 }
 for(let index=4;index>=0;index--){await choose(index);await waitForLabels(perShot.get(index));assert.deepEqual(await labels(),perShot.get(index),'Selection is bound to the stable Shot UUID, including revisiting dormant documents.');}
 // An unrelated Shot number/name change must patch only the tabs and preserve
 // this selected UUID's rows and literal user inputs.
 const identityBefore=await page.evaluate(()=>({uuid:window.latest.shot.shot_uuid,body:document.querySelector('.center')}));
 await page.evaluate(()=>{window.beforeRenumberBody=document.querySelector('.center');const next=structuredClone(window.latest);next.source_sync_revision++;next.image_asset.shot_catalog_routing.generation++;next.image_asset.shot_catalog_routing.metadata_sha256='c'.repeat(64);[next.image_asset.shot_catalog[3].number,next.image_asset.shot_catalog[4].number]=[5,4];next.image_asset.shot_catalog[4].name='renamed unrelated';window.accept(next);});
 await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))));
 assert.deepEqual(await labels(),['Background','Hero']);assert.equal(await page.evaluate(()=>window.beforeRenumberBody===document.querySelector('.center')),true);
 assert.equal(await page.evaluate(()=>window.latest.shot.shot_uuid),identityBefore.uuid);
 // Source changes cannot drop a concurrent local prompt draft or its caret.
 const text=page.locator('[data-text-key]').first();await text.focus();
 await text.evaluate(input=>{input.value='한글 현재 본문 {literal}';input.dispatchEvent(new InputEvent('input',{bubbles:true,data:'한글'}));input.setSelectionRange(3,5);});
 await accepted([row('project:new','New selected actor')]);
 assert.deepEqual(await labels(),['New selected actor']);assert.equal(await text.inputValue(),'한글 현재 본문 {literal}');
 const selection=await text.evaluate(input=>({focused:document.activeElement===input,start:input.selectionStart,end:input.selectionEnd}));assert.deepEqual(selection,{focused:true,start:3,end:5});
 // A delayed old source state cannot restore earlier selected rows.
 const before=await page.evaluate(()=>structuredClone(window.latest));
 await page.evaluate(()=>{const old=structuredClone(window.latest);old.source_sync_revision=1;old.ui_edit_revision=0;old.images=[];window.controller.update(window.props(old));});
 assert.deepEqual(await labels(),['New selected actor']);
 const recoveryMerge=await page.evaluate(()=>{
  const source=structuredClone(window.latest);window.widget.hmbSwitchPromptShot(source,source.image_asset.shot_catalog.find(shot=>shot.number===2).shot_uuid);
  const key=Object.keys(source.text)[0];source.text[key]='restored target UUID body';source.images[0].owner='Target UUID owner';source.images[0].color_picks=['Blue'];
  const unbound=structuredClone(source);unbound.shot={};unbound.image_asset.shot_catalog=[];unbound.image_asset.shot_catalog_routing={};unbound.text[key]='old unbound body';unbound.images[0].owner='Wrong unbound owner';unbound.images[0].color_picks=['Red'];
  source.source_sync_revision++;const merged=window.widget.hmbMergePromptRevisionAxes(source,unbound);
  const dirtyContainer={},control=document.createElement('textarea');control.setAttribute('data-text-key',key);control.value='pending old unbound draft';
  window.widget.hmbRememberPromptDirtyTextControl(dirtyContainer,control,unbound);
  const dirty=window.widget.hmbMergePromptDirtyTextState(merged,dirtyContainer.__hmbPromptLibraryDirtyText);
  const savedUnbound=JSON.parse(dirty.shot_documents.__unbound__);
  const valid=structuredClone(source);window.widget.hmbSwitchPromptShot(valid,valid.image_asset.shot_catalog.find(shot=>shot.number===3).shot_uuid);valid.text[key]='valid concurrent third body';valid.ui_edit_revision++;
  const crossed=window.widget.hmbMergePromptRevisionAxes(source,valid);
  const foreign=structuredClone(valid);foreign.shot.channel_uuid='99999999-9999-4999-8999-999999999999';foreign.text[key]='foreign body';
  const rejected=window.widget.hmbMergePromptRevisionAxes(source,foreign);
  return {text:merged.text[key],owner:merged.images[0].owner,color:merged.images[0].color_picks[0],dirtyVisible:dirty.text[key],dirtyArchived:savedUnbound.text[key],
   crossedText:crossed.text[key],crossedUuid:crossed.shot.shot_uuid,expectedUuid:valid.shot.shot_uuid,foreignShot:rejected.shot,expectedShot:source.shot,foreignText:rejected.text[key]};
 });
 assert.equal(recoveryMerge.text,'restored target UUID body');assert.equal(recoveryMerge.owner,'Target UUID owner');assert.equal(recoveryMerge.color,'Blue');
 assert.equal(recoveryMerge.dirtyVisible,'restored target UUID body');assert.equal(recoveryMerge.dirtyArchived,'pending old unbound draft');
 assert.equal(recoveryMerge.crossedText,'valid concurrent third body');assert.equal(recoveryMerge.crossedUuid,recoveryMerge.expectedUuid);
 assert.deepEqual(recoveryMerge.foreignShot,recoveryMerge.expectedShot);assert.equal(recoveryMerge.foreignText,'restored target UUID body');
 // A native source-deletion archive is newer than the accepted UI's
 // dormant copy of the active body. Per-document clocks must decide this,
 // independently of the outer source/UI state clocks.
 const archivedMerge=await page.evaluate(()=>{
  const ui=structuredClone(window.latest),uuid=ui.shot.shot_uuid,key=window.widget.hmbPromptDocumentKey(ui.shot);
  ui.images[0].color_picks=['Red'];ui.ui_edit_revision=0;window.widget.hmbStorePromptShotDocument(ui);
  ui.images[0].color_picks=['Blue'];ui.ui_edit_revision=5;
  const source=structuredClone(ui);window.widget.hmbStorePromptShotDocument(source);source.shot={};source.image_asset.shot_catalog=[];source.image_asset.shot_catalog_routing={};source.source_sync_revision++;
  const merged=window.widget.hmbMergePromptRevisionAxes(source,ui);
  const newerUi=structuredClone(ui),newerDoc=JSON.parse(newerUi.shot_documents[key]);newerDoc.ui_edit_revision=6;newerDoc.images[0].color_picks=['Green'];newerUi.shot_documents[key]=JSON.stringify(newerDoc);
  const fresh=window.widget.hmbMergePromptRevisionAxes(source,newerUi);
  return {archived:JSON.parse(merged.shot_documents[key]).images[0].color_picks,newer:JSON.parse(fresh.shot_documents[key]).images[0].color_picks};
 });
 assert.deepEqual(archivedMerge,{archived:['Blue'],newer:['Green']},'A fresh deletion archive wins over stale UI JSON; a newer dormant UI edit still wins.');
 // A lifecycle-restored Color Pick is an authored revision, not an old
 // source-only echo. The real retained controller must paint that revision
 // while a still-newer user choice wins a crossed source acknowledgement.
 await page.evaluate(()=>{const missing=structuredClone(window.latest);missing.source_sync_revision++;missing.ui_edit_revision++;missing.images[0].color_picks=[''];window.accept(missing);});
 await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
 assert.equal(await page.locator('.source-row.image [data-field="color_picks"]').first().inputValue(),'');
 await page.evaluate(()=>{const restored=structuredClone(window.latest);restored.source_sync_revision++;restored.ui_edit_revision++;restored.images[0].color_picks=['Red'];window.restoreAck=structuredClone(restored);window.accept(restored);});
 await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
 assert.equal(await page.locator('.source-row.image [data-field="color_picks"]').first().inputValue(),'Red','The old empty UI projection cannot erase a validated authored restoration.');
 await page.evaluate(()=>{const edited=structuredClone(window.latest);edited.ui_edit_revision++;edited.images[0].color_picks=['Green'];window.accept(edited);const older=structuredClone(window.restoreAck);older.source_sync_revision=edited.source_sync_revision+1;window.accept(older);});
 await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
 assert.equal(await page.locator('.source-row.image [data-field="color_picks"]').first().inputValue(),'Green','A newer local Color Pick wins a crossed older restoration ACK.');
 // Reusing the host for another workflow starts a new publisher clock. One
 // delayed delivery of the old workflow is still queued in this same frame.
 await page.evaluate(({fixture,replacementRow})=>{
  const old=window.sourceUpdate(window.latest.images,2);
  const oldProps=window.props(old);
  window.controller.update(oldProps);
  const next=structuredClone(fixture);
  const owner='77777777-7777-4777-8777-777777777777';
  next.shot={...next.shot,channel_uuid:owner,selected_source_uids:[replacementRow.asset_source_uid]};
  next.image_asset.shot_catalog=[next.shot];
  next.image_asset.shot_catalog_routing={publisher_instance_uuid:owner,channel_uuid:owner,generation:1,metadata_sha256:'7'.repeat(64)};
  next.image_asset.ordered_source_uids=[replacementRow.asset_source_uid];
  next.images=[replacementRow];
  next.text={SCENE_CONTEXT:'Replacement workflow'};
  window.latest=window.widget.normalizeState(next);
  window.replacementWrites=[];
  const newProps=window.props(window.latest);
  newProps.onChange=value=>{window.replacementWrites.push(JSON.parse(value));};
  window.controller.update(newProps);
  window.controller.update(oldProps);
 },{fixture,replacementRow:row('project:replacement','Replacement')});
 await waitForLabels(['Replacement']);
 assert.deepEqual(await labels(),['Replacement']);
 const replacementText=page.locator('textarea[data-text-key="SCENE_CONTEXT"]');
 const replacementStyle=page.locator('textarea[data-text-key="PROJECT_STYLE_LOOK"]');
 assert.equal(await replacementStyle.inputValue(),'','A replacement workflow cannot inherit the former workflow’s focused text.');
 assert.equal(await replacementText.inputValue(),'Replacement workflow');
 await replacementText.focus();
 await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))));
 assert.equal(await replacementText.evaluate(field=>field===document.activeElement),true,'Deferred caret restoration respects the field selected in the replacement workflow.');
 await page.keyboard.press('ControlOrMeta+a');
 await page.keyboard.insertText('New workspace edit');
 await replacementText.press('Tab');
 await page.waitForFunction(()=>window.replacementWrites.some(state=>state.text.SCENE_CONTEXT==='New workspace edit'));
 assert.equal(await page.evaluate(()=>window.replacementWrites.at(-1).text.PROJECT_STYLE_LOOK),'');
 assert.equal(await page.evaluate(()=>window.replacementWrites.at(-1).shot.channel_uuid),'77777777-7777-4777-8777-777777777777');
 assert.deepEqual(await page.evaluate(()=>Object.keys(window.replacementWrites.at(-1).shot_documents)
   .filter(key=>key.includes('11111111-1111-4111-8111-111111111111'))),[]);
 // All semantic updates retain one body and one instance of each section.
 assert.equal(await page.locator('.center').count(),1);
 assert.deepEqual(await page.locator('[data-group-id]').evaluateAll(groups=>groups.map(group=>group.dataset.groupId)),['imageSources','videoSources','soundSources','imageText','videoText']);
 for (const multiShot of [false,true]) {
  await page.evaluate(multi=>{
   const next=structuredClone(window.replacementWrites.at(-1));
   next.multi_shot_enabled=multi;
   next.source_sync_revision+=multi?2:1;
   window.accept(next);
  },multiShot);
  await page.waitForFunction(multi=>{
   const layouts=document.querySelectorAll('.hmb-dashboard .layout');
   return layouts.length===1 && Boolean(layouts[0].closest('.prompt-shot-list'))===multi;
  },multiShot);
  assert.equal(await replacementText.inputValue(),'New workspace edit');
 }
 const externalImage={...row('import:dingo','Dingo'),asset_source_kind:'user',asset_verified:false,
  asset_last_source_path:'{inputs}/images/Dingo.jpg',color_picks:['Mint']};
 const connected=[row('project:replacement','Replacement'),externalImage];
 await page.evaluate(()=>{window.latest.ui.language='ko';});
 await accepted(connected);
 const missing=[connected[0],{...externalImage,asset_source_unavailable:true}];
 const brokenRow=page.locator('.source-row.image.image-source-missing');
 await accepted(missing);
 await brokenRow.waitFor();
 assert.equal(await brokenRow.locator('[data-field="image_main_type"]').inputValue(),'Character');
 assert.equal(await brokenRow.locator('[data-field="image_sub_type"]').inputValue(),'Full Appearance');
 assert.equal(await brokenRow.locator('[data-field="owner"]').inputValue(),'Dingo');
 assert.equal(await brokenRow.locator('[data-field="color_picks"]').inputValue(),'Mint');
 assert.match(await brokenRow.innerText(),/소스 끊김/);
 assert.match(await brokenRow.innerText(),/\{inputs\}\/images\/Dingo\.jpg/);
 assert.equal(await page.locator('[data-group-id="imageSources"] h3 b').textContent(),'1 / 50');
 await accepted(connected);
 await brokenRow.waitFor({state:'detached'});
 assert.equal(await page.locator('[data-group-id="imageSources"] h3 b').textContent(),'2 / 50');
 await accepted(missing);
 await brokenRow.locator('.clear-source').click();
 await waitForLabels(['Replacement']);
 await page.waitForFunction(()=>!window.latest.images.some(image=>image.asset_source_uid==='import:dingo'));
 const projectCopy = row('project:new-path','Max_ASheet_Control_');
 await page.evaluate((images)=>{
   const next=window.sourceUpdate(images);
   next.image_link_notices=[{uid:'project:old-path',label:'Max_ASheet_Control_',path:'add/e203/Max_ASheet_Control_.png'}];
   window.accept(next);
 },[connected[0],projectCopy]);
 const notice=page.locator('.image-link-notice');
 await notice.waitFor();
 assert.match(await notice.innerText(),/add\/e203/);
 const activeCopy=page.locator('[data-hmb-image-selection-uid="project:new-path"]');
 assert.equal(await activeCopy.locator('[data-field="image_main_type"]').count(),1);
 assert.equal(await notice.locator('select,input').count(),0);
 assert.equal(await page.locator('[data-group-id="imageSources"] h3 b').textContent(),'2 / 50');
 await notice.getByRole('button').click();
 await notice.waitFor({state:'detached'});
 await page.waitForFunction(()=>!(window.latest.image_link_notices||[]).length);
 const dismissal=await page.evaluate(()=>window.lastNoticeDismissal);
 assert.equal(dismissal?.schema,'hmb-prompt-image-link-dismiss-v1');
 assert.equal(dismissal?.uid,'project:old-path');
 assert.equal(dismissal?.path,'add/e203/Max_ASheet_Control_.png');
 assert.equal(await activeCopy.locator('[data-field="image_sub_type"]').count(),1);
 // A notice-only ImageAsset update shares the same source order and count.
 // Remove the exact notice from Prompt without another UI write or Shot switch.
 await page.evaluate(()=>{
   const withNotices=structuredClone(window.latest);
   withNotices.source_sync_revision++;
   withNotices.image_link_notices=[
     {uid:'project:remote-old',label:'Dismiss in ImageAsset',path:'old/A.png'},
     {uid:'project:remote-other',label:'Retain other notice',path:'old/B.png'},
   ];
   window.accept(withNotices);
 });
 const remotelyDismissed=notice.filter({hasText:'Dismiss in ImageAsset'});
 const retainedNotice=notice.filter({hasText:'Retain other notice'});
 await remotelyDismissed.waitFor();
 const beforeRemoteDismiss=await page.evaluate(()=>window.writes);
 await page.evaluate(()=>{
   const next=structuredClone(window.latest);
   next.source_sync_revision++;
   next.image_link_notices=next.image_link_notices.filter(item=>item.uid!=='project:remote-old');
   window.accept(next);
 });
 await remotelyDismissed.waitFor({state:'detached'});
 assert.equal(await retainedNotice.count(),1);
 assert.equal(await activeCopy.locator('[data-field="image_sub_type"]').count(),1);
 assert.equal(await page.evaluate(()=>window.writes),beforeRemoteDismiss);
 await page.evaluate(()=>{
   const next=structuredClone(window.latest);
   next.source_sync_revision++;
   next.image_link_notices=[];
   window.accept(next);
 });
 await retainedNotice.waitFor({state:'detached'});
 // The retained catalog can publish the UID list before the new editable row
 // arrives. A dismissed notice must not acknowledge that replacement.
 const somi = row('project:somi','Somi_ASheet_');
 await page.evaluate(({base,somi})=>{
   const partial=window.sourceUpdate([base,somi]);
   partial.images=[base];
   window.accept(partial);
 },{base:connected[0],somi});
 await waitForLabels(['Replacement']);
 await page.evaluate(()=>window.preview(100,[{source_uid:'project:replacement',label:'Replacement'},
   {source_uid:'project:somi',label:'Somi_ASheet_'}]));
 assert.equal(await page.locator('.image-card h3 b').textContent(),'2 / 50',
   'Two selected UIDs are visible while only one confirmed row is available');
 assert.equal(await page.locator('[data-hmb-image-selection-pending="project:somi"]').count(),1);
 await accepted([connected[0],somi]);
 assert.equal(await page.locator('[data-hmb-image-selection-pending]').count(),0);
 assert.equal(await page.locator('[data-hmb-image-selection-uid="project:somi"] [data-field="image_main_type"]').count(),1);
 assert.equal(await notice.count(),0);
 assert.equal(await replacementText.inputValue(),'New workspace edit');
 // Last disconnected row dismissed, followed by multiple newly selected project cards.
 const reeds=['ReedBed_01','ReedBed_07','ReedBed_08'].map(label=>row('project:'+label,label));
 await accepted([{...externalImage,asset_source_unavailable:true}]);
 await brokenRow.locator('.clear-source').click();
 await page.waitForFunction(()=>!window.latest.images.some(image=>image.asset_source_unavailable));
 await page.evaluate(images=>window.preview(101,images.map(({asset_source_uid,label})=>({source_uid:asset_source_uid,label}))),reeds);
 assert.equal(await pending.count(),3);
 assert.deepEqual(await visibleLabels(),reeds.map(image=>image.label),'Every newly selected card must immediately paint its complete editor.');
 assert.equal(await heading.textContent(),'3 / 50');
 const queued=await page.evaluate(()=>window.latest.images.filter(item=>item.asset_managed&&item.present).length);
 assert.equal(queued,0,'Provisional selections cannot become render inputs before source acknowledgement.');
 await accepted(reeds,{deferDelivery:true});
 assert.deepEqual(await visibleLabels(),reeds.map(image=>image.label));
 assert.equal(await pending.count(),0);
 assert.equal(await page.locator('.source-row.image.active [data-field="image_sub_type"]:visible').count(),3);
 assert.equal(await page.locator('.source-row.image.active [data-field="owner"]:visible').count(),3);
 // Start a new Prompt as well. A retained host can echo an obsolete catalog
 // between scheduling the verified rows and painting them a frame later.
 await page.goto(`http://127.0.0.1:${server.address().port}/?empty`);
 await page.waitForFunction(()=>window.ready);
 for(let index=0;index<reeds.length;index++){
  await page.evaluate(({images,revision})=>window.preview(revision,images.map(({asset_source_uid,label})=>({source_uid:asset_source_uid,label}))),
    {images:reeds.slice(0,index+1),revision:index+1});
  assert.equal(await pending.count(),index+1);
 }
 await page.evaluate(images=>{
  const catalog=window.sourceUpdate(images);
  catalog.image_asset.shot_catalog[0].selected_source_uids=[...catalog.shot.selected_source_uids];
  catalog.images=[{}];
  window.accept(catalog);
 },reeds);
 await page.waitForFunction(()=>!document.getElementById('host').__hmbPromptLibrarySourcePropsApply);
 // A host field change at two unchanged clocks is ambiguous (it may be a
 // retained echo). Do not manufacture render inputs or dismiss the spinner.
 await page.evaluate(images=>{
  const unsequenced=structuredClone(window.latest);
  unsequenced.images=images;
  window.controller.update(window.props(unsequenced));
 },reeds);
 assert.equal(await pending.count(),3);
 assert.equal(await page.locator('.source-row.image.active [data-field="owner"]:visible').count(),3);
 const queuedDeliveries=await page.evaluate(images=>{
  const host=document.getElementById('host'), callbacks=[];
  const schedule=host.__hmbPromptLibraryScheduleFrame;
  host.__hmbPromptLibraryScheduleFrame=cb=>callbacks.push(cb);
  try{
   const stale=structuredClone(window.latest);
   const ready=window.sourceUpdate(images);
   // Selection hydration completes inside the same verified catalog.
   ready.image_asset.shot_catalog_routing=structuredClone(stale.image_asset.shot_catalog_routing);
   window.accept(ready);
   stale.source_sync_revision=ready.source_sync_revision;
   window.controller.update(window.props(stale));
   // A conflicting body at the same catalog generation must never displace
   // the verified pending body, even if its source clock is just as recent.
   stale.image_asset.shot_catalog_routing.metadata_sha256='e'.repeat(64);
   window.controller.update(window.props(stale));
   const count=callbacks.length;
   while(callbacks.length)callbacks.shift()();
   return count;
  }finally{host.__hmbPromptLibraryScheduleFrame=schedule;}
 },reeds);
 assert.ok(queuedDeliveries>0);
 assert.deepEqual(await visibleLabels(),reeds.map(image=>image.label),
  'A queued verified source acknowledgement cannot be evicted by a conflicting retained echo.');
 assert.equal(await pending.count(),0);
 assert.equal(await page.locator('.source-row.image.active [data-field="image_sub_type"]:visible').count(),3);
 // The reported 7 -> 8 case must expose the registered type and all editable
 // bindings on the same click. A delayed ACK may move that UID to another
 // index. In-flight edits belong to the UID, never the prior slot or shot.
 const eight=Array.from({length:8},(_,i)=>row('project:sheet-'+i,'Sheet '+i));
 const descriptors=items=>items.map(item=>({source_uid:item.asset_source_uid,label:item.label,source_kind:'project',
  registered:true,image_main_type:item.image_main_type,image_sub_type:item.image_sub_type,source_type:'Character Appearance'}));
 await accepted(eight.slice(0,7));
 await page.evaluate(rows=>window.preview(104,rows),descriptors(eight));
 const eighth=pending.locator('[data-field="color_picks"]');
 assert.equal(await pending.locator('[data-field="label"]').inputValue(),'Sheet 7');
 assert.equal(await pending.locator('[data-field="label"]').evaluate(field=>field.readOnly),true);
 assert.equal(await pending.locator('[data-field="image_main_type"]').inputValue(),'Character');
 assert.equal(await pending.locator('[data-field="image_main_type"]').isDisabled(),true);
 assert.equal(await pending.locator('[data-field="image_sub_type"]').inputValue(),'Full Appearance');
 assert.equal(await pending.locator('[data-field="owner"]:visible').count(),1);
 const beforeEdit=await page.evaluate(()=>window.writes);
 await eighth.selectOption('Blue');
 assert.deepEqual(await page.evaluate(()=>({writes:window.writes,uids:window.latest.images.map(item=>item.asset_source_uid)})),
  {writes:beforeEdit,uids:eight.slice(0,7).map(item=>item.asset_source_uid)});
 const moved=[eight[7],...eight.slice(0,7)];
 await page.evaluate(rows=>window.preview(105,rows),descriptors(moved));
 assert.equal(await pending.locator('[data-image-drag-handle]').innerText(),'01');
 assert.equal(await eighth.inputValue(),'Blue');
 await accepted(moved);
 await page.waitForFunction(()=>window.latest.images[0].color_picks[0]==='Blue');
 assert.deepEqual(await page.evaluate(()=>window.latest.images.map(item=>item.color_picks[0])),
  ['Blue',...Array(7).fill('Red')]);
 await accepted(eight.slice(0,7));
 await page.evaluate(rows=>window.preview(106,rows),descriptors(eight));
 await eighth.selectOption('Mint');
 await page.evaluate(rows=>{window.preview(107,rows,true);window.preview(108,rows);},descriptors(eight));
 await accepted(eight);
 assert.equal(await page.locator('[data-hmb-image-selection-uid="project:sheet-7"] [data-field="color_picks"]').inputValue(),'Red',
  'A cancelled selection loses its staged edits even when the same UID is later selected again.');
 await accepted(eight.slice(0,7));
 await page.evaluate(rows=>window.preview(109,rows),descriptors(eight));
 await eighth.selectOption('Mint');
 await choose(1);
 await accepted([eight[7]]);
 assert.equal(await page.locator('[data-hmb-image-selection-uid="project:sheet-7"] [data-field="color_picks"]').inputValue(),'Red',
  'An in-flight edit cannot cross shots that include the same file.');
 await choose(0);
 await accepted(eight);
 assert.equal(await page.locator('[data-hmb-image-selection-uid="project:sheet-7"] [data-field="color_picks"]').inputValue(),'Red',
  'Switching away before confirmation retires the earlier edit intent.');
 await accepted(eight.slice(0,7));
 await page.evaluate(rows=>window.preview(110,rows),descriptors(eight));
 await eighth.selectOption('Blue');
 await accepted([...eight.slice(0,7),{...eight[7],asset_source_kind:"user",asset_verified:false}]);
 assert.equal(await page.locator('[data-hmb-image-selection-uid="project:sheet-7"] [data-field="color_picks"]').inputValue(),'Red',
  'An edit intended for a registered project source cannot be applied to an import that reuses its UID.');
 // A mounted publisher may miss its cancellation. Only a newer complete
 // media acknowledgement for this Shot may displace its visible preview.
 const trio=eight.slice(0,3), previewOrder=[trio[2],trio[1],trio[0]], confirmed=[trio[1],trio[2],trio[0]];
 const deliverGeneration=(images,generation,mediaGeneration=generation,catalogImages=images)=>page.evaluate(({images,generation,mediaGeneration,catalogImages})=>{
   const next=window.sourceUpdate(images);
   next.image_asset.shot_routing={...next.image_asset.shot_catalog_routing,generation:mediaGeneration};
   next.image_asset.shot_catalog_routing.generation=generation;
   next.image_asset.shot_catalog.find(item=>item.shot_uuid===next.shot.shot_uuid)
     .selected_source_uids=catalogImages.map(image=>image.asset_source_uid);
   window.accept(next);
 },{images,generation,mediaGeneration,catalogImages});
 await deliverGeneration(trio,200);
 await waitForLabels(trio.map(r=>r.label));
 await page.evaluate(rows=>window.preview(120,rows,false,202),descriptors(previewOrder));
 assert.deepEqual(await visibleLabels(),previewOrder.map(r=>r.label));
 await deliverGeneration(trio,201,504);
 await page.waitForFunction(()=>!document.getElementById('host').__hmbPromptLibrarySourcePropsApply);
 assert.deepEqual(await visibleLabels(),previewOrder.map(r=>r.label));
 await deliverGeneration(trio,203,505);
 await page.waitForFunction(()=>!document.getElementById('host').__hmbPromptLibrarySourcePropsApply);
 assert.deepEqual(await visibleLabels(),previewOrder.map(r=>r.label),'Other Shots can advance both clocks without resolving this edit.');
 await deliverGeneration(confirmed,204,506);
 await page.waitForFunction(want=>JSON.stringify([...document.querySelectorAll('.source-row.image:not([data-hmb-image-selection-hidden]) .source-label-input')]
   .filter(r=>r.offsetWidth).map(r=>r.value))===JSON.stringify(want),confirmed.map(r=>r.label));
 assert.deepEqual(await visibleLabels(),confirmed.map(r=>r.label));
 await deliverGeneration(trio,205,507,confirmed);
 await waitForLabels(trio.map(r=>r.label));
 assert.deepEqual(await page.evaluate(()=>JSON.parse(document.getElementById('host').__hmbPromptLatestLocalStateValue).shot.selected_source_uids),
   trio.map(r=>r.asset_source_uid),'An authored edit cannot restore the stale media list from the same Shot catalog row.');
 const shotLock=await page.evaluate(async()=>{
   const shot=latest.shot,scope={channel_uuid:shot.channel_uuid,shot_uuid:shot.shot_uuid};
   const opts={shot_edit_locks:[scope],completed_prompt_shots:[scope.channel_uuid+'/'+scope.shot_uuid]};
   const set=ui_options=>controller.update({...props(latest),ui_options});
   set(opts);
   const active=document.querySelector('.prompt-shot-content'),tab=document.querySelector('[data-prompt-shot][aria-selected=true]');
   const other=[...document.querySelectorAll('[data-prompt-shot]')].find(el=>el!==tab);
   const locked=[tab.querySelector('.prompt-shot-lock')?.textContent,tab.hasAttribute('data-stage-completed'),
     active.querySelector('textarea')?.inert,other?.disabled,other?.hasAttribute('data-render-locked')];
   set({});
   const unlocked=[active.querySelector('textarea')?.inert,tab.hasAttribute('data-stage-completed')];
   // The pinned editor calls update on value changes. ui_options alone is not
   // a delivery, and an old editor echo can arrive after a render starts.
   const packet=(revision,locks,completed)=>JSON.stringify({schema:'hmb-prompt-shot-status',
     status:{shot_status_revision:revision,shot_edit_locks:locks,completed_prompt_shots:completed},document:latest});
   const deliver=value=>controller.update({...props(latest),value});
   const lock=packet(9,[scope],[]), completed=packet(10,[],[scope.channel_uuid+'/'+scope.shot_uuid]);
   deliver(lock);set({});
   const live=[tab.querySelector('.prompt-shot-lock')?.textContent,active.querySelector('textarea')?.inert,
     other?.hasAttribute('data-render-locked')];
   deliver(completed);deliver(lock);
   live.push(tab.hasAttribute('data-stage-completed'),active.querySelector('textarea')?.inert,
     document.querySelector('.prompt-shot-content')===active);
   const number=tab.querySelector('.prompt-shot-number');
   const mark=()=>[number.dataset.hmbShotCheck,getComputedStyle(number,'::before').content,
     getComputedStyle(number,'::before').color,number.title];
   const completeMark=mark();
   deliver(packet(11,[scope],[scope.channel_uuid+'/'+scope.shot_uuid]));
   const headers=document.querySelector('#host [data-hmb-native-actions]');
   const native=['blue','green','red','orange'].map(color=>{
     const badge=document.createElement('div');badge.className='bg-'+color+'-600';
     badge.innerHTML='<svg></svg><span class="leading-none">Native</span>';headers.append(badge);
     return getComputedStyle(badge).display;
   });
   live.push(completeMark,mark(),getComputedStyle(tab).filter,native);
   const cold=document.createElement('div');document.body.append(cold);
   const initial=structuredClone(latest),catalog=initial.image_asset.shot_catalog;
   initial.image_asset.shot_catalog=catalog.filter(item=>item.shot_uuid===scope.shot_uuid);
   const limited=JSON.parse(lock);limited.document=initial;
   const mounted=widget.default(cold,{...props(initial),value:JSON.stringify(limited)});
   const opened=cold.querySelector('[data-prompt-shot][aria-selected=true]');
   live.push(opened?.getAttribute('data-prompt-shot')===scope.shot_uuid,opened?.hasAttribute('data-render-locked'),
     cold.querySelector('.prompt-shot-content textarea')?.inert);
   const added=catalog.find(item=>item.shot_uuid!==scope.shot_uuid),next=structuredClone(initial);
   next.source_sync_revision++;
   next.image_asset.shot_catalog_routing.generation++;
   next.image_asset.shot_catalog_routing.metadata_sha256='b'.repeat(64);
   next.image_asset.shot_catalog.push(added);
   mounted.update(props(next));
   await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
   const newTab=[...cold.querySelectorAll('[data-prompt-shot]')].find(el=>el.dataset.promptShot===added.shot_uuid);
   live.push(Boolean(newTab),newTab?.disabled,newTab?.hasAttribute('data-render-locked'),
     cold.querySelector('[aria-selected=true]')?.hasAttribute('data-render-locked'));
   mounted.unmount?.();cold.remove();
   return [...locked,...unlocked,...live];
 });
 const checked=['true','"✓"','rgb(74, 222, 128)','완료'];
 assert.deepEqual(shotLock,['로동중... 수정불가',true,true,false,false,false,false,
   '로동중... 수정불가',true,false,true,false,true,checked,checked,'none',['none','none','block','block'],true,true,true,
   true,false,false,true]);
 // Reopening a saved workflow can preserve both IDs while its publisher and
 // status clock change. A late receipt must never lock or unlock that copy.
 const switchedLocks=await page.evaluate(async()=>{
   const base=structuredClone(latest),copy=structuredClone(base);
   copy.image_asset.shot_catalog_routing.publisher_instance_uuid='44444444-4444-4444-8444-444444444444';
   const {channel_uuid,shot_uuid}=base.shot;
   const options=(revision,locked)=>({shot_status_revision:revision,
     shot_edit_locks:locked?[{channel_uuid,shot_uuid}]:[],completed_prompt_shots:[]});
   const host=document.createElement('div');document.body.append(host);
   const mounted=widget.default(host,{...props(base),ui_options:options(35,true)});
   const send=(document,revision,locked,disabled=false)=>mounted.update({...props(document),disabled,
     value:JSON.stringify({schema:'hmb-prompt-shot-status',status:options(revision,locked),document})});
   const settle=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
   const read=()=>[Boolean(host.querySelector('.prompt-shot-lock')),host.querySelector('.prompt-shot-content textarea')?.inert];
   try{
     const seen=[read()];
     mounted.update({...props(copy),ui_options:options(19,false)});
     await settle();seen.push(read());
     send(base,39,true);seen.push(read());
     send(copy,20,true);send(base,40,false);send(copy,19,false);seen.push(read());
     send(copy,21,false);seen.push(read());
     // The host may mount, disable the restored document and then carry its
     // first enabled update only on a status receipt for that publisher.
     const selected=host.querySelector('[data-prompt-shot][aria-selected=true]');
     const beforeWrites=window.writes;
     const permission=(disabled,inert)=>{
       if(selected.disabled!==disabled || host.__hmbPromptCurrentDisabled!==disabled
          || host.querySelector('.prompt-shot-content textarea').disabled!==disabled
          || host.querySelector('.prompt-shot-content textarea').inert!==inert
          || window.writes!==beforeWrites) throw Error('Prompt restore lost host or live Shot permissions');
     };
     mounted.update({...props(copy),disabled:true});
     await settle();permission(true,false);
     send(base,42,false);permission(true,false);
     send(copy,20,false);permission(true,false);
     send({},43,false);permission(true,false);
     const earlier=structuredClone(copy);
     earlier.image_asset.shot_catalog_routing.generation--;
     send(earlier,44,false);permission(true,false);
     const mismatched=structuredClone(copy);
     mismatched.image_asset.shot_catalog_routing.metadata_sha256='0'.repeat(64);
     send(mismatched,45,false);permission(true,false);
     send(copy,22,true,true);permission(true,true);
     send(copy,22,true,false);permission(false,true);
     send(copy,21,false);permission(false,true);
     send(base,44,false);permission(false,true);
     send(copy,23,false);permission(false,false);
     mounted.update({...props(base),ui_options:options(1,false)});
     send(base,2,true);await settle();seen.push(read());
     send(base,3,false);seen.push(read());
     return seen;
   }finally{mounted.cleanup();host.remove();}
 });
 assert.deepEqual(switchedLocks,[true,false,false,true,false,true,false].map(value=>[value,value]));
 const restoredWriter=await page.evaluate(async()=>{
   const saved=structuredClone(latest),other=structuredClone(saved);
   other.image_asset.shot_catalog_routing.publisher_instance_uuid='44444444-4444-4444-8444-444444444444';
   const host=document.createElement('div');document.body.append(host);
   const writes=[];
   const settings={...props(saved),disabled:true,onChange:text=>writes.push(JSON.parse(text))};
   const mounted=widget.default(host,settings);
   const status=document=>({...settings,disabled:false,value:JSON.stringify({schema:'hmb-prompt-shot-status',
     status:{shot_status_revision:1,shot_edit_locks:[],completed_prompt_shots:[]},document})});
   try{
     const field=host.querySelector('.prompt-shot-content [data-text-key]');
     const before=field.value;
     mounted.update(status(other));
     if(!field.disabled) throw Error('Old publisher enabled a saved Prompt textarea');
     if(widget.default(host,status({}))!==mounted || !field.disabled) throw Error('Unscoped remount unlocked Prompt');
     mounted.update(status(saved));
     if(field.disabled || field.inert || field.value!==before || writes.length) throw Error('Valid unlock lost the original text');
     field.focus();field.setSelectionRange(before.length,before.length);
     document.execCommand('insertText',false,'한글 복원');
     field.blur();document.body.dispatchEvent(new MouseEvent('click',{bubbles:true}));
     await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
     return [writes.length,writes[0]?.text?.[field.dataset.textKey]===before+'한글 복원'];
   }finally{mounted.cleanup();host.remove();}
 });
 assert.deepEqual(restoredWriter,[1,true]);
 // A render can start after pointerdown. Cancel that preview only for its
 // owning Shot or a full host lock, even when the lock ends before pointerup.
 await page.evaluate(data=>{
   controller.cleanup();
   const host=document.getElementById('host');
   document.getElementById('shell').style.cssText='width:1800px;height:1600px';
   data.images[0].frame_range_intent={version:1,enabled:true,start_frame:1,end_frame:120,
     ranges:[{start:10,end:20}],selected_index:0};
   data.sound_sources=[{instance_id:'voice',source_uid:'fixture',audio:'@audio1',name:'Voice',
     purpose:'both',enabled:true,duration_seconds:8}];
   data.sound_overlays={voice:{range_enabled:true,ranges:[{start_seconds:.5,in_seconds:0,out_seconds:.8}]}};
   data.sound_connection={enabled:true,project_id:'Show',revision:1};
   window.latest=widget.normalizeState(data);
   window.writes=0;
   window.controller=widget.default(host,props(latest));
   let revision=0;
   window.setRangeLock=mode=>{
     const shot=mode==='other'?data.image_asset.shot_catalog[1]:data.shot;
     const status={shot_status_revision:++revision,shot_edit_locks:['other','current'].includes(mode)?[shot]:[],
       completed_prompt_shots:[]};
     controller.update({...props(latest),disabled:mode==='host',
       value:JSON.stringify({schema:'hmb-prompt-shot-status',status,document:latest})});
   };
 },fixture);
 const setLock=mode=>page.evaluate(mode=>setRangeLock(mode),mode);
 for(const [selector,bars] of [['[data-frame-track]','.frame-range-bar'],['[data-sound-row] .ruler','.clip']]){
   const track=page.locator(selector);
   const ranges=track.locator(bars);
   const before=await ranges.allTextContents();
   assert.equal(before.length,1);
   for(const mode of ['current','host']){
     await track.scrollIntoViewIfNeeded();
     const box=await track.boundingBox();
     const move=ratio=>page.mouse.move(box.x+box.width*ratio,box.y+box.height/2,{steps:3});
     await move(.4);await page.mouse.down();await move(.6);
     await ranges.nth(1).waitFor({state:'attached'});
     await setLock('other');
     assert.equal(await ranges.count(),2,'A different Shot must not cancel this gesture');
     await setLock(mode);
     assert.deepEqual(await ranges.allTextContents(),before,'A lock restores the pre-drag intervals');
     if(mode==='current') {
       for(const control of ['[data-frame-track]','[data-image-drag-handle]','.ruler']){
         assert.ok(await page.locator(control).first().evaluate(el=>el.inert),control);
       }
     }
     await setLock('none');await move(.7);await page.mouse.up();
     assert.deepEqual(await ranges.allTextContents(),before,'Unlock cannot resume the cancelled edit');
   }
 }
 assert.equal(await page.evaluate(()=>writes),0);
 await page.locator('[data-frame-track]').press('ArrowRight');
 await page.waitForFunction(()=>writes===1);
 assert.deepEqual(await page.evaluate(()=>latest.images[0].frame_range_intent.ranges),[{start:11,end:21}]);

 assert.equal(external,0);assert.deepEqual(failures,[]);
 console.log('HMB Prompt Asset selection lifecycle: PASS (same UUID add/remove/reorder, five documents, Korean draft/caret, disconnected X and fresh 0-1-3 selections; 7-to-8 full editor, edit before ACK, reordered UID, cancellation and shot-switch isolation; external0)');
}finally{await browser.close();await new Promise(resolve=>server.close(resolve));}
