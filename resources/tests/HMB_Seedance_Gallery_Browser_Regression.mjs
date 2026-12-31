// Headless desktop regression. All HTTP responses are fulfilled in memory.
// HMB_TEST_LIBRARY_ROOT points at a staged or installed library, with test
// dependencies and generated fixtures kept outside that library.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { nativeTestBrowserPath, nativeTestPlaywright, regressionPython } from "./_hmb_native_editor_fixture.mjs";

const root = fileURLToPath(new URL("../..", import.meta.url));
const library = process.env.HMB_TEST_LIBRARY_ROOT || root;
const source = fs.readFileSync(path.join(library, "widgets/HMBSeedanceGenerationWidget.js"), "utf8");
const header = fs.readFileSync(path.join(library, "resources/editor/hmb-header-0130.js"), "utf8");
const font = fs.readFileSync(path.join(library, "resources/fonts/HMBHangulUI/HMBHangulUI.woff2"));
const ffmpeg = process.env.HMB_PICKER_TEST_FFMPEG || spawnSync(regressionPython(root), [
  "-I", "-B", "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())",
], { encoding: "utf8" }).stdout?.trim();
assert.ok(ffmpeg, "The synthetic test needs imageio-ffmpeg or HMB_PICKER_TEST_FFMPEG.");
const run = (...args) => {
  const output = spawnSync(ffmpeg, ["-hide_banner", "-loglevel", "error", "-nostdin", ...args], { timeout: 30000 });
  assert.equal(output.status, 0, String(output.error || output.stderr));
  return output.stdout;
};
const media = run("-f", "lavfi", "-i", "testsrc2=size=128x72:rate=24:duration=4",
  "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-c:v", "libx264", "-g", "12",
  "-c:a", "aac", "-movflags", "frag_keyframe+empty_moov+default_base_moof", "-f", "mp4", "pipe:1");
const originalMov = run("-f", "lavfi", "-i", "testsrc2=size=128x72:rate=24:duration=4",
  "-c:v", "libx264", "-bf", "0", "-g", "60", "-movflags", "frag_keyframe+empty_moov+default_base_moof", "-f", "mov", "pipe:1");
const poster = run("-f", "lavfi", "-i", "color=blue:size=320x180", "-frames:v", "1",
  "-c:v", "png", "-f", "image2pipe", "pipe:1");

