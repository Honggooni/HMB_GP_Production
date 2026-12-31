// Product widget/PROJECT_ROOT helper in a native allocator-like Chrome tree.
import assert from 'node:assert/strict';import crypto from 'node:crypto';import fs from 'node:fs';import path from 'node:path';import { nativeTestBrowserPath, nativeTestPlaywright } from './_hmb_native_editor_fixture.mjs';
const root=path.resolve(import.meta.dirname,'../..'),{chromium}=nativeTestPlaywright();
const source=fs.readFileSync(path.join(root,'widgets/HMBImageAssetLibraryWidget.js'),'utf8');
const receipt={scope:'Actual product widget in isolated Chromium native allocator/footer clone fixture; no live editor or provider',source_sha256:crypto.createHash('sha256').update(source).digest('hex'),external_requests:0,paid_calls:0,cases:[]};
const browser=await chromium.launch({headless:true,executablePath:nativeTestBrowserPath()});
try{
 const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',route=>{receipt.external_requests++;return route.abort();});
 await page.setContent(`<style>.opacity-0{opacity:0}.pointer-events-none{pointer-events:none}.hidden-measure{visibility:hidden}.live-column{height:1000px;min-height:30px;max-height:1100px;flex:1 1 auto;overflow:auto}</style>
 <div class="react-flow__node" data-id="Synthetic Native Clone" style="height:1200px;width:1400px"><div class="flex flex-col h-full" style="height:100%">
 <div id="live-body" class="live-column flex-1 min-h-0"><div id="project-wrapper"><div data-parameter-name="PROJECT_ROOT" id="project-row"><input value="C:/fixture"></div></div><div id="live-widget"><div class="hmb-image-assets"></div></div></div>
 <div id="other-body" class="live-column"><div id="other-project-wrapper"><div data-parameter-name="PROJECT_ROOT"><input value="C:/other"></div></div><div id="other-widget"><div class="hmb-image-assets"></div></div></div>
 <div class="absolute left-0 right-0 pointer-events-none hidden-measure" style="position:absolute;height:1px"><div id="measurement-widget"><div class="hmb-image-assets"></div></div></div>
 <footer><div id="footer-shell" class="absolute opacity-0 pointer-events-none" style="position:absolute;height:1px"><div id="footer-widget"><div class="hmb-image-assets"></div></div></div></footer></div></div>`);
 await page.evaluate(async code=>{window.w=await import(`data:text/javascript;base64,${btoa(unescape(encodeURIComponent(code)))}`);window.styleSnapshot=()=>['live-body','other-body'].map(id=>document.getElementById(id).getAttribute('style'));window.before=styleSnapshot();},source);
 for(const id of ['footer-widget','measurement-widget']){
  assert.equal(await page.evaluate(id=>w.hmbCollapseNativeProjectRootRows(document.getElementById(id)),id),0);
  assert.deepEqual(await page.evaluate(()=>styleSnapshot()),await page.evaluate(()=>before));
 }
 receipt.cases.push('Opacity-zero footer and visibility-hidden measurement copies cannot mutate live/sibling columns');
 const rows=await page.evaluate(()=>{document.querySelector('#live-widget').style.pointerEvents='none';const changed=w.hmbCollapseNativeProjectRootRows(document.querySelector('#live-widget'));return {changed,columns:styleSnapshot(),wrappers:['project-wrapper','other-project-wrapper'].map(id=>getComputedStyle(document.getElementById(id)).height)};});
 assert.equal(rows.changed,2);assert.deepEqual(rows.columns,await page.evaluate(()=>before));assert.deepEqual(rows.wrappers,['0px','0px']);
 receipt.cases.push('Visible locked/read-only widget may hide PROJECT_ROOT row only; all other widget-bearing ancestors retain exact styles');
 await page.evaluate(()=>{window.live=w.default(document.querySelector('#live-widget'),{value:{assets:[]},onChange:()=>{throw Error('unexpected fixture publication');}});window.liveBaseline=styleSnapshot();});
 for(let cycle=0;cycle<12;cycle++){
  await page.evaluate(()=>{
   const host=document.querySelector('#footer-widget');window.footer=w.default(host,{value:{assets:[]},onChange:()=>{throw Error('hidden copy cannot publish');}});
   w.hmbCollapseNativeProjectRootRows(host);footer.cleanup();
  });
  assert.deepEqual(await page.evaluate(()=>styleSnapshot()),await page.evaluate(()=>liveBaseline));
 }
 assert.equal(await page.locator('#live-widget .hmb-image-assets').count(),1);
 receipt.cases.push('Twelve actual footer factory mount/teardown cycles preserve live body and sibling styles');
 await page.evaluate(()=>live.cleanup());assert.deepEqual(await page.evaluate(()=>styleSnapshot()),await page.evaluate(()=>liveBaseline));

 // Offscreen rows must remain connected to the editor but never receive
 // keyboard focus, including controls created after initial concealment.
 await page.evaluate(()=>{
  const node=document.createElement('div');
  node.className='react-flow__node';
  node.id='asset-tab-fixture';
  node.innerHTML='<button id="previous-action">Previous</button>'+
    '<div data-parameter-name="PROJECT_ROOT"><input value="D:/fixture"><button>Browse</button></div>'+
    '<div data-parameter-name="HMB_SITE_FOLDER_DRAFT"><input></div>'+
    '<button id="rename-asset" aria-label="Rename node">Rename</button><div id="asset-focus-widget"></div>';
  document.body.prepend(node);
  window.focusMount=w.default(node.lastElementChild,{value:{assets:[]},onChange:()=>{throw Error('unexpected publication');}});
  node.querySelector('[data-parameter-name="HMB_SITE_FOLDER_DRAFT"]').append(document.createElement('button'));
 });
 await page.locator('#rename-asset').focus();
 for(let n=0;n<3;n++){
  await page.keyboard.press('Shift+Tab');
  assert.equal(await page.evaluate(()=>document.activeElement.id),'previous-action');
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(()=>document.activeElement.id),'rename-asset');
 }
 assert.deepEqual(await page.evaluate(()=>{
  const node=document.querySelector('#asset-tab-fixture');
  const input=node.querySelector('input');
  let requests=0;
  input.nextElementSibling.onclick=()=>requests++;
  input.nextElementSibling.click();
  input.focus();
  const result=[input.value,input.disabled,requests,document.activeElement.id];
  focusMount.cleanup();
  node.remove();
  return result;
 }),['D:/fixture',false,1,'rename-asset']);
 receipt.cases.push('Tab and Shift+Tab skip concealed folder rows and late controls, retaining browse dispatch and the native value');

 const refreshes=await page.evaluate(()=>{
  const node=document.createElement('div');
  node.className='react-flow__node';
  const container=node.appendChild(document.createElement('div'));
  document.body.append(node);
  const initial=w.hmbNormalizeImageAssetState({assets:[]});
  const props=value=>({value,onChange:()=>{throw Error('unexpected fixture publication');}});
  const mount=w.default(container,props(initial));
  const originalStyle=window.getComputedStyle;
  const originalRects=Element.prototype.getClientRects;
  let reads;
  window.getComputedStyle=function(...args){
   if(new Error().stack.includes('hmbImageAssetMountIsVisible')) reads.style++;
   return originalStyle.apply(this,args);
  };
  Element.prototype.getClientRects=function(...args){
   if(new Error().stack.includes('hmbImageAssetMountIsVisible')) reads.rect++;
   return originalRects.apply(this,args);
  };
  let revision=0;
  const refresh=()=>{
   const search=`search-${++revision}`;
   mount.update(props({...initial,search,ui_edit_revision:revision}));
   return container.querySelector('[data-search]')?.value===search;
  };
  try{
   reads={style:0,rect:0};
   const withoutRows=Array.from({length:12},refresh).every(Boolean);
   const noRows={...reads,updated:withoutRows};

   const wrapper=document.createElement('div');
   const row=wrapper.appendChild(document.createElement('div'));
   row.dataset.parameterName='PROJECT_ROOT';
   row.append(document.createElement('input'));
   node.prepend(wrapper);
   const directRow=node.appendChild(document.createElement('div'));
   directRow.dataset.parameterName='HMB_SITE_FOLDER_DRAFT';
   reads={style:0,rect:0};
   const afterRowAppears=refresh();
   const newRow={...reads,updated:afterRowAppears,aria:row.getAttribute('aria-hidden'),height:wrapper.style.height,
    directHeight:directRow.style.height,directMaxHeight:directRow.style.maxHeight};

   const observer=new MutationObserver(()=>{});
   observer.observe(wrapper,{attributes:true,subtree:true});
   observer.observe(directRow,{attributes:true});
   reads={style:0,rect:0};
   const withRows=Array.from({length:12},refresh).every(Boolean);
   const retainedRow={...reads,updated:withRows,writes:observer.takeRecords().length};
   observer.disconnect();

   // A native layout update can remove accessibility or style declarations
   // without replacing the element. Hidden copies still must not repair it.
   row.removeAttribute('aria-hidden');
   directRow.removeAttribute('inert');
   wrapper.style.setProperty('height','0px');
   directRow.style.setProperty('left','0px');
   container.hidden=true;
   reads={style:0,rect:0};
   const whileHidden=refresh();
   const hiddenRestyledRow={...reads,updated:whileHidden,aria:row.getAttribute('aria-hidden'),
    heightPriority:wrapper.style.getPropertyPriority('height'),left:directRow.style.left};
   container.hidden=false;
   reads={style:0,rect:0};
   const whileVisible=refresh();
   if(!directRow.inert)throw Error('Visible refresh must restore keyboard exclusion on editor-restyled rows');
   const restyledRow={...reads,updated:whileVisible,aria:row.getAttribute('aria-hidden'),height:wrapper.style.height,
    heightPriority:wrapper.style.getPropertyPriority('height'),left:directRow.style.left};

   const replacement=wrapper.cloneNode(true);
   replacement.removeAttribute('style');
   replacement.firstElementChild.removeAttribute('style');
   replacement.firstElementChild.removeAttribute('aria-hidden');
   wrapper.replaceWith(replacement);
   reads={style:0,rect:0};
   const afterReplacement=refresh();
   const replacedRow={...reads,updated:afterReplacement,
    aria:replacement.firstElementChild.getAttribute('aria-hidden'),height:replacement.style.height};
   return {noRows,newRow,retainedRow,hiddenRestyledRow,restyledRow,replacedRow};
  }finally{
   window.getComputedStyle=originalStyle;
   Element.prototype.getClientRects=originalRects;
   mount.cleanup();
   node.remove();
  }
 });
 assert.deepEqual(refreshes.noRows,{style:0,rect:0,updated:true});
 for(const row of [refreshes.newRow,refreshes.replacedRow,refreshes.restyledRow]){
  assert.equal(row.rect,1);
  assert.equal(row.updated,true);
  assert.equal(row.aria,'true');
  assert.equal(row.height,'0px');
 }
 assert.deepEqual(refreshes.retainedRow,{style:0,rect:0,updated:true,writes:0});
 assert.deepEqual(refreshes.hiddenRestyledRow,{style:0,rect:0,updated:true,aria:null,heightPriority:'',left:'0px'});
 assert.equal(refreshes.restyledRow.heightPriority,'important');
 assert.equal(refreshes.restyledRow.left,'-100000px');
 assert.equal(refreshes.newRow.directHeight,'1px');
 assert.equal(refreshes.newRow.directMaxHeight,'0px');
 receipt.search_refreshes=refreshes;
 receipt.cases.push('Search refreshes skip geometry for retained rows and repair new, restyled or replaced rows only from the visible mount');
 assert.deepEqual(errors,[]);assert.equal(receipt.external_requests,0);receipt.passed=true;receipt.errors=errors;
 const out=process.env.HMB_POPUP_REPORT_DIR||path.join(root,'reports/popup-compact-audit-20261023');fs.mkdirSync(out,{recursive:true});fs.writeFileSync(path.join(out,'asset-native-clone-isolation.json'),JSON.stringify(receipt,null,2));
 console.log(`HMB ImageAsset native clone isolation: PASS (${receipt.cases.length} Chromium cases; no editor/provider)`);
}finally{await browser.close();}
