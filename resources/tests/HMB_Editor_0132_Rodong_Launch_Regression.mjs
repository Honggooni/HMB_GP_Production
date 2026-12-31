// Boot the vendor editor, including its real React router, in an isolated iframe.
// The parent implements the local Desktop bridge against one in-memory workflow.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {runInNewContext} from 'node:vm';
import {nativeTestBrowserPath, nativeTestPlaywright} from './_hmb_native_editor_fixture.mjs';

const stockPath=process.env.HMB_STOCK_EDITOR_0130_SOURCE;
const overlayPath=process.env.HMB_HEADER_0130_CANDIDATE;
const assets=path.dirname(stockPath);
const origin='http://127.0.0.1:12732';
const editorHtml=fs.readFileSync(process.env.HMB_REVIEWED_STOCK_ENTRY || path.join(assets,'..','index-editor.html'),'utf8');
assert.ok(editorHtml.includes(path.basename(stockPath)));
const sha=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const stockHash=sha(stockPath);
const profile={
  '547cd4cc14430531d96b865d2d45f1263f32b260f0108300acd0f6ed4cd4a1b4':{editor:'0132',sdks:['0.106.0']},
  '0d0dd0eb02ca48cc097a401338fabd6f9308e97342c298aacae1d808593a012a':{editor:'0135',sdks:['0.110.0']},
  '4aea7c639833fbaa7ce14447ae9b94ac8ace6f585b59416a969332971f950ab3':{editor:'0136',sdks:['0.111.0']},
}[stockHash];
assert.ok(profile,'Rodong test requires a reviewed stock editor');
if(['0135','0136'].includes(profile.editor)){
  const inline=profile.editor==='0136';
  // Exercise the patched history accessors with isolated storage. The iframe
  // below still runs the full unmodified candidate.
  const source=fs.readFileSync(overlayPath,'utf8');
  if(inline){
    // Run the reviewed 0.136 WidgetLoader's actual JSX return path. A hidden
    // button alone would still reserve space above every 42px shot row.
    const begin=source.indexOf('let F=!!a.label&&!a.ui_options?.is_full_width&&!a.ui_options?.hide_label,I=');
    const end=source.indexOf('},Ken=bd(',begin);
    assert.ok(begin>=0&&end>begin);
    const jsx=(type,props)=>({type,props});
    const view=runInNewContext('(t,a,T)=>{'+source.slice(begin,end)+'}',{
      Y:{jsx,jsxs:jsx},Z:'button',N_:'icon',jen:'modal',p:false,o:{},h(){},k:[],E:'Agent',g(){},m(){},d:false,
    });
    const synced=['prompt','additional_context','output'];
    const agent='HMBAgentLibraryWidget';
    function check(widget,parameterName,fields,enlarge){
      const [,body,modal]=view(widget,{parameterName,height:42},fields).props.children;
      const [toolbar,container]=body.props.children;
      assert.equal(container.props.style.height,'42px');
      assert.match(container.props.className,/widget-container/);
      if(enlarge){
        assert.equal(toolbar.props.children.props.children[1].trim(),'Enlarge');
        assert.equal(modal.props.syncedParams,fields);
      }else{
        assert.equal(toolbar,null);
        assert.equal(modal,null);
      }
    }
    for(let i=1;i<=5;i++)check(agent,'HMB_AGENT_SHOT_ROW_'+i,synced,false);
    check(agent,'HMB_AGENT_SHOT_ROW_10',synced,true);
    check(agent,'output_language',synced,true);
    check('OtherWidget','HMB_AGENT_SHOT_ROW_1',synced,true);
    check('OtherWidget','custom',[],false);
  }
  // Only the initial empty list may hide retired HMB nodes. A later
  // deletion or preview must not disable rendering in this same canvas.
  const opening=source.indexOf('const HmbOpeningEmpty =');
  const guard=source.indexOf('function useHmbRetiredNode(',opening);
  const stop=source.indexOf('\n}',guard)+2;
  assert.ok(opening>=0 && guard>opening && stop>guard);
  assert.ok(source.includes(inline?'hmbRenderCanvas(qne,{ref:Kt,':'hmbRenderCanvas(gse,{ref:er,'));
  assert.ok(source.includes('dynamic]:e=>useHmbRetiredNode(e.data)?null:'));
  let state, loading=false;
  const react={createContext:value=>({value,Provider:{}}),useState:init=>[state===undefined?(state=init()):state],useContext:()=>loading};
  const element=(type,props,key)=>({type,props,key});
  const {render,retired}=runInNewContext(source.slice(opening,stop)+';({render:hmbRenderCanvas,retired:useHmbRetiredNode})',{
    [inline?'hmbReact136':'Y']:react,[inline?'hmbJsx136':'Z']:{jsx:element,jsxs:element},
    hmb130Library:data=>data.library,
  });
  const hmb={library:'HMB_GP_Production'};
  const canvas=(nodes,expected)=>{
    const Flow={}, props={nodes,ref:{},children:[]};
    const wrapped=render(Flow,props,'test');
    const {value,children}=wrapped.type(wrapped.props).props;
    assert.equal(children.type,Flow);
    assert.equal(children.props,props);
    assert.equal(children.key,'test');
    loading=value;
    assert.equal(retired(hmb),expected);
    assert.equal(retired({library:'other'}),false);
  };
  const empty=[];
  assert.equal(retired(hmb),false);
  canvas(empty,true);
  canvas(empty,true);
  canvas([hmb],false);
  canvas([],false);
  canvas([hmb],false);
  state=undefined;
  canvas([hmb],false);
  canvas([],false);
  const start=source.indexOf('function hmbTemporaryQaDirectory(');
  const end=source.indexOf(inline?'function fSn({workspaceOnly:':'function rin({workspaceOnly:',start);
  assert.ok(start>=0 && end>start,'Missing file dialog history adapter');
  const key='fileSystemModal_lastDirectory';
  const storage=new Map();
  const accessors = inline ? ';({tin:uSn,nin:dSn})' : ';({tin,nin})';
  const {tin:read,nin:write}=runInNewContext(source.slice(start,end)+accessors,{
    [inline?'Y4':'Ot']:{getJson:(k,_,fallback)=>storage.get(k)??fallback,setJson:(k,v)=>storage.set(k,v)},
    [inline?'e3':'jh']:{fileSystemModalLastDirectory:key},[inline?'Z4':'kn']:value=>typeof value==='string',
  });
  const work='P:/projects/series/pipelines/shot';
  for(const temp of ['C:\\Users\\fixture\\AppData\\Local\\Temp\\hmb-qa-06qb5slf',
                    'D:/TEMP/hmb-qa-ab_12345/saves','/tmp/hmb-qa-00abc123/reports/']){
    storage.set(key,temp);
    assert.equal(read(),null,'stale QA directory must defer to workspace');
    write(work);
    write(temp);
    assert.equal(read(),work,'QA navigation must preserve the last project directory');
  }
  for(const valid of ['C:/Temp/normal','C:/Temp/hmb-qa-00abc123-export','P:/projects/hmb-qa-00abc123']){
    write(valid);
    assert.equal(read(),valid);
  }
}
const sdkVersion=process.env.HMB_REVIEWED_SDK_VERSION || profile.sdks[0];
assert.ok(profile.sdks.includes(sdkVersion),'Unreviewed SDK for the stock editor');
const evidence=process.env.HMB_LIFECYCLE_REPORT_DIR;
if(evidence)fs.mkdirSync(evidence,{recursive:true});
const browser=await nativeTestPlaywright().chromium.launch({headless:true,executablePath:nativeTestBrowserPath()});

