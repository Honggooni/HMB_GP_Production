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
    if (process.env.HMB_PICKER_REQUIRE_BROWSER === "1") throw new Error("Playwright required for cold-mount verification.");
    console.log("Picker cold-mount browser regression: SKIP (optional Playwright unavailable)"); process.exit(0);
  }
}
const executablePath = process.env.HMB_PICKER_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
if (!fs.existsSync(executablePath)) {
  if (process.env.HMB_PICKER_REQUIRE_BROWSER === "1") throw new Error("Browser required for cold-mount verification.");
  console.log("Picker cold-mount browser regression: SKIP (optional browser unavailable)"); process.exit(0);
}
const root = process.env.HMB_PICKER_WIDGET_ROOT || fileURLToPath(new URL("../../", import.meta.url));
const source = fs.readFileSync(path.join(root, "widgets/HMBVideoPickerLibraryWidget_v032.js"));
const html = `<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#111}#widget{width:1600px;min-height:1200px}</style><div id="widget"></div><script type="module">
import mount, * as widget from '/widget.js';
window.widget=widget;window.mountPicker=(value,expanded=false)=>{
  window.controller?.cleanup();
  const old=document.getElementById('widget'), el=document.createElement('div');el.id='widget';old.replaceWith(el);
  if(expanded)el.__hmbVideoPickerExpanded=true;
  window.publications=[];window.current=value;
  window.props=(next)=>({value:next,onChange:(state)=>window.publications.push(state)});
  window.controller=mount(el,window.props(value));
};window.ready=true;
</script>`;
const server = http.createServer((req, res) => {
  res.setHeader("Content-Type", req.url === "/widget.js" ? "text/javascript; charset=utf-8" : "text/html; charset=utf-8");
  res.end(req.url === "/widget.js" ? source : html);
});
await listenBrowserSafeLoopback(server);
let browser;
try {
  browser = await playwright.chromium.launch({ executablePath, headless: true });
  const page = await browser.newPage({ viewport: { width: 1700, height: 1300 } });
  page.setDefaultTimeout(6000);
  const origin = `http://127.0.0.1:${server.address().port}`;
  await page.route("**/*", (route) => route.request().url().startsWith(origin) ? route.continue() : route.abort());
  const failures = [];
  page.on("pageerror", (error) => failures.push(error.message));
  await page.goto(origin);
  await page.waitForFunction(() => window.ready);
  await page.evaluate(() => {
    window.focusListeners = new Set();
    const add = window.addEventListener.bind(window), remove = window.removeEventListener.bind(window);
    window.addEventListener = (type, handler, options) => { if (type === "focus") focusListeners.add(handler); return add(type, handler, options); };
    window.removeEventListener = (type, handler, options) => { if (type === "focus") focusListeners.delete(handler); return remove(type, handler, options); };
  });
  const first = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
  const shots = [first, "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "cccccccc-cccc-4ccc-8ccc-cccccccccccc", "dddddddd-dddd-4ddd-8ddd-dddddddddddd", "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"];
  const bound = {
    language: "ko", runtime_instance_id: "cold-mount-runtime", state_revision: 1,
    shot_publisher_instance_uuid: "11111111-1111-4111-8111-111111111111",
    channel_uuid: "22222222-2222-4222-8222-222222222222", active_picker_shot_uuid: first,
    shot_selections: shots.map((shot_uuid, index) => ({ shot_uuid, number: index + 1, name: `Shot ${index + 1}`, revision: 1 })),
    picker_shots: shots.map((workspace_uuid, index) => ({ workspace_uuid, bound_shot_uuid: workspace_uuid,
      number: index + 1, name: `Shot ${index + 1}`, video_asset_uids: [], selected_video_uids: [] })), videos: [],
  };
  for (const state of [{}, bound, { ...bound, language: "en" }]) {
    const error = await page.evaluate((value) => { try { window.mountPicker(value); return ""; } catch (e) { return `${e.name}: ${e.message}`; } }, state);
    assert.equal(error, "", "The complete production widget factory must mount without an initialization error.");
    await page.waitForFunction(() => document.querySelector('.hmbvp[data-picker-view="compact"]'));
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    assert.ok(await page.locator("[data-picker-shot-row]").count() >= 1);
    for (const view of ["expanded", "compact"]) {
      await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent("dblclick");
      await page.waitForFunction((desired) => document.querySelector(".hmbvp")?.getAttribute("data-picker-view") === desired, view);
    }
  }
  const mountWithFailedBridge = (expanded, failure) => page.evaluate(({bound, expanded, failure}) => {
    window.mountPicker(bound, expanded);
    let failOnce = true;
    window.controller.update({value:bound, onChange(payload) {
      const command = payload.__hmb_picker_command__;
      if (!command) return;
      if (failOnce) {
        failOnce = false;
        if (failure === "throw") throw Error("offline");
        return Promise.reject(Error("offline"));
      }
      window.publications.push(command);
    }});
  }, {bound, expanded, failure});
  let unexpectedChoosers = 0;
  const observeChooser = () => { unexpectedChoosers++; };
  page.on("filechooser", observeChooser);
  for (const [expanded, selector, action, failure] of [
    [false, "[data-picker-shot-load]", "browse_video_asset", "throw"],
    [true, "#import-video-button", "browse_video_asset", "reject"],
    [true, "#browse-maya-scene", "browse_maya_scene", "throw"],
  ]) {
    await mountWithFailedBridge(expanded, failure);
    const button = page.locator(selector).first();
    await button.click();
    const alert = page.locator(".picker-browse-error");
    await alert.waitFor({state:"visible"});
    assert.match(await alert.innerText(), /파일 선택 창을 열지 못했습니다/);
    assert.equal(await page.evaluate(() => window.publications.length), 0);
    await button.click();
    assert.equal(await alert.count(), 0);
    assert.deepEqual(await page.evaluate(() => window.publications.map(cmd => cmd.action)), [action]);
    if (action === "browse_video_asset") {
      assert.equal(await page.evaluate(() => window.publications[0].payload.picker_shot_uuid), first);
    }
  }
  page.off("filechooser", observeChooser);
  assert.equal(unexpectedChoosers, 0, "A failed bridge must not open an unusable second file chooser");
  // Old Electron versions can supply file.path even after a transient bridge
  // failure. Preserve the original multi-file import only in that environment.
  await mountWithFailedBridge(false, "throw");
  await page.evaluate(() => Object.defineProperty(File.prototype, "path", {
    configurable: true, get() { return "C:/fixture/" + this.name; },
  }));
  const chooserEvent = page.waitForEvent("filechooser");
  await page.locator("[data-picker-shot-load]").first().click();
  const chooser = await chooserEvent;
  assert.equal(chooser.isMultiple(), true);
  await chooser.setFiles(["a.mp4", "b.mp4"].map(name=>({name, mimeType:"video/mp4", buffer:Buffer.from(name)})));
  const imported = await page.evaluate(() => {
    delete File.prototype.path;
    return window.publications;
  });
  assert.equal(imported.length, 1);
  assert.equal(imported[0].action, "import_video_assets");
  assert.equal(imported[0].payload.picker_shot_uuid, first);
  assert.deepEqual(imported[0].payload.sources.map(row => row.source_path), ["C:/fixture/a.mp4","C:/fixture/b.mp4"]);
  const loading = { ...bound, video_imports: [{ import_id: "loading-1", label: "Pending clip.mp4", status: "loading", error: "",
    runtime_instance_id: bound.runtime_instance_id, picker_shot_uuid: first }] };
  // Import progress is authoritative even during a still-pending optimistic
  // Shot/order draft. Test real controller.update, not just cold HTML output.
  for (const expanded of [false, true]) {
    await page.evaluate((value) => window.mountPicker(value), bound);
    const desired = expanded ? "expanded" : "compact";
    if (await page.locator(".hmbvp").getAttribute("data-picker-view") !== desired) {
      await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent("dblclick");
    }
    await page.waitForFunction((view) => document.querySelector(".hmbvp")?.getAttribute("data-picker-view") === view, desired);
    const pendingCount = await page.evaluate((value) => {
      const host = document.getElementById("widget");
      host.__hmbPickerPaintFirstState = window.current;
      window.controller.update(window.props(value));
      const count = host.querySelectorAll("[data-picker-import-id]").length;
      delete host.__hmbPickerPaintFirstState;
      return count;
    }, loading);
    assert.equal(pendingCount, 1, `Loading progress must bypass stale authoring drafts (${expanded ? "expanded" : "compact"}).`);
    if (expanded) {
      const otherShotCount = await page.evaluate(({ value, otherShot }) => {
        const host = document.getElementById("widget");
        host.__hmbPickerPaintFirstState = window.widget.hmbSwitchLocalPickerShot(window.current, otherShot);
        window.controller.update(window.props(value));
        const count = host.querySelector(".video-asset-grid").querySelectorAll("[data-picker-import-id]").length;
        delete host.__hmbPickerPaintFirstState;
        return count;
      }, { value: loading, otherShot: shots[1] });
      assert.equal(otherShotCount, 0, "Background progress must not move the source Shot's cards into an optimistically selected different Shot.");
    }
  }
  await page.evaluate((value) => window.mountPicker(value), loading);
  assert.equal(await page.locator("[data-picker-import-id]").count(), 1);
  await page.locator("[data-picker-import-cancel]").click();
  assert.equal(await page.locator("[data-picker-import-id]").count(), 0);
  const commands = await page.evaluate(() => window.publications.flatMap((state) => Object.values(state).filter((value) => value && typeof value === "object" && value.action === "cancel_video_import")));
  assert.equal(commands.length, 1, "One click must dispatch exactly one cancel command.");
  assert.equal(commands[0].payload.import_id, "loading-1");
  await page.evaluate(() => window.controller.update(window.props(window.current)));
  assert.equal(await page.locator("[data-picker-import-id]").count(), 0, "A stale loading echo cannot repaint the cancelled card.");
  // Native workflow/file popup return dispatches window.focus with Window as
  // target. It is not a Node, even though the browser event has a target.
  const targetChecks = await page.evaluate(() => {
    const host = document.getElementById("widget"), foreign = document.createElement("iframe");
    document.body.appendChild(foreign);
    const crossRealmNode = foreign.contentDocument.createElement("button");
    foreign.contentDocument.body.appendChild(crossRealmNode);
    const result = [window, {}, null, crossRealmNode].map(target => window.widget.hmbIsExactNativeMayaPickerTarget(host, target));
    host.appendChild(crossRealmNode); // adoption preserves the object's original realm.
    result.push(window.widget.hmbIsExactNativeMayaPickerTarget(host, crossRealmNode));
    crossRealmNode.remove(); foreign.remove();
    window.widget.hmbClaimNativeMayaBrowseSession(host, "focus-return-fixture", "", Date.now() + 2000);
    for (let n = 0; n < 5; n++) window.dispatchEvent(new Event("focus"));
    return result;
  });
  assert.deepEqual(targetChecks, [false, false, false, false, false]);
  await page.waitForTimeout(600);
  assert.equal(await page.evaluate(() => window.widget.hmbNativeMayaBrowseSessionActive(document.getElementById("widget"))), false,
    "Focus return with no selected path must retire only its native browse session.");
  const expandedFitReads = await page.evaluate(async (value) => {
    const layoutReads = [];
    const nativeFrame = window.requestAnimationFrame;
    const offsetHeight = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "offsetHeight");
    let currentFrame = null;
    window.requestAnimationFrame = (callback) => nativeFrame.call(window, (time) => {
      currentFrame = time;
      try { callback(time); } finally { currentFrame = null; }
    });
    Object.defineProperty(HTMLElement.prototype, "offsetHeight", { ...offsetHeight, get() {
      if (this.matches("#widget .app-header") && new Error().stack?.includes("hmbPickerInnerRequiredHeight")) {
        layoutReads.push(currentFrame);
      }
      return offsetHeight.get.call(this);
    } });
    try {
      window.mountPicker(value, true);
      for (let i = 0; i < 6; i++) await new Promise(resolve => nativeFrame.call(window, resolve));
      return layoutReads;
    } finally {
      window.requestAnimationFrame = nativeFrame;
      Object.defineProperty(HTMLElement.prototype, "offsetHeight", offsetHeight);
    }
  }, bound);
  assert.equal(expandedFitReads.filter(frame => frame === null).length, 1,
    "Expanded remount must size the first paint once after applying the shell floor.");
  const expandedFitFrames = expandedFitReads.filter(frame => frame !== null);
  assert.ok(expandedFitFrames.length > 0, "The late allocator must still get a settled reconciliation.");
  assert.equal(new Set(expandedFitFrames).size, expandedFitFrames.length,
    "Expanded allocator reconciliation and the shared fit scheduler must not measure twice in one frame.");
  const coldLog = await page.evaluate(async (value) => {
    const lines = Array.from({ length: 60 }, (_, i) => "Render log entry " + i).join("\n");
    const data = { ...value, activity_log_text: lines, state_writer: "python" };
    const observer = new MutationObserver(() => {});
    observer.observe(document.body, { childList: true, subtree: true });
    window.mountPicker(data, true);
    const host = document.getElementById("widget");
    const log = host.querySelector("#activity-log-view");
    const rewrites = observer.takeRecords().filter(record => record.target === log).length;
    observer.disconnect();
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const atEnd = log.scrollHeight > log.clientHeight && log.scrollHeight - log.clientHeight - log.scrollTop <= 1;
    // The status notification can coexist with the supplied log entries.
    const initialRows = [...log.querySelectorAll(".activity-log-message")].map(row => row.textContent)
      .filter(text => text.startsWith("Render log entry ")).join("\n") === lines;
    log.scrollTop = 18;
    window.controller.update(window.props({ ...data, state_revision: 2, activity_log_text: lines + "\nLatest entry" }));
    const keptPosition = log.scrollTop === 18 && log.textContent.includes("Latest entry");
    log.scrollTop = log.scrollHeight;
    window.controller.update(window.props({ ...data, state_revision: 3, activity_log_text: lines + "\nNext entry\nLast entry" }));
    const followed = log.textContent.includes("Last entry") && log.scrollHeight - log.clientHeight - log.scrollTop <= 1;
    return { rewrites, initialRows, atEnd, keptPosition, followed };
  }, bound);
  assert.deepEqual(coldLog, { rewrites: 0, initialRows: true, atEnd: true, keptPosition: true, followed: true });
  const feedback = await page.evaluate(() => {
    const host = document.getElementById("widget");
    const controls = document.createElement("div");
    controls.innerHTML = '<button data-smooth-path="a"></button><button data-visibility-path="a"></button>'
      + '<button data-clear-color-path="a" data-has-assigned-color="true"></button>'
      + '<button data-visibility-path="b" data-inherited-hidden="true"></button>';
    const red = host.querySelector('[data-color="Red"]');
    const state = { outliner_nodes: [{ name: "a", full_path: "|a" }], selected_color: "Red" };
    const paint = busy => {
      widget.hmbApplyPickerPaletteSelectionToDom(host, state, busy);
      widget.hmbSetPickerVisibilityBusy(controls, busy);
    };
    paint(true);
    const locked = red.disabled && [...controls.children].every(b => b.disabled);
    const observer = new MutationObserver(() => {});
    for (const el of [red, controls]) observer.observe(el, { attributes: true, subtree: true });
    paint(true);
    const repeated = observer.takeRecords().length;
    observer.disconnect();
    paint(false);
    const restored = !red.disabled && red.classList.contains("active") && red.getAttribute("aria-pressed") === "true"
      && controls.children[1].getAttribute("aria-disabled") === "false";
    return { locked, repeated, restored, disabled: [...controls.children].map(b => b.disabled) };
  });
  assert.deepEqual(feedback, { locked: true, repeated: 0, restored: true, disabled: [false, false, false, true] });
  await page.evaluate(() => window.controller.cleanup());
  assert.equal(await page.evaluate(() => window.focusListeners.size), 0, "Teardown must remove all window-focus handlers.");
  await page.evaluate(() => { for (let n = 0; n < 5; n++) window.dispatchEvent(new Event("focus")); });
  assert.deepEqual(failures, []);
  console.log("Picker cold-mount browser regression: PASS (actual widget factory, empty/5 Shots, ko/en, compact/expanded, remount, cancel, stale echo, Window/cross-realm focus targets and teardown).");
} finally {
  await browser?.close();
  await new Promise((resolve) => server.close(resolve));
}
