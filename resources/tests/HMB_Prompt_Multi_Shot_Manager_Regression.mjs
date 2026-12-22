import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); }
const source = fs.readFileSync(process.env.HMB_PROMPT_TEST_ROOT
  ? path.join(process.env.HMB_PROMPT_TEST_ROOT, "widgets/HMBPromptLibraryScopedBindingWidget.js")
  : new URL("../../widgets/HMBPromptLibraryScopedBindingWidget.js", import.meta.url), "utf8");
const channel = "11111111-1111-4111-8111-111111111111";
const shots = Array.from({ length: 5 }, (_, index) => ({
  channel_uuid: channel, shot_uuid: `22222222-2222-4222-8222-${String(index + 1).padStart(12, "0")}`,
  number: index + 1, name: `asset_custom_${index + 1}`, selected_source_uids: [],
}));
const fixture = {
  multi_shot_enabled: true, shot: shots[0], images: [], videos: [],
  image_asset: { shot_catalog: shots, shot_catalog_routing: {
    publisher_instance_uuid: channel, channel_uuid: channel, generation: 1, metadata_sha256: "a".repeat(64),
  } },
};
const html = `<!doctype html><meta charset="utf-8"><div id="zoom" style="transform-origin:top left"><div id="shell" class="react-flow__node" style="width:1700px;height:1250px;overflow:hidden;position:relative"><div style="height:96px">Native node header</div><div id="legacy-parameter" style="height:1193px;min-height:1193px;max-height:1193px;overflow:hidden"><div id="host" style="width:100%;height:1133px"></div></div></div></div><script type="module">
import mount, * as widget from "/widget.js";
const NativeResizeObserver = window.ResizeObserver;
window.liveResizeObservers = 0;
window.ResizeObserver = class extends NativeResizeObserver {
  constructor(callback) { super(callback); window.liveResizeObservers += 1; this.live=true; }
  disconnect() { if(this.live) { window.liveResizeObservers -= 1; this.live=false; } super.disconnect(); }
};
window.widget = widget;
window.latest = ${JSON.stringify(fixture)};
window.changes = 0;
window.nodeResizeRequests = [];
window.start = (raw) => {
  window.controller?.cleanup();
  const node = document.createElement('div'); node.id = 'host'; node.style.width = '100%';
  document.getElementById('host').replaceWith(node);
  window.host = node;
  window.latest = structuredClone(raw);
  window.props = (value) => ({ value: JSON.stringify(value), disabled: false, onChange(next) {
    const nextState = JSON.parse(next);
    const resize = nextState.__hmb_prompt_node_resize__;
    if (resize) {
      window.nodeResizeRequests.push(resize);
      delete nextState.__hmb_prompt_node_resize__;
    }
    window.latest = nextState; window.changes += 1;
    window.controller.update(window.props(window.latest));
  } });
  window.controller = mount(node, window.props(window.latest));
};
window.start(window.latest);
window.ready = true;
</script>`;
const server = http.createServer((req, res) => {
  res.setHeader("Content-Type", req.url === "/widget.js" ? "text/javascript; charset=utf-8" : "text/html; charset=utf-8");
  res.end(req.url === "/widget.js" ? source : html);
});
await listenBrowserSafeLoopback(server);
const browser = await playwright.chromium.launch({
  ignoreDefaultArgs: ["--hide-scrollbars"],
  args: ["--disable-features=OverlayScrollbar"],
  executablePath: process.env.HMB_PROMPT_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", headless: true,
});
let externalRequests = 0;
const failures = [];

