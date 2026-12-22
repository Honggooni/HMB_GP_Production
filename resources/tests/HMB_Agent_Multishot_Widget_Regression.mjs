import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),"../..");
const source=fs.readFileSync(path.join(process.env.HMB_TEST_LIBRARY_ROOT || root,"widgets/HMBAgentLibraryWidget.js"),"utf8");
const require=createRequire(import.meta.url);let playwright;
try{playwright=require("playwright");}catch{playwright=require(path.join(os.homedir(),".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright"));}
const out=process.env.HMB_TEST_REPORT_DIR||path.join(root,"reports/prompt-agent-shot-manager-20261015");fs.mkdirSync(out,{recursive:true});
const browser=await playwright.chromium.launch({headless:true,executablePath:process.env.HMB_WIDGET_TEST_BROWSER||"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"});
const receipt={schema:"hmb-agent-multishot-widget-regression",source_sha256:crypto.createHash("sha256").update(source).digest("hex"),external_requests:0,paid_calls:0,graph_calls:0,cases:[]};
try{
 const page=await browser.newPage({viewport:{width:780,height:700}});const errors=[];
 page.on("pageerror",e=>errors.push(e.message));await page.route("**/*",route=>{receipt.external_requests++;return route.abort();});
 await page.setContent('<!doctype html><meta charset="utf-8"><style>body{background:#080c14;margin:20px;color:white;font-family:system-ui}.mount{width:720px;margin:6px 0}#native{padding:14px 16px;background:#202020;border:1px solid #444;border-radius:6px;font-size:12px;color:#bbb}#native div{padding:8px;background:#303030;margin:4px 0}</style><section id="sdk"><div id="header" class="mount"></div><div id="row1" class="mount"></div><div id="row2" class="mount"></div><div id="row3" class="mount"></div><div id="row4" class="mount"></div><div id="row5" class="mount"></div><div id="native" class="mount">SDK native body position fixture<div>provider / prompt model</div><div>prompt / additional_context</div><div>TOOLS · BEHAVIORS · output_schema</div><div>FINAL TEXT · GENERATOR</div></div></section>');
 await page.evaluate(async code=>{
  window.widget=await import(`data:text/javascript;base64,${btoa(unescape(encodeURIComponent(code)))}`);
  const catalog={schema:"hmb-shot-routing-catalog",version:1,publisher_instance_uuid:"publisher",channel_uuid:"channel",generation:1,metadata_sha256:"a".repeat(64),shots:[1,2,3,4,5].map(n=>({shot_uuid:`shot-${n}`,number:n,name:`draft_test_${String.fromCharCode(64+n)}`,revision:0}))};
  window.selected=1;window.expanded=true;window.statuses={};window.acks={};window.calls=[];
  window.makeState=()=>({schema:"hmb-agent-ui",schema_version:2,shot_manager:true,shot_editor_expanded:expanded,shot_catalog:catalog,shot:{channel_uuid:"channel",...catalog.shots[selected-1]},shot_states:statuses});
  window.rowState=n=>({schema:"hmb-agent-shot-row",version:1,shot:{channel_uuid:"channel",...catalog.shots[n-1]},selected:n===selected,expanded:n===selected&&expanded,status:statuses[`shot-${n}`]||"",request_id:acks[n]||""});
  window.header=document.querySelector("#header");window.body=document.querySelector("#native");window.rows=[1,2,3,4,5].map(n=>document.querySelector(`#row${n}`));
  window.headerHandle=widget.default(header,{value:makeState(),onChange:value=>calls.push(value)});
  window.onRow=value=>{calls.push(structuredClone(value));const n=value.shot.number;if(value.action.kind==="select"){expanded=value.action.expanded;selected=n;}acks[n]=value.action.request_id;sync();};
  window.handles=rows.map((row,i)=>widget.default(row,{value:rowState(i+1),onChange:onRow}));
  window.sync=()=>{headerHandle.update({value:makeState(),onChange:value=>calls.push(value)});handles.forEach((handle,i)=>handle.update({value:rowState(i+1),onChange:onRow}));body.hidden=!expanded;rows[selected-1].after(body);};
  sync();window.originalHeader=header.querySelector(".hmb-agent-dashboard");window.originalRows=rows.map(row=>row.querySelector(".agent-shot-row"));
 },source);
 assert.equal(await page.locator('.agent-only-toggle').count(),0);assert.equal(await page.locator('.agent-shot-select').count(),0);
 assert.equal(await page.locator('#header .agent-shot-row').count(),0);assert.equal(await page.locator('.agent-shot-row').count(),5);
 assert.equal(await page.evaluate(()=>widget.hmbAgentWidgetHeight(widget.hmbAgentState({value:makeState()}))),64);
 assert.deepEqual(await page.locator('#header .agent-mode option').evaluateAll(options=>options.map(item=>[item.value,item.textContent])),
   [['shot','Binding'],['only','Only']]);
 receipt.cases.push("One compact two-mode header and five separate SDK row widgets");
 const startup=await page.evaluate(()=>{
   const host=document.body.appendChild(document.createElement('div'));
   const props={parameterName:'HMB_AGENT_SHOT_ROW_1',value:{},onChange:onRow};
   let discoveries=0;
   const discover=()=>discoveries++;
   window.addEventListener('hmb-shot-routing-discover-v1',discover);
   const fresh=widget.default(host,props);
   const first=host.querySelector('.agent-shot-row'),beforeHeight=host.offsetHeight;
   fresh.update({...props,value:rowState(1)});
   const result={header:Boolean(host.querySelector('.agent-mode')),retained:Boolean(first)&&first===host.querySelector('.agent-shot-row'),
     beforeHeight,afterHeight:host.offsetHeight,expanded:host.querySelector('.agent-shot-tab')?.getAttribute('aria-expanded'),discoveries};
   window.removeEventListener('hmb-shot-routing-discover-v1',discover);
   fresh.cleanup();host.remove();
   return result;
 });
 assert.deepEqual(startup,{header:false,retained:true,beforeHeight:42,afterHeight:42,expanded:'true',discoveries:0});
 receipt.cases.push("An SDK row awaiting its first value retains its 42px slot without mounting a duplicate header or sending discovery");
 const measured=await page.evaluate(()=>{
   const mirror=document.body.appendChild(document.createElement('div'));
   mirror.className='absolute pointer-events-none';
   const headerSlot=mirror.appendChild(document.createElement('div'));
   const rowSlot=mirror.appendChild(document.createElement('div'));
   const languageSlot=mirror.appendChild(document.createElement('div'));
   let discoveries=0;
   const discover=()=>discoveries++;
   window.addEventListener('hmb-shot-routing-discover-v1',discover);
   const head=widget.default(headerSlot,{parameterName:'HMB_AGENT_UI',value:makeState()});
   const row=widget.default(rowSlot,{parameterName:'HMB_AGENT_SHOT_ROW_1',value:{}});
   const language=widget.default(languageSlot,{parameterName:'output_language',value:'ko'});
   row.update({value:rowState(1)});
   const result={buttons:mirror.querySelectorAll('button').length,heights:[headerSlot.offsetHeight,rowSlot.offsetHeight,languageSlot.offsetHeight],discoveries};
   head.update({value:{...makeState(),manual_rebind:{required:true,expected_source_digest:'b'.repeat(64)}}});
   result.heights.push(headerSlot.offsetHeight);
   window.removeEventListener('hmb-shot-routing-discover-v1',discover);
   head.cleanup();row.cleanup();language.cleanup();mirror.remove();
   return result;
 });
 assert.deepEqual(measured,{buttons:0,heights:[64,42,38,144],discoveries:0});
 receipt.cases.push("Hidden sizing copies take only the correct initial space without adding controls or discovery");
 const promoted=await page.evaluate(()=>{
   const node=document.body.appendChild(document.createElement('div'));
   node.className='react-flow__node';node.dataset.id='Reused Agent';
   const host=node.appendChild(document.createElement('div'));
   host.className='absolute left-0 right-0 pointer-events-none';host.style.visibility='hidden';
   const props=[
     {parameterName:'HMB_AGENT_UI',value:makeState()},
     {parameterName:'HMB_AGENT_SHOT_ROW_1',value:rowState(1)},
     {parameterName:'output_language',value:'ko',disabled:true,onChange:()=>{}},
   ];
   const slots=props.map(()=>host.appendChild(document.createElement('div')));
   for(const slot of slots)slot.className='widget-container nowheel';
   let discoveries=0,ready=0;
   const discover=()=>discoveries++;
   const onReady=event=>{if(event.detail.container===slots[0])ready++;};
   window.addEventListener('hmb-shot-routing-discover-v1',discover);
   document.addEventListener('hmb-color-lut-header-ready',onReady);
   const handles=slots.map((slot,i)=>widget.default(slot,props[i]));
   const before=[host.childElementCount,host.querySelectorAll('button').length,discoveries,ready];
   host.className='';host.style.visibility='';host.setAttribute('data-stack-row','1');
   widget.default(slots[0],props[0]);
   handles[1].update({value:props[1].value});
   handles[2].update(props[2]);
   const controls=()=>[host.querySelector('.agent-mode'),host.querySelector('.agent-shot-tab'),
     host.querySelector('[data-agent-language="en"]')];
   const first=controls();
   for(let pass=0;pass<3;pass++)handles.forEach((handle,i)=>handle.update(props[i]));
   const stable=controls().every((element,i)=>element&&element===first[i]);
   const result={before,stable,expanded:first[1]?.getAttribute('aria-expanded'),
     locked:first[2]?.disabled,heights:slots.map(slot=>slot.offsetHeight)};
   handles[2].update({...props[2],disabled:false,value:'en'});
   result.unlocked=first[2]?.disabled===false&&first[2].getAttribute('aria-checked')==='true';
   handles.forEach(handle=>handle.cleanup());
   handles.forEach((handle,i)=>handle.update(props[i]));
   result.after=[host.querySelectorAll('button').length,discoveries,ready];
   window.removeEventListener('hmb-shot-routing-discover-v1',discover);
   document.removeEventListener('hmb-color-lut-header-ready',onReady);
   node.remove();
   return result;
 });
 assert.deepEqual(promoted,{before:[3,0,0,0],stable:true,expanded:'true',locked:true,heights:[64,42,38],
   unlocked:true,after:[0,1,1]});
 receipt.cases.push("Promoted measurement slots mount once on the first visible echo, including locked output language, and retire cleanly");
 await page.locator('#row4 [data-agent-shot="shot-4"]').click();await page.waitForFunction(()=>selected===4 && !rows[3].querySelector('.agent-shot-tab').disabled);
 assert.equal(await page.locator('#row4 [data-agent-shot]').getAttribute('aria-expanded'),'true');
 assert.equal(await page.evaluate(()=>body.previousElementSibling.id),'row4');
 assert.equal(await page.evaluate(()=>calls.at(-1).action.kind),'select');
 assert.match(await page.evaluate(()=>calls.at(-1).action.request_id),/^[0-9a-f]{32}$/);
 receipt.cases.push("canonical renamed Shot selection opens its row and preserves native body position contract");
 const switched=await page.evaluate(()=>{
   const original=header.querySelector('.agent-mode'), button=header.querySelector('.agent-only-run');
   const only={...makeState(),execution_mode:'only',shot_manager:false,shot:{}};
   const sendMode=value=>{original.value=value;original.dispatchEvent(new Event('change',{bubbles:true}));};
   const oldCount=calls.length;
   sendMode('only');
   const immediate=original.value==='only' && !button.hidden;
   sync();
   const oldBindingIgnored=original.value==='only' && !button.hidden;
   headerHandle.update({value:only,onChange:value=>calls.push(value)});
   sendMode('shot');
   const returned=original.value==='shot' && button.hidden;
   headerHandle.update({value:only,onChange:value=>calls.push(value)});
   const oldOnlyIgnored=original.value==='shot' && button.hidden;
   sync();
   return {immediate,returned,oldBindingIgnored,oldOnlyIgnored,stable:original===header.querySelector('.agent-mode') &&
     originalHeader===header.querySelector('.hmb-agent-dashboard') && originalRows.every((row,index)=>row===rows[index].querySelector('.agent-shot-row')),
     commands:calls.slice(oldCount).map(value=>[value.execution_mode,value.shot.shot_uuid,Boolean(value.action)]),
     active:body.previousElementSibling.id,optionCount:original.options.length};
 });
 assert.deepEqual(switched,{immediate:true,returned:true,oldBindingIgnored:true,oldOnlyIgnored:true,stable:true,
   commands:[['only','',false],['shot','',false]],active:'row4',optionCount:2});
 receipt.cases.push("Mode changes repaint immediately and ignore stale echoes until the engine confirms the selected UUID");
 const same=await page.evaluate(()=>{
   const before=calls.length;
   const observer=new MutationObserver(()=>{});
   observer.observe(document.querySelector('#sdk'),{attributes:true,subtree:true,childList:true,characterData:true});
   for(let i=0;i<50;i++)rows[3].querySelector('.agent-shot-tab').click();
   const mutations=observer.takeRecords().length;observer.disconnect();
   return {calls:calls.length-before,mutations,selected,expanded,owner:body.previousElementSibling.id,
     open:rows.flatMap((r,i)=>r.querySelector('[aria-expanded="true"]')?[i+1]:[])};
 });
 assert.deepEqual(same,{calls:0,mutations:0,selected:4,expanded:true,owner:'row4',open:[4]});
 assert.equal(await page.locator('#native').isVisible(),true);
 await page.locator('#row2 [data-agent-shot]').click();await page.waitForFunction(()=>selected===2 && expanded && !rows[1].querySelector('.agent-shot-tab').disabled);assert.equal(await page.locator('#row2 [data-agent-shot]').getAttribute('aria-expanded'),'true');
 assert.equal(await page.locator('#native').isVisible(),true);
 receipt.cases.push("50 active row clicks produce no layout writes or commands and a different row opens the same native editor");
 const palette=await page.evaluate(()=>Object.values(widget.HMB_JEWEL_NIGHT_SHOT_PALETTE));
 assert.deepEqual(palette,['#F472B6','#3B82F6','#10B981','#8B5CF6','#EAB308']);
 const displayed=await page.evaluate(()=>rows.map(row=>getComputedStyle(row.querySelector('.agent-shot-row')).getPropertyValue('--hmb-shot-accent').trim()));
 assert.deepEqual(displayed,palette);receipt.cases.push("all five production palette values preserved exactly");
 const agentReset=page.locator('#row3 .agent-shot-reset');
 const agentDialog=page.locator('dialog.hmb-confirm-shot-reset');
 const beforeReset=await page.evaluate(()=>calls.length);
 assert.equal(await page.locator('.agent-shot-reset').count(),5);
 await agentReset.click();
 assert.equal(await agentDialog.locator('h3').textContent(),'선택한 샷의 에이전트를 초기화 할까요?');
 assert.equal(await agentDialog.locator('strong').textContent(),'03 · draft_test_C');
 assert.equal(await page.evaluate(()=>document.activeElement.textContent),'아니오');
 await page.keyboard.press('Escape');await agentDialog.waitFor({state:'detached'});
 await agentReset.click();await agentDialog.locator('[data-reset-no]').click();
 await agentReset.click();
 await page.evaluate(()=>{statuses["shot-3"]="running";sync();});
 assert.equal(await agentDialog.count(),0);assert.equal(await agentReset.isDisabled(),true);
 await page.evaluate(()=>{statuses={};sync();});
 assert.deepEqual(await page.evaluate(()=>[calls.length,selected]),[beforeReset,2]);
 await agentReset.click();
 await agentDialog.locator('[data-reset-yes]').evaluate(button=>{button.click();button.click();});
 assert.deepEqual(await page.evaluate(()=>[calls.length,selected,calls.at(-1).action.kind,calls.at(-1).shot.shot_uuid]),
   [beforeReset+1,2,'reset','shot-3']);
 assert.equal(await agentReset.isEnabled(),true);
 assert.equal(await page.evaluate(()=>rows.every(row=>{
   const rect=selector=>row.querySelector(selector).getBoundingClientRect();
   const reset=rect('.agent-shot-reset'),status=row.querySelector('.agent-row-status'),label=row.querySelector('b');
   const oldName=label.textContent, oldStatus=status.textContent;
   label.textContent='e205s130c001__'.repeat(10);status.textContent='결과 확인 필요 '.repeat(10);
   const now=rect('.agent-shot-reset'),indicator=rect('.agent-shot-indicator');
   const fits=now.x===reset.x && now.width===62 && rect('b').right<=now.left &&
     now.right<=indicator.left && indicator.right<=rect('.agent-shot-run').left;
   label.textContent=oldName;status.textContent=oldStatus;return fits;
 })),true);
 receipt.cases.push('Five fixed Agent reset buttons, No and Escape, stale running guard and exact single-shot Yes without switching');
 await page.locator('#row2 .agent-shot-run').click();await page.waitForFunction(()=>calls.at(-1)?.action?.kind==='run_selected' && !rows[1].querySelector('.agent-shot-run').disabled);
 assert.equal(await page.evaluate(()=>calls.at(-1).action.kind),'run_selected');assert.equal(await page.evaluate(()=>calls.at(-1).shot.shot_uuid),'shot-2');
 await page.evaluate(()=>{statuses['shot-2']='running';sync();});await page.locator('#row2 .agent-shot-run').click();await page.waitForFunction(()=>calls.at(-1)?.action?.kind==='cancel_selected' && !rows[1].querySelector('.agent-shot-run').disabled);
 assert.equal(await page.evaluate(()=>calls.at(-1).action.kind),'cancel_selected');
 receipt.cases.push("one explicit Play command and running Cancel remain scoped to the requested Shot");
 await page.evaluate(()=>{statuses['shot-2']='preparing';sync();});
 assert.equal(await page.locator('#row2 .agent-row-status').textContent(),'소스 준비 중…');
 assert.equal(await page.locator('#row2 .agent-shot-run').textContent(),'■');
 await page.locator('#row2 .agent-shot-run').click();
 await page.waitForFunction(()=>calls.at(-1)?.action?.kind==='cancel_selected' && !rows[1].querySelector('.agent-shot-run').disabled);
 assert.equal(await page.evaluate(()=>calls.at(-1).action.kind),'cancel_selected');
 receipt.cases.push("source preparation displays its pending state and Cancel without a second Run");
 const unchanged=await page.evaluate(async()=>{
  statuses={};sync();await Promise.resolve();window.mutations=[];const observer=new MutationObserver(records=>mutations.push(...records));observer.observe(document.querySelector('#sdk'),{subtree:true,attributes:true,childList:true,characterData:true});const callCount=calls.length;
  for(let n=0;n<300;n++){headerHandle.update({value:structuredClone(makeState()),onChange:value=>calls.push(value)});handles.forEach((handle,i)=>handle.update({value:structuredClone(rowState(i+1)),onChange:onRow}));}
  await Promise.resolve();observer.disconnect();return {mutations:mutations.length,calls:calls.length-callCount,header:header.querySelector('.hmb-agent-dashboard')===originalHeader,rows:rows.every((row,i)=>row.querySelector('.agent-shot-row')===originalRows[i])};
 });
 assert.deepEqual(unchanged,{mutations:0,calls:0,header:true,rows:true});
 receipt.cases.push("300 identical state refreshes cause zero DOM mutations, zero commands and no field remount");
 await page.evaluate(()=>{window.gestureEvents=[];document.querySelector('#sdk').addEventListener('pointerdown',event=>gestureEvents.push(event.button));rows[0].dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0}));rows[0].dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:1}));});
 assert.deepEqual(await page.evaluate(()=>gestureEvents),[1]);
 receipt.cases.push("interior primary selection remains isolated while native middle-button canvas pan propagates");
 await page.locator('#sdk').screenshot({path:path.join(out,'agent-accordion.png')});
 await page.locator('#row2 [data-agent-shot]').click();assert.equal(await page.locator('#native').isVisible(),true);
 const cleaned=await page.evaluate(()=>{const before=calls.length;headerHandle.cleanup();handles.forEach(handle=>handle.cleanup());rows[1].dispatchEvent(new MouseEvent('click',{bubbles:true}));return {calls:calls.length-before,rows:document.querySelectorAll('.agent-shot-row').length};});
 assert.deepEqual(cleaned,{calls:0,rows:0});assert.deepEqual(errors,[]);assert.equal(receipt.external_requests,0);
 receipt.cases.push("cleanup detaches row callbacks and leaves no retired event owner");
 receipt.passed=true;console.log(`HMB Agent multishot widget regression: PASS (${receipt.cases.length} cases; actual Chromium; SDK sibling fixture)`);
}finally{await browser.close();fs.writeFileSync(path.join(out,'agent-widget-regression.json'),JSON.stringify(receipt,null,2)+'\n');}
