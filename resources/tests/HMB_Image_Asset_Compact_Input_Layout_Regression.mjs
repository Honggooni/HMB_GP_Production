import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { nativeTestBrowserPath, nativeTestPlaywright } from "./_hmb_native_editor_fixture.mjs";

const source = fs.readFileSync(process.env.HMB_IMAGE_ASSET_LAYOUT_WIDGET_SOURCE
  || new URL("../../widgets/HMBImageAssetLibraryWidget.js", import.meta.url), "utf8");
const widgetUrl = `data:text/javascript;base64,${Buffer.from(source).toString("base64")}`;
const widget = await import(widgetUrl);

function fixture(zoom = 1) {
  let serial = 0;
  const frames = new Map(), mutations = [], resizes = [];
  const view = {
    requestAnimationFrame(fn) { const id = ++serial; frames.set(id, fn); return id; },
    cancelAnimationFrame(id) { frames.delete(id); },
    MutationObserver: class {
      constructor(fn) { this.fn = fn; this.active = true; mutations.push(this); }
      observe() {}
      disconnect() { this.active = false; }
    },
    ResizeObserver: class {
      constructor(fn) { this.fn = fn; this.active = true; this.targets = new Set(); resizes.push(this); }
      observe(el) { this.targets.add(el); }
      unobserve(el) { this.targets.delete(el); }
      disconnect() { this.active = false; this.targets.clear(); }
    },
  };
  function element(name, parent = null, height = "auto") {
    const styles = new Map([["height", { value: height, priority: "" }]]);
    const el = {
      name, tagName: "DIV", className: name, parentElement: parent, children: [],
      ownerDocument: { defaultView: view }, attributes: new Map(), offsetWidth: 1500,
      // Several wrappers share the same positioned offsetParent in Griptape.
      offsetTop: 120, offsetParent: null, writes: 0,
      style: {
        getPropertyValue(key) { return styles.get(key)?.value || ""; },
        getPropertyPriority(key) { return styles.get(key)?.priority || ""; },
        setProperty(key, value, priority) { el.writes++; styles.set(key, { value, priority }); },
        removeProperty(key) { styles.delete(key); },
      },
      getAttribute(key) { return el.attributes.get(key) || ""; },
      hasAttribute(key) { return el.attributes.has(key); },
      contains(target) { return target === el || el.children.some(child => child.contains(target)); },
      getBoundingClientRect() { return { top: 20, width: 1500 * zoom, height: el.offsetHeight * zoom }; },
      querySelector() { return null; },
    };
    Object.defineProperty(el, "offsetHeight", { get() { return parseFloat(styles.get("height")?.value) || 0; } });
    parent?.children.push(el);
    return el;
  }
  const node = element("react-flow__node", null, "980px");
  node.attributes.set("data-id", "HMBImageAssetLibrary");
  node.style.setProperty("min-height", "560px", "");
  node.style.setProperty("width", "1500px", "");
  const body = element("body", node, "880px");
  const native = element("IMAGE_IMPORT_IN", body, "32px");
  const row = element("widget-row", body, "760px");
  const host = element("widget-container", row, "760px");
  const root = element("hmb-image-assets", host, "680px");
  const top = element("top", root, "58px");
  const summary = element("summary", root, "100px");
  summary.scrollHeight = 100;
  for (const el of [body, row, host, root]) el.offsetParent = node;
  let chrome = 120, updates = 0;
  root.getBoundingClientRect = () => ({ top: 20 + chrome * zoom, width: 1500 * zoom, height: root.offsetHeight * zoom });
  host.querySelector = selector => selector === ".hmb-image-assets" ? root
    : selector === "[data-library-compact-summary]" ? summary
      : selector === ".top[data-library-toggle-surface='header']" ? top : null;
  host.__hmbImageAssetCompact = true;
  host.__hmbImageAssetUpdateNodeInternals = () => updates++;
  const height = () => node.style.getPropertyValue("height");
  const fire = target => mutations.filter(m => m.active).forEach(m => m.fn([{ target }]));
  const resize = () => resizes.filter(r => r.active).forEach(r => r.fn([]));
  const flush = () => { const jobs = [...frames.values()]; frames.clear(); jobs.forEach(fn => fn()); };
  return { node, body, native, row, host, root, summary, height, fire, resize, flush, frames, mutations, resizes,
    element, setChrome(value) { chrome = value; }, updates: () => updates };
}