async function checkSectionResizing(page) {
  const groupIds = ["imageSources", "videoSources", "soundSources", "imageText", "videoText"];
  const viewport = page.viewportSize();
  const evidence = [];
  const report = process.env.HMB_PROMPT_SECTION_RESIZE_REPORT;
  const screenshot = process.env.HMB_PROMPT_SECTION_RESIZE_SCREENSHOT;
  await page.setViewportSize({ width: 2750, height: 3450 });
  const mountShell = async (raw, height, scale) => page.evaluate(async ({ raw, height, scale }) => {
    window.controller?.cleanup();
    const original = document.getElementById("shell");
    window.beforeSectionResizeShell ||= original;
    const shell = document.createElement("div");
    shell.id = "shell";
    shell.dataset.id = "prompt-section-resize";
    shell.className = "react-flow__node";
    shell.style.cssText = `width:1700px;height:${height}px;overflow:hidden;position:relative`;
    shell.innerHTML = '<div style="height:96px">Native node header</div><div id="legacy-parameter" style="height:1193px;min-height:1193px;max-height:1193px;overflow:hidden"><div id="host"></div></div>';
    original.replaceWith(shell);
    document.getElementById("zoom").style.transform = `scale(${scale})`;
    window.scrollTo(0, 0);
    window.start(raw);
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  }, { raw, height, scale });
  const measure = () => page.evaluate(() => {
    const shell = document.getElementById("shell");
    const native = shell.getBoundingClientRect();
    const group = shell.querySelector('[data-group-id="videoText"]');
    const vfx = group.getBoundingClientRect();
    const handle = group.querySelector("[data-resize-group]");
    const bar = handle.getBoundingClientRect();
    const middleX = bar.x + bar.width / 2;
    const middleY = bar.y + bar.height / 2;
    const scale = native.height / shell.offsetHeight;
    const heights = Object.fromEntries(Array.from(shell.querySelectorAll("[data-group-id]"),
      (card) => [card.dataset.groupId, card.offsetHeight]));
    return {
      height: shell.offsetHeight, width: shell.offsetWidth, top: native.top,
      padding: (native.bottom - vfx.bottom) / scale,
      vfxVisible: document.elementFromPoint(middleX, middleY) === handle && vfx.bottom <= native.bottom + .5,
      heights, publications: window.changes, nativeCommits: window.nodeResizeRequests.length,
      lastNativeCommit: window.nodeResizeRequests.at(-1) ?? null,
    };
  });
  const drag = async (key, cssDelta, scale, returnToOrigin = false) => {
    const handle = page.locator(`[data-resize-group="${key}"]`);
    const box = await handle.boundingBox();
    assert.ok(box && box.height > 0, key + " has a visible resize handle");
    const x = box.x + box.width / 2;
    const y = Math.round(box.y + box.height / 2);
    assert.equal(await page.evaluate(({ x, y, key }) => document.elementFromPoint(x, y)?.getAttribute("data-resize-group") === key,
      { x, y, key }), true, key + " is hit-testable at the drag origin");
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x, y + cssDelta * scale, { steps: 4 });
    const preview = await measure();
    if (returnToOrigin) await page.mouse.move(x, y, { steps: 4 });
    await page.mouse.up();
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    return { preview, released: await measure() };
  };

  try {
    const problems = [];
    const resizeFixture = await page.evaluate((raw) => {
      const state = window.widget.normalizeState(raw);
      // Begin above all five existing section minimums, so both directions
      // are reachable even when the first gesture is a shrink.
      state.ui.group_heights = { imageSources: 530, imageText: 250, videoSources: 220, soundSources: 262, videoText: 250 };
      return state;
    }, fixture);
    for (const scale of [.5, 1, 1.5]) {
      await mountShell(resizeFixture, 2100, scale);
      const original = await measure();
      assert.ok(original.padding > 100, "The fixture opens from a saved node with real spare space");
      if (screenshot && scale === 1) await page.locator("#shell").screenshot({ path: `${screenshot}-before.png` });
      const untouched = await drag("imageSources", 0, scale);
      if (untouched.released.height !== original.height || untouched.released.nativeCommits !== original.nativeCommits ||
          untouched.released.publications !== original.publications) problems.push(`${scale}x: a press without movement changed geometry/state`);
      const beforeReturn = await measure();
      const returned = await drag("imageSources", 32, scale, true);
      evidence.push({ label: `${scale}x return to origin`, beforeReturn, ...returned });
      if (Math.abs(returned.preview.heights.imageSources - beforeReturn.heights.imageSources - 32) > 1 ||
          returned.released.height !== beforeReturn.height || returned.released.padding !== beforeReturn.padding ||
          returned.released.heights.imageSources !== beforeReturn.heights.imageSources ||
          returned.released.publications !== beforeReturn.publications || returned.released.nativeCommits !== beforeReturn.nativeCommits) {
        problems.push(`${scale}x: returning to the start must restore the original geometry without a commit`);
      }
      for (const key of groupIds) {
        // Both directions must preserve an outer size with room to spare.
        const deltas = scale === 1 ? [-32, 32] : [32, -32];
        for (const cssDelta of deltas) {
          const before = await measure();
          const { preview, released } = await drag(key, cssDelta, scale);
          const label = `${scale}x ${key} ${cssDelta > 0 ? "grow" : "shrink"}`;
          evidence.push({ label, before, preview, released });
          for (const [phase, after] of Object.entries({ preview, released })) {
            if (Math.abs(after.heights[key] - before.heights[key] - cssDelta) > 1 ||
                groupIds.some((other) => other !== key && after.heights[other] !== before.heights[other])) {
              problems.push(`${label} ${phase}: wrong target or sibling height`);
            }
            if (Math.abs(after.top - before.top) > .5 || after.width !== before.width) problems.push(`${label} ${phase}: node top/width moved`);
            if (after.height !== before.height || Math.abs(after.padding - before.padding + cssDelta) > 1 || !after.vfxVisible)
              problems.push(`${label} ${phase}: unexpected shell change or clipped VFX`);
          }
          if (preview.publications !== before.publications || released.publications !== before.publications + 1) {
            problems.push(`${label}: widget state must publish once at pointerup`);
          }
          if (preview.nativeCommits !== before.nativeCommits || released.nativeCommits !== before.nativeCommits) {
            problems.push(`${label}: spare space must not trigger a native resize`);
          }
        }
      }
      const roomy = await measure();
      const beyond = 2 * Math.round((roomy.padding + 48) / 2);
      const undo = await drag("videoText", beyond, scale, true);
      assert.ok(undo.preview.height > roomy.height && undo.preview.vfxVisible);
      assert.deepEqual(undo.released, roomy, "Returning across the bottom edge undoes the preview without a commit");
      const growth = await drag("videoText", beyond, scale);
      evidence.push({ label: `${scale}x overflow`, roomy, ...growth });
      const grown = growth.released;
      assert.ok(grown.height > roomy.height && grown.height < roomy.height + beyond && grown.vfxVisible);
      assert.ok(grown.padding >= 4 && grown.padding <= 64);
      assert.equal(growth.preview.nativeCommits, roomy.nativeCommits);
      assert.equal(grown.nativeCommits, roomy.nativeCommits + 1);
      assert.deepEqual(grown.lastNativeCommit, {width: roomy.width, height: grown.height});
      const { released } = await drag("videoText", -32, scale);
      assert.equal(released.height, grown.height, "Shortening a card leaves spare space");
      assert.equal(released.nativeCommits, grown.nativeCommits);
      assert.ok(Math.abs(released.padding - grown.padding - 32) <= 1);
      if (screenshot && scale === 1) await page.locator("#shell").screenshot({ path: `${screenshot}-after.png` });
      const saved = await page.evaluate(() => JSON.parse(JSON.stringify(window.latest)));
      assert.equal(Object.hasOwn(saved, "__hmb_prompt_node_resize__"), false);
      await mountShell(saved, released.lastNativeCommit?.height ?? released.height, scale);
      const reopened = await measure();
      evidence.push({ label: `${scale}x saved/remount`, released, reopened });
      if (Math.abs(reopened.height - released.height) > 1 ||
          Math.abs(reopened.padding - released.padding) > 1 ||
          groupIds.some((key) => reopened.heights[key] !== released.heights[key]) ||
          !reopened.vfxVisible || reopened.publications !== released.publications || reopened.nativeCommits !== released.nativeCommits) {
        problems.push(`${scale}x saved/remount: persisted height, footer or section geometry changed`);
      }
    }
    if (report) fs.writeFileSync(report, JSON.stringify({ evidence, problems, externalRequests }, null, 2) + "\n");
    assert.deepEqual(problems, [], "All five section handles respect the user-sized native shell");
  } finally {
    await page.evaluate(() => {
      window.controller?.cleanup();
      document.getElementById("shell").replaceWith(window.beforeSectionResizeShell);
      delete window.beforeSectionResizeShell;
    });
    await page.setViewportSize(viewport);
  }
}

