import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';

const require=createRequire(import.meta.url);
let playwright;
try {playwright=require('playwright');}
catch {try {playwright=require(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));}
  catch {if(process.env.HMB_PICKER_REQUIRE_BROWSER==='1')throw new Error('Playwright required');console.log('Picker compact playback error: SKIP (Playwright unavailable)');process.exit(0);}}
const executablePath=process.env.HMB_PICKER_TEST_BROWSER||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
if(!fs.existsSync(executablePath)){if(process.env.HMB_PICKER_REQUIRE_BROWSER==='1')throw new Error('Browser required');console.log('Picker compact playback error: SKIP (browser unavailable)');process.exit(0);}
const source=fs.readFileSync(process.env.HMB_PICKER_TEST_WIDGET||new URL('../../widgets/HMBVideoPickerLibraryWidget_v032.js',import.meta.url),'utf8');
const html=`<!doctype html><meta charset="utf-8"><style>*{box-sizing:border-box}body{margin:0}#root{width:1600px;min-height:600px}</style><div id="root"></div><script type="module">
import mount,* as api from '/widget.js';window.api=api;window.root=document.getElementById('root');window.publications=[];window.loads=new WeakMap();
const load=HTMLMediaElement.prototype.load;HTMLMediaElement.prototype.load=function(){window.loads.set(this,(window.loads.get(this)||0)+1);return load.call(this);};
window.consoleErrors=0;const error=console.error.bind(console);console.error=(...args)=>{window.consoleErrors++;error(...args);};
window.events=[];for(const name of ['loadstart','error','play','playing','pause','loadeddata','canplay'])document.addEventListener(name,e=>{if(e.target.tagName==='VIDEO')window.events.push({name,uid:e.target.getAttribute('data-video-uid'),error:e.target.error?.code||null,paused:e.target.paused,time:e.target.currentTime,intent:window.root.__hmbVideoPickerPlaybackIntent?.uid||''});},true);
window.props=value=>({value,onChange:v=>window.publications.push(structuredClone(v))});
window.mountState=value=>window.controller=mount(window.root,window.props(value));window.ready=true;
</script>`;
// A wall-clock MediaRecorder can stop before the first frame on a busy runner.
// Synthetic VP8, generated once with no runtime FFmpeg or user media dependency:
// ffmpeg -f lavfi -i "color=0x33cc88:s=160x90:r=12,hue=h=45*n" -frames:v 8 -bitexact -c:v libvpx -threads 1 clip.webm
const fixtureBytes = Buffer.from(`
GkXfo59ChoEBQveBAULygQRC84EIQoKEd2VibUKHgQJChYECGFOAZwEAAAAAAAM+EU2bdLpNu4tTq4QVSalmU6yB
oU27i1OrhBZUrmtTrIHGTbuMU6uEElTDZ1OsggETTbuMU6uEHFO7a1OsggMo7AEAAAAAAABZAAAAAAAAAAAAAAAA
AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA
AAAAAAAAAAAAAAAVSalmoCrXsYMPQkBNgIRMYXZmV0GETGF2ZkSJiECE0AAAAAAAFlSua8iuAQAAAAAAAD/XgQFz
xYgAAAAAAAAAAZyBACK1nIN1bmSIgQCGhVZfVlA4g4EBI+ODhAT3kNXgkLCBoLqBWpqBAlWwhFW5gQESVMNn0HNz
zWPAi2PFiAAAAAAAAAABZ8iYRaOHRU5DT0RFUkSHi0xhdmMgbGlidnB4Z8ihRaOIRFVSQVRJT05Eh5MwMDowMDow
MC42NjYwMDAwMDAAH0O2dUG654EAo9GBAACAsAUAnQEqoABaAABHCIWFiIWEiAICAnWqAgZ5laYaqk13EOqpNdxD
qqTXcQ6qk13EOqpNdxDeAP7xcg9fAFPVH/7uJ/+7if/u4n/3Z8CjsoEAUwCxAwAFEKwAGAAYt4f0AAuziCrAAFWA
AKsAAVYAAqv8AJv9XYnwoQSCIZqxmPAAo7CBAKcAsQMABRCsABgAGLeH9AALs4gqwABVgACrAAFWAAKr/ACb5FIs
ZW/JI9XMZYCjsYEA+gCxAwAFEKwAGAAYt4f0AAuziCrAAFWAAKsAAVYAAqv8AJociXwkp/7gzPq6/wCjr4EBTQBx
AwAFEKwAGAAYt/QMAAAVgArABWACsAFYAKwAVeD+2ymKH/jePAryXY6Ao7KBAaEAsQMABRCsABgAGLeH9AALs4gq
wABVgACrAAFWAAKr/ACb/i2kdCmQvKHIscegAKOwgQH0ALEDAAUQrAAYABi3h/QAC7OIKsAAVYAAqwABVgACq/wA
m+u8WlGv1qZGPn3Ao7KBAkcAsQMABRCsABgAGLeH9AALs4gqwABVgACrAAFWAAKr/ACbKUM1YzKz/3HYG67xABxT
u2uRu4+zgQC3iveBAfGCAWjwgQM=
`, 'base64');
let allowA=false;const mediaRequests=[];
const server=http.createServer((request,response)=>{
  const url=new URL(request.url,'http://127.0.0.1');response.setHeader('Cache-Control','no-store');
  if(url.pathname==='/widget.js'){response.setHeader('Content-Type','text/javascript; charset=utf-8');response.end(source);return;}
  if(url.pathname.endsWith('.webm')){
    const unavailable=url.pathname==='/a.webm'&&!allowA||url.pathname==='/b.webm';
    const bytes=unavailable?Buffer.from('temporarily unavailable media'):fixtureBytes;
    mediaRequests.push({path:url.pathname,allowA,size:bytes.length,range:request.headers.range||''});
    if(unavailable){response.statusCode=503;response.setHeader('Content-Type','text/plain');response.end(bytes);return;}
    response.setHeader('Content-Type','video/webm');response.setHeader('Accept-Ranges','bytes');
    const range=/^bytes=(\d+)-(\d*)$/.exec(request.headers.range||''),start=range?Number(range[1]):0,end=range&&range[2]?Math.min(bytes.length-1,Number(range[2])):bytes.length-1;
    if(start>end){response.statusCode=416;response.end();return;}
    if(range){response.statusCode=206;response.setHeader('Content-Range',`bytes ${start}-${end}/${bytes.length}`);}response.setHeader('Content-Length',end-start+1);response.end(bytes.subarray(start,end+1));return;
  }
  response.setHeader('Content-Type','text/html; charset=utf-8');response.end(html);
});
await listenBrowserSafeLoopback(server);
let browser,page;
try {
  browser=await playwright.chromium.launch({executablePath,headless:true});
  page=await browser.newPage({viewport:{width:1700,height:1000}});const origin=`http://127.0.0.1:${server.address().port}`;
  const errors=[],external=[];page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/*',route=>route.request().url().startsWith(origin+'/')?route.continue():(external.push(route.request().url()),route.abort()));
  page.setDefaultTimeout(10000);await page.goto(origin);await page.waitForFunction(()=>window.ready);
  // Decode through the same loopback and range handler as the widget cards.
  const fixture = await page.evaluate(async origin => {
    const video = document.createElement('video');
    video.muted = true;
    document.body.append(video);
    try {
      await new Promise((resolve, reject) => {
        video.addEventListener('loadeddata', resolve, {once:true});
        video.addEventListener('error', () => reject(new Error('Fixture decode failed: ' + video.error?.message)), {once:true});
        video.src = origin + '/c.webm';
        video.load();
      });
      return {width:video.videoWidth, height:video.videoHeight, duration:video.duration};
    } finally {
      video.pause();
      video.removeAttribute('src');
      video.load();
      video.remove();
    }
  }, origin);
  assert.equal(fixture.width, 160);
  assert.equal(fixture.height, 90);
  assert.ok(Math.abs(fixture.duration - 8/12) < 0.002, 'WebM duration must match the eight frames at 12 fps.');
  const shot='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
  const value={runtime_instance_id:'compact-error-browser',language:'en',state_revision:1,state_writer:'python',active_picker_shot_uuid:shot,shot_uuid:shot,preview_video_uid:'a',selected_video_uid:'a',viewport_mode:'video',
    picker_shots:[{workspace_uuid:shot,name:'Error retry',number:1,video_asset_uids:['a','b','c'],selected_video_uids:['a'],preview_video_uid:'a'}],
    videos:['a','b','c'].map(id=>({video_uid:id,source_uid:id,video_path:`C:/fixture/${id}.webm`,video_url:origin+`/${id}.webm`,label:id,picker_shot_uuid:shot,frame_count:8,source_fps:12}))};
  value.videos[1].thumbnail_url = await page.evaluate(() => document.createElement("canvas").toDataURL());
  await page.evaluate(value=>window.mountState(value),value);await page.waitForFunction(()=>window.root.querySelector('.hmbvp'));
  if(await page.evaluate(()=>window.root.__hmbVideoPickerExpanded===true))await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent('dblclick');
  // A supplied still and a frame captured from video must paint before any playback.
  await page.waitForFunction(() => ['b','c'].every(uid => {
    const poster = window.root.querySelector('[data-video-uid="' + uid + '"] .compact-video-poster');
    return poster && !poster.hidden && poster.naturalWidth > 0;
  }));
  assert.equal(await page.evaluate(() => window.events.some(e => e.name === 'play')), false);
  const geometry=await page.locator('[data-video-uid="a"]').first().evaluate(el=>({width:el.offsetWidth,height:el.offsetHeight,border:getComputedStyle(el).borderColor,background:getComputedStyle(el).backgroundColor}));
  await page.locator('[data-play-video-uid="a"]').click();
  await page.waitForFunction(()=>window.root.__hmbCompactSharedVideoPlayer?.error?.code===4);
  await page.locator('[data-compact-preview-load-status="a"]').waitFor({state:'visible'});
  assert.equal(await page.locator('[data-compact-preview-load-status]').count(),1);
  assert.equal(await page.locator('[data-compact-preview-load-status="a"]').getAttribute('role'),'alert');
  const failure = page.locator('[data-compact-preview-load-status="a"] span');
  assert.match(await failure.innerText(), /[가-힣]/);
  assert.equal(await page.locator('#language-toggle').count(), 0);
  assert.match(await failure.getAttribute('title'), /비디오 재생/);
  assert.equal(await page.locator('[data-retry-compact-video-uid="a"]').innerText(),'다시 시도');
  assert.equal(await page.locator('[data-play-video-uid="a"]').getAttribute('aria-pressed'),'false');
  assert.deepEqual(await page.locator('[data-video-uid="a"]').first().evaluate(el=>({width:el.offsetWidth,height:el.offsetHeight,border:getComputedStyle(el).borderColor,background:getComputedStyle(el).backgroundColor})),geometry,'Error feedback preserves the existing card geometry/palette.');
  await page.evaluate(()=>{window.failedStatus=window.root.__hmbCompactPlaybackFailure.status;window.ownedMedia=window.root.__hmbCompactSharedVideoPlayer;window.retryLoads=window.loads.get(window.ownedMedia)||0;});
  // Two native failure signals for the same owner retain one stable alert.
  assert.equal(await page.evaluate(origin=>window.api.hmbShowVideoPickerCompactPlaybackFailure(window.root,window.ownedMedia,{uid:'a',url:origin+'/a.webm'},'Duplicate error'),origin),true);
  assert.ok(await page.evaluate(()=>window.root.__hmbCompactPlaybackFailure.status===window.failedStatus));
  const settledFailure=await page.evaluate(()=>({publications:window.publications.length,loads:window.loads.get(window.ownedMedia),logs:window.consoleErrors}));
  await page.waitForTimeout(160);
  assert.deepEqual(await page.evaluate(()=>({publications:window.publications.length,loads:window.loads.get(window.ownedMedia),logs:window.consoleErrors})),settledFailure,'An error must not cause a publication, reload or error-log loop.');
  allowA=true;
  await page.locator('[data-retry-compact-video-uid="a"]').click();
  await page.waitForFunction(()=>{const v=window.root.__hmbCompactSharedVideoPlayer;return v&&!v.error&&!v.paused&&v.currentTime>.1&&v.readyState>=2;});
  assert.equal(await page.locator('[data-compact-preview-load-status]').count(),0);
  assert.equal(await page.evaluate(()=>window.loads.get(window.ownedMedia)-window.retryLoads),1,'One explicit retry reloads the unchanged source exactly once.');
  await page.locator('[data-play-video-uid="b"]').click();await page.locator('[data-compact-preview-load-status="b"]').waitFor({state:'visible'});
  await page.evaluate(()=>window.bStatus=window.root.__hmbCompactPlaybackFailure.status);
  assert.equal(await page.evaluate(origin=>window.api.hmbShowVideoPickerCompactPlaybackFailure(window.root,window.ownedMedia,{uid:'a',url:origin+'/a.webm'},'Late error A'),origin),false);
  assert.ok(await page.evaluate(()=>window.root.__hmbCompactPlaybackFailure.status===window.bStatus));
  assert.equal(await page.locator('[data-compact-preview-load-status]').count(),1);
  assert.equal(await page.evaluate(origin=>{const media=window.root.__hmbCompactSharedVideoPlayer;Object.defineProperty(media,'currentSrc',{configurable:true,get:()=>origin+'/a.webm'});try{return window.api.hmbShowVideoPickerCompactPlaybackFailure(window.root,media,{uid:'b',url:origin+'/b.webm'},'Old source event while new src is pending');}finally{delete media.currentSrc;}},origin),false,'An old currentSrc must not report a failure against a newly assigned src.');
  assert.ok(await page.evaluate(()=>window.root.__hmbCompactPlaybackFailure.status===window.bStatus));
  await page.locator('[data-toggle-video-uid="c"]').click();assert.equal(await page.locator('[data-compact-preview-load-status]').count(),0,'Changing the selected card clears its old failure.');
  await page.locator('[data-play-video-uid="c"]').click();await page.waitForFunction(()=>{const v=window.root.__hmbCompactSharedVideoPlayer;return v&&!v.error&&!v.paused&&v.currentTime>.1;});
  await page.locator('[data-play-video-uid="b"]').click();await page.locator('[data-compact-preview-load-status="b"]').waitFor({state:'visible'});
  await page.evaluate(()=>window.controller.cleanup());assert.equal(await page.locator('[data-compact-preview-load-status]').count(),0);
  assert.equal(await page.evaluate(origin=>window.api.hmbShowVideoPickerCompactPlaybackFailure(window.root,window.ownedMedia,{uid:'b',url:origin+'/b.webm'},'After cleanup'),origin),false);
  assert.ok(await page.evaluate(()=>window.ownedMedia.paused&&!window.ownedMedia.getAttribute('src')));
  await page.evaluate(()=>{const next=document.createElement('div');next.id='root';window.root.replaceWith(next);window.root=next;});
  await page.evaluate(value=>window.mountState({...value,runtime_instance_id:'new-runtime'}),value);
  if(await page.evaluate(()=>window.root.__hmbVideoPickerExpanded===true))await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent('dblclick');
  assert.equal(await page.evaluate(origin=>window.api.hmbShowVideoPickerCompactPlaybackFailure(window.root,window.ownedMedia,{uid:'b',url:origin+'/b.webm'},'Previous runtime'),origin),false);
  await page.locator('[data-play-video-uid="a"]').click();await page.waitForFunction(()=>{const v=window.root.__hmbCompactSharedVideoPlayer;return v&&!v.error&&!v.paused&&v.currentTime>.1;});
  assert.equal(await page.locator('[data-compact-preview-load-status]').count(),0);assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  // A second compact inspector mounting last used to turn the expanded card horizontal.
  await page.evaluate(() => {
    window.inspectorStyle = window.root.querySelector('style[data-picker-compact-style]').cloneNode(true);
  });
  await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent('dblclick');
  const originalCard = page.locator('.video-asset-card[data-video-uid="a"]');
  const appearance = el => [getComputedStyle(el).display, getComputedStyle(el.parentNode).display,
    el.querySelector('.video-asset-delete').offsetWidth, el.querySelector('.video-asset-copy').offsetTop,
    getComputedStyle(el.querySelector('.video-asset-play')).width];
  const baseline = await originalCard.evaluate(appearance);
  assert.ok(baseline[2] > 0 && baseline[3] > 0);
  for (let i = 0; i < 2; i++) {
    await page.evaluate(() => document.body.append(window.inspectorStyle));
    assert.deepEqual(await originalCard.evaluate(appearance), baseline);
    await page.evaluate(() => window.inspectorStyle.remove());
  }
  await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent('dblclick');
  await page.evaluate(()=>window.controller.cleanup());

  // Saved cards with no playable browser source must still use the host's
  // restored posters, including rows whose local selection is ahead of the
  // host receipt. No Play interaction is used in this entire scenario.
  const shots = [shot, 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb', 'cccccccc-cccc-4ccc-8ccc-cccccccccccc'];
  const rows = shots.map((workspace_uuid, index) => {
    const uids = [1, 2, 3].map(card => `saved-${index + 1}-${card}`);
    return { workspace_uuid, bound_shot_uuid: workspace_uuid, name: `Saved Shot ${index + 1}`, number: index + 1, revision: 10,
      video_asset_uids: uids, selected_video_uids: [uids[2], uids[0]], preview_video_uid: uids[2] };
  });
  const restored = { ...value, runtime_instance_id: 'restored-workflow', state_writer: 'widget', state_revision: 9,
    shot_publisher_instance_uuid: '11111111-1111-4111-8111-111111111111', channel_uuid: '22222222-2222-4222-8222-222222222222',
    shot_selections: rows.map(({workspace_uuid, number, name}) => ({shot_uuid: workspace_uuid, number, name, revision: 1})),
    selected_video_uid: rows[0].preview_video_uid, preview_video_uid: rows[0].preview_video_uid, picker_shots: rows,
    videos: rows.flatMap(row => row.video_asset_uids.map(uid => ({video_uid: uid, source_uid: uid,
      video_path: `C:/fixture/${uid}.webm`, picker_shot_uuid: row.workspace_uuid,
      label: uid, video_url: `${origin}/b.webm?source=${uid}`}))) };
  const posterUrls = await page.evaluate(() => Array.from({length: 9}, (_, index) => {
    const canvas = document.createElement('canvas'); canvas.width = 160; canvas.height = 90;
    const ctx = canvas.getContext('2d'); ctx.fillStyle = `hsl(${40 * index} 55% 42%)`;
    ctx.fillRect(0, 0, 160, 90); ctx.fillStyle = '#e1eaf4'; ctx.fillRect(index * 12, 20, 38, 50);
    return canvas.toDataURL('image/png');
  }));
  await page.evaluate(value => {
    const next = document.createElement('div'); next.id = 'root'; window.root.replaceWith(next); window.root = next;
    window.events = []; window.mountState(value);
    window.restoredCards = [...next.querySelectorAll('[data-compact-asset-key]')];
  }, restored);
  const savedCards = page.locator('[data-compact-asset-key]');
  assert.equal(await savedCards.count(),9);
  const before = await savedCards.evaluateAll(cards => cards.map(card => card.getAttribute('data-video-uid')));
  const secondShot = savedCards.filter({ has: page.locator('[data-play-video-uid^="saved-2-"]') });
  const painted = page.locator('.compact-video-poster:not([hidden])');
  const receipt = {...restored, state_revision:10,state_writer:'python',
    picker_shots: rows.map((row,index) => index === 1 ? { ...row,revision:9,
      selected_video_uids:[row.video_asset_uids[1]],preview_video_uid:row.video_asset_uids[1] } : row),
    videos: restored.videos.map((item,index) => ({...item,thumbnail_url:posterUrls[index],
      thumbnail_runtime_id:'restore-engine',thumbnail_source_signature:`source-${index}`})) };
  const deliver = state => page.evaluate(value => window.controller.update(window.props(value)), state);
  const postedUrls = () => secondShot.locator('img.compact-video-poster').evaluateAll(images => images.map(img => img.getAttribute('src')));
  await deliver({...receipt,state_revision:8});
  assert.deepEqual(await postedUrls(),[null,null,null],'Older global state cannot seed protected Shot posters.');
  await deliver({...receipt,videos:receipt.videos.map(item => item.picker_shot_uuid === shots[1]
    ? {...item,video_path:item.video_path.replace('.webm','-other.webm')} : item)});
  assert.deepEqual(await postedUrls(),[null,null,null],'A changed source with the same UID cannot seed a poster.');
  await deliver({...receipt,state_revision:11});
  await page.waitForFunction(() => window.restoredCards.every(card => {
    const image = card.querySelector('img.compact-video-poster');
    return card.isConnected && image && !image.hidden && image.naturalWidth === 160;
  }));
  assert.equal(await painted.count(),9);
  assert.deepEqual(await savedCards.evaluateAll(cards => cards.map(card => card.getAttribute('data-video-uid'))),before,
    'Host thumbnail hydration preserves the local Shot order and reuses the mounted cards.');
  const accepted = await postedUrls();
  await deliver({...receipt,state_revision:12,videos:receipt.videos.map((item,index) => ({...item,thumbnail_url:posterUrls[8 - index]}))});
  assert.deepEqual(await postedUrls(),accepted,'An older Shot receipt cannot replace an already visible poster.');
  assert.equal(await page.evaluate(()=>window.events.some(e => e.name === 'play') || !!window.root.__hmbCompactSharedVideoPlayer),false);
  assert.deepEqual(errors,[]); assert.deepEqual(external,[]);
  await page.evaluate(()=>window.controller.cleanup());
  console.log('Picker compact playback error: PASS (native media-error feedback, same-source retry, exact owner, source/selection switch, cleanup/remount, 3 restored Shots/9 posters without Play; memory-only fixture)');
} catch(error) {
  console.error(JSON.stringify({mediaRequests,diagnostic:await page?.evaluate(()=>{const v=window.root.__hmbCompactSharedVideoPlayer;return {stage:'failure',media:v?{time:v.currentTime,paused:v.paused,ready:v.readyState,error:v.error?.code||null,source:v.getAttribute('src'),loads:window.loads.get(v)}:null,events:window.events?.slice(-20),status:window.root.querySelector('[data-compact-preview-load-status]')?.textContent||''};}).catch(()=>null)}));
  throw error;
} finally {await browser?.close();await new Promise(resolve=>server.close(resolve));}
