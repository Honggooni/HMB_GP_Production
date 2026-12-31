import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { nativeTestBrowserPath, nativeTestPlaywright } from "./_hmb_native_editor_fixture.mjs";

const source = fs.readFileSync(process.env.HMB_PICKER_TEST_ROOT
  ? path.join(process.env.HMB_PICKER_TEST_ROOT, "widgets/HMBVideoPickerLibraryWidget_v032.js")
  : new URL("../../widgets/HMBVideoPickerLibraryWidget_v032.js", import.meta.url), "utf8");
const ids = [1,2,3].map(i => "11111111-1111-4111-8111-00000000000" + i);
const shots = ids.map((shot_uuid,i) => ({shot_uuid, number:i+1, name:"Shot " + (i+1)}));
const rows = ["FireflyAa", "FireflyAa1", "crowd:FireflyAa", "fireflyAa"].map((name,i) =>
  ({name, full_path:"|CHARACTERS|" + name + ":Root", maya_uuid:"id-" + i}));
const scene = {
  native_read_ready:true, scene_path:"C:/references.mb", scene_request_path:"C:/references.mb",
  scene_stage:"OUTLINER_READY", start_frame:101, end_frame:220, current_frame:143, source_fps:24,
  selected_camera:"|CAM|Camera01", cameras:["Camera01","Camera02"].map(name=>({name, full_path:"|CAM|" + name, renderable:true})),
  outliner_nodes:rows, slot_assignments:[{video_slot:1,bindings:rows.map((row,i) =>
    ({group_name:row.name, full_dag_path:row.full_path, maya_uuid:row.maya_uuid, video_slot:1, enabled:true,
      color:["Dusty Plum","Sky Blue","Green","Direction Checker"][i]}))}],
};
const state = {
  ...scene, language:"ko", state_writer:"python", state_revision:10, runtime_instance_id:"picker-output-controls",
  active_slot_count:1, status:"OUTLINER_READY", original_enabled:true, mask_enabled:true, depth_enabled:false,
  motion_guide_enabled:false, shot_publisher_instance_uuid:"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  channel_uuid:"bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", shot_uuid:ids[0], active_picker_shot_uuid:ids[0],
  picker_scene_owner_uuid:ids[0], shot_selections:shots, picker_shots:shots.map(({shot_uuid, ...s}) =>
    ({...s, workspace_uuid:shot_uuid, bound_shot_uuid:shot_uuid})),
  picker_scene_states:{
    [ids[0]]:scene,
    [ids[1]]:{...scene, scene_path:"C:/target.ma", scene_request_path:"C:/target.ma", slot_assignments:[]},
  },
};
const browser = await nativeTestPlaywright().chromium.launch({executablePath:nativeTestBrowserPath(),headless:true});
try {
  const page = await browser.newPage({viewport:{width:1650,height:1300}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("http*/**", route => route.abort());
  page.setDefaultTimeout(6000);
  await page.setContent('<style>body{margin:0;background:#111}#host{width:1600px;min-height:1100px}</style><div id="host"></div>');
  await page.evaluate(async ({source,state}) => {
    const url = URL.createObjectURL(new Blob([source], {type:"text/javascript"}));
    window.picker = await import(url);
    URL.revokeObjectURL(url);
    window.initial = state;
    window.host = document.querySelector("#host");
    window.changes = [];
    window.controller = picker.default(host, {value:state, onChange:v => changes.push(v)});
  }, {source,state});
  if (!await page.locator(".scene-load-bar").count())
    await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent("dblclick");
  const switches = page.locator(".pass-choice input");
  await switches.first().waitFor();
  assert.equal(await switches.count(), 4);
  assert.equal(await page.locator(".pass-choice svg").count(), 4);
  assert.equal(await page.locator(".palette-group [data-color]").count(), 35);
  // Desktop removes hidden snapshot arrows from the grid. The tool tabs still
  // need separate space for the timecode, centered play button and frame field.
  const hiddenRule = await page.addStyleTag({content: ".video-controls [hidden]{display:none!important}"});
  for (const mode of ["concatenate", "crop", "preview"]) {
    await page.locator(`[data-picker-tool-tab="${mode}"]`).click();
    await page.locator(`.viewport-panel[data-picker-tool-mode="${mode}"]`).waitFor();
    for (const width of [740, 1600]) {
      const layout = await page.evaluate(async width => {
        host.style.width = width+"px";
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const bar = host.querySelector(".video-controls");
        const bounds = bar.getBoundingClientRect();
        const visible = [...bar.children].filter(el => el.getClientRects().length);
        const play = bar.querySelector("#video-play-toggle").getBoundingClientRect();
        const label = bar.querySelector(".frame-number-label").getBoundingClientRect();
        const field = bar.querySelector("#video-frame-number").getBoundingClientRect();
        return {
          controls: visible.map(el => el.id || (el.matches(".frame-number-label") ? "frame-number-label" : el.tagName)),
          centered: Math.abs(play.left + play.width/2 - bounds.left - bounds.width/2) < 1,
          separated: visible.every((el,i) => !i || el.getBoundingClientRect().left
            >= visible[i-1].getBoundingClientRect().right + 4),
          frameFits: label.height <= field.height + 1 && field.left > label.left
            && Math.abs(field.right - (bounds.right - parseFloat(getComputedStyle(bar).paddingRight))) < 1,
        };
      },width);
      const context = JSON.stringify({mode,width,layout});
      assert.deepEqual(layout.controls, mode === "preview"
        ? ["frame-info-time","snapshot-prev","video-play-toggle","snapshot-next","frame-number-label"]
        : ["frame-info-time","video-play-toggle","frame-number-label"], context);
      assert.ok(layout.centered && layout.separated && layout.frameFits, context);
    }
  }
  await hiddenRule.evaluate(el => el.remove());
  const strip = page.locator(".frame-info-strip");
  const resolution = strip.locator("select#playblast-resolution");
  const custom = strip.locator("#playblast-custom-resolution");
  assert.equal(await page.locator(".playblast-settings-toolbar,[data-picker-engine-metadata]").count(), 0);
  assert.equal(await strip.locator(":scope > *").count(), 5);
  for (const [index, selector] of ["#frame-info-frame","select#playblast-resolution","#frame-info-fps",".frame-output-format","#frame-info-total"].entries()) {
    assert.ok(await strip.locator(":scope > *").nth(index).evaluate((el,s) => el.matches(s) || !!el.querySelector(s), selector),
      "Expected " + selector + " in frame strip position " + (index+1));
  }
  assert.match(await strip.locator(".frame-output-format").innerText(), /H\.264/);
  assert.equal(await strip.locator("#frame-info-fps").innerText(), "24");
  assert.match(await strip.locator("#frame-info-frame").innerText(), /\/\s*220/);
  assert.match(await strip.locator("#frame-info-total").innerText(), /120/);
  assert.ok(await resolution.isEnabled());
  assert.ok(await custom.isHidden());
  const buttonFill = selector => page.locator(selector).evaluate(el => getComputedStyle(el).backgroundImage);
  const pink = "linear-gradient(rgb(244, 114, 182), rgb(190, 24, 93))";
  const inactive = "linear-gradient(rgb(149, 149, 149), rgb(65, 65, 65))";
  assert.equal(await buttonFill("#create-snapshot"), pink);
  assert.equal(await buttonFill("#run-video"), pink);
  assert.notEqual(await buttonFill("#delete-snapshot"), pink);
  const snapshotStates = await page.evaluate(() => {
    const base = host.__hmbAuthoritativePickerState || window.initial;
    const button = host.querySelector("#create-snapshot");
    return [
      [{native_read_ready:false,scene_stage:"IDLE"},base.scene_path],
      [{status:"READING_SCENE",scene_stage:"MAYA_READING"},base.scene_path],
      [{},base.scene_path],
      [{},"C:/other.ma"],
      [{original_enabled:false,mask_enabled:false,depth_enabled:false},base.scene_path],
      [{},base.scene_path],
    ].map(([patch,path]) => {
      const availability = picker.pickerButtonAvailability({...base,...patch},path);
      picker.hmbApplyPickerCommandAvailabilityToDom(host,availability);
      return [button.disabled,getComputedStyle(button).backgroundImage];
    });
  });
  assert.deepEqual(snapshotStates, [[true,inactive],[true,inactive],[false,pink],[true,inactive],[true,inactive],[false,pink]]);
  const numbers = ["01","02","03","04","05"];
  assert.deepEqual(await page.locator(".picker-shot-number").allTextContents(), numbers);
  assert.equal(await page.locator("[data-picker-vacant]:disabled").count(), 2);
  assert.equal(await page.locator(".mask-copy").count(), 1);
  const copyPanel = page.locator(".center-stack .mask-copy");
  const targets = copyPanel.locator("[data-copy-targets] > button[data-copy-number]");
  await targets.first().waitFor();
  assert.deepEqual((await targets.allTextContents()).map(s => s.trim()), numbers);
  assert.deepEqual(await targets.evaluateAll(items => items.map(b=>b.disabled)), [true,false,true,true,true]);
  assert.equal(await targets.locator("svg[data-copy-excluded]").count(), 1);
  assert.ok(await targets.first().locator("svg[data-copy-excluded]").isVisible());
  const target = targets.nth(1);
  assert.equal(await target.getAttribute("aria-pressed"), "false");
  await target.click();
  assert.equal(await target.getAttribute("aria-pressed"), "true");
  for (const width of [740,820,980,1270,1400,1580,1600,1750]) {
    const check = await page.evaluate(async width => {
      host.style.width = width+"px";
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      const box = id => host.querySelector(id).getBoundingClientRect();
      const panel = box(".viewport-panel"), play = box("#video-play-toggle");
      const snapshot = box("#create-snapshot"), remove = box("#delete-snapshot");
      const camera = box(".output-camera-inline");
      const overflow = [...host.querySelectorAll(".scene-load-bar,.video-controls,.snapshot-toolbar,.pass-choice,.frame-info-strip,.frame-info-strip>*,.generate-playblast-toolbar,.picker-shot-tabs,.mask-copy,.mask-copy-options,.mask-copy-title,.mask-copy [data-copy-targets]")]
        .filter(el => el.clientWidth > 1 && el.scrollWidth > el.clientWidth+1).map(el=>[el.className,el.scrollWidth-el.clientWidth]);
      const strip = box(".frame-info-strip");
      const fields = [...host.querySelectorAll(".frame-info-strip > *")].map(el=>el.getBoundingClientRect());
      const mid = rect => rect.y+rect.height/2;
      const action = box("#run-video");
      const outliner = box(".outliner-panel"), list = box(".outliner-scroll");
      const center = box(".center-stack"), copy = box(".mask-copy"), log = box(".activity-section");
      const inside = (b,parent) => b.width>0 && b.height>0 && b.top>=parent.top-1 && b.bottom<=parent.bottom+1
        && b.left>=parent.left-1 && b.right<=parent.right+1;
      const copyButtons = [...host.querySelectorAll(".mask-copy :is([data-copy-source],[data-copy-number],[data-copy-apply])")];
      const fiveAcross = selector => {
        const row = host.querySelector(selector), css = getComputedStyle(row), rect = row.getBoundingClientRect();
        const left = rect.left + parseFloat(css.paddingLeft) + parseFloat(css.borderLeftWidth);
        const right = rect.right - parseFloat(css.paddingRight) - parseFloat(css.borderRightWidth);
        const gap = parseFloat(css.columnGap) || 0, slot = (right-left-4*gap)/5;
        const cells = [...row.children];
        if (cells.length!==5) return false;
        const first = cells[0].getBoundingClientRect();
        return cells.every((cell,i) => {
          const b = cell.getBoundingClientRect(), style = getComputedStyle(cell);
          return inside(b,rect) && Math.abs(b.left-left-i*(slot+gap))<1 && Math.abs(b.width-slot)<1
            && Math.abs(b.top-first.top)<1 && Math.abs(b.height-first.height)<1
            && style.justifyContent==="center" && style.alignItems==="center"
            && cell.scrollWidth<=cell.clientWidth+1 && cell.scrollHeight<=cell.clientHeight+1;
        });
      };
      return {center:Math.abs(panel.x + panel.width/2 - play.x - play.width/2),
        split:inside(copy,center) && inside(log,center) && copy.top>=panel.bottom-1 && copy.right<=log.left
          && Math.abs(copy.width-log.width)<1 && Math.abs(copy.top-log.top)<1 && Math.abs(copy.bottom-log.bottom)<1
          && Math.abs(copy.left-panel.left)<1 && Math.abs(log.right-panel.right)<1,
        fullOutliner:inside(list,outliner) && Math.abs(list.bottom-center.bottom)<4,
        logFits:inside(box("#activity-log-view"),log) && inside(box("#clear-activity-log"),log),
        copyFits:copyButtons.length===7 && copyButtons.every(b=>inside(b.getBoundingClientRect(),copy)
            && b.scrollWidth<=b.clientWidth+1 && b.scrollHeight<=b.clientHeight+1),
        tabsFit:fiveAcross('.right-stack .picker-shot-tabs[data-picker-shot-layout="expanded"]'),
        targetsFit:fiveAcross(".mask-copy [data-copy-targets]"),
        equal:Math.abs(snapshot.width-remove.width),camera:camera.width/panel.width,
        fullWidth:Math.abs(action.width-(camera.right-snapshot.left)),
        stripFits:strip.bottom<=box(".snapshot-toolbar").top+1 && inside(box("#playblast-resolution"),strip)
          && fields.every((f,i)=>inside(f,strip) && (panel.width<600 ||
            (Math.abs(mid(f)-mid(fields[0]))<1 && (!i || f.left>=fields[i-1].right-1)))),overflow};
    },width);
    assert.ok(check.center < 1 && check.equal < 1 && check.camera <= 0.28 && check.fullWidth < 1 && check.stripFits, JSON.stringify({width,check}));
    assert.deepEqual(check.overflow, [], String(width));
    assert.ok(check.split && check.fullOutliner && check.logFits && check.copyFits, JSON.stringify({width,check}));
    assert.ok(check.tabsFit && check.targetsFit, JSON.stringify({width,check}));
    if (width===740 || width===1400 || width===1600) {
      const sourceButton = copyPanel.locator("[data-copy-source]");
      await sourceButton.click();
      const menuFits = await copyPanel.locator("[data-copy-option]").evaluateAll(items => {
        const sourceTop = document.querySelector("[data-copy-source]").getBoundingClientRect().top;
        return items.length===2 && items.every(item => {
          const r = item.getBoundingClientRect();
          return r.bottom<=sourceTop && item.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
        });
      });
      assert.ok(menuFits, "Source shot choices must open upwards and remain clickable at " + width);
      await page.keyboard.press("Escape");
    }
  }
  assert.equal(await target.getAttribute("aria-pressed"), "true");
  await target.click();
  assert.equal(await target.getAttribute("aria-pressed"), "false");
  const capture = process.env.HMB_PICKER_CONTROLS_SCREENSHOT;
  if (capture) {
    fs.mkdirSync(path.dirname(capture), {recursive:true});
    await page.locator(".hmbvp").screenshot({path:capture,animations:"disabled"});
  }
  await page.locator(".camera-dropdown summary").click();
  const menuVisible = await page.locator("[data-camera-path]").last().evaluate(el=>{
    const b = el.getBoundingClientRect();
    return el.contains(document.elementFromPoint(b.left+b.width/2,b.top+b.height/2));
  });
  assert.equal(menuVisible,true);
  await page.locator(".camera-dropdown summary").click();
  const values = () => switches.evaluateAll(elements=>elements.map(el=>el.checked));
  const initial = [true,true,false,false];
  assert.deepEqual(await values(), initial);
  for (let i=0; i<4; ++i) {
    const toggle=switches.nth(i);
    const track=()=>toggle.evaluate(el=>getComputedStyle(el.parentElement).backgroundColor);
    assert.equal(await toggle.evaluate(el=>getComputedStyle(el.parentElement,"::after").content),"none");
    const before=await track();
    await toggle.click();
    assert.notEqual(await track(),before);
    assert.deepEqual(await values(),initial.map((v,j)=>i===j?!v:v));
    if (i===2) assert.ok(await page.locator(".depth-range-settings").isVisible());
    await toggle.press("Space");
    assert.deepEqual(await values(),initial);
    assert.equal(await track(),before);
  }
  // Finish the last Space toggle before testing the DOM helper in isolation.
  // Its deferred publication would repaint the real (idle) state over the test lock.
  await page.waitForFunction(()=>!window.host.__hmbPickerPaintFirstState);
  await page.evaluate(()=>picker.hmbApplyPickerOutputChoicesToDom(host, {...initial,mask_enabled:false,depth_enabled:true}, true));
  assert.equal(await page.locator(".pass-choice input:disabled").count(),4);
  assert.deepEqual(await values(),[true,false,true,false]);
  await page.evaluate(()=>picker.hmbApplyPickerOutputChoicesToDom(host,initial,false));
  assert.deepEqual(await values(),initial);
  assert.equal(await page.locator(".pass-choice input:disabled").count(),0);
  const waitForSize = async (width,height) => {
    await page.waitForFunction(([w,h]) => {
      const state = window.changes.at(-1);
      return state?.output_width===w && state?.output_height===h;
    }, [width,height]);
  };
  await resolution.selectOption("1920x1080");
  await waitForSize(1920,1080);
  await resolution.selectOption("custom");
  await custom.fill("1600x900");
  await custom.press("Enter");
  await waitForSize(1600,900);
  assert.equal(await custom.inputValue(), "1600×900");
  assert.equal(await resolution.inputValue(), "custom");
  await resolution.selectOption("1280x720");
  await waitForSize(1280,720);
  assert.ok(await custom.isHidden());
  const running = await page.evaluate(() => {
    // Launch in the same browser turn as a toggle. The command must flush
    // the pending edit and keep its lock after the backend acknowledges it.
    host.querySelector("#motion-guide-toggle").click();
    host.querySelector("#run-video").click();
    const {__hmb_picker_command__: command, ...last} = window.changes.at(-1);
    if (command?.action !== "run_video" || !command.payload.include_motion_guide
        || !command.action_id || host.__hmbPickerPaintFirstState) {
      throw new Error("Generate must submit the last output selection immediately");
    }
    const value = {...window.initial, ...structuredClone(last), state_writer:"python", frontend_seen_revision:last.state_revision,
      state_revision:last.state_revision+1, backend_ack_action_id:command.action_id, operation_kind:"run_video", operation_id:"example",
      operation_picker_shot_uuid:window.initial.active_picker_shot_uuid, status:"RUNNING", operation_started_at_ms:Date.now(),
      operation_finished_at_ms:0,operation_progress:{stage:"rendering_mask_frames",percent:42}};
    window.controller.update({value,onChange:v=>window.changes.push(v)});
    return value.operation_id;
  });
  await page.locator('[data-picker-progress-percent]').waitFor();
  await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
  assert.equal(await page.locator(".pass-choice input:disabled").count(),4,
    "The running operation must keep all four output options locked.");
  assert.equal(await page.locator("#run-video").getAttribute("data-picker-operation"),running);
  assert.equal(await page.locator("#run-video").getAttribute("data-picker-action"),"stop");
  assert.ok(await page.locator("#create-snapshot").isDisabled());
  assert.equal(await buttonFill("#create-snapshot"), inactive);
  assert.equal(await buttonFill("#run-video"), "linear-gradient(rgb(181, 59, 86), rgb(134, 32, 62))");
  assert.equal(await page.locator(".hmbvp").evaluate(el=>(el.innerText.match(/42%/g)||[]).length),1);
  const centered = await page.locator("[data-picker-progress-percent]").evaluate(el=>{
    const n=el.getBoundingClientRect(), p=el.closest(".viewport-stage").getBoundingClientRect();
    return Math.abs(n.x+n.width/2-p.x-p.width/2)<1 && Math.abs(n.y+n.height/2-p.y-p.height/2)<30 && parseFloat(getComputedStyle(el).fontSize)>=52;
  });
  assert.ok(centered);
  const ink = await page.locator("[data-picker-progress-percent]").evaluate(el=>{
    const style=getComputedStyle(el), overlay=getComputedStyle(el.closest(".picker-progress-overlay"));
    return {color:style.color, shadows:[style.textShadow,style.filter,overlay.textShadow,overlay.filter]};
  });
  assert.equal(ink.color,"rgb(104, 245, 211)");
  assert.deepEqual(ink.shadows,["none","none","none","none"]);
  if(capture) await page.locator(".hmbvp").screenshot({path:capture.replace(/\.png$/,"-running.png"),animations:"disabled"});
  assert.deepEqual(errors,[]);
  console.log("PASS Picker controls: 8 widths, full-height outliner, equal copy/log split, source and camera menus, full action row, frame strip with preset and custom resolution, 4 output buttons, keyboard, locks, restore and progress.");
} finally {
  await browser.close();
}
