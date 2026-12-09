import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {nativeTestPlaywright,readNativeEditorSource} from './_hmb_native_editor_fixture.mjs';
import {createHash} from 'node:crypto';
const playwright=nativeTestPlaywright();
const root=fileURLToPath(new URL('../..',import.meta.url));
const manifest=JSON.parse(fs.readFileSync(path.join(root,'griptape-nodes-library.json'),'utf8'));
const hiddenTransports=new Set(['HMBImageAssetThumbnailPatchBridgeWidget','HMBVideoPickerCommandBridgeWidget']);
const canvasDropHelpers=new Set(['HMBImageLoaderWidget']);
const names=manifest.widgets.filter(widget=>!hiddenTransports.has(widget.name)&&!canvasDropHelpers.has(widget.name))
 .map(widget=>path.basename(widget.path));
const sources=names.map(name=>fs.readFileSync(path.join(root,'widgets',name),'utf8'));
// ImageAsset also owns a blank-canvas wheel reset. Compare the shared deletion
// guard here and exercise the wheel behavior in the separate wheel regression.
const block=text=>text.slice(text.indexOf('// HMB_NATIVE_STOCK_SAFETY_V1_BEGIN'),
 text.indexOf('function hmbAcquireCanvasWheel(')).replace(/\r\n?/g,'\n');
