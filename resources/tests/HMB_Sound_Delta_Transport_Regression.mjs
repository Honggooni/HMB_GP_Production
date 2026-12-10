// UI-only full/delta transport: ordered replay, lost replies, two mounts and real audio.
import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';
import {hmbReduceSoundTransport as reduce,hmbSoundState} from '../../widgets/HMBSoundLibraryWidget.js';

const track={instance_id:'clip',source_uid:'source-0',relative_path:'SFX/tone.wav',name:'Fixture',role:'SFX',purpose:'both',channel_uuid:'',shot_uuid:'',preview_url:'/tone.wav',media_signature:'fixture',duration_seconds:30,in_seconds:0,out_seconds:null,start_seconds:0,gain_db:0,enabled:true};
const assets=Array.from({length:5000},(_,i)=>({source_uid:`source-${i}`,relative_path:`SFX/source-${i}.wav`,name:`Sound ${i}`,role:'SFX',extension:'.wav',preview_url:'/tone.wav'}));
const state=hmbSoundState({schema:'hmb-sound-library-ui',version:1,revision:1,project_id:'fixture',project_uid:'project',project_root:'C:/fixture/Ai_Ct_audio',channel_uuid:'',shot:{channel_uuid:'',shot_uuid:'',name:'Only'},shot_catalog:{},assets,tracks:[track],status:'Ready'});
const meta=(sequence,mode='full',extra={})=>({schema:'hmb-sound-ui-transport',version:1,stream_id:'stream-1',catalog_key:'catalog-1',sequence,mode,...extra});
const full=(sequence,value=state,extra={})=>({...value,__hmb_sound_transport:meta(sequence,'full',extra)});
const delta=(sequence,base,values={},extra={})=>({schema:'hmb-sound-ui-patch',version:1,__hmb_sound_transport:meta(sequence,'delta',{base_sequence:base,...extra}),values,removed:[]});
let current=reduce(hmbSoundState({}),null,full(1));
assert.equal(current.kind,'full');
assert.equal(current.state.assets.length,5000);
let metadataAssetReads=0;
const monitored={...current.state,assets:new Proxy(current.state.assets,{get(target,key){
 if(typeof key==='string'&&/^\d+$/.test(key))metadataAssetReads++;
 return Reflect.get(target,key);
}})};
const metadataOnly=reduce(monitored,current.transport,delta(2,1,{status:'Ready to preview'}));
assert.equal(metadataAssetReads,0,'A status delta must not examine any of the 5,000 previously validated assets');
assert.equal(metadataOnly.state.assets,monitored.assets);
let next=reduce(current.state,current.transport,delta(2,1,{status:'Changed'}));
assert.equal(next.kind,'delta');assert.equal(next.state.status,'Changed');assert.equal(next.state.assets.length,5000);
assert.equal(reduce(next.state,next.transport,delta(2,1,{status:'duplicate'})).kind,'ignored');
assert.equal(reduce(next.state,next.transport,delta(4,3,{tracks:[]})).needsSync,true,'A lost predecessor must not remove tracks');
assert.equal(reduce(next.state,next.transport,{__hmb_sound_command:{id:'echo',action:'remove'}}).kind,'ignored');
assert.equal(reduce(next.state,next.transport,structuredClone(next.state)).needsSync,false,'Actual native finalized_value echo must not create a sync loop');
const oldEcho=reduce(next.state,next.transport,{...next.state,revision:0,status:'Older native result'});
assert.equal(oldEcho.kind,'ignored');assert.equal(oldEcho.state,next.state);
assert.equal(oldEcho.needsSync,false,'An old echo from the same scope cannot rewind state or block authoring');
const decorativeEcho=reduce(next.state,next.transport,{...next.state,status:'Saved workflow restored'});
assert.equal(decorativeEcho.needsSync,false,'A same-revision status echo cannot block authoring');
assert.equal(decorativeEcho.state,next.state,'The ordered status and shot stay authoritative');
for(const material of [{busy:true},{ack_command_id:'different-ack'},
 {shot_edit_locks:[{channel_uuid:'channel',shot_uuid:'shot'}]},{tracks:[]}]){
 assert.equal(reduce(next.state,next.transport,{...next.state,status:'Saved workflow restored',...material}).needsSync,true,
  'Material differences at the current revision still request an authoritative snapshot');
}
assert.equal(reduce(next.state,next.transport,{...next.state,project_uid:'other',revision:0}).needsSync,true,'A foreign scope still requests an authoritative snapshot');
assert.equal(reduce(next.state,next.transport,delta(3,2,{assets:[]})).needsSync,true);
assert.equal(reduce(next.state,next.transport,delta(3,2,{unknown:1})).needsSync,true);
assert.equal(reduce(next.state,next.transport,delta(3,2,{}, {catalog_key:'other'})).needsSync,true);
assert.equal(reduce(hmbSoundState({}),null,delta(3,2)).needsSync,true,'A new mount cannot render a delta as a full document');
const restarted=reduce(next.state,next.transport,full(1,state,{stream_id:'stream-2'}));
assert.equal(restarted.kind,'full');assert.equal(reduce(restarted.state,restarted.transport,full(99)).kind,'ignored','Retired publisher cannot overwrite new stream');
const first=reduce(hmbSoundState({}),null,state);
assert.equal(first.kind,'full');assert.equal(reduce(first.state,first.transport,delta(9,8)).needsSync,true);
const gapA=reduce(next.state,next.transport,full(8,{...state,status:'Recovered'}));
assert.equal(gapA.state.status,'Recovered');assert.equal(reduce(gapA.state,gapA.transport,delta(9,8,{busy:true})).state.busy,true);
assert.equal(reduce(next.state,next.transport,full(2,next.state),true).kind,'full','Same-sequence authoritative read can complete recovery');
assert.equal(reduce(next.state,next.transport,full(1,state),true).kind,'ignored','Delayed read cannot rewind a newer delta');
assert.equal(reduce(hmbSoundState({}),null,full(0),true).kind,'full','Pre-publish read may begin at sequence zero');
assert.equal(reduce(hmbSoundState({}),null,full(0)).kind,'ignored','Ordinary events still require a published sequence');

