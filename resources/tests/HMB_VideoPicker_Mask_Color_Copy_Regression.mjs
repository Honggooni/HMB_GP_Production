// Synthetic READ snapshots only. Test the real bridge, Python write, reload and shot navigation.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const root = process.env.HMB_PICKER_TEST_ROOT || fileURLToPath(new URL("../../", import.meta.url));
const moduleUrl = name => "data:text/javascript;base64," +
  fs.readFileSync(path.join(root, "widgets", name + "_v032.js")).toString("base64");
const widget = moduleUrl("HMBVideoPickerLibraryWidget");
const bridge = moduleUrl("HMBVideoPickerCommandBridgeWidget");
const picker = await import(widget);
const ids = Array.from({length: 5}, (_, i) => `11111111-1111-4111-8111-00000000000${i + 1}`);
const shotNames = ["e205s109c001__", "e205s134c001__", "e205s007c001__", "e205s113c001__", "e205s111c001__"];
const shots = ids.map((id, i) => ({ shot_uuid: id, name: shotNames[i], number: i + 1 }));
const scenes = ids.map((_, i) => {
  const file = `C:/shots/test${i}.${["mb", "ma", "blend", "mb", "ma"][i]}`;
  const node = name => ({
    full_path: `|cut${i}|${name}`, name, maya_uuid: `id-${i}-${name}`,
    reference_file: `${i}.ma`, reference_node: `ref${i}`, proxy_tag: `tag${i}`,
  });
  const outliner = [node(`cut${i}:Hero`), node("Sky"), node("Road"), node("X:Tree"), node("Other")];
  outliner.push(node(i === 4 ? "Y:Tree" : "Y:Other"));
  outliner[0].depth_meshes = [node(`cut${i}:Pupil`)];
  const color = (node, marker) => ({
    group_name: node.name, full_dag_path: node.full_path, maya_uuid: node.maya_uuid,
    color: marker, video_slot: 1, enabled: true, reference_file: node.reference_file,
  });
  const bindings = i === 0 ? [color(outliner[0], "Red"), color(outliner[1], "Sky Blue"),
    color(outliner[2], "Direction Checker"), color(outliner[3], "Green"),
    color(outliner[0].depth_meshes[0], "Teal"), color(outliner[4], "Blue")]
    : [color(outliner[0], "Yellow"), color(outliner[4], "Purple")];
  return {
    scene_path:file, scene_request_path:file, scene_draft_path:file, native_metadata:{scene_path:file},
    native_read_ready:i !== 3, scene_stage:i === 3 ? "EMPTY" : "OUTLINER_READY",
    outliner_nodes:outliner, slot_assignments:[{video_slot:1, bindings}],
    selected_camera:`camera${i}`, cameras:[{full_path:`camera${i}`}],
    start_frame:100 + i, end_frame:140 + i, source_fps:24,
  };
});
const state = {
  language:"ko", runtime_instance_id:"mask-copy-fixture", state_writer:"python", state_revision:8,
  shot_publisher_instance_uuid:"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  channel_uuid:"bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  shot_uuid:ids[1], shot_number:2, shot_name:shotNames[1], active_picker_shot_uuid:ids[1], picker_scene_owner_uuid:ids[1],
  shot_selections:shots, picker_shots:shots.map(({shot_uuid, ...row}) =>
    ({...row, workspace_uuid:shot_uuid, bound_shot_uuid:shot_uuid})),
  picker_scene_states:Object.fromEntries(ids.map((uid, i) => [uid, scenes[i]])),
  status:"OUTLINER_READY", ...scenes[1],
};
const preview = (s, overwrite = false) => picker.hmbPickerMaskCopyPreview(s, ids[0], ids, overwrite);
const original = JSON.stringify(state);
const reviewed = preview(state);
assert.equal(reviewed.count, 11);
assert.equal(reviewed.conflicts, 3);
assert.deepEqual(reviewed.targets.map(t => t.pairs.length), [4, 4, 3]);
assert.equal(preview(state, true).count, 14);
assert.equal(preview({...state, status:"RUNNING"}).count, 0);
assert.equal(preview({...state, read_requests_by_shot:{[ids[4]]:{status:"queued"}}}).count, 0);
assert.equal(preview({...state, picker_read_busy:true}).count, 0);
for (const status of ["queued", "running", "failed", "cancelled"]) {
  assert.equal(preview({...state, read_requests_by_shot:{[ids[0]]:{status}}}).count, 0);
  assert.equal(preview({...state, read_requests_by_shot:{[ids[1]]:{status}}}).count,
    ["queued", "running"].includes(status) ? 0 : 7);
}
assert.equal(preview({...state, read_requests_by_shot:{[ids[0]]:{status:"complete",scene_path:scenes[0].scene_path}}}).count, 11);
assert.equal(preview({...state, read_requests_by_shot:{[ids[0]]:{status:"complete",scene_path:"C:/other.ma"}}}).count, 0);
assert.equal(preview({...state, read_requests_by_shot:{[ids[1]]:{status:"complete",scene_path:"C:/other.ma"}}}).count, 7);
const lock = shot_uuid => ({channel_uuid:state.channel_uuid, shot_uuid});
assert.deepEqual(preview({...state, shot_edit_locks:[lock(ids[0])]}), reviewed);
assert.equal(preview({...state, shot_edit_locks:[lock(ids[0]), lock(ids[2])]}).count, 7);
assert.equal(preview({...state, shot_edit_locks:ids.map(lock)}, true).count, 0);
assert.equal(preview({...state, scene_draft_path:"C:/changed.ma"}).count, 7);
assert.equal(JSON.stringify(state), original);