// The old implementation fixes chrome at compact entry, and also counts each
// ancestor's offsetTop even when the positioned offsetParent is the same node.
for (const zoom of [0.25, 0.5, 1, 1.5, 2]) {
  const f = fixture(zoom);
  widget.hmbSetImageAssetCompactShellGeometry(f.host, true);
  assert.equal(f.height(), "280px", `Correct compact height at canvas zoom ${zoom}`);
  assert.equal(f.updates(), 1);
  assert.equal(f.node.style.getPropertyValue("width"), "1500px");
  for (let round = 0; round < 20; round++) {
    f.setChrome(360); f.fire(f.native); f.fire(f.native); f.resize();
    assert.equal(f.frames.size, 1, "Native changes coalesce to one animation frame");
    f.flush(); assert.equal(f.height(), "520px", "Open import rows must fit above the compact widget");
    f.setChrome(120); f.fire(f.body); f.flush();
    assert.equal(f.height(), "280px", "Collapse must remove the unused black tail");
  }
  const before = f.updates(), writes = f.node.writes;
  f.fire(f.node); f.resize(); f.flush(); f.resize(); f.flush();
  assert.equal(f.updates(), before, "Stable measurements must not start a host update loop");
  assert.equal(f.node.writes, writes, "Unchanged CSS must not retrigger mutation observers");
  f.fire(f.root);
  assert.equal(f.frames.size, 0, "Thumbnail/widget DOM churn must not trigger host geometry work");
  f.summary.scrollHeight = 620; f.resize(); f.flush();
  assert.equal(f.height(), "800px", "All five compact Shot rows must fit");
  // A React row replacement gets its own geometry snapshot and observation.
  const replacement = f.element("new-row", f.body, "740px");
  f.row.children = []; replacement.children.push(f.host); f.host.parentElement = replacement;
  f.fire(f.body); f.flush();
  assert.equal(replacement.style.getPropertyValue("height"), "auto");
  assert.ok(f.resizes[0].targets.has(replacement));
  assert.ok(!f.resizes[0].targets.has(f.row) || f.body.children.includes(f.row));
  f.fire(f.native); assert.equal(f.frames.size, 1);
  widget.hmbSetImageAssetCompactShellGeometry(f.host, false);
  assert.equal(f.frames.size, 0, "Expand/unmount cancels pending callbacks");
  assert.ok(f.mutations.every(m => !m.active));
  assert.ok(f.resizes.every(r => !r.active));
  assert.equal(f.host.__hmbImageAssetCompactGeometryObserver, undefined);
  assert.equal(f.height(), "980px");
  assert.equal(f.node.style.getPropertyValue("min-height"), "560px");
  assert.equal(f.host.style.getPropertyValue("height"), "760px");
  assert.equal(replacement.style.getPropertyValue("height"), "740px");
}
console.log("PASS ImageAsset compact input layout: 5 zoom levels, 100 open/close cycles, five Shot rows, wrapper replacement, no update loop, exact cleanup.");