const checkBoot=profile.editor==='0136';
function parentBridge(engineVersion,restoreExisting,holdBoot) {
  // Hold each initial response until the test has observed a rendered frame.
  const handshake=holdBoot && new Promise(resolve=>window.releaseHandshake=resolve);
  const session=holdBoot && new Promise(resolve=>window.releaseSession=resolve);
  const origin=location.origin;
  window.calls=[];
  const workflow={workflow_id:'00000000-0000-4000-8000-000000000132',name:'workflow_1',display_name:'workflow_1',is_saved:false};
  let open=restoreExisting;
  workflow.is_saved=restoreExisting;
  // Hold the real editor's restore request until the test releases it.
  let holdRestore=false;
  const pendingRestore=[];
  window.delayRestoredTab=()=>{open=true;holdRestore=true;};
  window.releaseRestoredTab=()=>{
    holdRestore=false;
    for(const reply of pendingRestore.splice(0))reply();
  };
  window.fixtureConnect=connected=>{
    const editor=document.querySelector('iframe').contentWindow;
    editor.postMessage({type:'CONNECTION_STATE',isConnected:connected},origin);
    editor.postMessage({type:'SESSION_STATE',sessionId:'fixture-session',connectionState:connected?'connected':'disconnected',
      isBeating:connected,engineVersion,engineReady:connected,engineGeneration:1,engineRunId:'fixture-run',
      engineOs:'windows',responseTopic:'fixture-response'},origin);
  };
  let basketPending=false;
  function result(type,args) {
    switch(type) {
      case 'ListOpenWorkflowsRequest': return {open_workflows:open?[workflow]:[]};
      case 'OpenWorkflowRequest': open=true;return {open_workflow:workflow};
      case 'ListAllWorkflowsRequest': return {workflows:{}};
      case 'GetTopLevelFlowRequest': return {flow_name:'main'};
      case 'GetWorkflowMetadataRequest': return {metadata:{}};
      case 'HMBShotBasketRequest': {
        const data={status:'empty',flow_name:args.payload.flow_name,projects:[{project_id:'fixture-project'}],shots:[]};
        if (args.action==='create') {
          basketPending=true;
          return {data:{...data,status:'preparing',accepted_pending:true}};
        }
        if (args.action==='status' && basketPending) {
          basketPending=false;
          return {data:{...data,status:'ready',changed:true,created:true,cgt_required:true,cgt_bound:false}};
        }
        return {data};
      }
      case 'ListFlowsInWorkflowRequest': return {flow_names:['main']};
      case 'ListNodesInFlowRequest': return {node_names:[],nodes:[]};
      case 'ListConnectionsForFlowRequest': return {connections:[]};
      default:return {};
    }
  }
  addEventListener('message',async ({data,source,origin:sender})=>{
    if(sender!==origin||source!==document.querySelector('iframe')?.contentWindow||!data) return;
    const send=message=>source.postMessage(message,origin);
    if(data.type==='IFRAME_READY'){
      if(holdBoot) await handshake;
      send({type:'IFRAME_READY_ACK',requestId:data.requestId,config:{parentOrigin:origin,apiBaseUrl:origin,wsUrl:'ws://127.0.0.1:12732/ws',sessionId:'fixture-session'},user:{id:'fixture'},isAuthenticated:true});
      send({type:'CONNECTION_STATE',isConnected:true});
      send({type:'SESSION_STATE',sessionId:'fixture-session',connectionState:'connected',isBeating:true,engineVersion,engineReady:true,engineGeneration:1,engineRunId:'fixture-run',engineOs:'windows',responseTopic:'fixture-response'});
      send({type:'ENGINE_STATE',engines:[]});
    }else if(data.type==='API_REQUEST'){
      send({type:'API_RESPONSE',requestId:data.requestId,status:200,statusText:'OK',headers:{'content-type':'application/json'},body:'{}'});
    }else if(data.type==='WS_SEND'){
      const req=data.data?.payload;
      if(!req) return;
      const type=req.request_type, args=req.request??req.payload??{};
      calls.push({type,args,raw:req});
      if(type==='ListOpenWorkflowsRequest' && holdBoot) await session;
      const reply=()=>send({type:'WS_EVENT',subscriptionId:req.request_id,eventType:'RequestSuccess',data:result(type,args),
        request:req,resultType:'success',openWorkflowId:req.open_workflow_id});
      if(holdRestore && type==='ListOpenWorkflowsRequest')pendingRestore.push(reply);
      else reply();
    }
  });
}

