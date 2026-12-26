import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import readline from 'node:readline';
import {spawn} from 'node:child_process';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const require=createRequire(import.meta.url);let playwright;
try{playwright=require('playwright');}catch{playwright=require(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));}
const report=process.env.HMB_TEST_REPORT_DIR||path.join(root,'reports/feature123-local804-20261016/finish');fs.mkdirSync(report,{recursive:true});
const regressionPython=process.env.HMB_REGRESSION_PYTHON||path.join(root,'.venv/Scripts/python.exe');
const worker=spawn(regressionPython,['-B','-u',path.join(root,'resources/tests/HMB_Finish_UI_Transport_Regression.py'),'--bridge'],{cwd:root,windowsHide:true,stdio:['pipe','pipe','pipe']});
let stderr='';worker.stderr.on('data',chunk=>stderr+=chunk.toString());
let workerFailure=null;
const waiting=[];
const failWorker=error=>{if(!workerFailure)workerFailure=error;for(const target of waiting.splice(0)){clearTimeout(target.timer);target.reject(workerFailure);}return workerFailure;};
readline.createInterface({input:worker.stdout}).on('line',line=>{
 const target=waiting.shift();if(!target)return;clearTimeout(target.timer);try{const value=JSON.parse(line);if(!value.ok)target.reject(Error(value.error));else target.resolve(value);}catch(error){target.reject(error);}
});
worker.on('exit',(code,signal)=>failWorker(Error('Python fixture exited '+code+(signal?' ('+signal+')':'')+': '+stderr)));
worker.on('error',failWorker);worker.stdin.on('error',failWorker);
const backend=message=>new Promise((resolve,reject)=>{
 if(workerFailure){reject(workerFailure);return;}
 if(worker.exitCode!==null||worker.signalCode!==null||worker.stdin.destroyed||!worker.stdin.writable){reject(failWorker(Error('Python fixture is unavailable: '+stderr)));return;}
 const target={resolve,reject,timer:setTimeout(()=>{failWorker(Error('Python fixture response timed out after 15000ms'));worker.kill();},15000)};
 waiting.push(target);
 try{worker.stdin.write(JSON.stringify(message)+'\n',error=>{if(error)failWorker(error);});}catch(error){failWorker(error);}
});
const browser=await playwright.chromium.launch({headless:true,executablePath:process.env.HMB_WIDGET_TEST_BROWSER||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'});
const receipt={schema:'hmb-finish-ui-transport-browser-v1',paid_calls:0,external_requests:0,live_graph_actions:0,cases:[]};
try{
 const page=await browser.newPage({viewport:{width:1100,height:1150}}),errors=[];
 page.on('pageerror',error=>errors.push(error.message));await page.route('**/*',route=>{receipt.external_requests++;return route.abort();});
 await page.exposeFunction('finishBackend',backend);
 await page.setContent('<style>body{background:#080b12;margin:20px}#mount{width:980px;height:991px}</style><div id="mount"></div>');
 await page.evaluate(async source=>{
  window.widget=await import('data:text/javascript;base64,'+btoa(unescape(encodeURIComponent(source))));window.mount=document.querySelector('#mount');
  window.sent=[];window.replies=[];window.completed=[];window.pending=[];window.hold='';
  window.install=async(kind='reset')=>{
   window.controller?.cleanup();const initial=await finishBackend({kind});window.initial=initial.value;sent=[];replies=[];completed=[];pending=[];hold='';
   window.props={value:structuredClone(initial.value),onChange:payload=>{
    sent.push(structuredClone(payload));
    const send=async()=>{const result=await finishBackend({kind:'request',payload});completed.push({request_id:payload.ui_transport.request_id,sequence:payload.ui_transport.sequence});replies.push(result.value);controller.update({...props,value:result.value});return result;};
    return hold===payload.ui_transport.operation?new Promise((resolve,reject)=>pending.push(()=>send().then(resolve,reject))):send();
   }};window.controller=widget.default(mount,props);
  };
  window.release=()=>{hold='';for(const send of pending.splice(0))send();};
  window.selected=()=>mount.querySelector('[aria-pressed="true"]')?.dataset.finishShot;
  window.brightness=()=>mount.__hmbFinishLookLatestProps.value.finish_look.beauty.brightness;
  window.changeBrightness=value=>{const input=mount.querySelector('[data-finish-step="beauty.brightness"]');input.value=String(widget.HMB_FINISH_LOOK_STEPS['beauty.brightness'].findIndex(row=>row.value===value));input.dispatchEvent(new Event('change',{bubbles:true}));};
  await install();
 },fs.readFileSync(path.join(root,'widgets/HMBFinishLookLibraryWidget.js'),'utf8'));
 // Tab publications are deferred for two rAFs with a 120ms fallback. Zero
 // requests and zero replies do not establish that the deferred work settled.
 const settle=async()=>{
  await page.waitForTimeout(140);
  await page.waitForFunction(()=>{
   return sent.length>0 && pending.length===0 && sent.length===replies.length
    && sent.every(({ui_transport:request})=>completed.some(reply=>reply.request_id===request.request_id && reply.sequence===request.sequence));
  },null,{timeout:5000});
  await page.waitForTimeout(40);
 };
 const reset=async()=>{await page.evaluate(()=>install());};
 assert.equal(await page.locator('[data-finish-shot]').count(),5);assert.equal(await page.locator('[data-finish-step]').count(),11);
 assert.equal(await page.evaluate(()=>Object.keys(widget.hmbFinishLookPublication(initial)).length),9);
 assert.equal(await page.evaluate(()=>Object.values(widget.HMB_FINISH_LOOK_STEPS).reduce((total,rows)=>total+rows.length,0)),62);
 receipt.cases.push('real Python wire adds only optional transport while creative nine-key state and eleven controls/sixty-two stops remain');
 await page.evaluate(()=>{for(const number of [4,3,5])mount.querySelector('[data-finish-shot="uuid-'+number+'"]').click();if(selected()!=='uuid-5')throw Error('No optimistic selection');});await settle();
 assert.deepEqual(await page.evaluate(()=>sent.map(row=>row.ui_transport.operation)),['refresh','select']);
 assert.equal(await page.evaluate(()=>selected()),'uuid-5');assert.equal(await page.evaluate(()=>brightness()),2.5,JSON.stringify(await page.evaluate(()=>({sent:sent.map(row=>({shot:row.shot.shot_uuid,brightness:row.finish_look.beauty.brightness,op:row.ui_transport.operation})),replies:replies.map(row=>({shot:row.shot.shot_uuid,brightness:row.finish_look.beauty.brightness,meta:row.ui_transport})),current:mount.__hmbFinishLookLatestProps.value.finish_look,range:mount.querySelector('[data-finish-step="beauty.brightness"]').value}))));
 receipt.cases.push('three rapid tabs paint immediately, register a read-only client lease and publish only the final selection');
 await page.evaluate(()=>{mount.querySelector('[data-finish-shot="uuid-4"]').click();const toggle=mount.querySelector('[data-enable="beauty"]');toggle.checked=false;toggle.dispatchEvent(new Event('change',{bubbles:true}));});await settle();
 assert.equal(await page.evaluate(()=>selected()),'uuid-4');assert.equal(await page.locator('[data-enable="beauty"]').isChecked(),false);
 assert.equal((await backend({kind:'read'})).snapshots['uuid-4'].finish_look_state.beauty.enabled,false);
 receipt.cases.push('selection then authoring are serialized through exact acknowledgements and update the requested UUID once');
 await reset();await page.locator('[data-finish-shot="uuid-2"]').click();await settle();
 await page.evaluate(()=>{const toggle=mount.querySelector('[data-enable="beauty"]');for(const checked of [false,true]){toggle.checked=checked;toggle.dispatchEvent(new Event('change',{bubbles:true}));}});await settle();
 assert.equal((await backend({kind:'read'})).snapshots['uuid-2'].finish_look_state.beauty.enabled,true);
 assert.deepEqual(await page.evaluate(()=>sent.filter(row=>row.ui_transport.operation==='edit').map(row=>row.finish_look.beauty.enabled)),[false,true]);
 receipt.cases.push('rapid checkbox edits rebase only their own acknowledged predecessor and preserve the latest input');
 const old=await page.evaluate(()=>structuredClone(initial));
 await page.evaluate(value=>controller.update({...props,value}),old);await page.waitForTimeout(20);
 assert.equal(await page.evaluate(()=>selected()),'uuid-2');
 receipt.cases.push('older response for the same catalog generation cannot revert a newer selected UUID');
 const ambiguity=await page.evaluate(async()=>{
  const before=sent.length;const fake=structuredClone(replies.at(-1));fake.finish_look.beauty.brightness=2.5;
  controller.update({...props,value:fake});await new Promise(resolve=>setTimeout(resolve,30));return {before};
 });await settle();
 assert.equal(await page.evaluate(()=>brightness()),1);
 assert.deepEqual(await page.evaluate(before=>sent.slice(before).map(row=>row.ui_transport.operation),ambiguity.before),['refresh']);
 receipt.cases.push('same revision with differing contents triggers one read-only authoritative refresh instead of guessing freshness');
 const legacyBefore=await page.evaluate(()=>sent.length);
 await page.evaluate(()=>{const legacy=structuredClone(replies.at(-1));delete legacy.ui_transport;legacy.finish_look.beauty.brightness=2.5;controller.update({...props,value:legacy});});await settle();
 assert.equal(await page.evaluate(()=>brightness()),1);
 assert.deepEqual(await page.evaluate(before=>sent.slice(before).map(row=>row.ui_transport.operation),legacyBefore),['refresh']);
 receipt.cases.push('legacy ambiguous echo is verified by refresh and cannot author a value or create a render');
 await page.evaluate(()=>{hold='edit';changeBrightness(1.5);});await page.waitForFunction(()=>pending.length===1);
 const sibling=await backend({kind:'remote',number:4,brightness:2.5});await page.evaluate(value=>controller.update({...props,value}),sibling.value);
 await page.evaluate(()=>release());await settle();
 let actual=await backend({kind:'read'});assert.equal(actual.snapshots['uuid-2'].finish_look_state.beauty.brightness,1.5);assert.equal(actual.snapshots['uuid-4'].finish_look_state.beauty.brightness,2.5);
 receipt.cases.push('a sibling Remote change advances the global clock without conflicting with or discarding the current target edit');
 await page.evaluate(()=>{hold='edit';changeBrightness(.5);});await page.waitForFunction(()=>pending.length===1);
 await backend({kind:'remote',number:2,brightness:2.5});await page.evaluate(()=>release());await settle();
 assert.equal(await page.evaluate(()=>brightness()),2.5);assert.match(await page.locator('[data-status]').textContent(),/충돌/);
 assert.equal(await page.evaluate(()=>mount.__hmbFinishLookUnappliedDraft.at(-1).finish_look.beauty.brightness),.5);
 receipt.cases.push('same-target conflict shows the latest canonical value and explicit non-application status while retaining the unsubmitted draft locally');
 await reset();await page.locator('[data-finish-shot="uuid-3"]').click();await settle();
 await page.evaluate(()=>{hold='edit';changeBrightness(.5);});await page.waitForFunction(()=>pending.length===1);
 await backend({kind:'lock',locked:true});await page.evaluate(()=>release());await settle();
 assert.equal(await page.locator('[data-enable="beauty"]').isDisabled(),true);assert.equal((await backend({kind:'read'})).snapshots['uuid-3'].finish_look_state.beauty.brightness,1.5);
 assert.equal(await page.locator('[data-finish-shot="uuid-4"]').isDisabled(),false);
 assert.equal(await page.locator('[data-language-toggle]').count(),0);
 const lockedInitial=(await backend({kind:'read'})).value;
 await page.evaluate(value=>{controller.cleanup();props={...props,value};controller=widget.default(mount,props);},{...lockedInitial,language:'en'});
 assert.equal(await page.locator('.hmb-finish-look').getAttribute('data-language'),'ko');
 assert.equal((await backend({kind:'read'})).value.language,'ko');
 receipt.cases.push('physical Remote lock rejects a pending edit and disables controls while retaining Shot navigation');
 await reset();await page.locator('[data-finish-shot="uuid-2"]').click();await settle();
 await page.evaluate(()=>{window.nativeTimeout=setTimeout;window.setTimeout=(callback,delay,...args)=>nativeTimeout(callback,delay===15000?10:delay,...args);hold='edit';changeBrightness(2.5);});
 await page.waitForFunction(()=>sent.some(row=>row.ui_transport.operation==='refresh' && row.ui_transport.sequence>2));
 await page.waitForTimeout(50);await page.evaluate(()=>{window.setTimeout=nativeTimeout;release();});await settle();
 assert.equal((await backend({kind:'read'})).snapshots['uuid-2'].finish_look_state.beauty.brightness,1);
 assert.equal(await page.evaluate(()=>sent.filter(row=>row.ui_transport.operation==='edit').length),1);
 receipt.cases.push('timeout uses a newer read-only refresh sequence, so a delayed older edit is rejected without retrying or double-applying it');
 await reset();await page.locator('[data-finish-shot="uuid-2"]').click();await settle();
 const previousSession=await page.evaluate(()=>structuredClone(replies.at(-1)));const fresh=await backend({kind:'reset'});
 await page.evaluate(value=>controller.update({...props,value}),fresh.value);await settle();
 assert.equal(await page.evaluate(()=>mount.__hmbFinishLookLatestProps.value.ui_transport.session_id),fresh.value.ui_transport.session_id);
 await page.evaluate(value=>controller.update({...props,value}),previousSession);await page.waitForTimeout(30);
 assert.equal(await page.evaluate(()=>mount.__hmbFinishLookLatestProps.value.ui_transport.session_id),fresh.value.ui_transport.session_id);
 receipt.cases.push('instance change is confirmed by read-only refresh and retired-session replies cannot reclaim authority');
 await reset();await page.locator('[data-finish-shot="uuid-2"]').click();await settle();
 await page.evaluate(()=>{hold='select';mount.querySelector('[data-finish-shot="uuid-4"]').click();});await page.waitForFunction(()=>pending.length===1);
 await backend({kind:'delete',number:4});await page.evaluate(()=>release());await settle();
 assert.equal(await page.locator('[data-finish-shot="uuid-4"]').count(),0);assert.equal(await page.evaluate(()=>selected()),'uuid-2');
 receipt.cases.push('deleting a requested UUID rejects its pending selection and leaves the surviving canonical selection intact');
 await reset();await page.locator('[data-finish-shot="uuid-2"]').click();await settle();
 const stable=await page.evaluate(async()=>{const value=structuredClone(replies.at(-1)),records=[],observer=new MutationObserver(rows=>records.push(...rows));observer.observe(mount,{subtree:true,attributes:true,childList:true,characterData:true});const before=sent.length;for(let n=0;n<300;n++)controller.update({...props,value:structuredClone(value)});await Promise.resolve();observer.disconnect();return {mutations:records.length,commands:sent.length-before};});
 assert.deepEqual(stable,{mutations:0,commands:0});await page.evaluate(()=>changeBrightness(1.5));await settle();
 assert.equal((await backend({kind:'read'})).value.language,'ko');
 assert.equal((await backend({kind:'read'})).snapshots['uuid-2'].finish_look_state.beauty.brightness,1.5);
 receipt.cases.push('300 identical clocked echoes mutate nothing, and Beauty authoring persists with Korean chrome');
 await page.screenshot({path:path.join(report,'finish-clocked-selected.png')});
 await page.evaluate(()=>install('legacy'));
 const selector=page.locator('[data-shot-selector]');
 assert.equal(await selector.isVisible(),true);
 await selector.selectOption({value:'channel\x1fuuid-2'});await settle();
 const legacyRead=await backend({kind:'read'});
 assert.deepEqual(await page.evaluate(()=>sent.map(item=>item.ui_transport.operation)),['refresh','select']);
 assert.equal(legacyRead.value.shot.shot_uuid,'uuid-2');
 assert.equal(await selector.inputValue(),'channel\x1fuuid-2');
 assert.equal(legacyRead.snapshots['uuid-2'].finish_look_state.beauty.brightness,1.2);
 await page.locator('[data-finish-step="beauty.brightness"]').press('End');await settle();
 const editedLegacy=await backend({kind:'read'});
 assert.equal(editedLegacy.value.finish_look.beauty.brightness,1.5);
 assert.equal(editedLegacy.snapshots['uuid-2'].finish_look_state.beauty.brightness,1.5);
 assert.equal(await page.evaluate(()=>brightness()),1.5);
 receipt.cases.push('legacy dropdown sends selection and edits only the selected UUID with the visible Beauty document');
 await page.evaluate(()=>{hold='select';});
 await selector.selectOption({value:'channel\x1fuuid-3'});
 await page.waitForFunction(()=>pending.length===1);
 await page.locator('[data-finish-step="beauty.brightness"]').press('Home');
 await page.evaluate(()=>release());await settle();
 const rapidLegacy=await backend({kind:'read'});
 assert.equal(rapidLegacy.value.shot.shot_uuid,'uuid-3');
 assert.equal(rapidLegacy.value.finish_look.beauty.brightness,.5);
 assert.equal(rapidLegacy.snapshots['uuid-3'].finish_look_state.beauty.brightness,.5);
 receipt.cases.push('rapid legacy rebind and edit keep the edit on the newly selected UUID');
 await page.evaluate(()=>install('legacy'));
 await page.evaluate(()=>{hold='select';});
 await selector.selectOption({value:'channel\x1fuuid-2'});
 await page.waitForFunction(()=>pending.length===1);
 const brightnessInput=page.locator('[data-finish-step="beauty.brightness"]');
 const rect=await brightnessInput.boundingBox();
 await page.mouse.move(rect.x+.76*rect.width,rect.y+rect.height*.5);
 await page.mouse.down();
 await page.mouse.move(rect.x+.10*rect.width,rect.y+rect.height*.5,{steps:4});
 assert.equal(await brightnessInput.inputValue(),'0');
 await page.evaluate(()=>release());await settle();
 assert.equal(await brightnessInput.inputValue(),'0');
 await page.mouse.move(rect.x+.01*rect.width,rect.y+rect.height*.5,{steps:3});
 await page.mouse.up(); await settle();
 const dragValue=(await backend({kind:'read'})).value;
 assert.equal(dragValue.shot.shot_uuid,'uuid-2');
 assert.equal(dragValue.finish_look.beauty.brightness,.5);
 receipt.cases.push('same legacy UUID acknowledgement during a real slider drag preserves its preview and commits on release');
 await reset();const retired=await page.evaluate(async()=>{mount.querySelector('[data-finish-shot="uuid-4"]').click();controller.cleanup();await new Promise(resolve=>setTimeout(resolve,150));return sent.length;});
 assert.equal(retired,0);assert.deepEqual(errors,[]);assert.equal(receipt.external_requests,0);
 receipt.cases.push('cleanup cancels deferred commands and removes all callback, timer and frame ownership');
 receipt.passed=true;console.log('Finish UI transport: PASS ('+receipt.cases.length+' Chromium + real Python cases)');
}finally{
 worker.stdin.end();worker.kill();await browser.close();receipt.worker_stderr=stderr;fs.writeFileSync(path.join(report,'browser-transport-regression.json'),JSON.stringify(receipt,null,2)+'\n');
}