// The SDK editor supplies a retained outer node height separately from the
// explicit ui_options height of its custom Widget renderer. Start with that
// mismatch, as a saved workflow can reopen with an older, taller node frame.
const reportDir = process.env.HMB_IMAGE_ASSET_LAYOUT_REPORT_DIR;
if (reportDir) fs.mkdirSync(reportDir, { recursive: true });
const browser = await nativeTestPlaywright().chromium.launch({ executablePath: nativeTestBrowserPath(), headless: true });
try {
  const page = await browser.newPage({ viewport: { width: 1600, height: 1740 } });
  let externalRequests = 0;
  const pageErrors = [];
  page.on("pageerror", error => pageErrors.push(error.message));
  await page.route("**/*", route => { externalRequests += 1; return route.abort(); });
  await page.setContent(`<!doctype html><style>
    body{margin:12px;background:#181c25;color:#b8c6d9;font:14px system-ui}
    .react-flow__viewport{transform-origin:0 0}
    .react-flow__node{position:relative;isolation:isolate;box-sizing:border-box;width:1468px;background:#08090b;border:1px solid #81929c;border-radius:10px;overflow:hidden}
    .node-header{height:45px;padding:8px;box-sizing:border-box}
    .node-content{height:calc(100% - 45px)}
    .node-body{position:relative;padding:0 10px 10px;box-sizing:border-box}
    .legacy-parameter{display:flex;flex-direction:column;width:100%;min-height:0}
    .native-input{box-sizing:border-box;height:32px;padding:4px;border-top:1px solid #384456}
    .flex{display:flex}.flex-col{flex-direction:column}.w-full{width:100%}.h-full{height:100%}.min-h-0{min-height:0}
    .flex-shrink-0,.shrink-0{flex-shrink:0}.grow{flex-grow:1}.basis-0{flex-basis:0}.overflow-hidden{overflow:hidden}
    .absolute{position:absolute}.left-0{left:0}.right-0{right:0}.pointer-events-none{pointer-events:none}
  </style><div class="react-flow"><div class="react-flow__viewport"></div></div>`);
  await page.evaluate(async url => {
    const product = await import(url);
    const viewport = document.querySelector(".react-flow__viewport");
    let controller, hiddenController, lastOptions, activeProps;
    window.layoutWrites = [];
    window.openImageLayout = ({ count, height, zoom, laterRow = 0, refresh = false, nativeMeasurement = false, startup = "" }) => {
      hiddenController?.cleanup();
      controller?.cleanup();
      lastOptions = { count, height, zoom, laterRow, refresh, nativeMeasurement };
      viewport.style.transform = refresh ? `translate(180px, 97px) scale(${zoom})` : `scale(${zoom})`;
      viewport.innerHTML = `<article class="react-flow__node" data-id="ImageAsset Geometry" style="height:${height}px">
        <header class="node-header">Flow In</header><section class="node-content"><div class="node-body relative flex flex-col h-full px-3 pt-2 bg-card">
          <div class="native-input flex-shrink-0" data-parameter-name="IMAGE_IMPORT_IN">IMAGE_IMPORT_IN</div>
          <div id="visible-row" class="flex-shrink-0 overflow-hidden" style="height:1200px;margin-bottom:${laterRow ? 6 : 0}px">
            <div class="legacy-parameter" data-parameter-name="HMB_IMAGE_ASSET_STATE">
              <div class="flex flex-col w-full h-full min-h-0">
                <div id="image-widget" class="widget-container flex flex-col w-full h-full min-h-0 nodrag nowheel" style="height:1200px"></div>
              </div>
            </div>
          </div>
          ${laterRow ? `<div id="native-output-row" class="flex-shrink-0 overflow-hidden" style="height:${laterRow}px;margin-bottom:0px">Other native parameter</div>` : ""}
          <div id="native-spacer" aria-hidden="true" class="min-h-0 grow shrink-0 basis-0"></div>
          <div class="absolute left-0 right-0 pointer-events-none" style="visibility:hidden">
            <div style="height:${nativeMeasurement ? 40 : 1}px;overflow:hidden" ${nativeMeasurement ? 'data-parameter-name="HMB_IMAGE_ASSET_STATE"' : ''}>
              <div id="measurement-widget" class="widget-container flex flex-col w-full h-full min-h-0 nodrag nowheel" ${nativeMeasurement ? 'style="height:40px"' : ''}></div>
            </div>
          </div>
        </div></section></article>`;
      const raw = product.hmbNormalizeImageAssetState({ project_id: "layout", project_uid: "layout-project",
        project_root: "C:/fixture/layout", project_cache_uid: "layout-cache", language: "en" });
      if (refresh) raw.asset_refresh_review = {request_id:"layout-review", project_id:raw.project_id,
        project_root:raw.project_root, status:"review", file_count:8, registered_count:7, missing_count:0,
        unregistered_count:1, missing_paths:[], unregistered_paths:["Background/new.png"]};
      const first = raw.shot_routing.shots[0];
      raw.shot_routing.shots = Array.from({ length: count }, (_, index) => index === 0 ? first : {
        ...first, number: index + 1, name: `Layout Shot ${index + 1}`,
        shot_uuid: `8c7bcaf0-6960-4b10-a000-${String(90 + index).padStart(12, "0")}`,
      });
      const state = product.hmbNormalizeImageAssetState(raw);
      const props = { value: JSON.stringify(state), nodeName: "ImageAsset Geometry",
        parameterName: "HMB_IMAGE_ASSET_STATE", onChange: value => window.layoutWrites.push(value) };
      activeProps = props;
      const ruler = document.querySelector("#measurement-widget");
      if (startup) {
        // Before its first measurement the native stack gives the live
        // parameter a temporary row, even on a full-size library.
        viewport.querySelector(".react-flow__node").style.width = "1600px";
        const row = document.querySelector("#visible-row");
        row.dataset.stackRow = "true";
        row.style.height = document.querySelector("#image-widget").style.height = "40px";
        const measurement = ruler.closest(".pointer-events-none"), parent = row.parentElement;
        const space = document.querySelector("#native-spacer");
        let branch;
        if (startup === "scroll" || startup === "fixed") {
          branch = document.createElement("div");
          row.before(branch);
          if (startup === "scroll") {
            branch.className = "relative flex flex-col min-h-0 flex-shrink";
            branch.dataset.testid = "node-body-scroll";
            branch.innerHTML = '<div class="min-h-0 overflow-y-auto overflow-x-hidden px-3" style="overflow-y:auto;overflow-x:hidden"><div class="flex flex-col"></div></div>';
            branch.firstElementChild.firstElementChild.append(row);
          } else {
            branch.className = "flex flex-col flex-shrink-0 px-3";
            branch.append(row);
          }
        } else {
          measurement.remove();
          space.remove();
        }
        window.finishStartup = () => {
          if (branch) branch.replaceWith(row);
          else {
            parent.append(space, measurement);
            hiddenController = product.default(ruler, props);
          }
          row.style.height = document.querySelector("#image-widget").style.height = "1200px";
        };
      }
      hiddenController = ruler.isConnected ? product.default(ruler, props) : null;
      controller = product.default(document.querySelector("#image-widget"), props);
    };
    window.remountVisibleImageLayout = () => {
      const previous = document.querySelector("#image-widget");
      controller.cleanup();
      const next = previous.cloneNode(false);
      previous.replaceWith(next);
      controller = product.default(next, activeProps);
    };
    window.retireImageLayoutBesideIdenticallyNamedMeasurement = () => {
      const node = document.querySelector('.react-flow__node');
      const otherNode = node.cloneNode(false);
      const branch = document.querySelector('#measurement-widget').closest('.pointer-events-none').cloneNode(true);
      const otherMeasurement = branch.querySelector('#measurement-widget');
      otherMeasurement.removeAttribute('id');
      otherMeasurement.removeAttribute('data-hmb-image-asset-host-measurement');
      otherNode.append(branch);
      viewport.append(otherNode);
      const otherController = product.default(otherMeasurement, activeProps);
      try {
        hiddenController.cleanup();
        controller.cleanup();
        return product.hmbImageAssetCompactRegistryHas(otherMeasurement);
      } finally {
        otherController.cleanup();
        otherNode.remove();
      }
    };
    window.reopenImageLayout = () => window.openImageLayout(lastOptions);
    window.setCompactLayout = enabled => product.hmbSetImageAssetLibraryCompact(document.querySelector("#image-widget"), enabled);
    window.resizeImageLayout = height => { document.querySelector(".react-flow__node").style.height = `${height}px`; };
    window.measureImageLayout = () => {
      const node = document.querySelector(".react-flow__node");
      const widget = node.querySelector("#image-widget .hmb-image-assets");
      const nodeRect = node.getBoundingClientRect(), widgetRect = widget.getBoundingClientRect();
      const stack = widget.querySelector(".shot-stack");
      const deskZoom = nodeRect.width / node.offsetWidth;
      const laterRow = node.querySelector("#native-output-row");
      const ruler = node.querySelector("#measurement-widget");
      return {
        count: stack ? stack.querySelectorAll(".shot-panel").length : 0,
        width: node.offsetWidth, nodeHeight: node.offsetHeight, widgetHeight: widget.offsetHeight,
        gap: Math.round((nodeRect.bottom - (laterRow?.getBoundingClientRect().bottom ?? widgetRect.bottom)) / deskZoom),
        laterRowHeight: laterRow?.offsetHeight ?? 0,
        laterRowSpacing: laterRow ? Math.round((laterRow.getBoundingClientRect().top - widgetRect.bottom) / deskZoom) : null,
        spacerHeight: node.querySelector("#native-spacer")?.offsetHeight ?? 0,
        measurableCloneHeight: ruler?.offsetHeight,
        measurableCloneVisibility: ruler && getComputedStyle(ruler).visibility,
        importRowHeight: node.querySelector(".native-input").offsetHeight,
        compactRows: widget.querySelectorAll("[data-compact-shot-row]").length,
        finalPanelVisible: Boolean(stack?.lastElementChild?.offsetHeight),
        compact: widget.dataset.libraryCompact, writes: window.layoutWrites.length,
      };
    };
  }, widgetUrl);
  const afterLayout = () => page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => {
    resolve(window.measureImageLayout());
  }))));
  for (const startup of ["scroll", "fixed", "late"]) {
    const samples = await page.evaluate(async startup => {
      window.openImageLayout({count:1, height:1200, zoom:0.7, laterRow:startup === "scroll" ? 0 : 38, nativeMeasurement:true, startup});
      const frames = [window.measureImageLayout()];
      await new Promise(requestAnimationFrame);
      frames.push(window.measureImageLayout());
      window.finishStartup();
      await new Promise(requestAnimationFrame);
      frames.push(window.measureImageLayout());
      return frames;
    }, startup);
    for (const phase of samples) {
      assert.equal(phase.gap, 11, `${startup}: preserve footer padding on first paint`);
      if (phase.laterRowHeight) assert.equal(phase.laterRowSpacing, 6, `${startup}: fill the row before the next native parameter`);
      assert.deepEqual([phase.width,phase.nodeHeight], [1600,1200]);
      assert.equal(phase.widgetHeight, samples.at(-1).widgetHeight);
      assert.equal(phase.spacerHeight, 0);
      assert.equal(phase.writes, samples[0].writes);
    }
    assert.equal(samples.at(-1).measurableCloneHeight, 40);
  }
  const geometry = [];
  for (const scenario of [
    { name: "saved-one", count: 1, height: 1468, zoom: 1 },
    { name: "saved-five", count: 5, height: 1468, zoom: 0.7, laterRow: 38 },
  ]) {
    await page.evaluate(options => window.openImageLayout(options), scenario);
    await page.locator("#image-widget .shot-stack .shot-panel").last().waitFor();
    const open = await afterLayout();
    if (reportDir) await page.locator(".react-flow__node").screenshot({ path: path.join(reportDir, `${scenario.name}.png`) });
    await page.evaluate(() => window.setCompactLayout(true));
    const collapsed = await afterLayout();
    await page.evaluate(() => window.setCompactLayout(false));
    const expandedAgain = await afterLayout();
    const resizedHeight = scenario.height + 127;
    await page.evaluate(height => window.resizeImageLayout(height), resizedHeight);
    const resized = await afterLayout();
    const shortenedHeight = 1200;
    await page.evaluate(height => window.resizeImageLayout(height), shortenedHeight);
    const shortened = await afterLayout();
    await page.evaluate(() => window.reopenImageLayout());
    await page.locator("#image-widget .shot-stack .shot-panel").last().waitFor();
    geometry.push({ ...scenario, open, collapsed, expandedAgain, resizedHeight, resized, shortenedHeight, shortened,
      reopened: await afterLayout() });
  }
  if (reportDir) fs.writeFileSync(path.join(reportDir, "expanded-imageasset-geometry.json"), `${JSON.stringify(geometry, null, 2)}\n`);
  for (const item of geometry) {
    const expectedHeights = { open: item.height, expandedAgain: item.height, resized: item.resizedHeight,
      shortened: item.shortenedHeight, reopened: item.height };
    for (const [phase, height] of Object.entries(expectedHeights)) {
      const measure = item[phase];
      assert.equal(measure.count, item.count, `${item.name} ${phase}: preserve all Shot panels`);
      assert.equal(measure.compact, "false", `${item.name} ${phase}: keep expanded mode`);
      assert.equal(measure.width, 1468, `${item.name} ${phase}: preserve the saved node width`);
      assert.equal(measure.nodeHeight, height, `${item.name} ${phase}: size the library inside the retained native node`);
      assert.equal(measure.importRowHeight, 32, `${item.name} ${phase}: native import input stays the same size`);
      assert.equal(measure.laterRowHeight, item.laterRow || 0, `${item.name} ${phase}: preserve the later SDK row`);
      if (item.laterRow) assert.equal(measure.laterRowSpacing, 6, `${item.name} ${phase}: stop before the next SDK row`);
      assert.equal(measure.measurableCloneHeight, 1, `${item.name} ${phase}: hidden SDK measuring clone retains its original allocation`);
      assert.equal(measure.measurableCloneVisibility, "hidden");
      assert.ok(measure.widgetHeight >= 680 && measure.finalPanelVisible, `${item.name} ${phase}: keep a working library and last Shot panel`);
      assert.ok(measure.gap >= 0 && measure.gap <= 16, `${item.name} ${phase}: only footer padding, got ${measure.gap}px`);
      assert.equal(measure.spacerHeight, 0, `${item.name} ${phase}: the unused allocator spacer no longer takes space`);
    }
    assert.equal(item.collapsed.compact, "true");
    assert.equal(item.collapsed.compactRows, item.count);
    assert.ok(item.collapsed.nodeHeight < item.height, `${item.name}: preserve existing compact behavior`);
    assert.equal(item.resized.writes, item.expandedAgain.writes, `${item.name}: native resize must not submit a Widget state edit`);
    assert.equal(item.shortened.writes, item.resized.writes, `${item.name}: shortening must not submit a Widget state edit`);
    assert.ok(item.resized.widgetHeight > item.open.widgetHeight && item.shortened.widgetHeight < item.open.widgetHeight,
      `${item.name}: library follows native resize in both directions`);
  }
  await page.evaluate(() => window.openImageLayout({ count:5, height:1200, zoom:1, nativeMeasurement:true }));
  const ruler = page.locator('#measurement-widget');
  assert.equal(await ruler.getAttribute('data-hmb-image-asset-host-measurement'), 'true');
  assert.equal(await ruler.locator('.hmb-image-assets').count(), 0);
  assert.equal((await afterLayout()).measurableCloneHeight, 40);
  const libraryHeader = page.locator('#image-widget [data-library-toggle-surface="header"]');
  await libraryHeader.evaluate(header=>header.dispatchEvent(new MouseEvent('dblclick',{bubbles:true,button:0})));
  await page.locator('#image-widget [data-library-compact="true"]').waitFor();
  const compactBefore = await afterLayout();
  const compactFirst = await page.evaluate(() => { window.remountVisibleImageLayout(); return window.measureImageLayout(); });
  const restoredCompact = await afterLayout();
  for (const frame of [compactFirst, restoredCompact]) {
    assert.equal(frame.nodeHeight, compactBefore.nodeHeight, 'Compact remount must fit its Shot rows immediately.');
    assert.ok(Math.abs(frame.gap) <= 1, `Compact remount has a ${frame.gap}px tail`);
  }
  assert.equal(restoredCompact.compact, 'true', 'A retained measuring row must preserve compact mode through a visible remount.');
  assert.equal(restoredCompact.compactRows, 5);
  assert.equal(restoredCompact.measurableCloneHeight, 40);
  assert.equal(await ruler.locator('.hmb-image-assets').count(), 0);
  await libraryHeader.evaluate(header=>header.dispatchEvent(new MouseEvent('dblclick',{bubbles:true,button:0})));
  const restoredExpanded = await afterLayout();
  assert.equal(restoredExpanded.compact, 'false');
  assert.equal(restoredExpanded.nodeHeight, 1200);
  assert.equal(restoredExpanded.gap, 11);
  await libraryHeader.evaluate(header=>header.dispatchEvent(new MouseEvent('dblclick',{bubbles:true,button:0})));
  assert.equal((await afterLayout()).compact, 'true');
  assert.equal(await page.evaluate(() => window.retireImageLayoutBesideIdenticallyNamedMeasurement()), false,
    'A measuring row in a different node shell must not retain a retired node’s compact state.');
  await page.evaluate(() => window.reopenImageLayout());
  assert.equal((await afterLayout()).compact, 'false', 'Retired hosts must release compact state before an unrelated reopen.');
  console.log('PASS ImageAsset native 40px measuring row: inert DOM, compact visible remount preserved, clean reopen.');
  await page.setViewportSize({ width: 820, height: 610 });
  await page.evaluate(() => window.openImageLayout({ count:1, height:1200, zoom:0.58, refresh:true }));
  const review = page.locator("#image-widget [data-refresh-review-backdrop]:popover-open");
  const report = review.locator(".asset-passport");
  await report.waitFor();
  assert.equal(await page.locator("[data-refresh-review-backdrop]:popover-open").count(), 1,
    "The hidden SDK measurement copy must not open a second window.");
  const reviewBounds = await report.boundingBox();
  assert.ok(Math.abs(reviewBounds.x + reviewBounds.width / 2 - 410) <= 1);
  assert.ok(Math.abs(reviewBounds.y + reviewBounds.height / 2 - 305) <= 1);
  if (reportDir) await page.screenshot({path:path.join(reportDir, "refresh-review-centered.png")});
  await review.locator("header [data-refresh-review-cancel]").click();
  assert.equal(await review.count(), 0);
  assert.deepEqual(pageErrors, []);
  assert.equal(externalRequests, 0);
  console.log(`PASS ImageAsset expanded native-style layout ${JSON.stringify(geometry)}`);
} finally {
  await browser.close();
}
