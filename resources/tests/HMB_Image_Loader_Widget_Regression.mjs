import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const libraryArg = process.argv.indexOf("--library-root");
const library = libraryArg < 0 ? path.resolve(here, "../..") : path.resolve(process.argv[libraryArg + 1]);
const product = fs.readFileSync(path.join(library, "widgets/HMBImageLoaderWidget.js"));
const widgetModule = (name) => `data:text/javascript;base64,${fs.readFileSync(path.join(library, "widgets", name)).toString("base64")}`;
const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); }
const browser = await playwright.chromium.launch({
  headless: true,
  executablePath: process.env.HMB_WIDGET_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  args: ["--disable-background-networking", "--no-first-run", "--disable-extensions"],
});

try {
  const page = await browser.newPage({viewport: {width: 1000, height: 1050}});
  const errors = [], denied = [], previews = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    const url = route.request().url();
    if (!url.startsWith("http://127.0.0.1:8912/images/")) {
      denied.push(url);
      return route.abort();
    }
    previews.push(url);
    if (url.endsWith("/missing")) return route.fulfill({status: 404});
    const [width, height] = url.endsWith("/portrait") ? [360, 640] : url.endsWith("/square") ? [480, 480] : [640, 360];
    return route.fulfill({contentType: "image/svg+xml", body: `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}"><rect width="100%" height="100%" fill="#7a9eb7"/></svg>`});
  });
  const nativeNode = (id, name, position) => `
    <section class="react-flow__node" id="${id}" data-id="${name}" style="position:absolute;left:0;top:0;transform:translate(${position});width:350px;height:240px;min-height:240px">
     <div class="flex flex-col h-full" style="display:flex;flex-direction:column;height:100%;min-height:240px;overflow:hidden">
      <header class="group h-[48px]" style="height:48px;display:flex;box-sizing:border-box;align-items:center;
        justify-content:space-between;padding-right:16px;background:#242139">
        <div><span class="node-name">${name}</span><button aria-label="Rename node">Rename</button></div>
        <div class="native-actions">
          <button aria-label="Connections">↗</button><button aria-label="Lock">□</button><button aria-label="Reset">↺</button>
        </div>
      </header>
      <div class="flex-1 min-h-0" style="min-height:0;flex:1 1 0%">
       <div class="bg-card h-full" style="position:relative;overflow:hidden;display:flex;flex-direction:column;height:100%;padding:8px 12px 0">
        <div class="flex-shrink-0 overflow-hidden" style="height:31px;overflow:hidden">
          <div data-param-node="${name}" data-parameter-name="IMAGE_OUT" style="position:relative">
            <div class="handle-container"></div><span class="output-label">Image Out</span>
            <div class="handle-container"><div class="react-flow__handle source native-image-out" data-handleid="IMAGE_OUT" data-nodeid="${name}"
              data-handlepos="right" style="position:absolute;top:14px;right:0;width:16px;height:16px;cursor:crosshair">
              <svg width="100%" height="100%" viewBox="0 0 16 16" style="pointer-events:none"><circle cx="8" cy="8" r="6" stroke="#ff3584" fill="transparent"/></svg>
            </div></div>
          </div>
        </div>
        <div class="flex-shrink-0 overflow-hidden" style="flex-shrink:0;height:40px;overflow:hidden">
          <div data-param-node="${name}" data-parameter-name="HMB_IMAGE_LOADER_UI" style="height:40px">
            <div class="h-full"><div class="widget-container nowheel" id="${id}-carrier" style="height:40px"></div></div>
          </div>
        </div>
        <div class="flex-shrink-0 overflow-hidden" style="flex-shrink:0;height:28px;overflow:hidden">
          <div data-param-node="${name}" data-parameter-name="path" style="display:flex;justify-content:space-between;height:24px">
            Path <button class="react-flow__handle source" data-handleid="path" aria-label="Path output">●</button>
          </div>
        </div>
       </div>
      </div>
      <div class="border-t flex-shrink-0" data-footer="${id}">
        <div class="react-flow__handle" data-handleid="ghost-item-${name}-hidden-param"></div>
        Collapsed (1) | Hidden &amp; Connected (${id === "loader" ? 0 : 1})
      </div>
     </div>
     <button class="react-flow__resize-control top" aria-label="Top size">Top</button>
     <button class="react-flow__resize-control bottom" aria-label="Bottom size">Bottom</button>
     <button class="react-flow__resize-control right" aria-label="Side size">Side</button>
     <button class="react-flow__resize-control bottom right" aria-label="Corner size">Corner</button>
    </section>`;
  await page.setContent(`<!doctype html><style>
    @layer utilities { .native-image-out { top:18px!important } }
    .native-actions {display:flex;align-items:center;gap:4px}
    .native-actions button {width:32px;height:32px;padding:0}
    .native-image-out:hover { width:20px!important;height:20px!important }
  </style><div id="canvas" style="transform:translate(5px,8px);transform-origin:top left">
    ${nativeNode("loader", "HMB Image Loader", "20px,32px")}
    ${nativeNode("second", "Renamed Loader", "540px,12px")}
    <section class="react-flow__node" id="stock" style="position:absolute;left:650px;top:95px">
      <div class="react-flow__handle source" data-handleid="IMAGE_OUT"><svg width="12" height="12"><circle r="5" stroke="#ff3584" fill="transparent"/></svg></div>
      <button class="react-flow__handle target" data-handleid="image">Input</button>
      <div id="stock-controls">Copy to Project</div>
    </section></div>`);
  const module = `data:text/javascript;base64,${product.toString("base64")}`;
  const original = "http://127.0.0.1:8912/images/%ED%95%B4%EC%95%88%20%231.png";
  const name = "해안 #1.png";
  await page.evaluate(async ([module, name, url]) => {
    window.loaderMount = (await import(module)).default;
    window.carrier = document.querySelector("#loader-carrier");
    window.payload = {value: JSON.stringify({kind: "image-loader", state: "ready", name, url})};
    window.handle = loaderMount(carrier, payload);
    window.second = loaderMount(document.querySelector("#second-carrier"), {value: {state: "empty"}});
    window.nativeConnections = [];
    for (const node of document.querySelectorAll("#loader,#second")) {
      const title = node.querySelector(".node-name");
      const rename = node.querySelector("[aria-label='Rename node']");
      rename.addEventListener("click", () => { title.textContent += " edited"; });
      node.querySelector(".source").addEventListener("mousedown", event => {
        const source = event.currentTarget;
        document.addEventListener("mouseup", end => {
          if (end.target.closest(".react-flow__handle.target")) {
            nativeConnections.push([source.dataset.nodeid, source.dataset.handleid, end.target.dataset.handleid]);
          }
        }, {once: true});
      });
    }
  }, [module, name, original]);
  const card = page.locator("#loader .hmb-image-loader");
  const photo = card.locator("button img");
  await page.evaluate((name) => handle.update({value:{state:"loading", name, url:""}}), name);
  assert.equal(await card.getByRole("status").textContent(), "원본 이미지를 확인 중입니다.");
  assert.equal(await card.locator("button.hmb-image-loader__preview").isVisible(), false);
  await page.evaluate(([name, url]) => handle.update({value:{state:"loading", name, url}}), [name, original]);
  await photo.evaluate(img => img.decode());
  assert.equal(await card.locator("button.hmb-image-loader__preview").isVisible(), true);
  const readyChanges = await page.evaluate(() => {
    const observer = new MutationObserver(() => {});
    observer.observe(carrier, {childList:true, attributes:true, subtree:true, characterData:true});
    handle.update(payload);
    const count = observer.takeRecords().length;
    observer.disconnect();
    return count;
  });
  assert.equal(readyChanges, 0, "Resolving the same catalog preview must leave the painted loader intact");
  await photo.evaluate(img => img.decode());
  assert.equal(await card.locator(".hmb-image-loader__name").textContent(), name);
  assert.equal(await photo.evaluate(img => img.naturalWidth), 640);
  const fit = () => photo.evaluate(img => {
    const node = img.closest(".react-flow__node");
    const frame = img.closest(".hmb-image-loader__media").getBoundingClientRect();
    const path = node.querySelector("[aria-label='Path output']").getBoundingClientRect();
    const bounds = node.getBoundingClientRect();
    const image = img.getBoundingClientRect();
    return {width: image.width, height: image.height, shellWidth: bounds.width, shellHeight: bounds.height,
      fullyInside: image.bottom <= frame.bottom && image.top >= frame.top && Math.abs(frame.width - image.width) < 3,
      pathInside: path.height > 0 && path.bottom <= bounds.bottom && path.top >= image.bottom,
      pathClickable: document.elementFromPoint(path.x + path.width / 2, path.y + path.height / 2)?.getAttribute("data-handleid") === "path"};
  });
  const expectFit = (geometry, width, height) => {
    assert.ok(Math.abs(geometry.width / geometry.height - width / height) < 0.012, JSON.stringify(geometry));
    assert.ok(geometry.fullyInside && geometry.pathInside && geometry.pathClickable, JSON.stringify(geometry));
  };
  const landscape = await fit();
  expectFit(landscape, 640, 360);
  // A delayed image must not make the host count an extra, full-size
  // offscreen row or collapse the already visible Path port.
  const measured = await page.evaluate(() => {
    const layer = document.querySelector("#loader .bg-card").appendChild(document.createElement("div"));
    layer.className = "absolute left-0 right-0 pointer-events-none";
    const mirror = layer.appendChild(document.createElement("div"));
    mirror.className = "widget-container";
    const copy = loaderMount(mirror, payload);
    copy.update(payload);
    const count = mirror.querySelectorAll("img").length;
    copy.cleanup();
    layer.remove();
    return count;
  });
  assert.equal(measured, 0);
  for (const nativeHeight of [310, 266, 222, 178, 40]) {
    await page.evaluate(height => { carrier.style.height = height + "px"; }, nativeHeight);
    assert.deepEqual(await fit(), landscape);
  }
  assert.equal(landscape.shellWidth, 350);
  assert.equal(await page.locator('[data-footer="loader"]').isVisible(), false);
  assert.equal(await page.locator('[data-footer="second"]').isVisible(), true);
  assert.equal(await page.locator('#loader [aria-label="Top size"]').isVisible(), false);
  assert.equal(await page.locator('#loader [aria-label="Bottom size"]').isVisible(), false);
  assert.equal(await page.locator('#loader [aria-label="Side size"]').isVisible(), true);
  assert.equal(await page.locator('#loader [aria-label="Corner size"]').isVisible(), true);
  await page.locator("#loader").evaluate(node => node.classList.add("selected"));
  assert.equal(await card.evaluate(node => getComputedStyle(node).borderTopColor), "rgb(88, 170, 255)");
  await page.locator("#loader").evaluate(node => node.classList.remove("selected"));
  for (const [shape, width, height] of [["square",480,480],["portrait",360,640]]) {
    await page.evaluate(shape => handle.update({value:{state:"ready",name:`${shape}.png`,url:`http://127.0.0.1:8912/images/${shape}`}}),shape);
    await photo.evaluate(img => img.decode());
    const geometry = await fit();
    expectFit(geometry,width,height);
    assert.ok(geometry.shellHeight > landscape.shellHeight);
  }
  for (const width of [480,300]) {
    await page.locator("#loader").evaluate((node, width) => {
      // React Flow may update both dimensions during a corner resize.
      node.style.width = `${width}px`;
      node.style.height = "160px";
    },width);
    const geometry = await fit();
    expectFit(geometry,360,640);
    assert.equal(geometry.shellWidth,width);
  }
  await page.evaluate(() => {
    handle.cleanup();
    window.handle = loaderMount(carrier, {value:{state:"ready", name:"portrait.png", url:"http://127.0.0.1:8912/images/portrait"}});
  });
  await photo.evaluate(img => img.decode());
  const reopened = await fit();
  expectFit(reopened,360,640);
  assert.equal(reopened.shellWidth, 300);
  await page.locator("#loader").evaluate(node => { node.style.width = "350px"; });
  await page.evaluate(() => handle.update(payload));
  await photo.evaluate(img => img.decode());
  assert.deepEqual(await page.locator(".react-flow__handle circle").evaluateAll(items => items.map(node => getComputedStyle(node).stroke)),
    ["rgb(88, 170, 255)", "rgb(88, 170, 255)", "rgb(255, 53, 132)"]);
  assert.equal(await page.locator("#stock-controls").isVisible(), true);
  assert.equal(await card.getByText("Copy to Project").count(), 0);

  await page.evaluate(() => { document.querySelector("#canvas").style.transform += " scale(.75)"; });
  const zoomed = await fit();
  expectFit(zoomed,640,360);
  assert.ok(Math.abs(zoomed.shellHeight - landscape.shellHeight * .75) < 1.5);
  for (const id of ["loader", "second"]) {
    const geometry = await page.locator(`#${id}`).evaluate(node => {
      const header = node.querySelector("header").getBoundingClientRect();
      const center = bounds => ({x: bounds.left + bounds.width / 2, y: bounds.top + bounds.height / 2});
      const lock = center(node.querySelector("[aria-label='Lock']").getBoundingClientRect());
      const reset = center(node.querySelector("[aria-label='Reset']").getBoundingClientRect());
      const handles = node.querySelectorAll(".source[data-handleid=IMAGE_OUT]");
      const source = handles[0];
      const rect = source.getBoundingClientRect();
      const port = center(rect);
      return {count: handles.length, vertical: port.y - (header.top + header.height / 2),
        iconAlignment: port.y - reset.y, pitch: port.x - reset.x, previousPitch: reset.x - lock.x,
        position: getComputedStyle(source).position, spacer: source.closest(".overflow-hidden").clientHeight,
        hit: document.elementFromPoint(port.x, port.y) === source};
    });
    assert.deepEqual(geometry, {count: 1, vertical: 0, iconAlignment: 0, pitch: 27, previousPitch: 27,
      position: "fixed", spacer: 0, hit: true});
  }
  const port = page.locator("#loader .source[data-handleid=IMAGE_OUT]");
  const normalBounds = await port.boundingBox();
  await port.hover();
  const hoverBounds = await port.boundingBox();
  assert.ok(hoverBounds.width > normalBounds.width);
  for (const [origin, size] of [["x", "width"], ["y", "height"]]) {
    assert.ok(Math.abs(hoverBounds[origin] + hoverBounds[size] / 2 - normalBounds[origin] - normalBounds[size] / 2) < 0.1);
  }
  const start = hoverBounds;
  const target = await page.locator("#stock .target").boundingBox();
  await page.mouse.move(start.x + start.width / 2, start.y + start.height / 2);
  await page.mouse.down();
  await page.mouse.move(target.x + target.width / 2, target.y + target.height / 2, {steps: 6});
  await page.mouse.up();
  assert.deepEqual(await page.evaluate(() => nativeConnections), [["HMB Image Loader", "IMAGE_OUT", "image"]]);
  await page.locator("#second").getByRole("button", {name: "Rename node"}).click();
  assert.equal(await page.locator("#second .node-name").textContent(), "Renamed Loader edited");
  assert.equal(await page.locator("#loader .node-name").textContent(), "HMB Image Loader");

  await card.getByRole("button", {name: "이미지 확대"}).click();
  const viewer = card.getByRole("dialog");
  await viewer.locator("img").evaluate(img => img.decode());
  assert.equal(await viewer.locator("strong").textContent(), name);
  assert.equal(await viewer.locator("img").getAttribute("src"), original);
  const bounds = await viewer.boundingBox();
  assert.ok(Math.abs(bounds.x + bounds.width / 2 - 500) < 2);
  assert.ok(Math.abs(bounds.y + bounds.height / 2 - 525) < 2);
  await page.keyboard.press("Escape");
  assert.equal(await viewer.isVisible(), false);
  assert.ok(previews.includes(original));

  const reservedHeight = await page.evaluate(() => {
    handle.update({value: {state: "ready", name: "gone.png", url: "http://127.0.0.1:8912/images/missing"}});
    return carrier.querySelector(".hmb-image-loader__media").offsetHeight;
  });
  await card.getByText("원본 이미지 미리보기를 열 수 없습니다.", {exact: true}).waitFor();
  assert.equal(await card.locator(".hmb-image-loader__media").evaluate(el => el.offsetHeight), reservedHeight,
    "An offline preview keeps the reserved space and the Path output stationary.");
  assert.equal(await card.getByRole("button", {name: "이미지 확대"}).isVisible(), false);
  await page.evaluate(() => handle.update({value: {state: "preview_unavailable", name: "원본.png", url: ""}}));
  assert.equal(await card.getByText("원본 이미지 미리보기를 열 수 없습니다.", {exact: true}).isVisible(), true);
  assert.equal(await card.locator(".hmb-image-loader__name").textContent(), "원본.png");
  await page.evaluate(() => handle.update({value: {state: "missing", name: "없는 이미지.png"}}));
  assert.ok(await card.locator(".hmb-image-loader__media").evaluate(el => el.offsetHeight) < reservedHeight);
  assert.equal(await card.getByText("원본 이미지를 찾을 수 없습니다.", {exact: true}).isVisible(), true);
  await page.evaluate(() => handle.update({value: {state: "ready", name: "<b>외부 이미지</b>", url: "https://example.invalid/asset.png"}}));
  assert.equal(await card.locator(".hmb-image-loader__name").textContent(), "<b>외부 이미지</b>");
  assert.equal(await card.locator(".hmb-image-loader__name b").count(), 0);
  assert.deepEqual(denied, []);

  const repeat = await page.evaluate(() => loaderMount(carrier, {value: {state: "empty"}}) === handle);
  assert.equal(repeat, true);
  assert.equal(await card.count(), 1);
  assert.equal(await card.getByText("연결된 이미지가 없습니다.", {exact: true}).isVisible(), true);
  await page.evaluate(() => {
    const output = document.querySelector("#loader .source[data-handleid=IMAGE_OUT]");
    const replacement = output.cloneNode(true);
    replacement.style.setProperty("top", "14px");
    output.replaceWith(replacement);
  });
  assert.equal(await port.evaluate(node => node.style.getPropertyValue("top")), "24px");
  await page.evaluate(() => handle.cleanup());
  assert.equal(await card.count(), 0);
  assert.equal(await page.locator("#loader-carrier").evaluate(node => node.style.height), "40px");
  assert.equal(await page.locator("#loader-carrier").evaluate(node => node.classList.contains("nowheel")), true);
  assert.equal(await page.locator("#loader .source[data-handleid=IMAGE_OUT]").evaluate(node => getComputedStyle(node).position), "absolute");
  assert.equal(await port.evaluate(node => getComputedStyle(node).top), "18px");
  assert.deepEqual(errors, []);

  // Mount the actual catalog widget and hidden transport with native-style
  // scopes. A second node intentionally shares the name, publisher and lease.
  const canvasPage = await browser.newPage({viewport: {width: 1440, height: 960}});
  canvasPage.on("pageerror", error => errors.push(error.message));
  await canvasPage.route("**/*", route => { denied.push(route.request().url()); return route.abort(); });
  await canvasPage.setContent(`<!doctype html><style>
    body{margin:0}
    .react-flow,.react-flow__pane,.react-flow__viewport{position:absolute;inset:0}
    .react-flow__viewport{transform-origin:0 0;transform:translate(25px,35px) scale(.75);pointer-events:none}
    .react-flow__node{position:absolute;width:1120px;height:900px;pointer-events:auto}
    #catalog{width:100%;height:100%}
    #other-node{left:-1400px}
  </style><div class="react-flow"><div class="react-flow__pane"><div class="react-flow__viewport">
    <article class="react-flow__node" data-id="ImageAsset">
      <div id="catalog"></div><div id="bridge" data-parameter-name="HMB_IMAGE_ASSET_THUMBNAIL_PATCH"></div>
    </article>
    <article id="other-node" class="react-flow__node" data-id="ImageAsset">
      <div id="other-bridge" data-parameter-name="HMB_IMAGE_ASSET_THUMBNAIL_PATCH"></div>
    </article>
  </div></div></div>`);
  const catalog = await canvasPage.evaluate(async ([catalogUri, bridgeUri]) => {
    const [widget, bridge] = await Promise.all([import(catalogUri), import(bridgeUri)]);
    const lease = "cafecafe-0000-4000-8000-000000000001";
    const publisher = "cafecafe-0000-4000-8000-000000000002";
    const channel = "cafecafe-0000-4000-8000-000000000003";
    const shot = "cafecafe-0000-4000-8000-000000000004";
    const root = "P:/projects/Fixture/Ai_Ct_image";
    const assets = Array.from({length: 666}, (_, i) => {
      const id = (i + 1).toString(16).padStart(24, "0");
      const name = `Asset ${String(i).padStart(3, "0")}`;
      return {asset_library_id: id, asset_id: name, image_name: name, source_kind: "project",
        source_uid: i === 1 ? "user:foreign" : `project:${id}`, registered: true,
        relative_path: i === 2 ? "BG/../foreign.png" : `BG/${name}.png`, path: `${root}/BG/${name}.png`};
    });
    const state = widget.hmbNormalizeImageAssetState({
      schema: "hmb-image-asset-library-state", widget_runtime_lease: lease, project_root: root,
      project_id: "Fixture", project_uid: "fixture-project", project_cache_uid: "fixture-cache",
      manifest_signature: "manifest-1", folder_signature: "folders-1", scan_revision: 1,
      selected_source_view: "project", selected_folder_path: "BG", folders: ["BG"],
      assets, shot_routing: {schema: "hmb-shot-routing", version: 1, publisher_instance_uuid: publisher,
        channel_uuid: channel, generation: 1, active_shot_uuid: shot,
        shots: [{shot_uuid: shot, number: 1, name: "Shot 1", revision: 0, selected_source_uids: []}]},
    });
    let dropNumber = 0;
    window.__hmbBeginImageCanvasDrop = () => `hmb-image-canvas-drop-fixture-${++dropNumber}`;
    window.transport = {main: [], primary: [], foreign: [], pendingBeforeDispatch: []};
    const main = widget.default(document.querySelector("#catalog"), {
      value: JSON.stringify(state), nodeName: "ImageAsset", parameterName: "HMB_IMAGE_ASSET_STATE",
      ui_options: {widget: "HMBImageAssetLibraryWidget", library: "HMB_GP_Production"},
      onChange: request => { transport.main.push(request); return Promise.resolve({}); },
    });
    const mountBridge = (selector, sent) => {
      const props = value => ({value, nodeName: "ImageAsset", parameterName: "HMB_IMAGE_ASSET_THUMBNAIL_PATCH",
        onChange: request => {
          if (request.schema === "hmb-image-asset-canvas-load-v1") {
            const pending = document.querySelector(`[data-hmb-pending-image-loader="${request.drop_selection}"]`);
            transport.pendingBeforeDispatch.push(Boolean(pending?.querySelector("progress") && pending.getAttribute("aria-busy") === "true"));
          }
          sent.push(structuredClone(request));
          return Promise.resolve({});
        }});
      const handle = bridge.default(document.querySelector(selector), props({
        schema: "hmb-image-asset-thumbnail-bridge", version: 1, phase: "idle",
        runtime_instance_id: publisher, widget_runtime_lease: lease,
      }));
      const request = sent.find(item => item.operation === "widget_authority");
      if (!request) throw new Error("Mounted bridge did not ask for widget authority");
      handle.update(props({...request, phase: "result", canonical_node_name: "ImageAsset",
        widget_runtime_lease: lease, canonical_scope: widget.hmbImageAssetAuthorityScope(state)}));
      return handle;
    };
    const primary = mountBridge("#bridge", transport.primary);
    const foreign = mountBridge("#other-bridge", transport.foreign);
    window.cleanupCatalog = () => { void main.cleanup(); primary.cleanup(); foreign.cleanup(); };
    return {size: state.assets.length, stateBytes: new TextEncoder().encode(JSON.stringify(state)).length,
      lease, ids: assets.slice(0, 3).map(item => item.asset_library_id)};
  }, [widgetModule("HMBImageAssetLibraryWidget.js"), widgetModule("HMBImageAssetThumbnailPatchBridgeWidget.js")]);
  assert.equal(catalog.size, 666);
  assert.ok(catalog.stateBytes > 300_000);
  const [validId, foreignId, invalidPathId] = catalog.ids;
  const productionCard = id => canvasPage.locator(`#catalog .asset-grid [data-asset-key="${id}"]`);
  assert.equal(await productionCard(validId).getAttribute("draggable"), "true");
  for (const id of [foreignId, invalidPathId]) assert.equal(await productionCard(id).getAttribute("draggable"), null);
  const targetPane = canvasPage.locator(".react-flow__pane");
  for (let i = 0; i < 6; i++) {
    await productionCard(validId).dragTo(targetPane, {
      sourcePosition: {x: 20, y: 20}, targetPosition: {x: 970 + i * 3, y: 620 + i * 3},
    });
  }
  const preparing = canvasPage.locator("[data-hmb-pending-image-loader]");
  assert.equal(await preparing.count(), 6);
  assert.ok((await preparing.first().textContent()).includes("Asset 000"));
  assert.deepEqual(await canvasPage.evaluate(() => transport.pendingBeforeDispatch), Array(6).fill(true));
  const mountedDrops = await canvasPage.evaluate(async loaderUri => {
    const module = await import(loaderUri);
    const viewport = document.querySelector(".react-flow__viewport");
    const events = [];
    const onMounted = event => events.push([
      event.detail.ticket, event.target.querySelector(".hmb-image-loader__status").textContent,
    ]);
    viewport.addEventListener("hmb-image-loader-mounted", onMounted);
    for (const ticket of ["unrelated", ...Array.from({length: 6}, (_, i) => `hmb-image-canvas-drop-fixture-${i + 1}`)]) {
      const target = viewport.appendChild(document.createElement("div"));
      const payload = {value: {state: "loading", drop_ticket: ticket}};
      const handle = module.default(target, payload);
      handle.update(payload);
      if (ticket === "unrelated") handle.update({value:{...payload.value, drop_ticket:"same-preview"}});
      handle.cleanup();
      target.remove();
    }
    viewport.removeEventListener("hmb-image-loader-mounted", onMounted);
    return events;
  }, widgetModule("HMBImageLoaderWidget.js"));
  assert.deepEqual(mountedDrops, ["unrelated", "same-preview", ...Array.from({length:6}, (_,i) => `hmb-image-canvas-drop-fixture-${i+1}`)]
    .map(ticket => [ticket, "원본 이미지를 확인 중입니다."]), "Each ticket replaces its placeholder once after displaying the loader");
  assert.equal(await preparing.count(), 0);
  const blocked = await canvasPage.evaluate((ids) => ids.map(id => {
    const card = document.querySelector(`#catalog .asset-grid [data-asset-key="${id}"]`);
    const clipboard = new DataTransfer();
    card.setAttribute("draggable", "true");
    const allowed = card.dispatchEvent(new DragEvent("dragstart", {bubbles: true, cancelable: true, dataTransfer: clipboard}));
    return !allowed && clipboard.types.length === 0;
  }), [foreignId, invalidPathId]);
  assert.deepEqual(blocked, [true, true]);
  const sent = await canvasPage.evaluate(() => ({
    main: transport.main, foreign: transport.foreign.filter(request => request.schema === "hmb-image-asset-canvas-load-v1"),
    drops: transport.primary.filter(request => request.schema === "hmb-image-asset-canvas-load-v1"),
  }));
  assert.deepEqual(sent.main, []);
  assert.deepEqual(sent.foreign, []);
  assert.deepEqual(sent.drops, Array.from({length: 6}, (_, i) => ({
    schema: "hmb-image-asset-canvas-load-v1", widget_runtime_lease: catalog.lease,
    asset_library_id: validId, x: 1260 + i * 4, y: 780 + i * 4,
    drop_selection: `hmb-image-canvas-drop-fixture-${i + 1}`,
  })));
  await canvasPage.evaluate(() => cleanupCatalog());
  assert.deepEqual(errors, []);
  assert.deepEqual(denied, []);
  console.log(JSON.stringify({passed: true, shapes: ["16:9", "1:1", "9:16"], custom_widths: [480,300],
    catalog_rows: catalog.size, catalog_state_bytes: catalog.stateBytes, native_catalog_drags: sent.drops.length,
    max_drop_bytes: Math.max(...sent.drops.map(request => Buffer.byteLength(JSON.stringify(request)))),
    visible_loader_before_request: true, main_catalog_writes: sent.main.length, foreign_bridge_drops: sent.foreign.length,
    external_requests: denied.length, live_editor_actions: 0}));
} finally {
  await browser.close();
}
