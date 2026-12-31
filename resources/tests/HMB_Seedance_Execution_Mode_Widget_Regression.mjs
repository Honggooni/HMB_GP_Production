/** Backend-authoritative Only/Shot selector in an isolated real browser.
 * Host snapshots, commands and videos are fixtures; no Griptape user graph,
 * provider, Broker, local media or installed files are accessed.
 */
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const argument = name => { const i = process.argv.indexOf(name); return i < 0 ? "" : process.argv[i + 1] || ""; };
const screenshotDirectory = argument("--screenshot-dir");
if (screenshotDirectory) fs.mkdirSync(screenshotDirectory,{recursive:true});
const root = path.resolve(argument("--library-root") || fileURLToPath(new URL("../..", import.meta.url)));
const widgetPath = path.join(root, "widgets/HMBSeedanceGenerationWidget.js");
const source = fs.readFileSync(widgetPath, "utf8");
const hash = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
const originalCss = "920887fe12e607b5e278e43e3f34f4f5721a4bd8280c6b8017dbe8ce2c19ad34";
const css = source.match(/function render\(state\) \{[\s\S]*?<style>([\s\S]*?)<\/style>/)?.[1];
// Native slots, inline Final controls, and the preview status layout have separate checks.
// Normalize their CSS here so the original header comparison stays focused.
// Palette values are instance-specific. Require their original inline bindings
// before reconstructing the old redundant declaration for the CSS checksum.
const paletteBindings = '--shot-accent:${accent};--shot-rgb:${theme.rgb};--shot-soft:${theme.soft}';
assert.ok(source.includes('style="' + paletteBindings + '"'), 'Missing per-shot palette');
assert.ok(!css.includes('--shot-accent:'), 'Shared headers must not capture the first shot palette');
const legacyCss = css.replace('.hmb-seedance-shot{position:relative;',
  '.hmb-seedance-shot{' + paletteBindings + ';position:relative;').replace(/^[ \t]*\/\* HMB_NATIVE_HEADER_SLOTS_BEGIN \*\/[\s\S]*?\/\* HMB_NATIVE_HEADER_SLOTS_END \*\/\r?\n/m, "")
  .replace(/^[ \t]*:is\(\.hmb-seedance-shot,[^{}]+\) button:enabled:active,\r?\n\s*button\.hmb-seedance-gallery-icon:enabled:active\{outline:2px solid #89d5ff;outline-offset:-3px\}\r?\n/m, "")
  .replace(/^[ \t]*\/\* HMB_SHOT_PROGRESS_BEGIN \*\/[\s\S]*?\/\* HMB_SHOT_PROGRESS_END \*\/\r?\n/m, "")
  .replace(/^[ \t]*\/\* HMB_FINAL_RESOLUTION_INLINE_BEGIN \*\/[\s\S]*?\/\* HMB_FINAL_RESOLUTION_INLINE_END \*\/\r?\n/m, "")
  .replace(/^[ \t]*\/\* HMB_PRODUCTION_SHOT_CODE_BEGIN \*\/[\s\S]*?\/\* HMB_PRODUCTION_SHOT_CODE_END \*\/\r?\n/m, "")
  .replace(/^[ \t]*button\[data-hmb-completed-render\]\{opacity:\.45!important;cursor:default!important;pointer-events:none!important\}\r?\n/m, "")
  .replace(/^[ \t]*\/\* HMB_PREVIEW_STATUS_BEGIN \*\/[\s\S]*?\/\* HMB_PREVIEW_STATUS_END \*\/\r?\n/m, "")
  .replaceAll(":not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *))", "");
assert.equal(hash(legacyCss), originalCss, "Native header integration must preserve existing layout, colours and player CSS.");
const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); }
const browser = await playwright.chromium.launch({ executablePath: process.env.HMB_SEEDANCE_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", headless: true });
const report = { schema: "hmb-seedance-execution-mode-widget/v1", passed: false,
  widget_sha256: hash(source), scope: "Production widget in isolated Chrome; synthetic host snapshots and native sibling DOM.",
  cases: [], external_requests: 0, live_graph_calls: 0, paid_calls: 0, css_sha256: originalCss };
try {
  const page = await browser.newPage({ viewport: { width: 1100, height: 800 } });
  const errors = []; page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => { report.external_requests++; return route.abort(); });
  await page.setContent('<!doctype html><meta charset="utf-8"><style>body{background:#080c14;color:#fff}.react-flow__node{width:800px;margin:10px}[hidden]{display:none!important}</style><main></main>');
  await page.evaluate(async code => {
    window.widget = await import(`data:text/javascript;base64,${btoa(unescape(encodeURIComponent(code)))}`);
    window.clone = value => JSON.parse(JSON.stringify(value));
    window.ids = [1,2,3,4,5,6,7,8,9].map(n => `10000000-0000-4000-8000-${String(n).padStart(12,"0")}`);
    window.instanceA = "a".repeat(32); window.instanceB = "b".repeat(32);
    window.catalog = { schema: "hmb-shot-routing-catalog", version: 1, publisher_instance_uuid: ids[0], channel_uuid: ids[1],
      generation: 1, metadata_sha256: "a".repeat(64), shots: [1,2,3,4,5].map(n => ({ shot_uuid: ids[n+1], number: n, name: `Fixture ${n}`, revision: 1 })) };
    window.identity = n => n ? { channel_uuid: ids[1], shot_uuid: ids[n+1], number: n, name: `Fixture ${n}` } : { channel_uuid: "", shot_uuid: "", number: 1, name: "Only" };
    window.state = (mode = "shot", n = 1, revision = 1, stateRevision = 1, changes = {}) => ({
      schema: "hmb-seedance-shot-ui", schema_version: 2, shot_catalog: clone(catalog), shot: identity(n),
      execution_mode: mode, requested_mode: mode === "waiting" ? "shot" : mode,
      execution_mode_revision: revision, execution_mode_state_revision: stateRevision, execution_mode_instance: instanceA,
      pending_shot: identity(n), generation: { schema: "hmb-seedance-generation-preview", version: 1,
        phase: "succeeded", job_id: "job-" + "3".repeat(32), media_revision: 3, has_existing_video: true },
      draft: { visible: true, action: "Draft 480p", final_available: true, final_visible: true,
        preview_available: true, job_id: "job-" + "4".repeat(32), effective_resolution: "480p", busy: false }, ...changes,
    });
    window.shotKey = n => n ? `${ids[1]}\u001f${ids[n+1]}` : "__hmb_shot_only__";
    window.makeFixture = value => {
      const node = document.createElement("div"); node.className = "react-flow__node"; node.dataset.id = "Fixture Seedance";
      node.innerHTML = '<div data-header></div><div data-parameter-name="only_project"><label>Project (Only)</label><select data-native-project><option>까투리8</option></select></div><input data-resolution value="480p"><div data-parameter-name="video_url"><div data-vp-video-area style="width:700px;height:180px"><video controls></video></div></div>';
      document.querySelector("main").append(node);
      const f = { node, header: node.querySelector("[data-header]"), video: node.querySelector("video"), writes: [], rejects: [], loads: 0 };
      f.video.load = () => { f.loads++; };
      f.project = node.querySelector("[data-native-project]"); f.resolution = node.querySelector("[data-resolution]");
      f.props = value => ({ value, onChange(next) { f.writes.push(clone(next)); return new Promise((_, reject) => f.rejects.push(reject)); } });
      f.controller = widget.default(f.header, f.props(value));
      f.initialSelector = f.header.querySelector(".hmb-seedance-shot__select");
      f.update = value => f.controller.update(f.props(value));
      f.view = () => {
        const select = f.header.querySelector(".hmb-seedance-shot__select"), current = widget.hmbSeedanceShotState(f.header.__hmbSeedanceLatestProps);
        const hasBadge = Boolean(f.header.querySelector("[data-seedance-shot-number]"));
        return { value: select.value, label: select.selectedOptions[0]?.textContent, hasBadge,
          sameSelector: select === f.initialSelector, colour: f.header.querySelector(".hmb-seedance-shot").style.getPropertyValue("--shot-accent"),
          mode: current.execution_mode, intent: current.requested_mode, revision: current.execution_mode_revision,
          stateRevision: current.execution_mode_state_revision, instance: current.execution_mode_instance,
          job: current.generation.job_id, mediaRevision: current.generation.media_revision,
          pending: Boolean(f.header.__hmbSeedancePendingShot), writes: f.writes.length, loads: f.loads,
          projectUnchanged: f.node.querySelector("[data-native-project]") === f.project && f.project.value === "까투리8",
          videoUnchanged: f.node.querySelector("video") === f.video && !f.video.getAttribute("src"),
          resolution: f.resolution.value };
      };
      f.choose = n => { const select = f.header.querySelector(".hmb-seedance-shot__select"); select.value = shotKey(n); select.dispatchEvent(new Event("change", { bubbles: true })); };
      f.cleanup = () => { f.controller.cleanup(); node.remove(); };
      return f;
    };
  }, source);

  const titles = await page.evaluate(async () => {
    const node = document.createElement("div");
    node.className = "react-flow__node";
    node.dataset.id = "HMB Video Generation_4";
    node.innerHTML = '<div class="flex flex-col h-full text-sm"><div data-stack-row><div data-header></div></div></div>';
    document.querySelector("main").append(node);
    const frame = node.firstElementChild, header = node.querySelector("[data-header]");
    const controller = widget.default(header, {value:state("shot",1)});
    const identity = header.querySelector("[data-hmb-native-identity]");
    const name = document.createElement("span");
    name.className = "min-w-0 max-w-xs truncate select-none";
    name.textContent = node.dataset.id;
    const zoom = document.createElement("div");
    zoom.className = "absolute select-none font-bold z-50 left-0 max-w-full truncate";
    zoom.textContent = node.dataset.id;
    const labels = () => [zoom.textContent,name.textContent,header.querySelector(".hmb-seedance-shot__title").textContent];
    identity.append(name);
    header.dispatchEvent(new CustomEvent("hmb-color-lut-header-state",{detail:{active:true}}));
    frame.prepend(zoom);
    await Promise.resolve();
    const shot = labels();
    zoom.remove();
    const input = document.createElement("input");
    input.value = "직접 편집";
    name.replaceWith(input);
    input.focus();
    controller.update({value:state("only",0,2,2)});
    const preserved = document.activeElement === input && input.value === "직접 편집";
    input.replaceWith(name);
    frame.prepend(zoom);
    await Promise.resolve();
    const only = labels();
    controller.update({value:state("only",0,2,3,{production_shot_code:"e201s004c002__"})});
    const cgt = labels();
    controller.update({value:state("shot",5,3,4)});
    const rebound = labels();
    name.textContent = "사용자 지정";
    await Promise.resolve();
    const renamed = name.textContent;
    controller.cleanup();
    node.remove();
    return {shot, only, cgt, rebound, preserved, renamed, id:node.dataset.id, restored:zoom.textContent};
  });
  assert.deepEqual(titles, {
    shot:Array(3).fill("01 · Fixture 1"), only:Array(3).fill("Only"), cgt:Array(3).fill("e201s004c002__"),
    rebound:Array(3).fill("05 · Fixture 5"), preserved:true, renamed:"사용자 지정",
    id:"HMB Video Generation_4", restored:"HMB Video Generation_4",
  });
  report.cases.push("zoom_header_and_fallback_follow_shot_and_only_without_renaming_node_or_edit_input");

  await page.evaluate(fs.readFileSync(path.join(root, "resources/editor/hmb-shot-basket.js"), "utf8"));
  await page.evaluate(() => {
    window.codeSnapshot = (mode, shot, revision, stateRevision, code = "", editable = true, name) => {
      const value = state(mode, shot, revision, stateRevision, {
        production_shot_code:code, production_shot_code_editable:editable,
      });
      if (name) {
        value.shot.name = value.pending_shot.name = name;
        value.shot_catalog.shots[shot - 1].name = name;
      }
      return value;
    };
    window.codeFixture = makeFixture(codeSnapshot("shot",1,6,20));
    codeFixture.project.parentElement.hidden = true;
    const holder = document.createElement("div");
    codeFixture.node.dataset.id = ids[0];
    codeFixture.project.parentElement.after(holder);
    window.unadvertisedOnlyWrites = [];
    const cutProps = value => ({
      value:JSON.stringify({...value,schema:"hmb-seedance-only-shot-ui",node_name:"Fixture Seedance"}),
      onChange(command) { unadvertisedOnlyWrites.push(command); return Promise.resolve(); },
    });
    const only = codeSnapshot("only",0,7,21);
    const control = widget.default(holder,cutProps(only));
    const hidden = document.createElement("div");
    hidden.hidden = true;
    codeFixture.node.prepend(hidden);
    const mirror = widget.default(hidden,codeFixture.props(codeSnapshot("shot",1,6,20)));
    codeFixture.choose(0);
    codeFixture.update(only);
    mirror.update(codeFixture.props(only));
    const host = document.createElement("div");
    document.body.append(host);
    window.cgtRequests = [];
    let revision = 21;
    const projects = [{id:"superwings12",label:"superwings12"},{id:"katuri8",label:"Katuri8"}];
    const tasks = {
      superwings12:[2,3,4,5,6,7].map(number => ({episode:"e201",source_name:`e201s00${number}c002__`,
        artist:"Fixture",status:"Work"})),
      katuri8:[{episode:"e202",source_name:"e202s055c001__",artist:"Fixture",status:"Approve"}],
    };
    window.cgtCatalog = { projects, tasks };
    window.rodongContext = {ready:false,empty:false,flowName:"Main",workflowName:"Reopened Only test"};
    window.rodong = __hmbMountShotBasket({host, context:rodongContext,
      request:async (action, payload) => {
        cgtRequests.push([action,payload]);
        if (action === "only_shot_prepare") return {prepared:true};
        if (action === "only_shot_catalog") return {projects,project_id:payload.project_id,
          tasks:tasks[payload.project_id] || [],account:"Fixture",available:true};
        if (action === "only_shot_select") {
          const snapshot = codeSnapshot("only",0,7,++revision,payload.name);
          codeFixture.update(snapshot);
          control.update(cutProps(snapshot));
          return {changed:true};
        }
        throw new Error(action);
      }});
    window.bindFixture = () => {
      mirror.cleanup();
      hidden.remove();
      holder.hidden = true;
      const shot = codeSnapshot("shot",1,8,24,"e202_s079c001-s080c003__",false,"e202s079c001-s080c003__");
      codeFixture.update(shot);
      control.update(cutProps(shot));
    };
    window.closeFixture = () => {control.cleanup(); codeFixture.cleanup(); rodong.destroy();};
  });
  const picker = page.getByRole("dialog",{name:"CGT 샷 선택 · 묶음 구성"});
  const cutButton = page.locator("[data-hmb-project-shot]");
  assert.equal(await page.locator("[data-hmb-only-cut]").count(),0);
  assert.equal(await cutButton.count(),1);
  assert.equal((await page.evaluate(() => codeFixture.view())).pending,false);
  await cutButton.click();
  await cutButton.getByRole("status").getByText("CGT 창 연결 중…",{exact:true}).waitFor();
  assert.equal(await picker.isVisible(),false);
  await page.evaluate(() => rodong.setContext({...rodongContext, ready:true}));
  await picker.waitFor();
  await page.waitForFunction(() => cgtRequests.some(([action]) => action === "only_shot_prepare"));
  report.cases.push("one_click_opens_only_picker_after_reopened_workflow_bridge_becomes_ready");
  await picker.getByRole("combobox",{name:"프로젝트"}).selectOption("superwings12");
  await picker.getByRole("button",{name:"e201s004c002__ 선택 추가",exact:true}).waitFor();
  await picker.getByRole("button",{name:"새로고침",exact:true}).click();
  const expectedGroup = "e201_s004c002-s002c002-s003c002-s005c002-s006c002__";
  for (const shot of [4,2,3,5,6]) await picker.getByRole("button",{name:`e201s00${shot}c002__ 선택 추가`,exact:true}).click();
  assert.equal(await picker.locator(".hmb-cgt-selected-shot[data-child=true]").count(),4);
  assert.match(await picker.locator(".hmb-cgt-selected-shot[data-child=false]").textContent(),/대표.*e201s004c002__/s);
  assert.equal(await picker.getByRole("button",{name:"e201s007c002__ 선택 추가"}).isDisabled(),true);
  assert.equal(await picker.locator("[data-hmb-cgt-exact-name]").textContent(),expectedGroup);
  if (screenshotDirectory) await page.screenshot({path:path.join(screenshotDirectory,"only-project-shot-picker.png")});
  await picker.getByRole("button",{name:"확인",exact:true}).click();
  await picker.waitFor({state:"hidden"});
  await cutButton.getByText(expectedGroup,{exact:true}).waitFor();
  assert.equal(await page.evaluate(() => codeFixture.header.querySelector(".hmb-seedance-shot__title").textContent),expectedGroup);
  if (screenshotDirectory) await page.screenshot({path:path.join(screenshotDirectory,"only-project-shot-button.png")});
  await cutButton.click();
  await picker.getByRole("combobox",{name:"프로젝트"}).getByRole("option",{name:"Katuri8"}).waitFor({state:"attached"});
  assert.equal(await picker.locator(".hmb-cgt-selected-shot").count(),0);
  await picker.getByRole("combobox",{name:"프로젝트"}).selectOption("katuri8");
  await picker.getByRole("button",{name:"e202s055c001__ 선택 추가"}).click();
  await picker.getByRole("button",{name:"취소하고 닫기",exact:true}).click();
  await cutButton.getByText(expectedGroup,{exact:true}).waitFor();
  await cutButton.click();
  await picker.getByRole("combobox",{name:"프로젝트"}).selectOption("katuri8");
  await picker.getByRole("button",{name:"e202s055c001__ 선택 추가"}).click();
  await picker.getByRole("button",{name:"확인",exact:true}).click();
  await picker.waitFor({state:"hidden"});
  await cutButton.getByText("e202s055c001__",{exact:true}).waitFor();
  assert.equal(await page.evaluate(() => codeFixture.header.querySelector(".hmb-seedance-shot__title").textContent),"e202s055c001__");
  const cgtRequests = await page.evaluate(() => window.cgtRequests);
  assert.equal(cgtRequests.filter(([action])=>action==="only_shot_prepare").length,1);
  assert.ok(cgtRequests.every(([,payload]) => payload.node_name === "Fixture Seedance"));
  assert.equal(cgtRequests.filter(([action,payload])=>action==="only_shot_catalog" && payload.refresh).length,1);
  assert.deepEqual(cgtRequests.filter(([action])=>action==="only_shot_select").map(([,payload])=>
    [payload.node_name,payload.name,Object.keys(payload).sort()]),
  [["Fixture Seedance",expectedGroup,["instance","name","node_name","revision"]],
    ["Fixture Seedance","e202s055c001__",["instance","name","node_name","revision"]]]);
  assert.equal((await page.evaluate(() => codeFixture.view())).job,"job-"+"3".repeat(32));
  await page.evaluate(() => {
    window.savedPicker = __hmbOpenOnlyProjectShot;
    window.__hmbOpenOnlyProjectShot = () => { throw new Error("Native dialog is unavailable"); };
  });
  await cutButton.click();
  const unavailable = cutButton.getByRole("status").getByText("CGT 창을 열 수 없습니다. 작업공간 연결을 확인하세요.",{exact:true});
  await unavailable.waitFor();
  await page.evaluate(() => { window.__hmbOpenOnlyProjectShot = savedPicker; });
  await page.evaluate(() => rodong.setContext(rodongContext));
  await cutButton.click();
  await unavailable.waitFor();
  assert.equal(await picker.isVisible(),false);
  await cutButton.click();
  await page.evaluate(() => bindFixture());
  await page.evaluate(() => rodong.setContext({...rodongContext, ready:true}));
  assert.equal(await cutButton.isVisible(),false);
  assert.equal(await picker.isVisible(),false);
  assert.deepEqual(await page.evaluate(() => unadvertisedOnlyWrites),[],"A legacy SDK snapshot cannot accept the new name commands.");
  report.cases.push("missing_bridge_has_visible_feedback_and_switching_to_bound_shot_cancels_pending_open");
  assert.match((await page.evaluate(() => codeFixture.view())).label,/e202s079c001-s080c003__/);
  await page.evaluate(() => closeFixture());
  report.cases.push("only_project_shot_button_sends_only_text_from_one_representative_and_four_children");

  const modalCenter = dialog => dialog.evaluate(node => {
    const rect = node.getBoundingClientRect();
    const { clientWidth, clientHeight } = node.ownerDocument.documentElement;
    return {
      width: rect.width, height: rect.height,
      xError: Math.abs(rect.x + rect.width / 2 - clientWidth / 2),
      yError: Math.abs(rect.y + rect.height / 2 - clientHeight / 2),
      within: rect.left >= 0 && rect.top >= 0 && rect.right <= clientWidth && rect.bottom <= clientHeight,
    };
  });
  const assertModalCenter = async dialog => {
    const metrics = await modalCenter(dialog);
    assert.ok(metrics.xError <= 1 && metrics.yError <= 1 && metrics.within, JSON.stringify(metrics));
    return metrics;
  };

  await page.evaluate(() => {
    // A pinned editor can still expose legacy Rodong hooks. Project-aware
    // selection must bypass both and use the node's direct parameter transport.
    for (const key of ["__hmbOpenOnlyProjectShot","__hmbPrepareOnlyProjectShot","__hmbOpenFlowMap",
      "__hmbMountShotBasket","__hmbMountRodongMartStartup","__hmbStylePopupHeader","__hmbRodongMartHeaderArt"]) {
      delete window[key];
    }
    window.stockOverlayCalls = {open:0, prepare:0};
    window.__hmbOpenOnlyProjectShot = () => { stockOverlayCalls.open++; return false; };
    window.__hmbPrepareOnlyProjectShot = () => { stockOverlayCalls.prepare++; return false; };
    document.getElementById("hmb-mart-header-art-style")?.remove();
    const host = document.createElement("div");
    document.querySelector("main").append(host);
    const requests = [];
    let snapshot = {
      schema:"hmb-seedance-only-shot-ui", action_protocol:2, node_name:"Stock Editor Seedance",
      execution_mode:"only", execution_mode_instance:instanceA,
      execution_mode_state_revision:41, production_shot_code:"", production_shot_project:"",
    };
    const props = () => ({
      value:JSON.stringify(snapshot),
      onChange(value) {
        const request = clone(typeof value === "string" ? JSON.parse(value) : value);
        requests.push(request);
        queueMicrotask(() => controller.update({...props(), value:JSON.stringify(request)}));
        return Promise.resolve();
      },
    });
    const controller = widget.default(host,props());
    const {projects,tasks} = cgtCatalog;
    window.stockOnly = {requests, reply(request, patch = {}) {
      const action = request.action;
      const projectId = request.project_id || "";
      const data = action === "catalog"
        ? {projects,project_id:projectId,tasks:tasks[projectId] || [],account:"Fixture",available:true,truncated:false}
        : {changed:snapshot.production_shot_code !== request.name || snapshot.production_shot_project !== projectId,
          name:request.name,project_id:projectId};
      if (action === "select" && data.changed) {
        snapshot.production_shot_code = request.name;
        snapshot.production_shot_project = projectId;
        snapshot.execution_mode_state_revision++;
      }
      snapshot = {...snapshot, action_result:{request_id:request.request_id,ok:true,data:{...data,...patch}}};
      controller.update(props());
    }, bind() {
      snapshot = {...snapshot, execution_mode:"shot", execution_mode_state_revision:51};
      delete snapshot.action_result;
      controller.update(props());
    }, cleanup() { controller.cleanup(); host.remove(); }};
  });
  const stockButton = page.locator("[data-hmb-project-shot]:visible");
  const stockPicker = page.getByRole("dialog",{name:"CGT 샷 선택 · 묶음 구성"});
  const stockRequests = action => page.evaluate(action => stockOnly.requests.filter(item => item.action === action),action);
  const waitForStockRequest = async (action, count) => {
    await page.waitForFunction(({action,count}) => stockOnly.requests.filter(item => item.action === action).length >= count,
      {action,count});
    return (await stockRequests(action))[count - 1];
  };
  const stockReply = (request, patch) => page.evaluate(({request,patch}) => stockOnly.reply(request,patch),{request,patch});

  await stockButton.click();
  await stockPicker.waitFor({timeout:6000});
  await assertModalCenter(stockPicker);
  const initialCatalog = await waitForStockRequest("catalog",1);
  await stockReply(initialCatalog);
  const stockProjects = stockPicker.getByRole("combobox",{name:"프로젝트"});
  await stockProjects.getByRole("option",{name:"Katuri8"}).waitFor({state:"attached"});
  assert.deepEqual(await stockProjects.getByRole("option").allTextContents(),["프로젝트 선택","superwings12","Katuri8"]);
  await stockProjects.selectOption("superwings12");
  await stockReply(await waitForStockRequest("catalog",2));
  for (const shot of [4,2,3,5,6]) {
    await stockPicker.getByRole("button",{name:`e201s00${shot}c002__ 선택 추가`,exact:true}).click();
  }
  assert.equal(await stockPicker.locator("article[data-child=true]").count(),4);
  assert.match(await stockPicker.locator("article[data-child=false]").textContent(),/대표.*e201s004c002__/s);
  assert.equal(await stockPicker.getByRole("button",{name:"e201s007c002__ 선택 추가"}).isDisabled(),true);
  assert.equal(await stockPicker.locator("[data-hmb-cgt-exact-name]").textContent(),expectedGroup);
  assert.deepEqual(await stockRequests("select"),[],"Reading or choosing a Shot must not write any name before confirmation.");
  if (screenshotDirectory) await stockPicker.screenshot({path:path.join(screenshotDirectory,"only-project-shot-stock-editor.png")});
  await stockPicker.getByRole("button",{name:"확인",exact:true}).click();
  const stockName = await waitForStockRequest("select",1);
  assert.equal(stockName.name,expectedGroup);
  assert.equal(stockName.project_id,"superwings12");
  assert.equal(stockName.schema,"hmb-seedance-only-shot-action");
  assert.equal(stockName.instance,"a".repeat(32));
  assert.equal(stockName.revision,41);
  assert.match(stockName.request_id,/^[a-f0-9]{32}$/);
  assert.deepEqual(Object.keys(stockName).sort(),["action","instance","name","project_id","request_id","revision","schema"]);
  await stockReply(stockName);
  await stockPicker.waitFor({state:"hidden"});
  await stockButton.getByText(expectedGroup,{exact:true}).waitFor();
  assert.deepEqual(await page.evaluate(() => stockOverlayCalls),{open:0, prepare:0});
  assert.equal((await stockRequests("prepare")).length,1);
  report.cases.push("stock_editor_only_picker_opens_centered_and_commits_only_one_representative_group_name");
  report.cases.push("project_aware_picker_bypasses_legacy_editor_overlay");

  await stockButton.click();
  const restoredCatalog = await waitForStockRequest("catalog",3);
  assert.equal(restoredCatalog.project_id,"superwings12");
  await stockReply(restoredCatalog);
  for (const shot of [4,2,3,5,6]) {
    await stockPicker.getByRole("button",{name:`e201s00${shot}c002__ 선택 추가`,exact:true}).click();
  }
  await stockPicker.getByRole("button",{name:"확인",exact:true}).click();
  await stockReply(await waitForStockRequest("select",2));
  await stockPicker.waitFor({state:"hidden"});
  await stockButton.getByText(expectedGroup,{exact:true}).waitFor();
  report.cases.push("stock_only_picker_closes_when_the_existing_name_is_confirmed_again");

  await stockButton.click();
  const closedCatalog = await waitForStockRequest("catalog",4);
  await stockPicker.waitFor();
  await page.keyboard.press("Escape");
  await stockPicker.waitFor({state:"hidden"});
  await stockButton.click();
  const reopenedCatalog = await waitForStockRequest("catalog",5);
  assert.notEqual(reopenedCatalog.request_id,closedCatalog.request_id);
  await stockReply(closedCatalog,{projects:[{id:"stale-project",label:"Stale project"}],project_id:"stale-project"});
  assert.equal(await stockProjects.getByRole("option",{name:"Stale project"}).count(),0);
  await stockReply(reopenedCatalog);
  await stockProjects.selectOption("katuri8");
  const boundCatalog = await waitForStockRequest("catalog",6);
  await page.evaluate(() => stockOnly.bind());
  await stockPicker.waitFor({state:"hidden"});
  await stockReply(boundCatalog);
  assert.equal(await stockPicker.isVisible(),false,"A response from the prior Only mode must not reopen the picker.");
  assert.ok(await stockButton.count() === 0 || !(await stockButton.isEnabled()));
  assert.deepEqual((await stockRequests("select")).map(request => request.name),[expectedGroup,expectedGroup]);
  assert.deepEqual(await page.evaluate(() => stockOverlayCalls),{open:0, prepare:0});
  await page.evaluate(() => {
    stockOnly.cleanup();
    delete window.__hmbOpenOnlyProjectShot;
    delete window.__hmbPrepareOnlyProjectShot;
  });
  report.cases.push("stock_editor_picker_ignores_closed_dialog_and_previous_mode_catalog_responses");

  const runNotice = page.getByRole("alertdialog",{name:"샷 번호 입력 안내"});
  await page.evaluate(() => {
    window.runSnapshot = (token, code = "") => ({...codeSnapshot("only",0,6,22,code),
      production_shot_code_run_error: token});
    window.runFixture = makeFixture(runSnapshot("1".repeat(32)));
    window.hiddenMirror = makeFixture(runSnapshot(""));
    hiddenMirror.node.style.visibility = "hidden";
  });
  assert.equal(await runNotice.count(),0,"Restoring a cached failure must not open a notice.");
  await page.evaluate(() => {
    runFixture.update({...runSnapshot(""),result_details:"Cached error"});
    hiddenMirror.update(runSnapshot("2".repeat(32)));
  });
  assert.equal(await runNotice.count(),0,"A hidden SDK sizing mirror must not open a notice.");
  await page.evaluate(() => runFixture.update(runSnapshot("2".repeat(32))));
  await runNotice.getByText("프로젝트 · 샷 선택을 눌러 CGT 샷을 선택하세요.",{exact:true}).waitFor();
  await assertModalCenter(runNotice);
  if (screenshotDirectory) await page.screenshot({path:path.join(screenshotDirectory,"only-missing-shot-run-notice.png")});
  await runNotice.getByRole("button",{name:"확인",exact:true}).click();
  await runNotice.waitFor({state:"detached"});
  await page.evaluate(() => runFixture.update(runSnapshot("2".repeat(32))));
  assert.equal(await runNotice.count(),0,"A repeated publication must not reopen a dismissed notice.");
  await page.evaluate(() => runFixture.update(runSnapshot("3".repeat(32))));
  await runNotice.waitFor();
  await page.keyboard.press("Escape");
  await runNotice.waitFor({state:"detached"});
  await page.evaluate(() => runFixture.update(runSnapshot("4".repeat(32),"e202_s079")));
  assert.equal(await runNotice.count(),0,"A valid code must not show the missing-code notice.");
  assert.deepEqual(await page.evaluate(() => [runFixture.writes.length, hiddenMirror.writes.length]), [0, 0]);
  await page.evaluate(() => { runFixture.cleanup(); hiddenMirror.cleanup(); });
  report.cases.push("only_native_run_error_opens_immediately_centered_once_per_runtime_event_without_changing_inputs");

  const runStyles = await page.evaluate(() => {
    const value = state(), fixture = makeFixture(value);
    const actions = fixture.header.querySelector("[data-hmb-native-actions]");
    const run = document.createElement("button"), neighbor = document.createElement("button");
    run.setAttribute("aria-label", "Run node");
    for (const button of [run, neighbor]) {
      button.style.cssText = "opacity:.9;cursor:pointer;pointer-events:auto";
      actions.append(button);
    }
    const appearance = button => {
      const style = getComputedStyle(button);
      return [style.opacity, style.cursor, style.pointerEvents, button.inert];
    };
    fixture.update({ ...value, draft: { ...value.draft, run_locked: true, final_available: false,
      source_completed: true, final_state: "unknown" } });
    const locked = appearance(run), other = appearance(neighbor);
    const hasDraftRetry = Boolean(fixture.header.querySelector("[data-hmb-seedance-retry-final]"));
    fixture.update({ ...value, draft: { ...value.draft, run_locked: false, final_available: false,
      job_id: "", source_completed: false, final_state: "unavailable", final_visible: false } });
    const restored = appearance(run);
    fixture.cleanup();
    return { locked, other, restored, hasDraftRetry };
  });
  assert.deepEqual(runStyles.locked, runStyles.other);
  assert.deepEqual(runStyles.other, ["0.9", "pointer", "auto", false]);
  assert.deepEqual(runStyles.restored, runStyles.other);
  assert.equal(runStyles.hasDraftRetry, false);
  report.cases.push("completed_render_leaves_native_Run_clickable");

  // Missing catalog is a waiting Shot, never independent Only. Old hosts keep
  // their previous shape/selector semantics, including their Only fallback.
  let result = await page.evaluate(() => {
    const waiting = widget.hmbSeedanceShotState({ value: state("shot", 4, 7, 10, { shot_catalog: {} }) });
    const only = widget.hmbSeedanceShotState({ value: state("only", 4, 7, 10) });
    const auto = widget.hmbSeedanceShotState({ value: state("auto", 0, 0, 1) });
    const legacy = clone(state("shot", 4));
    for (const key of ["execution_mode", "requested_mode", "execution_mode_revision", "execution_mode_state_revision", "execution_mode_instance", "pending_shot"]) delete legacy[key];
    legacy.shot_catalog = {};
    return { waitingUuid: waiting.shot.shot_uuid, waitingKey: widget.hmbSeedanceShotOptions(waiting)[0],
      waitingColour: widget.hmbSeedanceShotAccent(waiting), onlyUuid: only.shot.shot_uuid,
      autoLabel: widget.hmbSeedanceShotOptions(auto)[0].name, legacy: widget.hmbSeedanceShotState({value: legacy}) };
  });
  assert.equal(result.waitingUuid, "10000000-0000-4000-8000-000000000006");
  assert.equal(result.waitingKey.waiting, true); assert.equal(result.waitingKey.name, "샷 연결 대기");
  assert.equal(result.waitingColour, "#8B5CF6"); assert.equal(result.onlyUuid, "");
  assert.equal(result.autoLabel, "Only"); assert.equal(result.legacy.shot.name, "Only");
  assert.equal(Object.hasOwn(result.legacy, "execution_mode"), false);
  report.cases.push("modern_waiting_is_not_only_and_legacy_shape_preserved");

  await page.evaluate(() => { window.f = makeFixture(state("shot", 4, 7, 10)); f.choose(0); });
  result = await page.evaluate(() => ({ view: f.view(), write: f.writes[0] }));
  assert.equal(result.view.label, "Only · 적용 중"); assert.equal(result.view.hasBadge, false);
  assert.equal(result.view.mode, "shot"); assert.equal(result.view.pending, true);
  assert.deepEqual(result.write.selection_request, { schema: "hmb-seedance-mode-selection", version: 1,
    mode: "only", expected_revision: 7, expected_instance: "a".repeat(32) });
  assert.equal(result.write.shot.shot_uuid, ""); assert.equal(result.write.generation.job_id, result.view.job);
  // Neither old authoritative echoes nor the optimistic request echo ACK the
  // mode. Only a newer backend revision does, then late promise failure is inert.
  await page.evaluate(() => {
    f.update(state("shot", 4, 7, 10)); f.update(f.writes[0]);
    f.update(state("only", 0, 8, 11)); f.rejects[0](new Error("late rejection"));
  });
  await page.waitForTimeout(0);
  result = await page.evaluate(() => f.view());
  assert.equal(result.label, "Only"); assert.equal(result.hasBadge, false);
  assert.equal(result.revision, 8); assert.equal(result.pending, false);
  await page.evaluate(() => {
    f.update(state("shot", 4, 7, 99)); // older intent despite larger state revision
    f.update(state("shot", 4, 8, 12)); // same revision, foreign intent
    const legacy = clone(state("shot", 4)); delete legacy.execution_mode; f.update(legacy);
    for (let i=0;i<100;i++) f.update(state("only", 0, 8, 11));
  });
  result = await page.evaluate(() => f.view());
  assert.equal(result.label, "Only"); assert.equal(result.revision, 8); assert.equal(result.stateRevision, 11); assert.equal(result.loads, 0);
  report.cases.push("explicit_only_requires_new_backend_ack_and_rejects_late_echo_or_promise");

  // Re-selecting Only is still an explicit user intent with its own revision.
  await page.evaluate(() => f.choose(0));
  result = await page.evaluate(() => ({ view: f.view(), write: f.writes.at(-1) }));
  assert.equal(result.view.label, "Only · 적용 중"); assert.equal(result.write.selection_request.expected_revision, 8);
  await page.evaluate(() => f.update(state("only", 0, 9, 12)));
  assert.equal((await page.evaluate(() => f.view())).label, "Only");
  report.cases.push("same_only_reselection_requires_incremented_intent_revision");

  // Valid explicit Shot return, temporary publisher absence, same UUID restore,
  // and wrong identity/channel rejection at a fixed intent revision.
  await page.evaluate(() => { f.choose(4); f.update(state("shot", 4, 10, 13)); });
  result = await page.evaluate(() => f.view());
  assert.equal(result.label, "04 · Fixture 4"); assert.equal(result.hasBadge, false);
  await page.evaluate(() => f.update(state("waiting", 4, 10, 14, { shot_catalog: {} })));
  result = await page.evaluate(() => f.view());
  assert.equal(result.label, "샷 연결 대기"); assert.equal(result.hasBadge, false); assert.equal(result.colour, "#8B5CF6");
  await page.evaluate(() => {
    f.update(state("shot", 4, 10, 13)); // pre-disconnect stale state
    f.update(state("shot", 3, 10, 15)); // same intent revision, different Shot
    const otherChannel = state("waiting", 4, 10, 15); otherChannel.pending_shot.channel_uuid = ids[8]; f.update(otherChannel);
  });
  assert.equal((await page.evaluate(() => f.view())).label, "샷 연결 대기");
  await page.evaluate(() => f.update(state("shot", 4, 10, 15)));
  result = await page.evaluate(() => f.view());
  assert.equal(result.label, "04 · Fixture 4"); assert.equal(result.sameSelector, true);
  report.cases.push("shot_waiting_same_uuid_restore_and_wrong_uuid_channel_rejection");

  // All five palette positions keep their native siblings and authored values.
  await page.evaluate(() => {
    for (let n=1;n<=5;n++) { f.choose(n); f.update(state("shot",n,10+n,15+n)); }
  });
  result = await page.evaluate(() => f.view());
  assert.equal(result.label, "05 · Fixture 5"); assert.equal(result.projectUnchanged, true);
  assert.equal(result.videoUnchanged, true); assert.equal(result.resolution, "480p"); assert.equal(result.loads, 0);
  report.cases.push("five_shot_selection_keeps_native_video_project_and_480p_properties");

  // A process/node instance reset may start lower counters. It clears pending
  // client ownership without accepting an old instance that arrives afterwards.
  await page.evaluate(() => { f.choose(0); f.update(state("shot",2,15,1,{execution_mode_instance:instanceB})); });
  result = await page.evaluate(() => f.view());
  assert.equal(result.label, "02 · Fixture 2"); assert.equal(result.pending, false); assert.equal(result.instance,"b".repeat(32));
  await page.evaluate(() => {
    f.rejects.at(-1)(new Error("retired instance rejection"));
    f.update(state("only",0,999,999));
  });
  await page.waitForTimeout(0);
  result = await page.evaluate(() => f.view());
  assert.equal(result.label, "02 · Fixture 2"); assert.equal(result.job,"job-"+"3".repeat(32)); assert.equal(result.mediaRevision,3);
  report.cases.push("new_instance_rebases_but_retired_instance_and_transport_rejection_do_not");

  // Cleanup must invalidate every late promise and revision baseline. A new
  // node using this container can legitimately have the original instance ID.
  await page.evaluate(() => {
    f.choose(0); const reject = f.rejects.at(-1); f.controller.cleanup();
    f.controller = widget.default(f.header,f.props(state("only",0,0,1)));
    f.initialSelector = f.header.querySelector(".hmb-seedance-shot__select"); reject(new Error("deleted node rejection"));
  });
  await page.waitForTimeout(0);
  result = await page.evaluate(() => f.view());
  assert.equal(result.label, "Only"); assert.equal(result.revision,0); assert.equal(result.pending,false);
  assert.equal(result.projectUnchanged,true); assert.equal(result.videoUnchanged,true);
  await page.evaluate(() => f.cleanup());
  report.cases.push("cleanup_recreate_has_fresh_authority_and_rejects_old_pending_promise");

  // Five rapid choices publish only the first request and then the final choice
  // against the ACK's new revision; intermediate selections are never submitted.
  await page.evaluate(() => {
    window.f = makeFixture(state("only",0,1,1));
    for (let n=1;n<=5;n++) f.choose(n);
  });
  result = await page.evaluate(() => ({ view: f.view(), writes: f.writes, queue: f.header.__hmbSeedanceQueuedShot }));
  assert.equal(result.writes.length,1); assert.equal(result.queue.key,"10000000-0000-4000-8000-000000000002\u001f10000000-0000-4000-8000-000000000007");
  await page.evaluate(() => {
    f.update(state("shot",1,2,2));
    for(let i=0;i<100;i++) f.update(state("shot",1,2,2));
  });
  result = await page.evaluate(() => ({view:f.view(),writes:f.writes}));
  assert.equal(result.writes.length,2); assert.equal(result.writes[1].shot.number,5);
  assert.equal(result.writes[1].selection_request.expected_revision,2); assert.equal(result.view.pending,true);
  await page.evaluate(() => { f.update(state("shot",5,3,3)); f.rejects[0](new Error("first request late rejection")); });
  await page.waitForTimeout(0);
  result = await page.evaluate(() => f.view());
  assert.equal(result.label,"05 · Fixture 5"); assert.equal(result.writes,2); assert.equal(result.pending,false);
  await page.evaluate(() => f.cleanup());
  report.cases.push("five_rapid_selections_coalesce_to_last_choice_after_first_ack_without_resubmission_loop");

  await page.evaluate(() => {
    window.f=makeFixture(state("shot",4,1,1));f.choose(1);f.choose(2);f.choose(0);
    f.update(state("shot",1,2,2));
  });
  result=await page.evaluate(()=>({view:f.view(),writes:f.writes}));
  assert.equal(result.writes.length,2);assert.equal(result.writes[1].selection_request.mode,"only");
  assert.equal(result.writes[1].selection_request.expected_revision,2);assert.equal(result.view.label,"Only · 적용 중");
  await page.evaluate(()=>f.update(state("only",0,3,3)));
  assert.equal((await page.evaluate(()=>f.view())).label,"Only");
  await page.evaluate(()=>f.cleanup());
  report.cases.push("rapid_queue_includes_explicit_only_as_final_authoritative_intent");

  await page.evaluate(()=>{
    window.f=makeFixture(state("only",0,1,1));f.choose(1);f.choose(5);
    const ack=state("shot",1,2,2);ack.shot_catalog.shots=ack.shot_catalog.shots.filter(row=>row.number!==5);f.update(ack);
  });
  result=await page.evaluate(()=>({view:f.view(),queue:Boolean(f.header.__hmbSeedanceQueuedShot),error:f.header.querySelector(".hmb-seedance-shot__status").textContent}));
  assert.equal(result.view.writes,1);assert.equal(result.queue,false);assert.equal(result.view.pending,false);
  assert.equal(result.view.label,"01 · Fixture 1");assert.match(result.error,/샷을 사용할 수 없습니다/);
  await page.evaluate(()=>{f.update(state("shot",1,2,3));});
  assert.equal((await page.evaluate(()=>f.view())).writes,1,"Restoring a removed queued UUID must not resurrect an automatic request.");
  await page.evaluate(()=>f.cleanup());
  report.cases.push("deleted_queued_uuid_is_not_submitted_or_resurrected_when_catalog_returns");

  await page.evaluate(()=>{
    const completed = state("shot", 1, 11, 11);
    completed.draft.source_completed = true;
    window.f=makeFixture(completed);f.commands=[];
    const parameter=document.createElement("div");parameter.dataset.parameterName="HMB_SEEDANCE_REFRESH_COMMAND";
    const carrier=document.createElement("div");parameter.append(carrier);f.node.append(parameter);
    f.bridge=widget.default(carrier,{value:{schema:"hmb-seedance-refresh-command",version:1},onChange(command){f.commands.push(clone(command));return Promise.resolve();}});
    if(!widget.hmbSeedanceRequestDraftFinal(f.header))throw Error("Expected the current Draft's command to be available");
  });
  await page.waitForFunction(()=>f.commands.length===1,{},{timeout:3000});
  result=await page.evaluate(()=>({view:f.view(),command:f.commands[0]}));
  assert.equal(result.command.action,"finalize_draft");assert.equal(result.view.mode,"shot");assert.equal(result.view.revision,11);
  assert.equal(result.view.writes,0);assert.equal(Object.hasOwn(result.command,"execution_mode"),false);
  assert.equal(Object.hasOwn(result.command,"selection_request"),false);assert.equal(Object.hasOwn(result.command,"shot"),false);
  await page.evaluate(()=>{f.bridge.cleanup();f.cleanup();});
  report.cases.push("draft_command_uses_retained_bridge_without_publishing_or_changing_execution_mode");

  await page.clock.install();
  await page.evaluate(()=>{window.f=makeFixture(state("only",0,1,1));f.choose(1);f.choose(5);});
  await page.clock.fastForward(10_001);
  result=await page.evaluate(()=>({view:f.view(),queue:Boolean(f.header.__hmbSeedanceQueuedShot),error:f.header.querySelector(".hmb-seedance-shot__status").textContent}));
  assert.equal(result.queue,false);assert.equal(result.view.pending,false);assert.equal(result.view.writes,1);
  assert.equal(result.view.label,"Only");assert.match(result.error,/응답/);
  await page.evaluate(()=>{f.rejects[0](new Error("late timeout rejection"));f.update(state("shot",2,2,2));});
  assert.match(await page.evaluate(()=>f.header.querySelector(".hmb-seedance-shot__status").textContent),/응답/,
    "A different Shot's late authoritative update does not confirm the timed-out target.");
  await page.evaluate(()=>{f.header.__hmbSeedanceShotChangeError="Separate actual save failure";f.update(state("shot",1,3,3));});
  result=await page.evaluate(()=>({error:f.header.__hmbSeedanceModeSelectionError,actualError:f.header.__hmbSeedanceShotChangeError,view:f.view()}));
  assert.equal(result.error,undefined,"A higher revision for the exact timed-out target confirms that selection.");
  assert.equal(result.actualError,"Separate actual save failure","Confirming a selection must not clear an unrelated actual failure.");
  assert.equal(result.view.label,"01 · Fixture 1");
  await page.evaluate(()=>f.cleanup());
  report.cases.push("ack_timeout_clears_request_queue_without_retry_and_late_rejection_is_inert");
  report.cases.push("late_exact_target_ack_clears_only_its_timeout_notice_and_keeps_other_errors");

  await page.evaluate(()=>{window.f=makeFixture(state("only",0,1,1));f.choose(1);});
  await page.clock.fastForward(10_001);
  await page.evaluate(()=>{
    f.update(state("only",0,1,1,{execution_mode_instance:instanceB}));
    f.header.__hmbSeedanceModeSelectionError="New instance actual error";
    f.update(state("shot",1,50,50));
  });
  result=await page.evaluate(()=>({error:f.header.__hmbSeedanceModeSelectionError,view:f.view()}));
  assert.equal(result.error,"New instance actual error");assert.equal(result.view.instance,"b".repeat(32));
  await page.evaluate(()=>{
    const old=f.controller;f.controller.cleanup();old.update(f.props(state("shot",1,51,51)));
    window.deletedView={empty:f.header.innerHTML==="",baselineGone:!f.header.__hmbSeedanceModeBaseline};f.node.remove();
  });
  assert.deepEqual(await page.evaluate(()=>deletedView),{empty:true,baselineGone:true});
  report.cases.push("new_instance_errors_survive_old_ack_and_deleted_controller_does_not_remount");

  await page.evaluate(() => {
    const container = document.createElement("section");
    container.id = "kling-source-tabs";
    container.style.minHeight = "280px";
    const fixture = document.createElement("div");
    fixture.className = "react-flow__node";
    fixture.innerHTML = '<div class="flex-shrink-0 overflow-hidden" style="min-height:280px" data-audio-slot><div data-parameter-name="kling_audio_source"></div></div><div data-parameter-name="reference_images" style="height:35px">Reference Images</div>';
    fixture.querySelector('[data-parameter-name="kling_audio_source"]').append(container);
    document.body.append(fixture);
    const props = { parameterName: "kling_audio_source", value: "stock", onChange(value) {
      window.klingAudioChanges.push(value);
      window.klingAudioTabs.update({ ...props, value });
    } };
    window.klingAudioChanges = [];
    window.klingAudioTabs = widget.default(container, props);
  });
  const klingAudioTabs = page.locator("#kling-source-tabs");
  const tabEcho = await klingAudioTabs.evaluate(host => {
    const observer = new MutationObserver(() => {});
    observer.observe(host, {attributes:true, childList:true, subtree:true});
    for (let i=0; i<20; i++) window.klingAudioTabs.update({value:"stock"});
    const writes = observer.takeRecords().length;
    observer.disconnect();
    const first = host.querySelector('[role="tab"]');
    first.setAttribute("aria-selected", "false");
    window.klingAudioTabs.update({value:"stock"});
    return {writes, repaired:first.getAttribute("aria-selected")};
  });
  assert.deepEqual(tabEcho,{writes:0,repaired:"true"});
  const klingAudioSlot = page.locator("[data-audio-slot]");
  assert.equal((await klingAudioSlot.boundingBox()).height, 34);
  assert.equal((await klingAudioTabs.boundingBox()).height, 34);
  const stock = klingAudioTabs.getByRole("tab", { name: "기본 Audio" });
  const library = klingAudioTabs.getByRole("tab", { name: "HMB Sound Library" });
  assert.equal(await stock.getAttribute("aria-selected"), "true");
  await library.click();
  assert.equal(await library.getAttribute("aria-selected"), "true");
  await stock.click();
  assert.equal(await stock.getAttribute("aria-selected"), "true");
  assert.deepEqual(await page.evaluate(() => window.klingAudioChanges), ["sound_library", "stock"]);
  // Desktop returns void, then emits parameter updates after the SDK round trip.
  await page.evaluate(() => {
    window.klingAudioTabs.update({
      onChange(value) { window.klingAudioChanges.push(value); },
    });
    window.klingAudioTabs.update({ value: undefined });
  });
  assert.equal(await stock.getAttribute("aria-selected"), "true");
  await library.click();
  await page.evaluate(() => {
    window.klingAudioTabs.update({ value: "stock" });
    window.klingAudioTabs.update({ disabled: false });
  });
  assert.equal(await stock.isDisabled(), true);
  assert.equal(await library.isDisabled(), true);
  await page.evaluate(() => window.klingAudioTabs.update({ value: "sound_library" }));
  assert.equal(await library.getAttribute("aria-selected"), "true");
  assert.equal(await stock.isEnabled(), true);
  await stock.click();
  await page.evaluate(() => window.klingAudioTabs.update({ value: "stock" }));
  assert.deepEqual(await page.evaluate(() => window.klingAudioChanges), ["sound_library", "stock", "sound_library", "stock"]);
  await page.evaluate(() => window.klingAudioTabs.update({onChange: () => false}));
  await library.click();
  assert.equal(await stock.isEnabled(), true);
  assert.equal(await stock.getAttribute("aria-selected"), "true");
  report.cases.push("kling_audio_preserves_selection_and_waits_for_the_matching_sdk_echo");
  await page.evaluate(() => window.klingAudioTabs.cleanup());
  assert.equal(await klingAudioTabs.getByRole("tab").count(), 0);
  assert.equal((await klingAudioSlot.boundingBox()).height, 280);
  report.cases.push("kling_audio_tab_switch_sends_one_native_parameter_update");

  assert.deepEqual(errors,[]); assert.equal(report.external_requests,0);
  assert.equal(hash(fs.readFileSync(widgetPath)),report.widget_sha256);
  report.console_errors=errors; report.source_unchanged=true; report.passed=true;
} finally {
  await browser.close();
  const output=argument("--evidence-path");
  if(output){fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,JSON.stringify(report,null,2)+"\n");}
  process.stdout.write(JSON.stringify(report)+"\n");
}
