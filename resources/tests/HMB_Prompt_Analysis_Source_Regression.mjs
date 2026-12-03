import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {createRequire} from "node:module";

const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); }
const widget = fs.readFileSync(new URL("../../widgets/HMBPromptLibraryScopedBindingWidget.js", import.meta.url));
const { normalizeState } = await import(`data:text/javascript;base64,${widget.toString("base64")}`);
const channel = "11111111-1111-4111-8111-111111111111";
const shots = [1, 2].map(number => ({channel_uuid: channel,
  shot_uuid: `22222222-2222-4222-8222-${String(number).padStart(12, "0")}`, number, name: `Shot ${number}`,
  selected_source_uids: number === 1 ? ["image-1", "image-2"] : []}));
const state = {
  multi_shot_enabled: true, shot: shots[0], text: {
    VIDEO_VFX: "Use the observed effect cue", SCENE_CONTEXT: "Private scene note stays in Prompt",
  },
  images: [{asset_source_uid: "image-1", asset_managed: true, label: "Image one", present: true},
    {asset_source_uid: "image-2", asset_managed: true, label: "Image two", image_sub_type: "Analysis", present: true}],
  videos: [{video_uid: "video-1", picker_managed: true, label: "Video one", video_sub_type: "Analysis", present: true},
    {video_uid: "video-2", picker_managed: true, label: "Video two", present: true}],
  picker: {ordered_video_uids: ["video-1", "video-2"]},
  sound_sources: [
    {instance_id: "audio-1", source_uid: "audio-original", name: "Audio one", enabled: true, purpose: "mix"},
    {instance_id: "audio-2", source_uid: "audio-ignored", name: "Audio two", enabled: false},
    {instance_id: "audio-3", source_uid: "audio-analysis", name: "Audio three", enabled: false, audio_sub_type: "Analysis"},
  ],
  image_asset: {shot_catalog: shots, shot_catalog_routing: {
    publisher_instance_uuid: channel, channel_uuid: channel, generation: 1, metadata_sha256: "a".repeat(64),
  }},
};
const savedAnalysisAudio = normalizeState(state).sound_sources.find(row => row.instance_id === "audio-3");
assert.equal(savedAnalysisAudio.audio_sub_type, "Analysis", "Previously saved analysis rows still load unchanged.");
assert.equal(savedAnalysisAudio.enabled, false);
const html = `<!doctype html><meta charset="utf-8"><div class="react-flow__node" style="width:1750px;height:1600px"><div id="host" style="width:1700px;height:1500px"></div></div><script type="module">
import mount from '/widget.js';
window.fixture = ${JSON.stringify(state)};
window.requests = [];
window.props = (value, disabled=false) => ({value: JSON.stringify(value), disabled, onChange: async raw => {
  const request = JSON.parse(raw);
  window.requests.push(request);
}});
window.controller = mount(document.getElementById('host'), window.props(window.fixture));
window.ready = true;
</script>`;
const browser = await playwright.chromium.launch({
  executablePath: process.env.HMB_PROMPT_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", headless: true,
});
try {
  const page = await browser.newPage({viewport: {width: 1820, height: 1720}});
  const errors = [];
  const origin = "http://127.0.0.1:55000";
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && url.pathname === "/") return route.fulfill({contentType: "text/html; charset=utf-8", body: html});
    if (url.origin === origin && url.pathname === "/widget.js") return route.fulfill({contentType: "text/javascript; charset=utf-8", body: widget});
    return route.abort();
  });
  await page.goto(origin);
  await page.waitForFunction(() => window.ready);
  const retiredControls = page.locator("[data-prompt-analysis], [data-prompt-analysis-dialog], [data-analysis-send]");
  assert.equal(await retiredControls.count(), 0);
  const imageMode = page.locator('select[data-field="image_sub_type"]');
  const videoMode = page.locator('select[data-field="video_sub_type"]');
  const soundRow = instance => page.locator(`[data-sound-row="${instance}"]`);
  const output = (instance, target) => soundRow(instance).locator(`[data-sound-output="${target}"]`);
  assert.equal(await imageMode.nth(1).inputValue(), "Analysis");
  assert.equal(await videoMode.nth(0).inputValue(), "Analysis");
  assert.equal(await page.locator('[data-sound-field="audio_sub_type"], [data-sound-field="purpose"]').count(), 0);
  assert.equal(await soundRow("audio-1").getByRole("checkbox", { name: "제네레이터 사용", exact: true }).count(), 1);
  assert.equal(await soundRow("audio-1").getByRole("checkbox", { name: "Color LUT 사용", exact: true }).count(), 1);
  assert.equal(await output("audio-1", "reference").isChecked(), false);
  assert.equal(await output("audio-1", "mix").isChecked(), true);
  assert.equal(await output("audio-1", "mix").isDisabled(), true, "The remaining active output cannot be turned off.");
  for (const instance of ["audio-2", "audio-3"]) {
    assert.equal(await output(instance, "reference").isChecked(), false);
    assert.equal(await output(instance, "mix").isChecked(), false);
  }

  await imageMode.nth(0).selectOption("Analysis");
  await videoMode.nth(1).selectOption("Analysis");
  await output("audio-1", "reference").check();
  await page.waitForFunction(() => window.requests.some(request =>
    request.images?.[0]?.image_sub_type === "Analysis" &&
    request.videos?.[1]?.video_sub_type === "Analysis" &&
    request.sound_overlays?.["audio-1"]?.purpose === "both" &&
    request.sound_overlays?.["audio-1"]?.audio_sub_type === "Apply"));
  assert.equal(await output("audio-1", "mix").isEnabled(), true);
  await output("audio-1", "reference").uncheck();
  await page.waitForFunction(() => window.requests.at(-1)?.sound_overlays?.["audio-1"]?.purpose === "mix");
  assert.equal(await output("audio-1", "mix").isDisabled(), true);
  assert.equal(await page.evaluate(() => window.requests.every(request => {
    const untouched = request.sound_overlays?.["audio-3"];
    return untouched?.audio_sub_type === undefined || untouched.audio_sub_type === "Analysis";
  })), true, "Editing other media must not enable saved audio analysis entries.");
  assert.equal(await retiredControls.count(), 0);
  await page.evaluate(() => window.controller.update(window.props(window.fixture, true)));
  assert.equal(await output("audio-1", "reference").isDisabled(), true);
  assert.equal(await output("audio-1", "mix").isDisabled(), true);
  assert.equal(await retiredControls.count(), 0);
  assert.equal(await page.evaluate(() => window.requests.some(request => request.schema === "hmb-prompt-analysis-pick")), false);
  assert.deepEqual(errors, []);
  console.log("Prompt analysis subtype: PASS (image/video edits, Generator and Color LUT outputs, saved audio analysis, no Prompt analysis dispatch)");
} finally { await browser.close(); }
