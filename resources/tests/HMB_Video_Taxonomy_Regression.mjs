import assert from "node:assert/strict";
import {
  compatibleVideoRoleChoices,
  hmbSyncSelectOptions,
  hmbVideoCustomFieldsVisibility,
  normalizeState,
  normalizeVideoTaxonomy,
  primaryVideoTypeChoices,
} from "../../widgets/HMBPromptLibraryScopedBindingWidget.js";

// Legacy wire metadata is derived state and cannot survive without an exact
// current authoring pair.
const legacy = normalizeState({
  videos: [{
    present: true,
    label: "legacy.mp4",
    source_type: "Unified Shot-Control Video",
    control_role: "Primary Unified Shot Control",
    custom_source_type: "Keep custom source",
    custom_control_role: "Keep custom role",
  }],
});
assert.equal(legacy.videos[0].video_main_type, "Select Video Main Type");
assert.equal(legacy.videos[0].video_sub_type, "");
assert.equal(legacy.videos[0].source_type, "Role Required / Select Video Type");
assert.equal(legacy.videos[0].control_role, "");
assert.equal(legacy.videos[0].custom_source_type, "Keep custom source");
assert.equal(legacy.videos[0].custom_control_role, "Keep custom role");
assert.equal(legacy.videos[0].label, "legacy.mp4");

// Exact current pairs continue deriving their Agent wire metadata.
const expected = new Map([
  ["Maya Preview / Playblast\0Original Preview", ["Unified Shot-Control Video", "Primary Unified Shot Control"]],
  ["Maya Preview / Playblast\0Mask", ["Maya Preview / Playblast", "Mask / Guide Only"]],
  ["Maya Preview / Playblast\0Depth", ["Depth / Spatial Reference", "Spatial Alignment Verification Only"]],
  ["Maya Preview / Playblast\0Motion Guide", ["Motion Guide / Retargeting Reference", "Derived Motion Decoding Only"]],
  ["Maya Preview / Playblast\0Timing / Edit", ["Timing / Edit Reference", "Timing Only"]],
  ["Blender Preview / Render\0Original Preview", ["Unified Shot-Control Video", "Primary Unified Shot Control"]],
  ["Blender Preview / Render\0Mask", ["Mask / Control Reference", "Mask / Guide Only"]],
  ["Blender Preview / Render\0Depth", ["Depth / Spatial Reference", "Spatial Alignment Verification Only"]],
  ["Blender Preview / Render\0Motion Guide", ["Motion Guide / Retargeting Reference", "Derived Motion Decoding Only"]],
  ["Blender Preview / Render\0Timing / Edit", ["Timing / Edit Reference", "Timing Only"]],
  ["Motion Reference\0Local Motion", ["Motion Reference", "Local Motion Detail Only"]],
  ["Motion Reference\0Secondary Motion", ["Motion Reference", "Secondary Motion Only"]],
  ["Motion Reference\0Layout Reference", ["Motion Reference", "Camera / Layout Preserved; Free Character Motion"]],
  ["Scene / Look Reference\0Camera / Layout", ["Camera / Layout Reference", "Spatial Alignment Verification Only"]],
  ["Scene / Look Reference\0Lighting / Look", ["Lighting / Look Reference", "Lighting / Look Only"]],
  ["Scene / Look Reference\0Composition", ["Camera / Layout Reference", "Local Composition Check Only"]],
  ["FX Reference\0FX Effect Only", ["FX Reference", "FX Effect Only"]],
  ["Custom / Context\0Context", ["Custom", "Context Only"]],
  ["Custom / Context\0Custom", ["Custom", "Custom Role"]],
]);
for (const [key, wirePair] of expected) {
  const [mainType, subType] = key.split("\0");
  const item = {
    video_main_type: mainType,
    video_sub_type: subType,
    source_type: "stale source",
    control_role: "stale role",
  };
  normalizeVideoTaxonomy(item);
  assert.deepEqual([item.source_type, item.control_role], wirePair, key);
  assert.ok(compatibleVideoRoleChoices(item).includes(subType), key);
}

