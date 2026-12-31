// Production-controller upload gating, immediate invalidation and persistent UI.
// Loopback fixture only: no Broker request, provider render or media upload.
import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
const library = process.env.HMB_TEST_LIBRARY || process.env.HMB_TEST_LIBRARY_ROOT || fileURLToPath(new URL("../../", import.meta.url));
const widgetPath = path.join(library, "widgets/HMBColorLUTLibraryWidget.js");
const { hmbColorLUTState, hmbColorLUTCommand, hmbRenderColorLUTWidget } = await import(pathToFileURL(widgetPath).href);

const catalog = { schema: "hmb-shot-routing-catalog", version: 1, publisher_instance_uuid: "asset-owner", channel_uuid: "channel-one",
  generation: 1, metadata_sha256: "a".repeat(64), shots: [1,2,3,4,5].map(number => ({ shot_uuid: `shot-${number}`, number, name: `e201s00${number}c001__`, revision: 1 })) };
const value = { shot_catalog: catalog, shot: { channel_uuid: "channel-one", shot_uuid: "shot-1" }, settings: { enabled: true, precision_version: 2 },
  web_upload: { enabled: true, phase: "ready", reason: "본인 소유 샷 보정 영상 준비됨" } };
assert.equal(hmbColorLUTState(value).web_upload.enabled, true);
assert.equal(hmbColorLUTState({ ...value, shot: {} }).web_upload.enabled, false, "Only cannot enable a web upload");
const manual = { ...value, shot: {}, project_id: "superwings12", manual_project: { id: "superwings12", name: "슈퍼윙즈12" },
  upload_group_status: "confirmed", upload_group: { id: "grp-fixture", name: "서울" },
  manual_episode: "e202", upload_episodes: ["e201", "e202"],
  manual_project_display_name: "superwings12",
  upload_projects: [{ id: "superwings12", name: "슈퍼윙즈12", display_name: "superwings12" },
    { id: "katuri8", name: "까투리8", display_name: "Katuri8" }],
  source: { path: "C:/synthetic/11-12.mp4", name: "11-12.mp4" }, result: {} };
assert.equal(hmbColorLUTState(manual).web_upload.enabled, true, "Only with explicit server project can upload original before final export");
const mybox = { ...manual, project_id: "my-box", manual_project: { id: "my-box", name: "My Box" },
  manual_episode: "",
  upload_projects: [...manual.upload_projects, { id: "my-box", name: "My Box" }] };
assert.equal(hmbColorLUTState(mybox).web_upload.enabled, true);
assert.equal(hmbColorLUTState({ ...mybox, upload_projects:[
  ...Array.from({length:100},(_,i)=>({id:"project-"+i,name:"Project "+i})), mybox.manual_project
]}).web_upload.enabled,true,"The authorized private destination follows a full public catalog");
assert.equal(hmbColorLUTState({ ...manual, upload_projects: [] }).web_upload.enabled, false);
assert.equal(hmbColorLUTCommand("upload_web", value).action, "upload_web");
const localFFV1 = { ...manual, manual_project: {}, upload_projects: [],
  output: { codec: 'ffv1', manual_output_enabled: true, path: 'C:/synthetic/local-final.mkv' } };
const bound = { ...value, project_id: manual.project_id, project: { name: manual.manual_project.name },
  project_display_name: "superwings12", source: { ...manual.source, ...value.shot }, upload_projects: manual.upload_projects };
const noDestination = { ...manual, manual_project: {}, manual_episode: "", upload_projects: [], project_id: "", upload_episodes: [] };
for (const state of [value, manual, mybox, bound, localFFV1, noDestination]) {
  const markup = hmbRenderColorLUTWidget(state);
  assert.doesNotMatch(markup, /data-(?:group-select|group-fixed|group-choice|project|episode)(?=[\s=>])|data-action="upload_web"/);
  assert.equal(markup.match(/data-action="export"/g)?.length, 1, "One footer action controls the upload flow");
}

