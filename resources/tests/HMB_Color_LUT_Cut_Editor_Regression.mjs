// Run through tools/run_hmb_task.py. Playwright intercepts every request.
// The fixture decodes real local media but never invokes the host or uploads.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { nativeTestPlaywright, nativeTestBrowserPath } from "./_hmb_native_editor_fixture.mjs";

const library = process.env.HMB_TEST_LIBRARY || process.env.HMB_TEST_LIBRARY_ROOT || fileURLToPath(new URL("../../", import.meta.url));
const widget = fs.readFileSync(path.join(library, "widgets/HMBColorLUTLibraryWidget.js"), "utf8");
assert.ok(process.env.HMB_RUN_TEMP, "Run via python -B tools/run_hmb_task.py node resources/tests/HMB_Color_LUT_Cut_Editor_Regression.mjs");
const temp = fs.mkdtempSync(path.join(process.env.HMB_RUN_TEMP, "cut-editor-"));
const ffmpeg = process.env.HMB_COLOR_LUT_TEST_FFMPEG || (fs.existsSync("C:/ffmpeg/bin/ffmpeg.exe") ? "C:/ffmpeg/bin/ffmpeg.exe" : "ffmpeg");
const files = ["tone", "silent"].map((name, i) => {
  const target = path.join(temp, name + ".mp4");
  execFileSync(ffmpeg, ["-nostdin", "-n", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=192x108:rate=24:duration=2",
    ...(i ? ["-an"] : ["-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "aac"]),
    "-c:v", "libx264", "-movflags", "+faststart", target], {timeout: 30000});
  return fs.readFileSync(target);
});
// Eight grayscale stripes identify the actual decoded frame, independently
// of HTMLMediaElement.currentTime. Six bits hold the frame number and the
// seventh identifies the source, so a wrong decoder is detectable too.
const marked = [0,1].map(source => {
  const target = path.join(temp, "frames-" + source + ".mov");
  const gray = Buffer.alloc(192*108*48);
  for (let f=1;f<=48;f++) {
    const code=f+64*source, row=Buffer.alloc(192);
    for (let bit=0;bit<8;bit++) row.fill(code & (1<<bit) ? 235 : 18,24*bit,24*(bit+1));
    gray.fill(row,(f-1)*192*108,f*192*108);
  }
  execFileSync(ffmpeg,["-nostdin","-n","-v","error","-f","rawvideo","-pix_fmt","gray","-s","192x108",
    "-r","24","-i","pipe:0","-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",target],
    {input:gray,timeout:30000});
  return fs.readFileSync(target);
});
const browser = await nativeTestPlaywright().chromium.launch({
  headless: true, executablePath: nativeTestBrowserPath(), args: ["--mute-audio", "--disable-background-networking", "--enable-unsafe-swiftshader"]
});
try {
  const page = await browser.newPage({viewport:{width:1480, height:1180}, colorScheme:"dark"});
  const errors = [];
  page.on("pageerror", error => errors.push(error.stack));
  page.setDefaultTimeout(9000);
  const origin = "http://127.0.0.1:39877";
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) return route.abort();
    if (url.pathname === "/") return route.fulfill({contentType:"text/html", body:'<!DOCTYPE html><meta charset="utf-8"><div id="holder" style="width:1320px;height:990px"></div>'});
    if (url.pathname === "/widget.js") return route.fulfill({contentType:"text/javascript", body:widget});
    const marker = /^\/external\/([67])\.mov$/.exec(url.pathname);
    if (!marker && !/^\/external\/[0-7]\.mp4$/.test(url.pathname)) return route.abort();
    const data = marker ? marked[Number(marker[1])-6] : files[url.pathname.endsWith("1.mp4") ? 1 : 0];
    const contentType = marker ? "video/quicktime" : "video/mp4";
    const headers = {"Accept-Ranges":"bytes", "Content-Length":String(data.length)};
    const range = /^bytes=(\d+)-(\d*)$/.exec(route.request().headers().range || "");
    if (!range) return route.fulfill({headers, contentType, body:data});
    const start = Number(range[1]), end = range[2] ? Math.min(data.length, Number(range[2])+1) : data.length;
    headers["Content-Range"] = "bytes " + start + "-" + (end-1) + "/" + data.length;
    headers["Content-Length"] = String(end - start);
    return route.fulfill({status:206, headers, contentType, body:data.subarray(start, end)});
  });
  await page.goto(origin);
  await page.evaluate(async () => {
    const m = await import("/widget.js");
    const gallery = Array.from({length:8}, (_,i) => ({
      id:"clip"+i, path:"C:/test/"+i+".mp4", url:location.origin+"/external/"+i+".mp4",
      removable:i===1 || i===4 ? true : i===2 ? "true" : undefined,
      name:"e202s00"+i+"c001__.mp4", fps:24, duration:2, frames:48, model:"Seedance"
    }));
    window.last = m.hmbColorLUTState({
      gallery, timeline:gallery.slice(0,4).map((g,i) => ({id:g.id, b:2, e:20, mute:false,
        g:i ? {} : {precision_version:2,enabled:true,exposure:.5}})), source:gallery[0]
    });
    window.echo = patch => {
      window.last = {...window.last, ...patch};
      window.ctrl.update({...window.opts, value:window.last});
    };
    window.commands = [];
    window.opts = {value:window.last, onChange:window.echo, onCommand:req => window.commands.push(JSON.parse(req))};
    window.ctrl = m.default(document.getElementById("holder"), window.opts);
    // Observe only the cut monitor, without allocating a context before
    // decode or changing how gallery and waveform canvases are drawn.
    window.previewModes = [];
    const screen = document.querySelector('canvas[aria-label="편집 영상"]');
    const get = screen.getContext;
    screen.getContext = function(type, ...args) {
      const ctx = get.call(this, type, ...args);
      if (!ctx) return ctx;
      delete screen.getContext;
      if (type === "webgl2") {
        const draw = ctx.drawArrays.bind(ctx);
        ctx.drawArrays = (...args) => {
          const program = ctx.getParameter(ctx.CURRENT_PROGRAM);
          window.previewModes.push(ctx.getUniform(program, ctx.getUniformLocation(program, "compareMode")));
          return draw(...args);
        };
        window.releaseCapture = () => { delete ctx.drawArrays; };
      } else {
        const draw = ctx.drawImage.bind(ctx), put = ctx.putImageData.bind(ctx);
        ctx.drawImage = (...args) => { window.previewModes.push(0); return draw(...args); };
        ctx.putImageData = (...args) => { window.previewModes[window.previewModes.length-1]=1; return put(...args); };
        window.releaseCapture = () => { delete ctx.drawImage; delete ctx.putImageData; };
      }
      return ctx;
    };
  });

  const el = selector => page.locator(selector);
  const timeline = () => page.evaluate(() => window.last.timeline);
  const count = () => el(".ct-item").count();
  const undo = () => page.keyboard.press("Control+z");
  const markedSources = () => el(".ct-source:has(.ct-used:visible)").evaluateAll(cards=>cards.map(c=>c.dataset.source));
  const removeSource = id => el(`button.ct-remove-source[data-remove-source="${id}"]`);
  const removableIds = () => el(".ct-remove-source").evaluateAll(buttons=>buttons.map(b=>b.dataset.removeSource));
  assert.equal(await el(".ct-source").count(), 8);
  assert.deepEqual(await removableIds(),["clip1","clip4"],"Only manual imports with explicit permission have a removal button");
  assert.deepEqual(await markedSources(),["clip0","clip1","clip2","clip3"],"Restore usage from the saved edit");
  const labels = await el(".ct-source").evaluateAll(buttons => buttons.map(button => ({
    name:window.last.gallery.find(source => source.id===button.dataset.source)?.name,
    title:button.title, label:button.getAttribute("aria-label"),
    caption:[...button.childNodes].filter(child => child.nodeName!=="CANVAS")
      .map(child => child.textContent).join("").trim(),
    images:button.querySelectorAll("canvas").length,
  })));
  for (const source of labels) {
    assert.ok(source.name && source.title.includes(source.name) && source.label?.includes(source.name),
      "Expected a full source name in the tooltip and accessible label: " + JSON.stringify(source));
    assert.equal(source.caption, "", "Each thumbnail has no visible caption column");
    assert.equal(source.images, 1);
  }
  assert.equal(await count(), 4);
  await page.waitForFunction(() => [...document.querySelectorAll(".ct-source canvas")].every(canvas =>
    canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height).data.some(x => x > 0)));
  await page.waitForFunction(() => window.previewModes.includes(1));
  // Poster canvases also carry data-frame cache keys. The frame readout
  // belongs to the original player's transport, never the first thumbnail.
  assert.match(await el(".cl-transport [data-frame]").textContent(), /48.*24 FPS/);
  assert.ok(await el(".ct-source canvas").evaluateAll(canvases => canvases.every(c => !c.textContent.trim())));
  const startup = await page.evaluate(async () => {
    const next = () => new Promise(resolve => requestAnimationFrame(resolve));
    const host = document.querySelector("#holder");
    async function move(visible) {
      await new Promise((resolve, reject) => {
        const observer = new IntersectionObserver(entries => {
          if (entries.at(-1).isIntersecting === visible) { clearTimeout(timer); observer.disconnect(); resolve(); }
        });
        const timer = setTimeout(() => { observer.disconnect(); reject(new Error("Viewport transition timed out")); }, 5000);
        host.style.transform = visible ? "" : "translateX(-300vw)";
        observer.observe(host);
      });
      await next(); await next();
    }
    const first = window.previewModes.splice(0);
    for (let i=0; i<8; i++) {
      window.echo({revision:window.last.revision+1});
      await next();
    }
    const echoes = window.previewModes.splice(0);
    await move(false);
    document.querySelector("[data-view=original]").click();
    await next(); await next();
    const hidden = window.previewModes.splice(0);
    await move(true);
    const shown = window.previewModes.splice(0);
    window.releaseCapture();
    document.querySelector("[data-view=compare]").click();
    return {first, echoes, hidden, shown};
  });
  assert.ok(startup.first.length && startup.first.every(mode => mode === 1), "Graded cuts must open without a raw frame");
  assert.deepEqual(startup.echoes, [], "Revision-only changes must not redraw an unchanged cut");
  assert.deepEqual(startup.hidden, [], "No video texture uploads while outside the viewport");
  assert.deepEqual(startup.shown, [0], "The selected view is restored once on return");
  const localControls = await page.evaluate(async () => {
    const q = s => document.querySelector(s);
    const upload = q("[data-cut-tab=upload]"), original = q("[data-view=original]");
    const cuts = [...document.querySelectorAll(".ct-item")];
    const options = {attributes:true, childList:true, characterData:true, subtree:true};
    const noise = [], observer = new MutationObserver(rows => noise.push(...rows));
    for (const selector of ["[data-shot-selector]", "[data-source]", "[data-codec]", "[data-upload-reason]", "[data-cut-scope]", "[data-result]"]) {
      observer.observe(q(selector), options);
    }
    upload.click();
    original.click();
    const shown = () => upload.getAttribute("aria-pressed") === "true" &&
      original.getAttribute("aria-pressed") === "true" && !q("[data-action=export]").hidden &&
      q(".cl-output").getAttribute("aria-hidden") === "false" && q(".cl-seam").hidden;
    const immediate = shown();
    await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
    const retained = shown();
    const repeat = new MutationObserver(() => {});
    repeat.observe(q(".hmb-color-lut"), options);
    for (let i=0; i<20; i++) { upload.click(); original.click(); }
    const repeatedWrites = repeat.takeRecords().length;
    repeat.disconnect();
    q("[data-cut-tab=color]").click();
    q("[data-view=compare]").click();
    noise.push(...observer.takeRecords());
    observer.disconnect();
    return {immediate, retained, repeatedWrites, unrelatedWrites:noise.length,
      sameCuts:cuts.every((cut,i) => document.querySelectorAll(".ct-item")[i] === cut),
      restored:q("[data-action=export]").hidden && !q(".cl-seam").hidden};
  });
  assert.deepEqual(localControls, {immediate:true, retained:true, repeatedWrites:0,
    unrelatedWrites:0, sameCuts:true, restored:true});
  const fit = () => el(".hmb-color-lut").evaluate(async root => {
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const gallery=root.querySelector(".ct-gallery"), scroll=root.querySelector(".ct-scroll");
    const strip = gallery.getBoundingClientRect();
    const sources = [...root.querySelectorAll(".ct-source")];
    const boxes = sources.map(b => b.getBoundingClientRect());
    const full = boxes.filter(b => b.width > 0 && b.height > 0 && b.left >= strip.left-1 && b.right <= strip.right+1
      && b.top >= strip.top-1 && b.bottom <= strip.bottom+1);
    const evenFrames = sources.every(b => {
      const css = getComputedStyle(b);
      return ["Top","Right","Bottom","Left"].every(side =>
        css["border"+side+"Width"] === "3px" && css["border"+side+"Style"] === "solid"
        && css["border"+side+"Color"] === css.borderTopColor && css["padding"+side] === "0px")
        && css.boxShadow === "none";
    });
    const checks = sources.every((b,i) => {
      const mark=b.querySelector(".ct-used"), rect=mark.getBoundingClientRect(), box=boxes[i];
      if (i>=4) return !rect.width && !rect.height;
      const style=getComputedStyle(mark);
      return rect.width>=15 && rect.height>=15 && box.right-rect.right>=4 && box.bottom-rect.bottom>=4 &&
        rect.left>box.left && rect.top>box.top && rect.left+rect.width/2>box.left+box.width/2 &&
        rect.top+rect.height/2>box.top+box.height/2 && style.pointerEvents==="none" &&
        style.color==="rgb(35, 189, 255)" && b.getAttribute("aria-label").includes("타임라인 사용 중");
    });
    const scale=strip.width/gallery.offsetWidth;
    const removeFits = [...gallery.querySelectorAll(".ct-remove-source")].every(button=>{
      const card=button.closest(".ct-source-card")?.querySelector(".ct-source");
      if (!card || card.dataset.source!==button.dataset.removeSource || card.contains(button)) return false;
      const rect=button.getBoundingClientRect(), box=card.getBoundingClientRect();
      const badge=card.querySelector(".ct-used").getBoundingClientRect();
      const glyph=button.querySelector("svg path")?.getBoundingClientRect();
      const top=rect.top-box.top, right=box.right-rect.right;
      return glyph?.width>0 && glyph.height>0 && glyph.width<rect.width && glyph.height<rect.height &&
        Math.abs(glyph.x+glyph.width/2-rect.x-rect.width/2)<.5 && Math.abs(glyph.y+glyph.height/2-rect.y-rect.height/2)<.5 &&
        Math.abs(top-right)<.5 && rect.width>=14*scale && rect.height>=14*scale && Math.min(top,right)>=3*scale-.1 &&
        rect.left>=box.left+3*scale-.1 && rect.bottom<=box.bottom-3*scale+.1 && rect.left+rect.width/2>box.left+box.width/2 &&
        rect.top+rect.height/2<box.top+box.height/2 && (!badge.height || rect.bottom<badge.top);
    });
    const thumbs = sources.every((b,i) => {
      const canvas = b.querySelector("canvas").getBoundingClientRect(), box = boxes[i];
      return canvas.width > box.width*.7 && canvas.height > 0 && canvas.left >= box.left-1 &&
        canvas.right <= box.right+1 && canvas.top >= box.top-1 && canvas.bottom <= box.bottom+1;
    });
    const load=root.querySelector(".ct-load"), refresh=root.querySelector(".ct-refresh"), text=document.createRange();
    text.selectNodeContents(load.lastChild);
    const loadRect=load.getBoundingClientRect(), refreshRect=refresh.getBoundingClientRect();
    const bounds = selector => root.querySelector(selector).getBoundingClientRect();
    const screen=bounds(".cl-screen"), preview=bounds(".cl-preview"), uploader=bounds(".cl-side");
    const scrub=bounds(".ct-scrub");
    return {visible:full.length, first:boxes.indexOf(full[0]), gap:scroll.getBoundingClientRect().top-strip.bottom,
      thumbs, checks, removeFits, evenFrames, stripHeight:strip.height, offset:gallery.scrollLeft, max:gallery.scrollWidth-gallery.clientWidth,
      range:scroll.valueAsNumber, rangeMax:Number(scroll.max), step:Number(scroll.step),
      previewShare:preview.width/(preview.width+uploader.width), sideBySide:preview.right<=uploader.left+1,
      overlay:!!root.querySelector(".cl-screen .ct-scrub") && !bounds("[data-seek]").width
        && scrub.width>=screen.width*.75 && scrub.height>0
        && scrub.left>=screen.left-1 && scrub.right<=screen.right+1 && scrub.bottom<=screen.bottom+1
        && scrub.top>=screen.top && screen.bottom-scrub.bottom<=24,
      padding:boxes.every(b=>b.top>=strip.top+3.5 && b.bottom<=strip.bottom-3.5),
      controls:Math.abs(loadRect.top-boxes[0].top)<1 && Math.abs(refreshRect.bottom-boxes[0].bottom)<1 &&
        loadRect.bottom<refreshRect.top && Math.abs(loadRect.height-refreshRect.height*2)<1,
      loadLines:text.getClientRects().length, fits:[load,refresh].every(el=>
        el.scrollWidth<=el.clientWidth && el.scrollHeight<=el.clientHeight),
      overflow:root.scrollHeight-root.clientHeight, ratio:screen.width/screen.height};
  });
  for (const width of [1120, 940, 720, 580, 390, 1120]) {
    await el("#holder").evaluate((r,w) => r.style.width=w+"px", width);
    const info = await fit();
    assert.equal(info.visible, 7, "Seven uncropped gallery buttons for width " + width);
    assert.equal(info.first, 0);
    assert.ok(info.thumbs, "Thumbnails fill their own cards at width " + width);
    assert.ok(info.overlay, "Timeline scrubber stays inside the preview at width " + width);
    assert.ok(info.gap > 0, "The scrollbar has its own row");
    assert.ok(info.padding, "Top and bottom outlines have breathing room at " + width);
    assert.ok(info.evenFrames, "Each thumbnail must have one continuous, uniform frame at " + width);
    assert.ok(info.checks, "Blue checks must fit inside the bottom-right corners at " + width);
    assert.ok(info.removeFits, "Centered × buttons stay in the upper right, clear of borders and usage marks at " + width);
    assert.ok(info.controls, "Load and refresh split the card height 2:1 at " + width);
    assert.equal(info.loadLines, 1, "The entire load label must fit on one line");
    assert.ok(info.fits, "Load and refresh labels must not be cropped at " + width);
  }
  const sizes = [[1120,770],[1120,800],[1190,810],[1330,900],[1450,970],[1120,900],[1440,1150],[1320,990]];
  const clipped = [];
  for (const [width,height] of sizes) {
    await el("#holder").evaluate((r,[w,h]) => { r.style.width=w+"px"; r.style.height=h+"px"; }, [width,height]);
    const info = await fit();
    assert.equal(info.visible, 7);
    assert.ok(info.removeFits, "The removal glyph and corner margins stay centered at " + width);
    assert.ok(info.overlay, "Playback scrubber overlays the bottom of the cut screen");
    assert.ok(Math.abs(info.ratio-16/9)<0.01, "Cut screen must retain the media aspect ratio");
    if (info.overflow) clipped.push({width,height,overflow:info.overflow,split:info.previewShare});
  }
  await el("[data-cut-tab=upload]").click();
  const layout = await fit();
  assert.ok(layout.sideBySide && Math.abs(layout.previewShare-.7)<.025,
    "The default preview/uploader split should be about 70/30, got " + layout.previewShare);
  await el("[data-cut-tab=color]").click();
  const scroll = el(".ct-scroll");
  assert.ok(await scroll.isVisible() && layout.max > 24);
  assert.equal(layout.step, 1);
  assert.equal(layout.rangeMax, layout.max, "Scroll range follows the actual pixel overflow");
  await scroll.press("ArrowRight");
  assert.equal((await fit()).offset, 1, "One keyboard step scrolls one pixel");
  await el(".ct-gallery").hover();
  await page.mouse.wheel(0, 13);
  await page.waitForFunction(() => document.querySelector(".ct-gallery").scrollLeft > 1);
  // Wait past the former 140 ms card snap. A small wheel delta must keep its
  // intermediate offset and the range thumb must track that position.
  await page.waitForTimeout(220);
  const partial = await fit();
  assert.ok(Math.abs(partial.offset-14)<=1 && partial.offset < partial.max, JSON.stringify(partial));
  assert.equal(partial.range, partial.offset);
  await scroll.press("Home");
  const track = await scroll.boundingBox();
  const thumbFraction = await el(".ct-gallery").evaluate(strip => strip.clientWidth/strip.scrollWidth);
  const startX = track.x+track.width*thumbFraction/2, startY=track.y+track.height/2;
  await page.mouse.move(startX,startY);
  await page.mouse.down();
  await page.mouse.move(startX+Math.round(layout.max*.25),startY,{steps:8});
  const dragged = await fit();
  await page.mouse.up();
  assert.ok(dragged.offset>1 && dragged.offset<dragged.max-1,
    "Drag moves part of a thumbnail: " + JSON.stringify({track,thumbFraction,dragged}));
  await page.waitForTimeout(250);
  const released = await fit();
  assert.equal(released.offset, dragged.offset, "Releasing the thumb must not snap to a complete card");
  assert.equal(released.range, released.offset);
  await scroll.press("End");
  const end = await fit();
  assert.equal(end.offset, end.max);
  assert.equal(end.first, 1);
  assert.equal(end.visible, 7);
  await scroll.press("Home");
  assert.equal((await fit()).offset, 0);
  const scrub = el(".cl-screen .ct-scrub");
  const slider = await scrub.boundingBox();
  await scrub.click({position:{x:Math.floor(slider.width*.63),y:Math.floor(slider.height/2)}});
  await page.waitForFunction(() => document.querySelector(".ct-playing").textContent.includes("e202s002c001"));
  assert.equal(await el("[data-hmb-cut-playing]").count(),0,"Seeking inside the monitor must not start playback");
  await scrub.press("End");
  await page.waitForFunction(() => document.querySelector(".ct-playing").textContent.includes("e202s003c001"));
  await scrub.press("Home");
  await page.waitForFunction(() => document.querySelector(".ct-playing").textContent.includes("e202s000c001"));
  await page.waitForFunction(() => document.querySelector(".ct-wave")?.getAttribute("aria-label") === "오디오 파형");
  assert.match(await el(".ct-wave").nth(1).getAttribute("aria-label"), /없음/);

  // Canvas zoom must not affect edit distances or cause a jump on pointerup.
  await el("#holder").evaluate(r => {r.style.transformOrigin="top left"; r.style.transform="scale(0.72)";});
  assert.ok((await fit()).removeFits,"The × stays centered on a zoomed Flow canvas");
  const edgeFrame=async()=>Number((await el(".ct-position").textContent()).match(/F(\d+)$/)[1]);
  const initial = await timeline();
  const five = [...initial, {...initial[3],id:"clip4"}];
  five[2] = {...initial[2],b:13,e:36}; // Room to extend either end of the middle cut.
  const showCuts = async cuts => {
    await page.evaluate(timeline=>window.echo({timeline}),cuts);
    assert.deepEqual(await timeline(),cuts);
    assert.equal(await count(),cuts.length);
  };
  const boxes = () => el(".ct-item").evaluateAll(items=>items.map(item=>{
    const {left,right}=item.getBoundingClientRect();
    return [left,right];
  }));
  const pixelsPerFrame = 1.25 * .72;
  const railLeft = (await el(".ct-rail").boundingBox()).x;
  function assertRipple(before,after,index,side,frames) {
    assert.equal(after.length,before.length);
    assert.ok(Math.abs(after[0][0]-railLeft)<.15,"The first cut must stay flush with the timeline");
    // A later source in-point shortens the cut. Only its right edge and later cuts move.
    const change = (side==="b" ? -frames : frames)*pixelsPerFrame;
    before.forEach((edges,i)=>edges.forEach((x,k)=>{
      const moving = i>index || (i===index && k===1);
      const expected = x + (moving ? change : 0);
      assert.ok(Math.abs(after[i][k]-expected)<.15,
        JSON.stringify({side,frames,clip:i+1,edge:k?"right":"left",expected,actual:after[i][k]}));
    }));
  }
  await showCuts(five);
  const originalBoxes = await boxes();
  async function trim(side,direction,{cancel=false,keep=false}={}) {
    const prior = await timeline();
    const total = prior.reduce((sum,c)=>sum+c.e-c.b+1,0);
    const handle = el(side==="b"?".ct-in":".ct-out").nth(2);
    const box = await handle.boundingBox();
    const x = Math.round(box.x+box.width/2), y = Math.round(box.y+box.height/2);
    const before = await boxes();
    const duration = await el(".ct-total").textContent();
    await page.mouse.move(x,y);
    await page.mouse.down();
    let frames;
    for(const distance of [4,8,5]) { // Reverse while holding the same edge.
      const dx = direction*distance;
      await page.mouse.move(x+dx,y,{steps:3});
      frames = (await edgeFrame())-prior[2][side];
      assert.ok(Math.abs(frames*pixelsPerFrame-dx)<.55,"The source frame must track the pointer at canvas zoom");
      const displayed = (await el(".ct-total").textContent()).match(/(\d+)f/);
      assert.equal(Number(displayed[1]),total+(side==="b" ? -frames : frames));
      assertRipple(before,await boxes(),2,side,frames);
    }
    if(cancel)await page.keyboard.press("Escape");
    await page.mouse.up();
    if(!cancel){
      const edited = structuredClone(prior);
      edited[2][side]+=frames;
      assert.deepEqual(await timeline(),edited);
      assertRipple(before,await boxes(),2,side,frames);
      if(keep)return;
      await handle.focus();
      await undo();
    }
    assert.deepEqual(await timeline(),prior);
    assert.equal(await el(".ct-total").textContent(),duration);
    assertRipple(before,await boxes(),2,side,0);
  }
  for(const side of ["b","e"]){
    await trim(side,1);
    await trim(side,-1);
    await trim(side,1,{cancel:true});
  }
  // Start a second drag from a committed in-point to catch accumulating front gaps.
  await trim("b",1,{keep:true});
  await trim("b",1,{cancel:true});
  await trim("b",1);
  await undo();
  assert.deepEqual(await timeline(),five);
  assertRipple(originalBoxes,await boxes(),2,"b",0);
  await showCuts(initial);
  // A single gesture owns its edge across fine/coarse changes, clamps and cancellation.
  const edgeBox=await el(".ct-out").nth(1).boundingBox();
  const ex=Math.round(edgeBox.x+edgeBox.width/2),ey=Math.round(edgeBox.y+edgeBox.height/2);
  await page.mouse.move(ex,ey);
  await page.mouse.down();
  await page.mouse.move(ex-5,ey);
  const coarse=await edgeFrame();
  assert.ok(coarse<initial[1].e);
  await page.keyboard.down("Shift");
  await page.mouse.move(ex-5,ey+1);
  assert.equal(await edgeFrame(),coarse,"Changing sensitivity must not move the edit");
  await page.mouse.move(ex-9,ey);
  assert.equal(await edgeFrame(),coarse-1);
  await page.keyboard.up("Shift");
  await page.mouse.up();
  assert.equal((await timeline())[1].e,coarse-1,"Pointer release retains the displayed frame");
  await el(".ct-out").nth(1).focus();
  await undo();
  assert.deepEqual(await timeline(),initial,"One undo for the entire gesture");
  await page.mouse.move(ex,ey);
  await page.mouse.down();
  await page.mouse.move(ex-35,ey);
  assert.equal(await edgeFrame(),initial[1].b);
  await page.mouse.move(ex-32,ey);
  assert.ok(await edgeFrame()>initial[1].b,"Direction reversal responds immediately at a clamp");
  await page.keyboard.press("Escape");
  await page.mouse.up();
  assert.deepEqual(await timeline(),initial,"Cancel must not persist a tentative duration");
  await page.mouse.move(ex,ey);
  await page.mouse.down();
  await page.mouse.move(ex-1,ey);
  await page.mouse.up();
  assert.deepEqual(await timeline(),initial,"A slightly moving click only selects the handle");
  // Observe the decoded video uploaded to the large monitor, not just the HUD.
  await page.evaluate(()=>{
    const canvas=document.querySelector('canvas[aria-label="편집 영상"]');
    const gl=canvas.getContext("webgl2"), ctx=gl || canvas.getContext("2d");
    const fn=gl?"texImage2D":"drawImage", draw=ctx[fn];
    ctx[fn]=function(...args){
      const result=draw.apply(ctx,args);
      const media=gl?args.at(-1):args[0];
      if(media instanceof HTMLVideoElement)window.drawnCut=[new URL(media.src).pathname,1+Math.round(media.currentTime*24)];
      return result;
    };
    window.endTrimCheck=()=>{delete ctx[fn];};
    window.cutNodes=[...document.querySelectorAll(".ct-item")];
  });
  const painted = f => page.waitForFunction(n=>window.drawnCut?.[0]==="/external/1.mp4" && window.drawnCut[1]===n,f);
  const beforeNudge=await boxes();
  const inHandle=el(".ct-in").nth(1), outHandle=el(".ct-out").nth(1);
  const back=el("[data-cut-prev]"), forward=el("[data-cut-next]");
  await inHandle.click();
  await forward.click();
  await painted(3);
  const oneShorter=structuredClone(initial);
  oneShorter[1].b++;
  assert.deepEqual(await timeline(),oneShorter);
  assertRipple(beforeNudge,await boxes(),1,"b",1);
  assert.match(await el(".ct-total").textContent(),/75f · 3\.13초/);
  assert.match(await el(".ct-position").textContent(),/시작 .*0:03\.13 · F3$/);
  assert.equal(await scrub.getAttribute("max"),"3124999");
  await page.keyboard.press("ArrowLeft");
  await painted(2);
  assert.deepEqual(await timeline(),initial);
  assertRipple(beforeNudge,await boxes(),1,"b",0);
  await outHandle.click();
  await page.keyboard.press("ArrowLeft");
  await painted(19);
  assert.deepEqual(await timeline(),initial.map((c,i)=>i===1?{...c,e:19}:c));
  assertRipple(beforeNudge,await boxes(),1,"e",-1);
  await forward.click();
  await painted(20);
  assert.deepEqual(await timeline(),initial);
  assertRipple(beforeNudge,await boxes(),1,"e",0);
  assert.ok(await page.evaluate(()=>window.cutNodes.every((c,i)=>c===document.querySelectorAll(".ct-item")[i])));
  // Clamp at a single frame and at the real source edge, with one undo per edit.
  await outHandle.press("Home");
  assert.ok(await back.isDisabled());
  assert.equal((await timeline())[1].e,2);
  await forward.click();
  await painted(3);
  await undo();
  assert.equal((await timeline())[1].e,2);
  await undo();
  assert.deepEqual(await timeline(),initial);
  await el(".ct-in").first().click();
  assert.ok(await back.isEnabled(),"The first clip may extend back to the first source frame");
  await back.click();
  assert.equal((await timeline())[0].b,1);
  assertRipple(beforeNudge,await boxes(),0,"b",-1);
  assert.ok(await back.isDisabled());
  await page.keyboard.press("ArrowRight");
  assert.deepEqual(await timeline(),initial);
  await el(".ct-out").last().click();
  assert.ok(await forward.isEnabled(),"The last clip may extend to the last source frame");
  await forward.click();
  assert.equal((await timeline())[3].e,21);
  await undo();
  assert.deepEqual(await timeline(),initial);
  await inHandle.click();
  await el(".cl-screen").focus();
  await page.keyboard.press("ArrowRight");
  await painted(3);
  assert.deepEqual(await timeline(),initial,"Monitor stepping leaves every cut unchanged");
  await page.keyboard.press("Shift+ArrowRight");
  await painted(8);
  await page.keyboard.press("ArrowDown");
  await page.waitForFunction(()=>window.drawnCut?.[0]==="/external/2.mp4");
  await page.keyboard.press("ArrowUp");
  await painted(2);
  await outHandle.click();
  await back.click();
  await page.keyboard.press("Shift+ArrowLeft");
  await painted(14);
  const shorter=initial.map((c,i)=>i===1?{...c,e:14}:c);
  assert.deepEqual(await timeline(),shorter,"Shift on the transport adjusts the selected edge without reordering cuts");
  await page.keyboard.press("Space");
  await page.waitForFunction(()=>window.drawnCut?.[0]==="/external/2.mp4");
  assert.equal(await el("[data-cut-review]").count(),1);
  assert.equal(await outHandle.getAttribute("aria-pressed"),"true");
  await page.waitForFunction(()=>window.drawnCut?.[0]==="/external/1.mp4");
  await page.keyboard.press("Space");
  await painted(14);
  assert.equal(await el("[data-hmb-cut-playing]").count(),0);
  assert.deepEqual(await timeline(),shorter);
  await undo();
  assert.equal((await timeline())[1].e,19);
  await page.keyboard.press("Control+Shift+z");
  assert.deepEqual(await timeline(),shorter);
  await undo();
  await undo();
  assert.deepEqual(await timeline(),initial);
  await inHandle.click();
  await page.keyboard.press("Space");
  await page.waitForFunction(()=>window.drawnCut?.[0]==="/external/0.mp4");
  await page.keyboard.press("Escape");
  await painted(2);
  assert.equal(await el("[data-cut-review],[data-hmb-cut-playing],[data-trim]").count(),0);
  await page.evaluate(()=>window.endTrimCheck());
  await el(".ct-delete").nth(1).click();
  assert.equal(await count(), 3);
  assert.deepEqual(await markedSources(),["clip0","clip2","clip3"]);
  await undo();
  assert.deepEqual(await markedSources(),["clip0","clip1","clip2","clip3"]);
  assert.deepEqual(await timeline(), initial);
  await el(".ct-clip").nth(0).dragTo(el(".ct-item").nth(2));
  assert.deepEqual((await timeline()).map(c=>c.id), ["clip1","clip2","clip0","clip3"]);
  await undo();
  assert.deepEqual(await timeline(), initial);

  // Add the same source repeatedly. The new cuts must own distinct trim, grade and sound.
  await el(".ct-clip").nth(1).click();
  await el(".ct-source").nth(2).dblclick();
  assert.equal(await count(), 5);
  await undo();
  assert.equal(await count(), 4);
  await el(".ct-source").nth(2).dblclick();
  await el(".ct-source").nth(2).dragTo(el(".ct-item").nth(1));
  assert.equal(await count(), 6);
  await el("[data-cut-mute]").click();
  await el("[data-adjust=contrast]").press("ArrowRight");
  await page.waitForFunction(() => window.last.timeline[2].g.contrast !== window.last.timeline[3].g.contrast);
  const edits = await timeline();
  assert.ok(edits[2].mute && !edits[3].mute);
  assert.deepEqual(edits.slice(2,5).map(c => [c.id,c.b,c.e]), [["clip2",1,48],["clip2",1,48],["clip2",2,20]]);
  await el("[data-cut-copy]").click();
  assert.ok((await timeline()).every(c => c.g.contrast === edits[2].g.contrast));
  await undo();
  assert.deepEqual(await timeline(), edits);
  await el(".ct-delete").nth(2).click();
  assert.equal(await count(), 5);

  // Pause in the click task so transport tests start on an exact frame even on slow GPUs.
  const selectAndPause = async target => {
    assert.ok(await target.evaluate(button=>{
      button.click();
      if(!document.querySelector("[data-hmb-cut-playing]"))return false;
      document.querySelector("[data-cut-play]").click();
      return true;
    }),"Clicking a source or cut starts playback immediately");
  };
  await selectAndPause(el(".ct-clip").first());
  // Advancing within the same clip moves the playhead without re-announcing
  // the same mute state or invalidating the rest of the transport on each frame.
  const stepped = await page.evaluate(() => {
    const q = selector => document.querySelector(selector);
    const position = q(".ct-position"), next = q("[data-cut-next]");
    const before = position.textContent;
    next.click();
    const first = position.textContent;
    const observer = new MutationObserver(() => {});
    observer.observe(q("[data-cut-transport]"), {subtree:true, attributes:true, attributeFilter:["aria-pressed","disabled"]});
    next.click();
    const second = position.textContent;
    const writes = observer.takeRecords().length;
    observer.disconnect();
    q("[data-cut-prev]").click();
    q("[data-cut-prev]").click();
    return {moved:before!==first && first!==second, restored:before===position.textContent, writes};
  });
  assert.deepEqual(stepped, {moved:true, restored:true, writes:0});
  const monitor = el(".cl-screen"), toggle = el(".cl-screen [data-preview-toggle]");
  const focusVideo = async () => {
    await monitor.focus();
    assert.equal(await el(".cl-screen:focus").count(),1);
  };
  const frameNumber = async () => Number((await el(".ct-position").textContent()).match(/F(\d+)$/)[1]);
  const isPlaying = async () => await el("[data-hmb-cut-playing]").count() === 1;
  const beforeKeys = await timeline();
  const checkToggle = async action => {
    assert.equal(await toggle.count(),1);
    assert.equal(await toggle.getAttribute("data-action"),action);
    assert.ok(await toggle.evaluate(icon => {
      const area=icon.closest(".cl-screen").getBoundingClientRect(), box=icon.getBoundingClientRect();
      return !icon.hidden && box.width>0 && box.height>0 &&
        Math.abs(box.left+box.width/2-area.left-area.width/2)<2 &&
        Math.abs(box.top+box.height/2-area.top-area.height/2)<2;
    }),"The playback indicator is centered on the video");
  };
  // Both the video surface and its center toggle once, even through a scaled Flow viewport.
  await el("[data-view=original]").click();
  await monitor.hover({position:{x:64,y:72}});
  await checkToggle("play");
  await monitor.click({position:{x:64,y:72}});
  assert.ok(await isPlaying());
  assert.equal(await el(".cl-screen:focus").count(),1);
  await checkToggle("pause");
  await page.waitForFunction(() => !document.querySelector(".ct-position").textContent.endsWith("F2"));
  await monitor.click();
  assert.ok(!await isPlaying());
  await checkToggle("play");
  const pausedFrame = await frameNumber();
  await page.evaluate(() => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  assert.equal(await frameNumber(),pausedFrame);
  assert.deepEqual(await timeline(),beforeKeys);
  assert.deepEqual(await page.evaluate(()=>window.commands),[]);
  await selectAndPause(el(".ct-clip").first());
  await page.evaluate(() => {
    window.leakedKeys = [];
    window.addEventListener("keydown", e => {
      if (e.target.matches(".cl-screen")) window.leakedKeys.push(e.key);
    });
  });
  await focusVideo();
  await page.keyboard.press("ArrowLeft");
  assert.equal(await frameNumber(),2);
  await page.keyboard.press("ArrowRight");
  assert.equal(await frameNumber(),3);
  await page.keyboard.press("ArrowLeft");
  assert.equal(await frameNumber(),2);
  await page.keyboard.down("Space");
  await page.keyboard.down("Space");
  await page.keyboard.up("Space");
  assert.ok(await isPlaying());
  await checkToggle("pause");
  await page.waitForFunction(() => !document.querySelector(".ct-position").textContent.endsWith("F2"));
  await page.keyboard.press("Space");
  assert.ok(!await isPlaying());
  await checkToggle("play");
  assert.deepEqual(await page.evaluate(() => window.leakedKeys), []);
  await selectAndPause(el(".ct-clip").nth(1));
  await focusVideo();
  await page.keyboard.press("ArrowLeft");
  assert.equal(await frameNumber(),20);
  await page.keyboard.press("ArrowRight");
  assert.equal(await frameNumber(),beforeKeys[1].b);
  await page.keyboard.press("Space");
  await page.keyboard.press("ArrowRight");
  assert.ok(!await isPlaying());
  const frameStyles = () => el(".ct-source").evaluateAll(buttons => buttons.map(b => {
    const css = getComputedStyle(b), canvas = b.querySelector("canvas");
    return {frame:[css.borderTopColor,b.offsetWidth,b.offsetHeight,canvas.offsetWidth,canvas.offsetHeight],
      selected:b.getAttribute("aria-pressed")==="true",filter:getComputedStyle(canvas).filter,buttonFilter:css.filter};
  }));
  const idleFrames = await frameStyles();
  assert.deepEqual(idleFrames.slice(0,5).map(s => s.frame[0]), [
    "rgb(244, 114, 182)", "rgb(59, 130, 246)", "rgb(16, 185, 129)", "rgb(139, 92, 246)", "rgb(234, 179, 8)"
  ], "All five Generator shot colors remain visible");
  assert.equal(idleFrames.filter(s=>s.selected).length,0);
  assert.equal(await el(".ct-selected .ct-marker").count(),1);
  await el(".ct-source").nth(6).click();
  assert.ok(await isPlaying());
  await page.keyboard.press("Space");
  assert.ok(!await isPlaying());
  await page.keyboard.press("ArrowUp");
  const selectedFrames = await frameStyles();
  assert.deepEqual(await markedSources(),["clip0","clip1","clip2","clip3"],"Auditioning an unused source does not mark it");
  assert.ok(!idleFrames[6].selected && selectedFrames[6].selected);
  assert.equal(selectedFrames.filter(s=>s.selected).length,1);
  assert.equal(await el(".ct-selected,.ct-marker,.ct-clip[aria-pressed=true]").count(),0);
  assert.deepEqual(selectedFrames.map(s => s.frame), idleFrames.map(s => s.frame), "Keep every Generator border and thumbnail size");
  for (const group of [idleFrames,selectedFrames]) {
    for (const item of group) {
      assert.equal(item.buttonFilter,"none");
      assert.equal(item.filter,item.selected ? "none" : "brightness(0.6) saturate(0.8)");
    }
  }
  assert.ok((await fit()).evenFrames);
  await page.keyboard.press("Shift+Tab");
  assert.ok(await el(".ct-source").nth(5).evaluate(b => {
    const css = getComputedStyle(b);
    return b.matches(":focus-visible") && css.outlineStyle === "solid" &&
      -parseFloat(css.outlineOffset) > parseFloat(css.borderTopWidth) + parseFloat(css.outlineWidth);
  }), "The keyboard focus ring stays inside the shot border");
  await focusVideo();
  await page.keyboard.press("ArrowRight");
  assert.equal(await frameNumber(),2);
  await page.keyboard.press("Space");
  await page.waitForFunction(() => !document.querySelector(".ct-position").textContent.endsWith("F2"));
  await page.keyboard.press("Space");
  assert.match(await el(".ct-playing").textContent(), /e202s006c001/);
  assert.deepEqual(await timeline(),beforeKeys);
  const parked = await frameNumber();
  await el("[data-view=compare]").click();
  const wipe = el("[data-wipe-handle]");
  const handleBox = await wipe.boundingBox(), monitorBox = await monitor.boundingBox();
  const handleY = handleBox.y+handleBox.height/2;
  await page.mouse.move(handleBox.x+handleBox.width/2,handleY);
  await page.mouse.down();
  await page.mouse.move(monitorBox.x+monitorBox.width*.75,handleY,{steps:5});
  await page.mouse.up();
  assert.ok(Math.abs(Number(await wipe.getAttribute("aria-valuenow"))-75)<=1);
  assert.ok(!await isPlaying(),"Dragging the comparison handle must not toggle playback");
  await wipe.focus();
  await page.keyboard.press("ArrowLeft");
  assert.equal(await frameNumber(),parked);
  await el("[data-view=original]").click();
  await page.keyboard.press("Space");
  assert.ok(!await isPlaying());
  // Same file, two independent ranges. The hidden cut must never cap source playback.
  const top = el(".ct-source").nth(1), cut = el(".ct-clip").nth(1);
  const editMax=String(Math.round(beforeKeys.reduce((n,c)=>n+c.e-c.b+1,0)*1e6/24)-1);
  await cut.click();
  assert.ok(await isPlaying());
  assert.equal(await el(".ct-source[aria-pressed=true]").count(),0);
  assert.equal(await cut.getAttribute("aria-pressed"),"true");
  assert.equal(await scrub.getAttribute("max"),editMax);
  await top.click();
  assert.ok(await isPlaying());
  assert.equal(await scrub.getAttribute("max"),"1999999");
  assert.equal(await top.getAttribute("aria-pressed"),"true");
  assert.equal(await el(".ct-selected,.ct-marker,.ct-clip[aria-pressed=true]").count(),0);
  assert.equal(await el("[data-cut-copy]").isDisabled(),true);
  assert.equal(await el(".cl-grade-body").evaluate(b=>b.inert),true);
  await page.waitForFunction(()=>Number(document.querySelector(".ct-position").textContent.split("F").pop())>20);
  assert.match(await el(".ct-playing").textContent(),/원본 전체 · e202s001c001/);
  await selectAndPause(top);
  assert.equal(await frameNumber(),1);
  await top.press("Shift+ArrowRight");
  assert.equal(await frameNumber(),6);
  await scrub.press("End");
  assert.equal(await frameNumber(),48);
  await el(".ct-out").first().hover();
  await page.mouse.down();
  await page.keyboard.press("Escape");
  await page.mouse.up();
  assert.equal(await top.getAttribute("aria-pressed"),"true");
  assert.equal(await frameNumber(),48);
  await top.click();
  await page.waitForFunction(()=>document.querySelector(".ct-position").textContent.endsWith("F48") &&
    !document.querySelector("[data-hmb-cut-playing]"));
  assert.equal(await top.getAttribute("aria-pressed"),"true");
  await cut.click();
  assert.ok(await isPlaying());
  assert.equal(await el(".ct-source[aria-pressed=true]").count(),0);
  assert.equal(await el(".ct-selected .ct-marker").count(),1);
  assert.equal(await el(".cl-grade-body").evaluate(b=>b.inert),false);
  await page.waitForFunction(()=>document.querySelector(".ct-clip[aria-pressed=true]") === document.querySelectorAll(".ct-clip")[2]);
  assert.match(await el(".ct-info").textContent(),/e202s002c001 · F1 – F48/);
  assert.equal(await el(".ct-item").nth(2).locator(".ct-film canvas").first().evaluate(c=>getComputedStyle(c).filter),"none");
  assert.equal(await el(".ct-item").nth(1).locator(".ct-film canvas").first().evaluate(c=>getComputedStyle(c).filter),"brightness(0.6) saturate(0.8)");
  await selectAndPause(cut);
  assert.equal(await frameNumber(),beforeKeys[1].b);
  assert.equal(await scrub.getAttribute("max"),editMax);
  assert.deepEqual(await timeline(),beforeKeys);
  assert.deepEqual(await page.evaluate(()=>window.commands),[]);
  await el(".ct-clip").first().click();
  assert.ok(await isPlaying());
  await page.waitForFunction(() => document.querySelector(".ct-playing").textContent.includes("e202s001c001"));
  await el("[data-cut-play]").click();
  await el("[data-view=boundary]").click();
  await el(".ct-half").nth(1).waitFor({state:"visible"});
  assert.equal(await el(".ct-half").count(), 2);
  await selectAndPause(el(".ct-clip").first());
  assert.equal(await el("[data-view=graded]").getAttribute("aria-pressed"),"true");
  await el("[data-cut-next]").click();
  await el("[data-cut-split]").click();
  const split = await timeline();
  assert.equal(split.length, 6);
  assert.deepEqual(split.slice(0,2).map(c => [c.id,c.b,c.e]), [["clip0",2,2],["clip0",3,20]]);

  await page.evaluate(() => window.echo({status:{phase:"working"}, revision:window.last.revision+1}));
  assert.ok(await el(".ct-delete").first().isDisabled());
  assert.ok(await el(".ct-load").isDisabled());
  assert.ok(await el(".ct-refresh").isDisabled());
  assert.ok(await removeSource("clip4").isDisabled());
  await page.evaluate(() => window.echo({status:{phase:"idle"}, gallery:window.last.gallery.slice(0,7), revision:window.last.revision+1}));
  const exact = await fit();
  assert.equal(exact.visible, 7);
  assert.ok(exact.max <= 1, "All seven sources fit without hidden scrollable content");
  assert.equal(await scroll.isVisible(), false, "Seven sources need no scrollbar");
  await page.evaluate(() => window.echo({gallery:window.last.gallery.slice(0,5), revision:window.last.revision+1}));
  assert.equal(await el(".ct-scroll").isVisible(), false);
  assert.ok(await el(".ct-delete").first().isEnabled());
  assert.equal(await el("[data-action=refresh_cut_gallery]").count(),1);
  assert.equal(await el(".ct-refresh").textContent(),"새로고침");
  const beforeRefresh = await timeline();
  await selectAndPause(el(".ct-clip").nth(2));
  await el("[data-cut-next]").click();
  const activeBefore = await frameNumber();
  assert.equal(activeBefore,beforeRefresh[2].b+1);
  await el(".ct-refresh").click();
  assert.deepEqual(await page.evaluate(() => window.commands.map(c=>c.action)), ["refresh_cut_gallery"]);
  await page.evaluate(() => {
    window.previousGallery=window.last.gallery;
    const [old,manual,...rest]=window.previousGallery;
    window.echo({gallery:[{...old,timeline_only:true,url:""},manual,...rest,
      {...rest[0],id:"added",name:"new.mov"}],revision:window.last.revision+1});
  });
  assert.equal(await el('.ct-source[data-source="clip0"]').count(),0);
  assert.equal(await el('.ct-source[data-source="clip1"]').count(),1);
  assert.equal(await el('.ct-source[data-source="added"]').count(),1);
  assert.deepEqual(await markedSources(),["clip1","clip2","clip3"],"A refreshed card sharing a path but not a source ID stays unmarked");
  assert.deepEqual(await removableIds(),["clip1","clip4"]);
  assert.deepEqual(await timeline(),beforeRefresh);
  assert.equal(await count(),beforeRefresh.length);
  assert.equal(await el(".ct-clip").nth(2).getAttribute("aria-pressed"),"true");
  assert.equal(await frameNumber(),activeBefore);
  await el(".ct-clip").first().click();
  assert.ok(await el("[data-cut-play]").isDisabled());
  assert.equal(await el("[data-cut-screen] > .ct-message").textContent(),"원본 미리보기를 사용할 수 없습니다.");
  await page.evaluate(() => window.echo({gallery:window.previousGallery.map(row=>({...row,timeline_only:true})),
    revision:window.last.revision+1}));
  assert.equal(await el(".ct-source").count(),0);
  assert.deepEqual(await removableIds(),[],"Timeline-only sources have no gallery actions");
  assert.ok(await el(".ct-none").isVisible());
  assert.equal(await count(),beforeRefresh.length);
  await page.evaluate(() => window.echo({gallery:[...window.last.gallery,{...window.previousGallery[0],id:"appended"}],
    revision:window.last.revision+1}));
  assert.equal(await el(".ct-source").count(),1);
  assert.equal(await el(".ct-none").count(),0);
  await page.evaluate(() => window.echo({gallery:window.previousGallery,revision:window.last.revision+1}));
  // A blank timeline is an action only after a source is available.
  await page.evaluate(() => {
    window.savedSources=window.last.gallery;
    window.echo({source:{},timeline:[],gallery:[],revision:window.last.revision+1});
  });
  await el(".ct-none").waitFor({state:"visible"});
  assert.equal(await el("button.ct-drop").count(), 0);
  assert.ok(await toggle.isHidden(),"An empty monitor has no playback action");
  assert.ok(!await el(".cl-seam").isVisible());
  assert.ok(!await el(".cl-label").first().isVisible());
  const hints = await el(".ct-none,.cl-empty,.ct-drop").evaluateAll(items => items.map(item => {
    const css=getComputedStyle(item);
    return [css.backgroundColor,css.borderColor,item.querySelector("svg path")?.getAttribute("d"),item.querySelector("strong")?.textContent];
  }));
  assert.equal(hints.length, 3);
  for (const column of [0,1,2,3]) {
    assert.ok(hints.every(item=>item[column]));
    assert.equal(new Set(hints.map(item=>item[column])).size,3);
  }
  await page.evaluate(() => window.echo({gallery:window.savedSources, revision:window.last.revision+1}));
  await el(".ct-source").nth(1).click();
  assert.deepEqual(await markedSources(),[]);
  assert.ok(await removeSource("clip1").isEnabled());
  await el("button.ct-drop").click();
  assert.deepEqual((await timeline()).map(c=>c.id),["clip1"]);
  assert.deepEqual(await markedSources(),["clip1"]);
  assert.ok(await removeSource("clip1").isDisabled());
  await el(".ct-source").nth(1).dblclick();
  assert.equal(await count(),2);
  await el(".ct-delete").last().click();
  assert.deepEqual(await markedSources(),["clip1"],"Retain the mark until the last use is removed");
  assert.ok(await removeSource("clip1").isDisabled());
  await el(".ct-delete").click();
  assert.deepEqual(await markedSources(),[]);
  assert.ok(await removeSource("clip1").isEnabled(),"Release the source only after its last clip is removed");
  assert.ok(await el("button.ct-drop").isEnabled());
  // Each source is quantized separately to at least one output frame.
  await page.evaluate(()=>window.echo({gallery:window.savedSources.map((s,i)=>i===1?{...s,fps:60,frames:120}:s),
    timeline:[{id:"clip0",b:1,e:24},{id:"clip1",b:1,e:1},{id:"clip1",b:3,e:3}]}));
  assert.match(await el(".ct-total").textContent(),/26f · 1\.08초/);
  await el(".ct-out").first().click();
  await page.keyboard.press("Space");
  await page.waitForFunction(()=>document.querySelector(".ct-playing").textContent.includes("e202s001c001"));
  await page.keyboard.press("Escape");
  assert.deepEqual((await timeline()).map(c=>[c.b,c.e]),[[1,24],[1,1],[3,3]]);
  // The Python host returns a revision one higher than the edit it accepted.
  // Deliver that response after a second click, while the same handle is active.
  {
    await page.evaluate(()=>{
      window.pendingCuts=[];
      window.opts.onChange=data=>window.pendingCuts.push(data);
      window.echo({revision:window.last.revision+1,
        gallery:window.savedSources.map(s=>({...s,frames:200,duration:200/24})),
        timeline:[60,145,38,40,85].map((n,i)=>({id:"clip"+i,b:5,e:4+n}))});
    });
    const ack=async i=>page.evaluate(i=>{
      const edit=window.pendingCuts[i];
      window.echo({...edit,revision:edit.revision+1});
    },i);
    const slot=el(".ct-item").nth(3);
    const badge=slot.locator(".ct-caption small");
    const checkLength=async (n,side)=>{
      assert.equal(await badge.textContent(),n+"f");
      assert.ok(await badge.evaluate(b=>{
        const box=b.getBoundingClientRect(), item=b.closest(".ct-item");
        return box.width>0 && box.left>=item.getBoundingClientRect().left &&
          box.right<=item.querySelector(".ct-delete").getBoundingClientRect().left;
      }),"Keep the used length visible, even on a one-frame cut");
      for (const text of [await slot.locator(".ct-clip").getAttribute("title"),
        await slot.locator(".ct-clip").getAttribute("aria-label"),await el(".ct-playing").getAttribute("title")])
        assert.ok(text.includes(" · "+n+"f · ") && !text.includes("200f"));
      assert.equal(await slot.locator(".ct-"+side).getAttribute("aria-pressed"),"true");
      assert.equal(await el(".ct-edge[aria-pressed=true]").count(),1);
      assert.ok((await el(".ct-total").textContent()).includes(" · "+(328+n)+"f · "));
    };
    assert.match(await el(".ct-source").nth(3).getAttribute("title"),/ · 200f · /);
    await slot.locator(".ct-in").click();
    await checkLength(40,"in");
    await forward.dblclick();
    await ack(0);
    await checkLength(38,"in");
    await forward.click();
    await ack(1);
    await checkLength(37,"in");
    await ack(2);
    await slot.locator(".ct-out").click();
    await back.dblclick();
    await ack(3);
    await checkLength(35,"out");
    await ack(4);
    await page.evaluate(()=>window.echo({revision:window.last.revision+1,
      gallery:window.last.gallery.map((s,i)=>i===3?{...s,name:"refreshed.mov"}:s)}));
    await checkLength(35,"out");
    await forward.click();
    await ack(5);
    await checkLength(36,"out");
    assert.deepEqual((await timeline()).map(c=>[c.b,c.e]),[[5,64],[5,149],[5,42],[8,43],[5,89]]);
    await slot.locator(".ct-out").press("Home");
    await ack(6);
    await checkLength(1,"out");
    assert.ok(await back.isDisabled());
    await forward.click();
    await ack(7);
    await checkLength(2,"out");

    // A trim's delayed Python echo must not replace a newer color edit.
    const enable=el("[data-enable]"), contrast=el("[data-adjust=contrast]");
    await forward.click();
    await enable.click();
    await ack(8);
    await checkLength(3,"out");
    assert.ok(await enable.isChecked());
    await forward.click();
    await ack(9);
    await ack(10);
    await checkLength(4,"out");
    assert.equal((await timeline())[3].g.enabled,true);

    await back.click();
    await contrast.press("ArrowRight");
    const adjusted=await contrast.inputValue();
    await ack(11);
    await checkLength(3,"out");
    assert.equal(await contrast.inputValue(),adjusted);
    await slot.locator(".ct-out").click();
    await forward.click();
    await ack(12);
    await ack(13);
    await checkLength(4,"out");
    assert.equal(await contrast.inputValue(),adjusted);

    // Deliver the echo in the same turn as slider input, before its 180ms commit.
    await forward.click();
    const dragged=await contrast.evaluate(slider=>{
      slider.stepUp();
      const value=slider.value;
      slider.dispatchEvent(new Event("input",{bubbles:true}));
      const edit=window.pendingCuts[14];
      window.echo({...edit,revision:edit.revision+1});
      return value;
    });
    await page.waitForFunction(()=>window.pendingCuts.length===16);
    await ack(15);
    await checkLength(5,"out");
    assert.equal(await contrast.inputValue(),dragged);
    await forward.click();
    await ack(16);
    await checkLength(6,"out");
    assert.equal(await contrast.inputValue(),dragged);

    // Focus alone must not send gallery keys to the selected cut or the host.
    const galleryFocus=async()=>{
      await el(".ct-source").nth(3).focus();
      await page.keyboard.press("Shift+Tab");
      assert.equal(await el(".ct-source[data-source=clip2]:focus").count(),1);
      for (const key of ["ArrowLeft","Shift+ArrowRight","Delete","Backspace","s","i","o"])
        await page.keyboard.press(key);
      assert.equal(await page.evaluate(()=>window.pendingCuts.length),17);
      assert.equal(await count(),5);
    };
    await galleryFocus();
    await checkLength(6,"out");
    await slot.locator(".ct-out").press("Escape");
    await galleryFocus();
    await slot.locator(".ct-out").click();
    await checkLength(6,"out");
    await page.evaluate(()=>{
      window.opts.onChange=window.echo;
      delete window.pendingCuts;
      window.echo({revision:window.last.revision+1,
        gallery:window.last.gallery.map((s,i)=>i===3?{...s,path:"C:/test/replaced.mov"}:s)});
    });
    assert.equal(await el("[data-trim],.ct-edge[aria-pressed=true]").count(),0);
  }
  await page.evaluate(()=>window.echo({gallery:window.savedSources,timeline:[]}));
  await el("[data-cut-load]").click();
  assert.deepEqual(await page.evaluate(() => window.commands.map(c=>[c.action,c.gallery===true])),
    [["refresh_cut_gallery",false],["browse_video",true]]);

  const binding = {channel_uuid:"cut-channel",shot_uuid:"cut-shot"};
  const catalog = {schema:"hmb-shot-routing-catalog",version:1,publisher_instance_uuid:"cut-publisher",
    channel_uuid:binding.channel_uuid,generation:1,metadata_sha256:"a".repeat(64),
    shots:[{shot_uuid:binding.shot_uuid,number:1,name:"e202s001c001",revision:1}]};
  // A manual import can be removed independently of its neighbouring Generator
  // takes. Never infer permission from the model, mode, URL or file name.
  for (const shot of [{shot_uuid:"",channel_uuid:""},binding]) {
    await page.evaluate(({shot,catalog})=>{
      const gallery=window.savedSources.map(s=>({...s,shot_uuid:shot.shot_uuid}));
      const revision=Math.max(window.last.revision,window.commands.at(-1)?.state.revision||0)+1;
      window.commands.length=0;
      window.echo({revision,shot,shot_catalog:catalog,source:{...gallery[0],...shot},gallery,
        timeline:[{id:"clip1",b:3,e:19}]});
    },{shot,catalog});
    assert.equal(await el("[data-shot-selector]").inputValue(),shot.shot_uuid?"__hmb_binding__":"__hmb_only__");
    assert.deepEqual(await removableIds(),["clip1","clip4"]);
    assert.deepEqual(await markedSources(),["clip1"]);
    const inUse=removeSource("clip1"), free=removeSource("clip4");
    assert.ok(await inUse.isDisabled());
    assert.match(await inUse.getAttribute("title"),/타임라인/);
    assert.ok(await free.isEnabled());
    assert.ok(await free.getAttribute("aria-label"));
    await inUse.dispatchEvent("click");
    await free.dragTo(el(".ct-item").first());
    assert.equal(await count(),1,"The × is not a drag handle for inserting a clip");
    assert.deepEqual(await page.evaluate(()=>window.commands),[]);
    const revision=await page.evaluate(()=>window.last.revision);
    // Simulate a pending slider change immediately before the real click.
    await free.evaluate(button=>button.addEventListener("click",()=>{
      const slider=document.querySelector("[data-adjust=contrast]");
      slider.value="1"; slider.dispatchEvent(new Event("input",{bubbles:true}));
    },{once:true,capture:true}));
    await free.click();
    const requests=await page.evaluate(()=>window.commands);
    assert.deepEqual(requests.map(c=>[c.action,c.source_id,c.state.shot.shot_uuid]),
      [["remove_cut_source","clip4",shot.shot_uuid]]);
    const request=requests[0];
    assert.ok(request.state.revision>revision);
    assert.deepEqual(request.state.timeline.map(c=>[c.id,c.b,c.e,c.g.contrast]),[["clip1",3,19,.25]]);
    assert.ok(!await isPlaying(),"Clicking × must not audition the source");
    assert.equal(await el(".ct-source[aria-pressed=true]").count(),0);
    await free.dispatchEvent("dblclick");
    assert.equal(await count(),1,"Double-clicking × must not add a cut");
    await page.evaluate(()=>{
      const {source_id,state}=window.commands[0];
      window.echo({...state,revision:state.revision+1,gallery:state.gallery.filter(row=>row.id!==source_id)});
    });
    assert.equal(await el('.ct-source[data-source="clip4"]').count(),0);
    assert.equal(await el(".ct-source").count(),4);
    assert.deepEqual(await removableIds(),["clip1"]);
    assert.deepEqual(await markedSources(),["clip1"]);
    assert.deepEqual(await timeline(),request.state.timeline);
    assert.ok(!await isPlaying());
  }

  // A Generator can start on the bound Shot while the editor is already playing.
  // Its lock arrives independently of the LUT revision and the LUT's own work.
  await page.evaluate(shot => {
    const gallery = window.savedSources.slice(0,2).map(source=>({...source,shot_uuid:shot.shot_uuid}));
    window.commands.length=0;
    window.echo({revision:window.last.revision+1,shot,project_id:"cut-project",
      source:{...gallery[0],...shot},gallery,timeline:[{id:gallery[0].id,b:1,e:48}]});
    document.querySelector(".ct-clip").click();
    window.echo({shot_edit_locks:[shot]});
  },binding);
  assert.equal(await el("[data-shot-selector]").inputValue(),"__hmb_binding__");
  assert.doesNotMatch(await el("[data-status]").textContent(),/읽기 전용|read only/i);
  const activity = el("[data-lut-activity]");
  assert.equal(await activity.count(),1);
  assert.ok(await activity.isHidden(),"A Generator lock alone is not a LUT operation");
  assert.ok(await isPlaying(),"A Generator lock must not stop an active cut");
  await page.waitForFunction(()=>!document.querySelector(".ct-position").textContent.endsWith("F1"));
  await el("[data-cut-play]").click();
  await el(".ct-in").first().press("ArrowRight");
  assert.equal((await timeline())[0].b,2);
  // Catalog-only renumbering must repaint every take and its timeline
  // occurrence without replacing media, interrupting playback or losing undo.
  const recolor = await page.evaluate(() => {
    const row=window.last.shot_catalog.shots[0];
    const reorder = order => {
      const shots=order.map((id,i)=>({...row,shot_uuid:id===4?row.shot_uuid:"other-"+id,number:i+1}));
      window.echo({shot_catalog:{...window.last.shot_catalog,generation:window.last.shot_catalog.generation+1,shots}});
    };
    const items=[...document.querySelectorAll(".ct-source,.ct-item")];
    const colors=()=>items.map(el=>el.style.getPropertyValue("--ct-color"));
    const original=JSON.stringify([window.last.source,window.last.gallery,window.last.timeline]);
    reorder([1,2,3,4,5]);
    const before=colors();
    document.querySelector(".ct-clip").click();
    const position=document.querySelector(".ct-position").textContent;
    reorder([1,4,2,3,5]);
    return {before,after:colors(),retained:items.every(el=>el.isConnected),
      playing:!!document.querySelector("[data-hmb-cut-playing]"),
      samePosition:document.querySelector(".ct-position").textContent===position,
      unchanged:JSON.stringify([window.last.source,window.last.gallery,window.last.timeline])===original};
  });
  assert.deepEqual(recolor,{before:Array(3).fill("#8B5CF6"),after:Array(3).fill("#3B82F6"),
    retained:true,playing:true,samePosition:true,unchanged:true});
  await page.keyboard.press("Space");
  await undo();
  assert.equal((await timeline())[0].b,1);
  await page.keyboard.press("Control+Shift+z");
  assert.equal((await timeline())[0].b,2);
  await el(".ct-source").nth(1).dblclick();
  assert.deepEqual((await timeline()).map(c=>[c.id,c.b,c.e]),[["clip0",2,48],["clip1",1,48]]);
  await el("[data-adjust=contrast]").press("ArrowRight");
  await page.waitForFunction(()=>window.last.timeline[1].g.contrast===.25);
  await el("[data-cut-copy]").click();
  const editedDuringGeneration = await timeline();
  assert.ok(editedDuringGeneration.every(c=>c.g.enabled && c.g.contrast===.25));
  await el(".ct-refresh").click();
  await el(".ct-load").click();
  assert.deepEqual(await page.evaluate(()=>window.commands.map(c=>[c.action,c.gallery===true,c.state.shot.shot_uuid])),
    [["refresh_cut_gallery",false,binding.shot_uuid],["browse_video",true,binding.shot_uuid]]);
  assert.deepEqual(await page.evaluate(()=>window.last.shot_edit_locks),[binding]);

  // Native locking and this LUT's own export still protect the current edit.
  const protectedControls = [".ct-in",".ct-delete",".ct-refresh",".ct-load","[data-cut-copy]"];
  await page.evaluate(()=>window.ctrl.update({...window.opts,value:window.last,disabled:true}));
  for (const selector of [...protectedControls,"[data-adjust=contrast]"]) assert.ok(await el(selector).first().isDisabled(),selector);
  await page.evaluate(()=>window.echo({}));
  for (const selector of protectedControls) assert.ok(await el(selector).first().isEnabled(),selector);
  await page.evaluate(()=>window.echo({status:{phase:"exporting"},revision:window.last.revision+1}));
  for (const selector of protectedControls) assert.ok(await el(selector).first().isDisabled(),selector);
  assert.ok(await el("[data-action=export]").isDisabled());
  await page.evaluate(()=>window.echo({status:{phase:"idle"},revision:window.last.revision+1}));
  for (const selector of protectedControls) assert.ok(await el(selector).first().isEnabled(),selector);

  // The host reports output stages without advancing the authored edit revision.
  await selectAndPause(el(".ct-clip").first());
  await el("[data-view=graded]").click();
  await monitor.hover();
  const activityRevision = await page.evaluate(()=>window.last.revision);
  const layoutBoxes = () => page.evaluate(()=>[".cl-screen",".ct-gallery",".ct-rail"].map(selector=>{
    const {x,y,width,height}=document.querySelector(selector).getBoundingClientRect();
    return [x,y,width,height];
  }));
  const idleBoxes = await layoutBoxes();
  const stage = async (patch,name,label,percent=null) => {
    await page.evaluate(p=>window.echo(p),patch);
    assert.deepEqual(await layoutBoxes(),idleBoxes,"Activity must not move the preview or timeline");
    assert.equal(await activity.isVisible(),!!name,JSON.stringify(patch));
    if (!name) return;
    assert.equal(await activity.getAttribute("data-stage"),name);
    assert.match(await activity.locator("[data-activity-label]").innerText(),label);
    assert.ok(await el("[data-status]").isHidden(),"Do not repeat the running status in the timeline");
    assert.equal(await el(".hmb-color-lut progress").count(),1);
    const bar = activity.locator("progress"), value = activity.locator("[data-activity-percent]");
    assert.ok(await bar.isVisible());
    if (percent===null) {
      assert.equal(await bar.evaluate(p=>p.position),-1,"No stale 100% after encoding");
      assert.ok(await value.isHidden() || !(await value.innerText()).includes("%"));
    } else {
      assert.equal(await bar.evaluate(p=>Math.round(p.position*100)),percent);
      assert.ok(await value.isVisible());
      assert.equal((await value.innerText()).trim(),percent+"%");
    }
  };
  await stage({status:{phase:"working",message:"원본 영상 인코딩 중…",progress:.375}},"encoding",/인코딩/,38);
  const overlay = await activity.evaluate(async panel=>{
    const screen=panel.closest(".cl-screen"), icon=screen.querySelector("[data-preview-toggle]");
    await Promise.allSettled(icon.getAnimations().map(a=>a.finished));
    const area=screen.getBoundingClientRect(), box=panel.getBoundingClientRect(), css=getComputedStyle(panel);
    const play=icon.getBoundingClientRect();
    const alpha=Number(/^rgba\(.*?,\s*([\d.]+)\)$/.exec(css.backgroundColor)?.[1]);
    return {centered:Math.abs(box.x+box.width/2-area.x-area.width/2)<2 &&
        Math.abs(box.y+box.height/2-area.y-area.height/2)<2,
      translucent:alpha>0 && alpha<1,passThrough:css.pointerEvents==="none",
      noOverlap:!icon.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}) ||
        play.right<=box.left || play.left>=box.right || play.bottom<=box.top || play.top>=box.bottom};
  });
  assert.deepEqual(overlay,{centered:true,translucent:true,passThrough:true,noOverlap:true});
  await monitor.click();
  assert.ok(await isPlaying(),"Click through the centered activity indicator");
  await page.keyboard.press("Space");
  assert.ok(!await isPlaying());
  await el("[data-view=compare]").click();
  const activeHandle = await wipe.boundingBox(), activeMonitor = await monitor.boundingBox();
  const y = activeHandle.y+activeHandle.height/2;
  await page.mouse.move(activeHandle.x+activeHandle.width/2,y);
  await page.mouse.down();
  await page.mouse.move(activeMonitor.x+activeMonitor.width*.3,y,{steps:5});
  await page.mouse.up();
  assert.ok(Math.abs(Number(await wipe.getAttribute("aria-valuenow"))-30)<=1);
  assert.ok(!await isPlaying() && await activity.isVisible());
  await el("[data-view=graded]").click();
  await stage({status:{phase:"working",message:"영상 저장 중…",progress:1}},"saving",/저장/);
  await stage({status:{phase:"complete",progress:1},web_upload:{phase:"uploading",reason:"웹 업로드 중…"}},
    "uploading",/업로드/);
  await stage({web_upload:{phase:"complete"},lut_activity:"publishing"},"publishing",/게시/);
  await stage({lut_activity:"checking"},"checking",/확인/);
  await stage({lut_activity:"review"},"review",/미리보기/);
  await stage({lut_activity:""});
  for (const phase of ["error","cancelled"]) {
    await stage({status:{phase:"complete",progress:1},lut_activity:"publishing"},"publishing",/게시/);
    await stage({lut_activity:"",status:{phase,message:"영상 저장 중단"}});
    assert.ok(await el("[data-status]").isVisible());
  }
  assert.equal(await page.evaluate(()=>window.last.revision),activityRevision);
  await page.evaluate(()=>window.echo({shot_edit_locks:[],status:{phase:"idle"},web_upload:{}}));
  assert.deepEqual(await timeline(),editedDuringGeneration);
  assert.equal(await page.evaluate(()=>window.commands.length),2);
  // Receiving a completed take is asynchronous. Its probe, card and eventual
  // MOV preview must not interrupt playback of the already edited media.
  await el(".ct-clip").first().click();
  const arrival = await page.evaluate(() => {
    const card = document.querySelector(".ct-clip");
    const playing = () => !!document.querySelector("[data-hmb-cut-playing]");
    const update = patch => window.echo({...patch,revision:window.last.revision+1});
    update({source:{},status:{phase:"probing"}});
    const probing = playing() && !document.querySelector(".ct-in").disabled &&
      !document.querySelector("[data-cut-copy]").disabled && document.querySelector("[data-action=export]").disabled;
    const take={...window.savedSources[2],...window.last.shot};
    update({source:take,status:{phase:"idle"},gallery:[...window.last.gallery,take]});
    const appended = playing();
    const ready={...take,url:take.url+"?preview=ready"};
    update({source:ready,gallery:[...window.last.gallery.slice(0,-1),ready]});
    return {probing,appended,ready:playing(),sameClip:card.isConnected};
  });
  assert.deepEqual(arrival,{probing:true,appended:true,ready:true,sameClip:true});
  assert.deepEqual(await timeline(),editedDuringGeneration);
  assert.equal(await el(".ct-source").count(),3);
  assert.deepEqual(await markedSources(),["clip0","clip1"],"Appending a new take must preserve existing checks");
  await el(".ct-source").last().click();
  assert.ok(await isPlaying());
  // Observe the first decoded frame sent to the cut monitor, including a
  // discontinuous repeat of A and a one-frame insert from B. No FPS deadline.
  const ranges = [[6,2,5],[6,35,37],[7,18,18],[6,8,10]];
  await page.evaluate(cuts=>{
    const canvas=document.querySelector('canvas[aria-label="편집 영상"]');
    const gl=canvas.getContext("webgl2"), ctx=gl || canvas.getContext("2d");
    const fn=gl?"texImage2D":"drawImage", draw=ctx[fn];
    const first=[], pixels=[], flashes=[], message=document.querySelector("[data-cut-screen] > .ct-message");
    const active=()=>[...document.querySelectorAll(".ct-clip")].findIndex(b=>b.getAttribute("aria-pressed")==="true");
    // Read synchronously while the non-preserved WebGL drawing buffer is valid.
    const readFrame=()=>{
      const i=active();
      if(i<0 || pixels[i]!==undefined)return;
      const w=canvas.width, y=Math.floor(canvas.height/2);
      const row=gl ? new Uint8Array(w*4) : ctx.getImageData(0,y,w,1).data;
      if(gl) gl.readPixels(0,y,w,1,gl.RGBA,gl.UNSIGNED_BYTE,row);
      let code=0;
      for(let bit=0;bit<8;bit++) if(row[4*Math.floor(w*(bit+.5)/8)]>128) code|=1<<bit;
      pixels[i]=code;
    };
    if(gl){
      const render=gl.drawArrays;
      gl.drawArrays=function(...args){const result=render.apply(this,args);readFrame();return result;};
    }
    const observer=new MutationObserver(()=>{
      if (first[0] && !message.hidden && message.textContent) flashes.push(message.textContent);
    });
    observer.observe(message,{childList:true,attributes:true,attributeFilter:["hidden"]});
    ctx[fn]=function(...args){
      const result=draw.apply(this,args), media=gl?args.at(-1):args[0];
      if (media instanceof HTMLVideoElement) {
        const i=active();
        if (i>=0 && !first[i]) first[i]=[new URL(media.src).pathname,
          1+Math.floor(media.currentTime*24+.0001),!media.seeking && media.readyState>=2];
        if (!gl) readFrame();
      }
      return result;
    };
    window.finishCutSequence=()=>{observer.disconnect();delete ctx[fn];if(gl)delete gl.drawArrays;return {first,pixels,flashes};};
    const gallery=[6,7].map(n=>({...window.last.shot,id:"marker"+n,name:n+".mov",path:"C:/test/"+n+".mov",
      url:location.origin+"/external/"+n+".mov",fps:24,frames:48,duration:2}));
    window.echo({revision:window.last.revision+1,gallery,source:gallery[0],
      timeline:cuts.map(([n,b,e])=>({id:"marker"+n,b,e,mute:true}))});
    document.querySelector(".ct-clip").click();
  },ranges);
  await page.waitForFunction(()=>!document.querySelector("[data-hmb-cut-playing]") &&
    document.querySelector(".ct-item:last-child .ct-clip[aria-pressed=true]") &&
    document.querySelector(".ct-position").textContent.endsWith("F10"));
  const sequence=await page.evaluate(()=>window.finishCutSequence());
  assert.deepEqual(sequence.first,ranges.map(([n,b])=>["/external/"+n+".mov",b,true]));
  assert.deepEqual(sequence.pixels,ranges.map(([n,b])=>b+64*(n-6)),"The monitor must display each cut's exact first frame");
  assert.deepEqual(sequence.flashes,[],"A cut handoff must not cover the previous picture with a loading message");
  await page.evaluate(() => window.ctrl.cleanup());
  assert.equal(await el("#holder").innerHTML(), "");
  assert.deepEqual(clipped, [], "The status and timeline must fit every supported size");
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({result:"PASS", library, fullGallery:7, pixelScroll:true, overlayScrub:true,
    wheelPixels:partial.offset-1, dragPixels:released.offset, previewShare:layout.previewShare, fineTrim:true, delayedTrimAck:true, delayedGradeAck:true, galleryFocus:true, usedFrames:true, decodedEdges:true,
    reviewLoop:true, redo:true, mixedFPS:true, exclusiveSelection:true, fullSourcePlayback:true, clickRestart:true,
    emptyPanels:3, resizeCases:sizes.length, zoom:0.72, ripple:true, fixedTimelineStart:true, undo:true, audio:true,
    duplicateClips:true, usageChecks:true, playbackBoundary:true, split:true, grade:true, lock:true, cleanup:true,
    editDuringGeneration:true, nativeLock:true, exportLock:true, activityStages:6, activityControls:true,
    refreshGallery:true, manualRemoval:["Only","Binding"], centeredRemove:true, retainedPlayhead:true, unavailableSource:true, backgroundArrival:true,
    monitorClick:true, centeredToggle:true, comparisonDrag:true, decodedCutStarts:true, cutStartPixels:sequence.pixels, startup}));
} finally {
  await browser.close();
}
