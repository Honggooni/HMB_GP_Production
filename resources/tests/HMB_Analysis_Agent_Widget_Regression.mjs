import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import { checkPostWidgetStartup } from "./_hmb_post_widget_startup.mjs";
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import {createRequire} from "node:module";

const require = createRequire(import.meta.url);
let playwright;
try {
  playwright = require("playwright");
} catch {
  playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright"));
}
const executablePath = process.env.HMB_COLOR_LUT_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const widgetSource = name => fs.readFileSync(process.env.HMB_TEST_LIBRARY
  ? path.join(process.env.HMB_TEST_LIBRARY, "widgets", name)
  : new URL(`../../widgets/${name}`, import.meta.url), "utf8");
const source = widgetSource("HMBAnalysisAgentWidget.js");
const state = {
  revision: 3, channel_uuid: "channel", shot_uuid: "shot-1",
  result_text: "Generated observation",
  shots: Array.from({length: 5}, (_, i) => ({number: i + 1, shot_uuid: `shot-${i + 1}`, name: `Shot ${i + 1}`})),
  slot: {kind: "video", origin: "prompt", source_id: "video:example", frame_ranges: [{start: 0, end: 95}], guidance: "",
    result: {cache_hit: true, observations: {effect_shape: [{observation: "<script>observe</script>"}],
      effect_timing: [{observation: "visible glow", start: 0, end: 2}]}}, categories: []},
  source: {kind: "video", source_id: "video:example", name: "example.mov", frame_count: 240, frame_rate: 24,
    preview_url: "https://external.invalid/video.mov"},
  sources: [{kind: "video", source_id: "video:example", name: "example.mov"},
    {kind: "image", source_id: "image:example", name: "example.png"},
    {kind: "audio", source_id: "audio:example", name: "example.wav"}],
  categories: ["camera", "motion", "cut_timing", "effect_shape", "effect_timing"],
};
const html = `<!doctype html><meta charset="utf-8"><main id="widget" style="width:640px;height:620px"></main><script type="module">
import mount from '/widget.js';
window.state = ${JSON.stringify(state).replaceAll("<", "\\u003c")};
window.commands = []; window.locked = false;
window.props = () => ({value:window.state, disabled:window.locked, onChange:v=>window.commands.push(v.__hmb_analysis_command)});
// The host can mount before a shot or an interval draft has arrived.
const initial = {...window.props(), value:JSON.stringify({revision:1,shots:[]})};
window.controller = mount(document.getElementById('widget'), initial);
window.controller.update(initial);
window.controller.update(window.props());
window.ready = true;
</script>`;
const server = http.createServer((request, response) => {
  if (request.url === "/fixture.png") {
    response.setHeader("Content-Type", "image/png");
    response.end(Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j2ZkAAAAASUVORK5CYII=", "base64"));
    return;
  }
  response.setHeader("Content-Type", request.url === "/widget.js" ? "text/javascript; charset=utf-8" : "text/html; charset=utf-8");
  response.end(request.url === "/widget.js" ? source : html);
});
await listenBrowserSafeLoopback(server);

async function assertCategoryRow(page, labels) {
  const row = page.locator(".ha-categories");
  assert.equal(labels.length, 5);
  assert.deepEqual(await row.locator("label").allTextContents(), labels);
  for (const width of [800, 640, 430, 300]) {
    await page.locator("#widget").evaluate((element, width) => { element.style.width = `${width}px`; }, width);
    const layout = await row.evaluate(element => {
      const boxes = [...element.querySelectorAll("label")].map(label => label.getBoundingClientRect());
      const style = getComputedStyle(element);
      const content = element.closest(".ha-content");
      return {aligned: boxes.every(box => Math.abs(box.top - boxes[0].top) <= 1),
        equalSize: boxes.every(box => Math.abs(box.width - boxes[0].width) <= 1 && Math.abs(box.height - boxes[0].height) <= 1),
        noWrap: [...element.querySelectorAll("label")].every(label => getComputedStyle(label).whiteSpace === "nowrap"),
        scrollable: style.overflowX === "auto", overflows: element.scrollWidth > element.clientWidth,
        parentOverflow: content.scrollWidth > content.clientWidth};
    });
    assert.equal(layout.aligned && layout.equalSize && layout.noWrap && layout.scrollable, true,
      `Category switches use equal boxes in one row at ${width}px`);
    assert.equal(layout.parentOverflow, false, `Overflow stays in the checkbox row at ${width}px`);
    if (layout.overflows) {
      assert.equal(await row.evaluate(element => {
        element.scrollLeft = element.scrollWidth;
        const last = element.querySelector("label:last-of-type").getBoundingClientRect();
        return element.scrollLeft > 0 && last.right <= element.getBoundingClientRect().right + 1;
      }), true, "The entire last choice is reachable by horizontal scrolling");
    }
  }
  await page.locator("#widget").evaluate(element => { element.style.width = "640px"; });
}

async function assertSourceRow(page) {
  for (const width of [800, 640, 430, 300]) {
    await page.locator("#widget").evaluate((element, width) => { element.style.width = `${width}px`; }, width);
    const row = await page.locator(".ha-source-row").evaluate(element => {
      const [kind, source, clear] = [...element.children].map(child => child.getBoundingClientRect());
      const outer = element.getBoundingClientRect();
      return {outerWidth: outer.width, kindWidth: kind.width, sourceWidth: source.width,
        aligned: Math.abs(kind.top - source.top) <= 1 && Math.abs(source.top - clear.top) <= 1,
        clearAtRight: Math.abs(clear.right - outer.right) <= 1,
        noOverflow: element.closest(".ha-content").scrollWidth === element.closest(".ha-content").clientWidth};
    });
    assert.equal(row.aligned && row.clearAtRight && row.noOverflow, true, `Source controls fit one row at ${width}px`);
    if (width >= 640) {
      assert.ok(row.kindWidth / row.outerWidth >= .20 && row.kindWidth / row.outerWidth <= .24);
      assert.ok(row.sourceWidth > row.outerWidth * .55, "File selector uses most of the row");
    }
  }
  await page.locator("#widget").evaluate(element => { element.style.width = "800px"; });
}

async function assertWorkspaceLayout(page) {
  const widget = page.locator("#widget");
  for (const [width, height] of [[736, 1055], [800, 1050], [606, 625], [430, 625]]) {
    await widget.evaluate((element, [w, h]) => {
      element.style.width = `${w}px`;
      element.style.height = `${h}px`;
    }, [width, height]);
    const layout = await widget.evaluate(element => {
      const bounds = selector => {
        const {top, left, right, bottom, width, height} = element.querySelector(selector).getBoundingClientRect();
        return {top, left, right, bottom, width, height};
      };
      const guidance = element.querySelector("[data-guidance]");
      return {tabs: bounds(".ha-tabs"), sources: bounds(".ha-source-row"), workspace: bounds(".ha-workspace"),
        preview: bounds(".ha-preview"), guidance: bounds("[data-guidance]"), guidanceBox: bounds(".ha-guidance"),
        range: bounds(".ha-intervals"),
        review: bounds(".ha-review"), actions: bounds(".ha-bottom"), content: bounds(".ha-content"),
        guidanceInWorkspace: guidance.closest(".ha-workspace") !== null};
    });
    assert.ok(layout.tabs.bottom <= layout.sources.top && layout.sources.bottom < layout.workspace.top,
      "The media selector is directly above the media and guidance area");
    assert.ok(layout.guidanceInWorkspace, "Guidance lives in the media area");
    assert.ok(Math.abs(layout.preview.width / layout.preview.height - 16 / 9) < .01,
      "Preview keeps its 16:9 frame");
    assert.ok(width >= 606 ? layout.preview.right < layout.guidance.left : layout.preview.bottom <= layout.guidance.top,
      "Guidance sits beside the preview on a wide node and below it on a narrow node");
    if (width >= 606) {
      for (const edge of ["top", "bottom", "width", "height"]) {
        assert.ok(Math.abs(layout.preview[edge] - layout.guidanceBox[edge]) <= 1,
          `The preview and guidance have matching ${edge} at ${width}px`);
        assert.ok(Math.abs(layout.preview[edge] - layout.guidance[edge]) <= 1,
          `The guidance editor fills its aligned box at ${width}px`);
      }
    }
    assert.ok(layout.workspace.bottom <= layout.range.top && layout.range.bottom <= layout.review.top,
      "The interval selector comes after the media and before the analysis output");
    if (width === 736) {
      assert.ok(layout.actions.bottom <= layout.content.bottom + 1,
        "The analysis action is visible at the new default size");
    }
  }
  await widget.evaluate(element => { element.style.width = "800px"; element.style.height = "1050px"; });
  assert.equal(await page.getByText(/직접 분석하려면|빈 구간을 드래그해/).count(), 0,
    "Source and interval instructions no longer consume a separate line");
  const guidance = page.locator("[data-guidance]");
  assert.equal(await page.getByRole("textbox", {name: "참고 지시 (선택)", exact: true}).count(), 1);
  assert.match(await guidance.getAttribute("placeholder"), /^참고 지시 \(선택\)/);
  assert.equal(await page.locator(".ha-guidance").textContent().then(text => text.trim()), "",
    "The guidance label moves inside the input");
  assert.equal(await guidance.evaluate(element => getComputedStyle(element).resize), "none");
  const before = await guidance.evaluate(element => element.clientHeight);
  await guidance.fill("참고 지시\n".repeat(50));
  assert.deepEqual(await guidance.evaluate(element => ({
    height: element.clientHeight,
    scrollable: element.scrollHeight > element.clientHeight && /^(auto|scroll)$/.test(getComputedStyle(element).overflowY),
  })), {height: before, scrollable: true}, "Long guidance scrolls inside the unchanged editor");
  await widget.evaluate(element => { element.style.height = "1180px"; });
  assert.equal(await guidance.evaluate(element => element.clientHeight), before,
    "Height-only resizing retains the aligned 16:9 bounds");
  await widget.evaluate(element => { element.style.width = "900px"; element.style.height = "1180px"; });
  assert.ok(await guidance.evaluate(element => element.clientHeight) > before,
    "Resizing the whole node enlarges the guidance editor");
  await guidance.fill("");
  await widget.evaluate(element => { element.style.width = "800px"; element.style.height = "1050px"; });
}

async function assertRangeEditorToggle(page) {
  const range = page.locator(".ha-intervals");
  const toggle = range.locator("[data-action=toggle-range]");
  const trackArea = range.locator("[data-ha-key=range-track-area]");
  const track = trackArea.locator("[data-interval-track]");
  const analyze = page.locator("[data-action=analyze]");
  assert.equal(await toggle.getAttribute("aria-expanded"), "false", "Video ranges default to OFF");
  assert.equal(await track.isVisible(), false);
  assert.equal(await analyze.isEnabled(), true);
  assert.equal(await range.locator("[data-interval-message]").textContent(), "전체 영상 분석");
  await analyze.click();
  const fullRun = await page.evaluate(() => window.commands.at(-1));
  assert.equal(fullRun.full_video, true, "OFF uses the whole video even with a saved range");
  assert.deepEqual(fullRun.frame_ranges, [{start: 0, end: 95}], "OFF preserves the saved range");
  await page.evaluate(() => {
    window.state = {...window.state, ack: window.commands.at(-1).id};
    window.controller.update(window.props());
  });
  await page.evaluate(() => {
    window.readySource = window.state.source;
    const {frame_count, ...coldSource} = window.readySource;
    window.state = {...window.state, source: coldSource};
    window.controller.update(window.props());
  });
  assert.equal(await analyze.isEnabled(), true, "Full video does not wait for frame-picker metadata");
  await analyze.click();
  const coldRun = await page.evaluate(() => window.commands.at(-1));
  assert.equal(coldRun.full_video, true);
  assert.equal("frame_ranges" in coldRun, false, "Unavailable metadata does not clear stored ranges");
  await page.evaluate(() => {
    window.state = {...window.state, ack: window.commands.at(-1).id, source: window.readySource};
    window.controller.update(window.props());
  });
  await toggle.click();
  const ranges = await track.locator("[data-interval-index]").evaluateAll(bars => bars.map(bar => bar.title));
  assert.ok(ranges.length > 0);
  const commandCount = await page.evaluate(() => window.commands.length);
  const analyzeDisabled = await analyze.isDisabled();
  await watchStableShell(page);
  await toggle.click();
  assert.equal(await toggle.getAttribute("aria-expanded"), "false");
  assert.equal(await trackArea.getAttribute("hidden"), "");
  assert.equal(await track.isVisible(), false);
  assert.equal(await analyze.isDisabled(), analyzeDisabled, "Full-video mode still allows analysis");
  await toggle.click();
  assert.equal(await toggle.getAttribute("aria-expanded"), "true");
  assert.equal(await track.isVisible(), true);
  assert.deepEqual(await track.locator("[data-interval-index]").evaluateAll(bars => bars.map(bar => bar.title)), ranges);
  assert.equal(await page.evaluate(() => window.commands.length), commandCount,
    "Switching modes does not send a command before execution");
  await assertStableShell(page, "Range editor toggle");
  await range.locator("[data-action=remove-interval]").click();
  assert.equal(await analyze.isEnabled(), true, "Removing the final range still allows analysis");
  assert.equal(await range.locator("[data-interval-message]").textContent(), "전체 영상 분석");
  await analyze.click();
  const emptyRun = await page.evaluate(() => window.commands.at(-1));
  assert.equal(emptyRun.full_video, true);
  assert.deepEqual(emptyRun.frame_ranges, []);
  await page.evaluate(() => {
    window.state = {...window.state, ack: window.commands.at(-1).id};
    window.controller.update(window.props());
  });
}

async function watchStableShell(page) {
  await page.evaluate(() => {
    const root = document.querySelector("#widget");
    const selectors = [".hmb-analysis", ".ha-header", ".ha-tabs", ".ha-content",
      ".ha-preview", "[data-guidance]", "[data-hmb-native-identity]", "[data-hmb-native-actions]"];
    const nodes = new Map(selectors.map(selector => [selector, root.querySelector(selector)]));
    const detached = new Set();
    const observe = records => {
      for (const record of records) {
        for (const removed of record.removedNodes) {
          for (const [selector, node] of nodes) {
            if (node && (removed === node || removed.contains(node))) detached.add(selector);
          }
        }
      }
    };
    const observer = new MutationObserver(observe);
    observer.observe(root, {subtree: true, childList: true});
    window.stableShell = {root, nodes, detached, observe, observer};
  });
}

async function assertStableShell(page, operation) {
  const changed = await page.evaluate(() => {
    const {root, nodes, detached, observe, observer} = window.stableShell;
    observe(observer.takeRecords());
    observer.disconnect();
    return [...nodes].filter(([selector, node]) =>
      node && (detached.has(selector) || root.querySelector(selector) !== node)).map(([selector]) => selector);
  });
  assert.deepEqual(changed, [], `${operation} keeps the existing widget shell attached`);
}

async function assertRevisionUpdates(page) {
  const metrics = await page.evaluate(() => {
    const image = document.querySelector(".ha-preview img");
    const editor = document.querySelector("[data-guidance]");
    editor.value = "Keep this draft"; editor.focus(); editor.setSelectionRange(2, 7);
    const create = document.createElement;
    let templates = 0, sent;
    document.createElement = function(name, ...args) {
      if (name === "template") templates++;
      return create.call(this, name, ...args);
    };
    const start = performance.now();
    try {
      for (let i = 0; i < 24; i++) {
        window.state = {...window.state, revision: window.state.revision + 1};
        const value = i < 12 ? window.state : JSON.stringify(window.state);
        window.controller.update({value, onChange: payload => {
          sent = {callback: i, revision: payload.__hmb_analysis_command.revision};
          window.commands.push(payload.__hmb_analysis_command);
        }});
      }
    } finally {
      delete document.createElement;
    }
    const elapsed = performance.now() - start;
    const preserved = document.querySelector(".ha-preview img") === image && image.naturalWidth === 1 &&
      document.activeElement === editor && editor.value === "Keep this draft" &&
      editor.selectionStart === 2 && editor.selectionEnd === 7;
    editor.value = "";
    const refresh = document.querySelector("[data-action=refresh]");
    window.controller.update({value: {...window.state, revision: window.state.revision - 1, error: "오래된 오류"}});
    refresh.click();
    return {templates, elapsed, preserved, sent, revision: window.state.revision};
  });
  console.log("Analysis Agent 24 revision-only updates", metrics);
  assert.equal(metrics.templates, 0, "A revision-only update avoids building a new template");
  assert.equal(metrics.preserved, true);
  assert.deepEqual(metrics.sent, {callback:23, revision:metrics.revision});
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1};
    window.controller.update(window.props());
  });
  const refresh = page.locator("[data-action=refresh]");
  assert.equal(await refresh.isDisabled(), true, "A revision without an acknowledgement leaves the request pending");
  await page.evaluate(() => {
    window.state = {...window.state, ack: window.commands.at(-1).id, error: "샷 확인 실패"};
    window.controller.update(window.props());
  });
  assert.equal(await refresh.isEnabled(), true);
  assert.equal(await page.locator(".ha-status").textContent(), "샷 확인 실패");
  await page.evaluate(() => {
    window.state.revision++;
    window.state.error = "";
    window.state.shot_edit_locks.push({channel_uuid:window.state.channel_uuid, shot_uuid:window.state.shot_uuid});
    window.controller.update(window.props());
  });
  assert.equal(await page.locator("[data-guidance]").isDisabled(), true, "An in-place lock update must repaint");
  await page.evaluate(() => {
    window.state.shot_edit_locks.pop();
    window.controller.update(window.props());
  });
  assert.equal(await page.locator("[data-guidance]").isEnabled(), true);
}