const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch { try { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); } catch {} }
const executablePath = process.env.HMB_COLOR_LUT_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
if (!playwright || !fs.existsSync(executablePath)) {
  console.log("Color LUT upload widget contract: PASS; browser interaction not run (optional runtime unavailable)");
  process.exit(0);
}
const source = fs.readFileSync(widgetPath);
const html = `<!doctype html><meta charset="utf-8"><style>body{margin:0}#widget{width:1180px;height:920px}</style><div id="widget"></div><script type="module">
import mount from '/widget.js';window.publications=[];window.commands=[];window.state=${JSON.stringify(value)};
window.props=()=>({value:window.state,onChange:v=>window.publications.push(v),onCommand:v=>window.commands.push(JSON.parse(v))});
window.controller=mount(document.getElementById('widget'),window.props());window.ready=true;</script>`;
const server = http.createServer((req,res) => { res.setHeader("Content-Type", req.url === "/widget.js" ? "text/javascript; charset=utf-8" : "text/html; charset=utf-8");res.end(req.url === "/widget.js" ? source : html); });
await listenBrowserSafeLoopback(server);
let browser;
try {
  browser = await playwright.chromium.launch({ executablePath, headless:true, args:["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"] });
  const page = await browser.newPage({viewport:{width:1250,height:1000}});
  page.setDefaultTimeout(7000);
  const errors=[]; page.on("pageerror", error => errors.push(error.message));
  await page.goto(`http://127.0.0.1:${server.address().port}`);
  await page.waitForFunction(()=>window.ready);
  const outputButton = page.locator('[data-action="export"]');
  const picker = page.locator(".hmb-lut-picker");
  const project = picker.locator("[data-project]"), episode = picker.locator("[data-episode]");
  const send = picker.locator("[data-upload]");
  const groups = picker.locator("[data-group-select]");
  const setState = (state, revision) => page.evaluate(({ state, revision }) => {
    window.state = { ...state, revision };
    window.controller.update(window.props());
  }, { state, revision });
  const last = action => page.evaluate(key => window.commands.findLast(c => c.action === key), action);
  const writes = () => page.evaluate(() => window.commands.filter(c => ["export", "export_upload", "upload_web"].includes(c.action)).length);
  const actionCount = action => page.evaluate(key => window.commands.filter(c => c.action === key).length, action);
  const opened = new Set();
  const open = async () => {
    const prepares = await actionCount("refresh_upload_projects");
    const before = await writes();
    assert.ok(await outputButton.isEnabled(), "A valid source can open the destination picker");
    await outputButton.click();
    assert.ok(await picker.isVisible());
    assert.equal(await actionCount("refresh_upload_projects"), prepares + 1, "Exactly one preparation per open");
    const request = await last("refresh_upload_projects");
    assert.ok(request.picker_open && request.picker_id && !opened.has(request.picker_id), "Each new dialog has its own identity");
    opened.add(request.picker_id);
    assert.equal(await writes(), before, "Choosing a destination must not send a video");
    assert.equal(await page.locator("#widget [data-action=upload_web], #widget [data-project], #widget [data-group-select], #widget [data-episode]").count(), 0);
  };
  const dismiss = async () => {
    const stops = await actionCount("dismiss_upload_picker");
    const before = await writes();
    await picker.locator("footer [data-dismiss]").click();
    assert.equal(await picker.count(), 0);
    assert.equal(await writes(), before, "Cancel must not send a video");
    assert.equal(await actionCount("dismiss_upload_picker"), stops + 1);
    assert.equal((await last("dismiss_upload_picker")).picker_id, (await last("refresh_upload_projects")).picker_id);
  };
  const addName = async name => {
    await picker.locator(".manual input").fill(name);
    await picker.locator(".manual button").click();
    assert.equal(await picker.locator("output").textContent(), name + "__");
  };
  const submit = async name => {
    const stops = await actionCount("dismiss_upload_picker");
    const before = await writes();
    assert.ok(await send.isEnabled());
    // Keep the old element to simulate a queued second click after dismissal.
    await send.evaluate(el => { el.click(); el.click(); });
    assert.equal(await picker.count(), 0);
    assert.equal(await writes(), before + 1, "Only one command per confirmation");
    assert.equal(await actionCount("dismiss_upload_picker"), stops, "Confirmation hands preparation to the exporter");
    const sent = await last("export_upload");
    assert.equal(sent.picker_id, (await last("refresh_upload_projects")).picker_id);
    assert.deepEqual([sent.cut_scope, sent.cut_name, sent.state.source.path], ["source", name + "__", manual.source.path]);
    return sent;
  };
  const confirmUpload = async () => {
    await open();
    await addName("e202s017c001");
    return submit("e202s017c001");
  };
  assert.ok(await page.locator("[data-cut-copy]").isVisible());
  assert.ok(!await outputButton.isVisible());
  await page.locator('[data-cut-tab="upload"]').click();
  assert.ok(!await page.locator("[data-cut-copy]").isVisible());
  await page.locator("[data-cut-scope]").selectOption("source");
  assert.equal(await outputButton.isDisabled(), true, "No source video");
  assert.equal(await actionCount("refresh_upload_projects"), 0, "Changing tabs or scope must not start a broker check");
  assert.equal(await actionCount("refresh_cut_jobs"), 0);
  assert.equal(await page.locator('[data-lut-shot-number]').count(), 0);
  const checks=await page.evaluate(()=>{
    const original=state, proof={channel_uuid:'channel-one',shot_uuid:'shot-1'};
    const marks=[];
    const view=(shot,publication,phase='complete',status='idle')=>{
      window.state={...original,revision:marks.length+1,shot,status:{phase:status},web_upload:{enabled:true,phase,published_shot:publication}};
      controller.update(props());
      const select=document.querySelector('[data-shot-selector]');
      marks.push([select.selectedOptions[0]?.textContent,select.title]);
    };
    view(original.shot,proof);view(original.shot,{...proof,shot_uuid:'shot-2'});view(original.shot,proof,'uploading');
    view(original.shot,proof,'complete','error');view({},proof);view(original.shot,null,'ready');
    return marks;
  });
  assert.equal(checks[0][0], "Binding");
  assert.equal(checks[4][0], "Only");
  assert.deepEqual(checks.map(([, title]) => title), ["웹 게시 완료", "", "", "", "", ""]);
  const canvas=await page.locator('[data-preview]').evaluate(el => (window.originalCanvas=el,true));
  // Existing ambiguous / post-processing records take priority. A new export
  // must never be triggered by recovery or by a repeated click while pending.
  for (const [revision, phase] of [[48, "unknown"], [52, "media_retry"]]) {
    await setState({ ...bound, web_upload: {enabled:true, phase} }, revision);
    const before = await writes();
    await outputButton.click();
    await outputButton.dispatchEvent("click");
    assert.equal(await writes(), before + 1);
    assert.equal(await picker.count(), 0);
    const action = await last("upload_web");
    assert.equal(action.cut_scope, "source");
    assert.equal(action.check_only, phase === "unknown");
    assert.equal(action.repair_only, phase === "media_retry");
    assert.equal(await outputButton.isDisabled(), true);
    assert.equal(await last("export_upload"), undefined);
  }
  await setState({ ...bound, web_upload:{enabled:false,phase:"uploading"} }, 54);
  assert.ok(await outputButton.isDisabled());
  await setState({ ...bound, web_upload:{enabled:false,phase:"complete"} }, 56);
  assert.equal(await writes(), 2);
  // Check both local-save controls before any host echo. A retained path alone
  // must not authorize a save after the artist turns manual output back off.
  const manualOutput = page.locator("[data-manual-output]");
  const outputPath = page.locator("[data-output-path]");
  const localSave = page.locator("[data-export-local]");
  const localHEVC = {codec:"hevc10", manual_output_enabled:true, path:"C:/synthetic/local-final.mov"};
  for (const [revision, output] of [[70, localHEVC], [90, localFFV1.output]]) {
    const ffv1 = output.codec === "ffv1";
    const save = ffv1 ? outputButton : localSave;
    await setState({...manual, output:{codec:output.codec}}, revision);
    assert.equal(await manualOutput.isChecked(), false);
    assert.ok(await outputPath.isDisabled());
    assert.ok(await save.isVisible());
    assert.ok(await save.isDisabled(), output.codec + " save must start disabled with manual output off");
    assert.equal(await save.textContent(), "지정경로 저장");
    const before = await writes();
    await manualOutput.check();
    assert.ok(await outputPath.isEnabled());
    assert.ok(await save.isEnabled());
    if (!ffv1) {
      assert.ok(await outputButton.isDisabled());
      await outputButton.dispatchEvent("click");
      assert.equal(await picker.count(), 0);
    }
    await save.click();
    assert.ok(await outputPath.evaluate(el => document.activeElement === el));
    assert.equal(await writes(), before);
    await outputPath.fill(output.path);
    assert.ok(await save.isEnabled(), "Typing a destination enables save before blur");
    await outputPath.fill("   ");
    assert.ok(await save.isEnabled());
    await save.dispatchEvent("click");
    assert.equal(await writes(), before);
    await outputPath.fill(output.path);
    if (!ffv1) assert.ok(await outputButton.isDisabled());
    await save.click();
    assert.equal(await picker.count(), 0, "Local save never opens the upload picker");
    assert.equal(await writes(), before + 1);
    const saved = await page.evaluate(() => window.commands.at(-1));
    assert.equal(saved.action, "export");
    assert.deepEqual(saved.state.output, output);
    assert.equal(saved.cut_scope, "source");
    assert.equal(saved.local_only, true);
    await manualOutput.uncheck();
    assert.ok(await outputPath.isDisabled());
    assert.ok(await save.isDisabled(), "Turning manual output off disables save again");
    await save.dispatchEvent("click");
    assert.equal(await writes(), before + 1, "A queued click after disabling manual output cannot save");
    if (!ffv1) { await open(); await dismiss(); }
  }
  for (const [revision, phase] of [[105,"unknown"], [107,"media_retry"]]) {
    await setState({...bound, output:localHEVC, web_upload:{enabled:true,phase}}, revision);
    const count = await writes();
    assert.ok(await outputButton.isDisabled());
    await outputButton.dispatchEvent("click");
    assert.equal(await writes(), count);
  }
  await setState(manual, 110);
  assert.equal(await outputButton.textContent(), "업로드");
  await setState({ ...manual, output:localHEVC, web_upload:{enabled:false,phase:"offline",reason:"브로커가 응답하지 않습니다."} }, 111);
  assert.ok(await localSave.isEnabled(), "Local save survives a disconnected broker");
  await setState(manual, 112);
  await open();
  assert.equal(await project.inputValue(), "superwings12");
  assert.equal(await episode.inputValue(), "e202");
  assert.equal(await project.locator('option[value="my-box"]').count(), 0, "Do not invent an unauthorized private project");
  assert.equal(await project.locator('option[value="katuri8"]').textContent(), "Katuri8");
  await dismiss();
  assert.equal(await last("export_upload"), undefined);
  await confirmUpload();
  for (const [index, language] of ['ko','en'].entries()) {
    await page.evaluate(({manual,language,revision})=>{window.state={...manual,language,revision};window.controller.update(window.props());},
      {manual,language,revision:112+index});
    assert.equal(await outputButton.textContent(),'업로드');
    for (const width of [430, 760, 1185, 1800]) {
      await page.locator('#widget').evaluate((el, width) => el.style.width = `${width}px`, width);
      assert.equal(await page.locator(".cl-output [data-group], .cl-output [data-group-select], .cl-output [data-project], .cl-output [data-episode], .cl-output [data-action=upload_web]").count(), 0);
      const fit = await outputButton.evaluate(el => ({width:el.clientWidth, content:el.scrollWidth,
        outerWidth:el.getBoundingClientRect().width, rowWidth:el.closest('.cl-file-actions').getBoundingClientRect().width}));
      assert.ok(fit.content <= fit.width, `Output label fits at ${width}/${language}`);
      assert.ok(fit.outerWidth>=180 && Math.abs(fit.outerWidth-fit.rowWidth)<1,`Output action occupies the color-copy slot at ${width}/${language}`);
    }
  }
  await setState(noDestination, 115);
  assert.equal(await outputButton.textContent(), "업로드");
  await open();
  assert.equal(await project.inputValue(), "");
  assert.ok(await send.isDisabled());
  const noProjectWrites = await writes();
  await send.dispatchEvent("click");
  assert.equal(await writes(), noProjectWrites, "Missing destination cannot silently become a local export");
  await dismiss();
  await page.evaluate(local=>{window.state={...local,revision:116};window.controller.update(window.props());},localFFV1);
  assert.equal(await outputButton.textContent(),'지정경로 저장');
  assert.equal(await outputButton.isEnabled(),true,'FFV1 remains a local export without a project');
  assert.match(await outputButton.getAttribute('title'),/FFV1.*로컬.*무손실/);
  await outputButton.click();
  assert.deepEqual(await page.evaluate(()=>{const command=window.commands.at(-1);return {action:command.action,output:command.state.output,source:command.state.source.path};}),
    {action:'export',output:localFFV1.output,source:localFFV1.source.path},'FFV1 keeps the local export action, authored path and source');
  await page.evaluate(local=>{window.state={...local,language:'en',revision:118};window.controller.update(window.props());},localFFV1);
  assert.equal(await outputButton.textContent(),'지정경로 저장');
  assert.match(await outputButton.getAttribute('title'),/FFV1.*로컬.*무손실/);
  await page.evaluate(manual=>{window.state={...manual,revision:119};window.controller.update(window.props());},manual);
  if (process.env.HMB_LUT_UPLOAD_UI_CAPTURE) {
    await page.locator('#widget').evaluate(el => el.style.width = '760px');
    await page.locator('.cl-output').screenshot({path:process.env.HMB_LUT_UPLOAD_UI_CAPTURE});
  }
  assert.equal(await page.locator('[data-source]').textContent(), "11-12.mp4");
  await open();
  assert.ok(await project.isEnabled());
  assert.ok(await groups.isHidden(), "The artist's group requires no extra choice");
  await project.selectOption("katuri8");
  const selection = await last("select_upload_project");
  assert.equal(selection.project_id, "katuri8");
  assert.equal(selection.state.source.path, manual.source.path);
  assert.ok(await send.isDisabled(), "No submission before the selected project is acknowledged");
  const katuri = { ...manual, project_id:"katuri8", manual_project:manual.upload_projects[1], manual_project_display_name:"Katuri8",
    manual_episode:"", upload_episodes:[] };
  await setState(katuri, 121);
  assert.equal(await project.inputValue(), "katuri8");
  const lookup = { ...katuri, upload_episodes:["e201", "e203"] };
  await setState(lookup, 126);
  assert.ok(await episode.isEnabled());
  assert.equal(await episode.evaluate(el => el.tagName), "SELECT");
  assert.deepEqual(await episode.locator("option").evaluateAll(rows => rows.filter(row => row.value).map(row => row.value)), ["e201", "e203"]);
  await episode.selectOption("e203");
  const chosen = await last("select_upload_episode");
  assert.deepEqual([chosen.project_id, chosen.episode], ["katuri8", "e203"]);
  const approved = { ...lookup, manual_episode:"e203",
    cgt_shots:[{name:"e203s011c001__", episode:"e203", artist:"Fixture", status:"Work"}] };
  await setState(approved, 128);
  assert.equal(await episode.inputValue(), "e203");
  assert.ok(await last("refresh_cut_jobs"), "Public selection requests the CGT assignment list");
  await setState(manual, 118);
  assert.equal(await project.inputValue(), "katuri8", "An old host response cannot restore the previous project");
  await setState({ ...approved, upload_episodes:["e201"], upload_episodes_status:"partial" }, 129);
  assert.equal(await episode.inputValue(), "e203", "An incomplete list preserves a saved episode");
  await episode.selectOption("e201");
  const changed = await last("select_upload_episode");
  assert.deepEqual([changed.project_id, changed.episode], ["katuri8", "e201"]);
  await dismiss();

  // Private project authorization comes from the server listing. It is never a
  // separate destination button, and a public episode must not follow it.
  const privateAvailable = { ...manual, upload_projects:mybox.upload_projects };
  await setState(privateAvailable, 135);
  await open();
  await addName("e202s016c001");
  await page.evaluate(() => window.controller.update({...window.props(), onCommand:raw=>{
    window.commands.push(JSON.parse(raw));
    return Promise.reject(new Error("Fixture transport offline"));
  }}));
  await project.selectOption("my-box");
  await page.waitForFunction(() => !document.querySelector(".hmb-lut-picker [data-project]").disabled);
  assert.equal(await project.inputValue(), "superwings12");
  assert.ok(await send.isDisabled(), "A failed request must not send to the earlier project");
  assert.equal(await picker.locator("output").textContent(),"e202s016c001__", "Preserve the draft on failure");
  await dismiss();
  await setState(privateAvailable, 137);
  await open();
  assert.equal(await project.locator('option[value="my-box"]').textContent(), "마이박스");
  await project.selectOption("my-box");
  assert.equal((await last("select_upload_project")).project_id, "my-box");
  assert.ok(await send.isDisabled());
  await setState({ ...mybox, upload_destination_readonly:true }, 140);
  assert.equal(await project.inputValue(), "my-box");
  assert.ok(await episode.isHidden(), "A private upload does not use an episode");
  assert.ok(await groups.isHidden());
  await addName("e202s016c001");
  const privateUpload = await submit("e202s016c001");
  assert.deepEqual(privateUpload.expected_upload_target, {project_id:"my-box",group_id:"grp-fixture",episode:""});
  assert.deepEqual([privateUpload.state.manual_project.id, privateUpload.state.manual_episode], ["my-box", ""]);

  await setState(bound, 150);
  await open();
  assert.equal(await project.locator('option[value="my-box"]').count(), 0);
  assert.equal(await project.locator('option[value="katuri8"]').count(), 0, "Bound uploads cannot switch to an unrelated public project");
  assert.equal(await project.inputValue(), bound.project_id);
  await dismiss();
  await setState({ ...bound, upload_projects:mybox.upload_projects }, 155);
  await open();
  assert.equal(await project.locator('option[value="my-box"]').textContent(), "마이박스");
  await project.selectOption("my-box");
  assert.ok(await episode.isHidden());
  const boundCopy = await submit("e201s001c001");
  assert.equal(boundCopy.cut_destination, "my-box");
  assert.deepEqual([boundCopy.state.project_id, boundCopy.state.shot.shot_uuid], [bound.project_id, bound.shot.shot_uuid],
    "Private export does not detach the working shot");
  const admin = {...manual, upload_group_selectable:true, upload_group_status:'unassigned',
    upload_groups:[{id:'ungrouped',name:''},{id:'grp-seoul',name:'서울'},{id:'grp-gwangju',name:'광주'}], upload_group:{id:'ungrouped',name:''}};
  const owner = 'a'.repeat(64);
  const restored = hmbColorLUTState({...admin,manual_group_id:'grp-seoul',manual_group_owner:owner});
  assert.equal(restored.manual_group_id,'grp-seoul');
  assert.equal(restored.manual_group_owner,owner,'Account-scoped group restoration survives widget round-trips');
  await setState(admin, 160);
  await open();
  assert.deepEqual(await groups.locator("option").allTextContents(), ["미분류", "서울", "광주"]);
  assert.equal(await groups.inputValue(), "ungrouped");
  await groups.selectOption("grp-seoul");
  assert.equal((await last("select_upload_group")).group_id, "grp-seoul");
  assert.ok(await send.isDisabled(), "A group change retires the previous destination");
  const seoul = { ...admin, manual_group_id:"grp-seoul", upload_group_status:"confirmed", upload_group:{id:"grp-seoul",name:"서울"} };
  await setState({ ...seoul, upload_destination_readonly:true }, 164);
  assert.equal(await groups.inputValue(), "grp-seoul");
  await addName("e202s017c001");
  const beforeBlocked = await writes();
  assert.ok(await send.isDisabled(), "A read-only group picker may browse, but never send");
  await send.dispatchEvent("click");
  assert.equal(await writes(), beforeBlocked);
  await project.selectOption("katuri8");
  assert.equal((await last("select_upload_project")).group_id, "grp-seoul");
  const withProject = { ...seoul, upload_destination_readonly:false, manual_project:katuri.manual_project,
    project_id:"katuri8", manual_episode:"", upload_episodes:["e202"] };
  await setState(withProject, 167);
  await episode.selectOption("e202");
  assert.equal((await last("select_upload_episode")).group_id, "grp-seoul");
  for (const action of ["select_upload_group", "select_upload_project", "select_upload_episode"]) {
    assert.equal((await last(action)).picker_id, (await last("refresh_upload_projects")).picker_id);
  }
  const authorized = { ...withProject, manual_episode:"e202" };
  await setState(authorized, 170);
  await dismiss();
  await setState(authorized, 174);
  const accepted = await confirmUpload();
  assert.deepEqual(accepted.expected_upload_target, {group_id:"grp-seoul",project_id:"katuri8",episode:"e202"});
  assert.deepEqual([accepted.state.upload_group.id, accepted.state.manual_project.id, accepted.state.manual_episode], ["grp-seoul", "katuri8", "e202"]);

  // A stale confirmation must never publish a different source.
  await setState(manual, 180);
  await open();
  await addName("e202s017c001");
  const priorStops = await actionCount("dismiss_upload_picker");
  const priorSend = await send.elementHandle();
  const priorCount = await writes();
  await setState({ ...manual, source:{ path:"C:/synthetic/change.mp4", name:"change.mp4", revision:"2" } }, 181);
  await priorSend.evaluate(el => el.click());
  assert.equal(await writes(), priorCount);
  if (await picker.count()) await dismiss();
  assert.equal(await actionCount("dismiss_upload_picker"), priorStops + 1);
  // Native select changes must repaint the action before any host echo.
  await page.evaluate(local=>{window.state={...local,output:{...local.output,codec:'hevc10'},revision:200};window.controller.update(window.props());},localFFV1);
  assert.equal(await outputButton.isDisabled(),true);
  const codec=page.locator('[data-codec]');
  await codec.selectOption('ffv1');
  assert.equal(await outputButton.textContent(),'지정경로 저장');
  assert.equal(await outputButton.isEnabled(),true,'FFV1 selection updates the local action immediately, without host.update');
  await outputButton.click();
  assert.equal(await page.evaluate(()=>window.commands.at(-1).action),'export');
  await codec.selectOption('hevc10');
  assert.equal(await outputButton.textContent(),'업로드');
  assert.equal(await outputButton.isDisabled(),true);
  await manualOutput.uncheck();
  assert.equal(await outputButton.isEnabled(),true,'Turning local mode off immediately restores the destination picker');
  await codec.selectOption('prores');
  assert.equal(await outputButton.textContent(),'업로드');
  assert.equal(await outputButton.isEnabled(),true);
  await page.evaluate(manual=>{window.state={...manual,revision:220};window.controller.update(window.props());},manual);
  await codec.selectOption('ffv1');
  assert.equal(await outputButton.textContent(),'지정경로 저장');
  assert.ok(await outputButton.isDisabled(), "Switching to FFV1 cannot bypass manual output being off");
  await codec.selectOption('hevc10');
  assert.equal(await outputButton.textContent(),'업로드');
  assert.equal(await outputButton.isEnabled(),true,'HEVC immediately keeps the selected project');
  await confirmUpload();
  await codec.selectOption('prores');
  await confirmUpload();
  // A slow eligibility GET must only delay confirmation. Keep the grouped shots
  // and edits alive across multiple retries, with no submission on recovery.
  const idle = {enabled:false, phase:"idle"};
  const beforeIdle = await actionCount("refresh_upload_projects");
  await setState({...bound, web_upload:idle}, 230);
  assert.equal(await page.locator("[data-upload-reason]").textContent(), "");
  assert.equal(await actionCount("refresh_upload_projects"), beforeIdle);
  const stops = await actionCount("dismiss_upload_picker");
  await open();
  const beforeProbe = await writes();
  assert.ok(await send.isDisabled(), "A linked source needs fresh eligibility before the first reply");
  await send.dispatchEvent("click");
  assert.equal(await writes(), beforeProbe);
  assert.match(await picker.locator("[role=status]").textContent(), /자격.*확인/);
  const grouped = picker.locator(".selection article");
  await picker.locator("tbody tr").nth(1).locator("button").click();
  await grouped.nth(1).locator("select").selectOption("1");
  await grouped.nth(1).locator("input").fill("e201s099c001__");
  const draftName = "e201_s001c001-s099c001__";
  const probeNotice = page.locator("[data-upload-reason]");
  for (const [revision, phase, expected] of [
    [231, "checking", /자격.*확인/], [232, "delayed", /늦어.*자동/],
    [233, "offline", /연결.*자동/], [234, "checking", /자격.*확인/],
  ]) {
    await setState({...bound,web_upload:{enabled:false,phase}}, revision);
    assert.ok(await send.isDisabled());
    assert.match(await probeNotice.textContent(), expected);
    assert.equal(await picker.locator("[role=status]").textContent(), await probeNotice.textContent());
    assert.equal(await picker.locator("footer b").textContent(), "1개 대표 · 1개 하위");
    assert.equal(await picker.locator("output").textContent(), draftName);
    await send.dispatchEvent("click");
    assert.equal(await writes(), beforeProbe);
  }
  const invalidSource = "현재 보정 영상의 Generator·Task·샷 정보가 일치하지 않습니다.";
  await setState({...bound, web_upload:{enabled:false,phase:"unavailable",source_blocked:true,reason:invalidSource}}, 235);
  assert.ok(await send.isDisabled(), "A rejected source must not close the picker or start encoding");
  assert.equal(await picker.locator("[role=status]").textContent(), invalidSource);
  assert.equal(await probeNotice.textContent(), invalidSource);
  await send.dispatchEvent("click");
  assert.equal(await picker.locator("output").textContent(), draftName);
  assert.equal(await writes(), beforeProbe);
  await setState(bound, 236);
  assert.equal(await probeNotice.textContent(), "");
  assert.equal(await picker.locator("[role=status]").textContent(), "");
  assert.ok(await send.isEnabled());
  assert.equal(await writes(), beforeProbe, "Recovery is read-only");
  await send.click();
  assert.equal(await writes(), beforeProbe + 1);
  assert.equal((await last("export_upload")).cut_name, draftName);
  assert.equal(await actionCount("dismiss_upload_picker"), stops);
  assert.equal(await actionCount("refresh_upload_projects"), beforeIdle + 1, "Updates do not start more checks");

  // The Generator may change after the final click, while the picker is closing.
  await setState({...bound,status:{phase:"error",message:invalidSource,upload_stage:"source"}}, 237);
  assert.ok(await outputButton.isEnabled(), "Retry still opens the picker");
  assert.ok(await probeNotice.isVisible());
  assert.equal(await probeNotice.textContent(), invalidSource);
  assert.equal(await probeNotice.getAttribute("data-probe"), "error");
  await setState({...bound,language:"ko",status:{phase:"error",message:"Unable to resolve the workflow data folder: internal detail",upload_stage:"workflow"}}, 238);
  assert.match(await probeNotice.textContent(), /워크플로 저장 폴더/);
  assert.doesNotMatch(await probeNotice.textContent(), /internal detail/);
  await setState({...bound,status:{phase:"working",message:"원본 영상 처리 중…"}}, 239);
  assert.equal(await probeNotice.textContent(), "");
  assert.equal(await writes(), beforeProbe + 1, "Never automatically resend a confirmed request");

  await setState({...manual,web_upload:{enabled:false,phase:"delayed",reason:"응답 지연 · 자동 재확인 중"}}, 240);
  await open();
  await addName("e202s018c001");
  assert.equal(await picker.locator("[role=status]").textContent(),"응답 지연 · 자동 재확인 중");
  assert.ok(await send.isDisabled());
  await setState(manual, 241);
  assert.equal(await episode.inputValue(), "e202");
  await submit("e202s018c001");

  await setState({...manual,web_upload:idle}, 250);
  await open();
  await addName("e202s019c001");
  assert.ok(await send.isDisabled(), "A saved Only target does not authorize an idle upload");
  await setState({...manual,web_upload:{enabled:false,phase:"delayed",reason:"창을 닫고 다시 열어 주세요."}}, 251);
  assert.equal(await picker.locator("[role=status]").textContent(), "창을 닫고 다시 열어 주세요.");
  await page.keyboard.press("Escape");
  await picker.waitFor({state:"detached"});
  assert.equal(await actionCount("dismiss_upload_picker"), stops + 1);
  await setState({...bound,web_upload:idle}, 252);
  await open();
  await setState({...bound,web_upload:{enabled:true,phase:"unknown"}}, 253);
  assert.ok(await send.isDisabled(), "A discovered receipt requires explicit recovery");
  assert.match(await picker.locator("[role=status]").textContent(), /업로드 상태 확인/);
  await dismiss();
  assert.equal(await outputButton.textContent(), "업로드 상태 확인");
  await setState({...bound,web_upload:idle}, 260);
  await open();
  const beforeDenied = await writes();
  await setState({...bound,web_upload:{enabled:false,phase:"auth_required",reason:"브로커 인증을 확인하세요."}}, 261);
  assert.match(await picker.locator("[role=status]").textContent(), /인증/);
  assert.ok(await send.isDisabled());
  await send.dispatchEvent("click");
  assert.equal(await writes(),beforeDenied);
  await dismiss();
  await open();
  assert.ok(await send.isDisabled(), "Reopening is allowed, but sign-in is still required");
  await setState(bound, 262);
  assert.ok(await send.isEnabled());
  await dismiss();
  assert.equal(await writes(),beforeDenied);
  assert.equal(await page.locator('[data-preview]').evaluate(el=>el===window.originalCanvas),true);
  // The footer keeps its DOM node and position from confirmation through cleanup.
  const beforeStops = await writes(), beforeDialogs = await actionCount("refresh_upload_projects");
  const idleBox = await outputButton.boundingBox();
  await outputButton.evaluate(el => { window.originalFooter = el; });
  const phases = ["encoding", "saving", "uploading", "publishing", "review", "checking"];
  for (const [index, stage] of phases.entries()) {
    const op = "cancel-" + stage;
    const activeState = {...bound, upload_operation:op, lut_activity:index < 2 ? "" : stage,
      status:index < 2 ? {phase:"working",message:stage} : {phase:"complete"},
      web_upload:{enabled:false,phase:index < 2 ? "ready" : "uploading"}};
    const rev = 270 + index*4;
    await setState(activeState,rev);
    assert.ok(await outputButton.evaluate(el=>el === window.originalFooter));
    assert.deepEqual(await outputButton.boundingBox(), idleBox);
    assert.equal(await outputButton.textContent(), "취소");
    assert.ok(await page.locator('[data-action="cancel"]').isHidden());
    if (stage === "publishing") {
      await page.evaluate(()=>window.controller.update({...window.props(),disabled:true}));
    }
    assert.ok(await outputButton.isEnabled());
    const clicks = await actionCount("cancel");
    await outputButton.evaluate(el=>{el.click();el.click();});
    assert.equal(await actionCount("cancel"), clicks+1);
    assert.equal((await last("cancel")).cancel_id, op);
    assert.equal(await outputButton.textContent(), "취소 중");
    assert.ok(await outputButton.isDisabled());
    await setState(activeState,rev+1); // a late progress echo cannot re-enable Cancel
    assert.equal(await outputButton.textContent(), "취소 중");
    await setState({...activeState, upload_cancelling:true},rev+2);
    assert.equal(await page.locator("[data-lut-activity]").getAttribute("data-stage"),"cancelling");
    await setState(bound,rev+3);
    assert.equal(await outputButton.textContent(), "업로드");
    assert.ok(await outputButton.isEnabled());
  }
  assert.equal(await writes(),beforeStops);
  assert.equal(await actionCount("refresh_upload_projects"),beforeDialogs);
  assert.equal(await picker.count(),0);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({result:"PASS",uploadCancelStages:phases,singleUpload:true,boundPrivateCopy:true,onlyExplicitProject:true,filenamePreserved:true,
    oneClickOneCommand:true,staleConfirmationRejected:true,immediateCodecSwitchWithoutHostEcho:true,
    prepareOnClickOnly:true,cancelStopsPreparation:true,probeRecoveryKeepsGrouping:true,onlyProbeRecovery:true,recoverExisting:true,webExportLabelFixed:true,localFFV1Preserved:true,manualOutputGate:true,retainedCanvas:true,realBrowser:true}));
} finally { if(browser)await browser.close();await new Promise(resolve=>server.close(resolve)); }
