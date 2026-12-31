// Exercise the reviewed editor's actual XYFlow drag controller, without
// opening a user workflow, using the network or synthesizing release moves.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {nativeTestBrowserPath, nativeTestPlaywright} from './_hmb_native_editor_fixture.mjs';

const stockPath = process.env.HMB_STOCK_EDITOR_0130_SOURCE;
const stock = fs.readFileSync(stockPath);
const overlay = fs.readFileSync(process.env.HMB_HEADER_0130_CANDIDATE, 'utf8');
const hash = data => createHash('sha256').update(data).digest('hex');
// Minified names belong to the exact official editor bundle. Selecting them
// by the supplied SDK alone could exercise unrelated XYFlow functions.
const reviewed = {
  '0d0dd0eb02ca48cc097a401338fabd6f9308e97342c298aacae1d808593a012a': {
    sdk:'0.110.0', desktop:'0.34.0', resizer:'Nre', start:'yre', move:'bre', end:'xre',
    renderer:'ao', root:'JZn', jsx:'Z', app:'qZn',
    guide:'Kbe', afterGuide:'Jbe', guideArgs:['X','Y','Z','Qm','Jm','Gbe','Wbe'],
  },
  '4aea7c639833fbaa7ce14447ae9b94ac8ace6f585b59416a969332971f950ab3': {
    sdk:'0.111.0', desktop:'0.35.0', resizer:'Qu', start:'zu', move:'Bu', end:'Vu',
    renderer:'C', root:'_1r', jsx:'Y', app:'g1r',
    guide:'VLe', afterGuide:'K7', guideArgs:['S','x','Y','Ld','Md','BLe','zLe'],
  },
}[hash(stock)];
assert.ok(reviewed, 'Unreviewed stock editor bundle');
const sdk = process.env.HMB_REVIEWED_SDK_VERSION;
if (sdk !== undefined) assert.equal(sdk, reviewed.sdk, 'Unreviewed SDK and editor combination');
const {desktop:profile,resizer,start,move,end,renderer,root,jsx,app,guide,afterGuide,guideArgs} = reviewed;
const boot = `(0,${renderer}.createRoot)(${root}).render((0,${jsx}.jsx)(${app},{}));`;
assert.ok(overlay.includes(boot) && overlay.includes('hmbResize.preview(O,k,E,D,hmbCommit)'));
const instrumented = overlay.replace(boot, `
  window.resizeTest={make:${resizer},owners:hmb130ResizeNodes,floor:hmb130ResizeFloor,bind:hmb130BindResizeFloor,
    start:${start},move:${move},end:${end}};
  function HmbMotionTest() {
    const motion=hmbUseViewportMotion("data-viewport-moving");
    window.resizeTest.motion=motion;
    return ${jsx}.jsx("div",{ref:motion.ref,children:${jsx}.jsx("div",{className:"react-flow__viewport"})});
  }
  (0,${renderer}.createRoot)(${root}).render(${jsx}.jsx(HmbMotionTest,{}));
`);
const origin = 'https://resize.invalid';
const errors = [];
const browser = await nativeTestPlaywright().chromium.launch({
  headless:true, executablePath:nativeTestBrowserPath(), args:['--mute-audio','--autoplay-policy=no-user-gesture-required'],
});
// Run the reviewed draw effect with deterministic dimensions, preserving
// its memo caches. Use actual browser devicePixelRatio and canvas pixels.
function guideSource(bundle) {
  const start = bundle.indexOf('function '+guide+'('), end = bundle.indexOf('var '+afterGuide+'=', start);
  assert.ok(start > 0 && end > start);
  return bundle.slice(start,end);
}
async function checkGuides(dpr) {
  const page = await browser.newPage({deviceScaleFactor:dpr,serviceWorkers:'block'});
  try {
    const result = await page.evaluate(([stock,overlay,guide,guideArgs]) => {
      const state = {width:255,height:143,transform:[2,3,0.85]};
      function fixture(source) {
        const canvas = document.createElement('canvas');
        document.body.append(canvas);
        const writes = {width:0,height:0}, cache = {};
        for (const key of ['width','height']) {
          const prop = Object.getOwnPropertyDescriptor(HTMLCanvasElement.prototype,key);
          Object.defineProperty(canvas,key,{get:prop.get,set(value) {
            writes[key]++;
            prop.set.call(this,value);
          }});
        }
        let previous;
        const show = new Function(...guideArgs,source+';return '+guide)(
          {c:n=>cache[n]??=Array(n).fill(Symbol.for('react.memo_cache_sentinel'))},
          {useRef:()=>({current:canvas}),useEffect:(draw,deps)=>{
            if (!previous || deps.some((value,i)=>value!==previous[i])) draw();
            previous = deps;
          }},
          {jsx:(type,props)=>({type,props})},()=>state,()=>null,null,{});
        return {canvas,writes,render(props) {
          const child = show(props);
          if (child) child.type(child.props);
          return Boolean(child);
        }};
      }
      const reference = fixture(stock), updated = fixture(overlay);
      let frames = 0;
      function check(horizontal,vertical,color,hmbKeep=true) {
        for (const sample of [reference,updated]) {
          sample.canvas.style.setProperty('--helper-line',color);
          if (!sample.render({horizontal,vertical,hmbKeep})) throw Error('Missing visible guide');
        }
        // Repeated getImageData calls can switch only one canvas to a CPU
        // context after hiding it, changing antialias rounding. Compare
        // the browser's lossless PNGs without changing the draw backend.
        const a = reference.canvas.toDataURL(), b = updated.canvas.toDataURL();
        if (!a.startsWith('data:image/png;base64,') || a !== b)
          throw Error('Guide pixels differ at DPR '+devicePixelRatio+' frame '+frames);
        frames++;
      }
      const counts = (width,height) => {
        if (updated.writes.width!==width || updated.writes.height!==height)
          throw Error('Unexpected guide writes '+JSON.stringify(updated.writes)+' frame '+frames);
      };
      check(21,47,'#12abcf');
      check(26,null,'invalid-colour');
      state.transform = [8.5,2.25,1.25];
      check(null,34,'');
      counts(1,1);
      state.width+=20;
      check(17,43,'#172838');
      counts(2,1);
      state.height+=10;
      check(17,43,'#172838');
      counts(2,2);
      updated.render({hmbKeep:true});
      if (updated.canvas.width || updated.canvas.height) throw Error('Hidden canvas retained its bitmap');
      counts(3,3);
      check(23,41,'#172838');
      counts(4,4);
      check(23,41,'#172838',false);
      check(27,41,'#172838',false);
      counts(6,6);
      check(27,41,'#172838');
      counts(6,6);
      if (updated.render({hmbKeep:false})) throw Error('Stock guide should unmount');
      return {frames,dpr:devicePixelRatio};
    },[guideSource(stock.toString('utf8')),guideSource(overlay),guide,guideArgs]);
    assert.deepEqual(result,{frames:9,dpr});
    console.log('PASS guide pixel equality, canvas writes, resize and visibility at DPR '+dpr);
  } finally {
    await page.close();
  }
}
try {
  for (const dpr of [1,1.25,2]) await checkGuides(dpr);
  const page = await browser.newPage({viewport:{width:1600,height:1100},serviceWorkers:'block',hasTouch:true});
  page.on('pageerror', error => errors.push(String(error)));
  page.setDefaultTimeout(7500);
  await page.routeWebSocket('**/*', socket => socket.close());
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) return route.abort();
    if (url.pathname === '/') return route.fulfill({contentType:'text/html',
      body:'<!doctype html><div id="root"></div><script type="module" src="/assets/index.js"></script>'});
    if (url.pathname === '/assets/index.js') return route.fulfill({contentType:'application/javascript',body:instrumented});
    if (!/^\/assets\/[\w.-]+\.js$/.test(url.pathname)) return route.abort();
    const file = path.join(path.dirname(stockPath),path.basename(url.pathname));
    return fs.existsSync(file) ? route.fulfill({contentType:'application/javascript',path:file}) : route.abort();
  });
  await page.goto(origin);
  assert.deepEqual(errors,[]);
  await page.waitForFunction(() => window.resizeTest?.motion?.ref.current);
  // The reviewed XYFlow controller defers its end callback by 0 or 150ms.
  // A previous wheel or fit can finish after the user starts another gesture.
  await page.evaluate(async () => {
    const {motion,start,move,end} = window.resizeTest;
    const root = motion.ref.current, canvas = root.firstElementChild;
    const check = (moving, detail, stage) => {
      if (root.hasAttribute('data-viewport-moving') !== moving || canvas.hasAttribute('data-hmb-detail') !== detail)
        throw Error('Viewport state mismatch during ' + stage);
    };
    const sample = (timeStamp, type, k) => ({
      sourceEvent:type ? {type,timeStamp,clientX:timeStamp,clientY:0} : null, transform:{x:0,y:0,k}
    });
    for (const panOnScroll of [false,true]) {
      const options = {panOnScroll, zoomPanValues:{}, paneDragThreshold:0,
        onDraggingChange:()=>{}, onTransformChange:()=>{},
        onPanZoomStart:motion.onMoveStart,onPanZoom:motion.onMove,onPanZoomEnd:motion.onMoveEnd};
      const begin=start(options), update=move(options), finish=end(options);
      const flush=()=>new Promise(resolve=>setTimeout(resolve,panOnScroll?160:0));
      for (const prior of ['wheel',null]) {
        begin(sample(100,prior,.6));update(sample(120,prior,1));finish(sample(125,prior,1));
        begin(sample(130,'mousedown',1));update(sample(135,'mousemove',1));
        await flush();
        check(true,false,'late '+(prior || 'fit'));
        finish(sample(200,'mouseup',1));await flush();
        check(false,true,'current gesture end');
        // The fit can also supersede the pending mouseup timer entirely.
        begin(sample(300,'mousedown',1));update(sample(310,'mousemove',1));finish(sample(315,'mouseup',1));
        begin(sample(320,null,1));update(sample(325,null,.55));finish(sample(330,null,.55));
        await flush();
        check(false,false,'fit replacing mouseup');
      }
      begin(sample(400,'mousedown',.55));
      motion.onMoveEnd({type:'blur',timeStamp:420});
      check(false,false,'blur');
    }
  });
  await page.evaluate(async () => {
    const viewport = document.createElement('div');
    viewport.className = 'react-flow__viewport';
    viewport.style.cssText = 'position:absolute;top:0;left:0;transform:scale(.5);transform-origin:0 0';
    document.body.append(viewport);
    const peer = document.createElement('div');
    peer.className = 'react-flow__node';
    peer.dataset.id = 'peer';
    viewport.append(peer);
    const {owners,make,floor,bind} = window.resizeTest;
    // Exercise the actual overview selector, including non-node siblings and the
    // transition back to full-resolution rendering when the user zooms in.
    const siblings = document.createElement('div');
    viewport.append(siblings);
    const mounts = ['HMBVideoPickerLibrary','HMBPromptLibrary','HMBSoundLibrary','HMBImageAssetLibrary','HMBImageAssetLibrary'].map(type => {
      const element = document.createElement('div');
      element.className = 'react-flow__node';
      return {element, release:bind(element,type)};
    });
    const hinted = node => getComputedStyle(node).willChange.includes('transform');
    siblings.append(mounts[3].element,document.createElement('span'),document.createElement('div'));
    if (hinted(mounts[3].element)) throw Error('Non-node siblings counted as an overview');
    siblings.append(mounts[4].element);
    if (mounts.some(({element})=>hinted(element))) throw Error('Two image nodes are not an overview');
    siblings.append(mounts[0].element);
    if (!hinted(mounts[3].element) || !hinted(mounts[4].element)) throw Error('Image overview missing');
    siblings.append(mounts[1].element,mounts[2].element);
    if (!mounts.every(({element})=>hinted(element)) || hinted(peer))
      throw Error('Incorrect overview layer selection');
    const generator = document.createElement('div');
    generator.className = 'react-flow__node';
    siblings.append(generator);
    const releaseGenerator = bind(generator,'HMBSeedanceGeneration');
    const generatorLayer = hinted(generator);
    for(let repeat=0; repeat<10; repeat++) {
      viewport.setAttribute('data-hmb-detail','');
      if (hinted(generator)) throw Error('Generator retained a layer at detail zoom');
      if (mounts.some(({element})=>hinted(element))) throw Error('Layer retained at detail zoom');
      viewport.removeAttribute('data-hmb-detail');
      if (!mounts.every(({element})=>hinted(element))) throw Error('Overview did not recover');
    }
    if (generatorLayer !== hinted(generator)) throw Error('Generator overview changed after zoom');
    releaseGenerator();
    generator.remove();
    for(const mount of mounts.slice(0,3)) mount.element.remove();
    if (mounts.slice(3).some(({element})=>hinted(element))) throw Error('Overview retained below threshold');
    for (const mount of mounts) mount.release();
    siblings.remove();
    owners.set(peer,{nodeType:'HMBAnalysisAgent'});
    const canvas = document.createElement('canvas');
    canvas.width = 64;
    canvas.height = 36;
    const context = canvas.getContext('2d');
    const video = document.createElement('video');
    video.srcObject = canvas.captureStream(24);
    video.muted = true;
    peer.append(video);
    const draw = () => {context.fillRect(0,0,64,36); requestAnimationFrame(draw);};
    draw();
    await video.play();
    const stream = new AudioContext();
    const tone = stream.createOscillator();
    const sink = stream.createMediaStreamDestination();
    tone.connect(sink);
    tone.start();
    const audio = document.createElement('audio');
    audio.muted = true;
    audio.srcObject = sink.stream;
    peer.append(audio);

    const node = document.createElement('div');
    node.className = 'react-flow__node';
    node.dataset.id = 'fixture';
    const handle = document.createElement('div');
    handle.className = 'react-flow__resize-control handle bottom right';
    const body = document.createElement('div');
    body.dataset.pickerView = 'expanded';
    viewport.append(node);
    node.append(body,handle);
    const position = {x:200,y:200};
    const model = {id:'fixture',position,internals:{positionAbsolute:position},measured:{}};
    const store = {nodeLookup:new Map([[model.id,model]]),nodeOrigin:[0,0],transform:[0,0,.5],
      snapGrid:[1,1],snapToGrid:false,paneDomNode:viewport};
    let log,release;
    const ctl = make({domNode:handle,nodeId:model.id,getStoreItems:()=>store,
      onChange:change=>{
        log.changes++;
        if (change.x!==undefined) {node.style.left=change.x+'px';position.x=change.x;}
        if (change.y!==undefined) {node.style.top=change.y+'px';position.y=change.y;}
        node.style.width=change.width+'px';node.style.height=change.height+'px';
        Object.assign(model.measured,{width:change.width,height:change.height});
      },
      onEnd:() => log.ends++,
    });
    window.reset = async (media, edge, stock, lut=false) => {
      release?.();
      release = null;
      log={changes:0,ends:0,starts:0,resizes:0};
      node.style.cssText='position:absolute;left:200px;top:200px;width:1800px;height:1340px';
      handle.style.cssText='position:absolute;height:20px;width:20px;touch-action:none;'+
        (edge.includes('top')?'top':'bottom')+':-10px;'+(edge.includes('left')?'left':'right')+':-10px';
      Object.assign(model.measured,{width:1800,height:1340});
      Object.assign(position,{x:200,y:200});
      const nodeType=lut?'HMBColorLUTLibrary':'HMBVideoPickerLibrary';
      model.data={node_type:nodeType};
      if (stock) owners.delete(node); else owners.set(node,{nodeType});
      if(!stock) release=bind(node,nodeType);
      if(lut){
        node.style.width='1550px';node.style.height='1200px';
        Object.assign(model.measured,{width:1550,height:1200});
      }
      window.initialOutline=viewport.querySelector(':scope > [data-hmb-resize-spare]');
      if (media==='video') await video.play(); else video.pause();
      if (media==='audio') await audio.play(); else audio.pause();
      peer.toggleAttribute('data-hmb-lut-playing',media==='lut');
      ctl.update({controlPosition:edge,boundaries:{minWidth:120,minHeight:80,maxWidth:5000,maxHeight:5000},
        keepAspectRatio:false,onResizeStart:()=>log.starts++,onResize:()=>log.resizes++});
      return stock ? null : floor(node);
    };
    window.read = () => {
      const ghost = viewport.querySelector('[data-hmb-resize-preview]');
      return {...log,size:[node.offsetWidth,node.offsetHeight],pos:[position.x,position.y],
        ghost:ghost && [ghost.offsetWidth,ghost.offsetHeight],
        offset:ghost && [ghost.getBoundingClientRect().x*2,ghost.getBoundingClientRect().y*2],
        playing:[!video.paused,!audio.paused]};
    };
  });
  const checks=['late_wheel','late_fit','fit_replacing_mouseup','motion_blur'];
  const read=()=>page.evaluate(()=>window.read());
  const verifyParked=async (stock=false)=>{
    const result=await page.evaluate(()=>{
      const spares=document.querySelectorAll('[data-hmb-resize-spare]');
      const first=spares[0];
      return [spares.length,(first||null)===window.initialOutline,
        first ? [getComputedStyle(first).display,getComputedStyle(first).pointerEvents,first.getAttribute('aria-hidden')] : null];
    });
    assert.deepEqual(result,stock?[0,true,null]:[1,true,['none','none','true']]);
  };
  async function drag(name,{media='video', edge='bottom-right', stock=false, dx=65,dy=40, expected=[1930,1420],
    cancel=false, back=false, live=false, pos=[200,200]}={}) {
    const floor=await page.evaluate(args=>window.reset(...args),[media,edge,stock]);
    await verifyParked(stock);
    if(!stock)assert.deepEqual([floor.width,floor.height],[1600,1200]);
    const x=edge.includes('left')?100:1000, y=edge.includes('top')?100:770;
    await page.mouse.move(x,y);
    await page.mouse.down();
    await page.mouse.move(x+dx,y+dy,{steps:6});
    const middle=await read();
    assert.equal(middle.starts,1,name);
    if (live) {
      assert.ok(middle.changes>1,name);
      assert.equal(middle.ghost,null,name);
      assert.deepEqual(middle.size,expected,name);
    } else {
      assert.equal(middle.changes+middle.resizes,0,name);
      assert.deepEqual(middle.size,[1800,1340],name);
      assert.deepEqual(middle.pos,[200,200],name);
      assert.deepEqual(middle.ghost,expected,name);
      assert.deepEqual(middle.offset,pos,name);
    }
    if(cancel==='blur')await page.evaluate(()=>window.dispatchEvent(new Event('blur')));
    else if(cancel)await page.keyboard.press('Escape');
    if(back)await page.mouse.move(x,y);
    if(cancel)assert.equal((await read()).ghost,null);
    await page.mouse.up();
    const end=await read();
    assert.equal(end.ghost,null,name);
    assert.deepEqual(end.size,cancel||back?[1800,1340]:expected,name);
    assert.deepEqual(end.pos,cancel||back?[200,200]:pos,name);
    assert.equal(end.changes,live?middle.changes:cancel||back?0:1,name);
    assert.equal(end.resizes,end.changes,name);
    assert.equal(end.ends,1,name);
    assert.deepEqual(end.playing,[media==='video',media==='audio'],name);
    await verifyParked(stock);
    checks.push(name);
  }
  await drag('video_peer');
  await drag('audio_peer',{media:'audio'});
  await drag('canvas_lut',{media:'lut'});
  await drag('floor_with_media',{dx:-200,dy:-150,expected:[1600,1200]});
  await drag('top_left',{edge:'top-left',dx:200,dy:150,expected:[1600,1200],pos:[400,340]});
  await drag('top_right',{edge:'top-right',dx:-200,dy:150,expected:[1600,1200],pos:[200,340]});
  await drag('bottom_left',{edge:'bottom-left',dx:200,dy:-150,expected:[1600,1200],pos:[400,200]});
  await drag('top',{edge:'top',dx:10,dy:150,expected:[1800,1200],pos:[200,340]});
  await drag('left',{edge:'left',dx:200,dy:10,expected:[1600,1340],pos:[400,200]});
  await drag('cancel',{cancel:true});
  await drag('blur',{cancel:'blur'});
  await drag('return_to_start',{back:true});
  await drag('paused_live_floor',{media:'paused',live:true,dx:-200,dy:-150,expected:[1600,1200]});
  await drag('non_hmb_untouched',{stock:true,live:true,dx:-200,dy:-150,expected:[1400,1040]});
  for (const [media,edge,dx,dy] of [
    ['paused','right',155,0],['lut','bottom',0,120],['video','top-left',-155,-48],
    ['paused','bottom-right',-260,-206],['video','left',190,0],
  ]) {
    const name='lut_aspect_'+media+'_'+edge;
    const floor=await page.evaluate(args=>window.reset(...args),[media,edge,false,true]);
    assert.deepEqual(floor,{width:1240,height:960});
    const x=edge.includes('left')?100:875,y=edge.includes('top')?100:700;
    await page.mouse.move(x,y);
    await page.mouse.down();
    await page.mouse.move(x+dx,y+dy,{steps:6});
    const middle=await read();
    await page.mouse.up();
    const end=await read();
    assert.equal(end.ends,1,name);
    assert.ok(end.changes>0,name);
    assert.deepEqual(end.size,media==='paused'?middle.size:middle.ghost,name);
    assert.ok(Math.abs(end.size[0]-end.size[1]*31/24)<1.5,name+JSON.stringify(end.size));
    if(edge==='left'||edge==='bottom-right') assert.deepEqual(end.size,[1240,960],name);
    if(edge==='right'||edge==='bottom')assert.deepEqual(end.size,[1860,1440],name);
    if(edge==='top-left')assert.deepEqual(end.pos,[1750-end.size[0],1400-end.size[1]],name);
    await verifyParked();
    checks.push(name);
  }
  const cdp=await page.context().newCDPSession(page);
  for (const cancelled of [true,false]) {
    await page.evaluate(()=>window.reset('video','bottom-right',false));
    const touch=(type,...points)=>cdp.send('Input.dispatchTouchEvent',{type,touchPoints:points});
    await touch('touchStart',{x:1000,y:770});
    await touch('touchMove',{x:1080,y:810});
    await page.waitForFunction(()=>window.read().ghost);
    const middle=await read();
    assert.equal(middle.changes,0);
    assert.deepEqual(middle.ghost,[1960,1420]);
    await touch(cancelled?'touchCancel':'touchEnd');
    await page.waitForFunction(()=>window.read().ends===1);
    const end=await read();
    assert.equal(end.ghost,null);
    assert.equal(end.changes,cancelled?0:1);
    assert.deepEqual(end.size,cancelled?[1800,1340]:[1960,1420]);
    await verifyParked();
    checks.push(cancelled?'touch_cancel':'touch_finish');
  }
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({profile,sha256:hash(overlay),checks}));
} finally { await browser.close(); }