async function assertMutableSourceChange(page) {
  const result = await page.evaluate(async () => {
    const editor = document.querySelector("[data-result-text]");
    const count = window.commands.length;
    editor.value = "Draft for source A";
    editor.dispatchEvent(new Event("input", {bubbles:true}));
    window.state.revision++;
    window.controller.update(window.props());
    const sameSource = editor.value;
    editor.dispatchEvent(new Event("change", {bubbles:true}));
    // The host can recycle both the outer object and its nested slot and source.
    window.state.revision++;
    window.state.slot.source_id = window.state.source.source_id = "audio:replacement";
    window.state.result_text = "Saved result for source B";
    window.controller.update(window.props());
    await new Promise(resolve => setTimeout(resolve, 0));
    return {sameSource, replacement:document.querySelector("[data-result-text]").value,
      commands:window.commands.length - count};
  });
  assert.deepEqual(result, {sameSource:"Draft for source A", replacement:"Saved result for source B", commands:0},
    "A draft survives a revision, but must never follow an in-place source replacement");
}

async function assertExplicitSend(page) {
  const send = page.locator("[data-action=send]");
  const update = patch => page.evaluate(patch => {
    window.state = {...window.state, ...patch, revision: window.state.revision + 1};
    window.controller.update(window.props());
  }, patch);
  const commands = () => page.evaluate(() => window.commands);
  assert.ok(await send.isDisabled(), "No analysis result to send");
  assert.ok((await commands()).every(c => c.action !== "send"), "Analysis and preview edits never send automatically");
  for (const role of ["before", "after"]) {
    const prompt = role === "before";
    const cache_key = (prompt ? "b" : "a").repeat(64);
    const slot = {...state.slot, categories:["effect_timing"], results_only:true,
      fields:{PRESERVED_TEXT:"Saved text"}, result:{...state.slot.result, cache_key}};
    const previous = (await commands()).length;
    await update({...state, role, slot, status:"", error:"", shot_edit_locks:[], available_roles:["before","after"]});
    assert.ok(await send.isEnabled());
    const status = page.locator(".ha-status");
    const flagged = state.shots.map((row, i) => ({...row, needs_resend:i === 0}));
    await update({shots:flagged, slot:{...slot, needs_resend:true, analysis_pending:true, result:{}}});
    assert.ok(await send.isDisabled());
    assert.match(await status.textContent(), /다시 분석/);
    assert.match(await page.locator("[data-shot=shot-1]").textContent(), /재전송 필요/);
    assert.doesNotMatch(await page.locator("[data-shot=shot-2]").textContent(), /재전송 필요/);
    await update({slot:{...slot, needs_resend:true}});
    assert.ok(await send.isEnabled());
    assert.match(await status.textContent(), prompt ? /Prompt에 다시/ : /Agent에 다시/);
    if (prompt) {
      for (const message of ["Prompt에 일부 항목만 반영됐습니다.", "이 버전은 Prompt 수신 확인을 지원하지 않습니다."]) {
        await update({slot:{...slot, prompt_feedback:message}, shots:state.shots});
        assert.equal(await status.textContent(), message);
        assert.equal(await status.getAttribute("data-error"), "true");
        assert.ok(await send.isEnabled());
      }
    }
    await update({slot, shots:state.shots});
    assert.equal((await commands()).length, previous);
    if (!prompt) assert.equal(await page.locator(".ha-overview,.ha-field-tabs").count(), 0);
    assert.equal(await send.textContent(), prompt ? "Fromft 보내기" : "Agent 보내기");
    assert.equal(await page.locator("[data-action=analyze]").textContent(), prompt ? "Prompt 재분석" : "Agent 재분석");
    for (const width of [800, 640, 430, 300]) {
      await page.locator("#widget").evaluate((e,width) => {e.style.width=width+"px";},width);
      const fits = await send.evaluate(button => {
        const left=button.getBoundingClientRect(), right=button.nextElementSibling.getBoundingClientRect();
        const row=button.parentElement.getBoundingClientRect();
        return button.nextElementSibling.matches("[data-action=analyze]") && left.left>=row.left-1 &&
          left.right < right.left && right.right<=row.right+1 && Math.abs(left.y-right.y)<1 &&
          Math.abs(left.height-right.height)<1 && button.scrollWidth<=button.clientWidth+1;
      });
      assert.ok(fits, `Send fits to the left of reanalysis at ${width}px`);
    }
    await page.locator("#widget").evaluate(e => {e.style.width="640px";});
    for (const patch of [{busy:true}, {running:true}, {role_conflict:true}, {slot:{...slot, result:{}}},
      {source:{...state.source,source_id:"other"}}, {shot_edit_locks:[{channel_uuid:"channel",shot_uuid:"shot-1"}]}]) {
      await update(patch);
      assert.ok(await send.isDisabled());
      await update({slot, source:state.source, busy:false, running:false, role_conflict:false, shot_edit_locks:[]});
    }
    // An incoming shot must not inherit a press that began over another result.
    await send.hover();
    await page.mouse.down();
    await update({shot_uuid:"shot-2"});
    await page.mouse.up();
    assert.equal((await commands()).length,previous);
    await update({shot_uuid:"shot-1"});
    const editor = page.locator(prompt ? "[data-field-text]" : "[data-result-text]");
    if (prompt) await page.locator("[data-field-tab=PRESERVED_TEXT]").click();
    const text = prompt ? "\nKeep this exact!" : "Reviewed Agent result";
    await editor.fill(text);
    const revision = await page.evaluate(()=>window.state.revision);
    await send.click({delay:100});
    assert.ok(await send.isDisabled());
    assert.equal((await commands()).length,previous+1,"A press with unsaved text emits one atomic send");
    const last = (await commands()).at(-1);
    assert.deepEqual({...last,id:"fixture"},{id:"fixture",action:"send",role,cache_key,revision,
      shot_uuid:"shot-1",channel_uuid:"channel",source_id:"video:example",categories:["effect_timing"],
      ...(prompt ? {field:"PRESERVED_TEXT",text} : {results_only:true,result_text:text,result_text_categories:["effect_timing"]})});
    await update({ack:last.id,error:"ANALYSIS_REQUEST_INVALID"});
    assert.equal(await editor.inputValue(),text,"Rejecting a send keeps the active draft");
    await send.click();
    const retry=(await commands()).at(-1);
    assert.equal(retry.action,"send");
    assert.equal(prompt ? retry.text : retry.result_text,text);
    await update({ack:retry.id,error:"",slot:{...slot,sent:true,fields:{PRESERVED_TEXT:text}},result_text:text});
    assert.ok(await send.isEnabled());
    assert.match(await page.locator(".ha-status").textContent(),/전송 완료/);
    await send.click();
    const repeat=(await commands()).at(-1);
    assert.equal(repeat.action,"send");
    assert.ok(!("prompt_profile" in repeat));
    assert.ok(!("result_text" in repeat || "text" in repeat || "confirmed_paid" in repeat));
    await update({ack:repeat.id});
    assert.equal((await commands()).length,previous+3);
    await editor.fill("Superseded draft");
    await update({slot:{...slot,fields:{PRESERVED_TEXT:text},result:{...slot.result,cache_key:"c".repeat(64)}}});
    assert.equal(await editor.inputValue(),text,"A new result on the same source replaces the previous draft");
    await send.click();
    const fresh=(await commands()).at(-1);
    assert.equal(fresh.cache_key,"c".repeat(64));
    assert.ok(!("result_text" in fresh || "text" in fresh));
    await update({ack:fresh.id});
  }
}