const command = {action:"copy_mask_colors", payload:{picker_shot_uuid:ids[0], ...reviewed}};
const python = String.raw`
import copy, json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import HMBVideoPickerLibrary as p
assert Path(p.__file__).resolve() == (Path(sys.argv[1]) / "HMBVideoPickerLibrary.py").resolve()
p._request_parameter_value = lambda *a, **kw: False
p._find_mayabatch = lambda: Path("C:/test/mayabatch.exe")
p._maya_display_version = lambda _: "2027"
raw, cmd, ids, overwrite = json.load(sys.stdin)
node = p.HMBVideoPickerLibrary(name="mask_copy_fixture")
node._sync_outputs_from_state = lambda _: ""
node._write_state(raw)
start = node._picker_state()
def send(command, aid):
    node._handle_picker_command({**command, "runtime_instance_id":node._hmb_runtime_instance_id, "action_id":aid})
    updated = node._picker_state()
    assert updated["backend_ack_action_id"] == aid
    return updated
def unchanged(command, aid):
    after = send(command, aid)
    assert after["picker_scene_states"] == start["picker_scene_states"], after["message"]
node._hmb_pending_operation_id = "queued"
unchanged(cmd, "queued")
node._hmb_pending_operation_id = ""
node._hmb_named_read_count = 1
unchanged(cmd, "next-file-pending")
node._hmb_named_read_count = 0
for uid in (ids[0], ids[4]):
    for status in ("queued", "running", "failed", "cancelled"):
        node._hmb_read_requests = {uid: {"status":status}}
        unchanged(cmd, status + uid)
    node._hmb_read_requests = {uid: {"status":"complete", "scene_path":"C:/other.ma"}}
    unchanged(cmd, "old-file-" + uid)
node._hmb_read_requests = {
    uid: {"status":"complete", "scene_path":start["picker_scene_states"][uid]["scene_path"]}
    for uid in ids
}
assert p._apply_picker_mask_copy(node, copy.deepcopy(start), cmd["payload"]) == 11
node._hmb_read_requests = {}
for key in ("source_uuid", "target_uuid", "name", "color", "source_path", "target_path", "previous_color"):
    bad = copy.deepcopy(cmd)
    bad["payload"]["targets"][-1]["pairs"][-1][key] = "stale"
    unchanged(bad, key)
for key in ("workspace_uuid", "bound_shot_uuid", "scene_path"):
    bad = copy.deepcopy(cmd)
    bad["payload"]["targets"][-1][key] = "stale"
    unchanged(bad, key)
bad = copy.deepcopy(overwrite)
bad["payload"]["overwrite"] = False
unchanged(bad, "disallowed-overwrite")
with_copy = copy.deepcopy(start)
assert p._apply_picker_mask_copy(node, with_copy, overwrite["payload"]) == 14
hero = with_copy["slot_assignments"][0]["bindings"][0]
assert hero["color"] == "Red" and hero["reference_file"] == "1.ma" and hero["maya_uuid"].startswith("id-1-")
# Render ownership permits reading the source, never writing a locked target.
from unittest.mock import patch
def render_lock(uid):
    return {"channel_uuid":start["channel_uuid"], "shot_uuid":uid}
locks = [render_lock(ids[0])]
with patch.object(p._shot_routing, "shot_edit_locks", return_value=locks):
    locks.append(render_lock(ids[4]))
    unchanged(cmd, "last-target-locked")
    unchanged(overwrite, "last-target-locked-overwrite")
    locks.pop()
    stale = copy.deepcopy(cmd)
    stale["payload"]["targets"][0]["pairs"][0]["source_uuid"] = "stale"
    unchanged(stale, "locked-source-stale")
    result = send(cmd, "copy")
    assert "11" in result["message"], result["message"]
    assert result["videos"] == start["videos"]
    assert result["picker_shots"][0] == start["picker_shots"][0]
assert result["active_picker_shot_uuid"] == ids[1]
assert result["slot_assignments"] == result["picker_scene_states"][ids[1]]["slot_assignments"]
for uid in (ids[0], ids[3]):
    assert result["picker_scene_states"][uid] == start["picker_scene_states"][uid]
stored = p._raw_parameter_value(node, p.WIDGET_STATE_PARAMETER)
reopened = p._parse_state(json.dumps(stored) if isinstance(stored, dict) else stored)
for i in (4, 0, 2, 3, 1):
    view = p._activate_picker_workspace_projection(reopened, ids[i])
    def colors(scene):
        return [(item["full_dag_path"], item["maya_uuid"], item["color"]) for item in scene["slot_assignments"][0]["bindings"]]
    assert colors(view) == colors(result["picker_scene_states"][ids[i]]), (i, colors(view))
print(json.dumps(reopened))
`;
const config = process.env.TEST_CONFIG;
const execute = cmd => JSON.parse(execFileSync(process.env.HMB_TEST_PYTHON || "python", ["-B", "-X", "utf8", "-c", python, path.resolve(root)], {
  cwd:config || root, env:config ? {...process.env, USERPROFILE:config, HOME:config, APPDATA:config, LOCALAPPDATA:config} : process.env,
  input:JSON.stringify([state, cmd, ids, {
    action:"copy_mask_colors", payload:{picker_shot_uuid:ids[0], ...preview(state, true)},
  }]), encoding:"utf8",
}).trim().split(/\r?\n/).at(-1));
let saved = execute(command);
for (const i of [1, 2, 4, 3, 0, 2]) {
  saved = picker.hmbSwitchLocalPickerShot(JSON.stringify(saved), ids[i]);
  const bindings = saved.slot_assignments[0].bindings;
  assert.equal(bindings.length, [6,6,6,2,5][i]);
  if ([1,2,4].includes(i)) {
    assert.deepEqual(bindings.slice(0,2).map(b => b.color), ["Yellow", "Purple"]);
    assert.equal(bindings[2].color, "Sky Blue");
    assert.equal(bindings[2].reference_file, `${i}.ma`);
    assert.equal(bindings[2].proxy_tag, `tag${i}`);
    assert.equal(bindings[3].color, "Direction Checker");
    assert.equal(bindings.at(-1).color, "Teal");
    assert.ok(bindings.every(b => b.full_dag_path.startsWith(`|cut${i}|`)));
  }
}
console.log("Mask copy preview, stale input, busy guards, Python save and JS/Python navigation passed");

