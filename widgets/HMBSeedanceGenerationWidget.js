// Module-local opt-in to the host's original React header portals. No SDK calls.
function hmbNativeHeaderTarget(target) {
  return Boolean(target?.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]"));
}
function hmbInstallNativeHeaderBridge(container, nodeType, selector) {
  const previous = container.__hmbUnifiedNativeHeader;
  if (previous?.nodeType === nodeType) { previous.refresh(); return previous; }
  previous?.cleanup();
  const doc = container.ownerDocument, win = doc?.defaultView || globalThis;
  const oldContainerNoDrag = Boolean(container.classList?.contains?.("nodrag"));
  const oldMarker = container.getAttribute?.("data-hmb-color-lut-widget");
  const oldType = container.getAttribute?.("data-hmb-native-node-type");
  let currentRoot = null, originalNoDrag = false;
  let active = false, disposed = false;
  const noDrag = (element, value) => { if (Boolean(element?.classList?.contains?.("nodrag")) === value) return; if (value) element?.classList?.add?.("nodrag"); else element?.classList?.remove?.("nodrag"); };
  const releaseRoot = () => {
    if (!currentRoot) return;
    currentRoot.removeAttribute?.("data-hmb-native-header");
    noDrag(currentRoot, originalNoDrag);
    currentRoot = null;
  };
  const refresh = () => {
    if (disposed) return;
    const root = container.querySelector?.(selector);
    if (root !== currentRoot) {
      releaseRoot();
      currentRoot = root;
      originalNoDrag = Boolean(root?.classList?.contains?.("nodrag"));
    }
    if (root) {
      const status = active ? "active" : "fallback";
      if (root.getAttribute?.("data-hmb-native-header") !== status) root.setAttribute?.("data-hmb-native-header", status);
      noDrag(root, active ? false : originalNoDrag);
    }
    noDrag(container, active ? false : oldContainerNoDrag);
  };
  const announce = phase => {
    if (typeof win.CustomEvent === "function") doc?.dispatchEvent?.(new win.CustomEvent(`hmb-color-lut-header-${phase}`, { detail: { container } }));
  };
  const state = event => {
    if (disposed || event.target !== container) return;
    active = event.detail?.active === true; refresh();
  };
  const bridge = { nodeType, get active() { return active; }, refresh, cleanup() {
    if (disposed) return;
    announce("retire"); disposed = true; active = false;
    container.removeEventListener?.("hmb-color-lut-header-state", state);
    noDrag(container, oldContainerNoDrag);
    releaseRoot();
    if (oldMarker === null || oldMarker === undefined) container.removeAttribute?.("data-hmb-color-lut-widget");
    else container.setAttribute?.("data-hmb-color-lut-widget", oldMarker);
    if (oldType === null || oldType === undefined) container.removeAttribute?.("data-hmb-native-node-type");
    else container.setAttribute?.("data-hmb-native-node-type", oldType);
    if (container.__hmbUnifiedNativeHeader === bridge) delete container.__hmbUnifiedNativeHeader;
  } };
  container.setAttribute?.("data-hmb-color-lut-widget", "");
  container.setAttribute?.("data-hmb-native-node-type", nodeType);
  container.addEventListener?.("hmb-color-lut-header-state", state);
  container.__hmbUnifiedNativeHeader = bridge;
  refresh(); announce("ready"); return bridge;
}

const HMB_SHOT_ONLY_KEY = "__hmb_shot_only__";
const HMB_SHOT_WAITING_KEY = "__hmb_shot_waiting__";
const HMB_SEEDANCE_MODE_SELECTION_SCHEMA = "hmb-seedance-mode-selection";
const HMB_GENERATOR_ROW_ACTION = "hmb-generator-row-action";
const HMB_GENERATOR_ROW_HEIGHT = 42;
const HMB_SEEDANCE_PREVIEW_SCHEMA = "hmb-seedance-generation-preview";
const HMB_SEEDANCE_PREVIEW_VERSION = 1;
const HMB_SEEDANCE_COMMAND_SCHEMA = "hmb-seedance-refresh-command";
const HMB_SEEDANCE_COMMAND_VERSION = 1;
const HMB_SEEDANCE_FINAL_RESOLUTIONS = ["1080p", "4k"];
const HMB_SEEDANCE_FINAL_SELECTIONS = new WeakMap();
const HMB_SEEDANCE_FINAL_HELP = "선택한 해상도로 이 Draft의 Final을 생성합니다. 현재 프롬프트·소스·설정은 다시 전송하지 않으며 Agent도 재실행하지 않습니다. MOV 기본 · MOV 미지원 시 MP4.";
const HMB_SEEDANCE_COMMAND_REGISTRY_KEY = "__HMB_SEEDANCE_REFRESH_BRIDGES_V1__";
const HMB_SEEDANCE_BROKER_PARAMETER = "broker_server_url";
const HMB_SEEDANCE_BROKER_DIALOGS = new WeakMap();
const HMB_SEEDANCE_LOCAL_PREVIEW_LOADS = new WeakMap();
const HMB_SEEDANCE_PROMPT_EDGE_REGISTRY_KEY = "__HMB_SEEDANCE_PROMPT_EDGE_REGISTRY_V1__";
const HMB_SEEDANCE_PROMPT_EDGE_ATTRIBUTE = "data-hmb-seedance-prompt-edge";
export const HMB_SEEDANCE_PREVIEW_ACTION_WATCHDOG_MS = 10_000;
const HMB_SEEDANCE_FINAL_ACTION_WATCHDOG_MS = 15_000;

const HMB_SEEDANCE_REFRESH_DELIVERY_TIMEOUT = (
  "요청 전달을 확인하지 못했습니다. 잠시 후 다시 시도하세요."
);
const HMB_SEEDANCE_REFRESH_TRANSPORT_UNAVAILABLE = (
  "기존 작업 확인 기능을 사용할 수 없습니다. 노드를 다시 연 뒤 재시도하세요."
);

const PREVIEW_PHASE_ALIASES = Object.freeze({
  "": "idle",
  ready: "idle",
  resolving_inputs: "preparing",
  preparing_output: "preparing",
  connecting_broker: "preparing",
  preparing_media: "preparing",
  resuming: "retrieving",
  retrying_same_request: "retrieving",
  refreshing: "retrieving",
  completed: "succeeded",
  complete: "succeeded",
  cancelled: "cancelled_locally",
  error: "failed",
});

const PREVIEW_PHASES = new Set([
  "idle", "preparing", "source_preparing", "submitting", "queued", "running", "retrieving",
  "downloading", "verifying", "cancelled_locally", "timed_out",
  "submission_unknown", "failed", "succeeded",
]);

const PUBLICATION_STATUS_LABELS = new Map([
  ["thumbnail", "썸네일 제작 중…"],
  ["preview", "프리뷰 제작 중…"],
  ["uploading", "업로드 중…"],
  ["waiting", "게시 재시도 대기 중…"],
  ["failed", "영상 게시 실패"],
]);

export const HMB_SEEDANCE_JEWEL_NIGHT_PALETTE = Object.freeze({
  1: "#F472B6",
  2: "#3B82F6",
  3: "#10B981",
  4: "#8B5CF6",
  5: "#EAB308",
});

const SHOT_THEME = Object.freeze({
  1: Object.freeze({ rgb: "244,114,182", soft: "#FBCFE8" }),
  2: Object.freeze({ rgb: "59,130,246", soft: "#DBEAFE" }),
  3: Object.freeze({ rgb: "16,185,129", soft: "#D1FAE5" }),
  4: Object.freeze({ rgb: "139,92,246", soft: "#EDE9FE" }),
  5: Object.freeze({ rgb: "234,179,8", soft: "#FEF3C7" }),
});

function text(value, limit = 128) {
  return String(value ?? "").trim().replace(/\s+/g, " ").slice(0, limit);
}
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[character]));
}

function boundedInteger(value, { min = 0, max = Number.MAX_SAFE_INTEGER } = {}) {
  const number = Number(value);
  if (!Number.isSafeInteger(number)) return min;
  return Math.min(max, Math.max(min, number));
}

function canonicalPreviewPhase(value) {
  const raw = text(value, 48).toLowerCase().replace(/[ -]+/g, "_");
  const phase = PREVIEW_PHASE_ALIASES[raw] ?? raw;
  return PREVIEW_PHASES.has(phase) ? phase : "idle";
}

function localOriginalPreview(value) {
  if (!value || typeof value !== "object") return null;
  const source = value.source;
  const url = value.url;
  if (
    typeof source !== "string" || !source || source.length > 8192
    || typeof url !== "string" || !url || url.length > 16384
    || /[\u0000-\u001f\u007f]/.test(source + url)
    || /^(?:https?:|data:|blob:)/i.test(source)
  ) return null;
  try {
    const parsed = new URL(url);
    const filename = source.replace(/\\/g, "/").split("/").pop();
    const path = decodeURIComponent(parsed.pathname);
    if (
      !["http:", "https:"].includes(parsed.protocol)
      || !["localhost", "127.0.0.1", "[::1]"].includes(parsed.hostname)
      || parsed.username || parsed.password || parsed.hash
      || !/(?:^|\/)(?:workspace|external)\//.test(path)
      || !filename || !path.endsWith(`/${filename}`)
    ) return null;
  } catch { return null; }
  return { source, url };
}

const SAVE_FAILURE_GUIDANCE = new Map([
  ["share_unavailable", "출력 폴더의 네트워크 연결과 공유 경로를 확인한 후 다시 저장하세요."],
  ["permission_denied", "출력 폴더의 쓰기 권한을 확인한 후 다시 저장하세요."],
  ["destination_error", "출력 폴더의 경로와 남은 공간을 확인한 후 다시 저장하세요."],
]);

export function hmbSeedanceGenerationPreview(value) {
  const candidate = value && typeof value === "object" && !Array.isArray(value)
    ? (value.generation && typeof value.generation === "object" ? value.generation : value)
    : {};
  if (
    candidate.schema !== HMB_SEEDANCE_PREVIEW_SCHEMA
    || Number(candidate.version) !== HMB_SEEDANCE_PREVIEW_VERSION
  ) {
    return {
      schema: HMB_SEEDANCE_PREVIEW_SCHEMA,
      version: HMB_SEEDANCE_PREVIEW_VERSION,
      phase: "idle",
      job_id: "",
      started_at_ms: 0,
      elapsed_seconds: 0,
      guidance: "",
      action: "none",
      has_existing_video: false,
      media_revision: 0,
    };
  }
  const action = text(candidate.action, 32).toLowerCase() === "refresh_existing"
    ? "refresh_existing" : "none";
  const normalized = {
    schema: HMB_SEEDANCE_PREVIEW_SCHEMA,
    version: HMB_SEEDANCE_PREVIEW_VERSION,
    phase: canonicalPreviewPhase(candidate.phase),
    job_id: text(candidate.job_id, 160),
    started_at_ms: boundedInteger(candidate.started_at_ms, { max: 9_999_999_999_999 }),
    elapsed_seconds: boundedInteger(candidate.elapsed_seconds, { max: 604_800 }),
    guidance: text(candidate.guidance, 360),
    action,
    has_existing_video: candidate.has_existing_video === true,
    media_revision: boundedInteger(candidate.media_revision),
  };
  const saveFailure = candidate.save_failure;
  if (normalized.phase === "failed" && action === "refresh_existing" && normalized.job_id
    && SAVE_FAILURE_GUIDANCE.has(saveFailure?.kind)) {
    const code = saveFailure.winerror;
    normalized.save_failure = {
      kind: saveFailure.kind,
      winerror: Number.isInteger(code) && code > 0 && code <= 65535 ? code : null,
    };
  }
  const localPreview = localOriginalPreview(candidate.local_preview);
  if (localPreview) normalized.local_preview = localPreview;
  const publication = candidate.publication;
  if (normalized.phase === "succeeded" && normalized.job_id && publication?.job_id === normalized.job_id
    && PUBLICATION_STATUS_LABELS.has(publication.stage)) {
    normalized.publication = { job_id: normalized.job_id, stage: publication.stage };
  }
  return normalized;
}

function elapsedLabel(seconds) {
  const value = boundedInteger(seconds, { max: 604_800 });
  const hours = Math.floor(value / 3600);
  const minutes = Math.floor((value % 3600) / 60);
  const remainder = value % 60;
  return hours > 0
    ? `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`
    : `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
}

export function hmbSeedancePreviewPresentation(value, options = {}) {
  const generation = hmbSeedanceGenerationPreview(value);
  const playableVideo = options.playableVideo === true;
  const visibleVideo = options.visibleVideo === true;
  const previewError = options.previewError === true;
  const elapsed = elapsedLabel(generation.elapsed_seconds);
  const base = {
    visible: true,
    phase: generation.phase,
    mode: visibleVideo ? "badge" : "center",
    title: "",
    detail: generation.guidance,
    elapsed: "",
    busy: false,
    tone: "neutral",
    action: generation.action,
  };
  switch (generation.phase) {
    case "preparing":
      return { ...base, title: "준비 중…", detail: base.detail || "입력과 저장 위치를 확인하고 있습니다.", busy: true };
    case "source_preparing":
      return { ...base, title: "샷 참조 준비 중…", detail: base.detail || "이 샷의 최신 입력을 확인하고 있습니다.", busy: true };
    case "submitting":
      return { ...base, title: "작업 제출 중…", detail: base.detail || "생성 서버에 작업을 전달하고 있습니다.", busy: true };
    case "queued":
      return { ...base, title: "렌더 대기 중…", detail: base.detail || "서버 렌더 순서를 기다리고 있습니다.", elapsed, busy: true };
    case "running":
      return { ...base, title: "렌더 중…", detail: base.detail || "서버에서 영상을 생성하고 있습니다.", elapsed, busy: true };
    case "retrieving":
      return { ...base, title: "기존 작업 결과 확인 중…", detail: base.detail || "새 작업을 만들지 않고 기존 작업만 확인합니다.", busy: true };
    case "downloading":
      return { ...base, title: "완료된 영상 다운로드 중…", detail: base.detail || "서버 결과를 로컬 출력으로 가져오고 있습니다.", busy: true };
    case "verifying":
      return { ...base, title: "영상 검증 중…", detail: base.detail || "내려받은 영상 파일을 재생 검증하고 있습니다.", busy: true };
    case "cancelled_locally":
      return {
        ...base,
        title: "로컬 조회가 중단되었습니다",
        detail: base.detail || "서버 렌더는 계속 진행될 수 있습니다.",
        tone: "warning",
      };
    case "timed_out":
      return {
        ...base,
        title: "자동 조회 시간이 초과되었습니다",
        detail: base.detail || "서버 렌더는 계속 진행될 수 있습니다.",
        tone: "warning",
      };
    case "submission_unknown":
      return {
        ...base,
        title: "제출 결과 확인이 필요합니다",
        detail: base.detail || "새 작업을 제출하지 말고 기존 요청 결과를 확인하세요.",
        tone: "warning",
      };
    case "failed":
      if (generation.save_failure) {
        const { kind, winerror } = generation.save_failure;
        const guidance = SAVE_FAILURE_GUIDANCE.get(kind);
        return {
          ...base,
          title: "영상 저장 실패",
          detail: winerror ? `${guidance} (Windows 오류 ${winerror})` : guidance,
          tone: "error",
        };
      }
      return {
        ...base,
        title: "영상 생성에 실패했습니다",
        detail: base.detail || "Status의 오류 내용을 확인하세요.",
        tone: "error",
      };
    case "succeeded":
      // The native Griptape video loader owns loading, errors and playback.
      // A completed original must retain its own controls even before canplay
      // or after a transient media error; our status cannot hide that player.
      if (visibleVideo || playableVideo) return { ...base, visible: false, action: "none" };
      if (previewError) {
        return {
          ...base,
          title: "영상 재생 오류",
          detail: "파일은 저장되었습니다. 기본 비디오 로더에서 원본 영상을 확인하세요.",
          busy: false,
          tone: "warning",
          action: "none",
        };
      }
      return {
        ...base,
        title: "완료 영상을 준비 중…",
        detail: base.detail || "영상이 재생 가능해지는 즉시 표시합니다.",
        busy: true,
        action: "none",
      };
    default:
      return { ...base, visible: false, action: "none" };
  }
}

export function hmbSeedanceNextChangeOwner(container) {
  const next = Math.max(0, Number(container?.__hmbSeedanceChangeOwner) || 0) + 1;
  if (container) container.__hmbSeedanceChangeOwner = next;
  return next;
}

export function hmbSeedanceOwnsChange(container, owner) {
  return Math.max(0, Number(container?.__hmbSeedanceChangeOwner) || 0) === owner;
}

function uuid(value) {
  const normalized = text(value).toLowerCase();
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(normalized)
    ? normalized : "";
}

function hmbSeedanceNodeName(value) {
  if (typeof value !== "string") return "";
  const normalized = value.trim();
  if (
    !normalized
    || normalized.length > 512
    || Array.from(normalized).some((character) => character.charCodeAt(0) < 32)
  ) return "";
  return normalized;
}

export function hmbSeedanceRemotePromptRoute(value) {
  const source = value && typeof value === "object" && !Array.isArray(value)
    ? (value.remote_prompt_route && typeof value.remote_prompt_route === "object"
      ? value.remote_prompt_route : value)
    : {};
  const disconnected = {
    schema: "hmb-seedance-remote-prompt-route",
    version: 1,
    connected: false,
    source_node_name: "",
    previous_source_node_name: "",
    target_node_name: "",
    previous_target_node_name: "",
    source_parameter: "output",
    target_parameter: "prompt",
  };
  const sourceNodeName = hmbSeedanceNodeName(source.source_node_name);
  const rawPreviousSourceNodeName = source.previous_source_node_name ?? "";
  const previousSourceNodeName = rawPreviousSourceNodeName
    ? hmbSeedanceNodeName(rawPreviousSourceNodeName) : "";
  const targetNodeName = hmbSeedanceNodeName(source.target_node_name);
  const rawPreviousTargetNodeName = source.previous_target_node_name ?? "";
  const previousTargetNodeName = rawPreviousTargetNodeName
    ? hmbSeedanceNodeName(rawPreviousTargetNodeName) : "";
  if (
    source.schema !== disconnected.schema
    || Number(source.version) !== disconnected.version
    || source.connected !== true
    || source.source_parameter !== "output"
    || source.target_parameter !== "prompt"
    || !sourceNodeName
    || (rawPreviousSourceNodeName && !previousSourceNodeName)
    || !targetNodeName
    || (rawPreviousTargetNodeName && !previousTargetNodeName)
  ) return disconnected;
  return {
    ...disconnected,
    connected: true,
    source_node_name: sourceNodeName,
    previous_source_node_name: previousSourceNodeName === sourceNodeName
      ? "" : previousSourceNodeName,
    target_node_name: targetNodeName,
    previous_target_node_name: previousTargetNodeName === targetNodeName
      ? "" : previousTargetNodeName,
  };
}

export function hmbSeedanceShotCatalog(value) {
  const source = value && typeof value === "object" && !Array.isArray(value) ? value : {};
  if (JSON.stringify(Object.keys(source).sort()) !== JSON.stringify([
    "channel_uuid", "generation", "metadata_sha256", "publisher_instance_uuid",
    "schema", "shots", "version",
  ])) return {};
  const publisher = uuid(source.publisher_instance_uuid);
  const channel = uuid(source.channel_uuid);
  const generation = Number(source.generation);
  const metadataSha256 = text(source.metadata_sha256, 64).toLowerCase();
  if (
    source.schema !== "hmb-shot-routing-catalog"
    || source.version !== 1
    || !publisher
    || !channel
    || !Number.isSafeInteger(generation)
    || generation < 1
    || !/^[0-9a-f]{64}$/.test(metadataSha256)
    || !Array.isArray(source.shots)
    || source.shots.length < 1
    || source.shots.length > 5
  ) return {};
  const shotIds = new Set();
  const numbers = new Set();
  const shots = [];
  for (const raw of source.shots) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
    if (JSON.stringify(Object.keys(raw).sort()) !== JSON.stringify([
      "name", "number", "revision", "shot_uuid",
    ])) return {};
    const shotUuid = uuid(raw.shot_uuid);
    const number = Number(raw.number);
    const name = text(raw.name);
    const revision = Number(raw.revision);
    if (
      !shotUuid
      || shotIds.has(shotUuid)
      || !Number.isInteger(number)
      || number < 1
      || number > 5
      || numbers.has(number)
      || !name
      || name !== raw.name
      || !Number.isSafeInteger(revision)
      || revision < 0
    ) return {};
    shotIds.add(shotUuid);
    numbers.add(number);
    shots.push({ shot_uuid: shotUuid, number, name, revision });
  }
  shots.sort((left, right) => left.number - right.number || left.shot_uuid.localeCompare(right.shot_uuid));
  return {
    schema: "hmb-shot-routing-catalog",
    version: 1,
    publisher_instance_uuid: publisher,
    channel_uuid: channel,
    generation,
    metadata_sha256: metadataSha256,
    shots,
  };
}

function hmbSeedanceModeFields(source) {
  if (!Object.prototype.hasOwnProperty.call(source, "execution_mode")) return null;
  const valid = ["auto", "only", "shot", "waiting"].includes(source.execution_mode)
    && ["auto", "only", "shot"].includes(source.requested_mode)
    && (source.execution_mode !== "only" || source.requested_mode === "only")
    && (source.requested_mode !== "only" || source.execution_mode === "only")
    && Number.isSafeInteger(source.execution_mode_revision) && source.execution_mode_revision >= 0
    && Number.isSafeInteger(source.execution_mode_state_revision) && source.execution_mode_state_revision >= 0
    && /^[0-9a-f]{32}$/.test(String(source.execution_mode_instance || ""));
  // A partial modern snapshot cannot assert independent execution. Old hosts
  // without mode fields retain the legacy selector contract below.
  return valid ? {
    execution_mode: source.execution_mode,
    requested_mode: source.requested_mode,
    execution_mode_revision: source.execution_mode_revision,
    execution_mode_state_revision: source.execution_mode_state_revision,
    execution_mode_instance: source.execution_mode_instance,
  } : { execution_mode: "auto", requested_mode: "auto", execution_mode_revision: 0,
    execution_mode_state_revision: 0, execution_mode_instance: "" };
}

function hmbSeedanceShotIdentity(value) {
  const channel = uuid(value?.channel_uuid);
  const shot = uuid(value?.shot_uuid);
  if (!channel || !shot) return null;
  return { channel_uuid: channel, shot_uuid: shot,
    number: boundedInteger(value.number, { min: 1, max: 5 }), name: text(value.name, 160) };
}

function hmbSeedanceSelectionRequest(source, mode) {
  const request = source.selection_request;
  return mode?.execution_mode_instance && request?.schema === HMB_SEEDANCE_MODE_SELECTION_SCHEMA
    && request.version === 1 && ["only", "shot"].includes(request.mode)
    && request.expected_revision === mode.execution_mode_revision
    && request.expected_instance === mode.execution_mode_instance
    ? { schema: HMB_SEEDANCE_MODE_SELECTION_SCHEMA, version: 1, mode: request.mode,
      expected_revision: request.expected_revision, expected_instance: request.expected_instance } : null;
}

function hmbSeedanceShotSource(props) {
  const candidate = props?.value ?? props?.parameterValue ?? props?.defaultValue;
  let raw = candidate;
  if (typeof candidate === "string") {
    try { raw = JSON.parse(candidate); } catch { raw = {}; }
  }
  return raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
}

const HMB_SEEDANCE_MODEL_RESET_ACTION = "hmb-seedance-model-reset-action";
// Desktop mounts the same shot widget on the canvas, in a measurement
// container and in the inspector. These can be separate JS module instances.
const hmbSeedanceAnsweredModelChanges = Symbol.for("hmb.seedance.answeredModelChanges");

// Only native, displayable inputs may be projected through WidgetLoader's
// live store. Recovery, credentials, outputs and command state never enter it.
const GENERATOR_DISPLAY_FIELDS = [
  "model_id","mode","task","resolution","ratio","duration","generate_audio","return_last_frame",
  "local_video_upload_service","output_format","kling_audio_source","kling_dynamic_range",
  "output_file","kling_output_file",
];
function generatorDisplayPage(row, shot) {
  const raw = row?.display_page;
  if (row?.name !== shot.name || row?.number !== shot.number) return {};
  // Old model aliases can lack a display page. The gallery must still
  // check the immutable shot identity when the header arrives first.
  if (!["Seedance 2.5","Seedance 2.6","Kling 4.0"].includes(raw?.model_id))
    return {gallery_scope:galleryScope(row.gallery_scope)};
  const page = {};
  const kling = raw.model_id === "Kling 4.0";
  const draft = raw.model_id === "Seedance 2.5" && raw.mode === "Draft";
  for (const name of GENERATOR_DISPLAY_FIELDS) {
    if (name.startsWith("kling_") !== kling && !["model_id","task","resolution","ratio","duration"].includes(name)) continue;
    if ((name === "kling_dynamic_range" || (name === "return_last_frame" && raw.model_id === "Seedance 2.5"))
        && !["1080p","4k"].includes(raw.resolution)) continue;
    if (draft && (name === "resolution" || name === "return_last_frame" ||
        name === "output_format" && raw.local_video_upload_service !== "BytePlus Use Token")) continue;
    if (name === "mode" && raw.model_id !== "Seedance 2.5") continue;
    const value = raw[name];
    if (typeof value === "boolean" || Number.isFinite(value) ||
        (typeof value === "string" && value.length <= 1024 && !/[\x00-\x1f\x7f]/.test(value))) page[name] = value;
  }
  return {
    display_page:page,
    gallery_channel:galleryScope(row.gallery_channel),
    gallery_scope:galleryScope(row.gallery_scope),
    gallery_runtime_id:galleryToken(row.gallery_runtime_id) ? row.gallery_runtime_id : "",
    gallery_latest_id:galleryToken(row.gallery_latest_id) ? row.gallery_latest_id : "",
  };
}

export function hmbSeedanceShotState(props) {
  return hmbSeedanceStateFromSource(hmbSeedanceShotSource(props));
}

function hmbSeedanceStateFromSource(source) {
  const catalog = hmbSeedanceShotCatalog(source.shot_catalog);
  const requested = source.shot && typeof source.shot === "object" ? source.shot : {};
  const requestedChannel = uuid(requested.channel_uuid);
  const requestedUuid = uuid(requested.shot_uuid);
  const mode = hmbSeedanceModeFields(source);
  const request = hmbSeedanceSelectionRequest(source, mode);
  const pendingShot = hmbSeedanceShotIdentity(source.pending_shot) || hmbSeedanceShotIdentity(requested);
  const selection = mode?.requested_mode === "shot" && !request ? pendingShot : null;
  const selectionChannel = selection?.channel_uuid || requestedChannel;
  const selectionUuid = selection?.shot_uuid || requestedUuid;
  const requestedSelection = catalog.channel_uuid === selectionChannel
    ? catalog.shots?.find((shot) => shot.shot_uuid === selectionUuid) || null
    : null;
  const selected = mode?.execution_mode === "only" && !request ? null : requestedSelection || null;
  const state = {
    schema: "hmb-seedance-shot-ui",
    schema_version: 2,
    shot_catalog: catalog,
    shot: selected ? {
      channel_uuid: catalog.channel_uuid,
      shot_uuid: selected.shot_uuid,
      number: selected.number,
      name: selected.name,
    } : mode && (request?.mode === "shot" || mode.requested_mode === "shot") && pendingShot ? pendingShot : {
      channel_uuid: "",
      shot_uuid: "",
      number: 1,
      name: "Only",
    },
    generation: hmbSeedanceGenerationPreview(source.generation),
    draft: hmbSeedanceDraftState(!selected && (requested.channel_uuid || requested.shot_uuid)
      ? { cancel_available: source.draft?.cancel_available, active_job_id: source.draft?.active_job_id }
      : source.draft),
    remote_prompt_route: hmbSeedanceRemotePromptRoute(source),
    shot_edit_locks: Array.isArray(source.shot_edit_locks) ? source.shot_edit_locks
      .filter(lock => uuid(lock?.channel_uuid) && uuid(lock?.shot_uuid)) : [],
    shot_edit_fields: Array.isArray(source.shot_edit_fields) ? source.shot_edit_fields
      .filter(name => typeof name === "string") : [],
  };
  if (Array.isArray(source.shot_manager?.rows)) {
    const manager = source.shot_manager;
    const rows = new Map(manager.rows.slice(0, 5).map(row => [uuid(row?.shot_uuid), row]));
    state.shot_manager = {
      revision: boundedInteger(manager.revision),
      last_shot_uuid: uuid(manager.last_shot_uuid),
      request_id: text(manager.request_id, 64),
      editor_output: ["kling_output_file","output_file"].includes(manager.editor_output) ? manager.editor_output : "",
      editor_model: ["Seedance 2.5","Seedance 2.6","Kling 4.0"].includes(manager.editor_model) ? manager.editor_model : "",
      error: text(manager.error, 400),
      // Older saves could fold the selected row. Binding keeps its editor open.
      expanded: true,
      rows: (catalog.shots || []).filter(shot => rows.has(shot.shot_uuid)).map(shot => {
        // Shot numbers can change on a catalog edit. Only the verified UUID
        // identifies a row's live status and its execution destination.
        const value = rows.get(shot.shot_uuid);
        return { ...shot, ...generatorDisplayPage(value,shot), running: value?.running === true, locked: value?.locked === true,
          status: text(value?.status, 80), detail: text(value?.detail, 400) };
      }),
    };
  }
  if (mode) {
    Object.assign(state, mode);
    state.pending_shot = pendingShot || { channel_uuid: "", shot_uuid: "", number: 1, name: "" };
    if (request) state.selection_request = request;
  }
  if (typeof source.production_shot_code === "string") state.production_shot_code = source.production_shot_code;
  if (typeof source.production_shot_code_editable === "boolean") {
    state.production_shot_code_editable = source.production_shot_code_editable;
  }
  const confirmation = source.model_change_confirmation;
  if (typeof confirmation?.token === "string" && confirmation.token.length <= 128
      && confirmation.token && text(confirmation.from_model, 120) && text(confirmation.to_model, 120)) {
    state.model_change_confirmation = confirmation;
  }
  return state;
}

export function hmbSeedanceDraftState(value) {
  const raw = value && typeof value === "object" && !Array.isArray(value) ? value : {};
  // The host owns model capabilities. A switch to 2.6 can leave a 2.5 receipt
  // on this Shot. Keep common run state and cancellation of an existing job,
  // but never arm or poll a Final from that receipt. Legacy hosts omit the flag.
  const supported = raw.supported === undefined || raw.supported === true;
  const source = supported ? raw : {};
  return {
    ...(raw.supported !== undefined ? { supported } : {}),
    visible: source.visible === true,
    action: text(source.action, 80),
    preview_available: source.preview_available === true,
    render_completed: raw.render_completed === true,
    ...(raw.run_locked === true ? {run_locked:true} : {}),
    final_available: source.final_available === true,
    final_can_prepare: typeof source.final_can_prepare === "boolean" ? source.final_can_prepare : undefined,
    prepare_final_resolutions: Array.isArray(source.prepare_final_resolutions)
      ? HMB_SEEDANCE_FINAL_RESOLUTIONS.filter(resolution => source.prepare_final_resolutions.includes(resolution)) : [],
    final_preparing: source.final_preparing === true,
    job_id: text(source.job_id, 160),
    effective_resolution: text(source.effective_resolution, 16),
    busy: raw.busy === true,
    final_busy: source.final_busy === true,
    final_state: text(source.final_state, 32),
    final_visible: Object.prototype.hasOwnProperty.call(source, "final_visible") ? source.final_visible === true : undefined,
    source_completed: typeof source.source_completed === "boolean" ? source.source_completed : undefined,
    status_watch: source.status_watch === true,
    final_resolution: HMB_SEEDANCE_FINAL_RESOLUTIONS.includes(source.final_resolution) ? source.final_resolution : "",
    finals_by_resolution: source.finals_by_resolution === undefined ? undefined : Object.fromEntries(
      HMB_SEEDANCE_FINAL_RESOLUTIONS.map(resolution => [resolution, text(source.finals_by_resolution?.[resolution], 32) || "unknown"])),
    final_task_id: text(source.final_task_id, 128),
    active_action: text(source.active_action, 80),
    cancel_available: raw.cancel_available === true,
    active_job_id: text(raw.active_job_id, 160),
    final_error: text(source.final_error, 360),
    final_error_action_id: text(source.final_error_action_id, 128),
    reason: text(source.reason, 360),
  };
}

export function hmbSeedanceShotOptions(state) {
  const catalog = state?.shot_catalog;
  const options = [{
    key: HMB_SHOT_ONLY_KEY,
    channel_uuid: "",
    shot_uuid: "",
    number: 1,
    name: "Only",
    only: true,
    waiting: false,
  }];
  if (hmbSeedanceShotWaiting(state)) options.unshift({ key: HMB_SHOT_WAITING_KEY,
    channel_uuid: "", shot_uuid: "", number: 1, name: hmbSeedanceModeLabel(state), only: false, waiting: true });
  if (!catalog?.channel_uuid || !Array.isArray(catalog.shots) || !catalog.shots.length) {
    return options;
  }
  for (const shot of catalog.shots) {
    options.push({
      key: `${catalog.channel_uuid}\u001f${shot.shot_uuid}`,
      channel_uuid: catalog.channel_uuid,
      ...shot,
      waiting: false,
    });
  }
  return options;
}

export function hmbSeedancePaletteShotNumber(state) {
  const shot = state?.shot && typeof state.shot === "object" ? state.shot : {};
  const catalog = state?.shot_catalog && typeof state.shot_catalog === "object"
    ? state.shot_catalog : {};
  if (state?.execution_mode && hmbSeedanceShotWaiting(state)) {
    const pending = state.pending_shot || shot;
    return HMB_SEEDANCE_JEWEL_NIGHT_PALETTE[pending.number] ? pending.number : 1;
  }
  if (!shot.channel_uuid || !shot.shot_uuid || catalog.channel_uuid !== shot.channel_uuid) return 1;
  const selected = (catalog.shots || []).find((item) => item.shot_uuid === shot.shot_uuid);
  return selected && HMB_SEEDANCE_JEWEL_NIGHT_PALETTE[selected.number] ? selected.number : 1;
}

export function hmbSeedanceShotAccent(state) {
  return HMB_SEEDANCE_JEWEL_NIGHT_PALETTE[hmbSeedancePaletteShotNumber(state)];
}

export function hmbSeedanceShotLocked(state) {
  return state?.execution_mode !== "only" && Boolean(state?.shot?.shot_uuid) &&
    (state.shot_edit_locks?.some(lock => lock.channel_uuid === state.shot.channel_uuid &&
      lock.shot_uuid === state.shot.shot_uuid) === true ||
      state.shot_manager?.rows?.some(row => row.shot_uuid === state.shot.shot_uuid && (row.running || row.locked)) === true);
}

function hmbSeedanceShotComplete(state) {
  return Boolean(state.shot.shot_uuid && !hmbSeedanceShotWaiting(state) &&
    !hmbSeedanceShotLocked(state) && state.draft.render_completed);
}

function hmbSeedanceShotProgress(state) {
  return hmbSeedanceShotLocked(state) ? "로동중... 수정불가" : "";
}

function syncLockedParameterRows(container, state) {
  const node = hmbSeedanceNodeRoot(container);
  const fields = state && hmbSeedanceShotLocked(state) ? state.shot_edit_fields : [];
  const previous = container.__hmbShotFieldLock;
  const key = JSON.stringify(fields);
  if (previous && previous.node === node && previous.key === key) return;
  if (previous) {
    previous.observer?.disconnect();
    for (const row of previous.changed) row.inert = false;
    delete container.__hmbShotFieldLock;
  }
  if (!fields.length || !node?.querySelectorAll) return;
  const changed = new Set(), names = new Set(fields);
  const update = () => {
    for (const row of changed) {
      if (!node.contains(row) || !names.has(row.getAttribute("data-parameter-name"))) {
        changed.delete(row);
        row.inert = false;
      }
    }
    for (const row of node.querySelectorAll("[data-parameter-name]")) {
      if (names.has(row.getAttribute("data-parameter-name")) && !row.inert) {
        row.inert = true;
        changed.add(row);
      }
    }
  };
  update();
  const Observer = node.ownerDocument?.defaultView?.MutationObserver;
  const containsParameter = element => element.nodeType === 1 &&
    (element.hasAttribute("data-parameter-name") || element.querySelector("[data-parameter-name]"));
  const observer = Observer ? new Observer(records => {
    if (records.some(record => record.type === "attributes" ||
      [...record.addedNodes, ...record.removedNodes].some(containsParameter))) update();
  }) : null;
  observer?.observe(node, {childList: true, subtree: true, attributes: true, attributeFilter: ["data-parameter-name"]});
  container.__hmbShotFieldLock = {node, key, changed, observer};
}

function optionLabel(item) {
  if (item.waiting) return item.name;
  if (item.only) return "Only";
  return `${String(item.number).padStart(2, "0")} · ${item.name}`;
}

function hmbSeedanceDisplayTitle(state) {
  if (hmbSeedanceShotWaiting(state)) return hmbSeedanceModeLabel(state);
  if (state.shot_manager && state.execution_mode !== "only" && !state.shot.shot_uuid) return "샷 연결 대기";
  return state.shot.shot_uuid ? optionLabel(state.shot) : text(state.production_shot_code, 160) || "Only";
}

// The editor mounts the zoom label on demand and portals its editable name into
// the header. Only decorate the visible row's generated names. Keep React's text
// nodes, rename input, actual node name and all connection IDs intact.
function hmbSeedanceWatchTitles(container, state) {
  const node = container.closest?.("[data-stack-row]")?.closest?.(".react-flow__node");
  const frame = node?.querySelector?.(":scope > div.flex.flex-col.h-full.text-sm");
  const identity = container.querySelector?.("[data-hmb-native-identity]");
  const Observer = node?.ownerDocument?.defaultView?.MutationObserver;
  if (!Observer || !frame || !identity) return;
  let title = hmbSeedanceDisplayTitle(state);
  const labels = new Map();
  const sync = () => {
    const zoom = frame.querySelector(":scope > div.absolute.select-none.font-bold.z-50.left-0.max-w-full.truncate");
    const name = identity.querySelector("span.min-w-0.max-w-xs.truncate.select-none");
    for (const [part, previous] of labels) {
      if (part === zoom?.firstChild || part === name?.firstChild) continue;
      if (part.data === previous.title) part.data = previous.original;
      labels.delete(part);
    }
    for (const element of [zoom, name]) {
      const part = element?.firstChild;
      if (part?.nodeType !== 3 || part.nextSibling || element.isContentEditable) continue;
      const previous = labels.get(part);
      const original = previous?.title === part.data ? previous.original : part.data;
      if (!/^HMB\s*(?:Video|Seedance)\s*Generation(?:_\d+)?$/i.test(original)) {
        labels.delete(part);
        continue;
      }
      labels.set(part, { original, title });
      if (part.data !== title) part.data = title;
    }
  };
  const observer = new Observer(sync);
  observer.observe(frame, { childList: true });
  observer.observe(identity, { childList: true, subtree: true, characterData: true });
  sync();
  return {
    update(next) { title = hmbSeedanceDisplayTitle(next); sync(); },
    cleanup() {
      observer.disconnect();
      for (const [part, previous] of labels) {
        if (part.data === previous.title) part.data = previous.original;
      }
      labels.clear();
    },
  };
}

function optionMarkup(state) {
  const currentKey = hmbSeedanceShotKey(state);
  return hmbSeedanceShotOptions(state).map((item) => {
    const label = optionLabel(item);
    return `<option value="${escapeHtml(item.key)}"${item.key === currentKey ? " selected" : ""}${item.waiting ? " disabled" : ""}>${escapeHtml(label)}</option>`;
  }).join("");
}

export function hmbSeedanceSyncShotSelect(select, state) {
  if (!select) return false;
  const desired = hmbSeedanceShotOptions(state).map((item) => ({
    value: item.key,
    label: optionLabel(item),
    disabled: item.waiting === true,
  }));
  const current = Array.from(select.options || []);
  const optionsChanged = current.length !== desired.length || desired.some((item, index) => {
    const option = current[index];
    return !option
      || String(option.value) !== item.value
      || String(option.textContent ?? option.text ?? "") !== item.label
      || Boolean(option.disabled) !== item.disabled;
  });
  if (optionsChanged) select.innerHTML = optionMarkup(state);
  const expected = hmbSeedanceShotKey(state);
  if (String(select.value || "") !== expected) select.value = expected;
  setElementFlag(select, "disabled", hmbSeedanceShotLocked(state));
  return optionsChanged;
}

function hmbSeedanceSetStatus(container, message = "", detail = "") {
  const status = container?.querySelector?.(".hmb-seedance-shot__status");
  if (!status) return false;
  setElementText(status, message);
  setElementAttribute(status, "title", message ? String(detail?.message || detail || message) : "");
  return true;
}

const HMB_SEEDANCE_SHOT_CODE_RUN_ERROR = "프로젝트 · 샷 선택을 눌러 CGT 샷을 선택하세요.";
const HMB_SEEDANCE_SHOT_CODE_RUN_NOTICES = new WeakMap();

function hmbSeedanceProductionShotRunToken(source) {
  const token = source.production_shot_code_run_error;
  return typeof token === "string" && /^[0-9a-f]{32}$/.test(token) ? token : "";
}

function hmbSeedanceNormalizeProductionShotCode(value) {
  const code = value.trim();
  if (Array.from(code).length > 128 || !/^e[0-9]{3}_s[0-9]{3}(?![0-9])/i.test(code)
      || /[<>:"/\\|?*#\p{Cc}]|\.$/u.test(code)) return "";
  return code.replace(/^e([0-9]{3})_s/i, "e$1_s");
}

function hmbSeedanceProductionShotScope(state) {
  return JSON.stringify([state.execution_mode_instance, state.execution_mode,
    state.shot.channel_uuid, state.shot.shot_uuid]);
}

const HMB_SEEDANCE_ONLY_SHOT_SCHEMA = "hmb-seedance-only-shot-ui";
const HMB_SEEDANCE_ONLY_SHOT_ACTION = "hmb-seedance-only-shot-action";
const HMB_SEEDANCE_ONLY_SHOT_WAIT = "CGT 창 연결 중…";
const HMB_SEEDANCE_ONLY_SHOT_ERROR = "CGT 창을 열 수 없습니다. 작업공간 연결을 확인하세요.";

function hmbSeedanceOnlyShotDialog(trigger, request, current, {initialProject = "", projectAware = false} = {}) {
  const doc = trigger.ownerDocument;
  const dialog = doc.createElement("dialog");
  dialog.className = "hmb-seedance-cgt-dialog nodrag nopan nowheel";
  dialog.setAttribute("aria-label", "CGT 샷 선택 · 묶음 구성");
  dialog.innerHTML = `<style>
    .hmb-seedance-cgt-dialog{position:fixed;inset:0;margin:auto;box-sizing:border-box;width:min(1000px,94vw);height:min(682px,calc(100dvh - 24px));max-width:none;max-height:none;padding:0;border:1px solid #9f4a79;border-radius:14px;background:#0b1020;color:#edf1f9;font:13px/1.45 system-ui,sans-serif;color-scheme:dark}
    .hmb-seedance-cgt-dialog[open]{display:flex;flex-direction:column}.hmb-seedance-cgt-dialog::backdrop{background:#090b13ad}
    .hmb-seedance-cgt-dialog :is(header,footer){display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 16px;background:#1c2232}
    .hmb-seedance-cgt-dialog header{border-bottom:1px solid #45516c}.hmb-seedance-cgt-dialog footer{background:linear-gradient(100deg,#402039,#101626 70%)}
    .hmb-seedance-cgt-dialog h2,.hmb-seedance-cgt-dialog h3,.hmb-seedance-cgt-dialog p{margin:0}
    .hmb-seedance-cgt-dialog h2{font-size:17px}.hmb-seedance-cgt-dialog h3{font-size:15px}
    .hmb-seedance-cgt-dialog :is(button,select){font:inherit;color:inherit;border:1px solid #46516a;border-radius:7px;background:#212838;padding:7px 10px}
    .hmb-seedance-cgt-dialog button{cursor:pointer}.hmb-seedance-cgt-dialog button:hover:not(:disabled){background:#313d53}.hmb-seedance-cgt-dialog button:disabled{opacity:.55;cursor:default}
    .hmb-seedance-cgt-dialog :is(button,select):focus-visible{outline:2px solid #d9a5e8;outline-offset:2px}
    .hmb-seedance-cgt-dialog [data-confirm]{min-width:92px;background:#493453;border-color:#9968a2}
    .hmb-seedance-cgt-dialog .cgt-columns{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:14px;flex:1;min-height:0;padding:14px 16px}
    .hmb-seedance-cgt-dialog section{display:flex;flex-direction:column;gap:8px;min-width:0;min-height:0;padding:12px;background:#0e1525;border:1px solid #354058;border-radius:8px}
    .hmb-seedance-cgt-dialog .cgt-heading{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap}.hmb-seedance-cgt-dialog small{color:#9fb0c8}
    .hmb-seedance-cgt-dialog .cgt-tools{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr) auto;gap:6px;align-items:end}
    .hmb-seedance-cgt-dialog label{display:grid;gap:4px;min-width:0}.hmb-seedance-cgt-dialog select{width:100%;min-width:0;background:#090e1a}
    .hmb-seedance-cgt-dialog .cgt-scroll{flex:1;overflow:auto;overscroll-behavior:contain}.hmb-seedance-cgt-dialog table{width:100%;border-collapse:collapse}
    /* Keep stacking contexts stable when the fifth shot dims every Add button. */
    .hmb-seedance-cgt-dialog tbody button{isolation:isolate}
    .hmb-seedance-cgt-dialog thead{position:sticky;top:0;z-index:1;background:#0e1525}.hmb-seedance-cgt-dialog :is(td,th){text-align:left;padding:6px;overflow-wrap:anywhere}
    .hmb-seedance-cgt-dialog th{border-bottom:1px solid #354058}.hmb-seedance-cgt-dialog td:last-child{white-space:nowrap}
    .hmb-seedance-cgt-dialog tr[aria-selected=true]{background:#402039}.hmb-seedance-cgt-dialog output{min-width:0;overflow-wrap:anywhere;color:#e6edf7}
    .hmb-seedance-cgt-dialog .cgt-name strong{flex:none;white-space:nowrap}
    .hmb-seedance-cgt-dialog [data-selected] article,.hmb-seedance-cgt-dialog .cgt-name{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px;background:#141a2b;border:1px solid #354058;border-radius:7px;overflow-wrap:anywhere}
    .hmb-seedance-cgt-dialog [data-selected] article{margin-bottom:6px}.hmb-seedance-cgt-dialog article[data-child=true]{margin-left:14px}
    .hmb-seedance-cgt-dialog [role=alert]{padding-inline:16px;color:#ffb9c0}.hmb-seedance-cgt-dialog [role=alert]:empty{display:none}
    @media(max-width:700px){.hmb-seedance-cgt-dialog .cgt-columns{grid-template-columns:1fr}}
    @media(max-width:700px),(max-height:500px){
      .hmb-seedance-cgt-dialog .cgt-columns{overflow:auto;grid-auto-rows:minmax(max-content,1fr)}
      .hmb-seedance-cgt-dialog .cgt-scroll{min-height:120px;max-height:35vh}
    }
  </style><header><h2>CGT 샷 선택 · 묶음 구성</h2><button type="button" data-close aria-label="취소하고 닫기">닫기</button></header>
    <div class="cgt-columns"><section><div class="cgt-heading"><h3>CGT 본인 작업 목록</h3><small data-account></small></div>
      <div class="cgt-tools"><label>프로젝트<select data-project aria-label="프로젝트"></select></label><label>에피소드<select data-episode aria-label="에피소드"></select></label><button type="button" data-refresh>새로고침</button></div>
      <div class="cgt-scroll"><table><thead><tr><th scope="col">Shot</th><th scope="col">Artist</th><th scope="col">Task status</th><th scope="col">선택</th></tr></thead><tbody></tbody></table></div>
      <p role="status"></p></section><section><h3 data-selected-heading></h3><p class="cgt-name"><strong>예상 네이밍</strong><output data-hmb-cgt-exact-name aria-live="polite"></output></p><div class="cgt-scroll" data-selected></div></section></div>
    <p role="alert"></p><footer><span data-count></span><button type="button" data-confirm>확인</button></footer>`;
  const find = selector => dialog.querySelector(selector);
  const project = find("[data-project]"), episode = find("[data-episode]"), rows = find("tbody");
  const close = find("[data-close]"), refresh = find("[data-refresh]"), confirm = find("[data-confirm]");
  const status = find("[role=status]"), error = find("[role=alert]"), selectedRows = find("[data-selected]");
  const element = (tag, text) => { const node = doc.createElement(tag); node.textContent = text; return node; };
  const button = (text, label, disabled, action) => {
    const node = element("button", text);
    node.type = "button";
    node.setAttribute("aria-label", label);
    node.disabled = disabled;
    node.addEventListener("click", action);
    return node;
  };
  const setOptions = (select, choices, selected) => {
    select.replaceChildren(...choices.map(([value, label]) => {
      const option = element("option", label);
      option.value = value;
      return option;
    }));
    if (choices.some(([value]) => value === selected)) select.value = selected;
  };
  let tasks = [], shots = [], busy = false, committing = false;
  let visibleTasks, visibleEpisode;
  const catalogRows = new Map();
  const missingParent = "기존 대표 샷이 목록에 없습니다. 대표 샷을 다시 선택하세요.";
  const active = () => dialog.open && current();
  const naming = () => {
    const names = shots.map(shot => shot.source_name);
    const codes = names.map(name => /^(e[0-9]{3,})(s[0-9]{3,}c[0-9]{3,})__$/.exec(name));
    return codes.length > 1 && codes[0] && codes.every(code => code?.[1] === codes[0][1])
      ? `${codes[0][1]}_${codes.map(code => code[2]).join("-")}__` : names.join("+");
  };
  function renderCatalog() {
    // Retain the source rows and their scroll position across edits to the group.
    if (visibleTasks !== tasks || visibleEpisode !== episode.value) {
      visibleTasks = tasks;
      visibleEpisode = episode.value;
      catalogRows.clear();
      const fragment = doc.createDocumentFragment();
      for (const shot of tasks) {
        if (shot.episode !== visibleEpisode) continue;
        const row = doc.createElement("tr"), action = doc.createElement("td");
        const add = button("선택 추가", `${shot.source_name} 선택 추가`, false, () => {
          if (!active() || busy || catalogRows.get(shot.source_name)?.add !== add
              || shots.length >= 5 || shots.some(item => item.source_name === shot.source_name)) return;
          if (error.textContent === missingParent) setElementText(error, "");
          shots.push(shot);
          render();
          selectedRows.lastElementChild?.querySelector("button")?.focus({preventScroll:true});
        });
        catalogRows.set(shot.source_name, {row, add});
        action.append(add);
        row.append(element("td", shot.source_name), element("td", shot.artist), element("td", shot.status), action);
        fragment.append(row);
      }
      rows.replaceChildren(fragment);
    }
    const names = new Set(shots.map(shot => shot.source_name));
    for (const [name, entry] of catalogRows) {
      const selected = names.has(name);
      if (entry.selected !== selected) {
        const caption = selected ? "선택됨" : "선택 추가";
        setElementAttribute(entry.row, "aria-selected", String(selected));
        setElementText(entry.add, caption);
        setElementAttribute(entry.add, "aria-label", `${name} ${caption}`);
        entry.selected = selected;
      }
      setElementFlag(entry.add, "disabled", busy || selected || shots.length >= 5);
    }
  }
  function render() {
    const name = naming();
    project.disabled = refresh.disabled = busy;
    episode.disabled = busy || !tasks.length;
    confirm.disabled = busy || !shots.length || name.length > 128;
    close.disabled = committing;
    setElementText(find("[data-selected-heading]"), `선택한 샷 · 대표 / 하위 (${shots.length}/5)`);
    setElementText(find("output"), name || "샷을 선택하면 예상 실행명이 표시됩니다.");
    setElementText(find("[data-count]"), `${shots.length ? 1 : 0}개 대표 · ${Math.max(0, shots.length - 1)}개 하위`);
    renderCatalog();
    selectedRows.replaceChildren(...shots.map((shot, index) => {
      const row = element("article", `${index ? "하위" : "대표"} · ${shot.source_name}`);
      row.className = "hmb-cgt-selected-shot";
      row.dataset.child = String(index > 0);
      row.append(button("선택 해제", `${shot.source_name} 선택 해제`, busy || (index === 0 && shots.length > 1), () => {
        if (!active() || busy || shots[index] !== shot || (index === 0 && shots.length > 1)) return;
        shots.splice(index, 1);
        render();
        (catalogRows.get(shot.source_name)?.add || episode).focus();
      }));
      return row;
    }));
  }
  async function load(projectId = "", keep = false) {
    if (!active() || busy) return;
    const previous = keep ? shots : [];
    const previousEpisode = episode.value;
    busy = true;
    setElementText(error, "");
    setElementText(status, "CGT에서 본인에게 배정된 샷을 불러오는 중입니다.");
    render();
    try {
      const data = await request("catalog", {project_id:projectId, refresh:keep});
      if (!active()) return;
      if (!Array.isArray(data?.projects) || !Array.isArray(data?.tasks)) throw Error("CGT 샷 목록을 확인할 수 없습니다.");
      setOptions(project, [["", "프로젝트 선택"], ...data.projects.map(item => [item.id, item.label])], data.project_id);
      tasks = data.tasks;
      const byName = new Map(tasks.map(shot => [shot.source_name, shot]));
      // The first shot owns the group. Never promote a surviving child on refresh.
      const lostParent = previous.length && (project.value.toLowerCase() !== projectId.toLowerCase()
        || !byName.has(previous[0].source_name));
      shots = lostParent ? [] : previous.map(shot => byName.get(shot.source_name)).filter(Boolean);
      if (lostParent) setElementText(error, missingParent);
      const episodes = [...new Set(tasks.map(shot => shot.episode))];
      setOptions(episode, episodes.length ? episodes.map(value => [value, value]) : [["", "에피소드 선택"]], previousEpisode);
      setElementText(find("[data-account]"), data.account ? `${data.account} · AI_Shot · ${tasks.length}건` : "");
      setElementText(status, !data.available ? "CGT 프로젝트 또는 로그인 상태를 확인해 주세요." : !data.project_id
        ? "프로젝트를 선택하세요." : !tasks.length ? "이 프로젝트에 본인 배정 샷이 없습니다."
        : data.truncated ? "조회된 배정 샷이 일부만 표시됩니다." : "선택한 에피소드의 본인 배정 작업이 표시됩니다.");
    } catch (failure) {
      if (active()) {
        if (!keep) { tasks = []; shots = []; }
        setElementText(status, "");
        error.title = failure.message || "";
        setElementText(error, galleryFailureMessage(failure.message, "CGT 목록을 불러오지 못했습니다."));
      }
    } finally {
      if (active()) { busy = false; render(); }
    }
  }
  confirm.addEventListener("click", async () => {
    if (!active() || confirm.disabled) return;
    busy = committing = true;
    setElementText(error, "");
    render();
    try {
      const name = naming();
      const projectId = project.value;
      const data = await request("select", projectAware ? {name, project_id:projectId} : {name});
      const confirmed = projectAware
        ? data?.name === name && data?.project_id?.toLowerCase() === projectId.toLowerCase()
        : data?.changed === true;
      if (!confirmed) {
        throw Error("프로젝트 · 샷 선택을 적용하지 못했습니다.");
      }
      if (dialog.open) dialog.close();
    } catch (failure) {
      if (active()) {
        error.title = failure.message || "";
        setElementText(error, galleryFailureMessage(failure.message, "샷 선택을 적용하지 못했습니다."));
      }
    } finally {
      if (active()) { busy = committing = false; render(); }
    }
  });
  project.addEventListener("change", () => void load(project.value));
  episode.addEventListener("change", render);
  refresh.addEventListener("click", () => void load(project.value, true));
  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("cancel", event => { if (committing) event.preventDefault(); });
  for (const name of ["pointerdown", "click", "dblclick", "wheel", "keydown", "keyup"]) {
    dialog.addEventListener(name, event => event.stopPropagation());
  }
  dialog.addEventListener("close", () => {
    dialog.remove();
    if (trigger.isConnected) trigger.focus({preventScroll:true});
  }, {once:true});
  doc.body.append(dialog);
  try { dialog.showModal(); }
  catch (failure) { dialog.remove(); throw failure; }
  void load(initialProject);
  return dialog;
}

// One sheet per identical Generator style block in the document. Installing
// the full stack selectors on every visible AND measuring row invalidates
// every other node each time the workflow is restored. Detached roots and
// collisions retain their own styles. Shot colours stay on each header.
function hmbGeneratorMarkup(container, html, id) {
  const doc = container.ownerDocument;
  if (!doc?.head || container.getRootNode?.() !== doc) return html;
  const start = html.indexOf("<style>"), stop = html.indexOf("</style>");
  if (start < 0 || stop < start || html.slice(0, start).trim()) return html;
  const css = html.slice(start + 7, stop);
  let sheet = doc.getElementById(id);
  if (!sheet) {
    sheet = doc.createElement("style");
    sheet.id = id;
    sheet.textContent = css;
    doc.head.append(sheet);
  }
  return sheet.parentNode === doc.head && sheet.tagName === "STYLE" &&
    !sheet.disabled && sheet.textContent === css ? html.slice(stop + 8) : html;
}

function hmbSeedanceOnlyShotWidget(container, initialProps) {
  container.innerHTML = hmbGeneratorMarkup(container, `<style>
    .hmb-seedance-project-shot{display:flex;align-items:center;justify-content:center;width:100%;min-height:34px;padding:5px 12px;color:#f1e9f5;background:#5a3d65;border:1px solid #8b6395;border-radius:8px;font:500 13px system-ui;cursor:pointer}
    .hmb-seedance-project-shot:hover:not(:disabled){background:#6a4b75}
    .hmb-seedance-project-shot:disabled{opacity:.5;cursor:default}
    .hmb-seedance-project-shot span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .hmb-seedance-project-shot [data-hmb-project-shot-status]{color:#ffcbad}
    .hmb-seedance-project-shot [data-hmb-project-shot-status]:empty{display:none}
  </style><button type="button" class="hmb-seedance-project-shot nodrag nopan" data-hmb-project-shot aria-haspopup="dialog"><span></span><span data-hmb-project-shot-status role="status"></span></button>`, "hmb-seedance-project-style");
  const button = container.querySelector("[data-hmb-project-shot]");
  const label = button.querySelector("span");
  const status = button.querySelector("[data-hmb-project-shot-status]");
  let props = initialProps;
  let warmTimer;
  let warmScope = "";
  let openTimer;
  let openTarget;
  let fallbackDialog;
  let pendingAction;
  const usesProjectActions = state => state.action_protocol === 2;
  const acceptsActions = state => (state.action_protocol === 1 || usesProjectActions(state))
    && typeof props?.onChange === "function";
  const actionId = () => Array.from(container.ownerDocument.defaultView.crypto.getRandomValues(new Uint8Array(16)),
    value => value.toString(16).padStart(2, "0")).join("");
  const actionPayload = (state, action, fields) => ({schema:HMB_SEEDANCE_ONLY_SHOT_ACTION, action,
    request_id:actionId(), instance:state.execution_mode_instance, revision:state.execution_mode_state_revision, ...fields});
  const clearAction = () => {
    const ticket = pendingAction;
    pendingAction = null;
    clearTimeout(ticket?.timer);
    return ticket;
  };
  const abortAction = () => clearAction()?.reject(Error("샷 선택 창이 닫혔습니다."));
  const fallbackRequest = (state, action, fields) => new Promise((resolve, reject) => {
    if (pendingAction || !acceptsActions(state)) { reject(Error(HMB_SEEDANCE_ONLY_SHOT_ERROR)); return; }
    const payload = actionPayload(state, action, fields);
    const ticket = {id:payload.request_id, resolve, reject};
    pendingAction = ticket;
    const fail = reason => {
      if (pendingAction === ticket) clearAction().reject(new Error(reason?.message || "CGT 응답을 받지 못했습니다. 다시 시도하세요."));
    };
    ticket.timer = setTimeout(fail, 30000);
    try { Promise.resolve(props.onChange(payload)).catch(fail); }
    catch (failure) { fail(failure); }
  });
  const showStatus = message => {
    setElementText(status, message);
    setElementFlag(label, "hidden", message);
    const title = message || label.textContent;
    if (button.title !== title) button.title = title;
  };
  const stopOpening = () => {
    clearTimeout(openTimer);
    openTarget = null;
    showStatus("");
  };
  const targetFor = state => {
    const nodeName = hmbSeedanceNodeName(state.node_name)
      || hmbSeedanceNodeName(container.closest?.("[data-param-node]")?.getAttribute("data-param-node"))
      || hmbSeedanceNodeName(hmbSeedanceNodeRoot(container)?.getAttribute("data-id"));
    return nodeName ? {node_name:nodeName, instance:state.execution_mode_instance,
      revision:state.execution_mode_state_revision} : null;
  };
  const warm = (remaining = 6) => {
    const state = hmbSeedanceShotSource(props);
    if (!button.isConnected || state.execution_mode !== "only" || !state.execution_mode_instance) return;
    if (!usesProjectActions(state)) {
      const target = targetFor(state);
      const prepare = container.ownerDocument.defaultView?.__hmbPrepareOnlyProjectShot;
      try { if (target && prepare?.(target)) return; }
      catch { /* Use the Generator's own transport when the editor cannot prepare. */ }
    }
    if (acceptsActions(state)) {
      try { Promise.resolve(props.onChange(actionPayload(state, "prepare"))).catch(() => {}); }
      catch { /* Preparation is optional and a later click can still query CGT. */ }
      return;
    }
    if (remaining) warmTimer = setTimeout(() => warm(remaining - 1), 200);
  };
  const isCurrent = target => {
    if (!button.isConnected || button.disabled) return false;
    const latest = targetFor(hmbSeedanceShotSource(props));
    return latest?.node_name === target.node_name && latest.instance === target.instance && latest.revision === target.revision;
  };
  const update = next => {
    const state = hmbSeedanceShotSource(next);
    if (state.schema === HMB_SEEDANCE_ONLY_SHOT_ACTION) return;
    props = next;
    const name = state.production_shot_code || "CGT 샷 선택";
    setElementText(label, name);
    setElementFlag(button, "disabled", state.execution_mode !== "only" || !state.execution_mode_instance || props?.disabled);
    const result = state.action_result;
    if (pendingAction && result?.request_id === pendingAction.id) {
      const ticket = clearAction();
      if (result.ok === true) ticket.resolve(result.data);
      else ticket.reject(Error(result.message || "CGT 샷 요청을 완료하지 못했습니다."));
    }
    const modal = fallbackDialog;
    if (modal && (button.disabled || modal.instance !== state.execution_mode_instance
        || modal.revision !== state.execution_mode_state_revision)) {
      fallbackDialog = null;
      abortAction();
      modal.dialog.close();
    }
    if (openTarget && !isCurrent(openTarget)) stopOpening();
    if (button.disabled || !status.textContent) showStatus("");
    const scope = !button.disabled ? state.execution_mode_instance : "";
    if (scope !== warmScope) {
      clearTimeout(warmTimer);
      warmScope = scope;
      if (scope) warmTimer = setTimeout(() => warm(), 0);
    }
  };
  const openFallback = state => {
    if (!acceptsActions(state)) return false;
    stopOpening();
    const instance = state.execution_mode_instance, revision = state.execution_mode_state_revision;
    const current = () => {
      const latest = hmbSeedanceShotSource(props);
      return button.isConnected && !button.disabled && latest.execution_mode_instance === instance
        && latest.execution_mode_state_revision === revision;
    };
    try {
      const dialog = hmbSeedanceOnlyShotDialog(button, (action, fields) => fallbackRequest(state, action, fields),
        current, {initialProject:state.production_shot_project, projectAware:usesProjectActions(state)});
      const modal = {dialog, instance, revision};
      fallbackDialog = modal;
      dialog.addEventListener("close", () => {
        if (fallbackDialog !== modal) return;
        fallbackDialog = null;
        abortAction();
      }, {once:true});
      return true;
    } catch { return false; }
  };
  const open = () => {
    if (button.disabled || openTarget || fallbackDialog?.dialog.open) return;
    if (fallbackDialog) { abortAction(); fallbackDialog = null; }
    const state = hmbSeedanceShotSource(props);
    if (usesProjectActions(state)) {
      // The project-aware selection must use this node's parameter. The legacy
      // editor overlay can confirm a name but cannot confirm its project.
      if (!openFallback(state)) showStatus(HMB_SEEDANCE_ONLY_SHOT_ERROR);
      return;
    }
    const target = targetFor(state);
    const nativePicker = () => container.ownerDocument.defaultView?.__hmbOpenOnlyProjectShot;
    if (!target) {
      if (!openFallback(state)) showStatus(HMB_SEEDANCE_ONLY_SHOT_ERROR);
      return;
    }
    if (!nativePicker() && openFallback(state)) return;
    openTarget = target;
    const tryOpen = remaining => {
      if (!isCurrent(target)) {
        stopOpening();
        return;
      }
      let opened;
      try {
        const picker = nativePicker();
        opened = picker?.({button, ...target, isCurrent: () => isCurrent(target)});
      } catch {
        stopOpening();
        if (!openFallback(state)) showStatus(HMB_SEEDANCE_ONLY_SHOT_ERROR);
        return;
      }
      if (opened) {
        stopOpening();
      } else if (remaining) {
        showStatus(HMB_SEEDANCE_ONLY_SHOT_WAIT);
        openTimer = setTimeout(() => tryOpen(remaining - 1), 200);
      } else {
        stopOpening();
        if (!openFallback(state)) showStatus(HMB_SEEDANCE_ONLY_SHOT_ERROR);
      }
    };
    tryOpen(12);
  };
  button.addEventListener("click", open);
  update(initialProps);
  return {update, cleanup() {
    clearTimeout(warmTimer);
    clearTimeout(openTimer);
    abortAction();
    fallbackDialog?.dialog.close();
    fallbackDialog = null;
    button.removeEventListener("click", open);
    container.replaceChildren();
  }};
}

function hmbSeedanceSyncProductionShotRunError(container, state, source) {
  const scope = hmbSeedanceProductionShotScope(state);
  const missingCode = state.execution_mode === "only" && !state.production_shot_code;
  const active = container.__hmbSeedanceProductionShotRunNotice;
  if (active && (!missingCode || active.scope !== scope)) active.close();
  const token = hmbSeedanceProductionShotRunToken(source);
  if (!token || token === container.__hmbSeedanceProductionShotRunToken) return;
  container.__hmbSeedanceProductionShotRunToken = token;
  if (!missingCode || !state.execution_mode_instance || !container.isConnected
      || container.checkVisibility?.({checkOpacity:true, checkVisibilityCSS:true}) === false) return;

  const doc = container.ownerDocument;
  let seen = HMB_SEEDANCE_SHOT_CODE_RUN_NOTICES.get(doc);
  if (!seen) HMB_SEEDANCE_SHOT_CODE_RUN_NOTICES.set(doc, seen = new Set());
  if (seen.has(token)) return;
  seen.add(token);
  if (seen.size > 32) seen.delete(seen.values().next().value);
  if (container.__hmbSeedanceProductionShotRunNotice) return;

  const dialog = doc.createElement("dialog");
  dialog.className = "hmb-seedance-shot-code-dialog hmb-seedance-shot-run-notice nodrag nopan";
  dialog.setAttribute("role", "alertdialog");
  dialog.setAttribute("aria-label", "샷 번호 입력 안내");
  const message = doc.createElement("p");
  message.textContent = HMB_SEEDANCE_SHOT_CODE_RUN_ERROR;
  const actions = doc.createElement("footer");
  const confirm = doc.createElement("button");
  confirm.type = "button";
  confirm.textContent = "확인";
  confirm.autofocus = true;
  actions.append(confirm);
  dialog.append(message, actions);
  const notice = {scope, close() {
    delete container.__hmbSeedanceProductionShotRunNotice;
    if (dialog.open) dialog.close();
    dialog.remove();
  }};
  container.__hmbSeedanceProductionShotRunNotice = notice;
  confirm.onclick = notice.close;
  dialog.addEventListener("cancel", event => { event.preventDefault(); notice.close(); });
  dialog.addEventListener("close", () => {
    if (container.__hmbSeedanceProductionShotRunNotice === notice) notice.close();
  }, {once:true});
  for (const type of ["keydown", "pointerdown", "click"]) dialog.addEventListener(type, event => event.stopPropagation());
  doc.body.append(dialog);
  dialog.showModal();
}

function hmbSeedanceSyncModelResetPrompt(container, state, props) {
  const request = state.model_change_confirmation;
  const current = container.__hmbSeedanceModelResetPrompt;
  if (request?.token === current?.token && current && !props?.disabled) return;
  current?.dispose();
  if (!request || props?.disabled || typeof props?.onChange !== "function" || !container.isConnected) return;

  const doc = container.ownerDocument;
  if (container.closest(".absolute.pointer-events-none")) return;
  const answered = doc[hmbSeedanceAnsweredModelChanges] ??= new Set();
  if (answered.has(request.token) || [...doc.querySelectorAll("dialog.hmb-seedance-model-reset")]
      .some(el => el.__hmbModelResetToken === request.token)) return;

  const dialog = doc.createElement("dialog");
  dialog.className = "hmb-seedance-model-reset nodrag nopan";
  dialog.__hmbModelResetToken = request.token;
  dialog.setAttribute("role", "alertdialog");
  dialog.setAttribute("aria-label", "모델 변경 확인");
  dialog.innerHTML = `<style>
      .hmb-seedance-model-reset{
        position:fixed;inset:50% auto auto 50%;transform:translate(-50%,-50%);margin:0;
        width:min(460px,calc(100vw - 36px));max-height:calc(100dvh - 36px);overflow:auto;
        box-sizing:border-box;padding:22px;border:1px solid #47534f;border-radius:12px;
        background:#202624;color:#eef4f0;font:14px/1.5 "Malgun Gothic",system-ui,sans-serif;
      }
      .hmb-seedance-model-reset::backdrop{background:transparent;backdrop-filter:none}
      .hmb-seedance-model-reset h2{font-size:19px;margin:0 0 12px}
      .hmb-seedance-model-reset p{margin:8px 0;color:#d3ddd7;overflow-wrap:anywhere}
      .hmb-seedance-model-reset [role="alert"]{color:#ffb7bd}.hmb-seedance-model-reset [role="alert"]:empty{display:none}
      .hmb-seedance-model-reset footer{display:flex;justify-content:flex-end;gap:8px;margin-top:18px}
      .hmb-seedance-model-reset button{font:inherit;color:#fff;background:#3b4641;border:1px solid #69736d;border-radius:6px;padding:6px 14px;cursor:pointer}
      .hmb-seedance-model-reset button[data-model-reset-accept]{background:#853d40;border-color:#a35154}
      .hmb-seedance-model-reset button:disabled{opacity:.6;cursor:wait}
    </style><h2>모델을 변경하고 초기화할까요?</h2>
    <p data-model-reset-models></p>
    <p>이 제네레이터의 이전 생성 결과와 렌더 상태를 초기화합니다. 저장된 영상 파일은 보존됩니다.</p>
    <p data-model-reset-error role="alert"></p>
    <footer><button type="button" data-model-reset-cancel autofocus>취소</button>
      <button type="button" data-model-reset-accept>초기화 후 변경</button></footer>`;
  dialog.querySelector("[data-model-reset-models]").textContent =
    `${text(request.from_model, 120)} → ${text(request.to_model, 120)}`;
  const cancel = dialog.querySelector("[data-model-reset-cancel]");
  const accept = dialog.querySelector("[data-model-reset-accept]");
  const error = dialog.querySelector("[data-model-reset-error]");
  let sending = false;
  const prompt = { token: request.token, dispose() {
    if (container.__hmbSeedanceModelResetPrompt === prompt) delete container.__hmbSeedanceModelResetPrompt;
    if (dialog.open) dialog.close();
    dialog.remove();
  }};
  container.__hmbSeedanceModelResetPrompt = prompt;

  const answer = async confirm => {
    if (sending || container.__hmbSeedanceModelResetPrompt !== prompt) return;
    const latest = container.__hmbSeedanceLatestProps;
    if (latest?.disabled || hmbSeedanceShotState(latest).model_change_confirmation?.token !== request.token) {
      prompt.dispose();
      return;
    }
    sending = cancel.disabled = accept.disabled = true;
    answered.add(request.token);
    if (answered.size > 64) answered.delete(answered.values().next().value);
    error.textContent = "";
    try {
      await latest.onChange({ schema: HMB_SEEDANCE_MODEL_RESET_ACTION, token: request.token, confirm });
    } catch {
      answered.delete(request.token);
      if (container.__hmbSeedanceModelResetPrompt === prompt) {
        sending = cancel.disabled = accept.disabled = false;
        error.textContent = "모델 변경 응답을 보내지 못했습니다. 다시 시도하세요.";
      }
      return;
    }
    prompt.dispose();
  };
  cancel.onclick = () => answer(false);
  accept.onclick = () => answer(true);
  dialog.addEventListener("cancel", event => { event.preventDefault(); answer(false); });
  dialog.addEventListener("close", () => { prompt.dispose(); }, {once:true});
  for (const type of ["keydown", "pointerdown", "click"]) dialog.addEventListener(type, event => event.stopPropagation());
  doc.body.append(dialog);
  try { dialog.showModal(); cancel.focus(); } catch { prompt.dispose(); }
}

const GENERATOR_TASK_ROW = '[data-stack-row]:has(> [data-parameter-name="task"])';
const GENERATOR_MODE_ROW = '[data-stack-row]:has(> [data-parameter-name="mode"])';
const GENERATOR_AUDIO_ROW = '[data-stack-row]:is([data-hmb-kling-audio-compact],:has(> [data-parameter-name="kling_audio_source"]))';
const GENERATOR_EXTRA_ROW = `:is(${GENERATOR_MODE_ROW},${GENERATOR_AUDIO_ROW})`;
const HMB_GENERATOR_STYLE = `
  .hmb-seedance-shot :is(.hmb-seedance-shot__select,.hmb-seedance-shot__mode,[data-gallery-jump])[hidden]{display:none!important}
  .hmb-seedance-shot[data-generator-binding="true"] [data-hmb-native-actions] button:has(svg:is(.lucide-square-play,.lucide-play-square,.lucide-fast-forward)){display:none!important}
  .hmb-seedance-shot__mode{flex:0 0 clamp(100px,25%,155px);height:40px;margin-left:auto;padding:0 10px;border:1px solid rgba(var(--shot-rgb),.48);border-radius:5px;color:inherit;background:#161826;font-size:13px;font-weight:700}
  .hmb-seedance-shot [data-gallery-jump]{max-width:145px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;height:30px;padding:0 9px;border:1px solid #855177;border-radius:7px;color:#ffc3e1;background:#301d30;font:750 11px system-ui;cursor:pointer}
  .hmb-generator-rows{flex:none;min-width:0;color:#e6edf7;font:11px "Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,sans-serif;user-select:none}
  .hmb-generator-rows:empty{display:none}
  .hmb-generator-rows *{box-sizing:border-box;min-width:0}
  .hmb-generator-row{display:flex;align-items:center;gap:6px;height:${HMB_GENERATOR_ROW_HEIGHT}px;border-top:1px solid rgba(var(--row-rgb),.35);border-radius:5px;background:linear-gradient(90deg,rgba(var(--row-rgb),.12),transparent)}
  .hmb-generator-row[data-active=true]{box-shadow:inset 3px 0 var(--row-accent);background:linear-gradient(90deg,rgba(var(--row-rgb),.23),rgba(var(--row-rgb),.04))}
  .hmb-generator-row button{font:inherit;color:inherit;cursor:pointer}
  .hmb-generator-row button:disabled{cursor:not-allowed;opacity:.6}
  .hmb-generator-row button:focus-visible,.hmb-generator-row button:enabled:active{outline:2px solid var(--row-accent);outline-offset:-3px}
  .hmb-generator-row [data-generator-select]{flex:1;min-width:0;height:100%;display:flex;align-items:center;gap:10px;padding:4px 8px;border:0;background:transparent;text-align:left}
  .hmb-generator-row [data-generator-number]{display:grid;place-items:center;flex:none;width:29px;height:29px;border:1px solid var(--row-accent);border-radius:7px;color:var(--row-accent);font-weight:850}
  .hmb-generator-row b,.hmb-generator-row [data-generator-status]{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hmb-generator-row [data-generator-reset]{flex:0 0 62px;height:27px;padding:0;white-space:nowrap;border:1px solid rgba(var(--row-rgb),.48);border-radius:6px;background:rgba(var(--row-rgb),.1);color:#e6edf7;font-weight:700}
  .hmb-generator-row [data-generator-reset]:enabled:hover{background:rgba(var(--row-rgb),.25)}
  .hmb-generator-row [data-generator-indicator]{flex:0 0 101px;min-width:0;display:flex;align-items:center;justify-content:flex-end;gap:8px;height:100%;padding:0 8px 0 0;border:0;background:transparent}
  .hmb-generator-row [data-generator-status]{color:#a6b6ca;font-size:10px}
  .hmb-generator-row [data-generator-chevron]{flex:none}
  .hmb-generator-row[data-complete=true] [data-generator-status]{color:#92e5ad}
  .hmb-generator-row [data-generator-run]{flex:0 0 29px;height:29px;margin-right:6px;border:1px solid rgba(var(--row-rgb),.5);border-radius:7px;background:rgba(var(--row-rgb),.12);color:var(--row-accent);font-size:16px}
  .hmb-generator-row[data-locked=true]{filter:grayscale(1);background:#232630;color:#c1c4cb;box-shadow:none}
  [data-hmb-generator-head]{height:var(--hmb-generator-head-height)!important;min-height:var(--hmb-generator-head-height)!important;max-height:var(--hmb-generator-head-height)!important}
  [data-hmb-generator-stack=switching] [data-stack-row]:not(:has(.hmb-seedance-shot)),
  [data-hmb-generator-stack=switching] .hmb-seedance-shot :is(.hmb-seedance-shot__final-controls,[data-hmb-native-actions],[data-gallery-jump]){interactivity:inert!important;pointer-events:none!important}
  /* An unresolved binding or mode change has no safe editor to retain. */
  [data-hmb-generator-stack=switching]:not([data-hmb-generator-hold],[data-hmb-project]) [data-stack-row]:not(:has(.hmb-seedance-shot)),
  [data-hmb-generator-stack=switching]:not([data-hmb-generator-hold]) .hmb-seedance-shot__final-controls{visibility:hidden!important}
  /* Newly mounted vendor controls must not expose the previous shot's inputs. */
  [data-hmb-project] [data-stack-row] :where([data-parameter-name]:not(:has(.hmb-seedance-shot),[data-parameter-name="HMB_SEEDANCE_GALLERY"],[data-parameter-name="VIDEO_OUT"])){visibility:hidden}
  ${GENERATOR_DISPLAY_FIELDS.map(key=>'[data-hmb-project~="'+key+'"] [data-stack-row] [data-parameter-name="'+key+'"]').join(",")}{visibility:visible}
  [data-hmb-generator-stack] > .hmb-generator-rows[data-generator-tail]{order:1;width:100%;max-width:100%;margin-inline:auto}
  [data-hmb-generator-stack] > [aria-hidden=true].grow.shrink-0.basis-0{order:2}
  /* Task is common to all models. Only 2.5 Mode and Kling audio alternate.
     The SDK can mount them in either order or briefly leave both absent. */
  [data-hmb-generator-stack=switching][data-hmb-hold-settings] > ${GENERATOR_EXTRA_ROW}{
    height:var(--hmb-hold-mode)!important;min-height:var(--hmb-hold-mode)!important;max-height:var(--hmb-hold-mode)!important;flex-basis:var(--hmb-hold-mode)!important
  }
  [data-hmb-generator-stack=switching][data-hmb-hold-settings=""] > ${GENERATOR_EXTRA_ROW} ~ ${GENERATOR_EXTRA_ROW},
  [data-hmb-generator-stack=switching][data-hmb-hold-settings="task"] > ${GENERATOR_EXTRA_ROW},
  [data-hmb-generator-stack=switching][data-hmb-hold-settings="mode"] > ${GENERATOR_AUDIO_ROW},
  [data-hmb-generator-stack=switching][data-hmb-hold-settings="audio"] > ${GENERATOR_MODE_ROW}{
    display:none!important
  }
  [data-hmb-generator-stack=switching][data-hmb-hold-settings] > ${GENERATOR_TASK_ROW}{
    height:var(--hmb-hold-task)!important
  }
  [data-hmb-generator-stack=switching][data-hmb-hold-settings="mode"]:not(:has(> [data-stack-row] > [data-parameter-name="mode"])) > ${GENERATOR_TASK_ROW}{
    margin-top:calc(var(--hmb-hold-mode) + var(--hmb-hold-gap))!important
  }
  [data-hmb-generator-stack=switching][data-hmb-hold-settings="audio"]:not(:has(> [data-hmb-kling-audio-compact],> [data-stack-row] > [data-parameter-name="kling_audio_source"])) > ${GENERATOR_TASK_ROW}{
    margin-bottom:calc(var(--hmb-hold-mode) + 2 * var(--hmb-hold-gap))!important
  }
  /* Draft omits resolution. Keep the settings box steady across the same
     transition even when the SDK has already removed the resolution row. */
  [data-hmb-generator-stack=switching][data-hmb-hold-settings] > div.flex-shrink-0:has(> [data-stack-row] :is([data-parameter-name="resolution"],[data-parameter-name="ratio"],[data-parameter-name="duration"])){
    height:var(--hmb-hold-settings)!important;overflow:clip
  }
  /* Desktop sizes the player separately from its settings. Keep both the
     allocated slot and the actual widget at their last visible height. */
  [data-hmb-generator-stack=switching][data-hmb-hold-settings] > [data-stack-row]:has(> [data-parameter-name="HMB_SEEDANCE_GALLERY"]),
  [data-hmb-generator-stack=switching][data-hmb-hold-settings] > [data-stack-row] > [data-parameter-name="HMB_SEEDANCE_GALLERY"] .widget-container{
    height:var(--hmb-hold-player)!important
  }
  [data-hmb-generator-stack=switching][data-hmb-hold-settings] > [data-stack-row]:has(> :is([data-parameter-name="kling_output_file"],[data-parameter-name="output_file"])){
    height:var(--hmb-hold-file)!important
  }
  [data-hmb-confirmed-model] > .truncate{display:none}
  [data-hmb-confirmed-model]::before{content:attr(data-hmb-confirmed-model);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  /* Desktop 0.34 allocates 40px to an unmeasured audio row. Its tabs
     already take 34px. Reserve the first 2px for the two native fields
     (40→41), and the remaining 4px for the player until the SDK measures.
     A measured row, another model or another layout needs no override. */
  @supports (flex-basis:calc-size(auto,size + 4px)) {
    [data-hmb-generator-stack]:not([data-hmb-hold-settings]) > [data-hmb-kling-audio-compact][style^="height: 40px"] ~ [data-stack-row]:has([data-parameter-name="HMB_SEEDANCE_GALLERY"]){
      margin-top:2px;flex-basis:calc-size(auto,size + 4px)
    }
    [data-hmb-generator-stack]:not([data-hmb-hold-settings]) > [data-hmb-kling-audio-compact][style^="height: 40px"] ~ [data-stack-row] [data-parameter-name="HMB_SEEDANCE_GALLERY"] .widget-container{flex-basis:calc-size(auto,size + 4px)!important}
  }
`;

function render(state) {
  const number = hmbSeedancePaletteShotNumber(state);
  const accent = HMB_SEEDANCE_JEWEL_NIGHT_PALETTE[number];
  const theme = SHOT_THEME[number];
  return `
    <style>
      :is(.hmb-seedance-shot,.hmb-seedance-cgt-dialog,.hmb-seedance-model-reset,.hmb-seedance-shot-code-dialog,.hmb-seedance-preview-overlay) button:enabled:active,
      button.hmb-seedance-gallery-icon:enabled:active{outline:2px solid #89d5ff;outline-offset:-3px}
      /* HMB_SHOT_PROGRESS_BEGIN */
      .hmb-seedance-shot[data-bound-shot="true"] [data-hmb-native-actions] div:is(.bg-green-600,.bg-blue-600):has(>span.leading-none){display:none!important}
      .hmb-seedance-shot__progress{flex:none;color:#e2e8f0;font-weight:750;font-size:12px}
      .hmb-seedance-shot__progress:empty{display:none}
      .hmb-seedance-shot[data-locked-shot="false"] .hmb-seedance-shot__progress{color:#86efac}
      .hmb-seedance-shot[data-locked-shot="true"]{border-color:#686868;box-shadow:inset 0 1px 0 #ffffff09,0 8px 24px #0004}
      .hmb-seedance-shot[data-locked-shot="true"]::before{content:"";position:absolute;inset:0;border-radius:inherit;background:inherit;background-color:#0a0b0f;filter:grayscale(1);pointer-events:none}
      .hmb-seedance-shot[data-locked-shot="true"] .hmb-seedance-shot__row{position:relative}
      .hmb-seedance-shot :is(button:disabled,[role="button"][aria-disabled="true"],button[inert]):not([aria-busy="true"],[data-hmb-seedance-final-stop]){filter:grayscale(1)!important;cursor:not-allowed}
      .hmb-seedance-shot[data-locked-shot="true"] :is(.hmb-seedance-shot__select,.hmb-seedance-shot__mark,[data-hmb-native-identity],[data-hmb-native-actions]){filter:grayscale(1)}
      .hmb-seedance-shot[data-locked-shot="true"] .hmb-seedance-shot__select{color:#e5e7eb;opacity:1}
      .react-flow__node:has(.hmb-seedance-shot[data-locked-shot="true"]) [data-parameter-name][inert]{filter:grayscale(1)}
      /* HMB_SHOT_PROGRESS_END */
      .hmb-seedance-shot :is(button,input,select,textarea):not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)){font-family:inherit}
      .hmb-seedance-preview-overlay :is(button,input,select,textarea){font-family:inherit}
      .hmb-seedance-shot{position:relative;width:100%;height:64px;overflow:hidden;box-sizing:border-box;border:1px solid rgba(var(--shot-rgb),.5);border-radius:11px;background:radial-gradient(circle at 8% -45%,rgba(var(--shot-rgb),.25),transparent 54%),linear-gradient(90deg,rgba(var(--shot-rgb),.2),rgba(14,23,38,.96) 46%,#060912);color:#e6edf7;box-shadow:inset 0 1px 0 rgba(255,255,255,.04),0 8px 24px rgba(0,0,0,.24),0 0 18px rgba(var(--shot-rgb),.18);font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;user-select:none}
      .hmb-seedance-shot *:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)){box-sizing:border-box;min-width:0}.hmb-seedance-shot__row{height:100%;display:flex;align-items:center;gap:11px;padding:8px 13px}.hmb-seedance-shot__mark{flex:0 0 35px;width:35px;height:35px;display:grid;place-items:center;border:1px solid rgba(var(--shot-rgb),.52);border-radius:8px;background:linear-gradient(145deg,rgba(var(--shot-rgb),.14),rgba(5,9,16,.86));color:var(--shot-accent);box-shadow:inset 0 1px 0 rgba(255,255,255,.06),0 0 12px rgba(var(--shot-rgb),.19);font-size:9px;font-weight:950;letter-spacing:.06em}.hmb-seedance-shot__title{flex:1 1 auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#e6edf7;font-size:14px;font-weight:850}.hmb-seedance-shot__status{flex:0 1 190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#fb7185;font-size:8px;font-weight:800;text-align:right}.hmb-seedance-shot__status:empty{display:none}.hmb-seedance-shot__select{flex:0 1 210px;width:210px;height:29px;margin-left:auto;padding:0 28px 0 10px;border:1px solid rgba(var(--shot-rgb),.52);border-radius:7px;outline:none;background:linear-gradient(180deg,rgba(255,255,255,.04),transparent),rgba(var(--shot-rgb),.16);color:var(--shot-soft);box-shadow:inset 0 1px 0 rgba(255,255,255,.045),0 0 12px rgba(var(--shot-rgb),.18);font:inherit;font-size:10px;font-weight:850;letter-spacing:.035em}.hmb-seedance-shot__select:focus{border-color:var(--shot-accent);box-shadow:0 0 0 2px rgba(var(--shot-rgb),.18)}.hmb-seedance-shot__select option{background:#0b1020;color:#e6edf7}@container(max-width:360px){.hmb-seedance-shot__status{display:none}.hmb-seedance-shot__select{flex-basis:120px;width:120px}.hmb-seedance-shot__title{font-size:12px}}
      /* Match the Prompt header while preserving the existing selector position and responsive width. */
      .hmb-seedance-shot__title{font-size:15px;font-weight:800;letter-spacing:.01em;line-height:normal}
      .hmb-seedance-shot__select{height:44px;font-size:13px;font-weight:800;line-height:normal}
      .hmb-seedance-shot__final{flex:0 0 auto;height:36px;padding:0 10px;border:1px solid rgba(var(--shot-rgb),.7);border-radius:7px;background:rgba(var(--shot-rgb),.2);color:var(--shot-soft);font-size:11px;font-weight:850;cursor:pointer;white-space:nowrap}.hmb-seedance-shot__final:hover{background:rgba(var(--shot-rgb),.34)}.hmb-seedance-shot__final:disabled{cursor:default;opacity:.55}.hmb-seedance-shot__final[hidden]{display:none}
      /* HMB_FINAL_RESOLUTION_INLINE_BEGIN */
      .hmb-seedance-shot__final-controls{display:inline-flex;flex:0 0 auto;align-items:center;gap:4px;white-space:nowrap}
      .hmb-seedance-shot__final-controls[hidden],.hmb-seedance-shot__final-quality[hidden]{display:none}
      .hmb-seedance-shot__final[data-hmb-seedance-final-target][aria-busy="true"]{opacity:1;cursor:progress;background:rgba(var(--shot-rgb),.3)}
      .hmb-seedance-shot__final[data-hmb-seedance-final-stop]{border-color:#fb7185;background:#822a42;color:#ffe1e5}
      .hmb-seedance-shot__final[data-hmb-seedance-final-stop]:hover:not(:disabled){background:#a53350}
      .hmb-seedance-shot__final-quality{height:36px;padding:0 3px;border:1px solid rgba(var(--shot-rgb),.52);border-radius:7px;color:var(--shot-soft);background:#131724;color-scheme:dark;font-size:11px;font-weight:750}
      .hmb-seedance-shot__final-quality:focus-visible,.hmb-seedance-shot__final:focus-visible{outline:2px solid var(--shot-accent);outline-offset:1px}
      .hmb-seedance-shot:has(.hmb-seedance-shot__final-controls:not([hidden])){container-type:inline-size}
      @container(max-width:460px){
        .hmb-seedance-shot__row:has(.hmb-seedance-shot__final-controls:not([hidden])){gap:4px;padding-inline:6px}
        .hmb-seedance-shot__final-controls:not([hidden])~.hmb-seedance-shot__select{flex:0 1 90px;padding-inline:3px}
      }
      /* HMB_FINAL_RESOLUTION_INLINE_END */
      /* HMB_PRODUCTION_SHOT_CODE_BEGIN */
      .hmb-seedance-shot-code-dialog{position:fixed;inset:50% auto auto 50%;margin:0;transform:translate(-50%,-50%);width:520px;max-width:calc(100vw - 28px);max-height:calc(100dvh - 28px);overflow:auto;overscroll-behavior:contain;box-sizing:border-box;border:1px solid #526487;border-radius:10px;padding:22px;background:#101827;color:#e6edf7;font:14px system-ui;color-scheme:dark}
      .hmb-seedance-shot-code-dialog::backdrop{background:#030712a0}.hmb-seedance-shot-code-dialog h2{margin:0;font-size:21px}
      .hmb-seedance-shot-code-dialog label{display:grid;gap:7px;margin-top:16px;font-weight:650}.hmb-seedance-shot-code-dialog input{box-sizing:border-box;width:100%;height:48px;padding:0 12px;border:1px solid #526487;border-radius:7px;background:#0b1220;color:inherit;font-family:inherit;font-size:18px}
      .hmb-seedance-shot-code-dialog [role=alert]{color:#fda4af}.hmb-seedance-shot-code-dialog [role=alert]:empty{display:none}
      .hmb-seedance-shot-code-dialog footer{display:flex;justify-content:flex-end;gap:7px;margin-top:14px}.hmb-seedance-shot-code-dialog button{padding:5px 11px;border:1px solid #526487;border-radius:5px;background:#1b293d;color:inherit;cursor:pointer}.hmb-seedance-shot-code-dialog button[type=submit]{background:#285479}.hmb-seedance-shot-code-dialog button:disabled{opacity:.55;cursor:wait}
      .hmb-seedance-shot-run-notice{width:420px}.hmb-seedance-shot-run-notice p{font-size:16px;line-height:1.5;margin:0}
      /* HMB_PRODUCTION_SHOT_CODE_END */
      /* HMB_PREVIEW_STATUS_BEGIN */
      .hmb-seedance-preview-overlay{--hmb-preview-heading-size:14px;position:absolute;inset:0;z-index:24;display:flex;align-items:center;justify-content:center;padding:18px;pointer-events:none;color:#f8fafc;font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif}
      .hmb-seedance-preview-overlay[data-mode="center"]{padding:0;overflow:hidden;border-radius:inherit;background:radial-gradient(circle at 50% 42%,rgba(30,41,59,.34),rgba(0,0,0,.76) 74%)}
      .hmb-seedance-preview-overlay[data-mode="center"] .hmb-seedance-preview-overlay__panel{box-sizing:border-box;width:100%;height:100%;max-width:none;justify-content:center;padding:clamp(8px,3%,18px);border-radius:inherit;overflow-wrap:anywhere}
      [data-hmb-seedance-preview-static="true"]>:not(.hmb-seedance-preview-overlay,.hmb-seedance-preview-publication),[data-hmb-seedance-preview-static="true"]>:not(.hmb-seedance-preview-overlay,.hmb-seedance-preview-publication) *{visibility:hidden!important;pointer-events:none!important}
      .hmb-seedance-preview-overlay[data-static="true"]{background:#080d17}
      .hmb-seedance-preview-overlay[data-mode="badge"]{--hmb-preview-heading-size:11px;align-items:flex-start;justify-content:flex-start;padding:10px;background:linear-gradient(180deg,rgba(0,0,0,.38),transparent 44%)}
      .hmb-seedance-preview-overlay__panel{display:flex;flex-direction:column;align-items:center;gap:7px;max-width:min(420px,88%);padding:15px 18px;border:1px solid rgba(148,163,184,.2);border-radius:12px;background:rgba(3,7,18,.8);box-shadow:0 14px 34px rgba(0,0,0,.32);backdrop-filter:blur(8px);text-align:center}
      .hmb-seedance-preview-overlay[data-mode="badge"] .hmb-seedance-preview-overlay__panel{align-items:flex-start;max-width:min(360px,78%);padding:8px 11px;gap:3px;border-radius:8px;text-align:left;background:rgba(3,7,18,.76)}
      .hmb-seedance-preview-overlay__indicator{width:22px;height:22px;border:2px solid rgba(255,255,255,.18);border-top-color:#e2e8f0;border-radius:50%}
      .hmb-seedance-preview-overlay[data-mode="badge"] .hmb-seedance-preview-overlay__indicator{width:13px;height:13px;position:absolute;margin:2px 0 0 -1px}
      .hmb-seedance-preview-overlay[data-busy="true"] .hmb-seedance-preview-overlay__indicator{animation:hmb-seedance-preview-spin .85s linear infinite}
      .hmb-seedance-preview-overlay[data-busy="false"] .hmb-seedance-preview-overlay__indicator{border-color:#f59e0b;background:#f59e0b;box-shadow:0 0 13px rgba(245,158,11,.5)}
      .hmb-seedance-preview-overlay[data-tone="error"] .hmb-seedance-preview-overlay__indicator{border-color:#fb7185;background:#fb7185;box-shadow:0 0 13px rgba(251,113,133,.5)}
      .hmb-seedance-preview-overlay__title{font-size:var(--hmb-preview-heading-size);font-weight:850;letter-spacing:.01em;line-height:1.3}
      .hmb-seedance-preview-overlay[data-mode="badge"] .hmb-seedance-preview-overlay__title{padding-left:19px}
      .hmb-seedance-preview-overlay__detail{color:#aeb9c9;font-size:11px;line-height:1.45}
      .hmb-seedance-preview-overlay[data-mode="badge"] .hmb-seedance-preview-overlay__detail{font-size:9px}
      .hmb-seedance-preview-overlay__elapsed{color:#cbd5e1;font-variant-numeric:tabular-nums;font-size:var(--hmb-preview-heading-size);font-weight:750;line-height:1.3}
      .hmb-seedance-preview-overlay__action{margin-top:5px;padding:7px 11px;border:1px solid rgba(var(--shot-rgb),.7);border-radius:7px;background:rgba(var(--shot-rgb),.2);color:var(--shot-soft);font:inherit;font-size:10px;font-weight:850;cursor:pointer;pointer-events:auto}
      .hmb-seedance-preview-overlay__action:hover{background:rgba(var(--shot-rgb),.34)}.hmb-seedance-preview-overlay__action:disabled{cursor:wait;opacity:.55}
      .hmb-seedance-preview-publication{position:absolute;top:10px;right:34px;z-index:25;display:flex;align-items:center;gap:7px;max-width:calc(100% - 52px);padding:7px 10px;border:1px solid rgba(148,163,184,.2);border-radius:8px;background:rgba(3,7,18,.84);color:#f8fafc;font:750 11px/1.3 system-ui;text-align:right;pointer-events:none}
      .hmb-seedance-preview-publication[data-busy="true"]::before{content:"";box-sizing:border-box;flex:none;width:12px;height:12px;border:2px solid rgba(255,255,255,.18);border-top-color:#e2e8f0;border-radius:50%;animation:hmb-seedance-preview-spin .85s linear infinite}
      .hmb-seedance-preview-publication[data-stage="failed"]{color:#fda4af}
      /* HMB_PREVIEW_STATUS_END */
      .react-flow__edge[${HMB_SEEDANCE_PROMPT_EDGE_ATTRIBUTE}="true"]{display:none!important}
      /* HMB_NATIVE_HEADER_SLOTS_BEGIN */
      .hmb-seedance-shot__native-identity,.hmb-seedance-shot__native-actions{display:none;min-width:0;--node-header-text:#e6edf7}
      .hmb-seedance-shot[data-hmb-native-header=active]{border:0;border-radius:0;box-shadow:none}
      .hmb-seedance-shot[data-hmb-native-header=active] .hmb-seedance-shot__mark,.hmb-seedance-shot[data-hmb-native-header=active] .hmb-seedance-shot__title{display:none}
      .hmb-seedance-shot[data-hmb-native-header=active] .hmb-seedance-shot__native-identity{display:flex;align-items:center;flex:1 1 auto}
      .hmb-seedance-shot[data-hmb-native-header=active] .hmb-seedance-shot__native-actions{display:flex;align-items:center;flex:0 0 auto}
      .hmb-seedance-shot__native-identity>div{min-width:0;max-width:100%}
      /* HMB_NATIVE_HEADER_SLOTS_END */
      @keyframes hmb-seedance-preview-spin{to{transform:rotate(360deg)}}
    </style>
    <style>${HMB_GENERATOR_STYLE}</style>
    <div class="hmb-seedance-shot nodrag" data-shot-number="${number}" data-bound-shot="${Boolean(state.shot.shot_uuid)}" data-locked-shot="${hmbSeedanceShotLocked(state)}"
         style="--shot-accent:${accent};--shot-rgb:${theme.rgb};--shot-soft:${theme.soft}">
      <div class="hmb-seedance-shot__row group">
        <div class="hmb-seedance-shot__mark" aria-hidden="true">SD</div>
        <div class="hmb-seedance-shot__title">${escapeHtml(hmbSeedanceDisplayTitle(state))}</div>
        <div class="hmb-seedance-shot__native-identity" data-hmb-native-identity></div>
        <div class="hmb-seedance-shot__native-actions nodrag" data-hmb-native-actions></div>
        <span class="hmb-seedance-shot__status" role="status" aria-live="polite" aria-atomic="true"></span>
        <div class="hmb-seedance-shot__final-controls nodrag nopan" data-hmb-seedance-final-controls hidden>
          <select class="hmb-seedance-shot__final-quality nodrag nopan" data-hmb-seedance-final-resolution aria-label="출력 해상도" hidden disabled></select>
          <button type="button" class="hmb-seedance-shot__final nodrag" data-hmb-seedance-finalize-draft hidden disabled title="${HMB_SEEDANCE_FINAL_HELP}">생성</button>
          <button type="button" class="hmb-seedance-shot__final nodrag" data-hmb-seedance-final-target="1080p" hidden disabled>1080p Final</button>
          <button type="button" class="hmb-seedance-shot__final nodrag" data-hmb-seedance-final-target="4k" hidden disabled>4K Final</button>
        </div>
        <span class="hmb-seedance-shot__progress" role="status" aria-live="polite">${hmbSeedanceShotProgress(state)}</span>
        <button type="button" class="nodrag nopan" data-gallery-jump aria-haspopup="dialog" hidden disabled>생성 영상</button>
        <select class="hmb-seedance-shot__mode nodrag nopan" aria-label="Generator mode" hidden><option value="shot">Binding</option><option value="only">Only</option></select>
        <select class="hmb-seedance-shot__select nodrag" aria-label="Shot" title="${hmbSeedanceShotComplete(state) ? "렌더 완료" : ""}"${hmbSeedanceShotLocked(state) ? " disabled" : ""}>${optionMarkup(state)}</select>
      </div>
    </div>
    <div class="hmb-generator-rows nodrag nopan" data-generator-head></div>`;
}

// The native footer owns its ports, tooltips and scroll hints. Only style the
// visible ghost row, leaving the host's individual hidden handles in place.
function decorateSeedanceFooter(container) {
  // The editor also mounts a measurement copy outside the live row.
  const node = container.closest?.("[data-stack-row]")?.closest?.(".react-flow__node");
  const Observer = node?.ownerDocument?.defaultView?.MutationObserver;
  if (!Observer) return () => {};
  const style = node.ownerDocument.createElement("style");
  style.textContent = `
    [data-hmb-seedance-footer]{background:#10121a;border-color:#292d39}
    [data-hmb-seedance-footer]>div:first-child{height:36px}
    [data-hmb-seedance-footer] .h-px{background:#313542}
    [data-hmb-seedance-footer] [data-hmb-footer-counts]{font-size:0;color:#a6aec0}
    [data-hmb-seedance-footer] [data-hmb-footer-counts]::after{content:attr(data-hmb-footer-counts);font:500 13px/20px "HMB Hangul UI","Malgun Gothic",system-ui,sans-serif}
    [data-hmb-seedance-footer]:hover [data-hmb-footer-counts]{color:#e3e8f3}
  `;
  const id = "hmb-seedance-footer-style";
  const doc = node.ownerDocument;
  const existing = doc.getElementById(id);
  if (!existing && node.getRootNode() === doc) {
    style.id = id;
    doc.head.append(style);
  } else if (!existing || existing.parentNode !== doc.head || existing.textContent !== style.textContent ||
             existing.disabled || node.getRootNode() !== doc) container.append(style);
  let footer;
  const clear = () => {
    footer?.removeAttribute("data-hmb-seedance-footer");
    footer?.querySelectorAll("[data-hmb-footer-counts]").forEach(label => label.removeAttribute("data-hmb-footer-counts"));
  };
  const sync = records => {
    if (footer && !node.contains(footer)) {
      clear();
      footer = null;
    }
    if (!footer) {
      if (records && !records.some(record => Array.from(record.addedNodes).some(
        el => el.matches?.("[data-node-footer]") || el.querySelector?.("[data-node-footer]"),
      ))) return;
      footer = node.querySelector("[data-node-footer]");
      if (!footer) return;
      footer.setAttribute("data-hmb-seedance-footer", "");
    } else if (!records.some(record => footer.contains(record.target))) return;
    for (const label of footer.querySelectorAll("label > span.truncate")) {
      if (label.closest("[data-handle-param]")) continue;
      const counts = /^Collapsed \((\d+)\) \| Hidden & Connected \((\d+)\)(.*)$/.exec(label.textContent);
      if (counts) label.setAttribute("data-hmb-footer-counts", "접힘 " + counts[1] + " · 숨은 연결 " + counts[2] + counts[3]);
      else label.removeAttribute("data-hmb-footer-counts");
    }
  };
  const observer = new Observer(sync);
  observer.observe(node, {subtree:true, childList:true, characterData:true});
  sync();
  return () => { observer.disconnect(); clear(); if (style.parentNode === container) style.remove(); };
}

function compactHost(container, rowCount = 0) {
  if (!container?.style) return;
  const height = (64 + HMB_GENERATOR_ROW_HEIGHT * rowCount) + "px";
  for (const [name, value] of [
    ["height", height], ["min-height", height], ["max-height", height],
    ["flex", "0 0 " + height], ["flex-basis", height], ["overflow", "hidden"],
    ["box-sizing", "border-box"],
  ]) {
    if (container.style.getPropertyValue?.(name) !== value
      || container.style.getPropertyPriority?.(name) !== "important") {
      container.style.setProperty(name, value, "important");
    }
  }
  if (container.classList?.contains?.("nopan")) container.classList.remove("nopan");
  // The integrated header owns dragging while its portal is active.
  if (!container.__hmbUnifiedNativeHeader?.active && !container.classList?.contains?.("nodrag")) {
    container.classList?.add("nodrag");
  }
}

function hmbSeedanceNodeRoot(container) {
  // Editor parameter wrappers are not a stable, fixed-depth API.
  if (typeof container?.closest === "function") {
    return container.closest('.react-flow__node,[data-testid="node"]');
  }
  let current = container?.parentElement || null;
  for (; current; current = current.parentElement) {
    const className = String(current.className || "").toLowerCase();
    const testId = String(current.getAttribute?.("data-testid") || "").toLowerCase();
    if (className.split(/\s+/).includes("react-flow__node") || testId === "node") return current;
    if (className.includes("react-flow__pane") || className.includes("react-flow__viewport")) return null;
  }
  return null;
}

export function hmbSeedanceRemotePromptEdgeMatches(element, value) {
  const route = hmbSeedanceRemotePromptRoute(value);
  if (!route.connected || !element?.getAttribute) return false;
  const edgeId = String(element.getAttribute("data-id") || "");
  const ariaLabel = String(element.getAttribute("aria-label") || "");
  const sourceAliases = [route.source_node_name, route.previous_source_node_name]
    .filter(Boolean);
  const targetAliases = [route.target_node_name, route.previous_target_node_name]
    .filter(Boolean);
  const idMatches = sourceAliases.some((sourceNodeName) => (
    targetAliases.some((targetNodeName) => {
      const exactPrefix = `${sourceNodeName}-${route.source_parameter}-`
        + `${targetNodeName}-${route.target_parameter}-`;
      // Native Editor uses temp- while its retained connection is settling.
      // Match both public endpoints and handles; never hide arbitrary wires.
      return edgeId.startsWith(exactPrefix) || edgeId.startsWith(`temp-${exactPrefix}`)
        || edgeId === `xy-edge__${sourceNodeName}${route.source_parameter}-${targetNodeName}${route.target_parameter}`;
    })
  ));
  const labelMatches = sourceAliases.some((sourceNodeName) => (
    targetAliases.some((targetNodeName) => (
      ariaLabel === `Edge from ${sourceNodeName} to ${targetNodeName}`
    ))
  ));
  // During Reset Node, React Flow can retain temporary endpoint names in the
  // edge id while its aria label already uses final names. The two proven
  // aliases for each endpoint may therefore match independently, but both
  // public handles and every accepted endpoint remain exact.
  return idMatches && labelMatches;
}

function hmbSeedancePromptEdgeRegistry() {
  const root = typeof globalThis !== "undefined" ? globalThis : null;
  if (!root) return null;
  if (!(root[HMB_SEEDANCE_PROMPT_EDGE_REGISTRY_KEY] instanceof WeakMap)) {
    root[HMB_SEEDANCE_PROMPT_EDGE_REGISTRY_KEY] = new WeakMap();
  }
  return root[HMB_SEEDANCE_PROMPT_EDGE_REGISTRY_KEY];
}

function hmbSeedanceEdgeLayer(container) {
  const nodeRoot = hmbSeedanceNodeRoot(container);
  // The viewport survives a late/replaced edge layer during cold workflow
  // hydration. Watching only the first .react-flow__edges misses that change.
  const viewport = nodeRoot?.closest?.(".react-flow__viewport");
  if (viewport) return viewport;
  let current = nodeRoot?.parentElement || null;
  for (let depth = 0; current && depth < 16; depth += 1, current = current.parentElement) {
    const layer = current.querySelector?.(".react-flow__edges");
    if (layer) return layer;
  }
  return null;
}

function hmbSeedanceScanPromptEdges(controller) {
  if (!controller?.layer) return;
  const routes = Array.from(controller.entries.values()).filter((route) => route.connected);
  const nextMarked = new Set();
  const edges = controller.layer.querySelectorAll?.(
    ".react-flow__edge[data-id][aria-label]",
  ) || [];
  for (const edge of edges) {
    if (!routes.some((route) => hmbSeedanceRemotePromptEdgeMatches(edge, route))) continue;
    if (edge.getAttribute?.(HMB_SEEDANCE_PROMPT_EDGE_ATTRIBUTE) !== "true") {
      edge.setAttribute?.(HMB_SEEDANCE_PROMPT_EDGE_ATTRIBUTE, "true");
    }
    nextMarked.add(edge);
  }
  for (const edge of controller.markedEdges) {
    if (!nextMarked.has(edge)) edge?.removeAttribute?.(HMB_SEEDANCE_PROMPT_EDGE_ATTRIBUTE);
  }
  controller.markedEdges = nextMarked;
}

function hmbSeedanceSchedulePromptEdgeScan(controller) {
  if (!controller || controller.scheduled !== null) return;
  const run = () => {
    controller.scheduled = null;
    hmbSeedanceScanPromptEdges(controller);
  };
  if (typeof requestAnimationFrame === "function") {
    controller.scheduled = { type: "frame", id: requestAnimationFrame(run) };
  } else if (typeof setTimeout === "function") {
    controller.scheduled = { type: "timeout", id: setTimeout(run, 0) };
  } else {
    run();
  }
}

function hmbSeedanceCancelPromptEdgeScan(controller) {
  const scheduled = controller?.scheduled;
  if (!scheduled) return;
  if (scheduled.type === "frame" && typeof cancelAnimationFrame === "function") {
    cancelAnimationFrame(scheduled.id);
  } else if (scheduled.type === "timeout" && typeof clearTimeout === "function") {
    clearTimeout(scheduled.id);
  }
  controller.scheduled = null;
}

function hmbSeedanceUnregisterRemotePromptEdge(container) {
  const layer = container?.__hmbSeedancePromptEdgeLayer;
  if (!layer) return false;
  const registry = hmbSeedancePromptEdgeRegistry();
  const controller = registry?.get(layer);
  delete container.__hmbSeedancePromptEdgeLayer;
  if (!controller) return false;
  controller.entries.delete(container);
  if (controller.entries.size) {
    hmbSeedanceSchedulePromptEdgeScan(controller);
    return true;
  }
  controller.observer?.disconnect?.();
  hmbSeedanceCancelPromptEdgeScan(controller);
  for (const edge of controller.markedEdges) {
    edge?.removeAttribute?.(HMB_SEEDANCE_PROMPT_EDGE_ATTRIBUTE);
  }
  controller.markedEdges.clear();
  registry.delete(layer);
  return true;
}

function hmbSeedanceSyncRemotePromptEdge(container, state) {
  const route = hmbSeedanceRemotePromptRoute(state);
  const layer = route.connected ? hmbSeedanceEdgeLayer(container) : null;
  if (container?.__hmbSeedancePromptEdgeLayer !== layer) {
    hmbSeedanceUnregisterRemotePromptEdge(container);
  }
  if (!container || !layer || !route.connected) return false;
  const registry = hmbSeedancePromptEdgeRegistry();
  if (!registry) return false;
  let controller = registry.get(layer);
  if (!controller) {
    controller = {
      layer,
      entries: new Map(),
      markedEdges: new Set(),
      observer: null,
      scheduled: null,
    };
    if (typeof MutationObserver === "function") {
      controller.observer = new MutationObserver((records) => {
        const relevant = records.some((record) => {
          if (record.type === "attributes") return record.target?.matches?.(".react-flow__edge");
          if (record.target?.closest?.(".react-flow__edges")) return true;
          return [...Array.from(record.addedNodes || []), ...Array.from(record.removedNodes || [])]
            .some((node) => node.matches?.(".react-flow__edges") || node.querySelector?.(".react-flow__edges"));
        });
        // MutationObserver runs before paint. Deferring another rAF can expose
        // one frame of the managed cable when the Editor replaces its layer.
        if (relevant) hmbSeedanceScanPromptEdges(controller);
      });
      // Five generators share this one viewport observer. Reset Node may
      // rename the retained edge in place, so watch only the two host-owned
      // endpoint attributes. Our own hiding marker is intentionally outside
      // this filter and therefore cannot retrigger the observer.
      controller.observer.observe(layer, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ["data-id", "aria-label"],
      });
    }
    registry.set(layer, controller);
  }
  const previousRoute = controller.entries.get(container);
  const routeUnchanged = Boolean(
    previousRoute
    && previousRoute.connected === route.connected
    && previousRoute.source_node_name === route.source_node_name
    && previousRoute.previous_source_node_name === route.previous_source_node_name
    && previousRoute.target_node_name === route.target_node_name
    && previousRoute.previous_target_node_name === route.previous_target_node_name
    && previousRoute.source_parameter === route.source_parameter
    && previousRoute.target_parameter === route.target_parameter
  );
  controller.entries.set(container, route);
  container.__hmbSeedancePromptEdgeLayer = layer;
  if (!routeUnchanged) hmbSeedanceScanPromptEdges(controller);
  return true;
}

export function hmbSeedanceCleanupRemotePromptEdge(container) {
  return hmbSeedanceUnregisterRemotePromptEdge(container);
}

function hmbSeedanceCommandRegistry() {
  const root = typeof globalThis !== "undefined" ? globalThis : null;
  if (!root) return null;
  if (!(root[HMB_SEEDANCE_COMMAND_REGISTRY_KEY] instanceof WeakMap)) {
    root[HMB_SEEDANCE_COMMAND_REGISTRY_KEY] = new WeakMap();
  }
  return root[HMB_SEEDANCE_COMMAND_REGISTRY_KEY];
}

function hmbSeedanceCommandValue(props) {
  const candidate = props?.value ?? props?.parameterValue ?? props?.defaultValue;
  return candidate && typeof candidate === "object" && !Array.isArray(candidate)
    ? candidate : {};
}

function hmbSeedanceCommandProps(props) {
  const value = hmbSeedanceCommandValue(props);
  return value.schema === HMB_SEEDANCE_COMMAND_SCHEMA
    && Number(value.version) === HMB_SEEDANCE_COMMAND_VERSION;
}

function hmbSeedanceCommandContainer(container) {
  let current = container || null;
  for (let depth = 0; current && depth < 8; depth += 1, current = current.parentElement) {
    if (
      current.getAttribute?.("data-parameter-name")
      === "HMB_SEEDANCE_REFRESH_COMMAND"
    ) return true;
  }
  return false;
}

function hmbSeedanceBrokerContainer(container) {
  let current = container || null;
  for (let depth = 0; current && depth < 8; depth += 1, current = current.parentElement) {
    if (current.getAttribute?.("data-parameter-name") === HMB_SEEDANCE_BROKER_PARAMETER) return true;
  }
  return false;
}

export function hmbSeedanceNormalizeBrokerUrl(raw) {
  const authored = String(raw ?? "");
  const value = authored.trim();
  if (/[\x00-\x1f\x7f]/.test(authored)) {
    return { ok: false, value: "", error: "제어 문자가 없는 HTTPS 브로커 주소를 입력하세요." };
  }
  if (!value) return { ok: true, value: "", error: "" };
  if (value.length > 2048) {
    return { ok: false, value: "", error: "브로커 주소가 너무 깁니다." };
  }
  // Validate the authored path before URL canonicalization can silently remove
  // dot segments, backslashes or duplicate separators. The desktop backend owns
  // the shared persistent setting; this widget never stores an independent URL.
  const literal = /^https:\/\/([^/?#]+)(\/[^?#]*)?$/i.exec(value);
  const rawPath = literal?.[2] || "";
  const segments = rawPath.replace(/\/$/, "").split("/").slice(1);
  const invalid = () => ({
    ok: false,
    value: "",
    error: "HTTPS 서버 주소와 선택 경로만 허용합니다. 계정·쿼리·인코딩·중복 또는 상위 경로는 제외하세요.",
  });
  if (!literal || /[\s\\%]/.test(value)
    || /[^\x21-\x7e]/.test(value) || literal[1].includes("@")
    || rawPath.includes("//")
    || segments.some((segment) => !/^[A-Za-z0-9._~-]+$/.test(segment)
      || segment === "." || segment === "..")) return invalid();
  let parsed;
  try { parsed = new URL(value); } catch {
    return { ok: false, value: "", error: "올바른 HTTPS 브로커 주소를 입력하세요." };
  }
  if (
    parsed.protocol !== "https:"
    || !parsed.hostname
    || parsed.port === "0"
    || literal[1].endsWith(":")
    || parsed.username
    || parsed.password
    || value.includes("?")
    || value.includes("#")
  ) {
    return invalid();
  }
  if (!parsed.hostname.startsWith("[")) {
    const host = parsed.hostname.toLowerCase();
    const rawHost = literal[1].split(":")[0].toLowerCase();
    const labels = host.split(".");
    if (rawHost !== host
      || !/^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$/.test(host)
      || labels.some((part) => !part || part.length > 63 || part.startsWith("-") || part.endsWith("-"))
      || (!/^\d{1,3}(?:\.\d{1,3}){3}$/.test(host) && /^(?:\d+|0x[0-9a-f]+)$/.test(labels.at(-1)))) {
      return invalid();
    }
  }
  return { ok: true, value: `${parsed.origin}${rawPath.replace(/\/$/, "")}`, error: "" };
}

const HMB_SEEDANCE_POPUP_HEADER_STYLE = `
  .hmb-seedance-popup-header{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:10px}
  .hmb-seedance-popup-header h2{margin:0}
  .hmb-seedance-popup-header>button{width:30px;height:30px;padding:0;border:1px solid #52617a;border-radius:7px;background:#182338;color:#e7edf7;font:18px/1 system-ui;cursor:pointer}
  .hmb-seedance-popup-header>button:disabled{opacity:.55;cursor:wait}
`;

function hmbSeedanceInstallBrokerStyles(ownerDocument) {
  if (!ownerDocument?.head || ownerDocument.getElementById?.("hmb-seedance-broker-settings-style")) return;
  const style = ownerDocument.createElement("style");
  style.id = "hmb-seedance-broker-settings-style";
  style.textContent = `
    .hmb-seedance-broker-icon,.hmb-seedance-gallery-icon{position:absolute;right:8px;top:50%;transform:translateY(-50%);z-index:2;width:29px;height:29px;padding:0;display:grid;place-items:center;border:1px solid #64748b;border-radius:7px;background:#151c2b;color:#dbeafe;font:18px system-ui;line-height:1;cursor:pointer}
    .hmb-seedance-gallery-icon{right:46px}.hmb-seedance-gallery-icon:disabled{opacity:.55;cursor:wait}
    .hmb-seedance-broker-icon:hover,.hmb-seedance-broker-icon:focus-visible,.hmb-seedance-gallery-icon:hover,.hmb-seedance-gallery-icon:focus-visible{border-color:#f472b6;color:#fff;outline:2px solid transparent;box-shadow:0 0 0 2px rgba(244,114,182,.25)}
    .hmb-seedance-broker-backdrop{position:fixed;inset:0;z-index:2147483000;display:flex;align-items:center;justify-content:center;padding:20px;background:rgba(1,5,14,.78);font-family:Inter,"Noto Sans KR",system-ui,sans-serif;color:#e7edf7}
    .hmb-seedance-broker-dialog{width:min(520px,100%);padding:20px;border:1px solid #9b4d7d;border-radius:13px;background:#0b1120;box-shadow:0 20px 50px rgba(0,0,0,.55)}
    .hmb-seedance-broker-dialog h2{margin:0 0 12px;font-size:18px}.hmb-seedance-broker-dialog p{margin:0 0 16px;color:#b5c2d5;font-size:12px;line-height:1.55}
    .hmb-seedance-broker-dialog label{display:block;margin-bottom:7px;font-size:12px;font-weight:700}.hmb-seedance-broker-dialog input{box-sizing:border-box;width:100%;height:40px;padding:8px 11px;border:1px solid #61708c;border-radius:7px;outline:none;background:#060b16;color:#f8fafc;font:13px system-ui}
    .hmb-seedance-broker-dialog input:focus{border-color:#f472b6;box-shadow:0 0 0 2px rgba(244,114,182,.2)}.hmb-seedance-broker-error{min-height:18px;margin:8px 0;color:#fb7185;font-size:12px}
    .hmb-seedance-broker-actions{display:flex;justify-content:flex-end;gap:9px}.hmb-seedance-broker-actions button{min-width:78px;padding:8px 12px;border:1px solid #52617a;border-radius:7px;background:#182338;color:#e7edf7;font:12px system-ui;cursor:pointer}
    .hmb-seedance-broker-actions button[data-broker-save]{border-color:#f472b6;background:#9d326d;color:#fff}.hmb-seedance-broker-actions button:disabled{opacity:.55;cursor:wait}
    ${HMB_SEEDANCE_POPUP_HEADER_STYLE}
  `;
  ownerDocument.head.appendChild(style);
}

function hmbSeedanceBrokerSettingsWidget(container, props) {
  if (!container) return { cleanup() {}, update() {} };
  const existing = container.__hmbSeedanceBrokerInstance;
  if (existing && typeof existing.update === "function") {
    existing.update(props);
    return existing;
  }
  hmbSeedanceMakeCommandContainerInert(container);
  let latestProps = props || {};
  let nodeRoot = null;
  let modelRow = null;
  let button = null;
  let galleryButton = null;
  let modelStyle = null;
  let observer = null;
  let observedRoot = null;
  let syncQueued = false;
  let closeDialog = null;
  let syncDialogDisabled = null;
  let disposed = false;

  const detachButton = () => {
    if (button) button.remove();
    if (galleryButton) galleryButton.remove();
    if (modelRow?.style && modelStyle) {
      for (const [property, value, priority] of modelStyle) {
        if (value) modelRow.style.setProperty(property, value, priority);
        else modelRow.style.removeProperty(property);
      }
    }
    modelRow = null;
    modelStyle = null;
    button = null;
    galleryButton = null;
  };

  const openDialog = () => {
    const ownerDocument = container.ownerDocument;
    if (!ownerDocument?.body) return;
    hmbSeedanceInstallBrokerStyles(ownerDocument);
    HMB_SEEDANCE_BROKER_DIALOGS.get(ownerDocument)?.();
    const backdrop = ownerDocument.createElement("div");
    backdrop.className = "hmb-seedance-broker-backdrop";
    backdrop.innerHTML = `
      <form class="hmb-seedance-broker-dialog" role="dialog" aria-modal="true" aria-labelledby="hmb-seedance-broker-title" aria-describedby="hmb-seedance-broker-help">
        <header class="hmb-seedance-popup-header" data-hmb-popup-header><h2 id="hmb-seedance-broker-title">FN AI Broker 주소</h2><button type="button" data-broker-close tabindex="-1" aria-label="브로커 주소 창 닫기">×</button></header>
        <p id="hmb-seedance-broker-help">HTTPS 서버 주소를 입력하세요. 모든 제네레이터에 공통 적용되며, 재시작 후에도 직접 바꾸기 전까지 유지됩니다. 비워서 저장하면 미설정 상태로 연결하지 않습니다. 저장만으로 렌더를 시작하지 않습니다.</p>
        <label for="hmb-seedance-broker-url">서버 주소</label>
        <input id="hmb-seedance-broker-url" data-broker-url type="url" inputmode="url" autocomplete="off" spellcheck="false" maxlength="2048" placeholder="https://broker.example.com:8080" value="${escapeHtml(latestProps?.value ?? latestProps?.parameterValue ?? latestProps?.defaultValue ?? "")}">
        <div class="hmb-seedance-broker-error" data-broker-error role="alert" aria-live="polite"></div>
        <div class="hmb-seedance-broker-actions"><button type="button" data-broker-cancel>취소</button><button type="submit" data-broker-save>저장</button></div>
      </form>`;
    const form = backdrop.querySelector("form");
    const input = backdrop.querySelector("[data-broker-url]");
    const error = backdrop.querySelector("[data-broker-error]");
    const save = backdrop.querySelector("[data-broker-save]");
    const cancel = backdrop.querySelector("[data-broker-cancel]");
    const headerClose = backdrop.querySelector("[data-broker-close]");
    let pending = false;
    let closed = false;
    const close = () => {
      if (closed) return;
      closed = true;
      const ownsDialog = HMB_SEEDANCE_BROKER_DIALOGS.get(ownerDocument) === close;
      backdrop.remove();
      if (ownsDialog) {
        HMB_SEEDANCE_BROKER_DIALOGS.delete(ownerDocument);
      }
      if (closeDialog === close) closeDialog = null;
      if (syncDialogDisabled === syncDisabled) syncDialogDisabled = null;
      if (!disposed && ownsDialog) button?.focus?.();
    };
    closeDialog = close;
    const syncDisabled = () => {
      if (closed || pending) return;
      const disabled = Boolean(latestProps?.disabled);
      if (disabled && (ownerDocument.activeElement === input || ownerDocument.activeElement === save)) cancel.focus();
      if (input.disabled !== disabled) input.disabled = disabled;
      if (save.disabled !== disabled) save.disabled = disabled;
    };
    syncDialogDisabled = syncDisabled;
    syncDisabled();
    HMB_SEEDANCE_BROKER_DIALOGS.set(ownerDocument, close);
    const stop = (event) => event.stopPropagation?.();
    backdrop.addEventListener("pointerdown", stop);
    input.addEventListener("blur", () => {
      if (pending) queueMicrotask(() => { if (pending && !closed) input.focus(); });
    });
    backdrop.addEventListener("keydown", (event) => {
      event.stopPropagation?.();
      if (event.key === "Escape") { event.preventDefault?.(); if (!pending) close(); }
      if (event.key === "Tab") {
        const controls = [input, cancel, save].filter((element) => !element.disabled);
        if (!controls.length) return;
        const first = controls[0];
        const last = controls[controls.length - 1];
        if (event.shiftKey && ownerDocument.activeElement === first) {
          event.preventDefault?.();
          last.focus?.();
        } else if (!event.shiftKey && ownerDocument.activeElement === last) {
          event.preventDefault?.();
          first.focus?.();
        }
      }
    });
    backdrop.addEventListener("click", (event) => {
      event.stopPropagation?.();
      if (event.target === backdrop && !pending) close();
    });
    const dismiss = () => { if (!pending) close(); };
    cancel.addEventListener("click", dismiss);
    headerClose.addEventListener("click", dismiss);
    form.addEventListener("submit", async (event) => {
      event.preventDefault?.();
      event.stopPropagation?.();
      if (pending || latestProps?.disabled) return;
      const parsed = hmbSeedanceNormalizeBrokerUrl(input.value);
      if (!parsed.ok) { error.textContent = parsed.error; input.focus?.(); return; }
      if (typeof latestProps?.onChange !== "function") {
        error.textContent = "브로커 주소 저장 기능을 사용할 수 없습니다. 노드를 다시 열어주세요.";
        return;
      }
      pending = true;
      input.readOnly = true;
      input.focus();
      save.disabled = true;
      cancel.disabled = true;
      headerClose.disabled = true;
      error.textContent = "";
      try {
        await latestProps.onChange(parsed.value);
        close();
      } catch {
        if (disposed || closed) return;
        error.textContent = "브로커 주소를 저장하지 못했습니다. 주소와 연결 상태를 확인하세요.";
        pending = false;
        input.readOnly = false;
        cancel.disabled = false;
        headerClose.disabled = false;
        syncDisabled();
        (input.disabled ? cancel : input).focus();
      }
    });
    ownerDocument.body.appendChild(backdrop);
    globalThis.__hmbStylePopupHeader?.(form.querySelector("[data-hmb-popup-header]"), form);
    (input.disabled ? cancel : input).focus();
    if (!input.disabled) input.select?.();
  };

  const syncButton = () => {
    if (disposed) return;
    nodeRoot = hmbSeedanceNodeRoot(container);
    const nextRow = nodeRoot?.querySelector?.(
      '[data-parameter-name="model_id"], [data-parameter="model_id"], .model_id',
    ) || null;
    if (!nextRow || (nextRow === modelRow && button?.isConnected && galleryButton?.isConnected)) return;
    detachButton();
    if (!nextRow || !nextRow.style) return;
    hmbSeedanceInstallBrokerStyles(container.ownerDocument);
    modelRow = nextRow;
    modelStyle = ["position", "padding-right"].map((property) => [
      property,
      modelRow.style.getPropertyValue(property),
      modelRow.style.getPropertyPriority(property),
    ]);
    const computedPadding = container.ownerDocument?.defaultView?.getComputedStyle?.(modelRow)?.paddingRight || "0px";
    modelRow.style.setProperty("position", "relative");
    modelRow.style.setProperty("padding-right", `calc(${computedPadding} + 76px)`);
    button = container.ownerDocument.createElement("button");
    button.type = "button";
    button.className = "hmb-seedance-broker-icon nodrag";
    button.textContent = "⚙";
    button.setAttribute("aria-label", "FN AI Broker 서버 주소 설정");
    button.setAttribute("aria-haspopup", "dialog");
    button.title = "FN AI Broker 서버 주소 설정";
    button.addEventListener("pointerdown", (event) => event.stopPropagation?.());
    button.addEventListener("click", (event) => {
      event.preventDefault?.();
      event.stopPropagation?.();
      openDialog();
    });
    modelRow.appendChild(button);
    galleryButton = container.ownerDocument.createElement("button");
    galleryButton.type = "button";
    galleryButton.className = "hmb-seedance-gallery-icon nodrag";
    galleryButton.textContent = "▦";
    galleryButton.setAttribute("aria-label", "내 영상 / 리뷰 웹 갤러리");
    galleryButton.title = "내 영상 / 리뷰 웹 갤러리";
    galleryButton.addEventListener("pointerdown", (event) => event.stopPropagation?.());
    galleryButton.addEventListener("click", async (event) => {
      event.preventDefault?.();
      event.stopPropagation?.();
      const clicked = galleryButton;
      if (disposed || clicked.disabled) return;
      const bridge = hmbSeedanceRefreshCommandBridge(container);
      if (!bridge || typeof bridge.dispatch !== "function") {
        clicked.title = "갤러리 연결 기능을 사용할 수 없습니다. 노드를 다시 열어주세요.";
        return;
      }
      clicked.disabled = true;
      try {
        // Backend resolves the validated shared server and optional prefix. Credentials,
        // URLs and Task IDs never cross the browser command boundary.
        await bridge.dispatch({ action: "open_gallery", action_id: `gallery-${Date.now()}-${Math.random().toString(16).slice(2)}`,
          issued_at_ms: Date.now() });
      } catch {
        if (!disposed && clicked.isConnected) clicked.title = "웹 갤러리를 열지 못했습니다. 연결 상태를 확인하세요.";
      } finally {
        if (!disposed && clicked.isConnected) clicked.disabled = false;
      }
    });
    modelRow.appendChild(galleryButton);
  };

  const scheduleSync = () => {
    if (disposed || syncQueued) return;
    syncQueued = true;
    Promise.resolve().then(() => { syncQueued = false; syncButton(); });
  };
  const Observer = container.ownerDocument?.defaultView?.MutationObserver
    || (typeof MutationObserver === "function" ? MutationObserver : null);
  const observeRoot = () => {
    if (!Observer || nodeRoot === observedRoot) return;
    observer?.disconnect?.();
    observedRoot = nodeRoot;
    if (!nodeRoot) return;
    observer = new Observer(() => {
      if (!modelRow?.isConnected || !button?.isConnected || !galleryButton?.isConnected) scheduleSync();
    });
    observer.observe(nodeRoot, { childList: true, subtree: true });
  };
  // Measuring model padding between native widget mounts forces the editor
  // to lay out an incomplete node. Use the existing pre-paint synchronization
  // for the first mount too, including the loader's immediate update.
  if (container.closest?.("[data-stack-row],.absolute.pointer-events-none")) {
    nodeRoot = hmbSeedanceNodeRoot(container);
    scheduleSync();
  } else syncButton();
  observeRoot();
  const cleanup = () => {
    disposed = true;
    observer?.disconnect?.();
    closeDialog?.();
    detachButton();
    hmbSeedanceRestoreCarrierLayout(container);
    if (container.__hmbSeedanceBrokerInstance === instance) delete container.__hmbSeedanceBrokerInstance;
  };
  const instance = {
    cleanup,
    update(nextProps) {
      latestProps = nextProps || {};
      syncDialogDisabled?.();
      hmbSeedanceMakeCommandContainerInert(container);
      // Keep the latest props and root, but don't measure the same row
      // early while its first button installation is already queued.
      if (syncQueued && !modelRow) nodeRoot = hmbSeedanceNodeRoot(container);
      else syncButton();
      observeRoot();
    },
  };
  container.__hmbSeedanceBrokerInstance = instance;
  return instance;
}

function hmbSeedanceMakeCommandContainerInert(container) {
  if (!container?.style) return;
  const existing = container.__hmbSeedanceCarrierLayout;
  if (existing) { existing.sync(); return; }
  const documentRef = container.ownerDocument;
  if (documentRef?.head && !documentRef.getElementById("hmb-seedance-carrier-layout-style")) {
    const style = documentRef.createElement("style");
    style.id = "hmb-seedance-carrier-layout-style";
    style.textContent = `
      /* The host treats a zero-height measurement as an unknown 40px row.
         Measure only the invisible copies at 1px. Live transports stay at 0. */
      .absolute.pointer-events-none > div:has(> [data-parameter-name][data-hmb-seedance-hidden-carrier="true"]){min-height:1px!important}
      [data-hmb-seedance-hidden-carrier="true"]{height:0!important;min-height:0!important;max-height:0!important;flex:0 0 0!important;margin:0!important;padding:0!important;border:0!important;overflow:hidden!important;opacity:0!important;pointer-events:none!important}
      [data-hmb-seedance-carrier-slot="true"]{position:absolute!important;height:0!important;min-height:0!important;max-height:0!important;flex:0 0 0!important;margin:0!important;padding:0!important;border:0!important;overflow:hidden!important;opacity:0!important;pointer-events:none!important}
    `;
    documentRef.head.appendChild(style);
  }
  const snapshots = new Map();
  let observer = null;
  let observedRoot = null;
  let syncQueued = false;
  let disposed = false;
  const restore = (element, attributes) => {
    for (const [name, value] of attributes) {
      if (value === null) element.removeAttribute?.(name);
      else element.setAttribute?.(name, value);
    }
  };
  const sync = () => {
    if (disposed) return;
    const nodeRoot = hmbSeedanceNodeRoot(container);
    let parameterRow = null;
    for (let current = container, depth = 0; current && current !== nodeRoot && depth < 8; current = current.parentElement, depth += 1) {
      const name = current.getAttribute?.("data-parameter-name");
      if (name === HMB_SEEDANCE_BROKER_PARAMETER || name === "HMB_SEEDANCE_REFRESH_COMMAND" || name === "HMB_SEEDANCE_PREFLIGHT") {
        parameterRow = current;
        break;
      }
    }
    const targets = new Map([[container, "data-hmb-seedance-hidden-carrier"]]);
    if (parameterRow) {
      targets.set(parameterRow, "data-hmb-seedance-hidden-carrier");
      const parameterName = parameterRow.getAttribute("data-parameter-name");
      // Griptape allocates its own 40px slot outside the widget. Collapse only
      // this dedicated slot, leaving the mounted command/settings transport
      // and the shared parameter stack intact.
      for (let current = parameterRow.parentElement, depth = 0; current && current !== nodeRoot && depth < 8; current = current.parentElement, depth += 1) {
        const parameters = Array.from(current.querySelectorAll?.("[data-parameter-name]") || []);
        if (parameters.some((element) => element.getAttribute("data-parameter-name") !== parameterName)) break;
        if (current.classList?.contains("flex-shrink-0")
          && current.classList.contains("overflow-hidden")
          && current.parentElement?.classList?.contains("flex-col")) {
          targets.set(current, "data-hmb-seedance-carrier-slot");
          break;
        }
      }
    }
    for (const [element, attributes] of snapshots) {
      if (!targets.has(element)) { restore(element, attributes); snapshots.delete(element); }
    }
    for (const [element, marker] of targets) {
      if (!snapshots.has(element)) {
        snapshots.set(element, [marker, "aria-hidden"].map((name) => [name, element.getAttribute?.(name) ?? null]));
      }
      if (element.getAttribute?.(marker) !== "true") element.setAttribute?.(marker, "true");
      if (element.getAttribute?.("aria-hidden") !== "true") element.setAttribute?.("aria-hidden", "true");
    }
    if (nodeRoot !== observedRoot) {
      observer?.disconnect?.();
      observedRoot = nodeRoot;
      const Observer = documentRef?.defaultView?.MutationObserver;
      if (nodeRoot && Observer) {
        observer = new Observer((records) => {
          const moved = records.some((record) => [...record.addedNodes, ...record.removedNodes].some(
            (element) => element === container || element.contains?.(container),
          ));
          if (!moved || syncQueued || disposed) return;
          syncQueued = true;
          Promise.resolve().then(() => { syncQueued = false; sync(); });
        });
        observer.observe(nodeRoot, { childList: true, subtree: true });
      }
    }
  };
  container.__hmbSeedanceCarrierLayout = {
    sync,
    cleanup() {
      disposed = true;
      observer?.disconnect?.();
      for (const [element, attributes] of snapshots) restore(element, attributes);
      snapshots.clear();
    },
  };
  sync();
}

function hmbSeedanceRestoreCarrierLayout(container) {
  container?.__hmbSeedanceCarrierLayout?.cleanup();
  if (container) delete container.__hmbSeedanceCarrierLayout;
}

function hmbSeedanceCommandBridgeWidget(container, props) {
  if (!container) return { cleanup() {}, update() {} };
  container.__hmbSeedanceCommandBridgeCleanup?.();
  hmbSeedanceMakeCommandContainerInert(container);
  let latestProps = props || {};
  let registeredRoot = null;
  const token = `hmb-seedance-command-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  const registry = hmbSeedanceCommandRegistry();
  const register = () => {
    if (registeredRoot && registry?.get(registeredRoot)?.token === token) {
      registry.delete(registeredRoot);
    }
    registeredRoot = hmbSeedanceNodeRoot(container);
    if (!registeredRoot || !registry) return;
    registry.set(registeredRoot, {
      token,
      dispatch(rawCommand) {
        if (typeof latestProps?.onChange !== "function") {
          throw new Error("Seedance refresh command transport is unavailable.");
        }
        const source = rawCommand && typeof rawCommand === "object" ? rawCommand : {};
        const action = text(source.action, 48).toLowerCase();
        const actionId = text(source.action_id, 128);
        if (!["refresh_existing", "open_gallery", "finalize_draft", "cancel_draft_final", "refresh_draft_final_status"].includes(action) || !actionId) {
          throw new Error("Seedance refresh command is invalid.");
        }
        const expectedDraftJobId = text(source.expected_draft_job_id, 160);
        const draftCommand = ["finalize_draft", "cancel_draft_final", "refresh_draft_final_status"].includes(action);
        // This is an identity assertion only. The host separately authorizes
        // public Shot/Only and owner-private My Box sources before any submit.
        if (draftCommand && !/^job-(?:mybox-)?[0-9a-f]{32}$/.test(expectedDraftJobId)) {
          throw new Error("Seedance Final requires the displayed completed Draft identity.");
        }
        const finalResolution = source.final_resolution === undefined ? "1080p" : source.final_resolution;
        if (action === "finalize_draft" && !HMB_SEEDANCE_FINAL_RESOLUTIONS.includes(finalResolution)) {
          throw new Error("Final 해상도를 다시 선택하세요.");
        }
        return latestProps.onChange({
          schema: HMB_SEEDANCE_COMMAND_SCHEMA,
          version: HMB_SEEDANCE_COMMAND_VERSION,
          action,
          action_id: actionId,
          issued_at_ms: Math.max(0, Math.floor(Number(source.issued_at_ms || Date.now()))),
          // Equality assertion only: the host chooses its current stored source.
          ...(draftCommand ? { expected_draft_job_id: expectedDraftJobId } : {}),
          ...(action === "finalize_draft" ? { final_resolution: finalResolution } : {}),
        });
      },
    });
  };
  register();
  const cleanup = () => {
    if (registeredRoot && registry?.get(registeredRoot)?.token === token) {
      registry.delete(registeredRoot);
    }
    registeredRoot = null;
    hmbSeedanceRestoreCarrierLayout(container);
    if (container.__hmbSeedanceCommandBridgeCleanup === cleanup) {
      delete container.__hmbSeedanceCommandBridgeCleanup;
    }
  };
  container.__hmbSeedanceCommandBridgeCleanup = cleanup;
  return {
    cleanup,
    update(nextProps) {
      latestProps = nextProps || {};
      hmbSeedanceMakeCommandContainerInert(container);
      register();
    },
  };
}

function hmbSeedanceRefreshCommandBridge(container) {
  const root = hmbSeedanceNodeRoot(container);
  return root ? hmbSeedanceCommandRegistry()?.get(root) || null : null;
}

let draftStatusRequestSequence = 0;

export function hmbSeedanceWatchDraftStatus(container) {
  const documentRef = container.ownerDocument;
  const win = documentRef?.defaultView;
  const minDelay = 30_000;
  const maxDelay = 180_000;
  let timer;
  let delay = minDelay;
  let scope = "";
  let projection = "";
  let readAt = null;
  let latestState;
  let inView = typeof win?.IntersectionObserver !== "function";
  let wasVisible = false;
  let restartOnRead = false;
  let disposed = false;

  const clear = () => {
    if (timer !== undefined) clearTimeout(timer);
    timer = undefined;
  };
  const visible = () => inView && !documentRef?.hidden && container.isConnected !== false
    && Boolean(hmbSeedanceNodeRoot(container))
    && container.checkVisibility?.({checkOpacity: true, checkVisibilityCSS: true}) !== false;
  const refreshTimer = () => {
    clear();
    if (disposed || !scope) {
      wasVisible = false;
      return;
    }
    const shown = visible();
    // Dragging across the viewport edge must not erase the previous read.
    // Anchor the next check to that read, even after repeated brief exits.
    if (shown && !wasVisible) restartOnRead = true;
    wasVisible = shown;
    if (!shown) return;
    const interval = restartOnRead ? minDelay : delay;
    const due = readAt === null ? 0 : Math.max(0, readAt + interval - Date.now());
    timer = setTimeout(read, due);
  };
  const read = () => {
    timer = undefined;
    if (disposed || !scope || !visible()) {
      wasVisible = false;
      return;
    }
    const bridge = hmbSeedanceRefreshCommandBridge(container);
    if (!bridge) {
      timer = setTimeout(read, 2_000);
      return;
    }
    delay = readAt === null || restartOnRead ? minDelay : Math.min(maxDelay, delay * 2);
    restartOnRead = false;
    readAt = Date.now();
    const jobId = latestState.draft.job_id;
    try {
      Promise.resolve(bridge.dispatch({
        action: "refresh_draft_final_status",
        action_id: `draft-status-${readAt}-${++draftStatusRequestSequence}`,
        issued_at_ms: readAt,
        expected_draft_job_id: jobId,
      })).catch(() => {});
    } catch {
      // Transport may unmount while the command is dispatched.
    }
    refreshTimer();
  };
  const observer = typeof win?.IntersectionObserver === "function" ? new win.IntersectionObserver(entries => {
    for (const entry of entries) {
      if (entry.target === container) inView = entry.isIntersecting;
    }
    refreshTimer();
  }) : null;
  const documentVisibilityChanged = () => {
    // A real tab return should read immediately, even if intersection arrives later.
    if (documentRef.hidden) readAt = null;
    refreshTimer();
  };
  observer?.observe(container);
  documentRef?.addEventListener("visibilitychange", documentVisibilityChanged);
  return {
    update(state) {
      latestState = state;
      const draft = state.draft;
      const nextScope = draft.status_watch && draft.job_id && !draft.busy ? draftScope(state) : "";
      if (!scope && !nextScope) return;
      const nextProjection = nextScope ? JSON.stringify([draft.final_state, draft.final_task_id, draft.finals_by_resolution]) : "";
      if (scope !== nextScope) {
        scope = nextScope;
        readAt = null;
        delay = minDelay;
      } else if (projection !== nextProjection) {
        delay = minDelay;
      } else if (timer !== undefined) {
        return;
      }
      projection = nextProjection;
      refreshTimer();
    },
    cleanup() {
      disposed = true;
      clear();
      observer?.disconnect();
      documentRef?.removeEventListener("visibilitychange", documentVisibilityChanged);
    },
  };
}

function classTokens(element) {
  return String(element?.className || "").split(/\s+/).filter(Boolean);
}

export function hmbSeedanceFindPreviewRegion(container) {
  const nodeRoot = hmbSeedanceNodeRoot(container);
  if (!nodeRoot) return null;
  const parameter = nodeRoot.querySelector?.('[data-parameter-name="video_url"]')
    || nodeRoot.querySelector?.(".video_url");
  if (!parameter || parameter.contains?.(container)) return null;
  const modern = parameter.querySelector?.("[data-vp-video-area]");
  if (modern) return modern;
  const video = parameter.querySelector?.("video[data-raw-video-value]")
    || parameter.querySelector?.("video");
  if (video?.parentElement && parameter.contains?.(video.parentElement)) {
    return video.parentElement;
  }
  const candidates = Array.from(parameter.querySelectorAll?.("div") || []).reverse();
  return candidates.find((candidate) => {
    const tokens = new Set(classTokens(candidate));
    return tokens.has("justify-center")
      && tokens.has("items-center")
      && tokens.has("w-full")
      && tokens.has("h-full");
  }) || null;
}

function previewVideo(region) {
  return region?.querySelector?.("video[data-raw-video-value]")
    || region?.querySelector?.("video")
    || null;
}

function videoIdentity(video) {
  return text(
    video?.getAttribute?.("data-raw-video-value")
      || video?.currentSrc
      || video?.src,
    2048,
  );
}

function sameLocalPreviewUrl(left, right) {
  try { return new URL(left).href === new URL(right).href; }
  catch { return false; }
}

export function hmbSeedanceConnectLocalPreview(container, generation, video, binding = null) {
  if (!container || container.__hmbSeedancePreviewDisposed || !video) return false;
  const local = localOriginalPreview(generation?.local_preview);
  if (!local) return false;
  const raw = video.getAttribute?.("data-raw-video-value") || "";
  const src = video.getAttribute?.("src") || "";
  const revision = boundedInteger(generation?.media_revision);
  const previousOriginal = container.__hmbSeedanceLocalOriginalPreview;
  // The display-only ParameterVideo may already receive the exact local HTTP
  // URL, while VIDEO_OUT retains the canonical file. Accept only that proved
  // pair; an unrelated HTTP source must never acquire another result's state.
  const matchingOriginal = raw === local.source || raw === local.url;
  if (matchingOriginal && sameLocalPreviewUrl(src, local.url)) {
    // An unchanged, versioned local URL still denotes the same saved bytes
    // when a restored session rebases its private media counter. Adopt that
    // counter without reloading; the actual decoder owns source readiness.
    const decoded = !video.error && Number(video.readyState) >= 3
      && sameLocalPreviewUrl(video.currentSrc, local.url);
    if (binding) {
      binding.awaitingRevision = revision;
      binding.confirmedRevision = decoded ? revision : null;
      binding.canPlay = decoded;
      binding.previewError = Boolean(video.error) || (!decoded && binding.previewError);
    }
    container.__hmbSeedancePreviewReloadKey = `${revision}\u001f${videoIdentity(video)}`;
    if (decoded && container.__hmbSeedanceConfirmedPreviewMedia?.identity === videoIdentity(video)) {
      container.__hmbSeedanceConfirmedPreviewMedia.media_revision = revision;
    }
    container.__hmbSeedanceLocalOriginalPreview = { ...local, media_revision: revision };
    return false;
  }
  // The native converter retains its last HTTP URL while resolving a new
  // artifact. Replace only that previously proved original on a newer result;
  // unrelated native HTTP sources and converted fallbacks remain untouched.
  const replacingPreviousOriginal = matchingOriginal
    && canonicalPreviewPhase(generation?.phase) === "succeeded"
    && previousOriginal && revision > previousOriginal.media_revision
    && sameLocalPreviewUrl(src, previousOriginal.url);
  if ((raw && !matchingOriginal) || (src !== local.source && !(raw === local.source && !src))) {
    if (!replacingPreviousOriginal) return false;
  }
  const key = `${revision}\u001f${local.source}\u001f${local.url}`;
  if (HMB_SEEDANCE_LOCAL_PREVIEW_LOADS.get(video) === key) return false;
  HMB_SEEDANCE_LOCAL_PREVIEW_LOADS.set(video, key);
  // Try once for this element/revision, including exceptional host failures.
  // A native remount may try again; progress echoes must never form a loop.
  const previousBinding = binding && {
    canPlay: binding.canPlay,
    previewError: binding.previewError,
    awaitingRevision: binding.awaitingRevision,
    confirmedRevision: binding.confirmedRevision,
  };
  const previousReloadKey = container.__hmbSeedancePreviewReloadKey;
  const previousFailure = container.__hmbSeedancePreviewFailure;
  if (binding) {
    binding.canPlay = false;
    binding.previewError = false;
    binding.awaitingRevision = generation.media_revision;
    binding.confirmedRevision = null;
  }
  container.__hmbSeedancePreviewReloadKey = `${generation.media_revision}\u001f${videoIdentity(video)}`;
  if (container.__hmbSeedancePreviewFailure?.key === binding?.mediaKey) {
    delete container.__hmbSeedancePreviewFailure;
  }
  // This is Griptape's local file route to the original bytes. Keep the native
  // element, controls, canonical artifact and authoring settings unchanged.
  try {
    video.setAttribute("src", local.url);
    video.load?.();
  } catch {
    if (binding) Object.assign(binding, previousBinding);
    container.__hmbSeedancePreviewReloadKey = previousReloadKey;
    container.__hmbSeedancePreviewFailure = previousFailure;
    return false;
  }
  container.__hmbSeedanceLocalOriginalPreview = { ...local, media_revision: revision };
  return true;
}

function videoMediaFormat(identity) {
  const path = text(identity, 2048).toLowerCase().split(/[?#]/, 1)[0];
  const extension = path.match(/\.([a-z0-9]{2,8})$/)?.[1] || "";
  return extension === "mov" || extension === "mp4" ? extension : "";
}

function setElementText(element, value) {
  const next = String(value || "");
  if (element && element.textContent !== next) element.textContent = next;
}

function setElementAttribute(element, name, value) {
  if (element.getAttribute?.(name) !== value) element.setAttribute?.(name, value);
}

function setElementFlag(element, property, value) {
  const next = Boolean(value);
  if (element[property] !== next) element[property] = next;
}

function setElementData(element, values) {
  for (const [key, value] of Object.entries(values)) {
    if (element.dataset[key] !== value) element.dataset[key] = value;
  }
}

function ensurePreviewRegionPosition(region) {
  if (!region?.style || region.getAttribute?.("data-hmb-seedance-preview-positioned") === "true") {
    return;
  }
  const inline = region.style.getPropertyValue?.("position") || region.style.position || "";
  region.setAttribute?.("data-hmb-seedance-preview-prior-position", inline);
  region.setAttribute?.("data-hmb-seedance-preview-positioned", "true");
  if (!inline) region.style.setProperty?.("position", "relative");
}

function restorePreviewRegionPosition(region) {
  if (!region?.style || region.getAttribute?.("data-hmb-seedance-preview-positioned") !== "true") {
    return;
  }
  const prior = region.getAttribute?.("data-hmb-seedance-preview-prior-position") || "";
  if (prior) region.style.setProperty?.("position", prior);
  else region.style.removeProperty?.("position");
  region.removeAttribute?.("data-hmb-seedance-preview-prior-position");
  region.removeAttribute?.("data-hmb-seedance-preview-positioned");
}

function createPreviewOverlay(region) {
  const documentRef = region?.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!documentRef?.createElement) return null;
  const overlay = documentRef.createElement("div");
  overlay.className = "hmb-seedance-preview-overlay nodrag nowheel";
  overlay.setAttribute("role", "status");
  overlay.setAttribute("aria-live", "polite");
  overlay.setAttribute("aria-atomic", "true");
  const panel = documentRef.createElement("div");
  panel.className = "hmb-seedance-preview-overlay__panel";
  const indicator = documentRef.createElement("div");
  indicator.className = "hmb-seedance-preview-overlay__indicator";
  indicator.setAttribute("aria-hidden", "true");
  const title = documentRef.createElement("div");
  title.className = "hmb-seedance-preview-overlay__title";
  const detail = documentRef.createElement("div");
  detail.className = "hmb-seedance-preview-overlay__detail";
  const elapsed = documentRef.createElement("div");
  elapsed.className = "hmb-seedance-preview-overlay__elapsed";
  const action = documentRef.createElement("button");
  action.className = "hmb-seedance-preview-overlay__action nodrag";
  action.type = "button";
  action.setAttribute("data-hmb-seedance-preview-action", "refresh_existing");
  action.textContent = "기존 작업 결과 확인";
  panel.append(indicator, title, detail, elapsed, action);
  overlay.append(panel);
  region.append(overlay);
  return overlay;
}

function syncPreviewPublication(region, publication) {
  let badge = region.querySelector?.(".hmb-seedance-preview-publication");
  if (!publication) {
    badge?.remove?.();
    return;
  }
  if (!badge) {
    const documentRef = region.ownerDocument || (typeof document !== "undefined" ? document : null);
    if (!documentRef?.createElement) return;
    badge = documentRef.createElement("div");
    badge.className = "hmb-seedance-preview-publication nodrag nowheel";
    badge.setAttribute("role", "status");
    badge.setAttribute("aria-live", "polite");
    badge.textContent = PUBLICATION_STATUS_LABELS.get(publication.stage);
    region.append(badge);
  }
  if (badge.dataset.stage === publication.stage) return;
  badge.dataset.stage = publication.stage;
  badge.dataset.busy = publication.stage === "waiting" || publication.stage === "failed" ? "false" : "true";
  setElementText(badge, PUBLICATION_STATUS_LABELS.get(publication.stage));
}

function removePreviewVideoListeners(container) {
  const binding = container?.__hmbSeedancePreviewVideoBinding;
  if (!binding) return;
  binding.video?.removeEventListener?.("canplay", binding.onCanPlay);
  binding.video?.removeEventListener?.("loadeddata", binding.onCanPlay);
  binding.video?.removeEventListener?.("emptied", binding.onEmptied);
  binding.video?.removeEventListener?.("error", binding.onError);
  delete container.__hmbSeedancePreviewVideoBinding;
}

function schedulePreviewSync(container) {
  if (!container || container.__hmbSeedancePreviewSyncScheduled) return;
  container.__hmbSeedancePreviewSyncScheduled = true;
  const run = () => {
    delete container.__hmbSeedancePreviewSyncScheduled;
    if (container.__hmbSeedancePreviewDisposed) return;
    hmbSeedanceSyncPreviewOverlay(
      container,
      hmbSeedanceShotState(container.__hmbSeedanceLatestProps || {}),
      container.__hmbSeedancePreviewOnRetrieve,
    );
  };
  if (typeof queueMicrotask === "function") queueMicrotask(run);
  else Promise.resolve().then(run);
}

function bindPreviewVideo(container, video) {
  const identity = videoIdentity(video);
  const previous = container?.__hmbSeedancePreviewVideoBinding;
  if (previous?.video === video && previous.identity === identity) return;
  removePreviewVideoListeners(container);
  if (!container || !video) return;
  const binding = {
    video,
    identity,
    canPlay: Number(video.readyState) >= 3,
    previewError: Boolean(video.error),
    mediaKey: "",
    awaitingRevision: null,
    confirmedRevision: null,
    onCanPlay: null,
    onEmptied: null,
    onError: null,
  };
  binding.onCanPlay = () => {
    const nativeSrc = video.getAttribute?.("src") || "";
    if (binding.awaitingRevision !== null && nativeSrc && video.currentSrc
        && !sameLocalPreviewUrl(video.currentSrc, nativeSrc)) return;
    binding.canPlay = true;
    binding.previewError = false;
    if (container.__hmbSeedancePreviewFailure?.key === binding.mediaKey) {
      delete container.__hmbSeedancePreviewFailure;
    }
    if (binding.awaitingRevision !== null) {
      binding.confirmedRevision = binding.awaitingRevision;
    }
    schedulePreviewSync(container);
  };
  binding.onEmptied = () => {
    binding.canPlay = false;
    // Native players reset after a decode error and may remount on each host
    // echo. That reset is not evidence that this same saved file is playable.
    binding.previewError = container.__hmbSeedancePreviewFailure?.key === binding.mediaKey;
    schedulePreviewSync(container);
  };
  binding.onError = () => {
    binding.canPlay = false;
    binding.previewError = true;
    if (binding.mediaKey) container.__hmbSeedancePreviewFailure = {
      key: binding.mediaKey, identity: binding.identity, media_revision: binding.mediaRevision,
    };
    schedulePreviewSync(container);
  };
  video.addEventListener?.("canplay", binding.onCanPlay);
  video.addEventListener?.("loadeddata", binding.onCanPlay);
  video.addEventListener?.("emptied", binding.onEmptied);
  video.addEventListener?.("error", binding.onError);
  container.__hmbSeedancePreviewVideoBinding = binding;
}

function armSameSourceRevisionReload(container, generation, identity, video, binding, previousFailure = null) {
  const confirmed = container?.__hmbSeedanceConfirmedPreviewMedia;
  const previous = confirmed?.identity === identity ? confirmed : previousFailure;
  if (
    !container
    || generation.phase !== "succeeded"
    || !previous
    || previous.identity !== identity
    || previous.media_revision === generation.media_revision
    || !binding
  ) return false;
  const key = `${generation.media_revision}\u001f${identity}`;
  if (container.__hmbSeedancePreviewFailure?.key === key) return false;
  if (container.__hmbSeedancePreviewReloadKey !== key) {
    container.__hmbSeedancePreviewReloadKey = key;
    binding.awaitingRevision = generation.media_revision;
    binding.confirmedRevision = null;
    binding.canPlay = false;
    binding.previewError = false;
    try { video?.load?.(); } catch { /* Keep the overlay; retrieval remains safe. */ }
  }
  return binding.confirmedRevision !== generation.media_revision;
}

function completedPreviewIsPlayable(container, generation, identity, playable, binding) {
  const confirmed = container?.__hmbSeedanceConfirmedPreviewMedia;
  if (generation.phase !== "succeeded") {
    if (container && identity && playable) {
      container.__hmbSeedanceConfirmedPreviewMedia = {
        identity,
        media_revision: generation.media_revision,
      };
    }
    return playable;
  }
  if (!identity || !playable) return false;
  if (!confirmed) {
    container.__hmbSeedanceConfirmedPreviewMedia = {
      identity,
      media_revision: generation.media_revision,
    };
    return true;
  }
  if (
    confirmed.identity === identity
    && confirmed.media_revision !== generation.media_revision
  ) {
    // The backend has published a new completed media revision, but React is
    // still showing the retained previous video. Keep the status overlay until
    // the native player switches source and that exact source reaches canplay.
    if (binding?.confirmedRevision !== generation.media_revision) return false;
  }
  container.__hmbSeedanceConfirmedPreviewMedia = {
    identity,
    media_revision: generation.media_revision,
  };
  return true;
}

function previewActionPending(container, generation) {
  const pending = container?.__hmbSeedancePreviewActionPending;
  if (!pending) return false;
  const changed = generation.job_id !== pending.job_id
    || generation.phase !== pending.phase
    || generation.media_revision !== pending.media_revision
    || generation.action !== "refresh_existing";
  if (changed) {
    clearTimeout(container.__hmbSeedancePreviewActionTimeout);
    delete container.__hmbSeedancePreviewActionTimeout;
    delete container.__hmbSeedancePreviewActionPending;
    delete container.__hmbSeedancePreviewActionError;
    return false;
  }
  return true;
}

function draftScope(state, action = "finalize_draft") {
  if (action === "cancel_draft_final") return JSON.stringify([action, state.draft.active_job_id]);
  return JSON.stringify([
    hmbSeedanceShotKey(state), state.shot_catalog?.publisher_instance_uuid || "",
    state.draft.job_id,
  ]);
}

// The choice is local to this Generator and this exact Draft. It is never an
// edit to the authored resolution or Draft Action parameters.
function draftFinalSelection(node, state, scope, create) {
  if (!node || !state.draft.job_id) return null;
  let shots = HMB_SEEDANCE_FINAL_SELECTIONS.get(node);
  if (!shots) {
    if (!create) return null;
    shots = new Map();
    HMB_SEEDANCE_FINAL_SELECTIONS.set(node, shots);
  }
  const key = hmbSeedanceShotKey(state);
  const current = shots.get(key);
  if (current?.scope === scope) return current;
  if (!create) return null;
  const next = { scope, resolution: state.draft.final_resolution || "1080p", used: new Set() };
  shots.set(key, next);
  return next;
}

function clearDraftRequest(container) {
  clearTimeout(container.__hmbSeedanceDraftTimeout);
  clearTimeout(container.__hmbSeedanceDraftDispatchTimeout);
  if (container.__hmbSeedanceDraftFrame !== undefined && typeof cancelAnimationFrame === "function") {
    cancelAnimationFrame(container.__hmbSeedanceDraftFrame);
  }
  delete container.__hmbSeedanceDraftTimeout;
  delete container.__hmbSeedanceDraftDispatchTimeout;
  delete container.__hmbSeedanceDraftFrame;
  delete container.__hmbSeedanceDraftPending;
}

function draftFinalTargetState(draft, resolution) {
  if (draft.finals_by_resolution) return draft.finals_by_resolution[resolution] || "unknown";
  if (["completed", "consumed"].includes(draft.final_state) && resolution && resolution !== draft.final_resolution) return "unknown";
  return draft.final_state || (draft.final_available ? "available" : "unavailable");
}

function remainingDraftFinalTargets(draft, selection) {
  if (!selection) return [];
  const scoped = draft.finals_by_resolution;
  const ended = state => state === "completed" || state === "consumed";
  if (scoped) {
    for (const resolution of HMB_SEEDANCE_FINAL_RESOLUTIONS) {
      if (ended(scoped[resolution])) {
        selection.used.add(resolution);
        selection.unresolvedReceipt = false;
      }
    }
  } else if (ended(draft.final_state)) {
    if (draft.final_resolution) {
      selection.used.add(draft.final_resolution);
      selection.knownLegacyChild = draft.final_task_id;
      if (selection.unresolvedReceipt === draft.final_task_id) selection.unresolvedReceipt = false;
    } else if (!draft.final_task_id || draft.final_task_id !== selection.knownLegacyChild) {
      selection.unresolvedReceipt = draft.final_task_id || true;
    }
  }
  if (selection.unresolvedReceipt) return [];
  if (draft.final_can_prepare !== undefined) {
    return HMB_SEEDANCE_FINAL_RESOLUTIONS.filter(resolution => draftFinalTargetAvailable(draft, resolution, selection));
  }
  return HMB_SEEDANCE_FINAL_RESOLUTIONS.filter(resolution => !selection.used.has(resolution)
    && (!scoped || scoped[resolution] === "available"));
}

function draftFinalTargetAvailable(draft, resolution, selection) {
  if (!draft.visible || !draft.job_id || draft.source_completed === false
    || draft.busy || draft.final_busy || draft.final_preparing || draft.cancel_available || !HMB_SEEDANCE_FINAL_RESOLUTIONS.includes(resolution)
    || selection?.used.has(resolution) || selection?.unresolvedReceipt) return false;
  if (draft.final_can_prepare !== undefined) {
    return draft.final_can_prepare && draft.prepare_final_resolutions.includes(resolution)
      && !["completed", "consumed", "reserved", "running", "expired", "not_draft", "source_pending"].includes(
        draftFinalTargetState(draft, resolution));
  }
  if (!draft.final_available) return false;
  if (draft.finals_by_resolution) {
    return ["available", "completed", "consumed"].includes(draft.final_state || "available")
      && Object.values(draft.finals_by_resolution).every(status => ["available", "completed", "consumed",
        "expired", "not_draft", "source_pending", "unavailable"].includes(status))
      && draft.finals_by_resolution[resolution] === "available";
  }
  return !selection?.used.size && draft.final_visible !== false && (!draft.final_state || draft.final_state === "available");
}

function draftModeCanFinalize(mode) {
  return !mode || mode === "only" || mode === "shot";
}

function draftSourceCompleted(state) {
  return state.execution_mode ? state.draft.source_completed === true : state.draft.source_completed !== false;
}

export function hmbSeedanceSyncDraftAction(container, state) {
  if (!container) return false;
  const draft = state.draft;
  const node = hmbSeedanceNodeRoot(container);
  const sourceScope = draftScope(state);
  const verifiedAvailable = !draft.final_state || draft.final_state === "available";
  const ended = ["completed", "consumed"].includes(draft.final_state);
  const reserved = ["reserved", "running"].includes(draft.final_state);
  const allowFinal = draftModeCanFinalize(state.execution_mode);
  const supportedSource = allowFinal && draft.visible && draft.job_id && draftSourceCompleted(state)
    && (!draft.busy || draft.final_busy || draft.final_preparing)
    && !container.__hmbSeedancePendingShot && !["expired", "source_pending", "not_draft"].includes(draft.final_state);
  const selection = supportedSource ? draftFinalSelection(node, state, sourceScope,
    draft.source_completed === true || draft.final_available && verifiedAvailable || ended || reserved) : null;
  const availableTargets = remainingDraftFinalTargets(draft, selection);
  const cancelling = draft.cancel_available && Boolean(draft.active_job_id);
  const action = cancelling ? "cancel_draft_final" : "finalize_draft";
  const scope = draftScope(state, action);
  const pending = container.__hmbSeedanceDraftPending;
  const rejected = Boolean(pending?.action === "finalize_draft" && draft.final_error
    && draft.final_error_action_id === pending.action_id);
  if (rejected && selection?.attempt?.action_id === pending.action_id) delete selection.attempt;
  if (pending && (
    rejected || pending.scope !== scope || pending.action !== action || pending.root !== hmbSeedanceNodeRoot(container)
    || (pending.action === "finalize_draft" && (!draftFinalTargetAvailable(draft, pending.final_resolution, selection)
      || container.__hmbSeedancePendingShot || container.__hmbSeedanceLatestProps?.disabled))
    || container.isConnected === false
  )) {
    clearDraftRequest(container);
    delete container.__hmbSeedanceDraftAttempt;
    delete container.__hmbSeedanceDraftError;
  }
  if (container.__hmbSeedanceDraftError?.scope !== scope) delete container.__hmbSeedanceDraftError;
  let group = container.querySelector?.("[data-hmb-seedance-final-controls]");
  if (!group) return false;
  const identity = JSON.stringify([sourceScope, scope]);
  // A mouse-up or delayed change from an open native picker must never
  // operate on the next Shot (or turn an old Generate click into a Stop).
  if (group.__hmbDraftIdentity && (group.__hmbDraftIdentity !== identity || group.__hmbDraftNode !== node)) {
    const replacement = group.cloneNode(true);
    group.replaceWith(replacement);
    group = replacement;
  }
  group.__hmbDraftIdentity = identity;
  group.__hmbDraftNode = node;
  const button = group.querySelector("[data-hmb-seedance-finalize-draft]");
  const quality = group.querySelector("[data-hmb-seedance-final-resolution]");
  const scopedActive = HMB_SEEDANCE_FINAL_RESOLUTIONS.find(res => ["reserved", "running"].includes(draft.finals_by_resolution?.[res]));
  // A prior resolution's completed receipt can coexist with the next one's
  // outstanding command. Only a receipt for the requested quality releases it.
  if (selection?.attempt && (draft.final_busy || (ended && !draft.finals_by_resolution && !draft.final_resolution)
    || ["reserved", "running", "completed", "consumed"]
      .includes(draftFinalTargetState(draft, selection.attempt.final_resolution)))) delete selection.attempt;
  const lockedTarget = selection?.attempt?.final_resolution || "";
  // Returning to this Shot before its acknowledgement must not resend a click.
  // The usual watchdog was detached with the prior view, so wake this view once.
  clearTimeout(container.__hmbSeedanceDraftRetryTimer);
  const remaining = !container.__hmbSeedanceDraftPending && selection?.attempt
    ? selection.attempt.retryAfter - Date.now() : 0;
  if (remaining > 0) container.__hmbSeedanceDraftRetryTimer = setTimeout(() => {
    if (!container.__hmbSeedancePreviewDisposed && container.isConnected !== false)
      hmbSeedanceSyncDraftAction(container, hmbSeedanceShotState(container.__hmbSeedanceLatestProps || {}));
  }, remaining);
  const waiting = Boolean(container.__hmbSeedanceDraftPending || remaining > 0);
  const preparingTarget = state.execution_mode && draft.final_can_prepare !== undefined && supportedSource
    && (draft.final_preparing || !cancelling && waiting && !draft.final_busy)
    ? container.__hmbSeedanceDraftPending?.final_resolution || lockedTarget || draft.final_resolution : "";
  const activeTarget = scopedActive || (draft.final_busy || reserved ? draft.final_resolution
    || (draft.final_busy && HMB_SEEDANCE_FINAL_RESOLUTIONS.includes(draft.effective_resolution) ? draft.effective_resolution : "") : "");
  // While locked, show the active job's quality as a read-only status. Once it
  // settles, the native list contains only the remaining choices for this Draft.
  const inFlight = activeTarget || lockedTarget;
  const options = inFlight ? [inFlight] : availableTargets;
  const optionKey = options.join(",");
  if (quality.dataset.options !== optionKey) {
    quality.replaceChildren(...options.map(resolution => new Option(resolution === "4k" ? "4K" : "1080p", resolution)));
    quality.dataset.options = optionKey;
  }
  const target = inFlight || (availableTargets.includes(selection?.resolution) ? selection.resolution : availableTargets[0] || "");
  if (selection && !inFlight && target) selection.resolution = target;
  const showFinal = Boolean(selection) && Boolean(options.length || reserved || draft.final_busy)
    && (ended || draft.final_can_prepare === true || draft.final_visible !== false);
  const directTargets = Boolean(state.execution_mode) && showFinal && !cancelling && !waiting
    && options.some(resolution => draftFinalTargetAvailable(draft, resolution, selection));
  const pendingTargets = draft.final_can_prepare === undefined && Boolean(state.execution_mode)
    && selection && draft.source_completed === true
    && !draft.busy && !cancelling && !waiting && !inFlight && !selection.unresolvedReceipt
    && ["checking", "unknown", "unavailable"].includes(draft.final_state)
    ? HMB_SEEDANCE_FINAL_RESOLUTIONS.filter(resolution => !selection.used.has(resolution)
      && !["completed", "consumed", "reserved", "running", "expired", "not_draft", "source_pending"].includes(
        draft.finals_by_resolution?.[resolution]))
    : [];
  const visibleTargets = preparingTarget ? [preparingTarget] : directTargets ? options : pendingTargets;
  setElementFlag(group, "hidden", !showFinal && !cancelling && !visibleTargets.length);
  setElementFlag(button, "hidden", group.hidden || !cancelling && Boolean(visibleTargets.length));
  setElementFlag(button, "disabled", button.hidden || waiting || (!cancelling && (!draftFinalTargetAvailable(draft, target, selection)
    || container.__hmbSeedanceLatestProps?.disabled)));
  button.toggleAttribute("data-hmb-seedance-final-stop", cancelling);
  setElementFlag(quality, "hidden", Boolean(state.execution_mode) || !showFinal || !options.length);
  setElementFlag(quality, "disabled", quality.hidden || waiting || cancelling || draft.busy || reserved || Boolean(scopedActive || lockedTarget)
    || (!ended && !verifiedAvailable) || container.__hmbSeedanceLatestProps?.disabled === true);
  if (quality.value !== target) quality.value = target;
  setElementAttribute(button, "aria-busy", waiting || (!cancelling && state.draft.final_busy) ? "true" : "false");
  const finalError = waiting ? "" : container.__hmbSeedanceDraftError?.message || draft.final_error;
  const title = finalError || (cancelling
    ? "로컬 Final 조회를 중지합니다. 접수된 서버 렌더는 계속될 수 있습니다."
    : !button.disabled ? HMB_SEEDANCE_FINAL_HELP : ended && !draft.finals_by_resolution && target && target !== draft.final_resolution
    ? "브로커에서 선택한 해상도의 생성 가능 여부를 확인해야 합니다." : state.draft.reason || HMB_SEEDANCE_FINAL_HELP);
  if (button.title !== title) button.title = title;
  const status = !ended && !verifiedAvailable ? draft.final_state : draftFinalTargetState(draft, target);
  const statusLabel = status === "completed" ? "생성 완료"
    : status === "consumed" ? "Final 접수됨"
    : status === "checking" ? "Final 상태 확인 중…"
    : ["reserved", "running"].includes(status) ? "Final 처리 중…"
    : status === "expired" ? "기한 만료"
    : ["not_draft", "source_pending"].includes(status) ? "생성 불가"
    : ["unknown", "unavailable"].includes(status) ? "Final 확인 필요" : "생성";
  setElementText(button, cancelling ? (waiting ? "중지 요청 중…" : "Final 중지")
    : waiting || state.draft.final_busy ? "Final 처리 중…" : statusLabel);
  for (const targetButton of group.querySelectorAll("[data-hmb-seedance-final-target]")) {
    const resolution = targetButton.dataset.hmbSeedanceFinalTarget;
    const preparing = resolution === preparingTarget;
    const available = draftFinalTargetAvailable(draft, resolution, selection);
    setElementFlag(targetButton, "hidden", !visibleTargets.includes(resolution) || (directTargets && !available && !preparing));
    setElementFlag(targetButton, "disabled", targetButton.hidden || !available || waiting || preparing || Boolean(container.__hmbSeedanceLatestProps?.disabled));
    const targetTitle = finalError
      || (preparing ? "이 Draft의 Final 생성을 준비하고 있습니다." : !available && draft.reason) || HMB_SEEDANCE_FINAL_HELP;
    if (targetButton.title !== targetTitle) targetButton.title = targetTitle;
    setElementAttribute(targetButton, "aria-busy", preparing ? "true" : "false");
    setElementText(targetButton, preparing ? "준비 중…" : resolution === "4k" ? "4K Final" : "1080p Final");
  }
  return Boolean(visibleTargets.length) || !button.hidden;
}

export function hmbSeedanceRequestDraftFinal(container, finalResolution = "1080p") {
  if (container?.__hmbGeneratorRows?.switching || !HMB_SEEDANCE_FINAL_RESOLUTIONS.includes(finalResolution)) return false;
  return requestDraftAction(container, "finalize_draft", finalResolution);
}

export function hmbSeedanceRequestDraftCancel(container) {
  return requestDraftAction(container, "cancel_draft_final");
}

function requestDraftAction(container, action, finalResolution) {
  const state = hmbSeedanceShotState(container?.__hmbSeedanceLatestProps || {});
  const root = hmbSeedanceNodeRoot(container);
  const cancelling = action === "cancel_draft_final";
  const available = (live) => cancelling
    ? live.draft.cancel_available && Boolean(live.draft.active_job_id)
    : draftModeCanFinalize(live.execution_mode) && draftSourceCompleted(live)
      && !container.__hmbSeedanceLatestProps?.disabled && !container.__hmbSeedancePendingShot
      && draftFinalTargetAvailable(live.draft, finalResolution, draftFinalSelection(root, live, draftScope(live), false));
  if (
    !container || container.__hmbSeedancePreviewDisposed || container.isConnected === false
    || !root || root.isConnected === false || !available(state) || container.__hmbSeedanceDraftPending
    || container.__hmbSeedancePreviewActionPending
  ) return false;
  const scope = draftScope(state, action);
  const update = () => refresh(container, container.__hmbSeedanceLatestProps || {});
  if (!hmbSeedanceRefreshCommandBridge(container)) {
    container.__hmbSeedanceDraftError = { scope, message: "Final 요청을 전달할 수 없습니다. 노드를 다시 연 뒤 재시도하세요." };
    update();
    return false;
  }
  // Reuse an unacknowledged action ID after a delivery timeout. A slow reply
  // must not turn another click into a second billable Final request.
  const selection = !cancelling && draftFinalSelection(root, state, scope, true);
  const attempt = cancelling ? container.__hmbSeedanceDraftAttempt : selection?.attempt;
  if (!cancelling && attempt?.retryAfter > Date.now()) return false;
  if (!cancelling && attempt?.scope === scope && attempt.dispatched && attempt.final_resolution !== finalResolution) return false;
  const pending = {
    scope, root, action, expected_draft_job_id: cancelling ? state.draft.active_job_id : state.draft.job_id,
    ...(cancelling ? {} : { final_resolution: finalResolution }),
    dispatched: attempt?.scope === scope && attempt.dispatched === true,
    action_id: attempt?.scope === scope ? attempt.action_id
      : `${cancelling ? "cancel-final" : "final"}-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`,
  };
  container.__hmbSeedanceDraftAttempt = pending;
  container.__hmbSeedanceDraftPending = pending;
  delete container.__hmbSeedanceDraftError;
  const current = () => {
    const live = hmbSeedanceShotState(container.__hmbSeedanceLatestProps || {});
    return container.__hmbSeedanceDraftPending === pending
      && !container.__hmbSeedancePreviewDisposed && container.isConnected !== false
      && root.isConnected !== false && hmbSeedanceNodeRoot(container) === root
      && draftScope(live, action) === scope && available(live);
  };
  const reject = (message) => {
    if (!current()) return;
    if (selection?.attempt?.action_id === pending.action_id) selection.attempt.retryAfter = 0;
    clearDraftRequest(container);
    container.__hmbSeedanceDraftError = { scope, message: text(message || HMB_SEEDANCE_REFRESH_DELIVERY_TIMEOUT, 240) };
    update();
  };
  container.__hmbSeedanceDraftTimeout = setTimeout(
    () => reject(HMB_SEEDANCE_REFRESH_DELIVERY_TIMEOUT), HMB_SEEDANCE_FINAL_ACTION_WATCHDOG_MS,
  );
  container.__hmbSeedanceDraftTimeout?.unref?.();
  update();
  const dispatch = () => {
    delete container.__hmbSeedanceDraftDispatchTimeout;
    if (!current()) {
      if (container.__hmbSeedanceDraftPending === pending) clearDraftRequest(container);
      return;
    }
    const bridge = hmbSeedanceRefreshCommandBridge(container);
    if (!bridge) { reject("Final 요청 전달 경로가 닫혔습니다. 노드를 다시 연 뒤 재시도하세요."); return; }
    try {
      pending.dispatched = true;
      if (selection) selection.attempt = { scope, action_id: pending.action_id, final_resolution: finalResolution,
        dispatched: true, retryAfter: Date.now() + HMB_SEEDANCE_FINAL_ACTION_WATCHDOG_MS };
      const result = bridge.dispatch({
        action, action_id: pending.action_id, issued_at_ms: Date.now(),
        expected_draft_job_id: pending.expected_draft_job_id,
        ...(cancelling ? {} : { final_resolution: pending.final_resolution }),
      });
      if (result && typeof result.then === "function") Promise.resolve(result).catch((error) => reject(error?.message || error));
    } catch (error) { reject(error?.message || error); }
  };
  const afterPaint = () => {
    delete container.__hmbSeedanceDraftFrame;
    if (current()) container.__hmbSeedanceDraftDispatchTimeout = setTimeout(dispatch, 0);
  };
  if (typeof requestAnimationFrame === "function") container.__hmbSeedanceDraftFrame = requestAnimationFrame(afterPaint);
  else afterPaint();
  return true;
}

export function hmbSeedanceRequestExistingResult(container) {
  if (container?.__hmbGeneratorRows?.switching) return false;
  const state = hmbSeedanceShotState(container?.__hmbSeedanceLatestProps || {});
  const generation = state.generation;
  if (
    !container
    || generation.action !== "refresh_existing"
    || !generation.job_id
    || state.draft.busy || container?.__hmbSeedanceDraftPending
    || previewActionPending(container, generation)
  ) return false;
  if (!hmbSeedanceRefreshCommandBridge(container)) {
    container.__hmbSeedancePreviewActionError = HMB_SEEDANCE_REFRESH_TRANSPORT_UNAVAILABLE;
    schedulePreviewSync(container);
    return false;
  }
  const pendingRequest = {
    job_id: generation.job_id,
    phase: generation.phase,
    media_revision: generation.media_revision,
    action_id: `refresh-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`,
  };
  container.__hmbSeedancePreviewActionPending = pendingRequest;
  delete container.__hmbSeedancePreviewActionError;
  clearTimeout(container.__hmbSeedancePreviewActionTimeout);
  clearTimeout(container.__hmbSeedancePreviewActionDispatchTimeout);
  delete container.__hmbSeedancePreviewActionDispatchTimeout;
  if (
    container.__hmbSeedancePreviewActionDispatchFrame !== undefined
    && typeof cancelAnimationFrame === "function"
  ) {
    cancelAnimationFrame(container.__hmbSeedancePreviewActionDispatchFrame);
  }
  delete container.__hmbSeedancePreviewActionDispatchFrame;
  const releaseRequest = (message) => {
    if (
      container.__hmbSeedancePreviewDisposed
      || container.__hmbSeedancePreviewActionPending !== pendingRequest
    ) return false;
    clearTimeout(container.__hmbSeedancePreviewActionTimeout);
    delete container.__hmbSeedancePreviewActionTimeout;
    clearTimeout(container.__hmbSeedancePreviewActionDispatchTimeout);
    delete container.__hmbSeedancePreviewActionDispatchTimeout;
    if (
      container.__hmbSeedancePreviewActionDispatchFrame !== undefined
      && typeof cancelAnimationFrame === "function"
    ) {
      cancelAnimationFrame(container.__hmbSeedancePreviewActionDispatchFrame);
    }
    delete container.__hmbSeedancePreviewActionDispatchFrame;
    delete container.__hmbSeedancePreviewActionPending;
    container.__hmbSeedancePreviewActionError = text(
      message || HMB_SEEDANCE_REFRESH_DELIVERY_TIMEOUT,
      240,
    );
    schedulePreviewSync(container);
    return true;
  };
  if (typeof setTimeout === "function") {
    container.__hmbSeedancePreviewActionTimeout = setTimeout(() => {
      releaseRequest(HMB_SEEDANCE_REFRESH_DELIVERY_TIMEOUT);
    }, HMB_SEEDANCE_PREVIEW_ACTION_WATCHDOG_MS);
    container.__hmbSeedancePreviewActionTimeout?.unref?.();
  }
  schedulePreviewSync(container);
  const rejectRequest = (message) => releaseRequest(
    message || HMB_SEEDANCE_REFRESH_DELIVERY_TIMEOUT,
  );
  const dispatch = () => {
    delete container.__hmbSeedancePreviewActionDispatchTimeout;
    if (container.__hmbSeedancePreviewDisposed) return;
    const liveGeneration = hmbSeedanceShotState(
      container.__hmbSeedanceLatestProps || {},
    ).generation;
    if (
      container.__hmbSeedancePreviewActionPending !== pendingRequest
      || !previewActionPending(container, liveGeneration)
    ) return;
    const bridge = hmbSeedanceRefreshCommandBridge(container);
    if (!bridge || typeof bridge.dispatch !== "function") {
      rejectRequest(HMB_SEEDANCE_REFRESH_TRANSPORT_UNAVAILABLE);
      return;
    }
    let result;
    try {
      // The dedicated zero-height command parameter carries only this
      // one-shot action. It is independent of the durable Shot/catalog value,
      // carries no browser task ID, and never enters React's native button.
      result = bridge.dispatch({
        action: "refresh_existing",
        action_id: pendingRequest.action_id,
        issued_at_ms: Date.now(),
      });
    } catch (error) {
      rejectRequest(error?.message || error);
      return;
    }
    if (result && typeof result.then === "function") {
      Promise.resolve(result).catch((error) => {
        rejectRequest(error?.message || error);
      });
    }
  };
  const dispatchAfterPaint = () => {
    delete container.__hmbSeedancePreviewActionDispatchFrame;
    if (container.__hmbSeedancePreviewDisposed) return;
    if (typeof setTimeout === "function") {
      // The frame commits the visible busy state; the timer then leaves that
      // paint task before entering Griptape's retained-mode value transaction.
      container.__hmbSeedancePreviewActionDispatchTimeout = setTimeout(dispatch, 0);
    } else {
      Promise.resolve().then(dispatch);
    }
  };
  if (typeof requestAnimationFrame === "function") {
    // setTimeout(0) alone is not a paint guarantee in Electron. When a retained-
    // mode host callback is slow, dispatching it before the next frame makes the
    // whole node appear frozen even though the request is asynchronous.
    container.__hmbSeedancePreviewActionDispatchFrame = requestAnimationFrame(
      dispatchAfterPaint,
    );
  } else {
    dispatchAfterPaint();
  }
  return true;
}

function stopPreviewElapsedClock(container) {
  const clock = container.__hmbSeedancePreviewElapsedClock;
  if (!clock) return;
  clearInterval(clock.interval);
  delete container.__hmbSeedancePreviewElapsedClock;
}

function syncPreviewElapsedClock(container, element, state, generation, presentation, pending) {
  const scope = [state?.execution_mode_instance, state?.shot?.channel_uuid, state?.shot?.shot_uuid].join("\u001f");
  let clock = container.__hmbSeedancePreviewElapsedClock;
  if (clock && (clock.scope !== scope
    || (clock.job && generation.job_id && clock.job !== generation.job_id)
    || (clock.startedAt && generation.started_at_ms && clock.startedAt !== generation.started_at_ms))) {
    stopPreviewElapsedClock(container);
    clock = null;
  }
  const transferring = generation.phase === "downloading" || generation.phase === "verifying";
  const active = !pending && (presentation.elapsed
    || (transferring && (clock || generation.started_at_ms || generation.elapsed_seconds)));
  if (!active || !element) {
    stopPreviewElapsedClock(container);
    setElementText(element, "");
    if (element?.style) element.style.display = "none";
    return;
  }
  element.style.display = "";
  const now = () => performance.now();
  if (!clock) {
    clock = {scope, job: generation.job_id, startedAt: generation.started_at_ms,
      base: generation.elapsed_seconds, started: now(), element};
    clock.seconds = () => clock.base + Math.floor((now() - clock.started) / 1000);
    clock.paint = () => {
      if (clock.element.isConnected === false) {
        stopPreviewElapsedClock(container);
        return;
      }
      setElementText(clock.element, `경과 시간 ${elapsedLabel(clock.seconds())}`);
    };
    container.__hmbSeedancePreviewElapsedClock = clock;
    clock.interval = setInterval(clock.paint, 1000);
    clock.interval?.unref?.();
  } else {
    clock.element = element;
    if (generation.job_id) clock.job = generation.job_id;
    if (generation.started_at_ms) clock.startedAt = generation.started_at_ms;
    clock.base += Math.max(0, generation.elapsed_seconds - clock.seconds());
  }
  clock.paint();
}

// Read sibling galleries together before updating any of their controls.
// Separate batches keep jump sizing independent from activity publication.
function galleryLayoutBatch() {
  const pending = new WeakMap();
  return (doc, read) => {
    let batch = pending.get(doc);
    if (!batch) {
      batch = [];
      pending.set(doc, batch);
      queueMicrotask(() => {
        pending.delete(doc);
        const writes = [];
        const run = fn => {
          try { return fn(); }
          catch (error) { queueMicrotask(() => { throw error; }); }
        };
        for (const measure of batch) {
          const write = run(measure);
          if (write) writes.push(write);
        }
        for (const write of writes) run(write);
      });
    }
    batch.push(read);
  };
}
const measureGalleryActivity = galleryLayoutBatch();
const measureGalleryJump = galleryLayoutBatch();

function visibleGalleryPreview(node) {
  const win = node?.ownerDocument?.defaultView;
  for (const header of node?.querySelectorAll?.(".hmb-seedance-shot") || []) {
    if (header.__hmbGalleryPreview && hmbSeedanceNodeRoot(header) === node
        && !header.closest?.(".absolute.pointer-events-none")
        && win?.getComputedStyle?.(header)?.visibility !== "hidden") return header.__hmbGalleryPreview;
  }
  return null;
}

// The header and gallery can be loaded by different WidgetLoader modules.
// Keep recovery on the actual header, including its command bridge and watchdog.
// A hidden measurement copy must never take over a visible node's commands.
function syncGalleryPreview(container, generation = null, draft = null) {
  const header = container.querySelector?.(".hmb-seedance-shot");
  const node = hmbSeedanceNodeRoot(container);
  const win = node?.ownerDocument?.defaultView;
  const previous = container.__hmbSeedanceGalleryPreview;
  if (!previous && (!win?.Event || !node?.dispatchEvent)) return;
  const pending = generation && previewActionPending(container, generation);
  const presentation = generation && hmbSeedancePreviewPresentation(generation, {visibleVideo:true});
  const retry = presentation?.action === "refresh_existing" && generation.job_id;
  if (generation && !retry) delete container.__hmbSeedancePreviewActionError;
  const publish = header && win?.Event && node?.dispatchEvent && generation
    && (retry || generation.publication || presentation.tone !== "neutral");
  if (previous && (!publish || previous.node !== node || previous.header !== header)) {
    delete container.__hmbSeedanceGalleryPreview;
    if (previous.header.__hmbGalleryPreview === previous.preview) {
      delete previous.header.__hmbGalleryPreview;
      if (!publish || previous.node !== node) {
        previous.node.dispatchEvent(new previous.win.Event("hmb-gallery-preview"));
      }
    }
  }
  if (!publish) return;
  const disabled = Boolean(pending || draft?.busy || container.__hmbSeedanceDraftPending);
  const detail = (retry && text(container.__hmbSeedancePreviewActionError, 240)) || presentation.detail;
  const retrieve = retry ? container.__hmbSeedancePreviewOnRetrieve : null;
  // The gallery button checks preview identity at click time. Keep its object
  // on an exact echo, including job/media identity and the hidden sizing copy,
  // but always forward to the latest callback.
  const key = JSON.stringify([generation, detail, pending, disabled]);
  if (previous?.node === node && previous.header === header
      && header.__hmbGalleryPreview === previous.preview && previous.key === key) {
    previous.preview.retrieve = retrieve;
    // Before a gallery has painted there is no owner to rebind. The gallery
    // resolves the current header synchronously on its first render.
    if (!Object.hasOwn(node, "__hmbGalleryPreviewOwner")) return;
    // The first visible header may change without either header changing
    // visibility. Compare against the owner actually painted by the gallery.
    const owner = visibleGalleryPreview(node)?.owner;
    if (node.__hmbGalleryPreviewOwner !== owner) {
      node.__hmbGalleryPreviewOwner = owner;
      node.dispatchEvent(new win.Event("hmb-gallery-preview"));
    }
    return;
  }
  const saving = Boolean(generation.save_failure);
  const preview = {
    owner: Symbol(),
    phase: generation.phase, publication: generation.publication?.stage,
    detail, saving, pending, disabled, retrieve,
    label: saving ? (pending ? "저장 재시도 요청 중…" : "기존 결과 저장 재시도")
      : (pending ? "기존 작업 확인 중…" : "기존 작업 결과 확인"),
  };
  container.__hmbSeedanceGalleryPreview = {node, win, header, preview, key};
  header.__hmbGalleryPreview = preview;
  // The event is synchronous. Let the gallery that actually paints the
  // action record its owner, avoiding a forced style pass on every header
  // mount (including when WidgetLoader has not mounted the gallery yet).
  node.dispatchEvent(new win.Event("hmb-gallery-preview"));
}

export function hmbSeedanceSyncPreviewOverlay(container, state, onRetrieve = null) {
  if (!container || container.__hmbSeedancePreviewDisposed) return false;
  container.__hmbSeedancePreviewOnRetrieve = typeof onRetrieve === "function"
    ? onRetrieve : () => hmbSeedanceRequestExistingResult(container);
  const generation = hmbSeedanceGenerationPreview(state?.generation);
  const region = hmbSeedanceFindPreviewRegion(container);
  syncGalleryPreview(container, region ? null : generation, state?.draft);
  if (!region) {
    stopPreviewElapsedClock(container);
    removePreviewVideoListeners(container);
    return false;
  }
  const previousRegion = container.__hmbSeedancePreviewRegion;
  if (previousRegion && previousRegion !== region) {
    previousRegion.querySelector?.(".hmb-seedance-preview-overlay")?.remove?.();
    previousRegion.querySelector?.(".hmb-seedance-preview-publication")?.remove?.();
    previousRegion.removeAttribute?.("data-hmb-seedance-preview-static");
    restorePreviewRegionPosition(previousRegion);
  }
  container.__hmbSeedancePreviewRegion = region;
  ensurePreviewRegionPosition(region);
  syncPreviewPublication(region, generation.publication);
  const video = previewVideo(region);
  bindPreviewVideo(container, video);
  const binding = container.__hmbSeedancePreviewVideoBinding;
  const identity = videoIdentity(video);
  const visibleVideo = Boolean(video && identity);
  const previousFailure = container.__hmbSeedancePreviewFailure;
  if (binding) {
    binding.mediaKey = `${generation.media_revision}\u001f${identity}`;
    binding.mediaRevision = generation.media_revision;
    if (container.__hmbSeedancePreviewFailure?.key === binding.mediaKey) {
      // The native player may already have recovered or been remounted before
      // our ready listener runs. Actual decoded media is stronger evidence
      // than an old element's cached error.
      // Undecoded remounts keep the failure, without starting a reload loop.
      if (!video?.error && Number(video.readyState) >= 3) {
        binding.canPlay = true;
        binding.previewError = false;
        delete container.__hmbSeedancePreviewFailure;
      } else {
        binding.previewError = true;
      }
    } else {
      delete container.__hmbSeedancePreviewFailure;
    }
  }
  const connectedLocalPreview = hmbSeedanceConnectLocalPreview(
    container, generation, video, binding,
  );
  const localOriginal = localOriginalPreview(generation.local_preview);
  const nativeRaw = video?.getAttribute?.("data-raw-video-value") || "";
  // A new descriptor can precede React's raw artifact update. Never reload the
  // retained old HTTP source while waiting for that exact original to arrive.
  const awaitingLocalOriginal = Boolean(localOriginal && (
    (nativeRaw && nativeRaw !== localOriginal.source && nativeRaw !== localOriginal.url)
    || !sameLocalPreviewUrl(video?.getAttribute?.("src"), localOriginal.url)
  ));
  const awaitingDecodedRevision = binding?.awaitingRevision === generation.media_revision
    && binding?.confirmedRevision !== generation.media_revision;
  const waitingForSameSourceReload = connectedLocalPreview || awaitingLocalOriginal || awaitingDecodedRevision || armSameSourceRevisionReload(
    container,
    generation,
    identity,
    video,
    binding,
    previousFailure,
  );
  const nativePlayable = Boolean(
    visibleVideo
      && !waitingForSameSourceReload
      && binding?.previewError !== true
      && (Number(video.readyState) >= 3 || binding?.canPlay === true),
  );
  if (binding?.previewError && binding.mediaKey) {
    container.__hmbSeedancePreviewFailure = {
      key: binding.mediaKey, identity: binding.identity, media_revision: generation.media_revision,
    };
  }
  const playableVideo = completedPreviewIsPlayable(
    container,
    generation,
    identity,
    nativePlayable,
    binding,
  );
  const presentation = hmbSeedancePreviewPresentation(generation, {
    visibleVideo,
    playableVideo,
    previewError: binding?.previewError === true,
    mediaFormat: videoMediaFormat(identity),
  });
  let overlay = region.querySelector?.(".hmb-seedance-preview-overlay");
  if (!presentation.visible) {
    stopPreviewElapsedClock(container);
    region.removeAttribute?.("data-hmb-seedance-preview-static");
    overlay?.remove?.();
    return true;
  }
  if (!overlay) overlay = createPreviewOverlay(region);
  if (!overlay) {
    stopPreviewElapsedClock(container);
    return false;
  }
  const pending = previewActionPending(container, generation);
  const visiblyBusy = presentation.busy || pending;
  const staticPreview = !visibleVideo && !playableVideo
    && (!presentation.busy || binding?.previewError === true);
  if (staticPreview) {
    if (region.getAttribute?.("data-hmb-seedance-preview-static") !== "true") {
      region.setAttribute?.("data-hmb-seedance-preview-static", "true");
    }
  } else {
    region.removeAttribute?.("data-hmb-seedance-preview-static");
  }
  setElementData(overlay, {
    static: String(staticPreview),
    phase: presentation.phase,
    mode: presentation.mode,
    busy: String(visiblyBusy),
    tone: presentation.tone,
  });
  setElementAttribute(overlay, "aria-busy", String(visiblyBusy));
  const shotNumber = hmbSeedancePaletteShotNumber(state);
  const theme = SHOT_THEME[shotNumber];
  overlay.style?.setProperty?.("--shot-rgb", theme.rgb);
  overlay.style?.setProperty?.("--shot-soft", theme.soft);
  const title = overlay.querySelector?.(".hmb-seedance-preview-overlay__title");
  const detail = overlay.querySelector?.(".hmb-seedance-preview-overlay__detail");
  const elapsed = overlay.querySelector?.(".hmb-seedance-preview-overlay__elapsed");
  const action = overlay.querySelector?.("[data-hmb-seedance-preview-action]");
  const actionError = presentation.action === "refresh_existing" && text(container.__hmbSeedancePreviewActionError, 240);
  const saving = Boolean(generation.save_failure);
  const pendingTitle = saving ? "기존 결과 저장 재시도 요청 중…" : "기존 작업 결과 확인 중…";
  const pendingDetail = saving ? "완료된 작업의 영상 저장을 요청하고 있습니다." : "새 작업을 만들지 않고 기존 작업만 확인합니다.";
  setElementText(
    title,
    pending ? pendingTitle : presentation.title,
  );
  setElementText(
    detail,
    actionError
      || (pending ? pendingDetail : presentation.detail),
  );
  syncPreviewElapsedClock(container, elapsed, state, generation, presentation, pending);
  if (action) {
    const display = presentation.action === "refresh_existing" ? "" : "none";
    if (action.style && action.style.display !== display) action.style.display = display;
    setElementFlag(action, "disabled", pending);
    setElementAttribute(action, "aria-busy", String(pending));
    const readyLabel = saving ? "기존 결과 저장 재시도" : "기존 작업 결과 확인";
    const pendingLabel = saving ? "저장 재시도 요청 중…" : "기존 작업 확인 중…";
    setElementText(action, pending ? pendingLabel : readyLabel);
    if (!action.__hmbSeedancePreviewActionBound) {
      action.__hmbSeedancePreviewActionBound = true;
      action.addEventListener?.("pointerdown", (event) => event.stopPropagation?.());
      action.addEventListener?.("click", (event) => {
        event.preventDefault?.();
        event.stopPropagation?.();
        container.__hmbSeedancePreviewOnRetrieve?.();
      });
    }
  }
  return true;
}

function hmbSeedancePreviewAncestorKind(element) {
  let current = element || null;
  for (let depth = 0; current && depth < 20; depth += 1, current = current.parentElement) {
    if (current.classList?.contains?.("hmb-seedance-preview-overlay")
      || current.classList?.contains?.("hmb-seedance-preview-publication")) return "overlay";
    if (
      String(current.tagName || "").toUpperCase() === "VIDEO"
      || current.hasAttribute?.("data-vp-video-area") === true
      || current.getAttribute?.("data-parameter-name") === "video_url"
      || classTokens(current).includes("video_url")
    ) return "preview";
    const className = String(current.className || "").toLowerCase();
    if (className.includes("react-flow__node")) break;
  }
  return "";
}

function hmbSeedanceNodeContainsPreviewSurface(node) {
  if (!node || typeof node !== "object") return false;
  if (hmbSeedancePreviewAncestorKind(node) === "preview") return true;
  return Boolean(
    node.querySelector?.('[data-parameter-name="video_url"]')
    || node.querySelector?.('[data-vp-video-area]')
    || node.querySelector?.("video")
    || node.querySelector?.(".video_url"),
  );
}

export function hmbSeedancePreviewMutationIsRelevant(record) {
  if (!record || typeof record !== "object") return false;
  const targetKind = hmbSeedancePreviewAncestorKind(record.target);
  if (targetKind === "overlay") return false;
  if (record.type === "attributes") return targetKind === "preview";
  const changedNodes = [
    ...Array.from(record.addedNodes || []),
    ...Array.from(record.removedNodes || []),
  ];
  // A childList record targets the preview region when this widget mounts or
  // removes its own overlay.  Inspect the changed nodes before accepting that
  // target so self-authored status DOM never schedules another rescan.
  if (!changedNodes.length) return targetKind === "preview";
  return changedNodes.some((node) => (
    hmbSeedancePreviewAncestorKind(node) !== "overlay"
    && hmbSeedanceNodeContainsPreviewSurface(node)
  ));
}

function installPreviewObserver(container) {
  if (!container || container.__hmbSeedancePreviewObserver || typeof MutationObserver !== "function") {
    return;
  }
  const nodeRoot = hmbSeedanceNodeRoot(container);
  if (!nodeRoot) return;
  const observer = new MutationObserver((records) => {
    if (records.some((record) => hmbSeedancePreviewMutationIsRelevant(record))) {
      schedulePreviewSync(container);
    }
  });
  observer.observe(nodeRoot, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["src", "data-raw-video-value"],
  });
  container.__hmbSeedancePreviewObserver = observer;
}

export function hmbSeedanceCleanupPreviewOverlay(container) {
  if (!container) return false;
  container.__hmbSeedancePreviewDisposed = true;
  syncGalleryPreview(container);
  stopPreviewElapsedClock(container);
  clearDraftRequest(container);
  clearTimeout(container.__hmbSeedanceDraftRetryTimer);
  delete container.__hmbSeedanceDraftAttempt;
  delete container.__hmbSeedanceDraftError;
  container.__hmbSeedancePreviewObserver?.disconnect?.();
  delete container.__hmbSeedancePreviewObserver;
  clearTimeout(container.__hmbSeedancePreviewActionTimeout);
  delete container.__hmbSeedancePreviewActionTimeout;
  clearTimeout(container.__hmbSeedancePreviewActionDispatchTimeout);
  delete container.__hmbSeedancePreviewActionDispatchTimeout;
  if (
    container.__hmbSeedancePreviewActionDispatchFrame !== undefined
    && typeof cancelAnimationFrame === "function"
  ) {
    cancelAnimationFrame(container.__hmbSeedancePreviewActionDispatchFrame);
  }
  delete container.__hmbSeedancePreviewActionDispatchFrame;
  delete container.__hmbSeedancePreviewActionPending;
  delete container.__hmbSeedancePreviewActionError;
  removePreviewVideoListeners(container);
  const region = container.__hmbSeedancePreviewRegion;
  region?.querySelector?.(".hmb-seedance-preview-overlay")?.remove?.();
  region?.querySelector?.(".hmb-seedance-preview-publication")?.remove?.();
  region?.removeAttribute?.("data-hmb-seedance-preview-static");
  restorePreviewRegionPosition(region);
  delete container.__hmbSeedancePreviewRegion;
  delete container.__hmbSeedancePreviewOnRetrieve;
  delete container.__hmbSeedancePreviewActionPending;
  delete container.__hmbSeedancePreviewActionError;
  delete container.__hmbSeedanceConfirmedPreviewMedia;
  delete container.__hmbSeedancePreviewReloadKey;
  delete container.__hmbSeedanceLocalOriginalPreview;
  delete container.__hmbSeedancePreviewFailure;
  delete container.__hmbSeedancePreviewSyncScheduled;
  return true;
}

function hmbSeedanceNodeSelected(root) {
  if (!root) return false;
  return root.classList?.contains("selected")
    || String(root.getAttribute?.("aria-selected") || "").toLowerCase() === "true"
    || String(root.getAttribute?.("data-selected") || "").toLowerCase() === "true"
    || Boolean(root.querySelector?.(
      ".react-flow__resize-control,.react-flow__node-resizer,[class*='node-resizer']",
    ));
}

export function hmbGuardSelectedNodeKeyboardDelete(container, event) {
  if (!["Backspace", "Delete"].includes(event?.key)) return false;
  if (container?.ownerDocument?.documentElement?.getAttribute?.("data-hmb-native-deletion-guard") === "engine-preflight") return false;
  if (event?.target?.closest?.("[data-hmb-node-delete-protected='true']")) return false;
  if (event?.target?.closest?.(
    "input,textarea,select,[contenteditable='true'],[contenteditable=''],[role='textbox'],.CodeMirror,.cm-editor",
  )) return false;
  if (!hmbSeedanceNodeSelected(hmbSeedanceNodeRoot(container))) return false;
  event.preventDefault?.();
  event.stopPropagation?.();
  event.stopImmediatePropagation?.();
  return true;
}

function syncGeneratorStatus(container, state, warning) {
  if (warning) return hmbSeedanceSetStatus(container, warning);
  const error = container.__hmbSeedanceShotChangeError || "";
  const draftError = container.__hmbSeedanceDraftPending ? ""
    : container.__hmbSeedanceDraftError?.message || state.draft.final_error;
  return hmbSeedanceSetStatus(
    container,
    error ? "Save failed · previous Shot restored" : container.__hmbSeedanceModeSelectionError || draftError,
    error || container.__hmbSeedanceModeSelectionError || draftError,
  );
}

function syncGeneratorRows(container, state) {
  if (container.__hmbGeneratorRows) container.__hmbGeneratorRows.update(state);
  else {
    compactHost(container);
    syncGeneratorStatus(container, state);
  }
}

function syncShotHeader(container, root, state) {
  setElementText(root.querySelector?.(".hmb-seedance-shot__title"), hmbSeedanceDisplayTitle(state));
  container.__hmbSeedanceTitles?.update(state);
  const number = hmbSeedancePaletteShotNumber(state);
  const theme = SHOT_THEME[number];
  setElementData(root, {
    shotNumber: String(number),
    boundShot: String(Boolean(state.shot.shot_uuid)),
    lockedShot: String(hmbSeedanceShotLocked(state)),
  });
  const progress = root.querySelector?.(".hmb-seedance-shot__progress");
  if (progress) setElementText(progress, hmbSeedanceShotProgress(state));
  if (root.style.getPropertyValue?.("--shot-rgb") !== theme.rgb ||
      root.style.getPropertyValue?.("--shot-accent") !== HMB_SEEDANCE_JEWEL_NIGHT_PALETTE[number] ||
      root.style.getPropertyValue?.("--shot-soft") !== theme.soft) {
    root.style.setProperty("--shot-accent", HMB_SEEDANCE_JEWEL_NIGHT_PALETTE[number]);
    root.style.setProperty("--shot-rgb", theme.rgb);
    root.style.setProperty("--shot-soft", theme.soft);
  }
}

function refresh(container, props, resolved) {
  const root = container?.querySelector?.(".hmb-seedance-shot");
  if (!root) return false;
  const source = resolved?.source ?? hmbSeedanceShotSource(props);
  const state = resolved?.state ?? hmbSeedanceStateFromSource(source);
  if (!container.__hmbGeneratorRows) syncShotHeader(container, root, state);
  syncLockedParameterRows(container, state);
  const select = root.querySelector?.(".hmb-seedance-shot__select");
  if (select) {
    hmbSeedanceSyncShotSelect(select, state);
    const title = hmbSeedanceShotComplete(state) ? "렌더 완료" : "";
    if (select.title !== title) select.title = title;
  }
  hmbSeedanceSyncProductionShotRunError(container, state, source);
  hmbSeedanceSyncModelResetPrompt(container, state, props);
  hmbSeedanceSyncDraftAction(container, state);
  container.__hmbSeedanceDraftStatusWatch?.update(state);
  syncGeneratorRows(container, state);
  hmbSeedanceSyncPreviewOverlay(container, state);
  installPreviewObserver(container);
  hmbSeedanceSyncRemotePromptEdge(container, state);
  container.__hmbSeedanceFlushShotQueue?.();
  container.__hmbUnifiedNativeHeader?.refresh();
  return true;
}

function hmbSeedanceShotWaiting(state) {
  if (!state?.execution_mode) return false;
  if (state.selection_request) return true;
  if (state.execution_mode === "only" || state.execution_mode === "auto" && state.requested_mode !== "shot") return false;
  return state.execution_mode !== "shot" || !state.shot?.shot_uuid
    || state.shot_catalog?.channel_uuid !== state.shot.channel_uuid
    || !(state.shot_catalog.shots || []).some((shot) => shot.shot_uuid === state.shot.shot_uuid);
}

function hmbSeedanceModeLabel(state) {
  if (state.selection_request?.mode === "only") return "Only · 적용 중";
  if (state.selection_request?.mode === "shot") return "샷 선택 적용 중";
  return "샷 연결 대기";
}

function hmbSeedanceShotKey(state) {
  if (hmbSeedanceShotWaiting(state)) return HMB_SHOT_WAITING_KEY;
  return state?.shot?.shot_uuid
    ? `${state.shot.channel_uuid}\u001f${state.shot.shot_uuid}` : HMB_SHOT_ONLY_KEY;
}

function hmbSeedanceModeIntentKey(state) {
  if (state.requested_mode !== "shot") return state.requested_mode;
  const shot = state.pending_shot || state.shot;
  return `shot\u001f${shot.channel_uuid}\u001f${shot.shot_uuid}`;
}

// The first publisher may arrive after a fresh node mounted as Only.
// Automatic binding advances both projections but has no user intent yet.
function hmbSeedanceInitialBinding(previous, next) {
  return previous.execution_mode_revision === 0 && next.execution_mode_revision === 0
    && previous.execution_mode === "only" && !previous.pending_shot?.shot_uuid
    && previous.shot_manager?.rows.length === 0
    && next.execution_mode === "shot" && next.requested_mode === "shot" && !next.selection_request
    && next.execution_mode_state_revision > previous.execution_mode_state_revision
    && next.shot_manager?.revision > previous.shot_manager.revision
    && next.shot_manager.rows.some(row => row.shot_uuid === next.shot.shot_uuid);
}

function hmbSeedanceClearShotSelection(container, clearQueue = false) {
  clearTimeout(container.__hmbSeedanceShotSelectionTimeout);
  delete container.__hmbSeedanceShotSelectionTimeout;
  delete container.__hmbSeedancePendingShot;
  if (clearQueue) delete container.__hmbSeedanceQueuedShot;
}

function hmbSeedanceResolveShotEcho(container, incomingProps, source = hmbSeedanceShotSource(incomingProps)) {
  const pending = container.__hmbSeedancePendingShot;
  const retainedProps = container.__hmbSeedanceLatestProps;
  const reject = () => ({ props: retainedProps, stale: true });
  const schema = source.schema;
  if (schema === HMB_GENERATOR_ROW_ACTION) return { ...reject(), rowEcho: true };
  if (schema === HMB_SEEDANCE_MODEL_RESET_ACTION) return reject();
  // Share this normalized snapshot only with the current synchronous paint.
  // Rejected echoes must still read the retained selection, never the rejected one.
  const incoming = hmbSeedanceStateFromSource(source);
  const accepted = { props: incomingProps, stale: false, source, state: incoming };
  const instance = incoming.execution_mode_instance;
  const baseline = container.__hmbSeedanceModeBaseline;
  if (baseline && (!instance || container.__hmbSeedanceRetiredModeInstances?.has(instance))) return reject();
  if (instance) {
    if (baseline?.execution_mode_instance === instance) {
      // An inspection or background run can change the rows while the
      // selected UUID and both mode revisions stay exactly the same.
      if (baseline.shot_manager?.revision > (incoming.shot_manager?.revision ?? 0)) return reject();
      if (incoming.execution_mode_revision < baseline.execution_mode_revision
        || incoming.execution_mode_state_revision < baseline.execution_mode_state_revision
        || (incoming.execution_mode_revision === baseline.execution_mode_revision
          && hmbSeedanceModeIntentKey(incoming) !== hmbSeedanceModeIntentKey(baseline)
          && (pending || !hmbSeedanceInitialBinding(baseline, incoming)))
        || (incoming.execution_mode_state_revision === baseline.execution_mode_state_revision
          && (incoming.execution_mode !== baseline.execution_mode
            || incoming.execution_mode_revision !== baseline.execution_mode_revision))) return reject();
    } else if (baseline) {
      const retired = container.__hmbSeedanceRetiredModeInstances || new Set();
      retired.add(baseline.execution_mode_instance);
      container.__hmbSeedanceRetiredModeInstances = retired;
      hmbSeedanceClearShotSelection(container, true);
      delete container.__hmbSeedanceShotChangeError;
      delete container.__hmbSeedanceModeSelectionError;
      delete container.__hmbSeedanceUnconfirmedSelection;
      hmbSeedanceNextChangeOwner(container);
    }
    const unconfirmed = container.__hmbSeedanceUnconfirmedSelection;
    if (unconfirmed && instance === unconfirmed.expectedInstance
      && incoming.execution_mode_revision > unconfirmed.expectedRevision
      && incoming.execution_mode === unconfirmed.targetMode
      && hmbSeedanceShotKey(incoming) === unconfirmed.targetKey) {
      if (container.__hmbSeedanceModeSelectionError === unconfirmed.message) delete container.__hmbSeedanceModeSelectionError;
      delete container.__hmbSeedanceUnconfirmedSelection;
    }
    // Store only backend authority. The optimistic selection payload keeps this
    // baseline unchanged until a matching, newer intent is acknowledged.
    if (!incoming.selection_request) container.__hmbSeedanceModeBaseline = incoming;
    if (pending?.expectedInstance && baseline?.execution_mode_instance === instance) {
      const targetMatches = incoming.execution_mode === pending.targetMode
        && (pending.targetMode === "only" || hmbSeedanceShotKey(incoming) === pending.targetKey);
      if (incoming.execution_mode_revision <= pending.expectedRevision) return reject();
      // A newer authoritative selection may supersede this request. It must
      // invalidate a rejected transport promise as well as the pending label.
      if (targetMatches || incoming.execution_mode_revision > pending.expectedRevision) {
        hmbSeedanceClearShotSelection(container);
        return accepted;
      }
    }
  }
  if (!pending || incomingProps === retainedProps || pending.expectedInstance) return accepted;
  const retained = hmbSeedanceShotState(retainedProps);
  const catalogOlder = incoming.shot_catalog.channel_uuid === retained.shot_catalog.channel_uuid
    && Number(incoming.shot_catalog.generation || 0) < Number(retained.shot_catalog.generation || 0);
  const catalog = catalogOlder ? retained.shot_catalog : incoming.shot_catalog;
  const incomingKey = hmbSeedanceShotKey(incoming);
  if (incomingKey === pending.targetKey) {
    delete container.__hmbSeedancePendingShot;
    return accepted;
  }
  const targetAvailable = pending.targetKey === HMB_SHOT_ONLY_KEY || (catalog.shots || []).some(
    (shot) => `${catalog.channel_uuid}\u001f${shot.shot_uuid}` === pending.targetKey,
  );
  if (!targetAvailable || !pending.blockedKeys.has(incomingKey)) {
    delete container.__hmbSeedancePendingShot;
    return accepted;
  }
  return {
    props: { ...incomingProps, value: retained, parameterValue: retained, defaultValue: retained },
    stale: true,
  };
}

const HMB_SEEDANCE_GALLERY_SCHEMA = "hmb-seedance-gallery-v1";
const HMB_SEEDANCE_GALLERY_ACTION = "hmb-seedance-gallery-action-v1";
const galleryToken = value => typeof value === "string" && /^[0-9a-f]{32}$/.test(value);
const galleryScope = value => typeof value === "string" && /^[0-9a-f]{64}$/.test(value) ? value : "";

// Both WidgetLoader's hidden measurement copy and the painted row need the
// same size. Do not measure a descendant of the clipped 40px carrier, or
// derive layout from zoomed React Flow screen coordinates.
function galleryLayout(container) {
  const style = container.style;
  const original = new Map();
  const measuring = !!container.closest(".absolute.pointer-events-none");
  const own = (key, value) => {
    if (!original.has(key)) original.set(key, {
      value:style.getPropertyValue(key), priority:style.getPropertyPriority(key)
    });
    original.get(key).owned = value;
    if (style.getPropertyValue(key) !== value || style.getPropertyPriority(key) !== "important")
      style.setProperty(key, value, "important");
  };
  const apply = () => {
    // Griptape owns height and flex-basis when it expands the actual row.
    own("min-height", "216px"); own("flex-shrink", "0"); own("box-sizing", "border-box");
    // Only the SDK measurement copy needs a natural block height. Container
    // units follow unscaled width without a JS layout read or resize callback.
    if (measuring) {
      own("container-type", "inline-size");
      own("height", "auto");
    }
  };
  apply();
  return { apply, restore() {
    for (const [key, { owned, value, priority }] of original) {
      if (style.getPropertyValue(key) !== owned || style.getPropertyPriority(key) !== "important") continue;
      if (value) style.setProperty(key, value, priority);
      else style.removeProperty(key);
    }
  }};
}

const HMB_GALLERY_PHASES = new Map([
  ["preparing", ["입력 준비", "준비"]], ["source_preparing", ["소스 준비", "준비"]],
  ["submitting", ["접수 중", "준비"]], ["queued", ["대기 중", "대기"]],
  ["running", ["생성 중", "생성"]], ["retrieving", ["결과 확인 중", "저장"]],
  ["downloading", ["내려받는 중", "저장"]], ["verifying", ["저장 확인 중", "저장"]],
  ["submission_unknown", ["접수 확인 필요", "확인"]], ["timed_out", ["응답 시간 초과", "확인"]],
  ["cancelled_locally", ["로컬 대기 중단", "확인"]], ["failed", ["생성 실패", "실패"]],
]);
const HMB_GALLERY_SEEDANCE_26_ISSUES = new Map([
  ["model_not_open", "운영 계정에서 Seedance 2.6을 활성화해야 합니다."],
  ["provider_http_404", "공급자 오류 HTTP 404로 종료됐습니다. 모델 사용 권한을 확인하세요."],
]);

// Older nodes can forward raw transport or decoder errors to this widget.
// Only localize failure text. Report targets and confirmation data stay exact.
function galleryFailureMessage(message, fallback) {
  if (!message) return fallback;
  if (/[가-힣]/.test(message)) return message;
  if (/permission denied|access denied|forbidden|\b403\b/i.test(message))
    return "접근 권한이 없습니다. 현재 계정과 파일 권한을 확인하세요.";
  if (/timeout|timed out|did not respond|network error|failed to fetch/i.test(message))
    return "서버 응답을 받지 못했습니다. 다시 요청하기 전에 기존 작업 상태를 확인하세요.";
  if (/no such file|file not found|missing file/i.test(message))
    return "저장된 영상 파일을 찾지 못했습니다. 원본 경로를 확인하세요.";
  return fallback;
}

function hmbSeedanceGalleryUrl(value, thumbnail = false) {
  if (typeof value !== "string" || !value || value.length > 16384 || /[\u0000-\u001f\u007f]/.test(value)) return "";
  try {
    const url = new URL(value);
    const file = url.protocol === "file:" && !url.hostname;
    const loopback = ["http:", "https:"].includes(url.protocol)
      && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if ((!file && !loopback) || url.username || url.password || url.hash) return "";
    const path = decodeURIComponent(url.pathname);
    if (!thumbnail && loopback && !/(?:^|\/)(?:external|workspace)\//.test(path)) return "";
    if (thumbnail ? !/\.(?:png|jpe?g|webp)$/i.test(path) : !/\.(?:mp4|mov|webm|m4v|mkv|avi)$/i.test(path)) return "";
    return url.href;
  } catch { return ""; }
}

// Same 24px review star as the web cards. Inline geometry needs no external
// image, mask URL or icon font in the embedded editor.
const HMB_GALLERY_STAR = `<svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
  <path d="M12 2.8 14.8 8.9 21.5 9.7 16.6 14.4 17.8 21.1 12 17.9 6.2 21.1 7.4 14.4 2.5 9.7 9.2 8.9Z" stroke="currentColor" stroke-linejoin="round"/>
</svg>`;
const HMB_GALLERY_STYLE = `
  :is(.hmb-video-gallery,.hmb-gallery-output-bar) button:enabled:active{outline:2px solid #ffaccf;outline-offset:-3px}
  .hmb-video-gallery,.hmb-video-gallery *{box-sizing:border-box}
  .hmb-video-gallery{width:100%;height:100%;min-width:0;min-height:0;container-type:inline-size;padding:10px;display:grid;grid-template-rows:26px minmax(0,1fr);gap:7px;color:#e6edf7;border:1px solid #754363;border-radius:9px;background:linear-gradient(150deg,#1d1727,#0c1220 65%);font:400 13px/1.35 "HMB Hangul UI","Malgun Gothic",system-ui,sans-serif;font-synthesis:none}
  /* Reserve the docked 16:9 frame before loading. Same insets as
     SEEDANCE_GALLERY_HEIGHT, even while the measuring copy is undocked. */
  .absolute.pointer-events-none .widget-container > .hmb-video-gallery{height:max(216px,calc((100cqi - 22px)*9/16 + 14px))}
  .hmb-video-gallery [hidden]{display:none!important}
  .hmb-video-gallery button{padding:0;cursor:pointer;font:inherit;color:inherit;border:1px solid #52617a;border-radius:6px;background:#182338}
  .hmb-video-gallery button:focus-visible{outline:2px solid #f9a8d4;outline-offset:1px}
  .hmb-video-gallery button:hover:not(:disabled){border-color:#f9a8d4}
  .hmb-video-gallery button:disabled{opacity:.55;cursor:default}
  .hmb-video-gallery header,.hmb-video-gallery footer{display:flex;align-items:center;gap:8px;min-width:0}
  .hmb-video-gallery strong,.hmb-video-gallery small,.hmb-video-gallery [role=status]{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hmb-video-gallery [role=status]{margin-left:auto;color:#f4c3da;font-size:12px}
  .hmb-video-gallery [data-gallery-count]{font-weight:700;font-variant-numeric:tabular-nums;color:#f9a8d4}
  .hmb-video-gallery>header{padding:0 3px}
  /* The live output row is the top of the player. Leave its measured label
     in layout and let React Flow own every pixel of the actual cable socket. */
  [data-stack-row]:has(>[data-parameter-name="VIDEO_OUT"]>.hmb-gallery-output-bar){
    background:#1d1727;border-radius:9px 9px 0 0;
    box-shadow:inset 0 1px #754363,inset 1px 0 #754363,inset -1px 0 #754363,0 9px 0 -1px #1d1727,0 8px #754363}
  [data-stack-row]:has(>[data-parameter-name="HMB_SEEDANCE_GALLERY"] .hmb-video-gallery[data-gallery-docked]){
    border-radius:0 0 9px 9px;background:linear-gradient(180deg,#1d1727,#0c1220 68%);
    box-shadow:inset 1px 0 #754363,inset -1px 0 #754363,inset 0 -1px #754363}
  .hmb-video-gallery[data-gallery-docked]{grid-template-rows:minmax(0,1fr);gap:0;background:none;border-color:transparent;padding-top:2px}
  [data-parameter-name="VIDEO_OUT"]:has(>.hmb-gallery-output-bar){position:relative}
  [data-parameter-name="VIDEO_OUT"]:has(>.hmb-gallery-output-bar)>.flex-grow{visibility:hidden}
  .hmb-gallery-output-bar{position:absolute;inset:0 30px 0 2px;display:flex;align-items:center;pointer-events:none;container-type:inline-size;font:400 13px/1.35 "HMB Hangul UI","Malgun Gothic",system-ui,sans-serif;color:#e6edf7}
  .hmb-gallery-output-bar header{display:flex;align-items:center;min-width:0;width:100%;gap:8px;white-space:nowrap}
  .hmb-gallery-output-bar [data-gallery-shift]{display:none}
  .hmb-gallery-output-bar [role=status]{margin-left:auto;overflow:hidden;text-overflow:ellipsis;color:#f4c3da;font-size:12px}
  .hmb-gallery-output-bar [data-gallery-count]{font-weight:700;color:#f9a8d4}
  .hmb-gallery-output-bar button{pointer-events:auto;cursor:pointer;font:inherit;color:inherit;border:1px solid #52617a;border-radius:6px}
  .hmb-gallery-output-bar button:is(:hover,:focus-visible){border-color:#f9a8d4}
  @container (max-width:240px){.hmb-gallery-output-bar [data-gallery-count]{display:none}}
  @container (max-width:160px){.hmb-gallery-output-bar strong{display:none}}
  .hmb-video-gallery>header strong,.hmb-video-gallery [data-gallery-count]{flex:none}
  .hmb-video-gallery [data-gallery-count]{white-space:nowrap}
  .hmb-video-gallery [data-gallery-shift]{width:26px;height:26px;flex:none;font-size:19px;line-height:1}
  .hmb-video-gallery [data-gallery-track]{display:flex;align-items:stretch;min-height:0;min-width:0;gap:8px}
  .hmb-video-gallery [data-gallery-rail]{min-width:0;min-height:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));align-content:start;gap:7px;overflow-x:hidden;overflow-y:auto;overscroll-behavior:contain;padding:3px 4px;scrollbar-width:thin;scrollbar-color:#825975 transparent}
  .hmb-video-gallery [data-gallery-empty]{flex:1;min-width:0;display:grid;gap:6px;justify-items:center;align-content:center;text-align:center;border:1px dashed #45435e;border-radius:7px;padding:8px;color:#b8c4d7;word-break:keep-all}
  .hmb-video-gallery [data-gallery-empty] b{color:#e9dfeb;font-size:14px}
  .hmb-video-gallery [data-gallery-activity]{--tone:#70e2ce;display:flex;min-width:0;flex:0 0 clamp(176px,23cqi,234px);max-width:47%;max-height:230px;align-self:stretch;flex-direction:column;justify-content:center;gap:9px;margin:3px 0 5px;padding:12px;border:1px solid color-mix(in srgb,var(--tone) 55%,#172238);border-radius:7px;background:linear-gradient(145deg,color-mix(in srgb,var(--tone) 14%,#111724),#0e1524)}
  .hmb-video-gallery [data-gallery-activity][data-kind="대기"],.hmb-video-gallery [data-gallery-activity][data-kind="확인"]{--tone:#ffcb86}
  .hmb-video-gallery [data-gallery-activity][data-kind="실패"]{--tone:#ff96a7}
  .hmb-video-gallery [data-gallery-activity]>div{display:flex;gap:5px;flex-wrap:wrap;justify-content:space-between;color:var(--tone);align-items:center}
  .hmb-video-gallery [data-activity-clock]{font-variant-numeric:tabular-nums;font-size:12px}
  .hmb-video-gallery [data-gallery-activity] small{color:#c5cfe1;font-size:12px}
  .hmb-video-gallery [data-gallery-activity]>[data-activity-steps]{display:grid;gap:3px;grid-template-columns:repeat(4,minmax(0,1fr));font-size:11px;text-align:center;color:#9facc1}
  .hmb-video-gallery [data-activity-steps] span{border-top:3px solid #364259;padding-top:4px}
  .hmb-video-gallery [data-activity-steps] [aria-current]{color:var(--tone);font-weight:700;border-color:var(--tone)}
  .hmb-video-gallery [data-activity-note]{color:var(--tone);font-size:12px;word-break:keep-all}
  .hmb-video-gallery [data-gallery-activity]:has([data-gallery-retrieve]){gap:4px;padding:7px}
  .hmb-video-gallery [data-activity-note]:not([hidden]){min-height:0;overflow:auto;overflow-wrap:anywhere;scrollbar-width:thin}
  .hmb-video-gallery [data-gallery-retrieve]{flex:none;padding:4px;border-color:var(--tone);color:var(--tone);font-size:12px}
  .hmb-video-gallery>header [data-gallery-shift],.hmb-video-gallery>[data-gallery-track]>[data-gallery-rail]{display:none}
  .hmb-video-gallery>[data-gallery-track]{position:relative;container-type:size;grid-row:-2/-1}
  .hmb-video-gallery [data-gallery-track][data-await-shot]>:not([data-shot-poster]),
  header[data-await-shot] :is([role=status],[data-gallery-count]){visibility:hidden}
  header[data-await-shot],[data-gallery-track][data-await-shot]{interactivity:inert!important;pointer-events:none!important}
  .hmb-video-gallery>[data-gallery-track]>[data-shot-poster]{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#050911;border-radius:7px}
  .hmb-video-gallery>[data-gallery-track]>[data-gallery-player]{flex:1;display:grid;place-items:center;background:#050911;overflow:hidden;border-radius:7px}
  .hmb-video-gallery>[data-gallery-track] video{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;border-radius:7px}
  .hmb-video-gallery>[data-gallery-track] [data-gallery-missing]{padding:8px;color:#c5cfe1;text-align:center}
  .hmb-video-gallery>[data-gallery-track]>[data-gallery-activity]{flex:1;max-width:none;max-height:none;margin:0;align-items:center;text-align:center}
  .hmb-video-gallery>[data-gallery-track]>[data-gallery-activity]>div{justify-content:center;gap:10px}
  .hmb-video-gallery>[data-gallery-track] [data-activity-phase]{font-size:16px}
  /* Keep the live readout centred in the player, independent of canvas zoom. */
  .hmb-video-gallery>[data-gallery-track]>[data-gallery-activity]:has(>[data-activity-steps]:not([hidden])){gap:0;justify-content:space-between;padding:18cqb 15.5cqi;line-height:1.2}
  .hmb-video-gallery>[data-gallery-track] [data-gallery-activity]:has(>[data-activity-steps]:not([hidden]))>div:first-child{gap:2cqi;flex-wrap:nowrap;white-space:nowrap;font-size:clamp(16px,min(4.8cqi,8cqb),48px)}
  .hmb-video-gallery>[data-gallery-track] [data-gallery-activity]:has(>[data-activity-steps]:not([hidden])) [data-activity-phase]{font-size:1em}
  .hmb-video-gallery>[data-gallery-track] [data-activity-clock]{font-size:.83em}
  .hmb-video-gallery>[data-gallery-track] [data-gallery-activity]:has(>[data-activity-steps]:not([hidden])) [data-activity-shot]{font-size:clamp(13px,min(3.5cqi,6cqb),34px);text-overflow:ellipsis;overflow:hidden;white-space:nowrap}
  .hmb-video-gallery>[data-gallery-track] [data-gallery-activity]:has(>[data-activity-steps]:not([hidden])) [data-activity-model]{font-size:clamp(12px,min(2.7cqi,5cqb),26px)}
  .hmb-video-gallery>[data-gallery-track]>[data-gallery-activity]>[data-activity-steps]:not([hidden]){display:grid;width:100%;gap:1cqi;font-size:clamp(11px,min(2.35cqi,4.5cqb),22px)}
  .hmb-video-gallery>[data-gallery-track] [data-activity-steps] span{border-top-width:clamp(2px,.8cqb,4px);padding-top:1.8cqb}
  .hmb-video-gallery>[data-gallery-track] :is([data-activity-shot],[data-activity-model]){max-width:100%}
  .hmb-video-gallery>[data-gallery-track]>[data-gallery-activity][data-publication]{position:absolute;left:6px;top:6px;z-index:1;padding:5px 9px;pointer-events:none}
  .hmb-video-gallery>[data-gallery-track] [data-publication]>:not(:first-child){display:none}
  .hmb-video-gallery>[data-gallery-track] [data-publication] [data-activity-phase]{font-size:12px}
  .hmb-video-gallery>[data-gallery-track]>[data-gallery-activity][data-saved-wait]{position:absolute;z-index:1;top:5px;left:5px;padding:4px 7px;gap:6px;flex-direction:row;flex-wrap:wrap;max-width:calc(100% - 10px);pointer-events:none}
  .hmb-video-gallery>[data-gallery-track] [data-saved-wait]>:not(:first-child):not([data-gallery-retrieve]),.hmb-video-gallery>[data-gallery-track] [data-saved-wait] [data-activity-clock]{display:none}
  .hmb-video-gallery>[data-gallery-track] [data-saved-wait] [data-activity-phase]{font-size:12px}
  .hmb-video-gallery>[data-gallery-track] [data-saved-wait] [data-gallery-retrieve]{pointer-events:auto;padding:3px 7px}
  .hmb-video-gallery [data-gallery-sequence][aria-pressed=true]{border-color:#67dec6;color:#92f4df;background:#173c3b}
  @container (max-width:440px){
    .hmb-video-gallery [data-gallery-activity]{gap:6px;padding:7px}
    .hmb-video-gallery [data-gallery-empty] span,.hmb-video-gallery [data-gallery-activity]>[data-activity-steps]{display:none}
    .hmb-video-gallery [data-gallery-activity]:has(+ [data-gallery-empty]:not([hidden])){max-width:none;flex:1}
    .hmb-video-gallery [data-gallery-activity]:not([hidden])+[data-gallery-empty]{display:none}
  }
  .hmb-video-gallery article{position:relative;flex:0 0 194px;min-width:0;display:grid;grid-template-rows:minmax(0,1fr) auto;gap:5px;padding:5px;background:#0a101d;border:1px solid #3c4358;border-radius:7px}
  .hmb-video-gallery article:hover{border-color:#f9a8d4}
  .hmb-video-gallery article[aria-current=true]{border-color:#58aaff;box-shadow:0 0 0 2px #58aaff}
  .hmb-video-gallery [data-gallery-open]{position:relative;display:grid;place-items:center;min-height:0;border:0;background:#050911;overflow:hidden}
  .hmb-video-gallery [data-gallery-open] img{position:absolute;width:100%;height:100%;object-fit:contain;inset:0}
  .hmb-video-gallery [data-gallery-open] b{font-size:13px;line-height:1.4;word-break:keep-all;color:#c5cfe1}
  .hmb-video-gallery [data-gallery-open]:has(b:not([hidden])) :is(img,span){display:none}
  .hmb-video-gallery [data-gallery-player][data-unavailable] [data-gallery-missing],
  .hmb-video-gallery [data-unavailable] [data-gallery-open] b{display:grid;justify-items:center;gap:7px;text-align:center;color:#ffb1bb;word-break:keep-all}
  .hmb-video-gallery [data-gallery-player][data-unavailable] [data-gallery-missing]::before,
  .hmb-video-gallery [data-unavailable] [data-gallery-open] b::before{content:"";width:24px;height:24px;border:2px solid currentColor;border-radius:50%;background:linear-gradient(45deg,transparent 46%,currentColor 47% 53%,transparent 54%)}
  .hmb-video-gallery [data-gallery-inline-remove]{position:absolute;left:9px;top:9px;width:24px;height:24px;font-size:16px;line-height:1;color:#ffb1bb;background:#4a1523;border-color:#e86a79}
  .hmb-video-gallery [data-gallery-star]{position:absolute;right:12px;top:12px;width:44px;height:44px;display:grid;place-items:center;border:1px solid #ffffffbf;border-radius:11px;background:#fbfbf7ed;color:#55614b;box-shadow:0 3px 12px #17231314}
  .hmb-video-gallery [data-gallery-star] svg{pointer-events:none;display:block;fill:none;stroke-width:1.65}
  .hmb-video-gallery [data-gallery-star]:hover:not(:disabled){background:white;border-color:#c3cbb4}
  .hmb-video-gallery [data-gallery-star]:disabled{opacity:1;background:#dce1e7;color:#616a74;border-color:#b2bdca}
  .hmb-video-gallery [data-gallery-star][aria-pressed=true]{opacity:1;background:#d6ee71;color:#52651c;border-color:#b5c86a}
  .hmb-video-gallery [data-gallery-star][aria-pressed=true] svg{fill:currentColor;stroke-width:.65}
  :root[data-theme="dark"] .hmb-video-gallery [data-gallery-star]{background:#1c271fed;color:#d5e0ca;border-color:#91a37b77}
  :root[data-theme="dark"] .hmb-video-gallery [data-gallery-star]:hover:not(:disabled){background:#2e3c2f;border-color:#a3b37e}
  :root[data-theme="dark"] .hmb-video-gallery [data-gallery-star]:disabled{background:#283141;color:#a8b6cb;border-color:#52617a}
  :root[data-theme="dark"] .hmb-video-gallery [data-gallery-star][aria-pressed=true]{background:#c9df79;color:#2b391b;border-color:#dbe9a5}
  .hmb-video-gallery dialog{position:fixed;inset:0;margin:auto;width:min(1080px,calc(100vw - 32px));max-width:none;max-height:calc(100dvh - 32px);overflow:auto;padding:16px;color:#e6edf7;border:1px solid #9c6087;border-radius:12px;background:#101827;box-shadow:0 16px 54px #000c}
  .hmb-video-gallery dialog::backdrop{background:#02050cd9}
  .hmb-video-gallery dialog header{justify-content:space-between;margin-bottom:12px}
  .hmb-video-gallery dialog button{flex:none;padding:7px 12px}
  .hmb-video-gallery dialog video{display:block;width:100%;max-height:calc(100dvh - 176px);object-fit:contain;background:#050911}
  .hmb-video-gallery dialog[data-frame-dragging]{display:block;opacity:0;pointer-events:none}
  .hmb-video-gallery footer{justify-content:flex-end;flex-wrap:wrap;margin-top:12px}
  .hmb-video-gallery [data-gallery-report]{width:min(480px,calc(100vw - 32px))}
  .hmb-video-gallery [data-gallery-report] [data-gallery-target]{display:block;white-space:normal;overflow-wrap:anywhere}
  .hmb-video-gallery [data-gallery-report] p{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.6}
  .hmb-video-gallery [data-gallery-submit]{background:#d6ee71;color:#243312;font-weight:700;border-color:#b5c86a}
  /* Keep the first view centered. Only an explicit move or resize sets a
     canvas-specific rectangle, which then takes precedence over these defaults. */
  .hmb-video-gallery [data-gallery-board][open]{display:grid;grid-template-rows:auto minmax(0,1fr);
    width:min(max(55.5vw,640px),calc(100vw - 32px));height:min(max(65dvh,400px),calc(100dvh - 32px));
    overflow:hidden;visibility:visible;container-type:inline-size}
  .hmb-video-gallery [data-gallery-board] [data-gallery-track]{display:grid;grid-template-columns:clamp(182px,17%,360px) minmax(0,1fr);grid-template-rows:minmax(104px,min(18cqi,35%)) minmax(0,1fr);gap:10px}
  .hmb-video-gallery [data-gallery-board] [data-gallery-shift]{padding:0}
  .hmb-video-gallery [data-gallery-idle]{display:none}
  .hmb-video-gallery [data-gallery-board]>header{cursor:move;touch-action:none;user-select:none}
  .hmb-video-gallery [data-gallery-resize]{position:absolute;z-index:3;touch-action:none}
  .hmb-video-gallery [data-gallery-board] article{border:2px solid var(--gallery-accent,#707989)}
  .hmb-video-gallery [data-gallery-board] article[aria-current=true]{box-shadow:0 0 0 2px #f4f7ff}
  .hmb-video-gallery [data-gallery-board] article:hover{background:#2b3647}
  .hmb-video-gallery [data-gallery-board] :is([data-gallery-activity],[data-gallery-idle]){grid-area:1/1;max-width:none;max-height:none;min-height:0;margin:0;padding:9px;gap:clamp(3px,1.4cqb,12px);overflow:auto;font-size:clamp(13px,1cqi,19px)}
  .hmb-video-gallery [data-gallery-board] [data-gallery-idle]{display:grid;align-content:center;border:1px solid #354454;border-radius:7px;background:linear-gradient(145deg,#192839,#101827);color:#acbccd;text-align:center}
  .hmb-video-gallery [data-gallery-board] [data-gallery-activity]:not([hidden])~[data-gallery-idle]{display:none}
  .hmb-video-gallery [data-gallery-board] [data-activity-steps]{display:grid}
  .hmb-video-gallery [data-gallery-board] [data-gallery-rail]{grid-area:2/1}
  .hmb-video-gallery [data-gallery-board] article{grid-template-rows:auto auto;padding:3px;gap:3px;align-self:start;cursor:pointer}
  .hmb-video-gallery [data-gallery-board] [data-gallery-open]{width:100%;aspect-ratio:16/9;padding:0}
  .hmb-video-gallery [data-gallery-board] [data-gallery-open] b{font-size:11px;line-height:1.1;gap:2px}
  .hmb-video-gallery [data-gallery-board] [data-gallery-open] b::before{width:15px;height:15px}
  .hmb-video-gallery [data-gallery-board] [data-gallery-empty],.hmb-video-gallery [data-gallery-viewer]{grid-area:1/2/3/3;min-width:0;min-height:0}
  .hmb-video-gallery [data-gallery-viewer]{position:relative;display:flex;flex-direction:column;border:1px solid #465068;background:#0a101d;border-radius:8px;overflow:hidden}
  .hmb-video-gallery [data-gallery-viewer] [data-gallery-player]{position:relative;display:grid;place-items:center;min-height:0;flex:1;overflow:hidden;background:#050911}
  .hmb-video-gallery [data-gallery-viewer] video{position:absolute;inset:0;height:100%;max-height:none}
  .hmb-video-gallery [data-first-frame]{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none;background:#050911}
  .hmb-video-gallery [data-gallery-viewer] [data-gallery-missing]{position:relative;padding:12px;max-width:95%;color:#c5cfe1;text-align:center}
  .hmb-video-gallery [data-gallery-viewer] footer{gap:6px;margin:0;padding:7px}
  .hmb-video-gallery [data-gallery-viewer] footer strong{margin-right:auto;flex:1;min-width:0}
  .hmb-video-gallery [data-gallery-viewer] footer button{padding:4px 7px}
  .hmb-video-gallery [data-gallery-reason]{margin:4px 8px 0;color:#b7c5d7;font-size:12px}
  .hmb-video-gallery [data-gallery-viewer] :is([data-gallery-star],[data-gallery-remove]){position:absolute;top:12px;z-index:1;display:grid;place-items:center;border-radius:10px;padding:0;opacity:.78}
  .hmb-video-gallery [data-gallery-viewer] [data-gallery-remove]{left:12px;color:#ffd1dc;background:#5c162b;border:1px solid #ee708b;width:36px;height:36px}
  .hmb-video-gallery [data-gallery-viewer] [data-gallery-remove] svg{display:block;pointer-events:none}
  .hmb-video-gallery [data-gallery-viewer] :is([data-gallery-star],[data-gallery-remove]):hover:not(:disabled){opacity:.94}
  .hmb-video-gallery [data-gallery-remove]:disabled{opacity:.55;filter:grayscale(1);cursor:not-allowed}
  @container (max-height:490px){
    .hmb-video-gallery [data-gallery-board] [data-gallery-activity]{padding:5px 7px;gap:3px;justify-content:safe center}
  }
  @container (max-width:620px){
    .hmb-video-gallery [data-gallery-board] [data-gallery-track]{grid-template-columns:min(43%,172px) minmax(0,1fr);gap:6px}
    .hmb-video-gallery [data-gallery-viewer] footer strong{flex-basis:100%}
    .hmb-video-gallery [data-gallery-viewer] footer button{font-size:11px;padding:3px}
  }
  :is(.hmb-video-gallery,.hmb-gallery-output-bar) [data-gallery-expand]{flex:none;height:26px;padding:0 9px;font-size:12px;background:#39233b;border-color:#875275}
  .hmb-video-gallery [data-gallery-board] [data-gallery-expand]{background:#753053;border-color:#f484b6}
  .hmb-video-gallery dialog[open]{visibility:visible;pointer-events:auto}
`;
const HMB_GALLERY_MARKUP = `
<header><strong>생성 영상</strong><span role="status"></span><span data-gallery-count>로컬 0개</span>
  <button type="button" data-gallery-shift="-1" aria-label="앞쪽 영상 보기" disabled>‹</button>
  <button type="button" data-gallery-shift="1" aria-label="뒤쪽 영상 보기" disabled>›</button>
  <button type="button" data-gallery-expand aria-haspopup="dialog">크게 보기</button>
</header>
<div data-gallery-track>
  <aside data-gallery-activity hidden aria-label="현재 작업">
    <div><b data-activity-phase aria-live="polite"></b><time data-activity-clock></time></div>
    <strong data-activity-shot></strong><small data-activity-model></small>
    <div data-activity-steps><span>준비</span><span>대기</span><span>생성</span><span>저장</span></div>
    <span data-activity-note hidden></span>
  </aside>
  <div data-gallery-idle>진행 중인 작업이 없습니다</div>
  <div data-gallery-empty>
    <svg width="34" height="28" viewBox="0 0 34 28" stroke="#c598bc" stroke-width="1.6" fill="none" aria-hidden="true"><rect x="1" y="7" width="26" height="20" rx="4"/><path d="M6 3h22q5 0 5 5v12M12 13v8l7-4z"/></svg>
    <b>아직 저장된 영상이 없습니다</b><span>작업이 시작되면 여기에 진행 상태가 표시됩니다.</span>
  </div>
  <div data-gallery-player hidden>
    <video playsinline controls preload="metadata"></video>
    <p data-gallery-missing role="alert" hidden></p>
  </div>
  <button type="button" data-gallery-inline-remove data-gallery-remove title="목록에서 삭제 (원본 보존)" hidden>×</button>
  <div data-gallery-rail data-hmb-scroll-viewport data-hmb-wheel-key="seedance-gallery" hidden></div>
</div>
<dialog data-gallery-board aria-label="생성 영상 전체 보기"></dialog>
<section data-gallery-viewer aria-label="선택 영상" hidden>
  <button type="button" data-gallery-remove title="목록에서 삭제 (원본 보존)" aria-label="목록에서 삭제">
    <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5L15 15M15 5L5 15" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg>
  </button>
  <button type="button" data-gallery-preview data-gallery-star aria-haspopup="dialog">${HMB_GALLERY_STAR}</button>
  <p data-gallery-reason hidden></p>
  <footer><strong></strong><button type="button" data-gallery-nav="-1">‹ 이전</button><span data-gallery-index></span>
    <button type="button" data-gallery-nav="1">다음 ›</button>
    <button type="button" data-gallery-sequence aria-pressed="false">이어보기</button>
  </footer>
</section>
<dialog data-gallery-report aria-label="로동보고">
  <header><strong>로동보고</strong><button type="button" data-gallery-close autofocus>닫기</button></header>
  <strong data-gallery-target></strong><p aria-live="polite"></p>
  <footer><button type="button" data-gallery-submit hidden>로동보고 제출</button></footer>
</dialog>`;

// The hidden sizing copy and every live Generator use exactly the same
// gallery rules. Installing a sheet at each mount invalidates all other
// galleries during a tab switch. Keep isolated roots self-contained.
function hmbGalleryMarkup(container) {
  const doc = container.ownerDocument;
  if (doc?.head && container.getRootNode?.() === doc) {
    const id = "hmb-seedance-gallery-style";
    let sheet = doc.getElementById(id);
    if (!sheet) {
      sheet = doc.createElement("style");
      sheet.id = id;
      sheet.textContent = HMB_GALLERY_STYLE;
      doc.head.append(sheet);
    }
    if (sheet.parentNode === doc.head && sheet.textContent === HMB_GALLERY_STYLE && !sheet.disabled) {
      return HMB_GALLERY_MARKUP;
    }
  }
  return `<style>${HMB_GALLERY_STYLE}</style>${HMB_GALLERY_MARKUP}`;
}

function hmbSeedanceGalleryWidget(container, initialProps, full = false) {
  const previous = container.__hmbSeedanceGallery;
  if (previous?.root.parentNode === container) {
    previous.update(initialProps);
    return previous;
  }
  previous?.cleanup();
  const doc = container.ownerDocument, win = doc.defaultView;
  const root = doc.createElement("section");
  root.className = "hmb-video-gallery nodrag nopan";
  root.setAttribute("aria-label", "생성 영상 모아보기");
  // XYFlow's permanently hidden, separately keyed measurement row only
  // needs the container-unit height. It must not play media, listen for
  // preview events, or compete with the visible gallery for recovery.
  const sizing = container.closest(".absolute.left-0.right-0.pointer-events-none");
  const markup = hmbGalleryMarkup(container);
  if (!full && sizing?.style.visibility === "hidden" && markup === HMB_GALLERY_MARKUP &&
      container.matches(".widget-container")) {
    root.setAttribute("aria-hidden", "true");
    container.replaceChildren(root);
    const layout = galleryLayout(container);
    let latest = initialProps, promoted = null;
    const sizeOnly = { root, update(props) {
      if (promoted) return promoted.update(props);
      latest = props;
      if (container.__hmbSeedanceGallery === sizeOnly) layout.apply();
    }, cleanup() {
      if (promoted) return promoted.cleanup();
      if (container.__hmbSeedanceGallery !== sizeOnly) return;
      delete root.__hmbOpenSizingGallery;
      layout.restore();
      root.remove();
      delete container.__hmbSeedanceGallery;
    } };
    // Very short restored nodes can have no painted row. Their header
    // must still open the full board, with the most recent command owner.
    root.__hmbOpenSizingGallery = () => {
      if (container.__hmbSeedanceGallery !== sizeOnly || !root.isConnected) return null;
      sizeOnly.cleanup();
      promoted = hmbSeedanceGalleryWidget(container, latest, true);
      return promoted.root;
    };
    container.__hmbSeedanceGallery = sizeOnly;
    hmbSeedanceNodeRoot(container)?.dispatchEvent(new win.Event("hmb-gallery-change"));
    return sizeOnly;
  }
  root.innerHTML = markup;
  container.replaceChildren(root);
  const q = selector => root.querySelector(selector);
  const rail = q("[data-gallery-rail]"), status = q("[role=status]");
  const layout = galleryLayout(container);
  const node = hmbSeedanceNodeRoot(container);
  const board = q("[data-gallery-board]"), expand = q("[data-gallery-expand]");
  const heading = q("header"), track = q("[data-gallery-track]");
  const count = q("[data-gallery-count]");
  const surface = q("[data-gallery-player]"), empty = q("[data-gallery-empty]");
  const activity = q("[data-gallery-activity]");
  // The inline progress panel stays mounted, including while the modal
  // borrows the one decoder. Only the board can show a sibling's activity.
  const boardTrack = track.cloneNode(false), boardActivity = activity.cloneNode(true);
  const boardEmpty = empty.cloneNode(true);
  boardTrack.append(boardActivity, q("[data-gallery-idle]"), boardEmpty);
  const isExpanded = () => boardTrack.parentNode === board;
  const sequence = q("[data-gallery-sequence]");
  const viewer = q("[data-gallery-viewer]"), player = q("video"), missing = q("[data-gallery-missing]");
  const inlineRemove = q("[data-gallery-inline-remove]");
  // These controls move with the player between inline and expanded views.
  const removeButtons = root.querySelectorAll("[data-gallery-remove]");
  const navButtons = viewer.querySelectorAll("[data-gallery-nav]");
  const playerName = viewer.querySelector("strong"), playerIndex = q("[data-gallery-index]");
  const previewReport = q("[data-gallery-preview]"), reasonLabel = q("[data-gallery-reason]");
  // Decoder errors belong to this local URL, never to a replacement or a new runtime.
  const playbackErrors = new Map();
  const report = q("[data-gallery-report]"), submit = q("[data-gallery-submit]");
  const cards = new Map(), positions = new Map(), retired = new Set();
  const boardPositions = new Map();
  let resumeInline = "", playbackRevision = 0;
  let firstFrame = null;
  let props = initialProps, runtime = "", revision = -1, items = [], activeId = "";
  let pending = null, confirmation = null, disposed = false, autoplayRequested = false;
  let overdueReport = null;
  let ticker = 0, currentActivity = null, supersededRecovery = null, pendingPreviewId = "";
  const headerPreview = () => visibleGalleryPreview(node);
  const paintPanel = (activity, header, other) => {
    const q = selector => activity.querySelector(selector);
    const modal = activity === boardActivity;
    // A late header echo can still offer retrieval for a different job in
    // the same phase. A live gallery snapshot owns the steps and clock.
    const live = currentActivity?.live === true;
    const preview = !live && !other && (!currentActivity || currentActivity.phase === header?.phase) ? header : null;
    const publication = PUBLICATION_STATUS_LABELS.get(preview?.publication);
    const value = currentActivity || other?.activity || {};
    const color = SHOT_THEME[(other || peer).slot]?.rgb;
    activity.style.borderColor = modal && color ? "rgb("+color+")" : "";
    const hasItems = modal ? items.length : peer.rows.length;
    const state = publication ? [publication, preview.publication === "failed" ? "실패" : "게시"]
      : HMB_GALLERY_PHASES.get(value.phase || (preview?.retrieve && preview.phase));
    const savedWait = !live && !publication && value.saved_wait === true &&
      ["queued","running","submission_unknown","timed_out","cancelled_locally"].includes(value.phase);
    activity.toggleAttribute("data-saved-wait", savedWait && !!hasItems);
    setElementFlag(activity, "hidden", !state);
    activity.toggleAttribute("data-publication", !!publication && !!hasItems && !preview?.retrieve);
    const canRetrieve = preview?.retrieve && modal === isExpanded();
    let retrieve = q("[data-gallery-retrieve]");
    if (!state || !canRetrieve) retrieve?.remove();
    if (!state) return;
    const [label, kind] = state, held = Boolean(publication) || kind === "확인" || kind === "실패";
    setElementAttribute(activity, "data-kind", kind);
    const savedLabel = value.phase === "submission_unknown" ? "이전 요청 · 접수 미확인" : "이전 작업 · 상태 확인 필요";
    setElementText(q("[data-activity-phase]"), savedWait ? savedLabel : preview?.saving ? "영상 저장 실패" : label);
    const shot = publication ? "Kling" : text(value.shot, 160) || (value.mode === "Only" ? "Only" : "현재 작업");
    const model = [text(value.model, 48), text(value.mode, 32)].filter(s => s && s !== shot).join(" · ");
    for (const [field, content] of [["shot", shot], ["model", model]]) {
      const el = q(`[data-activity-${field}]`);
      setElementAttribute(el, "title", content);
      setElementText(el, content);
    }
    const steps = q("[data-activity-steps]"), note = q("[data-activity-note]");
    setElementFlag(steps, "hidden", savedWait || held || preview?.retrieve);
    setElementFlag(note, "hidden", !steps.hidden);
    const modelIssue = value.phase === "failed" && value.model === "Seedance 2.6" && !preview?.retrieve && !publication
      ? HMB_GALLERY_SEEDANCE_26_ISSUES.get(value.model_issue) : "";
    const detail = savedWait ? "설정은 편집할 수 있습니다. 기존 작업 결과를 확인해 주세요."
      : publication ? "로컬 저장 완료" : modelIssue || galleryFailureMessage(preview?.detail,
      kind === "실패" ? "작업 상태에서 오류 내용을 확인하세요." : "다시 생성하기 전에 기존 작업을 확인하세요.");
    setElementText(note, detail);
    setElementAttribute(note, "title", detail);
    if (canRetrieve) {
      if (!retrieve) {
        retrieve = doc.createElement("button");
        retrieve.type = "button";
        retrieve.setAttribute("data-gallery-retrieve", "");
        activity.append(retrieve);
      }
      retrieve.disabled = preview.disabled;
      retrieve.setAttribute("aria-busy", String(preview.pending));
      setElementText(retrieve, preview.label);
      retrieve.onclick = () => {
        if (!disposed && retrieve.isConnected && !retrieve.disabled && headerPreview() === preview) preview.retrieve();
      };
    }
    for (const step of steps.children) {
      if (step.textContent === kind) setElementAttribute(step, "aria-current", "step");
      else step.removeAttribute("aria-current");
    }
    const elapsed = savedWait ? 0 : boundedInteger(value.elapsed_seconds, {max:604800});
    const start = !savedWait && Number.isSafeInteger(value.started_at_ms) ? value.started_at_ms : 0;
    const clock = q("[data-activity-clock]");
    const timed = start > 0 && start <= Date.now() && Date.now() - start <= 604800000;
    const tick = () => {
      const seconds = timed && !held ? Math.max(elapsed, Math.floor((Date.now()-start)/1000)) : elapsed;
      setElementText(clock, elapsed || (timed && !held) ? elapsedLabel(seconds) : "");
    };
    tick();
    return timed && !held ? tick : null;
  };
  const paintActivity = (projecting = false, measured) => {
    if (ticker) { win.clearInterval(ticker); ticker = 0; }
    const visible = projecting ? null : measured === undefined ? headerPreview() : measured;
    if (node) node.__hmbGalleryPreviewOwner = visible?.owner;
    // The gallery may finish before the old header unmounts. Never revive
    // that particular recovery action over a successfully saved result.
    if (currentActivity?.live === true && visible?.retrieve) supersededRecovery = visible.owner;
    else if (currentActivity || visible?.owner !== supersededRecovery) supersededRecovery = null;
    const header = visible?.owner === supersededRecovery ? null : visible;
    const other = isExpanded() && !currentActivity && !header?.publication && !header?.retrieve
      ? sharedPeers().find(p => p !== peer && p.activity?.phase && !p.activity.saved_wait) : null;
    const inlineTick = paintPanel(activity, header, null);
    const boardTick = isExpanded() && paintPanel(boardActivity, header, other);
    if ((inlineTick || boardTick) && (isExpanded() || win.getComputedStyle(root).visibility !== "hidden")) {
      ticker = win.setInterval(() => { inlineTick?.(); if (boardTick) boardTick(); }, 1000);
    }
  };
  const arrows = [...root.querySelectorAll("[data-gallery-shift]")];
  const canvasRoot = () => root.closest(".react-flow__viewport") || node || root;
  // A generator owns its inactive shot runtimes. The expanded board borrows
  // their display data and keeps each command and receipt with its owner.
  const peer = root.__hmbGalleryPeer = { canvas:canvasRoot, slot:0, rows:[],
    runtime:() => runtime, props:() => props, active:() => !disposed && root.isConnected };
  const shotPeers = new Map();
  const ownerOf = item => item?.owner || peer;
  const canUse = item => {
    const source = ownerOf(item);
    return !track.hasAttribute("data-await-shot") && source.active() && source.runtime() === item?.runtime && !source.props().disabled;
  };
  const sharedPeers = () => {
    if (peer.scoped) return [peer, ...shotPeers.values()];
    // Older engines expose each slot as a separate widget on the canvas.
    const canvas = canvasRoot();
    return Array.from(canvas.querySelectorAll(".hmb-video-gallery"), el => el.__hmbGalleryPeer)
      .filter(source => source?.active() && !source.scoped && source.canvas() === canvas
        && !(peer.channel && source.channel && source.channel !== peer.channel));
  };
  // A duplicate saved card can have a stale empty star. Share the receipt
  // without changing which generator owns playback, removal or frame drops.
  const reportedIds = new Set();
  const isReported = item => item.reported || reportedIds.has(item.id);
  const galleryRows = () => {
    reportedIds.clear();
    if (!isExpanded()) return peer.rows;
    const unique = new Map();
    for (const source of sharedPeers()) {
      for (const item of source.rows) {
        if (item.reported) reportedIds.add(item.id);
        if (!unique.has(item.id) || source === peer) unique.set(item.id,item);
      }
    }
    return [...unique.values()].sort((a,b) => b.savedAt-a.savedAt);
  };
  const syncPeers = event => {
    const source = event.detail;
    if (disposed || peer.scoped || !source || source === peer || (!board.open && !pending && !overdueReport)) return;
    const ticket = pending || overdueReport;
    const target = ticket || confirmation;
    const retired = target?.owner === source && (source.removed || target.runtime !== source.runtime());
    // Cleanup can run after removal from the canvas. Match only the exact
    // former peer, never a replacement with the same card or slot.
    if (source.canvas?.() !== canvasRoot() && !retired
        && !(source.removed && items.some(item => item.owner === source))) return;
    if (retired) {
      finish();
      dismiss();
      feedback(ticket?.action === "submit_report"
        ? "로동보고 결과를 확인할 수 없습니다. 다시 제출하기 전에 보고 내역을 확인하세요."
        : !ticket || ticket.action === "preview_report" ? "보고 대상을 다시 확인하세요."
        : "응답을 확인하지 못했습니다. 처리 상태를 확인하세요.");
      if (!board.open) syncButtons();
    }
    if (board.open) renderRows();
    if (!retired && ticket?.owner === source) {
      receive(source.result, source);
      syncButtons();
    }
  };
  doc.addEventListener("hmb-gallery-peers",syncPeers);
  const notifyPeers = () => doc.dispatchEvent(new win.CustomEvent("hmb-gallery-peers",{detail:peer}));

  // The last user-adjusted rectangle belongs to the canvas, so entering
  // through another node uses the same window. Clamp after a viewport change.
  const placeBoard = rect => {
    const maxW = Math.max(1,win.innerWidth-16), maxH = Math.max(1,win.innerHeight-32);
    const width = Math.min(maxW,Math.max(480,rect.width));
    const height = Math.min(maxH,Math.max(320,rect.height));
    const left = Math.max(8,Math.min(rect.left,win.innerWidth-width-8));
    const top = Math.max(8,Math.min(rect.top,win.innerHeight-height-8));
    Object.assign(board.style,{margin:"0",inset:"auto",width:width+"px",height:height+"px",left:left+"px",top:top+"px"});
    canvasRoot().__hmbGalleryRect = {left,top,width,height};
  };
  const fitBoard = () => {
    const rect = canvasRoot().__hmbGalleryRect;
    if (board.open && rect) placeBoard(rect);
  };
  const resizeEvents = new win.AbortController();
  win.addEventListener("resize",fitBoard,{signal:resizeEvents.signal});
  for (const dir of ["n","s","w","e","nw","ne","sw","se"]) {
    const grip = doc.createElement("div"), edge = dir.length === 1;
    grip.dataset.galleryResize = dir;
    grip.style.cursor = dir+"-resize";
    for (const [side,key] of [["n","top"],["s","bottom"],["w","left"],["e","right"]]) {
      if (dir.includes(side)) grip.style[key]="0";
      else if (edge && /[ns]/.test(side) !== /[ns]/.test(dir)) grip.style[key]="12px";
    }
    if (/[we]/.test(dir)) grip.style.width=edge?"7px":"13px";
    if (/[ns]/.test(dir)) grip.style.height=edge?"7px":"13px";
    board.append(grip);
  }
  let gesture;
  board.addEventListener("pointerdown", event => {
    const dir = event.target.dataset.galleryResize;
    if (event.button || !event.isPrimary || event.target.closest("button") ||
        (!dir && !heading.contains(event.target))) return;
    event.preventDefault();
    gesture = {dir, id:event.pointerId, x:event.clientX, y:event.clientY, box:board.getBoundingClientRect()};
    board.setPointerCapture(event.pointerId);
  });
  board.addEventListener("pointermove", event => {
    if (!gesture || event.pointerId !== gesture.id) return;
    const {dir,box,x,y} = gesture, dx=event.clientX-x, dy=event.clientY-y;
    if (!dir) return placeBoard({left:box.left+dx,top:box.top+dy,width:box.width,height:box.height});
    const left=dir.includes("w") ? Math.max(8,Math.min(box.right-480,box.left+dx)) : box.left;
    const top=dir.includes("n") ? Math.max(8,Math.min(box.bottom-320,box.top+dy)) : box.top;
    const right=dir.includes("e") ? Math.min(win.innerWidth-8,box.right+dx) : box.right;
    const bottom=dir.includes("s") ? Math.min(win.innerHeight-8,box.bottom+dy) : box.bottom;
    placeBoard({left,top,width:right-left,height:bottom-top});
  });
  board.addEventListener("lostpointercapture", () => {gesture=null;});
  const syncArrows = () => {
    setElementFlag(arrows[0], "disabled", rail.hidden || rail.scrollTop < 1);
    setElementFlag(arrows[1], "disabled", rail.hidden || rail.scrollTop + rail.clientHeight >= rail.scrollHeight - 1);
  };
  const fit = () => { if (board.open) syncArrows(); };
  let boardTop = 0, selectedId = "";
  const requestId = () => Array.from(win.crypto.getRandomValues(new Uint8Array(16)),
    n => n.toString(16).padStart(2, "0")).join("");
  let expansion = null;
  const syncBoardShots = () => {
    if (disposed || !peer.scoped || !peer.channel || !runtime || props.disabled || typeof props.onChange !== "function") return;
    // A frame drag temporarily closes the dialog and can dispatch a command
    // after returning the player inline. Keep its owner until the receipt.
    const open = isExpanded();
    if (open === Boolean(expansion) || (!open && pending)) return;
    const command = {schema:HMB_SEEDANCE_GALLERY_ACTION, action:open ? "expand" : "collapse",
      runtime_id:runtime, request_id:requestId(), channel:peer.channel, slot:peer.slot};
    expansion = open ? command : null;
    const failed = () => {
      if (!disposed && expansion === command) feedback("다른 샷의 영상을 불러오지 못했습니다. 다시 열어 주세요.");
    };
    try {
      Promise.resolve(props.onChange(command)).then(result => {
        if (hmbSeedanceDispatchRejected(result)) failed();
      }, failed);
    } catch { failed(); }
  };
  const setBoard = open => {
    if (open && track.hasAttribute("data-await-shot")) return;
    if (open === isExpanded() || (open && (disposed || report.open))) return;
    if (open) {
      const current = byId(selectedId) || byId(peer.latestId) || peer.rows[0];
      resumeInline = player.paused ? "" : activeId;
      remember();
      inlineRemove.hidden = true;
      boardTrack.append(rail, viewer);
      viewer.insertBefore(surface, viewer.firstChild);
      surface.hidden = false;
      viewer.hidden = !current;
      boardEmpty.hidden = !!current;
      board.append(heading, boardTrack);
      board.showModal();
      fitBoard();
      if (activeId && boardPositions.has(activeId)) restore();
      renderRows();
      if (current && activeId !== current.id) show(current,false);
      rail.scrollTop = boardTop;
    } else {
      boardTop = rail.scrollTop;
      selectedId = activeId;
      closeViewer();
      board.close();
      boardTrack.remove();
      root.insertBefore(heading,track);
      root.insertBefore(viewer,board);
      viewer.hidden = true;
      track.insertBefore(surface,inlineRemove);
      track.append(rail);
      dockHeading();
      if (!disposed) renderRows();
      resumeInline = "";
    }
    setElementText(expand,open ? "닫기" : "크게 보기");
    syncArrows();
    if (open) expand.focus({preventScroll:true});
    if (open) syncBoardShots();
    else if (expansion) win.queueMicrotask(syncBoardShots);
  };
  board.addEventListener("cancel", event => { event.preventDefault(); setBoard(false); });
  // Shared across independent widget modules, scoped to this single node.
  const row = root.closest('[data-parameter-name="HMB_SEEDANCE_GALLERY"]');
  const stack = row?.closest("[data-stack-row]");
  const notify = () => node?.dispatchEvent?.(new win.Event("hmb-gallery-change"));
  // Keep only verified posters from this runtime, never a second video
  // decoder or a second owner for recovery, delete and publication actions.
  const posters = new Map();
  let poster = null;
  const rememberPoster = source => {
    const latest = source.rows.find(item => item.id === source.latestId) || source.rows[0];
    if (source.scope && latest?.thumbnail_url && !latest.unavailable && !source.activity?.phase)
      posters.set(source.slot, {scope:source.scope, id:latest.id, url:latest.thumbnail_url});
    else posters.delete(source.slot);
  };
  const awaitTarget = target => {
    // Reassigning a catalog slot can keep both channel and gallery runtime.
    // Only the immutable shot scope distinguishes the old and new owners.
    const same = target?.scope && ((!target.channel && !target.runtime) ||
      (target.channel === peer.channel && target.runtime === runtime));
    const waiting = Boolean(target && (!same || target.slot !== peer.slot || target.scope !== peer.scope));
    track.toggleAttribute("data-await-shot",waiting);
    boardTrack.toggleAttribute("data-await-shot",waiting);
    heading.toggleAttribute("data-await-shot",waiting);
    if (waiting && !root.closest(".absolute.pointer-events-none")) {
      const jump = node?.querySelector(".hmb-seedance-shot [data-gallery-jump]");
      if (jump && !jump.hidden) {
        setElementText(jump,"▦  전환 중…");
        setElementFlag(jump,"disabled",true);
      }
    }
    if (waiting && !player.paused) player.pause();
    const cached = waiting && same && target.runtime && target.id && posters.get(target.slot);
    const latest = isExpanded() && !waiting && !currentActivity && inlineResult();
    const url = latest && !unavailable(latest) ? latest.thumbnail_url
      : cached && cached.scope === target.scope && cached.id === target.id && !isExpanded() ? cached.url : "";
    if (poster && poster.src !== url) { poster.remove(); poster = null; }
    if (!poster && url) {
      poster = doc.createElement("img");
      poster.setAttribute("data-shot-poster","");
      poster.alt = "";
      poster.src = url;
      track.append(poster);
    }
    return waiting;
  };
  root.__hmbGalleryTarget = target => {
    const waiting = track.hasAttribute("data-await-shot");
    if (!awaitTarget(target) && waiting) syncActivity();
  };
  // Gallery revisions may arrive before the header commits the last click.
  // Keep the paused frame in the inert form and apply only the final source.
  // A rollback or header removal must also release the hold without a resize.
  let revealStack = null;
  const revealObserver = stack && win.MutationObserver ? new win.MutationObserver(() => {
    if (revealStack?.getAttribute("data-hmb-generator-stack") === "switching") return;
    revealObserver.disconnect();
    revealStack = null;
    if (disposed || !root.isConnected) return;
    if (isExpanded()) notify();
    else syncActivity();
  }) : null;
  let initialActivityPending = false;
  const syncActivity = (_event, measured) => {
    initialActivityPending = false;
    const switching = stack?.closest('[data-hmb-generator-stack="switching"]') || null;
    if (revealObserver && switching !== revealStack) {
      // A fresh visible update in the same turn already handles the reveal.
      revealObserver.disconnect();
      revealStack = switching;
      if (switching) revealObserver.observe(switching, {
        attributes:true, attributeFilter:["data-hmb-generator-stack"]
      });
    }
    const target = (switching || stack?.closest("[data-hmb-generator-stack]"))?.__hmbGalleryTarget;
    if (awaitTarget(target)) return;
    if (revealObserver && switching?.hasAttribute("data-hmb-generator-hold") && !board.open) return;
    paintActivity(Boolean(switching && target), measured);
    setElementAttribute(root, "data-summary", [activity.hidden ? "" : q("[data-activity-phase]").textContent,"영상 "+peer.rows.length+"개"].filter(Boolean).join(" · "));
    setElementFlag(empty, "hidden", peer.rows.length || !activity.hidden);
    if (isExpanded()) setElementFlag(boardEmpty, "hidden", items.length);
    else syncInline();
    notify();
  };
  node?.addEventListener("hmb-gallery-preview", syncActivity);
  // The editor also mounts an invisible copy to measure the same widget.
  // Dock only between adjacent live stack rows; keep a standalone heading
  // on older hosts and during collapse, remount or virtualization.
  const bar = doc.createElement("div");
  bar.className = "hmb-gallery-output-bar nodrag nopan";
  let observedOutput;
  const dockHeading = () => {
    if (disposed || !stack) return;
    const previous = stack.previousElementSibling;
    if (previous !== observedOutput) {
      portObserver?.disconnect();
      observedOutput = previous;
      if (previous) portObserver?.observe(previous, { childList:true, subtree:true });
    }
    const output = previous?.querySelector(':scope[data-stack-row] > [data-parameter-name="VIDEO_OUT"]');
    const port = output?.querySelector('.react-flow__handle.source[data-handleid="VIDEO_OUT"]');
    const dock = port && hmbSeedanceNodeRoot(output) === node && !output.closest("[data-handle-param]");
    if (dock && bar.parentNode !== output) output.append(bar);
    if (!dock && bar.parentNode) bar.remove();
    root.toggleAttribute("data-gallery-docked", !!dock);
    // Frame dragging can temporarily close the dialog without ending board mode.
    if (isExpanded()) return;
    if (dock && heading.parentNode !== bar) bar.append(heading);
    if (!dock && heading.parentNode !== root) root.insertBefore(heading, track);
  };
  const portObserver = stack && win.MutationObserver ? new win.MutationObserver(dockHeading) : null;
  const dockObserver = stack && win.MutationObserver ? new win.MutationObserver(dockHeading) : null;
  if (stack?.parentElement) dockObserver?.observe(stack.parentElement, { childList:true });
  bar.addEventListener("pointerdown", event => event.stopPropagation());
  bar.addEventListener("click", event => {
    if (event.target.closest("button") !== expand || disposed) return;
    event.stopPropagation();
    setBoard(true);
  });
  root.__hmbGalleryExpand = expand;
  dockHeading();
  const rowObserver = row && win.ResizeObserver ? new win.ResizeObserver(notify) : null;
  rowObserver?.observe(row);
  const observer = win.ResizeObserver ? new win.ResizeObserver(fit) : null;
  observer?.observe(rail);
  rail.addEventListener("scroll", syncArrows, {passive:true});
  const byId = id => items.find(item => item.id === id);
  const title = item => [item.model, item.label].filter(Boolean).join(" · ");
  const unavailable = item => item?.unavailable || playbackErrors.has(item?.id);
  // Use the original file for every selection, including after a decode error.
  const playbackUrl = item => unavailable(item) ? "" : item?.video_url || "";
  const playable = item => !!playbackUrl(item) && !(activeId === item.id && player.error
    && player.getAttribute("src") === item.video_url);
  const mediaReason = item => playbackErrors.get(item.id)?.message || item.reason ||
    (unavailable(item) ? "로컬 영상을 읽을 수 없습니다. 원본 파일을 확인하세요." : "로컬 영상 확인 중입니다.");
  const feedback = message => {
    setElementText(status, message);
    status.title = message;
    if (report.open) setElementText(report.querySelector("p"), message);
  };
  const finish = (ok = false) => {
    if (!ok && pending?.drop) win.__hmbCancelImageCanvasDrop?.(pending.drop);
    if (pending) win.clearTimeout(pending.timer);
    pending = null;
    if (expansion && !isExpanded()) win.queueMicrotask(syncBoardShots);
  };
  const dismiss = () => {
    confirmation = null;
    overdueReport = null;
    submit.hidden = true;
    report.close();
    delete report.dataset.id;
    setElementText(q("[data-gallery-target]"), "");
    setElementText(report.querySelector("p"), "");
  };
  const remember = () => {
    if (!firstFrame && byId(activeId) && player.currentSrc === player.getAttribute("src")
        && player.readyState >= 1 && !player.error && Number.isFinite(player.currentTime)) {
      const position = { url: player.getAttribute("src"), time: player.ended ? 0 : player.currentTime };
      (isExpanded() ? boardPositions : positions).set(activeId, position);
    }
    player.pause();
  };
  // A modal dialog makes everything behind it inert. Suspend the board
  // without unmounting the player, so cancelling a drag keeps the exact seek.
  let dragging = null;
  let framePress = null, frameBodyClick = false, suppressFrameClick = false;
  const micros = seconds => Math.round(seconds * 1000000);
  function playableFrame() {
    const item = byId(activeId);
    return !disposed && !firstFrame && !pending && canUse(item) && !ownerOf(item).props().locked && typeof ownerOf(item).props().onChange === "function"
      && !report.open && playable(item) && item.video_url === player.currentSrc
      && item.video_url === player.getAttribute("src") && !player.hidden && !player.error
      && player.readyState >= 2 && !player.seeking && Number.isFinite(player.duration) && player.duration > 0
      && player.currentTime >= 0 && player.currentTime <= player.duration;
  }
  function syncFrameDrag() {
    if (framePress && (!playableFrame() || framePress.id !== activeId
        || framePress.owner !== ownerOf(byId(activeId)) || framePress.source !== player.currentSrc)) endFrameDrag();
  }
  function releaseFramePress() {
    const press = framePress;
    if (!press) return;
    framePress = null;
    press.events.abort();
    if (press.capture?.hasPointerCapture?.(press.pointerId))
      press.capture.releasePointerCapture(press.pointerId);
  }
  // A pointer drag can leave the modal without exporting a native video URL.
  // Start on the first deliberate movement, including a fast single move.
  player.draggable = false;
  player.addEventListener("pointerdown", event => {
    if (dragging || !event.isPrimary || event.button !== 0) return;
    releaseFramePress();
    frameBodyClick = false;
    suppressFrameClick = false;
    if (event.pointerType !== "mouse" || doc.fullscreenElement) return;
    const bounds = player.getBoundingClientRect();
    if (event.clientY >= bounds.bottom - Math.min(72, bounds.height * 0.45)) return;
    frameBodyClick = true;
    if (!playableFrame()) return;
    const press = framePress = { id:activeId, owner:ownerOf(byId(activeId)), source:player.currentSrc, pointerId:event.pointerId,
      x:event.clientX, y:event.clientY, downAt:event.timeStamp, events:new win.AbortController() };
    const options = { capture:true, signal:press.events.signal };
    const cancel = () => endFrameDrag();
    win.addEventListener("pointermove", move => {
      if (move.pointerId !== press.pointerId) return;
      if (!(move.buttons & 1)) return cancel();
      if (!dragging) {
        if (Math.hypot(move.clientX - press.x, move.clientY - press.y) < 5) return;
        suppressFrameClick = true;
        if (!beginFrameDrag(press)) return cancel();
      }
      move.preventDefault();
      move.stopPropagation();
      dragging.ghost.style.transform = `translate3d(${move.clientX+12}px,${move.clientY+14}px,0)`;
    }, options);
    win.addEventListener("pointerup", up => {
      if (up.pointerId !== press.pointerId || up.button !== 0) return;
      if (!dragging) {
        // A stationary long press should not toggle playback on release.
        if (up.timeStamp - press.downAt >= 200) suppressFrameClick = true;
        return releaseFramePress();
      }
      up.preventDefault();
      up.stopPropagation();
      frameDrop(up);
    }, options);
    win.addEventListener("pointercancel", e => { if (e.pointerId === press.pointerId) cancel(); }, options);
    win.addEventListener("keydown", e => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      e.stopPropagation();
      cancel();
    }, options);
    win.addEventListener("blur", cancel, {signal:press.events.signal});
  }, true);
  player.addEventListener("click", event => {
    if (!frameBodyClick || !event.detail) return;
    // Two quick play/pause clicks must not trigger Chromium's delayed
    // full-screen transition or toggle the player a second time.
    event.preventDefault();
    event.stopImmediatePropagation();
    if (suppressFrameClick || player.hidden || !playable(byId(activeId))) return;
    if (player.paused) player.play()?.catch(() => {});
    else player.pause();
  }, true);
  player.addEventListener("dblclick", event => {
    if (!frameBodyClick) return;
    event.preventDefault();
    event.stopImmediatePropagation();
  }, true);
  function beginFrameDrag(press) {
    const viewport = container.closest(".react-flow__viewport");
    const pane = viewport?.closest(".react-flow__pane"), canvas = pane?.closest(".react-flow");
    if (!canvas || !playableFrame() || activeId !== press.id || player.currentSrc !== press.source) return false;
    player.pause();
    // A small local preview follows the pointer. The SDK decodes the source
    // at the frozen time only after a valid drop, never from this thumbnail.
    const ghost = doc.createElement("canvas");
    ghost.width = 128;
    ghost.height = Math.min(134, Math.max(40, Math.round(128 * player.videoHeight / (player.videoWidth || 1))));
    ghost.style.cssText = "position:fixed;left:0;top:0;pointer-events:none;z-index:2147483647;opacity:.85;border-radius:6px;border:1px solid #f4a6d1;background:#101827;box-shadow:0 3px 12px #0008";
    ghost.setAttribute("aria-hidden","true");
    ghost.setAttribute("data-hmb-frame-ghost","");
    try { ghost.getContext("2d")?.drawImage(player,0,0,ghost.width,ghost.height); } catch {}
    dragging = {canvas,viewport,pane,ghost,expanded:board.open,id:activeId,runtime,
      source:player.currentSrc,time:micros(player.currentTime),duration:micros(player.duration)};
    if (board.open) { board.setAttribute("data-frame-dragging", ""); board.close(); }
    doc.body.append(ghost);
    try {
      canvas.setPointerCapture(press.pointerId);
      press.capture = canvas;
      canvas.addEventListener("lostpointercapture", e => {
        if (e.target === canvas && e.pointerId === press.pointerId) endFrameDrag();
      }, {signal:press.events.signal});
    } catch { /* Window listeners cover hosts without capture support. */ }
    return true;
  }
  function endFrameDrag(restorePlayer = true) {
    releaseFramePress();
    if (!dragging) return;
    const { ghost, expanded } = dragging;
    dragging = null;
    ghost.remove();
    board.removeAttribute("data-frame-dragging");
    if (restorePlayer && !disposed && root.isConnected && expanded && !board.open) board.showModal();
  }
  function frameDrop(event) {
    const d = dragging;
    const target = doc.elementFromPoint(event.clientX,event.clientY);
    if ((target !== d.pane && target !== d.viewport)
        || container.closest(".react-flow__viewport") !== d.viewport
        || d.viewport.closest(".react-flow__pane") !== d.pane || d.pane.closest(".react-flow") !== d.canvas
        || !playableFrame() || !player.paused || activeId !== d.id || runtime !== d.runtime
        || player.currentSrc !== d.source || micros(player.currentTime) !== d.time
        || micros(player.duration) !== d.duration) return endFrameDrag();
    const transform = win.getComputedStyle(d.viewport).transform;
    const matrix = new win.DOMMatrixReadOnly(transform === "none" ? undefined : transform);
    if (!matrix.is2D || matrix.b || matrix.c || matrix.a <= 0 || matrix.d <= 0) return endFrameDrag();
    const bounds = d.viewport.getBoundingClientRect();
    const x = (event.clientX - bounds.left) / matrix.a, y = (event.clientY - bounds.top) / matrix.d;
    if (![x,y].every(v => Number.isFinite(v) && Math.abs(v) <= 1000000)) return endFrameDrag();
    const source = byId(d.id);
    endFrameDrag(false);
    if (d.expanded) {
      // An explicit frame drop keeps that frame for the same inline result.
      if (inlineResult()?.id === d.id) {
        positions.set(d.id, {url:d.source, time:player.currentTime});
        resumeInline = "";
      }
      setBoard(false);
    }
    send("frame_to_loader", source, { canvas: d.canvas, x, y, time: d.time, duration: d.duration });
  }
  for (const type of ["loadeddata","canplay","seeked","seeking","emptied","play","error"]) {
    player.addEventListener(type, () => {
      if (dragging && ["seeking","emptied","play","error"].includes(type)) endFrameDrag();
      syncFrameDrag();
    });
  }
  const resetSelection = () => {
    playbackRevision++;
    endFrameDrag(false);
    remember();
    clearFirstFrame();
    inlineRemove.hidden = true;
    sequence.setAttribute("aria-pressed", "false");
    activeId = "";
    autoplayRequested = false;
  };
  const closeViewer = () => {
    resetSelection();
    player.removeAttribute("poster");
    if (player.hasAttribute("src")) { player.removeAttribute("src"); player.load(); }
  };
  const syncReportButton = (button, item) => {
    const reported = isReported(item);
    const hint = !playable(item) ? mediaReason(item)
      : reported ? "로동보고 접수됨" : item.can_report ? "로동보고" : item.reason || "보고할 수 없는 영상입니다.";
    setElementFlag(button, "disabled", !canUse(item) || pending || reported || !item.can_report || !playable(item));
    setElementAttribute(button, "aria-pressed", String(reported));
    setElementAttribute(button, "aria-label", hint);
    setElementAttribute(button, "title", hint);
  };
  const syncCardNote = ({note, image, ready, blocked}) => {
    setElementFlag(note, "hidden", ready && !image.hidden);
    setElementText(note, ready ? "미리보기 없음" : blocked ? "영상 확인 불가" : "영상 확인 중");
  };
  const syncButtons = () => {
    if (dragging && !playableFrame()) endFrameDrag();
    syncFrameDrag();
    if (isExpanded()) for (const item of items) {
      const card = cards.get(item.id);
      const active = activeId === item.id;
      if (card.active !== active) {
        card.active = active;
        card.element.setAttribute("aria-current", String(active));
      }
      const blocked = unavailable(item), ready = playable(item);
      if (card.ready === ready && card.blocked === blocked) continue;
      card.ready = ready;
      card.blocked = blocked;
      card.element.toggleAttribute("data-unavailable", blocked);
      syncCardNote(card);
      setElementAttribute(card.button, "aria-label", card.name + (ready ? " 확대 재생" : " " + card.note.textContent));
    }
    const current = byId(activeId);
    const removeHint = current?.lut_in_use ? "Color LUT 편집에 사용 중인 영상입니다." : "목록에서 삭제 (원본 보존)";
    for (const button of removeButtons) {
      setElementFlag(button, "disabled", !canUse(current) || pending || current?.lut_in_use);
      setElementAttribute(button, "title", removeHint);
      const name = button === inlineRemove && current ? title(current) + " " : "";
      setElementAttribute(button, "aria-label", name + (current?.lut_in_use ? "삭제 불가. " + removeHint : "목록에서 삭제"));
    }
    surface.toggleAttribute("data-unavailable", unavailable(current));
    setElementFlag(inlineRemove, "hidden", !unavailable(current) || surface.hidden || surface.parentNode !== track);
    if (current) {
      if (unavailable(current)) {
        setElementFlag(player, "hidden", true);
        setElementFlag(missing, "hidden", false);
        setElementText(missing, mediaReason(current));
      }
      setElementText(playerName, title(current));
      setElementText(playerIndex, (items.indexOf(current) + 1) + " / " + items.length);
      for (const button of navButtons) setElementFlag(button, "disabled", items.length < 2);
      setElementFlag(sequence, "disabled", items.length < 2 || !playable(current));
      if (sequence.disabled) setElementAttribute(sequence, "aria-pressed","false");
      syncReportButton(previewReport, current);
      const reason = !current.can_report && !isReported(current) ? current.reason : "";
      setElementText(reasonLabel, reason);
      setElementFlag(reasonLabel, "hidden", !reason || !playable(current));
    }
    if (confirmation && !playable(byId(confirmation.id))) dismiss();
    setElementFlag(submit, "disabled", pending || !confirmation || !canUse(byId(confirmation.id)));
  };
  const playSelected = () => {
    const revision = playbackRevision;
    if (!autoplayRequested || disposed || report.open || surface.hidden || track.hasAttribute("data-await-shot")) return;
    player.play()?.catch(() => {
      if (!disposed && revision === playbackRevision && player.paused && !player.error) {
        autoplayRequested = false;
        missing.hidden = false;
        setElementText(missing, "재생 버튼을 눌러 영상을 재생하세요.");
      }
    });
  };
  function clearFirstFrame() {
    if (!firstFrame) return;
    firstFrame.cover.remove();
    win.clearTimeout(firstFrame.timer);
    firstFrame = null;
  }
  // A cold HEVC MOV decoder can paint corrupt blocks until the next keyframe
  // without firing an error. Seek inside the first GOP while paused, then
  // rewind the same original to zero before revealing it or starting audio.
  const prepareFirstFrame = (url, poster) => {
    const cover = doc.createElement(poster ? "img" : "div");
    cover.dataset.firstFrame = "";
    if (poster) { cover.alt = ""; cover.src = poster; }
    surface.append(cover);
    const request = firstFrame = {url, cover, phase:"load"};
    request.timer = win.setTimeout(() => {
      if (firstFrame !== request) return;
      clearFirstFrame();
      autoplayRequested = false;
      missing.hidden = false;
      setElementText(missing, "원본 영상이 준비되면 재생 버튼을 눌러 주세요.");
    }, 15000);
  };
  const advanceFirstFrame = event => {
    const request = firstFrame;
    if (!request || disposed || request.url !== player.currentSrc || player.error || player.seeking || player.readyState < 2) return;
    if (request.phase === "load" && event.type === "loadeddata") {
      if (player.duration > 0 && Number.isFinite(player.duration) && player.currentTime === 0) {
        request.phase = "advance";
        player.currentTime = Math.min(1/24, player.duration/2);
        return;
      }
    } else if (event.type === "seeked" && request.phase === "advance") {
      request.phase = "rewind";
      player.currentTime = 0;
      return;
    } else if (event.type !== "seeked" || request.phase !== "rewind") return;
    clearFirstFrame();
    syncFrameDrag();
    playSelected();
  };
  player.addEventListener("loadeddata", advanceFirstFrame);
  player.addEventListener("seeked", advanceFirstFrame);
  player.addEventListener("play", () => {
    if (!firstFrame || player.paused) return;
    autoplayRequested = true;
    player.pause();
  });
  const show = (item, autoplay) => {
    if (!item) return;
    playbackRevision++;
    endFrameDrag();
    remember();
    const changed = activeId !== item.id;
    // A different clip selected for playback starts at its first frame.
    // Paused comparisons and the independent inline player keep their seeks.
    if (board.open && changed && autoplay) boardPositions.delete(item.id);
    activeId = item.id;
    autoplayRequested = autoplay;
    const url = playbackUrl(item);
    missing.hidden = !!url;
    player.hidden = !url;
    if (!url) setElementText(missing, mediaReason(item));
    // Bridge the first decoded frame with this exact local result only.
    // Never reuse a previous shot's poster or open another player.
    const poster = url && item.thumbnail_url;
    if (poster) setElementAttribute(player, "poster", poster);
    else player.removeAttribute("poster");
    const reload = url !== (player.getAttribute("src") || "") || changed || player.error;
    if (reload) {
      clearFirstFrame();
      const mov = url && decodeURIComponent(new URL(url).pathname).toLowerCase().endsWith(".mov");
      player.preload = mov ? "auto" : "metadata";
      const saved = (isExpanded() ? boardPositions : positions).get(activeId);
      if (mov && !(saved?.url === url && saved.time > 0)) prepareFirstFrame(url, poster);
    }
    if (url !== (player.getAttribute("src") || "")) {
      if (url) {
        player.setAttribute("src", url);
        // Drop the old decoder synchronously before play(), including on
        // fast A → B → A changes within one turn of the event loop.
        if (board.open && changed) player.load();
      }
      else { player.removeAttribute("src"); player.load(); }
    } else if (url && (changed || player.error)) {
      // A new generation can reuse the previous output's exact local URL.
      // Reset the decoder only when the stored media identity changes.
      player.load();
    } else if (url && player.readyState >= 1) restore();
    if (board.open) viewer.hidden = false;
    syncButtons();
    if (url && !firstFrame) playSelected();
  };
  // LocalVideoGallery publishes the newest result first. Share a single
  // decoder with the expanded viewer and never restart it on status echoes.
  const inlineResult = () => peer.rows.find(item => item.id === peer.latestId) || peer.rows[0];
  const syncInline = () => {
    if (disposed || isExpanded()) return;
    const latest = inlineResult();
    setElementFlag(surface, "hidden", !latest || (!activity.hidden && !activity.hasAttribute("data-publication")
      && !activity.hasAttribute("data-saved-wait")));
    if (surface.hidden || root.closest(".absolute.pointer-events-none") || win.getComputedStyle(root).visibility === "hidden") {
      if (activeId || player.hasAttribute("src")) closeViewer();
      return;
    }
    if (activeId !== latest.id || playbackUrl(latest) !== (player.getAttribute("src") || "")) {
      show(latest, latest.id === resumeInline);
    } else if (!playbackUrl(latest)) setElementText(missing, mediaReason(latest));
  };
  const restore = () => {
    if (firstFrame || player.currentSrc !== player.getAttribute("src")) return;
    const saved = (isExpanded() ? boardPositions : positions).get(activeId);
    if (!saved || saved.url !== player.currentSrc) return;
    const time = saved.time;
    if (player.readyState && time < player.duration && time !== player.currentTime) {
      try { player.currentTime = time; } catch {}
    }
  };
  const navigate = step => {
    const index = items.findIndex(item => item.id === activeId);
    if (index >= 0 && items.length > 1) show(items[(index + step + items.length) % items.length], autoplayRequested || !player.paused);
  };
  player.addEventListener("loadedmetadata", restore);
  player.addEventListener("ended", () => {
    if (disposed || !board.open || report.open || sequence.getAttribute("aria-pressed") !== "true") return;
    const index = items.findIndex(item => item.id === activeId);
    const next = items[index + 1];
    if (index < 0 || !playable(next)) {
      sequence.setAttribute("aria-pressed", "false");
      return;
    }
    boardPositions.delete(next.id);
    show(next, true);
  });
  player.addEventListener("playing", () => {
    if (player.paused || player.currentSrc !== player.getAttribute("src")) return;
    missing.hidden = true;
    autoplayRequested = false;
  });
  player.addEventListener("error", () => {
    if (disposed || !activeId || !player.error) return;
    const item = byId(activeId);
    if (!item?.video_url || item.video_url !== player.getAttribute("src")
        || (player.currentSrc && item.video_url !== player.currentSrc)) return;
    clearFirstFrame();
    player.pause();
    player.hidden = true;
    missing.hidden = false;
    autoplayRequested = false;
    playbackErrors.set(item.id, { source: item.video_url, message: "이 영상을 재생할 수 없습니다. 원본 경로와 코덱을 확인하세요." });
    syncButtons();
  });

  // Only a matching preview receipt can arm a single explicit submission.
  // A failed delivery or timeout never resends or mutates the render output.
  const send = (action, item, frame = null) => {
    const owner = ownerOf(item);
    if (disposed || pending || !item || !canUse(item) || !owner.runtime() || !owner.rows.includes(item)
        || typeof owner.props().onChange !== "function") return;
    if (action === "remove" && item.lut_in_use) return;
    const id = item.id;
    if (action === "preview_report" || action === "submit_report") {
      if (!playable(item) || !item.can_report || isReported(item)) return;
      if (action === "submit_report" && (!report.open || confirmation?.id !== id
          || confirmation.runtime !== owner.runtime() || confirmation.owner !== owner || confirmation.source !== item.video_url)) return;
    }
    const request_id = requestId();
    const command = { schema: HMB_SEEDANCE_GALLERY_ACTION, action, id, request_id, runtime_id: owner.runtime() };
    if (action === "submit_report") command.confirmation_id = confirmation.token;
    if (action === "frame_to_loader") {
      command.drop_selection = win.__hmbBeginImageCanvasDrop?.(frame.canvas, {x:frame.x, y:frame.y, image:player}) || "hmb-image-canvas-drop-" + request_id;
      Object.assign(command, { x: frame.x, y: frame.y, time_us: frame.time, duration_us: frame.duration, paused: true });
    }
    confirmation = null;
    submit.hidden = true;
    const ticket = { action, id, request_id, owner, runtime:owner.runtime(), source: item.video_url, drop: command.drop_selection };
    overdueReport = null;
    pending = ticket;
    if (action === "preview_report") {
      if (board.open) player.pause();
      report.dataset.id = id;
      setElementText(q("[data-gallery-target]"), title(item));
      report.showModal();
    }
    feedback(({ remove: "목록에서 삭제 중…", frame_to_loader: "프레임 저장 중…", preview_report: "서버에서 보고 대상 확인 중…",
      submit_report: "로동보고 제출 중…" })[action]);
    syncButtons();
    const failed = () => {
      if (disposed || ticket !== pending) return;
      finish();
      feedback("응답을 확인하지 못했습니다. 처리 상태를 확인하세요.");
      syncButtons();
    };
    if (action === "preview_report" || action === "submit_report") {
      // A report may still be verifying its receipt after the first 30 s.
      ticket.timer = win.setTimeout(() => {
        if (disposed || ticket !== pending) return;
        feedback("서버 응답이 지연되고 있습니다. 같은 요청의 결과를 기다리고 있습니다.");
        ticket.timer = win.setTimeout(() => {
          if (disposed || ticket !== pending) return;
          // Release the controls on a lost reply. A still-open dialog can
          // accept this exact receipt until closed or superseded.
          if (report.open && report.dataset.id === id) overdueReport = ticket;
          failed();
        }, 90000);
      }, 30000);
    } else ticket.timer = win.setTimeout(failed, ticket.drop ? 100000 : 30000);
    try {
      Promise.resolve(owner.props().onChange(command)).then(result => {
        if (result?.success === false || result?.ok === false) failed();
      }, failed);
    } catch { failed(); }
  };
  const receive = (result, sender) => {
    const ticket = pending || overdueReport;
    if (!ticket || ticket.owner !== sender || ticket.runtime !== sender.runtime()
        || result?.request_id !== ticket.request_id || result.id !== ticket.id) return;
    if (!["ok", "error", "confirm"].includes(result.status)) return;
    overdueReport = null;
    finish(result.status === "ok");
    const raw = typeof result.message === "string" ? result.message.trim().slice(0, 4096) : "";
    const message = result.status !== "error" ? raw : galleryFailureMessage(raw, ({
      frame_to_loader: "현재 프레임을 이미지 로더에 담지 못했습니다. 원본 영상과 저장 위치를 확인하세요.",
      remove: "목록에서 삭제하지 못했습니다. 영상 목록을 다시 확인하세요.",
      preview_report: "로동보고 대상과 권한을 확인할 수 없습니다.",
      submit_report: "로동보고 결과를 확인할 수 없습니다. 다시 제출하기 전에 보고 내역을 확인하세요.",
    })[ticket.action]);
    const item = byId(ticket.id);
    if (result.status === "confirm") {
      if (ticket.action !== "preview_report" || !report.open || report.dataset.id !== ticket.id
          || !playable(item) || !item.can_report || isReported(item) || item.video_url !== ticket.source || !canUse(item) || item.owner !== ticket.owner || item.runtime !== ticket.runtime
          || !galleryToken(result.confirmation_id) || !message) {
        feedback("보고 대상을 다시 확인하세요.");
        return;
      }
      confirmation = { id: item.id, source: item.video_url, runtime:item.runtime, owner:item.owner, token: result.confirmation_id };
      submit.hidden = false;
      feedback("로동보고 대상 확인");
      setElementText(report.querySelector("p"), message);
      return;
    }
    feedback(message || (result.status === "error" ? "요청을 처리하지 못했습니다." : "처리 완료"));
  };
  const makeCard = id => {
    const card = doc.createElement("article");
    card.dataset.galleryId = id;
    card.innerHTML = `<button type="button" data-gallery-open><img alt="" draggable="false" loading="lazy" decoding="async" hidden><b hidden></b></button><small></small>`;
    const thumbnail = card.querySelector("img");
    const view = {element:card, button:card.firstElementChild, image:thumbnail,
      note:card.querySelector("b"), caption:card.lastElementChild};
    // Poster availability is independent of playback and report eligibility.
    const settlePoster = () => {
      if (!view.src || !thumbnail.complete || (thumbnail.currentSrc && thumbnail.currentSrc !== view.src)) return;
      thumbnail.hidden = !thumbnail.naturalWidth;
      syncCardNote(view);
    };
    thumbnail.addEventListener("error", settlePoster);
    thumbnail.addEventListener("load", settlePoster);
    cards.set(id, view);
    return view;
  };
  const readRows = (owner, value) => {
    const previousRows = owner.rows;
    Object.assign(owner, {result:value.result,revision:value.revision,rows:[]});
    const retained = new Set();
    for (const raw of value.items) {
      if (!galleryToken(raw?.id) || retained.has(raw.id)) continue;
      // Status snapshots repeat the same URLs. Reuse only exact matches to
      // the last validated canonical strings, never raw or changed paths.
      const previous = previousRows[owner.rows.length];
      const item = {
        owner, runtime:owner.runtime(), savedAt:Number.isSafeInteger(raw.saved_at) ? raw.saved_at : 0,
        id: raw.id, label: text(raw.label, 240) || "생성 영상", model: text(raw.model, 80),
        video_url: previous && raw.video_url === previous.video_url ? previous.video_url : hmbSeedanceGalleryUrl(raw.video_url),
        thumbnail_url: previous && raw.thumbnail_url === previous.thumbnail_url ? previous.thumbnail_url : hmbSeedanceGalleryUrl(raw.thumbnail_url, true),
        can_report: raw.can_report === true, reported: raw.reported === true, lut_in_use: raw.lut_in_use === true,
        reason: raw.reason ? galleryFailureMessage(text(raw.reason, 300), "영상 원본과 게시 상태를 확인하세요.") : "",
      };
      // Older engines sent only a reason while inspecting a saved entry.
      item.unavailable = raw.unavailable === true || (!item.video_url && !!(raw.video_url ||
        (raw.unavailable == null && item.reason && item.reason !== "로컬 영상 확인 중입니다.")));
      if (item.unavailable && item.reason === "로컬 영상 확인 중입니다.") item.reason = "";
      if (playbackErrors.get(item.id)?.source !== item.video_url || item.unavailable)
        playbackErrors.delete(item.id);
      owner.rows.push(item);
      retained.add(item.id);
    }
    return retained;
  };
  const readShotPeers = shots => {
    const slots = new Set([peer.slot]), runtimes = new Set([runtime]);
    for (const shot of shots) {
      const slot = shot?.slot, token = shot?.runtime_id;
      if (!Number.isInteger(slot) || slot < 1 || slot > 5 || slots.has(slot)
          || shot.channel !== peer.channel || !galleryToken(token) || runtimes.has(token)
          || !Number.isSafeInteger(shot.revision) || shot.revision < 0 || !Array.isArray(shot.items)) continue;
      slots.add(slot);
      runtimes.add(token);
      let source = shotPeers.get(slot);
      if (source?.runtime() !== token) {
        source = {parent:peer,slot,rows:[],revision:-1,runtime:() => token,props:peer.props,
          active:() => peer.active() && shotPeers.get(slot) === source};
        shotPeers.set(slot,source);
      }
      if (shot.revision <= source.revision) continue;
      source.activity = shot.activity;
      source.scope = galleryScope(shot.scope);
      readRows(source,shot);
      source.latestId = shot.latest_id;
      rememberPoster(source);
    }
    for (const slot of shotPeers.keys()) if (!slots.has(slot)) shotPeers.delete(slot);
  };
  const update = next => {
    if (disposed) return;
    layout.apply();
    props = next || props;
    const value = hmbSeedanceShotSource(props);
    if (confirmation && !canUse(byId(confirmation.id))) dismiss();
    const emptyDefault = value.runtime_id === "" && value.revision === 0
      && Array.isArray(value.items) && value.items.length === 0;
    if (value.schema !== HMB_SEEDANCE_GALLERY_SCHEMA || (!emptyDefault && !galleryToken(value.runtime_id))
        || !Number.isSafeInteger(value.revision) || value.revision < 0 || !Array.isArray(value.items)
        || retired.has(value.runtime_id) || (value.runtime_id === runtime && value.revision <= revision)) {
      syncButtons();
      syncBoardShots();
      return;
    }
    const slot = Number.isInteger(value.slot) && value.slot >= 1 && value.slot <= 5 ? value.slot : 0;
    const channel = slot ? galleryScope(value.channel) : "";
    const scope = channel ? galleryScope(value.scope) : "";
    const scoped = Object.hasOwn(value, "shots");
    if (runtime !== value.runtime_id || channel !== peer.channel || !scoped) posters.clear();
    const scopeChanged = runtime !== value.runtime_id || slot !== peer.slot || channel !== peer.channel ||
      scoped !== peer.scoped || scope !== peer.scope;
    if (scopeChanged) {
      expansion = null;
      supersededRecovery = null;
      peer.latestId = "";
      shotPeers.clear();
    }
    // Binding can reuse one gallery runtime across different shots. Neither
    // a remembered ID nor the previous rail index identifies the new owner.
    if (runtime && scopeChanged) {
      if (runtime !== value.runtime_id) retired.add(runtime);
      finish();
      dismiss();
      if (dragging) endFrameDrag();
      // A switch within one Binding needs one source assignment, not an
      // intermediate empty load. Drop all old ownership before accepting it.
      if (!board.open && channel && channel === peer.channel && slot && peer.slot &&
          scoped && peer.scoped && runtime === value.runtime_id) resetSelection();
      else closeViewer();
      positions.clear();
      boardPositions.clear();
      resumeInline = "";
      playbackErrors.clear();
      feedback("");
      selectedId = "";
      boardTop = rail.scrollTop = 0;
    }
    const initialLoad = revision < 0;
    runtime = value.runtime_id;
    revision = value.revision;
    Object.assign(peer, {slot,channel,scope,scoped});
    const retained = readRows(peer,value);
    const latestId = galleryToken(value.latest_id) && retained.has(value.latest_id) ? value.latest_id : "";
    const newResult = latestId && latestId !== peer.latestId;
    peer.latestId = latestId;
    if (newResult) selectedId = latestId;
    if (channel && Array.isArray(value.shots)) readShotPeers(value.shots);
    // A successful save publishes the new ID before the preview driver
    // resolves its URL. Bridge only this card, never a failed or removed
    // result, a new operation, or another shot.
    const checking = !scopeChanged && !value.activity && currentActivity?.live === true
      && currentActivity.phase === "verifying" && latestId && (newResult || pendingPreviewId === latestId)
      && inlineResult();
    pendingPreviewId = checking && !checking.video_url && !unavailable(checking) ? latestId : "";
    if (!pendingPreviewId) currentActivity = emptyDefault ? null : value.activity;
    peer.activity = currentActivity;
    if (scoped && channel) rememberPoster(peer);
    renderRows(newResult ? latestId : scopeChanged ? peer.rows[0]?.id : "", initialLoad);
    // renderRows already synchronized the player. Only a pending command
    // can change the controls again while consuming this result.
    const awaitingReply = pending || overdueReport;
    const owner = awaitingReply?.owner;
    if (owner?.parent === peer) {
      if (owner.active()) receive(owner.result,owner);
      else {
        finish();
        dismiss();
        feedback("샷이 변경되어 응답을 확인하지 못했습니다. 처리 상태를 확인하세요.");
      }
    } else receive(value.result, peer);
    if (pending?.owner === peer && !retained.has(pending.id) && value.result?.request_id !== pending.request_id) finish();
    if (awaitingReply) syncButtons();
    notifyPeers();
    syncBoardShots();
  };
  const renderRows = (preferredId = "", initialLoad = false) => {
    const oldIndex = items.findIndex(item => item.id === activeId);
    items = galleryRows();
    const retained = new Set();
    let cursor = rail.firstElementChild;
    // The inline player (and the editor's hidden sizing copy) only need
    // records. Materialize thumbnails when the user opens the shared board.
    const expanded = isExpanded();
    for (const item of items) {
      retained.add(item.id);
      if (!expanded) continue;
      const card = cards.get(item.id) || makeCard(item.id);
      const {element, image} = card;
      if (card.slot !== item.owner.slot) {
        card.slot = item.owner.slot;
        const accent = SHOT_THEME[card.slot]?.rgb;
        element.style.setProperty("--gallery-accent",accent ? "rgb("+accent+")" : "#9c6087");
      }
      if (element !== cursor) rail.insertBefore(element, cursor);
      cursor = element.nextElementSibling;
      if (card.model !== item.model || card.label !== item.label) {
        card.model = item.model;
        card.label = item.label;
        card.name = title(item);
        card.ready = undefined; // refresh the button label as well
        setElementText(card.caption, card.name);
        element.title = card.name;
      }
      if (item.thumbnail_url !== card.src) {
        card.src = item.thumbnail_url;
        card.ready = undefined; // refresh the note even if playback didn't change
        image.hidden = !item.thumbnail_url;
        if (item.thumbnail_url) image.src = item.thumbnail_url;
        else image.removeAttribute("src");
      }
    }
    for (const [id, card] of cards) {
      if (retained.has(id)) continue;
      card.element.remove();
      cards.delete(id);
    }
    for (const cache of [positions,boardPositions,playbackErrors])
      for (const id of cache.keys()) if (!retained.has(id)) cache.delete(id);
    dockHeading();
    setElementText(count, "로컬 " + items.length + "개");
    setElementFlag(rail, "hidden", !items.length);
    // With no media or live work, a new native gallery can resolve the
    // visible header for saved recovery after sibling mounts and before the
    // first paint. New activity, media, switching and the board stay synchronous.
    const nativeRow = initialLoad && (stack || root.closest(".absolute.pointer-events-none"));
    const savedOnly = !currentActivity || (currentActivity.saved_wait === true && currentActivity.live !== true);
    if (nativeRow && !items.length && savedOnly && !expanded
        && !nativeRow.closest('[data-hmb-generator-stack="switching"]') && node?.querySelector(".hmb-seedance-shot")) {
      initialActivityPending = true;
      measureGalleryActivity(root.ownerDocument, () => {
        if (!initialActivityPending || disposed) return;
        const preview = headerPreview();
        return () => { if (initialActivityPending && !disposed) syncActivity(null, preview); };
      });
    } else syncActivity();
    fit();
    if (dragging && !playableFrame()) endFrameDrag();
    if (board.open) {
      const current = byId(activeId);
      if (preferredId && activeId !== preferredId && !report.open && !dragging) {
        show(byId(preferredId), false);
      } else if (!current) {
        const nextItem = items[Math.max(0, Math.min(oldIndex, items.length - 1))];
        if (nextItem) show(nextItem, false);
        else { closeViewer(); viewer.hidden = true; }
      } else if (playbackUrl(current) !== (player.getAttribute("src") || "")) {
        show(current, autoplayRequested);
      } else if (!playbackUrl(current)) setElementText(missing, mediaReason(current));
    }
    if (report.open) {
      const target = byId(report.dataset.id);
      if (!target || !canUse(target) || (confirmation && (confirmation.owner !== target.owner || confirmation.runtime !== target.runtime || !target.can_report || isReported(target) || target.video_url !== confirmation.source))) dismiss();
    }
    syncButtons();
  };
  const click = event => {
    // Include the caption and padding in the thumbnail hit area. The
    // existing button remains the sole keyboard target for each result.
    const button = event.target.closest?.("button") ||
      event.target.closest?.("article[data-gallery-id]")?.querySelector("[data-gallery-open]");
    if (disposed || !button || button.disabled || !root.contains(button)) return;
    event.stopPropagation();
    const id = button.closest("article")?.dataset.galleryId || activeId;
    const item = byId(id);
    if (button.hasAttribute("data-gallery-close")) {
      if (report.open) dismiss();
      else closeViewer();
      syncButtons();
    } else if (button === expand) {
      setBoard(!board.open);
    } else if (button.hasAttribute("data-gallery-shift")) {
      rail.scrollTop += Number(button.dataset.galleryShift) * rail.clientHeight;
      syncArrows();
    } else if (button === sequence) {
      const enabled = sequence.getAttribute("aria-pressed") !== "true";
      sequence.setAttribute("aria-pressed", String(enabled));
      if (enabled && player.paused && player.hasAttribute("src")) player.play()?.catch(() => {});
    } else if (button.hasAttribute("data-gallery-open")) {
      // Only an explicit click retries the same original after a player error.
      // Missing files remain unavailable until the gallery verifies them.
      playbackErrors.delete(id);
      show(item, true);
    }
    else if (button.hasAttribute("data-gallery-nav")) navigate(Number(button.dataset.galleryNav));
    else if (button.hasAttribute("data-gallery-remove")) send("remove", item);
    else if (button.matches("[data-gallery-star],[data-gallery-preview]")) send("preview_report", item);
    else if (button === submit) send("submit_report", byId(report.dataset.id));
  };
  root.addEventListener("click", click);
  root.addEventListener("pointerdown", event => { if (event.button !== 1) event.stopPropagation(); });
  root.addEventListener("keydown", event => {
    event.stopPropagation();
    if (event.target === player || report.open || !board.open || event.altKey || event.ctrlKey || event.metaKey) return;
    if (["ArrowLeft","ArrowRight"].includes(event.key)) {
      event.preventDefault();
      navigate(event.key === "ArrowRight" ? 1 : -1);
    }
  });
  report.addEventListener("cancel", event => { event.preventDefault(); dismiss(); syncButtons(); });
  const handle = { root, update, cleanup() {
    if (disposed) return;
    disposed = true;
    if (ticker) win.clearInterval(ticker);
    node?.removeEventListener("hmb-gallery-preview", syncActivity);
    observer?.disconnect();
    rowObserver?.disconnect();
    revealObserver?.disconnect();
    dockObserver?.disconnect();
    portObserver?.disconnect();
    bar.remove();
    delete root.__hmbGalleryExpand;
    delete root.__hmbGalleryTarget;
    rail.removeEventListener("scroll",syncArrows);
    resizeEvents.abort();
    doc.removeEventListener("hmb-gallery-peers",syncPeers);
    delete root.__hmbGalleryPeer;
    peer.removed = true;
    notifyPeers();
    layout.restore();
    finish();
    dismiss();
    closeViewer();
    setBoard(false);
    root.remove();
    notify();
    cards.clear();
    positions.clear();
    boardPositions.clear();
    if (container.__hmbSeedanceGallery === handle) delete container.__hmbSeedanceGallery;
  } };
  container.__hmbSeedanceGallery = handle;
  update(initialProps);
  return handle;
}

const HMB_SEEDANCE_PREFLIGHT_SCHEMA = "hmb-seedance-render-preflight";
function hmbSeedancePreflightContainer(container,props) {
  if((props?.value ?? props?.parameterValue ?? props?.defaultValue)?.schema===HMB_SEEDANCE_PREFLIGHT_SCHEMA)return true;
  let current=container;
  for(let n=0;current && n<8;n++,current=current.parentElement)if(current.getAttribute?.("data-parameter-name")==="HMB_SEEDANCE_PREFLIGHT")return true;
  return false;
}

// Old workflows can still deliver an inspection value. A reset owns the
// inspection now, so this retired transport has no UI and can never submit.
function hmbSeedanceRetiredPreflight(container) {
  hmbSeedanceMakeCommandContainerInert(container);
  return { update() {}, cleanup() { hmbSeedanceRestoreCarrierLayout(container); } };
}

function hmbGeneratorGalleryJump(container) {
  const node = hmbSeedanceNodeRoot(container);
  const jump = container.querySelector?.("[data-gallery-jump]");
  if (!jump || !node || container.closest?.(".absolute.pointer-events-none")) return () => {};
  const visible = item => item.ownerDocument.defaultView.getComputedStyle(item).visibility !== "hidden";
  const gallery = () => {
    const items = Array.from(node.querySelectorAll(".hmb-video-gallery"));
    const shown = items.find(item => !item.__hmbOpenSizingGallery && visible(item));
    // Prefer the regular gallery even when a clipped row is hidden.
    const target = shown || items.find(item => !item.__hmbOpenSizingGallery) || items[0];
    return {target:target?.__hmbOpenSizingGallery?.() || target, shown};
  };
  const measureJump = () => {
    const {target, shown} = gallery();
    // A saved short node may expose only the gallery's measurement copy.
    const row = target?.closest('[data-parameter-name="HMB_SEEDANCE_GALLERY"]') || target;
    const hide = !target || (!!shown && row.clientHeight >= 160);
    return () => {
      if (disposed) return;
      const waiting = target?.querySelector("[data-gallery-track][data-await-shot]");
      setElementFlag(jump, "hidden", hide);
      setElementFlag(jump, "disabled", jump.hidden || waiting);
      if (!jump.hidden) setElementText(jump, "▦  " + (waiting ? "전환 중…" : target.dataset.summary || "생성 영상"));
    };
  };
  const open = () => {
    const {target} = gallery();
    (target?.__hmbGalleryExpand || target?.querySelector("[data-gallery-expand]"))?.click();
  };
  // The visible player and the SDK's measuring copy can both announce
  // the same update. Read layout once after their DOM writes, before paint.
  let scheduled = false, disposed = false;
  const scheduleJump = () => {
    if (scheduled || disposed) return;
    scheduled = true;
    measureGalleryJump(node.ownerDocument, () => {
      scheduled = false;
      if (!disposed) return measureJump();
    });
  };
  jump.addEventListener("click", open);
  node.addEventListener("hmb-gallery-change", scheduleJump);
  const paintInitialJump = measureJump();
  paintInitialJump();
  return () => {
    disposed = true;
    jump.removeEventListener("click", open);
    node.removeEventListener("hmb-gallery-change", scheduleJump);
  };
}

// The modal captures a specific row, never the editor's current selection at confirmation.
function hmbConfirmShotReset(button, shot, title, message, valid, accept) {
  const doc = button.ownerDocument;
  const modal = doc.createElement("dialog");
  modal.className = "hmb-confirm-shot-reset nodrag nopan";
  modal.setAttribute("aria-label", title);
  modal.innerHTML = `<style>
    .hmb-confirm-shot-reset{position:fixed;inset:0;margin:auto;box-sizing:border-box;width:min(440px,94vw);padding:20px;border:1px solid #9c5477;border-radius:12px;background:#101727;color:#edf1f8;box-shadow:0 18px 48px #0008;font:600 15px/1.6 "Pretendard Variable",Pretendard,"Noto Sans KR",sans-serif}
    .hmb-confirm-shot-reset::backdrop{background:#040712a8}
    .hmb-confirm-shot-reset h3{margin:7px 0 0;font:inherit;font-size:17px;word-break:keep-all}
    .hmb-confirm-shot-reset strong{display:block;overflow-wrap:anywhere;color:#f6aace}
    .hmb-confirm-shot-reset p{margin:10px 0 18px;text-wrap:pretty;word-break:keep-all}
    .hmb-confirm-shot-reset footer{display:flex;justify-content:flex-end;gap:8px}
    .hmb-confirm-shot-reset button{min-width:78px;padding:6px 14px;border:1px solid #52607b;border-radius:6px;background:#1b253a;color:inherit;font:inherit;cursor:pointer}
    .hmb-confirm-shot-reset [data-reset-yes]{background:#8f305d;border-color:#db71a4}
    .hmb-confirm-shot-reset button:focus-visible{outline:2px solid #f9c4df;outline-offset:2px}
  </style><strong></strong><h3></h3><p></p><footer><button type="button" data-reset-no autofocus>아니오</button><button type="button" data-reset-yes>예</button></footer>`;
  modal.querySelector("strong").textContent = String(shot.number).padStart(2, "0") + " · " + shot.name;
  modal.querySelector("h3").textContent = title;
  modal.querySelector("p").textContent = message;
  const close = () => { if (modal.open) modal.close(); modal.remove(); };
  modal.querySelector("[data-reset-no]").onclick = close;
  modal.oncancel = event => { event.preventDefault(); close(); };
  modal.onkeydown = event => event.stopPropagation();
  modal.querySelector("[data-reset-yes]").onclick = () => {
    if (!modal.open) return;
    close();
    if (button.isConnected && !button.disabled && valid()) accept();
  };
  doc.body.append(modal);
  modal.showModal();
  return {close, valid, modal};
}

const HMB_GENERATOR_STATUSES = new Map([
  ["idle", "대기"], ["ready", "준비 완료"], ["warning", "주의"], ["error", "확인 필요"],
  ["preparing", "준비 중"], ["running", "생성 중"],
  ["succeeded", "완료"], ["completed", "완료"], ["cancelled", "취소"], ["failed", "실패"],
]);

// The SDK retains its single editor, parameter IDs, players and output handles.
// Split only our own buttons around it. Invisible measurement copies always
// report the complete list height, regardless of the selected row.
function hmbGeneratorRows(container, select, selectShot) {
  const head = container.querySelector?.("[data-generator-head]");
  const mode = container.querySelector?.(".hmb-seedance-shot__mode");
  const doc = container.ownerDocument;
  if (!head || !mode || !doc?.createElement) return null;
  const header = container.querySelector(".hmb-seedance-shot");
  const slot = container.closest("[data-stack-row]");
  const measuring = !slot && Boolean(container.closest(".absolute.pointer-events-none"));
  const stack = slot?.closest(".relative.flex.flex-col.h-full") || slot?.parentElement;
  const tail = doc.createElement("div");
  tail.className = "hmb-generator-rows nodrag nopan";
  tail.dataset.generatorTail = "";
  const items = new Map(), runs = new Map();
  let confirmation = null;
  let state, switching = null, queued = null, disposed = false, failure = null, scope = "", widthObserver;
  let displayedShot = "";
  const props = () => container.__hmbSeedanceLatestProps || {};
  const binding = () => state.execution_mode !== "only";
  const rows = () => binding() ? state.shot_manager?.rows || [] : [];
  const rendering = () => runs.size > 0 || rows().some(row => row.running);
  const canSend = () => !disposed && !props().disabled && !container.__hmbNativeUiContract?.props?.disabled
    && !container.__hmbSeedancePendingShot
    && Boolean(state.execution_mode_instance) && typeof props().onChange === "function";
  const current = () => queued || switching?.shot_uuid || state.shot.shot_uuid;
  const locked = row => row.running || row.locked || state.shot_edit_locks.some(
    lock => lock.channel_uuid === state.shot_catalog.channel_uuid && lock.shot_uuid === row.shot_uuid);
  const complete = row => row.shot_uuid === state.shot.shot_uuid && hmbSeedanceShotComplete(state);
  // Draft state belongs to the one committed native page. Other rows use
  // their own manager status and the worker's independent input check.
  const draftLocked = row => row.shot_uuid === state.shot.shot_uuid && state.draft.run_locked === true;
  const prepared = row => Boolean(stack && !measuring && row?.display_page && typeof props().onLiveChange === "function");
  let projection = null, pageSize = null;
  const clearLive = () => {
    const old = projection;
    projection = null;
    stack?.removeAttribute("data-hmb-project");
    if (old) try { old.live(Object.fromEntries(old.keys.map(name=>[name,undefined]))); } catch {}
  };
  const project = target => {
    if (!target || !prepared(target)) {
      if (switching && projection) { clearModel?.(); releaseSettings(); }
      clearLive();
      return;
    }
    if (!switching.sent) return;
    const values = target.display_page, keys = Object.keys(values);
    if (projection?.ticket === switching && projection.id === target.shot_uuid &&
        keys.length === projection.keys.length && keys.every(name => projection.values[name] === values[name])) return;
    const live = props().onLiveChange;
    const change = {...values};
    for (const key of projection?.keys || []) if (!Object.hasOwn(change,key)) change[key] = undefined;
    projection = {ticket:switching, id:target.shot_uuid, keys, values, live};
    // Live values are an ephemeral display override. WidgetLoader clears them
    // during onChange, so apply only after dispatch and only to an open ticket.
    setElementAttribute(stack,"data-hmb-project",keys.join(" "));
    reservePage(values);
    reflectModel(values.model_id,true);
    try { live(change); } catch { clearLive(); }
  };
  const galleryTarget = row => {
    if (!stack || measuring) return;
    const previous = stack.__hmbGalleryTarget;
    const target = row && (row.gallery_scope || switching && prepared(row)) ? {
      channel:row.gallery_channel, runtime:row.gallery_runtime_id, slot:row.number, scope:row.gallery_scope,
      id:row.running ? "" : row.gallery_latest_id,
    } : null;
    if (!target && !previous || target && previous && target.runtime === previous.runtime &&
        target.channel === previous.channel && target.slot === previous.slot && target.scope === previous.scope &&
        target.id === previous.id) return;
    if (target) stack.__hmbGalleryTarget = target;
    else delete stack.__hmbGalleryTarget;
    for (const gallery of stack.querySelectorAll(".hmb-video-gallery")) gallery.__hmbGalleryTarget?.(target);
  };
  const readSettings = () => {
    const modeRow = stack.querySelector(`:scope > ${GENERATOR_EXTRA_ROW}`);
    const taskRow = stack.querySelector(`:scope > ${GENERATOR_TASK_ROW}`);
    const settings = stack.querySelector(':scope > div.flex-shrink-0:has(> [data-stack-row] :is([data-parameter-name="resolution"],[data-parameter-name="ratio"],[data-parameter-name="duration"]))');
    const player = stack.querySelector(':scope > [data-stack-row]:has(> [data-parameter-name="HMB_SEEDANCE_GALLERY"])');
    const file = stack.querySelector(':scope > [data-stack-row]:has(> :is([data-parameter-name="kling_output_file"],[data-parameter-name="output_file"]))');
    const mh = modeRow?.offsetHeight || 0, th = taskRow?.offsetHeight || 0;
    const sh = settings?.offsetHeight, ph = player?.offsetHeight, fh = file?.offsetHeight;
    if ((!mh && !th) || !sh || !ph || !fh) return;
    const gap = parseFloat((taskRow || modeRow).style.marginBottom) || 0;
    const variant = !modeRow ? "task" : modeRow.matches(GENERATOR_AUDIO_ROW) ? "audio" : "mode";
    return {mh,th,gap,sh,ph,fh,variant};
  };
  const sizeSettings = ({mh,th,gap,sh,ph,fh,variant}) => {
    stack.style.setProperty("--hmb-hold-mode", mh + "px");
    stack.style.setProperty("--hmb-hold-task", (th || 41) + "px");
    stack.style.setProperty("--hmb-hold-gap", gap + "px");
    stack.style.setProperty("--hmb-hold-settings", sh + "px");
    stack.style.setProperty("--hmb-hold-player", ph + "px");
    stack.style.setProperty("--hmb-hold-file", fh + "px");
    stack.setAttribute("data-hmb-hold-settings", th ? variant : "");
  };
  const holdSettings = () => {
    if (!stack || measuring || stack.hasAttribute("data-hmb-hold-settings")) return;
    const layout = readSettings();
    if (layout) sizeSettings(layout);
  };
  // Desktop 0.34 shares the available height between the settings and
  // gallery. Reserve both halves together, including during queued clicks.
  // Ignore folded, custom and unmeasured layouts.
  const rememberSize = () => {
    pageSize = null;
    const size = readSettings();
    if (!size) return;
    const {mh,th,gap,sh,ph,fh} = size;
    if ((!mh || mh === 34 || mh === 41) && fh === 41 && sh >= 171 && (sh - 36) % 45 === 0)
      pageSize = {th,gap,height:sh + ph + (mh ? mh + gap : 0)};
  };
  const reservePage = values => {
    if (!pageSize) return;
    const {th,gap,height} = pageSize;
    const variant = values.model_id === "Kling 4.0" ? "audio" : values.model_id === "Seedance 2.6" ? "task" : "mode";
    const mh = variant === "audio" ? 34 : variant === "mode" ? 41 : 0;
    const count = ["resolution","ratio","duration","generate_audio","return_last_frame",
      "output_format","local_video_upload_service","kling_dynamic_range"].filter(name=>Object.hasOwn(values,name)).length;
    const sh = 36 + count * 45, ph = height - (mh ? mh + gap : 0) - sh;
    if (count < 3 || ph < 100) return releaseSettings();
    sizeSettings({mh,th,gap,sh,ph,fh:41,variant});
  };
  const releaseSettings = () => {
    if (!stack?.hasAttribute("data-hmb-hold-settings")) return;
    stack.removeAttribute("data-hmb-hold-settings");
    stack.style.removeProperty("--hmb-hold-mode");
    stack.style.removeProperty("--hmb-hold-task");
    stack.style.removeProperty("--hmb-hold-gap");
    stack.style.removeProperty("--hmb-hold-settings");
    stack.style.removeProperty("--hmb-hold-player");
    stack.style.removeProperty("--hmb-hold-file");
  };
  // The native combobox updates its label asynchronously. Reflect the
  // prepared or confirmed page without mutating React's text or its value.
  let clearModel = null;
  const reflectModel = (expected, hold = false) => {
    clearModel?.();
    if (!expected || !stack || measuring || !doc.defaultView?.MutationObserver) return;
    // An older echo can arrive *after* the correct label. Keep watching
    // this dropdown even if the native host replaces it during a switch.
    let parent, combo;
    const sync = () => {
      if (!combo || !stack.contains(combo) || combo.closest("[data-parameter-name]")?.dataset.parameterName !== "model_id") combo = stack.querySelector(
        ':scope > [data-stack-row] [data-parameter-name="model_id"] [role="combobox"]');
      const label = combo?.querySelector(":scope > div > .truncate");
      if (parent !== label?.parentElement) parent?.removeAttribute("data-hmb-confirmed-model");
      parent = label?.parentElement;
      if (!parent || label.textContent.trim() === expected) parent?.removeAttribute("data-hmb-confirmed-model");
      else parent.setAttribute("data-hmb-confirmed-model", expected);
    };
    const observer = new doc.defaultView.MutationObserver(sync);
    const interact = event => { if (combo?.contains(event.target)) done(); };
    const done = () => {
      clearTimeout(timer);
      observer.disconnect();
      stack.removeEventListener("pointerdown", interact, true);
      stack.removeEventListener("keydown", interact, true);
      parent?.removeAttribute("data-hmb-confirmed-model");
      clearModel = null;
    };
    const timer = setTimeout(done, hold ? HMB_SEEDANCE_PREVIEW_ACTION_WATCHDOG_MS : 700);
    clearModel = done;
    sync();
    stack.addEventListener("pointerdown", interact, true);
    stack.addEventListener("keydown", interact, true);
    observer.observe(stack, {childList:true, characterData:true, subtree:true, attributes:true, attributeFilter:["data-parameter-name"]});
  };
  const newItem = id => {
    const el = doc.createElement("div");
    el.className = "hmb-generator-row";
    el.dataset.shotUuid = id;
    el.innerHTML = '<button type="button" class="nodrag nopan" data-generator-select><span data-generator-number></span><b></b></button><button type="button" class="nodrag nopan" data-generator-reset>초기화</button><button type="button" class="nodrag nopan" data-generator-indicator tabindex="-1"><span data-generator-status></span><span data-generator-chevron aria-hidden="true"></span></button><button type="button" class="nodrag nopan" data-generator-run>▷</button>';
    const part = key => el.querySelector("[data-generator-" + key + "]");
    const item = {el, tab:part("select"), number:part("number"), label:el.querySelector("b"),
      status:part("status"), arrow:part("chevron"), run:part("run"), resetButton:part("reset"), indicator:part("indicator")};
    items.set(id, item);
    return item;
  };
  const releaseStack = () => {
    clearLive();
    galleryTarget(null);
    releaseSettings();
    clearModel?.();
    widthObserver?.disconnect();
    widthObserver = null;
    tail.remove();
    stack?.removeAttribute("data-hmb-generator-stack");
    stack?.removeAttribute("data-hmb-generator-hold");
    slot?.removeAttribute("data-hmb-generator-head");
    slot?.style.removeProperty("--hmb-generator-head-height");
  };
  const paint = () => {
    if (disposed) return;
    const managed = Boolean(state.shot_manager);
    const bound = managed && binding();
    const list = rows(), page = current();
    const active = list.findIndex(row => row.shot_uuid === page);
    // Follow the most recent click even while an earlier switch is confirmed.
    // Native controls, edit locks, saved inputs and Draft identity stay on the
    // committed page until its successor is acknowledged by the host.
    const target = switching && list[active];
    syncShotHeader(container, header, target
      ? { ...state, shot: { ...target, channel_uuid: state.shot_catalog.channel_uuid } }
      : state);
    // Resolve warning precedence before writing the live region. Clearing it
    // on every host echo and restoring the same text can relayout the header.
    syncGeneratorStatus(container, state, failure?.message || state.shot_manager?.error);
    if (measuring) {
      compactHost(container, list.length);
      return;
    }
    // A prepared shot can move its single native editor now. Older hosts
    // without live pages keep the prior split until the final receipt.
    const held = switching && active >= 0 && !prepared(target)
      ? list.findIndex(row => row.shot_uuid === displayedShot) : -1;
    const split = held >= 0 ? held : active;
    const count = stack && split >= 0 ? split + 1 : list.length;
    if (!switching) displayedShot = list[active]?.shot_uuid || "";
    const waiting = switching || container.__hmbSeedancePendingShot || (bound && list.length > 0 && active < 0);
    setElementFlag(mode, "hidden", !managed);
    setElementFlag(select, "hidden", managed);
    const inFlight = rendering();
    setElementFlag(mode, "disabled", !canSend() || switching || inFlight || hmbSeedanceShotLocked(state));
    setElementAttribute(mode, "title", inFlight ? "샷 작업이 끝난 후 모드를 변경할 수 있습니다." : "");
    const option = state.selection_request?.mode || (bound ? "shot" : "only");
    if (mode.value !== option) mode.value = option;
    setElementFlag(mode.options[0], "disabled", !state.shot_catalog.shots?.length);
    // Until the mode ACK, the stock Run would still address the prior page.
    setElementAttribute(header, "data-generator-binding", String(bound || Boolean(managed && waiting)));
    const focused = doc.activeElement;
    if (stack && managed) {
      if (!switching) releaseSettings();
      // Native ports and full-width widget margins differ between the fixed
      // and scrolling layouts. Use the unzoomed width from WidgetLoader, not
      // a guessed inset or the transformed screen rectangle.
      if (!widthObserver && doc.defaultView?.ResizeObserver) {
        widthObserver = new doc.defaultView.ResizeObserver(([entry]) => {
          const width = entry?.borderBoxSize?.[0]?.inlineSize || entry?.contentRect?.width;
          if (!disposed && width > 0 && tail.style.width !== width + "px") tail.style.width = width + "px";
        });
        widthObserver.observe(container);
      }
      // The stack height is a separate SDK update. Keep the visible slot
      // aligned with the actual header even if its last height was 274px.
      stack.toggleAttribute("data-hmb-generator-hold", held >= 0);
      setElementAttribute(stack, "data-hmb-generator-stack", waiting ? "switching" : "open");
      project(target);
      galleryTarget(switching && held >= 0 ? null : list[active]);
      setElementAttribute(slot, "data-hmb-generator-head", "");
      const height = (64 + HMB_GENERATOR_ROW_HEIGHT * count) + "px";
      if (slot.style.getPropertyValue("--hmb-generator-head-height") !== height)
        slot.style.setProperty("--hmb-generator-head-height", height);
      if (count < list.length && tail.parentNode !== stack) stack.append(tail);
    } else if (slot?.hasAttribute("data-hmb-generator-head")) releaseStack();
    compactHost(container, count);
    for (const [id, item] of items) if (!list.some(row => row.shot_uuid === id)) {
      item.el.remove();
      items.delete(id);
    }
    for (const [index, row] of list.entries()) {
      const id = row.shot_uuid, selected = active === index;
      const {el, tab, number, label, status, arrow, run, resetButton, indicator} = items.get(id) || newItem(id);
      const parent = index < count ? head : tail;
      const before = parent.children[index < count ? index : index - count];
      if (before !== el) {
        // Native move preserves focus without a forced layout for focus().
        if (parent.moveBefore && parent.isConnected && el.isConnected) parent.moveBefore(el,before || null);
        else parent.insertBefore(el, before || null);
      }
      if (el.dataset.shotNumber !== String(row.number)) {
        el.dataset.shotNumber = String(row.number);
        el.style.setProperty("--row-rgb", SHOT_THEME[row.number].rgb);
        el.style.setProperty("--row-accent", HMB_SEEDANCE_JEWEL_NIGHT_PALETTE[row.number]);
      }
      const busy = locked(row), done = complete(row), held = draftLocked(row), pending = runs.get(id);
      const name = optionLabel(row);
      const message = pending?.uncertain ? "접수 확인 필요" : pending?.action === "reset" ? "초기화 중…" : pending ? "요청 중…" :
        selected && switching ? "전환 중…" : row.running ? "생성 중" : busy ? "수정 잠김" :
        done ? "렌더 완료" : held ? "입력 변경 필요" : HMB_GENERATOR_STATUSES.get(row.status) || row.status || "대기";
      setElementData(el, {active:String(selected), locked:String(busy), complete:String(done)});
      setElementText(number, String(row.number).padStart(2, "0"));
      setElementText(label, row.name);
      setElementText(arrow, selected ? "▾" : "▸");
      setElementText(status, message);
      setElementAttribute(tab, "aria-expanded", String(selected));
      setElementAttribute(tab, "title", row.detail || name);
      setElementAttribute(indicator, "title", row.detail || message);
      setElementAttribute(indicator, "aria-label", name + " 열기 · " + message);
      setElementAttribute(resetButton, "aria-label", name + " 초기화");
      setElementAttribute(resetButton, "title", name + " 초기화");
      setElementFlag(resetButton, "disabled", !canSend() || busy || pending || waiting || container.__hmbSeedanceDraftPending);
      setElementFlag(indicator, "disabled", !canSend());
      setElementAttribute(run, "aria-label", name + " 실행");
      setElementAttribute(run, "title", busy || done || held || pending ? message : name + " 실행");
      setElementAttribute(run, "aria-busy", String(Boolean(pending || row.running)));
      setElementFlag(tab, "disabled", !canSend());
      setElementFlag(run, "disabled", !canSend() || busy || done || held || pending || switching);
    }
    if (count === list.length && tail.parentNode) tail.remove();
    if (confirmation && (!confirmation.modal.open || !confirmation.valid())) {
      confirmation.close(); confirmation = null;
    }
    if (focused && doc.activeElement !== focused && (head.contains(focused) || tail.contains(focused)))
      focused.focus({preventScroll:true});
  };
  const clear = ticket => {
    clearTimeout(ticket.timer);
    clearTimeout(ticket.layoutTimer);
    ticket.layoutObserver?.disconnect();
    if (ticket === switching) switching = null;
    else if (runs.get(ticket.shot_uuid) === ticket) runs.delete(ticket.shot_uuid);
  };
  const reset = () => {
    confirmation?.close(); confirmation = null;
    clearLive();
    galleryTarget(null);
    clearModel?.();
    releaseSettings();
    displayedShot = "";
    if (switching) clear(switching);
    for (const ticket of runs.values()) clear(ticket);
    queued = null;
    failure = null;
  };
  const send = (action, shot_uuid) => {
    if (!canSend()) return;
    const row = rows().find(item => item.shot_uuid === shot_uuid);
    const run = action === "run";
    const rowAction = run || action === "reset";
    if (!row || rowAction && (switching || locked(row) || runs.has(shot_uuid)) ||
        run && (complete(row) || draftLocked(row)) || action === "reset" && container.__hmbSeedanceDraftPending) return;
    if (switching) {
      // Only one revision can be committed at a time. Show the last click
      // immediately and publish it once the first switch is acknowledged.
      queued = shot_uuid;
      paint();
      return;
    }
    const request_id = Array.from(doc.defaultView.crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, "0")).join("");
    const ticket = { action, shot_uuid, request_id, generation:state.shot_catalog.generation };
    if (rowAction) runs.set(shot_uuid, ticket);
    else {
      if (prepared(row)) {
        if (!projection) rememberSize();
        clearModel?.();
        releaseSettings();
      } else {
        if (!stack?.hasAttribute("data-hmb-hold-settings")) reflectModel(state.shot_manager?.editor_model, true);
        holdSettings();
      }
      switching = ticket;
    }
    failure = null;
    const failed = () => {
      if (disposed || (rowAction ? runs.get(shot_uuid) : switching) !== ticket) return;
      if (action === "reset") {
        clear(ticket);
        failure = {request_id, message:"샷 초기화를 확인하지 못했습니다. 현재 상태를 확인하세요."};
      } else if (run) {
        // A transport failure is not evidence that a render was rejected.
        // Retain the guard until an authoritative receipt or activity arrives.
        clearTimeout(ticket.timer);
        ticket.uncertain = true;
        failure = {request_id, message:"생성 요청의 접수 여부를 확인하세요."};
      } else {
        clearModel?.();
        clear(ticket);
        queued = null;
        failure = {request_id, message:"샷 전환을 확인하지 못했습니다. 다시 선택하세요."};
      }
      paint();
    };
    ticket.timer = setTimeout(failed, HMB_SEEDANCE_PREVIEW_ACTION_WATCHDOG_MS);
    const command = {schema:HMB_GENERATOR_ROW_ACTION, version:1, action, shot_uuid, request_id,
      channel_uuid:state.shot_catalog.channel_uuid, catalog_generation:state.shot_catalog.generation,
      expected_revision:state.execution_mode_revision, expected_instance:state.execution_mode_instance};
    paint();
    try {
      const response = props().onChange(command);
      if (!rowAction && switching === ticket) {
        ticket.sent = true;
        project(rows().find(item => item.shot_uuid === current()));
      }
      Promise.resolve(response).then(result => {
        // A successful dispatch still needs the matching shot receipt.
        if (hmbSeedanceDispatchRejected(result)) failed();
      }, failed);
    } catch { failed(); }
  };
  const click = event => {
    const button = event.target?.closest?.("[data-generator-run],[data-generator-select],[data-generator-indicator],[data-generator-reset]");
    const el = button?.closest(".hmb-generator-row"), id = el?.dataset.shotUuid;
    if (!el || button.disabled || items.get(id)?.el !== el ||
        (event.detail > 1 && button.matches("[data-generator-run],[data-generator-reset]"))) return;
    event.preventDefault();
    event.stopPropagation();
    if (button.hasAttribute("data-generator-reset")) {
      if (confirmation?.modal.open) return;
      const shot = rows().find(row => row.shot_uuid === id);
      const page = current(), revision = state.execution_mode_revision, generation = state.shot_catalog.generation;
      const valid = () => !button.disabled && canSend() && !switching && current() === page &&
        state.execution_mode_revision === revision && state.shot_catalog.generation === generation &&
        !container.__hmbSeedanceDraftPending && rows().some(row => row.shot_uuid === id && !locked(row) &&
          row.number === shot.number && row.name === shot.name && row.revision === shot.revision);
      if (shot && valid()) confirmation = hmbConfirmShotReset(button, shot,
        "선택한 샷의 제네레이터를 초기화 할까요?",
        "기존. 영상 · 정보 · 설정은 유지하고 오류·이전 요청·실행 상태만 초기화", valid, () => send("reset", id));
    } else if (button.hasAttribute("data-generator-run")) send("run", id);
    else if (id !== current()) send("open", id);
  };
  const changeMode = () => {
    if (!state.shot_manager || mode.disabled) { paint(); return; }
    const options = hmbSeedanceShotOptions(state);
    const target = mode.value === "only" ? options.find(item => item.only) :
      options.find(item => item.shot_uuid && item.shot_uuid === state.shot_manager.last_shot_uuid) ||
      options.find(item => item.shot_uuid);
    if (!target) { paint(); return; }
    select.value = target.key;
    selectShot();
  };
  mode.addEventListener("change", changeMode);
  const isolate = event => {
    if (event.button === 0 && event.target?.closest?.(".hmb-generator-row button")) event.stopPropagation();
  };
  for (const group of [head,tail]) {
    group.addEventListener("click", click);
    group.addEventListener("pointerdown", isolate);
    group.addEventListener("mousedown", isolate);
    group.addEventListener("dblclick", isolate);
  }
  // Header ACK and native field replacement are separate SDK updates.
  // Keep the last committed split until the proper output row is mounted.
  // Ignore hidden measuring copies, folded forms and older SDK payloads.
  const layoutPending = ticket => {
    const output = state.shot_manager?.editor_output;
    const Observer = doc.defaultView?.MutationObserver;
    if (!output || !stack || measuring || !Observer || ticket.layoutExpired) return false;
    const has = name => stack.querySelector(`:scope > [data-stack-row] [data-parameter-name="${name}"], [data-testid="node-body-scroll"] [data-stack-row] [data-parameter-name="${name}"]`);
    const other = output === "output_file" ? "kling_output_file" : "output_file";
    if (has(output) || (!ticket.layoutObserver && !has(other))) return false;
    if (!ticket.layoutObserver) {
      const check = () => {
        if (!disposed && switching === ticket && (ticket.layoutExpired || has(output)))
          control.update(state);
      };
      ticket.layoutObserver = new Observer(check);
      ticket.layoutObserver.observe(stack, {childList:true, subtree:true, attributes:true, attributeFilter:["data-parameter-name"]});
      // A collapsed or detached stock control must never strand a valid ACK.
      ticket.layoutTimer = setTimeout(() => { ticket.layoutExpired = true; check(); }, 700);
    }
    return true;
  };
  const control = {
    get switching() { return Boolean(switching); },
    get running() { return rendering(); },
    update(next) {
      if (disposed) return;
      state = next;
      const identity = [state.execution_mode_instance, state.shot_catalog.channel_uuid,
        state.shot_catalog.publisher_instance_uuid].join("/");
      if (identity !== scope || !state.shot_manager) { reset(); scope = identity; }
      // Renumbering a catalog invalidates an outstanding editor switch, but
      // never establishes that a submitted render was refused.
      if (switching && (!binding() || switching.generation !== state.shot_catalog.generation)) {
        clearModel?.();
        clear(switching);
        queued = null;
      }
      const ack = state.shot_manager?.request_id;
      if (failure && failure.request_id === ack) failure = null;
      for (const [id, ticket] of runs) {
        if (ticket.request_id === ack || rows().some(row => row.shot_uuid === id && row.running)) {
          if (failure?.request_id === ticket.request_id) failure = null;
          clear(ticket);
        }
      }
      const applied = switching && state.shot.shot_uuid === switching.shot_uuid;
      if (switching && ack === switching.request_id && (applied || state.shot_manager.error)) {
        if (applied && (!queued || queued === switching.shot_uuid) && !state.shot_manager.error) {
          if (layoutPending(switching)) {
            paint();
            return;
          }
          reflectModel(switching.layoutExpired ? "" : state.shot_manager.editor_model);
        } else if (state.shot_manager.error) clearModel?.();
        clear(switching);
        const follow = queued;
        queued = null;
        if (follow && !state.shot_manager.error && follow !== current() &&
            canSend() && rows().some(row => row.shot_uuid === follow)) return send("open", follow);
        if (follow && follow !== current()) clearModel?.();
      }
      paint();
    },
    cleanup() {
      disposed = true;
      reset();
      mode.removeEventListener("change", changeMode);
      for (const group of [head,tail]) {
        group.removeEventListener("click", click);
        group.removeEventListener("pointerdown", isolate);
        group.removeEventListener("mousedown", isolate);
        group.removeEventListener("dblclick", isolate);
      }
      releaseStack();
      items.clear();
    },
  };
  return control;
}

function hmbSeedanceDispatchRejected(result) {
  return result === false || result?.ok === false || result?.success === false;
}

function hmbNativeUiImplementation(container, props) {
  if (!container) return { cleanup() {}, update() {} };
  const gallery = props?.parameterName === "HMB_SEEDANCE_GALLERY"
      || container.closest?.('[data-parameter-name="HMB_SEEDANCE_GALLERY"]');
  const source = gallery ? null : hmbSeedanceShotSource(props);
  if (gallery || [HMB_SEEDANCE_GALLERY_SCHEMA, HMB_SEEDANCE_GALLERY_ACTION].includes(source.schema)) {
    return hmbSeedanceGalleryWidget(container, props);
  }
  if (source.schema === HMB_SEEDANCE_ONLY_SHOT_SCHEMA) {
    return hmbSeedanceOnlyShotWidget(container, props);
  }
  if (hmbSeedancePreflightContainer(container, props)) return hmbSeedanceRetiredPreflight(container);
  if (hmbSeedanceCommandProps(props) || hmbSeedanceCommandContainer(container)) {
    return hmbSeedanceCommandBridgeWidget(container, props);
  }
  if (hmbSeedanceBrokerContainer(container)) {
    return hmbSeedanceBrokerSettingsWidget(container, props);
  }
  delete container.__hmbSeedancePreviewDisposed;
  const latest = props || container.__hmbSeedanceLatestProps || {};
  const resolved = hmbSeedanceResolveShotEcho(container, latest, latest === props ? source : undefined);
  container.__hmbSeedanceLatestProps = resolved.props;
  const previousCleanup = container.__hmbSeedanceCleanup;
  // A factory call with new props is an authoritative lifecycle refresh, just
  // like update(). Invalidate any optimistic promise before accepting it so a
  // late rejection cannot roll the refreshed selector back.
  if (typeof previousCleanup === "function" && !resolved.stale) hmbSeedanceNextChangeOwner(container);
  if (typeof previousCleanup === "function" && refresh(container, resolved.props, resolved)) {
    return {
      cleanup: container.__hmbSeedanceCleanupProxy,
      update(nextProps) {
        if (container.__hmbSeedanceCleanup !== previousCleanup) return;
        const incoming = nextProps || container.__hmbSeedanceLatestProps || {};
        const next = hmbSeedanceResolveShotEcho(container, incoming);
        if (next.rowEcho) return;
        if (!next.stale) hmbSeedanceNextChangeOwner(container);
        container.__hmbSeedanceLatestProps = next.props;
        if (!refresh(container, next.props, next)) {
          HMBSeedanceGenerationWidget(container, next.props);
        }
      },
    };
  }
  if (typeof previousCleanup === "function") previousCleanup();
  if (typeof container.__hmbSeedanceCleanupProxy !== "function") {
    container.__hmbSeedanceCleanupProxy = () => {
      const cleanup = container.__hmbSeedanceCleanup;
      if (typeof cleanup === "function") cleanup();
    };
  }
  const initialSource = resolved.source ?? hmbSeedanceShotSource(resolved.props);
  const initialState = resolved.state ?? hmbSeedanceStateFromSource(initialSource);
  container.__hmbSeedanceProductionShotRunToken = hmbSeedanceProductionShotRunToken(initialSource);
  // The palette lives on each header and is refreshed when its shot changes.
  // Reuse the same sheet across all five shots without reordering its rules.
  const head = hmbGeneratorMarkup(container, render(initialState), "hmb-seedance-header-style");
  container.innerHTML = hmbGeneratorMarkup(container, head, "hmb-seedance-stack-style");
  syncLockedParameterRows(container, initialState);
  // Publish the selected row, controls and actual slot height together. The
  // header bridge can synchronously measure the slot when it announces ready.
  const select = container.querySelector?.(".hmb-seedance-shot__select");
  container.__hmbGeneratorRows = hmbGeneratorRows(container, select, onShotChange);
  syncGeneratorRows(container, initialState);
  const nativeHeader = hmbInstallNativeHeaderBridge(container, "HMBSeedanceGeneration", ".hmb-seedance-shot");
  container.__hmbSeedanceTitles = hmbSeedanceWatchTitles(container, initialState);
  const releaseFooter = decorateSeedanceFooter(container);
  hmbSeedanceSyncModelResetPrompt(container, initialState, resolved.props);
  hmbSeedanceSyncDraftAction(container, initialState);
  const draftStatusWatch = hmbSeedanceWatchDraftStatus(container);
  container.__hmbSeedanceDraftStatusWatch = draftStatusWatch;
  draftStatusWatch.update(initialState);
  hmbSeedanceSyncPreviewOverlay(container, initialState);
  installPreviewObserver(container);
  hmbSeedanceSyncRemotePromptEdge(container, initialState);
  const releaseGalleryJump = hmbGeneratorGalleryJump(container);
  const onFinalize = (event) => {
    if (container.__hmbGeneratorRows?.switching) return;
    const button = event.target?.closest?.("[data-hmb-seedance-finalize-draft],[data-hmb-seedance-final-target]");
    if (!button || button.disabled || button.hidden || event.detail > 1 || !container.contains(button)) return;
    event.preventDefault?.();
    event.stopPropagation?.();
    const state = hmbSeedanceShotState(container.__hmbSeedanceLatestProps || {});
    if (state.draft.cancel_available) hmbSeedanceRequestDraftCancel(container);
    else if (button.dataset.hmbSeedanceFinalTarget)
      hmbSeedanceRequestDraftFinal(container, button.dataset.hmbSeedanceFinalTarget);
    else {
      const quality = button.parentElement.querySelector("[data-hmb-seedance-final-resolution]");
      hmbSeedanceRequestDraftFinal(container, quality.value);
    }
  };
  const onFinalResolutionChange = event => {
    if (container.__hmbGeneratorRows?.switching) return;
    const quality = event.target;
    if (!quality?.matches?.("[data-hmb-seedance-final-resolution]") || quality.disabled || quality.hidden
      || !HMB_SEEDANCE_FINAL_RESOLUTIONS.includes(quality.value) || !container.contains(quality)) return;
    event.stopPropagation();
    const state = hmbSeedanceShotState(container.__hmbSeedanceLatestProps || {});
    const selection = draftFinalSelection(hmbSeedanceNodeRoot(container), state, draftScope(state), false);
    if (selection) {
      selection.resolution = quality.value;
      hmbSeedanceSyncDraftAction(container, state);
    }
  };
  container.addEventListener?.("click", onFinalize);
  container.addEventListener?.("change", onFinalResolutionChange);
  function onShotChange() {
    const liveProps = container.__hmbSeedanceLatestProps || {};
    const previousProps = liveProps;
    const previousState = hmbSeedanceShotState(liveProps);
    const selected = hmbSeedanceShotOptions(previousState).find((item) => item.key === select?.value);
    if (container.__hmbGeneratorRows?.switching || container.__hmbGeneratorRows?.running || hmbSeedanceShotLocked(previousState) ||
        !selected || typeof liveProps.onChange !== "function") {
      refresh(container, liveProps);
      return;
    }
    const next = hmbSeedanceShotState(liveProps);
    if (selected.waiting) {
      refresh(container, liveProps);
      return;
    }
    next.shot = {
      channel_uuid: selected.channel_uuid,
      shot_uuid: selected.shot_uuid,
      number: selected.number,
      name: selected.name,
    };
    if (previousState.execution_mode) {
      if (!previousState.execution_mode_instance) { refresh(container, liveProps); return; }
      next.selection_request = { schema: HMB_SEEDANCE_MODE_SELECTION_SCHEMA, version: 1,
        expected_revision: previousState.execution_mode_revision,
        expected_instance: previousState.execution_mode_instance, mode: selected.only ? "only" : "shot" };
    }
    // An optimistic Shot change cannot carry the previous Shot's completed Draft.
    next.draft = hmbSeedanceDraftState({ cancel_available: next.draft.cancel_available, active_job_id: next.draft.active_job_id });
    const optimisticProps = { ...liveProps, value: next, parameterValue: next, defaultValue: next };
    if (previousState.execution_mode_instance && container.__hmbSeedancePendingShot?.expectedInstance) {
      // Keep only the user's latest choice while one CAS request is awaiting
      // acknowledgement. Sending it now would reuse the old intent revision.
      const key = selected.only ? HMB_SHOT_ONLY_KEY : selected.key;
      if (key === container.__hmbSeedancePendingShot.targetKey) delete container.__hmbSeedanceQueuedShot;
      else container.__hmbSeedanceQueuedShot = { key, channel_uuid: selected.channel_uuid, shot_uuid: selected.shot_uuid };
      container.__hmbSeedanceLatestProps = optimisticProps;
      refresh(container, optimisticProps);
      return;
    }
    // Preserve the prior descriptor until retained mode has removed or
    // replaced the real edge. This prevents a cable flash during transition.
    const owner = hmbSeedanceNextChangeOwner(container);
    const previousKey = hmbSeedanceShotKey(previousState);
    const blockedKeys = new Set(container.__hmbSeedancePendingShot?.blockedKeys || []);
    blockedKeys.add(previousKey);
    container.__hmbSeedancePendingShot = {
      targetKey: selected.only ? HMB_SHOT_ONLY_KEY : selected.key, blockedKeys,
      ...(previousState.execution_mode_instance ? {
        expectedInstance: previousState.execution_mode_instance,
        expectedRevision: previousState.execution_mode_revision,
        targetMode: selected.only ? "only" : "shot",
      } : {}),
    };
    if (previousState.execution_mode_instance) {
      const ticket = container.__hmbSeedancePendingShot;
      container.__hmbSeedanceShotSelectionTimeout = setTimeout(() => {
        if (container.__hmbSeedancePendingShot !== ticket) return;
        hmbSeedanceClearShotSelection(container, true);
        hmbSeedanceNextChangeOwner(container);
        const canonical = container.__hmbSeedanceModeBaseline || previousState;
        const currentProps = container.__hmbSeedanceLatestProps || liveProps;
        container.__hmbSeedanceLatestProps = { ...currentProps, value: canonical, parameterValue: canonical, defaultValue: canonical };
        const message = "선택 적용 응답을 확인하지 못했습니다. 다시 선택하세요.";
        container.__hmbSeedanceUnconfirmedSelection = { ...ticket, message };
        container.__hmbSeedanceModeSelectionError = message;
        refresh(container, container.__hmbSeedanceLatestProps);
      }, HMB_SEEDANCE_PREVIEW_ACTION_WATCHDOG_MS);
      container.__hmbSeedanceShotSelectionTimeout?.unref?.();
    }
    const accept = () => {
      if (!hmbSeedanceOwnsChange(container, owner)) return;
      container.__hmbSeedanceLatestProps = optimisticProps;
      delete container.__hmbSeedanceShotChangeError;
      delete container.__hmbSeedanceModeSelectionError;
      delete container.__hmbSeedanceUnconfirmedSelection;
      refresh(container, optimisticProps);
    };
    const rollback = (error) => {
      if (!hmbSeedanceOwnsChange(container, owner)) return;
      hmbSeedanceClearShotSelection(container, true);
      container.__hmbSeedanceLatestProps = previousProps;
      container.__hmbSeedanceShotChangeError = String(
        error?.message || error || "Shot selection publication failed",
      );
      refresh(container, previousProps);
    };
    accept();
    let result;
    // The row summary is display-only. A mode change carries the original
    // selection contract, never an echoed run state or receipt.
    const {shot_manager: _manager, ...request} = next;
    try { result = liveProps.onChange(request); } catch (error) { rollback(error); return; }
    const checkReply = value => {
      if (hmbSeedanceDispatchRejected(value)) rollback(new Error("샷 모드를 변경하지 못했습니다. 다시 선택하세요."));
    };
    if (result && typeof result.then === "function") Promise.resolve(result).then(checkReply, rollback);
    else checkReply(result);
  }
  container.__hmbSeedanceFlushShotQueue = () => {
    const queued = container.__hmbSeedanceQueuedShot;
    if (!queued || container.__hmbSeedancePendingShot) return;
    delete container.__hmbSeedanceQueuedShot;
    const state = hmbSeedanceShotState(container.__hmbSeedanceLatestProps || {});
    if (hmbSeedanceShotKey(state) === queued.key) return;
    const target = hmbSeedanceShotOptions(state).find((option) => !option.waiting && option.key === queued.key);
    if (!target) {
      container.__hmbSeedanceModeSelectionError = "선택한 샷을 사용할 수 없습니다. 다시 선택하세요.";
      hmbSeedanceSetStatus(container, container.__hmbSeedanceModeSelectionError);
      return;
    }
    if (select) select.value = target.key;
    onShotChange();
  };
  select?.addEventListener?.("change", onShotChange);
  const guardDelete = (event) => { if (!hmbNativeHeaderTarget(event.target)) hmbGuardSelectedNodeKeyboardDelete(container, event); };
  if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
    window.addEventListener("keydown", guardDelete, true);
  }
  const stopInteriorDelete = (event) => {
    if (hmbNativeHeaderTarget(event.target)) return;
    if (["Backspace", "Delete"].includes(event?.key)) event.stopPropagation?.();
  };
  const stopInteriorSelection = (event) => {
    if (hmbNativeHeaderTarget(event.target)) return;
    if (nativeHeader.active && !event.target?.closest?.("button,input,select,textarea")) return;
    if (Number(event?.button) !== 1) event.stopPropagation?.();
  };
  container.addEventListener?.("keydown", stopInteriorDelete);
  container.addEventListener?.("pointerdown", stopInteriorSelection);
  const cleanup = () => {
    container.__hmbSeedanceProductionShotRunNotice?.close();
    draftStatusWatch.cleanup();
    delete container.__hmbSeedanceDraftStatusWatch;
    delete container.__hmbSeedanceProductionShotRunToken;
    container.__hmbSeedanceModelResetPrompt?.dispose();
    container.__hmbSeedanceTitles?.cleanup();
    delete container.__hmbSeedanceTitles;
    nativeHeader.cleanup();
    releaseGalleryJump();
    container.__hmbGeneratorRows?.cleanup();
    delete container.__hmbGeneratorRows;
    releaseFooter();
    syncLockedParameterRows(container, null);
    hmbSeedanceCleanupRemotePromptEdge(container);
    hmbSeedanceCleanupPreviewOverlay(container);
    if (typeof window !== "undefined" && typeof window.removeEventListener === "function") {
      window.removeEventListener("keydown", guardDelete, true);
    }
    container.removeEventListener?.("keydown", stopInteriorDelete);
    container.removeEventListener?.("pointerdown", stopInteriorSelection);
    select?.removeEventListener?.("change", onShotChange);
    container.removeEventListener?.("click", onFinalize);
    container.removeEventListener?.("change", onFinalResolutionChange);
    if (container.__hmbSeedanceCleanup === cleanup) delete container.__hmbSeedanceCleanup;
    delete container.__hmbSeedanceLatestProps;
    delete container.__hmbSeedanceShotChangeError;
    hmbSeedanceClearShotSelection(container, true);
    delete container.__hmbSeedanceFlushShotQueue;
    delete container.__hmbSeedanceModeSelectionError;
    delete container.__hmbSeedanceUnconfirmedSelection;
    delete container.__hmbSeedanceModeBaseline;
    delete container.__hmbSeedanceRetiredModeInstances;
    // Invalidate promise callbacks from this lifecycle without resetting the
    // monotonic token. A remount can otherwise reuse owner=1 and let an old
    // rejection roll the new selector back.
    hmbSeedanceNextChangeOwner(container);
    container.innerHTML = "";
  };
  container.__hmbSeedanceCleanup = cleanup;
  return {
    cleanup: container.__hmbSeedanceCleanupProxy,
    update(nextProps) {
      if (container.__hmbSeedanceCleanup !== cleanup) return;
      const incoming = nextProps || container.__hmbSeedanceLatestProps || {};
      const next = hmbSeedanceResolveShotEcho(container, incoming);
      if (next.rowEcho) return;
      if (!next.stale) hmbSeedanceNextChangeOwner(container);
      container.__hmbSeedanceLatestProps = next.props;
      if (!refresh(container, next.props, next)) {
        HMBSeedanceGenerationWidget(container, next.props);
      }
    },
  };
}


// HMB_NATIVE_DISABLED_ADAPTER_V1_BEGIN -- identical module-local adapter.
const HMB_NATIVE_UI_CALLBACKS = new WeakMap();
function hmbNativeUiReadCommand(value, kind) {
  let v = value;
  if (typeof v === "string") { try { v = JSON.parse(v); } catch { return false; } }
  if (!v || typeof v !== "object") return false;
  if (kind === "thumbnail") return v.schema === "hmb-image-asset-thumbnail-bridge"
    && ["hydrate", "catalog_probe", "catalog_page"].includes(v.operation);
  if (kind === "seedance") return (v.schema === "hmb-seedance-refresh-command"
    && ["refresh_existing", "cancel_draft_final", "open_gallery"].includes(v.action))
    || (v.schema === "hmb-seedance-render-preflight" && ["inspect", "cancel"].includes(v.action))
    || (v.schema === "hmb-seedance-shot-ui" && v.request?.action === "refresh_existing");
  if (kind === "agent") return v.schema === "hmb-agent-shot-row"
    && ["refresh", "cancel_selected"].includes(v.action?.kind);
  if (kind === "finish") return v.ui_transport?.schema === "hmb-finish-ui-transport"
    && v.ui_transport.operation === "refresh";
  if (kind === "lut") return (v.__hmb_color_lut_command__ || v).action === "cancel";
  const command = v.__hmb_picker_command__ || v;
  return ["picker", "picker-bridge"].includes(kind) && command.schema === "hmb-picker-command"
    && (["stop_read", "cancel_pending", "cancel_generate", "cancel_video_import"].includes(command.action)
      || (command.action === "video_tools" && command.payload?.op === "cancel"));
}
// Locked echoes use only primitive/raw-string identity: no state clone/hash.
// Complex values keep the original ownership-preserving update path.
function hmbNativeUiLockedEchoKey(props) {
  if (!props?.disabled || Object.getOwnPropertySymbols(props).length) return null;
  const result = [typeof props.onChange === "function", typeof props.onCommand === "function"];
  for (const key of Object.keys(props)) {
    if (["onChange", "onCommand"].includes(key)) continue;
    const property = Object.getOwnPropertyDescriptor(props, key);
    if (!property || !Object.hasOwn(property, "value")) return null;
    const value = property.value, type = typeof value;
    if (key === "ui_options" && value !== null && type === "object") {
      const prototype = Object.getPrototypeOf(value), keys = Object.keys(value);
      if ((prototype !== Object.prototype && prototype !== null) || keys.length > 64 || Object.getOwnPropertySymbols(value).length) return null;
      result.push(key, "flat-options", keys.length);
      for (const option of keys) {
        const descriptor = Object.getOwnPropertyDescriptor(value, option);
        if (!descriptor || !Object.hasOwn(descriptor, "value")) return null;
        const field = descriptor.value, fieldType = typeof field;
        if (field !== null && !["undefined", "boolean", "string", "number"].includes(fieldType)) return null;
        if (fieldType === "number" && !Number.isFinite(field)) return null;
        result.push(option, field);
      }
      continue;
    }
    if (value !== null && !["undefined", "boolean", "string", "number"].includes(type)) return null;
    if (type === "number" && !Number.isFinite(value)) return null;
    result.push(key, "primitive", value);
  }
  return result;
}
function hmbNativeUiLockedEchoMatches(next, previous) {
  return next !== null && previous != null && next.length === previous.length
    && next.every((value, index) => Object.is(value, previous[index]));
}
function hmbNativeUiContract(container, props, mount, policy) {
  if (!container) return mount(container, props);
  let c = container.__hmbNativeUiContract;
  if (c && c.kind !== policy.kind) { c.proxy.cleanup(); c = null; }
  if (!c) {
    c = { kind: policy.kind, active: true, props: {}, handle: null, originals: new Map(), observer: null, listening: false };
    const events = ["pointerdown", "mousedown", "click", "dblclick", "keydown", "beforeinput", "input", "change", "paste", "drop", "dragstart", "submit"];
    c.allowed = target => Boolean(target?.matches?.("video,audio")) || Boolean(policy.allowControl?.(target, c.props, container));
    c.guard = event => {
      if (!c.active || !c.props.disabled || c.allowed(event.target)) return;
      event.preventDefault?.(); event.stopImmediatePropagation?.(); event.stopPropagation?.();
    };
    c.restore = () => {
      c.observer?.disconnect?.();
      if (c.listening) { for (const name of events) container.removeEventListener?.(name, c.guard, true); c.listening = false; }
      for (const [el, old] of c.originals) {
        if ("disabled" in el && el.disabled !== old.disabled) el.disabled = old.disabled;
        if (old.editable !== null && el.getAttribute?.("contenteditable") !== old.editable) el.setAttribute?.("contenteditable", old.editable);
      }
      c.originals.clear();
    };
    c.sync = () => {
      // The normal enabled path adds no observers, DOM queries/writes or timers.
      if (!c.active || !c.props.disabled) return;
      if (!c.listening) { for (const name of events) container.addEventListener?.(name, c.guard, true); c.listening = true; }
      for (const [el] of c.originals) if (container.contains && !container.contains(el)) c.originals.delete(el);
      for (const el of container.querySelectorAll?.("button,input,select,textarea,[contenteditable='true']") || []) {
        if (c.allowed(el)) continue;
        if (!c.originals.has(el)) c.originals.set(el, { disabled: Boolean(el.disabled), editable: el.getAttribute?.("contenteditable") ?? null });
        if ("disabled" in el && !el.disabled) el.disabled = true;
        if (el.getAttribute?.("contenteditable") === "true") el.setAttribute?.("contenteditable", "false");
      }
      if (!c.observer) {
        const Observer = container.ownerDocument?.defaultView?.MutationObserver;
        if (Observer) c.observer = new Observer(records => {
          // Progress labels replace text nodes without changing any controls.
          for (const record of records) {
            if (record.type !== "childList") return c.sync();
            for (const node of record.addedNodes) if (node.nodeType !== 3) return c.sync();
            for (const node of record.removedNodes) if (node.nodeType !== 3) return c.sync();
          }
        });
      }
      c.observer?.observe?.(container, { childList: true, subtree: true, attributes: true, attributeFilter: ["disabled", "contenteditable"] });
    };
    c.wrap = () => {
      const p = { ...c.props }, cells = {};
      for (const name of ["onChange", "onCommand"]) if (typeof p[name] === "function") {
        const cell = { callback: HMB_NATIVE_UI_CALLBACKS.get(p[name]) || p[name] };
        cells[name] = cell;
        const fn = (...args) => {
          if (!c.active) throw new Error("This widget is no longer mounted.");
          if (c.props.disabled && !hmbNativeUiReadCommand(args[0], c.kind)) throw new Error("This control is disabled by Griptape.");
          return cell.callback?.(...args);
        };
        HMB_NATIVE_UI_CALLBACKS.set(fn, cell.callback); p[name] = fn;
      }
      c.callbackCells = cells; return p;
    };
    c.refreshCallbacks = () => {
      for (const [name, cell] of Object.entries(c.callbackCells || {})) {
        const current = c.props[name]; cell.callback = HMB_NATIVE_UI_CALLBACKS.get(current) || current;
      }
    };
    c.proxy = {
      update(nextProps) {
        if (!c.active || c.closing) return;
        const incoming = nextProps || {}, echoKey = hmbNativeUiLockedEchoKey(incoming);
        if (hmbNativeUiLockedEchoMatches(echoKey, c.lockedEchoKey)) { c.props = incoming; c.refreshCallbacks(); return; }
        c.lockedEchoKey = null; c.restore(); c.props = incoming; const next = c.wrap();
        if (typeof c.handle?.update === "function") c.handle.update(next);
        else c.handle = mount(container, next);
        c.sync(); c.lockedEchoKey = c.props === incoming ? echoKey : null;
      },
      cleanup() {
        if (!c.active || c.closing) return; c.closing = true; c.restore();
        try {
          // Preserve the implementation's synchronous final authored-value flush.
          if (typeof c.handle === "function") c.handle(); else c.handle?.cleanup?.();
        } finally {
          c.active = false;
          if (container.__hmbNativeUiContract === c) delete container.__hmbNativeUiContract;
        }
      },
    };
    container.__hmbNativeUiContract = c;
  }
  const incoming = props || c.props || {}, echoKey = hmbNativeUiLockedEchoKey(incoming);
  if (c.handle && hmbNativeUiLockedEchoMatches(echoKey, c.lockedEchoKey)) { c.props = incoming; c.refreshCallbacks(); return c.proxy; }
  c.lockedEchoKey = null; c.restore(); c.props = incoming; c.handle = mount(container, c.wrap()); c.sync(); c.lockedEchoKey = c.props === incoming ? echoKey : null; return c.proxy;
}
// HMB_NATIVE_DISABLED_ADAPTER_V1_END

function hmbNativeStockSafetyImplementation(container, props) {
  return hmbNativeUiContract(container, props, hmbNativeUiImplementation, { kind: "seedance", allowControl: (target, props) => {
    const el = target?.closest?.("button,input,select,textarea") || target;
    if (el?.closest?.(".hmb-video-gallery")) {
      return !!el.matches?.("[data-gallery-open],[data-gallery-nav],[data-gallery-close],[data-gallery-expand],[data-gallery-shift],[data-gallery-sequence]");
    }
    // The disabled adapter visits every control. Only recovery and draft
    // cancellation depend on the current shot data.
    return hmbNativeHeaderTarget(target)
      || Boolean(el?.matches?.("[data-hmb-seedance-preview-action]") && hmbSeedanceShotState(props).generation.action === "refresh_existing")
      || Boolean(el?.matches?.("[data-hmb-seedance-finalize-draft]") && hmbSeedanceShotState(props).draft.cancel_available)
      || Boolean(el?.matches?.("[data-gallery-jump]"));
  } });
}

// HMB_NATIVE_STOCK_SAFETY_V1_BEGIN
// Stock edit actions are owned by Griptape and the engine. Widgets only manage scrolling.
// Griptape loads each widget as a separate module. One selection per editor
// document also covers stock parameter fields rendered beside an HMB widget.
function hmbAcquireCanvasWheel(container) {
  const node = container?.matches?.(".widget-container") && container.closest?.(".react-flow__node");
  const doc = container?.ownerDocument, win = doc?.defaultView;
  if (!node?.closest?.(".react-flow") || !win?.WheelEvent) return null;
  const key = "__HMB_CANVAS_WHEEL_SELECTION_V1__";
  let router = doc[key];
  if (!router) {
    const nodes = new Map();
    let selected = null;
    const activeScroll = "data-hmb-active-scroll";
    const activeSelector = `[${activeScroll}]`;
    const outlineStyle = doc.createElement("style");
    outlineStyle.textContent = `.react-flow .react-flow__node.nowheel ${activeSelector} {
      outline: 2px solid #4dd8ff !important;
      outline-offset: -2px !important;
      anchor-name: --hmb-selected-viewport;
      overscroll-behavior: contain !important;
    }
    .react-flow [data-hmb-scroll-frame] {
      position: absolute !important;
      position-anchor: --hmb-selected-viewport;
      top: anchor(top); left: anchor(left);
      width: anchor-size(width); height: anchor-size(height);
      box-sizing: border-box; border: 2px solid #4dd8ff;
      padding: 0; margin: 0; background: transparent;
      pointer-events: none !important; z-index: 1000;
    }`;
    doc.head.appendChild(outlineStyle);
    // Paint above composited thumbnails and sticky headers, outside the scrolling
    // content. CSS anchors follow native scroll, resize and React Flow zoom.
    const frame = doc.createElement("span");
    frame.setAttribute("data-hmb-scroll-frame", "");
    frame.setAttribute("aria-hidden", "true");
    const anchored = win.CSS?.supports("position-anchor", "--hmb-selected-viewport")
      && win.CSS.supports("width", "anchor-size(width)");
    const modal = "dialog,[role='dialog'],[aria-modal='true'],[role='menu'],[role='listbox']:not(select),[data-registration-backdrop],[data-refresh-review-backdrop]";
    const hasScroll = (element, horizontal) => {
      const room = horizontal ? element.scrollWidth - element.clientWidth : element.scrollHeight - element.clientHeight;
      if (room <= 1) return false;
      const style = win.getComputedStyle(element);
      return /^(auto|scroll|overlay)$/.test(horizontal ? style.overflowX : style.overflowY);
    };
    const canScroll = surface => hasScroll(surface, false) || hasScroll(surface, true);
    const surfaceAt = (target, root) => {
      const group = target.closest?.("[data-hmb-scroll-viewport]");
      if (group && root.contains(group)) return group;
      for (let el = target; el && el !== root; el = el.parentElement) {
        if (el.matches?.("textarea")) return el;
        if (el.matches?.("select,input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit])")) return null;
        if (canScroll(el)) return el;
      }
      return null;
    };
    const syncOutline = () => {
      const surface = selected?.surface;
      if (!surface?.isConnected) return false;
      const scrollable = canScroll(surface);
      surface.toggleAttribute(activeScroll, scrollable);
      if (anchored && scrollable && frame.previousElementSibling !== surface) {
        frame.style.borderRadius = win.getComputedStyle(surface).borderRadius;
        surface.after(frame);
      } else if (!scrollable) {
        frame.remove();
      }
      return scrollable;
    };
    const resized = win.ResizeObserver && new win.ResizeObserver(syncOutline);
    const clearOutline = () => {
      const {root, surface} = selected;
      frame.remove();
      surface.removeAttribute(activeScroll);
      for (const copy of root.querySelectorAll(activeSelector)) copy.removeAttribute(activeScroll);
      for (const copy of root.querySelectorAll("[data-hmb-scroll-frame]")) copy.remove();
    };
    const restoreViewport = () => {
      const {root, key} = selected;
      if (!key || !root.isConnected) return false;
      const matches = [...root.querySelectorAll("[data-hmb-wheel-key]")].filter(el => el.dataset.hmbWheelKey === key);
      if (matches.length !== 1) return false;
      activate(root, matches[0]);
      return true;
    };
    const changed = win.MutationObserver && new win.MutationObserver(records => {
      if (!selected) return;
      const {root, surface} = selected;
      if (!root.contains(surface)) {
        if (restoreViewport()) return;
        changed.disconnect();
        resized?.disconnect();
        clearOutline();
        // Give the renderer one turn to attach the replacement. Release the
        // detached card tree even if there is no subsequent pointer event.
        const detached = selected;
        win.setTimeout(() => {
          if (selected === detached && !restoreViewport()) clear();
        }, 0);
        return;
      }
      if (selected.key !== surface.dataset.hmbWheelKey) { clear(); return; }
      // A cloned field inherits attributes, but only the original owns the wheel.
      for (const record of records) {
        for (const added of record.addedNodes) {
          if (added.nodeType !== 1 || added === frame || !root.contains(added)) continue;
          if (added.hasAttribute("data-hmb-scroll-frame")) {
            added.remove();
            continue;
          }
          if (added !== surface && added.hasAttribute(activeScroll)) added.removeAttribute(activeScroll);
          if (!added.firstElementChild) continue;
          for (const copy of added.querySelectorAll(`${activeSelector},[data-hmb-scroll-frame]`)) {
            if (copy.hasAttribute("data-hmb-scroll-frame")) {
              if (copy !== frame) copy.remove();
            } else if (copy !== surface) copy.removeAttribute(activeScroll);
          }
        }
      }
      if (records.some(record => surface.contains(record.target))
          || (anchored && surface.hasAttribute(activeScroll) && frame.previousElementSibling !== surface)) syncOutline();
    });
    const clear = () => {
      if (!selected) return;
      const {surface, root, addedNoWheel, previousOverscroll} = selected;
      changed?.disconnect();
      resized?.disconnect();
      surface.removeEventListener("input", syncOutline, true);
      surface.removeEventListener("load", syncOutline, true);
      clearOutline();
      if (addedNoWheel && root.classList.contains("nowheel")) root.classList.remove("nowheel");
      if (surface.style.overscrollBehavior === "contain") surface.style.overscrollBehavior = previousOverscroll;
      selected = null;
    };
    const activate = (root, surface) => {
      if (surface === selected?.surface) return;
      clear();
      if (!surface) return;
      // Some widget renderers use the viewport className as their scroll
      // restoration key. Put the native wheel filter on the stock node only.
      selected = {root, surface, key:surface.dataset.hmbWheelKey, addedNoWheel: !root.classList.contains("nowheel"), previousOverscroll: surface.style.overscrollBehavior};
      if (selected.addedNoWheel) root.classList.add("nowheel");
      surface.style.overscrollBehavior = "contain";
      syncOutline();
      surface.addEventListener("input", syncOutline, true);
      surface.addEventListener("load", syncOutline, true);
      resized?.observe(surface);
      changed?.observe(root, {subtree:true, childList:true});
      changed?.observe(surface, {subtree:true, childList:true, characterData:true,
        attributes:true, attributeFilter:[activeScroll,"data-hmb-wheel-key","class","style","hidden","rows"]});
    };
    const select = event => {
      if (event.button !== 0 || event.isPrimary === false) return;
      const target = event.target, root = target?.closest?.(".react-flow__node");
      activate(root, nodes.has(root) && !target.closest(modal) ? surfaceAt(target, root) : null);
    };
    const actionAt = target => target.closest("button,textarea,[data-asset],[data-asset-key],[data-video-uid],[data-group-path],[data-instance]");
    const actionKey = element => element && Array.from(element.attributes)
      .filter(a => a.name !== activeScroll && (a.name === "id" || a.name === "name" || a.name.startsWith("data-")))
      .map(a => JSON.stringify([a.name,a.value])).sort().join(",");
    const afterClick = event => {
      const current = selected;
      if (event.button !== 0 || !current) return;
      if (event.target?.matches?.(".react-flow__pane") && event.target.closest(".react-flow") === current.root.closest(".react-flow")) {
        clear();
        return;
      }
      if (!current.surface.contains(event.target)) return;
      const action = actionAt(event.target), identity = actionKey(action);
      if (!identity) return;
      const shotAt = el => actionKey(el.closest("[data-shot-row],[data-workspace-uuid],[data-shot-uuid]"));
      const shot = shotAt(action);
      // A card/folder button can repaint its list on click. Reacquire only
      // the same action and viewport under this completed pointer gesture.
      const {clientX, clientY} = event;
      win.setTimeout(() => {
        if (selected !== current || current.surface.isConnected) return;
        const hit = doc.elementFromPoint(clientX, clientY);
        if (!hit || hit.closest(".react-flow__node") !== current.root || hit.closest(modal)) return;
        const nextAction = actionAt(hit), next = surfaceAt(hit, current.root);
        if (next && next.dataset.hmbWheelKey === current.key && next.tagName === current.surface.tagName && next.className === current.surface.className
            && nextAction?.tagName === action.tagName && actionKey(nextAction) === identity
            && shotAt(nextAction) === shot) activate(current.root, next);
      }, 0);
    };
    const escape = event => { if (event.key === "Escape") clear(); };
    const wheel = event => {
      const target = event.target, root = target?.closest?.(".react-flow__node");
      if (!nodes.has(root) || event.defaultPrevented || target.closest(modal)) return;
      if (selected && !selected.root.contains(selected.surface) && !restoreViewport()) clear();
      if (selected && selected.key !== selected.surface.dataset.hmbWheelKey) clear();
      if (!event.ctrlKey && !event.metaKey && selected?.root === root && selected.surface.contains(target)) {
        const surface = selected.surface;
        if (surfaceAt(target, root) === surface && syncOutline()) {
          // Keep native scrolling and widget handlers (virtual lists and
          // horizontal card strips) on the original, trusted event.
          if (!root.classList.contains("nowheel")) root.classList.add("nowheel");
          return;
        }
      }
      // Stock parameters can stop wheel at React's capture phase, before
      // the widget sees it. Deliver one event at the same pointer position
      // to the native canvas handler, above those parameter-specific guards.
      event.preventDefault();
      event.stopPropagation();
      const canvasLayer = root.closest(".react-flow__nodes") || root.parentElement;
      canvasLayer.dispatchEvent(new win.WheelEvent("wheel", event));
    };
    doc.addEventListener("pointerdown", select, true);
    doc.addEventListener("click", afterClick, true);
    doc.addEventListener("keydown", escape, true);
    doc.addEventListener("wheel", wheel, {capture: true, passive: false});
    router = {acquire(root) {
      nodes.set(root, (nodes.get(root) || 0) + 1);
      return () => {
        const count = nodes.get(root) - 1;
        if (count) nodes.set(root, count);
        else {
          nodes.delete(root);
          if (selected?.root === root) clear();
        }
        if (nodes.size) return;
        doc.removeEventListener("pointerdown", select, true);
        doc.removeEventListener("click", afterClick, true);
        doc.removeEventListener("keydown", escape, true);
        doc.removeEventListener("wheel", wheel, true);
        outlineStyle.remove();
        delete doc[key];
      };
    }};
    doc[key] = router;
  }
  return router.acquire(node);
}

function hmbNativeStockSafetyContract(container, props, mount) {
  const previous = container?.__hmbNativeStockSafety;
  // The stock WidgetLoader adds nowheel to the entire widget host. Leave
  // wheel ownership to each HMB widget's concrete scroll surfaces instead.
  const canvasHost = container?.matches?.(".widget-container") && container.closest?.(".react-flow__node") ? container : null;
  const restoreWheelClass = previous?.active ? previous.restoreWheelClass : canvasHost?.classList.contains("nowheel");
  const handle = mount(container, props);
  if (!canvasHost) return handle;
  const releaseWheel = previous?.active ? previous.releaseWheel : hmbAcquireCanvasWheel(container);
  if (!releaseWheel) return handle;
  const allowCanvasWheel = () => {
    if (canvasHost?.classList.contains("nowheel")) canvasHost.classList.remove("nowheel");
  };
  allowCanvasWheel();
  if (previous?.active && previous.handle === handle) return previous.proxy;
  if (previous) previous.active = false;
  const state = { active: true, handle, restoreWheelClass, releaseWheel, proxy: null };
  state.proxy = {
    update(next) {
      if (!state.active) return;
      handle?.update?.(next);
      allowCanvasWheel();
    },
    cleanup() {
      if (!state.active) return;
      state.active = false;
      try { if (typeof handle === "function") handle(); else handle?.cleanup?.(); }
      finally {
        releaseWheel?.();
        if (container.__hmbNativeStockSafety === state) {
          if (restoreWheelClass) canvasHost?.classList.add("nowheel");
          delete container.__hmbNativeStockSafety;
        }
      }
    },
  };
  container.__hmbNativeStockSafety = state;
  return state.proxy;
}
// A host owns one empty DOM slot per field. No canvas, global bus or SDK is
// required. Values keep their native JSON/object representation, including
// false, zero and explicit clears. Only the host can advance its own sequence.
export function attachHmbPanel(mount, container, options) {
  const {id, field, emit, signal} = options;
  if (!container?.replaceChildren || typeof mount !== "function" || typeof emit !== "function"
      || typeof id !== "string" || !id.trim() || typeof field !== "string" || !field.trim()) {
    throw new TypeError("패널 위치, 노드 ID, 입력 항목 및 이벤트 함수를 확인하세요.");
  }
  if (signal?.aborted) throw signal.reason ?? new Error("이미 닫힌 패널입니다.");
  const key = Symbol.for("hmb.panel.owner.v1");
  container[key]?.dispose();
  let active = true, handle, sequence = -1, pending = false;
  const send = kind => (...args) => {
    if (active && container[key] === panel) return emit({id, field, kind, value:args[0], args});
  };
  let props = {
    nodeName:id, parameterName:field, value:options.value, ui_options:options.options ?? {},
    disabled:!!options.disabled, onChange:send("change"), onCommand:send("command"),
  };
  function release(h) {
    if (typeof h === "function") h();
    else h?.cleanup?.();
  }
  const panel = {
    update(event) {
      if (!active || !event || container[key] !== panel || event.id !== id || event.field !== field) return false;
      if (event.sequence !== undefined &&
          (!Number.isSafeInteger(event.sequence) || event.sequence <= sequence)) return false;
      if (!["value", "disabled", "options"].some(k => Object.hasOwn(event, k))) return false;
      const next = {...props};
      if (Object.hasOwn(event, "value")) next.value = event.value;
      if (Object.hasOwn(event, "disabled")) next.disabled = !!event.disabled;
      if (Object.hasOwn(event, "options")) next.ui_options = event.options ?? {};
      const prior = sequence, before = props;
      if (event.sequence !== undefined) sequence = event.sequence;
      props = next;
      try {
        if (handle) handle.update({...next});
        else pending = true; // A host may echo an initial refresh synchronously.
      } catch (error) {
        if (props === next) { sequence = prior; props = before; }
        throw error;
      }
      return true;
    },
    dispose() {
      if (!active) return;
      active = false;
      signal?.removeEventListener("abort", panel.dispose);
      try { release(handle); }
      finally {
        handle = null;
        if (container[key] === panel) {
          delete container[key];
          container.replaceChildren();
        }
      }
    },
  };
  container[key] = panel;
  try {
    signal?.addEventListener("abort", panel.dispose, {once:true});
    handle = mount(container, {...props});
    if (!active) release(handle);
    else if (typeof handle?.update !== "function") throw new TypeError("패널 갱신 함수를 찾지 못했습니다.");
    else if (pending) handle.update({...props});
    return panel;
  } catch (error) {
    panel.dispose();
    throw error;
  }
}
export function mountHmbPanel(container, options) {
  return attachHmbPanel(HMBSeedanceGenerationWidget, container, options);
}
// HMB_NATIVE_STOCK_SAFETY_V1_END

function hmbKlingAudioSourceTabs(container, props) {
  const doc = container.ownerDocument;
  const parameter = '[data-parameter-name="kling_audio_source"]';
  const row = container.closest(parameter);
  const carriers = new Set([container, row].filter(Boolean));
  const root = hmbSeedanceNodeRoot(container);
  for (let parent = row?.parentElement; parent && parent !== root; parent = parent.parentElement) {
    if ([...parent.querySelectorAll("[data-parameter-name]")].some(element => !element.matches(parameter))) break;
    if (parent.classList.contains("flex-shrink-0") && parent.classList.contains("overflow-hidden")) {
      carriers.add(parent);
      break;
    }
  }
  const marker = "data-hmb-kling-audio-compact";
  if (!doc.getElementById("hmb-kling-audio-layout")) {
    const style = doc.createElement("style");
    style.id = "hmb-kling-audio-layout";
    style.textContent = `[${marker}]{height:34px!important;min-height:34px!important;max-height:34px!important;
      flex:0 0 34px!important;box-sizing:border-box!important}`;
    doc.head.append(style);
  }
  for (const carrier of carriers) carrier.setAttribute(marker, "");
  const tabs = doc.createElement("div");
  tabs.className = "nodrag";
  tabs.setAttribute("role", "tablist");
  tabs.setAttribute("aria-label", "Kling 오디오 소스");
  Object.assign(tabs.style, { display: "flex", gap: "6px", width: "100%" });
  let current = props;
  const validSource = value => value === "stock" || value === "sound_library";
  let selected = validSource(props.value) ? props.value : null;
  let pending = null;
  let disposed = false;
  // Desktop forwards onChange without returning the engine's promise.
  // Acknowledge a switch only on the matching parameter echo.
  function release(request) {
    if (pending !== request) return;
    clearTimeout(request.timer);
    pending = null;
    if (!disposed) sync();
  }
  for (const type of ["pointerdown", "mousedown", "dblclick"]) {
    tabs.addEventListener(type, event => event.stopPropagation());
  }
  const choices = [
    ["stock", "기본 Audio", "Kling의 Native 또는 Original 오디오를 사용합니다."],
    ["sound_library", "HMB Sound Library", "Sound Library에서 선택한 트랙을 결과 영상에 믹싱합니다."],
  ];
  const buttons = choices.map(([value, label, title]) => {
    const button = doc.createElement("button");
    button.type = "button";
    button.setAttribute("role", "tab");
    button.textContent = label;
    button.title = title;
    Object.assign(button.style, {
      flex: "1", minHeight: "30px", border: "1px solid #35435a", borderRadius: "6px",
      fontSize: "12px", fontWeight: "600", padding: "3px 6px", whiteSpace: "nowrap",
    });
    button.addEventListener("click", async (event) => {
      event.stopPropagation();
      if (disposed || pending || current.disabled || value === selected || typeof current.onChange !== "function") return;
      const request = { value };
      pending = request;
      request.timer = setTimeout(() => release(request), 5000);
      sync();
      try {
        if (await current.onChange(value) === false) release(request);
      } catch (error) {
        release(request);
        if (!disposed) console.warn("Unable to switch Kling audio source", error);
      }
    });
    tabs.append(button);
    return button;
  });
  function sync() {
    for (const [index, button] of buttons.entries()) {
      const active = choices[index][0] === selected;
      setElementAttribute(button, "aria-selected", String(active));
      setElementFlag(button, "disabled", pending || current.disabled);
      button.style.background = active ? "#20375c" : "#151b28";
      button.style.color = active ? "#e2efff" : "#bac5d7";
      button.style.borderColor = active ? "#5b9df4" : "#35435a";
      button.style.cursor = button.disabled ? "default" : "pointer";
    }
  }
  tabs.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key) || current.disabled || pending) return;
    event.preventDefault();
    event.stopPropagation();
    const focused = buttons.indexOf(event.target);
    const next = event.key === "Home" ? 0 : event.key === "End" ? 1 : 1 - Math.max(focused, 0);
    buttons[next].focus();
  });
  container.replaceChildren(tabs);
  sync();
  return {
    update(next) {
      if (disposed) return;
      current = { ...current, ...next };
      if (validSource(next?.value)) selected = next.value;
      if (pending && selected === pending.value) release(pending);
      else sync();
    },
    cleanup() {
      disposed = true;
      if (pending) release(pending);
      tabs.remove();
      for (const carrier of carriers) carrier.removeAttribute(marker);
    },
  };
}

export default function HMBSeedanceGenerationWidget(container, props) {
  if (props?.parameterName === "kling_audio_source") return hmbKlingAudioSourceTabs(container, props);
  return hmbNativeStockSafetyContract(container, props, hmbNativeStockSafetyImplementation);
}
