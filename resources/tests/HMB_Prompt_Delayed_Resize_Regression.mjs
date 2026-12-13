// The native allocator can keep the visible parameter row at the previous
// measured height for multiple frames while a Prompt section is being dragged.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { nativeTestBrowserPath, nativeTestPlaywright } from "./_hmb_native_editor_fixture.mjs";

const widget = "widgets/HMBPromptLibraryScopedBindingWidget.js";
const source = fs.readFileSync(process.env.HMB_PROMPT_TEST_ROOT
  ? path.join(process.env.HMB_PROMPT_TEST_ROOT, widget)
  : new URL("../../" + widget, import.meta.url), "utf8");
const origin = "https://prompt-resize.invalid";
const browser = await nativeTestPlaywright().chromium.launch({
  executablePath: nativeTestBrowserPath(), headless: true,
});
const errors = [], evidence = [];
try {
  const page = await browser.newPage({ viewport: {width: 1800, height: 2700}, serviceWorkers: "block" });
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    const url = route.request().url();
    if (url === origin + "/") return route.fulfill({contentType: "text/html", body: "<!doctype html><body></body>"});
    if (url === origin + "/widget.js") return route.fulfill({contentType: "text/javascript", body: source});
    errors.push("Unexpected request " + url);
    return route.abort();
  });
  await page.goto(origin);
  const mount = (height, scale) => page.evaluate(async ({height, scale}) => {
    const {default: mountPrompt} = await import("/widget.js");
    window.probe?.cleanup();
    document.body.innerHTML = `
      <div style="transform-origin:top left;transform:scale(${scale})">
        <div class="react-flow__node" data-id="delayed-resize" style="width:1600px;height:${height}px">
          <div id="stack" style="position:relative">
            <div style="height:42px"></div>
            <div id="row" class="flex-shrink-0">
              <div data-parameter-name="HMB_UI_STATE" class="transition-all" style="transition:all 300ms">
                <div><div><div class="widget-container"></div></div></div>
              </div>
            </div>
            <div id="measurement" class="absolute left-0 right-0 pointer-events-none"
              style="visibility:hidden;position:absolute;height:75px"></div>
          </div>
        </div>
      </div>`;
    const host = document.querySelector(".widget-container"), shell = host.closest(".react-flow__node");
    const row = document.getElementById("row"), clone = document.getElementById("measurement");
    const hosts = [];
    for (let el = host; el !== shell; el = el.parentElement) hosts.push(el);
    const channel = "11111111-1111-4111-8111-111111111111";
    const shots = Array.from({length: 5}, (_, i) => ({
      channel_uuid: channel, shot_uuid: "22222222-2222-4222-8222-00000000000" + (i+1),
      number: i+1, name: "Shot " + (i+1), selected_source_uids: [],
    }));
    const initial = {multi_shot_enabled: true, shot: shots[0], images: [], videos: [],
      image_asset: {shot_catalog: shots, shot_catalog_routing: {
        publisher_instance_uuid: channel, channel_uuid: channel, generation: 1, metadata_sha256: "a".repeat(64),
      }}};
    const commits = [];
    const props = value => ({value: JSON.stringify(value), disabled: false, onChange(raw) {
      const state = JSON.parse(raw);
      commits.push(state.__hmb_prompt_node_resize__ ?? null);
      delete state.__hmb_prompt_node_resize__;
      controller.update(props(state));
    }});
    const controller = mountPrompt(host, props(initial));
    host.dispatchEvent(new CustomEvent("hmb-color-lut-header-state", {detail: {active: true}}));
    const settle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    await settle();
    row.style.setProperty("transition-property", "height, opacity", "important");
    const old = row.offsetHeight;
    let pointerId;
    const bar = () => host.querySelector('[data-resize-group="videoText"]');
    shell.addEventListener("pointerdown", e => { pointerId = e.pointerId; }, true);
    const style = (el, name) => [el.style.getPropertyValue(name), el.style.getPropertyPriority(name)];
    const read = () => {
      const handle = bar(), rect = handle.getBoundingClientRect(), card = handle.closest(".group-card");
      const bottom = shell.getBoundingClientRect().bottom;
      return {
        shell: shell.offsetHeight, vfx: card.offsetHeight, row: row.offsetHeight,
        gap: (bottom - card.getBoundingClientRect().bottom) / scale,
        hit: document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2) === handle,
        dragging: document.body.classList.contains("hmb-group-resizing"),
        styles: hosts.map(el => ({min: style(el, "min-height"), transition: style(el, "transition-property")})),
        clone: clone.style.cssText, commits: [...commits],
      };
    };
    window.probe = {read, settle, cleanup: () => controller.cleanup(),
      async delayRow() {
        // Emulate the old React row measurement arriving after pointermove.
        // The live node should already have grown. No pointerup has occurred.
        for (const el of [host, row]) {
          el.style.height = (old - 57) + "px";
          el.style.maxHeight = old + "px";
        }
        await settle();
        return read();
      },
      cancel(type) {
        if (type === "blur") window.dispatchEvent(new Event("blur"));
        else bar().dispatchEvent(new PointerEvent("pointercancel", {pointerId, bubbles: true}));
      },
    };
    return read();
  }, {height, scale});

  const read = () => page.evaluate(async () => { await window.probe.settle(); return window.probe.read(); });
  for (const [height, scale, end] of [[1750, 1, "release"], [2112, .5, "release"],
                                     [1750, .5, "pointercancel"], [2112, 1, "blur"]]) {
    const before = await mount(height, scale);
    assert.ok(before.hit && before.gap > 64);
    const box = await page.locator('[data-resize-group="videoText"]').boundingBox();
    const x = box.x + box.width/2, y = Math.round(box.y + box.height/2);
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x, y + 32 * scale);
    const spare = await read();
    assert.equal(spare.shell, height);
    assert.equal(spare.vfx, before.vfx + 32);
    assert.ok(Math.abs(spare.gap - before.gap + 32) <= 1 && spare.hit);
    assert.deepEqual(spare.styles, before.styles);
    const delta = Math.ceil(before.gap / 2) * 2 + 120;
    await page.mouse.move(x, y + delta * scale, {steps: 5});
    const held = await page.evaluate(() => window.probe.delayRow());
    assert.equal(held.vfx, before.vfx + delta);
    assert.ok(held.dragging && held.hit && held.shell > height && held.shell < height + delta);
    assert.ok(held.gap >= 4 && held.gap <= 64, "VFX footer must follow the pointer before mouseup");
    assert.equal(held.row - before.row, held.shell - height);
    assert.deepEqual(held.commits, []);
    assert.equal(held.clone, before.clone);
    for (const style of held.styles) {
      assert.equal(style.min[1], "important");
      assert.deepEqual(style.transition, ["none", "important"]);
    }
    if (end !== "release") await page.evaluate(type => window.probe.cancel(type), end);
    await page.mouse.up();
    const after = await read();
    assert.equal(after.dragging, false);
    assert.equal(after.clone, before.clone);
    assert.deepEqual(after.styles.map(s => s.transition), before.styles.map(s => s.transition));
    assert.deepEqual(after.styles.map(s => s.min[1]), before.styles.map(s => s.min[1]));
    if (end === "release") {
      assert.equal(after.shell, held.shell);
      assert.equal(after.vfx, held.vfx);
      assert.ok(after.hit && Math.abs(after.gap - held.gap) <= 1);
      assert.deepEqual(after.commits, [{width: 1600, height: held.shell}]);
      await page.locator('[data-resize-group="videoText"]').click();
      assert.deepEqual(await read(), after, "A click after growth must not reset the saved height");
    } else {
      assert.deepEqual(after, before, end + " must undo the preview and restore native styles");
    }
    evidence.push({height, scale, end, heldHeight: held.shell, heldGap: held.gap, finalHeight: after.shell});
  }
  for (const scale of [1, .5]) {
    const initial = await mount(1750, scale);
    const result = await page.evaluate(async () => {
      const shell = document.querySelector(".react-flow__node");
      const row = shell.querySelector('[data-parameter-name="HMB_UI_STATE"]');
      const gaps = [];
      const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
      for (let i = 0; i <= 32; ++i) {
        const offset = Math.min(i, 32 - i);
        shell.style.width = (1600 + 15 * offset) + "px";
        shell.style.height = (1750 + 20 * offset) + "px";
        await frame();
        const rect = shell.getBoundingClientRect();
        gaps.push((rect.bottom - row.getBoundingClientRect().bottom) * shell.offsetHeight / rect.height);
      }
      const after = window.probe.read();
      window.probe.cleanup();
      return {gaps, after, restored: row.style.transitionProperty};
    });
    assert.ok(result.gaps.every(gap => gap >= 7 && gap <= 10), "Outer drag must repaint the whole row before release");
    assert.equal(result.after.vfx, initial.vfx);
    assert.equal(result.after.shell, initial.shell);
    assert.deepEqual(result.after.commits, []);
    assert.equal(result.restored, "all");
    evidence.push({scale, end: "outer", minGap: Math.min(...result.gaps), maxGap: Math.max(...result.gaps)});
    await page.evaluate(() => { delete window.probe; });
  }
  assert.deepEqual(errors, []);
  console.log("HMB Prompt delayed native resize passed", JSON.stringify(evidence));
} finally {
  await browser.close();
}
