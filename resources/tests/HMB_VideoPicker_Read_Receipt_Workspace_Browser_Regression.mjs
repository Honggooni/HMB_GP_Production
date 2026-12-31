// A crossed Shot-row echo must protect media order without hiding a READ ACK
// or retaining the old EMPTY/READING_SCENE state behind completed controls.
import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';

const source=fs.readFileSync(new URL('../../widgets/HMBVideoPickerLibraryWidget_v032.js',import.meta.url),'utf8');
const widget=await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
// Execute the production controller's raw-receipt boundary independently of
// workflow hydration: a new runtime may remount, but is never this READ's ACK.
const receiptStart=source.indexOf('container.__hmbVideoPickerControllerUpdate = (nextProps) => {',source.indexOf('  schedulePickerFit(true);'));
assert.ok(receiptStart>=0);
const bodyStart=source.indexOf('    let receipt =',receiptStart);
const ackStart=source.indexOf('hmbReconcilePickerCommandAcknowledgements(container, receipt);',bodyStart);
const ackScopeEnd=source.indexOf('    }',ackStart);
assert.ok(bodyStart>receiptStart && ackStart>bodyStart && ackScopeEnd>ackStart);
const bodyEnd=ackScopeEnd+'    }'.length;
const acceptReceipt=new Function('container','state','nextProps','hmbPickerStateFromProps','clean','hmbReconcilePickerCommandAcknowledgements',source.slice(bodyStart,bodyEnd));
for(const [name,patch,expected] of [
  ['matching',{runtime_instance_id:'live',state_writer:'python',backend_ack_action_id:'read-current'},false],
  ['old action',{runtime_instance_id:'live',state_writer:'python',backend_ack_action_id:'read-old'},true],
  ['foreign runtime',{runtime_instance_id:'other',state_writer:'python',backend_ack_action_id:'read-current'},true],
  ['missing runtime',{state_writer:'python',backend_ack_action_id:'read-current'},true],
  ['local draft',{runtime_instance_id:'live',state_writer:'widget',backend_ack_action_id:'read-current'},true],
]){
  const host={__hmbReadCommandPending:true,__hmbReadActionId:'read-current'};
  acceptReceipt(host,{runtime_instance_id:'live'},{value:JSON.stringify(patch)},p=>p.value,v=>String(v??'').trim(),widget.hmbReconcilePickerCommandAcknowledgements);
  assert.equal(host.__hmbReadCommandPending,expected,name);
}

