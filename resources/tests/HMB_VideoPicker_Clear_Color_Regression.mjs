import assert from "node:assert/strict";
import fs from "node:fs";

const source = fs.readFileSync(new URL("../../widgets/HMBVideoPickerLibraryWidget_v032.js", import.meta.url), "utf8");
const picker = await import(`data:text/javascript;base64,${Buffer.from(source + '\nexport { outlinerHtml, normalize };').toString('base64')}`);
const binding = (path, color) => ({ full_dag_path: path, maya_uuid: `uuid-${path}`, color, enabled: true, group_name: path, video_slot: 1 });
const initial = {
  scene_path: "C:/scene.mb", active_picker_shot_uuid: "shot-1", active_slot_count: 1,
  outliner_nodes: [
    { name: "A", full_path: "|A", maya_uuid: "uuid-|A", depth_meshes: [{name: "Mesh", full_path: "|A|Mesh", maya_uuid: "uuid-|A|Mesh"}] },
    { name: "B", full_path: "|B", maya_uuid: "uuid-|B" },
    { name: "Unassigned", full_path: "|C", maya_uuid: "uuid-|C" },
  ],
  outliner_expanded: [], outliner_search: "", depth_settings: { range: "close", expanded_roots: ["|A"] },
  slot_visibility: [{ video_slot: 1, hidden_paths: ["|A"] }],
  slot_assignments: [{ video_slot: 1, bindings: [binding("|A", "Red"), binding("|B", "Red"), binding("|A|Mesh", "Mint")] },
    { video_slot: 2, bindings: [binding("|other", "Blue")] }],
  picker_shots: [{ workspace_uuid: "shot-1" }, { workspace_uuid: "shot-2", selected_video_uids: ["keep"] }],
  videos: [{ video_uid: "keep", video_path: "C:/saved.mp4", markers: [binding("|A", "Red")] }],
  snapshots: [{ file_path: "C:/saved.png", frame: 101 }],
};
const state = picker.hmbPickerSelectOutlinerPath(initial, "|A");
const before = structuredClone(state);
const cleared = picker.hmbPickerClearOutlinerColor(state, "|A");
assert.deepEqual(state, before, "Clear must not mutate its input snapshot");
assert.deepEqual(cleared.slot_assignments[0].bindings.map(b => b.full_dag_path), ["|B", "|A|Mesh"]);
assert.equal(cleared.slot_assignments[0].bindings[0].color, "Red", "Same-color peer is independent");
assert.equal(cleared.slot_assignments[0].bindings[1].color, "Mint", "Explicit child color survives root clear");
assert.equal(cleared.selected_color, "");
for (const key of ["outliner_nodes", "slot_visibility", "depth_settings", "picker_shots", "videos", "snapshots", "selected_outliner_paths"]) {
  assert.deepEqual(cleared[key], before[key], key);
}
assert.deepEqual(cleared.slot_assignments[1], before.slot_assignments[1]);

