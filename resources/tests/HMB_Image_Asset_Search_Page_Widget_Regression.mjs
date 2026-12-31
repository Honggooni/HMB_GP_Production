import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';

const require=createRequire(import.meta.url);
const libraryRoot=process.env.HMB_IMAGE_ASSET_TEST_ROOT
  ? pathToFileURL(path.resolve(process.env.HMB_IMAGE_ASSET_TEST_ROOT)+path.sep)
  : new URL('../../',import.meta.url);
const widgetPath=new URL('widgets/HMBImageAssetLibraryWidget.js',libraryRoot);
const api=await import(widgetPath);
let playwright;try{playwright=require('playwright');}catch{playwright=require(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));}
const pixel='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j14sAAAAASUVORK5CYII=';
const state=api.hmbNormalizeImageAssetState({language:'en',edit_transport_schema:'hmb-image-asset-edit-v1',
  project_root:'C:/fixture/project',project_id:'fixture',project_uid:'fixture-project',project_cache_uid:'fixture-cache',
  manifest_signature:'manifest-one',folder_signature:'folders-one',scan_revision:7,
  folders:['CH','BG'],assets:Array.from({length:5000},(_,i)=>({asset_library_id:`asset-${i}`,asset_id:`ID-${i}`,
    source_uid:`project:source-${i}`,source_kind:'project',registered:i!==95,path:`C:/fixture/image-${i}.png`,
    image_name:`${i%7===0?'캐릭터':'Background'} ${i}`,relative_path:`${i%2?'CH':'BG'}/image-${i}.png`,
    image_main_type:i%2?'Character':'Background',image_sub_type:'Hero',thumbnail_url:pixel,media_signature:`media-${i}`,
    selected:i===1||i===87,selection_order:i===1?1:i===87?2:0}))});
