import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch {
  try { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); }
  catch {
    if (process.env.HMB_PICKER_REQUIRE_BROWSER === "1") throw new Error("Playwright required for compact late allocator verification.");
    console.log("Picker compact late allocator browser regression: SKIP (optional Playwright unavailable)");
    process.exit(0);
  }
}
const executablePath = process.env.HMB_PICKER_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
if (!fs.existsSync(executablePath)) {
  if (process.env.HMB_PICKER_REQUIRE_BROWSER === "1") throw new Error("Browser required for compact late allocator verification.");
  console.log("Picker compact late allocator browser regression: SKIP (optional browser unavailable)");
  process.exit(0);
}
const root = process.env.HMB_PICKER_WIDGET_ROOT || fileURLToPath(new URL("../../", import.meta.url));
const source = fs.readFileSync(path.join(root, "widgets/HMBVideoPickerLibraryWidget_v032.js"));
// Match the recognized Editor allocator shape, including its 32px short row.
// React replaces inline height through CSSStyleDeclaration.height, removing
// an earlier !important declaration. This test uses the complete live factory.
const html = `<!doctype html><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;background:#111;color:white;font-family:Arial}
#canvas{width:1800px;height:1400px;overflow:hidden}
.react-flow__viewport{transform:translate(13px,17px) scale(.9);transform-origin:0 0}
.react-flow__node{position:relative;width:1400px;height:324px;overflow:hidden;background:#090909}
#chrome{height:72px}#stack{position:relative;display:flex;flex-direction:column;height:calc(100% - 72px)}
.flex-shrink-0{flex-shrink:0}.overflow-hidden{overflow:hidden}
#spacer{min-height:0;flex-grow:1;flex-shrink:0;flex-basis:0}
#measurement{position:absolute;left:0;right:0;visibility:hidden;pointer-events:none}
#widget{width:100%;height:252px}
</style><div id="canvas"><div class="react-flow__viewport"><div id="shell" class="react-flow__node"><div id="chrome"></div>
<div id="stack" class="relative flex flex-col h-full px-3 pt-2 bg-card">
<div id="layout-row" class="flex-shrink-0 overflow-hidden" style="height:220px;min-height:17px"><div data-parameter-name="HMB_PICKER_STATE"><div><div id="widget"></div></div></div></div>
<div id="spacer" class="min-h-0 grow shrink-0 basis-0" aria-hidden="true"></div>
<div id="measurement" class="absolute left-0 right-0 pointer-events-none" style="visibility:hidden"></div></div></div></div></div>
<script type="module">
import mount,* as widget from '/widget.js';window.widget=widget;
window.mountPicker=(value)=>{window.current=value;window.publications=[];window.controller=mount(document.getElementById('widget'),{value,onChange:(next)=>window.publications.push(next)});};
window.measure=()=>{const shell=document.getElementById('shell'),row=document.getElementById('layout-row'),root=document.querySelector('.hmbvp');const r=root.getBoundingClientRect(),h=row.getBoundingClientRect(),s=shell.getBoundingClientRect();return {view:root.getAttribute('data-picker-view'),rootHeight:root.offsetHeight,rowHeight:row.offsetHeight,shellHeight:shell.offsetHeight,topInset:Math.round((r.top-s.top)/.9),clippedPx:Math.max(0,r.bottom-Math.min(h.bottom,s.bottom))/.9,rowMinHeight:row.style.getPropertyValue('min-height'),rowMinPriority:row.style.getPropertyPriority('min-height'),rowInlineHeight:row.style.getPropertyValue('height'),rowHeightPriority:row.style.getPropertyPriority('height')};};
window.viewport=()=>({transform:document.querySelector('.react-flow__viewport').style.transform,computedTransform:getComputedStyle(document.querySelector('.react-flow__viewport')).transform,width:innerWidth,height:innerHeight,scrollX,scrollY});
window.ready=true;
</script>`;
const server = http.createServer((req, res) => {
  res.setHeader("Content-Type", req.url === "/widget.js" ? "text/javascript; charset=utf-8" : "text/html; charset=utf-8");
  res.end(req.url === "/widget.js" ? source : html);
});
await listenBrowserSafeLoopback(server);
const origin = `http://127.0.0.1:${server.address().port}`;