// Original reuses the existing assignments independently of the Mask output.
// A legacy save or a malformed checkbox value must retain the original materials.
assert.equal(picker.normalize({}).original_use_mask_colors, false);
assert.equal(picker.normalize({original_use_mask_colors:"false"}).original_use_mask_colors, false);
const owner = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const other = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
const shots = [owner, other].map((shot_uuid,i)=>({shot_uuid, number:i+1, name:"Shot "+(i+1)}));
const authored = picker.normalize({
  ...initial, runtime_instance_id:"original-colors", active_picker_shot_uuid:owner, picker_scene_owner_uuid:owner,
  shot_publisher_instance_uuid:"11111111-1111-4111-8111-111111111111", channel_uuid:"22222222-2222-4222-8222-222222222222",
  shot_uuid:owner, shot_selections:shots,
  picker_shots:shots.map(({shot_uuid,...row})=>({...row, workspace_uuid:shot_uuid, bound_shot_uuid:shot_uuid})),
  original_enabled:true, mask_enabled:false, original_use_mask_colors:true,
});
const otherShot = picker.hmbSwitchLocalPickerShot(authored, other);
assert.equal(otherShot.active_picker_shot_uuid, other);
assert.equal(otherShot.original_use_mask_colors, false);
const reopened = picker.hmbSwitchLocalPickerShot(picker.normalize(JSON.stringify(otherShot)), owner);
assert.equal(reopened.original_use_mask_colors, true);
assert.equal(reopened.mask_enabled, false);
assert.deepEqual(reopened.slot_assignments, authored.slot_assignments);
const originalCleared = picker.hmbPickerClearOutlinerColor(reopened, "|A");
assert.equal(originalCleared.original_use_mask_colors, true);
assert.deepEqual(originalCleared.slot_assignments[0].bindings.map(b=>b.full_dag_path), ["|B","|A|Mesh"]);
const colorsToggle = {checked:false, disabled:false}, maskToggle = {checked:true, disabled:false};
const outputDom = {querySelector: selector => ({"#original-mask-colors-toggle":colorsToggle, "#mask-playblast-toggle":maskToggle})[selector]};
picker.hmbApplyPickerOutputChoicesToDom(outputDom, reopened);
assert.deepEqual(colorsToggle, {checked:true,disabled:false});
assert.equal(maskToggle.checked, false);
picker.hmbApplyPickerOutputChoicesToDom(outputDom, {...reopened, original_enabled:false});
assert.deepEqual(colorsToggle, {checked:true,disabled:true}, "Omitting Original preserves the checkbox preference");
picker.hmbApplyPickerOutputChoicesToDom(outputDom, reopened, true);
assert.equal(colorsToggle.disabled, true);
const draft = {};
const stale = {...reopened, original_use_mask_colors:false};
picker.hmbRememberPickerInteractionDraft(draft, reopened, stale);
picker.hmbStampPickerInteractionDraft(draft, {...reopened,state_revision:8,state_published_at_ms:90});
assert.equal(picker.hmbProtectPickerInteractionDraft(draft, stale).state.original_use_mask_colors, true);
assert.equal(picker.hmbProtectPickerInteractionDraft(draft, otherShot).state.original_use_mask_colors, false);
for (const action of ["render_snapshot", "run_video"]) {
  const payload = source.split(`dispatchCommand("${action}", {`)[1]?.split('}, "", { reserveVisibility: true });')[0];
  assert.match(payload, /authoring_state:\s*\{[^]*?original_use_mask_colors:\s*currentLocal\.original_use_mask_colors === true,/);
  assert.match(payload, /slot_assignments: Array\.isArray\(currentLocal\.slot_assignments\)/);
}

const multi = picker.hmbPickerSelectOutlinerPath(state, "|B", { ctrlKey: true });
const multiCleared = picker.hmbPickerClearOutlinerColor(multi, "|A");
assert.deepEqual(multiCleared.slot_assignments[0].bindings.map(b => b.full_dag_path), ["|A|Mesh"]);
assert.deepEqual(multiCleared.selected_outliner_paths, multi.selected_outliner_paths);
assert.deepEqual(multiCleared.slot_assignments[1], multi.slot_assignments[1]);
assert.equal(picker.hmbPickerClearOutlinerColor(cleared, "|A"), cleared, "Repeated clear is a no-op");
assert.equal(picker.hmbPickerClearOutlinerColor(cleared, "|unknown"), cleared);
assert.equal(picker.hmbPickerClearOutlinerColor(cleared, "|C"), cleared);
const childOnly = picker.hmbPickerClearOutlinerColor(state, "|A|Mesh");
assert.deepEqual(childOnly.slot_assignments[0].bindings.map(b => b.full_dag_path), ["|A", "|B"]);
const empty = picker.hmbPickerClearOutlinerColor(picker.hmbPickerClearOutlinerColor(cleared, "|B"), "|A|Mesh");
assert.deepEqual(empty.slot_assignments[0], { video_slot: 1, bindings: [] });
assert.deepEqual(JSON.parse(JSON.stringify(empty)).slot_assignments, empty.slot_assignments);
const legacy = structuredClone(state);
delete legacy.slot_assignments[0].bindings[0].maya_uuid;
assert.equal(picker.hmbPickerClearOutlinerColor(legacy, "|A").slot_assignments[0].bindings.length, 2);

const tr = { outliner: "Outliner", depthPass: "Mesh", outputOn: "On", outputOff: "Off", clearOutlinerColor: "컬러 해제 (오브젝트 유지)" };
const html = picker.outlinerHtml(state, state.slot_assignments[0].bindings, tr);
assert.equal((html.match(/data-clear-color-path=/g) || []).length, 4);
assert.match(html, /data-visibility-path="\|A"[^]*?<\/button>\s*<button[^>]*data-clear-color-path="\|A"/);
assert.match(html, /data-clear-color-path="\|C"[^>]* disabled/);
assert.doesNotMatch(html, /data-clear-color-path="\|A\|Mesh"[^>]* disabled/, "Inherited eye-off must not prevent color cleanup");
const lockedHtml = picker.outlinerHtml(state, state.slot_assignments[0].bindings, tr, true);
assert.equal((lockedHtml.match(/data-clear-color-path="[^"]+"[^>]* disabled/g) || []).length, 4);

const clearButtons = [true, false].map(assigned => ({
  disabled: false, attrs: { "data-has-assigned-color": String(assigned) },
  getAttribute(name) { return this.attrs[name]; }, setAttribute(name, value) { this.attrs[name] = value; },
}));
const busyDom = { querySelectorAll: selector => selector === "[data-clear-color-path]" ? clearButtons : [] };
picker.hmbSetPickerVisibilityBusy(busyDom, true);
assert.ok(clearButtons.every(button => button.disabled));
picker.hmbSetPickerVisibilityBusy(busyDom, false);
assert.deepEqual(clearButtons.map(button => button.disabled), [false, true]);

// Execute the actual paint-first handler: no Maya command, no selection change,
// one state publication, and a live lock check for a stale enabled button.
const handlerText = source.slice(source.indexOf("  const clearOutlinerColor = (path) => {"), source.indexOf('  on(outlinerScroll, "pointerdown",'));
let live = state, locked = false;
const order = [];
const handler = new Function("currentWidgetState", "pickerLocalInteractionLocked", "hmbPickerClearOutlinerColor",
  "hmbPatchPickerOutlinerFeedback", "hmbApplyPickerPaletteSelectionToDom", "schedulePickerStatePublicationAfterPaint", "container", "tr", "hmbRememberPickerOutlinerDraft",
  "syncMaskCopy", handlerText + "\nreturn clearOutlinerColor;")(
  () => live, () => locked, picker.hmbPickerClearOutlinerColor,
  (_container, next) => { order.push("paint"); assert.equal(next.selected_color, ""); return true; },
  () => order.push("palette"), next => { order.push("publish"); live = next; }, {}, tr, picker.hmbRememberPickerOutlinerDraft,
  (next, options) => {
    assert.equal(next.selected_color, "");
    assert.deepEqual(options, { edited: true });
    order.push("mask-copy");
  },
);
locked = true; handler("|A"); assert.deepEqual(order, []);
locked = false; handler("|A"); assert.deepEqual(order, ["paint", "palette", "mask-copy", "publish"]);
handler("|A"); assert.equal(order.length, 4);
assert.deepEqual(live.videos, state.videos);

const delegation = source.slice(source.indexOf('on(outlinerScroll, "click",'), source.indexOf('on(outlinerScroll, "keydown",'));
let click, count = 0, selections = 0;
new Function("on", "outlinerScroll", "clearOutlinerColor", "clean", "currentWidgetState", "hmbNormalizeDepthSettings",
  "publishDepthSettings", "toggleOutlinerVisibility", "toggleOutlinerPath", "selectOutlinerPath", delegation)(
  (_root, _type, callback) => { click = callback; }, {}, path => { assert.equal(path, "|A"); count++; }, String,
  () => state, picker.hmbNormalizeDepthSettings, () => {}, () => {}, () => {}, () => { selections++; },
);
const button = { disabled: false, getAttribute: () => "|A" };
const event = { preventDefault() {}, stopPropagation() {}, target: { closest: selector =>
  ["[data-clear-color-path]", "[data-group-path]"].includes(selector) ? button : null } };
click(event); assert.equal(count, 1); assert.equal(selections, 0);
button.disabled = true; click(event); assert.equal(count, 1); assert.equal(selections, 0);
console.log("HMB Picker color clear: PASS (single and multi selection, duplicate colors, child/root, busy, paint-first, saved media preserved)");