const page=await browser.newPage({viewport:{width:1300,height:850}});
const errors=[];
page.on('pageerror',error=>errors.push(error.message));
const diagnostics=[];
page.on('console',message=>{
  if(message.type()==='error')diagnostics.push(message.text());
});
const external=new Set();
let serveOverlay=false,restoreExisting=false;
await page.route('**/*',route=>{
  const url=new URL(route.request().url());
  if(url.origin!==origin){external.add(url.hostname);return route.abort();}
  if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:
    '<!doctype html><script>('+parentBridge.toString()+')('+JSON.stringify(sdkVersion)+','+JSON.stringify(restoreExisting)+','+Boolean(serveOverlay&&checkBoot)+')</script><iframe style="width:100%;height:96vh;border:0" src="/index-editor.html"></iframe>'});
  if(url.pathname==='/index-editor.html')return route.fulfill({contentType:'text/html',body:editorHtml});
  if(!url.pathname.startsWith('/assets/'))return route.fulfill({status:404,body:''});
  const name=path.basename(url.pathname),file=serveOverlay&&name===path.basename(stockPath)?overlayPath:path.join(assets,name);
  if(!fs.existsSync(file))return route.fulfill({status:404,body:''});
  const ext=path.extname(file),type={'.js':'application/javascript','.mjs':'application/javascript','.css':'text/css','.svg':'image/svg+xml','.woff2':'font/woff2'}[ext];
  return route.fulfill({path:file,contentType:type??'application/octet-stream'});
});
try{
  await page.goto(origin);
  const frame=page.frameLocator('iframe');
  const startup=frame.getByRole('dialog',{name:'HMB 로동마트'});
  await frame.getByRole('heading',{name:'Workflows',exact:true}).waitFor({timeout:12000});
  assert.equal(await startup.count(),0);
  assert.equal(await frame.getByRole('button',{name:'HMB 로동마트',exact:true}).count(),0);
  if(checkBoot) await page.addInitScript(()=>{
    if(window===window.top)return;
    // Detect transient editor frames even if the final dialog is correct.
    window.hmbBootLeaks=[];
    const sample=()=>{
      if(document.querySelector('[data-hmb-rodong-startup][open], [data-workflow-id][aria-selected=true]')) return;
      const el=document.elementFromPoint(innerWidth/2,innerHeight/2);
      if(document.body?.innerText.trim() && !el?.closest('[data-hmb-startup-preview]'))
        window.hmbBootLeaks.push(document.body.innerText.slice(0,90));
      requestAnimationFrame(sample);
    };
    requestAnimationFrame(sample);
  });
  const cardState=el=>{
    const button=el.querySelector('.hmb-shot-basket-launcher button');
    const {x,y,width,height}=button.getBoundingClientRect();
    return [button.dataset.hmbLauncherArtwork,x,y,width,height];
  };
  const verifyBoot=async ()=>{
    const banner=frame.locator('[data-hmb-startup-preview]');
    await banner.getByText('Desktop 연결 중…').waitFor({timeout:6000});
    const card=await banner.evaluate(cardState);
    assert.ok(card[0] && card[3]>0 && card[4]>0);
    await page.evaluate(()=>window.releaseHandshake());
    await page.waitForFunction(()=>window.calls.some(row=>row.type==='ListOpenWorkflowsRequest'),null,{timeout:6000});
    await banner.getByText('열린 작업 확인 중…').waitFor({timeout:6000});
    assert.deepEqual(await banner.evaluate(cardState),card,'Do not replace the card during engine startup');
    assert.equal(await startup.count(),0);
    assert.equal(await banner.locator('button:enabled').count(),0);
    assert.equal(await banner.evaluate(async el=>{
      const doc=el.ownerDocument,win=doc.defaultView;
      await new Promise(resolve=>win.requestAnimationFrame(()=>win.requestAnimationFrame(resolve)));
      return [[5,5],[win.innerWidth/2,win.innerHeight/2],[win.innerWidth-5,win.innerHeight-5]]
        .every(([x,y])=>el.contains(doc.elementFromPoint(x,y)));
    }),true,'The editor or a blank canvas covered the pending banner');
    assert.equal(await page.evaluate(()=>window.calls.some(row=>/^(Open|Close|Save|Delete)Workflow/.test(row.type))),false);
    await page.evaluate(()=>window.releaseSession());
    return card;
  };
  serveOverlay=true;
  await page.reload();
  const firstCard=checkBoot ? await verifyBoot() : null;
  await startup.waitFor({timeout:12000});
  if(checkBoot) {
    assert.deepEqual(await startup.evaluate(el=>el.ownerDocument.defaultView.hmbBootLeaks),[]);
    assert.deepEqual(await startup.evaluate(cardState),firstCard,'Keep the original artwork and geometry at handoff');
    assert.equal(await frame.locator('[data-hmb-startup-preview]').count(),0);
  }
  assert.equal(await frame.getByRole('heading',{name:'Workflows',exact:true}).count(),0);
  assert.equal(await page.evaluate(()=>window.calls.filter(row=>row.type==='OpenWorkflowRequest').length),0);
  assert.equal(await startup.evaluate(el=>el.contains(el.ownerDocument.activeElement)),true);
  if(evidence)await startup.screenshot({path:path.join(evidence,`rodong-startup-${profile.editor}.png`)});
  await startup.getByRole('button',{name:'로동 작업 계속'}).click();
  const workflows=frame.getByRole('heading',{name:'Workflows',exact:true});
  await workflows.waitFor();
  assert.equal(await workflows.evaluate(el=>el===el.ownerDocument.activeElement),true);
  await page.keyboard.press('Enter');
  assert.equal(await workflows.isVisible(),true);
  await frame.getByRole('button',{name:'HMB 로동마트',exact:true}).click();
  await startup.evaluate(dialog=>{
    const win=dialog.ownerDocument.defaultView;
    const original=win.HTMLDialogElement.prototype.showModal;
    win.overlap=[];
    win.HTMLDialogElement.prototype.showModal=function(...args){
      if(this.getAttribute('aria-label')==='샷 바구니')
        win.overlap.push(this.ownerDocument.querySelectorAll('dialog[open]').length);
      return original.apply(this,args);
    };
  });
  await startup.locator('.hmb-shot-basket-launcher button').click();
  const basket=frame.getByRole('dialog',{name:'샷 바구니'});
  await basket.waitFor({timeout:12000});
  assert.deepEqual(await basket.evaluate(el=>el.ownerDocument.defaultView.overlap),[0]);
  assert.equal(await frame.locator('.hmb-shot-basket-launcher:visible').count(),0);
  assert.equal(await basket.evaluate(el=>el.querySelector('h2')===el.ownerDocument.activeElement),true);
  await page.keyboard.press('Enter');
  assert.equal(await basket.isVisible(),true);
  await basket.getByText('fixture-project',{exact:true}).waitFor({state:'attached'});
  await basket.getByRole('combobox',{name:'프로젝트'}).selectOption('fixture-project');
  assert.equal(await basket.getByRole('button',{name:'샷 바구니 들기'}).isEnabled(),true);
  if(evidence)await basket.screenshot({path:path.join(evidence,`rodong-basket-${profile.editor}.png`)});
  await basket.getByRole('button',{name:'샷 바구니 닫기'}).click();
  await basket.waitFor({state:'hidden'});
  await frame.locator('.hmb-shot-basket-launcher button:visible').click();
  await basket.waitFor();
  await page.keyboard.press('Escape');
  await basket.waitFor({state:'hidden'});
  await frame.locator('.hmb-shot-basket-launcher button:visible').click();
  await basket.getByRole('combobox',{name:'프로젝트'}).selectOption('fixture-project');
  await basket.getByRole('button',{name:'샷 바구니 들기'}).click();
  await basket.getByRole('button',{name:'CGT 샷 선택',exact:true}).waitFor({timeout:12000});
  assert.deepEqual(await basket.evaluate(el=>el.ownerDocument.defaultView.overlap),[0,0,0]);
  assert.equal(await basket.getByText(/setState is not a function/).count(),0);
  const calls=await page.evaluate(()=>window.calls);
  const prepared=calls.filter(row=>row.type==='HMBShotBasketRequest'&&row.args.action==='prepare');
  const created=calls.filter(row=>row.type==='HMBShotBasketRequest'&&row.args.action==='create');
  assert.equal(prepared.length,1);
  assert.equal(created.length,1);
  assert.equal(created[0].raw.open_workflow_id,'00000000-0000-4000-8000-000000000132');
  assert.equal(created[0].args.payload.project_id,'fixture-project');
  assert.equal(calls.filter(row=>row.type==='OpenWorkflowRequest').length,1);
  assert.equal(prepared[0].raw.open_workflow_id,'00000000-0000-4000-8000-000000000132');
  assert.equal(prepared[0].args.payload.flow_name,'main');
  assert.equal(prepared[0].args.payload.workflow_name,'workflow_1');
  const testReconnect=['0135','0136'].includes(profile.editor);
  if(testReconnect){
    await page.reload();
    if(checkBoot) await verifyBoot();
    await startup.waitFor();
    await page.evaluate(()=>{window.delayRestoredTab();window.fixtureConnect(false);});
    await startup.waitFor({state:'hidden'});
    const initialLists=await page.evaluate(()=>calls.filter(c=>c.type==='ListOpenWorkflowsRequest').length);
    await page.evaluate(()=>window.fixtureConnect(true));
    await page.waitForFunction(seen=>calls.filter(c=>c.type==='ListOpenWorkflowsRequest').length>seen,initialLists);
    await frame.locator('body').evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
    assert.equal(await startup.count(),0,'The previous welcome must stay closed while restored tabs are unknown.');
    await page.evaluate(()=>window.releaseRestoredTab());
    await frame.getByText('workflow_1',{exact:true}).first().waitFor();
    assert.equal(await startup.count(),0);
    const manager=frame.getByRole('heading',{name:'Workflows',exact:true});
    assert.equal(await manager.isVisible(),false,'The restored workflow must stay visible.');
    assert.equal(await page.evaluate(()=>calls.some(c=>c.type==='OpenWorkflowRequest'||
      (c.type==='HMBShotBasketRequest' && c.args.action==='prepare'))),false);
    await frame.getByText('File',{exact:true}).first().click();
    await frame.getByRole('menuitem',{name:/^Open\.\.\./}).click();
    await manager.waitFor();
    assert.equal(await startup.count(),0,'An explicit Open on the restored tab opens the stock workflow manager.');
  }
  // Restore a pre-existing workflow through the same Desktop API. The
  // welcome must never replace it or create a blank tab over the user's save.
  restoreExisting=true;
  await page.reload();
  if(checkBoot) await verifyBoot();
  await page.waitForFunction(()=>window.calls.some(row=>row.type==='ListOpenWorkflowsRequest'),null,{timeout:10000});
  await frame.locator('.react-flow').first().waitFor({timeout:12000});
  assert.equal(await startup.count(),0);
  assert.equal(await workflows.count(),0);
  assert.equal(await frame.locator('[data-hmb-startup-preview]').count(),0);
  const restored=await page.evaluate(()=>window.calls.map(row=>row.type));
  assert.equal(restored.some(type=>/^(Open|Close|Save|Delete)Workflow/.test(type)),false);
  assert.deepEqual(errors,[]);
  if(evidence)fs.writeFileSync(path.join(evidence,`rodong-launch-${profile.editor}.json`),JSON.stringify({
    passed:true,sdk_version:sdkVersion,stock_sha256:stockHash,candidate_sha256:sha(overlayPath),
    surface:'Complete Desktop Editor in Chromium with an in-memory parent and engine',
    reconnect_restore_checked:testReconnect,
    startup_banner_verified:checkBoot,stock_workflows_lacks_launcher:true,first_focus_mart:true,restored_workflow_preserved:true,startup_continue:true,reopened_from_workflows:true,project_select:true,canvas_reopen_and_escape:true,
    open_workflow_requests:1,prepare_requests:1,prepare_workflow_id:prepared[0].raw.open_workflow_id,
    create_requests:1,accepted_pending_reached_cgt:true,
    external_requests_sent:0,blocked_external_hosts:[...external],page_errors:errors,
  },null,2)+'\n');
  console.log('Desktop startup, workflow creation, basket preparation and accepted-pending CGT transition: PASS');
}catch(error){
  console.error(await page.frames().at(-1).locator('body').innerText().catch(()=>''), errors, diagnostics,
    await page.evaluate(()=>[...new Set(window.calls.map(row=>row.type))]));
  console.error(await page.evaluate(()=>window.calls.slice(-1)));
  throw error;
}finally{await browser.close();}
