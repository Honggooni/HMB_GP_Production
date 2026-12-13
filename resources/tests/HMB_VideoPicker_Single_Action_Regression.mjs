// Mount the real JS widget against a synthetic Python receipt stream. No DCC or native jobs.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { nativeTestBrowserPath, nativeTestPlaywright } from "./_hmb_native_editor_fixture.mjs";

const source = fs.readFileSync(process.env.HMB_PICKER_TEST_ROOT
  ? path.join(process.env.HMB_PICKER_TEST_ROOT, "widgets/HMBVideoPickerLibraryWidget_v032.js")
  : new URL("../../widgets/HMBVideoPickerLibraryWidget_v032.js", import.meta.url), "utf8");
const owner = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const other = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
const shots = [owner, other].map((shot_uuid, index) => ({
  shot_uuid, number:index + 1, name:"Shot " + (index + 1), revision:1,
}));
const ready = {
  language:"ko", runtime_instance_id:"single-playblast", state_writer:"python",
  shot_publisher_instance_uuid:"11111111-1111-4111-8111-111111111111",
  channel_uuid:"22222222-2222-4222-8222-222222222222", shot_uuid:owner,
  shot_number:1, shot_name:"Shot 1", active_picker_shot_uuid:owner, picker_scene_owner_uuid:owner,
  shot_selections:shots, picker_shots:shots.map(({shot_uuid,...s}) => ({
    ...s, workspace_uuid:shot_uuid, bound_shot_uuid:shot_uuid,
  })),
  status:"OUTLINER_READY", scene_stage:"OUTLINER_READY", native_read_ready:true,
  scene_path:"C:/scene.mb", scene_request_path:"C:/scene.mb", scene_draft_path:"C:/scene.mb",
  cameras:[{name:"CAM", full_path:"|CAM"}], selected_camera:"|CAM",
  start_frame:1, end_frame:120, source_fps:24, output_fps:24, output_width:1280, output_height:720,
  original_enabled:true, mask_enabled:false, outliner_nodes:[{name:"Actor",full_path:"|Actor",maya_uuid:"a"}],
};
const active = { status:"RUNNING", operation_kind:"run_video", operation_id:"playblast-A",
  operation_picker_shot_uuid:owner, operation_started_at_ms:Date.now()-2000,
  operation_progress:{stage:"rendering_original_frames",percent:42} };