// Switching the main type retains the previous subtype until the next edit.
// Only fields consumed by that exact pair may be shown. Preserve both drafts.
const draft = { custom_source_type: "Video note", custom_control_role: "Next shot entry" };
for (const [video_main_type, video_sub_type, sourceVisible, roleVisible] of [
  ["Custom / Context", "Custom", true, true],
  ["Motion Reference", "Custom", false, false],
  ["Custom / Context", "FX Effect Only", false, false],
  ["Custom / Context", "", false, false],
  ["Custom / Context", "Analysis", false, false],
  ["Custom / Context", "Context", true, false],
]) {
  const item = { ...draft, video_main_type, video_sub_type };
  normalizeVideoTaxonomy(item);
  assert.deepEqual(hmbVideoCustomFieldsVisibility(item), { sourceVisible, roleVisible },
    `${video_main_type} / ${video_sub_type}`);
  assert.equal(item.custom_source_type, draft.custom_source_type);
  assert.equal(item.custom_control_role, draft.custom_control_role);
}

// Unknown/retired/custom vocabulary is user meaning, not migration input;
// only stale derived wire fields are cleared.
for (const [mainType, subType] of [
  ["FX / Simulation Reference", "Explosion"],
  ["Depth", "Depth / Spatial"],
  ["Motion Guide", "Retargeting Guide"],
  ["Future Video", "Director Scope"],
]) {
  const item = {
    video_main_type: mainType,
    video_sub_type: subType,
    source_type: "Authored source",
    control_role: "Authored role",
    custom_source_type: "Keep source note",
    custom_control_role: "Keep role note",
  };
  assert.deepEqual(normalizeVideoTaxonomy(item), [mainType, subType]);
  assert.equal(item.source_type, "Role Required / Select Video Type");
  assert.equal(item.control_role, "");
  assert.equal(item.custom_source_type, "Keep source note");
  assert.equal(item.custom_control_role, "Keep role note");
  assert.ok(primaryVideoTypeChoices(mainType).includes(mainType));
  assert.ok(compatibleVideoRoleChoices(item).includes(subType));
}

const verbatimKeepOut = "  preserve first line  \nrepeat\nrepeat\n";
const noLegacyTextMigration = normalizeState({
  videos: [{ present: true, label: "clip", keep_out: verbatimKeepOut }],
  text: {
    VIDEO_VFX: "current VFX text",
    FX_ADDITIONAL_INSTRUCTION: "retired VFX text",
    FALLBACK_INSTRUCTION: "retired fallback",
    VIDEO_CONTEXT: "retired context",
    VIDEO_MARKER: "retired marker",
    VIDEO_DESCRIPTION: "retired description",
  },
});
assert.equal(noLegacyTextMigration.videos[0].keep_out, verbatimKeepOut);
assert.equal(noLegacyTextMigration.text.VIDEO_VFX, "current VFX text");

assert.deepEqual(
  primaryVideoTypeChoices(),
  [
    "Select Video Main Type",
    "Maya Preview / Playblast",
    "Blender Preview / Render",
    "Motion Reference",
    "Scene / Look Reference",
    "FX Reference",
    "Custom / Context",
  ],
);
assert.deepEqual(
  compatibleVideoRoleChoices({ video_main_type: "Maya Preview / Playblast" }),
  ["Original Preview", "Mask", "Depth", "Motion Guide", "Timing / Edit", "Analysis"],
);
assert.deepEqual(
  compatibleVideoRoleChoices({ video_main_type: "Blender Preview / Render" }),
  ["Original Preview", "Mask", "Depth", "Motion Guide", "Timing / Edit", "Analysis"],
);
const blenderCompanions = normalizeState({ videos: [
  { slot: 1, label: "depth.mp4", present: true, media_kind: "blender_depth_render" },
  { slot: 2, label: "motion.mp4", present: true, media_kind: "blender_motion_guide",
    picker_motion_guide_summary: { profile: "hmb_blender_motion_guide_v1", semantic_face: true,
      target_count: 1, channel_count: 3, semantic_groups: ["brow"],
      final_blendshape_values_in_sidecar: true } },
] });
assert.deepEqual(blenderCompanions.videos.slice(0, 2).map((item) => item.picker_companion_kind), ["depth", "motion_guide"]);
assert.equal(blenderCompanions.videos[1].picker_motion_guide_summary.profile, "hmb_blender_motion_guide_v1");
assert.equal(blenderCompanions.videos[1].picker_motion_guide_summary.semantic_face, false);
assert.equal(blenderCompanions.videos[1].picker_motion_guide_summary.target_count, 0);
assert.deepEqual(blenderCompanions.videos[1].picker_motion_guide_summary.semantic_groups, []);
assert.deepEqual(
  compatibleVideoRoleChoices({ video_main_type: "Motion Reference" }),
  ["Local Motion", "Secondary Motion", "Layout Reference", "Analysis"],
);

