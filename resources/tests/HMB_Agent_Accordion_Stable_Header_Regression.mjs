/** Original Widget, SDK-shaped sibling fixture, no live graph or inference. */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const source=fs.readFileSync(path.join(process.env.HMB_TEST_LIBRARY_ROOT||root,'widgets/HMBAgentLibraryWidget.js'),'utf8');
const require=createRequire(import.meta.url);let playwright;
try{playwright=require('playwright');}catch{playwright=require(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));}
const out=process.env.HMB_TEST_REPORT_DIR||path.join(root,'reports/agent-ui-stall-fix-20261020');fs.mkdirSync(out,{recursive:true});
const receipt={schema:'hmb-agent-accordion-stable-header/v1',source_sha256:crypto.createHash('sha256').update(source).digest('hex'),cases:[],external_requests:0,model_calls:0,render_calls:0,live_editor_actions:0};
const browser=await playwright.chromium.launch({headless:true,executablePath:process.env.HMB_WIDGET_TEST_BROWSER||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'});
try{
 const page=await browser.newPage({viewport:{width:1500,height:1600}}),errors=[];page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>{receipt.external_requests++;return route.abort();});
 await page.setContent('<!doctype html><style>body{margin:20px}.react-flow__node{width:700px}.field{height:36px}</style><section id="sdk" class="react-flow__node"><div id="header" data-parameter-name="HMB_AGENT_UI"></div></section><section id="other" class="react-flow__node"><div id="other-header" data-parameter-name="HMB_AGENT_UI"></div></section>');
 await page.evaluate(async code=>{
  const url=`data:text/javascript;base64,${btoa(unescape(encodeURIComponent(code)))}`;
  window.widget=await import(url);
  // Desktop may import each parameter in a separate WidgetLoader.
  window.rowModules=await Promise.all([1,2,3,4,5].map(n=>import(url+'#row'+n)));
  window.sdk=document.querySelector('#sdk');window.header=document.querySelector('#header');window.otherHeader=document.querySelector('#other-header');
  window.catalog={schema:'hmb-shot-routing-catalog',version:1,publisher_instance_uuid:'private-publisher',channel_uuid:'shared-channel',generation:1,metadata_sha256:'a'.repeat(64),shots:[1,2,3,4,5].map(number=>({shot_uuid:`shot-${number}`,number,name:`Authored asset ${number}`,revision:1}))};
  window.selected=1;window.acks={};window.calls=[];window.requests=[];
  window.headerValue=n=>({schema:'hmb-agent-ui',schema_version:2,shot_manager:true,shot_editor_expanded:true,shot:{channel_uuid:catalog.channel_uuid,...catalog.shots[n-1]},shot_catalog:structuredClone(catalog)});
  window.headerProps=n=>({value:headerValue(n),onChange(){throw new Error('Header must not submit');}});
  window.rowValue=n=>({schema:'hmb-agent-shot-row',version:1,shot:{channel_uuid:catalog.channel_uuid,...catalog.shots[n-1]},selected:n===selected,expanded:n===selected,status:'',request_id:acks[n]||''});
  window.onRow=next=>{calls.push(structuredClone(next));return new Promise((resolve,reject)=>requests.push({next,resolve,reject}));};
  window.rowProps=(n,disabled=false)=>({value:rowValue(n),disabled,onChange:onRow});
  window.headerHandle=widget.default(header,headerProps(1));window.otherHandle=widget.default(otherHeader,headerProps(5));
  window.rows=catalog.shots.map(shot=>{const row=document.createElement('div');row.id=`row${shot.number}`;row.setAttribute('data-parameter-name',`HMB_AGENT_SHOT_ROW_${shot.number}`);sdk.append(row);return row;});
  window.fields=Array.from({length:22},(_,i)=>{const field=document.createElement('div');field.id=`native-${i}`;field.className='field';field.setAttribute('data-parameter-name',`native-${i}`);field.textContent=`Native parameter ${i}`;return field;});
  fields[0].innerHTML='<input id="native-input" value="Preserved native input">';
  sdk.append(...fields);window.handles=rows.map((row,i)=>rowModules[i].default(row,rowProps(i+1)));
  window.reorder=()=>{sdk.append(header,...rows.slice(0,selected),...fields,...rows.slice(selected));};reorder();
  window.ack=index=>{const {next,resolve}=requests[index];selected=next.shot.number;acks[selected]=next.action.request_id;handles.forEach((handle,i)=>handle.update(rowProps(i+1)));headerHandle.update(headerProps(selected));reorder();resolve();};
  window.originalHeader=header.querySelector('.hmb-agent-dashboard');window.originalLabel=originalHeader.querySelector('.agent-heading b');window.originalRows=rows.map(row=>row.firstElementChild);window.originalFields=[...fields];window.originalInput=document.querySelector('#native-input');
  window.snapshot=()=>({title:originalLabel.textContent,theme:originalHeader.getAttribute('data-shot-number'),accent:getComputedStyle(originalHeader).getPropertyValue('--hmb-shot-accent').trim(),header_top:originalHeader.getBoundingClientRect().top,header_height:originalHeader.getBoundingClientRect().height,node_height:sdk.getBoundingClientRect().height,other_theme:otherHeader.querySelector('.hmb-agent-dashboard').getAttribute('data-shot-number')});
 },source);
 const initial=await page.evaluate(()=>{window.initialRow=rowProps(1);return snapshot();});
 // A new header catalog can arrive before the SDK updates its fixed row parameters.
 const headerFirst=()=>page.evaluate(()=>{
  const props=headerProps(4);
  props.value.shot_catalog.shots=[1,4,2,3,5].map((id,i)=>({...catalog.shots[id-1],number:i+1}));
  props.value.shot_catalog.generation++;
  props.value.shot.number=2;
  headerHandle.update(props);
  const {theme,accent,other_theme}=snapshot();
  headerHandle.update(headerProps(selected));
  return {theme,accent,other_theme};
 });
 const immediate=await page.evaluate(()=>{rows[3].querySelector('.agent-shot-tab').click();return snapshot();});
 assert.equal(immediate.theme,'4');assert.equal(immediate.accent,'#8B5CF6');assert.equal(immediate.title,initial.title);assert.equal(immediate.header_top,initial.header_top);assert.equal(immediate.header_height,64);assert.equal(immediate.node_height,initial.node_height);assert.equal(immediate.other_theme,'5');
 await page.waitForFunction(()=>calls.length===1);
 assert.deepEqual(await headerFirst(),{theme:'2',accent:'#3B82F6',other_theme:'5'});
 await page.evaluate(()=>{headerHandle.update({...headerProps(1),disabled:true});otherHandle.update(headerProps(5));});
 assert.deepEqual(await page.evaluate(()=>rows.flatMap((row,i)=>row.querySelector('[aria-pressed=true]')?[i+1]:[])),[4]);
 assert.equal(await page.evaluate(()=>snapshot().theme),'4');
 receipt.cases.push('Selecting Shot 4 immediately changes only the fixed AG header color; stale header props and a different node with the same channel cannot undo or adopt it');
 await page.evaluate(()=>ack(0));
 assert.deepEqual(await headerFirst(),{theme:'2',accent:'#3B82F6',other_theme:'5'});
 receipt.cases.push('Pending and confirmed Shot 4 use the blue slot 2 accent on a header-first reorder without changing another Agent');
 const ordered=await page.evaluate(()=>({ids:Array.from(sdk.children).map(item=>item.id),snapshot:snapshot(),header:header.querySelector('.hmb-agent-dashboard')===originalHeader,input:document.querySelector('#native-input')===originalInput}));
 assert.deepEqual(ordered.ids,['header','row1','row2','row3','row4',...Array.from({length:22},(_,i)=>`native-${i}`),'row5']);assert.equal(ordered.header,true);assert.equal(ordered.input,true);assert.equal(ordered.snapshot.node_height,initial.node_height);
 const initialReplay=await page.evaluate(async()=>{
  headerHandle.update(headerProps(1));
  handles[0].update(initialRow);
  await new Promise(requestAnimationFrame);
  const active=rows.flatMap((row,i)=>row.querySelector('[aria-pressed=true]')?[i+1]:[]);
  const theme=snapshot().theme;
  handles[0].update(rowProps(1));
  return {active,theme};
 });
 assert.deepEqual(initialReplay,{active:[4],theme:'4'});
 receipt.cases.push('Independent widget imports share selection through the initial row echo with no request ID.');
 receipt.cases.push('Canonical SDK order remains header, Shots 1–4, one original native form, Shot 5; late header-only props cannot flash the confirmed color backwards');
 const stable=await page.evaluate(async()=>{
  headerHandle.update(headerProps(selected));handles.forEach((handle,i)=>handle.update(rowProps(i+1)));await Promise.resolve();
  const originalQuery=Element.prototype.querySelector;let queries=0,mutations=0;Element.prototype.querySelector=function(...args){queries++;return originalQuery.apply(this,args);};
  const observer=new MutationObserver(records=>mutations+=records.length);observer.observe(sdk,{childList:true,subtree:true,attributes:true,characterData:true});const before=calls.length;
  try{for(let n=0;n<300;n++){headerHandle.update(headerProps(selected));handles.forEach((handle,i)=>handle.update(rowProps(i+1)));}}finally{Element.prototype.querySelector=originalQuery;}
  await Promise.resolve();observer.disconnect();return {queries,mutations,calls:calls.length-before};
 });
 assert.deepEqual(stable,{queries:0,mutations:0,calls:0});receipt.stable_updates=stable;
 receipt.cases.push('300 identical header and five-row updates perform zero subtree queries, DOM mutations or host commands');
 await page.evaluate(()=>rows[1].querySelector('.agent-shot-tab').click());await page.waitForFunction(()=>calls.length===2);
 assert.equal(await page.evaluate(()=>snapshot().theme),'2');
 await page.evaluate(()=>{handles[1].update({...rowProps(2,true),value:{...rowValue(2),rejected_request_id:requests[1].next.action.request_id,error_code:'SHOT_IDENTITY_UNAVAILABLE'}});});
 await page.waitForTimeout(0);await page.evaluate(()=>handles[1].update(rowProps(2,false)));
 assert.equal(await page.evaluate(()=>snapshot().theme),'4');assert.equal(await page.evaluate(()=>rows[1].querySelector('.agent-shot-tab').disabled),false);
 assert.equal(await page.locator('#row2 .agent-row-status').textContent(),'요청 거절됨');
 receipt.cases.push('Exact NACK returns the title to the confirmed Shot, including native lock/unlock around the same value; no cached disabled flag survives');
 const remount=await page.evaluate(()=>{headerHandle=widget.default(header,headerProps(selected));handles=rows.map((row,i)=>widget.default(row,rowProps(i+1)));rows[2].style.setProperty('height','9px','important');handles[2].update(rowProps(3));return {header:header.querySelector('.hmb-agent-dashboard')===originalHeader,rows:rows.every((row,i)=>row.firstElementChild===originalRows[i]),fields:fields.every((field,i)=>field===originalFields[i]),input:document.querySelector('#native-input')===originalInput,repaired_height:rows[2].style.getPropertyValue('height')};});
 assert.deepEqual(remount,{header:true,rows:true,fields:true,input:true,repaired_height:'42px'});
 receipt.cases.push('Repeated widget factory calls retain header/row/native identities; host geometry corrections still run when presentation is unchanged');
 const outOfOrder=await page.evaluate(async()=>{
  const peer=otherHeader.parentElement.appendChild(document.createElement('div'));
  const peerHandle=widget.default(peer,{value:{...rowValue(5),selected:true,expanded:true},onChange:onRow});
  const before=calls.length, snapshots=[];
  const sample=()=>snapshots.push([
   rows.flatMap((row,i)=>row.querySelector('[aria-expanded=true]')?[i+1]:[]),
   peer.querySelector('.agent-shot-tab').getAttribute('aria-expanded'),snapshot().theme,
  ]);
  for(const n of [1,4]){
   const previous=selected, stale=rowProps(previous);
   rows[n-1].querySelector('.agent-shot-tab').click();
   sample();
   const request=requests.at(-1);
   selected=n;acks[n]=request.next.action.request_id;
   handles[n-1].update(rowProps(n));
   await new Promise(resolve=>requestAnimationFrame(resolve));
   sample();
   handles[previous-1].update(stale);
   sample();
   handles[previous-1].update(rowProps(previous));
   headerHandle.update(headerProps(selected));reorder();request.resolve();
   // A previously selected row can arrive again after its deselection. Its
   // per-shot request ID survives deselection (or is empty on the initial row).
   stale.value.shot_edit_locks=[stale.value.shot];
   handles[previous-1].update(stale);
   await new Promise(requestAnimationFrame);
   sample();
   if(rows[previous-1].querySelector('.agent-shot-row').dataset.renderLocked!=='true')
    throw new Error('Selection filtering discarded a render lock');
   handles[previous-1].update(rowProps(previous));
   handles[n-1].update(rowProps(n));sample();
  }
  peerHandle.cleanup();peer.remove();
  return {writes:calls.length-before,snapshots};
 });
 assert.deepEqual(outOfOrder,{writes:2,snapshots:[1,1,1,1,1,4,4,4,4,4].map(n=>[[n],'true',String(n)])});
 receipt.cases.push('Selection ACK before the previous row clears keeps one page per Agent, including when another Agent shares the channel');
 const styles=await page.evaluate(async code=>{
  // A separate import models a second WidgetLoader. Its row must also work
  // without any Agent header left to supply inherited dashboard styles.
  const second=await import(`data:text/javascript;base64,${btoa(unescape(encodeURIComponent(code)))}#second`);
  const selector="style[data-hmb-agent-row-style]",sheet=document.head.querySelector(selector);
  const identical=sheet?.textContent===header.querySelector("style")?.textContent;
  const peer=document.createElement("div");sdk.append(peer);
  const handle=second.default(peer,rowProps(2));
  const count=document.querySelectorAll(selector).length;
  const observer=new MutationObserver(()=>{});
  observer.observe(document.documentElement,{subtree:true,childList:true});
  reorder();sdk.prepend(peer);reorder();
  const moved=observer.takeRecords().some(change=>[...change.addedNodes,...change.removedNodes]
   .some(node=>node===sheet||node.matches?.("style")||node.querySelector?.(".hmb-agent-shot-accordion style")));
  observer.disconnect();
  const inline=[peer,...rows].some(el=>el.querySelector('style'));
  headerHandle.cleanup();otherHandle.cleanup();handles.forEach(h=>h.cleanup());
  const retained=!!sheet&&document.head.querySelector(selector)===sheet;
  const layout=getComputedStyle(peer.querySelector(".agent-shot-row")).display;
  handle.cleanup();handle.cleanup();peer.remove();
  return {identical,count,moved,inline,retained,layout,remaining:document.querySelectorAll(selector).length};
 },source);
 assert.deepEqual(styles,{identical:true,count:1,moved:false,inline:false,retained:true,layout:"flex",remaining:0});
 receipt.cases.push('Shot rows share one stationary style across WidgetLoader imports; the last standalone row releases it.');
 // Stock Desktop 0.35 prepends a 24px button plus 4px padding to synced widgets.
 const stock=await page.evaluate(()=>{
  const host=document.createElement('section');
  host.className='react-flow__node';document.body.append(host);
  const make=()=>{
   const slot=document.createElement('div');
   slot.innerHTML='<div class="nodrag flex flex-shrink-0 justify-end px-1 pb-1" style="display:flex;padding-bottom:4px">'+
    '<button style="height:24px"><svg width="12" height="12"></svg> Enlarge</button></div><div class="widget-container"></div>';
   host.append(slot);return slot;
  };
  const slots=catalog.shots.map(make),other=make(),mirror=make();
  mirror.dataset.parameterName='HMB_AGENT_SHOT_ROW_2';
  mirror.lastElementChild.style.height='42px';
  other.dataset.parameterName='prompt';
  const measure=()=>slots.map(el=>[el.offsetHeight,el.firstElementChild.offsetHeight,el.innerText.includes('Enlarge')]);
  const before=measure();
  const live=slots.map((el,i)=>widget.default(el.lastElementChild,rowProps(i+1)));
  const mounted=measure();
  const controls=slots.map(el=>['tab','reset','run'].every(name=>el.querySelector('.agent-shot-'+name)?.offsetHeight>0));
  const unrelated=other.firstElementChild.offsetHeight, measured=mirror.offsetHeight;
  const replaced=slots[0].firstElementChild;
  replaced.replaceWith(replaced.cloneNode(true));
  live[0].update(rowProps(1));
  const after=measure();
  live.forEach(h=>h.cleanup());
  const released=slots.map(el=>el.firstElementChild.offsetHeight);
  host.remove();return {before,mounted,controls,unrelated,measured,after,released};
 });
 assert.deepEqual(stock.before,Array(5).fill([28,28,true]));
 assert.deepEqual(stock.mounted,Array(5).fill([42,0,false]));
 assert.deepEqual(stock.after,stock.mounted);
 assert.deepEqual(stock.controls,Array(5).fill(true));
 assert.equal(stock.measured,42);assert.equal(stock.unrelated,28);assert.deepEqual(stock.released,Array(5).fill(28));
 receipt.cases.push('All five Agent slots collapse stock Enlarge padding, preserve unrelated controls and release on cleanup.');
 const placement=await page.evaluate(async()=>{
  const host=document.createElement('section');
  host.className='react-flow__node';
  host.innerHTML='<div class="relative flex flex-col h-full" style="display:flex;flex-direction:column;height:1000px">'+
    '<div data-stack-row></div><div aria-hidden="true" class="grow shrink-0 basis-0" style="flex:1"></div>'+
    '<div class="absolute pointer-events-none" style="position:absolute;visibility:hidden"></div></div>';
  document.body.append(host);
  const stack=host.firstElementChild,[top,spacer,measure]=stack.children;
  const slot=()=>{const el=document.createElement('div');el.setAttribute('data-stack-row','');return el;};
  const tabs=catalog.shots.map(slot),mirrors=tabs.map(()=>document.createElement('div')),form=slot();
  form.innerHTML='<div data-parameter-name="prompt"><input value="Prompt 1"></div>';
  form.style.height='320px';
  const input=form.querySelector('input');
  measure.append(...mirrors);spacer.before(...tabs);tabs[0].after(form);
  let current=1, request, queries=0;
  const props=n=>({value:{...rowValue(n),selected:current===n,expanded:current===n,request_id:'',
    display_page:{prompt:'Prompt '+n}},onChange:next=>{request=next;},
    onLiveChange:page=>{input.value=page.prompt??('Prompt '+current);}});
  const main=widget.default(top,headerProps(1)),controls=tabs.map((tab,i)=>rowModules[i].default(tab,props(i+1)));
  const copies=mirrors.map((mirror,i)=>widget.default(mirror,props(i+1)));
  const inspect=n=>[form.getBoundingClientRect().top===tabs[n-1].getBoundingClientRect().bottom,
    input.value,form.previousElementSibling===tabs[current-1],input===form.querySelector('input'),
    top.getBoundingClientRect().height,spacer.getBoundingClientRect().height];
  const click=n=>tabs[n-1].querySelector('.agent-shot-tab').click();
  const query=host.querySelector;
  host.querySelector=function(selector){if(selector.includes('.hmb-agent-dashboard:not('))queries++;return query.call(this,selector);};
  click(4);
  if (top.style.order) throw Error('Shot selection changed the integrated header order');
  const pending=inspect(4),searches=queries;
  current=4;
  controls.forEach((handle,i)=>{const next=props(i+1);if(i===3)next.value.request_id=request.action.request_id;handle.update(next);});
  const ackBeforeOrder=inspect(4);
  tabs[3].after(form);
  await Promise.resolve();
  const confirmed=inspect(4),released=[...stack.children].every(el=>!el.style.order);
  click(2);
  const reverse=inspect(2);
  const denied=props(2);
  Object.assign(denied.value,{rejected_request_id:request.action.request_id,error_code:'SHOT_IDENTITY_UNAVAILABLE'});
  controls[1].update(denied);
  const rollback=inspect(4),clean=[...stack.children].every(el=>!el.style.order);
  const sizing=mirrors.every(el=>el.style.height==='42px'&&!el.querySelector('button'));
  click(5);
  controls[4].cleanup();
  const disposed=[...stack.children].every(el=>!el.style.order);
  for(const handle of [main,...controls,...copies])handle.cleanup();
  host.remove();
  return {pending,ackBeforeOrder,confirmed,reverse,rollback,searches,released,clean,sizing,disposed};
 });
 const below=n=>[true,'Prompt '+n,true,true,64,406];
 assert.deepEqual(placement,{pending:below(4),ackBeforeOrder:[true,'Prompt 4',false,true,64,406],
   confirmed:below(4),reverse:below(2),rollback:below(4),searches:1,released:true,clean:true,sizing:true,disposed:true});
 receipt.cases.push('Live text is under its own tab before ACK, without moving native DOM. Rejection and disposal restore order. Hidden sizing rows use no controls.');
 const outputSwitch=await page.evaluate(async()=>{
  const host=document.createElement('section');host.className='react-flow__node';
  host.innerHTML='<div class="flex flex-col" style="display:flex;flex-direction:column"></div>';
  document.body.append(host);
  const stack=host.firstElementChild;
  const row=height=>{const el=document.createElement('div');el.setAttribute('data-stack-row','');
   el.style.cssText='overflow:hidden;flex-shrink:0;height:'+height+'px';return el;};
  const tabs=catalog.shots.map(()=>row(42)),body=row(190),output=row(134);
  output.innerHTML='<div data-parameter-name="output"><textarea readonly></textarea></div>';
  const field=output.querySelector('textarea'),text=n=>n===3?'':'Result '+n;
  let current=1,committed=1,live,request;
  const releases=[],samples=[],ids={};
  const clean=()=>[...stack.children].every(el=>!el.style.order&&!el.style.marginBlockEnd);
  const paint=()=>{field.value=live??text(committed);};
  const position=n=>{
   tabs[n-1].after(body,output);
   for(const el of stack.children)el.style.marginBottom=el===stack.lastElementChild?'0px':'4px';
  };
  const commit=()=>{
   committed=current;
   position(current);
   paint();
  };
  stack.append(...tabs);commit();
  const props=n=>({value:{...rowValue(n),selected:current===n,expanded:current===n,request_id:ids[n]||'',
    display_page:{prompt:'Prompt '+n,output:text(n)}},onChange:next=>{request=next;live=undefined;},
    onLiveChange:page=>{live=page.output;if(live===undefined)releases.push(clean());paint();}});
  const controls=tabs.map((el,i)=>widget.default(el,props(i+1)));
  const click=n=>tabs[n-1].querySelector('.agent-shot-tab').click();
  const inspect=n=>[field.value,field===output.querySelector('textarea'),output.getBoundingClientRect().height,
   output.getBoundingClientRect().top-stack.getBoundingClientRect().top,
   body.getBoundingClientRect().top-tabs[n-1].getBoundingClientRect().bottom];
  for(const n of [2,3,4,5,1,5,4,2]){
   const previous=current;
   click(n);const preview=inspect(n);
   current=n;ids[n]=request.action.request_id;
   controls.forEach((h,i)=>h.update(props(i+1)));
   // The row ACK can precede the native output and structure by a full frame.
   await new Promise(requestAnimationFrame);
   const ack=inspect(n);
   commit();await Promise.resolve();
   const first=inspect(n);
   position(previous);await new Promise(requestAnimationFrame);
   const replay=inspect(n);
   position(current);await new Promise(requestAnimationFrame);
   samples.push({n,preview,ack,first,replay,final:inspect(n),clean:clean()});
  }
  click(5);
  const denied=props(5);
  Object.assign(denied.value,{rejected_request_id:request.action.request_id,error_code:'SHOT_IDENTITY_UNAVAILABLE'});
  controls[4].update(denied);
  const rollback=inspect(current);
  click(5);controls[4].cleanup();
  const disposed=inspect(current);
  controls.forEach(h=>h.cleanup());host.remove();
  return {samples,releases,rollback,disposed};
 });
 const expectedOutput=n=>[n===3?'':'Result '+n,true,134,n*46+194,4];
 for(const {n,preview,ack,first,replay,final,clean} of outputSwitch.samples){
  for(const sample of [preview,ack,first,replay,final])assert.deepEqual(sample,expectedOutput(n));
  assert.ok(clean);
 }
 assert.deepEqual(outputSwitch.releases,Array(10).fill(true),'release each preview once after restoring SDK spacing');
 assert.deepEqual(outputSwitch.rollback,expectedOutput(2));
 assert.deepEqual(outputSwitch.disposed,expectedOutput(2));
 receipt.cases.push('FINAL TEXT retains the exact output and geometry across preview, earlier row ACK and native commit, including the last tab and an empty result.');
 receipt.cases.push('Native order replay does not shift the editor across eight switches in both directions, including Shot 05.');
 const checkNativePair=async publication=>{
  const fractional=publication==='fractional';
  const delayed=publication.startsWith('delay-') ? publication.slice(6) : '';
  if(fractional||delayed)publication='early';
  const host=document.createElement('section');host.className='react-flow__node';
  if(fractional)host.style.width='719.328125px';
  const stack=document.createElement('div');stack.className='flex flex-col';
  stack.style.cssText='display:flex;flex-direction:column';host.append(stack);document.body.append(host);
  const css=document.createElement('style');
  css.textContent='.param-field .native-text{display:block;width:100%;height:136px;box-sizing:border-box}';
  host.prepend(css);
  const row=()=>{const el=document.createElement('div');el.setAttribute('data-stack-row','');return el;};
  const tabs=catalog.shots.map(row),names=['prompt','output'];
  const form=names.map(name=>{
   const el=row();
   el.innerHTML='<div data-parameter-name="'+name+'"><div class="param-field" style="position:relative;background:#262626;padding:5px">'+
    '<textarea class="native-text"></textarea></div></div>';
   if(fractional){
    Object.assign(el.querySelector('.param-field').style,{border:'2px solid',padding:'5.5px'});
    Object.assign(el.querySelector('textarea').style,{height:'136.25px',margin:'1.5px'});
   }
   return el;
  });
  const context=row();
  context.innerHTML='<div data-parameter-name="additional_context"><input value="unchanged"></div>';
  // Desktop 0.34 gives these two group headings no data-stack-row attribute.
  const groups=['Tools','Behaviors'].map(name=>{
   const el=document.createElement('div');el.textContent=name;
   el.style.cssText='height:40px;margin-bottom:4px';return el;
  });
  const native=form.map(el=>el.querySelector('textarea'));native[1].readOnly=true;
  const text=(n,i)=>(i?'FINAL TEXT':'Prompt')+' 0'+n+'\n'+'문장 '+n;
  let current=2,request,liveCalls=0;
  const position=()=>tabs[current-1].after(form[0],context,...groups,form[1]);
  stack.append(...tabs);position();native.forEach((el,i)=>{el.value=text(2,i);});
  const props=n=>({value:{...rowValue(n),selected:current===n,expanded:current===n,request_id:'',
    display_page:{prompt:text(n,0),output:text(n,1),
     additional_context:publication==='other-context'&&n===3?'Shot 03 only':'unchanged'}},
    onChange:next=>{request=next;},onLiveChange:()=>liveCalls++});
  const initial=n=>{
   const p=props(n);
   if(publication!=='early')delete p.value.display_page;
   return p;
  };
  const controls=tabs.map((el,i)=>widget.default(el,initial(i+1)));
  const frame=()=>new Promise(requestAnimationFrame);
  const inspect=()=>form.map((el,i)=>{
   const copy=el.querySelector('[data-hmb-prepared-text]'),field=native[i];
   const rect=field.getBoundingClientRect(),cover=copy?.getBoundingClientRect();
   return [(copy||field).value,field===el.querySelector('textarea:not([data-hmb-prepared-text])'),
    !copy||copy.readOnly&&copy.inert&&copy.getAttribute('aria-hidden')==='true'&&copy.tabIndex===-1&&
    getComputedStyle(copy).pointerEvents==='none'&&['x','y','width','height'].every(k=>rect[k]===cover[k]),
    el.querySelectorAll('[data-hmb-prepared-text]').length];
  });
  const top=el=>el.getBoundingClientRect().top;
  const start=top(form[1]),moves=[],sample=()=>{
   const base=context.getBoundingClientRect().bottom;
   if(top(groups[0])!==base||top(groups[1])!==base+44||top(form[1])!==base+88)
    throw new Error('The output lost its Tools / Behaviors spacing during '+publication);
   const delta=top(form[1])-start;
   if(moves.at(-1)!==delta)moves.push(delta);
  };
  sample();tabs[2].querySelector('.agent-shot-tab').click();sample();
  if(publication!=='early'){
   // During Desktop restore, the SDK can deliver the structural order for
   // Shot 03 before that shot's text or the matching selection reply.
   const below=n=>form[0].getBoundingClientRect().top===tabs[n-1].getBoundingClientRect().bottom;
   const clean=()=>[...stack.children].every(el=>!el.style.order);
   const pending=inspect();
   if (publication==='during-restore'||publication==='other-context') {
    controls[2].update(props(3));
    await frame();sample();
    const early=inspect(),locked=tabs[2].querySelector('.agent-shot-run').disabled;
    const p=props(3);p.value.selected=p.value.expanded=true;p.value.request_id=request.action.request_id;
    current=3;position();controls[2].update(p);
    let contextCheck={};
    if(publication==='other-context'){
     await frame();sample();
     contextCheck={beforeNative:inspect(),held:below(2)&&context.querySelector('input').value==='unchanged'};
     context.querySelector('input').value=p.value.display_page.additional_context;
    }
    native.forEach((el,i)=>{el.value=text(3,i);});
    for(let i=0;i<3;i++){await frame();sample();}
    const committed=inspect(),restored=below(3)&&clean();
    controls.forEach(h=>h.cleanup());host.remove();
    return {early,locked,...contextCheck,committed,restored,liveCalls,moves};
   }
   const replyFirst=publication==='ack-first',hasPage=publication!=='missing';
   current=3;if(!replyFirst)position();await frame();sample();
   const held=below(2)&&!clean(),beforeReply=inspect();
   controls.forEach((h,i)=>{
    const p=hasPage&&i===2?props(i+1):initial(i+1);
    if(i===2)p.value.request_id=request.action.request_id;
    h.update(p);
   });
   await frame();sample();
   const ack=inspect(),aligned=below(hasPage?3:2);
   if(replyFirst){position();await frame();sample();}
   native.forEach((el,i)=>{el.value=text(3,i);});
   for(let i=0;i<3;i++){await frame();sample();}
   const committed=inspect(),restored=below(3)&&clean();
   controls.forEach(h=>h.cleanup());host.remove();
   return {pending,held,beforeReply,ack,aligned,committed,restored,liveCalls,moves};
  }
  const projected=[inspect()],untouched=native.every((el,i)=>el.value===text(2,i));
  current=3;
  controls.forEach((h,i)=>{const p=props(i+1);if(i===2)p.value.request_id=request.action.request_id;h.update(p);});
  await frame();sample();projected.push(inspect());
  position();native[0].value=text(3,0);
  await frame();sample();projected.push(inspect());
  if(delayed){
   if(delayed==='updated')native[1].value='New SDK output';
   await new Promise(resolve=>setTimeout(resolve,delayed==='timeout'?1100:420));
   const waiting=inspect();
   if(delayed==='arrival'){
    native[1].value=text(3,1);
    await frame();await frame();await frame();
   }else if(delayed!=='timeout'&&delayed!=='updated'){
    native[0].dispatchEvent(new Event(delayed,{bubbles:true,cancelable:true}));
   }
   const end=inspect(),values=native.map(el=>el.value);
   controls.forEach(h=>h.cleanup());host.remove();
   return {waiting,end,values};
  }
  // An SDK echo restores the old output for a frame after the initial match.
  native[1].value=text(3,1);await frame();
  // The old structural order can echo separately from the text, too.
  current=2;position();native[1].value=text(2,1);await frame();sample();projected.push(inspect());
  current=3;position();await frame();sample();
  native[1].value=text(3,1);await frame();await frame();await frame();
  sample();const committed=inspect();
  tabs[1].querySelector('.agent-shot-tab').click();
  const reverse=inspect(),denied=props(2);
  Object.assign(denied.value,{rejected_request_id:request.action.request_id,error_code:'SHOT_IDENTITY_UNAVAILABLE'});
  controls[1].update(denied);
  const rollback=inspect();
  controls.forEach(h=>h.cleanup());host.remove();
  return {projected,untouched,committed,reverse,rollback,liveCalls,moves};
 };
 const prepared=await page.evaluate(checkNativePair,'early');
 const expectedPair=(n,copies)=>['Prompt','FINAL TEXT'].map(label=>[label+' 0'+n+'\n문장 '+n,true,true,copies]);
 assert.deepEqual(prepared,{projected:Array(4).fill(expectedPair(3,1)),untouched:true,
  committed:expectedPair(3,0),reverse:expectedPair(2,1),rollback:expectedPair(3,0),liveCalls:0,moves:[0,42]});
 assert.deepEqual(await page.evaluate(checkNativePair,'fractional'),prepared,
  'The temporary text must match the original fractional bounds during selection and rollback.');
 for(const action of ['arrival','pointerdown','focusin','beforeinput','input','updated','timeout']){
  const {waiting,end,values}=await page.evaluate(checkNativePair,'delay-'+action);
  if(action==='timeout'||action==='updated')assert.deepEqual(waiting,end);
  else assert.deepEqual(waiting,expectedPair(3,1),'The old result must stay covered while the SDK updates.');
  const output=action==='arrival'?expectedPair(3,0)[1][0]:
   action==='updated'?'New SDK output':expectedPair(2,0)[1][0];
  assert.deepEqual(values,[expectedPair(3,0)[0][0],output]);
  assert.deepEqual(end,values.map(value=>[value,true,true,0]),action);
 }
 receipt.cases.push('Fractional bounds, delayed native result, direct editing, changed SDK output and timeout all release the prepared pair safely.');
 receipt.cases.push('Desktop fields show Shot 03 together through early ACK and stale Shot 02 output, then release on commit or rejection without changing SDK values.');
 assert.deepEqual(await page.evaluate(checkNativePair,'during-restore'),
  {early:expectedPair(3,1),locked:true,committed:expectedPair(3,0),restored:true,liveCalls:0,moves:[0,42]});
 receipt.cases.push('Restored text arriving before selection ACK paints once and leaves execution locked.');
 assert.deepEqual(await page.evaluate(checkNativePair,'other-context'),
  {early:expectedPair(2,0),locked:true,beforeNative:expectedPair(2,0),held:true,
   committed:expectedPair(3,0),restored:true,liveCalls:0,moves:[0,42]});
 receipt.cases.push('Late restore with different additional context holds the old shot together until the native page commits.');
 for(const publication of ['reply','missing','ack-first']){
  const restored=await page.evaluate(checkNativePair,publication);
  assert.deepEqual(restored,{pending:expectedPair(2,0),held:true,beforeReply:expectedPair(2,0),
   ack:publication==='missing'?expectedPair(2,0):expectedPair(3,1),aligned:true,
   committed:expectedPair(3,0),restored:true,liveCalls:0,moves:[0,42]});
 }
 receipt.cases.push('Restored Shot 02 stays under its own tab until Shot 03 receives matching text on ACK or in the next native update.');
 receipt.cases.push('Tools and Behaviors retain 88px and output moves once by 42px whether ACK precedes or follows SDK order.');
 await page.evaluate(()=>{
  const only=document.createElement('section');only.className='react-flow__node';
  only.style.cssText='display:flex;flex-direction:column';
  only.innerHTML='<div data-parameter-name="rulesets"></div><div data-parameter-name="output_language" id="language" style="height:240px;min-height:240px;flex:1"></div><div data-parameter-name="output_schema"></div>';
  document.body.append(only);
  window.language=only.querySelector('#language');window.languageWrites=[];
  let value='';let acknowledge=null;
  const onChange=next=>new Promise(resolve=>{languageWrites.push(next);acknowledge=()=>{value=next;handle.update(props());resolve();};});
  const props=(disabled=false)=>({parameterName:'output_language',value,disabled,onChange});
  let handle=widget.default(language,props());
  window.ackLanguage=()=>acknowledge();window.lockLanguage=disabled=>handle.update(props(disabled));
  window.remountLanguage=()=>{handle=widget.default(language,props());};window.disposeLanguage=()=>handle.cleanup();
 });
 const language=page.locator('#language');
 const korean=language.getByRole('radio',{name:'한국어'}),english=language.getByRole('radio',{name:'영어'});
 const checked=language.locator('[role="radio"][aria-checked="true"]');
 assert.equal(await checked.count(),1);
 assert.equal(await checked.textContent(),'한국어');
 const layout=await language.evaluate(element=>({before:element.previousElementSibling.dataset.parameterName,
   after:element.nextElementSibling.dataset.parameterName,height:element.getBoundingClientRect().height,
   gap:element.nextElementSibling.getBoundingClientRect().top-element.querySelector('[role="radiogroup"]').getBoundingClientRect().bottom,
   widths:[...element.querySelectorAll('button')].map(button=>button.getBoundingClientRect().width)}));
 assert.equal(layout.before,'rulesets');assert.equal(layout.after,'output_schema');assert.ok(Math.abs(layout.widths[0]-layout.widths[1])<1);
 assert.equal(layout.height,38);assert.ok(layout.gap>=0&&layout.gap<=4);
 const selectedColor='rgb(189, 140, 255)';
 assert.equal(await korean.evaluate(button=>getComputedStyle(button).backgroundColor),selectedColor);
 await korean.click();await english.click();
 assert.deepEqual(await page.evaluate(()=>languageWrites),['ko'],'the visual default can be explicitly saved and pending input cannot overtake it');
 await page.evaluate(()=>ackLanguage());
 await english.click();
 assert.equal(await checked.count(),1);assert.equal(await checked.textContent(),'영어');
 assert.equal(await language.evaluate(async el=>{
   const changes=[];
   const observer=new MutationObserver(batch=>changes.push(...batch));
   observer.observe(el,{subtree:true,attributes:true,childList:true});
   for(let i=0;i<50;i++)lockLanguage(false);
   await Promise.resolve();observer.disconnect();
   return changes.length;
 }),0,'Unchanged output options should not trigger DOM mutations.');
 await page.mouse.move(1,1);
 assert.equal(await english.evaluate(button=>getComputedStyle(button).backgroundColor),selectedColor);
 assert.notEqual(await korean.evaluate(button=>getComputedStyle(button).backgroundColor),selectedColor);
 await page.evaluate(()=>{ackLanguage();language.style.setProperty('height','240px','important');remountLanguage();});
 assert.equal(await language.evaluate(element=>element.getBoundingClientRect().height),38);
 await english.press('ArrowLeft');await page.evaluate(()=>ackLanguage());
 assert.equal(await checked.count(),1);assert.equal(await checked.textContent(),'한국어');
 assert.deepEqual(await page.evaluate(()=>languageWrites),['ko','en','ko']);
 await korean.click();await page.evaluate(()=>lockLanguage(true));
 assert.equal(await korean.isDisabled(),true);assert.equal(await english.isDisabled(),true);
 assert.equal(await checked.count(),1);assert.deepEqual(await page.evaluate(()=>languageWrites),['ko','en','ko']);
 await page.evaluate(()=>disposeLanguage());
 receipt.cases.push('Output language highlights exactly one option in bright purple and restores the compact row after a host resize while preserving keyboard and render locks');
 assert.deepEqual(errors,[]);assert.equal(receipt.external_requests,0);receipt.passed=true;
 console.log(`HMB Agent stable accordion header: PASS (${receipt.cases.length} cases; original Widget; external/model/render/live calls 0)`);
}finally{await browser.close();fs.writeFileSync(path.join(out,'agent-stable-accordion-header.json'),JSON.stringify(receipt,null,2)+'\n');}
