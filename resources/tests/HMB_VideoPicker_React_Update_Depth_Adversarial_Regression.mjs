import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { nativeTestBrowserPath, nativeTestPlaywright } from "./_hmb_native_editor_fixture.mjs";

const source = fs.readFileSync(process.env.HMB_PICKER_WIDGET_ROOT
  ? path.join(process.env.HMB_PICKER_WIDGET_ROOT, "widgets/HMBVideoPickerLibraryWidget_v032.js")
  : new URL("../../widgets/HMBVideoPickerLibraryWidget_v032.js", import.meta.url));
const html = `<!doctype html><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0}
#shell{position:relative;width:1400px;height:1200px;overflow:hidden}
#chrome{height:72px}#stack{display:flex;flex-direction:column;height:calc(100% - 72px)}
.flex-shrink-0{flex-shrink:0}.overflow-hidden{overflow:hidden}#widget{width:100%}
</style>
<div id="shell" class="react-flow__node"><div id="chrome"></div><div id="stack">
<div id="row" class="flex-shrink-0 overflow-hidden" style="height:1128px"><div data-parameter-name="HMB_PICKER_STATE"><div><div id="widget"></div></div></div></div>
<div id="spacer" class="min-h-0 grow shrink-0 basis-0" aria-hidden="true"></div>
<div class="absolute left-0 right-0 pointer-events-none" style="position:absolute;visibility:hidden"></div>
</div><div id="resize" class="react-flow__resize-control"></div></div>
<script type="module">
import mount from "/picker.js";
const host = document.getElementById("widget");
host.__hmbVideoPickerExpanded = true;
window.pickerState = { language:"en", runtime_instance_id:"adversarial-host", state_writer:"python", state_revision:1 };
window.published = [];
window.pickerProps = value => ({value, onChange(next) { window.published.push(next); }});
window.mountPicker = state => mount(host, window.pickerProps(state));
window.controller = window.mountPicker(window.pickerState);
</script>`;

