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
  // A selected ImageAsset project is visible text. A legacy entry point with
  // no manual edit intent can still use its original My Box copy contract.
  assert.ok(await project.isHidden());
  assert.equal(await picker.locator("[data-fixed-project]").textContent(),bound.project_display_name);
  await dismiss();
  await page.evaluate(async value=>{
    const widget=await import("/widget.js");
    const state=widget.hmbColorLUTState(value);
    widget.hmbOpenLutShotPicker({container:document.getElementById("widget"),state,shots:[state.shot],
      onUpload:selection=>{window.legacyCopy=selection.destination;}});
  },{...bound,upload_projects:mybox.upload_projects});
  assert.equal(await project.locator('option[value="my-box"]').textContent(), "마이박스");
  await project.selectOption("my-box");
  assert.ok(await episode.isHidden());
  await send.click();
  assert.equal(await page.evaluate(()=>window.legacyCopy.cut_destination), "my-box");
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
  const verifiedProject = {...bound,upload_picker_manual:true,manual_project:manual.manual_project,
    upload_group:manual.upload_group,manual_episode:"e201",upload_episodes:["e201"]};
  await setState(verifiedProject, 236);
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
  await setState(verifiedProject, 262);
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
  // A linked edit may start with one composite Generator shot but it has the
  // same editable naming draft as Only. CGT is advisory, never a new binding.
  const group210 = "e210_s219c001-s220c001-s221c001-s222c001__";
  const singles = [218,219,220,221,222].map(n => "e210s" + n + "c001__");
  const shot2 = {channel_uuid:catalog.channel_uuid,shot_uuid:"shot-2"};
  const routeId = "hmbp2:0123456789abcdef01234567";
  const linked = {...bound, project_id:routeId, project:{id:routeId,name:"superwings12",root:"D:/synthetic/project"},
    shot:shot2, source:{...manual.source,...shot2},
    shot_catalog:{...catalog, generation:2, shots:catalog.shots.map((s,i)=>({...s,name:i===1?group210:singles[i]}))}};
  const jobs = singles.concat("e211s004c001__",group210).map(name => ({
    name, episode:name.slice(0,4), artist:"Fixture", status:"Work"
  }));
  const pick = name => picker.locator("tbody tr").filter({hasText:name}).locator("button");
  const shown = () => picker.locator("tbody td:first-child").allTextContents();
  const shotDraft = () => picker.locator("output").textContent();
  const clearAll = picker.locator("[data-clear]"), reload = picker.locator("[data-jobs-refresh]");
  const oldReads = await actionCount("refresh_cut_jobs"), beforeEdit = await writes();
  await setState(linked,300);
  await open();
  const pickerId = (await last("refresh_upload_projects")).picker_id;
  assert.ok(await send.isDisabled(),"Do not use previously verified source rights before the edit target is ready");
  assert.ok(await episode.isDisabled(),"Do not discard a premature choice during host preparation");
  const confirmed = {...linked,upload_picker_manual:true,manual_project:manual.manual_project,
    upload_group:manual.upload_group,manual_episode:"e210",upload_episodes:["e208","e210"],upload_episodes_status:"partial"};
  const reply = {...confirmed,cgt_shots_picker_id:pickerId,cgt_shots_status:"ready",cgt_shots:jobs,
    cgt_episodes:["e209","e210","e211"],upload_episodes:["e208","e210","e211"]};
  assert.equal(await actionCount("refresh_cut_jobs"),oldReads,"Opening a bound picker already starts the CGT query");
  assert.equal(await shotDraft(),group210);
  assert.equal(await grouped.count(),4);
  assert.equal(await picker.locator("footer b").textContent(),"1개 대표 · 3개 하위");
  assert.deepEqual((await shown()).sort(),singles);
  assert.ok(await grouped.first().locator("button").isEnabled(),"The parent can be removed without deleting its children");
  await setState({...confirmed,cgt_shots_picker_id:pickerId,cgt_shots_status:"loading"},301);
  assert.match(await picker.locator("[data-jobs-status]").textContent(),/조회 중/);
  await setState({...confirmed,cgt_shots_picker_id:pickerId,cgt_shots_status:"unavailable",cgt_shots:[]},302);
  assert.match(await picker.locator("[data-jobs-status]").textContent(),/연결 실패/);
  assert.ok(await send.isEnabled(),"An unavailable display catalog does not invalidate a verified upload");
  await reload.click();
  assert.equal(await actionCount("refresh_cut_jobs"),oldReads+1);
  assert.equal((await last("refresh_cut_jobs")).picker_id,pickerId);
  await setState(reply,303);
  assert.deepEqual((await shown()).sort(),singles,"No duplicate local, composite or CGT choices");
  assert.deepEqual(await episode.locator("option").evaluateAll(items=>items.map(item=>item.value)),["","e208","e210","e211"],"CGT-only e209 grants no upload rights");
  assert.equal(await episode.inputValue(),"e210");
  assert.equal(await shotDraft(),group210);
  await grouped.first().locator("select").selectOption("3");
  assert.equal(await shotDraft(),"e210_s220c001-s219c001-s221c001-s222c001__");
  await grouped.first().locator("button").click();
  assert.equal(await picker.locator("footer b").textContent(),"3개 대표 · 0개 하위");
  await grouped.first().locator("input").fill("e210s223c001");
  assert.ok(await pick(singles[1]).isEnabled(),"Rename frees the old name, even when it is the linked UUID");
  await pick(singles[1]).click();
  await grouped.first().locator("input").fill(group210);
  assert.ok(await send.isDisabled(),"Manual aggregate cannot hide duplicate constituents");
  await grouped.first().locator("input").fill("e210s223c001");
  await episode.selectOption("");
  await setState({...reply,manual_episode:"",cgt_shots_status:"truncated"},306);
  assert.equal(await episode.inputValue(),"","Keep an explicit All filter on late updates");
  assert.equal(await grouped.first().locator("input").inputValue(),"e210s223c001","Preserve in-progress input before blur");
  assert.match(await picker.locator("[data-jobs-status]").textContent(),/일부/);
  assert.equal(await picker.locator("tbody tr button").count(),0,"Choose an episode before listing CGT assignments");
  await episode.selectOption("e211");
  assert.deepEqual(await shown(),["e211s004c001__"],"Filter immediately, before the server reply");
  await pick("e211s004c001__").click();
  assert.ok(await send.isDisabled(),"A pending selection cannot send a mixed-episode draft");
  await setState({...reply,manual_episode:"e211"},310);
  assert.deepEqual(await shown(),["e211s004c001__"]);
  assert.ok(await send.isDisabled(),"Selecting an episode does not silently rename another episode's draft");
  await clearAll.click();
  assert.ok(await send.isDisabled());
  await picker.locator(".manual input").fill("custom");
  await picker.locator(".manual button").click();
  assert.equal(await shotDraft(),"e211_custom","An unnumbered name carries the selected episode");
  await clearAll.click();
  await pick("e211s004c001__").click();
  await setState({...reply,manual_episode:"e211"},311);
  assert.equal(await episode.inputValue(),"e211");
  assert.equal(await writes(),beforeEdit);
  const renamed = await submit("e211s004c001");
  assert.equal(renamed.state.shot.shot_uuid,shot2.shot_uuid);
  assert.equal(renamed.state.shot.name,group210);
  assert.deepEqual(renamed.expected_upload_target,{group_id:"grp-fixture",project_id:"superwings12",episode:"e211"});
  assert.equal(renamed.state.cgt_shots,undefined,"Transient CGT data must never enter persisted state or export commands");
  await setState(linked,315);
  await open();
  await setState({...linked,cgt_shots_picker_id:pickerId,cgt_shots:jobs,cgt_shots_status:"ready"},316);
  assert.equal(await episode.locator('option[value="e211"]').count(),0,"Ignore replies for the previous dialog");
  assert.equal(await shotDraft(),group210);
  await dismiss();
  await setState({...manual,manual_episode:"e210",upload_episodes:["e210"]},320);
  await open();
  await picker.locator(".manual input").fill(group210);
  await picker.locator(".manual button").click();
  assert.equal(await grouped.count(),4);
  assert.equal(await shotDraft(),group210);
  await grouped.nth(1).locator("select").selectOption("");
  assert.equal(await picker.locator("footer b").textContent(),"2개 대표 · 2개 하위");
  await dismiss();
  // A local timeline does not depend on the Generator's primary source, valid
  // broker credentials, or an open CGT picker. Only "Original" needs that path.
  const scope = page.locator("[data-cut-scope]");
  const editOnly = {...linked,source:{},output:{...localHEVC,path:"D:/synthetic/Edit.mov"},
    web_upload:{enabled:false,phase:"unavailable",source_blocked:true,reason:invalidSource},
    gallery:[{id:"edited",name:"Cut.mov",path:"D:/synthetic/Cut.mov",frames:90,fps:24}],
    timeline:[{id:"edited",b:2,e:40,mute:true},{id:"edited",b:50,e:78}]};
  const requestStart = await page.evaluate(()=>window.commands.length);
  await setState(editOnly,330);
  assert.ok(await localSave.isDisabled());
  assert.match(await probeNotice.textContent(),/영상.*불러/);
  await scope.selectOption("all");
  assert.ok(await localSave.isEnabled());
  assert.equal(await probeNotice.textContent(),"");
  await localSave.click();
  const fullSave = await last("export");
  assert.deepEqual([fullSave.local_only,fullSave.cut_scope,fullSave.state.output.path],[true,"all","D:/synthetic/Edit.mov"]);
  assert.deepEqual(fullSave.state.timeline.map(c=>[c.id,c.b,c.e,c.mute]),[["edited",2,40,true],["edited",50,78,false]]);
  assert.match(await probeNotice.textContent(),/처리/);
  await setState({...editOnly,status:{phase:"working",message:"Encoding original source…"}},332);
  assert.ok(await localSave.isDisabled());
  assert.match(await probeNotice.textContent(),/인코딩/);
  await setState({...editOnly,status:{phase:"error",message:"Choose a new .mov output in an existing folder."}},333);
  assert.ok(await localSave.isEnabled());
  assert.match(await probeNotice.textContent(),/새 .mov 파일/);
  await setState({...editOnly,timeline:[{id:"missing",b:1,e:4}]},334);
  assert.ok(await localSave.isDisabled());
  assert.match(await probeNotice.textContent(),/원본과 프레임/);
  await setState({...editOnly,source:{...editOnly.gallery[0],...shot2,grade_unavailable:"원본 보정 불가"}},335);
  await scope.selectOption("source");
  assert.ok(await localSave.isDisabled());
  assert.match(await probeNotice.textContent(),/보정 불가/);
  await scope.selectOption("clip");
  await page.locator(".ct-source").first().click();
  assert.ok(await localSave.isDisabled());
  assert.match(await probeNotice.textContent(),/컷을 선택/);
  await page.locator(".ct-clip").nth(1).click();
  assert.ok(await localSave.isEnabled());
  await outputPath.fill("");
  await localSave.click();
  assert.match(await probeNotice.textContent(),/경로/);
  await outputPath.fill("D:/synthetic/Cut2.mov");
  await localSave.click();
  const clipSave = await last("export");
  assert.deepEqual([clipSave.local_only,clipSave.cut_scope,clipSave.cut_index,clipSave.state.output.path],
    [true,"clip",1,"D:/synthetic/Cut2.mov"]);
  await page.evaluate(()=>window.controller.update({...window.props(),value:{...window.state,revision:350},
    onCommand:()=>Promise.reject(new Error("Synthetic transport error"))}));
  await localSave.click();
  assert.match(await probeNotice.textContent(),/요청을 전달/);
  assert.deepEqual(await page.evaluate(start=>window.commands.slice(start).map(c=>c.action),requestStart),["export","export"]);
  assert.equal(await picker.count(),0);
  // New hosts authorize the very same Only destination controls for a bound
  // timeline. A destination change must not mutate the edit or the Generator.
  const editUpload = {...editOnly,output:{codec:"hevc10"},web_upload:idle,
    gallery:editOnly.gallery.map(row=>({...row,shot_uuid:shot2.shot_uuid,shot_name:group210}))};
  await setState(editUpload,360);
  await scope.selectOption("source");
  assert.ok(await outputButton.isDisabled());
  await scope.selectOption("all");
  await setState({...editUpload,timeline:[]},361);
  assert.ok(await outputButton.isDisabled());
  await setState(editUpload,362);
  const readsBeforePicker = await actionCount("refresh_cut_jobs");
  await open();
  const first = await last("refresh_upload_projects");
  assert.deepEqual([first.manual_edit,first.cut_scope,first.cut_index],[true,"all",0]);
  assert.ok(await send.isDisabled(),"Wait for authorization before sending");
  const currentProject = picker.locator("[data-fixed-project]");
  const measure = () => picker.evaluate(el=>[".heading",".filters","[data-episode]","thead","footer"].map(selector=>{
    const box = el.querySelector(selector).getBoundingClientRect();
    return [box.left,box.top,box.width,box.height];
  }));
  const initialLayout = await measure();
  assert.ok(await currentProject.isVisible());
  assert.equal(await currentProject.textContent(),linked.project_display_name);
  assert.ok(await project.isHidden());
  assert.ok(await groups.isHidden());
  const writable = Array.from({length:43},(_,i)=>"e"+(200+i));
  const openedEdit = {...editUpload,upload_picker_manual:true,manual_project:manual.manual_project,
    upload_bound_project_id:"superwings12",manual_episode:"e210",upload_episodes:writable,upload_episodes_status:"partial",
    upload_group_selectable:true,upload_groups:admin.upload_groups,
    upload_group:seoul.upload_group,upload_group_status:"confirmed",web_upload:{enabled:true,phase:"ready"}};
  const hydrated = {...openedEdit,cgt_shots_picker_id:first.picker_id,cgt_shots:jobs,cgt_shots_status:"ready",
    cgt_episodes:["e210","e211","e955"]};
  assert.equal(first.state.project_id,routeId);
  await setState(hydrated,363);
  const optionCodes = () => episode.locator("option").evaluateAll(items=>items.map(el=>el.value).filter(Boolean));
  assert.deepEqual(await optionCodes(),writable);
  assert.equal(await project.inputValue(),"superwings12");
  assert.equal(await actionCount("refresh_cut_jobs"),readsBeforePicker,"No duplicate initial query");
  assert.ok(await send.isEnabled());
  assert.ok(await project.isHidden());
  assert.ok(await groups.isHidden());
  assert.equal(await currentProject.textContent(),linked.project_display_name);
  assert.equal(await episode.inputValue(),"e210");
  assert.equal(await shotDraft(),group210);
  assert.deepEqual(await measure(),initialLayout,"Project, filter and header positions are fixed from the first frame");
  const episodeRefreshes = await actionCount("refresh_upload_episodes");
  const readsBeforeEcho = await page.evaluate(()=>window.commands.length);
  await episode.focus();
  const echoes = await picker.evaluate(async el=>{
    const q = selector=>el.querySelector(selector);
    const active = q("[data-episode]"), firstRow = q("tbody tr"), firstOption = active.options[1];
    const full = window.state, compact = {...full};
    for (const key of ["upload_picker_manual","cgt_shots_picker_id","cgt_shots","cgt_shots_status","cgt_episodes"])
      delete compact[key];
    const mutations = [];
    const observer = new MutationObserver(records=>mutations.push(...records));
    observer.observe(el,{childList:true,subtree:true,attributes:true,characterData:true});
    const geometry = () => [el,q(".heading"),q(".filters"),active,q("thead"),q("footer")].map(item=>{
      const r=item.getBoundingClientRect();
      return [r.top,r.left,r.width,r.height];
    });
    const baseline = JSON.stringify(geometry());
    let shifts=0,focusLosses=0;
    for(let i=0;i<50;i++){
      window.state=i%2 ? full : compact;
      window.controller.update(window.props());
      await Promise.resolve();
      if (document.activeElement!==active) focusLosses++;
      if (JSON.stringify(geometry())!==baseline) shifts++;
    }
    observer.disconnect();
    return {mutations:mutations.length,shifts,focusLosses,
      retained:active.options[1]===firstOption && q("tbody tr")===firstRow};
  });
  assert.deepEqual(echoes,{mutations:0,shifts:0,focusLosses:0,retained:true});
  assert.equal(await page.evaluate(()=>window.commands.length),readsBeforeEcho,"Focus and host echoes do not restart CGT");
  await reload.click();
  assert.equal(await actionCount("refresh_cut_jobs"),readsBeforePicker+1);
  assert.equal((await last("refresh_cut_jobs")).manual_refresh,true);
  assert.equal(await actionCount("refresh_upload_episodes"),episodeRefreshes+1);
  await setState({...hydrated,cgt_shots_status:"loading",cgt_shots:[]},364);
  assert.deepEqual(await measure(),initialLayout);
  await setState(hydrated,365);
  const episodesBefore = await actionCount("select_upload_episode");
  await episode.selectOption("e212");
  await episode.selectOption("e210");
  await episode.selectOption("e211");
  assert.equal(await actionCount("select_upload_episode"),episodesBefore+1);
  assert.ok(await send.isDisabled());
  await setState({...hydrated,manual_episode:"e212"},368);
  assert.equal(await episode.inputValue(),"e211","A late reply cannot restore an earlier episode");
  assert.equal(await actionCount("select_upload_episode"),episodesBefore+2);
  const chooseEpisode = await last("select_upload_episode");
  assert.deepEqual([chooseEpisode.project_id,chooseEpisode.group_id,chooseEpisode.episode],["superwings12",undefined,"e211"]);
  assert.equal(chooseEpisode.state.project_id,routeId,"Keep ImageAsset routing separate from the broker project");
  assert.equal(chooseEpisode.state.revision,368,"Destination reads must not skip same-revision host replies");
  const changedEpisode = {...hydrated,manual_episode:"e211"};
  await setState(changedEpisode,372);
  assert.equal(await shotDraft(),group210,"Keep the editable draft through episode changes");
  assert.equal(await actionCount("refresh_cut_jobs"),readsBeforePicker+1);
  assert.deepEqual(await measure(),initialLayout);
  assert.ok(await send.isDisabled(),"Do not send the old e210 name to e211");
  await clearAll.click();
  await pick("e211s004c001__").click();
  assert.ok(await send.isEnabled());
  const uploadCount = await writes();
  await send.evaluate(btn=>{btn.click();btn.click()});
  assert.equal(await writes(),uploadCount+1);
  const editRequest = await last("export_upload");
  assert.deepEqual(editRequest.expected_upload_target,{group_id:"grp-seoul",project_id:"superwings12",episode:"e211"});
  assert.deepEqual([editRequest.picker_id,editRequest.manual_edit,editRequest.cut_scope,editRequest.cut_name],
    [first.picker_id,true,"all","e211s004c001__"]);
  assert.deepEqual([editRequest.state.shot.shot_uuid,editRequest.state.shot.name,editRequest.state.project_id],
    [shot2.shot_uuid,group210,linked.project_id]);
  assert.equal(editRequest.state.timeline.length,2);
  assert.equal(await picker.count(),0);

  // A real Binding uses a hashed ImageAsset identity. A lost episode reply
  // must never cause a permanent wait, an auto-retry or an accidental upload.
  await setState({...editUpload,upload_bound_project_id:"superwings12"},380);
  await open();
  const attempt = (await last("refresh_upload_projects")).picker_id;
  const needsGrant = {...openedEdit,manual_project:{},manual_episode:"",upload_projects:[],
    upload_episodes:[],upload_episodes_status:"unavailable",cgt_shots_picker_id:attempt,
    cgt_episodes:["e210"],cgt_shots_status:"unavailable",cgt_shots_reason:"CGT 세션을 확인하세요."};
  await setState(needsGrant,381);
  assert.equal(await picker.locator("[data-jobs-status]").textContent(),needsGrant.cgt_shots_reason);
  assert.deepEqual(await optionCodes(),[],"The only local clip cannot masquerade as a writable episode");
  assert.ok(await send.isDisabled());
  const grantReads = await actionCount("refresh_upload_projects");
  await reload.click();
  assert.equal(await actionCount("refresh_upload_projects"),grantReads+1);
  const grants = await last("refresh_upload_projects");
  assert.equal(grants.picker_id,attempt);
  assert.equal(grants.picker_open,undefined,"Grant retry must keep the same dialog");
  const assigned = Array.from({length:48},(_,i)=>({
    name:"e210s"+(400+i)+"c001__", artist:"Fixture",status:"Work",episode:"e210"
  }));
  const available = {...openedEdit,cgt_shots_picker_id:attempt,cgt_shots:assigned,cgt_shots_status:"ready",
    manual_episode:"",upload_episodes_status:"complete"};
  await setState(available,382);
  assert.deepEqual(await optionCodes(),writable);
  await page.evaluate(()=>window.controller.update({value:JSON.stringify(window.state),onChange:payload=>{
    const command = JSON.parse(JSON.stringify(payload)).__hmb_color_lut_command__;
    if (command) window.commands.push(command);
  }}));
  await episode.selectOption("e210");
  assert.deepEqual(await shown(),assigned.map(row=>row.name),"Only assigned tasks are shown, with the existing draft kept separately");
  await pick(assigned[0].name).click();
  assert.equal(await grouped.count(),5);
  await grouped.last().locator("button").click();
  assert.equal(await shotDraft(),group210);
  const lost = await last("select_upload_episode");
  assert.equal(lost.project_id,"superwings12");
  assert.equal(lost.state.project_id,routeId);
  assert.equal(lost.group_id,undefined);
  assert.equal(lost.picker_id,attempt);
  assert.equal(lost.state.revision,382);
  assert.ok(await reload.isEnabled());
  assert.ok(await send.isDisabled());
  const sentBeforeTimeout = await page.evaluate(()=>window.commands.length);
  const retryDestination = picker.locator("[data-retry-destination]");
  await retryDestination.waitFor({state:"visible"});
  assert.equal(await page.evaluate(()=>window.commands.length),sentBeforeTimeout,"Never poll or retry automatically");
  assert.ok(await send.isDisabled());
  assert.equal(await shotDraft(),group210);
  assert.equal(await episode.inputValue(),"e210");
  assert.match(await picker.locator("[role=status]").textContent(),/응답이 없습니다/);
  await retryDestination.click();
  assert.notEqual((await last("select_upload_episode")).id,lost.id);
  await setState({...available,status:{phase:"error",message:"에피소드 선택을 다시 확인하세요."}},382);
  assert.ok(await retryDestination.isVisible(),"Host rejects are visible immediately");
  assert.ok(await send.isDisabled());
  await retryDestination.click();
  await setState({...available,manual_episode:"e210"},383);
  assert.ok(await send.isEnabled());
  assert.equal(await shotDraft(),group210);
  await dismiss();
  assert.equal(await writes(),uploadCount+1);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({result:"PASS",uploadCancelStages:phases,singleUpload:true,boundPrivateCopy:true,onlyExplicitProject:true,filenamePreserved:true,
    linkedProjectFixed:true,echoes,rapidEpisodeChange:true,manualEditTarget:true,uploadTimelineWithoutPrimary:true,
    localTimelineWithoutPrimary:true,localClipNoBroker:true,localFeedback:true,
    editableBoundAndOnlyGroups:true,brokerEpisodesOnly:writable.length,assignedBeforeAck:assigned.length,internalRoutingPreserved:true,lostReplyRetry:true,cgtRetry:true,pickerScopedCGT:true,noMixedEpisodes:true,
    oneClickOneCommand:true,staleConfirmationRejected:true,immediateCodecSwitchWithoutHostEcho:true,
    prepareOnClickOnly:true,cancelStopsPreparation:true,probeRecoveryKeepsGrouping:true,onlyProbeRecovery:true,recoverExisting:true,webExportLabelFixed:true,localFFV1Preserved:true,manualOutputGate:true,retainedCanvas:true,realBrowser:true}));
} finally { if(browser)await browser.close();await new Promise(resolve=>server.close(resolve)); }
