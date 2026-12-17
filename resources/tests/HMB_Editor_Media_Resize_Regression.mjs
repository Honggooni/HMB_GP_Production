// Exercise the reviewed editor's actual XYFlow drag controller, without
// opening a user workflow, using the network or synthesizing release moves.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {nativeTestBrowserPath, nativeTestPlaywright} from './_hmb_native_editor_fixture.mjs';

const stockPath = process.env.HMB_STOCK_EDITOR_0130_SOURCE;
const overlay = fs.readFileSync(process.env.HMB_HEADER_0130_CANDIDATE, 'utf8');
const hash = data => createHash('sha256').update(data).digest('hex');
assert.equal(hash(fs.readFileSync(stockPath)), '0d0dd0eb02ca48cc097a401338fabd6f9308e97342c298aacae1d808593a012a');
const sdk = process.env.HMB_REVIEWED_SDK_VERSION;
const profile = sdk ? {'0.109.0':'0.33.0', '0.110.0':'0.34.0'}[sdk] : 'Editor 0.135.0';
assert.ok(profile, 'Unreviewed SDK for Editor 0.135.0');
const resizer = 'Nre';
const boot = '(0,ao.createRoot)(JZn).render((0,Z.jsx)(qZn,{}));';
assert.ok(overlay.includes(boot) && overlay.includes('hmbResize.preview(O,k,E,D,hmbCommit)'));
const instrumented = overlay.replace(boot,
  'window.resizeTest={make:' + resizer + ',owners:hmb130ResizeNodes,floor:hmb130ResizeFloor,bind:hmb130BindResizeFloor};');
const origin = 'https://resize.invalid';
const errors = [];
const browser = await nativeTestPlaywright().chromium.launch({
  headless:true, executablePath:nativeTestBrowserPath(), args:['--mute-audio','--autoplay-policy=no-user-gesture-required'],
});
try {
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
    const mounts = ['HMBVideoPickerLibrary','HMBPromptLibrary','HMBSoundLibrary'].map(type => {
      const element = document.createElement('div');
      element.className = 'react-flow__node';
      return {element, release:bind(element,type)};
    });
    const hinted = node => getComputedStyle(node).willChange.includes('transform');
    siblings.append(mounts[0].element,document.createElement('span'),document.createElement('div'));
    if (hinted(mounts[0].element)) throw Error('Non-node siblings counted as an overview');
    siblings.append(mounts[1].element,mounts[2].element);
    if (!mounts.every(({element})=>hinted(element)) || hinted(peer))
      throw Error('Incorrect overview layer selection');
    viewport.setAttribute('data-hmb-detail','');
    if (mounts.some(({element})=>hinted(element))) throw Error('Layer retained at detail zoom');
    viewport.removeAttribute('data-hmb-detail');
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
    window.reset = async (media, edge, stock) => {
      release?.();
      release = null;
      log={changes:0,ends:0,starts:0,resizes:0};
      node.style.cssText='position:absolute;left:200px;top:200px;width:1800px;height:1340px';
      handle.style.cssText='position:absolute;height:20px;width:20px;touch-action:none;'+
        (edge.includes('top')?'top':'bottom')+':-10px;'+(edge.includes('left')?'left':'right')+':-10px';
      Object.assign(model.measured,{width:1800,height:1340});
      Object.assign(position,{x:200,y:200});
      if (stock) owners.delete(node); else owners.set(node,{nodeType:'HMBVideoPickerLibrary'});
      if(!stock) release=bind(node,'HMBVideoPickerLibrary');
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
  const checks=[];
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
