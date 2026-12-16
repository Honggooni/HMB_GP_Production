// Headless desktop regression. All HTTP responses are fulfilled in memory.
// HMB_PICKER_TEST_ROOT points at a staged or installed library, with test
// dependencies and generated fixtures kept outside that library.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { nativeTestBrowserPath, nativeTestPlaywright, regressionPython } from "./_hmb_native_editor_fixture.mjs";

const root = fileURLToPath(new URL("../..", import.meta.url));
const source = fs.readFileSync(path.join(process.env.HMB_PICKER_TEST_ROOT || root,
  "widgets/HMBVideoPickerLibraryWidget_v032.js"), "utf8");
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
const poster = run("-f", "lavfi", "-i", "color=blue:size=320x180", "-frames:v", "1",
  "-c:v", "png", "-f", "image2pipe", "pipe:1");

const origin = "http://127.0.0.1:7564";
const imageUrl = origin + "/static/hmb_video_thumb_b_1234567890abcdef12345678.png";
const shots = ["aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  "cccccccc-cccc-4ccc-8ccc-cccccccccccc"];
const fixture = {
  runtime_instance_id: "isolated-cursors", state_revision: 1, state_writer: "python", language: "en",
  shot_publisher_instance_uuid: "11111111-1111-4111-8111-111111111111",
  channel_uuid: "22222222-2222-4222-8222-222222222222",
  active_picker_shot_uuid: shots[0], shot_uuid: shots[0], preview_video_uid: "a", selected_video_uid: "a",
  viewport_mode: "video", shot_selections: shots.map((shot_uuid, i) => ({ shot_uuid, number: i+1, name: "Shot "+(i+1) })),
  picker_shots: shots.map((workspace_uuid, i) => ({
    workspace_uuid, bound_shot_uuid: workspace_uuid, name: "Shot "+(i+1), number: i+1,
    video_asset_uids: [["a", "other"], ["b"], ["c"]][i], selected_video_uids: [["a"], ["b"], ["c"]][i],
    preview_video_uid: ["a", "b", "c"][i],
  })),
  videos: ["a", "other", "b", "c"].map((uid, i) => ({
    video_uid: uid, source_uid: uid, label: uid, picker_shot_uuid: shots[Math.max(0,i-1)],
    video_path: "C:/fixture/"+uid+".mp4", video_url: origin+"/external/"+(uid === "c" ? "b" : uid)+".mp4?v=1",
    thumbnail_url: uid === "b" ? imageUrl : "",
    frame_metadata: { start_frame: 101, end_frame: 196, frame_count: 96, fps: 24, has_maya_frame_range: true },
  })),
};
const browser = await nativeTestPlaywright().chromium.launch({ headless: true,
  executablePath: nativeTestBrowserPath(), args: ["--mute-audio", "--disable-background-networking"] });
const errors = [], requests = [];
let unblock;
const hold = new Promise(resolve => { unblock = resolve; });
try {
  const page = await browser.newPage({ viewport: { width: 1700, height: 1450 } });
  page.setDefaultTimeout(7000);
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", async route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) {
      errors.push("Unexpected external URL");
      return route.abort();
    }
    requests.push(url.pathname);
    if (url.pathname === "/widget.js") return route.fulfill({ contentType: "text/javascript", body: source });
    if (url.href === imageUrl) return route.fulfill({ contentType: "image/png", body: poster });
    if (url.pathname.endsWith(".mp4")) {
      if (url.pathname === "/external/b.mp4") await hold;
      const range = /^bytes=(\d+)-(\d*)$/.exec(route.request().headers().range || "");
      const start = Number(range?.[1] || 0), end = Math.min(Number(range?.[2] || media.length-1),media.length-1);
      const headers = { "Accept-Ranges": "bytes" };
      if (range) headers["Content-Range"] = "bytes "+start+"-"+end+"/"+media.length;
      return route.fulfill({ contentType: "video/mp4", status: range ? 206 : 200, headers, body: media.subarray(start, end+1) });
    }
    return route.fulfill({ contentType: "text/html", body: '<!doctype html><meta charset="utf-8"><div id="host" style="width:1600px;min-height:1200px"></div>' });
  });
  await page.goto(origin);
  await page.evaluate(async state => {
    const { default: mount } = await import("/widget.js");
    window.host = document.querySelector("#host");
    host.__hmbVideoPickerExpanded = true;
    window.current = () => host.querySelector("#picker-video") || host.__hmbCompactSharedVideoPlayer;
    window.loads = 0;
    const original = HTMLMediaElement.prototype.load;
    HTMLMediaElement.prototype.load = function(...args) {
      if (this.id === "picker-video") window.loads++;
      return original.apply(this, args);
    };
    window.controller = mount(host, { value: state, onChange: () => {} });
    window.first = current();
    first.volume = 0.37;
  }, fixture);
  const ready = () => page.waitForFunction(() => current()?.readyState >= 2 && !current().seeking);
  const seek = async frame => {
    await page.evaluate(frame => {
      const seek = host.querySelector("#video-seek");
      seek.value = String(frame);
      seek.dispatchEvent(new Event("input", { bubbles: true }));
    }, frame);
    await ready();
  };
  const state = () => page.evaluate(() => ({
    uid: current()?.getAttribute("data-video-uid"), time: current()?.currentTime, paused: current()?.paused,
    volume: current()?.volume, muted: current()?.muted, retained: current() === first, loads,
    poster: current()?.getAttribute("poster"), frame: Number(host.querySelector("#video-seek")?.value),
  }));
  const shot = i => page.locator('[data-picker-shot-activate="'+shots[i]+'"]:visible').first().click();
  const play = uid => page.locator('[data-play-video-uid="'+uid+'"]:visible').first().click();
  const mode = async expanded => {
    await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent("dblclick");
    await page.waitForFunction(value => host.__hmbVideoPickerExpanded === value, expanded);
  };
  const expectFrame = async (uid, frame, expectedLoads) => {
    await ready();
    const actual = await state();
    assert.equal(actual.uid, uid);
    assert.equal(actual.paused, true);
    assert.equal(actual.retained, true);
    assert.equal(actual.muted, false);
    assert.equal(actual.volume, 0.37);
    assert.ok(Math.abs(actual.time - (frame-101)/24) < 0.01, JSON.stringify(actual));
    assert.equal(actual.frame, frame);
    assert.equal(actual.loads, expectedLoads);
  };

  await ready();
  await seek(119);
  await page.waitForFunction(() => host.__hmbPickerNextPoster?.image?.naturalWidth === 320);
  assert.equal(requests.filter(value => value.includes("hmb_video_thumb")).length, 1);
  assert.equal(requests.some(value => value.endsWith("b.mp4") || value.endsWith("other.mp4")), false);
  await shot(1);
  assert.equal((await state()).poster, imageUrl);
  unblock();
  await expectFrame("b", 101, 1);
  assert.equal((await state()).poster, null);
  await seek(131);
  await shot(2);
  await expectFrame("c", 101, 1);
  await seek(143);
  await shot(1);
  await expectFrame("b", 131, 1);
  await shot(0);
  await expectFrame("a", 119, 2);
  console.log("PASS next local poster, no video prefetch, independent same-URL shot cursors and volume");

  await play("other");
  await page.waitForFunction(() => !current().paused && current().currentTime > 0);
  await play("other");
  await seek(149);
  await play("a");
  await page.waitForFunction(() => !current().paused && current().readyState >= 2 && !current().seeking);
  assert.ok((await state()).time >= 0.74);
  await play("a");
  await play("other");
  await page.waitForFunction(() => !current().paused && current().readyState >= 2 && !current().seeking);
  assert.ok((await state()).time >= 1.99);
  await play("other");
  await seek(125);
  await mode(false);
  await play("other");
  await page.waitForFunction(() => !current().paused && current().readyState >= 2 && !current().seeking);
  assert.ok((await state()).time >= 0.99);
  await play("other");
  const compact = await state();
  await mode(true);
  await ready();
  const expanded = await state();
  assert.ok(Math.abs(expanded.time - compact.time) < 0.05, JSON.stringify({ compact, expanded }));
  assert.equal(expanded.paused, true);
  assert.ok(expanded.retained && !expanded.muted);
  assert.equal(expanded.volume, 0.37);
  console.log("PASS actual same-shot card playback and compact/expanded handoff");

  await seek(155);
  await page.evaluate(shots => {
    for (const id of [shots[1], shots[0]]) host.querySelector('[data-picker-shot-activate="'+id+'"]').click();
  }, shots);
  await ready();
  await page.waitForTimeout(400);
  const last = await state();
  assert.equal(last.uid, "other");
  assert.equal(last.frame, 155);
  assert.equal(last.paused, true);
  const cleanup = await page.evaluate(() => {
    const size = host.__hmbPickerPlaybackPositions?.size;
    controller.cleanup();
    return { size, poster: !!host.__hmbPickerNextPoster, cursors: !!host.__hmbPickerPlaybackPositions };
  });
  assert.ok(cleanup.size >= 3 && cleanup.size <= 50);
  assert.deepEqual([cleanup.poster, cleanup.cursors], [false, false]);
  assert.deepEqual(errors, []);
  console.log("PASS rapid A/B/A, no stale autoplay, bounded cleanup", JSON.stringify({
    sha256: createHash("sha256").update(source).digest("hex"), loads: last.loads, externalRequests: 0,
  }));
} finally {
  unblock();
  await browser.close();
}