const require=createRequire(import.meta.url);
let playwright;
try{playwright=require('playwright');}catch{try{playwright=require(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));}catch{
  if(process.env.HMB_PICKER_REQUIRE_BROWSER==='1')throw new Error('Playwright required');
  console.log('SKIP browser: READ receipt boundary checks passed');process.exit(0);
}}
const executablePath=process.env.HMB_PICKER_TEST_BROWSER||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
if(!fs.existsSync(executablePath)){if(process.env.HMB_PICKER_REQUIRE_BROWSER==='1')throw new Error('Browser required');console.log('SKIP browser: browser unavailable');process.exit(0);}
const html=`<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#111}#widget{width:1600px;min-height:1200px}</style><div id="widget"></div><script type="module">
import mount,* as helpers from '/widget.js';window.mountWidget=mount;window.helpers=helpers;window.publications=[];
window.props=value=>({value,onChange:next=>window.publications.push(structuredClone(next))});window.ready=true;
</script>`;
const server=http.createServer((req,res)=>{res.setHeader('Content-Type',req.url==='/widget.js'?'text/javascript; charset=utf-8':'text/html; charset=utf-8');res.end(req.url==='/widget.js'?source:html);});
await listenBrowserSafeLoopback(server);
let browser;
try{
  browser=await playwright.chromium.launch({executablePath,headless:true});
  const page=await browser.newPage({viewport:{width:1700,height:1300}});page.setDefaultTimeout(10000);
  const origin=`http://127.0.0.1:${server.address().port}`;
  await page.route('**/*',route=>route.request().url().startsWith(origin)?route.continue():route.abort());
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto(origin);await page.waitForFunction(()=>window.ready);
  await page.evaluate(()=>{
    const first='11111111-1111-4111-8111-000000000001',second='11111111-1111-4111-8111-000000000002';
    const state={language:'ko',runtime_instance_id:'read-receipt-runtime',state_writer:'python',state_revision:9,state_published_at_ms:Date.now(),
      status:'VIDEO_READY',scene_stage:'VIDEO_READY',scene_path:'C:/shots/first.mb',scene_request_path:'C:/shots/first.mb',scene_draft_path:'C:/shots/first.mb',
      native_read_ready:true,maya_available:true,maya_executable:'C:/Maya/bin/mayabatch.exe',maya_version:'2026',
      active_picker_shot_uuid:first,picker_scene_owner_uuid:first,picker_scene_states:{},
      shot_publisher_instance_uuid:'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',channel_uuid:'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',shot_uuid:first,shot_number:1,shot_name:'Shot 1',
      shot_selections:[{shot_uuid:first,number:1,name:'Shot 1',revision:1},{shot_uuid:second,number:2,name:'Shot 2',revision:1}],
      picker_shots:[{workspace_uuid:first,bound_shot_uuid:first,number:1,name:'Shot 1',revision:4,video_asset_uids:['a','b','c'],selected_video_uids:['b','a'],preview_video_uid:'b'},
        {workspace_uuid:second,bound_shot_uuid:second,number:2,name:'Shot 2',revision:1,video_asset_uids:[],selected_video_uids:[],preview_video_uid:''}],
      videos:['a','b','c'].map((uid,index)=>({video_uid:uid,source_uid:uid,video_path:'C:/outputs/'+uid+'.mp4',selected:index<2,selection_order:index===1?1:index===0?2:0,video_slot:index===1?1:index===0?2:0})),
      preview_video_uid:'b',selected_video_uid:'b',start_frame:101,end_frame:150,current_frame:101,source_fps:24,output_fps:24,output_width:1280,output_height:720,
      selected_camera:'|oldCamera',cameras:[{name:'oldCamera',full_path:'|oldCamera'}],outliner_nodes:[{name:'OldRoot',full_path:'|OldRoot',maya_uuid:'old-root'}],
      mask_enabled:true,operation_kind:'',operation_started_at_ms:1,operation_finished_at_ms:2,active_process_pid:0};
    const scope={channel_uuid:state.channel_uuid,shot_uuid:first};
    window.firstScope=scope;window.initialPickerState=structuredClone(state);
    const host=document.getElementById('widget');
    window.leasePacket={runtime_instance_id:state.runtime_instance_id,channel_uuid:state.channel_uuid,
      shot_edit_locks:[scope],verified_shots:[scope],picker_shot_status_revision:1};
    window.controller=mountWidget(host,{...props(state),ui_options:{picker_shot_status:leasePacket}});
    window.live=()=>structuredClone(host.__hmbPendingPickerState||host.__hmbAuthoritativePickerState);
    window.inspect=()=>{const s=live();return {status:s.status,stage:s.scene_stage,ready:s.native_read_ready,rootCount:s.outliner_nodes.length,
      pending:!!host.__hmbReadCommandPending,readDisabled:host.querySelector('#read-scene')?.disabled,generateDisabled:host.querySelector('#run-video')?.disabled,
      firstSelected:s.picker_shots[0].selected_video_uids,catalog:s.videos.map(v=>v.video_uid),scene:s.scene_path,
      frames:host.querySelector('#maya-scene-path')?.title.match(/(-?\d+) – (-?\d+)/)?.slice(1) || ['—','—'],
      rows:host.querySelectorAll('.outliner-row').length};};
  });
  const firstRow=page.locator('[data-picker-shot-layout="compact"][data-picker-shot-row="11111111-1111-4111-8111-000000000001"]');
  assert.equal(await page.locator('.hmbvp').getAttribute('data-picker-view'),'compact');
  assert.match(await firstRow.innerText(),/로동중\.\.\. 수정불가/,'Cold compact mount must hydrate an existing render');
  async function assertCheckedNumber(layout) {
    // A layout change replaces the row. Select and measure the live row in one browser callback.
    const snapshot = await page.waitForFunction(layout => {
      const view = document.querySelector(`#widget .hmbvp[data-picker-view="${layout}"]`);
      const row = view?.querySelector(`[data-picker-shot-layout="${layout}"][data-picker-shot-row="11111111-1111-4111-8111-000000000001"]`);
      const number = row?.querySelector('.picker-shot-number[data-hmb-shot-check="true"]');
      if (!number?.isConnected || !number.getClientRects().length) return false;
      const glyph = getComputedStyle(number, '::before');
      let parent = number;
      while (parent) {
        const style = getComputedStyle(parent);
        if (style.filter !== 'none' || style.opacity !== '1') break;
        parent = parent.parentElement;
      }
      return {number: number.textContent, label: number.getAttribute('aria-label'), locked: row.textContent,
        glyph: [glyph.content, glyph.color, glyph.fontSize, parent?.className || '']};
    }, layout);
    const measured = await snapshot.jsonValue();
    await snapshot.dispose();
    assert.equal(measured.number, '01');
    assert.match(measured.label, /검증 완료/);
    assert.match(measured.locked, /로동중\.\.\. 수정불가/);
    assert.deepEqual(measured.glyph, ['"✓"', 'rgb(74, 222, 128)', '20px', '']);
  }
  await assertCheckedNumber('compact');
  const headerVisibility=await page.evaluate(()=>{
    const actions=document.querySelector('[data-hmb-native-actions]');
    const group=document.createElement('section');
    for(const [status,color] of [['Resolved','green'],['Unresolved','blue'],['Running','orange'],['Error','red']]){
      const node=document.createElement('div');node.className='bg-'+color+'-600';
      const label=document.createElement('span');label.className='leading-none';label.textContent=status;
      node.append(label);group.append(node);
    }
    const button=document.createElement('button');button.textContent='Reset';group.append(button);
    actions.append(group);const display=Array.from(group.children,el=>getComputedStyle(el).display!=='none');
    group.remove();return display;
  });
  assert.deepEqual(headerVisibility,[false,false,true,true,true]);
  await page.evaluate(()=>controller.update({...props(initialPickerState),ui_options:{
    picker_shot_status:{...leasePacket,picker_shot_status_revision:2,shot_edit_locks:[],verified_shots:[]}}}));
  assert.equal(await firstRow.locator('.picker-shot-lock,[data-hmb-shot-check="true"]').count(),0);
  assert.equal(await firstRow.locator('[data-picker-shot-load]').isDisabled(),false);
  await page.evaluate(()=>controller.update({...props(initialPickerState),ui_options:{picker_shot_status:leasePacket}}));
  assert.equal(await firstRow.locator('.picker-shot-lock').count(),0,'Stale received metadata must not relock a completed shot');
  await page.evaluate(()=>controller.update({...props(initialPickerState),ui_options:{
    picker_shot_status:{...leasePacket,runtime_instance_id:'previous-desktop-runtime',picker_shot_status_revision:99}}}));
  assert.equal(await firstRow.locator('.picker-shot-lock').count(),0,'Restored metadata from another Desktop runtime must be ignored');
  await page.evaluate(()=>controller.update(props({...initialPickerState,state_writer:'widget',shot_edit_locks:[firstScope],verified_shots:[firstScope],picker_shot_status_revision:2})));
  assert.equal(await firstRow.locator('.picker-shot-lock').count(),0,'Echoed media edits cannot replace a displayed release');
  await page.evaluate(()=>controller.update(props({...initialPickerState,shot_edit_locks:[firstScope],verified_shots:[],picker_shot_status_revision:3})));
  assert.equal(await firstRow.locator('.picker-shot-lock').count(),1);
  assert.equal(await firstRow.locator('[data-hmb-shot-check="true"]').count(),0,'A render lock alone does not verify an input');
  const badgeTargets = await page.evaluate(()=>{
    const feed=revision=>controller.update({...props(initialPickerState),ui_options:{
      picker_shot_status:{...leasePacket,shot_edit_locks:[firstScope],
        verified_shots:revision===4?[firstScope]:[],picker_shot_status_revision:revision}}});
    feed(3);
    const observer=new MutationObserver(()=>{});
    observer.observe(document.querySelector("#widget"),{subtree:true,childList:true,attributes:true,characterData:true});
    feed(4);
    const records=observer.takeRecords();
    observer.disconnect();
    return {count:records.length, unrelated:records.filter(record=>
      record.target.closest?.("[data-picker-shot-row]")?.getAttribute("data-picker-shot-row")
        !==initialPickerState.picker_shots[0].workspace_uuid).length};
  });
  assert.ok(badgeTargets.count>0);
  assert.equal(badgeTargets.unrelated,0,"A badge-only update must not touch the other Shot or the media panel");
  assert.match(await firstRow.innerText(),/로동중\.\.\. 수정불가/);
  assert.equal(await firstRow.locator('[data-picker-shot-load]').isDisabled(),true);
  // Keep the exact same media value through two concurrent renders. A
  // successful first shot keeps its check but must regain editing immediately.
  const finish = await page.evaluate(()=>{
    const other={...firstScope,shot_uuid:initialPickerState.picker_shots[1].bound_shot_uuid};
    const send=(revision,locks)=>controller.update({...props(initialPickerState),ui_options:{
      picker_shot_status:{...leasePacket,shot_edit_locks:locks,picker_shot_status_revision:revision}}});
    const row=scope=>document.querySelector('[data-picker-shot-layout="compact"][data-picker-shot-row="'+scope.shot_uuid+'"]');
    const snapshot=scope=>{
      const el=row(scope);
      return [el.dataset.renderLocked, !!el.querySelector('.picker-shot-lock'),
        el.querySelector('[data-picker-shot-load]').disabled, !!el.querySelector('[data-hmb-shot-check="true"]')];
    };
    const count=publications.length;
    const observer=new MutationObserver(()=>{});
    observer.observe(row(other),{attributes:true,attributeFilter:['data-render-locked']});
    send(5,[firstScope,other]);
    const transitions=[observer.takeRecords().length];
    send(6,[other]);
    send(5,[firstScope,other]); // Late update from the running phase.
    const result=[snapshot(firstScope),snapshot(other)];
    transitions.push(observer.takeRecords().length);
    send(7,[]);
    transitions.push(observer.takeRecords().length);
    observer.disconnect();
    result.push(snapshot(other),publications.length-count,transitions);
    send(8,[firstScope]);
    return result;
  });
  assert.deepEqual(finish,[[ "false",false,false,true ],[ "true",true,true,false ],[ "false",false,false,false ],0,[1,0,1]],"Apply each other-shot lock transition once");
  await page.evaluate(()=>controller.update(props({...initialPickerState,state_revision:10})));
  assert.match(await firstRow.innerText(),/로동중\.\.\. 수정불가/);
  await assertCheckedNumber('compact');
  await page.evaluate(()=>{
    const third='11111111-1111-4111-8111-000000000003';
    const shot={workspace_uuid:third,bound_shot_uuid:third,number:3,name:'Shot 3',revision:1,video_asset_uids:[],selected_video_uids:[]};
    controller.update(props({...initialPickerState,state_revision:11,picker_shots:[...initialPickerState.picker_shots,shot],
      shot_selections:[...initialPickerState.shot_selections,{shot_uuid:third,number:3,name:shot.name,revision:1}]}));
  });
  assert.equal(await page.locator('[data-picker-shot-load="11111111-1111-4111-8111-000000000003"]').isEnabled(),true);
  assert.equal(await firstRow.locator('[data-picker-shot-load]').isDisabled(),true);
  if(await page.locator('.hmbvp').getAttribute('data-picker-view')!=='expanded')await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent('dblclick');
  await assertCheckedNumber('expanded');
  assert.equal(await page.locator('.outliner-scroll:visible').evaluate(el=>el.inert),true);
  await page.locator('[data-picker-shot-activate="11111111-1111-4111-8111-000000000002"]').first().click();
  assert.equal(await page.locator('.outliner-scroll:visible').evaluate(el=>el.inert),false);
  await page.locator('#maya-scene-path').fill('C:/shots/second.mb');await page.locator('#maya-scene-path').dispatchEvent('change');
  await page.locator('#read-scene').click();
  const clicked=await page.evaluate(()=>{
    const transport=publications.findLast(p=>p.__hmb_picker_command__);window.command=transport.__hmb_picker_command__;
    window.backend={...structuredClone(transport),state_writer:'python',state_revision:transport.state_revision+1,state_published_at_ms:Date.now()+1,frontend_seen_revision:transport.state_revision,
      backend_ack_action_id:command.action_id,pending_action:'',pending_action_id:'',status:'READING_SCENE',scene_stage:'MAYA_READING',
      scene_path:command.payload.scene_path,scene_request_path:command.payload.scene_path,scene_draft_path:command.payload.scene_path,
      operation_kind:'read_scene',operation_started_at_ms:Date.now(),operation_finished_at_ms:0,active_process_pid:123};
    delete backend.__hmb_picker_command__;
    // An older progress owner carries the previous Shot's old media order.
    backend.picker_shots[0]={...backend.picker_shots[0],revision:1,selected_video_uids:['a','b'],preview_video_uid:'a'};
    return {action:command.action,target:command.payload.picker_shot_uuid,...inspect()};
  });
  assert.equal(clicked.action,'read_scene');assert.equal(clicked.target,'11111111-1111-4111-8111-000000000002');assert.equal(clicked.pending,true);
  const staleAck=await page.evaluate(()=>{controller.update(props({...backend,backend_ack_action_id:'earlier-read'}));return inspect();});
  assert.equal(staleAck.pending,true,'An older command ACK cannot release this READ');
  const progress=await page.evaluate(()=>{controller.update(props(backend));return inspect();});
  assert.equal(progress.pending,false);assert.equal(progress.status,'READING_SCENE');assert.equal(progress.generateDisabled,true);
  assert.deepEqual(progress.firstSelected,['b','a']);
  const terminal=await page.evaluate(()=>{
    const completed={...backend,state_revision:backend.state_revision+1,state_published_at_ms:Date.now()+2,status:'OUTLINER_READY',scene_stage:'OUTLINER_READY',
      operation_kind:'',active_process_pid:0,operation_finished_at_ms:Date.now()+1,native_read_ready:true,
      outliner_nodes:[{name:'FireflyAa1',full_path:'|FireflyAa1',maya_uuid:'new-root'}],cameras:[{name:'newCamera',full_path:'|newCamera'}],selected_camera:'|newCamera',camera:'|newCamera',
      start_frame:101,end_frame:186,current_frame:101,source_fps:24,output_fps:24,has_maya_frame_range:true};
    const started=performance.now();controller.update(props(completed));return {updateMs:performance.now()-started,...inspect()};
  });
  assert.equal(terminal.status,'OUTLINER_READY');assert.equal(terminal.stage,'OUTLINER_READY');assert.equal(terminal.ready,true);assert.equal(terminal.rootCount,1);
  assert.equal(terminal.pending,false);assert.equal(terminal.readDisabled,false);assert.equal(terminal.generateDisabled,false);assert.equal(terminal.rows,1);
  assert.deepEqual(terminal.frames,['101','186']);assert.deepEqual(terminal.firstSelected,['b','a']);assert.deepEqual(terminal.catalog,['a','b','c']);
  // A next command reads the completed pending state, not the old empty draft.
  await page.locator('#read-scene').click();
  const reload=await page.evaluate(()=>{const publication=publications.findLast(p=>p.__hmb_picker_command__);return {ready:publication.native_read_ready,roots:publication.outliner_nodes.length,scene:publication.__hmb_picker_command__.payload.scene_path};});
  assert.deepEqual(reload,{ready:true,roots:1,scene:'C:/shots/second.mb'});

  const sceneFirst='11111111-1111-4111-8111-000000000001';
  const sceneSecond='11111111-1111-4111-8111-000000000002';
  const sceneSnapshot=()=>page.evaluate(()=>({
    input:document.querySelector('#maya-scene-path')?.value,
    scene:(document.getElementById('widget').__hmbPickerPaintFirstState||live()).scene_path,
    rows:inspect().rows,
    frames:inspect().frames,
  }));
  await page.evaluate(()=>{
    const saved={...initialPickerState,runtime_instance_id:'scene-receipt-runtime'};
    window.sceneFixture=saved;
    window.emptySceneProjection={...saved,scene_path:'',scene_request_path:'',scene_draft_path:'',
      selected_camera:'',cameras:[],outliner_nodes:[],native_read_ready:false,status:'READY',scene_stage:'EMPTY'};
    controller.update(props(saved));
  });
  if(await page.locator('.hmbvp').getAttribute('data-picker-view')!=='expanded')await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent('dblclick');
  await page.waitForSelector('#maya-scene-path');
  const firstScene={input:'C:/shots/first.mb',scene:'C:/shots/first.mb',rows:1,frames:['101','150']};
  const blankScene={input:'',scene:'',rows:0,frames:['—','—']};
  assert.deepEqual(await sceneSnapshot(),firstScene);

  for (const serialized of [false,true]) {
    await page.evaluate(serialized=>{
      const state={...emptySceneProjection,state_revision:sceneFixture.state_revision-1};
      controller.update(props(serialized?JSON.stringify(state):state));
    },serialized);
    assert.deepEqual(await sceneSnapshot(),firstScene,'An older backend packet must not erase a loaded scene');
  }
  await page.evaluate(()=>{
    window.neighborSceneRecord={
      [sceneFixture.picker_shots[1].workspace_uuid]:{
        scene_path:'C:/shots/neighbor.mb',scene_request_path:'C:/shots/neighbor.mb',scene_draft_path:'C:/shots/neighbor.mb',
        scene_stage:'OUTLINER_READY',native_read_ready:true,
        outliner_nodes:[{name:'NeighborRoot',full_path:'|NeighborRoot',maya_uuid:'neighbor-root'}],
      },
    };
    controller.update(props({...emptySceneProjection,state_revision:sceneFixture.state_revision-1,picker_scene_states:neighborSceneRecord}));
  });
  assert.deepEqual(await sceneSnapshot(),firstScene,'A different Shot’s saved scene does not make a stale blank projection current');
  await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent('dblclick');
  await page.locator('.hmbvp[data-picker-view="compact"]').waitFor();
  await page.evaluate(()=>{
    controller.update(props({...sceneFixture,shot_edit_locks:[],verified_shots:[]}));
    window.oldSceneWithLegacyLock={...emptySceneProjection,state_revision:sceneFixture.state_revision-1,
      shot_edit_locks:[firstScope],verified_shots:[firstScope]};
    controller.update(props(oldSceneWithLegacyLock));
  });
  const compactSceneShot=page.locator(`[data-picker-shot-layout="compact"][data-picker-shot-row="${sceneFirst}"]`);
  assert.equal(await compactSceneShot.locator('.picker-shot-lock').count(),0,'An old unversioned inline lock must not relock the Shot');
  await page.evaluate(()=>{
    controller.update({...props(oldSceneWithLegacyLock),ui_options:{picker_shot_status:{
      ...firstScope,runtime_instance_id:sceneFixture.runtime_instance_id,picker_shot_status_revision:10,
      shot_edit_locks:[firstScope],verified_shots:[firstScope]}}});
  });
  assert.equal(await compactSceneShot.locator('.picker-shot-lock').count(),1,'An independent newer lease must still reach the compact picker');
  await page.evaluate(()=>{
    controller.update(props({...sceneFixture,picker_shot_status_revision:11,shot_edit_locks:[],verified_shots:[]}));
  });
  await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent('dblclick');
  await page.waitForSelector('#maya-scene-path');
  assert.deepEqual(await sceneSnapshot(),firstScene,'Compact updates must preserve the scene across re-expansion');

  await page.evaluate(()=>{
    const owner=sceneFixture.picker_scene_owner_uuid;
    const saved={...sceneFixture,slot_assignments:[{video_slot:1,bindings:[
      {full_dag_path:'|OldRoot',maya_uuid:'old-root',color:'Green'},
    ]}]};
    delete saved.picker_scene_states;
    window.savedPickerScene={...emptySceneProjection,state_revision:sceneFixture.state_revision+1,picker_scene_states:{[owner]:saved}};
    controller.update(props(savedPickerScene));
  });
  assert.deepEqual(await sceneSnapshot(),firstScene,'A persisted owner record must restore its empty flat projection without Browse');
  assert.equal(await page.evaluate(()=>live().slot_assignments[0].bindings[0]?.maya_uuid),'old-root','A saved scene also restores its binding');
  await page.locator(`[data-picker-shot-activate="${sceneSecond}"]`).first().click();
  assert.deepEqual(await sceneSnapshot(),blankScene,'A different unconfigured Shot must stay blank');
  await page.locator(`[data-picker-shot-activate="${sceneFirst}"]`).first().click();
  assert.deepEqual(await sceneSnapshot(),firstScene);

  await page.locator('#maya-scene-path').fill('C:/shots/changed.mb');
  await page.locator('#maya-scene-path').dispatchEvent('change');
  assert.equal((await sceneSnapshot()).input,'C:/shots/changed.mb','A typed scene draft remains editable');
  await page.locator('#maya-scene-path').blur();
  await page.evaluate(()=>{
    controller.update(props({...emptySceneProjection,state_revision:100,picker_scene_states:neighborSceneRecord}));
  });
  assert.deepEqual(await sceneSnapshot(),blankScene,'A new authoritative reset of the record must clear the scene');
  await page.locator(`[data-picker-shot-activate="${sceneSecond}"]`).first().click();
  assert.equal((await sceneSnapshot()).input,'C:/shots/neighbor.mb','The reset must preserve the other Shot’s own scene');
  assert.equal((await sceneSnapshot()).rows,1);
  await page.locator(`[data-picker-shot-activate="${sceneFirst}"]`).first().click();
  assert.deepEqual(await sceneSnapshot(),blankScene,'The cleared Shot must not borrow the other Shot’s scene');

  await page.waitForFunction(()=>!document.getElementById('widget').__hmbPickerPaintFirstState);
  await page.evaluate(()=>{
    controller.update(props({...sceneFixture,state_revision:live().state_revision+1,frontend_seen_revision:live().state_revision}));
  });
  assert.deepEqual(await sceneSnapshot(),firstScene);
  await page.evaluate(()=>{
    controller.update(props({...emptySceneProjection,runtime_instance_id:'different-runtime',state_revision:1,picker_scene_states:{}}));
  });
  if(await page.locator('.hmbvp').getAttribute('data-picker-view')!=='expanded')await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent('dblclick');
  await page.waitForSelector('#maya-scene-path');
  assert.deepEqual(await sceneSnapshot(),blankScene,'A new workflow runtime must not hydrate a previous workflow scene');
  // Real hit testing catches a parent inert even when the button reports enabled.
  for (const mode of ['queued','running','playblast','other','foreign','ready']) {
    await page.evaluate(mode=>{
      const state=structuredClone(initialPickerState);
      const [own,other]=state.picker_shots.map(row=>row.workspace_uuid);
      const run=mode==='playblast'||mode==='other', owner=mode==='queued'||mode==='other'?other:own;
      state.runtime_instance_id='cancel-fixture-'+mode;
      Object.assign(state,{picker_read_busy:mode==='queued'||mode==='running',shot_edit_locks:[firstScope],
        picker_shot_status_revision:101,operation_id:'op-'+mode,operation_picker_shot_uuid:owner,
        operation_kind:run?'run_video':'read_scene',operation_started_at_ms:Date.now(),operation_finished_at_ms:0,
        active_process_pid:123,status:run?'RUNNING':'READING_SCENE',scene_stage:run?'VIDEO_READY':'MAYA_READING',
        read_requests_by_shot:run?{}:{[own]:{status:mode==='queued'?'queued':'running',action_id:'alias',
          operation_action_id:'read-'+mode,runtime_instance_id:mode==='foreign'?'another-runtime':state.runtime_instance_id}}});
      if(mode==='ready')Object.assign(state,{status:'VIDEO_READY',scene_stage:'VIDEO_READY',operation_id:'',
        operation_kind:'',active_process_pid:0,read_requests_by_shot:{}});
      controller.update(props(state));
      publications.length=0;
    },mode);
    if(await page.locator('.hmbvp').getAttribute('data-picker-view')!=='expanded')await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent('dblclick');
    await page.waitForSelector('#run-video');
    assert.ok(await page.locator('#maya-scene-path').evaluate(el=>!!el.closest('[inert]')),mode+' scene edit lock');
    if(mode==='other'||mode==='foreign'||mode==='ready'){
      assert.ok(await page.locator('#stop-read').isHidden());
      assert.equal(await page.locator('#run-video').getAttribute('data-picker-action'),'generate');
      assert.ok(await page.locator('#run-video').evaluate(el=>!!el.closest('[inert]')));
      continue;
    }
    const play=mode==='playblast', button=page.locator(play?'#run-video':'#stop-read');
    assert.ok(await button.isVisible(),mode);
    assert.ok(await button.isEnabled(),mode);
    if(!play){
      assert.ok(await page.locator('#read-scene').isHidden());
      assert.equal(await button.innerText(),mode==='queued'?'읽기 대기 취소':'읽기 중지');
    }
    await button.click({timeout:1800});
    assert.ok(await button.isDisabled(),mode+' repeated stop');
    await button.dispatchEvent('click');
    const commands=await page.evaluate(()=>publications.map(p=>p.__hmb_picker_command__).filter(Boolean));
    assert.equal(commands.length,1,mode);
    const [cancel]=commands;
    assert.equal(cancel.action,play?'cancel_generate':mode==='queued'?'cancel_pending':'stop_read');
    assert.equal(cancel.payload.picker_shot_uuid,sceneFirst);
    if(play)assert.equal(cancel.payload.operation_id,'op-playblast');
    else {
      assert.equal(cancel.payload.target_action_id,'read-'+mode);
      assert.equal(cancel.payload.active_process_pid,mode==='queued'?0:123);
    }
  }
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({passed:true,scopedCancellation:true,rawReceiptCases:5,coldCompactLock:true,staleRelockRejected:true,
    nativeHeaderStatuses:true,newCatalogShotEditable:true,actualReadClick:true,staleAckRejected:true,mediaOrderPreserved:true,completedReload:true,
    staleSceneReceiptRejected:true,compactSceneRetained:true,independentLeasePreserved:true,scopedSceneRestored:true,
    scopedBindingRestored:true,explicitSceneReset:true,workflowIsolation:true,updateMs:terminal.updateMs}));
}finally{await browser?.close();await new Promise(resolve=>server.close(resolve));}
