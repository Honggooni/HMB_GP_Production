// Actual Chrome: transport races, original-audio preview ownership and native disabled state.
import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';
import {hmbSoundState,hmbSoundShotRows,hmbSoundFolders} from '../../widgets/HMBSoundLibraryWidget.js';

assert.deepEqual(hmbSoundState({value:'bad'}).tracks,[]);
assert.deepEqual(hmbSoundState({value:{tracks:'bad',assets:null,shot_catalog:[]}}).assets,[]);
assert.equal(hmbSoundState({value:{busy:'true'}}).busy,false);
assert.deepEqual(Object.fromEntries(hmbSoundFolders(hmbSoundState({folders:['새 폴더/빈 폴더','Dialogue'],assets:[]}))),{'Dialogue':0,'새 폴더':0,'새 폴더/빈 폴더':0});
assert.deepEqual(hmbSoundState({folders:['../escape','/outside','C:/outside','빈 폴더']}).folders,['빈 폴더']);
const require=createRequire(import.meta.url);
let playwright;
try{playwright=require('playwright');}catch{try{playwright=require(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));}catch{}}
const executablePath=process.env.HMB_COLOR_LUT_TEST_BROWSER || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
if(!playwright||!fs.existsSync(executablePath)){
 console.log('Sound Library shape checks PASS; real browser not_run (runtime unavailable)');process.exit(0);
}
const source=fs.readFileSync(new URL('../../widgets/HMBSoundLibraryWidget.js',import.meta.url));
const wav=Buffer.alloc(44+48000*2*8);wav.write('RIFF');wav.writeUInt32LE(wav.length-8,4);wav.write('WAVE',8);wav.write('fmt ',12);wav.writeUInt32LE(16,16);wav.writeUInt16LE(1,20);wav.writeUInt16LE(1,22);wav.writeUInt32LE(48000,24);wav.writeUInt32LE(96000,28);wav.writeUInt16LE(2,32);wav.writeUInt16LE(16,34);wav.write('data',36);wav.writeUInt32LE(wav.length-44,40);
const track={instance_id:'clip-1',source_uid:'sound-1',relative_path:'Dialogue/voice.wav',name:'Voice <literal>',role:'Dialogue',purpose:'both',
 channel_uuid:'',shot_uuid:'',duration_seconds:1,in_seconds:0,out_seconds:null,start_seconds:0,gain_db:0,enabled:true,loop:false,lipsync:false,transcript:' exact <script>never()</script> & words ',target:'hero',preview_url:'/tone.wav'};
const state={schema:'hmb-sound-library-ui',version:1,revision:1,project_id:'showA',project_uid:'project-a',project_root:'C:/synthetic/showA/Ai_Ct_audio',
 projects:[{project_id:'showA',project_root:'C:/synthetic/showA/Ai_Ct_audio'}],assets:[{source_uid:'sound-1',name:'Voice',relative_path:'Dialogue/voice.wav',role:'Dialogue',extension:'.wav',preview_url:'/tone.wav'}],
 shot:{channel_uuid:'',shot_uuid:''},shot_catalog:{shots:[]},tracks:[track],busy:false,status:'Ready',error_code:'',ack_command_id:''};
const html=`<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#0a121e}#widget{width:1140px;height:830px}</style><main class="react-flow"><section class="react-flow__node selected" data-id="sound-node" style="height:830px"><div id="widget"></div></section></main><script type="module">
import mount from '/widget.js';window.state=${JSON.stringify(state).replaceAll('<','\\u003c')};window.commands=[];window.throwTransport=false;window.disabled=false;
window.nativeEvents=[];window.geometryUpdates=[];
for(const phase of ['ready','retire'])document.addEventListener('hmb-color-lut-header-'+phase,event=>window.nativeEvents.push([phase,event.detail.container.id]));
window.props=()=>({value:window.state,disabled:window.disabled,updateNodeInternals:id=>window.geometryUpdates.push(id),onChange:v=>{window.commands.push(v);if(window.throwTransport)throw new Error('synthetic transport');}});
window.controller=mount(document.getElementById('widget'),window.props());window.ready=true;</script>`;
const server=http.createServer((req,res)=>{if(/^\/tone(?:[23])?\.wav/.test(req.url)){
 res.setHeader('Content-Type','audio/wav');res.setHeader('Accept-Ranges','bytes');
 const range=String(req.headers.range||'').match(/^bytes=(\d+)-(\d*)$/);
 if(range){const start=Number(range[1]),end=Math.min(wav.length-1,range[2]?Number(range[2]):wav.length-1);res.writeHead(206,{'Content-Range':`bytes ${start}-${end}/${wav.length}`,'Content-Length':end-start+1});res.end(wav.subarray(start,end+1));}
 else{res.setHeader('Content-Length',wav.length);res.end(wav);}
 }else{res.setHeader('Content-Type',req.url==='/widget.js'?'text/javascript; charset=utf-8':'text/html; charset=utf-8');res.end(req.url==='/widget.js'?source:html);}});
