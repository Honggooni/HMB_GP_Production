import assert from "node:assert/strict";
import fs from "node:fs";


const widgetPath = new URL(
  "../../widgets/HMBVideoPickerLibraryWidget_v032.js",
  import.meta.url,
);
const widgetSource = fs.readFileSync(widgetPath, "utf8");
const widget = await import(
  `data:text/javascript;base64,${Buffer.from(widgetSource + "\nexport { hmbPatchPickerLabel };").toString("base64")}`
);


assert.equal(
  typeof widget.hmbSnapshotHistory,
  "function",
  "Snapshot history must remain an exported, directly testable state helper.",
);

const snapshotState = {
  videos: [],
  snapshots: [
    {
      snapshot_uid: "snapshot-b",
      video_uid: "video-b",
      frame: 20,
      created_at_ms: 20,
      path: "C:/shot/snapshot-b.png",
      url: "file:///C:/shot/snapshot-b.png",
      sha256: "b".repeat(64),
    },
    {
      snapshot_uid: "snapshot-a",
      video_uid: "video-a",
      frame: 10,
      created_at_ms: 10,
      path: "C:/shot/snapshot-a.png",
      url: "file:///C:/shot/snapshot-a.png",
      sha256: "a".repeat(64),
    },
    {
      snapshot_id: "legacy-stable-id",
      video_uid: "video-c",
      frame: 30,
      created_at_ms: 30,
      path: "C:/shot/snapshot-c.jpg",
      url: "file:///C:/shot/snapshot-c.jpg",
      sha256: "c".repeat(64),
    },
    {
      video_uid: "video-d",
      frame: 40,
      created_at_ms: 40,
      path: "C:/shot/snapshot-d.png",
      url: "file:///C:/shot/snapshot-d.png",
      sha256: "d".repeat(64),
      data_uri: "data:image/png;base64,RERERA==",
    },
    {
      snapshot_uid: "not-an-image",
      created_at_ms: 50,
      data_uri: "file:///C:/shot/not-an-image.png",
    },
  ],
};

const firstHistory = widget.hmbSnapshotHistory(snapshotState);
const secondHistory = widget.hmbSnapshotHistory(structuredClone(snapshotState));
assert.deepEqual(
  firstHistory.slice(0, 3).map((item) => item.snapshot_uid),
  ["snapshot-a", "snapshot-b", "legacy-stable-id"],
  "Explicit snapshot identities must survive chronological history sorting.",
);
assert.equal(firstHistory.length, 4, "Only displayable image snapshots belong to history.");
assert.match(firstHistory[3].snapshot_uid, /^snapshot-[0-9a-f]{8}$/);
assert.equal(
  firstHistory[3].snapshot_uid,
  secondHistory[3].snapshot_uid,
  "Compatibility snapshots without an explicit UID need deterministic stable identity.",
);

assert.match(widgetSource, /active_snapshot_uid: ""/);
assert.match(widgetSource, /viewport_mode: "video"/);

const normalizedViewportStart = widgetSource.indexOf("const requestedViewportMode =");
const normalizedViewportEnd = widgetSource.indexOf(
  "state.viewport_mode = viewportMode;",
  normalizedViewportStart,
);
assert.ok(normalizedViewportStart >= 0 && normalizedViewportEnd > normalizedViewportStart);
const normalizedViewportSource = widgetSource.slice(
  normalizedViewportStart,
  normalizedViewportEnd + "state.viewport_mode = viewportMode;".length,
);
assert.match(normalizedViewportSource, /source\?\.viewport_mode/);
assert.match(
  normalizedViewportSource,
  /state\.snapshot_active && activeSnapshotUid \? "snapshot" : "video"/,
  "A successful snapshot backend echo must normalize directly into snapshot mode.",
);
assert.match(normalizedViewportSource, /state\.viewport_mode = viewportMode/);

