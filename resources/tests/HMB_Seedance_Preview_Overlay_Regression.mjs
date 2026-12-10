import assert from "node:assert/strict";
import fs from "node:fs";


const widgetPath = new URL("../../widgets/HMBSeedanceGenerationWidget.js", import.meta.url);
const widgetSource = fs.readFileSync(widgetPath, "utf8");
const widget = await import(
  `data:text/javascript;base64,${Buffer.from(widgetSource).toString("base64")}`
);

const generation = (phase, overrides = {}) => ({
  schema: "hmb-seedance-generation-preview",
  version: 1,
  phase,
  job_id: "broker-job-existing-1",
  started_at_ms: 10_000,
  elapsed_seconds: 151,
  guidance: "",
  action: "none",
  has_existing_video: false,
  media_revision: 0,
  ...overrides,
});

assert.equal(typeof widget.hmbSeedanceGenerationPreview, "function");
assert.equal(typeof widget.hmbSeedancePreviewPresentation, "function");
assert.equal(typeof widget.hmbSeedancePreviewMutationIsRelevant, "function");
assert.equal(
  widget.HMB_SEEDANCE_PREVIEW_ACTION_WATCHDOG_MS,
  10_000,
  "The overlay transport watchdog must release an unacknowledged request after ten seconds.",
);

assert.deepEqual(widget.hmbSeedanceGenerationPreview({ schema: "foreign", version: 99 }), {
  schema: "hmb-seedance-generation-preview",
  version: 1,
  phase: "idle",
  job_id: "",
  started_at_ms: 0,
  elapsed_seconds: 0,
  guidance: "",
  action: "none",
  has_existing_video: false,
  media_revision: 0,
});

for (const [phase, expectedTitle] of Object.entries({
  preparing: "준비 중…",
  submitting: "작업 제출 중…",
  queued: "렌더 대기 중…",
  running: "렌더 중…",
  retrieving: "기존 작업 결과 확인 중…",
  downloading: "완료된 영상 다운로드 중…",
  verifying: "영상 검증 중…",
  cancelled_locally: "로컬 조회가 중단되었습니다",
  timed_out: "자동 조회 시간이 초과되었습니다",
  submission_unknown: "제출 결과 확인이 필요합니다",
  failed: "영상 생성에 실패했습니다",
})) {
  const presentation = widget.hmbSeedancePreviewPresentation(generation(phase));
  assert.equal(presentation.visible, true, `${phase} must remain visible in the native preview.`);
  assert.equal(presentation.mode, "center", `${phase} must use the empty-preview centre.`);
  assert.equal(presentation.title, expectedTitle);
}

assert.equal(
  widget.hmbSeedancePreviewPresentation(generation("running")).elapsed,
  "02:31",
  "Running status must expose a stable elapsed-time label.",
);
assert.equal(
  widget.hmbSeedancePreviewPresentation(generation("queued")).busy,
  true,
  "Queued work is active and must not resemble an empty black preview.",
);
assert.equal(
  widget.hmbSeedancePreviewPresentation(generation("running", {
    has_existing_video: true,
  }), { visibleVideo: true, playableVideo: true }).mode,
  "badge",
  "A new render retains the upper-left status over previously loaded media.",
);

const awaitingCanPlay = widget.hmbSeedancePreviewPresentation(generation("succeeded"), {
  playableVideo: false,
  visibleVideo: true,
});
assert.equal(awaitingCanPlay.visible, false, "An existing native original player owns its loading state.");
assert.equal(
  widget.hmbSeedancePreviewPresentation(generation("succeeded"), {
    visibleVideo: false, playableVideo: false,
  }).title,
  "완료 영상을 준비 중…",
  "A completed result without any native player may still show preparation status.",
);
assert.equal(
  widget.hmbSeedancePreviewPresentation(generation("succeeded"), {
    playableVideo: true,
    visibleVideo: true,
  }).visible,
  false,
  "A playable original must retain its native playback controls.",
);
const unsupportedMovPreview = widget.hmbSeedancePreviewPresentation(
  generation("succeeded"),
  {
    playableVideo: false,
    visibleVideo: true,
    previewError: true,
    mediaFormat: "mov",
  },
);
assert.equal(unsupportedMovPreview.visible, false, "A native MOV error must remain owned by Griptape's default player.");
assert.equal(unsupportedMovPreview.busy, false);
assert.equal(unsupportedMovPreview.action, "none");
assert.doesNotMatch(unsupportedMovPreview.title, /MOV|미리보기 불가|재생 다시 시도/);

for (const phase of ["cancelled_locally", "timed_out", "submission_unknown"]) {
  const presentation = widget.hmbSeedancePreviewPresentation(generation(phase, {
    action: "refresh_existing",
  }));
  assert.equal(presentation.action, "refresh_existing");
  assert.equal(presentation.tone, "warning");
}