const browser = await nativeTestPlaywright().chromium.launch({executablePath:nativeTestBrowserPath(), headless:true});
try {
  const page = await browser.newPage({viewport:{width:1480,height:1250}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.setDefaultTimeout(5000);
  await page.route("http*/**", route => route.abort());
  await page.setContent('<style>body{margin:0}#host{width:1400px;min-height:1100px}</style><div id="host"></div>');
  await page.evaluate(async ({source,ready}) => {
    const url = URL.createObjectURL(new Blob([source],{type:"text/javascript"}));
    const picker = await import(url);
    URL.revokeObjectURL(url);
    const host = document.getElementById("host");
    let revision = 10;
    window.commands = [];
    const onChange = value => {
      const command = value?.__hmb_picker_command__;
      if (!command) return;
      window.commands.push(structuredClone(command));
      if (window.rejectStop && command.action === "cancel_generate") {
        window.rejectStop = false;
        return Promise.reject(new Error("Synthetic transport rejection"));
      }
    };
    const props = (state, disabled=false) => ({
      value:{...structuredClone(ready), ...state, state_revision:revision++}, onChange, disabled,
    });
    const controller = picker.default(host, props({}));
    window.publish = (state,disabled) => controller.update(props(state,disabled));
    window.dispose = () => controller.cleanup();
  }, {source,ready});
  const publish = (state,disabled=false) => page.evaluate(
    ({state,disabled}) => window.publish(state,disabled), {state,disabled});
  const commands = () => page.evaluate(() => window.commands);
  if (!await page.locator(".scene-load-bar").count())
    await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent("dblclick");
  const button = page.locator("#run-video");
  await button.waitFor();
  const check = async (action,enabled,reason) => {
    assert.equal(await page.locator(".generate-playblast-toolbar button").count(),1,reason);
    assert.equal(await page.locator("#stop-playblast").count(),0,reason);
    assert.equal(await button.getAttribute("data-picker-action"),action,reason);
    assert.equal(await button.isEnabled(),enabled,reason);
    if (action === "stop") {
      assert.match(await button.textContent(),/중지|Stop/i,reason);
      assert.match(await button.getAttribute("aria-label"),/중지|Stop/i,reason);
    }
  };
  await check("generate",true,"idle");
  assert.ok(await button.evaluate(b => b.offsetWidth >= b.parentElement.clientWidth - 22),"full-row action");
  const twice = () => button.evaluate(b=>{b.click();b.click();});
  await twice();
  const [request] = await commands();
  assert.deepEqual((await commands()).map(c=>c.action),["run_video"]);
  assert.equal(request.payload.picker_shot_uuid,owner);
  await check("generate",false,"waiting for receipt");
  await publish({scene_stage:"PYTHON_COMMAND_RECEIVED",backend_ack_action_id:"unrelated"});
  await check("generate",false,"a queued command is still pending");
  await publish(active);
  await check("stop",true,"an admitted ID may arrive before the matching receipt");
  await publish({...active,operation_id:"",backend_ack_action_id:request.action_id});
  await check("generate",false,"a RUNNING receipt without an operation ID cannot stop");
  await publish({...active,operation_picker_shot_uuid:other});
  await check("generate",false,"another shot owns the operation");
  await publish({...active,operation_kind:"render_snapshot",status:"SNAPSHOT_RENDERING"});
  await check("generate",false,"snapshot has a different owner contract");
  await publish({...active,operation_kind:"read_scene",status:"READING_SCENE"});
  await check("generate",false,"READ must not be cancelled by Generate");
  await publish({read_requests_by_shot:{[owner]:{status:"queued"}}});
  await check("generate",false,"a queued READ is not a playblast");
  await publish({},true);
  await check("generate",false,"the host locked editing before startup");
  await publish(active,true);
  await check("stop",true,"the admitted playblast can stop when host editing is disabled");
  await twice();
  const first = await commands();
  assert.deepEqual(first.map(c=>c.action),["run_video","cancel_generate"]);
  assert.equal(first[1].payload.operation_id,active.operation_id);
  assert.equal(first[1].payload.picker_shot_uuid,owner);
  assert.ok(await button.isDisabled(),"stop is single-flight");
  await publish({...active,operation_progress:{stage:"rendering_original_frames",percent:50}},true);
  assert.ok(await button.isDisabled(),"progress echo cannot duplicate cancellation");
  await publish({...active,status:"CANCELLING",backend_ack_action_id:first[1].action_id});
  assert.ok(await button.isDisabled(),"cancellation receipt cannot restart");
  await publish({status:"CANCELLED",scene_stage:"CANCELLED"});
  await check("generate",false,"cancelled run obeys the existing READ gate");
  await publish({...active,status:"FAILED",scene_stage:"FAILED"});
  await check("generate",false,"failed runs are never stoppable even with a stale ID");
  await publish({});
  await check("generate",true,"READ ready again");
  const second = {...active,operation_id:"playblast-B",language:"en"};
  await publish(second);
  await check("stop",true,"a new playblast must be independent of the first stop");
  await page.evaluate(()=>{window.rejectStop=true;});
  await button.click();
  await page.waitForFunction(()=>!document.querySelector("#run-video").disabled);
  await check("stop",true,"delivery failure restores cancellation");
  await twice();
  const last = await commands();
  assert.deepEqual(last.map(c=>c.action),["run_video","cancel_generate","cancel_generate","cancel_generate"]);
  assert.deepEqual(last.slice(2).map(c=>c.payload.operation_id),["playblast-B","playblast-B"]);
  await publish({status:"VIDEO_READY",scene_stage:"VIDEO_READY"});
  await check("generate",true,"completion restores Generate");
  await publish({},true);
  await check("generate",false,"a locked idle host must not start work");
  await page.evaluate(()=>window.dispose());
  assert.deepEqual(errors,[]);
  console.log("PASS Picker single action: receipt, active owner, READ/snapshot isolation, lock, cancellation, retry, completion");
} finally {
  await browser.close();
}
