import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); }
const widgetUrl = process.env.HMB_PROMPT_SOUND_WIDGET_SOURCE
  ? pathToFileURL(path.resolve(process.env.HMB_PROMPT_SOUND_WIDGET_SOURCE))
  : new URL("../../widgets/HMBPromptLibraryScopedBindingWidget.js", import.meta.url);
const api = await import(widgetUrl.href);
const source = fs.readFileSync(widgetUrl, "utf8");
const channel = "11111111-1111-4111-8111-111111111111";
const shots = [1, 2].map(number => ({ channel_uuid: channel, shot_uuid: `22222222-2222-4222-8222-${String(number).padStart(12, "0")}`,
  number, name: `Sound Shot ${number}`, selected_source_uids: [] }));
const row = (instance, transcript) => ({ instance_id: instance, source_uid: "sound:same-original", audio: "@audio1", name: "Hero dialogue",
  purpose: "both", transcript, target: "Hero", start_seconds: 0, in_seconds: 0, out_seconds: null,
  gain_db: 0, enabled: true, loop: false, lipsync: false, duration_seconds: 8, path: "C:/private/hidden.wav", media_signature: "private-hash" });
const state = api.normalizeState({ multi_shot_enabled: true, shot: shots[0],
  text: { EMOTION_INTENT: "Keep performance 0 OFF", VIDEO_VFX: "Keep VFX {literal}" },
  sound_sources: [row("track-1", "Original 1"), {...row("track-2", "Original duplicate"), role:"SFX"}],
  sound_overlays: { "track-1": { target: "  Legacy speaker target  " } },
  sound_direction: "  대상 Hero\n0 OFF  ",
  speaker_sources: [
    {kind: "image", source_id: "sheet-hero", label: "@image1 · Hero sheet"},
    {kind: "image", source_id: "sheet-friend", label: "Friend sheet"},
    {kind: "video", source_id: "shot-mask", label: "Picker mask", is_mask: true, colors: ["Red", "Blue"]},
    {kind: "video", source_id: "shot-playblast", label: "@video2 · Playblast", is_mask: false, colors: ["Green"]},
  ],
  sound_connection: { enabled: true, project_id: "Show", revision: 1 },
  image_asset: { project_id: "Show", shot_catalog: shots, shot_catalog_routing: {
    publisher_instance_uuid: channel, channel_uuid: channel, generation: 1, metadata_sha256: "a".repeat(64) } },
  ui: { resize_mode: "stacked_outer_1000", group_heights: { imageSources: 560, imageText: 230, videoSources: 250, soundSources: 200, videoText: 180 } },
});
assert.equal("path" in state.sound_sources[0], false);
assert.equal("media_signature" in state.sound_sources[0], false);
assert.equal(state.sound_sources[0].audio_sub_type, "Apply");
assert.equal(api.normalizeState({sound_sources: [{...row("disabled", ""), enabled: false}]}).sound_sources[0].audio_sub_type, "Ignore");
const maskVideo = {video_uid: "shot-mask", present: true, label: "Picker mask", picker_speaker_mask: true};
const editedVideo = {...maskVideo, picker_speaker_mask: false, video_sub_type: "Analysis"};
assert.equal(api.normalizeState({videos: [maskVideo]}).videos[0].picker_speaker_mask, true);
assert.equal(api.hmbMergePromptRevisionAxes({videos: [maskVideo]}, {videos: [editedVideo]}).videos[0].picker_speaker_mask, true);
assert.equal(api.hmbMergePromptRevisionAxes({videos: [editedVideo]}, {videos: [maskVideo]}).videos[0].picker_speaker_mask, undefined);
api.hmbStorePromptShotDocument(state);
api.hmbSwitchPromptShot(state, shots[1].shot_uuid);
state.sound_sources = [row("track-3", "Independent Shot 2")];
state.speaker_sources = [{kind: "image", source_id: "shot-2-sheet", label: "Shot 2 sheet", colors: []}];
state.sound_direction = "Shot 2 exact";
api.hmbStorePromptShotDocument(state);
api.hmbSwitchPromptShot(state, shots[0].shot_uuid);
const freshState = api.normalizeState({ multi_shot_enabled: true, shot: state.shot,
  sound_sources: state.sound_sources.slice(0, 1), speaker_sources: state.speaker_sources,
  sound_overlays: { "track-1": { speaker_binding: {kind:"image", source_id:"sheet-hero", color:""} } },
  sound_connection: state.sound_connection, image_asset: state.image_asset });
const emptyState = api.normalizeState({ ...freshState, sound_sources: [], sound_overlays: {}, sound_connection: {},
  sound_direction: "Legacy no-track direction" });
const [realMask, realVideo] = state.speaker_sources.filter(source => source.kind === "video");
const pendingMask = { ...realMask, source_id: "mask-pending-colors", label: "Pending mask", colors: [""] };
const savedPendingMask = { kind: "video", source_id: pendingMask.source_id, color: "Green" };
const savedMissing = { kind: "video", source_id: "removed-video", color: "" };
const savedUnlistedColor = { kind: "video", source_id: realMask.source_id, color: "Green" };
const repeatedSheet = {kind:"image", source_id:"sheet-hero", color:""};
const friendSheet = {kind:"image", source_id:"sheet-friend", color:""};
const thirdSheet = {kind:"image", source_id:"sheet-third", color:""};
const thirdSheetSource = {...thirdSheet, label:"Third sheet"};
const redMask = {kind:"video", source_id:realMask.source_id, color:"Red"};
const blueMask = {...redMask, color:"Blue"};
const commonFive = [repeatedSheet, friendSheet, blueMask, redMask,
  {kind:"video", source_id:realVideo.source_id, color:""}];
const capRanges = [{start_seconds:0, in_seconds:0, out_seconds:1, speaker_bindings:[repeatedSheet]},
  {start_seconds:2, in_seconds:1, out_seconds:2, speaker_bindings:[repeatedSheet]}];
const legacyTargets = [repeatedSheet, repeatedSheet, friendSheet, repeatedSheet, null, null, null, null, null, null];
const selectedSheets = Array.from({length:50}, (_, i) => ({
  kind:"image", source_id:`sheet-${i+1}`, label:`@image${i+1} · ${i<2 ? "Titan_ASheet_bugfly_" : "Sheet "+(i+1)}`
}));
const capSources = [freshState.speaker_sources[0], ...selectedSheets.slice(0, 10)];
const legacyTenDistinct = capSources.slice(0, 10).map(({kind, source_id}) => ({kind, source_id, color:""}));
const threeSpeakerSources = [freshState.speaker_sources[0], freshState.speaker_sources[1], thirdSheetSource];
const timedRange = (start, end, speaker_bindings = [null]) => ({start_seconds:start, in_seconds:0,
  out_seconds:Number((end - start).toFixed(3)), speaker_bindings});
