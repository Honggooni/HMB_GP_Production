// Offline widget projections only. Never open a production scene or launch a DCC.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../../widgets/HMBVideoPickerLibraryWidget_v032.js", import.meta.url));
const picker = await import(`data:text/javascript;base64,${source.toString("base64")}`);
const ids = Array.from({ length: 5 }, (_, i) => `11111111-1111-4111-8111-00000000000${i + 1}`);
const rows = ids.map((id, i) => ({ shot_uuid: id, name: `Shot ${i + 1}`, number: i + 1 }));
const empty = () => ({
  shot_publisher_instance_uuid: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  channel_uuid: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  shot_selections: rows, shot_uuid: ids[0], active_picker_shot_uuid: ids[0],
  picker_shots: rows.map(({ shot_uuid, ...row }) => ({
    ...row, workspace_uuid: shot_uuid, bound_shot_uuid: shot_uuid,
  })),
  maya_available: true, maya_executable: "C:/Maya/bin/mayabatch.exe",
  blender_available: true, blender_executable: "C:/Blender/blender.exe",
});
const paths = path => ({ scene_path: path, scene_request_path: path, scene_draft_path: path });
const switchTo = (state, i) => picker.hmbSwitchLocalPickerShot(state, ids[i]);
const reopen = state => picker.hmbSwitchLocalPickerShot(JSON.stringify(state), state.active_picker_shot_uuid);
const draft = {};
const initial = empty();
picker.hmbRememberMayaSceneDraft(draft, initial, "C:/shots/new.blend");
assert.equal(picker.hmbResolveMayaSceneDraftPath(draft, initial), "C:/shots/new.blend");
assert.equal(picker.hmbResolveMayaSceneDraftPath(draft, switchTo(initial, 1)), "");

for (const extensions of [Array(5).fill("ma"), Array(5).fill("blend"), Array(5).fill("mb"),
  ["BLEND", "ma", "MB", "blend", "MA"]]) {
  let state = empty();
  const scenes = extensions.map((ext, i) => {
    const file = `C:/shots/${i + 1}.${ext}`;
    const camera = `|camera${i}`;
    return {
      ...paths(file), scene_stage: "OUTLINER_READY", status: "OUTLINER_READY",
      native_read_ready: true, native_metadata: { scene_path: file },
      selected_camera: camera, cameras: [{ full_path: camera }],
      start_frame: 101 + i, end_frame: 121 + i, source_fps: 24 + i,
      outliner_nodes: [{ full_path: `|root${i}`, maya_uuid: `id${i}` }],
    };
  });
  for (const [i, scene] of scenes.entries()) {
    const target = switchTo(state, i);
    assert.equal(target.scene_path, "", "First open must not inherit the preceding scene");
    assert.equal(target.native_read_ready, false);
    assert.equal(picker.pickerButtonAvailability(target, scene.scene_path).readEnabled, true);
    state = reopen({ ...target, ...scene });
  }
  assert.equal(Object.keys(state.picker_scene_states).length, 5);
  // A flat projection can be empty on reopen while its authoritative record survives.
  state = reopen({ ...state, ...paths(""), native_read_ready: false, outliner_nodes: [] });
  for (const i of [4, 1, 0, 3, 2]) {
    state = switchTo(state, i);
    const scene = scenes[i];
    assert.equal(state.picker_scene_owner_uuid, ids[i]);
    assert.equal(state.scene_path, scene.scene_path);
    assert.equal(state.scene_engine, /\.blend$/i.test(scene.scene_path) ? "blender" : "maya");
    assert.equal(state.selected_camera, scene.selected_camera);
    assert.equal(state.outliner_nodes[0].full_path, scene.outliner_nodes[0].full_path);
    assert.equal(state.start_frame, scene.start_frame);
    assert.equal(state.source_fps, scene.source_fps);
    assert.equal(picker.pickerButtonAvailability(state).reload, true);
    assert.equal(picker.hmbPickerCommandPayload(state).picker_shot_uuid, ids[i]);
  }
  // Explicit host reset empties both the projection and its saved record.
  const cleared = { ...paths(""), scene_stage: "EMPTY", native_read_ready: false,
    native_metadata: {}, outliner_nodes: [], selected_camera: "", cameras: [] };
  state = reopen({ ...state, ...cleared, picker_scene_states: { ...state.picker_scene_states, [ids[2]]: cleared } });
  for (const i of [0, 1, 3, 4, 2]) {
    state = switchTo(state, i);
    assert.equal(state.scene_path, i === 2 ? "" : scenes[i].scene_path);
    assert.equal(state.native_read_ready, i !== 2);
  }
}
console.log("PASS: five independent scene slots, Maya ASCII/binary and Blender, mixed extensions, draft, reload, reopen and clear.");