const widget=fs.readFileSync(widgetPath);
const bridge=fs.readFileSync(new URL('widgets/HMBImageAssetThumbnailPatchBridgeWidget.js',libraryRoot));
const html=`<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#101018}.react-flow__node{width:1220px;height:1020px}#widget{height:1000px}</style><div class="react-flow__node" data-id="fixture"><div id="bridge"></div><div id="widget"></div></div>
<script type="module">
import mount,* as api from '/widget.js';import bridgeMount from '/bridge.js';
window.api=api;window.requests=[];window.hydrates=[];window.writes=[];window.metrics={pageApplyMs:[]};
window.bridgeChange=value=>{if(value.operation==='catalog_page')window.requests.push(value);if(value.operation==='hydrate')window.hydrates.push(value);};
window.boot=(full,version=1,mode='')=>{window.full=full;window.root=document.getElementById('widget');
window.idle={schema:'hmb-image-asset-thumbnail-bridge',version:1,operation:'idle',phase:'idle',runtime_instance_id:full.shot_routing.publisher_instance_uuid};if(version)window.idle.catalog_page_version=version;
window.bc=bridgeMount(document.getElementById('bridge'),{value:window.idle,onChange:value=>{window.bridgeChange(value);if(value.operation==='catalog_page'){if(mode==='throw')throw Error('fixture rejection');if(mode==='reject')return Promise.reject(Error('fixture rejection'));}}});
const start=performance.now();window.wc=mount(window.root,{value:JSON.stringify(full),onChange:value=>window.writes.push(JSON.parse(value))});window.metrics.fullInitialMountMs=performance.now()-start;};
window.response=(request,overrides={})=>{const full=window.full;const needle=request.query.trim().toLowerCase(),folder=request.folder.toLowerCase();
const view=request.source_view;
const matches=full.assets.filter(a=>a.source_kind===(view==='user'?'user':'project')&&(view!=='owned'||a.registration_revision)&&(view!=='default'||!a.relative_path.startsWith('site:'))&&(!folder||a.relative_path.toLowerCase().startsWith(folder+'/'))&&[a.asset_id,a.image_name,a.relative_path,a.image_main_type,a.image_sub_type].map(x=>String(x||'').trim().toLowerCase()).join('\\n').includes(needle));
const offset=Math.min(request.offset,matches.length?Math.floor((matches.length-1)/80)*80:0),ids=matches.slice(offset,offset+80).map(a=>a.asset_library_id);
const page={...full,assets:full.assets.filter(a=>a.selected||ids.includes(a.asset_library_id)),catalog_page:{version:1,session_id:request.session_id,sequence:request.sequence,query:request.query,folder:request.folder,source_view:request.source_view,offset,limit:80,total:matches.length,asset_library_ids:ids,folder_counts:{'':5000,CH:2500,BG:2500},...overrides}};
return{...request,phase:'result',outcome:'ready',catalog_page_version:1,state:page};};
window.answer=(request,overrides={})=>{const value=window.response(request,overrides),start=performance.now();window.bc.update({value,onChange:window.bridgeChange});window.metrics.pageApplyMs.push(performance.now()-start);};
window.updateFull=full=>{window.full=full;window.wc.update({value:JSON.stringify(full),onChange:value=>window.writes.push(JSON.parse(value))});};window.ready=true;
</script>`;
const server=http.createServer((req,res)=>{res.setHeader('Content-Type',req.url.endsWith('.js')?'text/javascript; charset=utf-8':'text/html; charset=utf-8');res.end(req.url==='/widget.js'?widget:req.url==='/bridge.js'?bridge:html);});
await listenBrowserSafeLoopback(server);
let browser;
const output=process.env.HMB_TEST_REPORT_DIR||path.resolve('reports/feature123-local804-20261016/search');fs.mkdirSync(output,{recursive:true});
try{
  browser=await playwright.chromium.launch({executablePath:process.env.HMB_IMAGE_ASSET_TEST_BROWSER||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',headless:true});
  const page=await browser.newPage({viewport:{width:1280,height:1080}});const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
  await page.goto(`http://127.0.0.1:${server.address().port}`);await page.waitForFunction(()=>window.ready);
  const morph = await page.evaluate(() => {
    const container = document.createElement('div');
    container.innerHTML = `<div class="hmb-image-assets"><div class="asset-grid"><button id="discard" data-folder-key="repeat">Discard</button><button id="winner" data-folder-key="repeat">Winner</button><div id="old-id" data-folder-key="draft"><input data-search value="Saved"><input type="checkbox" checked></div></div></div>`;
    const grid = container.querySelector('.asset-grid');
    const [discard, winner, draft] = grid.children;
    const search = draft.querySelector('[data-search]');
    search.value = 'Unsaved';
    window.api.hmbPatchImageAssetMarkup(container, `<div class="hmb-image-assets"><div class="asset-grid"><button>Plain</button><div data-folder-key="draft" id="new-id"><input data-search value="Updated"><input type="checkbox"></div><button data-folder-key="repeat" id="moved">Moved</button></div></div>`);
    return {
      unkeyedReplacement: grid.children[0] !== discard && !discard.parentNode && grid.children[0].textContent === 'Plain',
      keyPrecedence: grid.children[1] === draft && draft.id === 'new-id',
      lastDuplicateRetained: grid.children[2] === winner && winner.textContent === 'Moved',
      currentInputRetained: draft.querySelector('[data-search]') === search && search.value === 'Unsaved',
      checkboxUpdated: !draft.querySelector('[type="checkbox"]').checked,
    };
  });
  assert.deepEqual(morph, {unkeyedReplacement:true,keyPrecedence:true,lastDuplicateRetained:true,currentInputRetained:true,checkboxUpdated:true});
  const searchEchoPage = await browser.newPage({viewport:{width:1280,height:1080}});
  searchEchoPage.on('pageerror',e=>errors.push(e.message));
  await searchEchoPage.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
  await searchEchoPage.goto(`http://127.0.0.1:${server.address().port}`);
  await searchEchoPage.waitForFunction(()=>window.ready);
  const searchEcho = await searchEchoPage.evaluate(full => {
    window.boot(full,0);
    const root = window.root;
    const input = root.querySelector('[data-search]');
    const deliver = (value,onChange) => window.wc.update({value,onChange});
    const initialState = root.__hmbImageAssetLatestState;
    input.focus();
    input.value = 'ID-403';
    input.setSelectionRange(3,3);
    input.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:'ID-403'}));
    const descriptor = Object.getOwnPropertyDescriptor(Element.prototype,'innerHTML');
    let wholePaints = 0;
    Object.defineProperty(Element.prototype,'innerHTML',{...descriptor,set(markup) {
      if (this.tagName === 'TEMPLATE' && markup.includes('<style') && markup.includes('data-hmb-library="image-asset"')) ++wholePaints;
      descriptor.set.call(this,markup);
    }});
    let equivalent;
    let stale;
    let changed;
    let writes = 0;
    let committed = '';
    let hostSearch = '';
    let busy;
    const hostSnapshot = structuredClone(full);
    const latestCallback = value => {
      ++writes;
      const message = typeof value === 'string' ? JSON.parse(value) : value;
      committed = (message.edits || message).search || '';
    };
    try {
      for (let i = 0; i < 6; i++) deliver(structuredClone(hostSnapshot),latestCallback);
      equivalent = {wholePaints,sameState:root.__hmbImageAssetLatestState === initialState,
        sameInput:root.querySelector('[data-search]') === input,focused:document.activeElement === input,
        draft:input.value,caret:input.selectionStart};
      const older = structuredClone(hostSnapshot);
      older.scan_revision -= 1;
      older.assets[403].image_name = 'Stale title';
      deliver(older,() => { throw Error('Stale host callback replaced the current callback'); });
      stale = {wholePaints,sameState:root.__hmbImageAssetLatestState === initialState,
        untouched:root.__hmbImageAssetLatestState.assets[403].image_name !== 'Stale title'};
      const updated = structuredClone(hostSnapshot);
      updated.assets[403].image_name = 'Updated title';
      deliver(updated,latestCallback);
      changed = {wholePaints,newState:root.__hmbImageAssetLatestState !== initialState,
        title:root.__hmbImageAssetLatestState.assets[403].image_name,draft:input.value,hostDraftUntouched:updated.search === ''};
      input.dispatchEvent(new Event('change',{bubbles:true}));
      input.blur();
      const canonical = {...updated,search:'ID-405',ui_edit_revision:root.__hmbImageAssetLatestState.ui_edit_revision + 1};
      deliver(canonical,latestCallback);
      hostSearch = root.__hmbImageAssetLatestState.search;
      input.value = 'ID-406';
      input.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:'ID-406'}));
      window.api.hmbSetImageAssetBusy(root,true,'Refreshing');
      const beforeBusy = wholePaints;
      deliver(structuredClone(canonical),latestCallback);
      busy = {wholePaints:wholePaints-beforeBusy,cleared:root.__hmbImageAssetBusy === false,draft:input.value};
    } finally {
      Object.defineProperty(Element.prototype,'innerHTML',descriptor);
      window.wc.cleanup();
      window.bc.cleanup();
    }
    return {equivalent,stale,changed,writes,committed,hostSearch,busy};
  },{...state,assets:state.assets.slice(0,666)});
  await searchEchoPage.close();
  assert.deepEqual(searchEcho,{
    equivalent:{wholePaints:0,sameState:true,sameInput:true,focused:true,draft:'ID-403',caret:3},
    stale:{wholePaints:0,sameState:true,untouched:true},
    changed:{wholePaints:1,newState:true,title:'Updated title',draft:'ID-403',hostDraftUntouched:true},
    writes:1,committed:'ID-403',hostSearch:'ID-405',
    busy:{wholePaints:1,cleared:true,draft:'ID-406'},
  });
  const revisionPage = await browser.newPage({viewport:{width:1280,height:1080}});
  revisionPage.on('pageerror',e=>errors.push(e.message));
  await revisionPage.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
  async function bootReorderedCatalog(folder) {
    await revisionPage.goto(`http://127.0.0.1:${server.address().port}`);
    await revisionPage.waitForFunction(()=>window.ready);
    await revisionPage.evaluate(({full, folder})=>{
      window.boot({...full,selected_folder_path:folder},0);
      const base=structuredClone(window.full);
      window.deliverReorderedCatalog=()=>{
        for(const [revision,title] of [[9,'Newest catalog'],[8,'Late catalog']]) {
          const snapshot=structuredClone(base);
          snapshot.scan_revision=revision;
          snapshot.folder_signature=`folders-${revision}`;
          snapshot.assets[2].image_name=title;
          window.updateFull(snapshot);
        }
      };
    },{full:{...state,assets:state.assets.slice(0,100)},folder});
  }
  await bootReorderedCatalog('BG');
  const selectionCatalog = await revisionPage.evaluate(()=>{
    document.querySelector('[data-asset-key="asset-2"]').click();
    window.deliverReorderedCatalog();
    window.api.hmbFlushImageAssetSelectionCommit(window.root);
    const message=window.writes.at(-1);
    return {schema:message.schema,scan:message.catalog_identity?.scan_revision,title:window.root.__hmbImageAssetLatestState.assets[2].image_name,
      selected:message.selected_source_uids?.includes('project:source-2'),writes:window.writes.length};
  });
  await bootReorderedCatalog('CH');
  await revisionPage.locator('[data-asset-key="asset-95"] [data-asset-add]').click();
  const draftInput = revisionPage.locator('[data-registration-field="image_name"]');
  await draftInput.fill('Keep this registration draft');
  await draftInput.press('Tab');
  assert.equal(await revisionPage.evaluate(()=>document.activeElement.getAttribute('data-registration-field')),
    'asset_id', 'Tab stays in Add when the refresh chooser is hidden.');
  await revisionPage.keyboard.press('Shift+Tab');
  assert.ok(await draftInput.evaluate(field=>field===document.activeElement));
  await revisionPage.evaluate(()=>window.deliverReorderedCatalog());
  assert.equal(await draftInput.inputValue(),'Keep this registration draft');
  await revisionPage.locator('[data-registration-submit]').click();
  const registrationCatalog=await revisionPage.evaluate(()=>{
    const message=window.writes.at(-1);
    return {schema:message.schema,scan:message.catalog_identity?.scan_revision,
      draft:message.edits?.asset_registration_request?.image_name,writes:window.writes.length};
  });
  await revisionPage.close();
  assert.deepEqual(selectionCatalog,{schema:'hmb-image-asset-edit-v1',scan:9,title:'Newest catalog',selected:true,writes:1});
  assert.deepEqual(registrationCatalog,{schema:'hmb-image-asset-edit-v1',scan:9,draft:'Keep this registration draft',writes:1});
  await page.evaluate(state=>window.boot(state),state);
  const toolbarSizes=await page.evaluate(()=>{
    const node=document.querySelector('.react-flow__node'),original=node.style.width;
    const toolbar=node.querySelector('.toolbar'),search=toolbar.querySelector('[data-search]');
    const filter=toolbar.querySelector('.filter-chip'),status=toolbar.querySelector('.toolbar-status');
    const samples=[];
    try{
      for(const width of [1220,900,450,390,360,300,1220]){
        node.style.width=width+'px';
        const field=search.getBoundingClientRect(),box=toolbar.getBoundingClientRect();
        const controls=[...toolbar.children].map(element=>element.getBoundingClientRect());
        const headerButtons=['[data-project-set]','[data-project-reload]'].map(selector=>{
          const button=node.querySelector(selector),rect=button.getBoundingClientRect();
          const center=document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2);
          return {width:rect.width,height:rect.height,hit:button.contains(center)};
        });
        samples.push({width,search:field.width,fit:controls.every(r=>r.left>=box.left&&r.right<=box.right+1),
          headerButtons,projectWidth:node.querySelector('[data-project-select]').getBoundingClientRect().width,
          secondRow:status.getBoundingClientRect().top>=field.bottom&&filter.getBoundingClientRect().top>=field.bottom,
          toolbarHeight:box.height});
      }
    }finally{node.style.width=original;}
    return samples;
  });
  for(const sample of toolbarSizes){
    assert.ok(sample.fit&&sample.search>110,'Narrow ImageAsset must retain a usable search and visible filters at '+sample.width+'px');
    assert.equal(sample.secondRow,sample.width<=450);
    assert.ok(sample.projectWidth>=90,'The current project needs a legible selection at '+sample.width+'px');
    for(const button of sample.headerButtons){
      assert.deepEqual(button,{width:31,height:31,hit:true},'Project settings and refresh need full click targets at '+sample.width+'px');
    }
  }
  assert.deepEqual(toolbarSizes[0],toolbarSizes.at(-1),'Widening restores the original toolbar');
  assert.equal(await page.locator('[data-asset-key]').count(),0);
  assert.equal(await page.locator('[data-folder-prompt]').count(),1);
  assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.assets.length),5000);
  assert.equal(await page.locator('[data-selected-key]').count(),2);
  const openRoot = () => page.locator('[data-folder-key][data-source-view="project"][data-folder-path=""]').first().click();
  await openRoot();await page.waitForFunction(()=>window.requests.length===1);
  assert.equal(await page.locator('[data-asset-key]').count(),80);
  await page.evaluate(()=>window.answer(window.requests[0]));
  await page.waitForFunction(()=>window.root.__hmbImageAssetLatestState.catalog_page);
  assert.ok(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.assets.length<=82));
  assert.equal(await page.evaluate(()=>{
    const original=window.root.__hmbImageAssetLatestState;
    const view=structuredClone(original);
    view.selected_folder_path='BG';
    const probe=document.createElement('div');
    probe.innerHTML='<div class="asset-grid"></div>';
    probe.__hmbImageAssetIndexedState=view;
    probe.__hmbImageAssetIndexedAssets=view.assets;
    const paint=()=>window.api.hmbReconcileImageAssetCatalog(probe,view,{paintOnly:true,browseOnly:true});
    paint();
    const card=probe.querySelector('[data-asset-key]');
    if(!card) return false;
    const key=card.dataset.assetKey;
    const asset=view.assets.find(row=>row.asset_library_id===key);
    const failure=Object.getOwnPropertySymbols(original.assets.find(row=>row.asset_library_id===key))
      .find(symbol=>symbol.description==='hmbImageAssetThumbnailFailed');
    if(!asset || !failure) return false;
    const matchesFreshRender=()=>{
      paint();
      const template=document.createElement('template');
      template.innerHTML=window.api.hmbRenderImageAssetGrid(view,80,0,true).markup;
      const updated=probe.querySelector(`[data-asset-key="${key}"]`);
      const expected=template.content.querySelector(`[data-asset-key="${key}"]`);
      return updated===card && updated.isEqualNode(expected);
    };
    asset.thumbnail_url='';
    asset[failure]=true;
    if(!matchesFreshRender() || !card.querySelector('[data-thumbnail-failed="true"]')) return false;
    asset.thumbnail_url='data:image/png;base64,updated';
    asset[failure]=false;
    if(!matchesFreshRender() || !card.querySelector('img[src="data:image/png;base64,updated"]')) return false;
    view.language='ko';
    view.taxonomy={...view.taxonomy,labels:{ko:{[asset.image_main_type]:'Updated type label'}}};
    const site='site-'+ 'a'.repeat(32);
    asset.relative_path=`site:${site}/BG/image.png`;
    view.site_settings={links:[{id:site,label:'Initial site label'}]};
    if(!matchesFreshRender() || !card.textContent.includes('Initial site label')) return false;
    view.site_settings.links[0].label='Updated site label';
    if(!matchesFreshRender() || !card.textContent.includes('Updated site label')) return false;
    view.catalog_page.query='new search metadata';
    if(!matchesFreshRender() || !card.hidden) return false;
    asset.image_name='New search metadata';
    return matchesFreshRender() && !card.hidden && card.dataset.searchText.includes('new search metadata');
  }),true,'Reused cards match a fresh render after thumbnail, language, location, and search metadata changes');
  const clickSelection=async(id,selected)=>{
    const writes=await page.evaluate(()=>window.writes.length);
    await page.locator(`[data-asset-key="${id}"]`).click();
    await page.waitForFunction(n=>window.writes.length===n+1,writes);
    assert.equal(await page.evaluate(({id})=>Boolean(window.root.__hmbImageAssetLatestState.assets.find(a=>a.asset_library_id===id)?.selected),{id}),selected,`${id} exactly one toggle`);
    assert.equal(await page.evaluate(()=>window.writes.at(-1).schema),'hmb-image-asset-edit-v1','Selection uses compact catalog-free edit');
  };
  await clickSelection('asset-2',true);await clickSelection('asset-2',false);
  await page.locator('[data-assets-more]').click();await page.waitForFunction(()=>window.requests.at(-1).offset===80);
  await page.evaluate(()=>window.answer(window.requests.at(-1)));
  await page.waitForFunction(()=>window.root.__hmbImageAssetLatestState.catalog_page.offset===80);
  assert.equal(await page.locator('[data-asset-key]').first().getAttribute('data-asset-key'),'asset-80');
  await page.locator('[data-asset-key="asset-95"] [data-asset-add]').click();
  assert.equal(await page.locator('[data-registration-field="image_name"]').inputValue(),'Background 95');
  await page.locator('[data-registration-field="image_name"]').fill('Classified page asset');
  await page.evaluate(()=>{
    window.wc.update({value:JSON.stringify(window.full),onChange(value){
      if(JSON.parse(value).edits?.asset_registration_request?.request_id) throw Error('Registration transport unavailable');
    }});
  });
  await page.locator('[data-registration-submit]').click();
  await page.waitForFunction(()=>document.querySelector('[data-registration-status]')?.textContent.includes('unavailable'));
  assert.equal(await page.locator('[data-registration-field="image_name"]').inputValue(),'Classified page asset');
  await page.evaluate(()=>window.updateFull(window.full));
  const registrationWrites=await page.evaluate(()=>window.writes.length);
  await page.locator('[data-registration-submit]').click();
  await page.waitForFunction(n=>window.writes.length===n+1,registrationWrites);
  assert.equal(await page.evaluate(()=>window.writes.at(-1).edits.asset_registration_request.asset_library_id),'asset-95');
  assert.equal(await page.evaluate(()=>window.writes.at(-1).edits.asset_registration_request.image_name),'Classified page asset');
  assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.assets.find(a=>a.asset_library_id==='asset-95').registered),false,'Registration request does not invent backend approval');
  assert.ok(await page.locator('[data-registration-submit]').isDisabled());
  await page.evaluate(()=>{
    const full=structuredClone(window.full),edit=window.writes.at(-1);
    full.ui_edit_revision=edit.ui_edit_revision;
    full.asset_registration_result={request_id:edit.edits.asset_registration_request.request_id,ok:true,asset_library_id:'asset-95',message:'Registered'};
    window.updateFull(full);
  });
  await page.waitForFunction(()=>!document.querySelector('[data-registration-submit]'));
  await clickSelection('asset-100',true);await clickSelection('asset-100',false);
  const trayWrites=await page.evaluate(()=>window.writes.length);
  await page.locator('[data-selected-key="asset-1"] [data-remove-selected]').click();
  await page.waitForFunction(n=>window.writes.length===n+1,trayWrites);
  assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.assets.find(a=>a.asset_library_id==='asset-1')?.selected),false,'Selected tray removes off-page item once');
  await page.locator('[data-assets-previous]').click();await page.waitForFunction(()=>window.requests.at(-1).offset===0);
  await page.evaluate(()=>window.answer(window.requests.at(-1)));
  await page.waitForFunction(()=>window.root.__hmbImageAssetLatestState.catalog_page.offset===0);
  await clickSelection('asset-1',true);
  const originalSelected=await page.evaluate(()=>window.root.__hmbImageAssetLatestState.assets.filter(a=>a.selected).map(a=>a.source_uid));
  const query=page.locator('[data-search]');await query.focus();
  await query.evaluate(el=>{window.compositionInput=el;el.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));el.value='캐릭터';el.setSelectionRange(2,2);el.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertCompositionText',data:'릭터',isComposing:true}));});
  await page.waitForFunction(()=>window.requests.at(-1).query==='캐릭터');
  await page.evaluate(()=>window.answer(window.requests.at(-1)));
  assert.equal(await query.evaluate(el=>el===window.compositionInput&&document.activeElement===el&&el.selectionStart===2),true,'Composition response preserved original input/caret');
  await query.evaluate(el=>el.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true,data:'캐릭터'})));
  const before=await page.evaluate(()=>window.requests.length);
  for(const word of ['B','Ba','Back','Background'])await query.fill(word);
  await page.waitForFunction(n=>window.requests.length===n+1,before);
  assert.equal(await query.inputValue(),'Background');
  assert.equal(await page.locator('[data-asset-key]').count(),80,'Previous catalog remains paintable during search');
  await page.evaluate(()=>window.answer(window.requests.at(-1)));await page.waitForFunction(()=>window.root.__hmbImageAssetLatestState.catalog_page.query==='Background');
  assert.equal(await query.evaluate(el=>document.activeElement===el),true,'Search response preserved focus');
  // Newer search result arrives first; stale query cannot replace its card IDs/caret.
  await query.fill('캐릭터');await page.waitForFunction(()=>window.requests.at(-1).query==='캐릭터');
  const older=await page.evaluate(()=>window.requests.at(-1));
  await query.fill('ID-4999');await page.waitForFunction(()=>window.requests.at(-1).query==='ID-4999');
  const newer=await page.evaluate(()=>window.requests.at(-1));
  await page.evaluate(request=>window.answer(request),newer);
  await page.waitForFunction(()=>window.root.__hmbImageAssetLatestState.catalog_page.query==='ID-4999');
  const currentIDs=await page.locator('[data-asset-key]').evaluateAll(cards=>cards.map(x=>x.getAttribute('data-asset-key')));
  await page.evaluate(request=>window.answer(request),older);
  assert.deepEqual(await page.locator('[data-asset-key]').evaluateAll(cards=>cards.map(x=>x.getAttribute('data-asset-key'))),currentIDs);
  assert.deepEqual(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.assets.filter(a=>a.selected).map(a=>a.source_uid)),originalSelected);
  // Full canonical metadata change with unchanged project/scan/count retires old request.
  await query.fill('OnlyRenamed');await page.waitForFunction(()=>window.requests.at(-1).query==='OnlyRenamed');
  const staleMetadata=await page.evaluate(()=>window.requests.at(-1));
  await page.evaluate(()=>{const full=structuredClone(window.full);full.assets[4000].image_name='OnlyRenamed';full.ui_edit_revision=100;window.updateFull(full);});
  await page.waitForFunction(request=>window.requests.at(-1).sequence>request.sequence,staleMetadata);
  const freshMetadata=await page.evaluate(()=>window.requests.at(-1));
  await page.evaluate(request=>window.answer(request),freshMetadata);
  await page.waitForFunction(()=>window.root.__hmbImageAssetLatestState.catalog_page?.sequence===window.requests.at(-1).sequence);
  assert.deepEqual(await page.locator('[data-asset-key]').evaluateAll(cards=>cards.map(x=>x.getAttribute('data-asset-key'))),['asset-4000']);
  await page.evaluate(request=>window.answer(request),staleMetadata);
  assert.deepEqual(await page.locator('[data-asset-key]').evaluateAll(cards=>cards.map(x=>x.getAttribute('data-asset-key'))),['asset-4000']);
  // A new canonical thumbnail beats a delayed page carrying the old thumbnail.
  await query.fill('ID-4000');await page.waitForFunction(()=>window.requests.at(-1).query==='ID-4000');
  const thumbnailRequest=await page.evaluate(()=>window.requests.at(-1));
  const delayed=await page.evaluate(request=>window.response(request),thumbnailRequest);
  await page.evaluate(()=>{const full=structuredClone(window.full);full.assets[4000].thumbnail_url='data:image/png;base64,new-thumbnail';full.thumbnail_revision=10;full.ui_edit_revision=101;window.updateFull(full);});
  await page.evaluate(result=>window.bc.update({value:result,onChange:value=>{if(value.operation==='catalog_page')window.requests.push(value);}}),delayed);
  assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.assets.find(a=>a.asset_library_id==='asset-4000').thumbnail_url),'data:image/png;base64,new-thumbnail');
  // Full catalog import and project transition invalidate any old page response.
  await query.fill('ID-4998');await page.waitForFunction(()=>window.requests.at(-1).query==='ID-4998');const staleImport=await page.evaluate(()=>window.requests.at(-1));
  await page.evaluate(()=>{const full=structuredClone(window.full);full.assets.push({...full.assets[0],asset_library_id:'import-added',asset_id:'import',source_uid:'user:import-added',source_kind:'user',image_name:'Imported'});full.ui_edit_revision=102;window.updateFull(full);});
  assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetPageControl.pending?.request_id===window.requests.at(-1).request_id),true);
  await page.evaluate(request=>window.answer(request),staleImport);
  assert.notEqual(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.catalog_page?.sequence),staleImport.sequence);
  const beforeCleanup=await page.evaluate(()=>({writes:window.writes.length,requests:window.requests.length}));
  const browserMetrics=await page.evaluate(()=>window.metrics);
  await page.screenshot({path:path.join(output,'search-page-widget.png')});
  await page.evaluate(()=>{window.wc.cleanup();window.bc.cleanup();});
  await page.evaluate(request=>window.answer(request),staleImport);
  assert.equal(await page.locator('[data-asset-key]').count(),0);
  assert.deepEqual(await page.evaluate(()=>({writes:window.writes.length,requests:window.requests.length})),beforeCleanup);
  // Native authority echoes may be compact before any browser search session.
  // Counts must describe the catalog while only a single folder's 80 rows are mounted.
  await page.goto(`http://127.0.0.1:${server.address().port}`);await page.waitForFunction(()=>window.ready);
  const excerpt = state.assets.filter(asset => asset.relative_path.startsWith('CH/')).slice(0,80);
  const compact = {...state,assets:excerpt,catalog_folder_counts:{'':5000,CH:2500,BG:2500},
    catalog_page:{version:1,query:'',folder:'',source_view:'project',offset:0,limit:80,total:5000,
      asset_library_ids:excerpt.map(asset=>asset.asset_library_id)}};
  await page.evaluate(({compact,full})=>{window.boot(compact);window.full=full;},{compact,full:state});
  const treeCount = key => page.locator(`.tree [data-folder-key="${key}"] > b`).textContent();
  assert.equal(await treeCount('$root'),'5000');
  assert.equal(await treeCount('CH'),'2500');
  assert.equal(await treeCount('BG'),'2500');
  assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.assets.length),80);
  assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetPageControl.fullState),null,
    'A compact authority echo is not stored as a full fallback catalog');
  await openRoot();
  await page.waitForFunction(()=>window.requests.length===1);
  await page.evaluate(()=>window.answer(window.requests[0]));
  await page.waitForFunction(()=>window.root.__hmbImageAssetLatestState.catalog_page?.sequence===1);
  await page.evaluate(({compact,full})=>{delete compact.catalog_folder_counts;window.updateFull(compact);window.full=full;},
    {compact,full:state});
  assert.equal(await treeCount('$root'),'5000','A same-scan legacy compact echo retains the known total');
  assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.catalog_folder_counts?.BG),2500,
    'A collapsed off-page folder retains its authoritative count');
  await page.evaluate(()=>{window.wc.cleanup();window.bc.cleanup();});
  // Open a backend-confirmed compact root and keep its thumbnails when the
  // next page is already visible by the time their read finishes.
  await page.goto(`http://127.0.0.1:${server.address().port}`);await page.waitForFunction(()=>window.ready);
  const coldFull={...state,assets:state.assets.map(asset=>({...asset,thumbnail_url:''}))};
  const coldRoot={...compact,assets:coldFull.assets.slice(0,80),catalog_page:{...compact.catalog_page,
    asset_library_ids:coldFull.assets.slice(0,80).map(asset=>asset.asset_library_id),
    runtime_instance_id:state.shot_routing.publisher_instance_uuid,project_uid:state.project_uid,
    project_cache_uid:state.project_cache_uid,manifest_signature:state.manifest_signature,scan_revision:state.scan_revision,
    catalog_revision:10,import_revision:2}};
  await page.evaluate(({compact,full})=>{window.boot(compact);window.full=full;},{compact:coldRoot,full:coldFull});
  const firstPagePaint=await page.evaluate(()=>{
    const start=performance.now();
    document.querySelector('[data-folder-key][data-source-view="project"][data-folder-path=""]').click();
    return {ms:performance.now()-start,cards:document.querySelectorAll('[data-asset-key]').length};
  });
  assert.equal(firstPagePaint.cards,80,'Accepted compact first page renders immediately');
  assert.equal(await page.evaluate(()=>window.requests.length),0,'Accepted first page does not require another catalog read');
  await page.waitForFunction(()=>window.hydrates.length===1);
  const pendingThumbnails=await page.evaluate(()=>window.hydrates[0]);
  assert.ok(pendingThumbnails.asset_library_ids.includes('asset-0'),'First page hydration is in flight');
  await page.locator('[data-assets-more]').click();await page.waitForFunction(()=>window.requests.at(-1)?.offset===80);
  await page.evaluate(()=>window.answer(window.requests.at(-1),{catalog_revision:10,import_revision:2}));
  assert.equal(await page.locator('[data-asset-key="asset-0"]').count(),0);
  await page.evaluate(({pendingThumbnails,pixel})=>{
    const assets=window.full.assets.filter(asset=>pendingThumbnails.asset_library_ids.includes(asset.asset_library_id));
    window.bc.update({value:{...pendingThumbnails,phase:'result',catalog_page_version:1,thumbnail_revision:1,
      completed_assets:assets.map(asset=>({asset_library_id:asset.asset_library_id,source_uid:asset.source_uid,
        media_signature:asset.media_signature,thumbnail_url:pixel})),failed_asset_library_ids:[]},onChange:window.bridgeChange});
  },{pendingThumbnails,pixel});
  const warmPagePaint=await page.evaluate(()=>{
    const start=performance.now();
    document.querySelector('[data-assets-previous]').click();
    return {ms:performance.now()-start,src:document.querySelector('[data-asset-key="asset-0"] img')?.getAttribute('src')};
  });
  assert.equal(warmPagePaint.src,pixel,
    'Cached page and signed thumbnail paint before the second root page response');
  await page.waitForFunction(()=>window.requests.at(-1)?.offset===0);
  const returnRequest=await page.evaluate(()=>window.requests.at(-1));
  await page.evaluate(request=>window.answer(request,{catalog_revision:10,import_revision:2}),returnRequest);
  assert.equal(await page.locator('[data-asset-key="asset-0"] img').getAttribute('src'),pixel,
    'Authoritative page with unresolved metadata retains the signature-matched image');
  assert.equal(await treeCount('$root'),'5000');
  await page.locator('[data-assets-more]').click();
  await page.waitForFunction(()=>window.requests.at(-1)?.offset===80);
  await page.evaluate(()=>{
    const oldFull=window.full;
    const epoch=window.response(window.requests.at(-1),{catalog_revision:11,import_revision:3});
    window.answer(window.requests.at(-1),{catalog_revision:11,import_revision:3});
    window.updateFull({...epoch.state,ui_edit_revision:1});
    window.full=oldFull;
  });
  await page.locator('[data-assets-previous]').click();
  assert.equal(await page.locator('[data-asset-key="asset-0"]').count(),0,'A newer catalog/import cursor cannot paint an earlier cached page');
  await page.evaluate(()=>window.answer(window.requests.at(-1),{catalog_revision:11,import_revision:3}));
  assert.equal(await page.locator('[data-asset-key="asset-0"] img').getAttribute('src'),pixel,
    'A newer catalog can reuse a thumbnail whose source and media signatures are unchanged');
  await page.evaluate(()=>{window.wc.cleanup();window.bc.cleanup();});
  // New widget + old backend capability absent: legacy 5,000 catalog remains usable.
  await page.goto(`http://127.0.0.1:${server.address().port}`);await page.waitForFunction(()=>window.ready);
  await page.evaluate(state=>window.boot(state,0),state);
  assert.equal(await page.evaluate(()=>window.requests.length),0);
  assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.assets.length),5000);
  await page.locator('[data-search]').fill('ID-4999');await page.waitForFunction(()=>document.querySelectorAll('[data-asset-key]').length===1);
  assert.equal(await page.locator('[data-asset-key]').getAttribute('data-asset-key'),'asset-4999');
  await page.evaluate(()=>{window.wc.cleanup();window.bc.cleanup();});
  for(const mode of ['throw','reject','timeout','rejected-result']){
    await page.goto(`http://127.0.0.1:${server.address().port}`);await page.waitForFunction(()=>window.ready);
    if(mode==='timeout')await page.evaluate(()=>{const native=window.setTimeout;window.restoreFixtureTimeout=()=>{window.setTimeout=native;delete window.restoreFixtureTimeout;};window.setTimeout=(fn,ms,...args)=>native(fn,ms===15000?40:ms,...args);});
    await page.evaluate(({state,mode})=>window.boot(state,1,mode),{state,mode});
    await openRoot();
    if(mode==='rejected-result')await page.evaluate(()=>window.bc.update({value:{...window.requests[0],phase:'result',outcome:'rejected'},onChange:()=>{}}));
    await page.waitForFunction(()=>window.root.__hmbImageAssetPageControl.disabledContext);
    if(mode==='timeout')await page.evaluate(()=>window.restoreFixtureTimeout());
    assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.assets.length),5000,`${mode} falls back to full canonical catalog`);
    await page.locator('[data-search]').fill('ID-4999');await page.waitForFunction(()=>document.querySelectorAll('[data-asset-key]').length===1);
    assert.equal(await page.locator('[data-asset-key]').getAttribute('data-asset-key'),'asset-4999');
    assert.equal(await page.evaluate(()=>window.requests.length),1,`${mode} never loops automatic page retries`);
    await page.evaluate(()=>{window.bc.update({value:window.idle,onChange:value=>{if(value.operation==='catalog_page')window.requests.push(value);}});
      const full=structuredClone(window.full);full.project_root='C:/fixture/next-project';full.project_uid='next-project';full.project_cache_uid='next-cache';full.project_id='Next';full.ui_edit_revision=200;window.updateFull(full);});
    await openRoot();
    await page.waitForFunction(()=>window.requests.length===2);
    // The later valid request uses the product's 15-second deadline, even when
    // its response arrives after the earlier negative fixture's 40-ms deadline.
    if(mode==='timeout')await page.waitForTimeout(80);
    await page.evaluate(()=>window.answer(window.requests.at(-1)));
    await page.waitForFunction(()=>Boolean(window.root.__hmbImageAssetLatestState.catalog_page));
    assert.equal(await page.evaluate(()=>window.root.__hmbImageAssetLatestState.project_uid),'next-project',`${mode} new project resumes page mode`);
    await page.evaluate(()=>{window.wc.cleanup();window.bc.cleanup();});
  }
  for (const writer of ['hq', 'site-' + 'a'.repeat(32)]) {
    const client = await browser.newPage({viewport:{width:1280,height:1080}});
    client.on('pageerror', error => errors.push(error.message));
    await client.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1' ? route.continue() : route.abort());
    await client.goto(`http://127.0.0.1:${server.address().port}`);
    await client.waitForFunction(() => window.ready);
    const vendor = writer !== 'hq';
    const secondSite = 'site-' + 'b'.repeat(32);
    const prefix = vendor ? `site:${writer}/` : '';
    const folders = ['BG', 'BG/e201', 'BG/e202', 'BG/e202/Tone', 'BG_lighting', 'CH', 'user_imports'].map(folder => prefix + folder);
    folders.push(vendor ? 'HQOnly' : `site:${'site-' + 'a'.repeat(32)}/VendorOnly`);
    if (vendor) folders.push(`site:${secondSite}/SecondOnly`);
    const row = {...state.assets[95], asset_library_id:'dingo', source_uid:'import:dingo', source_kind:'user', import_index:1,
      image_name:'Dingo', asset_id:'Dingo', path:'{inputs}/images/Dingo.jpg', relative_path:'', registered:false};
    const clientState = api.hmbNormalizeImageAssetState({...state, folders, assets:[row], selected_source_view:'user',
      shot_routing:undefined, site_settings:{write_site_id:writer,revision:'test',
        links:vendor ? [{id:writer,label:'Partner'},{id:secondSite,label:'Second partner'}] : []}});
    await client.evaluate(value => window.boot(value,0),clientState);
    await client.locator('[data-asset-key="dingo"] [data-asset-add]').click();
    const submit = client.locator('[data-registration-submit]');
    const destination = client.locator('[data-registration-destination]');
    const chooser = client.locator('[data-registration-folder]');
    const control = action => chooser.locator(`[data-registration-folder-action="${action}"]`);
    const rootFolder = vendor ? `site:${writer}` : '$default';
    const folder = path => chooser.locator(`[data-registration-folder-path="${rootFolder}/${path}"]`);
    const enterRoot = root => chooser.locator(`[data-registration-folder-action="enter"][data-registration-folder-path="${root}"]`).click();
    const rows = () => chooser.locator('[data-registration-folder-path]:not(.passport-folder-here) span:first-child').allTextContents();
    assert.equal(await destination.count(),0);
    assert.equal(await submit.isDisabled(),true);
    assert.deepEqual(await rows(),vendor ? ['Partner','Second partner','Ai_Ct_image'] : ['Ai_Ct_image']);
    if (vendor) {
      await enterRoot('$default');
      assert.deepEqual(await rows(),['HQOnly']);
      await chooser.getByRole('button',{name:'여기에 저장'}).click();
      assert.match(await control('open').textContent(),/Ai_Ct_image/);
      assert.equal(await submit.isEnabled(),true);
      await control('open').click();
      await enterRoot(`site:${secondSite}`);
      assert.deepEqual(await rows(),['SecondOnly']);
      await control('back').click();
    }
    await enterRoot(rootFolder);
    assert.equal(await submit.isDisabled(),true);
    assert.deepEqual(await rows(),['BG','BG_lighting','CH']);
    await folder('BG').click();
    assert.deepEqual(await rows(),['e201','e202']);
    await chooser.getByRole('button',{name:'여기에 저장'}).click();
    assert.match(await control('open').textContent(),/BG/);
    assert.equal(await submit.isEnabled(),true);
    await control('open').click();
    await enterRoot(rootFolder);
    await folder('BG').click();
    await folder('BG/e202').click();
    assert.deepEqual(await rows(),['Tone']);
    await control('back').click();
    assert.deepEqual(await rows(),['e201','e202']);
    await control('close').click();
    assert.match(await control('open').textContent(),/BG/);
    await control('open').click();
    await enterRoot(rootFolder);
    await folder('BG').click();
    await folder('BG/e202').click();
    await folder('BG/e202/Tone').click();
    assert.match(await control('open').textContent(),/BG \/ e202 \/ Tone/);
    const registrationRequests = () => client.evaluate(() => window.writes.map(v => (v.edits || v).asset_registration_request).filter(v => v?.request_id));
    assert.deepEqual(await registrationRequests(),[]);
    assert.equal(await client.evaluate(() => window.requests.length),0,'Folder navigation uses the loaded catalog');
    await submit.click();
    const requests = await registrationRequests();
    assert.equal(requests.length,1);
    assert.equal(requests[0].target_folder,prefix+'BG/e202/Tone');
    assert.equal(requests[0].target_site_id,undefined);
    await client.close();
  }

  const editor = await browser.newPage({viewport:{width:1280,height:1080}});
  editor.on('pageerror', error => errors.push(error.message));
  await editor.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1' ? route.continue() : route.abort());
  await editor.goto(`http://127.0.0.1:${server.address().port}`);
  await editor.waitForFunction(() => window.ready);
  const ownerRow = {...state.assets[1], relative_path:'CH/owned.png', registration_revision:'test-owner-revision'};
  const otherRow = {...state.assets[2], relative_path:'CH/other.png'};
  const site = 'site-' + 'a'.repeat(32);
  const linkedOwner = {...state.assets[3], relative_path:`site:${site}/add/owned-link.png`, registration_revision:'link-owner-revision'};
  const linkedOther = {...state.assets[4], relative_path:`site:${site}/add/other-link.png`};
  await editor.evaluate(value => window.boot(value,1), api.hmbNormalizeImageAssetState({...state,
    assets:[ownerRow,otherRow,linkedOwner,linkedOther], folders:['CH',`site:${site}`,`site:${site}/add`],
    expanded_folders:['$root','$default'], shot_routing:undefined,
    site_settings:{links:[{id:site,label:'Partner Uploads',root:'D:/Partner Uploads'}],write_site_id:'hq',revision:'test'}}));
  const labels = await editor.locator('.tree-row').evaluateAll(rows => rows
    .filter(row => row.style.getPropertyValue('--tree-depth') === '1')
    .map(row => row.querySelector('span').textContent));
  assert.deepEqual(labels, ['Partner Uploads','Ai_Ct_image']);
  const myUpload = editor.getByRole('checkbox',{name:'My Upload'});
  assert.equal(await myUpload.evaluate(input => input.closest('label').previousElementSibling.matches('[data-search]')),true);
  const assetIds = () => editor.locator('.asset-grid [data-asset-key]').evaluateAll(cards => cards.map(card => card.dataset.assetKey));
  async function answerView(view, folder='') {
    await editor.waitForFunction(([view,folder])=>window.requests.at(-1)?.source_view===view&&window.requests.at(-1)?.folder===folder,[view,folder]);
    await editor.evaluate(()=>window.answer(window.requests.at(-1)));
    await editor.waitForFunction(([view,folder])=>{
      const p=window.root.__hmbImageAssetLatestState?.catalog_page;
      return p?.source_view===view&&p.folder===folder;
    },[view,folder]);
  }
  await editor.getByRole('button',{name:/Partner Uploads/}).click();
  await answerView('project',`site:${site}`);
  assert.deepEqual(await assetIds(),[linkedOwner.asset_library_id,linkedOther.asset_library_id]);
  await myUpload.check();
  assert.ok((await assetIds()).every(id=>[ownerRow.asset_library_id,linkedOwner.asset_library_id].includes(id)),
    'A previous catalog page must not flash another user’s images inside My Upload.');
  await answerView('owned');
  assert.deepEqual(await assetIds(),[ownerRow.asset_library_id,linkedOwner.asset_library_id]);
  assert.equal(await editor.locator('[data-asset-edit]').count(),2);
  assert.equal(await editor.evaluate(()=>window.root.__hmbImageAssetLatestState.selected_folder_path),`site:${site}`);
  await myUpload.uncheck();
  await answerView('project',`site:${site}`);
  assert.deepEqual(await assetIds(),[linkedOwner.asset_library_id,linkedOther.asset_library_id]);
  await editor.getByRole('button',{name:/Ai_Ct_image/}).click();
  await answerView('default');
  assert.deepEqual(await assetIds(),[ownerRow.asset_library_id,otherRow.asset_library_id]);
  await myUpload.check();
  await answerView('owned');
  await editor.locator(`[data-asset-key="${linkedOwner.asset_library_id}"] [data-asset-edit]`).click();
  await editor.getByRole('dialog',{name:'등록 정보 편집'}).waitFor();
  await editor.evaluate(() => {
    window.root.style.transformOrigin = "0 0";
    window.root.style.transform = "translate(190px, 130px) scale(0.62)";
    window.root.style.overflow = "hidden";
  });
  const passport = editor.locator("[data-registration-backdrop]:popover-open .asset-passport");
  assert.equal(await passport.count(), 1, "The registration window uses the viewport top layer.");
  const registration = await passport.boundingBox();
  const screen = editor.viewportSize();
  assert.ok(registration && Math.abs(registration.x + registration.width / 2 - screen.width / 2) <= 1);
  assert.ok(Math.abs(registration.y + registration.height / 2 - screen.height / 2) <= 1);
  const registrationScale = await passport.evaluate(dialog => {
    const photo = dialog.querySelector('.passport-photo');
    const input = dialog.querySelector('.passport-fields input');
    const button = dialog.querySelector('.passport-actions button');
    const title = dialog.querySelector('.passport-head h2');
    const label = dialog.querySelector('.passport-fields label span');
    const measure = () => ({
      boxes: [dialog.getBoundingClientRect().width, photo.getBoundingClientRect().width,
        input.getBoundingClientRect().height, button.getBoundingClientRect().height],
      text: [title, label, input, button].map(item =>
        parseFloat(getComputedStyle(item).fontSize) * parseFloat(getComputedStyle(dialog).zoom)),
    });
    const enlarged = measure();
    dialog.style.zoom = '1';
    dialog.style.setProperty('--registration-text-ratio', '1');
    const original = measure();
    dialog.style.removeProperty('zoom');
    dialog.style.removeProperty('--registration-text-ratio');
    return {enlarged, original};
  });
  for (const [index, original] of registrationScale.original.boxes.entries()) {
    assert.ok(original > 0 && Math.abs(registrationScale.enlarged.boxes[index] - original * 1.3) <= 2,
      'The dialog, preview, fields and buttons scale to 130%.');
  }
  for (const [index, original] of registrationScale.original.text.entries()) {
    assert.ok(original > 0 && Math.abs(registrationScale.enlarged.text[index] - original * 1.2) <= 0.1,
      'The registration title, labels, fields and button text scale to 120%.');
  }
  assert.match(await editor.locator('.passport-file').innerText(),/Partner Uploads\/add\/owned-link\.png/);
  await editor.setViewportSize({width: 350, height: 420});
  const narrowRegistration = await passport.boundingBox();
  assert.ok(narrowRegistration && narrowRegistration.x >= 0 && narrowRegistration.y >= 0
    && narrowRegistration.x + narrowRegistration.width <= 350 && narrowRegistration.y + narrowRegistration.height <= 420,
    'The enlarged registration dialog fits a narrow viewport.');
  await editor.getByRole('button',{name:'취소',exact:true}).click();
  await editor.setViewportSize(screen);
  assert.equal(await passport.count(), 0);
  await editor.evaluate(() => {
    window.root.style.removeProperty("transform-origin");
    window.root.style.removeProperty("transform");
    window.root.style.removeProperty("overflow");
  });
  await editor.locator(`[data-asset-key="${ownerRow.asset_library_id}"] [data-asset-edit]`).click();
  await editor.getByRole('dialog',{name:'등록 정보 편집'}).waitFor();
  const remove = editor.locator('[data-registration-delete]');
  assert.equal(await remove.textContent(),'등록 삭제');
  await remove.click();
  await editor.waitForFunction(() => window.writes.some(v => (v.edits || v).asset_registration_request?.request_id));
  assert.ok(await remove.isDisabled());
  assert.match(await editor.locator('[data-registration-status]').innerText(),/등록 삭제 중/);
  await remove.dispatchEvent('click');
  assert.equal(await editor.evaluate(() => window.writes.filter(v => (v.edits || v).asset_registration_request?.request_id).length),1);
  const removal = await editor.evaluate(() => window.writes.map(v => (v.edits || v).asset_registration_request).find(v => v?.request_id));
  assert.equal(removal.action,'delete');
  assert.equal(removal.registration_revision,'test-owner-revision');
  assert.equal(removal.asset_library_id,ownerRow.asset_library_id);
  await editor.evaluate(request => {
    const full = structuredClone(window.full);
    full.ui_edit_revision = window.writes.at(-1).ui_edit_revision;
    full.assets = full.assets.map(row => row.asset_library_id === request.asset_library_id
      ? {...row,registered:false,registration_revision:''} : row);
    full.asset_registration_result = {request_id:request.request_id,ok:true,
      asset_library_id:request.asset_library_id,message:'Registration removed; the image file is kept.'};
    window.updateFull(full);
  }, removal);
  await editor.getByRole('dialog',{name:'등록 정보 편집'}).waitFor({state:'hidden'});
  assert.equal(await editor.locator('[data-asset-edit]').count(),1);
  await editor.locator(`[data-asset-key="${linkedOwner.asset_library_id}"] [data-asset-edit]`).click();
  await editor.getByRole('dialog',{name:'등록 정보 편집'}).waitFor();
  const pageRequestsBeforeUnlink = await editor.evaluate(() => window.requests.length);
  await editor.evaluate(site => {
    const full = structuredClone(window.full);
    full.ui_edit_revision++;
    full.scan_revision++;
    full.my_upload_only = true;
    full.selected_folder_path = '';
    full.folder_signature = 'unlinked-folders';
    full.manifest_signature = 'unlinked-registry';
    full.folders = full.folders.filter(folder => !folder.startsWith(`site:${site}`));
    full.assets = full.assets.filter(row => !row.relative_path.startsWith(`site:${site}/`));
    full.site_settings = {links:[],write_site_id:'hq',revision:'unlinked-site-settings'};
    full.asset_registration_result = {};
    window.updateFull(full);
  }, site);
  await editor.getByRole('dialog',{name:'등록 정보 편집'}).waitFor({state:'hidden'});
  await answerView('owned');
  assert.deepEqual(await assetIds(),[]);
  assert.equal(await editor.getByRole('button',{name:/Partner Uploads/}).count(),0);
  assert.equal(await editor.evaluate(() => window.requests.length),pageRequestsBeforeUnlink+1,
    'Unlink settles with exactly one page request and no repeated reload');
  assert.ok(await editor.evaluate(() => !window.root.__hmbImageAssetLatestState.scan_busy));
  await editor.close();

  // Five workstations have five independent drafts and receipt owners. A
  // delayed server commit or another writer's ACK cannot resubmit or close
  // this client's pending Add.
  const clients = await Promise.all(Array.from({length:5}, async (_,i) => {
    const client = await browser.newPage({viewport:{width:1280,height:1080}});
    client.on('pageerror', error => errors.push(error.message));
    await client.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1' ? route.continue() : route.abort());
    await client.goto(`http://127.0.0.1:${server.address().port}`);
    await client.waitForFunction(() => window.ready);
    await client.clock.install();
    const file = `Writer-${i}.png`;
    const row = {...state.assets[95],asset_library_id:`writer-${i}`,source_uid:`project:writer-${i}`,
      asset_id:`Writer-${i}`,image_name:`Writer ${i}`,path:`C:/fixture/project/CH/${file}`,relative_path:`CH/${file}`};
    const clientState = api.hmbNormalizeImageAssetState({...state, assets:[row], shot_routing:undefined});
    await client.evaluate(value => window.boot(value,0),clientState);
    await client.locator('[data-folder-key][data-source-view="project"][data-folder-path=""]').first().click();
    await client.locator('[data-asset-add]').click();
    assert.equal(await client.locator('[data-registration-destination], [data-registration-folder]').count(),0);
    return client;
  }));
  const requests = await Promise.all(clients.map(async client => {
    await client.locator('[data-registration-submit]').click();
    await client.locator('[data-registration-submit]').dispatchEvent('click');
    const request = await client.evaluate(() => window.writes.map(v => (v.edits || v).asset_registration_request).filter(v => v?.request_id));
    assert.equal(request.length,1);
    return request[0];
  }));
  assert.equal(new Set(requests.map(v => v.request_id)).size,5);
  await Promise.all(clients.map(async (client,i) => {
    await client.clock.fastForward(16000);
    assert.match(await client.locator('[data-registration-status]').textContent(),/등록 확인을 기다리고 있습니다/);
    const sendReceipt = receipt => client.evaluate(ticket => {
      const full = structuredClone(window.full);
      full.ui_edit_revision = window.writes.at(-1).ui_edit_revision;
      full.asset_registration_result = {request_id:ticket.request_id,asset_library_id:ticket.asset_library_id,ok:true};
      window.updateFull(full);
    },receipt);
    await sendReceipt(requests[(i+1)%clients.length]);
    assert.ok(await client.locator('[data-registration-submit]').isDisabled(),'Foreign ACK must leave the pending draft open.');
    await sendReceipt(requests[i]);
    await client.waitForFunction(() => !document.querySelector('[data-registration-submit]'));
    assert.equal(await client.evaluate(() => window.writes.filter(v => (v.edits || v).asset_registration_request?.request_id).length),1);
    await client.close();
  }));
  assert.deepEqual(errors.filter(message=>!message.includes('ERR_INVALID_URL')),[]);
  fs.writeFileSync(path.join(output,'widget-result.json'),JSON.stringify({browser:'actual Chromium',canonicalRecords:5000,domWindow:80,visibleStateMax:82,latestOnly:true,
    initialAndDelegatedSelectionExactlyOnce:true,offPageTrayRemoval:true,unregisteredPageAssetClassification:true,compositionFocusCaret:true,
    metadataImportRetire:true,thumbnailMonotonic:true,offPageThumbnailReused:true,expiredBrowsePageIgnored:true,
    firstPageDomMs:firstPagePaint.ms,warmPageDomMs:warmPagePaint.ms,cleanup:true,newWidgetOldBackendFallback:true,
    timeoutRejectLocalFallback:true,changedProjectPageRecovery:true,concurrentIndependentAddClients:clients.length,externalTransport:0,...browserMetrics},null,2));
  console.log('PASS ImageAsset actual Chromium pages: 5k/80 window, debounce, latest-only, focus/selection, metadata/import epochs, thumbnail continuity, cleanup, old-backend and reject/timeout local fallback.');
}finally{await browser?.close();await new Promise(resolve=>server.close(resolve));}