const origin = "http://127.0.0.1:7564", runtime = "a".repeat(32), confirm = "f".repeat(32);
const fixture = {
  schema: "hmb-seedance-gallery-v1", runtime_id: runtime, revision: 1,
  items: ["a", "b", "c", "d", "e"].map((key, index) => ({
    id: key.repeat(32), label: "e201_s00" + index, model: index ? "Kling" : "Seedance",
    video_url: origin + "/external/" + key + (index === 2 ? ".mov" : ".mp4") + "?v=1",
    thumbnail_url: origin + "/workspace/" + key + ".png", can_report: index < 3,
    reported: index === 3, reason: index === 4 ? "원본 없음" : "",
  })),
};
Object.assign(fixture.items[4], {
  video_url: "https://private.invalid/video.mp4", thumbnail_url: "https://private.invalid/poster.png",
  label: '<img src=x onerror="alert(1)">',
});
const errors = [], requests = [];
const browser = await nativeTestPlaywright().chromium.launch({ headless: true,
  executablePath: nativeTestBrowserPath(), args: ["--mute-audio", "--disable-background-networking"] });
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 920 } });
  page.setDefaultTimeout(6000);
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", async route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) {
      errors.push("Unexpected external URL");
      return route.abort();
    }
    requests.push(url.pathname);
    if (url.pathname === "/widget.js") return route.fulfill({ contentType: "text/javascript", body: source });
    if (url.pathname.endsWith(".png")) return route.fulfill({ contentType: "image/png", body: poster });
    const mov = url.pathname === "/external/original.mov";
    if (!mov && url.pathname.endsWith(".mov")) return route.fulfill({ contentType: "video/quicktime", body: "bad codec" });
    if (mov || url.pathname.endsWith(".mp4")) {
      const bytes = mov ? originalMov : media;
      const range = /^bytes=(\d+)-(\d*)$/.exec(route.request().headers().range || "");
      const start = Number(range?.[1] || 0), end = Math.min(Number(range?.[2] || bytes.length-1),bytes.length-1);
      const headers = { "Accept-Ranges": "bytes" };
      if (range) headers["Content-Range"] = "bytes "+start+"-"+end+"/"+bytes.length;
      return route.fulfill({ contentType: mov ? "video/quicktime" : "video/mp4", status: range ? 206 : 200, headers, body: bytes.subarray(start, end+1) });
    }
    return route.fulfill({ contentType: "text/html", body: `<!doctype html><meta charset=utf-8>
      <style>body{margin:0;background:#141414;color:#dbe5f1}.react-flow__pane{height:100vh}.react-flow__viewport{width:100%;height:100%;transform-origin:0 0}
      [data-stack-row]{overflow:hidden;flex-shrink:0}
      .port-row{position:relative;margin:0 12px 4px;display:flex;align-items:flex-start;font:14px/20px sans-serif}
      .port-row>.flex-grow{display:flex;flex:1 1 auto;overflow:hidden;min-width:0}
      .port-row .justify-end{display:flex;flex:1;justify-content:flex-end;padding:6px 8px}
      .port-row .handle-container{display:flex;width:20px;height:32px;align-items:center;justify-content:center;flex-shrink:0}
      .port-row .source{width:12px;height:12px;border-radius:50%;background:#fb923c;cursor:crosshair}
      #edge{position:absolute;inset:0;overflow:visible;pointer-events:none}
      #options,#output{font:14px/32px sans-serif;padding:0 14px;background:#292929;border-radius:6px}
      </style>
      <div class="react-flow"><div class="react-flow__pane"><div class="react-flow__viewport">
      <svg id="edge" width="1" height="1"><path class="react-flow__edge-path" stroke="#fb923c" stroke-width="2" fill="none"/></svg>
      <main class="react-flow__node" data-id="Generator" data-hmb-size-floor style="width:680px;display:flex;flex-direction:column;gap:4px">
        <div data-parameter-name="HMB_SEEDANCE_SHOT_UI"><div id="generator-header" class="widget-container"></div></div>
        <div id="measure-output" style="position:absolute;visibility:hidden;pointer-events:none;width:100%">
          <div data-param-node="Generator" data-parameter-name="VIDEO_OUT">video_url</div>
        </div>
        <div id="options" hidden style="height:96px">Generation Settings</div>
        <div data-stack-row data-stack-param><div id="output" data-param-node="Generator" data-parameter-name="output_file">output_file</div></div>
        <div data-stack-row data-stack-param class="flex-shrink-0 overflow-hidden" style="height:36px">
          <div id="native" class="port-row flex flex-row items-start mx-3 mb-1 relative" data-param-node="Generator" data-parameter-name="VIDEO_OUT" data-raw-video-value="original">
            <div class="relative flex flex-col flex-grow overflow-hidden min-w-0">
              <div class="py-1.5 px-2 flex-1 flex items-center justify-end gap-1"><span class="truncate block whitespace-nowrap">video_url</span></div>
            </div>
            <div class="handle-container flex flex-shrink-0 w-5 items-center justify-center">
              <div class="react-flow__handle react-flow__handle-right source connectable" data-handleid="VIDEO_OUT" data-handlepos="right" data-nodeid="Generator"></div>
            </div>
          </div>
        </div>
        <div data-stack-row data-stack-param class="flex-shrink-0 overflow-hidden">
        <div id="row" data-param-node="Generator" data-parameter-name="HMB_SEEDANCE_GALLERY" style="flex-shrink:0;overflow:hidden">
          <div style="display:flex;flex-direction:column;width:100%;height:100%;min-height:0">
            <div id="host" class="widget-container flex flex-col w-full h-full min-h-0 nodrag nowheel"
              style="display:flex;flex-direction:column;width:100%;height:40px;min-height:0;flex:1 1 auto"></div>
          </div>
        </div>
        </div>
        <div id="status">Status</div>
      </main>
      <div class="react-flow__node" id="other" style="position:absolute;inset:520px auto auto 30px;width:300px;height:130px"></div>
      </div></div></div>` });
  });
  await page.goto(origin);
  // Load the native editor's scoped font rules, including its real glyph
  // metrics, without executing any of the host integration or patch logic.
  const fontSetup = header.match(/function hmb130InstallUiFont\(doc\)[\s\S]*?hmb130InstallUiFont\(document\);/)?.[0];
  assert.match(fontSetup, /font-weight:400;font-style:normal;size-adjust:112%/);
  await page.addScriptTag({ content: fontSetup.replace("__HMB_UI_FONT_WOFF2__", font.toString("base64")) });
  assert.deepEqual(await page.evaluate(async () => {
    const loaded = await document.fonts.load('400 16px "HMB Hangul UI"', "영상 확인 중");
    return loaded.map(face => [face.status,face.weight,face.sizeAdjust]);
  }), [["loaded","400","112%"]]);
  const transportSizes = await page.evaluate(async () => {
    const {default:mount} = await import("/widget.js?measure");
    const probe = document.createElement("section");
    probe.className = "react-flow__node";
    probe.dataset.id = "height-probe";
    document.body.append(probe);
    const sizes = [];
    for (const name of ["broker_server_url","HMB_SEEDANCE_REFRESH_COMMAND"]) {
      for (const hidden of [true,false]) {
        probe.innerHTML = `<div class="${hidden ? "absolute left-0 right-0 pointer-events-none" : "flex flex-col"}">
          <div class="${hidden ? "" : "flex-shrink-0 overflow-hidden"}">
            <div data-parameter-name="${name}"><div class="widget-container" style="height:40px"></div></div>
          </div></div>`;
        const wrapper = probe.firstElementChild.firstElementChild;
        if (hidden) wrapper.parentElement.style.visibility = "hidden";
        const control = mount(wrapper.querySelector(".widget-container"), {parameterName:name, value: hidden ? "" : {}});
        sizes.push(wrapper.offsetHeight);
        control.cleanup();
        sizes.push(wrapper.offsetHeight);
      }
    }
    probe.remove();
    return sizes;
  });
  assert.deepEqual(transportSizes,[1,40,0,40,1,40,0,40]);
  console.log("PASS hidden broker and refresh controls no longer consume two default 40px rows");
  const geometry = await page.evaluate(async fixture => {
    const { default: mount } = await import("/widget.js");
    window.host = document.querySelector("#host");
    const output = document.querySelector("#native");
    const copy = output.cloneNode(true);
    copy.removeAttribute("id");
    document.querySelector("#measure-output").replaceChildren(copy);
    window.probeMarkup = copy.outerHTML;
    window.port = output.querySelector('.react-flow__handle.source[data-handleid="VIDEO_OUT"]');
    window.portClicks = 0;
    port.addEventListener("pointerdown", () => portClicks++);
    // Cache the native handle once, before the widget can affect it. As in
    // React Flow, node position and viewport zoom apply to this saved offset.
    const referenceRow = document.querySelector("#output").parentElement;
    const pin = port.getBoundingClientRect(), stack = referenceRow.getBoundingClientRect();
    const anchor = [pin.x + pin.width/2 - stack.right, pin.y + pin.height/2 - stack.bottom];
    const nativeLabel = output.querySelector("span.truncate");
    window.beforePort = {height:output.offsetHeight, stackHeight:output.parentElement.offsetHeight,
      inset:output.parentElement.offsetWidth-output.offsetWidth,
      label:nativeLabel,width:nativeLabel.offsetWidth,labelHeight:nativeLabel.offsetHeight};
    window.drawCable = () => {
      const edge = document.querySelector("#edge");
      const row = referenceRow.getBoundingClientRect();
      const {x,y} = new DOMPoint(row.right,row.bottom).matrixTransform(edge.getScreenCTM().inverse());
      const [sx,sy] = [x+anchor[0],y+anchor[1]];
      edge.firstElementChild.setAttribute("d","M"+sx+" "+sy+"q80 0 120 65");
    };
    drawCable();
    window.calls = [];
    window.value = { ...fixture, items: [], activity: null };
    window.props = (snapshot, disabled = false) => ({ value: snapshot, disabled,
      onChange(command) { calls.push(structuredClone(command)); } });
    window.headerProps = {
      ...props({ schema:"hmb-seedance-shot-ui", schema_version:2, shot_manager:{rows:[]}, execution_mode:"only",
        requested_mode:"only", execution_mode_revision:1, execution_mode_state_revision:1, execution_mode_instance:"d".repeat(32) }),
      parameterName:"HMB_SEEDANCE_SHOT_UI", nodeName:"Generator",
    };
    window.headerHandle = mount(document.querySelector("#generator-header"), headerProps);
    // Griptape first measures a separate, hidden render(-1) with a 40px
    // carrier. The visible row clips to that measurement, even if its painted
    // descendant claims 200px. See HMB_Image_Generation_Header_Regression.
    const hidden = document.createElement("div"), ref = document.createElement("div");
    hidden.className = "absolute left-0 right-0 pointer-events-none";
    hidden.style.cssText = "position:absolute;visibility:hidden;pointer-events:none;width:680px";
    const wrapper = host.parentElement.cloneNode(true), probe = wrapper.firstElementChild;
    probe.removeAttribute("id");
    ref.append(wrapper); hidden.append(ref); document.body.append(hidden);
    const height = node => node.getBoundingClientRect().height;
    const before = height(ref);
    const measuredWidget = mount(probe, { parameterName: "HMB_SEEDANCE_GALLERY",
      value: { ...value, runtime_id: "", revision: 0 } });
    const measuredSheet = document.getElementById("hmb-seedance-gallery-style");
    const emptyHeight = Math.ceil(height(ref));
    measuredWidget.update(props({ ...value, activity: {phase:"running", live:true} }));
    const runningHeight = Math.ceil(height(ref));
    measuredWidget.update(props(fixture));
    const hiddenLoad = !!probe.querySelector("video[src],[data-gallery-id],img[src]");
    const measured = Math.ceil(height(ref));
    hidden.style.width = "956px";
    hidden.style.transform = "scale(.675)";
    const unscaledHeight = ref.offsetHeight;
    hidden.style.transform = "";
    const startHeight = Math.ceil(height(ref));
    hidden.style.width = "320px";
    const compactHeight = Math.ceil(height(ref));
    hidden.style.width = "680px";
    document.querySelector("#row").style.height = measured + "px";
    measuredWidget.cleanup();
    const restored = height(ref);
    hidden.remove();
    window.carrierStyles = () => ["height","min-height","max-height","flex-grow","flex-shrink","flex-basis","box-sizing"]
      .map(key => [host.style.getPropertyValue(key), host.style.getPropertyPriority(key)]);
    window.beforeStyles = carrierStyles();
    const initial = props(value);
    window.controller = mount(host, initial);
    const mounted = height(host);
    const sharedStyle = measuredSheet?.parentNode === document.head && measuredSheet.sheet?.cssRules.length > 0
      && measuredSheet === document.getElementById("hmb-seedance-gallery-style")
      && document.querySelectorAll("#hmb-seedance-gallery-style").length === 1
      && !host.querySelector(".hmb-video-gallery > style");
    // The host may rewrite the carrier between two identical value echoes.
    host.style.minHeight = "0px";
    controller.update(initial);
    window.update = (result, disabled = false) => {
      value.revision++;
      value.result = result;
      controller.update(props(structuredClone(value), disabled));
    };
    window.player = host.querySelector("video");
    window.last = () => calls.at(-1);
    return { before, measured, emptyHeight, runningHeight, startHeight, unscaledHeight, compactHeight,
      hiddenLoad, restored, mounted, sharedStyle, reapplied: height(host),
      minimum: host.style.minHeight, priority: host.style.getPropertyPriority("min-height"),
      row: height(document.querySelector("#row")), content: height(host.querySelector(".hmb-video-gallery")) };
  }, fixture);
  assert.equal(geometry.before, 40);
  assert.equal(geometry.hiddenLoad, false);
  assert.equal(geometry.sharedStyle, true, "Measuring and visible galleries must reuse the same document sheet");
  assert.equal(geometry.measured, 385, "The hidden widget must reserve the entire gallery: " + JSON.stringify(geometry));
  assert.equal(geometry.emptyHeight, geometry.measured);
  assert.equal(geometry.runningHeight, geometry.measured);
  assert.equal(geometry.startHeight, 540);
  assert.ok(Math.abs(geometry.unscaledHeight - geometry.startHeight) <= 1);
  assert.equal(geometry.compactHeight, 216);
  assert.equal(geometry.minimum, "216px");
  assert.equal(geometry.priority, "important");
  assert.equal(geometry.restored, 40);
  for (const field of ["mounted", "reapplied", "row", "content"]) assert.equal(geometry[field], geometry.measured, field);
  console.log("PASS hidden and visible gallery row allocation, same-value update and measurement cleanup", geometry);
  // XYFlow can hide the painted row on a short restored node. A sizing
  // shell then becomes the only source for the header's gallery shortcut.
  assert.deepEqual(await page.evaluate(async fixture => {
    const {default:mount} = await import("/widget.js");
    const node = document.createElement("div");
    node.className = "react-flow__node";
    node.dataset.id = "short-restore";
    node.innerHTML = `<div data-parameter-name="HMB_SEEDANCE_SHOT_UI"><div class="widget-container"></div></div>
      <div class="absolute left-0 right-0 pointer-events-none" style="visibility:hidden;position:absolute">
      <div data-parameter-name="HMB_SEEDANCE_GALLERY"><div class="widget-container"></div></div></div>`;
    document.body.append(node);
    const [head, size] = node.querySelectorAll(".widget-container");
    const header = mount(head,{...headerProps,nodeName:node.dataset.id});
    const gallery = mount(size, {parameterName:"HMB_SEEDANCE_GALLERY",...props({...fixture, items:[]})});
    const idle = !size.querySelector("video,dialog,[data-gallery-expand]");
    gallery.update(props(fixture));
    await Promise.resolve();
    const jump = node.querySelector("[data-gallery-jump]");
    jump.click();
    const board = size.querySelector("dialog[data-gallery-board]");
    const opened = !!board?.open;
    const count = board?.querySelectorAll("[data-gallery-id]").length;
    board?.close();
    gallery.cleanup();
    header.cleanup();
    const released = !size.firstElementChild;
    node.remove();
    return {idle, opened, count, released};
  }, fixture), {idle:true,opened:true,count:fixture.items.length,released:true});

  const card = i => page.locator("[data-gallery-id]").nth(i);
  const expand = async () => {
    if (!await board.isVisible()) await page.locator("main [data-gallery-expand]").click();
  };
  const open = async i => {
    await expand();
    await card(i).locator("[data-gallery-open]").click();
  };
  const board = page.locator("#host dialog[data-gallery-board]");
  const viewer = board.locator("section[data-gallery-viewer]");
  const rail = board.locator("[data-gallery-rail]");
  const star = viewer.locator("[data-gallery-preview]");
  const remove = viewer.locator("[data-gallery-remove]");
  const closeBoard = async () => {
    await board.locator("[data-gallery-expand]").click();
    assert.ok(await board.isHidden() && await viewer.isHidden());
  };
  const jump = page.locator("#generator-header [data-gallery-jump]");
  const report = page.locator("[data-gallery-report]");
  const command = () => page.evaluate(() => last());
  const count = () => page.evaluate(() => calls.length);
  const accept = async result => page.evaluate(result => update(result), result);
  const ready = () => page.waitForFunction(() => player.readyState >= 2 && !player.seeking
    && player.currentSrc === player.getAttribute("src"));
  const shot = async name => {
    if (process.env.HMB_GALLERY_TEST_SHOTS) await page.screenshot({ path: path.join(process.env.HMB_GALLERY_TEST_SHOTS, name+".png") });
  };
  const activity = page.locator("#host > .hmb-video-gallery > [data-gallery-track] > [data-gallery-activity]");
  const boardActivity = board.locator("[data-gallery-activity]"), localCount = page.locator("[data-gallery-count]");
  const inlineHeader = page.locator("#native > .hmb-gallery-output-bar > header");
  const nativePort = page.locator('#native .react-flow__handle.source[data-handleid="VIDEO_OUT"]');
  const checkPort = async (context, modal = false) => {
    const result = await page.evaluate(modal => {
      const out = document.querySelector("#native"), label = out.querySelector("span.truncate");
      const inline = out.querySelector(":scope > .hmb-gallery-output-bar > header");
      const dialog = host.querySelector("dialog[open] > header");
      const edge = document.querySelector("#edge path");
      const start = edge.getPointAtLength(0).matrixTransform(edge.getScreenCTM());
      const pin = port.getBoundingClientRect(), text = label.getBoundingClientRect();
      const box = out.getBoundingClientRect(), scale = box.width / out.offsetWidth;
      let spacing;
      const x = pin.x+pin.width/2, y = pin.y+pin.height/2;
      const middle = rect => Math.abs(rect.y+rect.height/2-y) <= 2;
      const state = {
        original: out.querySelector(".handle-container > .react-flow__handle.source") === port
          && out.querySelectorAll(".react-flow__handle").length === 1 && port.dataset.handleid === "VIDEO_OUT"
          && label.textContent === "video_url" && out.dataset.rawVideoValue === "original",
        dimensions: out.offsetHeight === beforePort.height && out.parentElement.offsetHeight === beforePort.stackHeight
          && out.parentElement.offsetWidth-out.offsetWidth === beforePort.inset,
        label: label === beforePort.label && label.offsetWidth === beforePort.width
          && label.offsetHeight === beforePort.labelHeight && getComputedStyle(label).visibility === "hidden"
          && getComputedStyle(out.querySelector(":scope > .flex-grow")).visibility === "hidden",
        copy: document.querySelector("#measure-output").firstElementChild.outerHTML === probeMarkup,
        cable: Math.hypot(start.x-x,start.y-y) < 1,
        right: text.width > 0 && text.right <= pin.left && middle(text)
          && getComputedStyle(port).visibility === "visible" && (box.right-pin.right)/scale < 22,
        heading: document.querySelectorAll("main [data-gallery-expand]").length === 1
          && (modal ? !!dialog && !inline : !!inline && !dialog),
      };
      if (!modal && inline) {
        const title = inline.querySelector("strong"), expand = inline.querySelector("[data-gallery-expand]");
        const count = inline.querySelector("[data-gallery-count]"), notice = inline.querySelector("[role=status]");
        const [t,n,c,b] = [title,notice,count,expand].map(el => el.getBoundingClientRect());
        spacing = (pin.left-b.right)/scale;
        state.order = title.textContent === "생성 영상" && /^로컬\s*\d+개$/.test(count.textContent)
          && expand.textContent.trim() === "크게 보기" && Math.min(t.width,c.width,b.width) > 0
          && t.left >= box.left && (t.left-box.left)/scale < 20 && t.right <= c.left
          && c.right <= b.left && (b.left-c.right)/scale <= 16 && Math.abs(spacing-14) <= 2
          && [t,c,b].every(r => middle(r) && r.top >= box.top && r.bottom <= box.bottom);
        state.readable = [title,count,expand].every(el => el.scrollWidth <= el.clientWidth+1
          && getComputedStyle(el).visibility === "visible") && inline.scrollWidth <= inline.clientWidth+1;
        state.notice = !notice.textContent || (n.width > 0 && t.right <= n.left && n.right <= c.left
          && (notice.scrollWidth <= notice.clientWidth || (getComputedStyle(notice).overflowX === "hidden"
          && getComputedStyle(notice).textOverflow === "ellipsis" && notice.title === notice.textContent)));
        state.targets = document.elementFromPoint(x,y) === port
          && document.elementFromPoint(b.x+b.width/2,b.y+b.height/2) === expand;
        state.font = document.fonts.check('400 13px "HMB Hangul UI"',"생성 영상")
          && getComputedStyle(title).fontFamily.startsWith('"HMB Hangul UI"');
      }
      return { state, spacing, start:[start.x,start.y], center:[x,y] };
    }, modal);
    assert.ok(Object.values(result.state).every(Boolean), context+" "+JSON.stringify(result));
  };
  await inlineHeader.waitFor();
  await page.evaluate(() => {
    window.outEvents = [];
    for (const type of ["pointerdown","click"]) document.querySelector("#native").addEventListener(type,
      event => outEvents.push([type,event.target.dataset.handleid]));
  });
  for (const [zoom,options] of [[1,false],[.55,true],[1.4,true],[.8,false],[1,false]]) {
    await page.evaluate(({zoom, options}) => {
      document.querySelector(".react-flow__viewport").style.transform = zoom === 1 ? "" : "translate(36px,24px) scale("+zoom+")";
      const panel = document.querySelector("#options"), changed = panel.hidden === options;
      panel.hidden = !options;
      if (changed || zoom === 1) drawCable();
    },{zoom,options});
    await checkPort("native output at zoom "+zoom+" with options "+options);
    await nativePort.click();
    if (zoom === .55 || zoom === 1.4) {
      await expand();
      await checkPort("open board at zoom "+zoom,true);
      if (options && zoom === .55) await page.keyboard.press("Escape");
      else await closeBoard();
      await checkPort("return to native output at zoom "+zoom);
    }
  }
  assert.equal(await page.evaluate(() => portClicks),5);
  assert.deepEqual(await page.evaluate(() => outEvents),
    Array.from({length:5}, () => [["pointerdown","VIDEO_OUT"],["click","VIDEO_OUT"]]).flat());
  assert.equal(await count(),0);
  console.log("PASS native VIDEO_OUT position, cable origin, zoom, options, pointer isolation, hidden measurement and modal return");
  // A saved graph or model transition can temporarily lose the native port,
  // replace only its inner React subtree, or replace the complete stack row.
  const fallbackHeading = page.locator("#host > .hmb-video-gallery > header");
  await page.evaluate(() => {
    window.originalPortRow = document.querySelector("#native");
    window.originalPortStack = originalPortRow.parentElement;
    window.portContainer = port.parentElement;
    port.remove();
  });
  await fallbackHeading.waitFor();
  assert.equal(await page.locator(".hmb-gallery-output-bar").count(),0);
  await page.evaluate(() => portContainer.append(port));
  await inlineHeader.waitFor();
  await checkPort("handle remount");
  await page.evaluate(() => {
    const replacement = document.querySelector("#measure-output").firstElementChild.cloneNode(true);
    replacement.id = "replacement";
    originalPortRow.replaceWith(replacement);
  });
  await page.locator("#replacement > .hmb-gallery-output-bar > header").waitFor();
  await expand();
  await page.evaluate(() => {
    document.querySelector("#replacement").replaceWith(originalPortRow);
    originalPortStack.remove();
  });
  assert.equal(await board.locator(":scope > header [data-gallery-expand]").count(),1);
  await closeBoard();
  await fallbackHeading.waitFor();
  await page.evaluate(() => document.querySelector("#row").parentElement.before(originalPortStack));
  await inlineHeader.waitFor();
  await checkPort("native row restored after dialog close");
  assert.equal(await count(),0);
  console.log("PASS native handle, inner row and stack remount, single fallback heading while the source row is absent");
  const setActivity = (phase, items) => page.evaluate(({ phase, items }) => {
    value.activity = phase ? { phase, shot: "e201_s003", mode: "Only", model: "Seedance",
      elapsed_seconds: 35, started_at_ms: 0 } : null;
    if (items) value.items = items;
    update({});
  }, { phase, items });
  assert.equal(await activity.count(), 1);
  assert.ok(await activity.isHidden());
  assert.ok(await page.locator("[data-gallery-empty]").isVisible());
  assert.ok(await jump.isHidden(), "A fully visible gallery needs no extra header control");
  assert.match(await localCount.textContent(), /로컬\s*0개/);
  await shot("empty");
  await expand();
  assert.equal(await page.locator("dialog[open]").count(),1);
  assert.ok(await board.locator("[data-gallery-idle]").isVisible());
  assert.equal(await board.locator("video[src],[data-gallery-id]").count(),0);
  await shot("empty-board");
  await closeBoard();
  assert.ok(await activity.isHidden());
  // The read-only video_url player is absent. Header, gallery and command
  // widgets can mount independently, even from different module instances.
  await page.evaluate(async () => {
    const {default: mount} = await import("/widget.js?header");
    const {default: mountGallery} = await import("/widget.js");
    window.recoveries = [];
    window.makeHeader = (node, hidden = false) => {
      const el = document.createElement("div");
      if (hidden) el.style.visibility = "hidden";
      node.prepend(el);
      const props = (phase, extra) => ({value:{schema:"hmb-seedance-shot-ui",schema_version:2,
        generation:{schema:"hmb-seedance-generation-preview",version:1,phase,job_id:"local-1",...extra}}});
      const widget = mount(el, props("idle"));
      return {el, set(phase, extra) { widget.update(props(phase, extra)); },
        close() { widget.cleanup(); el.remove(); }};
    };
    const node = document.querySelector("main");
    window.shotHeader = makeHeader(node);
    const bridge = document.createElement("div");
    bridge.dataset.parameterName = "HMB_SEEDANCE_REFRESH_COMMAND";
    node.prepend(bridge);
    window.commandBridge = mount(bridge, {value:{schema:"hmb-seedance-refresh-command",version:1},
      onChange: cmd => recoveries.push(cmd)});
    const other = document.querySelector("#other");
    window.peerHeader = makeHeader(other);
    peerHeader.set("succeeded", {publication:{stage:"uploading",job_id:"local-1"}});
    const peer = document.createElement("div");
    other.append(peer);
    window.peerGallery = mountGallery(peer, props(value));
    window.measurement = makeHeader(node, true);
    measurement.set("timed_out", {action:"refresh_existing"});
  });
  const coldRecovery = (native, mode = "empty") => page.evaluate(async ({native, mode}) => {
    const {default: mountGallery} = await import("/widget.js");
    const node = document.createElement("section");
    node.className = "react-flow__node";
    node.innerHTML = `<div data-parameter-name="model_id" style="padding-right:5px"></div>
      <div data-parameter-name="broker_server_url"><div></div></div>
      <div data-parameter-name="HMB_SEEDANCE_GALLERY"><div></div></div>`;
    const [model, settings, row] = node.children;
    if (native) {
      settings.className = "absolute pointer-events-none";
      row.dataset.stackRow = "";
    }
    document.body.append(node);
    const readStyle = window.getComputedStyle, target = row.firstElementChild;
    let reads = 0, padding = 0, visible, hidden, gallery, broker;
    window.getComputedStyle = function(el, ...rest) {
      if (el === model) padding++;
      if (node.contains(el) && el.matches(".hmb-seedance-shot")) reads++;
      return readStyle.call(this, el, ...rest);
    };
    try {
      visible = makeHeader(node);
      visible.set("queued", {action:"refresh_existing"});
      visible.set("queued", {action:"refresh_existing"});
      hidden = makeHeader(node, true);
      hidden.set("timed_out", {action:"refresh_existing"});
      const beforeMount = reads;
      const mountBroker = () => mountGallery(settings.firstElementChild, {parameterName:"broker_server_url", value:""});
      if (native) {
        // A rapid tab change can dispose both widgets before their first paint.
        mountBroker().cleanup();
        mountGallery(target, props(value)).cleanup();
      }
      broker = mountBroker();
      broker.update({parameterName:"broker_server_url", value:""});
      const saved = {...value, activity:{phase:"queued", saved_wait:true, elapsed_seconds:9}};
      const live = {...value, revision:value.revision+1, activity:{phase:"running", live:true, elapsed_seconds:12}};
      gallery = mountGallery(target, props(mode === "empty" ? value : mode === "live" ? live : saved));
      const synchronous = [reads, padding];
      const phase = () => target.querySelector("[data-activity-phase]").textContent;
      if (mode === "superseded") gallery.update(props(live));
      const immediate = phase();
      if (native) await Promise.resolve();
      const first = [reads, padding, phase(), !!target.querySelector("[data-gallery-retrieve]"),
        model.querySelectorAll("button").length, readStyle.call(window, model).paddingRight,
        target.querySelector("[data-activity-clock]").textContent];
      hidden.el.style.removeProperty("visibility");
      hidden.set("timed_out", {action:"refresh_existing"});
      const revealed = phase();
      broker.cleanup();
      broker = null;
      return {beforeMount, synchronous, first, revealed, restored:model.style.paddingRight,
        ...(mode === "live" || mode === "superseded" ? {immediate} : {})};
    } finally {
      window.getComputedStyle = readStyle;
      broker?.cleanup();
      gallery?.cleanup();
      hidden?.close();
      visible?.close();
      node.remove();
    }
  }, {native, mode});
  for (const native of [false,true]) {
    assert.deepEqual(await coldRecovery(native), {beforeMount:0, synchronous:native ? [0,0] : [2,1],
      first:[2,1,"대기 중",true,2,"81px",""], revealed:"응답 시간 초과", restored:"5px"});
  }
  assert.deepEqual(await coldRecovery(true, "saved"), {beforeMount:0, synchronous:[0,0],
    first:[2,1,"이전 작업 · 상태 확인 필요",true,2,"81px",""], revealed:"이전 작업 · 상태 확인 필요", restored:"5px"});
  for (const mode of ["live","superseded"]) {
    assert.deepEqual(await coldRecovery(true, mode), {beforeMount:0, synchronous:mode === "live" ? [2,0] : [0,0],
      immediate:"생성 중", first:[2,1,"생성 중",false,2,"81px","00:12"], revealed:"생성 중", restored:"5px"});
  }
  console.log("PASS native cold recovery, superseding live state, rapid remount, broker padding and standalone headers");
  // Three sibling generators must measure their own headers before the
  // first recovery action is painted. A fourth is removed before the flush.
  assert.deepEqual(await page.evaluate(async () => {
    const {default: mountGallery} = await import("/widget.js");
    const nativeStyle = window.getComputedStyle, nodes = [], reads = [];
    try {
      window.getComputedStyle = function(el, ...args) {
        if (el.matches(".hmb-seedance-shot")) {
          const index = nodes.findIndex(item => item.node.contains(el));
          if (index >= 0) reads.push([index, nodes.some(item => item.target.querySelector("[data-gallery-retrieve]"))]);
        }
        return nativeStyle.call(this, el, ...args);
      };
      for (let i = 0; i < 4; i++) {
        const node = document.createElement("section");
        node.className = "react-flow__node";
        node.innerHTML = '<div data-parameter-name="HMB_SEEDANCE_GALLERY" data-stack-row><div></div></div>';
        document.body.append(node);
        const target = node.firstElementChild.firstElementChild;
        const header = makeHeader(node);
        header.set(i === 1 ? "timed_out" : "queued", {action:"refresh_existing"});
        const gallery = mountGallery(target, props(value));
        nodes.push({node, header, target, gallery});
      }
      const close = ({node, header, gallery}) => { gallery.cleanup(); header.close(); node.remove(); };
      close(nodes.pop());
      await Promise.resolve();
      return [reads, nodes.map(({target}) => target.querySelector("[data-activity-phase]").textContent),
        nodes.every(({target}) => !!target.querySelector("[data-gallery-retrieve]"))];
    } finally {
      window.getComputedStyle = nativeStyle;
      for (const {node, header, gallery} of nodes) { gallery.cleanup(); header.close(); node.remove(); }
    }
  }), [[[0,false],[1,false],[2,false]], ["대기 중","응답 시간 초과","대기 중"], true]);
  const mainActivity = activity;
  const peerActivity = page.locator("#other [data-gallery-activity]");
  const retrieve = page.locator("main [data-gallery-retrieve]");
  assert.ok(await mainActivity.isHidden());
  assert.match(await peerActivity.textContent(), /업로드 중/);
  await setActivity("failed");
  const issueNote=async (model,model_issue,phase="failed") => page.evaluate(args => {
    Object.assign(value.activity,args);
    update({});
    const note=host.querySelector("[data-activity-note]");
    return [note.textContent,note.title,!note.hidden];
  },{model,model_issue,phase});
  const activation="운영 계정에서 Seedance 2.6을 활성화해야 합니다.";
  const provider404="공급자 오류 HTTP 404로 종료됐습니다. 모델 사용 권한을 확인하세요.";
  assert.deepEqual(await issueNote("Seedance 2.6","model_not_open"),[activation,activation,true]);
  assert.deepEqual(await issueNote("Seedance 2.6","provider_http_404"),[provider404,provider404,true]);
  for(const [model,issue,phase] of [["Seedance","model_not_open"],["Kling","provider_http_404"],
      ["Seedance 2.6","unknown"],["Seedance 2.6","model_not_open","running"]]) {
    assert.doesNotMatch((await issueNote(model,issue,phase))[0],/활성화|HTTP 404/);
  }
  await issueNote("Seedance 2.6","model_not_open");
  await page.evaluate(() => {
    shotHeader.set("failed", {action:"refresh_existing",save_failure:{kind:"permission_denied",winerror:5}});
    measurement.close();
  });
  assert.equal(await mainActivity.count(),1);
  assert.match(await mainActivity.textContent(), /저장 실패/);
  assert.match(await mainActivity.textContent(), /쓰기 권한.*Windows 오류 5/);
  assert.doesNotMatch(await mainActivity.textContent(),/활성화|HTTP 404/);
  assert.equal(await retrieve.textContent(), "기존 결과 저장 재시도");
  console.log("PASS Seedance 2.6 distinguishes account activation from provider HTTP 404 and preserves existing result recovery");
  const previewEchoes = await page.evaluate(async () => {
    const {hmbSeedanceSyncPreviewOverlay: sync} = await import("/widget.js?header");
    const node = document.querySelector("main");
    const header = shotHeader.el.querySelector(".hmb-seedance-shot");
    const initial = header.__hmbGalleryPreview;
    const counter = {preview:0, gallery:0};
    const events = new AbortController();
    node.addEventListener("hmb-gallery-preview", () => ++counter.preview, {signal:events.signal});
    node.addEventListener("hmb-gallery-change", () => ++counter.gallery, {signal:events.signal});
    const extra = {action:"refresh_existing",save_failure:{kind:"permission_denied",winerror:5}};
    for (let i = 0; i < 20; i++) shotHeader.set("failed", structuredClone(extra));
    const repeats = {...counter, retained:header.__hmbGalleryPreview === initial};
    const generation = {schema:"hmb-seedance-generation-preview", version:1,
      phase:"failed", job_id:"local-1", ...extra};
    const calls = [];
    const click = () => node.querySelector("[data-gallery-retrieve]").click();
    sync(shotHeader.el, {generation}, () => calls.push("superseded"));
    sync(shotHeader.el, {generation}, () => calls.push("latest"));
    click();
    sync(shotHeader.el, {generation, draft:{busy:true}}, () => calls.push("locked"));
    click();
    const locked = node.querySelector("[data-gallery-retrieve]").disabled;
    const beforeChanges = counter.preview;
    for (const patch of [{job_id:"local-2"}, {media_revision:1}]) {
      Object.assign(generation, patch);
      sync(shotHeader.el, {generation, draft:{busy:true}});
    }
    const identityChanges = counter.preview - beforeChanges;
    shotHeader.el.style.visibility = "hidden";
    shotHeader.set("failed", extra);
    const hidden = !node.querySelector("[data-gallery-retrieve]");
    shotHeader.el.style.removeProperty("visibility");
    shotHeader.set("failed", extra);
    events.abort();
    // The same carrier and identical recovery may move between live nodes.
    const other = document.querySelector("#other");
    const anchor = shotHeader.el.nextSibling;
    other.prepend(shotHeader.el);
    shotHeader.set("failed", extra);
    const moved = !node.querySelector("[data-gallery-retrieve]") && !!other.querySelector("[data-gallery-retrieve]");
    node.insertBefore(shotHeader.el, anchor);
    shotHeader.set("failed", extra);
    const restored = !other.querySelector("[data-gallery-retrieve]") && !!node.querySelector("[data-gallery-retrieve]");
    return {repeats, calls, locked, identityChanges, hidden, moved, restored};
  });
  console.log("Seedance gallery after 20 identical recovery updates", previewEchoes);
  assert.deepEqual(previewEchoes, {repeats:{preview:0, gallery:0, retained:true},
    calls:["latest"], locked:true, identityChanges:2, hidden:true, moved:true, restored:true});
  const reorder = await page.evaluate(async () => {
    const {hmbSeedanceSyncPreviewOverlay: sync} = await import("/widget.js?header");
    const node = document.querySelector("main"), anchor = shotHeader.el.nextSibling;
    const other = makeHeader(node);
    const extra = {action:"refresh_existing",save_failure:{kind:"permission_denied",winerror:5}};
    const generation = {schema:"hmb-seedance-generation-preview", version:1,
      phase:"failed", job_id:"local-1", ...extra};
    const calls = [], click = () => node.querySelector("[data-gallery-retrieve]").click();
    const publish = (item, name) => sync(item.el, {generation}, () => calls.push(name));
    publish(shotHeader, "A");
    publish(other, "B");
    click();
    let events = 0;
    const countEvent = () => events++;
    node.addEventListener("hmb-gallery-preview", countEvent);
    // Both headers stay visible. Even an echo from the outgoing owner must
    // rebind the button, while an intervening stale click stays blocked.
    node.insertBefore(shotHeader.el, other.el);
    click();
    publish(other, "B1");
    publish(shotHeader, "A1");
    click();
    node.insertBefore(other.el, shotHeader.el);
    publish(shotHeader, "A2");
    publish(other, "B2");
    click();
    node.removeEventListener("hmb-gallery-preview", countEvent);
    other.close();
    node.insertBefore(shotHeader.el, anchor);
    shotHeader.set("failed", extra);
    return {calls, events};
  });
  console.log("Seedance visible recovery header reorder", reorder);
  assert.deepEqual(reorder, {calls:["B","A1","B2"], events:2});
  assert.ok(await retrieve.evaluate(el => {
    const a = el.getBoundingClientRect(), b = el.closest("[data-gallery-activity]").getBoundingClientRect();
    return a.height >= 20 && a.top >= b.top && a.bottom <= b.bottom;
  }));
  await retrieve.evaluate(el => { el.click(); el.click(); });
  await page.waitForFunction(() => recoveries.length === 1);
  const [recovery] = await page.evaluate(() => recoveries);
  assert.deepEqual(Object.keys(recovery).sort(),["action","action_id","issued_at_ms","schema","version"]);
  assert.equal(recovery.action,"refresh_existing");
  assert.ok(await retrieve.isDisabled());
  assert.equal(await count(),0);
  await setActivity("running");
  assert.equal(await retrieve.count(),0);
  for (const [model,phase] of [["Kling","queued"],["BytePlus","running"]]) {
    await page.evaluate(({model,phase}) => {
      value.activity = {model,phase,mode:"Only",elapsed_seconds:0,started_at_ms:0};
      update({});
      shotHeader.set(phase,{action:"refresh_existing"});
    },{model,phase});
    assert.ok(await retrieve.isEnabled(),model + " restored job remains recoverable");
    await expand();
    assert.ok(await boardActivity.locator("[data-gallery-retrieve]").isEnabled());
    await closeBoard();
    assert.ok(await retrieve.isEnabled());
  }
  await page.evaluate(() => shotHeader.set("running"));
  await setActivity("timed_out");
  await page.evaluate(() => shotHeader.set("timed_out",{action:"refresh_existing"}));
  assert.equal(await retrieve.textContent(),"기존 작업 결과 확인");
  assert.ok(await retrieve.isEnabled());
  await page.locator("main [data-gallery-expand]").click();
  assert.ok(await board.locator("[data-gallery-retrieve]").isVisible());
  await retrieve.click();
  await page.waitForFunction(() => recoveries.length === 2);
  await page.keyboard.press("Escape");
  await setActivity(null);
  await page.evaluate(() => shotHeader.set("succeeded",{publication:{stage:"waiting",job_id:"local-1"}}));
  assert.match(await mainActivity.textContent(),/게시 재시도 대기 중/);
  assert.match(await peerActivity.textContent(),/업로드 중/);
  assert.equal(await retrieve.count(),0);
  await page.evaluate(() => shotHeader.set("succeeded",{publication:{stage:"failed",job_id:"other-job"}}));
  assert.ok(await mainActivity.isHidden());
  const removedSpacer = await page.evaluate(() => {
    peerGallery.cleanup();
    peerHeader.close();
    commandBridge.cleanup();
    // This synthetic wrapper was inserted in the flex stack by makeHeader's
    // fixture. Unmounting only its children leaves an extra 4px row gap.
    const bridge = document.querySelector('[data-parameter-name="HMB_SEEDANCE_REFRESH_COMMAND"]');
    const before = port.getBoundingClientRect().top, height = bridge.offsetHeight;
    const gap = parseFloat(getComputedStyle(bridge.parentElement).rowGap);
    bridge.remove();
    const shift = before - port.getBoundingClientRect().top;
    shotHeader.set("queued",{action:"refresh_existing"});
    return {height,gap,shift};
  });
  assert.deepEqual(removedSpacer,{height:0,gap:4,shift:4});
  await retrieve.click();
  await page.waitForFunction(() => document.querySelector("main [data-activity-note]").textContent.includes("기존 작업 확인 기능을 사용할 수 없습니다"));
  assert.ok(await mainActivity.locator("[data-activity-note]").isVisible());
  assert.equal(await page.evaluate(() => recoveries.length),2);
  await page.evaluate(() => shotHeader.close());
  await checkPort("header and synthetic command row removed");
  assert.ok(await mainActivity.isHidden());
  assert.equal(await page.locator("main video").count(),1);
  assert.equal(await page.locator("main video[src]").count(),0);
  assert.equal(await page.locator(".hmb-seedance-preview-overlay").count(),0);
  console.log("PASS gallery-only per-node recovery, save retry, Kling publication, mount order and cleanup");
  await setActivity("queued");
  assert.ok(await activity.isVisible());
  assert.match(await activity.locator("[data-activity-phase]").textContent(), /대기/);
  assert.match(await activity.locator("[data-activity-clock]").textContent(), /:3[5-9]|3[5-9]초/);
  assert.match(await activity.locator("[data-activity-shot]").textContent(), /e201_s003/);
  assert.match(await activity.locator("[data-activity-model]").textContent(), /Seedance.*Only/);
  assert.match(await localCount.textContent(), /로컬\s*0개/);
  assert.equal(await page.locator("[data-gallery-id]").count(), 0);
  await shot("queued");
  await setActivity("running", fixture.items);
  assert.match(await activity.locator("[data-activity-phase]").textContent(), /생성|렌더/);
  assert.match(await localCount.textContent(), /로컬\s*5개/);
  assert.equal(await page.locator("[data-gallery-id]").count(), 0, "Defer thumbnails until the first board open");
  assert.equal(await activity.locator("button,video").count(), 0);
  const inlineVideo = page.locator("#host > .hmb-video-gallery > [data-gallery-track] video");
  const fillsTrack = el => {
    const box = el.getBoundingClientRect(), track = el.closest("[data-gallery-track]").getBoundingClientRect();
    const row = document.querySelector("#row").getBoundingClientRect();
    return box.height > 140 && box.width > 500 && Math.abs(box.width-track.width)<1 && Math.abs(box.height-track.height)<1
      && box.top >= row.top && box.bottom <= row.bottom
      && document.querySelector("#output").getBoundingClientRect().bottom <= row.top
      && row.bottom <= document.querySelector("#status").getBoundingClientRect().top;
  };
  assert.ok(await activity.evaluate(fillsTrack));
  assert.ok(await inlineVideo.isHidden());
  assert.ok(await card(0).isHidden());
  assert.deepEqual(requests.filter(path => /\.(mp4|mov)$/.test(path)), []);
  await shot("running");
  const savedFrame = await page.evaluate(() => [document.querySelector("main").style.width, document.querySelector("#row").style.height]);
  for (const [width, height] of [[1044,675],[768,460],[680,400],[320,216],[940,216]]) {
    await page.evaluate(({width,height}) => {
      document.querySelector("main").style.width = width + "px";
      document.querySelector("#row").style.height = height + "px";
      Object.assign(value.activity, {phase:"running",model:"Kling",mode:"Shot",shot:"e802s800c011"});
      update({});
    },{width,height});
    await page.waitForFunction(height => host.getBoundingClientRect().height === height,height);
    const metrics = await activity.evaluate(el => {
      const rect = el.getBoundingClientRect(), rectOf = key => el.querySelector("[data-activity-"+key+"]").getBoundingClientRect();
      const title = rectOf("phase"), steps = rectOf("steps");
      return [steps.width / rect.width, (steps.bottom-title.top) / rect.height,
        title.top >= rect.top && steps.bottom <= rect.bottom && el.scrollWidth <= el.clientWidth + 1,
        title.height, rectOf("clock").height, rectOf("shot").height, rectOf("model").height,
        Math.abs(steps.left + steps.right - rect.left - rect.right),
        Math.abs(title.top + steps.bottom - rect.top - rect.bottom)];
    });
    assert.ok(metrics[0] >= .67 && metrics[0] <= .70 && metrics[1] >= .61 && metrics[1] <= .66
      && metrics[2] && metrics[7] < 2 && metrics[8] < 2, JSON.stringify({width,height,metrics}));
    if (width === 1044) assert.ok(metrics[3] <= 58 && Math.min(...metrics.slice(3,7)) > 24);
    await shot("activity-" + width);
    if (width === 768) {
      const saveProgress = async name => {
        if (process.env.HMB_GALLERY_TEST_SHOTS) await activity.screenshot({
          path:path.join(process.env.HMB_GALLERY_TEST_SHOTS, name+".png") });
      };
      await saveProgress("kling");
      await page.evaluate(() => {
        Object.assign(value.activity, {phase:"submitting",model:"Seedance",mode:"Draft 480p",shot:"e802s800c010"});
        update({});
      });
      assert.match(await activity.locator("[data-activity-phase]").textContent(), /접수 중/);
      assert.match(await activity.locator("[data-activity-model]").textContent(), /Seedance.*Draft 480p/);
      await saveProgress("seedance");
    }
  }
  await page.evaluate(([width,height]) => {
    document.querySelector("main").style.width = width;
    document.querySelector("#row").style.height = height;
  },savedFrame);
  await setActivity("submission_unknown");
  assert.match(await activity.locator("[data-activity-phase]").textContent(), /확인|미확정/);
  await setActivity("failed");
  assert.match(await activity.locator("[data-activity-phase]").textContent(), /실패|오류/);
  await page.evaluate(() => {
    window.shotHeader = makeHeader(document.querySelector("main"));
    shotHeader.set("failed", {guidance:"FN AI Broker did not respond."});
  });
  assert.match(await activity.locator("[data-activity-note]").textContent(), /서버 응답/);
  await page.evaluate(() => shotHeader.close());
  await setActivity(null, [{...fixture.items[0],video_url:"",reason:"로컬 영상 확인 중입니다."}]);
  const missing = page.locator("#host [data-gallery-missing]");
  assert.match(await missing.textContent(), /확인 중/);
  await setActivity(null, [{...fixture.items[0],video_url:"",reason:"File not found"}]);
  assert.match(await missing.textContent(), /원본 경로/);
  await setActivity(null, fixture.items);
  assert.ok(await activity.isHidden());
  assert.equal(await count(), 0);
  assert.match(await localCount.textContent(), /로컬\s*5개/);
  await ready();
  assert.equal(await page.locator("#host video").count(),1);
  assert.ok(await inlineVideo.isVisible());
  assert.ok(await inlineVideo.evaluate(v => v.controls && !v.draggable && v.paused && v.currentSrc.endsWith("/a.mp4?v=1")));
  await checkPort("first local video");
  if (process.env.HMB_GALLERY_TEST_SHOTS) {
    // Let Chromium finish painting the native controls over the first frame.
    await page.waitForFunction(() => player.readyState === HTMLMediaElement.HAVE_ENOUGH_DATA);
    await page.waitForTimeout(350);
    await page.screenshot({ path:path.join(process.env.HMB_GALLERY_TEST_SHOTS,"inline-port.png"),
      clip:{x:0,y:0,width:820,height:390} });
  }
  assert.ok(requests.includes("/external/a.mp4"));
  assert.ok(requests.filter(path => /\.(mp4|mov)$/.test(path)).every(path => path === "/external/a.mp4"));
  // Click the actual native play control in the initially visible result.
  await inlineVideo.click();
  await page.waitForFunction(() => !player.paused && player.currentTime > .05);
  await page.evaluate(() => {
    window.beforeEcho = player.currentTime;
    update({});
    window.shotHeader = makeHeader(document.querySelector("main"));
    shotHeader.set("succeeded",{publication:{stage:"waiting",job_id:"local-1"}});
  });
  assert.ok(await activity.isVisible() && await inlineVideo.isVisible());
  assert.ok(await page.evaluate(() => !player.paused && player.currentTime >= beforeEcho));
  await page.evaluate(() => shotHeader.close());
  await page.evaluate(() => {
    value.activity = {phase:"queued", model:"Seedance", saved_wait:true};
    update({});
  });
  assert.ok(await inlineVideo.isVisible());
  assert.match(await activity.locator("[data-activity-phase]").textContent(), /이전 작업/);
  for (const phase of ["submission_unknown", "cancelled_locally", "timed_out", "running"]) {
    await page.evaluate(phase => {
      value.activity = {phase, model:"Seedance", saved_wait:true, elapsed_seconds:105, started_at_ms:Date.now()-105000};
      update({});
    }, phase);
    assert.ok(await inlineVideo.isVisible());
    assert.match(await activity.locator("[data-activity-phase]").textContent(), /이전 (요청|작업)/);
    assert.equal(await activity.locator("[data-activity-clock]").textContent(), "");
    assert.match(await activity.locator("[data-activity-note]").textContent(), /편집할 수 있습니다/);
  }
  await setActivity("queued");
  assert.ok(await activity.evaluate(fillsTrack));
  assert.ok(await page.evaluate(() => player.paused && !player.hasAttribute("src")));
  await expand();
  assert.ok(await activity.evaluate(fillsTrack) && await boardActivity.isVisible() && await card(0).isVisible());
  await page.evaluate(() => {
    value.activity.model = "Seedance 2.6";
    value.items[2].model = "Seedance 2.6";
    update({});
  });
  assert.equal(await activity.locator("[data-activity-model]").textContent(), "Seedance 2.6 · Only");
  assert.equal(await boardActivity.locator("[data-activity-model]").textContent(), "Seedance 2.6 · Only");
  for (const [index, model] of ["Seedance", "Kling", "Seedance 2.6"].entries()) {
    assert.equal(await card(index).getAttribute("title"), model + " · " + fixture.items[index].label);
  }
  console.log("PASS Seedance 2.6 activity and mixed saved Seedance, Kling and Seedance 2.6 cards");
  await page.keyboard.press("Escape");
  assert.ok(await activity.evaluate(fillsTrack) && await inlineVideo.isHidden());
  await setActivity(null, [fixture.items[1],fixture.items[0],...fixture.items.slice(2)]);
  await ready();
  assert.ok(await page.evaluate(() => player.paused && player.currentSrc.endsWith("/b.mp4?v=1")));
  await setActivity(null, fixture.items);
  await ready();
  assert.ok(await page.evaluate(() => player.paused && player.currentSrc.endsWith("/a.mp4?v=1")));
  console.log("PASS full-size activity, one latest video, native play, echo continuity, publication and new output");
  for (const height of [400,650,216]) {
    await page.evaluate(height => { document.querySelector("#row").style.height = height + "px"; },height);
    await page.waitForFunction(height => host.getBoundingClientRect().height === height
      && host.querySelector(".hmb-video-gallery").getBoundingClientRect().height === height,height);
    assert.ok(await inlineVideo.evaluate(fillsTrack), "Inline player must fill " + height + "px row");
    await shot("player-" + height);
  }
  await page.setViewportSize({width:760,height:480});
  await page.evaluate(() => { player.pause(); player.currentTime = .65; });
  await ready();
  await expand();
  await ready();
  assert.ok(await viewer.isVisible() && await viewer.locator("video").isVisible());
  assert.equal(await page.locator("dialog[open]").count(),1);
  assert.equal(await page.locator("#host video[src]").count(),1);
  assert.ok(await page.evaluate(() => player.currentSrc.endsWith("/a.mp4?v=1") && player.controls));
  assert.ok(await board.locator("[data-gallery-idle]").isVisible(), "Idle activity must reserve the upper left slot");
  assert.equal(await rail.locator("[data-gallery-id]").count(), 5);
  assert.equal(await rail.locator("video,[data-gallery-remove],[data-gallery-preview],[data-gallery-star]").count(), 0);
  await page.waitForFunction(() => document.querySelector("[data-gallery-open] img").naturalWidth > 0);
  await page.evaluate(() => {
    window.inlineRail = host.querySelector("[data-gallery-rail]");
    window.inlineCards = [...inlineRail.children];
    window.boardDialog = host.querySelector("dialog[data-gallery-board]");
  });
  assert.deepEqual(await page.evaluate(() => {
    const observer = new MutationObserver(() => {});
    observer.observe(inlineRail,{subtree:true,attributes:true,childList:true,characterData:true});
    for (let n=0; n<10; n++) update({});
    const repeated = observer.takeRecords().length;
    const saved = value.items[0].label;
    value.items[0].label = "새 이름";
    update({});
    const renamed = inlineCards[0].querySelector("button").getAttribute("aria-label").includes("새 이름");
    value.items[0].label = saved;
    update({});
    observer.disconnect();
    return {repeated,renamed};
  }), {repeated:0,renamed:true});
  console.log("PASS deferred thumbnails, no rail mutations for repeated snapshots, fresh labels on changed rows");
  const checkBoard = async () => {
    const metrics = await board.evaluate(dialog => {
      const box = selector => dialog.querySelector(selector).getBoundingClientRect();
      const left = box("[data-gallery-rail]"), right = box("[data-gallery-viewer]");
      const activity = box(dialog.querySelector("[data-gallery-activity]").hidden ? "[data-gallery-idle]" : "[data-gallery-activity]");
      const frame = box("video");
      const [a,b,c] = [...dialog.querySelectorAll("[data-gallery-id]")].map(el => el.getBoundingClientRect());
      const del = box("[data-gallery-viewer] [data-gallery-remove]"), report = box("[data-gallery-preview]");
      const bounds = dialog.getBoundingClientRect();
      const inside = r => r.left >= bounds.left && r.top >= bounds.top && r.right <= bounds.right && r.bottom <= bounds.bottom;
      const action = selector => {
        const el = dialog.querySelector(selector), style = getComputedStyle(el);
        const opacity = Number(style.opacity), color = style.backgroundColor;
        return opacity > 0 && (opacity < 1 || color.startsWith("rgba("));
      };
      return {
        twoColumns: Math.abs(a.top-b.top)<1 && a.right <= b.left && Math.abs(a.left-c.left)<1 && c.top >= a.bottom,
        fixedLeft: activity.bottom <= left.top + 1 && Math.abs(activity.left-left.left)<4 && activity.right <= right.left + 1,
        wideRight: right.left >= left.right - 1 && right.width > left.width && right.height > left.height
          && frame.width >= right.width*.85 && frame.height > 0 && inside(frame),
        controls: del.width >= 20 && report.width >= 20 && del.right < report.left
          && Math.abs(del.top-report.top)<4 && Math.abs(del.left-frame.left)<45 && Math.abs(report.right-frame.right)<45
          && Math.abs(del.top-frame.top)<45 && inside(del) && inside(report),
        translucent: action("[data-gallery-viewer] [data-gallery-remove]") && action("[data-gallery-preview]"),
        clearCenter: document.elementFromPoint(frame.left+frame.width/2,frame.top+frame.height/2) === player,
        fits: [activity,left,right].every(inside) && dialog.scrollWidth <= dialog.clientWidth + 1,
        font: ["[data-activity-phase]","[data-gallery-id] small","[data-gallery-sequence]"].every(selector => {
          const style = getComputedStyle(dialog.querySelector(selector));
          return style.fontFamily.startsWith('"HMB Hangul UI"') && style.fontWeight === "400";
        }),
      };
    });
    assert.ok(Object.values(metrics).every(Boolean), JSON.stringify({viewport:page.viewportSize(),metrics}));
  };
  // The initial board stays centered on the working viewport until the
  // operator drags a handle. Check the compact fallback and the reported
  // wide display as well as resizing an already-open board.
  const checkInitialBoard = async (width,height) => {
    const rect = await board.boundingBox(), viewport = page.viewportSize();
    const centered = Math.abs(rect.x * 2 + rect.width - viewport.width) < 2
      && Math.abs(rect.y * 2 + rect.height - viewport.height) < 2;
    assert.ok(centered && Math.abs(rect.width-width) < 1 && Math.abs(rect.height-height) < 1,
      JSON.stringify({viewport,rect,width,height}));
  };
  await checkInitialBoard(640,400);
  await shot("compact-board");
  await checkBoard();
  assert.equal(await count(),0);
  assert.ok((await board.boundingBox()).height > geometry.row);
  // Populate enough real thumbnail elements to exercise vertical scrolling
  // without adding players, even on a tall screen.
  const many = [...fixture.items, ...Array.from({length:15}, (_,i) => ({
    ...fixture.items[1],id:(i+1).toString(16).padStart(32,"0"),label:"e202s0"+(i+10)+"c001__",
  }))];
  await setActivity("running", many);
  const checkScroll = async () => {
    const fixed = await boardActivity.boundingBox(), display = await viewer.boundingBox();
    await rail.evaluate(el => { el.scrollTop = el.scrollHeight; });
    await page.waitForFunction(() => inlineRail.scrollTop > 0);
    assert.deepEqual(await boardActivity.boundingBox(), fixed);
    assert.deepEqual(await viewer.boundingBox(), display);
    assert.ok(await rail.evaluate(el => Math.abs(el.scrollHeight - el.scrollTop - el.clientHeight) <= 1
      && el.scrollWidth <= el.clientWidth + 1));
    await rail.evaluate(el => { el.scrollTop = 0; });
  };
  await checkScroll();
  await shot("compact-running");
  await closeBoard();
  assert.ok(await page.evaluate(() => inlineCards.every((card,i) => inlineRail.children[i] === card)));
  assert.ok(await activity.evaluate(fillsTrack));
  assert.equal(await page.locator("#host video[src]").count(), 0);
  await page.setViewportSize({width:1280,height:920});
  await expand();
  await ready();
  await checkInitialBoard(710,598);
  await page.setViewportSize({width:3773,height:2036});
  await checkInitialBoard(2094,1323);
  await checkBoard();
  await shot("centered-board");
  await page.setViewportSize({width:1280,height:920});
  await checkInitialBoard(710,598);
  console.log("PASS centered default gallery at compact, desktop and wide sizes, including live viewport resize");
  await checkBoard();
  await checkScroll();
  await shot("expanded-running");
  await setActivity(null,fixture.items);
  await open(3);
  await ready();
  assert.equal(await star.getAttribute("aria-pressed"),"true");
  assert.ok(await star.isDisabled() && await remove.isEnabled());
  await open(4);
  assert.ok(await star.isDisabled() && await remove.isEnabled());
  assert.match(await missing.textContent(), /원본 없음/);
  await shot("expanded-unavailable");
  await open(0);
  await ready();
  await page.evaluate(() => {
    document.documentElement.dataset.theme = "dark";
    player.pause();
  });
  await checkBoard();
  assert.equal(await count(),0);
  assert.ok(await star.isEnabled() && await remove.isEnabled());
  await shot("board");
  console.log("PASS one expanded board, actual HMB font, fixed progress, two-column scroll and viewer-only actions");

  // A locator click can auto-scroll a clipped parent. A real pointer hit near
  // the lower edge must open the intended local card without any such rescue.
  await page.evaluate(() => { host.querySelector("[data-gallery-rail]").scrollLeft = 0; });
  // The board's ResizeObserver reflows its rows after the viewport changes.
  // A stale lower edge can land on the intentionally undecodable third card.
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const point = await page.waitForFunction(() => {
    const target = host.querySelector("[data-gallery-rail] [data-gallery-open]");
    const rect = target.getBoundingClientRect();
    const x = rect.left + rect.width/2, y = rect.bottom - 8;
    return target.contains(document.elementFromPoint(x, y)) && { x, y };
  });
  const play = await point.jsonValue();
  await point.dispose();
  await page.mouse.click(play.x, play.y);
  assert.ok(await viewer.isVisible());
  assert.equal(await page.evaluate(() => player.getAttribute("src")), fixture.items[0].video_url,
    "The resized board must open the first card from its lower edge");
  await ready();
  await page.waitForFunction(() => !player.paused && player.currentTime > 0.05);
  // LUT usage changes only the action on this card, even mid-playback.
  const lutHint = "Color LUT 편집에 사용 중인 영상입니다.";
  await page.evaluate(() => {
    window.beforeLut = player.currentTime;
    value.items[0].lut_in_use = true;
    update({});
  });
  assert.ok(await remove.isDisabled() && await star.isEnabled());
  assert.equal(await remove.getAttribute("title"), lutHint);
  assert.match(await remove.getAttribute("aria-label"), /삭제 불가.*Color LUT/);
  await remove.evaluate(button => { button.disabled = false; button.click(); });
  assert.equal(await count(), 0, "Even a stale enabled control must not dispatch a protected remove");
  await page.evaluate(() => { delete value.items[0].lut_in_use; update({}); });
  assert.ok(await remove.isEnabled());
  assert.equal(await remove.getAttribute("title"), "목록에서 삭제 (원본 보존)");
  assert.ok(await page.evaluate(() => !player.paused && player.currentTime >= beforeLut
    && host.querySelector("video") === player && player.currentSrc.endsWith("/a.mp4?v=1")));
  await page.evaluate(() => { window.beforeNew = player.currentTime; });
  await setActivity("saving", [many[6],...fixture.items]);
  assert.ok(await page.evaluate(() => !player.paused && player.currentTime >= beforeNew
    && player.currentSrc.endsWith("/a.mp4?v=1") && host.querySelector("video") === player));
  assert.equal(await card(1).getAttribute("aria-current"),"true");
  assert.equal(await count(),0);
  await shot("new-result-playing");
  await open(2);
  await page.waitForFunction(() => player.currentSrc.endsWith("/b.mp4?v=1") && !player.paused && player.currentTime > 0);
  await setActivity(null,fixture.items);
  await open(0);
  await ready();
  // Visit both clips well past frame one. A single click on the label, a
  // click on the image, and fast keyboard navigation must not seek back.
  await page.evaluate(() => { player.currentTime = 2; });
  await ready();
  await card(1).locator("small").click();
  assert.equal(await card(1).getAttribute("aria-current"), "true");
  await page.waitForFunction(() => player.currentSrc.endsWith("/b.mp4?v=1") && !player.paused && player.readyState >= 2);
  await page.evaluate(() => { player.currentTime = 2; });
  await ready();
  await page.evaluate(() => {
    window.clipStarts = [];
    player.addEventListener("playing", () => clipStarts.push([player.currentSrc, player.currentTime]));
  });
  await open(0);
  await page.waitForFunction(() => clipStarts.some(([url]) => url.endsWith("/a.mp4?v=1")));
  assert.ok(await page.evaluate(() => clipStarts.at(-1)[1] < .5));
  await page.keyboard.press("ArrowRight");
  await page.waitForFunction(() => clipStarts.some(([url]) => url.endsWith("/b.mp4?v=1")));
  assert.ok(await page.evaluate(() => clipStarts.at(-1)[1] < .5));
  await page.evaluate(() => {
    const buttons = boardDialog.querySelectorAll("[data-gallery-open]");
    for (const index of [0,1,0,1,0]) buttons[index].click();
  });
  await page.waitForFunction(() => player.currentSrc.endsWith("/a.mp4?v=1")
    && !player.paused && player.readyState >= 2 && !player.error);
  assert.ok(await page.evaluate(() => player.currentTime < .5 && host.querySelector("video") === player));
  console.log("PASS single caption click, fresh playback on clip switch, fast A-B-A with a single decoder");
  await page.evaluate(() => { player.pause(); player.currentTime = 1.25; });
  await ready();
  await viewer.locator('[data-gallery-nav="1"]').click();
  await ready();
  assert.ok(await page.evaluate(() => player.paused && player.currentSrc.endsWith("/b.mp4?v=1")));
  await viewer.locator('[data-gallery-nav="-1"]').click();
  await ready();
  assert.ok(await page.evaluate(() => player.paused && Math.abs(player.currentTime - 1.25) < 0.02));
  await page.evaluate(() => {
    window.shotHeader = makeHeader(document.querySelector("main"));
    shotHeader.set("succeeded",{publication:{stage:"failed",job_id:"local-1"}});
  });
  assert.match(await mainActivity.textContent(), /영상 게시 실패.*로컬 저장 완료/s);
  await setActivity("running");
  assert.match(await mainActivity.locator("[data-activity-phase]").textContent(), /생성|렌더/);
  await page.evaluate(() => shotHeader.close());
  await setActivity(null);
  await page.evaluate(() => update({}));
  assert.ok(await page.evaluate(() => host.querySelector("video") === player && player.currentTime === 1.25));
  await shot("viewer");
  await page.keyboard.press("Escape");
  assert.equal(await viewer.isVisible(), false);
  assert.ok(await board.isHidden() && await inlineVideo.isVisible());
  await ready();
  // Board history and inline playback retain independent seek positions.
  assert.ok(await page.evaluate(() => player.paused && player.currentSrc.endsWith("/a.mp4?v=1")
    && Math.abs(player.currentTime - .65) < .02));
  assert.equal(await count(), 0);
  console.log("PASS single player, new-result isolation, navigation, paused seek, inline return");

  // A saved layout can allot only 40px, or leave only a visibility:hidden
  // measurement copy. The same node's header shortcut must work in both.
  await page.evaluate(() => { document.querySelector("#row").style.height = "40px"; });
  assert.ok(await page.evaluate(() => player.getBoundingClientRect().bottom >
    document.querySelector("#row").getBoundingClientRect().bottom));
  await setActivity("running");
  assert.match(await jump.textContent(), /생성.*영상 5개/);
  // The player and its measurement copy can send duplicate updates in one turn.
  assert.equal(await page.evaluate(async () => {
    const node = document.querySelector("#generator-header").closest(".react-flow__node");
    const original = node.querySelectorAll;
    let scans = 0;
    node.querySelectorAll = function (selector) {
      if (selector === ".hmb-video-gallery") scans++;
      return original.call(this, selector);
    };
    try {
      for (let i = 0; i < 4; i++) node.dispatchEvent(new Event("hmb-gallery-change"));
      await Promise.resolve();
      return scans;
    } finally {
      delete node.querySelectorAll;
    }
  }), 1);
  await jump.click();
  assert.ok(await page.evaluate(() => boardDialog.open && boardDialog.contains(inlineRail)));
  assert.ok(await board.locator("[data-gallery-activity]").isVisible());
  await shot("compressed-row-board");
  await page.keyboard.press("Escape");
  assert.ok(await board.isHidden());
  await page.evaluate(() => {
    document.querySelector("#row").style.visibility = "hidden";
    document.querySelector("#row").style.pointerEvents = "none";
  });
  await jump.click();
  assert.ok(await board.isVisible());
  assert.equal(await board.locator("[data-gallery-id]").count(), 5);
  await board.locator("[data-gallery-open]").first().click();
  await ready();
  assert.ok(await viewer.isVisible());
  assert.ok(await page.evaluate(() => {
    player.pause();
    return player.currentSrc.endsWith("/a.mp4?v=1") && player.currentTime >= 1.23
      && host.querySelector("video") === player;
  }));
  await closeBoard();
  await page.evaluate(height => {
    const row = document.querySelector("#row");
    row.style.removeProperty("visibility");
    row.style.removeProperty("pointer-events");
    row.style.height = height + "px";
  }, geometry.row);
  await setActivity(null);
  assert.ok(await board.isHidden());
  assert.equal(await page.locator("[data-gallery-id]").count(), 5);
  assert.equal(await page.locator("#native").getAttribute("data-raw-video-value"), "original");
  assert.equal(await count(), 0);
  console.log("PASS full gallery, compressed/hidden row shortcut, same local video and saved seek without preflight");

  // Native pointer drags must escape the board before the drop, and
  // they must use the live canvas transform, without publishing a URL or path.
  await page.evaluate(() => {
    window.tickets = [];
    window.cancelled = [];
    window.__hmbBeginImageCanvasDrop = canvas => {
      if (canvas !== document.querySelector(".react-flow")) throw Error("wrong canvas");
      const ticket = "hmb-image-canvas-drop-" + String(tickets.length + 1).padStart(32, "0");
      tickets.push(ticket);
      return ticket;
    };
    window.__hmbCancelImageCanvasDrop = t => cancelled.push(t);
    document.addEventListener("drop", e => { window.dropTypes = Array.from(e.dataTransfer.types); }, true);
    document.querySelector(".react-flow__viewport").style.transform = "translate(40px, 20px) scale(.75)";
  });
  const video = viewer.locator("video");
  assert.equal(await viewer.locator("[data-gallery-frame]").count(), 0);
  const beginDrag = async (target = video, drift = 0) => {
    const box = await target.boundingBox();
    const x = box.x + box.width/2, y = box.y + box.height/2;
    await page.mouse.move(x, y);
    await page.mouse.down();
    if (drift) {
      await page.mouse.move(x + drift, y);
      assert.equal(await page.locator("[data-hmb-frame-ghost]").count(), drift >= 5 ? 1 : 0);
    }
    await page.mouse.move(x + 24, y);
    assert.ok(await page.evaluate(() => !boardDialog.open && player.paused
      && document.querySelectorAll("[data-hmb-frame-ghost]").length === 1),
      "The first deliberate motion must start a drag without a hold or a second move");
  };
  const dropAt = async (x, y) => {
    await page.mouse.move(x, y, {steps:5});
    await page.mouse.up();
  };
  await page.locator("main [data-gallery-expand]").click();
  await open(0);
  await ready();
  await page.waitForFunction(() => !player.paused && !player.draggable);
  await page.evaluate(() => player.addEventListener("pause", () => { window.firstPause = true; }, {once:true}));
  await video.click();
  await page.waitForFunction(() => window.firstPause && player.paused);
  const controls = await video.boundingBox();
  const centerX = controls.x + controls.width / 2, centerY = controls.y + controls.height / 2;
  await page.evaluate(() => {
    window.frameTransitions = [];
    for (const name of ["play", "pause", "dragstart"]) player.addEventListener(name, () => frameTransitions.push(name));
    window.frameObserver = new MutationObserver(changes => {
      for (const change of changes) frameTransitions.push(change.attributeName);
    });
    frameObserver.observe(boardDialog, {attributes:true,attributeFilter:["open","data-frame-dragging"]});
  });
  await page.mouse.move(centerX,centerY);
  await page.mouse.down();
  await page.mouse.move(centerX+2,centerY+1);
  await page.mouse.up();
  await page.waitForFunction(() => !player.paused);
  await video.click();
  await page.waitForFunction(() => player.paused && frameTransitions.includes("pause"));
  assert.deepEqual(await page.evaluate(() => frameTransitions), ["play","pause"]);
  await page.mouse.move(centerX,centerY);
  await page.mouse.down();
  await page.waitForTimeout(250);
  assert.equal(await page.locator("[data-hmb-frame-ghost]").count(), 0);
  await page.mouse.up();
  assert.ok(await page.evaluate(() => player.paused && !player.draggable && !tickets.length && !document.fullscreenElement));
  assert.deepEqual(await page.evaluate(() => { frameObserver.disconnect(); return frameTransitions; }), ["play","pause"]);
  console.log("PASS native play/pause, no modal flicker and stationary hold without drag");
  const scrubY = controls.y + controls.height - 16;
  await page.mouse.move(controls.x + controls.width * 0.25, scrubY);
  await page.mouse.down();
  await page.waitForTimeout(400);
  assert.equal(await page.locator("[data-hmb-frame-ghost]").count(), 0);
  await page.mouse.move(controls.x + controls.width * 0.75, scrubY, {steps:8});
  await page.mouse.up();
  await ready();
  assert.ok(await page.evaluate(() => player.paused && player.currentTime > player.duration / 2
    && !tickets.length && boardDialog.open && boardDialog.contains(player)),
    "Player clicks and timeline scrubbing must not start a frame drag");
  await page.evaluate(() => { player.pause(); player.currentTime = 1.25; });
  await ready();
  await beginDrag(video, 5);
  await page.keyboard.press("Escape");
  await page.mouse.up();
  await page.waitForFunction(() => boardDialog.open && !document.querySelector("[data-hmb-frame-ghost]"));
  assert.equal(await count(), 0);
  await beginDrag();
  await dropAt(100, 450);
  await page.waitForFunction(() => boardDialog.open && boardDialog.contains(player));
  assert.ok(await page.evaluate(() => player.paused && player.currentTime === 1.25 && !tickets.length));
  assert.equal(await count(), 0);
  // Fragmented MP4 with B-frames can include an initial time offset.
  const durationUs = await page.evaluate(() => Math.round(player.duration * 1000000));
  await beginDrag();
  await dropAt(940, 620);
  assert.equal(await count(), 1);
  const dragCommand = await command();
  assert.deepEqual(dragCommand, {schema:"hmb-seedance-gallery-action-v1", action:"frame_to_loader",
    id:fixture.items[0].id, runtime_id:runtime, request_id:dragCommand.request_id,
    time_us:1250000, duration_us:durationUs, paused:true, x:1200, y:800,
    drop_selection:"hmb-image-canvas-drop-"+"1".padStart(32,"0")});
  assert.equal(await page.evaluate(() => window.dropTypes), undefined, "Frame drag must not export a browser drag payload");
  assert.equal(await page.locator("[data-hmb-frame-ghost]").count(),0);
  await ready();
  assert.ok(await page.evaluate(() => !boardDialog.open && player.paused && !player.draggable
    && player.closest("[data-gallery-track]") && Math.abs(player.currentTime - 1.25) < .02));
  const longMessage = "현재 프레임을 이미지 로더에 담았습니다. ".repeat(16).trim();
  await accept({ ...dragCommand, status:"ok", message:longMessage });
  const banner = inlineHeader.locator("[role=status]");
  assert.equal(await banner.textContent(),longMessage);
  const originalWidth = await page.locator("main").evaluate(el => el.style.width);
  for (const width of ["320px","360px","460px",originalWidth]) {
    await page.evaluate(width => {
      document.querySelector("main").style.width = width;
      drawCable();
    },width);
    await checkPort("long status at "+width);
    assert.ok(await banner.evaluate(el => el.scrollWidth > el.clientWidth && el.title === el.textContent));
  }
  console.log("PASS latest output bar order, zoom-independent socket spacing, native hidden label and long Korean status at narrow widths");
  assert.deepEqual(await page.evaluate(() => cancelled), []);
  await open(1);
  await ready();
  await page.waitForFunction(() => !player.paused && player.currentTime > 0.05);
  await beginDrag();
  assert.ok(await page.evaluate(() => player.paused && player.currentTime > 0));
  const pausedTime = await page.evaluate(() => Math.round(player.currentTime*1000000));
  await dropAt(940, 620);
  assert.equal(await count(), 2);
  const secondDrag = await command();
  assert.equal(secondDrag.action, "frame_to_loader");
  assert.equal(secondDrag.id, fixture.items[1].id);
  assert.equal(secondDrag.time_us, pausedTime);
  await accept({ ...secondDrag, status:"error", message:"Video not ready" });
  assert.match(await page.locator("main header [role=status]").textContent(),/이미지 로더/);
  assert.deepEqual(await page.evaluate(() => cancelled), [secondDrag.drop_selection]);
  await open(0);
  await ready();
  await page.evaluate(() => { player.pause(); player.currentTime = 0.5; });
  await ready();
  await beginDrag();
  await page.evaluate(() => { player.currentTime = 1.5; });
  await ready();
  await dropAt(940, 620);
  assert.ok(await viewer.isVisible());
  assert.equal(await count(), 2, "Changing the frame invalidates the old drag");
  assert.equal(await page.evaluate(() => tickets.length), 2);
  await closeBoard();
  await ready();
  assert.ok(await inlineVideo.isVisible());
  await page.evaluate(() => { player.pause(); player.currentTime = 0.5; });
  await ready();
  await inlineVideo.click();
  await page.waitForFunction(() => !player.paused && player.currentTime > 1.1);
  await inlineVideo.click();
  await page.waitForFunction(() => player.paused);
  assert.ok(await page.evaluate(() => !player.draggable && !boardDialog.open && player.controls
    && tickets.length === 2 && calls.length === 2 && !document.fullscreenElement));
  await page.evaluate(() => { player.currentTime = 1.75; });
  await ready();
  await beginDrag(inlineVideo);
  await dropAt(940,620);
  assert.equal(await count(),3);
  const inlineDrag = await command();
  assert.deepEqual(inlineDrag,{ ...dragCommand, request_id:inlineDrag.request_id, time_us:1750000,
    drop_selection:"hmb-image-canvas-drop-"+"3".padStart(32,"0") });
  assert.notEqual(inlineDrag.request_id,dragCommand.request_id);
  assert.ok(await page.evaluate(() => player.readyState >= 2 && player.paused &&
    !player.draggable && Math.abs(player.currentTime-1.75)<.02), "Inline drops must never clear the player");
  await accept({...inlineDrag,status:"ok",message:"생성 완료"});
  await ready();
  assert.ok(await page.evaluate(() => !boardDialog.open && player.paused && !player.draggable
    && tickets.length === 3 && calls.length === 3 && Math.abs(player.currentTime - 1.75) < .02));
  console.log("PASS inline play/pause and single exact frame drop without a hold");
  await page.evaluate(async () => { player.currentTime = player.duration - .1; await player.play(); });
  await page.waitForFunction(() => player.ended);
  await beginDrag(inlineVideo, 3);
  await dropAt(940,620);
  assert.equal(await count(),4);
  const endDrag = await command();
  assert.equal(endDrag.time_us, endDrag.duration_us);
  await accept({...endDrag,status:"ok",message:"생성 완료"});
  console.log("PASS dragging the final visible frame after playback ends");
  await page.evaluate(() => {
    calls.length = 0;
    document.querySelector(".react-flow__viewport").style.removeProperty("transform");
    host.querySelector("[data-gallery-rail]").scrollTop = 0;
  });
  console.log("PASS direct playing and paused video drags, native click and seek, single board, cancel, zoom, one ticket, failure cleanup");

  await open(0);
  await ready();
  const sequence = viewer.locator("[data-gallery-sequence]");
  assert.equal(await sequence.getAttribute("aria-pressed"), "false");
  await sequence.click();
  assert.equal(await sequence.getAttribute("aria-pressed"), "true");
  await page.evaluate(async () => {
    player.currentTime = player.duration - 0.25;
    await player.play();
  });
  await page.waitForFunction(() => player.currentSrc.endsWith("/b.mp4?v=1") && !player.paused && player.currentTime > 0);
  await sequence.click();
  assert.equal(await sequence.getAttribute("aria-pressed"), "false");
  await page.evaluate(() => { player.currentTime = player.duration - 0.25; });
  await page.waitForFunction(() => player.ended && player.currentSrc.endsWith("/b.mp4?v=1"));
  await closeBoard();
  assert.equal(await count(), 0);
  console.log("PASS sequential playback advances on real media end without changing output or sending commands");

  await page.evaluate(() => {
    window.originalTimeout = window.setTimeout;
    window.setTimeout = (fn, ms, ...args) => {
      if (ms === 30000) window.delayed = fn;
      if (ms === 90000) window.overdue = fn;
      return originalTimeout(fn, ms, ...args);
    };
  });
  await open(0);
  await ready();
  await star.click();
  const preview = await command();
  assert.match(preview.request_id, /^[0-9a-f]{32}$/);
  assert.deepEqual(preview, { schema: "hmb-seedance-gallery-action-v1", action: "preview_report",
    id: fixture.items[0].id, runtime_id: runtime, request_id: preview.request_id });
  const receipt = { request_id: preview.request_id, id: preview.id, status: "confirm",
    message: "e201_s000 · 보고 담당자 확인\n제출 기록은 유지됩니다.", confirmation_id: confirm };
  await page.evaluate(cmd => controller.update(props(cmd)), preview);
  await accept({ ...receipt, request_id: "0".repeat(32) });
  await accept({ ...receipt, id: fixture.items[1].id });
  assert.equal(await report.locator("[data-gallery-submit]").isVisible(), false);
  await page.evaluate(() => delayed());
  assert.match(await report.locator("p").textContent(), /지연/);
  assert.equal(await count(), 1);
  await accept(receipt);
  assert.equal(await report.locator("p").textContent(), receipt.message);
  await shot("confirm");
  await report.locator("[data-gallery-submit]").evaluate(button => { button.click(); button.click(); });
  const submitted = await command();
  assert.equal(await count(), 2);
  assert.notEqual(submitted.request_id, preview.request_id);
  assert.deepEqual(submitted, { ...preview, request_id: submitted.request_id, action: "submit_report", confirmation_id: confirm });
  await page.evaluate(() => delayed());
  assert.match(await report.locator("p").textContent(), /지연/);
  assert.equal(await count(), 2);
  await page.evaluate(() => { overdue(); window.setTimeout = originalTimeout; });
  assert.match(await report.locator("p").textContent(), /응답을 확인하지 못/);
  await page.evaluate(() => {
    value.items[0].reported = true;
    update({ ...last(), status: "ok", message: "보고 완료" });
  });
  assert.equal(await report.locator("p").textContent(), "보고 완료");
  await report.locator("[data-gallery-close]").click();
  assert.ok(await star.isDisabled());
  await open(1);
  await ready();
  await star.click();
  const closed = await command();
  await page.keyboard.press("Escape");
  assert.equal(await report.isVisible(), false);
  assert.equal(await count(), 3);
  console.log("PASS late preview and submission receipts, exactly one explicit report, stale receipts ignored");

  // Decode fails while another card's preview request still owns the queue.
  await open(2);
  await page.waitForFunction(() => !!player.error);
  assert.equal(await count(), 3);
  await accept({ ...receipt, request_id: closed.request_id, id: closed.id });
  assert.equal(await report.isVisible(), false);
  assert.match(await missing.textContent(), /재생할 수 없습니다/);
  assert.ok(await star.isDisabled());
  assert.ok(await remove.isEnabled());
  assert.equal(await card(2).getAttribute("data-unavailable"), "");
  assert.equal(await count(), 3);
  await closeBoard();
  // Reopening an unsupported original retries its own URL only, including
  // under a render lock. There is no fallback transcode or replacement.
  await page.evaluate(() => update({}, true));
  await open(2);
  await page.waitForFunction(() => !!player.error);
  assert.equal(await count(), 3);
  assert.equal(await page.evaluate(() => player.currentSrc), fixture.items[2].video_url);
  await page.evaluate(() => controller.update(props(structuredClone(value))));
  await viewer.locator('[data-gallery-nav="-1"]').click();
  await ready();
  await page.evaluate(origin => {
    value.items[2].video_url = origin+"/external/c.mp4?v=2";
    update({});
  }, origin);
  assert.ok(await page.evaluate(() => player.currentSrc.endsWith("/b.mp4?v=1")));
  await viewer.locator('[data-gallery-nav="1"]').click();
  await ready();
  assert.ok(await page.evaluate(() => player.currentSrc.endsWith("/c.mp4?v=2")));
  assert.equal(await count(), 3);
  await closeBoard();
  await open(4);
  assert.equal(await page.locator("#host video[src]").count(), 0);
  assert.equal(await missing.textContent(), "원본 없음");
  await remove.click();
  const deleted = await command();
  assert.equal(deleted.action, "remove");
  assert.equal(deleted.id, fixture.items[4].id);
  await page.evaluate(() => {
    value.items.pop();
    update({ ...last(), status: "ok", message: "목록에서 삭제했습니다." });
  });
  assert.equal(await rail.locator("[data-gallery-id]").count(), 4);
  await closeBoard();
  assert.equal(await page.locator("#native").getAttribute("data-raw-video-value"), "original");
  console.log("PASS original player only after decode error, manual retry, render lock, navigation, removal");

  await page.evaluate(origin => {
    window.savedUrl = value.items[1].video_url;
    window.originalEvents = [];
    player.addEventListener("loadeddata", () => {
      if (player.currentSrc.endsWith("/original.mov")) window.movStart = [player.duration, player.currentTime, player.seeking];
    });
    for (const event of ["seeking", "play"]) player.addEventListener(event, () => {
      if (player.currentSrc.endsWith("/original.mov")) originalEvents.push([event, player.currentTime, player.paused]);
    });
    value.items[1].video_url = origin+"/external/original.mov";
    update({});
  },origin);
  await open(1);
  await page.waitForFunction(() => player.currentSrc.endsWith("/original.mov") && !player.paused && player.currentTime > .08);
  const events = await page.evaluate(() => originalEvents);
  assert.deepEqual(events.map(e => e[0]), ["seeking","seeking","play"],JSON.stringify([events,await page.evaluate(() => window.movStart)]));
  assert.ok(events[0][1] > 0 && events[0][2] && events[1][1] === 0 && events[1][2] && events[2][1] < .1);
  await page.evaluate(() => {
    const buttons = boardDialog.querySelectorAll("[data-gallery-open]");
    for (const i of [0,1,0]) buttons[i].click();
  });
  await page.waitForFunction(() => player.currentSrc.endsWith("/a.mp4?v=1") && !player.paused && player.currentTime > .08);
  assert.equal(await viewer.locator("[data-first-frame]").count(), 0);
  assert.equal(await count(), 4);
  await closeBoard();
  await page.evaluate(() => { value.items[1].video_url = savedUrl; update({}); });
  console.log("PASS MOV cold start seeks while paused and plays the original from zero, rapid selection cancels previous load");

  await page.setViewportSize({width:760,height:480});
  await page.evaluate(() => {
    headerHandle.update({ ...headerProps, disabled:true });
    update({}, true);
    inlineRail.scrollTop = 0;
  });
  assert.ok(await jump.isHidden());
  await expand();
  assert.ok(await board.isVisible());
  assert.ok(await star.isDisabled());
  assert.ok(await remove.isDisabled());
  await open(1);
  await ready();
  assert.ok(await star.isDisabled());
  assert.ok(await remove.isDisabled());
  assert.equal(await viewer.locator("video").evaluate(video => video.draggable), false);
  assert.ok(await report.locator("[data-gallery-submit]").isDisabled());
  await sequence.click();
  assert.equal(await sequence.getAttribute("aria-pressed"), "true");
  await closeBoard();
  assert.equal(await count(), 4);
  await page.evaluate(() => { headerHandle.update(headerProps); update({}); });
  console.log("PASS locked gallery remains readable, report and removal stay disabled");
  await open(1);
  await ready();
  await star.click();
  const previous = await command();
  await setActivity("queued");
  assert.ok(await activity.isVisible());
  await page.evaluate(() => controller.update(props({
    schema: value.schema, runtime_id: "", revision: 0, items: [], result: {},
  })));
  assert.equal(await report.isVisible(), false);
  if (await board.isVisible()) await closeBoard();
  assert.equal(await page.locator("#host video[src]").count(), 0);
  assert.equal(await page.locator("[data-gallery-id]").count(), 0);
  assert.ok(await activity.isHidden());
  await page.evaluate(() => {
    const old = structuredClone(value);
    value.runtime_id = "7".repeat(32);
    value.revision = 0;
    value.items = [];
    value.activity = null;
    update({});
    old.revision += 10;
    controller.update(props(old));
  });
  assert.equal(await report.isVisible(), false);
  assert.equal(await page.locator("[data-gallery-id]").count(), 0);
  assert.ok(await activity.isHidden());
  assert.match(await localCount.textContent(), /로컬\s*0개/);
  assert.equal(await count(), 5);
  assert.equal(previous.action, "preview_report");
  // The first card remains until an explicit removal, even if its source
  // becomes unavailable while a playable URL or a poster is still cached.
  const inlineRemove = page.locator("#host [data-gallery-inline-remove]");
  const surface = page.locator("#host [data-gallery-player]");
  await page.evaluate(items => {
    value.items = items;
    update({});
  }, [{...fixture.items[0],video_url:"",unavailable:false},fixture.items[1]]);
  assert.match(await missing.textContent(), /확인 중/);
  assert.ok(await inlineRemove.isHidden());
  assert.equal(await surface.getAttribute("data-unavailable"), null);
  await expand();
  assert.ok(await star.isDisabled());
  assert.equal(await card(0).locator("[data-gallery-open] b").innerText(), "영상 확인 중");
  await page.evaluate(item => {
    value.items[0] = {...item,unavailable:true};
    update({});
  }, fixture.items[0]);
  assert.equal(await card(0).locator("[data-gallery-open] b").innerText(), "영상 확인 불가");
  assert.ok(await card(0).locator("img").isHidden() && await star.isDisabled());
  assert.ok(await remove.isEnabled());
  await open(0);
  assert.ok(await star.isDisabled());
  assert.ok(await sequence.isDisabled() && await remove.isEnabled());
  assert.ok(await page.evaluate(() => player.hidden && !player.draggable && !player.hasAttribute("src")));
  await closeBoard();
  assert.match(await missing.textContent(), /읽을 수 없습니다/);
  assert.ok(await missing.evaluate(el => getComputedStyle(el,"::before").borderTopWidth === "2px"));
  assert.ok(await inlineRemove.isVisible());
  assert.equal(await count(), 5);
  await page.evaluate(() => { value.items[0].lut_in_use = true; update({}); });
  assert.ok(await inlineRemove.isDisabled());
  assert.equal(await inlineRemove.getAttribute("title"), lutHint);
  await page.evaluate(() => { value.items[0].lut_in_use = false; update({}); });
  assert.ok(await inlineRemove.isEnabled());
  await inlineRemove.click();
  assert.equal((await command()).action, "remove");
  assert.equal((await command()).id, fixture.items[0].id);
  await page.evaluate(() => { value.items.shift(); update({...last(),status:"ok"}); });
  await ready();
  assert.ok(await inlineRemove.isHidden());
  await open(0);
  await ready();
  await page.evaluate(() => {
    // Network failures must also leave the original unchanged.
    Object.defineProperty(player,"error",{configurable:true,value:{code:2}});
    player.dispatchEvent(new Event("error"));
    delete player.error;
    update({});
  });
  assert.ok(await page.evaluate(() => player.hidden && player.paused && !player.draggable));
  assert.match(await missing.textContent(), /재생할 수 없습니다/);
  assert.ok(await star.isDisabled() && await remove.isEnabled());
  await closeBoard();
  assert.ok(await inlineRemove.isVisible());
  assert.equal(await count(), 6);
  await page.evaluate(() => { value.items[0].video_url += "&updated=1"; update({}); });
  await ready();
  assert.ok(await inlineRemove.isHidden());
  await expand();
  assert.ok(await star.isEnabled());
  await closeBoard();
  console.log("PASS loading, unreadable saved source, list-only removal, DOM errors and replacement playback");
  // WidgetLoader evaluates generators separately. Every entry point on a
  // canvas must see the same list without borrowing its neighbours' actions.
  await page.setViewportSize({width:1280,height:920});
  const order = [1,2,3,4,5,0];
  const mergedIds = await page.evaluate(async ({order,item,origin}) => {
    const other = document.querySelector("#other");
    if (other.querySelector(".hmb-video-gallery")) throw Error("Leaked peer from header test");
    other.replaceChildren();
    value.channel = "d".repeat(64);
    value.slot = 1;
    update({});
    window.peers = {};
    window.peerCommands = [];
    window.peerProps = (n, snapshot) => ({
      value:structuredClone(snapshot),
      onChange(command) { peerCommands.push({n,command:structuredClone(command)}); },
    });
    const ids = {1:value.items[0].id};
    for (const [index,n] of order.slice(1).entries()) {
      const {default:mount} = await import("/widget.js?generator="+n);
      const owner = n === 2 ? other : document.createElement("div");
      if (!owner.isConnected) other.parentNode.append(owner);
      owner.className = "react-flow__node";
      owner.dataset.id = "Generator"+n;
      owner.setAttribute("data-hmb-size-floor","");
      owner.style.cssText = "position:absolute;left:"+(700+(index%2)*280)+"px;top:"+
        (10+Math.floor(index/2)*260)+"px;width:270px;height:230px";
      const row = document.createElement("div");
      row.dataset.parameterName = "HMB_SEEDANCE_GALLERY";
      const el = document.createElement("div");
      el.className = "widget-container";
      row.append(el);
      owner.append(row);
      const video = { ...item, id:String(n).repeat(32), label:n ? "e202s00"+n+"c001__" : "Only",
        video_url:origin+"/external/generator-"+n+".mp4", model:n%2 ? "Kling":"Seedance" };
      const snapshot = { ...value, items:[video], slot:n, channel:n ? value.channel : "",
        runtime_id:String(n).repeat(32), revision:1, result:{} };
      if (n === 2) snapshot.items.push({...value.items[0]}); // duplicate from a saved graph
      ids[n] = video.id;
      peers[n] = {owner,snapshot,handle:mount(el,peerProps(n,snapshot))};
    }
    return ids;
  },{order,item:fixture.items[0],origin});
  const activeBoard = page.locator("dialog[data-gallery-board][open]");
  const mergedCard = n => activeBoard.locator('[data-gallery-rail] [data-gallery-id="'+mergedIds[n]+'"]');
  const mergedEntry = async n => {
    if (n === 1) await expand();
    else await page.locator('[data-id="Generator'+n+'"] [data-gallery-expand]').click();
    assert.equal(await activeBoard.count(),1);
    assert.equal(await activeBoard.locator("[data-gallery-slot]").count(),0);
    assert.equal(await activeBoard.locator("[data-gallery-rail] [data-gallery-id]").count(),order.length);
    for (const i of order) assert.equal(await mergedCard(i).count(),1);
    assert.equal(await activeBoard.locator("[data-gallery-rail] [aria-current=true]").count(),1);
  };
  await mergedEntry(1);
  await shot("merged-01");
  const colors = await Promise.all(order.map(n => mergedCard(n).evaluate(el => getComputedStyle(el).borderTopColor)));
  assert.equal(new Set(colors).size,6,JSON.stringify(colors));
  assert.deepEqual(colors.slice(0,5).map(c => c.match(/\d+/g).slice(0,3).map(Number)),
    [[244,114,182],[59,130,246],[16,185,129],[139,92,246],[234,179,8]]);
  const pointerDrag = async (handle,dx,dy) => {
    const rect = await handle.boundingBox();
    assert.ok(rect && rect.width > 0 && rect.height > 0, "Missing move/resize target");
    const x = rect.x+rect.width/2, y = rect.y+rect.height/2;
    await page.mouse.move(x,y);
    await page.mouse.down();
    await page.mouse.move(x+dx,y+dy,{steps:5});
    await page.mouse.up();
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
  };
  const sameBounds = async expected => {
    const actual = await activeBoard.boundingBox();
    for (const key of ["x","y","width","height"]) {
      assert.ok(Math.abs(actual[key]-expected[key]) < 2, JSON.stringify({key,actual,expected}));
    }
  };
  assert.equal(await activeBoard.locator("[data-gallery-resize]").count(),8);
  const resize = dir => activeBoard.locator('[data-gallery-resize="'+dir+'"]');
  const originalSize = await activeBoard.boundingBox();
  await pointerDrag(resize("nw"),180,120);
  const smaller = await activeBoard.boundingBox();
  assert.ok(smaller.width < originalSize.width - 100 && smaller.height < originalSize.height - 70);
  await pointerDrag(activeBoard.locator(":scope > header"),-90,-60);
  await sameBounds({...smaller,x:smaller.x-90,y:smaller.y-60});
  for (const dir of ["n","ne","e","se","s","sw","w","nw"]) {
    const before = await activeBoard.boundingBox();
    const dx = dir.includes("w") ? -8 : dir.includes("e") ? 8 : 0;
    const dy = dir.includes("n") ? -8 : dir.includes("s") ? 8 : 0;
    await pointerDrag(resize(dir),dx,dy);
    await sameBounds({x:before.x+Math.min(0,dx),y:before.y+Math.min(0,dy),
      width:before.width+Math.abs(dx),height:before.height+Math.abs(dy)});
  }
  const positioned = await activeBoard.boundingBox();
  await mergedCard(1).locator("[data-gallery-open]").click();
  await page.waitForFunction(() => !player.paused);
  await page.evaluate(() => update({}));
  await sameBounds(positioned);
  assert.ok(await page.evaluate(() => !player.paused && !player.draggable));
  await shot("merged-resized");
  await closeBoard();
  await mergedEntry(1);
  await sameBounds(positioned);
  console.log("PASS board drag, eight resize handles, saved bounds across updates and reopening");
  await activeBoard.locator("[data-gallery-expand]").click();
  for (const n of order.slice(1)) {
    await mergedEntry(n);
    await sameBounds(positioned);
    if (n === 0) await shot("merged-only");
    await page.keyboard.press("Escape");
    assert.equal(await activeBoard.count(),0);
  }
  await mergedEntry(1);
  for (const n of [0,3]) {
    await mergedCard(n).locator("[data-gallery-open]").click();
    await page.waitForFunction(n => {
      const video = document.querySelector("[data-gallery-board][open] video");
      return video?.currentSrc.endsWith("/generator-"+n+".mp4") && !video.paused && video.readyState >= 2;
    },n);
    assert.equal(await activeBoard.count(),1);
    assert.equal(await mergedCard(n).getAttribute("aria-current"),"true");
    assert.equal(await activeBoard.locator("[data-gallery-rail] [aria-current=true]").count(),1);
    assert.equal(await count(), 6);
    assert.deepEqual(await page.evaluate(() => peerCommands),[]);
  }
  await shot("merged-selected");
  const peerActivityUpdate = phase => page.evaluate(phase => {
    const {snapshot,handle}=peers[5];
    snapshot.revision++;
    snapshot.activity=phase ? {phase,shot:"e202s005c001__",model:"Kling",mode:"Normal",elapsed_seconds:20} : null;
    handle.update(peerProps(5,snapshot));
  },phase);
  const mergedActivity = activeBoard.locator("[data-gallery-activity]");
  await peerActivityUpdate("queued");
  assert.ok(await mergedActivity.isVisible());
  assert.match(await mergedActivity.textContent(),/대기/);
  assert.match(await mergedActivity.textContent(),/e202s005c001__/);
  await peerActivityUpdate("running");
  assert.match(await mergedActivity.locator("[data-activity-phase]").textContent(),/생성|렌더/);
  assert.ok(await page.evaluate(() => player.currentSrc.endsWith("/generator-3.mp4") && !player.paused));
  await shot("merged-activity");
  await peerActivityUpdate(null);
  assert.ok(await activeBoard.locator("[data-gallery-idle]").isVisible());
  assert.equal(await mergedCard(3).getAttribute("aria-current"),"true");
  assert.deepEqual(await page.evaluate(() => peerCommands),[]);
  console.log("PASS peer render progress without replacing the selected video or sending commands");
  await activeBoard.locator("[data-gallery-preview]").click();
  const previewOwner = await page.evaluate(() => peerCommands[0]);
  assert.equal(previewOwner.n,3);
  assert.equal(previewOwner.command.action,"preview_report");
  assert.equal(previewOwner.command.id,mergedIds[3]);
  assert.equal(previewOwner.command.runtime_id,"3".repeat(32));
  const mergedReport = page.locator("[data-gallery-report][open]");
  const ownerReceipt = {id:mergedIds[3],request_id:previewOwner.command.request_id,status:"confirm",
    confirmation_id:"9".repeat(32),message:"e202s003c001__ · 3번 영상 보고 확인"};
  const peerResult = async (n,result) => page.evaluate(({n,result}) => {
    const {snapshot,handle} = peers[n];
    snapshot.revision++;
    snapshot.result=result;
    handle.update(peerProps(n,snapshot));
  },{n,result});
  // Even a receipt with matching IDs cannot arm the wrong owner's dialog.
  await peerResult(2,ownerReceipt);
  assert.ok(await mergedReport.locator("[data-gallery-submit]").isHidden());
  await accept(ownerReceipt);
  assert.ok(await mergedReport.locator("[data-gallery-submit]").isHidden(),
    "The node displaying the shared board cannot confirm a different generator's report");
  await peerResult(3,ownerReceipt);
  assert.equal(await mergedReport.locator("p").textContent(),ownerReceipt.message);
  await shot("merged-report");
  await mergedReport.locator("[data-gallery-submit]").evaluate(button => { button.click(); button.click(); });
  const submitOwner = await page.evaluate(() => peerCommands[1]);
  assert.notEqual(submitOwner.command.request_id,previewOwner.command.request_id);
  assert.deepEqual(submitOwner,{n:3,command:{...previewOwner.command,action:"submit_report",
    confirmation_id:ownerReceipt.confirmation_id,request_id:submitOwner.command.request_id}});
  assert.equal(await page.evaluate(() => peerCommands.length),2);
  await page.evaluate(() => {
    const {snapshot,handle}=peers[3];
    snapshot.revision++;
    snapshot.items[0].reported=true;
    snapshot.result={...peerCommands[1].command,status:"ok",message:"보고 완료"};
    handle.update(peerProps(3,snapshot));
  });
  assert.equal(await mergedReport.locator("p").textContent(),"보고 완료");
  await mergedReport.locator("[data-gallery-close]").click();
  assert.ok(await star.isDisabled());
  assert.equal(await star.getAttribute("aria-pressed"),"true");
  await page.evaluate(() => { player.pause(); player.currentTime = 1.25; });
  await ready();
  await beginDrag();
  await dropAt(220,800);
  const frameOwner = await page.evaluate(() => peerCommands[2]);
  assert.equal(frameOwner.n,3);
  assert.equal(frameOwner.command.action,"frame_to_loader");
  assert.equal(frameOwner.command.id,mergedIds[3]);
  assert.equal(frameOwner.command.runtime_id,"3".repeat(32));
  assert.equal(frameOwner.command.time_us,1250000);
  assert.equal(await activeBoard.count(),0);
  await peerResult(3,{...frameOwner.command,status:"ok",message:"이미지 로더 생성 완료"});
  await expand();
  await mergedCard(3).locator("[data-gallery-open]").click();
  await ready();
  assert.equal(await star.getAttribute("aria-pressed"),"true");
  await activeBoard.locator("[data-gallery-viewer] [data-gallery-remove]").click();
  const removeOwner = await page.evaluate(() => peerCommands[3]);
  assert.equal(removeOwner.n,3);
  assert.equal(removeOwner.command.action,"remove");
  assert.equal(removeOwner.command.id,mergedIds[3]);
  assert.equal(removeOwner.command.runtime_id,"3".repeat(32));
  await page.evaluate(() => {
    const {snapshot,handle}=peers[3];
    snapshot.revision++;
    snapshot.items=[];
    snapshot.result={...peerCommands[3].command,status:"ok",message:"목록에서만 삭제했습니다."};
    handle.update(peerProps(3,snapshot));
  });
  assert.equal(await count(), 6);
  assert.equal(await page.evaluate(() => peerCommands.length),4);
  if (await activeBoard.count()) await page.keyboard.press("Escape");
  await expand();
  assert.equal(await mergedCard(3).count(),0);
  for (const n of [1,2,4,5,0]) assert.equal(await mergedCard(n).count(),1);
  await mergedCard(1).locator("[data-gallery-open]").click();
  await ready();
  assert.ok(await star.isEnabled());
  await page.evaluate(() => {
    const {snapshot,handle}=peers[2];
    snapshot.items[1].reported=true;
    snapshot.revision++;
    handle.update(peerProps(2,snapshot));
    update({}); // the current generator still has the older unreported copy
  });
  assert.equal(await mergedCard(1).getAttribute("aria-current"),"true");
  assert.equal(await star.getAttribute("aria-pressed"),"true");
  assert.ok(await star.isDisabled());
  await star.evaluate(button => button.click());
  assert.equal(await count(), 6);
  assert.equal(await page.evaluate(() => peerCommands.length),4);
  console.log("PASS same saved video in two generators retains receipt without a second preview or submit");
  await closeBoard();
  // Keep unrelated generators, including Only and a duplicate, on the canvas.
  // A current Binding owns every slot behind its one gallery parameter.
  await page.evaluate(item => {
    window.shotCalls = [];
    window.bound = {schema:value.schema,runtime_id:"8".repeat(32),slot:1,channel:"d".repeat(64),
      revision:0,items:[item],latest_id:item.id,shots:[],activity:null,result:{}};
    window.postShots = (disabled=false) => {
      bound.revision++;
      controller.update({value:structuredClone(bound),disabled,onChange(command) { shotCalls.push(structuredClone(command)); }});
    };
    window.siblings = [2,3,4,5].map(n => ({
      runtime_id:String(n).repeat(32),slot:n,channel:bound.channel,revision:1,result:{},
      items:[{...item,id:String(n).repeat(32),label:"Binding "+n,saved_at:n,
        video_url:item.video_url.replace("/a.mp4","/slot-"+n+".mp4")}],
    }));
    postShots();
  },fixture.items[0]);
  await ready();
  const shotAction = () => page.evaluate(() => shotCalls.at(-1));
  const boundCard = n => rail.locator('[data-gallery-id="'+String(n).repeat(32)+'"]');
  assert.equal(await shotAction(),undefined);
  await expand();
  const opening=await shotAction();
  assert.match(opening.request_id,/^[0-9a-f]{32}$/);
  assert.deepEqual(opening,{schema:"hmb-seedance-gallery-action-v1",action:"expand",slot:1,
    channel:"d".repeat(64),runtime_id:"8".repeat(32),request_id:opening.request_id});
  assert.equal(await rail.locator("article").count(),1);
  await page.evaluate(() => {
    bound.shots = [{...siblings[0],channel:"e".repeat(64),items:[{...bound.items[0],id:"f".repeat(32)}]},
      {...siblings[0],slot:0}, {...siblings[0],runtime_id:bound.runtime_id}, ...siblings];
    postShots();
    postShots();
  });
  assert.equal(await rail.locator("article").count(),5);
  assert.equal(await page.evaluate(() => shotCalls.length),1);
  const accents=await rail.locator("article").evaluateAll(cards => cards.map(el => getComputedStyle(el).borderTopColor));
  assert.equal(new Set(accents).size,5);
  for(const n of [2,3,4,5]) {
    await boundCard(n).locator("button").click();
    await ready();
    assert.equal(await page.evaluate(() => player.currentSrc),origin+"/external/slot-"+n+".mp4?v=1");
  }
  await page.evaluate(() => {
    siblings[3].items[0].lut_in_use=true;
    siblings[3].revision++;
    postShots();
  });
  assert.ok(await remove.isDisabled() && await star.isEnabled());
  assert.equal(await remove.getAttribute("title"),lutHint);
  await boundCard(4).locator("button").click();
  assert.ok(await remove.isEnabled());
  await boundCard(5).locator("button").click();
  await ready();
  assert.ok(await remove.isDisabled() && await star.isEnabled());
  await star.click();
  const targeted=await shotAction();
  assert.deepEqual([targeted.action,targeted.runtime_id,targeted.id],["preview_report","5".repeat(32),"5".repeat(32)]);
  await page.evaluate(() => {
    const result={...shotCalls.at(-1),status:"confirm",confirmation_id:"9".repeat(32),message:"Shot 5"};
    bound.result=result;
    siblings[0].result=result;
    siblings[0].revision++;
    postShots();
  });
  assert.ok(await mergedReport.locator("[data-gallery-submit]").isHidden());
  await page.evaluate(() => {
    siblings[3].result=bound.result;
    siblings[3].revision++;
    postShots();
  });
  await mergedReport.locator("[data-gallery-submit]").click();
  const shotSubmission=await shotAction();
  assert.deepEqual([shotSubmission.action,shotSubmission.runtime_id,shotSubmission.id,shotSubmission.confirmation_id],
    ["submit_report",targeted.runtime_id,targeted.id,"9".repeat(32)]);
  await page.evaluate(() => {
    siblings[3].result={...shotCalls.at(-1),status:"ok",message:"보고 완료"};
    siblings[3].items[0].reported=true;
    siblings[3].revision++;
    postShots();
  });
  await mergedReport.locator("[data-gallery-close]").click();
  assert.equal(await star.getAttribute("aria-pressed"),"true");
  assert.ok(await remove.isDisabled());
  await page.evaluate(() => {
    siblings[3].items[0].lut_in_use=false;
    siblings[3].revision++;
    postShots();
  });
  assert.ok(await remove.isEnabled());
  console.log("PASS Color LUT usage disables only removal on the matching live, inline and borrowed cards");
  await remove.click();
  const deleting=await shotAction();
  assert.deepEqual([deleting.action,deleting.runtime_id,deleting.id],["remove",targeted.runtime_id,targeted.id]);
  await closeBoard();
  assert.equal((await shotAction()).action,"remove");
  await page.evaluate(() => {
    siblings[3].result={...shotCalls.at(-1),status:"ok",message:"목록에서만 삭제했습니다."};
    siblings[3].items=[];
    siblings[3].revision++;
    postShots();
  });
  assert.equal((await shotAction()).action,"collapse");
  assert.deepEqual(await page.evaluate(() => shotCalls.map(c=>c.action)),
    ["expand","preview_report","submit_report","remove","collapse"]);
  assert.equal(await page.evaluate(() => peerCommands.length),4);
  console.log("PASS one Binding owns five slots, excludes other nodes, Only and mismatched channels, checks owner receipts and defers collapse during removal");
  await page.evaluate(() => { bound.shots=[]; postShots(); });
  await ready();
  await page.evaluate(() => { player.pause(); player.currentTime=1.2; });
  await ready();
  await page.evaluate(() => {
    window.loads=0;
    player.addEventListener("loadstart",()=>loads++);
    // Reused output URL and older card first, as after history reconciliation.
    bound.latest_id="b".repeat(32);
    bound.items.push({...bound.items[0],id:bound.latest_id,label:"Retake 2",saved_at:12});
    postShots();
  });
  await page.waitForFunction(() => loads>0);
  await ready();
  assert.ok(await page.evaluate(() => player.currentSrc===bound.items[0].video_url && player.currentTime<0.1));
  await expand();
  assert.equal(await boundCard("b").getAttribute("aria-current"),"true");
  await boundCard("a").locator("button").click();
  await ready();
  await page.evaluate(() => {
    player.pause();
    bound.shots=siblings;
    siblings[0].revision++;
    siblings[0].latest_id="6".repeat(32);
    siblings[0].items.unshift({...siblings[0].items[0],id:siblings[0].latest_id,saved_at:50});
    bound.result={status:"error",message:"실패"};
    postShots();
    postShots();
  });
  assert.equal(await boundCard("a").getAttribute("aria-current"),"true");
  assert.equal(await boundCard(5).count(),0);
  assert.equal(await rail.locator("article").count(),6);
  await page.evaluate(url => {
    bound.latest_id="c".repeat(32);
    bound.items.push({...bound.items[0],id:bound.latest_id,label:"Retake 3",saved_at:13,video_url:url});
    postShots();
  },fixture.items[1].video_url);
  await ready();
  assert.equal(await boundCard("c").getAttribute("aria-current"),"true");
  assert.equal(await page.evaluate(() => player.currentSrc),fixture.items[1].video_url);
  await closeBoard();
  await ready();
  assert.equal(await page.evaluate(() => player.currentSrc),fixture.items[1].video_url);
  // The same runtime survives row/channel changes. Include an overlapping
  // card and a newer sibling so neither the old ID nor its rail index wins.
  const scopeStart=await page.evaluate(() => {
    window.switchGallery=(slot,channel,id,shared) => {
      const owner={...bound.items[0],id:id.repeat(32),label:"Shot "+slot,saved_at:10,
        video_url:new URL("/external/owner-"+id+".mp4",location.href).href};
      const sibling={...siblings[2],channel};
      sibling.items=[{...sibling.items[0],saved_at:100}];
      Object.assign(bound,{slot,channel,items:[owner,shared],latest_id:"",shots:[sibling]});
      postShots();
    };
    return shotCalls.length;
  });
  // An intermediate gallery can precede the selected row's acknowledgement.
  // Do not clear the player or fetch the intervening shot in the inline view.
  const heldSwitch=await page.evaluate(async()=>{
    const stack=player.closest("main"), old=player.getAttribute("src"), shared=bound.items[2];
    const sources=[];
    const observer=new MutationObserver(records=>{
      for (const change of records) sources.push(change.oldValue);
    });
    observer.observe(player,{attributes:true,attributeFilter:["src"],attributeOldValue:true});
    stack.setAttribute("data-hmb-generator-hold","");
    stack.setAttribute("data-hmb-generator-stack","switching");
    switchGallery(4,bound.channel,"4",shared);
    await new Promise(requestAnimationFrame);
    const held=player.getAttribute("src")===old && player.paused && !player.hidden;
    switchGallery(2,bound.channel,"7",shared);
    await new Promise(requestAnimationFrame);
    const before=player.getAttribute("src")===old && !sources.length;
    stack.removeAttribute("data-hmb-generator-hold");
    stack.setAttribute("data-hmb-generator-stack","open");
    await new Promise(requestAnimationFrame);
    observer.disconnect();
    stack.removeAttribute("data-hmb-generator-stack");
    return {held,before,onlyFinal:sources.length===1 && sources[0]===old,
      final:player.getAttribute("src")===bound.items[0].video_url};
  });
  assert.deepEqual(heldSwitch,{held:true,before:true,onlyFinal:true,final:true});
  await ready();
  const preparedGallery=await page.evaluate(async fixture=>{
    // Use distinct modules, as the desktop host does for the two parameters.
    const {default:header}=await import("/widget.js?prepared-header");
    const {default:gallery}=await import("/widget.js?prepared-video");
    const stack=document.createElement("section");
    stack.className="react-flow__node";
    stack.innerHTML='<div data-stack-row><div data-parameter-name="HMB_SEEDANCE_SHOT_UI"><div></div></div></div>'+
      '<div data-stack-row><div data-parameter-name="HMB_SEEDANCE_GALLERY"><div></div></div></div>';
    document.body.append(stack);
    const ids=Array.from({length:5},(_,i)=>"10000000-0000-4000-8000-"+String(i).padStart(12,"0"));
    const catalog={schema:"hmb-shot-routing-catalog",version:1,publisher_instance_uuid:ids[0],channel_uuid:ids[1],
      generation:1,metadata_sha256:"a".repeat(64),shots:[1,2,3].map(number=>({number,revision:1,
        name:"Shot "+number,shot_uuid:ids[number+1]}))};
    const channel="f".repeat(64), runtime="9".repeat(32), commands=[];
    const snapshot=(n,rev,ack="",wrongId=false)=>({
      value:{schema:"hmb-seedance-shot-ui",schema_version:2,shot_catalog:catalog,
        shot:{...catalog.shots[n-1],channel_uuid:ids[1]},execution_mode:"shot",requested_mode:"shot",
        execution_mode_revision:rev,execution_mode_state_revision:rev,execution_mode_instance:"d".repeat(32),
        shot_manager:{request_id:ack,revision:rev,rows:catalog.shots.map(s=>({...s,
          display_page:{model_id:"Seedance 2.5",duration:4},gallery_runtime_id:runtime,gallery_channel:channel,
          gallery_scope:String(s.number).repeat(64),
          gallery_latest_id:wrongId?"f".repeat(32):fixture.items[s.number-1].id}))}},
      onChange:command=>commands.push(command),onLiveChange:()=>{},
    });
    const videoProps=(slot,revision)=>({parameterName:"HMB_SEEDANCE_GALLERY",
      value:{schema:fixture.schema,runtime_id:runtime,channel,slot,scope:String(slot).repeat(64),revision,
        items:[fixture.items[slot-1]],latest_id:fixture.items[slot-1].id,shots:[],result:{}}});
    const view=gallery(stack.lastElementChild.firstElementChild.firstElementChild,videoProps(1,1));
    const binder=header(stack.firstElementChild.firstElementChild.firstElementChild,snapshot(1,1));
    const select=n=>stack.querySelector('[data-shot-number="'+n+'"] [data-generator-select]').click();
    const sample=()=>{
      const video=stack.querySelector("video");
      return [getComputedStyle(video).visibility,fixture.items.findIndex(i=>i.video_url===video.src)+1,
        fixture.items.findIndex(i=>i.thumbnail_url===stack.querySelector("[data-shot-poster]")?.src)+1];
    };
    try {
      select(2);
      const pending=sample();
      select(3);
      view.update(videoProps(2,2));
      const skipped=sample();
      binder.update(snapshot(2,2,commands[0].request_id));
      view.update(videoProps(3,3));
      const beforeAck=sample();
      binder.update(snapshot(3,3,commands[1].request_id));
      select(1);
      const poster=sample();
      binder.update(snapshot(1,4,commands[2].request_id));
      const late=sample();
      view.update(videoProps(1,4));
      const committed=sample();
      binder.update(snapshot(1,5,"",true));
      select(3);
      const stale=sample();
      const denied=snapshot(1,6,commands[3].request_id);
      denied.value.shot_manager.error="Declined";
      binder.update(denied);
      const restored=sample();
      catalog.generation++;
      catalog.shots[0].shot_uuid="20000000-0000-4000-8000-000000000010";
      const reassigned=snapshot(1,7);
      reassigned.value.shot_manager.rows[0].gallery_scope="a".repeat(64);
      binder.update(reassigned);
      stack.querySelector("[data-gallery-expand]").click();
      const oldOwner=sample(),opened=stack.querySelector("dialog[open]")!==null;
      const fresh=videoProps(1,5);
      fresh.value.scope="a".repeat(64);
      fresh.value.items=[fixture.items[1]];
      fresh.value.latest_id=fixture.items[1].id;
      view.update(fresh);
      return {pending,skipped,beforeAck,poster,late,committed,stale,restored,oldOwner,opened,reassigned:sample(),
        one:stack.querySelectorAll("video").length,actions:commands.map(c=>c.action)};
    } finally { binder.cleanup();view.cleanup();stack.remove(); }
  },fixture);
  assert.deepEqual(preparedGallery,{pending:["hidden",1,0],skipped:["hidden",1,0],beforeAck:["visible",3,0],
    poster:["hidden",3,1],late:["hidden",3,1],committed:["visible",1,0],stale:["hidden",1,0],
    restored:["visible",1,0],oldOwner:["hidden",1,0],opened:false,reassigned:["visible",2,0],
    one:1,actions:["open","open","open","open"]});
  console.log("PASS verified latest poster only, earlier and later gallery receipts, no intermediate video",JSON.stringify(preparedGallery));
  await expand();
  assert.equal(await boundCard(7).getAttribute("aria-current"),"true");
  await boundCard("c").locator("button").click();
  await ready();
  await page.evaluate(() => switchGallery(3,bound.channel,"d",bound.items[1]));
  await ready();
  assert.equal(await boundCard("d").getAttribute("aria-current"),"true");
  assert.equal(await page.evaluate(() => player.currentSrc),origin+"/external/owner-d.mp4");
  await boundCard("c").locator("button").click();
  await ready();
  await page.evaluate(() => switchGallery(3,"e".repeat(64),"e",bound.items[1]));
  await ready();
  assert.equal(await boundCard("e").getAttribute("aria-current"),"true");
  await boundCard("c").locator("button").click();
  await ready();
  await page.evaluate(() => {
    bound.shots[0].revision++;
    bound.shots[0].items[0].saved_at++;
    postShots();
    postShots();
  });
  assert.equal(await boundCard("c").getAttribute("aria-current"),"true");
  await closeBoard();
  assert.deepEqual(await page.evaluate(start => shotCalls.slice(start).map(c=>[c.action,c.slot,c.channel[0]]),scopeStart),
    [["expand",2,"d"],["expand",3,"d"],["expand",3,"e"],["collapse",3,"e"]]);
  console.log("PASS a closed or open board resets selection across same-runtime slot and channel changes, stable updates preserve manual playback");
  // A live Binding worker already owns the render. Gallery expansion can
  // publish new revisions but must leave the editor's running panel intact.
  const liveStart = await page.evaluate(item => {
    window.shotHeader = makeHeader(document.querySelector("main"));
    const history = Array.from({length:9},(_,i) => ({...item,id:String(i+1).repeat(32),
      label:"History "+(i+1),model:"Seedance 2.6",video_url:item.video_url+"-"+(i+1)}));
    Object.assign(bound, {slot:1,channel:"c".repeat(64),items:history,latest_id:history[0].id,shots:[],
      activity:{phase:"preparing",live:true,model:"Seedance 2.6",mode:"Shot",shot:"e201_s001c001-s002c001-s003c001-s004c001-s005c001__",
        started_at_ms:Date.now()-523000,elapsed_seconds:523}});
    postShots();
    window.mainPanel=host.querySelector("[data-gallery-activity]");
    return shotCalls.length;
  },fixture.items[0]);
  const livePanel = async (phase, label) => {
    await page.evaluate(phase => {
      bound.activity.phase=phase;
      postShots();
      // Older header and gallery updates arrive out of order.
      shotHeader.set(phase,{action:"refresh_existing"});
      controller.update({value:{...structuredClone(bound),revision:bound.revision-1,
        activity:{...bound.activity,live:false,saved_wait:true}},onChange:command=>shotCalls.push(command)});
    },phase);
    assert.equal(await activity.locator("[data-activity-phase]").textContent(),label);
    assert.ok(await activity.evaluate(el => el===mainPanel && !el.hidden && !el.hasAttribute("data-saved-wait")
      && !el.querySelector("[data-activity-steps]").hidden && !el.parentNode.querySelector("video[src],[data-shot-poster]")));
    assert.ok(await activity.evaluate(el => {
      const [mins,secs]=el.querySelector("time").textContent.split(":").map(Number);
      return Math.abs(mins*60+secs-(Date.now()-bound.activity.started_at_ms)/1000)<2;
    }));
    assert.equal(await retrieve.count(),0);
    if (await board.isVisible()) {
      assert.equal(await boardActivity.locator("[data-activity-phase]").textContent(),label);
      assert.match(await boardActivity.locator("[data-activity-shot]").textContent(),/^e201_s001/);
    }
  };
  await livePanel("preparing","입력 준비");
  await livePanel("submitting","접수 중");
  await livePanel("queued","대기 중");
  const area = await activity.boundingBox();
  await expand();
  await boundCard(8).locator("button").click();
  await page.waitForFunction(() => !player.paused && player.currentTime > 0);
  await livePanel("running","생성 중");
  const beforeTick = await activity.locator("[data-activity-clock]").textContent();
  await page.waitForFunction(before => mainPanel.querySelector("time").textContent!==before,beforeTick);
  assert.deepEqual(await activity.boundingBox(), area);
  assert.equal(await boundCard(8).getAttribute("aria-current"),"true");
  await page.keyboard.press("Escape");
  assert.deepEqual(await activity.boundingBox(),area);
  assert.ok(await activity.locator("time").evaluate((el,before)=>el.textContent>before,beforeTick));
  assert.equal(await page.locator("#host video[src]").count(),0);
  await livePanel("retrieving","결과 확인 중");
  await expand();
  await livePanel("downloading","내려받는 중");
  await livePanel("verifying","저장 확인 중");
  await closeBoard();
  assert.equal(await activity.locator("[aria-current=step]").textContent(),"저장");
  assert.equal(await page.locator("#host video[src]").count(),0);
  await expand();
  await boundCard(9).locator("button").click();
  await ready();
  const inlinePoster=page.locator("#host > .hmb-video-gallery > [data-gallery-track] > [data-shot-poster]");
  assert.equal(await inlinePoster.count(),0);
  await page.evaluate(item => {
    bound.activity=null;
    bound.latest_id=item.id;
    // The local index is published before the async preview driver
    // returns a playable URL and poster. A status echo can interleave.
    bound.items.push({...item,video_url:"",thumbnail_url:"",unavailable:false,reason:"로컬 영상 확인 중입니다."});
    postShots();
    postShots();
  },fixture.items[1]);
  assert.ok(await activity.evaluate(el => el===mainPanel && !el.hidden));
  assert.equal(await activity.locator("[data-activity-phase]").textContent(),"저장 확인 중");
  assert.equal(await inlinePoster.count(),0);
  await page.evaluate(item => {
    bound.items[bound.items.length-1]=item;
    postShots();
  },fixture.items[1]);
  await inlinePoster.waitFor();
  await page.waitForFunction(() => mainPanel.parentNode.querySelector("img")?.naturalWidth>0);
  assert.equal(await inlinePoster.getAttribute("src"),fixture.items[1].thumbnail_url);
  assert.ok(await activity.isHidden() && await board.isVisible());
  await closeBoard();
  await ready();
  assert.ok(await activity.isHidden());
  assert.equal(await page.evaluate(() => player.currentSrc),fixture.items[1].video_url);
  assert.equal(await retrieve.count(),0);
  await page.evaluate(() => shotHeader.close());
  assert.deepEqual(await page.evaluate(start=>shotCalls.slice(start).map(c=>c.action),liveStart),
    ["expand","collapse","expand","collapse","expand","collapse"]);
  await page.evaluate(() => {
    bound.activity={phase:"verifying",live:true,model:"Seedance 2.6",mode:"Shot"};
    postShots();
    bound.activity=null;
    bound.latest_id="e".repeat(32);
    bound.items.push({id:bound.latest_id,video_url:"",unavailable:false});
    postShots();
  });
  assert.ok(await activity.isVisible());
  await page.evaluate(() => {
    bound.items.at(-1).unavailable=true;
    postShots();
  });
  assert.ok(await activity.isHidden() && await page.locator("#host [data-gallery-missing]").isVisible());
  console.log("PASS live Binding plus nine old results, stale recovery, timer and save progress stay inline until latest success");
  await page.evaluate(() => {
    bound.slot=0;
    bound.channel="";
    bound.runtime_id="9".repeat(32);
    bound.latest_id="";
    bound.items=bound.items.slice(0,1);
    postShots();
  });
  const beforeOnly=await page.evaluate(() => shotCalls.length);
  await expand();
  assert.equal(await rail.locator("article").count(),1);
  await closeBoard();
  assert.equal(await page.evaluate(() => shotCalls.length),beforeOnly);
  console.log("PASS latest same-shot result reloads a reused URL and selects a new take, manual history selection survives refresh, peer completion and failure, Only stays isolated");
  await page.evaluate(() => {
    for (const {owner,handle} of Object.values(peers)) { handle.cleanup(); owner.remove(); }
  });
  console.log("PASS merged gallery from all 5 Shots and Only, unique colors and IDs, single owner-confirmed report, drag and removal");
  assert.ok(await page.evaluate(() => {
    headerHandle.cleanup();
    controller.cleanup();
    return !host.querySelector("video,dialog") && player.paused
      && !document.querySelector("[data-gallery-jump],[data-gallery-board],.hmb-gallery-output-bar,[data-gallery-expand]");
  }));
  assert.deepEqual(await page.evaluate(() => carrierStyles()), await page.evaluate(() => beforeStyles));
  const originalOutput = await page.locator("#native").evaluate(el => el.outerHTML);
  assert.equal(await page.locator("#native span.truncate").evaluate(el => getComputedStyle(el).visibility),"visible");
  await page.evaluate(async fixture => {
    drawCable();
    const {default: mount} = await import("/widget.js?remount");
    window.controller = mount(host,props(fixture));
    window.player = host.querySelector("video");
  },fixture);
  await ready();
  await checkPort("gallery remount");
  await expand();
  await checkPort("remounted gallery expansion",true);
  await page.evaluate(() => controller.cleanup());
  assert.equal(await page.locator("main .hmb-gallery-output-bar,main [data-gallery-expand],main dialog,main video").count(),0);
  assert.equal(await page.locator("#native").evaluate(el => el.outerHTML),originalOutput);
  assert.deepEqual(await page.evaluate(() => carrierStyles()), await page.evaluate(() => beforeStyles));
  await nativePort.click();
  assert.equal(await page.evaluate(() => portClicks),6);
  assert.equal(await count(), 6);
  console.log("PASS gallery unmount and remount, open board cleanup, native output unchanged and still connectable");
  assert.deepEqual(errors, []);
  console.log("PASS disabled guard, runtime reset, cleanup", JSON.stringify({
    sha256: createHash("sha256").update(source).digest("hex"), externalRequests: 0, realReports: 0, paidCalls: 0,
  }));
} finally { await browser.close(); }