const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); } catch {
  try { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); } catch {}
}
const exe = process.env.HMB_PICKER_TEST_BROWSER || "C:/Program Files/Google/Chrome/Application/chrome.exe";
if (!playwright || !fs.existsSync(exe)) {
  if (process.env.HMB_PICKER_REQUIRE_BROWSER === "1") throw new Error("Playwright and Chromium required");
  console.log("SKIP: browser unavailable"); process.exit(0);
}
const browser = await playwright.chromium.launch({ executablePath:exe, headless:true });
try {
  const page = await browser.newPage({viewport:{width:1800,height:1400}});
  page.setDefaultTimeout(5000);
  await page.route("**/*", route => route.abort());
  await page.setContent('<div id="widget" style="width:1600px;min-height:1200px"></div><div id="bridge"></div>');
  if (process.env.HMB_PICKER_COPY_CSS) await page.addStyleTag({path:process.env.HMB_PICKER_COPY_CSS});
  await page.evaluate(async ({widget, bridge, state}) => {
    window.commands = [];
    (await import(bridge)).default(document.getElementById("bridge"), {
      value:{runtime_instance_id:state.runtime_instance_id}, onChange:command => window.commands.push(command),
    });
    window.controller = (await import(widget)).default(document.getElementById("widget"), {value:state});
  }, {widget, bridge, state});
  if (await page.locator(".hmbvp").getAttribute("data-picker-view") !== "expanded")
    await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent("dblclick");
  const panel = page.locator(".center-stack .mask-copy");
  const source = panel.locator("button[data-copy-source]");
  const chooseSource = async uid => {
    await source.click();
    const option = panel.locator(`button[data-copy-option="${uid}"]`);
    await option.click();
    await option.waitFor({state:"hidden"});
  };
  const targets = panel.locator("[data-copy-targets]");
  const buttons = targets.locator("button[data-copy-number]");
  const selected = targets.locator('button[aria-pressed="true"]');
  const target = uid => targets.locator(`button[value="${uid}"]`);
  const overwrite = panel.locator(".mask-copy-options [data-copy-overwrite]");
  const apply = panel.locator("[data-copy-apply]");
  await panel.waitFor({state:"visible"});
  assert.equal(await page.locator("#copy-mask-colors, [data-copy-preview], [data-copy-close], .mask-copy[role=dialog], .outliner-panel .mask-copy").count(), 0);
  const [heading, option, dropdown] = await Promise.all([
    panel.locator('.mask-copy-options label[for="mask-copy-source"]').boundingBox(),
    panel.locator('.mask-copy-options label:has([data-copy-overwrite])').boundingBox(),
    source.boundingBox(),
  ]);
  assert.ok(heading && option && dropdown);
  assert.ok(Math.abs(heading.y + heading.height / 2 - option.y - option.height / 2) < 4, "Keep source and overwrite on one row");
  assert.ok(dropdown.y >= Math.max(heading.y + heading.height, option.y + option.height) - 1, "Place dropdown below options");
  assert.equal(await selected.count(), 0);
  const publishRead = (revision, busy, receipts) => page.evaluate(value=>window.controller.update({value}), {
    ...state, state_revision:revision, state_published_at_ms:Date.now()+revision,
    picker_read_busy:busy, read_requests_by_shot:receipts,
  });
  await publishRead(9, true, {});
  assert.ok(await source.isDisabled());
  assert.ok(await apply.isDisabled());
  assert.equal(await targets.locator("button:enabled").count(), 0);
  const failed = Object.fromEntries(ids.slice(1).map(id=>[id,{status:"failed"}]));
  await publishRead(10, false, failed);
  assert.ok(await source.isDisabled(), "Only one fully read shot cannot start a copy");
  assert.ok(await overwrite.isDisabled());
  assert.equal(await targets.locator("button:enabled").count(), 0);
  await publishRead(11, false, {...failed,[ids[1]]:{status:"complete",scene_path:scenes[1].scene_path}});
  assert.ok(await source.isEnabled());
  await chooseSource(ids[0]);
  assert.ok(await target(ids[1]).isEnabled());
  assert.equal(await targets.locator("button:enabled").count(), 1);
  const publishLocks = (revision, locked, receipts = {}) => page.evaluate(value => window.controller.update({value}), {
    ...state, state_revision:revision, state_published_at_ms:Date.now()+revision,
    picker_shot_status_revision:revision, shot_edit_locks:locked.map(lock), verified_shots:[], read_requests_by_shot:receipts,
  });
  await publishLocks(12, ids);
  assert.ok(await source.isDisabled());
  assert.equal(await targets.locator("button:enabled").count(), 0);
  // Only Shot 2 is writable. Shot 1 must still be a usable source.
  await publishLocks(13, [ids[0]], {...failed,[ids[1]]:{status:"complete",scene_path:scenes[1].scene_path}});
  assert.ok(await source.isEnabled());
  await chooseSource(ids[0]);
  await target(ids[1]).click();
  assert.ok(await apply.isEnabled());
  await publishLocks(14, [ids[0],ids[1]]);
  assert.ok(await target(ids[1]).isDisabled());
  assert.ok(await apply.isDisabled());
  await chooseSource(ids[2]);
  assert.ok(await target(ids[0]).isDisabled());
  await publishLocks(15, []);
  await chooseSource(ids[0]);
  assert.equal(await targets.locator("input, select").count(), 0);
  assert.equal(await targets.locator("button").count(), 5);
  assert.deepEqual(await buttons.evaluateAll(items => items.map(item => [item.dataset.copyNumber, item.value])),
    ids.map((id, index) => [String(index + 1), id]));
  const [row, ...boxes] = await Promise.all([targets.boundingBox(), ...(await buttons.all()).map(button => button.boundingBox())]);
  assert.ok(row && boxes.every(box => box && box.width > 0 && box.height > 0));
  assert.ok(Math.abs(boxes[0].x - row.x) < 2 && Math.abs(boxes.at(-1).x + boxes.at(-1).width - row.x - row.width) < 2,
    "Shot buttons should fill the target row");
  for (const [index, box] of boxes.entries()) {
    assert.ok(Math.abs(box.y - boxes[0].y) < 1 && Math.abs(box.width - boxes[0].width) < 1,
      "All five shot buttons should share one row and equal width");
    if (index) assert.ok(box.x >= boxes[index - 1].x + boxes[index - 1].width - 0.5);
  }
  assert.equal(await targets.locator("button:disabled").count(), 2);
  assert.ok(await target(ids[0]).isDisabled());
  assert.ok(await target(ids[0]).locator("svg[data-copy-excluded]").isVisible());
  assert.ok(await target(ids[3]).isDisabled());
  assert.equal(await selected.count(), 0);
  assert.ok(await apply.isDisabled());
  const checkCounts = async plan => {
    for (const {workspace_uuid, pairs} of plan.targets) {
      const button = target(workspace_uuid);
      assert.equal(await button.getAttribute("aria-pressed"), "true");
      assert.equal(await button.getAttribute("data-copy-count"), String(pairs.length));
    }
  };
  await target(ids[1]).click();
  assert.equal(await target(ids[1]).getAttribute("aria-pressed"), "true");
  await target(ids[1]).click();
  assert.equal(await target(ids[1]).getAttribute("aria-pressed"), "false");
  assert.ok(await apply.isDisabled());
  for (const [index, row] of reviewed.targets.entries()) {
    await target(row.workspace_uuid).click();
    assert.equal((await apply.innerText()).trim(), `${index + 1}개 샷에 색상 복제`);
  }
  await checkCounts(reviewed);
  await overwrite.check();
  await checkCounts(preview(state, true));
  await source.click();
  const unobstructed = await panel.locator("[data-copy-option]").evaluateAll(options =>
    options.map(el => {
      const rect = el.getBoundingClientRect();
      const x = rect.left + rect.width/2;
      return [rect.top+2, rect.bottom-2].every(y => el.contains(document.elementFromPoint(x,y)));
    }));
  assert.deepEqual(unobstructed, [true,true,true,true], "All readable shots should be fully accessible above the source button");
  await page.keyboard.press("Escape");
  assert.equal(await source.getAttribute("aria-expanded"), "false");
  assert.equal(await overwrite.isChecked(), true);
  assert.equal(await selected.count(), 3);
  // Re-selecting the same source is an explicit reset, even with three targets.
  await chooseSource(ids[0]);
  assert.equal(await selected.count(), 0);
  assert.equal(await overwrite.isChecked(), false);
  assert.ok(await apply.isDisabled());
  await target(ids[1]).press("Space");
  assert.equal(await selected.count(), 1);
  await source.press("Enter");
  await page.keyboard.press("Enter");
  assert.equal(await selected.count(), 0);
  assert.ok(await target(ids[0]).isDisabled());
  // Changing the source or editing a path must also revoke prior overwrite consent.
  await target(ids[1]).click();
  await overwrite.check();
  await chooseSource(ids[2]);
  assert.equal(await overwrite.isChecked(), false);
  assert.equal(await selected.count(), 0);
  assert.ok(await target(ids[2]).isDisabled());
  assert.ok(await target(ids[2]).locator("svg[data-copy-excluded]").isVisible());
  assert.ok(await target(ids[0]).isEnabled());
  await chooseSource(ids[0]);
  await target(ids[1]).click();
  await overwrite.check();
  const file = page.locator("#maya-scene-path");
  const initialFile = await file.inputValue();
  await file.evaluate(el => { el.value = "C:/shots/changed.ma"; el.dispatchEvent(new Event("input", {bubbles:true})); });
  assert.ok(await apply.isDisabled());
  assert.ok(await source.isDisabled());
  assert.equal(await overwrite.isChecked(), false);
  await file.evaluate((el, value) => { el.value = value; el.dispatchEvent(new Event("input", {bubbles:true})); }, initialFile);
  // Keep the source locked through the actual bridge dispatch.
  await publishLocks(16, [ids[0]]);
  await chooseSource(ids[0]);
  assert.equal(await selected.count(), 0);
  for (const row of reviewed.targets) await target(row.workspace_uuid).click();
  await overwrite.check();
  await overwrite.uncheck();
  await checkCounts(reviewed);
  assert.equal(await page.evaluate(() => window.commands.length), 0);
  if (process.env.HMB_PICKER_COPY_SCREENSHOT) {
    await page.locator(".hmbvp").screenshot({path:process.env.HMB_PICKER_COPY_SCREENSHOT, animations:"disabled"});
  }
  await apply.click();
  const messages = await page.evaluate(() => window.commands);
  assert.equal(messages.length, 1);
  assert.equal(messages[0].action, "copy_mask_colors");
  assert.equal(messages[0].payload.picker_shot_uuid, ids[0]);
  assert.deepEqual(messages[0].payload.source, reviewed.source);
  assert.deepEqual(messages[0].payload.targets, reviewed.targets);
  assert.ok(await source.isDisabled());
  assert.ok(await apply.isDisabled());
  const ack = execute(messages[0]);
  assert.deepEqual(ack.slot_assignments, saved.picker_scene_states[ids[1]].slot_assignments);
  await page.evaluate(value => window.controller.update({value}), {
    ...ack, state_writer:"python", runtime_instance_id:state.runtime_instance_id,
    backend_ack_action_id:messages[0].action_id, state_revision:30, state_published_at_ms:Date.now(),
  });
  await page.waitForFunction(() => document.querySelector("[data-copy-source]")?.disabled === false);
  assert.equal(await page.locator('[data-clear-color-path="|cut1|Sky"]').getAttribute("data-has-assigned-color"), "true");
  await chooseSource(ids[0]);
  await target(ids[1]).click();
  assert.ok(await apply.isDisabled());
  await page.keyboard.press("Escape");
  assert.ok(await panel.isVisible());
  console.log("Chromium persistent copy panel, counts, explicit overwrite, native command bridge and Python ACK passed");
} finally { await browser.close(); }