assert.match(widgetSource, /\[data-parameter-name=['"]video_url['"]\]/);
assert.match(widgetSource, /\[data-vp-video-area\]/);
assert.equal(
  (widgetSource.match(/generation_refresh/g) || []).length,
  0,
  "Preview retrieval must never find or click React's native ParameterButton.",
);
assert.equal(
  (widgetSource.match(/return\s+latestProps\.onChange\s*\(\s*\{/g) || []).length,
  1,
  "The hidden command bridge must own exactly one action-only onChange call site.",
);
assert.doesNotMatch(
  widgetSource,
  /refreshButton\.disabled\s*=/,
  "The overlay must never mutate React-owned native ParameterButton state.",
);
assert.doesNotMatch(
  widgetSource,
  /\b(?:fetch|XMLHttpRequest|WebSocket)\s*\(/,
  "The widget must never contact the Broker or submit/retrieve a task itself.",
);

class FakeStyle {
  constructor() { this.values = new Map(); }
  setProperty(name, value) { this.values.set(String(name), String(value)); }
  getPropertyValue(name) { return this.values.get(String(name)) || ""; }
  removeProperty(name) { this.values.delete(String(name)); }
}

class FakeClassList {
  constructor(element) { this.element = element; }
  values() { return new Set(String(this.element.className || "").split(/\s+/).filter(Boolean)); }
  contains(name) { return this.values().has(String(name)); }
  add(...names) {
    const values = this.values();
    names.forEach((name) => values.add(String(name)));
    this.element.className = [...values].join(" ");
  }
  remove(...names) {
    const values = this.values();
    names.forEach((name) => values.delete(String(name)));
    this.element.className = [...values].join(" ");
  }
}

function attributeDatasetKey(name) {
  return String(name).slice(5).replace(/-([a-z])/g, (_all, letter) => letter.toUpperCase());
}

function matchesSelector(element, selector) {
  const candidate = String(selector || "").trim();
  if (!candidate) return false;
  if (candidate.startsWith(".")) return element.classList.contains(candidate.slice(1));
  const attributeMatch = candidate.match(/^([a-z0-9-]+)?\[([^=\]]+)(?:=["']([^"']*)["'])?\]$/i);
  if (attributeMatch) {
    const [, tagName, name, expected] = attributeMatch;
    if (tagName && element.tagName !== tagName.toUpperCase()) return false;
    if (!element.hasAttribute(name)) return false;
    return expected === undefined || element.getAttribute(name) === expected;
  }
  return element.tagName === candidate.toUpperCase();
}

class FakeElement {
  constructor(tagName, ownerDocument) {
    this.tagName = String(tagName).toUpperCase();
    this.ownerDocument = ownerDocument;
    this.parentElement = null;
    this.children = [];
    this.attributes = new Map();
    this.dataset = {};
    this.style = new FakeStyle();
    this.className = "";
    this.classList = new FakeClassList(this);
    this.listeners = new Map();
    this.textContent = "";
    this.disabled = false;
    this.readyState = 0;
    this.src = "";
    this.currentSrc = "";
    this.loadCount = 0;
  }
  append(...children) { children.forEach((child) => this.appendChild(child)); }
  appendChild(child) {
    if (child.parentElement) child.remove();
    child.parentElement = this;
    this.children.push(child);
    return child;
  }
  contains(target) {
    if (target === this) return true;
    return this.children.some((child) => child.contains(target));
  }
  setAttribute(name, value) {
    this.attributes.set(String(name), String(value));
    if (name === "src") this.src = String(value);
    if (name === "class") this.className = String(value);
    if (String(name).startsWith("data-")) {
      this.dataset[attributeDatasetKey(name)] = String(value);
    }
  }
  getAttribute(name) { return this.attributes.get(String(name)) || ""; }
  hasAttribute(name) { return this.attributes.has(String(name)); }
  removeAttribute(name) {
    this.attributes.delete(String(name));
    if (String(name).startsWith("data-")) delete this.dataset[attributeDatasetKey(name)];
  }
  querySelector(selector) {
    for (const child of this.children) {
      if (matchesSelector(child, selector)) return child;
      const nested = child.querySelector(selector);
      if (nested) return nested;
    }
    return null;
  }
  querySelectorAll(selector) {
    const found = [];
    for (const child of this.children) {
      if (matchesSelector(child, selector)) found.push(child);
      found.push(...child.querySelectorAll(selector));
    }
    return found;
  }
  addEventListener(type, listener) {
    const listeners = this.listeners.get(type) || [];
    listeners.push(listener);
    this.listeners.set(type, listeners);
  }
  removeEventListener(type, listener) {
    this.listeners.set(type, (this.listeners.get(type) || []).filter((item) => item !== listener));
  }
  fire(type) {
    const event = {
      type,
      target: this,
      preventDefault() {},
      stopPropagation() {},
    };
    for (const listener of [...(this.listeners.get(type) || [])]) listener(event);
  }
  click() { this.fire("click"); }
  load() {
    this.loadCount += 1;
    this.readyState = 0;
  }
  remove() {
    if (!this.parentElement) return;
    this.parentElement.children = this.parentElement.children.filter((child) => child !== this);
    this.parentElement = null;
  }
}

const fakeDocument = {
  createElement(tagName) { return new FakeElement(tagName, fakeDocument); },
};
const element = (tagName, className = "", attributes = {}) => {
  const value = fakeDocument.createElement(tagName);
  value.className = className;
  for (const [name, content] of Object.entries(attributes)) value.setAttribute(name, content);
  return value;
};

function previewFixture() {
  const nodeRoot = element("div", "react-flow__node");
  const widgetParent = element("div");
  const container = element("div", "seedance-widget");
  const parameter = element("div", "video_url", { "data-parameter-name": "video_url" });
  const region = element("div", "relative bg-black overflow-hidden", {
    "data-vp-video-area": "true",
  });
  const commandParameter = element("div", "HMB_SEEDANCE_REFRESH_COMMAND", {
    "data-parameter-name": "HMB_SEEDANCE_REFRESH_COMMAND",
  });
  const commandContainer = element("div", "seedance-command-widget");
  widgetParent.append(container);
  parameter.append(region);
  commandParameter.append(commandContainer);
  nodeRoot.append(widgetParent, parameter, commandParameter);
  return {
    nodeRoot,
    container,
    parameter,
    region,
    commandContainer,
  };
}

function installCommandBridge(current, onChange) {
  return widget.default(current.commandContainer, {
    value: {
      schema: "hmb-seedance-refresh-command",
      version: 1,
      action: "none",
      action_id: "",
      issued_at_ms: 0,
    },
    onChange,
  });
}

function assertRefreshCommand(value) {
  assert.equal(value?.schema, "hmb-seedance-refresh-command");
  assert.equal(value?.version, 1);
  assert.equal(value?.action, "refresh_existing");
  assert.match(String(value?.action_id || ""), /^refresh-/);
  assert.ok(Number.isSafeInteger(value?.issued_at_ms) && value.issued_at_ms > 0);
  assert.equal("job_id" in value, false, "The browser must not nominate a Broker task ID.");
  assert.deepEqual(
    Object.keys(value).sort(),
    ["action", "action_id", "issued_at_ms", "schema", "version"],
    "The command transport must not echo Shot/catalog/generation state.",
  );
}

const mutationFixture = previewFixture();
const nodeResizer = element("div", "react-flow__node-resizer");
assert.equal(
  widget.hmbSeedancePreviewMutationIsRelevant({
    type: "childList",
    target: mutationFixture.nodeRoot,
    addedNodes: [nodeResizer],
    removedNodes: [],
  }),
  false,
  "React Flow resizer mutations must not trigger a preview rescan.",
);
assert.equal(
  widget.hmbSeedancePreviewMutationIsRelevant({
    type: "attributes",
    attributeName: "class",
    target: mutationFixture.nodeRoot,
    addedNodes: [],
    removedNodes: [],
  }),
  false,
  "Whole-node selection/class mutations must not trigger a preview rescan.",
);
const mutationOverlay = element("div", "hmb-seedance-preview-overlay");
mutationFixture.region.append(mutationOverlay);
assert.equal(
  widget.hmbSeedancePreviewMutationIsRelevant({
    type: "childList",
    target: mutationFixture.region,
    addedNodes: [mutationOverlay],
    removedNodes: [],
  }),
  false,
  "Mounting the overlay inside the preview region must not rescan itself.",
);
assert.equal(
  widget.hmbSeedancePreviewMutationIsRelevant({
    type: "childList",
    target: mutationOverlay,
    addedNodes: [element("span")],
    removedNodes: [],
  }),
  false,
  "The overlay's own DOM writes must not recursively schedule itself.",
);
assert.equal(
  widget.hmbSeedancePreviewMutationIsRelevant({
    type: "attributes",
    attributeName: "data-raw-video-value",
    target: mutationFixture.parameter,
    addedNodes: [],
    removedNodes: [],
  }),
  true,
  "A video_url parameter mutation must resynchronize the preview.",
);
const mutationVideo = element("video");
mutationFixture.region.append(mutationVideo);
assert.equal(
  widget.hmbSeedancePreviewMutationIsRelevant({
    type: "attributes",
    attributeName: "src",
    target: mutationVideo,
    addedNodes: [],
    removedNodes: [],
  }),
  true,
  "A native video source mutation must resynchronize the preview.",
);

const storageFailure = generation("failed", {
  action: "refresh_existing",
  save_failure: { kind: "share_unavailable", winerror: 59 },
});
for (const [kind, message] of [
  ["share_unavailable", /네트워크 연결/], ["permission_denied", /쓰기 권한/], ["destination_error", /경로와 남은 공간/],
]) {
  const presentation = widget.hmbSeedancePreviewPresentation({
    ...storageFailure, save_failure: { kind, winerror: null },
  }, { visibleVideo: true });
  assert.match(presentation.detail, message);
  assert.doesNotMatch(presentation.detail, /Windows 오류/);
  assert.equal(presentation.mode, "badge");
  assert.equal(presentation.busy, false);
}
for (const invalid of [
  { phase: "running" }, { phase: "succeeded" }, { action: "none" }, { job_id: "" },
  { save_failure: { kind: "unknown", winerror: 59 } },
]) {
  assert.equal(widget.hmbSeedanceGenerationPreview({ ...storageFailure, ...invalid }).save_failure, undefined);
}
for (const mode of ["only", "shot"]) {
  const current = previewFixture();
  const requests = [];
  const bridge = installCommandBridge(current, value => requests.push(value));
  const channel = "10000000-0000-4000-8000-000000000001";
  const shot = { shot_uuid: "10000000-0000-4000-8000-000000000002", number: 1, name: "Test shot", revision: 1 };
  const props = { value: {
    schema: "hmb-seedance-shot-ui", schema_version: 2, generation: storageFailure,
    shot_catalog: { schema: "hmb-shot-routing-catalog", version: 1, channel_uuid: channel,
      publisher_instance_uuid: "10000000-0000-4000-8000-000000000003",
      generation: 1, metadata_sha256: "a".repeat(64), shots: [shot] },
    shot: { ...shot, channel_uuid: channel },
    requested_mode: mode, execution_mode: mode, execution_mode_revision: 1,
    execution_mode_state_revision: 1, execution_mode_instance: "b".repeat(32),
  } };
  current.container.__hmbSeedanceLatestProps = props;
  const state = widget.hmbSeedanceShotState(props);
  assert.equal(state.shot.name, mode === "only" ? "Only" : shot.name);
  widget.hmbSeedanceSyncPreviewOverlay(current.container, state);
  const panel = current.region.querySelector(".hmb-seedance-preview-overlay");
  const title = panel.querySelector(".hmb-seedance-preview-overlay__title");
  const detail = panel.querySelector(".hmb-seedance-preview-overlay__detail");
  const action = panel.querySelector("[data-hmb-seedance-preview-action]");
  assert.equal(title.textContent, "영상 저장 실패");
  assert.match(detail.textContent, /네트워크.*Windows 오류 59/);
  assert.equal(action.textContent, "기존 결과 저장 재시도");
  assert.equal(panel.getAttribute("aria-busy"), "false");
  assert.equal(current.container.__hmbSeedancePreviewElapsedClock, undefined);
  assert.equal(requests.length, 0, "Reopening the node must not poll or resubmit.");
  action.fire("click");
  action.fire("click");
  await Promise.resolve();
  assert.equal(title.textContent, "기존 결과 저장 재시도 요청 중…");
  assert.equal(action.disabled, true);
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(requests.length, 1);
  assertRefreshCommand(requests[0]);
  props.value.generation = generation("failed", { guidance: "그립테이프 공급자 요청 제한 (429)" });
  widget.hmbSeedanceSyncPreviewOverlay(current.container, widget.hmbSeedanceShotState(props));
  assert.equal(title.textContent, "영상 생성에 실패했습니다");
  assert.match(detail.textContent, /공급자 요청 제한.*429/);
  assert.equal(panel.getAttribute("aria-busy"), "false");
  assert.equal(action.style.display, "none");
  widget.hmbSeedanceCleanupPreviewOverlay(current.container);
  bridge.cleanup();
}

const fixture = previewFixture();
assert.equal(widget.hmbSeedanceFindPreviewRegion(fixture.container), fixture.region);
assert.equal(
  widget.hmbSeedanceSyncPreviewOverlay(
    fixture.container,
    { generation: generation("running") },
  ),
  true,
);
let overlay = fixture.region.querySelector(".hmb-seedance-preview-overlay");
assert.ok(overlay, "An empty native ParameterVideo area must receive a status overlay.");
assert.equal(overlay.dataset.phase, "running");
assert.equal(overlay.dataset.mode, "center");
assert.match(
  overlay.querySelector(".hmb-seedance-preview-overlay__title").textContent,
  /렌더 중/,
);
assert.equal(overlay.querySelector(".hmb-seedance-preview-overlay__tracking"), null);
for (const phase of ["submitting", "submission_unknown"]) {
  widget.hmbSeedanceSyncPreviewOverlay(fixture.container, {
    generation: generation(phase, { job_id: "hmb-fixture-create" }),
  });
  assert.equal(overlay.querySelector(".hmb-seedance-preview-overlay__tracking"), null);
}
widget.hmbSeedanceSyncPreviewOverlay(fixture.container, {
  generation: generation("preparing", { job_id: "" }),
});
assert.equal(overlay.querySelector(".hmb-seedance-preview-overlay__tracking"), null);

const retainedVideo = element("video");
retainedVideo.src = "http://127.0.0.1:8124/external/old-success.mp4";
retainedVideo.currentSrc = retainedVideo.src;
retainedVideo.readyState = 4;
fixture.region.append(retainedVideo);
widget.hmbSeedanceSyncPreviewOverlay(fixture.container, {
  generation: generation("queued", { has_existing_video: true }),
});
overlay = fixture.region.querySelector(".hmb-seedance-preview-overlay");
assert.ok(overlay, "Queued replacement work must not remove its status from a retained video.");
assert.equal(overlay.dataset.mode, "badge");
assert.equal(retainedVideo.src.includes("old-success.mp4"), true);

// A succeeded backend state can arrive before React swaps the old native video
// source. The old readyState=4 must not satisfy the new media revision.
const completedGeneration = generation("succeeded", {
  has_existing_video: true,
  media_revision: 1,
});
widget.hmbSeedanceSyncPreviewOverlay(fixture.container, {
  generation: completedGeneration,
});
assert.equal(
  fixture.region.querySelector(".hmb-seedance-preview-overlay"), null,
  "A completed result must leave its native original player visible during source replacement.",
);

retainedVideo.src = "http://127.0.0.1:8124/external/new-success.mp4";
retainedVideo.currentSrc = retainedVideo.src;
retainedVideo.readyState = 0;
fixture.container.__hmbSeedanceLatestProps = {
  value: {
    schema: "hmb-seedance-shot-ui",
    schema_version: 2,
    shot_catalog: {},
    shot: {},
    generation: completedGeneration,
  },
};
widget.hmbSeedanceSyncPreviewOverlay(fixture.container, {
  generation: completedGeneration,
});
assert.equal(
  fixture.region.querySelector(".hmb-seedance-preview-overlay"), null,
  "The default video loader owns the new original source before canplay.",
);
retainedVideo.readyState = 3;
retainedVideo.fire("canplay");
await Promise.resolve();
await Promise.resolve();
assert.equal(
  fixture.region.querySelector(".hmb-seedance-preview-overlay"),
  null,
  "The overlay must disappear after the new media identity fires canplay.",
);

// CREATE_NEW is not the only output policy. OVERWRITE can publish a new file
// at exactly the same local URL, so media_revision must force one native reload
// and wait for that reload's canplay rather than trusting the prior frame.
const sameSourceFixture = previewFixture();
const sameSourceVideo = element("video");
sameSourceVideo.src = "http://127.0.0.1:8124/external/overwritten-result.mp4";
sameSourceVideo.currentSrc = sameSourceVideo.src;
sameSourceVideo.readyState = 4;
sameSourceFixture.region.append(sameSourceVideo);
widget.hmbSeedanceSyncPreviewOverlay(sameSourceFixture.container, {
  generation: generation("running", {
    has_existing_video: true,
    media_revision: 4,
  }),
});
const sameSourceCompleted = generation("succeeded", {
  has_existing_video: true,
  media_revision: 5,
});
sameSourceFixture.container.__hmbSeedanceLatestProps = {
  value: {
    schema: "hmb-seedance-shot-ui",
    schema_version: 2,
    shot_catalog: {},
    shot: {},
    generation: sameSourceCompleted,
  },
};
widget.hmbSeedanceSyncPreviewOverlay(sameSourceFixture.container, {
  generation: sameSourceCompleted,
});
assert.equal(sameSourceVideo.loadCount, 1, "A same-URL new revision must reload exactly once.");
assert.equal(sameSourceFixture.region.querySelector(".hmb-seedance-preview-overlay"), null);
widget.hmbSeedanceSyncPreviewOverlay(sameSourceFixture.container, {
  generation: sameSourceCompleted,
});
assert.equal(sameSourceVideo.loadCount, 1, "Repeated state echoes must not restart the same reload.");
sameSourceVideo.readyState = 3;
sameSourceVideo.fire("canplay");
await Promise.resolve();
await Promise.resolve();
assert.equal(
  sameSourceFixture.region.querySelector(".hmb-seedance-preview-overlay"),
  null,
  "The same-URL revision may clear only after its own canplay event.",
);
widget.hmbSeedanceCleanupPreviewOverlay(sameSourceFixture.container);

// The default Griptape player owns the original MOV, its loading/error state
// and controls. HMB must never hide an existing native player or replace its
// source, including a transient error followed by a remount or a new task.
const movFallbackFixture = previewFixture();
const movFallbackVideo = element("video");
movFallbackVideo.src = (
  "http://127.0.0.1:8124/external/seedance-result.mov"
  + "?token=must-not-enter-overlay"
);
movFallbackVideo.currentSrc = movFallbackVideo.src;
movFallbackVideo.readyState = 0;
movFallbackVideo.controls = true;
movFallbackFixture.region.append(movFallbackVideo);
const movCompleted = generation("succeeded", {
  has_existing_video: true,
  media_revision: 8,
});
movFallbackFixture.container.__hmbSeedanceLatestProps = {
  value: {
    schema: "hmb-seedance-shot-ui",
    schema_version: 2,
    shot_catalog: {},
    shot: {},
    generation: movCompleted,
  },
};
widget.hmbSeedanceSyncPreviewOverlay(movFallbackFixture.container, {
  generation: movCompleted,
});
assert.equal(movFallbackFixture.region.querySelector(".hmb-seedance-preview-overlay"), null);
movFallbackVideo.error = { code: 4 };
movFallbackVideo.fire("error");
await Promise.resolve();
await Promise.resolve();
const originalMovSource = movFallbackVideo.src;
for (const phase of ["succeeded", "preparing", "submitting", "queued", "running", "retrieving", "downloading", "verifying", "timed_out", "failed", "cancelled_locally"]) {
  const next = generation(phase, { has_existing_video: true, media_revision: 8 });
  for (let index = 0; index < 100; index += 1) {
    widget.hmbSeedanceSyncPreviewOverlay(movFallbackFixture.container, { generation: next });
    const nativeStatus = movFallbackFixture.region.querySelector(".hmb-seedance-preview-overlay");
    if (phase === "succeeded") assert.equal(nativeStatus, null);
    else assert.equal(nativeStatus.dataset.mode, "badge");
    assert.equal(movFallbackFixture.region.getAttribute("data-hmb-seedance-preview-static"), "");
  }
}
assert.equal(movFallbackVideo.loadCount, 0, "Native errors and state echoes must never reload the original.");
assert.equal(movFallbackVideo.src, originalMovSource);
assert.equal(movFallbackVideo.controls, true, "The native loader's own playback controls must be preserved.");
assert.equal(movFallbackFixture.region.querySelector("video"), movFallbackVideo);

// Actual ready media also recovers when canplay preceded listener attachment
// or the same native element missed a ready event after its transient error.
movFallbackVideo.error = null;
movFallbackVideo.readyState = 3;
widget.hmbSeedanceSyncPreviewOverlay(movFallbackFixture.container, { generation: movCompleted });
assert.equal(movFallbackFixture.container.__hmbSeedancePreviewFailure, undefined);
assert.equal(movFallbackFixture.region.querySelector(".hmb-seedance-preview-overlay"), null);
movFallbackVideo.error = { code: 3 };
movFallbackVideo.fire("error");
await Promise.resolve();
await Promise.resolve();
movFallbackVideo.remove();
const undecodedRemount = element("video");
undecodedRemount.src = originalMovSource;
undecodedRemount.currentSrc = originalMovSource;
movFallbackFixture.region.append(undecodedRemount);
widget.hmbSeedanceSyncPreviewOverlay(movFallbackFixture.container, { generation: movCompleted });
assert.ok(movFallbackFixture.container.__hmbSeedancePreviewFailure);
assert.equal(movFallbackFixture.region.querySelector(".hmb-seedance-preview-overlay"), null);
assert.equal(undecodedRemount.loadCount, 0);
undecodedRemount.remove();
const readyRemount = element("video");
readyRemount.src = originalMovSource;
readyRemount.currentSrc = originalMovSource;
readyRemount.readyState = 3;
movFallbackFixture.region.append(readyRemount);
widget.hmbSeedanceSyncPreviewOverlay(movFallbackFixture.container, { generation: movCompleted });
assert.equal(movFallbackFixture.container.__hmbSeedancePreviewFailure, undefined);
assert.equal(
  movFallbackFixture.region.querySelector(".hmb-seedance-preview-overlay"),
  null,
);
assert.equal(readyRemount.loadCount, 0);
assert.equal(movFallbackVideo.listeners.get("error").length, 0);
widget.hmbSeedanceCleanupPreviewOverlay(movFallbackFixture.container);
readyRemount.fire("canplay");
movFallbackVideo.fire("error");
await Promise.resolve();
await Promise.resolve();
assert.equal(movFallbackFixture.region.querySelector(".hmb-seedance-preview-overlay"), null);
assert.equal(typeof widget.hmbSeedanceRetryPreviewPlayback, "undefined");
assert.equal(typeof widget.HMB_SEEDANCE_PLAYBACK_RETRY_WATCHDOG_MS, "undefined");

// A restored native player can receive the canonical Windows path before its
// asynchronous host URL conversion. Bridge only that exact saved original via
// Griptape's local HTTP file route, without changing the media artifact.
const localSource = "C:\\shots\\two  spaces\\original.mov";
const localUrl = "http://localhost:8124/workspace/outputs/videos/original.mov?v=123";
const localDescriptor = { source: localSource, url: localUrl };
assert.deepEqual(
  widget.hmbSeedanceGenerationPreview(generation("succeeded", {
    local_preview: localDescriptor,
  })).local_preview,
  localDescriptor,
  "Canonical filename whitespace must be preserved exactly.",
);
for (const invalidUrl of [
  "https://broker.example/original.mov", "http://localhost.evil.test/original.mov",
  "file:///C:/shots/original.mov", "http://user:pass@localhost:8124/file.mov",
  "http://localhost:8124/file.mov#fragment", "data:video/quicktime,AAAA",
  "http://localhost:8124/api/original.mov", "http://localhost:8124/workspace/other.mov",
]) {
  assert.equal("local_preview" in widget.hmbSeedanceGenerationPreview(generation("succeeded", {
    local_preview: { source: localSource, url: invalidUrl },
  })), false);
}
for (let shot = 1; shot <= 5; shot += 1) {
  const current = previewFixture();
  const native = element("video", "", {
    src: localSource, "data-raw-video-value": localSource,
  });
  native.controls = true;
  native.error = { code: 4, message: "Media load rejected by URL safety check" };
  native.play = () => assert.fail("Local preview must not autoplay.");
  current.region.append(native);
  const state = generation("succeeded", {
    job_id: `existing-task-${shot}`, has_existing_video: true,
    media_revision: shot, local_preview: localDescriptor,
  });
  current.container.__hmbSeedanceLatestProps = { value: {
    schema: "hmb-seedance-shot-ui", schema_version: 2, generation: state,
  } };
  widget.hmbSeedanceSyncPreviewOverlay(current.container, { generation: state });
  assert.equal(current.region.querySelector("video"), native);
  assert.equal(native.getAttribute("src"), localUrl);
  assert.equal(native.getAttribute("data-raw-video-value"), localSource);
  assert.equal(native.loadCount, 1);
  native.error = null;
  native.readyState = 4;
  native.fire("canplay");
  await Promise.resolve();
  for (const phase of ["succeeded", "running", "queued", "failed", "retrieving"]) {
    for (let echo = 0; echo < 100; echo += 1) {
      widget.hmbSeedanceSyncPreviewOverlay(current.container, {
        generation: { ...state, phase, elapsed_seconds: echo },
      });
    }
  }
  assert.equal(native.loadCount, 1, "Progress echoes must retain original playback.");
  assert.equal(native.controls, true);
  assert.equal(state.job_id, `existing-task-${shot}`);
  assert.equal(current.container.__hmbSeedancePreviewFailure, undefined);
  // An already converted native HTTP source must remain untouched.
  assert.equal(widget.hmbSeedanceConnectLocalPreview(current.container, state, native), false);
  // A real remount gets one connection; another shot's retained player gets none.
  const remount = element("video", "", { src: localSource, "data-raw-video-value": localSource });
  assert.equal(widget.hmbSeedanceConnectLocalPreview(current.container, state, remount), true);
  assert.equal(remount.loadCount, 1);
  const stale = element("video", "", { src: "C:\\shots\\other.mov", "data-raw-video-value": "C:\\shots\\other.mov" });
  assert.equal(widget.hmbSeedanceConnectLocalPreview(current.container, state, stale), false);
  assert.equal(stale.loadCount, 0);
  widget.hmbSeedanceCleanupPreviewOverlay(current.container);
  assert.equal(widget.hmbSeedanceConnectLocalPreview(current.container, state, stale), false);
}
// A local route connection for a newly completed overwrite must also satisfy
// the existing revision reload guard, rather than loading the file twice.
const overwriteLocal = previewFixture();
const overwriteNative = element("video", "", { src: localSource, "data-raw-video-value": localSource });
overwriteLocal.region.append(overwriteNative);
overwriteLocal.container.__hmbSeedanceConfirmedPreviewMedia = { identity: localSource, media_revision: 1 };
const overwriteState = generation("succeeded", { media_revision: 2, local_preview: localDescriptor });
widget.hmbSeedanceSyncPreviewOverlay(overwriteLocal.container, { generation: overwriteState });
widget.hmbSeedanceSyncPreviewOverlay(overwriteLocal.container, { generation: overwriteState });
assert.equal(overwriteNative.loadCount, 1, "Local repair and revision reload must coalesce.");
widget.hmbSeedanceCleanupPreviewOverlay(overwriteLocal.container);
// React's converter retains a prior HTTP URL while the next raw artifact is
// already rendered. Exercise both publication orders and overwrite revisions.
for (const order of ["descriptor-first", "raw-first", "overwrite"]) {
  const retained = previewFixture();
  const oldSource = "C:\\shots\\old.mov";
  const nextSource = order === "overwrite" ? oldSource : "C:\\shots\\new.mov";
  const oldUrl = "http://localhost:8124/workspace/old.mov?v=old";
  const nextUrl = `http://localhost:8124/workspace/${order === "overwrite" ? "old" : "new"}.mov?v=new`;
  const native = element("video", "", { src: oldUrl, "data-raw-video-value": oldSource });
  native.currentSrc = oldUrl;
  native.readyState = 4;
  retained.region.append(native);
  const oldState = generation("succeeded", { media_revision: 1, local_preview: { source: oldSource, url: oldUrl } });
  const nextState = generation("succeeded", { job_id: "job-new-result", media_revision: 2,
    local_preview: { source: nextSource, url: nextUrl } });
  widget.hmbSeedanceSyncPreviewOverlay(retained.container, { generation: oldState });
  if (order === "descriptor-first") {
    widget.hmbSeedanceSyncPreviewOverlay(retained.container, { generation: nextState });
    assert.equal(native.loadCount, 0, "A future descriptor must not reload the retained old source.");
  }
  native.setAttribute("data-raw-video-value", nextSource);
  if (order === "raw-first") {
    widget.hmbSeedanceSyncPreviewOverlay(retained.container, { generation: oldState });
    assert.equal(native.loadCount, 0, "A new raw artifact must wait for its own descriptor.");
  }
  widget.hmbSeedanceSyncPreviewOverlay(retained.container, { generation: nextState });
  assert.equal(native.getAttribute("src"), nextUrl, "The new result must replace its proved retained HTTP original immediately.");
  assert.equal(native.loadCount, 1);
  // A queued canplay from the prior decoder must not confirm this new result.
  native.fire("canplay");
  assert.equal(retained.container.__hmbSeedancePreviewVideoBinding.confirmedRevision, null);
  native.currentSrc = nextUrl;
  native.readyState = 4;
  native.fire("canplay");
  for (let echo = 0; echo < 100; echo += 1) {
    widget.hmbSeedanceSyncPreviewOverlay(retained.container, { generation: nextState });
  }
  assert.equal(native.loadCount, 1, "State echoes must not restart the completed replacement.");
  const stale = { ...oldState, local_preview: { source: nextSource, url: nextUrl.replace("v=new", "v=stale") } };
  widget.hmbSeedanceSyncPreviewOverlay(retained.container, { generation: stale });
  assert.equal(native.loadCount, 1, "A lower revision must not revert the local source.");
  const rotated = { ...nextState, local_preview: { source: nextSource, url: nextUrl.replace("v=new", "v=rotated") } };
  widget.hmbSeedanceSyncPreviewOverlay(retained.container, { generation: rotated });
  assert.equal(native.loadCount, 1, "URL rotation without a new result must not restart playback.");
  native.setAttribute("src", "http://localhost:8124/workspace/native-fallback.mp4?v=preview");
  widget.hmbSeedanceSyncPreviewOverlay(retained.container, { generation: { ...nextState, media_revision: 3 } });
  assert.equal(native.loadCount, 1, "A native converted fallback must retain its source and loading state.");
  assert.match(native.getAttribute("src"), /native-fallback/);
  widget.hmbSeedanceCleanupPreviewOverlay(retained.container);
  assert.equal(retained.container.__hmbSeedanceLocalOriginalPreview, undefined);
}
const nativeConverted = previewFixture();
const convertedOld = "http://localhost:8124/workspace/old.mov?v=old";
const convertedNew = "http://localhost:8124/workspace/old.mov?v=new";
const convertedRaw = "C:\\shots\\old.mov";
const convertedVideo = element("video", "", { src: convertedOld, "data-raw-video-value": convertedRaw });
convertedVideo.currentSrc = convertedOld;
convertedVideo.readyState = 4;
nativeConverted.region.append(convertedVideo);
widget.hmbSeedanceSyncPreviewOverlay(nativeConverted.container, { generation: generation("succeeded", {
  media_revision: 1, local_preview: { source: convertedRaw, url: convertedOld },
}) });
convertedVideo.setAttribute("src", convertedNew); // Native host has already switched.
widget.hmbSeedanceSyncPreviewOverlay(nativeConverted.container, { generation: generation("succeeded", {
  media_revision: 2, local_preview: { source: convertedRaw, url: convertedNew },
}) });
assert.equal(convertedVideo.loadCount, 0, "An already switched native URL must not be loaded twice.");
assert.equal(nativeConverted.container.__hmbSeedancePreviewVideoBinding.confirmedRevision, null);
convertedVideo.currentSrc = convertedNew;
convertedVideo.readyState = 3;
convertedVideo.fire("canplay");
assert.equal(convertedVideo.loadCount, 0);
widget.hmbSeedanceCleanupPreviewOverlay(nativeConverted.container);

// A real saved workflow can expose its persisted counter before automatic
// hydration publishes a fresh session's counter. Identical original bytes
// must keep playing, and the next new result must remain eligible to switch.
const restoredCounter = previewFixture();
const restoredSource = "C:\\shots\\restored.mov";
const restoredUrl = "http://localhost:8124/workspace/restored.mov?v=unchanged";
const restoredNative = element("video", "", { src: restoredSource, "data-raw-video-value": restoredSource });
restoredCounter.region.append(restoredNative);
const persistedGeneration = generation("succeeded", {
  media_revision: 3, local_preview: { source: restoredSource, url: restoredUrl },
});
widget.hmbSeedanceSyncPreviewOverlay(restoredCounter.container, { generation: persistedGeneration });
restoredNative.currentSrc = restoredUrl;
restoredNative.readyState = 4;
restoredNative.fire("canplay");
const automaticGeneration = { ...persistedGeneration, media_revision: 0 };
for (let echo = 0; echo < 100; echo += 1) {
  widget.hmbSeedanceSyncPreviewOverlay(restoredCounter.container, { generation: automaticGeneration });
}
assert.equal(restoredNative.loadCount, 1, "Automatic restoration must not reload identical local bytes.");
assert.equal(restoredCounter.container.__hmbSeedanceLocalOriginalPreview.media_revision, 0);
const nextRestoredSource = "C:\\shots\\after-reopen.mov";
const nextRestoredUrl = "http://localhost:8124/workspace/after-reopen.mov?v=new";
restoredNative.setAttribute("data-raw-video-value", nextRestoredSource);
widget.hmbSeedanceSyncPreviewOverlay(restoredCounter.container, { generation: generation("succeeded", {
  job_id: "job-after-reopen", media_revision: 1,
  local_preview: { source: nextRestoredSource, url: nextRestoredUrl },
}) });
assert.equal(restoredNative.getAttribute("src"), nextRestoredUrl);
assert.equal(restoredNative.loadCount, 2, "The next completed result after restoration must switch exactly once.");
widget.hmbSeedanceCleanupPreviewOverlay(restoredCounter.container);

// Display-only HTTP artifacts bypass Griptape's asynchronous local-path
// conversion. They still denote precisely the canonical local original in
// local_preview; adopting them must not reload a decoded native element.
for (let shot = 1; shot <= 5; shot += 1) {
  const direct = previewFixture();
  const source = `C:\\shots\\shot_${shot}.mov`;
  const url = `http://localhost:8124/workspace/shot_${shot}.mov?v=first`;
  const native = element("video", "", { src: url, "data-raw-video-value": url });
  native.currentSrc = url;
  native.readyState = 4;
  native.controls = true;
  native.play = () => assert.fail("A direct local preview must not autoplay.");
  direct.region.append(native);
  const state = generation("succeeded", {
    job_id: `completed-http-artifact-${shot}`, media_revision: 7,
    local_preview: { source, url },
  });
  direct.container.__hmbSeedanceLatestProps = { value: {
    schema: "hmb-seedance-shot-ui", schema_version: 2, generation: state,
  } };
  widget.hmbSeedanceSyncPreviewOverlay(direct.container, { generation: state });
  assert.equal(direct.container.__hmbSeedanceLocalOriginalPreview.source, source);
  assert.equal(direct.container.__hmbSeedancePreviewVideoBinding.confirmedRevision, 7);
  assert.equal(native.loadCount, 0, "An already decoded HTTP original must retain playback.");
  for (const phase of ["running", "queued", "failed", "retrieving", "succeeded"]) {
    for (let echo = 0; echo < 100; echo += 1) {
      widget.hmbSeedanceSyncPreviewOverlay(direct.container, {
        generation: { ...state, phase, elapsed_seconds: echo },
      });
    }
  }
  assert.equal(native.loadCount, 0, "Progress state must not reload the direct HTTP original.");
  assert.equal(native.controls, true);
  assert.equal(direct.region.querySelector(".hmb-seedance-preview-overlay"), null);
  assert.equal(state.job_id, `completed-http-artifact-${shot}`);
  // A fresh process may rebase the private counter while the saved bytes stay
  // unchanged. The next result is then eligible to replace that same element.
  const reopened = { ...state, media_revision: 0 };
  widget.hmbSeedanceSyncPreviewOverlay(direct.container, { generation: reopened });
  assert.equal(direct.container.__hmbSeedancePreviewVideoBinding.confirmedRevision, 0);
  const nextUrl = url.replace("v=first", "v=second");
  const next = { ...state, job_id: `rerender-http-artifact-${shot}`, media_revision: 1,
    local_preview: { source, url: nextUrl } };
  widget.hmbSeedanceSyncPreviewOverlay(direct.container, { generation: next });
  assert.equal(native.loadCount, 0, "A future descriptor must not retarget the prior raw URL.");
  native.setAttribute("data-raw-video-value", nextUrl);
  widget.hmbSeedanceSyncPreviewOverlay(direct.container, { generation: next });
  assert.equal(native.getAttribute("src"), nextUrl);
  assert.equal(native.loadCount, 1, "A newer matching HTTP artifact replaces only its proved original.");
  native.fire("canplay");
  assert.equal(direct.container.__hmbSeedancePreviewVideoBinding.confirmedRevision, null,
    "A queued old-source ready event must not confirm the new HTTP artifact.");
  native.currentSrc = nextUrl;
  native.readyState = 4;
  native.fire("canplay");
  await Promise.resolve();
  widget.hmbSeedanceSyncPreviewOverlay(direct.container, { generation: next });
  assert.equal(direct.container.__hmbSeedancePreviewVideoBinding.confirmedRevision, 1);
  widget.hmbSeedanceSyncPreviewOverlay(direct.container, { generation: reopened });
  assert.equal(native.getAttribute("src"), nextUrl, "A stale descriptor must not restore an earlier result.");
  assert.equal(native.loadCount, 1);
  widget.hmbSeedanceCleanupPreviewOverlay(direct.container);
}
for (const rawUrl of [
  "http://localhost:8124/workspace/another-shot.mov?v=first",
  "http://localhost:8124/workspace/original.mov?v=unconfirmed",
  "https://broker.invalid/workspace/original.mov?v=123",
]) {
  const foreign = previewFixture();
  const native = element("video", "", { src: rawUrl, "data-raw-video-value": rawUrl });
  native.currentSrc = rawUrl;
  native.readyState = 4;
  foreign.region.append(native);
  widget.hmbSeedanceSyncPreviewOverlay(foreign.container, { generation: generation("succeeded", {
    media_revision: 2, local_preview: localDescriptor,
  }) });
  assert.equal(native.getAttribute("src"), rawUrl);
  assert.equal(native.loadCount, 0);
  assert.equal(foreign.container.__hmbSeedanceLocalOriginalPreview, undefined,
    "An unrelated HTTP artifact must not be adopted as the declared local original.");
  widget.hmbSeedanceCleanupPreviewOverlay(foreign.container);
}

const exceptionalContainer = {};
const exceptionalVideo = element("video", "", { src: localSource });
const exceptionalBinding = { canPlay: false, previewError: true, awaitingRevision: null, confirmedRevision: null, mediaKey: "matching-failure" };
const exceptionalFailure = { key: "matching-failure" };
exceptionalContainer.__hmbSeedancePreviewFailure = exceptionalFailure;
exceptionalVideo.setAttribute = () => { throw new Error("Native host refused source assignment"); };
assert.equal(widget.hmbSeedanceConnectLocalPreview(exceptionalContainer, overwriteState, exceptionalVideo, exceptionalBinding), false);
assert.equal(exceptionalBinding.previewError, true);
assert.equal(exceptionalBinding.awaitingRevision, null);
assert.equal(exceptionalContainer.__hmbSeedancePreviewFailure, exceptionalFailure);
assert.equal(widget.hmbSeedanceConnectLocalPreview(exceptionalContainer, overwriteState, exceptionalVideo, exceptionalBinding), false);
assert.equal(exceptionalVideo.loadCount, 0, "Exceptional host failures must not loop on progress echoes.");

const refreshRequests = [];
let insideRefreshClickStack = true;
const refreshGeneration = generation("cancelled_locally", {
  action: "refresh_existing",
  has_existing_video: true,
  media_revision: 1,
});
const fixtureCommandBridge = installCommandBridge(fixture, (value) => {
  assert.equal(
    insideRefreshClickStack,
    false,
    "The action-only refresh dispatch must be deferred beyond the overlay click stack.",
  );
  refreshRequests.push(value);
});
fixture.container.__hmbSeedanceLatestProps = {
  value: {
    schema: "hmb-seedance-shot-ui",
    schema_version: 2,
    shot_catalog: {},
    shot: {},
    generation: refreshGeneration,
  },
  onChange() {
    assert.fail("Refresh must not republish the durable Shot/catalog parameter.");
  },
};
widget.hmbSeedanceSyncPreviewOverlay(fixture.container, {
  generation: refreshGeneration,
});
overlay = fixture.region.querySelector(".hmb-seedance-preview-overlay");
const refreshButton = overlay.querySelector("[data-hmb-seedance-preview-action]");
assert.equal(refreshButton.style.getPropertyValue("display"), "");
refreshButton.fire("click");
refreshButton.fire("click");
assert.equal(
  refreshRequests.length,
  0,
  "The click handler must return before entering Griptape's value-set transaction.",
);
insideRefreshClickStack = false;
await Promise.resolve();
assert.equal(refreshButton.disabled, true);
assert.equal(refreshButton.textContent, "기존 작업 확인 중…");
assert.equal(overlay.getAttribute("aria-busy"), "true");
assert.equal(
  overlay.querySelector(".hmb-seedance-preview-overlay__title").textContent,
  "기존 작업 결과 확인 중…",
  "The pending state must be visible before Griptape receives the action.",
);
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(refreshRequests.length, 1, "One UI pulse must produce at most one backend refresh request.");
assertRefreshCommand(refreshRequests[0]);
refreshButton.fire("click");
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(
  refreshRequests.length,
  1,
  "An unresolved backend publication must keep duplicate clicks idempotent.",
);

assert.equal(widget.hmbSeedanceCleanupPreviewOverlay(fixture.container), true);
fixtureCommandBridge.cleanup();
assert.equal(fixture.region.querySelector(".hmb-seedance-preview-overlay"), null);
assert.equal(fixture.region.getAttribute("data-hmb-seedance-preview-positioned"), "");
await Promise.resolve();
await Promise.resolve();
assert.equal(
  fixture.region.querySelector(".hmb-seedance-preview-overlay"),
  null,
  "Cleanup must invalidate already queued synchronization work instead of reattaching an overlay.",
);

// Electron exposes requestAnimationFrame. The backend action must wait until a
// full frame has committed the busy state, then leave that frame through a
// timer. The no-rAF fallback was exercised by the fixture above.
const rafFixture = previewFixture();
const rafRequests = [];
const rafCallbacks = new Map();
let nextRafId = 1;
const previousRequestAnimationFrame = globalThis.requestAnimationFrame;
const previousCancelAnimationFrame = globalThis.cancelAnimationFrame;
globalThis.requestAnimationFrame = (callback) => {
  const id = nextRafId;
  nextRafId += 1;
  rafCallbacks.set(id, callback);
  return id;
};
globalThis.cancelAnimationFrame = (id) => rafCallbacks.delete(id);
try {
  const rafCommandBridge = installCommandBridge(
    rafFixture,
    (value) => rafRequests.push(value),
  );
  rafFixture.container.__hmbSeedanceLatestProps = {
    value: {
      schema: "hmb-seedance-shot-ui",
      schema_version: 2,
      shot_catalog: {},
      shot: {},
      generation: refreshGeneration,
    },
    onChange() { assert.fail("Refresh must not update durable Shot state."); },
  };
  widget.hmbSeedanceSyncPreviewOverlay(rafFixture.container, {
    generation: refreshGeneration,
  });
  const rafOverlay = rafFixture.region.querySelector(".hmb-seedance-preview-overlay");
  const rafButton = rafOverlay.querySelector("[data-hmb-seedance-preview-action]");
  rafButton.fire("click");
  await Promise.resolve();
  assert.equal(rafOverlay.getAttribute("aria-busy"), "true");
  assert.equal(rafRequests.length, 0);
  assert.equal(rafCallbacks.size, 1);
  const [[rafId, rafCallback]] = [...rafCallbacks.entries()];
  rafCallbacks.delete(rafId);
  rafCallback(16.7);
  assert.equal(
    rafRequests.length,
    0,
    "The backend action cannot run inside the frame that paints its busy state.",
  );
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(rafRequests.length, 1);
  assertRefreshCommand(rafRequests[0]);
  assert.equal(widget.hmbSeedanceCleanupPreviewOverlay(rafFixture.container), true);
  rafCommandBridge.cleanup();

  const cancelledRafFixture = previewFixture();
  const cancelledRafRequests = [];
  const cancelledRafCommandBridge = installCommandBridge(
    cancelledRafFixture,
    (value) => cancelledRafRequests.push(value),
  );
  cancelledRafFixture.container.__hmbSeedanceLatestProps = {
    value: {
      schema: "hmb-seedance-shot-ui",
      schema_version: 2,
      shot_catalog: {},
      shot: {},
      generation: refreshGeneration,
    },
    onChange() { assert.fail("Refresh must not update durable Shot state."); },
  };
  widget.hmbSeedanceSyncPreviewOverlay(cancelledRafFixture.container, {
    generation: refreshGeneration,
  });
  cancelledRafFixture.region
    .querySelector("[data-hmb-seedance-preview-action]")
    .fire("click");
  await Promise.resolve();
  assert.equal(rafCallbacks.size, 1);
  assert.equal(
    widget.hmbSeedanceCleanupPreviewOverlay(cancelledRafFixture.container),
    true,
  );
  assert.equal(rafCallbacks.size, 0, "Cleanup must cancel a queued paint-frame action.");
  cancelledRafCommandBridge.cleanup();
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(cancelledRafRequests.length, 0);
} finally {
  if (previousRequestAnimationFrame === undefined) delete globalThis.requestAnimationFrame;
  else globalThis.requestAnimationFrame = previousRequestAnimationFrame;
  if (previousCancelAnimationFrame === undefined) delete globalThis.cancelAnimationFrame;
  else globalThis.cancelAnimationFrame = previousCancelAnimationFrame;
}

// Five independent generator nodes may request retrieval together. Each node
// must publish one small action envelope, even when its overlay is double-
// clicked, instead of echoing the full Shot/catalog state over WebSocket.
const parallelRefreshFixtures = Array.from({ length: 5 }, () => previewFixture());
const parallelRefreshRequests = [];
const parallelRefreshCommandBridges = [];
for (const [index, current] of parallelRefreshFixtures.entries()) {
  parallelRefreshCommandBridges.push(installCommandBridge(
    current,
    (value) => parallelRefreshRequests.push({ index, value }),
  ));
  current.container.__hmbSeedanceLatestProps = {
    value: {
      schema: "hmb-seedance-shot-ui",
      schema_version: 2,
      shot_catalog: {},
      shot: {},
      generation: refreshGeneration,
    },
    onChange() { assert.fail("Refresh must not update durable Shot state."); },
  };
  widget.hmbSeedanceSyncPreviewOverlay(current.container, {
    generation: refreshGeneration,
  });
  const button = current.region.querySelector("[data-hmb-seedance-preview-action]");
  button.fire("click");
  button.fire("click");
}
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(
  parallelRefreshRequests.length,
  5,
  "Five nodes must produce exactly five refresh publications, not click or mutation storms.",
);
assert.deepEqual(
  parallelRefreshRequests.map(({ index }) => index),
  [0, 1, 2, 3, 4],
);
for (const { value } of parallelRefreshRequests) {
  assertRefreshCommand(value);
  assert.ok(
    Buffer.byteLength(JSON.stringify(value), "utf8") <= 256,
    "A refresh publication must remain a bounded action-only WebSocket payload.",
  );
}
assert.equal(
  new Set(parallelRefreshRequests.map(({ value }) => value.action_id)).size,
  5,
  "Concurrent nodes must retain distinct idempotency identities.",
);
for (const [index, current] of parallelRefreshFixtures.entries()) {
  widget.hmbSeedanceCleanupPreviewOverlay(current.container);
  parallelRefreshCommandBridges[index].cleanup();
}

// An action-only onChange may never receive a host acknowledgement. The
// watchdog must release the overlay and the exact same button instance must be
// safe to retry; no React-owned native ParameterButton is involved.
const timeoutFixture = previewFixture();
const timeoutRequests = [];
const timeoutCommandBridge = installCommandBridge(timeoutFixture, (value) => {
  timeoutRequests.push(value);
  return new Promise(() => {});
});
const originalSetTimeout = globalThis.setTimeout;
const originalClearTimeout = globalThis.clearTimeout;
const fakeTimers = new Map();
let nextTimerId = 1;
globalThis.setTimeout = (callback, delay = 0) => {
  const id = nextTimerId;
  nextTimerId += 1;
  fakeTimers.set(id, { callback, delay: Number(delay) });
  return id;
};
globalThis.clearTimeout = (id) => fakeTimers.delete(id);
try {
  timeoutFixture.container.__hmbSeedanceLatestProps = {
    value: {
      schema: "hmb-seedance-shot-ui",
      schema_version: 2,
      shot_catalog: {},
      shot: {},
      generation: refreshGeneration,
    },
    onChange() { assert.fail("Refresh must not update durable Shot state."); },
  };
  widget.hmbSeedanceSyncPreviewOverlay(timeoutFixture.container, {
    generation: refreshGeneration,
  });
  const timeoutOverlay = timeoutFixture.region.querySelector(
    ".hmb-seedance-preview-overlay",
  );
  const timeoutButton = timeoutOverlay.querySelector(
    "[data-hmb-seedance-preview-action]",
  );
  timeoutButton.fire("click");
  await Promise.resolve();

  const dispatchTimer = [...fakeTimers.entries()].find(([, timer]) => timer.delay === 0);
  assert.ok(dispatchTimer, "The action-only dispatch must remain outside the overlay click stack.");
  fakeTimers.delete(dispatchTimer[0]);
  dispatchTimer[1].callback();
  assert.equal(timeoutRequests.length, 1);
  assertRefreshCommand(timeoutRequests[0]);
  const firstTimeoutActionId = timeoutRequests[0].action_id;

  const watchdogTimer = [...fakeTimers.entries()].find(
    ([, timer]) => timer.delay === widget.HMB_SEEDANCE_PREVIEW_ACTION_WATCHDOG_MS,
  );
  assert.ok(watchdogTimer, "A ten-second delivery watchdog must be armed.");
  fakeTimers.delete(watchdogTimer[0]);
  watchdogTimer[1].callback();
  await Promise.resolve();
  await Promise.resolve();

  assert.equal(timeoutFixture.container.__hmbSeedancePreviewActionPending, undefined);
  assert.equal(timeoutOverlay.getAttribute("aria-busy"), "false");
  assert.equal(timeoutButton.disabled, false, "The overlay must release its own busy lock.");
  assert.equal(
    timeoutOverlay.querySelector(".hmb-seedance-preview-overlay__detail").textContent,
    "요청 전달을 확인하지 못했습니다. 잠시 후 다시 시도하세요.",
  );

  timeoutButton.fire("click");
  await Promise.resolve();
  const retryDispatchTimer = [...fakeTimers.entries()].find(([, timer]) => timer.delay === 0);
  assert.ok(retryDispatchTimer, "The same overlay button must be retryable after timeout.");
  fakeTimers.delete(retryDispatchTimer[0]);
  retryDispatchTimer[1].callback();
  assert.equal(timeoutRequests.length, 2);
  assertRefreshCommand(timeoutRequests[1]);
  assert.notEqual(
    timeoutRequests[1].action_id,
    firstTimeoutActionId,
    "A retry must receive a fresh idempotency identity.",
  );
} finally {
  widget.hmbSeedanceCleanupPreviewOverlay(timeoutFixture.container);
  timeoutCommandBridge.cleanup();
  fakeTimers.clear();
  globalThis.setTimeout = originalSetTimeout;
  globalThis.clearTimeout = originalClearTimeout;
}

console.log(
  "HMB Seedance native preview status-overlay regression: PASS "
  + "(full preview status, playback badges, original native controls, and recovery)",
);
