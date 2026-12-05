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
        <span class="node-name">${name}</span><button aria-label="Rename node">Rename</button>
      </header>
      <div class="flex-1 min-h-0" style="min-height:0;flex:1 1 0%">
       <div class="bg-card h-full" style="position:relative;overflow:hidden;display:flex;flex-direction:column;height:100%;padding:8px 12px 0">
        <div class="flex-shrink-0 overflow-hidden" style="height:31px;overflow:hidden">
          <div data-param-node="${name}" data-parameter-name="IMAGE_OUT" style="position:relative">
            <div class="handle-container"></div><span class="output-label">Image Out</span>
            <div class="handle-container"><div class="react-flow__handle source" data-handleid="IMAGE_OUT" data-nodeid="${name}"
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
  await page.setContent(`<!doctype html><div id="canvas" style="transform:translate(5px,8px);transform-origin:top left">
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
      const handles = node.querySelectorAll(".source[data-handleid=IMAGE_OUT]");
      const source = handles[0];
      const rect = source.getBoundingClientRect();
      return {count: handles.length, vertical: rect.top + rect.height / 2 - header.top - header.height / 2,
        position: getComputedStyle(source).position, spacer: source.closest(".overflow-hidden").clientHeight,
        hit: document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2) === source};
    });
    assert.deepEqual(geometry, {count: 1, vertical: 0, position: "fixed", spacer: 0, hit: true});
  }
  const start = await page.locator("#loader .source[data-handleid=IMAGE_OUT]").boundingBox();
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

  await page.evaluate(() => handle.update({value: {state: "ready", name: "gone.png", url: "http://127.0.0.1:8912/images/missing"}}));
  await card.getByText("이미지를 불러올 수 없습니다.", {exact: true}).waitFor();
  assert.equal(await card.getByRole("button", {name: "이미지 확대"}).isVisible(), false);
  await page.evaluate(() => handle.update({value: {state: "missing", name: "없는 이미지.png"}}));
  assert.equal(await card.getByText("원본 이미지를 찾을 수 없습니다.", {exact: true}).isVisible(), true);
  await page.evaluate(() => handle.update({value: {state: "ready", name: "<b>외부 이미지</b>", url: "https://example.invalid/asset.png"}}));
  assert.equal(await card.locator(".hmb-image-loader__name").textContent(), "<b>외부 이미지</b>");
  assert.equal(await card.locator(".hmb-image-loader__name b").count(), 0);
  assert.deepEqual(denied, []);

  const repeat = await page.evaluate(() => loaderMount(carrier, {value: {state: "empty"}}) === handle);
  assert.equal(repeat, true);
  assert.equal(await card.count(), 1);
  assert.equal(await card.getByText("연결된 이미지가 없습니다.", {exact: true}).isVisible(), true);
  await page.evaluate(() => handle.cleanup());
  assert.equal(await card.count(), 0);
  assert.equal(await page.locator("#loader-carrier").evaluate(node => node.style.height), "40px");
  assert.equal(await page.locator("#loader-carrier").evaluate(node => node.classList.contains("nowheel")), true);
  assert.equal(await page.locator("#loader .source[data-handleid=IMAGE_OUT]").evaluate(node => getComputedStyle(node).position), "absolute");
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({passed: true, shapes: ["16:9", "1:1", "9:16"], custom_widths: [480,300], external_requests: denied.length, live_editor_actions: 0}));
} finally {
  await browser.close();
}