function stateFor(shotCount, assetCount) {
  const ids = Array.from({ length: shotCount }, (_unused, i) => `a0000000-0000-4000-8000-${String(i + 1).padStart(12, "0")}`);
  const videoIds = Array.from({ length: assetCount }, (_unused, i) => `video-${i + 1}`);
  return {
    language: "ko", runtime_instance_id: "compact-late-allocator-regression", state_revision: 1,
    shot_publisher_instance_uuid: "11111111-1111-4111-8111-111111111111", channel_uuid: "22222222-2222-4222-8222-222222222222",
    active_picker_shot_uuid: ids[0],
    shot_selections: ids.map((shot_uuid, i) => ({ shot_uuid, number: i + 1, name: `Shot ${i + 1}`, revision: 1 })),
    picker_shots: ids.map((workspace_uuid, i) => ({ workspace_uuid, bound_shot_uuid: workspace_uuid, number: i + 1, name: `Shot ${i + 1}`,
      video_asset_uids: i === 0 ? videoIds : [], selected_video_uids: i === 0 ? videoIds.slice(0, 2) : [] })),
    videos: videoIds.map((video_uid, i) => ({ video_uid, video_path: `C:/diagnostic/clip-${i + 1}.mp4`, label: `clip-${i + 1}.mp4` })),
  };
}

