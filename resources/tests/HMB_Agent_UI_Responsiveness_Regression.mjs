import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const source=fs.readFileSync(path.join(root,'widgets/HMBAgentLibraryWidget.js'),'utf8');
const require=createRequire(import.meta.url);let playwright;
try{playwright=require('playwright');}catch{playwright=require(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));}
const out=process.env.HMB_TEST_REPORT_DIR||path.join(root,'reports/ui-responsive-v804-20261015/agent-audit');fs.mkdirSync(out,{recursive:true});
const receipt={schema:'hmb-agent-ui-responsiveness',source_sha256:crypto.createHash('sha256').update(source).digest('hex'),cases:[],external_requests:0,model_calls:0,render_calls:0};
const browser=await playwright.chromium.launch({headless:true,executablePath:process.env.HMB_WIDGET_TEST_BROWSER||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'});
try{
 const page=await browser.newPage({viewport:{width:820,height:800}});const errors=[];
 page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',route=>{receipt.external_requests++;return route.abort();});
 // Match the installed editor's native parameter-row contract. Pending Shot
 // protection intentionally excludes the node header and canvas, not this body.
 await page.setContent('<!doctype html><meta charset="utf-8"><style>body{background:#101019;font-family:system-ui;color:white;margin:20px}.mount{width:720px;margin:6px 0}#native{background:#252535;padding:20px}</style><section id="sdk" class="react-flow__node"><div id="row1" class="mount"></div><div id="row2" class="mount"></div><div id="row3" class="mount"></div><div id="row4" class="mount"></div><div id="row5" class="mount"></div><div id="native" data-parameter-name="prompt" data-param-node="Synthetic Agent">SDK-owned original native body<input id="native-input" value="Authored Shot 1"><button id="native-run">Native Run</button></div></section>');
 await page.evaluate(async code=>{
  window.widget=await import(`data:text/javascript;base64,${btoa(unescape(encodeURIComponent(code)))}`);
  window.selected=1;window.expanded=true;window.acks={};window.statuses={};window.calls=[];window.requests=[];window.command=null;window.frames=0;window.timing={};window.frameActive=true;
  const frame=()=>{if(!frameActive)return;frames++;requestAnimationFrame(frame);};requestAnimationFrame(frame);
  window.rows=[1,2,3,4,5].map(n=>document.querySelector(`#row${n}`));window.body=document.querySelector('#native');
  window.locks=[];
  window.value=n=>({schema:'hmb-agent-shot-row',version:1,shot_edit_locks:locks,shot:{channel_uuid:'latency-channel',shot_uuid:`shot-${n}`,number:n,name:`Authored asset ${n}`,revision:1},selected:selected===n,expanded:selected===n&&expanded,status:statuses[n]||'',request_id:acks[n]||''});
  window.onRow=next=>{timing.dispatch_ms=performance.now()-timing.start;timing.dispatch_frame=frames;calls.push(structuredClone(next));return new Promise((resolve,reject)=>{command={next,resolve,reject};requests.push(command);});};
  window.handles=rows.map((row,i)=>widget.default(row,{value:value(i+1),onChange:onRow}));
  window.sync=()=>{handles.forEach((handle,i)=>handle.update({value:value(i+1),onChange:onRow}));body.hidden=!expanded;rows[selected-1].after(body);};
  window.ack=(index=requests.length-1)=>{const {next,resolve}=requests[index];const n=next.shot.number;if(next.action.kind==='select'){expanded=next.action.expanded;selected=n;}acks[n]=next.action.request_id;sync();resolve();command=null;};
  sync();window.originalRows=rows.map(row=>row.firstElementChild);window.originalInput=document.querySelector('#native-input');window.nativeRuns=0;document.querySelector('#native-run').addEventListener('click',()=>nativeRuns++);
 },source);
 const only = await page.evaluate(async () => {
   const host = document.body.appendChild(document.createElement('div'));
   const submissions = [];
   const button = () => host.querySelector('.agent-only-run');
   const mode = () => host.querySelector('.agent-mode');
   const status = () => host.querySelector('.agent-publication-status').textContent;
   const props = (value = {}, disabled = false, writer = 'original') => ({
     value: {execution_mode: 'only', ...value}, disabled,
     onChange: next => new Promise((resolve, reject) => {
       submissions.push({action:next.action, writer, resolve, reject, duringCallback:status()});
     }),
   });
   let handle = widget.default(host, props());
   const originalButton = button();
   originalButton.click();
   const immediate = {calls:submissions.length, status:status(), disabled:button().disabled,
     modeLocked:mode().disabled, busy:button().getAttribute('aria-busy'), duringCallback:submissions[0].duringCallback};
   for (let n=1; n<=20; n++) {
     // Elapsed time changes the dashboard signature even when execution has not started.
     handle.update(props({execution_elapsed_seconds:n}, false, 'updated'));
     button().click();
   }
   const pending = {calls:submissions.length, sameButton:button()===originalButton, status:status()};
   // An already queued change must not bypass the newly disabled selector.
   mode().value = 'shot';
   mode().dispatchEvent(new Event('change',{bubbles:true}));
   const userSwitch = {value:mode().value, locked:mode().disabled, calls:submissions.length};
   // The host can still project an independent Shot. Returning to Only or
   // replaying a complete execution cycle cannot acknowledge the Promise.
   handle.update(props({execution_mode:'shot'}));
   const otherShot = button().hidden && !mode().disabled && !status().includes('전달 중');
   handle.update(props());
   button().click();
   const hostSwitch = {calls:submissions.length, locked:mode().disabled && button().disabled, otherShot};
   handle.update(props({execution_phase:'running'}));
   handle.update(props());
   button().click();
   const replay = {calls:submissions.length, locked:mode().disabled && button().disabled};
   handle.update(props({}, true));
   submissions[0].resolve();
   await Promise.resolve();
   const locked = button().disabled && mode().disabled;
   handle.update(props({}, false, 'updated'));
   button().click();
   const retry = submissions.at(-1);
   retry.reject(new Error('offline transport'));
   await Promise.resolve();
   const rejected = {disabled:button().disabled, modeLocked:mode().disabled, status:status(), writer:retry.writer};
   button().click();
   handle.update(props({shot_states:{other:'running'}}));
   submissions.at(-1).resolve();
   await Promise.resolve();
   const workerLocked = button().disabled && mode().disabled;
   handle.update(props());
   button().click();
   handle.update(props({execution_phase:'running'}));
   submissions.at(-1).reject(new Error('late transport rejection'));
   await Promise.resolve();
   const executing = {disabled:button().disabled, status:status()};
   handle.update(props());
   button().click();
   handle.update(props({execution_mode:'shot'}));
   const shotStatus = status();
   submissions.at(-1).reject(new Error('old Only'));
   await Promise.resolve();
   const shotPreserved = button().hidden && status()===shotStatus;
   handle.update(props());
   button().click();
   const previous = submissions.at(-1);
   handle.cleanup();
   handle = widget.default(host, props());
   button().click();
   previous.reject(new Error('retired mount'));
   await Promise.resolve();
   const remounted = {disabled:button().disabled, status:status()};
   submissions.at(-1).resolve();
   await Promise.resolve();
   const delivered = {disabled:button().disabled, modeLocked:mode().disabled, status:status()};
   handle.update({...props(), onChange(){throw Error('synchronous rejection');}});
   button().click();
   const synchronous = {disabled:button().disabled, status:status()};
   handle.cleanup();
   host.remove();
   return {immediate, pending, userSwitch, hostSwitch, replay, locked, rejected, workerLocked, executing, shotPreserved,
     remounted, delivered, synchronous, actions:submissions.map(entry=>entry.action)};
 });
 receipt.only_run = {immediate:only.immediate, after_20_updates:only.pending, host_locked:only.locked, worker_locked:only.workerLocked,
   user_switch:only.userSwitch, host_switch:only.hostSwitch, execution_replay:only.replay};
 assert.deepEqual(only.immediate,{calls:1,status:'전달 중…',disabled:true,modeLocked:true,busy:'true',duringCallback:'전달 중…'});
 assert.deepEqual(only.pending,{calls:1,sameButton:true,status:'전달 중…'});
 assert.deepEqual(only.userSwitch,{value:'only',locked:true,calls:1});
 assert.deepEqual(only.hostSwitch,{calls:1,locked:true,otherShot:true});
 assert.deepEqual(only.replay,{calls:1,locked:true});
 assert.equal(only.locked,true);
 assert.deepEqual(only.rejected,{disabled:false,modeLocked:false,status:'Agent 실행 요청 실패',writer:'updated'});
 assert.equal(only.workerLocked,true);
 assert.deepEqual(only.executing,{disabled:true,status:'Agent 실행 중…'});
 assert.equal(only.shotPreserved,true);
 assert.deepEqual(only.remounted,{disabled:true,status:'전달 중…'});
 assert.deepEqual(only.delivered,{disabled:false,modeLocked:false,status:''});
 assert.deepEqual(only.synchronous,{disabled:false,status:'Agent 실행 요청 실패'});
 assert.equal(only.actions.length,7);
 assert.equal(new Set(only.actions.map(action=>action.request_id)).size,7);
 assert.ok(only.actions.every(action=>action.kind==='run_only' && /^[a-f0-9]{32}$/.test(action.request_id)));
 receipt.cases.push('Only shows immediate delivery, blocks repeated submissions during changing echoes, and honors the latest writer, locks, execution, Shot and mount.');
 receipt.cases.push('A pending Only request survives mode and execution replays without preventing a separate Shot from using its selector.');
 const renderLock=await page.evaluate(()=>{
   const lock={channel_uuid:'latency-channel',shot_uuid:'shot-1'};
   const update=(n,status,proof)=>handles[n-1].update({value:{...value(n),status,
     shot_edit_locks:[lock],stage_completed:proof},onChange:onRow});
   update(1,'running',true);update(2,'succeeded',true);
   const busy=rows[0].querySelector('.agent-shot-row'),other=rows[1].querySelector('.agent-shot-row');
   const observed=[busy.dataset.stageCompleted,busy.querySelector('.agent-row-status').textContent,
     busy.querySelector('.agent-shot-run').disabled,busy.querySelector('.agent-shot-tab').disabled,
     body.inert,other.dataset.stageCompleted,other.querySelector('.agent-shot-run').disabled];
   update(1,'succeeded',true);
   const badge=busy.querySelector('.agent-row-number');
   observed.push(badge.dataset.hmbShotCheck,badge.textContent,badge.title,getComputedStyle(badge,'::before').content,
     getComputedStyle(badge,'::before').color,getComputedStyle(busy).filter,
     busy.querySelector('.agent-row-status').textContent,other.querySelector('.agent-row-number').dataset.hmbShotCheck);
   sync();return [...observed,body.inert];
 });
 assert.deepEqual(renderLock,['false','로동중... 수정불가',true,false,true,'true',false,
   'true','01','완료','"✓"','rgb(74, 222, 128)','grayscale(1)','로동중... 수정불가','true',false]);
 receipt.cases.push('Only the generating Shot locks its native body and Run. Worker progress never receives a completed stage.');
 const incremental=await page.evaluate(async()=>{
   const host=document.querySelector('#sdk');
   const row=rows[0].querySelector('.agent-row-status');
   const lock={channel_uuid:'latency-channel',shot_uuid:'shot-1'};
   handles[0].update({value:{...value(1),status:'running',shot_edit_locks:[lock]},onChange:onRow});
   await Promise.resolve();
   let scans=0;
   const query=host.querySelectorAll;
   host.querySelectorAll=function(selector){if(selector==='[data-parameter-name]')scans++;return query.call(this,selector);};
   const wrapper=document.createElement('div');
   wrapper.innerHTML='<div data-parameter-name="model" style="filter:opacity(0.9)"></div><div data-parameter-name="other"></div>';
   const [model,extra]=wrapper.children;
   const result=[];
   try {
     for(let i=0;i<20;i++){row.textContent=String(i);await Promise.resolve();}
     host.append(wrapper);await Promise.resolve();
     result.push(scans,model.inert,extra.inert);
     extra.dataset.parameterName='additional_context';model.dataset.parameterName='other';await Promise.resolve();
     result.push(model.inert,model.style.filter,extra.inert);
     wrapper.remove();await Promise.resolve();
     result.push(extra.inert);
   } finally { delete host.querySelectorAll;wrapper.remove();sync(); }
   return result;
 });
 assert.deepEqual(incremental,[0,true,false,false,'opacity(0.9)',true,false]);
 receipt.cases.push('20 progress updates trigger no full parameter scan. Newly mounted, renamed, and detached native rows respect the active lock.');
 const immediate=await page.evaluate(()=>{
  window.canvasSelections=0;
  document.querySelector('#sdk').addEventListener('click',()=>canvasSelections++);
  rows[0].querySelector('.agent-shot-indicator').click();
  rows[0].querySelector('.agent-shot-tab b').click();
  timing={start:performance.now(),start_frame:frames};rows[3].querySelector('.agent-shot-tab').click();
  const visual_ms=performance.now()-timing.start;
  return {visual_ms,calls:calls.length,active:rows[3].querySelector('.agent-shot-row').dataset.active,expanded:rows[3].querySelector('.agent-shot-tab').getAttribute('aria-expanded'),allBlocked:rows.every(row=>row.querySelector('.agent-shot-run').disabled),nativeOwner:body.previousElementSibling.id,nativeValue:originalInput.value};
 });
 assert.equal(immediate.calls,1);assert.equal(immediate.active,'true');assert.equal(immediate.expanded,'true');assert.equal(immediate.allBlocked,true);assert.equal(immediate.nativeOwner,'row1');assert.equal(immediate.nativeValue,'Authored Shot 1');
 assert.equal(await page.evaluate(()=>canvasSelections),0);
 const firstFrame=await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>resolve({calls:calls.length,active:rows[3].querySelector('.agent-shot-row').dataset.active}))));
 assert.equal(firstFrame.active,'true');
 await page.waitForFunction(()=>calls.length===1);
 const dispatch=await page.evaluate(()=>({...timing,frame_delta:timing.dispatch_frame-timing.start_frame}));
 assert.equal(dispatch.frame_delta,0,JSON.stringify(dispatch));
 receipt.latency={visual_ms:immediate.visual_ms,dispatch_ms:dispatch.dispatch_ms,paint_frames_before_dispatch:dispatch.frame_delta};
 receipt.cases.push('Immediate selected color/chevron and one same-turn dispatch; original native editor/input remains on its acknowledged Shot');
 const stale=await page.evaluate(()=>{
  for(let n=0;n<50;n++)sync();rows[1].querySelector('.agent-shot-tab').click();rows[3].querySelector('.agent-shot-run').click();
  command.resolve();return {calls:calls.length,active:rows[3].querySelector('.agent-shot-row').dataset.active,blocked:rows.every(row=>row.querySelector('.agent-shot-run').disabled),nativeOwner:body.previousElementSibling.id};
 });
 assert.deepEqual(stale,{calls:1,active:'true',blocked:true,nativeOwner:'row1'});
 await page.evaluate(()=>originalInput.focus());await page.keyboard.type('WRONG SHOT');
 const guarded=await page.evaluate(()=>{document.querySelector('#native-run').click();const event=new InputEvent('beforeinput',{bubbles:true,cancelable:true,data:'wrong'});originalInput.dispatchEvent(event);return {text:originalInput.value,runs:nativeRuns,inputPrevented:event.defaultPrevented};});
 assert.deepEqual(guarded,{text:'Authored Shot 1',runs:0,inputPrevented:true});
 await page.evaluate(()=>ack());
 assert.equal(await page.evaluate(()=>body.previousElementSibling.id),'row4');assert.equal(await page.evaluate(()=>rows.some(row=>row.querySelector('.agent-shot-run').disabled)),false);
 receipt.cases.push('50 stale echoes and resolved delivery promise cannot release the channel lease; cross-Shot click/Run cannot overtake matching native ACK');
 const released=await page.evaluate(()=>{document.querySelector('#native-run').click();const event=new InputEvent('beforeinput',{bubbles:true,cancelable:true});originalInput.dispatchEvent(event);return {runs:nativeRuns,inputPrevented:event.defaultPrevented};});
 assert.deepEqual(released,{runs:1,inputPrevented:false});receipt.cases.push('Pending native input, paste/keyboard and native Run events are guarded until exact ACK, then the original editor is usable again');
 assert.equal(await page.evaluate(()=>canvasSelections),1);
 receipt.cases.push('Shot labels and indicators do not select the enclosing Flow node. Other native clicks still reach the host.');
 const late=await page.evaluate(()=>{const old=value(4);old.selected=false;old.expanded=false;old.request_id='';handles[3].update({value:old,onChange:onRow});return rows[3].querySelector('.agent-shot-row').dataset.active;});
 assert.equal(late,'true');receipt.cases.push('Late unacknowledged row echo cannot undo an accepted selection');
 await page.evaluate(()=>{locks=[value(3).shot];sync();});
 const lockedRow=page.locator('#row3');
 assert.equal(await lockedRow.locator('.agent-shot-run').isDisabled(),true);
 await page.evaluate(()=>{timing={start:performance.now(),start_frame:frames};rows[2].querySelector('.agent-shot-tab').click();});
 await page.waitForFunction(()=>calls.length===2);
 await page.evaluate(()=>{command.reject(new Error('Rejected offline switch'));command=null;});
 await page.waitForFunction(()=>rows[2].querySelector('.agent-shot-run').getAttribute('aria-label')==='Refresh Agent Shot');
 assert.equal(await page.evaluate(()=>rows[3].querySelector('.agent-shot-row').dataset.active),'true');assert.equal(await page.evaluate(()=>rows[2].querySelector('.agent-shot-row').dataset.active),'false');
 assert.equal(await page.evaluate(()=>body.previousElementSibling.id),'row4');assert.equal(await page.locator('#native-input').inputValue(),'Authored Shot 1');
 assert.equal(await page.evaluate(()=>rows[2].querySelector('.agent-shot-tab').disabled),true);
 assert.equal(await page.locator('#sdk .agent-shot-run:enabled').count(),1,'Only the owner may recover a failed request');
 assert.equal(await page.locator('#sdk .agent-shot-reset:enabled').count(),0);
 assert.equal(await lockedRow.getByRole('button',{name:'Refresh Agent Shot'}).isEnabled(),true);
 await page.evaluate(()=>{timing={start:performance.now(),start_frame:frames};});
 await lockedRow.getByRole('button',{name:'Refresh Agent Shot'}).click();
 await page.waitForFunction(()=>calls.length===3);assert.equal(await page.evaluate(()=>calls.at(-1).action.kind),'refresh');
 await page.evaluate(()=>ack());assert.equal(await page.evaluate(()=>selected),4);
 assert.equal(await page.evaluate(()=>rows[2].querySelector('.agent-shot-tab').disabled),false);
 assert.equal(await page.locator('#sdk .agent-shot-tab:enabled').count(),5,'A refresh releases the channel without unlocking the render');
 assert.equal(await lockedRow.locator('.agent-shot-run').isDisabled(),true);
 assert.equal(await lockedRow.locator('.agent-shot-reset').isDisabled(),true);
 assert.deepEqual(await page.evaluate(()=>calls.map(v=>v.action.kind)),['select','select','refresh']);
 await page.evaluate(()=>{locks=[];sync();});
 assert.equal(await lockedRow.locator('.agent-shot-run').isEnabled(),true);
 receipt.cases.push('Render lock permits only owner refresh after a failed switch and keeps run/reset blocked after ACK');
 receipt.cases.push('Rejected switch restores canonical highlight and keeps editing guarded until explicit read-only refresh acknowledges the actual old Shot; no Run replay');
 await page.evaluate(()=>{timing={start:performance.now(),start_frame:frames};rows[3].querySelector('.agent-shot-run').click();});
 await page.waitForFunction(()=>calls.length===4);assert.equal(await page.evaluate(()=>calls.at(-1).action.kind),'run_selected');
 await page.evaluate(()=>{statuses[4]='running';ack();});
 await page.evaluate(()=>{timing={start:performance.now(),start_frame:frames};rows[3].querySelector('.agent-shot-run').click();});
 await page.waitForFunction(()=>calls.length===5);assert.equal(await page.evaluate(()=>calls.at(-1).action.kind),'cancel_selected');
 await page.evaluate(()=>{statuses[4]='cancelled';ack();});
 receipt.cases.push('Explicit Run and Cancel dispatch once for exactly the selected canonical Shot; no inference or render occurs on selection');
 const stable=await page.evaluate(async()=>{
  sync();await Promise.resolve();let mutations=0;const observer=new MutationObserver(records=>mutations+=records.length);observer.observe(document.querySelector('#sdk'),{subtree:true,attributes:true,childList:true,characterData:true});const before=calls.length;
  for(let n=0;n<300;n++)handles.forEach((handle,i)=>handle.update({value:structuredClone(value(i+1)),onChange:onRow}));
  await Promise.resolve();observer.disconnect();return {mutations,calls:calls.length-before,sameRows:rows.every((row,i)=>row.firstElementChild===originalRows[i]),sameInput:originalInput===document.querySelector('#native-input')};
 });
 assert.deepEqual(stable,{mutations:0,calls:0,sameRows:true,sameInput:true});receipt.cases.push('300 same-state updates: zero DOM mutations, commands, field remounts or native input replacement');
 await page.evaluate(()=>{
  const timer=window.setTimeout;window.setTimeout=(callback,ms,...args)=>{if(ms===15000)window.expirePending=callback;return timer(callback,ms,...args);};
  timing={start:performance.now(),start_frame:frames};rows[1].querySelector('.agent-shot-tab').click();window.setTimeout=timer;
 });
 await page.waitForFunction(()=>calls.length===6);
 const expired=await page.evaluate(()=>{expirePending();return {calls:calls.length,blocked:rows.some(row=>row.querySelector('.agent-shot-run').disabled),selected:rows[3].querySelector('.agent-shot-row').dataset.active,warning:rows[1].querySelector('.agent-row-status').textContent,title:rows[1].querySelector('.agent-shot-run').title};});
 assert.equal(expired.calls,6);assert.equal(expired.blocked,true);assert.equal(expired.selected,'true');assert.equal(expired.warning,'응답 확인 필요');assert.match(expired.title,/다시 실행하지/);
 const timeoutGuard=await page.evaluate(()=>{document.querySelector('#native-run').click();const event=new InputEvent('beforeinput',{bubbles:true,cancelable:true});originalInput.dispatchEvent(event);return {runs:nativeRuns,inputPrevented:event.defaultPrevented,refreshEnabled:!rows[1].querySelector('.agent-shot-run').disabled};});
 assert.deepEqual(timeoutGuard,{runs:1,inputPrevented:true,refreshEnabled:true});
 await page.evaluate(()=>{timing={start:performance.now(),start_frame:frames};rows[1].querySelector('.agent-shot-run').click();});
 await page.waitForFunction(()=>calls.length===7);assert.equal(await page.evaluate(()=>calls.at(-1).action.kind),'refresh');
 await page.evaluate(()=>ack());assert.equal(await page.evaluate(()=>body.previousElementSibling.id),'row4');
 assert.equal(await page.evaluate(()=>rows[1].querySelector('.agent-row-status').textContent),'');
 const oldEcho=await page.evaluate(()=>{const late={...value(2),selected:true,expanded:true,request_id:requests[5].next.action.request_id};handles[1].update({value:late,onChange:onRow});return {target:rows[1].querySelector('.agent-shot-row').dataset.active,actual:rows[3].querySelector('.agent-shot-row').dataset.active,owner:body.previousElementSibling.id};});
 assert.deepEqual(oldEcho,{target:'false',actual:'true',owner:'row4'});
 receipt.cases.push('Missing ACK keeps native editing/Run quarantined; same-size refresh submits only a fresh read-only nonce and accepts canonical A instead of insisting on requested B; stale original ACK cannot undo it');
 await page.evaluate(()=>{
  const timer=window.setTimeout;window.setTimeout=(callback,ms,...args)=>{if(ms===15000)window.expirePending=callback;return timer(callback,ms,...args);};
  timing={start:performance.now(),start_frame:frames};rows[4].querySelector('.agent-shot-tab').click();window.setTimeout=timer;
 });
 await page.waitForFunction(()=>calls.length===8);
 const originalWins=await page.evaluate(async()=>{expirePending();rows[4].querySelector('.agent-shot-run').click();ack(7);await new Promise(resolve=>setTimeout(resolve,180));return {calls:calls.length,owner:body.previousElementSibling.id,blocked:rows.some(row=>row.querySelector('.agent-shot-run').disabled)};});
 assert.deepEqual(originalWins,{calls:9,owner:'row5',blocked:false});receipt.cases.push('Original exact ACK retires the immediate read-only refresh; no replay or permanent lock');
 await page.evaluate(()=>{
  const timer=window.setTimeout;window.setTimeout=(callback,ms,...args)=>{if(ms===15000)window.expirePending=callback;return timer(callback,ms,...args);};
  timing={start:performance.now(),start_frame:frames};rows[1].querySelector('.agent-shot-tab').click();window.setTimeout=timer;
 });
 await page.waitForFunction(()=>calls.length===10);await page.evaluate(()=>{expirePending();rows[1].querySelector('.agent-shot-run').click();});
 await page.waitForFunction(()=>calls.length===11);await page.evaluate(()=>ack(9));
 await page.evaluate(()=>rows[2].querySelector('.agent-shot-tab').click());await page.waitForFunction(()=>calls.length===12);await page.evaluate(()=>ack(11));
 const retiredRefresh=await page.evaluate(()=>{const stale={...value(2),selected:true,expanded:true,request_id:requests[10].next.action.request_id};handles[1].update({value:stale,onChange:onRow});return {selected:rows.flatMap((row,i)=>row.querySelector('[aria-pressed="true"]')?[i+1]:[]),owner:body.previousElementSibling.id,blocked:rows.some(row=>row.querySelector('.agent-shot-run').disabled)};});
 assert.deepEqual(retiredRefresh,{selected:[3],owner:'row3',blocked:false});receipt.cases.push('Original ACK after refresh dispatch releases its confirmed view; a later retired refresh ACK cannot overwrite a subsequent accepted Shot');
 const cleanup=await page.evaluate(async()=>{
  const before=calls.length;timing={start:performance.now(),start_frame:frames};rows[4].querySelector('.agent-shot-tab').click();handles[4].cleanup();await new Promise(resolve=>setTimeout(resolve,180));return {calls:calls.length-before,blocked:rows.slice(0,4).some(row=>row.querySelector('.agent-shot-run').disabled)};
 });
 assert.deepEqual(cleanup,{calls:1,blocked:false});receipt.cases.push('Unmount after immediate dispatch releases remaining rows without replay or a retired callback');
 await page.locator('#sdk').screenshot({path:path.join(out,'agent-responsive.png')});
 await page.evaluate(()=>{frameActive=false;handles.forEach(handle=>handle.cleanup());});
 assert.deepEqual(errors,[]);assert.equal(receipt.external_requests,0);receipt.passed=true;
 console.log(`HMB Agent UI responsiveness: PASS (${receipt.cases.length} cases; visual ${receipt.latency.visual_ms.toFixed(2)}ms; dispatch after ${receipt.latency.paint_frames_before_dispatch} frames)`);
}finally{await browser.close();fs.writeFileSync(path.join(out,'agent-ui-responsiveness.json'),JSON.stringify(receipt,null,2)+'\n');}