// Saved UI state and every subtype transition use the same explicit wire
// mapping. No old Original Preview lock survives selecting Layout Reference.
let layoutState = normalizeState({ videos: [{
  present: true, label: "blocking.mp4", video_uid: "blocking",
  video_main_type: "Motion Reference", video_sub_type: "Layout Reference",
  control_role: "Primary Unified Shot Control", custom_control_role: "Authored note",
}] });
for (let round = 0; round < 25; round++) {
  const restored = normalizeState(JSON.parse(JSON.stringify(layoutState)));
  assert.deepEqual(restored, layoutState);
  layoutState = restored;
}
for (const [key, wirePair] of expected) {
  const [mainType, subType] = key.split("\0");
  const item = { ...layoutState.videos[0], video_main_type: mainType, video_sub_type: subType };
  normalizeVideoTaxonomy(item);
  assert.deepEqual([item.source_type, item.control_role], wirePair);
  assert.equal(item.custom_control_role, "Authored note");
}
for (const [language, label] of [["ko", "레이아웃 참조"], ["en", "Layout Reference"]]) {
  const select = { options: [], innerHTML: "", value: "" };
  hmbSyncSelectOptions(
    select, compatibleVideoRoleChoices(layoutState.videos[0]), "Layout Reference", "",
    normalizeState({ ui: { language } }),
  );
  assert.equal(select.value, "Layout Reference");
  assert.ok(select.innerHTML.includes(`value="Layout Reference" selected>${label}</option>`));
  assert.equal((select.innerHTML.match(/<option /g) || []).length, 4);
}

// Picker provenance sanitization must not rewrite its captured taxonomy values.
const pickerState = normalizeState({
  videos: [{
    slot: 1,
    present: true,
    label: "picker-depth",
    video_main_type: "Scene / Look Reference",
    video_sub_type: "Depth / Spatial",
    picker_auto_video_main_type: "Depth",
    picker_auto_video_sub_type: "Depth / Spatial",
    picker_auto_depth: {
      pair_run_id: "depth-pair",
      fields: {
        video_main_type: { assigned: "Depth", previous: "Scene / Look Reference" },
        video_sub_type: { assigned: "Depth / Spatial", previous: "Director Depth" },
      },
    },
  }],
});
const pickerVideo = pickerState.videos[0];
assert.equal(pickerVideo.video_main_type, "Scene / Look Reference");
assert.equal(pickerVideo.video_sub_type, "Depth / Spatial");
assert.equal(pickerVideo.picker_auto_video_main_type, "Depth");
assert.equal(pickerVideo.picker_auto_video_sub_type, "Depth / Spatial");
assert.deepEqual(pickerVideo.picker_auto_depth.fields.video_main_type, {
  assigned: "Depth",
  previous: "Scene / Look Reference",
});
assert.deepEqual(pickerVideo.picker_auto_depth.fields.video_sub_type, {
  assigned: "Depth / Spatial",
  previous: "Director Depth",
});
assert.deepEqual(
  normalizeState(JSON.parse(JSON.stringify(pickerState))).videos[0],
  pickerVideo,
  "Repeated normalization must preserve user taxonomy and provenance.",
);

console.log("HMB compact video taxonomy widget regression: PASS");