let browser;
const failures = [];
let matrixCases = 0;
try {
  browser = await playwright.chromium.launch({ executablePath, headless: true });
  const page = await browser.newPage({ viewport: { width: 1800, height: 1400 } });
  page.setDefaultTimeout(6000);
  page.on("pageerror", (error) => failures.push(error.message));
  await page.route("**/*", (route) => route.request().url().startsWith(origin) ? route.continue() : route.abort());
  // Record production observer registrations and callbacks. Compact protection
  // must not observe allocator style and continually write it back to React.
  await page.addInitScript(() => {
    window.observerRecords = [];
    for (const name of ["MutationObserver", "ResizeObserver"]) {
      const Original = window[name];
      if (!Original) continue;
      window[name] = class extends Original {
        constructor(callback) {
          const record = { type: name, targets: [], callbacks: 0, disconnected: false };
          super((entries, observer) => { record.callbacks += 1; callback(entries, observer); });
          this.record = record; window.observerRecords.push(record);
        }
        observe(target, options) {
          this.record.targets.push({ id: target.id, options: options || {} });
          return super.observe(target, options);
        }
        disconnect() { this.record.disconnected = true; return super.disconnect(); }
      };
    }
  });
  const settle = async () => {
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(resolve)))));
    await page.waitForTimeout(60);
  };
  const measure = () => page.evaluate(() => window.measure());
  const expectedHeight = (shotCount) => 252 + (shotCount - 1) * 186;
  const checkVisible = (metrics, shotCount, context) => {
    assert.equal(metrics.view, "compact", `${context}: compact view must remain selected.`);
    const minimum = Math.max(360, metrics.topInset + expectedHeight(shotCount));
    assert.ok(metrics.shellHeight >= minimum && metrics.shellHeight <= minimum + 1,
      `${context}: retain the 360px outer minimum without capping taller Shot lists.`);
    assert.equal(metrics.rootHeight, minimum - metrics.topInset, `${context}: the Shot rows must fill the outer minimum.`);
    assert.ok(metrics.rowHeight >= metrics.rootHeight, `${context}: allocator row ${metrics.rowHeight}px clips authored root ${metrics.rootHeight}px.`);
    assert.ok(metrics.clippedPx < 1, `${context}: bottom clipping was ${metrics.clippedPx}px.`);
  };
  const checkObservers = async (context) => {
    const illegal = await page.evaluate(() => window.observerRecords.flatMap((record) => record.targets.filter((target) => {
      if (!["layout-row", "stack", "shell"].includes(target.id)) return false;
      if (record.type === "ResizeObserver") return true;
      return target.options.attributes && (!target.options.attributeFilter || target.options.attributeFilter.includes("style"));
    }).map((target) => ({ type: record.type, ...target }))));
    assert.deepEqual(illegal, [], `${context}: compact allocator protection must not install a host geometry feedback observer.`);
    const first = await page.evaluate(() => window.observerRecords.reduce((sum, record) => sum + record.callbacks, 0));
    await page.waitForTimeout(120);
    const second = await page.evaluate(() => window.observerRecords.reduce((sum, record) => sum + record.callbacks, 0));
    assert.equal(second, first, `${context}: observer callbacks must settle after allocation.`);
  };
  const mount = async (state, earlyRewrite = false) => {
    await page.goto(origin); await page.waitForFunction(() => window.ready);
    const viewport = await page.evaluate(() => window.viewport());
    await page.evaluate(({ state, earlyRewrite, height }) => {
      window.readyViews = [];
      document.addEventListener("hmb-color-lut-header-ready", ({detail}) => {
        if (detail.container.id !== "widget") return;
        const {view, rootHeight} = window.measure();
        window.readyViews.push({view, rootHeight});
      });
      const style = document.getElementById("shell").style;
      const setProperty = style.setProperty.bind(style);
      window.mountHeights = [];
      style.setProperty = (name, value, priority) => {
        if (name === "height" || name === "min-height") window.mountHeights.push(parseFloat(value));
        setProperty(name, value, priority);
      };
      try { window.mountPicker(state); } finally { delete style.setProperty; }
      if (earlyRewrite) document.getElementById("layout-row").style.height = `${height - 32}px`;
    }, { state, earlyRewrite, height: expectedHeight(state.picker_shots.length) });
    await page.waitForFunction(() => document.querySelector('.hmbvp[data-picker-view="compact"]'));
    await settle();
    const {view, rootHeight, shellHeight} = await measure();
    const heights = await page.evaluate(() => window.mountHeights);
    assert.ok(heights.every(height => height <= shellHeight),
      `Compact mount temporarily exceeded the settled shell height: ${heights.join(", ")}`);
    assert.deepEqual(await page.evaluate(() => window.readyViews), [{view, rootHeight}],
      "Publish the native header once at the final compact height, without exposing the expanded bootstrap.");
    return viewport;
  };
  const lateRewrite = async (shotCount) => {
    const immediate = await page.evaluate((height) => {
      document.getElementById("layout-row").style.height = `${height - 32}px`;
      return window.measure();
    }, expectedHeight(shotCount));
    checkVisible(immediate, shotCount, "Late host write before another animation frame");
    assert.equal(immediate.rowHeightPriority, "", "The host assignment must actually replace the earlier important height.");
    await settle(); checkVisible(await measure(), shotCount, "Late host write after settled frames");
  };

  // The integrated canvas mounts all widgets, then echoes the current props
  // before any browser paint. Keep input, the restore snapshot and the hidden
  // measuring copy ready now, but do not flush layout halfway through that turn.
  for (const action of ["echo", "replace", "cleanup", "deleted", "detach", "expand", "measuring"]) {
    await page.goto(origin); await page.waitForFunction(() => window.ready);
    const batch = await page.evaluate(async ({action, initial, latest}) => {
      const shell = document.getElementById("shell"), host = document.getElementById("widget");
      shell.dataset.hmbSizeFloor = "HMBVideoPickerLibrary";
      host.classList.add("widget-container");
      const mirror = document.getElementById("measurement").appendChild(document.createElement("div"));
      const sizing = window.widget.default(mirror, {value:initial});
      let reads = 0, ready = 0, announcedHeight;
      const rect = shell.getBoundingClientRect.bind(shell);
      shell.getBoundingClientRect = () => { reads++; return rect(); };
      const height = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "offsetHeight").get;
      Object.defineProperty(shell, "offsetHeight", {get() { reads++; return height.call(this); }});
      document.addEventListener("hmb-color-lut-header-ready", ({detail}) => {
        if (detail.container !== host) return;
        ready++;
        announcedHeight = shell.style.height;
      });
      window.mountPicker(initial);
      window.controller.update({value:initial});
      const saved = host.__hmbVideoPickerExpandedGeometry?.properties.height.value;
      const immediate = host.querySelectorAll(".compact-shot-row").length;
      if (action === "echo") window.controller.update({value:latest});
      if (action === "replace") {
        window.controller.cleanup();
        host.replaceChildren(); // WidgetLoader clears the host before mounting its successor.
        window.mountPicker(latest);
      }
      if (action === "cleanup") window.controller.cleanup();
      if (action === "deleted") host.__hmbVideoPickerDeleted = true;
      if (action === "detach") shell.remove();
      if (action === "expand") window.widget.hmbSetVideoPickerHybridView(host, true);
      if (action === "measuring") document.getElementById("measurement").appendChild(host);
      const before = {reads, ready, saved, immediate, mirror:mirror.firstElementChild.style.height};
      await Promise.resolve();
      const compact = host.querySelectorAll(".compact-shot-row").length;
      const first = {reads, ready, announcedHeight, compact, shellHeight:shell.style.height};
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const settledHeight = shell.style.height;
      if (action !== "cleanup") window.controller.cleanup();
      sizing.cleanup();
      return {before, first, settledHeight};
    }, {action, initial:{...stateFor(1, 0),expanded_node_size:{width:1790,height:1330}},
      latest:{...stateFor(5, 0),state_revision:2}});
    assert.equal(batch.before.reads, 0, action + ": mount and immediate echo forced shell layout.");
    assert.equal(batch.before.ready, 0, action + ": exposed a pre-fit native header.");
    assert.equal(batch.before.saved, "1330px");
    assert.equal(batch.before.immediate, 1);
    if (action === "echo" || action === "replace") {
      assert.equal(batch.before.mirror, expectedHeight(5) + "px");
      assert.equal(batch.first.compact, 5);
      assert.equal(batch.first.ready, 1);
      assert.equal(batch.first.announcedHeight, expectedHeight(5) + 72 + "px");
      assert.equal(batch.settledHeight, batch.first.announcedHeight);
    } else {
      assert.equal(batch.first.reads, 0, action + ": a retired fit measured the shell.");
      assert.equal(batch.first.ready, 0, action + ": a retired fit announced readiness.");
      assert.equal(batch.first.shellHeight, "");
      assert.equal(batch.settledHeight, "", action + ": a later frame resized the retired shell.");
    }
  }

  for (let shotCount = 1; shotCount <= 5; shotCount += 1) {
    for (const assetCount of [0, 1, 2, 10]) {
      const state = stateFor(shotCount, assetCount);
      const context = `${shotCount} Shot(s), ${assetCount} video(s)`;
      const viewport = await mount(state, true);
      assert.equal(await page.locator('[data-picker-shot-row][data-picker-shot-layout="compact"]').count(), shotCount, `${context}: every requested Shot must render.`);
      assert.equal(await page.locator('.compact-shot-asset[data-video-uid]').count(), assetCount, `${context}: all fixture videos must render in their owning Shot.`);
      checkVisible(await measure(), shotCount, `${context}: cold mount with early host rewrite`);
      await lateRewrite(shotCount);
      await checkObservers(context);
      assert.deepEqual(await page.evaluate(() => window.viewport()), viewport, `${context}: fitting cannot change the canvas viewport.`);
      await page.evaluate(() => window.controller.cleanup());
      assert.deepEqual(await page.evaluate(() => {
        const row = document.getElementById("layout-row");
        return { value: row.style.getPropertyValue("min-height"), priority: row.style.getPropertyPriority("min-height") };
      }), { value: "17px", priority: "" }, `${context}: cleanup must restore the original host minimum.`);
      matrixCases += 1;
    }
  }

  for (const [shotCount, assetCount, savedWidth, savedHeight] of [[1, 2, 1400, 1151], [5, 10, 1770, 1330]]) {
    const state = {...stateFor(shotCount, assetCount), expanded_node_size:{width:savedWidth, height:savedHeight}};
    for (const [index, shot] of state.picker_shots.entries()) {
      shot.video_asset_uids = state.videos.slice(index * 2, index * 2 + 2).map(video => video.video_uid);
      shot.selected_video_uids = [...shot.video_asset_uids];
    }
    const viewport = await mount(state);
    await lateRewrite(shotCount);
    const shellWidth = () => page.locator("#shell").evaluate(node => node.offsetWidth);
    const content = () => page.locator('[data-picker-shot-row][data-picker-shot-layout="compact"]').evaluateAll(rows =>
      rows.map(row => [row.dataset.pickerShotRow, ...Array.from(row.querySelectorAll(".compact-shot-asset[data-video-uid]"),
        asset => asset.dataset.videoUid)]));
    const expectedRows = state.picker_shots.map(shot => [shot.workspace_uuid, ...shot.video_asset_uids]);
    for (let cycle = 0; cycle < 5; cycle++) {
      assert.deepEqual(await content(), expectedRows, "Every compact Shot must retain its own cards.");
      assert.equal(await shellWidth(), 1600);
      await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent("dblclick");
      await page.waitForFunction(() => document.querySelector('.hmbvp[data-picker-view="expanded"]'));
      await settle();
      const expanded = await measure();
      assert.equal(await shellWidth(), Math.max(1600,savedWidth));
      assert.equal(expanded.shellHeight, Math.max(1200,savedHeight));
      assert.notEqual(expanded.rowMinHeight, `${expectedHeight(shotCount)}px`, "Expanded authoring must release the compact minimum.");
      assert.ok(expanded.rowHeight > expectedHeight(shotCount), "Expanded authoring must receive its full host row.");
      await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent("dblclick");
      await page.waitForFunction(() => document.querySelector('.hmbvp[data-picker-view="compact"]'));
      await settle(); await lateRewrite(shotCount);
      assert.equal(await shellWidth(), 1600);
      assert.deepEqual(await content(), expectedRows, "A round trip cannot change video ownership or order.");
    }
    await checkObservers("Expanded -> compact lifecycle");
    assert.deepEqual(await page.evaluate(() => window.viewport()), viewport, "View transitions cannot move the canvas viewport.");
    await page.evaluate(() => window.controller.cleanup());
    assert.equal(await page.evaluate(() => document.getElementById("layout-row").style.minHeight), "17px", "Transition cleanup restores the original host minimum.");
    // JSON persistence is a fresh factory mount with the same saved props.
    await mount(JSON.parse(JSON.stringify(state)), true);
    await lateRewrite(shotCount);
    await page.evaluate(() => window.controller.cleanup());
    assert.equal(await page.evaluate(() => document.getElementById("layout-row").style.minHeight), "17px", "Reload cleanup restores the original host minimum.");
  }

  for (const refreshProtection of [false, true]) {
    await mount(stateFor(1, 2));
    await page.evaluate((refreshProtection) => {
      const row = document.getElementById("layout-row");
      row.style.setProperty("min-height", "19px");
      if (refreshProtection) window.widget.hmbApplyVideoPickerCompactGeometry(document.getElementById("widget"), 252);
    }, refreshProtection);
    if (refreshProtection) {
      const metrics = await measure();
      assert.equal(metrics.rowMinHeight, "288px");
      assert.equal(metrics.rowMinPriority, "important");
    }
    await page.evaluate(() => window.controller.cleanup());
    assert.equal(await page.evaluate(() => document.getElementById("layout-row").style.minHeight), "19px", "Cleanup preserves a newer host-authored minimum, including after protection refresh.");
  }

  const state = stateFor(5, 10);
  const viewport = await mount(state);
  const originalShellHeight = (await measure()).shellHeight;
  await page.evaluate(() => {
    const shell = document.getElementById("shell"), host = document.getElementById("widget");
    const box = document.querySelector(".hmbvp-clip"), root = document.querySelector(".hmbvp");
    const row = document.getElementById("layout-row"), spacer = document.getElementById("spacer");
    const reads = [], writes = [];
    const {get: readOffsetHeight} = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "offsetHeight");
    for (const element of [shell, host]) {
      const readRect = element.getBoundingClientRect.bind(element);
      element.getBoundingClientRect = () => { reads.push(`${element.id}.bounds`); return readRect(); };
      Object.defineProperty(element, "offsetHeight", {
        get() { reads.push(`${element.id}.height`); return readOffsetHeight.call(element); },
      });
    }
    for (const element of [shell, host, box, root, row, spacer]) {
      const style = element.style, write = style.setProperty.bind(style);
      style.setProperty = (property, value, priority) => {
        if (["height", "min-height", "max-height", "width", "min-width", "max-width", "flex"].includes(property)) {
          writes.push(`${element.id || element.className}.${property}`);
        }
        return write(property, value, priority);
      };
    }
    window.geometryActivity = {reads, writes};
    const shots = Array.from(root.querySelectorAll("[data-picker-shot-activate]"));
    for (const index of [1, 2, 3, 4, 1]) shots[index].click();
    // A same-size host echo reaches the regional update path before the last
    // publication settles. It must not make the compact box measure again.
    window.controller.update({value:{...window.current, state_revision:2}, onChange:(next)=>window.publications.push(next)});
  });
  await settle();
  const activity = await page.evaluate(() => window.geometryActivity);
  assert.deepEqual({reads:activity.reads.length, writes:activity.writes.length}, {reads:0, writes:0},
    "A same-height Shot activation, stale echo, or settled pass touched fixed geometry.");
  assert.equal(await page.locator('[data-picker-shot-activate][aria-pressed="true"]').getAttribute("data-picker-shot-activate"),
    state.picker_shots[1].workspace_uuid, "Fast Shot changes must preserve the last local selection.");
  assert.equal((await measure()).shellHeight, originalShellHeight);
  assert.deepEqual(await page.evaluate(() => window.viewport()), viewport);

  const heightOnlyUpdates = await page.evaluate(() => {
    const host = document.getElementById("widget");
    const latest = window.publications.at(-1) || window.current;
    return ["965px", "1012px", "970.5px"].map((height, index) => {
      host.style.setProperty("height", height);
      window.geometryActivity.reads.length = 0;
      window.geometryActivity.writes.length = 0;
      window.controller.update({
        value:{...latest,state_revision:80+index,state_writer:"python",project_name:`Allocator height ${height}`},
        onChange:(next)=>window.publications.push(next),
      });
      const reads = [...window.geometryActivity.reads];
      const writes = [...window.geometryActivity.writes];
      return {height:host.style.height,reads,writes,metrics:window.measure()};
    });
  });
  for (const result of heightOnlyUpdates) {
    assert.equal(result.height, "auto", "An ordinary raw holder height is repaired immediately.");
    assert.deepEqual(result.reads, [], "A height-only allocator write must not remeasure compact chrome.");
    assert.deepEqual(result.writes, ["widget.height"], "A height-only allocator write must only restore the raw holder height.");
    assert.equal(result.metrics.shellHeight, originalShellHeight);
    checkVisible(result.metrics, 5, "Back-to-back raw holder height restoration before paint");
  }

  // Same-height updates still repair changes to the host allocator or chrome.
  const repaired = await page.evaluate(() => {
    const row = document.getElementById("layout-row");
    const host = document.getElementById("widget"), clip = document.querySelector(".hmbvp-clip");
    const root = document.querySelector(".hmbvp"), chrome = document.getElementById("chrome");
    const latest = window.publications.at(-1) || window.current;
    const regionUpdate = (revision) => window.controller.update({
      value:{...latest,state_revision:revision,project_name:`Host rewrite ${revision}`},
      onChange:(next)=>window.publications.push(next),
    });
    row.style.setProperty("min-height", "19px");
    regionUpdate(99);
    const minimum = row.style.minHeight;
    host.style.setProperty("overflow", "hidden");
    clip.style.setProperty("overflow", "visible");
    root.style.setProperty("box-sizing", "content-box");
    regionUpdate(100);
    const hostOverflow = host.style.overflow, clipOverflow = clip.style.overflow, rootBoxSizing = root.style.boxSizing;
    chrome.style.setProperty("height", "93px");
    chrome.textContent = "A taller native header";
    regionUpdate(101);
    const shellHeight = window.measure().shellHeight;
    const label = document.createElement("div");
    label.style.cssText = "width:60px;line-height:20px";
    label.textContent = "Shot";
    chrome.style.height = "auto";
    chrome.replaceChildren(label);
    regionUpdate(102);
    const shortLabelHeight = window.measure().shellHeight;
    label.textContent = "A longer native label";
    regionUpdate(103);
    const labelGrowth = window.measure().shellHeight - shortLabelHeight;
    return {minimum,hostOverflow,clipOverflow,rootBoxSizing,shellHeight,labelGrowth};
  });
  const {shellHeight:repairedShellHeight, labelGrowth, ...repairedStyles} = repaired;
  assert.deepEqual(repairedStyles,{minimum:`${expectedHeight(5)}px`,hostOverflow:"visible",clipOverflow:"hidden",
    rootBoxSizing:"border-box"});
  assert.ok(Math.abs(repairedShellHeight - originalShellHeight - 21) <= 1,
    "The shell must accommodate a taller native header at the current canvas scale.");
  assert.ok(labelGrowth >= 19, "New wrapping native label text must remeasure the chrome without changing allocator identity.");
  await settle();
  checkVisible(await measure(), 5, "Same-height regional update after host rewrite");
  await page.evaluate(() => window.controller.cleanup());
  assert.equal(await page.evaluate(() => document.getElementById("layout-row").style.minHeight), "19px");

  const changingViewport = await mount(stateFor(4, 10));
  for (const [shotCount, revision] of [[5, 2], [3, 3], [1, 4], [2, 5], [5, 6], [1, 7]]) {
    const incoming = {...stateFor(shotCount, 10), state_revision:revision, state_writer:"python"};
    const immediate = await page.evaluate((value) => {
      window.controller.update({value, onChange:(next)=>window.publications.push(next)});
      return window.measure();
    }, incoming);
    checkVisible(immediate, shotCount, "Shot count changed before paint");
    await settle();
    checkVisible(await measure(), shotCount, "Shot count changed after allocator settled");
  }
  assert.deepEqual(await page.evaluate(() => window.viewport()), changingViewport);
  await page.evaluate(() => window.controller.cleanup());

  // The 360px floor leaves 65px to distribute under the short native header.
  // Revisit the same header after larger allocations to catch feedback loops.
  for (const count of [1, 2, 3, 4, 5]) {
    await mount(stateFor(count, 10));
    let revision = 10;
    for (const inset of [43, 108, 72, 132, 43]) {
      const dimensions = await page.evaluate(({inset, revision}) => {
        document.getElementById("chrome").style.height = inset + "px";
        document.getElementById("stack").style.height = "calc(100% - " + inset + "px)";
        const value = {...window.current, state_revision: revision, project_name: "Inset " + revision};
        window.controller.update({value});
        const rows = [...document.querySelectorAll(".compact-shot-row")];
        const strip = rows[0].querySelector(".compact-shot-assets");
        const thumb = strip.querySelector(".compact-shot-thumb");
        const card = strip.querySelector(".compact-shot-slot");
        const box = thumb.getBoundingClientRect();
        strip.dispatchEvent(new WheelEvent("wheel", {bubbles: true, cancelable: true, deltaY: strip.scrollWidth}));
        const last = strip.querySelector(".compact-shot-slot:last-child").getBoundingClientRect();
        const endVisible = last.right <= strip.getBoundingClientRect().right + 1;
        strip.scrollLeft = 0;
        return {
          met: window.measure(), model: window.widget.hmbVideoPickerCompactMeasurementHeight(value),
          heights: rows.map(row => row.offsetHeight), ratio: box.width / box.height,
          stripHeight: strip.offsetHeight, cardHeight: card.offsetHeight, previewHeight: thumb.offsetHeight,
          canScroll: strip.scrollWidth > strip.clientWidth, endVisible,
          overflow: strip.scrollHeight - strip.clientHeight,
        };
      }, {inset, revision: ++revision});
      checkVisible(dimensions.met, count, "Header change before paint");
      const slack = Math.max(0, 360 - expectedHeight(count) - inset);
      assert.equal(dimensions.model, expectedHeight(count), "Display fill cannot feed back into measurement.");
      assert.deepEqual(dimensions.heights, Array(count).fill(180 + slack / count));
      assert.equal(dimensions.stripHeight, 132 + slack);
      assert.equal(dimensions.cardHeight, 113 + slack);
      assert.equal(dimensions.previewHeight, 73 + slack);
      assert.ok(Math.abs(dimensions.ratio - 16 / 9) < .001, "The entire preview must stay 16:9.");
      assert.ok(dimensions.endVisible && dimensions.overflow <= 1, "The final card and label must be reachable.");
      if (slack >= 36) assert.ok(dimensions.canScroll, "Large cards must scroll horizontally.");
      await settle();
      assert.equal((await measure()).shellHeight, dimensions.met.shellHeight, "Settling cannot grow the shell.");
    }
    await checkObservers("Compact repeated header fit");
    await page.evaluate(() => window.controller.cleanup());
  }
  assert.deepEqual(failures, [], "Complete widget mounts and view transitions must not produce browser errors.");
  console.log(`Picker compact late allocator browser regression: PASS (${matrixCases} cold mount cases, zero same-height geometry reads/writes, allocator drift repair, 1-5 Shots x 0/1/2/10 videos, early/late allocator writes, expanded/compact, save/reload, minimum restoration, 25 header fits, 16:9 cards, wheel to last card, no host feedback or viewport changes).`);
} finally {
  await browser?.close();
  await new Promise((resolve) => server.close(resolve));
}