async function assertPromptProfiles(page) {
  // Compare the rendered Prompt fields, including the separate VFX section,
  // instead of keeping another copy of the labels and help text in this test.
  const catalogs = await page.evaluate(async source => {
    const url = URL.createObjectURL(new Blob([source, "\nexport {render};"], {type: "text/javascript"}));
    try {
      const prompt = await import(url);
      const channel = "11111111-1111-4111-8111-111111111111";
      const shot = {channel_uuid: channel, shot_uuid: "22222222-2222-4222-8222-222222222222", number: 1, name: "Test"};
      return ["default", "superwings12"].map(project_id => {
        const value = prompt.normalizeState({shot, multi_shot_enabled: true,
          image_asset: {enabled: true, project_id, shot_catalog: [shot], shot_catalog_routing: {
            channel_uuid: channel, publisher_instance_uuid: channel, generation: 1, metadata_sha256: "a".repeat(64),
          }}});
        const template = document.createElement("template");
        template.innerHTML = prompt.render(value, false);
        return [...template.content.querySelectorAll("textarea[data-text-key]")].map(editor => ({
          key: editor.dataset.textKey, name: editor.getAttribute("aria-label"), help: editor.placeholder, limit: editor.maxLength,
        }));
      });
    } finally {
      URL.revokeObjectURL(url);
    }
  }, widgetSource("HMBPromptLibraryScopedBindingWidget.js"));
  const [ordinary, superWings] = catalogs;
  assert.equal(ordinary.length, 5);
  assert.deepEqual(superWings.map(row => row.key), ordinary.map(row => row.key));
  assert.notDeepEqual(superWings, ordinary, "The verified Super Wings fixture must engage project-specific Prompt help");
  const update = patch => page.evaluate(patch => {
    window.state = {...window.state, ...patch, revision: window.state.revision + 1};
    window.controller.update(window.props());
  }, patch);
  const fixture = (prompt_profile, fields) => ({
    ...state.slot, prompt_profile, category_fields: {camera: "SCENE_CONTEXT", effect_shape: "VIDEO_VFX"},
    result: {...state.slot.result, cache_key: "f".repeat(64)},
    fields: Object.fromEntries(fields.map(({key}) => [key, prompt_profile + " " + key])),
  });
  const ordinarySlot = fixture("default", ordinary);
  const swSlot = fixture("superwings12", superWings);
  const tabs = page.locator(".ha-field-tabs [data-field-tab]");
  const overview = page.getByRole("tab", {name:"전체", exact:true});
  const panel = page.getByRole("tabpanel", {name:"전체", exact:true});
  const tabLabels = catalog => ["전체", ...catalog.map(item => item.name)];
  const send = page.locator("[data-action=send]");
  const verify = async (catalog, slot) => {
    assert.deepEqual(await tabs.allTextContents(), tabLabels(catalog));
    await overview.click();
    assert.deepEqual(await panel.locator("section b").allTextContents(), catalog.map(item => item.name));
    assert.deepEqual(await panel.locator("section div").allTextContents(), catalog.map(item => slot.fields[item.key]));
    assert.equal(await page.locator("[data-field-text]").count(),0);
    for (const {key, name, help, limit} of catalog) {
      const tab = page.getByRole("tab", {name, exact: true});
      await tab.click();
      assert.equal(await tab.getAttribute("data-field-tab"), key);
      assert.equal(await tab.getAttribute("title"), help || name);
      assert.equal(await page.locator(".ha-field-editor b").textContent(), name);
      const editor = page.getByRole("textbox", {name, exact: true});
      assert.equal(await editor.getAttribute("placeholder"), help);
      assert.equal(await editor.getAttribute("aria-description"), help);
      assert.equal(await editor.getAttribute("maxlength"), String(limit));
      assert.equal(await editor.inputValue(), slot.fields[key]);
    }
    for (const [key, field] of Object.entries(slot.category_fields)) {
      const hint = "Prompt → " + catalog.find(item => item.key === field).name;
      const category = page.locator(`[data-category="${key}"]`);
      assert.ok((await category.getAttribute("aria-description")).startsWith(hint));
      assert.ok((await category.locator("..").getAttribute("title")).startsWith(hint));
    }
  };
  await update({...state, role:"before", slot:ordinarySlot,
    display_pages:{"shot-2":{slot:swSlot, source:state.source, categories:state.categories}}});
  assert.equal(await overview.getAttribute("aria-selected"),"true");
  await verify(ordinary, ordinarySlot);
  await overview.click();
  await page.locator('[data-shot="shot-2"]').click();
  const selection = await page.evaluate(() => window.commands.at(-1));
  assert.equal(selection.action, "select_shot");
  assert.deepEqual(await tabs.allTextContents(), tabLabels(superWings), "Cached Shot uses its own field profile");
  assert.deepEqual(await panel.locator("section b").allTextContents(), superWings.map(item => item.name));
  assert.ok(await send.isDisabled());
  await update({ack:selection.id, shot_uuid:"shot-2", slot:swSlot});
  await verify(superWings, swSlot);
  const edited = "\n<mark>VFX & literal text</mark>\n".repeat(60);
  await page.locator("[data-field-text=VIDEO_VFX]").fill(edited);
  await overview.click({delay:100});
  const saved = await page.evaluate(() => window.commands.at(-1));
  assert.deepEqual([saved.action, saved.field, saved.text],["set_field", "VIDEO_VFX", edited]);
  await update({ack:saved.id,slot:{...swSlot,fields:{...swSlot.fields, VIDEO_VFX:edited}}});
  await panel.waitFor();
  assert.equal(await panel.locator("section div").last().textContent(), edited);
  assert.equal(await panel.locator("mark,textarea").count(),0);
  assert.ok(await panel.evaluate(el => {
    el.scrollTop = el.scrollHeight;
    return el.scrollTop > 0 && getComputedStyle(el).userSelect === "text" && !el.isContentEditable;
  }),"A long overview scrolls internally and stays selectable and read-only");
  await send.click();
  const command = await page.evaluate(() => window.commands.at(-1));
  assert.equal(command.action, "send");
  assert.ok(!("field" in command || "text" in command), "The overview never sends a synthetic Prompt field");
  assert.ok(!("prompt_profile" in command), "Project-specific display wording never changes the delivery contract");
  assert.equal(command.shot_uuid, "shot-2");
  await update({ack:command.id});
  await send.hover();
  await page.mouse.down();
  await update({slot:ordinarySlot});
  await page.mouse.up();
  assert.equal(await page.evaluate(() => window.commands.at(-1).id), command.id, "A profile change cancels a press in progress");
  assert.deepEqual(await tabs.allTextContents(), tabLabels(ordinary));
}

