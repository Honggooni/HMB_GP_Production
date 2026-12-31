import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {inlineReact136, nativeTestBrowserPath, nativeTestPlaywright} from './_hmb_native_editor_fixture.mjs';

const sha = value => createHash('sha256').update(value).digest('hex');
const candidatePath = process.env.HMB_HEADER_0130_CANDIDATE;
const candidateBytes = fs.readFileSync(candidatePath === '-' ? 0 : candidatePath);
const stockPath = process.env.HMB_STOCK_EDITOR_0130_SOURCE;
const stockBytes = fs.readFileSync(stockPath);
const editorSourceHash = sha(stockBytes);
const patch2 = editorSourceHash === '8433f4e108e2416707c6877354234607aaa2cb8b4e15fe080856fdd656771d17';
const patch3 = editorSourceHash === 'b0c4f9d4c8d78243b5f1d505187d1c5e49119854912a2e516be03170590fc4fc';
const editor132 = editorSourceHash === '547cd4cc14430531d96b865d2d45f1263f32b260f0108300acd0f6ed4cd4a1b4';
const editor136 = editorSourceHash === '4aea7c639833fbaa7ce14447ae9b94ac8ace6f585b59416a969332971f950ab3';
const editor135 = editor136 || editorSourceHash === '0d0dd0eb02ca48cc097a401338fabd6f9308e97342c298aacae1d808593a012a';
const editor133 = editor135 || editorSourceHash === 'c06b426316c86a235f8e5408f7383422b1c87bc0c6fefb987c530a01917c93a9';
assert.ok(editor133 || editor132 || patch3 || patch2 || editorSourceHash === '841b879c94cd6bb18601f5b360daf094508bdfbfa0ec88b830a1caaf0df5871e');
const candidate = candidateBytes.toString('utf8');
// Execute the actual WidgetLoader effect. The lock release arrives with the
// same value and no synced-field change when an independent render finishes.
if (editor132 || editor133) {
  const start = candidate.indexOf(editor136 ? '(0,x.useEffect)(()=>{c.status===`loaded`&&P()},[i.value,N,'
    : '(0,Y.useEffect)(()=>{c.status===`loaded`&&D()},[i.value,E,');
  const end = candidate.indexOf(',c.status===`loading`', start);
  assert.ok(start >= 0 && end > start);
  const render = Function('x','Y','t','i','a','c','N','E','P','D',candidate.slice(start,end));
  const picker='HMBVideoPickerLibraryWidget';
  function updates(widget,parameterName) {
    let last, calls=0;
    const hooks={useEffect(callback, deps) {
      if(!last||deps.some((v,i)=>!Object.is(v,last[i])))callback();
      last=deps;
    }};
    const commit=()=>{calls++;};
    const value={}, synced=[], status={status:'loaded'};
    const apply=(packet,disabled=false)=>{
      const props={value,parameterName,disabled,ui_options:{picker_shot_status:packet}};
      render(hooks,hooks,widget,props,props,status,synced,synced,commit,commit);
    };
    const locked={shot_edit_locks:[1],picker_shot_status_revision:1};
    apply(locked);
    apply(locked);
    const unlocked={shot_edit_locks:[],picker_shot_status_revision:2};
    apply(unlocked);
    const before=calls;
    apply(unlocked,true);
    apply(unlocked,true);
    apply(unlocked,false);
    assert.equal(calls-before,editor135&&widget.startsWith('HMB')?2:0,widget+' lock and unlock');

    return before;
  }
  assert.equal(updates(picker,'HMB_PICKER_STATE'),2);
  assert.equal(updates(picker,'other'),1);
  assert.equal(updates('OtherWidget','HMB_PICKER_STATE'),1);
  assert.equal(updates('HMBAgentLibraryWidget','HMB_AGENT_SHOT_ROW_1'),1);
  if(editor136){
    const gate=candidate.match(/L=(T\.length>0&&[^,]+),R=!p&&a\.height/);
    assert.ok(gate);
    const enlarge=Function('T','t','a','return '+gate[1]);
    assert.equal(enlarge([1],'HMBImageBashWidget',{parameterName:'bash_image'}),false);
    assert.equal(enlarge([1],'HMBImageBashWidget',{parameterName:'other'}),true);
    assert.equal(enlarge([1],'OtherWidget',{parameterName:'bash_image'}),true);
    for(let i=1;i<=5;i++)assert.equal(enlarge([1],'HMBAgentLibraryWidget',{parameterName:'HMB_AGENT_SHOT_ROW_'+i}),false);
  }
}
// Run the assembled footer against plain, searchable and connected rows.
// Native subscriptions and handles are required even in an invisible wrapper.
if (editor136 && candidate.includes('hmbFooterField')) {
  const start = candidate.indexOf('var btn=({hmbFooter,');
  const stop = candidate.indexOf('},`hid', start);
  assert.ok(start >= 0 && stop > start);
  const mapStart = candidate.indexOf('n.map((n,s)=>', start);
  assert.ok(mapStart > start && mapStart < stop);
  const jsx = (component, props) => ({component, props});
  const rows = new Function('Y','zU','e','t','r','i','a','o','hmbFooter','n',
    'return ' + candidate.slice(mapStart, stop) + '}) : null})');
  function render({modes = ['property'], ui = {}, inputs = [], outputs = [], hmb = true, badge} = {}) {
    const [row] = rows({jsx},'native','node',false,null,null,inputs,outputs,hmb,
      [{parameter_name:'p',modes,badge,ui_options:{hide:true,...ui}}]);
    assert.equal(row.props['data-handle-param'],'p');
    return row.props.children;
  }
  assert.equal(render().props['data-parameter-name'],'p');
  for (const modes of [['property'], ['input'], ['output'], ['input','property']]) {
    if (modes[0] !== 'property') {
      const hidden = render({modes});
      assert.equal(hidden.component,'native');
      assert.equal(hidden.props.hmbFooterField,true);
    }
    for (const option of [{hmb:false},{inputs:['p']},{outputs:['p']},{badge:'active'},
        {ui:{hide:false}},{ui:{hide:undefined}},
        ...['widget','date_picker','list_header','list_entry','badge','ghost','grid_item','collapsed_ghost']
          .map(key => ({ui:{[key]:true}}))]) {
      const control = render({modes,...option});
      assert.equal(control.component,'native');
      assert.ok(!control.props.hmbFooterField);
    }
  }
}
// Exercise the exact compiled drop handlers, replacing only native upload and
// ID/name callbacks. A real HTML image and DataTransfer provide the pixels.
async function verifyImageDrops(page) {
  const start=candidate.indexOf('const hmbImageCanvasDrops =');
  const end=candidate.indexOf('function hmbImageReferenceList(');
  assert.ok(start>=0 && end>start,'Missing assembled canvas drop helpers');
  const helpers=candidate.slice(start,end);
  const single=candidate.match(/test:e=>e.type.startsWith\(`image\/`\),handler:(e=>hmbSingleImageDrop\(([\w$]+),e\)),needsUpload:!0/);
  const batch=candidate.slice(candidate.indexOf('Analyzing images...')).match(/try\{let o=(e\.map\(async\(e,i\)=>\{.+?\}\)),l=\(await Promise\.all\(o\)\)/);
  assert.ok(single && batch,'Missing native image drop callbacks');
  assert.doesNotMatch(helpers+batch[1],/FileReader|readAsDataURL|toDataURL|base64/i);
  const names=batch[1].match(/filedrop-\$\{([\w$]+)\(\)\}`,u=await ([\w$]+)\((?:r,)?e,e\.name\);return\{file:e,fileName:([\w$]+)\(/);
  assert.ok(names,'Batch upload must receive the original File and filename');
  await page.evaluate(async ({helpers,single,batch,names})=>{
    const check=(condition,label)=>{if(!condition)throw Error(label);};
    const scope={};
    const api=new Function('window',helpers+
      ';return {single:hmbSingleImageDrop,pending:hmbPendingImageDrops,selection:hmbImageCanvasDrops};')(scope);
    const canvas=document.createElement('div');
    canvas.className='react-flow';
    canvas.innerHTML='<div class="react-flow__viewport"></div>';
    const viewport=canvas.firstElementChild;
    document.body.append(canvas);
    try {
      const image=new Image();
      image.src='data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="320" height="160"><rect width="320" height="160" fill="red"/></svg>');
      await image.decode();
      const transfer=new DataTransfer(),setDragImage=transfer.setDragImage.bind(transfer);
      let preview;
      transfer.setDragImage=(thumb,x,y)=>{setDragImage(thumb,x,y);preview=thumb;};
      scope.__hmbImageDragPreview(new DragEvent('dragstart',{dataTransfer:transfer}),image);
      const painted=thumb=>thumb?.width===128 && thumb.height===64 &&
        thumb.getContext('2d').getImageData(0,0,1,1).data[0]===255;
      check(painted(preview),'Missing decoded drag thumbnail');
      const card=id=>viewport.querySelector('[data-hmb-pending-image-loader="'+id+'"]');
      const mount=ticket=>viewport.dispatchEvent(new CustomEvent('hmb-image-loader-mounted',{detail:{ticket}}));
      const first=scope.__hmbBeginImageCanvasDrop(canvas,{x:13,y:17,image});
      check(card(first)?.style.left==='13px' && card(first).style.top==='17px' &&
        card(first).getAttribute('aria-busy')==='true' && painted(card(first).querySelector('canvas')),
        'Drop should display a thumbnail before any asynchronous load');
      const second=scope.__hmbBeginImageCanvasDrop(canvas,{x:38,y:44});
      check(first!==second && card(first) && card(second) && api.pending.size===2,'Multiple in-flight previews');
      check(!api.selection.has(first) && api.selection.has(second),'Only the latest drop owns selection');
      mount('unrelated');
      check(api.pending.size===2,'Unrelated mount removed a pending image');
      scope.__hmbCancelImageCanvasDrop(first);
      check(!card(first) && card(second) && api.selection.has(second),'Cancel affected another pending drop');
      mount(second);
      check(!card(second) && api.pending.size===0,'Matching mount must remove its preview');
      scope.__hmbCancelImageCanvasDrop(second);
      check(api.selection.size===0,'Selection listener survived cancellation');
      const files=['a.png','b.png'].map(name=>new File(['fixture'],name,{type:'image/png'}));
      for(const fail of [false,true]){
        const options={tempId:'single',file:files[0],position:{x:0,y:35}};
        let finish;
        const handler=value=>new Promise((resolve,reject)=>{
          check(value===options && card('single'),'Single preview must precede upload');
          finish=()=>fail?reject(new Error('fixture rejection')):resolve('uploaded');
        });
        const drop=new Function('hmbSingleImageDrop',single[2],'return '+single[1])(api.single,handler);
        const result=drop(options);
        check(card('single') && api.pending.size===1,'Single preview missing while loading');
        finish();
        const outcome=await result.catch(error=>error.message);
        check(outcome===(fail?'fixture rejection':'uploaded'),'Single handler result changed');
        check(!card('single') && !api.pending.size,'Single preview leaked after completion');
      }
      const uploads=[];
      const upload=async (...args)=>{uploads.push(args.slice(-2));return {url:'fixture',displayUrl:'preview'};};
      let id=0;
      const run=new Function(...names,'e','t','r','n','return '+batch);
      const items=await Promise.all(run(()=>++id,upload,name=>name,files,10,20,20));
      check(uploads.length===files.length && files.every((file,i)=>uploads[i][0]===file &&
        uploads[i][1]===file.name && items[i].file===file && items[i].imageUrl==='fixture'),
        'Native batch must upload original files exactly once');
    } finally {canvas.remove();}
  },{helpers,single:single.slice(0,3),batch:batch[1],names:names.slice(1)});
  console.log('PASS decoded drag preview, independent pending drops, cancel/mount, single cleanup and direct batch files');
}
// Exercise the pinned native popup in React, with an isolated SDK parser
// and clipboard. Neither an HMB-looking name nor a foreign owner grants scope.
const popupProbe = editor135 ? `
(() => {
${editor136 ? `
  const x=hmbReact136,Y=hmbJsx136,S={c:n=>x.useRef(Array(n).fill(Symbol.for('react.memo_cache_sentinel'))).current};
  const wze=text=>text==='budget'?'Budget limit reached':null,R4=()=>{},Qs={Top:'top'};
  const $We=message=>({message:message.trim(),details:[]});
  const nGe=value=>({message:value.message.trim(),details:[],response:value.response?.note});
  const Yre=({isVisible,children})=>isVisible?children:null,g$e=({label,onClick})=>h('button',{onClick},label);
  const Ww=g$e,xh=()=>null,D1=xh,Ah=xh,hh=xh,Mm=xh,X=()=>'',p$e={},zet=[],Hw={};
  const ww=({children})=>children,Uw=text=>{window.copied=text;};
  const O9='div',Z='div',D9='div',k9='div',Bet=({label,children})=>h('div',null,label,children);
` : `
  const X={c:n=>Y.useRef(Array(n).fill(Symbol.for('react.memo_cache_sentinel'))).current};
  const xn=text=>text==='budget'?'Budget limit reached':null,Li=()=>{},Ap={Top:'top'};
  const Dje=message=>({message:message.trim(),details:[]});
  const Aje=value=>({message:value.message.trim(),details:[],response:value.response?.note});
  const Oh=({isVisible,children})=>isVisible?children:null,TBe=({label,onClick})=>h('button',{onClick},label);
  const DBe=TBe,$C=()=>null,Ja=$C,Ew=$C,Lr=$C,iC=$C,q=()=>'',SBe={},ZVe=[],oA={};
  const Xk=({children})=>children,bBe=text=>{window.copied=text;};
  const DO='div',J='div',EO='div',OO='div',QVe=({label,children})=>h('div',null,label,children);
`}
  ${candidate.match(/function hmbOwnsLibrary\(name\)\{[^}]+\}/)[0]}
  ${candidate.slice(candidate.indexOf(editor136?'var yWe=/^':'var UAe=/^'),candidate.indexOf(editor136?'var wWe={controlNodes:':'var JAe={controlNodes:'))}
  ${candidate.match(/function hmbSafeNodeError\(error\) \{[\s\S]+?\n\}/)[0]}
  ${candidate.match(/function hmbNodeErrorKo\(message, budget\) \{[\s\S]+?\n\}/)[0]}
  ${candidate.slice(candidate.indexOf(editor136?'function v$e(':'function OBe('),candidate.indexOf(editor136?'function Gw(':'function kBe('))}
  ${candidate.slice(candidate.indexOf(editor136?'function Uet(':'function tHe('),candidate.indexOf(editor136?'function Yet(':'function sHe('))}
  const scope=document.createElement('div');
  scope.id='error-probe';
  const root=w.createRoot(scope);
  window.errorProbe=(hmbLibrary,message)=>{
    document.body.prepend(scope);
    const e='HMB Video Generation';
    const ae=Object.freeze({text:message,details:Object.freeze({message,response:Object.freeze({note:'Unchanged response'})})});
    root.render(${candidate.match(/ae&&\(hmbOwnsLibrary\(hmbLibrary\)\?.+?\{error:ae,nodeName:e\}\)\)/)[0]});
  };
  window.endErrorProbe=()=>{root.unmount();scope.remove();};
})();
` : '';
// Exercise the actual native label formatter from each supported overlay.
const labelOpening = candidate.match(/function (\w+)\([^)]*\)\{if\(hmbImageReferenceList\(t\)\)return `Image Reference \$\{\w+\+1\}`;/);
assert.ok(labelOpening, 'Missing HMB reference list label hook');
const formatterStart = labelOpening.index;
const formatterEnd = candidate.indexOf('}function ', formatterStart) + 1;
const sourceFormatterEnd = formatterStart;
const sourceFormatterStart = candidate.lastIndexOf('function ', sourceFormatterEnd - 1);
const referenceFlag = candidate.match(/function hmbImageReferenceList\(element\) \{[^}]+\}/)[0];
const formatReference = new Function(referenceFlag + candidate.slice(sourceFormatterStart, formatterEnd)
  + `;return ${labelOpening[1]}`)();
const hmbList = {name:'reference_images',ui_options:{hmb_image_reference_ports:true,display_name:'Input Images'}};
const stockList = {name:'reference_images',ui_options:{display_name:'Input Images'}};
const savedRows = [
  [{name:'reference_images_9'}, {sourceNodeId:'Renamed Loader',sourceHandle:'IMAGE_OUT'}],
  [{name:'legacy custom socket'}, {sourceNodeId:'Generation 7',sourceHandle:'IMAGE_OUT'}],
  [{name:'reference_images_25',display_name:'Old authored text'}, undefined],
];
assert.deepEqual(savedRows.map(([row,source],i)=>formatReference(row,hmbList,i,source)),
  ['Image Reference 1','Image Reference 2','Image Reference 3']);
const reordered = JSON.parse(JSON.stringify([savedRows[1],savedRows[2],savedRows[0]]));
assert.deepEqual(reordered.map(([row,source],i)=>[row.name,formatReference(row,hmbList,i,source)]),
  [['legacy custom socket','Image Reference 1'],['reference_images_25','Image Reference 2'],['reference_images_9','Image Reference 3']]);
assert.equal(formatReference(savedRows[0][0],stockList,0,savedRows[0][1]),'Renamed Loader · IMAGE_OUT');
assert.equal(formatReference(savedRows[2][0],stockList,2),'Old authored text');
assert.equal(formatReference(savedRows[0][0],{...hmbList,name:'different'},0,savedRows[0][1]),'Renamed Loader · IMAGE_OUT');
const markNativeReference = new Function('e', `return ${candidate.match(/"data-hmb-image-reference-port":([^,]+),onClick:/)[1]}`);
assert.equal(markNativeReference({ui_options:{list_entry:true,hmb_image_reference_ports:true}}),'');
assert.equal(markNativeReference({ui_options:{hmb_image_reference_ports:true,list_header:true}}),undefined);
assert.equal(markNativeReference({ui_options:{list_entry:true}}),undefined);

const basketStart = candidate.indexOf('(() => {\n  // Full approved card bounds');
const basketEnd = candidate.indexOf('\n})();',basketStart);
assert.ok(basketStart>=0&&basketEnd>basketStart,'Missing bundled HMB Flow controller');
const basketSource = candidate.slice(basketStart,basketEnd+'\n})();'.length);
if (editor132 || editor133) {
  const docs = editor136 ? 'D.showNodeDocsButton!==!1&&(0,Y.jsx)(IBe,' : editor135 ? 'E.showNodeDocsButton!==!1&&(0,Z.jsx)(Wke,' : editor133 ? 'E.showNodeDocsButton!==!1&&(0,Z.jsx)(tke,' : 'T.showNodeDocsButton!==!1&&(0,Z.jsx)(yOe,';
  assert.ok(stockBytes.toString('utf8').includes(docs));
  assert.ok(!candidate.includes(docs), 'Node header still mounts Open docs');
  const actions = editor135 && !editor136 ? '_e.map(e=>ye(e)),K?' : editor133 ? '_e.map(e=>ye(e)),re?' : 'ge.map(e=>ve(e)),ne?';
  assert.ok(candidate.includes('children:[hmb130ConnectionIcon(e,hmbLibrary),' + actions),
    'An empty slot was left between the header actions and the status');

  const workflowStore = editor136 ? 'WS' : editor135 ? 'KO' : editor133 ? 'oO' : 'nO';
  const engineClient = editor136 ? 'yb' : editor135 ? 'De' : editor133 ? 'nt' : 'Nt';
  const carrier = 'HMB_IMAGE_ASSET_THUMBNAIL_PATCH';
  const requestStart = candidate.indexOf('function hmb132Request(');
  const requestEnd = candidate.indexOf('\n}', requestStart) + 2;
  const authorityStart = candidate.indexOf('function hmb132ImageAssetWorkflowReady(');
  const authorityEnd = candidate.indexOf('function hmb130ConnectionError(', authorityStart);
  assert.ok(requestStart >= 0 && requestEnd > requestStart && authorityStart >= 0 && authorityEnd > authorityStart);
  const widgetStart = candidate.indexOf(editor136 ? 'S=(0,x.useCallback)(e=>{let t=_.current;' : 'h=(0,Y.useCallback)(e=>{let t=d.current;', candidate.indexOf('let hmbWidgetScope='));
  const callbackEnd = candidate.indexOf(editor136 ? '},[v,hmbWidgetScope]),C=' : '},[f,hmbWidgetScope]),g=', widgetStart);
  assert.ok(widgetStart >= 0 && callbackEnd > widgetStart, 'Missing ImageAsset native change admission');
  const callback = candidate.slice(widgetStart + 'h=(0,Y.useCallback)('.length, callbackEnd + 1);
  const resolveChange = callback.match(/(?:^|[^\w$])([\w$]+)\(e,t\.value,[mb]\.current\)/)[1];
  let state = {workflowId:'original', workflowReady:true, isOpeningWorkflow:false, isRestoringWorkflow:false};
  const scope = {workflowId:'original', disposed:false};
  const outgoing = [], widgetChanges = [], target = {};
  const props = {current:{parameterName:carrier, onChange:value=>widgetChanges.push(value)}};
  const change = new Function('window', workflowStore, engineClient, 'hmbWidgetScope', editor136?'_':'d', resolveChange, editor136?'b':'m', editor136?'y':'p',
    candidate.slice(requestStart, requestEnd) + '\n' + candidate.slice(authorityStart, authorityEnd) +
      `return ${callback};`)(target, {getState:()=>state}, {forWorkflow:workflowId=>({
        request(name, payload){outgoing.push({workflowId,name,payload});return {finalized_value:payload.value};},
      })}, scope, props, ()=>null, {}, {});
  const value = {operation:'widget_authority'};
  const authority = () => target.__hmbReadImageAssetAuthority0130('HMB ImageAsset Library', value, 1000, scope.workflowId);
  for (const transition of [{workflowReady:false}, {isOpeningWorkflow:true}, {isRestoringWorkflow:true}, {workflowId:'blank'}]) {
    const previous = state;
    state = {...state,...transition};
    change(value);
    await assert.rejects(authority(), /Image library connection changed/);
    assert.deepEqual(widgetChanges, [], 'A stale carrier must not call the native setter');
    assert.deepEqual(outgoing, [], 'A stale authority read must not send a request');
    state = previous;
  }
  scope.disposed = true;
  change(value);
  assert.deepEqual(widgetChanges, []);
  scope.disposed = false;
  change(value);
  assert.deepEqual(widgetChanges, [value]);
  assert.deepEqual(await authority(), value);
  assert.deepEqual(outgoing, [{workflowId:'original', name:'SetParameterValueRequest',
    payload:{node_name:'HMB ImageAsset Library',parameter_name:carrier,value}}]);
}
// Run the bundled click handler with the same outer node and inner action
// scopes as the native toolbar. Using the fixture's node directly hides shadowing.
const headerScope = candidate.match(/hmbLibrary\}\)=>\{const ([^;]*?)hmbHeaderHost=[Yx]\.useRef/);
const resetBranch = candidate.match(/(\w+)===`reset`&&[mh]\?[^;]*?onClick:((?:hmbEvent|event)=>\{[^}]+\})/);
assert.ok(headerScope && resetBranch, 'Missing production header or reset handler');
assert.ok(candidate.includes('hmb130HeaderItems(t,hmbHeaderSlots||t===`HMBImageLoader`?hmbLibrary:null,'),
  'Image Loader must keep the recovery button on its native header without a portal');
const resetFactory = `function bundledClick(e,hmbLibrary,m,action){
  const h=m;
  ${headerScope[1] ? 'const '+headerScope[1].replace(/,$/,'')+';' : ''}
  return (${resetBranch[1]}=>${resetBranch[1]}==='reset' ? (${resetBranch[2]}) : undefined)(action);
}`;
assert.ok(candidate.includes(`return hmb130IntegratedHeader(hmbHeaderSlots,(0,${editor136?'Y':'Z'}.jsxs)`));
assert.ok(candidate.includes(editor133 ? 'hmb130ConnectionIcon(e,hmbLibrary),_e.map' : editor132 ? 'hmb130ConnectionIcon(e,hmbLibrary),ge.map' : patch3 ? 'hmb130ConnectionIcon(e,hmbLibrary),me.map' : 'hmb130ConnectionIcon(e,hmbLibrary),he.map'));
if (editor133) {
  assert.match(candidate, /const created=await \w+\([^;]+\);if\(typeof hmbBeforeOpen===`function`\)hmbBeforeOpen\(created.workflowName\)/);
} else if (editor132) {
  assert.ok(candidate.includes('const created=await v2(t,e,i);if(typeof hmbBeforeOpen===`function`)hmbBeforeOpen(created.workflowName)'));
} else {
  assert.equal((candidate.match(/await hmb130PrepareNewWorkflow\(\);/g)||[]).length,3, 'File New, Workflows New and Mart startup use checked transition');
  assert.ok(!candidate.includes('await kt();'));
  const transition = candidate.match(/async function hmb130PrepareNewWorkflow\(\)\{(.*?)\}function (?:hFn|CFn|EFn)/)[1];
  for (const workflowName of ['', 'saved-fixture']) {
    const calls=[];
    await new Function(patch3 ? 'rD' : patch2 ? 'NE' : 'fO','hmb130ConnectionRequest','kt',`return (async()=>{${transition};})()`)(
      {getState:()=>({workflowName})}, async (...args)=>calls.push(args),async()=>calls.push(['empty-stock-clear']));
    assert.deepEqual(calls, workflowName ? [['HMBPrepareWorkflowTransitionRequest',{}]] : [['empty-stock-clear']]);
  }
}
const helperStart = candidate.indexOf('function hmbNativeOpenFlowMap(');
const helperEnd = candidate.indexOf(editor136 ? 'function Cgr(){' : editor135 ? 'function dXn(){' : editor133 ? 'function AKn(){' : editor132 ? 'function DBn(){' : patch3 ? 'function EFn(){' : patch2 ? 'function CFn(){' : 'function hFn(){', helperStart);
assert.ok(helperStart > 0 && helperEnd > helperStart);
const engineFile = editor135 ? 'EngineContext-11UKcWTI.js' : editor133 ? 'EngineContext-CgeTbYd4.js' : editor132 ? 'EngineContext-D-bkzERZ.js' : patch3 ? 'EngineContext-Dn3QR2Uz.js' : 'EngineContext-B0JaCG1N.js';
const dependencies = new Map(Object.entries(editor136 ? {} : {
  'react-Cwox1F5v.js':editor135 ? '75be53fee0f1e0ebc02de27ba95f29533fa94716244aec8565e44c48535c2238' : editor133 ? '75402e251c1c48d61f32cf23335006f37da987d3cefb3ae72f5b4cc3fcd0fe64' : editor132 ? 'b634f2b5dcdeed26c869f67f077f88051df6da9ce5de3a32a96f0820ec01ae3f' : patch3 ? 'fda3fe1ed97f70bc23018eac1c326c8a9f77ebaba073d2202928751b92d76d16' : patch2 ? 'aae8144f8b0ba979cc255ad06f3b408c81bab69bf96667fedeeb15f81ace14af' : '0922625a90900001152ac5899de0daf62230d0c18bc54979e9cccb50dad13750',
  'rolldown-runtime-DSDNlrLa.js':'9642411c8411b70e62cea3e38c4093f5fcd4419ec151356d87dc835062db7b69',
  [engineFile]:editor135 ? 'a8c1f81a2c05a83beefa2b60bb52de591439f39180ed47a7470319cf1b49ccb4' : editor133 ? '167b5a6a85b307727c16f36749505d7ef1f51b7646c66f886c240b0bdf5d7167' : editor132 ? '9397d0eb000091df7cff271b54a5c306dc3924dbdfaa36be32d3f88842ed2f71' : patch3 ? '23363c57131e015d00833ea9f86f2c1995cc714f56994fb899ceacdb57899a17' : patch2 ? '6ea1e20cb6cb2c728f44bf8bb50253bd55e5f99a68ea5b805b2b474d9b647d06' : '0eac023d9df0796c79a038ea8c37415fc7c97afb979bc7aa58bc730d1672e5e6',
}).map(([name,hash])=>{
  const bytes=fs.readFileSync(path.join(path.dirname(stockPath),name));
  assert.equal(sha(bytes),hash,`Unexpected Editor dependency: ${name}`);
  return [name,bytes];
}));
const stock = stockBytes.toString('utf8');
const reactStart=stock.indexOf(editor135 ? 'var no=n((e=>{' : editor133 ? 'var to=n((e=>{' : editor132 ? 'var Xa=n((e=>{' : patch3 ? 'var Ha=i((e=>{' : 'var Fa=i((e=>{');
const reactEnd=stock.indexOf(editor135 ? ',oo=/^(?:' : editor133 ? ',ao=/^(?:' : editor132 ? ',$a=/^(?:' : patch3 ? ',Ka=/^(?:' : ',za=/^(?:',reactStart);
if (!editor136) assert.ok(reactStart>=0&&reactEnd>reactStart,'Missing Editor React renderer');
const runtime = editor136 ? inlineReact136(stock) : editor135 ? [
  'import {a as e,t as n} from "./rolldown-runtime-DSDNlrLa.js";',
  'import {t as Mr} from "./react-Cwox1F5v.js";',
  `import {Ci as g,wi as mr,yi as wr} from "./${engineFile}";`,
  stock.slice(reactStart,reactEnd) + ';const Z=wr(),Gm=e(g(),1),w=ao;',
].join('\n') : editor133 ? [
  'import {a as e,t as n} from "./rolldown-runtime-DSDNlrLa.js";',
  'import {t as jr} from "./react-Cwox1F5v.js";',
  `import {Ci as g,Si as Pe,vi as lr} from "./${engineFile}";`,
  stock.slice(reactStart,reactEnd) + ';const Z=lr(),Wm=e(Pe(),1),w=io;',
].join('\n') : editor132 ? [
  'import {a as e,t as n} from "./rolldown-runtime-DSDNlrLa.js";',
  'import {t as wr} from "./react-Cwox1F5v.js";',
  `import {di as kt,gi as Ut,hi as Jt} from "./${engineFile}";`,
  stock.slice(reactStart,reactEnd) + ';const Z=kt(),th=e(Jt(),1),w=Qa;',
].join('\n') : [
  'import {a as e,t as i} from "./rolldown-runtime-DSDNlrLa.js";',
  'import {t as a} from "./react-Cwox1F5v.js";',
  `import {${patch3 ? 'di as jt,fi as Bt,pi as Mn' : 'oi as wn,si as Hn,ci as Et'}} from "./${engineFile}";`,
  stock.slice(reactStart,reactEnd) + (patch3 ? '; const Z=jt(),Tm=e(Bt()),w=Ga;' : '; const Z=wn(),Cm=e(Hn()),Pm=Cm,w=Ra;'),
].join('\n');
const errorStart = candidate.indexOf('function hmb130ConnectionError(');
const errorEnd = candidate.indexOf('const hmb130NodeTypes',errorStart);
assert.ok(errorStart > 0 && errorEnd > errorStart);
// Execute the actual native presenter parser. Its variable names differ
// between supported builds, but the surrounding declaration is shared.
function nativeParser(source) {
  const anchor=source.indexOf('return Array.isArray(e.result_details)?e.result_details:void 0');
  const start=editor136 ? source.indexOf('f9=e=>') : source.lastIndexOf('var ',anchor);
  const end='return{text:`Unknown error`,fromDump:!0}}';
  const stop=source.indexOf(end,anchor);
  assert.ok(start>=0 && anchor>start && stop>anchor);
  const body=(editor136?'var ':'')+source.slice(start,stop+end.length);
  const severity=body.match(/,([\w$]+)=e=>\{if\(typeof e!=`object`\|\|!e\)return!0;let t=/);
  const parse=body.match(/,([\w$]+)=e=>\{if\(e instanceof Error\)return\{text:/);
  assert.ok(severity && parse,'Missing native severity gate or error parser');
  return `(()=>{${body};return {report:${severity[1]},parse:${parse[1]}};})()`;
}
const assembledParser=nativeParser(candidate);
{
  const native=new Function('return '+nativeParser(stock))();
  const current=new Function(candidate.slice(errorStart,errorEnd)+';return '+assembledParser)();
  const nested={result_details:{result_details:[{level:40,message:'[HMB_DELETE] 연결을 확인하세요.'}]}};
  const outer={message:nested};
  const rows=(...entries)=>({result_details:{result_details:entries}});
  for (const ordinary of ['Foreign error', {message:'HTTP 403: denied'}, {exception:'Timeout'},
    {validation_exceptions:[{message:'Missing input'}]}, rows({level:30,message:'Warning'}),
    rows({level:'ERROR',message:'Error'}), {unexpected:'Diagnostic payload'}]) {
    assert.deepEqual(current.parse(ordinary),native.parse(ordinary));
    assert.equal(current.report(ordinary),native.report(ordinary));
  }
  const original=JSON.stringify(nested);
  for (const failure of [outer,{exception:outer},{validation_exceptions:[null,outer]},
    rows(null,{level:40,message:nested}),Object.assign(new Error(),outer)]) {
    const result=current.parse(failure);
    assert.equal(typeof result.text,'string');
    assert.match(result.text,/연결을 확인하세요\./);
    assert.equal(result.fromDump,false);
  }
  assert.equal(JSON.stringify(nested),original);
  assert.equal(current.report({result_details:null}),true);
  assert.equal(current.report(rows(null,{level:30})),false);
  assert.equal(current.report(rows(null,{level:40})),true);
  console.log('PASS native error parser nested messages, validation, exceptions and unchanged severity');
}
// The native presenter keeps only the request type in its formatted record.
// Use the original node identity to avoid suppressing errors in other tools.
assert.equal(candidate.split('if(hmb130HandledNodeFailure(e.request,t.result))return;').length,2);
const handlerStart=candidate.indexOf('function hmb130HandledNodeFailure(');
const handlerEnd=candidate.indexOf('function hmb130GuardRemovals(',handlerStart);
assert.ok(handlerStart>0 && handlerEnd>handlerStart);
{
  const notices=[], deletes=new Map(), refreshes=new Map(), toast={error:(...args)=>notices.push(args)};
  const document={querySelectorAll:()=>['custom','HMBSeedanceGeneration'].map(id=>({
    getAttribute:()=>id,querySelector:()=>id==='custom'
  }))};
  const handle=new Function('document','z','Rn','hmb132Toast','hmb133Toast','hmb130PendingDeletes',
    'hmb130PendingRefreshes','hmbNativeStudioFlowEpoch',
    candidate.slice(errorStart,errorEnd)+candidate.slice(handlerStart,handlerEnd)+';return hmb130HandledNodeFailure;'
  )(document,toast,toast,toast,toast,deletes,refreshes,5);
  const failure={result_details:{result_details:[{level:40,message:'[HMB_RESET_BUSY] 초기화할 수 없습니다.'}]}};
  const check=(type,name='custom')=>handle({request_type:type,request:{node_name:name,node_names:[name]}},failure);
  assert.equal(check('HMBDeleteCheckedNodeRequest'),false);
  deletes.set('custom',{});
  for(const type of ['HMBCheckNodeDeletionRequest','HMBDeleteCheckedNodeRequest']){
    assert.equal(check(type),true);
    assert.equal(check(type,'other'),false);
  }
  refreshes.set('custom',4);
  assert.equal(check('HMBGetNodeConnectionsRequest'),false);
  refreshes.set('custom',5);
  assert.equal(check('HMBGetNodeConnectionsRequest'),true);
  assert.equal(check('HMBManageNodeConnectionsRequest'),true);
  assert.equal(check('SetParameterValueRequest'),false);
  assert.equal(check('ResetNodeToDefaultsRequest','HMBSeedanceGeneration'),false);
  assert.equal(notices.length,0);
  assert.equal(check('ResetNodeToDefaultsRequest'),true);
  assert.equal(notices.length,1);
  assert.equal(notices[0][1].description,'초기화할 수 없습니다.');
  console.log('PASS localized node errors, single presenter and foreign node isolation');
}
const fixture = `
${resetFactory}
let hmbNativeStudioFlowEpoch=0;
window.requests=[]; const nodes=window.resetNodes=new Map();
window.flowRequests=[]; window.flowReady=false; window.closedFixtureView=null;
window.soundSession='fixture-session'; window.soundReads=[]; window.soundScope=null;
function hmb130SessionId(){return window.soundSession;}
function hmb130SoundScope(){return window.soundScope;}
window.resetToasts=[];
const fO={getState:()=>({setIsSaved(){}})}, NE=fO, rD=fO, z=Object.fromEntries(
  ['success','warning','error'].map(level=>[level,(title,options)=>resetToasts.push({level,title,options})])), Rn=z;
const nO={setState(){}}, oO=nO, KO=nO, WS=nO, hmb132Toast=z, hmb133Toast=z;
${candidate.slice(errorStart,errorEnd)}
async function hmb130ConnectionRequest(type, payload){
  requests.push({type,payload});
  const node=nodes.get(payload.node_name)??{token:0,detached:false};
  nodes.set(payload.node_name,node);
  if(type==='HMBGetSoundUISnapshotRequest'){
    return new Promise(resolve=>soundReads.push(pending=>resolve({node_name:payload.node_name,
      altered_workflow_state:false,snapshot:pending?{}:{__hmb_sound_transport:{stream_id:'sound-fixture-stream'}}})));
  }
  if(type==='HMBManageNodeConnectionsRequest'){
    if(payload.expected_state_token!=='t'+node.token)throw Error('Unexpected token');
    node.token+=1;
    if(payload.operation==='disconnect') node.detached=true;
    if(payload.operation==='reconnect') node.detached=false;
  }else if(type!=='HMBGetNodeConnectionsRequest')throw Error('Unexpected request');
  const {detached,token}=node;
  return {node_name:payload.node_name,state_token:'t'+token,detached,can_disconnect:!detached,can_reconnect:detached,
    can_refresh:!detached,refresh_confirmed:payload.operation==='recover',details:'현재 설정과 작업을 유지하고 화면을 갱신했습니다.',
    connections:[{kind:'wire',peer_name:'Fixture video',source_node_name:'Fixture video',target_node_name:payload.node_name,
      source_parameter_name:'out',target_parameter_name:'in',shots:[]}]};
}
const types=['HMBAgentLibrary','HMBAnalysisAgent','HMBColorLUTLibrary','HMBFinishLookLibrary','HMBImageAssetLibrary',
  'HMBImageBash','HMBImageGeneration','HMBPromptLibrary','HMBSeedanceGeneration','HMBSoundLibrary','HMBVideoPickerLibrary'];
${editor136?'const Y=hmbReact136;':''}
const h=Y.createElement;
function Widget({type,kind}){
  const ref=Y.useRef(null);
  // Native WidgetLoader mounts asynchronously. Exercise both markup that
  // already exists on commit and sibling slots installed in a passive effect.
  const late=type==='HMBAgentLibrary' && kind==='visible';
  Y.useEffect(()=>{
    if(!late)return;
    const element=ref.current;
    element.innerHTML='<header><span data-hmb-native-identity></span><span data-hmb-native-actions></span><span data-widget-tools>Source controls</span></header>';
    document.dispatchEvent(new CustomEvent('hmb-color-lut-header-ready',{detail:{container:element}}));
  },[]);
  Y.useLayoutEffect(()=>{
    const element=ref.current;
    const state=event=>{element.dataset.mode=event.detail.active?'integrated':'fallback'};
    element.addEventListener('hmb-color-lut-header-state',state);
    document.dispatchEvent(new CustomEvent('hmb-color-lut-header-ready',{detail:{container:element}}));
    return ()=>{document.dispatchEvent(new CustomEvent('hmb-color-lut-header-retire',{detail:{container:element}}));
      element.removeEventListener('hmb-color-lut-header-state',state);};
  },[]);
  return h('div',{ref,'data-hmb-color-lut-widget':'','data-hmb-native-node-type':type,'data-kind':kind,
    style:kind==='measurement'?{opacity:0}:{}},
    !late&&h('header',null,h('span',{'data-hmb-native-identity':''}),h('span',{'data-hmb-native-actions':''}),
      h('span',{'data-widget-tools':''},'Source controls')));
}
function Header({type,name=type,library,collapsed}){
  const ref=Y.useRef(null), slots=hmbUse130IntegratedHeader(ref,name,type,library,collapsed);
  return hmb130IntegratedHeader(slots,h('div',{ref,'data-stock-header':''},
    h('b',null,type),h('div',null,hmb130ConnectionIcon(name,library),...hmb130HeaderItems(type,library,['reset']).map(action=>
      h('button',{key:action,onClick:bundledClick(name,library,()=>window.stockResets++,action)},action)))));
}
function App(){
  const [folded,setFolded]=Y.useState(false),[generation,setGeneration]=Y.useState(0);
  const basketHost=Y.useRef(null);
  Y.useLayoutEffect(()=>{
    const context={ready:true,empty:false,flowName:'fixture-flow',workflowName:'fixture-workflow',epoch:1};
    let activeContext=context;
    const controller=window.__hmbMountShotBasket({host:basketHost.current,context,request:async (action,payload)=>{
      const response=payload.native_view==='poll'&&payload.view_id===closedFixtureView?'closed':flowReady?'ready':'starting';
      const {flowName,workflowName}=activeContext;
      flowRequests.push({action,payload,flowName,workflowName,response});
      return {native_view:response};
    }});
    window.setFixtureFlow=value=>{
      controller.setContext(activeContext={...context,...value});
    };
    window.destroyFixtureFlow=()=>controller.destroy();
    return window.destroyFixtureFlow;
  },[]);
  Y.useLayoutEffect(()=>{
    requestAnimationFrame(()=>{window.firstHeaderCount=document.querySelectorAll('[data-hmb-0130-integrated-header]').length;});
  }, []);
  window.setFolded=setFolded;window.remount=()=>setGeneration(value=>value+1);
  return h(Y.Fragment,null,h('div',{ref:basketHost}),...types.map(type=>
    h('div',{key:type,className:'react-flow__node','data-id':type==='HMBImageBash'?'reset':type},h(Header,{type,name:type==='HMBImageBash'?'reset':type,library:'HMB_GP_Production',collapsed:folded}),
      h(Widget,{type,kind:'measurement'}),!folded&&h('div',{key:generation,'data-visible-wrapper':'',
        style:type==='HMBPromptLibrary'&&generation===0?{opacity:0}:{}},h(Widget,{type,kind:'visible'})))),
    h('div',{className:'react-flow__node','data-id':'HMBImageLoader'},h(Header,{type:'HMBImageLoader',library:'HMB_GP_Production'})),
    h('div',{className:'react-flow__node','data-id':'Standard'},h(Header,{type:'Standard',library:'Elsewhere'})));
}
w.createRoot(document.querySelector('#app')).render(h(App));
const notice=document.createElement('aside');
notice.id='delete-notice';
document.body.append(notice);
const noticeRoot=w.createRoot(notice);
window.showDeleteNotice=error=>noticeRoot.render(h('span',null,hmb130ConnectionError(error)));
const nativeErrors=${assembledParser};
window.showNativeNotice=error=>noticeRoot.render(h('span',null,nativeErrors.parse(error).text));
window.openDeletePlan=plan=>{window.deleteAnswer=hmbNativeConfirmLibraryDeletion(plan);};
`;

const module = [runtime, basketSource, '(()=>{', candidate.slice(helperStart, helperEnd), fixture, popupProbe, '})();'].join('\n');
const browser = await nativeTestPlaywright().chromium.launch({headless:true, executablePath:nativeTestBrowserPath()});
try {
  const page = await browser.newPage({userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Electron/43.0.0'});
  const errors=[];
  page.on('pageerror', error=>{ errors.push(error.message); console.error(error.stack); });
  page.on('console', message=>{ if (message.type()==='error') console.error(message.text()); });
  page.on('requestfailed', request=>console.error(request.failure()?.errorText,request.url()));
  await page.route('**/*', route => {
    const url=new URL(route.request().url());
    if(url.origin!=='http://localhost') return route.abort();
    const dependency=dependencies.get(url.pathname.slice(1));
    if(dependency) return route.fulfill({contentType:'text/javascript',body:dependency});
    return url.pathname==='/fixture.js'
      ? route.fulfill({contentType:'text/javascript',body:module})
      : route.fulfill({contentType:'text/html',body:'<!doctype html><div id="app"></div><script type="module" src="/fixture.js"></script>'});
  });
  await page.goto('http://localhost/');
  if (editor135) {
    await page.waitForFunction(()=>window.firstHeaderCount!==undefined);
    assert.equal(await page.evaluate(()=>window.firstHeaderCount),10, 'All visible ready widgets must have one title on the first frame.');
  }
  await verifyImageDrops(page);
  const notice=page.locator('#delete-notice');
  await page.evaluate(()=>showDeleteNotice({result_details:{result_details:[
    {level:40,message:"Attempted to delete a Node 'gen'. Failed when attempting to delete Connection."}]}}));
  await notice.getByText(/연결을 해제하지 못했습니다/).waitFor({timeout:3000});
  await page.evaluate(()=>showDeleteNotice({result_details:{result_details:[
    {level:40,message:"[HMB_RESET_BUSY] 초기화할 수 없습니다."}]}}));
  await notice.getByText("초기화할 수 없습니다.",{exact:true}).waitFor({timeout:3000});
  await page.evaluate(()=>showNativeNotice({message:{result_details:{result_details:[
    {level:40,message:'[HMB_DELETE] 연결을 확인하세요.'}]}}}));
  await notice.getByText('연결을 확인하세요.',{exact:true}).waitFor({timeout:3000});
  assert.deepEqual(errors,[]);
  console.log('PASS React renders nested deletion and reset failures without editor reload');
  {
    const wire={kind:'wire',source:'Generator A',target:'Viewer',source_port:'video_url',target_port:'video'};
    const binding={kind:'remote',source:'Agent',target:'Generator A',shots:['Shot 3']};
    const plan={nodes:[
      {kind:'seedance',name:'Generator A',shots:['Shot 1','Shot 2'],connections:[
        wire,wire,{...wire,target_port:'reference'},binding]},
      {kind:'seedance',name:'Generator B',shots:['Shot 2'],connections:[binding]},
    ]};
    const ask=data=>page.evaluate(value=>openDeletePlan(value),data);
    const dialog=page.locator('[data-hmb-delete-confirm]');
    const details=dialog.locator('details');
    const summary=details.locator('summary');
    await ask(plan);
    assert.equal(await dialog.getByText(/저장된 영상 파일은 보존됩니다/).count(),1);
    assert.match(await dialog.textContent(),/Shot 1 · Shot 2 외 1개/);
    assert.equal(await summary.textContent(),'연결 3개 해제 · 상세 보기');
    assert.equal(await details.locator('div').count(),0,'Port rows must be lazy');
    await summary.click();
    const list=details.locator(':scope > div');
    await list.waitFor({timeout:3000});
    assert.deepEqual(await list.locator('small').allTextContents(),
      ['video_url → video · video_url → reference','샷 바인딩']);
    assert.match(await list.textContent(),/Shot 1 · Shot 2 · Shot 3/);
    await summary.click();
    await summary.click();
    await list.waitFor({timeout:3000});
    assert.equal(await list.locator('small').count(),2,'Reopening must not duplicate ports');
    await dialog.locator('[data-delete-cancel]').click();
    assert.equal(await page.evaluate(()=>deleteAnswer),false);
    assert.equal(await dialog.count(),0);
    await ask(plan);
    await dialog.locator('[data-delete-accept]').click();
    assert.equal(await page.evaluate(()=>deleteAnswer),true);
    assert.equal(await dialog.count(),0);
    await ask({nodes:[{kind:'seedance',name:'Unlinked'}]});
    assert.equal(await details.count(),0);
    assert.match(await dialog.textContent(),/해제할 연결 없음/);
    await page.keyboard.press('Escape');
    assert.equal(await page.evaluate(()=>deleteAnswer),false);
    assert.equal(await dialog.count(),0);
    assert.deepEqual(errors,[]);
    console.log('PASS deletion dialog groups links, lazily lists ports, cancels and confirms');
  }
  if (editor135) {
    const error = page.locator('#error-probe');
    const raw = 'FN AI Broker did not respond. [HMB_NETWORK_FAILURE] Request ID: abc-123';
    await page.evaluate(text=>errorProbe('HMB_GP_Production',text),raw);
    await error.getByRole('button',{name:'오류',exact:true}).click();
    assert.match(await error.textContent(),/서버 응답.*HMB_NETWORK_FAILURE.*abc-123.*상세 정보.*제공사 응답.*Unchanged response/s);
    await error.getByRole('button',{name:'오류 원문 복사'}).click();
    assert.equal(await page.evaluate(()=>copied),raw);
    for (const [text,hint] of [['입력 파일을 확인하세요.','입력 파일을 확인하세요.'],
      ['HTTP 429','요청 한도'],['Permission denied','접근 권한'],['Node failed.','오류 원문 복사 버튼']]) {
      await page.evaluate(text=>errorProbe('HMB_GP_Production',text),text);
      await error.getByText(hint,{exact:false}).first().waitFor();
      await error.getByRole('button',{name:'오류 원문 복사'}).click();
      assert.equal(await page.evaluate(()=>copied),text);
    }
    await page.evaluate(()=>errorProbe('HMB_GP_Production',{result_details:{result_details:[
      {level:40,message:'삭제할 연결을 확인하세요.'}]}}));
    await error.getByText('삭제할 연결을 확인하세요.',{exact:false}).first().waitFor({timeout:3000});
    await error.getByRole('button',{name:'오류 원문 복사'}).click();
    assert.equal(await page.evaluate(()=>copied),'삭제할 연결을 확인하세요.');
    assert.deepEqual(errors,[]);
    await page.evaluate(text=>errorProbe('Elsewhere',text),raw);
    await error.getByRole('button',{name:'Error',exact:true}).click();
    assert.ok((await error.textContent()).includes(raw));
    assert.equal(await error.getByRole('button',{name:'Copy full error'}).count(),1);
    await page.evaluate(()=>endErrorProbe());
    console.log('PASS HMB-only Korean error popover, preserved IDs, raw clipboard, provider response and foreign owner');
  }
  await page.waitForFunction(()=>document.querySelectorAll('[data-hmb-0130-integrated-header]').length===10);
  const delayed = page.locator('[data-id="HMBPromptLibrary"]');
  assert.equal(await delayed.locator('[data-stock-header]:visible').count(),1);
  const firstVisible = await delayed.locator('[data-visible-wrapper]').evaluate(async wrapper=>{
    const node=wrapper.closest('.react-flow__node');
    wrapper.style.opacity='1';
    // Sample the first frame. Waiting until the portal eventually appears
    // misses a fallback title and a full-row jump during cold restore.
    return new Promise(resolve=>requestAnimationFrame(()=>{
      resolve([node.querySelector('[data-stock-header]').getClientRects().length,
        wrapper.querySelector('[data-kind="visible"]').dataset.mode,
        node.querySelector('[data-kind="measurement"]').querySelector('[data-hmb-native-identity]').childElementCount]);
    }));
  });
  if (editor135) assert.deepEqual(firstVisible,[0,'integrated',0]);
  try {
    await page.waitForFunction(()=>document.querySelectorAll('[data-hmb-0130-integrated-header]').length===11, undefined, {timeout:5000});
  } catch (error) {
    console.error(await page.locator('#app').evaluate(node=>node.innerHTML.slice(0,3000)));
    throw error;
  }
  const flowIcons = '[data-hmb-flow-map-button]';
  assert.equal(await page.locator(`[data-kind="measurement"] ${flowIcons}`).count(),0);
  assert.equal(await page.locator('[data-stock-header]:visible').count(),2);
  // Probe the layout read in hmb130ReadHeaderSlots on both the hidden
  // measurement widget and the visible one. Move the nodes over separate
  // frames so coalescing a burst into one discovery cannot mask regressions.
  const headerMotion = await page.evaluate(async () => {
    const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
    const settle = async () => { await frame(); await frame(); await frame(); };
    await settle();
    const nodes = [...document.querySelectorAll('[data-hmb-0130-integrated-header]')];
    const styles = nodes.map(node => node.style.cssText);
    const widgets = nodes.flatMap(node => [...node.querySelectorAll('[data-hmb-color-lut-widget]')]);
    const measured = new Set();
    let reads = 0;
    for (const widget of widgets) {
      const original = widget.getClientRects;
      widget.getClientRects = function () {
        reads++;
        measured.add(this.closest('.react-flow__node'));
        return original.call(this);
      };
    }
    try {
      for (let step = 1; step <= 8; step++) {
        for (const node of nodes) node.style.transform = `translate(${step * 9}px, ${step * 4}px)`;
        await frame();
      }
      await settle();
      const transformReads = reads;
      const retained = widgets.every(widget => widget.isConnected);
      // A visibility change must still trigger discovery even without a
      // resize. A real size change must still reach the ResizeObserver.
      measured.clear();
      for (const node of nodes) node.style.opacity = '0.95';
      await settle();
      const visibilityNodes = measured.size;
      measured.clear();
      for (const node of nodes) node.style.width = '1873px';
      await settle();
      return {transformReads, retained, visibilityNodes, resizedNodes:measured.size};
    } finally {
      for (const widget of widgets) delete widget.getClientRects;
      nodes.forEach((node, index) => { node.style.cssText = styles[index]; });
      await settle();
    }
  });
  assert.deepEqual(headerMotion, {transformReads:0, retained:true, visibilityNodes:11, resizedNodes:11});
  if (editor135) {
    const shots = await page.evaluate(async () => {
      const node = document.querySelector('[data-id="HMBSeedanceGeneration"]');
      const widget = node.querySelector('[data-kind="visible"]');
      const row = widget.closest('[data-visible-wrapper]');
      const widgets = [...node.querySelectorAll('[data-kind]')];
      const saved = [widget.style.cssText, row.style.cssText];
      const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
      function switchShot(index) {
        const height = (64 + 42 * index) + 'px';
        row.style.setProperty('--hmb-generator-head-height', height);
        for (const name of ['height','min-height','max-height','flex','flex-basis']) {
          widget.style.setProperty(name, name === 'flex' ? '0 0 ' + height : height, 'important');
        }
      }
      let reads = 0;
      try {
        row.setAttribute('data-hmb-generator-head','');
        switchShot(0);
        await frame(); await frame();
        for (const target of widgets) {
          const rects = target.getClientRects;
          target.getClientRects = function () { reads++; return rects.call(this); };
        }
        for (let i=0; i<20; ++i) {
          switchShot(1 + i % 5);
          await frame();
        }
        const shotReads = reads;
        // A shot update in the same batch as any unrelated style change
        // must not mask that change. Include the row as well as the widget.
        const missed = [];
        for (const target of [widget, row]) {
          for (const [name,value] of [['opacity','0.95'],['display','grid'],['visibility','visible'],
              ['content-visibility','visible'],['--other','x'],['height','300px']]) {
            reads = 0;
            switchShot(1);
            target.style.setProperty(name,value,'important');
            await frame();
            if (!reads) missed.push([target === widget ? 'widget' : 'row', name]);
            target.style.removeProperty(name);
            switchShot(5);
            await frame();
          }
        }
        return {shotReads,missed,mode:widget.dataset.mode};
      } finally {
        for (const target of widgets) delete target.getClientRects;
        row.removeAttribute('data-hmb-generator-head');
        [widget.style.cssText, row.style.cssText] = saved;
        await frame(); await frame();
      }
    });
    assert.deepEqual(shots,{shotReads:0, missed:[], mode:'integrated'});
    console.log('PASS 20 generator shot height changes skip header measurements, all 12 mixed batches rediscover');
    const paints=await page.evaluate(async()=>{
      const row=document.createElement('div');
      row.className="transition-all";row.dataset.parameterName='HMB_UI_STATE';
      row.style.transition="all .3s";row.style.height='50px';
      document.querySelector('[data-id="HMBPromptLibrary"]').append(row);
      const transition=getComputedStyle(row).transitionProperty;
      row.style.height='90px';
      const height=row.offsetHeight;
      document.querySelector('[data-id="Standard"]').append(row);
      const other=getComputedStyle(row).transitionProperty;
      row.remove();
      return {height,transition,other};
    });
    assert.equal(paints.height,90);
    assert.match(paints.transition,/background-color/);
    assert.doesNotMatch(paints.transition,/all|height|width|opacity/);
    assert.equal(paints.other,'all');
    console.log('PASS first visible frame uses only the live header and restores row geometry immediately');
  }
  console.log('PASS 11 integrated headers skip transform-only measurements and rediscover on visibility and size changes');
  // The Editor can recycle the slot elements in place. The header must
  // return to the native surface while the slot contract is incomplete.
  const promptIdentity=delayed.locator('[data-kind="visible"] [data-hmb-native-identity]');
  await promptIdentity.evaluate(slot=>slot.removeAttribute('data-hmb-native-identity'));
  await delayed.locator('[data-stock-header]:visible').waitFor({timeout:2500});
  await delayed.locator('[data-kind="visible"] header > span').first().evaluate(slot=>slot.setAttribute('data-hmb-native-identity',''));
  await delayed.locator('[data-kind="visible"]').locator(flowIcons).waitFor();
  assert.equal(await delayed.locator('[data-stock-header]:visible').count(),0);
  const agent=page.locator('[data-id="HMBAgentLibrary"]');
  const flowIcon = node => node.getByRole('button',{name:'HMB Flow 연결 지도 열기',exact:true});
  const opens=()=>page.evaluate(()=>flowRequests.filter((row,index,rows)=>row.payload.native_view==='open'
    && rows.findIndex(prior=>prior.payload.native_view==='open'&&prior.payload.view_id===row.payload.view_id)===index));
  const openCalls=id=>page.evaluate(viewId=>flowRequests.filter(row=>row.payload.native_view==='open'
    && row.payload.view_id===viewId).length,id);
  const headerIcons=page.locator('[data-kind="visible"]').getByRole('button',{name:'HMB Flow 연결 지도 열기',exact:true});
  assert.equal(await headerIcons.count(),11);
  assert.equal(await page.getByRole('button',{name:'HMB Flow',exact:true}).count(),0);
  assert.equal(await page.locator('[data-id="Standard"]').locator(flowIcons).count(),0);
  assert.deepEqual(await page.evaluate(()=>flowRequests),[],'Headers do not poll the map before opening it');
  const icon=await flowIcon(agent).evaluate(button=>{
    const {width,height}=button.getBoundingClientRect();
    const paths=[...button.querySelectorAll('svg path')].map(path=>path.getAttribute('d'));
    return {width,height,paths};
  });
  assert.deepEqual({width:icon.width,height:icon.height},{width:24,height:24},'The previous compact header slot is reused');
  assert.deepEqual(icon.paths,[
    'M10 13a5 5 0 0 0 7.1 0l3-3a5 5 0 0 0-7.1-7.1l-1.7 1.7',
    'M14 11a5 5 0 0 0-7.1 0l-3 3a5 5 0 0 0 7.1 7.1l1.7-1.7',
  ],'The chain glyph keeps both original paths');
  await page.evaluate(()=>{
    window.flowButtonPulses=[];
    window.flowButtonDispatches=0;
    const originalOpen=window.__hmbOpenFlowMap;
    window.__hmbOpenFlowMap=(...args)=>{
      window.flowButtonDispatches+=1;
      return originalOpen(...args);
    };
    const originalAnimate=Element.prototype.animate;
    Element.prototype.animate=function(...args){
      const animation=originalAnimate.apply(this,args);
      if(this.matches('[data-hmb-flow-map-button]')) flowButtonPulses.push({button:this,animation});
      return animation;
    };
  });
  const feedbackId='hmb-flow-button-feedback';
  const feedbackCount=button=>button.evaluate(node=>flowButtonPulses.filter(row=>row.button===node).length);
  const dispatchCount=()=>page.evaluate(()=>flowButtonDispatches);
  const feedback=async (button,activate)=>{
    const [before,dispatches]=await Promise.all([feedbackCount(button),dispatchCount()]);
    await activate();
    assert.equal(await dispatchCount(),dispatches+1,'One physical activation dispatches Flow once');
    const pulse=await button.evaluate(node=>{
      const {animation}=flowButtonPulses.findLast(row=>row.button===node)??{};
      return animation && {
        id:animation.id, duration:animation.effect.getTiming().duration,
        visualFrames:animation.effect.getKeyframes().map(frame=>[frame.backgroundColor,frame.boxShadow]),
      };
    });
    assert.equal(await feedbackCount(button),before+1,'Each activation starts one feedback pulse');
    assert.equal(pulse?.id,feedbackId);
    assert.ok(pulse.duration>=120 && pulse.duration<=300,'Quick feedback remains perceptible and short');
    assert.ok(new Set(pulse.visualFrames.map(frame=>JSON.stringify(frame))).size>1,'The pulse changes the visual styling');
    return pulse.duration;
  };
  const background=button=>button.evaluate(node=>getComputedStyle(node).backgroundColor);
  const waitForFeedbackEnd=async button=>{
    await page.waitForFunction(({node,id})=>!node.getAnimations().some(animation=>animation.id===id),
      {node:await button.elementHandle(),id:feedbackId},{timeout:1500});
    assert.equal(await button.getAttribute('data-hmb-flow-key-pressed'),null);
  };
  const pointerIcon=flowIcon(agent), keyboardIcon=flowIcon(delayed);
  await pointerIcon.hover();
  const hoverBackground=await background(pointerIcon);
  await page.mouse.down();
  await page.waitForFunction(({node,previous})=>node.matches(':active') && getComputedStyle(node).backgroundColor!==previous,
    {node:await pointerIcon.elementHandle(),previous:hoverBackground},{timeout:1500});
  assert.equal(await dispatchCount(),0,'Pointer down paints now and never launches a viewer');
  assert.equal((await opens()).length,0);
  const pulseDuration=await feedback(pointerIcon,()=>page.mouse.up());
  await page.waitForFunction(()=>flowRequests.some(row=>row.payload.native_view==='open'));
  const [firstOpen] = await opens();
  assert.equal(firstOpen.action,'flow_map');
  assert.match(firstOpen.payload.view_id,/^[0-9a-f-]{36}$/i);
  await waitForFeedbackEnd(pointerIcon);
  assert.equal(await background(pointerIcon),hoverBackground,'The pointer styling restores after the pulse');
  await keyboardIcon.focus();
  await feedback(keyboardIcon,()=>page.keyboard.down('Enter'));
  const firstEnter=await dispatchCount();
  await page.keyboard.down('Enter');
  await page.keyboard.up('Enter');
  assert.equal(await dispatchCount(),firstEnter,'Holding Enter cannot dispatch repeated opens');
  assert.equal((await opens()).length,1,'Another header reuses the starting viewer');
  await waitForFeedbackEnd(keyboardIcon);
  await keyboardIcon.focus();
  const restingBackground=await background(keyboardIcon);
  const beforeSpace=await dispatchCount();
  await page.keyboard.down('Space');
  assert.notEqual(await keyboardIcon.getAttribute('data-hmb-flow-key-pressed'),null);
  await page.waitForFunction(({node,previous})=>getComputedStyle(node).backgroundColor!==previous,
    {node:await keyboardIcon.elementHandle(),previous:restingBackground},{timeout:1500});
  assert.equal(await dispatchCount(),beforeSpace,'Space press shows feedback before activating on release');
  await feedback(keyboardIcon,()=>page.keyboard.up('Space'));
  await waitForFeedbackEnd(keyboardIcon);
  await page.keyboard.down('Space');
  await pointerIcon.focus();
  assert.equal(await keyboardIcon.getAttribute('data-hmb-flow-key-pressed'),null,'Blur clears a held keyboard press');
  await page.keyboard.up('Space');
  assert.equal(await dispatchCount(),beforeSpace+1,'A blurred hold does not launch Flow');
  await page.evaluate(()=>{flowReady=true;});
  await page.waitForFunction(id=>flowRequests.some(row=>row.payload.view_id===id&&row.response==='ready'),firstOpen.payload.view_id);
  const beforeReveal=await openCalls(firstOpen.payload.view_id);
  await feedback(pointerIcon,()=>pointerIcon.click());
  assert.equal(await openCalls(firstOpen.payload.view_id),beforeReveal+1,'Revealing the ready window uses its existing ID');
  await waitForFeedbackEnd(pointerIcon);
  await page.waitForFunction(id=>flowRequests.some(row=>row.payload.native_view==='poll'&&row.payload.view_id===id),firstOpen.payload.view_id);
  assert.equal((await opens()).length,1,'A second node reuses the active Flow');
  assert.equal(await page.locator('[data-hmb-connection-manager]').count(),0);
  assert.equal(await page.getByRole('button',{name:'연결 해제',exact:true}).count(),0);
  assert.equal(await page.getByRole('button',{name:'다시 연결',exact:true}).count(),0);
  assert.deepEqual(await page.evaluate(()=>requests),[],'The Flow icon only reads Flow state');
  await page.evaluate(()=>setFixtureFlow({flowName:'abandoned-flow',ready:false,epoch:2}));
  await page.waitForFunction(id=>flowRequests.some(row=>row.payload.native_view==='close'&&row.payload.view_id===id),firstOpen.payload.view_id);
  await feedback(pointerIcon,()=>pointerIcon.click());
  await page.evaluate(()=>setFixtureFlow({flowName:'unrelated-flow',epoch:3}));
  assert.equal((await opens()).length,1,'A queued open is discarded when another workflow becomes active');
  // Both clicks occur before the restored saved workflow is ready. The one
  // pending intent should be fulfilled as soon as the same scope is ready.
  await page.evaluate(()=>setFixtureFlow({flowName:'other-flow',ready:false,epoch:4}));
  await feedback(pointerIcon,()=>pointerIcon.click());
  await feedback(keyboardIcon,()=>keyboardIcon.click());
  assert.equal((await opens()).length,1,'During restore only a pending open is recorded');
  await page.evaluate(()=>setFixtureFlow({flowName:'other-flow',epoch:4}));
  await page.waitForFunction(()=>flowRequests.some(row=>row.flowName==='other-flow'&&row.payload.native_view==='open'));
  const [, secondOpen] = await opens();
  assert.notEqual(secondOpen.payload.view_id,firstOpen.payload.view_id);
  assert.deepEqual([secondOpen.workflowName,secondOpen.flowName],['fixture-workflow','other-flow']);
  assert.equal(await openCalls(secondOpen.payload.view_id),1,'Ready opens the queued viewer exactly once');
  await feedback(keyboardIcon,()=>keyboardIcon.click());
  assert.equal(await openCalls(secondOpen.payload.view_id),2,'The next click explicitly reveals the same ready viewer');
  assert.equal((await opens()).length,2,'A reopened saved workflow reuses the new viewer');
  const acknowledgeClosed = async id=>{
    await page.evaluate(viewId=>{closedFixtureView=viewId;},id);
    await page.waitForFunction(viewId=>flowRequests.some(row=>row.payload.view_id===viewId&&row.response==='closed'),id);
  };
  await acknowledgeClosed(secondOpen.payload.view_id);

  const nodeTypes=await headerIcons.evaluateAll(buttons=>buttons.map(button=>({
    type:button.closest('[data-hmb-native-node-type]').dataset.hmbNativeNodeType,
    nodeName:button.dataset.hmbFlowMapButton,
  })));
  const perLibrary=[];
  const openedViews=new Set([firstOpen.payload.view_id,secondOpen.payload.view_id]);
  for (const {type,nodeName} of nodeTypes) {
    const header=page.locator(`[data-kind="visible"][data-hmb-native-node-type="${type}"]`);
    const button=flowIcon(header);
    const label=await button.getAttribute('aria-label');
    assert.equal(label,'HMB Flow 연결 지도 열기');
    const before=(await opens()).length;
    await feedback(button,()=>button.click());
    assert.equal((await opens()).length,before+1);
    const opened=(await opens()).at(-1);
    assert.equal(opened.action,'flow_map');
    assert.deepEqual([opened.workflowName,opened.flowName],['fixture-workflow','other-flow']);
    const view=opened.payload.view_id;
    assert.ok(!openedViews.has(view),'Independent click opens a new view after the previous one closes');
    openedViews.add(view);
    assert.equal(await page.locator('[data-hmb-connection-manager]').count(),0);
    assert.equal(await page.getByRole('button',{name:'연결 해제',exact:true}).count(),0);
    assert.equal(await page.getByRole('button',{name:'다시 연결',exact:true}).count(),0);
    await acknowledgeClosed(view);
    perLibrary.push({type,node_name:nodeName,accessible_label:label,workflow_name:opened.workflowName,
      flow_name:opened.flowName,request:opened.action,viewer_id:view,closed_before_next:true,legacy_modal:0,feedback:true});
  }
  assert.equal(new Set(perLibrary.map(row=>row.type)).size,11);
  assert.deepEqual(await page.evaluate(()=>requests),[],'Each icon opens a view without querying or changing the old link panel');
  await flowIcon(agent).click();
  const lastOpen=(await opens()).at(-1);
  assert.equal((await opens()).length,14);
  await page.evaluate(()=>destroyFixtureFlow());
  await page.waitForFunction(id=>flowRequests.some(row=>row.payload.native_view==='close'&&row.payload.view_id===id),lastOpen.payload.view_id);
  await flowIcon(agent).click();
  assert.equal((await opens()).length,14,'A destroyed canvas cannot open another viewer');
  await agent.getByRole('button',{name:'reset',exact:true}).click();
  await page.waitForFunction(()=>requests.some(row=>row.payload.operation==='recover'));
  const ops=await page.evaluate(()=>requests.filter(row=>row.type==='HMBManageNodeConnectionsRequest').map(row=>row.payload.operation));
  assert.deepEqual(ops,['recover']);
  assert.equal(await page.evaluate(()=>requests.find(row=>row.payload.operation==='recover').payload.node_name),'HMBAgentLibrary');
  await page.evaluate(()=>{
    for(const id of ['HMBPromptLibrary','reset']){
      [...document.querySelectorAll('[data-id="'+id+'"] [data-kind="visible"] button')].find(button=>button.textContent==='reset').click();
    }
    window.stockResets=0;
  });
  await page.waitForFunction(()=>requests.filter(row=>row.payload.operation==='recover').length===3);
  assert.deepEqual((await page.evaluate(()=>requests.filter(row=>row.payload.operation==='recover').map(row=>row.payload.node_name))).sort(),
    ['HMBAgentLibrary','HMBPromptLibrary','reset']);
  const otherOwners=await page.evaluate(()=>{
    const owners=[];
    for(const node of document.querySelectorAll('.react-flow__node[data-id]')){
      if(['HMBAgentLibrary','HMBPromptLibrary','reset','Standard'].includes(node.dataset.id))continue;
      const selector=node.dataset.id==='HMBImageLoader'?'[data-stock-header] button':'[data-kind="visible"] button';
      [...node.querySelectorAll(selector)].find(button=>button.textContent==='reset').click();
      owners.push(node.dataset.id);
    }
    return owners;
  });
  assert.equal(otherOwners.length,9);
  await page.waitForFunction(()=>requests.filter(row=>row.payload.operation==='recover').length===12);
  assert.deepEqual((await page.evaluate(()=>requests.filter(row=>row.payload.operation==='recover').slice(3).map(row=>row.payload.node_name))).sort(),
    otherOwners.sort());
  await page.locator('[data-id="Standard"]').getByRole('button',{name:'reset',exact:true}).click();
  assert.equal(await page.evaluate(()=>stockResets),1);
  assert.ok(await page.evaluate(()=>resetToasts.some(
    toast=>toast.level==='success'&&toast.title.includes('작업을 유지')&&toast.options.style.color==='#4ade80')));
  const gen = page.locator('[data-id="HMBSeedanceGeneration"] [data-kind="visible"]');
  await gen.evaluate(root=>{
    const select=document.createElement('select');
    select.className='hmb-seedance-shot__select';
    select.add(new Option('Only','__hmb_shot_only__'));
    select.add(new Option('Unbound Shot','unbound-shot'));
    select.showPicker=()=>{window.shotChoices=Array.from(select.options, option=>option.value);};
    root.append(select);
  });
  await gen.getByRole('button',{name:'reset',exact:true}).click();
  assert.equal(await page.evaluate(()=>window.shotChoices),undefined);
  assert.equal(await page.evaluate(()=>requests.filter(row=>row.payload.operation==='recover').length),13);
  await page.evaluate(()=>{resetNodes.get("HMBSeedanceGeneration").detached=true;});
  await gen.getByRole('button',{name:'reset',exact:true}).click();
  assert.equal(await page.evaluate(()=>resetNodes.get("HMBSeedanceGeneration").detached),true);
  assert.equal(await page.evaluate(()=>requests.filter(row=>row.payload.operation==='recover').length),14);
  await gen.evaluate(root=>root.querySelector('[data-hmb-flow-map-button]').removeAttribute('data-hmb-flow-map-button'));
  await gen.getByRole('button',{name:'reset',exact:true}).click();
  assert.equal(await page.evaluate(()=>requests.filter(row=>row.payload.operation==='recover').length),15);
  assert.equal(await page.evaluate(()=>stockResets),1,'Only Standard may call native reset');
  const sound=page.locator('[data-id="HMBSoundLibrary"] [data-kind="visible"]');
  const requestSound=()=>sound.evaluate(container=>{
    window.soundReplies??=0;
    container.dispatchEvent(new CustomEvent('hmb-sound-read-snapshot',{detail:{
      expectedStreamId:'sound-fixture-stream',receive:()=>window.soundReplies++,
    }}));
  });
  await requestSound();
  assert.equal(await page.evaluate(()=>soundReads.length),0,'No read before the editor canvas has a scope');
  const scope={workflow_name:'saved-fixture',flow_name:'fixture-flow'};
  await page.evaluate(value=>{soundScope=value;},scope);
  for(let attempt=0;attempt<2;attempt++){
    await requestSound();
    await page.evaluate(()=>soundReads.shift()(true));
  }
  assert.equal(await page.evaluate(()=>soundReplies),0,'Pending reads cannot replace the Sound UI');
  await requestSound();
  await page.evaluate(()=>soundReads.shift()());
  await page.waitForFunction(()=>soundReplies===1);
  assert.deepEqual(await page.evaluate(()=>requests.findLast(row=>row.type==='HMBGetSoundUISnapshotRequest').payload),
    {...scope,node_name:'HMBSoundLibrary',expected_stream_id:'sound-fixture-stream'});
  await requestSound();
  await page.evaluate(()=>{soundScope={...soundScope,flow_name:'another-flow'};soundReads.shift()();});
  assert.equal(await page.evaluate(()=>soundReplies),1,'Retired flow cannot restore Sound UI');
  await requestSound();
  await page.evaluate(()=>{soundSession='new-session';soundReads.shift()();});
  assert.equal(await page.evaluate(()=>soundReplies),1,'Retired session cannot restore Sound UI');
  assert.equal(await page.locator('[data-id="HMBImageAssetLibrary"]').getByRole('button',{name:'run',exact:true}).count(),0);
  await page.evaluate(()=>remount());
  await page.waitForFunction(selector=>document.querySelectorAll(`[data-kind="visible"][data-mode="integrated"] ${selector}`).length===11,flowIcons);
  await page.evaluate(()=>setFolded(true));
  await page.waitForFunction(()=>!document.querySelector('[data-hmb-0130-integrated-header]'));
  assert.equal(await page.locator('[data-stock-header]:visible').count(),13);
  await page.evaluate(()=>setFolded(false));
  await page.waitForFunction(()=>document.querySelectorAll('[data-hmb-0130-integrated-header]').length===11);
  assert.equal(await page.locator(`${flowIcons}[data-hmb-flow-key-pressed]`).count(),0);
  assert.ok(await headerIcons.evaluateAll(buttons=>buttons.every(button=>
    button.offsetWidth===24&&button.offsetHeight===24&&!button.getAnimations().some(animation=>animation.id==='hmb-flow-button-feedback'))));
  assert.deepEqual(errors,[]);
  if (process.env.HMB_LIFECYCLE_REPORT_DIR) {
    fs.mkdirSync(process.env.HMB_LIFECYCLE_REPORT_DIR, {recursive:true});
    fs.writeFileSync(path.join(process.env.HMB_LIFECYCLE_REPORT_DIR,'header-0130.json'), JSON.stringify({
      passed:true, editor_source_sha256:editorSourceHash, header_sha256:sha(candidateBytes),
      integrated_headers:await page.locator('[data-hmb-0130-integrated-header]').count(),flow_entry:'existing node-header chain icon',
      header_motion:headerMotion,
      native_flow_open_requests:(await opens()).length,flow_icon:icon,
      flow_button_feedback:{pulse_ms:pulseDuration,pointer_hold:true,quick_click:true,enter_space:true,blur_cancel:true,
        enter_auto_repeat_blocked:true,single_dispatch:true,returns_to_idle:true,reveals_existing_ready_view:true,
        queued_open_coalesces_on_saved_restore:true,queued_open_drops_on_workflow_switch:true},
      independently_clicked_libraries:perLibrary,
      image_reference_rows:{ordered_labels:true,legacy_ids_preserved:true,stock_labels_preserved:true},
    }, null, 2)+'\n');
  }
  console.log('12 HMB headers, delayed visibility, remount/fold, Flow icon, native-view lifecycle and safe recovery: PASS');
} finally { await browser.close(); }
