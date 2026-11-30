import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";

const argument = (name) => { const index = process.argv.indexOf(name); return index < 0 ? "" : process.argv[index + 1] || ""; };
const libraryRoot = path.resolve(argument("--library-root") || fileURLToPath(new URL("../..", import.meta.url)));
const sourcePath = path.join(libraryRoot, "widgets/HMBSeedanceGenerationWidget.js");
const source = fs.readFileSync(sourcePath, "utf8");
// Keep media creation independent from mocked widget requestAnimationFrame.
const playableVideo = execFileSync(process.env.HMB_COLOR_LUT_TEST_FFMPEG || "ffmpeg", [
  "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
  "color=c=green:s=32x24:r=8:d=0.5", "-an", "-c:v", "libvpx", "-f", "webm", "pipe:1",
], { timeout: 15000, maxBuffer: 1024 * 1024 }).toString("base64");
const evidenceDir = argument("--evidence-dir");
const receiptPath = argument("--receipt-path");
const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); }
const executablePath = process.env.HMB_SEEDANCE_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const browser = await playwright.chromium.launch({ executablePath, headless: true });
const receipt = { schema: "hmb-seedance-draft-widget-regression", source_path: sourcePath,
  source_sha256: crypto.createHash("sha256").update(fs.readFileSync(sourcePath)).digest("hex"),
  scope: "Isolated real Chrome DOM, actual widget and retained action bridge; mocked host command callback only",
  live_graph_calls: 0, paid_api_calls: 0, external_requests: 0, cases: [] };
