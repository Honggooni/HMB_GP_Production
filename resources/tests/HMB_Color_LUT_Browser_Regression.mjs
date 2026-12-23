import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from "node:assert/strict";
import { checkPostWidgetStartup } from "./_hmb_post_widget_startup.mjs";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch {
  try { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); }
  catch { console.log("HMB Color LUT browser regression: SKIP (optional Playwright runtime unavailable)"); process.exit(0); }
}
const executablePath = process.env.HMB_COLOR_LUT_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const ffmpeg = process.env.HMB_COLOR_LUT_TEST_FFMPEG || "C:\\ffmpeg\\bin\\ffmpeg.exe";
if (!fs.existsSync(executablePath) || !fs.existsSync(ffmpeg)) { console.log("HMB Color LUT browser regression: SKIP (optional local browser/FFmpeg unavailable)"); process.exit(0); }
const workspace = process.env.HMB_TEST_LIBRARY || process.env.HMB_TEST_LIBRARY_ROOT || fileURLToPath(new URL("../../", import.meta.url));
const nodeSource = fs.readFileSync(path.join(workspace, "HMBColorLUTLibrary.py"), "utf8");
const initialWidth = Number(/COLOR_LUT_WIDGET_WIDTH = (\d+)/.exec(nodeSource)[1]);
const initialHeight = Number(/COLOR_LUT_WIDGET_HEIGHT = (\d+)/.exec(nodeSource)[1]);
const minimumWidgetHeight = Number(/"min_height": (\d+)/.exec(nodeSource)[1]);
const temporary = fs.mkdtempSync(path.join(process.env.HMB_RUN_TEMP || os.tmpdir(), "hmb-color-lut-browser-"));
const videoPath = path.join(temporary, "source.mp4");
const generated = spawnSync(ffmpeg, ["-hide_banner", "-v", "error", "-nostdin", "-n", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", videoPath], { encoding: "utf8", timeout: 30000 });
assert.equal(generated.status, 0, generated.stderr);
const widgetSource = fs.readFileSync(path.join(workspace, "widgets/HMBColorLUTLibraryWidget.js"));
const videoBytes = fs.readFileSync(videoPath);
const pageSource = `<!doctype html><html><head><meta charset="UTF-8"><style>*{box-sizing:border-box}body{background:#070910;margin:20px}#widget{width:${initialWidth}px;height:${initialHeight}px}</style></head><body><div id="widget"></div><script type="module">
import mount, * as widget from '/widget.js';
window.widget=widget;window.publications=[];window.media=[];window.drawCount=0;window.clearCount=0;
const create=document.createElement.bind(document);document.createElement=(tag,...args)=>{const el=create(tag,...args);if(tag==='video')window.media.push(el);return el;};
const getContext=HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext=function(type,...args){const context=getContext.call(this,type,...args);if(type==='webgl2'&&context&&!context.__testCapture){context.__testCapture=true;const clear=context.clear.bind(context);context.clear=(...args)=>{window.clearCount++;return clear(...args);};const draw=context.drawArrays.bind(context);context.drawArrays=(...args)=>{draw(...args);const pixels=new Uint8Array(this.width*this.height*4);context.readPixels(0,0,this.width,this.height,context.RGBA,context.UNSIGNED_BYTE,pixels);window.lastPixels=pixels;window.drawCount++;window.glError=context.getError();};}return context;};
const catalog={schema:'hmb-shot-routing-catalog',version:1,publisher_instance_uuid:'test-publisher',channel_uuid:'test-channel',generation:1,metadata_sha256:'a'.repeat(64),shots:[1,2,3,4,5].map(number=>({shot_uuid:'shot-'+number,number,name:'Shot '+number,revision:1}))};
window.state=widget.hmbColorLUTState({shot_catalog:catalog,shot:{channel_uuid:'test-channel',shot_uuid:'shot-1'},source:{path:'test-source.mp4',url:location.origin+'/video.mp4',name:'Live source · 320 × 180',shot_uuid:'shot-1',channel_uuid:'test-channel',revision:'r1',fps:24,duration:3}});
window.controller=mount(document.getElementById('widget'),{value:window.state,onChange:(value)=>window.publications.push(value)});
window.originalCanvas=document.querySelector('[data-preview]');window.ready=true;
</script></body></html>`;
const server = http.createServer((req, res) => {
  if (req.url === "/widget.js") { res.setHeader("Content-Type", "text/javascript; charset=utf-8"); res.end(widgetSource); }
  else if (req.url?.startsWith("/video.mp4")) {
    res.setHeader("Content-Type", "video/mp4"); res.setHeader("Accept-Ranges", "bytes");
    const range = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range || "");
    if (range) { const start = Number(range[1]), end = range[2] ? Math.min(videoBytes.length - 1, Number(range[2])) : videoBytes.length - 1;
      res.statusCode = 206; res.setHeader("Content-Range", `bytes ${start}-${end}/${videoBytes.length}`); res.setHeader("Content-Length", end - start + 1); res.end(videoBytes.subarray(start, end + 1)); }
    else { res.setHeader("Content-Length", videoBytes.length); res.end(videoBytes); }
  }
  else { res.setHeader("Content-Type", "text/html; charset=utf-8"); res.end(pageSource); }
});
await listenBrowserSafeLoopback(server);
let browser;
try {
  browser = await playwright.chromium.launch({ executablePath, headless: true, args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  const page = await browser.newPage({ viewport: { width: initialWidth + 60, height: initialHeight + 60 } });
  const initialLayouts = [];
  async function checkInitialLayout(label) {
    const layout = await page.locator('.hmb-color-lut').evaluate(el => {
      const root = el.getBoundingClientRect(), screen = el.querySelector('.cl-screen').getBoundingClientRect();
      const preview = el.querySelector('.cl-preview').getBoundingClientRect(), side = el.querySelector('.cl-side').getBoundingClientRect();
      const destinations = el.querySelectorAll('[data-group],[data-group-select],[data-project],[data-episode],[data-action="upload_web"],.cl-web-upload');
      return {width:el.clientWidth, height:el.clientHeight, scrollWidth:el.scrollWidth,
        contentBottom:el.querySelector('.cl-status').getBoundingClientRect().bottom-root.top,
        previewRatio:screen.width/screen.height, panelsAligned:Math.abs(preview.top-side.top)<1 && side.left>preview.right,
        destinations:destinations.length, uploadActions:el.querySelectorAll('[data-action="export"]').length,
        presetControls:el.querySelectorAll('[data-profile-name],[data-apply-profile],[data-action="save_profile"],[data-action="delete_profile"]').length};
    });
    assert.ok(layout.contentBottom <= layout.height, `${label}: output/status must fit at startup: ${JSON.stringify(layout)}`);
    assert.ok(layout.scrollWidth <= layout.width + 1, `${label}: no horizontal scrolling at startup`);
    assert.ok(layout.panelsAligned, `${label}: preview and grade panels remain side by side`);
    assert.ok(Math.abs(layout.previewRatio - 16/9) < .01, `${label}: preserve the cut preview aspect ratio`);
    assert.equal(layout.destinations, 0, `${label}: destination selection belongs in the upload dialog`);
    assert.equal(layout.uploadActions, 1, `${label}: single upload entry point`);
    assert.equal(layout.presetControls, 0, `${label}: no preset controls`);
    initialLayouts.push({label, ...layout});
  }
  page.setDefaultTimeout(10000);
  const failures = []; page.on("pageerror", (error) => failures.push(error.message));
  await page.goto(`http://127.0.0.1:${server.address().port}`, { waitUntil: "networkidle" });
  await page.waitForFunction(() => window.ready && window.drawCount > 0 && window.media[0].readyState >= 2);
  assert.equal(await page.locator('[data-empty]').evaluate(el => getComputedStyle(el).display), 'none', 'Loaded preview must not leave its loading overlay visible.');
  await checkInitialLayout('Shot / ko');
  assert.equal(await page.locator(".cl-screen [data-seek]").isVisible(), true);
  assert.equal(await page.locator(".ct-scrub").isVisible(), false, "Source preview must have just one seek bar");
  await checkPostWidgetStartup(page, "HMB_COLOR_LUT_UI_STATE");
  assert.equal(await page.evaluate(() => !!window.originalCanvas.getContext("webgl2")), true, "Real WebGL2 renderer must compile and draw.");
  assert.equal(await page.evaluate(() => window.glError), 0, "WebGL LUT/video upload must have no GL errors.");
  assert.equal(await page.locator('[data-wipe]').count(), 0);
  assert.equal(await page.locator('[data-action="export_lut"]').count(), 0);
  const echoes = await page.evaluate(async () => {
    const root = document.querySelector('.hmb-color-lut');
    const update = value => window.controller.update({ value, onChange: next => window.publications.push(next) });
    const settle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    update(structuredClone(window.state));
    await settle();
    const observer = new MutationObserver(() => {});
    observer.observe(root, { subtree: true, attributes: true, childList: true, characterData: true });
    const before = window.drawCount;
    for (let i = 0; i < 8; i++) update(i % 2 ? JSON.stringify(window.state) : structuredClone(window.state));
    const writes = observer.takeRecords().length;
    observer.disconnect();
    await settle();
    const redraws = window.drawCount - before;
    // Legacy Generator notifications do not alter LUT permissions or its decoder.
    const state = structuredClone(window.state);
    const selected = root.querySelector('[data-shot-selector] option:checked');
    const label = root.querySelector('[data-text="grade"]').firstChild;
    state.shot_edit_locks = [{ channel_uuid: state.shot.channel_uuid, shot_uuid: state.shot.shot_uuid }];
    update(state);
    const editable = () => !root.querySelector(".cl-grade").inert && !root.querySelector("[data-adjust=exposure]").disabled;
    const during = editable();
    state.shot_edit_locks.length = 0;
    update(state);
    return { writes, redraws, during, after: editable(), decoders: window.media.length,
      retained: selected.isConnected && label.isConnected };
  });
  assert.deepEqual(echoes, { writes: 0, redraws: 0, during: true, after: true, decoders: 1, retained: true });
  const revisionEchoes = await page.evaluate(async () => {
    const root = document.querySelector(".hmb-color-lut");
    const exposure = root.querySelector('[data-adjust="exposure"]');
    const settle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const results = [];
    for (const disabled of [true, false]) {
      const update = () => window.controller.update({disabled,
        value:{...structuredClone(window.state), revision:++window.state.revision},
        onChange: next => window.publications.push(next)});
      update();
      await settle();
      const before = window.drawCount;
      const observer = new MutationObserver(() => {});
      observer.observe(root, {subtree:true, attributes:true, childList:true, characterData:true});
      for (let i=0; i<8; i++) update();
      // The shared lock adapter may restore disabled attributes on complex
      // props. No content, layout, or preview changes during that operation.
      const writes = observer.takeRecords().filter(r => r.attributeName !== "disabled").length;
      observer.disconnect();
      await settle();
      results.push({locked:exposure.disabled, writes, redraws:window.drawCount-before});
    }
    return results;
  });
  assert.deepEqual(revisionEchoes, [{locked:true,writes:0,redraws:0}, {locked:false,writes:0,redraws:0}]);
  const screen = await page.locator('.cl-screen').boundingBox();
  const handle = await page.locator('[data-wipe-handle]').boundingBox();
  await page.mouse.move(handle.x + handle.width / 2, handle.y + handle.height / 2);
  await page.mouse.down();
  await page.mouse.move(screen.x + screen.width * .8, handle.y + handle.height / 2, { steps: 8 });
  await page.mouse.up();
  assert.ok(Math.abs(Number(await page.locator('[data-wipe-handle]').getAttribute('aria-valuenow')) - 80) <= 1);
  await page.locator('[data-wipe-handle]').press('Home');
  assert.equal(await page.locator('[data-wipe-handle]').getAttribute('aria-valuenow'), '0');
  await page.locator('[data-wipe-handle]').press('End');
  assert.equal(await page.locator('[data-wipe-handle]').getAttribute('aria-valuenow'), '100');
  await page.evaluate(() => { window.beforeModeDraw = window.drawCount; });
  await page.locator('[data-view="graded"]').click();
  await page.waitForFunction(() => window.drawCount > window.beforeModeDraw);
  await page.locator('[data-adjust="temperature"]').evaluate((el) => {
    // Capture the baseline and dispatch the edit in one browser task. A queued
    // wipe/mode frame between separate evaluations is not the edited frame.
    window.originalPixels = Array.from(window.lastPixels); window.beforeDraw = window.drawCount;
    el.value = "11"; el.dispatchEvent(new Event("input", { bubbles: true })); el.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await page.waitForFunction(() => {
    if (window.drawCount <= window.beforeDraw) return false;
    let sum = 0;
    window.lastPixels.forEach((value, index) => { if (index % 4 !== 3) sum += Math.abs(value - window.originalPixels[index]); });
    return sum / (window.lastPixels.length * .75) > 2;
  });
  const difference = await page.evaluate(() => {
    let sum = 0, changed = 0;
    window.lastPixels.forEach((value, index) => { if (index % 4 !== 3) { const d = Math.abs(value - window.originalPixels[index]); sum += d; if (d > 2) changed++; } });
    return { mean: sum / (window.lastPixels.length * .75), changed, glError: window.glError, sameCanvas: document.querySelector('[data-preview]') === window.originalCanvas };
  });
  assert.ok(difference.mean > 2, `LUT must visibly change actual decoded pixels: ${JSON.stringify(difference)}`);
  assert.ok(difference.changed > 1000); assert.equal(difference.glError, 0); assert.equal(difference.sameCanvas, true);
  await page.locator("[data-play]").click();
  await page.waitForFunction(() => window.media[0].currentTime > .15);
  assert.equal(await page.locator(".hmb-color-lut[data-hmb-lut-playing]").count(), 1,
    "The editor must detect playback from the detached LUT decoder.");
  await page.locator("[data-play]").click();
  const pausedAt = await page.evaluate(() => window.media[0].currentTime);
  await page.waitForTimeout(120);
  assert.equal(await page.evaluate(() => window.media[0].paused), true);
  assert.equal(await page.locator("[data-hmb-lut-playing]").count(), 0);
  assert.equal(await page.evaluate(() => window.media[0].currentTime), pausedAt, "Paused playback must stop immediately.");
  await page.locator("[data-seek]").evaluate((el) => { el.value = "24"; el.dispatchEvent(new Event("input", { bubbles: true })); });
  await page.waitForFunction(() => !window.media[0].seeking && Math.abs(window.media[0].currentTime - 1) < .005);
  await page.locator("[data-step]").click();
  await page.waitForFunction(() => !window.media[0].seeking && Math.abs(window.media[0].currentTime - 25 / 24) < .005);
  const preview=page.locator(".cl-screen");
  await preview.click({position:{x:74,y:85}});
  await page.waitForFunction(() => !window.media[0].paused);
  assert.equal(await preview.locator("[data-preview-toggle]").getAttribute("data-action"),"pause");
  await preview.click({position:{x:74,y:85}});
  await page.waitForFunction(() => window.media[0].paused);
  assert.equal(await preview.locator("[data-preview-toggle]").getAttribute("data-action"),"play");
  await page.locator("[data-seek]").evaluate(el=>{el.value="25";el.dispatchEvent(new Event("input",{bubbles:true}));});
  await page.waitForFunction(() => !window.media[0].seeking && Math.abs(window.media[0].currentTime - 25 / 24) < .005);
  await preview.focus();
  await page.keyboard.press("ArrowLeft");
  await page.waitForFunction(() => !window.media[0].seeking && Math.abs(window.media[0].currentTime - 1) < .005);
  await page.keyboard.press("ArrowRight");
  await page.waitForFunction(() => !window.media[0].seeking && Math.abs(window.media[0].currentTime - 25 / 24) < .005);
  await page.keyboard.press("Space");
  await page.waitForFunction(() => !window.media[0].paused && window.media[0].currentTime > 1.08);
  await page.keyboard.press("Space");
  assert.ok(await page.evaluate(() => window.media[0].paused));
  await page.locator('[data-seek]').evaluate(el => { el.value = el.max; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.waitForFunction(() => !window.media[0].seeking && window.media[0].currentTime > 2.9);
  await page.locator('[data-play]').click();
  await page.waitForFunction(() => window.media[0].ended);
  await page.locator("[data-hmb-lut-playing]").waitFor({state:"detached"});
  const beforeReplay = await page.evaluate(() => { window.beforeReplayDraws = window.drawCount; return { clears: window.clearCount, mediaCount: window.media.length }; });
  await page.locator('[data-play]').click();
  await page.waitForFunction(() => window.drawCount > window.beforeReplayDraws && window.media[0].currentTime < .5, null, { timeout: 10000 }).catch(async (error) => {
    const state = await page.evaluate(() => ({ draws: window.drawCount, time: window.media[0].currentTime, ended: window.media[0].ended }));
    throw new Error(`End-to-start replay did not decode the beginning: ${JSON.stringify(state)}; ${error.message}`);
  });
  assert.equal(await page.evaluate(() => window.clearCount), beforeReplay.clears, 'End-to-start replay must not clear the preview canvas.');
  assert.equal(await page.evaluate(() => window.media.length), beforeReplay.mediaCount, 'End-to-start replay must reuse the decoded media element.');
  assert.equal(await page.evaluate(() => document.querySelector('[data-preview]') === window.originalCanvas), true, 'End-to-start replay must retain the preview canvas.');
  assert.equal(await page.locator('[data-empty]').evaluate(el => getComputedStyle(el).display), 'none', 'End-to-start replay must not show a loading overlay.');
  await page.locator('[data-play]').click();
  await page.locator('[data-view="compare"]').click();
  assert.equal(await page.locator("[data-language-toggle]").count(), 0);
  assert.equal(await page.locator('[data-text="grade"]').innerText(), "프로젝트 룩 · 샷 보정");
  await page.locator('[data-cut-tab="upload"]').click();
  await page.locator('[data-cut-scope]').selectOption("source");
  assert.equal(await page.locator('[data-text="manual"]').innerText(), "출력 경로 직접 지정");
  await checkInitialLayout('Shot / ko uploader');
  await page.locator('[data-action="export"]').click();
  assert.equal(await page.locator(".hmb-lut-picker [data-project]").isDisabled(), true, "Bound project remains automatic.");
  assert.equal(await page.locator(".hmb-lut-picker .selection input").inputValue(), "Shot 1");
  await page.locator(".hmb-lut-picker [data-upload]").click();
  assert.deepEqual(await page.evaluate(() => { const c = window.publications.at(-1).__hmb_color_lut_command__; return { action: c.action, temperature: c.state.settings.temperature, precision: c.state.settings.precision_version, shot: c.state.shot.shot_uuid }; }), { action: "export_upload", temperature: 2.75, precision: 2, shot: "shot-1" });
  await page.locator('[data-cut-tab="color"]').click();
  for (const key of ['exposure','temperature','contrast','saturation','shadows','highlights']) {
    const slider = page.locator(`[data-adjust="${key}"]`);
    assert.equal(await slider.getAttribute('min'), '-12');
    assert.equal(await slider.getAttribute('max'), '12');
    await slider.press('Home');
    for (let step = -12; step <= 12; step++) {
      assert.equal(await slider.inputValue(), String(step));
      const state = await page.evaluate(() => window.publications.at(-1));
      assert.equal(state.settings[key], step/4, `${key}/${step}: native keyboard value reaches the command state`);
      const label = await page.locator(`[data-value="${key}"]`).innerText();
      assert.equal(label, step === 0 ? '기본' : `${step>0?'+':'−'}${Math.abs(step)} 단계`);
      if (step < 12) await slider.press('ArrowRight');
    }
  }
  const wideScreenshot = path.join(temporary, "color-lut-production-wide.png");
  await page.screenshot({ path: wideScreenshot, fullPage: true });
  const selector = page.locator("[data-shot-selector]");
  assert.deepEqual(await selector.locator("option").allTextContents(), ["Binding", "Only"]);
  await selector.selectOption({label: "Only"});
  assert.equal(await page.locator("[data-empty]").isVisible(), true);
  assert.equal(await page.evaluate(() => window.publications.at(-1).shot.shot_uuid), "");
  await page.evaluate(() => {
    const next = structuredClone(window.publications.at(-1));
    next.revision++; next.claimed_lut_shots = ["shot-1"];
    window.controller.update({ value: next, onChange: value => window.publications.push(value) });
  });
  await selector.selectOption({label: "Binding"});
  assert.equal(await page.evaluate(() => window.publications.at(-1).shot.shot_uuid), "shot-2");
  assert.equal(await page.evaluate(() => document.querySelector('[data-preview]') === window.originalCanvas), true);
  await page.evaluate(() => { const next = structuredClone(window.state); next.revision = window.publications.at(-1).revision + 1; next.shot = { channel_uuid: 'test-channel', shot_uuid: 'shot-2', number: 2, name: 'Shot 2' }; next.source = { ...next.source, shot_uuid: 'shot-2', revision: 'r2', url: location.origin + '/video.mp4?r2' }; window.controller.update({ value: next, onChange: value => window.publications.push(value) }); });
  await page.waitForFunction(() => window.media.length === 2 && window.media[1].readyState >= 2 && document.querySelector('[data-empty]').hidden);
  assert.equal(await page.evaluate(() => window.media[0].getAttribute("src")), null);
  await page.locator("#widget").evaluate((el) => { el.style.width = "430px"; el.style.height = "1100px"; });
  await page.setViewportSize({ width: 480, height: 1160 });
  const narrowScreenshot = path.join(temporary, "color-lut-production-narrow.png");
  await page.screenshot({ path: narrowScreenshot, fullPage: true });
  assert.equal(await page.locator(".hmb-color-lut").evaluate((el) => el.scrollWidth <= el.clientWidth + 1), true, "Narrow node must not overflow horizontally.");
  await page.setViewportSize({width:initialWidth+60, height:initialHeight+60});
  await page.locator('#widget').evaluate((el, size) => {el.style.width=`${size.width}px`;el.style.height=`${size.height}px`;}, {width:initialWidth, height:initialHeight});
  for (const [index, language] of ['ko', 'en'].entries()) {
    await page.evaluate(({language, revision}) => {window.controller.update({value:{...window.state, revision, language, shot:{}, source:{}}, onChange:value=>window.publications.push(value)});}, {language, revision:1000+index});
    assert.equal(await page.locator('.hmb-color-lut').getAttribute('data-language'), 'ko');
    await checkInitialLayout(`Only / ${language}`);
  }
  const heightAllocations = [];
  await page.locator('[data-cut-tab="upload"]').click();
  async function checkHeightAllocation(height, width, label) {
    // Editor 0.127 writes the same allocated height to its overflow-hidden
    // layout row and widget-container. Its global CSS uses border-box sizing.
    await page.locator('#widget').evaluate((container, size) => {
      let row = document.getElementById('allocation-row');
      if (!row) {
        row = document.createElement('div'); row.id = 'allocation-row';
        container.before(row); row.appendChild(container);
      }
      row.style.height = `${size.height}px`; row.style.overflow = 'hidden';
      container.style.height = `${size.height}px`; container.style.width = `${size.width}px`;
    }, {height, width});
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    const allocation = await page.locator('.hmb-color-lut').evaluate(root => {
      const statusNode = root.querySelector('.cl-status');
      const webExport = root.querySelector('[data-action="export"]');
      const action = webExport.hidden ? root.querySelector('[data-export-local]') : webExport;
      // The timeline now sits below output. Both areas must remain reachable
      // even when a narrow host cannot show both controls at the same scroll offset.
      action.scrollIntoView({block:'nearest'});
      const own = root.getBoundingClientRect(), row = root.closest('#allocation-row').getBoundingClientRect();
      const exportButton = action.getBoundingClientRect();
      root.scrollTop = root.scrollHeight;
      const status = statusNode.getBoundingClientRect();
      return {height:own.height, rowHeight:row.height, bottomClip:Math.max(0,own.bottom-row.bottom),
        statusVisible:status.top>=row.top && status.bottom<=row.bottom,
        exportVisible:exportButton.top>=row.top && exportButton.bottom<=row.bottom,
        horizontalOverflow:root.scrollWidth>root.clientWidth+1,
        retainedCanvas:root.querySelector('[data-preview]')===window.originalCanvas};
    });
    assert.equal(allocation.height, height, `${label}: dashboard must fit the allocated height.`);
    assert.equal(allocation.bottomClip, 0, `${label}: host row must not clip the dashboard bottom.`);
    assert.equal(allocation.statusVisible, true, `${label}: scrolling must reach the full status row.`);
    assert.equal(allocation.exportVisible, true, `${label}: scrolling must reach the export control.`);
    assert.equal(allocation.horizontalOverflow, false, `${label}: no horizontal overflow.`);
    assert.equal(allocation.retainedCanvas, true, `${label}: allocation changes retain the preview canvas.`);
    heightAllocations.push({label, ...allocation});
  }
  await checkHeightAllocation(minimumWidgetHeight, initialWidth, 'declared minimum / wide');
  await checkHeightAllocation(minimumWidgetHeight + 48, initialWidth, 'late row and container allocation / wide');
  await checkHeightAllocation(minimumWidgetHeight, 430, 'declared minimum / narrow');
  await page.evaluate(() => window.controller.update({value:{...window.state,revision:1010,language:'en',shot:{},source:{}},onChange:value=>window.publications.push(value)}));
  await checkHeightAllocation(minimumWidgetHeight, initialWidth, 'declared minimum after props update');
  const projectSwitch = await page.evaluate(async () => {
    const before = window.publications.length;
    const slider = document.querySelector('[data-adjust="exposure"]');
    slider.value = '9'; slider.dispatchEvent(new Event('input', { bubbles: true }));
    window.controller.update({ value: { ...window.state, revision: 1020,
      project_id: 'isolated-project-B', project: { name: 'Isolated Project B' }, shot: {}, source: {},
      manual_project: { id: 'isolated-project-B', name: 'Isolated Project B' },
      upload_projects: [{ id: 'isolated-project-B', name: 'Isolated Project B' }],
      settings: { precision_version: 2, enabled: true, exposure: .5 } }, onChange: value => window.publications.push(value) });
    await new Promise(resolve => setTimeout(resolve, 250));
    return { project: document.querySelector('.hmb-color-lut').getAttribute('data-project-id'),
      exposure: document.querySelector('[data-adjust="exposure"]').value,
      latePublications: window.publications.length - before,
      retainedCanvas: document.querySelector('[data-preview]') === window.originalCanvas };
  });
  assert.deepEqual(projectSwitch, { project: 'isolated-project-B', exposure: '2', latePublications: 0, retainedCanvas: true });
  await page.evaluate(() => window.controller.cleanup());
  assert.equal(await page.locator("#widget").innerHTML(), "");
  assert.deepEqual(failures, []);
  console.log(JSON.stringify({ result: "PASS", echoes, initialLayouts, heightAllocations, projectSwitch, realWebGL2: true, difference, decodedPlayback: true, seekFrame: 25, capturedExport: true, retainedCanvas: true, shots: true, screenshots: [wideScreenshot, narrowScreenshot] }, null, 2));
} finally {
  await browser?.close();
  await new Promise((resolve) => server.close(resolve));
}