const browser = await nativeTestPlaywright().chromium.launch({ headless: true, executablePath: nativeTestBrowserPath() });
try {
  const page = await browser.newPage({ viewport: {width: 1750, height: 1500} });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.addInitScript(() => {
    window.geometryObservations = [];
    window.heightFitFrames = [];
    const requestFrame = window.requestAnimationFrame.bind(window);
    let currentFrame = null;
    window.requestAnimationFrame = callback => requestFrame(time => {
      currentFrame = time;
      try { callback(time); } finally { currentFrame = null; }
    });
    const offsetHeight = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "offsetHeight");
    Object.defineProperty(HTMLElement.prototype, "offsetHeight", { ...offsetHeight, get() {
      if (this.matches("#widget .app-header") && new Error().stack?.includes("hmbPickerInnerRequiredHeight")) {
        window.heightFitFrames.push(currentFrame);
      }
      return offsetHeight.get.call(this);
    } });
    for (const name of ["ResizeObserver", "MutationObserver"]) {
      const Native = window[name];
      window[name] = class extends Native {
        observe(element, options) {
          window.geometryObservations.push({name, id:element.id, options});
          return super.observe(element, options);
        }
      };
    }
  });
  await page.route("**/*", route => {
    const {origin, pathname} = new URL(route.request().url());
    if (origin !== "http://fixture.invalid") return route.abort();
    if (pathname === "/picker.js") return route.fulfill({contentType:"text/javascript", body:source});
    if (pathname === "/") return route.fulfill({contentType:"text/html", body:html});
    return route.abort();
  });
  await page.goto("http://fixture.invalid/");
  await page.waitForFunction(() => window.controller && document.getElementById("row").dataset.hmbPickerHeightPropagation === "expanded");
  const result = await page.evaluate(async () => {
    const shell = document.getElementById("shell");
    const row = document.getElementById("row");
    const spacer = document.getElementById("spacer");
    const widgetRoot = document.querySelector("#widget .hmbvp");
    const resize = document.getElementById("resize");
    const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
    const frames = async (count) => { for (let i=0; i<count; i++) await frame(); };
    await frames(6);
    const targets = new Set(["shell","row","spacer"]);
    const geometryObservers = window.geometryObservations.filter(({name,id,options}) => targets.has(id) && (
      name === "ResizeObserver" || (options?.attributes && (!options.attributeFilter || options.attributeFilter.includes("style")))
    ));
    let preserved = 0;
    for (let generation = 1; generation <= 100; generation++) {
      const height = `${600 + generation % 9}px`;
      row.style.height = height;
      row.style.minHeight = "40px";
      spacer.style.height = "500px";
      await frame();
      if (row.style.height === height && row.style.minHeight === "40px" && spacer.style.height === "500px") preserved++;
    }

    // Picker updates and native drag measurements must share a fit in each frame.
    const event = (target, type) => target.dispatchEvent(new PointerEvent(type, {bubbles:true, button:0, pointerId:1}));
    window.heightFitFrames.length = 0;
    event(resize, "pointerdown");
    shell.style.width = "1550px"; // A stale host resize below the 1600px floor.
    const dragHeights = [];
    for (let revision=2; revision<=10; revision++) {
      window.controller.update(window.pickerProps({...window.pickerState, state_revision:revision}));
      shell.style.height = `${1260 + revision * 16}px`;
      event(window, "pointermove");
      await frame();
      dragHeights.push([shell.offsetHeight, widgetRoot.offsetHeight]);
    }
    shell.style.height = "1420px";
    event(window, "pointermove");
    event(window, "pointerup");
    await frames(8);
    const mixedFitFrames = window.heightFitFrames.filter(time => time !== null);

    // Cancellation with no host size change is not another size publication.
    event(resize, "pointerdown");
    window.controller.update(window.pickerProps({...window.pickerState, state_revision:11,
      expanded_node_size:{width:1550,height:1420}}));
    event(window, "pointercancel");
    event(window, "pointerup");
    await frames(6);
    const dragSizes = window.published.map(state => state.expanded_node_size).filter(Boolean);

    // Cleanup after a queued resize or props fit must cancel both frame owners.
    event(resize, "pointerdown");
    event(window, "pointermove");
    window.controller.update(window.pickerProps({...window.pickerState, state_revision:12,
      expanded_node_size:{width:1550,height:1420}}));
    const beforeCleanup = window.heightFitFrames.length;
    const geometry = {
      shellWidth:shell.offsetWidth,
      shellHeight:shell.offsetHeight,
      rowHeight:row.offsetHeight,
      widgetHeight:widgetRoot.offsetHeight,
      rowTail:Math.round(row.getBoundingClientRect().bottom-widgetRoot.getBoundingClientRect().bottom),
      spacerHeight:spacer.offsetHeight,
    };
    window.controller.cleanup();
    await frames(8);
    const postCleanupMeasurements = window.heightFitFrames.length - beforeCleanup;

    // A native drag may start while the mount's forced allocator fit is pending.
    window.published.length = 0;
    const host = document.getElementById("widget");
    host.__hmbVideoPickerExpanded = true;
    window.controller = window.mountPicker({...window.pickerState, state_revision:13,
      expanded_node_size:{width:1550,height:1420}});
    event(resize, "pointerdown");
    const lateRow = row.cloneNode(false);
    lateRow.removeAttribute("data-hmb-picker-height-propagation");
    lateRow.style.height = "241px";
    lateRow.append(...row.children);
    row.replaceWith(lateRow);
    event(window, "pointermove");
    await frames(2);
    const lateNativeHeight = lateRow.offsetHeight;
    event(window, "pointercancel");
    event(window, "pointerup");
    await frame();
    lateRow.style.height = "241px";
    await frames(6);
    const settledLateHeight = lateRow.offsetHeight;
    const lateSizePublications = window.published.map(state => state.expanded_node_size).filter(Boolean);
    window.controller.cleanup();
    return {
      ...geometry,
      geometryObservers,
      preserved,
      dragHeights,
      mixedFitFrames,
      dragSizes,
      postCleanupMeasurements,
      lateNativeHeight,
      settledLateHeight,
      lateSizePublications,
    };
  });
  assert.deepEqual(result.geometryObservers, [], "HMB must not observe allocator-owned geometry");
  assert.equal(result.preserved, 100, "The Picker must not write back in response to host-only changes");
  assert.equal(new Set(result.mixedFitFrames).size, result.mixedFitFrames.length,
    "Native drag and a props update must measure at most once in the same frame");
  assert.deepEqual(result.dragHeights, Array.from({length:9}, (_, index) => {
    const shellHeight = 1260 + (index + 2) * 16;
    return [shellHeight, shellHeight - 72];
  }), "The inner height must follow each visible native drag frame");
  assert.deepEqual(result.dragSizes, [{width:1600, height:1420}], "Release publishes only the final clamped native size");
  assert.equal(result.postCleanupMeasurements, 0, "No pending fit may run after cleanup");
  assert.equal(result.lateNativeHeight, 1348, "Native resize recognizes the late allocator row");
  assert.equal(result.settledLateHeight, 1348, "The settled fit repairs late allocator rewrites after cancellation");
  assert.deepEqual(result.lateSizePublications, [], "Deferred allocator repair must preserve the saved native size");
  assert.equal(result.shellWidth, 1600);
  assert.equal(result.shellHeight, 1420);
  assert.equal(result.rowHeight, result.widgetHeight);
  assert.equal(result.rowTail, 0);
  assert.equal(result.spacerHeight, 0);
  assert.deepEqual(errors, []);
  console.log("HMB VideoPicker React update-depth adversarial regression: PASS (host rewrites preserved=100/100, final native size and props settled).");
} finally {
  await browser.close();
}