const viewportModeStart = widgetSource.indexOf("const viewportMode =");
const forceVideoStart = widgetSource.indexOf("const forceVideoPreview", viewportModeStart);
assert.ok(viewportModeStart >= 0 && forceVideoStart > viewportModeStart);
const viewportModeSource = widgetSource.slice(viewportModeStart, forceVideoStart);
assert.match(viewportModeSource, /viewportMode === "snapshot"/);
assert.match(viewportModeSource, /hmbPauseVideoPickerWithDebt\(retainedViewportVideo\)/);
assert.match(viewportModeSource, /delete container\.__hmbAutoplayVideoUid/);
assert.match(viewportModeSource, /delete container\.__hmbForceVideoPreviewUid/);

const selectedSnapshotStart = widgetSource.indexOf("const selectedSnapshot =");
const initialViewportFrameStart = widgetSource.indexOf(
  "const initialViewportFrame",
  selectedSnapshotStart,
);
assert.ok(selectedSnapshotStart >= 0 && initialViewportFrameStart > selectedSnapshotStart);
const selectedSnapshotSource = widgetSource.slice(
  selectedSnapshotStart,
  initialViewportFrameStart,
);
assert.match(
  selectedSnapshotSource,
  /snapshotHistory\.find\([\s\S]*?snapshot_uid[\s\S]*?active_snapshot_uid[\s\S]*?\|\|\s*\(viewportMode === "snapshot" \? snapshotHistory\.at\(-1\) : null\)/,
);
assert.match(
  selectedSnapshotSource,
  /snapshotForViewport = !initialToolPreview && viewportMode === "snapshot"[\s\S]*?hmbSnapshotMediaUrl\(selectedSnapshot\)/,
  "Snapshot media remains available in Video Output but cannot occupy an independent tool viewport.",
);
assert.doesNotMatch(
  JSON.stringify(firstHistory),
  /data:image\//,
  "Durable Snapshot history must not retain base64 image payloads.",
);
assert.doesNotMatch(
  selectedSnapshotSource,
  /previewOrder|selectedSlot|video_slot/,
  "An active snapshot must render even when no video is selected.",
);

assert.match(widgetSource, /id="picker-snapshot-image"/);
assert.match(widgetSource, /id="picker-video"/);

const viewportMarkupStart = widgetSource.indexOf('class="panel viewport-panel"');
const snapshotToolbarStart = widgetSource.indexOf('class="snapshot-toolbar"', viewportMarkupStart);
const generateToolbarStart = widgetSource.indexOf('class="generate-playblast-toolbar"', viewportMarkupStart);
const viewportTitleStart = widgetSource.indexOf('class="panel-title viewport-title"', viewportMarkupStart);
const viewportStageStart = widgetSource.indexOf('class="viewport-stage"', viewportMarkupStart);
const frameStripStart = widgetSource.indexOf('class="frame-info-strip"', viewportMarkupStart);
const toolsPanelStart = widgetSource.indexOf('class="picker-tools-panel ', viewportMarkupStart);
const rightStackStart = widgetSource.indexOf('class="right-stack"', viewportMarkupStart);
const rightStackEnd = widgetSource.indexOf("</aside>", rightStackStart);
assert.ok(viewportMarkupStart >= 0 && snapshotToolbarStart > viewportMarkupStart);
assert.ok(
  viewportTitleStart < viewportStageStart
    && viewportStageStart < frameStripStart
    && frameStripStart < snapshotToolbarStart
    && snapshotToolbarStart < generateToolbarStart
    && generateToolbarStart < toolsPanelStart,
  "The frame strip belongs immediately above Snapshot/CAM and Generate, ahead of the alternate tools panel.",
);
const viewportMarkup = widgetSource.slice(viewportMarkupStart, toolsPanelStart);
const frameStripMarkup = widgetSource.slice(frameStripStart, snapshotToolbarStart);
assert.doesNotMatch(viewportMarkup, /playblast-settings-toolbar|settings-grid-inline|data-picker-engine-metadata|tr\.frameRange/);
for (const id of ["frame-info-frame", "playblast-resolution", "playblast-custom-resolution", "frame-info-fps", "frame-info-total"]) {
  assert.equal(viewportMarkup.split('id="' + id + '"').length - 1, 1, "Use one " + id + " in the viewport");
  assert.ok(frameStripMarkup.includes('id="' + id + '"'), id + " must be in the frame strip");
}
assert.match(
  frameStripMarkup,
  /id="frame-info-frame"[\s\S]*?id="playblast-resolution"[\s\S]*?id="frame-info-fps"[\s\S]*?frame-output-format[\s\S]*?H\.264[\s\S]*?id="frame-info-total"/,
  "Resolution and H.264 must sit between frame, FPS and total length in the playback strip.",
);
assert.equal((widgetSource.match(/id="run-video"/g) || []).length, 1);
assert.match(
  widgetSource.slice(generateToolbarStart, toolsPanelStart),
  /role="group"[^>]*aria-label="\$\{escapeHtml\(tr\.generate\)\}"[\s\S]*?id="run-video"[^>]*aria-label="\$\{escapeHtml\(runAction\.label\)\}"/,
  "The Generate row keeps its control identity and names the shared Maya input and destination Shot.",
);
assert.match(widgetSource.slice(rightStackStart, rightStackEnd), /video-assets-section/);
assert.doesNotMatch(widgetSource.slice(rightStackStart, rightStackEnd), /playblast-settings-section/);
assert.match(widgetSource, /const HMB_DEFAULT_NODE_WIDTH = 1600/);
assert.match(widgetSource, /const HMB_DEFAULT_NODE_HEIGHT = 1200/);
assert.match(widgetSource, /data-resize-section="color"/);
assert.doesNotMatch(widgetSource, /data-resize-panel|panel-resize-handle/);
assert.match(
  widgetSource,
  /const viewportModeLabel = snapshotForViewport \? hmbSnapshotViewportLabel\(selectedSnapshot, tr\) : \(tr\.preview \|\| "Video"\)/,
);
assert.match(
  widgetSource,
  /class="panel-title viewport-title"[^\n]*\$\{escapeHtml\(viewportModeLabel\)\}/,
  "The shared viewport title must expose Snapshot versus Video mode.",
);

for (const removedOpenContract of [
  /id="open-video"/,
  /id="open-video-file"/,
  /__hmbOpenedVideoUrl/,
  /__hmbOpenedVideoName/,
  /URL\.createObjectURL/,
  /URL\.revokeObjectURL/,
]) {
  assert.doesNotMatch(widgetSource, removedOpenContract);
}
assert.doesNotMatch(widgetSource, /id="video-prev-frame"|id="video-next-frame"/);
assert.match(widgetSource, /id="snapshot-prev"/);
assert.match(widgetSource, /id="video-play-toggle"/);
assert.match(widgetSource, /id="snapshot-next"/);

const snapshotNavigationStart = widgetSource.indexOf("const showAdjacentSnapshot =");
const mainTransportStart = widgetSource.indexOf(
  "on(playToggleButton, \"click\"",
  snapshotNavigationStart,
);
assert.ok(snapshotNavigationStart >= 0 && mainTransportStart > snapshotNavigationStart);
const snapshotNavigationSource = widgetSource.slice(
  snapshotNavigationStart,
  mainTransportStart,
);
assert.match(snapshotNavigationSource, /hmbSnapshotHistory\(liveState\)/);
assert.match(snapshotNavigationSource, /liveState\.active_snapshot_uid/);
assert.match(
  snapshotNavigationSource,
  /\(activeIndex \+ step \+ liveHistory\.length\) % liveHistory\.length/,
  "Snapshot navigation must wrap at both history ends.",
);
assert.match(snapshotNavigationSource, /viewport_mode: "snapshot"/);
assert.match(snapshotNavigationSource, /active_snapshot_uid: clean\(target\.snapshot_uid\)/);
assert.match(snapshotNavigationSource, /delete container\.__hmbAutoplayVideoUid/);
assert.match(snapshotNavigationSource, /delete container\.__hmbForceVideoPreviewUid/);
assert.match(snapshotNavigationSource, /#snapshot-prev/);
assert.match(snapshotNavigationSource, /#snapshot-next/);

const mainTransportEnd = widgetSource.indexOf(
  "on(videoSeekInput, \"input\"",
  mainTransportStart,
);
const mainTransportSource = widgetSource.slice(mainTransportStart, mainTransportEnd);
assert.match(mainTransportSource, /const liveState = currentWidgetState\(\)/);
assert.match(mainTransportSource, /viewport_mode: "video", snapshot_active: false/);
assert.match(mainTransportSource, /hmbPatchVideoPickerPreviewDom\(container, nextState/);
assert.match(mainTransportSource, /mediaController\.refresh\(nextState\)/);
assert.match(mainTransportSource, /mediaController\.togglePlayback\(\)/);
assert.match(mainTransportSource, /commit\(nextState, \{ suppressMatchingEcho: true \}\)/);
assert.match(
  widgetSource,
  /hmbPatchPickerLabel\(playToggle, playing \? "Ⅱ" : "▶"\)/,
  "The single central transport must switch between play and pause glyphs.",
);
let glyph = "▶";
let writes = 0;
const labelNode = {
  nodeType: 3,
  set data(value) { writes += 1; glyph = value; },
};
const transport = {
  firstChild: labelNode,
  lastChild: labelNode,
  get textContent() { return glyph; },
};
for (const value of ["Ⅱ", "Ⅱ", "▶", "▶"]) {
  widget.hmbPatchPickerLabel(transport, value);
  assert.equal(transport.textContent, value);
}
assert.equal(writes, 2, "Redundant playback events must leave the existing text node alone.");

const cardPlaybackStart = widgetSource.indexOf(
  "const playInPreview = (event, button) =>",
  widgetSource.indexOf('on(container.querySelector("#import-video-asset"), "change"'),
);
const cardPlaybackEnd = widgetSource.indexOf(
  "const toggleVideoSelection = (event, selectionSurface) =>",
  cardPlaybackStart,
);
const cardPlaybackSource = widgetSource.slice(cardPlaybackStart, cardPlaybackEnd);
assert.match(cardPlaybackSource, /container\.__hmbAutoplayVideoUid = uid/);
assert.match(cardPlaybackSource, /container\.__hmbForceVideoPreviewUid = uid/);
assert.match(
  cardPlaybackSource,
  /hmbPreviewVideoAsset\(liveState, uid\)[\s\S]*?hmbPatchVideoPickerPreviewDom\(container, nextState, tr, \{[\s\S]*?autoplay: true,[\s\S]*?Video-card playback[\s\S]*?commit\(nextState, \{ suppressMatchingEcho: true \}\)/,
);

const createSnapshotStart = widgetSource.indexOf(
  'on(container.querySelector("#create-snapshot")',
);
const deleteSnapshotStart = widgetSource.indexOf(
  'on(container.querySelector("#delete-snapshot")',
  createSnapshotStart,
);
const snapshotCreateSource = widgetSource.slice(createSnapshotStart, deleteSnapshotStart);
assert.match(snapshotCreateSource, /dispatchCommand\("render_snapshot"/);
assert.match(
  snapshotCreateSource,
  /video_uid: clean\(currentLocal\.preview_video_uid \|\| currentLocal\.selected_video_uid\)/,
);

const deleteSnapshotEnd = widgetSource.indexOf(
  'on(container.querySelector("#run-video")',
  deleteSnapshotStart,
);
const snapshotDeleteSource = widgetSource.slice(deleteSnapshotStart, deleteSnapshotEnd);
assert.match(snapshotDeleteSource, /hmbSnapshotHistory\(currentLocal\)\.find/);
assert.match(snapshotDeleteSource, /active_snapshot_uid/);
assert.match(snapshotDeleteSource, /dispatchCommand\("delete_snapshot"/);
assert.match(snapshotDeleteSource, /snapshot_uid: clean\(activeSnapshot\.snapshot_uid\)/);

console.log(
  "HMB VideoPicker snapshot viewport regression: PASS "
  + "(stable UID history, shared Snapshot/Video viewport, circular snapshot navigation, exact commands)",
);