try {
  const page = await browser.newPage({ viewport: { width: 1800, height: 1700 }, hasTouch: true });
  page.setDefaultTimeout(8000);
  await page.route("**/*", (route) => {
    if (new URL(route.request().url()).hostname !== "127.0.0.1") { externalRequests += 1; return route.abort(); }
    return route.continue();
  });
  page.on("pageerror", (error) => failures.push(error.message));
  await page.goto(`http://127.0.0.1:${server.address().port}`);
  await page.waitForFunction(() => window.ready);
  assert.deepEqual(await page.locator('#shell').evaluate(shell => ({
    width:parseFloat(shell.style.width),height:parseFloat(shell.style.height),
  })), {width:1700,height:1250}, 'A saved positive 1700×1250 node retains its authored size.');
  if(process.env.HMB_PROMPT_START_SCREENSHOT)await page.screenshot({path:process.env.HMB_PROMPT_START_SCREENSHOT,fullPage:true});
  if(process.env.HMB_PROMPT_START_BOTTOM_SCREENSHOT){
    await page.locator('.center').evaluate(center=>{center.scrollTop=center.scrollHeight;});
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    await page.screenshot({path:process.env.HMB_PROMPT_START_BOTTOM_SCREENSHOT,fullPage:true});
    await page.locator('.center').evaluate(center=>{center.scrollTop=0;});
  }
  assert.equal(await page.locator("[data-prompt-shot]").count(), 5);
  assert.equal(await page.locator("[data-shot-selector]").count(), 0);
  assert.equal(await page.locator(".center").count(), 1);
  assert.equal(await page.locator(".group-card").count(), 5);
  assert.equal(await page.locator(".center.nowheel").count(), 0, "Wheel zoom is blocked by the manager only while its body overflows.");
  assert.deepEqual(await page.locator(".prompt-shot-row b").allTextContents(), shots.map((shot) => shot.name));
  const textKey = await page.locator("[data-text-key]").first().getAttribute("data-text-key");
  const controlCount = await page.locator("textarea, input, select").count();
  const choose = async (index) => {
    const row = page.locator(`[data-prompt-shot="${shots[index].shot_uuid}"]`);
    if (await row.getAttribute("aria-expanded") !== "true") await row.tap();
    await page.waitForFunction((uuid) => window.latest.shot?.shot_uuid === uuid, shots[index].shot_uuid);
  };
  for (let index = 0; index < shots.length; index += 1) {
    await choose(index);
    await page.locator(`[data-text-key="${textKey}"]`).fill(`Prompt_${index + 1} {literal}`);
    await page.waitForFunction(({ key, expected }) => window.latest.text?.[key] === expected,
      { key: textKey, expected: `Prompt_${index + 1} {literal}` });
  }
  for (let index = shots.length - 1; index >= 0; index -= 1) {
    await choose(index);
    const actual = await page.locator(`[data-text-key="${textKey}"]`).inputValue();
    assert.equal(actual, `Prompt_${index + 1} {literal}`);
    assert.equal(await page.locator(".group-card").count(), 5);
    assert.equal(await page.locator("textarea, input, select").count(), controlCount);
    assert.equal(await page.locator(".prompt-shot-row[aria-selected=true]").count(), 1);
    const selectedColor = await page.locator('.prompt-shot-row[aria-selected="true"]').evaluate((tab) => {
      const active = getComputedStyle(tab), number = getComputedStyle(tab.querySelector('.prompt-shot-number'));
      const inactive = getComputedStyle(document.querySelector('.prompt-shot-row[aria-selected="false"]'));
      return {border:active.borderTopWidth,background:active.backgroundImage,inactive:inactive.backgroundImage,
        numberBackground:number.backgroundColor,header:getComputedStyle(document.querySelector('.hmb-dashboard')).getPropertyValue('--hmb-shot-accent').trim(),
        accent:active.getPropertyValue('--row-accent').trim()};
    });
    assert.equal(selectedColor.border, '2px', 'The selected named tab has a clear colored boundary.');
    assert.notEqual(selectedColor.background, selectedColor.inactive);
    assert.notEqual(selectedColor.numberBackground, 'rgba(0, 0, 0, 0)');
    assert.equal(selectedColor.header, selectedColor.accent, 'The header and selected Shot use the same established palette.');
    assert.equal(await page.locator(".prompt-shot-content").getAttribute("data-shot-editor"), shots[index].shot_uuid);
    assert.equal(await page.locator(".prompt-shot-content").evaluate((body) => body.previousElementSibling?.getAttribute("data-prompt-shot")), shots[index].shot_uuid);
  }
  const repeatedTab = await page.evaluate(() => { const before = window.changes; document.querySelector('[data-prompt-shot]').click(); return window.changes-before; });
  assert.equal(repeatedTab, 0, "Clicking the active tab keeps its editor and does not publish a fold.");
  assert.equal(await page.locator(".group-card").count(), 5);
  const oldCollapsed = await page.evaluate(() => { const value=structuredClone(window.latest);value.ui.shot_editor_expanded=false;return value; });
  const single = await page.evaluate(async raw => {
    raw.image_asset.shot_catalog = [raw.shot];
    window.start(raw);
    const active = document.querySelector(".prompt-shot-content");
    const tab = document.querySelector("[data-prompt-shot]");
    const height = active.offsetHeight;
    const before = window.changes;
    for (let i=0; i<4; i++) {
      tab.click();
      window.controller.update(window.props(raw));
      await new Promise(requestAnimationFrame);
      if (document.querySelector(".prompt-shot-content") !== active || active.offsetHeight !== height
          || document.querySelectorAll(".prompt-shot-content").length !== 1
          || document.querySelectorAll('[data-prompt-shot][aria-expanded="true"]').length !== 1) return false;
    }
    return height > 0 && active.dataset.shotEditor === raw.shot.shot_uuid && window.changes === before;
  }, oldCollapsed);
  assert.equal(single, true, "A single legacy Shot stays expanded and stable during first paint and repeated clicks.");
  await page.evaluate((raw) => window.start(raw), oldCollapsed);
  assert.equal(await page.locator(".group-card").count(), 5, "A saved accordion fold cannot hide the new tab editor.");
  await choose(0);
  assert.equal(await page.locator(`[data-text-key="${textKey}"]`).inputValue(), "Prompt_1 {literal}");
  const saved = await page.evaluate(() => structuredClone(window.latest));
  await page.evaluate((raw) => window.start(raw), saved);
  await choose(3);
  assert.equal(await page.locator(`[data-text-key="${textKey}"]`).inputValue(), "Prompt_4 {literal}");
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));

  // Catalog-only changes must retain the live editor DOM and handler, including
  // a newly appended/deleted UUID. The source is backend authority, not a global event.
  const continuity = await page.evaluate(() => {
    const input = window.host.querySelector('[data-text-key]');
    window.editorBefore = input;
    const next = structuredClone(window.latest);
    next.source_sync_revision = (next.source_sync_revision || 0) + 1;
    next.image_asset.shot_catalog[0].name = 'renamed_asset';
    window.latest = next;
    window.controller.update(window.props(next));
    return true;
  });
  assert.equal(continuity, true);
  await page.waitForFunction(() => document.querySelector('.prompt-shot-row b')?.textContent === 'renamed_asset');
  const sameEditor = await page.evaluate(() => window.editorBefore === window.host.querySelector('[data-text-key]'));
  assert.equal(sameEditor, true);
  await choose(0);
  assert.equal(await page.locator(`[data-text-key="${textKey}"]`).inputValue(), "Prompt_1 {literal}");

  const geometry = await page.evaluate(() => {
    const center = document.querySelector('.center');center.scrollTop=center.scrollHeight;
    const dashboard = document.querySelector('.hmb-dashboard').getBoundingClientRect();
    const last = document.querySelector('[data-group-id="videoText"]').getBoundingClientRect();
    return { dashboardBottom: dashboard.bottom, lastBottom: last.bottom,
      lastRowBottom: [...document.querySelectorAll('.prompt-shot-row')].at(-1).getBoundingClientRect().bottom,
      rowColors: [...document.querySelectorAll('.prompt-shot-row')].map((row) => getComputedStyle(row).getPropertyValue('--row-accent').trim()) };
  });
  assert.ok(geometry.lastBottom <= geometry.dashboardBottom + 1, JSON.stringify(geometry));
  assert.ok(geometry.lastRowBottom <= geometry.dashboardBottom + 1, JSON.stringify(geometry));
  assert.deepEqual(geometry.rowColors, ["#F472B6", "#3B82F6", "#10B981", "#8B5CF6", "#EAB308"]);
  for (const [width,height,scale] of [[1100,760,1],[760,540,.5],[980,860,1.5],[1700,1250,1]]) {
    const before = await page.evaluate(() => window.changes);
    await page.evaluate(({width,height,scale})=>{
      const shell=document.querySelector('#shell');shell.style.width=width+'px';shell.style.height=height+'px';
      document.querySelector('#zoom').style.transform='scale('+scale+')';
    },{width,height,scale});
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))));
    const resized=await page.evaluate(()=>{
      const shell=document.querySelector('#shell'),dashboard=document.querySelector('.hmb-dashboard'),center=document.querySelector('.center');
      center.scrollTop=center.scrollHeight;
      const bounds=dashboard.getBoundingClientRect(),native=shell.getBoundingClientRect(),last=document.querySelector('[data-group-id="videoText"]').getBoundingClientRect();
      const tabs=[...document.querySelectorAll('[data-prompt-shot]')].map(tab=>tab.getBoundingClientRect());
      return{bottom:bounds.bottom,nodeBottom:native.bottom,lastBottom:last.bottom,lastTop:last.top,bodyTop:center.getBoundingClientRect().top,
        tabsTop:tabs.map(tab=>Math.round(tab.top)),tabBounds:tabs.map(tab=>({left:tab.left,right:tab.right})),left:bounds.left,right:bounds.right,
        height:parseFloat(shell.style.height),scrollable:center.scrollHeight>center.clientHeight,bodyCount:document.querySelectorAll('.center').length};
    });
    assert.equal(resized.height,height,"Responsive layout must retain the user-selected node height.");
    assert.ok(resized.bottom<=resized.nodeBottom+1,JSON.stringify({width,height,scale,...resized}));
    assert.ok(resized.lastBottom<=resized.bottom+1 && resized.lastTop>=resized.bodyTop-1,JSON.stringify(resized));
    assert.equal(new Set(resized.tabsTop).size,1,"Five named tabs remain together in the upper bar.");
    assert.ok(resized.tabBounds.every(tab=>tab.left>=resized.left-1&&tab.right<=resized.right+1));
    assert.equal(resized.bodyCount,1);assert.equal(resized.scrollable,true);
    assert.equal(await page.evaluate(()=>window.changes),before,"Node resize and canvas zoom are presentation-only.");
    if(width===1100 && process.env.HMB_PROMPT_NARROW_SCREENSHOT) await page.screenshot({path:process.env.HMB_PROMPT_NARROW_SCREENSHOT,fullPage:true});
  }
  const heightSweep = await page.evaluate(async () => {
    const shell = document.querySelector('#shell');
    const center = document.querySelector('.center');
    const card = center.querySelector('[data-group-id="videoText"]');
    shell.style.width = '1600px';
    const rows = [];
    for (const height of [2050, 980, 2050]) {
      shell.style.height = height + 'px';
      await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
      rows.push({ width: card.offsetWidth, overflow: center.scrollHeight > center.clientHeight });
    }
    return rows;
  });
  assert.deepEqual(heightSweep.map(row => row.overflow), [false, true, false]);
  assert.ok(heightSweep[0].width > 0 && heightSweep.every(row => row.width === heightSweep[0].width),
    'Crossing the vertical scroll threshold must not reflow every Prompt row.');
  const customSizeSurvives = await page.evaluate(() => {
    const shell=document.querySelector('#shell');shell.style.width='1120px';shell.style.height='780px';
    for(let index=0;index<10;index+=1)window.controller.update(window.props(structuredClone(window.latest)));
    return {width:parseFloat(shell.style.width),height:parseFloat(shell.style.height)};
  });
  assert.deepEqual(customSizeSurvives,{width:1120,height:780},'Repeated props cannot overwrite a session resize.');
  await choose(4);await choose(0);
  assert.deepEqual(await page.locator('#shell').evaluate(shell=>({width:parseFloat(shell.style.width),height:parseFloat(shell.style.height)})),
    {width:1120,height:780},'Changing the active Shot cannot restore startup dimensions.');
  const remountedSize=await page.evaluate(async()=>{
    window.start(structuredClone(window.latest));
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    const shell=document.querySelector('#shell');return {width:parseFloat(shell.style.width),height:parseFloat(shell.style.height)};
  });
  assert.deepEqual(remountedSize,{width:1120,height:780},'A widget remount on the same workflow shell keeps session resizing.');
  await page.evaluate(()=>{const shell=document.querySelector('#shell');shell.style.width='1700px';shell.style.height='1250px';});
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  const groupHandle=page.locator('[data-resize-group="videoText"]');
  await groupHandle.scrollIntoViewIfNeeded();
  const handleBox=await groupHandle.boundingBox();
  const beforeGroupResize=await page.evaluate(()=>window.changes);
  await page.mouse.move(handleBox.x+handleBox.width/2,handleBox.y+handleBox.height/2);
  await page.mouse.down();await page.mouse.move(handleBox.x+handleBox.width/2,handleBox.y+handleBox.height/2+30,{steps:3});await page.mouse.up();
  await page.waitForFunction(before=>window.changes>before,beforeGroupResize);
  const lowerEdge = await page.locator("#shell").evaluate((shell) => {
    const bounds = shell.getBoundingClientRect();
    const footer = shell.querySelector('[data-group-id="videoText"]').getBoundingClientRect();
    return { height: bounds.height, padding: bounds.bottom - footer.bottom };
  });
  assert.ok(lowerEdge.height > 1250 && lowerEdge.padding >= 4 && lowerEdge.padding <= 64,
    `Resizing VFX in an undersized shell fits its visible footer: ${JSON.stringify(lowerEdge)}`);
  await page.locator(`[data-text-key="${textKey}"]`).focus();
  await page.locator(`[data-text-key="${textKey}"]`).evaluate((input) => {
    input.dispatchEvent(new CompositionEvent("compositionstart", { bubbles: true, data: "한" }));
    input.value = "한글 원문 {literal} 그대로";
    input.dispatchEvent(new InputEvent("input", { bubbles: true, data: "한글", isComposing: true }));
    input.setSelectionRange(3, 7);
    input.dispatchEvent(new CompositionEvent("compositionend", { bubbles: true, data: "한글" }));
  });
  await choose(1);
  assert.equal(await page.locator(`[data-text-key="${textKey}"]`).inputValue(), "Prompt_2 {literal}");
  await choose(0);
  assert.equal(await page.locator(`[data-text-key="${textKey}"]`).inputValue(), "한글 원문 {literal} 그대로");
  await page.waitForFunction((key) => {
    const input = document.querySelector(`[data-text-key="${key}"]`);
    return document.activeElement === input && input.selectionStart === 3 && input.selectionEnd === 7;
  }, textKey);
  assert.equal(await page.evaluate(() => Boolean(window.host.__hmbPromptLibraryCompositionActive)), false);
  await choose(2);
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const idle = await page.evaluate(async () => {
    const changes = window.changes;
    let bodyMutations = 0;
    const observer = new MutationObserver((records) => { bodyMutations += records.length; });
    observer.observe(window.host, { childList: true, subtree: true });
    for (let index = 0; index < 25; index += 1) window.controller.update(window.props(structuredClone(window.latest)));
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    observer.disconnect();
    return { publications: window.changes - changes, bodyMutations };
  });
  assert.deepEqual(idle, { publications: 0, bodyMutations: 0 });
  // Exact repeated state may skip normalization only after canonical equality.
  // Callback/disabled changes and a locally edited draft must still be observed.
  const echoGuards = await page.evaluate(async () => {
    const value=JSON.stringify(window.latest), before=window.changes;
    for(let index=0;index<5;index+=1) window.controller.update(window.props(window.latest));
    const fresh=window.props(window.latest), native=fresh.onChange;
    let freshCalls=0;fresh.onChange=(next)=>{freshCalls+=1;native(next);};
    window.controller.update(fresh);
    const input=window.host.querySelector('[data-text-key]');
    input.value='Fresh callback {exact literal}';input.dispatchEvent(new InputEvent('input',{bubbles:true,data:'Fresh callback'}));
    window.controller.update({...fresh,value});
    const draftSurvived=input.value==='Fresh callback {exact literal}';
    input.dispatchEvent(new FocusEvent('blur',{bubbles:true}));
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    const body=window.host.querySelector('.center');
    window.controller.update({...window.props(window.latest),disabled:true});
    const disabled=window.host.querySelector('.hmb-dashboard').classList.contains('disabled')
      && [...window.host.querySelectorAll('[data-prompt-shot]')].every(tab=>tab.disabled);
    window.controller.update(window.props(window.latest));
    return {draftSurvived,freshCalls,disabled,enabled:![...window.host.querySelectorAll('[data-prompt-shot]')].some(tab=>tab.disabled),
      sameBody:body===window.host.querySelector('.center'),published:window.changes>before};
  });
  assert.equal(echoGuards.draftSurvived,true);assert.ok(echoGuards.freshCalls>=1);
  assert.equal(echoGuards.disabled,true);assert.equal(echoGuards.enabled,true);assert.equal(echoGuards.published,true);
  assert.equal(echoGuards.sameBody,true,'Host disabled changes retain the active editor DOM.');
  const sourceInvalidation=await page.evaluate(async()=>{
    const body=window.host.querySelector('.center');
    for(let index=0;index<5;index+=1)window.controller.update(window.props(window.latest));
    const next=structuredClone(window.latest);next.source_sync_revision+=1;
    next.image_asset.shot_catalog[2].name='source_renamed_after_cached_echo';window.latest=next;
    window.controller.update(window.props(next));
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    return {name:window.host.querySelectorAll('.prompt-shot-row b')[2].textContent,sameBody:body===window.host.querySelector('.center')};
  });
  assert.deepEqual(sourceInvalidation,{name:'source_renamed_after_cached_echo',sameBody:true},'A newer backend source invalidates the identical-echo cache and retains the active editor.');
  const screenshot = process.env.HMB_PROMPT_MANAGER_SCREENSHOT;
  if (screenshot) await page.screenshot({ path: screenshot, fullPage: true });
  const cleanup = await page.evaluate(async()=>{
    const changes=window.changes;window.controller.cleanup();
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    return {observers:window.liveResizeObservers,children:window.host.children.length,publications:window.changes-changes};
  });
  assert.deepEqual(cleanup,{observers:0,children:0,publications:0},"Unmount disconnects the resize observer and leaves no delayed writes.");
  for (const [storedWidth,storedHeight,scale,manager] of [[980,620,.5,true],[2200,1800,1.5,true],[1040,900,.75,false],[0,0,1,true]]) {
    const initialSize=await page.evaluate(async({storedWidth,storedHeight,scale,manager})=>{
      window.controller?.cleanup();
      const previousShell=document.querySelector('#shell'),shell=document.createElement('div');
      shell.id='shell';shell.className='react-flow__node';shell.style.position='relative';
      // Fresh nodes use the captured native header inset. Restored nodes can
      // carry taller stock headers and legacy parameter wrappers.
      const headerHeight = storedHeight ? 96 : 44;
      shell.innerHTML=`<div style="height:${headerHeight}px">Native node header</div><div id="legacy-parameter"><div id="host"></div></div>`;
      previousShell.replaceWith(shell);
      shell.style.minWidth='0px';shell.style.minHeight='0px';shell.style.width=storedWidth+'px';shell.style.height=storedHeight+'px';
      document.querySelector('#zoom').style.transform='scale('+scale+')';
      const raw=storedHeight>0 ? structuredClone(window.latest) : window.widget.normalizeState({multi_shot_enabled: true});
      raw.multi_shot_enabled=manager;
      const wrapper=document.querySelector('#legacy-parameter');wrapper.style.height='1193px';wrapper.style.minHeight='1193px';wrapper.style.maxHeight='1193px';
      if(!manager){raw.ui.group_heights={imageSources:1700,imageText:900,videoSources:800,videoText:700};}
      const before=window.changes;window.start(raw);
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      const center=document.querySelector('.center');center.scrollTop=center.scrollHeight;
      const node=shell.getBoundingClientRect(),dashboard=document.querySelector('.hmb-dashboard').getBoundingClientRect();
      const last=document.querySelector('[data-group-id="videoText"]').getBoundingClientRect();
      const result={width:parseFloat(shell.style.width),height:parseFloat(shell.style.height),minimum:parseFloat(shell.style.minHeight),
        cssWidth:shell.offsetWidth,cssHeight:shell.offsetHeight,visualWidth:node.width,visualHeight:node.height,
        lastVisible:last.bottom<=dashboard.bottom+1&&last.top>=center.getBoundingClientRect().top-1,
        dashboardWithinNode:dashboard.bottom<=node.bottom+1,wrapperWithinNode:wrapper.getBoundingClientRect().bottom<=node.bottom+1,
        dashboardWithinWrapper:dashboard.bottom<=wrapper.getBoundingClientRect().bottom+1,
        storedGroupsPreserved:JSON.stringify(window.latest.ui.group_heights)===JSON.stringify(raw.ui.group_heights),
        publications:window.changes-before};
      if (!storedHeight) {
        result.initialEditorOverflow = center.scrollHeight - center.clientHeight;
        result.initialCardHeights = Array.from(center.querySelectorAll("[data-group-id]"), card => [
          card.dataset.groupId, card.offsetHeight,
        ]);
        result.initialSourceOverflow = ['videoSources','soundSources'].map(key => {
          const body = document.querySelector(`[data-group-id="${key}"] .group-body`);
          return body.scrollHeight - body.clientHeight;
        });
        let wheelReachedCanvas = false;
        shell.addEventListener('wheel', () => { wheelReachedCanvas = true; }, {once:true});
        center.dispatchEvent(new WheelEvent('wheel', {deltaY: 120, bubbles:true}));
        result.wheelReachedCanvas = wheelReachedCanvas;
      }
      if(!manager){
        const hydrated=structuredClone(window.latest);hydrated.multi_shot_enabled=true;window.latest=hydrated;
        window.controller.update(window.props(hydrated));
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        result.afterHydrationHeight=parseFloat(shell.style.height);
        shell.style.width='1120px';shell.style.height='780px';
        for(let index=0;index<5;index+=1)window.controller.update(window.props(structuredClone(window.latest)));
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        result.hydratedUserResize={width:parseFloat(shell.style.width),height:parseFloat(shell.style.height)};
        result.publications=window.changes-before;
      }
      window.controller.cleanup();return result;
    },{storedWidth,storedHeight,scale,manager});
    const expectedWidth=storedWidth>0?storedWidth:1600,expectedHeight=storedHeight>0?storedHeight:1750;
    assert.equal(initialSize.width,expectedWidth);assert.equal(initialSize.height,expectedHeight);
    if(manager)assert.equal(initialSize.minimum,240);
    else assert.equal(initialSize.minimum,Math.min(expectedHeight,1088));
    assert.equal(initialSize.cssWidth,expectedWidth);assert.equal(initialSize.cssHeight,expectedHeight);
    assert.ok(Math.abs(initialSize.visualWidth-expectedWidth*scale)<1,JSON.stringify(initialSize));
    assert.ok(Math.abs(initialSize.visualHeight-expectedHeight*scale)<1,JSON.stringify(initialSize));
    assert.equal(initialSize.lastVisible,true,'The final VFX group remains reachable after cold-load normalization.');
    assert.equal(initialSize.dashboardWithinNode,true);
    assert.equal(initialSize.wrapperWithinNode,true);assert.equal(initialSize.dashboardWithinWrapper,true,'An old SDK widget-height wrapper cannot clip the final editor.');
    assert.equal(initialSize.storedGroupsPreserved,true,'Large stored group heights remain authored state and scroll internally.');
    assert.equal(initialSize.publications,0,'Startup geometry and zoom cause no property/engine publication.');
    if (!storedHeight) {
      assert.deepEqual(initialSize.initialCardHeights, [
        ["imageSources", 500], ["videoSources", 200], ["soundSources", 260],
        ["imageText", 230], ["videoText", 210],
      ], "A fresh empty Prompt retains the capture's five card heights.");
      assert.equal(initialSize.initialEditorOverflow,0,'All five cards fit at the captured size and native header inset.');
      assert.deepEqual(initialSize.initialSourceOverflow,[0,0],'Fresh video and sound cards show their full initial controls.');
      assert.equal(initialSize.wheelReachedCanvas,true,'Fresh Prompt background must pass the wheel to the canvas.');
    }
    if(!manager){
      assert.equal(initialSize.afterHydrationHeight,expectedHeight,'Legacy-to-manager hydration cannot replace saved shell dimensions.');
      assert.deepEqual(initialSize.hydratedUserResize,{width:1120,height:780},'Hydrated legacy nodes retain subsequent user resizing.');
    }
  }
  await checkSectionResizing(page);
  // Team v0.8.61 hid the whole editor while a reopened Prompt waited for
  // the verified ImageAsset catalog. Preserve the same control on recovery.
  await page.evaluate(({ fixture, textKey }) => {
    document.querySelector('#zoom').style.transform = '';
    const raw = window.widget.normalizeState(fixture);
    raw.text[textKey] = 'Saved text during source discovery';
    raw.image_asset.shot_catalog_routing = {};
    window.start(raw);
  }, { fixture, textKey });
  const recoveryField = page.locator(`[data-text-key="${textKey}"]`);
  assert.equal(await page.locator("[data-prompt-shot]").count(), 0, "Unverified catalog cannot create tabs.");
  assert.equal(await page.locator(".prompt-shot-empty").isVisible(), true);
  assert.equal(await recoveryField.isVisible(), true);
  assert.equal(await recoveryField.inputValue(), "Saved text during source discovery");
  await recoveryField.fill("Edited while waiting 한글");
  await page.waitForFunction(key => window.latest.text[key] === "Edited while waiting 한글", textKey);
  await page.evaluate(catalog => {
    window.preRecoveryControl = document.querySelector("[data-text-key]");
    const next = structuredClone(window.latest);
    next.image_asset.shot_catalog_routing = catalog;
    next.source_sync_revision += 1;
    window.latest = next;
    window.controller.update(window.props(next));
  }, fixture.image_asset.shot_catalog_routing);
  await page.waitForFunction(() => document.querySelectorAll("[data-prompt-shot]").length === 5);
  assert.equal(await page.locator(".prompt-shot-empty").count(), 0);
  assert.equal(await page.locator(".center").count(), 1);
  assert.equal(await recoveryField.inputValue(), "Edited while waiting 한글");
  assert.equal(await page.evaluate(() => window.preRecoveryControl === document.querySelector("[data-text-key]")), true);
  assert.equal(await page.locator('[aria-selected="true"]').getAttribute("data-prompt-shot"), shots[0].shot_uuid);
  await page.evaluate(() => {
    window.start({ multi_shot_enabled: true });
  });
  assert.equal(await page.locator("[data-prompt-shot]").count(), 0);
  await recoveryField.fill("Independent draft");
  await page.waitForFunction(key => window.latest.text?.[key] === "Independent draft", textKey);
  await page.evaluate(({ image_asset, shot }) => {
    const next = structuredClone(window.latest);
    next.image_asset = image_asset;
    next.source_sync_revision += 1;
    window.widget.hmbSwitchPromptShot(next, shot.shot_uuid);
    window.latest = next;
    window.controller.update(window.props(next));
  }, fixture);
  await page.waitForFunction(() => document.querySelectorAll("[data-prompt-shot]").length === 5);
  assert.equal(await recoveryField.inputValue(), "Independent draft");
  assert.equal(await page.locator(".center").count(), 1);

  await page.evaluate(raw => window.start(raw), fixture);
  const expandedKeys = ["PROJECT_STYLE_LOOK", "SCENE_CONTEXT", "EMOTION_INTENT", "PRESERVED_TEXT", "VIDEO_VFX"];
  const pencil = key => page.locator(`[data-prompt-expand-text="${key}"]`);
  const panel = key => page.locator(`[data-prompt-expanded-editor="${key}"]`);
  const editor = key => panel(key).locator("textarea");
  const inline = key => page.locator(`textarea[data-text-key="${key}"]`);
  const firstKey = expandedKeys[0];
  const allPanels = page.locator("[data-prompt-expanded-editor]");
  const activePanel = page.locator("[data-prompt-expanded-editor][data-active]");
  const geometryOf = async keys => Object.fromEntries(await Promise.all(keys.map(async key =>
    [key, await panel(key).boundingBox()])));
  const expectActive = async key => {
    assert.equal(await activePanel.count(), 1);
    assert.equal(await activePanel.getAttribute("data-prompt-expanded-editor"), key);
  };
  const raiseViaPencil = async key => {
    if (await activePanel.getAttribute("data-prompt-expanded-editor") !== key) await pencil(key).press("Enter");
    await expectActive(key);
  };
  const dragBy = async (point, dx, dy) => {
    await page.mouse.move(point.x, point.y);
    await page.mouse.down();
    await page.mouse.move(point.x + dx, point.y + dy, { steps: 5 });
    await page.mouse.up();
  };
  const assertHeaderControlGeometry = async () => {
    const controls = await allPanels.locator("[data-prompt-expanded-size], [data-prompt-expanded-close]").evaluateAll(buttons =>
      buttons.map(button => {
        const header = button.closest("header");
        const headerStyle = getComputedStyle(header);
        const headerRect = header.getBoundingClientRect();
        const box = button.getBoundingClientRect();
        const svg = button.querySelector("svg");
        const icon = svg?.getBoundingClientRect();
        const headerContentCenter = (headerRect.top + parseFloat(headerStyle.borderTopWidth) + parseFloat(headerStyle.paddingTop)
          + headerRect.bottom - parseFloat(headerStyle.borderBottomWidth) - parseFloat(headerStyle.paddingBottom)) / 2;
        return {
          buttonSize: [box.width, box.height],
          iconSize: icon ? [icon.width, icon.height] : [],
          iconOffset: icon ? [icon.x + icon.width / 2 - box.x - box.width / 2, icon.y + icon.height / 2 - box.y - box.height / 2] : [],
          headerOffsetY: box.y + box.height / 2 - headerContentCenter,
          iconAriaHidden: svg?.getAttribute("aria-hidden"),
        };
      }));
    assert.equal(controls.length, 10);
    for (const control of controls) {
      assert.deepEqual(control.buttonSize, [38, 38]);
      assert.deepEqual(control.iconSize, [22, 22]);
      assert.deepEqual(control.iconOffset, [0, 0]);
      assert.ok(Math.abs(control.headerOffsetY) <= 0.5, JSON.stringify(control));
      assert.equal(control.iconAriaHidden, "true");
    }
  };

  const pencils = await page.locator("[data-prompt-expand-text]:not([data-prompt-expand-text^='sound:'])").evaluateAll(buttons =>
    buttons.map(button => [button.dataset.promptExpandText, button.offsetWidth, button.offsetHeight]));
  assert.deepEqual(pencils, expandedKeys.map(key => [key, 24, 24]));
  await pencil(firstKey).press("Enter");
  const sharedBar = page.locator(".hmb-prompt-expanded-fields, [data-prompt-expand-shortcut]");
  assert.equal(await sharedBar.count(), 0);
  assert.equal(await pencil(firstKey).getAttribute("aria-expanded"), "true");
  assert.equal(await editor(firstKey).evaluate(field => document.activeElement === field), true);
  const sourceHeight = (await inline(firstKey).boundingBox()).height;
  const initialEditorHeight = (await editor(firstKey).boundingBox()).height;
  // The fixed editor layer uses the layout viewport, excluding native scrollbars.
  const screen = await page.evaluate(() => ({
    width: document.documentElement.clientWidth, height: document.documentElement.clientHeight,
  }));
  assert.ok(initialEditorHeight >= Math.min(sourceHeight * 5, screen.height - 150) - 2,
    `The default expanded editor should target five inline heights. Inline=${sourceHeight}, expanded=${initialEditorHeight}`);
  const firstGeometry = await panel(firstKey).boundingBox();
  assert.ok(Math.abs(firstGeometry.x + firstGeometry.width / 2 - screen.width / 2) <= 1,
    "The first expanded editor opens at the viewport's horizontal center.");
  assert.ok(Math.abs(firstGeometry.y + firstGeometry.height / 2 - screen.height / 2) <= 1,
    "The first expanded editor opens at the viewport's vertical center.");
  const peers = expandedKeys.slice(1);
  for (const key of peers) await pencil(key).press("Enter");
  assert.equal(await allPanels.count(), 5);
  assert.equal(await sharedBar.count(), 0, "Opening all five editors must not add a shared selection bar.");
  assert.equal(await page.locator("[data-prompt-expanded-editor]:visible").count(), 5);
  await assertHeaderControlGeometry();
  assert.deepEqual(await panel(firstKey).boundingBox(), firstGeometry, "Opening other windows must leave the first window in place.");
  const lastKey = expandedKeys.at(-1);
  await expectActive(lastKey);

  const peerGeometry = await geometryOf(peers);
  await pencil(lastKey).press("Enter");
  await expectActive(expandedKeys.at(-2));
  assert.equal(await panel(lastKey).evaluate(root => {
    const level = Number(root.style.zIndex);
    return [...root.parentElement.children].every(peer => peer === root || Number(peer.style.zIndex) > level);
  }), true, "Activating the open field's pencil again sends its topmost window behind all peers.");
  assert.deepEqual(await geometryOf(expandedKeys), { [firstKey]: firstGeometry, ...peerGeometry });
  await raiseViaPencil(lastKey);
  assert.deepEqual(await geometryOf(expandedKeys), { [firstKey]: firstGeometry, ...peerGeometry });
  const overlaps = box => firstGeometry.x < box.x + box.width && firstGeometry.x + firstGeometry.width > box.x
    && firstGeometry.y < box.y + box.height && firstGeometry.y + firstGeometry.height > box.y;
  assert.ok(Object.values(peerGeometry).some(overlaps), "The independent default windows may overlap like desktop windows.");
  const moveBar = panel(firstKey).locator("[data-prompt-expanded-move]");
  const exposed = await moveBar.evaluate(bar => {
    const box = bar.getBoundingClientRect();
    for (let y = Math.max(0, box.top) + 5; y < Math.min(innerHeight, box.bottom) - 5; y += 5) {
      for (let x = Math.max(0, box.left) + 7; x < Math.min(innerWidth, box.right) - 7; x += 7) {
        const top = document.elementFromPoint(x, y);
        if (bar.contains(top) && !top.closest("button")) return { x, y };
      }
    }
    return null;
  });
  assert.ok(exposed, "An older, overlapping titlebar must have an exposed click target.");
  await page.mouse.click(exposed.x, exposed.y);
  await expectActive(firstKey);
  assert.equal(await editor(firstKey).evaluate(field => document.activeElement === field), true,
    "Selecting a window by its titlebar directs typing to that window's textarea.");
  const activeOnTop = await panel(firstKey).evaluate(root => {
    const box = root.getBoundingClientRect();
    return root.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2));
  });
  assert.equal(activeOnTop, true);
  const dx = firstGeometry.x + firstGeometry.width + 70 < screen.width ? 46 : -46;
  const dy = firstGeometry.y + firstGeometry.height + 90 < screen.height ? 38 : -38;
  await dragBy(exposed, dx, dy);
  const moved = await panel(firstKey).boundingBox();
  assert.ok(Math.abs(moved.x - firstGeometry.x - dx) <= 1 && Math.abs(moved.y - firstGeometry.y - dy) <= 1);
  assert.deepEqual([moved.width, moved.height], [firstGeometry.width, firstGeometry.height]);
  assert.deepEqual(await geometryOf(peers), peerGeometry);

  const grip = await panel(firstKey).locator("[data-prompt-expanded-resize]").boundingBox();
  assert.ok(grip);
  await dragBy({ x: grip.x + grip.width / 2, y: grip.y + grip.height / 2 }, -65, -47);
  const resized = await panel(firstKey).boundingBox();
  assert.ok(Math.abs(resized.width - moved.width + 65) <= 1 && Math.abs(resized.height - moved.height + 47) <= 1);
  assert.deepEqual([resized.x, resized.y], [moved.x, moved.y]);
  assert.deepEqual(await geometryOf(peers), peerGeometry);
  const maximize = panel(firstKey).locator("[data-prompt-expanded-size]");
  const closeFirst = panel(firstKey).locator("[data-prompt-expanded-close]");
  const closeLabel = `${await inline(firstKey).getAttribute("aria-label")} 닫기`;
  const sizeGlyph = maximize.locator("svg path");
  const overlappingSquares = "M9 5h10v10M5 9h10v10H5z";
  assert.equal(await sizeGlyph.getAttribute("d"), overlappingSquares);
  assert.equal(await maximize.getAttribute("aria-label"), "최대화");
  assert.equal(await maximize.getAttribute("aria-pressed"), "false");
  assert.equal(await closeFirst.getAttribute("aria-label"), closeLabel);
  await maximize.click();
  const maximized = await panel(firstKey).boundingBox();
  assert.notEqual(await panel(firstKey).getAttribute("data-maximized"), null);
  assert.equal(await maximize.getAttribute("aria-label"), "이전 크기로 복원");
  assert.equal(await maximize.getAttribute("aria-pressed"), "true");
  assert.equal(await closeFirst.getAttribute("aria-label"), closeLabel);
  assert.equal(await sizeGlyph.getAttribute("d"), overlappingSquares, "The approved icon is identical in both size states.");
  await assertHeaderControlGeometry();
  assert.ok(maximized.width >= screen.width - 70 && maximized.height >= screen.height - 150);
  assert.equal(maximized.y, 14, "A maximized editor keeps only the viewport margin above it.");
  assert.equal(await page.locator("[data-prompt-expanded-editor]:visible").count(), 5,
    "Maximizing a window keeps the other windows restored behind it.");
  assert.deepEqual(await geometryOf(peers), peerGeometry);
  await maximize.click();
  assert.equal(await panel(firstKey).getAttribute("data-maximized"), null);
  assert.equal(await maximize.getAttribute("aria-label"), "최대화");
  assert.equal(await maximize.getAttribute("aria-pressed"), "false");
  assert.equal(await sizeGlyph.getAttribute("d"), overlappingSquares);
  assert.deepEqual(await panel(firstKey).boundingBox(), resized, "Restore returns the individually moved and resized bounds.");
  assert.deepEqual(await geometryOf(peers), peerGeometry);
  for (const [index, key] of expandedKeys.entries()) {
    await raiseViaPencil(key);
    assert.equal(await editor(key).getAttribute("maxlength"), await inline(key).getAttribute("maxlength"));
    const value = `확장 입력 ${index + 1} {literal}\n@image1`;
    await editor(key).fill(value);
    assert.equal(await inline(key).inputValue(), value);
    await page.waitForFunction(({ key, value }) => window.latest.text?.[key] === value, { key, value });
  }
  assert.equal(await allPanels.count(), 5, "Editing retains all independently opened panels.");

  const inlineDraft = "원래 입력란에서 쓴 문장";
  await inline(firstKey).evaluate((field, value) => {
    field.value = value;
    field.dispatchEvent(new InputEvent("input", { bubbles: true, data: value }));
  }, inlineDraft);
  assert.equal(await editor(firstKey).inputValue(), inlineDraft);
  await page.waitForFunction(({ key, value }) => window.latest.text?.[key] === value, { key: firstKey, value: inlineDraft });

  const prior = await inline(firstKey).inputValue();
  const composing = await editor(firstKey).evaluate(async (field, key) => {
    const before = window.changes;
    field.dispatchEvent(new CompositionEvent("compositionstart", { bubbles: true, data: "ㅎ" }));
    field.value = "한글 입력 중";
    field.dispatchEvent(new InputEvent("input", { bubbles: true, isComposing: true, data: field.value }));
    await new Promise(resolve => setTimeout(resolve, 40));
    return {
      inline: document.querySelector(`textarea[data-text-key="${key}"]`).value,
      saved: window.latest.text[key],
      publications: window.changes - before,
    };
  }, firstKey);
  assert.deepEqual(composing, { inline: "한글 입력 중", saved: prior, publications: 0 });
  await editor(firstKey).evaluate(field => {
    field.value = "한글 원문\n[Dialogue] 그대로";
    field.dispatchEvent(new CompositionEvent("compositionend", { bubbles: true, data: field.value }));
  });
  const completedText = "한글 원문\n[Dialogue] 그대로";
  await page.waitForFunction(({ key, value }) => window.latest.text?.[key] === value, { key: firstKey, value: completedText });
  assert.equal(await inline(firstKey).inputValue(), completedText);

  const rejectPaneWrite = async () => {
    await page.waitForFunction(key => document.querySelector(`[data-prompt-expanded-editor="${key}"] textarea`)?.readOnly, firstKey);
    const result = await editor(firstKey).evaluate(async (field, key) => {
      const before = window.changes;
      field.value = "must not overwrite the active Shot";
      field.dispatchEvent(new InputEvent("input", { bubbles: true, data: field.value }));
      await new Promise(resolve => setTimeout(resolve, 40));
      return { saved: window.latest.text[key], publications: window.changes - before };
    }, firstKey);
    assert.deepEqual(result, { saved: completedText, publications: 0 });
    assert.equal(await inline(firstKey).inputValue(), completedText);
  };
  await page.evaluate(() => window.controller.update({ ...window.props(window.latest), disabled: true }));
  await rejectPaneWrite();
  await page.evaluate(shot => window.controller.update({
    ...window.props(window.latest), ui_options: { shot_status_revision: 1, shot_edit_locks: [shot] },
  }), shots[0]);
  await page.waitForFunction(() => Boolean(document.querySelector(".prompt-shot-content[data-render-locked]")));
  await rejectPaneWrite();
  await page.evaluate(() => window.controller.update({
    ...window.props(window.latest), ui_options: { shot_status_revision: 2, shot_edit_locks: [] },
  }));
  await page.waitForFunction(key => !document.querySelector(`[data-prompt-expanded-editor="${key}"] textarea`).readOnly, firstKey);
  const finalGeometry = await geometryOf(expandedKeys);
  for (const [index, key] of [...expandedKeys].reverse().entries()) {
    await raiseViaPencil(key);
    if (index === 0) await editor(key).press("Escape");
    else await panel(key).locator("[data-prompt-expanded-close]").click();
    assert.equal(await allPanels.count(), 4 - index);
    assert.equal(await pencil(key).getAttribute("aria-expanded"), "false");
    const remaining = expandedKeys.slice(0, 4 - index);
    assert.deepEqual(await geometryOf(remaining), Object.fromEntries(remaining.map(remainingKey =>
      [remainingKey, finalGeometry[remainingKey]])), "Closing a window must leave the rest in place.");
  }
  assert.equal(await inline(firstKey).inputValue(), completedText);
  for (const key of expandedKeys.slice(1)) {
    await pencil(key).click();
    assert.equal(await panel(key).isVisible(), true);
    await panel(key).locator("[data-prompt-expanded-close]").click();
  }

  await pencil(firstKey).press("Enter");
  await editor(firstKey).evaluate(field => { window.retiredExpandedEditor = field; });
  await choose(1);
  assert.equal(await allPanels.count(), 0);
  const otherShotValue = await inline(firstKey).inputValue();
  await page.evaluate(() => {
    const field = window.retiredExpandedEditor;
    field.value = "stale expanded editor";
    field.dispatchEvent(new InputEvent("input", { bubbles: true, data: field.value }));
    delete window.retiredExpandedEditor;
  });
  assert.equal(await inline(firstKey).inputValue(), otherShotValue);
  await choose(0);
  assert.equal(await inline(firstKey).inputValue(), completedText);
  assert.equal(await pencil(firstKey).getAttribute("aria-expanded"), "false",
    "The outgoing editor must not retain an expanded pencil after a cold Shot switch.");

  const compositionRefresh = await page.evaluate(async (initial) => {
    const key = "SCENE_CONTEXT";
    const original = "저장된 문장";
    const partial = "조합 중인 ㅎ";
    const complete = "완성된 한글 {literal}";
    const getInput = () => window.host.querySelector(`textarea[data-text-key="${key}"]`);
    const cases = [];
    const run = document.createElement("button");
    document.body.append(run);
    for (const runDuringComposition of [false, true]) {
      window.start({ ...initial, text: { [key]: original } });
      const input = getInput();
      input.focus();
      const before = window.changes;
      input.dispatchEvent(new CompositionEvent("compositionstart", { bubbles: true, data: "ㅎ" }));
      input.value = partial;
      input.setSelectionRange(partial.length, partial.length);
      input.dispatchEvent(new InputEvent("input", { bubbles: true, data: "ㅎ", isComposing: true }));
      const newer = structuredClone(window.latest);
      newer.source_sync_revision = (newer.source_sync_revision || 0) + 1;
      newer.image_asset.shot_catalog[1].name = "renamed while composing";
      newer.image_asset.shot_catalog_routing.generation += 1;
      newer.image_asset.shot_catalog_routing.metadata_sha256 = "b".repeat(64);
      window.latest = newer;
      window.controller.update(window.props(newer));
      const seenByRun = [];
      run.onclick = () => seenByRun.push(window.latest.text[key]);
      if (runDuringComposition) run.click();
      await new Promise(resolve => setTimeout(resolve, 60));
      const active = getInput();
      const during = {
        sameInput: active === input, focusRetained: document.activeElement === active,
        caret: active.selectionStart, composing: Boolean(window.host.__hmbPromptLibraryCompositionActive),
        renameApplied: window.host.querySelectorAll(".prompt-shot-row b")[1].textContent === "renamed while composing",
        value: active.value, saved: window.latest.text[key], publications: window.changes - before,
      };
      active.value = complete;
      active.dispatchEvent(new InputEvent("input", { bubbles: true, data: complete, isComposing: true }));
      active.dispatchEvent(new CompositionEvent("compositionend", { bubbles: true, data: complete }));
      run.click();
      await new Promise(resolve => setTimeout(resolve, 60));
      cases.push({ runDuringComposition, during, seenByRun, publications: window.changes - before,
        latestSource: window.latest.source_sync_revision === newer.source_sync_revision });
    }
    run.remove();
    return { cases, original, partial, complete };
  }, fixture);
  assert.deepEqual(compositionRefresh.cases, [false, true].map(runDuringComposition => ({
    runDuringComposition,
    during: {
      sameInput: true, focusRetained: true, caret: compositionRefresh.partial.length, composing: true,
      renameApplied: true, value: compositionRefresh.partial, saved: compositionRefresh.original, publications: 0,
    },
    seenByRun: runDuringComposition
      ? [compositionRefresh.original, compositionRefresh.complete] : [compositionRefresh.complete],
    publications: 1, latestSource: true,
  })), "A catalog refresh must preserve inline composition until the final text can reach Run.");

  assert.equal(externalRequests, 0);
  assert.deepEqual(failures, []);
  console.log("HMB Prompt multi Shot browser: PASS (5 independent touch tabs; overlapping editor windows without a shared selection bar, pointer activation/move/resize, pencil stacking, maximize/restore, live edits, IME, lock/disabled protection, isolated closing and Shot switch; native sizing, VFX, echo guards and no external requests)");
} finally {
  await browser.close();
  await new Promise((resolve) => server.close(resolve));
}