const require=createRequire(import.meta.url);
let playwright;
try{playwright=require('playwright');}catch{playwright=require(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));}
const executablePath=process.env.HMB_COLOR_LUT_TEST_BROWSER||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
assert.ok(fs.existsSync(executablePath),'Actual browser required; unavailable is not a passing skip');
const source=fs.readFileSync(new URL('../../widgets/HMBSoundLibraryWidget.js',import.meta.url));
const nativeBundle=process.env.HMB_SOUND_TEST_EDITOR_BUNDLE;
const stockBundle=process.env.HMB_SOUND_STOCK_EDITOR_BUNDLE;
let stockReply='(response,node,param)=>{const modal=response.data.open_modal;window.dispatchEvent(new CustomEvent("openModal:"+modal.modal_type,{detail:{node_name:node,parameter_name:param,...modal}}));}';
if(stockBundle){
 const editor=fs.readFileSync(stockBundle,'utf8');
 assert.match(editor,/request\(`SendNodeMessageRequest`,\{node_name:\w+,optional_element_name:\w+,message_type:\w+,message:\w+\}\)/);
 const dispatch=editor.match(/let a=t\.open_modal\|\|e\.open_modal;if\(a\)\{let e=`openModal:[^;]+;window\.dispatchEvent\(new CustomEvent\(e,\{detail:\{node_name:a\.node_name\|\|r,parameter_name:a\.parameter_name\|\|i,\.\.\.a\}\}\)\)\}/);
 assert.ok(dispatch,'Stock button must support a scoped response callback');
 stockReply='(e,r,i)=>{let t=e.data||e;'+dispatch[0]+'}';
}
const nativeSource=fs.readFileSync(nativeBundle||new URL('../editor/hmb-color-lut-native-header.js',import.meta.url),'utf8');
const nativeRead=nativeSource.slice(nativeSource.indexOf('function hmbBindNativeSoundSnapshot('),nativeSource.indexOf('function hmbUseColorLUTNativeHeader('));
assert.ok(nativeRead.includes('HMBGetSoundUISnapshotRequest'));
if(nativeBundle)assert.ok(nativeSource.includes('getSessionId(){return this.sessionId}'),'Pinned editor client has a native session getter');
const wav=Buffer.alloc(44+48000*2*30);wav.write('RIFF');wav.writeUInt32LE(wav.length-8,4);wav.write('WAVE',8);wav.write('fmt ',12);wav.writeUInt32LE(16,16);wav.writeUInt16LE(1,20);wav.writeUInt16LE(1,22);wav.writeUInt32LE(48000,24);wav.writeUInt32LE(96000,28);wav.writeUInt16LE(2,32);wav.writeUInt16LE(16,34);wav.write('data',36);wav.writeUInt32LE(wav.length-44,40);
const html=`<!doctype html><html data-hmb-native-deletion-guard="engine-preflight" data-hmb-native-deletion-protection-version="2"><body style="margin:0;display:flex"><div class="react-flow__node" data-id="a" style="width:800px;height:850px"><div id="a" style="height:850px"></div></div><div class="react-flow__node" data-id="b" style="width:800px;height:850px"><div id="b" style="height:850px"></div></div><script type="module">
import mount from '/widget.js';
window.state=${JSON.stringify(state)};window.seq=1;window.stream='stream-1';window.requests=[];window.reads=[];window.owners={};window.bridges={};window.disabled=false;window.autoSync=true;window.fastTimers=false;window.session='session-A';
const nativeTimeout=window.setTimeout.bind(window);window.setTimeout=(fn,ms,...args)=>nativeTimeout(fn,window.fastTimers&&[1500,3000,4500,12000].includes(ms)?Math.ceil(ms/30):ms,...args);
window.stockReply=${stockReply};
window.full=()=>({...window.state,__hmb_sound_transport:{schema:'hmb-sound-ui-transport',version:1,stream_id:window.stream,catalog_key:'catalog-1',sequence:window.seq,mode:'full'}});
window.props=(id,value)=>({value,disabled:window.disabled,onChange:request=>window.requests.push({id,value:request})});
let hmbNativeStudioFlowEpoch=1;window.nextFlow=()=>hmbNativeStudioFlowEpoch++;
const Xd={getSessionId:()=>window.session,request:(type,request,options)=>{
  window.reads.push({type,request,options});
  if(window.rejectSync)return Promise.reject(new Error('fixture unavailable'));
  if(!window.autoSync)return new Promise(()=>{});
  const reply={node_name:window.wrongOwner?'foreign':request.node_name,altered_workflow_state:window.dirtyReply===true,snapshot:window.full()};
  if(window.holdRead)return new Promise(resolve=>{window.completeRead=()=>resolve(reply);});
  return Promise.resolve(reply);
}};
const Id=Xd;
${nativeRead}
window.bindRead=id=>{window.bridges[id]?.();const owner=window.owners[id];window.bridges[id]=hmbBindNativeSoundSnapshot(document.getElementById(id),id,()=>window.owners[id]===owner);};
window.delta=(values={},skip=[])=>{const base=window.seq++;window.state={...window.state,...values};const payload={schema:'hmb-sound-ui-patch',version:1,__hmb_sound_transport:{schema:'hmb-sound-ui-transport',version:1,stream_id:window.stream,catalog_key:'catalog-1',sequence:window.seq,base_sequence:base,mode:'delta'},values,removed:[]};for(const [id,owner]of Object.entries(window.owners))if(!skip.includes(id))owner.update(window.props(id,payload));return payload;};
for(const id of ['a','b']){window.owners[id]=mount(document.getElementById(id),window.props(id,window.full()));window.bindRead(id);}
window.ready=true;</script></body></html>`;
const server=http.createServer((req,res)=>{if(req.url==='/tone.wav'){res.setHeader('Content-Type','audio/wav');res.setHeader('Content-Length',wav.length);res.end(wav);}else{res.setHeader('Content-Type',req.url==='/widget.js'?'text/javascript':'text/html');res.end(req.url==='/widget.js'?source:html);}});
await listenBrowserSafeLoopback(server);
let browser;
try{
 browser=await playwright.chromium.launch({executablePath,headless:true,args:['--autoplay-policy=no-user-gesture-required']});
 const page=await browser.newPage({viewport:{width:1640,height:950}});page.setDefaultTimeout(8000);const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
 await page.goto(`http://127.0.0.1:${server.address().port}`);await page.waitForFunction(()=>window.ready);
 assert.equal(await page.locator('#a [data-asset]').count(),80,'Large catalog keeps original bounded rendering');
 const statusCardWrites=await page.evaluate(()=>{
   const observer=new MutationObserver(()=>{});
   observer.observe(document.querySelector('#a .hs-catalog'),{attributes:true,childList:true,subtree:true});
   window.delta({status:'Metadata only'});
   const writes=observer.takeRecords().length;observer.disconnect();return writes;
 });
 assert.equal(statusCardWrites,0,'A footer status update must not repaint visible catalog cards');
 await page.locator('#b [data-preview-track="clip"]').click();
 await page.waitForFunction(()=>{const a=document.querySelector('#b audio');return !a.paused&&a.readyState>=2&&a.currentTime>.01;});
 await page.evaluate(()=>{window.audio=document.querySelector('#b audio');window.audio.currentTime=2;});
 await page.waitForFunction(()=>!window.audio.seeking&&window.audio.currentTime>=2);
 await page.evaluate(()=>{window.delta({status:'lost by B'},['b']);window.delta({status:'Recovered by read-only full'});});
 await page.waitForFunction(()=>document.querySelector('#b [role=status]').textContent==='Recovered by read-only full');
 assert.equal(await page.evaluate(()=>window.reads.length),1,'One lost event requests one full snapshot only for the affected widget');
 assert.deepEqual(await page.evaluate(()=>window.reads[0]),{type:'HMBGetSoundUISnapshotRequest',request:{node_name:'b',expected_stream_id:'stream-1'},options:{timeoutMs:5000}});
 assert.equal(await page.evaluate(()=>window.requests.length),0,'Recovery must not use the native property writer');
 assert.equal(await page.evaluate(()=>window.audio===document.querySelector('#b audio')&&!window.audio.paused&&window.audio.currentTime>=2),true);
 await page.waitForTimeout(100);
 assert.equal(await page.evaluate(()=>window.reads.length),1,'Successful read must not create a synchronization loop');
 await page.evaluate(()=>window.delta({tracks:[...window.state.tracks,{
   ...window.state.tracks[0],instance_id:'spare',source_uid:'source-1',relative_path:'SFX/source-1.wav',
 }]}));
 const removeSpare=page.locator('#a [data-remove="spare"]');
 const removeClip=page.locator('#a [data-remove="clip"]');
 await removeSpare.click();
 const command=await page.evaluate(()=>window.requests.at(-1).value);
 assert.deepEqual(Object.keys(command),['__hmb_sound_command']);assert.ok(JSON.stringify(command).length<512,'5000-asset catalog must not be sent upstream with an edit');
 assert.equal(command.__hmb_sound_command.action,'remove');
 assert.equal(command.__hmb_sound_command.instance_id,'spare');
 await page.evaluate(()=>{window.seq++;for(const [id,owner]of Object.entries(window.owners))owner.update(window.props(id,window.full()));});
 assert.equal(await removeSpare.isDisabled(),true,'Unrelated full refresh does not acknowledge an in-flight edit');
 await page.evaluate(()=>{
   const {id,instance_id}=window.requests.at(-1).value.__hmb_sound_command;
   window.delta({revision:2,ack_command_id:id,tracks:window.state.tracks.filter(t=>t.instance_id!==instance_id)});
   for(const [key,owner]of Object.entries(window.owners))owner.update(window.props(key,structuredClone(window.state)));
 });
 for(const mount of ['#a','#b']){
   assert.deepEqual(await page.locator(mount+' [data-instance]').evaluateAll(rows=>rows.map(row=>row.dataset.instance)),['clip']);
 }
 assert.equal(await removeClip.isEnabled(),true);
 // A saved workflow status echo must not block cards, even when no read
 // response or later ordered packet arrives. Real state changes still recover.
 const readsBeforeStatusEcho=await page.evaluate(()=>window.reads.length);
 await page.evaluate(()=>{
   window.rejectSync=true;
   window.owners.a.update(window.props('a',{...window.state,status:'plain echo from different delivery order'}));
 });
 assert.equal(await removeClip.isEnabled(),true);
 assert.equal(await page.evaluate(()=>window.reads.length),readsBeforeStatusEcho);
 await page.evaluate(()=>window.owners.a.update(window.props('a',{...window.state,busy:true})));
 await page.waitForFunction(()=>document.querySelector('#a [role=status]').textContent.includes('다시 연결하는 중'));
 await page.evaluate(()=>window.delta({status:'ordered update received'}));
 assert.equal(await page.locator('#a [role=status]').textContent(),'ordered update received');
 assert.equal(await removeClip.isEnabled(),true);
 await page.evaluate(()=>{window.rejectSync=false;});
 // A locked widget can recover through the same read-only path.
 await page.evaluate(()=>{window.disabled=true;window.delta({status:'locked gap'},['a']);window.delta({status:'locked read succeeded'});});
 await page.waitForFunction(()=>document.querySelector('#a [role=status]').textContent==='locked read succeeded');
 assert.equal(await removeClip.isDisabled(),true);
 const beforeLocked=await page.evaluate(()=>window.reads.length);
 // An unavailable session/backend stops at the retry limit. Unlock can retry.
 await page.evaluate(()=>{window.disabled=true;window.fastTimers=true;window.rejectSync=true;window.delta({status:'one omitted'},['a']);window.lastGap=window.delta({status:'locked recovered'});});
 await page.waitForFunction(()=>document.querySelector('#a [role=status]').textContent.includes('새로고침으로 다시 확인'));
 assert.equal(await page.evaluate(()=>window.reads.length),beforeLocked+3);
 assert.equal(await removeClip.isDisabled(),true);
 assert.equal(await page.evaluate(()=>window.reads.at(-1).type),'HMBGetSoundUISnapshotRequest');
 await page.evaluate(()=>{window.disabled=false;window.rejectSync=false;for(const [id,owner]of Object.entries(window.owners))owner.update(window.props(id,window.lastGap));});
 await page.waitForFunction(()=>document.querySelector('#a [role=status]').textContent==='locked recovered');
 assert.equal(await page.evaluate(()=>window.reads.length),beforeLocked+4);
 // Lost authoring acknowledgement is queried, never resubmitted; a full
 // same-revision state permits a visible uncertain outcome rather than deadlock.
 await page.evaluate(()=>{window.disabled=false;window.fastTimers=true;window.delta({status:'ready for dropped command'});});
 await removeClip.click();
 const beforeTimeout=await page.evaluate(()=>({writes:window.requests.length,reads:window.reads.length}));
 await page.waitForFunction(()=>document.querySelector('#a [role=status]').textContent.includes('변경 완료를 확인하지 못했습니다'));
 assert.equal(await page.evaluate(()=>window.requests.length),beforeTimeout.writes);
 assert.equal(await page.evaluate(()=>window.reads.length),beforeTimeout.reads+1);
 assert.equal(await removeClip.isEnabled(),true);
 assert.equal(await page.locator('#a [data-instance="clip"]').count(),1,'Uncertain removal is not replayed or assumed successful');
 // A read issued before a newer observed gap cannot falsely complete recovery.
 await page.evaluate(async()=>{const {default:mount}=await import('/widget.js');window.owners.a.cleanup();window.owners.a=mount(document.getElementById('a'),window.props('a',window.full()));window.bindRead('a');});
 await page.evaluate(()=>{window.fastTimers=false;window.holdRead=true;window.delta({status:'first missing'},['a']);window.delta({status:'held older reply'});});
 await page.waitForFunction(()=>typeof window.completeRead==='function');
 await page.evaluate(async()=>{window.delta({status:'another missing'},['a']);window.delta({status:'latest after delayed reply'});window.holdRead=false;window.completeRead();delete window.completeRead;await Promise.resolve();});
 assert.match(await page.locator('#a [role=status]').textContent(),/다시 연결하는 중/);
 await page.waitForFunction(()=>document.querySelector('#a [role=status]').textContent==='latest after delayed reply');
 // After a same-node publisher restart, the first full may be lost. The
 // valid new-stream gap targets that new lifetime, not the retired stream.
 await page.evaluate(()=>{window.retiredFull=window.full();window.stream='stream-2';window.seq=1;window.owners.b.update(window.props('b',window.full()));window.delta({status:'new stream recovered'});});
 await page.waitForFunction(()=>document.querySelector('#a [role=status]').textContent==='new stream recovered');
 assert.equal(await page.evaluate(()=>window.reads.at(-1).request.expected_stream_id),'stream-2');
 await page.evaluate(()=>window.owners.a.update(window.props('a',window.retiredFull)));
 assert.equal(await page.locator('#a [role=status]').textContent(),'new stream recovered');
 assert.equal(await page.evaluate(()=>window.requests.length),beforeTimeout.writes,'No additional property writes for either recovery race');
 // Test exact editor bridge fences directly. The callback target and requested
 // node remain local to the mounted native owner under every response race.
 const fences=await page.evaluate(async()=>{
   const result={};let delivered=0;const target=document.getElementById('a');
   const read=()=>target.dispatchEvent(new CustomEvent('hmb-sound-read-snapshot',{detail:{node_name:'b',expectedStreamId:window.stream,receive:()=>{delivered++;}}}));
   let before=window.reads.length;
   window.session='';read();await Promise.resolve();result.unboundSession=window.reads.length===before;
   window.session='session-A';window.wrongOwner=true;read();await Promise.resolve();result.wrongOwner=delivered===0;
   window.wrongOwner=false;window.dirtyReply=true;read();await Promise.resolve();result.dirtyReply=delivered===0;
   window.dirtyReply=false;window.holdRead=true;read();window.nextFlow();window.completeRead();await Promise.resolve();result.flowEpoch=delivered===0;
   read();window.session='session-B';window.completeRead();await Promise.resolve();result.changedSession=delivered===0;
   read();window.bridges.a();window.completeRead();await Promise.resolve();result.retiredOwner=delivered===0;
   window.holdRead=false;delete window.completeRead;window.bindRead('a');read();await Promise.resolve();
   result.exactNode=delivered===1&&window.reads.at(-1).request.node_name==='a';
   return result;
 });
 assert.ok(Object.values(fences).every(Boolean),JSON.stringify(fences));
 // New mount receives a patch only. A missing server response stops after
 // three read requests; cleanup cancels every pending retry.
 await page.evaluate(()=>{window.owners.a.cleanup();window.bridges.a();delete window.owners.a;window.autoSync=false;window.fastTimers=true;window.reads=[];window.requests=[];});
 await page.evaluate(async()=>{const {default:mount}=await import('/widget.js');const gap={schema:'hmb-sound-ui-patch',version:1,__hmb_sound_transport:{schema:'hmb-sound-ui-transport',version:1,stream_id:window.stream,catalog_key:'catalog-1',sequence:window.seq,base_sequence:window.seq-1,mode:'delta'},values:{status:'must not render'},removed:[]};window.owners.a=mount(document.getElementById('a'),window.props('a',gap));window.bindRead('a');});
 await page.waitForFunction(()=>document.querySelector('#a [role=status]').textContent.includes('새로고침으로 다시 확인'));
 assert.equal(await page.evaluate(()=>window.reads.length),3);
 assert.equal(await page.locator('#a [data-action=refresh]').isDisabled(),false);
 assert.equal(await page.evaluate(()=>window.requests.length),0);
 await page.evaluate(()=>{window.autoSync=true;});await page.locator('#a [data-action=refresh]').click();
 await page.waitForFunction(()=>document.querySelector('#a [data-instance="clip"]')!==null);
 assert.equal(await page.evaluate(()=>window.reads.length),4);
 await page.evaluate(()=>{window.autoSync=false;window.delta({},['a']);window.delta({status:'cleanup while retry pending'});});
 await page.waitForFunction(()=>window.reads.length===5);
 await page.evaluate(()=>{window.owners.a.cleanup();window.owners.b.cleanup();window.bridges.a();window.bridges.b();window.countAtCleanup=window.reads.length;});
 await page.waitForTimeout(400);
 assert.equal(await page.evaluate(()=>window.reads.length),await page.evaluate(()=>window.countAtCleanup));
 assert.equal(await page.locator('audio').count(),0);assert.deepEqual(errors,[]);
 // An older editor without the new read bridge must never fall back to a write.
 await page.evaluate(async()=>{const {default:mount}=await import('/widget.js');window.requests=[];window.reads=[];window.owners.a=mount(document.getElementById('a'),window.props('a',{schema:'hmb-sound-ui-patch',version:1,__hmb_sound_transport:{schema:'hmb-sound-ui-transport',version:1,stream_id:window.stream,catalog_key:'catalog-1',sequence:window.seq,base_sequence:window.seq-1,mode:'delta'},values:{},removed:[]}));});
 await page.waitForFunction(()=>document.querySelector('#a [role=status]').textContent.includes('새로고침으로 다시 확인'));
 assert.deepEqual(await page.evaluate(()=>[window.requests.length,window.reads.length]),[0,0]);
 await page.evaluate(()=>window.owners.a.cleanup());
 // On stock Griptape, use the scoped native node-message result only when a
 // baseline is missing. The hidden transport is never a parameter write.
 const stock=await page.evaluate(async()=>{
   const {default:mount}=await import('/widget.js'), container=document.getElementById('a');
   const lease='a'.repeat(32), parameter='HMB_SOUND_READBACK';
   const row=document.createElement('div'), button=document.createElement('button');
   row.dataset.parameterName=parameter;row.dataset.paramNode='a';button.innerHTML='<i class="hmb-sound-readback-icon hmb-sound-lease-'+lease+'"></i>';
   row.append(button);container.parentElement.append(row);
   let clicks=0,writes=0;
   button.onclick=()=>{clicks++;button.disabled=true;};
   const props=value=>({value,nodeName:'a',parameterName:'HMB_SOUND_UI_STATE',onChange:()=>{writes++;}});
   const full=(sequence,status)=>({...window.full(),status,busy:false,project_root:'C:/fixture/Ai_Ct_audio',__hmb_sound_transport:{...window.full().__hmb_sound_transport,sequence}});
   const delta=sequence=>({schema:'hmb-sound-ui-patch',version:1,__hmb_sound_transport:{...full(sequence,'').__hmb_sound_transport,mode:'delta',base_sequence:sequence-1},values:{},removed:[]});
   const status=()=>container.querySelector('[role=status]')?.textContent;
   const reply=(sequence,overrides={})=>window.stockReply({data:{open_modal:{
     modal_type:'hmb-sound-readback-'+lease,read_id:'stock-request-'+sequence,snapshot:full(sequence,'stock recovered'),...overrides}}},'a',parameter);
   let owner=mount(container,props(full(1,'ready'))); const hidden=getComputedStyle(row).display==='none';
   owner.update(props(delta(2)));await Promise.resolve();const ordinaryClicks=clicks;
   owner.update(props(delta(4)));await Promise.resolve();const firstClick=clicks;
   reply(4,{node_name:'b'});reply(4,{parameter_name:'HMB_SOUND_READBACK_other'});reply(4,{read_id:''});reply(4,{modal_type:'hmb-sound-readback-'+'b'.repeat(32)});reply(3);
   const fenced=status().includes('다시 연결');
   await new Promise(r=>setTimeout(r,70));const joined=clicks===firstClick;
   button.disabled=false;reply(4);const recovered=status()==='stock recovered';
   reply(8,{snapshot:full(8,'duplicate reply')});const duplicateIgnored=status()==='stock recovered';
   const beforeTimeoutClicks=clicks;
   container.querySelector('[data-action="refresh"]').click();
   await new Promise(r=>setTimeout(r,450));
   button.disabled=false;reply(4);
   const droppedAckReadOnce=clicks===beforeTimeoutClicks+1&&writes===1&&status().includes('변경 완료를 확인하지 못했습니다');
   owner.update(props(delta(7)));await Promise.resolve();owner.cleanup();reply(7);
   owner=mount(container,props(full(8,'new view')));reply(7);const disposedIgnored=status()==='new view';
   button.disabled=false;owner.update(props(delta(10)));await Promise.resolve();container.parentElement.removeChild(row);
   reply(10);const detachedIgnored=status().includes('다시 연결');owner.cleanup();
   return {hidden,ordinaryClicks,firstClick,fenced,joined,recovered,duplicateIgnored,droppedAckReadOnce,disposedIgnored,detachedIgnored,writes};
 });
 assert.deepEqual(stock,{hidden:true,ordinaryClicks:0,firstClick:1,fenced:true,joined:true,recovered:true,duplicateIgnored:true,droppedAckReadOnce:true,disposedIgnored:true,detachedIgnored:true,writes:1});
 await page.evaluate(async()=>{
   const {default:mount}=await import('/widget.js');
   const scope={channel_uuid:"channel-a",shot_uuid:"shot-a"};
   const doc={...window.state,channel_uuid:scope.channel_uuid,shot:scope,
     shot_catalog:{channel_uuid:scope.channel_uuid,shots:[{...scope,name:"A",number:1},{...scope,shot_uuid:"shot-b",name:"B",number:2}]},
     tracks:[{...window.state.tracks[0],...scope}],shot_edit_locks:[],verified_shots:[]};
   window.state=doc;window.seq++;window.owners.a=mount(document.getElementById('a'),window.props('a',window.full()));
   window.delta({shot_edit_locks:[scope],verified_shots:[scope]},['b']);
 });
 const running=page.locator('#a [data-shot-row="shot-a"]');
 assert.equal(await running.locator('[data-hmb-shot-check="true"]').innerText(),'01');
 assert.equal(await running.locator('[data-shot-lock]').count(),1);
 assert.equal(await running.locator('[data-shot]').isEnabled(),true);
 assert.equal(await running.locator('[data-remove]').isDisabled(),true);
 assert.equal(await page.locator('#a [data-shot="shot-b"]').isEnabled(),true);
 const soundHeader=page.locator('#a [data-sound-toggle-surface="header"]');
 await soundHeader.dispatchEvent('dblclick',{button:0});
 assert.equal(await page.locator('#a [data-sound-view=compact] [data-shot-row="shot-a"] [data-shot-lock]').count(),1);
 await page.evaluate(()=>window.delta({shot_edit_locks:[]},['b']));
 assert.equal(await running.locator('[data-shot-lock]').count(),0);
 assert.equal(await running.locator('[data-remove]').isEnabled(),true);
 assert.equal(await running.locator('[data-hmb-shot-check="true"]').evaluate(el=>getComputedStyle(el,'::before').fontSize),'20px');
 await page.evaluate(()=>window.delta({verified_shots:[]},['b']));
 assert.equal(await running.locator('[data-hmb-shot-check="false"]').count(),1);
 await page.evaluate(()=>window.owners.a.cleanup());
 console.log(JSON.stringify({pass:true,pureReducer:true,actualChrome:true,twoMounts:true,nativeFullEcho:true,localAudioPreserved:true,boundedRecovery:3,commandBytes:JSON.stringify(command).length,assets:5000,cleanupNoRetry:true,nativeReadonlyBridge:true,lockedReadonlyRecovery:true,propertyWritesAfterRead:0,noBridgeNoWrite:true,observedSequenceFloor:true,missedNewStreamFull:true,metadataAssetReads,stock,stockButtonBundle:!!stockBundle,compiledEditor:!!nativeBundle,bridgeFences:fences}));
}finally{await browser?.close();await new Promise(resolve=>server.close(resolve));}