await listenBrowserSafeLoopback(server);
let browser;
try{
 browser=await playwright.chromium.launch({executablePath,headless:true,args:['--autoplay-policy=no-user-gesture-required']});
 const page=await browser.newPage({viewport:{width:1500,height:950}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 page.setDefaultTimeout(6000);
 await page.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
 await page.goto(`http://127.0.0.1:${server.address().port}`);await page.waitForFunction(()=>window.ready);
 const scopedPage=await browser.newPage();
 await scopedPage.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
 await scopedPage.goto(`http://127.0.0.1:${server.address().port}`);await scopedPage.waitForFunction(()=>window.ready);
 await scopedPage.evaluate(()=>{
   window.dialogueAssets=window.state.assets;
   window.state={...window.state,assets:[],folders:['Dialogue','Music'],catalog_folder:null};
   window.controller.update(window.props());
 });
 assert.equal(await scopedPage.locator('.hs-asset').count(),0);
 assert.equal(await scopedPage.locator('audio').getAttribute('src'),null);
 assert.equal(await scopedPage.locator('[data-folder]').count(),3);
 assert.equal(await scopedPage.locator('[data-folder] b').count(),0,'Unvisited folders have no count');
 assert.equal(await scopedPage.locator('.hs-folder-list button:not([data-folder])').count(),0,'Only real folders and All belong in the browser.');
 assert.doesNotMatch(await scopedPage.locator('.hs-folder-list').innerText(),/현재 목록의 종류|종류별 보기|대사|효과음|환경음|음악/);
 assert.equal(await scopedPage.evaluate(()=>window.commands.length),0);
 await scopedPage.locator('[data-folder="Dialogue"]').click();
 const browse=await scopedPage.evaluate(()=>window.commands[0].__hmb_sound_command);
 assert.deepEqual([browse.action,browse.folder],['browse','Dialogue']);
 await scopedPage.evaluate(id=>{
   window.state={...window.state,ack_command_id:id,folders:['Dialogue','Dialogue/Take 2','Music'],
     assets:window.dialogueAssets,catalog_folder:'Dialogue'};
   window.controller.update(window.props());
 },browse.id);
 assert.equal(await scopedPage.locator('.hs-asset').count(),1);
 assert.equal(await scopedPage.locator('[data-folder="Dialogue"] b').innerText(),'1');
 assert.equal(await scopedPage.locator('[data-folder="Dialogue/Take 2"] b, [data-folder="Music"] b, [data-folder=""] b').count(),0);
 assert.equal(await scopedPage.locator('[data-folder="Dialogue"]').getAttribute('class'),'active');
 assert.equal(await scopedPage.evaluate(()=>window.commands.length),1,'Choosing one folder does not request its children or the whole project');
 await scopedPage.locator('[data-folder=""]').click();
 const browseAll=await scopedPage.evaluate(()=>window.commands.at(-1).__hmb_sound_command);
 assert.deepEqual([browseAll.action,browseAll.folder],['browse','']);
 await scopedPage.evaluate(id=>{
   const take={...window.dialogueAssets[0],relative_path:'Dialogue/Take 2/voice.wav',source_uid:'sound-2'};
   window.state={...window.state,ack_command_id:id,catalog_folder:'',assets:[...window.dialogueAssets,take]};
   window.controller.update(window.props());
 },browseAll.id);
 for(const [folder,count] of [['','2'],['Dialogue','2'],['Dialogue/Take 2','1'],['Music','0']]){
   assert.equal(await scopedPage.locator(`[data-folder="${folder}"] b`).innerText(),count);
 }
 assert.equal(await scopedPage.evaluate(()=>window.commands.length),2);
 // .133/.135 give excess node height to a spacer below the native parameter rows.
 await scopedPage.addStyleTag({content:`
   .node-content{height:calc(100% - 46px)}.node-body{position:relative}
   .h-full{height:100%}.flex{display:flex}.flex-col{flex-direction:column}
   .flex-shrink-0,.shrink-0{flex-shrink:0}.overflow-hidden{overflow:hidden}
   .grow{flex-grow:1}.basis-0{flex-basis:0}.min-h-0{min-height:0}.absolute{position:absolute}
 `});
 await scopedPage.evaluate(async()=>{
   const node=document.querySelector('.react-flow__node'),mount=document.querySelector('#widget');
   node.style.height='900px';mount.style.height='620px';
   node.innerHTML=`<header style="height:46px">Flow In</header><section class="node-content">
     <div class="node-body relative flex flex-col h-full">
       <div data-stack-row data-stack-param class="flex-shrink-0 overflow-hidden" style="height:620px;margin-bottom:4px"><div id="sound-param" data-parameter-name="HMB_SOUND_UI_STATE"><div class="flex flex-col h-full"></div></div></div>
       <div data-stack-row data-stack-param class="flex-shrink-0 overflow-hidden" style="height:40px;margin-bottom:4px"><div data-parameter-name="HMB_SOUND_READBACK"><button id="readback">상태 확인</button></div></div>
       <div data-stack-row data-stack-param class="flex-shrink-0 overflow-hidden" style="height:40px"><div data-parameter-name="HMB_SITE_FOLDER_DRAFT"><button id="folder-draft">폴더 선택</button></div></div>
       <div id="sibling" class="flex-shrink-0 overflow-hidden" style="height:34px">Other native parameter</div>
       <div id="spacer" aria-hidden="true" class="min-h-0 grow shrink-0 basis-0"></div>
       <div class="absolute left-0 right-0 pointer-events-none" style="visibility:hidden"><div data-parameter-name="HMB_SOUND_UI_STATE"><div id="measure" style="height:40px;overflow:hidden"></div></div></div>
     </div></section>`;
   document.querySelector('#sound-param > div').append(mount);
   const product=await import('/widget.js');
   const measure=document.querySelector('#measure');
   window.measureReads=0;
   measure.addEventListener('hmb-sound-read-snapshot',()=>window.measureReads++);
   window.gap={schema:'hmb-sound-ui-patch',version:1,values:{},removed:[],__hmb_sound_transport:{
     schema:'hmb-sound-ui-transport',version:1,stream_id:'measure',catalog_key:'catalog',sequence:3,base_sequence:2,mode:'delta'}};
   window.measurement=product.default(measure,{...window.props(),value:window.gap});
 });
 assert.deepEqual(await scopedPage.evaluate(()=>{
   window.measureState={...window.state,__hmb_sound_transport:{...window.gap.__hmb_sound_transport,mode:'full'}};
   window.measurement.update({...window.props(),value:window.measureState});
   window.measurement.update({...window.props(),value:{...window.gap,values:{status:'Updated'},
     __hmb_sound_transport:{...window.gap.__hmb_sound_transport,sequence:4,base_sequence:3}}});
   const el=document.querySelector('#measure');
   return [window.measureReads,el.hasAttribute('data-hmb-color-lut-widget'),
     el.querySelectorAll('audio,button,style,[data-asset]').length,window.nativeEvents];
 }),[0,false,0,[['ready','widget']]],'The hidden measurement row must not request a snapshot, duplicate the catalog, or publish a header.');
 const allocation=()=>scopedPage.evaluate(()=>Object.fromEntries(
   ['.react-flow__node','#widget .hmb-sound','#spacer','#sibling','#measure'].map(s=>[s,document.querySelector(s).offsetHeight])
 ));
 const expanded={'.react-flow__node':900,'#widget .hmb-sound':820,'#spacer':0,'#sibling':34,'#measure':40};
 assert.deepEqual(await allocation(),expanded,'Expanded Sound takes unused height and preserves native sibling and measurement rows.');
 // Hidden fields still have native fallback rows in both editor versions.
 // Check their wrappers, not just the inner buttons. The buttons still handle stock actions.
 assert.deepEqual(await scopedPage.evaluate(()=>{
   const rows=[],clicks=[];
   for(const key of ['readback','folder-draft']){
     const button=document.getElementById(key);
     rows.push(button.closest('[data-stack-row]').offsetHeight);
     button.addEventListener('click',()=>clicks.push(key),{once:true});
     button.click();
   }
   return {rows,clicks};
 }),{rows:[0,0],clicks:['readback','folder-draft']});
 const layoutHeader=scopedPage.locator('#widget [data-sound-toggle-surface="header"]');
 const activeCompactHostRules=()=>scopedPage.evaluate(()=>Array.from(document.styleSheets)
   .flatMap(sheet=>Array.from(sheet.cssRules))
   .filter(rule=>rule.selectorText?.includes('.react-flow__node')&&rule.selectorText.includes('[data-sound-view="compact"]')).length);
 assert.equal(await activeCompactHostRules(),0,'Expanded Sound does not leave compact ancestor selectors active across the canvas.');
 await layoutHeader.dblclick({position:{x:45,y:20}});
 const compact=await allocation();
 assert.equal(await activeCompactHostRules(),1,'Only the compact panel publishes its host sizing rule.');
 assert.equal(await scopedPage.locator('#widget .hmb-sound').getAttribute('data-sound-view'),'compact');
 assert.ok(compact['.react-flow__node']<expanded['.react-flow__node']-200);
 assert.equal(compact['#sibling'],34);assert.equal(compact['#measure'],40);
 await layoutHeader.dblclick({position:{x:45,y:20}});
 assert.deepEqual(await allocation(),expanded,'Reopening restores the saved node height without a black spacer.');
 assert.equal(await activeCompactHostRules(),0,'Returning to expanded mode releases its compact host sizing rule.');
 // The native scroll layout can put the same row inside a fixed group or a scrolling body.
 for (const mode of ['fixed','scroll']) {
   await scopedPage.evaluate(mode=>{
     const row=document.querySelector('#sound-param').parentElement;
     const rows=[row,row.nextElementSibling,row.nextElementSibling.nextElementSibling];
     const group=document.createElement('div');
     row.before(group);
     if(mode==='fixed'){
       group.className='flex flex-col flex-shrink-0 px-3';
       group.append(...rows);
     }else{
       group.dataset.testid='node-body-scroll';
       group.className='relative flex flex-col min-h-0 flex-shrink';
       group.innerHTML='<div class="min-h-0 overflow-y-auto overflow-x-hidden px-3"><div class="flex flex-col"></div></div>';
       group.firstChild.firstChild.append(...rows);
     }
     group.id='sound-branch';
   },mode);
   assert.deepEqual(await allocation(),expanded,`No unused height under Sound in the ${mode} branch`);
   await scopedPage.evaluate(()=>{document.querySelector('.react-flow__node').style.height='970px';});
   assert.deepEqual(await allocation(),{...expanded,'.react-flow__node':970,'#widget .hmb-sound':890});
   await scopedPage.evaluate(()=>{
     document.querySelector('.react-flow__node').style.height='900px';
     const branch=document.querySelector('#sound-branch');
     branch.replaceWith(...branch.querySelectorAll('[data-stack-row]'));
   });
 }
 await scopedPage.evaluate(()=>{
   // The screenshot case, with no project attached and no other visible fields.
   document.getElementById('sibling').remove();
   document.querySelector('.react-flow__node').style.height='710px';
   window.state={...window.state,revision:3,assets:[],folders:[],catalog_folder:null,tracks:[],
     project_id:'',project_root:'',project_uid:'',status:'샷 컨텍스트가 필요합니다.',error_code:'SOUND_CONTEXT_REQUIRED'};
   window.controller.update(window.props());
 });
 assert.equal(await scopedPage.locator('#widget .hs-shot-head strong').innerText(),'Only');
 assert.match(await scopedPage.locator('#widget .hs-status').innerText(),/SOUND_CONTEXT_REQUIRED/);
 assert.ok(await scopedPage.evaluate(()=>Math.abs(document.querySelector('.react-flow__node').getBoundingClientRect().bottom-
   document.querySelector('#widget .hs-status').getBoundingClientRect().bottom)<=1),'The Only status reaches the bottom of the native body.');
 await scopedPage.evaluate(()=>{
   document.querySelector('.react-flow__node').style.height='900px';
   document.getElementById('spacer').insertAdjacentHTML('beforebegin','<div id="sibling" class="flex-shrink-0 overflow-hidden" style="height:34px">Other native parameter</div>');
 });
 await scopedPage.locator('#sound-param').evaluate(el=>el.dataset.parameterName='OTHER_PARAMETER');
 assert.deepEqual(await allocation(),{...expanded,'#widget .hmb-sound':620,'#spacer':112},'Other native parameters retain the stock allocator.');
 assert.deepEqual(await scopedPage.evaluate(async()=>{
   const el=document.querySelector('#measure');
   el.closest('.absolute').style.visibility='visible';
   await Promise.resolve();
   const cards=el.querySelectorAll('[data-asset]').length,waiting=!!el.querySelector('[data-sound-sync-waiting]');
   window.measurement.cleanup();
   return [cards,waiting,window.measureReads,el.childElementCount,window.nativeEvents];
 }),[2,false,0,0,[['ready','widget'],['ready','measure'],['retire','measure']]],'A reused measurement row must mount exactly once with the latest snapshot and delta.');
 assert.deepEqual(await scopedPage.evaluate(async()=>{
   const el=document.querySelector('#measure'),{default:mount}=await import('/widget.js');
   const controller=mount(el,{...window.props(),value:window.gap});
   controller.update({...window.props(),value:window.measureState});
   await Promise.resolve();
   const result=[window.measureReads,!!el.querySelector('[data-sound-sync-waiting]'),el.querySelectorAll('[data-asset]').length];
   controller.cleanup();
   return result;
 }),[0,false,2],'A same-tick full snapshot must cancel initial recovery without locking a restored catalog.');
 await scopedPage.evaluate(base=>{
   const sample=base.assets[0];
   window.state={...base,revision:4,catalog_folder:"",folders:["Dialogue"],assets:[sample,
     ...Array.from({length:160},(_,i)=>({...sample,source_uid:"clip-"+i,name:"Clip "+i,relative_path:"Dialogue/"+i+".wav"}))]};
   window.controller.update(window.props());
 },state);
 await scopedPage.locator('#widget [data-preview-asset="sound-1"]').click();
 await scopedPage.waitForFunction(()=>document.querySelector('#widget audio').currentTime>0);
 const paging=await scopedPage.evaluate(async()=>{
   const host=document.getElementById("widget"),find=selector=>host.querySelector(selector);
   const audio=find("audio"),time=audio.currentTime,player=find("[data-preview-asset]"),search=find("[data-search]");
   const track=find("[data-instance]"),catalog=find(".hs-catalog"),folder=find("[data-folder]");
   catalog.scrollTop=110;
   const top=catalog.scrollTop,commands=window.commands.length;
   const observer=new MutationObserver(()=>{});
   observer.observe(find(".hmb-sound"),{subtree:true,childList:true});
   const addedCards=()=>observer.takeRecords().flatMap(record=>[...record.addedNodes])
     .reduce((n,node)=>n+(node.matches?.("[data-asset]")?1:node.querySelectorAll?.("[data-asset]").length||0),0);
   const steps=[];
   for(let step=0;step<2;step++){
     const existing=[...host.querySelectorAll("[data-asset]")],more=find("[data-more]");
     const start=performance.now();
     more.click();
     steps.push({ms:Number((performance.now()-start).toFixed(2)),added:addedCards(),retired:existing.filter(el=>!el.isConnected).length,
       total:host.querySelectorAll("[data-asset]").length,button:step===0?more===find("[data-more]"):!find("[data-more]")});
   }
   const order=[...host.querySelectorAll("[data-asset]")].every((node,i)=>node.dataset.asset===window.state.assets[i].source_uid);
   const playback=audio===find("audio")&&!audio.paused&&audio.currentTime>=time&&player===find("[data-preview-asset]")
     &&player.getAttribute("aria-pressed")==="true"&&top>0&&catalog.scrollTop===top&&catalog.isConnected;
   const toggle=()=>find("[data-sound-toggle-surface]").dispatchEvent(new MouseEvent("dblclick",{bubbles:true}));
   toggle();
   window.state={...window.state,revision:5,status:"Compact"};
   window.controller.update(window.props());
   toggle();
   const compactAdds=addedCards();
   find('[data-action="refresh"]').click();
   const locked=find("[data-folder]").disabled&&find('[data-add="clip-159"]').disabled;
   window.state={...window.state,revision:6,ack_command_id:window.commands.at(-1).__hmb_sound_command.id};
   window.controller.update(window.props());
   const unlocked=!find("[data-folder]").disabled&&!find('[data-add="clip-159"]').disabled&&find('[data-add="sound-1"]').disabled;
   audio.pause();
   audio.play=()=>Promise.reject(new Error("Synthetic preview failure"));
   find("[data-preview-asset]").click();
   await Promise.resolve();
   delete audio.play;
   const notice=find(".hs-status").textContent.includes("미리듣기"),noticeAdds=addedCards();
   find("[data-preview-asset]").click();
   const recovered=!find(".hs-status").textContent.includes("미리듣기");
   observer.disconnect();
   // A filter may hide the playing asset. Re-attach feedback when More
   // makes its card visible again, without loading a second audio source.
   const last='[data-preview-asset="clip-159"]';
   find(last).click();
   await audio.play();
   const started=audio.currentTime;
   const filter=find("[data-search]");
   filter.value="Clip";
   filter.dispatchEvent(new InputEvent("input",{bubbles:true}));
   const hidden=!find(last);
   find("[data-more]").click();
   const restored=hidden&&find(last)?.getAttribute("aria-pressed")==="true"&&audio.currentTime>=started&&!audio.paused;
   return {steps,order,playback,compactAdds,locked,unlocked,notice,noticeAdds,recovered,restored,
     retained:search===find("[data-search]")&&track===find("[data-instance]")&&folder===find("[data-folder]"),
     commands:window.commands.slice(commands).map(v=>v.__hmb_sound_command.action)};
 });
 console.log("Sound paging 80 + 80 + 1, compact status and preview error",paging);
 assert.deepEqual({...paging,steps:paging.steps.map(({ms,...step})=>step)},{
   steps:[{added:80,retired:0,total:160,button:true},{added:1,retired:0,total:161,button:true}],
   order:true,playback:true,compactAdds:0,locked:true,unlocked:true,notice:true,noticeAdds:0,recovered:true,restored:true,retained:true,commands:["refresh"]
 });
 await scopedPage.close();
 await page.evaluate(()=>{window.state={...window.state,folders:['새 폴더/빈 폴더','Music']};window.controller.update(window.props());});
 assert.equal(await page.locator('[data-folder="새 폴더/빈 폴더"] span').innerText(),'빈 폴더');
 assert.equal(await page.locator('[data-folder="새 폴더/빈 폴더"] b').innerText(),'0');
 await page.locator('[data-folder="새 폴더/빈 폴더"]').click();
 assert.equal(await page.locator('[data-folder="새 폴더/빈 폴더"]').getAttribute('class'),'active');
 await page.locator('[data-folder=""]').click();
 assert.equal(await page.locator('[data-project],.hs-project,[data-action="projects"]').count(),0,'No project-selection UI exists.');
 assert.equal(await page.locator('audio').evaluate(a=>a.paused&&!a.getAttribute('src')),true,'Mount never loads or auto-plays audio.');
 await page.locator('[data-preview-track="clip-1"]').click();
 await page.locator('audio').evaluate(a=>{window.ownedAudio=a;a.currentTime=.1;});
 await page.evaluate(()=>{window.state={...window.state,revision:2,status:'new host status'};window.controller.update(window.props());});
 assert.equal(await page.locator('audio').evaluate(a=>a===window.ownedAudio),true,'Host updates must preserve the actual playing media element.');
 assert.equal(await page.locator('audio').evaluate(a=>a.paused),false);
 await page.locator('audio').evaluate(a=>a.pause());
 const boundName=page.locator('[data-instance="clip-1"] .hs-bound-name');
 assert.equal(await boundName.textContent(),track.name);
 assert.equal(await boundName.getAttribute('title'),track.name);
 assert.equal(await boundName.locator('*').count(),0,'The sound name renders as literal text.');
 await page.evaluate(()=>{
   window.boundInputs=[];window.canvasBoundInputs=[];
   const canvas=document.querySelector('.react-flow');
   for(const type of ['click','dblclick']){
     const record=events=>event=>{if(event.target.closest('.hs-bound-name'))events.push([event.type,event.isTrusted]);};
     canvas.addEventListener(type,record(window.boundInputs),true);
     canvas.addEventListener(type,record(window.canvasBoundInputs));
   }
 });
 const checkBoundName=async()=>{
   assert.equal(await page.locator('[data-detail-drawer]').count(),0);
   assert.equal(await page.getByText('사운드 상세',{exact:true}).count(),0);
   assert.equal(await page.locator('[data-hmb-sound-widget]').getAttribute('data-sound-view'),'expanded');
   assert.deepEqual(await page.evaluate(()=>window.state.tracks),[track],'Clicking the title preserves the saved sound metadata.');
   assert.deepEqual(await page.evaluate(()=>window.commands),[]);
   assert.deepEqual(await page.evaluate(()=>window.canvasBoundInputs),[],'Sound title interactions do not reach canvas handlers.');
   assert.equal(await page.locator('audio').evaluate(a=>a===window.ownedAudio&&a.paused),true);
 };
 await boundName.click();
 await checkBoundName();
 await boundName.dblclick();
 await checkBoundName();
 assert.deepEqual(await page.evaluate(()=>window.boundInputs),[['click',true],['click',true],['click',true],['dblclick',true]]);
 const removeBound=page.locator('[data-remove="clip-1"]');
 await removeBound.click();
 assert.equal(await page.evaluate(()=>window.commands.length),1);
 assert.equal(await page.evaluate(()=>window.commands[0].__hmb_sound_command.action),'remove');
 assert.deepEqual(await page.evaluate(()=>window.commands[0].__hmb_sound_command.context),{project_uid:'project-a',channel_uuid:'',shot_uuid:'',revision:2});
 assert.equal(await removeBound.isDisabled(),true,'A pending edit locks further removal.');
 await page.evaluate(()=>window.controller.update(window.props()));
 assert.equal(await removeBound.isDisabled(),true,'An unchanged old echo must not release a pending command.');
 await page.locator('[data-action="cancel"]').click();
 assert.equal(await page.evaluate(()=>window.commands.at(-1).__hmb_sound_command.action),'cancel');
 await page.evaluate(()=>{const id=window.commands.at(-1).__hmb_sound_command.id;window.state={...window.state,revision:3,ack_command_id:id};window.controller.update(window.props());window.throwTransport=true;});
 await removeBound.click();
 assert.match(await page.locator('[role="status"]').textContent(),/SOUND_TRANSPORT_FAILED/);
 assert.equal(await removeBound.isDisabled(),false,'A synchronous transport error must leave a retryable UI.');
 assert.deepEqual(await page.evaluate(()=>window.state.tracks),[track]);
 assert.equal(await page.locator('[data-hmb-native-safety-notice],[data-hmb-native-safety-status]').count(),0,'Normal Sound editing does not show a permanent safety notice.');
 await page.evaluate(()=>{window.throwTransport=false;window.disabled=true;window.controller.update(window.props());});
 assert.equal(await removeBound.isDisabled(),true,'Native Griptape disabled locks authoring.');
 const before=await page.evaluate(()=>window.commands.length);
 await page.locator('[data-preview-track="clip-1"]').click();
 await page.locator('[data-preview-track="clip-1"]').click();
 assert.equal(await page.evaluate(()=>window.commands.length),before,'Playback remains local when native authoring is disabled.');
 await page.evaluate(()=>{window.disabled=false;window.controller.update(window.props());});
 await page.locator('[data-search]').fill('Voice');
 await removeBound.click();
 const remove=await page.evaluate(()=>window.commands.at(-1).__hmb_sound_command);
 assert.equal(remove.action,'remove');assert.equal(remove.instance_id,'clip-1');
 await page.evaluate(id=>{window.state={...window.state,revision:window.state.revision+1,ack_command_id:id,tracks:[]};window.controller.update(window.props());},remove.id);
 await page.locator('[data-search]').fill('');
 assert.equal(await page.evaluate(()=>window.commands.length),before+1);
 assert.equal(await removeBound.count(),0);
 assert.equal(await page.locator('[data-asset="sound-1"]').count(),1,'Removing a shot binding preserves its catalog source.');
 assert.equal(await page.locator('[data-hmb-native-safety-notice]').count(),0,'Removing a binding does not invoke stock node deletion.');
 assert.equal(await page.evaluate(()=>window.ownedAudio.getAttribute('src')),null,'Removed previews release their source.');
 assert.equal(await page.evaluate(()=>window.ownedAudio.paused),true);
 await page.evaluate(()=>{window.deleteEvents=0;document.addEventListener('keydown',event=>{if(event.key==='Delete')window.deleteEvents++;});document.activeElement?.blur();});
 await page.keyboard.press('Delete');
 assert.equal(await page.evaluate(()=>window.deleteEvents),1,'The Sound widget passes Delete through to the stock editor.');
 assert.equal(await page.locator('[data-hmb-native-safety-notice]').count(),0);
 await page.evaluate(()=>{document.documentElement.setAttribute('data-hmb-native-deletion-guard','engine-preflight');document.documentElement.setAttribute('data-hmb-native-deletion-protection-version','2');document.activeElement?.blur();});
 await page.keyboard.press('Delete');
 assert.equal(await page.evaluate(()=>window.deleteEvents),2,'The Sound widget also passes Delete through with engine protection active.');
 assert.equal(await page.locator('[data-hmb-native-safety-notice]').count(),0);
 assert.deepEqual(errors,[]);
 // The approved A design follows the actual source catalog: 1, 3 or 5 UUID
 // rows, no invented +Shot, and no accidental limit of five audio cards.
 const channel='11111111-1111-4111-8111-111111111111';
 const shots=Array.from({length:5},(_,i)=>({shot_uuid:`shot-${i+1}`,number:i+1,name:`Shot ${i+1} · 원본 이름`,revision:1}));
 const assets=Array.from({length:8},(_,i)=>({source_uid:`source-${i}`,name:['Hero_line.wav','Wing_flap.wav','Forest.wav','Impact.wav','Theme.wav','Door.wav','Steps.wav','Birds.wav'][i],relative_path:`${['Dialogue','SFX','Ambience','SFX','Music','SFX','SFX','Ambience'][i]}/asset-${i}.wav`,role:['Dialogue','SFX','Ambience','SFX','Music','SFX','SFX','Ambience'][i],extension:'.wav',preview_url:i===1?'/tone2.wav':'/tone.wav'}));
 assets[7].duration_seconds=1; // Intentionally stale metadata. The source WAV is eight seconds.
 const tracks=assets.slice(0,7).map((a,i)=>({...track,...a,instance_id:`bound-${i}`,channel_uuid:channel,shot_uuid:shots[1].shot_uuid,duration_seconds:8,in_seconds:i===0?1:0,out_seconds:i===0?4:null,start_seconds:100,media_signature:`signature-${i}`}));
 for(const count of [1,3,5]){
   const rows=shots.slice(0,count);
   assert.equal(hmbSoundShotRows(hmbSoundState({value:{shot_catalog:{channel_uuid:channel,shots:rows},shot:{channel_uuid:channel,shot_uuid:rows[0].shot_uuid}}})).length,count);
   await page.evaluate(({rows,assets,tracks,channel})=>{window.state={...window.state,revision:window.state.revision+1,shot_catalog:{channel_uuid:channel,shots:rows},shot:{channel_uuid:channel,shot_uuid:rows[0].shot_uuid},assets,tracks:rows.length>1?tracks:[]};window.controller.update(window.props());},{rows,assets,tracks,channel});
   assert.deepEqual(await page.locator('[data-shot-row]').evaluateAll(nodes=>nodes.map(n=>n.dataset.shotRow)),rows.map(s=>s.shot_uuid));
   assert.deepEqual(await page.locator('.hs-shot-head strong').allTextContents(),rows.map(s=>s.name));
 }
 assert.equal(await page.locator('[data-instance]').count(),7,'Five designs never becomes an audio-card cap.');
 assert.equal(await page.getByRole('button',{name:/\+\s*Shot/}).count(),0);
 const writesBefore=await page.evaluate(()=>window.commands.length);
 await page.locator('[data-shot="shot-3"]').click();
 let request=await page.evaluate(()=>window.commands.at(-1).__hmb_sound_command);
 assert.equal(request.action,'shot');assert.equal(request.shot_uuid,'shot-3');
 await page.evaluate(({id,channel})=>{window.state={...window.state,revision:window.state.revision+1,ack_command_id:id,shot:{channel_uuid:channel,shot_uuid:'shot-3'}};window.controller.update(window.props());},{id:request.id,channel});
 assert.equal(await page.getByText('+ 추가',{exact:true}).count(),0);
 const previewWrites=await page.evaluate(()=>window.commands.length);
 assert.equal(await page.locator('[data-role-filter], .hs-folder-list button:not([data-folder])').count(),0);
 const cards=await page.locator('[data-asset]').evaluateAll(items=>items.map(card=>{
   const bounds=card.getBoundingClientRect();
   const button=card.querySelector('[data-preview-asset]'),play=button.getBoundingClientRect();
   const x=bounds.left+bounds.width/2,y=bounds.top+bounds.height/2;
   return {height:bounds.height,centered:Math.abs(x-play.left-play.width/2)<1&&Math.abs(y-play.top-play.height/2)<1,
     unobstructed:document.elementFromPoint(x,y)?.closest('button')===button,
     textClear:card.querySelector('.hs-asset-name').getBoundingClientRect().bottom<=play.top &&
       card.querySelector('.hs-asset-meta').getBoundingClientRect().top>=play.bottom,
     faint:Number(getComputedStyle(card.querySelector('.hs-wave')).opacity)<.3};
 }));
 assert.equal(cards.length,8);
 assert.ok(cards.every(c=>c.height>=75&&c.height<=85&&c.centered&&c.unobstructed&&c.textClear&&c.faint),JSON.stringify(cards));
 assert.match(await page.locator('[data-asset="source-7"] .hs-asset-meta').innerText(),/WAV/);
 await page.locator('[data-preview-asset="source-1"]').click();
 await page.waitForFunction(()=>document.querySelector('[data-preview-asset="source-1"]').ariaPressed==='true');
 if(process.env.HMB_SOUND_CARDS_SCREENSHOT){
   fs.mkdirSync(path.dirname(process.env.HMB_SOUND_CARDS_SCREENSHOT),{recursive:true});
   await page.locator('.hs-main').screenshot({path:process.env.HMB_SOUND_CARDS_SCREENSHOT});
 }
 await page.locator('[data-preview-asset="source-7"]').click();
 assert.equal(await page.locator('[data-preview-asset][aria-pressed="true"]').count(),1);
 assert.equal(await page.locator('[data-preview-asset="source-1"]').getAttribute('aria-pressed'),'false');
 assert.equal(await page.locator('audio').count(),1);
 const shotTracksBefore=await page.locator('[data-instance]').evaluateAll(nodes=>nodes.map(n=>n.dataset.instance));
 await page.locator('[data-search]').fill('Birds');
 assert.deepEqual(await page.locator('[data-add]').evaluateAll(nodes=>nodes.map(n=>n.dataset.add)),['source-7']);
 assert.deepEqual(await page.locator('[data-instance]').evaluateAll(nodes=>nodes.map(n=>n.dataset.instance)),shotTracksBefore);
 await page.waitForFunction(()=>document.querySelector('audio').currentTime>1.1);
 assert.equal(await page.locator('[data-preview-asset="source-7"]').getAttribute('title'),'중지');
 await page.locator('[data-preview-asset="source-7"]').click();
 assert.equal(await page.locator('audio').evaluate(a=>a.paused&&a.currentTime===0&&!a.getAttribute('src')),true);
 assert.equal(await page.locator('[data-preview-asset="source-7"]').getAttribute('title'),'전체 재생');
 // Hold the widget at HAVE_METADATA while the real audio element starts.
 // A late canplay must not reset a seek issued while the clip was buffering.
 await page.locator('audio').evaluate(a=>Object.defineProperty(a,'readyState',{configurable:true,value:1}));
 await page.locator('[data-preview-asset="source-7"]').press('Enter');
 await page.waitForFunction(()=>!document.querySelector('audio').paused);
 assert.ok(await page.locator('audio').evaluate(a=>a.currentTime<1));
 await page.waitForFunction(()=>document.querySelector('audio').duration===8);
 await page.locator('audio').evaluate(a=>{
   a.currentTime=7.8;
   delete a.readyState;
   a.dispatchEvent(new Event('canplay'));
 });
 await page.waitForFunction(()=>document.querySelector('audio').ended);
 assert.equal(await page.locator('[data-preview-asset][aria-pressed="true"]').count(),0);
 await page.locator('[data-preview-asset="source-7"]').press('Enter');
 await page.waitForFunction(()=>!document.querySelector('audio').paused);
 await page.locator('[data-preview-asset="source-7"]').press('Enter');
 assert.equal(await page.evaluate(()=>window.commands.length),previewWrites,'Preview must not bind the card');
 await page.locator('[data-asset="source-7"]').click({position:{x:18,y:60}});
 request=await page.evaluate(()=>window.commands.at(-1).__hmb_sound_command);
 assert.equal(request.action,'shot_add');assert.equal(request.source_uid,'source-7');assert.equal(request.shot_uuid,'shot-3');assert.equal(request.context.shot_uuid,'shot-3');
 const bound={...track,...assets[7],instance_id:'bound-shot3',channel_uuid:channel,shot_uuid:'shot-3',duration_seconds:8,media_signature:'signature-3rd'};
 await page.evaluate(({id,bound})=>{window.state={...window.state,revision:window.state.revision+1,ack_command_id:id,tracks:[...window.state.tracks,bound]};window.controller.update(window.props());},{id:request.id,bound});
 assert.equal(await page.locator('[data-shot-row="shot-3"] [data-instance]').count(),1);
 assert.equal(await page.locator('[data-asset="source-7"]').evaluate(n=>getComputedStyle(n).borderColor),'rgb(16, 185, 129)');
 assert.equal(await page.locator('[data-shot-row="shot-3"]').evaluate(n=>getComputedStyle(n).borderColor),'rgb(16, 185, 129)');
 assert.equal(await page.locator('[data-instance="bound-shot3"]').evaluate(n=>getComputedStyle(n).borderColor),'rgb(16, 185, 129)');
 assert.equal(await page.locator('[data-shot-row="shot-2"]').evaluate(n=>getComputedStyle(n).borderColor),'rgb(59, 130, 246)');
 await page.locator('[data-preview-track="bound-shot3"]').click();
 assert.equal(await page.locator('[data-instance="bound-shot3"]').evaluate(n=>getComputedStyle(n).borderColor),'rgb(16, 185, 129)','Playback preserves the shot border color');
 await page.locator('[data-preview-track="bound-shot3"]').click();
 assert.equal(await page.locator('[data-add="source-7"]').isDisabled(),true);
 await page.locator('[data-search]').fill('');
 assert.deepEqual(await page.locator('[data-add]').evaluateAll(nodes=>nodes.map(n=>n.dataset.add)),
   assets.map(a=>a.source_uid),'Clearing search restores the original catalog order.');
 assert.equal(await page.locator('[data-add="source-7"]').isDisabled(),true);
 assert.equal(await page.locator('[data-asset="source-0"]').evaluate(n=>n.classList.contains('selected')),false);
 assert.equal(await page.locator('[data-shot-row="shot-2"] [data-instance]').count(),7);
 assert.equal(await page.evaluate(()=>window.commands.length),writesBefore+2);
 const beforePlay=await page.evaluate(()=>({commands:window.commands.length,tracks:JSON.stringify(window.state.tracks)}));
 await page.locator('[data-preview-track="bound-0"]').click();
 await page.waitForFunction(()=>{const a=document.querySelector('audio');return !a.paused&&a.currentTime>=1;});
 assert.equal(await page.locator('[data-instance="bound-0"]').evaluate(n=>n.classList.contains('playing')),true);
 assert.equal(await page.locator('[data-scrub="bound-0"]').getAttribute('min'),'1');
 assert.equal(await page.locator('[data-scrub="bound-0"]').getAttribute('max'),'4');
 const progressCost=await page.evaluate(()=>{
   const frame=document.querySelector('[data-hmb-sound-frame]'),audio=document.querySelector('audio');
   const observer=new MutationObserver(()=>{}),query=frame.querySelectorAll;
   let scans=0;
   for(const card of frame.querySelectorAll('[data-asset],[data-instance]:not([data-instance="bound-0"])')){
     observer.observe(card,{childList:true,subtree:true,attributes:true,characterData:true});
   }
   frame.querySelectorAll=function(selector){scans++;return query.call(this,selector);};
   try{
     for(let tick=0;tick<20;tick++)audio.dispatchEvent(new Event('timeupdate'));
     return {scans,unrelatedMutations:observer.takeRecords().length};
   }finally{delete frame.querySelectorAll;observer.disconnect();}
 });
 assert.deepEqual(progressCost,{scans:0,unrelatedMutations:0},'Playback ticks update only the playing card');
 await page.evaluate(()=>{window.sameAudio=document.querySelector('audio');window.beforeTime=window.sameAudio.currentTime;window.state={...window.state,revision:window.state.revision+1,status:'status echo'};window.controller.update(window.props());});
 assert.equal(await page.locator('audio').evaluate(a=>a===window.sameAudio&&!a.paused&&a.currentTime>=window.beforeTime),true,'Metadata update never restarts or replaces playing audio.');
 await page.locator('[data-preview-track="bound-1"]').click();
 assert.equal(await page.locator('audio').count(),1);
 assert.equal(await page.locator('[data-instance="bound-0"]').evaluate(n=>n.classList.contains('playing')),false);
 await page.waitForFunction(()=>document.querySelector('[data-instance="bound-1"]').classList.contains('playing'));
 await page.locator('[data-preview-track="bound-1"]').click();
 assert.equal(await page.locator('audio').evaluate(a=>a.paused),true);
 await page.locator('[data-scrub="bound-0"]').evaluate(el=>{el.value='2.2';el.dispatchEvent(new Event('input',{bubbles:true}));});
  await page.waitForFunction(()=>{const a=document.querySelector('audio');return a.paused&&Math.abs(a.currentTime-2.2)<.2;},{},{timeout:6000}).catch(async error=>{console.log(await page.locator('audio').evaluate(a=>({paused:a.paused,time:a.currentTime,ready:a.readyState,duration:a.duration,src:a.getAttribute('src')})));throw error;});
 await page.evaluate(()=>{window.hostKeys=[];document.addEventListener('keydown',event=>window.hostKeys.push(event.key));});
 await page.locator('[data-preview-track="bound-0"]').focus();await page.keyboard.press('Space');
 await page.waitForFunction(()=>!document.querySelector('audio').paused);
 await page.locator('[data-scrub="bound-0"]').focus();await page.keyboard.press('ArrowRight');await page.keyboard.press('Delete');
 assert.deepEqual(await page.evaluate(()=>window.hostKeys),[],'Playback keys do not reach node shortcuts.');
 await page.locator('audio').evaluate(a=>{a.currentTime=3.98;});
 await page.waitForFunction(()=>document.querySelector('audio').paused);
 assert.equal(await page.locator('.hs-bound.playing').count(),0,'Segment OUT stops without playing another source.');
 await page.locator('[data-preview-asset="source-3"]').click();
 await page.waitForFunction(()=>document.querySelector('[data-preview-asset="source-3"]').getAttribute('aria-pressed')==='true');
 assert.equal(await page.locator('audio').count(),1);assert.equal(await page.locator('.hs-bound.playing').count(),0,'Catalog and bound cards share one preview owner.');
 await page.locator('[data-preview-asset="source-3"]').click();
 assert.equal(await page.evaluate(()=>window.commands.length),beforePlay.commands);
 assert.equal(await page.evaluate(()=>JSON.stringify(window.state.tracks)),beforePlay.tracks);
 // Source replacement and removal retire the same player without playback.
 await page.locator('[data-preview-track="bound-1"]').click();
 await page.evaluate(()=>{window.state={...window.state,revision:window.state.revision+1,tracks:window.state.tracks.map(t=>t.instance_id==='bound-1'?{...t,media_signature:'changed-original'}:t)};window.controller.update(window.props());});
 assert.equal(await page.locator('audio').evaluate(a=>a.paused&&!a.getAttribute('src')),true);
 // Concatenation only applies to enabled, assigned clips of the current Shot.
 const concat=page.locator('[data-action="concat"]');
 const publish=patch=>page.evaluate(patch=>{
   window.state={...window.state,...patch,revision:window.state.revision+1};
   window.controller.update(window.props());
   return window.state.revision;
 },patch);
 assert.equal(await concat.count(),1);
 assert.equal(await page.locator('[data-shot-row="shot-3"] [data-action="concat"]').isDisabled(),true);
 const activeShot={channel_uuid:channel,shot_uuid:'shot-2'};
 const muted={...tracks[1],enabled:false};
 await publish({channel_uuid:channel,shot:activeShot,tracks:[tracks[2],muted,bound]});
 assert.equal(await concat.isDisabled(),true,'One enabled sound cannot concatenate with a disabled sound or another Shot.');
 const inputs=[tracks[2],muted,bound,tracks[0]];
 await publish({tracks:inputs,shot_edit_locks:[activeShot]});
 assert.equal(await concat.isDisabled(),true);
 await publish({shot_edit_locks:[],busy:true});
 assert.equal(await concat.isDisabled(),true);
 const revision=await publish({busy:false});
 assert.equal(await concat.innerText(),'이어붙이기');
 assert.equal(await concat.isEnabled(),true);
 await page.locator('[data-preview-track="bound-2"]').click();
 await page.waitForFunction(()=>!document.querySelector('audio').paused);
 const previousWrites=await page.evaluate(()=>window.commands.length);
 await concat.click();
 assert.equal(await concat.isDisabled(),true);
 await concat.evaluate(button=>button.click());
 assert.equal(await page.evaluate(()=>window.commands.length),previousWrites+1);
 const join=await page.evaluate(()=>window.commands.at(-1).__hmb_sound_command);
 assert.deepEqual(join,{action:'concat',id:join.id,shot_uuid:'shot-2',instance_ids:['bound-2','bound-0'],
     context:{project_uid:'project-a',...activeShot,revision}});
 assert.equal(await page.locator('[data-instance]').count(),4,'Do not remove source cards before server acceptance.');
 await publish({ack_command_id:join.id,tracks:[{...tracks[2],instance_id:'combined'},muted,bound]});
 assert.equal(await page.locator('audio').evaluate(a=>a.paused&&!a.getAttribute('src')),true);
 assert.equal(await concat.isDisabled(),true);
 assert.equal(await page.locator('[data-instance="bound-1"]').count(),1);
 assert.equal(await page.locator('[data-instance="bound-shot3"]').count(),1);
 await publish({language:'en',shot:{},shot_catalog:{channel_uuid:channel,shots:[shots[1]]},tracks:inputs});
 assert.equal(await concat.innerText(),'이어붙이기','Legacy English saves keep Korean controls');
 assert.equal(await concat.isEnabled(),true);
 await concat.click();
 const solo=await page.evaluate(()=>window.commands.at(-1).__hmb_sound_command);
 assert.deepEqual([solo.shot_uuid,solo.context.channel_uuid,solo.context.shot_uuid],['shot-2',channel,'']);
 await publish({ack_command_id:solo.id,language:'ko',shot:activeShot});
 // Save a representative A layout with three bound cards in its active row.
 await page.evaluate(({shots,tracks,channel})=>{window.state={...window.state,revision:window.state.revision+1,shot_catalog:{channel_uuid:channel,shots},shot:{channel_uuid:channel,shot_uuid:'shot-2'},tracks:tracks.slice(0,3),status:'사운드 준비 완료'};window.controller.update(window.props());},{shots,tracks,channel});
 await page.locator('[data-preview-track="bound-0"]').click();
 await page.waitForFunction(()=>document.querySelector('[data-instance="bound-0"]').classList.contains('playing'));
 await page.evaluate(async()=>{Object.assign(document.getElementById('widget').style,{width:'1560px',height:'620px'});await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));});
 const defaultGeometry=await page.evaluate(()=>{
   const host=document.getElementById('widget').getBoundingClientRect(),root=document.querySelector('.hmb-sound').getBoundingClientRect(),footer=document.querySelector('.hs-status').getBoundingClientRect();
   const headers=[...document.querySelectorAll('.hs-shot-head')].map(el=>el.getBoundingClientRect());
   const stack=document.querySelector('.hs-shot-stack'),shotArea=stack.getBoundingClientRect();
   return {hostWidth:host.width,hostHeight:host.height,rootHeight:root.height,shotTop:shotArea.top,shotBottom:shotArea.bottom,shotScrollHeight:stack.scrollHeight,footerTop:footer.top,headers:headers.map(r=>[r.top,r.bottom]),allFiveShotHeadersVisible:headers.length===5&&headers.every(r=>r.top>=shotArea.top&&r.bottom<=shotArea.bottom),footerVisible:footer.bottom<=host.bottom+.5&&footer.top>=host.top,rootWithinHost:root.bottom<=host.bottom+.5};
 });
 assert.equal(defaultGeometry.hostWidth,1560);assert.equal(defaultGeometry.hostHeight,620);assert.equal(defaultGeometry.allFiveShotHeadersVisible,true,JSON.stringify(defaultGeometry));assert.equal(defaultGeometry.footerVisible,true,JSON.stringify(defaultGeometry));assert.equal(defaultGeometry.rootWithinHost,true,JSON.stringify(defaultGeometry));
 const defaultScreenshot=path.resolve(process.env.HMB_TEST_REPORT_DIR||'reports/sound-start-size-20261104','Sound-Library-Default-1560x620.png');fs.mkdirSync(path.dirname(defaultScreenshot),{recursive:true});await page.locator('#widget').screenshot({path:defaultScreenshot});
 for(const height of [675,500]){
   const custom=await page.evaluate(async height=>{const host=document.getElementById('widget');host.style.height=height+'px';await new Promise(resolve=>requestAnimationFrame(resolve));return {height:host.getBoundingClientRect().height,footer:document.querySelector('.hs-status').getBoundingClientRect().bottom,hostBottom:host.getBoundingClientRect().bottom};},height);
   assert.equal(custom.height,height);assert.ok(custom.footer<=custom.hostBottom+.5,'Custom widget height keeps a visible footer and scrolls its contents.');
 }
 await page.evaluate(()=>{Object.assign(document.getElementById('widget').style,{width:'1140px',height:'830px'});});
 const geometryBefore=await page.locator('[data-id="sound-node"]').boundingBox();
 const beforeMode=await page.evaluate(()=>{
   const host=document.getElementById('widget');
   host.dispatchEvent(new CustomEvent('hmb-color-lut-header-state',{detail:{active:true}}));
   const identity=host.querySelector('[data-hmb-native-identity]');
   const actions=host.querySelector('[data-hmb-native-actions]');
   const control=document.createElement('button');control.textContent='Native minimize';actions.append(control);
   window.soundModeRefs={header:host.querySelector('[data-sound-toggle-surface]'),identity,actions,control,audio:host.querySelector('audio'),search:host.querySelector('[data-search]')};
   return {commands:window.commands.length,events:window.nativeEvents};
 });
 assert.deepEqual(beforeMode.events,[['ready','widget']]);
 assert.equal(await page.locator('#widget').getAttribute('data-hmb-native-node-type'),'HMBSoundLibrary');
 assert.equal(await page.locator('[data-hmb-sound-widget]').getAttribute('data-hmb-native-header'),'active');
 assert.equal(await page.evaluate(()=>{
   const host=document.getElementById('widget'),watch=new MutationObserver(()=>{});
   watch.observe(host,{attributes:true,childList:true,subtree:true});
   for(let n=0;n<20;n++)host.dispatchEvent(new CustomEvent('hmb-color-lut-header-state',{detail:{active:true}}));
   const edits=watch.takeRecords().length;
   watch.disconnect();
   return edits;
 }),0,'Repeated ready notifications must not mutate the active header.');
 await page.locator('[data-search]').fill('Wing');
 assert.equal(await page.evaluate(()=>window.soundModeRefs.search === document.activeElement
   && window.soundModeRefs.search === document.querySelector('[data-search]')),true,
   'Filtering keeps the focused input and its native text composition session.');
 assert.equal(await page.locator('[data-search]').evaluate(input=>{
   input.setSelectionRange(1,3);
   input.dispatchEvent(new InputEvent('input',{bubbles:true,isComposing:true,data:'ㅇ'}));
   return input.isConnected && input.selectionStart===1 && input.selectionEnd===3;
 }),true);
 await page.locator('[data-hmb-native-actions] button').dispatchEvent('dblclick',{button:0});
 await page.locator('[data-action="refresh"]').dispatchEvent('dblclick',{button:0});
 await page.locator('.hs-shot-head').first().dispatchEvent('dblclick',{button:0});
 assert.equal(await page.locator('[data-hmb-sound-widget]').getAttribute('data-sound-view'),'expanded');
 await page.locator('[data-sound-toggle-surface]').dispatchEvent('dblclick',{button:0});
 assert.equal(await page.locator('[data-hmb-sound-widget]').getAttribute('data-sound-view'),'compact');
 assert.equal(await page.locator('.hs-main').isVisible(),false);
 assert.equal(await page.locator('.hs-shot-head').first().isVisible(),true);
 assert.equal(await page.locator('[data-preview-track="bound-0"]').isVisible(),true);
 const compactGeometry=await page.locator('[data-id="sound-node"]').boundingBox();
 assert.ok(compactGeometry.height<geometryBefore.height-100,'Compact view releases unused host height.');
 assert.equal(compactGeometry.width,geometryBefore.width);
 await page.evaluate(()=>{window.state={...window.state,revision:window.state.revision+1,status:'Compact update'};window.controller.update(window.props());});
 assert.equal(await page.locator('[data-hmb-sound-widget]').getAttribute('data-sound-view'),'compact');
 assert.equal(await page.evaluate(()=>{
   const refs=window.soundModeRefs,host=document.getElementById('widget');
   return refs.header===host.querySelector('[data-sound-toggle-surface]')&&refs.identity===host.querySelector('[data-hmb-native-identity]')&&refs.actions===refs.control.parentElement&&refs.audio===host.querySelector('audio')&&!refs.audio.paused;
 }),true,'Compact updates keep the original native header, controls and playing audio.');
 await page.locator('[data-sound-toggle-surface]').dispatchEvent('dblclick',{button:0});
 assert.equal(await page.locator('[data-search]').inputValue(),'Wing');
 assert.equal((await page.locator('[data-id="sound-node"]').boundingBox()).height,geometryBefore.height);
 assert.deepEqual(await page.evaluate(()=>window.geometryUpdates),['sound-node','sound-node']);
 assert.equal(await page.evaluate(()=>window.commands.length),beforeMode.commands,'Changing presentation never sends an engine command.');
 await page.evaluate(()=>document.getElementById('widget').dispatchEvent(new CustomEvent('hmb-color-lut-header-state',{detail:{active:false}})));
 const screenshot=process.env.HMB_SOUND_LIBRARY_SCREENSHOT||path.resolve(process.env.HMB_TEST_REPORT_DIR||'reports/local0860-sound','Sound-Library-A.png');fs.mkdirSync(path.dirname(screenshot),{recursive:true});await page.locator('#widget').screenshot({path:screenshot});
 // An older stock host can echo an earlier unordered snapshot after a native full.
 // Its missing read bridge must not lock current cards on a healthy ordered stream.
 await page.locator('[data-search]').fill('');
 await page.evaluate(({assets,channel,shot})=>{
   const snapshot={...window.state,project_uid:'project-a',channel_uuid:channel,shot:{},
     shot_catalog:{channel_uuid:channel,shots:[shot]},revision:100,assets,tracks:[],shot_edit_locks:[],status:'Ready'};
   window.soundTransport={schema:'hmb-sound-ui-transport',version:1,mode:'full',sequence:1,stream_id:'test-sound-stock',catalog_key:'test-sound'};
   window.stockReads=0;
   document.getElementById('widget').addEventListener('hmb-sound-read-snapshot',()=>window.stockReads++);
   window.state={...snapshot,__hmb_sound_transport:window.soundTransport};
   window.controller.update(window.props());
   window.controller.update({...window.props(),value:{...snapshot,revision:99,assets:[],status:'Stale echo'}});
 },{assets,channel,shot:shots[0]});
 await page.evaluate(()=>Promise.resolve());
 assert.equal(await page.evaluate(()=>window.stockReads),0,'An older unordered echo must not trigger futile recovery on stock.');
 assert.equal(await page.locator('[data-add="source-0"]').isEnabled(),true,'A sole current Shot is usable when saved selection is blank.');
 await page.locator('[data-add="source-0"]').click({position:{x:12,y:12}});
 let scoped=await page.evaluate(()=>window.commands.at(-1).__hmb_sound_command);
 assert.equal(scoped.action,'shot_add');assert.equal(scoped.shot_uuid,'shot-1');
 assert.deepEqual(scoped.context,{project_uid:'project-a',channel_uuid:channel,shot_uuid:'',revision:100},'Shot add uses the authoritative roster channel even with an empty retained selection.');
 await page.evaluate(({id,bound})=>{
   window.soundTransport.sequence++;
   window.state={...window.state,revision:101,ack_command_id:id,tracks:[bound]};
   window.controller.update(window.props());
 },{id:scoped.id,bound:{...track,...assets[0],instance_id:'bound-solo',channel_uuid:channel,shot_uuid:'shot-1'}});
 const source=page.locator('[data-add="source-1"]'),destination=page.locator('[data-shot-row="shot-1"]');
 assert.equal(await source.getAttribute('draggable'),'true');
 const beforeForeign=await page.evaluate(()=>window.commands.length);
 const foreign=await page.evaluateHandle(()=>{const data=new DataTransfer();data.setData('application/x-hmb-sound-card','foreign');return data;});
 await destination.dispatchEvent('drop',{dataTransfer:foreign});
 assert.equal(await page.evaluate(()=>window.commands.length),beforeForeign,'A forged transfer cannot bind a card.');
 await source.dragTo(destination,{sourcePosition:{x:12,y:12}});
 scoped=await page.evaluate(()=>window.commands.at(-1).__hmb_sound_command);
 assert.equal(scoped.action,'shot_add');assert.equal(scoped.source_uid,'source-1');assert.equal(scoped.shot_uuid,'shot-1');
 assert.deepEqual(scoped.context,{project_uid:'project-a',channel_uuid:channel,shot_uuid:'',revision:101});
 await page.evaluate(({id,channel})=>{
   window.soundTransport.sequence++;
   window.state={...window.state,revision:102,ack_command_id:id,shot_edit_locks:[{channel_uuid:channel,shot_uuid:'shot-1'}]};
   window.controller.update(window.props());
 },{id:scoped.id,channel});
 assert.equal(await source.isDisabled(),true,'A live render lock is still honored.');
 assert.notEqual(await source.getAttribute('draggable'),'true');
 await page.evaluate(({channel,shots})=>{
   window.soundTransport.sequence++;
   window.state={...window.state,revision:103,shot_edit_locks:[],shot_catalog:{channel_uuid:channel,shots}};
   window.controller.update(window.props());
 },{channel,shots:shots.slice(0,2)});
 assert.equal(await source.isDisabled(),true,'A missing selection cannot choose between two different Shots.');
 await foreign.dispose();
 const finalAudio=await page.locator('audio').evaluate(a=>{window.cleanupAudio=a;return a.isConnected;});assert.equal(finalAudio,true);
 await page.evaluate(()=>window.controller.cleanup());
 assert.equal(await page.evaluate(()=>window.cleanupAudio.paused&&!window.cleanupAudio.getAttribute('src')&&!window.cleanupAudio.isConnected),true);
 assert.deepEqual(await page.evaluate(()=>window.nativeEvents),[['ready','widget'],['retire','widget']]);
 console.log(JSON.stringify({result:'PASS',realBrowser:true,design:'A',sourceShotCounts:[1,3,5],audioCap:false,atomicShotAdd:true,previewMutations:0,playbackTicks:20,progressCost,segmentInOut:true,singlePlayer:true,pendingBeforeTransport:true,oldEchoBlocked:true,cancelAvailable:true,syncThrowRetry:true,nativeDisabled:true,mediaDOMPreserved:true,removedPreviewReleased:true,stockSafetyFallback:true,defaultGeometry,defaultScreenshot,screenshot}));
}finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));}