let browser;
try {
  browser = await playwright.chromium.launch({executablePath, headless: true});
  const page = await browser.newPage({viewport: {width: 720, height: 720}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
  await page.goto(`http://127.0.0.1:${server.address().port}`);
  await page.waitForFunction(() => window.ready, null, {timeout:5000})
    .catch(error => { throw new Error(errors.join("\n") || error.message); });
  assert.equal(await page.evaluate(()=>window.commands.length),0,"Mounting with an empty shot must not emit edits");
  await checkPostWidgetStartup(page, "HMB_ANALYSIS_UI_STATE");
  await page.evaluate(() => {
    const shell = document.createElement("section");
    shell.className = "react-flow__node";
    document.body.prepend(shell);
    const file = document.createElement("button");
    file.dataset.parameterName = "HMB_ANALYSIS_FILE";
    shell.append(document.querySelector("#widget"), file);
    window.state = {...window.state, shot_edit_locks: [{channel_uuid: "channel", shot_uuid: "shot-1"}]};
    window.controller.update(window.props());
  });
  assert.match(await page.locator('[data-shot="shot-1"]').innerText(), /로동중\.\.\. 수정불가/);
  await page.evaluate(() => {
    window.state = {...window.state, shots:window.state.shots.map((shot,i) => i ? shot : {...shot,applied:true})};
    window.controller.update(window.props());
  });
  const numberBadge = page.locator('[data-shot="shot-1"] > [data-hmb-shot-check]');
  assert.equal(await numberBadge.getAttribute("data-hmb-shot-check"), "true");
  assert.equal(await numberBadge.evaluate(el => getComputedStyle(el,"::before").content), '"✓"');
  assert.equal(await page.locator("[data-guidance]").isDisabled(), true);
  assert.equal(await page.locator("[data-parameter-name]").evaluate(el => getComputedStyle(el).pointerEvents), "none");
  assert.equal(await page.locator('[data-shot="shot-2"]').isEnabled(), true);
  await page.evaluate(() => {
    window.state = {...window.state, shot_uuid: "shot-2"};
    window.controller.update(window.props());
  });
  assert.equal(await page.locator("[data-guidance]").isEnabled(), true);
  assert.equal(await page.locator("[data-parameter-name]").evaluate(el => getComputedStyle(el).pointerEvents), "auto");
  assert.equal(await page.locator('[data-shot="shot-1"]').getAttribute("data-locked-shot"), "true");
  await page.evaluate(() => {
    window.state = {...window.state, shot_uuid: "shot-1", shot_edit_locks: []};
    window.controller.update(window.props());
  });
  assert.match(await page.locator('[data-shot="shot-1"]').innerText(), /완료/);
  assert.equal(await numberBadge.textContent(), "01");
  await page.evaluate(() => {
    window.state = {...window.state, shots:window.state.shots.map((shot,i) => i ? shot : {...shot,applied:false})};
    window.controller.update(window.props());
  });
  assert.equal(await numberBadge.getAttribute("data-hmb-shot-check"), "false");
  assert.equal(await page.locator("[data-guidance]").isEnabled(), true);
  const modelPicker = page.locator("[data-model]");
  const modelLabels = ["Gemini 4 Carbon", "Gemini 4 Argon", "Gemini 4 Neon", "Gemini 4 Hydrogen"];
  assert.deepEqual(await modelPicker.locator("option").allTextContents(), ["None", ...modelLabels]);
  assert.equal(await modelPicker.inputValue(), "gemini-4-carbon", "A new slot starts on Carbon");
  for (const model of ["gemini-4-hydrogen", "", "gemini-4-carbon"]) {
    await page.evaluate(model => {
      window.state = {...window.state, slot:{...window.state.slot, model}};
      window.controller.update(window.props());
    }, model);
    assert.equal(await modelPicker.inputValue(), model, "Honor a saved analysis model or explicit Agent follower");
  }
  await modelPicker.selectOption("gemini-4-argon");
  await page.evaluate(() => {
    window.state = {...window.state, default_model: "Claude Sonnet 5.5"};
    window.controller.update(window.props());
  });
  assert.deepEqual(await modelPicker.locator("option").allTextContents(), ["Claude Sonnet 5.5", ...modelLabels]);
  assert.equal(await modelPicker.inputValue(), "gemini-4-argon");
  for (const [model, defaultModel] of [["gemini-4-neon", "Default Neon check"], ["gemini-4-hydrogen", "Claude Sonnet 5.5"]]) {
    await modelPicker.selectOption(model);
    await page.evaluate(label => {
      window.state = {...window.state, default_model: label};
      window.controller.update(window.props());
    }, defaultModel);
    assert.equal(await modelPicker.inputValue(), model, "A default-model update preserves the explicit Gemini choice");
  }
  await modelPicker.selectOption("");
  assert.equal(await page.getByRole("tab").count(), 5);
  assert.equal(await page.getByRole("tab", {name: /01 Shot 1/}).getAttribute("aria-selected"), "true");
  await page.setViewportSize({width: 830, height: 1070});
  await page.locator("#widget").evaluate(element => { element.style.width = "800px"; element.style.height = "1050px"; });
  await assertSourceRow(page);
  assert.equal(await page.locator("[data-category=camera]").isDisabled(), true);
  assert.equal(await page.locator("[data-category=camera]").locator("..").getAttribute("title"), "이 항목의 분석 결과가 없습니다.");
  assert.equal(await page.locator(".ha-model-route").evaluate(el => {
    const center = node => {
      const box = node.getBoundingClientRect();
      return box.top + box.height / 2;
    };
    return Math.abs(center(el.querySelector("[data-model]")) - center(el.querySelector("[data-results-only]"))) <= 2;
  }), true, "Delivery targets share the model row at normal width");
  assert.equal(await page.locator(".ha-content").evaluate(el => el.scrollWidth === el.clientWidth), true,
    "Screenshot-sized panel has no horizontal spill");
  await assertWorkspaceLayout(page);
  assert.ok(await page.locator(".ha-result-text").evaluate(el => el.getBoundingClientRect().height) >= 104,
    "Result editor remains usable below the interval selector");
  const rangeTrack = page.locator("[data-interval-track]");
  assert.equal(await rangeTrack.count(), 1);
  assert.equal(await rangeTrack.getAttribute("data-interval-max"), "239");
  assert.equal(await page.locator("[data-start],[data-end]").count(), 0, "Video has no seconds inputs");
  await assertRangeEditorToggle(page);
  await watchStableShell(page);
  await rangeTrack.focus();
  await rangeTrack.press("ArrowRight");
  assert.equal(await page.locator('[data-interval-index="0"]').getAttribute("title"), "1–96프레임");
  await rangeTrack.press("ArrowLeft");
  assert.equal(await page.locator('[data-interval-index="0"]').getAttribute("title"), "0–95프레임");
  await assertStableShell(page, "Interval selection");
  await assertCategoryRow(page,
    ["카메라", "동작", "컷 타이밍", "이펙트 형태", "이펙트 타이밍"]);
  const effectTiming = page.locator("[data-category=effect_timing]");
  const categoryFill = input => input.evaluate(element => getComputedStyle(element.parentElement).backgroundColor);
  const uncheckedFill = await categoryFill(effectTiming);
  assert.equal(await page.locator(".ha-result script").count(), 0);
  assert.equal(await page.locator(".ha-preview video").count(), 0);
  assert.equal(await page.locator("[data-action=apply],[data-action=unapply]").count(), 0);
  const analyze = page.locator("[data-action=analyze]");
  assert.equal(await analyze.textContent(), "Agent 실행");
  assert.equal(await analyze.evaluate(button => getComputedStyle(button).fontSize), "18px");
  assert.equal(await analyze.evaluate(button => button.getBoundingClientRect().height), 42);
  await effectTiming.check();
  let delivery = await page.evaluate(() => window.commands.at(-1));
  assert.deepEqual({...delivery, id: "fixture"}, {id: "fixture", action: "delivery", channel_uuid: "channel",
    shot_uuid: "shot-1", revision: 3, categories: ["effect_timing"], results_only: false});
  await page.evaluate(() => {
    window.state = {...window.state, revision: 4, ack: window.commands.at(-1).id,
      slot: {...window.state.slot, categories: ["effect_timing"]}};
    window.controller.update(window.props());
  });
  assert.notEqual(await categoryFill(effectTiming), uncheckedFill, "An enabled category has a distinct fill");
  assert.equal(await page.locator("[data-results-only]").isChecked(), false);
  await page.evaluate(() => { window.routeContentNode = document.querySelector(".ha-content"); });
  await page.locator("[data-results-only]").check();
  assert.equal((await page.evaluate(() => window.commands.at(-1))).results_only, true);
  await page.evaluate(() => window.controller.update({value: {__hmb_analysis_command: window.commands.at(-1)}, onChange: window.props().onChange}));
  assert.equal(await page.locator(".ha-content").count(), 1, "Raw command echo does not replace the widget");
  await page.evaluate(() => {
    window.state = {...window.state, revision: 5, ack: window.commands.at(-1).id,
      slot: {...window.state.slot, results_only: true}};
    window.controller.update(window.props());
  });
  assert.equal(await page.evaluate(() => document.querySelector(".ha-content") === window.routeContentNode), true,
    "Results-only acknowledgement patches the current panel in place");
  await page.locator("[data-results-only]").uncheck();
  await page.evaluate(() => {
    window.state = {...window.state, revision: 6, ack: window.commands.at(-1).id,
      slot: {...window.state.slot, results_only: false}};
    window.controller.update(window.props());
  });
  await page.locator("[data-results-only]").check();
  delivery = await page.evaluate(() => window.commands.at(-1));
  assert.deepEqual({...delivery, id: "fixture"}, {id: "fixture", action: "delivery", channel_uuid: "channel",
    shot_uuid: "shot-1", revision: 6, categories: ["effect_timing"], results_only: true});
  assert.equal(await page.locator("[data-action=analyze]").isDisabled(), true);
  await page.evaluate(() => {
    window.state = {...window.state, revision: 7, ack: window.commands.at(-1).id,
      slot: {...window.state.slot, results_only: true}};
    window.controller.update(window.props());
  });
  const resultEditor = page.locator("[data-result-text]");
  assert.equal(await resultEditor.inputValue(), "Generated observation");
  await resultEditor.fill("Edited result for this Shot");
  await page.locator("[data-guidance]").click();
  await page.waitForFunction(() => window.commands.at(-1)?.result_text === "Edited result for this Shot");
  const textDelivery = await page.evaluate(() => window.commands.at(-1));
  assert.equal(textDelivery.action, "delivery");
  assert.equal(textDelivery.result_text, "Edited result for this Shot");
  assert.deepEqual(textDelivery.result_text_categories, ["effect_timing"]);
  await page.evaluate(() => {
    window.state = {...window.state, revision: 8, ack: window.commands.at(-1).id,
      result_text: "Edited result for this Shot"};
    window.controller.update(window.props());
  });
  await resultEditor.fill("Edited while changing route");
  await page.locator("[data-category=effect_shape]").check();
  const combinedDelivery = await page.evaluate(() => window.commands.at(-1));
  assert.equal(combinedDelivery.action, "delivery", "Click after text blur is not dropped");
  assert.deepEqual(combinedDelivery.categories, ["effect_shape", "effect_timing"]);
  assert.equal(combinedDelivery.result_text, "Edited while changing route", "Text draft accompanies route change");
  assert.deepEqual(combinedDelivery.result_text_categories, ["effect_timing"],
    "Text edit remains scoped to the prior category selection");
  await page.evaluate(() => {
    window.state = {...window.state, revision: 9, ack: window.commands.at(-1).id,
      result_text: "Edited while changing route",
      slot: {...window.state.slot, categories: ["effect_shape", "effect_timing"],
        result: {...window.state.slot.result, cache_key: "a".repeat(64)}}};
    window.controller.update(window.props());
  });
  await page.locator("[data-guidance]").fill("Look at the effect shape");
  await modelPicker.selectOption("gemini-4-neon");
  assert.equal(await analyze.textContent(), "Agent 재분석");
  await page.locator("[data-action=analyze]").click();
  const run = await page.evaluate(() => window.commands.at(-1));
  assert.equal(run.action, "analyze");
  assert.equal(run.model, "gemini-4-neon");
  assert.equal(run.confirmed_paid, true);
  assert.equal(run.reanalyze, true);
  assert.equal(run.guidance, "Look at the effect shape");
  assert.deepEqual(run.frame_ranges, [{start: 0, end: 95}]);
  assert.equal(run.full_video, false);
  assert.equal("start" in run || "end" in run, false);
  assert.equal(run.revision, 9);
  await page.evaluate(() => {
    window.state = {...window.state, revision: 10, ack: window.commands.at(-1).id};
    window.controller.update(window.props());
  });
  await resultEditor.fill("Save draft before switching shots");
  await page.getByRole("tab", {name: /05 Shot 5/}).click();
  assert.equal((await page.evaluate(() => window.commands.at(-1))).result_text,
    "Save draft before switching shots", "Leaving the Shot saves the active edit first");
  const beforeErrorCount = await page.evaluate(() => window.commands.length);
  await page.evaluate(() => {
    window.state = {...window.state, revision: 11, ack: window.commands.at(-1).id,
      error: "ANALYSIS_REQUEST_INVALID", status: "Unable to save result text"};
    window.controller.update(window.props());
  });
  assert.equal(await page.evaluate(() => window.commands.length), beforeErrorCount,
    "Failed delivery must not advance to the queued Shot");
  assert.equal(await resultEditor.inputValue(), "Save draft before switching shots",
    "Failed delivery retains the edit draft");
  await page.locator("[data-guidance]").fill("Unsubmitted guidance for Shot 1");
  await modelPicker.selectOption("gemini-4-argon");
  await watchStableShell(page);
  await page.getByRole("tab", {name: /05 Shot 5/}).click();
  assert.equal((await page.evaluate(() => window.commands.at(-1))).action, "delivery");
  await page.evaluate(() => {
    window.state = {...window.state, revision: 12, ack: window.commands.at(-1).id,
      error: "", status: "", result_text: "Save draft before switching shots"};
    window.controller.update(window.props());
  });
  await page.waitForFunction(() => window.commands.at(-1)?.action === "select_shot" && window.commands.at(-1)?.shot_uuid === "shot-5");
  const analysisCases = [
    {kind: "image", categories: {
      composition: "구도·프레이밍", lighting_reference: "라이팅 참고", color_look: "컬러 룩",
      character_pose: "캐릭터 포즈", appearance: "캐릭터·소품 외형",
    }},
    {kind: "audio", categories: {
      audio_content: "대사·발음", audio_delivery: "말투·감정", audio_rhythm: "리듬·강약",
      audio_effects: "효과음·환경음", audio_timing: "시작·종료 타이밍",
    }},
  ];
  for (const {kind, categories} of analysisCases) {
    await page.evaluate(({kind, keys}) => {
      window.state = {...window.state, shot_uuid: "shot-5", revision: window.state.revision + 1,
        ack: window.commands.at(-1).id, categories: keys, source: {kind, source_id: `${kind}:example`},
        slot: {kind, origin: "prompt", source_id: `${kind}:example`, categories: [],
          result: {cache_hit: true, observations: Object.fromEntries(keys.map(key => [key, [{observation: key}]]))}}};
      window.controller.update(window.props());
    }, {kind, keys: Object.keys(categories)});
    if (kind === "image") {
      await assertStableShell(page, "Shot click, queued save and acknowledgement");
      assert.equal(await page.locator("[data-guidance]").inputValue(), "", "Guidance does not leak into another Shot");
      assert.equal(await modelPicker.inputValue(), "gemini-4-carbon", "A fresh Shot uses Carbon without another Shot's model draft");
    }
    await assertCategoryRow(page, Object.values(categories));
    for (const category of Object.keys(categories)) {
      assert.equal(await page.locator("[data-category]:checked").count(), 0);
      await page.locator(`[data-category="${category}"]`).check();
      const selected = await page.evaluate(() => window.commands.at(-1));
      assert.equal(selected.shot_uuid, "shot-5");
      assert.equal(selected.action, "delivery");
      assert.deepEqual(selected.categories, [category]);
      assert.equal(selected.results_only, false);
      await page.evaluate(() => {
        window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id,
          slot: {...window.state.slot, categories: window.commands.at(-1).categories}};
        window.controller.update(window.props());
      });
      await page.locator(`[data-category="${category}"]`).uncheck();
      assert.deepEqual((await page.evaluate(() => window.commands.at(-1))).categories, [],
        "No checked categories requests all available results");
      await page.evaluate(() => {
        window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id,
          slot: {...window.state.slot, categories: []}};
        window.controller.update(window.props());
      });
    }
  }
  await assertMutableSourceChange(page);
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1, categories: [],
      source: {kind: "image", source_id: "image:original", name: "Original image", preview_url: "/not-selected.png"},
      slot: {kind: "image", origin: "prompt", source_id: "image:original", categories: [], preview_url: "/fixture.png"}};
    window.controller.update(window.props());
  });
  await page.waitForFunction(() => document.querySelector(".ha-preview img")?.naturalWidth === 1);
  assert.equal(await page.locator(".ha-preview img").getAttribute("src"), "/fixture.png");
  await assertRevisionUpdates(page);
  assert.equal(await page.locator(".ha-interval-header").getByText("분석 프레임 구간", {exact: true}).isVisible(), true,
    "Agent keeps the frame header even for an image");
  assert.equal(await page.locator("[data-action=toggle-range]").isDisabled(), true);
  assert.equal(await page.locator("[data-interval-track]").count(), 0);
  assert.equal(await page.locator("[data-results-only]").isEnabled(), true);
  assert.equal(await page.locator("[data-analysis-result-hint]").textContent(),
    "분석이 완료되면 결과가 있는 항목을 선택할 수 있습니다.");
  assert.equal(await page.locator("[data-agent],[data-original],[data-generator]").count(), 0);
  await page.locator("[data-results-only]").check();
  assert.equal((await page.evaluate(() => window.commands.at(-1))).results_only, true);
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id,
      slot: {...window.state.slot, results_only: true}};
    window.controller.update(window.props());
  });
  await page.locator("[data-results-only]").uncheck();
  const paidCount = await page.evaluate(() => window.commands.filter(command => command.action === "analyze").length);
  const original = await page.evaluate(() => window.commands.at(-1));
  assert.deepEqual({...original, id: "fixture", revision: "fixture"}, {id: "fixture", revision: "fixture", action: "delivery",
    channel_uuid: "channel", shot_uuid: "shot-5", categories: [], results_only: false});
  assert.equal(await page.evaluate(() => window.commands.filter(command => command.action === "analyze").length), paidCount);
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id,
      slot: {...window.state.slot, preview_url: "/unplayable-preview.png"}};
    window.controller.update(window.props());
  });
  await page.locator(".ha-preview").getByText("Original image · 미리보기를 열 수 없습니다.").waitFor();
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1,
      source: {...window.state.source, preview_url: ""},
      slot: {...window.state.slot, preview_url: "/\t/example.invalid/fake-preview.png"}};
    window.controller.update(window.props());
  });
  assert.equal(await page.locator(".ha-preview img").count(), 0, "Control characters cannot turn a relative URL into a remote request");
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1,
      source: {}, slot: {kind: "image", origin: "", categories: [], results_only: false},
      result_text: ""};
    window.controller.update(window.props());
  });
  const excludeGeneratorSourceLabel = "Generator에서 분석 원본 제외";
  const excludeGeneratorSource = page.getByRole("checkbox", {name: excludeGeneratorSourceLabel, exact: true});
  assert.equal(await excludeGeneratorSource.isEnabled(), true,
    "Per-Shot results-only policy can be set before choosing a source");
  assert.equal(await page.locator(".ha-results-toggle-ui b").textContent(), excludeGeneratorSourceLabel);
  assert.equal(await page.locator(".ha-results-toggle-ui em").textContent(), "OFF");
  await excludeGeneratorSource.check();
  assert.equal((await page.evaluate(() => window.commands.at(-1))).results_only, true);
  assert.equal(await page.locator(".ha-results-toggle-ui em").textContent(), "ON");
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id,
      source: {kind: "video", source_id: "trimmed", name: "trimmed.mov", frame_count: 120, frame_rate: 24},
      slot: {kind: "video", origin: "prompt", source_id: "trimmed", frame_ranges: [{start: 10, end: 30}],
        categories: [], results_only: true}, result_text: ""};
    window.controller.update(window.props());
  });
  assert.equal(await page.locator("[data-interval-track]").getAttribute("data-interval-min"), "0");
  assert.equal(await page.locator("[data-interval-track]").getAttribute("data-interval-max"), "119");
  await page.locator("[data-action=toggle-range]").click();
  const trimmedTrack = await page.locator("[data-interval-track]").boundingBox();
  const trimEnd = await page.locator('[data-interval-handle="end"]').boundingBox();
  await page.mouse.move(trimEnd.x + trimEnd.width / 2, trimEnd.y + trimEnd.height / 2);
  await page.mouse.down();
  await page.mouse.move(trimmedTrack.x + trimmedTrack.width + 100, trimEnd.y + trimEnd.height / 2, {steps: 4});
  await page.mouse.up();
  assert.equal(await page.locator('[data-interval-index="0"]').getAttribute("title"), "10–119프레임", "Video end bounds the drag");
  const farTrack = await page.locator("[data-interval-track]").boundingBox();
  await page.mouse.move(farTrack.x + farTrack.width * .02, farTrack.y + farTrack.height / 2);
  await page.mouse.down();
  await page.mouse.move(farTrack.x + farTrack.width * .06, farTrack.y + farTrack.height / 2, {steps: 4});
  await page.mouse.up();
  assert.equal(await page.locator("[data-interval-index]").count(), 2, "Disjoint video ranges remain separate");
  await page.locator("[data-results-only]").uncheck();
  assert.equal(await page.locator("[data-interval-index]").count(), 2, "Unsubmitted ranges survive routing refresh");
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id,
      slot: {...window.state.slot, results_only: false}};
    window.controller.update(window.props());
  });
  assert.equal(await page.locator("[data-interval-index]").count(), 2, "Unsubmitted ranges survive routing acknowledgement");
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1,
      source: {kind: "audio", source_id: "trimmed-audio", name: "trimmed.wav", start_seconds: 2, end_seconds: 8, duration_seconds: 20},
      slot: {kind: "audio", origin: "prompt", source_id: "trimmed-audio", time_ranges: [{start: 2, end: 4}],
        categories: [], results_only: false}};
    window.controller.update(window.props());
  });
  assert.equal(await page.locator("[data-interval-track]").getAttribute("data-interval-min"), "2");
  assert.equal(await page.locator("[data-interval-track]").getAttribute("data-interval-max"), "8");
  assert.equal(await page.locator("[data-start],[data-end]").count(), 0, "Audio also has no seconds input fields");
  const audioTrack = await page.locator("[data-interval-track]").boundingBox();
  await page.mouse.move(audioTrack.x + audioTrack.width * .55, audioTrack.y + audioTrack.height / 2);
  await page.mouse.down();
  await page.mouse.move(audioTrack.x + audioTrack.width * .7, audioTrack.y + audioTrack.height / 2, {steps: 4});
  await page.mouse.up();
  assert.equal(await page.locator("[data-interval-index]").count(), 2, "Disjoint audio intervals remain separate");
  await modelPicker.selectOption("gemini-4-hydrogen");
  await page.locator("[data-action=analyze]").click();
  const audioRun = await page.evaluate(() => window.commands.at(-1));
  assert.equal(audioRun.action, "analyze");
  assert.equal(audioRun.model, "gemini-4-hydrogen");
  assert.equal(audioRun.time_ranges.length, 2);
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id,
      role: "after", available_roles: ["before", "after"],
      shots: window.state.shots.filter(shot => [1, 5].includes(shot.number))};
    window.controller.update(window.props());
  });
  assert.deepEqual(await page.locator(".ha-tabs [data-shot]").allTextContents(), ["01 Shot 1", "05 Shot 5"]);
  assert.equal(await page.getByText("Prompt · 리모트 5샷").count(), 0);
  assert.equal(await page.locator(".ha-header [data-action=refresh]").count(), 0);
  assert.equal(await page.locator(".ha-source-heading [data-action=refresh]").count(), 1);
  assert.ok(await page.locator(".ha-header").evaluate(header => {
    window.nativeActions = header.querySelector("[data-hmb-native-actions]");
    const identity = header.querySelector("[data-hmb-native-identity]");
    const root = header.closest(".hmb-analysis");
    root.dispatchEvent(new CustomEvent("hmb-color-lut-header-state", {detail: {active: true}}));
    const rolePicker = root.querySelector(".ha-role");
    return identity.nextElementSibling === rolePicker && rolePicker.nextElementSibling === window.nativeActions;
  }), "Role selector sits between the native identity and actions");
  assert.equal(await page.locator(".ha-role").evaluate(element => {
    const [before, after] = [...element.querySelectorAll("button")].map(button => button.getBoundingClientRect());
    return Math.abs(before.width - after.width) <= 1 && Math.abs(before.height - after.height) <= 1 &&
      before.height <= 28;
  }), true, "The before and after choices are equally sized compact controls");
  const toPrompt = page.getByRole("button", {name: "Prompt", exact: true});
  const toAgent = page.getByRole("button", {name: "Agent", exact: true});
  const activeAgentFill = await toAgent.evaluate(button => getComputedStyle(button).backgroundColor);
  await page.evaluate(() => {
    const nativeLink = document.createElement("button");
    nativeLink.textContent = "↔";
    nativeLink.setAttribute("aria-label", "Fixture native link");
    nativeLink.onclick = () => {
      const root = nativeLink.closest(".hmb-analysis");
      root.dispatchEvent(new CustomEvent("hmb-color-lut-header-state", {detail: {active: true}}));
    };
    window.nativeActions.append(nativeLink);
  });
  await watchStableShell(page);
  await page.getByRole("button", {name: "Fixture native link"}).click();
  await assertStableShell(page, "Native header action");
  await watchStableShell(page);
  await page.evaluate(() => {
    window.locked = true;
    window.controller.update(window.props());
  });
  assert.equal(await toPrompt.isDisabled(), true);
  await page.evaluate(() => {
    window.locked = false;
    window.controller.update(window.props());
  });
  await assertStableShell(page, "Lock and unlock");
  await page.locator("[data-guidance]").fill("Keep this guidance through same-Shot changes");
  await modelPicker.selectOption("gemini-4-argon");
  await watchStableShell(page);
  await page.locator(".ha-source-heading [data-action=refresh]").click();
  assert.equal((await page.evaluate(() => window.commands.at(-1))).action, "refresh");
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id};
    window.controller.update(window.props());
  });
  await assertStableShell(page, "Refresh click and acknowledgement");
  assert.equal(await page.locator("[data-guidance]").inputValue(), "Keep this guidance through same-Shot changes");
  assert.equal(await modelPicker.inputValue(), "gemini-4-argon", "Refresh retains the unsubmitted model choice");
  await watchStableShell(page);
  await toPrompt.click();
  const roleCommand = await page.evaluate(() => window.commands.at(-1));
  assert.deepEqual({...roleCommand, id: "fixture", revision: "fixture"}, {
    id: "fixture", revision: "fixture", action: "set_role", role: "before", channel_uuid: "channel", shot_uuid: "shot-5",
  });
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id,
      role: "before", available_roles: ["before"], categories: ["audio_content"],
      slot: {...window.state.slot, fields: {PROJECT_STYLE_LOOK: "Generated look", PRESERVED_TEXT: "\n[Dialogue] Keep exact!"},
        result: {observations: {audio_content: [{observation: "Verified dialogue"}]}}}};
    window.controller.update(window.props());
  });
  await assertStableShell(page, "Role click and acknowledgement");
  assert.equal(await page.locator("[data-guidance]").inputValue(), "Keep this guidance through same-Shot changes");
  assert.equal(await modelPicker.inputValue(), "gemini-4-argon", "Same-source role change retains the unsubmitted model choice");
  assert.equal(await toPrompt.getAttribute("aria-pressed"), "true");
  assert.equal(await toAgent.isDisabled(), true);
  assert.notEqual(await toPrompt.evaluate(button => getComputedStyle(button).backgroundColor), activeAgentFill,
    "Prompt and Agent have distinct active colors");
  assert.equal(await analyze.textContent(), "Prompt 실행");
  const audioToggle = page.locator("[data-action=toggle-range]");
  assert.equal(await audioToggle.getAttribute("aria-expanded"), "true");
  await audioToggle.click();
  assert.equal(await page.locator("[data-interval-track]").isVisible(), false);
  await audioToggle.click();
  assert.equal(await page.locator("[data-interval-track]").isVisible(), true);
  assert.equal(await page.locator("[data-hmb-native-actions]").evaluate(node => node === window.nativeActions), true,
    "Changing role retains the native actions portal");
  for (const width of [800, 606, 430, 300]) {
    await page.locator("#widget").evaluate((element, width) => { element.style.width = `${width}px`; }, width);
    const matchingBoxes = await page.locator(".ha-field-tabs [data-field-tab]").evaluateAll(tabs => {
      const boxes = tabs.map(tab => tab.getBoundingClientRect());
      const content = tabs[0].closest(".ha-content");
      return tabs.length === 6 && content.scrollWidth <= content.clientWidth + 1 &&
        boxes[1].left - boxes[0].right > boxes[2].left - boxes[1].right + 4 &&
        tabs.every(tab => tab.scrollWidth <= tab.clientWidth + 1 && tab.scrollHeight <= tab.clientHeight + 1) &&
        boxes.every(box => ["width", "height", "top"].every(edge => Math.abs(box[edge] - boxes[0][edge]) <= 1));
    });
    assert.equal(matchingBoxes, true, `The overview and five field tabs share one row with a distinct gap at ${width}px`);
  }
  await page.locator("#widget").evaluate(element => { element.style.width = "800px"; });
  assert.equal(await page.locator("[data-results-only],[data-result-text]").count(), 0);
  assert.equal(await page.getByRole("tab",{name:"전체",exact:true}).getAttribute("aria-selected"),"true");
  assert.deepEqual(await page.locator(".ha-overview section div").allTextContents(),
    ["Generated look", "", "", "\n[Dialogue] Keep exact!", ""]);
  await page.locator("[data-field-tab=PROJECT_STYLE_LOOK]").click();
  const promptEditor = page.locator("[data-field-text]");
  assert.equal(await promptEditor.inputValue(), "Generated look");
  await promptEditor.fill("Reviewed look");
  await page.getByRole("tab", {name: "정확히 보존할 문자열 (텍스트 전용)", exact: true}).click();
  const saveField = await page.evaluate(() => window.commands.at(-1));
  assert.equal(saveField.action, "set_field");
  assert.equal(saveField.field, "PROJECT_STYLE_LOOK");
  assert.equal(saveField.text, "Reviewed look");
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id,
      slot: {...window.state.slot, fields: {...window.state.slot.fields, PROJECT_STYLE_LOOK: "Reviewed look"}}};
    window.controller.update(window.props());
  });
  await page.waitForFunction(() => document.querySelector("[data-field-text]")?.dataset.fieldText === "PRESERVED_TEXT");
  assert.equal(await promptEditor.inputValue(), "\n[Dialogue] Keep exact!");
  await promptEditor.fill("");
  await promptEditor.blur();
  await page.waitForFunction(() => window.commands.at(-1).field === "PRESERVED_TEXT");
  const clearField = await page.evaluate(() => window.commands.at(-1));
  assert.equal(clearField.action, "set_field");
  assert.equal(clearField.text, "", "An explicitly empty field is saved as an authored value");
  await page.evaluate(() => {
    window.state = {...window.state, revision: window.state.revision + 1, ack: window.commands.at(-1).id,
      slot: {kind: "image"}, source: {}};
    window.controller.update(window.props());
  });
  assert.equal(await page.locator(".ha-interval-header").getByText("분석 프레임 구간", {exact: true}).isVisible(), true,
    "Prompt keeps the frame header when a source is unavailable");
  assert.equal(await page.locator("[data-action=toggle-range]").isDisabled(), true);
  await assertExplicitSend(page);
  await assertPromptProfiles(page);
  assert.deepEqual(errors, []);
  console.log("Analysis Agent widget: full-video default, saved frame ranges, role-specific run buttons, audio timeline, stable shell, saved fields, Prompt profile parity and explicit sends PASS");
} finally {
  await browser?.close();
  await new Promise(resolve => server.close(resolve));
}