assert.ok(names.length>0);
for(const [index,text] of sources.entries()){
 assert.ok(text.includes('// HMB_NATIVE_STOCK_SAFETY_V1_BEGIN')
  &&text.includes('function hmbAcquireCanvasWheel(')
  &&/return hmbNativeStockSafetyContract\(container,\s*props,\s*(?:gallery \? mountImageGenerationGallery : )?(?:hmbNativeStockSafetyImplementation|hmbSoundNativeContract)\)/.test(text),names[index]);
 assert.equal(block(text),block(sources[0]),names[index]);
}
const source=sources[0]+'\nexport {hmbAcquireNativeStockSafety,hmbNativeStockSafetyContract};';
const browser=await playwright.chromium.launch({executablePath:process.env.HMB_WIDGET_TEST_BROWSER||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
const cases=[],errors=[],report={schema:'hmb-native-stock-deletion-safety/v1',passed:false,cases,paid_calls:0,live_app_calls:0,external_requests:0,source_sha256:names.map((name,i)=>({file:name,sha256:createHash('sha256').update(sources[i]).digest('hex')}))};
const newEditorPath=process.env.HMB_STOCK_EDITOR_0130_SOURCE;
const newEditor=Boolean(newEditorPath);
const bytes=newEditor?fs.readFileSync(newEditorPath):Buffer.from(readNativeEditorSource(root),'utf8');
report.editor_source_sha256=createHash('sha256').update(bytes).digest('hex');
const patch2=report.editor_source_sha256==='8433f4e108e2416707c6877354234607aaa2cb8b4e15fe080856fdd656771d17';
const patch3=report.editor_source_sha256==='b0c4f9d4c8d78243b5f1d505187d1c5e49119854912a2e516be03170590fc4fc';
const editor132=report.editor_source_sha256==='547cd4cc14430531d96b865d2d45f1263f32b260f0108300acd0f6ed4cd4a1b4';
const editor133=report.editor_source_sha256==='c06b426316c86a235f8e5408f7383422b1c87bc0c6fefb987c530a01917c93a9';
const scopedEditor=editor132||editor133;
if(newEditor&&!patch2&&!patch3&&!scopedEditor)assert.equal(report.editor_source_sha256,'841b879c94cd6bb18601f5b360daf094508bdfbfa0ec88b830a1caaf0df5871e');
const stock=bytes.toString('utf8');
const startAnchor=scopedEditor?'(C=e=>{let t=s.current;if(t)for(let n of e.getByType(`select`))':newEditor?'(S=e=>{let t=c.current,a=t?e.map':'bn=(0,S.useCallback)(e=>{let t=E.current,r=t?e.map';
const endAnchor=scopedEditor?',t[2]=h,t[3]=m,t[4]=_,t[5]=g':newEditor?',t[0]=g,t[1]=h,t[2]=v,t[3]=_':',xn=(0,S.useCallback)';
const start=stock.indexOf(startAnchor),end=stock.indexOf(endAnchor,start);
assert.ok(start>0&&end>start&&stock.indexOf(startAnchor,start+1)<0);
const callback=stock.slice(start+3,end);
const fa=stock.indexOf(editor133?'E=r(`DeleteNodeResultFailure`,':editor132?'D=i(`DeleteNodeResultFailure`,':patch3?'I=r(`DeleteNodeResultFailure`,':newEditor?'L=r(`DeleteNodeResultFailure`,':'o=m(`DeleteNodeResultFailure`,');
const fb=stock.indexOf(editor133?',D=r(`SetNodeMetadataResultSuccess`':editor132?',O=i(`SetNodeMetadataResultSuccess`':patch3?',L=r(`SetNodeMetadataResultSuccess`':newEditor?',R=r(`SetNodeMetadataResultSuccess`':',s=m(`DeleteConnectionResultSuccess`',fa);
assert.ok(fa>0&&fb>fa);const failure=stock.slice(fa+2,fb);
try{
 const page=await browser.newPage();page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>{report.external_requests++;return r.abort();});
 await page.setContent(`<main class="react-flow"><div class="react-flow__node selected" data-id="HMB_A"><button data-trash><svg class="lucide lucide-trash"></svg></button><div data-widget><button data-inner-trash><svg class="lucide lucide-trash"></svg></button><input data-input value="keep text"></div></div><div class="react-flow__node" data-id="Standard"><button data-standard-trash><svg class="lucide lucide-trash"></svg></button></div><div class="react-flow__node react-flow__node-GroupNode" data-id="Group"></div><div class="react-flow__panel"><button data-batch><svg class="lucide lucide-trash"></svg></button></div></main><div data-menu><button>Delete Node <span>Del</span></button></div><aside><button data-setting-delete><svg class="lucide lucide-trash"></svg>Delete secret</button></aside>`);
 await page.evaluate(async source=>{
  window.safety=await import('data:text/javascript;base64,'+btoa(unescape(encodeURIComponent(source))));
  window.counts={native:0,inner:0,setting:0,keys:0};window.node=document.querySelector('[data-id=HMB_A]');window.container=node.querySelector('[data-widget]');container.setAttribute('data-hmb-native-node-type','HMBImageAssetLibrary');
  window.guardListeners={add:[],remove:[]};
  for(const [method,key]of [['addEventListener','add'],['removeEventListener','remove']]){const original=window[method];window[method]=function(type,listener,options){if(options===true&&['keydown','click','contextmenu'].includes(type))guardListeners[key].push(type);return Reflect.apply(original,this,[type,listener,options]);};}
  window.lease=safety.hmbAcquireNativeStockSafety(container);lease.refresh();
  for(const sel of ['[data-trash]','[data-standard-trash]','[data-batch]','[data-menu] button'])document.querySelector(sel).addEventListener('click',()=>{counts.native++;});
  document.querySelector('[data-inner-trash]').addEventListener('click',()=>counts.inner++);document.querySelector('[data-setting-delete]').addEventListener('click',()=>counts.setting++);window.addEventListener('keydown',()=>counts.keys++);
 },source);
 const check=async(name,fn)=>{await fn();cases.push(name);};
 const header=fs.readFileSync(path.join(root,'resources/editor/hmb-color-lut-native-header.js'),'utf8');
 const modal=header.slice(header.indexOf('// HMB_DELETE_CONFIRM_BEGIN'),header.indexOf('// HMB_DELETE_CONFIRM_END'));
 await check('editor_0130_link_identity_and_checked_deletion',async()=>{
  const adapter=fs.readFileSync(path.join(root,'resources/editor/hmb-rodong-editor-0130.js'),'utf8');
  const implementation=adapter.slice(adapter.indexOf('function hmb130ConnectionError('),adapter.indexOf('function Hmb130ConnectionManager('));
  const result=await page.evaluate(async implementation=>{
   const calls=[],notices=[],applied=[];
   let reply,fail=false;
   const yn={request:async(name,args)=>{calls.push([name,args]);if(name==='HMBCheckNodeDeletionRequest')return reply;if(fail)throw Error('New connection');}};
   const z={warning:(...args)=>notices.push(['warning',...args]),error:(...args)=>notices.push(['error',...args])};
   const $D=node=>node.type==='GroupNode';
   const api=Function('yn','z','$D',`let hmbNativeStudioFlowEpoch=1; ${implementation} return {hmb130Library,hmb130GuardRemovals};`)(yn,z,$D);
   const node={id:'renamed',data:{node_type:'HMBImageAssetLibrary'}};
   const remove={type:'remove',id:node.id},apply=changes=>applied.push(...changes);
   reply={protection_ready:true,protection_version:2,can_delete:false,blocked:{renamed:['other']}};
   api.hmb130GuardRemovals([remove],[node],apply);await new Promise(resolve=>setTimeout(resolve,0));
   const blockedCalls=calls.splice(0);
   reply={protection_ready:true,protection_version:2,can_delete:true,hmb_node_names:[],check_token:'fixture'};
   fail=true;api.hmb130GuardRemovals([remove],[node],apply);await new Promise(resolve=>setTimeout(resolve,0));
   return {link:api.hmb130Library(node.data),blockedCalls,calls,applied,notices};
  },implementation);
  assert.equal(result.link,'HMB_GP_Production');
  assert.deepEqual(result.blockedCalls,[['HMBCheckNodeDeletionRequest',{node_names:['renamed'],confirm_libraries:true}]]);
  assert.deepEqual(result.calls,[['HMBCheckNodeDeletionRequest',{node_names:['renamed'],confirm_libraries:true}],['HMBDeleteCheckedNodeRequest',{node_name:'renamed',check_token:'fixture',confirmed:false}]]);
  assert.deepEqual(result.applied,[]);
  assert.deepEqual(result.notices.map(([level,,opts])=>[level,opts.style.color]),
   [['warning','#facc15'],['error','#f87171']]);
 });
 await check('library_delete_confirmation_cancels_before_dispatch_and_submits_checked_native_only_on_accept',async()=>{
  const adapter=fs.readFileSync(path.join(root,'resources/editor/hmb-rodong-editor-0130.js'),'utf8');
  const body=adapter.slice(adapter.indexOf('function hmb130ConnectionError('),adapter.indexOf('function Hmb130ConnectionManager('));
  const result=await page.evaluate(async({modal,body})=>{
   const calls=[],warnings=[];
   const reply={protection_ready:true,protection_version:2,can_delete:true,hmb_node_names:['Prompt A'],check_token:'one',
    confirmation:{nodes:[{name:'Prompt A',kind:'prompt',shots:['Shot 3'],connections:[{source:'Prompt A',target:'Agent B',kind:'remote',shots:['Shot 3']}]}]}};
   const yn={request:async(type,args)=>{calls.push([type,args]);return type==='HMBCheckNodeDeletionRequest'?reply:{};}};
   const guard=Function('yn','z','$D',`let hmbNativeStudioFlowEpoch=1; ${modal}\n${body};return hmb130GuardRemovals;`)(yn,{warning:(...a)=>warnings.push(a)},()=>false);
   const node={id:'Prompt A',data:{node_type:'HMBPromptLibrary'}},changes=[{type:'remove',id:node.id}];
   const apply=()=>{throw Error('native graph changed before acknowledgement');};
   const wait=()=>new Promise(resolve=>setTimeout(resolve,0));
   guard(changes,[node],apply);await wait();
   const text=document.querySelector('[data-hmb-delete-confirm]').textContent;
   document.querySelector('[data-delete-cancel]').click();await wait();
   const cancelled=calls.splice(0);
   guard(changes,[node],apply);await wait();document.querySelector('[data-delete-accept]').click();await wait();
   return {text,cancelled,calls,warnings,dialogs:document.querySelectorAll('[data-hmb-delete-confirm]').length};
  },{modal,body});
  assert.match(result.text,/Prompt A → Agent B/);assert.match(result.text,/Shot 3/);
  assert.deepEqual(result.cancelled.map(x=>x[0]),['HMBCheckNodeDeletionRequest']);
  assert.deepEqual(result.calls.map(x=>x[0]),['HMBCheckNodeDeletionRequest','HMBDeleteCheckedNodeRequest']);
  assert.deepEqual(result.calls[1][1],{node_name:'Prompt A',check_token:'one',confirmed:true});
  assert.equal(result.dialogs,0);assert.deepEqual(result.warnings,[]);
 });
 await check('library_delete_confirmation_stays_viewport_centered_with_global_dialog_reset',async()=>{
  const centerPage=await browser.newPage();
  centerPage.on('pageerror',e=>errors.push(e.message));
  await centerPage.route('**/*',r=>{report.external_requests++;return r.abort();});
  const centerCases=[];
  try{
   await centerPage.setContent('<style>dialog{position:absolute;inset:0 auto auto 0;margin:0}body{min-height:220vh}</style><main>Isolated dialog layout fixture</main>');
   for(const [width,height,connectionCount,dismiss] of [[1920,1080,0,'click'],[900,480,30,'click'],[390,720,4,'escape']]){
    await centerPage.setViewportSize({width,height});
    await centerPage.evaluate(({modal,connectionCount})=>{
     scrollTo(0,240);
     const ask=Function(`${modal}\nreturn hmbNativeConfirmLibraryDeletion;`)();
     const connections=Array.from({length:connectionCount},(_,index)=>({
      source:'Prompt A',target:'Agent '+(index+1),kind:'remote',shots:['Shot 1'],
     }));
     window.confirmation=ask({nodes:[{name:connectionCount?'Prompt A':'Color LUT',kind:connectionCount?'prompt':'color_lut',
      shots:['Shot 1'],connections}]});
    },{modal,connectionCount});
    const dialog=centerPage.locator('[data-hmb-delete-confirm]');
    assert.equal(await dialog.count(),1);
    const measurement=await dialog.evaluate(element=>{
     const rect=element.getBoundingClientRect();
     return {offset:[rect.left+rect.width/2-innerWidth/2,rect.top+rect.height/2-innerHeight/2],
      size:[rect.width,rect.height],fullyInViewport:rect.left>=0&&rect.top>=0&&rect.right<=innerWidth&&rect.bottom<=innerHeight,
      documentScroll:scrollY,scrollable:element.scrollHeight>element.clientHeight,modal:element.matches(':modal')};
    });
    assert.ok(measurement.offset.every(value=>Math.abs(value)<=0.5),JSON.stringify(measurement));
    assert.ok(measurement.fullyInViewport&&measurement.documentScroll>0&&measurement.modal,JSON.stringify(measurement));
    if(connectionCount===30)assert.equal(measurement.scrollable,true,'Long confirmations scroll inside the centered dialog.');
    if(dismiss==='escape')await centerPage.keyboard.press('Escape');
    else await dialog.locator('[data-delete-cancel]').click();
    assert.equal(await centerPage.evaluate(()=>window.confirmation),false);
    assert.equal(await dialog.count(),0);
    centerCases.push({viewport:[width,height],connection_count:connectionCount,dismiss,...measurement});
   }
   report.delete_confirmation_centering={helper_sha256:createHash('sha256').update(modal).digest('hex'),cases:centerCases};
  }finally{await centerPage.close();}
 });
 await check('no_permanent_status_or_layout_mutation',async()=>{assert.equal(await page.locator('[data-hmb-native-safety-status],[data-hmb-native-safety-notice]').count(),0);assert.equal(await page.locator('[data-id=HMB_A]').count(),1);});
 for(const [name,sel]of [['native_trash','[data-trash]'],['trash_svg_target','[data-trash] svg'],['batch_trash','[data-batch]']])await check(name+'_captured_before_native_callback',async()=>{await page.locator(sel).click();assert.equal(await page.evaluate(()=>counts.native),0);assert.equal(await page.locator('[data-hmb-native-safety-notice]').count(),1);const notice=await page.locator('[data-hmb-native-safety-notice]').textContent();for(const phrase of ['삭제를 중단','연결 상태','작업을 저장','다시 시작'])assert.ok(notice.includes(phrase),phrase);assert.doesNotMatch(notice,/ZIP|Install_HMB|\.ps1|적용 완료|업데이트 완료|설치 완료|연결된 노드는 계속 보호/i);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('Delete_Backspace_and_repeats_are_blocked',async()=>{const result=await page.evaluate(()=>{for(const key of ['Delete','Backspace','Delete']){const e=new KeyboardEvent('keydown',{key,bubbles:true,cancelable:true});window.dispatchEvent(e);if(!e.defaultPrevented)throw Error('Missing key capture');}return counts.keys;});assert.equal(result,0);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('input_text_deletion_kept',async()=>{await page.locator('[data-input]').focus();await page.keyboard.press('End');await page.keyboard.press('Backspace');assert.equal(await page.locator('[data-input]').inputValue(),'keep tex');assert.equal(await page.locator('[data-hmb-native-safety-notice]').count(),0);});
 await check('internal_asset_or_shot_delete_and_settings_untouched',async()=>{await page.locator('[data-inner-trash]').click();await page.locator('[data-setting-delete]').click();assert.deepEqual(await page.evaluate(()=>[counts.inner,counts.setting,counts.native]),[1,1,0]);});
 await check('unselected_HMB_context_menu_and_keyboard_button_activation_protected',async()=>{await page.evaluate(()=>node.classList.remove('selected'));await page.locator('[data-trash]').click({button:'right'});await page.locator('[data-menu] button').focus();await page.keyboard.press('Enter');assert.equal(await page.evaluate(()=>counts.native),0);assert.equal(await page.locator('[data-hmb-native-safety-notice]').count(),1);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('external_node_only_selection_normal_delete',async()=>{await page.evaluate(()=>{document.querySelector('[data-id=Standard]').classList.add('selected');});await page.locator('[data-standard-trash]').click();assert.equal(await page.evaluate(()=>counts.native),1);});
 await check('mixed_selection_is_all_or_none',async()=>{await page.evaluate(()=>node.classList.add('selected'));await page.locator('[data-batch]').click();assert.equal(await page.evaluate(()=>counts.native),1);assert.equal(await page.locator('[data-id]').count(),3);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('HMB_canvas_group_ownership_unknown_waits_for_native_restart',async()=>{await page.evaluate(()=>{for(const n of document.querySelectorAll('.selected'))n.classList.remove('selected');document.querySelector('[data-id=Group]').classList.add('selected');});await page.locator('[data-batch]').click();assert.equal(await page.evaluate(()=>counts.native),1);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('old_native_marker_without_version_cannot_bypass_safety',async()=>{await page.evaluate(()=>document.documentElement.setAttribute('data-hmb-native-deletion-guard','engine-preflight'));await page.locator('[data-trash]').click();assert.equal(await page.evaluate(()=>counts.native),1);assert.equal(await page.locator('[data-hmb-native-safety-status]').count(),0);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('old_native_protection_version_cannot_bypass_safety',async()=>{await page.evaluate(()=>document.documentElement.setAttribute('data-hmb-native-deletion-protection-version','1'));await page.locator('[data-trash]').click();assert.equal(await page.evaluate(()=>counts.native),1);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('native_marker_hands_off_without_replayed_delete',async()=>{await page.evaluate(()=>{document.documentElement.setAttribute('data-hmb-native-deletion-protection-version','2');});await page.waitForFunction(()=>!document.querySelector('[data-hmb-native-safety-status]'));await page.locator('[data-trash]').click();assert.equal(await page.evaluate(()=>counts.native),2);assert.equal(await page.locator('[data-hmb-native-safety-notice]').count(),0);});
 await check('marker_removed_hot_Git_reload_restores_failclosed',async()=>{await page.evaluate(()=>{document.documentElement.removeAttribute('data-hmb-native-deletion-guard');node.classList.add('selected');});assert.equal(await page.locator('[data-hmb-native-safety-status]').count(),0);await page.locator('[data-trash]').click();assert.equal(await page.evaluate(()=>counts.native),2);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('leases_share_one_global_status_capture_and_cleanup_preserves_other_owner',async()=>{assert.deepEqual(await page.evaluate(()=>{window.second=safety.hmbAcquireNativeStockSafety(container);second.refresh();lease.cleanup();return[document.querySelectorAll('[data-hmb-native-safety-status]').length,document.__HMB_NATIVE_STOCK_SAFETY_V1__.owners.size,guardListeners.add.length,guardListeners.remove.length]}),[0,1,3,0]);await page.locator('[data-trash]').click();assert.equal(await page.evaluate(()=>counts.native),2);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('all_widgets_unmounted_by_stock_fold_keeps_outer_node_protected',async()=>{await page.evaluate(()=>{second.cleanup();container.remove();});await page.locator('[data-trash]').click();assert.equal(await page.evaluate(()=>counts.native),2);assert.equal(await page.locator('[data-hmb-native-safety-status]').count(),0);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('offscreen_or_hidden_outer_identity_without_widgets_still_protects_Delete',async()=>{assert.equal(await page.evaluate(()=>{node.style.display='none';const event=new KeyboardEvent('keydown',{key:'Delete',bubbles:true,cancelable:true});window.dispatchEvent(event);node.style.display='';return event.defaultPrevented;}),true);assert.equal(await page.evaluate(()=>counts.native),2);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('native_rename_while_widget_unmounted_preserves_same_outer_identity_protection',async()=>{await page.evaluate(()=>node.setAttribute('data-id','Renamed_HMB'));await page.locator('[data-trash]').click();assert.equal(await page.evaluate(()=>counts.native),2);await page.getByRole('button',{name:'확인',exact:true}).click();});
 await check('actual_outer_node_removed_releases_last_capture_observer_and_status',async()=>{await page.evaluate(()=>node.remove());await page.waitForFunction(()=>document.__HMB_NATIVE_STOCK_SAFETY_V1__===undefined);assert.equal(await page.locator('[data-hmb-native-safety-status]').count(),0);assert.deepEqual(await page.evaluate(()=>guardListeners.remove.slice().sort()),['click','contextmenu','keydown']);await page.locator('[data-standard-trash]').click();assert.equal(await page.evaluate(()=>counts.native),3);});
 await check('exact_pristine_stock_callback_reproduces_optimistic_remove_before_failure',async()=>{
  const actual=await page.evaluate(({callback,failure,newEditor,patch2,patch3,scopedEditor,editor133})=>{
   window.makeStock=()=>{
    const nodes=[{id:'ExactHMB',type:'CustomNode',data:{metadata:{library:'HMB_GP_Production'}}}],calls=[],clears=[];
    const env={console:{error(){}},S:{useCallback:fn=>fn},E:{current:null},w:{current:nodes},b:nodes,N:{showHelperLines:false},Ct:{current:{}},
     Xd:{send:(name,args)=>calls.push([name,args])},Dt:id=>clears.push(id),Et:()=>clears.push('pending-edits'),
     C:changes=>{for(const row of changes)if(row.type==='remove'){const i=nodes.findIndex(n=>n.id===row.id);if(i>=0)nodes.splice(i,1);}},
     x(){},yn(){},on(){},Zt(){},A(){},Ve(){},Ue(){},ze(){throw Error('Unexpected group')},ut(){throw Error('Unexpected dot')},m:(_name,fn)=>fn};
    if(newEditor)Object.assign(env,{
     r:(_name,fn)=>fn,c:{current:null},i:{current:nodes},o:{showHelperLines:false},
     kUt:row=>row.type==='dimensions',OUt:row=>row.type==='remove',
     DUt:row=>row.type==='position',EUt:row=>row.type==='dimensions',
     TUt:row=>row.id,nO:()=>false,$D:()=>false,yn:env.Xd,g:env.Dt,h:env.Et,l:env.C,
    });
    if(patch2)Object.assign(env,{FGt:env.OUt,PGt:env.DUt,NGt:env.EUt,MGt:env.TUt,gE:env.nO,pE:env.$D,IGt:env.kUt});
    if(patch3)Object.assign(env,{MGt:env.OUt,jGt:env.DUt,AGt:env.EUt,kGt:env.TUt,VE:env.nO,RE:env.$D,NGt:env.kUt,Kn:env.Xd});
    if(scopedEditor)Object.assign(env,{
      s:{current:null},r:{current:nodes},a:{showHelperLines:false},b:env.Xd,
      h:env.Dt,m:env.Et,nJt:row=>row.id,AD:()=>false,DD:()=>false,i:(_name,fn)=>fn,
      c:changes=>env.C(changes.getByType('remove')),
    });
    if(editor133)Object.assign(env,{
      r:Object.assign((_name,fn)=>fn,{current:nodes}), $Zt:row=>row.id,Gh:()=>false,Hh:()=>false,
    });
    const nativeCallback=Function('env',`with(env){return (${callback});}`)(env);
    const handler=scopedEditor?rows=>nativeCallback({getByType:type=>rows.filter(row=>row.type===type)}):nativeCallback;
    return{nodes,calls,clears,handler,failure:Function('env',`with(env){return (${failure});}`)(env)};
   };
   const f=makeStock();f.handler([{type:'remove',id:'ExactHMB'}]);f.failure({result_details:'HMB_DELETE_CONNECTED'},{node_name:'ExactHMB'});
   return{removed:f.nodes.length===0,sent:f.calls[0][0],clears:f.clears};
  },{callback,failure,newEditor,patch2,patch3,scopedEditor,editor133});
  assert.deepEqual(actual,{removed:true,sent:'DeleteNodeRequest',clears:['ExactHMB','pending-edits']});
 });
 await check('capture_prevents_exact_stock_callback_and_cache_mutation_before_request',async()=>{
  await page.evaluate(()=>{
   window.exact=makeStock();window.exactNode=document.createElement('div');exactNode.className='react-flow__node selected';exactNode.setAttribute('data-id','ExactHMB');
   exactNode.innerHTML='<button data-exact-trash><svg class="lucide lucide-trash"></svg></button><div data-exact-widget></div>';document.querySelector('.react-flow').append(exactNode);
   exactNode.querySelector('button').addEventListener('click',()=>exact.handler([{type:'remove',id:'ExactHMB'}]));window.exactLease=safety.hmbAcquireNativeStockSafety(exactNode.querySelector('[data-exact-widget]'));exactLease.refresh();
  });
  await page.locator('[data-exact-trash]').click();assert.deepEqual(await page.evaluate(()=>({nodes:exact.nodes.length,calls:exact.calls.length,clears:exact.clears.length})),{nodes:1,calls:0,clears:0});
  await page.getByRole('button',{name:'확인',exact:true}).click();await page.evaluate(()=>{exactLease.cleanup();exactNode.remove();});await page.waitForFunction(()=>!document.__HMB_NATIVE_STOCK_SAFETY_V1__);
 });
 await check('local_standalone_wrappers_preserve_props_handle_identity_final_flush_and_hot_mount',async()=>{
  const result=await page.evaluate(async sources=>{
   const results=[];
   for(let i=0;i<sources.length;i++){
    const mod=await import('data:text/javascript;base64,'+btoa(unescape(encodeURIComponent(sources[i]+'\nexport {hmbNativeStockSafetyContract};'))));
    const outer=document.createElement('div');outer.className='react-flow__node';outer.setAttribute('data-id','Wrapper'+i);const container=document.createElement('div');container.className='widget-container nodrag nowheel';container.innerHTML='<div class="nowheel">Local scrolling</div>';outer.append(container);document.querySelector('.react-flow').append(outer);
    const original={value:{shots:[{name:'Kept shot',uuid:'kept-id'}],task:'job-kept',result:'kept-output'}},serialized=JSON.stringify(original);
    let updates=0,cleanups=0,exact=false;const base={update(next){updates++;exact=next===original;},cleanup(){cleanups++;}};
    const mount=()=>base,first=mod.hmbNativeStockSafetyContract(container,original,mount),again=mod.hmbNativeStockSafetyContract(container,original,mount);
    const wheelScoped=!container.classList.contains('nowheel') && container.firstElementChild.classList.contains('nowheel');
    container.classList.add('nowheel');again.update(original);
    const wheelAfterUpdate=!container.classList.contains('nowheel');
    first.cleanup();first.cleanup();
    const wheelRestored=container.classList.contains('nowheel');
    const retained=document.__HMB_NATIVE_STOCK_SAFETY_V1__?.owners.size===0;
    const rebound=mod.hmbNativeStockSafetyContract(container,original,mount);const hotOwners=document.__HMB_NATIVE_STOCK_SAFETY_V1__.owners.size;rebound.cleanup();outer.remove();
    await new Promise(resolve=>setTimeout(resolve,0));
    results.push({same:first===again,updates,cleanups,exact,retained,hotOwners,wheelScoped,wheelAfterUpdate,wheelRestored,unchanged:JSON.stringify(original)===serialized,released:!document.__HMB_NATIVE_STOCK_SAFETY_V1__});
   }
   return results;
  },sources);
  assert.equal(result.length,names.length);for(const row of result)assert.deepEqual(row,{same:true,updates:1,cleanups:2,exact:true,retained:true,hotOwners:1,wheelScoped:true,wheelAfterUpdate:true,wheelRestored:true,unchanged:true,released:true});
 });
 await check('measurement_widget_without_native_outer_node_does_not_create_a_status',async()=>{
  const result=await page.evaluate(()=>{const c=document.createElement('div');document.body.append(c);const l=safety.hmbAcquireNativeStockSafety(c);l.refresh();const count=document.querySelectorAll('[data-hmb-native-safety-status]').length;l.cleanup();c.remove();return{count,released:!document.__HMB_NATIVE_STOCK_SAFETY_V1__};});assert.deepEqual(result,{count:0,released:true});
 });
 await check('late_mount_and_reparent_preserve_folded_node_deletion_protection',async()=>{
  const moved = await page.evaluate(async () => {
   const region = document.createElement('section');
   const first = document.createElement('div'), second = document.createElement('div');
   for (const [index,node] of [first,second].entries()) {
    node.className = 'react-flow__node'; node.dataset.id = 'late-'+index;
   }
   const host = document.createElement('div');
   const temporary = safety.hmbAcquireNativeStockSafety(host);
   first.append(host); region.append(first,second); document.body.append(region);
   await Promise.resolve();
   second.append(host);
   await Promise.resolve();
   host.remove(); temporary.cleanup(); first.remove();
   second.classList.add('selected');
   const key = new KeyboardEvent('keydown',{key:'Delete',bubbles:true,cancelable:true});
   second.dispatchEvent(key);
   region.remove();
   await Promise.resolve();
   return {protected:key.defaultPrevented, released:!document.__HMB_NATIVE_STOCK_SAFETY_V1__};
  });
  assert.deepEqual(moved,{protected:true,released:true});
 });
 await check('editing_one_widget_does_not_reinspect_sibling_nodes',async()=>{
  const bench = await browser.newPage();
  try {
   report.widget_churn = await bench.evaluate(async source => {
    const mod = await import('data:text/javascript;base64,'+btoa(unescape(encodeURIComponent(source))));
    const nodes = [], hosts = [], handles = [];
    for (let i = 0; i < 50; i++) {
     const node = document.createElement('div'), host = document.createElement('section');
     node.className = 'react-flow__node'; node.dataset.id = 'n'+i;
     node.append(host); document.body.append(node);
     nodes.push(node); hosts.push(host);
     handles.push(mod.hmbNativeStockSafetyContract(host, {}, () => ({update(value) {
      host.replaceChildren(Object.assign(document.createElement('div'), {textContent:String(value)}));
     }})));
    }
    await Promise.resolve();
    let editedOwnerReads = 0, siblingOwnerReads = 0;
    const closest = Element.prototype.closest;
    for (const [index, host] of hosts.entries()) {
     host.closest = function(selector) {
      if (selector === '.react-flow__node[data-id]') {
       if (index) siblingOwnerReads++; else editedOwnerReads++;
      }
      return closest.call(this, selector);
     };
    }
    const times = [], iterations = 200;
    for (let run = 0; run < 9; run++) {
     const start = performance.now();
     for (let i = 0; i < iterations; i++) {
      handles[0].update(i);
      await Promise.resolve(); // Allow the actual document MutationObserver to run.
     }
     times.push(performance.now() - start);
    }
    const counts = {editedOwnerReads, siblingOwnerReads};
    for (const handle of handles) handle.cleanup();
    for (const node of nodes) node.remove();
    await Promise.resolve();
    return {owners:hosts.length, batches:times.length, updates_per_batch:iterations,
      ...counts, median_ms:[...times].sort((a,b)=>a-b)[4],
      released:!document.__HMB_NATIVE_STOCK_SAFETY_V1__};
   },source);
   assert.equal(report.widget_churn.released,true);
   assert.equal(report.widget_churn.siblingOwnerReads,0);
  } finally { await bench.close(); }
 });
 assert.deepEqual(errors,[]);assert.equal(report.external_requests,0);report.passed=true;
}finally{await browser.close();report.errors=errors;const p=process.argv.indexOf('--evidence-path');if(p>=0){fs.mkdirSync(path.dirname(process.argv[p+1]),{recursive:true});fs.writeFileSync(process.argv[p+1],JSON.stringify(report,null,2));}console.log(JSON.stringify(report));}