try {
  const page = await browser.newPage({ viewport: { width: 900, height: 340 } });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/*", (route) => { receipt.external_requests += 1; return route.abort(); });
  await page.setContent('<!doctype html><meta charset="utf-8"><style>body{background:#080c14;color:#fff}.react-flow__node{width:650px;margin:12px}</style><main></main>');
  await page.evaluate(async ({code, playableVideo}) => {
    window.widget = await import(`data:text/javascript;base64,${btoa(unescape(encodeURIComponent(code)))}`);
    const ids = [1, 2, 3, 4, 5, 6, 7].map((n) => `10000000-0000-4000-8000-${String(n).padStart(12, "0")}`);
    const catalog = { schema: "hmb-shot-routing-catalog", version: 1, publisher_instance_uuid: ids[0],
      channel_uuid: ids[1], generation: 1, metadata_sha256: "a".repeat(64),
      shots: [2, 3, 4, 5, 6].map((index) => ({ shot_uuid: ids[index], number: index - 1, name: `Shot ${index - 1}`, revision: 1 })) };
    window.makeState = (shot = 1, changes = {}) => ({ schema: "hmb-seedance-shot-ui", schema_version: 2,
      shot_catalog: catalog, shot: shot ? { channel_uuid: ids[1], shot_uuid: ids[shot + 1], number: shot, name: `Shot ${shot}` } : {},
      generation: { schema: "hmb-seedance-generation-preview", version: 1, phase: "succeeded", job_id: `draft-${shot}`, media_revision: 1 },
      draft: { visible: true, action: "Draft (480p)", preview_available: false, final_available: true,
        job_id: `job-${String(shot).padStart(32, "0")}`, effective_resolution: "1080p", busy: false, reason: "", ...changes } });
    window.frames = new Map(); let frameId = 0;
    window.requestAnimationFrame = (callback) => { window.frames.set(++frameId, callback); return frameId; };
    window.cancelAnimationFrame = (id) => window.frames.delete(id);
    window.flushFrames = async () => {
      for (const [id, callback] of [...window.frames]) { window.frames.delete(id); callback(); }
      await new Promise((resolve) => setTimeout(resolve, 0));
    };
    window.fixtures = [];
    window.createFixture = (state = window.makeState(), transport = true) => {
      const node = document.createElement("div"); node.className = "react-flow__node";
      node.innerHTML = '<div data-header></div><div data-parameter-name="HMB_SEEDANCE_REFRESH_COMMAND"><div data-command></div></div>';
      document.querySelector("main").appendChild(node);
      const container = node.querySelector("[data-header]");
      const f = { node, container, commands: [], authored: [], rejects: [], state, transport };
      f.props = (value) => ({ value, onChange(next) { f.authored.push(next); return new Promise(() => {}); } });
      if (transport) f.bridge = widget.default(node.querySelector("[data-command]"), {
        value: { schema: "hmb-seedance-refresh-command", version: 1 },
        onChange(value) { f.commands.push(value); return new Promise((_, reject) => f.rejects.push(reject)); },
      });
      f.controller = widget.default(container, f.props(state));
      f.update = (value) => { f.state = value; f.controller.update(f.props(value)); };
      f.button = () => container.querySelector("[data-hmb-seedance-finalize-draft]");
      f.quality = () => f.container.querySelector("select[data-hmb-seedance-final-resolution]");
      f.selectQuality = resolution => {
        f.quality().value = resolution;
        f.quality().dispatchEvent(new Event("change", { bubbles: true }));
      };
      f.chooseFinal = (resolution = "1080p") => { f.selectQuality(resolution); f.button().click(); };
      f.cleanup = () => { f.controller.cleanup(); f.bridge?.cleanup(); node.remove(); };
      window.fixtures.push(f); return f;
    };
    window.addNativeHeader = (f) => {
      const title = document.createElement("span"); title.textContent = "HMB Seedance Generation";
      title.style.cssText = "min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis";
      const actions = f.container.querySelector("[data-hmb-native-actions]");
      const run = document.createElement("button"); run.type = "button"; run.textContent = "▷";
      run.setAttribute("aria-label", "Run node");
      f.container.querySelector("[data-hmb-native-identity]").append(title);
      actions.append(run);
      f.container.dispatchEvent(new CustomEvent("hmb-color-lut-header-state", { detail: { active: true } }));
      return { title, run };
    };
    window.view = (f) => ({ hidden: !f.button().getClientRects().length, qualityHidden: !f.quality().getClientRects().length, qualityDisabled: f.quality().disabled, quality: f.quality().value, disabled: f.button().disabled,
      text: f.button().textContent, title: f.button().title, busy: f.button().getAttribute("aria-busy"),
      error: f.container.querySelector(".hmb-seedance-shot__status").textContent });
    window.addUnsupportedPreview = async (f) => {
      const parameter = document.createElement("div"); parameter.dataset.parameterName = "video_url";
      parameter.innerHTML = '<div data-vp-video-area style="width:600px;height:240px;background:#000"><div data-native-player><video controls width="600" height="240"></video><span data-native-spinner>0:00 · loading</span></div></div>';
      f.node.append(parameter); f.region = parameter.firstElementChild;
      f.video = f.region.querySelector("video"); f.loads = 0;
      const nativeLoad = f.video.load.bind(f.video);
      f.video.load = () => { f.loads += 1; nativeLoad(); };
      f.video.setAttribute("data-raw-video-value", "https://fixture.invalid/saved.mov?token=synthetic-canary");
      f.update(f.state);
      const failed = new Promise((resolve, reject) => {
        const timeout = setTimeout(() => reject(new Error("Native Chromium did not report the invalid MOV")), 3000);
        f.video.addEventListener("error", () => { clearTimeout(timeout); resolve(); }, { once: true });
      });
      // An in-memory invalid fixture exercises Chromium's real MediaError;
      // it does not fetch a provider URL or transcode a production video.
      f.video.src = "data:video/quicktime;base64,AAAAFGZ0eXBxdCAgAAAAAHF0ICA=";
      await failed; await Promise.resolve(); await Promise.resolve();
      return f;
    };
    window.previewView = (f) => {
      const overlay = f.region.querySelector(".hmb-seedance-preview-overlay");
      return { mode: overlay?.dataset.mode, busy: overlay?.dataset.busy,
        title: overlay?.querySelector(".hmb-seedance-preview-overlay__title")?.textContent,
        static: f.region.getAttribute("data-hmb-seedance-preview-static"),
        nativeVisibility: getComputedStyle(f.region.querySelector("[data-native-player]")).visibility,
        loads: f.loads, commands: f.commands.length };
    };
    window.makePlayablePreviewVideo = async () => {
      const bytes = Uint8Array.from(atob(playableVideo), char => char.charCodeAt(0));
      const video = document.createElement("video"); video.width = 600; video.height = 240; video.muted = true;
      video.setAttribute("data-raw-video-value", "https://fixture.invalid/retained.mp4");
      const ready = new Promise((resolve, reject) => {
        const timeout = setTimeout(() => reject(new Error("Native Chromium fixture did not reach canplay")), 3000);
        video.addEventListener("canplay", () => { clearTimeout(timeout); resolve(); }, { once: true });
      });
      video.src = URL.createObjectURL(new Blob([bytes], { type: "video/webm" }));
      await ready; return video;
    };
    window.addPlayablePreview = async (f) => {
      const video = await makePlayablePreviewVideo();
      const parameter = document.createElement("div"); parameter.dataset.parameterName = "video_url";
      parameter.innerHTML = '<div data-vp-video-area style="width:600px;height:240px;background:#000"><div data-native-player></div></div>';
      f.node.append(parameter); f.region = parameter.firstElementChild; f.video = video; f.loads = 0;
      const nativeLoad = video.load.bind(video); video.load = () => { f.loads += 1; nativeLoad(); };
      f.region.firstElementChild.append(video); f.update(f.state);
      const cleanup = f.cleanup; f.cleanup = () => { cleanup(); URL.revokeObjectURL(video.src); };
      return f;
    };
  }, {code: source, playableVideo});
  const check = async (name, callback) => {
    await callback(); receipt.cases.push({ name, passed: true });
    await page.evaluate(() => { window.fixtures.splice(0).forEach((f) => f.cleanup()); });
  };
  await check("five-native-run-buttons-accept-clicks-while-only-two-shots-are-edit-locked", async () => {
    const shots = await page.evaluate(() => {
      const states = [1, 2, 3, 4, 5].map(n => makeState(n));
      const locks = states.slice(3).map(s => ({ channel_uuid: s.shot.channel_uuid, shot_uuid: s.shot.shot_uuid }));
      return states.map((s, i) => {
        const f = createFixture({...s, shot_edit_locks: locks, draft: {...s.draft, run_locked: i === 0}});
        const {run} = addNativeHeader(f);
        let clicks = 0;
        run.addEventListener("click", () => ++clicks);
        return {run, read: () => [clicks, run.inert, run.disabled, f.container.querySelector(".hmb-seedance-shot__select").disabled]};
      }).map(({run, read}, i) => {
        run.id = "independent-run-" + i;
        window.readIndependentRun ??= [];
        window.readIndependentRun.push(read);
        return run.id;
      });
    });
    for (const id of shots) await page.locator("#" + id).click({timeout: 3000});
    const values = await page.evaluate(() => window.readIndependentRun.map(read => read()));
    assert.deepEqual(values, [false, false, false, true, true].map(locked => [1, false, false, locked]));
  });
  await check("native-run-remains-clickable-across-draft-edits-and-header-remount", async () => {
    const observed = await page.evaluate(async () => {
      const f = createFixture(makeState(1, { run_locked: true }));
      let { run } = addNativeHeader(f);
      await Promise.resolve();
      const locked = run.inert && run.getAttribute("aria-disabled") === "true";
      const changed = makeState(1, { run_locked: false, source_completed: false, final_available: false });
      f.update(changed);
      const released = !run.inert && !run.hasAttribute("aria-disabled") && f.button().hidden;
      run.remove();
      run = document.createElement("button");
      run.innerHTML = '<svg class="lucide-square-play"></svg>';
      run.disabled = true; // Independently owned stock engine disablement.
      f.container.querySelector("[data-hmb-native-actions]").append(run);
      f.update(makeState(1, { run_locked: true }));
      const restored = !run.inert && !f.button().hidden && !f.button().disabled;
      f.update(changed);
      return { locked, released, restored, hostStillDisabled: run.disabled && !run.inert };
    });
    assert.deepEqual(observed, { locked: false, released: true, restored: true, hostStillDisabled: true });
  });
  await check("completed-current-Shot-and-Only-visible-without-preview-option", async () => {
    const results = await page.evaluate(() => [1, 0].map((shot) => window.view(createFixture(makeState(shot)))));
    results.forEach((result) => {
      assert.equal(result.hidden, false); assert.equal(result.disabled, false);
      assert.equal(result.quality, "1080p"); assert.equal(result.text, "생성");
      assert.match(result.title, /이 Draft의 Final/); assert.match(result.title, /현재 프롬프트·소스·설정은 다시 전송하지/);
      assert.match(result.title, /Agent도 재실행하지/); assert.match(result.title, /MOV 기본/); assert.match(result.title, /MOV 미지원 시 MP4/);
    });
  });
  await check("absent-legacy-pending-invalid-deleted-source-fail-closed", async () => {
    const results = await page.evaluate(() => {
      const legacy = makeState(); delete legacy.draft;
      const deleted = makeState(); deleted.shot_catalog = {};
      return [legacy, deleted, makeState(1, { job_id: "" }), makeState(1, { visible: false }),
        makeState(1, { busy: true }), makeState(1, { final_available: false, reason: "Draft 확인 필요" })]
        .map((value) => view(createFixture(value)));
    });
    results.slice(0, 4).forEach((value) => { assert.equal(value.hidden, true); assert.equal(value.qualityHidden, true); });
    results.forEach((value) => assert.equal(value.disabled, true));
    assert.equal(results.at(-1).title, "Draft 확인 필요");
  });
  await check("paint-first-double-click-one-bound-action-envelope", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture(); const button = f.button(); button.click(); button.click();
      const before = { count: f.commands.length, ...view(f) };
      await flushFrames(); f.update(makeState());
      return { before, commands: f.commands, authored: f.authored, retained: f.button() === button, after: view(f) };
    });
    assert.equal(result.before.count, 0); assert.equal(result.before.disabled, true);
    assert.equal(result.commands.length, 1); assert.equal(result.authored.length, 0); assert.equal(result.retained, true);
    assert.equal(result.after.disabled, true);
    assert.deepEqual(Object.keys(result.commands[0]).sort(), ["action", "action_id", "expected_draft_job_id", "final_resolution", "issued_at_ms", "schema", "version"]);
    assert.equal(result.commands[0].action, "finalize_draft"); assert.match(result.commands[0].action_id, /^final-/);
    assert.equal(result.commands[0].final_resolution, "1080p");
    assert.equal(result.commands[0].expected_draft_job_id, `job-${"1".padStart(32, "0")}`);
    assert.equal(result.commands[0].schema, "hmb-seedance-refresh-command");
  });
  await check("inline-resolution-is-free-and-isolated-by-Shot-Generator-and-Draft", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture();
      const labels = [...f.quality().options].filter(option => !option.hidden).map(option => option.textContent);
      f.selectQuality("4k");
      f.update(makeState());
      const afterEcho = view(f);
      const secondGenerator = view(createFixture(makeState()));
      f.update(makeState(2)); const shotB = view(f);
      f.update(makeState(1)); const restored = view(f);
      const replacement = makeState(1, { job_id: "job-" + "b".repeat(32) });
      f.update(replacement); const nextDraft = view(f);
      await flushFrames();
      const priorCommands = f.commands.length;
      const invalidAccepted = widget.hmbSeedanceRequestDraftFinal(f.container, "720p");
      f.chooseFinal("4k");
      await flushFrames();
      return { labels, afterEcho, secondGenerator, shotB, restored, nextDraft, priorCommands, invalidAccepted,
        commands: f.commands, source: f.state.draft.job_id, authored: f.authored };
    });
    assert.deepEqual(result.labels, ["1080p", "4K"]);
    assert.equal(result.afterEcho.quality, "4k");
    assert.equal(result.restored.quality, "4k");
    for (const snapshot of [result.secondGenerator, result.shotB, result.nextDraft]) assert.equal(snapshot.quality, "1080p");
    assert.equal(result.afterEcho.text, "생성");
    assert.equal(result.priorCommands, 0);
    assert.equal(result.invalidAccepted, false);
    assert.equal(result.commands.length, 1);
    assert.equal(result.commands[0].expected_draft_job_id, result.source);
    assert.equal(result.commands[0].final_resolution, "4k");
    assert.deepEqual(result.authored, []);
  });
  await check("Final-bridge-requires-Draft-assertion-refresh-gallery-unchanged", async () => {
    const result = await page.evaluate(() => {
      const f = createFixture();
      const bridge = window.__HMB_SEEDANCE_REFRESH_BRIDGES_V1__.get(f.node);
      let rejected = 0;
      for (const expected of [undefined, "", "arbitrary-id", `job-${"f".repeat(33)}`]) {
        try { bridge.dispatch({ action: "finalize_draft", action_id: "assertion-test", expected_draft_job_id: expected }); }
        catch { rejected += 1; }
      }
      for (const action of ["refresh_existing", "open_gallery"]) {
        bridge.dispatch({ action, action_id: "legacy-test", expected_draft_job_id: f.state.draft.job_id });
      }
      return { rejected, commands: f.commands };
    });
    assert.equal(result.rejected, 4); assert.equal(result.commands.length, 2);
    for (const command of result.commands) assert.deepEqual(Object.keys(command).sort(), ["action", "action_id", "issued_at_ms", "schema", "version"]);
  });
  await check("busy-acknowledgement-dismisses-late-delivery-rejection", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture(); f.chooseFinal(); await flushFrames();
      f.update(makeState(1, { busy: true })); f.rejects[0](new Error("old delivery error")); await Promise.resolve();
      return { ...view(f), pending: Boolean(f.container.__hmbSeedanceDraftPending), accepted: widget.hmbSeedanceRequestDraftFinal(f.container) };
    });
    assert.equal(result.disabled, true); assert.equal(result.pending, false); assert.equal(result.error, ""); assert.equal(result.accepted, false);
  });
  await check("private-My-Box-Final-assertion-retains-exact-source-and-no-property-write", async () => {
    const result = await page.evaluate(async () => {
      const id = `job-mybox-${"a".repeat(32)}`;
      const f = createFixture(makeState(0, { job_id: id, effective_resolution: "480p" }));
      f.chooseFinal("4k"); f.button().click(); await flushFrames();
      return { id, commands: f.commands, authored: f.authored, ...view(f) };
    });
    assert.equal(result.commands.length, 1);
    assert.equal(result.commands[0].expected_draft_job_id, result.id);
    assert.equal(result.commands[0].final_resolution, "4k");
    assert.equal(result.commands[0].action, "finalize_draft");
    assert.equal(result.authored.length, 0);
    assert.equal(result.disabled, true);
  });
  await check("Shot-change-before-dispatch-cancels-old-Draft-and-stale-echo", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture(); f.chooseFinal();
      const select = f.container.querySelector(".hmb-seedance-shot__select"); select.value = select.options[2].value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
      const optimistic = view(f); f.update(makeState()); const stale = view(f);
      await flushFrames(); f.update(makeState(2));
      return { optimistic, stale, acknowledged: view(f), commands: f.commands.length, authored: f.authored.length };
    });
    assert.equal(result.optimistic.hidden, true); assert.equal(result.stale.hidden, true);
    assert.equal(result.commands, 0); assert.equal(result.authored, 1); assert.equal(result.acknowledged.hidden, false);
  });
  await check("node-deletion-before-paint-and-cleanup-cancel-dispatch", async () => {
    const counts = await page.evaluate(async () => {
      const removed = createFixture(); removed.chooseFinal(); removed.node.remove();
      const cleaned = createFixture(); cleaned.chooseFinal(); cleaned.controller.cleanup();
      await flushFrames(); return [removed.commands.length, cleaned.commands.length];
    });
    assert.deepEqual(counts, [0, 0]);
  });
  await check("late-promise-on-new-Shot-never-overwrites-current-state", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture(); f.chooseFinal(); await flushFrames();
      f.update(makeState(2)); f.rejects[0](new Error("previous Shot rejected")); await Promise.resolve();
      return view(f);
    });
    assert.equal(result.hidden, false); assert.equal(result.disabled, false); assert.equal(result.error, "");
  });
  await check("delayed-host-consumption-keeps-clicked-Draft-assertion", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture(); const clicked = f.state.draft.job_id;
      f.chooseFinal(); await flushFrames(); const command = structuredClone(f.commands[0]);
      f.update(makeState(2));
      // Model delayed host consumption only. The actual Python equality guard
      // is exercised separately by the native core regression.
      const currentStoredId = f.state.draft.job_id;
      return { clicked, currentStoredId, command,
        accepted: command.expected_draft_job_id === currentStoredId };
    });
    assert.equal(result.command.expected_draft_job_id, result.clicked);
    assert.notEqual(result.clicked, result.currentStoredId);
    assert.equal(result.accepted, false, "A delayed Shot A click cannot nominate the now-current Shot B Draft.");
  });
  await check("delivery-failure-retry-reuses-idempotency-ID", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture(); f.chooseFinal("4k"); await flushFrames();
      f.rejects[0](new Error("delivery not confirmed")); await Promise.resolve();
      const failed = view(f);
      f.button().click(); f.button().click(); await flushFrames();
      return { failed, commands: f.commands };
    });
    assert.equal(result.failed.disabled, false); assert.equal(result.failed.error, "delivery not confirmed");
    assert.equal(result.failed.qualityDisabled, true);
    assert.equal(result.failed.quality, "4k");
    assert.deepEqual(result.commands.map(command => command.final_resolution), ["4k", "4k"]);
    assert.equal(result.commands.length, 2); assert.equal(result.commands[0].action_id, result.commands[1].action_id);
  });
  await check("delivery-watchdog-retry-reuses-idempotency-ID", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture(); const nativeTimeout = window.setTimeout; let timeout;
      window.setTimeout = (callback, delay, ...args) => {
        if (delay === widget.HMB_SEEDANCE_PREVIEW_ACTION_WATCHDOG_MS) { timeout = callback; return 0; }
        return nativeTimeout(callback, delay, ...args);
      };
      try {
        f.chooseFinal(); await flushFrames(); timeout(); const released = view(f);
        f.chooseFinal(); await flushFrames(); return { released, commands: f.commands };
      } finally { window.setTimeout = nativeTimeout; }
    });
    assert.equal(result.released.disabled, false); assert.match(result.released.error, /전달/);
    assert.equal(result.commands.length, 2); assert.equal(result.commands[0].action_id, result.commands[1].action_id);
  });
  await check("missing-or-detached-command-carrier-never-falls-back-to-Run", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture(makeState(), false); const noBridge = widget.hmbSeedanceRequestDraftFinal(f.container);
      const g = createFixture(); g.chooseFinal(); g.bridge.cleanup(); await flushFrames();
      return { noBridge, noBridgeView: view(f), commands: g.commands.length, detachedView: view(g) };
    });
    assert.equal(result.noBridge, false); assert.match(result.noBridgeView.error, /전달/);
    assert.equal(result.commands, 0); assert.match(result.detachedView.error, /전달/);
  });
  await check("multiple-generators-isolated-and-retained-factory-no-duplicate-listeners", async () => {
    const result = await page.evaluate(async () => {
      const all = Array.from({ length: 5 }, () => createFixture());
      for (const f of all) { f.controller = widget.default(f.container, f.props(f.state)); f.chooseFinal(); f.button().click(); }
      await flushFrames(); return all.map((f) => f.commands);
    });
    result.forEach((commands) => assert.equal(commands.length, 1));
    assert.equal(new Set(result.flat().map((command) => command.action_id)).size, 5);
  });
  await check("queued-Final-shows-local-Stop-double-click-sends-one-bound-cancel", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture(); f.chooseFinal(); await flushFrames();
      const active = f.state.draft.job_id;
      f.update(makeState(1, { busy: true, final_available: false, cancel_available: true, active_job_id: active }));
      const running = view(f); f.button().click(); f.button().click(); const queued = view(f);
      await flushFrames();
      f.update(makeState(1, { final_available: false, reason: "Use existing Task retrieval" }));
      return { active, running, queued, commands: f.commands, acknowledged: view(f) };
    });
    assert.equal(result.running.text, "Final 중지"); assert.equal(result.running.disabled, false);
    assert.match(result.running.title, /로컬.*서버 렌더는 계속/);
    assert.equal(result.queued.disabled, true); assert.equal(result.queued.text, "중지 요청 중…");
    assert.equal(result.commands.length, 2); assert.equal(result.commands[1].action, "cancel_draft_final");
    assert.equal(result.commands[1].expected_draft_job_id, result.active);
    assert.equal(result.acknowledged.disabled, true); assert.notEqual(result.acknowledged.text, "Final 중지");
  });
  await check("Stop-follows-active-Draft-through-Shot-switch-and-missing-catalog", async () => {
    const result = await page.evaluate(async () => {
      const active = makeState(1).draft.job_id;
      const f = createFixture(makeState(1, { busy: true, cancel_available: true, active_job_id: active }));
      const select = f.container.querySelector(".hmb-seedance-shot__select"); select.value = select.options[2].value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
      const duringSwitch = view(f); f.button().click();
      const changed = makeState(2, { visible: false, final_available: false, busy: true,
        cancel_available: true, active_job_id: active }); changed.shot_catalog = {};
      f.update(changed); await flushFrames();
      return { active, duringSwitch, commands: f.commands, view: view(f) };
    });
    assert.equal(result.duringSwitch.text, "Final 중지"); assert.equal(result.duringSwitch.hidden, false);
    assert.equal(result.commands.length, 1); assert.equal(result.commands[0].action, "cancel_draft_final");
    assert.equal(result.commands[0].expected_draft_job_id, result.active);
  });
  await check("stale-Stop-rejection-cannot-change-new-active-Final", async () => {
    const result = await page.evaluate(async () => {
      const a = makeState(1).draft.job_id; const b = makeState(2).draft.job_id;
      const f = createFixture(makeState(1, { busy: true, cancel_available: true, active_job_id: a }));
      f.button().click(); await flushFrames();
      f.update(makeState(2, { busy: true, cancel_available: true, active_job_id: b }));
      f.rejects[0](new Error("Old cancel rejected")); await Promise.resolve();
      const current = view(f); f.button().click(); await flushFrames();
      return { a, b, current, commands: f.commands };
    });
    assert.equal(result.current.error, ""); assert.equal(result.current.disabled, false);
    assert.equal(result.commands[0].expected_draft_job_id, result.a);
    assert.equal(result.commands[1].expected_draft_job_id, result.b);
  });
  await check("cleanup-or-deleted-node-never-delivers-pending-Stop", async () => {
    const counts = await page.evaluate(async () => {
      const running = () => makeState(1, { busy: true, cancel_available: true, active_job_id: makeState(1).draft.job_id });
      const a = createFixture(running()); a.button().click(); a.node.remove();
      const b = createFixture(running()); b.button().click(); b.controller.cleanup();
      await flushFrames(); return [a.commands.length, b.commands.length];
    });
    assert.deepEqual(counts, [0, 0]);
  });
  await check("five-Generator-native-MOV-errors-remain-visible-through-empty-events-and-identical-polls", async () => {
    const result = await page.evaluate(async () => {
      const all = await Promise.all(Array.from({ length: 5 }, (_, index) => {
        const state = makeState(0, { visible: false, final_available: false });
        Object.assign(state.generation, { phase: index < 3 ? "succeeded" : "failed",
          has_existing_video: true, media_revision: 8, guidance: index < 3 ? "" : "HTTP 429" });
        return addUnsupportedPreview(createFixture(state));
      }));
      const before = all.map(previewView);
      const overlays = all.map((f) => f.region.querySelector(".hmb-seedance-preview-overlay"));
      for (let n = 0; n < 60; n += 1) {
        for (const f of all) {
          if (n === 30) {
            const replacement = f.video.cloneNode(false);
            const nativeLoad = replacement.load.bind(replacement);
            replacement.load = () => { f.loads += 1; nativeLoad(); };
            f.video.replaceWith(replacement); f.video = replacement;
          }
          f.video.dispatchEvent(new Event("emptied"));
          f.update(structuredClone(f.state));
        }
        await Promise.resolve(); await Promise.resolve();
      }
      return { before, after: all.map(previewView), retained: all.map((f, index) => f.region.querySelector(".hmb-seedance-preview-overlay") === overlays[index]) };
    });
    receipt.five_generator_media_error_replay = result;
    for (const item of [...result.before, ...result.after]) {
      assert.equal(item.static, null); assert.equal(item.nativeVisibility, "visible");
      assert.equal(item.loads, 0); assert.equal(item.commands, 0);
      assert.doesNotMatch(String(item.title || ""), /fixture|token=|내장 미리보기 불가/);
    }
    assert.ok(result.retained.every(Boolean));
    result.after.slice(0, 3).forEach((item) => assert.equal(item.title, undefined));
    result.after.slice(3).forEach((item) => {
      assert.equal(item.mode, "badge"); assert.equal(item.busy, "false");
      assert.match(item.title, /생성에 실패/);
    });
  });
  await check("playable-result-survives-rerender-progress-and-429-without-native-reload", async () => {
    const result = await page.evaluate(async () => {
      const state = makeState(0, { visible: false }); Object.assign(state.generation, { has_existing_video: true, media_revision: 4 });
      const f = await addPlayablePreview(createFixture(state)); const video = f.video; const src = video.src;
      let overlay; let retained = true;
      for (let n = 0; n < 90; n += 1) {
        const next = structuredClone(state); next.generation.phase = ["queued", "running", "failed"][n % 3];
        next.generation.elapsed_seconds = n; next.generation.guidance = n % 3 === 2 ? "HTTP 429" : "";
        f.update(next); const current = f.region.querySelector(".hmb-seedance-preview-overlay");
        if (overlay && current !== overlay) retained = false; overlay = current;
      }
      return { ...previewView(f), retained, videoRetained: f.region.querySelector("video") === video,
        sourceRetained: video.src === src, readyState: video.readyState };
    });
    assert.equal(result.mode, "badge"); assert.equal(result.busy, "false");
    assert.equal(result.nativeVisibility, "visible"); assert.equal(result.static, null);
    assert.equal(result.loads, 0); assert.equal(result.commands, 0); assert.ok(result.readyState >= 3);
    assert.ok(result.retained && result.videoRetained && result.sourceRetained);
  });
  await check("same-URL-new-media-revision-loads-once-and-identical-polls-do-not-reload", async () => {
    const result = await page.evaluate(async () => {
      const state = makeState(0, { visible: false }); Object.assign(state.generation, { has_existing_video: true, media_revision: 4 });
      const f = await addPlayablePreview(createFixture(state)); const video = f.video; const src = video.src;
      const canPlay = new Promise((resolve, reject) => {
        const timeout = setTimeout(() => reject(new Error("Reloaded fixture did not reach canplay")), 3000);
        video.addEventListener("canplay", () => { clearTimeout(timeout); resolve(); }, { once: true });
      });
      const next = structuredClone(state); next.generation.media_revision = 5;
      f.update(next); await canPlay; await Promise.resolve(); await Promise.resolve();
      for (let n = 0; n < 90; n += 1) f.update(structuredClone(next));
      return { loads: f.loads, sourceRetained: video.src === src, videoRetained: f.region.querySelector("video") === video,
        overlay: Boolean(f.region.querySelector(".hmb-seedance-preview-overlay")), commands: f.commands.length };
    });
    assert.equal(result.loads, 1); assert.ok(result.sourceRetained && result.videoRetained);
    assert.equal(result.overlay, false); assert.equal(result.commands, 0);
  });
  await check("new-playable-source-preserves-native-host-without-a-static-failure", async () => {
    const result = await page.evaluate(async () => {
      const state = makeState(0, { visible: false }); Object.assign(state.generation, { has_existing_video: true, media_revision: 8 });
      const f = await addUnsupportedPreview(createFixture(state));
      const failed = previewView(f); const video = await makePlayablePreviewVideo();
      f.region.querySelector("[data-native-player]").replaceChild(video, f.video); f.video = video;
      const next = structuredClone(state); next.generation.media_revision = 9;
      f.update(next); await Promise.resolve(); await Promise.resolve();
      const recovered = { ...previewView(f), overlay: Boolean(f.region.querySelector(".hmb-seedance-preview-overlay")) };
      f.controller.cleanup(); URL.revokeObjectURL(video.src);
      return { failed, recovered, cleaned: f.region.hasAttribute("data-hmb-seedance-preview-static") };
    });
    assert.equal(result.failed.static, null); assert.equal(result.failed.nativeVisibility, "visible");
    assert.equal(result.recovered.overlay, false);
    assert.equal(result.recovered.static, null); assert.equal(result.recovered.nativeVisibility, "visible");
    assert.equal(result.cleaned, false);
  });
  await check("Final-action-preserves-authored-480p-controls-through-completion", async () => {
    const result = await page.evaluate(async () => {
      const f = createFixture(); const input = document.createElement("input");
      input.dataset.parameterName = "resolution"; input.value = "480p"; f.node.append(input);
      const draft = document.createElement("input"); draft.dataset.parameterName = "draft_action"; draft.value = "Draft 480p"; f.node.append(draft);
      f.chooseFinal(); f.button().click(); await flushFrames();
      f.update(makeState(1, { busy: true, final_available: false }));
      f.update(makeState(1, { final_available: false, reason: "Final already requested" }));
      f.button().click(); await flushFrames();
      return { resolution: input.value, action: draft.value, commands: f.commands, authored: f.authored };
    });
    assert.equal(result.resolution, "480p"); assert.equal(result.action, "Draft 480p");
    assert.equal(result.commands.length, 1); assert.equal(result.commands[0].action, "finalize_draft");
    assert.deepEqual(result.authored, []);
  });
  await check("general-and-480p-Draft-busy-never-display-a-Final-operation-label", async () => {
    const results = await page.evaluate(() => [
      { busy: true, final_busy: false, active_action: "Off" },
      { busy: true, final_busy: false, active_action: "Draft 480p" },
      { busy: true },
      { busy: true, final_busy: true, active_action: "Finalize Draft 1080p" },
    ].map((changes) => {
      const f = createFixture(makeState(1, { final_available: false, ...changes }));
      f.button().click(); return { ...view(f), commands: f.commands.length };
    }));
    results.slice(0, 3).forEach((result) => {
      assert.equal(result.hidden, true); assert.equal(result.qualityHidden, true); assert.equal(result.busy, "false");
    });
    assert.equal(results[3].text, "Final 처리 중…"); assert.equal(results[3].busy, "true");
    results.forEach((result) => { assert.equal(result.disabled, true); assert.equal(result.commands, 0); });
  });
  await check("web-Draft-has-no-native-Final-action-while-a-local-Draft-has-one", async () => {
    const result = await page.evaluate(async () => {
      const web = createFixture(makeState(1, { final_available: false, reason: "웹 Draft는 웹에서 Final을 실행하세요." }));
      const local = createFixture();
      const rejected = widget.hmbSeedanceRequestDraftFinal(web.container);
      web.button().click(); local.chooseFinal(); local.button().click(); await flushFrames();
      return { web: view(web), rejected, webCommands: web.commands.length, localCommands: local.commands, authored: local.authored };
    });
    assert.equal(result.web.disabled, true); assert.match(result.web.title, /웹 Draft/);
    assert.equal(result.rejected, false); assert.equal(result.webCommands, 0);
    assert.equal(result.localCommands.length, 1); assert.equal(result.localCommands[0].action, "finalize_draft");
    assert.deepEqual(result.authored, []);
  });
  await check("failed-same-URL-new-revision-can-recover-with-one-native-load", async () => {
    const result = await page.evaluate(async () => {
      const state = makeState(0, { visible: false }); Object.assign(state.generation, { has_existing_video: true, media_revision: 8 });
      const f = await addUnsupportedPreview(createFixture(state)); const video = await makePlayablePreviewVideo();
      video.setAttribute("data-raw-video-value", f.video.getAttribute("data-raw-video-value"));
      const nativeLoad = video.load.bind(video); video.load = () => { f.loads += 1; nativeLoad(); };
      f.region.querySelector("[data-native-player]").replaceChild(video, f.video); f.video = video;
      const ready = new Promise((resolve, reject) => {
        const timeout = setTimeout(() => reject(new Error("New revision did not recover")), 3000);
        video.addEventListener("canplay", () => { clearTimeout(timeout); resolve(); }, { once: true });
      });
      const next = structuredClone(state); next.generation.media_revision = 9;
      f.update(next); await ready; await Promise.resolve(); await Promise.resolve();
      for (let n = 0; n < 40; n += 1) f.update(structuredClone(next));
      const result = { loads: f.loads, overlay: Boolean(f.region.querySelector(".hmb-seedance-preview-overlay")), static: f.region.getAttribute("data-hmb-seedance-preview-static") };
      URL.revokeObjectURL(video.src); return result;
    });
    assert.equal(result.loads, 1); assert.equal(result.overlay, false); assert.equal(result.static, null);
  });
  await check("inline-Final-and-Shot-controls-fit-one-original-header-row-at-650-360-and-320", async () => {
    const results = await page.evaluate(() => [650, 360, 320].flatMap(width => [false, true].map(native => {
      const f = createFixture(); f.node.style.width = `${width}px`;
      const { title, run } = native ? addNativeHeader(f) : { title: f.container.querySelector(".hmb-seedance-shot__title") };
      const header = f.container.querySelector(".hmb-seedance-shot"), root = header.getBoundingClientRect();
      const controls = [title, ...(native ? [run] : []), f.quality(), f.button(), f.container.querySelector(".hmb-seedance-shot__select")];
      return { native, active: header.dataset.hmbNativeHeader, width: root.width, height: root.height, controls: controls.map((element) => {
        const box = element.getBoundingClientRect(); return { left: box.left-root.left, right: box.right-root.left, centerY: box.top+box.height/2, height: box.height, width: box.width };
      }) };
    })));
    for (const result of results) {
      assert.equal(result.height, 64);
      assert.equal(result.active, result.native ? "active" : "fallback");
      result.controls.forEach((box, index) => {
        assert.ok(box.left >= 0 && box.right <= result.width+1);
        assert.ok(box.width > 0 && box.height > 0, JSON.stringify(result));
        assert.ok(Math.abs(box.centerY-result.controls[0].centerY)<=1);
        if (index) assert.ok(box.left>=result.controls[index-1].right-1);
      });
    }
  });
  await check("native-dropdown-keyboard-selection-and-mouse-submit-emit-one-exact-command", async () => {
    await page.evaluate(() => addNativeHeader(createFixture()));
    const select = page.locator("select[data-hmb-seedance-final-resolution]");
    await select.focus(); await page.keyboard.press("End");
    assert.equal(await select.inputValue(), "4k");
    assert.equal(await page.evaluate(() => fixtures[0].commands.length), 0);
    const generate = page.locator("[data-hmb-seedance-finalize-draft]");
    const box = await generate.boundingBox();
    await page.mouse.dblclick(box.x + box.width / 2, box.y + box.height / 2);
    await page.evaluate(() => flushFrames());
    const commands = await page.evaluate(() => fixtures[0].commands);
    assert.deepEqual(commands.map(c => [c.action,c.final_resolution]), [["finalize_draft","4k"]]);
  });
  assert.deepEqual(errors, []); assert.equal(receipt.external_requests, 0);
  assert.doesNotMatch(source, /\b(?:fetch|XMLHttpRequest|WebSocket)\s*\(/);
  receipt.status = "PASS";
  if (evidenceDir) {
    fs.mkdirSync(evidenceDir, { recursive: true });
    await page.evaluate(() => {
      const f = createFixture(); f.node.style.width = "790px";
      addNativeHeader(f);
    });
    const clip = await page.locator(".hmb-seedance-shot").boundingBox();
    await page.screenshot({ clip, path: path.join(evidenceDir, "draft-final-header.png") });
    await page.evaluate(() => { window.fixtures.at(-1).selectQuality("4k"); });
    await page.screenshot({ clip, path: path.join(evidenceDir, "draft-final-inline-4k.png") });
    await page.evaluate(() => {
      const f = window.fixtures.at(-1);
      f.update(makeState(1, { source_completed: true, final_state: "completed", final_resolution: "1080p",
        final_available: true, finals_by_resolution: { "1080p": "completed", "4k": "available" } }));
      f.selectQuality("4k");
    });
    assert.equal(await page.locator("[data-hmb-seedance-finalize-draft]").isEnabled(), true);
    await page.screenshot({ clip, path: path.join(evidenceDir, "after-1080p-select-4k.png") });
    await page.evaluate(() => {
      const f = window.fixtures.at(-1);
      f.update(makeState(1, { busy: true, final_available: false, cancel_available: true, active_job_id: f.state.draft.job_id }));
    });
    await page.screenshot({ clip, path: path.join(evidenceDir, "draft-stop-header.png") });
  }
  console.log(`HMB Seedance Draft widget: PASS (${receipt.cases.length} real-browser cases; graph/API/paid 0)`);
} catch (error) { receipt.status = "FAIL"; receipt.error = error.stack; throw error; }
finally {
  await browser.close();
  if (evidenceDir) { fs.mkdirSync(evidenceDir, { recursive: true }); fs.writeFileSync(path.join(evidenceDir, "widget-draft-receipt.json"), JSON.stringify(receipt, null, 2)); }
  if (receiptPath) { fs.mkdirSync(path.dirname(receiptPath), { recursive: true }); fs.writeFileSync(receiptPath, JSON.stringify(receipt, null, 2)); }
}
