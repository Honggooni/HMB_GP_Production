/** Chrome regression for native image generation, its loading state and result gallery. */
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const libraryArg = process.argv.indexOf("--library-root");
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const libraryRoot = libraryArg < 0 ? root : path.resolve(process.argv[libraryArg + 1]);
const widgetPath = path.join(libraryRoot, "widgets/HMBImageGenerationWidget.js");
const source = fs.readFileSync(widgetPath, "utf8");
const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); }
const outputArg = process.argv.indexOf("--out");
const out = outputArg < 0 ? (process.env.HMB_TEST_REPORT_DIR || path.join(root, "reports/image-generation-header-gap-20261021")) : path.resolve(process.argv[outputArg + 1]);
fs.mkdirSync(out, { recursive: true });
const report = {
  passed: false, cases: [], external_page_requests: 0, local_preview_requests: 0, widget_commands: 0,
  live_editor_actions: 0, paid_calls: 0,
  source_sha256: crypto.createHash("sha256").update(source).digest("hex"),
  screenshot_kind: "synthetic fixture of the actual widget in isolated Chrome; no live Griptape claim",
};
// The stock button remains the fallback. Only the gallery calls the SDK callback.
const headerSource = source.split("const mountedGalleries", 1)[0];
assert.doesNotMatch(headerSource, /\bResizeObserver\b/);
assert.doesNotMatch(headerSource, /\b(?:fetch|XMLHttpRequest|WebSocket|setInterval)\b/);
assert.doesNotMatch(headerSource, /\bsetTimeout\(/);
assert.doesNotMatch(source, /\b(?:fetch|XMLHttpRequest|WebSocket)\b/);
assert.doesNotMatch(headerSource, /\b(?:onChange|onCommand)\b/);
assert.equal([...source.matchAll(/\bcurrentProps\.onChange\(/g)].length, 1);
// Approved DOM-only portal lifecycle; provider/engine transports remain forbidden.
const listenedEvents = [...source.matchAll(/(?:addEventListener|removeEventListener)\?\.\("([^"]+)"/g)].map(match => match[1]);
assert.deepEqual(listenedEvents, ["hmb-color-lut-header-state", "hmb-color-lut-header-state"]);
assert.deepEqual([...source.matchAll(/announce\("([^"]+)"\)/g)].map(match => match[1]), ["retire", "ready"]);
assert.match(source, /new win\.CustomEvent\(`hmb-color-lut-header-\$\{phase\}`/);
const moduleUrl = "data:text/javascript;base64," + Buffer.from(source).toString("base64");
const browser = await playwright.chromium.launch({
  headless: true,
  executablePath: process.env.HMB_WIDGET_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  args: ["--disable-background-networking", "--no-first-run", "--disable-extensions"],
});
try {
  const page = await browser.newPage({ viewport: { width: 1320, height: 720 }, deviceScaleFactor: 1 });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    if (route.request().url().startsWith("http://127.0.0.1:8912/images/")) {
      report.local_preview_requests++;
      const color = route.request().url().endsWith("/one") ? "#73b6db" : "#d18d83";
      return route.fulfill({ contentType: "image/svg+xml", body: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 90">
        <rect width="160" height="90" fill="${color}"/><path d="M0 80 46 24 92 67 116 42 160 77V90H0" fill="#27273b"/>
      </svg>` });
    }
    report.external_page_requests++;
    return route.abort();
  });
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>
    body{margin:24px;background:#080b13;color:#e6edf7;font:14px system-ui}
    #host{width:440px;min-width:0;box-sizing:border-box}
    #carrier{width:100%;min-width:0}#native{height:28px;width:200px}
    #neighbor{padding:7px;color:rgb(120,130,140)}
  </style><section id="host"><div id="carrier"></div>
  <input id="native" value="Preserved native input"><button id="native-action">Native action</button></section>
  <span id="neighbor">Unrelated native content</span>`);
  await page.evaluate(async url => {
    window.headerModule = await import(url);
    window.forbiddenContext = new Proxy({value: "HMBImageGeneration"}, {
      get(target, key) { if (key === "value") return target.value; throw new Error("Widget accessed unexpected engine context"); },
    });
    window.mount = () => headerModule.default(document.querySelector("#carrier"), forbiddenContext);
    window.handle = mount();
    window.originalHeader = document.querySelector(".hmb-image-generation-header");
    window.originalNative = document.querySelector("#native");
    window.nativeClicks = 0;
    document.querySelector("#native-action").addEventListener("click", () => nativeClicks++);
  }, moduleUrl);
  assert.equal(await page.locator(".hmb-image-generation-header__badge").textContent(), "IG");
  assert.equal(await page.locator(".hmb-image-generation-header__title").textContent(), "HMBImageGeneration");
  assert.equal(await page.locator("[data-hmb-image-generate]").isVisible(), false);
  assert.equal(await page.locator(".hmb-image-generation-header").evaluate(node => getComputedStyle(node).backgroundImage.includes("linear-gradient")), true);
  assert.equal(await page.locator(".hmb-image-generation-header__badge").evaluate(node => getComputedStyle(node).color), "rgb(244, 114, 182)");
  report.cases.push("64px HMB jewel-pink gradient, IG badge and exact title; legacy static header value works");

  const geometries = [];
  for (const width of [440, 600, 800, 1200]) {
    const geometry = await page.evaluate(width => {
      const host = document.querySelector("#host");
      host.style.width = width + "px";
      const header = document.querySelector(".hmb-image-generation-header");
      const title = document.querySelector(".hmb-image-generation-header__title");
      const rect = header.getBoundingClientRect();
      return { width, height: rect.height, renderedWidth: rect.width,
        hostWidth: host.clientWidth, hostScrollWidth: host.scrollWidth,
        titleClipped: title.scrollWidth > title.clientWidth,
        headerOverflow: header.scrollWidth > header.clientWidth };
    }, width);
    assert.equal(geometry.height, 64);
    assert.equal(geometry.renderedWidth, width);
    assert.equal(geometry.hostScrollWidth, geometry.hostWidth);
    assert.equal(geometry.titleClipped, false);
    assert.equal(geometry.headerOverflow, false);
    geometries.push(geometry);
  }
  report.geometries = geometries;
  report.cases.push("440/600/800/1200px actual Chrome geometry has fixed 64px height and no title/bottom/horizontal clipping");

  // The SDK renders invisible measurement copies before or after the visible
  // row. They must reserve height without claiming the gallery or its billing.
  const copies = await page.evaluate(async () => {
    const outcomes = [];
    for (const hiddenFirst of [false, true]) {
      const node = document.createElement("article");
      node.className = "react-flow__node bg-card";
      node.dataset.id = "generation";
      node.innerHTML = '<div class="absolute left-0 right-0 pointer-events-none" style="visibility:hidden"></div><div data-stack-row></div>';
      document.body.append(node);
      const hidden = node.firstElementChild, visible = node.lastElementChild;
      const carrier = parent => {
        const el = parent.appendChild(document.createElement("div"));
        el.className = "widget-container nowheel"; el.style.height = "40px";
        return el;
      };
      const log = [];
      const props = role => ({parameterName:"HMB_IMAGE_GENERATION_GALLERY", value:JSON.stringify({
        kind:"gallery", generation_limit:5, gallery_runtime_id:"b".repeat(32), gallery_revision:1,
        images:[], jobs:[], billing:{mode:"manual", ready:false, projects:[], revision:1}
      }), onChange:raw => log.push([role, JSON.parse(raw).action])});
      const mirror = carrier(hidden), small = carrier(hidden);
      const measureHeader = headerModule.default(small, forbiddenContext);
      const duplicate = () => headerModule.default(mirror, props("measure"));
      const live = () => headerModule.default(carrier(visible), props("live"));
      const first = hiddenFirst ? duplicate() : live();
      const second = hiddenFirst ? live() : duplicate();
      const [measurement, gallery] = hiddenFirst ? [first, second] : [second, first];
      const header = carrier(visible);
      const controls = () => Boolean(header.querySelector("[data-hmb-image-generate]:not([hidden])")
        && header.querySelector("[data-image-billing]:not([hidden])"));
      let ready = false;
      document.addEventListener("hmb-color-lut-header-ready", () => { ready = controls(); }, {once:true});
      const main = headerModule.default(header, forbiddenContext);
      mirror.style.height = "40px";
      measurement.update(props("measure"));
      await Promise.resolve();
      const measured = [small.offsetHeight, mirror.offsetHeight, hidden.querySelectorAll("button, img").length];
      measurement.cleanup(); measureHeader.cleanup();
      const retained = controls();
      const restored = [small.offsetHeight, mirror.offsetHeight];
      gallery.cleanup(); main.cleanup();
      // Reuse a former measurement slot, then make sure its old cleanup
      // cannot detach a later visible mount.
      const reuse = headerModule.default(mirror, props("measure"));
      visible.append(mirror); reuse.update(props("reused"));
      await Promise.resolve();
      const promoted = mirror.querySelectorAll(".hmb-image-generation-gallery").length;
      reuse.cleanup(); measurement.cleanup();
      outcomes.push({ready, log, measured, retained, restored, promoted, closed:mirror.offsetHeight});
      node.remove();
    }
    return outcomes;
  });
  for (const copy of copies) assert.deepEqual(copy, {
    ready:true, log:[["live","billing_refresh"],["reused","billing_refresh"]],
    measured:[64,200,0], retained:true, restored:[40,40], promoted:1, closed:40,
  });
  report.widget_commands += 4;
  report.cases.push("Both native measurement orders reserve only height, initialise live controls before ready and issue one billing read per visible gallery");

  // Frontend d8/YTr mounts into a 40px carrier for render(-1). Jkr measures
  // its wrapper; qkr allocates visible row height independently. This reproduces
  // that DOM boundary, not a supposed SDK hardcoded 300px minimum.
  const nodeSource = fs.readFileSync(path.join(libraryRoot, "HMBImageGeneration.py"), "utf8");
  const metadata = nodeSource.match(/name=_IMAGE_UI[\s\S]*?ui_options=\{([\s\S]*?)\}\)\)/)?.[1] || "";
  for (const key of ["expandable", "resizable"]) assert.match(metadata, new RegExp(`"${key}": False`));
  for (const key of ["height", "min_height", "max_height", "widget_height"]) assert.match(metadata, new RegExp(`"${key}": 64`));
  assert.match(metadata, /"compact": True/);
  const hostBoundary = await page.evaluate(() => {
    const measure = document.createElement("div");
    measure.style.cssText = "position:absolute;left:0;right:0;visibility:hidden;pointer-events:none;width:600px";
    const ref = document.createElement("div"), wrapper = document.createElement("div"), carrier = document.createElement("div");
    wrapper.style.cssText = "display:flex;flex-direction:column;width:100%;height:100%;min-height:0";
    carrier.className = "widget-container flex flex-col w-full h-full min-h-0 nodrag nowheel";
    carrier.style.cssText = "display:flex;flex-direction:column;width:100%;height:40px;min-height:0";
    wrapper.append(carrier); ref.append(wrapper); measure.append(ref); document.body.append(measure);
    const before = ref.getBoundingClientRect().height;
    const h = headerModule.default(carrier, forbiddenContext);
    const measured = Math.ceil(ref.getBoundingClientRect().height);
    const outer = document.createElement("div"); outer.style.cssText = `flex-shrink:0;overflow:hidden;height:${measured}px`;
    measure.remove(); const body = document.createElement("div");
    body.style.cssText = "display:flex;flex-direction:column;gap:12px;width:600px";
    const native = document.createElement("input"); native.value = "Preserved next native control";
    outer.append(wrapper); body.append(outer, native); document.body.append(body);
    const gap = native.getBoundingClientRect().top - carrier.querySelector(".hmb-image-generation-header").getBoundingClientRect().bottom;
    const result = { before, measured, visibleRowHeight: outer.getBoundingClientRect().height, gap };
    h.cleanup(); body.remove(); return result;
  });
  assert.deepEqual(hostBoundary, { before: 40, measured: 64, visibleRowHeight: 64, gap: 12 });
  report.host_boundary = hostBoundary;
  report.cases.push("40px hidden measurement carrier becomes 64px; non-expandable visible row has 12px native-control gap");

  report.zoom_geometries = [];
  for (const zoom of [0.5, 0.75, 1, 1.25, 1.5]) {
    for (const width of [440, 600, 800, 1200]) {
      const geometry = await page.evaluate(({ zoom, width }) => {
        const host = document.querySelector("#host");
        host.style.width = width + "px"; host.style.transformOrigin = "top left"; host.style.transform = `scale(${zoom})`;
        const header = document.querySelector(".hmb-image-generation-header");
        return { zoom, width, height: header.getBoundingClientRect().height,
          paintedWidth: header.getBoundingClientRect().width, horizontalOverflow: header.scrollWidth > header.clientWidth };
      }, { zoom, width });
      assert.equal(geometry.height, 64 * zoom); assert.equal(geometry.paintedWidth, width * zoom);
      assert.equal(geometry.horizontalOverflow, false); report.zoom_geometries.push(geometry);
    }
  }
  await page.evaluate(() => { document.querySelector("#host").style.transform = ""; });
  report.cases.push("440/600/800/1200px at 0.5/0.75/1/1.25/1.5 canvas zoom retains logical 64px header without clipping");

  await page.locator("#native").focus();
  assert.equal(await page.evaluate(async () => {
    const mutations = [];
    const observer = new MutationObserver(items => mutations.push(...items));
    observer.observe(document.querySelector("#carrier"), { attributes: true, attributeFilter: ["style"] });
    for (let index = 0; index < 1000; index++) {
      handle.update({ disabled: index % 2 === 0, locked: true, value: { job_id: "different-task-" + index } });
      if (mount() !== handle) return false;
    }
    await Promise.resolve(); observer.disconnect();
    window.repeatedStyleMutations = mutations.length;
    return mutations.length === 0 && document.activeElement === originalNative
      && document.querySelector("#native") === originalNative
      && originalNative.value === "Preserved native input"
      && document.querySelector(".hmb-image-generation-header") === originalHeader
      && document.querySelectorAll(".hmb-image-generation-header").length === 1;
  }), true);
  report.repeated_update_style_mutations = await page.evaluate(() => repeatedStyleMutations);
  assert.equal(await page.locator("#neighbor").evaluate(node => getComputedStyle(node).color), "rgb(120, 130, 140)");
  await page.locator("#native-action").click();
  assert.equal(await page.evaluate(() => nativeClicks), 1);
  report.cases.push("1000 update/remount calls, disabled/lock/task changes preserve header identity, native focus/value and native action; CSS is scoped");

  await page.evaluate(() => {
    const host = document.querySelector("#host");
    host.className = "react-flow__node";
    host.dataset.id = "HMB Image Generation";
    window.nativeGenerationClicks = 0;
    window.attachNativeGenerate = () => {
      const row = document.createElement("div");
      row.dataset.parameterName = "generate_image";
      row.dataset.paramNode = host.dataset.id;
      row.innerHTML = '<button type="button">이미지 생성</button>';
      row.firstElementChild.addEventListener("click", () => nativeGenerationClicks++);
      host.append(row);
      return row.firstElementChild;
    };
    window.nativeGenerate = attachNativeGenerate();
    handle.update(forbiddenContext);
  });
  const headerGenerate = page.getByRole("button", { name: "이미지 생성", exact: true });
  assert.equal(await headerGenerate.count(), 1);
  const spacing = await headerGenerate.evaluate(generate => {
    const slot = document.querySelector("[data-hmb-native-actions]");
    const group = document.createElement("div");
    group.style.cssText = "display:flex;align-items:center;gap:.25rem";
    for (const label of ["잠금", "초기화"]) {
      const button = document.createElement("button");
      button.ariaLabel = label;
      button.style.cssText = "width:2rem;height:2rem";
      group.append(button);
    }
    slot.append(group);
    document.querySelector("#carrier").dispatchEvent(new CustomEvent("hmb-color-lut-header-state", {detail:{active:true}}));
    const [lock, reset, play] = [...group.children, generate].map(el => el.getBoundingClientRect());
    return {gaps:[reset.left-lock.right, play.left-reset.right], tops:[lock.top, reset.top, play.top],
      heights:[lock.height, reset.height, play.height]};
  });
  assert.deepEqual(spacing.gaps, [4, 4]);
  assert.equal(new Set(spacing.tops).size, 1);
  assert.deepEqual(spacing.heights, [32, 32, 32]);
  report.action_spacing = spacing;
  await headerGenerate.click();
  assert.equal(await page.evaluate(() => nativeGenerationClicks), 1);
  await page.evaluate(() => handle.update({value: JSON.stringify({busy: true, revision: 1})}));
  assert.equal(await headerGenerate.isDisabled(), false);
  assert.equal(await headerGenerate.getAttribute("aria-busy"), null);
  await headerGenerate.click();
  assert.equal(await page.evaluate(() => nativeGenerationClicks), 2);
  await page.evaluate(() => { nativeGenerate.disabled = true; });
  await page.waitForFunction(() => document.querySelector("[data-hmb-image-generate]").disabled);
  await page.evaluate(() => document.querySelector("[data-hmb-image-generate]").click());
  assert.equal(await page.evaluate(() => nativeGenerationClicks), 2);
  await page.evaluate(() => {
    nativeGenerate.parentElement.remove();
    window.nativeGenerate = attachNativeGenerate();
  });
  await page.waitForFunction(() => !document.querySelector("[data-hmb-image-generate]").disabled);
  await headerGenerate.focus();
  await page.keyboard.press("Enter");
  assert.equal(await page.evaluate(() => nativeGenerationClicks), 3);
  assert.equal(await headerGenerate.isDisabled(), false);
  await page.locator("#host").screenshot({ path: path.join(out, "header-generate.png") });
  await page.evaluate(() => { nativeGenerate.parentElement.remove(); });
  await page.waitForFunction(() => document.querySelector("[data-hmb-image-generate]").hidden);
  report.cases.push("one native generation command per pointer or keyboard activation, including during gallery generation, and native disabled state retained");

  await page.evaluate(() => {
    const canvas = document.createElement("div");
    canvas.className = "react-flow";
    canvas.style.cssText = "width:1200px;height:660px;position:relative;overflow:hidden";
    const pane = document.createElement("div"); pane.className = "react-flow__pane";
    const viewport = document.createElement("div"); viewport.className = "react-flow__viewport";
    viewport.style.transformOrigin = "0 0";
    const host = document.querySelector("#host");
    host.style.width = "440px";
    document.body.prepend(canvas);
    viewport.append(host); pane.append(viewport); canvas.append(pane);
    const makePort = id => {
      const port = document.createElement("span");
      port.className = "react-flow__handle source";
      port.dataset.handleid = "IMAGE_OUT";
      port.id = id;
      port.innerHTML = '<svg width="16" height="16"><circle cx="8" cy="8" r="6" stroke="#dd4477" fill="transparent"/></svg>';
      return port;
    };
    const other = document.createElement("div"); other.className = "react-flow__node";
    other.id = "other-canvas-node";
    other.append(makePort("other-image-out")); viewport.append(other);
    host.append(makePort("expected-image-out"));
    function appendReference(parent, id, fill, marked) {
      const row = document.createElement("div");
      if (marked) row.setAttribute("data-hmb-image-reference-port", "");
      const port = makePort(id);
      port.className = "react-flow__handle target";
      port.dataset.handleid = "legacy reference socket";
      port.querySelector("circle").setAttribute("fill", fill);
      row.append(port);
      parent.append(row);
    }
    appendReference(host, "image-reference-connected", "#dd4477", true);
    appendReference(host, "image-reference-empty", "transparent", true);
    appendReference(other, "stock-image-reference", "#dd4477", false);
    const carrier = document.createElement("div");
    carrier.id = "gallery-carrier";
    carrier.style.cssText = "height:40px;width:440px";
    document.querySelector("#host").appendChild(carrier);
    window.first = {id: "first", url: "http://127.0.0.1:8912/images/one", name: "첫 번째 이미지"};
    window.second = {id: "second", url: "http://127.0.0.1:8912/images/two", name: "두 번째 이미지"};
    window.unavailable = {id: "missing", url: "https://example.invalid/missing", name: "이동된 이미지"};
    window.galleryActions = [];
    window.dropBegins = [];
    window.dropCancellations = [];
    window.canvasSelection = () => Array.from(canvas.querySelectorAll(".react-flow__node.selected"), node => node.id);
    window.__hmbBeginImageCanvasDrop = dropCanvas => {
      if (dropCanvas !== canvas) throw new Error("drop ticket was issued for the wrong canvas");
      const ticket = `hmb-image-canvas-drop-${(dropBegins.length + 1).toString(16).padStart(32, "0")}`;
      dropBegins.push({ticket, selection:canvasSelection()});
      return ticket;
    };
    window.__hmbCancelImageCanvasDrop = ticket => dropCancellations.push(ticket);
    window.completeGalleryDrop = ticket => {
      if (!dropBegins.some(drop => drop.ticket === ticket) || dropCancellations.includes(ticket)) {
        throw new Error("native completion received an unknown or cancelled drop ticket");
      }
      const loader = document.createElement("div");
      loader.id = "new-image-loader";
      loader.className = "react-flow__node selected";
      for (const previous of canvas.querySelectorAll(".react-flow__node.selected")) previous.classList.remove("selected");
      viewport.appendChild(loader);
    };
    window.gallerySelected = "";
    window.galleryExplicit = false;
    window.rejectSelection = false;
    window.rejectLoad = false;
    window.rejectRemove = false;
    window.galleryValue = (images, busy = false, jobs = []) => ({
      value: JSON.stringify({kind: "gallery", images, busy, jobs, selected_image_id: gallerySelected, selection_explicit: galleryExplicit}),
      onChange: raw => {
        const command = JSON.parse(raw);
        galleryActions.push(command);
        if (command.action === "load") return rejectLoad ? Promise.reject(new Error("fixture engine rejected the loader")) : undefined;
        if (command.action === "remove") {
          if (rejectRemove) return Promise.reject(new Error("fixture engine rejected list removal"));
          if (gallerySelected === command.image_id) {
            window.gallerySelected = "";
            window.galleryExplicit = false;
          }
          window.gallery.update(galleryValue(images.filter(image => image.id !== command.image_id), busy, jobs));
          return;
        }
        if (command.action !== "select") return;
        if (rejectSelection) return Promise.reject(new Error("fixture engine rejected selection"));
        window.gallerySelected = command.image_id;
        window.galleryExplicit = true;
        window.gallery.update(galleryValue(images, busy, jobs));
      },
    });
    window.gallery = headerModule.default(carrier, galleryValue([first]));
    window.firstTile = carrier.querySelector(".hmb-image-generation-gallery__item");
  });
  const gallery = page.getByRole("region", { name: "생성 이미지 모아보기" });
  assert.equal(await gallery.evaluate(node => node.getBoundingClientRect().height), 200);
  const firstTile = gallery.locator('.hmb-image-generation-gallery__item[title="첫 번째 이미지"]');
  const firstPreview = gallery.getByRole("button", { name: "첫 번째 이미지 크게 보기" });
  const firstSelect = gallery.getByRole("button", { name: "첫 번째 이미지 Image Out으로 선택" });
  const viewer = gallery.getByRole("dialog");
  assert.equal(await firstSelect.textContent(), "선택");
  assert.equal(await firstTile.locator(".hmb-image-generation-gallery__preview").count(), 0);
  assert.equal(await firstPreview.locator("img").count(), 1);
  const unselectedColor = await firstSelect.evaluate(node => getComputedStyle(node).backgroundColor);
  await firstPreview.click();
  await viewer.waitFor();
  assert.equal(await page.evaluate(() => galleryActions.length), 0);
  await page.waitForFunction(() => document.querySelector(".hmb-image-generation-gallery__viewer img").naturalWidth > 0);
  await page.evaluate(() => window.gallery.update(galleryValue([first], true)));
  assert.equal(await viewer.isVisible(), true);
  await page.evaluate(() => window.gallery.update(galleryValue([first])));
  assert.equal(await viewer.isVisible(), true);
  await page.keyboard.press("Escape");
  assert.equal(await viewer.isVisible(), false);
  await page.evaluate(() => {
    const active = [
      {id: "first-job", state: "generating", message: ""},
      {id: "second-job", state: "generating", message: ""},
      {id: "legacy-job", state: "queued", message: "대기 중"},
    ];
    window.gallery.update(galleryValue([first], true, active));
    window.nativeGenerate = attachNativeGenerate();
    nativeGenerate.addEventListener("click", () => window.gallery.update(galleryValue([first], true, [
      ...active, {id: "new-job", state: "generating", message: ""},
    ])), {once: true});
    window.secondJobCard = document.querySelectorAll(".hmb-image-generation-gallery__job")[1];
  });
  const jobs = gallery.locator(".hmb-image-generation-gallery__job");
  const visibleJobs = () => jobs.evaluateAll(cards => cards.map(card => ({
    text: card.textContent, state: card.dataset.state, spin: getComputedStyle(card, "::before").animationName,
  })));
  const activeCard = {text: "생성 중…", state: "generating", spin: "hmb-image-gallery-spin"};
  assert.deepEqual(await visibleJobs(), [activeCard, activeCard, activeCard]);
  assert.equal(await headerGenerate.isDisabled(), false);
  await headerGenerate.click();
  assert.equal(await page.evaluate(() => nativeGenerationClicks), 4);
  assert.deepEqual(await visibleJobs(), [activeCard, activeCard, activeCard, activeCard]);
  assert.equal(await jobs.nth(1).evaluate(card => card === window.secondJobCard), true);
  assert.equal(await firstTile.isVisible(), true);
  await gallery.screenshot({ path: path.join(out, "generation-gallery-concurrent.png") });
  await page.evaluate(() => window.gallery.update(galleryValue([second, first], true, [
    {id: "second-job", state: "failed", message: "테스트 오류"},
    {id: "legacy-job", state: "generating", message: ""},
  ])));
  assert.deepEqual(await visibleJobs(), [{text: "생성 실패테스트 오류", state: "failed", spin: "none"}, activeCard]);
  assert.equal(await jobs.first().evaluate(card => card === window.secondJobCard), true);
  assert.equal(await firstTile.isVisible(), true);
  assert.equal(await gallery.getByRole("button", { name: "두 번째 이미지 크게 보기" }).isVisible(), true);
  report.cases.push("concurrent and older accepted entries each spin, a new native click adds its own active card, and out-of-order completion preserves active and prior results");
  await page.evaluate(() => { window.rejectSelection = true; });
  await firstSelect.click();
  await gallery.getByText("이미지를 선택하지 못했습니다.").waitFor();
  assert.equal(await firstSelect.getAttribute("aria-pressed"), "false");
  await page.evaluate(() => { window.rejectSelection = false; });
  await firstSelect.click();
  assert.equal(await firstSelect.getAttribute("aria-pressed"), "true");
  assert.notEqual(await firstSelect.evaluate(node => getComputedStyle(node).backgroundColor), unselectedColor);
  assert.equal(await firstTile.evaluate(tile => getComputedStyle(tile).boxShadow.includes("88, 170, 255")), true);
  await page.mouse.move(1300, 700);
  assert.equal(await firstSelect.evaluate(node => getComputedStyle(node).backgroundColor), "rgb(88, 170, 255)");
  assert.equal(await page.locator("#expected-image-out circle").evaluate(circle => getComputedStyle(circle).stroke), "rgb(88, 170, 255)");
  assert.equal(await page.locator("#other-image-out circle").evaluate(circle => getComputedStyle(circle).stroke), "rgb(221, 68, 119)");
  const paintedReference = selector => page.locator(`${selector} circle`).evaluate(circle => {
    const style = getComputedStyle(circle);
    return {stroke:style.stroke,fill:style.fill};
  });
  assert.deepEqual(await paintedReference("#image-reference-connected"),{stroke:"rgb(88, 170, 255)",fill:"rgb(88, 170, 255)"});
  assert.deepEqual(await paintedReference("#image-reference-empty"),{stroke:"rgb(88, 170, 255)",fill:"rgba(0, 0, 0, 0)"});
  assert.deepEqual(await paintedReference("#stock-image-reference"),{stroke:"rgb(221, 68, 119)",fill:"rgb(221, 68, 119)"});
  assert.equal(await page.locator("#image-reference-connected").getAttribute("data-handleid"),"legacy reference socket");
  report.cases.push("Opted-in Image Generation list handles fill blue when connected, remain hollow when empty, and preserve native identity and stock colors");
  await page.evaluate(() => window.gallery.update(galleryValue([second, first, unavailable])));
  assert.deepEqual(await gallery.locator(".hmb-image-generation-gallery__item").evaluateAll(items => items.map(item => item.title)),
    ["두 번째 이미지", "첫 번째 이미지", "이동된 이미지"]);
  assert.equal(await firstTile.evaluate(tile => tile === window.firstTile), true);
  assert.equal(await gallery.getByRole("button", { name: "이동된 이미지 크게 보기" }).isDisabled(), true);
  assert.equal(await firstSelect.getAttribute("aria-pressed"), "true");
  const secondSelect = gallery.getByRole("button", {name: "두 번째 이미지 Image Out으로 선택"});
  await page.evaluate(() => { window.gallerySelected = "second"; window.gallery.update(galleryValue([second, first, unavailable])); });
  assert.equal(await secondSelect.getAttribute("aria-pressed"), "true");
  assert.equal(await firstSelect.getAttribute("aria-pressed"), "false");
  assert.equal(await firstSelect.evaluate(node => getComputedStyle(node).backgroundColor), unselectedColor);
  await page.evaluate(() => { window.gallerySelected = "first"; window.gallery.update(galleryValue([second, first, unavailable])); });
  await firstPreview.focus();
  await page.keyboard.press("Enter");
  assert.equal(await viewer.locator("strong").textContent(), "첫 번째 이미지");
  const strip = viewer.getByRole("group", { name: "미리보기 이미지 목록" });
  assert.deepEqual(await strip.locator(".hmb-image-generation-gallery__viewer-thumb").evaluateAll(items => items.map(item => item.title)),
    ["두 번째 이미지", "첫 번째 이미지", "이동된 이미지"]);
  await strip.getByRole("button", { name: "두 번째 이미지", exact: true }).click();
  assert.equal(await viewer.locator("strong").textContent(), "두 번째 이미지");
  assert.equal(await strip.getByRole("button", { name: "두 번째 이미지", exact: true }).getAttribute("aria-current"), "true");
  await viewer.getByRole("button", { name: "다음 이미지" }).click();
  assert.equal(await viewer.locator("strong").textContent(), "첫 번째 이미지");
  assert.equal(await viewer.getByRole("button", { name: "닫기" }).evaluate(button => button === document.activeElement), true);
  await page.keyboard.press("ArrowLeft");
  assert.equal(await viewer.locator("strong").textContent(), "두 번째 이미지");
  assert.equal(await viewer.getByRole("button", { name: "이전 이미지" }).isDisabled(), true);
  await viewer.getByRole("button", { name: "닫기" }).click();
  assert.equal(await viewer.isVisible(), false);
  assert.equal(await firstSelect.getAttribute("aria-pressed"), "true");
  assert.deepEqual(await page.evaluate(() => galleryActions), [
    {schema: "hmb-image-gallery-action-v1", action: "select", image_id: "first"},
    {schema: "hmb-image-gallery-action-v1", action: "select", image_id: "first"},
  ]);
  report.cases.push("Korean toggle selection and blue native output; clickable thumbnail, keyboard, strip and arrows never change output");
  await page.waitForFunction(() => [...document.querySelectorAll(".hmb-image-generation-gallery__media img")]
    .every(img => img.naturalWidth > 0));
  await gallery.screenshot({ path: path.join(out, "generation-gallery.png") });
  await firstPreview.click();
  await viewer.screenshot({ path: path.join(out, "generation-gallery-viewer.png") });
  await page.keyboard.press("Escape");
  await page.evaluate(() => {
    window.longGallery = [second, ...Array.from({length:20}, (_, index) => ({...first, id:`filmstrip-${index}`, name:`목록 이미지 ${index + 1}`})), first];
    window.gallery.update(galleryValue(longGallery));
  });
  await firstPreview.click();
  assert.equal(await strip.getByRole("button", { name: "첫 번째 이미지", exact: true }).getAttribute("aria-current"), "true");
  const currentThumbVisible = await strip.evaluate(rail => {
    const current = rail.querySelector('[aria-current="true"]').getBoundingClientRect();
    const stripBox = rail.getBoundingClientRect();
    return rail.scrollLeft > 0 && current.left >= stripBox.left && current.right <= stripBox.right;
  });
  assert.equal(currentThumbVisible, true);
  const stripUpdates = await strip.evaluate(rail => {
    const current = rail.querySelector('[aria-current="true"]').parentElement;
    let reads = 0;
    for (const target of [current, rail]) {
      target.getBoundingClientRect = function () {
        ++reads;
        return Element.prototype.getBoundingClientRect.call(this);
      };
    }
    try {
      // The user has scrolled away from the selected thumbnail while jobs run.
      rail.scrollLeft = 0;
      for (let i = 0; i < 20; i++) {
        gallery.update(galleryValue(longGallery, true, [{id:"pending-" + i, state:"generating"}]));
      }
      const repeats = {reads, scrollLeft:rail.scrollLeft,
        latest:!!document.querySelector('[data-job-id="pending-19"]')};
      const changed = [...longGallery];
      [changed[0], changed[1]] = [changed[1], changed[0]];
      gallery.update(galleryValue(changed));
      const reordered = rail.querySelector(".hmb-image-generation-gallery__viewer-thumb").title === changed[0].name
        && rail.scrollLeft > 0;
      changed[0] = {...changed[0], name:"교체된 이미지", url:second.url};
      gallery.update(galleryValue(changed));
      const thumb = rail.querySelector(".hmb-image-generation-gallery__viewer-thumb");
      const replaced = thumb.title === changed[0].name && thumb.querySelector("img").src === second.url;
      document.querySelector('.hmb-image-generation-gallery__item img').dispatchEvent(new Event("error"));
      return {repeats, reordered, replaced, unavailable:thumb.disabled && thumb.querySelector("img").hidden};
    } finally {
      for (const target of [current, rail]) delete target.getBoundingClientRect;
    }
  });
  console.log("Image viewer after 20 job updates with 22 images", stripUpdates);
  assert.deepEqual(stripUpdates, {repeats:{reads:0, scrollLeft:0, latest:true},
    reordered:true, replaced:true, unavailable:true});
  report.viewer_updates = stripUpdates;
  await page.keyboard.press("Escape");
  await page.evaluate(() => window.gallery.update(galleryValue([second, first, unavailable])));
  await page.evaluate(() => {
    document.querySelector("#host").classList.add("selected");
    document.querySelector("#other-canvas-node").classList.add("selected");
  });
  const ticket = index => `hmb-image-canvas-drop-${index.toString(16).padStart(32, "0")}`;
  const startingSelection = ["host", "other-canvas-node"];
  const drop = await page.evaluate(() => {
    const pane = document.querySelector(".react-flow__pane");
    const viewport = pane.querySelector(".react-flow__viewport");
    viewport.style.transform = "translate(50px, 20px) scale(0.5)";
    const rect = viewport.getBoundingClientRect();
    const dataTransfer = new DataTransfer();
    const draggedTile = document.querySelector('.hmb-image-generation-gallery__item[title="두 번째 이미지"]');
    const thumbnail = draggedTile.querySelector(".hmb-image-generation-gallery__media");
    const run = (el, type, transfer = dataTransfer) => el.dispatchEvent(new DragEvent(type, {
      bubbles: true, cancelable: true, dataTransfer: transfer, clientX: rect.left + 250, clientY: rect.top + 150,
    }));
    const selectBlocked = !run(draggedTile.querySelector(".hmb-image-generation-gallery__select"), "dragstart");
    run(thumbnail, "dragstart");
    const ownNode = run(draggedTile, "drop");
    const accepts = !run(pane, "dragover");
    const acceptedDrop = !run(pane, "drop");
    const duplicateIgnored = run(pane, "drop");
    run(thumbnail, "dragend");
    thumbnail.dispatchEvent(new MouseEvent("click", {bubbles:true, cancelable:true, detail:1}));
    const suppressedPreview = !document.querySelector(".hmb-image-generation-gallery__viewer").open;
    viewport.style.removeProperty("transform");
    return { selectBlocked, ownNode, accepts, acceptedDrop, duplicateIgnored, suppressedPreview, types: [...dataTransfer.types],
      effect: dataTransfer.effectAllowed, commands: galleryActions.slice(2) };
  });
  assert.equal(drop.selectBlocked && drop.ownNode && drop.accepts && drop.acceptedDrop && drop.duplicateIgnored && drop.suppressedPreview, true);
  assert.deepEqual(drop.types, ["application/x-hmb-generated-image"]);
  assert.deepEqual(drop.commands, [{schema: "hmb-image-gallery-action-v1", action: "load", image_id: "second", x: 500, y: 300, drop_selection:ticket(1)}]);
  assert.deepEqual(await page.evaluate(() => canvasSelection()), startingSelection);
  assert.equal(await page.locator("#new-image-loader").count(), 0);
  const physicalDrag = gallery.getByRole("button", { name: "두 번째 이미지 크게 보기" });
  await physicalDrag.dragTo(page.locator(".react-flow__pane"), {targetPosition: {x:600, y:240}});
  const physical = await page.evaluate(() => galleryActions.slice(3));
  assert.deepEqual(physical, [{schema: "hmb-image-gallery-action-v1", action: "load", image_id: "second", x: 600, y: 240, drop_selection:ticket(2)}]);
  assert.deepEqual(await page.evaluate(() => dropBegins), [
    {ticket:ticket(1), selection:startingSelection}, {ticket:ticket(2), selection:startingSelection},
  ]);
  assert.deepEqual(await page.evaluate(() => canvasSelection()), startingSelection);
  await page.evaluate(value => completeGalleryDrop(value), ticket(2));
  assert.deepEqual(await page.evaluate(() => canvasSelection()), ["new-image-loader"]);
  assert.equal(await viewer.isVisible(), false);
  await physicalDrag.click();
  assert.equal(await viewer.locator("strong").textContent(), "두 번째 이미지");
  await page.keyboard.press("Escape");
  assert.deepEqual(await gallery.locator(".hmb-image-generation-gallery__item").evaluateAll(items => items.map(item => item.title)),
    ["두 번째 이미지", "첫 번째 이미지", "이동된 이미지"]);
  assert.equal(await firstSelect.getAttribute("aria-pressed"), "true");
  report.cases.push("thumbnail drag opens only the loader, suppresses the preview gesture, and preserves gallery order");
  await page.evaluate(() => { window.rejectLoad = true; });
  await physicalDrag.dragTo(page.locator(".react-flow__pane"), {targetPosition: {x:620, y:260}});
  await gallery.getByText("HMB Image Loader를 만들지 못했습니다.").waitFor();
  assert.deepEqual(await page.evaluate(() => dropCancellations), [ticket(3)]);
  assert.deepEqual(await page.evaluate(() => canvasSelection()), ["new-image-loader"]);
  assert.equal(await page.locator("#new-image-loader").count(), 1);
  report.cases.push("void gallery transport keeps canvas selection pending, native success selects its loader and rejected transport cancels its ticket");
  await firstSelect.click();
  assert.equal(await page.evaluate(() => galleryActions.length), 5);
  await page.evaluate(() => { window.galleryExplicit = false; window.gallery.update(galleryValue([second, first, unavailable])); });
  await firstSelect.click();
  assert.equal(await page.evaluate(() => galleryExplicit && galleryActions.length === 6), true);
  report.widget_commands += 6;
  report.cases.push("selecting the automatic newest output makes it explicit for subsequent generations");
  const firstRemove = firstTile.getByRole("button", {name: "첫 번째 이미지 목록에서 삭제"});
  assert.ok((await firstSelect.boundingBox()).x < (await firstRemove.boundingBox()).x);
  assert.equal(await firstRemove.evaluate(button => getComputedStyle(button).backgroundColor), "rgb(74, 21, 35)");
  await firstPreview.click();
  assert.equal(await strip.getByRole("button", {name: /목록에서 삭제/}).count(), 3);
  const viewerHeader = viewer.locator(".hmb-image-generation-gallery__viewer-top");
  const viewerRemove = viewerHeader.getByRole("button", {name: "첫 번째 이미지 목록에서 삭제"});
  const viewerClose = viewerHeader.getByRole("button", {name: "닫기"});
  assert.equal(await viewerRemove.textContent(), "삭제");
  assert.equal(await viewerRemove.evaluate(button => getComputedStyle(button).backgroundColor), "rgb(74, 21, 35)");
  const deleteBox = await viewerRemove.boundingBox();
  const closeBox = await viewerClose.boundingBox();
  assert.ok(Math.abs(deleteBox.width - closeBox.width) < 1);
  assert.equal(deleteBox.height, closeBox.height);
  const secondThumb = strip.getByRole("button", {name: "두 번째 이미지", exact: true});
  const secondRemove = strip.getByRole("button", {name: "두 번째 이미지 목록에서 삭제"});
  const thumbBox = await secondThumb.boundingBox();
  const thumbDeleteBox = await secondRemove.boundingBox();
  assert.ok(thumbDeleteBox.y > thumbBox.y + thumbBox.height);
  assert.ok(Math.abs(thumbDeleteBox.x + thumbDeleteBox.width / 2 - thumbBox.x - thumbBox.width / 2) < 1);
  assert.equal(await secondRemove.evaluate(button => getComputedStyle(button).fontSize), "12px");
  await secondThumb.click();
  assert.equal(await viewer.locator("strong").textContent(), "두 번째 이미지");
  assert.equal(await page.evaluate(() => galleryActions.length), 6);
  await strip.getByRole("button", {name: "첫 번째 이미지", exact: true}).click();
  await page.evaluate(() => { window.rejectRemove = true; });
  await secondRemove.click();
  await viewer.getByRole("status").getByText("목록에서 이미지를 삭제하지 못했습니다.").waitFor();
  await page.evaluate(() => { window.rejectRemove = false; });
  await strip.getByRole("button", {name: "이동된 이미지 목록에서 삭제"}).click();
  assert.equal(await strip.getByRole("button", {name: /목록에서 삭제/}).count(), 2);
  assert.equal(await viewer.locator("strong").textContent(), "첫 번째 이미지");
  await viewerRemove.click();
  assert.equal(await viewer.locator("strong").textContent(), "두 번째 이미지");
  await page.keyboard.press("Escape");
  await gallery.getByRole("button", {name: "두 번째 이미지 목록에서 삭제"}).click();
  assert.equal(await gallery.locator(".hmb-image-generation-gallery__count").textContent(), "0장");
  assert.deepEqual(await page.evaluate(() => galleryActions.slice(6)), ["second", "missing", "first", "second"].map(image_id =>
    ({schema: "hmb-image-gallery-action-v1", action: "remove", image_id})));
  report.widget_commands += 4;
  report.cases.push("Preview delete matches Close and the smaller centered filmstrip X sits below the selection target; each action removes only its own card");
  // A refreshed signed URL can replace the current image without changing its ID.
  // The large preview, strip and delete target must agree before another click.
  const ownership = await page.evaluate(() => {
    const pane = document.querySelector(".react-flow__pane");
    const carrier = document.querySelector("#gallery-carrier");
    const media = () => carrier.querySelector(".hmb-image-generation-gallery__media");
    const dialog = carrier.querySelector("dialog");
    const one = {...first, id:"a".repeat(64)};
    const two = {...second, id:"b".repeat(64)};
    const changed = {...one, name:"교체된 이미지", url:first.url + "?updated"};
    const writes = [];
    let generation = 1, revision = 0;
    function push(images, flags = {}) {
      gallery.update({...flags, value:JSON.stringify({kind:"gallery", images, jobs:[],
        gallery_runtime_id:generation.toString(16).padStart(32, "0"), gallery_revision:++revision}),
        onChange:raw => { writes.push(JSON.parse(raw).action); }});
    }
    push([one,two]);
    media().click();
    const preview = () => {
      const image = dialog.querySelector(".hmb-image-generation-gallery__viewer-body img");
      const thumb = dialog.querySelector('[aria-current="true"]');
      return [dialog.open, dialog.querySelector("strong").textContent, image.getAttribute("src"), image.hidden,
        thumb?.title, thumb?.querySelector("img").getAttribute("src"),
        dialog.querySelector(".hmb-image-generation-gallery__viewer-remove").getAttribute("aria-label")];
    };
    push([changed,two]);
    const refreshed = preview();
    push([{...changed,url:""},two]);
    const lost = preview();
    dialog.close();
    const attempts = {};
    for (const kind of ["unchanged","cancel","deleted","rebound","same-id-rebound","replaced",
        "disabled-start","disabled-midway","locked-midway"]) {
      const before = dropBegins.length;
      push([one,two], {disabled:kind === "disabled-start"});
      const source = media(), dataTransfer = new DataTransfer();
      const fire = (target,type) => target.dispatchEvent(new DragEvent(type,
        {bubbles:true, cancelable:true, dataTransfer, clientX:300, clientY:240}));
      fire(source,"dragstart");
      if (kind === "unchanged") push([one,two]);
      if (kind === "cancel") fire(source,"dragend");
      if (kind === "deleted") push([two]);
      if (kind === "rebound" || kind === "same-id-rebound") {
        generation++;
        push(kind === "rebound" ? [two] : [one,two]);
      }
      if (kind === "replaced") push([changed,two]);
      if (kind === "disabled-midway") push([one,two], {disabled:true});
      if (kind === "locked-midway") push([one,two], {locked:true});
      fire(pane,"dragover");
      fire(pane,"drop");
      fire(pane,"drop");
      fire(source,"dragend");
      attempts[kind] = {commands:writes.splice(0), tickets:dropBegins.length - before};
    }
    for (const flag of ["disabled","locked"]) {
      push([one,two], {[flag]:true});
      const tile = carrier.querySelector(".hmb-image-generation-gallery__item");
      tile.querySelector(".hmb-image-generation-gallery__select").click();
      tile.querySelector(".hmb-image-generation-gallery__remove").click();
    }
    const blocked = writes.splice(0);
    push([one,two]);
    carrier.querySelector(".hmb-image-generation-gallery__select").click();
    carrier.querySelector(".hmb-image-generation-gallery__item .hmb-image-generation-gallery__remove").click();
    return {refreshed, lost, attempts, blocked, enabled:writes, changed, two};
  });
  for (const [kind, result] of Object.entries(ownership.attempts)) {
    assert.deepEqual(result, kind === "unchanged" ? {commands:["load"], tickets:1} : {commands:[], tickets:0}, kind);
  }
  for (const [actual, image] of [[ownership.refreshed, ownership.changed], [ownership.lost, ownership.two]]) {
    assert.deepEqual(actual,[true, image.name, image.url, false, image.name, image.url, image.name + " 목록에서 삭제"]);
  }
  assert.deepEqual(ownership.blocked, []);
  assert.deepEqual(ownership.enabled, ["select","remove"]);
  report.widget_commands += 3;
  report.cases.push("Preview follows replacement and unavailable images. Only a current editable drag can issue a loader ticket");
  await page.evaluate(() => { window.gallery.cleanup(); document.querySelector("#gallery-carrier").remove(); });
  assert.equal(await gallery.count(), 0);
  report.cases.push("earlier thumbnails and an open preview stay available over subsequent busy, failure and success updates; unavailable files are retained");

  await page.clock.install();
  await page.evaluate(() => {
    const host = document.querySelector("#host");
    const carrier = document.createElement("div");
    carrier.dataset.parameterName = "HMB_IMAGE_GENERATION_GALLERY";
    carrier.dataset.paramNode = host.dataset.id;
    carrier.style.width = "440px";
    host.append(carrier);
    const button = host.querySelector("[data-hmb-image-generate]");
    const requests = [], replies = new Map(), mountCards = new Map();
    const runtime = "a".repeat(32);
    const cards = () => [...carrier.querySelectorAll("[data-job-id]")];
    const card = id => cards().find(node => node.dataset.jobId === id);
    const snapshot = override => ({kind:"gallery", images:[first], jobs:[], generation_managed:true,
      active_job_count:0, gallery_revision:1, gallery_runtime_id:runtime, completed_job_ids:[], ...override});
    const wrap = value => ({value:JSON.stringify(value), onChange:raw => {
      const command = JSON.parse(raw);
      const id = command.job_id;
      requests.push({command,atDispatch:card(id)?.dataset.state,painted:cards().length});
      mountCards.set(id,card(id));
      return new Promise((resolve,reject) => replies.set(id,{resolve,reject}));
    }});
    window.managedGeneration = {carrier,button,requests,replies,mountCards,runtime,cards,card,snapshot,wrap,
      push(data) { this.gallery.update(wrap(snapshot(data))); }};
  });
  await page.waitForFunction(() => managedGeneration.button.disabled);
  assert.equal(await page.evaluate(() => { managedGeneration.button.click(); return nativeGenerationClicks; }),4,
    "The known gallery parameter cannot dispatch a native click while its widget is mounting");
  assert.deepEqual(await page.evaluate(() => {
    const fixture = managedGeneration;
    const props = value => ({...fixture.wrap(value), parameterName:"HMB_IMAGE_GENERATION_GALLERY"});
    const id = "b".repeat(32);
    const echo = {schema:"hmb-image-gallery-action-v1", action:"generate", job_id:id};
    const gallery = headerModule.default(fixture.carrier, props(echo));
    const row = () => [fixture.carrier.querySelectorAll(".hmb-image-generation-gallery").length,
      fixture.carrier.querySelectorAll(".hmb-image-generation-header").length, fixture.button.disabled];
    const waiting = row();
    fixture.button.click();
    gallery.update(props(fixture.snapshot({jobs:[{id,state:"generating"}], active_job_count:1})));
    const acknowledged = fixture.card(id)?.dataset.state;
    gallery.update(props(fixture.snapshot({gallery_revision:2, completed_job_ids:[id]})));
    const result = {waiting, acknowledged, completed:row(), jobs:fixture.cards().length,
      images:fixture.carrier.querySelectorAll(".hmb-image-generation-gallery__item").length,
      writes:fixture.requests.length, native:nativeGenerationClicks};
    gallery.cleanup();
    return result;
  }), {waiting:[1,0,true], acknowledged:"generating", completed:[1,0,false], jobs:0, images:1, writes:0, native:4},
  "Remounting an optimistic gallery command must not duplicate the header, replay a request, or lose its result");
  const initialRequests = await page.evaluate(() => {
    const fixture = managedGeneration;
    // A stock editor may virtualize the separate native button or change its
    // row markup. The registered gallery still owns its SDK command.
    nativeGenerate.parentElement.remove();
    fixture.gallery = headerModule.default(fixture.carrier,fixture.wrap(fixture.snapshot()));
    if (fixture.button.hidden || fixture.button.disabled) throw Error("Gallery command is missing without a native row");
    for (let i = 0; i < 6; ++i) fixture.button.click();
    return {requests:fixture.requests,disabled:fixture.button.disabled,nativeClicks:nativeGenerationClicks};
  });
  const ids = initialRequests.requests.map(entry => entry.command.job_id);
  assert.equal(new Set(ids).size,6);
  ids.forEach(id => assert.match(id,/^[0-9a-f]{32}$/));
  assert.deepEqual(initialRequests,{requests:ids.map((id,index) => ({command:{schema:"hmb-image-gallery-action-v1",
    action:"generate",job_id:id},atDispatch:"generating",painted:index+1})),disabled:false,nativeClicks:4});
  await page.clock.runFor(50);
  assert.deepEqual(await page.evaluate(() => managedGeneration.cards().map(node => node.dataset.state)),Array(6).fill("generating"),
    "Optimistic cards survive a painted frame before any server reply");
  await page.evaluate(ids => {
    const fixture = managedGeneration;
    fixture.push({gallery_revision:2,active_job_count:1,jobs:[{id:ids[1],state:"generating"}]});
  },ids);
  assert.deepEqual(await page.evaluate(() => {
    const fixture = managedGeneration;
    return {order:fixture.cards().map(node => node.dataset.jobId),same:fixture.cards().every(node => node === fixture.mountCards.get(node.dataset.jobId)),
      disabled:fixture.button.disabled};
  }),{order:ids,same:true,disabled:false});
  await page.evaluate(ids => {
    const fixture = managedGeneration;
    fixture.push({gallery_revision:3,active_job_count:1,images:[second,first],completed_job_ids:[ids[0]],jobs:[{id:ids[1],state:"generating"}]});
    // An older engine echo may arrive after the completion frame.
    fixture.push({gallery_revision:2,active_job_count:2,jobs:[{id:ids[0],state:"generating"},{id:ids[1],state:"generating"}]});
    fixture.replies.get(ids[1]).resolve({success:false});
    fixture.replies.get(ids[2]).reject(new Error("transport failure"));
  },ids);
  assert.deepEqual(await page.evaluate(ids => {
    const fixture = managedGeneration;
    return {order:fixture.cards().map(node => node.dataset.jobId),accepted:fixture.card(ids[1])?.dataset.state,
      failed:fixture.card(ids[2])?.dataset.state,sameFailure:fixture.card(ids[2])===fixture.mountCards.get(ids[2]),
      images:fixture.carrier.querySelectorAll(".hmb-image-generation-gallery__item").length,disabled:fixture.button.disabled};
  },ids),{order:ids.slice(1),accepted:"generating",failed:"failed",sameFailure:true,images:2,disabled:false});
  await page.clock.fastForward(30_000);
  assert.deepEqual(await page.evaluate(ids => ids.slice(3).map(id => managedGeneration.card(id)?.dataset.state),ids),["interrupted","interrupted","interrupted"]);
  await page.evaluate(ids => {
    const fixture = managedGeneration;
    fixture.push({gallery_revision:4,active_job_count:1,completed_job_ids:[ids[0]],jobs:[{id:ids[3],state:"generating"}]});
  },ids);
  assert.equal(await page.evaluate(id => managedGeneration.card(id) === managedGeneration.mountCards.get(id)
    && managedGeneration.card(id)?.dataset.state === "generating",ids[3]),true,"Late authority can recover a timed-out card in place");
  assert.deepEqual(await page.evaluate(ids => {
    const fixture = managedGeneration;
    fixture.push({gallery_revision:5,completed_job_ids:[ids[0],ids[3],ids[4],ids[5]],jobs:[{id:"retained-task",state:"interrupted"}]});
    fixture.button.click();
    const request = fixture.requests.at(-1).command.job_id;
    const optimistic = fixture.card(request);
    fixture.push({gallery_revision:6,active_job_count:1,completed_job_ids:[ids[0],ids[3],ids[4],ids[5]],jobs:[{id:request,state:"generating"}]});
    const recovery = Boolean(optimistic && fixture.card(request) === optimistic && !fixture.card("retained-task"));
    fixture.push({gallery_runtime_id:"b".repeat(32),gallery_revision:0});
    fixture.push({gallery_revision:7,active_job_count:5,jobs:[{id:request,state:"generating"}]});
    return {recovery,onlyCurrentRuntime:fixture.cards().length===0 && !fixture.button.disabled,nativeClicks:nativeGenerationClicks};
  },ids),{recovery:true,onlyCurrentRuntime:true,nativeClicks:4});
  const burst = await page.evaluate(() => {
    const f = managedGeneration;
    const gallery_runtime_id = "c".repeat(32);
    const billing = {mode:"auto", ready:true, project_id:"sw", episode:"e206", revision:1};
    f.updateBurst = data => f.push({gallery_runtime_id, billing, ...data});
    f.updateBurst({gallery_revision:1});
    const offset = f.requests.length;
    for (let i = 0; i < 101; i++) f.button.click();
    const ids = f.requests.slice(offset).map(entry => entry.command.job_id);
    const prefix = ids[0].slice(0,24);
    const painted = f.cards().length;
    // No intermediate frames. The compatibility tail alone omits 37 completions.
    f.updateBurst({gallery_revision:3, completed_job_ids:ids.slice(-64), settled_job_ranges:{[prefix]:[[1,101]]}});
    f.updateBurst({gallery_revision:2, jobs:[{id:ids[0],state:"generating"}]});
    f.replies.get(ids[0]).reject(new Error("lost response after completion"));
    return {ids, painted, remaining:f.cards().length};
  });
  await page.clock.fastForward(30_000);
  assert.deepEqual({painted:burst.painted, remaining:burst.remaining,
    afterTimeout:await page.evaluate(() => managedGeneration.cards().length)}, {painted:101, remaining:0, afterTimeout:0});
  const stream = burst.ids[0].slice(0,24);
  assert.deepEqual(burst.ids, Array.from({length:101}, (_,i) => stream + (i+1).toString(16).padStart(8,"0")));
  const gap = await page.evaluate(prefix => {
    const f = managedGeneration;
    for (let i = 0; i < 4; i++) f.button.click();
    const [done, missing, failed, active] = f.requests.slice(-4).map(entry => entry.command.job_id);
    const jobs = [{id:failed,state:"failed"}, {id:active,state:"generating"}];
    f.updateBurst({gallery_revision:4, jobs, settled_job_ranges:{[prefix]:[[1,102],[104,104]], ["d".repeat(24)]:[[1,200]]}});
    f.updateBurst({gallery_revision:2, settled_job_ranges:{[prefix]:[[1,105]]}});
    f.push({gallery_revision:99, settled_job_ranges:{[prefix]:[[1,105]]}}); // retired runtime
    return [done, missing, failed, active].map(id => f.card(id)?.dataset.state ?? null);
  }, stream);
  assert.deepEqual(gap, [null, "generating", "failed", "generating"]);
  await page.clock.fastForward(30_000);
  assert.deepEqual(await page.evaluate(() => managedGeneration.cards().map(card => card.dataset.state)),
    ["interrupted","failed","generating"]);
  assert.equal(await page.evaluate(prefix => {
    const f = managedGeneration;
    f.updateBurst({gallery_revision:5, settled_job_ranges:{[prefix]:[[1,105]]}});
    return f.cards().length;
  },stream),0);
  report.widget_commands += 105;
  report.cases.push("101 merged completions clear all timers; late, missing, failed and active requests remain distinct");
  const rowQueries = await page.evaluate(async () => {
    const host = document.querySelector("#host"), original = host.querySelector;
    let scans = 0;
    host.querySelector = function(selector) {
      if (selector.includes('data-parameter-name')) scans++;
      return original.call(this,selector);
    };
    try {
      for(let i=0;i<50;i++) {
        const tile=document.createElement("button");
        managedGeneration.carrier.append(tile);
        tile.disabled=true;
        tile.remove();
        await Promise.resolve();
      }
      return scans;
    } finally { delete host.querySelector; }
  });
  assert.equal(rowQueries,0,"Gallery-only repaints must not rescan the node for native parameter rows");
  await page.evaluate(() => { window.nativeGenerate=attachNativeGenerate(); });
  await page.evaluate(() => {
    const f = managedGeneration;
    f.gallery.cleanup();
    window.billingCommands = [];
    const projects = [{project_id:"sw",name:"superwings12",episodes:["e201","e206"]},
                      {project_id:"ka",name:"Katuri8",episodes:["e301"]}];
    let version = 0;
    const props = (billing, extra={}) => ({
      value:JSON.stringify(f.snapshot({gallery_revision:++version,billing:{mode:"manual",project_id:"",
        episode:"",projects,ready:false,revision:0,...billing},...extra})),
      onChange:raw=>{billingCommands.push(JSON.parse(raw));}
    });
    window.pushBilling = (billing,extra) => f.gallery.update(props(billing,extra));
    f.gallery=headerModule.default(f.carrier,props({projects:[]},{gallery_runtime_id:""}));
    // Match the nested native title flex containers, including the nonshrinking
    // icon and the outer overflow clip that can hide the rename button.
    const identity=document.querySelector("[data-hmb-native-identity]");
    identity.innerHTML='<div style="display:flex;align-items:center">'+
      '<div style="display:flex;align-items:center;min-width:0;gap:12px">'+
      '<span style="flex:none;width:32px"></span><span style="flex:none;width:16px"></span>'+
      '<span style="display:flex;overflow:hidden;gap:8px;margin-right:16px">'+
      '<span style="display:flex;align-items:center;gap:2px">'+
      '<span data-test-title style="min-width:0;max-width:320px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis"></span>'+
      '<button type="button" aria-label="Rename node" style="width:16px;height:16px;margin-left:4px;padding:0">✎</button>'+
      '</span></span></div></div>';
    window.renameClicks=0;
    identity.querySelector('button').onclick=()=>renameClicks++;
    if(!document.querySelector("[data-hmb-native-actions]").childElementCount)throw Error("Native controls missing");
  });
  const billingProject = page.locator("[data-image-billing-project]");
  const billingEpisode = page.locator("[data-image-billing-episode]");
  const billingRefresh = page.locator("[data-image-billing-refresh]");
  const billingRequests = () => page.evaluate(()=>billingCommands);
  const schema = "hmb-image-gallery-action-v1", gallery_runtime_id = "a".repeat(32);
  assert.deepEqual(await billingRequests(), [{schema,action:"billing_refresh",gallery_runtime_id:"",billing_revision:0}]);
  assert.equal(await headerGenerate.isDisabled(),true);
  // ElementHandle.click() can scroll a hidden ancestor and mask this defect.
  // Use the screen coordinates before any automation has revealed the button.
  let expectedClicks=0;
  for (const width of [600,620,650,680,700,750,800]) {
    for (const label of ["HMB Image Generation","프로젝트 이름이 아주 긴 이미지 생성 노드 ".repeat(5)]) {
      const center=await page.evaluate(({width,label})=>{
        document.querySelector("#host").style.width=width+"px";
        const identity=document.querySelector("[data-hmb-native-identity]");
        identity.querySelector("[data-test-title]").textContent=label;
        const pencil=identity.querySelector('[aria-label="Rename node"]');
        const rect=pencil.getBoundingClientRect();
        const clip=pencil.parentElement.parentElement;
        const bounds=clip.getBoundingClientRect();
        const x=rect.left+rect.width/2,y=rect.top+rect.height/2;
        return {x,y,hit:document.elementFromPoint(x,y)===pencil,
          fits:rect.width===16 && rect.left>=bounds.left && rect.right<=bounds.right && clip.scrollLeft===0};
      },{width,label});
      assert.ok(center.fits && center.hit,"Rename target clipped by billing at "+width);
      await page.mouse.click(center.x,center.y);
      assert.equal(await page.evaluate(()=>renameClicks),++expectedClicks);
    }
  }
  report.cases.push("Pending billing and short/long titles preserve direct rename clicks at seven widths");
  await page.evaluate(()=>pushBilling({projects:[],revision:1,message:"정산 목록을 확인하세요."}));
  assert.equal((await billingRequests()).length,1);
  await billingRefresh.click();
  assert.deepEqual((await billingRequests()).at(-1),{schema,action:"billing_refresh",gallery_runtime_id,billing_revision:1});
  await page.evaluate(()=>pushBilling({revision:2}));
  assert.equal(await billingEpisode.isDisabled(),true);
  for (const width of [440,600,800]) {
    const fits = await page.evaluate(width=>{
      document.querySelector("#host").style.width=width+"px";
      const header=document.querySelector(".hmb-image-generation-header");
      const rect=header.getBoundingClientRect();
      return header.clientWidth>=header.scrollWidth && [...header.querySelectorAll("select,button")].every(el=>{
        const r=el.getBoundingClientRect();
        return r.width>0 && r.left>=rect.left && r.right<=rect.right && r.top>=rect.top && r.bottom<=rect.bottom;
      });
    },width);
    assert.equal(fits,true,"Inputs clipped at "+width);
  }
  await billingProject.selectOption("sw");
  assert.deepEqual((await billingRequests()).at(-1),
    {schema,action:"billing",gallery_runtime_id,billing_revision:2,project_id:"sw",episode:""});
  await page.evaluate(()=>pushBilling({project_id:"sw",revision:3}));
  assert.equal(await headerGenerate.isDisabled(),true);
  assert.deepEqual(await billingEpisode.locator("option").allTextContents(),["에피소드 선택","e201","e206"]);
  await billingEpisode.selectOption("e206");
  assert.deepEqual((await billingRequests()).at(-1),
    {schema,action:"billing",gallery_runtime_id,billing_revision:3,project_id:"sw",episode:"e206"});
  assert.equal(await headerGenerate.isDisabled(),true);
  await page.evaluate(()=>pushBilling({project_id:"sw",episode:"e206",revision:4,ready:true}));
  assert.equal(await headerGenerate.isDisabled(),false);
  await headerGenerate.click();
  const generated=(await billingRequests()).at(-1);
  assert.match(generated.job_id,/^[0-9a-f]{32}$/);
  assert.deepEqual(generated,{schema,action:"generate",gallery_runtime_id,billing_revision:4,job_id:generated.job_id});
  await billingProject.selectOption("ka");
  await page.evaluate(id=>pushBilling({project_id:"sw",episode:"e206",revision:4,ready:true},
    {completed_job_ids:[id]}),generated.job_id);
  assert.equal(await headerGenerate.isDisabled(),true,"Another image finishing cannot confirm a project change");
  await page.evaluate(()=>pushBilling({project_id:"ka",project_locked:true,revision:5}));
  assert.deepEqual(await billingEpisode.locator("option").allTextContents(),["에피소드 선택","e301"]);
  assert.equal(await billingProject.isDisabled(),true);
  assert.equal(await billingEpisode.isDisabled(),false);
  assert.equal(await headerGenerate.isDisabled(),true);
  await page.evaluate(()=>pushBilling({mode:"auto",project_id:"katuri8",project_name:"Katuri8",projects:[],
    episode:"e301",revision:6,ready:true}));
  assert.equal(await billingProject.isVisible(),false);
  assert.equal(await billingEpisode.isVisible(),false);
  assert.equal(await page.locator("[data-image-billing-linked]").textContent(),"Katuri8 · e301");
  assert.equal(await headerGenerate.isDisabled(),false);
  await page.evaluate(()=>pushBilling({mode:"auto",revision:7,message:"에피소드를 확인하세요."}));
  assert.equal(await headerGenerate.isDisabled(),true);
  assert.equal(await page.locator("[data-image-billing] [role=status]").textContent(),"에피소드를 확인하세요.");
  assert.equal(await page.locator("[data-image-billing] select").count(),2);
  assert.equal(await page.locator(".hmb-image-generation-gallery__item").count(),1);
  assert.deepEqual((await billingRequests()).map(item=>item.action),
    ["billing_refresh","billing_refresh","billing","billing","generate","billing"]);
  report.cases.push("Rodong-linked and manual billing; single bootstrap, retry, native enablement, scoped revisions and no shot selector");
  report.widget_commands+=6;
  await page.evaluate(()=>pushBilling({project_id:"sw",project_locked:true,projects:[],revision:8}));
  assert.deepEqual((await billingRequests()).at(-1),{schema,action:"billing_refresh",gallery_runtime_id,billing_revision:8});
  await page.evaluate(()=>pushBilling({project_id:"sw",project_locked:true,projects:[],revision:8,loading:true}));
  assert.equal(await billingRefresh.isDisabled(),true);
  await page.evaluate(()=>pushBilling({project_id:"sw",project_locked:true,revision:8}));
  assert.equal(await billingProject.inputValue(),"sw");
  assert.equal(await billingProject.isDisabled(),true);
  assert.equal(await billingEpisode.isDisabled(),false);
  await page.evaluate(()=>pushBilling({project_id:"ka",project_locked:true,projects:[],revision:9}));
  assert.deepEqual((await billingRequests()).at(-1),{schema,action:"billing_refresh",gallery_runtime_id,billing_revision:9});
  await page.evaluate(()=>pushBilling({project_id:"ka",project_locked:true,revision:9}));
  assert.deepEqual(await billingEpisode.locator("option").allTextContents(),["에피소드 선택","e301"]);
  await billingEpisode.selectOption("e301");
  await page.clock.fastForward(31_000);
  assert.equal(await billingRefresh.isDisabled(),false);
  assert.equal(await headerGenerate.isDisabled(),true);
  await billingRefresh.click();
  await page.evaluate(()=>pushBilling({project_id:"ka",project_locked:true,episode:"e301",ready:true,revision:10}));
  assert.equal(await headerGenerate.isDisabled(),false);
  assert.deepEqual((await billingRequests()).slice(6).map(item=>item.action),
    ["billing_refresh","billing_refresh","billing","billing_refresh"]);
  await page.evaluate(()=>pushBilling({project_id:"ka",project_locked:true,revision:11,loading:true}));
  assert.equal(await billingRefresh.isDisabled(),true);
  await page.clock.fastForward(31_000);
  assert.equal(await billingRefresh.isDisabled(),false,"Even an acknowledged but stalled billing read can be refreshed");
  assert.equal(await billingEpisode.isDisabled(),true);
  assert.equal(await headerGenerate.isDisabled(),true);
  await billingRefresh.click();
  assert.deepEqual((await billingRequests()).at(-1),{schema,action:"billing_refresh",gallery_runtime_id,billing_revision:11});
  await page.evaluate(()=>pushBilling({project_id:"ka",project_locked:true,episode:"e301",ready:true,revision:12},
      {active_job_count:101,generation_limit:5}));
  assert.equal(await headerGenerate.isDisabled(),false,"Legacy capacity fields must not disable the current gallery");
  await billingRefresh.click();
  await page.evaluate(()=>pushBilling({project_id:"ka",project_locked:true,episode:"e301",ready:true,revision:12},
      {completed_job_ids:["earlier-image"]}));
  assert.equal(await headerGenerate.isDisabled(),true,"An unrelated completion cannot confirm a pending billing read");
  await page.evaluate(()=>pushBilling({project_id:"ka",project_locked:true,episode:"e301",ready:true,revision:13},
      {recovery_invalid:true}));
  assert.equal(await headerGenerate.isDisabled(),true);
  assert.match(await headerGenerate.getAttribute("title"),/복구/);
  await page.evaluate(()=>pushBilling({project_id:"ka",project_locked:true,episode:"e301",ready:true,revision:13}));
  assert.equal(await headerGenerate.isDisabled(),false);
  report.widget_commands+=6;
  report.cases.push("Rebinding a mounted ImageAsset requests the changed catalog once and an unacknowledged edit cannot submit");
  await page.evaluate(() => { managedGeneration.gallery.cleanup(); managedGeneration.carrier.remove(); });
  report.widget_commands += 7;
  report.cases.push("six immediate and ordered cards before acknowledgment, sixth click submitted, exact reconciliation over delayed responses, failure, timeout, recovery and runtime restart");

  assert.equal(await page.evaluate(() => {
    const carrier = document.querySelector("#carrier");
    const unrelated = document.createElement("span");
    unrelated.textContent = "Unrelated carrier child";
    carrier.appendChild(unrelated);
    handle.cleanup(); handle.cleanup();
    if (carrier.querySelector(".hmb-image-generation-header") || unrelated.parentNode !== carrier) return false;
    const fresh = mount();
    handle.cleanup();
    if (!carrier.querySelector(".hmb-image-generation-header") || fresh === handle) return false;
    fresh.cleanup();
    const absent = headerModule.default(null, forbiddenContext);
    absent.update(); absent.cleanup();
    return unrelated.parentNode === carrier && document.querySelector("#native") === originalNative;
  }), true);
  report.cases.push("Idempotent own-node cleanup, safe remount/stale cleanup, null carrier and untouched neighboring/native DOM");

  const restoration = await page.evaluate(() => {
    const results = [];
    for (const original of [
      "height:40px;min-height:0;max-height:720px;flex:1 1 40px;box-sizing:content-box",
      "height:40px!important;min-height:2px;flex-grow:0;flex-shrink:1;flex-basis:300px!important;box-sizing:content-box",
    ]) {
      const carrier = document.createElement("div"); carrier.style.cssText = original; document.body.append(carrier);
      const keys = ["height", "min-height", "max-height", "flex-grow", "flex-shrink", "flex-basis", "box-sizing"];
      const snapshot = () => Object.fromEntries(keys.map(key => [key, [carrier.style.getPropertyValue(key), carrier.style.getPropertyPriority(key)]]));
      const before = snapshot(); const h = headerModule.default(carrier, forbiddenContext); h.cleanup(); h.cleanup();
      results.push({ before, after: snapshot() }); carrier.remove();
    }
    const carrier = document.createElement("div"); carrier.style.cssText = "height:40px;flex:1 1 40px"; document.body.append(carrier);
    const h = headerModule.default(carrier, forbiddenContext);
    carrier.style.setProperty("height", "87px", "important"); carrier.style.setProperty("flex-basis", "91px", "important");
    h.cleanup(); const external = { height: carrier.style.getPropertyValue("height"), basis: carrier.style.getPropertyValue("flex-basis") };
    const fresh = headerModule.default(carrier, forbiddenContext); carrier.querySelector(".hmb-image-generation-header").remove();
    const remount = headerModule.default(carrier, forbiddenContext); fresh.cleanup();
    const remounted = carrier.querySelectorAll(".hmb-image-generation-header").length; remount.cleanup(); carrier.remove();
    return { results, external, remounted };
  });
  for (const item of restoration.results) assert.deepEqual(item.after, item.before);
  assert.deepEqual(restoration.external, { height: "87px", basis: "91px" }); assert.equal(restoration.remounted, 1);
  report.carrier_cleanup = restoration;
  report.cases.push("Carrier cleanup restores original inline values and priorities, preserves external-owner edits, and supports deleted-header remount");

  const fixture = `<!doctype html><html lang="ko"><meta charset="utf-8"><title>HMB Image Generation header fixture</title>
    <style>body{margin:24px;background:#080b13;color:#b6c3d8;font:14px system-ui}
    main{display:grid;gap:20px}section{max-width:100%;box-sizing:border-box}small{display:block;margin:0 0 7px}
    h1{font-size:17px;color:#e6edf7;margin:0 0 20px}</style>
    <h1>HMB Image Generation · isolated header fixture</h1><main>
    ${[440, 600, 800, 1200].map(width => `<section style="width:${width}px"><small>${width}px</small><div class="fixture-header"></div></section>`).join("")}
    </main><script type="module">import mount from "${moduleUrl}";for(const element of document.querySelectorAll('.fixture-header'))mount(element,{});</script></html>`;
  fs.writeFileSync(path.join(out, "header-fixture.html"), fixture);
  await page.setContent(fixture);
  await page.waitForFunction(() => document.querySelectorAll(".hmb-image-generation-header").length === 4);
  await page.screenshot({ path: path.join(out, "header-440-1200.png"), fullPage: true });
  assert.deepEqual(errors, []);
  assert.equal(report.external_page_requests, 0);
  report.passed = true;
} finally {
  await browser.close();
  fs.writeFileSync(path.join(out, "header-regression.json"), JSON.stringify(report, null, 2) + "\n");
}
console.log(JSON.stringify({ passed: report.passed, cases: report.cases.length,
  external_page_requests: report.external_page_requests, widget_commands: report.widget_commands, paid_calls: 0 }));