const targetCases = {
  "/target-selected-sheets": {sources:selectedSheets},
  "/target-normal-only": {sources: [realVideo], binding: savedMissing},
  "/target-mask-only": {sources: [realMask], binding: savedUnlistedColor,
    ranges: [{start_seconds: 0, in_seconds: 0, out_seconds: 1},
      {start_seconds: 2, in_seconds: 1, out_seconds: 2, speaker_binding: {...savedUnlistedColor, color:"Red"}}]},
  "/target-mask-pending": {sources: [realVideo, pendingMask], binding: savedPendingMask,
    ranges: [timedRange(0, 1)]},
  "/target-none": {sources: [], binding: savedMissing},
  "/target-cap": {sources: capSources, binding: repeatedSheet, ranges: capRanges},
  "/target-three": {sources: threeSpeakerSources, images: threeSpeakerSources.map(source => ({
    label:source.label, present:true, asset_managed:true, asset_source_uid:source.source_id,
  })),
    binding: repeatedSheet, ranges: capRanges},
  "/target-draft": {sources: freshState.speaker_sources, bindings: commonFive},
  "/target-isolation": {sources: [...freshState.speaker_sources, thirdSheetSource], bindings: commonFive,
    ranges: capRanges.map(({speaker_bindings, ...clip}) => clip)},
  "/target-legacy-cap": {sources: threeSpeakerSources,
    bindings: legacyTargets,
    ranges: [{...capRanges[0], speaker_bindings:legacyTargets}, capRanges[1]]},
  "/target-legacy-distinct": {sources: capSources, bindings: legacyTenDistinct,
    ranges: [{...capRanges[0], speaker_bindings:legacyTenDistinct}, capRanges[1]]},
  "/target-overlap": {sources:freshState.speaker_sources, bindings:commonFive, durationSeconds:4,
    ranges:[timedRange(.21,.78,[repeatedSheet,friendSheet]), timedRange(.69,1.54,[blueMask])]},
  "/target-overlap-complex": {sources:freshState.speaker_sources, durationSeconds:4,
    ranges:[timedRange(.21,2.4),timedRange(.69,1.54),timedRange(.69,1.54),timedRange(1.2,1.88),timedRange(2.4,2.68)]},
  "/target-overlap-nine": {sources:freshState.speaker_sources, durationSeconds:4,
    ranges:Array.from({length:9},()=>timedRange(.25,1.5))},
};
const html = (initialState, size = "") => `<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#111827}</style><div id="shell" class="react-flow__node" style="position:relative;${size}"><div id="host" style="width:100%;height:100%"></div></div><script type="module">
import mount,* as api from '/widget.js';window.api=api;window.latest=${JSON.stringify(initialState)};window.writes=[];
window.props=value=>({value:JSON.stringify(value),onChange:next=>{window.latest=JSON.parse(next);window.writes.push(window.latest);window.controller.update(window.props(window.latest));}});
window.host=document.getElementById('host');window.controller=mount(window.host,window.props(window.latest));window.ready=true;
</script>`;
const origin = "http://127.0.0.1:55000";
let browser;
let externalRequests = 0;
const screenshots = process.env.HMB_PROMPT_SOUND_SCREENSHOTS;
if (screenshots) fs.mkdirSync(screenshots, { recursive: true });
const targetScreenshots = process.env.HMB_PROMPT_SOUND_TARGET_SCREENSHOTS || screenshots;
if (targetScreenshots && targetScreenshots !== screenshots) fs.mkdirSync(targetScreenshots, {recursive:true});
try {
  browser = await playwright.chromium.launch({ executablePath: process.env.HMB_PROMPT_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", headless: true });
  const page = await browser.newPage({ viewport: { width: 1800, height: 1500 } });
  const errors = [];
  let savedNine = null;
  let savedIsolation = null;
  let savedOverlap = null;
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && url.pathname === "/") return route.fulfill({contentType:"text/html; charset=utf-8", body:html(state, "width:1700px;height:1250px")});
    if (url.origin === origin && url.pathname === "/fresh") return route.fulfill({contentType:"text/html; charset=utf-8", body:html(freshState)});
    if (url.origin === origin && url.pathname === "/empty") return route.fulfill({contentType:"text/html; charset=utf-8", body:html(emptyState)});
    if (url.origin === origin && url.pathname === "/legacy-trim") {
      const initial = {...freshState, sound_sources:[{...freshState.sound_sources[0], start_seconds:1, in_seconds:1, out_seconds:3}],
        sound_overlays:{"track-1":{speaker_bindings:[repeatedSheet, blueMask]}}};
      return route.fulfill({contentType:"text/html; charset=utf-8", body:html(initial)});
    }
    if (url.origin === origin && targetCases[url.pathname]) {
      const {sources, images, binding, bindings, durationSeconds, ranges = []} = targetCases[url.pathname];
      const saved = url.pathname === "/target-isolation" ? savedIsolation : url.pathname === "/target-overlap" ? savedOverlap : null;
      const initial = saved || {...freshState,
        ...(durationSeconds ? {
          sound_sources:freshState.sound_sources.map(row=>({...row,duration_seconds:durationSeconds})),
          ui:{...freshState.ui, group_heights:{...freshState.ui.group_heights,soundSources:300}},
        } : {}),
        ...(images ? {images} : {}),
        speaker_sources:sources, sound_overlays:{"track-1":{speaker_binding:binding, speaker_bindings:bindings, range_enabled:false, ranges}},
      };
      return route.fulfill({contentType:"text/html; charset=utf-8", body:html(initial)});
    }
    if (url.origin === origin && url.pathname === "/nine") {
      const initial = savedNine || {...freshState, ui:{...freshState.ui, group_heights:{soundSources:380}}};
      return route.fulfill({contentType:"text/html; charset=utf-8", body:html(initial, "width:1700px;height:1600px")});
    }
    if (url.origin === origin && url.pathname === "/widget.js") return route.fulfill({contentType:"text/javascript; charset=utf-8", body:source});
    externalRequests++;
    return route.abort();
  });
  await page.goto(origin);
  await page.waitForFunction(() => window.ready);
  assert.deepEqual(await page.evaluate(() => ({ width: document.getElementById("shell").style.width, height: document.getElementById("shell").style.height })),
    { width: "1700px", height: "1250px" });
  assert.deepEqual(await page.locator("[data-group-id]").evaluateAll(nodes => nodes.map(node => node.dataset.groupId)),
    ["imageSources", "videoSources", "soundSources", "imageText", "videoText"]);
  const field = (instance, key) => page.locator(`[data-sound-instance="${instance}"][data-sound-field="${key}"]`);
  const speaker = (instance, kind, range = null, target = 0) => page.locator(
    `[data-sound-instance="${instance}"][data-sound-speaker="${kind}"][data-sound-target-index="${target}"]${range === null ? ':not([data-sound-range-index])' : `[data-sound-range-index="${range}"]`}`);
  const action = (target, kind) => target.locator('xpath=ancestor::div[contains(@class,"sound-target-line")]')
    .locator(`[data-sound-speaker-action="${kind}"]`);
  const speakerValues = (instance, kind, range = null, target = 0) => speaker(instance, kind, range, target).locator("option")
    .evaluateAll(options => options.filter(option => !option.disabled).map(option => option.value));
  const speakerGroups = (instance, range = null) => speaker(instance, "source", range).locator("optgroup")
    .evaluateAll(groups => groups.map(group => group.label));
  const rejectUnavailableChoice = async (field, value) => {
    const prior = await field.inputValue();
    assert.equal(await field.locator(`option[value="${value}"]`).evaluate(option => option.disabled), true,
      "An already used target is unavailable to the other slots in this scope");
    await field.evaluate((select, attempted) => {
      const option = [...select.options].find(item => item.value === attempted);
      option.disabled = false;
      select.value = attempted;
      select.dispatchEvent(new Event("change", {bubbles:true}));
      option.disabled = true;
    }, value);
    assert.equal(await field.inputValue(), prior, "The edit handler must reject a stale or forced choice too");
  };
  assert.deepEqual(await speakerGroups("track-1"), ["이미지 시트", "일반 영상", "마스크 영상"]);
  assert.deepEqual(await speakerValues("track-1", "source"), ["", "image:sheet-hero", "image:sheet-friend", "video:shot-playblast", "video:shot-mask"]);
  await speaker("track-1", "source").selectOption("image:sheet-hero");
  assert.equal(await speaker("track-1", "source").locator("option:checked").textContent(), "Hero sheet");
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-1"]?.speaker_bindings?.[0]?.source_id === "sheet-hero");
  assert.equal(await speaker("track-1", "color").count(), 0);
  const headerPositions = () => field("track-1", "role").evaluate(select => {
    const header = select.closest(".sound-binding-main");
    const row = header.getBoundingClientRect();
    const binding = select.closest("[data-sound-row]");
    return [select, binding.querySelector('[data-sound-speaker="source"]'), header.querySelector("[data-sound-output]")].map(el => {
      const rect = el.getBoundingClientRect();
      return [rect.left - row.left, rect.top - row.top];
    });
  });
  const firstPositions = await headerPositions();
  await action(speaker("track-1", "source"), "add").click();
  assert.deepEqual(await headerPositions(), firstPositions, "Adding a target must not displace the first target, type or output");
  const commonTargetPlacement = await speaker("track-1", "source", null, 1).evaluate(select => {
    const first = select.closest("[data-sound-row]").querySelector('[data-sound-speaker="source"]');
    const firstBox = first.getBoundingClientRect(), extraBox = select.getBoundingClientRect();
    return {sameRow: Math.abs(extraBox.top - firstBox.top) <= 1, toTheRight: extraBox.left > firstBox.right};
  });
  assert.deepEqual(commonTargetPlacement, {sameRow:true, toTheRight:true});
  assert.equal(await speaker("track-1", "source", null, 1).inputValue(), "");
  await rejectUnavailableChoice(speaker("track-1", "source", null, 1), "image:sheet-hero");
  await speaker("track-1", "source", null, 1).selectOption("image:sheet-friend");
  if (screenshots) await page.locator('[data-sound-row="track-1"]').screenshot({
    path: path.join(screenshots, "sound-targets-stacked.png"),
  });
  assert.equal(await speaker("track-1", "source").inputValue(), "image:sheet-hero");
  await action(speaker("track-1", "source", null, 1), "remove").click();
  assert.equal(await speaker("track-1", "source", null, 1).count(), 0);
  await speaker("track-1", "source").selectOption("video:shot-mask");
  assert.deepEqual(await speakerValues("track-1", "color"), ["", "Red", "Blue"]);
  assert.equal(await speaker("track-1", "color").inputValue(), "");
  await speaker("track-1", "color").selectOption("Red");
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-1"]?.speaker_bindings?.[0]?.color === "Red");
  await speaker("track-2", "source").selectOption("video:shot-playblast");
  assert.equal(await speaker("track-2", "source").locator("option:checked").textContent(), "Playblast");
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-2"]?.speaker_bindings?.[0]?.source_id === "shot-playblast");
  assert.equal(await speaker("track-2", "color").count(), 0);
  await speaker("track-2", "source").selectOption("");
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-2"]?.speaker_bindings?.[0] === null);
  const literal = "  안녕 {0}\nOFF 정확한 대사  ";
  const pencil = instance => page.locator(`[data-prompt-expand-text="sound:track:${instance}"]`);
  const panel = instance => page.locator(`[data-prompt-expanded-editor="sound:track:${instance}"]`);
  assert.equal(await field("track-1", "role").inputValue(), "Dialogue");
  assert.equal(await field("track-2", "role").inputValue(), "SFX");
  assert.equal(await field("track-1", "prompt").inputValue(), "Original 1\n\n  대상 Hero\n0 OFF  ");
  assert.equal(await field("track-2", "prompt").inputValue(), "Original duplicate");
  assert.equal(await page.locator('[data-sound-field="transcript"],[data-sound-field="sound_direction"]').count(), 0);
  await pencil("track-1").click();
  assert.ok((await panel("track-1").locator("textarea").boundingBox()).height > (await field("track-1", "prompt").boundingBox()).height * 3);
  const initialWidth = (await panel("track-1").boundingBox()).width;
  await panel("track-1").locator("[data-prompt-expanded-resize]").press("ArrowRight");
  assert.ok((await panel("track-1").boundingBox()).width > initialWidth);
  if (screenshots) await panel("track-1").screenshot({path: path.join(screenshots, "sound-prompt-window.png")});
  await panel("track-1").locator("[data-prompt-expanded-close]").click();
  assert.equal(await page.evaluate(() => window.latest.sound_overlays?.["track-1"]?.prompt), undefined);
  await pencil("track-1").click();
  await panel("track-1").locator("textarea").dispatchEvent("input");
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-1"]?.prompt === "Original 1\n\n  대상 Hero\n0 OFF  ");
  await pencil("track-2").click();
  assert.equal(await page.locator('[data-prompt-expanded-editor^="sound:"]').count(), 2);
  await panel("track-1").locator("textarea").fill("");
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-1"]?.prompt === "");
  assert.equal(await field("track-1", "prompt").inputValue(), "");
  assert.equal(await field("track-2", "prompt").inputValue(), "Original duplicate");
  await panel("track-1").locator("textarea").fill(literal);
  assert.equal(await field("track-1", "prompt").inputValue(), literal);
  await panel("track-1").locator("[data-prompt-expanded-close]").click();
  await panel("track-2").locator("[data-prompt-expanded-close]").click();
  assert.equal(await field("track-1", "prompt").inputValue(), literal);
  const lipStatus = track => page.locator(`[data-sound-row="${track}"] [data-sound-lipsync]`);
  assert.equal(await lipStatus("track-1").isDisabled(), true);
  assert.equal(await lipStatus("track-1").isChecked(), true, "Reference dialogue is automatic, even in legacy unchecked saves.");
  assert.equal(await lipStatus("track-2").isChecked(), false);
  await field("track-1", "role").selectOption("Music");
  assert.equal(await lipStatus("track-1").isChecked(), false);
  await field("track-1", "role").selectOption("Dialogue");
  assert.equal(await lipStatus("track-1").isChecked(), true);
  const card = page.locator('[data-sound-row="track-1"]');
  const output = (track, target) => page.locator(`[data-sound-row="${track}"] [data-sound-output="${target}"]`);
  assert.equal(await card.locator(".sound-output-caption").innerText(), "출력");
  assert.equal(await field("track-1", "purpose").count(), 0);
  assert.equal(await field("track-1", "audio_sub_type").count(), 0);
  assert.equal(await field("track-1", "target").count(), 0);
  assert.equal(await card.getByRole("combobox", { name: "대상", exact: true }).count(), 1);
  assert.equal(await output("track-1", "reference").isChecked(), true);
  assert.equal(await output("track-1", "mix").isChecked(), true);
  const assertInlineCaptions = async () => {
    const positions = await card.locator(".sound-binding-main").evaluate(main => {
      const textBounds = (selector, text) => {
        const walker = document.createTreeWalker(main.querySelector(selector), NodeFilter.SHOW_TEXT);
        while (walker.nextNode()) {
          if (walker.currentNode.textContent.trim() !== text) continue;
          const range = document.createRange();
          range.selectNodeContents(walker.currentNode);
          return range.getBoundingClientRect();
        }
        throw new Error(`Missing visible ${text} caption`);
      };
      const center = rect => (rect.top + rect.bottom) / 2;
      return [[".sound-type","유형",".sound-type select"],[".sound-output","출력","[data-sound-output]"]]
        .map(([selector, text, control]) => {
          const caption = textBounds(selector, text), input = main.querySelector(control).getBoundingClientRect();
          return {text, gap:input.left-caption.right, offsetY:Math.abs(center(caption)-center(input))};
        });
    });
    assert.ok(positions.every(pos => pos.gap >= 0 && pos.offsetY <= 2),
      `Keep Type and Output labels immediately to the left of their controls: ${JSON.stringify(positions)}`);
  };
  const shellMinimum = await page.locator("#shell").evaluate(shell => Number.parseFloat(shell.style.minWidth));
  const resizeShell = async width => page.evaluate(async ({ width, shellMinimum }) => {
    const shell = document.getElementById("shell");
    shell.style.width = `${width}px`;
    // Previously saved shells may be narrower than the new-node drag limit.
    shell.style.minWidth = `${Math.min(width, shellMinimum)}px`;
    await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(resolve));
  }, { width, shellMinimum });
  const layoutWidths = [];
  for (const width of [1700, 1470, 800, 540]) {
    await resizeShell(width);
    await assertInlineCaptions();
    const layout = await card.evaluate(node => {
      const main = node.querySelector(".sound-binding-main");
      const row = main.getBoundingClientRect();
      const centerY = box => (box.top + box.bottom) / 2;
      const contains = (outer, inner) => inner.width > 0 && inner.height > 0
        && inner.left >= outer.left - 1 && inner.right <= outer.right + 1
        && inner.top >= outer.top - 1 && inner.bottom <= outer.bottom + 1;
      const textRects = label => {
        const walker = document.createTreeWalker(label, NodeFilter.SHOW_TEXT);
        const rects = [];
        while (walker.nextNode()) {
          const text = walker.currentNode;
          if (!text.textContent.trim() || text.parentElement.closest("select, input")) continue;
          const range = document.createRange();
          range.selectNodeContents(text);
          rects.push(...range.getClientRects());
        }
        return rects;
      };
      const canvas = document.createElement("canvas").getContext("2d");
      const checkboxes = [...main.querySelectorAll("input[type='checkbox']")];
      const checks = checkboxes.map(box => {
        const label = box.closest("label");
        const rect = label.getBoundingClientRect();
        const boxRect = box.getBoundingClientRect();
        const text = textRects(label);
        return { text: label.textContent.trim(), fit: contains(row, rect) && contains(rect, boxRect)
            && text.length === 1 && contains(rect, text[0]),
          aligned: text.length === 1 && Math.abs(centerY(boxRect) - centerY(text[0])) <= 2 };
      });
      const controls = [...node.querySelectorAll(".sound-type select, [data-sound-speaker]")].map(control => {
        const style = getComputedStyle(control);
        const rect = control.getBoundingClientRect();
        const label = control.closest("label");
        const caption = textRects(label);
        const value = control.selectedOptions?.[0]?.textContent ?? control.value;
        canvas.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
        const metrics = canvas.measureText(value);
        // Chromium exposes native select line height as normal even when authored.
        const lineHeight = parseFloat(style.lineHeight) || metrics.fontBoundingBoxAscent + metrics.fontBoundingBoxDescent;
        const innerHeight = control.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
        const innerWidth = control.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight)
          - (control.tagName === "SELECT" ? 18 : 0);
        return { data: control.dataset.soundField || control.dataset.soundSpeaker, value,
          fit: contains(node.getBoundingClientRect(), rect) && caption.length === 1 && contains(label.getBoundingClientRect(), caption[0])
            && metrics.width <= innerWidth + 1,
          textRoom: innerHeight >= lineHeight + 2 && innerHeight >= parseFloat(style.fontSize) * 1.5 };
      });
      const output = main.querySelector(".sound-output");
      const first = checkboxes[0].getBoundingClientRect();
      const aligned = checkboxes.every((box, index) => {
        const rect = box.getBoundingClientRect();
        return output.contains(box) && Math.abs(centerY(first) - centerY(rect)) <= 1
          && (index === 0 || rect.left > checkboxes[index - 1].getBoundingClientRect().right);
      });
      const bounds = selector => {
        const rect = main.querySelector(selector).getBoundingClientRect();
        return {x:Math.round(rect.x-row.x),y:Math.round(rect.y-row.y),width:Math.round(rect.width),height:Math.round(rect.height)};
      };
      const columns = [".sound-type select", "[data-sound-output]"].map(bounds);
      return { width: Math.round(row.width), checks, controls, aligned, columns };
    });
    assert.ok(layout.width <= width && layout.width > width - 160, `Expected a real ${width}px layout: ${JSON.stringify(layout)}`);
    assert.deepEqual(layout.checks.map(check => check.text), ["제네레이터 사용", "Color LUT 사용", "자동 립싱크"]);
    assert.ok(layout.checks.every(check => check.fit && check.aligned) && layout.aligned,
      `Keep Lip-sync alongside both output checkboxes on the same line at ${width}px: ${JSON.stringify(layout)}`);
    assert.deepEqual(layout.controls.map(control => control.data), ["role", "source", "color"]);
    assert.ok(layout.controls.every(control => control.fit && control.textRoom),
      `Keep complete labels and single-line field values visible at ${width}px: ${JSON.stringify(layout)}`);
    const [type, out] = layout.columns;
    const centers = layout.columns.map(col => col.y + col.height / 2);
    assert.ok(type.x + type.width <= out.x && Math.max(...centers) - Math.min(...centers) <= 1,
      `Type and output must share one row at ${width}px: ${JSON.stringify(layout.columns)}`);
    layoutWidths.push(layout.width);
    if (screenshots && width !== 800) {
      const name = width === 1700 ? "sound-wide.png" : "sound-narrow.png";
      await card.locator(".sound-binding-main").screenshot({ path: path.join(screenshots, name) });
    }
  }
  await resizeShell(1700);
  const ranges = card.locator("[data-sound-range-toggle]");
  const ruler = card.locator(".ruler");
  const drag = async (from, to) => {
    await ruler.scrollIntoViewIfNeeded();
    const box = await ruler.boundingBox();
    const y = box.y + box.height / 2;
    await page.mouse.move(box.x + box.width * from, y);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width * to, y, {steps:8});
    await page.mouse.up();
  };
  await drag(.1, .2);
  assert.equal(await ruler.locator("button").count(), 0);
  await ranges.check();
  assert.equal(await ruler.locator("button").count(), 0);
  assert.equal(await speaker("track-1", "source").count(), 0);
  assert.equal(await card.getByRole("button", {name:"＋ 구간"}).count(), 0);
  const initialDraftTarget = card.locator('[data-sound-range-draft] [data-sound-speaker="source"]');
  assert.equal(await initialDraftTarget.count(), 1);
  assert.equal(await initialDraftTarget.inputValue(), "");
  assert.equal(await card.locator(".sound-target-caption").innerText(), "1번");
  await drag(.02, .13);
  const firstClip = card.locator('[data-sound-clip="0"]');
  // The Desktop editor's Tailwind base rule resets the UA dialog margins.
  const desktopReset = await page.addStyleTag({
    content: process.env.HMB_EDITOR_CSS ? fs.readFileSync(process.env.HMB_EDITOR_CSS, "utf8")
      : "@layer base{*,:after,:before,::backdrop{box-sizing:border-box;border:0 solid;margin:0;padding:0}}",
  });
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"]?.ranges?.length === 1);
  const originalStart = await page.evaluate(() => window.latest.sound_overlays["track-1"].ranges[0].start_seconds);
  const dialog = page.locator("dialog.sound-range-editor[open]");
  await firstClip.click();
  assert.equal(await dialog.count(), 0, "One pointer click does not open the range editor");
  await firstClip.dblclick();
  await dialog.waitFor();
  const closeRangeEditor = dialog.getByRole("button", {name:"닫기", exact:true});
  assert.equal(await closeRangeEditor.innerText(), "×");
  assert.equal(await dialog.locator("header [data-cancel]").count(), 1);
  assert.equal(await dialog.locator("footer [data-remove]").innerText(), "구간 삭제");
  assert.equal(await dialog.locator("footer button[type=submit]").innerText(), "수정");
  assert.ok(await dialog.evaluate(modal => {
    const bounds = selector => modal.querySelector(selector).getBoundingClientRect();
    const title = bounds("header b"), close = bounds("header [data-cancel]");
    const firstInput = bounds("[name=start_seconds]"), save = bounds("footer button[type=submit]");
    return close.left >= title.right && close.bottom <= firstInput.top && firstInput.bottom <= save.top;
  }), "Place Close at top right and the destructive and submit buttons in the footer");
  const assertCenteredDialog = async (name) => {
    const layout = await dialog.evaluate(node => {
      const rect = node.getBoundingClientRect(), viewport = node.ownerDocument.documentElement;
      return { left:rect.left, top:rect.top, right:rect.right, bottom:rect.bottom,
        width:rect.width, height:rect.height, viewportWidth:viewport.clientWidth, viewportHeight:viewport.clientHeight,
        nativeModal:node.matches(":modal"), canScroll:node.scrollHeight > node.clientHeight + 1,
        firstInputFocused:node.ownerDocument.activeElement === node.querySelector('[name="start_seconds"]') };
    });
    if (screenshots) {
      fs.writeFileSync(path.join(screenshots, `${name}.json`), JSON.stringify(layout, null, 2) + "\n");
      await page.screenshot({path:path.join(screenshots, `${name}.png`)});
    }
    assert.ok(layout.nativeModal && layout.firstInputFocused, JSON.stringify(layout));
    assert.ok(Math.abs((layout.left + layout.right) / 2 - layout.viewportWidth / 2) <= 1.5 &&
      Math.abs((layout.top + layout.bottom) / 2 - layout.viewportHeight / 2) <= 1.5,
      `Shot-range dialog must be centered in the Desktop viewport. ${JSON.stringify(layout)}`);
    assert.ok(layout.left >= 10 && layout.top >= 10 &&
      layout.right <= layout.viewportWidth - 10 && layout.bottom <= layout.viewportHeight - 10, JSON.stringify(layout));
    return layout;
  };
  const normalRangeDialog = await assertCenteredDialog("sound-range-centered");
  await page.evaluate(() => {
    const shell = document.querySelector("#shell");
    shell.style.transformOrigin = "0 0";
    shell.style.transform = "translate(390px, 530px) scale(.68)";
    const sidebar = document.createElement("aside");
    sidebar.id = "desktop-test-sidebar";
    sidebar.style.cssText = "position:fixed;inset:0 auto 0 0;width:360px;background:#09121e";
    document.body.append(sidebar);
    document.body.style.minHeight = "2000px";
    window.scrollTo(0, 370);
  });
  const pannedRangeDialog = await assertCenteredDialog("sound-range-panned");
  await page.setViewportSize({width:310, height:216});
  const smallRangeDialog = await assertCenteredDialog("sound-range-small");
  assert.equal(smallRangeDialog.canScroll, true);
  await dialog.locator('[name="start_seconds"]').fill("7");
  await closeRangeEditor.click();
  await dialog.waitFor({state:"detached"});
  assert.equal(await page.evaluate(() => window.latest.sound_overlays["track-1"].ranges[0].start_seconds), originalStart);
  assert.equal(await firstClip.evaluate(node => node === node.ownerDocument.activeElement), true);
  await page.setViewportSize({width:1800, height:1500});
  await page.evaluate(reset => {
    reset.remove();
    document.querySelector("#shell").style.transform = "";
    document.querySelector("#shell").style.transformOrigin = "";
    document.querySelector("#desktop-test-sidebar").remove();
    document.body.style.minHeight = "";
    window.scrollTo(0, 0);
  }, desktopReset);
  await firstClip.press("Enter");
  await dialog.waitFor();
  await page.keyboard.press("Escape");
  await dialog.waitFor({state:"detached"});
  assert.equal(await firstClip.evaluate(node => node === node.ownerDocument.activeElement), true);
  await firstClip.press("Space");
  await dialog.waitFor();
  await dialog.locator('[name="start_seconds"]').fill("0");
  await dialog.locator('[name="in_seconds"]').fill("0");
  await dialog.locator('[name="out_seconds"]').fill("1.2");
  await dialog.locator('[type="submit"]').click();
  await drag(.48, .26);
  await card.locator('[data-sound-clip="1"]').dblclick();
  await dialog.locator('[name="start_seconds"]').fill("1.7");
  await dialog.locator('[name="in_seconds"]').fill("1.2");
  await dialog.locator('[name="out_seconds"]').fill("3.4");
  await dialog.locator('[type="submit"]').click();
  assert.match(await card.locator('[data-sound-clip="1"]').innerText(), /1\.7–3\.9/);
  await drag(.55, .62);
  await drag(.80, .90);
  const targets = card.locator('.sound-range-targets');
  assert.equal(await targets.locator('[data-sound-speaker="source"]').count(), 4);
  assert.equal(await speaker("track-1", "source").count(), 0);
  const rangeTarget = (range, target = 0) => speaker("track-1", "source", range, target);
  assert.deepEqual(await targets.locator('[data-sound-speaker="source"]').evaluateAll(fields => fields.map(field => field.value)),
    ["", "", "", ""], "Each newly drawn range starts with only a blank target");
  await rangeTarget(0).selectOption("image:sheet-hero");
  await action(rangeTarget(0), "add").click();
  await rangeTarget(0, 1).selectOption("image:sheet-friend");
  await rangeTarget(1).selectOption("video:shot-mask");
  await speaker("track-1", "color", 1).selectOption("Blue");
  await rangeTarget(2).selectOption("video:shot-playblast");
  await rangeTarget(3).selectOption("image:sheet-hero");
  await rangeTarget(3).selectOption("");
  assert.equal(await targets.locator('[data-sound-speaker="source"]').count(), 5);
  assert.deepEqual(await targets.locator('[data-sound-speaker="source"]').evaluateAll(fields => fields.map(field => field.value)),
    ["image:sheet-hero", "image:sheet-friend", "video:shot-mask", "video:shot-playblast", ""]);
  assert.equal(await speaker("track-1", "color", 1).inputValue(), "Blue");
  await page.waitForFunction(() => {
    const saved = window.latest.sound_overlays["track-1"]?.ranges?.[3]?.speaker_bindings;
    return saved?.length === 1 && saved[0] === null;
  });
  for (const select of await targets.locator('[data-sound-speaker="source"]').all()) {
    await select.scrollIntoViewIfNeeded();
    assert.ok(await select.evaluate(field => {
      const bounds = field.getBoundingClientRect(), body = field.closest('[data-scroll-id="soundSources"]').getBoundingClientRect();
      return bounds.top >= body.top && bounds.bottom <= body.bottom + 1;
    }));
  }
  if (screenshots) await targets.screenshot({ path: path.join(screenshots, "sound-four-ranges.png") });
  await action(rangeTarget(1), "add").click();
  await rangeTarget(1, 1).selectOption("video:shot-mask");
  await speaker("track-1", "color", 1, 1).selectOption("Red");
  assert.equal(await speaker("track-1", "color", 1).inputValue(), "Blue");
  assert.equal(await speaker("track-1", "color", 1, 1).inputValue(), "Red");
  await rejectUnavailableChoice(speaker("track-1", "color", 1, 1), "Blue");
  assert.equal(await speaker("track-1", "color", 1, 1).inputValue(), "Red", "Same video and mask color still designate a single target");
  await action(rangeTarget(1, 1), "remove").click();
  assert.equal(await speaker("track-1", "color", 1, 1).count(), 0);
  await card.locator('[data-sound-clip="1"]').dblclick();
  await dialog.locator('[name="start_seconds"]').fill("1.7");
  await dialog.locator('[type="submit"]').click();
  assert.equal(await speaker("track-1", "color", 1).inputValue(), "Blue");
  const second = card.locator('[data-sound-clip="1"]');
  await second.scrollIntoViewIfNeeded();
  const initialBar = await second.evaluate(button => {
    window.savedSoundButton = button;
    button.addEventListener("pointerdown", event => { window.soundPointer = event.pointerId; }, {once:true});
    return [button.style.left, button.style.width, button.textContent];
  });
  const bounds = await second.boundingBox();
  const cx = bounds.x + bounds.width / 2, cy = bounds.y + bounds.height / 2;
  await page.mouse.move(cx, cy);
  await page.mouse.down();
  await page.mouse.move(cx + 21, cy, {steps:3});
  await second.evaluate(button => button.dispatchEvent(new PointerEvent("pointercancel", {pointerId:window.soundPointer, bubbles:true})));
  await page.mouse.up();
  assert.deepEqual(await second.evaluate(button => [button === window.savedSoundButton, button.style.left, button.style.width, button.textContent]), [true, ...initialBar]);
  await drag(.585, .61);
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].ranges[2].start_seconds > 4.4);
  assert.equal(await rangeTarget(2).inputValue(), "video:shot-playblast");
  await card.locator('[data-sound-clip="3"]').dblclick();
  await dialog.getByRole("button", {name:"구간 삭제", exact:true}).click();
  assert.equal(await rangeTarget(3).count(), 0);
  const dims = await card.evaluate(node => {
    const box = selector => node.querySelector(selector).getBoundingClientRect();
    return {targetsTop:box('.sound-range-targets').top, targetsBottom:box('.sound-range-targets').bottom,
      timelineBottom:box('.range-line').bottom, promptTop:box('textarea').top,
      width:node.clientWidth, transcriptWidth:box('textarea').width};
  });
  assert.ok(dims.targetsTop >= dims.timelineBottom && dims.promptTop >= dims.targetsBottom && dims.transcriptWidth >= dims.width * .95);
  await ranges.uncheck();
  assert.equal(await card.locator('[data-sound-clip="1"]').count(), 0);
  assert.equal(await targets.locator('[data-sound-speaker="source"]').count(), 1);
  assert.equal(await speaker("track-1", "source").inputValue(), "video:shot-mask");
  assert.equal(await speaker("track-1", "color").inputValue(), "Red");
  await ranges.check();
  assert.equal(await targets.locator('[data-sound-speaker="source"]').count(), 4);
  assert.equal(await speaker("track-1", "color", 1).inputValue(), "Blue");
  await field("track-1", "gain_db").fill("0");
  await page.locator('[data-group-id="soundSources"] h3').click();
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-1"]?.prompt?.includes("정확한 대사"));
  const edited = await page.evaluate(() => window.latest);
  assert.equal(edited.sound_overlays["track-1"].prompt, literal);
  assert.equal(edited.sound_sources[0].transcript, "Original 1");
  assert.equal(edited.sound_overlays["track-1"].lipsync, undefined);
  assert.equal(edited.sound_sources[0].lipsync, false, "Showing the effective status does not rewrite legacy settings.");
  assert.deepEqual(edited.sound_overlays["track-1"].ranges.slice(0, 2), [
    {start_seconds:0, in_seconds:0, out_seconds:1.2, speaker_bindings:[{kind:"image", source_id:"sheet-hero", color:""}, {kind:"image", source_id:"sheet-friend", color:""}]},
    {start_seconds:1.7, in_seconds:1.2, out_seconds:3.4, speaker_bindings:[{kind:"video", source_id:"shot-mask", color:"Blue"}]}]);
  assert.equal(edited.sound_overlays["track-1"].gain_db, 0);
  assert.deepEqual(edited.sound_overlays["track-1"].speaker_bindings, [{kind: "video", source_id: "shot-mask", color: "Red"}]);
  assert.equal(edited.sound_sources[0].target, "Hero");
  assert.equal(edited.sound_overlays["track-1"].target, "  Legacy speaker target  ");
  assert.equal(edited.sound_direction, "  대상 Hero\n0 OFF  ");
  assert.equal(edited.text.EMOTION_INTENT, "Keep performance 0 OFF");
  assert.equal(edited.text.VIDEO_VFX, "Keep VFX {literal}");
  assert.equal(edited.sound_sources[1].transcript, "Original duplicate");
  await output("track-1", "mix").uncheck();
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-1"]?.purpose === "reference");
  assert.equal(await output("track-1", "reference").isDisabled(), true);
  await output("track-1", "mix").check();
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-1"]?.purpose === "both");
  await output("track-1", "reference").uncheck();
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-1"]?.purpose === "mix");
  assert.equal(await output("track-1", "mix").isDisabled(), true);
  assert.equal(await card.locator("[data-sound-token]").textContent(), "@mix1");
  assert.equal(await lipStatus("track-1").isChecked(), false);
  assert.equal(await output("track-2", "reference").isChecked(), true);
  assert.equal(await output("track-2", "mix").isChecked(), true);
  await page.locator(`[data-prompt-shot="${shots[1].shot_uuid}"]`).click();
  await page.waitForFunction(uuid => window.latest.shot.shot_uuid === uuid, shots[1].shot_uuid);
  assert.equal(await field("track-3", "prompt").inputValue(), "Independent Shot 2\n\nShot 2 exact");
  assert.equal(await page.locator('[data-sound-range-index]').count(), 0);
  assert.equal(await output("track-3", "reference").isChecked(), true);
  assert.deepEqual(await speakerGroups("track-3"), ["이미지 시트"]);
  assert.deepEqual(await speakerValues("track-3", "source"), ["", "image:shot-2-sheet"]);
  await page.locator(`[data-prompt-shot="${shots[0].shot_uuid}"]`).click();
  await page.waitForFunction(uuid => window.latest.shot.shot_uuid === uuid, shots[0].shot_uuid);
  assert.equal(await field("track-1", "prompt").inputValue(), literal);
  assert.equal(await lipStatus("track-1").isChecked(), false, "Mix-only after a shot switch stays inactive.");
  assert.equal(await page.evaluate(() => window.latest.sound_overlays["track-1"].target), "  Legacy speaker target  ");
  assert.equal(await output("track-1", "reference").isChecked(), false);
  assert.equal(await output("track-1", "mix").isChecked(), true);
  assert.equal(await rangeTarget(1).inputValue(), "video:shot-mask");
  assert.equal(await speaker("track-1", "color", 1).inputValue(), "Blue");
  assert.match(await card.locator('[data-sound-clip="1"]').innerText(), /1\.7–3\.9/);
  assert.deepEqual(await page.locator('[data-group-id="soundSources"]').evaluate(node => ({ minHeight: node.style.minHeight, flexBasis: node.style.flexBasis })),
    { minHeight: "150px", flexBasis: "200px" });
  assert.equal(await page.evaluate(() => window.latest.ui.group_heights.soundSources), 200, "Saved custom Sound group height survives editing and shot switches");
  assert.equal((await page.locator("#host").innerHTML()).includes("C:/private/hidden.wav"), false);
  await page.evaluate(() => {
    const next = {...window.latest, source_sync_revision: window.latest.source_sync_revision + 1,
      speaker_sources: window.latest.speaker_sources.filter(source => source.source_id !== "shot-mask")};
    window.latest = next;
    window.controller.update(window.props(next));
  });
  await page.waitForFunction(() => {
    const select = document.querySelector('[data-sound-instance="track-1"][data-sound-speaker="source"][data-sound-range-index="1"]');
    return select?.selectedOptions[0]?.disabled === true;
  });
  assert.equal(await speaker("track-1", "color", 1).count(), 0);
  assert.deepEqual(await page.evaluate(() => window.latest.sound_overlays["track-1"].ranges[1].speaker_bindings),
    [{kind: "video", source_id: "shot-mask", color: "Blue"}]);
  const screenshot = process.env.HMB_PROMPT_SOUND_TEST_SCREENSHOT;
  if (screenshot) {
    fs.mkdirSync(path.dirname(screenshot), { recursive: true });
    await page.locator('[data-scroll-id="soundSources"]').evaluate(node => { node.scrollTop = 0; });
    await page.locator('[data-group-id="soundSources"]').screenshot({ path: screenshot });
  }
  await page.setViewportSize({ width: 1800, height: 2000 });
  await page.goto(`${origin}/fresh`);
  await page.waitForFunction(() => window.ready);
  const soundCard = page.locator('[data-group-id="soundSources"]');
  const measureSound = () => soundCard.evaluate(card => {
    const bounds = element => element.getBoundingClientRect();
    const shell = document.getElementById("shell");
    const sound = bounds(card);
    const panel = bounds(card.closest(".center"));
    const body = card.querySelector('[data-scroll-id="soundSources"]');
    const rows = [...body.querySelectorAll(".sound-binding-row")];
    const visible = bounds(body);
    const fitted = element => bounds(element).top >= visible.top && bounds(element).bottom <= visible.bottom + 1;
    const empty = body.querySelector(".sound-binding-empty");
    return { shellWidth: shell.getBoundingClientRect().width, shellHeight: shell.getBoundingClientRect().height,
      cardHeight: sound.height, cardTop: sound.top - shell.getBoundingClientRect().top, rows: rows.length,
      customHeight: window.latest.ui.group_heights.soundSources ?? null,
      soundInPanel: sound.top >= panel.top && sound.bottom <= panel.bottom + 1,
      bodyVisible: body.scrollTop === 0 && rows.every(fitted) && (!empty || fitted(empty))
        && fitted(body.querySelector(".sound-prompt-control")),
      ...(rows.some(row => !fitted(row)) ? {clippedRowPx:Math.max(...rows.map(row => bounds(row).bottom-visible.bottom)),
        clippedPromptPx:bounds(body.querySelector(".sound-prompt-control")).bottom-visible.bottom} : {})
    };
  });
  const fresh = await measureSound();
  if (screenshots) {
    await soundCard.screenshot({ path: path.join(screenshots, "sound-startup.png") });
    await page.locator("#shell").screenshot({ path: path.join(screenshots, "prompt-startup.png") });
  }
  await page.goto(`${origin}/nine`);
  await page.waitForFunction(() => window.ready);
  await ranges.check();
  for (let index = 0; index < 9; index++) {
    const start = .02 + index * .10;
    await drag(start, start + .045);
    await targets.locator(".sound-range-speaker").nth(index).waitFor();
  }
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"]?.ranges?.length === 9);
  const readNine = () => page.evaluate(() => window.latest.sound_overlays["track-1"].ranges);
  const originalNine = await readNine();
  await drag(.93,.98);
  assert.equal(await ruler.locator("[data-sound-clip]").count(), 9);
  assert.deepEqual(await readNine(), originalNine, "Tenth gesture preserves all nine authored intervals");
  await rangeTarget(0).selectOption("image:sheet-friend");
  await action(rangeTarget(0), "add").click();
  await rangeTarget(0, 1).selectOption("video:shot-playblast");
  const fiveColumnWidths = [];
  for (const width of [1700, 1470, 800, 540]) {
    await resizeShell(width);
    await assertInlineCaptions();
    const columns = await targets.locator(".sound-range-speaker").evaluateAll(cells => cells.map(cell => {
      const caption = cell.querySelector(".sound-target-caption");
      const label = caption.getBoundingClientRect();
      const first = cell.querySelector('[data-sound-speaker="source"]').getBoundingClientRect();
      const rect = cell.getBoundingClientRect();
      return {label:caption.textContent.trim(),x:rect.left,y:rect.top,width:rect.width,
        labelGap:first.left-label.right,labelOffsetY:Math.abs((first.top+first.bottom-label.top-label.bottom)/2)};
    }));
    assert.deepEqual(columns.map(column => column.label), ["1번","2번","3번","4번","5번","6번","7번","8번","9번"]);
    assert.ok(columns[5].y > columns[0].y && columns.every((column, i) => {
      const firstIndex = i < 5 ? 0 : 5;
      return Math.abs(column.y-columns[firstIndex].y) <= 1
        && (i === firstIndex || column.x >= columns[i-1].x+columns[i-1].width-1)
        && (i < 5 || Math.abs(column.x-columns[i-5].x) <= 1);
    }), `Arrange ranges in rows of five and four at ${width}px: ${JSON.stringify(columns)}`);
    assert.ok(columns.every(column => column.labelGap >= 0 && column.labelOffsetY <= 1),
      `Range numbers must be immediately left of the select and vertically centered: ${JSON.stringify(columns)}`);
    if (width === 1470) {
      assert.ok(await targets.evaluate(strip => strip.scrollWidth <= strip.clientWidth + 1),
        "Five targets per row must fit the default node width");
    }
    assert.equal(await speaker("track-1","source").count(), 0);
    fiveColumnWidths.push(width);
  }
  const rangeScroll = () => rangeTarget(8).evaluate(select => {
    let node = select.parentElement;
    while (node && !(node.scrollWidth > node.clientWidth && /auto|scroll/.test(getComputedStyle(node).overflowX))) node = node.parentElement;
    return node && {left:node.scrollLeft,right:node.getBoundingClientRect().right,inputRight:select.getBoundingClientRect().right};
  });
  await rangeTarget(8).scrollIntoViewIfNeeded();
  const beforeNinth = await rangeScroll();
  assert.ok(beforeNinth?.left > 0 && beforeNinth.inputRight <= beforeNinth.right + 1, JSON.stringify(beforeNinth));
  await rangeTarget(8).selectOption("image:sheet-friend");
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].ranges[8]?.speaker_bindings?.[0]?.source_id === "sheet-friend");
  const afterNinth = await rangeScroll();
  assert.ok(afterNinth?.left > 0 && afterNinth.inputRight <= afterNinth.right + 1,
    `Ninth target must stay in view after editing: ${JSON.stringify({beforeNinth,afterNinth})}`);
  await resizeShell(1700);
  await rangeTarget(0).scrollIntoViewIfNeeded();
  const editedNine = await readNine();
  const relativeSelectorFrame = select => select.evaluate(input => {
    const card = input.closest("[data-sound-row]");
    const bounds = card.getBoundingClientRect();
    const relative = el => {
      const rect = el.getBoundingClientRect();
      return {x:rect.x-bounds.x,y:rect.y-bounds.y,width:rect.width};
    };
    const timeline = card.querySelector(".range-line");
    if (input.getBoundingClientRect().top < timeline.getBoundingClientRect().bottom - 1) {
      throw new Error("The target selector must stay below the timeline");
    }
    return [input, card.querySelector(".sound-type select"), card.querySelector("[data-sound-output]")].map(relative);
  });
  const onFrame = await relativeSelectorFrame(rangeTarget(0));
  await ranges.uncheck();
  assert.equal(await targets.locator('[data-sound-speaker="source"]').count(), 1);
  assert.equal(await targets.locator(".sound-target-caption").innerText(), "1번");
  const offFrame = await relativeSelectorFrame(speaker("track-1","source"));
  assert.ok(onFrame.every((bounds, index) => Object.keys(bounds).every(key => Math.abs(bounds[key]-offFrame[index][key]) <= 1)),
    `Switching modes must leave the first target, type and output anchored: ${JSON.stringify({onFrame,offFrame})}`);
  assert.equal(await card.getByRole("combobox",{name:"대상",exact:true}).count(), 1);
  assert.equal(await speaker("track-1","source").inputValue(), "image:sheet-hero");
  await assertInlineCaptions();
  if (screenshots) await card.screenshot({path:path.join(screenshots,"sound-off-one.png")});
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].range_enabled === false);
  savedNine = await page.evaluate(() => window.latest);
  await page.reload();
  await page.waitForFunction(() => window.ready);
  assert.equal(await ranges.isChecked(), false);
  await ranges.check();
  assert.deepEqual(await readNine(), editedNine, "All nine range positions and targets survive OFF, reload and ON");
  assert.equal(await rangeTarget(0).inputValue(), "image:sheet-friend");
  assert.equal(await rangeTarget(0,1).inputValue(), "video:shot-playblast");
  assert.equal(await rangeTarget(1).inputValue(), "", "An untouched range stays blank after saving and reopening");
  assert.equal(await rangeTarget(8).inputValue(), "image:sheet-friend");
  // Old saved shots allowed more than nine. The new draw limit must not discard their authored data.
  savedNine = await page.evaluate(() => {
    const state = structuredClone(window.latest);
    state.sound_overlays["track-1"].ranges.push({start_seconds:7.4, in_seconds:7.4, out_seconds:7.52,
      speaker_bindings:[{kind:"image",source_id:"sheet-friend",color:""}]});
    window.api.hmbStorePromptShotDocument(state);
    return state;
  });
  await page.reload();
  await page.waitForFunction(() => window.ready);
  const oldTen = await readNine();
  assert.equal(oldTen.length, 10);
  assert.equal(await rangeTarget(9).inputValue(), "image:sheet-friend");
  const legacyRows = await targets.locator(".sound-range-speaker").evaluateAll(cells => cells.map(cell => cell.offsetTop));
  assert.ok(legacyRows[5] > legacyRows[0] && legacyRows.every((top, i) => top === legacyRows[i < 5 ? 0 : 5]),
    `Ten legacy intervals should form two rows of five: ${JSON.stringify(legacyRows)}`);
  await drag(.96,.99);
  assert.deepEqual(await readNine(), oldTen);
  await ranges.uncheck();
  assert.equal(await targets.locator('[data-sound-speaker="source"]').count(), 1);
  await ranges.check();
  assert.deepEqual(await readNine(), oldTen);
  await rangeTarget(9).selectOption("video:shot-playblast");
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].ranges[9]?.speaker_bindings?.[0]?.source_id === "shot-playblast");
  await ruler.locator('[data-sound-clip="9"]').dblclick();
  await dialog.locator("[data-remove]").click();
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].ranges.length === 9);
  assert.deepEqual(await readNine(), editedNine);
  // Preserve distinct targets and their order within each range and common scope.
  const common = index => speaker("track-1","source",null,index);
  const addTarget = async (first, extra, value) => {
    await action(first, "add").click();
    await extra.selectOption(value);
    assert.equal(await extra.inputValue(), value);
  };
  await action(rangeTarget(0), "add").click();
  await rejectUnavailableChoice(rangeTarget(0,2), "image:sheet-friend");
  await rejectUnavailableChoice(rangeTarget(0,2), "video:shot-playblast");
  await rangeTarget(0,2).selectOption("image:sheet-hero");
  await addTarget(rangeTarget(8), rangeTarget(8,1), "image:sheet-hero");
  await ranges.uncheck();
  await addTarget(common(0), common(1), "image:sheet-friend");
  await addTarget(common(0), common(2), "video:shot-playblast");
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].speaker_bindings?.[2]?.source_id === "shot-playblast");
  savedNine = await page.evaluate(() => window.latest);
  const bindingIds = bindings => bindings.map(item => item?.source_id);
  assert.deepEqual(bindingIds(savedNine.sound_overlays["track-1"].speaker_bindings), ["sheet-hero","sheet-friend","shot-playblast"]);
  assert.deepEqual(bindingIds(savedNine.sound_overlays["track-1"].ranges[0].speaker_bindings), ["sheet-friend","shot-playblast","sheet-hero"]);
  assert.deepEqual(bindingIds(savedNine.sound_overlays["track-1"].ranges[8].speaker_bindings), ["sheet-friend","sheet-hero"]);
  await page.reload();
  await page.waitForFunction(() => window.ready);
  assert.equal(await ranges.isChecked(), false);
  assert.deepEqual(await Promise.all([0,1,2].map(index => common(index).inputValue())), ["image:sheet-hero","image:sheet-friend","video:shot-playblast"]);
  if (screenshots) await card.screenshot({path:path.join(screenshots,"sound-common-distinct-targets.png")});
  await action(common(2), "remove").click();
  assert.equal(await common(0).inputValue(), "image:sheet-hero");
  assert.equal(await common(1).inputValue(), "image:sheet-friend");
  assert.equal(await common(2).count(), 0);
  await ranges.check();
  assert.deepEqual(await Promise.all([0,1,2].map(index => rangeTarget(0,index).inputValue())),
    ["image:sheet-friend","video:shot-playblast","image:sheet-hero"]);
  assert.deepEqual(await Promise.all([0,1].map(index => rangeTarget(8,index).inputValue())), ["image:sheet-friend","image:sheet-hero"]);
  await action(rangeTarget(0,2), "remove").click();
  assert.equal(await rangeTarget(0).inputValue(), "image:sheet-friend");
  assert.equal(await rangeTarget(0,1).inputValue(), "video:shot-playblast");
  assert.equal(await rangeTarget(0,2).count(), 0);
  assert.equal(await rangeTarget(8,1).inputValue(), "image:sheet-hero");
  await rejectUnavailableChoice(rangeTarget(0,1), "image:sheet-friend");
  await rangeTarget(1).selectOption("image:sheet-friend");
  assert.deepEqual(await Promise.all([rangeTarget(0),rangeTarget(0,1),rangeTarget(1)].map(select => select.inputValue())),
    ["image:sheet-friend","video:shot-playblast","image:sheet-friend"],
    "The same image remains available in separate ranges");
  if (screenshots) await card.screenshot({path:path.join(screenshots,"sound-on-nine.png")});
  await page.goto(`${origin}/empty`);
  await page.waitForFunction(() => window.ready);
  const empty = await measureSound();
  assert.ok(fresh.shellWidth === 1600 && fresh.shellHeight === 1750 && fresh.cardHeight === 260
    && fresh.rows === 1 && fresh.customHeight === null && fresh.soundInPanel && fresh.bodyVisible,
  `Show the populated sound row and merged Prompt at the fresh node's starting size: ${JSON.stringify(fresh)}`);
  assert.deepEqual(empty, { ...fresh, rows: 0 }, "Keep the same Prompt and Sound geometry before sound is connected");
  assert.ok(await soundCard.locator(".sound-binding-empty").isVisible());
  assert.equal(await field("", "sound_prompt").inputValue(), "Legacy no-track direction");
  await field("", "sound_prompt").fill("");
  await page.waitForFunction(() => window.latest.sound_prompt === "");
  assert.equal(await field("", "sound_prompt").inputValue(), "");
  if (screenshots) {
    await soundCard.screenshot({ path: path.join(screenshots, "sound-empty.png") });
    await page.locator("#shell").screenshot({ path: path.join(screenshots, "prompt-empty.png") });
  }
  const commonLiteral = "  사용자 사운드 지시 {0}\nOFF  ";
  const commonPanel = page.locator('[data-prompt-expanded-editor="sound:shot"]');
  await page.locator('[data-prompt-expand-text="sound:shot"]').click();
  await commonPanel.locator("textarea").fill(commonLiteral);
  await commonPanel.locator("[data-prompt-expanded-close]").click();
  await page.waitForFunction(value => window.latest.sound_prompt === value, commonLiteral);
  await page.evaluate(track => {
    const next = {...window.latest, source_sync_revision: window.latest.source_sync_revision + 1, sound_sources:[track]};
    window.latest = next;
    window.controller.update(window.props(next));
  }, row("track-new", "New exact dialogue"));
  assert.equal(await soundCard.locator('[data-prompt-sound-editor]').count(), 1, "Adding the first sound must retain a single editor");
  assert.equal(await field("track-new", "prompt").inputValue(), `New exact dialogue\n\n${commonLiteral}`);
  assert.equal(await page.evaluate(() => window.latest.sound_prompt), commonLiteral);
  await field("track-new", "prompt").fill("");
  await page.waitForFunction(() => window.latest.sound_overlays?.["track-new"]?.prompt === "");
  assert.equal(await field("track-new", "prompt").inputValue(), "");
  assert.equal(await page.evaluate(() => window.latest.sound_prompt), commonLiteral, "Do not destroy older saved shot text when an explicit track edit supersedes it");
  const openTargetCase = async name => {
    await page.goto(`${origin}/target-${name}`);
    await page.waitForFunction(() => window.ready);
  };
  const commonSource = speaker("track-1", "source");
  await openTargetCase("selected-sheets");
  const sheetKeys = selectedSheets.map(item => "image:" + item.source_id);
  assert.deepEqual(await speakerValues("track-1", "source"), ["", ...sheetKeys]);
  assert.equal(await commonSource.locator('option[value="image:sheet-2"]').textContent(), "@image2 · Titan_ASheet_bugfly_");
  await commonSource.selectOption(sheetKeys.at(-1));
  await ranges.check();
  assert.deepEqual(await speakerValues("track-1", "source", 0), ["", ...sheetKeys]);
  await speaker("track-1", "source", 0).selectOption(sheetKeys[1]);
  await ranges.uncheck();
  assert.equal(await commonSource.inputValue(), sheetKeys.at(-1));
  await openTargetCase("normal-only");
  assert.deepEqual(await speakerGroups("track-1"), ["일반 영상"]);
  assert.deepEqual(await speakerValues("track-1", "source"), ["", "video:shot-playblast"]);
  assert.equal(await commonSource.locator("option:checked").textContent(), "참조 다시 선택");
  assert.equal(await commonSource.locator('option[value="video:removed-video"]').count(), 0);
  assert.deepEqual(await page.evaluate(() => window.latest.sound_overlays["track-1"].speaker_binding), savedMissing);
  await commonSource.selectOption("video:shot-playblast");
  assert.equal(await commonSource.inputValue(), "video:shot-playblast");
  assert.equal(await speaker("track-1", "color").count(), 0);

  await openTargetCase("mask-only");
  assert.deepEqual(await speakerGroups("track-1"), ["마스크 영상"]);
  assert.deepEqual(await speakerValues("track-1", "source"), ["", "video:shot-mask"]);
  assert.equal(await speaker("track-1", "color").locator("option:checked").textContent(), "컬러 다시 선택");
  assert.deepEqual(await speakerValues("track-1", "color"), ["", "Red", "Blue"]);
  assert.deepEqual(await page.evaluate(() => window.latest.sound_overlays["track-1"].speaker_binding), savedUnlistedColor);
  await speaker("track-1", "color").selectOption("Blue");
  await ranges.check();
  assert.equal(await commonSource.count(), 0);
  for (const index of [0, 1]) {
    assert.deepEqual(await speakerGroups("track-1", index), ["마스크 영상"]);
  }
  assert.equal(await rangeTarget(0).inputValue(), "", "A range without a stored target never inherits the common mask");
  assert.equal(await speaker("track-1", "color", 0).count(), 0);
  assert.deepEqual(await speakerValues("track-1", "color", 1), ["", "Red", "Blue"]);
  assert.equal(await speaker("track-1", "color", 1).inputValue(), "Red");
  await ranges.uncheck();
  assert.equal(await speaker("track-1", "color").inputValue(), "Blue");

  await openTargetCase("mask-pending");
  const pendingKey = "video:" + pendingMask.source_id;
  const pendingOptions = ["", "video:shot-playblast", pendingKey];
  const checkPendingColor = async (index = null) => {
    const colorField = speaker("track-1", "color", index);
    assert.equal(await colorField.isDisabled(), true);
    assert.equal(await colorField.locator("option:checked").textContent(), "선택 가능한 마스크 컬러 없음");
    assert.deepEqual(await speakerValues("track-1", "color", index), [""]);
  };
  assert.deepEqual(await speakerGroups("track-1"), ["일반 영상", "마스크 영상"]);
  assert.deepEqual(await speakerValues("track-1", "source"), pendingOptions);
  assert.equal(await commonSource.inputValue(), pendingKey);
  assert.equal(await commonSource.locator("option:checked").textContent(), pendingMask.label);
  await checkPendingColor();
  assert.deepEqual(await page.evaluate(() => window.latest.sound_overlays["track-1"].speaker_binding), savedPendingMask);
  await ranges.check();
  assert.deepEqual(await speakerValues("track-1", "source", 0), pendingOptions);
  await rangeTarget(0).selectOption(pendingKey);
  await checkPendingColor(0);
  await page.waitForFunction(id => {
    const target = window.latest.sound_overlays["track-1"].ranges[0].speaker_bindings[0];
    return target?.source_id === id && target.color === "";
  }, pendingMask.source_id);
  await page.evaluate(id => {
    const next = {...window.latest, source_sync_revision: window.latest.source_sync_revision + 1,
      speaker_sources: window.latest.speaker_sources.map(source =>
        source.source_id === id ? {...source, colors:["Red", "Green"]} : source)};
    window.latest = next;
    window.controller.update(window.props(next));
  }, pendingMask.source_id);
  await page.waitForFunction(() => {
    const select = document.querySelector('[data-sound-instance="track-1"][data-sound-speaker="color"][data-sound-range-index="0"]');
    return select && !select.disabled;
  });
  assert.equal(await speaker("track-1", "color", 0).inputValue(), "");
  await speaker("track-1", "color", 0).selectOption("Red");
  await ranges.uncheck();
  assert.equal(await commonSource.inputValue(), pendingKey);
  assert.equal(await speaker("track-1", "color").inputValue(), "Green");
  await ranges.check();
  assert.equal(await speaker("track-1", "color", 0).inputValue(), "Red");

  await openTargetCase("none");
  assert.deepEqual(await speakerGroups("track-1"), []);
  assert.deepEqual(await speakerValues("track-1", "source"), [""]);
  assert.equal(await action(commonSource, "add").isDisabled(), true);
  assert.equal(await commonSource.locator("option:checked").textContent(), "참조 다시 선택");
  assert.equal(await speaker("track-1", "color").count(), 0);
  assert.deepEqual(await page.evaluate(() => window.latest.sound_overlays["track-1"].speaker_binding), savedMissing);
  await commonSource.selectOption("");
  assert.equal(await commonSource.isDisabled(), true);
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].speaker_bindings?.[0] === null);
  assert.deepEqual(await page.evaluate(() => window.latest.sound_overlays["track-1"].speaker_bindings), [null]);

  const visibleTargetValues = () => targets.locator('[data-sound-speaker="source"]').evaluateAll(fields =>
    fields.map(field => field.value));
  const paintTargetValues = bindings => bindings.map(binding => binding ? `${binding.kind}:${binding.source_id}` : "");
  await openTargetCase("draft");
  assert.deepEqual(await visibleTargetValues(), paintTargetValues(commonFive));
  const maskOptionState = index => common(index).locator('option[value="video:shot-mask"]').evaluate(option => ({
    selected:option.selected, disabled:option.disabled,
  }));
  assert.deepEqual(await maskOptionState(0), {selected:false, disabled:true},
    "A mask with every color already assigned is unavailable to a different target in the same scope");
  assert.deepEqual(await maskOptionState(2), {selected:true, disabled:false});
  assert.deepEqual(await maskOptionState(3), {selected:true, disabled:false});
  if (targetScreenshots) await card.screenshot({path:path.join(targetScreenshots,"sound-target-isolation-off-five.png")});
  await ranges.check();
  assert.equal(await ruler.locator("[data-sound-clip]").count(), 0);
  assert.deepEqual(await visibleTargetValues(), [""]);
  assert.equal(await card.locator(".sound-target-caption").innerText(), "1번");
  if (targetScreenshots) await card.screenshot({path:path.join(targetScreenshots,"sound-target-isolation-on-empty.png")});
  await initialDraftTarget.selectOption("image:sheet-friend");
  await page.waitForFunction(() =>
    window.latest.sound_overlays["track-1"]?.pending_range_speaker_bindings?.[0]?.source_id === "sheet-friend");
  const draftState = await page.evaluate(() => window.latest.sound_overlays["track-1"]);
  assert.equal(await ruler.locator("[data-sound-clip]").count(), 0);
  assert.equal(draftState.ranges?.length || 0, 0, "Preselecting a range target never authors a time interval");
  assert.deepEqual(draftState.speaker_bindings, commonFive);
  await drag(.08, .18);
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"]?.ranges?.[0]?.speaker_bindings?.[0]?.source_id === "sheet-friend");
  const firstDrawnState = await page.evaluate(() => window.latest.sound_overlays["track-1"]);
  assert.equal(firstDrawnState.ranges.length, 1);
  assert.deepEqual(firstDrawnState.ranges[0].speaker_bindings, [friendSheet]);
  assert.equal(firstDrawnState.pending_range_speaker_bindings?.length || 0, 0);
  assert.deepEqual(firstDrawnState.speaker_bindings, commonFive);
  await drag(.44, .55);
  assert.deepEqual(await visibleTargetValues(), paintTargetValues([friendSheet, null]),
    "Only the first drawn range receives the preselected target");

  await openTargetCase("isolation");
  assert.deepEqual(await visibleTargetValues(), paintTargetValues(commonFive));
  await ranges.check();
  assert.deepEqual(await visibleTargetValues(), ["", ""], "Five common targets create no selections or extra slots in either range");
  const unselectedRangeOptions = range => rangeTarget(range).locator("option").evaluateAll(options =>
    options.map(option => [option.value, option.textContent, option.selected, option.disabled]));
  assert.deepEqual(await unselectedRangeOptions(0), await unselectedRangeOptions(1));
  assert.ok((await unselectedRangeOptions(0)).some(([value, , selected, disabled]) =>
    value === "video:shot-mask" && !selected && !disabled), "An untouched range can select the whole mask again");
  assert.equal(await rangeTarget(0,1).count(), 0);
  assert.equal(await rangeTarget(1,1).count(), 0);
  assert.equal(await speaker("track-1", "color", 0).count(), 0);
  assert.equal(await speaker("track-1", "color", 1).count(), 0);
  await drag(.66, .74);
  assert.deepEqual(await visibleTargetValues(), ["", "", ""], "A range drawn while ON starts with one blank target too");

  await rangeTarget(0).selectOption("image:sheet-friend");
  await addTarget(rangeTarget(0), rangeTarget(0,1), "image:sheet-hero");
  await rangeTarget(1).selectOption("video:shot-mask");
  await speaker("track-1", "color", 1).selectOption("Blue");
  assert.deepEqual(await visibleTargetValues(), paintTargetValues([friendSheet, repeatedSheet, blueMask, null]));
  assert.equal(await rangeTarget(1,1).count(), 0, "Adding a target in one range leaves its sibling's count unchanged");
  assert.equal(await rangeTarget(2,1).count(), 0);
  await ranges.uncheck();
  assert.deepEqual(await visibleTargetValues(), paintTargetValues(commonFive));
  await common(4).selectOption("image:sheet-third");
  const updatedCommon = commonFive.with(4, thirdSheet);
  await page.waitForFunction(() => {
    const track = window.latest.sound_overlays["track-1"];
    return track.range_enabled === false && track.speaker_bindings[4]?.source_id === "sheet-third";
  });
  savedIsolation = await page.evaluate(() => window.latest);
  const verifyIsolationSave = saved => {
    const track = saved.sound_overlays["track-1"];
    assert.deepEqual(track.speaker_bindings, updatedCommon);
    assert.deepEqual(track.ranges[0].speaker_bindings, [friendSheet, repeatedSheet]);
    assert.deepEqual(track.ranges[1].speaker_bindings, [blueMask]);
    assert.ok(!track.ranges[2].speaker_binding && (track.ranges[2].speaker_bindings || []).every(value => value === null));
  };
  verifyIsolationSave(savedIsolation);
  await page.reload();
  await page.waitForFunction(() => window.ready);
  assert.equal(await ranges.isChecked(), false);
  assert.deepEqual(await visibleTargetValues(), paintTargetValues(updatedCommon));
  await ranges.check();
  assert.deepEqual(await visibleTargetValues(), paintTargetValues([friendSheet, repeatedSheet, blueMask, null]));
  assert.equal(await speaker("track-1","color",1).inputValue(), "Blue");
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].range_enabled === true);
  savedIsolation = await page.evaluate(() => window.latest);
  verifyIsolationSave(savedIsolation);
  await page.reload();
  await page.waitForFunction(() => window.ready);
  assert.equal(await ranges.isChecked(), true);
  assert.deepEqual(await visibleTargetValues(), paintTargetValues([friendSheet, repeatedSheet, blueMask, null]));
  await ranges.uncheck();
  assert.deepEqual(await visibleTargetValues(), paintTargetValues(updatedCommon));

  await openTargetCase("cap");
  await resizeShell(1470);
  const commonFrame = await relativeSelectorFrame(common(0));
  const assertAddsBlocked = async (first, selectAt, limit) => {
    const add = action(first, "add");
    assert.equal(await add.isDisabled(), true);
    const rangeIndex = await first.getAttribute("data-sound-range-index");
    await page.waitForFunction(({index, limit}) => {
      const track = window.latest.sound_overlays["track-1"];
      const scope = index === null ? track : track.ranges[index];
      return scope.speaker_bindings?.length === limit;
    }, {index:rangeIndex, limit});
    const writes = await page.evaluate(() => window.writes.length);
    // Even events delivered before the rendered disabled state takes effect hit the mutation cap.
    await add.evaluate(button => {
      button.disabled = false;
      for (let attempt = 0; attempt < 5; attempt++) button.click();
      button.disabled = true;
    });
    assert.equal(await page.evaluate(() => window.writes.length), writes);
    assert.equal(await selectAt(limit).count(), 0);
  };
  const exhaustTargetAdds = async (first, selectAt, limit = 9) => {
    const add = action(first, "add");
    await add.press("Enter");
    await selectAt(1).waitFor();
    for (let index = 2; index < limit; index++) {
      await add.click();
      await selectAt(index).waitFor();
    }
    await assertAddsBlocked(first, selectAt, limit);
  };
  await exhaustTargetAdds(common(0), common);
  const commonCells = () => targets.locator(".sound-speaker-reference").evaluateAll(cells => cells.map(cell =>
    ({x:cell.offsetLeft, y:cell.offsetTop, width:cell.offsetWidth})));
  const offCells = await commonCells();
  assert.equal(offCells.length, 9);
  assert.ok(offCells[5].y > offCells[0].y && offCells.every((cell,index) => {
    const rowStart = index < 5 ? 0 : 5;
    return cell.y === offCells[rowStart].y && (index < 5 || cell.x === offCells[index-5].x)
      && (index === rowStart || cell.x >= offCells[index-1].x + offCells[index-1].width);
  }), `Common targets form a horizontal five-plus-four grid: ${JSON.stringify(offCells)}`);
  assert.deepEqual(await targets.locator(".sound-target-caption").allTextContents(),
    Array.from({length:9}, (_,i) => `${i+1}번`));
  assert.deepEqual(await targets.locator(".sound-target-line button").evaluateAll(buttons => buttons.map(button =>
    [button.dataset.soundSpeakerAction, button.textContent.trim(), Number(button.dataset.soundTargetIndex)])),
    Array.from({length:9}, (_,i) => i === 0 ? ["add","+",0] : ["remove","×",i]));
  assert.equal(await card.getByRole("combobox", {name:"대상 9", exact:true}).count(), 1);
  await common(4).selectOption("image:sheet-4");
  await common(5).selectOption("image:sheet-5");
  if (targetScreenshots) await card.screenshot({path:path.join(targetScreenshots,"sound-targets-off-nine.png")});
  await action(common(3), "remove").click();
  assert.equal(await action(common(0), "add").isEnabled(), true);
  assert.deepEqual(await Promise.all([common(3), common(4)].map(select => select.inputValue())),
    ["image:sheet-4","image:sheet-5"], "Removal compacts the next independent common targets");
  assert.equal((await commonCells()).length, 8);

  await ranges.check();
  const rangeFrame = await relativeSelectorFrame(rangeTarget(0));
  assert.ok(commonFrame.every((box, i) => Object.keys(box).every(key => Math.abs(box[key]-rangeFrame[i][key]) <= 1)),
    `With only two ranges the first target, type and output stay aligned: ${JSON.stringify({commonFrame,rangeFrame})}`);
  await exhaustTargetAdds(rangeTarget(0), index => rangeTarget(0,index));
  const rangeBoxes = await targets.locator('[data-sound-speaker="source"][data-sound-range-index="0"]').evaluateAll(fields =>
    fields.map(field => {const box=field.getBoundingClientRect();return {left:box.left,top:box.top,bottom:box.bottom};}));
  assert.equal(rangeBoxes.length, 9);
  assert.ok(rangeBoxes.every((box, index) => !index ||
    (Math.abs(box.left-rangeBoxes[0].left) <= 1 && box.top >= rangeBoxes[index-1].bottom
      && box.top-rangeBoxes[index-1].bottom <= 4)), "Range additions stack directly below their own first target");
  assert.equal(await rangeTarget(1).inputValue(), "image:sheet-hero");
  assert.equal(await rangeTarget(1,1).count(), 0);
  await action(rangeTarget(0,4), "remove").click();
  assert.equal(await action(rangeTarget(0), "add").isEnabled(), true);
  await ranges.uncheck();
  assert.equal((await commonCells()).length, 8);

  await openTargetCase("three");
  assert.equal(await page.locator('[data-group-id="imageSources"] .source-row.image[data-index]').count(), 3);
  assert.deepEqual(await speakerValues("track-1", "source"),
    ["", "image:sheet-hero", "image:sheet-friend", "image:sheet-third"]);
  await exhaustTargetAdds(common(0), common, 3);
  await rejectUnavailableChoice(common(1), "image:sheet-hero");
  await common(1).selectOption("image:sheet-friend");
  await rejectUnavailableChoice(common(2), "image:sheet-friend");
  await common(2).selectOption("image:sheet-third");
  assert.deepEqual(await visibleTargetValues(), paintTargetValues([repeatedSheet, friendSheet, thirdSheet]));
  await action(common(1), "remove").click();
  assert.equal(await action(common(0), "add").isEnabled(), true);
  await action(common(0), "add").click();
  assert.ok((await speakerValues("track-1", "source", null, 2)).includes("image:sheet-friend"));
  await ranges.check();
  await exhaustTargetAdds(rangeTarget(0), index => rangeTarget(0,index), 3);
  await rejectUnavailableChoice(rangeTarget(0,1), "image:sheet-hero");
  await rangeTarget(0,1).selectOption("image:sheet-friend");
  await rangeTarget(0,2).selectOption("image:sheet-third");
  assert.deepEqual(await visibleTargetValues(), paintTargetValues([repeatedSheet, friendSheet, thirdSheet, repeatedSheet]));
  assert.equal(await action(rangeTarget(1), "add").isEnabled(), true,
    "Filling one range must not use another range's target capacity");
  await action(rangeTarget(0,2), "remove").click();
  assert.equal(await action(rangeTarget(0), "add").isEnabled(), true);

  await openTargetCase("legacy-cap");
  assert.deepEqual((await visibleTargetValues()).filter(Boolean), ["image:sheet-hero","image:sheet-friend"]);
  assert.ok((await commonCells()).length <= 3, "Legacy duplicate and empty target rows are reduced to the available capacity");
  if (await common(2).count() === 0) await action(common(0), "add").click();
  await common(2).selectOption("image:sheet-third");
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].speaker_bindings?.length === 3);
  assert.deepEqual(await page.evaluate(() => window.latest.sound_overlays["track-1"].speaker_bindings),
    [repeatedSheet, friendSheet, thirdSheet]);
  await ranges.check();
  assert.deepEqual((await visibleTargetValues()).filter(Boolean), ["image:sheet-hero","image:sheet-friend","image:sheet-hero"]);
  assert.equal(await rangeTarget(0,3).count(), 0);

  await openTargetCase("legacy-distinct");
  assert.equal((await commonCells()).length, 10);
  assert.equal(await action(common(0), "add").isDisabled(), true);
  await common(9).selectOption("image:sheet-10");
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].speaker_bindings?.[9]?.source_id === "sheet-10");
  assert.equal(await page.evaluate(() => window.latest.sound_overlays["track-1"].speaker_bindings.length), 10);
  await action(common(9), "remove").click();
  assert.equal(await action(common(0), "add").isDisabled(), true);
  await action(common(8), "remove").click();
  assert.equal(await action(common(0), "add").isEnabled(), true);
  await ranges.check();
  assert.equal(await rangeTarget(0,9).inputValue(), "image:sheet-9");
  assert.equal(await action(rangeTarget(0), "add").isDisabled(), true);

  const overlapLayout = () => ruler.evaluate(timeline => {
    const rulerRect = timeline.getBoundingClientRect();
    const span = Number(timeline.dataset.span);
    const bars = [...timeline.querySelectorAll('.clip[data-sound-clip]')].map(button => {
      const box = button.getBoundingClientRect();
      const colors = [...getComputedStyle(button).backgroundImage.matchAll(/rgb\((\d+),\s*(\d+),\s*(\d+)\)/g)]
        .map(match=>match.slice(1).map(Number));
      return {top:box.top,bottom:box.bottom,left:box.left,right:box.right,tooltip:button.title,
        blueGreen:colors.length>0 && colors.every(([r,g,b])=>g>r && b>r)};
    });
    const marks = [...timeline.querySelectorAll('button.sound-clip-overlap')].map(mark => {
      const box = mark.getBoundingClientRect();
      const style = getComputedStyle(mark);
      return {start:Number(mark.dataset.overlapStart),end:Number(mark.dataset.overlapEnd),
        indexes:mark.dataset.overlapClips.split(',').map(Number),left:box.left,right:box.right,top:box.top,bottom:box.bottom,
        color:style.backgroundColor,pointer:style.pointerEvents,tooltip:mark.title,access:mark.getAttribute('aria-label')};
    });
    return {left:rulerRect.left,width:rulerRect.width,top:rulerRect.top,bottom:rulerRect.bottom,
      height:getComputedStyle(timeline).height,span,bars,marks};
  });
  const assertOverlap = async (clipCount,expected) => {
    const layout = await overlapLayout();
    assert.equal(layout.height,'29px','Timeline height stays 29px with every clip count');
    assert.equal(layout.bars.length,clipCount);
    assert.equal(new Set(layout.bars.map(bar=>bar.top)).size,clipCount ? 1 : 0,'Original clips share one row');
    assert.deepEqual(layout.marks.map(mark=>[mark.start,mark.end,mark.indexes]),expected);
    for (const bar of layout.bars) {
      assert.ok(bar.blueGreen && bar.top>=layout.top && bar.bottom<=layout.bottom,'Base clips remain teal within the ruler');
    }
    for (const mark of layout.marks) {
      assert.equal(mark.color,'rgb(245, 185, 164)');
      assert.notEqual(mark.pointer,'none');
      assert.equal(mark.access,mark.tooltip);
      assert.deepEqual(mark.tooltip.split('\n').slice(1),mark.indexes.map(index=>layout.bars[index].tooltip));
      const x = time => layout.left+layout.width*time/layout.span;
      assert.ok(Math.abs(mark.left-x(mark.start))<=3 && Math.abs(mark.right-x(mark.end))<=3,
        `Peach is limited to the projected intersection: ${JSON.stringify(mark)}`);
      assert.ok(mark.top>=layout.top && mark.bottom<=layout.bottom);
    }
    return layout;
  };
  const overlapButton = (start,end) => ruler.locator(`.sound-clip-overlap[data-overlap-start="${start}"][data-overlap-end="${end}"]`);
  const picker = page.locator('dialog.sound-range-picker[open]');
  const openOverlapPicker = async (start,end,action='click') => {
    const button = overlapButton(start,end);
    if (action==='click') await button.click();
    else await button.press(action);
    await picker.waitFor();
    const choices = picker.locator('[data-overlap-option]');
    const label = await button.getAttribute('title');
    const [intersection,...fullLabels] = label.split('\n');
    assert.deepEqual(await choices.allTextContents(),fullLabels);
    assert.equal(await picker.getAttribute('aria-label'),intersection);
    assert.ok(await picker.evaluate(node=>{
      const box = node.getBoundingClientRect();
      return Math.abs((box.left+box.right)/2-innerWidth/2)<=2
        && Math.abs((box.top+box.bottom)/2-innerHeight/2)<=2 && node.matches(':modal');
    }),'Overlap chooser opens as a viewport-centered modal');
    return button;
  };
  const chooseOverlap = async index => {
    await picker.locator(`[data-overlap-option="${index}"]`).click();
    await picker.waitFor({state:'detached'});
    await dialog.waitFor();
    assert.equal(await dialog.getAttribute('aria-label'),`샷 구간 ${index+1}`);
  };
  const openUncoveredClip = async (index, time) => {
    const {left,width,span,bars} = await overlapLayout();
    const x = left+width*time/span;
    const y = (bars[index].top+bars[index].bottom)/2;
    await page.mouse.move(x,y);
    assert.ok(await ruler.locator(`[data-sound-clip="${index}"]`).evaluate(node=>node.matches(':hover')));
    await page.mouse.dblclick(x,y);
    await dialog.waitFor();
    assert.equal(await dialog.getAttribute('aria-label'),`샷 구간 ${index+1}`);
  };
  const closeClip = async () => {
    await dialog.getByRole('button',{name:'닫기',exact:true}).click();
    await dialog.waitFor({state:'detached'});
  };
  const saveClipTime = async (index,name,value) => {
    await dialog.locator(`[name="${name}"]`).fill(String(value));
    await dialog.getByRole('button',{name:'수정',exact:true}).click();
    await page.waitForFunction(({index,name,value})=>window.latest.sound_overlays['track-1'].ranges[index][name]===value,
      {index,name,value});
    await dialog.waitFor({state:'detached'});
  };
  await openTargetCase('overlap');
  await assertOverlap(0,[]);
  await ranges.check();
  await ruler.scrollIntoViewIfNeeded();
  const simpleMarks = [[.69,.78,[0,1]]];
  const pair = await assertOverlap(2,simpleMarks);
  assert.equal(pair.span,4);
  assert.equal(pair.marks[0].tooltip,'겹침 0.69–0.78초\n1번 · 0.21–0.78초\n2번 · 0.69–1.54초');
  await card.locator('[data-sound-range-prompt]').selectOption('1');
  await dialog.waitFor();
  assert.equal(await dialog.getAttribute('aria-label'), '샷 구간 2');
  const rangeNote = dialog.locator('textarea[name="prompt"]');
  assert.ok(await rangeNote.evaluate(input => input === input.ownerDocument.activeElement));
  await rangeNote.fill('디지가 조용히 대답한다.');
  await saveClipTime(1,'start_seconds',.69);
  await page.waitForFunction(() => window.latest.sound_overlays['track-1'].ranges[1].prompt === '디지가 조용히 대답한다.');
  assert.equal(await page.evaluate(() => window.latest.sound_overlays['track-1'].ranges[0].prompt), undefined);
  if (targetScreenshots) await card.screenshot({path:path.join(targetScreenshots,'sound-range-overlap.png')});
  const initialWrites = await page.evaluate(()=>window.writes.length);
  const firstOverlap = await openOverlapPicker(.69,.78);
  if (targetScreenshots) await picker.screenshot({path:path.join(targetScreenshots,'sound-range-overlap-chooser.png')});
  await picker.getByRole('button',{name:'닫기',exact:true}).click();
  await picker.waitFor({state:'detached'});
  assert.ok(await firstOverlap.evaluate(node=>node===node.ownerDocument.activeElement));
  await openOverlapPicker(.69,.78,'Enter');
  await page.keyboard.press('Escape');
  await picker.waitFor({state:'detached'});
  assert.ok(await firstOverlap.evaluate(node=>node===node.ownerDocument.activeElement));
  assert.equal(await page.evaluate(()=>window.writes.length),initialWrites,'Closing the chooser leaves ranges untouched');
  await openOverlapPicker(.69,.78,'Space');
  await chooseOverlap(0);
  await saveClipTime(0,'out_seconds',.48);
  await assertOverlap(2,[]);
  await openUncoveredClip(0,.36);
  await saveClipTime(0,'out_seconds',.57);
  await assertOverlap(2,simpleMarks);
  await openOverlapPicker(.69,.78);
  await chooseOverlap(1);
  await saveClipTime(1,'start_seconds',.78);
  const separated = await assertOverlap(2,[]);
  const secondBar = separated.bars[1];
  const x = (secondBar.left+secondBar.right)/2, y = (secondBar.top+secondBar.bottom)/2;
  await page.mouse.move(x,y);
  await page.mouse.down();
  await page.mouse.move(x-separated.width*.2/separated.span,y,{steps:5});
  const preview = await overlapLayout();
  assert.equal(preview.height,'29px');
  assert.equal(preview.marks.length,1,'Peach intersection appears while the drag is in progress');
  assert.equal(preview.marks[0].end,.78);
  await page.mouse.up();
  await page.waitForFunction(()=>window.latest.sound_overlays['track-1'].ranges[1].start_seconds<.78);
  await openUncoveredClip(1,1);
  await saveClipTime(1,'start_seconds',.69);
  savedOverlap = await page.evaluate(()=>window.latest);
  await page.reload();
  await page.waitForFunction(()=>window.ready);
  await assertOverlap(2,simpleMarks);
  assert.deepEqual(await visibleTargetValues(),paintTargetValues([repeatedSheet,friendSheet,blueMask]));
  assert.equal(await speaker('track-1','color',1).inputValue(),'Blue');
  await card.locator('[data-sound-range-prompt]').selectOption('1');
  await dialog.waitFor();
  assert.equal(await rangeNote.inputValue(), '디지가 조용히 대답한다.');
  await closeClip();

  await openTargetCase('overlap-complex');
  await ranges.check();
  await ruler.scrollIntoViewIfNeeded();
  await assertOverlap(5,[[.69,1.2,[0,1,2]],[1.2,1.54,[0,1,2,3]],[1.54,1.88,[0,3]]]);
  for (const index of [0,1,2,3]) {
    await openOverlapPicker(1.2,1.54);
    if (index===0 && targetScreenshots) await picker.screenshot({path:path.join(targetScreenshots,'sound-range-overlap-nested.png')});
    await chooseOverlap(index);
    await closeClip();
  }
  await page.goto(origin + "/legacy-trim");
  await page.waitForFunction(() => window.ready);
  assert.ok(await ranges.isChecked());
  assert.equal(await rangeTarget(0).inputValue(), "image:sheet-hero");
  assert.equal(await speaker("track-1", "color", 0, 1).inputValue(), "Blue");
  await drag(.25, .375);
  const readTrim = () => page.evaluate(() => window.latest.sound_overlays["track-1"]);
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].ranges?.[0]?.start_seconds > 1, null, {timeout:3000});
  const movedTrim = (await readTrim()).ranges[0];
  assert.ok(movedTrim.start_seconds > 1);
  assert.deepEqual(movedTrim.speaker_bindings, [repeatedSheet, blueMask]);
  await firstClip.dblclick();
  await dialog.locator("[name=start_seconds]").fill("10");
  await dialog.locator("[type=submit]").click();
  await page.waitForFunction(() => window.latest.sound_overlays["track-1"].ranges[0].start_seconds === 10, null, {timeout:3000});
  assert.deepEqual((await readTrim()).ranges[0].speaker_bindings, [repeatedSheet, blueMask]);
  await rangeTarget(0).selectOption("image:sheet-friend");
  await ranges.uncheck();
  assert.equal(await commonSource.inputValue(), "image:sheet-hero");
  assert.equal(await speaker("track-1", "color", null, 1).inputValue(), "Blue");
  assert.equal(await ruler.getAttribute("data-span"), "8");
  assert.equal(await firstClip.count(), 0);
  assert.equal(await card.locator("[data-sound-range-prompt]").count(), 0);
  await ranges.check();
  assert.equal(await rangeTarget(0).inputValue(), "image:sheet-friend");
  assert.equal(await ruler.getAttribute("data-span"), "12");
  await openTargetCase('overlap-nine');
  await ranges.check();
  await assertOverlap(9,[[.25,1.5,[0,1,2,3,4,5,6,7,8]]]);
  await openOverlapPicker(.25,1.5);
  assert.equal(await picker.locator('[data-overlap-option]').count(),9);
  await chooseOverlap(8);
  await closeClip();
  assert.deepEqual(errors, []);
  assert.equal(externalRequests, 0);
  console.log(JSON.stringify({ status: "PASS", scope: "isolated Chromium: distinct speaker targets per scope, available-source cap, nine targets laid out five and four, per-range OFF/ON reload, isolated Prompt editors",
    layout_widths: layoutWidths, five_column_widths:fiveColumnWidths, first_target_on:onFrame[0], first_target_off:offFrame[0], fresh, empty,
    sound_range_dialog: {normal:normalRangeDialog, panned:pannedRangeDialog, small:smallRangeDialog,
      mouseDoubleClickAndKeyboard:true, topRightCloseAndFooterActions:true, focusRestoredOnCancelAndEscape:true},
    target_filters: ["image-only", "normal-video-only", "mask-only", "pending-mask-no-colors", "empty", "common-and-range", "retired-bindings"],
    target_layout_and_limit: {commonRows:[5,4], commonNumbered:true, oneAddEightRemoves:true, rangeTargets:9,
      threeAvailableSheetsCapEachScopeAtThree:true, legacyDuplicatesCollapsed:true, legacyDistinctTenRetained:true},
    target_scope_isolation: {commonOnEntry:5, blankTargetsPerNewRange:1, draftMovesOnlyToFirstRange:true,
      duplicateTargetsRejectedWithinScope:true, sameSheetReusableAcrossRanges:true, savedReloadModes:["off","on"]},
    timeline_overlap: {pastelPeachOnIntersectionOnly:true, singleRowHeightPx:29, clickEnterSpaceChooser:true,
      independentRangeEdits:true, directDoubleClickOutsideOverlap:true, centeredPickerAndCancel:true,
      noHighlightWhenTouching:true, liveDragPreview:true, persistedReload:true,multiSpeakerTargetsPreserved:true,
      testedSimultaneousRanges:9, identicalAndNested:true},
    external_requests: externalRequests, screenshot }));
} finally {
  await browser?.close();
}
