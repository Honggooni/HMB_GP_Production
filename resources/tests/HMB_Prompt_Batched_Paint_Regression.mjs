// Bounded paint work with real Chromium controls and deterministic host geometry.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';
const source=fs.readFileSync(new URL('../../widgets/HMBPromptLibraryScopedBindingWidget.js',import.meta.url),'utf8');
const css=source.replace(/\r\n/g,'\n').match(/includeStyle \? `<style>\n([\s\S]*?)<\/style>` : ""/);
assert.ok(css);
const dashboardCss=css[1];
const soundBodies=[...dashboardCss.matchAll(/\.sound-card\s+\.group-body\s*\{([^}]+)\}/g)];
assert.deepEqual(soundBodies.map(match => match[1].trim()), ['padding:8px;display:flex;flex-direction:column;gap:8px'],
  'The Sound body retains its layout across dashboard paints.');
assert.match(dashboardCss,/--hmb-shot-accent:#F472B6/,'Default Shot palette stays pink.');
assert.match(dashboardCss,/\.topbar\{[^}]*height:68px/,'The integrated header retains its approved height.');
assert.match(dashboardCss,/@container\s*\(max-width:\s*930px\)/,'Narrow dashboard layout remains available.');
assert.match(dashboardCss,/\[data-hmb-native-identity\][\s\S]*?\[data-hmb-native-actions\]/,'Native title and action slots stay styled.');
const instrumented=source
 .replace('export function normalizeState(input) {','export function normalizeState(input) { globalThis.__hmbPaintNormalizeCalls=(globalThis.__hmbPaintNormalizeCalls||0)+1;')
 .replace('function hmbPromptManualSourceFingerprint(item, kind, coarse = false) {',
   'function hmbPromptManualSourceFingerprint(item, kind, coarse = false) { if (kind === "image") globalThis.__hmbFingerprintCalls++;')
 +'\nexport {hmbMeasurePromptHostHeights,hmbApplyDashboardHostSizing,hmbStoreGroupHeight,hmbApplyExactGroupFlex};';
const widget=await import('data:text/javascript;base64,'+Buffer.from(instrumented).toString('base64'));
const saved={document:globalThis.document,window:globalThis.window};const events=[];
const make=(name,top,height,parent=null)=>{
 const values={},classes=new Set();const element={name,parentElement:parent,className:'sdk-wrapper',dataset:{},clientHeight:height,offsetHeight:height,getAttribute(){return null;},getBoundingClientRect(){events.push('read:'+name);return {top,height:this.offsetHeight*2,bottom:top+this.offsetHeight*2};},classList:{add(...names){names.forEach(name=>classes.add(name));},remove(...names){names.forEach(name=>classes.delete(name));},contains(name){return classes.has(name);},toggle(name,force){const next=force===undefined?!classes.has(name):Boolean(force);if(next)classes.add(name);else classes.delete(name);return next;}},querySelector(){return null;}};
 element.style=new Proxy(values,{set(owner,key,value){events.push('write:'+name+':'+String(key));owner[key]=value;return true;}});return element;
};
try{
 const shell=make('shell',40,1350);shell.className='react-flow__node';
 const outer=make('outer',380,0,shell),inner=make('inner',440,0,outer),host=make('host',500,0,inner);
 globalThis.document={body:{},documentElement:{}};
 globalThis.window={getComputedStyle(){events.push('computed:shell');return {paddingBottom:'8px',borderBottomWidth:'2px'};}};
 const measured=widget.hmbMeasurePromptHostHeights(host);
 assert.deepEqual([...measured.heights].map(([el,height])=>[el.name,height]),[['host',1102],['inner',1132],['outer',1162]]);
 assert.equal(events.filter(value=>value==='read:shell').length,1,'Share one shell rectangle for scale and all wrapper heights.');
 assert.equal(events.filter(value=>value==='computed:shell').length,1);
 events.length=0;assert.equal(widget.hmbApplyDashboardHostSizing(host,{multi_shot_enabled:true}),true);
 const firstWrite=events.findIndex(value=>value.startsWith('write:'));
 assert.ok(firstWrite>0);assert.equal(events.slice(firstWrite).some(value=>value.startsWith('read:')||value.startsWith('computed:')),false,'No host read after a sizing write in the same pass.');
 assert.equal(host.style.height,'1102px');assert.equal(inner.style.height,'1132px');assert.equal(outer.style.height,'1162px');
 const before=JSON.stringify(shell.style);shell.clientHeight=1600;shell.offsetHeight=1600;events.length=0;
 assert.equal(widget.hmbApplyDashboardHostSizing(host,{multi_shot_enabled:true}),true);
 assert.equal(host.style.height,'1352px','The next pass must read a resized host afresh.');
 assert.equal(JSON.stringify(shell.style),before,'Sizing never changes the native node or canvas.');
 events.length=0;
 assert.equal(widget.hmbApplyDashboardHostSizing(host,{multi_shot_enabled:true}),false);
 assert.ok(events.every(value=>!value.startsWith('write:')),'An unchanged fit does not need scroll restoration.');
 let storedWrites=0;host.dataset=new Proxy({},{set(owner,key,value){storedWrites++;owner[key]=value;return true;}});
 widget.hmbStoreGroupHeight(host,'imageSources',300);for(let i=0;i<30;i++)widget.hmbStoreGroupHeight(host,'imageSources',300);
 assert.equal(storedWrites,1,'Same stored height does not invalidate attribute-based styles.');
 const card=make('card',0,0);card.getAttribute=name=>name==='data-group-id'?'imageSources':null;
 assert.equal(widget.hmbApplyExactGroupFlex(card,300),true);
 events.length=0;for(let i=0;i<30;i++)assert.equal(widget.hmbApplyExactGroupFlex(card,300),false);
 assert.deepEqual(events,[],'Unchanged group dimensions do not rewrite inline styles.');
}finally{for(const [key,value]of Object.entries(saved)){if(value===undefined)delete globalThis[key];else globalThis[key]=value;}}
const archivedShot = '11111111-1111-4111-8111-111111111111/22222222-2222-4222-8222-222222222222';
const archivedValue = JSON.stringify({text:{SCENE_CONTEXT:'Remember this inactive shot'}});
const state=widget.normalizeState({source_sync_revision:4,ui_edit_revision:7,
 shot_documents:{[archivedShot]:archivedValue},
 images:Array.from({length:50},(_,index)=>({slot:index+1,label:'Image '+index,present:true})),
 videos:Array.from({length:10},(_,index)=>({slot:index+1,label:'Video '+index,present:true}))});
const retained={__hmbPromptCurrentSourceSyncRevision:4,__hmbPromptCurrentUiEditRevision:7,__hmbPromptLatestLocalUiEditRevision:7,__hmbPromptLatestLocalStateValue:JSON.stringify(state)};
globalThis.__hmbPaintNormalizeCalls=0;const parsed={};
assert.equal(widget.hmbConsumePendingPromptStateEcho(retained,{value:JSON.stringify(state)},state,parsed),false);
assert.equal(globalThis.__hmbPaintNormalizeCalls,1,'Byte-identical reply needs only the incoming normalization.');
assert.equal(parsed.state.images.length,50);assert.equal(parsed.state.videos.length,10);
const stale=structuredClone(state);stale.images[0].label='Delayed old ownership';
assert.equal(widget.hmbConsumePendingPromptStateEcho(retained,{value:JSON.stringify(stale)},state,{}),true);
assert.equal(retained.__hmbPromptLastConsumedEchoWasStale,true,'Bounded normalization preserves semantic stale-echo protection.');
const incompatibleArchive = structuredClone(state);
incompatibleArchive.shot_documents[archivedShot] = JSON.stringify({text:{SCENE_CONTEXT:'Wrong inactive shot'}});
assert.equal(widget.hmbConsumePendingPromptStateEcho(retained,{value:JSON.stringify(incompatibleArchive)},state,{}),true);
assert.equal(retained.__hmbPromptLastConsumedEchoWasStale,true,'Equal revisions cannot replace an inactive document.');
assert.equal(widget.hmbConsumePendingPromptStateEcho(retained,{value:JSON.stringify(state,null,2)},state,{}),false);
assert.equal(retained.__hmbPromptLastConsumedEchoWasStale,false,'Different transport formatting is not a stale document.');
const {shot_documents:documents,...body}=state;
const splitRetained={...retained,__hmbPromptLatestLocalStateValue:undefined,
  __hmbPromptLastPaintedValue:{body:JSON.stringify(body),documents:{...documents}}};
globalThis.__hmbPaintNormalizeCalls=0;
const delayed=JSON.stringify(stale);
for (let i=0;i<10;i++) {
  assert.equal(widget.hmbConsumePendingPromptStateEcho(splitRetained,{value:delayed},state,{}),true);
  assert.equal(splitRetained.__hmbPromptLastConsumedEchoWasStale,true);
}
assert.equal(globalThis.__hmbPaintNormalizeCalls,11,'Ten delayed echoes read one shared navigation checkpoint.');
const revisedArchive=JSON.stringify(incompatibleArchive);
assert.equal(widget.hmbConsumePendingPromptStateEcho(splitRetained,{value:revisedArchive},state,{}),true);
splitRetained.__hmbPromptLastPaintedValue={body:JSON.stringify(body),documents:{...incompatibleArchive.shot_documents}};
assert.equal(widget.hmbConsumePendingPromptStateEcho(splitRetained,{value:revisedArchive},state,{}),false,
  'A replacement checkpoint must adopt the new archived shot.');
assert.equal(widget.hmbConsumePendingPromptStateEcho(splitRetained,{value:JSON.stringify(state)},state,{}),true,
  'The previous archive must now be stale.');
delete globalThis.__hmbPaintNormalizeCalls;
const priorRows=widget.normalizeState({images:Array.from({length:50},(_,index)=>({
 slot:index+1,label:`Manual ${index}`,present:true,manual:true,
}))});
const previousKeys=priorRows.images.map(row=>widget.hmbPromptSourceIdentity(row,"image"));
const reordered=widget.normalizeState({images:[...priorRows.images].reverse().map((row,index)=>({ ...row,slot:index+1 }))});
globalThis.__hmbFingerprintCalls=0;
widget.hmbReconcilePromptSourceIdentities(priorRows,reordered);
assert.deepEqual(reordered.images.map(row=>widget.hmbPromptSourceIdentity(row,"image")),[...previousKeys].reverse());
assert.ok(globalThis.__hmbFingerprintCalls<=100,"Reordering 50 manual rows must not serialize the same previous row repeatedly.");
delete globalThis.__hmbFingerprintCalls;
const require=createRequire(import.meta.url);let playwright;
try{playwright=require('playwright');}catch{playwright=require(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));}
const browser=await playwright.chromium.launch({headless:true,executablePath:process.env.HMB_WIDGET_TEST_BROWSER||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
let external=0;const errors=[];
try{
 const page=await browser.newPage();page.on('pageerror',error=>errors.push(error.message));await page.route('**/*',route=>{external++;return route.abort();});
 await page.setContent('<!doctype html><meta charset="utf-8"><div id="host"></div>');
 const result=await page.evaluate(async code=>{
  const widget=await import('data:text/javascript;base64,'+btoa(unescape(encodeURIComponent(code))));
  const owner=document.querySelector('#host');
  const section=label=>{const el=document.createElement('section');el.innerHTML=`<h3>Sources</h3><div class="source-scrollbox"><div class="source-header">Header</div><div class="source-row image" data-source-key="stable-source"><input value="${label}"><select><option value="a">A</option><option value="b">B</option></select></div></div>`;return el;};
  const live=section('old');owner.append(live);const next=section('new'),row=live.querySelector('.source-row'),stagedInput=next.querySelector('input');
  const stableSelect=live.querySelector('select');
  stableSelect.classList.add('nodrag','nopan');
  stableSelect.setAttribute('data-hmb-base-disabled','0');
  if(!widget.hmbPatchPromptSourceSection(live,next))throw Error('Source patch did not apply');
  const adopted=live.querySelector('input')===stagedInput,retained=live.querySelector('.source-row')===row;
  const select=live.querySelector('select'),options=[...select.options];select.focus();
  const latest=section('latest');latest.querySelector('select').innerHTML='<option value="changed">Changed authoritative option</option>';
  widget.hmbPatchPromptSourceSection(live,latest);
  const focused=document.activeElement===select;
  const sameSelect=select===live.querySelector('select');
  const sameOptions=options.length===select.options.length&&options.every((option,index)=>select.options[index]===option);
  select.blur();
  const afterClose=section('latest');
  afterClose.querySelector('select').innerHTML='<option value="changed">Changed authoritative option</option>';
  widget.hmbPatchPromptSourceSection(live,afterClose);
  const authoritativeOptions=Array.from(live.querySelector('select').options,option=>option.value);
  const stale=section('stale');owner.append(stale);
  const staleSelect=stale.querySelector('select');
  staleSelect.value='b';
  widget.hmbPatchPromptSourceSection(stale,section('authoritative'));
  const restoredInactiveValue=stale.querySelector('select').value;
  return {adopted,retained,label:live.querySelector('input').value,untouchedNeighbor:stableSelect===select,
    sameSelect,sameOptions,focused,authoritativeOptions,restoredInactiveValue};
 },source);
 assert.deepEqual(result,{adopted:true,retained:true,label:'latest',untouchedNeighbor:true,
   sameSelect:true,sameOptions:true,focused:true,authoritativeOptions:['changed'],restoredInactiveValue:'a'});
 assert.deepEqual(errors,[]);assert.equal(external,0);
}finally{await browser.close();}
console.log('HMB Prompt batched paint: PASS (shared host reads before writes, fresh resize geometry, idempotent dimensions, bounded normalization with stale ACK, staged-node adoption, focused native select/options retained, approved CSS unchanged; external 0)');
